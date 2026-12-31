# Aircraft reference register

The measured review record (overlays, deviations and the internal sign-off) is
[`aircraft-review-2026-11-28.md`](aircraft-review-2026-11-28.md).

Every reference used for shape, colour or markings is recorded here **before** it
informs a committed asset. Reference images and raw drawings are never committed or
shipped: they live in git-ignored `reference-photos/aircraft/<id>/{blueprints,exterior,cockpit,details}/`
(or the directory named by `IRON_SKIES_REFERENCE_DIR`), while public provenance
(`source_url`, `author`, `license`) stays recorded here and in each aircraft's
`art/aircraft/<id>/blueprint.json`.

Columns: source, what it was used for, licence, shipped (always **no** for reference
photos), and notes.

## Measured dimensions (authoritative for this project)

These come from the sim data in `game/assets/aircraft/<id>/aircraft.json` and public
published dimensions. They override any drawing or photo measurement.

| Aircraft | Span | Length | Height | Wing area | Notes |
| --- | --- | --- | --- | --- | --- |
| Spitfire LF Mk IX | 11.23 m | 9.47 m | 3.86 m | 22.49 m² | four-blade prop; LF = low-altitude Merlin 66 |
| Spitfire F Mk XIVe | 11.23 m (36 ft 10 in) | 9.96 m (32 ft 8 in) | 3.86 m (12 ft 8 in) three-point tail-down; 2.43 m level silhouette | 22.49 m² | Griffon 65, 2,035 hp; five-blade Rotol 3.18 m (10 ft 5 in); enlarged fin/rudder; 2 × 20 mm + 2 × .50; full-span E wing |
| Bf 109 G-6 | 9.92 m | 9.02 m | 2.60 m | 16.10 m² | Erla canopy on late G-6; MG 131 bulges |
| Bf 109 K-4 | 9.92 m | 9.02 m | 2.35 m published tail-down (2.6 m in some summaries); 3.27 m model with the prop/gear | 16.08 m² | DB 605 DB with MW 50; tall wooden fin/rudder; retractable long tail wheel; no G-6 Beulen |
| Ju 88 A-4 | 20.10 m | 14.36 m | 5.07 m | 54.70 m² | twin Jumo 211J; shortened wings vs A-1 |
| P-51D-25 Mustang | 11.28 m | 9.83 m | 4.08 m | 21.83 m² | Packard V-1650-7; laminar wing; bubble canopy |
| Fw 190 A-8 | 10.51 m | 9.00 m | 3.95 m published; 3.05 m modelled over the wheels with the prop disc | 18.30 m² | BMW 801 D-2 radial; bubble canopy; ETC 501 rack |
| Fw 190 D-9 | 10.50 m | 10.20 m | 3.35 m to the fin top in the three-point stance | 18.30 m² | Jumo 213 A-1 inline V-12 in an annular-radiator cowling; 3-blade VS 111 propeller 3.5 m; enlarged Ta 152-type fin/rudder; late blown Erla hood; 2 × MG 131 + 2 × MG 151/20 |
| P-47D-25-RE | 12.42 m | 11.00 m | 4.32 m published (14 ft 2 in); secondary summaries quote 4.47 m (14 ft 8 in, the P-47N figure) | 27.87 m² | R-2800-59 with turbo; Curtiss Electric 3.71 m paddle prop; bubble canopy, no dorsal fillet |
| Hawker Typhoon Mk Ib (late 1944) | 12.67 m (41 ft 7 in) | 9.73 m (31 ft 11½ in) | 4.66 m published (15 ft 4 in) | 25.92 m² (279 ft²) | Napier Sabre IIA/IIB H-24, 2,180–2,200 hp; four-blade de Havilland 4.27 m (14 ft) prop; chin radiator; bubble canopy; enlarged Tempest-type tailplane |
| Hawker Tempest V (Series 2, 1944) | 12.50 m (41 ft 0 in) | 10.26 m (33 ft 8 in) | 4.90 m (16 ft 1 in) to the propeller tip in the rigging position; 4.52 m (14 ft 10 in) tail-down to the fin | 28.06 m² (302 ft²) gross including the centre section; the drawn exposed planform is ≈22 m² | Napier Sabre IIA/IIB/IIC H-24, 2,180–2,260 hp; four-blade de Havilland/Rotol 4.27 m (14 ft) prop; thin H.14/14/37.5 laminar wing (14.5 % root, 10 % tip); chin radiator; bubble canopy; enlarged fin/tailplane with a dorsal fillet; wide-track (4.88 m) Dowty levered gear |
| Douglas C-47A-DL/-DK Skytrain | 29.11 m (95 ft 6 in) | 19.43 m (63 ft 9 in) | 5.16 m (16 ft 11 in) | 91.70 m² (987 ft²) | two Pratt & Whitney R-1830-92 Twin Wasp, 1,200 hp take-off; Hamilton Standard three-blade constant-speed prop, 3.505 m (11 ft 6 in); C-47A = 24 V electrical system (external airframe unchanged from the C-47) |
| Martin B-26B-55-MA Marauder | 21.64 m (71 ft 0 in) | 17.75 m (58 ft 3 in); drawing 17.726 m (697.892 in) | 6.55 m (21 ft 6 in); drawing 258.134 in = 6.557 m to the ground | 61.2 m² (659 ft²) | two Pratt & Whitney R-2800-43 Double Wasp, 2,000 hp take-off; Curtiss Electric four-blade prop, 4.11 m (13 ft 6 in); long wing (71 ft) from B-26B-10, tall fin, tricycle gear |
| Boeing B-17G-30-BO Flying Fortress | 31.62 m (103 ft 9 in) | 22.78 m (74 ft 9 in) with the standard (stinger) tail turret; 22.66 m (74 ft 4 in) with the later Cheyenne turret | 5.82 m (19 ft 1 in) to the fin top in the three-point stance | 131.9 m² (1,420 ft²) | four Wright R-1820-97 Cyclone, 1,200 hp take-off, turbosupercharged; Hamilton Standard three-blade 3.53 m (11 ft 7 in); Bendix chin turret; standard tail turret on the -30-BO (Cheyenne from the -80-BO); three-point ground angle ~6.5° nose-high |
| Avro Lancaster B.I | 31.09 m (102 ft 0 in) | 21.18 m (69 ft 6 in); some summaries quote 21.13 m (69 ft 4 in) | 6.25 m (20 ft 6 in) to the fin top in the three-point stance | 120.5 m² (1,297 ft²) gross including the centre section; 111.9 m² (1,205 ft²) nett | four Rolls-Royce Merlin XX/22/24, 1,460–1,640 hp take-off; de Havilland Hydromatic three-blade 3.96 m (13 ft 0 in); FN5 nose, FN50 mid-upper and FN20 tail turrets; fixed tail wheel, mains retract into the inboard nacelles |
| Heinkel He 111 H-16 | 22.60 m (74 ft 2 in) | 16.40 m (53 ft 10 in) | 4.00 m (13 ft 1 in) to the fin top in the three-point stance | 87.6 m² (943 ft²) | two Junkers Jumo 211F-2, 1,340 PS (986 kW) take-off; VDM three-blade 3.50 m prop; glazed "Bugkanzel" nose with the offset MG FF, dorsal MG 131, ventral Bola gondola with MG 81Z; single thin fin |
| Junkers Ju 52/3m g4e/g7e | 29.25 m (96 ft 0 in) | 18.90 m (62 ft 0 in) | 4.50 m (14 ft 9 in) in the low published figure; 5.55 m (18 ft 3 in) and 6.10 m (20 ft 0 in) also published; the ONI drawing measures 5.89 m fin-top to main-wheel bottom | 110.5 m² (1,189 ft²) | three BMW 132 radials, 830 PS (610 kW) each in the g7e (BMW 132T), two-blade fixed-pitch props; corrugated duralumin skin; full-span "double wing" flaps/ailerons; fixed unspatted main gear and tailwheel; dorsal MG 15/MG 131 |
| Douglas A-20G-20-DO Havoc | 18.694 m (61 ft 4 in) | 14.630 m (47 ft 11 7/8 in) | 5.36 m (17 ft 7 in) to the fin top in the tricycle stance | 43.18 m² (464.8 ft²) | two Wright R-2600-23 Cyclone 14, 1,600 hp take-off / 1,400 hp at 10,000 ft; Hamilton Standard three-blade 3.51 m (11 ft 6 in) prop; shoulder wing, tall single fin, tricycle gear; A-20G-20-DO with six fixed .50 nose guns and the Martin 250CE dorsal turret |
| North American B-25J-25-NC Mitchell | 20.60 m (67 ft 7 in) | 16.13 m (52 ft 11 in) — glazed-nose tip to the tail-gun muzzles | 4.98 m (16 ft 4 in) to the fin top on the tricycle gear | 56.7 m² (610 ft²) gross including the centre section; the drawn planform (nett) is ≈54 m² | two Wright R-2600-92 Double Cyclone, 1,700 hp take-off; Hamilton Standard three-blade 3.84 m (12 ft 7 in) prop; gull wing (±5° inboard dihedral, flat outboard), glazed nose, forward Bendix dorsal turret, twin fins on the tailplane tips, Bell M-7 tail turret; four fixed fuselage package guns + one fixed and one flexible nose gun |
| Messerschmitt Bf 110 G-4/R6 | 16.27 m (53 ft 4¾ in) | 12.07 m (39 ft 7¼ in) airframe; 13.05 m over the FuG 220 SN-2 array | 4.18 m (13 ft 9 in) tail-down to the fin top | 38.4 m² (413 ft²) | two Daimler-Benz DB 605B-1 inverted V-12, 1,475 PS take-off; VDM three-blade prop; two-seat C-1 planform with the G-4 three-crew greenhouse, single fin/rudder (not twin fins), flame-damper exhausts, SN-2 "Hirschgeweih" nose array and 2 × MG 151/20 + 2 × MK 108 (G-4/R6) plus rear MG 81Z |
| Messerschmitt Me 262 A-1a | 12.60 m (41 ft 4 in; published 12.51–12.65 m) | 10.60 m (34 ft 9 in) | 3.83 m (12 ft 7 in) to the fin top on the tricycle gear | 21.7 m² (234 ft²) | two Junkers Jumo 004B-1 turbojets, 8.8 kN static each; four MK 108 30 mm; W.Nr. 500071 "White 3", 9./JG 7, April 1945; R4M "Orkan" racks |

Body origin is the CoG in `aircraft.json` gear geometry, not the ground. In Blender:
nose **+Y**, up **+Z**, right **+X**, metres. Export converts to Godot **−Z forward**.

## Spitfire LF Mk IX

### Hero cockpit (spec 0016)

High-back Merlin 66 LF Mk IX with the **Mk II reflector sight**, not the later
Gyro Mk II fit. Exterior LODs retain their original hood; the pilot view uses
a higher-resolution replacement hood and windscreen.

| Source | Use | Licence | Shipped |
| --- | --- | --- | --- |
| Air Ministry, [A.P.1565J, P & L, *Pilot's Notes for Spitfire IX, XI & XVI*](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/spitfire-ix-xi-xvi.pdf), 2nd edition, Part V figs. 1–3 | Fig. 1 panel hierarchy/controls; figs. 2–3 port/starboard trim, quadrant, gear gate, plumbing and pedals | Air Ministry original; linked scan for reference only | no |
| RAF official photographer, [IWM CH 3349](https://www.iwm.org.uk/collections/item/object/205444225), wartime close cockpit view | Compass mount, relative depth of the throttle, pedals, panel and sight support; layout authority remains the Mk IX notes | IWM Non-Commercial, private reference only | no |
| RAF official photographer, [IWM CH 1205 annotation](https://www.iwm.org.uk/collections/item/object/205441746) | Corroborates groupings, reflector-era fit and control names; not a Mk IX scale drawing | IWM collection, reference only | no |
| Jan Suchý, [`Kbely_museum_spitfire_310.jpg`](https://commons.wikimedia.org/wiki/File:Kbely_museum_spitfire_310.jpg) | Slim hood bow, bulged Perspex, and frame-to-skin transition; restored airframe, not a 1944 equipment authority | Public domain | no |
| Flt Lt Woodbine, `CNA2829`, 601 Squadron at Venafro, May 1944 | Period installation cross-check from the tail; not useful for panel colours | Public domain | no |
| Ad Meskens, PH-OUQ Antwerp walkaround, frames 11 and 14 | Restored canopy/airframe junction and finish comparison; do not copy this restored hood fit | CC BY-SA 4.0 | no |

The monochrome AP panel shows a dark main instrument board and separate dark
blind-flying plate, not a green panel. It cannot establish exact paint hues.
The LF IX uses near-black crackle and a slightly darker plate against
cockpit-green alloy structure as an interpretation, not a paint-chip match.

### Exterior

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `Category:Supermarine Spitfire Mk IX` — https://commons.wikimedia.org/wiki/Category:Supermarine_Spitfire_Mk_IX | walkaround, panel lines, gear bays, cockpit | varies per file (CC BY-SA / PD) | no | check each file page before download |
| Wikimedia Commons, `Category:Supermarine Spitfire cockpit` | instrument layout, seat, harness | varies | no | |
| San Diego Air & Space Museum, Flickr Commons — https://www.flickr.com/photos/sdasmarchives/ | period colour photos, camouflage | "no known copyright restrictions" | no | verify per photo |
| Imperial War Museums collection — https://www.iwm.org.uk/collections | period photos, markings | often IWM Non-Commercial | no | reference only; do not redistribute |
| The Spitfire Site, walkaround section — https://spitfiresite.com/ | detail photos | site copyright | no | link only |
| `wwiiaircraftperformance.org` Spitfire Mk IX pages | performance cross-check | varies | no | not a shape source |

Shape notes:

- Elliptical planform with a straight trailing edge inboard and a curved leading edge;
  washout toward the tip.
- Thin, slightly gull-ish wing/fuselage fairing; radiator and oil cooler under the
  starboard/port wing respectively (confirm per airframe before modelling).
- Four-blade Rotol propeller, pointed spinner; later Mk IXs used a pointed rudder.
- "Malcolm" hood is a common field modification; the standard framed canopy is the
  safer default for a generic LF IX. Pick one and state it in the asset metadata.
- Camouflage: RAF day fighter — dark green / ocean grey upper, medium sea grey lower,
  sky spinner and codes, Type C1 roundels on upper wings and fuselage. Generic
  squadron codes, no specific pilot's initials.

Silhouette overlays (measured 2026-11-27):

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `File:Supermarine Spitfire Mk Vb 3-view.svg` — https://commons.wikimedia.org/wiki/File:Supermarine_Spitfire_Mk_Vb_3-view.svg | side/top planform overlay for the Spitfire blockout | **CC0** (Marek Cel) | no | Mk Vb, not Mk IX: use the wing planform and tail, not the nose/canopy |
| Wikimedia Commons, `File:Spitfire MKIX.jpg` — https://commons.wikimedia.org/wiki/File:Spitfire_MKIX.jpg | Mk IX nose, spinner, 4-blade prop and canopy side profile | **CC BY-SA 3.0** (B. Huber) | no | reference-only; the overlay is a local review artifact, never committed |

The Mk Vb drawing and the Mk IX profile are scaled to the authoritative span/length
and overlaid with `tools/blender/render_silhouette.py`. Measured 2026-11-28 after the
hero pass: span 11.23 m, length 9.47 m (exact; the rudder trailing edge was trimmed
0.08 m to reach it), height 3.32 m with the prop disc and gear up. The side view matches
the drawing along the fuselage within a few centimetres; the top view's outer-wing chord
is within ~0.2 m and the root is ~0.3 m narrower, which is the Mk Vb's wing-root fairing
rather than a planform error (the blockout's wing area is 22.5 m² against the published
22.49 m²). The silhouette sheet is `docs/media/aircraft/spitfire-mk9-silhouette.jpg`.

### Hero pass intake (2026-11-28)

Hero-pass reference photos were downloaded to the git-ignored
`reference-photos/spitfire-mk9/` (licence-filtered via
`tools/fetch_reference_photos.py`); none of these files are committed. Sources and
licences, as recorded in `reference-photos/spitfire-mk9/manifest.json`:

| File | Source | Licence | Author | Use |
| --- | --- | --- | --- | --- |
| `Antwerp_Supermarine_Spitfire_Mk_IX_PH-OUQ_02/03/04/05/08/11/12/13/14/15/16/18/19.jpg` | Wikimedia Commons, PH-OUQ walkaround (Antwerp, 2019) | CC BY-SA 4.0 | Ad Meskens | whole-aircraft shape, nose/spinner, exhausts, radiator bath, oil cooler, chin intake, canopy framing, gear doors |
| `IWM_Duxford_..._PV_202_-_geograph.org.uk_-_7102705.jpg` | Wikimedia Commons (geograph) | CC BY-SA 2.0 | Michael Garlick | taxi/gear/stance reference |
| `IWM_Duxford_..._PV_202_-_geograph.org.uk_-_7102761.jpg` | Wikimedia Commons (geograph) | CC BY-SA 2.0 | Michael Garlick | taxi/gear/stance reference |
| `A_ground_crewman_helps_a_pilot_..._CNA2829.jpg` | Wikimedia Commons (RAF official photograph) | Public domain | RAF official photographer (Flt Lt Woodbine) | period 1944 Mk IX (titled Mk VIII in the source title; airframe is a Mk IX-type) cockpit/fuselage reference |

### Showcase rebuild (2026-12-06)

Approved by owner decision (2026-12-06) as the showcase photoreal aircraft. Rebuilt from the
CC0 1.0 Spitfire LF Mk IXc MH434 base mesh (`art/reference-models/spitfire-mk9-mh434-mgg8/`,
`mgg8` / Sketchfab `c6ff47dfb3b245c69edf68850a95133d`) via `tools/blender/build_spitfire.py`
and newly painted at 4K PBR via `tools/blender/build_spitfire_skin.py` (Protected, ADR-0015).

- **Audit vs authoritative dimensions (`aircraft.json`):** span **11.2296 m** vs 11.23 m
  (−0.004%), length **9.4656 m** vs 9.47 m (−0.046%), 3-point height **3.8945 m** vs 3.86 m
  (+0.89%), prop diameter **3.28 m** vs 3.27 m (+0.31%), wing dihedral 5.77° vs 6.0°, root
  thickness 13.5% → tip 9.9%.
- **Silhouette vs CC0 Mk Vb drawing (`tools/blueprint_score.py`):** top IoU **0.938** (p95
  46.5 cm, down from 109.0 cm), side IoU **0.909** (at 10.95° thrust datum; 0.924 at 10.0° —
  delta is the Mk IX's forward Aero-Vee chin intake and shallower twin underwing radiators).
- **Variant & markings choice:** LF Mk IXc C-wing (inboard 20 mm Hispano Mk II + teardrop
  blister, outboard stub plug, 4×.303 ports), full-span elliptical tips (matching `aircraft.json`
  11.23 m), Merlin 66 with 6 tubular ejector stubs/side, long Aero-Vee chin intake, symmetric
  twin underwing radiators, framed sliding hood. **Rudder verification (2026-12-06 r2):**
  Retained MH434's **standard rounded rudder** after verifying MK392's Form 78 Movement Card
  (`http://www.airhistory.org.uk/spitfire/p070.html` / `https://www.allspitfirepilots.org/aircraft/MK392`):
  MK392 (CBAF Contract B981687/39, LF Mk IX, Merlin 66) was completed in early February 1944,
  delivered to 8 MU on **12 February 1944** and issued to 441 Sqn RCAF on **13 March 1944**,
  with no MU return prior to 27 July 1944. Surviving wartime photographs of MK392 (IWM `CL 604`
  and colour transparency `TR 2145`, Bazenville, 31 July 1944) show only the forward fuselage
  and wing; no primary photograph establishes a pointed broad-chord rudder on MK392 in May 1944,
  and its early-February 1944 CBAF production date precedes general factory rollout of the
  pointed rudder on late-1944 Mk IXs (consistent with Spitfire historian consensus and standard
  rounded-rudder fit). Painted as **MK392 `JE-J`** (W/C J.E. Johnson, 144 RCAF Wing, 83 Group,
  2nd TAF) in **late May 1944 (pre-D-Day)** RAF Temperate Day Fighter Scheme (Ocean Grey / Dark
  Green over Medium Sea Grey, Sky spinner and 18-in fuselage band, yellow outer leading edge,
  Type C1 fuselage / Type B upper-wing / Type C underwing roundels, Type C fin flash, solid
  squared RAF `JE-J` / `MK392` codes). **No invasion stripes:** SHAEF/AEAF Operation Overlord
  identification stripes took effect overnight 5/6 June 1944.
- **Additional scratch-only visual cross-checks (never committed/shipped):**
  - RAF official photograph `CL604` & colour transparency `TR2145` (Wikimedia Commons, Public
    Domain): W/C J.E. Johnson's MK392 `JE-J` in July 1944 — leading-edge/fastener wear, wheel-well
    plumbing/ribs, cowling satin sheen, and RAF Day Fighter colours cross-check.
  - RAF official photographs `CL1451` (412 Sqn RCAF, Oct 1944), `CL723` (2nd TAF Normandy 1944),
    `CL186` (403 Sqn RCAF, Normandy, 19 June 1944), and `CL88` (Wikimedia Commons, Public Domain)
    — operational 1944 2nd TAF weathering, Merlin 66 exhaust plumes, weathered markings, spinning
    propeller blur, and undercarriage leg/brake-line/tyre cross-checks.
  - Wikimedia Commons CC BY 4.0 walkaround photos of Spitfire LF Mk IXc MH434 (Duxford 2024)
    and Spitfire Mk IX MJ755 — surface gloss, panel seam subtlety, exhaust staining and cowling
    fastener cross-checks.
- **Phase 2 cockpit:** `art/reference-models/spitfire-cockpit-alexios/` was inspected and
  **excluded** due to War Thunder Dagor Engine node naming (`vehicle#cockpit`, `blister1`,
  `uk_gauge_*`). Iron Skies' 100% original `build_spitfire_cockpit.py` was refitted directly
  to MH434's exterior `Canopy` BVH (`glazing_fit` 0.11 mm, `frames_hug_glass` 5.25 mm,
  `pilot_clearance_view` 244.19 mm, 0 defects) and upgraded with AP 1565J dial redlines,
  padded leather crash pad, hooded floodlight lamps, sight dimmer/spare bulb boxes, compass
  deviation card, canopy jettison ball, and dedicated `spitfire_cockpit_finish.gdshader`.
- **Round-3 seated 1944 RAF fighter pilot (`build_spitfire_pilot.py`, Protected ADR-0015):**
  100% original procedural Blender geometry exported as its own node (`spitfire-mk9_pilot.glb`
  at LOD0: 6,340 tris / 324 KB, range 0–160 m; `spitfire-mk9_pilot_lod1.glb` at LOD1: 2,218
  tris / 178 KB, range 140–520 m; dropped at LOD2 > 520 m; hidden in cockpit view). Seated in
  the exterior cockpit tub with verified clearances (`canopy_clear=99.1 mm`,
  `crown_gap=100.7 mm`, `headrest_gap=10.1 mm`, `hero_glazing_clear=71.9 mm`, `outside=0`).
  Kit cross-checked against scratch-only open-licence photographs (never committed/shipped):
  - RAF official photograph IWM `CNA 1979` (Wikimedia Commons `File:Squadron_Leader_L_C_Wade,_commanding_No._145_Squadron,_sitting_in_the_cockpit_of_his_Supermarine_Spitfire_HF_Mk_VIII_at_Triolo_landing_ground,_south_of_San_Severo_in_Italy,_12_November_1943._CNA1979.jpg`, Public Domain — Crown copyright expired): Type C helmet ear cups, Mk VIII goggles, Type G oxygen mask + corrugated hose, Mae West over battledress, seated Spitfire cockpit height.
  - RAF official colour transparency IWM `TR 1539` (Wikimedia Commons `File:Supermarine_Spitfires_of_the_Royal_Air_Force_in_Italy,_January_1944_TR1539.jpg`, Public Domain — Crown copyright expired): 1941-pattern Mae West faded mustard-buff canvas hue, RAF blue-grey wool serge battledress, aviator scarf, leather gloves, Type G oxygen mask hose.
  - RAF official photographs IWM `CL 784` (No. 602 Sqn Spitfire cockpit, Public Domain), `CL 552` (2nd TAF Spitfire cockpit seating/oxygen hose, Public Domain), and `CNA 2829` (No. 601 Sqn Mk IX, May 1944, Public Domain): seated head/shoulder relation to Spitfire canopy sill and headrest.
  - Auckland War Memorial Museum `AM 2013.50.1-1` (Wikimedia Commons `File:Helmet,_flying_(AM_2013.50.1-1).jpg`, **CC BY 4.0**): colour & hardware cross-check for Type C brown leather helmet, pale chamois lining, RAF blue-grey painted brass Mk VIII goggles with chrome bezels, and olive-sage Type G rubber oxygen mask + Type 48 mic housing.

- **Round-4 hero cockpit interior rebuild (`build_spitfire_cockpit.py`, `spitfire_dial_atlas.py`, `SpitfireCockpit.cs`, `spitfire_cockpit_finish.gdshader`, `spitfire_canopy_glass.gdshader`, Protected ADR-0015):**
  100% original procedural geometry, dial/placard atlas, and shaders; zero third-party 3D cockpit models or textures used.
  - **Consulted open-licence cockpit evidence (scratch-only, never committed/shipped):**
    - Air Ministry, [A.P. 1565J, P & L, *Pilot's Notes for Spitfire IX, XI & XVI*](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/spitfire-ix-xi-xvi.pdf), 2nd edition, Part V Figs. 1–3 (UK Crown copyright expired; reference scan only): authoritative layout of blind-flying six-pack sub-panel (#6), Mk II reflector sight (#8–#9), port panel (magneto switches #1, undercarriage UP/DOWN indicator #2, oxygen regulator #3, nav lamps #4, flap lever #5, elevator trim indicator #24, triple brake gauge #25), starboard panel (RPM #12, supercharger test/warning #13/#15, boost #14, coolant temp #16, oil temp #17, fuel pressure warning #18, fuel contents #19, vertical edgewise oil pressure #20), lower panel (starter/booster #21/#22, floodlight dimmers #23), port sidewall (crowbar #26, rudder/elevator trim wheels #27/#30, door catch #29, throttle/prop quadrant #31/#33/#35, VHF radio #36, map case #44), and starboard sidewall (undercarriage selector drum #52, emergency lowering #56, oxygen supply cock #65).
    - RAF official photograph IWM `CL 854` (Wikimedia Commons `File:Ferranti_Mark_IID_gyroscopic_gunsight_mounted_in_a_Supermarine_Spitfire_Mk_IX_of_No._127_Wing_RAF_at_B2-Bazenville,_Normandy,_17_August_1944._CL854.jpg`, **Public Domain** — Crown copyright expired): documents No. 127 Wing's Spitfires receiving the Ferranti Mk IID GGS on **17 August 1944**, establishing that MK392 in **late May 1944** (pre-D-Day) still carried the **Mk II* Reflector Gunsight**, not the GGS Mk IID.
    - Prague-Kbely Aviation Museum Spitfire LF Mk IX (Wikimedia Commons `File:Spitfire_cockpit.jpg` and `File:Spitifire_controls.jpg`, **Public Domain**): flat-section riveted alloy windscreen and sliding hood frames, sliding hood rail, satin-black panel sheen and depth, copper/brass hydraulic plumbing, circular black "CHASSIS UP/DOWN" selector drum, spade-grip firing button housing and braided pneumatic column hoses. (Note: Kbely's later GGS Mk II and post-war grey seat cushion are documented museum differences and are not copied over the May 1944 Mk II* / SRBP seat fit.)
    - Fantasy of Flight Spitfire Mk XVI cockpit walkaround, 19 Feb 2010 (Wikimedia Commons, **CC BY 2.0**, sharing the Mk IX/XVI AP 1565J cockpit structure):
      - `File:Supermarine_Spitfire_Mk.XVI_Cockpit_instruments_forward_FOF_19Feb2010_(14404253177).jpg`: arched-crest raised blind-flying sub-panel, Mk II* reflector sight (`STORES REF N° 8B/2361`, twin scalloped range/wingspan drums, coiled power lead, bolted crossbar under the riveted green bulkhead arch), reddish-brown Bakelite rims on Boost/Oil Temp/Radiator Temp, vertical Oil Pressure gauge, UP/DOWN undercarriage indicator with 6-lobed dimmer knob, hinged starter/booster safety covers, Ki-Gass primer, fuel cock.
      - `File:Supermarine_Spitfire_Mk.XVI_Cockpit_Hud_and_windscreen_FOF_19Feb2010_(14404028860).jpg`: heavy cast/extruded alloy armoured-windscreen arch frame with hex bolts, bolted quarter-light splice plates, upper curved Perspex header pane, riveted hood bow, Mk II* pebbled-leather forehead crash pad, contoured vertical sight ears, visible green-tinted polished combiner glass edge.
      - `File:Supermarine_Spitfire_Mk.XVI_Cockpit_Instruments_LSide_FOF_19Feb2010_(14588468684).jpg`: RAF Interior Grey-Green sidewall tone, deeply scalloped elevator trim wheel + `NOSE DOWN / NOSE UP` plate, scalloped rudder bias knob, lightening-hole structural frame bar, switch/fuse boxes, green map box.
      - `File:Supermarine_Spitfire_Mk.XVI_Cockpit_Instruments_RSide_FOF_19Feb2010_(14610767793).jpg`: starboard circular black `CHASSIS ← UP / DOWN →` undercarriage selector drum on machined alloy bracket, brown Bakelite handles, copper/brass piping, ribbed light-alloy rudder pedals.
      - `File:Supermarine_Spitfire_Mk.XVI_LRearCockpit_FOF_19Feb2010_(14588811344).jpg`: port access door inner ribs and crowbar stowed in spring clips (restored red crowbar not copied; wartime dark gunmetal/black retained), windscreen/hood sill junction, bulged hood and streamlined rear-view mirror.
  - **Excluded sources:** `art/reference-models/spitfire-cockpit-alexios/` (deleted War Thunder rip — excluded); Wikimedia Commons CC BY-SA / GFDL cockpit sets (`Supermarine Spitfire F I` 50100396898–50101203647, `SpitfireMk26b.jpg`, `19-5410 Supermarine Aircraft Spitfire Mk26B`) excluded due to share-alike/GFDL licences or scale replica airframes; no third-party 3D cockpit models consulted.
  - **Decisions for MK392 (late May 1944):**
    - **Gunsight:** Reflector Gun Sight Mark II* (`8B/2361`), collimated warm tungsten-amber reticle (central pip + 0.042 rad ring + horizontal stadia bars & vertical ticks) locked to aircraft boresight on the tilted combiner glass.
    - **Interior colour:** RAF Interior Grey-Green (BS381C No. 283) — dull, greyed sage-green calibrated against outdoor daylight captures (`fof_windscreen.jpg`, `kbely_cockpit.jpg`) so midday blue sky IBL stays in muted sage-grey (`H ≈ 95–108°`, `S ≈ 12–19%`) rather than pastel mint, with darker painted-metal inner flanges (`CockpitFrameFlange`) and bare-alloy chipped edge wear along exposed frame flanges, hood rails, and footwell heel tracks.
    - **Instrument panel & engine-gauge bezels:** Satin charcoal-black main panel with slightly deeper raised arched-crest blind-flying sub-panel, white Air Ministry stencils, and zero crushed-black void in noon or dawn lighting. Per AP 1565J Fig. 1 (slim mid-tone flush bezels on #14 Boost, #17 Oil Temp, #16 Radiator Temp), Prague-Kbely Mk IX (dark brown-maroon phenolic Bakelite Boost bezel, slim dark Rad Temp bezel), and Fantasy of Flight Mk XVI (`14404253177` / `14610767793`, slim ~3.5 mm dark walnut-brown phenolic Bakelite bezels on all three 2¼-inch small-case engine gauges), Boost/Oil Temp/Coolant use slim, low-profile dark walnut-brown phenolic Bakelite bezels — never thick bright red rings.
- **Round-6 living cockpit controls, live mirror, & pilot-eye life (`SpitfireCockpitMotionModel.cs`, `SpitfireCockpit.cs`, `spitfire_cockpit_mirror.gdshader`, `build_spitfire_cockpit.py`, Protected ADR-0015):**
  - **Control column & spade grip (A.P. 1565J, Prague-Kbely `Spitifire_controls.jpg`, Fantasy of Flight `14404253177`, Supermarine/RAE linkage):** pitch pivots the tubular `ControlColumn` fore/aft about its floor bearing (`±18°`, 36° total within the cited 22°–40° Spitfire pitch range; ~±136 mm at the grip top); roll pivots only the `SpadeGrip` laterally about the articulated column-top hinge pin (`±30°`, 60° total arc, driving the internal chain-and-sprocket aileron linkage).
  - **Rudder pedals (Prague-Kbely & FOF starboard photos, Supermarine parallel-link mechanism):** `RudderPedalLeft` / `RudderPedalRight` translate fore/aft in opposing parallel-link travel (`±85 mm`, 170 mm total; cited Spitfire ~±100 mm / 4 in, bounded to retain ≥17 mm clearance ahead of the forward footwell bulkhead).
  - **Port engine quadrant & trim wheels (A.P. 1565J Part I §§12, 19–20, 25; FOF port photo):** `ThrottleLever` 45° total arc (`±22.5°`), `PropLever` 55° total arc (`±27.5°`, tracking governed Merlin 66 RPM per §20(ii)), `MixtureLever` (Merlin 66 idle cut-off) 36° total arc (`±18°`); `ElevatorTrimWheel` (#30) rotates 4 full turns lock-to-lock (`±720°`) coupled with live panel `NeedleElevTrim` (#24, `±50°` NOSE UP / NOSE DOWN); `RudderTrimWheel` (#27) rotates 1 full turn lock-to-lock (`±180°`, clockwise = starboard per §12).
  - **Undercarriage indicator, chassis selector, & flaps (A.P. 1565J Part I §§13, 14(a), 16; FOF forward & starboard photos):** `GearLampUp` (red UP) illuminates only when locked up (`<= 0.01`), `GearLampDown` (green DOWN) illuminates only when locked down (`>= 0.99`), and both are dark in transit; starboard rotary `ChassisSelector` (#52) swings from `-48°` (forward UP gate) to `+118°` (lower/aft DOWN gate); panel pneumatic split-flap finger lever `FlapLever` (#5) flips from `0°` (UP) to `+115°` (DOWN).
  - **Live rear-view mirror & pilot-eye life:** `MirrorPane` displays a 192×64 aft-facing `SubViewport` updated at 15 Hz in cockpit view only (disabled outside cockpit view; horizontal planar flip via `spitfire_cockpit_mirror.gdshader`). Subtle Merlin 66 engine-RPM vibration (0 at engine off `<= 50 RPM`) and G-induced head offset (`-30 mm` to `+20 mm` vertical) are Spitfire-only opt-ins disabled by `--no-cockpit-life` and automatically off in fixed-camera / gate runs.
- **Round-7 living exterior (`SpitfireExteriorMotionModel.cs`, `AircraftVisual.cs`, `build_spitfire.py`, `build_spitfire_cockpit.py`, Protected ADR-0015):**
  - **Control surfaces (Supermarine Spitfire LF Mk IX rigging & A.P. 1565J):** driven read-only from `AircraftSimulator.LastElevatorDeflection` / `LastAileronDeflection` / `LastRudderDeflection` (flight model untouched) about exact 3D leading-edge / rudder-post hinge lines fitted to MH434 across LOD0/1/2. All-metal Frise differential ailerons `+26°` up / `−18°` down (swept + dihedral wing hinge axes; visible both externally and out the cockpit side windows), horn-balanced elevators `+28°` up / `−23°` down, horn-balanced rudder `±28°` about the vertical rudder post (`Y = -4.585 m`, clear of the fin aft shroud).
  - **Split flaps (A.P. 1565J Part I §16):** pneumatic two-position split flaps (`0°` UP / `85°` DOWN) synchronised with `sim.FlapPosition` and the round-6 cockpit flap lever. MH434's flap islands are split so the upper trailing-edge skin remains fixed on the elliptical wing while the lower split-flap plate swings `85°` down with an RAF Interior Grey-Green backing plate, six chordwise ribs, and a recessed wing flap bay.
  - **Undercarriage retraction & fixed tailwheel (A.P. 1565J Part I §§13–14):** main legs, chrome oleo pistons, scissor links, painted leg fairings, and Dunlop wheels swing outward-up `87.5°` about the canted Spitfire pintle trunnion axes (`(±0.0592, +0.1481, −0.9872)` Godot) into the carved circular wheel bays (`|x| = 1.54 m, y = 1.62 m`, `≥ 26 mm` below upper wing skin) with subtle ~3.5% mid-transit port hydraulic lead, synchronised with `sim.GearPosition` and the cockpit UP/DOWN lamps across LOD0/1/2 (real hydraulic pump cycle ~6–10 s; sim `gearTravelSeconds = 12.0` left untouched). Standard LF Mk IX tailwheel is **fixed** (non-retractable; retractable tailwheels were fitted to Mk VII/VIII/XIV) and now remains visible in flight.
  - **Sliding canopy hood (A.P. 1565J Part II §37):** `CanopyHood` (`CanopyHoodGlass` + `CanopyHoodFrame` = front bow, lower side rails, rear bow) slides `+0.52 m` aft along the external fuselage rails (`2.9 cm` ahead of the dorsal aerial mast, `4.7–5.7 cm` clear over the aft spine) when parked / engine off / taxiing `< 14 m/s`, closing automatically above `16 m/s` or airborne; CLI override `--canopy <open|closed|0..1>`. Synchronised with `SpitfireCockpit` (`HoodPane` + `CockpitHoodFrame`) so exterior pilot figure and interior hero cockpit stay consistent. Port drop-down cockpit entry door kept closed (MH434 fuselage hull behind the door outline is solid; optional per brief).
  - **Automatic radiator exit flaps (A.P. 1565J Part I §§17, 22):** Merlin 66 automatic pneumatic thermostatic twin underwing radiator shutters (`RadiatorFlapL`/`RadiatorFlapR`, hinged on forward lip `(±1.100, −0.517, −0.071)` Godot) swing `0°`–`+28°` downward from live `sim.CoolantC` (ramping `92°C`–`115°C` thermostat threshold), holding `85%` open on the ground (`< 20 m/s`) for propwash ground cooling, or responding to manual override (`controls.Radiator > 0.5`).
- **Round-8 combat, damage, condensation, & ground detail (`SpitfireCombatFxModel.cs`, `SpitfireCombatFx.cs`, `spitfire_muzzle_flash.gdshader`, `spitfire_tracer.gdshader`, `spitfire_fx_plume.gdshader`, `spitfire_condensation.gdshader`, `build_spitfire.py`, Protected ADR-0015):**
  - **MK392 May 1944 armament & 1944 RAF belting:** MK392 (`JE-J`, CBAF Contract B981687/39, delivered Feb 1944, 441 Sqn / 144 RCAF Wing) was built with the universal **C-wing** (inboard 20 mm Hispano Mk II barrels at `|X| = 1.830 m, Z = −2.735 m` Godot + outboard wing leading-edge Browning ports at `|X| = 2.580 m` and `2.900 m`; note that 144 Wing field-modified several aircraft toward outboard cannon / E-wing layouts around D-Day, and `aircraft.json` retains its untouched 4-slot 2 × 20 mm Hispano + 2 × .50 M2 definition for ballistic parity). Render-only tracers follow existing ballistic rounds with 1944 RAF belting: **1-in-4** warm incandescent yellow-white 20 mm Hispano tracer (standard 2nd TAF 50/50 HE/I + SAPI/AP-T mix) and **1-in-5 (4:1)** orange-crimson Browning tracer (RAF G-type / M20 API-T). Spent brass cases & parkerised steel disintegrating belt links eject from under-wing chutes (`|X| = 1.83 m` cannon, `|X| = 2.68 m` MG) alongside cordite muzzle wisps.
  - **Hit-point decals & progressive battle damage (read-only):** `DamageTarget` records up to 16 local-body ballistic hit points (0 allocations) projected onto the calibrated MH434 skin surface with metallic hit sparks; progressive Merlin 66 battle-damage streams read existing `DamageModel` fields: pressurized white ethylene-glycol vapour from the split underwing radiator baths (A.P. 1565J Part I §17; starboard main radiator + oil cooler, port split radiator + intercooler) at `EngineDamage ≥ 0.15`, dark engine oil smoke from the cowling at `EngineDamage ≥ 0.35` / `Smoke ≥ 0.38` / `EngineSeized`, and cowling fire tongues from `DamageModel.Fire ≥ 0.05`.
  - **Atmospheric condensation:** High-g wingtip vortex condensation filaments off the elliptical wingtips (`|X| = 5.615 m`) above humidity-coupled load factor (`2.2–3.6 g`, airspeed `≥ 55 m/s`, altitude `< 6,500 m`); high-altitude exhaust contrails above the **Schmidt–Appleman** critical ISA temperature band (`T < 239.4 K / −33.75°C` at `7,500 m`, full by `234.85 K / −38.3°C` at `8,200 m`; H. Appleman 1953, *BAMS* 34(1):14–20; 1944 ETO fighter contrail band ~25,000–28,000 ft); optional humid-air low-altitude propeller-tip vapour (`RH ≥ 0.78`, `< 2,500 m`, `≥ 2,200 RPM`) inside `spitfire_prop_blur.gdshader`.
  - **Ground detail & prop blades:** Articulated `GearWheelL/R/Tail` spinning with forward ground speed (`R_main = 0.3143 m` Dunlop 7.50×10, `R_tail = 0.1298 m`) with brake arrest & airborne spin-down; `GearOleoL/R` sliding along the Vickers oleo-pneumatic strut axis (`−0.075 m` airborne droop to `+0.115 m` heavy compression, `0.0 m` at static runway equilibrium) from read-only `AircraftSimulator.LastGearCompressionAt`/`LastGearNormalLoadAt`; individual `PropBlade0..3` twisting about their radial axes for kinematic Rotol R12/4F5/4 advance-ratio / feathered pitch (`23°` fine → `+35°` coarse, `+55°` feathered).

What was measured or taken from these photos (and only this):

- Spinner: long, gently convex taper to a near-pointed tip (PH-OUQ_04/05/08/13/14);
  modelled as a 7-ring loft instead of the previous 5-ring stubbier profile.
- Exhausts: six ejector stubs per side, angled outward and slightly aft with rolled
  outer flares (PH-OUQ_03/13/14); modelled as tapered tubes instead of boxes.
- Radiator bath (starboard) and oil cooler (port): long deep rectangular ducts under
  the wings with dark forward intake and rear outlet faces (PH-OUQ_13/15/16); modelled
  as rounded-rectangle lofts instead of boxes.
- Chin (carburettor) intake: half-round scoop under the nose with dark mouth — the
  two-stage supercharger signature (PH-OUQ_05/13).
- Wing guns: LF Mk IX fit, one 20 mm Hispano cannon stub per wing (inboard) plus two
  flush .303 ports outboard; cannon protrudes, .303s are flat discs (PH-OUQ_04/05).
- Pitot head on a mast ahead of the port wing leading edge (PH-OUQ_04/05); antenna
  mast raking back behind the canopy plus a small blade aerial ahead of it
  (PH-OUQ_11/12/18).
- Canopy: framing/side plating subtly reshaped; gear doors rebuilt as raked
  tapered slabs behind the legs (PH-OUQ_14/15).
- Rudder trailing edge trimmed 0.08 m forward: overall length now 9.47 m exactly.
- Span 11.23 m and 22.5 m² wing area unchanged; height 3.32 m (prop disc, gear up).

### Accuracy pass intake (2026-11-28)

| File | Source | Licence | Author | Use |
| --- | --- | --- | --- | --- |
| `Kbely_museum_spitfire_310.jpg` | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Kbely_museum_spitfire_310.jpg) | Public domain | Jan Suchý, Prague (JanSuchy) | Mk IX Malcolm hood: short blown sliding section, windscreen and rear bow, solid aft fairing |

The PH-OUQ walkaround has a framed sliding hood, not a Malcolm hood; it remains the
reference for the nose, exhausts, gear and underwing ducts. The Kbely photograph is used
only for the Malcolm-hood variant explicitly selected in spec 0005. The museum paint,
markings and lighting are not shape references.

The resulting hood is 1.84 m long (was 2.51 m), with a windscreen foot, windscreen/hood
bow and rear bow but no top spine; glazing stops at the rear bow and a solid fairing
continues to y = -1.78 m. The asset metadata now selects `Malcolm hood`.

## Messerschmitt Bf 109 G-6

### Hero cockpit (spec 0016)

Late G-6 with the side-hinged **Erla Haube**, rear clear armour and Revi 16 B.
The installed exterior defines the sill and crown stations and now uses the
same panelled cross-section as the high-resolution inside view: flat roof/side
panels, continuous straight bows and a heavily framed windscreen. The
museum R3 primarily informs equipment shapes rather than overall dimensions.

The selected canopy cross-section is angular: flat side panels leaning inward,
a shallow nearly flat crown with small corner radii, and a flat armoured
windscreen plus flat quarter panes. The 7./JG 108 wartime Erla-Haube photograph
below is the period shape source; the Smithsonian Eric Long G-6/R3 cockpit
photograph corroborates the internal trapezoid and corner transitions. The
earlier framed/birdcage hood is not modelled by this late G-6 fit.

| Source | Use | Ships |
| --- | --- | --- |
| Finnish Aviation Museum, [*Ohjeet MT-koneen käytöstä*](https://www.virtualpilots.fi/hist/pdf/bf109g6_finnish.pdf) (with [English translation](https://www.virtualpilots.fi/hist/pdf/bf109g6_english.pdf)) | G-6 pilot's guide; flight-instrument, engine-instrument and oxygen equipment lists | no |
| Luftwaffe, [D. (Luft) T. 2109 G-6/U4, Teil 0, *Allgemeine Angaben*](https://www.deutsche-digitale-bibliothek.de/item/5U2CAXMZADT2NMW5RZWALWKKQNXEKR4T), February 1944; [handbook plates](https://archive.org/download/flugzeuchhandbucher/RLM%20Handbuch%20Bf%20109%20G6%20U4_text.pdf) | Supplemental cockpit installation reference only; the U4's different centreline installation is not copied | no |
| [7./JG 108, summer 1944](https://www.worldwarphotos.info/gallery/germany/aircrafts-2/bf109/bf-109-g-canopy-erla-haube-7-jg-108-summer-1944/), wartime photograph | Erla perimeter, windscreen and rear armour relative to pilot; privately viewed | no |
| Eric Long, NASM, [Bf 109 G-6/R3 A19600327000](https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf_109_G-6R3_Cockpit.jpg), October 2014, CC0 | Panel groupings, Bakelite and painted metal, paired port wheels, starboard electrical enclosure and yellow fuel line; privately viewed | no |

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `Category:Messerschmitt Bf 109 G` — https://commons.wikimedia.org/wiki/Category:Messerschmitt_Bf_109_G | walkaround, cowl bulges, canopy, radiator | varies | no | |
| Wikimedia Commons, `Category:Messerschmitt Bf 109 cockpit` | cockpit layout, Revi sight | varies | no | |
| San Diego Air & Space Museum, Flickr Commons | period colour, RLM schemes | no known restrictions | no | |
| Luftwaffe Resource Center — https://www.ww2aircraft.net/ | detail photos, colour profiles | site copyright | no | link only |
| Deutsches Museum / Technikmuseum Speyer online collections | detail | varies | no | |

Shape notes:

- Angular, compact fuselage; DB 605 inverted V-12 with prominent exhaust stacks.
- G-6: two MG 131 breeches produce the characteristic rectangular cowl bulges
  ("Beulen"). Do not omit them; they are the main visual identifier.
- Squared-off wingtips, leading-edge slats, underwing radiators, broad-track main gear.
- Erla canopy (framed, with the distinctive curved rear) is correct for many G-6s;
  the earlier "Galland" canopy is a different shape. Pick Erla and record it.
- Three-blade VDM propeller with a broad spinner.
- Camouflage: RLM 74/75/76 (grey-green / grey-violet upper, light blue lower), or the
  later 81/82/76 for a specific airframe. Default to 74/75/76 with a yellow theatre
  band or undercowl if a generic Western Front aircraft is wanted. Balkenkreuz;
  omit the tail swastika on the default skin.

Silhouette sources (measured 2026-11-27):

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `File:Messerschmitt Bf 109 G-5 3-seiten neu.jpg` — https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf_109_G-5_3-seiten_neu.jpg | 3-view for the blockout silhouette (G-5 shares the G-6 airframe) | **CC BY-SA 2.0 de** (B. Huber) | no | reference-only; the overlay is a local review artifact |
| Wikimedia Commons, `File:Messerschmitt Bf 109 G-6.jpg` — https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf_109_G-6.jpg | G-6 side profile: Erla canopy, cowl bulges, spinner | **CC BY-SA 2.0 de** (B. Huber) | no | reference-only |

Measured with `tools/blender/render_silhouette.py` (gear up): span 9.92 m, length
9.07 m against the 9.02 m authoritative figure (5 cm / 0.55%), height 2.77 m with the
prop disc. The model-only sheet is `docs/media/aircraft/bf109-g6-silhouette.jpg`; the
full reference overlay is still to do.

Hero pass intake (2026-11-28):

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `File:Hispano HA1112 M1L Buchon Bf 109 G-AWHK Duxford 2025 01.jpg` — https://commons.wikimedia.org/wiki/File:Hispano_HA1112_M1L_Buchon_Bf_109_G-AWHK_Duxford_2025_01.jpg | flying G-6 side profile: Erla canopy, exhaust stubs, chin bath, gear stance | **CC BY 4.0** (Julian Herzog) | no | reference-only |
| Wikimedia Commons, `File:Me109 G-6 D-FMBB 1.jpg` — https://commons.wikimedia.org/wiki/File:Me109_G-6_D-FMBB_1.jpg | front 3/4: MG 131 bulges, chin bath, DB 605 exhausts, gear | **CC BY-SA 2.0** (Kogo) | no | reference-only |
| Wikimedia Commons, `File:Messerschmitt Bf 109 G-6R3.jpg` — https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf_109_G-6R3.jpg | top/3/4 museum view: cowl bulges, MG 151 wing bulges, wing planform, antenna mast | **CC0** (Smithsonian, photo Eric Long) | no | reference-only |
| Wikimedia Commons, `File:Messerschmitt Bf 109 G-6R3 Cockpit.jpg` — https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf_109_G-6R3_Cockpit.jpg | cockpit layout cross-check (Erla hood, panels) | **CC0** (Smithsonian, photo Eric Long) | no | reference-only |
| Wikimedia Commons, `File:Messerschmitt Bf-109G-10 Full Scale Mockup.jpg` — https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf-109G-10_Full_Scale_Mockup.jpg | G-10 (close cousin) airframe sanity check, fin shape | **CC BY 2.0** (Eric Friedebach) | no | reference-only; G-6 preferred where they differ |
| Wikimedia Commons, `File:Messerschmitt Bf-109G-10 Full Scale Mockup - 51166787397.jpg` — https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf-109G-10_Full_Scale_Mockup_-_51166787397.jpg | G-10 detail: nose, fin, rudder, tailwheel | **CC BY 2.0** (Eric Friedebach) | no | reference-only |
| Wikimedia Commons, `File:Messerschmitt Bf 109 E-1, Gruppenadjutant I. JG 76, Bastogne, Belgien, Mitte Mai 1940 (a).jpg` — https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf_109_E-1%2C_Gruppenadjutant_I._JG_76%2C_Bastogne%2C_Belgien%2C_Mitte_Mai_1940_%28a%29.jpg | 1940-era airframe reference; shape comparison only | **Public domain** (unknown author) | no | reference-only; nose shape differs from G-6 |
| Wikimedia Commons, `File:Bf 109 E-4 oder E-7, 3. (J) LG 2 und Ju 87 B, III. StG 77 in Vrba-Ost, südl. Radomir, Bulgarien, 01.04.1941.jpg` — https://commons.wikimedia.org/wiki/File:Bf_109_E-4_oder_E-7%2C_3._%28J%29_LG_2_und_Ju_87_B_III._StG_77_in_Vrba-Ost%2C_s%C3%BCdl._Radomir%2C_Bulgarien%2C_01.04.1941.jpg | wartime photo: exhausts, spinner in service | **Public domain** (unknown author) | no | reference-only |
| Wikimedia Commons, `File:FuG 16 Z radio Messerschmitt Bf 109 G-6 1.jpg` — https://commons.wikimedia.org/wiki/File:FuG_16_Z_radio_Messerschmitt_Bf_109_G-6_1.jpg | FuG 16 Z radio set (cockpit context) | **Public domain** (MKFI) | no | reference-only |
| Wikimedia Commons, `File:FuG 16 Z radio Messerschmitt Bf 109 G-6 2.jpg` — https://commons.wikimedia.org/wiki/File:FuG_16_Z_radio_Messerschmitt_Bf_109_G-6_2.jpg | FuG 16 Z radio set, alternate view | **Public domain** (MKFI) | no | reference-only |
| Wikimedia Commons, `File:FuG 7 radio Messerschmitt Bf 109 G-2.jpg` — https://commons.wikimedia.org/wiki/File:FuG_7_radio_Messerschmitt_Bf_109_G-2.jpg | FuG 7 radio set (cockpit context) | **Public domain** (MKFI) | no | reference-only |
| Wikimedia Commons, `File:Messerschmitt Bf 109 G-6N.jpg` — https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf_109_G-6N.jpg | G-6N profile variant; G-6 spine/antenna comparison | **CC BY-SA 2.0 de** (B. Huber) | no | reference-only |

Measured against the G-6 line drawing (`File:Messerschmitt Bf 109 G-6.jpg`) and the
Buchon profile, then re-measured with `tools/blender/render_silhouette.py` (gear up):
span 9.92 m, length **9.02 m** (was 9.07 m; spinner shortened 0.05 m), height 2.97 m
with the prop disc. The aft fuselage now follows the drawing's upswept tail cone
(belly raised ~0.2 m amidships-to-tail, spine raised to match), the fin/rudder are
~0.15–0.2 m taller and raked, the chin radiator bath replaces the old underwing
boxes, the MG 131 cowl bulges sit proud of the cowl, the Erla hood is flatter with
raked frames, and the pitot/mast/gear geometry were corrected. Remaining accepted
deviations: bulges are teardrop lofts (true teardrop cross-section), the tail cone
sheds into the rudder slightly ahead of the drawing's hinge line, and the model
keeps the blockout tailplane incidence.

### Photoreal exterior rebuild (2026-12-08)

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| `art/reference-models/bf109-f2-grip420/source/BF-109_F2_Grounded.fbx` (GRIP420, Sketchfab `e48914913f2140158bee87495916d64e`) | F-2 base mesh adapted into Bf 109 G-6 exterior (`tools/blender/build_bf109.py`) | **CC BY 4.0** | yes (adapted geometry in `bf109-g6_lod0..2.glb`, attribution in `bf109-g6/LICENSE`) | level-flight REST pose, third-party textures/birdcage/wing-LE stubs stripped; converted to G-6 with MG 131 Beulen, DB 605A scoop, oil cooler, radiators, 12× exhausts, VDM 9-12159A wide-blade prop, clear Erla-Haube canopy, carved RLM 02 wheel wells |
| `art/reference-models/bf109-g2-nemec/bf109-g2-nemec.blend` (František Němec, Blend Swap 16630) | inspected comparison candidate (not used) | CC BY 3.0 | no | coarser wing/tail junctions, duplicate airframe meshes, GeometryNodes blade distortion; GRIP420 selected |

Adapted strictly to the Iron Skies datum (`9.92 m` span, `8.9547 m` measured length, `3.0336 m` height) and aligned to the untouched `bf109-g6_cockpit.glb` hero canopy/eye (`bf109-g6_cockpit_parts.json`) plus the `aircraft.json` landing gear contacts (`[0.90, ±1.20, 1.50]` / `[-4.40, 0.0, 0.45]`). LOD0 **46,438 tris** (13 MiB GLB), LOD1 **20,829 tris** (753 KiB), LOD2 **7,399 tris** (344 KiB). Original 4K procedural PBR textures (`tools/blender/build_bf109_skin.py`, Protected ADR-0015): RLM 74/75/76 upper splinter + fuselage mottle, RLM 04 lower nose cowl, RLM 70 spinner with white spiral, pure-vector II./JG 3 `"Yellow 7"` (`W.Nr. 412358`) tactical markings, panel seams, rivets, and DB 605 exhaust/oil weathering (zero swastikas). Verified across all 9 Gallery snapshots and `Main.tscn` runway/airborne/cockpit captures.

## Messerschmitt Bf 109 K-4

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `File:Messerschmitt Bf 109 K-4 3-seiten neu.jpg` — https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf_109_K-4_3-seiten_neu.jpg | side, plan and front silhouette; tall wooden fin/rudder, Erla hood, retractable tail wheel, broad main wheels | **CC BY-SA 2.0 de** (Björn Huber) | yes, `docs/art/reference/bf109-k4/` with `.LICENSE` | recorded exception: no public-domain/CC0 K-4 3-view exists (FM 30-30 carries the G only); owner accepted CC BY-SA for the Bf 109 family 2026-11-28. Drawing 6340 × 4457 px. |
| `File:Bf109K-4 Gelbe1 JG3 kl96.jpg` — https://commons.wikimedia.org/wiki/File:Bf109K-4_Gelbe1_JG3_kl96.jpg | paint reference: 11./JG 3 "Gelbe 1", Uffz. Martin Deskau, Pasewalk, April 1945, RLM 81/82/76 | CC BY-SA 3.0 (Herbert Ringlstetter) | no | reference-only; the scheme is data, not traced artwork. The tail swastika shown in the profile is omitted per repo rule. |
| DCS Bf 109 K-4 manual pp. 26–28 | dimensions, weights, engine ratings, armament | publisher copyright | no | cited in `game/assets/aircraft/bf109-k4/validation.md` |
| IL-2 Sturmovik K-4 data sheet — https://il2sturmovik.com/museum/fighters/bf-109-k-4 | speed/climb/stall/turn anchors | site copyright | no | cited in validation.md |
| Bf 109 K-4 Flugzeug-Handbuch, Part 9A (General Equipment), §I.10 — English translation, https://aviationarchaeology.gr/wp-content/uploads/2014/07/Bf-109k-4_english.pdf | cockpit equipment: MW 50 feed-pressure gauge on the instrument panel frame | primary source (translation; site copyright) | no | "Pressure Gauge for MW Installation ... positioned on the upper right of the instrument panel frame"; the surviving panel and DCS place it on the left, so the model uses the left and records the conflict. |
| Wikimedia Commons, `File:Messerschmitt Bf-109G-10 Full Scale Mockup.jpg` — https://commons.wikimedia.org/wiki/File:Messerschmitt_Bf-109G-10_Full_Scale_Mockup.jpg | Erla hood framing and rear metal fairing on a late 109 | CC BY 2.0 (Eric Friedebach) | no | visual reference only; the K-4 drawing remains the shape authority. |

Measured (2026-12-04): model span 9.92 m, length 9.02 m, height 3.27 m to
the fin top with the gear and prop; blueprint side/top IoU **0.940/0.947**
(front 0.988 reported only); fuselage 0.84 m wide; fin/rudder z 0.25–1.77 m.
The K-4 is not a re-badged G-6: the taller wooden fin/rudder, smooth K-series
cowl without Beulen, larger main wheels and fairings, retractable long tail
wheel, relocated radio hatch/DF loop and MK 108 muzzle are modelled from the
drawing and the published variant arrangement. The exterior is the Erla
panelled hood (flat sides, crowned roof, windscreen bow, hood rear bow and sill
rails; no birdcage) with the metal rear fairing; the cockpit uses the same ring
(2.50 mm frame/pane gate) and the MW 50 gauge is on the panel's upper left.
The drawing's fuselage frame stations are ~0.5–0.6 m apart; the model omits the
baked fuselage panel lines because the bake produced a false diagonal X, uses a
normal-map-free airframe material on the three fuselage lofts, and keeps the
wing/tail surface lines.

### Photoreal exterior rebuild (2026-12-09)

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| `art/reference-models/bf109-f2-grip420/source/BF-109_F2_Grounded.fbx` (GRIP420, Sketchfab `e48914913f2140158bee87495916d64e`) | F-2 base mesh adapted into Bf 109 K-4 exterior (`tools/blender/build_bf109_k4.py`) | **CC BY 4.0** | yes (adapted geometry in `bf109-k4_lod0..2.glb`, attribution in `bf109-k4/LICENSE`) | level-flight REST pose, third-party textures/birdcage/wing-LE stubs/shorter F-2 dorsal fin stripped; converted to K-4 with smooth DB 605DC cowl (no G-6 Beulen), elongated DB 605D supercharger scoop, deepened Fo 987 oil cooler, tall broad wooden `Fin` + large `Rudder` with dual Flettner tabs, retractable `GearTail` with clamshell doors, outer + inboard main gear doors, enlarged kidney `Radbeulen` for 660×190 tyres, 12× exhausts, VDM 9-12159A wide-blade prop + hollow 30 mm MK 108 spinner bore, clear Erla-Haube canopy, carved RLM 02 wheel wells |

Adapted strictly to the Iron Skies datum (`9.92 m` span, `9.0197 m` measured length, `3.2253 m` height) and aligned to the untouched `bf109-k4_cockpit.glb` hero canopy/eye (`bf109-k4_cockpit_parts.json`) plus the `aircraft.json` landing gear contacts (`[1.00, ±1.20, 1.50]` / `[-4.00, 0.0, 0.35]`). LOD0 **47,132 tris** (12.2 MiB GLB), LOD1 **21,140 tris** (769 KiB), LOD2 **7,507 tris** (349 KiB), 951 px `imposter.png`. Original 4K procedural PBR textures (`tools/blender/build_bf109_k4_skin.py`, Protected ADR-0015): late-war RLM 81/82/76 upper splinter + fuselage & fin mottle, RLM 25 green Reichsverteidigung fuselage band, RLM 70 spinner with white spiral, pure-vector III./JG 27 `"Green 1"` (`W.Nr. 330204`) tactical markings with III. Gruppe wavy bar, panel seams, rivets, and DB 605DC exhaust/oil weathering (zero swastikas). Verified across all 9 Gallery snapshots, 4 detail snapshots, and `Main.tscn` cockpit capture.

## Junkers Ju 88 A-4

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `Category:Junkers Ju 88` — https://commons.wikimedia.org/wiki/Category:Junkers_Ju_88 | walkaround, greenhouse, nacelles | varies | no | |
| Wikimedia Commons, `Category:Junkers Ju 88 cockpit` | cockpit/greenhouse interior | varies | no | |
| San Diego Air & Space Museum, Flickr Commons | period colour | no known restrictions | no | |
| Junkers Ju 88 museum examples (e.g. RAF Museum Cosford) | detail | varies | no | check museum image terms |

Shape notes:

- All-metal, very clean airframe; long greenhouse nose with many framed panels.
- Wing with pronounced leading-edge taper and rounded tips; A-4 removed the outer
  wing dive brakes but kept the inner ones. Verify before adding.
- Twin Jumo 211 nacelles with annular radiators and three-blade props.
- Distinctive ventral gondola (Bola) on many A-4s; optional if a clean bomber is
  wanted. Default: fit it, it is visually characteristic.
- Camouflage: RLM 70/71/65 splinter upper, light blue lower; or 72/73/65. Default to
  70/71/65 with Balkenkreuz and generic Geschwader codes.

Silhouette source (measured 2026-11-27):

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `File:Junkers Ju 88 A-4.svg` — https://commons.wikimedia.org/wiki/File:Junkers_Ju_88_A-4.svg | A-4 3-view for the blockout silhouette | **CC BY-SA 3.0** (Kaboldy) | no | reference-only; the overlay is a local review artifact |

Measured with `tools/blender/render_silhouette.py` (gear up): span 20.10 m, length
14.36 m (exact), height 3.37 m with the prop discs (2026-11-28 re-measure). The
model-only sheet is `docs/media/aircraft/ju88-a4-silhouette.jpg`; the full reference overlay is still to do.

Hero pass intake (2026-11-28) — used for the Ju 88 geometry rework (belly/nacelle
depth, nacelle annular radiators, faceted greenhouse, Bola gondola, gear, tail):

| File (reference-photos/ju88-a4/, never committed) | Use | Licence |
| --- | --- | --- |
| `Junkers_Ju_88A-4_at_the_Auto_and_Technik_Museum_Sinsheim_Ank_Kumar_Infosys_Limited_01.jpg` / `_02.jpg` (Ank Kumar, Wikimedia Commons) | Sinsheim preserved A-4: tail cone, fin/rudder top, tailplane dihedral, nacelle annular radiators, greenhouse framing, gear | CC BY-SA 4.0 |
| `Cosford_180723_Junkers_Ju-88.jpg` (Oren Rozen, Wikimedia Commons) | RAF Cosford A-4: greenhouse panel layout and frames, gondola glazing, annular radiator mouth, exhaust stubs | CC BY-SA 4.0 |
| `Junkers_Ju_88_SA-kuva_50530_.jpg` (Sot.virk. U. Eskola, SA-kuva) | ditched A-4, side/front profile: full silhouette, nacelle placement, fin shape | Public domain |
| `Junkers_Ju_88_A-4_III._KG_54_1_.jpg` (Wikimedia Commons) | head-on ground shot: greenhouse stepping, annular radiators, Bola gondola, gear leg angle/track | Public domain |
| `Bundesarchiv_Bild_101I-363-2258-11_Flugzeug_Junkers_Ju_88.jpg` (Rompel, Bundesarchiv) | in-flight side aspect: spine line, mast placement, nacelle/wing junction, Bola profile | CC BY-SA 3.0 de |
| `Bundesarchiv_Bild_101I-388-0952-15_Flugzeuge_Junkers_Ju_88.jpg` (Marten, Bundesarchiv) | head-on taxi shot: dihedral, gear track, fin/tailplane stance | CC BY-SA 3.0 de |
| `Bundesarchiv_Bild_101I-417-1766-03A_Flugzeug_Junkers_Ju_88.jpg` (Ellerbrock, Bundesarchiv) | underside/front quarter: wing planform, dive brakes, gondola, gear | CC BY-SA 3.0 de |
| `Junkers_Ju-88_A4_Plastikov_modely.jpg` (Zbyna Zl, Wikimedia Commons) | plastic-model cross-check of proportions only | CC BY-SA 4.0 |

What was measured/matched against these photos: fuselage/nacelle ventral line raised
~0.4–0.5 m to the drawing proportions (tail cone upswept); nacelle fronts fitted with
annular radiator rings (dark recessed tunnel + radial struts, inner diameter ≈ 0.53 m
vs 0.88 m spinner-adjacent opening); greenhouse rebuilt as six stepped stations of
faceted flat panels with frame tubes (crown + intermediate rails), taller apex
(1.12 m above datum); Bola gondola re-hung from the raised belly with a raked
bomb-aimer panel and a ventral gun trough/barrel; main gear moved into the nacelles
(track ≈ 6.6 m, wheels Ø 1.0 m, slight outward splay, legs ahead of the wing LE);
tailplane given 5° dihedral; fin/rudder top rounded further; antenna mast moved to
just behind the cockpit (y = 3.05 m); underwing dive brakes reduced to flush inner
pads sitting on the wing underside.

Remaining accepted deviations: procedural lofts only approximate the compound curves of
the real nacelle/spinner; the greenhouse is a stylized stepped face rather than the
true blown-plexiglas panels; the antenna wire was omitted deliberately (read as a
rendering artefact); the radiator ring struts are indicative, not the exact Jumo 211
honeycomb pattern; markings remain generic period-correct (Balkenkreuz, no Geschwader
codes).

## Reference intake checklist

For every new image or drawing:

1. Copy the file page URL and the licence string into the table above.
2. If the licence is unclear or non-commercial, do **not** commit the file. Keep the
   URL and the measurements you took from it.
3. Put any committed reference image in `docs/art/reference/` (never in
   `game/assets/`), with a sibling `<name>.LICENSE` if required.
4. Run `python3 tools/check_licenses.py` before the PR.
5. State the chosen canopy/prop/camouflage variant in the aircraft's model metadata so
   reviewers know what was modelled.

## North American P-51D-25 Mustang

### Hero cockpit (spec 0016)

Late P-51D panel, K-14A sight body and frameless sliding bubble matching the
shipped exterior. The pilot notes establish the equipment layout; the museum
panorama is a secondary shape and material reference, not a tracing source.

| Source | Use | Ships |
| --- | --- | --- |
| USAAF/USAF, [AN 01-60JE-1, *Pilot's Flight Operating Instructions for P-51D and P-51K*](https://archive.org/details/01-60-jf-1-foi-p-51-h), figs. 2–4 and 21 | Period handbook photographs and diagrams of the forward dash, left quadrant and trim, right wall and late instrument installation; the copy includes post-war revisions | no |
| Swedish Air Force Museum, [J 26 No. 26084 cockpit panorama](https://commons.wikimedia.org/wiki/File:J_26_North_American_P-51D_Mustang.jpg) (CC BY-SA 4.0), also in `reference-photos/p51d-25/` | Measured only: stations of panel, dials, floor, consoles, seat, armour with a solved camera (spec 0139) | no |
| USAF, [P-51D cockpit photo](https://commons.wikimedia.org/wiki/File:North_American_P-51D_Mustang_cockpit.jpg) (public domain) | Size and place of the K-14A, crash bar, white panel line, order of the dials | no |
| AN 01-60JE-1, fig. 50 (public domain) | Side section: eye, seat, pedals, firewall, armour | no |
| NAA drawing 109-00-109, three views (public domain) | Windscreen bow, hood frame width, scale of the side view | no |

### Exterior

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `Category:North American P-51 Mustang` — https://commons.wikimedia.org/wiki/Category:North_American_P-51_Mustang | walkaround reference for detail passes | varies per file | no | reference-only; no image ships |
| `art/reference-models/p51d-lp41/p51d-lp41.blend` (lp41 / Pat Leroux, Blend Swap blend 19450, archive id 87846) | CC BY 3.0 base mesh adapted by `tools/blender/build_p51d.py` into `p51d-25_lod0/1/2.glb` | CC BY 3.0 | adapted mesh only (third-party images stripped; attribution in `game/assets/aircraft/p51d-25/LICENSE`) | rotated from `-Y` to Iron Skies `+Y` frame, span scaled `11.28 m` / length `9.83 m`, aligned to `p51d-25_cockpit.glb`, packed 4K UV atlas |
| Public dimensions (span 11.28 m, length 9.83 m, wing area 21.83 m²) | airframe proportions & stance | public data | no | dimension source only |

Photoreal exterior pass (2026-12-08) — `tools/blender/build_p51d.py` + `tools/blender/build_p51d_skin.py`:
adapted from the CC BY 3.0 `lp41` base mesh (`54,211` tris LOD0, LOD1 45%, LOD2 16%), preserving
full cockpit alignment (`p51d-25_cockpit.glb`, untouched) and runway stance (`641.0 m` takeoff golden).
Added sealed Zinc Chromate main/tail wheel wells (swept 30%-chord main spar, ribs, retract jacks,
brass hydraulic lines), 12× Packard Merlin exhaust stubs + channels, 6× .50 cal Browning M2 wing gun
ports/barrels, nose chin carburettor scoop, ventral radiator core/exit flap, starboard L-pitot,
dorsal VHF mast, nav lights, 3.40 m 4-blade Hamilton Standard prop, and split clear `Canopy` +
sliding `CanopyHood`; 4K procedural PBR natural Alclad / silver-lacquered laminar wings / 352nd FG
Bodney Blue nose (`PE-H`, serial `44-73108` / `473108`, USAAF Star-and-Bar, zero copyrighted nose art).

Outline pass (2026-12-27, spec 0140) — `tools/blender/build_p51d_shape.py`: canopy, spine, fin and tailplane of the base mesh
moved to the outline of NAA drawing 109-00-109 (public domain) and a solved side photo (measured only). Points and their
sources: `art/aircraft/p51d-25/side_profile.toml`. Below the canopy (spec 0141, `tools/blender/p51d_lower_body.py`) a second solved photo,
from below with the gear down, decides where drawing and side photo differ.

Hero pass intake (2026-11-28) — used for the P-51D geometry rework (tailplane/elevator
length trim, dorsal fillet, belly radiator bath, exhausts, bubble canopy framing,
gun ports):

| File (reference-photos/p51d-25/, never committed) | Use | Licence |
| --- | --- | --- |
| `London_RAF_Museum_Hendon_North_American_P-51D_Mustang_01.jpg` (Ad Meskens, Wikimedia Commons) | side profile: nose/cowl line, exhaust row, fin and fillet, scoop, spine | CC BY-SA 4.0 |
| `London_RAF_Museum_Hendon_North_American_P-51D_Mustang_03.jpg` (Ad Meskens, Wikimedia Commons) | nose 3/4: exhaust stub angle, cowl fasteners, canopy frame | CC BY-SA 4.0 |
| `London_RAF_Museum_Hendon_North_American_P-51D_Mustang_06.jpg` (Ad Meskens, Wikimedia Commons) | head-on 3/4: stub protrusion, intake, spinner backplate, gear stance | CC BY-SA 4.0 |
| `London_RAF_Museum_Hendon_North_American_P-51D_Mustang_07.jpg` (Ad Meskens, Wikimedia Commons) | cowl panel/fastener detail, exhaust surround | CC BY-SA 4.0 |
| `Duxford_Imperial_War_Museum_North_American_P-51D_Mustang_-_geograph.org.uk_-_4582855.jpg` (Michael Garlick, geograph) | side/rear 3/4: tail fillet, scoop, tailplane vs rudder TE | CC BY-SA 2.0 |
| `Duxford_Imperial_War_Museum_North_American_P-51D_Mustang_-_geograph.org.uk_-_4582902.jpg` (Michael Garlick, geograph) | port side: canopy frame, scoop, fin | CC BY-SA 2.0 |
| `Duxford_Imperial_War_Museum_North_American_P-51D_Mustang_-_geograph.org.uk_-_4582905.jpg` (Michael Garlick, geograph) | side/front: stubs, fillet, scoop depth | CC BY-SA 2.0 |
| `Barksdale_Global_Power_Museum_September_2015_06_North_American_P-51D_Mustang_.jpg` (Michael Barera, Wikimedia Commons) | port side, gear down: scoop profile, fillet, fin top | CC BY-SA 4.0 |
| `Barksdale_Global_Power_Museum_September_2015_07_North_American_P-51D_Mustang_.jpg` (Michael Barera, Wikimedia Commons) | front quarter: stub row, cowl cheeks, spinner | CC BY-SA 4.0 |
| `At_American_Airpower_Museum_2024_022.jpg` (Mike Peel, Wikimedia Commons) | front quarter, nose-high: exhaust stub exit angle, bath outline | CC BY-SA 4.0 |
| `At_American_Airpower_Museum_2024_023.jpg` (Mike Peel, Wikimedia Commons) | front quarter, other side: symmetric stub check | CC BY-SA 4.0 |
| `J_26_North_American_P-51D_Mustang.jpg` (David Brohede, Wikimedia Commons) | cockpit 360: canopy framing, sill height (cockpit unchanged this pass) | CC BY-SA 4.0 |

What was measured/matched against these photos: tailplane/elevator trailing edge moved
0.13 m forward and fin chords trimmed ~0.13 m so the length is 9.84 m (was 9.96 m;
9.83 m is the authoritative figure, within 0.1 %); dorsal fin fillet added (D-15
onwards) rising from the spine behind the headrest into the fin leading edge; belly
radiator bath rebuilt as a deep lofted scoop (forward-facing dark intake, vertical
exit flap at the rear underside) replacing the boxy block and separate oil-cooler box;
six exhaust stubs per side as short cylinders angled back ~20° and slightly outboard;
canopy reduced to the windscreen bow, a rear hoop and thin sill rails (no spine, no
mid-hood bows); gun ports as flush stubs in the wing leading edge (were 0.42 m barrels);
pitot re-hung on a mast under the port wing (was floating below the tip).

Remaining accepted deviations: the canopy frame spacing and the fillet are stylised
(flat-sided wedge, constant 0.075 m thickness); exhaust stubs are straight (no fishtail
collectors); the radiator flap is static; markings remain generic period-correct; the
fin airfoil is still the blockout NACA section.

Shape notes: long Merlin nose, teardrop bubble canopy, laminar-flow wing with a nearly
straight leading edge, belly radiator/oil-cooler scoop, four-blade Hamilton Standard
prop, wide-track main gear, USAAF olive-drab upper / neutral-grey lower with
star-and-bar insignia. The blockout measured span 11.28 m, length 9.96 m (0.13 m over
the 9.83 m authoritative figure) and height 3.67 m with the prop disc; the hero pass
(2026-11-28) trims the length to 9.84 m — see the intake section above. The model-only
silhouette is `docs/media/aircraft/p51d-25-silhouette.jpg`; the public-domain NAA 3-view
is registered in the review record, and its dimensioned callouts need a manual crop
before a full side overlay can be composed.

## Focke-Wulf Fw 190 A-8

### Hero cockpit (spec 0016)

The hero fit follows the shipped late blown sliding hood, with opaque head
armour and Revi 16 B. The cockpit references inform the authored layout;
no photographs or manual textures are reproduced.

| Source | Use | Ships |
| --- | --- | --- |
| Luftwaffe, [*Fw 190 A-1 bis A-8 (Bedienungsvorschrift-Fl)*](https://www.mlrsbooks.co.uk/bookstore/product/item599.html) | Period pilot's handbook bibliographic reference | no |
| Eagle Dynamics, [*Fw 190 A-8 Flight Manual*](https://cdn.akamai.steamstatic.com/steam/apps/1101970/manuals/DCS_Fw_190_A-8_Flight_Manual_EN.pdf), figs. 29–30 and cockpit controls section | Secondary panel and console diagrams: five primary faces across the dash, upper counters and separate lower service instruments; the Revi body/reflector is centred over the control column and pilot eye | no |
| USAAF 404th Fighter Group, [captured A-8 W.Nr. 681497](https://commons.wikimedia.org/wiki/File:Fw_190_A-8.jpg), January 1945 | Period A-8 windscreen/cowl proportions; not used as the late hood loft | no |

### Exterior

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| `art/reference-models/fw190-a8r6-mgg8/focke-wulf_fw_190_a-8r6.glb` (`mgg8` "airmuseums", Fw 190 A-8/R6) | Photorealistic exterior mesh source rebuilt by `tools/blender/build_fw190.py` | **CC0 1.0** | no (source GLB stays in `art/reference-models/`) | Levelled from +11.84° 3-point attitude (`NOSE_Y = 3.85`, `THRUST_Z = -0.02`), 20 3D decal/swastika islands stripped, split into contract nodes (`FuselageFront/Center/Rear`, hinged control surfaces, 3-blade `Propeller` + 12-blade `CoolingFan`, blown `CanopyHood` under `Canopy`, `GearMainL/R` & `GearTail` with sliding oleos and detailed wheels), recessed wheel wells carved, and repacked into a 4K UV atlas. All textures (`tools/blender/build_fw190_skin.py`) are 100% original procedural PBR. |
| US War Department FM 30-30 / Navy Department BUAER 3, *Recognition Pictorial Manual — Aircraft*, April 1943, page 116 ("Focke-Wulf F.W. 190", labelled F.W.190A-3) — <https://www.ibiblio.org/hyperwar/NHC/NewPDFs/USN/ONI%20Recognition%20Manuals%20and%20other%20material/ONI%20FM%2030-30.Recognition.Pictorial.Manual.Aircraft.pdf> | Original blueprint profile trace (`profiles.json`) and span/length cross-check | **Public domain** (US federal government work) | drawing committed in `docs/art/reference/fw190-a8/FW190_A-3_FM30-30_p116.png` | 1976×1177 grayscale scan at ~200 ppi; solid silhouettes retained for blueprint reference (`art/aircraft/fw190-a8/profiles.json`). |
| Wikimedia Commons, `File:Focke-Wulf Fw 190 A-8 3Seiten Wiki2.JPG` (B. Huber) — <https://commons.wikimedia.org/wiki/File:FW190_A8_3Seiten_Wiki2.JPG> | visual cross-check of the A-8 canopy/rack; **not traced** | CC BY-SA 3.0 | no | The only detailed A-8 3-views found on Commons are CC BY-SA; not used for the profiles. |
| Wikimedia Commons, `File:Focke-Wulf Fw 190 A-3 profile line drawing.jpg` (B. Huber) — <https://commons.wikimedia.org/wiki/File:Focke-Wulf_Fw_190_A-3_profile_line_drawing.jpg> | visual cross-check of the A-3 nose/canopy | CC BY-SA 3.0 | no | not traced |
| Focke-Wulf *Flugleistungen Normaljäger Fw 190 A-8*, 25 Oct 1944; Flugbericht 733705, 20 Mar 1945 — <https://www.wwiiaircraftperformance.org/fw190/fw190a8.html> | performance anchors (not shape) | public data / reference | no | 555 km/h at sea level, 645 km/h at 6,200 m, climb chart |
| Focke-Wulf Technical description No. 284, 30 Nov 1944 (translation on the same page) | C3 / Erhöhte Notleistung ratings | public data | no | 1.58/1.65 ata, +22–25 km/h, 10 min; not modelled as a separate mode |

Shape notes:

- Short, blunt BMW 801 radial cowl with the 12-blade cooling fan and annular oil
  cooler visible in the mouth; spiral-painted spinner over 3 VDM 9-12176A paddle
  blades; 4 cowl cooling louvers and upper/lower exhaust stacks per side.
- Low wing with 5° dihedral, gun-root/outer MG 151/20 fairings, pitot tube,
  nav lenses, swept FuG 16ZY Morane whip, and carved recessed wheel wells with
  interior ribs/liners; ETC 501 centreline rack under the belly.
- Blown Fw 190 A-8 sliding canopy (`CanopyHood`) aligned over `fw190-a8_cockpit.glb`
  (`HoodPane`), aerial wire from canopy apex to vertical fin tip, wide-track
  main gear with upper/lower doors, sliding chrome oleos, and 8-rib Luftwaffe hubs.
- Camouflage: 4K procedural RLM 74/75/76 splinter upper surfaces and fuselage-side
  mottle (`tools/blender/build_fw190_skin.py`); III./JG 2, Normandy, June 1944,
  "White 4" with III. Gruppe vertical bar `|` and Werknummer `170393`; C3/MW 50/
  walkway stencils; BMW 801 exhaust soot, cordite, oil trails, and port wing-root
  boarding wear; no Geschwader code, no tail swastika, no yellow cowl.

Measured with `tools/blender/validate_aircraft.py`: span **10.5078 m**, length
**8.9519 m**, height **3.5347 m** (`bounds min [-5.2539, -5.1019, -1.8951],
max [5.2539, 3.85, 1.6396]`), **0 missing contract nodes / 0 warnings / 0
failures**. LOD0 **57,972 tris** (15 MB GLB); LOD1 (955 KB GLB); LOD2 (412 KB
GLB). Procedural 4K PBR textures: `fw190_paint_albedo.png` (5.1 MB),
`fw190_camo_normal.png` (4.5 MB), `fw190_camo_orm.png` (2.2 MB),
`fw190_camo_ao.png` (1.3 MB).

In-engine review (2026-12-08): all nine reimported gallery views in
`docs/media/aircraft/snapshots/fw190-a8/`, close-up gear/canopy gallery views,
runway `Main.tscn` captures, and cockpit view confirm clean ground stance,
clear blown glazing (zero opaque haze), full exterior canopy hiding in cockpit
view, recessed wheel wells, 12-blade cooling fan behind the spiral spinner, and
crisp III./JG 2 "White 4" / W.Nr. 170393 markings without swastikas.

## Republic P-47D-25-RE Thunderbolt

### Hero cockpit (spec 0016)

Early bubble with the N-9 fixed reflector, not the later K-14 installation.
The cabin and arched windscreen fit the shipped D-25 hood loft. The nearby
D-30 diagrams inform layout where shared, not the sight selection.

| Source | Use | Ships |
| --- | --- | --- |
| USAAF, [AN 01-65BC-1A, *Pilot's Flight Operating Instructions for P-47D-25 through D-35*](https://everyspec.com/ARMY/ARMY-General/P-47D-25--35_AIRCRAFT_PILOTS_OPERATING_INSTRUCTIONS_1945_57084/), 25 Jan 1945 | Block-specific pilot's handbook reference; cockpit diagrams establish the dark, black instrument-panel face against the green interior | no |
| Eagle Dynamics, [*P-47D Flight Manual*](https://cdn.akamai.steamstatic.com/steam/apps/1120304/manuals/DCS_P-47D_Flight_Manual_EN.pdf), fig. 43 and cockpit controls section | Secondary D-30 cross-check for the stepped dash, deep footwell and power and cooling controls | no |
| USAAF/NARA, [Gabreski in the cockpit of his P-47D, 342-C-K2170](https://commons.wikimedia.org/wiki/File:Francis_S._Gabreski_in_cockpit_of_his_P-47_Thunderbolt,_July_1944_(342-C-K2170).jpg), July 1944 | Period bubble, windscreen framing and sight silhouette | no |

### Exterior

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| USAAF, AN 01-65BC-2, *Erection and Maintenance Instructions for Army Models P-47 Series Airplanes; British Model Thunderbolt*, page 3 (revised 25 Nov 1944) — <https://commons.wikimedia.org/wiki/File:Republic_P-47_Thunderbolt_3-view_line_drawing.png> | side/top/front general arrangement traced into `profiles.json` | **Public domain** (US federal work, PD-USGov-Military) | drawing committed in `docs/art/reference/p47d-25/P47D_AN01-65BC-2_p3.png`; model CC BY 4.0 | 1724×2525 grayscale line drawing (~116 px/m on the fuselage). The sheet is the P-47B/C/D **razorback** arrangement; the D-25 delta is the bubble canopy and cut-down rear fuselage (see below). |
| USAAF, AN 01-65BC-1A, *Pilot's Flight Operating Instructions, P-47D-25, -26, -27, -28, -30 and -35*, 25 Jan 1945 (scan at <https://everyspec.com/ARMY/ARMY-General/P-47D-25--35_AIRCRAFT_PILOTS_OPERATING_INSTRUCTIONS_1945_57084/>) | variant identification, published dimensions, powerplant description, bubble-canopy confirmation | **Public domain** (US federal work) | no | §1a: length 36 ft 1 in, height 14 ft 2 in, span 40 ft 9-5/16 in; §1b: "jettisonable, bubble-type canopy"; §3: R-2800 with geared and turbo superchargers, water injection for War Emergency Power. |
| Wikimedia Commons, `File:Republic P-47N Thunderbolt 3-view line drawing.png` (AN 01-65BC-2, revised 20 Mar 1945) — <https://commons.wikimedia.org/wiki/File:Republic_P-47N_Thunderbolt_3-view_line_drawing.png> | visual cross-check of the production bubble canopy and cut-down spine, not traced | Public domain (US federal work) | no | The N's canopy is the same bubble type as the D-25/30; its wing (square tips, greater span) and taller fin are not used. |
| `wwiiaircraftperformance.org` P-47 pages; Republic/AAF performance summaries as quoted by Baugher, National Museum of the USAF and Skytamer | performance anchors (not shape) | public data | no | 429 mph at 30,000 ft (D-25), 2,000 hp take-off / 2,300 hp WEP, 3,200 ft/min initial climb, 42,000 ft service ceiling; secondary sources quote 2,430–2,535 hp WEP (see `validation.md`). |

Shape notes:

- Huge oval R-2800 cowling with the oil-cooler/intercooler intakes under the
  chin; the turbo-supercharger ducting runs under the belly to the waste gate
  and exhaust at the tail; four-blade Curtiss Electric paddle propeller,
  3.71 m diameter, with a long pointed spinner.
- Elliptical wing, 6° dihedral (the front view of the drawing carries the 6°
  callout), root chord ~2.79 m, blunt rounded tips; eight .50 cal guns in the
  wings (four per side) with the muzzles in the leading edge.
- Bubble canopy from the D-25 block with the cut-down rear fuselage. The D-25
  has **no dorsal fin fillet**; the fillet was introduced on the D-30 and
  retrofitted to many D-25s in service. The fin and rudder are otherwise the
  razorback shape.
- Wide-track main gear retracting inward into the wing, long tailwheel leg;
  the tail-down stance is ~12° (the drawing's "12°" datum).
- Paint: 9th Air Force fighter-bomber group in Normandy, June 1944 — olive drab
  41 over neutral grey 43, full-wrap invasion stripes (five black/white bands,
  wings and fuselage) ordered 4 June 1944, star-and-bar national insignia,
  squadron code ahead of the star and individual letter behind, serial on the
  fin. Representative serial from the P-47D-25-RE block.

Measured with `tools/blender/validate_aircraft.py` (gear down, prop disc):
span **12.42 m**, length **10.946 m** (0.5 % short), height **4.318 m** over
the wheels with the propeller vertical — the published 14 ft 2 in (4.32 m);
the 4.47 m figure in some summaries is the P-47N. The honest flood-fill masks
(side/top/front, no typed polygon) give side **0.889 raw / 0.914** with the
5.0 x 0.55 m razorback-canopy/cut-down-spine band excluded, top **0.949**, and
front **0.30** reported but not used: the sheet's front view is a schematic with
the wing drawn as a thin line, while the model keeps the published 15 %/9 %
section and 6° dihedral. The side is below the 0.93 target because of the residual
fin/cowl shape, not the variant band. LOD0 **21,116 tris**, GLB **9.5 MB**,
bundle **27 MB**. Takeoff **646 m** (23 s, 47.9 m/s). Blueprint config:
`art/aircraft/p47d-25/blueprint.json`; profiles:
`art/aircraft/p47d-25/profiles.json`; mask-on-source proofs:
`build/blueprint/p47d-25/p47d-25-mask-on-source-{side,top,front}.png`; full
results in `game/assets/aircraft/p47d-25/validation.md`.

In-engine review (2026-12-02, rework): the nine gallery views in
`docs/media/aircraft/snapshots/p47d-25/` show a recognisable D-25 — the deep
R-2800 cowl with the chin intake, three exhausts per side, the turbo belly
duct, an elliptical wing with rounded tips, a thin elliptical tailplane and a
drawing-outline fin without the dorsal fillet — in olive drab over neutral grey.
The star-and-bar is complete (blue disc, white star, white bars with blue
outlines), the five wing bands are chordwise and inboard of the insignia, and
the fuselage bands wrap the rear fuselage between the K and the tailplane. The
port-side zoom reads A8 ahead of the star and K aft; the starboard side reads K
ahead of the star and A8 aft without mirrored glyphs (the earlier stray 'ƎK' was
the malformed bar, not the letter). The serial 42-26641 reads on the fin in the
rear 3/4 views; the top view confirms the upper-wing star-and-bar and the
rear-fuselage stripes. Remaining accepted limitations: the side silhouette is
0.914 (below 0.93) from the fin/cowl residual and the drawing's razorback
variant; the canopy is a simple dome rather than the blown D-25 shape. In-flight
shots: `docs/media/aircraft/snapshots/inflight/p47d-25-chase.jpg` and
`...-cockpit.jpg` (N-3B sight, US panel, imperial HUD).

## Hawker Typhoon Mk Ib (late production, 1944)

### Cockpit

| Reference | Use | Committed? |
| --- | --- | --- |
| Air Ministry, [A.P.1804A, *Pilot's Notes for Typhoon Marks IA and IB*](https://www.spruemaster.com/wp-content/gallery/manual/Hawker-Typhoon-1A1B-Pilots-Manual.pdf), Part V figs. 1–3; [AIR 10/5966](https://discovery.nationalarchives.gov.uk/details/r/C3309765) | Nominal tank sizes, blind-flying panel, engine gauges, port quadrant and hydraulic selectors, starboard switchgear. Plates show the earlier door-type cabin; door hardware is not carried into the slider. | no |
| F/O B. Bridge, [IWM CH 13344](https://www.iwm.org.uk/collections/item/object/205127004), Typhoon IB MN304 at Thorney Island, 1944 | Period sliding bubble and windscreen silhouette, not instrument layout. Low-resolution private review only, under the museum's non-commercial licence. | no |

The cockpit uses the shipped sliding-hood loft and a representative RAF Mk II
reflector, not a reconstruction of MN304. Geometry and dial art are original.

### Exterior (Photoreal Rebuild 2026-12-09)

> **2026-12-09 3D-only photoreal exterior rebuild (`feature/0006-typhoon-1b-photoreal`):** the exterior base mesh adapts the CC BY 4.0 `manilov.ap` *"Hawker Tempest V"* (`art/reference-models/tempest-manilov/source/tempest.zip` -> `tempest.WRL`, Sketchfab `534490e7624d41f791cad16fd6a1a7b8`) in `tools/blender/build_typhoon.py` into authentic **Hawker Typhoon Mk Ib** proportions (`12.674 × 9.732 m`, `THRUST_Z = -0.050 m`), deriving the sleek low-profile teardrop bubble canopy (`CANOPY_TOP_POINTS` peaking at `Z = +0.910 m`) directly from `tempest.WRL`'s 3D `kab_G_G01` geometry and rebuilding `typhoon-1b_cockpit.glb` via untouched `tools/blender/build_typhoon_cockpit.py` for zero interior poke-through. The old FM 30-30 early-Typhoon recognition card (`FM30-30_p85_typhoon.png`) and exaggerated `blueprint.json`/`profiles.json` dome are dropped. Replaces the Tempest elliptical wing and dorsal-strake tail with thick NACA 2219→2213 straight-tapered wings (`1°` inner anhedral / `5.5°` outer dihedral), 4× protruding 20 mm Hispano Mk II cannons with tapered fairings & coiled recoil springs, deep Sabre IIA chin radiator bath with recessed oil-cooler matrix & louvers, 12× recessed exhaust stubs, shorter rounded Typhoon tailplane & vertical fin, carved RAF Interior Grey-Green wheel wells + wide-track 4.14 m Dowty gear, clear windscreen & sliding bubble `Canopy`/`CanopyHood`, and `CanopyFrameLegacy` with seated 1944 RAF pilot, paired with 100% original 4K/2K procedural PBR textures (`tools/blender/build_typhoon_skin.py`, Protected ADR-0015) depicting No. 198 Sqn `TP-V`, serial `MN526` in June 1944 2nd TAF Day Fighter Scheme with D-Day invasion stripes; see `game/assets/aircraft/typhoon-1b/LICENSE`.

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Sketchfab `534490e7624d41f791cad16fd6a1a7b8` (*"Hawker Tempest V"* by `manilov.ap`, `tempest.WRL` inside `tempest.zip`) — `art/reference-models/tempest-manilov/source/tempest.zip` | **Photoreal exterior base mesh & 3D bubble canopy (2026-12-09):** adapted in `tools/blender/build_typhoon.py` (converted from 3ds Max VRML97, third-party materials/textures stripped, aligned to Iron Skies `12.674 × 9.732 m` Typhoon Mk Ib datum, `kab_G_G01` sleek teardrop canopy adapted directly to `SILL_Z = +0.460 m`, cockpit flanks/sill sculpted, `typhoon-1b_cockpit.glb` rebuilt from untouched `build_typhoon_cockpit.py`, combined with thick NACA 2219 Typhoon wing, 4× protruding 20 mm Hispano Mk II cannons + recoil springs, deep Sabre IIA chin radiator + louvers + `RadiatorFlap`, 12× Sabre exhausts, shorter rounded Typhoon tailplane & vertical fin, carved wheel wells, Dowty wide-track gear, seated pilot) | **CC BY 4.0** (adapted base mesh geometry; see `game/assets/aircraft/typhoon-1b/LICENSE`); textures, skin builder & hero cockpit **Protected** (ADR-0015) | Adapted mesh (`typhoon-1b_lod{0,1,2}.glb`) ships with attribution & modification notice in `game/assets/aircraft/typhoon-1b/LICENSE`; original source archive does not ship | Paired with 100% original 4K/2K procedural PBR textures (`tools/blender/build_typhoon_skin.py`) in June 1944 D-Day RAF 2nd TAF No. 198 Sqn `TP-V` `MN526` scheme (`Dark Green` / `Ocean Grey` / `Medium Sea Grey`, Sky spinner & tail band, yellow LE strips, red gun patches, June 1944 under-wing/under-fuselage Normandy stripes). |
| Hawker Typhoon Mk Ib Pilot's Notes (AP 1804B, 1944) and the A&AEE/AFDU Typhoon trials summarised on `wwiiaircraftperformance.org` | variant identification, weights, power ratings and speed/climb anchors (not shape) | public data / Crown Copyright expired (pre-1974 published work) | no | See `validation.md` for the exact figures and citations. |

Shape notes (3D-model-only rebuild):

- Span 12.674 m (41 ft 7 in), length 9.732 m (31 ft 11½ in), thick NACA 2219→2213 wing with inverted-gull centre section (`1°` anhedral inboard, `5.5°` dihedral outboard), deep chin radiator fed by the big oval intake under the nose, six exhaust stubs per side, four protruding 20 mm Hispano Mk II barrels + recoil springs in the leading edge, wide-track 4.14 m Dowty gear retracting inboard, shorter rounded Typhoon tailplane and vertical fin without dorsal strake, and sleek `kab_G_G01` 3D-model teardrop bubble canopy (`Z = +0.910 m` peak above `SILL_Z = +0.460 m`).
- Paint: RAF Day Fighter Scheme Ocean Grey / Dark Green disruptive upper over Medium Sea Grey undersides, Sky spinner and 18 in rear-fuselage band; June 1944 2nd TAF No. 198 Sqn `TP-V` `MN526` with under-wing and under-fuselage Normandy invasion stripes, yellow LE fighter strips, red doped gun patches, stressed-skin panel seams, Dzus fasteners, Sabre exhaust soot, and 20 mm cordite fouling.

Measured with `tools/blender/validate_aircraft.py` (gear down, propeller disc):
span **12.674 m**, length **9.7407 m** (`+0.09%`), height **3.93 m** over wheels and
propeller disc, LOD0 **42,320 tris**. Full results in
`game/assets/aircraft/typhoon-1b/validation.md` and gallery snapshots in
`docs/media/aircraft/snapshots/typhoon-1b/`.

## Douglas C-47A-DL/-DK Skytrain

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| NASA Dryden Flight Research Center, *Douglas C-47/R4D Skytrain 3-view line drawings*, NASA Photo ID EG-0016-01 (February 1998) — <https://www1.dfrc.nasa.gov/Gallery/Graphics/C-47/Large/EG-0016-01.gif>, Commons file page <https://commons.wikimedia.org/wiki/File:Douglas_C-47_Skytrain_3-view_line_drawing.gif> | **side and plan** traced into `profiles.json`; front reported | **Public domain** (US federal government work, PD-USGov-NASA, 17 U.S.C. § 105) | drawing committed in `docs/art/reference/c47/c47-nasa-EG-0016-01.png` with sibling `.LICENSE`; model CC BY 4.0 | 2,919 × 1,939 px thin-line general arrangement at c. 62–63 px/m. True side elevation (stepped cockpit, retracted-wheel bulge, fixed tailwheel). Its plan is **visible-line**, but it does draw both engine nacelles and the propellers; the propeller blades outside the nacelles are erased, the tail-cone interior is inked and the nacelle outlines are sealed out to the cowl front, so the flood fill includes both nacelles. The plan omits only the wing-root fairing. |
| US Department of the Army / Department of the Navy, FM 30-30 (AFM 50-40, OPNAV 32P-1200), *Aircraft Recognition Pictorial Manual*, 1954, page 197 ("DOUGLAS C-47 SKYTRAIN") — <https://bits.de/NRANEU/others/amd-us-archive/FM30-30%281954%29.pdf> | committed source, **not used for the plan/front masks** | **Public domain** (US federal work, 17 U.S.C. § 105) | drawing committed in `docs/art/reference/c47/c47-fm30-30-1954-p197.png` with sibling `.LICENSE`; model CC BY 4.0 | 860 × 1,620 px crop of the 300 dpi page. The plan silhouette is cut off at the page edge (only the port wing is complete) and its planform is a recognition-card stylisation, so it cannot be an honest full-plan mask; it is kept as a licence-cleared cross-check, not traced. |
| Douglas C-47A-DL/-DK *Pilot's Flight Operating Instructions* (T.O. 01-40NC-1, 1943) / USAAF Standard Aircraft Characteristics and Douglas data sheets (see `validation.md`) | weights, engine ratings, speed/climb/stall/ceiling anchors | public data / US federal work | no | Not a shape source. |
| USAAF, *C-47 Systems Training Manual* (T.O. 1C-47 series), landing-gear and fuselage sections | main-gear spread and fuselage width | US federal work | no | "Main landing gear spread — 18 feet 6 inches" (5.64 m, engine/gear axes ±2.82 m); fuselage width maximum 8 ft 1 in (2.46 m). |
| Imperial War Museums, American Air Museum record for 42-92847 ("That's All, Brother") — <https://americanarchive.iwm.org.uk/archive/aircraft/42-92847> | marking layout: "3X" on the nose, "W" on the vertical stabilizer / tail fin | reference-only (record text) | no | Resolves the individual-letter question: the W is on the fin only, not aft of the star; the serial 292847 is repeated on the fin of both sides. |
| Wikimedia Commons, `Category:42-92847 (aircraft)` — preserved C-47A-15-DK 42-92847 "That's All, Brother", 87th TCS / 438th TCG, June 1944 | marking layout cross-check (both sides, fin, stripes) | varies per file (CC BY / CC BY-SA) | no | reference-only; used only to read the 3X-W code, the fin serial and the rear-fuselage stripe layout, never traced. |

Shape notes and the drawing delta:

- The target **C-47A-DL/-DK** differs from the C-47 only in the 24 V
  electrical system and minor equipment; there is **no external airframe
  delta**, so no region is excluded from the blueprint score.
- The astrodome (the clear navigation bubble on the cabin roof behind the
  cockpit) is not drawn on either sheet; it is added from the C-47 arrangement
  and is listed as a model feature, not as an excluded drawing band.
- The NASA side view is a **three-point ground attitude**. The cabin-window
  centres rise toward the nose at **9.6°** over the drawing's horizontal ground
  line (five window centres, residuals < 0.13 px); the straight cabin roof over
  the same span is **10.7°**. The commonly published DC-3/C-47 three-point
  attitude is about 11° (e.g. the DC-3 "wheel landings and groundloops"
  discussion, PPRuNe: "The DC-3, with an eleven degree three point attitude…"),
  so the two agree within ~1.5°. `views.side.rotate_deg: 9.6`
  de-rotates the view about its centre and the profiles are re-anchored on the
  level datum; the levelled model has the fin top **3.90 m** above the datum
  (2.40 m above the 1.50 m cabin roof), the tailplane at 0.85 m near the datum
  and the window row at +0.45 m. The published 5.16 m height is measured from
  the ground to the fin top in the three-point attitude, not on the level axis.
- Round-section fuselage of near-constant diameter, tapering into the tail; the
  drawing's fuselage is 2.46 m wide (the model 2.50 m); the nose half-width is
  measured on the plan and grows smoothly from 0.24 m at s = 1.4 to the 1.245 m
  cabin maximum at s = 5.5, so the cockpit section is no longer wider than the
  cabin; stepped cockpit glazing with a flat windscreen and side panes; large
  double cargo door on the port side aft of the wing; small passenger door
  forward.
- Wing: the NASA plan's leading and trailing edges are traced directly (the
  inner station is extended to the centreline, which gives the 14 ft 2 in
  centre-section chord and the published gross area); tapered outer panels with a
  swept leading edge and an almost straight trailing edge; the centre section is
  flat and the dihedral (about 5.5°) is on the outer panels only. Two R-1830
  nacelles on the ±2.82 m main-gear-spread axes (the drawing's ±2.87 m); the main
  gear retracts aft into the nacelles and the wheels remain partly exposed when
  retracted.
- Tailplane dihedral 0; fixed tailwheel; large rounded fin and rudder with trim
  tabs. The rear fuselage ends in the drawing's tail cone at s = 19.30 m (the
  rudder trailing edge continues to 19.43 m).
- Paint: USAAF Olive Drab 41 over Neutral Gray 43 — OD upper surfaces and
  fuselage sides down to a soft demarcation at the wing-root/lower-window level,
  NG belly and lower wing; star-and-bar (1943–47 pattern with blue outline and
  bars) on the fuselage sides and the upper port/lower starboard wing; five 18 in
  white/black/white/black/white June 1944 invasion-stripe bands around the rear
  fuselage between the cargo door/star and the tailplane leading edge and
  chordwise on both wings outboard of the nacelles; 87th TCS code `3X` on the
  forward fuselage sides aft of the cockpit windows, individual letter `W` and
  yellow serial `292847` on the fin of both sides.

**Two-source decision (revised on review).** The first pass used the NASA side
and the FM-card plan, but the FM plan is cut at the page edge and stylises the
wing, and the first pass's own NASA-plan mask was paired with hand-set wing and
nacelle stations, giving top 0.799. The rework keeps the NASA sheet for both
side and plan: its plan does draw both nacelles, and tracing the drawing's own
leading/trailing edges and putting the nacelles on the ±2.82 m axes lifts the
honest top score to 0.959. The FM card remains committed as a licence-cleared
cross-check but is no longer a mask source.

Measured with `tools/blender/validate_aircraft.py` (gear down, propeller disc):
span **29.11 m**, length **19.28 m** bounding (the fuselage datum length is
19.43 m), height **6.795 m** including the extended main wheel (the levelled
fin top is 3.90 m above the datum and 6.24 m above the retracted wheel). Side
IoU **0.931**, top **0.971**, front **0.564** (reported; the front view is a
thin outline with the propellers/gear and is not used to bend the model). The
mask-on-source proofs are
`build/blueprint/c47/c47-mask-on-source-{side,top,front}.png`. LOD0 **16,612
tris**, GLB **7.7 MB**, bundle **22 MB** (masters + extracted copies); LOD1/2
and the impostor were rebuilt. Blueprint config:
`art/aircraft/c47/blueprint.json`; profiles: `art/aircraft/c47/profiles.json`;
full results in `game/assets/aircraft/c47/validation.md`.

In-engine review (2026-12-02, second rework): the nine gallery views in
`docs/media/aircraft/snapshots/c47/` show a recognisable twin transport with the
round fuselage, the stepped flush windscreen, two R-1830 nacelles on the
inboard axes, the big rounded fin/rudder, the fixed tailwheel and the tail cone
reaching the drawing's tail point. The airframe is now level: the cabin window
row is horizontal, the fin top is clearly above the cabin roof, and the
tailplane sits near the datum. The star-and-bar is centred on the flat cabin
side between the wing trailing edge and the cargo door with its blue outline
clear of the wing-root fillet (the first pass's fillet ridge is gone), and the
nose → cabin transition is smooth. The fuselage sides read OD down to the wing
root with the NG belly; the five white/black/white/black/white fuselage bands sit
between the cargo-door/star and the tailplane leading edge, and the wing bands
are chordwise outboard of the nacelles on both surfaces. `3X` reads on both
forward fuselage sides aft of the cockpit windows, the nose art is clear of it,
and the fin carries `W` and the full yellow `292847` on both sides. The zoomed
crops are `port-markings.jpg` / `starboard-markings.jpg`, `rear-markings.jpg`
and `top-markings.jpg`, cropped from the gallery snapshots after the orchestrator's
paint fix (fin codes inside the side projection, rear-fuselage bands around the
fuselage at y −5.85…−8.14 in all four views, de-icer boots along the leading
edges); the gallery has no bottom preset, so the lower surfaces are checked in
the `top`/`front-3-4-low` views and the albedo bake. Takeoff is measured at
783 m (see `validation.md`). The Ju 88 takeoff run is marginal (the test
autopilot rotates at a fixed 45 m/s and the Ju 88 porpoises at the stall edge):
1,180 m on `main`, a stall back onto the runway in this worktree — a test
autopilot follow-up, not a C-47 change.

## Martin B-26B Marauder

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| US Army Air Forces, *Erection and Maintenance Instructions for Airplanes: Army Models B-26B-1, B-26C, B-26F and B-26G; Navy Models JM-1 and JM-2; British Models Marauder II and III*, AN 01-35E-2, 1945, p. 7 ("revised 25 August 1945") — Commons file page <https://commons.wikimedia.org/wiki/File:Martin_B-26B_Marauder_3-view_line_drawing.png> | **side elevation** traced into `profiles.json` | **Public domain** (US federal work, 17 U.S.C. § 105; Commons records "Public domain", author "U.S. Military", date 1945-08-25) | drawing committed in `docs/art/reference/b26b/b26b-AN01-35E-2-3view.png` with sibling `.LICENSE`; model CC BY 4.0 | 1745 × 2432 px thin-line general arrangement, supplied by the National Museum of the USAF. The sheet prints the dimensions used for scale: 852 in total span (21.641 m), 697.892 in overall length (17.726 m), 258.134 in height to the ground (6.557 m), 131.5 in engine centres (3.34 m), 166.749 in wing root chord (4.235 m). |
| US War Department FM 30-30 / Navy BUAER 3, April 1943, "B-26 'MARAUDER', Army B-26B, C" recognition card — Commons file page <https://commons.wikimedia.org/wiki/File:B-26_MARAUDER_3view.jpg> | **plan and front** traced into `profiles.json` | **Public domain** (US federal work; Commons records "Public domain") | drawing committed in `docs/art/reference/b26b/b26b-FM30-30-1943-B26-card.jpg` with sibling `.LICENSE`; model CC BY 4.0 | 2952 × 1788 px card. Its solid plan prints and draws the 71 ft span, 58 ft 3 in length and both nacelles, and its longitudinal stations agree with the AN side elevation (wing 6.0–9.6 m, tailplane 14.6–16.6 m). |

Shape notes and the drawing delta:

- **Why the plan comes from the card, not the AN sheet.** The AN plan is a thin
  visible-line general arrangement: its dimension lines and callouts lie outside
  the silhouette, its glazed nose is an open outline, and a per-view ink opening
  thin enough to erase the callouts also erodes the drawing's own thin inboard
  wing outline and lets the flood fill into the port wing. Worse, measured
  against its own side elevation the AN plan places the wing ~4 m and the fin
  ~2 m further aft, so it cannot be the same airframe at one scale. The card's
  plan is a solid silhouette at 38.9 px/m, draws both nacelles, and agrees with
  the side view; it is the honest top source. The AN plan was still useful: its
  printed dimensions (span, length, engine centres, root chord) set the scale
  and the wing datum.
- The target is the **B-26B-55-MA** (last B-26B block, long wing from the
  B-26B-10, tall fin). The drawings are the B-26B-1/B-26C airframe. Between
  B-26B-1 and B-55 the external airframe is unchanged apart from the Bell M-6
  power-boost tail turret and the package-gun/waist-gun installations, which are
  modelled as details, so **no `exclude_regions_m` band is used**. The drawing's
  length 697.892 in is 1.1 in (0.028 m) shorter than the published 58 ft 3 in
  (699 in); the model is scaled to the drawing's own figure and the published
  17.75 m is recorded as the round number (0.16 %, below scan resolution).
- Attitude: measured, not assumed. The side elevation is a **level general
  arrangement** drawn on the fuselage/thrust datum, not a three-point ground
  view. A least-squares fit to the dash-dot fuselage datum over x = 900–1450 px
  gives −0.73° (nose down 0.73° on the page) and the drawn ground line over
  x = 200–1480 px gives +0.14°; an independent fit of the datum over x = 200–400
  px gives −0.62°. The vertical dimension extension at the nose is 0.16° off
  vertical, so the scan skew is of the same order. `views.side` therefore has
  **no `rotate_deg`**: the drawing's own fuselage datum is the loft datum and
  the residual is under 1°. The wheels are drawn as separate circles tangent to
  the ground line with the gear legs omitted, the layout of a level arrangement;
  on a tricycle type that is close to the ground stance, as expected.
- Fuselage: long, almost cylindrical, maximum half-width 1.28 m (2.56 m, the
  drawn plan; the AN sheet's printed 47 in half-width is 1.19 m, 2.39 m full,
  within the scan's line width); bombardier glazing measured on the side
  elevation as a 34.5 in (0.876 m) cone at the tip (model 0.90 m), with solid
  painted metal from there back to the stepped flush windscreen; cabin roof
  1.135 m above the thrust line, dorsal-turret ring at
  s = 8.55, astrodome at s = 12.0, tall rounded fin whose top is 3.72 m above
  the thrust line (well above the cabin roof). The 2026-12-03 mask correction
  removes the 258.134 in top-extension band, 64.041 in fin leaders/arrowheads,
  tail/overall-length stubs, sloped/90° nose leaders, the `THRUST`/`FUSELAGE`
  callout stub, and remaining cabin callout ink; four short cap arcs rejoin the
  drawing's rounded outline. Nose, belly and nacelle extensions were
  rechecked and do not seal new mask regions.
- Wing: 71 ft span, 658 ft² (61.1 m²), root chord 4.235 m from the printed
  166.749 in, leading edge from s 5.40 at the centreline to 7.55 at the tip,
  trailing edge 9.64 to 7.72; nacelles on the **plan's measured axes ±3.68 m**
  (the plan draws them there; the same sheet's front elevation prints 131.5 in =
  3.34 m — a 0.34 m disagreement inside one drawing, recorded and resolved in
  favour of the plan because it is the scored view). Tricycle gear: nose leg
  under the bombardier station at s = 1.85, main legs in the nacelles at
  s = 7.15.
- Paint: **"Flak-Bait"**, Martin B-26B-25-MA 41-31773, 449th Bomb Squadron,
  322nd Bomb Group, 9th Air Force — the closest documented B-26B block to the
  -55, and the aircraft the National Air and Space Museum records as flying two
  missions on D-Day. Olive Drab 41 over Neutral Gray 43, fuselage codes
  **PN-O** (0.32 m cap height, centred at z 0.28 m on the flat side; PN forward
  of the star, O aft, on both sides), fin serial painted **131773** (USAAF
  practice drops the first digit of fiscal year 41-), star-and-bar 1943–47 on
  the fuselage sides at s 10.7 (behind the wing trailing edge) and on the upper
  port / lower starboard wing, full-wrap June 1944 invasion stripes at
  s 12.3–14.6 around the rear fuselage and x 6.2–8.5 chordwise on both wings.
  Sources: NASM object record `nasm_A19600297000` (serial, unit, codes), IWM
  Roger Freeman Collection FRE 7083/FRE 7086 (the port photographs show the
  yellow **131773** and the 322nd BG code order; the 322nd practice is 40 in
  codes, but the flat side band between the nacelle and shoulder is only
  0.23 m, so the model uses the largest complete 0.32 m letter), and the IWM
  American Air Museum record for 41-31773. No group tail band is painted
  because none is documented for the 322nd BG.

The corrected AN side mask scores **0.932** with the old merged model and
**0.932** after rebuilding the fin from the cleaned profile; top is **0.944**
and the front is **0.763** reported. The fin bound is 0.300 m wide × 3.027 m
long × 2.770 m high; the rudder is 0.331 × 2.656 × 2.000 m. In-engine port
and starboard fin crops retain complete yellow `131773`, and the rear view
shows the rounded thin fin without the former dimension trapezoid.

## Boeing B-17G Flying Fortress

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| US Army Air Forces, Technical Order No. 01-20EF-2, page 2, B-17F general arrangement — Commons file page <https://commons.wikimedia.org/wiki/File:Boeing_B-17F_Flying_Fortress_3-view_line_drawing.png> | **side and plan mask source** (dimensioned general arrangement; internal cutaways inked) | **Public domain** (US federal work, 17 U.S.C. § 105; Commons records "Public domain", author "U.S. Military", source T.O. 01-20EF-2) | drawing committed in `docs/art/reference/b17g/b17g-TO01-20EF-2-3view.png` with sibling `.LICENSE`; model CC BY 4.0 | 1718 × 2391 px thin-line general arrangement at c. 55 px/m. Prints span 103'-9.36", length 74'-8.90", height 19'-1". |
| US Departments of the Army, Navy and Air Force, FM 30-30 / OPNAV 32P-1200 / AFM 50-40, June 1954, p. 153, B-17G (June 1950) recognition card — <https://bits.de/NRANEU/others/amd-us-archive/FM30-30%281954%29.pdf> | variant/paint cross-check only; the halftone card is **not** a mask source | **Public domain** (US federal work, 17 U.S.C. § 105) | drawing committed in `docs/art/reference/b17g/b17g-FM30-30-1950-p153.png` with sibling `.LICENSE`; model CC BY 4.0 | 3522 × 4423 px at 400 dpi. Solid B-17G silhouettes (B-17G and B-17H/PB-1), chin turret included; the card prints span 103 ft 10 in and length 74 ft 9 in. The side is a solid in-flight silhouette (no gear/ground), the plan is a solid top view with all four nacelles. |
| US Air Force, Air Materiel Command, *Standard Aircraft Characteristics: B-17G Flying Fortress*, 27 April 1949, page 2 — <https://wwiiaircraftperformance.org/B-17/B-17G_Standard_Aircraft_Characteristics.pdf> | **B-17G chin-turret outline**, front-view cross-check and performance figures | **Public domain** (US federal work, 17 U.S.C. § 105) | page committed in `docs/art/reference/b17g/b17g-SAC-1949-page2.jpg` with sibling `.LICENSE`; model CC BY 4.0 | 2282 × 1712 px page scan (200 dpi). The three-view is only c. 22 px/m, so it is not the mask source; it identifies the G's Bendix chin turret and supplies wing area 1,420 ft², AR 7.58, 67,860 lb take-off, 89.0 kn power-off stall, 3,780 ft ground run and 630 ft/min initial climb. |

Shape notes and the drawing delta:

- **Why the T.O. general arrangement, not the card, is the mask source.** The
  T.O. 01-20EF-2 page is a dimensioned general arrangement with internal
  arrangement detail, but its outer skin is continuous on all three views.
  The cockpit, engine-bay, waist-window and tailplane cutaways are inked
  solid inside their own drawn outlines, the wing-root belly skin is re-inked
  where the cutaway leaves it open, and the flood fill then gives an honest
  silhouette. The FM 30-30 card is the unusable source: it is a halftone
  photograph-like silhouette whose white star and codes punch through the
  black fill; the first B-17G pass traced it and got a side mask with the fin
  and tailplane missing (IoU 0.543). The card is kept only as a variant/paint
  cross-check. The side clean removes the 19'-1" height leaders (including the
  horizontal extension touching the fin cap), the 48'-2.92"/16'-2"
  cap-extension ink, the 51'/48'/74' tail extension stubs and the sloped
  ground line; the true fin/fillet interior and rounded cap arc are inked
  inside the open drawn outline. The plan proof was rechecked after the change
  and its existing dimension erases leave both rounded tips, all four
  nacelles and the fuselage outline intact. Masks: side 22.78 x 6.01 m, plan
  22.78 x 31.63 m; **side IoU 0.957, top 0.953** (front 0.453, reported
  only because the sheet draws four propeller discs and the gear down).
- **Attitude: measured, not assumed.** The side elevation is drawn on the
  **fuselage datum**, not in the three-point stance: the dash-dot datum runs
  horizontally through the nose (least-squares fit over the nose and cabin:
  slope within 0.6° of horizontal, scan skew) and the sloped line below it is
  the printed **6°33' ground line**. **No `rotate_deg` is applied**; the gear
  and wheels are dashed/retracted below a level airframe. The published
  three-point stance is **6.5° nose-high** (Barry Schiff, "Flying the Fort",
  AOPA Pilot, June 2012; the EAA B-17 flight training manual); the model's
  gear is sized to that stance, not to the drawing.
- **Nose and glazing.** The B-17G bombardier nose is a **one-piece Plexiglas
  cone** with flush frames, not a ribbed cage: on the side elevation the glazed
  cone runs from the nose tip to the aft frame at s ≈ 1.90 m, with solid
  painted metal aft to the stepped flush windscreen. The Bendix chin turret
  sits below the nose from s ≈ 1.4 to 2.4 m, c. 0.96 m across and 0.20 m deep
  below the skin, with two .50s; it is the only silhouette addition over the
  F drawing (no exclusion band is needed at the measured IoU).
- **Fuselage.** Long, almost cylindrical; plan half-width 1.15 m at the cabin
  (2.30 m full on the drawing; the published 2.44 m includes the skin fairings),
  narrowing to a rounded tail cone. The rear fuselage top rises into a long,
  thin dorsal fin/fillet: the corrected drawing has an S-curved fairing into
  a rounded cap, not the straight diagonal that the height leader previously
  sealed into the mask. Fin top is c. 3.74 m above the thrust line (rounded
  cap closure above the 3.72 m top extracted row), with the tailplane near the
  datum (z c. 0.75 m). The rudder is the aft part of the same continuous
  airfoil on the drawing's slanted hinge line (s = 20.2324 + 0.07019 z,
  top seam z = 3.34 m, bottom z = 0.12 m), with a rounded nose, 8 mm gap and
  the fixed fin cap overhanging above the rudder top. The T.O. front view does
  not dimension its section, so the loft uses a 0.18–0.36 m physical thickness
  (0.35 m at the root; 0.356 m measured full-width bound), not a percentage of
  the 10.9 m long side-view chord. The side drawing is windowed over the fin,
  nacelles, turrets, glazing frames and ground/leader ink; the plan half-width
  is windowed over the wing and tailplane so it cannot follow the span.
- **Wing and nacelles.** Span 31.62 m, area 131.9 m², AR 7.58, root NACA 0018,
  tip NACA 0010, MAC 177.5 in (4.51 m). The plan measures the wing root chord
  **s 4.55–10.62 m**, leading-edge sweepback **8.2°** (printed 8°9') and the
  trailing edge swept **5°** forward, with the last metre rounded into the
  tip. The printed nacelle axes are 21'-1.52" (6.44 m) for the inner pair and
  11'-5.82" (3.50 m) to the outers, i.e. **±3.22 / ±6.72 m**, with the outer
  pair 0.5 m further aft on the swept axes. Hamilton Standard three-blade
  propellers, 3.53 m diameter. The previous card pass had the wing root at
  s 8.8–13.7 and the nacelles at ±2.72/±8.10, which was 4 m aft and 1.4 m too
  wide.
- **Paint.** **"Nine-O-Nine"**, Boeing B-17G-30-BO 42-31909, 323rd Bomb
  Squadron, 91st Bomb Group (1st Bomb Division, 8th Air Force), RAF
  Bassingbourn, June 1944. Olive Drab 41 over Neutral Gray 43 (one of the last
  B-17s delivered in factory camouflage), 91st BG "Triangle-A" group marking on
  the fin and upper starboard wing, squadron code **OR** forward of the
  star-and-bar and individual letter **R** aft, fin serial **231909** in USAAF
  form. The 0.55 m codes have approximately 0.5 m clear gaps from the star's
  bars on both sides, matching the cited period photographs without touching
  or punching a dark rectangle through the bar field. Sources: IWM American
  Air Museum record for 42-31909; *The B-17 Flying
  Fortress Story* (Freeman) via b17flyingfortress.de; the 91st BG association
  marking notes. No invasion stripes: the 6 June 1944 AEAF order applied to
  tactical aircraft, and RAF/8th AF four-engine heavies were exempt (IWM,
  "Invasion stripes", and the 91st BG history) — Nine-O-Nine's period
  photographs show none.
- **CoG frame.** Tier B has no cockpit camera, so the model origin is the real
  CoG rather than the rejected 10.50 m cockpit-era station. The T.O. places the
  177.5 in MAC leading edge at s ≈ 5.07 m; assuming 25 % MAC gives
  `s_CoG = 5.07 + 0.25 × 4.5085 = 6.20 m`. Inner/outer engine body arms become
  +2.60/+2.38 m, main contacts `[+0.10, ±3.22, 3.75]` at drawing
  s 6.10 m, and the tail `[-14.80, 0, 2.05]` at s 21.0 m. The main wheel is
  back under the inboard nacelle instead of at the wing trailing edge. Inertia
  is unchanged because it was authored about the CoG, not about the old
  origin. `GearSupportTests` pass; the 14.90 m wheelbase and 1.70 m wheel
  height difference give a 6.51° geometric stance before spring deflection.
- **Measured model (2026-12-03 fin-mask correction).** LOD0 **30,474 tris**, 5.9 MB GLB,
  5.2 MB textures, bundle about 17 MB. The honest T.O. flood-fill masks score
  **side 0.932 / top 0.949**; front **0.392** is reported only because the
  drawing includes four propeller discs and extended gear. Bounding sizes:
  fuselage 2.300 m wide, four separate nacelles 1.520/1.440 m wide, wing
  31.620 m, tailplane 13.100 m, fin 0.356 m full width × 10.100 m long ×
  3.640 m high, rudder 0.369 m full width. The old model scored **0.835**
  against this corrected mask, so the previous 0.940 represented the
  self-consistent leaked wedge rather than the drawn airframe.

In-engine review (2026-12-03 fin-mask correction): the rear and both high 3/4
views show the dorsal fin and fillet as a concave S-curve into a rounded cap,
while the long side
outline remains unchanged. Zoomed port and starboard crops keep the 0.55 m
`OR`/`R` complete and approximately 0.5 m clear of the star-and-bar; the
Triangle-A and `231909` are legible on the port fin. The top view preserves
the straight-taper plan and separate cowl outlines, the rear confirms the
0.356 m fin instead of the former full-width wedge, and the lit lower 3/4 view
shows the chin/ball turrets and inboard main wheels without underside clipping.
The air-start chase image is
`docs/media/aircraft/snapshots/inflight/b17g-air-start.png`.
- **Weapons.** No pilot-fired guns. The 13 × .50 are the Bendix chin (2), cheek
  (2), dorsal (2), ball (2), waist (2), radio-room hatch (1) and tail (2); they
  wait for S2, and bombs wait for S5, so column 6 stays unticked.

## In-engine snapshot review (2026-11-28)

The four airframes are now photographed inside the game from the aircraft gallery
(`scenes/Gallery.tscn`): nine standard views per aircraft in
`docs/media/aircraft/snapshots/<id>/` (front, rear, port, starboard, top, front/rear
3/4 high and low). Regenerate the set with `tools/capture_aircraft_snapshots.sh`.

**Import-cache warning:** Godot serves `game/.godot/imported/*.scn` for a plain
`godot --path game` run and does not reimport rebuilt GLBs. The hero passes rebuilt
all four models at 10:11 while the cache was still from 06:44–07:19, so the first
in-engine review (and the first gallery shots) showed the pre-pass geometry. Always run
`godot --headless --path game --import` before an in-engine art check; the capture
script does this automatically. The Blender review sheets were current throughout.

The evidence-based difference list and the ordered fix plan built from these snapshots
live in [`../specs/0005-aircraft-visual-differences.md`](../specs/0005-aircraft-visual-differences.md).
The method is fixed in [`../adr/0009-aircraft-visual-review-loop.md`](../adr/0009-aircraft-visual-review-loop.md)
and the project skills `.opencode/skills/aircraft-visual-review/` and
`.opencode/skills/aircraft-geometry-pass/`.

## Blueprint intake for spec 0006 (2026-11-28)

Drawings are downloaded into the git-ignored `reference-photos/<id>/blueprints/` with a
`manifest.json`. Only CC0/public-domain drawings may be traced into
`art/aircraft/<id>/profiles.json` (ADR-0010); CC BY-SA files are visual cross-checks.

| File | Aircraft | Licence | Author | Use |
| --- | --- | --- | --- | --- |
| `Supermarine_Spitfire_Mk_Vb_3-view.svg` | Spitfire | **CC0** | Marek Cel | traced side/top profiles (`blueprint.json`, nose +0.35 m for the Mk IX) |
| `Spitfire_MKIX.jpg` | Spitfire | CC BY-SA 3.0 | B. Huber | visual cross-check: Mk IX nose, prop, canopy, gear stance |
| `Spitfire_LF_IX_MK_732_LH_view.jpg`, `..._MK_733_front_view.jpg`, `..._MK_734_overhead_view.jpg` | Spitfire | CC BY-SA 3.0 | RAFMACHEM | visual cross-check |
| `Supermarine_Spitfire_IX_miniature_profile_silhouette.jpg` | Spitfire | CC BY 3.0 | Snapper five | too small to trace (70×19 px) |
| `North_American_P-51D_Mustang_3-view_line_drawing_(no_specs).png` | P-51D | Public domain | U.S. Military | traced side/top profiles |
| `North_American_P-51D_EG-0068-01.svg` | P-51D | Public domain | Tom Tschida | visual cross-check |
| `Junkers_Ju_88_A_3sd_NAN15Aug1943.jpg` | Ju 88 | Public domain | U.S. Navy (NAN, 15 Aug 1943) | traced profiles (low resolution) |
| `Junkers_Ju_88_A-4.svg` | Ju 88 | CC BY-SA 3.0 | Kaboldy | visual cross-check only |
| `Messerschmitt_Bf_109_G-5_3-seiten_neu.jpg` | Bf 109 | CC BY-SA 2.0 de | B. Huber | visual cross-check; tracing needs an owner decision |

## Avro Lancaster B.I (2026-12-03)

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| US War Department FM 30-30 / Navy Department BUAER 3, April 1943, sheet 233, "LANCASTER" (R.A.F. Lancaster I), from the consolidated AN-OPNAV-P24-100 scan — <https://www.maritime.org/doc/id/fm30-30-air/sheet233.htm> | **front, plan and side mask source** | **Public domain** (US federal work, 17 U.S.C. § 105) | drawing committed in `docs/art/reference/lancaster-b1/lancaster-b1-FM30-30-1943-card.jpg` with sibling `.LICENSE`; model CC BY 4.0 | 1000 × 624 px scan; the airframe is at about **9.7 px/m**, so the views are upsampled 6× before cropping. The card is a **solid ink** silhouette (not a halftone photograph): no white national markings are punched through the fill. Prints span 102 ft and length 69 ft 6 in. |
| J. H. Clark, *The Avro Lancaster I*, cut-away, "The Aeroplane", Ministry of Aircraft Production, c. 1943 — NARA 44266126 — <https://commons.wikimedia.org/wiki/File:Avro_Lancaster_B.I_cutaway_drawing,_circa_1943_(44266126).png> | internal layout, 1944 fit cross-check (ventral turret removed, FN50 position, H2S bay) | **Public domain** (PD-UKGov / PD-USGov; Commons records both) | **not committed**; the drawing is an isometric cut-away, not a mask source | 5968 × 3237 px. Used only to confirm that the card's 1943 ventral fairing is the FN.64 turret (removed by 1944) and that R5868's fit had no H2S blister. |

Shape notes and drawing deltas:

- **Masks.** Flood fills of the card's own lines, no typed `silhouette_polygon`.
  The card's rear-fuselage white lines (fin/rudder and tailplane hinge gaps)
  connect to the page border, so `close_px: 14` (post-upsample px) seals them;
  without it the flood carved a wedge out of the rear fuselage (side IoU 0.761).
  All four nacelles are drawn in the plan and included in the mask. Orientation
  checked on the mask-on-source overlay: plan drawn nose-UP, `rotate: -90`
  (clockwise) makes it nose-right and `flip_y` puts starboard at the top; side
  drawn nose-LEFT, `flip_x: true`.
- **Attitude.** The card's side elevation is drawn with the fuselage top line
  level within ~2° (no ground line is printed), so **no `rotate_deg`** is
  applied. The drawn fin-top-to-belly is 35 px where the published three-point
  height (6.25 m) needs 61 px at the length scale: the card is vertically
  compressed, so `views.side.span_m: 5.21` restores `sy` (lesson 29). The
  5.21 m is the published 6.25 m less the 1.04 m belly clearance measured on the
  drawing's wheel/ground line. **Three-point ground angle: 4.4°**, computed
  from the model gear (main contact 2.54 m below the datum at s 6.75, tail
  contact 1.70 m below at s 17.75, wheelbase 11.0 m); no published figure was
  found, so it is stated rather than cited and is verified by the stance test.
- **CoG.** Plan root chord 4.86 m (published 16 ft 0 in = 4.87 m), tip chord
  2.39 m; mean aerodynamic chord 3.765 m, MAC leading edge at s 6.06 m. Origin
  at a **stated 30 % MAC**, s_CoG = 6.06 + 0.30 × 3.765 = **7.19 m** (tier B:
  no cockpit camera). The main wheels sit at s 6.75, 0.44 m ahead of the CoG,
  so the taildragger stance is stable. Gear, nacelle, turret, tailplane and
  every body-frame position are derived in that frame.
- **Planform.** The card's plan matches the printed **nett** wing area
  (1,205 ft² = 111.9 m²); the gross 1,297 ft² (120.5 m²) includes the centre
  section through the fuselage. Model wing area from the traced LE/TE is
  ≈113 m², span 31.09 m. Nacelle axes ±3.50 m and ±7.65 m on the drawn plan;
  fuselage 1.82 m wide (published 1.8 m diameter); twin fins 0.19 m maximum
  thickness at the tailplane tips ±4.93 m. The 1943 card's ventral FN.64
  turret is not built (removed by 1944) and its bump falls inside the traced
  belly band.
- **Variant/fit.** Lancaster B.I, four Merlin XX/22/24, FN5 nose, FN50
  mid-upper, FN20 tail. **No H2S blister is modelled**: no H2S set is recorded
  for R5868 in the June 1944 period used here (the aircraft is documented as a
  standard B.I; the 467 Sqn H2S aircraft were a separate fit), and the brief
  allows the blister to be omitted with a statement. If a period photograph of
  R5868 shows one, it is a small delta on the rear fuselage.
- **Scores.** Side **0.945**, top **0.958**, front **0.818** (front reported
  only: the card draws the propellers edge-on and the gear down, and the score
  renders with blades and gear hidden). Masks 21.18 × 5.21 m and
  21.18 × 31.09 m; overlay mean outline error 7.0 cm (side) and 24.4 cm (top).

## North American B-25J Mitchell (2026-12-03)

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `North American B-25J Mitchell 3-view line drawing.svg`, by MLWatts (5 February 2012) — <https://commons.wikimedia.org/wiki/File:North_American_B-25J_Mitchell_3-view_line_drawing.svg> | **side, plan and front mask source** | **CC0 1.0 Universal** (public domain dedication, as stated on the file page) | drawing committed in `docs/art/reference/b25j/b25j-3view.svg` and its 300 dpi raster `b25j-3view.png`, with sibling `.LICENSE`; model CC BY 4.0 | vector line drawing (SVG, nominal 1024 × 768), not a halftone. Side (nose left), plan (nose left, span vertical, all four nacelles drawn) and front. Rasterised at 300 dpi to 3200 × 2400 for tracing. |
| USAAF **AN 01-60GE-1**, *Pilot's Flight Operating Instructions for B-25J-1, -5, -10, -15, -20, -25 and PBJ-1J*, revised 25 December 1944 (Internet Archive item `AN_01-60GE-1`, CC Public Domain Mark) | variant/fit cross-check (glazed nose, forward Bendix turret, waist windows, Bell tail turret), power settings and single-engine data | **Public domain** (US federal work, 17 U.S.C. § 105) | **not committed** (revision packet, isometric arrangement figures, not a mask source) | Section I figures confirm the J fit; text gives the 44.3 in Hg / 2600 rpm take-off setting, the highest allowable cruise manifold pressures by blower and altitude, and the single-engine ceiling vs gross weight chart. |
| Imperial War Museums **CH 20598**, "North American Mitchell Mark IIs of No. 320 (Dutch) Squadron RAF lined up at Dunsfold", photographer Stanley Arthur Devon — <https://commons.wikimedia.org/wiki/File:Royal_Air_Force-_2nd_Tactical_Air_Force,_1943-1945._CH20598.jpg> | **serial-placement reference**: 320 Sqn Mitchell II FR209's serial is on the rear fuselage aft of the roundel and ahead of the tailplane, in dark characters; the fin carries only the flash | **Public domain** (Crown copyright expired 50 years after creation; IWM non-commercial licence page, Commons PD-UKGov) | **not committed** (reference photograph, not a mask source) | Used only to place HD358; the B-25J paint stays in the February 1945 2nd TAF fit. The photograph is a Mitchell II, not a J, and is not used for shape. |

Shape notes and drawing deltas:

- **Masks.** Flood fills of the drawing's own lines, no typed
  `silhouette_polygon`. Side drawn nose-LEFT → `flip_x`; plan drawn nose-LEFT
  with starboard up → `flip_x` (span already vertical). `close_px` 8 (side) and
  4 (plan) seal the panel/hinge lines. The plan crop also contains the side
  view's forward fuselage and the front view's truncated port wing, both erased
  from a separate plan source in `clean_sources` (the same clean list cannot be
  applied to the shared page because it would erase the side view too — a
  per-view source, as lesson 20). The protruding traversable nose gun is cropped
  out of the side and plan masks: the published 52 ft 11 in is the glazing tip
  to the tail-gun muzzles, and the drawing puts the nose gun ahead of that.
- **Attitude.** The side elevation is a level flying-attitude view (the gear is
  retracted; the wheels are drawn as detached circles below). The fuselage
  datum/belly lines are horizontal within 0.5°, so **no `rotate_deg`**. The
  drawing is vertically compressed (lesson 29): the drawn fin-top-to-ground is
  540 px = 4.46 m at the horizontal length scale, while the published height is
  4.98 m; `views.side.span_m: 4.06` restores the vertical scale so the drawn
  540 px becomes 4.98 m. The front elevation independently draws 4.76 m from
  the prop-tip line to the wheel bottoms at the span scale. With the correction
  the detached main-wheel circle implies a ground line at model z −2.19 m, and
  the published height puts it at −2.21 m: consistent.
- **CoG.** Plan root chord 3.77 m, tip chord 1.48 m (linear LE/TE fits of the
  spanwise runs), mean aerodynamic chord 2.79 m with its leading edge at
  s = 5.01 m aft of the nose tip. Origin at a **stated 25 % MAC** (the B-25
  weight-and-balance manual T.O. 01-1B-40 is not available online; the pilot's
  training manual only says the CG range is "near the leading edge of the wing",
  so 25 % is stated, not cited), s_CoG = 5.01 + 0.25 × 2.79 = **5.71 m**. Tier B:
  no cockpit camera. Gear, engine, nacelle, turret and tail positions are
  derived in that frame; the main wheels (s 6.22) sit 0.51 m behind the CoG and
  the nose wheel (s 1.48) 4.23 m ahead, a stable tricycle.
- **Planform.** The drawn nett wing area is ≈54 m² vs the published gross
  56.7 m² (the gross includes the centre section through the fuselage, as on the
  Lancaster). Nacelle axes ±2.85 m on the drawn plan (the front view's wheel
  centres imply ±2.98 m — recorded disagreement, plan used as the honest view).
  Tailplane half-span 3.40 m, twin fins at the tips (±3.3 m). Fuselage 1.92 m
  wide on the plan.
- **Variant.** B-25J glazed-nose (bombardier) with four fixed .50 package guns in
  fuselage blisters (two per side, pilot-fired), one or two fixed nose guns
  (pilot-fired) and one flexible nose gun (bombardier), Bendix dorsal turret,
  two waist guns and the Bell M-7 tail turret (both turrets and the flexible
  guns wait for S2). Engines: the drawing is a generic B-25J; the -92 engine and
  1,700 hp take-off rating are the late-J fit cited in the published specs.
- **Scores.** Side **0.939**, top **0.946**, front **0.286** (front reported
  only: the drawing's front elevation draws the propeller discs as closed
  circles and the gear down, and truncates the port wing, so it is schematic
  and is not used to bend the model). Masks 16.13 × 4.06 m (side) and
  16.13 × 20.60 m (top); model LOD0 23,356 tris, GLB 6.0 MB, packed textures 5.4 MB
  (4K albedo 1.8, 4K normal 2.3, 2K AO 1.3), model directory 18 MB including
  the Godot-extracted copies and masters. Fuselage 1.94 m wide, wings 20.60 m span, fins
  0.10 m thick, nacelles 1.35 m, dorsal turret 1.20 m, tail turret 1.00 m.
  The model's overall height (gear to fin top) is 4.99 m against the published
  4.98 m.

## Heinkel He 111 H-16

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| US War Department FM 30-30 / Navy Department BUAER 3, *Aircraft Recognition Pictorial Manual*, 1 April 1943, p. 124 — `docs/art/reference/he111-h16/he111-h16-FM30-30-1943-p124.png` | front, plan and side masks; printed span 73 ft 11 in, length 53 ft 8 in | **Public domain** (US federal work) | no (reference) | solid ink recognition card at 600 dpi; committed with a sibling `.LICENSE`. The card is the H-6/K series (same airframe and glazing as the H-16); it prints span 22.53 m and length 16.36 m. The plan is nose-up and the side nose-left; masks are flood fills of the drawing's own lines, with separate clean sources for the neighbouring views and per-view closing/`fill_holes`. The card is stylised: its side view draws a high, shallow wing-root/wheel fairing and no separate nacelle outline, and its plan places the wing about 0.2 m aft of the side, so the honest IoU is side 0.899 / top 0.911 (front 0.856 reported only), below the 0.93 gate; the model is built to the side (playbook lesson 30) and the shortfall is recorded rather than hidden. |
| US Army photograph 342-FH-3A17816, "Wreck of a Heinkel He 111H of KG 53 in France, in November 1944" (Wikimedia Commons) | paint: unit A1+AF, night wave-mirror scheme; fin swastika omitted per repo rule | **Public domain** (US federal work) | no (reference) | caption reads A1+AF or +AR; the photograph is the citation for the unit/date and the documented markings, not a shape source. The wave-mirror camouflage is interpreted as RLM 65 over RLM 70/71 with RLM 22 sides/undersides. |
| Profile Publications, *The Heinkel He 111H*, Aircraft No. 15 (colour profiles) | unit/colour cross-check (KG 26, KG 4, KG 53, KG 51, KG 100) | copyrighted; reference only | no | not committed and not traced; the period photographs and the public-domain card are the shipped sources. |
| Flugzeug-Handbuch / Kurzbetriebsanleitung He 111 H (period manual, facts cited only), via the IL-2 forum transcription | stall 135 km/h clean, 115 km/h with gear/flaps; handling limits | facts not copyrightable; the German manual itself is not a mask source | no | the manual is not assumed public domain; only the numeric facts (stall speeds, limits) are cited in `validation.md`. |
| Secondary published summaries (Wikipedia, airpages.ru, flugzeuginfo.net, luftarchiv.de, IL-2 museum) | dimensions 22.60 × 16.40 × 4.00 m, 87.6 m², empty 8,680 kg, max 14,000 kg, 1,340 PS Jumo 211F-2, 435 km/h at 6,000 m, 4.6 m/s climb, ceiling ~6,500 m | facts, no asset copied | no | used for the validation table; the primary geometry remains the committed card. |

Measured model: span 22.60 m, length 16.3825 m (glazed nose to rudder trailing edge), fuselage 2.20 m wide, exposed plan wing area 87.2 m² (published 87.6 m² gross), root chord 5.0 m, tailplane 8.1 m, fin 0.16 m thick. Origin at 30 % of the drawn 4.15 m MAC (LE s 3.56 → s_CoG 4.80). The paint is data in `art/aircraft/he111-h16/scheme.json`; the shape is `tools/blender/build_he111.py`.


## Junkers Ju 52/3m g4e/g7e

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Office of Naval Intelligence (US Navy), 1943, *Junkers Ju 52/3m three-view recognition drawing* — HathiTrust <http://babel.hathitrust.org/cgi/pt?id=uiug.30112071985060&seq=226>, Commons file page <https://commons.wikimedia.org/wiki/File:Junkers_Ju_52_3-view_line_drawing.png> | front, plan and side masks traced into `profiles.json`; front reported only | **Public domain** (PD-USGov-Military, 17 U.S.C. § 105) | drawing committed in `docs/art/reference/ju52-3m/ju52-oni-1943-3view.png` with sibling `.LICENSE`; model CC BY 4.0 | 1,975 × 2,623 px thin visible-line general arrangement at c. 67 px/m (plan span 1,964 px = 29.25 m; plan length 1,278 px = 19.03 m, 0.7 % long). The plan is nose-up and the side nose-left; the side is drawn in the three-point ground attitude and carries the fixed unspatted main gear and tailwheel. The plan draws both wing nacelles, the centre engine and the fixed wheels. Masks are flood fills of the drawing's own lines after the hinge/tail-cone gaps are inked and the propeller disc and drafting gaps are cleaned; no typed `silhouette_polygon`. |
| Published summaries (flugzeuginfo.net, aviastar, ww2db, Lufthansa Group Hangar fact sheet; see `validation.md`) | dimensions, weights and performance anchors | facts, no asset copied | no | span 29.25 m, length 18.90 m, wing area 110.5 m². Height is inconsistent across sources: 4.50 m (ww2db), 5.55 m (flugzeuginfo/aviastar) and 6.10 m (Lufthansa fact sheet). The ONI drawing's fin-top-to-wheel-bottom extent measures 5.89 m at the plan scale, so the 4.50 m figure is not the overall ground height; the model follows the drawing and records the disagreement. |
| Period photographs and handbooks (e.g. the preserved Ju 52/3m and the Luftwaffe transport literature) | paint, unit codes, corrugation pitch and gun positions | reference only; no asset committed | no | the corrugated skin pitch is modelled at ~40 mm from the Junkers practice; the scheme is a documented 1944 Luftwaffe transport (see `scheme.json` `codes_note`), not a specific airframe claim. |

Variant and shape notes:

- The target **Ju 52/3mg4e/g7e** uses three BMW 132 radials: one on the nose
  and two in wing nacelles. The g7e's BMW 132T is rated at 830 PS (610 kW)
  take-off. The drawing shows the three-engine layout but does not identify the
  sub-variant; there is no external airframe delta, so no blueprint region is
  excluded.
- The **main gear is fixed and unspatted** (the field-standard transport fit;
  the drawing shows the bare wheel, leg and fork, not the optional trouser
  fairing). The tail unit has a fixed tailwheel, not a skid. This is the
  variant choice for column 2 and is stated in `validation.md`.
- The **corrugated duralumin skin** is modelled as a subtle geometric
  corrugation where it reads in silhouette plus a normal-map detail on the
  large panels. The Junkers corrugation pitch is about 40 mm; the drawing does
  not carry it (the side view shows a few longitudinal lines only).
- The **"double wing"** full-span Junkers flaps/ailerons hang below the wing
  trailing edge. They are modelled as separate `FlapL/R` and `AileronL/R`
  surfaces below the trailing edge, as the drawing shows.
- The plan view is a **visible-line** drawing: it draws the wing, both
  nacelles, the tailplane and the fixed wheels, but the engine cowl fronts are
  drawn as circles/nacelle fairings and the propellers are only partly shown.
  The masks include the nacelles and exclude the propeller blades; the
  wing-root fairing is a separate model part and is not inked onto the drawing
  (playbook lesson 19).
- The side view is a **three-point ground attitude**. The fuselage datum is
  de-rotated onto the body axis before lofting; the ground line and the fixed
  wheels then tilt, as expected. The measured rotation is recorded in
  `blueprint.json` and `validation.md`.

Measured model: span 29.25 m, length 18.88 m, height 5.88 m (fin top to main-wheel bottom; the 4.50 m published figure is the low reference, 5.55 m and 6.10 m are the other published heights), fuselage 1.80 m wide x 2.76 m tall, drawn plan area 96.6 m2 against the published 110.5 m2 (recognition-plan stylisation), MAC 3.916 m with the 25 % CoG at s 5.00 m, main contact 2.655 m below the CoG and tail contact 0.125 m below; paint in `art/aircraft/ju52-3m/scheme.json`, shape in `tools/blender/build_ju52.py`.

## Douglas A-20G-20-DO Havoc (2026-12-03)

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| US Army Air Forces, **AN 01-40AL-2**, *Erection and Maintenance Instructions for Army Model A-20G Airplane*, 1943, Section I Part 2, Figures 8 (front), 9 (side) and 10 (plan), pages 4-5 — scan hosted by Paul Budzik Model Design, <https://paulbudzik.com/models/amt-a20-Havoc/a-20-havoc-tech-manual-info/Douglas-a-20-G-Havoc-Erection--Maintenance-manual.pdf> | **dimensions and side/front reference**; prints the 568 in length, 61 ft 4 in span, 49 in fuselage width, 82 in fuselage height, 100.23 in M.A.C., 138.5 in root chord, 43.9 in tip chord, 44 in / 26 in tyres | **Public domain** (US federal work, 17 U.S.C. § 105) | committed in `docs/art/reference/a20g/a20g-AN01-40AL-2-p4.png` and `-p5.png` with sibling `.LICENSE` files; model CC BY 4.0 | 2550 x 3268 1-bit CCITT page scans extracted with `pdfimages`. The sheet is the A-20G-1-DO (four 20 mm + two .50 nose, 47 ft 4 in, 49 in wide, short fin); the target is the A-20G-20-DO (six .50 nose guns, Martin 250CE turret, 6 in wider upper fuselage, 47 ft 11 7/8 in, 17 ft 7 in fin). The general arrangement is a line drawing with internal detail; both masks are traced from it (side p4 Figure 9, plan p5 Figure 10) after the page frame, dimension/extension lines that closed pockets above the wing and rear fuselage, the gear, labels, halftone bands and four real scan breaks were handled. No typed polygon. The A-20G-20 deltas are built from the published arrangement. |
| US War Department **FM 30-30** / Navy BUAER 3, *Aircraft Recognition Pictorial Manual*, 1 April 1943, A-20 "Havoc"/"Boston" card, page 31 of the Internet Archive scan <https://archive.org/download/Fm30-30/Fm30-30.pdf> | **retired mask source** (kept for reference) | **Public domain** (US federal work) | committed as `docs/art/reference/a20g/a20g-FM30-30-1943-A20-side.png` and `-plan.png` (cropped from page 31) with sibling `.LICENSE` files; model CC BY 4.0 | 3008 x 1824 1-bit card. The card is the solid A-20A/Boston III silhouette (glazed nose, no dorsal turret, short fin). Side: 595 x 187 crop, nose-left, vertically compressed; `span_m 4.83` restores the drawn fin-top-to-belly height. Plan: 904 x 709 crop, nose-up, both nacelles drawn; `rotate -90`, `flip_y`. The card is no longer used for either mask: the AN 01-40AL-2 sheet is the right variant and, once sealed, gives 0.934/0.924 against the 0.813/0.837 card masks. The card remains committed as the public-domain variant reference. |
| 416th Bomb Group photograph, A-20G "5H-H" 43-9701 in formation after D-Day — <https://416th.com/668flight.jpg>, reproduced in the American Air Museum record for 43-9701 (Roger Freeman Collection) | **paint and markings reference**: OD 41 over NG 43, white 5H-H, fin serial 39701, star-and-bar, full-wrap invasion stripes, 416th BG white fin stripe | photograph not redistributed; the site/collection terms apply | **not committed** (paint reference only) | The visible port side shows the star-and-bar, the white individual letter aft, the fin serial 39701 and the white tail stripe; the 416th mission lists give 668th BS code 5H and aircraft letter H. The codes are placed 5H ahead of the star and H aft per USAAF practice. |

Shape notes and drawing deltas:

- **Masks.** Flood fills of the AN 01-40AL-2 lines, no typed `silhouette_polygon`. Side p4 Figure 9 at 131 px/m, plan p5 Figure 10 at 100 px/m. `clean.ops` erase the page frame that touches the nose tip, the 112 in / 111.40 / 100.23 dimension and extension lines that sealed pockets above the rear fuselage and wing root, the propeller blade and both wheels, the static labels, and the plan's halftone bands and 183.77/368.96 lines between the fuselage and starboard nacelle; short `line`/`rect` ops re-ink the real scan breaks in the port wing leading edge, the starboard aileron panel line and the port rear-fuselage skin. `close_px` 4 on the plan, 2 on the side. `open_mask_px` 5 and `mask_blob_min_px` 30000 remove the remaining callouts without severing the tailplane (larger openings did, lesson 41).
- **Attitude.** The AN side is drawn level on the fuselage reference line (2 deg 20 min static ground note); no `rotate_deg`. `span_m 4.65` keeps the drawing's uniform scale (fin top to belly 610 px at the 1893 px length). The sheet prints the 82 in fuselage height and the 82 1/2 in reference-line-to-ground but no overall height; the side view's fin-top-to-ground is 5.74 m at its length scale, the front view is ~5.5 m at its span scale, and the standard published 17 ft 7 in is 5.36 m. The variant-matched GA side view is the mask and accepted-silhouette source, so its drawn fin and ground line govern the shape; cutting the fin 0.38 m to reach 5.36 m drops the side IoU to 0.916, and the CoG shift is a pure translation.
- **CoG.** Printed M.A.C. 100.23 in (2.546 m); the AN plan's wing root leading edge is s 4.70 m and 25 % MAC is s = 4.70 + 0.637 = **5.36 m**. Tier B: no cockpit camera. The sim body frame is +X forward / +Z down with the origin at the CoG, so `engines[].positionM.z = -0.835` puts the thrust line 0.835 m above the CoG. The visual prop-hub axis is at +0.6246 m, so the finished mesh shifts +0.2104 m to put the visual origin on the CoG (engine z unchanged); the gear contacts move from z 2.24 to 2.03 accordingly. The main wheels (s 5.70, -0.34 m) are 0.34 m behind and the nose wheel (s 1.74, +3.62 m) ahead, a stable tricycle with ~91 % static load on the mains. The stated 25 % MAC is a design point, not a published limit.
- **Planform.** Span 18.694 m; root chord 3.35 m, tip 0.95 m at 9.0 m rounded to the 9.347 m tip, area ~43.2 m² (published 464.8 ft² = 43.18 m²). The AN plan reads a straight LE at s 4.70 and TE 8.05 at the root to 5.75 at the tip. Nacelle axes ±2.565 m from the printed 202 in front view. Tailplane 6.452 m span, root chord s 12.03-14.03, 10° dihedral; fin 2.60 m tall, LE s 11.00 to 12.18, TE 14.55 to 13.60, 0.08-0.11 m airfoil thickness.
- **Variant.** A-20G-20-DO: six fixed .50 nose guns (350 rpg, pilot-fired), Martin 250CE dorsal turret (two .50, waits for S2), ventral tunnel .50 (waits for S2), 6 in wider upper fuselage for the turret, taller fin and 0.20 m longer six-gun nose. The solid nose, turret and fin changes are built from the published arrangement. The drawing is the G-1 (four cannon nose, no Martin turret, 49 in fuselage); the 0.20 m nose stretch is the only horizontal stretch. The turret is counted in the score (raw and banded to 0.001).
- **Scores.** Side **0.934** (outline mean 7.1 cm, p95 29 cm) and top **0.936** (0.924 raw, mean 24.0 cm, p95 110 cm). Both views pass 0.93. The top uses two `exclude_regions_m` bands over the propeller/spinner discs only (1.0 x 3.65 m at each nacelle, s 3.13-4.13 m), applied to both silhouettes; the nacelle/cowl outline stays. The plan's port tailplane still has a sealed elevator pocket in the mask that the model fills, so the mask understates the score. Model LOD0 17,448 tris, GLB 7.14 MB (LOD1 7,838 / LOD2 2,776 tris), packed textures 6.3 MB, 951 px impostor. Fuselage 1.40 m wide (A-20G-20), 1.99 m deep; fin 0.28 m x 3.55 m x 2.60 m (z 1.11-3.71); nacelles 1.44 m wide, hub at +0.835 m; turret 1.16 m.

## Hawker Tempest V (2026-12-03; 3D-only photoreal exterior 2026-12-09)

> **2026-12-09 3D-model-only photoreal exterior cleanup (`feature/0006-tempest-v-3d-only`):** `tools/blender/build_tempest.py` drops all `Blueprint` / `profiles.json` dependencies and the old FM 30-30 recognition card (`tempest-v-FM30-30-1944-p201.jpg`, deleted along with `blueprint.json`, `profiles.json`, and cartoonish exaggerated-canopy renders). `Canopy`, `CanopyHood`, `CANOPY_TOP_POINTS` (peaking at `+0.967 m`, `~0.47 m` above raw sill), `CANOPY_WIDTH_POINTS` (`0.375 m` half-width), `SILL_Z` (`+0.665 m`), and `FUSELAGE_TOP` are derived directly from `tempest.WRL`'s own `kab_G_G01` and `fuz_L_L02` 3D geometry; `tempest-v_cockpit.glb` (`244,726` tris) is rebuilt via untouched `tools/blender/build_tempest_cockpit.py` for zero interior poke-through, and a seated 1944 RAF pilot is added inside `CanopyFrameLegacy` (`45,804` tris LOD0).

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Sketchfab `534490e7624d41f791cad16fd6a1a7b8` (*"Hawker Tempest V"* by `manilov.ap`, `tempest.WRL` inside `tempest.zip`) — `art/reference-models/tempest-manilov/source/tempest.zip` | **Photoreal exterior base mesh & 3D bubble canopy (2026-12-09):** 3D exterior geometry rebuilt in `tools/blender/build_tempest.py` (converted from 3ds Max VRML97 `-X_v, Z_v, Y_v`, third-party materials/textures stripped, aligned to Iron Skies `12.50 × 10.26 m` datum and `tempest-v_cockpit.glb`, sleek `kab_G_G01` teardrop canopy & `fuz_L_L02` spine derived directly from 3D geometry, cockpit flanks/sill sculpted, split into contract nodes, refined chin radiator/12× Sabre exhausts/4× 20 mm Hispano Mk V muzzles/carved RAF Interior Grey-Green wheel wells/Dowty wide-track gear/clear sliding bubble canopy + seated 1944 RAF pilot) | **CC BY 4.0** (mesh geometry; see `game/assets/aircraft/tempest-v/LICENSE`); textures, skin builder & hero cockpit **Protected** (ADR-0015) | Adapted mesh (`tempest-v_lod{0,1,2}.glb`) ships with attribution & modification notice in `game/assets/aircraft/tempest-v/LICENSE`; original source archive does not ship | Paired with 100% original 4K/2K procedural PBR textures (`tools/blender/build_tempest_skin.py`) in mid-1944 RAF 2nd TAF No. 3 Squadron `JF-E` `JN751` scheme (`Dark Green` / `Ocean Grey` / `Medium Sea Grey`, Sky spinner & tail band, June 1944 under-wing/under-fuselage Normandy stripes). |
| A&AEE Boscombe Down, *Tempest V JN.731 (Sabre IIA) performance and position-error measurements*, 1 May 1944, transcribed at <https://www.wwiiaircraftperformance.com/org/tempest/tempest-V.html> | performance anchors: 378 mph at sea level, 411 mph at 6,600 ft (MS gear), 432 mph at 18,400 ft (FS gear), 3,815 ft/min MS and 2,680 ft/min FS climb, 2.9 / 6.85 / 14.3 min to 10,000 / 20,000 / 30,000 ft, 34,000 ft service ceiling | public data / UK Crown Copyright expired (published 1944; 50-year term ended 1994) | no (numbers cited in `validation.md`) | Sabre IIA at +9 lb boost; the report notes full boost was not obtained and gives the adjusted 378/432 mph figures. JN.798 (Sabre IIB) gave 436 mph at 18,400 ft. |
| Air Ministry, *Pilot's Notes for Tempest V*, A.P. 2458C-P.N., July 1944 ([fig. 1](https://obibooks.com/air/pdfcover/tempest5-5.pdf), [p. 6](https://obibooks.com/air/pdfcover/tempest5-1.pdf)) | weights, engine limits, stall and landing speeds, propeller and equipment fit; instrument panel and fuel group | UK Crown Copyright expired (published July 1944; 50-year term ended 1994) | no (facts cited only) | Fig. 1 places the central flight cluster below the service ledge, with engine and fuel instruments to the pilot's right. Page 6 identifies the main 76 imp gal instrument and the paired inter-spar/nose windows. No photo used as texture input. |
| [IWM ATP 10983F](https://www.iwm.org.uk/collections/item/object/205127141) and [EJ693 restoration, The Hawker Tempest Page](https://hawkertempest.newchurchvillage.org/index.php/indetail/walkarounds/295-walkaround-hawker-tempest-mk-v-ej693.html), photos 3–5 | visual cross-checks for the seat, lowered cockpit equipment and windscreen structure | reference only | no | HM595 is a prototype; its panel is not the production layout authority. EJ693 shows restoration work rather than wartime finish. No source artwork copied. |
| Hawker/Sabre published summaries: Wikipedia "Hawker Tempest", airvectors.net, migflug, airpages.ru, BAE Systems Heritage; Napier Sabre IIA/IIB ratings 2,180–2,260 hp | dimensions 12.50 × 10.26 m, 28.06 m², empty 4,128 kg, loaded 5,171 kg, max 6,190 kg, 4.88 m track, 4.27 m prop, 4 × 20 mm Hispano Mk V with 150–162 rpg | facts, no asset copied | no | Cross-checks only; the `manilov.ap` 3D mesh and published dimensions (`12.50 × 10.26 m`) govern exterior geometry. The spread in secondary sources is recorded in `validation.md`. |

Shape notes:

- **3D-model datum.** Built directly from `tempest.WRL` scaled to `12.50 m` span × `10.26 m` length (`4.88 m` track, `Z_bottom = -2.55 m` main / `-1.52 m` tail). The sleek `kab_G_G01` teardrop canopy (`~0.47 m` above raw sill, peaking at `+0.967 m`) replaces the earlier low-res FM 30-30 card silhouette.
- **Variant.** Series 2 production Tempest V: four flush 20 mm Hispano Mk V muzzles, Sabre IIA chin radiator bath, integral dorsal fin fillet.

## Supermarine Spitfire F Mk XIV (2026-12-03; photoreal exterior rebuild 2026-12-09)

> **2026-12-09 photoreal exterior rebuild (`feature/0006-spitfire-mk14-photoreal`):** the exterior mesh (`tools/blender/build_spitfire_mk14.py`) was rebuilt by adapting the verified **CC0 1.0** `mgg8` Spitfire LF Mk IXc MH434 base mesh (`art/reference-models/spitfire-mk9-mh434-mgg8/source/supermarine-spitfire.glb`) into authentic Griffon 65 Spitfire F Mk XIVe proportions (`11.2296 × 9.969 m`, untouched `spitfire-mk14_cockpit.glb` preserved, 49,254 tris LOD0 / 22,091 LOD1 / 7,843 LOD2) paired with an original 4K/2K procedural PBR skin (`tools/blender/build_spitfire_mk14_skin.py`, Protected ADR-0015) depicting No. 610 (County of Chester) Sqn `DW-D`, serial `RB159` in mid-1944 2nd TAF Day Fighter Scheme with June 1944 under-wing and under-fuselage D-Day stripes; see `game/assets/aircraft/spitfire-mk14/LICENSE`.

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| US War Department FM 30-30 / Navy Department BUAER 3, *Aircraft Recognition Pictorial Manual*, AN-OPNAV-P24-100, **Supplement Two, August 1944, sheet 199**, card "SPITFIRE XIV" (R.A.F., Supermarine, England) — <https://www.maritime.org/doc/id/fm30-30-air/sheet199.htm>, scan <https://www.maritime.org/doc/id/fm30-30-air/img/sheet199.jpg> | front, plan and side masks; printed span 36 ft 10 in (11.23 m) and length 32 ft 8 in (9.96 m) | **Public domain** (US federal work, 17 U.S.C. § 105) | committed as `docs/art/reference/spitfire-mk14/spitfire-mk14-FM30-30-1944-p199.jpg` with a sibling `.LICENSE`; model CC BY 4.0 | The card is the early **F Mk XIV** as known in August 1944: Griffon 65 nose with the cylinder-bank blisters, five-blade Rotol propeller, enlarged broad fin/rudder, two enlarged symmetric radiators, high-back fuselage. The target variant is the **F Mk XIVe** (cut-down rear fuselage, clear-view hood, E wing, full span). The card's own side view draws a low domed hood on a cut-down spine (the photograph on the same card shows the framed high-back hood of the early XIV); the model follows the drawn silhouette, so no `exclude_regions_m` variant band is used — see `validation.md` for the photograph/drawing disagreement. Solid ink silhouettes, flood-filled with per-view `close_px` 10 (side/top), 8 (front), `fill_holes`, one ink polygon for the hood glazing, and one erase rect for the drawn extended main wheel/leg/door (the score renders the model gear-up). No typed `silhouette_polygon`. |
| US War Department FM 30-30 / BUAER 3, Supplement Two (August 1944), sheet 199, printed dimensions "SPAN 36 ft 10 in", "LENGTH 32 ft 8 in" | authoritative span and length | public domain | committed with the card | The published height 12 ft 8 in (3.86 m) is the three-point tail-down height; the drawn side view is a level silhouette whose fin-top-to-belly height is 2.38 m. The card's plan is drawn 7.6 % shorter than its span implies; `views.top.length_m` is the published 9.96 m so the plan is stretched to the published length. |
| Air Ministry, *Pilot's Notes for Spitfire XIV* (A.P. 1565J, Griffon 65), 2nd edition 1944–45; A&AEE Boscombe Down XIV performance measurements transcribed at wwiiaircraftperformance.org | weights, engine ratings, boost/rev limits, stall and climb figures | UK Crown Copyright expired (published 1944–45; 50-year term ended 1994–95) | no (facts cited in `validation.md`) | No committed scan; the figures used are the ones repeated in the published summaries. |
| RAF official photographs, 41 Squadron in Germany May 1945 (cut-down rear fuselage and clear-view hood) and 610 Squadron at Friston, 3 July 1944 (RB159 DW-D); IWM CH 13815 (public domain, via Wikimedia Commons) | variant identification and the 41 Sqn EB / 610 Sqn DW code practice | public domain (Crown, published 1944–45) | no | Markings authority; see `validation.md`. |

Shape notes:

- **Drawing scale.** The card views are ~23.8 px/m. The side mask is 9.96 × 2.38 m,
  the plan 9.96 × 11.23 m and the front 11.23 × 2.44 m after extraction. The plan's
  drawn length (220 px) is 7.6 % shorter than its span implies; it is stretched to
  the published 9.96 m (a card stylisation, not a shape edit).
- **Variant.** The model is the **F Mk XIVe**: cut-down rear fuselage, clear-view
  bubble hood, E wing (2 × 20 mm Hispano in the outer bay, 2 × .50 M2 in the inner
  bay), full span 11.23 m (not clipped). The card's side draws the low hood and
  cut-down spine already, so the silhouette is used without a variant band; the
  razorback photograph on the same card is recorded as a disagreement, not copied.
- **Attitude.** The side silhouette is level on the fuselage datum; no
  `rotate_deg`. The drawing shows the main gear extended; the gear is erased from
  the side mask below the belly and the model is scored gear-up like every other
  type.
- **Fuselage windows.** `FUSELAGE_TOP` is windowed over the hood and fin;
  `FUSELAGE_BOTTOM` over the chin intake and the whole wing/radiator run
  (2.30–6.70 m); `FUSELAGE_HALF_WIDTH` over the wing (2.50–5.40 m) and tailplane
  (8.35–9.80 m). Anchors every 0.3–0.7 m. The first pass followed the raw bottom
  and lofted a belly 0.3 m too deep; the part bounding boxes and the rear
  snapshot caught it before the score did.

## Lavochkin La-7 (fin tip, 2026-12-27)

Outline of fin and rudder compared with photos of "White 27" in Monino, all public domain, from Wikimedia Commons:
[side view](https://commons.wikimedia.org/wiki/File:Lavochkin_LA-7_\(14260360200\).jpg),
[pic1](https://commons.wikimedia.org/wiki/File:Lavochkin_LA-7_pic1.JPG),
[pic2](https://commons.wikimedia.org/wiki/File:Lavochkin_LA-7_pic2.JPG),
[pic3](https://commons.wikimedia.org/wiki/File:Lavochkin_LA-7_pic3.JPG). They show a leading edge that runs straight to the aerial post and
then one arc without a flat, with its top 5 to 8 cm behind the hinge. The
[3-view](https://commons.wikimedia.org/wiki/File:Lavochkin_La-7_3-view.svg) (CC BY-SA 3.0) was only a cross-check: the tip agrees within
2 cm in front of the hinge and 3 cm behind it, where the model is the fuller one. It must not be traced.

## Focke-Wulf Fw 190 D-9 (2026-12-03; Photoreal Rebuild 2026-12-09)

### Photorealistic exterior rebuild (2026-12-09)

Rebuilt from the **CC0 1.0** Fw 190 A-8/R6 base mesh (`art/reference-models/fw190-a8r6-mgg8/focke-wulf_fw_190_a-8r6.glb` by `mgg8` / "airmuseums") via `tools/blender/build_fw190d.py` and newly painted at 4K PBR via `tools/blender/build_fw190d_skin.py` (Protected, ADR-0015). CC BY-SA 4.0 is retired from the exterior (`fw190-d9_lod{0,1,2}.glb`, `imposter.png`, 4K/2K textures) and retained only on the untouched `fw190-d9_cockpit.glb` and `tools/blender/build_fw190d9_cockpit.py`.

- **Audit vs authoritative dimensions (`aircraft.json`):** span **10.500 m** vs 10.50 m (0.00%), length **10.201 m** vs 10.20 m (+0.01%), level height **3.780 m** (`Z` from `-2.170 m` main wheel bottom to `+1.610 m` fin top), tail wheel bottom **`-1.020 m`**, origin at cockpit eye `4.35 m` aft of spinner tip; LOD0 **49,956 tris** (14 MiB GLB), LOD1 **828 KiB**, LOD2 **352 KiB**, 951 px `imposter.png`.
- **D-9 conversions:** elongated Jumo 213A-1 inline nose cowling with circular annular radiator lip, 12 curved hinged cooling gills, recessed radial matrix + 18 cooling vanes, 6+6 side exhaust stubs in recessed manifold troughs, starboard supercharger air scoop, twin MG 131 breech bulges & gun troughs + muzzles; +0.55 m rear fuselage extension plug and enlarged Ta 152-type `Fin` and `Rudder`; long conical `Spinner` and 3.50 m wide-blade VS 111 3-blade `Propeller`; open cockpit bay + tapered `SillSkirt` aligned to `fw190-d9_cockpit.glb` (zero poke-through), blown sliding `Canopy`/`CanopyHood` + `CanopyFrameLegacy`; flush wing-root 20 mm MG 151/20 barrels (outboard A-8 cannon blisters removed); carved RLM 02 circular wheel wells + leg troughs + articulated `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R` & `GearTail`/`GearWheelTail`; ETC 504 centreline rack.
- **Scheme & markings:** JV 44 Platzschutzstaffel ("Papageienstaffel") `"Red 1"` (`W.Nr. 600424`), Ainring / München-Riem, May 1945 — RLM 81 Braunviolett / RLM 82 Hellgrün upper camouflage over RLM 76 Lichtblau sides & fin with sprayed 81/82 mottle, RLM 23 Rot undersides with white "Papagei" identification stripes, red-white-red RV band, RLM 70 spinner with 1/3 white spiral, generic Balkenkreuz, and zero swastikas.

### Legacy loft & cockpit datum record (2026-12-03)

**Recorded licence exception (cockpit datum).** No public-domain or CC0 three-view of the D-9
exists (section 1 of `game/assets/aircraft/fw190-d9/validation.md` lists the four
PD sources checked and why each was rejected). The untouched cockpit canopy datum
(`fw190-d9_cockpit.glb`, `build_fw190d9_cockpit.py`) remains licensed **CC BY-SA 4.0**
from B. Huber's **CC BY-SA 3.0** drawing.

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| Wikimedia Commons, `File:FW190_D9_3Seiten_Wiki.JPG` (B. Huber, own work) — <https://commons.wikimedia.org/wiki/File:FW190_D9_3Seiten_Wiki.JPG> | side elevation traced into `profiles.json` and the side mask | **CC BY-SA 3.0** (recorded exception) | committed as `docs/art/reference/fw190-d9/FW190_D9_3Seiten_Huber.jpg` with a sibling `.LICENSE`; model **CC BY-SA 4.0** | 8041 × 5571 px; the side view is 423 px/m (spinner tip to rudder trailing edge = 4313 px = 10.20 m), verified against the drawn spinner diameter (250 px = 0.59 m) and cowl depth (449 px = 1.06 m). Solid outline with dense panel/rivet detail; blades, extended gear and aerial wire erased, blade-occluded cowl section re-inked, canopy glazing inked. |
| US War Department FM 30-30 / Navy Department BUAER 3, *Recognition Pictorial Manual — Aircraft*, April 1943, page 116 ("Focke-Wulf F.W. 190", labelled F.W.190A-3) — already committed for the A-8 | **plan view only**: the D-9's wing, tailplane and fin planform are unchanged from the A-3/A-8, and this card's plan carries the horizontal tail that the Huber plan omits | **Public domain** (US federal work) | already committed at `docs/art/reference/fw190-a8/FW190_A-3_FM30-30_p116.png` | Two-drawing rule (playbook lesson 20): each view records its own source. The Huber plan is a *visible-line* drawing that does **not draw the horizontal tailplane at all** (verified at native scale over the whole tail section), so it cannot score a top IoU; the card plan is stretched 8.85 → 10.20 m with per-view `stretch` bands that end at the wing root LE and start at the wing TE, so the wing and tail chords are untouched. |
| US War Department FM 30-30 / Navy BUAER 3, AN-OPNAV-P24-100 with Supplements 1–4 (April 1946), sheets 270 and 274 — <https://www.maritime.org/doc/id/fm30-30-air/img/sheet270.jpg> | source search only | public domain | no | Both "F.W. 190" cards are the radial A-series (34 ft 6 in span, 29 ft 1 in length); no D-9 card. |
| U.S. Army–Navy *Journal of Recognition*, January/March/April 1945, p. 143 ("FW-190D9", span 34 ft 6 in, length 33 ft 11 in) — <https://archive.org/details/USANJOR194501> | source search only | public domain | no | Correct variant and printed dimensions, but the three-view is a solid silhouette at only ~39 px/m (the page scan is 1327 px wide) — far too coarse for the 0.93 gate. |

### Shape notes

- **Two drawings, two views.** Side from the Huber D-9; plan from the A-3 card
  (wing/tail unchanged). The A-3 card plan is at 52 px/m; the Huber side at
  423 px/m.
- **D-9-vs-A-8 deltas** (the reason the A-3 side could not be reused): Jumo 213
  annular-radiator nose ~0.65 m longer ahead of the wing, aft fuselage plug
  ~0.55 m, long pointed spinner (0.45 m from tip to the blade plane), enlarged
  Ta 152-type fin/rudder, late blown Erla hood, no BMW 801 fan/gearing, larger
  3.5 m VS 111 propeller.
- **Attitude.** The Huber side elevation is level on the fuselage datum (the
  cowl top and belly lines are horizontal), so no `rotate_deg`.
- **Gear.** The Huber views draw the main gear down and the tail wheel down;
  both are erased from the side mask below the belly and the model is scored
  gear-up like every other type.
- **Windows.** See `game/assets/aircraft/fw190-d9/validation.md` for the
  fuselage `windows`/`anchors` and the printed part bounding boxes.

## Consolidated B-24J Liberator (2026-12-04)

| Source | Used for | Licence | Shipped |
| --- | --- | --- | --- |
| [U.S. military AN 01-5E-3, p. ix](https://commons.wikimedia.org/wiki/File:Consolidated_B-24J_Liberator_3-view_line_drawing.png) | B-24J general arrangement, with nose and ball turrets; side and plan outlines, front sections/engine axes | Public domain, U.S. federal work | No (`reference-photos/aircraft/b24j/blueprints/b24j-AN01-5E-3.png`) |
| [Warbirds Resource Group B-24J specifications](https://www.warbirdsresourcegroup.org/URG/b24liberator_specifications.html) | Nominal span 110 ft (33.53 m), length 67 ft 2 in (20.47 m), height 18 ft (5.49 m); the AN sheet draws 67 ft 7⅝ in and 17 ft 11 in for its illustrated configuration | Factual reference only | No |
| [IWM American Archive, 44-40250 and NARA photo UPL 57465](https://americanarchive.iwm.org.uk/archive/aircraft/44-40250), [B-24J production notes](https://www.historyofwar.org/articles/weapons_B-24J.html) | Natural-metal B-24J-155-CO RN-O (703rd BS, 445th BG, Tibenham, December 1944); A-6 nose turret, Circle-F upper starboard wing, black outer fins with white band and `O`, USAAF serial `440250` on the inner fins | Factual/visual reference only | No |

The plan is nose-down and the side is nose-right. The AN sheet prints 7 ft 5 in
(2.26 m) across the fuselage in front elevation and 26 ft (7.92 m) across the
twin-fin tail. The tracing uses the nominal length rather than taking the small
length difference as a variant to exclude from scoring.

## Messerschmitt Bf 110 G-4 (2026-12-04)

| Source | Use | Licence | Shipped | Notes |
| --- | --- | --- | --- | --- |
| U.S. Navy, *Naval Aviation News*, 15 June 1943, "Messerschmitt Me 110C drawings" — <https://commons.wikimedia.org/wiki/File:Messerschmitt_Me_110C_drawings_1943.PNG> | **side, plan and front mask source** | **Public domain** (US federal work, 17 U.S.C. § 105) | committed at `docs/art/reference/bf110-g4/bf110c-1943.png` with a sibling `.LICENSE`; model CC BY 4.0 | 528 × 687 px 8-bit greyscale recognition plate, solid ink silhouettes (front, plan nose-up, side nose-left). Three views, no halftone. The drawing is the C-1; the G-4 airframe planform is the same, the deltas are the DB 605 nacelles, three-crew canopy, exhausts, enlarged tail and the radar/armament fit. |
| Royal Air Force Museum, *Individual History: Messerschmitt Bf110G-4/R6 W/Nr.730301* — <https://www.rafmuseum.org.uk/documents/collections/78-AF-954-Bf-110G.pdf> | **variant, fit and markings authority**: G-4/R6, FuG 220b SN-2, code D5+RL, 1./NJG 3, Grove (Karup), May 1945 | public museum document, reference only | no | Confirms the R6 fit, the SN-2 radar, the absence of Schräge Musik on this airframe and the original D5+RL codes. The museum repaint is recorded as "blue/grey" with light-blue undersurfaces; the scheme is built as RLM 76 over RLM 76 with a 74/75 mottle. |
| Bundesarchiv / period photographs of Bf 110 G-4 night fighters (NJG 1, NJG 3, NJG 4), 1944 — cross-check only | canopy framing, exhaust flame dampers, SN-2 array mounting, mottle density | varies (Bundesarchiv CC BY-SA 3.0 on Commons; reference only) | no | Used to check the model's G-4 details, never as a tracing source. |

### Shape notes

- **Single fin, not twin.** The Bf 110 has one vertical fin and one rudder;
  the 1943 plate's plan and side both draw it that way. The brief's "twin fins"
  is a type error and is not followed.
- **Variant delta.** Side and plan airframe from the C-1 plate at 12.07 m; the
  G-4's FuG 220 SN-2 array extends the overall length to 13.05 m. The array is
  modelled as a separate `Radar` object and is hidden from the silhouette score
  (declared, see `blueprint.json`), because the drawing predates it; the raw
  score with the array is reported in `validation.md`.
- **Canopy.** The plate already draws the long multi-frame greenhouse; the
  model follows it and adds the G-4 rear gunner's station and the upper
  armour/hatch.
- **Attitude.** The plate is drawn in flight with the fixed tail wheel visible
  but no main gear hanging, so the side elevation is level (no `rotate_deg`).
- **Gear.** The main wheels retract into the nacelles; the fixed tail wheel is
  erased from the side mask below the belly (a `clean` rect) and modelled on the
  sim's tail contact.

## Handley Page Halifax B.III (2026-12-04)

| Source | Use | Licence | Shipped |
| --- | --- | --- | --- |
| [Air Ministry AP 1480A, Section D, A.L. 111](https://reddoorposters.com/product/aircraft-recognition-halifax-ii-small/), Issue 2 (March 1944) | Side, underside plan and front outlines of the four-Hercules B.III with rounded tips and D-type fins | Public domain; as a published 1944 Crown work, copyright expired 31 December 1994 | No (`reference-photos/aircraft/halifax-b3/blueprints/halifax-b3-ap1480a.png`) |
| [Halifax III Aircraft Data Sheet, card 6, 15 January 1945](https://www.wwiiaircraftperformance.org/Halifax/Halifax_III_ADS.jpg) and [Aviation Gazetteer, Halifax B.III](https://airmuseums.co.uk/hangar/handley-page-halifax) | Dimensions, gross wing area, weights and performance | Factual reference only | No |

The recognition sheet labels the drawn rounded-tip configuration **104 ft 0 in**
(31.70 m), and notes square-cut tips at **98 ft 8 in** (30.07 m). The roster uses
the published rounded-tip dimensions **31.75 m span, 21.82 m length, 6.32 m
height** (ground to tail in the three-point stance), rather than the early
approximately 30.12 m span. The sheet prints **71 ft 7 in** (21.82 m) length;
the later data card lists 70.1 ft without specifying its measurement endpoints.

**Paint.** [IWM CH 14589](https://www.iwm.org.uk/collections/item/object/205210655)
identifies Halifax III LV907, **NP-F**, No. 158 Squadron at Lissett; the
[RAF Museum](https://collections.rafmuseum.org.uk/collection/object/object-57184/)
holds the original nose art and records 1944 service. The scheme represents
the squadron markings, not the later nose art or sortie tally. Upper Dark Earth
and Dark Green over Night follow the [Air Ministry markings orders transcribed
by Air of Authority](https://www.rafweb.org/Squadrons/Sqn%20Markings/Sqn_codes1.htm);
the high, gently wavy shoulder line is representative of the Halifax night
scheme. Upper wings carry Type B; both sides carry Type C1 and Dull Red codes
and rear-fuselage serial. The Elvington composite has a different identity on
the starboard side and its radome is not evidence that LV907 carried one in
1944. IWM [CH 12532](https://www.iwm.org.uk/collections/item/object/205126992)
does establish the fit on a different B.III, but LV907's fit is unconfirmed;
the model leaves the aft belly clean.

## Arado Ar 234 B-2 (2026-12-04)

| Source | Use | Licence | Shipped |
| --- | --- | --- | --- |
| [Joy Cohn, *Arado Ar 234 B 3-view*](https://commons.wikimedia.org/wiki/File:Arado_Ar_234_B_3-view.svg) (Wikimedia Commons, 6 April 2008, SVG 1000 × 800) | Side, plan and front silhouettes: shoulder straight-tapered wing, two under-wing Jumo 004B nacelles with intake bullet and exhaust cone, tall narrow fin, tricycle gear, glazed stepped-less nose with the dorsal periscope | **CC BY-SA 4.0** (dual GFDL 1.2+); recorded licence exception (see `game/assets/aircraft/ar234-b2/LICENSE`) | No |
| [USAAF FE-1010 / NASM Ar 234 B-2 140312](https://www.indianamilitary.org/FreemanAAF/Aircraft%20-%20German/FE%201010-Ar234B2/1010.htm), Freeman/Wright Field 1945–47; [NASM object A19600312000](https://airandspace.si.edu/collection-objects/arado-ar-234-b-2-blitz-lightning/nasm_A19600312000) | Published dimensions (span 14.44 m, length 12.64 m, height 4.29 m, empty 5,200 kg), B-2 fit and KG 76 history | Public domain (US federal work) / factual | No |

**Drawing licence.** No public-domain or CC0 dimensioned Ar 234 B three-view
could be found. The US War Department FM 30-30 / Navy BUAER 3 *Aircraft
Recognition Pictorial Manual* and its four supplements (April 1946) contain no
Ar 234, Me 262, Do 335 or He 162 sheet — the German section ends at the Ju 290 —
and the Wikimedia Commons "Arado Ar 234 drawings" category otherwise holds
only CC BY-SA files and four Greg Goebel public-domain silhouettes at
412–429 px (~30 px/m) of the A/C/V prototypes. The owner's brief for this type
therefore permits this one record as a CC BY-SA exception (the Bf 109 K-4 and
Fw 190 D-9 precedent, ADR-0010); the model bundle ships as **CC BY-SA 4.0**
with the attribution above.

**Dimensions used for scale.** Published span 14.41 m (47 ft 3 in; the NASM
object record prints 14.44 m / 46 ft 3½ in), length 12.64 m (41 ft 6 in),
height 4.29 m (14 ft 1½ in) to the fin top on the tricycle gear, wing area
26.4 m², empty 5,200 kg, maximum take-off 9,800 kg with RATO. The sheet's side
and plan are both scaled to the published length/span, so the drawn
span/length ratio (plan 1.115 vs published 1.140) is not carried into the
model.

**Signature features drawn and modelled.** Fully glazed stepped-less nose with
the single-seat pilot in it (the nose glazing is the canopy); the dorsal
periscope above the cockpit (the B-2 used the RF 2C and the later PV 1B
periscopic sight — the model draws the fairing only); shoulder-mounted
straight tapered wing; two Jumo 004B nacelles slung under the wing with the
intake bullet (Riedel starter cone) and the exhaust cone; tricycle gear with
the nose wheel retracting aft and the narrow main gear retracting into the
fuselage (B-series — no A-series take-off trolley or skids); tall narrow fin;
bombs under the nacelles and fuselage per the chosen load.

**Paint.** RLM 81/82 over RLM 76, 8./KG 76, late 1944 (the Ardennes/Remagen
period); the unit and representative airframe are recorded in the scheme file's
`codes_note`, not claimed as a specific surviving airframe. Generic
Balkenkreuz only; no tail swastika (repo rule). The FM 30-30 supplements do not
carry the type, so there is no period recognition card for a colour cross-check;
the RLM 81/82/76 scheme is the documented late-war bomber scheme and the codes
follow 8./KG 76 practice.

## Messerschmitt Me 262 A-1a (2026-12-08 photoreal exterior; 2026-12-04 data)

### Exterior

| Source | Use | Licence | Shipped |
| --- | --- | --- | --- |
| `art/reference-models/me262-a2a-mgg8/messerschmitt_me_262_a-2a.glb` (`mgg8` "airmuseums", Me 262 A-2a) | Photorealistic exterior mesh source rebuilt into the Me 262 A-1a fighter by `tools/blender/build_me262.py` | **CC0 1.0** | No (source GLB stays in `art/reference-models/`) |
| [Wikimedia Commons, "Messerschmitt Me 262 Schwalbe 3D drawing"](https://commons.wikimedia.org/wiki/File:Messerschmitt_Me_262_Schwalbe_3d_drawing.svg) (Voytek S, 2006) | Legacy profile reference (`profiles.json`) and shared canopy framing datum for `me262-a1a_cockpit.glb`; **retired as exterior shape source** on 2026-12-08 | **CC BY-SA 3.0 recorded exception**; committed with sibling `.LICENSE` | Yes, `docs/art/reference/me262-a1a/` (for cockpit/reference, not shipped in builds) |
| [Deutsches Museum, Me 262 A-1a W.Nr. 500071](https://digital.deutsches-museum.de/de/digital-catalogue/collection-object/73736) | Chosen airframe: "White 3", 9./JG 7, blue/red 9. Staffel fuselage band, RLM 81/82 over 76, four MK 108 and 24 R4M "Orkan" rockets; dimensions (12.56 m span, 10.60 m length, 3.60 m height, 6,100 kg take-off) | Factual/reference; museum record | No |
| [Arma Hobby, W.Nr. 500071 history, camouflage and final flight](https://armahobbynews.pl/en/blog/2026/03/18/70083-messerschmitt-me-262-a-1a-wnr-500071-history-camouflage-and-final-flight) | The Regensburg/Obertraubling painting stages: RLM 81/82 upper pattern, wavy RLM 76 side demarcation, late-war puttied wing seams, bare Alclad lower fuselage/nacelle panels, white Balkenkreuz, simplified lower cross; the airframe's R4M fit and 9./JG 7 band | Reference text; not shipped | No |
| [W. Radinger & W. Schick, *Me 262* (1996)](https://en.wikipedia.org/wiki/Messerschmitt_Me_262) | The 18.5° outer-panel sweep, the V6-onward swept inner leading edge and the production leading-edge extension; the AVA Göttingen data behind it | Factual/reference | No |
| Kookaburra Technical Publications, *Messerschmitt Me 262 Described, Part 1* (1972), dimensions table | Published dimensions used for scale: root chord 8 ft 4 in (2.54 m), tip chord 2 ft 9¾ in (0.855 m), tailplane span 12 ft 3¾ in (3.75 m), fuselage maximum width 5 ft 6 in (1.68 m), dihedral 6°, main wheel track 7 ft 9 in (2.36 m) | Factual/reference | No |

**Exterior provenance & licence (ADR-0015).** On 2026-12-08 the exterior model
(`me262-a1a_lod0.glb`, `lod1`, `lod2`) and 4K PBR textures were rebuilt from the
CC0 1.0 `mgg8` Me 262 A-2a base mesh (`art/reference-models/me262-a2a-mgg8/`)
and original procedural artwork (`tools/blender/build_me262.py`,
`tools/blender/build_me262_skin.py`), placing the exterior bundle under
**Protected (ADR-0015)** (`game/assets/aircraft/me262-a1a/LICENSE`). The hero
cockpit (`me262-a1a_cockpit.glb`, built by `tools/blender/build_me262_cockpit.py`)
keeps its recorded **CC BY-SA 4.0** exception because its canopy bow datum is
shared with the Voytek S drawing.

**Photoreal conversion notes (A-2a → Me 262 A-1a):**

- Aligned to the Iron Skies Me 262 frame (`NOSE_Y = 3.95`, `Z_SHIFT = -1.860`),
  retractable gear extended (`MAIN_GEAR_STATIC_EXTEND_M = 0.065`,
  `NOSE_GEAR_STATIC_EXTEND_M = 0.065`) so tricycle wheels sit cleanly on the
  runway/apron, all 3D decals/swastikas stripped, and split into seamless
  `FuselageFront/Center/Rear`, hinged `FlapL/R`, `AileronL/R`, `ElevatorL/R`,
  `Rudder`, `GearMainL/R`, `GearOleoL/R`, `GearWheelL/R`, `GearTail`, and
  `GearWheelTail`.
- Converted to A-1a fighter nose armament: 4 × 30 mm MK 108 cannon ports/muzzles
  and ventral shell-ejection chutes.
- Jumo 004B nacelles rebuilt with 32-blade rotating `CompressorL/R` behind
  `PropellerL/R`, Riedel starter intake cones, intake throat liners, and rear
  `Zwiebel` variable-nozzle exhaust cones; carved recessed RLM 02 main and nose
  wheel wells with ribs, retract jacks, hydraulic lines, and open bay doors.
- Clear blown canopy split into fixed `Canopy` (windscreen + rear glazing, aligned
  to `me262-a1a_cockpit.glb`) and hinged opening `CanopyHood` + `CanopyHoodFrame`,
  plus PeilG 6 DF loop antenna and Morane mast.
- Camouflage: 100% original procedural 4K PBR RLM 81/82 over RLM 76 + late-war
  bare Alclad ventral belly/nacelle panels, subtle puttied wing seams, 9./JG 7
  blue/red tail band, tactical "White 3", W.Nr. `500071` on both fin sides,
  Balkenkreuze (zero swastikas), `Nicht betreten` walkways, J2/B4/Achtung Strahl
  stencils, Jumo 004 heat tint/soot, and MK 108 cordite streaks.

Measured with `tools/blender/validate_aircraft.py`: span **12.6616 m**, length
**10.5976 m**, height **3.6517 m** (`bounds min [-6.3308, -6.6475, -1.9252],
max [6.3308, 3.9501, 1.7264]`), **0 missing contract nodes / 0 warnings / 0
failures**. LOD0 **55,954 tris**; LOD1 (45% decimate); LOD2 (16% decimate).
Procedural 4K PBR textures: `me262_paint_albedo.png`, `me262_camo_normal.png`,
`me262_camo_orm.png`, `me262_camo_ao.png`.

In-engine review (2026-12-08): reimported `docs/media/aircraft/snapshots/me262-a1a/`
(all 9 views) plus `Main.tscn` runway/airborne/cockpit captures confirm clean
tricycle apron stance, unobstructed Revi 16 B cockpit view with clear glazing,
32-blade Jumo 004 compressors, and crisp 9./JG 7 "White 3" / W.Nr. 500071 markings
with zero top-spine wrap and zero swastikas.

## de Havilland Mosquito FB Mk VI (2026-12-04)

**Drawing.** UK Ministry of Aircraft Production, recognition sheet No. 336,
issue 1 (November 1944), explicitly marked *Mosquito VI (2-Merlin), Fighter-Bomber*.
The facsimile (`reference-photos/aircraft/mosquito-fb6/blueprints/mosquito-fb6-map-336.png`) is public domain
(Crown copyright expired in 1994; see sibling licence for the dealer's image URL).
It shows front, underside, and profile, with gear retracted and optional
underwing fuel tanks. The tanks are not part of the clean-wing outline. The
1943 US Navy [ARP-049](https://archive.org/details/ARP-049) shows wash drawings
in perspective, not usable orthographic elevations. The
[FB.6 Pilot's Notes](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/mosqito-fb-6.pdf)
have configuration and handling data but no exterior three-view; the available
Commons Mk IX three-view is a bomber variant, not the FB VI.

**Pre-loft measurements.** At native resolution the plan span is 1,608 px
at the wing tips (x = 656–2264), giving 97.4 px/m at 54 ft 2 in. Measure the
body skin, not the gun projections. On the raw facsimile the plan and side
lengths differ by 12 px; measure feature ratios along the same axis before
converting to metres. The plate labels the length 40 ft 6 in (12.34 m);
the roster uses 12.47 m for the full FB VI. The difference is 1.0%.

| Feature | Measured on 336 | Published comparison | Difference |
|---|---:|---|---:|
| Plan span | 16.51 m (scale datum) | 16.51 m, MAP 336 and RAAF Pub. 390 | — |
| Profile length, uniform span scale | 12.16 m (1,184 px) | 12.47 m, [FB VI dimensions](https://www.flugzeuginfo.net/acdata_php/acdata_dh98_en.php) | −2.51% |
| Plan length, uniform span scale | 12.28 m (1,196 px) | 12.47 m, same | −1.53% |
| Nacelle axis spacing | 5.02 m (489 px) | 4.96 m, 233 px of 776 px span in [Rickard's FB VI plan](https://www.historyofwar.org/Pictures/pictures_mosquito_FBVI_top.html); 4.98 m Mk 40 main track is a cross-check, not an engine station | +1.28% vs plan |
| Wing taper, at published stations | 0.287 (mean chords 112.5 / 392 px) | 0.284 (46/162 in), RAAF Pub. 390, p. 1, ±25 ft and ±25 in | +1.07% |
| Tailplane span | 6.26 m (610 px) | 6.32 m (20 ft 9 in), RAAF Pub. 390, p. 1 | −0.97% |
| Nacelle length, spinner tip to aft point, relative to nose–tail skin length | 0.4574 (547/1196 px; 5.70 m at 12.47 m) | 0.4683 (273.5/584 px; 5.84 m) in Rickard's plan; 0.4591 (230/501 px; 5.72 m) in the [underside photo](https://www.historyofwar.org/Pictures/pictures_mosquito_below.html) | −2.34% vs plan; −0.38% vs photo |

[RAAF Publication 390](https://www.enginehistory.org/members/articles/Manuals/PackardMerlin31MosquitoMk40.pdf),
*Leading Particulars*, pp. 1–2, describes the Australian Mk 40 derivative,
not the Merlin 25 installation. No factory nacelle-length dimension was located.
The longitudinal ratio uses two distances parallel to each other on each
reproduction, not an across-axis pixel scale. For completeness, applying the
wing-span scale to those raw nacelle lengths yields 5.62 m vs 5.82 m (−3.48%);
this does not isolate reproduction aspect from longitudinal geometry. The modern
plan and published photograph are proportional cross-checks, not tracing sources.

**Paint reference.** No. 487 Squadron RNZAF, **MM417 “EG-T”**, photographed
on 28 February 1944 from starboard by RAF photographer S. A. Devon,
[IWM 205126988](https://www.iwm.org.uk/collections/item/object/205126988).
The date precedes the invasion stripes. Use RAF Dark Green/Ocean Grey over
Medium Sea Grey; the historical photograph is a reference, not a texture.

**Photoreal exterior mesh adaptation (2026-12-08).** Evaluated both verified
open-licence reference meshes in `art/reference-models/`: `mosquito-panko10.blend`
(CC BY 4.0 by `panko10`, Blend Swap 27207, ~58k tris) exhibited spiked flap
geometry, shorter nacelles, overhanging box intakes, and a 0.812 m canopy narrower
than `mosquito-fb6_cockpit.glb`, whereas `mosquito-jpo1703/source/mos.zip`
(`mos.dae`, CC BY 4.0 by `jpo1703`, Sketchfab `05e8d41fbeda48159a78d19ac13ccf52`)
matched the FB Mk VI 16.51 m span, 12.34 m length, ±2.49 m nacelle axes, swept
wing-root radiator intakes with splitter vanes, solid nose + belly guns, and
~1.09 m canopy width cleanly. Adapted `mos.dae` into `mosquito-fb6_lod0/1/2.glb`
(54,403 tris LOD0) via `tools/blender/build_mosquito_fb6.py` (preserving `COG_S`/`y(s)`
compatibility for untouched `mosquito-fb6_cockpit.glb`) and synthesized an original
4K/2K procedural PBR skin via `tools/blender/build_mosquito_fb6_skin.py` depicting
mid-1944 No. 487 (RNZAF) Sqn `EG-F`, serial `HX922` (Dark Green / Ocean Grey over
Medium Sea Grey, 18 in Sky tail band, Sky spinners w/ Dull Red tips, Dull Red nose
band, Type B upperwing & Type C1 fuselage roundels, Type C fin flash, `NO STEP`
stencils, moulded-plywood scarf seams, doped-linen weave, cowling Dzus fasteners,
Merlin exhaust soot & gun cordite; zero third-party textures).
## Lockheed P-38J-25-LO Lightning (`p38j`, W2-04)

**Column 1 source and licence.** The side and plan masks are now traced from
the **public-domain AN 01-75FF-2 page 2 P-38L general arrangement**
(`P-38L_AN01-75FF-2_p2.png`, US Army Air Forces, 1945, 1929 × 2362 scan),
committed with a sibling `.LICENSE`. The P-38J-25 is externally the L airframe:
the L added aileron boost and a landing light; the J-25 introduced the
dive-recovery flaps (separate surfaces), the deep chin
intercooler/radiator intakes and the larger boom radiator scoops. The earlier
**MLWatts P-38F three-view** (Wikimedia Commons, 2012, **CC0 1.0**) remains
committed as the variant cross-check but is **no longer traced**: its fin was
0.38 m short and its tailplane/boom plan was stylised. No CC BY-SA drawing is
traced.

**Measured on the drawing before lofting.** Span 15.85 m, length 11.53 m,
root chord 3.07 m (LE s 2.95, TE s 6.02) against the AN plan's 117 in 2.97 m,
a 0.20 m closing cap at the blunt rounded tip (1.16 m chord at 7.0 m),
chord-integrated planform 32.5 m² against the published 30.43 m² (+6.8 %, the
L GA's rounder tip), boom centres ±2.46 m at the front (4.92 m track) drifting
to 2.29 m at the tail, boom length 10.2 m, tailplane span 6.70 m, fins ±2.43 m
with a 1.48 m base chord and top at z 1.80, dihedral 5°40′ (AN note). The FDM
keeps the published 30.43 m². The L GA is the shape authority for both views;
its plan is asymmetric by ~0.21 m longitudinally between halves, and
`Blueprint.planform` averages both halves.

**Gates.** Side **0.9721 raw** (outline mean 1.5 cm, p95 8.0 cm) and top
**0.9346 raw** (14.1 cm, p95 47.0 cm); both pass 0.93 with no variant band and
no `score_hide`. The plan's open bay behind the wing is erased by one
documented `views.top.mask_erase_m` box `[1.30, 6.02, 5.50, 9.83]`; the
remaining top error is the drawing's own asymmetry (~0.1 m inherent), reported
rather than hidden. Proof:
`build/blueprint/p38j/p38j-mask-on-source-{side,top}.png`.

**Signature features drawn and modelled.** Twin booms carrying the Allison
V-1710-89/91s with the turbo-supercharger fairing on top of each boom behind
the wing; the J's deep chin intercooler/radiator intakes under the central
nacelle nose; the boom-side radiator/oil-cooler scoops; the central nacelle with
the pilot and the nose battery (4 × .50 M2, 500 rpg + 1 × 20 mm Hispano M2,
150 rpg); twin fins and rudders joined by the single tailplane; counter-rotating
3-blade propellers (port ccw, starboard cw seen from behind, outward at the
top); tricycle gear (nose wheel aft into the nacelle, mains into the booms); the
framed canopy with side glazing; the tapered wing and the J-25 dive-recovery
flaps.

**Paint.** P-38J-15-LO **42-68131 KI-V "Murph III"**, 55th Fighter Squadron,
20th Fighter Group, 8th Air Force, RAF Kings Cliffe, June 1944 (IWM FRE 2392):
natural metal, olive-drab anti-glare panel, full June 1944 invasion stripes on
the booms and wings, black KI ahead of the star-and-bar and V aft, serial
42-68131 on a masked natural-metal panel on the rear boom. The star-and-bar
proportions are the project's accepted P-47D-25 geometry; the nose art is not
reproduced.

## Fokker Dr.I Dreidecker (`fokker-dr1`, WW1 Wave 1 — Spec 0176)

- **Base mesh:** Adapted from CC0 1.0 *"Fokker Dr.I — Red Baron 425/17"* (`mgg8` / `airmuseums.co.uk`, Sketchfab `cff6dcbb130d48149f658751637bf83d`, SHA-256 `9c9578e93c740447`; replaces excluded SketchUp 3D Warehouse re-upload `mudroljub`). All bundled materials, textures, UVs, and 42 floating 3D decal islands stripped in `tools/blender/build_fokker_dr1.py`, levelled `-18.00°` to `7.190 × 5.770 m` (`57,696` tris LOD0), horseshoe cowling solidified watertight (`0` inside-out patches), full 9-cylinder Oberursel Ur.II rotary crankcase + cylinders parented to `Propeller` so the entire rotary block spins with the 2-blade Axial prop.
- **Primary references (measure/research only, never committed):** Idflieg *Baubeschreibung Fok. Dr.I* (1917); *Flight* Magazine technical cutaway & cockpit survey of captured Dr.I `144/17` (1918, Public Domain); NASM / RAF Museum Fokker Dr.I archival dimensions & flight test reports (`docs/research/ww1-aircraft-and-rotary-physics.md`).
- **Original 4K PBR skin & hero cockpit (Protected ADR-0015):** `tools/blender/build_fokker_dr1_skin.py` depicts Jagdstaffel 11 (April 1918): hand-brushed crimson vermilion over doped linen, white comma rudder, April 1918 straight-armed *Balkenkreuz*, pronounced triplane wing rib scalloping, Oberursel castor-oil belly spray, and chipped aluminum cowling. `tools/blender/build_fokker_dr1_cockpit.py` (`15,308` tris, `0` defects) provides an open birch-plywood/spruce cockpit with twin `lMG 08/15` breeches, iron ring-and-bead sight, twin-handle Fokker stick with brass blip-switch button, wooden rudder bar, port gas/air quadrant, starboard castor-oil pulsometer & hand fuel pump, and metric Bosch/Morell dials (`Fit.Ww1Scout`).

## Albatros D.Va (`albatros-dva`, WW1 Wave 1 — Spec 0176)

- **Base mesh:** Adapted from CC0 1.0 *"Albatros D.Va"* (`mgg8` / `airmuseums.co.uk`, Sketchfab `c95f7c7f571345248ee3b2b2ef3917aa`, SHA-256 `b6dcdf6e224193e0`; replaces excluded SketchUp 3D Warehouse re-upload `42manako`). All bundled materials, textures, UVs, and 97 floating 3D decal islands stripped in `tools/blender/build_albatros_dva.py`, levelled `-13.00°` to `9.049 × 7.330 m` (`56,313` tris LOD0), semi-monocoque fuselage shells welded watertight, exposed 6-cylinder inline Mercedes D.IIIaü + starboard collector exhaust + Teeves & Braun upper-wing brass radiator preserved, conical spinner + 2-blade prop articulated.
- **Primary references (measure/research only, never committed):** NASM Albatros D.Va *"Stropp"* (`D.7161/17`) restoration measurements, Australian War Memorial `D.5390/17` drawings, and *Flight* Magazine 1918 technical survey of captured Albatros D.V/D.Va (Public Domain; `docs/research/ww1-aircraft-and-rotary-physics.md`).
- **Original 4K PBR skin & hero cockpit (Protected ADR-0015):** `tools/blender/build_albatros_dva_skin.py` depicts Jagdstaffel 5 (Summer 1917): clear-varnished birch-plywood semi-monocoque fuselage with bulkhead panel seams & wood grain, grey-green aluminum nose panels, two-tone mauve/forest-green upper wing camouflage over sky-blue undersides, 1917 *Eisernes Kreuz* markings, and starboard Mercedes exhaust soot. `tools/blender/build_albatros_dva_cockpit.py` (`15,200` tris, `0` defects) provides an open birch-plywood cockpit with twin `lMG 08/15` breeches, iron ring-and-bead sight, twin-handle stick, wooden rudder bar, port throttle/mixture quadrant, starboard brass hand fuel pump, and metric water-cooled Mercedes D.IIIaü dials (`Fit.Ww1Scout`).

## Nieuport 17 C.1 (`nieuport-17`, WW1 Wave 1 — Spec 0177)

- **Base mesh:** Adapted from CC0 1.0 *"Nieuport 17 — N2474"* (`mgg8` / `airmuseums.co.uk`, Sketchfab `e70b60ca158142c18ad16be8059956d4`, SHA-256 `226b5f41d6a5d21a`). All bundled materials, textures, UVs, and 77 floating 3D decal islands stripped in `tools/blender/build_nieuport17.py`, levelled `-15.90°` to `8.153 × 5.843 m` (`38,809` tris LOD0), spinning 9-cylinder Le Rhône 9J rotary parented to `Propeller`, tapered upper ailerons, split elevators, finless balanced rudder, V-struts, and synchronized `7.7 mm` Vickers Mk I.
- **Primary references (measure/research only, never committed):** French *Section Technique de l'Aéronautique* (S.T.Aé.) 1916 trials; RFC Martlesham Heath comparative evaluation; Windsock Datafile #20 (*Nieuport 17*, J. M. Bruce; `docs/research/ww1-aircraft-and-rotary-physics.md`).
- **Original 4K PBR skin & hero cockpit (Protected ADR-0015):** `tools/blender/build_nieuport17_skin.py` depicts French *Aéronautique Militaire* (Spring 1917): aluminum-doped silver linen with rib scalloping, brushed sheet-aluminum cowling, French blue-white-red tricolor wing cocardes and rudder stripes, varnished spruce V-struts, and Le Rhône castor-oil belly spray. `tools/blender/build_nieuport17_cockpit.py` provides an open birch-plywood/spruce cockpit with French metric `Fit.Ww1Scout` dials, blip-switch stick, rudder bar, port throttle/air quadrant, and castor-oil pulsometer.

## Sopwith Triplane (`sopwith-triplane`, WW1 Wave 1 — Spec 0177)

- **Base mesh:** Adapted from CC0 1.0 *"Sopwith Triplane"* (`mgg8` / `airmuseums.co.uk`, Sketchfab `078759005c684d6ab421dce5c723490f`, SHA-256 `f32ab6d0434a620e`). All bundled materials, textures, UVs, and 62 floating 3D decal islands stripped in `tools/blender/build_sopwith_triplane.py`, levelled `-17.00°` to `8.082 × 5.752 m` (`40,459` tris LOD0), spinning 9-cylinder Clerget 9B rotary parented to `Propeller`, all **six** articulated ailerons (`AileronL/R`, `AileronMidL/R`, `AileronLowerL/R`), split elevators, balanced rudder, single broad spruce interplane struts, and synchronized `.303` Vickers Mk I.
- **Primary references (measure/research only, never committed):** RNAS / Martlesham Heath official trials (`N500`/`N5420`); RAF Museum Hendon `N5912` specifications; J. M. Bruce *Sopwith Triplane* (`docs/research/ww1-aircraft-and-rotary-physics.md`).
- **Original 4K PBR skin & hero cockpit (Protected ADR-0015):** `tools/blender/build_sopwith_triplane_skin.py` depicts RNAS Western Front (Spring 1917): PC10 khaki-olive doped linen upper surfaces over clear-doped cream undersides, brushed aluminum cowling, varnished mahogany decking, British Type A roundels and rudder stripes, and Clerget castor-oil weathering. `tools/blender/build_sopwith_triplane_cockpit.py` provides an open mahogany/spruce cockpit with Imperial British `Fit.Ww1Scout` dials, animated variable-incidence tailplane trim wheel (`ElevatorTrimWheel`), blip-switch stick, and castor-oil pulsometer.

## Sopwith F.1 Camel (`sopwith-camel`, WW1 Wave 1 — Spec 0177)

- **Base mesh:** Adapted from CC0 1.0 *"Sopwith Camel F.1"* (`mgg8` / `airmuseums.co.uk`, Sketchfab `03f6c7c691544d55a54968f7e4151842`, SHA-256 `1681d8b55c0afd5e`). All bundled materials, textures, UVs, and 34 floating 3D decal islands stripped in `tools/blender/build_sopwith_camel.py`, levelled `-15.20°` to `8.538 × 5.567 m` (`39,389` tris LOD0), spinning 9-cylinder Clerget 9B rotary parented to `Propeller`, all **four** articulated ailerons (`AileronL/R`, `AileronLowerL/R`), split elevators, balanced rudder, twin `.303` Vickers Mk I + Aldis optical sight under the varnished mahogany hump fairing.
- **Primary references (measure/research only, never committed):** Martlesham Heath trials (`N6330`/`B3782`); British Air Ministry *Rigging Notes & Pilot's Handbook for Sopwith F.1 Camel* (1917); Imperial War Museum / RAF Museum Hendon `F6314` archival notes (`docs/research/ww1-aircraft-and-rotary-physics.md`).
- **Original 4K PBR skin & hero cockpit (Protected ADR-0015):** `tools/blender/build_sopwith_camel_skin.py` depicts RFC/RAF Western Front (Autumn 1917): PC10 olive-drab doped linen over clear-doped cream undersides, varnished mahogany forward cockpit deck, brushed aluminum cowling, British Type A roundels, white rear fuselage squadron band, tricolor rudder stripes, and Clerget castor-oil spray. `tools/blender/build_sopwith_camel_cockpit.py` provides an open mahogany/spruce cockpit with Imperial British `Fit.Ww1Scout` dials, blip-switch stick, rudder bar, port throttle/fine-adjustment quadrant, and castor-oil pulsometer.
