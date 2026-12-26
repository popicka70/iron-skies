# 0105 — Junkers Ju 88 A-4 Non-Pilot Crew & Gunner Stations

**Status:** done
**Updated:** 2026-12-25
**Area:** aircraft data, combat, cameras, rendering, art, audio

> **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [ADR-0056](../adr/0056-ju88-a4-non-pilot-stations.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [Spec 0061](0061-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md).

## Goal

Replace the ahistorical `MG 131` turret loadout and severely obstructed views of the **Junkers
Ju 88 A-4** with its authentic four-mount 7.92 mm `MG 81J` / `MG 81Z` defensive suite (`A-Stand`
nose, independent side-by-side `B1`/`B2` rear dorsal *Linsenlafetten*, and `C-Stand` ventral
*Bola* twin `MG 81Z`), unobstructed shared *Kanzel* + *Bola* 3D interior stations, clean `Lotfe 7C`
bombardier view (preserving pilot-seat `Stuvi 5B` dive bombing), dorsal tail-fin occlusion, and
Spec 0069 level autopilot handoff.

## Current state

Measured defects from the codebase, historical, and live GPU visual audits (`ju88-a4`):

- **`game/assets/aircraft/ju88-a4/gunners.json` (3 mounts / 5 barrels — historically wrong):**
  - `[0] nose`: `1× MG 81` (`300` rds, `[-50, 50]` / `[-30, 30]`, no prop-arc clamping).
  - `[1] dorsal`: **`2× 13 mm MG 131`** (`300` rpg, `lw-mg131-mix`, single center pivot
    `[0.51, 0, -1.70]`, `occlusion` only `[0, 0, 1]` `55°`) — ahistorical caliber & mount; lacks
    tail-fin occlusion.
  - `[2] ventral`: **`2× 13 mm MG 131`** (`300` rpg, `lw-mg131-mix`) — ahistorical caliber (real
    *Bola* carried twin 7.92 mm `MG 81Z`).
- **Exterior GLB (`ju88-a4_lod0.glb`) & live camera defects (`#11`):**
  - Zero animated `Turret_*` / `Gun_*` nodes; `build_ju88.py` draws one centered twin `MG 81Z`
    (`DorsalMgGimbal` at `x = 0`) instead of side-by-side `B1`/`B2` *Linsenlafetten*, plus an
    unmapped `BolaFwdGunJacket`/`BolaFwdGunBarrel` on the front starboard *Bola*.
  - `nose`: **CRITICAL** — `pivot.X = 2.78 < 3.0` falls into `Up * 0.58` clearance, parking the
    camera `6 cm` inside `ExtCockpitRlm66` and **blocking 65% of the screen**.
  - `dorsal`: floats `+0.87 m` above *Kanzel*, **aims straight into the vertical tail fin with
    GREEN un-occluded bore pip**, and clips the aerial wire (`0.12 m`).
  - `ventral`: floats `+0.87 m` below *Bola* with zero interior/guns.
  - `bombardier` (`--camera bombardier`): **60% of the screen blocked** by a black exterior slab.
- **Autopilot & HUD:** No Spec 0069 level autopilot handoff on leaving pilot seat; pilot engine
  gauges/key bar leak into gunner/bombardier modes.

## Target data & asset specification

### 1. Target `game/assets/aircraft/ju88-a4/gunners.json` & crew manifest

| Mount | `crewMemberId` | Weapon (`count`) | MV / RPM / Disp (`beltId`) | Ammo (rpg) & `feedKind` | Pivot Body (m) | Az / El (deg) | Slew | `sightKind` | Occlusion Cones |
|---|---|---|---|---|---|---|---|---|---|
| `nose` | `crew_observer` | `MG 81J` (`1`) | `760 / 1600 / 0.0040` (`lw-mg81-def`) | `750` (`"belt"`, no reload) | `[3.78, 0.16, -0.90]` (moved to the outside gun, spec 0119) | `[-35, 35]` / `[-25, 30]` | `60/55` | `WeathervaneRing` (*Kreiskorn*) | `[]` |
| `dorsal_l` | `crew_radio_op` | `MG 81J` (`1`) | `760 / 1600 / 0.0040` (`lw-mg81-def`) | `750` (`"belt"`, no reload) | `[0.51, -0.24, -1.68]` | `[170, 260]` / `[0, 52]` | `65/60` | `RingAndBead` (*VE 42*) | `[0,0,1]` `55°`, `[-1,0,-0.14]` `9°` |
| `dorsal_r` | `crew_radio_op` | `MG 81J` (`1`) | `760 / 1600 / 0.0040` (`lw-mg81-def`) | `750` (`"belt"`, no reload) | `[0.51, 0.24, -1.68]` | `[100, 190]` / `[0, 52]` | `65/60` | `RingAndBead` (*VE 42*) | `[0,0,1]` `55°`, `[-1,0,-0.14]` `9°` |
| `ventral` | `crew_ventral` | `MG 81Z` (`2`, `±0.045`) | `760 / 1600 / 0.0045` (`lw-mg81-def`) | `750` (`"belt"`, `1500` total, no reload) | `[-0.99, 0.0, -0.16]` | `[140, 220]` / `[-40, 0]` | `55/50` | `RingAndBead` (*VE 42*) | `[0,0,-1]` `55°`, `[-0.99,0,-0.10]` `8°` |

`bombing.json` retains `lotfe-7c` (`prone`, `PatinPds`; linked via `crew.json` to `crew_observer`,
`RequiresLeavingPilotSeat: true`) and `stuvi-5b` (pilot station, `RequiresLeavingPilotSeat: false`).

### 2. 3D station & exterior assets (Spec 0095 node contract)

- **Interior stations GLB:** `tools/blender/build_ju88_stations.py` (using `gunner_station_kit.py`)
  -> `game/assets/aircraft/ju88-a4/model/ju88-a4_stations.glb` containing
  `Station_{nose,bombardier,dorsal_l,dorsal_r,ventral}_Root`, `TurretYaw_<id>`/`TurretPitch_<id>`,
  `BarrelRecoil_<id>_<n>`, `EyeTrack_<id>`/`EyeAds_<id>` — double-sided RLM 66 *Kanzel* greenhouse
  & ventral *Bola* interiors, two convex rear *Linsenlafette* glass blisters, `FuG 10` aft
  bulkhead, animated `MG 81J`/`MG 81Z` receivers/chutes, physical `Kreiskorn` / `VE 42` sights,
  and clear `Lotfe 7C` optical flat.
- **Exterior GLB updates (`tools/blender/build_ju88.py`):**
  - Replace the single centered `DorsalMgGimbal` twin with **two side-by-side rear canopy
    *Linsenlafetten*** (`ExteriorTurretYaw_dorsal_l/r` -> `ExteriorTurretPitch_dorsal_l/r` at
    `x = ±0.24 m`) carrying single `MG 81J` barrels.
  - Remove unmapped `BolaFwdGunJacket`/`BolaFwdGunBarrel` from the forward starboard *Bola*.
  - Export articulated `ExteriorTurretYaw_<id>` -> `ExteriorTurretPitch_<id>` for all 4 mounts and
    tag `ExteriorHideCap_<id>` blockers for `AircraftVisual.SetActiveCrewStation(...)`.

## Requirements and constraints

- **Depends on:** [Spec 0095](0095-non-pilot-crew-stations-core.md) core runtime and
  `gunner_station_kit.py`.
- **Determinism & zero allocation:** `0 B/f` in `GunnerSystem`; all C# files `<= 1,200` lines;
  `--bombing-test` Ju 88 dive/`Stuvi 5B`/auto-pullout test MUST remain green!
- **Licensing (ADR-0015):** Blender scripts and GLBs Protected (`LICENSE-ASSETS.md`); JSON/C# MIT.
- **Package size (ADR-0013):** `ju88-a4_stations.glb` `<= 3.5 MB`.
- **Visual invariants:** Zero 2D crosshair in hero stations, zero `ExtCockpitRlm66` / aerial-wire /
  bombardier-slab clipping, `check_gun_placement.py` PASS.

## Plan

1. [x] Update `game/assets/aircraft/ju88-a4/gunners.json` (and crew manifest metadata) to 4 mounts (`nose` `MG 81J`, `dorsal_l` `B1` `MG 81J`, `dorsal_r` `B2` `MG 81J`, `ventral` `Bola` `MG 81Z`), exact belt ammo, dual-role `crew_radio_op`, and vertical tail-fin / belly occlusion cones.
2. [x] Update `tools/blender/build_ju88.py` to replace the single dorsal twin with side-by-side `B1`/`B2` *Linsenlafetten*, remove unmapped `BolaFwdGun`, export articulated `Turret_*`/`Gun_*`/`Muzzle_*` nodes, and tag hideable exterior blockers; rebuild `ju88-a4_lod0.glb` under `flock /tmp/iron-skies-blender.lock` and reimport.
3. [x] Author `tools/blender/build_ju88_a4_stations.py` and generate `ju88-a4_stations.glb` covering `A`, `B1`, `B2`, `C` (*Bola*) and unobstructed `Lotfe 7C` bombardier view; wire into `AircraftVisual.SetActiveCrewStation` and `BombardierCameraRig`.
4. [x] Verify `Stuvi 5B` remains strictly on pilot seat (no auto-level AP during dives) while `Lotfe 7C` and `A`/`B1`/`B2`/`C` auto-engage Spec 0069 level autopilot.
5. [x] Run live GPU visual verification of all 5 non-pilot views + ADS + chase turret articulation + `--bombing-test` and full gates.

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
flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_ju88.py
flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_ju88_stations.py
godot --headless --path game --import

# 3. Verify Ju 88 dive bombing test stays green + live GPU station QA
XDG_DATA_HOME="$PWD/build/qa/xdg" godot --headless --path game scenes/Main.tscn -- --bombing-test
XDG_DATA_HOME="$PWD/build/qa/xdg" flock /tmp/iron-skies-gpu.lock \
  ./tools/capture_station_qa.sh --aircraft ju88-a4 --all-stations --ads --bombardier

# 4. Full merge gate
./tools/run_gates.sh --changed main
```

Expected results:
- `nose` (`A-Stand`) and `bombardier` (`Lotfe 7C`) render clear *Kanzel* glazing with 0% wall/slab
  obstruction; `dorsal_l`/`dorsal_r` (`B1`/`B2`) render distinct side-by-side *Linsenlafetten* with
  zero aerial-wire clipping and electrical/mechanical cutout over the vertical tail fin.
- `ventral` (`C-Stand`) renders inside the prone *Bola* gondola behind twin `MG 81Z` breeches.
- `Stuvi 5B` dive-bombing test passes identically with zero unwanted level autopilot interference.

## Risks and decisions

- Linked decisions locked in [ADR-0056](../adr/0056-ju88-a4-non-pilot-stations.md) and
  [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md).
- Splitting `dorsal` into `dorsal_l` (`B1`) and `dorsal_r` (`B2`) changes mount count from `3 -> 4`;
  update `check_gun_placement.py` `_AFT_ONLY_MOUNTS` if needed to accept `dorsal_l`/`dorsal_r` and
  verify pivot hull-distance thresholds at `y = ±0.24 m`.

## Remaining work

- None (all 5 non-pilot stations delivered, `ju88-a4_stations.glb` = `739.5 KB` / `14,874` tris, split `B1`/`B2` *Linsenlafetten* `dorsal_l`/`dorsal_r`, clean *Bola* ventral `MG 81Z`, unobstructed nose & `Lotfe 7C` views, `--bombing-test` Ju 88 `Stuvi 5B` dive-pullout PASS, Round 2 live GPU QA PASS).

## Changelog

- 2026-12-25 — draft — Initial specification created from ADR-0046 and ADR-0056.
- 2026-12-25 — `feature/0096-0108-fleet-stations` — Completed Steps 1–5 (`MG 81J`/`MG 81Z` 4-mount ADR-0056 fit, split `B1`/`B2` *Linsenlafetten*, carved *Bola* shell, `ju88-a4_stations.glb`, `check_gun_placement.py` `_AFT_ONLY_MOUNTS` update, Round 2 live GPU QA PASS); marked **done**.
