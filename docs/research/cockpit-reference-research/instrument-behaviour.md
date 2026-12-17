# Instrument Behaviour & Ranges — Consolidated Notes

**Scope:** Source-backed operating behaviour, ranges, and layout rules for the cockpit instruments across the 26 Iron Skies aircraft. These notes supplement the per-aircraft dossiers and are drawn from the primary manuals/diagrams stored under `reference-photos/cockpit-research/` (git-ignored). Where a number comes from a secondary source or a variant, it is marked.

---

## 1. Flight Instruments

### Airspeed indicator (ASI)
- **Pressure source:** pitot-static; electrically heated pitot tube on most fighters (Bf 109 K-4 wing-tip pitot; Ju 52 left-wing leading edge; Ar 234 left wing with heating tell-tale on blind-flying panel). Check static-pressure selector/alternate source on US bombers (B-17/B-24/B-25/B-26 have a static selector valve).
- **Scales/units:** Luftwaffe km/h; RAF mph (Tempest/Typhoon/Spitfire/Lancaster/Halifax) or knots (Mosquito); USAAF mph; US bombers use mph and a separate 1000-ft drum/altimeter.
- **Known ranges:** Bf 109 K-4 100–900 km/h; Ar 234 B-2 100–900 km/h; Fw 190 A-8 0–750 km/h main scale with overlap to 900 km/h (DCS secondary; A-1 layout diagram primary); Ju 52 50–350 km/h (Betriebsanleitung p977); B-25/B-26 video close-ups show 0–500+ mph US wartime dials; Spitfire Mk XIV/Tempest/Typhoon ~40–500 mph class.
- **Colour arcs:** RAF ASI has green/yellow/red limit arcs (and a red radial line on many types); Luftwaffe ASI uses red limit marks/needles; USAAF uses red radial lines.
- **Behaviour:** reads dynamic pressure; errors at low speed/high AoA and compressibility; Bf 109 Finnish guide notes instrument flight requires pitot heat before cloud entry.

### Altimeter
- **Pressure altimeter**, connected to static line; set to field pressure/QFE or QNH before flight. B-17/B-24/B-25/B-26/C-47 have an altimeter correction card holder on the panel.
- **Bf 109 G-6/K-4:** K-4 pressure altimeter under the ASI on the instrument flight panel; Finnish G-6 guide describes **two adjustable pointers** on the rim used for field elevation, obstacle height, planned altitude, or cloud base/top.
- **Ju 52:** two altimeter systems on the panel — a single `Höhenmesser 0–10 000 m` and a `Grob-Fein-Höhenmesser` with coarse 0–10 000 m and fine 0–1 000 m scales (Fig. 22, items 8 & 10).
- **Ar 234 B-2:** `Fein- und Grobhöhenmesser` on the blind-flying panel.
- **USAAF multi-engine:** 100-ft pointer plus 1000-ft drum/pointer on many B-17/B-24/B-25/B-26/C-47 altimeters (current builders often show two separate dials instead of one coaxial instrument).
- **Behaviour:** pointer lags in climbs/descents; vibrates/oscillates in turbulence; errors with static-port icing/blockage; QFE vs QNH setting changes zero datum.

### Vertical speed / rate of climb (VSI)
- **Principle:** differential pressure between static line and a calibrated capillary/differential-pressure tank (Bf 109 K-4 calls out the differential-pressure tank ahead of the panel; Ju 52 `Variometer` uses a measuring capsule, capillary, and thermally insulated equalising flask; Ar 234 uses a `Stauscheiben-Variometer` with equalising vessel).
- **Behaviour:** lag (~several seconds), zero-adjust screw (Ju 52 p976); reads climb/descent in m/s (Luftwaffe) or 1000 ft/min (US/RAF); pegs at limits in steep climbs/dives.

### Artificial horizon / attitude
- **Gyro horizon:** vacuum/air-driven Sperry (Ju 52, USAAF, RAF) or electric (Ar 234 `Wendehorizont`, Bf 109 via motor-generator). Displays pitch and bank relative to true vertical; caged/uncaged or locked during violent manoeuvres.
- **Bf 109 G-6 Finnish guide procedure:** press the switch on the switchboard (second button in top row from pilot's view) to start artificial horizon and turn indicator; wait ~1 minute; rotate the horizon rim from `secured` (right) to `open` (left); check indications in level flight; before landing, turn rim right to secured and switch off.
- **Ar 234:** electric horizon on the blind-flying panel; part of the standard blind-flying panel; horizon and turn/slip are powered from electrical/vacuum systems as applicable.
- **Night/lighting:** most Luftwaffe panels use UV/`Leuchtfarbe` or hooded lamps; Bf 109 K-4 has UV cabin lights and dimmer; Ar 234 uses UV lamps and dimmer.

### Turn and slip / turn and bank
- **Turn indicator** shows yaw rate; the ball (inclinometer) shows slip/skid. Ju 52 manual (p973) describes an air-driven gyro at ~3000 rpm with a steel ball in a curved tube; suction supplied by the centre or left engine and switched by a valve; **Mutterkompaß and Wendezeiger must not be switched to the same engine** (p972).
- **Bf 109/USAAF/RAF:** turn-and-bank indicator on the blind-flying panel; P-47D-25/35 Fig. 37 key has both a `Turn Indicator` (item 5) and a `Bank and Turn Indicator` (item 8) — two separate instruments; current P-47 builder has only one.
- **P-38J:** `Bank and turn indicator` in the main panel; P-51D has `Bank-and-Turn Indicator`.

### Compass systems
- **Luftwaffe remote compass:** `Mutterkompaß` (master compass, often in rear fuselage/wing) drives a `Führer-Tochterkompaß` repeater on the panel; `Kurszeiger` is a zero indicator showing deviation from the selected course; `Kursgeber` has a crank-set rose card. Ju 52 Betriebsanleitung (p972–973) gives the pneumatic/electric remote-compass description and zero-check procedure. Ar 234 uses a Patin remote compass system with `Führertochterkompaß` on the blind panel and an `FK 38` emergency compass.
- **Bf 109:** K-4 has master compass in rear fuselage and `Repeater Compass` at the bottom of the instrument flight panel; G-6 similar.
- **USAAF/RAF:** directional gyro (DG) plus remote-reading compass indicator (P-51D, P-38J, B-25/B-26/C-47), P-8 magnetic compass (Spitfire/Typhoon/Mosquito/Halifax/Lancaster), and `A.F.C.E.`/autopilot direction indicators on bombers.

### Clock / chronometer
- Bf 109 `Borduhr` (Bo-Uk 1) fits in the panel cutout; Ar 234 `Borduhr` is **mounted in the control column** (not the panel) and illuminated electrically (Teil 9A p169); Ju 52 `Borduhr` on panel; Tempest AP 2458C key lists a `Watch holder` (item 3), not a panel clock; B-26 film shows an 8-day clock with a bomb-release knob on its bezel; P-51/P-47 clocks are 8-day elapsed-time types.

### Blind-flying panel & static systems
- **Bf 109 K-4:** sensitive instruments (AFN-2, VSI, artificial horizon, ASI, altimeter, repeater compass) are mounted on a separate vibration-damped instrument flight panel.
- **Ar 234:** `Blindfluggerätetafel` carries ASI, fine/coarse altimeter, Variometer, Wendehorizont, Patin daughter compass; oxygen and engine gauges are on the side consoles.
- **Ju 52:** suction system feeds gyro instruments; check valves/tubing tightness matters; vacuum gauge/changeover.
- **US/RAF:** check `Suction`/vacuum gauge and caging/uncaging procedure before flight; pitot heat and static selector as required.

## 2. Engine & Systems Instruments

### Tachometer / RPM
- **Bf 109 K-4:** mechanical tachometer 500–3500 rpm, lower right of panel, driven by a flexible shaft from the engine.
- **Ar 234 B-2:** one electric tachometer per engine to the right of the blind-flying panel, **two switchable ranges 400–2000 and 3000–15000 rpm** (Teil 9A p168).
- **Ju 52:** centre engine uses a mechanical remote tachometer; the two wing engines use electric remote tachometers (Fig. 22 items 13–14).
- **Me 262 A-1:** tachometer has a low-speed range engaged by holding a tachometer button during starting; normal range reads engine rpm.
- **Fw 190 A-8 / D-9:** 0–3500 rpm class BMW 801/Jumo 213; current FW190 face is 5–30 ×100 (i.e. 500–3000 rpm) — check against manual.
- **US/RAF:** direct-reading engine tachometers; multi-engine bombers have one per engine; B-25/B-26 film close-ups show 0–3500/4000 rpm dials; P-47 has separate `Engine Tachometer` and `Turbosupercharger Tachometer`.

### Manifold pressure / boost / injection pressure
- **Bf 109 K-4:** manifold pressure gauge **0.6–1.8 atü** (ata in common usage), lower right of panel; sensed from supercharger exhaust tube.
- **Bf 109 G-6:** similar 0.6–1.8 ata class; red sector for take-off/emergency.
- **Ar 234 B-2:** fuel injection pressure **0–60 atü** per engine on right console; exhaust gas pressure **0–1 atü**.
- **Fw 190 A-8:** `Kommandogerät` automatically controls prop pitch, mixture, supercharger; pilot monitors `Ladedruck` (supercharger pressure).
- **B-17/B-24/B-25/B-26/C-47/P-38/P-47/P-51:** manifold pressure in inches Hg; B-17 limit placard 46 in Hg for 5 minutes; P-47 46 in Hg max; P-38 reduce to 43 in Hg / 2600 rpm after take-off; B-17/B-24 turbosupercharger controls/levers.
- **Tempest/Typhoon/Spitfire/Mosquito:** boost gauge in lb/sq in (Sabre/Merlin/Griffon), with red limit; Spitfire Mk XIV supercharger override switch and warning light.

### Temperature gauges
- **Bf 109 K-4:** electric oil-temperature gauge (inlet) and coolant-temperature gauge (outlet), upper right of panel; thermocouples in oil line/coolant vapor separator.
- **Ar 234:** exhaust gas temperature 300–900 °C per engine; outside air temperature −60…+40 °C on left console.
- **Me 262:** exhaust gas temperature gauge; limit 650 °C in pilot handbook; fuel/engine malfunction diagnosis references EGT and fuel pressure.
- **Ju 52:** oil outlet and inlet remote thermometers (Fig. 22 items 12 & 17); no coolant gauge (BMW 132 air-cooled); outside-air thermometer.
- **US/RAF:** oil temp, coolant/radiator temp, cylinder-head temp (air-cooled radials), carburetor-air temp, free-air temp on bombers; P-51/B-17/B-24/B-25/B-26/C-47 have carb-air temp and free-air temp indicators.

### Pressure & quantity gauges
- **Bf 109 K-4:** dual oil/fuel pressure gauge; fuel contents gauge reads accurately only in flight attitude; low-fuel warning light ~10 minutes; MW 50 pressure gauge upper right of panel frame.
- **Bf 109 G-6 Finnish guide:** oxygen tank 150 atm minimum; use oxygen above 4000 m; if pressure falls below 20 atm descend below 4000 m. K-4 handbook: fill to **165 atm (2425 psi)**; pure oxygen above 8000 m; oxygen monitor/regulator in right console.
- **B-17:** liquidometer fuel gauge at extreme right of panel, six-position tank selector below; auto-mix oxygen; engine cluster with manifold pressure/tach/oil pressure/oil temp/fuel pressure/cylinder-head temp; emergency/main oil pressure, hydraulic pressure, suction; A.C. voltmeter.
- **P-51D:** combined oil-temperature/fuel-pressure/oil-pressure engine gauge, coolant temp, suction, hydraulic pressure, oxygen pressure + flow blinker; fuel quantity selector/tanks.
- **P-47D-25:** `Engine Gage: Fuel and Oil Pressure and Oil Temperature`; separate water-pressure and hydraulic-pressure gauges; vacuum gauge.
- **P-38J:** separate engine gauge per engine (oil temp/pressure + fuel pressure); front reserve and rear main fuel quantity gauges; hydraulic pressure; suction; ammeters.
- **C-47:** dual tachometer, dual manifold pressure, dual oil temp/pressure, dual cylinder-head/critical temp, dual fuel pressure, fuel quantity, suction, hydraulic, brake pressure, free-air/carb-air temp.
- **Ju 52 Fig. 22:** oil pressure, fuel pressure, fire-extinguisher pressure, brake air bottle/reducing valve pressure, left/right brake pressure (double gauges), fuel quantity warning/contents per tank; no boost or voltmeter in the Fig. 22 list.
- **Ar 234:** fuel quantity per tank on right console; oxygen gauge; gear and flap indicators on left console.

### Electrical, warning lights & annunciators
- **Bf 109:** landing gear indicators, low-fuel warning, oxygen monitor, ammo counters, MW 50 switch, Revi sight rheostat/dimmer on switchbox.
- **Fw 190 A-8:** SZKK 4 ammo counters, MG 131 armed lights, fuel level warning, oxygen flow/valve, starter brushes button, circuit breakers.
- **B-17:** warning panel, bomb-bay/doors open, landing gear warning, prop feather buttons, fuel level warning, turbo overspeed, oxygen warning lights.
- **B-25/B-26:** landing gear/nose-wheel position lights, bomb-door/release lights, hydraulic pressure, brake pressure, suction; B-26 uses a gear-horn system.
- **US/RAF bombers:** bomb-door warning lights, undercarriage warning light/horn, fuel-pressure warning lights, power-failure warning (Tempest), oxygen warning.

## 3. Gunsights & Radar

- **Bf 109 G-6 Finnish guide:** Revi gunsight sits below the windscreen at eye level; pilot grabs it with the right hand and swings it left into operating position; battery main switch on; brightness fader/knob adjusts lamp intensity; gunsight always powered before firing.
- **Bf 109 K-4:** `Revi 16B` on the panel frame, `ZSK 244A` bomb arming panel on hinged auxiliary panel beneath the panel; MK 108 cover when lowered.
- **Fw 190 A-8 / D-9:** `Revi 16B` standard; D-9 photos and IL-2 references show `EZ 42` gyro sight with wingspan/range drums as a late/limited fit — verify serial/aircraft before choosing.
- **Ar 234 B-2:** no reflector sight shown in the blind-flying panel list; bomb release via button on left control horn (ASK 234/SWA 10B); contact altimeter with Bosch horn for low-level bombing.
- **Me 262 A-1:** Revi 16B (some EZ 42); current builder placard mentions EZ 42 while modelling only Revi 16B.
- **Spitfire Mk IX/XIV:** RAF `Mk II*` reflector sight or `G.G.S. Mk IID` gyro sight depending fit/date; the RAF official photo in the library shows a Ferranti Mk IID mounted in a Spitfire Mk IX (No. 127 Wing, August 1944). Current Mk XIV geometry comments say Mk IID but placard text says `Mk IIE`.
- **Typhoon/Tempest/Mosquito:** RAF reflector/gyro sights; AP 2458C Tempest key lists a gun-sight dimmer; exact sight mark is not confirmed by the extracted plates. Current Tempest uses `Mk IIE` unverified; Typhoon/Mosquito use `Mk II` class.
- **USAAF:** P-51D K-14A gyro sight; P-47D-25/35 K-14A or N-9 reflector (current geometry K-14A vs atlas label N-9); P-38J N-3B/L-3 reflector; A-20G/B-25J/B-26B N-3B/N-6 class (variant fit requires confirmation).
- **Radar:** Bf 110 G-4 FuG 220 `SN-2` Lichtenstein scope belongs to the radar operator's station, not the pilot's main panel; original G-4 pilot panel photos show the Revi 16B and standard flight/engine gauges, not a CRT.

## 4. Oxygen Systems

| Aircraft | Fill pressure / normal range | Use rule / special behaviour | Source |
| --- | --- | --- | --- |
| Bf 109 G-6 (Finnish) | 150 atm minimum before high-altitude flight | Open valve above 4000 m; if gauge <20 atm descend below 4000 m; check flow “breathes” with breathing; shut off after descent | Finnish G-6 guide §§VI |
| Bf 109 K-4 | 165 atm (2425 psi) fill | Use above 4000 m; pure oxygen above 8000 m; O2 monitor shows breathing flow; regulator/console right side | K-4 Part 9A §IV |
| Me 262 A-1 | 400–450 lb/sq in normal | Diluter lever `normal`, regulator altitude `normal`; check pressure before flight | Me 262 Pilot Handbook |
| Ar 234 B-2 | Oxygen system standard | Gauge + regulator on right console; part of crew equipment | Ar 234 Teil 9A |
| B-17 | 400 lb portable units; auto-mix | Auto-mix ON gives black-figure duration; OFF reduces supply; each turret cylinder ~2 h at 30,000 ft | B-17 AN 01-20EF-1 §9 |
| P-51D / P-38J / P-47D | Oxygen pressure gauge + flow blinker/indicator | Check pressure and flow before flight; emergency oxygen procedures | P-51D/P-38/P-47 FOI |
| Ju 52 | Oxygen not listed on Fig. 22 panel | Oxygen system fitted as equipment; do not confuse with panel list | Ju 52 Betriebsanleitung |

## 5. Per-Aircraft Quick Reference (Panel Counts & Key Deltas)

| Aircraft | Primary panel evidence | Current builder dials | High-confidence delta |
| --- | --- | ---: | --- |
| Spitfire Mk IX | AP 1565J Figs 1–3 | 14 + oil strip | Sight fit; verify brake gauge & warning lamps |
| Spitfire Mk XIV | AP 1565TW Fig 1 | 16 | Fuel pressure warning light modelled as gauge; missing voltmeter/tab indicator; Mk IID vs Mk IIE placard |
| Bf 109 G-6 | Original panel photos + Finnish guide | 18 | Missing AFN-2; split oil/fuel pressure; generic layout |
| Bf 109 K-4 | K-4 Part 9A text + layout Fig 1 | 18 | ASI 100–750 inherited vs 100–900; missing prop-pitch, low-fuel light, AFN-2 |
| Fw 190 A-8 | Fw 190 A-1 layout + A-8 refs + DCS secondary | 17 | Extra Wendezeiger/PropPitch/clock; missing oxygen flow; generic face ranges |
| Fw 190 D-9 | NMUSAF photos + DCS secondary | 17 | Shared FW190 faces; EZ 42 vs Revi 16B fit unverified; no primary manual |
| P-51D-25 | AN 01-60JE-1 Fig 2 | 21 | Split combined engine gauge; extra fuselage-tank dial; missing flow blinker/ammeter check |
| P-47D-25 | AN 01-65BC-1A Fig 37 | 24 | Extra Load gauge; one turn instrument vs two; missing oxygen flow; K-14A vs N-9 label |
| P-38J-25 | AN 01-75FF-1 Fig 8 | 25 | One fuel gauge vs two; missing suction, carb temp, ammeters, fuel pressure |
| Typhoon Ib | AP 1804A plates | 19 | Verify plate layout, sight mark, oxygen/warning items |
| Tempest V | AP 2458C Fig 1 | 18 | Missing fuel-pressure & power-failure warning lights; clock vs watch holder; sight mark |
| Mosquito FB VI | AP 2019E Figs 1–3 | 25 | Verify centre panel key vs generic twin layout; sight mark |
| Bf 110 G-4 | Original G-4 panel refs + RAF Museum photo | 22 | Radar scope misplaced; generic twin layout; no primary manual |
| Me 262 A-1a | Pilot handbook + NMUSAF/ref photos | 22 | EZ 42 placard vs Revi-only hardware; verify nozzle indicator/flow gauge |
| Ar 234 B-2 | Teil 9A Abb. 80 + pp.168–169 | 22 | Tach ranges wrong; missing gas pressure; Borduhr on column vs panel |
| Ju 88 A-4 | Teil 1 structure + ref panel photos + Ju 88D photos | 24 | Near-clone of He 111; Lotfe 7C/7D unverified; panel key missing |
| He 111 H-16 | Teil 9A panel photo/key | 24 | Near-clone of Ju 88; generic paired-engine layout |
| B-17G | AN 01-20EF-1 Fig 20 + film | 30 | Single board vs split pilot/co-pilot; missing AC volt/oil pressure/flow; clone of B-24 |
| B-24J | B-24D manual fallback + photos | 30 | Same dial list as B-17G; missing autopilot/PDI/flap/engine pressures |
| B-25J | AN 01-60GE-1 Fig 18 + film | 26 | Missing multiple fuel/aux gauges, brake pressure, warning indicators |
| B-26B | AN 01-35EB-1 + Flak-Bait + film | 26 | Same template as B-25J; panel key still to index |
| A-20G | AN 01-40AL-1 plates + 3 USAF photos | 25 | Generic twin panel; missing electrical/bomb/gun panels |
| C-47 | TO 1C-47-1 Fig 1-12 key | 27 | Single pilot set vs dual pilot/co-pilot, autopilot, and warning items |
| Lancaster B I | AP 2062A p23–24 | 30 | Same list as Halifax; missing separate flight-engineer panel |
| Halifax B III | AP 1719C Fig 1 + Fig 8 | 30 | Same list as Lancaster; missing flight-engineer/panel arrangement |
| Ju 52/3m | Betriebsanleitung Fig 22 | 28 | Missing Kurszeiger/Kursgeber/2nd altimeter/brake/fire/OAT; extra boost/volts/cyl-temp dials |
