# 0125 — OIDC Authentication Core, Dedicated Server & Deployment

**Status:** done
**Updated:** 2026-12-26
**Area:** net, security, server, deploy, docs

## Goal

Implement the engine-free OpenID Connect (OIDC) authentication library, dedicated server token
verification and in-game admin RPC authority, Docker/VPS deployment updates, and hermetic
end-to-end headless verification script for [ADR-0062](../adr/0062-oidc-online-authentication.md).
This gives public and private online servers stable cross-device player identity (`iss|sub`),
encrypted token transport, and SSH-free daily moderation while keeping `open` and `password`
modes backward compatible. Client login UI, the in-game Admin Panel, and 29-locale coverage are
specified in companion [Spec 0126](0126-oidc-client-login-and-admin-ui.md).

## Current state

- `src/IronSkies.FlightModel/Net/NetProtocol.cs` (`1,801` lines, file-size baseline `1,801`):
  Channel 0 reliable auth supports `TypeAuthRequest = 5`, `TypeAuthResponse = 6`, and
  `TypeAuthFailed = 7` with reason codes `AuthFailWrongPassword = 1`, `AuthFailBanned = 6`,
  `AuthFailNotWhitelisted = 7`, and `AuthFailKicked = 8`.
- `src/IronSkies.FlightModel/Net/NetAccessControl.cs` (`1,466` lines, baseline `1,466`):
  implements IP/callsign whitelist, banlist, and `--admin-console` stdin commands; has no
  cryptographic identity (`iss|sub`), role hierarchy, or remote admin RPC.
- `game/scripts/Net/NetworkServer.cs` (`1,612` lines, baseline `1,626` — `14` lines headroom):
  enforces password auth, bans, whitelists, and `ServerModeProbe` world-frame checks; new
  server OIDC and admin handlers must live in a dedicated `partial class` file
  (`game/scripts/Net/NetworkServer.Oidc.cs`).
- `game/scripts/Net/ServerModeProbe.cs` (`113` lines): probes flat vs `--globe` using globe
  version `0` before authentication and must stay non-blocking against OIDC servers.
- `deploy/server/` (`compose.yaml` `33` lines, `entrypoint.sh` `37` lines, `env.example` `13`
  lines, `setup.sh` `152` lines): runs hardened (`read_only: true`, `cap_drop: [ALL]`,
  `security_opt: ["no-new-privileges:true"]`, `network_mode: host`, `tmpfs: /tmp`) with only
  `../../packs:/packs:ro` mounted; has no writable `/data` volume or OIDC environment variables.
- Existing automated MP regression scripts: `tools/net_smoke_test.sh`,
  `tools/net_auth_test.sh`, `tools/net_admin_test.sh`, `tools/net_join_test.sh`,
  `tools/net_destruction_test.sh`, `tools/net_registry_test.sh`,
  `tools/net_globe_smoke_test.sh`, and `tools/net_wreck_test.sh`.

## Requirements and constraints

- **Engine-free core & zero new dependencies:** All code under `src/IronSkies.FlightModel/Net/`
  must use .NET 10 built-ins only (`System.Net.Http`, `System.Net`, `System.Text.Json`,
  `System.Security.Cryptography` `RSA`/`ECDsa`/`ECDiffieHellman`/`HKDF`/`AesGcm`/
  `RandomNumberGenerator`/`SHA256`) with zero new NuGet packages, zero Godot references, and
  zero impact on fixed-timestep flight determinism or per-tick allocations.
- **Byte-identical legacy files & file-size ratchet:** Leave
  `src/IronSkies.FlightModel/Net/NetProtocol.cs` and
  `src/IronSkies.FlightModel/Net/NetAccessControl.cs` byte-identical. Keep every new C#/Python
  file well under `1,200` lines (`tools/check_file_sizes.py`) and keep
  `game/scripts/Net/NetworkServer.cs` `<= 1,626` lines.
- **Locked wire protocol (`src/IronSkies.FlightModel/Net/OidcNetProtocol.cs`, Channel 0 reliable):**
  - `TypeAuthOidcChallenge = 42` (server -> client): `OidcAuthMode` (`Oidc = 2` |
    `OidcWhitelist = 3`; full enum `Open = 0, Password = 1, Oidc = 2, OidcWhitelist = 3` with
    `TryParseAuthMode`), allowed providers list `OidcProviderHint(Issuer, ClientId, DisplayName)`,
    16-byte server `ChallengeNonce`, and 65-byte uncompressed server ephemeral ECDH P-256 public
    key.
  - `TypeAuthOidcToken = 43` (client -> server): envelope flags, 65-byte client ephemeral ECDH
    P-256 public key, 12-byte AES-GCM nonce, 16-byte tag, and AES-256-GCM ciphertext over
    `OidcTokenPayload(IdToken, RequestedCallsign, ChallengeNonce)` using an HKDF-SHA256 key
    bound to `ChallengeNonce`. Plaintext token packets are rejected by the server (always
    encrypted).
  - `TypeAdminCommand = 44` (client -> server): `OidcAdminOp` (`RequestState = 0`, `Kick = 1`,
    `BanIdentity = 2`, `BanIp = 3`, `Unban = 4`, `SetWhitelistMode = 5`, `AllowlistAdd = 6`,
    `AllowlistRemove = 7`, `SetRole = 8`), `Target` string, `Reason` string, `BoolArg`, and
    `RoleArg`.
  - `TypeAdminState = 45` (server -> client): caller `OidcRole` (`Player = 0, Admin = 1,
    Owner = 2`), `WhitelistEnabled` flag, `StatusMessage`, connected roster
    `OidcAdminPeerEntry(PeerId, Callsign, CanonicalId, Role)` (populated for `Admin`/`Owner`
    only), `Allowlist` entries, and `Bans` (`OidcAdminBanEntry(Id, Target, Reason, CreatedUtc)`).
    Raw player emails are **never** broadcast on the wire.
  - `AuthFail` reason constants (defined in `OidcNetProtocol.cs`, carried by
    `NetProtocol.EncodeAuthFailed(byte)`): `AuthFailOidcRequired = 9`,
    `AuthFailOidcInvalid = 10`, and `AuthFailOidcExpired = 11` (triggers silent refresh + 1
    automatic client retry in [Spec 0126](0126-oidc-client-login-and-admin-ui.md)).
  - Strict DoS decode bounds on all variable fields (JWT `<= 8,192 B`, callsign `<= 64 B`,
    providers `<= 8`, roster `<= 128`, allowlist/bans `<= 512`), plus existing per-IP
    unauthenticated connection cap and `10 s` handshake timeout before world state allocation.
- **Stateless JWT/JWKS verifier (`src/IronSkies.FlightModel/Net/OidcTokenValidator.cs`):**
  - Pin asymmetric signature algorithms to `RS256` and `ES256` (IEEE P1363 JWT format); reject
    `alg=none`, `HS*`, and unknown algorithms.
  - Support `/.well-known/openid-configuration` discovery + `jwks_uri` caching respecting HTTP
    `Cache-Control`, single rate-limited refresh on unknown `kid`, Google default helper
    (`https://accounts.google.com` / `https://www.googleapis.com/oauth2/v3/certs`), and offline
    static JWKS JSON/file loader for hermetic tests. Generic `User-Agent: IronSkies-OIDC/1.0`.
  - Validate `iss`, `aud` (string or array + `azp`), `exp`/`iat`/`nbf` within `±60 s` clock
    skew, and non-empty `sub`. Derive canonical identity `"{iss}|{sub}"`, preserve
    `email_verified`, and sanitize callsigns to `1..32` printable characters.
- **Identity access control (`src/IronSkies.FlightModel/Net/OidcAccessStore.cs`):**
  - Roles `Owner`, `Admin`, `Player`; one-time owner bootstrap via `IRON_SKIES_OWNER`
    (verified email when `email_verified == true`, or canonical `iss|sub`).
  - Access evaluation checks bans first (`iss|sub` or IP/CIDR); `oidc-whitelist` admits
    `Owner`, `Admin`, or allowlist matches (`iss|sub` or verified normalized email); `oidc`
    admits any non-banned validated identity.
  - Role rules: `Owner` may promote/demote `Admin`; `Owner` and `Admin` may kick, ban/unban,
    toggle whitelist mode, and edit allowlist; nobody may kick/ban an `Owner`, and an `Admin`
    cannot kick/ban another `Admin` or `Owner`.
  - Atomic JSON persistence (temp file + rename, Unix mode `0600`) with bounded audit log
    (last 500 entries).
- **Engine-free client auth core (`src/IronSkies.FlightModel/Net/OidcClientAuth.cs`):**
  - RFC 7636 PKCE (`S256`) + `state` + `nonce`, Google default + custom OIDC provider discovery,
    RFC 8252 ephemeral loopback callback (`http://127.0.0.1:<port>/callback/` with CSP-locked
    static confirmation page), `RefreshTokensAsync`, RFC 8628 device-code / manual redirect-code
    fallback, and atomic mode-`0600` (`0700` dir) `OidcTokenStore` (`user://auth/oidc.json`).
- **Dedicated server CLI & concurrency (`game/scripts/Net/NetworkServer.Oidc.cs`,
  `game/scripts/MultiplayerMain.OidcServer.cs`):**
  - Flags: `--auth <open|password|oidc|oidc-whitelist>`, `--oidc-issuer <url>` (repeatable or
    comma-separated via a multi-value CLI reader; defaults to `https://accounts.google.com`),
    `--oidc-client-id <id>`, `--oidc-jwks-file <path>`, `--oidc-owner <email-or-iss|sub>`, and
    `--access-file <path>`.
  - Preserve `ServerModeProbe` globe-version-0 ordering before auth checks so launcher Join
    probing works seamlessly against OIDC servers; keep per-IP pending cap `>= 4` (checked
    before allocating ephemeral ECDH keys and released immediately on disconnect) so a probe
    immediately followed by a real client join from the same IP is never rejected.
  - Drain async JWT/JWKS verification completions onto the Godot main thread in `_Process`
    tagged with a per-connection token so disconnected/timed-out peers are ignored, reject
    single-use challenge nonce replays, and never mutate `_multiplayer`/`_pending`/`_players`
    off-thread.
- **Deployment (`deploy/server/`):**
  - `compose.yaml` keeps `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`,
    `network_mode: host`, and mounts writable `${IRON_SKIES_DATA_DIR:-./data}:/data`.
  - `entrypoint.sh` (POSIX `/bin/sh`), `env.example`, and `setup.sh` support `IRON_SKIES_AUTH`,
    `IRON_SKIES_OIDC_ISSUER`, `IRON_SKIES_OIDC_CLIENT_ID`, `IRON_SKIES_OWNER`,
    `IRON_SKIES_DATA_DIR`, and `IRON_SKIES_ACCESS_FILE` (default `/data/oidc-access.json`),
    preserving `--healthcheck` and legacy `IRON_SKIES_PASSWORD` behavior.
- **Licensing & privacy ([ADR-0005](../adr/0005-licensing-and-costs.md),
  [ADR-0015](../adr/0015-open-code-protected-assets.md)):** All new code/scripts are MIT; zero
  secrets, private paths, LAN hostnames, or personal data in repo files or logs.

## Plan

1. [x] Implement engine-free OIDC library (`OidcNetProtocol.cs`, `OidcTokenValidator.cs`,
   `OidcAccessStore.cs`, `OidcClientAuth.cs`) and unit tests (`OidcTestHelper.cs`,
   `OidcNetProtocolTests.cs`, `OidcTokenValidatorTests.cs`, `OidcAccessStoreTests.cs`,
   `OidcClientAuthTests.cs`) — one commit.
2. [x] Update `deploy/server/` (`compose.yaml`, `entrypoint.sh`, `env.example`, `setup.sh`)
   with writable `/data` volume, OIDC env vars, and `tests/python/test_server_deploy.py` — one
   commit.
3. [x] Wire dedicated server OIDC handshake, CLI flags, `ServerModeProbe` compatibility, and
   in-game admin RPC authority in `game/scripts/Net/NetworkServer.Oidc.cs` and
   `game/scripts/MultiplayerMain.OidcServer.cs` (minimal hooks in `NetworkServer.cs` /
   `MultiplayerMain.cs`) — one commit.
4. [x] Add hermetic end-to-end headless gate `tools/net_oidc_test.sh` (synthetic RSA JWKS,
   valid/expired/invalid/banned/unlisted/owner/admin tokens, admin kick/ban/allowlist/whitelist
   toggle, and restart persistence) — one commit.
5. [x] Update operator/architecture docs ([dedicated-server.md](../dedicated-server.md),
   [multiplayer.md](../multiplayer.md), [multiplayer-and-globe.md](../wiki/multiplayer-and-globe.md),
   [owner-preferences.md](../wiki/owner-preferences.md)) and pass full gates — one commit.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Oidc"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
sh -n deploy/server/entrypoint.sh && bash -n deploy/server/setup.sh
python3 -m unittest tests/python/test_server_deploy.py -v
./tools/net_oidc_test.sh 7851
./tools/net_smoke_test.sh 7801
./tools/net_auth_test.sh 7811
./tools/net_admin_test.sh 7821
./tools/net_join_test.sh 7841
python3 tools/check_docs.py && python3 tools/check_licenses.py && python3 tools/check_file_sizes.py
./tools/run_gates.sh
```

Expected: all unit, Python deploy, and headless MP tests exit `0`; `tools/net_oidc_test.sh`
verifies encrypted handshake, token validation failures, role enforcement, live admin actions,
and persistence across restart; `tools/run_gates.sh` reports `GATE PASSED`.

## Risks and decisions

- **Always-encrypted `TypeAuthOidcToken` envelope:** Wrapping the ID token payload with
  ephemeral ECDH P-256 + HKDF-SHA256 + AES-256-GCM bound to the 16-byte server challenge nonce
  prevents passive on-path capture and cross-session replay of short-lived ID tokens over
  unencrypted ENet UDP without waiting for full ENet DTLS or adding NuGet packages
  ([ADR-0062](../adr/0062-oidc-online-authentication.md)).
- **Standalone `OidcAccessStore` alongside `NetAccessControl`:** Keeps `NetAccessControl.cs`
  (`1,466` lines) byte-identical and preserves legacy `net_admin_test.sh` while storing OIDC
  roles, allowlists, bans, and audit logs cleanly in one atomic `/data/oidc-access.json` file.
- **JWKS refresh flood mitigation:** Unknown-`kid` HTTP refreshes are rate-limited per issuer so
  forged tokens cannot trigger unbounded outbound HTTPS traffic from a dedicated server.
- **No `email_verified` bypass:** Unverified email claims never satisfy `IRON_SKIES_OWNER` or
  allowlist entries; canonical bans and roles always bind to immutable `"{iss}|{sub}"`.

## Remaining work

None — all acceptance criteria verified. Optional full-socket ENet DTLS hardening and release-time
Google Cloud Desktop OAuth client registration remain deferred per
[ADR-0062](../adr/0062-oidc-online-authentication.md).

## Changelog

- 2026-12-26 — initial — authored spec locking the OIDC wire protocol (`42..45`,
  `AuthFail` `9..11`), engine-free library API, dedicated server CLI, `/data` deployment
  contract, and headless verification gates for [ADR-0062](../adr/0062-oidc-online-authentication.md).
- 2026-12-26 — done — renumbered from `0124` to `0125` after PR #91 took
  [`0124-vvs-stowed-gear.md`](0124-vvs-stowed-gear.md); integrated engine-free OIDC core
  (`37/37` OIDC unit tests, `4,777/4,777` total Release unit tests), Docker/VPS `/data` deploy
  (`tests/python/test_server_deploy.py` `20/20` OK, `sh -n`/`bash -n` OK), dedicated server
  `NetworkServer.Oidc.cs` (`NetworkServer.cs` `1,623/1,626`, `NetProtocol.cs` &
  `NetAccessControl.cs` byte-identical), and hermetic E2E `./tools/net_oidc_test.sh 7851` plus
  `net_auth_test.sh`, `net_admin_test.sh`, `net_join_test.sh`, `check_file_sizes.py` (`1,448`
  files OK), `check_licenses.py`, `check_docs.py` (`0` issues), and full `run_gates.sh`.
