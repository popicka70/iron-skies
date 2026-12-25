# 0113 — Sketchfab WW2 ground, rail, airfield & AAA asset wave 2

**Status:** done
**Updated:** 2026-12-25
**Area:** vehicles, airfields, combat, art, tools, docs

> **Related:** [Spec 0035](0035-ww2-military-airfields-1940-1945.md), [Spec 0063](0063-destructible-ground-vehicles-and-trains.md), [Spec 0065](0065-destructible-integrated-aaa-and-radars.md), [Spec 0072](0072-singleplayer-300km-ambient-traffic.md), [ADR-0015](../adr/0015-open-code-protected-assets.md)

## Goal

Replace low-poly procedural placeholders (`panzer-iv-h`, `tiger-i`, `armored-gun-car`, heavy Flak 88 boxes) and expand WW2 European ground, rail, airfield, and Map Editor asset variety using 11 forensically audited CC BY 4.0 Sketchfab meshes normalized to Iron Skies' zero-texture colour-only PBR pipeline, zero-allocation runtime renderers, and deterministic traffic/placement catalogs.

## Current state

Twelve raw Sketchfab CC BY 4.0 downloads (cached locally outside Git under `/home/pavel/.cache/iron-skies/sketchfab-ground-20261225/`) passed full provenance forensics (SHA-256 matched; zero War Thunder, World of Warships, NinjaRipper, SketchUp 3D Warehouse, FlightGear GPL, or swastika signatures). Eleven models were adapted into shipped GLBs; `t2_hangar.glb` (668 tris, single-material bare box) was retained in reserve unused because the existing original `game/assets/airfields/models/raf-t2-hangar.glb` (922 tris, 5 materials, open doors, trusses, brick annexes) is strictly higher geometric fidelity.

| Shipped asset | Source (CC BY 4.0) | Tris | Size | Dimensions (L×W×H m) | Wiring |
| --- | --- | ---: | ---: | --- | --- |
| `game/assets/vehicles/ground/panzer-iv-h.glb` | Greg McKechnie (`098195c9…`) | 13,845 | 874.5 KB | 6.70 × 3.06 × 2.74 | Upgraded `panzer_iv_h` + `RoadVehicleRoster` |
| `game/assets/vehicles/ground/tiger-i.glb` | M1RON (`5dde7ae0…`) | 9,943 | 733.3 KB | 8.45 × 3.65 × 3.78 | Upgraded `tiger_i` + `RoadVehicleRoster` |
| `game/assets/vehicles/ground/sdkfz-222.glb` | vmatthew (`959ff84a…`) | 9,940 | 636.9 KB | 4.80 × 2.07 × 1.94 | New `sdkfz_222` (Axis ArmoredCar) |
| `game/assets/vehicles/ground/kv1-e.glb` | Artieee (`a23d2ed1…`) | 11,501 | 721.5 KB | 6.75 × 3.29 × 2.71 | New `kv1_e` (Soviet HeavyTank) |
| `game/assets/vehicles/ground/opel-blitz-flatbed.glb` | Ravrt (`74f021f1…`) | 5,241 | 185.5 KB | 6.02 × 2.20 × 2.76 | New `opel_blitz_flatbed` (Axis UtilityTruck) |
| `game/assets/vehicles/trains/armored-gun-car.glb` | Alexandr Kovbasa (`6dc5bc10…`) | 11,497 | 671.1 KB | 7.00 × 2.95 × 3.04 | Upgraded `armoured_gun_car_bp42` + `RailConsistTemplates` |
| `game/assets/vehicles/trains/loco-lner-a4.glb` | timblewee (`f4d0c3a9…`) | 14,362 | 737.0 KB | 14.17 × 2.88 × 4.19 | New `lner_a4_wartime` (Allies SteamLocomotive) |
| `game/assets/combat/models/flak-88-18.glb` | Liminal Bifrost (`f7bcf845…`) | 7,933 | 326.5 KB | 7.60 × 5.96 × 2.84 | `AaaSiteRenderer.ModelLoader.cs` (`AaaHeavyGuns`) + Map Editor |
| `game/assets/airfields/models/raf-j-hangar.glb` | ElectricL (`d86713d6…`) | 8,162 | 407.0 KB | 76.00 × 52.33 × 13.96 | `AirfieldStructureLayout` (`RafBomberClassA` / `RafFighterSector`) + Map Editor |
| `game/assets/airfields/models/casemate-bunker.glb` | matousekfoto (`11ae7599…`) | 8,400 | 195.0 KB | 7.05 × 9.60 × 3.04 | `AirfieldStructureLayout` (`NormandyAlg` / `Luftwaffe*` / `AlpineValleyBase`) + Map Editor |
| `game/assets/airfields/models/french-house-ww2.glb` | Thomas Visona (`b79fc746…`) | 10,799 | 770.2 KB | 6.08 × 8.30 × 7.84 | `AirfieldStructureLayout` (`NormandyAlg` / `LuftwaffeFeldflugplatz`) + Map Editor |

Total net asset payload added/replaced across all 11 GLBs: `~6.25 MB` (`images=0`, `textures=0`, `samplers=0`, `animations=0`, `uv=False`, `vcol=False`, `Y_min == 0.000`).

## Requirements and constraints

- **Provenance & ADR-0015:** Forensic GLB/FBX audit before adaptation; strip all bundled textures/UVs/empties/animations; assign original Protected ADR-0015 colour-only PBR palettes; register every file in directory `LICENSE` files, `art/reference-models/README.md`, and `docs/assets-and-licensing.md` (`tools/check_licenses.py` exit 0).
- **Coordinate conventions:** Road and rail GLBs export `+X` forward, `+Y` up, `+Z` right, `Y=0` tyre/track/railhead contact (standard `1.435 m` rail gauge for trains). Airfield and AAA GLBs export `-Z` forward, `+Y` up, `+X` right, `Y=0` ground contact as a single multi-material mesh compatible with `airfield_prop.gdshader` vertex-colour baking.
- **Zero-alloc & file-size ratchet:** Engine-free `RoadVehicleRoster`, `RailConsistTemplates`, and `MapEditorModel.Placeables` stay deterministic with `0 B` hot-path allocations; all C#/Python files stay within `tools/check_file_sizes.py`.

## Plan

1. [x] Forensic audit of all 12 raw Sketchfab CC BY 4.0 downloads.
2. [x] Adapt 5 ground vehicles (`adapt_ccby_ground_wave2.py`), expand `ground_vehicles.json` to 19 archetypes, wire `RoadVehicleRoster.cs`, and verify Cycles renders & tests.
3. [x] Adapt 2 trains (`adapt_ccby_trains_wave2.py`), expand `trains.json` to 14 archetypes, wire `RailConsistTemplates.cs`, and verify Cycles renders & tests.
4. [x] Adapt Flak 18, RAF Type J hangar, casemate bunker, and French house (`adapt_ccby_airfield_aaa.py`), wire `AaaSiteRenderer.ModelLoader.cs`, `AirfieldStructureLayout.cs`, and `MapEditorModel.Placeables.cs`, and verify Cycles renders & tests.
5. [x] Integrate all three branches on `feature/0112-sketchfab-ground-assets`, run Godot headless `--import`, update provenance/licensing/spec/wiki records, verify live in-game Godot captures, and pass full merge gates.

## Acceptance and verification

- `dotnet build game/IronSkies.Game.csproj` (0 warnings, 0 errors).
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` (3,970 / 3,970 passed).
- `python3 tools/check_licenses.py`, `python3 tools/check_docs.py`, `python3 tools/check_file_sizes.py`, `python3 tools/workflow/retro.py check` (all exit 0).
- `set -o pipefail; tools/run_gates.sh --changed origin/main` (`GATE PASSED`).
- Live in-game Godot visual inspection of road convoy, rail train, airfield structures, and AAA heavy Flak 18 battery under isolated `XDG_DATA_HOME`.

## Risks and decisions

- **Retained existing `raf-t2-hangar.glb`:** Raw `t2_hangar.glb` is a 668-tri single-material closed box with a `-4.57 m` skirt; keeping our 922-tri 5-material `raf-t2-hangar.glb` preserves open sliding doors, interior trusses, and brick annexes.
- **LNER A4 tender decoupling:** Stripped the coupled tender from `class_a4_sir_nigel_gresley_wartime_black.glb` so `TrainConsistSim` couples `tender_br52` dynamically like all other steam locomotives without overlap on tight curves.
- **Heavy Flak procedural fallback:** `AaaSiteRenderer.ModelLoader.cs` converts `flak-88-18.glb` into an `airfield_prop.gdshader`-compatible vertex-coloured `ArrayMesh` once at startup and retains the procedural box fallback if the GLB is absent (e.g., clean MIT clone).

## Remaining work

- None; ready for PR merge and main-checkout rebuild after verifier sign-off.

## Changelog

- 2026-12-25 — Integrated Wave 2 CC BY 4.0 ground vehicles, trains, airfield structures, and 8.8 cm Flak 18 (11 adapted GLBs), updated provenance/licensing/wiki, and verified live Godot renders + merge gates.
