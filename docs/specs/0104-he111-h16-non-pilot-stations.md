# 0104 — Heinkel He 111 H-16 Non-Pilot Crew & Gunner Stations

**Status:** done
**Updated:** 2026-12-25
**Area:** aircraft data, combat, cameras, rendering, art, audio

> **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [ADR-0055](../adr/0055-he111-h16-non-pilot-stations.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [Spec 0061](0061-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md).

## Goal

Upgrade all six non-pilot stations of the **Heinkel He 111 H-16** (`A-Stand` nose, `B-Stand` dorsal,
`C-Stand` ventral *Bodenwanne*, port/starboard `D-Stand` waist windows, and prone starboard
`Lotfe 7C` bombardier) to historically accurate H-16 armament (`MG FF/M`, `MG 131`, `MG 81Z`,
`MG 81`), realistic `30-rd` drum and belt feeds, accurate tail-fin interrupter cutouts, automatic
Spec 0069 level autopilot handoff, and true first-person 3D RLM 66/02 interior compartments with
articulated exterior turrets and physical 3D sights.

## Current state

Measured defects from the codebase, historical, and live GPU visual audits (`he111-h16`):

- **`game/assets/aircraft/he111-h16/gunners.json` (5 mounts / 6 barrels — ALL wrong weapons):**
  - `[0] nose`: `1× MG 15` (`300` rds, `lw-mg81-def`, `[-50, 50]` / `[-30, 30]`) instead of
    `1× 20 mm MG FF/M` (`240` rds in `8 × 30-rd` drums, `lw-mgff`).
  - `[1] dorsal`: `1× MG 15` (`300` rds, `lw-mg81-def`, occlusion only `[0, 0, 1]` `55°`) instead of
    `1× 13 mm MG 131` (`1,000` rds belt-fed, `lw-mg131-mix`) with **vertical tail-fin cutout**.
  - `[2] ventral`: `2× MG 15` (`300` rpg, `1,000` rpm) instead of `1× twin MG 81Z` (`850` rpg /
    `1,700` total, `1,600` rpm/barrel).
  - `[3] waist_l` & `[4] waist_r`: `1× MG 15` (`200` rds, `1,000` rpm, `el [-30, 30]`) instead of
    `1× MG 81` (`500` rds belt-fed, `1,600` rpm, `el [-40, 30]`).
- **`game/assets/weapons/ammunition.json`:** Missing `20×80mmRB` `MG FF/M` rounds and `lw-mgff` belt.
- **Exterior GLB (`game/assets/aircraft/he111-h16/model/he111-h16_lod0.glb`) & live camera defects:**
  - Zero animated `Turret_*` / `Gun_*` nodes (all barrels merged statically into `ExteriorGunMetal`;
    single-sided interior/frame materials).
  - `nose` (`+1.86 m` ahead), `dorsal` (`+0.87 m` above — **aims straight through vertical tail fin
    with GREEN un-occluded bore pip**), `ventral` (`+0.87 m` below black belly), `waist_l/r`
    (`+1.00 m` outboard over uncarved fuselage skin with `WaistWinBack` 8-tri stickers and 28-tri
    barrels).
  - `bombardier` (`--camera bombardier`): **~75% of screen blocked** by low-poly grey exterior
    cabin geometry inside the nose.
- **Pilot HUD & autopilot:** No Spec 0069 level autopilot handoff on leaving pilot seat; pilot
  engine gauges and pilot key bar leak into gunner/bombardier modes.

## Target data & asset specification

### 1. `game/assets/weapons/ammunition.json` additions (20×80mmRB MG FF/M)

Add three cartridges and one belt matching ADR-0045 ballistics:
- `20mm-mgff-minengeschoss`: `caliberMm: 20.0`, `massKg: 0.0920`, `dragFactorM2PerKg: 0.00185`,
  `kind: "minengeschoss"`, `penetrationMmRha: 5.0`, `explosiveMassKg: 0.0186`, `blastRadiusM: 1.35`,
  `tracerColor: "none"`, `damageScale: 1.35`.
- `20mm-mgff-heit-sd`: `caliberMm: 20.0`, `massKg: 0.1150`, `dragFactorM2PerKg: 0.00165`,
  `kind: "hei"`, `penetrationMmRha: 7.0`, `explosiveMassKg: 0.0065`, `blastRadiusM: 0.85`,
  `incendiary: true`, `tracerColor: "green"`, `tracerBurnS: 2.00`, `selfDestructS: 2.20`.
- `20mm-mgff-api`: `caliberMm: 20.0`, `massKg: 0.1150`, `dragFactorM2PerKg: 0.00160`,
  `kind: "api"`, `penetrationMmRha: 15.0`, `incendiary: true`, `tracerColor: "none"`.
- Belt `lw-mgff`: `["20mm-mgff-minengeschoss", "20mm-mgff-minengeschoss", "20mm-mgff-heit-sd", "20mm-mgff-api"]`.

### 2. Target `game/assets/aircraft/he111-h16/gunners.json` & crew manifest

| Mount | `crewMemberId` | Weapon (`count`) | MV / RPM / Disp | Ammo (rpg) & `feedKind` | Pivot Body (m) | Az / El (deg) | Slew | `sightKind` | Occlusion Cones |
|---|---|---|---|---|---|---|---|---|---|
| `nose` | `crew_observer` | `MG FF/M` (`1`) | `600 / 540 / 0.0045` (`lw-mgff`) | `240` (`"drum"`, `magazineCapacity: 30`, `reserveMagazines: 7`, `4.5 s`) | `[4.04, -0.22, 0.36]` | `[-25, 25]` / `[-18, 15]` | `40/38` | `RingAndBead` (*V 41*) | `[]` |
| `dorsal` | `crew_radio_op` | `MG 131` (`1`) | `750 / 900 / 0.0038` (`lw-mg131-mix`) | `1000` (`"belt"`, no reload) | `[-0.68, 0.0, -1.05]` | `[110, 250]` / `[0, 72]` | `50/48` | `ReflectorFixed` (*Revi*) | `[0,0,1]` `55°`, `[-1,0,-0.18]` `10°`, `[-0.95,0,0.25]` `12°` |
| `ventral` | `crew_engineer` | `MG 81Z` (`2`, `±0.055`) | `760 / 1600 / 0.0045` (`lw-mg81-def`) | `850` (`"belt"`, `1700` total, no reload) | `[-3.99, 0.0, 1.19]` | `[135, 225]` / `[-65, 0]` | `60/55` | `RingAndBead` (*VE 42*) | `[0,0,-1]` `55°`, `[-0.99,0,-0.12]` `9°` |
| `waist_l` | `crew_waist` | `MG 81` (`1`) | `760 / 1600 / 0.0045` (`lw-mg81-def`) | `500` (`"belt"`, `isOpenSlipstream: true`) | `[-3.02, -1.20, 0.03]` | `[-125, -55]` / `[-40, 30]` | `65/60` | `WeathervaneRing` (*Kreiskorn*) | `[0.353,-0.851,0.388]` `27°`, `[0.152,-0.958,0.243]` `16.5°` (spec 0119) |
| `waist_r` | `crew_waist` | `MG 81` (`1`) | `760 / 1600 / 0.0045` (`lw-mg81-def`) | `500` (`"belt"`, `isOpenSlipstream: true`) | `[-3.02, 1.20, 0.03]` | `[55, 125]` / `[-40, 30]` | `65/60` | `WeathervaneRing` (*Kreiskorn*) | `[0.353,0.851,0.388]` `27°`, `[0.152,0.958,0.243]` `16.5°` (spec 0119) |

`bombing.json` retains `lotfe-7c`, `KurssteuerungK4u`, `prone-starboard`, `eyeBody: [3.72, 0.22, 0.12]`,
and `crew.json` links `bombardier` to `crew_observer` (`RequiresLeavingPilotSeat: true`).

### 3. 3D station & exterior assets (Spec 0095 node contract)

- **Interior stations GLB:** `tools/blender/build_he111_stations.py` (using `gunner_station_kit.py`)
  -> `game/assets/aircraft/he111-h16/model/he111-h16_stations.glb` containing
  `Station_{nose,bombardier,dorsal,ventral,waist_l,waist_r}_Root`, `TurretYaw_<id>`/`TurretPitch_<id>`,
  `BarrelRecoil_<id>_<n>`, `MagazineDrum_nose` + `ChargingHandle_nose`, `EyeTrack_<id>`/`EyeAds_<id>`,
  and `SightCombiner_dorsal` (collimated `Revi`), with double-sided RLM 66/02 meshes and
  unobstructed `Lotfe 7C` glazing.
- **Exterior GLB updates (`tools/blender/build_he111.py`):** Carve true port/starboard waist window
  openings (removing `WaistWinBack` stickers), export articulated
  `ExteriorTurretYaw_<id>` -> `ExteriorTurretPitch_<id>` nodes for all 5 mounts, and tag
  `ExteriorHideCap_<id>` dummy heads/caps for `AircraftVisual.SetActiveCrewStation(...)`.

## Requirements and constraints

- **Depends on:** [Spec 0095](0095-non-pilot-crew-stations-core.md) core runtime (`CrewManifest`,
  `AutoCrewHandoff`, `GunnerSystem.AmmoHeat`/`Kinematics`, `CockpitRigidView` station support,
  `gunner_station_kit.py`).
- **Determinism & zero allocation:** `0 B/f` in `GunnerSystem`; all C# files `<= 1,200` lines.
- **Licensing (ADR-0015):** `build_he111_stations.py`, `build_he111.py`, and GLBs are Protected
  (`LICENSE-ASSETS.md`); JSON data is MIT.
- **Package size (ADR-0013):** `he111-h16_stations.glb` `<= 3.5 MB` (shared materials/textures).
- **Visual invariants:** Zero 2D crosshair in hero stations, rigid camera when shake OFF, zero
  pilot HUD leak, zero backface-culled voids, `check_gun_placement.py` PASS.

## Plan

1. [x] Add `20mm-mgff-*` cartridges and `lw-mgff` belt to `game/assets/weapons/ammunition.json` with unit tests verifying ballistics/drag/self-destruct.
2. [x] Update `game/assets/aircraft/he111-h16/gunners.json` (and crew metadata) to authentic H-16 armament (`MG FF/M` `30-rd` drum, `MG 131` `1,000`, `MG 81Z` `850` rpg, waist `MG 81` `500`), arcs, slew rates, sights, and dorsal tail-fin / ventral belly occlusion cones.
3. [x] Update `tools/blender/build_he111.py` to carve waist windows, export articulated `Turret_*`/`Gun_*`/`Muzzle_*` nodes, and separate hideable exterior dummy heads/caps; rebuild `he111-h16_lod0.glb` under `flock /tmp/iron-skies-blender.lock` and reimport.
4. [x] Author `tools/blender/build_he111_h16_stations.py` and generate `he111-h16_stations.glb` covering all 5 *Stände* + unobstructed prone starboard `Lotfe 7C` bombardier compartment; wire into `AircraftVisual.SetActiveCrewStation` and `BombardierCameraRig`.
5. [x] Run live GPU visual verification across all 6 non-pilot stations (tracking + RMB ADS + `30-rd` drum reload + dorsal fin cutout + bombardier + chase turret articulation) and pass full gates.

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
flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_he111.py
flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_he111_stations.py
godot --headless --path game --import

# 3. Live GPU visual QA (isolated XDG_DATA_HOME) across all 6 stations + ADS + chase
XDG_DATA_HOME="$PWD/build/qa/xdg" flock /tmp/iron-skies-gpu.lock \
  ./tools/capture_station_qa.sh --aircraft he111-h16 --all-stations --ads --bombardier

# 4. Full merge gate
./tools/run_gates.sh --changed main
```

Expected results:
- All 5 *Stände* render authentic RLM 66/02 3D compartments, guns, and physical sights with zero
  2D crosshair and zero obstructing blocks.
- `A-Stand` `MG FF/M` reloads smoothly after 30 rounds (`7` spare drums); `B-Stand` `MG 131`
  triggers electrical cutout over the vertical tail fin (`180°`, low elevation).
- `Bombardier` view shows clear *Bugkanzel* glazing and `Lotfe 7C` with 0% obstruction; leaving
  pilot seat auto-engages Spec 0069 level autopilot.

## Risks and decisions

- Linked decisions locked in [ADR-0055](../adr/0055-he111-h16-non-pilot-stations.md) and
  [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md).
- Replacing `MG 15` with `MG FF/M` + `MG 131` + `MG 81Z` increases AI He 111 bomber-box lethality;
  verify existing `--gunner-test` (B-17G) stays unaffected and add He 111 xUnit coverage.
- Carved waist openings in `build_he111.py` must preserve the accepted FM 30-30 silhouette IoU
  (side `>= 0.88`, top `>= 0.91`).

## Remaining work

- None (all 6 non-pilot stations delivered, `he111-h16_stations.glb` = `881.1 KB` / `17,052` tris, authentic `MG FF/M` / `MG 131` / `MG 81Z` / `MG 81` suite, carved waist windows, unobstructed single-ring `Lotfe 7C` bombardier view, Round 2 live GPU QA PASS).

## Changelog

- 2026-12-25 — draft — Initial specification created from ADR-0046 and ADR-0055.
- 2026-12-25 — `feature/0096-0108-fleet-stations` — Completed Steps 1–5 (`20mm-mgff`/`lw-mgff` ammo, ADR-0055 armament/crew manifest, carved waist windows + exterior `BombSightOptical*` hide cap, `he111-h16_stations.glb`, Round 2 live GPU QA PASS); marked **done**.
