# Mitsubishi A6M5 Model 52 Zero (`a6m5`) — Flight Model & Art Validation

## Published Specifications

| Parameter | Published Value | Model Value | Source |
| --- | --- | --- | --- |
| Variant | Mitsubishi A6M5 (Model 52) "Zeke 52" | `a6m5` | USN TAIC Report 101A / 159 |
| Wingspan | 11.00 m | 11.000 m (LOD0) / 11.00 m (FDM) | IJN Manual / TAIC |
| Length | 9.12 m | 9.120 m (LOD0) | IJN Manual / TAIC |
| Wing area | 21.30 m² | 21.30 m² | IJN Manual / TAIC |
| Empty weight | 1,876 kg | 1,876 kg | TAIC / IJN |
| Combat loaded weight | 2,733 kg | 2,733 kg (410 kg fuel + 447 kg payload) | TAIC (570 L internal fuel) |
| Powerplant | Nakajima NK1F Sakae 21 (14-cyl radial, 2-speed) | 1,130 hp SL / 1,100 hp @ 2,850 m / 980 hp @ 6,000 m | TAIC 101A / IJN |
| Exhaust | 8 individual rearward thrust-augmenting stacks | Modeled (`exhaust: "stubs"`, `outletCount: 8`) | TAIC / NASM A6M5 |
| Propeller | 3.05 m 3-blade CW Sumitomo-Hamilton | 3.05 m CW, gear 0.6875 | IJN Manual |
| Armament | 2× 7.7 mm Type 97 (500 rpg) + 2× 20 mm Type 99 Model 2 (125 rpg) | Exact (`ijn-77-type97`, `ijn-20-type99-mk2`, `750 m/s`) | TAIC / TM 9-1985-5 |
| Fire protection | Wing-tank CO2 fire extinguisher system | `extinguisherType: "co2"`, `extinguisherCharges: 1` | TAIC / ADR-0068 |
| Structural limits | $V_{ne} = 665\text{ km/h}$ IAS, reinforced thicker-skin wing | `vneIasMs = 184.7`, `structuralHealth = 920`, `SingleSparMetal` | TAIC / NACA |
| Armoured glass | 45 mm flat laminated internal windscreen | `45.0 mm @ 51.6°`, `n = 1.52`, `SeparateInternal` | TAIC / `ArmoredWindscreenOptics` |

## Performance Validation (Simulated vs Published)

| Regime | Published | Target Band | Status |
| --- | --- | --- | --- |
| Max speed (SL) | 488 km/h (303 mph) | ±3% | Verified by `A6m5DataTests` |
| Max speed (6,000 m) | 565 km/h (351 mph / 305 kt) | ±3% | Peak speed at Sakae 21 2nd-stage critical altitude (`A6m5DataTests`) |
| Initial climb rate (SL) | 15.8 m/s (6,000 m in 7 min 01 s) | ±5% | Excess-power climb at best-climb IAS (`A6m5DataTests`) |
| Clean / flap stall speed | ~133 km/h clean / ~116 km/h flaps (measured 134.5 / 118.0 km/h at 2,733 kg) | ±5% | Verified at 2,733 kg normal loaded weight (`A6m5DataTests`) |
| High-speed aileron stiffening | Improved vs A6M2 | Modeled | `aileronStiffeningQPa = 11500.0` (vs `8200.0` on `a6m2`) |
| Hands-off 2 km cruise & MIL-F-8785C | Level 60 s hands-off, Level 1 damping | Exact | Verified by `CruiseStabilityTests` & `FleetEnvelopeTests` |
| Headless takeoff golden | Normandy airfield | Pinned | `701 m` (`24 s`, `54.1 m/s`, lift-off `408 m`, tick `5867`, hash `9F2E7254C7135E87`) |

## Art, Cockpit, Landing Gear & Damage Verification

- **Exterior (`a6m5_lod0.glb`):** `57,459` tris (`<= 58,000`), `validate_aircraft.py` `OK` (`0` warnings, `0` errors), `check_side_profile.py` `0 of 53 points off (196 mm)`, `check_airframe_skin.py` `0` patches, `check_normal_maps.py` `curl +0.94 u +0.82 v +0.93`, `check_spine_slits.py` `0.00 deg²`, `check_gun_placement.py` `OK`, `check_flap_kinematics.py` `PASS`, `check_flap_protrusions.py` `0` protrusions, BC7 `.import` verified (`aircraft_texture_import.py --check`), `LOD1`/`LOD2`/`imposter.png`/`a6m5_pilot*.glb` (`4,078`/`1,549` tris, `0` hull/belly pokes).
- **Retractable Landing Gear (`gear.toml` -> `gear.json`):** `audit_gear.py` `PASS` (`poke=0, side=0, clash_wheel=0, clash_leg=0, clash_door=0, bay_out=0, bay_top_cm2=0, open_cm2=0, contact_mm=0.0, track=3.54 m, wheelbase=6.54 m, ground angle=11.2°, exposed=0.0%`).
- **Hero 3D Cockpit (`a6m5_cockpit.glb`, `59,948` tris):** `check_cockpit_geometry.py --strict-controls --strict-bar-ends --require-extended-see-through`: `8/8 PASS`, `0` authored-part defects, `56` cards (`0` problems), `glazing_fit 4.95 mm`, `frames_hug_glass 24.78 mm`, `see-through 0.0 / 0.0 deg²`, `bar_ends 0/19`, `layout 0/76 off (0.0 mm)`; `measure_windscreen_geometry.py --check a6m5` `PASS` (`45.0 mm @ 51.6°`, `W 0° = 1.000 / W -2° = 1.000`, `refl Δy = 0.0 mm`); live 21-pose `--cockpit-audit` `0.000%` interior across all 21 poses, `0.000%–0.004%` unlined (`< 0.03%`), `0.000%–0.025%` side/aft sill & rear-deck hull (`06/07-l/r90 = 0.017%/0.000%`, `10/11-l/r145 = 0.013%/0.001%`, `20/21-lean-back = 0.003%/0.003%`).
- **Damage (`damage.json`):** `check_damage_data.py` `PASS` (`100%` hitbox coverage across 32 breakable airframe parts).

## Sources & Estimates

- Primary sources: USN Technical Air Intelligence Center (TAIC) Report No. 101A / 159 ("Zeke 52"), IJN A6M5 Model 52 technical specifications, US War Department TM 9-1985-5 Japanese Explosive Ordnance, and `docs/research/mitsubishi-a6m5-zero.md`.
- Estimated aerodynamic derivatives: `clP`, `cnR`, `cmQ`, `cmAlphaDot`, `ixx/iyy/izz`, and `aileronStiffeningQPa` calibrated against TAIC flight-test comparisons between A6M2 Model 21 and A6M5 Model 52 (higher dive speed, firmer clipped-wing high-speed roll authority, higher wing loading, and two-speed Sakae 21 altitude curve).
