using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;

// Port addition: the room server for local Wi-Fi play, run by the hosting device (LanSession.StartHost).
// It does what Photon's LoadBalancing master and game servers did for this game, and nothing more:
// authenticate, create / join / leave rooms, actor numbers, room and player properties, events with
// receiver groups and target actors, and the room event cache (buffered RPCs, network instantiation).
//
// One thread accepts, one reader and one writer thread per client; all room logic runs on a single
// logic thread fed by a queue, so it needs no locks.
//
// Anyone on the network can connect while a match is hosted, so the server limits what a connection can
// cost: a few connections at once and per address, a whole Hello within seconds, a whole frame at least
// every 30 s (clients ping every second), small frames, payloads checked before they are deserialized
// (LanWire.CheckPayload), a bounded send queue for clients that stop reading, and a bounded event cache
// and property tables per room. A client that breaks a limit is dropped.
internal class LanRoomServer
{
	private const int MaxConnections = 16;

	// Per remote address. Connections from this device (the host itself) don't count.
	private const int MaxConnectionsPerAddress = 4;

	private const int HelloTimeoutMs = 5000;

	private const int IdleTimeoutMs = 30000;

	// The game's Hello is a few dozen bytes.
	private const int MaxHelloLength = 1024;

	private const int MaxQueuedFrames = 4096;

	// The room's event cache (buffered RPCs, network instantiation): a whole match stays far below these.
	private const int MaxCachedEvents = 2048;

	private const long MaxCachedBytes = 8L * 1024 * 1024;

	// Per property table (the room's, and each player's).
	private const int MaxPropertyKeys = 256;

	private const int MaxPropertyBytes = 64 * 1024;

	private class Client
	{
		public int Id;

		public TcpClient Tcp;

		public NetworkStream Stream;

		public readonly BlockingCollection<byte[]> Outgoing = new BlockingCollection<byte[]>();

		public bool GameRole;

		// The address this client reached us at; the room address handed back uses the same one.
		public string LocalAddress;

		public LanRoom Room;

		public int ActorNr;

		public bool Closed;

		// Remote address, for the per-address limit; null for this device's own connections.
		public string RemoteAddress;

		// LanPhotonPeer.LocalMs() when it connected, and when its last whole frame arrived. The watchdog
		// closes it when the Hello or the next frame is late, however slowly the bytes trickle in.
		public int ConnectedMs;

		public int LastFrameMs;

		public volatile bool Greeted;

		public void Send(byte[] frame)
		{
			if (!Outgoing.IsAddingCompleted)
			{
				if (Outgoing.Count >= MaxQueuedFrames)
				{
					// It stopped reading: drop it rather than queue without end. Its reader then fails and
					// the logic thread removes it from its room.
					Outgoing.CompleteAdding();
					try
					{
						Tcp.Close();
					}
					catch (Exception)
					{
					}
					return;
				}
				try
				{
					Outgoing.Add(frame);
				}
				catch (InvalidOperationException)
				{
				}
			}
		}
	}

	private class CachedEvent
	{
		public int Sender;

		public byte Code;

		// The event content's plain values (LanWire.PrimitiveSummary); the content itself stays opaque.
		public Hashtable Summary;

		public byte[] Frame;

		// What it costs to keep: the size of the operation that raised it.
		public int Bytes;
	}

	private class LanRoom
	{
		public string Name;

		public Hashtable Properties = new Hashtable();

		public readonly SortedDictionary<int, Client> Actors = new SortedDictionary<int, Client>();

		public readonly Dictionary<int, Hashtable> ActorProperties = new Dictionary<int, Hashtable>();

		public readonly List<CachedEvent> Cache = new List<CachedEvent>();

		public long CachedBytes;

		// Largest the cache got, logged when the room closes.
		public int PeakCachedEvents;

		public long PeakCachedBytes;

		public int NextActorNr = 1;

		public bool AutoCleanUp;

		public byte MaxPlayers
		{
			get
			{
				// Property values arrive packed (LanWire.Pack); these two are plain bytes and bools.
				object value = LanWire.UnpackPlainValue(Properties[byte.MaxValue]);
				return (value is byte) ? (byte)value : (byte)0;
			}
		}

		public bool IsOpen
		{
			get
			{
				object value = LanWire.UnpackPlainValue(Properties[(byte)253]);
				return !(value is bool) || (bool)value;
			}
		}
	}

	private struct Work
	{
		public Client Client;

		public byte Type;

		public byte[] Payload;
	}

	// A client that broke one of the limits; Handle drops it.
	private class LimitException : Exception
	{
		public LimitException(string message)
			: base(message)
		{
		}
	}

	// Photon return codes NetworkingPeer knows.
	private const short GameDoesNotExist = 32758;

	private const short GameFull = 32765;

	private const short GameClosed = 32764;

	private const short GameIdAlreadyExists = 32766;

	private const short NoRandomMatchFound = 32760;

	private readonly BlockingCollection<Work> _work = new BlockingCollection<Work>();

	private readonly Dictionary<string, LanRoom> _rooms = new Dictionary<string, LanRoom>();

	private readonly List<Client> _clients = new List<Client>();

	private TcpListener _listener;

	private volatile bool _running;

	private int _nextClientId;

	private int _connectionCount;

	// Every open connection, greeted or not, for the watchdog and the per-address limit.
	private readonly ConcurrentDictionary<int, Client> _connections = new ConcurrentDictionary<int, Client>();

	private Timer _watchdog;

	private string _advertisedAddress;

	public int Port { get; private set; }

	public bool IsRunning
	{
		get
		{
			return _running;
		}
	}

	// Actors in all rooms, for the host's lobby screen. Written by the logic thread.
	public volatile int ActorCount;

	public static int ServerTime
	{
		get
		{
			return LanPhotonPeer.LocalMs();
		}
	}

	public void Start(int port, string advertisedAddress)
	{
		Port = port;
		_advertisedAddress = advertisedAddress;
		_listener = new TcpListener(IPAddress.Any, port);
		_listener.Start();
		_running = true;
		_watchdog = new Timer(Watchdog, null, 1000, 1000);
		StartThread(AcceptLoop, "LanRoomServer accept");
		StartThread(LogicLoop, "LanRoomServer logic");
		UnityEngine.Debug.Log("[LAN] room server listening on " + advertisedAddress + ":" + port);
	}

	public void Stop()
	{
		if (!_running)
		{
			return;
		}
		_running = false;
		_watchdog.Dispose();
		try
		{
			_listener.Stop();
		}
		catch (Exception)
		{
		}
		_work.CompleteAdding();
		UnityEngine.Debug.Log("[LAN] room server stopped");
	}

	private static void StartThread(ThreadStart start, string name)
	{
		Thread thread = new Thread(start);
		thread.IsBackground = true;
		thread.Name = name;
		thread.Start();
	}

	private void AcceptLoop()
	{
		while (_running)
		{
			TcpClient tcp;
			try
			{
				tcp = _listener.AcceptTcpClient();
			}
			catch (Exception)
			{
				break;
			}
			if (Interlocked.Increment(ref _connectionCount) > MaxConnections)
			{
				Interlocked.Decrement(ref _connectionCount);
				UnityEngine.Debug.LogWarning("[LAN] connection refused: " + MaxConnections + " already open");
				try
				{
					tcp.Close();
				}
				catch (Exception)
				{
				}
				continue;
			}
			string remote = RemoteAddressOf(tcp);
			if (remote != null && ConnectionsFrom(remote) >= MaxConnectionsPerAddress)
			{
				Interlocked.Decrement(ref _connectionCount);
				UnityEngine.Debug.LogWarning("[LAN] connection refused: " + MaxConnectionsPerAddress + " already open from " + remote);
				try
				{
					tcp.Close();
				}
				catch (Exception)
				{
				}
				continue;
			}
			tcp.NoDelay = true;
			tcp.ReceiveTimeout = IdleTimeoutMs;
			tcp.SendTimeout = IdleTimeoutMs;
			Client client = new Client();
			client.Id = Interlocked.Increment(ref _nextClientId);
			client.Tcp = tcp;
			client.Stream = tcp.GetStream();
			client.RemoteAddress = remote;
			client.ConnectedMs = LanPhotonPeer.LocalMs();
			client.LastFrameMs = client.ConnectedMs;
			_connections[client.Id] = client;
			try
			{
				client.LocalAddress = ((IPEndPoint)tcp.Client.LocalEndPoint).Address.ToString();
			}
			catch (Exception)
			{
				client.LocalAddress = _advertisedAddress;
			}
			StartThread(() => ReaderLoop(client), "LanRoomServer reader " + client.Id);
			StartThread(() => WriterLoop(client), "LanRoomServer writer " + client.Id);
		}
	}

	// null for connections from this device.
	private static string RemoteAddressOf(TcpClient tcp)
	{
		try
		{
			IPEndPoint remote = (IPEndPoint)tcp.Client.RemoteEndPoint;
			IPEndPoint local = (IPEndPoint)tcp.Client.LocalEndPoint;
			if (IPAddress.IsLoopback(remote.Address) || remote.Address.Equals(local.Address))
			{
				return null;
			}
			return remote.Address.ToString();
		}
		catch (Exception)
		{
			return "unknown";
		}
	}

	private int ConnectionsFrom(string remote)
	{
		int count = 0;
		foreach (Client client in _connections.Values)
		{
			if (client.RemoteAddress == remote)
			{
				count++;
			}
		}
		return count;
	}

	// Once a second: closes connections whose Hello, or next whole frame, is late.
	private void Watchdog(object state)
	{
		int now = LanPhotonPeer.LocalMs();
		foreach (Client client in _connections.Values)
		{
			string late = null;
			if (!client.Greeted && now - client.ConnectedMs > HelloTimeoutMs)
			{
				late = "no Hello";
			}
			else if (client.Greeted && now - Volatile.Read(ref client.LastFrameMs) > IdleTimeoutMs)
			{
				late = "nothing";
			}
			if (late != null)
			{
				Client removed;
				_connections.TryRemove(client.Id, out removed);
				UnityEngine.Debug.LogWarning("[LAN] closing connection " + client.Id + " (" + (client.RemoteAddress ?? "this device") + "): " + late + " in time");
				try
				{
					client.Tcp.Close();
				}
				catch (Exception)
				{
				}
			}
		}
	}

	private void ReaderLoop(Client client)
	{
		try
		{
			while (_running)
			{
				byte type;
				byte[] payload;
				if (!LanWire.ReadFrame(client.Stream, out type, out payload, client.Greeted ? LanWire.MaxClientFrameLength : MaxHelloLength))
				{
					break;
				}
				Volatile.Write(ref client.LastFrameMs, LanPhotonPeer.LocalMs());
				if (!client.Greeted)
				{
					// The game's client always opens with Hello; anything else isn't the game.
					if (type != LanWire.Hello)
					{
						break;
					}
					client.Greeted = true;
				}
				if (type == LanWire.Ping)
				{
					// Answered right here so the clock estimate isn't delayed by the logic queue.
					int sent;
					int unused;
					LanWire.ReadInt32Pair(payload, out sent, out unused);
					client.Send(LanWire.Frame(LanWire.Pong, LanWire.Int32Pair(sent, ServerTime)));
					continue;
				}
				Enqueue(client, type, payload);
			}
		}
		catch (Exception)
		{
		}
		Client removed;
		_connections.TryRemove(client.Id, out removed);
		Interlocked.Decrement(ref _connectionCount);
		Enqueue(client, 0, null);
	}

	private void WriterLoop(Client client)
	{
		try
		{
			foreach (byte[] frame in client.Outgoing.GetConsumingEnumerable())
			{
				client.Stream.Write(frame, 0, frame.Length);
			}
		}
		catch (Exception)
		{
		}
		try
		{
			client.Tcp.Close();
		}
		catch (Exception)
		{
		}
	}

	private void Enqueue(Client client, byte type, byte[] payload)
	{
		try
		{
			_work.Add(new Work { Client = client, Type = type, Payload = payload });
		}
		catch (InvalidOperationException)
		{
			// Stopped.
		}
	}

	private void LogicLoop()
	{
		foreach (Work work in _work.GetConsumingEnumerable())
		{
			try
			{
				Handle(work);
			}
			catch (Exception ex)
			{
				UnityEngine.Debug.LogError("[LAN] server error: " + ex);
			}
		}
		foreach (Client client in _clients)
		{
			client.Outgoing.CompleteAdding();
		}
		_clients.Clear();
		_rooms.Clear();
		ActorCount = 0;
	}

	private void Handle(Work work)
	{
		Client client = work.Client;
		if (client.Closed)
		{
			return;
		}
		try
		{
			switch (work.Type)
			{
			case 0:
				Drop(client);
				break;
			case LanWire.Hello:
			{
				if (_clients.Contains(client))
				{
					throw new LimitException("a second Hello");
				}
				// The room server never needs the game's custom types (see LanWire.Pack).
				Hashtable hello = LanWire.ReadTable(work.Payload, false);
				client.GameRole = hello != null && "game".Equals(hello["role"]);
				_clients.Add(client);
				client.Send(LanWire.Frame(LanWire.Welcome, (byte[])null));
				break;
			}
			case LanWire.Operation:
			{
				Hashtable content = LanWire.ReadTable(work.Payload, false);
				if (content == null || !(content[(byte)0] is byte))
				{
					throw new LimitException("an operation without its code");
				}
				byte opCode = (byte)content[(byte)0];
				Hashtable parameters = (content[(byte)1] as Hashtable) ?? new Hashtable();
				HandleOperation(client, opCode, parameters, work.Payload.Length);
				break;
			}
			}
		}
		catch (Exception ex)
		{
			// A malformed operation (a missing or mistyped parameter) is refused like a broken limit.
			if (!(ex is LimitException) && !(ex is InvalidDataException) && !(ex is InvalidCastException) && !(ex is NullReferenceException) && !(ex is ArgumentException))
			{
				throw;
			}
			UnityEngine.Debug.LogWarning("[LAN] dropping connection " + client.Id + " (" + (client.RemoteAddress ?? "this device") + "): " + ex.Message);
			Drop(client);
			try
			{
				client.Tcp.Close();
			}
			catch (Exception)
			{
			}
		}
	}

	private void Drop(Client client)
	{
		client.Closed = true;
		Leave(client);
		_clients.Remove(client);
		client.Outgoing.CompleteAdding();
	}

	private void Respond(Client client, byte opCode, short returnCode, string message, Hashtable parameters)
	{
		Hashtable content = new Hashtable();
		content[(byte)0] = opCode;
		content[(byte)1] = returnCode;
		content[(byte)2] = message;
		content[(byte)3] = parameters ?? new Hashtable();
		client.Send(LanWire.Frame(LanWire.OperationResponse, content));
	}

	private static byte[] EventFrame(byte code, Hashtable parameters)
	{
		Hashtable content = new Hashtable();
		content[(byte)0] = code;
		content[(byte)1] = parameters;
		return LanWire.Frame(LanWire.Event, content);
	}

	private void HandleOperation(Client client, byte opCode, Hashtable p, int size)
	{
		switch (opCode)
		{
		case 230:
			// Authenticate.
			Respond(client, opCode, 0, null, null);
			break;
		case 229:
		{
			// Join lobby: the room list follows as event 230 (GameList).
			Respond(client, opCode, 0, null, null);
			Hashtable list = new Hashtable();
			foreach (LanRoom room in _rooms.Values)
			{
				Hashtable info = new Hashtable();
				info[byte.MaxValue] = room.MaxPlayers;
				info[(byte)253] = room.IsOpen;
				info[(byte)252] = (byte)room.Actors.Count;
				list[room.Name] = info;
			}
			Hashtable ev = new Hashtable();
			ev[(byte)222] = list;
			client.Send(EventFrame(230, ev));
			break;
		}
		case 228:
			// Leave lobby.
			Respond(client, opCode, 0, null, null);
			break;
		case 227:
		case 226:
		case 225:
			if (client.GameRole)
			{
				EnterRoom(client, opCode, p);
			}
			else
			{
				MatchOnMaster(client, opCode, p);
			}
			break;
		case 254:
			// Leave room.
			Leave(client);
			Respond(client, opCode, 0, null, null);
			break;
		case 253:
			RaiseEvent(client, p, size);
			break;
		case 252:
			SetProperties(client, p);
			break;
		case 251:
		{
			// Get properties.
			if (client.Room == null)
			{
				Respond(client, opCode, -3, "Not in a room", null);
				break;
			}
			Hashtable response = new Hashtable();
			response[(byte)249] = AllActorProperties(client.Room);
			response[(byte)248] = client.Room.Properties;
			Respond(client, opCode, 0, null, response);
			break;
		}
		default:
			Respond(client, opCode, -2, "Operation not supported on LAN", null);
			break;
		}
	}

	// Photon's master server: picks the room and sends the client on to the "game server", which here is
	// the same address with the game role marker.
	private void MatchOnMaster(Client client, byte opCode, Hashtable p)
	{
		string name = p[byte.MaxValue] as string;
		Hashtable response = new Hashtable();
		LanRoom room;
		switch (opCode)
		{
		case 227:
			if (string.IsNullOrEmpty(name))
			{
				name = Guid.NewGuid().ToString("N");
			}
			if (_rooms.ContainsKey(name))
			{
				Respond(client, opCode, GameIdAlreadyExists, "A game with this name already exists", null);
				return;
			}
			break;
		case 226:
		{
			short error = CanJoin(name, out room);
			if (error != 0)
			{
				Respond(client, opCode, error, "Can't join " + name, null);
				return;
			}
			break;
		}
		default:
		{
			Hashtable expected = p[(byte)248] as Hashtable;
			name = null;
			foreach (LanRoom candidate in _rooms.Values)
			{
				LanRoom unused;
				if (CanJoin(candidate.Name, out unused) == 0 && Matches(candidate.Properties, expected))
				{
					name = candidate.Name;
					break;
				}
			}
			if (name == null)
			{
				Respond(client, opCode, NoRandomMatchFound, "No match found", null);
				return;
			}
			break;
		}
		}
		response[byte.MaxValue] = name;
		response[(byte)230] = (client.LocalAddress ?? _advertisedAddress) + ":" + Port + LanWire.GameRoleSuffix;
		Respond(client, opCode, 0, null, response);
	}

	private short CanJoin(string name, out LanRoom room)
	{
		room = null;
		if (string.IsNullOrEmpty(name) || !_rooms.TryGetValue(name, out room))
		{
			return GameDoesNotExist;
		}
		if (!room.IsOpen)
		{
			return GameClosed;
		}
		if (room.MaxPlayers > 0 && room.Actors.Count >= room.MaxPlayers)
		{
			return GameFull;
		}
		return 0;
	}

	private static bool Matches(Hashtable properties, Hashtable expected)
	{
		if (expected == null)
		{
			return true;
		}
		foreach (DictionaryEntry entry in expected)
		{
			if (!properties.ContainsKey(entry.Key) || !LanWire.SameBytes(properties[entry.Key], entry.Value))
			{
				return false;
			}
		}
		return true;
	}

	// Photon's game server: create or join for real, then the join response, the join event and the cache.
	private void EnterRoom(Client client, byte opCode, Hashtable p)
	{
		string name = p[byte.MaxValue] as string;
		// Checked before anything changes, so a refused join leaves no room or actor behind.
		Hashtable actorProperties = new Hashtable();
		Hashtable joining = p[(byte)249] as Hashtable;
		if (joining != null)
		{
			MergeProperties(actorProperties, joining);
		}
		CheckPropertyTable(actorProperties);
		LanRoom room;
		if (opCode == 227)
		{
			if (string.IsNullOrEmpty(name) || _rooms.ContainsKey(name))
			{
				Respond(client, opCode, GameIdAlreadyExists, "A game with this name already exists", null);
				return;
			}
			room = new LanRoom();
			room.Name = name;
			Hashtable properties = p[(byte)248] as Hashtable;
			if (properties != null)
			{
				MergeProperties(room.Properties, properties);
			}
			CheckPropertyTable(room.Properties);
			object cleanUp = p[(byte)241];
			room.AutoCleanUp = cleanUp is bool && (bool)cleanUp;
			_rooms[name] = room;
		}
		else
		{
			short error = CanJoin(name, out room);
			if (error != 0)
			{
				Respond(client, opCode, error, "Can't join " + name, null);
				return;
			}
		}
		Leave(client);
		int actorNr = room.NextActorNr++;
		client.Room = room;
		client.ActorNr = actorNr;
		room.Actors[actorNr] = client;
		room.ActorProperties[actorNr] = actorProperties;
		UpdateActorCount();

		Hashtable response = new Hashtable();
		response[(byte)254] = actorNr;
		response[(byte)249] = AllActorProperties(room);
		response[(byte)248] = room.Properties;
		response[byte.MaxValue] = room.Name;
		Respond(client, opCode, 0, null, response);

		Hashtable join = new Hashtable();
		join[(byte)254] = actorNr;
		join[(byte)249] = actorProperties;
		join[(byte)252] = ActorList(room);
		byte[] joinFrame = EventFrame(byte.MaxValue, join);
		foreach (Client actor in room.Actors.Values)
		{
			actor.Send(joinFrame);
		}
		foreach (CachedEvent cached in room.Cache)
		{
			client.Send(cached.Frame);
		}
		UnityEngine.Debug.Log("[LAN] actor " + actorNr + " joined " + room.Name + " (" + room.Actors.Count + " in room)");
	}

	private void Leave(Client client)
	{
		LanRoom room = client.Room;
		if (room == null)
		{
			return;
		}
		int actorNr = client.ActorNr;
		client.Room = null;
		client.ActorNr = 0;
		room.Actors.Remove(actorNr);
		room.ActorProperties.Remove(actorNr);
		if (room.AutoCleanUp)
		{
			RemoveCached(room, (CachedEvent e) => e.Sender == actorNr);
		}
		UpdateActorCount();
		if (room.Actors.Count == 0)
		{
			_rooms.Remove(room.Name);
			UnityEngine.Debug.Log("[LAN] room " + room.Name + " closed (event cache peak: " + room.PeakCachedEvents + " events, " + room.PeakCachedBytes / 1024 + " KB)");
			return;
		}
		Hashtable leave = new Hashtable();
		leave[(byte)254] = actorNr;
		leave[(byte)252] = ActorList(room);
		byte[] frame = EventFrame(254, leave);
		foreach (Client actor in room.Actors.Values)
		{
			actor.Send(frame);
		}
		UnityEngine.Debug.Log("[LAN] actor " + actorNr + " left " + room.Name);
	}

	private void RaiseEvent(Client client, Hashtable p, int size)
	{
		LanRoom room = client.Room;
		if (room == null)
		{
			return;
		}
		byte code = (byte)p[(byte)244];
		// Opaque: only the receivers deserialize it (LanWire.Pack).
		byte[] data = p[(byte)245] as byte[];
		Hashtable summary = p[(byte)240] as Hashtable;
		int[] targets = p[(byte)252] as int[];
		byte cache = (p[(byte)247] is byte) ? (byte)p[(byte)247] : (byte)0;
		byte receivers = (p[(byte)246] is byte) ? (byte)p[(byte)246] : (byte)0;
		switch (cache)
		{
		case 3:
		case 6:
			// RemoveCache / RemoveFromRoomCache: code 0 means any code; targets filter by sender; data, when
			// given, must be contained in the cached event's data.
			RemoveCached(room, (CachedEvent e) => (code == 0 || e.Code == code) && (targets == null || Array.IndexOf(targets, e.Sender) >= 0) && (data == null || Contains(e.Summary, summary)));
			return;
		case 7:
			// RemoveFromRoomCacheForActorsLeft.
			RemoveCached(room, (CachedEvent e) => e.Sender != 0 && !room.Actors.ContainsKey(e.Sender));
			return;
		}
		Hashtable ev = new Hashtable();
		ev[(byte)254] = client.ActorNr;
		ev[(byte)245] = data;
		byte[] frame = EventFrame(code, ev);
		if (cache == 1 || cache == 2 || cache == 4 || cache == 5)
		{
			// AddToRoomCacheGlobal (5) belongs to the room and stays when the sender leaves.
			if (room.Cache.Count >= MaxCachedEvents || room.CachedBytes + size > MaxCachedBytes)
			{
				throw new LimitException("the room's event cache is full (" + room.Cache.Count + " events, " + room.CachedBytes / 1024 + " KB)");
			}
			room.Cache.Add(new CachedEvent { Sender = (cache == 5) ? 0 : client.ActorNr, Code = code, Summary = summary, Frame = frame, Bytes = size });
			room.CachedBytes += size;
			room.PeakCachedEvents = Math.Max(room.PeakCachedEvents, room.Cache.Count);
			room.PeakCachedBytes = Math.Max(room.PeakCachedBytes, room.CachedBytes);
		}
		if (targets != null)
		{
			foreach (int target in targets)
			{
				Client actor;
				if (room.Actors.TryGetValue(target, out actor))
				{
					actor.Send(frame);
				}
			}
			return;
		}
		switch (receivers)
		{
		case 1:
			foreach (Client actor in room.Actors.Values)
			{
				actor.Send(frame);
			}
			break;
		case 2:
			// Master client: the lowest actor number, as NetworkingPeer.CheckMasterClient picks it.
			foreach (Client actor in room.Actors.Values)
			{
				actor.Send(frame);
				break;
			}
			break;
		default:
			foreach (Client actor in room.Actors.Values)
			{
				if (actor != client)
				{
					actor.Send(frame);
				}
			}
			break;
		}
	}

	private static bool Contains(Hashtable data, Hashtable filter)
	{
		if (filter == null)
		{
			return true;
		}
		if (data == null)
		{
			return false;
		}
		foreach (DictionaryEntry entry in filter)
		{
			if (!data.ContainsKey(entry.Key) || !object.Equals(data[entry.Key], entry.Value))
			{
				return false;
			}
		}
		return true;
	}

	private void SetProperties(Client client, Hashtable p)
	{
		LanRoom room = client.Room;
		Hashtable properties = p[(byte)251] as Hashtable;
		if (room == null || properties == null)
		{
			Respond(client, 252, -3, "Not in a room", null);
			return;
		}
		int target = (p[(byte)254] is int) ? (int)p[(byte)254] : 0;
		Hashtable table = room.Properties;
		if (target > 0 && !room.ActorProperties.TryGetValue(target, out table))
		{
			Respond(client, 252, -2, "No such actor", null);
			return;
		}
		// Merged into a copy first, so a refused change leaves the table as it was.
		Hashtable merged = new Hashtable(table);
		MergeProperties(merged, properties);
		CheckPropertyTable(merged);
		MergeProperties(table, properties);
		Respond(client, 252, 0, null, null);
		bool broadcast = p[(byte)250] is bool && (bool)p[(byte)250];
		if (!broadcast)
		{
			return;
		}
		Hashtable ev = new Hashtable();
		ev[(byte)253] = target;
		ev[(byte)251] = properties;
		ev[(byte)254] = client.ActorNr;
		byte[] frame = EventFrame(253, ev);
		foreach (Client actor in room.Actors.Values)
		{
			if (actor != client)
			{
				actor.Send(frame);
			}
		}
	}

	private static void RemoveCached(LanRoom room, Predicate<CachedEvent> match)
	{
		room.Cache.RemoveAll((CachedEvent e) =>
		{
			if (!match(e))
			{
				return false;
			}
			room.CachedBytes -= e.Bytes;
			return true;
		});
	}

	// Values arrive packed (byte[]); keys are short strings or bytes.
	private static void CheckPropertyTable(Hashtable table)
	{
		if (table.Count > MaxPropertyKeys)
		{
			throw new LimitException("a property table of " + table.Count + " keys");
		}
		long bytes = 0;
		foreach (DictionaryEntry entry in table)
		{
			bytes += SizeOf(entry.Key) + SizeOf(entry.Value);
		}
		if (bytes > MaxPropertyBytes)
		{
			throw new LimitException("a property table of " + bytes / 1024 + " KB");
		}
	}

	private static int SizeOf(object value)
	{
		byte[] bytes = value as byte[];
		if (bytes != null)
		{
			return bytes.Length;
		}
		string text = value as string;
		return (text != null) ? text.Length * 2 : 8;
	}

	// A null value removes the key, as in Photon.
	private static void MergeProperties(Hashtable target, Hashtable changes)
	{
		foreach (DictionaryEntry entry in changes)
		{
			if (entry.Value == null)
			{
				target.Remove(entry.Key);
			}
			else
			{
				target[entry.Key] = entry.Value;
			}
		}
	}

	private static Hashtable AllActorProperties(LanRoom room)
	{
		Hashtable all = new Hashtable();
		foreach (KeyValuePair<int, Hashtable> pair in room.ActorProperties)
		{
			all[pair.Key] = pair.Value;
		}
		return all;
	}

	private static int[] ActorList(LanRoom room)
	{
		int[] list = new int[room.Actors.Count];
		room.Actors.Keys.CopyTo(list, 0);
		return list;
	}

	private void UpdateActorCount()
	{
		int count = 0;
		foreach (LanRoom room in _rooms.Values)
		{
			count += room.Actors.Count;
		}
		ActorCount = count;
	}
}
