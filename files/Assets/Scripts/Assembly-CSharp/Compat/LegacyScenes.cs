using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.SceneManagement;

// Replacement for Application.LoadLevel / LoadLevelAsync / LoadLevelAdditive (removed in modern Unity).
// The names the game uses ("MenuScene", "GarageScene", "CTF_AirCrash", ...) are looked up among the
// Build Settings scenes, whose exported files are named "buildplayer-menuscene", etc.
public static class LegacyScenes
{
	private static readonly string[] ModePrefixes = { "ctf_", "dtb_", "koh_" };

	private static Dictionary<string, int> _cache = new Dictionary<string, int>();

	public static void Load(string name)
	{
		int index = Resolve(name);
		if (index >= 0) SceneManager.LoadScene(index, LoadSceneMode.Single);
	}

	public static void Load(int index)
	{
		SceneManager.LoadScene(index, LoadSceneMode.Single);
	}

	public static AsyncOperation LoadAsync(string name)
	{
		int index = Resolve(name);
		return (index >= 0) ? SceneManager.LoadSceneAsync(index, LoadSceneMode.Single) : null;
	}

	public static AsyncOperation LoadAsync(int index)
	{
		return SceneManager.LoadSceneAsync(index, LoadSceneMode.Single);
	}

	public static void LoadAdditive(string name)
	{
		int index = Resolve(name);
		if (index >= 0) SceneManager.LoadScene(index, LoadSceneMode.Additive);
	}

	// Returns the scene's Build Settings index, or -1 if it isn't found.
	public static int Resolve(string name)
	{
		if (string.IsNullOrEmpty(name)) return -1;
		string key = name.ToLowerInvariant();
		int found;
		if (_cache.TryGetValue(key, out found)) return found;
		found = Find(key);
		if (found < 0)
		{
			foreach (string prefix in ModePrefixes)
			{
				if (key.StartsWith(prefix)) { found = Find(key.Substring(prefix.Length)); if (found >= 0) break; }
			}
		}
		if (found < 0)
		{
			Debug.LogError("LegacyScenes: scene '" + name + "' not found in Build Settings. " +
				"Run the menu Indestructible > Set Up Build Scenes.");
			return -1;
		}
		_cache[key] = found;
		return found;
	}

	private static int Find(string key)
	{
		int count = SceneManager.sceneCountInBuildSettings;
		string[] files = new string[count];
		for (int i = 0; i < count; i++)
		{
			files[i] = Path.GetFileNameWithoutExtension(SceneUtility.GetScenePathByBuildIndex(i)).ToLowerInvariant();
		}
		for (int i = 0; i < count; i++) if (files[i] == key) return i;
		for (int i = 0; i < count; i++) if (files[i] == "buildplayer-" + key) return i;
		for (int i = 0; i < count; i++) if (files[i].EndsWith("-" + key) || files[i].EndsWith("_" + key)) return i;
		return -1;
	}

	// Fallback emulation of OnLevelWasLoaded(int) through SceneManager.sceneLoaded.
	[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
	private static void Init()
	{
		_cache.Clear();
		SceneManager.sceneLoaded -= OnSceneLoaded;
		// SceneManager.sceneLoaded += OnSceneLoaded; // disabled: Unity still calls OnLevelWasLoaded
	}

	private static void OnSceneLoaded(Scene scene, LoadSceneMode mode)
	{
		HashSet<GameObject> seen = new HashSet<GameObject>();
		MonoBehaviour[] all = Object.FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None);
		foreach (MonoBehaviour behaviour in all)
		{
			if (behaviour != null && seen.Add(behaviour.gameObject))
			{
				behaviour.gameObject.SendMessage("OnLevelWasLoaded", scene.buildIndex, SendMessageOptions.DontRequireReceiver);
			}
		}
	}
}
