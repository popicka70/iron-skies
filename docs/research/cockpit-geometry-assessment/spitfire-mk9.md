# Supermarine Spitfire LF Mk IX (spitfire-mk9) — Cockpit Geometry & Visual Accuracy Assessment

## Verdict

- **Grade:** `A-`
- **Priority Tier:** `P3` (Fleet reference benchmark; minor historical/variant polish only)
- **Summary:** Faithful, well-proportioned RAF Spitfire LF Mk IX cockpit whose windscreen placement (`0.564 m` forward of eye), blind-flying 6-pack dashboard (`0.610–0.633 m` forward), Mk II* reflector gunsight (`0.547 m` forward), and curved interior tub closely match AP 1565J and preserved Mk IX/XVI cockpit photography with `0` Spec 0016/0055 geometry defects.

---

## Measured 3D Metrics vs Historical Proportions

| Metric | Measured (Iron Skies) | Historical / Reference Expectation | Delta & Assessment |
| --- | --- | --- | --- |
| `eye_to_panel_m` | `0.610 m` (6-pack front `Y=0.560`); `0.633 m` (bulkhead `Y=0.583`); `0.600–0.626 m` (dial faces); (`panel_bbox` aggregate `0.3102 m` includes side-console/glare-deck materials) | `~0.58–0.64 m` (~23–25 in from eye to instrument board) | **Match (`~0 m`)** — clean, natural arm's-reach viewing distance |
| `eye_to_windscreen_m` | `0.564 m` (`armour_pane_bbox` center `Y=0.5139`); `0.506 m` optical ray (`pane_dist_m`); foot `0.793 m` (`Y=0.7429`); hood front bow `0.335 m` (`Y=0.285`) | `~0.50–0.58 m` to windscreen armour center; `~0.33–0.36 m` to front hoop | **Match (`< 20 mm`)** — windscreen tightly wraps around gunsight & panel |
| `eye_to_sight_m` | `0.547 m` (`reflector_pane_bbox` center `Y=0.497`); `0.0 mm` lateral/vertical reticle offset (`Z=0.731`) | `~0.52–0.56 m` to reflector glass, mounted directly on windscreen crossbar | **Match (`~0 m`)** — reticle centered on eye datum, `17 mm` behind armour center |
| `roof_mm` | `233.5 mm` (`windscreen_optics` straight above eye); `234.5 mm` (`hood_pane_bbox` max `Z=0.9655` vs `eye_z=0.731`) | `~210–245 mm` under curved Malcolm/Mk IX hood crown | **Match** — generous headroom, eye inside hood |
| Cockpit width vs fuselage width | Interior near eye `0.717 m` (`CockpitStructure` `X=±0.358`); exterior `FuselageCenter` at mid-bay `Z=0.25..0.65` is `0.811 m` (`0.865 m` including wing-root fillets at `Z<0.25`) | `~0.70–0.72 m` inside cockpit rails; `~0.81 m` exterior fuselage beam | **Match** — realistic ~47 mm skin/frame wall allowance per side |
| Over-nose clearance | Bare `-0.92°`; shifted through `38.1 mm` armour glass `-1.85°` (`+0.93°` gain); `W 0° = 1.000` (`83.2 mm` margin); `W -2° = 1.000` (`28.7 mm` margin) | Level `0°` boreline cleanly clears nose cowling crown (`<= -1.0°` shifted) | **Pass** — clear view over Merlin cowling; slight `-1.8°` sight/deck below |
| Spec 0016 / 0055 geometry gate | **PASS (`0` defects)** in `build/cockpit_geometry/spitfire-mk9.json` & Spec 0055 Step 13 (`glazing_fit` max `0.11 mm`, `mount_gap` `0.00 mm`, `frames_hug_glass` max `5.77 mm`, `floating_parts` `0`, `skin_penetration` `0`, `panel_face_angle_deg` `24.1°`, `head_clearance_mm` `244.2 mm`) | `0` authored-part defects; all thresholds met | **Pass** — 36 live/animated nodes, `card_audit` 0 problems |

---

## 1. Cockpit Frame, Windscreen & Canopy Geometry

- **Observed in `01-forward.jpg`, `03-side-frame.jpg`, `04-sight-close.jpg`:**
  - The curved sliding hood bow (`Hood slim alloy bow` at `Y = 0.285`, `0.335 m` forward of eye) arches cleanly around the outer perimeter of `01-forward.jpg`, seamlessly meeting the curved Perspex `QuarterPanes` and the central flat armoured windscreen (`ArmourPane`, rake `60.3°` from vertical, `c_fl.y = 0.742` to `c_tl.y = 0.360`).
  - Visible machined hex bolts, darker inner painted glazing flange (`CockpitFrameFlange`), tucked thin rubber glazing beads (`CockpitRubber`), and the `22 mm` polished bottle-green laminated glass chamfer (`Armour polished edges`) read crisply in `04-sight-close.jpg`.
  - The streamlined teardrop rear-view mirror (`MirrorPane` at `Y = 0.340, Z = 0.965`) sits cleanly on a twin-bolt flat stem atop the windscreen brow, tucked just under the taller sliding hood front bow, and renders a live rear-view reflection in `01-forward.jpg` and `04-sight-close.jpg`.
  - In `03-side-frame.jpg`, the lower windscreen sill (`Z = 0.494–0.497`, `234–237 mm` below eye) aligns flush with the MH434 fuselage shoulder and port wing/roundel/cannon blister with zero skin gaps or floating rails.
- **Minor differences vs real photos (`photo__Supermarine_Spitfire_Mk.XVI_Cockpit_Hud_and_windscreen_FOF_19Feb2010_14404028860_.jpg`, `il2__02-gyro-sight.jpg`):**
  - On the real Spitfire Mk IX/XVI, the heavy cast-alloy horseshoe armour frame sits *inside* behind a separate outer windscreen glazing plane and has a markedly rounded horseshoe upper arch, whereas `build_spitfire_cockpit.py:1322-1379` places `ArmourPane` directly on the outer `Canopy` plane with a more trapezoidal top bar (`+11 mm` arch lift at center, `Windscreen corner gusset` splices at top corners). Visually this still reads well and keeps `0.00 mm` mount gap, though rounding the upper frame arch further would sharpen authenticity.
  - Real Mk IX/XVI mirrors mount externally above the outer windscreen brow; placing the streamlined mirror inside between the windscreen bar and hood bow avoids exterior skin penetration (`cockpit_geometry.toml:23`) while preserving the `01-forward.jpg` silhouette.

---

## 2. Dashboard / Instrument Panel Placement, Shape & Sizes

- **Observed in `01-forward.jpg`, `02-panel-low.jpg`:**
  - The main bulkhead (`Y = 0.583`, `0.633 m` from eye) sits directly below the padded leather crash pad (`Z = 0.618`, `Y = 0.586`) and riveted RAF Grey-Green upper brow arch (`Z = 0.456..0.616`), contouring cleanly along the rounded upper fuselage arch (`arch` in `build_spitfire_cockpit.py:478-480`).
  - Central arched-crest shock-mounted blind-flying 6-pack (`bf_outline`, `384 × 276 mm` at `Y = 0.560`) carries the 5 rubber isolation mounts + screws, recessed shadow lip, and exact AP 1565J instrument grouping (`Airspeed`, `Horizon`, `Climb` top; `Altitude`, `Direction`, `Turn` bottom).
  - Starboard engine cluster matches AP 1565J & FOF photos closely: large `Rpm` (`r=0.044`) upper right, slim brown-Bakelite `Boost` (`r=0.031`), `Coolant` (`r=0.028`), and `OilTemp` (`r=0.028`), iconic vertical edgewise `OilPressure` strip gauge (`0.021 × 0.051 m` at `X = 0.214, Z = 0.322`), `Fuel` (`r=0.030`), `Cooling` (`SUPERCHARGER AUTO / TEST`) sub-plate with test button & red lamp, fuel contents test button, and `FuelPressureWarning` lamp socket/lens/placard.
  - Port sub-panel carries `Oxygen`, vertical `ChassisIndicator` (with live `GearLampUp` / `GearLampDown` illuminated windows, night shutter bar, and 6-lobed dimmer knob), brushed-alloy `FlapLever` gate + `Flaps` placard, `ElevTrimGauge` (`NeedleElevTrim`), guarded `Magneto` toggles, and `Brakes` (`r=0.029`).
  - Lower structural green arch (`Z = 0.010..0.198`) frames the central `P8` `CompassCard` (`Y = 0.493, Z = 0.176`), brass deviation card frame, `FuelCock` (`ON / OFF`), and brass `Ki-Gass` primer pump.
- **Minor discrepancies vs `diag__AP1565J_p024_key_to_figs1-3_cockpit.jpg` & `photo__Supermarine_Spitfire_Mk.XVI_Cockpit_instruments_forward_FOF_19Feb2010_14404253177_.jpg`:**
  - `Fuel` (`spitfire_dial_atlas.py:32`, `build_spitfire_cockpit.py:538`) is rendered as a circular `0..40` imp gal dial below `OilPressure`, whereas AP 1565J Fig. 1 (#19) & FOF show the half-moon dual-arc `GALLONS FUEL` (`0..37` bottom tank) dial at bottom-right below `OilTemp`/`Coolant`, with `Cooling` (`Supercharger`) positioned directly above `OilTemp`/`Coolant` beneath `Rpm`.
  - `Brakes` triple-style circular gauge (`build_spitfire_cockpit.py:538`) matches preserved Mk XVI (`photo__...instruments_forward...`) and Kbely Mk IX cockpits, though AP 1565J Fig. 1's key omits a panel brake gauge (open confirmation noted in `docs/research/cockpit-reference-research/spitfire-mk9.md:26,37`).
  - `FuelPressureWarning` lens (`build_spitfire_cockpit.py:661`) is static red plastic rather than wired to a live warning node (unlike `spitfire-mk14`'s `FuelPressureWarningLamp`).
  - `panel_face_angle_deg` (`24.1°`) passes the `25.0°` gate with `0.9°` margin (`plate` is vertical `Y = 0.583` rather than tilted slightly aft like `spitfire-mk14`, which actually matches AP 1565J's vertical Spitfire bulkhead).

---

## 3. Gunsight / Bomb-Sight Placement & Geometry

- **Observed in `01-forward.jpg`, `04-sight-close.jpg`:**
  - Modelled as RAF **Mk II* Reflector Gunsight** (`STORES REF 8B/2361 / REFLECTOR SIGHT MK II*`) per `build_spitfire_cockpit.py:1224-1310`.
  - Centered at `X = 0.0, Y = 0.497, Z = 0.731` (`0.547 m` forward of eye, `0.0 mm` lateral/vertical offset), mounted on the horizontal bolted steel crossbar (`Z = 0.564..0.584`) and `Sight deck` (`Z = 0.622`) right at the foot of the armoured windscreen.
  - Proportions and silhouette match `photo__Supermarine_Spitfire_Mk.XVI_Cockpit_Hud_and_windscreen_FOF_19Feb2010_14404028860_.jpg` and `il2__01-dials-reflection.jpg` closely: pebbled-leather forehead crash pad (`112 × 24 × 36 mm`), crisp unstretched `STORES REF 8B/2361` placard, twin trunnion hex bolts & washers, upper/lower scalloped black range/wingspan drums (`r = 0.042 / 0.045`) with red index marker, twin-loop coiled cloth power lead on starboard side, recessed projector lens, tapered cast cheek-ears (`7.6 mm` thick), and `45°` `108 × 70 mm` combiner glass (`ReflectorPane`) with `4.5 mm` polished green edge.
- **Minor discrepancies / notes:**
  - Late-1944 LF Mk IXe aircraft (per `photo__Ferranti_Mark_IID_...Normandy_17_August_1944._.jpg` and `il2__02-gyro-sight.jpg`) could carry the Ferranti G.G.S. Mk IID gyro sight, but retaining the Mk II* reflector sight matches AP 1565J and the Kbely/FOF references (already documented as a variant fit choice in `docs/wiki/cockpits-and-optics.md:41`).
  - Under a `-2.0°` nose-down dive aim, `windscreen_optics` notes `interior_blocks_m2: "CockpitStructure"` (`interior_below_deg = -1.8°`), because the top of the sight casting/glare deck sits `1.8°` below the level boreline—visually authentic and clear along `0°` level aim and `-1.8°`.

---

## 4. Cockpit Tub, Consoles, Controls & Floor

- **Observed in `02-panel-low.jpg`, `03-side-frame.jpg`:**
  - **Tub geometry:** `wall_x` (`build_spitfire_cockpit.py:467-472`) keeps the lower bay at `±0.356 m` and smoothly curves inward above `Z = 0.30` up to the low cockpit sill (`Z = 0.494`), matching the elliptical fuselage cross-section and wrapping around the instrument bulkhead. Pressed vertical frame channels, lapped longitudinal stiffeners, rivets, and clipped brass/rubber wiring looms give authentic Spitfire stressed-skin depth.
  - **Controls & consoles:** Animated `ControlColumn` + `SpadeGrip` (`Y = 0.266..0.204`, `Z = -0.054..0.388`), twin braided pneumatic column hoses, pleated rubber bellows boot (`build_pleated_boot`), ribbed light-alloy `RudderPedalLeft`/`RudderPedalRight` with stirrup loops (`Y = 0.525`), and wooden/alloy floor footboards + `FootRest` stencils closely match `photo__Spitifire_controls.jpg` and `photo__...Instruments_RSide...`.
  - **Port wall:** Animated `ThrottleLever`, `PropLever`, `MixtureLever` quadrant (`Y = 0.289`), deeply scalloped 16-flute `ElevatorTrimWheel` (`r = 0.064`) & 10-flute `RudderTrimWheel` (`r = 0.033`), lightening-hole rail, map case, and port drop-down door with crowbar (`Steel` in `spitfire-mk9`) match `photo__...Instruments_LSide...` and `diag__AP1565J_p025`.
  - **Starboard wall:** Iconic circular black rotary `ChassisSelector` drum (`Y = 0.360, Z = 0.258`) with alloy bracket and Bakelite teardrop lever, emergency lowering lever, twin copper hydraulic lines, `Oxygen` regulator + corrugated hose, `TR.1143` radio box, hand pump, and red `HOOD JETTISON` ball (`Y = 0.168, Z = 0.471`) match `photo__...Instruments_RSide...`.
- **Minor detail note:**
  - `Gun firing housing` on the spade grip (`build_spitfire_cockpit.py:1207`) is slightly clean/bright grey alloy vs the weathered metallic/matte finish in `photo__...instruments_forward...`, and the `Grip button` (`line 1213`) is black rather than having the worn brass/dark Bakelite ring detail.

---

## 5. Colours, Materials & Lighting Read

- **Observed in `01`–`04`:**
  - Material separation is clean and credible: RAF Interior Grey-Green (`CockpitPaint` `(0.148, 0.158, 0.105)` / `CockpitFrame` `(0.118, 0.128, 0.088)`), matte crinkle black (`CockpitCrackle` / `CockpitBlind`), dark phenolic Bakelite (`CockpitBakelite`), warm reddish-brown Bakelite (`CockpitBakeliteBrown` on `Boost`/`Coolant`/`OilTemp` bezels, `Seat` resin, `Gear` & `Mixture` knobs, `Oxygen` hose), brushed alloy (`CockpitAlloy`), and subtly scratched/curved `ContactAO` UV2 shading.
  - Noticeable warm cream-radium tint on luminous flight dials (`LUMINOUS_DIALS` in `spitfire_dial_atlas.py:55`), clean red/amber operational arcs, and subtle Fresnel reflections on `HoodPane`, `QuarterPanes`, and `GaugeGlazing` (`01-forward.jpg`, `03-side-frame.jpg`).
- **Minor polish note:**
  - `CockpitPaint` (`(0.148, 0.158, 0.105)`) reads slightly darker olive-sage compared to the lighter apple-mint BS 381C 283 Interior Grey-Green seen in `photo__Spitfire_cockpit.jpg` and `photo__...Instruments_LSide...` (though historical paint batches varied), and `02-panel-low.jpg` shows the lower green structural arch slightly flatly lit in the footwell.

---

## 6. Pilot Eye Datum & Ergonomics

- `SpitfireCockpitMotionModel.GetHeroPilotEyeDatum("spitfire-mk9")` = `(0.0, 0.731, 0.05)` Godot (`(0.0, -0.05, 0.731)` Blender).
- Eye sits `234 mm` above the cockpit sill (`Z = 0.497`), giving effortless lateral/over-wing visibility (both wings, roundels, and cannon fairings visible in `01-forward.jpg` and `03-side-frame.jpg`), `233.5–244.2 mm` headroom beneath `HoodPane`, `0.0 mm` reticle offset on `ReflectorPane`, and `-1.85°` refracted over-nose clearance.
- Pilot posture and reach to stick (`0.254 m` fwd to grip), throttle (`0.339 m` fwd), panel (`0.61–0.63 m` fwd), and pedals (`0.575 m` fwd) are ergonomically balanced and match real Spitfire cockpit geometry.

---

## 7. Concrete Root Causes & Fix Checklist

Because `spitfire-mk9` is the fleet benchmark (`A-` / `P3`, `0` geometry defects), no urgent structural rewrite is needed. Optional low-priority polish items:

1. **Confirm / refine `Brakes` & `Fuel` dial fit (`tools/blender/spitfire_dial_atlas.py:32-34`, `tools/blender/build_spitfire_cockpit.py:538, 651-662`):**
   - Confirm whether `Brakes` (`r=0.029`) should remain (matching preserved Mk IX/XVI photos) or follow AP 1565J Fig. 1's key; consider reshaping `Fuel` (`line 538`) into the horizontal half-moon `GALLONS FUEL` (`0..37` gal) gauge at `(.275, .242)` with `Cooling` moved above `OilTemp`/`Coolant` beneath `Rpm`.
2. **Wire `FuelPressureWarning` lamp node (`tools/blender/build_spitfire_cockpit.py:661`, `game/scripts/SpitfireCockpit.cs`):**
   - Promote `"Lamp lens"` (`(.316, .566, .254)`) to a named `FuelPressureWarningLamp` node driven by low-RPM/fuel-pressure proxy (matching `spitfire-mk14`), without breaking existing `spitfire-mk9` smoke/gate contracts.
3. **Optional rounded horseshoe windscreen brow (`tools/blender/build_spitfire_cockpit.py:1363-1402`):**
   - Soften the top corners of `Windscreen armour extrusion` (`i == 2`) with a higher horseshoe arch radius if chasing exact FOF Mk XVI armour-frame silhouette parity (must keep `glazing_fit <= 10 mm` and `mount_gap <= 5 mm`).

---

## 8. References Compared

- **Iron Skies renders inspected:**
  - `01-forward.jpg`, `02-panel-low.jpg`, `03-side-frame.jpg`, `04-sight-close.jpg` (from `renders/spitfire-mk9/`)
- **Primary manuals & diagrams inspected:**
  - `diag__AP1565J_p024_key_to_figs1-3_cockpit.jpg`
  - `diag__AP1565J_p025_cockpit_port_starboard.jpg`
- **Historical & preserved cockpit photos inspected:**
  - `photo__Spitfire_cockpit.jpg`
  - `photo__Spitifire_controls.jpg`
  - `photo__Supermarine_Spitfire_Mk.XVI_Cockpit_Hud_and_windscreen_FOF_19Feb2010_14404028860_.jpg`
  - `photo__Supermarine_Spitfire_Mk.XVI_Cockpit_instruments_forward_FOF_19Feb2010_14404253177_.jpg`
  - `photo__Supermarine_Spitfire_Mk.XVI_Cockpit_Instruments_LSide_FOF_19Feb2010_14588468684_.jpg`
  - `photo__Supermarine_Spitfire_Mk.XVI_Cockpit_Instruments_RSide_FOF_19Feb2010_14610767793_.jpg`
  - `photo__Ferranti_Mark_IID_gyroscopic_gunsight_mounted_in_a_Supermarine_Spitfire_Mk_IX_of_No._127_Wing_RAF_at_B2-Bazenville_Normandy_17_August_1944._.jpg`
- **Reference simulator captures inspected:**
  - `il2__01-dials-reflection.jpg`, `il2__02-gyro-sight.jpg`, `il2__03-ixc-gyro-sight.jpg`
- **Repo files & metrics inspected:**
  - `metrics/spitfire-mk9.json`, `build/cockpit_geometry/spitfire-mk9.json`, `docs/research/cockpit-reference-research/spitfire-mk9.md`, `tools/blender/build_spitfire_cockpit.py`, `tools/blender/spitfire_dial_atlas.py`, `tools/blender/build_spitfire.py`, `art/aircraft/spitfire-mk9/cockpit_geometry.toml`, `game/scripts/SpitfireCockpitMotionModel.cs`, `game/scripts/SpitfireCockpit.cs`, `tools/measure_windscreen_geometry.py`.
- **Reference gaps noted:**
  - Preserved forward/side FOF photos are Mk XVI (bubble-top variant with very close panel fit) rather than an inline-panel wartime LF Mk IXe; late-1944 Mk II* vs Ferranti Mk IID sight fit and panel brake-pressure gauge confirmation remain documented open items.
