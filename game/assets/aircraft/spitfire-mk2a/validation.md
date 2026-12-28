# Supermarine Spitfire Mk IIa — Validation Record

## Historical Identity & Sources
- **Variant:** Supermarine Spitfire Mk IIa (Battle of Britain 1940, No. 19 Squadron `P7350` / `QV-K`).
- **Powerplant:** Rolls-Royce Merlin XII (27.0 L V-12, single-stage single-speed supercharger, 100-octane fuel):
  - Sea level: 1,110 hp
  - 1,525 m: 1,175 hp
  - 5,330 m (full-throttle height): 1,175 hp
- **Propeller:** 3-blade Rotol (3.28 m diameter, gear ratio `0.477`, CW rotation from cockpit).
- **Armament:** 8× .303 in Browning Mk II wing machine guns (350 rpg, 1,260 rpm, 811 m/s). No external bomb stores (clean interceptor; exempt in `LoadoutLoaderTests`).
- **Mass & geometry:** 11.23 m span, 9.12 m overall length (`11.230 × 9.120 × 3.627 m`, 0.00% error vs 29 ft 11 in; Spec 0136 short-fuselage fix lengthened aft monocoque −0.375 m & nose cowl +0.068 m from 8.68 m to 9.12 m, wheelbase `5.32 → 6.16 m`, `12.8°` ground stance), 22.48 m² wing area, 2,223 kg empty / 277.6 kg fuel / 364.4 kg payload / 2,865 kg loaded.

## Performance Comparison (Model vs Published)

| Metric | Published Reference | Measured (Model) | Status |
|---|---|---|---|
| Max speed @ SL | ~485–495 km/h | **476.9 km/h** | Within ~2% |
| Max speed @ 2,100 m | — | **512.3 km/h** | Logged |
| Max speed @ 4,900–5,330 m | ~574 km/h @ 5,330 m | **567.2 km/h** @ 4,900 m | Within ±4% (`SpitfireMk2aDataTests`) |
| Clean stall (2,865 kg) | ~130 km/h | **~130 km/h** | Passes ±8% |
| Hands-off cruise (2,000 m, 60 s) | `|p| ≤ 0.055 deg/s`, `|φ| ≤ 3°`, `|β| ≤ 0.3°` | **max `|p| = 0.0070 deg/s`, `|β| = 0.0044°`, `dAlt = +0.3 m`** | Passes |

## Rigging & Stability Calibration
Solved via 3×3 Gauss-Newton trim equilibrium at 2,000 m, 80% `Vmax` (408.4 km/h):
- `finOffsetDeg`: `1.4238`
- `wingWashInDiffDeg`: `0.1170`
- `fixedElevatorTabBias`: `-0.03298`
- `slipstreamTorqueRecovery`: `0.62`

## Determinism & Goldens
- **`MultiEngineTests` 10 s airborne trajectory hash:** `0x780DAC28F2AE9EEBUL`
- **Takeoff golden:** `628.0 m`, tick `5454`, hash `CFD1A2B2C1A1E26D` (22 s, 52.3 m/s, `OK` in `tests/data/takeoff_goldens.json`; updated from pre-length-fix `5.32 m` wheelbase golden `631.0 m`, tick `5491`, 22 s, 52.2 m/s, hash `59ED921F1CA90F5A` after correcting tail contact `X = -4.50 -> -5.34 m`, `Z = 0.280 -> 0.171 m` and main `Z = 1.559 -> 1.569 m` to match the true `6.16 m` wheelbase and `12.8°` ground line with `0.5 mm` contact error).

## 3D Model, Cockpit & Licensing
- **Exterior GLB:** `spitfire-mk2a_lod0.glb` (45,458 tris with Spec 0136 gear & wells, span 11.230 m, length 9.120 m, starboard glycol radiator `+X`, port oil cooler `-X`, 0 missing contract nodes, `audit_gear.py` PASS: `0` pokes/clashes, `wheelbase 6.16 m`, `contact_mm 0.5`); LOD1/LOD2 generated via `build_lods.py`, `damage.json` hit volumes `worst 99%`, `imposter.png` `104,281 px`.
- **Paint scheme:** Original ADR-0015 procedural PBR Battle of Britain 1940 RAF Dark Earth / Dark Green over Sky Type S (`P7350` / `QV-K`, 8 red doped gun-muzzle patches, Sky spinner & rear fuselage band).
- **Hero cockpit:** `spitfire-mk2a_cockpit.glb` adapted from `build_spitfire_cockpit.py`, loaded via `SpitfireCockpit` (shared RAF eye datum `(0.0, 0.731, 0.05)`). `cockpit_card_audit.py`: **51 cards, 0 problems**. `check_cockpit_geometry.py --strict-controls`: **0 authored-part defects** across all 8 checks (1,845 authored parts).
- **Provenance:** Exterior mesh adapted from CC BY 4.0 `Sketchfab_2022_10_10_14_48_42.blend` by `barking_dogo` (Sketchfab `a49be5ab6d624e75b55231948a31b1b3`); PBR textures, skin builder, and hero cockpit are Protected ADR-0015 (`LICENSE-ASSETS.md`).
