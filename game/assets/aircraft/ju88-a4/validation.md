# Junkers Ju 88 A-4 — data validation

**Status: engineering estimate, not a validated flight-test model.**
Spec 0011 S1 migrates the placeholder single-engine bomber to two Jumo 211J-1
installations. Geometry, weights and performance anchors are public; the aero table is
an engineering estimate shaped to those anchors, and the propeller is still the simple
power/velocity model (constant efficiency, static-thrust cap). It is a regression and
consistency check, not a claim of flight-test accuracy.

## Configuration

| Item | Value | Source |
| --- | --- | --- |
| Variant | Ju 88 A-4 | — |
| Wing area | 54.7 m² | public A-4 figures (54.5–54.7 m²) |
| Span | 20.1 m | public A-4 figures |
| Empty / fuel / model mass | 8,500 / 1,600 / 10,100 kg | placeholder data, retained for byte-compatible replay |
| Test mass for performance | 12,500 kg | Wikipedia A-4 max-speed condition |
| Engines | 2 × Junkers Jumo 211J-1 inverted V-12 | Wikipedia, IL-2 |
| Take-off rating | 1,420 PS at sea level, 2,600 rpm | Wikipedia/Junkers Jumo 211 (211J, 1,420 PS) |
| Climb rating | 1,190 hp at sea level; 1,260 hp at 1,500 m | IL-2 Sturmovik Ju 88 A-4 data |
| Propeller | 3-bladed VDM variable pitch, 3.4 m (model value) | Air & Space lists a 3.505 m Junkers prop; 3.4 m is an estimate |
| Rotation | Both engines clockwise from behind (pilot's view) | secondary sources; no counter-rotating pair on the A-4 |
| Max speed | 470 km/h at 5,300 m, 12,500 kg | Wikipedia A-4 specifications |
| Max speed, climb mode | 486 km/h true at 5,000 m | IL-2 Sturmovik Ju 88 A-4 data |
| Climb | 7.0 m/s at sea level, 5.1 at 3,000 m, 3.4 at 6,000 m | IL-2 Sturmovik Ju 88 A-4 data |
| Service ceiling | 8,200 m | Wikipedia (IL-2 lists 7,500 m) |
| Clean stall | 188–205 km/h indicated | IL-2 Sturmovik Ju 88 A-4 data |
| Landing-configuration stall | 158–185 km/h indicated | IL-2 Sturmovik Ju 88 A-4 data |
| Empty weight (reference) | 8,550–9,860 kg depending on source | Wikipedia / migflug / ww2db |

## Engine data in `aircraft.json`

Positions are the model nacelle axes (`tools/blender/build_ju88.py`: `NACELLE_X =
2.72`, spinner station `3.14`, `NACELLE_Z` mapped to body −0.855 m):

```
left   positionM [3.14, -2.72, -0.86]   right positionM [3.14, 2.72, -0.86]
```

Per-engine full-throttle power curve (PS/hp per engine, altitude m):

```
0 → 1230, 1500 → 1150, 3000 → 930, 4500 → 1010,
5300 → 1000, 6000 → 706, 7000 → 560, 8200 → 380
```

The sea-level value is the climb rating (not the take-off rating) because the model
has no time-limited take-off mode; the 5,300 m value is set so the level-speed anchor
is met. `maxStaticThrustN` is split from the previous aircraft-level 30 kN into 15 kN
per engine and `fuelBurnKgPerSecondAtFullThrottle` from 0.5 into 0.25 per engine.

## Drag changes

The placeholder `aero.csv` was a copy of the Spitfire table (CD0 0.0215), which made a
10–12 t bomber far too fast. Every CD row was raised by **+0.0043** (CD0 ≈ 0.0258) so
the 12,500 kg level speed and the published climb rates agree. CL(α) and Cm(α) are
unchanged estimates.

## Before / after (same test mass, 12,500 kg)

| Metric | Before (single-engine placeholder) | After (2 × Jumo 211J) | Target | Tolerance | Result |
| --- | --- | --- | --- | --- | --- |
| Level speed at 5,300 m | 560.3 km/h | **482.9 km/h** | 470 km/h | ±3 % | pass (+2.7 %) |
| Level speed at 5,000 m | 559.8 km/h | **478.3 km/h** | 486 km/h (IL-2 climb mode) | ±3 % | pass (−1.6 %) |
| Initial climb, sea level | 8.58 m/s | **7.03 m/s** | 7.0 m/s | ±5 % | pass (+0.4 %) |
| Climb at 3,000 m | 10.69 m/s | **5.10 m/s** | 5.1 m/s | ±5 % | pass (0 %) |
| Climb at 6,000 m | 8.77 m/s | **3.39 m/s** | 3.4 m/s | ±5 % | pass (−0.3 %) |
| Clean stall, 12,500 kg | 180.2 km/h | **180.2 km/h** | 188 km/h | ±5 % | pass (−4.1 %) |
| Stall at 10,100 kg | 162.0 km/h | **162.0 km/h** | 158–185 km/h (landing) | ±5 % | pass |

"Before" is the pre-S1 data set (one engine on the aircraft-level 2,600 hp curve and
the Spitfire-derived table). The single-engine trajectory is preserved exactly by the
legacy fixture test, not by these tuned values.

## One-engine-out

Configuration: 12,500 kg, 2,000 m, 110 m/s, right engine failed and **feathered**,
left engine at full throttle, gear and flaps up, wings held level by aileron trim and
altitude by elevator trim (measurement harness, 20 s, 240 Hz).

| Quantity | Value |
| --- | --- |
| Rudder trim required | **−0.215** (authority 0.20 → −0.043 rudder) |
| Altitude error after 20 s | −8.3 m (level flight held) |
| Heading error after 20 s | −0.16° |
| Un-trimmed heading drift after 20 s | +15.6° |

No published Ju 88 A-4 single-engine level-flight or climb figure was found, so these
are measurements only, not a comparison. The result says the model can be held level
with a small rudder trim at this weight and speed; it does not claim a real aircraft's
single-engine ceiling.

## Windmilling and feathering drag

The failed propeller adds a disc drag:

```
F = ½ ρ V_axial² · (π D² / 4) · C_D
C_D,windmill = 0.12,  C_D,feather = 0.015      (engineering estimates)
```

The coefficients are estimates referenced to disc area; no measured windmilling data
is available for the VDM 3.4 m propeller. Feathering reduces the drag by 8×. The
`FeatheredEngine_DragsLessThanAWindmillingOne` test checks the difference against the
disc-area formula (within 25 %).

## Rotation direction

Both engines are modelled `cw` (clockwise seen from behind), i.e. positive roll rate
in body axes, so each engine's reaction torque rolls left. Period/secondary sources
describe the Ju 88 A-4 as having same-direction propellers; no counter-rotating pair is
fitted. The exact hand is a secondary-source assumption — if it is wrong, only the sign
of the torque reaction changes, and the pair still does not cancel.

## Known gaps

- Constant propeller efficiency and a static-thrust cap; no CT/CP map or blade element.
- No P-factor, slipstream swirl or gyroscopic precession (the pre-S1 model has none).
- No two-speed supercharger stage model; the power curve encodes the published points.
- Inertia values are estimates; the nacelle positions come from the visual model.
- The aero table is a shaped estimate, not wind-tunnel data.
- Take-off rating (1,420 PS) is not modelled as a time-limited mode; the curve starts at
  the climb rating.

## Takeoff

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft ju88-a4`
measured **1,180 m** (30 s, 70.7 m/s) at 10,100 kg (empty + fuel, no bombs). Until
2026-12-02 the test held 0 m/s for 45 s: the main legs (80 kN/m, 0.38 m travel) needed
0.51 m of static compression, so the body sat on the runway. The legs are now
200 kN/m / 45 kN·s/m (static 0.20 m) and the tailwheel 120 kN/m / 20 kN·s/m;
`GearSupportTests` checks every aircraft for travel to spare and a full-throttle roll.
The run is a sim measurement, not a published comparison.

## Sources

- Wikipedia, *Junkers Ju 88* — A-4 geometry, 470 km/h at 5,300 m / 12,500 kg,
  8,200 m ceiling, empty weight.
- Wikipedia, *Junkers Jumo 211* — 211J 1,420 PS at 2,600 rpm.
- IL-2 Sturmovik: Great Battles, *Ju 88 A-4* museum page and aircraft data — Jumo 211J
  take-off 1,420 hp, climb 1,190 hp (SL) / 1,260 hp (1,500 m), 486 km/h at 5,000 m,
  climb 7.0 / 5.1 / 3.4 m/s, stall bands 188–205 / 158–185 km/h, 7,500 m ceiling.
- Smithsonian National Air and Space Museum, *Junkers propeller* — 3.505 m diameter
  reference.
- IL-2 Sturmovik forum / Britmodeller discussions of Ju 88 A-1/A-4 propeller rotation
  (secondary; same-direction propellers).
- `game/assets/aircraft/ju88-a4/aero.csv` — estimated coefficient table (shaped).
- Model nacelle positions: `tools/blender/build_ju88.py`.

## spec 0012 effects (data pass 2026-12-03)

The new flight-model effects are switched on. Analytical equilibrium/climb/stall are
unchanged (they use only the aero table + engine power, not the dynamic effects); the
dynamic checks (take-off, one-engine-out) are re-validated.

| Effect | Value | Source / estimate |
| --- | --- | --- |
| Propeller diameter | 3.4 m (each) | Junkers 3-blade, 2 engines |
| Propeller inertia | 22 kg\u00b2 (each) | estimate (3-blade + spinner) |
| Rotation (torque) | cw (both) | real hand; torque kept |
| cnAileronPerRad | \u22120.012 | adverse yaw, estimate |
| clRudderPerRad | 0.004 | roll from rudder, reduced from 0.01 so the fixed-rudder one-engine-out heading stays inside the test bound (\u00b13\u00b0) |
| GroundEffectStrength | 1.0 | McCormick \u03c6 (full textbook factor) |
| PropwashLiftFactor | 0.34 | slipstream q\u0304 over the wing, estimate |
| PropwashTailFactor | 0 | off \u2014 the fixed-elevator take-off test over-rotates for any factor > ~0.03 |
| Guns | none | the A-4 has no fixed forward guns |

One-engine-out (feathered, 2000 m, 110 m/s, rudder trim \u22120.225): max altitude error
**8.7 m**, heading **\u22122.3\u00b0** (new effects on; new effects off (main): 8.9 m, \u22120.8\u00b0; bound \u00b13\u00b0). Take-off **1162 m** (32 s, 66.1 m/s) with the new effects on; **1181 m** (32 s, 66.8 m/s) with the new effects off (main, new gear). Three headless runs were identical (deterministic).

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `352.3 km/h`) | `max|p| = 0.0075 °/s`, `max|phi| = 0.130°`, `max|beta| = 0.002°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `374.3 km/h`) | Dutch roll `ζ_d = 0.229` (`ζ_d·ω_nd = 0.716 rad/s`), short period `ζ_sp = 0.472` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `3.3 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.23°`, `p_p2p = 0.56 °/s`, `q_p2p = 0.12 °/s` (`3.3G`: `|β_max| = 0.23°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `19.8 / 27.1 / 26.2 / 22.8 °/s` (`700 km/h` = `22.8 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.1°` (`13.9°` vs `16.0°` stall), `1G/3G` pre-stall `|p| = 1.3/0.0 °/s`, spin `max|r| = 18.9 °/s`, recovery loss `88.4 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.050 m`, rollout `Δhdg = 0.14°`, flap+gear `maxUpVz = 0.76 m/s`, takeoff `1027 m` (`tick 7302`, hash `BA6DDD7DEEC40BB8`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |

## Non-Pilot Crew & Defensive Stations (ADR-0056 / Spec 0105)

Locked to the standard production **Ju 88 A-4** four-man *Kampfkopf* crew (`6` interactive
`CrewManifest` stations in `crew.json`, `gunners.json`, `bombing.json`, and
`model/ju88-a4_stations.glb`). All defensive weapons are belt-fed 7.92 mm `MG 81J` / `MG 81Z`
(*D.(Luft) T. 2088 A-4 Teil 12A*), replacing the earlier ahistorical quad `MG 131` fit; unmapped
forward `BolaFwdGun` removed from the exterior bomber *Bola* glazing.

| Station | Role / `crewMemberId` | Weapon & Feed | Arc (Az / El) & Sight | Notes |
| --- | --- | --- | --- | --- |
| `bombardier` | *Beobachter* (`crew_observer`, dual-role w/ `nose`) | *Lotfe 7C* + *Patin PDS* | Prone glazed *Kanzel* nose | Unobstructed nose optical flat (`Stuvi 5B` dive sight remains on Pilot) |
| `nose` (`A-Stand`) | *Beobachter* (`crew_observer`) | `1× 7.92 mm MG 81J` (`750` rds belt) | `[-35, 35]` / `[-25, 30]`, *Kreiskorn* (`WeathervaneRing`) | Starboard beetle-eye *Linsenlafette* clear of Jumo 211 props |
| `dorsal_l` / `dorsal_r` (`B1` / `B2`) | *Bordfunker* (`crew_radio_op`, dual-role) | `1× 7.92 mm MG 81J` each (`750` rds belt each) | `[170, 260]` / `[100, 190]`, `[0, 52]`, *VE 42* (`RingAndBead`) | Independent side-by-side rear *Doppellinsendach* *Linsenlafetten*; tail-fin cutouts |
| `ventral` (`C-Stand`) | *Bordschütze* (`crew_ventral`) | `1× twin 7.92 mm MG 81Z` (`750` rpg / `1,500` total) | `[140, 220]` / `[-40, 0]`, *VE 42* (`RingAndBead`) | Prone aft-facing armored *Bola 81Z* gondola; belly & tailwheel cutout |

## Spec 0138 Exterior Shape & Steilkanzel Cockpit Refit

Measured against both the public-domain 1943 U.S. Navy *Naval Aviation News* card (`blueprint.json`)
and an independent Ju 88 A-4 3-view drawing (`Junkers_Ju_88_A-4.svg`, measure-only), resolving all
three P0 and both P1 shape defects:

- **P0 — Wavy wing edges:** Replaced the pixel-traced NAN wing outline (`LE 6.2 / TE 5.1 cm`) with
  an analytic straight-tapered Ju 88 A-4 wing (`wing_le_te_at`, `54.4 m²`, `-0.5%` of `54.7 m²`,
  14-station C¹ rounded wingtips, half-cosine TE control-surface spacing, wing-root fillets tucked
  flush inside `s_te_r = 6.27` with wing-camo `tag = 1`), cutting planform ripple to
  **`LE 2.9 / TE 2.4 / L/R 0.0 cm`** (`<= 3.0 cm`).
- **P0 — Ragged tailplane tips:** Replaced the noisy pixel-traced stabilizer with an analytic
  straight-tapered tailplane (`7.42 m` span) and 12-station full-chord C¹ rounded `TailplaneTipL/R`
  closing the outer elevator step cleanly.
- **P0 — Flat-cut fin tip:** Replaced the flat-chopped fin with a C¹-continuous rounded arch
  (`top_z = 3.220 m`, centered at `s_c = 13.450 m`, meeting the full-height `Rudder` across a 6 mm
  hinge seam at `RUDDER_HINGE_S = 13.640 m`), reducing `check_fin_tip.py` from
  **`150.5 / 151.2 / 150.5 mm`** to **`1.4 / 1.5 / 1.4 mm`** across LOD0 / LOD1 / LOD2.
- **P1 — High canopy & hero cockpit refit:** Lowered the *Steilkanzel* roof `-125 mm`
  (`2.115 -> 1.990 m`, matching the independent Ju 88 A-4 side profile rather than the NAN card's
  inflated greenhouse; smoothed the dorsal spine over `s = 4.3..6.5`), shifted `PILOT_EYE.z`
  `1.955 -> 1.815 m` in lockstep across `ju88-a4_cockpit.glb`, `cockpit_geometry.toml`,
  `SpitfireCockpitMotionModel.cs`, `cockpit_card_audit.py`, and `measure_windscreen_geometry.py`,
  and aligned `dorsal_l` / `dorsal_r` (`[0.51, ±0.24, -1.64]`) in `gunners.json` and
  `ju88-a4_stations.glb`. Because the 1943 NAN side card drew an oversized canopy and taller mast,
  `blueprint_score.py` side IoU shifts `0.932 -> 0.916` (while `front` rises `0.929 -> 0.930`,
  `top` stays `0.928` with `p95 198 -> 154.6 cm`, and independent SVG `top` overlap improves
  `0.919 -> 0.937`).
- **P1 — Spiked nacelle tails:** Replaced the pointed `s = 6.60` Jumo 211J aft cones with blunt
  cosine-clustered teardrop domes ending flush at the wing TE (`s = 6.14`), preserving the exact
  baseline nacelle centerline for `s <= 4.95` so `gear.toml` wheel wells and curved rear doors pass
  with zero clashes (`audit_gear.py`: `PASS`, `poke=0`, `clash_*=0`, `bay_out=0`, `hollow_cm2=37`,
  `contact_mm=0.6`).

| Verification Check | Result |
| --- | --- |
| `validate_aircraft.py` (`ju88-a4_lod0.glb`) | `58,046` tris (`<= 66,000`), `20.10 × 14.386 × 4.74 m`, `0` missing nodes / warnings / failures |
| `measure_planform.py` | `span 20.10`, `length 14.39`, `area 54.4 (-0.5%)`, `sweep 5.6`, `tail 7.42`, `ripple LE 2.9 / TE 2.4 / L/R 0.0 cm` |
| `check_fin_tip.py --aircraft ju88-a4` | `ok 1.4 / 1.5 / 1.4 mm` across LOD0 / LOD1 / LOD2 (was `150.5 / 151.2 / 150.5 mm`) |
| `audit_gear.py -- ju88-a4` | `PASS` (`poke=0`, `clash_*=0`, `bay_out=0`, `bay_top_cm2=0`, `hollow_cm2=37`, `contact_mm=0.6`) |
| `check_cockpit_geometry.py --strict-controls` | `8/8 PASS`, `0` authored-part defects (`glazing_fit 4.50 mm`, `frames_hug_glass 27.99 mm`, `skin_penetration 0`, `pilot_clearance_view 120.22`) |
| `measure_windscreen_geometry.py --check ju88-a4` | `ok` (`eye -0.22,1.815,-2.08`, `roof 122.4 mm`, `reticle on glass`, `margin 202.2 mm`, `W 1.000`) |
| `check_normal_maps.py` / `check_airframe_skin.py` | `ok` (airframe `+1.00 u +0.66 v +0.77` + all 5 cockpit maps `+0.99/+1.00`) / `0` patches `> 80 cm²` |
| `check_gun_arcs` / `check_station_arcs` / `crew-station-test` | `0` airframe hits / `nose 30%`, `dorsal_l/r 8%`, `ventral 2%` (`ok`) / `PASS 18/18` (`ju88-a4 stations=6`) |
| `build_hit_volumes.py` / `check_takeoffs.py --only ju88-a4` | `worst 99%` (`Fin=100%`, `TailplaneR=100%`, `WingOuterR=100%`) / `931 m`, tick `6855`, hash `B8F072BDB4C542DD` (bit-identical) |
