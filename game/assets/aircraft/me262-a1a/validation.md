# Messerschmitt Me 262 A-1a — validation

**Status:** tier A airframe with **column 7 (hero cockpit) deferred**; the model
ships with a fallback cockpit tub and the per-id eye in `Main.cs`. Two Junkers
Jumo 004B-1 turbojets, 8.8 kN static each. Sources and licences are recorded in
[`docs/art/aircraft-references.md`](../../../docs/art/aircraft-references.md)
and [`docs/assets-and-licensing.md`](../../../docs/assets-and-licensing.md).

## 1. Drawing, licence and geometry

* **Drawing:** *U.S. Army-Navy Journal of Recognition*, September–December 1944,
  page 11, "ME-262" panel (U.S. War and Navy Departments, Bureau of
  Aeronautics), **public domain** (17 U.S.C. § 105). Committed as a 300 dpi page
  crop with a sibling `.LICENSE`; the plan is a symmetric solid silhouette and
  the side a level gear-up elevation. No public-domain exception is needed.
* **Masks:** flood fills of the drawing's own solid ink; no typed
  `silhouette_polygon`, no variant band. Per-view `close_px` (side 10, top 8)
  seals the white wing/canopy detail lines; `fill_holes` fills the enclosed
  panel lines; the only clean op erases the top plan's tail cone from the side
  crop (50 × 30 px = 0.35 × 0.21 m at 141 px/m). The plan is de-rotated +1.1°
  to remove the drawing's slight port/starboard skew. Proof images:
  `build/blueprint/me262-a1a/me262-a1a-mask-on-source-{side,top}.png`.
* **IoU (honest masks):** side **0.936** (outline mean 3.2 cm, p95 16 cm), top
  **0.932** (10.8 cm, p95 22 cm). Both gate views pass 0.93.
* **Dimensions (published).** Span 12.51–12.65 m (the 1944 sheet prints 40 ft
  3 in = 12.27 m; the model uses the published 12.60 m), length 10.60 m,
  height 3.83 m to the fin top on the tricycle gear, wing area 21.7 m², empty
  3,795 kg, normal loaded 6,473 kg, maximum 7,130 kg.
* **Airframe.** Triangular-section ("shark") fuselage: flat wide bottom at
  0.42 of the depth, superellipse exponents 2.55 upper / 3.10 lower; width
  1.56 m over the wing (half-width windowed 1.0–6.0 m and 8.0–10.6 m), depth
  1.36 m. A-1a production wing with the straighter inner leading edge and the
  drawn outer leading-edge sweep (measured 19–20° between |x| 3.0 and 6.3 m,
  the brief's 18.5°); root chord ~2.4 m, tip chord ~1.4 m. Two Jumo 004B
  nacelles on ±2.00 m axes, intake bullet (Riedel starter cone) and exhaust
  cone with the variable-nozzle bullet. Tailplane ±2.36 m set high on the fin
  root (z +0.40 m); fin top z +1.81 m with the horn-balanced rudder. LOD0
  26,176 triangles, GLB 3.76 MB, 4K albedo 2.0 MB + 2K AO 1.0 MB.

## 2. Model frame, gear and take-off stance

The model origin is the real CoG at a stated **26.5 % MAC** (s 3.85 m; the
exposed root LE is s 2.59 m and the taper gives MAC 1.90 m). The published
3.83 m height puts the ground 2.015 m below the origin; all three wheel bottoms
sit on that line. Tier-A contract nodes (`Canopy`, `CockpitInterior`) exist;
the cockpit is the simple fallback tub because column 7 is deferred.

| Leg | Body x (m) | y (m) | z down (m) | spring N/m | braked |
| --- | ---: | ---: | ---: | ---: | --- |
| Main L/R | −0.95 | ±1.80 | 2.015 | 420 000 | yes |
| Nose (steerable, unbraked) | +2.50 | 0.0 | 2.015 | 200 000 | no |

`GearSupportTests` and the levelled tricycle stance are covered by the shared
gear checks; the visual wheels sit on the same contacts.

## 3. Weights

| State | Mass | Use |
| --- | ---: | --- |
| Empty | 3,795 kg | published |
| Internal fuel + ammunition/equipment | 2,678 kg | estimate (the A-1a's 2,400 L class fuel load plus the gun pack) |
| Shipped sim mass | 6,473 kg | normal loaded |
| Maximum take-off | 7,130 kg | published |
| Clean speed/ceiling test mass | 6,473 kg | stated normal load |
| Climb test mass | 6,473 kg | the published 20 m/s is at the normal loaded mass; the 7,130 kg climb is lower (17.9 m/s in the model) |

## 4. Measured vs published

Measured from the data model with `tools/gen_me262_aero.py` coefficients
(`CD0 = 0.017`, `e = 0.80`, `CLmax ≈ 1.46`, all estimates) using the
two-parameter S3 jet thrust at full rpm. `Me262DataTests` regression-locks these
bands.

| Quantity | Condition (mass) | Published | Measured | Δ | Gate |
| --- | --- | ---: | ---: | ---: | --- |
| Max level speed | sea level, 6,473 kg | 830 km/h | **830.0 km/h** | 0.0 % | ±3 % ✅ |
| Max level speed | 6,000 m, 6,473 kg | 870 km/h | **860.4 km/h** | −1.1 % | ±3 % ✅ |
| Initial climb | sea level, 140 m/s, 6,473 kg | 20 m/s | **20.1 m/s** | +0.5 % | ±5 % ✅ |
| Service ceiling | 0.5 m/s climb, 6,473 kg | 11,450 m | **11,436 m** | −0.1 % | ±5 % ✅ |
| Clean stall | sea level, 6,473 kg | ~200 km/h (clean) | **205.9 km/h** | +3.0 % | ±5 % ✅ |
| Lift-limited turn | sea level, 270 km/h, 6,473 kg | (28 s, War Thunder) | 27.1 s | — | noted |

The published ~175 km/h is the flaps-down landing/touchdown speed (Pilot's
Notes: approach 260 km/h, landing 165–185 km/h); the clean stall is a few
percent higher, which is what the model gives. The 28 s turn is a game figure;
the model's lift-limited turn at 270 km/h is 27.1 s and is reported, not gated.

## 5. Jet model comparison (S3)

The Ar 234 left a **single-exponent** lapse (`σ^k`, k = 0.70): it fitted the
6,000 m speed (−0.1 %) and the sea-level climb (+3.9 %) but over-predicted the
0.5 m/s ceiling by ~1,650 m. This pass adds a second per-engine data parameter,
`jetThrustAltitudeCurvature` c:

```
exponent = k + c·(1 − σ);   T = T_static·(rpm/max)²·σ^exponent·max(0, 1 − slope·M)
```

`c = 0` is the pre-parameter single-exponent model and is **byte-identical**:
the Ar 234 B-2 take-off hash is **311F34BFFDD72841** before and after this
change (re-run `--takeoff-test --aircraft ar234-b2`; the same tick 10,842 and
1,302 m). The default also keeps `JetEngineTests` unchanged.

The Me 262 fit uses `k = 0.375`, `c = 0.75`, `jetRamThrustSlope = 0.444`, and
`CD0 = 0.017`. The effective exponent is 0.72 at 6 km and ~0.97 near the
tropopause, so the curve matches the sea-level/6 km speed and the ceiling at
once. The IL-2 museum's installed-thrust table (810 / 530 / 385 kgf at
0 / 6 / 9 km, i.e. 0.654 at 6 km and 0.475 at 9 km) is a secondary cross-check:
the model's σ^0.722 = 0.644 at 6 km is −1.5 % and σ^0.84 = 0.443 at 9 km is
−6.7 % (the model is a little more pessimistic at 9 km, which is what closes
the ceiling). The linear ram slope 0.444 is still first-order; a second-order
ram curve remains a follow-up.

| Altitude | Single exponent (k = 0.70, c = 0) | Two-parameter fit (0.375 / 0.75) | Published |
| --- | ---: | ---: | ---: |
| Sea level | 830 km/h | 830 km/h | **830** |
| 6,000 m | 854 km/h | 860 km/h | **870** |
| 9,000 m | — | 815 km/h | (RAE curve) |
| 0.5 m/s ceiling | ~12,950 m | 11,436 m | **11,450** |

The **RAE Farnborough Technical Note Aero 2355** (October 1945) flight-test
curves are lower than the standard figures (about 510 mph at sea level, 540 mph
at 20,000 ft, ~3,100 ft/min initial climb and a climb ceiling near 20,000 ft);
that aircraft/engine condition is not the standard 20 m/s / 11,450 m rating.
The standard figures (USAAF Pilot's Handbook / original Messerschmitt data,
Deutsches Museum 500071, IL-2 museum) are used for the gates and the RAE
discrepancy is recorded rather than averaged away.

## 6. Take-off

`--takeoff-test --aircraft me262-a1a --start-location airfield`, tricycle
harness, 6,473 kg, rotate 52 m/s, 14° target pitch, take-off flaps 0.4:

| Event | Distance | Speed | Time |
| --- | ---: | ---: | ---: |
| Lift-off | 749 m | 55.3 m/s (199 km/h) | ~33 s |
| 15 m AGL | **1,306 m** | 69.6 m/s | 43 s |

Finish tick 10,357, state hash `DC3B9A2939A8E814`, max bank 7.09°, heading
error 3.06°. The **Pilot's Notes on Me 262** (Flugkapitän Wendel, A.I.2(g),
25 May 1945) give the lift-off speed as 190–200 km/h at 6,700 kg — the model's
199 km/h matches. The commonly quoted **~1,000 m** is the ground run; the
model's ground run is 749 m (−25 %), while the **15 m** distance is 1,306 m
against the ~1,300 m run-to-50-ft class of figure (+0.5 %). The short ground
run is reported as a known gap: the shared harness starts at 50 % throttle and
the fixed-tick model cannot reproduce the pilot's 8,500 rpm brake run-up, yet
the jet still accelerates off the ground sooner than the period grass-field
run; the 15 m gate is the comparable figure and passes.

## 7. One-engine-out

`Me262DataTests.OneEngineOut_RemainsFiniteWithBoundedDrift`: one Jumo 004
failed and feathered at 2,000 m / 140 m/s with a −0.12 rudder trim stays
finite and within a 1,200 m altitude band for 20 s, heading within ±90°. The
Me 262's asymmetric handling was notorious; the model shows the expected yaw
and sink, and the test records bounded behaviour rather than a hard target.

## 8. Weapons and loadout

Four MK 108 30 mm cannon in the nose (100 / 100 / 80 / 80 rounds; muzzles from
the model) and the 24 R4M "Orkan" rockets of the chosen airframe's Rüstsatz 7
as an S5 loadout. See `loadouts.json` and the W2-07 notes; the R4M store is
added to `game/assets/stores/stores.json`.

## 9. Sources and known gaps

* **Speed / ceiling / climb / weights:** [Wikipedia, *Messerschmitt Me 262*,
  Specifications (A-1a)](https://en.wikipedia.org/wiki/Messerschmitt_Me_262),
  citing *Quest for Performance* and the ME-262 A-1 Pilot's Handbook (T-2, Wright
  Field); [Deutsches Museum, 500071](https://digital.deutsches-museum.de/de/digital-catalogue/collection-object/73736)
  (870 km/h at 6,000 m, 12,000 m ceiling, 6,100 kg, 12.56 m span, 10.60 m);
  [Aerospaceweb](http://aerospaceweb.org/aircraft/fighter/me262/) (870 km/h at
  6,000 m, 825 km/h at sea level, 11,450 m, 20 m/s).
* **Pilot's Notes:** Flugkapitän Wendel, *Pilots Notes on Me 262*, A.I.2(g)
  Report No. 2357, 25 May 1945 (lift-off 190–200 km/h at 6,700 kg; 200–220 at
  7,100 kg; approach 260 km/h; landing 165–185 km/h).
* **RAE flight test:** F. Smith and J. Brotherton, *Note on the performance in
  flight of the German jet-propelled aircraft Messerschmitt 262, Heinkel 162
  and Arado 234*, RAE Technical Note Aero 2355, October 1945 (lower
  speed/climb curves, recorded above).
* **Engine cross-check:** [IL-2 Sturmovik museum, Me 262 A](https://il2sturmovik.com/museum/fighters/me-262/)
  (Jumo 004B-1 810 / 530 / 385 kgf at 0 / 6 / 9 km; 20 / 11 / 5.5 m/s climb) —
  a simulator's engine table, used only as a secondary check.
* **Estimates:** `CD0`, `e`, `CLmax`, the static margin, the inertias and the
  ram slope are estimates shaped to the anchors and marked as such above.
* **Gaps:** the ground run is 25 % shorter than the commonly quoted 1,000 m
  (the 15 m figure is +0.5 %); the turn is reported, not gated; the ram curve
  is still first-order; the ceiling is a 0.5 m/s definition. Column 7 (hero
  cockpit) is open by the brief.
