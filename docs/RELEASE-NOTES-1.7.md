# Iron Skies 1.7 Release Notes

**Version:** `1.7.1` (`v1.7.1`, 2026-12-31)

Iron Skies is a free, open-code WW2 combat flight simulator for Linux (x86-64) and
Windows (x86-64), built on Godot 4.7 and .NET 10.

---

## What's New in 1.7.1 (since 1.7.0)

> **World packs (`world-pck-2026.12.19`) are unchanged** — existing players keep their
> `packs/*.pck` directory untouched and only need to update the thin base binary (zero
> ~32 GiB terrain re-download).
>
> **Multiplayer protocol compatibility:** `WeatherNetProtocol.Version` (`9`),
> `GlobeNetProtocol.Version` (`1`), `DestructionNetProtocol.ProtocolVersion` (`1`),
> `DamageExtNetProtocol`, and `AaaNetProtocol` wire formats are unchanged from `1.7.0`;
> `1.7.1` clients and servers remain 100% wire-compatible with `1.7.0`.

- **Readable Daylight Cockpit Aiming Tracers Across All Calibers (PR #252):**
  - **Sustained daylight aiming streaks (`7.7–37 mm`):** Fixed daylight gunfire tracers
    collapsing into faint 1–2 px specks beyond ~150 m when viewed from the cockpit.
    `TracerVisualModel` now raises retinal-persistence streak exposure (`0.024 → 0.042 s`,
    clamped behind the muzzle), strengthens 1080p-normalized pixel floors (`2.25–5.08 px`
    day / `2.36–5.32 px` night) and HDR drive (`3.60–6.75×`) with deepened AgX-safe
    national pyrotechnic primaries (`Red`, `YellowWhite`, `Orange`, `Green`,
    `RedHeadlight`), and lengthens daylight pyrotechnic smoke trails (`0.18–0.42 s`) while
    preserving strict monotonic caliber separation and muted `DimGlimmspur` night embers.
  - **Optical streak & smoke shader overhaul (`tracer_streak.gdshader`, `tracer_smoke.gdshader`):**
    Softens far distance taper to `220–900 m` (`1.0 → 0.68`) with a pinpoint incandescent
    filament (`1.36×`) inside a vividly saturated chromatic glow (`0.82×`, zero hard cutout
    edge) and balanced cockpit boreline elongation. Smoke trails add matching distance taper
    (`200–900 m`), slender `0.58×` pixel scaling, and dual sunlit/shaded contrast shading so
    daylight trajectories remain readable against both bright clouds/haze and dark terrain
    while vanishing naturally at night.
  - **Regression coverage:** Added `DaylightCockpitAimingReadability_RetainsNonSubpixelCoreAndSmokeAtCombatRange`
    in `TracerVisualModelTests.cs` and verified visually across `spitfire-mk9`,
    `hurricane-mk2b`, `p51d-25`, `bf109-g6`, `bf109-k4` (30 mm), and `bf110-g4` (*Glimmspur*).
- **Automated Windows & Linux installers:**
  - Updated `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` to `v1.7.1`.

---

## Previously in 1.7.0 (since 1.6.1)

> **World packs (`world-pck-2026.12.19`) are unchanged** — existing players keep their
> `packs/*.pck` directory untouched and only need to update the thin base binary (zero
> ~32 GiB terrain re-download; new alpine rock lithology PBR assets are bundled directly
> in the Minimal base package).
>
> **Multiplayer protocol compatibility:** `WeatherNetProtocol.Version` (`9`),
> `GlobeNetProtocol.Version` (`1`), and `DestructionNetProtocol.ProtocolVersion` (`1`) are
> unchanged, while `1.7.0` adds extended combat-damage and ballistic AAA replication packets
> (`TypeAirframeDamageExt = 56`, `TypeInputSystems = 57`, `TypeAaaBallisticEvent = 58`)
> plus Online Ops fuel/CG/RPM reconciliation fixes — **servers and players should update
> to `1.7.0` together** for full damage, fire, AAA, and online pitch-stability parity.

- **Damage-Coupled Flight Model, Fires & Multi-System Airframe Failures (ADR-0068, Specs 0156–0160; PRs #220, #222, #224, #226, #227, #229):**
  - **Damage-coupled aerodynamics & mass properties (Spec 0156):** Battle damage alters
    asymmetric wing/tail lift, parasite and induced drag, center of gravity, and inertia
    tensors in the deterministic 6-DOF solver while leaving intact flight bit-identical.
  - **Control linkages, structural fatigue & flutter (Spec 0157):** Severed/jammed control
    runs, progressive G-load fatigue on weakened spars, and high-speed aeroelastic flutter.
  - **Fluid leaks, engine thermals & delayed seizure (Spec 0158):** Finite per-tank fuel
    drains, oil and coolant leak dynamics, thermal escalation, and progressive engine wear
    to seizure (throttling back slows damage).
  - **Multi-zone fires, burn-through & countermeasures (Spec 0159):** Independent engine,
    wing-root, and fuselage fire zones that progress toward structural burn-through and
    respond to fuel shutoff, extinguishers, and high-speed dive blowout.
  - **Multiplayer damage sync, OBB blast shrapnel, VFX, audio & AI (Spec 0160):** Compact
    extended damage/systems wire sync (`DamageExtNetProtocol`), rotated 32-part OBB blast
    shrapnel, cockpit smoke/damage audio-visual cues, AI emergency/fire response, and a
    fleet-wide damage-data CI gate.
- **Authentic Procedural WW2 AAA, Historical Nationality & Major Target Destruction (ADR-0069, Specs 0161–0164, 0168; PRs #221, #230–#232, #234, #240–#242):**
  - **True 3-DOF AAA ballistics, fuzes & fire control (Specs 0161–0163):** Real physical
    shell trajectories with atmospheric drag and climb times, timed/mechanical/proximity
    fuzes, heavy-AAA fire-control directors with traverse/elevation limits and zenith dead
    cones, plus light/medium AAA human tracking lag, slant-range estimation error, tracer
    walk-in, and mobile mounts.
  - **AAA visuals, acoustics, MP parity, evasion & balance (Spec 0164, PR #240):**
    Synchronized multiplayer ballistic AAA events (`TypeAaaBallisticEvent = 58`), expanded
    Soviet/USN gun catalogs, airfield defense rings, aperiodic bomber flak-evasion AI,
    eliminated dense-city AAA/battle-damage stutters, and historically balanced light-AAA
    accuracy and caliber lethality.
  - **Historical WW2 aircraft nationality (PR #242):** Aircraft keep their historical WW2
    side (`AircraftFactionResolver`) for AAA, opponents, and neutral traffic.
  - **Major target destruction & developing 60 km plumes (Spec 0168, PR #241):** Strategic
    target destruction with wind-advected smoke plumes visible up to 60 km, fuel trains, and
    single-player/multiplayer ammunition depots.
- **Photorealistic Rocky Mountains & Natural Water Surface (ADR-0070, Specs 0165–0167; PRs #225, #228, #246):**
  - **5-lithology rocky mountains overhaul (ADR-0070 / Specs 0165–0167):** Added regional
    mountain geology (`mountain_lithology.json`) and dedicated cliff and scree albedo/normal
    PBR textures across European and Mediterranean alpine ranges.
  - **Organic, non-repeating water surfaces (PR #246):** Rebuilt sea, lake, and river
    shaders (`water_plane.gdshader`, `river.gdshader`) to remove tiled wave repetition.
- **Dual-Size Military Navigation Map, Mouse-Pointer UI & Unambiguous Online Radio (ADR-0071, Specs 0170–0172; PR #243):**
  - **Mouse-pointer UI mode & weapon safety (Spec 0170):** Left-click (`LMB`) never fires
    weapons outside active defensive Gunner stations; `LMB` drives clickable UI (maps,
    legend, bombsight, crew schematic) while `RMB` drag handles camera look/orbit.
  - **Dual-size military topographic map & `?` legend (Spec 0171):** Compact kneeboard (`M`)
    and Large topographic map (`Shift+M`) featuring relief shading, contours, spot heights,
    rivers, railways, roads, regional towns/battlefields (`nav_gazetteer.json`), labeled
    online sectors, hover descriptions, and a clickable Pictogram Legend across 29 locales.
  - **Unambiguous online GCI radio (Spec 0172):** Clearly separates steer heading and clock
    position, distance, metric and relative altitude, enemy travel heading, and named map
    sectors (with zero live enemy GPS markers).
- **Online Multiplayer Stability, Frame Pacing & Memory Optimization (Spec 0173; PRs #218, #236, #239, #244, #245, #247, #249, #250):**
  - Eliminated online pitch oscillation by synchronizing Online Ops fuel/CG, RPM, and
    reconciliation state (PR #250), removed `--globe` cockpit fore-aft pumping and pose
    hitches (PR #236), and replaced stop-start remote aircraft and air-traffic motion with
    velocity-guided interpolation (PR #239).
  - Fixed online sortie stability with real WW2 air-traffic visual archetypes, idle
    operation-clock pausing, bounded `NetStepClock` accumulation, and `--globe` elevation
    alignment (PR #244).
  - Cut in-flight GC pauses and structure-mesh memory overhead, eliminated join hitches when
    a new aircraft type appears (PR #247), deferred `SlicedTexture` GPU retirement until
    unbound (PR #249), and resolved client/server frame-pacing bottlenecks (PRs #218, #245).
- **Fleet Aircraft, Cockpit & Controls Polish (PRs #219, #223, #233, #235, #237, #238):**
  - Calibrated flap hinges across all 47 aircraft with a CI flap gate, fixed the Mosquito
    flap cutout (PR #235), and fixed Spitfire Mk IX/XIV split-flap bleed-through plus
    P-47D-25 rear fuselage cross-section (PR #219).
  - Animated propellers and extended `PropDisc` across LOD1/LOD2 for all 47 aircraft
    (PR #238).
  - Rebuilt Bf 109 F-2/G-6/K-4 trim and flap handwheels concentrically on one shaft
    (PR #233) and shifted the P-51D-25 pilot eye 10.5 cm aft to the seated headrest/canopy
    apex (PR #223).
  - Reduced keyboard and digital HOTAS trim slew rate to 1/3 (`0.2/s`) across SP and MP for
    fine pitch/roll/yaw trimming (PR #237).
- **Automated Windows & Linux installers:**
  - Updated `IronSkies-Setup-win-x64.exe` and `iron-skies-setup-linux.sh` to `v1.7.0`.

---

## Installation (Automated Setup & Modular World Packs — ADR-0028)

> **Upgrading from `v1.0.x`–`v1.7.0`?** World pack release **`world-pck-2026.12.19` is
> unchanged**. Existing players keep their `packs/*.pck` directory untouched and only need
> to update the thin base binary (no ~32 GiB world re-download).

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
  1. Extract `iron-skies-1.7.1-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (~31.6 GiB download, ~37.0 GiB installed in `packs/`,
     SHA-256 verified and resumable; skip if copying an existing `packs/` folder).
  3. Launch with `./iron-skies.sh`.
- **Windows desktop (full Europe & North Africa):**
  1. Extract `iron-skies-1.7.1-windows-x86_64.zip`.
  2. Double-click `install-world-packs.cmd` (or run `install-world-packs.ps1` — built-in
     PowerShell/.NET, zero extra installs needed; skip if copying an existing `packs/`).
  3. Launch with `iron-skies.cmd`.
- **Linux dedicated server (full Europe & North Africa collision/sim world):**
  1. Extract `iron-skies-1.7.1-server-linux-x86_64.tar.gz`.
  2. Run `./install-world-packs.sh` (auto-selects `--profile server`: 16 sim packs,
     ~18.2 GiB download, skipping client-only visual packs).
  3. Start with `./iron-skies-server.sh --headless -- --server --port 7777` (see
     [`docs/dedicated-server.md`](dedicated-server.md) for `--globe`, OIDC, and online
     operation playlist options).

*(Pass `--no-packs` to launch Normandy-only, or `--packs-dir <path>` to mount packs from a
shared directory.)*

---

## Verification & Smoke Gates

- `./tools/run_gates.sh` (full 15-check release gate: `build`, `unittest` + `timing`
  — **5,377** `.NET` `IronSkies.FlightModel.Tests` passing, `python` — **1,110** Python
  unit tests plus fleet gun-placement, side-profile, crew-station, station-arc &
  damage-data gates, `licenses`, `docs`, `sizes`, `takeoffs`, `mission`, `formation`,
  `strike`, `gunner`, `destruction`, `net`, `alloc`)
- `./tools/diagnostics_smoke_test.sh` (offline diagnostic bundle scrubbing, local HTTP
  manifest checks for `1.7.1`, and 10,000-step deterministic simulation soak)
- `dotnet test tools/installer/IronSkies.Installer.Tests -c Release` (**14** `.NET`
  installer tests; **5,391** `.NET` tests total) and
  `python3 -m unittest tests/python/test_linux_installer.py` (**4** Linux installer tests)
- `python3 tools/gen_export_presets.py --check`, `python3 tools/check_docs.py`,
  `python3 tools/check_licenses.py`, `python3 tools/check_file_sizes.py`, and
  `python3 tools/check_gun_placement.py`
- Exported Minimal binary smoke verification (`build/minimal/linux/iron-skies.sh --headless -- --takeoff-test`,
  `build/minimal/server/iron-skies-server.sh --headless -- --server --port 7819`, and
  packaged client-to-globe-server join verification)
