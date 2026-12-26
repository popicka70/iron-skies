# Yakovlev Yak-1 — Validation Record

## Historical Identity & Sources
- **Variant:** Yakovlev Yak-1 (1941–42 Battle of Moscow / Stalingrad early razorback Soviet VVS fighter, Series 1–69, tactical white `"12"` in NKAP AMT-4 Green / AMT-6 Black splinter-wave camouflage over AMT-7 Light Blue undersides).
- **Published references:**
  - *Samolyot Yak-1 s motorom M-105PA — Tekhnicheskoye opisaniye* (NKAP / NII VVS 1941–1942 factory & state-trials data, early production Series 1–69 razorback configuration).
  - Stepantsov / Gordon & Khazanov / Stapfer Yak-1 M-105PA state trials summary (2,895 kg normal takeoff weight, 17.15 m² wing area, 10.00 m span, 8.48 m length, 408 L / 305 kg internal fuel in 2 inner wing tanks).
- **Powerplant:** Klimov M-105PA (35.08 L liquid-cooled 60° V-12, single-stage two-speed gear-driven supercharger, shift altitude 2,000 m, max 2,700 rpm, 960 mmHg / 37.8 inHg boost):
  - Takeoff: 1,100 PS; Sea-level continuous rated: 1,035 hp
  - 2,000 m (1st blower FTH): 1,085 hp
  - 4,000–4,860 m (2nd blower FTH / ram-air top-speed altitude): 1,050 hp
- **Propeller:** 3-blade VISh-61P constant-speed metal propeller (3.00 m diameter, reduction gear ratio `0.666`, CW rotation from cockpit).
- **Armament & Stores:**
  - 1× 20 mm ShVAK motor-cannon firing through the spinner hub (120 rds, 800 rpm, 815 m/s, `vvs-shvak` belt, `synchronized: false`, muzzle `[3.1650, 0.0000, -0.1000]`).
  - 2× 7.62 mm ShKAS synchronized upper-nose machine guns (750 rpg, 1,650 rpm, 825 m/s, `vvs-shkas` belt, `synchronized: true`, muzzles `[2.2150, ±0.2475, -0.4180]`).
  - External underwing stores (`loadouts.json`): `6x-rs82` (6× 82 mm RS-82 unguided rockets on `ro82-rail` racks, 3 per wing, front at the leading edge), `2x-fab50sv` (2× 50 kg FAB-50sv HE bombs on `vvs-der`), `2x-fab100` (2× 100 kg FAB-100 HE bombs on `vvs-der`).
- **Mass & geometry:** 10.00 m span (model `9.999 m`), 8.48 m nominal length (model `8.535 m` including hub cannon tip, +0.6%), 17.15 m² Clark-YH wing area, 2,330 kg empty / 305 kg fuel / 260 kg fixed pilot+ammo+oil / 2,895 kg loaded.
- **Estimated aero coefficients:** `aero.csv` (`tools/gen_yak1_aero.py`, Clark-YH polar, `cd0 = 0.0216`, `oswaldEfficiency = 0.80`, `cdRadiator = 0.0030`, `clMax = 1.44` at 16° alpha) and `propellerEfficiencySchedule` (0.72–0.84) are engineering estimates calibrated to the published NII VVS speed, climb, and stall anchors below.

## Performance Comparison (Model vs Published)

| Metric | Published Reference | Measured (Model) | Delta / Status |
|---|---|---|---|
| Max level speed @ SL | 472 km/h | **478.60 km/h TAS** | **+1.40%** (passes ±3%) |
| Max level speed @ 4,860 m | 569 km/h | **562.55 km/h TAS** | **-1.13%** (passes ±3%) |
| Initial climb rate @ SL | 14.5 m/s | **14.30 m/s** @ 263 km/h TAS | **-1.36%** (passes ±5%) |
| Clean stall speed (2,895 kg) | 142 km/h | **141.88 km/h** | **-0.08%** (passes ±5%) |
| Sustained 360° turn @ 1,000 m (2,895 kg) | ~19–22 s | **22.24 s** @ 277 km/h (`2.43 g`) | Logged |
| Hands-off cruise stability (2,000 m, 60 s) | `PropTorqueRollCalibrationTests` | `V80 = 422.4 km/h`, `max\|p\| = 0.0055°/s`, `max\|φ\| = 0.184°`, `max\|β\| = 0.0026°`, `ΔAlt = +1.67 m` | Passes |

## Rigging & Stability Calibration
Solved via Gauss-Newton trim equilibrium at 2,000 m cruise:
- `finOffsetDeg`: `1.3180`
- `wingWashInDiffDeg`: `0.1107`
- `fixedElevatorTabBias`: `-0.00268`
- `slipstreamTorqueRecovery`: `0.62`
- `engineSideCantDeg`: `0.6`, `engineDownThrustDeg`: `0.5`

## Determinism & Goldens
- **`MultiEngineTests` 10 s airborne trajectory hash:** `0x33AE01459D839CA2UL`
- **Takeoff golden (`--takeoff-test --aircraft yak1`):**
  - Lift-off: `554 m` (`47.5 m/s`)
  - 15 m screen: **`811.0 m`** (`27 s`, `54.5 m/s`), `max-bank = 0.26°`, `max-heading-error = 1.34°`
  - Completion tick: **`6649`**, physical state hash: **`93894A8AC45C355B`** (recorded in `tests/data/takeoff_goldens.json`)

## 3D Model, Hero Cockpit & Licensing
- **Exterior GLB (`tools/blender/refine_yak1.py` on the frozen `yak1_base.blend` of `build_yak1.py`; specs 0120 and 0121; Protected ADR-0015):**
  - `yak1_lod0.glb`: **59,653 tris** (10 MB), bounds `[-4.9993, -5.3675, -1.7600]` to `[4.9993, 3.1670, 1.5806]` (`9.999 × 8.535 × 3.341 m`), **0 missing contract nodes, 0 warnings, 0 failures** (`validate_aircraft.py`).
  - `yak1_lod1.glb` (811 KB), `yak1_lod2.glb` (368 KB), `imposter.png` (951×951 RGBA, 23 KB) via `build_lods.py`.
  - Early Yak-1 razorback rear spine behind a framed windscreen, a sliding hood framed at its ends and a solid rear roof with two D windows: `Canopy`/`CanopyHood`/`RearCanopyGlass`, Klimov M-105PA cowling + 4 exhaust outlets per side, chin oil cooler + ventral water radiator bath with flush exit `RadiatorFlap`, 3-blade 3.00 m VISh-61P `Propeller`, stationary ShVAK hub barrel & twin ShKAS upper-nose troughs, carved Soviet A-14 wheel wells + folding `GearMainL/R` with `GearInnerDoorL/R`, `GearBraceL/R`, `GearPinL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R` & `GearTail` matching `aircraft.json` contacts (`[0.7600, ±1.6410, 1.7600]`, `[-4.4320, 0.0, 0.7100]`) to 0.0 mm, and plane-bisected zero-pivot `AileronL/R`/`FlapL/R`/`ElevatorL/R`/`Rudder` (`audit_control_surfaces.py` 0 overlay, 0 non-manifold edges).
- **Paint scheme (`tools/blender/build_yak1_skin.py`, Protected ADR-0015):**
  - 100% original 4K procedural PBR atlas (BC7 `.bptc.ctex` Spec 0114 imported, `0 file(s) wrong`): 1941–42 Battle of Moscow / Stalingrad VVS NKAP AMT-4 Green / AMT-6 Black splinter-wave upper camouflage over AMT-7 Light Blue undersides, outlined Red Stars on fuselage, across fin and rudder, and underwings, white tactical `"12"` readable left-to-right on both flanks, linen-fabric rear fuselage & control-surface shading, plywood/metal nose panels, and M-105PA exhaust soot. Zero third-party materials, textures, or UVs retained.
- **Hero cockpit (`tools/blender/build_yak1_cockpit.py`, Protected ADR-0015):**
  - `yak1_cockpit.glb` (**39,468 tris**, 376 authored parts, 6.5 MB) + `art/aircraft/yak1/cockpit_geometry.toml`, `Fit.VvsFighter`, `CockpitLightingNation.Vvs` (`VvsNightProfile`), pilot eye datum `(0.0, 0.720, 0.520)` Godot / `(0.0, -0.520, 0.720)` Blender.
  - Enclosed 64 mm flat raked front armoured windscreen (`57.1°`, `Integral`, level shift `30.7 mm`, bare nose `-5.03°`, through glass `-5.86°` / `+0.83°` gain, headroom `64.0 mm`, reticle `0.0 mm` on glass, `W 0°/-2° = 1.000/1.000` — `measure_windscreen_geometry.py` `ok`), PBP-1 reflector sight on twin steel mounting legs, unobstructed 16-gauge Cyrillic VVS Klimov M-105PA metric panel (`50..800 km/h`, `0..3500 RPM`, `300..1600 mmHg`, `0..120 °C`), welded KhMA tubular steel side trusses, 8 mm steel seat/head armour plate + leather headrest, animated curved stick, rudder pedals, throttle/prop/mixture levers, trim wheels, pneumatic gear/flap levers.
  - Passes `check_cockpit_geometry.py --aircraft yak1 --strict-controls` (**0 authored-part defects** across all 8 checks), `cockpit_card_audit.py` (**58 cards, 0 problems, 0 notes**), `check_cockpit_parts.py` (`_PART_ID` stripped, `part names 376, unknown 0`, identical geometry hash), and `cockpit_smoke_test.sh yak1`.
- **Provenance & Licensing:** Exterior mesh adapted from CC BY 4.0 *"Yak-1"* (`yak1.glb`, SHA-256 `e1c38f397c4559201ec7598a78fb89937cc80cc0dd8b8ce6c38b36539ab1a90a`) by **manilov.ap** (Sketchfab `fa960d51684f4b70acb5e4cb414941df`, forensically audited clean 3ds Max VRML97 scene); all third-party materials, embedded textures, UVs, Poser pilot meshes, raw canopy shards, and `-56.6°` root yaw transform stripped. Combined attribution and Protected ADR-0015 terms recorded in `game/assets/aircraft/yak1/LICENSE` and `docs/assets-and-licensing.md`.
