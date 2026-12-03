# Compatibility

Where the port runs, how that was checked, and what doesn't work. A build method existing for a
platform only means Unity can build it; the status says how far the game itself has been tried there.

## Status labels

| Label | Meaning |
|---|---|
| **Tested** | Played on real hardware: menus, garage and matches |
| **Partly tested** | Runs, but only in an emulator, under a compatibility layer, or with limited testing |
| **Experimental** | Builds and starts; known gaps by design |
| **Not verified** | Builds, but nobody has reported running it |

## Platform matrix

| Platform | Build | Status | Input | Local multiplayer | Tested on | Known limitations |
|---|---|---|---|---|---|---|
| iOS (arm64) | `BuildIOS.Export`, then `ios/build_ios.sh` on Linux or Xcode on a Mac | **Tested** | Touch, the original controls | Host and join | A current iPhone; Release builds made on Linux and sideloaded with xtool | 7-day signing and 3 apps at most with a free Apple account; the HUD ignores the safe area; the Mac/Xcode path is not verified |
| Linux (x64) | `BuildLinux.Build` | **Tested** | Mouse as touch; keyboard for names and addresses | Host and join | Linux desktop; an automated LAN test between two instances | |
| Windows (x64) | `BuildDesktop.Windows` (Mono) | **Partly tested** | Mouse as touch; keyboard for names and addresses | Played against the Linux build | Wine on Linux (Direct3D 11) | Not run on Windows itself; IL2CPP builds need Windows |
| macOS (universal) | `BuildDesktop.Mac` (Mono) | **Not verified** | Mouse as touch; keyboard for names and addresses | Not verified | | Unsigned: open with right click > Open the first time |
| Android (ARM64) | `BuildAndroid.Build` (IL2CPP) | **Partly tested** | Touch | Join; hosting from the emulator needs `redir add tcp:5055:5055` | Android emulator, x86_64 *Google APIs* image (API 30+) translating ARM64 | No physical device tested; signed with Unity's debug key; saves reachable only with `adb` |
| Web (WebGL 2) | `BuildWeb.Build` | **Experimental** | Mouse | Not available | Desktop browser, served locally | Single player only; about 136 MB on first load; must be served over HTTP; for your own computer or network only |
| iPad, Android tablets, Steam Deck, consoles | | **Not verified** | | | | |

No minimum operating system versions are given: none has been established by testing.

## Input

The port keeps the original touch controls. On desktop builds the game takes the mouse as a touch and
the physical keyboard for text fields (player names, IP addresses); the original game only read
touches. Gamepads aren't read on any platform.

## Cross-platform multiplayer

All builds made from the same kit version speak the same LAN protocol. Tested pairs:

| Host | Join | Result |
|---|---|---|
| iPhone | Linux | Works |
| Linux | iPhone | Works |
| Linux | Linux (automated test, two instances) | Works |
| Windows (under Wine) and Linux, one hosting the other | | Works |
| A host on your network | Android emulator | Works |

Details and limits: [MULTIPLAYER.md](MULTIPLAYER.md).

## What was checked for the kit itself

- A full run of the kit from scratch, on a copy of the game: the project it made matched the
  maintainer's port file for file, apart from the icon (made from the user's artwork), Unity's package
  manifest and lock entries, and the internal IDs Unity gives the converted particle effects.
- From that project, a Linux build that started and passed the automated LAN test, and an iOS build
  installed on an iPhone that played LAN matches with a Linux build in both directions.
- A simulated App Store copy gave the same project as a copy with a decrypted executable, since the
  executable is never read.

The tools that make the project have been run on Linux. On Windows and macOS hosts they haven't been
verified.

## Reporting a test

If you try a platform or device that isn't **Tested** above, please open an issue with:

- the platform, device model and operating system version;
- the kit commit you used (`git rev-parse --short HEAD`);
- the build target and how you installed it;
- what worked and what didn't: menus, garage, a single-player match, local multiplayer;
- frame rate only if you measured it, and how.

Don't attach screenshots or videos of the game (see [LEGAL.md](../LEGAL.md)); describe what you saw,
and include logs.

## Ideas, not commitments

Possible next steps noted while writing this documentation. **None of them is planned or approved by
the maintainer**; they are here so testers and contributors can discuss them in issues.

- Test on a real Windows PC, a Mac and a physical Android phone, and update the matrix.
- Gamepad support on desktop and Android.
- Keep the HUD inside the screen's safe area on phones with rounded corners and notches.
- Signed releases, so users don't need to clone the repository.
