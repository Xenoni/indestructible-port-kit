using UnityEngine;

// Test account: F9 = lots of money + max level. Only for trying out vehicles and paint jobs.
// F8 = debug view for shadow-receiving ground: normal / texture / lightmap / dynamic shadow / lightmap UVs.
// The keys only exist in the editor. Apply() and the MAX STATS button (PanelProfile) exist only in the editor,
// in development builds and in builds with the PORT_MAX_STATS scripting define.
public class LegacyCheat : MonoBehaviour
{
#if UNITY_EDITOR || DEVELOPMENT_BUILD || PORT_MAX_STATS
	private const int SoftMoney = 9999999;

	private const int HardMoney = 99999;

	// Influence points (the star). Player.GetLeague: 500 or more is already the top league.
	private const int MaxStatsInfluencePoints = 10000;
#endif

#if UNITY_EDITOR
	private static readonly string[] DebugViews = { "normal", "texture only", "lightmap only", "dynamic shadow only", "lightmap UVs" };

	private static int _debugView;

	[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
	private static void Boot()
	{
		// In the editor, shader globals survive between Play sessions.
		_debugView = 0;
		Shader.SetGlobalFloat("_GluDebug", 0f);
		if (Object.FindFirstObjectByType<LegacyCheat>() != null)
		{
			return;
		}
		GameObject go = new GameObject("LegacyCheat");
		Object.DontDestroyOnLoad(go);
		go.AddComponent<LegacyCheat>();
	}

	private void Update()
	{
		if (Input.GetKeyDown(KeyCode.F9))
		{
			Apply();
		}
		if (Input.GetKeyDown(KeyCode.F8))
		{
			_debugView = (_debugView + 1) % DebugViews.Length;
			Shader.SetGlobalFloat("_GluDebug", _debugView);
			Debug.Log("[Debug view] " + _debugView + " = " + DebugViews[_debugView]);
		}
	}
#endif

#if UNITY_EDITOR || DEVELOPMENT_BUILD || PORT_MAX_STATS
	internal static void Apply()
	{
		if (!MonoSingleton<Player>.Exists())
		{
			Debug.Log("[Test account] No player loaded yet; enter the garage and press F9 again.");
			return;
		}
		Player p = MonoSingleton<Player>.Instance;
		p.MoneySoft = Mathf.Max(p.MoneySoft, SoftMoney);
		p.MoneyHard = Mathf.Max(p.MoneyHard, HardMoney);
		// Influence points (the star) set the league and only come from multiplayer, which is offline.
		p.InfluencePoints = Mathf.Max(p.InfluencePoints, MaxStatsInfluencePoints);
		int levelBefore = p.Level;
		int guard = 0;
		while (p.Level < p.GetLevelsCount() && guard < 500)
		{
			guard++;
			int min = 0;
			int max = 0;
			p.GetLevelExperience(ref min, ref max);
			p.AddExperience(Mathf.Max(1, max - p.Experience));
		}
		int gained = p.Level - levelBefore;
		if (gained > 0)
		{
			p.TalentPoints += gained;
		}
		p.Save();
		Debug.Log("[Test account] Soft=" + p.MoneySoft + " Hard=" + p.MoneyHard + " Level=" + p.Level + "/" + p.GetLevelsCount() + " TalentPoints=" + p.TalentPoints + " Influence=" + p.InfluencePoints);
	}
#endif
}
