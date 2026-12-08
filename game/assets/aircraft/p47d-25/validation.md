# Republic P-47D-25-RE Thunderbolt — data validation

**Status: engineering estimate, not a validated flight-test model.**
Geometry, weights, the R-2800-59 rating points and the performance anchors are
public. The aerodynamic coefficient table is shaped and calibrated, not
measured; the propeller is the simple power/velocity model (constant
efficiency, static-thrust cap). Replace the table with measured data when
available — the file format is the contract.

## Configuration

| Item | Value | Source |
| --- | --- | --- |
| Variant | P-47D-25-RE (first bubble-canopy block, cut-down rear fuselage, no dorsal fillet) | AN 01-65BC-1A §1a–b |
| Wing area | 27.87 m² (300 ft²) | Republic / Wikipedia P-47D |
| Span | 12.42 m (40 ft 9-5/16 in) | AN 01-65BC-1A §1a |
| Length | 11.00 m (36 ft 1 in); model 10.946 m (−0.5 %) | AN 01-65BC-1A §1a; `validate_aircraft.py` |
| Height | 4.32 m (14 ft 2 in) with the propeller vertical and gear down; model 4.318 m | AN 01-65BC-1A §1a; `validate_aircraft.py`. Secondary summaries quote **4.47 m** (14 ft 8 in), which is the P-47N figure, not the D-25. |
| Mean chord | 2.244 m | derived: S / b |
| Wing | AR 5.53, 6° dihedral, ~15 % root / 10 % tip section | drawing (6° callout); thickness is an estimate |
| Empty weight | 4,536 kg (10,000 lb) | Wikipedia P-47D |
| Loaded weight / model mass | 6,123 kg (13,500 lb) | Wikipedia P-47D normal loaded |
| Fuel, oil, ammo, pilot, equipment | 1,587 kg | derived: loaded − empty |
| Engine | 1 × Pratt & Whitney R-2800-59 Double Wasp, two-stage turbo-supercharger, water injection | AN 01-65BC-1A §3 |
| Take-off rating | 2,000 hp at 2,700 rpm | AN 01-65BC-1A / Republic rating |
| War Emergency Power | 2,300 hp at 2,700 rpm, water injection, 5 min limit | Republic rating; secondary sources quote 2,430–2,535 hp (see gaps) |
| Propeller | Curtiss Electric C542S, four blades, 3.71 m (12 ft 2 in), efficiency 0.85 (estimate) | AN 01-65BC-1A §2; efficiency is an estimate |
| Max speed | 429 mph (690 km/h) at 30,000 ft (9,144 m) | Baugher / National Museum of the USAF / Skytamer for the D-25 |
| Speed at 20,000 ft | 420 mph (676 km/h) | Republic/AAF summary, secondary |
| Speed at sea level | 350 mph (563 km/h) | Republic/AAF summary, secondary |
| Initial climb | 3,200 ft/min = 16.3 m/s | Republic/AAF summary |
| Time to 15,000 ft | 6 min (average 12.7 m/s) | Republic/AAF summary |
| Time to 20,000 ft | 9 min (average 11.3 m/s) | Republic/AAF summary |
| Service ceiling | 42,000 ft (12,800 m) | Republic/AAF summary |
| Clean stall | 105 mph (169 km/h) at 13,500 lb | contemporary flight-test summaries |
| Sustained turn, SL, 280 km/h IAS | 25.8 s | War Thunder P-47D-25 data, secondary cross-check only |
| Armament | 8 × .50 M2 Browning, 425 rpg (3,400 rounds) | AN 01-65BC-1A / standard D-25 fit |

## Power curve in `aircraft.json`

The engine model has one power curve and no separate take-off/military/WEP
rating. The curve is fitted to the **War Emergency Power (water injection)**
level-speed anchors, because the published 429 mph at 30,000 ft is a WEP
figure: 2,200 hp at sea level holding to about 7,600 m, then 1,860 hp at
9,144 m. The sim's over-boost timer (56 inHg, 300 s) approximates the 5-minute
WEP limit; the takeoff run is far shorter than the limit. The 1,860 hp at
30,000 ft is the value needed to hold 690 km/h with the modelled drag; the
real engine may still be making ~2,000 hp there, which is part of the climb
gap below.

```
altitude m -> hp
0 -> 2200, 2000 -> 2200, 4572 -> 2140, 6096 -> 2080,
7600 -> 2020, 9144 -> 1860, 10700 -> 1600, 12000 -> 1250, 13000 -> 800
```

## Coefficient table (`aero.csv`)

- `CL(α)`: finite-wing lift slope from AR 5.53, CLmax **1.50** at 15°, then a
  progressive stall break. The 1 g clean stall at 6,123 kg is 174.4 km/h.
- `CD(α)`: physical polar `CD = 0.019 + CL²/(π·0.58·5.53)` plus a separation /
  high-lift drag rise. The effective Oswald efficiency **0.58** is deliberately
  conservative for a thick-wing, big-radial fighter with root/tip interference;
  it is an estimate and is the main tuning parameter. The 4–10° drag rise
  (0.001 at 4°, 0.005 at 6°, 0.012 at 8°, 0.014 at 10°) is what brings the
  climb onto the published anchors while leaving the low-CL top speed almost
  unchanged; it is a calibration, not wind-tunnel data.
- `Cm(α)`: linear static margin, Cmα = −0.55 rad⁻¹.
- Inertia (5,500 / 12,000 / 16,000 kg m²) is estimated from radius-of-gyration,
  not measured.
- Gear contacts: main at x = +0.55 m, y = ±2.75 m, 2.805 m below the origin;
  tailwheel at x = −5.25 m, 1.60 m below the origin. The visual wheels sit on
  these contacts; the tail-down stance is 9.4° (the drawing's datum is 12°;
  the tailwheel leg was shortened 0.20 m so the long model does not hop on the
  runway).

## Measured model vs published

Measured by `tests/IronSkies.FlightModel.Tests/P47DataTests.cs` (equilibrium
speed, climb from excess power, 1 g stall) at 6,123 kg.

| Metric | Measured | Published | Tolerance | Result |
| --- | --- | --- | --- | --- |
| Level speed, sea level | **561.0 km/h** | 563 km/h (350 mph) | ±3 % | pass (−0.4 %) |
| Level speed, 6,096 m (20,000 ft) | **664.7 km/h** | 676 km/h (420 mph) | ±3 % | pass (−1.7 %) |
| Level speed, 9,144 m (30,000 ft) | **697.6 km/h** | 690 km/h (429 mph) | ±3 % | pass (+1.1 %) |
| Initial climb, sea level (80 m/s) | **15.9 m/s** | 16.3 m/s (3,200 ft/min) | ±5 % | pass (−2.5 %) |
| Climb at 4,572 m (105 m/s) | **13.2 m/s** | 12.7 m/s (average to 15,000 ft in 6 min) | ±5 % | pass (+3.7 %) |
| Climb at 6,096 m (85 m/s) | **11.3 m/s** | 11.3 m/s (average to 20,000 ft in 9 min) | ±5 % | pass (−0.1 %) |
| Clean stall, 6,123 kg | **174.4 km/h** | 169 km/h (105 mph) | ±5 % | pass (+3.2 %) |
| Sustained turn, SL, 280 km/h | **21.0 s** (2.58 g) | 25.8 s | noted | model turns faster; see gaps |
| Takeoff run | **569 m** (22 s, 40.8 m/s) | ~410 m to 50 ft | noted | sim ground model is conservative |

The climb anchors are the published *average* rates to altitude, compared at
fixed speeds (80 / 105 / 85 m/s); the real best-climb speed varies with
altitude, so this is a data-model regression check, not an apples-to-apples
flight-test comparison.

## Blueprint

`tools/blueprint_score.py --aircraft p47d-25` after a full bake:

| View | IoU | Outline mean / p95 | Note |
| --- | --- | --- | --- |
| Side | **0.943** | 9.9 / 53.0 cm | honest flood fill of the razorback sheet; only the D-25 canopy/cut-down-spine band (4.95 x 0.55 m) is excluded |
| Top | **0.939** | 27.2 / 225.0 cm | full elliptical planform; the p95 is dominated by the tailplane/canopy edges |
| Front | 0.933 (±2.0 m excluded) | 12.5 / 52.0 cm | reported, not used to bend the model; the model keeps the published 15 %/9 % section and 6° dihedral |

The masks are flood fills of the drawing's own closed lines: dimension lines,
callouts, dashed retracted-wheel circles and the propeller disc are erased, and
the few drafting gaps (port wing upper root, spinner after the blades, canopy
glazing, fin/rudder balance) are inked with `value: 0` ops. No hand-typed
`silhouette_polygon` is used; the mask-on-source proofs are
`build/blueprint/p47d-25/p47d-25-mask-on-source-{side,top,front}.png`. The card
is the P-47B/C/D general arrangement (AN 01-65BC-2, page 3, revised 25 November
1944). The D-25 bubble canopy, cut-down rear fuselage and the missing dorsal
fillet were built from the D-25 arrangement; the wing, tailplane, fin, cowl and
gear are the drawing. The side band exclusion is a tool feature
(`exclude_regions_m`) for scoring a variant delta. Review fix (orchestrator): the
fuselage half-width/top/belly curves are anchored over the whole length; the
first passes followed the tailplane span and the fin there (rear fuselage
4.96 m wide, side 0.914).

## Takeoff

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft p47d-25`
measured **569 m** (22 s, 40.8 m/s) after the main-gear springs were stiffened from
82 to 120 kN/m (2026-12-02: static compression had been 0.33 of 0.42 m; it was 646 m,
23 s, 47.9 m/s before). Published ground runs are commonly quoted
at ~400–500 m; the sim's conservative ground/thrust model gives 832 m for the
Spitfire and 810 m for the P-51D, so 569 m is consistent with those, not a
claim about the real aircraft. The existing aircraft's takeoff test remains
832 m.

## Weapons

| Installation | Guns | Muzzle velocity | Rate | Ammo | Damage |
| --- | --- | --- | --- | --- | --- |
| Wings, four per side | 8 × .50 M2 Browning | 865 m/s | 800 rpm | 425 rpg | 4 |

Muzzle positions are taken from the model's leading-edge gun ports at
±2.55, ±2.90, ±3.25 and ±3.60 m, at the local leading edge and wing height.
The damage value follows the existing P-51D .50 cal scale. Bombs and rockets
are **not** modelled: they wait for system S5 (loadouts and release); no rack
or bomb geometry is fitted to the D-25 model.

## Cockpit

The 3D cockpit has the US three-section instrument panel, throttle/prop/mixture
quadrant, control stick, pedals, seat armour, harness and an **N-3B** reflector
sight with its oval reflector and sun shade. `CockpitPanel.cs` has no
per-aircraft unit selection, but its MPH/FT/RPM units are the correct units for
a USAAF type, so the 2D overlay is not a gap here.

## Package size

| Artifact | Size |
| --- | --- |
| `p47d-25_lod0.glb` | **9.5 MB** (9.0 MiB; textures embedded) |
| `p47d-25_lod1.glb` / `_lod2.glb` | 334 KB / 159 KB |
| `imposter.png` | 15 KB |
| Packed textures (normal / AO / albedo / ORM) | 5.4 / 0.9 / 1.45 / 0.24 MB |
| `game/assets/aircraft/p47d-25/` total (GLB + masters + extracted copies) | **27 MB** |
| LOD0 triangles | **21,116** (budget 22,000) |

The D-25 is lighter than the Fw 190 bundle (31 MB) because the atlas AO is
2K and the albedo is a flat two-colour scheme; the normal map remains 4K.

## Sources

- USAAF, AN 01-65BC-1A, *Pilot's Flight Operating Instructions for Army Models
  P-47D-25, -26, -27, -28, -30 and -35*, 25 January 1945 — dimensions, bubble
  canopy, R-2800 turbo/water injection, fuel, armament.
- USAAF, AN 01-65BC-2, *Erection and Maintenance Instructions for Army Models
  P-47 Series Airplanes*, page 3, revised 25 November 1944 — the traced 3-view
  (public domain, `docs/art/reference/p47d-25/`).
- Republic/AAF performance summaries as quoted by Joe Baugher, the National
  Museum of the USAF and Skytamer — 429 mph at 30,000 ft, 3,200 ft/min,
  42,000 ft ceiling, 2,000/2,300 hp ratings.
- Wikipedia, *Republic P-47 Thunderbolt* — weights, wing area, armament.
- War Thunder P-47D-25 data — secondary turn cross-check only.
- `docs/art/aircraft-references.md` — drawing provenance and licence.

## Known gaps

- **One power curve cannot represent take-off, military and WEP.** It is fitted
  to the WEP level-speed anchors; the 5-minute WEP timer is the only rating
  distinction. Secondary sources quote 2,430–2,535 hp WEP, not the 2,300 hp
  used here.
- **Climb is fitted, not predicted.** The constant propeller efficiency and the
  single turbo power curve over-predict climb at altitude; the 4–10° drag rise
  in `aero.csv` is a calibration to the published time-to-altitude averages and
  should be replaced by measured polars.
- **Turn.** The lift-limited turn at 280 km/h is 21.0 s against the secondary
  25.8 s figure; the model's CLmax (1.50, needed for the 174 km/h stall) and
  wing loading make it turn better than the quoted War Thunder number. The
  turn is reported, not tuned, because the speed/altitude of the quoted figure
  is not documented.
- **Side IoU** is 0.943 against a razorback drawing with only the 4.95 x 0.55 m
  canopy band excluded; the top is 0.939. The front view is reported, not used.
- The quoted 25.8 s turn is a secondary (game-community) figure, not a
  published test; it is noted only.
- No Mach/compressibility model (critical Mach ≈ 0.75); the D-25's high-speed
  dive behaviour is out of scope.
- Inertia values are estimates, not measured.
- Bombs, rockets and drop tanks are out of scope until S5.
- The 2D panel is imperial for every type; correct here, but there is no
  per-aircraft unit selection.

## spec 0012 effects (data pass 2026-12-03)

The new flight-model effects are switched on. Analytical equilibrium/climb/stall are
unchanged (they use only the aero table + engine power, not the dynamic effects); the
dynamic checks (take-off, recoil) are re-validated.

| Effect | Value | Source / estimate |
| --- | --- | --- |
| Propeller diameter | 3.71 m | Hamilton Standard 24343, 4-blade |
| Propeller inertia | 37 kg\u00b2 | estimate (4-blade + spinner) |
| Rotation (torque) | cw | real hand; torque kept (the take-off test holds it) |
| cnAileronPerRad | \u22120.0135 | adverse yaw, estimate |
| clRudderPerRad | 0.012 | roll from rudder, estimate |
| GroundEffectStrength | 1.0 | McCormick \u03c6 (full textbook factor) |
| PropwashLiftFactor | 0.3 | slipstream q\u0304 over the wing, estimate |
| PropwashTailFactor | 0 | off \u2014 the fixed-elevator take-off test over-rotates for any factor > ~0.03 |
| .50 M2 | 0.046 kg, gas 1.16 | .50 BMG M2 \u2248 0.046 kg; gas 1 + 1.5\u00b7charge/mass |

Recoil while all guns fire at 160 m/s: **\u2248 0.80 m/s\u00b2** (8 guns, 4.9 kN avg).
Take-off **1164 m** (33 s, 60.9 m/s) with the new effects on; **1170 m** (32 s, 65.7 m/s)
with the new effects off (main, new gear). The P-47's thick wing and 16 kN static-thrust
cap dominate, so the ground effect/propwash barely change the run.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `460.4 km/h`) | `max|p| = 0.0306 °/s`, `max|phi| = 0.649°`, `max|beta| = 0.017°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `489.1 km/h`) | Dutch roll `ζ_d = 0.228` (`ζ_d·ω_nd = 1.596 rad/s`), short period `ζ_sp = 0.543` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.09°`, `p_p2p = 0.53 °/s`, `q_p2p = 0.07 °/s` (`4.0G`: `|β_max| = 0.09°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `27.5 / 43.9 / 52.0 / 52.4 °/s` (`700 km/h` = `52.4 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.2°` (`12.8°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 2.8/3.0 °/s`, spin `max|r| = 64.7 °/s`, recovery loss `243.4 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.025 m`, rollout `Δhdg = 0.82°`, flap+gear `maxUpVz = 2.48 m/s`, takeoff `1184 m` (`tick 9666`, hash `E6CED763BC32E9DC`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
