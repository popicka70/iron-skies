# Supermarine Spitfire F Mk XIVe (spitfire-mk14) — Cockpit Geometry & Visual Accuracy Assessment

## Verdict

- **Grade:** `D`
- **Priority Tier:** `P0` (Severe structural/spatial mismatch — exterior windscreen/hood shifted `+0.26–0.38 m` too far forward and sill raised `+150 mm` too high, creating a tunnel-like boxcar corridor)
- **Summary:** Although the Mk XIVe instrument panel layout is recognizable (`0.61–0.63 m` ahead of eye), shifting the exterior fuselage/canopy forward (`WS_FOOT_Y = 1.010`, `HOOD_BOW_Y = 0.660`) and raising the sill (`SILL_Z = 0.645–0.665`) while leaving the pilot eye (`Y = -0.05`) and cockpit interior back at Mk IX stations pushes the windscreen to `0.885–1.060 m` from the eye, creates a `424 mm` tunnel between flat `X = ±0.355` fence walls, hides both wings, detaches the canopy framing and simplified cylindrical G.G.S. Mk IID sight, and leaves the stick/pedals/levers/mirror un-animated.

---

## Measured 3D Metrics vs Historical Proportions

| Metric | Measured (Iron Skies) | Historical / Reference Expectation | Delta & Assessment |
| --- | --- | --- | --- |
| `eye_to_panel_m` | `0.609 m` (`Blind` 6-pack center `Y=0.559`); `0.634 m` (bulkhead `Y=0.584`); `0.625 m` (`panel_bbox` center `Y=0.5748`); `dial_atlas_bbox` `0.239 m` includes side-console cards (`Y=-0.201..0.579`) | `~0.58–0.64 m` (~23–25 in from eye to panel face) | **Match (`~0 m`)** — main dashboard is at the correct eye distance, but stranded behind a `424 mm` glare-deck tunnel |
| `eye_to_windscreen_m` | **`0.885 m`** (`armour_pane_bbox` center `Y=0.835`); `0.888 m` optical (`pane_dist_m`); foot **`1.060 m`** (`Y=1.010`); hood front bow **`0.710 m`** (`Y=0.660`) | `~0.52–0.58 m` to windscreen armour center; `~0.33–0.38 m` to hood front bow; `~0.75–0.80 m` to foot | **`+0.32–0.38 m` TOO FAR FORWARD (CRITICAL)** — windscreen sits completely ahead of panel (`0.634 m`) and sight (`0.537 m`) |
| `eye_to_sight_m` | `0.537 m` (`reflector_pane_bbox` center `Y=0.4868`); `0.0 mm` lateral/vertical reticle offset (`Z=0.755`) | `~0.50–0.55 m` to combiner glass, seated directly inside/under the windscreen arch | **Sight distance OK, but DETACHED from windscreen** — `174 mm` gap behind `HOOD_BOW_Y=0.660` (`348 mm` behind armour center) |
| `roof_mm` | `188.8 mm` straight above eye (`windscreen_optics`); `213.8 mm` (`metrics` `roof_headroom_mm`); `240 mm` max at `Y=+0.45` (`Z=0.995`) | `~210–245 mm` directly above pilot head under bubble hood crown | **`-25 to -45 mm` low over eye** — bubble crown peaks way forward at `Y=+0.45 m` (`Z=0.992 m`) and slopes down over `Y=-0.05` (`Z=0.942 m`) |
| Cockpit width vs fuselage width | Interior near eye `0.710 m` (`CockpitStructure` flat vertical walls at `X=±0.355`); `HoodPane` width **`0.830 m`** (`X=±0.415`); exterior `FuselageCenter` **`0.868 m`** (`X=±0.434`) | `~0.70–0.72 m` tub tapering inward smoothly to curved ~`0.74–0.76 m` bubble canopy sill | **Distorted (`+120–158 mm` sill gap)** — `wall_x` clamped to flat `±0.355` creates vertical fences with `60–80 mm` horizontal sill shelves |
| Over-nose clearance | Bare `-3.39°`; shifted through `38.1 mm` armour glass `-3.74°` (`+0.35°` gain); `W 0° = 1.000` (`81.9 mm` margin); `W -2° = 1.000` (`15.2 mm` margin) | Clear `<= -1.0°` level boreline over Griffon cowling | **Pass optically**, though `pane_authored_thickness_mm = 0.0` (single flat `ArmourPane` quad strip) and `-2°` margin is tight (`15.2 mm`) |
| Spec 0016 / 0055 geometry gate | **PASS (`0` defects)** recorded in Spec 0055 Step 5 (`glazing 7.32 mm`, `clearance 187.28 mm`, `cockpit_geometry.toml` updated for split hood); stale Dec 11 `build/cockpit_geometry/spitfire-mk14.json` showed `11` defects before `cockpit_geometry.toml` update | `0` defects AND faithful spatial alignment | **False green** — automated gate checks hug-fit to exterior `Canopy`, masking that `Canopy`/`SillSkirt` itself is `~0.35 m` too far forward & `~0.15 m` too high |

---

## 1. Cockpit Frame, Windscreen & Canopy Geometry

- **Observed in `01-forward.jpg`, `02-panel-low.jpg`, `03-side-frame.jpg`, `04-sight-close.jpg`:**
  - **Tiny distant letterbox windscreen (`01-forward.jpg`, `04-sight-close.jpg`):** Because `build_spitfire_mk14.py` placed `WINDSCREEN_S = 3.85` (`WS_FOOT_Y = 1.010 m`) and `HOOD_FRONT_S = 4.20` (`HOOD_BOW_Y = 0.660 m`), the armoured windscreen sits `0.885 m` forward of the eye (`1.060 m` at foot) and the sliding hood's front hoop sits `0.710 m` forward of the eye. In `01-forward.jpg`, the windscreen frame looks like a miniature distant arch far beyond the dashboard, while **zero foreground canopy bow or side framing wraps around the pilot's peripheral view** (compare `spitfire-mk9/01-forward.jpg` and `il2__01-forward-panel.jpg`, where the windscreen hoop and pillars rise close at `~0.33–0.55 m` from the eye).
  - **`424 mm` tunnel-like glare-shield corridor (`01-forward.jpg`, `02-panel-low.jpg`, `04-sight-close.jpg`):** With the panel bulkhead at `Y = 0.584` and the windscreen pushed out to `Y = 0.660..1.010`, `build_spitfire_mk14_cockpit.py:1876-1912` bridges the void with a `424 mm`-long flat matte-black runway (`Glare shield deck` + `Windscreen cowl apron`, `Y = 0.584..1.008`) flanked by two dead-flat green walls (`02-panel-low.jpg`). Nothing like this corridor exists on the real Mk XIVe/XVIII (`photo__Spitfire_Mk_XVIII_at_2006_Oshkosh_Air_Show_Flickr_261274331.jpg`, `il2__01-forward-panel.jpg`, `il2__02-angled-interior.jpg`).
  - **Chin-high cockpit sill (`Z = 0.645–0.665`):** `build_spitfire_mk14.py:129` sets `SILL_Z = THRUST_Z + 0.515 = 0.665 m` (`SILL_Z_BASE = 0.645 m` in `build_spitfire_mk14_cockpit.py:608`)—**`148–168 mm` higher** than Mk IX's `0.497 m` sill. Relative to the pilot eye (`Z = 0.755`), the sill is only **`110 mm` below eye level** (vs `234 mm` on Mk IX) and sits level with the **top of the instrument panel (`Z = 0.650`)**. Consequently, **neither wing is visible in `01-forward.jpg`**, and `03-side-frame.jpg` looks across a massive high parapet wall rather than out over low Spitfire wings (`photo__Spitfire_Mk_XVIII_...`, `il2__01-forward-panel.jpg`).
  - **Over-wide, forward-peaked bubble hood (`01-forward.jpg`):** `CanopyHoodGlass` reaches `0.830 m` wide (`X = ±0.415` vs Mk IX `0.700 m`) and peaks at `Y = +0.45 m` (`Z = 0.992 m`, `50 cm` ahead of the eye), dropping to `Z = 0.942 m` over the eye (`188.8 mm` headroom). No `CockpitHoodFrame` animated node exists, and the rear-view mirror (`Mirror housing` at `Y = 0.678, Z = 0.888`) is a static blue-grey block (`Mirror silvered face`) with no live `MirrorPane` viewport (`01-forward.jpg`, `04-sight-close.jpg`).

---

## 2. Dashboard / Instrument Panel Placement, Shape & Sizes

- **Observed in `02-panel-low.jpg` vs `diag__AP1565TW_p018_key_fig1_and_instrument_panel.jpg` and `il2__01-forward-panel.jpg`:**
  - **Distance & 6-pack core (good):** The main instrument bulkhead (`Y = 0.584`, `0.634 m` forward of eye, tilted `5.4°` aft) and arched-crest shock-mounted blind-flying 6-pack (`Y = 0.559`, `0.609 m` from eye) sit at the right distance and scale, with clean isolation mounts, 4-corner dial screws, and recessed bezels (`Airspeed` 40–500 MPH, `Horizon`, `Climb`, `Altitude`, `Direction`, `Turn` + `SlipBall`).
  - **Boxed-in upper silhouette (`02-panel-low.jpg`):** Because the sidewalls stay flat at `X = ±0.355` up to `Z = 0.622` and run forward past `Y = 0.584`, the upper corners of the panel (`Z = 0.615..0.650`) appear wedged squarely between two corridor walls rather than curving down organically beneath the windscreen arch (`il2__01-forward-panel.jpg`).
  - **AP 1565TW instrument mismatches:**
    1. **`OilPressure` (`build_spitfire_mk14_cockpit.py:1936`):** Built as a small round `r = 0.025` dial at `(.224, .236)` instead of AP 1565TW Fig. 1 #19's iconic **vertical rectangular edgewise strip gauge (`OIL LBS`)** immediately right of Turn-and-Slip (seen in `diag__AP1565TW_p018`, `il2__01-forward-panel.jpg`, and properly modelled in `spitfire-mk9`).
    2. **`Fuel` (`line 1936`):** Built as a round `r = 0.031` dial instead of AP 1565TW #20's horizontal half-moon/rectangular `GALLONS FUEL` dial.
    3. **`Voltmeter` (`line 1937`):** Squeezed into `(0.246, 0.386, r=0.023)` directly beneath the `Cooling` placard (`z=0.426`), leaving only `3.5 mm` bezel-to-plate clearance and cramping the starboard cluster; AP 1565TW #11 (`il2__04-dusk-panel-closeup.jpg`) mounts the square-cased voltmeter **high on the upper panel brow** right of the gunsight above `Rpm`.
    4. **`ElevTrimGauge` (`line 1938`):** Placed far port at `(-0.326, 0.352, r=0.021)` pressed against the wall beside the undercarriage indicator, and has **no moving `NeedleElevTrim` node** (`line 1961` omits it), whereas AP 1565TW #27 (`il2__01-forward-panel.jpg`) places it lower-port beside the pneumatic `Brakes` gauge (`X ≈ -0.23, Z ≈ 0.25`).
    5. **`T.R. 1143` Radio Controller (`lines 2211-2219`):** Placed aft on the port sidewall (`Y = 0.085, Z = 0.438`), whereas AP 1565TW #7 (`diag__AP1565TW_p018`, `il2__04-dusk-panel-closeup.jpg`) mounts it **diagonally on the upper-port panel/coaming corner** beside the flap selector.
    6. **Static `ChassisIndicator` & missing items:** `ChassisIndicator` is a flat printed card with no live `GearLampUp`/`GearLampDown` illumination (`02-panel-low.jpg`); `Tailwheel indicator` (AP 1565TW #5) and `Cockpit ventilator control` (#13) are absent.

---

## 3. Gunsight / Bomb-Sight Placement & Geometry

- **Observed in `01-forward.jpg`, `04-sight-close.jpg` vs `photo__Ferranti_Mark_IID_gyroscopic_gunsight_Spitfire_CL854.jpg`, `il2__01-forward-panel.jpg`, `il2__02-angled-interior.jpg`:**
  - **Wrong hardware silhouette (`build_spitfire_mk14_cockpit.py:2065-2130`):** Instead of the real Ferranti **G.G.S. Mk IID**—a chunky `~140 × 135 × 150 mm` cast rectangular/angled gyro optical body featuring an angled pilot-facing semicircular wingspan dial (`He 177 / Fw 200`, `Ju 88`, `Me 210 / 110`, `Fw 190 / Me 109`, `30–120 ft`) with central lever, upper-right circular desiccator window, linked side arms, and a separate starboard rotary `G.G.S. MK IID` Selector/Dimmer box (`photo__Ferranti_Mark_IID_...CL854.jpg`)—the builder constructs a **tiny `72–82 mm` diameter black cylinder** (`G.G.S. lower housing r=0.036`, `upper drum r=0.035`) with a **bright yellow-gold brass ring (`G.G.S. range ring r=0.041`)** and black picket knurl rods (`04-sight-close.jpg`).
  - **Unused `"Sight"` placard:** `SPIT14_PLACARDS["Sight"] = ("GYRO GUNSIGHT MK IID", "SPAN  ·  RANGE  ·  DIMMER", ...)` (`line 208`) is defined in the atlas and **never placed on any mesh** (`04-sight-close.jpg` shows zero sight markings or selector switch box).
  - **Disconnected mounting & position:** The sight sits atop a straight boxy `G.G.S. riser pedestal` mounted onto `Sight deck` (`Z = 0.644`) *above* `Padded leather crash pad` (`Z = 0.618..0.657`), leaving `Sight mounting crossbar` (`Z = 0.565..0.612`) idling below the pad (`04-sight-close.jpg`), while the entire windscreen stands `174–524 mm` further forward (`Y = 0.660..1.010`), completely isolating the combiner glass (`Y = 0.486`) in open air.
  - **Combiner & reticle:** `arched_combiner(.049, .052, .086, .012)` and `corner_ear` prongs are cleanly authored (`104 mm` wide × `98 mm` tall) with zero clipping, though narrower than the wide flared glass seen in `il2__02-angled-interior.jpg` and `photo__Ferranti_Mark_IID_...CL854.jpg`, and the reticle ring renders noticeably smaller/lower inside the tall pane in `04-sight-close.jpg` than in `spitfire-mk9/04-sight-close.jpg`.

---

## 4. Cockpit Tub, Consoles, Controls & Floor

- **Observed in `02-panel-low.jpg`, `03-side-frame.jpg`:**
  - **Boxcar corridor walls (`build_spitfire_mk14_cockpit.py:1243-1314`):** Clamping `wall_x` and `tub_rings` to `min(0.355, ox - 0.014)` (`X = ±0.355 m`) across `Z = 0.025..0.622` forces the inner Spitfire sidewalls into **two dead-flat vertical green boards** running parallel from `Y = -0.844` to `Y = +1.142`, bridged to the inflated `0.868 m` fuselage skin by `60–80 mm`-wide horizontal `Cockpit sill coaming` slabs at `Z = 0.623` (`02-panel-low.jpg`, `03-side-frame.jpg`). Horizontal tube rails (`Upper sill` / `Mid` / `Lower longerons` + 3 `Longitudinal stringers`) turn the cockpit sides into an uncurved box-girder cage rather than a rounded Spitfire tub.
  - **Wrong starboard undercarriage selector (`lines 2255-2268`):** Models a boxy rectangular `Gear H-gate housing` (`0.068 × 0.162 × 0.104 m`) with a flat `GearGate` card, whereas **`diag__AP1565TW_p020_cockpit_starboard_side_and_key.jpg` (#74) and `il2__03-right-side-interior.jpg` explicitly show the Spitfire Mk XIVe retains the round cylindrical black `CHASSIS UP / DOWN` rotary drum** (as in `spitfire-mk9`).
  - **No animated controls (`cockpit_nodes`, `control_column_bbox: null`):** Despite detailed static geometry for the spade-grip control column (`Y = 0.266..0.204`), 17-ring pleated rubber boot, two-tier cast alloy rudder pedals (`Y = 0.535`), raw aluminum footboards with rubber treads (`Z = -0.092`), Bakelite bucket seat + Sutton harness (`Y = -0.328`), port throttle/prop/cutoff quadrant (`Y = 0.285`), scalloped trim wheels, and port door with red crowbar, **none of the stick, spade grip, pedals, engine levers, trim wheels, chassis lever, flap lever, or canopy hood are separated as animated nodes**—all are baked into static `CockpitStructure`, and `SpitfireMk14Cockpit.cs` binds only the 13 dial/compass nodes + `FuelPressureWarningLamp`.
  - **Visual detail note:** Because `SILL_Z = 0.645` is `~150 mm` too high, the throttle quadrant (`Z = 0.330`) and trim wheels (`Z = 0.262`) sit buried deep in a canyon `315–383 mm` below the sill rail (`02-panel-low.jpg`), whereas in `diag__AP1565TW_p019` and `spitfire-mk9/02-panel-low.jpg` the throttle quadrant sits directly beneath the upper longeron. On the spade grip (`02-panel-low.jpg`), `Grip fire button` is bright red instead of dark Bakelite/brass (`photo__...instruments_forward...`).

---

## 5. Colours, Materials & Lighting Read

- **Observed in `01`–`04`:**
  - `SpitfireMk14Cockpit.cs:145-173` applies `cockpit_finish.gdshader` to `CockpitPaint` (`#717b52`), `CockpitFrame` (`#606949`), `CockpitCrackle` (`#282a28`), `CockpitBlind` (`#1c1e1d`), `CockpitBakelite`, `CockpitResin`, and `CockpitWebbing`, giving crisp dial typography (`2048×2048` atlas) and good surface grain on the panel and dials in `02-panel-low.jpg`.
  - **Visual anomalies:**
    - The massive expanse of flat green `Rolled side skin` + `Cockpit sill coaming` + `Pressed frame channel` walls dominates `01-forward.jpg`, `02-panel-low.jpg`, and `03-side-frame.jpg` with uniform olive-green brightness and minimal floor/console contrast, accentuating the boxcar look.
    - On the gunsight (`04-sight-close.jpg`), `G.G.S. range ring` in shiny `"brass"` reads like a bright gold wedding band on a tiny black cylinder rather than the dark-anodized/engraved black & steel Ferranti Mk IID body (`photo__Ferranti_Mark_IID_...CL854.jpg`).
    - `Canopy lock bracket` + giant red `HOOD JETTISON` placard (`03-side-frame.jpg` right foreground) stick prominently off the high flat frame rail (`Y = +0.290`), looking oversized against the bare wall.

---

## 6. Pilot Eye Datum & Ergonomics

- `SpitfireCockpitMotionModel.GetHeroPilotEyeDatum("spitfire-mk14")` = `(0.0, 0.755, 0.05)` Godot (`(0.0, -0.05, 0.755)` Blender).
- **Root ergonomic contradiction:** In `build_spitfire_mk14.py:172`, `BASE_DY = +0.255 m` shifted the entire MH434 wing, wheel wells, flaps, and fuselage bay forward (`FlapL/R` at `Y = -0.105..+0.639`, `FuselageCenter` at `Y = -0.850..+1.150`), and `WINDSCREEN_S = 3.85` / `HOOD_FRONT_S = 4.20` placed the windscreen (`Y = 0.660..1.010`) even further forward—**yet the pilot eye (`Y = -0.050`), seat (`-0.328`), stick (`0.204`), panel (`0.584`), and sight (`0.486`) remained at unshifted Mk IX Y stations (`~0.26–0.38 m` behind the canopy bay)**!
- Combined with `SILL_Z = 0.645–0.665` (`110 mm` below eye vs `234 mm` on Mk IX) and `hood` crown peaking forward at `Y = +0.45` (`188.8 mm` headroom over eye), the pilot sits low in a deep narrow trench behind a distant miniature windscreen with zero over-wing view in `01-forward.jpg`.

---

## 7. Concrete Root Causes & Fix Checklist

1. **[P0] Realign cockpit/canopy/eye longitudinal stations (`tools/blender/build_spitfire_mk14.py:113-173, 1117-1225`, `tools/blender/build_spitfire_mk14_cockpit.py:612-614`, `game/scripts/SpitfireCockpitMotionModel.cs:595`, `art/aircraft/spitfire-mk14/cockpit_geometry.toml:23,27`, `tools/measure_windscreen_geometry.py:75`):**
   - Pick one consistent Y datum relative to the shifted Mk XIV wing (`BASE_DY = +0.255`):
     - **Option A (recommended — preserve wing/exterior CoG and shift pilot/cockpit forward by `+0.255 m`, while pulling `HOOD_FRONT_S` back to match Spitfire proportion):**
       - Set pilot eye to `Y = +0.205 m` (`Z = -0.205f` Godot) in `SpitfireCockpitMotionModel.cs:595`, `cockpit_geometry.toml:27`, and `measure_windscreen_geometry.py:75`; shift seat/stick/panel/sight/consoles forward by `+0.255 m` (`panel_y` ~ `0.839 m`, `sight` ~ `0.741 m`, `0.54–0.63 m` ahead of eye); pull `HOOD_FRONT_S` from `4.20` (`Y = 0.660`) back to `4.32` (`Y = 0.540`, `0.335 m` ahead of eye, matching Mk IX) and `WINDSCREEN_S` from `3.85` (`1.010`) to `3.87` (`0.990`, so `armour_pane` center sits `~0.56 m` ahead of eye instead of `0.885 m`, eliminating the `424 mm` glare-deck tunnel!).
     - **Option B (keep eye at `Y = -0.05` & interior at Mk IX stations):** Pull exterior `WINDSCREEN_S` / `HOOD_FRONT_S` / `HOOD_REAR_S` / `Canopy` / `CanopyHoodGlass` back by `-0.255..-0.375 m` (`WS_FOOT_Y` from `1.010` to `~0.750`, `HOOD_BOW_Y` from `0.660` to `~0.285..0.330`, `HOOD_REAR_Y` from `-0.490` to `~-0.650`, and shift `Fuselage` cockpit cutout / `SillSkirt` to match).
2. **[P0] Lower `SILL_Z` by `~140–155 mm` & restore curved elliptical tub walls (`tools/blender/build_spitfire_mk14.py:129, 445-583`, `tools/blender/build_spitfire_mk14_cockpit.py:608, 1243-1314`, `art/aircraft/spitfire-mk14/cockpit_geometry.toml:23`):**
   - Lower `SILL_Z` in `build_spitfire_mk14.py:129` from `THRUST_Z + 0.515 (0.665)` to `~0.500–0.520 m` (matching Mk IX's `0.497 m` sill height relative to eye `~0.74–0.755`, giving `~230 mm` eye-to-sill drop and restoring clear over-wing visibility in `01-forward.jpg`), and raise the bubble hood crown anchor over the pilot head so `roof_mm` reaches `~220–235 mm`.
   - Narrow `SillSkirt` / cockpit bay flare (`build_spitfire_mk14.py:467-485`) to realistic `~0.37–0.39 m` half-width (`~0.76 m` hood width instead of `0.830 m`) and remove the hard `min(0.355, ox - inset)` vertical clamp in `build_spitfire_mk14_cockpit.py:1247, 1272` (expanding `intrusion_box` X in `cockpit_geometry.toml:23` if needed or conforming `wall_x` smoothly to the curved fuselage contour like `build_spitfire_cockpit.py:467-472`), eliminating the flat vertical fence walls and `60–80 mm` horizontal sill shelves.
3. **[P1] Rebuild Ferranti G.G.S. Mk IID gyro gunsight via `tools/blender/gunsight_geometry.py` (`tools/blender/build_spitfire_mk14_cockpit.py:2058-2130`):**
   - Replace the miniature `72 mm` cylinder + gold brass ring with a historically proportioned rectangular/chamfered Ferranti G.G.S. Mk IID body (`~135 mm` wide × `125 mm` tall), including the angled front wingspan selector face + pointer (`He 177`..`Me 109`), upper-right circular desiccator window, linked side arms, leather crash bar across the sight crossbar, starboard `G.G.S. MK IID` rotary selector/dimmer box, and actually place the currently unused `SPIT14_PLACARDS["Sight"]` (`line 208`) on the switch unit.
4. **[P1] Restore animated cockpit & control nodes (`tools/blender/build_spitfire_mk14_cockpit.py:1533-1588, 1606, 1686-1691, 1938, 1972-1982, 2145-2268`, `game/scripts/SpitfireMk14Cockpit.cs`):**
   - Separate and export live `ControlColumn`, `SpadeGrip`, `RudderPedalLeft`, `RudderPedalRight`, `ThrottleLever`, `PropLever`, `MixtureLever`, `ElevatorTrimWheel`, `RudderTrimWheel`, `NeedleElevTrim`, `ChassisSelector`, `FlapLever`, `GearLampUp`, `GearLampDown`, `CockpitHoodFrame`, and UV-mapped `MirrorPane`, and bind them in `SpitfireMk14Cockpit.cs` (matching `SpitfireCockpit.cs`).
5. **[P2] Fix AP 1565TW panel & starboard drum discrepancies (`tools/blender/build_spitfire_mk14_cockpit.py:1931-2003, 2211-2268`):**
   - Replace round `OilPressure` (`line 1936`) with the AP 1565TW #19 vertical edgewise strip gauge right beside `Turn`, and round `Fuel` (`line 1936`) with the #20 horizontal half-moon `GALLONS FUEL` dial.
   - Move `Voltmeter` (`line 1937`) out from under `Cooling` (`0.246, 0.386`) onto the upper starboard brow above `Rpm` (AP 1565TW #11); move `ElevTrimGauge` (`line 1938`) to lower-port beside `Brakes` (AP 1565TW #27) with live `NeedleElevTrim`; move `T.R. 1143` controller (`lines 2211-2219`) to upper-port panel corner (AP 1565TW #7).
   - Replace starboard `Gear H-gate housing` (`lines 2255-2268`) with the cylindrical black `CHASSIS UP / DOWN` rotary drum shown in AP 1565TW Fig. 3 #74 (`diag__AP1565TW_p020`).
   - Author `ArmourPane` with real `38.1 mm` edge thickness or preserve `CockpitArmourEdge` alignment cleanly once windscreen position is fixed.

---

## 8. References Compared

- **Iron Skies renders inspected:**
  - `01-forward.jpg`, `02-panel-low.jpg`, `03-side-frame.jpg`, `04-sight-close.jpg` (from `renders/spitfire-mk14/`)
- **Primary manuals & diagrams inspected:**
  - `diag__AP1565TW_p018_key_fig1_and_instrument_panel.jpg`
  - `diag__AP1565TW_p019_cockpit_port_side_and_key.jpg`
  - `diag__AP1565TW_p020_cockpit_starboard_side_and_key.jpg`
- **Historical & preserved cockpit photos inspected:**
  - `photo__Ferranti_Mark_IID_gyroscopic_gunsight_Spitfire_CL854.jpg`
  - `photo__Spitfire_Mk_XVIII_at_2006_Oshkosh_Air_Show_Flickr_261274331.jpg`
- **Reference simulator captures inspected:**
  - `il2__01-forward-panel.jpg`, `il2__02-angled-interior.jpg`, `il2__03-right-side-interior.jpg`, `il2__04-dusk-panel-closeup.jpg`
- **Repo files & metrics inspected:**
  - `metrics/spitfire-mk14.json`, `build/cockpit_geometry/spitfire-mk14.json` (Dec 11 baseline), `docs/specs/0055-cockpit-reference-corrections.md`, `docs/research/cockpit-reference-research/spitfire-mk14.md`, `tools/blender/build_spitfire_mk14_cockpit.py`, `tools/blender/build_spitfire_mk14.py`, `tools/blender/gunsight_geometry.py`, `art/aircraft/spitfire-mk14/cockpit_geometry.toml`, `art/aircraft/spitfire-mk14/profiles.json`, `art/aircraft/spitfire-mk14/blueprint.json`, `game/scripts/SpitfireCockpitMotionModel.cs`, `game/scripts/SpitfireMk14Cockpit.cs`, `tools/measure_windscreen_geometry.py`.
- **Reference gaps noted:**
  - No high-resolution open wartime or museum interior macro of an exact Spitfire F Mk XIVe panel is in the library (`photo__Spitfire_Mk_XVIII_...` is an exterior open-canopy three-quarter view of the near-identical Mk XVIII), making `diag__AP1565TW_p018-p020` and `il2__01`–`04` the primary layout references.
