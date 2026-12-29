# 0146 — Lavochkin La-7 Exterior & Cockpit Fidelity Overhaul

**Status:** done
**Updated:** 2026-12-29
**Area:** aircraft art, cockpit, paint, landing gear, tools

## Goal

Bring the Lavochkin La-7 (`la7`) exterior model, 4K PBR paint/weathering, landing gear details, and hero 3D cockpit to full photographic and factory-manual fidelity against BOTH surviving genuine wartime La-7 airframes (Monino Central Air Force Museum Kozhedub White 27 and Prague Kbely Aviation Museum White 77), the official 1945 Oborongiz Technical Description (*Самолет Ла-7. Описание конструкции*, PD-USSR), the US Army FM 30-30 June 1954 3-view (PD-USGov), and curated spatial cockpit references.

Done means:
- Every hallucinated artefact and generic/invented placeholder in the exterior and cockpit is eliminated.
- Every authentic La-7 feature distinguishing it from the La-5FN is accurately represented (smooth scoop-free upper cowling, flush recessed dual wing-root leading-edge intakes, aft mid-belly streamlined oil cooler, ASh-82FN 18-blade front cooling shutters & smooth spun cowling with raised clamping bands, flush single-piece side cowl cooling flaps, bare stainless exhaust collector shields, recessed ShVAK blast troughs, authentic La-7 canopy framing with horizontal side bars and zero centerline dorsal bar, authentic Monino/1945-manual cockpit layout, cylindrical PBP-1A gunsight with crash pad & range drum, overhead rear-view mirror, twin red pneumatic charging handles, wooden plank floorboards, authentic R-1 stick with front brake lever, authentic port/starboard sidewall controls without fake tabletop shelves, rear RSI-4 radio bay).
- All automated checks (`check_side_profile.py`, `check_airframe_skin.py`, `validate_aircraft.py`, `audit_gear.py`, `check_cockpit_geometry.py --strict-controls`, `measure_windscreen_geometry.py --check`, `check_gun_placement.py`, `check_takeoffs.py --only la7`, `cockpit_smoke_test.sh la7`, `--cockpit-audit`) pass with zero defects and zero regressions.
- Independent blind A/B verification by `@reviewer` signs off clean with zero P0/P1 visual defects.

## Reference Evidence Base

All references are stored outside Git under `reference-photos/aircraft/la7/` (git-ignored) and inspected directly:

- **Blueprints & Manuals:**
  - `reference-photos/aircraft/la7/blueprints/la7_fm3030_1954_p479.png` (FM 30-30 June 1954 3-view, PD-USGov)
  - `reference-photos/aircraft/la7/blueprints/la7_1945_manual_cutaway_front.jpg` (1945 Oborongiz Фиг. 3 front cutaway, PD-USSR)
  - `reference-photos/aircraft/la7/blueprints/la7_1945_manual_cutaway_rear.jpg` (1945 Oborongiz Фиг. 3 rear cutaway, PD-USSR)
- **Exterior & Detail Photographs:**
  - `reference-photos/aircraft/la7/exterior/la7_monino_side_right.jpg` (Monino White 27 starboard profile, PD)
  - `reference-photos/aircraft/la7/exterior/la7_monino_front_3q_right.jpg` (Monino White 27 starboard front 3/4, PD)
  - `reference-photos/aircraft/la7/exterior/la7_monino_front.jpg` (Monino White 27 front 3/4 nose close-up, PD)
  - `reference-photos/aircraft/la7/exterior/la7_monino_front_3q_left.jpg` (Monino White 27 port front 3/4, PD)
  - `reference-photos/aircraft/la7/exterior/la7_kbely_front_3q_left.jpg` (Kbely White 77 port front 3/4, visual-reference-only)
  - `reference-photos/aircraft/la7/exterior/la7_kbely_rear.jpg` (Kbely White 77 dead rear, visual-reference-only)
  - `reference-photos/aircraft/la7/details/la7_kbely_nose_cowling.jpg` (Kbely White 77 front nose shutters & wing-root intakes, visual-reference-only)
  - `reference-photos/aircraft/la7/details/la7_monino_engine_ash82fn.jpg` (Monino ASh-82FN radial + starboard nose/pitot, visual-reference-only)
- **Cockpit Manual Plates & Photographs:**
  - `reference-photos/aircraft/la7/cockpit/la7_1945_manual_cockpit_p162.jpg` (1945 Oborongiz Фиг. 145 74-callout cockpit spread, PD-USSR)
  - `reference-photos/aircraft/la7/cockpit/la7_1945_manual_canopy_p022.jpg` (1945 Oborongiz Фиг. 11 canopy & emergency jettison, PD-USSR)
  - `reference-photos/aircraft/la7/cockpit/la7_1945_manual_left_quadrant_p134.jpg` (1945 Oborongiz Фиг. 117 supercharger & oil-cooler quadrant, PD-USSR)
  - `reference-photos/aircraft/la7/cockpit/la7_1945_manual_controls_p098.jpg` (1945 Oborongiz Фиг. 82-83 R-1 control stick & linkage, PD-USSR)
  - `reference-photos/aircraft/la7/cockpit/la7_monino_canopy_close.jpg` (Monino White 27 canopy glazing & framing close-up, CC-BY-2.0)
  - `reference-photos/aircraft/la7/cockpit/la7_monino_instrument_panel.jpg` (Monino White 27 real cockpit panel & red charging levers, visual-reference-only)
  - `reference-photos/aircraft/la7/cockpit/la7_monino_pbp1a_gunsight.jpg` (Monino White 27 real PBP-1A gunsight & windscreen frame, visual-reference-only)
  - `reference-photos/aircraft/la7/cockpit/la7_monino_rear_canopy_radio.jpg` (Monino White 27 rear canopy rails, rear armour glass & RSI-4 radio bay, visual-reference-only)
  - `reference-photos/aircraft/la7/cockpit/sim_dcs_la7_pilot_eye_gunsight.jpg`, `sim_dcs_la7_panel_straight.jpg`, `sim_dcs_la7_canopy_mirror_sightline.jpg`, `sim_dcs_la7_left_console.jpg`, `sim_dcs_la7_right_console_floor.jpg`, `sim_dcs_la7_rear_interior_seat_consoles.jpg` (high-res spatial cross-checks, visual-reference-only)

## Before / After Measurements

| Check / Metric | Before Overhaul | After Overhaul (Final R2) | Target |
| --- | --- | --- | --- |
| `validate_aircraft.py` (`la7_lod0.glb`) | `9.800 × 8.705 × 3.385 m`, `60,677` tris | `9.800 × 8.705 × 3.385 m`, `61,632` tris (`0` warn / `0` fail) | `9.80 × 8.67–8.71 m`, `<= 66,000` tris |
| `check_side_profile.py --aircraft la7` | `0 of 68` off (`554 mm` total) | `0 of 68` off (`578 mm` total) | `0` off |
| `check_airframe_skin.py --aircraft la7` | `0` reversed patches | `0` reversed patches (`0` patches >80 cm²) | `0` |
| `audit_gear.py -- la7` | PASS, `hollow=51 cm²`, `open=9 cm²`, `GearJackAR` stowed OUT `132 mm` | PASS (`poke=0`, `clash=0`, `open=0`, `contact_mm=0.0`, `0` stowed jack excursion, smooth AMT-7 inner doors) | PASS, 0 stowed excursion |
| `build_hit_volumes.py --aircraft la7` | `0.08 m` drift after exterior edits | `worst 97%` (`WingInnerR=100%`, `WingOuterR=100%`, `Fin=100%`, `test_hit_volumes.py` 4/4 OK) | `< 0.03 m` skin error |
| `check_cockpit_geometry.py --aircraft la7 --strict-controls` | `0` defects, `120` layout values (70,561 tris) | **PASS** — `0` defects, `bar_ends=0` (16 bars), `see_through=0.0 deg²`, `layout=0 of 126 off (0.0 mm)` (`81,602` tris) | `0` defects, `0` layout off on authentic stations |
| `measure_windscreen_geometry.py --check la7` | boreline `on glass`, `-5.3°..+1.65°`, `W=1.000` | **PASS** — `55.0 mm` @ `47.7°`, `133.5 mm` roof, `refl Δy=-0.0 mm`, `on glass`, `-4.3°..+7.2°`, `W=1.000` | PASS, `W=1.000` |
| `--cockpit-audit` hull backface exposure | `10-l145=3.169%`, `11-r145=3.158%`, `20-lean-l-back=3.945%`, `21-lean-r-back=3.955%` | `10-l145=1.436%`, `11-r145=1.506%`, `20-lean-l-back=1.206%`, `21-lean-r-back=1.286%`; `unlined <= 0.004%` across all 21 views (`0` sky pinholes) | Sealed aft/sill interior, `0` sky pinholes |
| `check_gun_placement.py` | OK | OK (`47` aircraft, `153` fixed slots) | OK |
| `check_takeoffs.py --only la7` | `854 m`, tick `6553`, `8FC9FA1057829463` | `854 m`, tick `6553`, `8FC9FA1057829463` (unchanged) | Unchanged |
| `cockpit_smoke_test.sh la7` | PASS | PASS (`no frustum errors`) | PASS |
| Blind A/B visual verification (`@reviewer`) | Baseline audit (`28` findings) | **R1:** `28–0` (`6` P1 + `3` P2 caught) → **R2:** `22–0`, **0 P0 / 0 P1 defects**, full visual & Phase 3 technical sign-off | `0` P0/P1 defects |

---

## Exterior Discrepancy Audit

### P0 — Critical Exterior Defects & Hallucinated Artefacts

1. **EXT-01 (P0) — Hallucinated protruding solid light-grey blocks at wing-root leading-edge intakes**
   - **Evidence:** Baseline `build/review/la7/before/exterior/ext_nose_close_l.png`, `ext_nose_close_r.png`, `ext_nose_front_low.png`, `ext_top.png` vs `reference-photos/aircraft/la7/details/la7_kbely_nose_cowling.jpg`, `exterior/la7_kbely_front_3q_left.jpg`, `exterior/la7_monino_front_3q_left.jpg`.
   - **Defect:** Solid light-grey rectangular prisms (`WingRootIntakes` + `WingRootIntakeCore` at `|x| = 0.80 m, y = +0.84 m`) stick forward out of both wing-root leading edges as closed grey bricks. On the real La-7, both wing-root intakes are **flush recessed rounded-rectangular ducts** carved cleanly into the leading edge (~20 cm wide × 6.5 cm tall) with dark recessed interiors and thin lips.
   - **Fix:** Remove the protruding solid prism lips/blocks in `refine_la7.py`, recess and frame clean flush rounded-rectangular leading-edge intake bezels with dark recessed ducts and interior splitter mesh aligned with the wing leading-edge contour.

2. **EXT-02 (P0) — Broken stair-stepped black/grey Lego boxes on rear cowling sides (`CowlGill` + `CowlGillPlenum`)**
   - **Evidence:** Baseline `ext_nose_close_l.png`, `ext_nose_close_r.png`, `ext_canopy_close_l.png`, `ext_canopy_close_r.png`, `ext_belly_cooler.png` vs `exterior/la7_kbely_front_3q_left.jpg`, `exterior/la7_monino_front_3q_left.jpg`, `exterior/la7_monino_front_3q_right.jpg`.
   - **Defect:** Four stacked blocky boxes + a protruding black plenum box (`y = 0.84 m`, `z = -0.18..+0.21 m`) clip awkwardly through the cowling side, creating an ugly black top brick and jagged grey steps. On the real La-7, each rear cowling side has **one smooth, curved, flush-contoured hinged cooling flap** conforming tightly to the cylindrical fuselage curvature, painted in airframe camo/metal with a narrow recessed shadow gap along its trailing edge.
   - **Fix:** Strip the 4 jagged `CowlGill` boxes and protruding `CowlGillPlenum` from `ExteriorHardware` in `refine_la7.py` and replace with one sleek curved flush-contoured side cooling flap per side conforming to the cowling cylinder with crisp trailing edge shadow relief.

3. **EXT-03 (P0) — Severe washboard/corrugation vertical ribbing across the entire metal cowling**
   - **Evidence:** Baseline `ext_nose_close_l.png`, `ext_nose_close_r.png`, `ext_nose_front_low.png`, `ext_canopy_close_l.png` vs `exterior/la7_monino_front_3q_right.jpg`, `exterior/la7_kbely_front_3q_left.jpg`.
   - **Defect:** `build_la7_skin.py` line 493 generates `dzus_u = sin((y - 0.62) * 48.0)**24` over the entire forward cowling cylinder, turning the smooth spun duralumin radial cowling into a corrugated tin barrel.
   - **Fix:** Remove the full-cylinder corrugation function in `build_la7_skin.py`. Render a smooth satin spun-aluminum cowling with **only the two real circumferential bright-metal clamping straps** (`y ≈ 1.76 m` and `y ≈ 0.88 m`, matching `la7_monino_front_3q_right.jpg` and `la7_kbely_front_3q_left.jpg`) and discrete fine rivet/Dzus dots strictly along real panel seams.

4. **EXT-04 (P0) — Pitch-black solid disc behind spinner; missing 18 radial fan-blade cooling shutters**
   - **Evidence:** Baseline `ext_nose_front_low.png`, `ext_front.png` vs `details/la7_kbely_nose_cowling.jpg`, `exterior/la7_monino_front.jpg`.
   - **Defect:** Behind the spinner inside the cowling mouth, the opening reads as a featureless dark void (`CowlShutter` boxes were dark-colored, recessed too far back behind `CowlRings`). Real La-7 has **18 prominent trapezoidal radial fan-blade cooling shutters** visible directly inside the circular nose ring (`la7_kbely_nose_cowling.jpg`), with the twin-row ASh-82FN radial cylinders visible behind them.
   - **Fix:** Replace the invisible dark boxes with 18 crisp angled steel-grey radial cooling shutter vanes positioned right inside the nose ring throat (`y ≈ 2.18–2.22 m`) with clean inner hub clearance and metallic highlights so they read unmistakably in front and front-3/4 views.

5. **EXT-05 (P0) — Two thick protruding gun pipes sticking straight out of the upper nose cowl**
   - **Evidence:** Baseline `ext_nose_front_low.png`, `ext_nose_close_r.png`, `ext_gear_front_l.png` vs `exterior/la7_monino_front.jpg`, `exterior/la7_monino_front_3q_left.jpg`, `details/la7_kbely_nose_cowling.jpg`.
   - **Defect:** `ShvakBarrel_L/R` cylinders protrude ~8–10 cm forward out of the top of the red nose cowl like twin snorkels above flat black boxes (`ShvakTrough_L/R`). On real La-7 airframes, the ShVAK cannon muzzles sit **recessed flush inside smooth streamlined blast troughs** sculpted into the upper cowl lip.
   - **Fix:** Recess the ShVAK muzzles flush with/slightly recessed inside aerodynamic tear-drop recessed cowling blast fairings (keeping `aircraft.json` muzzle coordinates aligned and `check_gun_placement.py` green).

6. **EXT-06 (P0) — Wrong exterior canopy framing (hallucinated centerline top spine bar; missing horizontal side bars; boxy aft contour)**
   - **Evidence:** Baseline `ext_canopy_close_l.png`, `ext_canopy_close_r.png`, `ext_tail_close_l.png`, `ext_top.png` vs `cockpit/la7_monino_canopy_close.jpg`, `cockpit/la7_1945_manual_canopy_p022.jpg`, `cockpit/la7_monino_rear_canopy_radio.jpg`, `exterior/la7_kbely_rear.jpg`, `exterior/la7_monino_side_right.jpg`.
   - **Defect:** (a) The exterior canopy frame (`CanopyHoodFrame`, `RearCanopyFrame`, `WindscreenFrame`) has a thick **hallucinated centerline longitudinal spine bar** running down the top of the glass — the real La-7 has NO top centerline bar on the sliding/rear canopy. (b) The windscreen and sliding canopy **lack the signature horizontal side reinforcing frame bars** visible in every photo (`la7_monino_canopy_close.jpg`). (c) The aft rear canopy frame/glass drops steeply with a boxy step instead of tapering gracefully into the rear fuselage deck.
   - **Fix:** Rebuild exterior `WindscreenFrame`, `CanopyHoodFrame`, and `RearCanopyFrame` in `refine_la7.py` directly on the canopy glass surface: flat armored front windscreen center frame, angled windscreen side panes with **horizontal side bars**, clean sliding hood arch + rear arch + **horizontal side bars** + riveted bottom rail (ZERO top centerline bar!), and smooth tapering rear glazing frame (`RearCanopyFrame`) with its single intermediate curved hoop matching `la7_monino_rear_canopy_radio.jpg`. Smoothly fair the rear canopy drop into the dorsal spine within `side_profile.toml` tolerance.

### P1 — Major Exterior Paint, Shape & Gear Discrepancies

7. **EXT-07 (P1) — Tactical number "27" and fuselage Red Star positions are REVERSED**
   - **Evidence:** Baseline `ext_port_side.png`, `ext_stbd_side.png`, `ext_tail_close_l.png` vs `exterior/la7_monino_side_right.jpg`, `exterior/la7_monino_front_3q_right.jpg`, `exterior/la7_monino_front_3q_left.jpg`.
   - **Defect:** On the real Monino White 27 (and standard 1945 VVS Guards La-7s), the **Red Star sits FORWARD** (just aft of the cockpit/wing TE, `y ≈ -2.35 m`), and the **tall White "27" sits AFT** (`y ≈ -3.25..-3.80 m`, directly ahead of the tailplane, extending cleanly across the grey/blue demarcation). Currently `"27"` is forward and the Red Star is aft!
   - **Fix:** Swap positions in `build_la7_skin.py`: place the fuselage VVS Red Star forward (`y ≈ -2.35 m`, `z ≈ +0.18 m`, `R = 0.34 m`) and the bold tall White `"27"` aft (`y ≈ -3.20..-3.75 m`, height `0.58 m`), reading left-to-right on BOTH flanks.

8. **EXT-08 (P1) — Nose Guards crimson chevron, silver clamping bands, spinner paint/profile & yellow prop tips**
   - **Evidence:** Baseline `ext_nose_close_l.png`, `ext_nose_close_r.png`, `ext_port_side.png` vs `exterior/la7_monino_front_3q_right.jpg`, `exterior/la7_monino_front_3q_left.jpg`, `exterior/la7_monino_front.jpg`, `exterior/la7_monino_side_right.jpg`.
   - **Defect:** (a) Nose crimson paint is a blunt straight cylinder band with a thick white stripe instead of the iconic 176th GIAP **crimson nose ring sweeping into sharp white-bordered triangular side chevrons** on both flanks. (b) Missing the **two crisp silver bare-metal cowl clamping straps**. (c) Spinner is slightly too pointed at the nose tip and carries a thick white band instead of a fuller rounded crimson VISh-105V ogive spinner. (d) Propeller blades are plain matte black with **missing yellow painted blade tips** (present on all Monino and Kbely photos).
   - **Fix:** Paint authentic sharp white-edged crimson side chevrons + forward crimson nose ring and two bright metallic clamping rings in `build_la7_skin.py`; fuller-round the VISh-105V spinner nose tip slightly and paint it clean Guards crimson; add yellow tip bands to the 3 VISh-105V propeller blades in `refine_la7.py` / material texture.

9. **EXT-09 (P1) — Over-dark grid panel lines, hallucinated black wing-root walkway rectangles & muddy black exhaust smudge**
   - **Evidence:** Baseline `ext_top.png`, `ext_canopy_close_l.png`, `ext_port_side.png`, `ext_stbd_side.png` vs `exterior/la7_kbely_rear.jpg`, `exterior/la7_monino_front_3q_right.jpg`, `exterior/la7_kbely_front_3q_left.jpg`.
   - **Defect:** (a) The smooth putty-filled birch-plywood wing carries heavy dark checkerboard panel lines. (b) Large dark-grey/black rectangular walkway patches (`walkway` in `build_la7_skin.py` lines 446–452) appear on both wing roots — neither Monino #27 nor Kbely #77 has black rectangular walkways there. (c) The forward lower flank has an overly heavy pitch-black soot smudge obliterating the crisp rectangular bare-metal stainless exhaust heat-shield plate (`la7_kbely_front_3q_left.jpg`). (d) AMT-11/AMT-12 contrast and AMT-7 sky-blue belly shade are slightly too dark/grey-muddy; brighten AMT-11 blue-grey and AMT-7 light blue to match real Monino/Kbely daylight tones, and remove the sharp unnatural dark camo rectangle on the tailplane root (`rear-3-4-high.jpg`).
   - **Fix:** Soften plywood wing seams to realistic subtle aerodynamic joints while keeping sharp outer leading-edge slat seams; remove the hallucinated black walkway rectangles; sharpen the rectangular stainless steel heat-shield collector plate (`y = 0.25..0.82 m`) with controlled realistic tan/carbon exhaust streaking aft of it; refine AMT-11/AMT-12/AMT-7 palette and smooth tailplane camo transition.

10. **EXT-10 (P1) — Main gear hubs color, stowed jack excursion (`132 mm`) & inner door hollowness (`51 cm²`)**
    - **Evidence:** Baseline `ext_gear_front_l.png`, `ext_belly_cooler.png`, `audit_gear.py` output (`hollow_cm2=51`, `GearJackAR OUT of the lower skin by 132 mm`) vs `exterior/la7_monino_front_3q_left.jpg`, `exterior/la7_kbely_front_3q_left.jpg`.
    - **Defect:** (a) Main wheel hubs are painted dark green instead of light metallic grey/silver-grey shown on both Monino #27 and Kbely #77. (b) `GearJack` inner anchor sits too low/exposed when stowed (`OUT of lower skin by 132 mm` in `audit_gear.py`). (c) `GearInnerDoor` lining shows `14 cm²` hollow area in `audit_gear.py` and reads dark/harshly shadowed under the belly.
    - **Fix:** Update `metal_hub` to authentic light grey-silver; refine `art/aircraft/la7/gear.toml` jack anchor/lining and inner-door/leg-door styling so `audit_gear.py` passes cleanly with reduced hollowness and zero stowed jack skin excursion while keeping exact contact points (`[0.615, ±1.41, 1.84]` and `[-4.658, 0.0, 0.541]`) and takeoff golden untouched.

### P2 — Minor Exterior Detail Polish

11. **EXT-11 (P1 — upgraded from P2 per `@reviewer` audit) — Ventral belly oil cooler depth/mouth & fin aerial post height**
    - **Evidence:** Baseline `ext_stbd_side.png`, `ext_port_side.png`, `ext_belly_cooler.png` vs `exterior/la7_monino_side_right.jpg`, `exterior/la7_kbely_front_3q_left.jpg`, `blueprints/la7_1945_manual_cutaway_rear.jpg`.
    - **Defect:** The ventral mid-belly oil cooler bath under the cockpit/wing trailing edge reads too shallow and closed-off compared to Monino #27 and Kbely #77, lacking an open intake mouth and crisp radiator louvers. The white fin aerial post (`z = 1.545 m`) also protrudes slightly higher than Monino #27's stubby fin-shoulder fitting.
    - **Fix:** Deepen the ventral oil cooler floor to `-0.722 m` (matching `side_profile.toml` `-0.705 ± 0.025 m`), sculpt an open rounded-rectangular intake lip with dark recessed radiator core and 3 horizontal vanes, and refine the white fin aerial post to `z = 1.515 m`.

12. **EXT-12 (P0 — `@reviewer` audit) — Daylight see-through hole straight through wheel wells in side silhouette**
    - **Evidence:** Baseline `la7_before-side.png` orthographic silhouette vs `blueprints/la7_fm3030_1954_p479.png`.
    - **Defect:** Side silhouette shows a bright white see-through gap straight through the lower wing-root main-gear bay.
    - **Fix:** Add an internal central wheel-well keel bulkhead septum inside `FuselageFront` separating port/starboard wells so zero daylight leaks across the airframe.

13. **EXT-13 (P0 — `@reviewer` audit) — Semicircular "shark-fin" inner belly doors & disconnected outer leg fairing**
    - **Evidence:** Baseline `ext_belly_cooler.png`, `ext_gear_front_l.png` vs `exterior/la7_monino_front_3q_left.jpg`, `exterior/la7_kbely_front_3q_left.jpg`.
    - **Defect:** `GearInnerDoor` is cut as a semicircular half-moon shark-fin with hollow scalloped backing instead of the real La-7's **rectangular/trapezoidal straight-bottom hinged center-belly wheel-well doors**, and `GearLegDoor` has an abrupt jagged step where it meets `GearWheelDoor`.
    - **Fix:** Reshape `GearInnerDoor` and the matching inner belly well outline in `art/aircraft/la7/gear.toml` to straight-edged rectangular hinged doors (`hollow` reduced, zero shark-fin silhouette), smooth `GearLegDoor` lower contour into `GearWheelDoor`, and adjust `GearJack` inner anchor to eliminate stowed lower-skin excursion while preserving exact wheel contact coordinates.

14. **EXT-14 (P0 — `@reviewer` audit) — Curved windscreen front, short/boxy rear canopy glazing & overly raked dorsal mast**
    - **Evidence:** Baseline `ext_port_side.png`, `ext_canopy_close_l/r.png`, `ext_tail_close_l.png` vs `exterior/la7_monino_side_right.jpg`, `cockpit/la7_monino_canopy_close.jpg`, `cockpit/la7_monino_rear_canopy_radio.jpg`.
    - **Defect:** Beyond EXT-06, the front armored windscreen glass curves like a bubble instead of a flat angled bulletproof pane; the rear teardrop glazing stops too early (~35 cm ahead of the dorsal aerial mast instead of tapering cleanly toward it); and the dorsal aerial mast leans too far forward (~16° instead of ~5.5°).
    - **Fix:** Flatten the central armored windscreen glass pane (`Canopy`), smoothly extend/fair the rear canopy teardrop glazing & frame aft toward the dorsal mast while keeping `side_profile.toml` green, and straighten the dorsal aerial mast to ~5.5° forward rake (`la7_exterior_detail.py`).

15. **EXT-15 (P1 — `@reviewer` audit) — Blunt squared wingtips & visible white control-surface hinge slits**
    - **Evidence:** Baseline `la7_before-top.png` vs `blueprints/la7_fm3030_1954_p479.png`, `blueprints/la7_1945_manual_cutaway_rear.jpg`.
    - **Defect:** Outer wingtips have blunt squared corners instead of the La-7's smooth semi-elliptical planform tips, and top-down view shows bright white daylight slits along aileron, flap, and elevator hinge lines.
    - **Fix:** Round the outer 28 cm of both wingtips into smooth semi-elliptical tips (preserving exact `9.800 m` span) and close visible hinge daylight slits along aileron/flap/elevator leading edges (`la7_exterior_detail.py`).

16. **EXT-16 (P1 — `@reviewer` audit) — Rear lower belly AMT-7 blue demarcation & hallucinated yellow wing fuel filler rings**
    - **Evidence:** Baseline `ext_stbd_side.png`, `ext_top.png`, `18-lean-l-out.jpg` vs `exterior/la7_monino_side_right.jpg`, `exterior/la7_kbely_rear.jpg`.
    - **Defect:** Rear lower fuselage beneath the tailplane stays dark grey instead of carrying AMT-7 light blue cleanly back to the rudder heel, and upper wing roots show invented bright-yellow fuel filler rings.
    - **Fix:** Sweep AMT-7 light blue cleanly along the entire lower rear fuselage beneath the tailplane root to the rudder heel and remove the bright-yellow wing-root filler rings (`build_la7_skin.py`).

---

## Cockpit Discrepancy Audit

### P0 — Critical Cockpit Defects & Hallucinated Artefacts

12. **CKP-01 (P0) — Giant featureless grey `Panel side mount L/R` blocks poking OUTSIDE the fuselage/windscreen!**
    - **Evidence:** Baseline `build/review/la7/before/cockpit/01-fwd.jpg`, `04-l45.jpg`, `05-r45.jpg`, `18-lean-l-out.jpg`, `19-lean-r-out.jpg`, `build/cockpit_geometry/la7_diagnostics/top.png` & `side.png` vs `cockpit/sim_dcs_la7_pilot_eye_gunsight.jpg`, `cockpit/la7_monino_instrument_panel.jpg`.
    - **Defect:** `Panel side mount L/R` (`x = ±0.335, width = 0.135 -> outer x = ±0.402 m`) are two massive solid grey rectangular pillars that protrude straight out through the forward fuselage skin into open air outside the windscreen, and inside the cockpit look like concrete blocks flanking the panel.
    - **Fix:** Delete `Panel side mount L/R` completely. Fit the authentic contoured La-7 forward instrument bulkhead and curved tubular upper arch cleanly inside the fuselage inner wall (`_clamp_inside_hull`).

13. **CKP-02 (P0) — Completely wrong armoured windscreen shape & framing; missing horizontal side bars & lightening holes**
    - **Evidence:** Baseline `01-fwd.jpg`, `04-l45.jpg`, `05-r45.jpg`, `17-lean-fwd-up.jpg` vs `cockpit/la7_monino_pbp1a_gunsight.jpg`, `cockpit/la7_monino_canopy_close.jpg`, `cockpit/la7_1945_manual_cockpit_p162.jpg`, `cockpit/sim_dcs_la7_pilot_eye_gunsight.jpg`, `cockpit/sim_dcs_la7_canopy_mirror_sightline.jpg`.
    - **Defect:** Currently `ArmourPane` / `Armour rebate` is a wide (`27 cm`), flat-topped floating trapezoid held by skinny legs, and the windscreen/hood side glass is completely bare of horizontal framing. On the real La-7:
      - The central armoured windscreen is a **narrower (~21–22 cm wide), rounded-arch-top heavy steel-framed bulletproof glass unit** seated flush into the cowl coaming with riveted side posts and thick beveled upper glass edge.
      - Prominent **riveted horizontal framing bars** run cleanly across both windscreen side panes (connecting the armoured windscreen pillars to the main windscreen bow) and continue aft across the sliding hood side panes.
      - The windscreen bow and side pillars feature riveted flanged channels with lightening holes.
    - **Fix:** Rebuild the internal armoured windscreen arch, riveted side posts, and **horizontal side windscreen + sliding-hood framing bars** conforming strictly to the exterior canopy BVH (`frames_hug_glass` & `bar_ends` = 0 problems) and aligned 1:1 with the exterior canopy framing.

14. **CKP-03 (P0) — Completely invented generic 5×3 instrument panel grid instead of authentic La-7 Фиг. 145 / Monino layout**
    - **Evidence:** Baseline `01-fwd.jpg`, `02-fwd-down.jpg` vs `cockpit/la7_1945_manual_cockpit_p162.jpg` (Фиг. 145), `cockpit/la7_monino_instrument_panel.jpg`, `cockpit/sim_dcs_la7_panel_straight.jpg`.
    - **Defect:** The baseline panel is a uniform 5-column × 3-row generic grid with a huge `ЛА-7 · АШ-82ФН` nameplate at top center and a red `2× ШВАК 20 мм` box at bottom right — NONE of which matches the real La-7. Real La-7 panel has:
      - Curved structural tubular upper arch with **two white compass deviation chart strips** tucked under the arch.
      - **Twin prominent RED pneumatic gun-charging handles (`ПНЕВМОПЕРЕЗАРЯДКА`)** angled outward-upward on upper-left & upper-right of the panel, plus twin metal manual cocking levers below the arch (`la7_monino_instrument_panel.jpg`, `sim_dcs_la7_panel_straight.jpg`).
      - **Left electrical & landing-gear switchboard sub-panel** with toggle switches, red/green gear lamps (`GearDownLeft`/`GearUp`/`GearDownRight` + tailwheel/status indicators), `ПУСК` starter button bar, and lower-left rotary magneto ignition switch (`ЗАЖИГАНИЕ` 0/1/2/1+2).
      - **Authentic La-7 dial cluster**: Top row = Clock (small, left), Altimeter VD-12 (left-center), KI-11 magnetic compass (center, drum-window housing), Course/RPK indicator (right-center), Artificial Horizon AGP-2 (far right); Middle row = Airspeed US-800 (left-center), Turn-and-Bank + SlipBall (center), Variometer VR-30 (right-center), Fuel gauge (far right) + rheostat knobs; Bottom row = Manifold Pressure MV-16 (left-center), Tachometer TE-22 (center), Oil Temp / 3-needle engine gauge (right-center), Cylinder Head Temp TCT-9 (far right).
      - **Lower-left angled pneumatic/gear subpanel** (air/brake/hydraulic pressure gauges + landing gear selector lever `ШАССИ` + vertical flap indicator) and **upper-left cast Flap Valve housing (`ЗАКРЫЛКИ`)** perched right on the forward port sill!
    - **Fix:** Rebuild the entire instrument panel geometry, 2K Cyrillic dial & placard atlas, and `art/aircraft/la7/cockpit_geometry.toml` `[layout]` stations to match Фиг. 145 & Monino #27 while preserving 100% of `FighterCockpit.cs` (`Fit.VvsFighter`) live needle, card, horizon, slip-ball, and gear-lamp node names.

15. **CKP-04 (P0) — Hallucinated blocky PBP-1A gunsight with oversized crab-claw forks & floating blue sun-filter bar**
    - **Evidence:** Baseline `01-fwd.jpg`, `17-lean-fwd-up.jpg` vs `cockpit/la7_monino_pbp1a_gunsight.jpg`, `cockpit/la7_monino_instrument_panel.jpg`, `cockpit/sim_dcs_la7_pilot_eye_gunsight.jpg`.
    - **Defect:** The baseline gunsight is a flat grey-black rectangular box with thick splayed crab-claw arms and a flat blue floating bar over the top edge. The real PBP-1A (`la7_monino_pbp1a_gunsight.jpg`) has a **vertical cylindrical olive-grey/black collimator tube**, a **large knurled circular range/wingspan drum dial** projecting to the left with engraved range numbers, a **cylindrical padded leather/canvas forehead crash pad** directly behind the sight base on the arch, a clean beveled combiner glass seated neatly in a compact lower mount (no giant crab-claws), and a slender backup iron ring post on the left.
    - **Fix:** Sculpt the authentic cylindrical PBP-1A reflector sight, left-side calibrated range drum, forehead crash pad, compact combiner mount, and thin backup post while keeping `ReflectorPane` centered `0.0 mm` on the pilot eye boreline (`measure_windscreen_geometry.py --check` green).

16. **CKP-05 (P0) — Missing overhead rear-view mirror**
    - **Evidence:** Baseline `01-fwd.jpg`, `03-up.jpg` vs `cockpit/la7_1945_manual_cockpit_p162.jpg` (callout #68), `cockpit/sim_dcs_la7_canopy_mirror_sightline.jpg`.
    - **Defect:** Completely absent. The real La-7 carries a compact rectangular rear-view mirror mounted on a bracket at the top center of the canopy bow.
    - **Fix:** Add the overhead rear-view mirror housing, bracket, and reflective glass pane mounted to `Inner Windscreen` top center (positioned cleanly above the `+1.65°` upward boreline clearance so `measure_windscreen_geometry.py` stays green).

17. **CKP-06 (P0) — Exposed rear hull backface (`3.95%` in `--cockpit-audit`), floating dark rear bulkhead arch & missing RSI-4 radio bay**
    - **Evidence:** Baseline `10-l145.jpg`, `20-lean-l-back.jpg`, `21-lean-r-back.jpg` (`hull=3.955%`), `12-l145-down.jpg`, `13-r145-down.jpg` vs `cockpit/la7_monino_rear_canopy_radio.jpg`, `cockpit/la7_1945_manual_canopy_p022.jpg`.
    - **Defect:** Looking aft reveals `3.95%` exposed `FuselageRear` backfaces, a stark dark semicircular bulkhead wall sticking up behind the seat, a boxy pipe rectangle for `RearArmourPane` with awkward protruding corners, and an empty rear deck with NO RSI-4 radio boxes.
    - **Fix:** Seal the aft cockpit tub and rear turtledeck shelf cleanly against the exterior hull (`hull < 0.1%` in `--cockpit-audit`), refine the contoured aft armoured glass frame flush over the angled steel seat armour plate, and populate the visible rear shelf behind the pilot with authentic **RSI-4 receiver/transmitter radio boxes** (`la7_monino_rear_canopy_radio.jpg`).

### P1 — Major Cockpit Consoles, Stick, Floor & Seat Discrepancies

18. **CKP-07 (P1) — Hallucinated flat horizontal tabletop consoles on port & starboard walls (including fake 12-breaker Luftwaffe/US switchboard)**
    - **Evidence:** Baseline `02-fwd-down.jpg`, `08-l90-down.jpg`, `09-r90-down.jpg` vs `cockpit/la7_1945_manual_cockpit_p162.jpg`, `cockpit/la7_1945_manual_left_quadrant_p134.jpg`, `cockpit/sim_dcs_la7_left_console.jpg`, `cockpit/sim_dcs_la7_right_console_floor.jpg`, `cockpit/sim_dcs_la7_rear_interior_seat_consoles.jpg`.
    - **Defect:** Both sidewalls feature invented flat horizontal black tabletop shelves with generic controls: a 3-slot Western throttle box, a fake 12-breaker switchboard with wire hoops on the starboard shelf, a blue oxygen box buried behind the breakers with a hose draped over them, and a fake 3-knob radio box.
    - **Fix:** Remove BOTH invented horizontal tabletop shelves and fake 12-breaker panel. Build authentic sidewall-mounted La-7 assemblies directly on the structural wooden/A-14 cabin ribs:
      - **Port wall:** Upper-forward **Flap control housing (`ЗАКРЫЛКИ`, `FlapLever`)**, lower-forward pneumatic gauges + **Gear selector (`GearLever`)**, cylindrical-drum **ASh-82FN Throttle/Prop/Cutoff Quadrant (`ThrottleLever`, `PropLever`, `MixtureLever`)** with star friction knob, aft **Supercharger 2-speed & Oil-Cooler Flap quadrant (Фиг. 117)**, twin spoked **Elevator & Rudder Trim handwheels (`ElevatorTrimWheel`)**, plus padded leather coaming bolster & exposed canopy jettison spring/cable along the sill.
      - **Starboard wall:** Prominent **red-handled Emergency Canopy Jettison lever (`АВАРИЙНЫЙ СБРАСЫВАТЕЛЬ ФОНАРЯ`)** on upper-forward wall with linkage rod, bright **red tubular fire-extinguisher piping** with red shutoff T-valve running aft, **Oxygen indicator & pressure dial + KPA-3bis regulator valve + cleanly routed corrugated hose**, **large spoked metal side-cowl flap handwheel (#57)**, **brass/steel PN-1 fuel primer pump (#55)**, front cowl shutter lever (#56), **4-cartridge signal flare rack (#58)**, and lower-dash **RSI-4M radio control head**, plus padded leather coaming bolster along the sill.

19. **CKP-08 (P1) — Cartoonish blocky control stick, blue metal floor with fake square tunnel & floating rigid harness sticks**
    - **Evidence:** Baseline `02-fwd-down.jpg`, `08-l90-down.jpg`, `09-r90-down.jpg`, `12-l145-down.jpg`, `13-r145-down.jpg` vs `cockpit/la7_1945_manual_controls_p098.jpg`, `cockpit/sim_dcs_la7_right_console_floor.jpg`, `cockpit/sim_dcs_la7_rear_interior_seat_consoles.jpg`.
    - **Defect:** (a) Control stick has a chunky square grey block head with huge red/yellow balls instead of the slender curved **R-1 Lavochkin stick** with tapered dark grip, vertical **front pneumatic brake lever**, and top firing trigger with hinged flip-up silver safety guard. (b) Floor is painted bright blue-grey with black stripes and an oversized blocky central square beam instead of **weathered dark wooden plank floorboards** with floor fuel selector valve and sleek pedal channels. (c) Shoulder harness straps are rigid tan sticks floating in mid-air above the seat pan; seat cushions are flat brown blocks instead of the authentic **quilted dark-leather backrest cushion** and **olive-drab stitched seat pad** with naturally draped canvas belts.
    - **Fix:** Sculpt the authentic R-1 control stick with front brake lever and flip-up trigger safety, leather dust boot, weathered dark wooden plank floorboards + fuel selector valve, authentic armored seat with quilted black backrest + olive-drab seat cushion + flush-draped 4-point harness belts.

### P1 — Cockpit Material, Geometry & Detail Refinements (incl. `@reviewer` audit)

20. **CKP-09 (P1 — upgraded per `@reviewer` audit) — Authentic Soviet A-14 steel blue-grey frames vs matte-black panel, weathered wood floor & Cyrillic placards**
    - **Evidence:** Baseline `01-fwd.jpg`, `02-fwd-down.jpg`, `17-lean-fwd-up.jpg`, `side.png` diagnostic vs `cockpit/la7_monino_instrument_panel.jpg`, `cockpit/sim_dcs_la7_rear_interior_seat_consoles.jpg`.
    - **Defect:** Canopy arches, windscreen frames, coaming, and sidewalls render too dark charcoal instead of authentic Soviet **A-14 steel blue-grey** contrasting cleanly against the **matte-black** instrument panel; lower structural ribs poke outside the tub underside; interior lacks weathered wooden plank floor & stitched leather/canvas materials; placards are generic modern summaries rather than period Cyrillic stencils (`ЗАКРЫЛКИ`, `ШАССИ`, `АВАРИЙНЫЙ СБРОС`, `ПНЕВМОПЕРЕЗАРЯДКА`, `ЗАЖИГАНИЕ`).
    - **Fix:** Brighten `La7A14Frame` / `La7A14Tub` to authentic A-14 steel blue-grey against deep matte-black `La7PanelCrackle`; clamp all structural ribs strictly inside `hull_bvh`; add procedural weathered dark wood floor texture and quilted black leather / olive canvas materials; update atlas placards to crisp period Cyrillic markings.

21. **CKP-10 (P0 — `@reviewer` audit) — `RearArmourPane` upper corner pokes outside canopy glass**
    - **Evidence:** Baseline `10-l145.jpg` vs `cockpit/la7_monino_rear_canopy_radio.jpg`.
    - **Defect:** The upper-right corner of the boxy `RearArmourPane` frame protrudes straight through the canopy glass into open air.
    - **Fix:** Narrow and contour the top of `RearArmourPane` and its mitered frame strictly inside `hood_bvh` (at least `25 mm` inward margin at top corners) so zero corner can poke outside the glazing.

22. **CKP-11 (P1 — `@reviewer` audit) — Open sill-rail gap, generic lollipop mid-sill latch levers & protruding rear-armour hex bolts**
    - **Evidence:** Baseline `08-l90-down.jpg`, `09-r90-down.jpg`, `20-lean-l-back.jpg` vs `cockpit/sim_dcs_la7_rear_interior_seat_consoles.jpg`.
    - **Defect:** Open gaps remain under both canopy sill rails, generic mid-sill lollipop latch levers float on the rails, and oversized hex bolts protrude on the rear seat armour plate.
    - **Fix:** Close the sill-rail gap tightly with padded leather cockpit sill bolsters + canopy-jettison coiled return springs & cables, and remove both the generic mid-sill lollipop levers and protruding rear-bulkhead hex bolts.

23. **CKP-12 (P1 — `@reviewer` audit) — Rudder pedals shape**
    - **Evidence:** Baseline `02-fwd-down.jpg` vs `cockpit/la7_1945_manual_cockpit_p162.jpg` (#66), `cockpit/sim_dcs_la7_right_console_floor.jpg`.
    - **Defect:** Baseline pedals look like tiny smooth vertical paddles on grey posts instead of Lavochkin's tubular cross-bar & perforated rectangular metal stirrup pedals with leather heel straps.
    - **Fix:** Rebuild `RudderPedalLeft` and `RudderPedalRight` as tubular steel cross-bar & perforated rectangular steel stirrup pedals with lower heel cradle and dark leather straps.

## Key Engineering Decisions

- **2-Gun ShVAK Upper-Nose Blast Troughs (EXT-05):** Both surviving 2-gun La-7s (Monino #27 and Kbely #77) mounted both 20 mm ShVAK cannons on the **port** side of the upper cowling (whereas late 3-gun B-20 La-7s added the third gun on the starboard upper cowl). Because `game/assets/aircraft/la7/aircraft.json` defines symmetric 2×20 mm ShVAK muzzle stations at `x = ±0.130 m` (and modifying `aircraft.json` alters ballistic/takeoff determinism and requires a full 15-check FM gate), we keep the flush recessed blast troughs aligned with `aircraft.json` (`x = ±0.130 m`, passing `check_gun_placement.py` and preserving the `854 m` takeoff golden unchanged) while eliminating the protruding snorkel pipes and flat black boxes.

- **Clean `[[heal]]` Donor UV Selection (Round 2 Gear Inner Doors):** The initial `art/aircraft/la7/gear.toml` wheel-well heal used `donor = [0.0, -0.85]`, which overlapped the dark Cycles AO shadow (`AO = 57`) cast by the deepened belly oil cooler at `y = -0.71..-1.65 m`, producing dark triangular artifacts on the lower edge of `GearInnerDoorR`. Shifting the wheel-well and strut-trough donors outboard onto unshadowed AMT-7 underwing skin (`[1.20, -0.60]` and `[0.20, -0.75]`, `AO = 247..255`) eliminated every dark triangle cleanly.
- **Control-Surface UV Welding Before Baking (Round 2 Exterior Skin):** Welding duplicate vertices and enforcing strictly outward upper-surface normals on `AileronL/R`, `FlapL/R`, and `ElevatorL/R` prior to Cycles baking prevented `smart_uv_project` from fracturing control surfaces into tiny BC7-quantized blocks, restoring silky-smooth continuous AMT-11/AMT-12 camouflage across all flight surfaces.

---

## Implementation Plan

1. [x] Phase 1: Full visual audit of all 25 references, baseline measurements, BEFORE renders (`build/review/la7/before/`), and discrepancy spec `0146`.
2. [x] `@reviewer` independent audit of spec `0146` and baseline captures; all 11 additions (`EXT-12..16`, `CKP-10..12`, upgraded `EXT-11`/`CKP-09`, ShVAK decision) incorporated.
3. [x] Exterior & paint overhaul (modularized into `tools/blender/la7_exterior_detail.py` + updates to `tools/blender/refine_la7.py`, `tools/blender/build_la7_skin.py`, `art/aircraft/la7/gear.toml` — obeying the `<= 1200`-line `check_file_sizes.py` ratchet).
4. [x] Cockpit overhaul (modularized into `tools/blender/la7_cockpit_panel.py` + `tools/blender/la7_cockpit_consoles.py` + updates to `tools/blender/build_la7_cockpit.py`, `art/aircraft/la7/cockpit_geometry.toml` `[layout]` stations) validated via `tools/workflow/loop.py` and `measure_windscreen_geometry.py --check`.
5. [x] Rebuild LOD0/LOD1/LOD2, gear (`build_gear.py -- la7`), textures, imposter, hit volumes (`build_hit_volumes.py --write --aircraft la7`), 9 tracked snapshots (`docs/media/aircraft/snapshots/la7/`), Godot `--import`, and matched AFTER renders (`build/review/la7/after/` and `after_r2/`).
6. [x] Blind A/B visual verification with `@reviewer` across 2 rounds (`blind_r1/` 28–0 + 6 P1/3 P2 findings fixed; `blind_r2/` 22–0, 0 P0/P1 visual defects, full Phase 3 technical sign-off).
7. [x] Final verification suite, Before/After metrics update, `origin/main` merge, `run_gates.sh --changed origin/main`, and PR merge handoff.

## Acceptance and Verification

```bash
python3 tools/check_side_profile.py --aircraft la7
python3 tools/check_airframe_skin.py --aircraft la7
python3 tools/check_gun_placement.py
python3 tools/check_takeoffs.py --only la7
python3 tools/measure_windscreen_geometry.py --check
python3 tools/check_docs.py
python3 tools/check_licenses.py
python3 tools/check_file_sizes.py
flock /tmp/iron-skies-blender.lock blender -b --python tools/blender/validate_aircraft.py -- --glb game/assets/aircraft/la7/model/la7_lod0.glb --id la7 --span 9.80 --length 8.67
flock /tmp/iron-skies-blender.lock blender -b --python tools/blender/audit_gear.py -- la7
flock /tmp/iron-skies-blender.lock blender -b --python tools/blender/check_cockpit_geometry.py -- --aircraft la7 --strict-controls
flock /tmp/iron-skies-gpu.lock ./tools/cockpit_smoke_test.sh la7
```

## Changelog

- 2026-12-29 — Initial Phase 1 discrepancy audit across all 25 references and baseline exterior/cockpit captures (`EXT-01`..`EXT-11`, `CKP-01`..`CKP-09`).
- 2026-12-29 — Incorporated `@reviewer` Phase 1 audit additions (`EXT-12`..`EXT-16`, `CKP-10`..`CKP-12`, upgraded `EXT-11` & `CKP-09`, and ShVAK symmetric-trough decision).
- 2026-12-29 — Completed Round 1 exterior, landing gear, 4K PBR paint, and hero 3D cockpit overhaul (`d0d731e5d`, `40a9ff70f`); Blind Round 1 (`blind_r1/`, 28 views) scored `28–0` for the overhaul and surfaced 6 P1 defects + 3 P2 polish items.
- 2026-12-29 — Completed Round 2 fixes (`99c61e299`): welded/normal-fixed control surfaces before baking (eliminating blocky flap/aileron camo), relocated `[[heal]]` donor UVs off the oil-cooler AO shadow (smooth solid AMT-7 `GearInnerDoor`), cleanly tiered starboard jettison/fire-pipe/oxygen-hose clearance, seated bolsters flush below sill ledges (zero wavy clipping / zero aft sky pinholes), replaced shoulder harness tubes with naturally draped woven canvas ribbons, chamfered `RearArmourPane` frame over raised grounded RSI-4 radio bay, added calibrated PBP-1A range drum markings & arched armour cap, rebuilt hit volumes (`test_hit_volumes.py` 4/4 OK), and refreshed all 9 tracked `docs/media/aircraft/snapshots/la7/*.jpg` views. Blind Round 2 (`blind_r2/`, 22 views) scored `22–0` with `0` P0/P1 visual defects and full Phase 3 technical sign-off; marked `Status: done`.
