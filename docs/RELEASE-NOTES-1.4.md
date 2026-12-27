# Iron Skies 1.4 Release Notes

**Version:** `1.4.1` (`v1.4.1`, 2026-12-27)

Iron Skies is a free, open-code WW2 combat flight simulator for Linux (x86-64) and
Windows (x86-64), built on Godot 4.7 and .NET 10.

---

## What's New in 1.4.1 (since 1.4.0)

> **World packs (`world-pck-2026.12.19`) are unchanged** — existing players keep their
> `packs/*.pck` directory untouched and only need to update the thin base binary.
> `WeatherNetProtocol.Version` (`9`) and `GlobeNetProtocol.Version` (`1`) are unchanged;
> updating both server and clients to `1.4.1` enables sequence-acknowledged reconciliation
> and fixes Google OIDC sign-in out of the box.

- **Out-of-the-Box Google OIDC Sign-In & Diagnostics (PRs #114, #115):**
  - Routed official Google Desktop PKCE `authorization_code` and `refresh_token` exchanges
    through the stateless HTTPS broker (`https://www.iron-skies.net/oidc-token.php`, storing
    zero user data or tokens), fixing the `invalid_request` (`client_secret is missing.`)
    failure in `v1.4.0` downloads with zero OAuth secrets shipped in binaries or source.
  - Deferred the loopback browser callback response until token exchange finishes (showing
    an error page on failure instead of a false "Signed in" message) and surfaced sanitized
    OAuth `error_description` details in the Online UI and logs.
- **Online Multiplayer Smoothness & Reconciliation (ADR-0066, Spec 0137, PRs #111, #113):**
  - Shared server terrain cache (`AltitudeGatedGroundSurface`) with prewarmed AO bounds and
    async obstacle prewarm eliminates server tick stalls across 200–350 km theatre operations.
  - Added backward-compatible sequence-acknowledged client prediction & reconciliation
    (`NetProtocol.Reconciliation.cs`, `ClientPredictionBuffer`, render-space pose smoothing),
    matched single-player GC/frame pacing in multiplayer, cached operation catalog/Ready Room
    rebuilds, and moved ground clutter + airfield culling to incremental O(1) paths.
- **Online Mission Polish, Logbook Persistence & Landing Gear (Spec 0136, PRs #108, #109, #112):**
  - Fixed persistent OIDC pilot logbook wiring across both rotating and dynamic server
    modes plus `setup.sh` ADR-0063 config backfill.
  - Hardened online airfield spawn protection, dynamic AAA coalition ownership, and VFR
    mission weather flyability; refined fleet landing-gear visual details (Spec 0136).
- **Automated Windows & Linux installers:**
  - Updated `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` to `v1.4.1`.

---

## Previously in 1.4.0 (since 1.3.2)

> **Multiplayer: server and players must update to 1.4.0 together.** While
> `WeatherNetProtocol.Version` (`9`) and `GlobeNetProtocol.Version` (`1`) are unchanged,
> `1.4.0` adds the Online Multiplayer v1 wire protocols (Google OIDC authentication,
> Theatre Operations, Ready Room, Logistics, Living AI/GCI, Pilot Logbook, and Admin
> operation rotation). Older `1.3.x` clients and servers cannot interoperate on OIDC or
> Online Operations servers. **World packs (`world-pck-2026.12.19`) are unchanged** —
> existing players do not need to re-download the ~32 GiB terrain packs.

- **Online Multiplayer v1 & Google OIDC Sign-In (Specs 0123, 0125–0126):**
  - Split the Launcher into dedicated **Single Player** and **Online** workflows with an
    always-available 29-language bar.
  - Added **Google OIDC browser sign-in** (loopback PKCE flow with ephemeral
    ECDH/AES-GCM token encryption over ENet — zero central Iron Skies account server),
    alongside custom OIDC issuers, password-protected, and open self-hosted server modes.
  - Added an **in-game Server Admin panel** for live moderation (kick, ban/unban,
    whitelist/allowlist, role management, and operation rotation) without SSH.
- **Six-Theatre Online Operation Playlist, Ready Room & Pilot Logbook (Specs 0127–0130):**
  - Added authoritative globe-server **Theatre Operations** rotating across **6 historical
    campaigns (1940–1945)**: *Battle of Britain 1940*, *El Alamein 1942*,
    *Kursk–Belgorod 1943*, *Normandy Breakout 1944*, *Ardennes Winter 1944*, and
    *Defense of the Reich 1945*.
  - Added the **Ready Room** briefing map, coalition airfield planesets, sortie selection,
    RTB debriefs, persistent **OIDC Pilot Logbook** tab, and in-game admin operation
    rotation across all 29 locales.
  - Added **Online Living AI & radar-driven GCI radio** (automatic AI scaling and dynamic
    Enduring Confrontation task board) plus a **persistent dynamic front, supply
    logistics, and C-47 / Ju 52 transport sorties**.
- **Multi-Crew Position Switching, UI Separation & Gun-Arc Safety (Spec 0131, PRs #77–#90):**
  - Separated pilot and non-pilot crew-station UI modes with an always-visible non-pilot
    aircraft schematic, MG/cannon weapon separation, and weapon safety interlocks.
  - Completed fleet-wide defensive turret gun-arc protection, ball-turret see-through and
    landing-gear lockout fixes, and structural hit-volume refinements across multi-crew
    aircraft.
- **Flight Dynamics, Controls & Vivid Daylight Tracers (Specs 0132, 0133, PR #104):**
  - Fixed flap induced-drag physics and refined fleet-wide handling differentiation across
    all **47 flyable aircraft**.
  - Improved controls rebinding reliability, added dedicated engine start/stop and
    ordnance controls, and upgraded daylight `.303` / caliber tracers with 1080p/4K
    angular floor scaling, far taper, and vivid AgX pyrotechnic hues.
- **Fleet-Wide Fighter Cockpit PBR Overhaul & Vegetation Detail (Specs 0134, 0135, 0124):**
  - Overhauled cockpit PBR materials across the fleet with calibrated roughness/metallic
    response, optical canopy/instrument glass, ambient occlusion, and self-shadowing.
  - Upgraded forest foliage depth, IGN LOD transitions, and tiered 3D airfield/meadow
    grass clutter.
  - Fixed stowed undercarriage geometry on VVS fighters (`yak9`, `la5fn`, `la7`).
- **Automated Windows & Linux installers:**
  - Updated `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` to `v1.4.0`,
    preserving existing `packs/*.pck` across upgrades and preserving player settings and
    replays on uninstall by default.

---

## Installation (Automated Setup & Modular World Packs — ADR-0028)

> **Upgrading from `v1.0.x` / `v1.1.0` / `v1.2.0` / `v1.3.x`?** World pack release
> **`world-pck-2026.12.19` is unchanged**. Existing players keep their `packs/*.pck`
> directory untouched and only need to update the thin base binary (no ~32 GiB world
> re-download).

### Option A — Automated User-Friendly Setup (Recommended)

Zero prerequisites, no administrator/root password required, resumable SHA-256 downloads,
desktop/Start Menu shortcuts, and clean uninstall preserving your settings & replays:

- **Windows 10 / 11 (x86-64):** Download and double-click **`IronSkies-Setup-win-x64.exe`**.
  Choose **Full Europe & North Africa** or **Normandy Starter** (upgradeable anytime from
  Start Menu → *Manage World Packs*). Supports unattended installs via
  `--silent --edition full|starter --dir <path>` and clean uninstall from Windows
  *Settings → Apps*.
- **Linux (x86-64):** Download and run **`iron-skies-setup-linux.sh`**
  (`chmod +x iron-skies-setup-linux.sh && ./iron-skies-setup-linux.sh`). Opens a graphical
  wizard (`zenity` / `kdialog`) on desktop sessions or an interactive terminal wizard on
  headless servers; supports **Full Europe & North Africa**, **Normandy Starter**, and
  **Dedicated Server**, plus `--yes --edition full|starter|server` for unattended setup.

### Option B — Manual Portable Archives

Each platform release ships Normandy + all 47 aircraft and automatically mounts modular
`.pck` packs placed in `packs/` at startup (`ContentPackLoader`). All platforms share the
exact same world content release (`world-pck-2026.12.19`, 27 packs, all `< 1.8 GiB`):

- **Linux desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.4.1-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (~31.6 GiB download, ~37.0 GiB installed in `packs/`,
     SHA-256 verified and resumable; skip if copying an existing `packs/` folder).
  3. Launch with `./iron-skies.sh`.
- **Windows desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.4.1-windows-x86_64.zip`.
  2. Double-click `install-world-packs.cmd` (or run `install-world-packs.ps1` — built-in
     PowerShell/.NET, zero extra installs needed; skip if copying an existing `packs/`).
  3. Launch with `iron-skies.cmd`.
- **Linux dedicated server (full Europe & North Africa collision/sim world):**
  1. Extract `iron-skies-1.4.1-server-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (auto-selects `--profile server`: 16 sim packs,
     ~18.2 GiB download, skipping client-only visual packs).
  3. Start with `./iron-skies-server.sh --headless -- --server --port 7777` (see
     [`docs/dedicated-server.md`](dedicated-server.md) for `--globe`, OIDC, and online
     operation playlist options).

*(Pass `--no-packs` to launch Normandy-only, or `--packs-dir <path>` to mount packs from a
shared directory.)*

---

## Verification & Smoke Gates

- `./tools/run_gates.sh` (full 15-check release gate: `build`, `unittest`, `python`,
  `licenses`, `docs`, `sizes`, `takeoffs`, `mission`, `formation`, `strike`, `gunner`,
  `destruction`, `net`, `alloc`, `timing`)
- `./tools/diagnostics_smoke_test.sh` (offline diagnostic bundle scrubbing, local HTTP
  manifest checks for `1.4.1`, and 10,000-step deterministic simulation soak)
- `dotnet test tools/installer/IronSkies.Installer.Tests -c Release` and
  `python3 -m unittest tests/python/test_linux_installer.py`
- Exported Minimal binary smoke verification (`build/minimal/linux/iron-skies.sh --headless -- --takeoff-test`,
  `build/minimal/server/iron-skies-server.sh --headless -- --server --port 7819`, and
  packaged client-to-globe-server join verification)
