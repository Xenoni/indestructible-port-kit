# Maintaining the kit

For the maintainer: how the recipes and own files are made from the finished port, the checks to run
before committing, and how to publish a release. Contributors don't need any of this: `recipes/`,
`files/` and `data/` only change through these tools ([CONTRIBUTING.md](../CONTRIBUTING.md)).

## Regenerating the kit

The recipes are made from the finished port and a *prepared export*: an export of a copy of the game
taken through every step up to `move_files.py` ([the pipeline](ARCHITECTURE.md#the-pipeline)).

```sh
python3 -I tools/make_recipes.py <prepared export> <port project> recipes
python3 -I tools/own_files.py collect <port project>
python3 -I tools/check_recipes.py recipes <prepared export>        # must find no game text
python3 -I tools/check_repo.py                                     # must say OK
python3 -I -m unittest discover -s tests
python3 -I tools/canonical_names.py record <reference export>     # after a new AssetRipper version
```

- `make_recipes.py` picks, among equivalent copies, whichever it finds first, which depends on the
  order of the export's folders on disk. Regenerating from another export can therefore rewrite
  recipes of files that didn't change, with the same result. Restore those with `git checkout` so a
  commit holds only real changes, then apply the kit to a copy of the prepared export and compare the
  result with the port.
- Both `make_recipes.py` and `own_files.py collect` pass the port's text through `for_kit`
  (`tools/recipes_common.py`): the maintainer's app id becomes the kit's generic one
  (`com.example.indestructible`), and scripting defines in the project settings are dropped, so the kit
  always builds with the store closed and the test button only in development builds. The table is
  `KIT_REPLACEMENTS` and `KIT_PATTERNS`, with tests in `tests/test_recipes_common.py`.

## The content checks

`check_recipes.py` compares everything the kit writes or holds (recipe text, own files, data, docs) with
every text file of the prepared export. It fails on copied lines, runs of tokens (whatever the spacing or
letter case), copies with renamed identifiers, and passages cut into short pieces. A recipe may copy
from the game's files, but must never carry any of their text. It runs only locally: never upload an
export or the game to CI or anywhere else.

`check_repo.py` needs no game and also runs in CI and as a pre-commit hook:

```sh
git config core.hooksPath .githooks
```

No automated check proves that nothing of the game slipped in; review what you commit.

## Artwork

`docs/media/` holds the kit's own artwork, as SVG. `check_repo.py` accepts an SVG there if it is a
self-contained drawing: well-formed, no scripts, embedded or linked pictures, style sheets, event
handlers, links or addresses. Never add images of the game, its logos or its publishers' brands
([LEGAL.md](../LEGAL.md#screenshots-logos-and-promotional-material)).

### Screenshots of the setup assistant

`docs/media/setup/` holds the screenshots [SETUP_ASSISTANT.md](SETUP_ASSISTANT.md) shows. Make them
again whenever the assistant's screens change:

```sh
xvfb-run -a -s "-screen 0 1600x1000x24" python3 -I tools/setup_screenshots.py docs/media/setup
```

The tool opens the real assistant with sample data (user `you`, sample paths, every check ready,
steps that look under way) and runs nothing: no game, Unity, AssetRipper or xtool, no account or
device, and your own saved state is left alone. It saves small PNGs with no metadata, under the names
`SCREENSHOT_NAMES` in `tools/check_repo.py` lists. `check_repo.py` accepts nothing else there: only
those names, at most 300 KB each, with only image data in them.

Look at every screenshot before committing it. It must show only the assistant's window, with sample
data: never the game, its icon or a build running, nor a real name, path, account or device. Without
`xvfb-run` the tool uses your desktop, and its theme and fonts; with it, give it a screen bigger than
the window, as above (xvfb-run's own is 640x480, and the tool stops rather than save a cut-off window).
The Windows screenshots come from a run on a Windows desktop, with a Python that has Pillow:
`py -I tools\setup_screenshots.py docs\media\setup`. Their names are already in `SCREENSHOT_NAMES`.

## Publishing a release

From a clean checkout of `main` (`v1.0` here):

```sh
git tag -s v1.0 -m "v1.0"
git archive --format=zip --prefix=indestructible-port-kit-v1.0/ -o indestructible-port-kit-v1.0.zip v1.0
sha256sum indestructible-port-kit-v1.0.zip > SHA256SUMS
git push origin v1.0
gh release create v1.0 indestructible-port-kit-v1.0.zip SHA256SUMS --verify-tag
```

Before publishing, run `check_recipes.py` on a fresh local export, then `check_repo.py`, and make sure
`gitleaks git .` finds nothing (`.gitleaks.toml` has the one known false positive). CI checks the
release: exactly the zip and `SHA256SUMS`, valid checksums, and a zip identical to `git archive` of the
tag; otherwise the release is turned back into a draft. Consider creating releases as drafts first.

Android builds use the generic application id; to install your own, change `ApplicationId` in
`Assets/Editor/BuildAndroid.cs`.
