# Lockheed P-38J-25-LO Lightning — validation

**Status:** tier A exterior, FDM and weapons; **column 7 (hero cockpit) deferred**.
The model ships with the fallback cockpit tub/panel and the per-id eye in
`Main.cs`, like the Me 262. Two Allison V-1710-89/91 with turbo-superchargers,
counter-rotating. Sources and licences are recorded in
[`docs/art/aircraft-references.md`](../../../docs/art/aircraft-references.md)
and [`docs/assets-and-licensing.md`](../../../docs/assets-and-licensing.md).

## 1. Drawing, licence and measured geometry

* **Drawing:** the **public-domain AN 01-75FF-2 page 2 P-38L general
  arrangement** (`P-38L_AN01-75FF-2_p2.png`, US Army Air Forces, 1945,
  1929 × 2362 scan) is the shape authority for both the side and the plan.
  The P-38J-25 is externally the L airframe (the L added aileron boost and a
  landing light; the J-25 introduced the under-wing dive-recovery flaps,
  modelled as separate surfaces). The earlier **MLWatts P-38F three-view**
  (CC0 1.0) stays committed as the variant cross-check but is **no longer
  traced**: its fin was 0.38 m short and its tailplane/boom plan was stylised.
  No CC BY-SA drawing is traced.
* **Masks:** flood fills of the drawing's own lines; no typed
  `silhouette_polygon`. The scan's dimension/leader lines are opened away or
  dropped as small blobs; the canopy-to-fin aerial wire is removed and the
  canopy top was cleaned with one documented source rect. The plan's open bay
  between the booms behind the wing is erased with one documented
  `views.top.mask_erase_m` box `[1.30, 6.02, 5.50, 9.83]` (x metres from the
  tail edge, s from the nose): it clears s 6.02-10.22 between ±1.905 m while
  the booms, tailplane and fins stay. Proof:
  `build/blueprint/p38j/p38j-mask-on-source-{side,top}.png` (inspected).
* **IoU, final (raw, no variant band, no `score_hide`):** side **0.9721**
  (outline mean 1.5 cm, p95 8.0 cm), top **0.9346** (mean 14.1 cm, p95
  47.0 cm); both pass the 0.93 gate. Model 11.57 × 2.71 m in side and
  11.57 × 15.84 m in plan against the 11.53 m drawing. The top residual is
  the drawn plan's own left/right asymmetry (one half is offset ~0.21 m
  longitudinally from the other; `Blueprint.planform` averages both halves
  and the model is symmetric), so about 0.1 m of the top outline error is
  inherent to the source and is not chased by fabricating a symmetric mask.
* **Measured on the drawing before lofting:**

  | Quantity | Drawing | Published | Delta |
  | --- | ---: | ---: | ---: |
  | Span | 15.85 m (set) | 15.85 m (52 ft 0 in) | 0 % |
  | Length | 11.53 m (set) | 11.53 m (37 ft 10 in) | 0 % |
  | Root chord | 3.07 m (LE s 2.95, TE s 6.02) | 2.97 m (117 in, AN note) | +3.4 % |
  | Tip chord | 0.20 m closing cap at 7.925; 1.16 m at 7.0 m | 0.87 m nominal | rounded-tip plan |
  | Planform area (chord integral) | 32.5 m² | 30.43 m² (327.5 ft²) | +6.8 % |
  | Boom centres | ±2.46 m front (4.92 m track), 2.29 m at the tail | ±2.48 m front view | −0.8 % |
  | Boom length | 10.2 m (s 1.10-11.30) | — | — |
  | Boom envelope | 1.10-1.26 m wide, 1.0 m deep at the cowling | — | — |
  | Tailplane span | 6.70 m (plan) | — | — |
  | Fins | ±2.43 m, z 0.56-1.80, 1.48 m base chord | — | — |
  | Dihedral | 5°40′ (AN note) | 5°40′ | 0 % |

  The L GA draws a fuller, rounder tip than the published trapezoid:
  chord-integrated planform **32.5 m²** against the published **30.43 m²**
  (+6.8 %), with a 3.07 m root chord and a 0.20 m closing cap. The silhouette
  is the gate and passes; the **FDM keeps the published 30.43 m²** in
  `aircraft.json`, so the visual chord is not fed back into the aero table.
  The earlier F-drawing measurements (30.5 m², 2.97 m root chord, 0.87 m tip,
  5.40 m tailplane, ±2.92 m fins) are superseded.
* **Airframe (part bounding boxes from a pre-consolidation build):**
  - Central nacelle: `-0.593..0.593 / -2.250..3.680 / -0.905..0.675` = 1.19 m
    wide, 5.93 m long, 1.58 m deep; rounded superellipse section.
  - Wing: `-7.925..7.925 / -2.320..0.750 / -0.190..0.827` = 15.85 m span,
    3.07 m root chord, 0.20 m closing cap, NACA 23016/4412, 5°40′ dihedral.
  - Boom L/R: `±1.820..±3.080 / -7.600..2.600 / -0.740..0.560` = 1.10-1.26 m
    wide outer envelope, 10.2 m long; the turbo fairing and radiator scoop
    are folded into this single loft envelope.
  - Tailplane: `-3.350..3.350 / -7.575..-6.397 / 0.441..0.559` = 6.70 m span,
    1.03 m root chord; one surface between the booms.
  - Fins/rudders: `±2.383..±2.477 / -7.820..-6.340 / 0.560..1.800` = 1.24 m
    tall, 1.48 m base chord; the `Rudder` empty at the mean hinge with
    `RudderL/R` children (lesson 36).
  - Canopy: `-0.400..0.400 / -1.100..1.250 / 0.490..0.885` = 0.80 m wide,
    2.35 m long; framed shell with windscreen/rear/mid bows and side rails.
  - Chin intakes: two shallow `0.20 × 0.30 × 0.03` slots on the drawn belly
    at s 0.70 (z −0.725..−0.695); the L belly carries the deep chin itself,
    so no separate chin box is added.
* **LOD0** 29,140 triangles, GLB **3.38 MB**, 57 meshes, 4K albedo (1.46 MB)
  + 2K AO (1.08 MB); LOD1 431 KB, LOD2 204 KB; 951 px impostor 89 KB; package
  directory 8.9 MB including the Godot-extracted copies and masters.

## 2. Model frame, gear and take-off stance

The origin is the FDM CoG station s 3.70 m kept from the accepted model (the
gear, eye and take-off were fitted to it; the re-loft did not re-pivot the
airframe). The re-lofted planform's area-weighted MAC is 2.31 m with its
leading edge at s 3.27 m, so the origin sits at **18.6 % MAC** — a plausible
static margin, and the reason the accepted FDM was left alone. The model's
overall height is 4.10 m (fin top z +1.80, wheel contact z −2.2975), 4.8 %
above the published 3.91 m: the P-38L GA's fin outline, scaled to the 11.53 m
length, is 0.19 m taller than the published height at this gear stance. The
prop tip is z +1.51, below the fin. The published 3.91 m is kept as the
reference figure, not forced onto the drawing.

| Leg | Body x (m) | y (m) | z down (m) | spring N/m | braked |
| --- | ---: | ---: | ---: | ---: | --- |
| Main L/R | −0.95 | ±2.43 | 2.30 | 350 000 | yes |
| Nose (steerable, unbraked) | +1.75 | 0.0 | 2.30 | 220 000 | no |

The main wheel track is 4.86 m (boom centres); the P-38's main gear retracts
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
| Take-off to 15 m AGL | 7,938 kg, 50 % flap | 1,153 m / 30 s / 70.5 m/s | no matched run-to-50-ft figure | — | `--takeoff-test` success, hash `8DB3F3D61461D2C6` |

* **Take-off metric:** the harness (main, 2026-12-03) reports the *sustained*
  departure, not the first hop. The first unstick candidate is at 599 m /
  54.6 m/s; the sustained lift-off is 915 m / 65.8 m/s and the 15 m gate is
  1,153 m / 30 s / 70.5 m/s. The 599 m figure matches the 610 m published
  ground roll (−1.8 %) but is only the transient hop, so that comparison is
  withdrawn; the accepted trajectory and hash are unchanged.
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

The nine round-3 gallery views plus the in-flight and cockpit captures were
inspected. What reads correctly: the twin booms and spinner cones, the single
tailplane joined by two fins/rudders, the rounded wing plan and tip dihedral,
the invasion stripes and star-and-bar on the wings and booms, the tricycle
gear, the turbo/radiator hump on each boom and the chin slots. What still
looks wrong: the fins/rudders read as rounded paddles rather than the P-38's
more angular rounded tip; the turbo fairing and radiator scoops are smooth
bulges (folded into the boom envelope) without crisp scoop lips; the nose gun
ports are effectively invisible at gallery distance; and the canopy glazing
is dark with no visible interior beyond the fallback tub.

## 6. Cockpit (column 7, open)

The hero cockpit is deferred. The fallback is a dark tub (floor, walls,
bulkhead, seat), a panel above the coaming at z +0.44..+0.58 and the exterior
canopy frames/rails. The re-lofted canopy is tallest at s 3.4-3.8, so the
per-id eye in `Main.cs` was moved from `(aft −0.80 m, height +0.55 m)` to
`(aft −0.25 m, height +0.70 m)` (s 3.45, 0.185 m under the glass, above the
side rails); the old eye sat under the sloping windscreen and looked through
the windscreen bow. The round-3 cockpit shot now shows the plain fallback
panel, both prop discs, the windscreen bow below the sightline and terrain
over the nose. No void: the central nacelle top is closed under the glass. The
`Canopy` and `CockpitInterior` contract nodes exist for the later
gate-driven fit; the panel is a featureless slab because column 7 is open.

## 7. Known gaps

1. **Shape residual:** side 0.9721 and top 0.9346 both pass the gate. The
   remaining top error is the L GA plan's own left/right asymmetry, about
   0.1 m inherent; the model is symmetric. The drawn wing is fuller than the
   published 30.43 m² (+6.8 %) and the fin, scaled to the 11.53 m length,
   makes the model 4.10 m tall against the published 3.91 m (+4.8 %). Both
   are source/gear-stance deltas, reported rather than forced.
2. **Detail level:** the turbo fairing and radiator scoops are folded into the
   boom loft as smooth bulges with no crisp scoop lip; the chin intakes are
   shallow dark slots and the nose gun ports are nearly invisible at gallery
   distance. The fins/rudders read as rounded paddles in the rear views.
3. The canopy is the exterior framed shell; the side-window glazing reads dark
   at gallery distance and the cockpit is the fallback, not the hero fit. The
   fallback panel is a plain slab (no gauges) and the cockpit eye is a
   per-id integration datum, not a designed seat.
4. The propellers are visual 3-blade blades; the sim's prop efficiency is a
   constant (no η(J) schedule).
5. The P-38J's dive-recovery flaps are geometry only; compressibility/Mach
   tuck is out of scope.
6. The serial 42-68131 is on the rear boom both sides but is not legible at
   the 1600 px gallery framing; nose art is deliberately not reproduced.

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

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `435.6 km/h`) | `max|p| = 0.0000 °/s`, `max|phi| = 0.000°`, `max|beta| = 0.000°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `462.8 km/h`) | Dutch roll `ζ_d = 0.236` (`ζ_d·ω_nd = 0.962 rad/s`), short period `ζ_sp = 0.453` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `3.4 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.31°`, `p_p2p = 0.60 °/s`, `q_p2p = 0.18 °/s` (`3.4G`: `|β_max| = 0.31°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `26.8 / 35.3 / 35.2 / 31.2 °/s` (`700 km/h` = `31.2 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.0°` (`14.0°` vs `16.0°` stall), `1G/3G` pre-stall `|p| = 0.7/0.0 °/s`, spin `max|r| = 29.9 °/s`, recovery loss `115.4 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.119 m`, rollout `Δhdg = 0.00°`, flap+gear `maxUpVz = 1.18 m/s`, takeoff `1166 m` (`tick 7344`, hash `22DE2136D6261D2F`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
