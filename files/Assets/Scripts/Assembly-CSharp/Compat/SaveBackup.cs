using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

// Port addition: save backups, reachable from the iOS Files app (On My iPhone > Indestructible 3;
// Info.plist sets UIFileSharingEnabled and LSSupportsOpeningDocumentsInPlace).
//
//   Backup/idt_save.dat           copy of the latest save, refreshed on every save
//   Backup/idt_save.previous.dat  the save as it was when the previous session ended
//   Restore/                      a save dropped here (any *.dat, newest first) is loaded at the next
//                                 launch, becomes the current save and is removed from the folder;
//                                 one that can't be read is renamed to *.unreadable
//
// Player.Load tries, in order: Restore, the save itself (checksum checked), Backup/idt_save.dat,
// Backup/idt_save.previous.dat and finally the save without its checksum. A candidate is accepted
// when it decrypts and Player.LoadXml takes it. If none works, every file that existed is copied to
// Backup/Unreadable-<date>/ before the game starts a new profile and overwrites them.
public static class SaveBackup
{
	public const string SaveFileName = "idt_save.dat";

	private const string LatestFileName = "idt_save.dat";

	private const string PreviousFileName = "idt_save.previous.dat";

	private static bool _rotated;

	public class Candidate
	{
		public string Description;

		public byte[] Data;

		// Restore files only: where the file came from, so it can be removed or set aside.
		public string RestorePath;
	}

	public static string BackupDirectory
	{
		get
		{
			return Path.Combine(StorageManager.PersistentDataPath, "Backup");
		}
	}

	public static string RestoreDirectory
	{
		get
		{
			return Path.Combine(StorageManager.PersistentDataPath, "Restore");
		}
	}

	private static string SavePath
	{
		get
		{
			return Path.Combine(StorageManager.PersistentDataPath, SaveFileName);
		}
	}

	// Saves to try, most wanted first. Read lazily so a later candidate isn't read once one works.
	public static IEnumerable<Candidate> LoadCandidates()
	{
		EnsureDirectories();
		foreach (string path in RestoreFiles())
		{
			byte[] data = TryRead(path);
			if (data != null)
			{
				yield return new Candidate { Description = "restore " + Path.GetFileName(path), Data = data, RestorePath = path };
			}
		}
		byte[] checkedSave = null;
		try
		{
			checkedSave = StorageManager.Read(SaveFileName);
		}
		catch (Exception ex)
		{
			if (File.Exists(SavePath))
			{
				Debug.LogWarning("[SaveBackup] save rejected: " + ex.Message);
			}
		}
		if (checkedSave != null)
		{
			yield return new Candidate { Description = "save", Data = checkedSave };
		}
		foreach (string name in new string[2] { LatestFileName, PreviousFileName })
		{
			byte[] data = TryRead(Path.Combine(BackupDirectory, name));
			if (data != null)
			{
				yield return new Candidate { Description = "Backup/" + name, Data = data };
			}
		}
		// A save whose .check is missing or stale (copied over by hand, say) still loads if it decrypts.
		byte[] uncheckedSave = TryRead(SavePath);
		if (uncheckedSave != null)
		{
			yield return new Candidate { Description = "save without checksum", Data = uncheckedSave };
		}
	}

	public static void Accept(Candidate candidate)
	{
		Debug.Log("[SaveBackup] loaded " + candidate.Description);
		if (candidate.RestorePath == null)
		{
			return;
		}
		try
		{
			// Becomes the current save right away; the file leaves Restore so it isn't loaded again.
			StorageManager.Write(SaveFileName, candidate.Data);
			File.Delete(candidate.RestorePath);
		}
		catch (Exception ex)
		{
			Debug.LogWarning("[SaveBackup] couldn't take " + candidate.RestorePath + ": " + ex.Message);
		}
	}

	public static void Reject(Candidate candidate)
	{
		Debug.LogWarning("[SaveBackup] couldn't load " + candidate.Description);
		if (candidate.RestorePath == null)
		{
			return;
		}
		try
		{
			string unreadable = candidate.RestorePath + ".unreadable";
			if (File.Exists(unreadable))
			{
				File.Delete(unreadable);
			}
			File.Move(candidate.RestorePath, unreadable);
		}
		catch (Exception ex)
		{
			Debug.LogWarning("[SaveBackup] couldn't set aside " + candidate.RestorePath + ": " + ex.Message);
		}
	}

	// Nothing loaded: keep a copy of whatever existed before the new profile overwrites it.
	public static void SetAsideUnreadable()
	{
		try
		{
			List<string> files = new List<string>();
			foreach (string path in new string[3]
			{
				SavePath,
				Path.Combine(BackupDirectory, LatestFileName),
				Path.Combine(BackupDirectory, PreviousFileName)
			})
			{
				if (File.Exists(path))
				{
					files.Add(path);
				}
			}
			if (files.Count == 0)
			{
				return;
			}
			string folder = Path.Combine(BackupDirectory, "Unreadable-" + DateTime.Now.ToString("yyyyMMdd-HHmmss"));
			Directory.CreateDirectory(folder);
			foreach (string path in files)
			{
				string name = (path == SavePath) ? "idt_save.current.dat" : Path.GetFileName(path);
				File.Copy(path, Path.Combine(folder, name), true);
			}
			Debug.LogWarning("[SaveBackup] no save could be loaded; copies kept in " + folder);
		}
		catch (Exception ex)
		{
			Debug.LogWarning("[SaveBackup] couldn't set aside the unreadable saves: " + ex.Message);
		}
	}

	// Called after every successful save. A failure here never fails the save itself.
	public static void Store(byte[] data)
	{
		try
		{
			EnsureDirectories();
			string latest = Path.Combine(BackupDirectory, LatestFileName);
			if (!_rotated)
			{
				// First save of this session: the last session's copy becomes the previous one.
				_rotated = true;
				if (File.Exists(latest))
				{
					WriteAtomic(Path.Combine(BackupDirectory, PreviousFileName), File.ReadAllBytes(latest));
				}
			}
			WriteAtomic(latest, data);
		}
		catch (Exception ex)
		{
			Debug.LogWarning("[SaveBackup] backup failed: " + ex.Message);
		}
	}

	private static void EnsureDirectories()
	{
		try
		{
			Directory.CreateDirectory(BackupDirectory);
			Directory.CreateDirectory(RestoreDirectory);
		}
		catch (Exception ex)
		{
			Debug.LogWarning("[SaveBackup] " + ex.Message);
		}
	}

	private static List<string> RestoreFiles()
	{
		List<string> files = new List<string>();
		try
		{
			files.AddRange(Directory.GetFiles(RestoreDirectory, "*.dat"));
		}
		catch (Exception)
		{
		}
		files.Sort((a, b) => File.GetLastWriteTimeUtc(b).CompareTo(File.GetLastWriteTimeUtc(a)));
		return files;
	}

	private static byte[] TryRead(string path)
	{
		try
		{
			if (File.Exists(path))
			{
				byte[] data = File.ReadAllBytes(path);
				return (data.Length > 0) ? data : null;
			}
		}
		catch (Exception ex)
		{
			Debug.LogWarning("[SaveBackup] couldn't read " + path + ": " + ex.Message);
		}
		return null;
	}

	private static void WriteAtomic(string path, byte[] data)
	{
		string temp = path + ".tmp";
		File.WriteAllBytes(temp, data);
		if (File.Exists(path))
		{
			File.Delete(path);
		}
		File.Move(temp, path);
	}
}
