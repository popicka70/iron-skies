# 0055 — Cockpit Reference Corrections Across the Fleet

**Status:** active (research complete; fixing one cockpit per merge)
**Updated:** 2026-12-18
**Area:** aircraft art, rendering, tools, docs

> **Related:** [Cockpit reference research](../research/cockpit-reference-research/README.md) ·
> [Instrument behaviour](../research/cockpit-reference-research/instrument-behaviour.md) ·
> [Spec 0016](0016-photoreal-cockpits.md) · [Spec 0006](0006-blueprint-driven-aircraft.md)

## Goal

Fix the factual instrument-fit, range, unit, warning-light, sight and panel-layout problems found by the 26-aircraft cockpit reference research, one cockpit at a time. Every fix must be source-backed and merge only after its builder, atlas, GLB, live gauge bindings and cockpit geometry/card gates are green.

## Current State

- Research: `docs/research/cockpit-reference-research/` (26 dossiers, `instrument-behaviour.md`, fleet findings) and the local git-ignored library `reference-photos/cockpit-research/` (`manifest.json`, 99 open photos, 30 manual PDFs + 6 extracts, 94 diagrams, 33 video frames, 9 clips, reference-only items separated).
- All 26 aircraft ship hero cockpit builders (`tools/blender/build_*_cockpit.py`) and GLBs under `game/assets/aircraft/<id>/model/`.
- The research audit found cloned generic panels (`b17g`/`b24j`, `lancaster-b1`/`halifax-b3`, `he111-h16`/`ju88-a4`, `b25j`/`b26b`/`c47`/`a20g`), wrong ranges/units (Bf 109 K-4 ASI 100–750 vs 100–900 km/h; Ar 234 tachometer ranges; Ar 234 missing gas pressure), missing instruments (AFN-2, prop-pitch indicator, low-fuel light, Spitfire XIV voltmeter/tab indicator, P-38J suction/carb-temp/ammeters/second fuel gauge, bomber warning/engine gauges), sight contradictions (P-47 K-14A hardware vs N-9 atlas; Spitfire XIV Mk IID vs Mk IIE placard), and misplaced Bf 110 G-4 radar scope.
- No implementation changes have been made yet beyond this spec.

## Requirements and Constraints

- **Source-backed only:** implement only items supported by the collected primary manuals/diagrams/photos. Do not invent unverified scales or placards; list unresolved items in the aircraft dossier/spec.
- **Licensing (ADR-0015):** all geometry and atlas art remains 100% original procedural work; `reference-only/` photos/manuals are never copied, traced or sampled into assets.
- **No flight-model/aircraft-data changes:** bind existing `AircraftSimulator` telemetry only; do not alter aero, engine or damage data.
- **Preserve contracts:** keep hero cockpit GLB node names required by `FighterCockpit.cs` / `SpitfireCockpit.cs`; update both builder and C# together when a gauge range/sweep, Fit enum branch, or moving node changes. Mirror any new/removed moving nodes in `Required` checks and update the cockpit card audit.
- **Atlas/needle sync:** atlas marks, angles and `FighterCockpit.cs` interpolation arrays must match exactly.
- **One cockpit per merge:** each fixed cockpit is its own commit, tested and merged `--no-ff` into `main`, then pushed before starting the next.
- **File sizes:** new/edited `.cs`, `.py` files stay within the 1,200-line gate; existing builders may use helpers/extracted modules if they grow.

## Plan

1. [x] **Step 1 — Spec and fix queue:** Add Spec 0055, index it, and prioritise the queue from the research findings.
2. [x] **Step 2 — Bf 109 K-4 (2026-12-18):** 100–900 km/h ASI face + dedicated `Fit.Bf109K4` needle sweep; added AFN-2 homing face, combined dual oil/fuel pressure gauge, and functional low-fuel warning lamp; corrected `Bf109K4` panel labels/atlas (kept Revi 16B/MW 50); fixed K-4 `cockpit_geometry.toml` exterior classification to include `CanopyHoodGlass`/`CanopyHoodFrame` after the split-hood LOD0; geometry gate 0 defects (glazing 1.49 mm max, clearance 241.11 mm).
3. [x] **Step 3 — Ar 234 B-2 (2026-12-18):** tachometer faces rescaled to 3–15 ×1000 rpm with low-range note (0.4–2 / 3–15k) and `FighterCockpit.cs` needle sweep `3000–15000`; added `Gasdruck` 0–1 atü gauge; injection pressure corrected to 0–60 atü; moved `Clock` (Bo-Uk 1 Borduhr) from panel to control-column hub; geometry gate 0 defects (glazing 4.81 mm max, clearance 215.17 mm). Left-console outside-air temp item remains open.
4. [x] **Step 4 — Ju 52/3m (2026-12-18):** rebuilt panel from Betriebsanleitung Fig. 22: added `Kurszeiger`, `Kursgeber`, `FineAltitude` (coarse/fine), `Duesenschauzeichen`, `OilPressure`, `FuelPressure`, `BrakeAir`, `BrakeLR`, `OutsideAirTemp`, `FireExt`; removed unlisted panel `Boost1–3`, `Coolant1–3`, `VoltsAmps`, `Oxygen`, `FlapInd` and duplicate wall voltmeter; corrected Fahrtmesser to 50–350 km/h with dedicated `Ju52SpeedMarks/Angles`; updated `PistonTriMovingNodes`/`UpdatePistonEngine` bindings; geometry gate 0 defects (glazing 4.39 mm, clearance 263.54 mm), smoke test green.
5. [x] **Step 5 — Spitfire Mk XIV (2026-12-18):** replaced the erroneous fuel-pressure gauge with the existing red warning lamp (now wired as `FuelPressureWarningLamp`, engine-stopped/low-rpm proxy), added `Voltmeter` and `ElevTrimGauge` dials, changed sight placard to `GYRO GUNSIGHT MK IID` (matching modelled G.G.S. Mk IID), fixed split-hood exterior classification in `cockpit_geometry.toml`; geometry gate 0 defects (glazing 7.32 mm, clearance 187.28 mm), smoke test green.
6. [x] **Step 6 — Tempest V (2026-12-18):** added `FuelPressureWarningLamp` and `PowerFailureWarningLamp` (wired as engine-stopped/low-rpm proxies) with red warning placards; removed the 8-day clock and added the AP 2458C `Watch holder` at its position; fixed split bubble-hood exterior classification in `cockpit_geometry.toml`; geometry gate 0 defects (glazing 0.45 mm, clearance 182.24 mm), smoke test green. Sight mark (`Mk IIE`) still unverified and left open in the dossier.
7. [x] **Step 7 — P-47D-25 (2026-12-18):** resolved the K-14A vs N-9 contradiction (legacy `fighter_dial_atlas.py` sight face now K-14A; builder models K-14A); replaced the non-Fig. 37 accelerometer/Load gauge with the separate `TurnIndicator` (Fig. 37 items 5 + 8 both present) and removed its live `NeedleLoad` binding; removed the D-30-only panel ammeter; combined oil temperature + oil/fuel pressure into the Fig. 37 `EngineGage` unit with live `NeedleOilTemp` plus parked pressure pointers. Oxygen flow/fuel-level/turbine-overspeed lamps are D-30/later items and were deliberately not back-dated onto the D-25 fit. Geometry gate 0 defects; smoke test green.
8. [x] **Step 8 — P-38J-25 (2026-12-18):** expanded the instrument atlas to 7×7 and aligned the panel with Fig. 8: added `Suction`, `CarbAir`, `Ammeter`, `FuelFront`/`FuelRear` gauges, combined each engine's oil-temperature/pressure/fuel-pressure into `EngineGageLeft/Right` with live oil-temp needles plus parked pressure pointers, and added the missing live `NeedleFuel` node (previously the P-38 fell back to legacy because the required node was absent). Geometry gate 0 defects (glazing 4.00 mm, clearance 144.87 mm), smoke test green.
9. [x] **Step 9 — P-51D-25 (2026-12-18):** combined oil temperature + fuel/oil pressure into `EngineGage` with live `NeedleOilTemp` and parked pressure pointers; replaced the split oil/fuel-pressure dials with `OxygenFlow` blinker and `SightRheostat` gauges per Fig. 2; kept the separate fuselage-tank gauge. Geometry gate unchanged at the recorded 54 baseline defects (no new defects; P-51D's pre-existing gate 68→54 backlog remains tracked in Spec 0016); smoke test green.
10. [x] **Step 10 — Heavy bombers (B-17G, B-24J) (2026-12-18):** B-17G expanded to a 7×7 atlas and split into distinct pilot/co-pilot content per AN 01-20EF-1 Fig. 20: added warning panel, A.C. voltmeter, emergency oil pressure, hydraulic oil pressure, pilot & co-pilot oxygen flow/pressure, flap position, six-position fuel tank selector, and four more engine-matrix rows (oil pressure + fuel pressure per engine); B-24J de-cloned from B-17G using B-24D manual Fig. 9/10 (with D→J delta noted in the dossier) and photos — port pilot 6-pack/system gauges (flap, oxygen, fuel selector, suction, hydraulic, fuel qty), central C-1 autopilot/PDI panel with supercharger warning, and starboard 4×4 R-1830-65 matrix with paired oil/fuel pressure and carb-air gauges. Added live `NeedleFlap` to `Fit.Fortress`/`Fit.Liberator` via `UsBomberMovingNodes`; builder card audits 0 problems, exterior penetration audits 0 verts, geometry gates 0 defects (B-17G glazing 4.50 mm / clearance 249.24 mm; B-24J glazing 4.50 mm / clearance 209.01 mm), C# build and both smoke tests green. Exact B-24J AN 01-5EE-1 remains unobtained/open.
11. [x] **Step 11 — Medium bombers/transport (B-25J, B-26B, A-20G, C-47) (2026-12-18):** B-25J: Fig. 18 front/rear/aux fuel, fuel pressure L/R, brake pressure, free-air/carb-air temp, PDI, live flap, gun-sight rheostat, full co-pilot 6-pack, bomb warning lamps; 7×7 atlas; `Fit.Mitchell` live `NeedleFuel`/`NeedleFlap`. B-26B: AN 01-35EB-1 Fig. 55 oil-pressure scale 0–100 → 0–200 psi, fuel pressure 0–25 and cowl-flap gauges, auxiliary fuel/brake/temp/PDI/flap/sight/co-pilot/bomb items; layout provisional pending the missing main panel key; `Fit.Marauder` live `NeedleFuel`/`NeedleFlap`. A-20G: corrected oxygen pressure vs flow blinker, added live flap, aux fuel, brake pressure, gun selector/bomb control/fuel selector/upper & lower electrical panels; `Fit.Havoc` live `NeedleFuel`/`NeedleFlap`. C-47: dual fuel pressure L/R, auxiliary fuel + selector, brake pressure, free/carb-air temps, live flap, RMI, autopilot attitude/directional indicators with C-1 control panel, engine fire/CHT/door warning lamps; `Fit.Skytrain` live `NeedleFuel`/`NeedleFlap`. All four use 7×7 atlases, card audits 0 problems, geometry gates 0 defects and smoke tests/C# builds green; `TwinUtilityMovingNodes` now covers all four while other twin fits remain on `PistonTwinMovingNodes`. Open: B-26B main panel key; A-20G sight/armament fit; B-25J armament/sight fit; C-47A-vs-D avionics detail.
12. [x] **Step 12 — RAF/Luftwaffe twins & heavies (Lancaster, Halifax, Ju 88, He 111) (2026-12-18):** Lancaster B.I: AP 2062A p24 flight-engineer board with four tank-contents gauges, a fifth row of four oil-pressure gauges, ammeter, flap/volts/bus dials, split from the port pilot blind-flying/gear/flap/trim station. Halifax B.III: AP 1719C Fig. 1 pilot oxygen-flow/brakes/air-temp/autopilot-pressure gauges and Fig. 3 four fuel-contents + fifth-row oil-pressure engineer gauges. He 111 H-16: Teil 9A p12 Fernkurs, FuG 101 El-Höhenmesser, Zielflug, Notwende, Kurszeiger and Kurs/Staurohr warning lamps. Ju 88 A-4: differentiated from He 111 with oil/fuel pressure gauges and oxygen-flow monitor on the Jumo engine/cockpit sub-panel plus 7×7 atlas (placement provisional — Ju 88 Teil 9A still unobtained). All four builders use 7×7 atlases, card audits 0 problems, geometry gates 0 defects and smoke tests green.
13. [ ] **Step 13 — Remaining fighters (Bf 109 G-6, Fw 190 A-8/D-9, Bf 110 G-4, Me 262, Mosquito, Spitfire IX, Typhoon):** remove Bf 110 pilot-panel radar CRT, fix Me 262 EZ 42 placard/nozzle check, align remaining panels/sights with dossiers.
14. [ ] **Step 14 — Final wiki/gates:** update cockpit wiki/research notes as each aircraft closes; final fleet check.

## Acceptance and Verification

Per fixed cockpit (in the feature worktree):
- Regenerate atlas + GLB with the builder command; record triangle/surface counts.
- `flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft <id>` → 0 authored-part defects.
- Builder card audit passes (`audit_cards`, 0 problems).
- `dotnet build game/IronSkies.Game.csproj` (and targeted unit tests where C# bindings changed).
- `tools/cockpit_smoke_test.sh <id>` when a display/xvfb is available, or record the skip.
- `python3 tools/check_docs.py && python3 tools/check_file_sizes.py && python3 tools/check_licenses.py`.
- Commit on the feature branch, merge `--no-ff` into `main`, run `tools/run_gates.sh --changed main`, push branch and `main`.

## Risks and Decisions

- Shared `Fit` branches in `FighterCockpit.cs`: Bf 109 G-6 and K-4 currently share `Fit.Bf109`; the K-4 needs its own ASI scale/sweep, so add a distinct fit or per-aircraft range selection without changing shared G-6 behaviour.
- Some research findings are variant-dependent (Spitfire Mk XIV sight mark, Fw 190 D-9 EZ 42, B-25/B-26 sight/armament fit, P-47 K-14A vs N-9). Implement the documented primary-source fit for the modelled aircraft; where the source is silent, keep a parked/labelled placeholder and leave the item open in the dossier rather than inventing a scale.
- Large bomber panel reworks touch many moving nodes; split builder/C# changes into the smallest coherent cockpit commit while keeping each aircraft's GLB contract valid.

## Remaining Work

- Step 12 complete; Step 13 (remaining fighters) is next, then Step 14 final wiki/gates.
- Missing primary sources from the research remain deferred: B-24J AN 01-5EE-1, Fw 190 A-8/D-9 primary manuals, Bf 110 G-4 flight manual, Ju 88 A-4 Teil 9A, Bf 109 G-6/K-4 exact panel keys, usable open Tempest V/Mosquito interior photos, Halifax flight-engineer panel photo.

## Changelog

- 2026-12-18 — Spec created after the 26-aircraft cockpit reference research; fix queue prioritised and worktree workflow defined.
- 2026-12-18 — Bf 109 K-4 fixed (Spec 0055 Step 2): `Fit.Bf109K4` 100–900 km/h ASI, AFN-2 homing face, dual oil/fuel pressure gauge, low-fuel lamp; K-4 atlas/GLB rebuilt, geometry config updated for split Erla hood; gate 0 defects, C# build green.
- 2026-12-18 — Ar 234 B-2 fixed (Spec 0055 Step 3): two-range Jumo 004 tachometer faces/binding, 0–60 atü injection pressure, 0–1 atü gas-pressure gauge, Borduhr moved to control-column hub; atlas/GLB rebuilt, geometry gate 0 defects, smoke test green.
- 2026-12-18 — Spitfire Mk XIV fixed (Spec 0055 Step 5): fuel-pressure warning lamp, voltmeter, elevator-trim gauge, G.G.S. Mk IID placard, split-hood geometry config; atlas/GLB rebuilt, geometry gate 0 defects, smoke test and C# build green.
- 2026-12-18 — Tempest V fixed (Spec 0055 Step 6): fuel-pressure and power-failure warning lamps, watch holder replacing clock, split-hood geometry config; atlas/GLB rebuilt, geometry gate 0 defects, smoke test and C# build green.
- 2026-12-18 — Ju 52/3m fixed (Spec 0055 Step 4): Fig. 22 panel rebuild (Kurszeiger/Kursgeber, fine altimeter, oil/fuel/brake/fire/OAT/Düsenschauzeichen), 50–350 km/h ASI and updated Fit.TanteJu moving nodes; atlas/GLB rebuilt, geometry gate 0 defects, smoke test and C# build green.
- 2026-12-18 — P-47D-25 partial fix (Spec 0055 Step 7): K-14A sight atlas label aligned, Load/accelerometer replaced with separate TurnIndicator, panel ammeter removed and `Fit.Thunderbolt` moving nodes updated; atlas/GLB rebuilt, geometry gate 0 defects, smoke test and C# build green.
- 2026-12-18 — P-47D-25 engine gage completion (Spec 0055 Step 7): combined oil temp/oil/fuel pressure into `EngineGage` with live `NeedleOilTemp`, rebuilt atlas/GLB; gate 0 defects, smoke test and C# build green.
- 2026-12-18 — P-38J-25 fixed (Spec 0055 Step 8): Fig. 8 panel additions (suction, carb air, ammeter, front/rear fuel, combined per-engine gage), restored required `NeedleFuel`, rebuilt atlas/GLB; geometry gate 0 defects, smoke test green.
- 2026-12-18 — P-51D-25 fixed (Spec 0055 Step 9): combined EngineGage, OxygenFlow blinker and SightRheostat, rebuilt atlas/GLB; geometry gate unchanged at 54 baseline defects, smoke test green.
- 2026-12-18 — B-17G fixed (Spec 0055 Step 10): Fig. 20 pilot/co-pilot split content (warning panel, A.C. voltmeter, emergency oil pressure, oxygen flow/press, flap, fuel selector, per-engine oil/fuel pressure in 4×6 matrix), 7×7 atlas, live `NeedleFlap`; card audit 0 problems, geometry gate 0 defects, smoke test and C# build green.
- 2026-12-18 — B-24J fixed (Spec 0055 Step 10): de-cloned from B-17G to B-24D Fig. 9/10 + photo layout (PDI/C-1 center, starboard engine matrix, paired pressure & carb-air gauges, flap/oxygen/fuel selector), 7×7 atlas, live `NeedleFlap`; D→J delta noted, AN 01-5EE-1 still open; card audit 0 problems, geometry gate 0 defects, smoke test green.
- 2026-12-18 — B-25J fixed (Spec 0055 Step 11): Fig. 18 panel additions (front/rear/aux fuel, fuel pressure L/R, brake pressure, free-air/carb-air temp, PDI, live flap position, gun-sight rheostat, full co-pilot 6-pack, bomb warning lamps), 7×7 atlas, live `NeedleFuel`/`NeedleFlap` for `Fit.Mitchell`; geometry gate 0 defects, smoke test green.
- 2026-12-18 — B-26B fixed (Spec 0055 Step 11): Fig. 55 gauge corrections (oil pressure 0–200, fuel pressure 0–25, cowl flaps) and auxiliary fuel/brake/temp/PDI/flap/sight/co-pilot/bomb items; 7×7 atlas, live `NeedleFuel`/`NeedleFlap` for `Fit.Marauder`; layout provisional pending main panel key; geometry gate 0 defects, smoke test green.
- 2026-12-18 — A-20G fixed (Spec 0055 Step 11): oxygen pressure/flow correction, live flap, aux fuel, brake pressure, gun selector/bomb control/fuel selector/upper & lower electrical panels; 7×7 atlas, live `NeedleFuel`/`NeedleFlap` for `Fit.Havoc`; geometry gate 0 defects, smoke test green.
- 2026-12-18 — C-47A fixed (Spec 0055 Step 11): TO 1C-47-1 dual fuel pressure L/R, aux fuel + selector, brake pressure, free/carb-air temps, live flap, RMI, autopilot attitude/directional indicators + C-1 panel, engine fire/CHT/door warning lamps; 7×7 atlas, live `NeedleFuel`/`NeedleFlap` for `Fit.Skytrain`; geometry gate 0 defects, smoke test green.
- 2026-12-18 — Spec 0055 Step 11 complete: B-25J, B-26B, A-20G and C-47A all fixed/merged; `TwinUtilityMovingNodes` covers the four modified twin/transport fits.
- 2026-12-18 — Lancaster B.I fixed (Spec 0055 Step 12): AP 2062A p24 engineer panel additions (4 fuel contents, 4 oil-pressure gauges, ammeter, flap/volts) on 7×7 atlas; geometry gate 0 defects, smoke test green.
- 2026-12-18 — Halifax B.III fixed (Spec 0055 Step 12): AP 1719C Fig. 1 pilot oxygen-flow/brakes/air-temp/autopilot gauges and Fig. 3 engineer board with 4 fuel-contents + 4 oil-pressure gauges; 7×7 atlas; geometry gate 0 defects, smoke test green.
- 2026-12-18 — He 111 H-16 fixed (Spec 0055 Step 12): Teil 9A p12 Fernkurs/El-Höhenmesser/Zielflug/Notwende/Kurszeiger and Kurssteuerung/Staurohrheizung warning lamps; 7×7 atlas; geometry gate 0 defects, smoke test green.
- 2026-12-18 — Ju 88 A-4 fixed (Spec 0055 Step 12): differentiated layout from He 111 with oil/fuel pressure gauges and oxygen-flow monitor on the engine sub-panel; 7×7 atlas; geometry gate 0 defects, smoke test green; Ju 88 Teil 9A placement/Lotfe fit remain open.
- 2026-12-18 — Spec 0055 Step 12 complete: Lancaster B.I, Halifax B.III, He 111 H-16 and Ju 88 A-4 fixed/merged.
