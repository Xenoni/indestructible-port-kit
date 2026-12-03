# Architecture

How the kit turns a copy of the game into the port, without carrying any of the game itself.

- [The idea](#the-idea)
- [The pipeline](#the-pipeline)
- [Recipes](#recipes)
- [Verification](#verification)
- [Repository layout](#repository-layout)
- [Checks that keep the game out](#checks-that-keep-the-game-out)

## The idea

The port is a Unity 6 project made from the game's own files plus the port's changes and new code. The
game's files can't be published, so the kit publishes only the changes, in a form that needs the
user's own files to mean anything, and the tools that rebuild the project on the user's computer.

```mermaid
flowchart LR
    subgraph user["Provided by you, stays with you"]
        copy[("Your copy of the game")]
    end
    subgraph repo["This repository"]
        tools["Tools"]
        recipes["Recipes:<br/>the port's edits"]
        own["The port's<br/>own files"]
    end
    subgraph made["Made on your computer, never shared"]
        project["Unity 6 project"]
        builds["Builds"]
    end
    copy --> project
    tools --> project
    recipes --> project
    own --> project
    project --> builds
    classDef userc stroke:#d4520a,stroke-width:2px
    classDef repoc stroke:#2f81f7,stroke-width:2px
    class copy,project,builds userc
    class tools,recipes,own repoc
```

## The pipeline

`tools/port.py` runs every step in order. Each tool can also run on its own
(`python3 -I tools/<tool>.py` with no arguments shows how), and every tool can be run twice in a row
safely.

| # | Step | Tool | Why |
|---|---|---|---|
| 1 | Check the copy; unpack the app without its executable | `port.py` | Only 3.0.1 matches the recipes; the executable isn't needed |
| 2 | Export with AssetRipper 2.0.0 | `port.py` | Fixed settings, the ones the recipes were made with |
| 3 | Name same-named assets | `canonical_names.py` | AssetRipper numbers them (`Mesh_12`) in disk order, which changes from one disk to another |
| 4 | Set GUIDs | `normalize_guids.py` | AssetRipper picks random ones on every export |
| 5 | Fix meshes | `fix_meshes.py` | Unity 6 reads Unity 3.5 triangle strips as lists, which shows as stripes |
| 6 | Fix ARGB4444 textures | `fix_argb4444.py` | Their colour channels come out rotated (magenta gold, purple icons) |
| 7 | Copy lightmaps | `copy_lightmaps.py` | Unity 6 ignores the old scenes' lightmap list; the port loads the lightmaps itself |
| 8 | Rename, copy and delete files | `move_files.py` | Names that differ only in case, and new files based on old ones |
| 9 | Apply the edits | `apply_recipes.py` | The port's changes to the game's code, shaders, prefabs, scenes and settings |
| 10 | Take out legacy particle emitters | `extract_particles.py` | Unity 6 no longer has them |
| 11 | Add the port's own files | `own_files.py install` | New code (local multiplayer, compatibility layer, build scripts) and settings |
| 12 | Make icons | `make_icons.py` | From your copy's own artwork |
| 13 | Convert particle effects | `convert_particles.py` | Gives each effect an equivalent particle system, in the Unity editor |

Steps 3 to 8 produce what the maintainer tools call a *prepared export*: the input the recipes were
made from.

## Recipes

A recipe describes how one file of the prepared export becomes the port's version of it. It is a JSON
file under `recipes/`, at the same path as the file it edits:

```json
{
  "path": "Assets/Scripts/Assembly-CSharp/Example.cs",
  "base": "<SHA-256 of the prepared file>",
  "result": "<SHA-256 of the port's file>",
  "ops": [
    {"at": 120, "del": 3, "ins": ["text written for the port", [130, 180], ["Assets/Other.cs", 10, 24]]}
  ]
}
```

Files are split into tokens (runs of whitespace, identifiers, numbers and single other characters,
never crossing a line). Each operation deletes `del` tokens at token `at` and inserts a list of pieces:

| Piece | Meaning |
|---|---|
| `"text"` | Text written for the port |
| `[start, end]` | Copy these tokens of the same file, as exported |
| `[path, start, end]` | Copy these tokens of another code file of the export (`.cs` or `.shader` only) |

So a recipe holds the port's own text and *positions* in your files, never their content. Every run of
4 or more tokens found in the same file, or of 6 or more found in another code file, is written as a
copy, not as text. `apply_recipes.py` works out every result from the files as exported before writing
any of them.

## Verification

- **Before:** a recipe only applies to a file whose SHA-256 is `base`. A file with neither hash is
  reported and left untouched: that export isn't the one the recipes were made for.
- **After:** the result must hash to `result`, or the file is left as it is and the run fails.
- **Again:** a file that already has the `result` hash is skipped, so the tool can run twice.
- **Kit data:** tools refuse paths outside the project (`safe_path`), so a modified recipe or data file
  can't write elsewhere on your disk. If kit data looks wrong, they stop and ask you to get the kit
  again from this repository.

## Repository layout

| Path | What it is |
|---|---|
| `tools/` | Python tools for users (the pipeline) and for the maintainer (making recipes, checks) |
| `recipes/` | One recipe per edited file of the game, generated by the maintainer tools |
| `files/` | The port's own files: new C# code (`Compat/`, `Compat/Lan/`, `Assets/Editor/`), Unity 6 settings and `.meta` files |
| `data/` | Facts the tools need: expected GUIDs, canonical names, file moves, own-file and particle lists |
| `unity/` | Editor script for the particle conversion, run by `convert_particles.py` |
| `ios/` | Building and signing the iOS app on Linux |
| `tests/` | Tests of the checks, on made-up files |
| `docs/` | Documentation; `docs/media/` holds the kit's own artwork |
| `.github/` | CI workflow, issue and pull request templates, code owners |

What the port's own code does, briefly:

| Code | Purpose |
|---|---|
| `Compat/Lan/` | Local multiplayer: the room server and the network layer under the game's Photon client ([MULTIPLAYER.md](MULTIPLAYER.md)) |
| `Compat/LegacyLightmaps.cs`, `LegacyLightmapRenderer.cs` | Load the scenes' lightmaps and feed them to the game's shaders |
| `Compat/LegacyScenes.cs`, `LegacyUtil.cs`, `LegacyShims.cs`, `LegacyAudio.cs` | Unity 3.5 behaviour the game relies on: scene loading, activation order, audio |
| `Compat/SaveBackup.cs` | Save backups and restore |
| `Compat/FrameRateControl.cs`, `FpsOverlay.cs` | Frame rate limit and FPS counter |
| `Compat/DesktopTextInput.cs` | Keyboard text entry on desktop |
| `Compat/CInAppPurchaseClosed.cs` | The closed store that replaces StoreKit |
| `Compat/WebGLShims.cs` | APIs web builds lack |
| `Assets/Editor/` | Build methods for each platform, scene list and game data setup, physics test bench |

## Checks that keep the game out

| Check | Where it runs | What it does |
|---|---|---|
| `tools/check_recipes.py` | Locally, by the maintainer, with a prepared export | Compares everything the kit writes or holds with every text file of the export; fails on copied lines, runs of tokens, copies with renamed identifiers and passages cut into pieces |
| `tools/check_repo.py` | Pre-commit hook and CI | Only known file types in known places; no game files, binaries, archives, encoded blobs, Git LFS, submodules or keys, in the tree or in any commit; SVG artwork must be self-contained |
| gitleaks | CI | Secrets in every commit |
| Dependency licenses | CI | Installed requirements must have the reviewed licenses |
| DCO | CI, on pull requests | Every commit is signed off |
| Release assets | CI, on releases | The zip must be exactly the signed tag's content |

No automated check proves that nothing of the game slipped in; the maintainer reviews what is
committed. How the recipes are regenerated: [MAINTAINING.md](MAINTAINING.md).
