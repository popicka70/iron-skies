# 0126 — OIDC Client Login, Online UI, In-Game Admin Panel & 29-Locale Rollout

**Status:** done
**Updated:** 2026-12-26
**Area:** UI, net, localization, docs

## Goal

Deliver the player-facing OpenID Connect (OIDC) login experience, Online dialog account and
callsign controls, in-game Server Admin moderation panel, 29-language localization, refreshed
`1280×720` UI captures, and updated documentation for
[ADR-0062](../adr/0062-oidc-online-authentication.md), building directly on the locked core
library and server protocol in [Spec 0125](0125-oidc-core-server-and-deploy.md).

## Current state

- `game/scripts/Net/NetworkClient.cs` (`350` lines) and
  `game/scripts/Net/NetworkClient.LivingWorld.cs` (`69` lines): handle password auth
  (`TypeAuthRequest` / `TypeAuthResponse`) and `TypeAuthFailed` (`1`, `6`, `7`, `8`); no OIDC
  challenge/token handshake, silent refresh retry, or admin RPC client exists yet.
- `game/scripts/Launcher.OnlineUi.cs` (`400` lines, shipped in
  [Spec 0123](0123-launcher-online-split-and-language-bar.md)): provides Aircraft/Loadout
  pickers, LAN/registry server browser, Direct Connect (address, port, password), status, Back,
  Settings, and Join Server; has no OIDC sign-in/sign-out controls, signed-in account badge,
  editable callsign field, custom provider configuration, or device-code/manual fallback.
- `game/scripts/InGameMenu.cs` (`1,089` lines, under the `1,200`-line cap): provides
  multiplayer Continue, Settings, Leave server, Main menu, Exit game, and the top-right
  Language bar; has no Server Admin panel.
- `game/scripts/GameSettings.cs` (`539` lines) and `game/scripts/LaunchConfig.cs` (`75` lines):
  persist last server address/port (`[network]`), UI language, and single-player settings; do
  not yet persist player callsign or custom OIDC provider settings, nor parse headless OIDC
  test token CLI flags.
- `game/assets/locale/*.json`: `29` European locale files validated by `tools/check_locales.py`
  against `NotoSans-Regular.ttf`; `docs/media/ui/` holds the `1280×720` reference captures.

## Requirements and constraints

- **Locked wire & core parity ([Spec 0125](0125-oidc-core-server-and-deploy.md)):** Reuse
  `OidcNetProtocol` (`TypeAuthOidcChallenge = 42`, `TypeAuthOidcToken = 43`,
  `TypeAdminCommand = 44`, `TypeAdminState = 45`; `AuthFailOidcRequired = 9`,
  `AuthFailOidcInvalid = 10`, `AuthFailOidcExpired = 11`) and `OidcClientAuth` /
  `OidcTokenStore` from `src/IronSkies.FlightModel/Net/` with zero duplicated crypto or HTTP
  code.
- **Client OIDC session & network adapter (`game/scripts/OidcSessionService.cs`,
  `game/scripts/Net/NetworkClient.Oidc.cs`):**
  - Launch RFC 7636 PKCE (`S256`) + RFC 8252 loopback (`http://127.0.0.1:<port>/callback/`)
    sign-in via the user's default system browser (`OS.ShellOpen`) asynchronously without
    blocking the Godot main thread; never use embedded webviews.
  - Persist tokens atomically via `OidcTokenStore` to `user://auth/oidc.json` (mode `0600`,
    `0700` parent directory) — **never** write ID or refresh tokens to `settings.cfg`, **never**
    send the refresh token to any game server or log raw tokens, and wipe local tokens
    immediately on Sign out.
  - On `TypeAuthOidcChallenge = 42`, encrypt `OidcTokenPayload(IdToken, RequestedCallsign,
    ChallengeNonce)` using ephemeral ECDH P-256 + HKDF-SHA256 + AES-256-GCM bound to the
    server's 16-byte challenge nonce and send `TypeAuthOidcToken = 43`.
  - On `AuthFailOidcExpired = 11` (or proactive refresh before expiry), silently refresh the ID
    token off-thread via `RefreshTokensAsync` and automatically reconnect with a fresh ENet peer
    and fresh server challenge **at most once** before surfacing a localized re-sign-in prompt;
    on `AuthFailOidcRequired = 9`, `AuthFailOidcInvalid = 10`, or exhausted retry, return
    cleanly to the Online dialog (`LaunchConfig.OpenOnlineSetup`).
  - Support headless test CLI flags `--oidc-token <jwt>` and `--oidc-token-file <path>` in
    `LaunchConfig.cs` / `MultiplayerMain.OidcClient.cs` (in-memory only — bypassing silent
    refresh so expired-token tests fail deterministically with `AuthFailOidcExpired = 11`, and
    never mutating `user://auth/oidc.json` or `settings.cfg`) so `tools/net_oidc_test.sh` tests
    real client handshakes and admin RPCs.
  - Expose admin RPC helpers (`SendAdminCommand` over `TypeAdminCommand = 44` and
    `AdminStateReceived` from `TypeAdminState = 45`).
- **Online dialog account & callsign UI (`game/scripts/Launcher.OnlineUi.cs`,
  `game/scripts/GameSettings.cs`):**
  - Provide **Sign in with Google** when signed out; show a concise **signed-in account badge**
    (provider and display identity, never raw tokens) and **Sign out** button when signed in.
  - Provide an editable **Callsign** input (`1..32` printable characters, persisted in
    `GameSettings`, defaulting to sanitized OIDC `given_name` / `name` on first sign-in).
  - Provide a collapsible / advanced **Custom OIDC provider** section (`issuer`, `client_id`,
    optional endpoints) plus a **device-code / manual redirect-code fallback** for headless or
    remote desktop environments where launching a local browser is unavailable.
  - Keep `open` and `password` servers playable without signing in; single-player, Aircraft
    Gallery, and LAN play must make zero outbound OIDC requests.
  - Maintain clean `1280×720` layout below the always-visible top-right Language bar
    ([Spec 0123](0123-launcher-online-split-and-language-bar.md)) with zero vertical clipping
    (keeping Online UI code split into `Launcher.OidcUi.cs` as needed) and Back/Escape
    cancelling in-progress loopback login waits without quitting.
- **In-game Server Admin panel (`game/scripts/InGameMenu.AdminPanel.cs`):**
  - Shown **only** in multiplayer sessions when the server authenticates the local player as
    `OidcRole.Owner` or `OidcRole.Admin` (never shown in Single Player or to `OidcRole.Player`).
  - Non-pausing sub-panel accessible from the multiplayer in-game menu (`Escape` / Back returns
    cleanly without dropping flight controls).
  - Displays live connected roster (`PeerId`, `Callsign`, `CanonicalId`, `Role`; raw emails are
    never transmitted or shown) with **Kick**, **Ban**, and (`Owner`-only) **Promote/Demote
    Admin** controls.
  - Displays **Whitelist mode** toggle (`oidc` <-> `oidc-whitelist`), **Allowlist** add/remove
    (`email` or `iss|sub`), and **Ban list** with **Unban** plus server status messages and
    non-destructive confirmation on destructive actions.
  - Keep `InGameMenu.cs` and `InGameMenu.AdminPanel.cs` each `<= 1,200` lines
    (`tools/check_file_sizes.py`).
- **29-locale parity ([ADR-0029](../adr/0029-multilingual-localization-and-radio-comms.md)):**
  Add all new account, sign-in, error, fallback, and Server Admin strings across all 29 JSON
  locales under `game/assets/locale/*.json`, passing `tools/check_locales.py` with `0` missing
  keys and `0` missing glyphs in `NotoSans-Regular.ttf`.
- **Visual verification & docs:** Refresh `1280×720` isolated-`XDG_DATA_HOME` screenshots under
  `docs/media/ui/` (downscaled `<= 1200 px` for review) and update
  [dedicated-server.md](../dedicated-server.md), [multiplayer.md](../multiplayer.md),
  [ui.md](../ui.md), [ROADMAP.md](../ROADMAP.md), and L2 wiki pages
  ([multiplayer-and-globe.md](../wiki/multiplayer-and-globe.md),
  [owner-preferences.md](../wiki/owner-preferences.md)).

## Plan

1. [x] Add `game/scripts/OidcSessionService.cs` and `game/scripts/Net/NetworkClient.Oidc.cs`
   (encrypted handshake, silent refresh + 1 retry on `AuthFailOidcExpired`, admin RPC client,
   and headless `--oidc-token` / `--oidc-token-file` / `--oidc-token-refresh-file` /
   `--oidc-admin-cmd` CLI hooks) — one commit.
2. [x] Extend `GameSettings.cs`, `Launcher.OnlineUi.cs`, and `Launcher.OidcUi.cs` with Sign in
   with Google / Sign out, signed-in account badge, editable persisted Callsign, collapsible
   custom OIDC provider settings, and device-code / manual redirect-code fallback — one commit.
3. [x] Add `game/scripts/InGameMenu.AdminPanel.cs` and wire it in `InGameMenu.cs`,
   `InGameMenu.Localization.cs`, `MultiplayerMain.InputAndMenu.cs`, and
   `MultiplayerMain.Network.cs` (Owner/Admin-only live roster Kick/Ban/Promote-Demote,
   Whitelist toggle, Allowlist add/remove, Ban list unban) — one commit.
4. [x] Translate all 60 new UI keys across all 29 `game/assets/locale/*.json` files and verify
   with `python3 tools/check_locales.py` — one commit.
5. [x] Capture and inspect refreshed `1280×720` isolated-`XDG_DATA_HOME` UI screenshots under
   `docs/media/ui/online.png`, update `docs/dedicated-server.md`, `docs/multiplayer.md`,
   `docs/ui.md`, `docs/ROADMAP.md`, and L2 wiki pages, and pass full verification gates — one
   commit.

## Acceptance and verification

```bash
dotnet build game/IronSkies.Game.csproj
dotnet test tests/IronSkies.FlightModel.Tests -c Release
python3 tools/check_locales.py
python3 tools/check_docs.py && python3 tools/check_licenses.py && python3 tools/check_file_sizes.py
./tools/net_oidc_test.sh 7851
./tools/net_smoke_test.sh 7801
./tools/net_auth_test.sh 7811
./tools/net_join_test.sh 7841
./tools/run_gates.sh
```

Visual check (isolated `XDG_DATA_HOME`, wrapped in `flock /tmp/iron-skies-gpu.lock`): capture
and inspect `1280×720` screenshots of the updated Online dialog (signed-out, signed-in / custom
provider) and Multiplayer In-Game Menu + Server Admin panel, verifying zero text overlap, zero
clipping against the top-right Language bar, and zero missing font glyphs.

## Risks and decisions

- **System browser loopback vs embedded webview:** Using the user's default browser per RFC
  8252 avoids shipping an embedded browser engine, respects existing Google/OIDC sessions and
  passkeys/2FA, and keeps the desktop client lean.
- **Single automatic retry on `AuthFailOidcExpired`:** Capping automatic refresh-and-retry at
  `1` prevents reconnect storms if a server clock drifts or a provider rejects the refresh
  token, falling back immediately to a clear Online-dialog prompt.
- **Admin panel split into `InGameMenu.AdminPanel.cs`:** `InGameMenu.cs` is already `1,089`
  lines (`1,200`-line hard gate), so isolating the Server Admin panel into a `partial class`
  keeps both files small and maintainable.
- **Privacy on the wire and in UI:** Admin rosters show `PeerId`, `Callsign`, canonical
  `iss|sub`, and `Role`, never raw player email addresses.

## Remaining work

None — all acceptance criteria verified.

## Changelog

- 2026-12-26 — initial — authored spec covering `OidcSessionService`,
  `NetworkClient.Oidc`, `Launcher.OnlineUi` sign-in/callsign/custom-provider/fallback UI,
  `InGameMenu.AdminPanel`, 29-locale rollout, and `1280×720` UI verification for
  [ADR-0062](../adr/0062-oidc-online-authentication.md).
- 2026-12-26 — done — renumbered from `0125` to `0126` alongside
  [Spec 0125](0125-oidc-core-server-and-deploy.md) after PR #91 took
  [`0124-vvs-stowed-gear.md`](0124-vvs-stowed-gear.md); verified `OidcSessionService.cs`
  (`user://auth/oidc.json` mode `0600`), `NetworkClient.Oidc.cs` (encrypted handshake + max-1
  silent refresh retry + admin RPCs), `Launcher.OidcUi.cs` / `Launcher.OnlineUi.cs` (verified
  `1280×720` `docs/media/ui/online.png`), `InGameMenu.AdminPanel.cs` (`InGameMenu.cs`
  `1,105/1,200`), `check_locales.py` (`29` locales × `955` keys, `0` missing glyphs),
  `dotnet build` (`0` warnings/`0` errors), `./tools/net_oidc_test.sh 7851`,
  `net_auth_test.sh`, `net_admin_test.sh`, `net_join_test.sh`, `4,777/4,777` unit tests, and
  full `run_gates.sh`.
