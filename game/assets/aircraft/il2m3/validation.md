# Ilyushin Il-2M3 Shturmovik — Validation Record

## Historical Identity & Sources
- **Variant:** Ilyushin Il-2M3 (1944 swept-wing two-seat armoured ground-attack *Shturmovik*, 1944 Guards Assault Aviation Regiment tactical `"24"`).
- **Powerplant:** Mikulin AM-38F (46.66 L liquid-cooled V-12, single-speed low-altitude centrifugal supercharger):
  - Takeoff / *forsazh* (below 750 m, 10 min limit): 1,720 hp @ 2,350 rpm (`1,282,604 W`, `51.2 inHg`)
  - Nominal rated power: 1,550 hp @ 2,150 rpm from sea level to 750 m critical altitude, density decay exponent `1.05` above 750 m
- **Propeller:** 3-blade AV-5L-158 constant-speed metal propeller (3.60 m diameter, gear ratio `0.732`, CW rotation from cockpit).
- **Armament & Protection:**
  - Heavy rolled steel *bronekorpus* armoured fuselage tub + 64 mm flat K-4 armoured windscreen (`structuralHealth: 2100`).
  - Forward wing battery: 2× 23 mm VYa-23 cannons (`vvs-vya23`, 150 rpg, 600 rpm, 890 m/s) + 2× 7.62 mm ShKAS MGs (`vvs-shkas`, 750 rpg, 1,800 rpm, 825 m/s).
  - Defensive rear station: 1× flexible 12.7 mm Berezin UBT (`vvs-ub-127`, 150 rds, aft upper arc with ventral hull and vertical tail-fin occlusion cutouts, open slipstream bay in `crew.json`).
  - External & internal ground-attack loadouts (`loadouts.json`): `4x-fab100`, `2x-fab250`, `4x-rs82+4x-fab100`, `4x-rs132`.
- **Mass & geometry:** 14.60 m span, 11.65 m length, 38.5 m² wing area (15° swept outer wing panels), 4,525 kg empty / 535 kg fuel / 1,100 kg fixed crew+armour+ammo payload / 6,160 kg loaded.

## Performance Comparison (Model vs Published)

| Metric | Published Reference | Measured (Model) | Status |
|---|---|---|---|
| Max speed @ SL (nominal 1,550 hp) | ~390 km/h | **393.8 km/h** (+0.97%) | Passes `Il2m3DataTests` (±3%) |
| Max speed @ SL (*forsazh* 1,720 hp) | ~404–414 km/h | **409.6 km/h** | Verified |
| Max speed @ 750 m (rated FTH) | ~404 km/h | **402.6 km/h** | Verified |
| Max speed @ 1,500 m | ~410 km/h | **399.0 km/h** (-2.68%) | Passes `Il2m3DataTests` (±3%) |
| Max speed @ 6,000 m | — | **340.3 km/h** | Passes `HighSpeedAndEnvelopeTests` |
| Sea-level climb (nominal 1,550 hp) | ~7.0 m/s | **6.75 m/s** @ 232 km/h (-3.57%) | Passes `Il2m3DataTests` (±5%) |
| Clean stall (6,160 kg) | ~145 km/h | **145.1 km/h** (+0.07%) | Passes `Il2m3DataTests` (±5%) |
| Landing-flap stall (6,160 kg) | ~125 km/h | **124.9 km/h** | Verified |
| Hands-off cruise (2,000 m, 60 s) | `|p| ≤ 0.055 deg/s`, `|φ| ≤ 3°`, `|β| ≤ 0.3°` | **max `|p| = 0.0039 deg/s`, `|φ| = 0.159°`, `|β| = 0.0044°`, `dAlt = +0.5 m`** | Passes `CruiseStabilityTests` & `FleetEnvelopeTests` |

## Rigging & Stability Calibration
Solved via 3×3 Gauss-Newton trim equilibrium at 2,000 m, 80% `Vmax` (325.7 km/h):
- `finOffsetDeg`: `1.7980`
- `wingWashInDiffDeg`: `0.0913`
- `fixedElevatorTabBias`: `0.03119`
- `slipstreamTorqueRecovery`: `0.62`

## Determinism & Goldens
- **`MultiEngineTests` 10 s airborne trajectory hash:** `0x753C55C04D87F520UL`
- **Takeoff golden:** `922.0 m`, tick `8093`, hash `196FE004E6BE7E46` (33 s, 49.9 m/s, max-bank `0.20°`, max-heading-error `1.33°`, `OK` in `tests/data/takeoff_goldens.json`).

## 3D Model, Cockpit & Licensing
- **Exterior GLB:** `il2m3_lod0.glb` (`65,972` tris incl. gear/wells, bounds `14.599 × 11.645 × 4.131 m`, 0 missing contract nodes, 0 warnings, 0 failures via `validate_aircraft.py`); LOD1 (45%) & LOD2 (16%) generated via `build_lods.py`; `951×951` side-view `imposter.png`. Its `[[tip]]` step in `art/aircraft/il2m3/gear.toml` removes the 17 mm faceted rudder step behind the hinge (2026-12-27, `check_fin_tip.py`: `17.0 / 17.0 / 21.9 mm` -> `2.9 / 3.2 / 2.9 mm` in LOD0/1/2; textures unchanged).
- **Paint scheme:** Original ADR-0015 procedural 4K PBR 1944 VVS 3-tone NKAP attack camouflage (AMT-4 Green / AMT-1 Light Brown / AMT-12 Dark Grey over AMT-7 Light Blue undersides), white/red-outlined Red Stars on wings and rear fuselage/fin, white tactical `"24"` readable left-to-right on both sides, riveted *bronekorpus* steel seams vs birch-plywood aft hull, AM-38F exhaust soot, cordite staining (`tools/blender/build_il2m3_skin.py`).
- **Hero cockpit & rear gunner station:** `il2m3_cockpit.glb` (`32,312` tris, `Fit.VvsFighter` metric AM-38F panel, 64 mm flat K-4 armoured windscreen at `38.05°` rake tied into front greenhouse bow, PBP-1B reflector sight, ESBR-3P salvo box, eye datum `(0.0, 0.900, 0.740)` Godot / `(0.0, -0.740, 0.900)` Blender) and `il2m3_stations.glb` (`205.3 KB`, `3,828` tris, VUB-3 rear 12.7 mm UBT semi-turret with unobstructed `EyeTrack_rear`/`EyeAds_rear`, passing `check_crew_stations.py --require-all`). `check_cockpit_geometry.py --strict-controls`: **0 authored-part defects** across all 8 checks (`glazing_fit` worst `4.27 mm`); `measure_windscreen_geometry.py --check il2m3`: **PASS** (`64.0 mm` glass, `38.0°` rake, `-0.0 mm` refl Δy, `188.2 mm` headroom, `W 0°=1.000`, `W -2°=1.000`).
- **Provenance:** Exterior mesh adapted from CC0 1.0 Public Domain `ilyushin-il-2.glb` by `mgg8` ("airmuseums", Sketchfab `b7dd5d5e966944718f8499789ec10747`, zip SHA-256 `33201278e2dc49bf`); all bundled materials, textures, UVs, and floating 3D decals stripped. Procedural 4K PBR skin, hero cockpit, and builder scripts are Protected ADR-0015 (`LICENSE-ASSETS.md`).
