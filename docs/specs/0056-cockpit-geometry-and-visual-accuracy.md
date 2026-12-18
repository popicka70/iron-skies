# Spec 0056 — Cockpit geometry, proportion, and visual accuracy rework

- **Status:** in-progress
- **Updated:** 2026-12-18
- **Area:** aircraft art, rendering, tools, docs
- **Dossiers:** [26-Aircraft Cockpit Geometry Assessment Index](../research/cockpit-geometry-assessment/README.md)
- **Related specs:** [0006 — Blueprint-driven aircraft](0006-blueprint-driven-aircraft.md), [0016 — Photoreal cockpits](0016-photoreal-cockpits.md), [0038 — Cockpit frame pacing](0038-cockpit-frame-pacing.md), [0055 — Cockpit reference corrections](0055-cockpit-reference-corrections.md)

## Goal

Bring all **26 flyable Iron Skies cockpits** up to consistent **photorealistic, 3D-proportionally authentic WW2 standards** by fixing structural, spatial, framing, dashboard-placement, gunsight, control-column, material, and checker defects exposed across the fleet — starting with `p51d-25` and the 14 other `P0` rebuilds, after hardening the automated geometry gates so false-green passes are impossible.

---

## Current State & Audit Methodology

While Spec `0055` resolved per-dial face markings and placard details across the fleet, owner visual review noted that cockpits such as the **P-51D-25 Mustang** still looked structurally wrong in cockpit view. To diagnose the entire 26-aircraft fleet without guesswork, a standardized assessment was conducted on clean `main` (`b964206d`) with **zero code or asset edits**:

1. **Standardized In-Game Renders (93 JPEGs, 0 failures):** Captured `01-forward.jpg` (neutral hero eye datum), `02-panel-low.jpg` (`-18°` pitch down onto panel/pedestal/yoke/floor), `03-side-frame.jpg` (`26°` yaw right, `-4°` pitch onto windscreen/sill/hood/console join), and `04-sight-close.jpg` (`28°` FOV on all 15 gun-armed fighters/attackers) across all 26 flyable types.
2. **3D GLB & Optical Metrics (`26/26`):** Extracted exact bounding boxes, clearances, boreline ray hits, interior/exterior hull widths, and `measure_windscreen_geometry.py --json` metrics for every cockpit/LOD0 pair.
3. **Reference Photography & Documentation (`349` images):** Compared renders and 3D metrics against wartime Pilot's Notes / *Handbuch* / *Erection & Maintenance* / *Teil 9A* plates, real interior cockpit photos (including 4 newly downloaded archival photos for `mosquito-fb6`, `ar234-b2`, `spitfire-mk14`, and `typhoon-1b`), and IL-2 BoS comparative views.
4. **Cross-Checked Spatial & Visual Audits:** Executed 13 paired cockpit audits across all 26 aircraft plus 3 targeted read-only 3D source audits covering axis fighters, jets/twins, and allied fighters.

Full evidence and line-level builder root causes for each aircraft live in [docs/research/cockpit-geometry-assessment/](../research/cockpit-geometry-assessment/README.md).

---

## Systemic Cross-Fleet Findings

1. **False-Green Geometry Gates (`23/26` report `0` defects while `15` fail at `P0`):**
   - `check_cockpit_geometry.py` does not flag `ReflectorPane` or sight bodies penetrating `ArmourPane` (`fw190-d9` penetrates `+62.2 mm` forward through the armoured glass).
   - `measure_windscreen_geometry.py` does not fail when a level `0°` boreline hits zero windscreen glass (`lancaster-b1`) or passes through an unglazed `89..91°` center slot (`halifax-b3`, `b24j`).
   - `[skin].penetration_exceptions` is abused to mask huge hull/glazing holes (`b24j` `78` entries, `halifax-b3` `51`, `lancaster-b1` `34`), while incomplete `intrusion_box` bounds (`c47` stopping at `Y = 5.26` vs skin at `Y = 5.364..5.520`) miss protruding `ExteriorSkin`.
   - Checks inspect un-clipped GLBs and miss runtime `ExteriorStatic` cutaways (`bf110-g4`, `a20g`, `ar234-b2`) as well as single-vertex `[floating]` grazing contacts (`ju52-3m` `62 mm` detached gussets, `c47` dangling compass, `b24j` floating corner hoops).
   - Spec `0016` baseline defect backlogs remain unclosed on `mosquito-fb6` (`353`), `me262-a1a` (`233`), and `p51d-25` (`54`), and `QuarterPanes` is absent from `[glazing].objects` in all 26 `cockpit_geometry.toml` manifests.
2. **Oversized Windscreen Tunnels & Shifted Origin Constants:**
   - Ad-hoc axial offsets (`PILOT_DY = +0.18` in `p51d-25`, `BASE_DY = +0.255` in `spitfire-mk14`, `BASE_DY = -0.22` in `fw190-d9`, `PILOT_EYE_GAME` offset in `p38j`) or unstepped lofted noses (`he111-h16`, `ju88-a4`, `ar234-b2`, `c47`, `bf110-g4`) stretch `eye_to_windscreen_m` to **`0.88–1.64 m`**, recess panels behind deep cowling/visor tunnels (`p51d-25` `PANEL_DZ = -0.070`), or jam the pilot against the dash (`b26b` `0.350 m`, `p38j` `0.312 m`).
3. **Cross-Aircraft Builder Cloning:**
   - `he111-h16` clones `ju88-a4`'s floor-mounted dashboard monolith across the centerline (`Bugkanzel` blocked) and omits its throw-over `Schwenksäule` yoke; `halifax-b3` and `lancaster-b1` clone a shared 29-dial front board instead of starboard Flight Engineer panels; `b24j` clones B-17 floor U-yokes; `ju52-3m` clones `c47` side desk shelves and a 3-lamp retractable-gear indicator (`FighterCockpit.cs` mandate); `a20g` swaps port and starboard consoles backwards.
4. **Shared Gunsight Primitive Defects (`tools/blender/gunsight_geometry.py`):**
   - Shared `K-14A` primitive carries an oversized bright-white `"NO HAND HOLD"` pad (`gunsight_geometry.py:260`), unshifted pedestals (`p51d-25` `70 mm` tower), and generic center mounts replacing aircraft-specific brackets (`p47d-25`, `bf109-g6` `+35 mm` starboard offset, `fw190-a8` square `Revi 16B`, `spitfire-mk14` `G.G.S. Mk IID`, `b25j` missing `N-3B`).
5. **Material Drift & Un-Rigged Controls:**
   - Cool blue-cast RLM 66 (`B > R` on `ju88-a4`, `he111-h16`), overly bright chartreuse zinc chromate floors (`c47`, `b24j`), bright cyan oxygen cubes (`typhoon-1b`, `tempest-v`), and near-black `Ju52PanelCrackle` / plastic specular overheads degrade photographic realism.
   - `control_column_bbox` is `null` on **24 of 26 aircraft** because sticks/yokes are static inside `CockpitStructure` instead of exported under `ControlColumn`.

---

## Fleet-Wide 26-Aircraft Assessment Matrix

| Aircraft | Tier | Grade | Dossier | Key Geometric / Visual Findings |
|---|---|---|---|---|
| `p51d-25` | `P0` | `D-` | [p51d-25.md](../research/cockpit-geometry-assessment/p51d-25.md) | `PILOT_DY = +0.18` pushes `lp41` windscreen `1.192 m` fwd (`13.9°` wide, `187 mm` step); `PANEL_DZ = -0.070` sinks panel behind `417 mm` cowl; `K-14A` white pad & tower; mirror at `+3.8°`; Alclad floor vs black plywood; **54 defects**. |
| `ar234-b2` | `P0` | `D-` | [ar234-b2.md](../research/cockpit-geometry-assessment/ar234-b2.md) | Solid floor & bulkhead block glazed lower nose (`-12.48°` cutoff); 6-bow/7-rail birdcage; wrong center engine panel + inverted `REVI 16 B` + missing `Lotfe 7K` & starboard engine console. |
| `bf110-g4` | `P0` | `D-` | [bf110-g4.md](../research/cockpit-geometry-assessment/bf110-g4.md) | Runtime `ExteriorStatic` cutaway fails, leaving jagged wing-root & roof crown clipping consoles; `20 cm` grey sill shelves + sea gap; `1.103 m` tunnel; missing `Abwurfwaffe` pedestal. |
| `halifax-b3` | `P0` | `D-` | [halifax-b3.md](../research/cockpit-geometry-assessment/halifax-b3.md) | Open sky beside chopped `1.11 m` roof liner; unframed `front_outer`; `22.4 cm` center ramp hiding `89..91°` glass hole; cloned Lancaster board (`AP 1719C`); **51** `skin_ex`. |
| `he111-h16` | `P0` | `D-` | [he111-h16.md](../research/cockpit-geometry-assessment/he111-h16.md) | Ju 88-cloned `0.780 m` floor panel blocks `Bugkanzel`; no `PilotHatchBrow` (`1.642 m` tunnel, `412 mm` headroom); missing `Schwenksäule` yoke + hub clock; bogus `Revi C/12D`; blacked-out compass. |
| `a20g` | `P0` | `D` | [a20g.md](../research/cockpit-geometry-assessment/a20g.md) | Un-cut `ExteriorStatic` nose clips coaming; `20–24 cm` gunwale shelves; triple-stacked header bows; **port & starboard consoles swapped backwards** (`AN 01-40AL-1`); U-yoke vs closed wheel. |
| `b24j` | `P0` | `D` | [b24j.md](../research/cockpit-geometry-assessment/b24j.md) | Clamped zig-zag floating windscreen hoops + `26 cm` center wall hiding `89..91°` unglazed slit; cloned B-17 floor U-yokes; duplicate `C-1`; **78** `skin_ex`. |
| `b26b` | `P0` | `D` | [b26b.md](../research/cockpit-geometry-assessment/b26b.md) | `+22%` oversized `2.44 m` fuselage; excludes exterior `Windscreen` giving `20 cm` slit `0.350 m` from eye (`102 mm` headroom); `1.95 m` panel blocks starboard nose passage; `29.5 cm` sight. |
| `c47` | `P0` | `D` | [c47.md](../research/cockpit-geometry-assessment/c47.md) | Undeleted `ExteriorSkin` nose dome (`+63 mm` above eye); curved unstepped greenhouse (`1.040 m` foot); mid-air dangling compass; `132 mm`-close white hose; swapped center autopilot/engine layout. |
| `fw190-d9` | `P0` | `D` | [fw190-d9.md](../research/cockpit-geometry-assessment/fw190-d9.md) | `BASE_DY = -0.22` puts bow `0.230 m` from eye; **`ReflectorPane` pokes `+62.2 mm` through `ArmourPane`**; zero lower `ArmourPane` struts; Jumo 213A dial scale mismatches (`Airspeed`/`Boost`/`Rpm`). |
| `ju88-a4` | `P0` | `D` | [ju88-a4.md](../research/cockpit-geometry-assessment/ju88-a4.md) | Flat floor-stanchion board + solid floor block beetle-eye nose instead of gull-wing `Gerätebrett`; smooth `277 mm` dome vs flat *Steilkanzel*; cloned center `Revi`; blue-cast RLM 66. |
| `lancaster-b1` | `P0` | `D` | [lancaster-b1.md](../research/cockpit-geometry-assessment/lancaster-b1.md) | **Zero front windscreen glass on `0°` boreline** above backface-culled nose ramp; `417 mm` conservatory dome; cloned 29-dial front board vs starboard Engineer panel; **34** `skin_ex`. |
| `p38j` | `P0` | `D` | [p38j.md](../research/cockpit-geometry-assessment/p38j.md) | `PILOT_EYE_GAME` sits `0.749 m` fwd of backrest and `0.312 m` behind panel (consoles behind eye); curved S-kink mullions + chin terrain gap; centered yoke vs offset starboard column. |
| `spitfire-mk14` | `P0` | `D` | [spitfire-mk14.md](../research/cockpit-geometry-assessment/spitfire-mk14.md) | `BASE_DY = +0.255` places windscreen `0.888 m` fwd (`1.060 m` foot) behind `424 mm` flat boxcar tunnel; hides both wings; wrong `Mk IID` gold-ring cylinder & un-animated controls. |
| `typhoon-1b` | `P0` | `D` | [typhoon-1b.md](../research/cockpit-geometry-assessment/typhoon-1b.md) | Low `0.450 m` sill (`210 mm` below eye) leaves upper panel in open glass beside slide tracks; inverted-taper `ArmourPane`; missing Hawker tubular arch; bezel collisions + cyan O2 cube. |
| `me262-a1a` | `P1` | `D` | [me262-a1a.md](../research/cockpit-geometry-assessment/me262-a1a.md) | Canopy `57 mm` lateral overshoot (`±0.495 vs ±0.438 m`); unstepped curved teardrop vs flat-triangular windscreen; missing center console pedestal & Revi bracket; **233 defects**. |
| `mosquito-fb6` | `P1` | `D` | [mosquito-fb6.md](../research/cockpit-geometry-assessment/mosquito-fb6.md) | 7-facet `ExteriorGlass` leaves `123 mm` step & open seams; flat-brow board vs angled V-shield; un-cut dome; missing navigator station & `T.1154`/`R.1155`; **353 defects**. |
| `bf109-k4` | `P1` | `D+` | [bf109-k4.md](../research/cockpit-geometry-assessment/bf109-k4.md) | Early multi-pane `G-6` framing instead of K-4 `Erla Haube` & `~36°` flat-bevel windscreen; `Revi 16B` glass tilted on center brow; wrong gear-lamp & `Rpm`/`Boost` dial scales. |
| `ju52-3m` | `P1` | `D+` | [ju52-3m.md](../research/cockpit-geometry-assessment/ju52-3m.md) | Detached upper gussets `62 mm` inboard in sky; dipped sill leaks sea past panel; opaque ceiling vs skylight panes; bogus 3-lamp gear box; `Fuehrerkompass` on dash top; cloned shelves. |
| `tempest-v` | `P1` | `D+` | [tempest-v.md](../research/cockpit-geometry-assessment/tempest-v.md) | Inverted-taper `ArmourPane` & wide horseshoe hoop vs Hawker V-braces & flat `0.70–0.73 m` windscreen; `29 mm` `ControlColumn` collision; missing Sabre II engine block; cyan O2 cube. |
| `b17g` | `P1` | `C-` | [b17g.md](../research/cockpit-geometry-assessment/b17g.md) | Sunken `45–130 mm` exterior/interior window sill & floating corner gussets; curved windscreen bow (`+20 cm`); too-wide vertical panel (`1.74 m` vs `~1.35 m`); cloned upper compass/overhead. |
| `b25j` | `P1` | `C-` | [b25j.md](../research/cockpit-geometry-assessment/b25j.md) | Low sunken `78 cm` sill (`18 cm` drop); thick central mullion truss blocking horizon; missing `N-3B`/`N-6A` pilot sight & overhead switch panels; flat uniform green consoles. |
| `bf109-g6` | `P1` | `C-` | [bf109-g6.md](../research/cockpit-geometry-assessment/bf109-g6.md) | Curved-over-top canopy frames vs crisp planar G-6 faceted framing + gussets; `Revi 16B` centered vs `+35 mm` starboard offset; right-edge bezel overlaps + `18 mm` sill drop. |
| `fw190-a8` | `P1` | `C-` | [fw190-a8.md](../research/cockpit-geometry-assessment/fw190-a8.md) | Generic round sight base instead of square-pedestal `Revi 16B`; `60.2 cm` bow distance too generous; thick mullions + wrong upper-coaming `SZKK 4`; mirror-symmetric side consoles. |
| `p47d-25` | `P1` | `C` | [p47d-25.md](../research/cockpit-geometry-assessment/p47d-25.md) | Excess `361 mm` bubble headroom (`Z = 1.07` vs `~0.94 m`); shallow `41.9°` windscreen (`0.791 m`); recessed glare shield; `K-14A` white pad & `70 mm` tower; 43%-wide consoles + floor gaps. |
| `spitfire-mk9` | `P3` | `A-` | [spitfire-mk9.md](../research/cockpit-geometry-assessment/spitfire-mk9.md) | **Fleet reference benchmark:** accurate proportions (`0.564 m` windscreen, `0.547 m` `Mk II*` sight, high sills); minor polish only (remove extra `GearDownRight` light, `450 mph` ASI, `+33 mm` headroom). |

---

## Requirements & Constraints

1. **Maintain Optical & Simulation Invariants:** Keep `SpitfireCockpitMotionModel.GetHeroPilotEyeDatum` as the single authoritative eye-datum source synced with `cockpit_geometry.toml` and `measure_windscreen_geometry.py`; preserve `0°` boreline over-nose clearance (`nose' <= -1.0°`) on all armoured-windscreen fighters under `ArmoredWindscreenOptics`.
2. **Engine-Free Core & Data Discipline:** Zero simulation core (`IronSkies.FlightModel`) coupling to Godot; fixed-gear indicator exclusions (`ju52-3m`) and live `ControlColumn` bindings must remain deterministic and allocation-free.
3. **Photo-Backed Authoring & Outbound Licensing (ADR-0009, ADR-0010, ADR-0015):** Work strictly from PD/CC0/permissive museum photos and manuals; keep `reference-photos/` out of git and assets; license builder/asset updates under project terms (`LICENSE-ASSETS.md`).
4. **Incremental Rework Discipline:** Fix one aircraft (or shared checker/primitive unit) per feature branch/merge, re-import (`godot --headless --path game --import`), inspect updated renders (`01-forward`, `02-panel-low`, `03-side-frame`, `04-sight-close`), and verify with `check_cockpit_geometry.py`, `measure_windscreen_geometry.py`, `cockpit_smoke_test.sh`, and `run_gates.sh --changed main`.

---

## Implementation Plan

### Wave 0 — Geometry Gate Hardening & Shared Primitives
- [x] **0.1 Harden `tools/blender/check_cockpit_geometry.py`:** Added (a) per-vertex `+Y` `sight_armour_clearance` check (`fw190-d9` `ReflectorPane` `62.20 mm` penetration), (b) multi-corner bridging-anchor check in `check_floating` (`ju52-3m` `Windscreen upper gusset L/R` `21.14 / 20.83 mm` detached corners, `typhoon-1b` `Armour mounting brace` `99.42 mm`), (c) `[skin].penetration_exceptions <= 8` hard cap (`b24j` `78 > 8`), (d) mandatory `QuarterPanes` inclusion in `[glazing].objects` when present (`p51d-25`), (e) coplanar dial `bezel_overlaps` detection (`typhoon-1b` 5 overlaps `3.33–5.53 mm`), and (f) `ControlColumn` node export warning + `--strict-controls` failure, plus all 26 aircraft in `tools/check_all_cockpits.sh`.
- [x] **0.2 Harden `tools/measure_windscreen_geometry.py`:** Added `NON_ARMORED_EYES`/`ALL_EYES` (`26` aircraft) and `--all`, level `0°` interior/exterior glazing hits (`lancaster-b1`, `ar234-b2`, `b26b`), centerline `89..91°` gap detection (`halifax-b3`, `b24j`, `b26b`, `lancaster-b1`), per-vertex `-Z` `reflector_armour_clearance_mm` (`fw190-d9` `-62.2 mm`), and `exterior_skin_blocks_level` / `intrusion_box_misses_skin_count` cutaway checks (`bf110-g4`, `ju88-a4`, `c47`, `lancaster-b1`).
- [x] **0.3 Fix shared gunsights in `tools/blender/gunsight_geometry.py` & `FighterCockpit.cs`:** Toned down `paint_no_hand_hold` (`ink=(112, 108, 100)` matte engraved rubber), added `K14A_GYRO_DRUM_SIDE = -1` + `k14a_assembly`, `ggs_mk2d_assembly`, `revi_16b_assembly`, and `n3b_optical_sight`; made `GearUp`/`GearDownLeft`/`GearDownRight` optional on fixed-gear `Fit.TanteJu` (`ju52-3m`) and generalized optional `ControlColumn`/pedal/lever/trim bindings via `UpdateMovableControls` in `FighterCockpit.cs`.

### Wave 1 — `P0` Critical Rebuilds (15 Aircraft)
- [x] **1.1 `p51d-25` (Mustang Mk IV / P-51D-25 — Hero Priority #1):** Stripped double-walled solidify inner shell from `Canopy`/`CanopyHoodGlass` (`build_p51d.py --fix-canopy-from-blend`), moved hero eye to `(0.0, 0.748, -0.46)` (`235.3 mm` headroom, `0.808 m` eye-to-windscreen, `104.7 mm` optical margin, `nose' = -6.8°`), seated `11°`-tilted panel directly behind the smooth windscreen arch with compact `~40 mm` ANA 613 glare deck, rebuilt K-14A (port matte-black gyro drum, starboard knob, off-axis selector box, dark charcoal `DCushion` + `NO HAND HOLD`), Sperry `Direction` gyro window, `Carb` over `Coolant`, `OxygenFlow`+`Oxygen` lower-right, `Hydraulic`+`SightRheostat` on center pedestal, dark matte plywood floor (`CockpitFloorPlywood`) & narrow heel tracks, slimmed consoles/placards, and added `Perspex quarter*` + `ExteriorStatic` to `cockpit_geometry.toml` (`0` defects, `0` warnings across all 8 checks & `--strict-controls`).
- [ ] **1.2 `fw190-d9`:** Fix `BASE_DY = -0.22` fore-aft datum; pull `Revi 16B` aft of `ArmourPane` (`+62.2 mm` penetration); add lower `ArmourPane` struts; fix Jumo 213A `Airspeed`/`Boost`/`Rpm` scales and cockpit-tub closure.
- [ ] **1.3 `spitfire-mk14`:** Remove `BASE_DY = +0.255` tunnel (`eye_to_windscreen_m` `0.888 m -> ~0.56 m` matching `spitfire-mk9`), widen/shape curved tub sides and lowered sills to expose wings, fit authentic Ferranti `Mk IID` gyro sight, and animate `ControlColumn`/controls.
- [ ] **1.4 `typhoon-1b`:** Raise sill above `0.450 m` (`210 mm` drop), widen/rebuild `ArmourPane` without inverted taper, add signature Hawker tubular girder arch & V-braces, fix bezel collisions and bright cyan O2 cube.
- [ ] **1.5 `p38j`:** Correct `PILOT_EYE_GAME` back into seat backrest (`panel ~0.55–0.65 m` ahead, consoles ahead of eye); replace S-kinked curved windscreen and chin gap with flat V-panels and solid coaming sill; move yoke to starboard offset column; add X-braces and orange ball levers.
- [ ] **1.6 `bf110-g4`:** Fix runtime `ExteriorStatic` wing-root/roof cutaway (`AircraftVisual.CockpitView.cs:320-322`); eliminate `20 cm` wide sill shelves & starboard sea gap; pull stepped flat windscreen closer (`1.103 m -> ~0.60–0.68 m`); add center `Abwurfwaffe` pedestal and relocate `SZKK 4`.
- [ ] **1.7 `a20g`:** Fix runtime `ExteriorStatic` nose-crown cutaway (`CockpitView.cs:348-349`); eliminate `20–24 cm` gunwale shelves and triple header bows; **swap port and starboard consoles back to match `AN 01-40AL-1`**; replace U-yoke with closed control wheel and remove bogus Revi stalk.
- [ ] **1.8 `ar234-b2`:** Cut lower fuselage floor/bulkhead open inside the glazed nose bowl (`-12.48°` cutoff removed); reduce 6-bow/7-rail birdcage density; restore narrow central flight board + angled starboard Jumo 004 engine console (`300–900 °C`, dual gas/fuel pressure); add visible `Lotfe 7K`, starboard cranked control arm, and offset `RF 2C`.
- [ ] **1.9 `lancaster-b1`:** Close front windscreen glazing cleanly across the `0°` boreline and cap forward canopy rim; trim `417 mm` conservatory roof dome; move Flight Engineer gauges onto starboard Engineer panel (`AP 2062A`); anchor overhead switch bar; eliminate all `34` `penetration_exceptions`.
- [ ] **1.10 `halifax-b3`:** Seal open-sky ceiling gaps alongside roof liner; frame `front_outer`; glaze `89..91°` center hole instead of `22.4 cm` opaque ramp; split into authentic Halifax pilot/engineer panels (`AP 1719C`); eliminate all `51` `penetration_exceptions`.
- [ ] **1.11 `b24j`:** Replace clamped zig-zag floating windscreen hoops and `26 cm` center wall with true flat-paned B-24J glazing (`89..91°` glazed); replace cloned B-17 floor U-yokes with panel-mounted closed wheels; deduplicate `C-1`; eliminate all `78` `penetration_exceptions`.
- [ ] **1.12 `b26b`:** Correct `+22%` oversized `2.44 m` fuselage envelope (`build_b26b.py`) to `~2.01 m`; include proper exterior `Windscreen` raising headroom from `102 mm` slit; narrow main panel to preserve starboard nose crawlway; adjust eye/panel/Mk VIII spacing and outboard Martin gooseneck yokes.
- [ ] **1.13 `c47`:** Extend `ExteriorSkin` nose cutout (`build_c47.py:527` + `intrusion_box` to `Y = 5.52`) to remove `+63 mm` protruding hull dome; rebuild steep stepped flat V-panes close ahead of dash; seat compass on brow; tuck overhead console/defroster duct; place Sperry A-3/C-1 autopilot top-center, remove flat desk shelves, crank yoke outboard, and mute chartreuse floor.
- [ ] **1.14 `ju88-a4`:** Tighten *Steilkanzel* into flat-faceted windscreen near panel brow (`80–110 mm` headroom); expose interior `NoseGlazing` + open nose floor well beneath arched gull-wing `Hauptgerätetafel` & `Patinkompass`; place `Stuvi 5B` on left-frame arm; de-clone dial layout, move `Lotfe` forward and `FuG 10` to `Spant 8b`, fix RLM 66 blue cast & Junkers yoke.
- [ ] **1.15 `he111-h16`:** Narrow `1.92 m` barrel (`~1.56–1.66 m`); add stepped `PilotHatchBrow` close ahead of pilot (`1.642 m -> ~0.40 m`); replace Ju 88 floor monolith with cantilevered port `Führergerätetafel` (`Teil 9A` Abb. 10) + starboard `Motorengerätetafel` (`ref_dl_he111_panel_13`); expose glazed `Bugkanzel` + `Lotfe 7C` + `Kugellafette`; remove bogus `Revi C/12D`; add Heinkel throw-over `Schwenksäule` with `Bo-Uk 1` clock; fix compass occlusion and RLM 66 blue cast.

### Wave 2 — `P1` High-Impact Rework (5 `D` / `D+` Aircraft)
- [ ] **2.1 `me262-a1a`:** Eliminate canopy `57 mm` lateral overshoot and all `233` baseline defects; step into flat-triangular Me 262 windscreen; add center throttle/console pedestal and Revi bracket; widen yoke grip (`146°`).
- [ ] **2.2 `mosquito-fb6`:** Replace 7-facet `ExteriorGlass` arc and eliminate all `353` baseline defects; build angled V-panel + flat glare-shield brow; open navigator rear station with `T.1154`/`R.1155` radios; align quadrant & starboard console.
- [ ] **2.3 `bf109-k4`:** Replace early `G-6` multi-pane framing with late-war `Erla Haube` + steep `~36°` bevel windscreen; fix tilted center `Revi 16B`; fix gear-lamp & `Rpm`/`Boost` dial scales.
- [ ] **2.4 `ju52-3m`:** Anchor `Windscreen upper gusset L/R` to A-pillar (`62 mm` sky gap); raise side-window sill and extend panel shoulder to close ocean gap; cut glazed overhead skylight panes and remove hanging switch brick; remove bogus 3-lamp gear box; move `Fuehrerkompass` below port panel; adopt Fig. 22 panel, `220°` horn yoke, and starboard plumbing bay.
- [ ] **2.5 `tempest-v`:** Fix inverted-taper `ArmourPane`, pull windscreen closer (`0.822 -> ~0.70–0.73 m`) with Hawker V-braces, resolve `29 mm` `ControlColumn` collision, add Sabre II `FuelPress`/`Rpm` engine grouping, and replace cyan O2 box.

### Wave 3 — `P1` Focused Refinements (5 `C-` / `C` Aircraft)
- [ ] **3.1 `b17g`:** Raise sunken `45–130 mm` sills and attach corner gussets; straighten curved windscreen bow; narrow over-wide `1.74 m` vertical panel toward `~1.35 m`; refine upper compass/overhead housing.
- [ ] **3.2 `b25j`:** Raise sunken `78 cm` sill; slim center mullion truss blocking horizon; add `N-3B`/`N-6A` pilot sight & overhead switch panels; enrich flat green consoles & floor textures.
- [ ] **3.3 `bf109-g6`:** Crisp planar G-6 canopy facets + corner gussets; offset `Revi 16B` `+35 mm` starboard per historical mount; resolve right-edge bezel overlaps & `18 mm` sill drop.
- [ ] **3.4 `fw190-a8`:** Replace generic round sight base with authentic square-pedestal `Revi 16B`, tighten windscreen bow distance, refine mullions & `SZKK 4`, and de-mirror side consoles.
- [ ] **3.5 `p47d-25`:** Lower oversized `361 mm` bubble canopy dome (`~190–230 mm`); steepen `41.9°` windscreen closer to panel brow; refine `K-14A` pad/pedestal & narrower side consoles (`< 35%` tub width); seal floor gaps.

### Wave 4 — `P3` Reference Polish & Fleet Verification
- [ ] **4.1 `spitfire-mk9`:** Minor polish (`GearDownRight` lamp check vs Mk IX panel, `450 mph` ASI mark tuning, optional `+33 mm` headroom check, and separate `Coolant`/`OilTemp` `Bezel.008`/`Bezel.009` `5.04 mm` collar overlap in `build_spitfire_cockpit.py:537` so the temporary `bezel_overlap_mm = 5.5` override in `art/aircraft/spitfire-mk9/cockpit_geometry.toml` can be removed) while preserving `A-` reference proportions.
- [ ] **4.2 Fleet-Wide Verification Sweep:** Re-capture all 4 views across all 26 aircraft, run hardened `check_cockpit_geometry.py`, `measure_windscreen_geometry.py`, `cockpit_smoke_test.sh`, and `tools/run_gates.sh --changed main`, achieving zero `P0`/`P1` defects and zero abused `penetration_exceptions`.

---

## Acceptance & Verification

- Every aircraft in Waves 1–4 must pass hardened `tools/blender/check_cockpit_geometry.py` with **0 baseline defects**, **zero sight-through-armour penetrations**, and **`<= 8` justified `penetration_exceptions`** (`QuarterPanes` included in `[glazing].objects` where present).
- Every gun-armed fighter/attacker must pass `tools/measure_windscreen_geometry.py` (`nose' <= -1.0°`, non-null `0°` windscreen hit, clean `ArmoredWindscreenView` A/B captures).
- Multi-crew bombers and transports must exhibit clean forward visibility free of un-cut `ExteriorSkin` / `ExteriorStatic` clips (`bf110-g4`, `a20g`, `c47`, `ar234-b2`, `lancaster-b1`, `halifax-b3`, `b24j`).
- Visual sign-off requires reimported (`godot --headless --path game --import`) multi-angle captures (`01-forward`, `02-panel-low`, `03-side-frame`, `04-sight-close`) compared directly against the real cockpit photographs in `reference-photos/cockpit-research/`.

## Remaining Work

All Wave 1–4 aircraft rebuilds (`[ ]`) above.

## Changelog

- **2026-12-18 (Wave 1.1 — `p51d-25`):** Stripped double-walled solidify inner shells from `Canopy` (`364` faces) and `CanopyHoodGlass` (`1,110` faces) via `build_p51d.py --fix-canopy-from-blend` + `build_lods.py` (restoring `canopy_tree.inside(eye) == True` ray parity while keeping 4K airframe UVs); moved pilot eye to `(0.0, 0.748, -0.46)` (`235.3 mm` headroom, `0.808 m` eye-to-windscreen, `104.7 mm` optical margin, `W 0°/W -2° = 1.000`, `nose' = -6.8°`); rebuilt `build_p51d_cockpit.py` with flush `11°`-tilted dash (`59` audited cards, `0` problems), K-14A on peaked glare deck (port matte-black gyro drum, starboard knob, off-axis `Sight` switch box), Sperry `Direction` window, `Carb` above `Coolant`, `OxygenFlow`+`Oxygen` lower-right, `Hydraulic`+`SightRheostat` on center pedestal, `CockpitFloorPlywood` dark floor & narrow heel rails, slimmed consoles/placards, and updated `art/aircraft/p51d-25/cockpit_geometry.toml` + `FighterCockpit.cs` (`0` defects, `0` warnings under `check_cockpit_geometry.py --strict-controls` and `measure_windscreen_geometry.py --check`, visually verified in 4-view + chase Godot captures).
- **2026-12-18 (Wave 0):** Hardened `tools/cockpit_geometry/checks.py` (`sight_armour_clearance`, bridging-anchor extremity checks, `<= 8` `penetration_exceptions` cap, `QuarterPanes` requirement, `bezel_overlaps`, `ControlColumn` warning/`--strict-controls`) and `tools/measure_windscreen_geometry.py` (`--all` 26 aircraft, 0° interior/exterior ray hits, centerline 89..91° gap, `reflector_armour_clearance_mm`, cutaway/intrusion bounds); updated `tools/blender/gunsight_geometry.py` (`paint_no_hand_hold`, `k14a_assembly`, `ggs_mk2d_assembly`, `revi_16b_assembly`, `n3b_optical_sight`) and `game/scripts/FighterCockpit.cs` (optional fixed-gear lamps on `Fit.TanteJu`, fleet-wide optional `ControlColumn`/control bindings). Verified `spitfire-mk9` passes `check_cockpit_geometry.py` (`0` defects, `0` warnings with consolidated `Mirror*` and temporary `bezel_overlap_mm = 5.5` baseline) while catching `fw190-d9` (`62.20 mm` sight penetration), `p51d-25` (missing `QuarterPanes`), `b24j` (`78 > 8` exceptions), `ju52-3m` (`21.14 / 20.83 mm` detached gussets), `typhoon-1b` (`5` dial bezel overlaps `3.33–5.53 mm`), and `measure_windscreen_geometry.py --all` catches `lancaster-b1`, `halifax-b3`, `b24j`, `b26b`, `c47`, `ar234-b2`, `bf110-g4`, `ju88-a4`, `fw190-d9`.
- **2026-12-18:** Initial proposed spec authored from the 26-aircraft cockpit visual and 3D geometry assessment ([cockpit-geometry-assessment/README.md](../research/cockpit-geometry-assessment/README.md)).
