# Yakovlev Yak-9D — Validation Record

## Historical Identity & Sources
- **Variant:** Yakovlev Yak-9D (1944 Factory No. 153 long-range Soviet VVS fighter, 4 wing fuel tanks, tactical `"24"` in 1944 NKAP AMT-11 / AMT-12 over AMT-7 camouflage).
- **Published references:**
  - *Samolyot Yak-9 s motorom M-105PF — Tekhnicheskoye opisaniye* (NKAP / NII VVS 1943–1944 factory & state-trials data, Yak-9D serial configuration).
  - Stepantsov / Gordon / Stapfer Yak-9D state trials summary (3,117 kg normal takeoff weight, 17.15 m² wing area, 9.74 m span, 8.55 m length, 650 L / 480 kg internal fuel in 4 wing tanks).
- **Powerplant:** Klimov M-105PF (35.08 L liquid-cooled 60° V-12, single-stage two-speed gear-driven supercharger, shift altitude 2,000 m, max 2,700 rpm, 1,050 mmHg / 41.3 inHg boost):
  - Sea level: 1,210 PS (1,193 hp)
  - 700 m (1st blower FTH): 1,260 PS (1,243 hp)
  - 2,700 m (2nd blower): 1,180 PS (1,164 hp)
  - 3,650 m (ram-air top-speed altitude): 1,158 hp
- **Propeller:** 3-blade VISh-105SV constant-speed metal propeller (3.00 m diameter, reduction gear ratio `0.666`, CW rotation from cockpit).
- **Armament:**
  - 1× 20 mm ShVAK motor-cannon firing through the spinner hub (120 rds, 800 rpm, 815 m/s, `vvs-shvak` belt: `20mm-shvak-oz-hei` / `20mm-shvak-ozt-heit` / `20mm-shvak-bz-api`, `synchronized: false`, muzzle `[3.2250, 0.0000, -0.1200]`, measured `0.000 m` from static `ExteriorHardware` barrel ring).
  - 1× 12.7 mm Berezin UBS synchronized port upper cowling heavy machine gun (200 rds, 850 rpm, 850 m/s, `vvs-ub-127` belt: `127-ub-b32-api` / `127-ub-mdz-hei` / `127-ub-bzt-apit`, `synchronized: true`, muzzle `[1.9811, -0.1592, -0.4444]`).
  - No external bomb racks fitted on the pure long-range Yak-9D fighter (allowlisted without `loadouts.json` in `LoadoutLoaderTests`).
- **Mass & geometry:** 9.74 m span, 8.55 m nominal length (model `8.577 m` including hub cannon tip, +0.3%), 17.15 m² Clark-YH wing area, 2,350 kg empty / 480 kg fuel / 287 kg fixed pilot+ammo+oil / 3,117 kg loaded.
- **Estimated aero coefficients:** `aero.csv` (`tools/gen_yak9_aero.py`, Clark-YH polar, `cd0 = 0.0180`, `oswaldEfficiency = 0.80`, `cdRadiator = 0.0028`, `clMax = 1.44` at 16° alpha) and `propellerEfficiencySchedule` (0.76 climb to 0.85 high-speed) are engineering estimates calibrated to the published NII VVS speed, climb, and stall anchors below.

## Performance Comparison (Model vs Published)

| Metric | Published Reference | Measured (Model) | Delta / Status |
|---|---|---|---|
| Max level speed @ SL | 533 km/h | **533.0 km/h TAS** | **0.0%** (passes ±3%) |
| Max level speed @ 700 m | — | **552.8 km/h TAS** | Logged (1st blower FTH) |
| Max level speed @ 2,700 m | — | **575.3 km/h TAS** | Logged (2nd blower FTH) |
| Max level speed @ 3,650 m | 591 km/h | **592.5 km/h TAS** | **+0.25%** (passes ±3%) |
| Max level speed @ 5,000 m | ~575 km/h | **576.7 km/h TAS** | **+0.3%** |
| Initial climb rate @ SL | 16.0–16.5 m/s | **16.33 m/s** @ 292 km/h TAS | **+0.2%** vs 16.3 (passes ±5%) |
| Best climb rate @ 700 m / 3,650 m / 5,000 m | ~5.1 min to 5,000 m | **17.28 / 15.40 / 11.32 m/s** | Consistent with 5.1 min to 5 km |
| Clean stall speed (3,117 kg) | ~150 km/h | **150.3 km/h** | **+0.2%** (passes ±5%) |
| Sustained 360° turn @ 1,000 m (full 3,117 kg / 50% fuel 2,877 kg) | ~19–20 s (combat weight) | **23.39 s** (full 480 kg fuel) / **21.22 s** (50% fuel, `n = 2.46 g`) | Logged (full 4-tank Yak-9D carries +200 kg more fuel than standard Yak-9) |
| Hands-off cruise stability (2,000 m, 60 s) | `PropTorqueRollCalibrationTests` | Passes (`|p|`, `|φ|`, `|β|` well inside gates) | Passes |

## Rigging & Stability Calibration
Solved via Gauss-Newton trim equilibrium at 2,000 m cruise:
- `finOffsetDeg`: `1.2035`
- `wingWashInDiffDeg`: `0.1055`
- `fixedElevatorTabBias`: `-0.00876`
- `slipstreamTorqueRecovery`: `0.62`
- `engineSideCantDeg`: `0.6`, `engineDownThrustDeg`: `0.5`

## Determinism & Goldens
- **`MultiEngineTests` 10 s airborne trajectory hash:** `0xC97E47E8553E00B6UL`
- **Takeoff golden (`--takeoff-test --aircraft yak9`):**
  - 15 m screen: **`856.0 m`** (`27 s`, `57.7 m/s`), `max-bank = 0.35°`, `max-heading-error = 1.21°`
  - Completion tick: **`6674`**, physical state hash: **`128E9FDA9E3AB5C5`** (recorded in `tests/data/takeoff_goldens.json`)
  - Before the gear correction of spec 0119 (Y9-6): `846.0 m`, tick `6879`, hash `3C1E1190EC2E6109`. Only the three gear contacts changed: main wheels `[0.7077, ±1.495, 1.860]` -> `[0.8687, ±1.495, 1.560]`, tailwheel `[-4.0595, 0, 0.660]` -> `[-4.4145, 0, 0.615]`.
- **Gear evidence (Y9-6):** bottom of the main wheel below the model origin: drawing `1.56 m`; photographs, scaled by the 3.0 m propeller or a camera fit, `1.49-1.54 m`, `1.46-1.65 m` and (weakest) `1.28-1.59 m`; old model `1.86 m`. Tailwheel centre: drawing `y = -4.42 m`, photographs `-4.25` to `-4.45 m`, old model `-4.06 m`. The drawing gives a 0.65 m main tyre, so the wheel size was kept.

## 3D Model, Hero Cockpit & Licensing
- **Exterior GLB (frozen base `art/aircraft/yak9/yak9_base.blend` from `tools/blender/build_yak9.py`, corrected by `tools/blender/refine_yak9.py` for specs 0119 and 0124; Protected ADR-0015):**
  - `yak9_lod0.glb`: **48,142 tris** (8.7 MB), bounds `[-4.869, -5.339, -1.560]` to `[4.869, 3.227, 1.584]` (`9.738 × 8.566 × 3.144 m`), **0 missing contract nodes, 0 warnings, 0 failures** (`validate_aircraft.py`).
  - `yak9_lod1.glb` (821 KB), `yak9_lod2.glb` (370 KB) via `build_lods.py`; `imposter.png` (951×951 RGBA, 22 KB) is still the silhouette of the first build.
  - Exact plane-bisected control surfaces (`hinged_surface.py:rebuild_trailing_surface`, `Pivot = Vec3F.Zero`), ventral `RadiatorFlap`, sliding `CanopyHood`, carved wheel wells + articulated `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R` & `GearTail`, inner doors, folding braces and closed tail doors for the stowed gear (`GearInnerDoorL/R`, `GearBraceL/R`, `GearStowedTail`), four grouped M-105PF exhaust outlets per side (narrow, wide, wide, narrow) in one slot, upright aerial mast at `y = -1.425 m` with two wires to the fin, one-piece rear glazing, flush wingtip lamps, VISh-105SV 3-blade prop + pointed spinner, stationary ShVAK hub barrel & port UBS trough.
- **Paint scheme (`tools/blender/build_yak9_skin.py`, Protected ADR-0015):**
  - 100% original 4K procedural PBR atlas (BC7 `.bptc.ctex` imported): 1944 VVS NKAP AMT-11 Blue-Grey / AMT-12 Dark Grey upper camouflage over AMT-7 Light Blue undersides, 6× Red Stars (white/red outlines on fuselage, fin, and underwings only), camouflage down to the bottom edge of the fuselage sides and over the rudder (yak9d-1, -4, -6, -8), tactical white `"24"` with crimson outline reading left-to-right on both sides, white spinner tip, plywood/metal panel seams, linen-fabric control surfaces & aft fuselage, Klimov exhaust soot. Zero third-party textures or UVs retained.
- **Hero cockpit (`tools/blender/build_yak9_cockpit.py`, Protected ADR-0015):**
  - `yak9_cockpit.glb` (**38,114 tris**, 370 authored parts, 6.4 MB) + `art/aircraft/yak9/cockpit_geometry.toml`, `Fit.VvsFighter`, `CockpitLightingNation.Vvs` (`VvsNightProfile`), pilot eye datum `(0.0, 0.720, 0.400)` Godot / `(0.0, -0.400, 0.720)` Blender.
  - 64 mm flat raked front armoured windscreen (`44.8°`, `Integral`, level shift `21.3 mm`, bare nose `-5.71°`, through glass `-6.32°` / `+0.61°` gain, headroom `70.0 mm`, reticle `0.0 mm` on glass — `measure_windscreen_geometry.py` `ok`), hollow-framed 64 mm rear bulletproof glass leaning forward from the radio deck to the hood bow (shape shared with the exterior in `yak9_canopy_shape.py`) + 8 mm steel backplate, PBP-1A reflector sight, VVS metric Klimov M-105PF 6-pack & engine gauges, welded KhMA tubular steel truss, animated curved stick, rudder pedals, throttle/prop/mixture levers, trim wheels, pneumatic gear/flap levers.
  - Passes `check_cockpit_geometry.py --aircraft yak9 --strict-controls` (**0 authored-part defects** across all 8 checks), `cockpit_card_audit.py` (**59 cards, 0 problems, 0 notes**), and `check_cockpit_parts.py` (`_PART_ID` stripped, `part names 370, unknown 0`).
- **Provenance & Licensing:** Exterior mesh adapted from CC BY 4.0 *"Yakovlev Yak-9"* (`art/reference-models/yak9-starpovich/yak-9.glb`) by **Starpovich** (Sketchfab `08ea8d09a2b943bead5814e1aa712684`, forensically audited clean — zero War Thunder / IL-2 / GPL / ripper signatures); all third-party materials/textures/UVs/empties stripped. Combined attribution and Protected ADR-0015 terms recorded in `game/assets/aircraft/yak9/LICENSE` and `docs/assets-and-licensing.md`.
