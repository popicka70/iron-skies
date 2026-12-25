# 0099 — Martin B-26B Marauder Non-Pilot Crew and Gunner Stations

**Status:** done
**Updated:** 2026-12-25
**Area:** aircraft data, combat, rendering, art, camera, tools

> **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [ADR-0050](../adr/0050-b26b-non-pilot-stations.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md),
> [`b26b/gunners.json`](../../game/assets/aircraft/b26b/gunners.json),
> [`b26b/bombing.json`](../../game/assets/aircraft/b26b/bombing.json),
> [`b26b/aircraft.json`](../../game/assets/aircraft/b26b/aircraft.json),
> [`b26b/validation.md`](../../game/assets/aircraft/b26b/validation.md),
> [`tools/blender/build_b26b.py`](../../tools/blender/build_b26b.py).

## Goal

Deliver historically accurate first-person 3D interiors, physical/collimated sights, articulated
exterior turrets, corrected **hydraulically boosted Bell M-6** tail and Martin 250CE dorsal
parameters, clean removal of the dorsal antenna-mast sightline blocker, and Spec 0069 auto-level
autopilot handoff across all **6 non-pilot stations** (`5` defensive gun mounts / `7 × .50 AN/M2`
barrels plus the bullet-nose **Norden M-9** bombardier station) on the Martin B-26B-55-MA Marauder
(`42-96142` *"Dee-Feater"*).

## Current State

Measured from the codebase audit (#8), live visual audit (#11), and primary USAAF documentation
(ADR-0050):

- **Data defects in [`b26b/gunners.json`](../../game/assets/aircraft/b26b/gunners.json):**
  - `tail` (`Bell Type M-6`): **wrongly marked `powered: false`** (B-26B-20 through B-26B-55 used
    the Bell-Sundstrand **hydraulically boosted** M-6 turret, `35°/s`, `±45°` cone, `N-8` reflector
    sight!), clips arc to `[150, 210]` / `[-30, 30]`, overspeeds slew (`60/60°/s`), and under-loads
    ammo (`400` vs `800 rpg` via aft booster tracks).
  - `top` (`Martin 250CE`): wrongly sets `computingSight: true` (1944 B-26B-55 used non-computing
    `N-6` reflector sight), misses `-5°` depression (`[0, 89]`), overspeeds slew (`90/90°/s` vs
    `40/38°/s`), and **omits tall vertical fin and forward cockpit/propeller occlusion cones**.
  - `waist_l` & `waist_r`: tight `±60..120°` arcs vs `±50..130°`, `occlusion: []`, `200` vs `240 rpg`,
    plus misleading note claiming waist guns *"represent the ventral tunnel gun"* (ventral tunnel was
    deleted from B-26B-10-MA onward).
  - `nose` (flexible glass-nose `.50`): `[-50, 50]` slightly wide (`[-40, 40]`), `200` vs `270 rpg`.
  - [`b26b/validation.md`](../../game/assets/aircraft/b26b/validation.md) mentions B-26B-25-MA paint
    while [`build_b26b.py`](../../tools/blender/build_b26b.py) builds **B-26B-55-MA `42-96142`**.
- **Visual & 3D defects in `b26b_lod0.glb` and runtime cameras:**
  - Live `top` gunner capture (#11) shows a thick vertical black `AntennaMast`/aerial wire bisecting
    the crosshair; `DorsalGunnerHelmet` (`0.06 m`) and `DorsalTurretCradle` block the pivot.
  - All `5` mounts are static (`0` animated `Turret_*`/`Gun_*` nodes); cameras float `+0.87–2.31 m`
    outside the hull; waist hatches are uncarved `WaistWinBack` stickers.
  - Bombardier view is **60% blocked** by a primitive black cube + grey cylinder (`NordenSightHead`
    dummy).

## Requirements and Constraints

- Implements [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md) and
  [ADR-0050](../adr/0050-b26b-non-pilot-stations.md) on top of
  [Spec 0095](0095-non-pilot-crew-stations-core.md).
- **Hero cockpit contract:** Preserve `build_b26b.py`'s existing `ExteriorStatic` flight-deck cutout
  ring contract for `b26b_cockpit.glb` (`Y in [1.40, 2.56]`, `B26bCockpitSillY`).
- **Licensing (ADR-0015):** `tools/blender/build_b26b_stations.py`, `b26b_stations.glb`, and
  `tools/blender/build_b26b.py` remain **Protected** (`LICENSE-ASSETS.md`); data/C# remain MIT.
- **Zero-allocation & file-size ratchet (ADR-0007 / Spec 0039):** `0 B/frame` steady state; all C# /
  Python tool files `<= 1,200` lines.
- **Hardware locks & isolation:** Blender under `flock /tmp/iron-skies-blender.lock`; Godot GPU
  captures under `flock /tmp/iron-skies-gpu.lock` + isolated `XDG_DATA_HOME`.

## Target Configuration and 3D Assets

### Target `b26b/gunners.json` & Crew Manifest (`7` Crew, `6` Non-Pilot Stations)

All `5` defensive mounts fire `.50 M2` (`870 m/s`, `800 rpm`, `0.046 kg`, `beltId: "usaaf-50-bomber-m21"`,
`feedKind: "belt"`). Pilot retains `4` fixed side package `.50` guns (`aircraft.json`) and `N-3B`
sight in pilot seat (`RequiresLeavingPilotSeat = false`). All `6` non-pilot stations set
`RequiresLeavingPilotSeat = true`.

| Station | `CrewMemberId` | Pivot (Body m) | Count | Ammo (rpg) | Az / El (deg) | Slew (°/s) | Powered | Computing Sight | Sight Type | Key Occlusion Cones |
| --- | --- | --- |---:|---:| --- | --- | --- | --- | --- | --- |
| `bombardier` | `bombardier` | `[6.15, 0.0, -0.06]` | — | — | Norden M-9 / C-1 | — | — | — | `norden-m9` | Cigar-nose flat optical panel |
| `top` | `dorsal_gunner` | `[-5.26, 0.0, -1.10]` | 2 | `400` | `[-180, 180]` / `[-5, 85]` | `40 / 38` | `true` | **`false`** | **`n-6`** | **Tall vertical fin `[-0.98,0,-0.18]` 13°**; down `[0,0,1]` 55°; fwd canopy/props `[0.95,±0.28,0.14]` 13° |
| `tail` | `tail_gunner` | `[-10.35, 0.0, -0.12]` | 2 | **`800`** | **`[135, 225]`** / **`[-45, 45]`** | **`35 / 35`** | **`true`** | `false` | **`n-8`** | Tailplane/fin edges `[0.45,±0.89,0]` 14° |
| `waist_l` | `radio_operator` | `[-5.87, -1.08, -0.18]` | 1 | `240` | `[-130, -50]` / `[-35, 35]` | `45 / 45` | `false` | `false` | `ring-bead` | Tailplane `[-0.86,-0.50,0]` 14°; high-wing TE `[0.75,-0.64,-0.18]` 14° |
| `waist_r` | `waist_gunner_r` | `[-5.87, 1.08, -0.18]` | 1 | `240` | `[50, 130]` / `[-35, 35]` | `45 / 45` | `false` | `false` | `ring-bead` | Tailplane `[-0.86,0.50,0]` 14°; high-wing TE `[0.75,0.64,-0.18]` 14° |
| `nose` | `bombardier` | `[5.94, 0.0, 0.11]` | 1 | `270` | `[-40, 40]` / `[-30, 30]` | `45 / 45` | `false` | `false` | `ring-bead` | Cigar-nose glazing rim |

### 3D Assets & Runtime Hookup

- **Interior builder (`tools/blender/build_b26b_stations.py` → `game/assets/aircraft/b26b/model/b26b_stations.glb`):**
  1. Shared bullet-nose compartment (`bombardier` + `nose`): multi-pane cigar Plexiglas cone, ANA 611
     interior deck, detailed **Norden M-9** bombsight over unobstructed flat lower optical panel
     (eliminating the 60%-blocking black cube/cylinder), nose-tip ball-socket `.50 M2`, spade grips,
     ring-and-bead sight, and nose ammo box.
  2. Martin 250CE dorsal turret (`top`): ribbed Plexiglas dome + rotating lower armor skirt, twin
     `.50 M2` breeches, lower-front 400-rd boxes w/ boosters, dual electric twist/rock grips, central
     collimated **N-6** reflector sight; unobstructed forward view clear of dorsal aerial mast.
  3. Recessed waist bay (`waist_l`, `waist_r`): circular-section aluminum fuselage frames, carved
     rectangular waist hatches, flexible `.50 M2` mounts, overhead gravity ammo tracks, brass chutes.
  4. Powered Bell M-6 tail turret (`tail`): blunt rounded Plexiglas dome + flat bulletproof glass,
     armor plate shielding seated gunner from side-by-side twin `.50 M2` breeches, dual
     hydraulically boosted handles linked to collimated **N-8** reflector sight, aft booster tracks.
- **Exterior articulation & cutaways (`tools/blender/build_b26b.py` + `AircraftVisual`):**
  Follow [Spec 0095](0095-non-pilot-crew-stations-core.md)'s canonical interior (`Station_<id>_Root`,
  `TurretYaw/Pitch_<id>`, `BarrelRecoil_<id>_<n>`, `EyeTrack/EyeAds_<id>`, `SightCombiner_<id>`) and
  articulated exterior `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes for all 5 mounts,
  carve recessed waist hatches, audit/clear dorsal `AntennaMast`/wire sightline obstruction without
  altering silhouette, preserve `b26b_cockpit.glb` ring contract, and tag `ExteriorHideCap_<id>`
  cutaways for `SetActiveCrewStation`.

## Plan

1. [x] **Update `b26b/gunners.json`, optional `b26b/crew.json`, and `b26b/validation.md`:**
   - Apply 7-man `CrewMemberId` map (`bombardier` -> `bombardier` + `nose`), flip `tail` to
     `powered: true` (`Bell M-6`, `35/35°/s`, `[135, 225]`, `[-45, 45]`, `800 rpg`, `n-8`), flip
     `top` to `computingSight: false` (`40/38°/s`, `[-5, 85]`, tall-fin + forward cutouts), update
     waist/nose ammo (`240`/`270`), remove misleading ventral-tunnel note, and align `validation.md`
     with `B-26B-55-MA 42-96142`.
2. [x] **Upgrade exterior `tools/blender/build_b26b.py` (`b26b_lod0.glb`) & `AircraftVisual`:**
   - Separate articulated `ExteriorTurretYaw_<id>` / `ExteriorTurretPitch_<id>` nodes and
     `ExteriorHideCap_<id>` tags for all 5 mounts, carve waist hatches, clear dorsal mast sightline
     obstruction, preserve `b26b_cockpit.glb` cutout contract, rebuild under `flock`, reimport, and
     verify `check_cockpit_geometry.py --aircraft b26b`, `check_gun_placement.py`, and
     `check_crew_stations.py`.
3. [x] **Build hero first-person stations (`tools/blender/build_b26b_stations.py` → `b26b_stations.glb`):**
   - Author all 4 compartment assemblies covering all 6 non-pilot stations via `gunner_station_kit.py`,
     bake PBR textures, and reimport.
4. [x] **Wire `b26b` station views, powered Bell M-6 kinematics & autopilot handoff:**
   - Connect `b26b_stations.glb` to `GunnerVisual`, `BombardierCameraRig`, and
     `AircraftVisual.SetActiveCrewStation`; confirm powered hydraulic inertia on `tail` and Spec 0069
     auto-level handoff on all 6 non-pilot stations.
5. [x] **Live GPU visual verification across all 6 stations + pilot cockpit non-regression & gates:**
   - Capture every station (compartment + ADS), bombardier nose, dorsal forward view proving zero
     antenna-mast bisection, pilot cockpit non-regression, and exterior chase; run gates.

## Acceptance and Verification

```bash
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b26b.py
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b26b_stations.py
XDG_DATA_HOME=/tmp/iron-skies-reimport-xdg godot --headless --path game --import
git checkout -- game/default_bus_layout.tres game/assets/terrain/*.import 2>/dev/null || true

python3 tools/check_gun_placement.py
python3 tools/check_crew_stations.py
python3 tools/validate_aircraft.py --aircraft b26b
python3 tools/check_cockpit_geometry.py --aircraft b26b --strict-controls
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "Gunner|FlightAssist|Bombing|B26b"
dotnet build game/IronSkies.Game.csproj

flock /tmp/iron-skies-gpu.lock env XDG_DATA_HOME=/tmp/iron-skies-qa-b26b \
  godot --path game scenes/Main.tscn -- --aircraft b26b --crew-station-test --screenshot-dir /tmp/iron-skies-qa-b26b/shots

./tools/run_gates.sh --changed origin/main
```

Expected:
- `check_gun_placement.py` and `check_cockpit_geometry.py --aircraft b26b --strict-controls`: `0`
  errors (`b26b_cockpit.glb` alignment 100% preserved).
- `top` has zero black antenna-mast bisection and interrupts fire across the tall vertical fin.
- `tail` behaves as a smooth hydraulically boosted Bell M-6 turret (`35°/s`, `±45°`, N-8 sight).
- `bombardier` renders an unobstructed bullet-nose Norden M-9 station (zero 60%-blocking cube).

## Risks and Decisions

- **Hero cockpit compatibility:** Waist and dorsal turret cutouts (`s = 11.55–12.75 m`) stay well aft
  of `b26b_cockpit.glb` (`Y in [1.40, 2.56]`), verified by `check_cockpit_geometry.py`.
- **No ventral tunnel gun:** Confirmed historically deleted from B-26B-10-MA onward
  ([ADR-0050](../adr/0050-b26b-non-pilot-stations.md)).

## Remaining Work

- None (all 6 non-pilot stations delivered, `b26b_stations.glb` = `1.06 MiB` / `21,376` tris, `b26b_lod0.glb` = `46,527` tris, dorsal aerial mast offset clear, bullet-nose cube removed, carved waist/nose apertures, hydraulic Bell M-6 `powered=true`, Round 2 live GPU QA PASS). Low-priority cosmetic polish: trim one stray olive-green angled rib poking slightly into the upper-left corner of the carved waist opening, and widen rectangular interior waist-wall flanges slightly to seal thin extreme-edge peripheral sky slivers.

## Changelog

- 2026-12-25 — proposed — Initial per-aircraft non-pilot crew & gunner stations spec for `b26b` implementing ADR-0046 and ADR-0050.
- 2026-12-25 — `feature/0096-0108-fleet-stations` — Completed all 6 stations (`b26b_stations.glb`, carved waist/nose apertures, mast offset, powered Bell M-6, ADR-0050 data/crew manifest, Round 2 live GPU QA PASS); marked **done**.
