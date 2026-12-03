using UnityEngine;

// Gives this object back the lightmap it had in Unity 3.5 (Unity 6 drops it on load).
public class LegacyLightmapRenderer : MonoBehaviour
{
	private static readonly int LmTex = Shader.PropertyToID("_GluLightmap");

	private static readonly int LmST = Shader.PropertyToID("_GluLightmapST");

	private static readonly int LmGain = Shader.PropertyToID("_GluLmGain");

	// The garage lightmaps are stored at half brightness (dLDR); the gain was tuned by eye to 1.5.
	public static float GarageGain = 1.5f;

	private static int _logged;

	public int index;

	public Vector4 st = new Vector4(1f, 1f, 0f, 0f);

	private bool _applied;

	private void Awake()
	{
		Apply();
	}

	private void Start()
	{
		Apply();
	}

	private void Apply()
	{
		if (_applied)
		{
			return;
		}
		Renderer r = GetComponent<Renderer>();
		if (r == null)
		{
			return;
		}
		Texture2D[] textures = LegacyLightmaps.Ensure(gameObject.scene);
		if (index < 0 || index >= textures.Length)
		{
			return;
		}
		_applied = true;
		// In the garage (non-static objects), setting lightmapIndex makes Unity 6 stop drawing the object.
		// The shader already gets the lightmap through a MaterialPropertyBlock, so it isn't needed there.
		if (!gameObject.scene.name.ToLower().Contains("garage"))
		{
			r.lightmapIndex = index;
			r.lightmapScaleOffset = st;
		}
		MaterialPropertyBlock block = new MaterialPropertyBlock();
		r.GetPropertyBlock(block);
		block.SetTexture(LmTex, textures[index]);
		block.SetVector(LmST, st);
		block.SetFloat(LmGain, gameObject.scene.name.ToLower().Contains("garage") ? GarageGain : 1f);
		r.SetPropertyBlock(block);
		if (_logged < 3)
		{
			_logged++;
			Debug.Log("[LegacyLightmaps] " + name + ": index " + index + " -> lightmapIndex after assigning = " + r.lightmapIndex);
		}
	}
}
