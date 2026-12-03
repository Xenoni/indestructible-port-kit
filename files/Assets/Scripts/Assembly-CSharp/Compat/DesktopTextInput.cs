using System.Collections.Generic;
using UnityEngine;

// Port addition: typed text for desktop builds (the Linux player used to test local multiplayer).
// The game was touch-only and typed through the iOS keyboard. On a computer the text comes from
// Input.inputString, which on Linux may stay empty unless IME composition is on (IBus, Fcitx...), so
// it is switched on while a text field has focus. If no text event ever arrives, the keys are read
// one by one instead: letters, digits, '.', backspace and enter, enough for names and IP addresses.
// Several things can want text at once (the UI manager for its fields, the IP dialog): composition stays on
// until every one that asked has let go, so a click elsewhere doesn't switch it off under the IP dialog.
public static class DesktopTextInput
{
	private static readonly HashSet<object> Owners = new HashSet<object>();

	private static bool _textEventsSeen;

	private static int _frame = -1;

	private static string _text = string.Empty;

	public static void Begin(object owner)
	{
		Owners.Add(owner);
		Input.imeCompositionMode = IMECompositionMode.On;
	}

	public static void End(object owner)
	{
		if (Owners.Remove(owner) && Owners.Count == 0)
		{
			Input.imeCompositionMode = IMECompositionMode.Auto;
		}
	}

	// What was typed this frame; '\b' is backspace and '\n' enter. Every caller in a frame gets the same text.
	public static string Read()
	{
		if (_frame == Time.frameCount)
		{
			return _text;
		}
		_frame = Time.frameCount;
		string typed = Input.inputString;
		if (typed.Length > 0)
		{
			_textEventsSeen = true;
			_text = typed;
		}
		else
		{
			_text = (_textEventsSeen || !Input.anyKeyDown) ? string.Empty : FromKeys();
		}
		return _text;
	}

	private static string FromKeys()
	{
		string text = string.Empty;
		bool upper = Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift);
		for (KeyCode k = KeyCode.A; k <= KeyCode.Z; k++)
		{
			if (Input.GetKeyDown(k))
			{
				char c = (char)('a' + (k - KeyCode.A));
				text += upper ? char.ToUpperInvariant(c) : c;
			}
		}
		for (int i = 0; i <= 9; i++)
		{
			if (Input.GetKeyDown(KeyCode.Alpha0 + i) || Input.GetKeyDown(KeyCode.Keypad0 + i))
			{
				text += (char)('0' + i);
			}
		}
		if (Input.GetKeyDown(KeyCode.Period) || Input.GetKeyDown(KeyCode.KeypadPeriod))
		{
			text += '.';
		}
		if (Input.GetKeyDown(KeyCode.Backspace))
		{
			text += '\b';
		}
		if (Input.GetKeyDown(KeyCode.Return) || Input.GetKeyDown(KeyCode.KeypadEnter))
		{
			text += '\n';
		}
		return text;
	}
}
