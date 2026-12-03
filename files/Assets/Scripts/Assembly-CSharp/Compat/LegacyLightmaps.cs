using System.Collections.Generic;
using UnityEngine;

// Unity 6 ignores the scene's lightmap list (Unity 3.5 format).
// The textures are copied to Resources/LegacyLightmaps/<scene>/<n>.png.
public static class LegacyLightmaps
{
	private static readonly Dictionary<string, Texture2D[]> _cache = new Dictionary<string, Texture2D[]>();

	private static readonly HashSet<UnityEngine.SceneManagement.Scene> _ready = new HashSet<UnityEngine.SceneManagement.Scene>();

	public static Texture2D[] Load(string sceneName)
	{
		Texture2D[] result;
		if (_cache.TryGetValue(sceneName, out result))
		{
			return result;
		}
		List<Texture2D> list = new List<Texture2D>();
		for (int i = 0; i < 16; i++)
		{
			Texture2D tex = Resources.Load<Texture2D>("LegacyLightmaps/" + sceneName + "/" + i);
			if (tex == null)
			{
				break;
			}
			tex.wrapMode = TextureWrapMode.Clamp;
			list.Add(tex);
		}
		result = list.ToArray();
		_cache[sceneName] = result;
		return result;
	}

	// Puts the scene's lightmaps into LightmapSettings (once per loaded scene).
	public static Texture2D[] Ensure(UnityEngine.SceneManagement.Scene scene)
	{
		Texture2D[] textures = Load(scene.name);
		if (textures.Length == 0 || _ready.Contains(scene))
		{
			return textures;
		}
		_ready.Add(scene);
		LightmapData[] data = new LightmapData[textures.Length];
		for (int i = 0; i < textures.Length; i++)
		{
			data[i] = new LightmapData();
			data[i].lightmapColor = textures[i];
		}
		LightmapSettings.lightmapsMode = LightmapsMode.NonDirectional;
		LightmapSettings.lightmaps = data;
		Debug.Log("[LegacyLightmaps] scene " + scene.name + ": " + textures.Length + " lightmaps loaded");
		return textures;
	}
}
