using UnityEngine;
using UnityEngine.SceneManagement;

// Frame rate cap. Matches run at the player's limit (Settings > Display > FPS LIMIT); the default, "max",
// follows the screen's refresh rate (120 on ProMotion, 60 elsewhere). Menus and the garage stay at 60 or
// less because EZGUI's scroll lists move a fixed step per frame. Physics runs at a fixed 20 Hz with
// interpolation, so it is unaffected.
// On iOS the frame rate is set with targetFrameRate (vSyncCount is ignored: the display link always syncs
// to the screen), and only rates that divide the refresh rate pace evenly: 30/40/60/120 on ProMotion,
// 30/60 elsewhere. More than 60 needs CADisableMinimumFrameDurationOnPhone in Info.plist.
public static class FrameRateControl
{
	// Limit value meaning "as fast as the screen refreshes".
	public const int Max = 0;

	public const int MenuFrameRate = 60;

	public const int MaxFrameRate = 120;

	private static int _limit = Max;

	private static bool _inMatch;

	public static int ScreenRefreshRate
	{
		get
		{
			int refresh = Mathf.RoundToInt((float)Screen.currentResolution.refreshRateRatio.value);
			return Mathf.Clamp(refresh, MenuFrameRate, MaxFrameRate);
		}
	}

	// Limits that pace evenly on this screen, slowest first, ending with Max.
	public static int[] Options
	{
		get
		{
			int refresh = ScreenRefreshRate;
			if (refresh >= 120)
			{
				return new int[4] { 30, 40, 60, Max };
			}
			if (refresh > 60)
			{
				return new int[3] { 30, 60, Max };
			}
			return new int[2] { 30, Max };
		}
	}

	public static int Limit
	{
		get
		{
			return _limit;
		}
		set
		{
			_limit = Normalize(value);
			Apply(_inMatch);
		}
	}

	public static int MatchFrameRate
	{
		get
		{
			return (_limit == Max) ? ScreenRefreshRate : Mathf.Min(_limit, ScreenRefreshRate);
		}
	}

	// The limit after `limit` in Options, wrapping around.
	public static int Next(int limit)
	{
		int[] options = Options;
		int index = System.Array.IndexOf(options, Normalize(limit));
		return options[(index + 1) % options.Length];
	}

	// Frame rate a limit stands for on this screen, for display.
	public static int FrameRateOf(int limit)
	{
		return (limit == Max) ? ScreenRefreshRate : limit;
	}

	// Anything this screen can't pace evenly (a 40 saved on a 60 Hz screen, a stale value) becomes Max.
	private static int Normalize(int limit)
	{
		if (limit >= ScreenRefreshRate || System.Array.IndexOf(Options, limit) < 0)
		{
			return Max;
		}
		return limit;
	}

	[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
	private static void Init()
	{
		SceneManager.sceneLoaded -= OnSceneLoaded;
		SceneManager.sceneLoaded += OnSceneLoaded;
		Apply(false);
	}

	private static void OnSceneLoaded(Scene scene, LoadSceneMode mode)
	{
		// Additive loads (GameplayGUIScene) don't change whether we are in a match.
		if (mode == LoadSceneMode.Single)
		{
			ApplyForCurrentScene();
		}
	}

	// Only the map scenes have a VehiclesManager.
	public static void ApplyForCurrentScene()
	{
		Apply(Object.FindAnyObjectByType<VehiclesManager>() != null);
	}

	public static void Apply(bool inMatch)
	{
		_inMatch = inMatch;
		int fps = inMatch ? MatchFrameRate : Mathf.Min(MenuFrameRate, MatchFrameRate);
		QualitySettings.vSyncCount = 0;
		if (Application.targetFrameRate != fps)
		{
			Application.targetFrameRate = fps;
			Debug.Log("[FrameRateControl] " + (inMatch ? "match" : "menus") + ": " + fps + " FPS");
		}
	}
}
