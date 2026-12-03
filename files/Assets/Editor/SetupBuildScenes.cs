using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

// Adds every scene under Assets/ to Build Settings, with the startup scene first.
public static class SetupBuildScenes
{
	[MenuItem("Indestructible/Set Up Build Scenes")]
	public static void Setup()
	{
		var paths = AssetDatabase.FindAssets("t:Scene", new[] { "Assets" })
			.Select(AssetDatabase.GUIDToAssetPath)
			.Where(p => p.EndsWith(".unity"))
			.Distinct()
			.OrderBy(p => p)
			.ToList();
		// 3.0.1 starts in StartScene (which loads BootScene); 0.2.0 started directly in Boot.
		string boot = paths.FirstOrDefault(p => Path.GetFileNameWithoutExtension(p).ToLowerInvariant() == "startscene")
			?? paths.FirstOrDefault(p => Path.GetFileNameWithoutExtension(p).ToLowerInvariant().Contains("boot"))
			?? paths.FirstOrDefault(p => Path.GetFileNameWithoutExtension(p).ToLowerInvariant() == "level0");
		if (boot != null)
		{
			paths.Remove(boot);
			paths.Insert(0, boot);
		}
		else
		{
			Debug.LogWarning("SetupBuildScenes: startup scene not found. Put the right one first in File > Build Profiles / Build Settings.");
		}
		EditorBuildSettings.scenes = paths.Select(p => new EditorBuildSettingsScene(p, true)).ToArray();
		Debug.Log("SetupBuildScenes: " + paths.Count + " scenes in Build Settings. First: " + (paths.Count > 0 ? paths[0] : "none"));
	}

	[InitializeOnLoadMethod]
	private static void Auto()
	{
		EditorApplication.delayCall += () =>
		{
			if (EditorBuildSettings.scenes.Length == 0)
			{
				Setup();
			}
		};
	}
}
