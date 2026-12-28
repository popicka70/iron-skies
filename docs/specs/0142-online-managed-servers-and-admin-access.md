# 0142 — Online Managed Server List, Ready Room Server Admin & RBAC Controls

**Status:** done
**Updated:** 2026-12-28
**Area:** net, UI, security, server, deploy, localization, docs

## Goal

Streamline online multiplayer connection and operator administration across three connected
improvements building on [ADR-0062](../adr/0062-oidc-online-authentication.md) and
[ADR-0063](../adr/0063-online-server-gameplay-content.md):

1. Fetch a published managed server list (`https://www.iron-skies.net/servers.json`, overridable
   via `IRON_SKIES_MANAGED_SERVERS_URL`) when opening the Launcher **Online** dialog, exposing
   managed servers both as a quick selector inside **Direct Connect** (select a managed server or
   type any custom `host` / `host:port`) and in the **Servers** list above.
2. Expose a **Server Admin** button directly on the Theatre Operations **Ready Room** (mission
   screen) for authenticated `Owner` and `Admin` accounts so operators can moderate players,
   manage access, and rotate operations immediately after signing in without launching a sortie
   first — while fixing Ready Room lobby peers to appear in the Admin roster and receive live
   role/kick/ban updates.
3. Expand server-side and IdP-driven admin access control while staying compatible with free
   consumer Google OAuth (`https://accounts.google.com`): add declarative pre-configured admins
   (`--oidc-admin` / `IRON_SKIES_ADMINS` by verified email or `iss|sub`), Owner-only offline
   admin add/remove by email or `iss|sub` in the **Server Admin** panel, and optional OIDC JWT
   claim-to-role mapping (`--oidc-admin-claim` / `--oidc-admin-role` and matching
   `IRON_SKIES_OIDC_ADMIN_*` env vars) for custom OIDC IdPs or Google Cloud Identity Platform /
   Firebase Auth.

## Current state

- `game/scripts/Launcher.OnlineUi.cs` (`433` lines) & `Launcher.ServerBrowser.cs` (`564` lines):
  Direct Connect only offers raw Address, Port, and Password text inputs defaulting to
  `127.0.0.1:7777`; the Servers list scans LAN UDP and an optional user-entered dynamic registry
  URL (`GameSettings.RegistryUrl`), with no managed public server list fetch.
- `game/scripts/ReadyRoomPanel.cs` (`881` lines): footer shows only **Fly** and **Leave Server**;
  operators must spawn into flight and press `Esc` to reach `InGameMenu.AdminPanel.cs`
  (`735` lines).
- `game/scripts/Net/NetworkServer.Oidc.cs` (`1,045` lines): `BuildOidcAdminPeerEntries`,
  `FindConnectedPeersForTarget`, `NotifyRoleChangedPeers`, and `ExecuteOidcBanIp` inspect only
  in-flight `_players`, omitting connected `_onlineLobbyPeers` in the Ready Room.
- `src/IronSkies.FlightModel/Net/OidcAccessStore.cs` (`816` lines) &
  `OidcTokenValidator.cs` (`736` lines): only single-owner bootstrap (`IRON_SKIES_OWNER`) and
  online-peer `SetRole` (canonical `iss|sub` only) exist; there is no declarative
  `IRON_SKIES_ADMINS`, no offline email admin management, and no JWT claim-to-role mapping.

## Requirements and constraints

- **Zero new dependencies & engine-free core:** `ManagedServerListModel.cs` and extensions to
  `OidcTokenValidator.cs`, `OidcAccessStore.cs`, and `OidcNetProtocol.cs` stay in
  `src/IronSkies.FlightModel/Net/` using .NET 10 built-ins only, with zero impact on flight
  determinism or per-tick allocations.
- **Byte-identical legacy files & `1,200`-line cap:** Keep `NetProtocol.cs`,
  `NetAccessControl.cs`, and `ServerRegistryModel.cs` byte-identical; keep every modified or new
  C#/Python file `<= 1,200` lines (`tools/check_file_sizes.py`).
- **Offline / LAN freedom preserved:** Single-player, Gallery, LAN (`open`/`password`), and
  headless `--scan-servers` (without explicit `IRON_SKIES_MANAGED_SERVERS_URL`) make zero
  outbound HTTP requests to `www.iron-skies.net`. Managed-list HTTP failures degrade cleanly
  without blocking manual Direct Connect.
- **Backward-compatible additive wire extension (`OidcNetProtocol.cs`):** Append an optional
  trailing `Admins` string list on `TypeAdminState = 45` (omitted when empty so legacy packets
  stay byte-identical; populated strictly for `CallerRole == OidcRole.Owner` only). Never
  broadcast raw player emails from live peer sessions.
- **Role precedence & non-sticky config/IdP grants:**
  `Owner` (persisted) > `Admin` (persisted `iss|sub` or pending verified email OR runtime
  `--oidc-admin` / `IRON_SKIES_ADMINS` OR verified JWT `--oidc-admin-claim` match) > `Player`.
  Runtime config and IdP claim grants are never serialized to `oidc-access.json`, so removing an
  admin from `.env` or revoking an IdP claim takes effect on restart / next login. Bans always
  take precedence over every role and allowlist entry.
- **29-locale parity ([ADR-0029](../adr/0029-multilingual-localization-and-radio-comms.md)):**
  All new Online Direct Connect and Server Admin UI strings ship across all 29 locales passing
  `tools/check_locales.py` with `0` missing keys and `0` missing glyphs.

## Plan

1. [x] Author Spec `0142` and branch `feature/0142-online-managed-servers-and-admin-access` — one commit.
2. [x] Implement engine-free `ManagedServerListModel`, `OidcTokenValidator` JWT admin-claim
   extraction, `OidcAccessStore` declarative/email/IdP admin roles, optional `Admins` wire tail
   in `OidcNetProtocol`, and comprehensive unit tests — one commit.
3. [x] Wire server CLI flags (`--oidc-admin`, `--oidc-admin-claim`, `--oidc-admin-role`),
   `deploy/server/` (`compose.yaml`, `entrypoint.sh`, `env.example`, `setup.sh`), Ready Room
   lobby-peer inclusion in `NetworkServer.Oidc`, Python deploy tests, and headless
   `tools/net_oidc_test.sh` coverage — one commit.
4. [x] Add `ManagedServerHttpClient`, **Direct Connect** managed-server dropdown + `host:port`
   splitting + server-browser `[OFFICIAL]` listing in `Launcher.OnlineUi.cs` /
   `Launcher.ServerBrowser.cs`, **Server Admin** button on `ReadyRoomPanel.cs`, direct
   `OpenAdminDirectly()` modal flow + Owner-only offline **Admins** management section in
   `InGameMenu.AdminPanel.cs` — one commit.
5. [x] Add 29-locale translations (`tools/check_locales.py`), capture and visually inspect
   `1280×720` Online and Ready Room + Server Admin screenshots, update `docs/dedicated-server.md`,
   `docs/multiplayer.md`, `docs/ui.md`, and `docs/wiki/multiplayer-and-globe.md`, and pass full
   `tools/run_gates.sh` — completed.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Oidc|FullyQualifiedName~ManagedServer"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
sh -n deploy/server/entrypoint.sh && bash -n deploy/server/setup.sh
python3 -m unittest tests/python/test_server_deploy.py -v
python3 tools/check_locales.py
python3 tools/check_docs.py && python3 tools/check_licenses.py && python3 tools/check_file_sizes.py
./tools/net_oidc_test.sh 7851
./tools/net_registry_test.sh 7852
./tools/net_online_ops_test.sh 7853
./tools/net_online_playlist_test.sh 7854
./tools/run_gates.sh
```

Visual check (isolated `XDG_DATA_HOME`, wrapped in `flock /tmp/iron-skies-gpu.lock`): inspect
`1280×720` captures of the Launcher Online dialog (with managed servers populated from a local
HTTP fixture) and the Ready Room with the **Server Admin** button + opened Admin panel showing
zero overlap or clipping.

## Risks and decisions

- **Consumer Google OAuth vs IdP role claims:** Standard free Google Desktop OAuth
  (`https://accounts.google.com`) does not emit custom role claims in ID tokens. Keeping free
  Google OAuth as default while adding `IRON_SKIES_ADMINS` + Owner offline email management
  solves everyday multi-admin control with zero extra cloud infrastructure, while
  `--oidc-admin-claim` / `--oidc-admin-role` unlocks IdP-managed roles immediately for operators
  using Google Cloud Identity Platform / Firebase Auth, Keycloak, Authentik, or Entra ID.
- **Direct Admin open from Ready Room:** Reusing `InGameMenu`'s Layer-100 Admin overlay with an
  `_adminOpenedDirectly` flag avoids duplicating 700 lines of moderation UI while returning
  straight to `ReadyRoomPanel` on Back / `Esc` with visible mouse cursor.

## Remaining work

None.

## Changelog

- 2026-12-28 — initial — authored Spec `0142` covering website-hosted managed server list,
  Ready Room direct Server Admin access, Ready Room lobby peer moderation fix, declarative
  `IRON_SKIES_ADMINS`, Owner offline admin management, and optional OIDC JWT claim-to-role
  mapping.
- 2026-12-28 — done — implemented all five steps across engine-free core, server CLI/deploy,
  client Online & Ready Room/Admin UI, 29 locales (`1,218` keys each, `0` missing glyphs),
  verified `1280×720` GPU captures (`docs/media/ui/online.png` plus Ready Room admin button &
  modal), fixed `MergeTest.cs` orphan `AircraftVisual` `Free()` before `Quit` (`exit=0`), and
  passed full `tools/run_gates.sh` (`15/15` checks: `4,944 + 59 = 5,003` C# unit tests,
  `1,068` Python tests, `alloc 85.4 B/f`), `net_oidc_test.sh`, `net_registry_test.sh`,
  `net_online_ops_test.sh`, and `net_online_playlist_test.sh`.
