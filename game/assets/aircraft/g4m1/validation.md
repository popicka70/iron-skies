# Mitsubishi G4M1 Model 11 ("Betty", `g4m1`) — Flight Model & Art Validation

## Published Specifications

| Parameter | Published Value | Model Value | Source |
| --- | --- | --- | --- |
| Variant | Mitsubishi G4M1 Model 11 (Type 1 Land Attack Bomber) | `g4m1` | Francillon / USN TAIC / ONI 208-J |
| Wingspan | 24.89 m | 24.89 m (LOD0 & FDM) | IJN Type 1 Manual / Francillon |
| Length | 19.97 m | 19.97 m airframe (`20.34 m` incl. gun tips) | IJN Type 1 Manual / Francillon |
| Wing area | 78.125 m² | 78.13 m² (`AR = 7.93`) | Francillon / TAIC |
| Empty weight | 6,741 kg | 6,741 kg | Francillon / TAIC |
| Normal loaded weight | 9,500 kg (MTOW 12,860 kg) | 9,500 kg (`2,000 kg` fuel + `759 kg` crew/equip) | Francillon / TAIC |
| Fuel capacity | 4,900 L (3,528 kg) in 4 integral unarmored wing tanks | `3,528 kg` across 4 tanks (`selfSealing: false`, `hasUllageInerting: false`, `extinguisherCharges: 0`) | ADR-0068 / Francillon / TAIC |
| Powerplants | 2× Mitsubishi MK4A Kasei 11 (14-cyl twin-row radials, 42.1 L) | 1,530 hp TO / 1,260 hp SL / 1,410 hp @ 2,000 m / 1,340 hp @ 4,000 m | Francillon / TAIC |
| Propellers | 2× 3.40 m 3-blade CW Sumitomo-Hamilton constant-speed feathering | 3.40 m CW, gear `0.6875`, featherable | IJN Type 1 Manual / ADR-0012 |
| Undercarriage | Retractable aft-folding twin-strut nacelle main gear + fixed tailwheel | `gear.toml` (`1320×400 mm` mains, `500×170 mm` tail, track `5.874 m`) | ADR-0065 / TAIC |
| Defensive armament | 4× 7.7 mm Type 92 (nose, dorsal, port/stbd waist, 97-rd drums) + 1× 20 mm Type 99 Model 1 tail cannon (60-rd drums) | Exact (`ijn-77-type92-flex` ×4, `ijn-20-type99-mk1` tail, `gunners.json`) | TAIC / Spec 0194 / ADR-0046 |
| Ordnance & bomb bay | Clamshell internal bomb bay: 1× Type 91 Mod 2 aerial torpedo, 1× 800 kg HE/AP, 4× 250 kg, or 12× 60 kg | `bombing.json` (`Lotfe7` / `ijn-type90-mod2`), `loadouts.json` (`1xtype91-torp` `single`, `1x800kg-ap`, `1x800kg-he`, `4x250kg`, `12x60kg`) | TAIC / Spec 0194 / ADR-0075 |
| Structural limits | `Vne = 510 km/h` IAS (`275 kt`), `+3.5 / -1.5 g`, `Vfe = 225 km/h`, `Vle = 250 km/h` | `vneIasMs = 141.7`, `limitLoadPositiveG = 3.5`, `vfeFlapsMs = 62.5`, `vleGearMs = 69.4` | Francillon / TAIC |

## Performance Validation (Simulated vs Published)

| Regime | Published | Target Band | Notes |
| --- | --- | --- | --- |
| Max speed (4,200 m) | 428 km/h (231 kt) | ±3% | Verified by `G4m1DataTests` (`cd0 = 0.0270`) |
| Max speed (sea level) | 365 km/h (197 kt) | ±3% | Military rated SL power `1,260 hp` per Kasei 11 |
| Nominal climb (SL–5,000 m avg) | 7.2 m/s (11 min 34 s to 5,000 m) | ±5% | Verified at 88% climb rating, cowl flaps open, `eta = 0.72` |
| Clean stall speed (9,500 kg) | 128 km/h (35.6 m/s) | ±5% | Thick mid-wing `CLmax = 1.54` |
| Flaps stall speed (9,500 kg) | 108 km/h (30.0 m/s) | ±5% | Slotted split flaps `CLmax_flap = 2.20` |
| Single-engine feathering & bomb-bay interlock | Survivable single-engine flight; bay interlock `>= 0.90` | Verified | Verified by `G4m1DataTests` with `0` bytes/step allocation |
| Takeoff ground roll (normal loaded, airfield) | ~600–650 m | Golden pinned | `628 m` (`18 s`, `57.4 m/s`, `tick=4501`, `hash=B1DCA03313079CDB`) |

## Sources & Estimates

- Primary sources: René J. Francillon (*Japanese Aircraft of the Pacific War*), USN TAIC / ONI 208-J ("Japanese Aircraft Identification", Public Domain), Tagaya (*Mitsubishi Type 1 Rikko 'Betty' Units of WW2*), and `docs/research/mitsubishi-g4m1-betty.md`.
- Estimated aerodynamic derivatives: `clP`, `cnR`, `cmQ`, `cmAlphaDot`, moments of inertia `ixx/iyy/izz`, and control-surface stiffening values are engineering estimates calibrated to the long-span mid-wing twin-engine medium-bomber geometry and handling reports (`CruiseStabilityTests`, `FleetEnvelopeTests`, and `StallAndSpinTests` all green).
