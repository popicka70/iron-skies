# ADR-0062: Online authentication with OpenID Connect (OIDC)

- **Status:** Proposed (supersedes [ADR-0061](0061-server-access-with-invites-and-player-keys.md))
- **Date:** 2026-12-26
- **Area:** multiplayer, launcher, security, deployment
- **Related:** [ADR-0004](0004-networking.md), [ADR-0005](0005-licensing-and-costs.md),
  [ADR-0061](0061-server-access-with-invites-and-player-keys.md),
  [ADR-0063](0063-online-server-gameplay-content.md),
  [dedicated-server.md](../dedicated-server.md), [networking.md](../architecture/networking.md)

## Context

[ADR-0061](0061-server-access-with-invites-and-player-keys.md) proposed replacing the single
shared server password with a bespoke public-key infrastructure (local ECDSA P-256 player keys,
server fingerprints, `ironskies://join/<code>` invite links, OS URI handler registration,
per-machine enrolment, and signed admin command counters). On review (owner, 2026-12-26), that
design was rejected as overly complex for both players and operators:

- Every new machine or clean install required a new invite link and lost the player's identity.
- Building and auditing a custom invite/key/recovery protocol adds substantial surface area for
  a small open-source project.
- Meanwhile, the game is moving to persistent online servers ([ADR-0063](0063-online-server-gameplay-content.md))
  that need a **stable, cross-device player identity** for bans, allowlists, admin roles, and
  optional pilot/campaign statistics, while still avoiding a custom Iron Skies account server,
  password database, or recurring hosting fees ([ADR-0005](0005-licensing-and-costs.md)).

Standard **OpenID Connect (OIDC)** with an existing identity provider — starting with **Google
accounts** as the default provider — solves all of these problems using proven internet
standards and zero custom backend infrastructure.

## Decision

**Public online servers authenticate players with standard OpenID Connect (OIDC) ID tokens
(defaulting to Google accounts), verified directly by each game server via the provider's
public JWKS keys. Password and open modes stay for private/LAN servers and automated tests.**

### 1. Native-app login flow (RFC 8252 + RFC 7636 PKCE)

1. In the Launcher's **Online** dialog, a player clicks **Sign in** (e.g., *Sign in with
   Google*).
2. The client generates a fresh PKCE `code_verifier` / `code_challenge` (`S256`) and random
   `state` + `nonce`, opens an ephemeral loopback listener on `http://127.0.0.1:<port>/callback`
   (RFC 8252 §7.3), and opens the user's default system browser to the provider's authorization
   endpoint (`scope=openid email profile`).
3. After consent, the browser redirects to `127.0.0.1:<port>/callback?code=...&state=...` and
   shows a static "Signed in — you may close this tab" page. The client exchanges the
   authorization code + PKCE verifier directly with the provider's token endpoint for an
   **ID token (signed JWT)** and a **refresh token**.
4. **Local token storage:** The refresh token stays strictly on the player's device (OS keyring
   where available, or mode-`0600` file in `user://auth/oidc.json`) and is **never** sent to any
   game server. Subsequent launches silently refresh the short-lived ID token (~1 hour) with no
   browser prompt. A **Sign out** button wipes local tokens immediately.
5. **Headless / remote fallback:** Where opening a local browser is unavailable, the client
   supports RFC 8628 Device Authorization Grant or pasting the redirect code.

### 2. Direct stateless verification on the dedicated server (no central backend)

- No central Iron Skies account service or database is required.
- On startup (and periodically per HTTP `Cache-Control` / on unknown `kid`), the dedicated
  server fetches the configured provider's standard discovery document
  (`/.well-known/openid-configuration`) and **JWKS** public key set (e.g.
  `https://www.googleapis.com/oauth2/v3/certs`).
- Verification uses **.NET 10 built-ins only** (`System.Net.Http`, `System.Text.Json`,
  `System.Security.Cryptography` `RSA` / `ECDsa` — zero new NuGet packages).
- For every joining client in OIDC mode, the server verifies:
  1. Valid `RS256` or `ES256` signature against the cached JWKS key matching JWT `kid`.
  2. `iss` is in the server's configured allowed issuer list.
  3. `aud` matches the configured OIDC `client_id` for that issuer.
  4. `exp` and `iat` are valid within `±60 s` clock skew.
  5. `sub` is non-empty.
- **Canonical player identity:** `"{iss}|{sub}"` (opaque, immutable, cross-device). If
  `email_verified == true`, the server may match the normalized email against operator
  allowlists or owner bootstrap entries; **emails are never broadcast to other players**.
- **Callsign:** The player sets their preferred display callsign in the Online dialog
  (defaulting to their OIDC `given_name` / `name`, sanitized to `1..32` printable characters),
  which the server binds to their verified `"{iss}|{sub}"` for the session.

### 3. Provider-agnostic configuration (Google first, not Google-only)

- **Google** (`https://accounts.google.com`) is the built-in default provider because Google
  Cloud OAuth desktop clients with `openid email profile` scopes are free, require no backend
  secret secrecy under RFC 8252 + PKCE, and work reliably for most players.
- Because the protocol is pure **OpenID Connect 1.0**, operators and future client updates can
  enable additional standard OIDC issuers (e.g. Microsoft, Authentik, Keycloak, Authelia, or a
  community OIDC broker for GitHub/Discord) purely through configuration (`issuer`, `client_id`),
  with zero protocol or verification changes.

### 4. Server access modes, roles, and operator workflow (no SSH in daily use)

Dedicated servers select access policy via `--auth <mode>` (or `IRON_SKIES_AUTH` in
`deploy/server/.env`):

| Mode | Who can join | Typical use |
| --- | --- | --- |
| `oidc` | Any player with a valid OIDC ID token who is not banned | Public online servers (default for deployed VPS) |
| `oidc-whitelist` | Signed-in players matching the allowlist (`email` or `iss\|sub`) | Private/squadron online servers |
| `password` | Clients proving the shared `--password` hash (existing) | Quick private servers, `net_auth_test.sh` |
| `open` | Anyone (existing) | LAN, local development, `net_smoke_test.sh` |

- **One-time owner bootstrap:** The operator puts one line in `.env`:
  `IRON_SKIES_OWNER=owner@example.com` (or `iss|sub`). No SSH login is needed after initial
  deployment.
- **Roles (`owner`, `admin`, `player`) & in-game moderation:** Owners and admins can kick,
  ban/unban (by stable `iss|sub` or IP/CIDR), toggle `oidc-whitelist`, and add/remove allowlist
  entries directly from an in-game Server Admin panel or chat command without restarting the
  server.
- **Minimal persistent state:** Roles, allowlist, bans, and an audit log are stored atomically
  in one JSON file on a writable `/data` volume (extending `NetAccessControl`).

### 5. Additive wire protocol (Channel 0 reliable)

Leave `NetProtocol.cs` (`1..27`) byte-identical. Add standalone `OidcNetProtocol.cs` on
reliable Channel 0:

- `TypeAuthOidcChallenge` (server → client): server auth mode (`oidc` / `oidc-whitelist`),
  accepted issuer(s), and expected `client_id` / audience.
- `TypeAuthOidcToken` (client → server): UTF-8 OIDC ID token JWT (`~900–1,400 B`, transparently
  fragmented by ENet reliable Channel 0 if above MTU) plus requested callsign.
- Existing `AuthFailed` reason codes gain `AuthFailOidcRequired`, `AuthFailOidcInvalid`, and
  `AuthFailOidcExpired` (allowing the client to trigger a silent refresh and one automatic
  retry before prompting the user).
- Unauthenticated connections remain strictly capped in count per IP and handshake timeout
  (`10 s`) before any world state is allocated.

### 6. SPEC §4 alignment and what this does not solve

- **Offline / LAN freedom preserved:** Single-player, Aircraft Gallery, LAN (`open`/`password`),
  and self-hosted servers without `--auth oidc` require **no account and make zero outbound
  identity requests**. Public online servers choose OIDC to gain reliable identity and
  moderation.
- **Transport confidentiality:** ENet game traffic is currently unencrypted UDP
  ([ADR-0004](0004-networking.md)). Until ENet DTLS is adopted in a separate change, an on-path
  eavesdropper observing a login packet could capture the short-lived ID token (~1 h) and replay
  it against the same server, though refresh tokens never cross the wire and cannot be stolen.
  An optional hardening step can wrap `TypeAuthOidcToken` with ephemeral ECDH P-256 + AES-GCM
  or enable DTLS on the ENet socket.
- **Provider availability:** If the configured OIDC provider's token endpoint is unreachable,
  clients with an expired ID token cannot refresh until connectivity returns; servers with
  cached JWKS continue verifying unexpired tokens normally.

## Order of work

| Step | Content | Value delivered |
| --- | --- | --- |
| 1 | `OidcNetProtocol`, server JWKS fetcher + JWT validator, `--auth oidc\|oidc-whitelist`, `IRON_SKIES_OWNER`, unit tests with synthetic RSA keys | Server verifies standard OIDC tokens with zero external dependencies |
| 2 | Client loopback PKCE login (`Sign in with Google`), local refresh-token storage, Online dialog sign-in badge & callsign field | One-click cross-device login on public servers |
| 3 | In-game admin panel for owner/admins (kick, ban by `iss\|sub`, allowlist) + `/data` volume in `deploy/server/compose.yaml` | Zero SSH in daily server administration |
| 4 | Optional multi-provider UI (Microsoft / custom OIDC issuer) and DTLS / encrypted auth-envelope hardening | Broader provider choice and transport confidentiality |

## Alternatives considered

| Option | Why not |
| --- | --- |
| Local ECDSA key pairs + invite links ([ADR-0061](0061-server-access-with-invites-and-player-keys.md)) | Too complex for users and code: custom PKI, URI handlers, per-machine invites, lost identity on wipe. |
| Keep one shared password | Cannot remove one person without rotating for everyone; bans cannot target a verified identity; changes need SSH. |
| Self-hosted Iron Skies username/password account server | Requires operating a 24/7 central web backend, email delivery for password resets, credential hashing/security maintenance, and recurring server cost. |
| Steam or Discord identity only | Locks an open-source simulator to a single commercial gaming platform; Steam also incurs storefront coupling/fees. |
| Client certificates / VPN (WireGuard/Tailscale) | High setup friction for casual players joining a public flight-sim server. |

## Consequences

- **Simpler UX:** Players sign in once with an existing Google (or other OIDC) account and keep
  their identity, allowlist status, and future pilot stats ([ADR-0063](0063-online-server-gameplay-content.md))
  across Linux and Windows machines.
- **Simpler code & zero backend ops:** Standard OIDC + JWKS removes custom key distribution,
  invite link parsing, installer URI registration, and account database hosting.
- **Real moderation without SSH:** Bans and roles attach to immutable `iss|sub` identities and
  are managed in-game by the server owner/admins.
- **Backward compatible:** Existing `password` and `open` modes, LAN discovery, and all CI
  multiplayer smoke tests remain intact.
- **Operational prerequisite:** Register one free Google Cloud OAuth 2.0 *Desktop app* client
  for the official Iron Skies release (and document self-hosted client registration in
  `docs/dedicated-server.md`).
- **Localization:** New sign-in/account UI strings must ship across all 29 locales
  ([ADR-0029](0029-multilingual-localization-and-radio-comms.md)).
