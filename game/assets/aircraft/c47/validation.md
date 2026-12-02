# Douglas C-47A Skytrain — data validation

**Status: engineering estimate, not a validated flight-test model.**
The C-47A is a tier B (AI) transport in spec 0011 W1-07. Geometry, weights,
engine ratings and the level-speed/climb/stall anchors are public; the aero
table is an engineering estimate shaped to those anchors, and the propeller is
the shared power/velocity model (constant efficiency, static-thrust cap). See
`tests/IronSkies.FlightModel.Tests/C47DataTests.cs` for the regression bands.

## Configuration

| Item | Value | Source |
| --- | --- | --- |
| Variant | C-47A-DL/-DK (C-47/R4D airframe, 24 V electrical system) | FM 30-30 (1954), p. 197; T.O. 01-40NC-1 |
| Wing area | 91.70 m² (987 ft²) | published C-47 figures |
| Span | 29.11 m (95 ft 6 in) | published C-47A figures; the FM 30-30 card prints 95 ft 0 in, a 0.5 % difference |
| Length | 19.43 m (63 ft 9 in) | FM 30-30 card; the 1943 manual prints 64 ft 5½ in, a different measurement point |
| Height | 5.16 m (16 ft 11 in) | published; the model is 4.75 m from the tailwheel ground line to the fin top (8 % short), matching the NASA side drawing's 5.02 m mask; the 5.42 m overall bound includes the antenna mast |
| Empty / fuel / model mass | 8,500 / 2,000 / 10,500 kg | engineering data set |
| Test mass for performance | 11,430 kg (25,200 lb) | published C-47A gross for the speed/climb anchors |
| Engines | 2 × Pratt & Whitney R-1830-92 Twin Wasp, 1,200 hp take-off | T.O. 01-40NC-1; FM 30-30 |
| Propeller | 3-blade Hamilton Standard constant-speed, 3.505 m (11 ft 6 in) | published C-47A |
| Rotation | Both engines clockwise seen from behind | same-hand installation (secondary sources; no counter-rotating pair) |
| Max speed | 361 km/h at 2,680 m, 11,430 kg | model; card says 195 kn (361 km/h) at 6,250 ft, other summaries 230 mph at 8,800 ft |
| Initial climb | 5.59 m/s at 75 m/s, sea level | model; published C-47A about 1,130 ft/min (5.74 m/s) |
| Climb | 4.82 m/s at 3,000 m / 80 m/s; 1.35 m/s at 6,000 m / 85 m/s | model; no clean published climb-by-altitude table found |
| Service ceiling | about 7,000 m (model); published 7,070 m (23,200 ft) | FM 30-30 / published figures |
| Clean stall | 115.2 km/h at 11,430 kg | model; published about 70 mph (113 km/h) |
| Landing-configuration stall | about 95 km/h | model, CLmax + flaps (estimate) |

## Engine data in `aircraft.json`

Two R-1830-92s on the drawing's nacelle axes. The C-47 systems training
manual gives an 18 ft 6 in (5.64 m) main-gear spread, and the NASA plan view
puts the nacelle centres at ±2.87 m; the engine and gear contact axes are
therefore ±2.82 m, not the ±4.35 m of the first pass. The model frame is
Blender +Y nose, +Z up; the sim body is +X forward, +Y right, +Z down. The
nacelle centre is 1.75 m aft of the eye and 2.145 m below it:

```
left  positionM [-1.75, -2.82, 2.145]   right positionM [-1.75, 2.82, 2.145]
gear contacts  [-1.0, -2.82, 3.74] and [-1.0, 2.82, 3.74]
```

Per-engine full-throttle power curve (hp per engine, altitude m):

```
0 -> 1200, 2680 -> 1150, 4500 -> 950, 6000 -> 760,
7000 -> 650, 8000 -> 520, 10000 -> 300
```

The sea-level value is the take-off rating; the model has no time-limited
take-off mode, so the curve is a compromise that meets the level-speed anchor
at 2,680 m. `maxStaticThrustN` is 12 kN per engine and
`fuelBurnKgPerSecondAtFullThrottle` 0.22 kg/s per engine.

## Measured vs published

| Metric | Measured | Target | Tolerance | Result |
| --- | --- | --- | --- | --- |
| Level speed at 2,680 m | **361.1 km/h** | 360 km/h | ±3 % | pass (+0.3 %) |
| Level speed at sea level | 341.9 km/h | — | — | reported |
| Level speed at 6,000 m | 345.3 km/h | — | — | reported |
| Initial climb, sea level, 75 m/s | **5.59 m/s** | 5.74 m/s | ±5 % | pass (−2.6 %) |
| Climb at 3,000 m, 80 m/s | 4.82 m/s | — | — | reported |
| Climb at 6,000 m, 85 m/s | 1.35 m/s | — | — | reported |
| Clean stall, 11,430 kg | **115.2 km/h** | 113 km/h | ±5 % | pass (+1.9 %) |
| Service ceiling | about 7,000 m | 7,070 m | — | within 1 % |

The CD0 (0.028) and Oswald efficiency (0.78) are estimates, as are the inertia
values (Ixx 70,000, Iyy 180,000, Izz 220,000 kg m²) and the aero table's
post-stall shape. The power curve is a single curve, not separate take-off,
climb and cruise ratings; it is fitted to the level-speed anchor and the
sea-level climb.

## One-engine-out

Configuration: 10,500 kg, 1,000 m, 70 m/s, right engine failed and **feathered**,
left engine at full throttle, gear and flaps up, wings held level by aileron
trim and altitude by elevator trim (measurement harness, 20 s, 240 Hz, the same
harness as the Ju 88 test). The C-47 is marginal on one R-1830 at this weight:
with a −0.5 rudder trim the model turns about 6° and settles into a shallow
descent of roughly 4 m/s (80 m in 20 s) rather than holding level. The test
therefore asserts finite state, feathering and bounded drift, not a single-engine
ceiling. No published C-47A single-engine ceiling was found.

## Take-off

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft c47`
at the model mass of 10,500 kg: **not measured — blocked**. The test holds
speed 0 and the aircraft sinks to the body clamp (z = ground + 0.30) within 3 s;
the same failure occurs with `--aircraft ju88-a4` on `main`, so it is a
pre-existing twin-engine ground-contact bug, not a C-47 data value. The
`Main.ResetFlight` gear-extension change from the first pass did not fix it and
has been reverted. The Spitfire takeoff still passes at 832 m. The published
C-47A take-off distance is about 2,000 ft (610 m) at 25,000 lb.

## Known gaps

- Constant propeller efficiency and a static-thrust cap; no CT/CP map or blade
  element, so the single-engine and take-off numbers are approximate.
- No P-factor, slipstream swirl or gyroscopic precession (same as the twin Ju 88).
- The power curve is a single compromise; no separate take-off/climb/cruise
  ratings and no two-speed supercharger stage.
- The visual wing follows the NASA general arrangement's planform; the published
  wing area (91.7 m²) is used for the FDM, and the visual gross area including the
  fuselage carry-through is about 90.5 m², so the two agree within 1.5 %.
- The one-engine-out behaviour is a measurement, not a published comparison.
- The C-47 is unarmed; paratroop/supply drops wait for systems S5/S6.

## Sources

- US Department of the Army / Department of the Navy, FM 30-30 (AFM 50-40,
  OPNAV 32P-1200), *Aircraft Recognition Pictorial Manual*, 1954, p. 197
  ("DOUGLAS C-47 SKYTRAIN"): span 95 ft 0 in, length 63 ft 9 in, R-1830 1,200 hp,
  195 kn at 6,250 ft, range 1,370 nmi, armament none. Public domain.
- USAAF, T.O. No. 01-40NC-1, *Pilot's Flight Operating Instructions for the
  C-47 Airplane* (1943), Section II: span 95 ft, length 64 ft 5½ in, height
  17 ft, two R-1830-92 engines, 11 ft 6 in propellers, 100-octane fuel,
  1,200 U.S. gal. Public domain.
- Published C-47A figures for the 95 ft 6 in span, 25,200 lb gross, 1,130 ft/min
  initial climb and 23,200 ft service ceiling.
- USAAF, *C-47 Systems Training Manual* (T.O. 1C-47 series), landing-gear
  section: "Main landing gear spread — 18 feet 6 inches" (5.64 m), the source
  for the ±2.82 m engine/gear stations; fuselage width maximum 8 ft 1 in
  (2.46 m).
- `game/assets/aircraft/c47/aero.csv` (generated by `tools/gen_c47_aero.py`) —
  estimated coefficient table.
- Model nacelle positions and wheel stations: `tools/blender/build_c47.py`.
