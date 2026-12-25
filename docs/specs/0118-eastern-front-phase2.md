# 0118 — Eastern Front Air War Phase 2 (Wave 3B Eastern Front Roster)

**Status:** done
**Updated:** 2026-12-25
**Area:** flight-model, combat, audio, aircraft art, rendering, aircraft data, tools, docs

> **Related:** [Spec 0011](0011-aircraft-roster.md) (Wave 3 roster),
> [Spec 0016](0016-photoreal-cockpits.md) (Hero 3D cockpits),
> [Spec 0061](0061-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [Spec 0114](0114-aircraft-texture-compression.md) (BC7 exterior textures),
> [Spec 0115](0115-eastern-front-air-war.md) (Eastern Front Phase 1 & shared foundation),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [Reference Models Audit](../../art/reference-models/README.md).

## Goal

Expand the Eastern Front Air War roster across `europe-1944` by seven additional Tier A flyable
aircraft (`yak1`, `tu2`, `la7`, `i16`, `po2`, `hs129`, `il4`), growing the shipped fleet from
**40** to **47** flyable aircraft on top of the [Spec 0115](0115-eastern-front-air-war.md)
shared VVS/Axis ammunition, stores, acoustics, and VVS cockpit-lighting foundation. Every
addition ships with forensically vetted CC0 / CC BY 4.0 base geometry, 100% original Protected
ADR-0015 4K BC7 PBR skins and 0-defect hero 3D cockpits, Spec 0095 3D non-pilot crew/gunner
stations where historically fitted (`tu2`, `po2`, `il4`), validated 6-DOF flight models within
published performance bands, and full 14-check merge gates.

*(Note: Spec number `0118` was assigned via `python3 tools/workflow/status.py --next-number`
because [Spec 0117](0117-expanded-weather-presets-and-semi-dynamic.md) merged on `main` first.)*

## Current State

- **Shipped fleet (47 / 47 flyable aircraft):** 33 Western Front aircraft + 7 Eastern Front
  Phase 1 aircraft ([Spec 0115](0115-eastern-front-air-war.md)) + all 7 Phase 2 aircraft (`yak1`,
  `tu2`, `la7`, `il4`, `i16`, `hs129`, `po2`).
- **Landed Phase 2 aircraft:**
  - `yak1` (Yakovlev Yak-1, VVS early-war fighter) — PR #47, fleet `40 -> 41`.
  - `tu2` (Tupolev Tu-2S, VVS fast medium/dive bomber) — PR #49, fleet `41 -> 42`.
  - `la7` (Lavochkin La-7, VVS late-war fighter) — PR #50, fleet `42 -> 43`.
  - `il4` (Ilyushin Il-4 / DB-3F, VVS long-range medium bomber) — PR #51, fleet `43 -> 44`.
  - `i16` (Polikarpov I-16 Type 24, VVS early-war radial fighter) — PR #52, fleet `44 -> 45`.
  - `hs129` (Henschel Hs 129 B-2 "Panzerknacker", Axis anti-tank attack) — PR #53, fleet `45 -> 46`.
  - `po2` (Polikarpov Po-2 / U-2VS "Night Witches", VVS light night bomber) — fleet `46 -> 47`.

## Phase 2 Eastern Front Roster

| # | Id | Aircraft | Side | Role | Armament Belts | Ordnance Stores | Cockpit / Crew Stations | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EF2-01 | `yak1` | Yakovlev Yak-1 | VVS | Fighter | `vvs-shvak`, `vvs-shkas` | `rs-82`, `fab-50sv`, `fab-100` | `Fit.VvsFighter` / `Vvs` | **done** |
| EF2-02 | `tu2` | Tupolev Tu-2S | VVS | Fast medium / dive bomber | `vvs-shvak`, `vvs-ub-127` | `fab-250sv`, `fab-500sv` | `Fit.VvsTwin` / `Vvs` + `tu2_stations.glb` (3× UBT) | **done** |
| EF2-03 | `la7` | Lavochkin La-7 | VVS | Late-war fighter | `vvs-shvak` (2× 20 mm) | `fab-50sv`, `fab-100` | `Fit.VvsFighter` / `Vvs` | **done** |
| EF2-04 | `i16` | Polikarpov I-16 Type 24 | VVS | Early-war fighter | `vvs-shvak`, `vvs-shkas` | `rs-82`, `fab-50sv`, `fab-100` | `Fit.VvsFighter` / `Vvs` | **done** |
| EF2-05 | `po2` | Polikarpov Po-2 (U-2VS) | VVS | Light night bomber | `vvs-shkas` (rear) | `fab-50sv`, `fab-100` | Open cockpit / `Vvs` + `po2_stations.glb` (rear ShKAS) | **done** |
| EF2-06 | `hs129` | Henschel Hs 129 B-2 | Axis | Anti-tank attack | `lw-mk103-heavy`, `lw-mg151-mgeschoss`, `lw-mg17-fighter` | `sc-50`, `sd-50`, `ab-250` | `Fit.Bf110` / Luftwaffe | **done** |
| EF2-07 | `il4` | Ilyushin Il-4 (DB-3F) | VVS | Long-range medium bomber | `vvs-shkas`, `vvs-ub-127` | `fab-100`, `fab-250sv`, `fab-500sv` | `Fit.VvsTwin` / `Vvs` + `il4_stations.glb` (OPB-1R + 3 gunners) | **done** |

## Requirements and Constraints

- **Provenance & ADR-0015 Protection:** Only forensically vetted CC0 1.0 or CC BY 4.0 base meshes
  (all bundled materials, textures, UVs, decals, placeholder pilots, and cameras stripped; never
  commit raw cache GLBs). All 4K BC7 PBR skins (`Spec 0114`), hero cockpits (`Spec 0016`), crew
  stations (`Spec 0095`), and single-aircraft Blender builders are 100% original Protected
  ADR-0015 artwork (`LICENSE-ASSETS.md`). Zero banned historical tail emblems anywhere.
- **Zero-Defect Geometry & Optics:** Every aircraft passes `validate_aircraft.py` (0 warnings/failures),
  `audit_control_surfaces.py` (0 overlay/nonmanifold/residual), `check_cockpit_geometry.py --strict-controls`
  (0 authored-part defects), `check_cockpit_parts.py` (`_PART_ID` stripped),
  `measure_windscreen_geometry.py --check`, `cockpit_smoke_test.sh`, `aircraft_texture_import.py --check`
  (BC7), `check_gun_placement.py`, and `check_crew_stations.py --require-all`.
- **Determinism, File-Size Ratchet & Non-Regression:** Zero per-tick heap allocations (ADR-0007),
  existing aircraft takeoff goldens unchanged (`spitfire-mk9` `648.0 m / 5483 / 61A9FB5739948190`),
  and all new/edited C# files kept `<= 1,200` lines (`check_file_sizes.py`, splitting `.Wave3Phase2.cs`
  partials whenever needed).

## Plan

1. [x] **Yakovlev Yak-1 (`yak1`, fleet `40 -> 41`):** CC BY 4.0 `manilov.ap` base mesh, Protected
   ADR-0015 4K BC7 VVS AMT-4/AMT-6/AMT-7 `"12"` skin, hero razorback cockpit (`Fit.VvsFighter`,
   64 mm enclosed armoured windscreen, PBP-1 sight, 0 defects), Klimov M-105PA FDM + ShVAK/ShKAS
   + `6x-rs82`/`2x-fab50sv`/`2x-fab100`, full 14/14 gates.
2. [x] **Tupolev Tu-2S (`tu2`, fleet `41 -> 42`):** CC0 1.0 `mgg8` base mesh, Protected ADR-0015
   4K BC7 VVS `"White 08"` skin, hero twin-engine cockpit (`Fit.VvsTwin`), 3× 12.7 mm UBT defensive
   stations (`tu2_stations.glb`), 2× ASh-82FN FDM + wing-root ShVAK + FAB-250/500 loadouts.
3. [x] **Lavochkin La-7 (`la7`, fleet `42 -> 43`):** Late-war ASh-82FN fighter, 176th GIAP
   `"White 27"` 4K BC7 skin, hero cockpit (55 mm K-4 armoured glass, PBP-1A sight), 2× ShVAK + FAB.
4. [x] **Polikarpov I-16 Type 24 (`i16`, fleet `44 -> 45`):** Early-war M-63 radial fighter,
   retractable gear, hero cockpit, ShVAK/ShKAS + RS-82/FAB loadouts.
5. [x] **Polikarpov Po-2 (`po2`, fleet `46 -> 47`):** Open-cockpit U-2VS "Night Witches" biplane,
   fixed gear + tail skid, rear ShKAS 3D gunner station (`po2_stations.glb`), low-Vne airborne
   spawn protection, M-11D FDM + FAB loadouts.
6. [x] **Henschel Hs 129 B-2 (`hs129`, fleet `45 -> 46`):** CC0 1.0 `mgg8` base mesh (clean fin,
   zero banned emblems), 4.(Pz)/Sch.G 1 `S9+HK` 4K BC7 skin, 75 mm Panzerglas armoured tub cockpit
   (`Fit.Bf110`, Revi C/12D), 2× Gnome-Rhône 14M-4/5 FDM + conformal 30 mm MK 103 + MG 151/20 + MG 17.
7. [x] **Ilyushin Il-4 (`il4`, fleet `43 -> 44`):** CC BY 4.0 base mesh, VVS ADD `"White 15"` 4K
   BC7 skin, hero twin-engine cockpit (`Fit.VvsTwin`), 4 non-pilot stations (`il4_stations.glb`:
   prone OPB-1R bombardier + nose/dorsal/ventral gunners), 2× M-88B FDM + FAB loadouts, plus full
   owner checkout rebuild.

## Acceptance and Verification

```bash
flock -o /tmp/iron-skies-gate.lock bash -c 'set -o pipefail; tools/run_gates.sh --changed origin/main'
python3 tools/check_crew_stations.py --require-all
python3 tools/aircraft_texture_import.py --check
```

Every merged PR must pass the full 14-check `tools/run_gates.sh` tier (`GATE PASSED`), keep all
prior aircraft takeoff goldens unchanged, and maintain `0` license/doc/file-size/crew-station/BC7
errors.

## Risks and Decisions

- **Spec numbering:** PR #45 claimed `0117` (`0117-expanded-weather-presets-and-semi-dynamic.md`)
  on `main` before Phase 2 aircraft began merging; Phase 2 therefore uses `0118` per
  `tools/workflow/status.py --next-number`.
- **Sequential additive fleet integration:** All 7 aircraft branches branched from `7d010a2b`
  independently (`40 -> 41`); the PR integrator lands them one by one (`40 -> 41 -> ... -> 47`),
  reconciling fleet counts, `AirTrafficPlan` unique IDs, `FleetExteriorKinematicsModel.Wave3*.cs`,
  `FleetExhaustAndPropModel.Wave3*.cs`, `takeoff_goldens.json`, and documentation tables on each
  merge.

## Remaining Work

None — all 7 Eastern Front Phase 2 Tier A aircraft (`yak1`, `tu2`, `la7`, `il4`, `i16`, `hs129`,
`po2`) are integrated (`47 / 47` playable aircraft), followed by the 4-step main checkout rebuild.

## Changelog

- 2026-12-25 — `feature/0118-po2` — Landed **Polikarpov Po-2 (U-2VS "Night Witches", `po2`)** with
  4K BC7 46th Guards `"18"` skin, 0-defect open front cockpit (`open_cockpit = true`), rear Tur-8
  ShKAS 3D gunner station (`po2_stations.glb`), linked biplane `AileronLowerL/R` binding, low-Vne
  airborne/AI spawn speed protection, and Shvetsov M-11D FDM + FAB loadouts, expanding the shipped
  fleet from `46` to **`47` aircraft** and closing Spec 0118 as **`done`** (plus 3 Phase 1/2 swarm
  workflow lessons recorded in `docs/wiki/pitfalls-and-gotchas.md`).
- 2026-12-25 — `feature/0118-hs129` (PR #53) — Landed **Henschel Hs 129 B-2 (`hs129`)** with 4K BC7
  4.(Pz)/Sch.G 1 `S9+HK` skin (clean fin, zero banned emblems), 75 mm Panzerglas armoured tub
  cockpit (`Fit.Bf110`, Revi C/12D), 2× Gnome-Rhône 14M-4/5 FDM, and ventral 30 mm MK 103 +
  MG 151/20 + MG 17 armament, expanding the shipped fleet from `45` to **`46` aircraft**.
- 2026-12-25 — `feature/0118-i16` (PR #52) — Landed **Polikarpov I-16 Type 24 (`i16`)** with 4K BC7 VVS
  `"White 11"` skin, 0-defect open hero cockpit (`Fit.VvsFighter` 0–300 °C CHT), and Shvetsov M-63
  FDM + ShVAK/ShKAS/RS-82/FAB loadouts, expanding the shipped fleet from `44` to **`45` aircraft**.
- 2026-12-25 — `feature/0118-il4` (PR #51) — Landed **Ilyushin Il-4 (DB-3F) (`il4`)** with 4K BC7 VVS ADD
  `"White 15"` skin, 0-defect hero cockpit (`Fit.VvsTwin` 0–300 °C CHT scaling), and 4 non-pilot
  crew stations (`il4_stations.glb`: OPB-1R bombardier + nose/dorsal/ventral gunners), expanding
  the shipped fleet from `43` to **`44` aircraft**.
- 2026-12-25 — `feature/0118-la7` (PR #50) — Landed Step 3 **Lavochkin La-7 (`la7`)** with 4K BC7 VVS
  176th GIAP `"White 27"` skin and 0-defect hero cockpit, expanding the shipped fleet from `42`
  to **`43` aircraft**.
- 2026-12-25 — `feature/0118-tu2` (PR #49) — Landed Step 2 **Tupolev Tu-2S (`tu2`)** with 3× 12.7 mm UBT
  defensive stations (`tu2_stations.glb`), expanding the shipped fleet from `41` to **`42` aircraft**.
- 2026-12-25 — `feature/0117-yak1` (PR #47) — Created Spec 0118 (Eastern Front Air War Phase 2) and landed
  Step 1 **Yakovlev Yak-1 (`yak1`)**, expanding the shipped fleet from `40` to **`41` aircraft**.
