# Security

## Reporting a problem

Please report security problems privately, through GitHub: **Security > Report a vulnerability** on
this repository. Don't open a public issue for them.

Say which part is affected (a tool, the iOS build script, the port's own game code), what an attacker
can do, and how to reproduce it. The kit is kept by one person in their spare time, so an answer may
take a little while. Fixes go into the next release, and the report is credited unless you'd rather not.

Only the latest release is supported.

Questions about rights in the game, licensing or takedown requests aren't security problems: see
"Rights holder requests" in [LEGAL.md](LEGAL.md).

## What is in scope

- The kit's tools (`tools/`, `ios/`, `unity/`) and how they handle your copy of the game and the kit's
  own data.
- The port's own code that the kit installs (`files/`), above all local multiplayer
  (`files/Assets/Scripts/Assembly-CSharp/Compat/Lan/`).

Not in scope: the original game and its libraries, AssetRipper, xtool, Unity, and builds or projects
that you or others distribute (the kit asks you not to).

## Things to know

- **Get the kit only from this repository**, preferably from a tagged release. The kit's recipes and
  files become code that Unity runs when you open the generated project, so a modified copy of the kit
  can run anything on your computer. See [Checking a release](README.md#checking-a-release).
- **Local multiplayer has no password and no encryption**, like the LAN games of its time. Anyone on the
  same network can see a hosted match, join it, or try to disrupt it. Host only on networks you trust,
  such as your home Wi-Fi.
- Save files you get from other people are loaded as they are; only restore saves you trust.
