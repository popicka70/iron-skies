# Heinkel He 111 H-16 — validation

Tier B twin-engine bomber (spec 0011 W2-11). Geometry and masks come from the
public-domain US War Department FM 30-30 / Navy BUAER 3 recognition card of
April 1943, p. 124 (H-6/K series; the H-16 shares the airframe, glazing and
wing). The card's printed span is 73 ft 11 in (22.53 m) and length 53 ft 8 in
(16.36 m); the model is scaled to the published H-16 figures below. The card is
a solid ink silhouette, but its side view stylises the wing-root/wheel fairing
and its plan places the wing about 0.2 m aft of the side, so the honest mask
IoU is side 0.883 / top 0.910 / front 0.856 (front reported only) after the
2026-12-03 fuselage rework (the first pass and the pre-rework model recorded
0.897/0.911; the whole fuselage outside the nose glazing is now windowed and
lofted through smooth hand anchors every 0.5-1.0 m, so the fair loft scores
slightly lower against the lumpy traced mask - reported, not chased). The model
is built to the side elevation (playbook lesson 30); the shortfall against the
0.93 gate is recorded rather than hidden, and the card is **accepted below the
gate by owner decision 2026-12-03** (reason: no better PD/CC0 drawing exists - 11
sources checked, table below).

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
| Engines | 2 × Junkers Jumo 211F-2, 1,340 PS (986 kW) take-off, 1,100 PS sea-level climb, 2,600 rpm at 1.40 ata | Deutsches Museum Jumo 211 collection entry; He 111 manual transcription |
| Propellers | VDM three-blade, 3.50 m | published summaries |
| Wing | straight-tapered outer panels with elliptical tips and forward-swept inner Karman root fillet, 6° dihedral outboard of the ±2.84 m nacelle axes, 2° incidence, 86.2 m² planform area (`-1.6%` of 87.6 m²) | Spec 0138 analytic rework; published summaries |
| Tailplane | 8.00 m span, 2.82 m root chord, continuous elliptical outline seated flush with tail cone (`s = 13.88..16.70`), single continuous elliptical fin+rudder (`0.0 mm` crown hinge step across LOD0–2) | Spec 0138 analytic rework |
| Fuselage | 1.64 m maximum width (`±0.82 m` half-width), 2.17 m maximum depth at the cabin; smooth ovoid curves preserving the Bugkanzel nose and cockpit roof (`s = 0.32..4.12`) | Spec 0138 rework |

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
all four wing surfaces; the fin carries no swastika, per the repository rule
(`docs/aircraft-playbook.md` §0: no tail swastika on any Luftwaffe scheme,
generic Balkenkreuz only). The photograph shows the documented marking; it is
deliberately omitted. A1 ahead of the cross and AF (individual letter A + 6. Staffel letter F) aft on both sides. No theatre
bands (none in the photograph). The scheme is data in
`art/aircraft/he111-h16/scheme.json`.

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
| Take-off run, 14,000 kg, flaps up, calm, to 15 m AGL | **897 m / 26 s / 55.8 m/s** | about 500–800 m (secondary summaries; no single cited H-16 run at matching weight and flaps) | ±10 % | **not accepted** (+12.1 % against the 800 m upper bound; source gate still open) |

The original 9,600 N per-engine static cap was a fit to the 4.6 m/s climb
anchor, not a propeller estimate, and undercut the 1,340 PS take-off rating.
For ISA sea level and the 0.82 installed efficiency, the 3.50 m propeller's
ideal momentum-theory thrust is 25.1 kN/engine
(`T = (2 ρ A (ηP)²)^(1/3)`). The corrected 25.0 kN/engine cap therefore
represents the 1,340 PS real propeller, while the 1,100 hp altitude-table
entry remains the climb rating required by the existing climb anchor. The
shared `ηP/V` curve produces 50.0/44.8/33.6/26.9/22.4 kN total at
0/30/40/50/60 m/s, respectively, with the effective airspeed floor making the
simulator constant at 10 m/s and below.

At 30 m/s the three-point configuration has about 2.6 kN aerodynamic drag
(including gear and half radiator) and about 4.4 kN tyre rolling resistance
from the cited 0.03 main / 0.05 tailwheel coefficients; the corrected
power-limited thrust is 44.8 kN total. The 9.6 kN cap was therefore the
take-off defect, not the ground model. The trace changed from failure at
42.4 m/s after 45 s to first unstick at 43.4 m/s after about 17 s and a
complete `--takeoff-test` result of 1,144 m / 31 s / 55.1 m/s (15 m AGL,
14,000 kg, calm, gear down, no flaps).

The shared piston model now has an opt-in take-off rating. Each Jumo 211F-2
uses 985,568.325 W (1,340 PS) at 2,600 rpm / 40.54 inHg absolute
(1.40 ata), below 1,000 m and for 60 accumulated full-throttle seconds; the
normal 1,100 PS climb and 6,000 m curve remains authoritative outside that
window. Omitting the keys leaves every other aircraft byte-identical. With the
rating the H-16 clears 15 m AGL at **897 m / 26 s / 55.8 m/s** at 14,000 kg,
flaps up, versus **1,144 m / 31 s / 55.1 m/s** on `462d126`.
The lift-off speed is within the published H-16 170–210 km/h take-off-speed
band (47.2–58.3 m/s). The distance is 12.1 % above even the 800 m upper end of
the available secondary range, and no published H-16 run states the same
14,000 kg / flaps-up condition, so column 5 remains open rather than claiming
the ±10 % gate.

## Drawing-source search (2026-12-03)

The first pass left the honest IoU at 0.899/0.911, below the 0.93 gate. A second
search for a better public-domain or CC0 dimensioned general arrangement found
no usable replacement. Every source checked:

| Source | Licence | Verdict |
| --- | --- | --- |
| US War Department FM 30-30 / Navy BUAER 3, 1 April 1943, p. 124 (current card) | Public domain (US federal work) | **In use.** Solid ink three-view, but only ~79 px/m and stylised: the side fairing and the plan wing station disagree; the honest mask scores 0.897/0.911. |
| Wikimedia Commons `Heinkel He 111 H-1 3-view line drawing.svg` (Kaboldy, 2012) | CC BY-SA 3.0 | Rejected: no CC BY-SA (repo rule), and it is an H-1, not an H-16. |
| Wikimedia Commons `Heinkel He 111.svg` (Openclipart, charner1963) | CC0 / PD | Rejected: a single side-profile clipart with no plan view, stylised and undimensioned; cannot form a plan mask. |
| Wikimedia Commons `Heinkel He 111P bomber cutaway drawing, 1941` (NARA 44266180) | PD (PD-UKGov + PD-USGov) | Rejected as a mask: an artist's cutaway of the **He 111P**, with tiny side/front/top insets and callout leaders crossing the outline; not a dimensioned line GA, and the P differs from the H-16. |
| NACA reports / Aircraft Circulars via NASA NTRS (`Heinkel`, `He 111` searches) | Public domain (US federal work) | Rejected: no He 111 report or circular exists in the index; the Heinkel items are the He 70, He 64 C, HE 70, HD 40, HD 39 and HE 50. |
| British Air Ministry A.I.2(g) reports on captured He 111s | Crown copyright expired (would be PD) | Rejected: no digitised He 111 general arrangement located in the public archives searched (cdvandt's A.D.I.(K) collection has no He 111 GA); nothing to trace. |
| US Technical Air Intelligence / USSBS reports | Public domain (US federal work) | Rejected: no He 111 general arrangement found; USSBS material is plant/production data and TAIC's drawings are mainly Japanese types. |
| `airpages.ru` `Drawing He-111H-6` | Not stated (third-party) | Rejected: unknown licence; not used as a mask (unknown licence = stop). |
| `the-blueprints.com` / `drawingdatabase.com` He 111 blueprints | Commercial/site terms, no PD/CC0 statement | Rejected: no reusable licence recorded. |
| Profile Publications No. 15 *Heinkel He-111H*, *Aircraft of the Luftwaffe 1935–1945* (Schiffer) | Copyrighted publications | Rejected: not PD/CC0; their GA plans cannot be traced. |
| German wartime Flugzeug-Handbuch / Ersatzteilliste drawings | German copyright, status unclear | Rejected as a mask source per the brief; only numeric facts are cited. |

**Outcome:** no better PD/CC0 drawing was found. The card remains the only
solid public-domain side+plan source for this type. **Owner decision
2026-12-03:** the 1943 FM 30-30 card is accepted below the 0.93 gate as the
He 111 drawing source (reason: no better PD/CC0 drawing exists - 11 sources
checked, table above). Do not bend the model to the card's plan at the side's
expense.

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
- Deutsches Museum, *Flugmotor Junkers Jumo 211*: 985 kW (1,340 PS) take-off
  power at 2,600 rpm, public collection catalogue.
- Playbook lessons 23 (side attitude), 28 (internal arrangement detail), 29/35
  (card vertical compression), 30 (plan/side disagreement), 34 (protrusions).

## Known gaps

- The side/top IoU is 0.883/0.910 (was 0.897/0.911 before the 2026-12-03
  fuselage rework), below the 0.93 gate, on an honest mask of a low-resolution
  1943 recognition card (~79 px/m) whose side fairing and plan wing station are
  stylised. The 2026-12-03 search found no better PD/CC0 general arrangement
  (table above); the card is **accepted below the gate by owner decision
  2026-12-03** and the model is not bent to the card's plan at the side's
  expense.
- The separate take-off rating fixes the one-curve power limitation. The 897 m
  flaps-up run still lacks a primary published H-16 comparison at 14,000 kg
  and misses the loose 500–800 m secondary band by 12.1 % at its upper end.
- The 1,000 m altitude cutoff is the shared model's ground/initial-climb
  envelope for this data set, not a cited engine-performance cutoff; the
  one-minute duration and power/RPM/manifold limits are cited.
- The 8.0° three-point angle is computed from the published height and the
  drawing's gear geometry, not a cited numeric angle.
- Column 6 waits for S2 (all guns are flexible/turret) and S5 (bombs); no
  pilot-fired guns and no stores are modelled. The visual MG barrels and the
  Bola gondola are presentation only.
- No AI bomber mission or player launcher entry yet (S5/S6; `Main.cs` is owned
  by another lane).
- The fin carries no swastika: the repository rule (no tail swastika on any
  Luftwaffe scheme, generic Balkenkreuz only) overrides the type brief that
  asked for the documented 1944 marking. The photograph citation is retained
  for the unit/scheme, and the omission is recorded here and in `codes_note`.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `329.3 km/h`) | `max|p| = 0.0125 °/s`, `max|phi| = 0.541°`, `max|beta| = 0.008°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `349.8 km/h`) | Dutch roll `ζ_d = 0.242` (`ζ_d·ω_nd = 0.756 rad/s`), short period `ζ_sp = 0.612` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`2.2 G` / `2.4 G` coord, `2.2 G` uncoord) | `3G` coord `|β_max| = 0.44°`, `p_p2p = 0.50 °/s`, `q_p2p = 0.05 °/s` (`2.4G`: `|β_max| = 0.44°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `20.4 / 25.5 / 23.6 / 20.4 °/s` (`700 km/h` = `20.4 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.5°` (`13.5°` vs `16.0°` stall), `1G/3G` pre-stall `|p| = 0.5/0.0 °/s`, spin `max|r| = 17.2 °/s`, recovery loss `49.7 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.03°`, flap+gear `maxUpVz = 0.62 m/s`, takeoff `1151 m` (`tick 7744`, hash `078DC28879CD6345`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |

## Non-Pilot Crew & Defensive Stations (ADR-0055 / Spec 0104)

Locked to the standard production **He 111 H-16** five-man crew (`7` interactive `CrewManifest`
stations in `crew.json`, `gunners.json`, `bombing.json`, and `model/he111-h16_stations.glb`):

| Station | Role / `crewMemberId` | Weapon & Feed | Arc (Az / El) & Sight | Notes |
| --- | --- | --- | --- | --- |
| `bombardier` | *Beobachter* (`crew_observer`, dual-role w/ `nose`) | *Lotfe 7C* + *Kurssteuerung K 4ü* | Prone starboard glazed *Bugkanzel* | Unobstructed lower optical flat (`ExteriorHideCap_bombardier`) |
| `nose` (`A-Stand`) | *Beobachter* (`crew_observer`) | `1× 20 mm MG FF/M` (`lw-mgff`, `8 × 30-rd` drums = `240` rds, `4.5 s` reload) | `[-25, 25]` / `[-18, 15]`, *V 41* (`RingAndBead`) | *Ikaria-Kugellafette* port-offset ball mount |
| `dorsal` (`B-Stand`) | *Bordfunker* (`crew_radio_op`) | `1× 13 mm MG 131` (`lw-mg131-mix`, `1,000` rds belt) | `[110, 250]` / `[0, 72]`, flexible *Revi* (`ReflectorFixed`) | Manual sliding hood; electrical tail-fin & DF-loop cutouts |
| `ventral` (`C-Stand`) | *Bordmechaniker* (`crew_engineer`) | `1× twin 7.92 mm MG 81Z` (`lw-mg81-def`, `850` rpg / `1,700` total) | `[135, 225]` / `[-65, 0]`, *VE 42* (`RingAndBead`) | Rear *Bodenwanne* bathtub; aft belly & tailwheel cutout |
| `waist_l` / `waist_r` (`D-Stand`) | *Bordschütze* (`crew_waist`, dual-role) | `1× 7.92 mm MG 81` each (`500` rds belt, `isOpenSlipstream: true`) | `[-125, -55]` / `[55, 125]`, `[-40, 30]`, *Kreiskorn* (`WeathervaneRing`) | Carved exterior fuselage waist openings replacing flat stickers |

## Spec 0138 Shape & Cockpit Refit Rework (2026-12-27)

Root cause: the 1943 FM 30-30 card plan was longitudinally compressed and stretched independently to `16.40 × 22.60 m`, which inflated wing chords 5–7% (`91.3 m²` vs `87.6 m²`), widened the fuselage to `2.04 m` (real ovoid ~`1.64 m`), placed the tailplane `0.40 m` too far forward on a `16.06 m` hull, introduced bumpy LE/TE stations (`LE 2.5 / TE 3.9 cm`), and left a `92.5 mm` fin-tip hinge cliff where the rudder stopped flat below the elliptical fin peak.

Key changes in `tools/blender/build_he111.py`, `build_he111_skin.py`, `build_he111_cockpit.py`, `build_he111_h16_stations.py`, and `gunners.json`:
- **Wing & Karman root:** Replaced bumpy traced wing edges with an analytical straight-tapered outer wing (`x = 2.84..10.35 m`, LE `s = 2.97 -> 4.58 m`, TE `7.80 -> 7.35 m`), authentic forward-swept inner Karman root fillet (`x = 1.25..2.84 m`), and C¹ elliptical wingtips (`x = 10.35..11.30 m`).
- **Slim ovoid fuselage & aft tailplane:** Slimmed `FUSELAGE_HALF_WIDTH` from `1.02 m` to `0.82 m` (`1.64 m` max width) while preserving `FUSELAGE_TOP` (`s = 0.32..4.12`) and `PILOT_EYE = (-0.285, 2.260, 0.715)` unchanged; extended the aft tail cone to `s = 16.72 m` (`16.40 m` exact airframe length) and moved the elliptical tailplane `+0.34 m` aft (`TAIL_CENTER_S = 15.32 m`, closed full-chord `TailplaneTip` closing the outer elevator notch).
- **Continuous elliptical fin & rudder:** Built one continuous C¹ elliptical vertical tail (`FIN_MID_Z = 0.86`, `FIN_TOP_Z = 2.58`, `RUDDER_HINGE_S = 15.46`) eliminating the `92.5 mm` crown cliff (`0.0 / 0.3 / 0.2 mm` across LOD0/1/2).
- **Cockpit, stations & 4K PBR skin refit:** Fixed `hull_outer_x` in `build_he111_cockpit.py` to skip horizontal wing-root grazing hits (`|n.x| <= 0.20`), refitted `he111-h16_cockpit.glb` (`0` hull penetrations, `8/8` gate PASS, OpenGL `+Y` normal sign preserved across all 5 cockpit materials), re-seated `waist_l`/`waist_r` gun mounts (`±0.95 m`) and stations to the slimmer flanks, and re-aligned 4K PBR markings, panel seams, wing Balkenkreuz, and Jumo 211F-2 exhaust soot.

| Metric | Before (`4d8e4f98d`) | After (Spec 0138) |
| --- | --- | --- |
| Planform (`measure_planform.py`) | `22.60 × 16.06 m`, area `91.3 m²` (`+4.2%`), `LE 2.5 / TE 3.9 cm` | `22.60 × 16.40 m`, area `86.2 m²` (`-1.6%`), `LE 2.5 / TE 1.7 / L/R 1.9 cm` |
| Chords `0.30..0.95` | `4.62 / 4.54 / 4.40 / 4.08 / 3.79 / 3.42 / 3.11 / 2.71` | `4.46 / 4.40 / 4.08 / 3.77 / 3.48 / 3.15 / 2.83 / 2.45` |
| Independent 3-view overlay (`overlay_drawing.py`, measure-only) | `top 0.861` (`red 4.70 / blue 13.29 m²`), `side 0.887` (`red 3.28 / blue 1.04 m²`) | `top 0.952` (`red 3.12 / blue 2.95 m²`), `side 0.911` (`red 2.62 / blue 0.73 m²`) |
| FM 30-30 card (`blueprint_score.py`, accepted below gate 2026-12-03) | `side 0.928 / top 0.930 / front 0.912` | `side 0.884 / top 0.876 / front 0.916` (card plan was distorted) |
| Fin-tip hinge step (`check_fin_tip.py`, LOD0/1/2) | `92.5 / 92.0 / 91.1 mm` (`look`) | `0.0 / 0.3 / 0.2 mm` (`ok`) |
| Gear audit (`audit_gear.py`) | `PASS` (`poke 0, clash 0, bay_out 119, contact 0.0 mm`) | `PASS` (`poke 0, side 0, clash 0, bay_out 92, hollow 0, contact 0.0 mm`) |
| Cockpit geometry (`check_cockpit_geometry.py`) | `8/8 PASS, 0 defects` | `8/8 PASS, 0 defects`, windscreen boreline `ok` (`139.4 mm` roof, `133.7 mm` margin) |
| Normal maps (`check_normal_maps.py`) | exterior `+1.00`, 5/5 cockpit `+0.99/+1.00` | exterior `+1.00`, 5/5 cockpit `+0.99/+1.00` |
| Take-off golden (`check_takeoffs.py`) | `1084 m, tick 7493, C61FBF077A70A69C OK` | `1084 m, tick 7493, C61FBF077A70A69C OK` (bit-identical) |
