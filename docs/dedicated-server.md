# Dedicated server

## Build

```bash
./tools/export_builds.sh
```

Outputs:

```
build/linux/iron-skies.sh                  client wrapper (sets DOTNET_GCgen0size=0x400000)
build/linux/iron-skies.x86_64              client (launcher)
build/windows/iron-skies.cmd               client wrapper (sets DOTNET_GCgen0size=0x400000)
build/windows/iron-skies.exe               client (launcher)
build/server/iron-skies-server.sh          server wrapper (sets DOTNET_GCgen0size=0x400000)
build/server/iron-skies-server.x86_64      dedicated server
```

The server package needs the **.NET 10 runtime** installed; the Docker image below
includes it.

## Run the exported server

```bash
cd build/server
./iron-skies-server.sh --headless -- --server --port 7777 \
  --name "Normandy 1944" --password secret
```

User arguments go after `--` (`OS.GetCmdlineUserArgs`); the launcher dispatches to the
multiplayer server scene and never shows the menu. The server listens on **UDP 7777**.

The server answers LAN discovery queries on **UDP 7778**, so the launcher's server
browser lists it automatically. Pass `--discovery-port 0` to disable discovery.

Clients connect through the launcher's **Online** dialog or:

```bash
godot --path game scenes/Multiplayer.tscn -- --connect <server-ip> --port 7777
```

## Deploy on a VPS

`deploy/server/` sets up one server on an Ubuntu 24.04 or 26.04 x86-64 VPS. In the Ubuntu
installer turn **LVM off** (it leaves half of the disk unused), install the OpenSSH server
and do not select the Docker snap. From a checkout on your computer (`<user>` may be `root`):

```bash
ssh-copy-id <user>@<ip>
ssh -t <user>@<ip> 'sudo install -d -o "$USER" /opt/iron-skies'
tar -cz --exclude=.env Dockerfile .dockerignore deploy/server \
  | ssh <user>@<ip> 'tar -xz -C /opt/iron-skies'
ssh -t <user>@<ip> sudo /opt/iron-skies/deploy/server/setup.sh --harden-ssh
```

`setup.sh` installs Docker, a firewall that admits only SSH and the game port, and
automatic security updates. It downloads the latest server release (SHA-256 checked) and
the world packs (18 GB, resumed after an interruption), then builds the image and starts
the server. `--harden-ssh` turns password login off; it is refused when your user has no key.

The settings are in `/opt/iron-skies/deploy/server/.env` (mode 600), with a random join
password after the first run. In `/opt/iron-skies/deploy/server`:

```bash
sudo grep PASSWORD .env                  # the join password
sudo nano .env; sudo docker compose up -d   # change a setting
sudo docker compose logs -f
sudo ./setup.sh --version 1.4.0          # update; clients need the same version
sudo docker compose down                 # stop
```

**Joining:** open **Online** in the launcher, sign in (for OIDC servers) or enter the
password (for password servers), enter the address, and press **Join Server**. The launcher
asks the server whether it runs the flat map or `--globe`; for a globe server the player needs
the world packs. Server and players need the same game version. Release 1.3.1 and older cannot
join a globe server from the launcher; start those with:

```bash
./iron-skies.sh -- --connect <ip> --port 7777 --globe --password <password>
```

(`iron-skies.cmd` on Windows.) OIDC login tokens are encrypted in transit with ephemeral ECDH
P-256 + HKDF-SHA256 + AES-256-GCM (and password checks use salted SHA-256), while regular ENet
gameplay traffic is not encrypted.

### Size of the host

Measured 2026-12-26 for the server alone, on a Ryzen 7 5800X3D core; the container ran in
an Ubuntu 26.04 VM with 2 vCPU and 4 GB:

| Mode | Players | CPU (one core = 100%) | RAM | Outbound |
| --- | --- | --- | --- | --- |
| flat | 16 | 8% (20% while joining) | 233 MB | 190 KB/s |
| flat | 64 | 52% (82% while joining) | 276 MB | 1.5 MB/s |
| `--globe`, container with all packs | 0 | under 1% | 1.4 GB | – |
| `--globe`, container with all packs | 16 | 12% (joining costs up to a full core) | 1.5 GB | 100–145 KB/s |

A small VPS (2 shared vCPU at 2 GHz, 3.4 GB usable RAM) ran 16 `--globe` players over the
Internet for three minutes at 16-18% of one core, 1.5 GB RAM and 5-6 ms per tick.

Take 2 vCPU, 4 GB RAM and 40 GB disk for 16 players on `--globe`. The simulation runs on
one thread, so a fast core counts more than many. Each player can hold up to 46 MB of
height pages when players are far apart: about 2.2 GB for 16 players, 4.4 GB for 64 (raise
`IRON_SKIES_MEMORY` then; the default limit is 3 GB). Do not
set a CPU limit, because throttling shows as lag. Heavy combat, long sessions and 64
players on `--globe` are not measured yet.

### Container by hand

```bash
docker build -t iron-skies-server .     # needs build/server/ from an export or a release
docker run -d --init --network host \
  -v /path/to/packs:/packs:ro \
  -v /path/to/data:/data \
  iron-skies-server
```

The image runs as an unprivileged user (UID/GID `1654`) with a read-only root filesystem in
`deploy/server/compose.yaml` (`read_only: true`, `cap_drop: [ALL]`,
`no-new-privileges:true`), and does not contain the world packs. `compose.yaml` mounts a
writable data directory (`${IRON_SKIES_DATA_DIR:-./data}:/data`, created `0700` by `setup.sh`)
for persistent OIDC roles, allowlists, bans, audit logs (`/data/oidc-access.json`), dynamic
campaigns (`/data/campaign.db` + `.wal`), and OIDC pilot logbooks (`/data/pilot-logbook.db` +
`.wal`, persisted in both `rotating` and `dynamic` operation modes). It reads `IRON_SKIES_MODE`
(`globe` or `flat`), `_PORT`, `_NAME`, `_PASSWORD`, `_WEATHER`, `_TRAFFIC_DENSITY`, `_AUTH`,
`_OIDC_ISSUER`, `_OIDC_CLIENT_ID`, `_OWNER`, `_ACCESS_FILE`, `_DATA_DIR`, `_OPERATION`,
`_OPERATION_PLAYLIST`, `_OPERATIONS_DIR`, `_PLAY_MODE`, `_COOP_SIDE`, `_CAMPAIGN_MODE`,
`_CAMPAIGN_DB`, `_LOGBOOK_DB`, `_LOG_DIR`, `_LOG_MAX_MB`, `_LOG_MAX_FILES`, `_LOG_MAX_DAYS`,
and `_TRUSTED_IPS`;
other server flags go after the image name. Use the host network: Docker's published ports bypass
`ufw`. LAN discovery is off in the container.

## OIDC authentication ([ADR-0062](adr/0062-oidc-online-authentication.md))

Dedicated servers support standard OpenID Connect (OIDC) authentication so public and squadron
servers gain stable cross-device player identities (`"{iss}|{sub}"`) and in-game moderation
with zero central Iron Skies account backend.

### Auth modes and CLI flags

- `--auth <open|password|oidc|oidc-whitelist>`: selects the access policy. Omitting `--auth`
  preserves backward compatibility (`password` if `--password` is set, else `open`, with zero
  outbound HTTP requests).
- `--oidc-issuer <url>`: allowed OIDC issuer URL (repeatable or comma-separated; defaults to
  `https://accounts.google.com` in OIDC modes).
- `--oidc-client-id <id>`: expected OIDC client ID / JWT `aud` (required for `oidc` and
  `oidc-whitelist`).
- `--oidc-jwks-file <path>`: optional offline static JWKS JSON file for hermetic testing
  (disables outbound JWKS HTTP fetches).
- `--oidc-owner <email-or-iss|sub>`: one-time owner bootstrap. Accepts either a verified email
  address (matched only when JWT `email_verified == true`) or a canonical `"{iss}|{sub}"` ID.
  When that player first joins, the server promotes them to `Owner` and persists their
  `iss|sub`.
- `--oidc-admin <email-or-iss|sub>`: optional repeatable or comma-separated runtime admin list
  (`IRON_SKIES_ADMINS` in Docker). Accepts verified emails or canonical `"{iss}|{sub}"` IDs.
  Applied in memory on startup without persisting to `--access-file`, so removing an entry and
  restarting immediately revokes admin access.
- `--oidc-admin-claim <claim-path>` & `--oidc-admin-role <value>`: optional OIDC JWT
  claim-to-role mapping (`IRON_SKIES_OIDC_ADMIN_CLAIM` / `IRON_SKIES_OIDC_ADMIN_ROLE`) for IdPs
  that emit custom role or group claims (e.g. Keycloak `realm_access.roles`, Authentik/Entra
  `groups`, or Google Cloud Identity Platform / Firebase Auth custom `admin` boolean claims).
  Requires a cryptographically verified JWT and revokes automatically if a later login omits the
  claim. (Standard consumer Google OAuth `https://accounts.google.com` does not emit custom role
  claims; use `IRON_SKIES_OWNER`, `IRON_SKIES_ADMINS`, or Owner in-game management instead.)
- `--access-file <path>`: atomic mode-`0600` JSON file storing roles, pending email admins,
  allowlist, bans, and bounded audit log (defaults to `/data/oidc-access.json` in
  `deploy/server/compose.yaml`).

Example `deploy/server/.env` for a public Google OIDC server:

```env
IRON_SKIES_AUTH=oidc
IRON_SKIES_OIDC_CLIENT_ID=<your-google-desktop-client-id>.apps.googleusercontent.com
IRON_SKIES_OIDC_ISSUER=https://accounts.google.com
IRON_SKIES_OWNER=owner@example.com
IRON_SKIES_ADMINS=moderator1@example.com,moderator2@example.com
IRON_SKIES_DATA_DIR=./data
```

### Registering a free Google Cloud OAuth 2.0 *Desktop app* client

Google Desktop OAuth clients with `openid email profile` scopes are free, need no billing
account, and work with RFC 8252 loopback PKCE (no backend secret secrecy required):

1. Open Google Cloud Console and select or create a project.
2. Under **APIs & Services -> OAuth consent screen**, configure the app name and add the
   standard non-sensitive scopes `openid`, `email`, and `profile`.
3. Under **APIs & Services -> Credentials -> Create Credentials -> OAuth client ID**, choose
   application type **Desktop app** (automatically permits `http://127.0.0.1:<port>/callback/`).
4. Copy the generated **Client ID** into `IRON_SKIES_OIDC_CLIENT_ID` in `deploy/server/.env`
   (dedicated servers verify JWTs with Google's public JWKS and never need a client secret).
5. **Game client default & zero-secret Google token exchange:** Iron Skies defaults to the
   official Google Desktop Client ID
   (`1057245101389-3p8tj5u0jcvjr6f38qir0li69452qmot.apps.googleusercontent.com`) when **Provider
   Settings** leaves Client ID blank. Because Google's `/token` endpoint requires a Desktop
   `client_secret` alongside PKCE `code_verifier`, the game automatically routes code exchange and
   silent refresh for the official Client ID through the stateless HTTPS broker at
   `https://www.iron-skies.net/oidc-token.php` (storing zero user data or tokens) so source builds
   and release downloads work out of the box with **zero** client secrets on disk. If you register
   your own Google Desktop client ID, either point `IRON_SKIES_OIDC_TOKEN_ENDPOINT` at your own
   stateless forwarder or supply your local `client_secret` outside git via
   `IRON_SKIES_OIDC_CLIENT_SECRET` or a local `0600` JSON file (`user://auth/oidc-client.json`,
   `<exe-dir>/oidc-client.json`, or git-ignored repo-root `oidc-client.local.json`).
   `tools/publish_pck_release.sh` verifies that no release archive ever ships `oidc-client.json`.

### Custom OIDC issuers

Any standards-compliant OpenID Connect 1.0 provider (e.g., Authentik, Keycloak, Authelia,
Microsoft Entra ID) works without code changes: set `IRON_SKIES_OIDC_ISSUER` / `--oidc-issuer`
to the issuer base URL (serving `/.well-known/openid-configuration` and `RS256` or `ES256`
JWKS) and set `IRON_SKIES_OIDC_CLIENT_ID` / `--oidc-client-id` to your registered public PKCE
client ID. Players enter the same issuer and client ID under **Provider Settings** in the
Online dialog.

### In-game Server Admin moderation without SSH

After setting `IRON_SKIES_OWNER` once in `.env` and restarting the container, daily moderation
needs no SSH access:

1. Sign in via the Launcher's **Online** dialog, select your server from the **Direct Connect**
   managed server list (or enter its address/port), and join.
2. Click **Server Admin** directly in the Theatre Operations **Ready Room** footer (or press
   `Esc` in flight and click **Server Admin**) — visible only to authenticated `Owner` and
   `Admin` accounts.
3. From **Server Admin**, moderate both Ready Room and in-flight players (kick, ban/unban by
   immutable `iss|sub` or IP/CIDR), toggle `oidc-whitelist` mode, add/remove allowlist entries
   (`email` or `iss|sub`), (Owner only) add or remove `Admin` accounts by online roster,
   verified email (including offline pending admins), or `iss|sub`, and use **Operation
   Rotation** (**Next Operation**, **Switch Operation**, and **Game Mode** / **Apply Mode**) to
   rotate across active playlist theatres or switch live between **Competitive (PvP)** and
   **Co-op (Players vs AI)** with zero SSH and without dropping connected clients. Every dynamic
   role/access change persists atomically to `/data` across container restarts.

## Online Theatre Operations, Playlist, Dynamic Campaign & Logbook ([ADR-0063](adr/0063-online-server-gameplay-content.md))

Leave `IRON_SKIES_OPERATION` and `IRON_SKIES_OPERATION_PLAYLIST` empty (and omit `--operation`
and `--operation-playlist`) to run the legacy M0 free-flight sandbox. Set either flag to enable
**Theatre Operations** mode with the in-server Ready Room, 11 curated WW2 operations (`1940–1945`)
across four mission profiles (**Theatre Operations**, **Fast-Paced Air Combat** with multi-altitude
airborne gates, **Long-Range Strategic Bombers**, and **AI Bomber Swarm Defense**), selectable
**Competitive (PvP)** and **Co-op (Players vs AI)** modes, living AI/GCI, supply logistics,
transport sorties, persistent dynamic campaigns, and OIDC pilot logbooks
([Spec 0127](specs/0127-online-theatre-operations-and-ready-room.md)–[Spec 0130](specs/0130-online-playlist-and-oidc-logbook.md),
[Spec 0143](specs/0143-online-mission-variety-and-coop-mode.md),
[Spec 0147](specs/0147-online-action-radio-and-mission-tiers.md)):

- `--operation <id-or-path>` / `IRON_SKIES_OPERATION`: single operation ID bundled in
  `game/assets/online_operations/` (e.g. `normandy-breakout-1944`, `channel-fighter-sweep-1944`,
  `big-week-strategic-raids-1944`, `blitz-london-swarm-defense-1940`, or
  `ruhr-bomber-swarm-defense-1945`), explicit JSON path, or the starting operation inside
  `--operation-playlist` (e.g. `kursk-belgorod-1943`). Invalid operation IDs fail closed with
  non-zero exit status before binding the game port.
- `--operation-playlist <path>` / `IRON_SKIES_OPERATION_PLAYLIST`: JSON playlist file, custom file
  path, or comma-separated IDs. Eight playlists ship out of the box across **Fast-Paced**,
  **Medium-Paced**, and **Long-Term** tiers:
  - `default-playlist.json` — all 12 operations (`4 Fast`, `4 Medium`, `4 Long-Term`; original 6 theatres at indices `0..5`, Spec 0143 ops at `6..10`, `caen-scramble-1944` at `11`)
  - `fast-paced-playlist.json` — Fast-Paced 25–45 min instant airborne combat & scrambles (`caen-scramble-1944`, `channel-fighter-sweep-1944`, `kursk-air-supremacy-1943`, `blitz-london-swarm-defense-1940`)
  - `medium-paced-playlist.json` — Medium-Paced 60–90 min tactical frontline battles & swarm intercepts (`battle-of-britain-1940`, `el-alamein-1942`, `ardennes-winter-1944`, `ruhr-bomber-swarm-defense-1945`)
  - `long-term-playlist.json` — Long-Term 3 hr / multi-day dynamic campaigns & strategic bombers (`normandy-breakout-1944`, `kursk-belgorod-1943`, `defense-of-the-reich-1945`, `big-week-strategic-raids-1944`)
  - `fast-combat-playlist.json` — pure airborne dogfight sweeps (`caen-scramble-1944`, `channel-fighter-sweep-1944`, `kursk-air-supremacy-1943`)
  - `bomber-ops-playlist.json` — long-range heavy bomber raids & Reich bomber campaigns
  - `coop-bomber-defense-playlist.json` — Co-op defense against multi-wave AI bomber swarms
  - `all-coop-playlist.json` — Co-op rotation combining Fast, Medium, and Long-Term theatres
  Fails closed if unknown or malformed.
- `--operations-dir <dir>` / `IRON_SKIES_OPERATIONS_DIR`: optional operator drop-in directory
  for custom operation and playlist JSON files (e.g. `/data/operations`).
- `--play-mode <pvp|coop>` / `IRON_SKIES_PLAY_MODE`: optional server-wide play mode override
  (empty uses each operation's `defaultPlayMode`). `pvp` enables Competitive players-vs-players
  mode; `coop` unites all human players on one coalition against AI on the opposing side (and
  disables human spawning on the AI-only side). Fails closed on invalid values.
- `--coop-side <coalition>` / `IRON_SKIES_COOP_SIDE`: optional player coalition ID (e.g. `allies`
  or `axis`) when `--play-mode coop` (or a Co-op operation default) is active. Rejected fail-closed
  if combined with `--play-mode pvp` or if unknown for the active operation.
- `--campaign-mode <rotating|dynamic>` / `IRON_SKIES_CAMPAIGN_MODE`: `rotating` (default) resets
  and rotates operations after mission end; `dynamic` persists front/supply/facility damage across
  `+1 day` campaign cycles and server restarts (`OnlineCampaignStore`, fail-closed on invalid values).
- `--campaign-db <path>` / `IRON_SKIES_CAMPAIGN_DB`: persistent campaign snapshot + WAL store
  path (defaults to `/data/campaign.db` in Docker when `IRON_SKIES_CAMPAIGN_MODE=dynamic`, or
  `user://campaign.db` standalone).
- `--logbook-db <path>` / `IRON_SKIES_LOGBOOK_DB`: persistent OIDC Pilot & Squadron Logbook store
  path (`OnlinePilotLogbook`, pure-.NET-10 `ISLB` atomic snapshot + `LWAL` IEEE CRC-32 WAL, keyed
  strictly by OIDC `"{iss}|{sub}"`, zero raw email storage). In Docker (`deploy/server/`),
  defaults to `/data/pilot-logbook.db` and is forwarded whenever `IRON_SKIES_OPERATION` or
  `IRON_SKIES_OPERATION_PLAYLIST` is set in both `rotating` and `dynamic` modes so pilot stats
  survive container restarts on a read-only rootfs. When omitted standalone, defaults automatically
  to `<campaign-db>.logbook` or `user://campaign.db.logbook`. Flushes cleanly on `TreeExiting` /
  `SIGTERM` / `ProcessExit`.
- `--traffic-density <off|low|medium|high>` / `IRON_SKIES_TRAFFIC_DENSITY`: optional ambient
  road/rail/maritime/air traffic density (`medium` when omitted or empty; unknown env values fail
  closed in `entrypoint.sh` with exit code `2`).
- `--coalition-balance <n>` (default `3`, `0` disables) and `--side-switch-cooldown-s <n>`
  (default `900`, keyed by OIDC `iss|sub` or peer).
- **Zero-SSH Owner/Admin theatre rotation & mode switching:** Authenticated `Owner` and `Admin`
  players open **Server Admin -> Operation Rotation** (from the Ready Room or `Esc` menu) to
  trigger **Next Operation**, **Switch Operation**, or switch the live **Game Mode** between
  **Competitive (PvP)** and **Co-op (Players vs AI)** (**Apply Mode**, `OidcAdminOp.SetPlayMode = 11`).
  Affected airborne players are cleanly returned to the Ready Room and all connected clients
  receive the updated briefing, date, weather, and logbook snapshot without dropping ENet or OIDC
  sessions.

Example `deploy/server/.env` running the full 12-operation WW2 playlist with OIDC persistent
logbooks and dynamic campaign storage in `/data` (set `IRON_SKIES_PLAY_MODE=coop` and
`IRON_SKIES_COOP_SIDE=allies` for a dedicated Co-op PvE server, or set
`IRON_SKIES_OPERATION_PLAYLIST=blitz-action-playlist.json` / `blitz-solomons-playlist.json` /
`blitz-europe-playlist.json` with `IRON_SKIES_OPERATION=` for 5–6 minute continuous-action Blitz
Wave Defense rounds with auto-respawn, mission-assigned aircraft, light AAA, and live
`solomons-1942` <-> `europe-1944` theatre rotation):

```env
IRON_SKIES_MODE=globe
IRON_SKIES_AUTH=oidc
IRON_SKIES_OIDC_CLIENT_ID=<your-google-desktop-client-id>.apps.googleusercontent.com
IRON_SKIES_OWNER=owner@example.com
IRON_SKIES_TRAFFIC_DENSITY=medium
IRON_SKIES_OPERATION_PLAYLIST=default-playlist.json
IRON_SKIES_OPERATION=normandy-breakout-1944
IRON_SKIES_OPERATIONS_DIR=/data/operations
IRON_SKIES_PLAY_MODE=
IRON_SKIES_COOP_SIDE=
IRON_SKIES_CAMPAIGN_MODE=dynamic
IRON_SKIES_CAMPAIGN_DB=/data/campaign.db
IRON_SKIES_LOGBOOK_DB=/data/pilot-logbook.db
```

Validate custom operation and playlist JSON files with `python3 tools/check_online_operations.py`
and verify end-to-end Blitz Wave Defense (including live Solomons <-> Europe theatre switching),
mission variety, Co-op/PvP switching, playlist rotation, and OIDC logbook persistence with
`./tools/net_online_blitz_test.sh 7890`, `./tools/net_online_variety_coop_test.sh 7875`, and
`./tools/net_online_playlist_test.sh 7865` (plus `./tools/net_online_ops_test.sh 7861`,
`./tools/net_online_ai_test.sh 7863`, and `./tools/net_online_campaign_test.sh 7864`).

## DDoS Hardening, Rate Limiting, Auto-Bans & Rolling Logs ([Spec 0144](specs/0144-online-server-ddos-hardening-and-rolling-logs.md))

Internet-exposed dedicated servers include three layers of protection without giving the Docker
container elevated privileges (`read_only: true`, `cap_drop: [ALL]`, UID `1654`):

1. **In-server ingress guard (`ServerIngressGuard`):**
   - Limits per-IP connection rate (`8/10 s`, `24/60 s`), per-IP pending (`4`) and active (`6`,
     accommodating NAT households) sessions, and global concurrent handshakes (`16/64` slots).
   - Enforces pre-parse packet size limits (`2 KiB` general, `8 KiB` OIDC token), per-stage
     packet/byte/command rate limits, auth brute-force thresholds (`5/60 s`), and bounded async
     OIDC JWT verification concurrency (`6` concurrent tasks).
   - Escalates repeat offenders through timed progressive auto-bans (**15 min → 1 h → 24 h**),
     persisted atomically to `/data/logs/active-autobans.json` and dropped **silently** on
     reconnect (zero reply amplification, zero ECDH keygen). Active auto-bans appear in **Server
     Admin** (and `--admin-console` `security` / `autobans` / `unban-auto <ip|all>`) and can be
     cleared directly via **Unban**.
   - Loopback (`127.0.0.1` / `::1`) is exempt by default (pass `--rate-limit-loopback` for local
     testing); add operator exemptions with `--trusted-ip <ip-or-cidr>` / `IRON_SKIES_TRUSTED_IPS`.
2. **Bounded structured rolling logs (`ServerRollingLogger`, `/data/logs/`):**
   - Writes single-line JSONL asynchronously off the simulation thread (mode `0600`, zero raw
     emails or passwords) to `security.jsonl` (rate-limit drops, auth failures, auto-bans, admin
     moderation) and `events.jsonl` (boot/shutdown, joins/leaves, operation/mode switches, 5-min
     health summaries).
   - Strictly bounded by size, count, and age (`IRON_SKIES_LOG_MAX_MB=10`,
     `IRON_SKIES_LOG_MAX_FILES=10`, `IRON_SKIES_LOG_MAX_DAYS=30` → `<= 200 MB` total on SSD).
3. **Host firewall, `fail2ban`, `sysctl` & backups (`deploy/server/setup.sh`):**
   - Installs a priority-`-10` `nftables` guard (`table inet iron_skies_guard`) dropping invalid
     UDP packet sizes (`< 12 B` or `> 1,500 B`) and per-IP UDP floods (`IRON_SKIES_HOST_UDP_PPS`,
     default `300 pps`, burst `600`) in the Linux kernel before Godot/ENet wakes up.
   - Configures `fail2ban` (`iron-skies` jail watching `/data/logs/security.jsonl` → `ufw` DROP
     plus `sshd` jail), switches SSH to `ufw limit`, applies kernel `sysctl` network hardening,
     caps `systemd-journald` at `200M` / `30day`, and installs a daily 7-day rolling backup of
     persistent `/data` state (`/etc/cron.daily/iron-skies-backup`).
   - Run `sudo /opt/iron-skies/deploy/server/status.sh` anytime for a single-command health,
     disk, `fail2ban`, `nftables`, active auto-ban, and rolling-log dashboard.

## Configuration

- Port: `--port <n>` (default 7777).
- Name: `--name <text>` (shown in the LAN browser).
- Auth mode: `--auth <open|password|oidc|oidc-whitelist>` (and `--oidc-*` / `--access-file`).
- Password: `--password <text>` (challenge/response; the browser marks it `[PW]`).
- Operation, play mode, campaign & logbook: `--operation <id-or-path>`,
  `--operation-playlist <path>`, `--operations-dir <dir>`, `--play-mode <pvp|coop>`,
  `--coop-side <coalition>`, `--campaign-mode <rotating|dynamic>`, `--campaign-db <path>`,
  `--logbook-db <path>`, `--traffic-density <off|low|medium|high>`, `--coalition-balance <n>`,
  `--side-switch-cooldown-s <n>`.
- Security & rolling logs: `--log-dir <dir>`, `--log-max-mb <1..256>`, `--log-max-files <1..100>`,
  `--log-max-days <1..365>`, `--trusted-ip <ip-or-cidr>` (repeatable/comma-separated),
  `--rate-limit-loopback`, `--security-disabled`.
- Discovery: `--discovery-port <n>` (default 7778, `0` disables).
- Player cap: 64.
- Spawns: four named positions plus a circle for additional players.
- Sessions, OIDC protocol details, bans, whitelist, admin console and the Internet registry:
  see [multiplayer.md](multiplayer.md). There is no flag for a lower player cap.
