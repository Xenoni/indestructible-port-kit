# Third-party notices

The kit includes **no third-party code or files**. It runs or refers to the tools below, which each user
gets from their publishers, under the publishers' own terms. Licenses checked on 2026-12-03 from each
project's repository or package metadata; check them again when you update a version.

| Software | Used for | Included in the kit? | License |
|---|---|---|---|
| [AssetRipper](https://github.com/AssetRipper/AssetRipper) 2.0.0 | Exporting your copy's data to a Unity project | No. `tools/port.py` runs it as a separate program | GPL-3.0 |
| [Unity](https://unity.com) 6000.6.10f1 | Opening and building the project | No | Unity's own terms ([Unity Editor Software Terms](https://unity.com/legal/terms-of-service/software)) |
| Unity packages listed in `files/Packages/packages-lock.json` | Engine features of the project | No: the lock file only names them; Unity downloads them from its registry | Each package's own license, mostly the [Unity Companion License](https://unity.com/legal/licenses/unity-companion-license) |
| [xtool](https://github.com/xtool-org/xtool) 2.0.0-beta.2 | Building and signing the iOS app from Linux | No | MIT |
| [Pillow](https://pypi.org/project/pillow/) 11.3 or newer | Making icons (`tools/make_icons.py`) | No: installed with `pip install -r requirements.txt` | MIT-CMU |
| Python 3.9 or newer | Running the tools | No | PSF License |
| Photon (Exit Games) | The game's own networking library, which local multiplayer talks to | No: it is part of your copy of the game | Exit Games' terms, as licensed to the game's publisher |

Used only by the repository's checks (GitHub Actions), not by users:

| Software | Used for | License |
|---|---|---|
| [actions/checkout](https://github.com/actions/checkout) v7.0.1, pinned to a commit | Checking out the repository in CI | MIT |
| [gitleaks](https://github.com/gitleaks/gitleaks) 8.30.1, checked against its published SHA-256 | Looking for secrets in every commit | MIT |

A new Python requirement is accepted only once its license is reviewed and added here and to
`KNOWN_DEPENDENCIES` in `tools/check_repo.py`; CI checks the installed packages' declared licenses.
