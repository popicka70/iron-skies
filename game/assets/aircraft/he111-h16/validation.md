# Heinkel He 111 H-16 — validation

Tier B twin-engine bomber (spec 0011 W2-11). Geometry and masks come from the
public-domain US War Department FM 30-30 / Navy BUAER 3 recognition card of
April 1943, p. 124 (H-6/K series; the H-16 shares the airframe, glazing and
wing). The card's printed span is 73 ft 11 in (22.53 m) and length 53 ft 8 in
(16.36 m); the model is scaled to the published H-16 figures below. The card is
a solid ink silhouette, but its side view stylises the wing-root/wheel fairing
and its plan places the wing about 0.2 m aft of the side, so the honest mask
IoU is side 0.899 / top 0.911 / front 0.856 (front reported only). The model is
built to the side elevation (playbook lesson 30); the shortfall against the
0.93 gate is recorded rather than hidden.

## Variant and dimensions

| Item | Value | Source |
| --- | --- | --- |
| Variant | He 111 H-16, glazed Bugkanzel nose, offset MG FF, dorsal MG 131, ventral Bola gondola with MG 81Z | FM 30-30 p. 124 card; period photographs |
| Span | 22.60 m (74 ft 2 in) | published summaries (airpages, Wikipedia, flugzeuginfo) |
| Length | 16.40 m (53 ft 10 in) | published summaries |
| Height | 4.00 m (13 ft 1 in) to the fin top in the three-point stance | published summaries |
| Wing area | 87.6 m² gross; the drawing's exposed planform integrates to 87.2 m² | published; drawing integration |
| Empty weight | 8,680 kg | published summaries |
| Maximum take-off | 14,000 kg | published summaries |
| Test mass | 14,000 kg (empty + 5,320 kg fuel/crew/bomb-test load) | model data; internal fuel is about 2,160 kg, the remainder stands in for the 2,000 kg bomb load until S5 stores exist |
| Engines | 2 × Junkers Jumo 211F-2, 1,340 PS (986 kW) take-off | published summaries; card text |
| Propellers | VDM three-blade, 3.50 m | published summaries |
| Wing | elliptical, root chord 5.0 m, 6° dihedral outboard of the ±3.0 m nacelle axes, 2° incidence | drawing; front view |
| Tailplane | 8.1 m span, 2.67 m root chord, single thin fin 0.16 m full thickness | drawing |
| Fuselage | 2.20 m maximum width | drawing |

## Frame and centre of gravity

Tier B has no cockpit camera, so the sim origin is the real CoG. The drawing's
exposed planform gives a mean aerodynamic chord of 4.15 m with its leading edge
3.56 m aft of the nose tip (integrated over the half-wing, doubled). A stated
30 % MAC gives `s_CoG = 3.56 + 0.30 × 4.15 = 4.80 m` (no published H-16 CoG
datum was found; the stance and gear-support tests validate the frame).

- Main gear: s 3.90 (0.90 m ahead of the CoG), track ±2.80 m, contact
  `[0.90, ±2.80, 2.88]` in the sim body frame.
- Tail wheel: s 14.60 (9.80 m behind), contact `[-9.80, 0, 1.38]`.
- Wheelbase 10.70 m; static three-point pitch from the contacts is
  `atan(1.50 / 10.70) = 8.0°` nose-high. The published 4.00 m height is the
  independent check: the fin top is 2.72 m above the datum and the model's
  masked side height is 4.08 m before spring compression (the drawing mask is
  4.18 m; the difference is the card's fairing stylisation). `GroundHandlingTests.
  He111_SettlesOnItsGearNoseUp` settles between 6.5° and 9.5°.
- Main legs 260 kN/m (0.24 m of 0.40 m static compression, 60 %), tail 60 kN/m
  (0.19 m of 0.44 m, 44 %); `GearSupportTests` green.

No published numeric three-point ground angle was found in the available
public-domain sources. The 8.0° is derived from the published 4.00 m height and
the drawing's gear geometry, and the stance is checked against the period
photograph of a KG 53 aircraft on the ground (US 342-FH-3A17816); the figure is
recorded as a computed/stated value, not a cited angle.

## Paint

He 111 H-16 **A1+AF**, Kampfgeschwader 53 "Legion Condor", France, late 1944.
The unit, the four-character code and the wave-mirror night scheme are recorded
from the US Army 342-FH-3A17816 photograph of a KG 53 He 111H wreck in France,
November 1944 (public domain; caption "A1+AF, or +AR"). RLM 70 Schwarzgrün /
RLM 71 Dunkelgrün upper surfaces with an RLM 65 Hellblau Wellenmuster, RLM 22
Schwarz sides and undersides, Balkenkreuz with white outline on the fuselage and
all four wing surfaces, the documented Hakenkreuz on the fin only, A1 ahead of
the cross and F aft on both sides. No theatre bands (none in the photograph).
The scheme is data in `art/aircraft/he111-h16/scheme.json`.

## Aero table

`tools/gen_he111_aero.py` writes `aero.csv` (alpha −10…30°, cl, cd, cm). Inputs:
AR = 22.60² / 87.6 = 5.83, CLmax 1.36 in the clean configuration, cd0 0.017,
e 0.78, CLα 4.70/rad, αstall 16°, cm0 0.03, Cmα −0.55/rad. The coefficients
are engineering estimates shaped to the published anchors; the table overrides
the linear keys.

## Measured vs published

| Quantity | Model | Published | Tolerance | Result |
| --- | --- | --- | --- | --- |
| Level speed at 6,000 m, 14,000 kg | **441.5 km/h** | 435 km/h (270 mph) | ±3 % | pass (+1.5 %) |
| Initial climb, sea level, 75 m/s | **4.59 m/s** | 4.6 m/s | ±5 % | pass (−0.2 %) |
| Clean stall, 14,000 kg | **155.4 km/h** | 156 km/h (scaled from the 135 km/h clean stall at about 10.5 t) | ±5 % | pass (−0.4 %) |
| One-engine-out, 20 s | finite, bounded drift | — | bounded | pass |
| Take-off run, 14,000 kg | **not completed** | about 500–800 m (secondary summaries; no single cited H-16 run at 14 t) | — | **blocked** |

The published 435 km/h at 6,000 m and the 4.6 m/s initial climb cannot both be
matched by one constant-efficiency power curve: the speed needs the full
altitude power while the climb needs a lower effective thrust. The data uses a
9,600 N per-engine static-thrust cap (with a 1,100 hp climb rating at sea level
and 1,050 hp at 6,000 m) so the climb anchor is met and the high-speed thrust is
power-limited. The take-off run then pays for the low static cap: the headless
harness reaches 42.4 m/s at 45 s (the rotate speed is 43.1 m/s = 1.15 × the
cited 37.5 m/s clean stall) and is still on the ground, with a ground roll of
about 1.5 km. The published He 111 H-16 run is about 0.5–0.8 km. Per the brief
this is left open for the spec 0013 take-off/harness lane and the S5/stores
mass model; no unrelated coefficient or gear position was moved to force a
pass. The `--takeoff-test` log:
`t=45s speed=41.6 … ground=True`, `t=46s speed=42.4 … ground=False` then
`fail: still on the ground after 45 s`.

## Sources

- US War Department FM 30-30 / Navy Department BUAER 3, *Aircraft Recognition
  Pictorial Manual*, 1 April 1943, p. 124 — geometry/masks, public domain
  (committed at `docs/art/reference/he111-h16/`).
- US Army photograph 342-FH-3A17816, KG 53 He 111H wreck in France, November
  1944 (Wikimedia Commons, public domain) — unit, code and paint.
- Published summaries for dimensions, weights, engine rating, speed, climb and
  ceiling: Wikipedia *Heinkel He 111* (H-16 specifications), airpages.ru
  *Heinkel He 111H*, flugzeuginfo.net, luftarchiv.de, IL-2 Sturmovik museum
  *He 111 H-16*. These are facts, not assets; the primary shape source is the
  public-domain card.
- Period manual facts (Kurzbetriebsanleitung He 111 H, via the IL-2 forum
  transcription): clean stall 135 km/h, gear/flaps 115 km/h, 250 km/h gear
  limit. The German manual is not assumed public domain and is not a mask
  source; only the numeric facts are cited.
- Playbook lessons 23 (side attitude), 28 (internal arrangement detail), 29/35
  (card vertical compression), 30 (plan/side disagreement), 34 (protrusions).

## Known gaps

- The side/top IoU is 0.899/0.911, below the 0.93 gate, on an honest mask of a
  low-resolution 1943 recognition card (~79 px/m) whose side fairing and plan
  wing station are stylised. A higher-resolution public-domain general
  arrangement (or an owner decision on the low-resolution exception) is the
  next step; the model is not bent to the card's plan at the expense of the
  side.
- One power curve stands in for take-off, climb and maximum speed; the
  constant-efficiency propeller and the static-thrust cap make the take-off run
  long.
- The 8.0° three-point angle is computed from the published height and the
  drawing's gear geometry, not a cited numeric angle.
- Column 6 waits for S2 (all guns are flexible/turret) and S5 (bombs); no
  pilot-fired guns and no stores are modelled. The visual MG barrels and the
  Bola gondola are presentation only.
- No AI bomber mission or player launcher entry yet (S5/S6; `Main.cs` is owned
  by another lane).
- The fin Hakenkreuz is painted because the brief for this type explicitly
  requires the documented 1944 marking; it is small (about 0.36 m) and reads as
  a white mark at gallery distance.
