# Supermarine Spitfire F Mk XIVe — validation

**Variant:** F Mk XIVe, full-span E wing, 1945 2nd TAF fit. Not a re-scaled
Mk IX: the Griffon 65 nose is 0.49 m longer, the five-blade Rotol propeller is
3.18 m (10 ft 5 in), the fin and rudder are the enlarged broad-pointed XIV
units, both radiators are enlarged, and the rear fuselage is cut down with the
clear-view hood.

**Frame:** Blender +Y nose, +Z up, metres, origin at the fixed cockpit eye
(`Main.cs`: `(0, −0.05, +0.72)`). Tier A, so the visual/sim origin is the
cockpit-eye frame; the real CoG is about 0.5 m ahead of it. Main wheel bottoms
at z −1.50 m, tail wheel at −0.41 m; the static three-point stance is 10.5°
nose-up. The 1.59 m propeller radius leaves 0.060 m over the uncompressed
main-wheel plane **with the fuselage level**, not parked. Rotating the disc
and contact geometry into the three-point attitude gives 0.673 m of static
clearance on uncompressed gear. The FDM main track now matches the existing
visual 1.90 m. The canopy sill is 0.055 m below the eye and the hood top
0.275 m above it; neither the exterior mesh nor cockpit changed.

## Geometry and weights

| Item | Value | Source |
| --- | --- | --- |
| Span | 11.23 m (36 ft 10 in), full span | FM 30-30 Supplement Two (Aug 1944) sheet 199, printed dimension |
| Length | 9.96 m (32 ft 8 in) | sheet 199 printed dimension |
| Height | 3.86 m (12 ft 8 in) tail-down; 2.43 m level silhouette | published summaries; the drawn side is a level silhouette |
| Wing area | 22.49 m² (242.1 ft²) | published; NACA 2213/2209.4 wing |
| Empty weight | 2,984 kg (6,578 lb) | Wikipedia Griffon-Spitfire specifications |
| Normal gross | 3,594 kg (7,923 lb) | same |
| Max take-off | 3,810 kg (8,400 lb) | same; the sim uses 3,700 kg (empty 2,984 + fuel/ammo 716) |
| Armament | 2 × 20 mm Hispano Mk II (120 rpg) + 2 × .50 M2 (250 rpg) | XIVe E-wing fit; rpg from the Spitfire XIV armament tables |
| Propeller | Rotol five-blade, 3.18 m (10 ft 5 in) | sheet 199 / published XIV |

## Engine and propeller

| Item | Value | Source |
| --- | --- | --- |
| Engine | Rolls-Royce Griffon 65, two-speed two-stage | Aircraft Data Card No. 2, 28 September 1944 |
| Take-off / climb rating | 2,750 rpm, +18 lb boost | Spitfire XIV pilot's notes |
| Propeller | 5-blade Jablo-Rotol, 3.18 m; **counter-clockwise from behind** | Griffon rotation is opposite the Merlin; the model declares `rotation: "ccw"` and swings right on take-off |
| Fuel | 96 imp gal internal (plus 30/90 gal slipper tanks) | published XIV |

The existing S-series `superchargerGears` holds **2,050 bhp at 8,000 ft in
MS** and **1,780 bhp at 21,000 ft in FS**, following the September 1944 card.
Above those heights power falls as (σ/σ_FTH)^n (MS 1.0; FS 0.25, a fitted
estimate, not a measured compressor map). The modeled crossover is 12,486 ft
with a short blend; this is a computed power crossover, not a documented
pilot shift height. Take-off, climb and combat ratings are not modeled
separately.

The propeller efficiency is a schedule η(J) over the advance ratio J = V/(n·D)
(`propellerEfficiencySchedule`), not a constant. The initial climb is thrust-limited
at sea level and the constant 0.85 over-predicted it by 7.7 % because the real
Rotol five-blade is nearer 0.76 at the low climbing advance ratio (J ≈ 0.62 at
90 m/s, 2,750 rpm). The schedule is the rising branch of a generic constant-speed
propeller efficiency curve (peak η = 0.85 at the design J ≈ 0.9, held above it —
the constant-speed governor holds the efficient J), shaped from the published NACA
propeller-efficiency charts (NACA TR 640 / TR 1040) and typical Rotol/Hamilton
constant-speed data; the exact Rotol five-blade chart is not in the public data
set, so this is a generic curve with stated assumptions:

| J | 0.00 | 0.25 | 0.45 | 0.62 | 0.78 | 0.90 | 2.00 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| η | 0.01 | 0.46 | 0.67 | 0.76 | 0.82 | 0.85 | 0.85 |

The schedule is blended smoothly into the static-thrust cap below 45 m/s, so the
take-off roll is dominated by the static-thrust cap. The schedule had already
brought the old +7.7 % climb error to +0.2 % before this pass; the new ratings
retain the schedule and give +1.2 %.

## Aero model

`tools/gen_spitfire_mk14_aero.py` writes `aero.csv`: CL(α), the physical polar
`CD0 + CL²/(π e AR)` with CD0 = 0.0215, e = 0.80, AR = 5.58, plus a separation
rise after CLmax 1.46, and a linear Cm with a −0.55/rad static margin.
**All coefficients are estimates**, not wind-tunnel data. The induced-drag term
is carried through the whole table; omitting it (the older Mk IX table put CD0
at α = 0) makes the model climb about 40 % too well, which is playbook lesson 9.

## Measured vs published

Measured with `SpitfireMk14DataTests` at 3,700 kg unless stated otherwise, using
`tools/gen_spitfire_mk14_aero.py`; the speeds use the same equilibrium solver as
the other data tests.

| Quantity | Published | Measured | Δ | Band |
| --- | --- | --- | --- | --- |
| Max level speed, sea level | 359 mph (Ministry of Supply, +18 lb) | 568.1 km/h | −1.7 % | ±3 % |
| Max level speed, 25,400 ft (7,742 m) | 446 mph (A&AEE JF319) | 699.2 km/h | −2.6 % | ±3 % |
| Max level speed, 20,000 ft (6,096 m) | ~410 mph (Supermarine) | 667.8 km/h | +1.2 % | ±3 % |
| Initial climb, sea level | 4,580 ft/min (Supermarine) | 4,634 ft/min | +1.2 % | ±5 % |
| Climb, 20,000 ft, 8,500 lb, radiator open | ~3,550 ft/min (Supermarine); 3,600 ft/min (JF319) | 3,631 ft/min | +2.3 % vs. Supermarine | ±5 % |
| Clean stall, 3,700 kg | ~94 mph (151 km/h) | 152.9 km/h (95 mph) | +1.1 % | ±5 % |
| Lift-limited turn, 280 km/h | not published | 15.4 s period | — | recorded, not a target |
| Golden trajectory hash | — | `0x00A461FEE8286451` | — | `MultiEngineTests` |

JF319 had the prototype RG5SM, so its figures are a cross-check, not an
exact Griffon 65 match. The production chart is for 8,500 lb with the .51
reduction gear. The clean stall comparison uses the secondary 94 mph
reference, not the uncorrected 87 mph ASI that A&AEE measured on RB141 at
8,490 lb. RAE TN Aero.1501 tested RB176 at +19 and +25 lb, so its points
are not the +18 lb sea-level target.

## Take-off

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft
spitfire-mk14 --start-location airfield` (Normandy, 3,700 kg):

```
[takeoff] lift-off at 341 m (41.6 m/s)
[takeoff] success at 626 m (21s, 55.0 m/s)
[takeoff] finish tick=5113 hash=F11290E35B735CA0
```

Baseline: 344 m / 41.8 m/s reported airborne, 630 m to 15 m, tick 5,127,
`0833A1F0B45AA9C3`. The track and power curve change the XIV trajectory and
therefore its hash; the Griffon still swings right. The September 1944 card
lists **590 yd (539.5 m) over 50 ft at 8,488 lb maximum weight**. Flap,
wind and runway conditions are not given on the card, and the sim run is
626 m to 15 m at 3,700 kg (8,157 lb); this is not a matched comparison.

## Known gaps

- No dimensional source was found for 0.20–0.25 m **tail-down**. AFDU RB179
  warns of slight clearance when the nose reaches the horizon, not in the
  parked attitude. A [parked RM795 side photo](https://commons.wikimedia.org/wiki/File:Spitfire_F.R_MK_XIV.jpg)
  shows a visible gap but is not a dimensional reference. The 3.18 m disc
  and parked stance are retained pending a measured reference. Outline IoU
  is unchanged (0.953 side / 0.964 top / 0.930 front); the cockpit check still
  reports 20 pre-existing defects (5 glazing, 3 frame, 9 floating, 3 skin).
- The aero table is an estimate; CLmax and e are not measured.
- The aircraft's `rotation: "ccw"` gives the right-hand swing, but the
  open-loop headless take-off still needs the full runway centreline correction
  a pilot applies; the torque take-off pilot lane covers the shared harness.
- The card's side view draws the low hood/cut-down spine but its photograph
  shows the early high-back XIV; the model follows the drawing (XIVe). The
  side mask erases the drawn extended main gear because the silhouette score
  renders the model gear-up, as for every other type.

## Sources

- US War Department FM 30-30 / Navy Department BUAER 3, Supplement Two
  (August 1944), sheet 199, "SPITFIRE XIV" recognition card — dimensions, plan
  and side silhouettes (public domain).
- [Aircraft Data Card No. 2, 28 September 1944](https://www.wwiiaircraftperformance.com/org/spitcom/mk14/spitmkXIV_Perf_Test_files/Spitfire_XIV_ADC.jpg):
  Griffon 65 ratings and 590 yd obstacle take-off.
- [Ministry of Supply, 20 July 1944](https://www.wwiiaircraftperformance.com/org/spitcom/mk14/spitmkXIV_Perf_Test_files/Speeds_Spitfire_XIV.jpg),
  +18 lb sea-level figure; [Supermarine, October 1944](https://www.wwiiaircraftperformance.com/org/spitcom/mk14/spitmkXIV_Perf_Test_files/spit14climb-level.jpg),
  production .51 reduction gear speed/climb traces.
- [A&AEE JF319](https://www.wwiiaircraftperformance.com/org/spitcom/mk14/spitmkXIVJF319_Perf.html),
  §2.2 (10 ft 5 in five-blade Rotol), Tables I–II (climb and speed);
  [RAE TN Aero.1501](https://www.wwiiaircraftperformance.com/org/p-51/rae1501.html),
  §5.3 (RB176 boost and surface-finish trials); [AFDU RB179](https://www.wwiiaircraftperformance.com/org/spitcom/mk14/spitmkXIV_AFDU_Tactical_Trials.html),
  §7 (take-off swing and clearance).
- Wikipedia, *Supermarine Spitfire (Griffon-powered variants)* — 9.96 m length,
  11.23 m span, 22.49 m², 2,984 kg empty, 3,594 kg gross, 3,810 kg max,
  2,050 hp at 8,000 ft, five-blade Jablo-Rotol; 446 mph at 25,400 ft.

## Weapons

| Gun | Number | Ammo | Rate | Muzzle velocity | Muzzle station (sim body) | Damage |
| --- | --- | --- | --- | --- | --- | --- |
| 20 mm Hispano Mk II | 2 | 120 rpg | 600 rpm (synchronised estimate) | 860 m/s | x +2.62 m, y ±2.30 m, z +0.10 m | 10 |
| .50 M2 Browning | 2 | 250 rpg | 800 rpm | 880 m/s | x +2.26 m, y ±1.15 m, z +0.22 m | 4 |

The E wing puts the 20 mm in the outer bay and the .50 M2 in the inner bay; the
card's plan draws the cannon barrels about 0.3 m ahead of the leading edge at
|x| 2.3 m, which the model's barrels match. The 600 rpm figure is the
synchronised estimate; the unsynchronised Hispano Mk II fired 700–750 rpm. The
muzzle positions are taken from the model (leading-edge stations) and are
presentation/sim spawn points, not ballistic measurements. The damage values
keep the shared scale (Hispano 10, .50 M2 4).

A single 500 lb British MC bomb on the centre-section carrier is available as
`loadouts.json` (`1x500lb`); the XIVe's 2 × 250 lb wing stations are not offered
because no British 250 lb store exists in the shared library. No rockets.

## Cockpit (column 7, tier A)

Separate hero GLB `model/spitfire-mk14_cockpit.glb`: **242,179 triangles**, one
embedded 2048² instrument atlas, 11.3 MB. It is the accepted Spitfire IX hero
cockpit (seat, harness, column, pedals, quadrant, trim, blind-flying panel,
sidewall structure, baked contact AO) with the XIVe changes:

- **Gyro Gunsight Mk II** — the deeper sight body, range drum and rectangular
  collimated reflector from the Tempest V cockpit, replacing the IX's Mk II
  reflector sight; the reticle is angular and clipped by the physical aperture.
- **Clear-view hood** — the wider, longer XIVe hood from the exterior builder's
  `canopy_profile`/`canopy_ring` on the cut-down spine (sill z 0.665), with the
  same round-2 alloy bow, seal, slide track, Perspex quarter panes and armoured
  windscreen as the IX.
- **Panel** — the Griffon placards and 500 mph ASI / 96 imp gal fuel dial from
  `spitfire_mk14_dial_atlas.py`; the live needles bind to the existing
  telemetry (IAS, altitude, climb, true heading, turn, slip proxy, RPM, boost,
  coolant, oil, fuel). Oil/fuel pressure, brakes and oxygen are INOP.
- The 2D overlay is off while the hero cockpit is active (`AircraftVisual`),
  and the legacy `CockpitInterior`/`Canopy` stay for exterior LODs.

This is the round-2 geometry/material level match, not the photoreal
texture/AO/wear pass; the atlas is the shared 2K dial artwork with the
Griffon labels. The cockpit GLB is instantiated only in cockpit view. The
pilot-eye capture is `docs/media/aircraft/spitfire-mk14-cockpit.jpg`; the
matched `--telemetry` frame-time comparison against the legacy cockpit
(`tools/check_render_perf.py --max-regression-pct 20`) is **not** run in this
pass and remains a follow-up for the spec 0016 photoreal pass.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `470.8 km/h`) | `max|p| = 0.0376 °/s`, `max|phi| = 0.480°`, `max|beta| = 0.020°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `500.2 km/h`) | Dutch roll `ζ_d = 0.217` (`ζ_d·ω_nd = 1.256 rad/s`), short period `ζ_sp = 0.439` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 1.06°`, `p_p2p = 0.44 °/s`, `q_p2p = 0.04 °/s` (`4.0G`: `|β_max| = 1.06°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `65.9 / 66.7 / 56.1 / 44.8 °/s` (`700 km/h` = `44.8 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.3°` (`13.7°` vs `16.0°` stall), `1G/3G` pre-stall `|p| = 1.6/8.1 °/s`, spin `max|r| = 22.2 °/s`, recovery loss `42.4 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.011 m`, rollout `Δhdg = 1.60°`, flap+gear `maxUpVz = 1.63 m/s`, takeoff `646 m` (`tick 5197`, hash `C6986A1A3EB37E98`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
