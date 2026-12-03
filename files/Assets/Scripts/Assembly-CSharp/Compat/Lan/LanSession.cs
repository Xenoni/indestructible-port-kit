using System;
using UnityEngine;

// Port addition: who we are in a local Wi-Fi match. The host runs a LanRoomServer and connects to it like
// everybody else (through 127.0.0.1); the others connect to the address the host shows on screen.
// NetworkManager asks ServerAddress where to connect instead of Glu's Photon Cloud regions.
public static class LanSession
{
	public const string RoomName = "LanMatch";

	private const string LastHostKey = "lan.lastHost";

	private static LanRoomServer _server;

	// "ip" or "ip:port" of the host, while hosting or joining.
	public static string HostAddress { get; private set; }

	public static bool IsHosting
	{
		get
		{
			return _server != null && _server.IsRunning;
		}
	}

	// Address other players type in; null when not on a network.
	public static string LocalAddress { get; private set; }

	public static int ConnectedPlayers
	{
		get
		{
			return (_server != null) ? _server.ActorCount : 0;
		}
	}

	public static string LastJoinedHost
	{
		get
		{
			return PlayerPrefs.GetString(LastHostKey, string.Empty);
		}
	}

	public static string ServerAddress
	{
		get
		{
			string host;
			int port;
			bool gameRole;
			if (!LanWire.ParseAddress(HostAddress, out host, out port, out gameRole))
			{
				return null;
			}
			return host + ":" + port;
		}
	}

	// Starts the room server on this device. Returns false if the port can't be opened.
	public static bool StartHost()
	{
		StopHost();
		LocalAddress = LanWire.LocalAddress();
		LanRoomServer server = new LanRoomServer();
		try
		{
			// The address handed to clients for the room; they reconnect to it after the master step.
			server.Start(LanWire.DefaultPort, LocalAddress ?? "127.0.0.1");
		}
		catch (Exception ex)
		{
			Debug.LogError("[LAN] can't host: " + ex.Message);
			return false;
		}
		_server = server;
		HostAddress = "127.0.0.1";
		LanWire.RequestLocalNetworkAccess(LocalAddress);
		return true;
	}

	public static void StopHost()
	{
		if (_server != null)
		{
			_server.Stop();
			_server = null;
		}
	}

	public static void Join(string address)
	{
		StopHost();
		HostAddress = address.Trim();
		PlayerPrefs.SetString(LastHostKey, HostAddress);
		PlayerPrefs.Save();
	}

	// Back to the menus: no hosting, no remembered session.
	public static void End()
	{
		StopHost();
		HostAddress = null;
	}

	public static bool IsValidAddress(string address)
	{
		string host;
		int port;
		bool gameRole;
		System.Net.IPAddress ip;
		return LanWire.ParseAddress(address, out host, out port, out gameRole) && System.Net.IPAddress.TryParse(host, out ip) && ip.AddressFamily == System.Net.Sockets.AddressFamily.InterNetwork && port > 0 && port < 65536;
	}

	[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
	private static void Init()
	{
		Application.quitting -= StopHost;
		Application.quitting += StopHost;
	}
}
