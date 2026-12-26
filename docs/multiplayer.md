# Multiplayer

## Status: vertical slice (M0)

Two or more clients can fly together on a dedicated authoritative server:

- ENet transport over UDP.
- Client sends input frames at 30 Hz; server simulates at 240 Hz and broadcasts
  snapshots at 30 Hz.
- Server owns damage, health and respawns (5 s). Hit zones drive engine, control and
  fuel damage; structural health still degrades every system. Engine seizure, fires and
  the damaged-wing roll bias are derived deterministically from that state. Component
  state is synced in snapshots. See [damage.md](damage.md).
- Client predicts its own aircraft and blends snapshots; remote aircraft are
  interpolated between snapshots.
- Verified with a headless two-client smoke test in CI.

## Commands

From the launcher, **Host & Play** starts a local server subprocess and joins it; **Join**
connects to the address/port in the form. The launcher scans the local network (and an
optional configured Internet server registry) on start and on **Refresh Servers**, and
selecting a result fills the address row. Closing the game kills the host server; if the
process cannot be killed, the server exits after 8 s with no players. The same executable
supports command-line dispatch, so exported builds can run a dedicated server.

Dedicated server (no window, no terrain rendering):

```bash
godot --headless --path game scenes/Multiplayer.tscn -- --server --port 7777
```

Client:

```bash
godot --path game scenes/Multiplayer.tscn -- --connect 127.0.0.1 --port 7777
```

Options:

| Flag | Meaning |
| --- | --- |
| `--server` | Run the authoritative server |
| `--connect <ip>` | Connect to a server |
| `--join <ip>` | Open the launcher and press Join; finds out by itself whether the server is flat or `--globe` |
| `--port <n>` | UDP port (default 7777) |
| `--name <text>` | Server name shown in the LAN browser |
| `--password <text>` | Require a password (server) / send it when joining (client) |
| `--callsign <name>` | Optional client callsign identity (sent during handshake when set) |
| `--whitelist <path>` | Load/persist server JSON whitelist and enable whitelist enforcement |
| `--banlist <path>` | Load/persist server JSON banlist |
| `--require-whitelist` | Require whitelist membership even without a `--whitelist` file or when `"enabled": false` |
| `--admin-console` | Enable non-blocking stdin operator command console on `--server` |
| `--registry-url <url>` | Optional HTTP/1.1 server registry base URL (server heartbeat or launcher/scan query) |
| `--public-host <host>` | Optional public hostname/IP advertised to the server registry |
| `--registry-token <secret>` | Optional shared bearer token / ownership secret for the server registry |
| `--registry-interval-s <n>` | Server registry heartbeat interval in seconds (default `30`, clamped `5..300`) |
| `--discovery-port <n>` | LAN discovery port (default 7778, `0` disables) |
| `--scan-servers` | Print LAN (and configured `--registry-url`) servers and exit |
| `--net-test <seconds>` | Headless client exits after N seconds and prints a summary |
| `--headless-client` | No terrain/visuals; used by the load test |
| `--screenshot <path>` / `--screenshot-delay <s>` | Capture and exit (client) |

Smoke tests:

```bash
./tools/net_smoke_test.sh        # 2 clients, runs in CI
./tools/net_auth_test.sh         # correct + wrong password, runs in CI
./tools/net_join_test.sh         # launcher Join: flat and globe server, no answer
./tools/net_admin_test.sh        # ban/whitelist reject + live kick/say/persistence
./tools/net_registry_test.sh     # HTTP/1.1 registry register, --scan-servers, DELETE & TTL
./tools/net_wreck_test.sh        # kill + respawn: the wreck falls, the player flies again
./tools/net_destruction_test.sh  # live bomb sync + late-join + server caps + 64-client stress soak
./tools/net_load_test.sh 16      # 16 lightweight clients, manual
```

The two-client test checks spawns, mutual visibility and snapshots. The load test uses
`--headless-client` (no terrain/visuals) and prints server timing and bandwidth.

Measured on the development machine:

| Clients | Server outbound | Per client | Tick time |
| --- | --- | --- | --- |
| 16 (mixed) | 120-137 KB/s | ~8 KB/s | 0.9 ms |
| 64 (mixed) | ~1.6 MB/s | ~25 KB/s | ~6.0 ms |

```
[server] players=62 tick=752 outKBps=1617.5 avgTick=5.94ms full=62 delta=1972 lag=1.4t
clients welcome=64/64 joined=64
```

The load test alternates Spitfires and Bf 109s. Aircraft type, component damage and the fire byte add ~0.4 MB/s at 64 players in the flat-15 km baseline; tiered relevance management (`NetRelevanceScheduler`) brings 64-player steady-state outbound well under the 17 KB/s/client target.

In-process deterministic snapshot load benchmarks (`NetRelevanceSchedulerTests`):

| Scenario | Baseline (flat 15 km @ 30 Hz) | Tiered (`NetRelevanceScheduler`) | Tick time |
| --- | --- | --- | --- |
| 16 players (flat, 0–14 km turning) | 9.85 KB/s/client | 6.94 KB/s/client | 0.090 ms |
| 64 players (flat, 0–14 km turning) | 28.14 KB/s/client | 11.09 KB/s/client | 0.936 ms |
| 64 players (`--globe` ECEF, 0–14 km turning) | 28.25 KB/s/client | 11.20 KB/s/client | 1.058 ms |
| 64 players (dense 2.4 km turning furball) | — | 15.59 KB/s/client | 1.753 ms |
| 64 players (0–14 km + periodic combat promos) | — | 11.09 KB/s/client | 0.963 ms |
| 64 players (combined flight + carpet-bomb raid + 8 late-joiners, `DestructionInterestSchedulerTests`) | — | 13.19 KB/s/client avg (17.53 KB/s peak; 1.52 KB/s destruction) | 1.354 ms (0.138 ms destruction) |

Ack-based delta snapshots cut the 64-client worst case from 2.45 MB/s to ~1.5 MB/s
(1.6×) while carrying aircraft type and component damage; 96-97% of snapshots are
deltas. The dictionary-based player lookup used by hit
resolution also cut the 64-client tick from 10.7 ms to 5.5 ms. The run used a single
16-core machine for the server **and** all 64 headless clients, which inflates the tick
time through CPU contention; a dedicated server should be lower. All 64 aircraft were
within 15 km, so this is the worst case at this player count.

## LAN discovery & Internet server registry

The server answers LAN discovery queries on **UDP 7778**. The launcher broadcasts
`IRONSKIES?2` to 7778 (and probes loopback for a local server); each server replies
unicast with its name, game port and population. Replies are versioned and limited to
64 UTF-8 bytes for the name, so foreign or future packets are ignored.

In Docker, the container's discovery port is not published. Use `--network host` to make
a container discoverable on LAN, connect by IP and port, or register the server with an
Internet server registry.

For Internet play, Iron Skies ships a dependency-free HTTP/1.1 JSON registry host
(`tools/server_registry.py`) backed by the engine-free protocol/validation model
(`ServerRegistryModel` / `ServerRegistryCatalog`):

```bash
# Self-host a registry (optional shared bearer token via --token or IRON_SKIES_REGISTRY_TOKEN)
python3 tools/server_registry.py --host 0.0.0.0 --port 8787 --ttl 90

# Dedicated server advertising to the registry
godot --headless --path game scenes/Multiplayer.tscn -- \
  --server --port 7777 --name "Normandy Realism" \
  --registry-url http://registry.example.com:8787 --public-host 203.0.113.10
```

- **Endpoints:** `POST /api/v1/servers/heartbeat` (register/refresh, default 30 s interval),
  `DELETE /api/v1/servers/heartbeat` (graceful unregister on shutdown/SIGTERM),
  `GET /api/v1/servers` (active list, pruning entries past TTL 90 s), `GET /health`.
- **Zero-config offline default:** `GameSettings.RegistryUrl` defaults to empty (`""`), so
  offline launches never make outbound HTTP requests on boot. Players can enter a registry
  URL in the launcher's Servers bar (or pass `--registry-url <url>`), filter between
  **All / LAN / Internet**, and see `[LAN]`/`[INET]`, `[PW]`, and `[WL]` markers.
- **Security & bounds:** max 512 registered servers, strict host/port/length validation
  (`name <= 48`, `theatre <= 32`, `weatherPreset <= 32`), optional shared bearer token, and
  per-server ownership secret to prevent spoofed overwrites/removals. Heartbeats run on a
  background task with bounded timeouts and exponential backoff so the 30 Hz ENet sim tick
  never blocks or allocates.

## Password protection

A server started with `--password <text>` challenges each new peer with a fresh 16-byte
salt (reliable `AuthRequest`). The client replies with
`SHA-256(salt || SHA-256(password))`; the server stores only the inner hash and disconnects
on a mismatch after sending an `AuthFailed` reason. The password never crosses the wire in
clear text and a captured response cannot be replayed against another connection.

The LAN browser marks protected servers with `[PW]`. Host & Play starts an open server; use
a dedicated server with `--password` when protection is needed. ENet traffic itself is not
encrypted, so use a VPN if the content of the session is sensitive.

## Operator administration, banlist and whitelist

Dedicated servers (`--server`) support optional access control (`NetAccessControl`) and a
non-blocking stdin command console (`--admin-console`, `ServerAdminCommands`):

- **Zero-config default:** without `--whitelist`, `--banlist`, or `--require-whitelist`, the
  server accepts all peers with zero disk I/O and no extra wire packets unless `--callsign`
  is explicitly passed by a client.
- **Identity matching:** callsigns are trimmed and matched case-insensitively (up to 64 UTF-8
  bytes); IP entries support IPv4, IPv6, IPv4-mapped IPv6, and CIDR prefixes (e.g.
  `192.168.1.0/24`). Bans override whitelist entries and support optional Unix-epoch expiry.
- **Handshake enforcement:** banned IPs are rejected on connection; callsign bans and
  whitelist checks are enforced during handshake before aircraft spawn (`AuthFailed` reason
  `6` = banned, `7` = not whitelisted, `8` = kicked). Malformed config files fail closed.
- **Atomic JSON persistence:** `whitelist` and `ban`/`unban` commands write via a temporary
  file + atomic rename when `--whitelist` or `--banlist` paths are configured.
- **Additive wire types:** `TypeCallsign` (**26**, client → server, reliable Channel 0 when
  `--callsign` is set) and `TypeServerNotice` (**27**, server → client, reliable Channel 0)
  leave legacy wire types `1..25` byte-identical.

Console commands (`--server --admin-console`):

| Command | Effect |
| --- | --- |
| `status` | Print player count, tick, whitelist/ban counts, and connected peer table |
| `kick <peerId\|name> [reason]` | Send notice + `AuthFailed`, purge peer from live roster, disconnect |
| `ban <peerId\|name\|ip> [reason]` | Add callsign or IP/CIDR ban, persist `--banlist`, kick matching peer(s) |
| `unban <name\|ip>` | Remove ban entry and persist `--banlist` |
| `banlist` | List active bans, reasons, and optional expiry timestamps |
| `whitelist on\|off` | Toggle whitelist enforcement and persist `--whitelist` |
| `whitelist add\|remove <name\|ip>` | Add or remove whitelist entry and persist `--whitelist` |
| `whitelist list` | Print whitelist state and entries |
| `say <message>` | Broadcast a `TypeServerNotice` message to all connected players |
| `help` | List operator commands |

## Protocol

Little-endian, float32 payloads, type-tagged:

- `JoinRequest` (client → server, reliable): requested aircraft type (0 = Spitfire,
  1 = Bf 109). The server waits for this before spawning; password servers may receive
  it before or after the auth response.
- `Input` (client → server, unreliable): sequence, acked snapshot tick + 12 control
  values (including fire and extinguisher).
- `InputStores` (client → server, unreliable, **new** — spec 0011 S5): the `Input` layout
  plus two flag bytes (`Release`, `Jettison`). A new type (12) keeps the 57-byte `Input`
  packet byte-identical; the server's `TryDecodeInputStores` also accepts a legacy `Input`
  (release/jettison = false), so old clients and new servers interoperate. The release is
  server-owned (the server steps the deterministic `StoreSystem`), so no new snapshot field
  is needed — clients render the server's result. A client sends type 12 only while its
  aircraft still carries stores (`Stores.RemainingStores > 0`) and the legacy type-1 frame
  otherwise, so the default path is byte-identical to the pre-S5 build.
- `InputTrim` (client → server, unreliable, spec 0019): type 14 carries the same fields
  as `InputStores` plus `TrimAileron` and `TrimRudder` float32 values. It is 67 bytes.
  The server's decoder accepts types 14, 12 and 1; legacy packets set the two added trim
  axes to zero. Replay encoders use v3/v4 while v1/v2 remain decodable.
- **Loadout is server-owned (spec 0011 S5b goal 1).** The loadout is a per-aircraft data
  file (`assets/aircraft/<id>/loadouts.json`) plus the shared `assets/stores/stores.json`
  catalogue, so both sides already have the data and no new wire field is needed. The host
  picks the loadout with `--loadout <name>` (or the launcher's Settings picker, stored in
  `settings.cfg`); the server resolves it per player in `AddPlayer`/`Respawn` and steps the
  authoritative `StoreSystem`. The client reads the same `--loadout` for its predicted
  aircraft so prediction matches; a loadout the chosen aircraft does not have is ignored
  (no stores), which is the default and is byte-identical to the pre-S5 behaviour. The
  release itself is never predicted — the client renders the server's falling stores and
  detonations.
- `AuthRequest` / `AuthResponse` / `AuthFailed` (reliable): password challenge and result.
- `Welcome` (server → client, reliable): player id + spawn state.
- `Weather` (server → client, reliable, **new** — spec 0012 step 7): the session's
  weather preset (full parameters as 7 doubles, so the client rebuilds bit-identical
  values) plus the per-session turbulence seed. Sent once immediately after the
  `Welcome`; the existing welcome/snapshot message layouts are byte-identical (the new
  type is 11, following the type-9/10 precedent). The client's predicted aircraft uses
  the same preset and the same per-aircraft gust seed
  (`WeatherSeed.DeriveAircraftSeed(sessionSeed, playerId)`), so client prediction does
  not drift from the server's authoritative gust stream.
- `Snapshot` (server → client, unreliable): tick + up to 255 player states
  (id, aircraft type, health, engine/control/fuel damage, fire, pose, velocity, rates,
  RPM, flap, gear). Full keyframe.
- `SnapshotDelta` (server → client, unreliable): tick, the baseline tick it applies to,
  anchor, and per-player field masks against that baseline. The aircraft type is sent
  only for players absent from the baseline; existing players inherit it. Component
  damage and fire bytes are sent every snapshot (they are small and can change on any
  hit).

Snapshots use a compact wire format:

- header 19 B (tick, self id, anchor as three floats);
- **20 B per aircraft**: id, health, three int16 position offsets (0.5 m, relative to the
  recipient's position), smallest-three quaternion (1 B index + 3×int16), RPM, flap, gear;
- +9 B for the recipient's own aircraft (velocity and angular rate).

A full 64-player snapshot is ~1.3 KB; at 30 Hz that is ~40 KB/s per client.

**Delta snapshots:** the client acks the newest snapshot it received in every input
frame. The server keeps ~3 seconds (90 ticks) of per-client history and encodes the next
snapshot against the acked one: unchanged fields (health, RPM, flap, gear, own
velocity/rates) are omitted via an 8-bit mask, while position and orientation are resent
only when they moved beyond the wire quantisation. The client stores the same history and
reconstructs the full snapshot. The server sends a full keyframe at least once per second
and whenever the acked baseline has expired, so clients always recover.

**Interest management (`NetRelevanceScheduler`):** each client always receives itself at
30 Hz, plus other aircraft partitioned into distance tiers with hysteresis, staggered
round-robin cadence, per-tier caps, and combat priority promotion (zero heap allocations,
identical in flat ENU and `--globe` WGS84 ECEF metres):

| Tier | Enter / Exit hysteresis | Cadence | Cap | Notes |
| --- | --- | --- | --- | --- |
| Tier 0 (Dogfight) | ≤ 3.0 km / > 3.5 km | 30 Hz (every 1 tick) | 12 peers | Nearest + promoted peers first; excess overflows to Tier 1 |
| Tier 1 (Mid-range) | ≤ 8.0 km / > 8.5 km | 10 Hz (every 3 ticks) | 20 peers | Staggered `(recipientId + candidateId) % 3` |
| Tier 2 (Distant) | ≤ 15.0 km / > 15.5 km | 3 Hz (every 10 ticks) | 63 peers | Staggered `(recipientId + candidateId) % 10` |
| Outside | > 15.5 km | 0 Hz | — | Evicted on client 5 s after last seen |

Newly entering peers promote to Tier 0 for 15 ticks (0.5 s) so remote interpolation starts
immediately; weapon fire, gunner fire, damage/fire changes, store releases/detonations,
and respawns promote the peer to Tier 0 for 30 ticks (1.0 s). Because per-peer snapshot
histories store the exact subset sent on each tick, acked delta baselines stay exact across
skipped ticks with no baseline resets and wire messages `1..25` remain byte-identical.

Remote aircraft are smoothly interpolated per peer via `RemotePoseInterpolator` using
server tick deltas (with C0 pose continuity across early arrivals and tier transitions)
and clamped `alpha` in `[0, 1]` so distant 3–10 Hz aircraft glide without rubber-banding
or sideways extrapolation during hard turns.

### Destructible buildings sync (spec 0022, [ADR-0016](adr/0016-destructible-buildings-sync.md))

World-structure destruction is server-authoritative (bombs and rockets only; guns do not
damage buildings) and decoupled from the 30 Hz flight snapshot stream. Legacy message
types `1..17` remain byte-identical; `DestructionNetProtocol` (version `1`) allocates
types `18..24`, with every packet capped at **≤ 1,100 bytes** (MTU-safe):

- `TypeStructCompat` (**24**, bidirectional, Channel 0 reliable): sent immediately after
  `Welcome`/`Weather`. Carries the 1-byte wire protocol version (hard check — mismatch
  rejects with `AuthFailed` reason `5`) and a 64-bit **source-pin fingerprint** computed
  from installed regions' `manifest.json` source pins (`era`, `year`, OSM PBF / GHSL
  SHA-256s) and sorted landmark keys (not binary cell digests, so cross-host and local builds
  match). A fingerprint mismatch logs a warning and continues; unknown IDs are ignored.
- `TypeStructCellDelta` (**18**, server → client, Channel 2 unreliable): incremental
  2 km cell revision delta (`fromRev → toRev`) with optional 32-byte `16 × 16` razed
  sub-sector bitmap and sorted OSM delta-varint building IDs + 1-byte `BuildingDamageFlags`
  (procedural-fill IDs in a separate sorted section).
- `TypeStructCellFull` (**19**, server → client, Channel 2 unreliable): chunked full 2 km
  cell snapshot sent on area entry, late join, or delta-ring wraparound.
- `TypeStructBlockSummary` (**20**, server → client, Channel 2 unreliable): 8 km L2 block
  damage intensity grid (`16 × 16` default or `8 × 8`) plus destroyed church tower IDs.
- `TypeStructLandmarks` (**21**, server → client, Channel 2 unreliable): chunked damaged
  named landmarks within 42 km.
- `TypeStructAck` (**22**, client → server, Channel 2 unreliable): applied cell, block,
  and landmark revisions (validated against the peer's interest radius and rate-limited
  to 20/s per peer).
- `TypeStructDetonation` (**23**, server → client, Channel 2 unreliable): 35-byte
  frame-tagged cosmetic detonation event within 15 km (VFX/SFX only; never mutates state).

**Interest rings & pacing (`DestructionInterestScheduler`, 10 Hz):**
- `0–3 km` immediate (10 Hz, boosted ahead of nose and below 1,500 m AGL),
  `3–8 km` L0/L1 prefetch (5 Hz, halved above 3,000 m AGL),
  `8–24 km` L2 block summaries (2 Hz), `0–42 km` landmarks (5 Hz), `> 42 km` 0 B/s.
- Hard per-peer token bucket: **4 KB/s nominal, 8 KB/s burst**, with cross-peer packet
  caching across peers sharing the same cell/block revision pair.
- Cells outside `10 km` (`8 km + 2 km` hysteresis) and blocks outside `27 km` are evicted
  and any in-flight chunks cancelled immediately; re-entry triggers a fresh `CellFull` sync.
  When a 125 m razed sub-sector promotes on the server (`1,024` tracked building cap),
  `DestructionInterestScheduler` falls back to a clean chunked `CellFull` snapshot so
  clients drop the purged sub-sector entries and converge bit-identically.
- In `--globe` mode, `NetworkServer` wraps `StructureObstacleField` in
  `FrameProjectedObstacleField` + `GlobeEcefObstacleMapper` (and `GlobeStructureImpactAdapter`
  maps cosmetic `TypeStructDetonation` coordinates into theatre-local ENU); wire messages
  remain coordinate-frame agnostic.
- Verification: `./tools/net_destruction_test.sh 7805` verifies protocol compat rejection/warn,
  live 2-client bombing sync (`<= 500 ms`), late-joiner L2 block + full-cell convergence,
  per-client destruction (`<= 4 KB/s` sustained / `<= 8 KB/s` burst) and server total
  outbound (`<= 32 KB/s/client`), plus the 64-client concurrent raid & late-joiner soak
  (`StressSoak_64Clients_ConcurrentRaidAndLateJoiners_Within32KBpsAndTickBudget`; pass
  `--clients 64` to spawn 64 live headless Godot clients).

## Prediction and correction

The client runs the same deterministic `AircraftSimulator` locally with its inputs.
On each snapshot it compares the server pose with the prediction:

- error > 30 m: snap to the server state;
- otherwise: blend position/velocity/rate by 25% and orientation with a normalised
  lerp.

Remote aircraft are rendered between the previous and current snapshot over the
snapshot interval.

**Weather is server-owned (spec 0012 step 7).** The server picks the weather preset
(`--weather <preset>`, default `calm`) and a per-session turbulence seed and sends both
in the reliable `Weather` message after the `Welcome`. The client rebuilds the identical
preset from the wire doubles and, together with the same per-aircraft gust seed, feeds
the same `WindVelocityEnu`/`TurbulenceIntensity` to its predicted aircraft as the server
feeds its authoritative copy, so the gust stream is identical and prediction does not
drift. The wind evaluation is **deterministic** (`DeterministicMath.Pow`/`Exp`, no libm,
no FMA) and both sides sample at the same AGL (`MSL altitude − IGroundSurface.HeightAt`,
the same `AirfieldSurface` source), so for the same position they compute the same wind.
A different seed (a bug, or a client that missed the message) makes the two gust streams
diverge — the covered negative test. The default `calm` preset is zero wind/turbulence,
so a calm server is byte-identical to the pre-weather path.

## Lag-compensated hitboxes

Each input frame acks the newest snapshot the client applied. The server estimates the
client's view delay from that (network delay plus roughly one snapshot of interpolation)
and keeps a 2-second pose history per aircraft at the 240 Hz simulation rate. Projectile
collision is tested against the pose the shooter saw, not the live authoritative pose, so
a client that aims at a rendered target does not have to add the network delay to its
lead. Rewind is capped at 20 ticks (0.67 s); clients that stop acking fall back to live
poses. The server still owns the projectile simulation; this only changes which pose the
hitboxes occupy.

## Defensive gunners (spec 0011 S2)

The gunner AI is **server-owned**, like the rest of the damage model. The server steps the
deterministic `GunnerSystem` (target selection, lead, slew, bursts, ammo, crew state) for
every bomber; clients never run the AI. The gunner only changes the same `DamageTarget` health
the existing `Snapshot`/`SnapshotDelta` already carry, and the projectile path is the existing
server-owned `WeaponSystem` (the same one the lag-compensated hitboxes rewind). The existing
message layouts are byte-identical — S2 adds no field to `Input`, `Snapshot` or `SnapshotDelta`,
so old clients and new servers interoperate exactly as for S5's `InputStores`.

**S2b (2026-12-03) adds the client-facing fire event.** The server broadcasts one
`TypeGunnerFire` (type 13) per mount whose ammunition dropped that sim step: the shooter id,
mount index, and the round's muzzle position and direction as full doubles (51 bytes). A client
decodes it and draws a short-lived tracer streak (the same head+tail line as a fixed gun) at
the muzzle — it never runs the AI. This is the **only** new wire message S2b adds; it is a new
type constant only, so every existing layout stays byte-identical (the type-9/10/12 precedent),
with a `NetProtocolTests` round-trip (full-double precision) and an old-ids-unchanged test. The
per-mount hit events (`GunnerSystem.HitCount`/`HitRoundId`/`HitMount`) stay local to the server
(and the engine-free core tests); the client sees a hit only as the target's health change in
the next snapshot, the same contract as every other server-owned damage source. In single player
the gunner is stepped locally and its projectiles are drawn from the pool (no wire).

## Boundaries

- Up to 64 players per server, verified with the headless load test.
- Players choose Spitfire or Bf 109; the server gives each player its own definition,
  targets and structural health. Remote aircraft are rendered with their type.
- No accounts or matchmaking; dedicated servers support optional JSON banlist/whitelist
  access control and `--admin-console` operator commands. Inputs are checked for
  finite values, monotonic sequence numbers and a 180/s rate limit; divergent server
  states respawn instead of poisoning snapshots.
- Interest management uses three distance-and-priority relevance tiers (`NetRelevanceScheduler`)
  up to 15.5 km; there is no global/continental relay beyond 15.5 km yet.
- Server discovery supports both LAN broadcast (UDP 7778) and an optional self-hosted HTTP/1.1 Internet server registry (`tools/server_registry.py` + `--registry-url`).
- Lag compensation is validated by the load test (clients run ≈1.2-1.4 ticks behind);
  hit-registration quality against a manoeuvring target is not covered by an automated
  test yet.
- Keyboard and multi-device HOTAS input in both scenes; bindings are configured in Settings.
- C cycles chase/cockpit/top; right mouse looks or orbits, the wheel zooms and Home resets.
- Server and clients must have the same theatre installed and selected; terrain is not streamed over the wire.
- The host-and-play server exits if it has no players for 8 seconds; the host's process
  manager also attempts an immediate shutdown.
- The launcher is the exported main scene; `--server`, `--connect` and the single-player
  flags dispatch before the menu is built.
