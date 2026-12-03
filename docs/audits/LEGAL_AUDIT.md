# Legal and IP compliance audit — `indestructible-port-kit`

- **Date:** 2026-12-03
- **Repository:** `Xenoni/indestructible-port-kit` (public), branch `main` at `eafdb65` plus the changes
  described here (not yet committed when this report was written)
- **Auditor:** Claude (AI assistant), at the maintainer's request

**This is not legal advice.** It is a technical audit that looks for legal risk. It reduces risk; it can't
establish that the project or any use of it is lawful. Points that need a lawyer are listed in
[section 10](#10-for-a-lawyer).

## 1. Executive summary

**Proprietary material.** No proprietary material of the game was found in the repository, in its
history or in any GitHub-side artifact.
- The 459 tracked files and all 475 blobs in the 5 commits are text.
- There are no releases, tags, other branches, forks, Git LFS objects, submodules or Actions artifacts.
- Everything the kit writes or holds was compared with every text file of a real export of the game:
  no game text was found. Only Unity-generated settings match, by nature.

**Main risks.** The main legal risks don't come from what the repository *contains* but from what the
kit *does* and from the model the project rests on:
1. **Adaptations made from each user's copy.** Users rebuild ("bring your own copy") and port the game,
   using an export that AssetRipper decompiles on their own machine.
2. **Two optional changes to the game's economy that read as "unlocks" rather than preservation:**
   - every in-app purchase is delivered free;
   - a "MAX STATS" button grants maximum money and level in every build.

   Both were changed on 2026-12-03, after this audit was published (F-02, F-03).
3. **Contractual restrictions** (the app's license) that bind users regardless of copyright exceptions.

**Implemented in this audit (low-risk, technical):**
- a strict distribution-policy checker (`tools/check_repo.py`) for the tree, the history and release
  archives;
- a much stronger content checker (`tools/check_recipes.py`): whitespace and case insensitive runs,
  renamed copies, passages cut into pieces, and coverage of all kit files, not just recipes;
- 23 tests on synthetic data;
- a pre-commit hook and a hardened GitHub Actions workflow, which also withdraws bad releases;
- an extended `.gitignore`;
- `LEGAL.md`, `NOTICE.md` and `THIRD_PARTY_NOTICES.md`, with a takedown procedure and a policy on
  screenshots and logos;
- DCO sign-off and a provenance checklist for contributions;
- updates to `README.md`, `CONTRIBUTING.md` and `SECURITY.md`.

**Pending maintainer decisions:**
- optionally, hashing the asset names in `data/` (F-06);
- and getting a lawyer's view on the points in section 10.

| ID | Finding | Level | Status |
|---|---|---|---|
| F-01 | No proprietary material in tree, history or GitHub artifacts | Informational | Verified |
| F-02 | Free in-app purchases (`CInAppPurchaseFree`) | Medium | **Fixed** (2026-12-03): store closed by default |
| F-03 | "MAX STATS" button in every build | Medium | **Fixed** (2026-12-03): editor and development builds only |
| F-04 | The project's model: user-side decompilation and adaptation of the game | Medium | Documented; lawyer |
| F-05 | Recipes encode modifications of the game's code (derivative-work instructions) | Medium | Mitigated (checks, docs); lawyer |
| F-06 | Factual data derived from the game (asset names, clip names) | Low | Documented; optional hashing |
| F-07 | Code that implements the game's interfaces | Low | Documented |
| F-08 | `Integrity` stubs report a "trusted" device | Low | Documented; optional change |
| F-09 | Local multiplayer reimplements the server side of Photon | Low | Documented; limitation noted |
| F-10 | Use of the "Indestructible" name and other marks | Low | Mitigated (disclaimers, policy) |
| F-11 | Content checker too weak (exact lines, recipes only) | Medium | **Fixed** |
| F-12 | No automated barrier against committing game files | Medium | **Fixed** (hook, CI, `.gitignore`) |
| F-13 | Actions disabled, so the new checks didn't run on GitHub | Medium | **Fixed** (2026-12-03) |
| F-14 | Missing legal documents, takedown procedure, contribution provenance | Medium | **Fixed** |
| F-15 | No DRM circumvention, decryption or download of copies | Informational | Verified |

## 2. Scope and method

**Inspected:**

- **Every tracked file** (459) at `eafdb65`, and **every blob of every commit** (475 blobs, 5 commits):
  - type, size, binary content and magic bytes;
  - encoded blobs, LFS pointers, submodules and links;
  - file names.
- **Refs and GitHub side** (with `gh api`):
  - branches (only `main`), tags (none), releases (none) and forks (none);
  - Actions runs: 2, both Dependabot dependency-graph updates, with no artifacts;
  - Actions is disabled.
- **Recipes:**
  - all 352: structure, every written piece, cross-file copies and targets;
  - every recipe edit that touches purchases, currency, unlocks, integrity checks or network code.
- **Own files** (`files/`, 73): every C# file read for behaviour and provenance; Unity-generated files
  identified.
- **Data** (`data/`): what it reveals about the game.
- **Docs, tools and iOS template:** URLs, download code, the claims they make.
- **Content comparison against the game:** a fresh prepared export, made locally by the kit's own
  pipeline from the maintainer's copy of 3.0.1 (outside the repository, never uploaded).
  - The comparison measured exact lines, token runs of every length, identifier-masked structure and
    per-file spread.
  - Its sensitivity was checked by injecting real game text into a throwaway copy of the kit: exact,
    renamed, cut into 7-token pieces, and a localization sentence. All four were caught; the copy was
    deleted.
- **The private port** (`indestructible-port`, read only), to confirm how the shop, the MAX STATS
  button and `Integrity` behave in builds.
- **Legal and policy sources:** listed in [section 11](#11-sources), with what couldn't be read.

**Not inspected:**

- The game's `Photon3Unity3D.dll` and other DLLs: AssetRipper keeps them as binaries, so the text
  comparison can't cover similarity between the kit's LAN code and Photon's code.
- The maintainer's GitHub account settings.
- Trademark registers (USPTO, SIC).
- Glu's original terms for Indestructible, which weren't found.
- Anything outside the kit except the private port as noted.

## 3. Findings

Levels:
- **Critical:** proprietary material distributed now, or a feature whose main purpose is circumvention.
- **High:** a likely infringement or a clear policy violation that a rights holder could act on quickly.
- **Medium:** a real legal or contractual exposure that depends on interpretation, or a missing control
  that makes such exposure likely.
- **Low:** limited exposure, mostly reputational, or facts and functional elements.
- **Informational:** no risk found, or context.

### F-01 — No proprietary material in the repository or its history (Informational)

- **Evidence:**
  - `tools/check_repo.py` and `tools/check_repo.py --history` report nothing.
  - 0 of 475 blobs contain NUL bytes.
  - No file in any commit has a game, media, archive or binary extension.
  - No file was ever deleted, so nothing was removed and left in the history.
  - `tools/check_recipes.py recipes <export>` reports **0** matches outside Unity-generated files.
- **Earlier measurements on the real export:**
  - **Recipes:** of 62,667 written tokens, the longest run shared with the game is 6 tokens, all
    trivial syntax (`) ; } else if (`) or a fact (the bundle id `com.glu.indesttm` in
    `recipes/.../Glu/UnityBuildSystem/BuildInfo.cs.json`).
  - **Own code:** the longest matches are idioms (a 28-token `using System…` block, `for` loops) and
    method signatures of game interfaces (F-07).
  - **Unity-generated files:** they match Unity-generated text of the export. Examples are the module
    list in `files/Packages/packages-lock.json` and Unity's default navigation layers in
    `files/ProjectSettings/NavMeshAreas.asset`, a 424-token match with the export's
    `NavMeshLayers.asset`. This is Unity's default content, not Glu's.
- **Why Informational:** there is nothing to remove. It is recorded because a negative result is
  evidence too.

### F-02 — Every in-app purchase is delivered free (Medium)

- **Where:**
  - `files/Assets/Scripts/Assembly-CSharp/Compat/CInAppPurchaseFree.cs`:
    - line 8: the class;
    - line 51: price shown as `IDS_SHOP_ITEM_FREE`;
    - lines 65–76: `BuyProduct`, which always succeeds.
  - The recipes that select it and adapt the shop:
    - `recipes/Assets/Scripts/Assembly-CSharp/ICInAppPurchase.cs.json` (op 1: `new CInAppPurchaseFree()`);
    - `IAPShopItemSimple.cs.json` (op 9);
    - `Dialogs.cs.json` (op 5).
- **What it does:** the original shop sold gold, credits and boosts through StoreKit, whose native
  plugin doesn't exist in the export. The port replaces it with a store where every product is free
  and every purchase succeeds at once.
- **Why Medium:**
  - It changes the game's economic design and delivers what was a paid entitlement without payment.
  - Legally this is probably not circumvention of a technological measure that protects the work: the
    content is already in the user's copy, and the store was a payment flow, not an access control.
    Whether it could be argued otherwise is for a lawyer (section 10).
  - The licence the user accepted restricts modification, except where the law prohibits that
    restriction (Apple standard EULA). Tools offering free paid content are a common target of
    complaints.
  - It weakens the project's preservation positioning. It is not High: the store can't be used anyway
    (the app is gone from the store and StoreKit isn't available to the port), no payment system is
    attacked, and no service is defrauded.
- **Technically necessary vs optional:**
  - **Necessary:** replacing StoreKit with something that doesn't crash and lets the game run offline.
  - **Optional:** making purchases *succeed*.
- **Alternatives, for the maintainer to choose:**
  - **A. "Store closed" (least controversial):** `IsAvailable()` returns `false`. The game shows its
    own "store not available" dialog and the economy stays as earned in play.
  - **B. Earned-only:** keep the shop pages but have products fail with a clear message, so they can
    be seen but not obtained.
  - **C. Keep the free shop, off by default:** a setting or build flag, documented as a preservation
    convenience.
  - **D. Keep as is**, and document it.
  - A, B and C need the change made in the private port and the kit regenerated (CONTRIBUTING:
    `files/` and `recipes/` come only from the maintainer tools). They weren't made in this audit,
    because they change gameplay.
- **Status:** fixed on 2026-12-03, after this audit was published, with option C, closed by default.
  - Normal builds use `Compat/CInAppPurchaseClosed.cs`. No product is available and nothing can be
    bought, so currency and boosts are only earned in play.
  - The game's own code shows the packs and the post-match boost as unavailable.
  - The currency buttons show a port dialog saying the store is closed. Running out of money shows the
    game's usual "insufficient funds" message instead of opening the shop.
  - The free store is compiled in only with the `PORT_FREE_SHOP` scripting define, which neither the
    kit's project settings nor its build scripts set.
  - The maintainer tools drop any scripting defines from the project settings they put in the kit
    (`for_kit` in `tools/recipes_common.py`, with a test).
  - Checked: the port's scripts compile for a normal build, a development build and a normal build with
    `PORT_FREE_SHOP`. The kit applied to a copy of the reference export gives files identical to the
    port's, and `check_recipes.py` finds 0. Not yet checked on a device.

### F-03 — "MAX STATS" button grants maximum money and level in every build (Medium)

- **Where:**
  - `files/Assets/Scripts/Assembly-CSharp/Compat/LegacyCheat.cs`:
    - lines 8–13: 9,999,999 soft and 99,999 hard currency, 10,000 influence;
    - line 50: `Apply()`, reachable outside the editor.
  - `recipes/Assets/Scripts/Assembly-CSharp/PanelProfile.cs.json`, ops 9 and 12: `OnMaxProgressButtonTap`.
  - `recipes/Assets/Scenes/Garage/GarageScene.unity.json`, op 61: the button.
  - The "MAX STATS" label in all ten localization recipes.
  - In the port, the button is wired in the garage scene with no build condition.
- **Why Medium:** same reasoning as F-02, and stronger. It is a cheat available to every user of
  every build, it has no preservation purpose (the comment calls it a "test account"), and it is the
  kind of feature terms of service single out. The EA User Agreement, section 7(C), names "cheat"
  and "trainer" programs; whether those terms apply to a 2013 Glu iOS game is uncertain (section 10).
- **Recommendation:**
  - Limit the button and `Apply()` to the editor and development builds, for example
    `#if UNITY_EDITOR || DEVELOPMENT_BUILD`, or `Debug.isDebugBuild` around the button's activation.
  - Or remove the button from the scene.
  - This is a small, low-risk change, but it changes what players see, so it is left to the maintainer
    (in the port, then regenerate).
- **Status:** fixed on 2026-12-03, after this audit was published.
  - `LegacyCheat.Apply()`, its amounts and `PanelProfile.OnMaxProgressButtonTap` are compiled only with
    `UNITY_EDITOR || DEVELOPMENT_BUILD || PORT_MAX_STATS`. `PORT_MAX_STATS` is a scripting define that
    the kit doesn't set.
  - In other builds, `PanelProfile.Awake` destroys the button, which was the last of its column, so no
    gap is left.
  - Every build script in the port and the kit uses `BuildOptions.None`, so builds for devices are not
    development builds.
  - Checked in the compiled `Assembly-CSharp.dll`: the development build has the button's handler and
    the test-account code; the normal build has neither.

### F-04 — The model: user-side decompilation, adaptation and porting (Medium)

- **What happens:**
  - Each user exports their own copy with AssetRipper. In "Hybrid" mode it decompiles the game's
    `Assembly-CSharp` to C# on the user's machine.
  - The kit then rewrites that code and data for Unity 6, other platforms and local multiplayer.
  - The maintainer did the same to make the port and the recipes.
  - Nothing of this is distributed, and the docs forbid sharing the results.
- **Why Medium:** the project's legality rests on exceptions for owners of a copy (adaptation for one's
  own use, interoperability) whose scope differs between jurisdictions and doesn't obviously cover
  porting to new platforms:
  - **Decision 351:**
    - Art. 24 allows the owner of a lawfully circulating copy a copy or adaptation when indispensable
      for using the program, or for archival purposes.
    - Art. 27 says that a user's adaptation "para su exclusiva utilización" is not a transformation.
    - Art. 25 requires authorization for reproduction even for personal use, except the backup copy.
  - **17 U.S.C. § 117(a):**
    - It allows the owner of a copy to make an adaptation "created as an essential step in the
      utilization of the computer program in conjunction with a machine".
    - Under § 117(b), adaptations may be transferred only with the copyright owner's authorization.
  - **Neither text** speaks of decompilation as such.
  - **Contracts:** the app's license restricts reverse engineering and modification except as far as
    the law prohibits those restrictions.
  - Since the user's adaptation is "for their own use", **not sharing builds** is essential to the
    model. The docs now say so in several places.
- **Not addressed by code:** it is the project's premise. Clean-room separation (one person writes a
  specification from the game, another implements it without seeing the game) is not practical for a
  port that edits the game's own code. It would matter for wholly new components (F-09). For lawyers:
  section 10.

### F-05 — Recipes distribute modifications of the game's code (Medium, mitigated)

- **What the recipes are:** each recipe is a list of edits to one game file. The text a recipe writes is
  the maintainer's (verified: F-01); what it copies is taken from the user's copy when the kit runs.
  The kit therefore distributes *differences* that only make sense applied to the game, and the result
  is an adaptation of the game made on the user's machine.
- **Why Medium:** distributing patches without the base work is a common, generally tolerated practice
  in modding and preservation. But whether distributing adaptation instructions can contribute to
  preparing a derivative work depends on jurisdiction, and on whether users are entitled to make the
  adaptation (F-04).
- **Mitigations in place:**
  - recipes carry no game text, and the strengthened checks keep it so (F-11);
  - cross-file copies are limited to code files;
  - recipes aren't accepted from contributors;
  - the docs limit use to the user's own copy and forbid sharing results.

### F-06 — Factual data derived from the game (Low)

- **What it is:**
  - `data/guids.json` lists 3,449 asset paths of the export, with GUIDs assigned by AssetRipper or the
    maintainer, not Glu's.
  - `data/canonical_names.json` holds 1,293 content fingerprints (hashes only).
  - `data/file_moves.json` and `data/particle_prefabs.txt` (13 entries) are file names.
  - `LegacyAudio.cs` lines 9–72: the names of the game's 2D audio clips.
  - The README names the bundle id `com.glu.indesttm`.
- **Why Low:** file and asset names are facts the tools need to find and check the user's files. Short
  names and facts are generally not protected expression. But the full list of asset paths does reveal
  the structure of the game's project.
- **Optional:** store `guids.json` keyed by a SHA-256 of each path instead of the path itself.
  `normalize_guids.py` already reads every path of the user's export, so it could hash them. This
  removes the list without losing function. It is not done here: it changes tools and data and needs a
  full pipeline re-test.

### F-07 — Code that implements the game's interfaces (Low)

- **Where:**
  - `CInAppPurchaseFree` overrides the methods of the game's `ICInAppPurchase`. The longest shared run
    is 26 tokens of method signatures, matching the game's own `CInAppPurchaseEditor.cs`.
  - The LAN code uses the game's Photon types.
  - Recipes reference the game's class and method names.
- **Why Low:** method names and signatures are what's needed to work with the game's code
  (interoperability). They are functional and minimal. No bodies were copied: runs are 30 tokens or
  fewer, and there were no renamed-structure matches beyond lists of literals.

### F-08 — `Integrity` stubs report a "trusted" device (Low)

- **Where:** `recipes/Assets/Scripts/Assembly-CSharp/Integrity.cs.json` (8 ops). In the result,
  `IsJailbroken()` returns `false` and `IsEncrypted()` returns `true`.
- **Why it's there:** the original functions are native iOS externs that don't exist outside iOS.
- **Who uses them:** only analytics and advertising SDK calls (`CFlurry`, `PlayHavenInterface`,
  `GameAnalytics`, `GamePlayHaven`, `Kontagent`, `MobileAppTracking`). They gate no content and no
  access, and those SDKs are inert in the port.
- **Why Low:** replacing the externs is technically necessary. The chosen values make the app report a
  "trusted, encrypted" device. That's harmless, but a reader could take it as spoofing an
  anti-tampering check.
- **Optional:** return neutral values documented as "not available on this platform" (for example
  `IsEncrypted()` → `false`). Since no consumer gates anything on them, this changes no behaviour.
  Make it in the port, then regenerate.

### F-09 — Local multiplayer reimplements the server side of Photon (Low)

- **Where:** `files/Assets/Scripts/Assembly-CSharp/Compat/Lan/*` (written for the port).
- **What it does:** the game's own Photon client (Exit Games' library, part of the user's copy) talks
  to a local room server that understands its wire format.
- **What it doesn't do:** Photon Cloud isn't contacted, and no authentication or access control is
  bypassed: the original servers are gone, and the replacement is a separate server.
- **Why Low:** reimplementing a protocol for interoperability with independently written code is
  generally treated as functional. Ley 1915 art. 13(a) and 17 U.S.C. § 1201(f) name interoperability
  of independently created programs, but only in the context of circumvention, which doesn't happen
  here.
- **Limitation:** the audit could not compare the LAN code with Photon's own code, which is a binary
  DLL in the export.
- **Provenance:** the maintainer wrote it from the wire format.

### F-10 — Use of the "Indestructible" name and other marks (Low, mitigated)

- **Where the name appears:**
  - the repository name;
  - the README title;
  - the iOS template display name `Indestructible 3` (`ios/xcode-linux-template/Info.plist` line 14),
    on the user's own device;
  - the docs.
- **Why Low:** the use is nominative (it says which game the kit works with). There are no logos or
  artwork, and disclaimers are explicit.
- **Not verified:**
  - whether "Indestructible" is a registered mark, and who owns it now (no register consulted);
  - Andean Decision 486, art. 157 (could not be read from an official source).
- **Mitigations added:**
  - non-affiliation and trademark notices (`LEGAL.md`, `NOTICE.md`, `README.md`);
  - a policy against logos, screenshots and promotional art.
- **Optional:** a more descriptive repository name ("port kit for Indestructible") changes little.

### F-11 — The content checker was too weak (Medium, fixed)

- **Before:** `tools/check_recipes.py` compared only whole written lines of 30 or more characters,
  only from recipes, only with export files of the same type under `Assets/`. It missed:
  - fragments inside a line;
  - reformatted or re-cased text;
  - renamed copies;
  - passages cut into short pieces or across recipes;
  - `files/`, `data/` and docs;
  - `ProjectSettings/` and other types.
- **After:** see [section 4](#4-changes-implemented). Thresholds were set on the real data, and
  detection was demonstrated on synthetic and on (local, discarded) real samples.

### F-12 — No automated barrier against committing game files (Medium, fixed)

- **Before:** `.gitignore` held only `__pycache__`/`*.pyc`. Nothing stopped an export, an IPA, a
  build, an image or a key from being committed, and nothing checked the history.
- **After:** an extended `.gitignore`, plus `tools/check_repo.py`, which runs in the pre-commit hook
  and in CI. It also catches renamed, compressed, Base64-encoded and LFS-stored material.

### F-13 — GitHub Actions was disabled, so the new checks didn't run on GitHub (Medium, fixed)

- **The problem:** Actions was turned off on purpose during the security audit (no workflows then).
  The new workflow `.github/workflows/policy.yml` does nothing until Actions is enabled. Branch
  protection on `main` doesn't yet require its checks.
- **Recommendation:**
  1. Enable Actions, allowing only actions pinned by SHA (or "GitHub-owned and selected"), with
     read-only default token permissions.
  2. Add the workflow's jobs `Kit files and history`, `Secrets (gitleaks)`, `Dependency licenses` and,
     for pull requests, `Contribution sign-off (DCO)` as required status checks on `main`.
- **Status:** fixed on 2026-12-03, after this audit was published.
  - Actions is enabled. Only GitHub-owned actions are allowed, and every action must be pinned to a
    full commit SHA.
  - The default token is read-only, and workflows can't approve pull requests.
  - Workflows from outside contributors' pull requests need the maintainer's approval before they run.
  - A manual run of the workflow on `b31d8c4` passed `Kit files and history`, `Secrets (gitleaks)`
    and `Dependency licenses`. `Contribution sign-off (DCO)` and `Release assets` were skipped, since
    they run only on pull requests and releases.
  - Branch protection on `main` requires the four checks, with the branch up to date, on top of
    code-owner review.
  - Administrators can still push directly (`enforce_admins` is off), which bypasses the checks.

### F-14 — Legal documents, takedown procedure and provenance (Medium, fixed)

- **Before:** a two-paragraph "Legal" section in the README. There was:
  - no NOTICE or third-party notices;
  - no procedure for rights holders;
  - no policy on screenshots and logos;
  - no contribution provenance;
  - no DCO.
- **After:**
  - `LEGAL.md`, `NOTICE.md`, `THIRD_PARTY_NOTICES.md`;
  - `.github/ISSUE_TEMPLATE/rights-holder-request.md` and `.github/pull_request_template.md`;
  - DCO sign-off in `CONTRIBUTING.md`, enforced in CI;
  - pointers in `README.md` and `SECURITY.md`.
- **Private contact:** added on 2026-12-03, after this audit was published: a dedicated address,
  indestructible-kit@proton.me, in `LEGAL.md` and the issue template. Before that, the only options
  were a public issue or GitHub's DMCA process. The address is not a personal one.

### F-15 — No circumvention, decryption or download of copies (Informational)

- The kit never reads the app's executable, which is the part Apple's FairPlay encrypts. It reads only
  the unencrypted data folder.
  - `tools/port.py` stages the app *without* its executable.
  - A simulated App Store IPA (executable with `cryptid 1`) produced a byte-identical project.
- No tool or recipe contains code to decrypt anything, and no tool downloads anything. The only
  network use is `tools/port.py` talking to the local AssetRipper process on `127.0.0.1`; the only
  URLs are Unity defaults and Apple DTDs.
- The docs don't say how to obtain or decrypt the game, and now say explicitly that the kit doesn't.

## 4. Changes implemented

| File | Change |
|---|---|
| `tools/check_repo.py` (new) | Policy checker, no game needed. Allowlist of places and types; forbidden extensions (also in disguise, e.g. `x.png.json`), names and folders (game copy, export, Unity project, build); magic bytes (zip/IPA/APK, 7z, rar, gzip, xz, PNG, JPEG, Ogg, MZ/ELF/Mach-O, UnityFS, SQLite, PEM…); NUL bytes, non-UTF-8, control characters; long Base64/hex runs and `data:` URIs (low-variety runs like Unity's `ffff…` collision matrix excepted); Git LFS pointers and filters, `.gitmodules`, gitlinks and symlinks; size limits; recipe schema (exact keys, safe paths, SHA-256s, copies only from code files, file name matches target); `files/` ↔ `data/own_files.txt`; `requirements.txt` only reviewed packages. Modes: tree, `--staged`, `--history`, `--archive`, `--dependency-licenses`. |
| `tools/check_recipes.py` (rewritten, same command line) | Compares recipes' written text **and** every other kit text file with every text file of the export (any type, `Assets/`, `ProjectSettings/`, `Packages/`). Checks: exact lines (recipes and prose); token runs ignoring whitespace and case (30 tokens for code and data, 8 for prose), C# `using` lines left out; identifier- and number-masked structure runs of 80 tokens (renamed copies), lists of literals left out; runs in prose that are only a file path left out (docs name the game's files); per-game-file spread of 6-token pieces (60 tokens) across all recipes. Unity-generated files listed for review, not failing. `--json` report. Docstring states that no automated check guarantees absence of infringement. |
| `tests/test_check_recipes.py`, `tests/test_check_repo.py` (new) | 23 tests on invented data (no game material): exact, reformatted, renamed, cut-up and prose copies; own files; idioms, literal lists, file paths in docs and Unity files not flagged; game, binary, disguised, encoded, LFS, submodule, symlink, key, unknown-place files; bad recipes; own-files list; unreviewed dependencies; release archives. |
| `.githooks/pre-commit` (new) | Runs `check_repo.py --staged`. Enabled per clone with `git config core.hooksPath .githooks`. |
| `.github/workflows/policy.yml` (new) | On push, PR, tags, releases: tree and history policy, tests, compile; gitleaks 8.30.1 (SHA-256-checked); dependency licenses; DCO on PRs; on releases, assets must be exactly `indestructible-port-kit-<tag>.zip` + `SHA256SUMS`, checksums valid, archive passes `check_repo.py`, and its content equal to `git archive` of the tag, otherwise the release is turned back into a draft. Read-only default token, `contents: write` only for that step, `actions/checkout` pinned to a commit, `persist-credentials: false`, no `pull_request_target`, no secrets. Inert until Actions is enabled (F-13). |
| `.gitignore` | Game copies, unpacked apps, exports, Unity projects, builds, archives, release files, media, signing material and secrets. Verified: ignores no tracked file. |
| `LEGAL.md`, `NOTICE.md`, `THIRD_PARTY_NOTICES.md` (new) | See F-14. |
| `.github/ISSUE_TEMPLATE/rights-holder-request.md`, `.github/pull_request_template.md` (new) | Rights holder requests; contribution provenance checklist. |
| `CONTRIBUTING.md` | IP rules (no game material, provenance and license of third-party code, no decryption or protection bypass, no images), DCO sign-off, checks and hook. |
| `README.md` | Unofficial status and lawful-copy requirement up front; release wording (no release exists yet; CI verifies them); maintainer section with the new checks; Legal section rewritten as pointers. |
| `SECURITY.md` | Rights and licensing questions routed to `LEGAL.md`. |

Not changed:
- the game-behaviour items (F-02, F-03, F-08), which need the port and a regeneration;
- `data/` hashing (F-06);
- repository settings (F-13);
- the history: nothing in it needs remediation, and it was not rewritten;
- releases, tags and force pushes: none were made.

## 5. Tests and validations run

All on 2026-12-03, on the working tree described above.

| Check | Result |
|---|---|
| `python3 -I -m unittest discover -s tests` | 23 tests, OK |
| `python3 -I tools/check_repo.py` (tree) | 459 tracked files before the changes, OK; 471 files of the changed work tree (checked as a folder), OK. On the way it caught a stray `git archive` zip of the kit that the auditor had left untracked in the work tree during the release simulation; it was deleted |
| `python3 -I tools/check_repo.py --history` | 5 commits, OK |
| `python3 -I tools/check_recipes.py recipes <local prepared export>` | 0 findings over recipes and 118 kit files (this report included); 18 Unity-generated matches listed for review |
| Same, on a throwaway copy of the kit with real game text injected (exact, renamed, cut into 7-token pieces, localization sentence) | All four detected (exit 1); copy deleted |
| Release check simulation (`git archive` → zip + `SHA256SUMS` → checksum, `--archive`, extract and `diff -r` against the tag's archive) | Identical for a genuine archive; one modified file detected |
| `semgrep --config p/github-actions` on the workflow | No findings |
| Workflow YAML parse | 5 jobs |
| `git ls-files -ci --exclude-standard` (new `.gitignore`) | 0 tracked files ignored |
| gitleaks 8.30.1, changed work tree and every commit | No leaks |
| `semgrep --config p/python` on `tools/check_repo.py`, `tools/check_recipes.py`, `tests/` | No findings |

Not run:
- the workflow on GitHub (Actions is disabled);
- a full kit pipeline after this change. The pipeline tools weren't modified, only the checks.

## 6. Residual risks

- **The model itself (F-04, F-05):** user-side decompilation and adaptation, and distribution of
  adaptation instructions. These can be mitigated by docs and checks, but not removed.
- **Contractual restrictions** bind users whatever copyright exceptions say. Their enforceability
  against a user, and against the project, varies.
- **The checker's limits:**
  - copies paraphrased beyond identifier renaming, or reordered statements;
  - passages under 30 code tokens or 8 prose tokens that don't add up to the spread limit;
  - material in DLLs (not decompiled in the export);
  - and Unity-generated files, which are only listed.
  - No automated mechanism guarantees the absence of infringement; human review remains necessary.
- **CI covers only what is pushed to GitHub.** Commits made without the hook are caught only after
  they're pushed. Once pushed, a public repository's history can be copied before it is cleaned.
- **A takedown can come regardless of merit.** GitHub processes plain copyright notices within about
  one business day. Circumvention claims get a technical and legal review that "err[s] on the side of
  the developer".
- **The economy items (F-02, F-03)** are closed by default and limited to development builds. The free
  store's code is still in the kit, behind a build flag (F-02).

## 7. Pending recommendations

1. **Decide F-02 and F-03.** Done on 2026-12-03: C for F-02 (closed unless built with
   `PORT_FREE_SHOP`), editor and development builds only for F-03 (or `PORT_MAX_STATS`).
2. **Enable Actions** with SHA pinning and read-only defaults, and make the policy jobs required
   checks on `main` (F-13). Done on 2026-12-03.
3. **Add a private contact** for rights holders to `LEGAL.md` (F-14). Done on 2026-12-03.
4. **Enable the pre-commit hook** in every maintainer clone (`git config core.hooksPath .githooks`).
5. **Before each release,** run `check_recipes.py` on a fresh local export, then `check_repo.py`, then
   tag, archive and publish as the README says. Consider creating releases as drafts first, so CI
   checks them before anyone can download them.
6. **Optional:**
   - hash asset paths in `data/guids.json` (F-06);
   - neutral `Integrity` values (F-08);
   - remove the unused purchasing and analytics Unity packages (security audit F-11).
7. **Re-check** `THIRD_PARTY_NOTICES.md` licenses when versions change. Re-check § 201.40 after the
   tenth triennial rulemaking (expected 2027).

## 8. Reverse engineering and interoperability (section 6 of the brief)

| Component | Risk area | Assessment |
|---|---|---|
| Executable / FairPlay | DRM, decryption | Not touched (F-15). |
| AssetRipper export | Decompilation of the game's code on the user's machine | Inherent to the model (F-04); the kit runs AssetRipper, an independent GPL-3.0 tool, and distributes nothing from the export. |
| `Integrity` stubs | Anti-tamper | Analytics-only flags; necessary stubs; optional neutral values (F-08). |
| Glu/Photon online services | Authentication | Not bypassed: servers are gone; replaced by local LAN code that contacts no service (F-09). |
| Photon wire format | Protocol reimplementation | Written for the port; functional; Photon code not distributed (F-09). |
| Unity 6 and new platforms | Adaptation, derivative works | User-side, own use only, no sharing (F-04). |
| Recipes | Derivative-work instructions | Own text only, verified (F-05). |

**Provenance of the kit's code:**
- **Written independently:** `tools/`, `ios/`, `unity/`, `tests/`, and
  `files/Assets/Editor/*.cs` (build scripts, physics bench).
- **Written for the port with knowledge of the game's code:** `files/.../Compat/*.cs` and the recipes'
  written text, written to work with the game's code.
  - They implement or call its interfaces (F-07), but carry no game text (F-01).
  - This is not clean-room.
- **Generated by Unity:** `files/ProjectSettings`, `files/Packages`, `.meta` files.
- **Facts:** `data/`.
- **Third-party material:** none (`THIRD_PARTY_NOTICES.md`).

## 9. Microtransactions and unlocks (section 7 of the brief)

| Item | Necessary? | Effect | Recommendation |
|---|---|---|---|
| Replace StoreKit (`CInAppPurchaseFree` as the `ICInAppPurchase`) | Yes: the native plugin doesn't exist | Lets the game run | Keep a replacement |
| Purchases succeed for free | No | Paid products free | Maintainer: A "store closed" or C "off by default" (F-02) |
| "Free" price labels, hiding "% off" (`IAPShopItemSimple`), offline store dialog (`Dialogs`) | Only with the free shop | UI coherence | Follow the F-02 decision |
| `MAX STATS` button and `LegacyCheat.Apply` in builds | No | Max money and level | Editor and development builds only (F-03) |
| F8/F9 keys of `LegacyCheat` | No | Editor only (`#if UNITY_EDITOR`) | Fine as is |
| XML serialization of `MoneySoft`, `MoneyHard`, `BoughtIAPs` and others (`*_Xml` properties in several recipes) | Yes: Unity 6 serializer compatibility | Saves and config load | Keep |

## 10. For a lawyer

1. **Colombia and the Andean Community.** Do Decision 351 arts. 24 and 27 (adaptation by the owner of
   a lawful copy, for own exclusive use) cover:
   - exporting and decompiling the game with AssetRipper;
   - porting it to other platforms and adding local multiplayer;
   - doing so with tools and recipes made by a third party?
   - And does distributing the recipes (the maintainer's own text plus pointers) need authorization?
2. **Technological measures under Ley 1915 de 2018.** Is any part of the process a circumvention of an
   "effective technological measure" (art. 12, Parágrafo 1)? Candidates:
   - the `Integrity` stubs;
   - the StoreKit replacement;
   - reading Unity data that isn't encrypted.
   - If so, does art. 13(a) (good-faith reverse engineering for interoperability of an independently
     created program) apply, given Parágrafos 2 and 3?
3. **United States** (GitHub and users there):
   - **§ 117(a)(1)** for porting to a different machine.
   - **§ 1201(a)(1)/(a)(2) and (f)** for the same candidates.
   - **§ 201.40(b)(19)(i)(A)**, which only covers individual "personal, local gameplay" when an
     authentication server was shut down, by "copying and modification ... to restore access". It says
     nothing about porting and doesn't cover trafficking in tools.
   - **Case law on intermediate copying for interoperability**, not consulted in this audit: for
     example *Sega v. Accolade* (9th Cir. 1992) and *Sony v. Connectix* (9th Cir. 2000).
4. **Contracts:**
   - The licence each user accepted for the game (Apple standard EULA, with Glu as licensor; Glu's own
     terms not found).
   - Whether the EA User Agreement applies to this 2013 game at all.
   - Exposure of the project for "inducing" breach of those terms.
5. **F-02 and F-03 (free purchases, max-stats):** any additional exposure, and whether removing them
   materially changes the analysis.
6. **Trademarks:** "Indestructible" in the repository name and in the app's display name on users'
   devices, nominative use, and Decision 486 art. 157 (not verified here).
7. **The data in `data/`:** whether the list of the game's asset paths raises any issue (F-06).
8. **The maintainer's jurisdiction and exposure** for keeping a public repository that targets a
   specific commercial game.

## 11. Sources

Consulted 2026-12-03. Quotes in this report are short; the documents are the authority.

| Source | URL | Read |
|---|---|---|
| Decision 351 of 1993 (Andean Community), copyright | https://cancilleria.gov.co/normograma/compilacion/docs/decision_comisioncandina_dec351.htm (official copy, Colombian Foreign Ministry normogram) | Arts. 3 (definition of software), 21–22 (ch. VII), 23–28 (ch. VIII, "De los programas de ordenador y bases de datos"). The Andean Community's own PDF returned 404. |
| Decision 486 of 2000 (Andean Community), industrial property | — | **Not read.** Andean Community PDF 404; Cancillería URL served a menu page; DIAN copy 404. Art. 157 not verified. |
| Ley 1915 de 2018 (Colombia) | https://cancilleria.gov.co/normograma/compilacion/docs/ley_1915_2018.htm | Arts. 12 (technological measures, liability), 13 (exceptions a–i, Parágrafos 1–4), 14, 16 (new limitations), 17 (review every three years), 23 (orphan works). Arts. 28 onwards not read. The Senate site timed out and Función Pública had a TLS error. |
| 17 U.S.C. § 117 | https://www.law.cornell.edu/uscode/text/17/117 | (a), (b) |
| 17 U.S.C. § 1201 | https://www.law.cornell.edu/uscode/text/17/1201 | (a)(1)(A), (a)(2), (a)(3), (f) |
| 37 C.F.R. § 201.40 | https://www.law.cornell.edu/cfr/text/37/201.40 | (b)(19) video games, (b)(15)(ii), (b)(20)(i), (b)(22); last amended 89 FR 85446 (Oct. 28, 2024). eCFR redirected and was not followed. |
| U.S. Copyright Office, section 1201 rulemaking | https://www.copyright.gov/1201/ , https://www.copyright.gov/1201/2027/ | Tenth triennial proceeding under way. NPRM Oct. 28, 2026 (all but one renewal recommended); comments due Dec. 7, 2026, Feb. 22, 2027 and Mar. 22, 2027; renewed exemptions run Oct. 2027 to Oct. 2030. |
| GitHub DMCA Takedown Policy | https://docs.github.com/en/site-policy/content-removal-policies/dmca-takedown-policy | Process, forks, circumvention claims review, repeat infringers |
| GitHub, guides to takedown and counter notices | https://docs.github.com/en/site-policy/content-removal-policies/guide-to-submitting-a-dmca-takedown-notice , https://docs.github.com/en/site-policy/content-removal-policies/guide-to-submitting-a-dmca-counter-notice | Required content; anti-circumvention claims |
| GitHub Acceptable Use Policies | https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies | Section 3 (IP), licensing-key clause |
| Apple Licensed Application EULA | https://www.apple.com/legal/internet-services/itunes/dev/stdeula/ | Scope of license (a), termination (c); licensor is the Application Provider |
| Apple Media Services Terms | https://www.apple.com/legal/internet-services/itunes/us/terms.html | Section F, usage rules ("tamper with or circumvent any security technology") |
| EA User Agreement (last updated May 14, 2026) | https://tos.ea.com/legalapp/WEBTERMS/US/en/PC/ | Sections 2, 6, 7(A), 7(C), 8; applicability to this game uncertain |
| Unity Editor Software Terms (Nov. 16, 2026) | https://unity.com/legal/terms-of-service/software | Sections 2, 2.1, 2.7, 2.11 |
| Unity Companion License v1.4 | https://unity.com/legal/licenses/unity-companion-license | Sections 1, 3.1, 8 |
| Licenses of AssetRipper (GPL-3.0), xtool (MIT), Pillow (MIT-CMU, PyPI 13.0.0), actions/checkout (MIT), gitleaks (MIT) | GitHub license API and PyPI JSON | Declared license |
| Developer Certificate of Origin 1.1 | https://developercertificate.org/ | Referenced, not quoted |

**Not consulted:**
- Glu's original terms for Indestructible;
- trademark registers;
- case law, including the cases named in section 10;
- the Colombian DNDA's concepts under Ley 1915 art. 13(g);
- Ley 23 de 1982 itself.

## 12. Final checklist

| Control | State |
|---|---|
| No game files, binaries, media or archives in the tree | ✔ verified (`check_repo.py`) |
| None in any commit; no LFS, submodules, links | ✔ verified (`--history`, blob scan) |
| No releases, tags, forks or Actions artifacts with game material | ✔ none exist |
| Recipes and own files carry no game text | ✔ verified locally (`check_recipes.py`), 0 findings |
| Checker detects exact, reformatted, renamed, cut-up and prose copies | ✔ tests + real-sample injection |
| `.gitignore` covers copies, exports, projects, builds, archives, media, keys | ✔ |
| Pre-commit hook available | ✔ (enable per clone) |
| CI workflow: policy, history, tests, secrets, licenses, DCO, release verification | ✔ running since 2026-12-03 |
| Required status checks on `main` | ✔ since 2026-12-03 (F-13) |
| Tools download nothing; no decryption; executable never read | ✔ |
| LEGAL, NOTICE, THIRD_PARTY_NOTICES, CONTRIBUTING, SECURITY, README updated | ✔ |
| Non-affiliation, license scope, lawful copy, no sharing of outputs, trademarks, screenshots policy | ✔ |
| Rights holder procedure | ✔ private e-mail, public issue and DMCA |
| Contribution provenance (PR template, DCO) | ✔ |
| Free shop and MAX STATS decided | ✔ since 2026-12-03: closed by default; MAX STATS in development builds only |
| Lawyer review of section 10 | ✘ pending |
