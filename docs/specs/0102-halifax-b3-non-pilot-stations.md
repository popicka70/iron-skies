# Spec 0102: Handley Page Halifax B Mk III Non-Pilot Crew Stations & Turrets

- **Status:** done
- **Updated:** 2026-12-25
- **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md), [ADR-0053](../adr/0053-halifax-b3-non-pilot-stations.md), [Spec 0095](0095-non-pilot-crew-stations-core.md), [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md), [Spec 0090](0090-mouse-bombsight-and-gunners.md), [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md), [ADR-0009](../adr/0009-aircraft-visual-review-loop.md), [ADR-0015](../adr/0015-open-code-protected-assets.md)

## Goal

Deliver historically accurate, fully playable, first-person 3D non-pilot crew stations for **Handley Page Halifax B Mk III (`halifax-b3`, `LV907` NP-F, H2S belly radome, 1944)** under [Spec 0095](0095-non-pilot-crew-stations-core.md) and [ADR-0053](../adr/0053-halifax-b3-non-pilot-stations.md):

1. Fix critical ammunition, pan-drum reload, arc, slew, and interrupter discrepancies in [gunners.json](../../game/assets/aircraft/halifax-b3/gunners.json): **97-round top circular pan drum** reloads on the flexible `.303 Vickers K` nose gun (`4` pans = `388` rounds), **`600 rpg`** (`2,400` total) on the Boulton Paul Type A Mk VIII quad dorsal turret (fixing `290 rpg`), and **`2,500 rpg`** (`10,000` total) with ±90° traverse on the Boulton Paul Type E quad tail turret (fixing the `425 rpg` 4× division bug). Confirm omission of any ventral mount due to the H2S radome.
2. Wire the 7-man Halifax crew roster into `CrewManifest` (5 playable stations: `pilot`, `bombardier`, `nose`, `dorsal`, `tail`) with dual-role `bomb_aimer` linkage inside the Series IA blown Perspex nose cone and airborne Spec 0069 straight-and-level `FlightAssist` handoff when leaving the pilot seat.
3. Build `halifax-b3_stations.glb` (shared blown Perspex nose compartment + Boulton Paul Type A Mk VIII dorsal + Boulton Paul Type E tail) and refactor [build_halifax_b3.py](../../tools/blender/build_halifax_b3.py) exterior turrets/nose gun into animated contract nodes so all 4 non-pilot views are authentic, unobstructed, and free of 2D HUD crosshairs or pilot engine gauges.

## Current State

- **Data (`game/assets/aircraft/halifax-b3/gunners.json` & `bombing.json`):**
  - `nose` (`pivot: [7.64, 0.0, 0.25]`, `len: 0.55`, 1× `.303 Vickers K`, `950 rpm`): `ammo: 300` modeled as a continuous belt (**missing 97-round circular pan drum reload**), `azimuth: [-33, 33]`, `elevation: [-28, 22]`, `traverse/elevationRate: 60/55`, `powered: false`.
  - `dorsal` (`pivot: [-3.25, 0.0, -1.48]`, `len: 0.81`, `lat: [-0.39, -0.31, 0.31, 0.39]`, 4× `.303 Browning`, `1150 rpm`): **`ammo: 290` massively under-loaded** vs `600 rpg`, `elevation: [7, 75]` tight vs `[0, 84]`, `traverse/elevationRate: 48/40` slightly fast vs `35/35`; has twin-fin cones `[-0.852, ±0.501, -0.15]` `9°` (**missing forward cockpit greenhouse/propeller cutout & fuselage down-cone**).
  - `tail` (`pivot: [-12.92, 0.0, -0.45]`, `len: 0.70`, `lat: [-0.37, -0.30, 0.30, 0.37]`, 4× `.303 Browning`, `1150 rpm`): **`ammo: 425` 4× division bug** vs `2,500 rpg` standard (`10,000` total), `azimuth: [116, 244]` narrow vs `[90, 270]`, `elevation: [-38, 48]` narrow vs `[-45, 60]`, `traverse/elevationRate: 48/43` vs `35/35`, `occlusion: []`.
  - `bombing.json`: Prone `RafMk14`, `VirtualPilotPdi`, `eyeBody: [7.45, 0.0, 0.42]`, `opticalFlatBody: [7.77, 0.0, 0.84]`, `isGlazedNose: true`, `hasExteriorCutout: true`.
- **Visuals & 3D Assets (`halifax-b3_lod0.glb` = `12,177 KB`, `halifax-b3_cockpit.glb` = `9,806 KB`):**
  - Exterior turrets and Vickers K nose gun are static merged geometry (`doubleSided=False`) with solid backing blocks (`NoseRearBulkhead`, `DorsalTurretCradle`, `TailTurretCradle`) and dummy heads (`DorsalGunnerHead`, `TailGunnerHead`) `0.06–0.26 m` from each pivot.
  - `GunnerCameraRig` floats the camera `+1.86 m` ahead of `nose`, `+0.92 m` above `dorsal`, and `+2.31 m` behind `tail` into empty sky/ocean with 0 visible guns/turrets and a 2D yellow crosshair.
  - Live Bombardier capture shows a floating brown slab, an opaque black block, and a clipped primitive torus from `BombardierCameraRig.BuildNoseFrameNode()`.
  - Pilot `ENGINES ×4` gauges and pilot key-legend bar remain visible in gunner and bombardier modes.

## Requirements & Constraints

- **Core dependency:** Depends on [Spec 0095](0095-non-pilot-crew-stations-core.md) (`CrewManifest`, `FlightAssist` `AutoCrewHandoff`, `GunnerSystem.AmmoHeat.cs` magazine/pan reload state machine, `GunnerSystem.Kinematics.cs` manual slipstream/G drag & electro-hydraulic inertia, `CockpitRigidView` interior camera & `RMB` ADS, `AircraftVisual.SetActiveCrewStation`, and `tools/blender/gunner_station_kit.py`).
- **Determinism & zero allocation:** Pan-drum reload timers, manual slipstream drag, electro-hydraulic inertia, and interrupter cones run deterministically with zero heap allocations in `IronSkies.FlightModel`.
- **Autopilot discipline:** Entering `bombardier`, `nose`, `dorsal`, or `tail` while airborne (`!OnGround && SpeedMs >= 20 m/s`) auto-engages pure Spec 0069 straight-and-level `FlightAssist` (`AutoCrewHandoff`) unless `BombingAutopilot` or manual `FlightAssist` is already active.
- **File size & licensing:** C# edits stay within `tools/check_file_sizes.py`. `tools/blender/build_halifax_b3_stations.py`, `tools/blender/build_halifax_b3.py`, and exported `.glb` assets are project-original art governed by `LICENSE-ASSETS.md` ([ADR-0015](../adr/0015-open-code-protected-assets.md)); never commit or link `reference-photos/`.
- **Package size budget:** `halifax-b3_stations.glb` target **`<= 4.5 MB`** (sharing turret/weapon kit materials); `halifax-b3_lod0.glb` split delta `< 2%`.
- **User settings & locks:** Wrap Blender builds in `flock /tmp/iron-skies-blender.lock` and GPU captures in `flock /tmp/iron-skies-gpu.lock` with isolated `XDG_DATA_HOME`.

## Target Configuration & Asset Deliverables

### 1. Target `CrewManifest` (`halifax-b3`)

| Order | Station ID | Kind | `CrewMemberId` | `RequiresLeavingPilotSeat` | Linked Mount | Planform Norm Pos `(x, y)` |
|---|---|---|---|---|---|---|
| 1 | `pilot` | `Pilot` | `pilot` | `false` | — | `(0.45, 0.24)` |
| 2 | `bombardier` | `Bombardier` | `bomb_aimer` | `true` | — (Mk XIV) | `(0.50, 0.08)` |
| 3 | `nose` | `Gunner` | `bomb_aimer` | `true` | `0` (`nose`, Vickers K) | `(0.50, 0.03)` |
| 4 | `dorsal` | `Gunner` | `mid_upper_gunner` | `true` | `1` (`dorsal`, BP Type A) | `(0.50, 0.54)` |
| 5 | `tail` | `Gunner` | `rear_gunner` | `true` | `2` (`tail`, BP Type E) | `(0.50, 0.97)` |

### 2. Target `game/assets/aircraft/halifax-b3/gunners.json` Parameters

| Mount | Pivot (Body m) | Weapon / Barrels / Len / Lat (m) | RPM | Ammo (`rpg`) / Feed & Reload | Azimuth / Elev (deg) | Slew Az/El (°/s) | `computingSight` | Occlusion / Interrupter Cones |
|---|---|---|---|---|---|---|---|---|
| `nose` | `[7.64, 0.0, 0.25]` | 1× `.303 Vickers K`, `0.55`, `[0.0]` | `950` | **`97`-rd circular top pan drum**, `3` reserve pans (`388` total), **`4.5 s` reload** (`Shift+R` / empty) | `[-35, 35]` / `[-30, 25]` | `50` / `45` (manual, slipstream/G drag) | `false` (ring-and-bead / Norman vane) | Perspex aperture rim stops |
| `dorsal` | `[-3.25, 0.0, -1.48]` | 4× `.303 Browning Mk II`, `0.81`, `[-0.39, -0.31, 0.31, 0.39]` | `1150` | **`600`** (`2,400` total, belt, internal turret base bins) | `[-180, 180]` / `[0, 84]` | `35` / `35` (electro-hydraulic) | `false` (Mk II/III reflector) | Twin D-fins `[-0.852, ±0.501, -0.15]` `9°`; Forward cockpit/propellers `[1.000, 0.0, -0.009]` `12°`; Down fuselage `[0, 0, 1]` `55°` |
| `tail` | `[-12.92, 0.0, -0.45]` | 4× `.303 Browning Mk II`, `0.70`, `[-0.37, -0.30, 0.30, 0.37]` | `1150` | **`2500`** (`10,000` total, belt, fwd port-fuselage boxes + feed assisters) | `[90, 270]` / `[-45, 60]` | `35` / `35` (creep `0.25`) | `false` (Mk III reflector) | Forward-outboard tailplane/rudder edge cutouts (`dir=[0.18, ±0.98, 0.04]`, `halfAngle=12°`) |

### 3. 3D Asset & Contract Node Deliverables

- **Interior builder (new):** `tools/blender/build_halifax_b3_stations.py` -> exports `game/assets/aircraft/halifax-b3/model/halifax-b3_stations.glb` (canonical [Spec 0095](0095-non-pilot-crew-stations-core.md) hierarchy, shaded with `cockpit_rigid.gdshaderinc`):
  - `Station_nose_Root` & `Station_bombardier_Root` (shared Series IA blown Perspex nose compartment): Frameless-style moulded Perspex nose cone with slim structural rim collar and flat lower optical aiming panel; `.303 Vickers K` receiver in ball-socket mount (`TurretYaw_nose` -> `TurretPitch_nose`) with animated **`MagazineDrum_nose`** & `ChargingHandle_nose` (flat 97-round top circular pan that rotates while firing and lifts/swaps during the 4.5 s reload), `BarrelRecoil_nose_0`, spade grip, canvas spent-case bag, spare pan rack stowed on sidewall, and 3D **ring-and-bead / Norman vane** iron sight (`EyeTrack_nose`, `EyeAds_nose`); below and aft, prone mattress, intercom cable, and detailed 3D **RAF Mk XIV** vector bombsight aligned to `EyeTrack_bombardier` (`[7.45, 0.0, 0.42]`) and `opticalFlatBody = [7.77, 0.0, 0.84]`.
  - `Station_dorsal_Root`: **Boulton Paul Type A Mk VIII** low-profile bulbous multi-frame Perspex cupola (`TurretYaw_dorsal` -> `TurretPitch_dorsal`); 4 tightly banked `.303 Browning` breeches (2 L, 2 R) with `BarrelRecoil_dorsal_0..3`; turret base ammo bins & canvas case chutes; central **Boulton Paul single-column electro-hydraulic control handle** with 4-gun electric trigger; centered 3D **Mk II / Mk III** reflector sight (`SightCombiner_dorsal`, `EyeTrack_dorsal`, `EyeAds_dorsal`).
  - `Station_tail_Root`: **Boulton Paul Type E Mk II/III** framed rear Perspex cupola (`TurretYaw_tail` -> `TurretPitch_tail`) behind twin sliding access doors; frontal steel armour plate & armoured seatback; clear night-vision viewing slot; 4× `.303 Browning` breeches in outboard pairs with `BarrelRecoil_tail_0..3`; port-fuselage ammo feed chutes; Boulton Paul control column and table-mounted **Mk III** 3D reflector sight on adjustable arm (`SightCombiner_tail`, `EyeTrack_tail`, `EyeAds_tail`).
- **Exterior refactor (`tools/blender/build_halifax_b3.py` -> `halifax-b3_lod0/1/2.glb`):**
  - Export animated contract nodes `ExteriorTurretYaw_nose`/`ExteriorTurretPitch_nose`, `ExteriorTurretYaw_dorsal`/`ExteriorTurretPitch_dorsal`, and `ExteriorTurretYaw_tail`/`ExteriorTurretPitch_tail`.
  - Tag `ExteriorHideCap_*` groups (`ExteriorHideCap_nose` & `ExteriorHideCap_bombardier`: `PerspexNose` inner dummy/bulkhead `NoseRearBulkhead` & static nose gun; `ExteriorHideCap_dorsal`: `DorsalTurret`, `DorsalTurretCradle`, `DorsalGunnerHead`; `ExteriorHideCap_tail`: `TailTurret`, `TailTurretCradle`, `TailGunnerHead`, `TailTurretBulkhead`) so `AircraftVisual.SetActiveCrewStation(...)` hides only the occupied exterior shell while preserving wings, 4 Hercules radials, astrodome, H2S belly radome, and twin D-shaped vertical fins.

## Plan

1. [x] **Update `halifax-b3` data configs:** Update [gunners.json](../../game/assets/aircraft/halifax-b3/gunners.json) (and optional `crew.json` for `bombardier` `crewMemberId`/`planformNormPos`) with 97-round pan-drum metadata (`feedKind: "drum"`, `magazineCapacity: 97`, `reserveMagazines: 3`, `reloadDurationSec: 4.5`, `sightKind: "RingAndBead"`) on `nose`, `600 rpg` + `[0, 84]` + `sightKind: "ReflectorFixed"` + forward cockpit/down cutouts on `dorsal`, `2500 rpg` + `[90, 270]` / `[-45, 60]` + `35°/s` slew on `tail`, `computingSight: false` across all mounts, and dual-role `crewMemberId: "bomb_aimer"` metadata.
2. [x] **Refactor exterior `build_halifax_b3.py` into animated contract nodes:** Split exterior `ExteriorTurretYaw_*`/`ExteriorTurretPitch_*` for `nose`, `dorsal`, and `tail` matching `gunners.json` pivots, tag `ExteriorHideCap_*` groups, rebuild `halifax-b3_lod0/1/2.glb` under `flock /tmp/iron-skies-blender.lock`, and confirm `check_gun_placement.py` alignment (`<= 5 cm`).
3. [x] **Author `tools/blender/build_halifax_b3_stations.py` & export `halifax-b3_stations.glb`:** Build the shared Series IA blown Perspex nose compartment (Vickers K with animated 97-rd `MagazineDrum_nose` + prone Mk XIV bombardier), Boulton Paul Type A Mk VIII dorsal cupola, and Boulton Paul Type E tail turret via `tools/blender/gunner_station_kit.py`, keeping output `<= 4.5 MB`.
4. [x] **Wire `halifax-b3` station datums, pan-drum reload animation & `AircraftVisual` hiding:** Bind `EyeTrack_*`/`EyeAds_*`, `SightCombiner_*`, `MagazineDrum_nose` rotation/reload swap animation, `BarrelRecoil_*`, `ExteriorHideCap_*`, dual-role `bomb_aimer` AI stand-down, and Spec 0069 `AutoCrewHandoff`.
5. [x] **Reimport, capture & visual sign-off:** Run mandatory Godot headless reimport, revert stray `.import`/`default_bus_layout.tres` diffs, capture live screenshots of all 4 non-pilot stations (default + `RMB` ADS + Vickers K reload + prone bombardier + exterior animated turrets) under isolated `XDG_DATA_HOME` + `flock /tmp/iron-skies-gpu.lock`, and confirm zero clipping, zero brown slab/black block artifacts, zero 2D HUD crosshairs, and zero pilot gauge clutter.
6. [x] **Run required verification gates & update docs/wiki:** Verify `halifax-b3_stations.glb` package size, run `check_gun_placement.py`, `check_crew_stations.py`, `dotnet test`, `check_file_sizes.py`, `check_licenses.py`, `check_docs.py`, and `tools/run_gates.sh --changed origin/main`.

## Acceptance & Verification

- **Unit & placement gates:**
  ```bash
  python3 tools/check_gun_placement.py
  python3 tools/check_crew_stations.py
  dotnet test tests/IronSkies.FlightModel.Tests -c Release
  dotnet build game/IronSkies.Game.csproj
  python3 tools/check_file_sizes.py
  python3 tools/check_licenses.py
  python3 tools/check_docs.py
  ```
- **Data & physics assertions (automated tests in `IronSkies.FlightModel.Tests`):**
  - `halifax-b3` `CrewManifest` exposes 5 playable stations (`pilot`, `bombardier`, `nose`, `dorsal`, `tail`), zero ventral station, `RequiresLeavingPilotSeat == true` on all 4 non-pilot stations, and `bombardier` + `nose` linked via `CrewMemberId == "bomb_aimer"`.
  - `nose` fires `97` rounds from its pan drum, blocks fire during the `4.5 s` deterministic reload, and completes `4` total pans (`388` rounds); `Shift+R` triggers manual early pan swap.
  - `dorsal` carries `600` rpg (`2,400` total) and blocks fire into twin D-shaped fins and forward cockpit canopy; `tail` carries `2,500` rpg (`10,000` total) with `azimuth == [90, 270]` and `elevation == [-45, 60]`.
  - Leaving pilot seat airborne engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) and keeps wings level while firing/reloading.
- **Blender build, Godot reimport & live visual capture (isolated `XDG_DATA_HOME`):**
  ```bash
  flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_halifax_b3.py
  flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_halifax_b3_stations.py
  godot --headless --path game --import
  git checkout -- game/default_bus_layout.tres game/assets/terrain/*.import 2>/dev/null || true
  flock /tmp/iron-skies-gpu.lock env XDG_DATA_HOME="$PWD/build/gates/xdg-spec0102" \
    godot --path game -- --aircraft halifax-b3 --gunner-test
  ```
- **Visual sign-off checklist:**
  - `nose`: Blown frameless-style Perspex nose, Vickers K cylindrical receiver with rotating 97-round top circular pan drum, ring-and-bead / Norman vane ADS alignment, spare pan rack visible on sidewall.
  - `dorsal`: Boulton Paul Type A Mk VIII low-profile cupola, 4 tightly banked `.303` breeches, Boulton Paul single-column handle, Mk II/III reflector ADS, visible Hercules nacelles & twin D-fins outside.
  - `tail`: Boulton Paul Type E cupola, 4 `.303` breeches, sliding rear doors, clear viewing slot, Mk III reflector sight on adjustable arm, ±90° rear sweep.
  - `bombardier`: Unobstructed Series IA blown Perspex nose cone with 3D Mk XIV bombsight; zero floating brown slab/black block/clipped torus.
- **Merge gate:** `./tools/run_gates.sh --changed origin/main` passes green.

## Risks & Decisions

- **Risk — Shared nose compartment camera clearance between `nose` Vickers K and prone `bombardier`:** Both stations share the compact Series IA Perspex nose (`eyeBody` `[7.45, 0.0, 0.42]` vs Vickers K `pivot` `[7.64, 0.0, 0.25]`). **Mitigation:** Model the stowed/elevated Vickers K mount cleanly above the bomb aimer's downward optical line of sight (`opticalFlatBody = [7.77, 0.0, 0.84]`) so neither view clips the other's hardware.
- **Decision (locked in [ADR-0053](../adr/0053-halifax-b3-non-pilot-stations.md)):** No ventral turret on `LV907` (mutually exclusive with H2S radome); standard `2,500 rpg` Type E tail load is used as default.

## Remaining Work

- None (all 4 non-pilot stations delivered, `halifax-b3_stations.glb` = `1,029.1 KB` / `20,778` tris, `halifax-b3_lod0.glb` = `49,881` tris, Vickers K 97-rd pan drum reload, BP Type A `600 rpg`, BP Type E `2,500 rpg` w/ braced sight arm & hidden `ExteriorTailLens`, Round 2 live GPU QA PASS).

## Changelog

- **2026-12-25:** Initial proposed specification authored against [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md) and [ADR-0053](../adr/0053-halifax-b3-non-pilot-stations.md).
- **2026-12-25 (`feature/0096-0108-fleet-stations`):** Completed all 6 plan items (`halifax-b3_stations.glb`, articulated exterior turrets, Vickers K 97-rd pan drum, ADR-0053 data/crew manifest, Round 2 live GPU QA PASS); marked **done**.
