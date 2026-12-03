# Indestructible port kit

Turns **your own copy** of Indestructible 3.0.1 for iOS into a Unity 6 project that runs on today's
iPhones, Linux, Windows, macOS, Android and the web, with local (LAN) multiplayer in place of the
servers that were shut down.

This is an independent, unofficial fan project, not affiliated with or endorsed by Glu Mobile or
Electronic Arts. The kit contains no part of the game. There is no code, art, sound, text or data from it,
so you need your own copy of the game, obtained lawfully. The kit doesn't provide one or say how to get one.
Read [LEGAL.md](LEGAL.md) before using it. The kit holds only:

- tools that export your copy with AssetRipper and fix what the export gets wrong;
- the port's edits to the game's files, written as recipes. Each recipe adds the port's own text and
  points at the parts of your files it keeps or reuses ("copy tokens 120–180 of this file");
- the port's own new code and Unity 6 settings (`files/`).

Every recipe checks the SHA-256 of the file it edits, before and after. A copy that isn't 3.0.1 stops
the run with a message, so it can't leave you with a half-made project.

## Checking a release

Get the kit only from this repository. The recipes and files it installs become code that Unity runs
when you open the project, so a modified copy of the kit could run anything on your computer.

Releases are published on the Releases page with the kit as `indestructible-port-kit-<version>.zip` and a
`SHA256SUMS` file, and their tags are signed (GitHub shows them as **Verified**). CI checks that each
release's zip is exactly the signed tag's content. In the folder you downloaded both to:

```sh
sha256sum -c SHA256SUMS
```

## What you need

- Indestructible **3.0.1** for iOS (`com.glu.indesttm`), as an `.ipa` or the folder it unpacks to.
  Only the app's data is read. The game's executable is not used, so it may be encrypted.
- [AssetRipper](https://github.com/AssetRipper/AssetRipper) **2.0.0** (build `1ac666f`). Another
  version will name or write files differently, and the recipes will refuse them. Download it from its
  GitHub release and check it before unpacking; for Linux x64:

  ```sh
  echo "6f5d4352d36795b944243eb3ec790ec37dbca6d6756e52605bc8616e042d384e  AssetRipper_linux_x64.tar.xz" | sha256sum -c
  ```

  For other systems, compare with the SHA-256 that GitHub shows next to each file of the release.
- **Unity 6000.6.10f1**, with the modules for the platforms you want to build.
- Python 3.9 or newer, with [Pillow](https://pypi.org/project/pillow/) 11.3 or newer
  (`pip install -r requirements.txt`).

## Making the project

With Unity closed:

```sh
python3 -I tools/port.py --game Indestructible.ipa \
    --assetripper /path/to/AssetRipper.GUI.Free \
    --unity ~/Unity/Hub/Editor/6000.6.10f1/Editor/Unity \
    --out ~/indestructible-port
```

You get `~/indestructible-port/ExportedProject` (open it with Unity 6000.6.10f1) and
`~/indestructible-port/ios-icons`. The export takes about a minute. The Unity step imports the whole
project for the first time, which can take a long while.

Leave out `--unity` to stop before the Unity step. The tool then prints the one command still to run.

While it exports, AssetRipper runs a small web server on your computer (on a random port, reachable
only from your computer). It doesn't check which page a request comes from, and an export empties the
folder it writes to, so a malicious web page open at that moment could in principle use it. Don't
browse the web during the minute or so the export takes.

### What it does

| Step | Tool | Why |
|---|---|---|
| Check the copy, unpack the app without its executable | `port.py` | Only 3.0.1 matches the recipes |
| Export with AssetRipper | `port.py` | Fixed settings, the ones the recipes were made with |
| Name same-named assets | `canonical_names.py` | AssetRipper numbers them (`Mesh_12`) in disk order, so the numbering changes from one disk to another |
| Set GUIDs | `normalize_guids.py` | AssetRipper picks random ones on every export |
| Fix meshes | `fix_meshes.py` | Unity 6 reads Unity 3.5 triangle strips as lists, which shows as stripes |
| Fix ARGB4444 textures | `fix_argb4444.py` | Their colour channels come out rotated (magenta gold, purple icons) |
| Copy lightmaps | `copy_lightmaps.py` | Unity 6 ignores the old scenes' lightmap list; the port loads the lightmaps itself |
| Rename, copy and delete files | `move_files.py` | Names that differ only in case, and new files based on old ones |
| Apply the edits | `apply_recipes.py` | The port's changes to the game's code, shaders, prefabs, scenes and settings |
| Take out legacy particle emitters | `extract_particles.py` | Unity 6 no longer has them |
| Add the port's own files | `own_files.py install` | New code (LAN multiplayer, compatibility layer, build scripts) and settings |
| Make icons | `make_icons.py` | From your copy's iTunesArtwork |
| Convert particle effects | `convert_particles.py` | Gives each effect an equivalent ParticleSystem, in the Unity editor |

Each tool can also run on its own; `python3 -I tools/<tool>.py` with no arguments shows how. Every tool
can be run twice in a row safely.

## Building

On first open, the project copies the game's configuration to `Assets/Resources/BundlesData` and sets up
the build's scene list (menu **Indestructible**). Then build from **File > Build Profiles**, or from the
command line with Unity closed:

```sh
Unity -batchmode -quit -projectPath ExportedProject -buildTarget Linux64 \
    -executeMethod BuildLinux.Build -linuxOutput <folder>
```

The other build methods:

| Platform | Method | Output argument |
|---|---|---|
| Windows | `BuildDesktop.Windows` | `-desktopOutput` |
| macOS | `BuildDesktop.Mac` | `-desktopOutput` |
| Android | `BuildAndroid.Build` | `-androidOutput` |
| Web | `BuildWeb.Build` | `-webOutput` |
| iOS (Xcode project) | `BuildIOS.Export` | `-xcodeOutput` |

### iOS from Linux

`ios/build_ios.sh` makes a signed `.ipa` without a Mac. It exports the Xcode project, compiles it with
il2cpp and builds it with [xtool](https://github.com/xtool-org/xtool) 2.0 beta:

```sh
XTOOL_BETA=/path/to/xtool-2.0.0-beta.2-x86_64.AppImage ios/build_ios.sh \
    --project ~/indestructible-port/ExportedProject --icons ~/indestructible-port/ios-icons \
    --out ~/indestructible-port/build-ios --bundle-id com.yourname.indestructible \
    --clang-dir /path/to/swift-toolchain/usr/bin --install
```

It needs:

- the xtool 2.0.0-beta.2 AppImage from its GitHub release, checked:
  `echo "512fce299d48b0c59e7bd32787a07ecd018d61a529ed17757b9019d709a667fd  xtool-x86_64.AppImage" | sha256sum -c`;
- `xtool setup` done once, with your Apple account and the iOS SDK;
- a clang that can target `arm64-apple-ios`; a Swift toolchain's has one;
- Unity's iOS Build Support module.

The bundle id must be one of your own, because xtool signs the app with your account. With `--install`,
the app is installed on the iPhone connected over USB.

On a Mac, export with `BuildIOS.Export` and build the Xcode project as usual. The icons are in
`ios-icons/`; copy them into `Images.xcassets/AppIcon.appiconset`.

Multiplayer is local only: one player hosts a room on the Wi-Fi network and the others join by IP.
Browsers can't open the network connections it needs, so the web build is single player.

## Security and contributing

See [SECURITY.md](SECURITY.md) to report a problem, and [CONTRIBUTING.md](CONTRIBUTING.md) before
opening a pull request: `recipes/`, `files/` and `data/` only change through the maintainer tools, and
every commit is signed off under the Developer Certificate of Origin.

## For maintainers

The recipes are made from the finished port and a prepared export (every step above up to
`move_files.py`):

```sh
python3 -I tools/make_recipes.py <prepared export> <port project> recipes
python3 -I tools/own_files.py collect <port project>
python3 -I tools/check_recipes.py recipes <prepared export>        # must find no game text
python3 -I tools/check_repo.py                                     # must say OK
python3 -I -m unittest discover -s tests
python3 -I tools/canonical_names.py record <reference export>     # after a new AssetRipper version
```

`check_recipes.py` compares everything the kit writes or holds (recipe text, own files, data, docs) with
every text file of your prepared export, and fails on copied lines, runs of tokens (whatever the spacing
or letter case), copies with renamed identifiers, and passages cut into short pieces. A recipe may copy
from the game's files, but must never carry any of their text. It runs only locally: never upload an
export or the game to CI or anywhere else. `check_repo.py` needs no game and also runs in CI and as a
pre-commit hook (`git config core.hooksPath .githooks`). No automated check proves that nothing of the
game slipped in; review what you commit.

Both `make_recipes.py` and `own_files.py collect` swap the maintainer's app id for the kit's generic
one (`com.example.indestructible`); the table is `KIT_REPLACEMENTS` in `tools/recipes_common.py`.
Android builds use that id, so change it in `Assets/Editor/BuildAndroid.cs` before installing yours.

To publish a release (`v1.0` here), from a clean checkout of `main`:

```sh
git tag -s v1.0 -m "v1.0"
git archive --format=zip --prefix=indestructible-port-kit-v1.0/ -o indestructible-port-kit-v1.0.zip v1.0
sha256sum indestructible-port-kit-v1.0.zip > SHA256SUMS
git push origin v1.0
gh release create v1.0 indestructible-port-kit-v1.0.zip SHA256SUMS --verify-tag
```

Before publishing, `gitleaks git .` must find nothing (`.gitleaks.toml` has the one known false
positive).

## Legal

- The MIT license (`LICENSE`) covers only the kit's own work. It doesn't cover the game, nor anything the
  kit makes from your copy of it ([NOTICE.md](NOTICE.md)).
- Indestructible is © Glu Mobile / Electronic Arts. This project isn't affiliated with, sponsored or
  endorsed by them; names are used only to say which game the kit works with.
- Use your own, lawfully obtained copy. The kit doesn't decrypt the game or work around its protection.
- Don't share the exports, projects or builds the kit makes: they contain the game.
- Rights holders: see "Rights holder requests" in [LEGAL.md](LEGAL.md).
- Third-party tools: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Legal audit:
  [docs/audits/LEGAL_AUDIT.md](docs/audits/LEGAL_AUDIT.md).
