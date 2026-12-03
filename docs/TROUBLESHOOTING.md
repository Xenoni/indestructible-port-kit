# Troubleshooting

Messages are quoted as the tools print them. If your problem isn't here, open an
[issue](https://github.com/Xenoni/indestructible-port-kit/issues) with the full message, the log the
tool names, the kit commit (`git rev-parse --short HEAD`) and your operating system. Don't attach
pictures of the game; text and logs are enough.

- [Making the project](#making-the-project)
- [Unity](#unity)
- [iOS builds](#ios-builds)
- [Other platforms](#other-platforms)
- [Multiplayer](#multiplayer)

## Making the project

| Message | Cause and fix |
|---|---|
| `This is not Indestructible 3.0.1 (found ...)` | The copy is another version. The kit only works with 3.0.1 |
| `Couldn't find the app inside ...` / `Couldn't find the app in ... (expected Payload/<name>.app or an .app folder)` | `--game` must be the `.ipa`, or the folder it unpacks to |
| `... unpacks to N MB, far more than the game; is it the right file?` | The file isn't the game's IPA, or holds much more than it |
| `... is a link; the game's app has none. Unpack the IPA again.` | The unpacked folder contains symbolic links; unpack the `.ipa` again |
| `... isn't empty; give a new folder.` | `--out` must be a new or empty folder. To start over, give a new one |
| `AssetRipper didn't start; see <log>` / `AssetRipper stopped while starting; see <log>` | Check that `--assetripper` points at the `AssetRipper.GUI.Free` program of AssetRipper 2.0.0 and that it can run; the log says more |
| `AssetRipper didn't write a project; see <log>` | The export failed; see the log. Make sure the disk has room |
| `Same-named files renamed: ...; not matching the port: N` followed by a list | The export doesn't match the one the recipes were made from, almost always another AssetRipper version. Use 2.0.0 ([how to check it](BUILDING.md#check-assetripper)) |
| `not the expected file, left as it is: <path>` | The same: another AssetRipper version, a different copy of the game, or a step skipped. Start again with a new `--out` |
| `Recipes applied: N, already applied: N, failed: N` with failures | See the lines above it. If you ran tools one by one, run them in the [pipeline order](ARCHITECTURE.md#the-pipeline) |
| `Stopped: ... The kit's data may have been modified; get the kit again from its repository.` | A recipe or data file refers to a path outside the project. Get a fresh copy of the kit from this repository |
| `The particle conversion failed; see <log>` | Unity must be closed, and `--unity` must be the 6000.6.10f1 editor; the log has Unity's error |

Every tool can be run twice in a row safely, so after fixing a cause you can usually run the failed step
again. If in doubt, start over with a new `--out` folder.

## Unity

| Problem | What to do |
|---|---|
| The first import takes very long | Normal: Unity imports the whole game. Later opens are much faster |
| A batch build fails at once | Close the Unity editor first: batch builds can't open a project the editor has open |
| The console fills with `NullReferenceException` after changing a script during Play | The game keeps state in static variables. In *Preferences > General*, turn off domain reload when entering Play mode and on recompiling, and restart Play |
| Switching the build target takes long | Unity re-imports the assets for each target. Keep a copy of the project per platform |
| `Missing -linuxOutput <folder>/<name>.x86_64` (or the other output arguments) | Each build method needs its output argument; see [BUILDING.md](BUILDING.md#build-for-each-platform) |

## iOS builds

| Message or problem | What to do |
|---|---|
| `--project, --icons, --out and --bundle-id are needed (see --help)` | Give all four; `ios/build_ios.sh --help` shows them |
| `Unity not found at ... (set UNITY=...)` | Set `UNITY` to your Unity 6000.6.10f1 editor |
| `il2cpp not found at ... (install Unity's iOS Build Support module)` | Install the module in Unity Hub |
| `set XTOOL_BETA to the xtool 2.0 beta AppImage` | xtool 1.x can't build the Xcode project; download 2.0.0-beta.2 and check it ([BUILDING.md](BUILDING.md#ios)) |
| `iOS SDK not found at ... (run 'xtool setup' or set IOS_SDK=...)` | Run `xtool setup` once |
| `no clang on your PATH; give --clang-dir` | Give the folder of a clang that targets `arm64-apple-ios`, such as a Swift toolchain's `usr/bin` |
| `... already exists; give a new folder` | `--out` must be new |
| The app stopped opening after a week | Free Apple accounts sign apps for 7 days. Build or install again; a paid account lasts a year |
| The app can't be installed: too many apps | A free account allows 3 sideloaded apps at once; remove one |
| Progress lost after deleting the app | Deleting the app deletes its folder, backups included. Copy `Backup/` out with the Files app first |

## Other platforms

| Problem | What to do |
|---|---|
| macOS says the app can't be opened | The app isn't signed. Right click > **Open** the first time |
| The web build shows nothing when opened from disk | Serve the folder over HTTP, for example `python3 -m http.server 8000` in it |
| No multiplayer in the web build | Expected: browsers can't open the connections it needs |
| Android: where are my saves? | In the app's own folder, reachable only with `adb` |

## Multiplayer

See [MULTIPLAYER.md](MULTIPLAYER.md#troubleshooting): same network, the *Local Network* permission on
iOS, port 5055 on the host, networks that isolate devices, and second routers.
