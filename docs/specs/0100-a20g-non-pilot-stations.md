# 0100 — Douglas A-20G Havoc Non-Pilot Crew and Gunner Stations

**Status:** done
**Updated:** 2026-12-25
**Area:** aircraft data, combat, rendering, art, camera, tools

> **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [ADR-0051](../adr/0051-a20g-non-pilot-stations.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md),
> [`a20g/gunners.json`](../../game/assets/aircraft/a20g/gunners.json),
> [`a20g/bombing.json`](../../game/assets/aircraft/a20g/bombing.json),
> [`a20g/aircraft.json`](../../game/assets/aircraft/a20g/aircraft.json),
> [`a20g/validation.md`](../../game/assets/aircraft/a20g/validation.md),
> [`tools/blender/build_a20g.py`](../../tools/blender/build_a20g.py).

## Goal

Deliver historically accurate first-person 3D interiors, physical/collimated sights, articulated
exterior turret/gun nodes, 2-man dual-station rear-gunner linkage, dorsal antenna-mast sightline
clearance, and Spec 0069 auto-level autopilot handoff across the **2 defensive gunner stations**
(`Martin 250CE-10` dorsal twin-`.50` turret + flexible `.50` ventral tunnel gun) on the solid-nose
Douglas A-20G-35-DO Havoc (`43-9701` 5H-H), while keeping pilot-operated nose gunnery and `N-3B`
low-level bombing strictly in the forward pilot seat.

## Current State

Measured from the codebase audit (#8), live visual audit (#11), and primary USAAF manuals
(ADR-0051):

- **Data & metadata defects:**
  - Block-label drift: [`a20g/aircraft.json`](../../game/assets/aircraft/a20g/aircraft.json) and
    [`a20g/validation.md`](../../game/assets/aircraft/a20g/validation.md) title the airframe
    `A-20G-20-DO` while [`build_a20g.py`](../../tools/blender/build_a20g.py) and
    [`a20g/gunners.json`](../../game/assets/aircraft/a20g/gunners.json) identify `A-20G-35-DO`
    `43-9701`.
  - No `CrewMemberId` linkage between `dorsal` and `ventral`, allowing AI to fire both isolated aft
    stations simultaneously despite the standard 9th AF ETO 2-man crew.
  - `dorsal` (`Martin 250CE-10`): misses `-5°` depression (`[0, 85]`), overspeeds slew (`60/50°/s`
    vs `40/38°/s`), and omits forward pilot-canopy/propeller occlusion cones (its `14°` tall-fin aft
    cone is already present and good).
  - `ventral` (`.50` tunnel gun): overly wide `[145, 215]` / `[-50, 0]` for a narrow belly tunnel
    (real: `[155, 205]` / `[-45, -5]`) and carries `350` vs `400 rds` (AN 01-40AL).
  - [`a20g/bombing.json`](../../game/assets/aircraft/a20g/bombing.json) (`posture: "pilot"`,
    `sightVariantId: "n-3b"`, `autopilot: "None"`, `isGlazedNose: false`) is **already historically
    accurate** (solid 6-gun attack nose; zero bombardier station).
- **Visual & 3D defects in `a20g_lod0.glb` and runtime cameras:**
  - Live `dorsal` capture (#11) shows a **thick black vertical `AntennaMast`/wire (`0.31 m` ahead)
    slicing dead-center down the crosshair**, with the camera perched `+0.87 m` above an uncarved
    spine over culled `DorsalGunnerHelmet` (`0.14 m`) and `DorsalTurretCradle`.
  - `ventral` floats `+0.87 m` beneath an uncarved belly hatch (`0.04 m` `ExteriorGunMetal` hit) with
    zero tunnel interior or gun visible.
  - Both mounts are static in `ExteriorGunMetal` (`0` animated `Turret_*`/`Gun_*` nodes).

## Requirements and Constraints

- Implements [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md) and
  [ADR-0051](../adr/0051-a20g-non-pilot-stations.md) on top of
  [Spec 0095](0095-non-pilot-crew-stations-core.md).
- **Hero cockpit contract:** Preserve `build_a20g.py`'s `ExteriorStatic` pilot cockpit cutout
  contract for `a20g_cockpit.glb` (including the `+0.2104 m` `COG_Z_SHIFT`).
- **Licensing (ADR-0015):** `tools/blender/build_a20g_stations.py`, `a20g_stations.glb`, and
  `tools/blender/build_a20g.py` remain **Protected** (`LICENSE-ASSETS.md`); data/C# remain MIT.
- **Zero-allocation & file-size ratchet (ADR-0007 / Spec 0039):** `0 B/frame` steady state; all C# /
  Python tool files `<= 1,200` lines.
- **Hardware locks & isolation:** Blender under `flock /tmp/iron-skies-blender.lock`; Godot GPU
  captures under `flock /tmp/iron-skies-gpu.lock` + isolated `XDG_DATA_HOME`.

## Target Configuration and 3D Assets

### Target `a20g/gunners.json` & Crew Manifest (`2` Crew, `2` Non-Pilot Stations)

Both defensive mounts fire `.50 M2` (`870 m/s`, `800 rpm`, `0.046 kg`, `beltId: "usaaf-50-bomber-m21"`,
`feedKind: "belt"`). Pilot retains all `6 × .50` fixed nose guns (`350 rpg`) and `N-3B` dive/skip
bombing from the pilot seat (`RequiresLeavingPilotSeat = false`). Both aft gunner stations share
`CrewMemberId = "rear_gunner"` and set `RequiresLeavingPilotSeat = true`.

| Station | `CrewMemberId` | Pivot (Body m) | Count | Ammo (rpg) | Az / El (deg) | Slew (°/s) | Powered | Computing Sight | Sight Type | Key Occlusion Cones |
| --- | --- | --- |---:|---:| --- | --- | --- | --- | --- | --- |
| `dorsal` | `rear_gunner` | `[-2.29, 0.0, -1.25]` | 2 | `400` | `[-180, 180]` / **`[-5, 85]`** | **`40 / 38`** | `true` | `false` | **`n-6`** | Tall vertical fin `[-1,0,-0.15]` 14°; down `[0,0,1]` 55°; **canopy/props `[0.96,±0.25,0.08]` 14°**; own wing, fin and propellers: spec 0119, values in `gunners.json` |
| `ventral` | `rear_gunner` | `[-0.95, 0.0, 0.77]` | 1 | **`400`** | **`[155, 205]`** / **`[-45, -5]`** | `40 / 40` | `false` | `false` | `ring-bead` | Belly up `[0,0,-1]` 55°; tunnel cheek walls |

### 3D Assets & Runtime Hookup

- **Interior builder (`tools/blender/build_a20g_stations.py` → `game/assets/aircraft/a20g/model/a20g_stations.glb`):**
  Constructs one unified isolated aft fuselage gunner bay (ANA 611 Interior Green, sealed forward by
  the rear bomb-bay bulkhead with radio rack and bare tailcone stringers behind):
  1. Upper **Martin 250CE-10** dorsal turret (`dorsal`): multi-panel blown Plexiglas dome seated on
     the widened upper collar, twin `.50 M2` breeches, twin 400-rd ANA 611 ammo boxes, dual twist/rock
     electric grips, and centered collimated **N-6** reflector sight.
  2. Lower crawl-down ventral tunnel station (`ventral`): darkened lower belly trough beneath the
     dorsal ring, carved hinged/glazed ventral blister port looking downward-aft, cradled single
     `.50 M2` with spade grips, ring-and-bead iron sight, sidewall 400-rd box/chute, and brass bag.
- **Exterior articulation & cutaways (`tools/blender/build_a20g.py` + `AircraftVisual`):**
  Follow [Spec 0095](0095-non-pilot-crew-stations-core.md)'s canonical interior (`Station_<id>_Root`,
  `TurretYaw/Pitch_<id>`, `BarrelRecoil_<id>_<n>`, `EyeTrack/EyeAds_<id>`, `SightCombiner_<id>`) and
  articulated exterior `ExteriorTurretYaw_dorsal`/`ExteriorTurretPitch_dorsal` and
  `ExteriorTurretYaw_ventral`/`ExteriorTurretPitch_ventral` nodes, carve physical dorsal collar and
  ventral tunnel port openings (well aft of `a20g_cockpit.glb`), ensure dorsal radio `AntennaMast`
  (`s = 5.15`) never obstructs the dorsal eye-box/crosshair, and tag `ExteriorHideCap_dorsal` /
  `ExteriorHideCap_ventral` cutaways for `SetActiveCrewStation`.

## Plan

1. [x] **Update `a20g/gunners.json`, `a20g/aircraft.json`, and `a20g/validation.md`:**
   - Unify variant display/metadata to `Douglas A-20G-35-DO Havoc` (`43-9701`) without changing any
     flight-model coefficients or takeoff goldens.
   - Link `dorsal` and `ventral` under shared `CrewMemberId = "rear_gunner"`, update `dorsal`
     elevation `[-5, 85]`, slew `40/38°/s`, and forward canopy/propeller occlusion cones, and update
     `ventral` arc `[155, 205]` / `[-45, -5]` and `400 rds`.
2. [x] **Upgrade exterior `tools/blender/build_a20g.py` (`a20g_lod0.glb`) & `AircraftVisual`:**
   - Separate articulated `ExteriorTurretYaw_dorsal`/`ExteriorTurretPitch_dorsal` and
     `ExteriorTurretYaw_ventral`/`ExteriorTurretPitch_ventral` nodes plus `ExteriorHideCap_*` tags,
     carve dorsal ring and ventral hatch openings, verify dorsal antenna mast clears turret sightline,
     preserve `a20g_cockpit.glb` compatibility, rebuild under `flock`, reimport, and run
     `check_cockpit_geometry.py --aircraft a20g`, `check_gun_placement.py`, and
     `check_crew_stations.py`.
3. [x] **Build hero first-person aft bay (`tools/blender/build_a20g_stations.py` → `a20g_stations.glb`):**
   - Author the unified isolated aft dorsal + ventral compartment via `gunner_station_kit.py`, bake
     PBR textures, and reimport.
4. [x] **Wire `a20g` station views, 2-man dual-station linkage & autopilot handoff:**
   - Connect `a20g_stations.glb` to `GunnerVisual` and `AircraftVisual.SetActiveCrewStation`; verify
     `rear_gunner` mutual exclusion (AI never fires dorsal and ventral simultaneously; `Killed`
     disables both), Spec 0069 auto-level handoff on entering `dorsal`/`ventral`, and pilot-only
     `N-3B` bombing (`V` bomb-bay view / pilot sight never claims a nonexistent bombardier nose).
5. [x] **Live GPU visual verification across both gunner stations + pilot cockpit non-regression & gates:**
   - Capture `dorsal` (compartment + ADS forward/aft proving zero aerial-mast bisection), `ventral`
     (compartment + ADS downward-aft through carved belly port), pilot cockpit non-regression, and
     exterior articulated chase; run gates.

## Acceptance and Verification

```bash
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_a20g.py
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_a20g_stations.py
XDG_DATA_HOME=/tmp/iron-skies-reimport-xdg godot --headless --path game --import
git checkout -- game/default_bus_layout.tres game/assets/terrain/*.import 2>/dev/null || true

python3 tools/check_gun_placement.py
python3 tools/check_crew_stations.py
python3 tools/validate_aircraft.py --aircraft a20g
python3 tools/check_cockpit_geometry.py --aircraft a20g --strict-controls
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "Gunner|FlightAssist|Bombing|A20g"
dotnet build game/IronSkies.Game.csproj

flock /tmp/iron-skies-gpu.lock env XDG_DATA_HOME=/tmp/iron-skies-qa-a20g \
  godot --path game scenes/Main.tscn -- --aircraft a20g --crew-station-test --screenshot-dir /tmp/iron-skies-qa-a20g/shots

./tools/run_gates.sh --changed origin/main
```

Expected:
- `check_gun_placement.py` and `check_cockpit_geometry.py --aircraft a20g --strict-controls`: `0`
  errors (`a20g_cockpit.glb` alignment 100% preserved).
- `dorsal` renders Martin 250CE-10 interior + N-6 sight with zero vertical antenna-mast bisection
  and interrupts fire across the tall vertical fin and forward canopy/props.
- `ventral` looks cleanly downward-aft through the carved belly blister with `.50 M2` breech and
  ring-and-bead sight.
- `rear_gunner` dual-role linkage enforces mutual AI exclusivity and shared casualty state.

## Risks and Decisions

- **2-man ETO crew lock:** Locking `rear_gunner` across both aft stations reflects 9th AF 416th BG
  practice over the cramped 3-man alternate ([ADR-0051](../adr/0051-a20g-non-pilot-stations.md)).
- **Hero cockpit compatibility:** Dorsal and ventral cutouts stay strictly behind the bomb bay,
  preserving `a20g_cockpit.glb` and `+0.2104 m` `COG_Z_SHIFT`.

## Remaining Work

- None (both aft gunner stations delivered, `a20g_stations.glb` = `456.6 KB` / `8,578` tris, `a20g_lod0.glb` = `48,098` tris preserving `COG_Z_SHIFT = +0.2104 m`, `A-20G-35-DO` unified across `aircraft.json`/`validation.md`/`Gallery.Roster.cs`, dorsal aerial mast cleared, ventral belly aperture carved, Round 2 live GPU QA PASS).

## Changelog

- 2026-12-25 — proposed — Initial per-aircraft non-pilot crew & gunner stations spec for `a20g` implementing ADR-0046 and ADR-0051.
- 2026-12-25 — `feature/0096-0108-fleet-stations` — Completed both aft stations (`a20g_stations.glb`, dorsal mast offset, carved ventral aperture, 2-man `rear_gunner` linkage, ADR-0051 unification, Round 2 live GPU QA PASS); marked **done**.
