using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

// Step 2 of 2 of the particle conversion (step 1 is tools/extract_particles.py): gives each object listed
// in the JSON a ParticleSystem that behaves like its Unity 3.5 EllipsoidParticleEmitter + ParticleAnimator
// + ParticleRenderer.
// Unity -batchmode -projectPath <ExportedProject> -executeMethod ConvertLegacyParticles.Run -particlesJson <file> -quit
public static class ConvertLegacyParticles
{
	[Serializable]
	private class Item
	{
		public string prefab;
		public string path;
		public bool emit;
		public float minSize, maxSize, minEnergy, maxEnergy, minEmission, maxEmission;
		public Vector3 worldVelocity, localVelocity, rndVelocity, ellipsoid;
		public float angularVelocity, rndAngularVelocity;
		public bool rndRotation, worldSpace, oneShot;
		public bool animateColor;
		public Color[] colors;
		public float sizeGrow;
		public Vector3 force, rndForce;
		public float damping = 1f;
		public bool autodestruct;
		public int renderMode;
		public float lengthScale, velocityScale, cameraVelocityScale, maxParticleSize;
		public string material;
		public int xTile = 1, yTile = 1;
		public float cycles = 1f;
	}

	[Serializable]
	private class ItemList
	{
		public Item[] items;
	}

	public static void Run()
	{
		string[] args = Environment.GetCommandLineArgs();
		string json = null;
		for (int i = 0; i < args.Length - 1; i++)
		{
			if (args[i] == "-particlesJson")
			{
				json = args[i + 1];
			}
		}
		if (json == null)
		{
			throw new Exception("ConvertLegacyParticles: missing -particlesJson <file>");
		}
		ItemList list = JsonUtility.FromJson<ItemList>(File.ReadAllText(json));
		Dictionary<string, List<Item>> byPrefab = new Dictionary<string, List<Item>>();
		foreach (Item item in list.items)
		{
			if (!byPrefab.ContainsKey(item.prefab))
			{
				byPrefab[item.prefab] = new List<Item>();
			}
			byPrefab[item.prefab].Add(item);
		}
		int failed = 0;
		foreach (KeyValuePair<string, List<Item>> pair in byPrefab)
		{
			GameObject root = PrefabUtility.LoadPrefabContents(pair.Key);
			foreach (Item item in pair.Value)
			{
				Transform target = string.IsNullOrEmpty(item.path) ? root.transform : root.transform.Find(item.path);
				if (target == null)
				{
					Debug.LogError("ConvertLegacyParticles: not found: " + pair.Key + " : " + item.path);
					failed++;
					continue;
				}
				Configure(target.gameObject, item);
				Debug.Log("ConvertLegacyParticles: converted " + pair.Key + " : " + (string.IsNullOrEmpty(item.path) ? root.name : item.path));
			}
			PrefabUtility.SaveAsPrefabAsset(root, pair.Key);
			PrefabUtility.UnloadPrefabContents(root);
		}
		AssetDatabase.SaveAssets();
		// The project copies the game's configuration on first open, but in a delayed call that batch mode
		// quits before; done here so the project is complete when this step ends.
		PrepareGameData.Prepare();
		if (failed > 0)
		{
			EditorApplication.Exit(1);
		}
	}

	private static ParticleSystem.MinMaxCurve Range(float a, float b)
	{
		return (a == b) ? new ParticleSystem.MinMaxCurve(a) : new ParticleSystem.MinMaxCurve(Mathf.Min(a, b), Mathf.Max(a, b));
	}

	private static void Configure(GameObject go, Item item)
	{
		ParticleSystem ps = go.GetComponent<ParticleSystem>();
		if (ps == null)
		{
			ps = go.AddComponent<ParticleSystem>();
		}
		ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);

		ParticleSystem.MainModule main = ps.main;
		main.duration = 1f;
		main.loop = true;
		main.playOnAwake = true;
		main.startSpeed = 0f;
		main.startSize = Range(item.minSize, item.maxSize);
		main.startLifetime = Range(item.minEnergy, item.maxEnergy);
		main.startColor = Color.white;
		main.gravityModifier = 0f;
		main.simulationSpace = item.worldSpace ? ParticleSystemSimulationSpace.World : ParticleSystemSimulationSpace.Local;
		main.maxParticles = 1000;
		main.startRotation = item.rndRotation ? new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f) : new ParticleSystem.MinMaxCurve(0f);
		main.stopAction = item.autodestruct ? ParticleSystemStopAction.Destroy : ParticleSystemStopAction.None;

		// ParticleEffect reads this range (its rndEmissionRate) and turns automatic emission off itself.
		ParticleSystem.EmissionModule emission = ps.emission;
		emission.enabled = item.emit;
		emission.rateOverTime = Range(Mathf.Max(0f, item.minEmission), Mathf.Max(0f, item.maxEmission));

		ParticleSystem.ShapeModule shape = ps.shape;
		if (item.emit && item.ellipsoid != Vector3.zero)
		{
			shape.enabled = true;
			shape.shapeType = ParticleSystemShapeType.Sphere;
			shape.radius = 0.5f;
			shape.scale = item.ellipsoid;
		}
		else
		{
			shape.enabled = false;
		}

		ParticleSystem.VelocityOverLifetimeModule velocity = ps.velocityOverLifetime;
		bool local = item.localVelocity != Vector3.zero;
		Vector3 v = local ? item.localVelocity : item.worldVelocity;
		if (item.emit && (v != Vector3.zero || item.rndVelocity != Vector3.zero))
		{
			velocity.enabled = true;
			velocity.space = local ? ParticleSystemSimulationSpace.Local : ParticleSystemSimulationSpace.World;
			// Unity wants the same curve mode on all three axes: constants, or two constants if any is random.
			if (item.rndVelocity == Vector3.zero)
			{
				velocity.x = new ParticleSystem.MinMaxCurve(v.x);
				velocity.y = new ParticleSystem.MinMaxCurve(v.y);
				velocity.z = new ParticleSystem.MinMaxCurve(v.z);
			}
			else
			{
				Vector3 spread = item.rndVelocity * 0.5f;
				velocity.x = new ParticleSystem.MinMaxCurve(v.x - spread.x, v.x + spread.x);
				velocity.y = new ParticleSystem.MinMaxCurve(v.y - spread.y, v.y + spread.y);
				velocity.z = new ParticleSystem.MinMaxCurve(v.z - spread.z, v.z + spread.z);
			}
		}
		else
		{
			velocity.enabled = false;
		}

		ParticleSystem.RotationOverLifetimeModule rotation = ps.rotationOverLifetime;
		if (item.angularVelocity != 0f || item.rndAngularVelocity != 0f)
		{
			rotation.enabled = true;
			rotation.z = Range((item.angularVelocity - item.rndAngularVelocity) * Mathf.Deg2Rad, (item.angularVelocity + item.rndAngularVelocity) * Mathf.Deg2Rad);
		}
		else
		{
			rotation.enabled = false;
		}

		ParticleSystem.ColorOverLifetimeModule colorOverLifetime = ps.colorOverLifetime;
		if (item.animateColor && item.colors != null && item.colors.Length == 5)
		{
			GradientColorKey[] colorKeys = new GradientColorKey[5];
			GradientAlphaKey[] alphaKeys = new GradientAlphaKey[5];
			for (int i = 0; i < 5; i++)
			{
				float time = i / 4f;
				colorKeys[i] = new GradientColorKey(new Color(item.colors[i].r, item.colors[i].g, item.colors[i].b), time);
				alphaKeys[i] = new GradientAlphaKey(item.colors[i].a, time);
			}
			Gradient gradient = new Gradient();
			gradient.SetKeys(colorKeys, alphaKeys);
			colorOverLifetime.enabled = true;
			colorOverLifetime.color = new ParticleSystem.MinMaxGradient(gradient);
		}
		else
		{
			colorOverLifetime.enabled = false;
		}

		// The legacy sizeGrow is a relative growth per second; approximated over the average lifetime.
		ParticleSystem.SizeOverLifetimeModule size = ps.sizeOverLifetime;
		if (item.sizeGrow != 0f)
		{
			float lifetime = (item.minEnergy + item.maxEnergy) * 0.5f;
			float growth = Mathf.Max(0.05f, 1f + item.sizeGrow * lifetime);
			float largest = Mathf.Max(1f, growth);
			size.enabled = true;
			size.size = new ParticleSystem.MinMaxCurve(largest, AnimationCurve.Linear(0f, 1f / largest, 1f, growth / largest));
		}
		else
		{
			size.enabled = false;
		}

		ParticleSystem.ForceOverLifetimeModule force = ps.forceOverLifetime;
		if (item.force != Vector3.zero || item.rndForce != Vector3.zero)
		{
			force.enabled = true;
			force.space = ParticleSystemSimulationSpace.World;
			// Unity wants the same curve mode on all three axes: constants, or two constants if any is random.
			if (item.rndForce == Vector3.zero)
			{
				force.x = new ParticleSystem.MinMaxCurve(item.force.x);
				force.y = new ParticleSystem.MinMaxCurve(item.force.y);
				force.z = new ParticleSystem.MinMaxCurve(item.force.z);
			}
			else
			{
				Vector3 spread = item.rndForce * 0.5f;
				force.x = new ParticleSystem.MinMaxCurve(item.force.x - spread.x, item.force.x + spread.x);
				force.y = new ParticleSystem.MinMaxCurve(item.force.y - spread.y, item.force.y + spread.y);
				force.z = new ParticleSystem.MinMaxCurve(item.force.z - spread.z, item.force.z + spread.z);
			}
			force.randomized = item.rndForce != Vector3.zero;
		}
		else
		{
			force.enabled = false;
		}

		ParticleSystem.LimitVelocityOverLifetimeModule limit = ps.limitVelocityOverLifetime;
		if (item.damping < 1f)
		{
			limit.enabled = true;
			limit.limit = 0f;
			limit.dampen = Mathf.Clamp01(1f - item.damping);
		}
		else
		{
			limit.enabled = false;
		}

		ParticleSystem.TextureSheetAnimationModule sheet = ps.textureSheetAnimation;
		if (item.xTile * item.yTile > 1)
		{
			sheet.enabled = true;
			sheet.numTilesX = Mathf.Max(1, item.xTile);
			sheet.numTilesY = Mathf.Max(1, item.yTile);
			sheet.cycleCount = Mathf.Max(1, Mathf.RoundToInt(item.cycles));
		}
		else
		{
			sheet.enabled = false;
		}

		ParticleSystemRenderer renderer = go.GetComponent<ParticleSystemRenderer>();
		if (!string.IsNullOrEmpty(item.material))
		{
			renderer.sharedMaterial = AssetDatabase.LoadAssetAtPath<Material>(item.material);
		}
		renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
		renderer.receiveShadows = false;
		renderer.maxParticleSize = item.maxParticleSize > 0f ? item.maxParticleSize : 0.5f;
		renderer.sortMode = ParticleSystemSortMode.None;
		switch (item.renderMode)
		{
		case 2:
			renderer.renderMode = ParticleSystemRenderMode.Billboard;
			renderer.sortMode = ParticleSystemSortMode.Distance;
			break;
		case 3:
			renderer.renderMode = ParticleSystemRenderMode.Stretch;
			renderer.lengthScale = item.lengthScale;
			renderer.velocityScale = item.velocityScale;
			renderer.cameraVelocityScale = item.cameraVelocityScale;
			break;
		case 4:
			renderer.renderMode = ParticleSystemRenderMode.HorizontalBillboard;
			break;
		case 5:
			renderer.renderMode = ParticleSystemRenderMode.VerticalBillboard;
			break;
		default:
			renderer.renderMode = ParticleSystemRenderMode.Billboard;
			break;
		}
	}
}
