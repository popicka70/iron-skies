# Messerschmitt Bf 109 F-2 — Validation Record

## Historical Identity & Sources
- **Variant:** Messerschmitt Bf 109 F-2 *"Friedrich"* (early 1941 Eastern Front / Channel configuration).
- **Powerplant:** Daimler-Benz DB 601N inverted V-12 (33.9 L, fluid-coupled single-stage supercharger, 100-octane C3 fuel):
  - Sea level: 1,175 PS (1,159 hp)
  - 2,100 m (emergency): 1,270 PS (1,253 hp)
  - 4,900 m (full-throttle height): 1,170 PS (1,154 hp)
- **Propeller:** 3-blade VDM 9-11207 (3.00 m diameter, gear ratio `0.532`, CW rotation from cockpit).
- **Armament:** 1× 15 mm MG 151/15 motorcannon (200 rds) firing through the propeller hub + 2× 7.92 mm MG 17 cowling machine guns (500 rpg).
- **External stores (`loadouts.json`):** `1x300l-tank` (300 L ETC 500/IXb), `1xsc250` (SC 250 Jabo), `4xsc50` (ER 4 adapter).
- **Mass & geometry:** 9.92 m span, 8.94 m length, 16.05 m² wing area, 2,140 kg empty / 296 kg fuel / 294 kg pilot & ammo / 2,730 kg loaded.

## Performance Comparison (Model vs Published)

| Metric | Published Reference | Measured (Model) | Status |
|---|---|---|---|
| Max speed @ SL | ~528 km/h | **535.2 km/h** | +1.4% (within ±4%) |
| Max speed @ 2,100 m | — | **572.2 km/h** | Logged |
| Max speed @ 4,900 m | ~615 km/h | **620.1 km/h** | +0.8% (within ±4%) |
| Initial climb @ SL | 16.4–16.7 m/s combat / 18–21 m/s emergency | **19.62 m/s** (full power, 74 m/s) | Within emergency band |
| Clean stall (2,730 kg) | ~155 km/h | **~155 km/h** | Passes `Bf109f2DataTests` (±8%) |
| Hands-off cruise (2,000 m, 60 s) | `|p| ≤ 0.055 deg/s`, `|φ| ≤ 3°`, `|β| ≤ 0.3°` | **max `|p| = 0.0076 deg/s`, `|β| = 0.0036°`, `dAlt = -1.9 m`** | Passes |

## Rigging & Stability Calibration
Solved via 3×3 Gauss-Newton trim equilibrium at 2,000 m, 80% `Vmax` (456.3 km/h):
- `finOffsetDeg`: `1.6296`
- `wingWashInDiffDeg`: `0.1533`
- `fixedElevatorTabBias`: `-0.00981`
- `slipstreamTorqueRecovery`: `0.62` (matches Bf 109 G-6/K-4 radiator/fuselage swirl recovery)

## Determinism & Goldens
- **`MultiEngineTests` 10 s airborne trajectory hash:** `0x80D872C982F2525AUL`
- **Takeoff golden (`tests/data/takeoff_goldens.json`):** `distance_m: 778.0`, `tick: 5893`, `hash: 5A95BA8458B86F79` (24 s, 59.4 m/s)

## 3D Model, Cockpit & Licensing
- **Exterior GLB:** `bf109-f2_lod0.glb` (55,497 geared tris, span 9.92 m, length 8.9561 m, 0 validation warnings/failures, 0 missing contract nodes); LOD1/LOD2 generated via `build_lods.py`; hit volumes `worst 100%`.
- **Hood sill & roof width (3-view aligned):** narrowed `CanopyHoodGlass` / `HoodPane` sill width from `0.720 m` to **`0.5900 m`** (roof band **`0.3631 m`**, matching the ~0.58–0.59 m sill / ~0.33–0.36 m roof on the 3-view inside the `0.732 m` fuselage) with smooth camouflaged fuselage shoulders (`add_cockpit_sill_shoulder`) and refitted windscreen skirts and cockpit sill coaming/cheek liners/hinges/latch.
- **Paint scheme:** Original ADR-0015 4K PBR Summer 1941 RLM 74/75/76 with RLM 04 yellow nose cowling and rudder, `"Black 1"`, W.Nr. `8102`, white-tip spinner, zero swastikas (`check_airframe_skin.py` 0 patches > 80 cm², `check_normal_maps.py` OK).
- **Hero cockpit:** `bf109-f2_cockpit.glb` (`check_cockpit_geometry.py --strict-controls --strict-bar-ends --require-extended-see-through`: 8/8 PASS, 0 authored-part defects, `glazing_fit 1.63 mm`, `frames_hug_glass 22.00 mm`, `see-through 0.0 / 0.0 deg²`, `bar_ends 0/19`; `--cockpit-audit` `0.000%` unlined across 21 poses; `MG 151/15 · 2× MG 17` and `REVI C/12D Fl. 52950` placards).
- **Windscreen optics:** `bf109-f2` measured rake `38.8°`, `69.8 mm` armour glass, boreline `W = 1.000` (`measure_windscreen_geometry.py --check` PASS), synced in `ArmoredWindscreenOptics.cs`.
- **Provenance:** Exterior mesh adapted from CC BY 4.0 `BF-109_F2_Grounded.fbx` by GRIP420 (Sketchfab `e48914913f2140158bee87495916d64e`); 4K PBR textures, imposter, skin builder, and hero cockpit are Protected ADR-0015 (`LICENSE-ASSETS.md`).
