using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net.Sockets;
using System.Threading;
using ExitGames.Client.Photon;

// Port addition: stands in for Photon's PhotonPeer (Plugins/Photon3Unity3D.dll) as the base class of
// LoadbalancingPeer. Glu's Photon Cloud servers are gone, so instead of Photon's UDP protocol this talks
// TCP to a LanRoomServer running on the hosting device (see LanSession). It keeps the PhotonPeer API the
// PUN code uses, so NetworkingPeer, PhotonNetwork and the game itself are unchanged.
//
// Threads: a connect/reader thread and a writer thread per connection. Everything they receive is queued
// and handed to the listener on the main thread from DispatchIncomingCommands(), like Photon does.
internal class LanPhotonPeer
{
	private class Incoming
	{
		public int Generation;

		public StatusCode? Status;

		// A response or event frame, decoded only when dispatched (see LanWire.Pack).
		public byte FrameType;

		public byte[] Payload;

		// LocalMs() from which it may be dispatched (simulated network jitter, see SimulatedJitterMs).
		public int ReadyAt;
	}

	// Test only (LanAutoTest -lanTestJitter): holds every received message back a random 0..N ms, in order,
	// to imitate a Wi-Fi link on a single computer. 0 in normal play.
	public static int SimulatedJitterMs;

	private static readonly Random JitterRandom = new Random();

	private int _lastReadyAt;

	private const int ConnectTimeoutMs = 5000;

	private const int PingIntervalMs = 1000;

	// No frame at all (pongs included) for this long and the host is considered gone.
	private const int ReceiveTimeoutMs = 10000;

	private static readonly Stopwatch Clock = Stopwatch.StartNew();

	private readonly ConcurrentQueue<Incoming> _incoming = new ConcurrentQueue<Incoming>();

	private readonly object _lock = new object();

	private TcpClient _client;

	private NetworkStream _stream;

	private BlockingCollection<byte[]> _outgoing;

	private int _generation;

	private volatile PeerStateValue _peerState = PeerStateValue.Disconnected;

	private int _lastReceiveMs;

	private int _roundTripTime;

	private int _roundTripTimeVariance;

	private int _bestRoundTrip = int.MaxValue;

	private int _serverTimeOffset;

	private bool _timeSynced;

	// The clock offset carries over a reconnect to the same host (master -> room), so time doesn't jump.
	private string _timeSyncedHost;

	public DebugLevel DebugOut { get; set; }

	public IPhotonPeerListener Listener { get; set; }

	public PeerStateValue PeerState
	{
		get
		{
			return _peerState;
		}
	}

	public string ServerAddress { get; private set; }

	public bool IsEncryptionAvailable
	{
		get
		{
			return true;
		}
	}

	// Kept for PhotonNetwork.isMessageQueueRunning; sends never wait for the main thread here.
	public bool IsSendingOnlyAcks { get; set; }

	public int LimitOfUnreliableCommands { get; set; }

	public bool TrafficStatsEnabled { get; set; }

	public long TrafficStatsElapsedMs
	{
		get
		{
			return 0L;
		}
	}

	public TrafficStats TrafficStatsIncoming
	{
		get
		{
			return null;
		}
	}

	public TrafficStats TrafficStatsOutgoing
	{
		get
		{
			return null;
		}
	}

	public TrafficStatsGameLevel TrafficStatsGameLevel { get; private set; }

	public bool IsSimulationEnabled { get; set; }

	public NetworkSimulationSet NetworkSimulationSettings { get; private set; }

	public int RoundTripTime
	{
		get
		{
			return _roundTripTime;
		}
	}

	public int RoundTripTimeVariance
	{
		get
		{
			return _roundTripTimeVariance;
		}
	}

	public int LocalTimeInMilliSeconds
	{
		get
		{
			return LocalMs();
		}
	}

	// The host's clock (LanRoomServer.ServerTime), estimated from ping round trips.
	public int ServerTimeInMilliSeconds
	{
		get
		{
			lock (_lock)
			{
				return LocalMs() + (_timeSynced ? _serverTimeOffset : 0);
			}
		}
	}

	public LanPhotonPeer(IPhotonPeerListener listener, ConnectionProtocol protocolType)
	{
		Listener = listener;
		DebugOut = DebugLevel.ERROR;
		TrafficStatsGameLevel = new TrafficStatsGameLevel();
		NetworkSimulationSettings = new NetworkSimulationSet();
	}

	public static bool RegisterType(Type customType, byte code, SerializeMethod serializeMethod, DeserializeMethod constructor)
	{
		return PhotonPeer.RegisterType(customType, code, serializeMethod, constructor);
	}

	internal static int LocalMs()
	{
		return (int)Clock.ElapsedMilliseconds;
	}

	public virtual bool Connect(string serverAddress, string applicationName)
	{
		return Connect(serverAddress, applicationName, 0);
	}

	public virtual bool Connect(string serverAddress, string applicationName, byte node)
	{
		if (_peerState != PeerStateValue.Disconnected)
		{
			return false;
		}
		string host;
		int port;
		bool gameRole;
		if (!LanWire.ParseAddress(serverAddress, out host, out port, out gameRole))
		{
			return false;
		}
		ServerAddress = serverAddress;
		_peerState = PeerStateValue.Connecting;
		int generation = Interlocked.Increment(ref _generation);
		BlockingCollection<byte[]> outgoing = new BlockingCollection<byte[]>();
		lock (_lock)
		{
			_outgoing = outgoing;
			_roundTripTime = 0;
			_roundTripTimeVariance = 0;
			_bestRoundTrip = int.MaxValue;
			if (_timeSyncedHost != host)
			{
				_timeSynced = false;
				_timeSyncedHost = host;
			}
		}
		Thread thread = new Thread(() => ConnectionThread(generation, host, port, gameRole, outgoing));
		thread.IsBackground = true;
		thread.Name = "LanPhotonPeer";
		thread.Start();
		return true;
	}

	public virtual void Disconnect()
	{
		if (_peerState == PeerStateValue.Disconnected)
		{
			return;
		}
		_peerState = PeerStateValue.Disconnecting;
		int generation = Interlocked.Increment(ref _generation);
		CloseConnection();
		_incoming.Enqueue(new Incoming { Generation = generation, Status = StatusCode.Disconnect });
	}

	public virtual void StopThread()
	{
		Disconnect();
	}

	public virtual void FetchServerTimestamp()
	{
	}

	// Nothing to negotiate on a LAN; NetworkingPeer then authenticates as it would after real encryption.
	public bool EstablishEncryption()
	{
		_incoming.Enqueue(new Incoming { Generation = _generation, Status = StatusCode.EncryptionEstablished });
		return true;
	}

	public virtual void Service()
	{
		while (DispatchIncomingCommands())
		{
		}
		SendOutgoingCommands();
	}

	// Frames go out from the writer thread as soon as they are queued.
	public virtual bool SendOutgoingCommands()
	{
		return false;
	}

	public virtual bool DispatchIncomingCommands()
	{
		Incoming item;
		while (_incoming.TryPeek(out item) && (item.ReadyAt == 0 || item.ReadyAt <= LocalMs()) && _incoming.TryDequeue(out item))
		{
			// Leftovers from a connection that was closed in the meantime.
			if (item.Generation != _generation)
			{
				continue;
			}
			if (item.Status.HasValue)
			{
				StatusCode status = item.Status.Value;
				if (status == StatusCode.Connect)
				{
					_peerState = PeerStateValue.Connected;
				}
				else if (status != StatusCode.EncryptionEstablished)
				{
					// Every other status here ends the connection. The state changes before the listener
					// runs, because NetworkingPeer reconnects (master -> room) from inside the callback, and
					// the generation moves on so a second report of the same loss (reader and writer) is dropped.
					_peerState = PeerStateValue.Disconnected;
					Interlocked.Increment(ref _generation);
					CloseConnection();
				}
				Listener.OnStatusChanged(status);
			}
			else if (item.FrameType == LanWire.OperationResponse)
			{
				OperationResponse response = Decode(item.Payload, DecodeResponse);
				if (response != null)
				{
					Listener.OnOperationResponse(response);
				}
			}
			else if (item.FrameType == LanWire.Event)
			{
				EventData photonEvent = Decode(item.Payload, DecodeEvent);
				if (photonEvent != null)
				{
					Listener.OnEvent(photonEvent);
				}
			}
			return !_incoming.IsEmpty;
		}
		return false;
	}

	public string VitalStatsToString(bool all)
	{
		return string.Format("LAN {0} rtt:{1}", ServerAddress, _roundTripTime);
	}

	public void TrafficStatsReset()
	{
	}

	public virtual bool OpCustom(byte customOpCode, Dictionary<byte, object> customOpParameters, bool sendReliable)
	{
		return OpCustom(customOpCode, customOpParameters, sendReliable, 0, false);
	}

	public virtual bool OpCustom(byte customOpCode, Dictionary<byte, object> customOpParameters, bool sendReliable, byte channelId)
	{
		return OpCustom(customOpCode, customOpParameters, sendReliable, channelId, false);
	}

	public virtual bool OpCustom(byte customOpCode, Dictionary<byte, object> customOpParameters, bool sendReliable, byte channelId, bool encrypt)
	{
		if (_peerState != PeerStateValue.Connected)
		{
			return false;
		}
		Hashtable parameters = LanWire.ToTable(customOpParameters);
		switch (customOpCode)
		{
		case 253:
		{
			// RaiseEvent: the content goes as one opaque blob, plus its plain values for cache filters.
			Hashtable data = parameters[(byte)245] as Hashtable;
			parameters[(byte)245] = (data != null) ? Protocol.Serialize(data) : null;
			parameters[(byte)240] = LanWire.PrimitiveSummary(data);
			break;
		}
		case 252:
			parameters[(byte)251] = LanWire.Pack(parameters[(byte)251] as Hashtable);
			break;
		case 227:
		case 226:
		case 225:
			parameters[(byte)248] = LanWire.Pack(parameters[(byte)248] as Hashtable);
			parameters[(byte)249] = LanWire.Pack(parameters[(byte)249] as Hashtable);
			break;
		}
		Hashtable content = new Hashtable();
		content[(byte)0] = customOpCode;
		content[(byte)1] = parameters;
		return Send(LanWire.Frame(LanWire.Operation, content));
	}

	// A message that is malformed, or that LanWire.CheckPayload refuses, is logged and dropped: it can only
	// come from a broken or hostile peer, and the game would fail on it anyway.
	private static T Decode<T>(byte[] payload, Func<byte[], T> decode) where T : class
	{
		try
		{
			return decode(payload);
		}
		catch (Exception ex)
		{
			if (!(ex is InvalidDataException) && !(ex is InvalidCastException) && !(ex is NullReferenceException) && !(ex is ArgumentException) && !(ex is IndexOutOfRangeException))
			{
				throw;
			}
			UnityEngine.Debug.LogWarning("[LAN] dropped a message from the host: " + ex.Message);
			return null;
		}
	}

	// Main thread, in order: PhotonPlayer / PhotonViewID values resolve against the game's current state.
	// The frame itself is built by the room server from plain values and packed byte[]s, so it never holds
	// custom types; the packed values do, and LanWire.UnpackValue checks them too.
	private static OperationResponse DecodeResponse(byte[] payload)
	{
		Hashtable content = LanWire.ReadTable(payload, false);
		OperationResponse response = new OperationResponse();
		response.OperationCode = (byte)content[(byte)0];
		response.ReturnCode = (short)content[(byte)1];
		response.DebugMessage = content[(byte)2] as string;
		response.Parameters = LanWire.ToParameters(content[(byte)3] as Hashtable);
		if (response.Parameters.ContainsKey(249))
		{
			response.Parameters[249] = LanWire.UnpackActors(response.Parameters[249]);
		}
		if (response.Parameters.ContainsKey(248))
		{
			response.Parameters[248] = LanWire.Unpack(response.Parameters[248]);
		}
		return response;
	}

	private static EventData DecodeEvent(byte[] payload)
	{
		Hashtable content = LanWire.ReadTable(payload, false);
		EventData photonEvent = new EventData();
		photonEvent.Code = (byte)content[(byte)0];
		photonEvent.Parameters = LanWire.ToParameters(content[(byte)1] as Hashtable);
		switch (photonEvent.Code)
		{
		case 255:
			// Join: the joining actor's properties.
			photonEvent.Parameters[249] = LanWire.Unpack(photonEvent.Parameters[249]);
			break;
		case 253:
			// Properties changed.
			photonEvent.Parameters[251] = LanWire.Unpack(photonEvent.Parameters[251]);
			break;
		case 230:
		case 229:
			// Room lists are built by the server from plain values.
			break;
		default:
			if (photonEvent.Parameters.ContainsKey(245))
			{
				photonEvent.Parameters[245] = LanWire.UnpackValue(photonEvent.Parameters[245]);
			}
			break;
		}
		return photonEvent;
	}

	public virtual bool OpCustom(OperationRequest operationRequest, bool sendReliable, byte channelId, bool encrypt)
	{
		return OpCustom(operationRequest.OperationCode, operationRequest.Parameters, sendReliable, channelId, encrypt);
	}

	private bool Send(byte[] frame)
	{
		BlockingCollection<byte[]> outgoing;
		lock (_lock)
		{
			outgoing = _outgoing;
		}
		if (outgoing == null)
		{
			return false;
		}
		try
		{
			outgoing.Add(frame);
			return true;
		}
		catch (InvalidOperationException)
		{
			return false;
		}
	}

	private void CloseConnection()
	{
		TcpClient client;
		BlockingCollection<byte[]> outgoing;
		lock (_lock)
		{
			client = _client;
			outgoing = _outgoing;
			_client = null;
			_stream = null;
			_outgoing = null;
		}
		if (outgoing != null)
		{
			outgoing.CompleteAdding();
		}
		if (client != null)
		{
			try
			{
				client.Close();
			}
			catch (Exception)
			{
			}
		}
	}

	private void Fail(int generation, StatusCode status)
	{
		if (generation == _generation)
		{
			_incoming.Enqueue(new Incoming { Generation = generation, Status = status });
		}
	}

	private void ConnectionThread(int generation, string host, int port, bool gameRole, BlockingCollection<byte[]> outgoing)
	{
		TcpClient client = new TcpClient();
		client.NoDelay = true;
		try
		{
			IAsyncResult connecting = client.BeginConnect(host, port, null, null);
			if (!connecting.AsyncWaitHandle.WaitOne(ConnectTimeoutMs) || !client.Connected)
			{
				client.Close();
				Fail(generation, StatusCode.ExceptionOnConnect);
				return;
			}
			client.EndConnect(connecting);
		}
		catch (Exception ex)
		{
			UnityEngine.Debug.LogWarning("[LAN] connect to " + host + ":" + port + " failed: " + ex.Message);
			client.Close();
			Fail(generation, StatusCode.ExceptionOnConnect);
			return;
		}
		NetworkStream stream = client.GetStream();
		lock (_lock)
		{
			if (generation != _generation)
			{
				client.Close();
				return;
			}
			_client = client;
			_stream = stream;
		}
		Hashtable hello = new Hashtable();
		hello["role"] = gameRole ? "game" : "master";
		outgoing.Add(LanWire.Frame(LanWire.Hello, hello));
		Thread writer = new Thread(() => WriterThread(generation, stream, outgoing));
		writer.IsBackground = true;
		writer.Name = "LanPhotonPeer writer";
		writer.Start();
		Interlocked.Exchange(ref _lastReceiveMs, LocalMs());
		ReaderLoop(generation, stream);
	}

	private void WriterThread(int generation, NetworkStream stream, BlockingCollection<byte[]> outgoing)
	{
		int nextPing = LocalMs();
		try
		{
			while (!outgoing.IsCompleted)
			{
				byte[] frame;
				if (outgoing.TryTake(out frame, 100))
				{
					stream.Write(frame, 0, frame.Length);
				}
				int now = LocalMs();
				if (now - nextPing >= 0)
				{
					nextPing = now + PingIntervalMs;
					byte[] ping = LanWire.Frame(LanWire.Ping, LanWire.Int32Pair(now, 0));
					stream.Write(ping, 0, ping.Length);
				}
				if (now - Interlocked.CompareExchange(ref _lastReceiveMs, 0, 0) > ReceiveTimeoutMs)
				{
					UnityEngine.Debug.LogWarning("[LAN] no data from the host for " + ReceiveTimeoutMs / 1000 + " s");
					Fail(generation, StatusCode.TimeoutDisconnect);
					return;
				}
			}
		}
		catch (Exception)
		{
			// The reader sees the closed stream too and reports it.
		}
	}

	private void ReaderLoop(int generation, NetworkStream stream)
	{
		bool welcomed = false;
		try
		{
			while (true)
			{
				byte type;
				byte[] payload;
				if (!LanWire.ReadFrame(stream, out type, out payload))
				{
					break;
				}
				Interlocked.Exchange(ref _lastReceiveMs, LocalMs());
				switch (type)
				{
				case LanWire.Welcome:
					if (!welcomed)
					{
						welcomed = true;
						_incoming.Enqueue(new Incoming { Generation = generation, Status = StatusCode.Connect });
					}
					break;
				case LanWire.Pong:
					OnPong(payload);
					break;
				case LanWire.OperationResponse:
				case LanWire.Event:
					Incoming received = new Incoming { Generation = generation, FrameType = type, Payload = payload };
					if (SimulatedJitterMs > 0)
					{
						received.ReadyAt = Math.Max(_lastReadyAt, LocalMs() + JitterRandom.Next(SimulatedJitterMs + 1));
						_lastReadyAt = received.ReadyAt;
					}
					_incoming.Enqueue(received);
					break;
				}
			}
		}
		catch (Exception ex)
		{
			if (generation == _generation)
			{
				UnityEngine.Debug.LogWarning("[LAN] connection lost: " + ex.Message);
			}
		}
		Fail(generation, welcomed ? StatusCode.DisconnectByServer : StatusCode.ExceptionOnConnect);
	}

	private void OnPong(byte[] payload)
	{
		int sent;
		int serverTime;
		LanWire.ReadInt32Pair(payload, out sent, out serverTime);
		int now = LocalMs();
		int rtt = Math.Max(0, now - sent);
		lock (_lock)
		{
			if (_roundTripTime == 0)
			{
				_roundTripTime = rtt;
			}
			else
			{
				_roundTripTimeVariance = (_roundTripTimeVariance * 3 + Math.Abs(rtt - _roundTripTime)) / 4;
				_roundTripTime = (_roundTripTime * 3 + rtt) / 4;
			}
			// The fastest round trip gives the most accurate offset; slowly forget it so drift is followed.
			_bestRoundTrip += 1;
			if (rtt <= _bestRoundTrip || !_timeSynced)
			{
				_bestRoundTrip = rtt;
				_serverTimeOffset = serverTime + rtt / 2 - now;
				_timeSynced = true;
			}
		}
	}
}
