# Spec 0103: Vickers Wellington B Mk X Non-Pilot Crew Stations & Tail Turret Repair

- **Status:** done
- **Updated:** 2026-12-25
- **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md), [ADR-0054](../adr/0054-wellington-bx-non-pilot-stations.md), [Spec 0095](0095-non-pilot-crew-stations-core.md), [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md), [Spec 0090](0090-mouse-bombsight-and-gunners.md), [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md), [ADR-0009](../adr/0009-aircraft-visual-review-loop.md), [ADR-0010](../adr/0010-blueprint-driven-aircraft.md), [ADR-0015](../adr/0015-open-code-protected-assets.md)

## Goal

Repair the missing exterior tail turret, remove non-historical waist mounts, and deliver first-person 3D non-pilot crew stations showcasing the iconic **Barnes Wallis geodetic interior** on **Vickers Wellington B Mk X (`wellington-bx`, `HE239` NA-Y, 1943–44)** under [Spec 0095](0095-non-pilot-crew-stations-core.md) and [ADR-0054](../adr/0054-wellington-bx-non-pilot-stations.md):

1. **Remove phantom `beam_left` and `beam_right` mounts** from [gunners.json](../../game/assets/aircraft/wellington-bx/gunners.json) (Bomber Command Wellington B Mk X carried a 5-man crew with **2 powered turrets / 6× `.303` total** and no waist beam guns) and update FN.5 nose and FN.20 tail parameters (`tail` `2,500 rpg` / `10,000` total, ±90° azimuth, `-45/+60°` elevation, `35°/s` hydraulic slew).
2. **Fix the critical exterior 3D geometry defect in [build_wellington_bx.py](../../tools/blender/build_wellington_bx.py):** build the completely missing exterior **Frazer-Nash FN.20** quad-`.303` tail turret cupola, glazing, framing, and 4× `.303` barrels (currently `0` gun / `0` glass / `0` frame tris, terminating in a flat `TurretBulkheads` plate at `Y = -8.54 m`), and export both `ExteriorTurretYaw_nose`/`ExteriorTurretPitch_nose` and `ExteriorTurretYaw_tail`/`ExteriorTurretPitch_tail` as animated contract nodes across `wellington-bx_lod0/1/2.glb`.
3. Wire the 5-man Wellington crew roster into `CrewManifest` (4 playable stations: `pilot`, `bombardier`, `nose`, `tail`) with dual-role `air_bomber` linkage and airborne Spec 0069 straight-and-level `FlightAssist` handoff.
4. Build `wellington-bx_stations.glb` covering the FN.5 nose cupola, FN.20 tail cupola, Barnes Wallis geodetic alloy-lattice interior fuselage walls, and clean prone lower chin Bomb Aimer compartment (eliminating the live-captured checkerboard and floating cube/torus defects).

## Current State

- **Data (`game/assets/aircraft/wellington-bx/gunners.json` & `bombing.json`):**
  - **Phantom mounts:** `beam_left` (`pivot: [-2.1, -0.82, -0.45]`) and `beam_right` (`pivot: [-2.1, +0.82, -0.45]`) exist in `gunners.json` despite being absent on RAF Bomber Command Mk X and having **`0` gun / `0` glass / `0` frame tris** in `wellington-bx_lod0.glb`.
  - `nose` (`pivot: [8.50, 0.0, 0.22]`, `len: 1.05`, `lat: [-0.13, 0.13]`, 2× `.303 Browning`, `1150 rpm`): `ammo: 600` and `computingSight: false` are **accurate**; `azimuth: [-75, 75]` and `elevation: [-40, 45]` are slightly narrow vs `[-95, 95]` and `[-45, 60]`.
  - `tail` (`pivot: [-8.65, 0.0, -0.15]`, `len: 0.66`, `lat: [-0.30, -0.18, 0.18, 0.30]`, 4× `.303 Browning`, `1150 rpm`): `ammo: 1000` (vs historical `2,500 rpg` / `10,000` total), `azimuth: [105, 255]` (vs `[90, 270]`), `elevation: [-40, 50]` (vs `[-45, 60]`), `traverse/elevationRate: 48/43` (vs `35/35`), `occlusion: []`.
  - `bombing.json`: Prone `RafMk14`, `VirtualPilotPdi`, `eyeBody: [7.55, 0.0, 0.28]`, `opticalFlatBody: [8.10, 0.0, 0.65]`, `isGlazedNose: true`, `hasExteriorCutout: true`.
- **Visuals & 3D Assets (`wellington-bx_lod0.glb` = `6,534 KB`, `wellington-bx_cockpit.glb` = `9,947 KB`):**
  - **CRITICAL EXTERIOR DEFECT:** `tail` has **`0` gun tris, `0` glass tris, `0` frame tris** in `wellington-bx_lod0.glb` — the fuselage ends at a bare elliptical `TurretBulkheads` plate (`Y = -8.54 m`, `build_wellington_bx.py:1035`).
  - `nose` exterior FN.5 (`865` hardware tris, `868` glass tris) is static and un-animated; `GunnerCameraRig` floats the camera `+1.86 m` ahead of `nose`, `+2.31 m` behind `tail`, and `+1.00 m` outside the bare fuselage fabric at `beam_left`/`beam_right`.
  - Live Bombardier capture shows a jagged checkerboard mesh artifact behind a floating black cube inside a floating black torus (`BombardierCameraRig.BuildNoseFrameNode()`) with an overhead clipping turret ring.

## Requirements & Constraints

- **Core dependency:** Depends on [Spec 0095](0095-non-pilot-crew-stations-core.md) (`CrewManifest`, `FlightAssist` `AutoCrewHandoff`, `GunnerSystem.Kinematics.cs`, `GunnerSystem.AmmoHeat.cs`, `CockpitRigidView` interior camera & `RMB` ADS, `AircraftVisual.SetActiveCrewStation`, and `tools/blender/gunner_station_kit.py`).
- **Blueprint & visual review compliance ([ADR-0009](../adr/0009-aircraft-visual-review-loop.md), [ADR-0010](../adr/0010-blueprint-driven-aircraft.md)):** The newly built exterior FN.20 tail turret in [build_wellington_bx.py](../../tools/blender/build_wellington_bx.py) must match the Wellington B Mk X 3-view drawings, preserve `blueprint_score.py` IoU `>= 0.93`, and pass gallery visual review after Godot reimport.
- **Determinism & zero allocation:** All turret physics, interrupter checks, and `CrewManifest` queries run deterministically with zero per-step allocations in `IronSkies.FlightModel`.
- **Autopilot discipline:** Entering `bombardier`, `nose`, or `tail` while airborne (`!OnGround && SpeedMs >= 20 m/s`) auto-engages pure Spec 0069 straight-and-level `FlightAssist` (`AutoCrewHandoff`) unless `BombingAutopilot` or manual `FlightAssist` is already active.
- **File size & licensing:** C# edits pass `tools/check_file_sizes.py`. `tools/blender/build_wellington_bx.py`, `tools/blender/build_wellington_bx_stations.py`, and exported `.glb` assets are project-original art under `LICENSE-ASSETS.md` ([ADR-0015](../adr/0015-open-code-protected-assets.md)); never commit or link `reference-photos/`.
- **Package size budget:** `wellington-bx_stations.glb` target **`<= 3.8 MB`**; exterior FN.20 addition to `wellington-bx_lod0/1/2.glb` target `~150–250 KB`.
- **User settings & locks:** Wrap Blender builds in `flock /tmp/iron-skies-blender.lock` and GPU captures in `flock /tmp/iron-skies-gpu.lock` with isolated `XDG_DATA_HOME`.

## Target Configuration & Asset Deliverables

### 1. Target `CrewManifest` (`wellington-bx`)

| Order | Station ID | Kind | `CrewMemberId` | `RequiresLeavingPilotSeat` | Linked Mount | Planform Norm Pos `(x, y)` |
|---|---|---|---|---|---|---|
| 1 | `pilot` | `Pilot` | `pilot` | `false` | — | `(0.44, 0.22)` |
| 2 | `bombardier` | `Bombardier` | `air_bomber` | `true` | — (Mk XIV) | `(0.50, 0.08)` |
| 3 | `nose` | `Gunner` | `air_bomber` | `true` | `0` (`nose`, FN.5) | `(0.50, 0.03)` |
| 4 | `tail` | `Gunner` | `rear_gunner` | `true` | `1` (`tail`, FN.20) | `(0.50, 0.97)` |

*(Note: `beam_left` and `beam_right` are permanently removed.)*

### 2. Target `game/assets/aircraft/wellington-bx/gunners.json` Parameters

| Mount | Pivot (Body m) | Weapon / Barrels / Len / Lat (m) | RPM | Ammo (`rpg`) / Feed | Azimuth / Elev (deg) | Slew Az/El (°/s) | `computingSight` | Occlusion / Interrupter Cones |
|---|---|---|---|---|---|---|---|---|
| `nose` | `[8.50, 0.0, 0.22]` | 2× `.303 Browning Mk II`, `1.05`, `[-0.13, 0.13]` | `1150` | **`600`** (`1,200` total, belt, FN.5 armrest boxes) | `[-95, 95]` / `[-45, 60]` | `45` / `40` | `false` (Mk II/III reflector) | Forward nose rim & propeller disc aft-beam cutouts (`dir=[-0.35, ±0.93, 0.05]`, `halfAngle=14°`) |
| `tail` | `[-8.65, 0.0, -0.15]` | 4× `.303 Browning Mk II`, `0.66`, `[-0.30, -0.18, 0.18, 0.30]` | `1150` | **`2500`** (`10,000` total, belt, mid-fuselage boxes + servo steel tracks) | `[90, 270]` / `[-45, 60]` | `35` / `35` (creep `0.25`) | `false` (Mk III reflector) | Tall single fin & tailplane edge cutouts (`dir=[0.18, ±0.98, 0.04]`, `halfAngle=12°`; forward fin `[1.0, 0.0, -0.25]` `16°`); own elevators and rear fuselage: spec 0119, values in `gunners.json` |

### 3. 3D Asset & Contract Node Deliverables

- **Exterior tail-turret repair & contract split (`tools/blender/build_wellington_bx.py` -> `wellington-bx_lod0/1/2.glb`):**
  - Build a complete blueprint-matched exterior **Frazer-Nash FN.20** quad-`.303` tail turret aft of the elliptical sternpost (`Y = -8.54 m`, pivot `Body [-8.65, 0.0, -0.15]`): curved framed Perspex dome with vertical & circumferential mullions, cast base collar, twin outboard barrel-slot fairings, recessed interior shadow cradle, and 4× `.303` barrels (`lat = [-0.30, -0.18, 0.18, 0.30]`, `len = 0.66 m`).
  - Export animated contract nodes `ExteriorTurretYaw_nose`/`ExteriorTurretPitch_nose` and `ExteriorTurretYaw_tail`/`ExteriorTurretPitch_tail` driven by `GunnerSystem` angles, plus `ExteriorHideCap_nose`, `ExteriorHideCap_tail`, and `ExteriorHideCap_bombardier` tags.
  - Ensure `wellington-bx_lod1.glb` and `wellington-bx_lod2.glb` include the exterior FN.20 tail turret silhouette.
- **Interior builder (new):** `tools/blender/build_wellington_bx_stations.py` -> exports `game/assets/aircraft/wellington-bx/model/wellington-bx_stations.glb` (canonical [Spec 0095](0095-non-pilot-crew-stations-core.md) hierarchy, shaded with `cockpit_rigid.gdshaderinc`):
  - **Barnes Wallis Geodetic Interior Architecture:** Crisscross diagonal light-alloy geodetic lattice ribs backed by dark doped linen interior fabric visible aft of the nose turret and running forward down the long narrow rear fuselage tunnel behind the FN.20 access doors!
  - `Station_nose_Root`: Cramped FN.5 framed Perspex nose cupola (`TurretYaw_nose` -> `TurretPitch_nose`) above the bomb-aimer chin hatch; twin `.303` Browning breeches with `BarrelRecoil_nose_0/1` atop 600-round armrest boxes; Palmer hydraulic handlebars; 3D Mk II/III reflector sight (`SightCombiner_nose`, `EyeTrack_nose`, `EyeAds_nose`).
  - `Station_tail_Root`: Isolated FN.20 rear cupola (`TurretYaw_tail` -> `TurretPitch_tail`) with twin sliding Perspex doors opening onto the geodetic tail tunnel, Bomber Command cut-out central night-vision viewing panel, 9 mm frontal armour plate, 4× `.303` Browning breeches with `BarrelRecoil_tail_0..3`, flexible servo steel ammo tracks, Palmer handlebars, and 3D Mk III reflector sight (`SightCombiner_tail`, `EyeTrack_tail`, `EyeAds_tail`).
  - `Station_bombardier_Root`: Clean lower glazed chin compartment beneath the FN.5 turret ring; flat lower aiming window, prone cushion, intercom/selector switches, and detailed 3D **RAF Mk XIV** vector bombsight aligned to `EyeTrack_bombardier` (`[7.55, 0.0, 0.28]`) and `opticalFlatBody = [8.10, 0.0, 0.65]`, completely eliminating the jagged checkerboard bleed-through and primitive cube/torus overlays.

## Plan

1. [x] **Update `wellington-bx` data configs:** Remove `beam_left` and `beam_right` from [gunners.json](../../game/assets/aircraft/wellington-bx/gunners.json); update `nose` (`[-95, 95]`, `[-45, 60]`, `45/40°/s`, `feedKind: "belt"`, `sightKind: "ReflectorFixed"`, keeping `600 rpg` & `computingSight: false`) and `tail` (`2500 rpg`, `[90, 270]`, `[-45, 60]`, `35/35°/s`, interrupter cones); author 4-station `CrewManifest` (`pilot`, `bombardier`, `nose`, `tail`) with dual-role `crewMemberId: "air_bomber"` (plus optional `crew.json` for `bombardier` metadata).
2. [x] **Repair exterior FN.20 tail turret & split contract nodes in `build_wellington_bx.py`:** Model the missing exterior FN.20 cupola, glass, framing, and 4× `.303` barrels at the tail; export `ExteriorTurretYaw_*`/`ExteriorTurretPitch_*` plus `ExteriorHideCap_*` groups; rebuild `wellington-bx_lod0/1/2.glb` under `flock /tmp/iron-skies-blender.lock`; verify `blueprint_score.py` IoU `>= 0.93` and `check_gun_placement.py` alignment (`<= 5 cm`).
3. [x] **Author `tools/blender/build_wellington_bx_stations.py` & export `wellington-bx_stations.glb`:** Build the FN.5 nose cupola, FN.20 tail cupola, signature Barnes Wallis geodetic alloy-lattice fuselage interior walls/tunnel, and unobstructed lower chin Mk XIV Bomb Aimer compartment using `tools/blender/gunner_station_kit.py`, keeping output `<= 3.8 MB`.
4. [x] **Wire `wellington-bx` station datums, animations & `AircraftVisual` hiding:** Bind `EyeTrack_*`/`EyeAds_*`, `SightCombiner_*`, `BarrelRecoil_*`, `ExteriorHideCap_*`, dual-role `air_bomber` AI stand-down, and Spec 0069 `AutoCrewHandoff`.
5. [x] **Reimport, capture & visual sign-off:** Run mandatory Godot headless reimport, revert stray `.import`/`default_bus_layout.tres` diffs, capture live screenshots of exterior chase/gallery views (confirming the new exterior FN.20 tail turret!) plus all 3 non-pilot interior stations (default + `RMB` ADS + prone bombardier) under isolated `XDG_DATA_HOME` + `flock /tmp/iron-skies-gpu.lock`, verifying zero checkerboard artifacts, zero missing tail geometry, zero 2D HUD crosshairs, and zero pilot gauge clutter.
6. [x] **Run required verification gates & update docs/wiki:** Update `docs/specs/0091-fleet-gun-placement-audit-and-alignment.md` / fleet mount counts as needed, verify `wellington-bx_stations.glb` and `wellington-bx_lod0.glb` package sizes, run `check_gun_placement.py`, `check_crew_stations.py`, `dotnet test`, `check_file_sizes.py`, `check_licenses.py`, `check_docs.py`, and `tools/run_gates.sh --changed origin/main`.

## Acceptance & Verification

- **Unit, blueprint & placement gates:**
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
  - `wellington-bx` has **exactly 2 gunner mounts** (`nose`, `tail`) and **0 beam mounts** (`beam_left`/`beam_right` absent).
  - `CrewManifest` exposes 4 playable stations (`pilot`, `bombardier`, `nose`, `tail`); `RequiresLeavingPilotSeat == true` on all 3 non-pilot stations; `bombardier` & `nose` share `CrewMemberId == "air_bomber"`.
  - `nose` keeps `600` rpg (`1,200` total) with `azimuth == [-95, 95]`; `tail` has `2,500` rpg (`10,000` total) with `azimuth == [90, 270]`, `elevation == [-45, 60]`, and `slew == 35°/s`; both set `computingSight == false`.
- **Blender build, Godot reimport & live visual capture (isolated `XDG_DATA_HOME`):**
  ```bash
  flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_wellington_bx.py
  flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_wellington_bx_stations.py
  godot --headless --path game --import
  git checkout -- game/default_bus_layout.tres game/assets/terrain/*.import 2>/dev/null || true
  flock /tmp/iron-skies-gpu.lock env XDG_DATA_HOME="$PWD/build/gates/xdg-spec0103" \
    godot --path game -- --aircraft wellington-bx --gunner-test
  ```
- **Visual sign-off checklist:**
  - **Exterior tail view:** Complete Frazer-Nash FN.20 cupola, Perspex framing, and 4× `.303` barrels visible and rotating cleanly aft of the sternpost (fixing the 0-tri defect!).
  - **`nose` (FN.5):** Twin `.303` breeches, 600-rd armrest boxes, Palmer handlebars, 3D Mk II/III reflector ADS, geodetic lattice visible aft.
  - **`tail` (FN.20):** Quad `.303` breeches, servo ammo tracks, cut-out night viewing panel, 9 mm armour plate, long geodetic alloy-lattice tail tunnel visible behind rear doors, tall single fin outside forward-up.
  - **`bombardier`:** Unobstructed lower glazed chin compartment with 3D Mk XIV sight; zero jagged checkerboard artifact and zero floating primitive cube/torus.
- **Merge gate:** `./tools/run_gates.sh --changed origin/main` passes green.

## Risks & Decisions

- **Risk — Exterior FN.20 tail turret addition affecting Wellington silhouette IoU:** Adding the missing tail turret lengthens the rear cupola slightly beyond the flat `TurretBulkheads` sternpost (`Y = -8.54 m`). **Mitigation:** Loft the exterior FN.20 cupola strictly against the Wellington B Mk X blueprint profile (`tools/blender/blueprint_score.py` target IoU `>= 0.93`) and verify with gallery capture before merge.
- **Decision (locked in [ADR-0054](../adr/0054-wellington-bx-non-pilot-stations.md)):** `beam_left` and `beam_right` are permanently removed to match RAF Bomber Command Wellington B Mk X 5-man crew configuration rather than inventing non-historical waist cutouts.

## Remaining Work

- None (all 3 non-pilot stations delivered, phantom `beam_left`/`beam_right` mounts removed, brand-new exterior FN.20 quad-.303 tail turret cupola/glass/4 barrels added across LOD0–2 in `build_wellington_bx.py`, `wellington-bx_stations.glb` = `970.0 KB` / `18,608` tris w/ Barnes Wallis geodetic alloy-lattice interior, live GPU QA PASS including exterior chase verification).

## Changelog

- **2026-12-25:** Initial proposed specification authored against [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md) and [ADR-0054](../adr/0054-wellington-bx-non-pilot-stations.md).
- **2026-12-25 (`feature/0096-0108-fleet-stations`):** Completed all 6 plan items (exterior FN.20 quad tail turret repair, removed phantom waist guns, `wellington-bx_stations.glb` geodetic interiors, ADR-0054 data/crew manifest, live GPU QA PASS); marked **done**.
