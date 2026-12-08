# Hawker Typhoon Mk Ib — data validation

**Status: engineering estimate, not a validated flight-test model.**
Geometry, weights, the Sabre IIA/IIB rating points and the performance anchors are
public. The aerodynamic coefficient table is shaped and calibrated, not measured;
the propeller is the simple power/velocity model (constant efficiency, static-thrust
cap). Replace the table with measured data when available — the file format is the
contract.

## Configuration

| Item | Value | Source |
| --- | --- | --- |
| Variant | Typhoon Mk Ib, late production (bubble canopy, four-blade prop, enlarged Tempest tailplane) | — |
| Wing area | 25.92 m² | Hawker/Wikipedia specifications (279 ft²) |
| Span | 12.674 m | 41 ft 7 in |
| Length | 9.732 m | 31 ft 11½ in |
| Height | 4.66 m published; 3.39 m modelled over the wheels with the propeller disc | 15 ft 4 in; the model's bounding box is measured by `validate_aircraft.py` |
| Mean chord | 2.045 m | derived: S / b |
| Airfoil | NACA 2219 root, NACA 2213 tip | Wikipedia (Thomas & Shores); 19.5 % / 12 % |
| Wing | 1° anhedral inboard, 5.5° dihedral outboard (inverted-gull centre section) | Wikipedia (Thomas & Shores) |
| Empty weight | 4,010 kg | 8,840 lb |
| Loaded weight / model mass | 5,171 kg | 11,400 lb |
| Fuel and consumables | 1,161 kg | derived: loaded − empty (fuel, oil, ammo, pilot, equipment) |
| Maximum take-off | 6,010 kg | 13,250 lb with two 1,000 lb bombs; not the clean model mass |
| Engine | 1 × Napier Sabre IIA/IIB H-24 sleeve-valve | Wikipedia / Hawker |
| Nominal rating | 2,180–2,200 hp | Wikipedia; BAE Systems Heritage |
| Combat rating used by the model | 2,425 hp at +11 lb boost, 5 min limit | valka.cz Typhoon Ib data; Pilot's Notes / A&AEE |
| Propeller | 4-blade de Havilland, 4.27 m (14 ft), efficiency 0.83 (estimate) | Wikipedia / Hawker; late 1943–44 fit |
| Main gear track | 4.14 m (13 ft 6¾ in) | Wikipedia |
| Max speed | 637–641 km/h at sea level; 666 km/h at 3,504 m; 679 km/h at 3,810 m (422 mph); 663 km/h at 5,791 m (412 mph, Sabre IIB & 4-blade); 660 km/h at 6,100 m (410 mph) | airpages.ru Typhoon table; Aeropedia; Wikipedia/BAE; `wwiiaircraftperformance.org` Typhoon pages as quoted by Baugher. The spread between sources is recorded, not hidden. |
| Initial climb | 14.2 m/s (2,790 ft/min); 13.9 m/s at 4,360 m in FS gear | Aeropedia; Wikipedia/migflug |
| Climb at 3,000 m / 6,000 m | 13.0 / 9.5 m/s (chart estimates from the 2,790 ft/min initial and 7.6 min to 20,000 ft) | estimates, marked as such |
| Service ceiling | 9,700–10,730 m | 31,800 ft (Wikipedia) / 35,200 ft (Aeropedia); the model uses the power curve to 12,000 m |
| Clean stall | 88 mph (142 km/h) | Wikipedia |
| Armament | 4 × 20 mm Hispano Mk II, 140 rpg | Wikipedia / valka.cz |
| Take-off run | 450 m (secondary/game cross-check); the sim's 658 m is conservative | War Thunder wiki (RB), used only as a cross-check; no clean primary run-to-50-ft figure was found. The Fw 190/P-47 sim ground model is conservative in the same way. |

## Power curve in `aircraft.json`

The engine model has one power curve and no separate take-off/climb/combat rating.
The curve is the Sabre **combat** rating (2,425 hp at +11 lb, 5 min limit) at sea
level, tapering to 2,000 hp at 6,000 m and 300 hp at 12,000 m. The nominal 2,180 hp
rating is lower; using it would put the sea-level speed about 5 % low. The Sabre's
+11 lb is about 52 inHg, so the over-boost timer (55 inHg) does not engage. The
curve is a compromise recorded here, not a second physics mode.

```
altitude m -> hp
0 -> 2500, 1500 -> 2480, 3000 -> 2330, 4200 -> 2200,
5500 -> 2000, 6000 -> 2000, 7000 -> 1750, 8000 -> 1350,
9000 -> 950, 10000 -> 600, 12000 -> 300
```

The sea-level point is slightly above the 2,425 hp combat rating to recover the
ram-air/propeller-installation losses in the simple model; this is an estimate.

## Coefficient table (`aero.csv`)

- `CL(α)`: finite-wing lift slope from AR 6.20, CLmax **1.90** at 15°, then a
  progressive stall break. The 1 g clean stall at 5,171 kg is 147.8 km/h.
- `CD(α)`: physical polar `CD = 0.0130 + CL²/(π·0.62·6.20)` plus a lift-dependent
  separation/cooling term. The **0.0130** clean CD0 and the broad 0–8° drag shelf
  (0.030–0.039) together represent the Typhoon's thick wing and big chin radiator:
  the clean airframe has a high top speed for its power, but the cooling/high-lift
  drag is large, which is why the type climbed worse than the Fw 190 despite more
  power. Both numbers are estimates and are the main tuning parameters; they are a
  single-polar compromise, not a measured drag breakdown.
- `Cm(α)`: linear static margin, Cmα = −0.55 rad⁻¹.
- Inertia (5,000 / 11,000 / 14,500 kg m²) is estimated from radius-of-gyration.

## Measured model vs published

Measured by `tests/IronSkies.FlightModel.Tests/TyphoonDataTests.cs` (equilibrium speed,
climb from excess power, 1 g stall, lift-limited turn) at 5,171 kg.

| Metric | Measured | Published | Tolerance | Result |
| --- | --- | --- | --- | --- |
| Level speed, sea level | **637.4 km/h** | 637 km/h | ±3 % | pass (+0.1 %) |
| Level speed, 3,810 m | **677.9 km/h** | 679 km/h (422 mph) | ±3 % | pass (−0.2 %) |
| Level speed, 5,791 m | **677.7 km/h** | 663 km/h (412 mph) | ±3 % | pass (+2.2 %) |
| Initial climb, sea level (92 m/s) | **14.60 m/s** | 14.2 m/s | ±5 % | pass (+2.8 %) |
| Climb at 3,000 m (100 m/s) | **13.10 m/s** | 13.0 m/s (chart estimate) | ±5 % | pass (+0.8 %) |
| Climb at 6,000 m (110 m/s) | **9.50 m/s** | 9.5 m/s (chart estimate) | ±5 % | pass (0.0 %) |
| Clean stall, 5,171 kg | **147.8 km/h** | 142 km/h (88 mph) | ±5 % | pass (+4.1 %) |
| Lift-limited turn, sea level, 280 km/h | **14.4 s** | not comparable (published figures are sustained turns) | noted | noted |

The lift-limited turn is the instantaneous CLmax turn from the simple model; a
sustained turn at full power is wider and is not claimed. The CLmax of 1.90 is at
the top of the plausible range for a 19.5 %-thick NACA 22 section and is calibrated
to the published clean stall at the loaded weight — it is an estimate, flagged here.

## Take-off

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft typhoon-1b`

**647 m** (20 s, 58.6 m/s) to 15 m AGL with the spec 0012 scripted pilot, torque and
gyro enabled (lift-off 217 m at 36.0 m/s). Maximum bank is **7.15°** and maximum
heading error **7.58°**, with no ground loop. Physical-state hash
`785DDC72173EC74A`. The Fw 190 and P-47 sim take-off runs are similarly conservative
against their published figures because the sim's ground model does not model the
full take-off flap schedule.

## Cockpit

The tier-A cockpit is built into the model: RAF blind-flying panel on the left and
engine gauges on the right, a **Type G reflector sight** with its oval glass and sun
shade, Sutton-type harness, seat and head armour, control column, throttle/prop/
mixture levers on the left wall and rudder pedals. The contract nodes `Canopy` and
`CockpitInterior` exist; `AircraftVisual` hides the interior in exterior views.

`game/scripts/CockpitPanel.cs` has no per-aircraft unit selection, so the shared 2D
overlay remains in MPH/FT for every aircraft, including this one. The 3D gauge
needles are generic. This is a shared-system gap, recorded rather than hidden.

## Sources

- Hawker Typhoon Mk Ib specifications: <https://en.wikipedia.org/wiki/Hawker_Typhoon>
  (dimensions, weights, wing section, armament); BAE Systems Heritage
  <https://heritage.baesystems.com/page/hawker-typhoon>.
- Performance anchors: `wwiiaircraftperformance.org` Typhoon pages (A&AEE/AFDU
  trials, as quoted by Baugher); Aeropedia
  <https://aeropedia.com.au/content/hawker-typhoon>; the airpages.ru Typhoon table
  <https://airpages.ru/eng/uk/typhoon_1.shtml>; migflug Typhoon summary.
- Engine ratings and propeller: Wikipedia / valka.cz Typhoon Ib data
  <https://valka.cz/Hawker-Typhoon-Mk-IB-1943-1945-t277778>; Pilot's Notes AP 1804B
  (1944).
- Drawing: US War Department FM 30-30 (April 1943), page 85, public domain; see
  `docs/art/aircraft-references.md`.

## Known gaps

- The single power curve cannot reproduce the take-off, climb and combat ratings
  separately; the model uses the combat curve and records the compromise.
- CLmax, CD0, the cooling-drag shelf, propeller efficiency and inertia are
  estimates, not measured.
- The 2D cockpit panel is shared and remains imperial (MPH/FT); there is no
  per-aircraft unit selection yet.
- Rockets (RP-3) and bombs are not modelled; they wait for S5. The model has the
  four cannon only.
- The published take-off distance is a secondary/game figure, not a primary A&AEE
  run-to-50-ft measurement.
- The model's spinner sits 1.77 m above the ground; the 4.27 m propeller disc
  would reach 0.36 m below it if a blade were vertical. The static blade pose is
  45 degrees and clears, and the gallery stance is 0.75 m lower than the published
  4.66 m height (which is to the prop tip). This is the same kind of stance
  compromise as the Fw 190/P-47, recorded rather than hidden.

## spec 0012 effects (data pass 2026-12-03)

The new flight-model effects are switched on. Analytical equilibrium/climb/stall are
unchanged (they use only the aero table + engine power, not the dynamic effects); the
dynamic checks (take-off, recoil) are re-validated.

| Effect | Value | Source / estimate |
| --- | --- | --- |
| Propeller diameter | 4.27 m | de Havilland 4-blade |
| Propeller inertia | 53 kg\u00b2 | estimate (large 4-blade + spinner) |
| Rotation (torque) | ccw | Sabre opposite-hand rotation, `ccw` from the pilot's view, inferred from AP 1804A's strong starboard swing at 30° flap |
| cnAileronPerRad | \u22120.0135 | adverse yaw, estimate |
| clRudderPerRad | 0.012 | roll from rudder, estimate |
| GroundEffectStrength | 1.0 | McCormick \u03c6 (full textbook factor) |
| PropwashLiftFactor | 0.34 | slipstream q\u0304 over the wing, estimate |
| PropwashTailFactor | 0 | off \u2014 the fixed-elevator take-off test over-rotates for any factor > ~0.03 |
| Hispano Mk II | 0.130 kg, gas 1.37 | Hispano 20 mm M-Geschoss \u2248 0.130 kg; gas 1 + 1.5\u00b7charge/mass |

Recoil while all guns fire at 160 m/s: **\u2248 1.25 m/s\u00b2** (4 guns, 6.5 kN avg).
AP 1804A, *Pilot's Notes for Typhoon Marks IA and IB, Sabre II or IIA*, printed
p. 18: with flaps 30° there is a "strong tendency to swing to starboard", and the
throttle must be opened progressively. The page does not state the engine hand
explicitly; `ccw` is the direction consistent with that primary swing observation.
Source scan:
<https://stephentaylorhistorian.com/wp-content/uploads/2020/04/typhoon-1a1b.pdf>.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `498.9 km/h`) | `max|p| = 0.0276 °/s`, `max|phi| = 0.791°`, `max|beta| = 0.003°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `530.1 km/h`) | Dutch roll `ζ_d = 0.222` (`ζ_d·ω_nd = 1.718 rad/s`), short period `ζ_sp = 0.500` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.36°`, `p_p2p = 0.52 °/s`, `q_p2p = 0.07 °/s` (`4.0G`: `|β_max| = 0.36°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `67.3 / 65.8 / 57.6 / 48.4 °/s` (`700 km/h` = `48.4 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.0°` (`13.0°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 4.5/12.1 °/s`, spin `max|r| = 31.7 °/s`, recovery loss `83.4 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.21°`, flap+gear `maxUpVz = 1.73 m/s`, takeoff `749 m` (`tick 5510`, hash `A4CF5857B2E48472`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
