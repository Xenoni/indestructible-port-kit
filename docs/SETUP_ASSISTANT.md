# Setup assistant

A window that takes you from your copy of the game to a build, one screen at a time: it checks what
you need, makes the project and builds it. It's for people who'd rather not use a terminal.

- [What it is](#what-it-is)
- [Before you start](#before-you-start)
- [Open it](#open-it)
- [Step by step](#step-by-step): [Welcome](#1-welcome), [Requirements](#2-requirements),
  [Your copy](#3-your-copy), [Make the project](#4-make-the-project), [Build](#5-build),
  [Done](#6-done)
- [Android](#android)
- [On Windows](#on-windows)
- [iOS (advanced, Linux only)](#ios-advanced-linux-only)
- [Coming back later](#coming-back-later)
- [Messages and what to do](#messages-and-what-to-do)
- [The same steps by hand](#the-same-steps-by-hand)

## What it is

The assistant runs the kit's own tools, `tools/port.py`, Unity's build methods and
`ios/build_ios.sh`, with the same commands [BUILDING.md](BUILDING.md) gives. Every screen that runs
something has a **Show command** link with the exact command, which you can copy and run yourself.

It doesn't download, install or upload anything, and it never asks for an account. You install the
tools yourself; it only checks that they are there. The project and the builds it makes stay on your
computer: they contain the game, so don't share them ([LEGAL.md](../LEGAL.md)).

| System | State |
|---|---|
| Linux | Used from start to finish: the project, a Linux build, and an iOS build installed on an iPhone |
| Windows | Its screens, its checks and the kit's tests tried on Windows 11 in a virtual machine, with the region set to the US, Spain and Japan and user names with accents, spaces and Japanese letters; making a project and building with Unity there not yet. Please report how it goes |
| macOS | Not yet |

The screenshots on this page come from Linux, with sample paths; [On Windows](#on-windows) has
Windows's.

## Before you start

You need the same things as with the command line ([BUILDING.md](BUILDING.md)):

- **Python 3.9 or newer, with Tkinter**, and **Pillow 11.3 or newer** (`requirements.txt`).
  - Linux: Tkinter is a separate package on most systems: `sudo apt install python3-tk` (Debian,
    Ubuntu), `sudo dnf install python3-tkinter` (Fedora), `sudo pacman -S tk` (Arch).
  - Windows: the installer from [python.org](https://www.python.org/downloads/) includes Tkinter
    ("tcl/tk and IDLE", on by default). Its **Install Now** installs Python just for you, which is
    simplest: `pip` can then install Pillow without an administrator terminal.
- **Unity 6000.6.10f1**, with the build support modules of the platforms you want.
- **AssetRipper 2.0.0**, unpacked, and the archive you downloaded (the assistant checks its SHA-256).
- **Your own copy of Indestructible 3.0.1** for iOS: the `.ipa`, or the folder it unpacks to.
- About **15 GB** free for the project and its builds.

## Open it

Get the kit as [BUILDING.md](BUILDING.md#get-the-kit) says, then open the assistant from the kit's
folder, with the Python that has Pillow.

**Linux**

```sh
cd indestructible-port-kit
. .venv/bin/activate
python3 tools/setup_gui.py
```

**Windows**

```bat
cd indestructible-port-kit
.venv\Scripts\activate
py tools\setup_gui.py
```

The window says at the bottom left which system it is running on. Everything after this is the same on
every system, except where a step says otherwise.

## Step by step

The rail on the left shows the six steps. A step you have finished gets a check mark; you can go back
with **Back** at any time, except while a tool is running.

### 1. Welcome

![The Welcome screen, with its two boxes ticked](media/setup/linux-01-welcome.png)

What the assistant does, and the project's notice. Tick both boxes: that the copy is yours and lawfully
obtained, and that what the assistant makes stays on your own devices. **Next** opens once both are
ticked.

### 2. Requirements

![The Requirements screen, with every row ready](media/setup/linux-02-requirements.png)

Each row is something the kit needs on this computer, with its status:

- **Python** and **Pillow**: the Python running the assistant. If Pillow is missing, **How to install**
  shows the command. On Windows, when Python is installed for all users, it says to run it in a
  terminal opened as administrator. The kit's tools don't read a Pillow in your user folder (where `pip`
  puts it when it can't write to Python's own folder): the row says so if that's where it is.
- **Unity 6000.6.10f1**: found in Unity Hub's usual place, or chosen with **Choose…** (the editor
  program: `Unity` on Linux, `Unity.exe` on Windows).
- **Build modules**: the platforms this Unity can build for. Add the missing ones in Unity Hub.
- **AssetRipper 2.0.0**: the `AssetRipper.GUI.Free` program (`.exe` on Windows) in the folder you
  unpacked. On Linux, if it isn't runnable, **Make it runnable** fixes that.
- **AssetRipper archive**: **Check archive…** compares the archive you downloaded with the SHA-256 of
  the official release. Another version won't match the recipes.
- **Disk space**: a warning only.

After installing something, press **Check again**. **Next** opens when Python, Pillow, Unity,
AssetRipper and the archive are ready.

### 3. Your copy

![The Your copy screen, with the copy found and a new folder](media/setup/linux-03-your-copy.png)

- **Your copy of the game**: **File…** for the `.ipa`, **Folder…** for the folder it unpacks to. When
  it is Indestructible 3.0.1, a green box says so. Only the app's data folder is used; the game's
  program is left out.
- **New folder for the project**: a folder that doesn't exist yet, or is empty. The project ends up in
  `ExportedProject` inside it, and the builds in `builds`.

On Windows, keep this path short, such as `C:\indestructible-port`: Windows limits paths to 260
characters and the project adds about 120. The assistant warns above 100.

### 4. Make the project

![Making the project, at step 7 of 13](media/setup/linux-04-project.png)

**Start** runs `tools/port.py`: thirteen steps, listed on the left, with the tools' output on the
right and the time at the bottom. It takes a few minutes; the last step, in which Unity converts the
particle effects, takes much longer the first time because Unity imports the whole project.

- **Unity must be closed** while this runs.
- **Don't browse the web** during the minute the export takes (step 2): AssetRipper runs a small web
  server on your computer meanwhile ([why](BUILDING.md#assetripper-and-your-browser)). The screen says
  when you can browse again.
- **Cancel** stops the tools and everything they started. **Open full log** shows the whole output.

If it stops, the log says why and [TROUBLESHOOTING.md](TROUBLESHOOTING.md) lists the usual causes.
**Start again** first offers to empty the folder. It only deletes what the tools made there, and
refuses if the folder has anything else.

### 5. Build

![Choosing the platforms to build](media/setup/linux-05-build.png)

This computer's platform is ticked (**This computer**). You can also build for your other devices:
each row says how well that platform has been tested ([COMPATIBILITY.md](COMPATIBILITY.md)). A
platform whose Unity module isn't installed can't be ticked.

**Builds go to** is `builds` in the project's folder; change it if you like. **Build** runs Unity once
per platform, one after the other, with Unity's output below. The first build of each platform takes a
while. **Cancel** stops the build under way and skips the rest; builds already made stay.

If Unity has the project open, the assistant asks you to close it first: a build can't use a project
the editor has open.

On Windows, the iOS row says **Not on Windows**: the iOS tools only run on Linux.

### 6. Done

![The Done screen, with a Linux build and an iPhone build](media/setup/linux-06-done.png)

What was made, with **Open folder** for each build and **Open in Unity** for the project. Below are
links to multiplayer, troubleshooting and compatibility. **Build more platforms** goes back one step.

On Windows, the first time you host a match, Windows asks whether to let the game through its
firewall: allow it on private networks.

## Android

The Android build needs Unity's **Android Build Support** module, with its OpenJDK and Android SDK &
NDK tools, added in Unity Hub. Then tick **Android** in the Build step, with this computer's platform
or on its own:

![Building for Android, after the Linux build](media/setup/linux-07-android-building.png)

The log shows the command the assistant runs for it; Unity's own output follows as it builds. The
first Android build takes a while, as Unity imports the project for Android.

![The Done screen with the Android build](media/setup/linux-08-android-done.png)

The result is `builds/android/Indestructible.apk`, an ARM64 APK:

- install it with `adb install -r` and the path **Done** shows. It has been tried in the Android
  emulator only ([BUILDING.md](BUILDING.md#android) says how);
- it's signed with Unity's debug key, as `com.example.indestructible`. To keep it next to another app
  with that id, change `ApplicationId` in `Assets/Editor/BuildAndroid.cs` first;
- saves and their backups are in the app's own folder, which only `adb` can reach.

## On Windows

The same screens, with Windows paths. What differs:

- paths are Windows ones: keep the project's short, such as `C:\indestructible-port`;
- the iOS row says **Not on Windows**: the iOS tools only run on Linux;
- **Done** reminds you that Windows asks about its firewall the first time you host a match. With
  several platforms and their notes, **Done** scrolls.

| | |
|---|---|
| [![Welcome, on Windows](media/setup/windows-01-welcome.png)](media/setup/windows-01-welcome.png) | [![Requirements, on Windows](media/setup/windows-02-requirements.png)](media/setup/windows-02-requirements.png) |
| [![Your copy, on Windows](media/setup/windows-03-your-copy.png)](media/setup/windows-03-your-copy.png) | [![Making the project, on Windows](media/setup/windows-04-project.png)](media/setup/windows-04-project.png) |
| [![Build, on Windows: iOS is not available](media/setup/windows-05-build.png)](media/setup/windows-05-build.png) | [![Done, on Windows](media/setup/windows-06-done.png)](media/setup/windows-06-done.png) |
| [![Building for Android, on Windows](media/setup/windows-07-android-building.png)](media/setup/windows-07-android-building.png) | [![Done with the Android build, on Windows](media/setup/windows-08-android-done.png)](media/setup/windows-08-android-done.png) |

## iOS (advanced, Linux only)

The assistant can build the iOS app and install it on your iPhone over USB, with
[xtool](https://github.com/xtool-org/xtool), by running `ios/build_ios.sh`. It's off by default.
Before turning it on, do once, yourself, in a terminal:

- install Unity's **iOS Build Support** module;
- get the **xtool 2.0.0-beta.2** AppImage and the xtool that installs apps, as
  [BUILDING.md](BUILDING.md#ios) says;
- run `xtool setup`, which installs the iOS SDK, and sign in with `xtool auth login`;
- have a **clang** that can build for arm64, with `llvm-ar` next to it (a Swift toolchain's `usr/bin`).

The assistant never asks for your Apple account or its password, and never downloads the SDK.

**Turn it on.** In the Build step, the iOS row has **Turn on…**, which shows this notice:

![The notice that turns iOS on](media/setup/linux-05b-ios-notice.png)

Read it, tick the box and press **Turn on iOS**. The choice is saved on this computer only, and
**Turn iOS off** takes it back.

**Options.** With iOS ticked, **Build** first shows iOS's options and checks:

![iOS's options, with every check ready](media/setup/linux-05c-ios-options.png)

- **Bundle id**: an identifier of your own, such as `com.yourname.indestructible`. xtool signs the app
  under it. The original game's identifier isn't accepted.
- **Clang folder** and **xtool AppImage**: the AppImage is checked against the SHA-256 in BUILDING.md.
- **Before building**: Unity's iOS module, the SDK, clang, the AppImage, whether xtool is signed in
  (only that: the account itself is never shown), the iPhone, and where the build goes. The folder
  can't have spaces in its path.
- **Install on the connected iPhone when the build ends**: connect it with a cable, unlock it and tap
  **Trust**. Untick it to make only the `.ipa`.

**Building.** The other platforms are built first, then iOS, in five steps: Unity's export, il2cpp,
the Xcode project for xtool, xtool's build and signing, and the install.

![Building: Linux done, iOS at step 4 of 5](media/setup/linux-05d-building.png)

Each iOS build replaces the last one in `builds/ios`; the assistant asks before deleting it.

**On the iPhone.** With a free Apple account the app stops opening after 7 days (build it again to
renew it), and at most 3 apps installed this way fit on a device at once. The game's saves are in the
Files app, with backups in `Backup/`; copy them out before deleting the app, because deleting it
deletes them. To bring a save back, put it in the game's `Restore/` folder and open the game. If the
install fails, **Done** says why and has **Install now** to try again without building again.

## Coming back later

The assistant remembers your choices, in `~/.config/indestructible-port-kit/setup-state.json` on
Linux and `%APPDATA%\indestructible-port-kit\setup-state.json` on Windows, never in the project.
Opened again, it goes back to where you left off:

- with the project made, straight to **Build**, to build more platforms;
- if making the project stopped halfway, to **Make the project**, where **Start again** empties the
  folder first;
- if a tool, your copy or the project has moved, to the step where you can choose it again, saying
  what moved.

It also checks the tools again in the background, and goes back to **Requirements** if one changed.
To start from scratch, delete `setup-state.json`.

**Logs.** Each try writes a new log, named with its date and time, so trying again doesn't overwrite
the log of a try that failed. The newest 5 of each kind are kept:

- making the project: `logs/port-<date>-<time>.log`, in the folder that holds `setup-state.json`;
- each platform's build, Unity's own log: `builds/logs/<platform>-<date>-<time>.log`, such as
  `android-20261203-101500.log`;
- the iOS build and installing on the iPhone: `builds/logs/ios-….log` and `ios-install-….log`.

When something fails, the screen gives the log's path and an **Open log** link. The assistant adds
the reason at the end of the log, such as the exit code, or why the tool couldn't even start.

## Messages and what to do

| Message | What to do |
|---|---|
| **Still needed:** on Requirements | Install what the row says, then press **Check again** |
| **Only in your user folder** (Pillow) | On Windows, run the command under **How to install** in a terminal opened as administrator, or install Python just for you. Elsewhere, use a virtual environment or your system's Pillow package |
| **Not checked yet** for the AssetRipper archive | Press **Check archive…** and choose the archive you downloaded |
| **This folder isn't empty** | Choose a new folder, or an empty one |
| **Last time this stopped before the end** | Press **Start again**; it empties the folder first, after asking |
| **…has files the tools didn't make** | The assistant won't empty that folder: go back and choose another one |
| **Is Unity open?** | Close the Unity editor, then build |
| **FAILED** on Build | Press **Open log** under it: the end of the log says what went wrong. [TROUBLESHOOTING.md](TROUBLESHOOTING.md) lists the usual causes |
| **Something moved since last time** | Choose the tool, copy or folder again on that screen |
| **Its SHA-256 isn't the one in BUILDING.md** (xtool) | Download the AppImage again from xtool's release page |
| **Not signed in** (Apple account) | In a terminal: `xtool auth login` |
| **No iPhone connected over USB** | Connect it with a cable, unlock it and tap **Trust**; on Linux, `usbmuxd` must be installed |
| **This iPhone already has 3 apps installed with a free Apple account** | Delete one of them from the iPhone (copy its saves out first), then press **Install now** |

Messages from the tools themselves, in the logs: [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

## The same steps by hand

| Step | Command |
|---|---|
| Make the project | `python3 -I tools/port.py --game … --assetripper … --unity … --out …` ([BUILDING.md](BUILDING.md#make-the-project)) |
| Build | Unity in batch mode with the build method of each platform ([BUILDING.md](BUILDING.md#build-for-each-platform)) |
| iOS | `ios/build_ios.sh --project … --icons … --out … --bundle-id … --install` ([BUILDING.md](BUILDING.md#ios)) |

**Show command** on each screen gives the exact command with your paths.
