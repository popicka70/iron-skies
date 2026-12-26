# 0097 — Consolidated B-24J Liberator Non-Pilot Crew and Gunner Stations

**Status:** done
**Updated:** 2026-12-25
**Area:** aircraft data, combat, rendering, art, camera, tools

> **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [ADR-0048](../adr/0048-b24j-non-pilot-stations.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md),
> [`b24j/gunners.json`](../../game/assets/aircraft/b24j/gunners.json),
> [`b24j/bombing.json`](../../game/assets/aircraft/b24j/bombing.json),
> [`b24j/validation.md`](../../game/assets/aircraft/b24j/validation.md),
> [`tools/blender/build_b24j.py`](../../tools/blender/build_b24j.py).

## Goal

Deliver historically accurate first-person 3D turret/compartment interiors, physical/collimated sights,
synchronized `BallTurretLift` retractable ball-turret kinematics and gear-down firing lockout,
articulated exterior turrets, corrected `gunners.json` parameters, and an unobstructed enclosed
under-turret **Norden M-9** bombardier nose across all **7 non-pilot stations** (`6` gun mounts /
`10 × .50 AN/M2` barrels + bombardier) on the Consolidated B-24J-155-CO Liberator (`44-40250` RN-O).

## Current State

Measured from the codebase audit (#8), live visual audit (#11), and primary USAAF documentation
(ADR-0048):

- **Data defects in [`b24j/gunners.json`](../../game/assets/aircraft/b24j/gunners.json):**
  - `ball` (`Sperry A-13`): **omits `computingSight: true`** (historically **Sperry K-4** gyro
    computing sight!), clips elevation to `[-89, -5]` (blocking level fire at `0°`), overspeeds slew
    (`55/55°/s` vs AN 11-45G-1 `45/30°/s`), has `occlusion: []`, and under-loads ammo (`200` vs
    `500 rpg`).
  - `top` (`Martin 250CE-13 / A-3D`): clips elevation to `[5, 85]` (missing `-5°` depression),
    overspeeds slew (`70/65°/s` vs `40/38°/s`), uses a single dead-aft `12°` cone that **misses the
    B-24's twin oval vertical fins**, and under-loads ammo (`200` vs `400 rpg`).
  - `nose` & `tail` (`Consolidated A-6B`): clip max elevation to `+40°/+45°` vs `+70°`, overspeed
    azimuth slew (`55` vs `45°/s`), nose az `±65°` slightly wide vs `±61°`, and under-load ammo
    (`200` vs `400 rpg`).
  - `waist_l` & `waist_r` (staggered K-6): zero twin-fin/Davis-wing occlusion, `200` vs `250 rpg`.
- **Visual & 3D defects in `b24j_lod0.glb` and runtime cameras:**
  - `BallTurret` exterior sphere is single-sided (`0.49 m BACK CULLED` from inside); `BallTurretLift`
    only translates Y with landing gear (never rotates yaw/pitch), `GunnerCameraRig.cs:60` ignores
    `BallTurretLift` height completely, and no stowage firing lockout exists.
  - All other 5 mounts are static in `ExteriorGunMetal`; cameras float `+0.91–2.31 m` outside the
    hull; waist windows are uncarved 8-tri stickers; nose/top/tail contain opaque dummy heads/cradles.
  - Bombardier view (`bombing.json` `hasExteriorCutout: false`) renders a primitive floating black
    torus + cylinder + brown box suspended in empty air because the single-sided exterior nose culls.

## Requirements and Constraints

- Implements [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md) and
  [ADR-0048](../adr/0048-b24j-non-pilot-stations.md) on top of
  [Spec 0095](0095-non-pilot-crew-stations-core.md).
- **Licensing (ADR-0015):** `tools/blender/build_b24j_stations.py`, `b24j_stations.glb`, and
  `tools/blender/build_b24j.py` remain **Protected** (`LICENSE-ASSETS.md`); data/C# remain MIT.
- **Zero-allocation & file-size ratchet (ADR-0007 / Spec 0039):** `0 B/frame` steady state; all C# /
  Python tool files `<= 1,200` lines.
- **Hardware locks & isolation:** Blender under `flock /tmp/iron-skies-blender.lock`; Godot GPU
  captures under `flock /tmp/iron-skies-gpu.lock` + isolated `XDG_DATA_HOME`.

## Target Configuration and 3D Assets

### Target `b24j/gunners.json` & Crew Manifest (`10` Crew, `7` Non-Pilot Stations)

All `6` mounts use `.50 M2` (`870 m/s`, `800 rpm`, `0.046 kg`, `beltId: "usaaf-50-bomber-m21"`,
`feedKind: "belt"`). Every non-pilot station sets `RequiresLeavingPilotSeat = true`.

| Station | `CrewMemberId` | Pivot (Body m) | Count | Ammo (rpg) | Az / El (deg) | Slew (°/s) | Powered | Computing Sight | Sight Type | Key Occlusion Cones / Interlocks |
| --- | --- | --- |---:|---:| --- | --- | --- | --- | --- | --- |
| `bombardier` | `bombardier` | `[6.65, 0.0, 0.92]` | — | — | Norden M-9 / C-1 | — | — | — | `norden-m9` | Enclosed chin glazing below A-6B ring (`hasExteriorCutout: true`) |
| `nose` | `nose_gunner` | `[7.18, 0.0, 0.14]` | 2 | `400` | `[-61, 61]` / `[-40, 70]` | `45 / 50` | `true` | `false` | `n-6a` | Nose rim / gear doors `[0.20,0,0.98]` 18° |
| `top` | `flight_engineer` | `[2.02, 0.0, -1.42]` | 2 | `400` | `[-180, 180]` / `[-5, 85]` | `40 / 38` | `true` | `false` | `n-6` | **Twin fins `[-0.93,±0.34,-0.14]` 11°**; down `[0,0,1]` 55°; cockpit/props `[0.92,±0.34,0.16]` 13°; own wing, fin and propellers: spec 0119, values in `gunners.json` |
| `ball` | `ball_gunner` | `[-4.50, 0.0, 1.75]` (lowered ball, spec 0119) | 2 | `500` | `[-180, 180]` / `[-89, 0]` | `45 / 30` | `true` | **`true`** | **`sperry-k4`** | Up `[0,0,-1]` 55°; props `[0.85,±0.50,-0.10]` 12°; **`BallTurretLift` stowed-gear lockout** |
| `waist_l` | `waist_gunner_l` | `[-6.66, -1.18, -0.29]` | 1 | `250` | `[-130, -50]` / `[-30, 35]` | `45 / 45` | `false` | `false` | `ring-bead` | Port fin/tailplane `[-0.86,-0.50,0]` 15°; wing TE `[0.75,-0.62,-0.22]` 14°; own skin and flap: spec 0119, values in `gunners.json` |
| `waist_r` | `radio_operator` | `[-6.26, 1.18, -0.29]` | 1 | `250` | `[50, 130]` / `[-30, 35]` | `45 / 45` | `false` | `false` | `ring-bead` | Stbd fin/tailplane `[-0.86,0.50,0]` 15°; wing TE `[0.75,0.62,-0.22]` 14°; own skin and flap: spec 0119, values in `gunners.json` |
| `tail` | `tail_gunner` | `[-11.98, 0.0, 0.13]` | 2 | `400` | `[115, 245]` / `[-40, 70]` | `45 / 50` | `true` | `false` | `n-6a` | Twin fins/tailplane `[0.42,±0.90,0]` 15° |

### 3D Assets & Runtime Hookup

- **Interior builder (`tools/blender/build_b24j_stations.py` → `game/assets/aircraft/b24j/model/b24j_stations.glb`):**
  1. Under-turret bombardier chin bay (Zinc Chromate / Dull Dark Green, A-6B bearing ring visible
     overhead, sloped glazing + flat optical panel, detailed Norden M-9 bombsight, kneeling pad).
  2. Consolidated A-6B nose & tail turrets (rounded/slab-framed Plexiglas, flat bulletproof front
     glass, staggered outboard twin `.50` breeches, bi-fold rear entry doors, hydraulic column, N-6A/N-8
     collimated reflector).
  3. Martin 250CE-13 "high-hat" dorsal turret (cylindrical dome, rotating steel armor collar, twin
     `.50` receivers, twist/rock grips, central N-6 sight).
  4. Retractable Sperry A-13 ball turret (inward-facing 44-in cast ball parented to `BallTurretLift`,
     twin hydraulic retraction yoke arms + overhead feed chutes visible, armored viewing disc, live
     collimated **Sperry K-4** gyro reticle, gimbal-safe pitch basis).
  5. Tall slab-sided staggered waist compartment (`waist_r` fwd of `waist_l`, bomb-bay catwalk ahead,
     framed K-6 windows, `.50` breeches, ring-and-bead sights, brass bags).
- **Exterior articulation & cutaways (`tools/blender/build_b24j.py` + `AircraftVisual`):**
  Export canonical [Spec 0095](0095-non-pilot-crew-stations-core.md) interior (`Station_<id>_Root`,
  `TurretYaw/Pitch_<id>`, `BarrelRecoil_<id>_<n>`, `EyeTrack/EyeAds_<id>`, `SightCombiner_<id>`) and
  articulated exterior `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes for all 6 stations
  (upgrading `BallTurret*` under `BallTurretLift` to yaw/pitch) plus `ExteriorHideCap_<id>` tags,
  carve lower bombardier nose and staggered waist openings, fix single-sided ball sphere, and wire
  `BallTurretLift` vertical offset into `GunnerCameraRig` and `GunnerSystem.Kinematics` stowed-gear
  lockout.

## Plan

1. [x] **Update `b24j/gunners.json`, optional `b24j/crew.json`, and `b24j/bombing.json`:**
   - Apply exact 10-man `CrewMemberId` map, `ball` `computingSight: true` (`sperry-k4`), corrected
     A-6B/Martin/Sperry arcs, slew rates, AN 01-5E ammo capacities, and twin-fin occlusion cones.
   - Set `b24j/bombing.json` `hasExteriorCutout: true` once the exterior nose cutout lands.
2. [x] **Upgrade exterior `tools/blender/build_b24j.py` (`b24j_lod0.glb`) & `BallTurretLift` sync:**
   - Separate articulated `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes and
     `ExteriorHideCap_<id>` tags for all 6 mounts, carve bombardier nose and waist openings, make
     `BallTurret` double-sided, rebuild under `flock`, reimport, and wire `BallTurretLift` offset +
     stowed-gear firing lockout into `GunnerCameraRig` & `GunnerSystem`.
3. [x] **Build hero first-person stations (`tools/blender/build_b24j_stations.py` → `b24j_stations.glb`):**
   - Author all 7 non-pilot station interiors via `gunner_station_kit.py` (fixing empty-air bombardier
     and culled ball views), bake PBR textures, and reimport.
4. [x] **Wire `b24j` station rendering, K-4 ball sight & autopilot handoff:**
   - Connect `b24j_stations.glb` to `GunnerVisual`, `BombardierCameraRig`, and
     `AircraftVisual.SetActiveCrewStation`; verify gear-retracted vs gear-extended ball turret state
     and Spec 0069 auto-level handoff.
5. [x] **Live GPU visual verification across all 7 stations + gear stowage check & gate sweep:**
   - Capture every station (compartment + ADS), bombardier nose, ball turret deployed vs retracted,
     and exterior chase with slewing turrets; verify all gates pass.

## Acceptance and Verification

```bash
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b24j.py
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b24j_stations.py
XDG_DATA_HOME=/tmp/iron-skies-reimport-xdg godot --headless --path game --import
git checkout -- game/default_bus_layout.tres game/assets/terrain/*.import 2>/dev/null || true

python3 tools/check_gun_placement.py
python3 tools/check_crew_stations.py
python3 tools/validate_aircraft.py --aircraft b24j
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "Gunner|FlightAssist|Bombing|B24j"
dotnet build game/IronSkies.Game.csproj

flock /tmp/iron-skies-gpu.lock env XDG_DATA_HOME=/tmp/iron-skies-qa-b24j \
  godot --path game scenes/Main.tscn -- --aircraft b24j --crew-station-test --screenshot-dir /tmp/iron-skies-qa-b24j/shots

./tools/run_gates.sh --changed origin/main
```

Expected:
- `check_gun_placement.py`: `0` errors across all 6 `b24j` mounts (`10` barrels).
- `ball` tracks `BallTurretLift` height cleanly when gear cycles, locks out fire when stowed, renders
  an intact inward-facing sphere with live `Sperry K-4` gyro sight, and never clips through belly skin.
- `bombardier` renders an enclosed under-turret nose bay (zero floating primitives in empty air).
- `top` interrupts fire across both twin oval vertical fins.

## Risks and Decisions

- **Retractable ball camera continuity:** If the player sits inside `ball` when landing gear extends,
  the interior sphere and eye translate upward smoothly with `BallTurretLift` into the fuselage bay
  and display diegetic stowed lockout (never snapping the camera into empty air).
- **10-man ETO crew split:** Dedicated `nose_gunner` vs `bombardier` follows 8th AF 445th BG standard
  ([ADR-0048](../adr/0048-b24j-non-pilot-stations.md)).

## Remaining Work

- None (all 7 non-pilot stations delivered, `b24j_stations.glb` = `1.23 MiB` / `25,230` tris, `b24j_lod0.glb` = `49,727` tris, carved belly/chin/waist apertures, live `BallTurretLift` sync, Round 2 live GPU QA PASS across `ball`, carved `bombardier` chin bay, `waist_l`, `nose`, `top`, `tail`). Low-priority cosmetic polish: widen rectangular interior waist-wall flanges slightly to seal thin extreme-edge peripheral sky slivers.

## Changelog

- 2026-12-25 — proposed — Initial per-aircraft non-pilot crew & gunner stations spec for `b24j` implementing ADR-0046 and ADR-0048.
- 2026-12-25 — `feature/0096-0108-fleet-stations` — Completed all 7 stations (`b24j_stations.glb`, carved exterior apertures, articulated turrets + `BallTurretLift`, ADR-0048 data/crew manifest, Round 2 live GPU QA PASS); marked **done**.
