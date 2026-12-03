using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using ExitGames.Client.Photon;

// Port addition: wire format shared by LanPhotonPeer (client) and LanRoomServer (host) for local Wi-Fi play.
//
// TCP, one frame per message: int32 big-endian length (type byte + payload), type byte, payload.
// Payloads are Photon's own serialization (Protocol.Serialize), so every type the game already sends
// through Photon (Hashtable, arrays, Vector3, PhotonPlayer, PhotonViewID...) travels unchanged.
internal static class LanWire
{
	public const int DefaultPort = 5055;

	// Client -> host.
	public const byte Hello = 1;

	public const byte Operation = 2;

	public const byte Ping = 5;

	// Host -> client.
	public const byte Welcome = 10;

	public const byte OperationResponse = 11;

	public const byte Event = 12;

	public const byte Pong = 13;

	// Marks the address the master hands out for the room ("game server" role in Photon's terms).
	public const string GameRoleSuffix = "#game";

	// Largest frame a client accepts from the host (join responses carry the room's event cache).
	public const int MaxFrameLength = 4 * 1024 * 1024;

	// Largest frame the host accepts from a client: operations, events and pings are a few KB at most.
	public const int MaxClientFrameLength = 256 * 1024;

	public static byte[] Frame(byte type, byte[] payload)
	{
		int length = 1 + ((payload != null) ? payload.Length : 0);
		byte[] frame = new byte[4 + length];
		frame[0] = (byte)(length >> 24);
		frame[1] = (byte)(length >> 16);
		frame[2] = (byte)(length >> 8);
		frame[3] = (byte)length;
		frame[4] = type;
		if (payload != null)
		{
			Buffer.BlockCopy(payload, 0, frame, 5, payload.Length);
		}
		return frame;
	}

	public static byte[] Frame(byte type, Hashtable content)
	{
		return Frame(type, Protocol.Serialize(content));
	}

	// Blocks until a whole frame arrives. Returns false when the connection closed.
	public static bool ReadFrame(Stream stream, out byte type, out byte[] payload)
	{
		return ReadFrame(stream, out type, out payload, MaxFrameLength);
	}

	public static bool ReadFrame(Stream stream, out byte type, out byte[] payload, int maxLength)
	{
		type = 0;
		payload = null;
		byte[] header = new byte[4];
		if (!ReadExactly(stream, header, 4))
		{
			return false;
		}
		int length = (header[0] << 24) | (header[1] << 16) | (header[2] << 8) | header[3];
		if (length < 1 || length > maxLength)
		{
			throw new IOException("Bad frame length " + length);
		}
		byte[] body = new byte[length];
		if (!ReadExactly(stream, body, length))
		{
			return false;
		}
		type = body[0];
		payload = new byte[length - 1];
		Buffer.BlockCopy(body, 1, payload, 0, payload.Length);
		return true;
	}

	private static bool ReadExactly(Stream stream, byte[] buffer, int count)
	{
		int read = 0;
		while (read < count)
		{
			int n = stream.Read(buffer, read, count - read);
			if (n <= 0)
			{
				return false;
			}
			read += n;
		}
		return true;
	}

	// Every payload from the network goes through IsSafe before Photon deserializes it (see PayloadCheck).
	// allowCustom: whether the game's custom types (Vector3, PhotonPlayer...) may appear; the room server
	// never needs them, and deserializing them there would touch the game's state from its own thread.
	public static Hashtable ReadTable(byte[] payload, bool allowCustom)
	{
		CheckPayload(payload, allowCustom);
		return Protocol.Deserialize(payload) as Hashtable;
	}

	public static void CheckPayload(byte[] payload, bool allowCustom)
	{
		string problem = PayloadCheck.Problem(payload, allowCustom);
		if (problem != null)
		{
			throw new InvalidDataException("refused a network message: " + problem);
		}
	}

	public static byte[] Int32Pair(int a, int b)
	{
		byte[] data = new byte[8];
		int offset = 0;
		Protocol.Serialize(a, data, ref offset);
		Protocol.Serialize(b, data, ref offset);
		return data;
	}

	public static void ReadInt32Pair(byte[] data, out int a, out int b)
	{
		int offset = 0;
		Protocol.Deserialize(out a, data, ref offset);
		Protocol.Deserialize(out b, data, ref offset);
	}

	// Photon's operations and events carry Dictionary<byte, object>; on the wire they are Hashtables.
	public static Hashtable ToTable(Dictionary<byte, object> parameters)
	{
		Hashtable table = new Hashtable();
		if (parameters != null)
		{
			foreach (KeyValuePair<byte, object> pair in parameters)
			{
				table[pair.Key] = pair.Value;
			}
		}
		return table;
	}

	public static Dictionary<byte, object> ToParameters(Hashtable table)
	{
		Dictionary<byte, object> parameters = new Dictionary<byte, object>();
		if (table != null)
		{
			foreach (DictionaryEntry entry in table)
			{
				parameters[(byte)entry.Key] = entry.Value;
			}
		}
		return parameters;
	}

	// Game data goes through the host opaque. Photon's custom types (PhotonPlayer, PhotonViewID) are resolved
	// against the receiving game's state when deserialized, so only the receiver, on its main thread and in
	// order, may deserialize them; the room server never does. Event content travels as one serialized
	// byte[], and property tables as key -> serialized value (the server still sees the keys to merge them).
	public static Hashtable Pack(Hashtable values)
	{
		if (values == null)
		{
			return null;
		}
		Hashtable packed = new Hashtable();
		foreach (DictionaryEntry entry in values)
		{
			packed[entry.Key] = (entry.Value == null) ? null : Protocol.Serialize(entry.Value);
		}
		return packed;
	}

	public static Hashtable Unpack(object packed)
	{
		Hashtable table = packed as Hashtable;
		if (table == null)
		{
			return null;
		}
		Hashtable values = new Hashtable();
		foreach (DictionaryEntry entry in table)
		{
			values[entry.Key] = UnpackValue(entry.Value);
		}
		return values;
	}

	public static object UnpackValue(object value)
	{
		byte[] bytes = value as byte[];
		if (bytes == null)
		{
			return value;
		}
		CheckPayload(bytes, true);
		return Protocol.Deserialize(bytes);
	}

	// For the room server: a packed value that must be a plain one (a byte, a bool...); null otherwise.
	public static object UnpackPlainValue(object value)
	{
		byte[] bytes = value as byte[];
		if (bytes == null)
		{
			return value;
		}
		return (PayloadCheck.Problem(bytes, false) == null) ? Protocol.Deserialize(bytes) : null;
	}

	// actorNr -> packed properties, as in join responses.
	public static Hashtable UnpackActors(object packed)
	{
		Hashtable table = packed as Hashtable;
		if (table == null)
		{
			return null;
		}
		Hashtable actors = new Hashtable();
		foreach (DictionaryEntry entry in table)
		{
			actors[entry.Key] = Unpack(entry.Value);
		}
		return actors;
	}

	// The plain values of an event's content (ints, strings...), which the server may look at to match
	// RemoveFromRoomCache filters such as "instantiation id 7" or "view id 1001".
	public static Hashtable PrimitiveSummary(Hashtable data)
	{
		if (data == null)
		{
			return null;
		}
		Hashtable summary = new Hashtable();
		foreach (DictionaryEntry entry in data)
		{
			object v = entry.Value;
			if (v is int || v is short || v is byte || v is long || v is bool || v is string || v is float)
			{
				summary[entry.Key] = v;
			}
		}
		return summary;
	}

	public static bool SameBytes(object a, object b)
	{
		byte[] x = a as byte[];
		byte[] y = b as byte[];
		if (x == null || y == null)
		{
			return object.Equals(a, b);
		}
		if (x.Length != y.Length)
		{
			return false;
		}
		for (int i = 0; i < x.Length; i++)
		{
			if (x[i] != y[i])
			{
				return false;
			}
		}
		return true;
	}

	// "192.168.1.20:5055#game" -> host, port, role.
	public static bool ParseAddress(string address, out string host, out int port, out bool gameRole)
	{
		host = null;
		port = DefaultPort;
		gameRole = false;
		if (string.IsNullOrEmpty(address))
		{
			return false;
		}
		if (address.EndsWith(GameRoleSuffix))
		{
			gameRole = true;
			address = address.Substring(0, address.Length - GameRoleSuffix.Length);
		}
		int colon = address.LastIndexOf(':');
		if (colon > 0)
		{
			int parsed;
			if (!int.TryParse(address.Substring(colon + 1), out parsed))
			{
				return false;
			}
			port = parsed;
			address = address.Substring(0, colon);
		}
		host = address.Trim();
		return host.Length > 0;
	}

	// This device's address on the local network, for the host to show. Prefers Wi-Fi (en0 on iOS).
	public static string LocalAddress()
	{
		string fallback = null;
		try
		{
			foreach (NetworkInterface nic in NetworkInterface.GetAllNetworkInterfaces())
			{
				if (nic.OperationalStatus != OperationalStatus.Up || nic.NetworkInterfaceType == NetworkInterfaceType.Loopback)
				{
					continue;
				}
				foreach (UnicastIPAddressInformation info in nic.GetIPProperties().UnicastAddresses)
				{
					IPAddress ip = info.Address;
					if (ip.AddressFamily != AddressFamily.InterNetwork || IPAddress.IsLoopback(ip) || ip.ToString().StartsWith("169.254."))
					{
						continue;
					}
					if (nic.Name == "en0" || nic.Name.StartsWith("wl"))
					{
						return ip.ToString();
					}
					if (fallback == null && IsPrivate(ip))
					{
						fallback = ip.ToString();
					}
				}
			}
		}
		catch (Exception)
		{
		}
		if (fallback != null)
		{
			return fallback;
		}
		// The interface the system would route through; connecting a UDP socket sends nothing.
		try
		{
			using (Socket socket = new Socket(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp))
			{
				socket.Connect("10.255.255.255", 9);
				return ((IPEndPoint)socket.LocalEndPoint).Address.ToString();
			}
		}
		catch (Exception)
		{
			return null;
		}
	}

	// iOS asks for local network access the first time an app sends something to the LAN, and blocks LAN
	// traffic until the player allows it. The host only talks to itself through 127.0.0.1, so it sends one
	// harmless datagram to the router (x.x.x.1, discard port) to bring the prompt up while it waits.
	public static void RequestLocalNetworkAccess(string localAddress)
	{
		IPAddress ip;
		if (string.IsNullOrEmpty(localAddress) || !IPAddress.TryParse(localAddress, out ip))
		{
			return;
		}
		try
		{
			byte[] b = ip.GetAddressBytes();
			b[3] = 1;
			using (UdpClient udp = new UdpClient())
			{
				udp.Send(new byte[1], 1, new IPEndPoint(new IPAddress(b), 9));
			}
		}
		catch (Exception)
		{
		}
	}

	// Photon's Protocol.Deserialize trusts its input. Nesting is unbounded, so a message of a few hundred
	// KB nested deep enough overflows the stack (under IL2CPP that ends the app), and array lengths are
	// allocated before the bytes behind them are read, so 5 bytes can ask for gigabytes. PayloadCheck
	// walks Protocol16 data the way Photon reads it, without allocating, and refuses it unless every type
	// is one the game uses, nesting stays within MaxDepth and every length fits in the bytes that are left.
	// Then Photon can only build objects that fit in the message, a few times its size at most.
	private sealed class PayloadCheck
	{
		public const int MaxDepth = 16;

		private const byte Null = 0;

		private const byte NullCode = (byte)'*';

		private const byte TransformCode = 84;

		private readonly byte[] _data;

		private readonly bool _allowCustom;

		private int _pos;

		private int _end;

		private string _problem;

		private PayloadCheck(byte[] data, bool allowCustom)
		{
			_data = data;
			_end = data.Length;
			_allowCustom = allowCustom;
		}

		// Why the payload is refused, or null if Photon may deserialize it.
		public static string Problem(byte[] data, bool allowCustom)
		{
			if (data == null || data.Length == 0)
			{
				return "empty";
			}
			PayloadCheck check = new PayloadCheck(data, allowCustom);
			if (!check.Typed(1))
			{
				return check._problem ?? "truncated";
			}
			return null;
		}

		private int Remaining
		{
			get
			{
				return _end - _pos;
			}
		}

		private bool Fail(string problem)
		{
			if (_problem == null)
			{
				_problem = problem;
			}
			return false;
		}

		private bool Skip(int count)
		{
			if (count < 0 || count > Remaining)
			{
				return Fail("a length of " + count + " with " + Remaining + " bytes left");
			}
			_pos += count;
			return true;
		}

		private bool Byte(out byte value)
		{
			value = 0;
			if (Remaining < 1)
			{
				return Fail("truncated");
			}
			value = _data[_pos++];
			return true;
		}

		// Photon writes shorts and ints big-endian. Counts can't be negative, and each element of a
		// container takes at least minSize bytes, so a count is refused before anything is walked.
		private bool Count16(int minSize, out int count)
		{
			count = 0;
			if (Remaining < 2)
			{
				return Fail("truncated");
			}
			count = (short)((_data[_pos] << 8) | _data[_pos + 1]);
			_pos += 2;
			return CountFits(count, minSize);
		}

		private bool Count32(int minSize, out int count)
		{
			count = 0;
			if (Remaining < 4)
			{
				return Fail("truncated");
			}
			count = (_data[_pos] << 24) | (_data[_pos + 1] << 16) | (_data[_pos + 2] << 8) | _data[_pos + 3];
			_pos += 4;
			return CountFits(count, minSize);
		}

		private bool CountFits(int count, int minSize)
		{
			if (count < 0 || (minSize > 0 && count > Remaining / minSize))
			{
				return Fail("a count of " + count + " with " + Remaining + " bytes left");
			}
			return true;
		}

		// A type byte, then the value.
		private bool Typed(int depth)
		{
			byte type;
			return Byte(out type) && Value(type, depth);
		}

		// A typed key: a Hashtable or dictionary can't take null for one.
		private bool Key(int depth)
		{
			byte type;
			if (!Byte(out type))
			{
				return false;
			}
			if (type == Null || type == NullCode)
			{
				return Fail("a null key");
			}
			return Value(type, depth);
		}

		// Bytes a value of this type takes at the least, without its type byte; 0 for types that can't be
		// the element type of an array, dictionary or vector (null, and types the game never sends).
		private static int MinSize(byte type)
		{
			switch (type)
			{
			case (byte)'b':
			case (byte)'o':
				return 1;
			case (byte)'k':
			case (byte)'s':
			case (byte)'a':
			case (byte)'h':
			case (byte)'z':
				return 2;
			case (byte)'i':
			case (byte)'f':
			case (byte)'x':
			case (byte)'n':
				return 4;
			case (byte)'l':
			case (byte)'d':
				return 8;
			case (byte)'D':
			case (byte)'y':
				return 3;
			default:
				return 0;
			}
		}

		private bool Value(byte type, int depth)
		{
			if (depth > MaxDepth)
			{
				return Fail("nested deeper than " + MaxDepth);
			}
			if (depth > DeepestAccepted)
			{
				DeepestAccepted = depth;
			}
			int count;
			switch (type)
			{
			case Null:
			case NullCode:
				return true;
			case (byte)'b':
			case (byte)'o':
				return Skip(1);
			case (byte)'k':
				return Skip(2);
			case (byte)'i':
			case (byte)'f':
				return Skip(4);
			case (byte)'l':
			case (byte)'d':
				return Skip(8);
			case (byte)'s':
				return StringValue();
			case (byte)'x':
				return Count32(1, out count) && Skip(count);
			case (byte)'n':
				return Count32(4, out count) && Skip(count * 4);
			case (byte)'a':
				if (!Count16(2, out count))
				{
					return false;
				}
				for (int i = 0; i < count; i++)
				{
					if (!StringValue())
					{
						return false;
					}
				}
				return true;
			case (byte)'h':
				if (!Count16(2, out count))
				{
					return false;
				}
				for (int i = 0; i < count; i++)
				{
					if (!Key(depth + 1) || !Typed(depth + 1))
					{
						return false;
					}
				}
				return true;
			case (byte)'z':
				if (!Count16(1, out count))
				{
					return false;
				}
				for (int i = 0; i < count; i++)
				{
					if (!Typed(depth + 1))
					{
						return false;
					}
				}
				return true;
			case (byte)'D':
				return DictionaryValue(depth);
			case (byte)'y':
				return ArrayValue(depth);
			case (byte)'c':
			{
				byte code;
				return Byte(out code) && Custom(code, depth);
			}
			default:
				// 'e', 'p' and 'q' (Photon's own messages) never travel inside LAN payloads, and this Photon
				// can't read 'v' (ArrayList) at all.
				return Fail("type " + type);
			}
		}

		private bool StringValue()
		{
			int length;
			return Count16(1, out length) && Skip(length);
		}

		// count values of one type, without type bytes.
		private bool Elements(byte type, int count, int depth)
		{
			int minSize = MinSize(type);
			if (minSize == 0)
			{
				return Fail("element type " + type);
			}
			if (count > Remaining / minSize)
			{
				return Fail(count + " elements with " + Remaining + " bytes left");
			}
			for (int i = 0; i < count; i++)
			{
				if (!Value(type, depth))
				{
					return false;
				}
			}
			return true;
		}

		// Key type, value type, count; a key or value whose type is 0 or '*' carries its own type byte.
		private bool DictionaryValue(int depth)
		{
			byte keyType;
			byte valueType;
			if (!Byte(out keyType) || !Byte(out valueType))
			{
				return false;
			}
			bool typedKeys = keyType == Null || keyType == NullCode;
			bool typedValues = valueType == Null || valueType == NullCode;
			if ((!typedKeys && MinSize(keyType) == 0) || (!typedValues && MinSize(valueType) == 0))
			{
				return Fail("dictionary of " + keyType + ", " + valueType);
			}
			int count;
			if (!Count16(2, out count))
			{
				return false;
			}
			for (int i = 0; i < count; i++)
			{
				if (!(typedKeys ? Key(depth + 1) : Value(keyType, depth + 1)) || !(typedValues ? Typed(depth + 1) : Value(valueType, depth + 1)))
				{
					return false;
				}
			}
			return true;
		}

		// Count, element type, elements. Arrays of arrays, byte arrays and custom types have their own layout;
		// arrays of dictionaries are refused, as the game never sends them.
		private bool ArrayValue(int depth)
		{
			int count;
			byte element;
			if (!Count16(1, out count) || !Byte(out element))
			{
				return false;
			}
			switch (element)
			{
			case (byte)'y':
				// Photon reads the first inner array before it makes the outer one, so it can't be empty.
				if (count < 1)
				{
					return Fail("empty array of arrays");
				}
				if (count > Remaining / 3)
				{
					return Fail(count + " arrays with " + Remaining + " bytes left");
				}
				for (int i = 0; i < count; i++)
				{
					if (depth + 1 > MaxDepth)
					{
						return Fail("nested deeper than " + MaxDepth);
					}
					if (!ArrayValue(depth + 1))
					{
						return false;
					}
				}
				return true;
			case (byte)'x':
				if (count > Remaining / 4)
				{
					return Fail(count + " byte arrays with " + Remaining + " bytes left");
				}
				for (int i = 0; i < count; i++)
				{
					int length;
					if (!Count32(1, out length) || !Skip(length))
					{
						return false;
					}
				}
				return true;
			case (byte)'c':
			{
				byte code;
				if (!Byte(out code))
				{
					return false;
				}
				if (count > Remaining / 2)
				{
					return Fail(count + " custom values with " + Remaining + " bytes left");
				}
				for (int i = 0; i < count; i++)
				{
					if (!Custom(code, depth + 1))
					{
						return false;
					}
				}
				return true;
			}
			case (byte)'D':
				return Fail("array of dictionaries");
			default:
				return Elements(element, count, depth + 1);
			}
		}

		// Length, then the bytes the game's deserializer (CustomTypes) reads. Transform holds a whole
		// Protocol16 value of its own, checked the same way, one level deeper.
		private bool Custom(byte code, int depth)
		{
			if (!_allowCustom)
			{
				return Fail("custom type " + code + " where none is expected");
			}
			int length;
			if (!Count16(1, out length))
			{
				return false;
			}
			int minLength;
			switch (code)
			{
			case 73:
			case 80:
				minLength = 4;
				break;
			case 86:
				minLength = 12;
				break;
			case 87:
				minLength = 8;
				break;
			case 81:
				minLength = 16;
				break;
			case TransformCode:
				minLength = 1;
				break;
			default:
				return Fail("custom type " + code);
			}
			if (length < minLength)
			{
				return Fail("custom type " + code + " of " + length + " bytes");
			}
			if (code != TransformCode)
			{
				return Skip(length);
			}
			if (length > Remaining)
			{
				return Fail("truncated");
			}
			int end = _end;
			_end = _pos + length;
			bool ok = Typed(depth + 1);
			_pos = _end;
			_end = end;
			return ok;
		}
	}

	// Deepest nesting of any payload accepted so far, for tests (LanAutoTest logs it).
	public static int DeepestAccepted;

	private static bool IsPrivate(IPAddress ip)
	{
		byte[] b = ip.GetAddressBytes();
		return b[0] == 10 || (b[0] == 172 && b[1] >= 16 && b[1] <= 31) || (b[0] == 192 && b[1] == 168);
	}
}
