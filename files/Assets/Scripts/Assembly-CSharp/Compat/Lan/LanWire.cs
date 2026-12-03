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

	public static Hashtable ReadTable(byte[] payload)
	{
		return Protocol.Deserialize(payload) as Hashtable;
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
		return (bytes != null) ? Protocol.Deserialize(bytes) : value;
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

	private static bool IsPrivate(IPAddress ip)
	{
		byte[] b = ip.GetAddressBytes();
		return b[0] == 10 || (b[0] == 172 && b[1] >= 16 && b[1] <= 31) || (b[0] == 192 && b[1] == 168);
	}
}
