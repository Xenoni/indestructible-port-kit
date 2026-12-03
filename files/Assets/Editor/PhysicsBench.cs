using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using Object = UnityEngine.Object;

// Vehicle physics test bench (editor only, not part of the build).
// Places the vehicles on flat ground, drives them with the same systems the game uses
// (Chassis, Engine, Transmission4WD, SteeringControl) and saves the measurements as JSON.
//
// Headless usage:
//   Unity -batchmode -nographics -projectPath . -executeMethod PhysicsBench.Run \
//         -benchOutput /path/result.json [-benchConfig /path/config.json]
// The optional config overrides the wheel parameters at runtime, to try values without
// touching the prefabs (tune_vehicle_physics.py bench writes one).
[InitializeOnLoad]
public static class PhysicsBench
{
	public static readonly string[] Vehicles = { "Mantis", "Zambezi", "Punisher", "Ravager", "Demolisher", "Striker", "Hurricane", "Behemoth", "Thermodon", "Buggy", "KFZ" };

	private const string ActiveKey = "PhysicsBench.active";

	private static PhysicsBenchRunner _runner;

	static PhysicsBench()
	{
		EditorApplication.playModeStateChanged += OnPlayModeChanged;
	}

	[MenuItem("Indestructible/Physics Test Bench")]
	public static void Run()
	{
		SessionState.SetBool(ActiveKey, true);
		EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
		EditorApplication.EnterPlaymode();
	}

	private static void OnPlayModeChanged(PlayModeStateChange state)
	{
		if (state == PlayModeStateChange.EnteredPlayMode && SessionState.GetBool(ActiveKey, false))
		{
			SessionState.SetBool(ActiveKey, false);
			_runner = new PhysicsBenchRunner();
			_runner.Start();
			EditorApplication.update += Tick;
		}
		else if (state == PlayModeStateChange.ExitingPlayMode && _runner != null)
		{
			EditorApplication.update -= Tick;
			_runner = null;
		}
	}

	private static void Tick()
	{
		if (_runner != null && EditorApplication.isPlaying) _runner.Tick();
	}

	public static string Arg(string name)
	{
		string[] args = Environment.GetCommandLineArgs();
		for (int i = 0; i < args.Length - 1; i++)
		{
			if (args[i] == name) return args[i + 1];
		}
		return null;
	}
}

[Serializable]
public class BenchWheel
{
	public string vehicle;
	public string wheel;
	public float[] fwd;   // extremumSlip, extremumValue, asymptoteSlip, asymptoteValue, stiffness
	public float[] side;
	public float spring = -1f;
	public float damper = -1f;
	public float target = -1f;
	public float forceApp = -999f;
	public float damping = -1f;
	public float suspension = -1f;
	public float mass = -1f;
}

[Serializable]
public class BenchTweak
{
	public string vehicle;
	public float torqueMult = 1f;
	public float stabilization = -1f;
	public float drag = -1f;
	public float angularDrag = -1f;
	public float maxSpeed = -1f;
	public float brakeMult = 1f;
}

[Serializable]
public class BenchConfig
{
	public List<BenchWheel> wheels = new List<BenchWheel>();
	public List<BenchTweak> tweaks = new List<BenchTweak>();
	public string[] vehicles;
	public float substepsSpeed = -1f;
	public int substepsBelow = 0;
	public int substepsAbove = 0;
}

[Serializable]
public class BenchResult
{
	public string vehicle;
	public float mass;
	public float targetSpeed;
	public float avgCompression;
	public float maxCompression;
	public float scrapeAtRest;
	public float scrapeStraight;
	public float t50 = -1f;
	public float t90 = -1f;
	public float topSpeed;
	public float speed10s;
	public float turnSpeed;
	public float turnYaw;
	public float turnLateral;
	public float turnMaxSlipAngle;
	public float turnMaxRoll;
	public float straightMaxPitch;
	public bool rolledOver;
	public bool spunOut;
	public float brakingDistance = -1f;
	public string diag = "";
	public string readValues = "";
	public string error = "";
}

[Serializable]
public class BenchOutput
{
	public List<BenchResult> results = new List<BenchResult>();
}

public class PhysicsBenchRunner
{
	private const float Spacing = 250f;

	private class Trial
	{
		public BenchResult r;
		public GameObject go;
		public Rigidbody rb;
		public Chassis chassis;
		public Engine engine;
		public Transmission4WD transmission;
		public SteeringControl steering;
		public Collider[] body;
		public WheelCollider[] wheels;
		public int stepsAtRest, scrapeStepsAtRest, stepsStraight, scrapeStepsStraight, stepsTurning;
		public float brakingStart = -1f;
		public float lastT = -1f;
		public Vector3 brakingPos;
	}

	private readonly List<Trial> _trials = new List<Trial>();
	private BenchConfig _config = new BenchConfig();
	private Collider _ground;
	private float _t0;
	private string _output;

	private bool _activated;

	public void Start()
	{
		Application.targetFrameRate = 30;
		_t0 = -1f;
		_output = PhysicsBench.Arg("-benchOutput") ?? Path.Combine(Application.dataPath, "../Temp/physics_bench.json");
		string cfg = PhysicsBench.Arg("-benchConfig");
		if (!string.IsNullOrEmpty(cfg) && File.Exists(cfg))
		{
			_config = JsonUtility.FromJson<BenchConfig>(File.ReadAllText(cfg));
		}
		string[] names = (_config.vehicles != null && _config.vehicles.Length > 0) ? _config.vehicles : PhysicsBench.Vehicles;

		GameObject ground = GameObject.CreatePrimitive(PrimitiveType.Cube);
		ground.name = "Ground";
		ground.transform.localScale = new Vector3(6000f, 2f, 6000f);
		ground.transform.position = new Vector3(0f, -1f, 0f);
		_ground = ground.GetComponent<Collider>();

		for (int i = 0; i < names.Length; i++)
		{
			try
			{
				_trials.Add(Spawn(names[i], new Vector3((i - names.Length / 2) * Spacing, 0f, -1500f)));
			}
			catch (Exception e)
			{
				_trials.Add(new Trial { r = new BenchResult { vehicle = names[i], error = e.ToString() } });
			}
		}
	}

	private void ActivateAll()
	{
		_activated = true;
		foreach (Trial p in _trials)
		{
			if (p.go == null) continue;
			try
			{
				Activate(p);
			}
			catch (Exception e)
			{
				p.r.error += e.ToString();
			}
		}
		_t0 = Time.time;
	}

	private Trial Spawn(string name, Vector3 pos)
	{
		string baseName = name.Split('#')[0];
		GameObject prefab = Resources.Load<GameObject>(baseName);
		if (prefab == null) throw new Exception("Resources/" + name + " does not exist");
		GameObject parent = new GameObject("Inactive_" + name);
		parent.SetActive(false);
		GameObject go = Object.Instantiate(prefab, parent.transform);
		go.name = name;

		// Strip everything that isn't driving physics (several passes because of RequireComponent).
		for (int pass = 0; pass < 4; pass++)
		{
			foreach (MonoBehaviour mb in go.GetComponentsInChildren<MonoBehaviour>(true))
			{
				if (mb is Chassis || mb is Engine || mb is Transmission4WD || mb is SteeringControl) continue;
				try { Object.DestroyImmediate(mb); } catch { }
			}
		}
		foreach (AudioSource a in go.GetComponentsInChildren<AudioSource>(true)) Object.DestroyImmediate(a);

		Trial p = new Trial();
		p.go = go;
		p.rb = go.GetComponent<Rigidbody>();
		p.chassis = go.GetComponent<Chassis>();
		p.engine = go.GetComponent<Engine>();
		p.transmission = go.GetComponent<Transmission4WD>();
		p.steering = go.GetComponent<SteeringControl>();
		p.r = new BenchResult { vehicle = name, mass = p.rb.mass, targetSpeed = p.engine.baseMaxSpeed };
		{
			WheelCollider w0 = go.GetComponentInChildren<WheelCollider>(true);
			WheelFrictionCurve f0 = w0.forwardFriction, s0 = w0.sidewaysFriction;
			p.r.readValues = string.Format("drag={0} angDrag={1} torque={2} brake={3} | {4}: mass={5} spring={6} damper={7} target={8} travel={9} forceApp={10} damping={11} fwd=({12},{13},{14},{15},{16}) side=({17},{18},{19},{20},{21})",
				p.rb.linearDamping, p.rb.angularDamping, p.engine.maximalTorque, p.chassis.maximalBrakeTorque, w0.name, w0.mass, w0.suspensionSpring.spring, w0.suspensionSpring.damper, w0.suspensionSpring.targetPosition, w0.suspensionDistance, w0.forceAppPointDistance, w0.wheelDampingRate,
				f0.extremumSlip, f0.extremumValue, f0.asymptoteSlip, f0.asymptoteValue, f0.stiffness, s0.extremumSlip, s0.extremumValue, s0.asymptoteSlip, s0.asymptoteValue, s0.stiffness);
		}

		foreach (WheelCollider wc in go.GetComponentsInChildren<WheelCollider>(true))
		{
			foreach (BenchWheel bw in _config.wheels)
			{
				if ((bw.vehicle == name || (bw.vehicle == baseName && !HasWheels(name))) && (bw.wheel == wc.gameObject.name || bw.wheel == "*")) ApplyWheel(wc, bw);
			}
		}
		foreach (BenchTweak a in _config.tweaks)
		{
			if (a.vehicle != name) continue;
			p.engine.maximalTorque *= a.torqueMult;
			if (a.stabilization >= 0f) p.chassis.stabilizationFactor = a.stabilization;
			if (a.drag >= 0f) p.rb.linearDamping = a.drag;
			if (a.angularDrag >= 0f) p.rb.angularDamping = a.angularDrag;
			if (a.maxSpeed > 0f) p.engine.baseMaxSpeed = a.maxSpeed;
			p.chassis.maximalBrakeTorque *= a.brakeMult;
		}

		// Place it with the wheels just above the ground.
		go.transform.SetParent(null, false);
		go.transform.position = pos;
		go.transform.rotation = Quaternion.identity;
		Physics.SyncTransforms();
		float minY = float.MaxValue;
		foreach (WheelCollider wc in go.GetComponentsInChildren<WheelCollider>(true))
		{
			Vector3 c = wc.transform.TransformPoint(wc.center);
			minY = Mathf.Min(minY, c.y - wc.suspensionDistance - wc.radius);
		}
		foreach (Collider c in go.GetComponentsInChildren<Collider>(true))
		{
			if (c is WheelCollider || c.isTrigger) continue;
			minY = Mathf.Min(minY, c.bounds.min.y);
		}
		go.transform.position = pos + Vector3.up * (0.3f - minY + pos.y);
		go.SetActive(false);
		Object.Destroy(parent);
		return p;
	}

	private bool HasWheels(string name)
	{
		foreach (BenchWheel bw in _config.wheels)
		{
			if (bw.vehicle == name) return true;
		}
		return false;
	}

	private static void ApplyWheel(WheelCollider wc, BenchWheel bw)
	{
		if (bw.fwd != null && bw.fwd.Length == 5) wc.forwardFriction = Curve(bw.fwd);
		if (bw.side != null && bw.side.Length == 5) wc.sidewaysFriction = Curve(bw.side);
		JointSpring s = wc.suspensionSpring;
		if (bw.spring >= 0f) s.spring = bw.spring;
		if (bw.damper >= 0f) s.damper = bw.damper;
		if (bw.target >= 0f) s.targetPosition = bw.target;
		wc.suspensionSpring = s;
		if (bw.forceApp > -998f) wc.forceAppPointDistance = bw.forceApp;
		if (bw.damping >= 0f) wc.wheelDampingRate = bw.damping;
		if (bw.suspension >= 0f) wc.suspensionDistance = bw.suspension;
		if (bw.mass > 0f) wc.mass = bw.mass;
	}

	private static WheelFrictionCurve Curve(float[] v)
	{
		WheelFrictionCurve c = new WheelFrictionCurve();
		c.extremumSlip = v[0];
		c.extremumValue = v[1];
		c.asymptoteSlip = v[2];
		c.asymptoteValue = v[3];
		c.stiffness = v[4];
		return c;
	}

	private void Activate(Trial p)
	{
		p.go.SetActive(true);
		List<Collider> body = new List<Collider>();
		foreach (Collider c in p.go.GetComponentsInChildren<Collider>())
		{
			if (!(c is WheelCollider) && !c.isTrigger) body.Add(c);
		}
		p.body = body.ToArray();
		// What VehiclePhysics.VehicleActivated (centre of mass and inertia) and CheckOwnership do.
		Transform com = p.chassis.centerOfMass;
		p.rb.centerOfMass = com.localPosition;
		p.rb.inertiaTensor = com.localScale * p.rb.mass;
		p.rb.inertiaTensorRotation = com.localRotation;
		typeof(VehiclePhysics).GetMethod("CheckOwnership", BindingFlags.NonPublic | BindingFlags.Instance).Invoke(p.chassis, null);
		p.wheels = p.go.GetComponentsInChildren<WheelCollider>(true);
		if (_config.substepsSpeed > 0f && p.wheels.Length > 0)
		{
			p.wheels[0].ConfigureVehicleSubsteps(_config.substepsSpeed, _config.substepsBelow, _config.substepsAbove);
		}
	}

	public void Tick()
	{
		if (!_activated)
		{
			ActivateAll();
			return;
		}
		Measure();
		if (_t0 < 0f) return;
		float t = Time.time - _t0;
		foreach (Trial p in _trials)
		{
			if (p.go == null || p.engine == null) continue;
			if (t < 4f)
			{
				p.engine.throttle = 0f;
			}
			else if (t < 24f)
			{
				p.engine.throttle = 1f;
				p.steering.directionAngle = 0f;
			}
			else if (t < 36f)
			{
				p.engine.throttle = 1f;
				Vector3 f = p.go.transform.forward;
				p.steering.directionAngle = Mathf.Atan2(f.x, f.z) * Mathf.Rad2Deg + 90f;
			}
			else
			{
				p.engine.throttle = 0f;
				p.steering.targetSteerAngle = 0f;
				p.chassis.brakeFactor = 1f;
			}
		}
		if (t > 48f)
		{
			Finish();
		}
	}

	private void Measure()
	{
		if (_t0 < 0f) return;
		float t = Time.time - _t0;
		foreach (Trial p in _trials)
		{
			if (p.go == null || p.rb == null) continue;
			BenchResult r = p.r;
			Vector3 v = p.rb.linearVelocity;
			Vector3 vh = new Vector3(v.x, 0f, v.z);
			float speed = vh.magnitude;
			Transform tr = p.go.transform;
			if (p.lastT == Time.fixedTime) continue;
			p.lastT = Time.fixedTime;
			bool scraping = false;
			foreach (Collider c in p.body)
			{
				if (c != null && c.enabled && c.bounds.min.y < 0.03f) { scraping = true; break; }
			}
			if (tr.up.y < 0.2f) r.rolledOver = true;
			if (t > 2f && t < 4f)
			{
				p.stepsAtRest++;
				if (scraping) p.scrapeStepsAtRest++;
				float sum = 0f;
				foreach (WheelCollider wc in p.wheels)
				{
					wc.GetWorldPose(out Vector3 pos, out Quaternion _);
					Vector3 top = wc.transform.TransformPoint(wc.center);
					float ext = Vector3.Dot(top - pos, wc.transform.up);
					float comp = 1f - Mathf.Clamp01(ext / Mathf.Max(0.001f, wc.suspensionDistance));
					sum += comp;
					r.maxCompression = Mathf.Max(r.maxCompression, comp);
				}
				r.avgCompression = sum / p.wheels.Length;
			}
			else if (t >= 4f && t < 24f)
			{
				float tt = t - 4f;
				p.stepsStraight++;
				if (scraping) p.scrapeStepsStraight++;
				r.topSpeed = Mathf.Max(r.topSpeed, speed);
				if (tt <= 10f) r.speed10s = speed;
				if (r.diag == "" && tt >= 18f)
				{
					System.Text.StringBuilder sb = new System.Text.StringBuilder();
					sb.AppendFormat("gear={0} engineRpm={1:F0} engineTorque={2:F0} | ", p.transmission.gear, p.engine.rpm, p.engine.torque);
					foreach (WheelCollider wc in p.wheels)
					{
						bool grounded = wc.GetGroundHit(out WheelHit h);
						sb.AppendFormat("[{0} torque={1:F0} brake={2:F0} rpm={3:F0} load={4:F0} sprung={5:F0} slipF={6:F2} slipS={7:F2}{8}] ", wc.name, wc.motorTorque, wc.brakeTorque, wc.rpm, h.force, wc.sprungMass, h.forwardSlip, h.sidewaysSlip, grounded ? "" : " AIR");
					}
					float totalLoad = 0f;
					foreach (WheelCollider wc in p.wheels)
					{
						if (wc.GetGroundHit(out WheelHit h2)) totalLoad += h2.force;
					}
					sb.AppendFormat(" | weight={0:F0} wheelLoad={1:F0} | ", p.rb.mass * -Physics.gravity.y, totalLoad);
					foreach (Collider c in p.body)
					{
						if (c != null && c.enabled) sb.AppendFormat("{{{0}:{1} minY={2:F2} layer={3}}} ", c.name, c.GetType().Name, c.bounds.min.y, LayerMask.LayerToName(c.gameObject.layer));
					}
					r.diag = sb.ToString();
				}
				if (r.t50 < 0f && speed >= 0.5f * r.targetSpeed) r.t50 = tt;
				if (r.t90 < 0f && speed >= 0.9f * r.targetSpeed) r.t90 = tt;
				float pitch = Mathf.Abs(Mathf.DeltaAngle(0f, tr.eulerAngles.x));
				r.straightMaxPitch = Mathf.Max(r.straightMaxPitch, pitch);
			}
			else if (t >= 27f && t < 36f)
			{
				p.stepsTurning++;
				float yaw = Mathf.Abs(p.rb.angularVelocity.y);
				r.turnSpeed += speed;
				r.turnYaw += yaw * Mathf.Rad2Deg;
				r.turnLateral += speed * yaw;
				if (speed > 3f)
				{
					float slipAngle = Vector3.Angle(new Vector3(tr.forward.x, 0f, tr.forward.z), vh);
					if (slipAngle > 90f) slipAngle = 180f - slipAngle;
					r.turnMaxSlipAngle = Mathf.Max(r.turnMaxSlipAngle, slipAngle);
					if (slipAngle > 60f) r.spunOut = true;
				}
				float roll = Mathf.Abs(Mathf.DeltaAngle(0f, tr.eulerAngles.z));
				r.turnMaxRoll = Mathf.Max(r.turnMaxRoll, roll);
			}
			else if (t >= 36f)
			{
				if (p.brakingStart < 0f)
				{
					p.brakingStart = t;
					p.brakingPos = p.rb.position;
				}
				if (r.brakingDistance < 0f && speed < 0.5f)
				{
					r.brakingDistance = Vector3.Distance(p.rb.position, p.brakingPos);
				}
			}
		}
	}

	private bool _finished;

	private void Finish()
	{
		if (_finished) return;
		_finished = true;
		BenchOutput output = new BenchOutput();
		foreach (Trial p in _trials)
		{
			BenchResult r = p.r;
			if (p.stepsAtRest > 0) r.scrapeAtRest = (float)p.scrapeStepsAtRest / p.stepsAtRest;
			if (p.stepsStraight > 0) r.scrapeStraight = (float)p.scrapeStepsStraight / p.stepsStraight;
			if (p.stepsTurning > 0)
			{
				r.turnSpeed /= p.stepsTurning;
				r.turnYaw /= p.stepsTurning;
				r.turnLateral /= p.stepsTurning;
			}
			output.results.Add(r);
		}
		File.WriteAllText(_output, JsonUtility.ToJson(output, true));
		Debug.Log("[PhysicsBench] results written to " + _output);
		if (Application.isBatchMode)
		{
			EditorApplication.Exit(0);
		}
		else
		{
			EditorApplication.ExitPlaymode();
		}
	}
}
