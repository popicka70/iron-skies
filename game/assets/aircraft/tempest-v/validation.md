# Hawker Tempest V — data validation

**Status: engineering estimate, not a validated flight-test model.**
Geometry, weights, the Sabre IIA rating points and the performance anchors are
public. The aerodynamic coefficient table is shaped and calibrated, not
measured; the propeller is the simple power/velocity model (constant
efficiency, static-thrust cap). Replace the table with measured data when
available — the file format is the contract.

## Configuration

| Item | Value | Source |
| --- | --- | --- |
| Variant | Tempest V Series 2, 1944 (short Hispano Mk V barrels, bubble canopy, chin radiator, enlarged fin/tailplane) | FM 30-30 Supplement Two (Aug 1944) card; A.P. 2458C |
| Wing area | 28.06 m² (302 ft²) gross, including the centre section | Jane's/Wikipedia; the drawn exposed planform is ≈22 m² |
| Span | 12.50 m (41 ft 0 in) | Jane's/Wikipedia; drawing |
| Length | 10.26 m (33 ft 8 in) | Jane's/Wikipedia; drawing |
| Height | 4.90 m (16 ft 1 in) to the propeller tip in the rigging position | Jane's/Wikipedia |
| Mean chord | 2.245 m | derived: S / b |
| Airfoil | Hawker H.14/14/37.5 root, H.14/10/37.5 tip; max thickness at 37.5 % chord | Wikipedia (Thomas & Shores); `wwiiaircraftperformance.com` |
| Wing | 6° dihedral outboard of the flat centre section; wide-track Dowty levered gear | BAE Systems Heritage / Wikipedia |
| Empty weight | 4,128 kg (9,100 lb) | warbirdsresourcegroup/Jane's |
| Loaded weight / model mass | 5,171 kg (11,400 lb) interceptor | Jane's; A&AEE trial condition |
| Fuel and consumables | 1,043 kg | derived: loaded − empty (fuel, oil, ammo, pilot, equipment) |
| Maximum take-off | 6,190 kg (13,640 lb) | Jane's |
| Engine | 1 × Napier Sabre IIA/IIB H-24 sleeve-valve | Wikipedia / BAE Systems |
| Rating used by the model | 2,180 hp at +9 lb, 3,700 rpm at sea level; 1,830 hp at 11,500 ft in FS gear | IL-2 museum summary of the Sabre IIA card; A&AEE |
| Propeller | 4-blade de Havilland/Rotol, 4.27 m (14 ft), efficiency 0.85 (estimate) | Wikipedia / BAE Systems |
| Main gear track | 4.88 m (16 ft) | Wikipedia; migflug |
| Wheels | 30 × 9 in (0.76 × 0.23 m), radius 0.38 m | Wikipedia (Series 2 four-spoke) |
| Max speed | 378 mph (608 km/h) at sea level; 411 mph (661 km/h) at 6,600 ft (MS FTH); 432 mph (695 km/h) at 18,400 ft (FS FTH); 405 mph (652 km/h) at 28,000 ft | A&AEE Boscombe Down JN.731, 1 May 1944, at +9 lb (adjusted figures on `wwiiaircraftperformance.com`); JN.798 with the Sabre IIB gave 436 mph at 18,400 ft |
| Initial climb | 3,815 ft/min (19.4 m/s) at 3,500 ft FTH, normal rating; 4,380 ft/min (22.2 m/s) at sea level, combat | A&AEE JN.731 |
| Climb in FS gear | 2,680 ft/min (13.6 m/s) at 15,800 ft FTH normal; 3,000 ft/min (15.2 m/s) at 13,500 ft combat | A&AEE JN.731 |
| Time to altitude | 2.9 / 6.85 / 14.3 min to 10,000 / 20,000 / 30,000 ft, normal; 2.8 / 6.55 / 14.0 combat | A&AEE JN.731 |
| Service ceiling | 34,000 ft (10,363 m); estimated absolute 35,600 ft | A&AEE JN.731 |
| Clean stall | 85 mph (137 km/h) | Pilot's Notes A.P. 2458C (the USAAF trial quotes 90 mph; IL-2 quotes 150–174 km/h indicated, a recorded disagreement) |
| Landing speed | 110 mph (177 km/h) | Wikipedia / Pilot's Notes |
| Armament | 4 × 20 mm Hispano Mk V, 150 rpg | IL-2 museum; warbirdsresourcegroup (some sources give 162 rpg) |

## Power curve in `aircraft.json`

The engine model has one power curve and no separate take-off/climb/combat
rating or two-speed supercharger. The curve is the Sabre IIA **+9 lb** fit,
with fitted bumps at 2,000 m (MS gear FTH) and 5,600 m (FS gear) so one curve
covers both gears:

```
altitude m -> hp
0 -> 2180, 1000 -> 2180, 2000 -> 2300, 3000 -> 1980, 4000 -> 1980,
5000 -> 1960, 5600 -> 1950, 6000 -> 1780, 7000 -> 1650, 8000 -> 1540,
9000 -> 1320, 10000 -> 1100, 11000 -> 850, 12000 -> 600, 13000 -> 380
```

The 2,300 hp point is above the 2,180 hp nominal rating and below the IIB
2,420 hp at +11 lb; it is the single-curve compromise that reproduces the
A&AEE 411 mph at 6,600 ft. The +9 lb boost is about 48 inHg, below the
55 inHg over-boost timer, so the timer does not engage. The curve is a fit,
not a second physics mode.

## Coefficient table (`aero.csv`)

- `CL(α)`: finite-wing lift slope from AR 5.57, CLmax **1.90** at 15°, then a
  progressive stall break. The 1 g clean stall at 5,171 kg is 142.1 km/h,
  +3.7 % against the 137 km/h Pilot's Notes figure; CLmax is an estimate at
  the top of the plausible range for the thin 14.5 % section.
- `CD(α)`: physical polar `CD = 0.0115 + CL²/(π·0.72·5.57)` plus a
  lift-dependent cooling/high-lift separation shelf (0.0042 at −2°, 0.018 at
  4°, 0.030 at 5°, 0.024 at 8°). The 0.0115 clean CD0 and the higher e than
  the Typhoon represent the thin laminar wing; the shelf is the chin
  radiator/Sabre cooling drag. Both are estimates and are the main tuning
  parameters, not a measured drag breakdown.
- `Cm(α)`: linear static margin, Cmα = −0.55 rad⁻¹.
- Inertia (5,200 / 12,000 / 16,000 kg m²) is estimated from radius-of-gyration.

## Measured model vs published

Measured by `tests/IronSkies.FlightModel.Tests/TempestVDataTests.cs`
(equilibrium speed, climb from excess power at the stated best-climb speed,
1 g stall, lift-limited turn) at 5,171 kg. The exact command:

```bash
dotnet test tests/IronSkies.FlightModel.Tests/IronSkies.FlightModel.Tests.csproj \
  --filter "FullyQualifiedName~TempestVDataTests"
```

| Metric | Measured | Published | Tolerance | Result |
| --- | --- | --- | --- | --- |
| Level speed, sea level | **601.2 km/h** | 608 km/h (378 mph) | ±3 % | pass (−1.1 %) |
| Level speed, 2,012 m (6,600 ft, MS FTH) | **652.0 km/h** | 661 km/h (411 mph) | ±3 % | pass (−1.4 %) |
| Level speed, 5,608 m (18,400 ft, FS FTH) | **685.1 km/h** | 695 km/h (432 mph) | ±3 % | pass (−1.4 %) |
| Level speed, 8,534 m (28,000 ft) | **642.0 km/h** | 652 km/h (405 mph) | ±3 % | pass (−1.5 %) |
| Climb, sea level (90 m/s) | **18.81 m/s** | 19.4 m/s (3,815 ft/min at 3,500 ft FTH) | ±5 % | pass (−3.0 %) |
| Climb, 3,000 m (95 m/s) | **15.92 m/s** | 15.5 m/s (derived from the 6.85 min to 20,000 ft; IL-2 15.1) | ±5 % | pass (+2.7 %) |
| Climb, 6,000 m (105 m/s) | **12.09 m/s** | 12.1 m/s (IL-2; A&AEE FS 13.6 m/s at 15,800 ft) | ±5 % | pass (−0.1 %) |
| Clean stall, 5,171 kg | **142.1 km/h** | 137 km/h (85 mph) | ±5 % | pass (+3.7 %) |
| Lift-limited turn, sea level, 280 km/h | **13.3 s** | not comparable (published 20 s is a sustained turn at 270 km/h IAS) | noted | noted |

The lift-limited turn is the instantaneous CLmax turn from the simple model;
a sustained turn at full power is wider and is not claimed. The 13.3 s is a
regression band (12.5–14.5 s), not a target. The CLmax of 1.90 is calibrated
to the Pilot's Notes clean stall and is an estimate, flagged here.

## Take-off

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft tempest-v`

**803 m** (22 s, 66.9 m/s) with the final
power curve and the tier-A eye-frame gear contacts. No primary A&AEE
run-to-50-ft figure was found for the Tempest V at 5,171 kg; the published
take-off speed range is 150–170 km/h (41.7–47.2 m/s) and the landing/touchdown
speed 110 mph. The sim's ground model is conservative in the same way as the
other single-engine types.

## Tier-A origin and gear compromise

The visual/sim origin is the fixed cockpit eye `(0, −0.05, +0.72)` m, not the
real CoG. The drawing's wing LE is at s 2.08 m and 25 % MAC is s ≈ 2.64 m;
the eye is at s 4.65 m, so the real CoG is about 2.0 m ahead of the eye. In
the eye frame the main contacts are at x +0.65 m and the tail at −4.05 m; the
static load split is therefore not the real one. This is the same documented
tier-A compromise as the P-47/Typhoon, and the take-off trace, stance and
`GearSupportTests` are checked rather than assuming the arms are physical.

## Cockpit

The tier-A pilot view uses a separate hero cockpit GLB
(`game/assets/aircraft/tempest-v/model/tempest-v_cockpit.glb`, 245,205
triangles, 11 MB, 2K original Gyro Gunsight atlas) generated by
`tools/blender/build_tempest_cockpit.py`. It is instantiated only in cockpit
view; the exterior LODs keep their legacy `CockpitInterior`/`Canopy` contract.
The fit is the 1944 Tempest V: crackle-black blind-flying panel with the
shock-mounted six-pack, engine gauges to starboard, **Gyro Gunsight Mk II**
with a collimated orange ring-and-cross reticle clipped by the rectangular
reflector, armoured windscreen, bubble hood, seat/armour and Sutton harness,
control column, pedals, port throttle/prop/mixture quadrant and trim wheels,
starboard gear gate/map pocket/oxygen regulator/radio box.

`TempestCockpit.cs` binds only the existing sim outputs: indicated airspeed
from dynamic pressure (mph, no compressibility correction), MSL altitude in
feet (no pressure setting), climb ft/min, true heading for the DI/compass,
body yaw rate for the turn needle, sideslip proxy for the ball, RPM, boost
(lb/sq in above standard), coolant/oil °C and the nominal 150 imp gal fuel
store. Oil pressure, fuel pressure, brakes and oxygen are marked `INOP`
rather than inventing telemetry. The 2D overlay is off for this type when
the hero cockpit is active (`--cockpit-overlay` restores it for comparison).
The photoreal texture/AO pass is a separate later step; this is the
Spitfire-round-2 geometry level, not the final material pass.

Captured 1280x720 ground and in-flight pilot-eye shots (downscaled for
review): the panel, live horizon/altimeter/airspeed, the reticle on the
aircraft axis, the green sidewalls and the slimmed windscreen/coachwork.
Frame-time comparison against the legacy cockpit is not yet measured; the
spec 0016 budget check is a later pass.

## Known gaps

- The single power curve cannot reproduce the two-speed supercharger, the
  take-off, climb and combat ratings separately; the curve is a compromise and
  the 2,300 hp MS-gear point is above the nominal 2,180 hp.
- CLmax, CD0, the cooling-drag shelf, propeller efficiency and inertia are
  estimates, not measured.
- The clean stall has a real source disagreement (Pilot's Notes 85 mph, USAAF
  trial 90 mph, IL-2 150–174 km/h indicated); the model is calibrated to the
  Pilot's Notes figure and records the spread.
- Bombs and RP-3 rockets wait for the stores work; the model has the four
  cannon only.
- No primary take-off distance was found; the measured run is reported without
  a published comparison.
- The card is only ≈23 px/m; the wing leading edge in the plan carries the
  cannon-barrel runs, so the model's LE is about 0.2 m forward at the gun
  stations. The top IoU is reported honestly at 0.937.

## Sources

- A&AEE Boscombe Down, *Tempest V JN.731 (Sabre IIA) performance and
  position-error measurements*, 1 May 1944, transcribed at
  <https://www.wwiiaircraftperformance.com/org/tempest/tempest-V.html>.
- Air Ministry, *Pilot's Notes for Tempest V*, A.P. 2458C-P.N., July 1944
  (Crown Copyright expired 1994; figures as repeated by the published
  summaries).
- IL-2 Sturmovik museum summary of the Tempest Mk V Series 2 (Sabre IIA card,
  weights, climb, stall ranges, 150 rpg) —
  <https://il2sturmovik.com/museum/fighters/tempest-mkv-ser2>.
- Wikipedia "Hawker Tempest" / Jane's *All the World's Aircraft* 1946–47
  (dimensions, weights, wing section, 2,180/2,420 hp, 4.27 m prop, 4.88 m
  track).
- BAE Systems Heritage "Hawker Tempest" (variant history, Sabre IIA/IIB,
  production).
- Drawing: US War Department FM 30-30 / BUAER 3, Supplement Two (August 1944),
  sheet 201, public domain; see `docs/art/aircraft-references.md`.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `488.2 km/h`) | `max|p| = 0.0297 °/s`, `max|phi| = 0.862°`, `max|beta| = 0.004°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `518.7 km/h`) | Dutch roll `ζ_d = 0.223` (`ζ_d·ω_nd = 1.661 rad/s`), short period `ζ_sp = 0.549` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.24°`, `p_p2p = 0.38 °/s`, `q_p2p = 0.04 °/s` (`4.0G`: `|β_max| = 0.24°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `88.8 / 102.8 / 108.7 / 105.1 °/s` (`700 km/h` = `105.1 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.1°` (`12.9°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 3.7/9.4 °/s`, spin `max|r| = 24.7 °/s`, recovery loss `80.0 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.38°`, flap+gear `maxUpVz = 2.55 m/s`, takeoff `760 m` (`tick 5939`, hash `CCF9ED6B9327F998`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
