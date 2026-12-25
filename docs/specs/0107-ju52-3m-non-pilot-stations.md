# 0107 — Junkers Ju 52/3m Non-Pilot Crew & Gunner Stations

**Status:** done
**Updated:** 2026-12-25
**Area:** aircraft data, combat, cameras, rendering, art, audio

> **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [ADR-0058](../adr/0058-ju52-3m-non-pilot-stations.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [Spec 0061](0061-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md).

## Goal

Fix the occluded dorsal spawn, missing vertical tail-fin cutout, missing `75-rd` *Doppeltrommel*
reloads, and **100% pitch-black** bombardier floor-hatch view on the **Junkers Ju 52/3m** (locked
to the g4e utility-bomber hybrid: open `B-Stand` `MG 15` + floor-hatch `Goerz Gv 219d`), delivering
corrugated *Wellblech* first-person 3D station interiors, articulated exterior `B-Stand` geometry,
and automatic Spec 0069 level autopilot handoff.

## Current state

Measured defects from the codebase, historical, and live GPU visual audits (`ju52-3m`):

- **`game/assets/aircraft/ju52-3m/gunners.json` (1 mount / 1 barrel):**
  - `[0] dorsal`: `1× MG 15` (`1,125` rds, `1,000` rpm, `az [-180, 180]`, `el [0, 85]`,
    `occlusion`: `[0, 0, 1]` `55°`, `[1, 0, 0]` `25°`).
  - **Occluded spawn bug (`#8`, `#11`):** `GunnerSystem` starts `[-180, 180]` at `az = 0°` (dead
    forward), directly inside `[1, 0, 0]` `25°` — spawning immediately in red `AIRFRAME CUTOUT`.
  - **Missing tail-fin cutout:** Zero dead-6 occlusion for the Ju 52's `2.63 m` tall vertical fin.
  - **Missing drum reload:** Fires `1,125` rounds continuously instead of `15 × 75-rd`
    *Doppeltrommel 15* saddle drums (`4.5 s` reload every `75` rounds).
- **Exterior GLB (`ju52-3m_lod0.glb`) & live camera defects (`#11`):**
  - **`bombardier` (`--camera bombardier`):** **100% pitch-black screen** — `bombing.json` sets
    `hasExteriorCutout: false` and the belly floor is uncarved, trapping the camera inside a sealed
    opaque fuselage.
  - `dorsal` floats `+0.87 m` above the ring over the DF loop with zero `MG 15`, windscreen, or
    corrugated roof visible; `build_ju52.py` builds the gun under `ExteriorDark`/`EngineIron`
    (`0` `gun_metal` verts, zero animated nodes).
- **Autopilot & variant docs:** `bombing.json` has `autopilot: "None"` and leaving the pilot seat
  does not engage Spec 0069 `FlightAssist`; `aircraft.json` (`g4e/g7e`) vs `gunners.json` (`g4e`)
  vs `bombing.json` (`Goerz Gv 219`) hybrid is undocumented outside `validation.md`.

## Target data & asset specification

### 1. Target `game/assets/aircraft/ju52-3m/gunners.json`, `bombing.json` & crew manifest

| Mount | `crewMemberId` | Weapon (`count`) | MV / RPM / Disp (`beltId`) | Ammo (rpg) & `feedKind` | Pivot Body (m) | Az / El (deg) & `startAzimuthDeg` | Slew | `sightKind` | Occlusion Cones |
|---|---|---|---|---|---|---|---|---|---|
| `dorsal` | `crew_radio_op` | `MG 15` (`1`) | `760 / 1000 / 0.0040` (`lw-mg81-def`) | `1125` (`"drum"`, `magazineCapacity: 75`, `reserveMagazines: 14`, `4.5 s`, `isOpenSlipstream: true`) | `[-1.38, 0.0, -1.92]` | `[-180, 180]` (**`startAzimuthDeg: 180`**) / `[0, 85]` | `55/60` | `WeathervaneRing` (*Kreiskorn*) | `[0,0,1]` `55°`, `[1,0,0]` `25°`, `[-1,0,-0.18]` `10°` |

Updates to `game/assets/aircraft/ju52-3m/bombing.json`:
- Set `"hasExteriorCutout": true` once the belly floor sighting hatch is carved in `build_ju52.py`.
- Link `bombardier` (`Goerz Gv 219d`, `hatch-prone`, `autopilot: "None"`) via `crew.json` to
  `crew_observer` with `RequiresLeavingPilotSeat: true` (auto-engaging Spec 0069 level `FlightAssist`).

Crew manifest (`3` interactive stations):
- `pilot` (`Pilot`, `crew_pilot`, `RequiresLeavingPilotSeat: false`).
- `bombardier` (`Bombardier`, `crew_observer`, `RequiresLeavingPilotSeat: true`).
- `dorsal` (`Gunner`, `crew_radio_op`, `RequiresLeavingPilotSeat: true`).

### 2. 3D station & exterior assets (Spec 0095 node contract)

- **Interior stations GLB:** `tools/blender/build_ju52_stations.py` (using `gunner_station_kit.py`)
  -> `game/assets/aircraft/ju52-3m/model/ju52-3m_stations.glb` containing:
  - `Station_dorsal_Root`: Corrugated `40 mm` *Wellblech* open dorsal well, aluminum coaming ring,
    `Drehkranz D 30` traverse rail (`TurretYaw_dorsal` -> `TurretPitch_dorsal`), curved forward
    Perspex slipstream windscreen, animated `MG 15` with `BarrelRecoil_dorsal_0`, swappable `75-rd`
    `MagazineDrum_dorsal` *Doppeltrommel 15* + `ChargingHandle_dorsal`, `Kreiskorn` spider-web AA
    ring + *Windfahnenkorn*, `EyeTrack_dorsal`/`EyeAds_dorsal`, leather shoulder butt, and
    corrugated RLM 02 cabin interior with spare drum racks below.
  - `Station_bombardier_Root`: Corrugated RLM 02 belly cabin bay, prone leather pad, carved open
    ventral sighting hatch with clear downward view of ground/runway, detailed `Goerz Gv 219d`
    optical drift/angle sight & setting levers, `EyeTrack_bombardier`, and adjacent `DSAC-250`
    vertical bomb-cell bulkhead.
- **Exterior GLB updates (`tools/blender/build_ju52.py`):**
  - Carve a clean ventral belly floor sighting cutout aligned with `bombing.json`
    `opticalFlatBody: [0.80, 0.0, 0.95]` (recessed within belly contour so side/top IoU stays
    `>= 0.93`).
  - Re-assign `MG 15` parts to `gun_metal`, export articulated `ExteriorTurretYaw_dorsal` ->
    `ExteriorTurretPitch_dorsal` nodes, and tag `ExteriorHideCap_dorsal` for
    `AircraftVisual.SetActiveCrewStation(...)`.

## Requirements and constraints

- **Depends on:** [Spec 0095](0095-non-pilot-crew-stations-core.md) core runtime (`"drum"` reload,
  `startAzimuthDeg`, `AutoCrewHandoff`, `gunner_station_kit.py`).
- **Determinism & zero allocation:** `0 B/f` in `GunnerSystem`; all C# files `<= 1,200` lines.
- **Licensing (ADR-0015):** Blender scripts and GLBs Protected (`LICENSE-ASSETS.md`); JSON/C# MIT.
- **Package size (ADR-0013):** `ju52-3m_stations.glb` `<= 2.5 MB`.
- **Blueprint IoU:** Preserve `ju52-3m`'s ONI 1943 silhouette IoU (side `>= 0.93`, top `>= 0.93`)
  and `check_gun_placement.py` PASS.

## Plan

1. [x] Update `game/assets/aircraft/ju52-3m/gunners.json` (`startAzimuthDeg: 180`, `75-rd` *Doppeltrommel* drum reload `reserveMagazines: 14` / `4.5 s`, `slew: 55/60`, `sightKind: "WeathervaneRing"`, `isOpenSlipstream: true`, add dead-6 vertical tail-fin occlusion cone `[-1, 0, -0.18]` `10°`) and `crew.json`.
2. [x] Update `tools/blender/build_ju52.py` to carve the recessed ventral `Goerz Gv 219` sighting hatch cutout, migrate `MG 15` to `gun_metal`, export articulated `ExteriorTurretYaw_dorsal`/`ExteriorTurretPitch_dorsal` nodes, and tag `ExteriorHideCap_dorsal`; update `bombing.json` `hasExteriorCutout: true`; rebuild `ju52-3m_lod0.glb` under `flock /tmp/iron-skies-blender.lock` and reimport.
3. [x] Author `tools/blender/build_ju52_3m_stations.py` and generate `ju52-3m_stations.glb` (`Station_dorsal_Root` + `Station_bombardier_Root`); wire into `AircraftVisual.SetActiveCrewStation` and `BombardierCameraRig`.
4. [x] Add xUnit coverage verifying `ju52-3m` `dorsal` spawns un-occluded at `180°` aft, pauses for `4.5 s` *Doppeltrommel* reload after every `75` rounds (`15` drums total), and blocks fire through the vertical tail fin.
5. [x] Run live GPU visual verification of `dorsal` (tracking + ADS + drum reload + fin cutout), `bombardier` (unobstructed ground view through belly hatch), and chase turret articulation + full gates.

## Acceptance and verification

```bash
# 1. Build, unit tests, placement & doc/size/license gates
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_gun_placement.py
python3 tools/check_crew_stations.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py

# 2. Blender rebuild + mandatory Godot reimport (then revert stray .tres/.import)
flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_ju52.py
flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_ju52_stations.py
godot --headless --path game --import

# 3. Live GPU visual QA (isolated XDG_DATA_HOME) across dorsal + ADS + bombardier + chase
XDG_DATA_HOME="$PWD/build/qa/xdg" flock /tmp/iron-skies-gpu.lock \
  ./tools/capture_station_qa.sh --aircraft ju52-3m --all-stations --ads --bombardier

# 4. Full merge gate
./tools/run_gates.sh --changed main
```

Expected results:
- `dorsal` (`B-Stand`) spawns facing aft (`180°`, un-occluded) inside the corrugated *Wellblech*
  open dorsal ring behind the Perspex windscreen and animated `MG 15` (`75-rd` *Doppeltrommel* +
  `Kreiskorn` spider-web ring); sweeping across dead-6 at low elevation triggers clean tail-fin
  cutout; firing `75` rounds triggers `4.5 s` drum-swap animation/audio.
- `bombardier` (`Goerz Gv 219d`) renders a bright, unobstructed downward view of the terrain
  through the carved belly floor hatch (0% pitch-black blockage).
- Entering either `dorsal` or `bombardier` auto-engages Spec 0069 level autopilot.

## Risks and decisions

- Linked decisions locked in [ADR-0058](../adr/0058-ju52-3m-non-pilot-stations.md) and
  [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md).
- Carving the ventral belly hatch in `build_ju52.py` must be strictly recessed upward inside the
  existing flat fuselage bottom so the ONI 1943 side silhouette mask (`IoU 0.941`) is completely
  unchanged.

## Remaining work

- None (both non-pilot stations delivered, `ju52-3m_stations.glb` = `277.0 KB` / `4,918` tris, `B-Stand` `MG 15` w/ 75-rd *Doppeltrommel* facing aft clear of cutout, carved ventral *Bodenluke* floor hatch `Goerz Gv 219d` bombardier curing pitch-black view, live GPU QA PASS).

## Changelog

- 2026-12-25 — draft — Initial specification created from ADR-0046 and ADR-0058.
- 2026-12-25 — `feature/0096-0108-fleet-stations` — Completed Steps 1–5 (`startAzimuthDeg=180`, 15×75-rd *Doppeltrommel* drum reloads, carved ventral *Bodenluke* hatch, `ju52-3m_stations.glb`, live GPU QA PASS); marked **done**.
