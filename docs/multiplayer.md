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

From the launcher, open **Online** to pick your aircraft/loadout, browse LAN and optional
Internet registry servers, or connect directly by address/port and press **Join Server**.
Opening **Online** (or pressing **Refresh Servers**) scans the local network and any configured
Internet server registry; selecting a server fills the address row and double-clicking joins.
In-session *Host & Play* has been removed; use a dedicated `--server` process for online play.
The same executable supports command-line dispatch, so exported builds can run a dedicated server.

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
| `--auth <mode>` | Server access mode: `open`, `password`, `oidc`, or `oidc-whitelist` |
| `--oidc-issuer <url>` | Allowed OIDC issuer URL (server; repeatable/comma-separated, defaults to Google) |
| `--oidc-client-id <id>` | Expected OIDC client ID / `aud` (server, required in OIDC modes) |
| `--oidc-jwks-file <path>` | Offline static JWKS JSON file (server; hermetic testing override) |
| `--oidc-owner <id>` | One-time owner bootstrap: verified email or canonical `iss\|sub` (server) |
| `--access-file <path>` | Atomic JSON file for OIDC roles, allowlist, bans, and audit log (server) |
| `--oidc-token <jwt>` / `--oidc-token-file <path>` | Headless client ID token override for automated OIDC tests (in-memory only) |
| `--callsign <name>` | Client callsign (sent in OIDC token payload or legacy `TypeCallsign`) |
| `--whitelist <path>` | Load/persist server JSON whitelist and enable whitelist enforcement |
| `--banlist <path>` | Load/persist server JSON banlist |
| `--require-whitelist` | Require whitelist membership even without a `--whitelist` file or when `"enabled": false` |
| `--admin-console` | Enable non-blocking stdin operator command console on `--server` |
| `--registry-url <url>` | Optional HTTP/1.1 server registry base URL (server heartbeat or launcher/scan query) |
| `--public-host <host>` | Optional public hostname/IP advertised to the server registry |
| `--registry-token <secret>` | Optional shared bearer token / ownership secret for the server registry |
| `--registry-interval-s <n>` | Server registry heartbeat interval in seconds (default `30`, clamped `5..300`) |
| `--discovery-port <n>` | LAN discovery port (default 7778, `0` disables) |
| `--operation <id-or-path>` | Activate Theatre Operations mode (e.g. `normandy-breakout-1944`), or select the starting operation within `--operation-playlist`; omitting both keeps legacy free-flight |
| `--operation-playlist <path>` | Load a Theatre Operations playlist JSON (e.g. `default-playlist.json` for all 12 operations, `fast-paced-playlist.json`, `medium-paced-playlist.json`, `long-term-playlist.json`, `fast-combat-playlist.json`, `bomber-ops-playlist.json`, `coop-bomber-defense-playlist.json`, `all-coop-playlist.json`, custom file, or comma-separated IDs) with automatic & Admin rotation |
| `--operations-dir <dir>` | Optional directory of operator drop-in operation JSON files (e.g. `/data/operations`) |
| `--play-mode <pvp\|coop>` | Optional play mode override (`pvp` Competitive or `coop` Players vs AI; omit to use each operation's default) |
| `--coop-side <coalition>` | Optional player coalition ID when Co-op mode is active (e.g. `allies` or `axis`; rejected with `--play-mode pvp`) |
| `--campaign-mode <mode>` | Theatre campaign persistence mode: `rotating` (default) or `dynamic` (persists across `+1 day` cycles & restarts; fail-closed on invalid values) |
| `--campaign-db <path>` | Persistent dynamic campaign snapshot/WAL path (default `user://campaign.db` / `/data/campaign.db` in Docker) |
| `--logbook-db <path>` | Persistent OIDC Pilot & Squadron Logbook snapshot/WAL path (defaults to `<campaign-db>.logbook`, e.g. `/data/campaign.db.logbook`) |
| `--coalition-balance <n>` | Maximum coalition imbalance cap (`0` disables; default `3`) |
| `--side-switch-cooldown-s <n>` | Side-switch cooldown in seconds per OIDC `iss\|sub` or peer (default `900`) |
| `--log-dir <dir>` | Bounded rolling JSONL log directory (`security.jsonl` + `events.jsonl`, mode `0600`) |
| `--log-max-mb <1..256>` / `--log-max-files <1..100>` / `--log-max-days <1..365>` | Rolling log size, file-count, and age retention limits (defaults `10 MB`, `10` files/stream, `30` days) |
| `--trusted-ip <ip-or-cidr>` | Exempt an IPv4/IPv6 address or CIDR from ingress rate limits & auto-bans (repeatable/comma-separated) |
| `--rate-limit-loopback` | Enforce ingress rate limits on `127.0.0.1`/`::1` (hermetic testing) |
| `--online-sortie <spec>` | Headless client sortie hook: `coalition\|airfield\|spawn\|aircraft\|loadout\|fuel[\|convergence]` |
| `--online-finish-sortie [s]` | Headless client hook triggering `FinishSortie` after `s` seconds in flight |
| `--scan-servers` | Print LAN (and configured `--registry-url`) servers and exit |
| `--net-test <seconds>` | Headless client exits after N seconds and prints a summary |
| `--headless-client` | No terrain/visuals; used by the load test |
| `--screenshot <path>` / `--screenshot-delay <s>` | Capture and exit (client) |

Smoke tests:

```bash
./tools/net_smoke_test.sh        # 2 clients, runs in CI
./tools/net_auth_test.sh         # correct + wrong password, runs in CI
./tools/net_oidc_test.sh         # synthetic RSA JWKS, encrypted OIDC auth, refresh retry, admin RPCs & restart persistence
./tools/net_online_ops_test.sh       # Theatre Operations: Ready Room, rejects, runway slots, RTB refund vs air-gate abort & legacy parity
./tools/net_traffic_test.sh          # TrafficWorld Channel 3 sync (<= 6/10 KB/s) and client proxy reception
./tools/net_online_ai_test.sh        # Living AI pop-scaling (12 -> 4 CAP), zero-spy-leak EC tasks & radar-driven GCI blind zones
./tools/net_online_campaign_test.sh  # Dynamic front supply logistics, C-47 cargo/paratroops, +1 day advance & SIGTERM restart persistence
./tools/net_online_playlist_test.sh      # 12-op playlist, OIDC pilot logbook persistence across restart, FF anti-padding & Admin rotation
./tools/net_online_variety_coop_test.sh  # Mission variety & Co-op/PvP: fail-closed CLI, Co-op bomber swarms, live SetPlayMode, Fast Air & B-17G Air Gates
./tools/net_online_blitz_test.sh         # Blitz Wave Defense (5-6 min): Solomons auto-start, live Solomons<->Europe hot-switch, auto-deploy & mixed attack/bomber waves
./tools/net_security_test.sh             # Server DDoS guard & rolling logs: fail-closed CLI, auth brute-force auto-ban, silent drop, unban-auto, JSONL schema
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

The LAN browser marks protected servers with `[PW]`. Run a dedicated server with `--password`
for simple shared-secret protection, or `--auth oidc` / `--auth oidc-whitelist` for standard
OpenID Connect authentication ([ADR-0062](adr/0062-oidc-online-authentication.md)). Regular
ENet gameplay traffic itself is not encrypted, so use a VPN if session gameplay telemetry is
sensitive.

## OIDC authentication & in-game Server Admin ([ADR-0062](adr/0062-oidc-online-authentication.md))

Public and private online servers can authenticate players with standard **OpenID Connect
(OIDC)** ID tokens (Google default, provider-agnostic via JWKS) using .NET 10 built-ins only
and zero central Iron Skies backend ([Spec 0125](specs/0125-oidc-core-server-and-deploy.md),
[Spec 0126](specs/0126-oidc-client-login-and-admin-ui.md)):

- **Client sign-in flow:** In the Launcher's **Online** dialog, players sign in with their
  default system browser via RFC 7636 PKCE (`S256`) and an ephemeral RFC 8252 loopback
  callback (`http://127.0.0.1:<port>/callback/`), or use RFC 8628 device-code / manual
  redirect-code fallback on headless systems. Refresh tokens stay strictly local in
  `user://auth/oidc.json` (mode `0600`, never in `settings.cfg`, never transmitted to any game
  server) and are wiped immediately on **Sign out**.
- **Encrypted token envelope & Channel 0 wire protocol (`OidcNetProtocol.cs`):** Leaving
  `NetProtocol.cs` byte-identical, standalone reliable Channel 0 packet types carry the
  handshake and moderation RPCs:
  - `TypeAuthOidcChallenge` (**42**, server → client): auth mode (`oidc` | `oidc-whitelist`),
    allowed provider hints `(issuer, clientId, displayName)`, 16-byte server challenge nonce,
    and 65-byte uncompressed server ephemeral ECDH P-256 public key.
  - `TypeAuthOidcToken` (**43**, client → server): 65-byte client ephemeral ECDH P-256 public
    key, 12-byte nonce, 16-byte tag, and AES-256-GCM ciphertext (key derived via HKDF-SHA256
    bound to the 16-byte challenge nonce) over the UTF-8 ID token JWT, requested callsign, and
    challenge nonce binding. Plaintext tokens are rejected.
  - `TypeAdminCommand` (**44**, client → server): `RequestState`, `Kick`, `BanIdentity`,
    `BanIp`, `Unban`, `SetWhitelistMode`, `AllowlistAdd`, `AllowlistRemove`, `SetRole`,
    `NextOperation` (**9**), `SwitchOperation` (**10**), and `SetPlayMode` (**11**).
  - `TypeAdminState` (**45**, server → client): caller's `OidcRole` (`Player=0`, `Admin=1`,
    `Owner=2`), whitelist flag, status message, connected roster `(peerId, callsign,
    canonicalId, role)` (including both Ready Room and in-flight peers) for `Admin`/`Owner`
    only, allowlist, bans, and an optional trailing `Admins` list (`0xA7 0x01` extension,
    populated strictly for `Owner` only). Raw player emails from live peer sessions are
    **never** broadcast on the wire.
  - `AuthFailed` reason constants: `AuthFailOidcRequired` (**9**), `AuthFailOidcInvalid`
    (**10**), and `AuthFailOidcExpired` (**11**).
- **Server verification & callsign binding:** Servers verify `RS256`/`ES256` signatures
  against cached JWKS (`/.well-known/openid-configuration`), `iss`, `aud`/`azp`, `exp`/`iat`/
  `nbf` (`±60 s`), and `sub`, forming canonical identity `"{iss}|{sub}"`. The player's chosen
  callsign (`1..32` printable characters, persisted in `[network] player_callsign`, defaulting to
  sanitized OIDC `given_name`/`name`) is carried inside the encrypted token payload and bound
  to `"{iss}|{sub}"` for the session (unauthenticated `TypeCallsign` is ignored in OIDC modes).
- **Silent refresh + 1 automatic retry:** On `AuthFailOidcExpired` (**11**), interactive
  clients refresh their short-lived ID token off-thread and automatically reconnect once with
  a fresh ENet peer and server challenge before prompting the user in the Online dialog.
- **Managed public server list & Direct Connect ([Spec 0142](specs/0142-online-managed-servers-and-admin-access.md)):**
  Opening the Launcher **Online** dialog asynchronously fetches the published managed server
  list (`https://www.iron-skies.net/servers.json`, overridable via
  `IRON_SKIES_MANAGED_SERVERS_URL` or disabled with `off`), populating both the **Direct
  Connect** quick selector (select a managed server or enter any custom `host` / `host:port`)
  and `[OFFICIAL]` entries in the Servers list above while keeping Single Player, Gallery, and
  offline/LAN workflows strictly zero-HTTP.
- **In-game & Ready Room Server Admin panel ([Spec 0126](specs/0126-oidc-client-login-and-admin-ui.md), [Spec 0142](specs/0142-online-managed-servers-and-admin-access.md)):**
  Authenticated `Owner` and `Admin` players see a **Server Admin** button directly on the
  Theatre Operations **Ready Room** screen (returning straight to the Ready Room on Back/`Esc`)
  as well as in the in-flight multiplayer menu (`Esc`). Moderators can kick, ban/unban by
  `iss|sub` or IP/CIDR (across both Ready Room and in-flight peers), toggle `oidc-whitelist`,
  manage the allowlist, and rotate operations; the `Owner` can also promote/demote online
  players or add/remove offline admins by verified email or `iss|sub`, alongside declarative
  `--oidc-admin` (`IRON_SKIES_ADMINS`) and optional IdP JWT claim mapping
  (`--oidc-admin-claim` / `--oidc-admin-role`). See [dedicated-server.md](dedicated-server.md)
  for Docker `/data` and Google/custom OIDC setup.

## Online Theatre Operations, Mission Variety, Co-op / PvP & OIDC Logbook ([ADR-0063](adr/0063-online-server-gameplay-content.md))

Starting a dedicated server with `--operation <id-or-path>` or `--operation-playlist <path>`
(or `IRON_SKIES_OPERATION` / `IRON_SKIES_OPERATION_PLAYLIST` in Docker) switches from the M0
free-flight sandbox into data-driven **Theatre Operations**
([Spec 0127](specs/0127-online-theatre-operations-and-ready-room.md)–[Spec 0130](specs/0130-online-playlist-and-oidc-logbook.md),
[Spec 0143](specs/0143-online-mission-variety-and-coop-mode.md)):

- **Twelve Curated Operations Across Fast / Medium / Long-Term Pacing Tiers & Eight Playlists (`1940–1945`, [Spec 0147](specs/0147-online-action-radio-and-mission-tiers.md)):** All 12 operations run on the
  standard Europe + North Africa world packs, classified into three clear pacing tiers
  (`fast`, `medium`, `long_term`) across four mission profiles (`theatre_ops`, `fast_air_combat`,
  `long_range_bomber`, `bomber_swarm_defense`), with optional forward tactical Air Gates added to
  Medium and Long-Term theatres alongside runway/apron starts:
  - **Fast-Paced (25–45 min · Instant Action):** `caen-scramble-1944` (`25 min`, Normandy beachhead-to-Caen airborne dogfight), `channel-fighter-sweep-1944` (`35 min`), `kursk-air-supremacy-1943` (`35 min`), `blitz-london-swarm-defense-1940` (`45 min`, Co-op bomber swarm scramble)
  - **Medium-Paced (60–90 min · Tactical Sorties):** `battle-of-britain-1940` (`75 min`), `el-alamein-1942` (`75 min`), `ardennes-winter-1944` (`75 min`), `ruhr-bomber-swarm-defense-1945` (`75 min`, Co-op heavy bomber swarm defense)
  - **Long-Term (3 hr / Multi-Day Dynamic · Campaign & Strategic):** `normandy-breakout-1944` (`180 min`), `kursk-belgorod-1943` (`180 min`), `defense-of-the-reich-1945` (`180 min`), `big-week-strategic-raids-1944` (`180 min`, long-range strategic heavy bombers)

  Playlists: `default-playlist.json` (all 12 operations), `fast-paced-playlist.json`,
  `medium-paced-playlist.json`, `long-term-playlist.json`, `fast-combat-playlist.json`,
  `bomber-ops-playlist.json`, `coop-bomber-defense-playlist.json`, and `all-coop-playlist.json`.
  Passing both `--operation-playlist <playlist>` and `--operation <id>` starts on `<id>` within the
  playlist. Invalid playlist or operation IDs fail closed before binding UDP.
- **Occasional Player-Relative VHF Action Radio Guidance (`Tab`, [Spec 0147](specs/0147-online-action-radio-and-mission-tiers.md)):**
  `OnlineActionRadioDirector` pairs with `OnlineGciDirector` to keep pilots oriented toward live
  combat without arcade 3D markers or enemy GPS pins. Airborne pilots receive an opening vector
  shortly after takeoff or Air-Gate entry, occasional pace-tuned updates (`38 s` Fast / `58 s`
  Medium / `80 s` Long-Term — automatically silenced while actively dogfighting within `4.5 km`),
  and on-demand vectors anytime by pressing **`Tab`** (`FlightAction.RadioRequestVector`,
  `SortieRequestAction.RequestVector = 4`, rate-limited `8 s` per peer). Bearings and ranges are
  computed relative to **each player's own aircraft**, prioritizing hostile bomber raids & bandits
  for fighters, strike targets & close-in threat warnings for bombers/attackers, and resupply /
  paratroop drop zones for transports, with a dedicated top-center `HudRadioFeedPanel` below the
  compass and a subtle synthesized VHF squelch/pip cue. EWR radar SEAD blind zones remain intact.
- **Competitive (PvP) vs Co-op (Players vs AI) play modes ([Spec 0143](specs/0143-online-mission-variety-and-coop-mode.md)):**
  Any operation can run in **Competitive (PvP)** mode (players vs players across both coalitions)
  or **Co-op** mode (all human players united on one coalition against AI on the opposing side,
  disabling human spawns on the AI-only side with `SortieRejectReason.CoalitionAiOnly = 17` and
  scaling opposing AI fighters & multi-wave bomber swarms **up** with human population). Configure
  per operation (`defaultPlayMode` / `defaultCoopCoalition`), via CLI/Docker (`--play-mode`,
  `--coop-side`), or switch live without dropping sessions in **Server Admin -> Operation Rotation**
  (`OidcAdminOp.SetPlayMode = 11`). `TypeMissionBriefing` (**46**) carries an optional
  backward-compatible `[0xB4, 0x01]` trailer for mode, mission profile, Co-op side, and preferred
  airborne spawn default (omitted for default legacy Theatre Ops packets).
- **Ready Room holding state & additive wire protocol (`OnlineNetProtocol*.cs`):** Leaving
  `NetProtocol.cs` (`1..29`) byte-identical, standalone Channel 0 reliable packet IDs carry
  Theatre Operations state: `TypeMissionBriefing` (**46**), `TypeFrontlineState` (**47**),
  `TypeObjectiveUpdate` (**48**), `TypeSortieRequest` (**49**), `TypeSortieResult` (**50**),
  `TypeGciVector` (**51**, coalition-filtered radar GCI), `TypeRosterUpdate` (**52**),
  `TypeLogisticsState` (**53**, supply corridors, readiness, pad status), `TypeLogbookSnapshot`
  (**54**), and `TypeLogbookAction` (**55**, snapshot filter refresh & squadron tag update).
  Joining clients enter the Ready Room without spawning mid-air and are exempted from the
  in-flight silence timeout while briefing.
- **Briefing Map, airfield-tiered planesets & sortie configuration:** Inside the **Ready Room**
  (`docs/media/ui/ready-room.png`), pilots pick a coalition (enforcing `--coalition-balance` and
  `--side-switch-cooldown-s`), inspect the interactive AO Briefing Map (sectors, supply lines,
  `[F]/[T]/[S]` airfields, targets), live Weather & Forecast (`Now / +2h / +4h`), Objectives,
  Roster, and **Logbook** tabs, and configure an airfield (`Forward` / `Tactical` / `Strategic`),
  spawnpoint (`Parking Apron`, `Runway`, or rear high-altitude `Air Gate` for heavy bombers),
  stock-filtered aircraft & loadout, internal fuel (`30–100%`), and gun convergence (`150–600 m`).
  Server-side `SpawnSlotManager` deconflicts pads and runway thresholds on `RunwayGradeProfile`,
  and ground starts engage `GroundThrottleLatch` at idle.
- **Ready Room Pilot Logbook & Leaderboard (`docs/media/ui/ready-room-logbook.png`, [Spec 0130](specs/0130-online-playlist-and-oidc-logbook.md)):**
  - **OIDC persistent career vs session-only isolation:** On `--auth oidc` / `oidc-whitelist`
    servers, `OnlinePilotLogbook` persists career and per-operation statistics keyed strictly by
    immutable `"{iss}|{sub}"` in a zero-NuGet pure-.NET-10 atomic snapshot (`ISLB`) + IEEE
    CRC-32 WAL (`LWAL`) store (`--logbook-db` or `<campaign-db>.logbook`). On `open`/`password`
    servers without OIDC, stats remain session-scoped in memory only and are cleared on disconnect.
  - **Squadron `[TAG]` & privacy:** Authenticated OIDC pilots can set a `1..6` uppercase
    alphanumeric `[TAG]` (e.g. `[RAF303]`) via `TypeLogbookAction` (**55**) shown across the
    logbook header and theatre leaderboard. Raw player emails and OIDC `sub` identifiers are
    **never** broadcast on the wire, shown in UI, or written to the persisted logbook file.
  - **Friendly-fire anti-padding (`ADR-0038`):** Team kills and friendly strategic hits never
    increment `AirKills`, `GroundKills`, or `StrategicHits`; they increment `FriendlyFireKills`
    and deduct `-250` score (allowing negative totals) so leaderboard padding is impossible.
- **Static objectives, RTB `Finish Sortie` debrief & in-game Admin operation rotation:**
  Destroying strategic facilities, airfields, bridges, and AAA drains coalition tickets and
  throttles supply readiness in `OnlineMissionDirector` + `OnlineLogisticsModel` (`0 B/tick`),
  with frontline/supply/GCI overlays on the in-flight Kneeboard (`M`, zero arcade HUD icons).
  Choosing **Finish Sortie** in the multiplayer menu (`Esc`) — or crashing/bailing out — calls
  `RemoveFlightPlayerKeepSession` to clear flight state without dropping ENet, opens the sortie
  debrief overlay, and immediately restores scarce aircraft stock when stopped intact on a
  friendly airfield (`outcome=Rtb`, `rtb_refund=True`); mid-air aborts do not refund stock.
  Mission completion runs a 60 s debrief timer before rotating via `--operation-playlist` (or
  resetting / advancing `+1 day` in `--campaign-mode dynamic`). Authenticated `Owner` and `Admin`
  players can also rotate immediately from **Server Admin -> Operation Rotation**
  (`OidcAdminOp.NextOperation = 9` or `SwitchOperation = 10`), cleanly returning airborne pilots
  to the Ready Room and re-broadcasting the new theatre briefing, date, weather, and logbook
  without dropping ENet or OIDC sessions.
- **Validation:** `python3 tools/check_online_operations.py` validates all `19` operations (`12` Europe/NA + `7` Blitz Wave Defense across `solomons-1942` and `europe-1944`) and `11` playlists (`default-playlist.json`, pace/mode playlists, plus `blitz-action-playlist.json`, `blitz-solomons-playlist.json`, and `blitz-europe-playlist.json`) against shipped airfields (`1,048`), aircraft/loadouts, facilities, AAA sites, logistics corridors, Blitz `<= 40 s` spawn-to-target/light-AAA rules, and VFR weather presets; `./tools/net_online_blitz_test.sh 7890`, `./tools/net_online_ops_test.sh 7861`, `./tools/net_online_ai_test.sh 7863`, `./tools/net_online_campaign_test.sh 7864`, `./tools/net_online_playlist_test.sh 7865`, and `./tools/net_online_variety_coop_test.sh 7875` verify all Theatre Operations, Blitz Wave Defense, Solomon Islands cross-theatre switching, and Co-op/PvP features end-to-end.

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
| `security` / `autobans` / `unban-auto <ip\|all>` | Inspect ingress rate-limit metrics, list active temporary auto-bans, or clear auto-bans |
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
- No central Iron Skies account server or matchmaking; public dedicated servers can enable
  standard OIDC sign-in ([ADR-0062](adr/0062-oidc-online-authentication.md)) with direct JWKS
  verification and in-game Owner/Admin moderation, while `open`/`password` servers stay
  account-free with optional JSON banlist/whitelist access control and `--admin-console`
  operator commands. Inputs are checked for finite values, monotonic sequence numbers and a
  180/s rate limit; divergent server states respawn instead of poisoning snapshots.
- Interest management uses three distance-and-priority relevance tiers (`NetRelevanceScheduler`)
  up to 15.5 km; there is no global/continental relay beyond 15.5 km yet.
- Server discovery supports both LAN broadcast (UDP 7778) and an optional self-hosted HTTP/1.1 Internet server registry (`tools/server_registry.py` + `--registry-url`).
- Lag compensation is validated by the load test (clients run ≈1.2-1.4 ticks behind);
  hit-registration quality against a manoeuvring target is not covered by an automated
  test yet.
- Keyboard and multi-device HOTAS input in both scenes; bindings are configured in Settings.
- C cycles chase/cockpit/top; right mouse looks or orbits, the wheel zooms and Home resets.
- Server and clients must have the same theatre installed and selected; terrain is not streamed over the wire.
- The launcher is the exported main scene; `--server`, `--connect` and the single-player
  flags dispatch before the menu is built.
