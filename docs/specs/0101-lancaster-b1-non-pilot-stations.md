# Spec 0101: Avro Lancaster B Mk I Non-Pilot Crew Stations & Turrets

- **Status:** done
- **Updated:** 2026-12-25
- **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md), [ADR-0052](../adr/0052-lancaster-b1-non-pilot-stations.md), [Spec 0095](0095-non-pilot-crew-stations-core.md), [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md), [Spec 0090](0090-mouse-bombsight-and-gunners.md), [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md), [ADR-0009](../adr/0009-aircraft-visual-review-loop.md), [ADR-0015](../adr/0015-open-code-protected-assets.md)

## Goal

Deliver historically accurate, fully playable, first-person 3D non-pilot crew stations for **Avro Lancaster B Mk I (`lancaster-b1`, `R5868` PO-S, mid-1944)** under the core framework of [Spec 0095](0095-non-pilot-crew-stations-core.md) and [ADR-0052](../adr/0052-lancaster-b1-non-pilot-stations.md):

1. Correct all mid-1944 Frazer-Nash **FN.5** nose, **FN.50** mid-upper, and **FN.20** tail turret parameters in [gunners.json](../../game/assets/aircraft/lancaster-b1/gunners.json) (non-computing Mk II/III reflector sights, 1,150 rpm, authentic ammo capacities up to 2,500 rpg on FN.20, widened azimuth/elevation arcs, realistic hydraulic slew rates, and twin-fin + cockpit fire-interrupter cutouts).
2. Wire the 7-man Lancaster crew roster into `CrewManifest` (5 playable stations: `pilot`, `bombardier`, `nose`, `mid_upper`, `tail`) with dual-role `air_bomber` linkage between `bombardier` and `nose`, and automatic airborne Spec 0069 straight-and-level `FlightAssist` handoff when leaving the pilot seat.
3. Build a dedicated hero first-person interior pack (`lancaster-b1_stations.glb`) covering all three Frazer-Nash cupolas and the prone Bomb Aimer Perspex nose blister, and split exterior turrets in [build_lancaster_b1.py](../../tools/blender/build_lancaster_b1.py) into animated contract nodes so all 4 non-pilot views are crisp, unobstructed, and free of 2D HUD crosshairs or pilot engine gauges.

## Current State

- **Data (`game/assets/aircraft/lancaster-b1/gunners.json` & `bombing.json`):**
  - All 3 mounts wrongly set `computingSight: true` and `rpm: 1000` (should be `false` and `1150`).
  - `nose` (`pivot: [6.37, 0.0, -0.35]`, `len: 0.79`, `lat: [-0.16, 0.16]`): `ammo: 500`, `azimuth: [-60, 60]`, `elevation: [-60, 60]`, `traverse/elevationRate: 60/60`, `occlusion: []`.
  - `mid_upper` (`pivot: [-6.57, 0.0, -1.95]`, `len: 1.09`, `lat: [-0.17, 0.17]`): `ammo: 500`, `elevation: [0, 89]`, `traverse/elevationRate: 90/90` (2× too fast), `occlusion`: down-cone `[0, 0, 1]` `55°` only (**missing twin oval vertical fin and forward cockpit/propeller cutouts**).
  - `tail` (`pivot: [-13.33, 0.0, 0.18]`, `len: 0.66`, `lat: [-0.30, -0.18, 0.18, 0.30]`): `ammo: 800` (vs 2,500 rpg), `azimuth: [150, 210]` (cramped ±30° vs ±90°), `elevation: [-45, 45]`, `traverse/elevationRate: 60/60`, `occlusion: []`.
  - `bombing.json`: Prone `RafMk14` + secondary `RafSabs`, `VirtualPilotPdi`, `eyeBody: [6.45, 0.0, 0.78]`, `opticalFlatBody: [7.01, 0.0, 1.04]`, `isGlazedNose: true`, `hasExteriorCutout: true`.
- **Visuals & 3D Assets (`lancaster-b1_lod0.glb` = `11,948 KB`, `lancaster-b1_cockpit.glb` = `10,424 KB`):**
  - All 3 exterior turrets are static merged geometry (`ExteriorGunMetal`/`ExteriorGlass`/`ExteriorFrame`, `doubleSided=False`), with solid backing blocks (`NoseTurretCradle`, `DorsalTurretCradle`, `TailTurretCradle`, `TailTurretBulkhead`, `NoseTurretDeck`) and dummy silhouettes (`NoseGunnerHead`, `DorsalGunnerHead`, `TailGunnerHead`) `0.10–0.30 m` from each pivot.
  - `GunnerCameraRig.ComputeExteriorHullClearance` pushes the camera `+1.86 m` ahead of `nose`, `+0.87 m` above `mid_upper`, and `+2.31 m` behind `tail` into empty sky/ocean with 0 visible guns/turrets and a 2D yellow crosshair (`GunnerSightOverlay`).
  - Live Bombardier capture shows an opaque upper-center black block and primitive floating `BoxMesh`/`TorusMesh` geometry from `BombardierCameraRig.BuildNoseFrameNode()`.
  - Pilot `ENGINES ×4` gauges and pilot key-legend bar leak onto gunner and bombardier screens.

## Requirements & Constraints

- **Core dependency:** Depends on [Spec 0095](0095-non-pilot-crew-stations-core.md) (`CrewManifest`, `FlightAssist` `AutoCrewHandoff`, `GunnerSystem.Kinematics.cs`, `GunnerSystem.AmmoHeat.cs`, `CockpitRigidView` interior camera & `RMB` ADS, `AircraftVisual.SetActiveCrewStation`, and `tools/blender/gunner_station_kit.py`).
- **Determinism & zero allocation:** All turret physics, interrupter checks, and `CrewManifest` queries run in engine-free `IronSkies.FlightModel` with zero per-step allocations and `DeterministicMath` only.
- **Autopilot discipline:** Entering `bombardier`, `nose`, `mid_upper`, or `tail` while airborne (`!OnGround && SpeedMs >= 20 m/s`) auto-engages pure Spec 0069 straight-and-level `FlightAssist` (`AutoCrewHandoff`) unless `BombingAutopilot` or manual `FlightAssist` is already active. No autopilot steering from gunner stations.
- **File size & licensing:** C# edits respect the `<= 1,200`-line ratchet (`tools/check_file_sizes.py`). `tools/blender/build_lancaster_b1_stations.py`, `tools/blender/build_lancaster_b1.py`, and exported `.glb` assets are project-original art under `LICENSE-ASSETS.md` ([ADR-0015](../adr/0015-open-code-protected-assets.md)); never commit or link `reference-photos/`.
- **Package size budget:** `lancaster-b1_stations.glb` target **`<= 4.5 MB`** (reusing shared turret/gun kit materials); `lancaster-b1_lod0.glb` exterior split delta `< 2%`.
- **User settings & GPU/Blender locks:** All Blender runs wrapped in `flock /tmp/iron-skies-blender.lock`; all Godot captures wrapped in `flock /tmp/iron-skies-gpu.lock` with isolated `XDG_DATA_HOME` so user `settings.cfg` is never touched.

## Target Configuration & Asset Deliverables

### 1. Target `CrewManifest` (`lancaster-b1`)

| Order | Station ID | Kind | `CrewMemberId` | `RequiresLeavingPilotSeat` | Linked Mount | Planform Norm Pos `(x, y)` |
|---|---|---|---|---|---|---|
| 1 | `pilot` | `Pilot` | `pilot` | `false` | — | `(0.44, 0.25)` |
| 2 | `bombardier` | `Bombardier` | `air_bomber` | `true` | — (Mk XIV / SABS Mk II) | `(0.50, 0.08)` |
| 3 | `nose` | `Gunner` | `air_bomber` | `true` | `0` (`nose`, FN.5) | `(0.50, 0.04)` |
| 4 | `mid_upper` | `Gunner` | `mid_upper_gunner` | `true` | `1` (`mid_upper`, FN.50) | `(0.50, 0.65)` |
| 5 | `tail` | `Gunner` | `rear_gunner` | `true` | `2` (`tail`, FN.20) | `(0.50, 0.97)` |

### 2. Target `game/assets/aircraft/lancaster-b1/gunners.json` Parameters

| Mount | Pivot (Body m) | Weapon / Barrels / Len / Lat (m) | RPM | Ammo (`rpg`) / Feed | Azimuth / Elev (deg) | Slew Az/El (°/s) | `computingSight` | Occlusion / Interrupter Cones |
|---|---|---|---|---|---|---|---|---|
| `nose` | `[6.37, 0.0, -0.35]` | 2× `.303 Browning Mk II`, `0.79`, `[-0.16, 0.16]` | `1150` | `1000` (belt, armrest boxes) | `[-95, 95]` / `[-45, 60]` | `45` / `40` | `false` | Aft-high nose fairing / windscreen cutout (`dir=[-0.92, 0.0, -0.39]`, `halfAngle=24°`) |
| `mid_upper` | `[-6.57, 0.0, -1.95]` | 2× `.303 Browning Mk II`, `1.09`, `[-0.17, 0.17]` | `1150` | `1000` (belt, internal boxes) | `[-180, 180]` / `[0, 85]` | `40` / `35` | `false` | Down fuselage `[0, 0, 1]` `55°`; Port/Stbd twin fins `[-0.673, ±0.730, -0.116]` `12°`; Forward cockpit/canopy `[1.000, 0.0, -0.011]` `12°` + elevation lift cam |
| `tail` | `[-13.33, 0.0, 0.18]` | 4× `.303 Browning Mk II`, `0.66`, `[-0.30, -0.18, 0.18, 0.30]` | `1150` | `2500` (belt, fuselage boxes + servo steel tracks) | `[90, 270]` / `[-45, 60]` | `35` / `35` (creep `0.25`) | `false` | Forward-outboard tailplane cutouts (`dir=[0.18, ±0.98, 0.04]`, `halfAngle=12°`) |

### 3. 3D Asset & Contract Node Deliverables

- **Interior builder (new):** `tools/blender/build_lancaster_b1_stations.py` -> exports `game/assets/aircraft/lancaster-b1/model/lancaster-b1_stations.glb` (canonical [Spec 0095](0095-non-pilot-crew-stations-core.md) hierarchy, shaded with `cockpit_rigid.gdshaderinc`):
  - `Station_nose_Root`: FN.5 hemispherical Perspex cupola (`TurretYaw_nose` -> `TurretPitch_nose`), RAF Interior Grey-Green (`#5c6b58`) + matte black cradle, hinged floor hatch above bomb aimer, twin `.303` Browning breeches with `BarrelRecoil_nose_0/1` + armrest ammo boxes, Palmer dual hydraulic handlebars, 3D Mk II/IIIA reflector sight (`SightCombiner_nose`, `EyeTrack_nose`, `EyeAds_nose`).
  - `Station_mid_upper_Root`: FN.50 domed Perspex cupola (`TurretYaw_mid_upper` -> `TurretPitch_mid_upper`), tubular cradle, turret ring & interrupter track, twin `.303` Browning breeches with `BarrelRecoil_mid_upper_0/1`, Palmer hydraulic column, 3D Mk II/III reflector sight (`SightCombiner_mid_upper`, `EyeTrack_mid_upper`, `EyeAds_mid_upper`).
  - `Station_tail_Root`: FN.20 rear cupola (`TurretYaw_tail` -> `TurretPitch_tail`) with **removed central Perspex night-vision panel**, sliding twin rear Perspex doors, 9 mm frontal steel armour plate, 4× `.303` Browning breeches in L/R pairs with `BarrelRecoil_tail_0..3`, curved flexible steel servo ammunition tracks, Palmer handlebars, 3D Mk III reflector sight (`SightCombiner_tail`, `EyeTrack_tail`, `EyeAds_tail`).
  - `Station_bombardier_Root`: Unobstructed blown Perspex lower nose blister, flat oval lower optical window, prone mattress, intercom & bomb-selector panel, detailed 3D RAF Mk XIV / SABS Mk II bombsight head aligned to `EyeTrack_bombardier` (`[6.45, 0.0, 0.78]`) and `opticalFlatBody = [7.01, 0.0, 1.04]`.
- **Exterior refactor (`tools/blender/build_lancaster_b1.py` -> `lancaster-b1_lod0/1/2.glb`):**
  - Export animated contract nodes `ExteriorTurretYaw_nose`/`ExteriorTurretPitch_nose`, `ExteriorTurretYaw_mid_upper`/`ExteriorTurretPitch_mid_upper`, and `ExteriorTurretYaw_tail`/`ExteriorTurretPitch_tail`.
  - Tag occupied-station hide groups (`ExteriorHideCap_nose`: `NoseTurret`, `NoseTurretCradle`, `NoseGunnerHead`; `ExteriorHideCap_mid_upper`: `DorsalTurret`, `DorsalTurretCradle`, `DorsalGunnerHead`; `ExteriorHideCap_tail`: `TailTurret`, `TailTurretCradle`, `TailGunnerHead`, `TailTurretBulkhead`; `ExteriorHideCap_bombardier`: `NoseTurretDeck` lower occlusion face / exterior nose dummy blocks) so `AircraftVisual.SetActiveCrewStation(...)` hides only the occupied exterior shell while preserving wings, 4 Merlins, propellers, greenhouse, and twin fins.

## Plan

1. [x] **Update `lancaster-b1` data configs:** Update [gunners.json](../../game/assets/aircraft/lancaster-b1/gunners.json) (and optional `crew.json` for `bombardier` `crewMemberId`/`planformNormPos`) with mid-1944 FN.5/FN.50/FN.20 arcs, ammo (`1000`/`1000`/`2500` rpg), `rpm: 1150`, `feedKind: "belt"`, `sightKind: "ReflectorFixed"`, `computingSight: false`, hydraulic slew/creep rates, `profileCamMinElDeg` + interrupter cones (twin fins, forward cockpit, tailplane edges), and dual-role `crewMemberId` metadata (`air_bomber`, `mid_upper_gunner`, `rear_gunner`).
2. [x] **Refactor exterior `build_lancaster_b1.py` turrets into animated contract nodes:** Split FN.5, FN.50, and FN.20 exterior turrets into `ExteriorTurretYaw_*`/`ExteriorTurretPitch_*` pivots matching `gunners.json`, tag `ExteriorHideCap_*` groups for interior occupation, rebuild `lancaster-b1_lod0/1/2.glb` under `flock /tmp/iron-skies-blender.lock`, and verify `check_gun_placement.py` alignment (`<= 5 cm`).
3. [x] **Author `tools/blender/build_lancaster_b1_stations.py` & export `lancaster-b1_stations.glb`:** Build all 3 Frazer-Nash turret interiors (including FN.20 removed central night-vision Perspex pane and curved servo ammo tracks) plus the clean prone Mk XIV Bomb Aimer nose blister using `tools/blender/gunner_station_kit.py`, keeping output `<= 4.5 MB`.
4. [x] **Wire `lancaster-b1` station camera datums, ADS optics & `AircraftVisual` hiding:** Bind `EyeTrack_*`/`EyeAds_*`, `SightCombiner_*`, `BarrelRecoil_*`, and `ExteriorHideCap_*` groups; verify Bomb Aimer <-> FN.5 Nose Gunner `air_bomber` AI stand-down rule and Spec 0069 `AutoCrewHandoff` in SP and MP.
5. [x] **Reimport, capture & visual sign-off:** Run mandatory Godot headless reimport, revert any stray `.import`/`default_bus_layout.tres` diffs, capture live screenshots of all 4 non-pilot stations (default + `RMB` ADS + prone bombardier + exterior animated turret angles) under isolated `XDG_DATA_HOME` + `flock /tmp/iron-skies-gpu.lock`, and visually verify zero clipping, zero dummy blocks, zero 2D HUD crosshairs, and zero pilot gauge clutter.
6. [x] **Run full required verification gates & update docs/wiki:** Update `docs/assets-and-licensing.md` (if needed), check `lancaster-b1_stations.glb` package size, run `check_gun_placement.py`, `check_crew_stations.py`, `dotnet test`, `check_file_sizes.py`, `check_licenses.py`, `check_docs.py`, and `tools/run_gates.sh --changed origin/main`.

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
- **Data assertions (automated tests in `IronSkies.FlightModel.Tests`):**
  - `lancaster-b1` `CrewManifest` exposes 5 playable stations (`pilot`, `bombardier`, `nose`, `mid_upper`, `tail`); `RequiresLeavingPilotSeat == true` on all 4 non-pilot stations; `bombardier` & `nose` share `CrewMemberId == "air_bomber"`.
  - All 3 mounts have `computingSight == false`, `rpm == 1150`; `tail` ammo `== 2500` rpg (`10,000` total) and `azimuth == [90, 270]`; `mid_upper` rejects firing into twin oval vertical fins (`az = ±132.7°`, `el = +6°`) and forward cockpit (`az = 0°`, `el = +1°`).
  - Leaving pilot seat airborne at cruise speed engages Spec 0069 `FlightAssist` (`AutoCrewHandoff`) and holds wings level while slewing and firing every turret.
- **Blender build, Godot reimport & live visual capture (isolated `XDG_DATA_HOME`):**
  ```bash
  flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_lancaster_b1.py
  flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_lancaster_b1_stations.py
  godot --headless --path game --import
  git checkout -- game/default_bus_layout.tres game/assets/terrain/*.import 2>/dev/null || true
  flock /tmp/iron-skies-gpu.lock env XDG_DATA_HOME="$PWD/build/gates/xdg-spec0101" \
    godot --path game -- --aircraft lancaster-b1 --gunner-test
  ```
- **Visual sign-off checklist (every station inspected from captured PNGs):**
  - `nose` (FN.5): Twin `.303` breeches, armrest ammo boxes, Palmer handlebars, Mk II/IIIA 3D reflector sight centered on `RMB` ADS; clear forward horizon; zero dummy head/cradle blockage.
  - `mid_upper` (FN.50): Twin `.303` breeches, domed Perspex mullions, visible exterior wings/engines/twin fins outside; fin/canopy interrupter active.
  - `tail` (FN.20): Quad `.303` breeches, curved servo ammo tracks, 9 mm armour plate, clear cut-out central night-vision viewing slot, ±90° unobstructed sweep.
  - `bombardier`: Clean blown Perspex nose blister + 3D Mk XIV sight; zero upper-center black block or primitive `BoxMesh`/`TorusMesh` overlays.
  - Zero 2D yellow crosshair and zero `ENGINES ×4` pilot gauge block in all 4 views.
- **Merge gate:** `./tools/run_gates.sh --changed origin/main` passes green.

## Risks & Decisions

- **Risk — FN.5 nose / prone bombardier shared nose overlap:** Because the FN.5 turret sits directly above the bomb aimer's prone blister (`s = 0.01..1.20`), exterior `NoseTurretDeck` geometry can clip either the upper floor hatch or the lower bombardier upper FOV. **Mitigation:** Build the dividing deck once inside `lancaster-b1_stations.glb` with clean underside and topside faces, and hide the exterior `NoseTurretDeck` collider/box in `ExteriorHideCap_bombardier` and `ExteriorHideCap_nose`.
- **Decision (locked in [ADR-0052](../adr/0052-lancaster-b1-non-pilot-stations.md)):** Non-computing Mk II/III reflector sights are used on mid-1944 `R5868` rather than late-war G.G.S. Mk IIC gyro sights.

## Remaining Work

- None (all 4 non-pilot stations delivered, `lancaster-b1_stations.glb` = `974.3 KB` / `19,332` tris, `lancaster-b1_lod0.glb` = `46,168` tris, articulated FN.5/FN.50/FN.20 turrets + `ExteriorTailLens` hidden inside `ExteriorHideCap_tail`, Round 2 live GPU QA PASS).

## Changelog

- **2026-12-25:** Initial proposed specification authored against [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md) and [ADR-0052](../adr/0052-lancaster-b1-non-pilot-stations.md).
- **2026-12-25 (`feature/0096-0108-fleet-stations`):** Completed all 6 plan items (`lancaster-b1_stations.glb`, articulated exterior FN.5/FN.50/FN.20 turrets, ADR-0052 data/crew manifest, Round 2 live GPU QA PASS); marked **done**.
