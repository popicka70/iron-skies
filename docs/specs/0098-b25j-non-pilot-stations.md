# 0098 — North American B-25J Mitchell Non-Pilot Crew and Gunner Stations

**Status:** done
**Updated:** 2026-12-25
**Area:** aircraft data, combat, rendering, art, camera, tools

> **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [ADR-0049](../adr/0049-b25j-non-pilot-stations.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md),
> [`b25j/gunners.json`](../../game/assets/aircraft/b25j/gunners.json),
> [`b25j/bombing.json`](../../game/assets/aircraft/b25j/bombing.json),
> [`b25j/aircraft.json`](../../game/assets/aircraft/b25j/aircraft.json),
> [`b25j/validation.md`](../../game/assets/aircraft/b25j/validation.md),
> [`tools/blender/build_b25j.py`](../../tools/blender/build_b25j.py).

## Goal

Deliver historically accurate first-person 3D interiors, physical/collimated sights, articulated
exterior turrets, corrected Bendix dorsal & manual Bell M-7 tail fire-control parameters, 6-man
dual-role crew linkage, and Spec 0069 auto-level autopilot handoff across all **6 non-pilot stations**
(`5` defensive gun mounts / `7 × .50 AN/M2` barrels plus the framed glass-nose **Norden M-9**
bombardier station) on the North American B-25J-25-NC / RAF Mitchell Mk III (`HD358` NO-J).

## Current State

Measured from the codebase audit (#8), live visual audit (#11), and primary USAAF manuals
(ADR-0049):

- **Data defects in [`b25j/gunners.json`](../../game/assets/aircraft/b25j/gunners.json):**
  - `top` (`Bendix Model R / A-9`): wrongly sets `computingSight: true` (historically non-computing
    **N-6 / N-6A** reflector sight + backup ring-and-bead), overspeeds slew nearly `3×` (`90/90°/s`
    vs `12/33°/s`), and **omits twin vertical fin and cockpit greenhouse interrupter cones** (only a
    downward cone exists).
  - `tail` (`Bell M-7`, manually counterbalanced — `powered: false` is correct): clips arc to
    `[150, 210]` (`±30°`) / `[-30, 30]` vs historical **`[133, 227]` (`±47°`) / `[-45, 45]`** and
    under-loads ammo (`400` vs `600 rpg`).
  - `nose` (flexible glass-nose `.50`): wide `[-50, 50]` for a ball-socket cone (`[-40, 40]`) and
    under-loads ammo (`200` vs `300 rpg`).
  - `waist_l` & `waist_r` (staggered): tight `±60..120°` arcs vs `±50..130°` and `occlusion: []`.
- **Visual & 3D defects in `b25j_lod0.glb` and runtime cameras:**
  - All `5` exterior mounts are baked static (`0` animated `Turret_*`/`Gun_*` nodes); cameras float
    `+0.87–2.31 m` outside the hull (`waist_l/r` sit `0.06 m` near/inside uncarved `WaistWinBack`
    stickers with 8 glass tris).
  - `top` and `tail` interiors are blocked by solid `DorsalTurretCradle`/`DorsalGunnerHelmet`
    (`0.05 m`) and `TailTurretBulkhead` (`0.22 m`).
  - Bombardier nose view shows a black square over the horizon and a vertical pole clipping through
    the primitive `NordenSightHead` dummy and static `NoseGun`.

## Requirements and Constraints

- Implements [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md) and
  [ADR-0049](../adr/0049-b25j-non-pilot-stations.md) on top of
  [Spec 0095](0095-non-pilot-crew-stations-core.md).
- **Hero cockpit contract:** Preserve `build_b25j.py`'s existing `ExteriorStatic` flight-deck cutout
  ring contract for `b25j_cockpit.glb` (`Y in [2.128..3.513]`, `B25jCockpitSillY`).
- **Licensing (ADR-0015):** `tools/blender/build_b25j_stations.py`, `b25j_stations.glb`, and
  `tools/blender/build_b25j.py` remain **Protected** (`LICENSE-ASSETS.md`); data/C# remain MIT.
- **Zero-allocation & file-size ratchet (ADR-0007 / Spec 0039):** `0 B/frame` steady state; all C# /
  Python tool files `<= 1,200` lines.
- **Hardware locks & isolation:** Blender under `flock /tmp/iron-skies-blender.lock`; Godot GPU
  captures under `flock /tmp/iron-skies-gpu.lock` + isolated `XDG_DATA_HOME`.

## Target Configuration and 3D Assets

### Target `b25j/gunners.json` & Crew Manifest (`6` Crew, `6` Non-Pilot Stations)

All `5` defensive mounts fire `.50 M2` (`870 m/s`, `800 rpm`, `0.046 kg`, `beltId: "usaaf-50-bomber-m21"`,
`feedKind: "belt"`). Pilot retains `4` cheek package + `1` fixed starboard nose `.50` (`aircraft.json`)
and `N-3B` low-level sight in pilot seat (`RequiresLeavingPilotSeat = false`). All `6` non-pilot
stations set `RequiresLeavingPilotSeat = true`.

| Station | `CrewMemberId` | Pivot (Body m) | Count | Ammo (rpg) | Az / El (deg) | Slew (°/s) | Powered | Computing Sight | Sight Type | Key Occlusion Cones |
| --- | --- | --- |---:|---:| --- | --- | --- | --- | --- | --- |
| `bombardier` | `bombardier` | `[4.75, 0.0, -0.08]` | — | — | Norden M-9 / C-1 | — | — | — | `norden-m9` | Shared glass nose flat optical panel |
| `top` | `flight_engineer` | `[1.06, 0.0, -1.58]` | 2 | `400` | `[-180, 180]` / `[0, 85]` | `33 / 33` | `true` | **`false`** | **`n-6a`** | **Twin fins `[-0.93,±0.35,-0.05]` 12°**; down `[0,0,1]` 55°; cockpit fwd `[0.95,0,0.30]` 16° |
| `tail` | `tail_gunner` | `[-9.87, 0.0, -0.49]` | 2 | `600` | **`[133, 227]`** / **`[-45, 45]`** | `55 / 50` | `false` | `false` | **`n-8`** | Twin fins/elevators `[0.42,±0.90,0]` 14° |
| `waist_l` | `radio_operator` | `[-2.31, -0.80, -0.39]` | 1 | `200` | `[-130, -50]` / `[-30, 35]` | `45 / 45` | `false` | `false` | `ring-bead` | Port fin/tailplane `[-0.86,-0.50,0]` 14°; gull-wing TE `[0.76,-0.65,0]` 14°; own flap and wing `[0.346,-0.928,0.138]` 17.9°, `[0.547,-0.416,0.727]` 58.5° (spec 0119) |
| `waist_r` | `radio_operator` | `[-2.71, 0.80, -0.39]` | 1 | `200` | `[50, 130]` / `[-30, 35]` | `45 / 45` | `false` | `false` | `ring-bead` | Stbd fin/tailplane `[-0.86,0.50,0]` 14°; gull-wing TE `[0.76,0.65,0]` 14°; own flap and wing `[0.533,0.818,0.217]` 22.3°, `[0.284,0.959,0.009]` 7.8° (spec 0119) |
| `nose` | `bombardier` | `[4.71, 0.0, -0.11]` | 1 | `300` | `[-40, 40]` / `[-30, 30]` | `45 / 45` | `false` | `false` | `ring-bead` | Nose glazing frame rim |

### 3D Assets & Runtime Hookup

- **Interior builder (`tools/blender/build_b25j_stations.py` → `game/assets/aircraft/b25j/model/b25j_stations.glb`):**
  1. Shared framed Plexiglas glass nose (`bombardier` + `nose`): multi-pane faceted nose cone, ANA
     611/Bronze Green floor, kneeling pad, detailed **Norden M-9** bombsight over unobstructed flat
     optical glass (removing horizon black square & clipping pole), fixed starboard `.50 M2` breech
     against right wall, flexible center `.50 M2` in nose-tip rubber ball mount with ring-and-bead
     sight & floor ammo box.
  2. Forward Bendix Model R dorsal turret (`top`): standing deck directly behind flight deck, ribbed
     Plexiglas dome, twin `.50 M2` receivers, handlebar amplidyne grip w/ high-speed switch, centered
     **N-6A** collimated reflector sight + backup iron ring.
  3. Staggered waist tunnel (`waist_l`, `waist_r`): aft aluminum fuselage ribs, true open-framed
     staggered windows with wind-deflector lips, pintle `.50 M2` breeches, wall ammo cans, brass bags.
  4. Bell M-7 tail compartment (`tail`): compact crawled-into tail cone behind sloped bulletproof
     glass & wrap-around glazing, closely spaced counterbalanced twin `.50 M2` breeches, booster feed
     chutes, dual grips, and collimated **N-8** reflector sight.
- **Exterior articulation & cutaways (`tools/blender/build_b25j.py` + `AircraftVisual`):**
  Follow [Spec 0095](0095-non-pilot-crew-stations-core.md)'s canonical interior (`Station_<id>_Root`,
  `TurretYaw/Pitch_<id>`, `BarrelRecoil_<id>_<n>`, `EyeTrack/EyeAds_<id>`, `SightCombiner_<id>`) and
  articulated exterior `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes for all 5 mounts,
  carve true staggered waist window apertures without disturbing the hero cockpit ring contract, and
  tag `ExteriorHideCap_<id>` cutaways for `SetActiveCrewStation`.

## Plan

1. [x] **Update `b25j/gunners.json` (and optional `b25j/crew.json`):**
   - Apply 6-man `CrewMemberId` linkage (`bombardier` -> `bombardier` + `nose`; `radio_operator` ->
     `waist_l` + `waist_r`), flip `top` `computingSight: false`, set Bendix `33/33°/s` slew, widen
     Bell M-7 `tail` to `[133, 227]` / `[-45, 45]` and `600 rpg`, raise `nose` to `300 rpg`, and add
     twin-fin/cockpit/tailplane occlusion cones.
2. [x] **Upgrade exterior `tools/blender/build_b25j.py` (`b25j_lod0.glb`) & `AircraftVisual`:**
   - Separate articulated `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes and
     `ExteriorHideCap_<id>` tags for all 5 mounts, carve staggered waist apertures while preserving
     `b25j_cockpit.glb` compatibility, rebuild under `flock`, reimport, and verify
     `check_cockpit_geometry.py --aircraft b25j`, `check_gun_placement.py`, and
     `check_crew_stations.py`.
3. [x] **Build hero first-person stations (`tools/blender/build_b25j_stations.py` → `b25j_stations.glb`):**
   - Author all 4 compartment assemblies covering all 6 non-pilot stations via `gunner_station_kit.py`,
     bake PBR textures, and reimport.
4. [x] **Wire `b25j` station views, dual-role linkage & autopilot handoff:**
   - Connect `b25j_stations.glb` to `GunnerVisual`, `BombardierCameraRig`, and
     `AircraftVisual.SetActiveCrewStation`; confirm pilot `N-3B` stays in pilot seat while all 6
     non-pilot stations auto-engage Spec 0069 level autopilot.
5. [x] **Live GPU visual verification across all 6 stations + pilot cockpit non-regression & gates:**
   - Capture every station (compartment + ADS), bombardier nose, pilot cockpit non-regression shot,
     and exterior chase with slewing turrets; verify all gates pass.

## Acceptance and Verification

```bash
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b25j.py
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b25j_stations.py
XDG_DATA_HOME=/tmp/iron-skies-reimport-xdg godot --headless --path game --import
git checkout -- game/default_bus_layout.tres game/assets/terrain/*.import 2>/dev/null || true

python3 tools/check_gun_placement.py
python3 tools/check_crew_stations.py
python3 tools/validate_aircraft.py --aircraft b25j
python3 tools/check_cockpit_geometry.py --aircraft b25j --strict-controls
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "Gunner|FlightAssist|Bombing|B25j"
dotnet build game/IronSkies.Game.csproj

flock /tmp/iron-skies-gpu.lock env XDG_DATA_HOME=/tmp/iron-skies-qa-b25j \
  godot --path game scenes/Main.tscn -- --aircraft b25j --crew-station-test --screenshot-dir /tmp/iron-skies-qa-b25j/shots

./tools/run_gates.sh --changed origin/main
```

Expected:
- `check_gun_placement.py` and `check_cockpit_geometry.py --aircraft b25j --strict-controls`: `0`
  errors (`b25j_cockpit.glb` alignment 100% preserved).
- All 6 non-pilot stations render complete 3D interiors & sights; `bombardier` view has zero horizon
  square or clipping pole; `top` interrupts fire across both twin oval fins and cockpit roof.

## Risks and Decisions

- **Hero cockpit compatibility:** `build_b25j.py` carries a strict fuselage ring contract for
  `b25j_cockpit.glb` (`Y in [2.128..3.513]`); waist and turret cutouts stay strictly outside that
  cockpit zone and are verified by `check_cockpit_geometry.py`.
- **Manual Bell M-7 vs powered Bell M-6:** Keeping `tail` `powered: false` reflects real B-25J
  mechanics ([ADR-0049](../adr/0049-b25j-non-pilot-stations.md)).

## Remaining Work

- None (all 6 non-pilot stations delivered, `b25j_stations.glb` = `1.03 MiB` / `20,770` tris, `b25j_lod0.glb` = `43,352` tris, carved waist apertures, Round 2 live GPU QA PASS across `top` Track/ADS, `waist_l`, `tail`, `bombardier`, `nose`). Low-priority cosmetic polish: widen rectangular interior waist-wall flanges slightly to seal thin extreme-edge peripheral sky slivers.

## Changelog

- 2026-12-25 — proposed — Initial per-aircraft non-pilot crew & gunner stations spec for `b25j` implementing ADR-0046 and ADR-0049.
- 2026-12-25 — `feature/0096-0108-fleet-stations` — Completed all 6 stations (`b25j_stations.glb`, carved waist apertures, articulated turrets, ADR-0049 data/crew manifest, Round 2 live GPU QA PASS); marked **done**.
