# 0106 — Messerschmitt Bf 110 G-4/R6 Non-Pilot Crew & Gunner Stations

**Status:** done
**Updated:** 2026-12-25
**Area:** aircraft data, combat, cameras, rendering, art, audio

> **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [ADR-0057](../adr/0057-bf110-g4-non-pilot-stations.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [Spec 0061](0061-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md).

## Goal

Fix all simulation, occlusion, and 3D defects on the **Messerschmitt Bf 110 G-4/R6** (`W.Nr.
730301`) rear `MG 81Z` (`GSL-K 81Z`) gunner station and add its companion middle **FuG 220b
Lichtenstein SN-2** radar operator compartment (`Station_radar_op_Root`), complete with authentic
`850` rpg (`1,700` total) belt-box ammunition, corrected `-12°..+80°` / `±70°` traverse, twin
vertical tail-fin cutouts, Spec 0069 level autopilot handoff, articulated exterior twin barrels,
and first-person RLM 66 greenhouse interiors.

## Current state

Measured defects from the codebase, historical, and live GPU visual audits (`bf110-g4`):

- **`game/assets/aircraft/bf110-g4/gunners.json` (1 mount / 2 barrels — 4 concrete bugs):**
  - **Double-ammo bug:** `"ammo": 1700` with `"count": 2` fires **`3,400` rounds total** because
    `GunnerSystem.Fire()` decrements `m.Ammo--` once per twin cycle (should be `850` rpg = `1,700`
    total).
  - **Spine-clipping depression:** `"elevation": [-35, 75]` fires `20°` downward through the aft
    fuselage spine (historical `GSL-K 81Z`: `-10°..-15°` to `+80°`).
  - **Under-wide azimuth:** `"azimuth": [130, 230]` (`±50°`) vs historical `±65°–70°` (`[110, 250]`).
  - **Missing twin-fin cutouts:** `occlusion` only contains forward `[1, 0, 0]` `32°`, omitting
    both vertical tail fins at `y = ±2.30 m`.
- **Exterior GLB (`bf110-g4_lod0.glb`) & live camera defects (`#11`):**
  - `build_bf110.py:701-709` models cylindrical **`MG 15` saddle drums** (`ExtRearAmmoDrum`) on a
    belt-fed `MG 81Z`, and lines `757-760` build only **2 exterior crewmen** instead of **3**.
  - Zero animated `Turret_*` / `Gun_*` nodes (`RearMG81Z*` merged statically into `ExteriorGunMetal`).
  - Live `rear` gunner camera floats `+0.73 m` above the canopy over the DF loop and twin tail
    with zero canopy framing, gun breeches, or physical sight visible.
- **Autopilot & HUD:** No Spec 0069 level autopilot handoff on leaving pilot seat; pilot engine
  gauges and pilot key bar leak into gunner view.

## Target data & asset specification

### 1. Target `game/assets/aircraft/bf110-g4/gunners.json` & crew manifest

| Mount | `crewMemberId` | Weapon (`count`) | MV / RPM / Disp (`beltId`) | Ammo (rpg) & `feedKind` | Pivot Body (m) | Az / El (deg) | Slew | `sightKind` | Occlusion Cones |
|---|---|---|---|---|---|---|---|---|---|
| `rear` | `crew_gunner` | `MG 81Z` (`2`, `±0.055`) | `760 / 1600 / 0.0050` (`lw-mg81-def`) | `850` (`"belt"`, `1700` total, `isOpenSlipstream: true`) | `[-0.56, 0.0, -0.90]` | `[110, 250]` / `[-12, 80]` | `75/65` | `RingAndBead` (*VE 42*) | `[1,0,0]` `35°`, `[-0.948,-0.317,-0.02]` `8°`, `[-0.948,0.317,-0.02]` `8°`; own fuselage, flaps and direction-finding loop: spec 0119, values in `gunners.json` |

Crew manifest (`game/assets/aircraft/bf110-g4/crew.json`, `3` stations / `3` crewmen):
- `pilot` (`Pilot`, `crew_pilot`, `RequiresLeavingPilotSeat: false`) — retains `Revi 16B` dive sight (`bombing.json` unchanged).
- `radar_op` (`Observer`, `crew_radar_op`, `RequiresLeavingPilotSeat: true`) — middle forward-facing **FuG 220b Lichtenstein SN-2** radar/radio operator seat.
- `rear` (`Gunner`, `crew_gunner`, `RequiresLeavingPilotSeat: true`) — aft-facing `GSL-K 81Z` `MG 81Z`.

### 2. 3D station & exterior assets (Spec 0095 node contract)

- **Interior stations GLB:** `tools/blender/build_bf110_stations.py` (using `gunner_station_kit.py`)
  -> `game/assets/aircraft/bf110-g4/model/bf110-g4_stations.glb` containing:
  - `Station_rear_Root`: RLM 66 angular greenhouse rear bay, curved `GSL-K 81Z` sliding track
    (`TurretYaw_rear`/`TurretPitch_rear`), animated twin `MG 81Z` breeches/`BarrelRecoil_rear_0/1`/spade
    grips, paired rectangular `850-rd` belt boxes & chutes, canvas brass bags, physical `VE 42` /
    *Kreiskorn* sight, `EyeTrack_rear`/`EyeAds_rear`, and clear view aft over the twin fins.
  - `Station_radar_op_Root`: Tubular cord-net seat behind the pilot's rollover armour bulkhead,
    hooded dual green-phosphor `FuG 220b SN-2` CRT scopes, `FuG 16ZY` radio controls,
    `EyeTrack_radar_op`, and greenhouse side panes.
- **Exterior GLB updates (`tools/blender/build_bf110.py`):**
  - Replace `ExtRearAmmoDrum` cylinders with rectangular `MG 81Z` belt boxes & chutes.
  - Add the 3rd exterior crewman (middle forward-facing *Bordfunker* at `ExtRadarConsole`).
  - Export articulated `ExteriorTurretYaw_rear` -> `ExteriorTurretPitch_rear` nodes and tag
    `ExteriorHideCap_rear` / `ExteriorHideCap_radar_op` blockers for
    `AircraftVisual.SetActiveCrewStation(...)`.

## Requirements and constraints

- **Depends on:** [Spec 0095](0095-non-pilot-crew-stations-core.md) core runtime (`CrewManifest`,
  `Observer` station support, `AutoCrewHandoff`, `gunner_station_kit.py`).
- **Determinism & zero allocation:** `0 B/f` in `GunnerSystem`; all C# files `<= 1,200` lines.
- **Licensing (ADR-0015):** Blender scripts and GLBs Protected (`LICENSE-ASSETS.md`); JSON/C# MIT.
- **Package size (ADR-0013):** `bf110-g4_stations.glb` `<= 2.5 MB`.
- **Blueprint IoU:** Exterior changes inside the canopy must preserve `bf110-g4`'s accepted
  silhouette IoU (side `0.981`, top `0.956`, SN-2 hidden) and `check_gun_placement.py` PASS.

## Plan

1. [x] Fix `game/assets/aircraft/bf110-g4/gunners.json` (`ammo: 1700 -> 850` rpg, `elevation: [-35, 75] -> [-12, 80]`, `azimuth: [130, 230] -> [110, 250]`, `slew: 75/65`, `sightKind: "RingAndBead"`, add twin vertical tail-fin occlusion cones) and add 3-crew manifest metadata in `game/assets/aircraft/bf110-g4/crew.json`.
2. [x] Update `tools/blender/build_bf110.py` to replace cylindrical `ExtRearAmmoDrum` with rectangular `MG 81Z` belt boxes, add the 3rd exterior crewman (middle forward-facing *Bordfunker*), export articulated `ExteriorTurretYaw_rear` -> `ExteriorTurretPitch_rear` nodes, and tag hideable `ExteriorHideCap_rear` / `ExteriorHideCap_radar_op` blockers; rebuild `bf110-g4_lod0.glb` under `flock /tmp/iron-skies-blender.lock` and reimport.
3. [x] Author `tools/blender/build_bf110_g4_stations.py` and generate `bf110-g4_stations.glb` (`Station_rear_Root` + `Station_radar_op_Root` with `FuG 220b SN-2` scopes); wire into `AircraftVisual.SetActiveCrewStation`.
4. [x] Add xUnit assertions verifying `bf110-g4` fires exactly `1,700` total rounds (`850` twin cycles), enforces `-12°` elevation floor, and blocks fire across both twin vertical tail fins.
5. [x] Run live GPU visual verification of `rear` (tracking + ADS + fin cutouts), `radar_op` (day & night CRT readability), and chase turret articulation + full gates.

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
flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_bf110.py
flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/build_bf110_stations.py
godot --headless --path game --import

# 3. Live GPU visual QA (isolated XDG_DATA_HOME) across rear + ADS + radar_op + chase
XDG_DATA_HOME="$PWD/build/qa/xdg" flock /tmp/iron-skies-gpu.lock \
  ./tools/capture_station_qa.sh --aircraft bf110-g4 --all-stations --ads

# 4. Full merge gate
./tools/run_gates.sh --changed main
```

Expected results:
- `rear` renders inside the angular RLM 66 greenhouse behind animated twin `MG 81Z` breeches,
  rectangular belt boxes, and `VE 42` open ring sight with zero 2D crosshair; both vertical tail
  fins trigger clean cutout cues when swept at low elevation.
- `radar_op` renders the cramped middle seat facing the dual hooded `FuG 220b SN-2` CRT scopes.
- Leaving pilot seat for either `rear` or `radar_op` auto-engages Spec 0069 level autopilot.

## Risks and decisions

- Linked decisions locked in [ADR-0057](../adr/0057-bf110-g4-non-pilot-stations.md) and
  [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md).
- Verify twin-fin occlusion vectors against the exact `FinL`/`FinR` mesh bounds (`±2.33 m`,
  `z 0.645..1.525 m` in `build_bf110.py`) during implementation so neither fin can be hit while
  leaving dead-6 (`180°`) cleanly open between the twin tails!

## Remaining work

- None (both non-pilot stations delivered, `bf110-g4_stations.glb` = `267.9 KB` / `4,996` tris, `rear` twin `MG 81Z` `850 rpg` + clear aft greenhouse over twin H-tail fins + `radar_op` glowing green `FuG 220b Lichtenstein SN-2` CRT scopes with forward *Hirschgeweih* dipoles visible, 3rd exterior crewman + rectangular belt boxes, Round 2 live GPU QA PASS).

## Changelog

- 2026-12-25 — draft — Initial specification created from ADR-0046 and ADR-0057.
- 2026-12-25 — `feature/0096-0108-fleet-stations` — Completed Steps 1–5 (`850 rpg` / `[110, 250]` / `[-12, 80]` ADR-0057 fix, split rear canopy hide cap, glowing FuG 220b CRT `radar_op`, `bf110-g4_stations.glb`, Round 2 live GPU QA PASS); marked **done**.
