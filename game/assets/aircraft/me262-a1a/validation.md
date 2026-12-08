# Messerschmitt Me 262 A-1a — validation

**Status:** tier A airframe with **column 7 (hero cockpit) deferred**; the model
ships with a fallback cockpit tub and the per-id eye in `Main.cs`. Two Junkers
Jumo 004B-1 turbojets, 8.8 kN static each. Sources and licences are recorded in
[`docs/art/aircraft-references.md`](../../../docs/art/aircraft-references.md)
and [`docs/assets-and-licensing.md`](../../../docs/assets-and-licensing.md).

## 1. Drawing, licence and geometry

* **Drawing (rework round 1):** the Voytek S three-view, *Messerschmitt Me 262
  Schwalbe 3D drawing* (Wikimedia Commons, 2006), **CC BY-SA 3.0 recorded
  exception** (the bundle ships CC BY-SA 4.0): committed as a 5600 x 3960
  2-colour raster with a sibling `.LICENSE`. The previous U.S. Army-Navy
  *Journal of Recognition* (1944) panel is public domain but a crude wartime
  sketch - measured on its own flood-filled mask its outer wing leading edge
  sweeps 0.92 m over 3.4 m (15 deg) against the published 18.5 deg, with short
  nacelles and a rectangular tailplane - and the model built from it read as a
  straight-winged plank. No usable public-domain dimensioned three-view of the
  production A-1a exists (the 1945 Polish recognition card prints 12.27 m span
  / 10.87 m length; the 1946 USAAF pilot's handbook has no GA drawing; the T-2
  *Evaluation of the Me-262* F-TR-1133-ND, ADA800524, is not retrievable from
  DTIC; German Flugzeug-Handbuch drawings are not PD in the US). The full
  search and the licence reasoning are in `docs/art/aircraft-references.md`.
* **Masks:** flood fills of the drawing's own closed outlines; no typed
  `silhouette_polygon`, no variant band. Three documented clean sources erase
  only the neighbouring views' ink from each crop, the drawn extended nose and
  main gear below the belly (gear-up score, lesson 49), the under-fuselage
  pitot stub, the canopy-to-fin aerial wire (which otherwise seals the spine
  triangle) and ink the canopy glazing interior (lesson 3). Proof images:
  `build/blueprint/me262-a1a/me262-a1a-mask-on-source-{side,top,front}.png`.
* **IoU (honest masks):** side **0.968** (outline mean 2.1 cm, p95 8.0 cm),
  top **0.974** (4.9 cm, p95 11.0 cm); front 0.677 reported only (the front
  view draws the extended gear, which the score renders gear-up). Both gate
  views pass 0.93. Before this rework: 0.936 / 0.932 against the sketch.
* **Dimensions measured on the drawing.** Outer-panel leading-edge sweep
  **19.0 deg** outboard and ~12 deg inboard (published 18.5 = 18 deg 35'),
  trailing edge 3.8 deg (nearly straight: 5.34 m at the nacelle station to
  5.66 m at the tip), root chord
  2.57 m, tip chord 0.96 m, drawn planform area 22.1 m² (+2 % on the published
  21.7 m²), dihedral 5.75 deg (5 deg 45'); nacelle 3.97 m long (s 2.14-6.11)
  with the intake lip **1.55 m ahead** of the wing leading edge; horizontal
  tail 3.82 m span against the published 3.75 m (12 ft 3-3/4 in). The published
  scale set: span 12.60 m (12.51-12.65), length 10.60 m, height 3.83 m, wing
  area 21.7 m², root chord 2.54 m (8 ft 4 in), tip chord 0.855 m (2 ft 9-3/4
  in), fuselage maximum width 1.68 m (5 ft 6 in), main wheel track 2.32 m
  (Spurweite; the drawing's front view measures ~2.6 m).
* **Airframe (part bounding boxes printed by `ME262_BOUNDS=1`).**
  - Fuselage: `-0.853..0.853 / -6.700..3.830 / -0.850..0.745` = 1.71 m wide
    (published 1.68; the drawn 1.96 m at s 3 is the wing-root fairing, modelled
    by the wing), depth 1.60 m; triangular "shark" section with the flat wide
    bottom at 0.42 of the depth (superellipse exponents 2.55 upper / 3.10
    lower).
  - Wing: `-6.300..6.300 / -1.819..0.920 / -0.818..-0.053` = 12.60 m span,
    root chord 2.57 m at the drawing's root station, tip chord 0.96 m, outer
    panel leading edge 19.0 deg, inner panel (root fairing to the nacelle)
    ~12 deg - the A-1a's extended inner leading edge, i.e. the brief's
    "inboard straighter section"; NACA 00011 root / 00009 tip thickness
    (0.11 / 0.09), 5.75 deg dihedral.
  - Tailplane: `-1.910..1.910 / -6.350..-4.970 / 0.418..0.542` = 3.82 m span,
    1.38 m root chord, rounded tips, at z +0.48 (high on the fin root).
  - Fin: `-0.208..0.208 / -6.690..-4.380 / 0.137..1.810` = 2.31 m chord at the
    base, top z +1.81 (3.825 m above the ground); rudder with the horn balance.
  - Nacelle L: `-2.700..-1.820 / -2.260..1.710 / -1.444..-0.446` = 0.88 m
    wide, 3.97 m long, axis |x| 2.26, centre z -0.945; Riedel starter intake
    bullet and exhaust cone with the variable-nozzle bullet.
  - Canopy: `-0.314..0.314 / -1.010..0.490 / 0.535..0.852` = 0.63 m wide,
    1.50 m long, apex z +0.85.
  - Nose gun-bay fairing 0.44 x 0.74 x 0.24 m under the nose (the drawing's
    rectangular panel) with the four ejection chutes.
* **LOD0** 26,148 triangles, GLB **3.49 MB**, 45 meshes, 4K albedo (4096²,
  non-black 0.701) + 2K AO; LOD1/LOD2 0.38/0.18 MB; 951 px impostor (880 px
  aircraft). Package directory 9.4 MB including the Godot-extracted copies.

## 2. Model frame, gear and take-off stance

The model origin is the CoG station s 3.85 m, kept from the accepted
flight-model data (the gear contacts and the validated take-off are defined in
that frame). On the new planform that station is **15 % MAC** (MAC 1.89 m with
its leading edge at s 3.57 m, from root chord 2.57 / tip 0.96 / 19 deg sweep),
not the 26.5 % of the old, too-slender planform; the earlier 26.5 % note was
for a MAC that the accurate drawing does not support. The origin was not moved
because the FDM, gear contacts and take-off are accepted with this frame.
The published 3.83 m height puts the ground at z -2.015; all three wheel
bottoms sit on that line (`GROUND_Z = -2.015`).

Tier-A contract nodes (`Canopy`, `CockpitInterior`) exist; the cockpit is the
simple fallback panel/coaming + tub because column 7 is deferred. The per-id
cockpit eye in `Main.cs` is `(0.55, 0.76)` - 0.55 m aft of the origin and at
z +0.76, i.e. 0.09 m under the drawn canopy top and above the panel top - after
the vertical frame moved (the old +0.55 eye sat inside the new canopy's front
glass and showed it as a dark slab).

| Leg | Body x (m) | y (m) | z down (m) | spring N/m | braked |
| --- | ---: | ---: | ---: | ---: | --- |
| Main L/R | -0.63 | ±1.16 | 2.015 | 420 000 | yes |
| Nose (steerable, unbraked) | +3.30 | 0.0 | 2.015 | 200 000 | no |

The model uses the requested 2.32 m *Spurweite*. The nearest verified published
dimension is **7 ft 9 in (2.36 m)** in Kenneth A. Merrick,
[*Messerschmitt Me 262 Described, Part 1*](https://www.cuttersguide.com/pdf/ww2/KTP%20-%20Messerschmitt%20Me262%20Part%201.pdf#page=24)
(Kookaburra, 1972, p. 21), 42 mm wider than the model. The printed table
does not substantiate 2.32 m exactly. The accepted side drawing locates the
main and nose axles 4.48 and 0.55 m aft of the nose.
The contacts and all three visual LODs share those stations. The main legs
hinge inward; in the reimported [gallery front view](../../../../docs/media/aircraft/snapshots/me262-a1a/front.jpg)
the tyres are visibly inboard of the nacelles. Side and quarter views show the
forward-raked nose leg and the mains attached at the wing roots.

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

`--takeoff-test --aircraft me262-a1a --start-location airfield`, Normandy,
6,473 kg, calm, 54 m runway elevation:

| Setup | First reported airborne | 15 m AGL | State hash |
| --- | --- | --- | --- |
| 3.60 m track, original rotation | 749 m / 55.3 m/s (hop) | 1,306 m / 69.6 m/s | `DC3B9A2939A8E814` |
| 2.32 m track only | 927 m / 61.4 m/s (hop) | 1,311 m | `80E5BA3F8739D166` |
| 2.32 m, corrected axle stations and rotation | **747 m / 54.8 m/s (197 km/h)** | **983 m / 60.0 m/s** | `0C67CA521E2FE7AB` |

The trace showed recontact after both original readouts. Applying the same
one-second airborne criterion to their traces puts sustained departure at
about 66.2 m/s in both cases; track width did not meaningfully change it.
The older pitch-rate target unloaded the elevator before the mains unloaded.
The shorter main-axle moment arm and opt-in pitch-error feedback retain
rotation authority; the FDM also estimates flap lift and elevator strength
for this airframe. The jet thrust and clean speed, climb, ceiling and stall
bands are unchanged. The final run reached 15 m at tick 9,208 (38 s), max bank
2.88°, heading error 1.46°.

[Wendel, *Pilot's Notes on Me 262*](https://www.aviatorsdatabase.com/wp-content/uploads/2013/07/ME262WendeL.pdf)
(A.I.2(g) Report 2357, 25 May 1945, §2) gives 190–200 km/h IAS at 6,700 kg and
an 8,500 rpm brake run-up. The sim uses 20° flap (July 1946 USAAF handbook),
a 50 m/s rotation threshold and 14° target pitch. The model's low-altitude
speed falls in the historical band, but the load/run-up differ. Merrick p. 21
lists **1,093 yd (999 m) to clear 50 ft** for the A-1a, with no specific
loading, flap, wind or runway conditions for that figure. The sim's 983 m
to 15 m is about 1.6% shorter, but is not a matched distance comparison.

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
* **Shape sources:** Voytek S, *Messerschmitt Me 262 Schwalbe 3D drawing*
  (Wikimedia Commons, 2006, CC BY-SA 3.0); W. Radinger & W. Schick, *Me 262*
  (1996) for the 18.5 deg outer-panel sweep and the V6-onward swept inner
  leading edge; Kookaburra Technical Publications, *Messerschmitt Me 262
  Described, Part 1* (1972) for the published dimensions table (root/tip chord,
  tailplane span, fuselage width, dihedral, wheel track).
* **Estimates:** `CD0`, `e`, `CLmax`, the static margin, the inertias and the
  ram slope are estimates shaped to the anchors and marked as such above.
* **Gaps:** no matched historical run or 50 ft distance is established
  for the take-off conditions in section 6; the turn is reported, not gated;
  the ram curve is still first-order; the ceiling is a 0.5 m/s
  definition; the drawing's side view draws the tailplane as a planform oval
  at the fin root, so ~0.3 m² of the side mask (the oval band) has no
  counterpart in a true side silhouette and shows as red in the overlay; the
  drawn front view's extended gear is likewise not scored. Column 7 (hero
  cockpit) is open by the brief.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `683.9 km/h`) | `max|p| = 0.0000 °/s`, `max|phi| = 0.000°`, `max|beta| = 0.000°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `726.6 km/h`) | Dutch roll `ζ_d = 0.233` (`ζ_d·ω_nd = 1.014 rad/s`), short period `ζ_sp = 0.450` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.15°`, `p_p2p = 0.44 °/s`, `q_p2p = 0.06 °/s` (`4.0G`: `|β_max| = 0.19°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `29.0 / 42.1 / 49.0 / 49.2 °/s` (`700 km/h` = `49.2 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `1.6°` (`13.4°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 0.7/0.0 °/s`, spin `max|r| = 16.7 °/s`, recovery loss `180.2 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.00°`, flap+gear `maxUpVz = 2.88 m/s`, takeoff `1035 m` (`tick 9404`, hash `469BC5FC29A07E63`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
