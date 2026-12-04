# Lockheed P-38J-25-LO Lightning — validation

**Status:** tier A exterior, FDM and weapons; **column 7 (hero cockpit) deferred**.
The model ships with the fallback cockpit tub/panel and the per-id eye in
`Main.cs`, like the Me 262. Two Allison V-1710-89/91 with turbo-superchargers,
counter-rotating. Sources and licences are recorded in
[`docs/art/aircraft-references.md`](../../../docs/art/aircraft-references.md)
and [`docs/assets-and-licensing.md`](../../../docs/assets-and-licensing.md).

## 1. Drawing, licence and measured geometry

* **Drawing:** the MLWatts P-38F three-view (Wikimedia Commons, 2012, **CC0
  1.0**), rasterised at 300 dpi (5303 × 3321) and committed with a sibling
  `.LICENSE`; **public-domain** AN 01-75FF-2 page 2 P-38L general arrangement
  committed beside it as the variant/dimension cross-check. The P-38J-25 is
  externally the L airframe (the L added aileron boost and a landing light; the
  J-25 introduced the dive-recovery flaps, modelled as separate surfaces). The
  J deltas from the F drawing are the **deep chin intercooler/radiator intakes**
  (0.27 m deeper under the nose over s 0.55–2.25), the larger boom
  radiator/oil-cooler scoops and the dive flaps. No CC BY-SA drawing is traced.
* **Masks:** flood fills of the drawing's own lines; no typed
  `silhouette_polygon`. The plan is a clean CC0 vector, but it draws an
  *enclosed* open bay between the booms behind the wing (bounded by the wing,
  booms and tailplane, crossed by two construction lines); the flood fill
  correctly counts the enclosed pockets as aircraft, so two documented
  `views.top.mask_erase_m` boxes (4.77 × 1.10 m and 4.77 × 1.50 m) remove only
  that open bay on each side of the central-nacelle tail. The erases are a new
  extractor key (`mask_erase_m`); the neighbouring views are erased with clean
  rects and the canopy-to-fin aerial wire is removed. Proof:
  `build/blueprint/p38j/p38j-mask-on-source-{side,top}.png`.
* **IoU:** side **0.936 band-excluded / 0.925 raw** (outline mean 10.0 cm) —
  the band is the documented F→J chin delta (2.23 × 0.49 m at the nose bottom);
  top **0.815** (27.6 cm). The side acceptance figure passes 0.93; the **top is
  below the 0.93 gate and is reported, not hidden**. The loss is the drawing's
  stylised plan: its tailplane/fin planform is drawn as a thin outline with the
  central surface open to the bay, and its booms/tailplane are ~8 % smaller in
  plan than the published arrangement; the model's solid tailplane and larger
  boom tails are model-only. The authentic AN 01-75FF-2 plan is committed as
  the cross-check but is a dimensioned GA that needs its own cleaning round;
  it is not substituted at the end of the build.
* **Measured on the drawing (pre-loft table):**

  | Quantity | Drawing | Published | Delta |
  | --- | ---: | ---: | ---: |
  | Span | 15.85 m (set) | 15.85 m (52 ft 0 in) | 0 % |
  | Length | 11.53 m (set) | 11.53 m (37 ft 10 in) | 0 % |
  | Wing area (mask) | 30.5 m² (outboard x>3 m doubled) | 30.43 m² (327.5 ft²) | +0.2 % |
  | Root chord | 2.97 m (117 in, AN plan annotation) | 2.97 m (117 in) | 0 % |
  | Tip chord | 0.87 m | 0.87 m (derived from area/taper) | 0 % |
  | Mean chord / AR | 1.92 m / 8.26 | 1.919 m / 8.26 | 0 % |
  | Boom centres | ±2.48 m (4.96 m track) | front view ±2.48 m | 0 % |
  | Boom length | 10.0 m (engine front to tail) | — | — |
  | Tailplane span | 5.40 m | 5.4 m | 0 % |
  | Fins | ±2.92 m, 0.60 m tall | ±2.9 m | +0.7 % |
  | Chin delta (F→J) | +0.27 m deep | J/L deep chin | documented |
  | Dihedral | 5°40′ (AN note) | 5°40′ | 0 % |

  The drawn outer-wing leading edge sweeps 5.7° and the trailing edge forward
  15°; the planform area is 30.5 m² against the 30.43 m² published, so the
  drawing is accepted for the wing planform.
* **Airframe (part bounding boxes, `P38J_BOUNDS=1`):**
  - Central nacelle: `-0.525..0.525 / -2.250..3.680 / -0.935..0.816` = 1.05 m
    wide, 5.93 m long, 1.75 m deep; rounded superellipse section.
  - Wing: `-7.925..7.925 / -2.370..0.613 / -0.184..0.823` = 15.85 m span,
    2.97 m root chord, 0.87 m tip chord, NACA 23016/4412, 5°40′ dihedral.
  - Boom L/R: `±1.970..±2.990 / -7.550..2.480 / -0.755..1.555` = 1.02 m wide,
    10.0 m long; engine cowling forward, turbo fairing and radiator scoop aft.
  - Tailplane: `-2.700..2.700 / -7.875..-6.550 / 0.994..1.106` = 5.40 m span,
    1.33 m root chord; one surface between the booms.
  - Fins/rudders: `±2.870..±2.970 / -7.580..-6.250 / 0.950..1.550` = 0.60 m
    tall; the `Rudder` empty at the mean hinge with `RudderL/R` children
    (lesson 36).
  - Canopy: `-0.410..0.410 / -0.750..1.580 / 0.337..0.820` = 0.82 m wide,
    2.33 m long; framed shell with windscreen/rear/mid bows and side rails.
  - Chin intake: `-0.310..0.310 / 1.425..3.175 / -0.980..-0.720` = 0.62 m
    wide, 1.75 m long, 0.26 m deep (J fit).
* **LOD0** 28,516 triangles, GLB **3.29 MB**, 67 objects, 4K albedo (1.39 MB) +
  2K AO (1.07 MB); LOD1 427 KB, LOD2 205 KB; 951 px impostor 16 KB; package
  directory 8.5 MB including the Godot-extracted copies and masters.

## 2. Model frame, gear and take-off stance

The origin is the real CoG at s 3.70 m (wing root LE s 3.10 m, root chord
2.97 m, MAC 1.79 m with its LE at s 3.72 m, so the origin is **-1 % MAC**; the
station was kept from the gear/eye fit, and the model is not pivoted around a
cockpit eye). The published 3.91 m height is to the fin top/prop arc; the fin
top is z +1.55 and the ground z −2.2975, 3.85 m, with the prop tip at 3.99 m.

| Leg | Body x (m) | y (m) | z down (m) | spring N/m | braked |
| --- | ---: | ---: | ---: | ---: | --- |
| Main L/R | −0.95 | ±2.48 | 2.30 | 350 000 | yes |
| Nose (steerable, unbraked) | +1.75 | 0.0 | 2.30 | 220 000 | no |

The main wheel track is 4.96 m (boom centres); the P-38's main gear retracts
into the booms. The nose wheel retracts aft into the central nacelle.

## 3. Flight model — measured vs published

Test mass **7,938 kg** (17,500 lb normal) for every row unless stated; shipped
mass is 7,938 kg (empty 5,806 + fuel/oil/ammo 2,132). The single power curve is the military 1,425 hp/54 inHg envelope because the sim
has no separate WEP mode. A fitted 1,490 hp point at 3,000 m represents the
turbo-supercharger's ability to hold the manifold-pressure envelope through
this part of the climb; the curve returns to 1,425 hp by 6,000 m and remains
flat to the 7,620 m critical-altitude anchor. The 5-minute WEP rating is not
modelled.

| Quantity | Condition | Model | Published | Delta | Source |
| --- | --- | ---: | ---: | ---: | --- |
| Max level speed | 7,620 m | 678.1 km/h | 666 km/h (414 mph) | +1.8 % | P-38H/J/L pilot's notes; type data sheet |
| Max level speed | sea level | 528.5 km/h | 540 km/h | −2.1 % | IL-2 P-38J-25 museum (combat) |
| Max level speed | 3,000 m | 580.5 km/h | — | — | model |
| Initial climb | sea level, 105 m/s | 12.32 m/s | 12.8 m/s | −3.8 % | IL-2 P-38J-25 museum (combat) |
| Climb | 3,000 m, 125 m/s | 11.50 m/s | 11.5 m/s | 0.0 % | IL-2 museum |
| Climb | 6,000 m, 140 m/s | 9.47 m/s | 9.4 m/s | +0.7 % | IL-2 museum (combat) |
| Clean stall | 7,938 kg | 187.1 km/h | 185 km/h (115 mph) | +1.1 % | P-38J clean-stall figure; 105 mph is the flaps/landing figure |
| Take-off lift-off | 7,938 kg, 50 % flap | 599 m, 54.6 m/s | 610 m ground roll | −1.8 % | type data sheet / IL-2 (2,000 ft) |
| Take-off to 15 m AGL | 7,938 kg | 1,153 m | — | — | `--takeoff-test` success |

* **Aero table:** `tools/gen_p38j_aero.py` prints the table from a physical
  polar: CLmax 1.55, CD0 **0.0268** (published drag area 8.78 ft² / 327.5 ft²),
  e **0.74** (estimate), stall break 16°. `aircraft.json` carries the same
  linear keys; `aero.csv` is the source of truth.
* **Power:** two V-1710-89/91, 1,425 hp military per engine at sea level,
  peaking at the fitted 1,490 hp point at 3,000 m and returning to 1,425 hp at
  6,000–7,620 m, then 1,200/850/450/250 hp at 9/11/12.5/13.4 km; propeller
  3.51 m (11 ft 6 in), η 0.80. The P-38 pilot's instructions describe the
  turbo-supercharger holding the selected manifold pressure as density altitude
  rises; the 3,000 m fitted point restores the cited 11.5 m/s climb without
  changing the sea-level, 6,000 m, or 7,620 m speed/climb anchors. The military
  rating is still 54 inHg; WEP is not separately modelled.
* **Counter-rotation:** port engine **ccw** and starboard **cw** seen from
  behind, so torque and gyroscopic precession cancel. The P-38 had no critical
  engine in the usual sense; with one engine out the yaw is toward the dead
  engine and the aircraft can hold altitude on the remaining Allison, but at
  low speed the asymmetric thrust and the large rudder demand care. The sim's
  one-engine-out path is exercised by the existing multi-engine tests; the
  P-38 data is symmetrical.
* **Compressibility:** out of scope. The sim has critical-Mach keys and a
  Mach-tuck model, but no P-38 compressibility data set was fitted; the P-38's
  dive-recovery flaps are modelled as geometry only (not a sim control), and
  the high-Mach tuck is not claimed.

## 4. Weapons and stores

All five guns are in the central nacelle nose: 4 × .50 M2 Browning (500 rpg)
and 1 × 20 mm Hispano M2 (150 rpg), the P-38J standard. The game fires each
weapon along the body axis from its own muzzle; the nose offsets (0.16–0.30 m
lateral) are negligible at combat range, so the battery is effectively
centreline and **no convergence/harmonisation is modelled**. `.50` damage 4
and 20 mm damage 10 follow the existing Bf 109/P-51D scale. Muzzle velocity
880 m/s (.50) and 840 m/s (20 mm), rates 800/650 rpm, dispersion 0.003/0.004.
Loadouts (`loadouts.json`): **2 × 1,000 lb AN-M65** or **2 × 150 US gal** drop
tanks on the under-wing shackles at y ±3.15 m; the P-38J's documented 1,000 lb
/ 300 gal combination, represented with the standard 150 gal tank.

## 5. Signature-feature checklist (own renders)

| Feature | Evidence |
| --- | --- |
| Twin booms with V-1710s | `snapshots/p38j/front-3-4-high.jpg`, `rear-3-4-high.jpg` |
| Turbo-superchargers on top of the booms behind the wing | `starboard-side.jpg`, `rear-3-4-high.jpg` (the long fairing on each boom) |
| J deep chin intercooler/radiator intakes under the nose | `front.jpg`, `front-3-4-low.jpg` |
| Boom radiators/oil-cooler scoops on the boom sides | `starboard-side.jpg`, `rear-3-4-low.jpg` |
| Central nacelle, pilot and nose armament | `front.jpg`, `starboard-side.jpg`, `port-side.jpg` |
| Twin fins/rudders joined by the single tailplane | `rear.jpg`, `rear-3-4-high.jpg` |
| Counter-rotating props, outward at the top | `front.jpg` (port and starboard blades mirror) |
| Tricycle gear (nose aft into the nacelle, mains into the booms) | `front-3-4-low.jpg`, `rear-3-4-low.jpg` |
| Framed canopy with side glazing and rails | `starboard-side.jpg`, `port-side.jpg` |
| Wing taper and J-25 dive-recovery flaps | `top.jpg`, `front-3-4-low.jpg` |

## 6. Cockpit (column 7, open)

The hero cockpit is deferred. The fallback is a dark tub (floor, walls,
bulkhead, seat), a panel above the coaming at z +0.44..+0.58 and the exterior
canopy frames/rails; the per-id eye is `(aft −0.80 m, height +0.55 m)` in
`Main.cs` (eye at s 2.90, 0.26 m under the canopy top). No void: the central
nacelle top is closed under the glass. The `Canopy` and `CockpitInterior`
contract nodes exist for the later gate-driven fit.

## 7. Known gaps

1. **Top IoU 0.815 is below the 0.93 gate** (side passes at 0.936
   band-excluded). The CC0 P-38F plan stylises the tailplane/boom planform and
   leaves the tailplane interior open; the model is built to the published
   arrangement. A future round should clean the authentic AN 01-75FF-2 P-38L
   plan (committed) as the top source.
2. The canopy is the exterior framed shell; the side-window glazing reads dark
   at gallery distance and the cockpit is the fallback, not the hero fit.
3. The propellers are visual 3-blade blades; the sim's prop efficiency is a
   constant (no η(J) schedule).
4. The P-38J's dive-recovery flaps are geometry only; compressibility/Mach
   tuck is out of scope.

## 8. Sources

* Lockheed P-38H/J/L Pilot's Flight Operating Instructions (AAF, 1944), via the
  type data sheet: 414 mph at 25,000 ft on 1,425 hp/54 inHg/3,000 rpm; 1,425 hp
  per V-1710-89/91; span 52 ft 0 in, length 37 ft 10 in, height 12 ft 10 in,
  wing area 327.5 ft², empty 12,800 lb, normal 17,500 lb; 4 × .50 (500 rpg) +
  1 × 20 mm (150 rpg).
  The 3,000 m turbo point is the deterministic fit to the published IL-2
  military climb curve, not a separate WEP mode. Online archive copy:
  <https://www.theshermantank.com/wp-content/uploads/2015/12/PilotsFlightOperatingInstruction-for-Army-Models-P-38H-J-L-1-L-5-and-F-5b.pdf>.
* AN 01-75FF-2 (1945) P-38L erection and maintenance general arrangement,
  page 2 (public domain): wing root chord 117 in, 5°40′ dihedral, boom/fin
  stations, dimensions cross-check.
* IL-2 Sturmovik: Great Battles P-38J-25 museum data (public web page):
  military/WEP climb and speed anchors used for the single military curve.
* U.S. Army Air Forces P-38J drag area 8.78 ft² (CD0 0.0268) and the 105 mph
  flaps/landing stall; clean-stall 115 mph.
* Scheme: IWM FRE 2392, P-38J 42-68131 KI-V "Murph III", 55th FS, 20th FG,
  RAF Kings Cliffe, June 1944.
