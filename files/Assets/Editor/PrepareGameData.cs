using System.IO;
using UnityEditor;
using UnityEngine;

// Copies what the game used to download as AssetBundles (configuration, shop and wave XML and, in 3.0.1,
// the QualityManager, NetworkManager and game mode configurations)
// to Assets/Resources/BundlesData, where BundlesUtils reads them in game.
public static class PrepareGameData
{
	private const string Source = "Assets/bundles";
	private const string Target = "Assets/Resources/BundlesData";

	[MenuItem("Indestructible/Prepare Game Data")]
	public static void Prepare()
	{
		if (!AssetDatabase.IsValidFolder(Source))
		{
			Debug.LogWarning("PrepareGameData: folder " + Source + " does not exist");
			return;
		}
		if (!AssetDatabase.IsValidFolder("Assets/Resources"))
		{
			AssetDatabase.CreateFolder("Assets", "Resources");
		}
		if (!AssetDatabase.IsValidFolder(Target))
		{
			AssetDatabase.CreateFolder("Assets/Resources", "BundlesData");
		}
		int copied = 0;
		foreach (string guid in AssetDatabase.FindAssets(string.Empty, new[] { Source }))
		{
			string path = AssetDatabase.GUIDToAssetPath(guid);
			if (AssetDatabase.IsValidFolder(path))
			{
				continue;
			}
			string dest = Target + "/" + Path.GetFileName(path);
			if (File.Exists(dest))
			{
				continue;
			}
			if (AssetDatabase.CopyAsset(path, dest))
			{
				copied++;
				Debug.Log("PrepareGameData: copied " + Path.GetFileName(path));
			}
		}
		AssetDatabase.Refresh();
		Debug.Log("PrepareGameData: " + copied + " new files in " + Target);
	}

	[InitializeOnLoadMethod]
	private static void Auto()
	{
		EditorApplication.delayCall += () =>
		{
			if (!AssetDatabase.IsValidFolder(Target))
			{
				Prepare();
			}
		};
	}
}
