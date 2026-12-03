# Local multiplayer

Indestructible's multiplayer ran on Glu's Photon Cloud servers, which no longer exist. The port replaces
them with local play: one device hosts a match on the local network and the others join it by IP
address. Nothing goes through the internet, and there is no public server.

- [Playing](#playing)
- [Requirements](#requirements)
- [How it works](#how-it-works)
- [Compared with the original servers](#compared-with-the-original-servers)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Testing from a computer](#testing-from-a-computer)

## Playing

1. **Host:** *MULTIPLAYER > HOST*, then pick the map and the format, 1 vs 1 or 2 vs 2. The waiting
   screen shows this device's address (for example `192.168.1.20`) and how many players are in.
   *START* becomes available when the match is full.
2. **Join:** *MULTIPLAYER > JOIN*, type the host's address and tap *CONNECT*. The last address used is
   remembered.

LAN matches go through the game's own custom-match path, so, like custom matches in the original game,
they give no XP, coins or influence points, and end on the scoreboard.

## Requirements

- All devices on the same local network, and the joining devices able to reach the host.
- The same kit version on every device: the port changed how vehicle movement is sent and corrected,
  so older builds don't play smoothly with newer ones.
- On iOS, the *Local Network* permission, asked the first time you host or join. Without it nobody can
  connect; it can be changed in *Settings > Privacy & Security > Local Network*.
- On the host, incoming TCP connections on port **5055** allowed (desktop firewalls may ask).

Not available in the web build: a browser can't open the TCP connections it needs, nor host a match.
The multiplayer screens say so there.

## How it works

The game still talks to Photon's client API, as it always did. Underneath, the port swaps the network
layer: instead of Photon's native connection to the cloud, it opens a plain TCP connection to a small
room server that runs inside the host's game.

```mermaid
sequenceDiagram
    participant H as Host's game
    participant S as Room server (in the host, TCP 5055)
    participant J as Joining device
    H->>S: connect through 127.0.0.1, create the room
    J->>S: connect to the host's IP, join the room
    S-->>J: room state and cached events
    loop During the match
        H->>S: game events (positions, shots, damage)
        S-->>J: forwarded as they were sent
        J->>S: game events
        S-->>H: forwarded as they were sent
    end
```

| Part | File | Role |
|---|---|---|
| Network layer | `Compat/Lan/LanPhotonPeer.cs` | Same calls and callbacks as Photon's peer, over TCP |
| Room server | `Compat/Lan/LanRoomServer.cs` | What Photon Cloud did for this game: one room, actor numbers, room and player properties, event routing, and the event cache late joiners receive |
| Wire format and checks | `Compat/Lan/LanWire.cs` | Framing, the default port, and checking every message before it is read |
| Session | `Compat/Lan/LanSession.cs` | Whether this device hosts or joins, starting the room server, and the address to connect to |
| Screens | `Compat/Lan/LanDialogs.cs` | Host or join, the host's waiting screen with its address, the address entry, built on the game's own dialog template |
| Automated test | `Compat/Lan/LanAutoTest.cs` | An unattended 1 vs 1 between two desktop instances |

Game data passes through the room server untouched: the sender serializes it and only the receivers
read it, on their main thread. The host connects to its own server like everyone else, through
`127.0.0.1`.

The port also smooths how other players' vehicles move on screen: rotations are packed with more
precision, brought forward to the current time like positions, and corrected only around the vertical
axis, leaving pitch, roll and suspension to local physics.

## Compared with the original servers

| | Original (Photon Cloud) | Port (LAN) |
|---|---|---|
| Where | Internet, Glu's servers | Your local network |
| Finding a match | Online matchmaking | Type the host's IP address |
| Leagues, leaderboards, online rewards | Yes | No |
| Who can join | Anyone online | Devices on your network |
| Server | Run by Glu | Inside the host's game |

## Security

While a match is hosted, anyone on the same network can connect to port 5055. There is no password,
as with most LAN games, so **host only on networks you trust**, not on public Wi-Fi.

Photon's message reader trusts its input, so every message from the network is checked first: at most
16 levels of nesting, every length within the message, and no custom types at the room server. The
room server also limits what a connection can cost:

| Limit | Value |
|---|---|
| Open connections | 16 at once, 4 per remote address |
| Greeting | At most 1 KB, within 5 seconds |
| A complete frame | At least every 30 seconds (clients ping every second) |
| Frame size from a client | 256 KB |
| Event cache per room | 2048 events or 8 MB |
| Room and player property tables | 256 keys or 64 KB |

A device that breaks a limit is disconnected, and the host logs `[LAN] dropping connection ...`.
To report a security problem, see [SECURITY.md](../SECURITY.md).

## Troubleshooting

| Problem | What to check |
|---|---|
| Nobody can connect | Same network; on iOS, *Local Network* permission; port 5055 allowed on the host |
| It works at home but not on a guest or public network | Those networks often isolate devices from each other; use another network |
| One device can reach the other but not the reverse | A second router (mesh node or range extender in router mode) lets devices behind it reach the main network but not the other way round. Host on the device behind the second router, or put that router in bridge or access-point mode |
| The Android emulator can't host | Forward the port from the emulator console: `redir add tcp:5055:5055` |
| Other vehicles jump or shake | Make sure every device runs a build from the same kit version |

## Testing from a computer

A Linux desktop build can host a match for an iPhone or join one. `Compat/Lan/LanAutoTest.cs` plays an
unattended 1 vs 1 between two desktop instances and logs both vehicles' positions on each side:

```sh
./Indestructible.x86_64 -batchmode -nographics -logFile host.log -lanTest host -lanTestSeconds 60
./Indestructible.x86_64 -batchmode -nographics -logFile join.log -lanTest join 127.0.0.1 -lanTestSeconds 50
```

Run each instance with its own `XDG_CONFIG_HOME`, so they don't share a save. `-lanTestJitter <ms>`
holds every received message back a random 0 to N milliseconds, to imitate Wi-Fi. Without graphics,
remote vehicles count as off-screen and take a different code path; to measure what players see, run
both instances with rendering, for example on an `Xvfb` display.
