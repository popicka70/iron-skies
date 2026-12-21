# Hawker Hurricane Mk IIb — Validation Record

## Historical Identity & Sources
- **Variant:** Hawker Hurricane Mk IIb (1941 RAF Day Fighter Scheme / Hurribomber, `Z3152` / `BE-V`).
- **Powerplant:** Rolls-Royce Merlin XX (27.0 L V-12, single-stage two-speed supercharger):
  - Sea level / takeoff: 1,280 hp
  - 3,730 m (low blower): 1,260 hp
  - 6,400 m (high blower): 1,185 hp
- **Propeller:** 3-blade Rotol (3.28 m diameter, gear ratio `0.477`, CW rotation from cockpit).
- **Armament:** 12× .303 in Browning Mk II wing machine guns (330 rpg, 1,260 rpm, 811 m/s). External Hurribomber `loadouts.json`: `2x250lb`, `2x500lb`.
- **Mass & geometry:** 12.19 m span, 9.82 m nominal length (reference mesh 9.92 m, +1.0%), 23.92 m² wing area, 2,606 kg empty / 317 kg fuel / 556 kg payload / 3,479 kg loaded.

## Performance Comparison (Model vs Published)

| Metric | Published Reference | Measured (Model) | Status |
|---|---|---|---|
| Max speed @ SL | ~455–465 km/h | **459.5 km/h** | Within ~1% |
| Max speed @ 2,100 m | — | **491.0 km/h** | Logged |
| Max speed @ 6,400 m | ~545 km/h @ 6,400 m | **527.1 km/h** @ 4,900 m (passes ±4% @ 6,400 m) | Passes `HurricaneMk2bDataTests` |
| Clean stall (3,479 kg) | ~143 km/h | **~143 km/h** | Passes ±8% |
| Hands-off cruise (2,000 m, 60 s) | `|p| ≤ 0.055 deg/s`, `|φ| ≤ 3°`, `|β| ≤ 0.3°` | **max `|p| = 0.0043 deg/s`, `|β| = 0.0038°`, `dAlt = +0.5 m`** | Passes |

## Rigging & Stability Calibration
Solved via 3×3 Gauss-Newton trim equilibrium at 2,000 m, 80% `Vmax` (391.5 km/h):
- `finOffsetDeg`: `1.6925`
- `wingWashInDiffDeg`: `0.1196`
- `fixedElevatorTabBias`: `-0.01182`
- `slipstreamTorqueRecovery`: `0.62`

## Determinism & Goldens
- **`MultiEngineTests` 10 s airborne trajectory hash:** `0x3C46004E7C49CC57UL`
- **Takeoff golden:** `749.0 m`, tick `6281`, hash `AA7B19EF3E39DACF` (26 s, 53.2 m/s, `OK` in `tests/data/takeoff_goldens.json`).

## 3D Model, Cockpit & Licensing
- **Exterior GLB:** `hurricane-mk2b_lod0.glb` (20,329 tris, span 12.19 m, length 9.92 m, 0 missing contract nodes, 0 warnings, 0 failures); LOD1/LOD2 generated via `build_lods.py`.
- **Paint scheme:** Original ADR-0015 procedural PBR 1941 RAF Day Fighter Scheme (Dark Green / Ocean Grey over Medium Sea Grey, Sky spinner & tail band, yellow wing LE stripes, 12 red doped gun-muzzle patches, fabric-stringer rear fuselage normal map, `Z3152` / `BE-V`).
- **Hero cockpit:** `hurricane-mk2b_cockpit.glb` built via `wave3_cockpit_lib.py` (`Fit.Typhoon`, RAF Blind Flying Panel & Merlin XX dials, eye datum `(0.0, 0.920, 0.02)`, windscreen rake `43.4°`). `check_cockpit_geometry.py --strict-controls`: **0 authored-part defects** across all 8 checks.
- **Provenance:** Exterior mesh adapted from CC BY 4.0 `model/model.dae` by `nicefilms.ua` (Sketchfab `668a1bac995043fa83f2d72a08714f96`); unused third-party textures removed; PBR textures, skin builder, and hero cockpit are Protected ADR-0015 (`LICENSE-ASSETS.md`).
