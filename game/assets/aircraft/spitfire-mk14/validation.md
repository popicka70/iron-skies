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
nose-up. The spinner centre is 1.65 m above the wheel bottoms and the 1.59 m
propeller tip clears them by 0.06 m; the canopy sill is 0.055 m below the eye
and the hood top 0.275 m above it.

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
| Engine | Rolls-Royce Griffon 65, two-speed two-stage, 2,050 hp at 8,000 ft | published Griffon 61/65 rating (2,035 hp at 7,000 ft, 1,820 hp at 21,000 ft) |
| Take-off / climb rating | 2,750 rpm, +18 lb boost | Spitfire XIV pilot's notes |
| Propeller | 5-blade Jablo-Rotol, 3.18 m; **counter-clockwise from behind** | Griffon rotation is opposite the Merlin; the model declares `rotation: "ccw"` and swings right on take-off |
| Fuel | 96 imp gal internal (plus 30/90 gal slipper tanks) | published XIV |

The sim models the Griffon 65's **two-speed two-stage** supercharger as two gears
(`superchargerGears`): the **MS** gear holds 2,035 hp to 7,000 ft (2,134 m) and
the **FS** gear holds 1,820 hp to 22,000 ft (6,700 m, the A&AEE full-throttle
height), each decaying as (σ/σ_FTH)^n above its full-throttle height (n = 1 MS,
n = 0.4 FS — the two-stage second stage keeps boosting well above the nominal
full-throttle height, so the FS decay is gentle). The automatic gear change is at
the crossover where the FS gear gives more power (≈ 10,600 ft, in the A&AEE
8,000–10,000 ft band), with a short linear blend. There is still no separate
take-off, climb and combat rating.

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
take-off roll (below ~85 m/s, thrust-capped) is unchanged. It brings the initial
climb to +0.2 % (was +7.7 %) while leaving the 25,400 ft and 20,000 ft speeds
unchanged (both at J > 0.9, where η = 0.85).

## Aero model

`tools/gen_spitfire_mk14_aero.py` writes `aero.csv`: CL(α), the physical polar
`CD0 + CL²/(π e AR)` with CD0 = 0.0215, e = 0.80, AR = 5.58, plus a separation
rise after CLmax 1.46, and a linear Cm with a −0.55/rad static margin.
**All coefficients are estimates**, not wind-tunnel data. The induced-drag term
is carried through the whole table; omitting it (the older Mk IX table put CD0
at α = 0) makes the model climb about 40 % too well, which is playbook lesson 9.

## Measured vs published

Measured with `SpitfireMk14DataTests` at 3,700 kg (the sim's loaded mass) and
`tools/gen_spitfire_mk14_aero.py`; the speeds use the same equilibrium solver as
the other data tests.

| Quantity | Published | Measured | Δ | Band |
| --- | --- | --- | --- | --- |
| Max level speed, sea level | 574.5 km/h (357 mph) | 566.7 km/h | −1.4 % | ±3 % |
| Max level speed, 25,400 ft (7,742 m) | 717.8 km/h (446 mph) | 702.7 km/h | −2.1 % | ±3 % |
| Speed at 20,000 ft (6,096 m) | ~660 km/h (410 mph) | 672.8 km/h | +1.9 % | reported |
| Initial climb, sea level | 4,580 ft/min (23.3 m/s) | 4,588 ft/min | +0.2 % | ±5 % (was +7.7 % with constant η = 0.85; η(J) schedule) |
| Climb at 6,000 m | not separately published | 4,169 ft/min | — | regression band 3,000–5,000 |
| Clean stall, 3,700 kg | ~94 mph (151 km/h) | 152.9 km/h (95 mph) | +1.1 % | ±5 % |
| Lift-limited turn, 280 km/h | not published | 15.4 s period | — | recorded, not a target |
| Golden trajectory hash | — | `0x399BB9A2FA29D0C8` | — | `MultiEngineTests` |

The published 446 mph (718 km/h) is the F XIV prototype figure (JF 319); the
production F XIV is often quoted at 439–448 mph. The 357 mph sea-level figure
is the standard +18 lb case, not the 1945 +25 lb / 150-octane 400 mph case.

## Take-off

`godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft
spitfire-mk14`:

```
[takeoff] success at 659 m (21s, 57.2 m/s)
[takeoff] finish tick=5228 hash=57512F982B4D1463
```

The Griffon turns opposite to the Merlin and the run drifts to the **right**
(east 700 → 747 m over 21 s), the expected swing direction. No published
run-to-50-ft figure matched to 3,700 kg was found; the 659 m is reported, not
claimed against a specific published distance. The run includes a brief
wheel/ground bounce at 12–15 s as the tail comes up; the aircraft then climbs
away normally. The default Spitfire Mk IX golden remains 686 m (634 m on the
torque-pilot lane's branch, which this branch does not touch).

## Known gaps

- The two-speed two-stage supercharger is modelled as two gears (MS 2,035 hp at
  7,000 ft, FS 1,820 hp at 22,000 ft) with a computed crossover; the 20,000 ft
  speed is now +1.9 % (was +3.0 %) and the 25,400 ft speed −2.1 % (was
  −0.9 %), both within ±3 %.
- The propeller efficiency is now a schedule η(J) (rising to the 0.85 peak at the
  design J ≈ 0.9, held above it), which brings the initial climb inside ±5 %
  (+0.2 %) while leaving the 25,400 ft and 20,000 ft speeds unchanged. The same
  constant-η compromise is still recorded for the Mk IX and Tempest (not yet
  migrated to a schedule).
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
- Rolls-Royce Griffon 61/65 ratings: 2,035 hp at 7,000 ft, 1,820 hp at
  21,000 ft (published engine data sheets and Griffon articles).
- Wikipedia, *Supermarine Spitfire (Griffon-powered variants)* — 9.96 m length,
  11.23 m span, 22.49 m², 2,984 kg empty, 3,594 kg gross, 3,810 kg max,
  2,050 hp at 8,000 ft, five-blade Jablo-Rotol; 446 mph at 25,400 ft.
- Spitfire XIV performance summary (JF 319): 446 mph at 25,400 ft in FS gear,
  best climb 175 mph ASI to 22,000 ft decreasing 3 mph/1,000 ft; 1,000 ft/min
  at 38,900 ft.
- Published XIV summaries: initial climb 4,580 ft/min; time to 20,000 ft
  "just over five minutes"; service ceiling 43,000–44,500 ft; sea level
  357 mph; armament 2 × 20 mm + 2 × .50 with 120/250 rpg.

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
