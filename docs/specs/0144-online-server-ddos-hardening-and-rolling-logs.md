# 0144 — Dedicated Server DDoS Hardening, Rate Limiting, Auto-Bans & Bounded Rolling Logs

**Status:** done
**Updated:** 2026-12-28
**Area:** multiplayer, net, security, server, deploy, docs

## Goal

Protect internet-exposed Iron Skies dedicated servers against connection floods, UDP/packet floods, ECDH/JWT CPU exhaustion, slot exhaustion, and auth brute-forcing through a 3-layer defense-in-depth architecture, while recording bounded, SSD-safe structured rolling logs of security incidents and key operational events.

## Current state

- `NetworkServer.cs` limits in-flight control inputs to `180/s` (silently dropping excess without disconnecting or banning) and `NetworkServer.Oidc.cs` caps concurrent pending OIDC handshakes per IP at `4`, with no global pending cap, no per-IP connect rate limit, no per-IP active-session cap, no pre-parse packet size guard, no Ready Room / Lobby / Admin packet rate limiting, and unbounded `Task.Run` concurrency for OIDC JWT verification.
- Rejected banned IPs still receive `TypeServerNotice` + `TypeAuthFailed` replies and hold an ENet peer slot for `0.3 s`.
- `deploy/server/setup.sh` configures `ufw allow <port>/udp` and `ufw allow <ssh>/tcp` with no kernel UDP rate/size pre-filter, no `fail2ban` integration, no `sysctl` network hardening, and no daily `/data` backup.
- Server logs exist only as ephemeral Docker stdout (`5 × 10 MB` mixed stream) with no persistent structured security/event log on `/data`.

## Requirements and constraints

- **Zero-allocation hot path & zero tick stalls:** `ServerIngressGuard` runs in `O(1)` per packet with bounded IP tracking (`MaxTrackedIps = 16,384`, deterministic stale eviction so spoofed-IP storms cannot OOM the server). `ServerRollingLogger` writes off the simulation thread via a bounded non-blocking queue (`4,096` records) with per-IP log deduplication so floods cannot saturate disk I/O or stall the 30 Hz/240 Hz tick.
- **No false positives on legitimate players or local tests:** Loopback (`127.0.0.1`, `::1`, `::ffff:127.0.0.1`) is trusted by default unless `--rate-limit-loopback` is passed (preserving `net_load_test.sh`, `net_destruction_test.sh`, and `net_online_ai_test.sh`), and `--trusted-ip` / `IRON_SKIES_TRUSTED_IPS` allows operator-specified IP/CIDR exemptions. Default thresholds accommodate NAT households (up to 6 players behind one IP, generous bursts).
- **Silent drop & zero amplification:** Auto-banned or connect-rate-limited IPs are disconnected immediately before ECDH keygen or reply packets.
- **Strict SSD bounds & privacy:** Rolling logs (`security.jsonl`, `events.jsonl`, mode `0600`) enforce per-file MB size (`default 10 MB`), max file count (`default 10` per stream → `<= 200 MB` total), and max age (`default 30 days`). Raw player emails, passwords, and JWTs are **never** written to logs.
- **Unprivileged container boundary preserved:** Docker remains `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`, UID `1654`. Kernel IP bans are applied on the host by `fail2ban` watching `/data/logs/security.jsonl` plus a standalone `nftables` UDP pre-filter table (`inet iron_skies_guard`).
- **File-size cap:** Keep `NetAccessControl.cs` (`1,466`) untouched and `NetworkServer.cs` well within its baseline (`<= 1,626`) by isolating new logic in `ServerIngressGuard.cs`, `ServerRollingLogger.cs`, and `NetworkServer.Security.cs` (with committed `.uid`).

## Plan

1. [x] Create branch `feature/server-ddos-hardening-and-rolling-logs` and author Spec 0144.
2. [x] Implement engine-free `ServerIngressGuard` (per-IP connect rate, pending/active caps, global pending cap, pre-parse size caps, per-state packet/byte & command rate limits, auth-failure tracking, progressive timed auto-bans `15m -> 1h -> 24h`, trusted IPs/CIDRs, bounded memory, optional atomic JSON persistence) and `ServerRollingLogger` (async bounded JSONL rolling streams with size/count/age pruning and per-IP burst deduplication).
3. [x] Wire `NetworkServer.Security.cs`, `NetworkServer.cs`, `NetworkServer.Oidc.cs` (bounded `SemaphoreSlim` JWT validation + `Unban` clearing auto-bans), `NetworkServer.OnlineOps.cs`, `NetworkServer.OnlineLogbook.cs`, `NetworkServer.Peers.cs` (`--admin-console` `security`/`autobans`/`unban-auto`), and CLI options (`--log-dir`, `--log-max-mb`, `--log-max-files`, `--log-max-days`, `--trusted-ip`, `--rate-limit-loopback`, `--security-disabled`).
4. [x] Harden `deploy/server/` (`setup.sh`, `compose.yaml`, `entrypoint.sh`, `env.example`, and new `status.sh`): `nftables` UDP pre-filter, `fail2ban` (`iron-skies` + `sshd` jails via `ufw`), `ufw limit` SSH, `sysctl` network hardening, `journald` cap, and 7-day rolling `/data` state backup.
5. [x] Add comprehensive C# unit tests (`ServerSecurityAndRollingLogTests.cs`), Python deploy/script tests (`tests/python/test_server_deploy.py`), and headless Godot E2E security suite (`tools/net_security_test.sh`).
6. [x] Update docs (`docs/wiki/multiplayer-and-globe.md`, `docs/dedicated-server.md`, `docs/multiplayer.md`), pass full `tools/run_gates.sh`, open & merge PR, and rebuild owner checkout.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~ServerSecurityAndRollingLogTests"` — verifies connect floods, slot caps, packet-size rejects, packet/byte floods, auth brute-force escalation (`15m -> 1h -> 24h`), trusted CIDR bypass, memory eviction cap, auto-ban persistence round-trip, and rolling log rotation/count/age pruning + burst deduplication.
- `python3 -m unittest tests/python/test_server_deploy.py -v` — verifies new `IRON_SKIES_LOG_*` / `IRON_SKIES_TRUSTED_IPS` env forwarding, fail-closed rejection of invalid values, `setup.sh` hardening artifacts (`nftables`, `fail2ban`, `sysctl`, `journald`, backup), and `status.sh` syntax.
- `./tools/net_security_test.sh 7882` — hermetic headless Godot E2E verifying fail-closed CLI options, live connection-flood auto-ban (`--rate-limit-loopback`), silent drop on reconnect, bad-password brute-force auto-ban, structured `security.jsonl` + `events.jsonl` output with `fail2ban`-compatible `auto_ban` JSON lines, and `unban` clearing an active auto-ban.
- Full `tools/run_gates.sh` (`15/15` checks) green on merged `origin/main` + zero regressions in `net_smoke_test.sh` and `net_oidc_test.sh`.

## Risks and decisions

- **NAT households vs single-IP floods:** Defaulting `MaxActiveConnectionsPerIp = 6`, `MaxPendingPerIp = 4`, and kernel UDP rate `300 pps` (`burst 600`) lets families/LAN groups behind one public IP fly simultaneously while blocking volumetric and slot-exhaustion floods.
- **Loopback exemption:** Exempting `127.0.0.1` / `::1` by default avoids breaking local 16/64-client stress tests (`net_load_test.sh`, `net_destruction_test.sh`, `net_online_ai_test.sh`) while `--rate-limit-loopback` allows deterministic hermetic E2E testing of every guard.

## Remaining work

- None (all acceptance criteria met).

## Changelog

- 2026-12-28 — Spec 0144 created on `feature/server-ddos-hardening-and-rolling-logs`.
- 2026-12-28 — Implemented 3-layer DDoS hardening (`ServerIngressGuard`, `ServerRollingLogger`, `NetworkServer.Security.cs`, OIDC concurrency cap, Server Admin auto-ban visibility/unban, `deploy/server/` `nftables`/`fail2ban`/`sysctl`/`journald`/backups/`status.sh`) and verified with `ServerSecurityAndRollingLogTests` (`6/6`), `test_server_deploy.py` (`29/29`), `net_security_test.sh`, `net_admin_test.sh`, and `net_oidc_test.sh`.
