# Junkers Ju 52/3m g4e/g7e — validation

Tier B three-engine transport (spec 0011 W2-12). Geometry and masks come from
the public-domain Office of Naval Intelligence (US Navy) 1943 three-view,
committed at `docs/art/reference/ju52-3m/` (PD-USGov-Military). The masks are
flood fills of the drawing's own lines: side `close_px` 36 seals a drafting
leak that left the fuselage hollow, top `close_px` 12 seals the
aileron/elevator hinge lines, and two small clean ops erase the drawn propeller
disc and ink the spinner-to-cowl bridge and the starboard outer-aileron band
(the visible-line plan draws the double-wing surface detached on that side;
the port half is one solid run). No typed `silhouette_polygon`, no variant
band. The fixed gear is part of the drawn silhouette, so `blueprint.json` sets
`show_gear: true`.

Final honest IoU: **side 0.934, top 0.937** (front 0.580 reported only; the
front elevation is a thin outline with the propeller discs and gear down). The
fast model measures 18.88 × 5.88 m against the drawing's 18.90 × 5.89 m.

## Variant and dimensions

| Item | Value | Source |
| --- | --- | --- |
| Variant | Ju 52/3mg4e/g7e, three BMW 132 radials, six corrugated-skin bays, "double wing" flaps/ailerons, fixed unspatted main gear and tailwheel | ONI 1943 drawing; period photographs |
| Span | 29.25 m (96 ft 0 in) | published summaries (flugzeuginfo, aviastar, ww2db) |
| Length | 18.90 m (62 ft 0 in) | published summaries |
| Height | 4.50 m published in the low summaries; **5.55 m** and **6.10 m** also published; the ONI drawing measures **5.89 m** fin-top to main-wheel bottom (the model 5.88 m) | published; drawing integration |
| Wing area | 110.5 m² gross; the drawn exposed planform integrates to **96.6 m²** | published; drawing integration |
| Wing | root chord 5.78 m drawn, tip chord 1.91 m, MAC 3.916 m at s 4.023 m, +5° dihedral, 1.5° incidence | drawing; published AR 7.74 |
| Fuselage | 1.80 m maximum width × 2.76 m height, 18.86 m long | model (published cabin section 1.70 m wide × 2.80 m high; the plan's drawn skin is 1.86 m wide) |
| Empty weight | 5,800 kg | ju52archiv.de / flugzeuginfo |
| Normal loaded | 9,200–9,500 kg | published summaries |
| Maximum take-off | 10,500 kg | ju52archiv.de |
| Test mass | **8,500 kg** (empty 5,800 + 2,700 fuel/crew/payload) | model; the published speed/climb figures are not tied to a stated weight |
| Engines | 3 × BMW 132 radial, 830 PS (610 kW) take-off in the g7e; the curve lapses to 660 PS at 900 m | ju52archiv.de; period summaries |
| Propellers | 2-blade, 2.90 m, fixed pitch | fliegerweb / ju52archiv (recovered blade stamped 2.9) |
| Armament | g4e fit: 1 × 7.92 mm MG 15 dorsal, 1,125 rounds | g3e/g4e summaries (IL-2 museum, Wikipedia); `gunners.json` |

The **height conflict** is recorded: 4.50 m (ww2db), 5.55 m
(flugzeuginfo/aviastar) and 6.10 m (Lufthansa fact sheet) are different
references/attitudes; the drawing's fin-top-to-wheel-bottom extent is 5.89 m at
the published span/length scale and the model follows the drawing. Do not
compress the model to 4.50 m.

The **drawn planform area** (96.6 m²) is 12.6 % below the published 110.5 m²:
the ONI plan is a recognition stylisation with a stronger inboard taper than
the published root/mean/tip chords (5.40/4.06/1.70 m). The model is built to
the drawing (the mask is the shape authority for the silhouette) and the FDM
uses the published 110.5 m²; the shortfall is reported, not hidden.

## Frame and centre of gravity

Tier B has no cockpit camera, so the sim origin is the real CoG. The drawn
1.70 m root extension and half-wing integration give a 3.916 m MAC with its
leading edge 4.023 m aft of the nose tip; a stated **25 % MAC** puts the CoG at
**s 5.00 m**. The main-wheel axle is at s 4.45 m (0.55 m ahead), the tailwheel
at s 17.70 m; the contact set is:

- Main contact `[+0.55, ±2.00, 2.655]` in the sim body frame (track 4.00 m,
  published main-gear spread), 2.655 m below the CoG.
- Tail contact `[-12.70, 0, 0.125]`; the tailwheel is 0.125 m below the CoG in
  the level frame.
- Static three-point pitch from the contacts: `atan((2.655+0.125)/13.25) =
  11.8°` nose-high. The main legs 260 kN/m and tail 60 kN/m leave
  `GearSupportTests` green (37 tests, including the Ju 52 theory rows).
- `gearTravelSeconds: 999` is the fixed-gear workaround: the shared model has
  no fixed-gear flag, so the gear is effectively locked down (a full-speed
  toggle is 1/999 of the travel per second and the takeoff/flight tests keep
  the gear down).

## Aero table

`tools/gen_ju52_aero.py` writes `aero.csv` (alpha −10…30°, cl, cd, cm).
Inputs: AR = 29.25² / 110.5 = **7.74**, CLα 4.80/rad, CL0 0.20, αstall 15°,
CLmax **1.457**, cd0 **0.0416**, e **0.75**, cm0 0.02, Cmα −0.50/rad. The
coefficients are engineering estimates shaped to the published anchors; the
high cd0 (corrugated skin, fixed gear, large radial cowlings) is what fits the
290 km/h maximum speed with the 830 PS curve. The table overrides the linear
keys in `aircraft.json`; `Ju52DataTests` regression-checks the four anchors.

## Measured vs published

| Quantity | Model | Published | Tolerance | Result |
| --- | --- | --- | --- | --- |
| Level speed at sea level, 8,500 kg | **289.9 km/h** | 290 km/h | ±3 % | pass (−0.03 %) |
| Level speed at 900 m, 8,500 kg | **274.4 km/h** | 276.8 km/h | ±3 % | pass (−0.9 %) |
| Initial climb, sea level, 75 m/s | **3.315 m/s** | 3.30 m/s | ±5 % | pass (+0.5 %) |
| Clean stall, 8,500 kg | **104.7 km/h** | 105–117 km/h clean; ~100 km/h with flaps | ±5 % | pass at the lower clean edge (−0.3 % vs 105) |
| One-engine-out, 20 s, 1,000 m | finite; heading held by the test feedback rudder | single-engine ceiling 3,000 m (published) | bounded | pass (`Ju52DataTests`) |
| Take-off run to 15 m AGL, 8,500 kg, flaps up | **266 m / 10 s / 43.1 m/s** (lift-off 105 m / 31.3 m/s) | 350 m, no weight/flap/surface stated | not matched | reported, not claimed as a ±10 % pass |
| Service ceiling | not measured | 6,300 m (3-engine) / 3,000 m (single-engine) | — | the engine curve reaches 8,000 m at 100 hp; not validated |

The take-off is **24 % shorter** than the loose 350 m figure. The published
run does not state weight, flap setting or surface, and the model's test mass
(8,500 kg) is below the 9,200–9,500 kg normal load, so this is not a
matched-condition comparison. The 2,600 rpm/1.40 ata-style take-off boost data
were not added: the normal BMW 132 curve already starts at the 830 PS take-off
rating, and the sim has no separate climb/combat rating. The column-5
acceptance is therefore the speed/climb/stall set; the take-off figure is
recorded with its condition.

## One-engine-out

The outboard engines are toed out **6°** from the thrust axis, as the period
installation did, so a live engine pulls away from a dead one:
`thrustAxis` is `[0.994522, ∓0.104528, 0]` for the left/right units. The
`Ju52DataTests` test feathers the left engine at 1,000 m, 70 m/s and holds the
heading with a simple feedback rudder; the aircraft stays finite and within the
200 m altitude band. The published single-engine service ceiling is 3,000 m
against 6,300 m on three; the model does not claim a single-engine ceiling.

## Paint

**G6+HU, 10./TG 4, Western Front, June 1944.** The loss list records WNr 5074,
ex-D-APOK, coded G6+HU of 10./TG 4, lost 6 June 1944 near Obora en route to
France (ju52archiv.de Werknummernliste). RLM 70 Schwarzgrün / RLM 71
Dunkelgrün splinter over RLM 65 Hellblau; **no yellow theatre band** (yellow
was the Eastern Front/Balkans recognition band; 10./TG 4 was a Western unit),
no fin swastika per the repository rule (generic Balkenkreuz only). The codes
read left-to-right on both sides: G6 left of the cross, HU right (aft on the
starboard side, forward on the port side, the He 111 A1+AF precedent), at
fuselage centre height above the window row. Werknummer **5074** on the rear
fuselage both sides and repeated on the fin; the serial was enlarged to 0.28 m
after the first 0.17 m pass was lost at the 4K atlas resolution. Scheme data
is `art/aircraft/ju52-3m/scheme.json`; the atlas is 4096², the normal 2048²,
the AO 2048².

The corrugated duralumin skin is carried as `panel_line` detail geometry:
horizontal 40 mm ridges on the fuselage side band and chordwise ridges on the
wing panels, baked into the normal map. The period stock was 30/50/75 mm in
different panels (a restorer's "Welle 30/10") so **40 mm is the mid-range** and
the `~40 mm` figure in the brief is not a single verified number.

## Sources

- Office of Naval Intelligence (US Navy), 1943, Ju 52/3m three-view —
  geometry/masks, public domain, committed at
  `docs/art/reference/ju52-3m/ju52-oni-1943-3view.png` with `.LICENSE`
  (HathiTrust `uiug.30112071985060` seq 226; Commons
  `File:Junkers_Ju_52_3-view_line_drawing.png`).
- ju52archiv.de, `varianten.htm` and the Werknummernliste — dimensions, weights,
  3.30 m/s climb, 6,300 m ceiling, 350 m take-off, 10,500 kg max, 4.00 m track,
  WNr 5074/G6+HU.
- flugzeuginfo.net, aviastar.org, ww2db, Lufthansa Group Hangar fact sheet —
  span/length/wing area and the 5.55/6.10 m height variants.
- fliegerweb.com (Junkers Ju 52 history) and a recovered-blade stamp — 2.90 m
  two-blade propeller; the 6° outboard toe-out.
- IL-2 Sturmovik museum Ju 52/3m g4e and Wikipedia *Junkers Ju 52* — g4e/g7e
  engine and armament fit, 105–117 km/h clean stall band, 92–109 km/h landing
  configuration.
- Playbook lessons 15/19 (line-drawing masks, visible-line plan), 21 (fuselage
  windows), 23 (side attitude; the ONI side is level within 0.9°), 27 (side
  projection bleed), 29/35 (height), 31/36 (multi-engine nodes), 39 (serial
  legibility) and 49 (fixed gear scoring).

## Known gaps

- The **drawn planform area** is 96.6 m² against the published 110.5 m²; the
  model follows the drawing (top IoU 0.937) and the FDM uses the published
  area. The top outline p95 is 102 cm because the tailplane tips and nacelle
  fronts are stylised in the plan.
- The **front IoU is 0.580** (reported only): the ONI front elevation is a thin
  outline with the propeller discs and the gear down; it is not used to bend
  the model.
- The **height** is 5.88 m against the low 4.50 m published figure (the 5.55 and
  6.10 m sources agree with the drawing).
- The **take-off** is 266 m at 8,500 kg against the loose 350 m published figure
  with no matching weight/flap/surface; not a claimed ±10 % pass.
- **Fixed gear** has no shared flag; `gearTravelSeconds` 999 is the lock-down
  workaround. The visual gear nodes are present for the contract.
- The **g7e** dorsal MG 131 and two beam MG 15s are not modelled; the data set
  is the g4e dorsal MG 15 fit. No ventral dustbin gun.
- **Tier B:** no cockpit, no cockpit column, no AI formation/launcher
  integration beyond the gallery/selection entries.
- The one-engine-out test uses a heading feedback rudder (a pilot would); the
  raw fixed-trim drift is larger, as the 6° toe-out intends.
