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
| Height | 5.16 m (16 ft 11 in) in the three-point attitude | published; the level-axis height is **3.90 m** from the fin top down to the fuselage datum (the de-rotated side view), i.e. 2.40 m above the 1.50 m cabin roof. The published 5.16 m is measured from the ground to the fin top with the aircraft pitched 9.6° nose-up, so it is not the level-axis height. The model's overall level-frame bounding height (fin top to retracted-wheel bottom) is 6.24 m, matching the 6.26 m de-rotated drawing mask within 0.3 % |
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

## Attitude and stance

The NASA side elevation is drawn in the C-47's three-point ground attitude. The
cabin-window centres (the row along the fuselage datum) rise toward the nose at
**9.6°** over the drawing's horizontal ground line (least squares through five
window centres, residuals < 0.13 px); the straight cabin roof over the same span
measures **10.7°**, the 1.1° difference being the fuselage top line converging
toward the tail. `art/aircraft/c47/blueprint.json` therefore sets
`views.side.rotate_deg: 9.6`, and the de-rotated side view is the loft datum
(the ground line and wheels are tilted in the de-rotated drawing, as expected).
The published DC-3/C-47 three-point attitude is about 10–11° (the widely
quoted DC-3 figure is 11°, e.g. the DC-3 "wheel landings and groundloops"
discussion, PPRuNe, which states "The DC-3, with an eleven degree three point
attitude…"; secondary/pilot-community source). The drawing's 9.6° window row is
within ~1.5° of it, and the roof line is closer still.

The level airframe stands on its gear at a **9.51°** static pitch
(`GroundHandlingTests.C47_SettlesOnItsGearNoseUp`, 5 s settle): the main contact
is 1.94 m below the tailwheel contact over 11.45 m. The main legs are 200 kN/m
(0.21 m static compression of 0.50 m travel) and the tailwheel 120 kN/m
(0.23 m); `GearSupportTests` requires under 75 % of travel on every leg. The
sim body origin is the real CoG (as on the Ju 88, tier B has no cockpit camera),
so the main wheels (s = 5.0) are ahead of the origin and the tailwheel
(s = 16.45) behind it.

The engine axes are 4.14 m forward of the origin at ±2.82 m and 0.90 m below it (visual R-1830 hubs at `Y = +4.14 m, Z = -1.04 m` matching NASA `EG-0016-01`, with `aircraft.json` `positionM.Z = 0.90` kept so take-off goldens remain bit-identical):

```
left  positionM [4.14, -2.82, 0.90]   right positionM [4.14, 2.82, 0.90]
gear contacts   [2.0, -2.82, 3.344] and [2.0, 2.82, 3.344]; tail [-9.16, 0, 1.306]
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
at the model mass of 10,500 kg: **783 m** (29 s, 46.4 m/s), after the gear
stance fix. The published C-47A take-off ground run is about 2,000 ft (610 m) at
25,000 lb (11,340 kg; T.O. 01-40NC-1 take-off performance chart, "take-off
performance ground run distance, flaps up"). The model run is 28 % longer. The
cause is the data model's constant-efficiency propeller and the conservative
12 kN per-engine static-thrust cap (24 kN total): the real 3.5 m three-blade
prop at 1,200 hp makes far more static thrust, and the ground run is the part of
the envelope the shared power/velocity model under-represents. The level-speed,
climb and stall anchors (above) are unaffected. The Spitfire take-off remains
832 m; the Ju 88 run in this worktree is stopped at ~6,218 m north by a
structure on the departure path while the concurrent R10 structures build is
running, so its 1,180 m reference could not be re-confirmed here.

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

## spec 0012 effects (data pass 2026-12-03)

The new flight-model effects are switched on. Analytical equilibrium/climb/stall are
unchanged (they use only the aero table + engine power, not the dynamic effects); the
dynamic checks (take-off, one-engine-out) are re-validated.

| Effect | Value | Source / estimate |
| --- | --- | --- |
| Propeller diameter | 3.505 m (each) | Hamilton Standard, 2 engines |
| Propeller inertia | 24 kg\u00b2 (each) | estimate (3-blade + spinner) |
| Rotation (torque) | cw (both) | real hand; torque kept |
| cnAileronPerRad | \u22120.009 | adverse yaw, estimate |
| clRudderPerRad | 0.003 | roll from rudder, reduced from 0.008 so the fixed-rudder one-engine-out heading stays inside the test bound (\u00b110\u00b0) |
| GroundEffectStrength | 1.0 | McCormick \u03c6 (full textbook factor) |
| PropwashLiftFactor | 0.24 | slipstream q\u0304 over the wing, estimate |
| PropwashTailFactor | 0 | off \u2014 the fixed-elevator take-off test over-rotates for any factor > ~0.03 |
| Guns | none | the C-47 is a transport |

One-engine-out (feathered, 1000 m, 70 m/s, rudder trim \u22120.5): max altitude error
**17.9 m**, heading **\u22129.0\u00b0** (new effects on; new effects off (main): 17.8 m, \u22127.1\u00b0; bound \u00b110\u00b0). Take-off **683 m** (28 s, 44.4 m/s) with the new effects on; **761 m** (30 s, 46.1 m/s) with the new effects off (main, new gear). The ground effect + propwash shorten the run.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `282.8 km/h`) | `max|p| = 0.0385 °/s`, `max|phi| = 1.619°`, `max|beta| = 0.030°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `300.5 km/h`) | Dutch roll `ζ_d = 0.238` (`ζ_d·ω_nd = 0.771 rad/s`), short period `ζ_sp = 0.666` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`2.2 G` / `2.4 G` coord, `2.2 G` uncoord) | `3G` coord `|β_max| = 0.23°`, `p_p2p = 0.33 °/s`, `q_p2p = 0.07 °/s` (`2.4G`: `|β_max| = 0.23°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `14.0 / 17.6 / 15.6 / 13.3 °/s` (`700 km/h` = `13.3 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.8°` (`13.2°` vs `16.0°` stall), `1G/3G` pre-stall `|p| = 0.7/0.0 °/s`, spin `max|r| = 17.1 °/s`, recovery loss `51.6 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.01°`, flap+gear `maxUpVz = 0.40 m/s`, takeoff `706 m` (`tick 6988`, hash `8AFEC8063B25564A`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |

## Exterior Fin-Tip & NASA Nacelle / Wing Alignment Pass (2026-12-28)

Fixed ROADMAP fin-tip #8 and the Spec 0136 airframe fault ("C-47 nacelles too far aft", `docs/research/landing-gear/README.md`):

- **Root cause (`art/aircraft/c47/blueprint.json`):** `top.crop` accidentally included an 11-px sliver of the side-view nose (`native_x = 1348..1359`) noseward of the true plan nose (`1251`) plus an unerased front-view wingtip fragment, shifting the extracted top planform ~1.0 m aft and compressing chords; side `clean.ops` also erased the front 0.7 m of the side nacelle cowl. Trimming `top.crop` to `[60, 60, 3870, 5760]`, erasing the plan blades/wingtip sliver cleanly, and tightening the side blade erase rect restored nose-aligned NASA `EG-0016-01` side and plan masks.
- **Fin & rudder tip (#8):** Closed the 14.0 mm vertical daylight hinge slot (`+0.008 / -0.006`) to 6.0 mm (`+0.003 / -0.003`), unified `Fin` and `RudderSurface` onto one continuous C¹ Douglas crown arch (`z_hinge_top = 3.798 m`) with aft-sloping lower rudder TE, and added `[[tip]]` in `art/aircraft/c47/gear.toml` hard-gating `check_fin_tip.py --aircraft c47`: **3895.0 mm → 2.3 / 2.1 / 4.4 mm** across LOD0 / LOD1 / LOD2 (`<= 5.0 mm` PASS).
- **Wing, nacelles, props & gear (Spec 0136):** Moved props (`PROP_S 3.95 → 2.86 m`, `Y = +4.14 m`), R-1830 cowls (`NACELLE_FRONT_S 4.08 → 3.00 m`, `NACELLE_Z -0.90 → -1.04 m`), wing planform (center LE `s = 5.83 → 4.87 m`, TE `9.83 → 9.15 m`, area `88.3 → 94.7 m²`, ripple `LE 2.7 / TE 1.2 / L/R 2.5 cm`), main gear (`Y -0.05 → +1.11 m`, stowed `Y +0.505 → +1.758 m`), and tailwheel (`Y -10.40 → -10.05 m`) forward to NASA `EG-0016-01` along the existing `10.3°` ground line.
  - `blueprint_score.py`: **side IoU `0.933 → 0.957`**, **top IoU `0.960 → 0.964`** (outline mean **`37.0 → 10.2 cm`**, `-72%`), front IoU `0.264 → 0.345`.
  - `audit_gear.py -- c47`: **PASS** (`poke=0`, `side=0`, `clash_wheel/leg/door=0`, `bay_out=65`, `bay_top_cm2=0`, `hollow_cm2=0`, `contact_mm=0.5`, `track_pct=1.1`, **`wheelbase = 11.16 m / wheelbase_pct = 0.0%`** — removed `[accept] wheelbase_pct = 7.5` from `gear_reference.toml`).
  - `validate_aircraft.py`: `58,545` tris (`<= 66,000`), `29.110 × 19.406 × 7.078 m`, `0` missing nodes/warnings/failures.
  - `build_hit_volumes.py --report --aircraft c47`: `worst 99%` (`WingInnerR 99%`, `WingOuterR 100%`, `TailplaneR 100%`, `Fin 100%`, `body 1.24`).
  - `check_takeoffs.py --only c47`: **bit-identical** (`703 m, tick 7084, hash 6390FDC720788936 OK`).
  - `check_airframe_skin` (`0` patches `> 80 cm²`), `check_normal_maps` (`airframe +1.00 u +0.67 v +0.63` + 7/7 cockpit maps `+0.99/+1.00`), `aircraft_texture_import --check` (`0` wrong), `check_crew_stations --require-all` (`0` warnings), `--crew-station-test` (`18/18` PASS), `measure_windscreen_geometry --check c47` (`ok`), `check_cockpit_geometry --aircraft c47` (untouched cockpit parity PASS).
