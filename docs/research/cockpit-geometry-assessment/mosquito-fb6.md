# de Havilland Mosquito FB Mk VI (mosquito-fb6) — Cockpit Geometry & Visual Accuracy Assessment

## Verdict

- **Grade:** `D`
- **Priority Tier:** `P1`
- **Headline Summary:** Although basic eye-to-panel distance (`0.564–0.590 m`) and cabin width (`1.257 m`) are workable, the cockpit suffers from 353 Spec 0016 geometry defects, a boxy silver-flanged "greenhouse" skylight frame whose port mullion hugs the gunsight (`52 mm` margin), huge open ocean/terrain gaps flanking the panel shoulders, an Mk II sight with a blocky placard and crash pad that intrudes into the reticle ring (`-1.15°`), a completely swapped AP 2019E instrument layout, and a Spitfire round spade grip instead of the Mosquito half-spectacle yoke.

---

## Measured 3D Metrics vs Historical Proportions

| Metric | Iron Skies Measured | Historical / Reference Target | Status / Assessment |
| --- | --- | --- | --- |
| `eye_to_panel_m` (eye `Y = 0.905` to `BLIND_Y = 1.472` / `PANEL_Y = 1.495`) | `0.564 m` (6-pack) / `0.590 m` (main board); `panel_bbox.dist_fwd_of_eye_m = 0.2325` (`max = 0.588`, `min = -0.123`); `dial_atlas_bbox` `max_fwd = 0.585`, `min_fwd = -0.351` | `~0.55–0.65 m` (`spitfire-mk9` `0.628–0.741 m`) | **OK** — longitudinal distance to main board is ergonomically reasonable (`min_fwd < 0` reflects aft `R.1155` wall dial) |
| `eye_to_windscreen_m` (`armour_pane_bbox` / `windscreen_optics.pane_dist_m`) | `0.881 m` along boreline (`armour_pane_bbox` `Y = 1.4709..2.0386`, `center = 1.7548`, `dist_fwd = 0.8498 m`, `rake = 57.3°`) | `~0.55–0.70 m` to a steep V/flat bulletproof pane close ahead of dash top, wider on pilot side | **FAIL (Too far / too narrow)** — center pane sits `0.88 m` away and only `±0.24..0.27 m` wide, putting the port mullion `52 mm` from boreline |
| `eye_to_sight_m` (`reflector_pane_bbox`) | `0.600 m` (`center (-0.210, 1.505, 0.850)`, `refl_dx = 0.0 mm`, `dy = 0.0 mm`) | `~0.52–0.62 m` ahead of pilot eye on dash/windscreen bracket | **WARN (Position OK, geometry occludes)** — distance is good, but crash pad (`-1.15°`) touches `1.38°` reticle ring and sun filter/bow sit at `+2.15°` |
| `roof_mm` (`windscreen_optics.roof_mm` / `roof_headroom_mm`) | `119.8 mm` (`roof_headroom_mm = 120.8 mm`, `HoodPane` `top_above_eye_m = 0.1393`) | `~100–140 mm` under low canopy frame | **OK** — passes `>= 80 mm` headroom gate, though flat roof girder crowds sight top |
| Cockpit Width vs Fuselage Width | Interior near eye: `1.2573 m`; `cockpit_structure` width `1.3658 m` (`±0.6829 m`); `ext_canopy_bbox` `1.138 m` | Side-by-side 2-seat wooden cabin ~`1.15–1.30 m` internal width | **OK** — wide side-by-side proportions match Mosquito fuselage |
| Over-Nose Clearance (`windscreen_optics`) | Raw `-13.16°`; shifted through `38.1 mm` glass `-14.14°` (`gain = 0.98°`, `incidence = 70.5°`, `cowl_edge_dist_m = 1.51 m`, `pane_authored_thickness_mm = 0.0`) | Clear over-nose view (`< -1°`); **zero** reticle obstruction | **FAIL (`interior_below_deg = -1.15°` touches `1.38°` reticle ring & blocks `-2°` aim)** |
| Spec 0016 / 0055 Geometry Gate Status | **`353` authored-part defects** (`docs/research/cockpit-reference-research/mosquito-fb6.md:37`); `78/78` cards pass `audit_cards()`; `windscreen_optics --check` flags reticle ring warning | `0` defects, `0` reticle encroachment | **FAIL (353 defects + reticle encroachment)** |

---

## 1. Cockpit Frame, Windscreen & Canopy Geometry

Visual comparison of `01-forward.jpg`, `02-panel-low.jpg`, `03-side-frame.jpg`, and `04-sight-close.jpg` against `diag__AP2019E_p027_key_cockpit_centre_instrument_panel.jpg`, `diag__AP2019E_p028_key_cockpit_port_and_starboard_sides.jpg`, `il2__01-forward-panel.jpg`, `il2__02-left-console.jpg`, and `il2__03-right-console.jpg` reveals major canopy and sill discrepancies:

- **Flat-topped 4-point "conservatory skylight" frame with metallic silver flanges:** `CANOPY_SECTIONS` (`tools/blender/build_mosquito_fb6_cockpit.py:92-99`, shared with `tools/blender/build_mosquito_fb6.py:139-146`) defines every canopy cross-section using only **4 points** (`-sill, -roof, +roof, +sill`), producing a dead-flat horizontal roof deck (`X = -0.27..+0.27` at `Z = 0.975`) crossed by boxy straight girders (`01-forward.jpg`, `03-side-frame.jpg`). Worse, all bows, rails, `Inner ArmourRebate`, and `Inner OverheadHatchBar` apply `flange_mat="flange"` (`MosquitoGreyGreenFrameFlange`, roughness `0.44`, metallic `0.24` at `line 758`) on their beveled inner edges (`lines 1577, 1662, 1681, 1692`), creating harsh bright silver specular stripes down every frame bar (`01-forward.jpg`, `03-side-frame.jpg`) instead of matte RAF Grey-Green framing (`il2__01-forward-panel.jpg`).
- **Port windscreen mullion hugs the gunsight (`52 mm` boreline margin):** Because `CANOPY_SECTIONS[0..1]` places the flat armored pane symmetrically on centerline (`X = ±0.24` at `Y = 2.06`, `±0.27` at `Y = 1.48`), its port post runs directly in front of the pilot's seat (`PILOT_X = -0.238`), forcing the builder to lean the pilot eye `28 mm` inboard (`SIGHT_X = -0.210`, `lines 81-84`). Even with that offset, `01-forward.jpg` and `04-sight-close.jpg` show the heavy port windscreen post and copper glycol tube running immediately along the left edge of the Mk II sight (`pane_margin_level_mm = 52.0`), whereas in `il2__01-forward-panel.jpg` the real Mosquito FB Mk VI flat front pane extends much farther to port (`~X = -0.36..-0.40`), leaving wide unobstructed glass left of the gunsight.
- **Open ocean/terrain gaps beside the left and right dashboard edges:** In `01-forward.jpg` and `02-panel-low.jpg`, because `CANOPY_SECTIONS[0]` (`Y = 2.06`) drops down to `Z = 0.470` and `Forward nose anti-glare coaming` (`lines 1292-1313`) tapers down to `z_side = 0.465..0.485`, open sea and coastline show below the horizon on **both** left and right flanks of the main panel (`panel_outline` at `PANEL_Y = 1.495`, `Z = 0.395..0.778`), making the dashboard look like a freestanding tombstone inside an oversized glass nose. In `il2__01-forward-panel.jpg`, `il2__02-left-console.jpg`, and `diag__AP2019E_p027`, the high solid wooden fuselage shoulder and coaming deck wrap cleanly around the panel edges up to `Z ≈ 0.65–0.70`, with the side windscreen quarter-glass sitting higher and tighter.
- **Low windscreen crown & hanging red roof staple:** In `04-sight-close.jpg`, the top horizontal windscreen bow (`Z = 0.975`, `interior_above_deg = +2.15°`) hovers immediately above the top of the gunsight. In `03-side-frame.jpg` upper right, `Roof escape hatch handle` (`lines 1694-1696`) hangs straight down from the centerline roof girder like an oversized bright-red U-shaped staple (`84 mm` wide × `20 mm` drop). Also missing is the prominent Mosquito windscreen wiper arm (`il2__01-forward-panel.jpg`) and `pane_authored_thickness_mm` reports `0.0` in `windscreen_optics` because `ArmourPane` (`line 1555`) is an infinitely thin single quad separated from `ArmourEdge`.

---

## 2. Dashboard / Instrument Panel Placement, Shape & Sizes

Comparing `01-forward.jpg` and `02-panel-low.jpg` against `diag__AP2019E_p027_key_cockpit_centre_instrument_panel.jpg`, `photo__DeHavilland_DH-98_cockpit_USAF.jpg`, and `il2__01-forward-panel.jpg`:

- **Swapped port/center/starboard panel architecture vs AP 2019E Fig. 1 & USAF photo:**
  - In the real Mosquito FB Mk VI (`diag__AP2019E_p027`, `photo__DeHavilland_DH-98_cockpit_USAF.jpg`, `il2__01-forward-panel.jpg`), from **port to starboard**:
    1. **Far Left:** 2-column × 4-row bank of small Twin-Merlin engine gauges (`Coolant/Radiator 1, Oil Temp 3, Oil Press 4, Boost 6, RPM 8`), with the **Type P.8 / P.11 bowl compass (2)** mounted below it.
    2. **Center (ahead/slightly right of pilot's stick):** **RAF Blind-Flying 6-Pack (13)** (`ASI, Horizon, Climb, Altimeter, Direction Gyro, Turn & Bank`).
    3. **Center-Right / Starboard Panel:** **Undercarriage (32) & Flaps (29) selectors**, **Flap & Undercarriage position indicator dials (37, 38)**, **Triple brake pressure gauge (36)**, **Oxygen regulator (35)**, **Magneto/Starter switches (18, 22, 23)**, **Armament/Bomb switches (26–34)**, and **Rudder Trim indicator (19)** arcing at upper right (`il2__01-forward-panel.jpg`).
  - Iron Skies `build_mosquito_fb6_cockpit.py:1787-1914` **scrambles this layout**: it shifts the **Blind-Flying 6-Pack** onto the port side (`X = -0.242..-0.058`), pushes the **Fuel/Pump box**, **Undercarriage lamps**, and **Magneto/Starter box** (`lines 1845-1871`) onto the far-left wing (`X = -0.36..-0.38`), moves the entire **Twin-Merlin engine bank** (`lines 1825-1842`) onto the center-right/navigator side (`X = +0.052..+0.368`), puts a vertical **4x20mm / 4x.303 Armament box** on the far bottom-right (`X = +0.312`), and bolts an invented **Lower trim & hydraulic pedestal** (`lines 1892-1913`, housing `YawTrim`/`RollTrim` dials + miniature `24 mm` handwheels + flap/gear levers) directly underneath the 6-pack.
- **Missing AP 2019E Fig. 1 dials & invented items:**
  - **Missing:** Separate **Flaps position indicator** (item 37, clearly visible in `photo__DeHavilland_DH-98_cockpit_USAF.jpg`), **Undercarriage position indicator** (item 38), **Triple pressure gauge** (item 36), **R.I. compass repeater stowage** (item 10), and upper-right semicircular **Rudder trim indicator** (item 19).
  - **Misplaced / Invented:** `PitchTrim` sits inside a cube pod on the forward port console (`-0.436, 1.435` at `line 2044`) instead of the port cockpit wall `TAIL TRIM` arc (`il2__01-forward-panel.jpg`, `il2__02-left-console.jpg`); `R.1155` tuning dial sits on the starboard sidewall (`line 2153`) while `Fuel contents` gauges (single dial in Iron Skies vs 3 outer/inner/centre fuel gauges on starboard wall in `diag__AP2019E_p028` Fig. 3 items 71–73) sit on the main panel; and a loud yellow `"WARNING — MAX 410 KTS"` sticker (`line 1822`) replaces subtle RAF stencil notices.
- **Unrealistic coaming bolster & green dial bezels:** `Padded coaming brow` (`line 1778`) adds a thick reddish-brown leather roll across the top of the panel absent in `photo__DeHavilland_DH-98_cockpit_USAF.jpg` and `il2__01-forward-panel.jpg`, and `flange_mat="frame"` (`lines 1810, 1842`) places green square mounts behind every dial.

---

## 3. Gunsight / Bomb-Sight Placement & Geometry

Comparing `01-forward.jpg` and `04-sight-close.jpg` against `il2__01-forward-panel.jpg` and `il2__04-night-lighting.jpg`:

- **Blocky rectangular body, oversized crash pad & loud placard:** `build_mosquito_fb6_cockpit.py:1931-1935` models the Mk II sight as a wide rectangular box (`0.072 × 0.080 × 0.048 m`) with a thick brown `Mk II forehead crash pad` (`z = 0.826`) above a bright white-bordered `"MK II REFLECTOR SIGHT / A.M. 8B/2288 · DIMMER"` museum placard (`04-sight-close.jpg`). In `il2__01-forward-panel.jpg`, the Mosquito mounts a compact cylindrical RAF Mk II* / Mk IID optical barrel on a high dash/windscreen bracket (`AP 2019E Fig. 1` item 14) with **no large rectangular placard** facing the pilot.
- **Reticle ring encroachment (`-1.15°`) & `-2°` blockage:** `windscreen_optics` measures `interior_below_deg = -1.15°` (`CockpitStructure`, triggered by `Mk II forehead crash pad` at `z = 0.826 ± 0.008` / optical body at `y = 1.505`). `tools/measure_windscreen_geometry.py --check` explicitly warns: **`CockpitStructure at -1.15 deg touches the reticle ring (1.38 deg)`** (`interior_blocks_m2 = "CockpitStructure"`).
- **Boxed-in goalpost frame & obstructing sun filter:** `Mk II reflector upright` (`lines 1973-1976`) frames the entire left and right edges of `ReflectorPane` with full-height green posts (instead of `corner_ear()` from `tools/blender/gunsight_geometry.py`), while `Mk II sun filter glass` and `Mk II sun filter frame` (`lines 1981-1988`) sit horizontally across the **top edge** of the combiner glass (`04-sight-close.jpg`), turning the open reflector into a closed 4-sided window box right under the `Inner Windscreen` bow (`+2.15°`).

---

## 4. Cockpit Tub, Consoles, Controls & Floor

Comparing `02-panel-low.jpg` and `03-side-frame.jpg` against `photo__DeHavilland_DH-98_cockpit_USAF.jpg`, `diag__AP2019E_p028`, `il2__01-forward-panel.jpg`, `il2__02-left-console.jpg`, and `il2__03-right-console.jpg`:

- **Wrong control column & grip (`Spitfire ring` vs Mosquito `half-spectacle` yoke):** `photo__DeHavilland_DH-98_cockpit_USAF.jpg` and `il2__01-forward-panel.jpg` show the Mosquito's distinctive tall cranked control column topped by an **asymmetric half-wheel / open-left spectacle grip** with central alloy yoke boss and front Dunlop brake handle rising nearly to the middle of the blind-flying panel. Iron Skies `build_mosquito_fb6_cockpit.py:1434-1454` builds a small **symmetric round Spitfire spade ring** (`82 × 72 mm`) centered far down in the pilot's lap (`Z = 0.448`, `40 cm` below eye level) with a rectangular switch box (`0.088 × 0.042 × 0.062 m`) wedged inside the ring (`02-panel-low.jpg`), and omits a movable `ControlColumn` node (`control_column_bbox = null`).
- **Opaque white/silver P.8 compass glass:** In `02-panel-low.jpg` bottom-left, `P.8 compass dome glass` (`lines 2035-2037`) reads as an opaque pale-white circle rather than a dark glass dome showing the compass card/needle (`photo__DeHavilland_DH-98_cockpit_USAF.jpg`, `il2__01-forward-panel.jpg`), and sits right alongside the stick on thin vertical rods rather than on a port-side bracket shelf.
- **Oversimplified throttle quadrant & bare port sill:** `Merlin 25 quadrant` (`lines 2049-2077`, `02-panel-low.jpg`) is a plain rectangular block with 6 straight vertical levers, lacking the Mosquito's contoured cast throttle arc with dual yellow/orange throttle handles, supercharger switch, and the iconic **port upper sill switch box + `TAIL TRIM` arc** visible in `il2__01-forward-panel.jpg` and `il2__02-left-console.jpg`.
- **Ahistorical fixed navigator drafting table & floor battens:** `Navigator plywood chart table` (`02-panel-low.jpg`, `03-side-frame.jpg`, `lines 2103-2136`) fills the starboard front bay at `Z = 0.408` with a bright white chart, silver parallel rulers, gooseneck lamp, and vertical `Drift sight` thermos (`line 2140`), whereas the Mosquito FB Mk VI (`il2__01-forward-panel.jpg`, `il2__03-right-console.jpg`, `diag__AP2019E_p028` Fig. 3) carries the **T.1154/R.1155 & electrical/fuel boxes** in the starboard front/consoles and uses a fold-away/lap chart board rather than a permanent hardwood desk. On the floor (`lines 1379-1384`), the five clean brown plywood battens over bright pastel green look like striped decking rather than weathered RAF cockpit flooring.

---

## 5. Colours, Materials & Lighting Read

- **Bright metallic frame edges (`MosquitoGreyGreenFrameFlange`):** The single most jarring shader artifact in `01-forward.jpg` and `03-side-frame.jpg` is the bright grey/silver highlight running along every canopy frame edge from `flange_mat="flange"` (`metallic = 0.24, roughness = 0.44`, `line 758`). Real Mosquito canopy frames (`il2__01-forward-panel.jpg`, `il2__03-right-console.jpg`) are uniform matte/satin RAF Grey-Green (`BS 283`).
- **Overly bright tub/plywood contrast:** `tub_albedo` (`98, 116, 93` at `lines 541-543`) and `ply_albedo` (`138, 98, 60` at `lines 566-568`) read slightly too pastel-green and warm orange-varnished on the floor and desk compared to the darker matte olive/grey-green interior in `il2__01-forward-panel.jpg`.
- **Instrument readability & bezels:** Dial faces and placards are sharp and legible (`01-forward.jpg`, `04-sight-close.jpg`), though the olive-green square dial flanges (`flange_mat="frame"`) clash against the `#202221` black crinkle fascia (`photo__DeHavilland_DH-98_cockpit_USAF.jpg` shows black instrument flanges).

---

## 6. Pilot Eye Datum & Ergonomics

- **Eye datum (`(-0.210, 0.905, 0.850)`):** `PILOT_EYE` (`build_mosquito_fb6_cockpit.py:85`, `SpitfireCockpitMotionModel.cs:604`) sits `0.248 m` forward of the pilot backrest pad (`Y = 0.775 - 0.118 = 0.657 m`), `0.564–0.590 m` aft of the main instrument panel (`BLIND_Y = 1.472`, `PANEL_Y = 1.495`), and `0.600 m` aft of `ReflectorPane`. That longitudinal ergonomics is sensible, **except** for the `28 mm` lateral inward lean (`SIGHT_X = PILOT_X + 0.028`) introduced purely as a workaround for the overly narrow symmetric front windscreen post at `X = -0.24..-0.27` (`lines 81-84`).
- **Control & console reach:** Rudder pedals (`Y = 1.605`, `0.70 m` ahead of eye) and throttle quadrant (`Y = 1.215`, `0.31 m` ahead of eye) are well placed longitudinally, though the stick grip (`Z = 0.448`) is ~`0.15 m` lower than the real tall Mosquito column (`photo__DeHavilland_DH-98_cockpit_USAF.jpg`).

---

## 7. Concrete Root Causes & Fix Checklist

1. **Widen & Reshape Windscreen/Canopy Cross-Sections and Fix Frame Flanges (`P0/P1`):**
   - `tools/blender/build_mosquito_fb6_cockpit.py:92-99` & `tools/blender/build_mosquito_fb6.py:139-146`: replace the 4-point flat-roofed `CANOPY_SECTIONS` with an arched Mosquito canopy profile (`>= 7` points per ring) and widen/bias the front bulletproof pane (`ArmourPane`) so its port edge sits at **`X ≈ -0.35..-0.38`** (eliminating the `52 mm` mullion crowding and the `28 mm` `SIGHT_X` eye-lean workaround at `lines 80-84`), while bringing the windscreen foot (`CANOPY_SECTIONS[0]`) aft/higher (`Y ≈ 1.80..1.88, Z ≈ 0.58..0.62`) and raising `Forward nose anti-glare coaming` side shoulders (`lines 1292-1318`) to `Z ≈ 0.62..0.68` so solid nose/sill structure closes the ocean gaps flanking the panel.
   - `build_mosquito_fb6_cockpit.py:758`: change `MosquitoGreyGreenFrameFlange` to matte Grey-Green (`metallic = 0.02, roughness = 0.68`) matching `"frame"`, remove the hanging red staple `Roof escape hatch handle` (`lines 1694-1696`), add the windscreen wiper arm on `ArmourPane`, and give `ArmourPane` (`line 1555`) authored thickness (`~38.1 mm` or matched to `ArmourEdge`) so `pane_authored_thickness_mm` is non-zero.
2. **Fix Mk II* Gunsight Geometry & Clear `-2°` / Reticle Boreline (`P1`):**
   - `build_mosquito_fb6_cockpit.py:1931-1988`: lower `Mk II optical body` and slim/remove the `Mk II forehead crash pad` (`z = 0.826 -> <= 0.805`) so `interior_below_deg <= -2.2°` (clearing the `1.38°` reticle ring and `-2°` aim line); remove the oversized `"MK II REFLECTOR SIGHT"` placard (`line 1934`); replace full-height `Mk II reflector upright` goalposts (`1975-1976`) with `corner_ear()` from `tools/blender/gunsight_geometry.py`; and fold `Mk II sun filter` cleanly down/aside so no bar crosses the top of the combiner glass.
3. **Rebuild Main Instrument Panel to AP 2019E Fig. 1 Key & USAF Photo (`P1`):**
   - `build_mosquito_fb6_cockpit.py:1787-1914`: move the **Blind-Flying 6-Pack** right onto pilot-center/center (`X ≈ -0.18..+0.10`), move the **Twin-Merlin engine bank** (`Rpm, Boost, Coolant, OilTemp, OilPress`) to the **port side** (`X ≈ -0.40..-0.22`) above the **P.8 compass**, place **Flap & Undercarriage position indicator dials** (`items 37, 38`), **Triple pressure gauge** (`item 36`), **Oxygen regulator** (`item 35`), and **Undercarriage/Flap selectors** on the **center-right panel**, put **Rudder Trim indicator** (`item 19`) on the upper-right brow, move **Elevator (`TAIL TRIM`)** onto the port sill wall (`il2__02`), remove the thick brown `Padded coaming brow` (`line 1778`) and yellow `Warning` sticker (`line 1822`), and set dial `flange_mat="black"`.
4. **Replace Spade Ring with Mosquito Half-Spectacle Control Column & Fix Stations (`P1`):**
   - `build_mosquito_fb6_cockpit.py:1434-1454`: raise column height to `Z ≈ 0.56–0.68`, model the iconic asymmetric half-wheel/pistol-horn Mosquito yoke + front brake lever (`photo__DeHavilland_DH-98_cockpit_USAF.jpg`), and export it as a movable `ControlColumn` node.
   - `build_mosquito_fb6_cockpit.py:2035-2037, 2109-2167`: give `P.8 compass dome glass` transparent dark-tinted glazing over a visible compass card, replace the oversized fixed navigator drafting table (`lines 2109-2136`) with FB Mk VI starboard fuel-contents gauges (`diag__p028` Fig. 3 items 71–73) and wireless/switch boxes (`il2__03`), and tone down floor batten contrast (`lines 1381-1383`).
5. **Clear the 353 Spec 0016 Geometry Defects (`P1`):**
   - `art/aircraft/mosquito-fb6/cockpit_geometry.toml:21-22` & `build_mosquito_fb6_cockpit.py`: expand `intrusion_box` to cover the true glazed cabin envelope (`X = ±0.52, Y = 0.34..2.04, Z = 0.48..0.99`) and close contact gaps (`e.g. Sidewall control conduit`, `rib fillets`, `P.8 compass struts`) reported in the 353-defect Spec 0016 baseline.

---

## 8. References Compared

- **Iron Skies Renders:** `01-forward.jpg`, `02-panel-low.jpg`, `03-side-frame.jpg`, `04-sight-close.jpg` (from scratch `renders/mosquito-fb6/`)
- **Primary Manual Diagrams:** `diag__AP2019E_p027_key_cockpit_centre_instrument_panel.jpg`, `diag__AP2019E_p028_key_cockpit_port_and_starboard_sides.jpg`
- **Historical Photo:** `photo__DeHavilland_DH-98_cockpit_USAF.jpg`
- **IL-2 BoS References:** `il2__01-forward-panel.jpg`, `il2__02-left-console.jpg`, `il2__03-right-console.jpg`, `il2__04-night-lighting.jpg`
- **Metrics & Source Files:** `metrics/mosquito-fb6.json`, `docs/research/cockpit-reference-research/mosquito-fb6.md`, `art/aircraft/mosquito-fb6/cockpit_geometry.toml`, `tools/blender/build_mosquito_fb6_cockpit.py`, `tools/blender/build_mosquito_fb6.py`, `tools/blender/gunsight_geometry.py`, `game/scripts/SpitfireCockpitMotionModel.cs`, `tools/measure_windscreen_geometry.py`, `docs/media/cockpits/il2-polish-jets-twins/README.md`
- **Reference Gaps:** Only one historical photo (`photo__DeHavilland_DH-98_cockpit_USAF.jpg`, showing the lower-left/center panel, P.8 compass, and yoke) is held locally alongside `AP 2019E` Figs. 1–3 (`diag__AP2019E_p027`, `p028`) and the four `il2__01..04` FB Mk VI views; no open color photo of the upper canopy framing or starboard navigator station of a preserved FB Mk VI is held locally.
