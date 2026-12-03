using System;
using Glu.Localization;
using UnityEngine;

// Port addition: the dialogs of local Wi-Fi play, built on the game's generic DialogTemplate
// (title, body, two buttons and an optional close button), so no new UI prefabs are needed.
public static class LanDialogs
{
	// Refreshes a dialog every frame while it is open; also reads the keyboard for the IP entry.
	private class Driver : MonoBehaviour
	{
		public Action OnUpdate;

		private void Update()
		{
			if (OnUpdate != null)
			{
				OnUpdate();
			}
		}

		private void OnDestroy()
		{
			DesktopTextInput.End(this);
		}
	}

	private static DialogTemplate Show(string titleId, string leftId, string rightId, bool closeButton)
	{
		DialogTemplate dialog = Dialogs.CreateTemplate();
		MonoSingleton<DialogsQueue>.Instance.Show(dialog);
		dialog.Title.Text = Strings.GetString(titleId);
		dialog.Body.Text = string.Empty;
		dialog.LeftButton.Text = (leftId != null) ? Strings.GetString(leftId) : string.Empty;
		dialog.RightButton.Text = (rightId != null) ? Strings.GetString(rightId) : string.Empty;
		if (closeButton)
		{
			dialog.ShowCloseButton();
		}
		return dialog;
	}

	private static Driver Drive(DialogTemplate dialog, Action onUpdate)
	{
		Driver driver = dialog.gameObject.AddComponent<Driver>();
		driver.OnUpdate = onUpdate;
		return driver;
	}

	// Select screen > MULTIPLAYER: host a match or join one.
	public static void Choice(Action host, Action join)
	{
		DialogTemplate dialog = Show("IDS_SELECT_TITLE_MULTIPLAYER", "IDS_LAN_CHOICE_JOIN", "IDS_LAN_CHOICE_HOST", true);
		dialog.Body.Text = Strings.GetString("IDS_LAN_CHOICE_TEXT");
		dialog.OnLeftButtonDelegate = (DialogTemplate d) =>
		{
			d.Close();
			join();
		};
		dialog.OnRightButtonDelegate = (DialogTemplate d) =>
		{
			d.Close();
			host();
		};
		dialog.OnCloseButtonDelegate = (DialogTemplate d) =>
		{
			d.Close();
		};
	}

	// The host waits here with its IP on screen; START once enough players are in.
	public static DialogTemplate HostLobby(int minPlayers, int maxPlayers, Func<int> playerCount, Action start, Action cancel)
	{
		DialogTemplate dialog = Show("IDS_LAN_HOST_TITLE", "IDS_LAN_CANCEL", "IDS_LAN_HOST_START", false);
		string address = LanSession.LocalAddress;
		string format = Strings.GetString((address != null) ? "IDS_LAN_HOST_TEXT" : "IDS_LAN_HOST_NO_NETWORK");
		int shownCount = -1;
		bool startEnabled = true;
		Drive(dialog, () =>
		{
			int count = playerCount();
			if (count != shownCount)
			{
				shownCount = count;
				dialog.Body.Text = string.Format(format, address, Mathf.Max(count, 1), maxPlayers);
			}
			bool enable = count >= minPlayers;
			if (enable != startEnabled)
			{
				startEnabled = enable;
				dialog.RightButton.SetControlState(enable ? UIButton.CONTROL_STATE.NORMAL : UIButton.CONTROL_STATE.DISABLED, true);
			}
		});
		dialog.OnLeftButtonDelegate = (DialogTemplate d) =>
		{
			cancel();
		};
		dialog.OnRightButtonDelegate = (DialogTemplate d) =>
		{
			if (playerCount() >= minPlayers)
			{
				start();
			}
		};
		return dialog;
	}

	// A joining player waits here until the host presses START.
	public static DialogTemplate Waiting(string hostAddress, Func<bool> joined, Action cancel)
	{
		DialogTemplate dialog = Show("IDS_LAN_JOIN_TITLE", null, "IDS_LAN_CANCEL", false);
		string connecting = string.Format(Strings.GetString("IDS_LAN_JOIN_CONNECTING"), hostAddress);
		string waiting = string.Format(Strings.GetString("IDS_LAN_JOIN_WAITING"), hostAddress);
		bool? shownJoined = null;
		Drive(dialog, () =>
		{
			bool isJoined = joined();
			if (shownJoined != isJoined)
			{
				shownJoined = isJoined;
				dialog.Body.Text = isJoined ? waiting : connecting;
			}
		});
		dialog.OnRightButtonDelegate = (DialogTemplate d) =>
		{
			cancel();
		};
		return dialog;
	}

	// The join didn't get through: say where it tried and the usual cause (different networks or routers).
	public static void JoinFailed(string hostAddress)
	{
		DialogTemplate dialog = Show("IDS_CONNECTION_FAILED_TITLE", null, "IDS_CONNECTION_FAILED_BUTTON_OK", false);
		dialog.Body.Text = string.Format(Strings.GetString("IDS_LAN_JOIN_FAILED"), hostAddress);
		dialog.OnRightButtonDelegate = (DialogTemplate d) =>
		{
			d.Close();
		};
	}

	// The browser version can't open connections to other devices nor host a match: say so instead.
	public static void WebUnavailable()
	{
		DialogTemplate dialog = Show("IDS_SELECT_TITLE_MULTIPLAYER", null, "IDS_CONNECTION_FAILED_BUTTON_OK", false);
		dialog.Body.Text = Strings.GetString("IDS_LAN_WEB_UNAVAILABLE");
		dialog.OnRightButtonDelegate = (DialogTemplate d) =>
		{
			d.Close();
		};
	}

	// Asks for the host's IP: the system keyboard on iPhone, the physical keyboard on a computer.
	public static void JoinEntry(Action<string> connect)
	{
		DialogTemplate dialog = Show("IDS_LAN_JOIN_TITLE", "IDS_LAN_JOIN_EDIT", "IDS_LAN_JOIN_CONNECT", true);
		string prompt = Strings.GetString("IDS_LAN_JOIN_TEXT");
		string address = LanSession.LastJoinedHost;
		string shownAddress = null;
		TouchScreenKeyboard keyboard = null;
		Action openKeyboard = () =>
		{
			if (TouchScreenKeyboard.isSupported)
			{
				// Android turns NumbersAndPunctuation into a decimal number field, which takes a single '.'.
				TouchScreenKeyboardType type = (Application.platform == RuntimePlatform.Android) ? TouchScreenKeyboardType.URL : TouchScreenKeyboardType.NumbersAndPunctuation;
				keyboard = TouchScreenKeyboard.Open(address, type, false, false, false, false, "192.168.1.20");
			}
		};
		Action<DialogTemplate> tryConnect = (DialogTemplate d) =>
		{
			if (LanSession.IsValidAddress(address))
			{
				d.Close();
				connect(address);
			}
			else
			{
				openKeyboard();
			}
		};
		Driver driver = Drive(dialog, () =>
		{
			if (keyboard != null)
			{
				address = keyboard.text;
				if (keyboard.status == TouchScreenKeyboard.Status.Done)
				{
					keyboard = null;
					tryConnect(dialog);
					return;
				}
				if (keyboard.status != TouchScreenKeyboard.Status.Visible)
				{
					keyboard = null;
				}
			}
			else if (!TouchScreenKeyboard.isSupported)
			{
				foreach (char c in DesktopTextInput.Read())
				{
					if (c == '\b')
					{
						if (address.Length > 0)
						{
							address = address.Substring(0, address.Length - 1);
						}
					}
					else if (c == '\n' || c == '\r')
					{
						tryConnect(dialog);
						return;
					}
					else if ((char.IsDigit(c) || c == '.' || c == ':') && address.Length < 21)
					{
						address += c;
					}
				}
			}
			if (address != shownAddress)
			{
				shownAddress = address;
				dialog.Body.Text = string.Format(prompt, string.IsNullOrEmpty(address) ? "_" : address);
			}
		});
		if (!TouchScreenKeyboard.isSupported)
		{
			// The physical keyboard types while this dialog is open (see DesktopTextInput).
			DesktopTextInput.Begin(driver);
		}
		dialog.OnLeftButtonDelegate = (DialogTemplate d) =>
		{
			openKeyboard();
		};
		dialog.OnRightButtonDelegate = (DialogTemplate d) =>
		{
			tryConnect(d);
		};
		dialog.OnCloseButtonDelegate = (DialogTemplate d) =>
		{
			if (keyboard != null)
			{
				keyboard.active = false;
				keyboard = null;
			}
			d.Close();
		};
		openKeyboard();
	}
}
