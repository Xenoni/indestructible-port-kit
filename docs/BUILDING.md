# Building

From your copy of the game to a build you can play. The [README](../README.md#quick-start) has the
short version; this page has every step and the details for each platform. The
[setup assistant](SETUP_ASSISTANT.md) runs the same steps in a window.

- [Get the kit](#get-the-kit)
- [Check AssetRipper](#check-assetripper)
- [Make the project](#make-the-project)
- [Open it in Unity](#open-it-in-unity)
- [Build for each platform](#build-for-each-platform): [Linux](#linux), [Windows](#windows),
  [macOS](#macos), [Android](#android), [Web](#web), [iOS](#ios)

The commands are for a Linux shell, where the tools have been used. On macOS and Windows the same steps
should apply with that system's paths, but they haven't been verified there.

## Get the kit

Get the kit only from this repository. The recipes and files it installs become code that Unity runs
when you open the project, so a modified copy of the kit could run anything on your computer.

```sh
git clone https://github.com/Xenoni/indestructible-port-kit.git
cd indestructible-port-kit
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` asks only for [Pillow](https://pypi.org/project/pillow/) 11.3 or newer, used to make
the icons.

**Releases.** There are none yet. When releases are published, each will have the kit as
`indestructible-port-kit-<version>.zip` and a `SHA256SUMS` file, from a signed tag (GitHub shows it as
**Verified**), and CI checks that the zip is exactly the tag's content. Check the download in the
folder that holds both files:

```sh
sha256sum -c SHA256SUMS          # Linux
shasum -a 256 -c SHA256SUMS      # macOS
```

## Check AssetRipper

The recipes were made from an export by [AssetRipper](https://github.com/AssetRipper/AssetRipper)
**2.0.0** (build `1ac666f`). Another version names or writes files differently, and the recipes refuse
the result. Download 2.0.0 from its GitHub release and check the archive before unpacking it; for
Linux x64:

```sh
echo "6f5d4352d36795b944243eb3ec790ec37dbca6d6756e52605bc8616e042d384e  AssetRipper_linux_x64.tar.xz" | sha256sum -c
```

For other systems, compare with the SHA-256 that GitHub shows next to each file of the release. The
kit runs the program `AssetRipper.GUI.Free` from the unpacked folder.

### AssetRipper and your browser

While it exports, AssetRipper runs a small web server on your computer, on a random port that only
your computer can reach. Version 2.0.0 doesn't check which page a request comes from, and an export
empties the folder it writes to, so a malicious web page open at that moment could in principle use it.
**Don't browse the web during the minute or so the export takes.** This was reported to AssetRipper
([AssetRipper#2446](https://github.com/AssetRipper/AssetRipper/issues/2446)) and fixed after 2.0.0;
the kit stays on 2.0.0 because its recipes were made from that version's export.

## Make the project

With Unity closed:

```sh
python3 -I tools/port.py --game /path/to/Indestructible.ipa \
    --assetripper /path/to/AssetRipper.GUI.Free \
    --unity ~/Unity/Hub/Editor/6000.6.10f1/Editor/Unity \
    --out ~/indestructible-port
```

| Option | Meaning |
|---|---|
| `--game` | Your copy: the `.ipa`, or the folder it unpacks to (`Payload/<name>.app` or the `.app` itself) |
| `--assetripper` | The `AssetRipper.GUI.Free` program of AssetRipper 2.0.0 |
| `--out` | A new folder; the tool refuses one that isn't empty |
| `--unity` | Optional. The Unity 6000.6.10f1 editor, for the last step (particle conversion). Without it, the tool stops before that step and prints the command to run |

You get:

- `~/indestructible-port/ExportedProject`, the Unity project;
- `~/indestructible-port/ios-icons`, the iOS app icons, made from your copy's artwork.

The export takes about a minute. The Unity step imports the whole project for the first time, which
can take a long while. Every step checks its input: an export that isn't the expected one stops the
run with a message instead of giving a broken project. What each step does is in
[ARCHITECTURE.md](ARCHITECTURE.md#the-pipeline).

Only the app's data folder is read. The game's executable is left out, so it doesn't matter whether it
is encrypted.

## Open it in Unity

Open `ExportedProject` with Unity **6000.6.10f1** (Unity Hub: **Add project from disk**). On first open
the project copies the game's configuration to `Assets/Resources/BundlesData` and sets up the build's
scene list. Both are also in the **Indestructible** menu (*Prepare Game Data*, *Set Up Build Scenes*).

To try the game in the editor, open `Assets/Scenes/Boot/BootScene.unity` and press **Play**. It looks
best in the **Simulator** view with an iPhone in landscape.

## Build for each platform

Build from **File > Build Profiles**, or from the command line with Unity closed. From the folder that
holds `ExportedProject`, with `Unity` standing for the path of the Unity 6000.6.10f1 editor:

```sh
Unity -batchmode -quit -projectPath ExportedProject -buildTarget <target> \
    -executeMethod <method> <output argument> -logFile build.log
```

| Platform | `<target>` | `<method>` | `<output argument>` | Unity module |
|---|---|---|---|---|
| Linux | `Linux64` | `BuildLinux.Build` | `-linuxOutput <folder>/Indestructible.x86_64` | Linux Build Support |
| Windows | `Win64` | `BuildDesktop.Windows` | `-desktopOutput <folder>/Indestructible.exe` | Windows Build Support (Mono) |
| macOS | `OSXUniversal` | `BuildDesktop.Mac` | `-desktopOutput <folder>/Indestructible.app` | Mac Build Support (Mono) |
| Android | `Android` | `BuildAndroid.Build` | `-androidOutput <folder>/Indestructible.apk` | Android Build Support, with OpenJDK and the Android SDK & NDK |
| Web | `WebGL` | `BuildWeb.Build` | `-webOutput <folder>` | Web Build Support |
| iOS | `iOS` | `BuildIOS.Export` | `-xcodeOutput <folder>` | iOS Build Support |

Switching the build target re-imports the project's assets, which takes a while. If you build for
several platforms, a copy of the project per platform saves time (on Btrfs or XFS, `cp --reflink`
makes the copy almost free).

How well each platform has been tested: [COMPATIBILITY.md](COMPATIBILITY.md).

### Linux

```sh
Unity -batchmode -quit -projectPath ExportedProject -buildTarget Linux64 \
    -executeMethod BuildLinux.Build -linuxOutput build-linux/Indestructible.x86_64
./build-linux/Indestructible.x86_64
```

The mouse works as touch, and the keyboard types names and IP addresses.

### Windows

`BuildDesktop.Windows` builds a 64-bit Windows player with Mono, which Unity can do from Linux (IL2CPP
for Windows needs Windows). It has been run under Wine on Linux, not yet on Windows itself.

### macOS

`BuildDesktop.Mac` builds a universal app (Intel and Apple silicon) with Mono. The app isn't signed:
the first time, open it with right click > **Open**. The build leaves out
`Resources/tapjoyresources.bundle` (two images of a defunct ad SDK), which macOS would take for a plugin
with no executable. Nobody has reported running it yet.

### Android

`BuildAndroid.Build` makes an ARM64 APK signed with Unity's debug key, under the application id
`com.example.indestructible`. To install it next to other apps of yours, change `ApplicationId` in
`Assets/Editor/BuildAndroid.cs` to an id of your own first.

Unity 6.6 no longer builds x86_64 for Android. It has been tested in the Android emulator on an x86_64
*Google APIs* system image (API 30 or newer), which translates ARM64 apps:

```sh
emulator -avd <name> -gpu host
adb install -r build-android/Indestructible.apk
```

Saves and their backups live in the app's own folder, which on Android only `adb` can reach. In local
multiplayer the emulator can join a host on your network; to host from it, forward the port from the
emulator console: `redir add tcp:5055:5055`.

### Web

`BuildWeb.Build` makes a WebGL 2 build with uncompressed files and a 1280×720 canvas, so any static file
server works. Browsers don't run it from a file opened on disk; serve the folder:

```sh
cd build-web && python3 -m http.server 8000
```

Then open <http://localhost:8000>. The first load downloads about 136 MB, which the browser caches. The
web build is single player: a browser can't open the network connections local multiplayer uses. It
carries the game's assets, so **serve it only on your own computer or network**, never on the internet.

### iOS

#### From Linux, without a Mac

`ios/build_ios.sh` makes a signed `.ipa` and can install it on an iPhone connected over USB:

1. Unity exports the Xcode project;
2. il2cpp compiles the game's C++ for arm64;
3. the Xcode project is adapted for xtool;
4. [xtool](https://github.com/xtool-org/xtool) 2.0 beta builds and signs the `.ipa` with your Apple
   account;
5. with `--install`, xtool installs it.

You need:

- Unity's **iOS Build Support** module;
- the **xtool 2.0.0-beta.2** AppImage from its GitHub release, checked:

  ```sh
  echo "512fce299d48b0c59e7bd32787a07ecd018d61a529ed17757b9019d709a667fd  xtool-x86_64.AppImage" | sha256sum -c
  ```

- `xtool setup` done once, with your Apple account and the iOS SDK;
- a **clang that can target `arm64-apple-ios`**, with `clang++` and `llvm-ar` next to it; a Swift
  toolchain's `usr/bin` has them.

```sh
XTOOL_BETA=/path/to/xtool-x86_64.AppImage ios/build_ios.sh \
    --project ~/indestructible-port/ExportedProject --icons ~/indestructible-port/ios-icons \
    --out ~/indestructible-port/build-ios --bundle-id com.yourname.indestructible \
    --clang-dir /path/to/swift-toolchain/usr/bin --install
```

| Option | Meaning |
|---|---|
| `--project`, `--icons` | What `tools/port.py` made |
| `--out` | A new folder for the Xcode project, the native code and the `.ipa` |
| `--bundle-id` | An identifier of your own: xtool signs the app with your account under it |
| `--clang-dir` | The folder with `clang`, `clang++` and `llvm-ar`; default: that of the `clang` on your `PATH` |
| `--install` | Install on the iPhone connected over USB (unlocked) when done |
| `--debug` | Debug configuration instead of Release |

Environment variables: `UNITY` (the editor; default `~/Unity/Hub/Editor/6000.6.10f1/Editor/Unity`),
`XTOOL_BETA` (required), `XTOOL` (the xtool used to install; default `xtool`), `IOS_SDK` (default: the
SDK `xtool setup` installed).

The `.ipa` ends up in `<out>/Xcode-Linux/xtool/Indestructible.ipa`. With a free Apple account the app
runs for 7 days before it has to be installed again, and at most 3 sideloaded apps can be installed at
once; a paid developer account lasts a year.

On the iPhone, the game's folder appears in the **Files** app, with automatic backups of the save in
`Backup/` and a `Restore/` folder to bring a save back. The first time you host or join a match, iOS
asks for permission to use the local network.

#### On a Mac

Export with `BuildIOS.Export` and build the Xcode project as usual. Copy the icons from `ios-icons/`
into `Unity-iPhone/Images.xcassets/AppIcon.appiconset`. This path hasn't been verified by the
maintainer.
