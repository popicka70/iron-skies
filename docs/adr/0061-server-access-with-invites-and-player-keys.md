# ADR-0061: Server access with invite links and player keys

- **Status:** Superseded by [ADR-0062](0062-oidc-online-authentication.md) (owner, 2026-12-26): too complicated as written; replaced by standard OpenID Connect (OIDC) authentication (e.g. Google accounts). The shared password stays until ADR-0062 is implemented.
- **Date:** 2026-12-26
- **Area:** multiplayer, launcher, deployment, security
- **Related:** [ADR-0004](0004-networking.md), [ADR-0005](0005-licensing-and-costs.md),
  [dedicated-server.md](../dedicated-server.md), [networking.md](../architecture/networking.md)

## Context

The first public server runs since 2026-12-26. Its join password is a random value in a root-only file on the host, so the
owner needs SSH to read or change it. SSH is a tool for the operator of the machine. It must not be part of inviting a friend.

A better place for the password does not solve the rest:

| Today | Effect |
| --- | --- |
| One password for everybody | Nobody can be removed without a new password for all; a leak has no author |
| A change needs the host and a restart | Everybody in the air is thrown out |
| Callsigns are not proven | A callsign whitelist or ban is passed by typing another name; an IP ban is passed by a new address |
| No limit on password attempts | A wrong answer only drops the connection |
| The proof is a fast hash over the password | Someone who records a join can guess weak passwords offline |
| The client does not check the server | A false server gets such a proof |
| Admin commands come from the server's console | Kick and ban need the host too |

Fixed conditions: no account is required (SPEC §4), no mandatory running costs (ADR-0005), direct connect works without any
central service, and personal data stays minimal.

## Decision

**Players are known by a key, are let in by an invite link, and the owner manages the server in the game.**

1. **Player key.** The game creates an ECDSA P-256 key pair on first use and keeps the private half in the user folder. The
   public half is the player's identity. The callsign becomes a label that belongs to it. There is no account, no email.
2. **Server key.** The server creates its own key pair on first start. Its fingerprint is part of every invite, and the
   client refuses a server that cannot prove it.
3. **Invite link.** `ironskies://join/<code>` holds address, port, server fingerprint and a one-purpose private key (about 90
   characters). The player pastes it into *Join Server*; the installers may later register the link type. An invite has an
   expiry, a number of uses and a role, and can be revoked. Default: 7 days, 1 player.
4. **First join enrols.** The client proves the invite key and its player key. The server stores the player as a member and
   counts the use. After that the member joins with one click from *My servers*, without link or password.
5. **Roles:** `owner`, `admin`, `player`. Owner and admins get a *Server* panel in the game: create and revoke invites, see
   members, kick, ban and remove. Changes apply at once, without a restart, and are written to an audit log.
6. **The host is used once.** `setup.sh` prints one owner link at the end of the installation (24 hours, one use).
   `setup.sh --owner-link` makes a new one when the owner lost all keys. This is the only task of this kind that needs SSH.
7. **Access modes:** `invite` (default of `setup.sh`), `password` and `open`. `--password` stays for LAN, *Host & Play* and
   short tests. Password mode gets a limit on failed attempts per address.

### Protocol rules

- No secret crosses the network. The admin's client creates the invite key pair and registers only the public half.
- Each proof signs both sides' fresh random values, the server fingerprint and the purpose, so it cannot be replayed or passed
  on to another server. Admin commands are signed with a counter within the session.
- The proof comes before any world data is sent, and unproven connections are limited in number per address and in time.
- Members, invites (public halves) and bans live in one file with atomic writes on a new writable `/data` volume, together with
  the server key (mode 600). It is the only state to back up. Stored per member: public key, callsign, role, dates.
- The code uses `System.Security.Cryptography` only. .NET has no Ed25519, which `networking.md` names; P-256 needs no new
  library. Measured: 64-byte signature, 0.05 ms per check on the development machine.

### What this does not solve

- Game traffic stays unencrypted. Someone in the network path could take over a running session, but cannot obtain a key.
  ENet's DTLS mode is examined separately; the design does not depend on it.
- A banned person can return with a new key **and** a new invite. Whoever invited them is in the audit log.
- Someone who copies the private key from a player's computer is that player until the member is removed.

## Order of work

| Step | Content | Useful alone because |
| --- | --- | --- |
| 1 | Player and server keys, `/data`, invite join, owner link, `setup.sh --invite` | Personal invites replace the shared password |
| 2 | *Server* panel, roles, audit log, *My servers* | No SSH in daily use |
| 3 | Link type in the installers, limits for password mode, DTLS study | Comfort and hardening |

Each step changes the join protocol only by new messages, so a password server of an older version still works. A server in
invite mode tells older clients that they need an update.

## Alternatives considered

| Option | Why not |
| --- | --- |
| Keep the password, make it changeable in the game | Fixes the SSH step only; still one secret for all and no way to remove one person |
| Web page on the host to manage the password | A second public service with its own login, certificate and updates, for the same shared secret |
| Accounts with an OpenID Connect login | Suits a public ranked service. Needs a central service, a browser login and personal data, against SPEC §4. A verified account can later be attached to a player key |
| Steam or Discord identity | Binds an open game to one company; not everybody has it |
| Personal password per player | The owner has to hand out and reset them; people reuse passwords |
| Invite with a shared secret instead of a key pair | The secret would travel in clear text from the admin to the server |
| VPN for players | Strong, but every friend has to install and join it |

## Consequences

- The owner invites a friend by sending a link, and removes one person without touching the others.
- Bans and whitelists refer to something a player cannot simply retype. The JSON lists for callsigns and IP addresses stay valid.
- A second computer needs its own invite. A lost key costs a player a new invite, not an account recovery.
- The server becomes stateful: `/data` must be in the backup, and the container gets its first writable volume.
- New UI texts need all 29 languages. The join code needs tests for replay, expiry, revoked invites and a wrong server key.
