# 0011 — Aircraft roster: all major European-theatre types

**Status:** proposed (systems S1–S2 and wave 1 may start once spec 0006's follow-ups merge)
**Updated:** 2026-12-01
**Area:** flight-model, rendering, art, tools

## Goal

Grow the roster from four aircraft to every major type that flew over Europe in
1943–45, so missions over the `europe-1944` world have the right friends, enemies,
bombers and transports. Each aircraft is built by the spec 0006 recipe (blueprint
loft, scored silhouette, paint as data, authored LODs) and gets a flight-model data set
with a `validation.md`. The list is long, so it is split into tiers, waves and per-aircraft
columns that any agent can resume from this file.

## Current state

| Id | Aircraft | Role | Status |
| --- | --- | --- | --- |
| `spitfire-mk9` | Supermarine Spitfire LF Mk IX | fighter | flyable (spec 0006) |
| `bf109-g6` | Messerschmitt Bf 109 G-6 | fighter | flyable (CC BY-SA 4.0 model) |
| `p51d-25` | North American P-51D-25 | fighter | flyable |
| `ju88-a4` | Junkers Ju 88 A-4 | bomber | model + data; single engine model, no gunners |

The flight model (`src/IronSkies.FlightModel/`) has one `EngineModel` per aircraft
(`enginePowerHp`) and fixed forward `weapons`; there are no turrets, gunners or
multi-engine propulsion. `docs/SPEC.md` §3 keeps the 1.0 scope at three flyable aircraft;
this spec does not change it — it plans the content beyond.

## Tiers

- **A — flyable:** full aero table, engine/propulsion data, cockpit, damage, LOD0–2,
  `validation.md` against published performance (top speed by altitude, climb, turn,
  stall). LOD0 ≤ 22k tris single-engine, ≤ 35k twin, ≤ 45k four-engine.
- **B — AI-flown:** same FDM and data format, validation of top speed/climb/stall only, no
  cockpit; exterior LOD0–2 + impostor. Must hold formation counts: 36 heavy bombers in view
  within the frame budget (impostor beyond 2 km).
- **C — static/background:** LOD1-class model for airfields and parked rows, no FDM.

A type can move up a tier later; its model and data are reused.

## Systems needed before some types (one commit series each)

| # | System | Needed by | Notes |
| --- | --- | --- | --- |
| S1 | Multi-engine propulsion: `engines[]` with position, rotation, power curve, per-engine damage/feathering; asymmetric thrust yaw | all twins and four-engine types (Ju 88 too) | keep single-engine data byte-compatible (absent = today). Implemented 2026-12-01 ([ADR-0012](../adr/0012-multi-engine-propulsion.md)): loader/physics/damage/feather/net+replay/HUD/audio; Ju 88 A-4 on two Jumo 211J (validation re-run, all bands pass). Awaiting orchestrator tick. |
| S2 | Defensive gunners: turret/flexible mounts with arcs, AI gunner with lead and skill, ammo, crew damage | bombers, Bf 110, Mosquito NF no | determinism rules of the FDM apply to the server sim |
| S3 | Jet propulsion (Jumo 004 spool, throttle limits, flame-out) | Me 262, Ar 234 | Implemented 2026-12-02 (`feature/0011-s3-jet-propulsion`): `engines[].type: "jet"` (absent = piston, byte-identical), `JetEngineModel` (spool 15.3 s idle→full, 8.8 kN at 8,700 rpm, σ/ram thrust lapse, fast-throttle/high-altitude flame-out with <4,000 m relight, over-temp seizure, TSFC burn), per-engine flame-out in the snapshot flags byte (ADR-0012 addendum). No aircraft data uses it yet (fixture tests); the Me 262/Ar 234 are later roster tasks. Awaiting orchestrator tick. Orchestrator review (merged): to check when the Me 262 data lands — the altitude lapse is σ¹ (real turbojets lapse nearer σ^0.7–0.8, so high-altitude thrust is pessimistic) and the ram curve 1 − 0.5 M is a first-order estimate: validate both against published Me 262 speed-vs-altitude data; the 0.1/s throttle-rate flame-out limit below 6,000 rpm must be checked against the keyboard/joystick throttle rate so a normal player input does not flame out on every advance. |
| S4 | Formation AI and bomber stream (box formations, station keeping) | tier B bombers | builds on existing AI |
| S5 | Bomb/rocket loadouts as data (bombs, RPs, drop tanks) and release | fighter-bombers, attack aircraft, bombers | |
| S6 | Gliders and towing | Horsa, Waco, Ju 52 tow | low priority |

## Roster (wave = build order; columns below)

Columns per aircraft: **1** drawing sourced + licence checked · **2** blueprint loft, side/top
IoU ≥ 0.93 · **3** paint scheme(s) as data · **4** LODs + damage · **5** FDM data +
`validation.md` · **6** weapons/loadout · **7** cockpit (tier A only) · **8** gallery snapshots
+ in-game review.

### Wave 1 — Normandy 1944 (theatre already built)

| # | Id | Aircraft | Side | Role | Tier | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| W1-01 | `fw190-a8` | Focke-Wulf Fw 190 A-8 | Axis | fighter | A | x | x | x | x | x | x | x | x | SPEC.md open question; main Luftwaffe fighter over Normandy. Built end-to-end on `feature/0011-fw190-a8`: public-domain FM 30-30 A-3 card stretched +0.15 m to the A-8 9.00 m, side/top IoU 0.934/0.950, LOD0 18,418 tris, RLM 74/75/76 III./JG 2 scheme as data, FDM + `validation.md` (641 km/h at 5,950 m, 15.99/12.35/10.29 m/s climb, 184.9 km/h stall, 24.1 s turn), six guns, Revi 16 B cockpit, gallery/integration/snapshots. Orchestrator ticks columns; recipe in `docs/aircraft-playbook.md`. |
| W1-02 | `p47d-25` | Republic P-47D-25 Thunderbolt | Allied | fighter-bomber | A | x | x | x | x | x | x | x | x | Built on `feature/0011-p47d-25` (two DeepSeek passes + orchestrator geometry fix): public-domain AN 01-65BC-2 (25 Nov 1944) razorback general arrangement, masks are flood fills of the drawing's own lines (no typed polygons). D-25 bubble canopy/cut-down spine, no dorsal fillet; the only excluded band is the 4.95 x 0.55 m canopy delta. Side/top/front IoU **0.943/0.939/0.933**. Elliptical wing 12.42 m, fuselage width/top/belly anchored over the whole length (review fix: the rear fuselage had followed the tailplane span and fin). LOD0 21,116 tris, 9.26 MB GLB, 27 MB bundle. FDM 561/665/698 km/h at SL/20k/30k ft, climb 15.9/13.2/11.3 m/s, stall 174 km/h, turn 21.0 s (quoted 25.8 s, noted); 8 × .50 M2 (425 rpg); N-3B cockpit; 366th FG/391st FS A8 ★ K, serial 42-26641 (representative D-25-RE), full-wrap invasion stripes; takeoff 646 m (569 m after the 2026-12-02 gear-spring fix). Bombs/rockets wait for S5. |
| W1-03 | `typhoon-1b` | Hawker Typhoon Mk Ib | Allied | fighter-bomber | A | x | x | x | x | x | x | x | x | Built on `feature/0011-typhoon-1b`: public-domain FM 30-30 (April 1943, page 85) early Typhoon I card, masks are flood fills of the drawing's own lines (close_px 8, no typed `silhouette_polygon`); late Mk Ib bubble canopy, four-blade de Havilland prop and enlarged Tempest tailplane as documented deltas (the only excluded side band is 2.20 x 1.10 m). Side/top/front IoU **0.896 raw / 0.948 band-excluded / 0.944 / 0.930**; LOD0 20,588 tris, 7.2 MB GLB, 21 MB bundle. FDM 637/678/678 km/h at SL/3,810/5,791 m, climb 14.6/13.1/9.5 m/s, stall 147.8 km/h, lift-limited turn 14.4 s; 4 x 20 mm Hispano Mk II (140 rpg); Type G cockpit; 198 Sqn TP-V MN526 (serial on a masked panel below the tailplane line; review fix: it had been hidden behind the tailplane root and the fin root carried the stripes), full-wrap invasion stripes, Sky band/spinner; takeoff 658 m. RP-3 rockets and bombs wait for S5. |
| W1-04 | `ju88-a4` | Junkers Ju 88 A-4 (upgrade) | Axis | bomber | B | x | x | x | x | x | | | x | needs S1 + S2 |
| W1-05 | `b17g` | Boeing B-17G Flying Fortress | Allied | heavy bomber | B | x | x | x | x | x |  | n/a | x | Built on `feature/0011-b17g`, reworked on orchestrator review (new commits on top). **Drawings:** the **T.O. 01-20EF-2 page-2 dimensioned general arrangement** (PD) is the side and plan mask source; the 1950 FM 30-30 B-17G card is a halftone silhouette whose white star/codes punch through the fill (its side mask lost the fin and tailplane, IoU 0.543) and is now a variant/paint cross-check only; the 1949 USAF SAC page supplies the Bendix chin-turret outline and the performance anchors. The T.O. sheet is a general arrangement with internal arrangement detail, not an unusable cutaway: its outer skin is continuous, the cockpit/engine/waist/tailplane cutaways are inked inside their own drawn outlines, the wing-root belly is re-inked where the cutaway leaves it open, and no typed `silhouette_polygon` is used. Side attitude: the dash-dot fuselage datum is horizontal through the nose (no `rotate_deg`); the sloped 6°33' line below it is the printed ground line. The plan is drawn nose-down, so `rotate: +90` (the rejected pass used -90 and built the plan tail-to-nose). **IoU: side 0.932, top 0.949, front 0.392** (front reported only: the sheet draws four 11 ft 7 in propeller discs and the gear down; the score hides them). No variant-exclusion band; the chin turret is small enough at the measured IoU. **Airframe:** wing root chord s 4.55-10.62 (printed 8°9' LE sweepback, TE swept 5° forward, rounded tips), nacelles on the printed axes **±3.22/±6.72 m** with the outer pair 0.5 m aft, tailplane 43'-0" planform at s 17.4-20.7, S-curved dorsal fin/fillet into a rounded cap at z 3.74 (0.356 m full-width bound). 30,474 tris, 5.9 MB GLB, ~5.2 MB textures, ~17 MB bundle; LOD1/2 and impostor rebuilt. Fuselage 2.30 m wide on the drawing (windowed over the wing, nacelles, turrets and fin), chin turret 0.96 m across 0.20 m below the skin, top turret at s 7.1, ball turret at s 10.4, waist windows at s 14.5. **CoG:** T.O. MAC 177.5 in with LE at s 5.07; the normal station is explicitly assumed at 25 % MAC, giving s 6.20 and moving the sim origin 4.30 m forward from the rejected pass. Inner/outer engine arms are [+2.60, ±3.22, 0.52] / [+2.38, ±6.72, 0.44], main contacts [+0.10, ±3.22, 3.75] at drawing s 6.10 under the inboard nacelles, tail [-14.80, 0, 2.05] at s 21.0; inertia (already about CoG), damage/turret/body anchors and paint are re-derived in the new frame. Follow-up fin-mask review (2026-12-03): the 19'-1" diagonal leader, 48'-2.92"/16'-2" cap line, tail extension stubs and sloped ground line were erased; the true open fin interior was inked inside the drawing and the plan mask rechecked. The old model scored 0.835 on this honest mask, the rebuilt S-curved fillet scores 0.932, and the aft fuselage spine is below the fin. The 14.90 m wheelbase and 1.70 m height difference give 6.51° before spring deflection; `GearSupportTests` is green. **Paint:** B-17G-30-BO 42-31909 **"Nine-O-Nine"**, 323rd BS/91st BG, OD 41/NG 43, 91st BG **Triangle-A** on the fin and upper starboard wing, **OR** forward of the star-and-bar and **R** aft with about 0.5 m gaps (star centred on the rear fuselage at s 15.7, z -0.85), fin serial **231909** in USAAF form on both sides (height 0.22 m); no invasion stripes (8th AF four-engine heavies were exempt). **FDM:** unchanged and re-validated: 458.3 km/h at 7,620 m (-0.8 % vs 287 mph), 4.43 m/s climb at 25 t, stall 149.9 km/h (+0.9 %), take-off **1,178 m** at 25,000 kg vs 1,152 m SAC ground run at 30,780 kg (+2.3 % and conservative at the lighter weight). **No pilot-fired guns:** all 13 x .50 wait for S2, bombs for S5; column 6 unticked. Tier B (no cockpit, column 7 n/a); gallery/damage/impostor integrated. Needs S2, S4, S5. Orchestrator review: three rounds — the first pass traced a halftone FM 30-30 page and a reversed plan (IoU 0.543/0.516) after dismissing the T.O. 01-20EF-2 GA as a cutaway; the second (DeepSeek) retraced the T.O. sheet (0.940/0.949) but kept the sim origin 4.3 m aft of the CoG and built a 1.08 m-wide dorsal fin; escalated to Copilot MAI Code 2, which moved the origin to 25 % MAC (s 6.20), re-derived engines/gear/tail wheel, thinned the fin to 0.36 m and spaced the codes (24 min, 50 AI credits). Column 6 waits for S2 (all 13 guns are turret/flexible) and S5 (bombs). |
| W1-06 | `lancaster-b1` | Avro Lancaster B.I | Allied | heavy bomber | B | x | x | x | x | x |  | n/a | x | night bomber; S1, S2, S4. Built on `feature/0011-lancaster-b1`. **Column 1–2:** public-domain US War Department FM 30-30 / BUAER 3 (April 1943) sheet 233 Lancaster card (solid ink silhouette, not a halftone; committed with `.LICENSE`), front/plan/side mask source, masks are flood fills of the drawing's own lines (no typed polygon). Plan drawn nose-up → `rotate: -90` + `flip_y`; side nose-left → `flip_x`; `close_px: 14` seals the rear-fuselage hinge gaps; the side is vertically compressed so `span_m: 5.21` restores sy (lesson 29); measured level (no `rotate_deg`). **IoU side 0.945, top 0.958**, front 0.818 (reported only). Fuselage 1.82 m wide, root chord 4.86 m, nacelles ±3.50/±7.65 m, twin fins ±4.93 m; origin at s 7.19 m (stated 30 % MAC of the 3.765 m MAC whose LE is at s 6.06); three-point stance 4.4° computed from the gear (no published figure found). **Column 3–4:** scheme as data, Bomber Command night: Dark Earth/Dark Green upper, Night (RDM2) sides and undersides, Type B upper-wing and Type A lower-wing roundels, Type C1 fuselage roundel, Type A fin flash, dull red PO-S codes, serial R5868 under the tailplane; no invasion stripes (four-engine heavies exempt); R5868 has no H2S blister. LOD0 25,844 tris, GLB 3.6 MB, textures 2.5 MB, package directory 9.5 MB; LOD1/2 and the 951² impostor built. **Column 5:** four Merlin 24 units on the drawing's axes, 29,484 kg (65,000 lb); 458 km/h at 3,505 m (462 published, −0.8 %), 453 at 4,572 m (+2.4 %), 419 at 5,913 m (+0.2 %), climb 3.67 m/s at 2,804 m (+0.3 % vs 3.66 at 63,000 lb), clean stall 168 km/h (−0.6 %); gear contacts main +0.44 m / tail −10.56 m, stance 4.4°, takeoff 1,218 m to 15 m AGL at 65,000 lb (rotate 51.8 m/s; published 1,420 m to 50 ft at mean weight). No pilot-fired guns (column 6 waits for S2/S5). **Column 7:** n/a (tier B). Orchestrator review: accepted on the first pass (the B-17G lessons were in the brief as gates). Follow-ups: one power curve stands in for the Merlin 24 two-speed supercharger, so sea level is 273 mph vs the published 245 mph (altitude points within ±2.4 %) — split the curve by gear; the 4.4° three-point stance and 30 % MAC CoG are computed/stated, not cited; the tail serial R5868 is ~10 px in the atlas (not legible at gallery distance); no AI opponent/launcher entry (Main.cs was owned by other lanes). Column 6 waits for S2 (all turret guns) and S5 (bombs). |
| W1-07 | `c47` | Douglas C-47 Skytrain / Dakota | Allied | transport | B | x | x | x | x | x | n/a | n/a | x | D-Day drops; invasion stripes; S1. Built on `feature/0011-c47`, reworked on review with new commits on top. Drawing sources unchanged and committed with `.LICENSE`: NASA Dryden EG-0016-01 (PD-USGov-NASA) for the side and plan; the NASA plan is visible-line but does draw both nacelles, so it is the honest top source (the first pass's 0.799 came from hand-set wing/nacelle stations, not a missing nacelle). The FM 30-30 (1954) p. 197 card is committed but not used for the plan: its plan is cut at the page edge and stylises the wing. Masks: prop blades outside the nacelles erased, the tail-cone interior inked, the adjacent front-view wing-tip sliver erased; no typed `silhouette_polygon`, no variant band. Score after the second rework: side **0.931**, top **0.971**, front **0.564** (front reported, not used to bend the model). The side elevation is drawn in the three-point attitude; the cabin-window row measures 9.6° over the horizontal ground line (cabin roof 10.7°, published DC-3 attitude ~10–11°), so `views.side.rotate_deg: 9.6` de-rotates it about the view centre and the top/bottom/width, wing, nacelle and tailplane are re-anchored on the level datum. The levelled airframe puts the fin top at 3.90 m above the datum (2.40 m above the 1.50 m cabin roof; the published 5.16 m is the ground-to-fin three-point height) and the tailplane at 0.85 m near the datum. The nose half-width is re-measured on the plan (0.24 m at s = 1.4 growing smoothly to the 1.245 m cabin), removing the wider-than-cabin cockpit step; the wing-root ridge is removed by dropping the wing under the window line and using only the drawn fillet. Fuselage 2.487 m wide (drawing 2.46 m; the first pass's 2.80 m included the wing-root fillet); nacelles on the ±2.82 m main-gear-spread axes (drawing ±2.87 m), 1.50 m wide, cowl front s = 4.05, spinner tip 3.58; the rear fuselage ends at the drawing's s = 19.30 tail point. Cockpit: stepped flush windscreen and flat side panes (the first pass's box cage removed), astrodome aft. LOD0 16,612 tris, GLB 7.7 MB, bundle 22 MB; LOD1/2 and impostor rebuilt. FDM two R-1830-92: 361 km/h at 2,680 m (+0.3 %), climb 5.59 m/s SL (−2.6 %), stall 115.2 km/h (+1.9 %); engine/gear stations corrected to ±2.82 m, one-engine-out 78 m altitude loss and −5.8° heading in 20 s (bounded-drift test), noted. **Unarmed — n/a**; paratroop/supply drops wait for S5/S6. Tier B: no 3D cockpit (column 7 n/a), gallery/data integration like the Ju 88, no player launcher entry; no AI transport mission is wired yet (S5/S6). Scheme 3X-W / 42-92847, 87th TCS/438th TCG, June 1944: OD 41 upper surfaces and fuselage sides down to a soft demarcation at the wing root, NG belly/lower wing; five 18 in W/B/W/B/W fuselage bands between the cargo door/star and the tailplane LE and chordwise on both wings outboard of the nacelles; star-and-bar on the fuselage sides and upper port/lower starboard wing; 3X on the forward fuselage sides aft of the cockpit windows, W and 292847 on the fin of both sides (IWM American Air Museum: 3X on the nose, W on the fin). Takeoff now runs: **783 m** (29 s) at 10,500 kg against the published ~610 m ground run at 25,000 lb, the gap being the constant-efficiency propeller and the 12 kN per-engine static-thrust cap (the level-speed/climb/stall anchors are unaffected). Static stance 9.51° via `GroundHandlingTests.C47_SettlesOnItsGearNoseUp`; main legs 200 kN/m (0.21 of 0.50 m), tail 120 kN/m (0.23 m), `GearSupportTests` green. The sim origin is moved to the real CoG (as the Ju 88) so the main wheels are ahead of it; engine/gear stations are now [3.05, ±2.82, 0.90] / [2.0, ±2.82, 2.90] / [-9.45, 0, 0.96]. The fuselage star-and-bar is re-centred between the wing TE and the cargo door (u = -8.30 in the shifted frame), scaled 0.67, blue outline clear of the fillet. The Spitfire takeoff remains 832 m; the Ju 88 run in this worktree is stopped by a structure on the departure path under the concurrent R10 build. Orchestrator review fix: after the level re-anchor the fin codes had fallen outside the side projection (z ≤ 2.3 m) and the plan views carried lengthwise rear-fuselage bands at the wrong stations; W/292847 re-placed on the fin, bands around the fuselage at y −5.85…−8.14 in all four views, port cargo-door panel on the model door, de-icer boots along the leading edges, 3X above the nacelle line. Column 6: unarmed — n/a (paratroop/supply drops wait for S5/S6); column 7: tier B, no 3D cockpit — n/a. |
| W1-08 | `b26b` | Martin B-26B Marauder | Allied | medium bomber | B | x | x | x | x | x | x | n/a | x | Normandy bridges; S1, S2. Built on `feature/0011-b26b` (three sessions; the second crashed on a 1773x2164 image read). **Drawings**: AN 01-35E-2 (1945) p.7 general arrangement for the **side** elevation — the fuselage datum measures level (dash-dot fit -0.73 deg, ground line +0.14 deg, vertical extension 0.16 deg off vertical), so no `rotate_deg`; FM 30-30 (April 1943) B-26B/C recognition card for the **plan and front** — a solid silhouette whose longitudinal stations agree with the AN side view. The AN sheet's own plan is not used: it places the wing ~4 m and the fin ~2 m further aft than its side elevation, and its dimension lines/callouts stretch the mask bounding box (the first pass scored 0.817 with the bounding box set by annotation, and per-view ink opening also opened the port wing). Masks: no typed `silhouette_polygon`, no variant band; the AN plan's glazed nose is inked inside its own outline; the card plan is the flood fill of the drawn silhouette and includes both nacelles. **IoU: side 0.932, top 0.944** (front 0.763, reported only — the card front is schematic). Fuselage 2.44 m wide (windows on the wing and tailplane), bombardier glazing a 0.88 m (34.5 in) cone at the tip with solid OD metal aft to the windscreen, root chord 4.24 m (printed 166.749 in), fin top 3.72 m above the thrust line / 1.14 m cabin roof; nacelles on the plan axes ±3.55 m (the sheet's front view prints 3.34 m — recorded disagreement); tricycle gear, nose leg s = 1.85, mains s = 7.15, ground line derived from the printed 258.134 in height (model height 6.555 m). LOD0 21,270 tris (twin budget 35k), GLB 6.1 MB, textures 5.4 MB (4K normal, 4K albedo, 2K AO), package dir 17 MB; LOD1/2 and impostor rebuilt. Paint: B-26B-25-MA 41-31773 **"Flak-Bait"**, 449th BS/322nd BG, 9th AF (the closest documented block to the -55, two missions on D-Day): OD 41 over NG 43, PN-O (0.32 m cap height at z 0.28 m on the flat side), yellow fin serial **131773**, star-and-bar moved aft to s 10.7 (behind the wing trailing edge) on both sides plus upper port/lower starboard wing, full-wrap June 1944 stripes around the rear fuselage (s 12.3-14.6, ahead of the tailplane) and chordwise on both wings (x 6.2-8.5); no group tail band (none documented). FDM two R-2800-43: **457 km/h at 4,572 m (+0.7 %)**, climb **6.07 m/s SL at 75 m/s (-0.5 %)**, clean stall 183.5 km/h at 37,000 lb (matched to the 114 mph landing figure); take-off **1,175 m** vs ~869 m published at 36,000 lb (shared propeller/thrust model; the level anchors are unaffected). Gear: mains 420 kN/m (0.144 m of 0.45, 32 %), nose 200 kN/m (13 %), level tricycle stance `GroundHandlingTests.B26b_SettlesLevelOnItsTricycleGear`, `GearSupportTests` green. **Column 6**: the 4 pilot-fired .50 package guns are implemented (200 rpg, 750 rpm, 870 m/s); the flexible nose gun, the Martin dorsal turret, the waist guns and the Bell tail turret wait for S2; bombs wait for S5. **Column 7 n/a** (tier B, no 3D cockpit). **Column 8**: gallery entry, impostor (880 px side silhouette, 951²), prop disc radius 2.055 m, damage anchors, export include filters. Follow-ups: the card plan is a recognition-card silhouette (rectangular nacelle cowls, straight leading edge) and the AN plan disagrees with its own side elevation, so the planform is the best available 1943 public-domain compromise; the nose planform is blunter than the card; the apparent bright nacelle streaks in the side views are the wing invasion stripes/national insignia at a grazing angle (the nacelle top is plain OD above the NG demarcation, checked by an albedo/UV sample); there is no AI bomber mission for the type yet (S5/S6). Orchestrator review fixes: the first pass glazed 3.1 m of nose with tube frames (a ribbed cage), clipped the `O` at the fuselage shoulder and painted the fin serial as 31773 (fixed by DeepSeek on review); the orchestrator then removed 15 flat "anti-glare" boxes stacked down the curved nose top (a dark washboard in every front view; on an OD airframe the nose top is plain OD 41) and windowed the noisy nose profiles (top s 0–4.2, bottom 0–3.4, half width 0–4.6) onto the measured anchors — side IoU 0.942 → 0.935. A 2026-12-03 mask audit removed the 258.134 in fin-extension band, 64.041 in leaders/arrowheads, tail and nose/cabin callout stubs, then restored only the rounded cap arcs; the old model and rebuilt fin both score 0.932 on the corrected mask, and 131773 stays inside both fin sides. |

### Wave 2 — late war, North-West Europe

| # | Id | Aircraft | Side | Role | Tier | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| W2-01 | `tempest-v` | Hawker Tempest V | Allied | fighter | A | | | | | | | | | V-1 interception |
| W2-02 | `spitfire-mk14` | Supermarine Spitfire F Mk XIV | Allied | fighter | A | | | | | | | | | Griffon; reuses Mk IX tooling |
| W2-03 | `mosquito-fb6` | de Havilland Mosquito FB Mk VI | Allied | fighter-bomber | A | | | | | | | | | wooden twin; S1, S5 |
| W2-04 | `p38j` | Lockheed P-38J Lightning | Allied | fighter | A | | | | | | | | | twin boom; S1 |
| W2-05 | `bf109-k4` | Messerschmitt Bf 109 K-4 | Axis | fighter | A | | | | | | | | | reuses G-6 tooling |
| W2-06 | `fw190-d9` | Focke-Wulf Fw 190 D-9 | Axis | fighter | A | | | | | | | | | reuses A-8 tooling |
| W2-07 | `me262-a1a` | Messerschmitt Me 262 A-1a | Axis | jet fighter | A | | | | | | | | | S3 |
| W2-08 | `bf110-g4` | Messerschmitt Bf 110 G-4 | Axis | night fighter | B | | | | | | | | | S1, S2 |
| W2-09 | `b24j` | Consolidated B-24J Liberator | Allied | heavy bomber | B | | | | | | | | | S1, S2, S4 |
| W2-10 | `halifax-b3` | Handley Page Halifax B.III | Allied | heavy bomber | B | | | | | | | | | S1, S2, S4 |
| W2-11 | `he111-h16` | Heinkel He 111 H-16 | Axis | bomber | B | | | | | | | | | S1, S2 |
| W2-12 | `ju52-3m` | Junkers Ju 52/3m | Axis | transport | B | | | | | | | | | three engines; S1 |
| W2-13 | `ar234-b2` | Arado Ar 234 B-2 | Axis | jet bomber | B | | | | | | | | | S1, S3 |
| W2-14 | `a20g` | Douglas A-20G Havoc / Boston | Allied | attack bomber | B | | | | | | | | | S1, S2 |
| W2-15 | `b25j` | North American B-25J Mitchell | Allied | medium bomber | B | x | x | x | x |  | x | n/a | x | **Built on `feature/0011-b25j` (columns 1–6 and 8; 7 n/a tier B).** Drawing: Wikimedia Commons **CC0 1.0** B-25J three-view (MLWatts, 2012), committed with `.LICENSE` and a 300 dpi raster; the public-domain USAAF **AN 01-60GE-1** (revised 25 December 1944) is the variant/fit cross-check (glazed nose, forward Bendix turret, waist windows, Bell tail turret; 44.3 in Hg take-off setting). Masks are flood fills of the drawing's own lines (no typed polygon; a separate plan clean source erases the side view and the front view's truncated port wing, lesson 20). Side measured level (no `rotate_deg`) but vertically compressed: `span_m 4.06` restores the published 4.98 m height (lesson 29), confirmed by the front view and the detached wheel circles. **IoU side 0.944, top 0.946**, front 0.291 reported only (the front draws the prop discs as closed circles and the gear down). Fuselage 1.94 m, gull wing (4.5° inboard to the ±2.85 m nacelle axes, flat outboard), twin thin fins on the 3.40 m half-span tailplane tips (0.10 m), nacelles 1.35 m, dorsal turret 1.20 m, tail turret 1.00 m. Origin at a stated **25 % MAC** (MAC 2.79 m, LE s 5.01, s_CoG 5.71) — tier B, no cockpit camera; mains s 6.22 under the nacelles, nose s 1.48, level tricycle stance, published height 4.99 m. LOD0 23,356 tris, GLB 6.6 MB, packed textures 5.9 MB, bundle 18 MB (including extracted copies and masters); LOD1/2 and impostor built. The glazed-nose bottom curve is anchored through the whole nose (the detached nose-gear door run at s 1.70 is windowed) so the sill has no 0.17 m pchip step. Paint: **RAF Mitchell III HD358 NO-J, No. 320 (Netherlands) Sqn RAF, 2nd TAF, B.58 Melsbroek, February 1945** — Ocean Grey/Dark Green over Medium Sea Grey, Type C1/C roundels, Type A fin flash, **serial HD358 on the rear fuselage aft of the roundel and ahead of the tailplane leading edge, both sides (IWM CH 20598, 320 Sqn Mitchell II FR209)**, 320 Sqn orange triangle, no invasion stripes; a same-colour code outline closes the Black Ops One stencil slot in O so NO reads NO, not NQ. FDM: two R-2600-92 on the drawn axes, 15,200 kg (33,510 lb); **435.3 km/h at 3,960 m (438 published, −0.6 %), climb 5.52 m/s (5.64, −2.1 %), clean stall 199.2 km/h (200.5, −0.6 %)**, one-engine-out bounded. Column 6: four pilot-fired package guns + one fixed nose gun (300 rpg); flexible nose gun, turrets and bombs wait for S2/S5. **Take-off harness blocked**: the headless autopilot applies a fixed 0.10 elevator, which does not unload the tricycle nose leg in the current ground model (see `validation.md` §Take-off); reported for the core lane. Follow-ups: take-off flap selection/rotation input in the harness, stance/CoG citation (T.O. 01-1B-40 unavailable), AI bomber mission (S5/S6). Orchestrator review: two rounds (serial clipped at the fin edge and moved to the rear fuselage per IWM CH 20598, closed stencil O, smoothed nose sill). **Column 5 left open**: level speed −0.6 %, climb −2.1 %, stall −0.6 % pass, but `--takeoff-test` cannot rotate the tricycle B-25J with the harness's fixed 0.10 elevator (it reaches 65 m/s and hits the departure obstacle) — tick after the harness rotates to a pitch attitude (ground-contact/harness lane). |

### Wave 3 — Eastern Front and Mediterranean

| # | Id | Aircraft | Side | Role | Tier | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| W3-01 | `yak3` | Yakovlev Yak-3 | Allied (USSR) | fighter | A | | | | | | | | | |
| W3-02 | `yak9` | Yakovlev Yak-9D | Allied (USSR) | fighter | A | | | | | | | | | shares Yak tooling |
| W3-03 | `la5fn` | Lavochkin La-5FN | Allied (USSR) | fighter | A | | | | | | | | | radial |
| W3-04 | `il2m3` | Ilyushin Il-2M3 Shturmovik | Allied (USSR) | attack | A | | | | | | | | | rear gunner (S2), S5 |
| W3-05 | `p39q` | Bell P-39Q Airacobra | Allied (USSR) | fighter | A | | | | | | | | | mid-engine |
| W3-06 | `pe2` | Petlyakov Pe-2 | Allied (USSR) | dive bomber | B | | | | | | | | | S1, S2 |
| W3-07 | `ju87d` | Junkers Ju 87 D/G Stuka | Axis | dive bomber / anti-tank | A | | | | | | | | | dive brakes, siren; S2, S5 |
| W3-08 | `mc205` | Macchi C.205 Veltro | Axis (Italy/ANR) | fighter | A | | | | | | | | | |
| W3-09 | `hurricane-2c` | Hawker Hurricane Mk IIc | Allied | fighter-bomber | A | | | | | | | | | Mediterranean/Burma; earlier era |
| W3-10 | `beaufighter-tfx` | Bristol Beaufighter TF.X | Allied | strike fighter | B | | | | | | | | | S1, S5 (torpedo/RP) |
| W3-11 | `sm79` | Savoia-Marchetti SM.79 | Axis (Italy) | bomber | B | | | | | | | | | three engines; S1, S2 |
| W3-12 | `he177` | Heinkel He 177 A-5 | Axis | heavy bomber | B | | | | | | | | | coupled engines; S1, S2 |

### Static and background (tier C, any time)

| # | Id | Aircraft | Notes |
| --- | --- | --- | --- |
| C-01 | `storch` | Fieseler Fi 156 Storch | liaison |
| C-02 | `l4-cub` | Piper L-4 Grasshopper | artillery spotting |
| C-03 | `horsa` | Airspeed Horsa | glider; S6 to tow |
| C-04 | `waco-cg4a` | Waco CG-4A | glider; S6 to tow |
| C-05 | `fw200` | Focke-Wulf Fw 200 Condor | Atlantic; tier B later |
| C-06 | `sunderland` | Short Sunderland | flying boat; Atlantic |
| C-07 | `catalina` | Consolidated PBY Catalina | flying boat |
| C-08 | `stirling` | Short Stirling | glider tug / transport 1944 |
| C-09 | `wellington` | Vickers Wellington | OTU/Coastal 1944 |

## Requirements and constraints

- **Licences (spec 0006 rule):** traced outlines only from CC0/public-domain drawings.
  Candidate sources, to be checked per aircraft and recorded in column 1: US government
  manuals and NACA/USAAF drawings (US federal works, PD); UK Air Publications (Crown
  copyright on published works expires 50 years after publication — confirm per document);
  German/Italian/Soviet manuals only where the PD status is documented on Wikimedia Commons
  or equivalent. A CC BY-SA drawing needs an owner decision (precedent: Bf 109).
- **FDM data:** published sources only (NACA reports, RAE/A&AEE and AFDU trials, USAAF
  performance charts, Rechlin data sheets, manufacturer manuals); every coefficient that is
  an estimate says so in `validation.md`. Determinism rules unchanged; the takeoff test
  of existing aircraft stays at 832 m.
- **Package size:** record LOD0 and texture sizes per aircraft; a four-engine bomber uses the
  shared atlas and a 2K normal map unless the gallery shows a need for 4K.
- **Paint:** schemes are original approximations of official schemes as data; unit codes
  plausible for the date and theatre, cited in the scheme file.
- **Performance:** formation of 36 tier-B bombers + 16 fighters in view at 60 FPS on the
  reference GPU (RX 9060 XT) with impostors; measured with `tools/check_render_perf.py`.

## Plan

1. [x] S1 multi-engine propulsion; Ju 88 migrated to two engines (validation re-run).
   *Notes (2026-12-01):* ADR-0012, `engines[]` loader, per-engine thrust/moment/torque,
   per-engine damage/feathering, snapshot/replay types 9/10 and replay v2, HUD/audio,
   Ju 88 two-engine data and `validation.md`. The four aircraft golden trajectories are
   unchanged when `engines` is absent; Ju 88 before/after and the one-engine-out numbers
   are in `game/assets/aircraft/ju88-a4/validation.md`. Orchestrator ticks this step.
2. [ ] Wave 1 tier A: Fw 190 A-8, P-47D-25, Typhoon Mk Ib (columns 1–8 each).
3. [ ] S5 loadouts (needed by P-47/Typhoon column 6).
4. [ ] S2 defensive gunners and S4 formation AI.
5. [ ] Wave 1 tier B: B-17G, Lancaster, C-47, B-26B; Ju 88 gunners.
6. [ ] Wave 2 (S3 jets before Me 262/Ar 234).
7. [ ] Wave 3.
8. [ ] Tier C statics on airfields (with spec 0010 airfield work).
9. [x] Make the headless takeoff harness deterministic, then use per-aircraft rotation
   speeds without changing the Spitfire's 832 m golden distance.
   - [x] Add an opt-in raw tick trace for controls, frame/fixed dt, gear ground
     samples, obstacle queries/hits and state hash.
   - [x] Remove asynchronous inputs from the takeoff-test path and prove identical runs.
     The test consumes one fixed 1/240 s step per physics callback, prewarms the
     departure obstacle cells, and touches the whole corridor in immediate terrain
     mode; ten Ju 88 runs now have the same fixed-tick failure result.
   - [x] Add per-aircraft rotate speed and record before/after distances.
     `takeoff.rotateSpeedMs` is optional in aircraft JSON and absent means 45 m/s;
     the Ju 88, B-26B and C-47 use 1.15× their take-off-weight/flap stall speeds.

## Acceptance and verification

Per aircraft, the spec 0006 acceptance block (extract, build, validate, IoU ≥ 0.93 side/top,
LODs, import, gallery snapshots, `dotnet test`, `check_licenses.py`) plus:
`validation.md` measured-vs-published table within the tolerances of the existing four
(top speed ±3 %, climb ±5 %, stall ±5 %), and an in-game review screenshot set. Systems
S1–S6 each ship unit tests and keep existing aircraft byte-compatible (absent key = today).
The takeoff harness must produce identical result lines for ten consecutive runs of the
Spitfire, Ju 88, B-26B and C-47 with the Spitfire's 832 m distance unchanged.

Takeoff distance table from this branch (before → after):

| Aircraft | Rotate speed | Before | After |
| --- | ---: | ---: | ---: |
| Spitfire Mk IX | 45 m/s (default) | 832 m / 24 s | 832 m / 24 s |
| P-51D | 45 m/s (default) | 810 m / 22 s | 810 m / 22 s |
| Bf 109 G-6 | 45 m/s (default) | ground fail at 45 s | ground fail at 45 s |
| Fw 190 A-8 | 45 m/s (default) | 880 m / 23 s | 880 m / 23 s |
| P-47D | 45 m/s (default) | 569 m / 22 s | 569 m / 22 s |
| Typhoon Mk Ib | 45 m/s (default) | 658 m / 20 s | 658 m / 20 s |
| Ju 88 A-4 | 51.75 m/s | ground fail at 45 s | ground fail at 45 s |
| B-26B | 58.6 m/s | 1,175 m / 34 s | 1,210 m / 35 s |
| C-47 | 36.8 m/s | 783 m / 29 s | 720 m / 28 s |

## Risks and decisions

- **Drawings are the bottleneck.** Not every type has a PD/CC0 3-view; such aircraft stay in
  column 1 until one is found or the owner accepts a licence (as for the Bf 109).
- **Bombers are systems work, not just art.** Without S1/S2/S4 a B-17 is a flying model with
  no gunners; tier B entries are not ticked in column 5–6 until the systems exist.
- **Scope:** `docs/SPEC.md` 1.0 stays at three flyable aircraft; this roster is the content
  plan beyond it. The SPEC open question "third aircraft" is answered by the P-51D already
  built; Fw 190 A-8 is the first new type.
- Pacific and carrier aircraft are out of scope (the world is Europe).

## Remaining work

Start with step 1 (S1) and W1-01 (Fw 190 A-8 drawing search) after spec 0006's follow-ups
merge.

## Changelog

- 2026-12-02 — per-aircraft takeoff rotation: optional `takeoff.rotateSpeedMs`
  leaves missing aircraft at 45 m/s; 10/10 identical Spitfire (832 m), B-26B
  (1,210 m), C-47 (720 m) and Ju 88 (deterministic 45 s ground failure) runs.
- 2026-12-02 — takeoff determinism harness: one fixed simulation step per physics
  callback plus obstacle/terrain runway prewarm, with 10/10 identical Ju 88 runs.
- 2026-12-02 — takeoff determinism trace: `--takeoff-trace` logs every fixed
  simulation tick (or `--takeoff-trace-every N`), including scheduler dt, controls,
  gear-contact terrain samples, obstacle query/hit counts and the physical state hash.
- 2026-12-02 — W1-07 C-47A columns 1–5 and 8 (6 and 7 n/a: unarmed, tier B): NASA Dryden C-47/R4D side + plan (US federal, PD) with the FM 30-30 card for the front; the side view is drawn in the three-point attitude and is de-rotated 9.6° to the fuselage datum with the new `rotate_deg` blueprint key (absent = byte-identical; published ground angle ~11°); IoU side/top/front 0.931/0.971/0.564 (front reported only); fuselage 2.50 m wide; 16,612 tris. 87th TCS/438th TCG 3X-W 42-92847 "That's All, Brother" in OD 41/NG 43 with June 1944 stripes. 361 km/h at 2,680 m (+0.3 %), climb 5.59 m/s SL (−2.6 %), stall 115 km/h; three-point stance 9.5°, takeoff 783 m at 10,500 kg vs ~610 m published (shared propeller/thrust model). Review took three passes (plan mask without nacelles, 2.80 m fuselage, cage cockpit, grey sides; then the nose-high airframe, wing-root ridge, soft gear; then fin codes outside the side projection and lengthwise plan stripes, fixed by the orchestrator). Follow-ups: the takeoff-test autopilot rotates at a fixed 45 m/s, which makes the Ju 88 run marginal (1,180 m on main, porpoises at the stall edge); C-47 has no AI transport mission or player launcher entry yet (S5/S6).
- 2026-12-02 — Gear support fix: the Ju 88 takeoff test held 0 m/s because its main legs needed 0.51 m static compression on 0.38 m travel (body on the runway); Ju 88 legs 200 kN/m (takeoff now 1,180 m at 10,100 kg), P-47 main legs 82 → 120 kN/m (0.33 of 0.42 m; takeoff 646 → 569 m). New `GearSupportTests` (every aircraft: static compression < 75 % of travel, full-throttle roll > 10 m/s in 10 s). Unblocks the C-47 (W1-07) takeoff test.
- 2026-12-02 — W1-08 B-26B Marauder columns 1–6 and 8 (7 n/a, tier B): AN 01-35E-2 (1945) side elevation, measured level (−0.73°, no `rotate_deg`), FM 30-30 (1943) card for plan and front, both US federal PD; IoU side/top/front 0.935/0.944/0.763 (front reported only); fuselage 2.44 m; 21.3k tris. 449th BS/322nd BG B-26B-25-MA 41-31773 "Flak-Bait" PN-O (fin 131773), OD 41/NG 43 with June 1944 stripes. Two R-2800-43: 457 km/h at 4,572 m (+0.7 %), climb 6.07 m/s SL (−0.5 %); level tricycle stance, mains 420 kN/m; takeoff 1,175 m at 13,500 kg vs ~869 m published (shared propeller/thrust model). Column 6: four pilot-fired .50 package guns; nose/turret/waist/tail guns wait for S2, bombs for S5. New blueprint keys `open_px`/mask opening for thin-line sheets (absent = byte-identical). Review: first run crashed on a 1773×2164 image read (briefs now forbid images > 1200 px); then a 3.1 m ribbed glazed nose, clipped `O`, serial 31773 → 131773; then the orchestrator removed stacked anti-glare boxes and windowed the noisy nose profiles. Follow-ups: card planform is a 1943 recognition silhouette (blunt nose, straight LE); nacelle axes ±3.55 m (plan) vs 3.34 m (printed front); no AI bomber mission yet (S5/S6). 2026-12-03 fin-mask follow-up: corrected side clean removes dimension/callout seals at fin, nose, belly and cabin; honest side/top/front 0.932/0.944/0.763 (old merged model 0.932), fin 0.300 × 3.027 × 2.770 m, takeoff 1,210 m.
- 2026-12-02 — W1-05 B-17G columns 1–5 and 8 (6 waits for S2/S5, 7 n/a tier B): T.O. 01-20EF-2 (B-17F GA, PD) side/plan, measured level (0.17°, no `rotate_deg`), Bendix chin turret added as the G delta; IoU side/top/front 0.940/0.949/0.395 (front reported only); 30.4k tris. 323rd BS/91st BG B-17G-30-BO 42-31909 "Nine-O-Nine" OR-R, Triangle-A, fin 231909, OD/NG, no invasion stripes (the June 1944 order exempted four-engine heavies). Four R-1820-97: 458 km/h at 7,620 m (−0.8 %), stall 149.9 km/h; origin at 25 % MAC, three-point stance 6.5°, takeoff 1,178 m at 25 t vs 1,152 m SAC ground run at 30.8 t. First lane escalated from DeepSeek to Copilot MAI Code 2 after two review rounds (CoG origin, fat dorsal fin). Playbook lesson 28 corrected (a dimensioned GA with internal detail is a usable mask source); tier A/B origin guidance clarified. 2026-12-03 fin-mask follow-up: corrected dimension-line leak, S-curved fillet and rounded cap; honest IoU side/top/front 0.932/0.949/0.392 (old model 0.835), 30,474 tris, fin 0.356 m wide.
- 2026-12-03 — W1-06 Lancaster B.I columns 1–5 and 8 (6 waits for S2/S5, 7 n/a tier B): FM 30-30 (April 1943) sheet 233 card (PD) for all views, level (no `rotate_deg`); IoU side/top/front 0.945/0.958/0.822; 25.8k tris; origin at 30 % MAC (s 7.19). R5868 "S-Sugar" PO-S, No. 467 Sqn RAAF, Waddington, June 1944: Dark Earth/Dark Green over Night, Type B/A/C1 roundels, Type A fin flash, dull-red codes, no invasion stripes. Four Merlin 24: 458 km/h at 3,505 m (−0.8 %), 453 at 4,572 m (+2.4 %), 419 at 5,913 m (+0.2 %), climb +0.3 %, stall −0.6 %; takeoff 1,218 m to 15 m at 65,000 lb. First tier-B type accepted on the first review pass. Follow-ups: two-speed supercharger curve (SL 273 vs 245 mph), cited stance and CoG, legible tail serial.
- 2026-12-03 — W2-15 B-25J Mitchell columns 1–4, 6 and 8 (5 waits for the harness rotation fix, 7 n/a tier B): CC0 MLWatts 3-view (AN 01-60GE-1 cross-check), level, no `rotate_deg`; IoU side/top/front 0.944/0.946/0.291; 23.4k tris; origin at a stated 25 % MAC. RAF 2nd TAF Mitchell III HD358 NO-J, No. 320 (Netherlands) Sqn, Melsbroek, Feb 1945: Ocean Grey/Dark Green over Medium Sea Grey, Type C/C1 roundels, rear-fuselage serial. Two R-2600-92: 435 km/h at 3,960 m (−0.6 %), climb −2.1 %, stall −0.6 %. Pilot-fired guns: four package guns + fixed nose gun; flexible/turret guns wait for S2, bombs for S5. Playbook lessons 38–40 (tricycle takeoff is a harness result; closed stencil O; RAF serials on the rear fuselage).
- 2026-12-02 — W1-03 Typhoon Mk Ib columns 1–8: FM 30-30 (US federal work, PD) early Typhoon I card, canopy delta excluded (2.20 × 1.10 m), four-blade prop and +8 % Tempest tailplane as documented estimates; IoU side (raw/excluded)/top/front 0.896/0.948/0.944/0.930, 20,588 tris; 198 Sqn TP-V MN526 with invasion stripes (review fix: serial hidden by the tailplane, stripes on the fin root, tailplane roots painted); 678 km/h at 3,810 m (−0.2 %), climb 14.6 m/s SL, stall 148 km/h; 4 × Hispano Mk II (140 rpg); takeoff 658 m. Follow-ups: CLmax 1.90 calibrated to an 88 mph stall of uncertain weight; cooling-drag shelf is a fit, not a measured breakdown; the same shared cockpit issues.
- 2026-12-02 — W1-02 P-47D-25 columns 1–8: AN 01-65BC-2 (USAAF, PD) razorback drawing with the D-25 canopy delta excluded (4.95 × 0.55 m); IoU side/top/front 0.943/0.939/0.933 after review (first pass scored against typed polygons and a rear fuselage ballooned to the tailplane span — both fixed, playbook lessons 15 and 19); 21,116 tris; 366th FG A8 ★ K with invasion stripes; 698 km/h at 30,000 ft (+1.1 %), climb 15.9 m/s SL, stall 174 km/h; 8 × .50 M2; takeoff 646 m. Follow-ups: thin main-gear legs; shared cockpit issues (reflector glass renders as an opaque white block on all types, 2D altimeter dial disagrees with the HUD, HUD shows the joystick name with mojibake).
- 2026-12-01 — W1-01 Fw 190 A-8 columns 1–8: FM 30-30 (1943, US federal work, PD) A-3 card stretched +0.15 m to the A-8; IoU side/top/front 0.934/0.951/0.965, 18,418 tris; III./JG 2 white 4 + III. Gruppe bar (review fix: fuselage Balkenkreuz proportions); 641 km/h at 5,950 m (−0.6 %), climb 16.0 m/s SL (−4.8 %), stall 185 km/h; 2 × MG 131 + 4 × MG 151/20; 3D cockpit with Revi 16 B (2D panel stays imperial: no per-aircraft units yet); takeoff 880 m (sim ground model is conservative). `docs/aircraft-playbook.md` added.
- 2026-12-01 — S1 multi-engine propulsion (ADR-0012): optional `engines[]`, per-engine thrust/torque/damage/feathering, net message types 9/10, replay v2; single-engine aircraft byte-identical. Ju 88 A-4 on two Jumo 211J: 483 km/h at 5,300 m (target 470), climb 7.0 m/s, stall 180 km/h; one engine out holds level at 110 m/s with −0.215 rudder trim. Follow-up: the game flies the Ju 88 at 10,100 kg, validation is at 12,500 kg.
- 2026-12-01 — spec created: 44 types in three waves plus tier C, systems S1–S6.
