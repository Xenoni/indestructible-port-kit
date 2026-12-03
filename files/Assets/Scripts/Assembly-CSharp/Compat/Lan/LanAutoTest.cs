using System.Collections;
using System.Text;
using UnityEngine;

// Port addition: an unattended local multiplayer test for desktop builds. Off unless the command line asks:
//   -lanTest host [-lanTestSeconds 90]          hosts a 1 vs 1 match and starts it when the other player is in
//   -lanTest join 127.0.0.1 [-lanTestSeconds 90] joins that host
// Once in the match it drives its own vehicle forward for a while and logs every vehicle's position with
// PhotonNetwork.time, so the logs of both processes can be compared. Then it quits.
public class LanAutoTest : MonoBehaviour
{
	private string _role;

	private string _address;

	private float _seconds = 90f;

	private float _pushUntil;

	// -lanTestVehicle <name>: drive this one of the profile's vehicles (matched against the vehicle id).
	private string _vehicle;

	[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
	private static void Boot()
	{
		string[] args = System.Environment.GetCommandLineArgs();
		int i = System.Array.IndexOf(args, "-lanTest");
		if (i < 0 || i + 1 >= args.Length || Object.FindFirstObjectByType<LanAutoTest>() != null)
		{
			return;
		}
		GameObject go = new GameObject("LanAutoTest");
		Object.DontDestroyOnLoad(go);
		LanAutoTest test = go.AddComponent<LanAutoTest>();
		test._role = args[i + 1];
		if (test._role == "join" && i + 2 < args.Length)
		{
			test._address = args[i + 2];
		}
		int j = System.Array.IndexOf(args, "-lanTestJitter");
		if (j >= 0 && j + 1 < args.Length)
		{
			int.TryParse(args[j + 1], out LanPhotonPeer.SimulatedJitterMs);
		}
		int v = System.Array.IndexOf(args, "-lanTestVehicle");
		if (v >= 0 && v + 1 < args.Length)
		{
			test._vehicle = args[v + 1];
		}
		int s = System.Array.IndexOf(args, "-lanTestSeconds");
		if (s >= 0 && s + 1 < args.Length)
		{
			float.TryParse(args[s + 1], out test._seconds);
		}
	}

	private IEnumerator Start()
	{
		// Faster than the 20 Hz physics, as on a phone, so the smoothness of remote vehicles can be measured.
		Application.targetFrameRate = 120;
		Log("start, role=" + _role + " address=" + _address);
		// Wait for the garage: the player and the shop are loaded by then.
		while (Object.FindFirstObjectByType<GarageManager>() == null)
		{
			yield return null;
		}
		yield return new WaitForSeconds(3f);
		MonoSingleton<DialogsQueue>.Instance.Clear();
		MonoSingleton<Player>.Instance.Name = (_role == "host") ? "HostTest" : "JoinTest";
		if (!string.IsNullOrEmpty(_vehicle))
		{
			foreach (GarageVehicle owned in MonoSingleton<Player>.Instance.BoughtVehicles)
			{
				if (owned.Vehicle.id.IndexOf(_vehicle, System.StringComparison.OrdinalIgnoreCase) >= 0)
				{
					MonoSingleton<Player>.Instance.SelectedVehicle = owned;
					Log("driving " + owned.Vehicle.id);
					break;
				}
			}
		}
		if (_role == "host")
		{
			GCMatchmaker.HostMatch(2, 2, 2, "ctf_aircrash", SelectManager.GetGameModeConfig("CTFConf"), (GCMatchmaker.Result result, MultiplayerMatch match) =>
			{
				Log("host finished: " + result);
			});
			float deadline = Time.realtimeSinceStartup + 60f;
			while (PhotonNetwork.room == null || PhotonNetwork.playerList.Length < 2)
			{
				if (Time.realtimeSinceStartup > deadline)
				{
					Log("FAIL: nobody joined");
					Application.Quit(2);
					yield break;
				}
				yield return new WaitForSeconds(0.5f);
			}
			// Give the joiner time to receive RemoteJoinMatch and join the MultiplayerMatch.
			yield return new WaitForSeconds(3f);
			Log("starting the match with " + PhotonNetwork.playerList.Length + " players");
			GCMatchmaker.StartHostedMatch();
		}
		else
		{
			SelectModePanel.JoinLanMatch(_address);
		}
		float end = Time.realtimeSinceStartup + _seconds;
		float nextLog = 0f;
		while (Time.realtimeSinceStartup < end)
		{
			VehiclesManager manager = VehiclesManager.instance;
			if (manager != null && manager.playerVehicle != null && _pushUntil == 0f)
			{
				_pushUntil = Time.time + 12f;
				Log("own vehicle spawned: " + manager.playerVehicle.name);
			}
			if (Time.realtimeSinceStartup > nextLog)
			{
				nextLog = Time.realtimeSinceStartup + 2f;
				Log(Summary());
			}
			yield return null;
		}
		Log("done: " + Summary() + " deepestPayload=" + LanWire.DeepestAccepted);
		Application.Quit(0);
	}

	// How smoothly a moving vehicle moves on screen, frame to frame: frames in which it didn't move, the mean
	// change of its on-screen speed relative to its mean speed (0 = perfectly even), and the mean change of
	// its on-screen turn rate (deg/s). Trembling shows up as large changes. Kept for the own vehicle too,
	// as the reference.
	private class Smoothness
	{
		private Vector3 _lastPosition;

		private Quaternion _lastRotation;

		private float _lastSpeed = -1f;

		private float _lastTurnRate;

		private int _moving;

		private int _still;

		private float _speedSum;

		private float _speedChangeSum;

		private float _turnChangeSum;

		public void Sample(Vehicle vehicle)
		{
			Rigidbody body = vehicle.GetComponent<Rigidbody>();
			Vector3 p = vehicle.transform.position;
			Quaternion r = vehicle.transform.rotation;
			float dt = Time.deltaTime;
			if (body != null && body.linearVelocity.sqrMagnitude > 4f && dt > 0f)
			{
				if (p == _lastPosition)
				{
					_still++;
				}
				else
				{
					_moving++;
				}
				float speed = (p - _lastPosition).magnitude / dt;
				float turnRate = Quaternion.Angle(r, _lastRotation) / dt;
				// Teleports (the test parking its vehicle, a respawn) are not trembling: leave them out.
				if (_lastSpeed >= 0f && Mathf.Abs(speed - _lastSpeed) < 20f && turnRate < 720f)
				{
					_speedSum += speed;
					_speedChangeSum += Mathf.Abs(speed - _lastSpeed);
					_turnChangeSum += Mathf.Abs(turnRate - _lastTurnRate);
				}
				_lastSpeed = speed;
				_lastTurnRate = turnRate;
			}
			else
			{
				_lastSpeed = -1f;
			}
			_lastPosition = p;
			_lastRotation = r;
		}

		public override string ToString()
		{
			return _moving + "/" + _still + " speedJitter=" + ((_speedSum > 0f) ? (_speedChangeSum / _speedSum) : 0f).ToString("F3") + " turnJitter=" + (_turnChangeSum / Mathf.Max(1, _moving)).ToString("F1");
		}
	}

	private static readonly Smoothness OwnSmoothness = new Smoothness();

	private static readonly Smoothness RemoteSmoothness = new Smoothness();

	private void Update()
	{
		VehiclesManager manager = VehiclesManager.instance;
		if (manager == null || manager.playerVehicle == null)
		{
			return;
		}
		OwnSmoothness.Sample(manager.playerVehicle);
		foreach (Vehicle other in manager.otherVehicles)
		{
			if (other != manager.playerVehicle && other.photonView != null && !other.photonView.isMine)
			{
				if (SystemInfo.graphicsDeviceType == UnityEngine.Rendering.GraphicsDeviceType.Null)
				{
					MakeVisible(other);
				}
				else if (_role == "join" && !_placed)
				{
					// With graphics: park in front of the host, so the host's camera sees this vehicle.
					_placed = true;
					Rigidbody own = manager.playerVehicle.GetComponent<Rigidbody>();
					own.position = other.transform.position + other.transform.forward * 30f + other.transform.right * 8f + Vector3.up;
					own.rotation = Quaternion.LookRotation(other.transform.forward, Vector3.up);
					own.linearVelocity = Vector3.zero;
					Log("parked in front of the host");
				}
				RemoteSmoothness.Sample(other);
				CountPath(other);
				break;
			}
		}
	}

	private static Vehicle _madeVisible;

	private static bool _placed;

	private static int _onScreenPathFrames;

	private static int _offScreenPathFrames;

	private static System.Reflection.PropertyInfo _invisibleProperty;

	// Which correction path the remote vehicle is on: VehiclePhysics.isInvisibleAvatar.
	private static void CountPath(Vehicle vehicle)
	{
		VehiclePhysics physics = vehicle.GetComponent<VehiclePhysics>();
		if (physics == null)
		{
			return;
		}
		if (_invisibleProperty == null)
		{
			_invisibleProperty = typeof(VehiclePhysics).GetProperty("isInvisibleAvatar", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
		}
		if ((bool)_invisibleProperty.GetValue(physics, null))
		{
			_offScreenPathFrames++;
		}
		else
		{
			_onScreenPathFrames++;
		}
	}

	// Without graphics no renderer is ever visible, so remote vehicles would take the off-screen path
	// (VehiclePhysics.LerpInvisibleToServer). Raise the game's own "became visible" event once, as a camera
	// seeing it would, so the on-screen path is the one measured.
	private static void MakeVisible(Vehicle vehicle)
	{
		if (_madeVisible == vehicle)
		{
			return;
		}
		_madeVisible = vehicle;
		VehicleFX fx = vehicle.GetComponent<VehicleFX>();
		System.Reflection.FieldInfo field = typeof(VehicleFX).GetField("_avatarBecameVisibleEvent", System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
		System.Delegate visible = (fx != null && field != null) ? (field.GetValue(fx) as System.Delegate) : null;
		if (visible != null)
		{
			visible.DynamicInvoke();
			Log("remote vehicle treated as visible: " + vehicle.name);
		}
	}

	private void FixedUpdate()
	{
		VehiclesManager manager = VehiclesManager.instance;
		if (manager == null || manager.playerVehicle == null || _pushUntil == 0f)
		{
			return;
		}
		// Drives like the move stick does (engine throttle, brakes, steering direction), so the other side
		// receives what a real player sends: full throttle and a slow curve to the right, then a stop.
		Vehicle vehicle = manager.playerVehicle;
		MoveStickController stick = vehicle.GetComponent<MoveStickController>();
		Engine engine = vehicle.GetComponent<Engine>();
		Chassis chassis = vehicle.GetComponent<Chassis>();
		ISteeringControl steering = vehicle.GetComponent(typeof(ISteeringControl)) as ISteeringControl;
		if (engine == null || chassis == null || steering == null)
		{
			return;
		}
		if (Time.time > _pushUntil)
		{
			if (stick != null && !stick.enabled)
			{
				engine.throttle = 0f;
				chassis.brakeFactor = 1f;
				steering.targetSteerAngle = 0f;
				stick.enabled = true;
			}
			return;
		}
		if (stick != null)
		{
			stick.enabled = false;
		}
		engine.throttle = 1f;
		chassis.brakeFactor = 0f;
		Vector3 forward = Quaternion.Euler(0f, 25f, 0f) * vehicle.transform.forward;
		steering.direction = new Vector2(forward.x, forward.z);
	}

	private static string Summary()
	{
		StringBuilder sb = new StringBuilder();
		sb.Append("t=").Append(PhotonNetwork.time.ToString("F2"));
		sb.Append(" state=").Append(PhotonNetwork.connectionStateDetailed);
		sb.Append(" players=").Append(PhotonNetwork.room != null ? PhotonNetwork.playerList.Length : 0);
		sb.Append(" ping=").Append(PhotonNetwork.GetPing());
		sb.Append(" scene=").Append(UnityEngine.SceneManagement.SceneManager.GetActiveScene().name);
		sb.Append(" ownFrames=").Append(OwnSmoothness).Append(" remoteFrames=").Append(RemoteSmoothness);
		sb.Append(" remotePath on/offScreen=").Append(_onScreenPathFrames).Append('/').Append(_offScreenPathFrames);
		VehiclesManager manager = VehiclesManager.instance;
		if (manager != null)
		{
			if (manager.playerVehicle != null)
			{
				sb.Append(" own=").Append(Describe(manager.playerVehicle));
			}
			foreach (Vehicle other in manager.otherVehicles)
			{
				sb.Append(" other=").Append(Describe(other));
			}
		}
		return sb.ToString();
	}

	private static string Describe(Vehicle vehicle)
	{
		PhotonView view = vehicle.photonView;
		Vector3 p = vehicle.transform.position;
		Rigidbody body = vehicle.GetComponent<Rigidbody>();
		string flags = (body == null) ? " nobody" : ((body.isKinematic ? " kinematic" : string.Empty) + (body.IsSleeping() ? " sleeping" : string.Empty));
		return string.Format("[{0} owner={1} ({2:F1},{3:F1},{4:F1}){5}]", vehicle.name, (view != null && view.owner != null) ? view.owner.ID : -1, p.x, p.y, p.z, flags);
	}

	private static void Log(string message)
	{
		Debug.Log("[LanAutoTest] " + message);
	}
}
