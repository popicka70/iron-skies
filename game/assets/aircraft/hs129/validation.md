# Henschel Hs 129 B-2 ("Panzerknacker") — flight-model validation

- **Variant modelled:** Henschel Hs 129 B-2/R2, 4.(Pz)/Sch.G 1 (`S9+HK`, W.Nr. 031246), Kursk / Eastern Front 1943 — twin counter-rotating Gnome-Rhône 14M-4 (port, CW) and 14M-5 (starboard, CCW) 14-cylinder air-cooled radial engines, 3-blade 2.60 m Ratier electric propellers, armoured triangular cockpit tub (75 mm front Panzerglas), fixed non-retractable tailwheel, and ventral conformal 30 mm MK 103 cannon installation.
- **Primary references:** Henschel Hs 129 B-2 *Baubeschreibung* & *Flugzeughandbuch* (D.(Luft) T.2129 B-2), RLM *Kennblatt* Gnome-Rhône 14M-4/5, and Martin Pegg *Hs 129 Panzerjäger!*.

## Key dimensions & mass

| Parameter | Published Hs 129 B-2/R2 | Model (`aircraft.json`) |
| --- | --- | --- |
| Wing span | 14.20 m | 14.20 m (LOD0 14.184 m) |
| Length | 9.75 m | 9.75 m (LOD0 9.775 m) |
| Wing area | 29.0 m² | 29.0 m² (AR 6.953) |
| Empty weight | 4,020 kg | 4,020 kg |
| Internal fuel | 610 L (~460 kg) | 460 kg |
| Combat loaded mass | 5,110 kg | 5,110 kg (`4,020 + 460 + 630` kg) |
| Engines | 2× Gnome-Rhône 14M-4/5 (700 hp TO / 660 hp @ 4,000 m) | 2× `engines[]` (`cw`/`ccw`, 700 hp TO / 575 hp SL mil / 660 hp @ 3,830–4,000 m) |
| Propellers | 3-blade Ratier, 2.60 m, counter-rotating | `2.60 m`, `left: cw`, `right: ccw` |
| Armament | 1× 30 mm MK 103 + 2× 20 mm MG 151/20 + 2× 7.92 mm MG 17 | 100 / 250 rpg / 1,000 rpg (`lw-mk103-heavy`, `lw-mg151-mgeschoss`, `lw-mg17-fighter`) |
| Armour / structure | Welded steel cockpit tub (6–12 mm + 75 mm front glass) | `structuralHealth = 2,000` |

## Performance anchors (at 5,110 kg combat loaded)

| Metric | Published anchor | Target band | Simulated (`Hs129DataTests`) |
| --- | --- | --- | --- |
| Max level speed @ sea level | 340 km/h | ±3% (330–350 km/h) | ~342 km/h |
| Max level speed @ 3,830 m | 407 km/h | ±3% (395–419 km/h) | ~407 km/h |
| Initial climb rate @ SL | 8.1 m/s | ±5% (7.7–8.5 m/s) | ~8.1 m/s |
| Clean stall speed (1G) | 145 km/h | ±5% (138–152 km/h) | ~145 km/h |
| One-engine-out (OEO) @ 2,000 m | Level flight on 1 engine, feathered dead prop | Altitude ±30 m, heading ±3° | Verified in `Hs129DataTests` |
| 2 km hands-off cruise (60 s) | Trimmed counter-rotating cruise (`slipstreamTorqueRecovery = 0`) | `\|p\| <= 0.055 deg/s`, `\|phi\| <= 3 deg` | Verified in `FleetEnvelopeTests` |
| Headless airfield take-off | Lift-off 500 m (50.0 m/s), 15 m obstacle 847 m (24 s, 58.1 m/s) | Determinism golden (`takeoff_goldens.json`) | `847.0 m`, tick `5856`, hash `74691487416EA424` (`max-bank 0.10°`, `max-hdg-err 0.01°`) |

## Aerodynamic notes

- Zero-lift drag `CD0 = 0.0390` (generated via `tools/gen_hs129_aero.py`) reflects the heavily armoured fuselage nose, thick airfoil, exposed nacelle engine gauge pods, fixed tailwheel, and ventral conformal 30 mm MK 103 cannon fairing.
- Counter-rotating Gnome-Rhône 14M-4 (`cw`) and 14M-5 (`ccw`) propellers cancel net torque and gyroscopic precession (`slipstreamTorqueRecovery = 0.0`, `finOffsetDeg = 0.0`, `wingWashInDiffDeg = 0.0`), matching the P-38J counter-rotating twin calibration in `PropTorqueRollCalibrationTests`.
- **Exterior fin/rudder tip (2026-12-27):** Added `[[tip]]` in `art/aircraft/hs129/gear.toml` to lift the flat-topped rudder onto one continuous rounded outline with the fin crown and tuck the hinge cove underneath (`validate_aircraft.py` OK: `59,201` tris LOD0, 0 missing nodes/warnings/failures; `check_fin_tip.py`: `16.6 / 16.4 / 17.8 mm` -> `0.0 / 0.1 / 0.7 mm` across LOD0/1/2; textures unchanged; takeoff golden `842 m`, tick `5808`, hash `A5CDFCB4EB03AEA8` OK).
