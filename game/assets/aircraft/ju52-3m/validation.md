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

Final LOD0 IoU after the 3-D rework: **side 0.941, top 0.938** (front 0.610
reported only; the front elevation is a thin outline with the propeller discs and
gear down). The side mask measures 18.89 × 5.89 m against the drawing's
18.90 × 5.89 m. The rework replaced the rounded egg-section fuselage with a
slab-sided box (flat sides/roof/floor, small corner radii), added the stepped
three-pane cockpit greenhouse, moved the centre cowl back to the drawn s 0.90,
made the wing 19 % thick at the root with square-ish tips, and added real
roof and wing corrugation alongside the baked side-skin detail.

## Variant and dimensions

| Item | Value | Source |
| --- | --- | --- |
| Variant | Ju 52/3mg4e/g7e, three BMW 132 radials, six corrugated-skin bays, "double wing" flaps/ailerons, fixed unspatted main gear and tailwheel | ONI 1943 drawing; period photographs |
| Span | 29.25 m (96 ft 0 in) | published summaries (flugzeuginfo, aviastar, ww2db) |
| Length | 18.90 m (62 ft 0 in) | published summaries |
| Height | 4.50 m published in the low summaries; **5.55 m** and **6.10 m** also published; the ONI drawing measures **5.89 m** fin-top to main-wheel bottom (the model 5.88 m) | published; drawing integration |
| Wing area | 110.5 m² gross; the drawn exposed planform integrates to **96.6 m²** | published; drawing integration |
| Wing | model root chord 5.16 m, tip station chord 1.77 m, +5° dihedral, 1.5° incidence; drawing-derived MAC 3.916 m at s 4.023 m | drawing; published AR 7.74 |
| Fuselage | slab-sided box 1.80 m wide × 2.76 m deep, flat sides/roof/floor with 0.22 m top and 0.15 m bottom corner radii; reference cabin 1.65 m wide × 1.90 m high inside; 18.86 m long | [Ju52archiv construction description](https://www.ju52archiv.de/varianten.htm) and [Taschner, HAW Hamburg, 2003](https://www.fzt.haw-hamburg.de/pers/Scholz/arbeiten/TextTaschner.pdf) |
| Empty weight | 5,800 kg | ju52archiv.de / flugzeuginfo |
| Normal loaded | 9,200–9,500 kg | published summaries |
| Maximum take-off | 10,500 kg | ju52archiv.de |
| Test mass | **8,500 kg** (empty 5,800 + 2,700 fuel/crew/payload) | model; the published speed/climb figures are not tied to a stated weight |
| Engines | 3 × BMW 132 radial, 830 PS (610 kW) take-off in the g7e; NACA cowlings on all three | ju52archiv.de; period summaries; photographs |
| Propellers | 2-blade, 2.90 m working diameter; one fixed effective blade setting in the sim | [Fliegerweb](https://fliegerweb.com/de/lexicon/Geschichte/Junkers+Ju+52-754) for installation history; [reported salvage markings](https://ww2aircraft.net/forum/threads/need-help-with-ju52.52244/) `JU M (2,9)` for the diameter estimate, not a factory drawing |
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

## Fuselage section

The reworked fuselage is a nearly rectangular box, not an airliner egg section:
flat sides, a flat roof and floor, and small rounded corners. The published
cabin is 1.65 m wide × 1.90 m high inside; the external skin is 1.80 m wide.
The builder prints the base skin dimensions (before flute relief) at five
stations (`JU52_BOUNDS=1`):

| Station s (m) | Width (m) | Height (m) | Top z (m) | Bottom z (m) | r top (m) | r bottom (m) |
| --- | --- | --- | --- | --- | --- | --- |
| 2.0 (cockpit shoulder) | 1.640 | 1.585 | 0.955 | −0.630 | 0.220 | 0.150 |
| 4.0 (cabin front) | 1.800 | 2.715 | 1.735 | −0.980 | 0.220 | 0.150 |
| 6.0 (cabin mid) | 1.800 | 2.730 | 1.705 | −1.025 | 0.220 | 0.150 |
| 10.0 (cabin rear) | 1.700 | 2.250 | 1.525 | −0.725 | 0.220 | 0.150 |
| 14.0 (aft) | 1.300 | 1.560 | 1.345 | −0.215 | 0.220 | 0.150 |

Wing: model root chord 5.16 m, **root t/c 19.0 %** (0.980 m thick), tip chord
1.77 m, **tip t/c 12.0 %** (0.212 m thick), square-ish tips with a 0.2 m rounded
corner. The first pass was 16 %/11 % and read as a thin airliner wing; the
drawing's thick root and the 110.5 m² published area support the thicker
section. The Junkers double-wing flaps/ailerons hang 0.10 m below the trailing
edge with a 0.06 m thick section (the first pass was a 2 cm plate).

The cockpit is a separate, stepped greenhouse on a lowered body shoulder: a
**three-pane windscreen** (centre plus two angled side panes, posts at ±0.18 m),
0.495 m high with the centre pane raked 20° from vertical,
above the centre engine, flat side windows split by a bow, and a flat metal
roof slab. The first pass faired a shallow glass dome into the cabin roof and
did not read as a Ju 52 in 3/4; the reworked roof is 1.24 m wide.
The centre engine cowl front is at the drawn
s 0.90 (the side mask's thin s 0.0-0.9 band is the spinner/shaft, not the cowl),
with a blunt NACA lip and a dark mouth; the wing nacelles have the same blunt
NACA cowls at the drawn s 2.10. All three engines use **NACA cowlings** (the
g4e/g7e fit; the early g3e had Townend rings).

Builder part AABB extents (spanwise × longitudinal × vertical, metres):
fuselage 1.800 × 18.860 × 2.762; wing 29.250 × 5.161 × 1.576; canopy roof
1.240 × 1.000 × 0.254; each outboard nacelle 1.300 × 3.200 × 1.235;
centre cowl 1.280 × 1.150 × 1.280; tailplane 8.700 × 2.020 × 0.199;
fin 0.170 × 2.135 × 2.630; rudder 0.125 × 1.430 × 2.630;
each main gear assembly 0.600 × 1.733 × 1.737; tail gear 0.240 × 0.520 × 0.552.

| Asset | Triangles | Bytes |
| --- | ---: | ---: |
| LOD0 | 35,760 | 10,833,108 |
| LOD1 | 16,082 | 554,492 |
| LOD2 | 5,703 | 272,540 |
| Gear-down impostor | — | 19,270 |

`validate_aircraft.py` passed with no warnings or failures on LOD0.
The model measures 29.250 m span × 18.892 m length × 5.883 m overall height.
LOD0 is 1,787,552 bytes smaller than the original `99cf063` asset despite the
added relief.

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
  11.8°` nose-high. `GearSupportTests` covers the 260 kN/m main and 60 kN/m
  tail support setup.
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
| Initial climb, sea level, 75 m/s | **3.317 m/s** | 3.30 m/s | ±5 % | pass (+0.5 %) |
| Clean stall, 8,500 kg | **104.7 km/h** | 105–117 km/h clean | ±5 % | pass at the lower edge (−0.3 % vs 105) |
| Take-off flap stall, 8,500 kg | **97.6 km/h** | ~100 km/h with flaps (approximate, no matching mass/configuration) | ±5 % | pass (−2.4 %) |
| One-engine-out, 20 s, 1,000 m | finite; heading held by the test feedback rudder | short stability test, not a ceiling test | bounded | pass (`Ju52DataTests`) |
| Take-off, 8,500 kg, 25° flaps (0.625) | **first lift 194 m / 27.9 m/s; 15 m AGL 438 m / 20 s / 37.1 m/s** | no same-mass datum | — | reported |
| Take-off, 10,000 kg, 25° flaps (0.625) | **first hop 194 m / 25.5 m/s, then a return to the runway; final lift-off between 289 and 321 m; 15 m AGL 513 m / 24 s / 36.5 m/s** | 300 m ground roll and 580 m to 20 m, calm, 110 km/h (translated handbook) | different screen height | ground run brackets reference; screen distance not directly comparable |
| Service ceiling | not measured | 6,300 m (three engines) | — | not validated |

## Static thrust and take-off

The first pass used `maxStaticThrustN` 16,000 per engine (48 kN, **0.58 g** at
8,500 kg) and lifted off after 105 m at 31 m/s. That cap was a fit, not a
propeller estimate. The replacement is momentum theory at the BMW 132 take-off
rating and the 2.90 m two-blade propeller:

```
T = (2 ρ A (η P)^2)^(1/3)
ρ = 1.225 kg/m3, D = 2.90 m, A = π(1.45)^2 = 6.605 m2
P = 610 kW (830 PS), η (figure of merit) = 0.75
T_full = (2 × 1.225 × 6.605 × (0.75 × 610 000)^2)^(1/3) = 15.0 kN per engine
```
Full rated shaft power would still give 45.1 kN combined (0.54 of weight at
8,500 kg), so it is only a bound, not an installed-thrust prediction.
With one effective blade setting and a constant static power coefficient,
propeller absorption scales with shaft speed cubed. Using a fitted equivalent
static point at **73% of 2,050 rpm** gives **237 kW** per engine:

```
P_static = 610 kW × 0.73³ = 237 kW
T_installed = T_full × 0.73² = 8.0 kN per engine
```

The cap is **8,000 N per engine** (23.9 kN forward after projecting the
outboard toe-out, 0.287 of weight at 8,500 kg). Neither installed static
thrust nor stationary RPM was found for this installation; the RPM ratio is
a calibration to the loaded rolling distance, not a measured propeller
characteristic or a claim that the real aircraft had no pitch adjustment.
The engine still uses `propellerEfficiency` 0.83 on the power-limited ηP/V
branch, about 63 m/s and up at 610 kW, so the speed and climb anchors are
unchanged.

The manual's take-off condition is **25° flaps** (of the 40° landing travel)
and **110 km/h**. `takeoffFlaps` is 0.625 and `rotateSpeedMs` 30.6. Measured
with `timeout 90s godot --headless --path game scenes/Main.tscn -- --takeoff-test
--aircraft ju52-3m --theatre europe-1944 --weather calm --no-structures`. The lighter run
remained airborne at each one-second sample after first lift, but spent
several seconds in ground effect. The 10,000 kg comparison used an isolated
copy with `fuelMassKg: 4200` as a mass proxy and `--no-structures` to bypass
an unrelated bridge streamer exception. Its final lift-off is bracketed by
the 18 and 19 second samples; the 15 m harness does not measure the published
20 m crossing. The first 194 m clearance event occurs at both masses and does
not identify the sustained ground roll. The rating treatment and runway differ from the
published case, so this is a calibration check, not independent validation.

## One-engine-out

The outboard engines are toed out **6°** from the thrust axis, as the period
installation did, so a live engine pulls away from a dead one:
`thrustAxis` is `[0.994522, ∓0.104528, 0]` for the left/right units. The
`Ju52DataTests` test feathers the left engine at 1,000 m, 70 m/s and holds the
heading with a simple feedback rudder; the aircraft stays finite and within the
200 m altitude band. This test does not establish an engine-out ceiling.

## Paint

**G6+HU, 10./TG 4, Western Front, June 1944.** The loss list records WNr 5074,
ex-D-APOK, coded G6+HU of 10./TG 4, lost 6 June 1944 near Obora en route to
France (ju52archiv.de Werknummernliste). RLM 70 Schwarzgrün / RLM 71
Dunkelgrün splinter over RLM 65 Hellblau; **no yellow theatre band** (yellow
was the Eastern Front/Balkans recognition band; 10./TG 4 was a Western unit),
no fin swastika per the repository rule (generic Balkenkreuz only). The codes
read left-to-right on both sides: G6 left of the cross, HU right (aft on the
starboard side, forward on the port side, the He 111 A1+AF precedent), at
fuselage centre height above the window row, raised 0.18 m in the rework to
clear the wing shoulder. The port doors receive the same side projection as
the skin, so a door no longer masks the code. Werknummer **5074** is on both
rear fuselage sides, 0.28 m tall and raised 0.26 m clear of the belly curve. Scheme data
is `art/aircraft/ju52-3m/scheme.json`; the atlas is 4096², the normal 4096²,
the AO 2048².

The fuselage sides have longitudinal **40 mm** flutes, from 4 mm radius
detail tubes baked into the 4096² normal, with a restrained albedo ripple for
distance. The cabin roof carries 32 real flutes across its 1.36 m flat span
(42.5 mm pitch at maximum width); the upper wing has spanwise relief over its
mid-chord belt (41 mm pitch at the root, narrowing with the taper). Both use
a 5 mm nominal profile height faded at their ends. The geometry replaces the
two superimposed roof/wing patterns that produced moiré in the top capture.
The pitch is an art reference, not a verified uniform pitch for every panel.
Fine relief still aliases at some shallow angles and in the reduced top
preview, especially toward the tips where the flute spacing narrows.

The round platform below the static model is the gallery's 16 m-radius pad
(`game/scripts/Gallery.cs`, `BuildGround`), not a node in any Ju 52 LOD.
It is unchanged. The gallery front and front 3/4 views are the glazing
review; Tier B has no cockpit camera or cockpit asset.

[Gallery evidence](../../../../docs/media/aircraft/snapshots/ju52-3m/):
the port and starboard crops show `G6+HU` left to right and `5074` clear of
the belly. The front quarter crop shows the upright glazing and real skin
relief, the top crop shows the roof and wing flutes, and the rear and low
quarters show the lowered double-wing controls.

## Sources

- Office of Naval Intelligence (US Navy), 1943, Ju 52/3m three-view —
  geometry/masks, public domain, committed at
  `docs/art/reference/ju52-3m/ju52-oni-1943-3view.png` with `.LICENSE`
  (HathiTrust `uiug.30112071985060` seq 226; Commons
  `File:Junkers_Ju_52_3-view_line_drawing.png`).
- ju52archiv.de, `varianten.htm` and the Werknummernliste — dimensions, weights,
  3.30 m/s climb, 6,300 m ceiling, 350 m take-off, 10,500 kg max, 4.00 m track,
  WNr 5074/G6+HU, and the rectangular-section quotation ("rechteckigem
  Querschnitt, Ecken stark gerundet").
- [*Handbook for the Junkers Ju 52/3m*, translated excerpt for Microsoft Flight
  Simulator](http://justus2.se/flyg/simulator/sim_msfs_vintage/MSFS_Aircraft_Manuals/Handbook_Junkers_Ju52.pdf):
  take-off flaps 25° (40° landing), take-off speed
  110 km/h, 10,000 kg calm-condition rolling distance 300 m and 20 m height
  580 m; full throttle beyond the normal-gas gate is limited to 1 minute at
  2,050 rpm. The manual figures are the take-off citation used above.
- A. Taschner, *Untersuchung der Flugleistungen einer Junkers Ju 52/3m in
  Abhängigkeit der Klappenstellung*, HAW Hamburg 2003 — the flight-test
  aircraft is the modern D-AQUI (3 × 600 PS PW1340, 3.20 m three-blade
  variable-pitch prop) and gives the measured propeller efficiency ηmax = 0.69
  and the cabin 1.65 × 1.90 m; it is an efficiency cross-check, not a
  measurement of the wartime BMW 132 installation.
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
  model follows the drawing (top IoU 0.938) and the FDM uses the published
  area. The top outline p95 is 106 cm because the tailplane tips and nacelle
  fronts are stylised in the plan.
- The **front IoU is 0.610** (reported only): the ONI front elevation is a thin
  outline with the propeller discs and the gear down; it is not used to bend
  the model.
- The **height** is 5.88 m against the low 4.50 m published figure (the 5.55 and
  6.10 m sources agree with the drawing).
- The **static thrust** is calibrated: no installed thrust, stationary RPM,
  or propeller absorption curve was found for the Ju 52 installation. The
  published 20 m crossing is outside the 15 m take-off harness.
- **Fixed gear** has no shared flag; `gearTravelSeconds` 999 is the lock-down
  workaround. The visual gear nodes are present for the contract.
- The **g7e** dorsal MG 131 and two beam MG 15s are not modelled; the data set
  is the g4e dorsal MG 15 fit. No ventral dustbin gun.
- **Tier B:** no cockpit, no cockpit column, no AI formation/launcher
  integration beyond the gallery/selection entries.
- The one-engine-out test uses a heading feedback rudder (a pilot would); the
  raw fixed-trim drift is larger, as the 6° toe-out intends.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `222.2 km/h`) | `max|p| = 0.0220 °/s`, `max|phi| = 0.798°`, `max|beta| = 0.060°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `236.0 km/h`) | Dutch roll `ζ_d = 0.241` (`ζ_d·ω_nd = 0.672 rad/s`), short period `ζ_sp = 0.783` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`2.2 G` / `2.4 G` coord, `2.2 G` uncoord) | `3G` coord `|β_max| = 0.21°`, `p_p2p = 0.23 °/s`, `q_p2p = 0.05 °/s` (`2.4G`: `|β_max| = 0.21°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `14.5 / 17.7 / 17.0 / 15.6 °/s` (`700 km/h` = `15.6 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.8°` (`12.2°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 0.8/0.0 °/s`, spin `max|r| = 16.3 °/s`, recovery loss `24.6 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.98°`, flap+gear `maxUpVz = 0.62 m/s`, takeoff `413 m` (`tick 4811`, hash `2FCACCA6352A530F`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |

## Non-Pilot Crew & Defensive Stations (ADR-0058 / Spec 0107)

Locked to the **Ju 52/3m g4e utility-bomber configuration** (`WNr 5074 G6+HU`, `3` interactive
`CrewManifest` stations in `crew.json`, `gunners.json`, `bombing.json`, and
`model/ju52-3m_stations.glb`).

| Station | Role / `crewMemberId` | Equipment / Weapon | Arc (Az / El) & Sight | Notes |
| --- | --- | --- | --- | --- |
| `bombardier` | *Beobachter* (`crew_observer`) | *Goerz Gv 219d* (`Fl. 52375-1`) mechanical bombsight | Prone corrugated cabin floor hatch (`hasExteriorCutout: true`) | Recessed exterior ventral floor hatch carved at `s = 4.20 m` (zero pitch-black blockage) |
| `dorsal` (`B-Stand`) | *Bordfunker* (`crew_radio_op`) | `1× 7.92 mm MG 15` (`15 × 75-rd` *Doppeltrommel 15* drums = `1,125` rds, `4.5 s` swap) | `[-180, 180]` (`startAzimuthDeg: 180`), `[0, 85]`, *Kreiskorn* (`WeathervaneRing`) | Open corrugated *Wellblech* `Drehkranz D 30` ring (`isOpenSlipstream: true`), dead-6 tail-fin cutout |

## Fin & Rudder Tip Pass (2026-12-27)

- Added `[[shift]]` (`Rudder` `+9 mm` forward, closing the 15 mm full-height vertical daylight hinge slot to 6 mm) and `[[tip]]` (smooth rounded Junkers shoulders) in `art/aircraft/ju52-3m/gear.toml` (`validate_aircraft.py` OK: `54,428` tris LOD0, 0 missing nodes/warnings/failures; `check_fin_tip.py`: `3230.0 / 3230.0 / 3230.3 mm` -> `0.0 / 0.0 / 0.1 mm` across LOD0/1/2; `blueprint_score.py`: side IoU `0.934`, top IoU `0.932`, front `0.640`; textures unchanged; takeoff golden `434 m`, tick `5045`, hash `0062FA79EDBEC7F9` OK).
