# Iron Skies 1.3 Release Notes

**Version:** `1.3.1` (`v1.3.1`, 2026-12-24)

Iron Skies is a free, open-code WW2 combat flight simulator for Linux (x86-64) and
Windows (x86-64), built on Godot 4.7 and .NET 10.

---

## Hotfix in 1.3.1 (since 1.3.0)

- **Fixed `--globe` flight and camera/OpenTrack freeze from Living World air traffic:**
  - Fixed `AirTrafficPlanner.SeedAroundSpawn` Pass-2 training airfield seeding reading an
    uninitialized `double.NaN` slot in `nearbyGroundZ` instead of sampling via
    `SampleGroundZ(slot)` (and clamped non-finite elevations to `0.0`). Previously, when a
    Pass-2 training aircraft entered the 25 km Tier-0 bubble in `--globe` mode, a `NaN`
    elevator command turned its position to `NaN` and threw `GlobeGeodesy` exceptions every
    tick — freezing flight, camera updates, and OpenTrack head tracking while flooding
    `godot.log`.
- **Fixed headless async GLB preload race on Godot 4.7.2 Dummy renderer:**
  - Skipped background `RequestAsyncPreload` and air-traffic async prewarm when running
    headless (`DisplayServer.GetName() == "headless"`), preventing thread races on
    `RendererDummy::MeshStorage`.
- **Added regression coverage:** finite-value seeding tests (including Athens) and Pass-2
  training pilot/simulator tests in `AirTrafficTests.cs`.

---

## What's New in 1.3.0 (since 1.2.0)

- **Physical atmosphere, dynamic weather, precipitation & flight physics**
  (Specs 0075–0077, 0083–0087):
  - Added physical atmosphere, haze, exposure, sunlight-only direct shadows, and
    composed ground surfaces with generated fields and town ground plans.
  - Upgraded volumetric clouds with multi-layer cloud shapes, in-cloud and under-cloud
    lighting and shadows, evolving synoptic weather situations, and sculpted storm towers
    with turrets, waist, and anvil structure.
  - Added full precipitation and atmospheric optics: rain, snow, sleet, hail, lightning,
    snow lines, valley fog, persistent wet and snowy ground memory, wind-sheared canopy
    rain droplets, sun pillars, ice-cloud halos, and glories — plus rain/snow visibility
    occlusion for AI pilots.
  - Added weather flight effects including convective vertical air, airframe icing, and
    wet/icy runway grip.
- **Aerial building detail & regional European architectural kits**
  (Spec 0078 / ADR-0043):
  - Added 8 regional architectural kits and 12 metric-calibrated PBR facade and roof
    slices, a two-tier L0a near building kit, terrace clustering, extruded roofs with
    monitors, reflective windows, and rooftop furniture.
- **Daylight muzzle flashes, caliber tracers, historical belts & fleet gun alignment**
  (ADR-0045, Specs 0091–0093):
  - Aligned fixed-gun muzzles across 19 aircraft and bomber turret pivots, barrel
    metadata, and arcs across 12 aircraft (including shifting P-51D-25 and Spitfire
    Mk XIV wing gun ports outboard of propeller arcs) backed by the `check_gun_placement`
    CI gate.
  - Added a drag-compensated convergence solver, calibrated historical ammunition belts
    (`ammunition.json`) with incendiary rounds and `.303` velocity, gunner quadratic
    drag/wind/lead/belt parity, and explicit payload-typed `ProjectileImpactEvent`.
  - Added airflow-sheared daylight and night muzzle flashes, cordite smoke puffs,
    caliber-proportional single-ribbon tracers with sun-lit smoke trails, 5-mode
    payload-typed ballistic impacts, Zerleger airburst puffs, and flat/globe multiplayer
    weapon FX parity.
- **Mouse control for bombsights & defensive gunners** (Spec 0090):
  - Added mouse aiming and control for optical bombsights and bomber defensive machine
    gunner stations.
- **Startup load-time & GPU frame-time optimizations** (Spec 0089 / ADR-0044):
  - Accelerated simulator startup and tuned Ultra GPU budgets, while eliminating
    per-frame ground-contact closures and ambient-traffic frame stalls.
- **Automated Windows & Linux installers:**
  - Updated `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` to `v1.3.1`,
    preserving existing `packs/*.pck` across upgrades and preserving player settings and
    replays on uninstall by default.

---

## Installation (Automated Setup & Modular World Packs — ADR-0028)

> **Upgrading from `v1.0.x` / `v1.1.0` / `v1.2.0` / `v1.3.0`?** World pack release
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
  1. Extract `iron-skies-1.3.1-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (~31.6 GiB download, ~37.0 GiB installed in `packs/`,
     SHA-256 verified and resumable; skip if copying an existing `packs/` folder).
  3. Launch with `./iron-skies.sh`.
- **Windows desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.3.1-windows-x86_64.zip`.
  2. Double-click `install-world-packs.cmd` (or run `install-world-packs.ps1` — built-in
     PowerShell/.NET, zero extra installs needed; skip if copying an existing `packs/`).
  3. Launch with `iron-skies.cmd`.
- **Linux dedicated server (full Europe & North Africa collision/sim world):**
  1. Extract `iron-skies-1.3.1-server-linux-x86_64.tar.gz`.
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
  manifest checks for `1.3.1`, and 10,000-step deterministic simulation soak)
- `dotnet test tools/installer/IronSkies.Installer.Tests -c Release` and
  `python3 -m unittest tests/python/test_linux_installer.py`
- Exported Minimal binary smoke verification (`build/minimal/linux/iron-skies.sh --headless -- --takeoff-test`
  and `build/minimal/server/iron-skies-server.sh --headless -- --server --port 7819`)
