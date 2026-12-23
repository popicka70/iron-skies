# Iron Skies 1.2 Release Notes

**Version:** `1.2.0` (`v1.2.0`, 2026-12-23)

Iron Skies is a free, open-code WW2 combat flight simulator for Linux (x86-64) and
Windows (x86-64), built on Godot 4.7 and .NET 10.

---

## What's New in 1.2.0 (since 1.1.0)

- **33 flyable aircraft (+6 new WW2 types & cockpit refinements):**
  - Added six flyable aircraft with blueprint-audited exteriors, 4K PBR skins,
    coefficient-table aerodynamics, and hero 3D cockpits: **Spitfire Mk IIa**,
    **Hawker Hurricane Mk IIb**, **Vickers Wellington B.X**, **Messerschmitt Bf 109 F-2**,
    **Messerschmitt Me 163 B-1a Komet**, and **Horten Ho 229 V3**.
  - Added rebuilt Hurricane canopy framing, plane-bisected control surfaces, and
    Bf 109 K-4 / Fw 190 D-9 cockpit gap and jitter fixes (Spec 0016 / Spec 0056).
- **Living World — continental rail, road convoys, maritime traffic & integrated AAA**
  (Specs 0062–0068, 0072–0073):
  - Added continental rail networks with articulated trains and derailment physics,
    3D WW2 ground-vehicle convoys following mapped roads and terrain-hugging road beds,
    and destructible maritime vessels including the **Admiralty V-class Destroyer**,
    merchant convoys, and **Type VIIC U-boat** across Channel and Biscay shipping lanes.
  - Added integrated AAA batteries, radar sites, searchlights, strategic hazard
    destruction, tactical air formations, and 300 km ambient multi-domain traffic synced
    across single-player and authoritative multiplayer with smooth 60 FPS pose interpolation.
- **WW2 bombing systems, photoreal explosions & animated destruction**
  (Spec 0061, Spec 0088 / ADR-0042):
  - Added historical optical bombsights, bomber crew stations, animated bomb bays, and
    procedural WW2 ordnance racks.
  - Replaced legacy blast VFX with Mantaflow 6-way smoke/fire, flow, water, and POM crater
    atlases, animated 3-component shockwaves, and zero-rebuild animated target destruction
    across all seven target classes.
- **Realistic physical friendly fire & advanced airframe damage** (Spec 0071 / ADR-0038):
  - Physical friendly fire is always enabled across all calibers, flak, and bombs while AI
    pilots and gunners avoid friendly lines of fire.
  - Added strong caliber-separated terminal ballistics, progressive coolant/oil/fuel leaks,
    persistent onboard fires, asymmetric damaged handling, and disintegrating wrecks that
    fall all the way to the ground in both single-player and multiplayer.
- **Living weather & shared cloud field model** (Spec 0082 / ADR-0041):
  - Unified drawn volumetric clouds and AI line-of-sight under a single shared cloud field
    model with a cloud type catalogue, storm cells, weather file v3, network format 2,
    weather playback in replays, and regional weather maps available in every theatre.
- **Ground handling, cockpit defaults, pilot aids & OpenTrack LAN** (Specs 0026, 0069–0070):
  - Added realistic surface rolling resistance, idling propeller drag, standstill hold,
    idle airfield throttle latch (`GroundThrottleLatch`), cockpit-first spawn with online
    outside-view lock, optional rudder assistance and straight-and-level autopilot toggles,
    and OpenTrack UDP `0.0.0.0` binding for LAN head-tracking senders.
  - Fixed `--globe` multiplayer join timeouts/pauses and bottom-centre HUD label spacing.
- **Automated Windows & Linux installers:**
  - Updated `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` preserving
    existing `packs/*.pck` across upgrades and preserving player settings and replays on
    uninstall by default.

---

## Installation (Automated Setup & Modular World Packs — ADR-0028)

> **Upgrading from `v1.0.1` / `v1.0.2` / `v1.1.0`?** World pack release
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

Each platform release ships Normandy + all 33 aircraft and automatically mounts modular
`.pck` packs placed in `packs/` at startup (`ContentPackLoader`). All platforms share the
exact same world content release (`world-pck-2026.12.19`, 27 packs, all `< 1.8 GiB`):

- **Linux desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.2.0-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (~31.6 GiB download, ~37.0 GiB installed in `packs/`,
     SHA-256 verified and resumable; skip if copying an existing `packs/` folder).
  3. Launch with `./iron-skies.sh`.
- **Windows desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.2.0-windows-x86_64.zip`.
  2. Double-click `install-world-packs.cmd` (or run `install-world-packs.ps1` — built-in
     PowerShell/.NET, zero extra installs needed; skip if copying an existing `packs/`).
  3. Launch with `iron-skies.cmd`.
- **Linux dedicated server (full Europe & North Africa collision/sim world):**
  1. Extract `iron-skies-1.2.0-server-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (auto-selects `--profile server`: 16 sim packs,
     ~18.2 GiB download, skipping client-only visual packs).
  3. Start with `./iron-skies-server.sh --headless -- --server --port 7777`.

*(Pass `--no-packs` to launch Normandy-only, or `--packs-dir <path>` to mount packs from a
shared directory.)*

---

## Verification & Smoke Gates

- `./tools/run_gates.sh` (full 14-check release gate: `build`, `unittest`, `python`,
  `licenses`, `docs`, `sizes`, `takeoffs`, `mission`, `formation`, `strike`, `gunner`,
  `destruction`, `net`, `alloc`)
- `./tools/diagnostics_smoke_test.sh` (offline diagnostic bundle scrubbing, local HTTP
  manifest checks for `1.2.0`, and 10,000-step deterministic simulation soak)
- `dotnet test tools/installer/IronSkies.Installer.Tests -c Release` and
  `python3 -m unittest tests/python/test_linux_installer.py`
- Exported Minimal binary smoke verification (`build/minimal/linux/iron-skies.sh --headless -- --takeoff-test`
  and `build/minimal/server/iron-skies-server.sh --headless -- --server --port 7819`)
