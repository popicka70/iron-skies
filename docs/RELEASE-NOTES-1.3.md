# Iron Skies 1.3 Release Notes

**Version:** `1.3.2` (`v1.3.2`, 2026-12-26)

Iron Skies is a free, open-code WW2 combat flight simulator for Linux (x86-64) and
Windows (x86-64), built on Godot 4.7 and .NET 10.

---

## What's New in 1.3.2 (since 1.3.1)

> **Multiplayer: server and all players need 1.3.2.** The weather protocol changed, so 1.3.1
> and 1.3.2 cannot play together. World packs are unchanged: no new world download.

- **14 new aircraft (33 -> 47):** La-5FN, La-7, Yak-1, Yak-3, Yak-9D, P-39Q-15 Airacobra,
  I-16 Type 24, Il-2M3, Pe-2FT, Tu-2S, Il-4, Po-2, Ju 87 D-5 and Hs 129 B-2, with Soviet
  weapons, ordnance and cockpits (Specs 0115, 0118).
- **Crew and gunner stations** in 14 multi-crew aircraft, with open views from the turrets
  and gun positions of the bombers (Specs 0095-0108, 0119).
- **Multiplayer:**
  - *Join Server* finds out by itself whether a server runs the flat map or `--globe`, and
    says so when a server does not answer.
  - One script sets up a dedicated server on an Ubuntu VPS, in an unprivileged container:
    [dedicated-server.md](https://github.com/popicka70/iron-skies/blob/main/docs/dedicated-server.md).
- **Weather:** 96 monthly weather presets (was 36), and every preset can vary and develop
  during the flight (Spec 0117).
- **Single player:** the launcher keeps all mission settings and adds bandits, allies and
  starting altitude (Spec 0116).
- **Aircraft:** reworked German fighters (Bf 109, Fw 190, Bf 110, Me 262, Me 163, Ho 229),
  closed see-through skin on the fleet, new Spitfire gunsights, and hit volumes that lie on
  the drawn model of every aircraft (Specs 0119-0122).
- **Smoother flight:** fewer long frames while aircraft load and in air traffic, fewer
  memory allocations, compressed aircraft textures and a local mesh cache (Specs 0094,
  0109, 0111, 0112, 0114).
- **New ground vehicles, trains, airfield equipment and anti-aircraft guns** (Spec 0113).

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
  - Updated `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` to `v1.3.2`,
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
  1. Extract `iron-skies-1.3.2-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (~31.6 GiB download, ~37.0 GiB installed in `packs/`,
     SHA-256 verified and resumable; skip if copying an existing `packs/` folder).
  3. Launch with `./iron-skies.sh`.
- **Windows desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.3.2-windows-x86_64.zip`.
  2. Double-click `install-world-packs.cmd` (or run `install-world-packs.ps1` — built-in
     PowerShell/.NET, zero extra installs needed; skip if copying an existing `packs/`).
  3. Launch with `iron-skies.cmd`.
- **Linux dedicated server (full Europe & North Africa collision/sim world):**
  1. Extract `iron-skies-1.3.2-server-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (auto-selects `--profile server`: 16 sim packs,
     ~18.2 GiB download, skipping client-only visual packs).
  3. Start with `./iron-skies-server.sh --headless -- --server --port 7777`.

*(Pass `--no-packs` to launch Normandy-only, or `--packs-dir <path>` to mount packs from a
shared directory.)*

---

## Verification & Smoke Gates

- `./tools/run_gates.sh` (full 15-check release gate: `build`, `unittest`, `python`,
  `licenses`, `docs`, `sizes`, `takeoffs`, `mission`, `formation`, `strike`, `gunner`,
  `destruction`, `net`, `alloc`, `timing`)
- `./tools/diagnostics_smoke_test.sh` (offline diagnostic bundle scrubbing, local HTTP
  manifest checks for `1.3.2`, and 10,000-step deterministic simulation soak)
- `dotnet test tools/installer/IronSkies.Installer.Tests -c Release` and
  `python3 -m unittest tests/python/test_linux_installer.py`
- Exported Minimal binary smoke verification (`build/minimal/linux/iron-skies.sh --headless -- --takeoff-test`
  and `build/minimal/server/iron-skies-server.sh --headless -- --server --port 7819`)
