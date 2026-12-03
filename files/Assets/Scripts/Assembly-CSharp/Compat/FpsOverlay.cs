using UnityEngine;

// On-screen frame rate readout (Settings > Display > SHOW FPS); the game's own FpsCounter is an empty stub. Averages over half a second and colours
// the number against the current target: green at 90% or more, yellow at 60% or more, red below.
public class FpsOverlay : MonoBehaviour
{
	private const float SampleSeconds = 0.5f;

	private static FpsOverlay _instance;

	private int _frames;

	private float _elapsed;

	private int _fps = -1;

	private string _label = string.Empty;

	private GUIStyle _style;

	private GUIStyle _shadowStyle;

	public static bool Visible
	{
		get
		{
			return _instance != null && _instance.enabled;
		}
		set
		{
			if (value && _instance == null)
			{
				GameObject gameObject = new GameObject("FpsOverlay");
				Object.DontDestroyOnLoad(gameObject);
				_instance = gameObject.AddComponent<FpsOverlay>();
			}
			if (_instance != null)
			{
				_instance.enabled = value;
			}
		}
	}

	private void OnEnable()
	{
		_frames = 0;
		_elapsed = 0f;
		_fps = -1;
		_label = "-- FPS";
	}

	private void Update()
	{
		_frames++;
		_elapsed += Time.unscaledDeltaTime;
		if (_elapsed >= SampleSeconds)
		{
			int fps = Mathf.RoundToInt(_frames / _elapsed);
			if (fps != _fps)
			{
				_fps = fps;
				_label = fps + " FPS";
			}
			_frames = 0;
			_elapsed = 0f;
		}
	}

	private void OnGUI()
	{
		if (Event.current.type != EventType.Repaint)
		{
			return;
		}
		int fontSize = Mathf.Max(12, Mathf.RoundToInt(Screen.height * 0.03f));
		if (_style == null || _style.fontSize != fontSize)
		{
			_style = new GUIStyle(GUI.skin.label);
			_style.fontSize = fontSize;
			_style.fontStyle = FontStyle.Bold;
			_style.alignment = TextAnchor.UpperCenter;
			_style.wordWrap = false;
			_shadowStyle = new GUIStyle(_style);
			_shadowStyle.normal.textColor = new Color(0f, 0f, 0f, 0.8f);
		}
		int target = Application.targetFrameRate > 0 ? Application.targetFrameRate : 60;
		_style.normal.textColor = (_fps < 0 || _fps >= target * 0.9f) ? new Color(0.45f, 1f, 0.45f)
			: ((_fps >= target * 0.6f) ? new Color(1f, 0.9f, 0.3f) : new Color(1f, 0.4f, 0.35f));
		// Top edge, centred at 78% of the width: right of the garage's gold counter and left of PLAY, and in
		// matches between the centre text (horde, etc.) and the YOU / ENEMY score, above ENEMY's line.
		float width = fontSize * 6;
		float height = fontSize * 1.5f;
		Rect rect = new Rect(Screen.width * 0.78f - width / 2f, Screen.height * 0.012f, width, height);
		float shadow = Mathf.Max(1f, fontSize / 16f);
		GUI.depth = -1000;
		GUI.Label(new Rect(rect.x + shadow, rect.y + shadow, rect.width, rect.height), _label, _shadowStyle);
		GUI.Label(rect, _label, _style);
	}
}
