<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/media/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/media/banner-light.svg">
  <img src="docs/media/banner-dark.svg" width="100%" alt="Indestructible Port Kit: unofficial preservation toolkit. Bring your own copy.">
</picture>

# Indestructible Port Kit

**Rebuild Indestructible from your own copy, and play it again on the phones and computers you have
today.**

An unofficial, cross-platform preservation toolkit for Glu Mobile's 2013 vehicular combat game,
Indestructible. It turns your copy of the iOS game into a Unity 6 project that builds for iPhone, Linux,
Windows, macOS, Android and the web, with local multiplayer in place of the servers that were shut
down. It is a set of tools, not the game: you bring the game, the kit rebuilds it on your own computer.

[![Policy checks](https://github.com/Xenoni/indestructible-port-kit/actions/workflows/policy.yml/badge.svg?branch=main)](https://github.com/Xenoni/indestructible-port-kit/actions/workflows/policy.yml)
[![License: MIT (kit only)](https://img.shields.io/github/license/Xenoni/indestructible-port-kit?label=license%20%28kit%20only%29)](NOTICE.md)
[![Unity 6000.6.10f1](https://img.shields.io/badge/Unity-6000.6.10f1-222?logo=unity)](https://unity.com/releases/editor/archive)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776ab?logo=python&logoColor=white)](requirements.txt)
[![Status: unofficial fan project](https://img.shields.io/badge/status-unofficial%20fan%20project-6e7781)](LEGAL.md)

**[Quick start](#quick-start)** · [Compatibility](#platform-compatibility) ·
[How it works](#how-it-works) · [Multiplayer](#local-multiplayer) · [Docs](#documentation) ·
[Contributing](#contributing) · [Legal](#license-and-legal-notice)

> [!IMPORTANT]
> **You need your own, lawfully obtained copy of Indestructible 3.0.1 for iOS.** This repository
> contains no part of the game: no code, art, sound, music, text or data from it. It doesn't provide
> the game, link to copies of it, or explain how to get or decrypt one. Everything the kit makes from
> your copy stays on your devices and must not be shared. This is an independent project, not
> affiliated with or endorsed by Glu Mobile or Electronic Arts. Read [LEGAL.md](LEGAL.md) first.

## About

Indestructible is a vehicular combat game for iOS: armed vehicles fighting in arenas, alone or online.
Its online servers were shut down long ago, and the app was made for iPhones and iOS versions from
more than a decade ago. The port kit keeps it playable for the people who still have it.

The kit works in the "bring your own copy" model used by other preservation projects. You give it the
game you already own. It exports the game's data with AssetRipper, repairs what the export gets wrong,
applies the port's changes as *recipes*, and adds the port's own code. The result is a Unity 6 project
on your computer, which you build for the platforms you want.

**What this repository holds:** Python tools, recipes (edits that point at your files instead of
carrying them), the port's own C# code and Unity settings, iOS build scripts, and documentation.
**What it never holds:** the game, any part of it, or anything made from it.

### Screenshots

None of the game, on purpose. Screenshots of the game show its artwork, so the repository, its
README and its releases hold no screenshots, videos, logos or other images of the game
([LEGAL.md](LEGAL.md#screenshots-logos-and-promotional-material)). The banner above is the kit's own
drawing, and the only screenshots here are of the kit's own setup assistant, in
[its guide](docs/SETUP_ASSISTANT.md).

## Features

| Area | What the kit does | Status |
|---|---|---|
| Rebuild from your copy | Reads an `.ipa` or the app folder. Only the data folder is used; the executable is left out, so an encrypted copy works | Done |
| Verified edits | Every recipe checks the SHA-256 of the file it edits, before and after. A copy that isn't 3.0.1 stops the run with a message | Done |
| Reproducible export | Same-named assets and GUIDs are normalized, so every user's export matches the one the recipes were made from | Done |
| Unity 6 | Removed APIs rewritten, serialization and activation-order differences fixed, native SDKs of defunct services stubbed | Done |
| Graphics | Triangle-strip meshes converted, lightmaps loaded again, ARGB4444 textures repaired, the game's shaders fixed for Unity 6, sharper dynamic shadows | Done |
| Effects, audio, physics | Legacy particle emitters converted to Unity's particle system; 2D and 3D sound restored; vehicle physics retuned for the current PhysX | Done |
| Local multiplayer | One device hosts a match on the Wi-Fi network, the others join by IP. Replaces Glu's Photon Cloud servers | Done |
| Offline game | Defunct online services, ads and analytics removed; the game makes no internet connections | Done |
| Saves | Saving works again without the old keychain plugin; on iOS, automatic backups and restore through the Files app | Done |
| Frame rate | Up to 120 FPS in matches on ProMotion iPhones; a match frame-rate limit and an FPS counter in *Settings > Display* | Done |
| Desktop input | The mouse works as touch, and the physical keyboard types names and IP addresses | Done |
| Store | The real-money store is closed: currency and boosts are earned by playing | Done |
| Builds | One build method per platform; a signed iOS app built on Linux, without a Mac | Done |
| Game controllers | Gamepads aren't read | Not supported |

## Platform compatibility

| Platform | Status | Input | Local multiplayer | Tested on |
|---|---|---|---|---|
| iOS (arm64) | **Tested**: playable start to finish | Touch | Host and join | Current iPhone, release builds sideloaded from Linux |
| Linux (x64) | **Tested** | Mouse as touch, keyboard for text | Host and join | Linux desktop, plus an automated two-player LAN test |
| Windows (x64) | **Partly tested** | Mouse as touch, keyboard for text | Played against the Linux build | Wine on Linux only |
| Android (ARM64) | **Partly tested** | Touch | Join (hosting needs port forwarding in the emulator) | Android emulator only |
| Web (WebGL 2) | **Experimental** | Mouse | None: browsers can't open the connections it needs | Desktop browser, local server |
| macOS (universal) | **Not verified** | Mouse as touch, keyboard for text | Not verified | Nobody has reported running it |
| iPad, Android tablets, Steam Deck | **Not verified** | | | |

A build method existing for a platform doesn't mean the game has been played there. Details, test
notes and limitations for each platform: [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md).

## How it works

```mermaid
flowchart TD
    subgraph yours["On your computer: yours, never in this repository"]
        copy[("Your copy of Indestructible 3.0.1<br/>.ipa or app folder")]
        export["AssetRipper export<br/>of the app's data folder"]
        prepared["Prepared export<br/>names, GUIDs, meshes, textures, lightmaps"]
        project["Unity 6 project"]
        build["Your builds<br/>iOS · Linux · Windows · macOS · Android · Web"]
    end
    subgraph kit["From this repository"]
        tools["Python tools<br/>tools/"]
        recipes["Recipes<br/>recipes/"]
        own["The port's own code and settings<br/>files/"]
        scripts["Build methods and iOS scripts<br/>files/Assets/Editor/, ios/"]
    end
    copy -->|"port.py, executable left out"| export
    export --> prepared
    tools -.-> prepared
    prepared -->|"apply_recipes.py, SHA-256 checked"| project
    recipes -.-> project
    own -.->|"own_files.py"| project
    project -->|"Unity 6000.6.10f1"| build
    scripts -.-> build
    classDef user stroke:#d4520a,stroke-width:2px
    classDef repo stroke:#2f81f7,stroke-width:2px
    class copy,export,prepared,project,build user
    class tools,recipes,own,scripts repo
```

1. **Check and unpack.** `tools/port.py` checks that the copy is version 3.0.1 and stages the app
   without its executable.
2. **Export.** AssetRipper 2.0.0 exports the app's data as a Unity project, with fixed settings.
3. **Prepare.** The kit's tools give assets stable names and GUIDs, and repair meshes, textures and
   lightmaps that the export gets wrong for Unity 6.
4. **Apply the port.** Each recipe checks its file's hash, then rewrites it into the port's version:
   it adds the port's own text and copies the rest from your own files. The port's new code is added
   alongside.
5. **Finish in Unity.** Unity imports the project and the particle effects are converted. You open it
   in Unity 6000.6.10f1 and build.

Every step checks its input and can be run twice safely. More in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Requirements

| You need | Version | Notes |
|---|---|---|
| Indestructible for iOS | **3.0.1** (`com.glu.indesttm`) | Your own copy, as an `.ipa` or the folder it unpacks to |
| [AssetRipper](https://github.com/AssetRipper/AssetRipper) | **2.0.0** (build `1ac666f`) | Another version names or writes files differently, and the recipes refuse them. Check the download: [docs/BUILDING.md](docs/BUILDING.md#check-assetripper) |
| [Unity](https://unity.com/releases/editor/archive) | **6000.6.10f1** | With the build modules for your platforms |
| Python | 3.9 or newer | With [Pillow](https://pypi.org/project/pillow/) 11.3 or newer: `pip install -r requirements.txt` |
| For iOS from Linux | xtool 2.0.0-beta.2, a clang for `arm64-apple-ios`, an Apple account | See [Building for iOS](docs/BUILDING.md#ios) |

The tools have been used on Linux. On Windows 11, in a virtual machine (US, Spanish and Japanese
regions, user names with accents and Japanese letters), the kit's tests and checks pass and the setup
assistant's screens work; running the tools on a copy there hasn't been verified, nor anything on
macOS.

## Quick start

Prefer a window to a terminal? After step 1, the **setup assistant** does steps 2 to 4 for you, one
screen at a time: `python3 tools/setup_gui.py` ([guide](docs/SETUP_ASSISTANT.md)).

**1. Get the kit** from this repository, and only from here: what it installs becomes code that Unity
runs when you open the project.

```sh
git clone https://github.com/Xenoni/indestructible-port-kit.git
cd indestructible-port-kit
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

**2. Make the project**, with Unity closed:

```sh
python3 -I tools/port.py --game /path/to/Indestructible.ipa \
    --assetripper /path/to/AssetRipper.GUI.Free \
    --unity ~/Unity/Hub/Editor/6000.6.10f1/Editor/Unity \
    --out ~/indestructible-port
```

The export takes about a minute; Unity's first import of the project can take a long while. Leave out
`--unity` to stop before the Unity step: the tool prints the one command still to run.

**3. Open** `~/indestructible-port/ExportedProject` in Unity 6000.6.10f1. On first open it copies the
game's configuration and sets up the scene list (menu **Indestructible**).

**4. Build** from **File > Build Profiles**, or from the command line (next section).

> [!WARNING]
> AssetRipper 2.0.0 runs a small local web server while it exports, and a web page open in your browser
> at that moment could in principle use it. Don't browse the web during the minute the export takes.
> [Why](docs/BUILDING.md#assetripper-and-your-browser).

## Building

With Unity closed, from the folder that holds `ExportedProject`:

```sh
Unity -batchmode -quit -projectPath ExportedProject -buildTarget Linux64 \
    -executeMethod BuildLinux.Build -linuxOutput build-linux/Indestructible.x86_64
```

| Platform | `-buildTarget` | `-executeMethod` | Output argument |
|---|---|---|---|
| Linux | `Linux64` | `BuildLinux.Build` | `-linuxOutput <folder>/Indestructible.x86_64` |
| Windows | `Win64` | `BuildDesktop.Windows` | `-desktopOutput <folder>/Indestructible.exe` |
| macOS | `OSXUniversal` | `BuildDesktop.Mac` | `-desktopOutput <folder>/Indestructible.app` |
| Android | `Android` | `BuildAndroid.Build` | `-androidOutput <folder>/Indestructible.apk` |
| Web | `WebGL` | `BuildWeb.Build` | `-webOutput <folder>` |
| iOS (Xcode project) | `iOS` | `BuildIOS.Export` | `-xcodeOutput <folder>` |

**iOS without a Mac.** `ios/build_ios.sh` exports the Xcode project, compiles it with il2cpp and builds
and signs an `.ipa` with [xtool](https://github.com/xtool-org/xtool), then can install it over USB. On
a Mac, export with `BuildIOS.Export` and build in Xcode. Step by step, per platform:
[docs/BUILDING.md](docs/BUILDING.md).

## Local multiplayer

Glu's Photon Cloud servers are gone, so matches now run on your local network. One device hosts: the
game starts a small room server inside itself. The others join by typing the host's IP address. No
internet connection or outside server is involved.

```mermaid
flowchart LR
    subgraph wifi["One Wi-Fi network"]
        subgraph host["Host device"]
            game["Game"] -->|"127.0.0.1"| server["Room server<br/>TCP port 5055"]
        end
        a["Joining device"] -->|"host IP, port 5055"| server
        b["Joining device"] --> server
    end
```

- 1 vs 1 and 2 vs 2 formats. Tested in 1 vs 1 between iPhone and Linux, and between Windows (under
  Wine) and Linux.
- Like custom matches in the original game, LAN matches give no XP, coins or influence points.
- Not available in the web build. Networks that isolate their devices (some guest Wi-Fi) block it.
- No password, as with most LAN games: host only on networks you trust.

How it works and how to troubleshoot it: [docs/MULTIPLAYER.md](docs/MULTIPLAYER.md).

## Project status

The port is playable from start to finish on iPhone, and the kit reproduces it from a user's copy. A
full run of the kit has been tested from scratch: the Linux and iOS builds it made were played,
including LAN matches between them. There are no releases yet: use the `main` branch.

**Done**
- Kit pipeline: export, repair, recipes, own files, icons and particle conversion, all hash-checked
- Unity 6 port of the game's code, shaders, scenes and prefabs
- Local multiplayer, with limits against malformed or abusive network traffic
- Build methods for six platforms; iOS builds from Linux
- Repository checks in CI: allowed files only, secrets, dependency licenses, DCO sign-off

**Known limitations**
- Matchmaking, leagues and leaderboards online are gone; multiplayer is local only.
- With a free Apple account the iOS app must be reinstalled every 7 days, and only 3 sideloaded apps
  can be installed at once.
- The HUD ignores the screen's safe area, as in the original, so edge buttons can sit near rounded
  corners.
- Windows, Android and the web build have had limited testing; macOS none (see
  [compatibility](docs/COMPATIBILITY.md)).

**To do**
- Try the [setup assistant](docs/SETUP_ASSISTANT.md) on Windows with a real copy: making the project
  and building with Unity. So far only its screens, its checks and the kit's tests have been tried
  there, in a virtual machine.
- Have the wording of the iOS notice and the policy for screenshots of the setup assistant reviewed
  legally.
- When installing on the iPhone fails because xtool can't be found, say so, instead of asking to unlock
  the iPhone.

Beyond that, nothing is announced. Ideas that came up while writing this documentation, none of them
approved by the maintainer, are listed in
[docs/COMPATIBILITY.md](docs/COMPATIBILITY.md#ideas-not-commitments).

## Documentation

| Document | What's in it |
|---|---|
| [SETUP_ASSISTANT.md](docs/SETUP_ASSISTANT.md) | The setup assistant, screen by screen: from your copy to a build in a window |
| [BUILDING.md](docs/BUILDING.md) | Getting and checking the tools, making the project, building for each platform, iOS from Linux |
| [COMPATIBILITY.md](docs/COMPATIBILITY.md) | Platform matrix, how each platform was tested, limitations |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | The pipeline step by step, the recipe format, verification, repository layout |
| [MULTIPLAYER.md](docs/MULTIPLAYER.md) | Hosting and joining, the LAN room server, requirements, security limits |
| [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Messages from the tools and what to do, iOS signing, network problems |
| [MAINTAINING.md](docs/MAINTAINING.md) | Regenerating recipes, checks, publishing releases |
| [LEGAL.md](LEGAL.md) | What the kit is and isn't, your copy, sharing, rights holder requests |

## Troubleshooting

- **"This is not Indestructible 3.0.1"**: the kit only works with that version.
- **"not the expected file, left as it is"** from the recipes: usually another AssetRipper version, or
  a step skipped. Start again with a new `--out` folder.
- **Players can't join a match**: same Wi-Fi network, *Local Network* permission allowed on iOS, and
  port 5055 not blocked by a firewall on the host.
- **The iOS app stopped opening after a week**: free Apple accounts sign apps for 7 days; build or
  reinstall it again.

More: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Contributing

Help is welcome, especially:

- **Testing on devices** the kit hasn't been tried on (a real Windows PC, a Mac, Android phones,
  iPads), reported as an issue with what worked and what didn't;
- **bug reports** with logs and steps to reproduce;
- **tools and documentation**: fixes and clearer instructions;
- **translations** of the port's new in-game text (today in English and Spanish), proposed in an
  issue.

Before a pull request, read [CONTRIBUTING.md](CONTRIBUTING.md): no part of the game, ever, in any
form; recipes and own files only change through the maintainer's tools; every commit is signed off
(DCO). Security problems: [SECURITY.md](SECURITY.md), privately.

[Issues](https://github.com/Xenoni/indestructible-port-kit/issues) ·
[Pull requests](https://github.com/Xenoni/indestructible-port-kit/pulls) ·
[Contributing guide](CONTRIBUTING.md) · [Security policy](SECURITY.md)

## Credits

- **Indestructible** was created by Glu Mobile, now part of Electronic Arts. All credit for the game
  belongs to its original developers.
- [AssetRipper](https://github.com/AssetRipper/AssetRipper) exports the game's data;
  [xtool](https://github.com/xtool-org/xtool) builds and signs the iOS app on Linux;
  [Unity](https://unity.com) builds the project; [Pillow](https://python-pillow.org) makes the icons.
  None of them is included; each comes from its publisher under its own license
  ([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
- The kit's tools, the port's own code and this documentation: Xenoni and the kit's contributors.

## License and legal notice

The [MIT license](LICENSE) covers only the kit's own work: its tools, its own code, its documentation,
its artwork and the text its recipes write ([NOTICE.md](NOTICE.md)). It grants no rights in the game or in anything
the kit makes from your copy.

- Use your own, lawfully obtained copy. The kit doesn't decrypt the game or work around its protection.
- Don't share the exports, projects or builds the kit makes: they contain the game.
- Preservation is the project's purpose, not a legal exception in itself. Whether a particular use is
  allowed depends on your country's law and the terms you accepted for the game.
- Indestructible, Glu and Electronic Arts are trademarks of their owners, used only to say which game
  the kit works with.
- Rights holders: see [LEGAL.md](LEGAL.md#rights-holder-requests). Legal audit:
  [docs/audits/LEGAL_AUDIT.md](docs/audits/LEGAL_AUDIT.md).
