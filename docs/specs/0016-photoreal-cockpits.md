# 0016 — Photorealistic cockpits

**Status:** active (26/26 fleet hero cockpits + fleet cockpit life & FX + Waves 1–3 IL-2 realism polish complete; `26/26` card audit 0 problems)

**Updated:** 2026-12-12

**Area:** aircraft art, rendering, tools

## Goal

Make the Spitfire LF Mk IX recognizable from the pilot's seat, with a readable
working panel and daylight materials. Use the Paris landmark art as the quality
bar and make the process repeatable for other tier-A aircraft.

## Current state

The legacy `CockpitInterior` holds a simple tub and a few live needles.
`CockpitPanel` supplies its generic instrument overlay. The LF Mk IX has a
separate hero GLB (246,485 triangles, 37 base-pass surfaces) with a 2K atlas
and short-range contact AO baked into UV2. See the [recipe](../aircraft-playbook.md#hero-cockpit)
and [sources](../art/aircraft-references.md#hero-cockpit-spec-0016).
The cockpit cutaway uses its own closed skins, pressed channels and controls,
and replaces the legacy canopy frame with a slim hood, framed front armour and
curved Perspex quarters. Small fasteners, seams and harness stitches are
geometry; the finish shader derives micro-normal detail from procedural relief.

`AircraftVisual` loads each hero asset on entry to cockpit view; **all 26/26 flyable
aircraft now ship dedicated 3D hero cockpits** (through `ju52-3m`, merge `c32d412b`).
`SpitfireCockpit`, `SpitfireMk14Cockpit`, `TempestCockpit`, and `FighterCockpit` bind
the live instruments, glazing, controls, and sights across single-seat fighters,
twins, tri-motors, four-engine heavy bombers, and turbojets. Single player accepts
`--cockpit-overlay` to restore the 2D overlay, `--legacy-cockpit` for A/B review, and
`--no-cockpit-life` to opt out of engine-RPM / G-inertia cockpit life.

Fleet-wide **Showcase Cockpit Life** (`FleetCockpitLifeModel.cs`, enabled via
`AircraftVisual.UsesShowcaseCockpitLife` across all 26 aircraft) drives calibrated
panel and pilot-eye harmonic vibration plus G-induced head inertia with zero per-frame
allocations: crisp piston fighter rumble/buzz (`spitfire-mk9` bit-identical to
`SpitfireCockpitMotionModel`), damped lower-frequency heavy bomber/transport vibration
keeping quad/tri engine clusters sharp, and smooth low-amplitude high-frequency turbine
hum on turbojets (`me262-a1a`, `ar234-b2`). Fleet-wide **Showcase Combat & Atmospheric
FX** (`SpitfireCombatFx.cs` + `FleetCombatFxModel.cs`, enabled across all 26 aircraft)
derives real-wingspan wingtip vortices, 1–4 engine contrails from real propeller/nacelle
positions (clearing centerlines behind the tailplane on single-engine fighters and
`ju52-3m`), per-propeller humid piston prop-tip condensation rings (skipped on jets),
data-driven weapon muzzle flashes/chutes/belting (skipped on unarmed transports and
heavy bombers without pilot forward guns), ballistic hit sparks/impact decals, and
coolant/oil/fire damage plumes. Visual proofs live in
[`docs/media/cockpits/fleet-fx-compare/`](../media/cockpits/fleet-fx-compare/).

| Type | Detailed fit | Review |
| --- | --- | --- |
| Spitfire LF Mk IX | High-back, Mk II reflector (showcase refit to MH434 exterior; 248,543 tris, 1,628 named parts, dedicated finish shader) | Geometry gate 0 defects (glazing 0.11 mm, frames 5.25 mm, clearance 244.19 mm); GPU before/after reviewed |
| Spitfire F Mk XIVe | Low clear-view hood, Gyro Gunsight Mk II | Continuous swept bow; geometry fix 0 defects; owner-eye reviewed |
| Bf 109 G-6 | Angular Erla Haube, clear rear armour, centreline Revi 16 B; 110,816 triangles, 42 GLB surfaces (4 shadow-only), one 2K atlas | Geometry look rework: 0 defects; owner-eye and gallery reviewed |
| Bf 109 K-4 | Ring-fitted Erla Haube, K-4 MW 50 panel, centreline Revi 16 B; 120,371 triangles, 43 GLB surfaces, one 2K atlas | Geometry fix: 0 defects; visual proof reviewed |
| Fw 190 A-8 | Late blown canopy, flat internal armoured windscreen, opaque head armour, centreline Revi 16 B; 80,486 triangles, 38 GLB surfaces, one 2K atlas | Geometry fix: 0 defects; owner-eye and gallery reviewed |
| Fw 190 D-9 | Late blown canopy, D-9 interior offset, flat internal armoured windscreen, centreline Revi 16 B; 70,766 triangles, 38 GLB surfaces, one 2K atlas | Geometry fix: 0 defects; owner-eye and gallery reviewed |
| P-51D-25 | Frameless sliding bubble, K-14A; 76,503 triangles, one 2K atlas; build-time card audit (dials/placards face the eye, unmirrored, upright) | Owner-review polish 2026-12-11: every dial/placard upright, one windscreen rear frame, slim K-14A; gate 68 → 54 |
| P-47D-25 | Early bubble hood, N-9 fixed reflector; 65,658 triangles, 38 GLB surfaces, one 2K atlas | Geometry fix: 0 defects; owner-eye and gallery reviewed |
| Typhoon Mk Ib | Late sliding bubble hood, RAF Mk II reflector; 40,971 triangles, 41 GLB surfaces, one 2K atlas | Geometry fix: 0 defects; owner-eye and gallery reviewed |
| Tempest V | Sliding bubble hood, flat windscreen, Hawker panel and Gyro Gunsight Mk II; 244,726 triangles, 41 GLB surfaces, one 2K atlas | Geometry fix: 0 defects; owner-eye and gallery reviewed |
| Me 262 A-1a | W.Nr. 500071 / R7 fit: faceted fixed windscreen, right-hinged centre hood, Revi 16 B and paired Jumo instruments; 62,362 triangles, 40 GLB surfaces, one 2K atlas | Geometry gate: 0 defects; frame time 1.04 → 1.04 ms; [pilot-eye and gallery proof](../media/cockpits/me262/README.md); owner review pending |
| P-38J-25 | Central nacelle, open control wheel, N-3B reflector, paired Allison instruments, main switch box and three trim controls; 52,255 triangles, 41 surfaces, one 2K atlas | Geometry gate: 0 defects; frame time 1.04 → 1.08 ms; [pilot-eye and gallery proof](../media/cockpits/p38j/README.md); owner review pending |
| Mosquito FB VI | Side-by-side crew, Mk II reflector and flat armoured screen, paired Merlin instruments; 55,167 triangles, 42 surfaces, one 2K atlas | Geometry gate: 0 defects; frame time 1.14 → 1.12 ms; [pilot-eye and gallery proof](../media/cockpits/mosquito-fb6/README.md); owner review pending |
| Bf 110 G-4 | Two-seat night-fighter greenhouse, Revi 16 B, paired DB 605 instruments (`0fab0aea`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| Ar 234 B-2 | Glazed nose cabin, paired Jumo 004B turbine instruments (`9f6b0d27`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| A-20G-25 Havoc | Single-pilot greenhouse, paired R-2600 instruments & forward gun bay (`fd78409b`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| Ju 88 A-4 | Stepped Kanzel glazed cockpit & paired Jumo 211 instruments (`400fad83`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| B-25J Mitchell | Dual-pilot flight deck, paired R-2600 instruments & central pedestal (`c2a4de9e`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| B-26B Marauder | Dual-pilot flight deck, paired R-2800 instruments & windscreen framing (`f5f62af1`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| He 111 H-16 | Asymmetric glazed nose cockpit & paired Jumo 211 instruments (`58fb9ea0`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| C-47A Skytrain | Dual-pilot transport flight deck, paired R-1830 instruments & pedestal (`b351618e`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| B-17G Flying Fortress | Dual-pilot heavy bomber flight deck, quad R-1820 cluster & throttle quadrant (`5925c8f1`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| B-24J Liberator | Dual-pilot heavy bomber flight deck, quad R-1830 cluster & wide greenhouse (`91a6fe2f`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| Lancaster B Mk I | RAF single-pilot flight deck, blind-flying six-pack & 12-dial quad Merlin cluster (`0c775c4d`) | Showcase 3D hero cockpit merged; cockpit smoke & live cockpit-life proof verified |
| Halifax B Mk III | RAF heavy bomber flight deck, quad Hercules engine cluster & greenhouse (`3703ef5c`) | Showcase 3D hero cockpit merged; cockpit smoke & geometry verified |
| Ju 52/3m | Dual-pilot corrugated transport flight deck & tri-motor BMW 132 cluster (`c32d412b`, **26/26 complete**) | Showcase 3D hero cockpit merged; 26/26 fleet hero cockpits complete |

**Armoured windscreen refraction (2026-12-10).** The thick flat armour panel displaces the
line of sight without bending it (the "periscope" over the nose). `ArmoredWindscreenView`
fits each cockpit's `ArmourPane`, computes the exact Snell's-law shift of the view ray with
`ArmoredWindscreenOptics` (sourced per-aircraft thickness table), moves the camera by it and
counter-shifts the interior through `SetCockpitPanelOffset`. Instruments and the reticle stay
fixed; the cowling sinks 0.3–1.5°. It is render-only, has zero extra draw calls, is shared by
single player and multiplayer, and is controlled by the `Armoured glass refraction` setting
(default on, `--no-glass-refraction`). Study, measurements and the rejected `SubViewport`
portal (+1.05 ms GPU) are in
[`docs/research/armored-windscreen-refraction.md`](../research/armored-windscreen-refraction.md).

**Gunsight boreline (2026-12-12).** One eye table serves every cockpit consumer:
`SpitfireCockpitMotionModel.GetHeroPilotEyeDatum`, plus `GetPilotEyeDatum` for the legacy
fallback. `Main`, `MultiplayerMain` and `FighterCockpit` no longer carry their own copies,
so single player and multiplayer agree. The Python mirrors (`measure_windscreen_geometry.py`,
`cockpit_card_audit.py`, `cockpit_geometry.toml`) are pinned by
`tests/python/test_hero_eye_datum.py`.

`python3 tools/measure_windscreen_geometry.py --check` audits the level reticle boreline of
all 14 armoured-windscreen fighters: exterior nose bare and through the glass, interior
occluders by part name, reflector alignment, headroom and the runtime eye-shift weight at 0°
and −2°. All 14 pass. The Fw 190 A-8/D-9 cowling crown now grazes the boreline bare and sits
1.09° / 1.26° under the '+' with refraction on, which is the operational periscopic clearance
the armoured glass gives. Details and proof are in research §3.1.

## Requirements and constraints

- Use the nominal Blender eye at `(0, -0.05, +0.72)` m unless the shipped
  canopy requires a type-specific offset; retain the canopy and interior
  node contract. Select detailed interiors only in cockpit view.
- Author geometry and PBR textures from scratch. Use the type's pilot's notes
  and dated photos for layout, never as texture inputs or shipped images.
- For the revised hero cockpit, target 150,000–300,000 triangles, 32 MiB
  resident textures and 80 base-pass draws, with a 2K–4K material atlas.
  The cockpit-view frame-time budget is +20% against the legacy cockpit.
- Drive the panel from existing simulation outputs. Do not change the flight
  model or aircraft data. Preserve the overlay for non-hero types.

## Plan

1. [x] Document the recipe and author the Spitfire interior.
2. [x] Bind the live panel and keep the overlay optional.
3. [x] Capture and measure the result.
4. [x] Refine canopy, structure, controls and materials; capture and measure
   the revised fit. The owner accepted round 2 on 2026-12-03 as the fighter
   cockpit bar.
5. [x] Apply that bar in order to the Bf 109 G-6, Fw 190 A-8, P-51D-25,
   P-47D-25 and Typhoon Mk Ib. Verify and record each fit before starting the next.
6. [x] Review round 2: replace the G-6 hoop with Erla flat
   framing, fit the Mustang, Thunderbolt and Typhoon eye positions to their
   seats and reflectors, and revise the Tempest V panel and hood. Compare
   all seven at a common lens and benchmark changed types against current main.
7. [x] Drive the Bf 109 G/K geometry-fix round from the ranked gate: fit every
   pane, frame and mount, centre the Revi on the eye datum, preserve the
   thresholds, and re-run the owner-eye review.
8. [x] Drive the Fw 190 A-8/D-9 geometry-fix round from the ranked gate: fit
   every pane, frame and mount, put both Revi 16 B assemblies on the pilot-eye
   centreline, retain the shipped exterior loft, and re-run the owner-eye review.
9. [x] Drive the P-51D-25/P-47D-25 geometry-fix round from the ranked gate:
   preserve the shipped bubble-canopy lofts, fit every pane/frame/mount and
   correct the P-47 panel orientation, then re-run the owner-eye review.
10. [x] Drive the Typhoon Mk Ib/Tempest V geometry-fix round from the ranked
   gate: preserve both cited bubble lofts, fit every pane/frame/mount and
   correct both panel classifications, then re-run the owner-eye review.
11. [x] Drive the Spitfire LF Mk IX/F Mk XIVe geometry-fix round from the
   2026-12-04 ranked gate: preserve the IX's owner-accepted look, fit every
   remaining pane/frame/mount within its existing proportions, replace the
   XIVe hard-coded flat windscreen members with a continuous ring-following
   bow, then re-run the owner-eye and performance review.
12. [x] Fit and verify the Me 262 A-1a hero cockpit (spec 0011 W2-07);
    roster column 7 stays open pending owner review.
13. [x] Fit and verify the P-38J-25 and Mosquito FB VI hero cockpits
    (spec 0011 W2-04 and W2-03); leave roster column 7 for owner review.
14. [x] Complete the remaining 13 multi-engine, jet, heavy bomber, and transport
    3D hero cockpits (`bf110-g4`, `ar234-b2`, `a20g`, `ju88-a4`, `b25j`, `b26b`,
    `he111-h16`, `c47`, `b17g`, `b24j`, `lancaster-b1`, `halifax-b3`, `ju52-3m`)
    — **26/26 all-fleet hero cockpits complete** (`c32d412b`).
15. [x] Roll out calibrated **Showcase Cockpit Life** (engine-RPM vibration +
    G-induced head inertia per airframe class) and data-driven **Showcase Combat
    & Atmospheric FX** (real-span wingtip vortices, 1–4 engine contrails, piston
    humid prop-tip condensation rings, weapon muzzle flashes/chutes/belting, hit
    sparks/decals, and coolant/oil/fire damage plumes) across all 26 aircraft
    while keeping `spitfire-mk9` 100% preserved and deterministic gates bit-identical.

## Me 262 A-1a — 2026-12-05

F. D. Van Wart's [Me-262 A-1 Pilot's Handbook, F-SU-1111-ND](https://zenoswarbirdvideos.com/Images/Me262/262PilotHandbook.pdf),
sections 1–2 and references to figures 2–4, documents the electric stabiliser,
fuel system, right-hand canopy hinge and left-hand controls. The German
[Me 262 A-1 Bedienungsanleitung](https://www.manualslib.de/manual/1459114/Messerschmitt-Me-262-A-1-Serie.html),
sections I.B and II.E–III.E, verifies the cockpit equipment and engine/fuel
instruments. Gauge placement and finish follow Peter W. Cohausz's
[drawing and apparatus list from period W.Nr. 500071 photographs](https://www.deutscheluftwaffe.de/cockpitprofil-me-262-a-1a):
262.904-001 RLM 66 plywood main board, raised Fl 22000 blind-flight row,
paired engine instruments at right, Revi 16 B above, SZKK controls and
the fitted R4M control tray below. The type's period glazing arrangement
was cross-checked against the [museum airframe view](https://commons.wikimedia.org/wiki/File:Messerschmitt_Me_262.jpg)
and the roster three-view before fitting: the original smooth bubble was
replaced with the flat centre screen, side quarters, separate hood and aft
glazing. The source scene keeps its paint atlas and non-cabin geometry.

The hero model uses the same canopy station datum; the armour face is offset
90 mm from the outer face, with a continuous rebate on the inner perimeter.
The geometry gate measured 0 defects: 0.00 mm hood fit, 9.51 mm maximum
inner armour-to-rebate vertex distance, 2.58 mm worst nearest frame-to-glass
gap, 107.08 mm clearance, 24.06° panel angle and sight offset of 0.00 mm
lateral / 2.50 mm vertical. The flat pane's floating-test exception is for
its centre sample; its edges are checked against the actual rebate.

The panel displays IAS, altitude, climb, attitude, heading, slip, RPM and
exhaust temperature per engine, gear, elevator/stabiliser trim and rudder
trim. Both fuel needles display the same **estimated fraction** from total
fuel mass; the paired labels disclose this rather than implying separate
tank telemetry. Pressure, oxygen, clock, starter, charging and R4M cockpit
controls are not simulated here. The hero hides the generic instrument
overlay; `--legacy-cockpit` still selects the fallback for A/B review.

```bash
scratch="$HOME/.cache/iron-skies/cockpit-me262"
python3 tools/blender/fighter_dial_atlas.py me262-a1a "$scratch/dials.png"
flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
  --python-exit-code 1 --python tools/blender/build_me262_cockpit.py -- --atlas "$scratch/dials.png"
flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
  --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft me262-a1a
python3 tools/check_cockpit_parts.py build/cockpit_parts/me262-a1a_cockpit.glb \
  game/assets/aircraft/me262-a1a/model/me262-a1a_cockpit.glb
```

The separate player GLB adds 4,520,948 bytes. The renderer smoke passed,
the uncapped 1280×720 fallback/hero comparison measured **1.04 → 1.04 ms**
(**0.00%**), and the Me 262 takeoff golden stayed at **983 m**, tick
**9208**, hash `0C67CA521E2FE7AB`. All materials and the A/B recipe are
listed in the [review notes](../media/cockpits/me262/README.md).

## P-38J-25 — 2026-12-05

The U.S. Army Air Forces [AN 01-75FF-1 flight operating instructions](https://www.theshermantank.com/wp-content/uploads/2015/12/PilotsFlightOperatingInstruction-for-Army-Models-P-38H-J-L-1-L-5-and-F-5b.pdf)
provide the layout: fig. 4 (port cockpit and paired engine levers), fig. 5
(main switch box), fig. 7 (starboard cockpit), fig. 8 (J-25 panel), and fig. 9
(open wheel with the J-25 dive-flap switch). The switch is fitted as an inert
cockpit detail. The fit uses an N-3B reflector and the two side-window cranks
with a rear-hinged hood, modelled closed. The shape follows the unchanged roster
[AN 01-75FF-2 loft](../art/aircraft-references.md#lockheed-p-38j-25-lo-lightning-p38j-w2-04),
checked against the manual and the [Planes of Fame J-20](https://planesoffame.org/aircraft/plane-P-38J).
It retains the roster loft's rounded screen approximation; the more faceted
historic windscreen would require an exterior refit.

The two engine stacks separately display RPM, manifold pressure, coolant and
oil temperatures; pressure faces are INOP, not fed with substitute values.
The window wells and low, aft controls leave the main board in view from the
pilot station. All three trim indicators follow the rendered controls.
For the player-only hero view, the renderer opens the original closed skin
inside the liner and swaps the canopy and frames. Chase, gallery and
`--legacy-cockpit` still use the original skin; there are no exterior asset
or flight-data changes.

The take-off golden remains **1,153 m**, tick **7271**, hash `8DB3F3D61461D2C6`.

## Mosquito FB VI — 2026-12-05

Air Ministry [A.P. 2019E-P.N., *Pilot's Notes for Mosquito FB.6*](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/mosqito-fb-6.pdf),
Part I §18 and Part V figs. 1–3, govern the centre, port, and starboard
layout: engine instruments at the left of the blind-flight group; elevating
and directional trim controls at the port seat, front coaming and lower
panel. The pilot sits at left behind a Mk II reflector and spade grip. The
navigator has a separate seat, harness, chart board, intercom and wireless
shelf at right. The glass follows the unchanged FB VI roster loft, checked
against the November 1944 MAP 336 fighter-bomber sheet and the
[MM417 side photograph](https://www.iwm.org.uk/collections/item/object/205126988).
The central armoured windscreen is flat; the side lights retain the
exterior's low-poly bulge rather than changing the exterior.

The two engine stacks separately display RPM, boost (gauge psi), radiator
and oil temperature. Oil pressure, cockpit switches and station equipment
without simulation telemetry are INOP; the spade-grip buttons are inert
visual details. Trim indicators follow all three rendered control axes.
The hero opens the exterior roof only inside the cockpit view. It does not
change the exterior assets, the fallback, or flight data.

The take-off golden remains **738 m**, tick **5025**, hash `375A4B1DF94FBA46`.

To regenerate either twin fit, build its original dial atlas and then its
player and gate-only meshes before running the geometry gate below:

```bash
id=p38j # or mosquito-fb6
scratch="$HOME/.cache/iron-skies/cockpit-twins"
mkdir -p "$scratch"
python3 tools/blender/fighter_dial_atlas.py "$id" "$scratch/$id-dials.png"
flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
  --python-exit-code 1 --python "tools/blender/build_${id//-/_}_cockpit.py" -- \
  --atlas "$scratch/$id-dials.png"
python3 tools/check_cockpit_parts.py "build/cockpit_parts/${id}_cockpit.glb" \
  "game/assets/aircraft/$id/model/${id}_cockpit.glb"
```

## Geometry gate

`tools/blender/check_cockpit_geometry.py` imports `<id>_lod0.glb` and
`<id>_cockpit.glb` in the same identity frame used by `AircraftVisual`, then
measures them with `tools/cockpit_geometry/`:

1. glazing and windscreen mount fit to the exterior canopy BVH (10 mm / 5 mm);
2. frame-to-glass fit and local member width/depth (10 mm / 45×35 mm);
3. connected cockpit island support (5 mm to another island or exterior skin);
4. cockpit-to-skin penetration and exterior intrusion (5 mm);
5. hood containment, 80 mm head and 100 mm eye clearance, sight-line
   tolerances (15 mm lateral / 25 mm vertical), panel normal (25°) and bow;
6. optional mirrored pairs (10 mm).

Each fit's explicit names, materials, eye, measured bow and reasoned exceptions
live in `art/aircraft/<id>/cockpit_geometry.toml`. The wrapper prints a human
table, writes `build/cockpit_geometry/<id>.json`, and renders 1280×720
pilot/top/side diagnostics plus forward/aft inside-cockpit crop views. Cockpit
joins record a pre-join `_PART_ID` glTF
vertex attribute plus `<id>_cockpit_parts.json`; every check and every red
overlay is therefore per authored part, not per tiny connected island.
Provenance is gate-only: the shipped player GLB strips `_PART_ID` (the game
never reads it and it costs ~7 % of the file), and the geometry gate reads a
gate-only copy under `build/cockpit_parts/` that is cross-checked to describe
exactly the same POSITION/index geometry as the shipped GLB.
Rivets, screws, labels and needles stay detail of their authored fit and are
not counted as independent floating components. Skin penetration uses 24
exterior viewpoint rays, excluding glancing through the canopy; it does not
apply ray parity to the open fuselage shell. The pure numpy core is covered
without Blender by `tests/python/test_cockpit_geometry.py`.

```bash
flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
  --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- \
  --aircraft <id>
```

Run all fits with `tools/check_all_cockpits.sh`; it continues after failures so
every JSON, three diagnostic views and at-most-20 ranked 560×420 crops are
produced, then exits 1. Defect crops use the projected authored-part bounds,
from the forward or aft pilot eye, with the part red and the rest dimmed. The
2026-12-04 calibrated baseline is
[geometry-baseline.md](../media/cockpits/geometry-baseline.md). A cockpit merges
only with zero authored-part failures or a physical TOML exception whose
diagnostic crop demonstrates why the exception is not hiding placement.

### Bf 109 geometry-fix round — 2026-12-04

The G-6's 65-point Erla ring, armour corners and quarter panes now follow the
same exterior sample as K-4. The G-6 glazing maximum is **2.38 mm** (from
61.99/59.20 mm), the Erla/armour mount gap is **0.00 mm** (from 101.81 mm),
and the failing bow/seal are **0.69/0.14 mm** (from 22.22/33.21 mm).
The rear armour has a physical centre mount, and the `FuelLine` placard is
attached to the starboard enclosure. K-4 keeps its **2.50 mm** canopy fit and
receives the same placard support fix. Both final reports contain **0 defects**.

The complete Revi 16 B assemblies are on x=0, including the foot, casting,
collimator, label, reflector and clamps. The measured lateral error is
**0.00 mm** (from 36.00 mm) with a 19.50 mm vertical difference, inside the
25 mm vertical allowance. `Main.cs` is unchanged: the eye was already at the
centreline; the authored sight was displaced.

The historical G-6/K-4 crops in `geometry-baseline.md` were regenerated with
the new part-bounds renderer. The before/after owner-eye pairs are under
[`bf109-fix/`](../media/cockpits/bf109-fix/). Ground and straight views show
the G-6's old angular bow replaced by slim ring-following members and the
quarter panes sitting on their own rails. The K-4 canopy is unchanged and
already reads correctly; the visible change there is the centred sight.
Sun-ahead and sun-behind do not introduce a floating frame or detached pane.
In bank, the canopy and sight remain aircraft-fixed while the horizon tilts.

Matched 1280×720 cockpit telemetry against the parent GLBs measured
**5.21 → 5.21 ms (+0.00%)** for G-6 and **5.30 → 5.30 ms (+0.00%)** for
K-4, both below the 5% comparison cap. Both `cockpit_smoke_test.sh` runs
passed. The G-6 takeoff remained **728 m**, tick **5713**, hash
**B470DA1E689D109F**; 635 .NET tests, 436 Python tests, the game build and
the licence check passed.

### G-6 hood look rework — 2026-12-04

Owner review correctly rejected the first 19-point fix: fitting a superellipse
at every sample produced a faceted/beaded round hoop, even though the
measurements passed. The selected late G-6 is the **side-hinged Erla Haube**,
not the earlier birdcage hood. The 7./JG 108 summer-1944 photo records flat
leaning side panels, a shallow nearly flat roof, small corner transitions, the
heavy armoured windscreen and an uncluttered sliding hood; the Smithsonian
G-6/R3 CC0 cockpit photo corroborates the same trapezoid from inside
([source record](../art/aircraft-references.md#messerschmitt-bf-109-g-6)).

`tools/blender/build_bf109.py` now uses the K-4 `c77b841` panelled half-section:
straight sides, a gently crowned roof and explicit small-radius corners,
resampled to 65 points for the exterior glass and legacy bows. The obsolete
`HoodMid` and `HoodRear` hoops are removed. `build_bf109_cockpit.py` uses one
continuous swept `Straight Erla bow` per station and a continuous seal, not one
box per ring segment. The 0.00 mm sight-centre and all prior mount fixes remain.

Full-bake blueprint side/top IoU is unchanged: **0.9693/0.9813 →**
**0.9693/0.9813**; mean/p95 side outline distance remains
**1.6/7.0 cm**, and top remains **2.8/5.0 cm**. The generated G-6 files are
LOD0 **21,442 tris / 12,220,100 B**, LOD1 **8,643 / 339,948 B**, LOD2
**3,054 / 168,024 B**, and the 951 px impostor. The exterior `.blend`, AO,
normal and paint bake were regenerated by the existing builder.

The final geometry report is **0 defects**: glazing 2.38 mm, frame worst
7.73 mm, bow gap 0.69 mm, seal gap 0.14 mm, floating/skin/pilot PASS. K-4
remains **0 defects**. The original-`main`/final pilot pairs in
[`bf109-fix/`](../media/cockpits/bf109-fix/) cover ground, straight, bank,
sun-ahead and sun-behind. The final G-6 hood now reads as a trapezoid with
long flat sides and a flat crown; the bow is visually continuous rather than a
string of blocks. The K-4 result remains visually unchanged. Exterior front,
front-3/4 and starboard-side captures are included: the hood has an angular
flat-panel profile with no intermediate birdcage hoops. The canopy is still
stylised by the shared dark glass shader, so the roof panel transitions are
less visible in the dark gallery side view than in the seat.

### Fw 190 A-8/D-9 geometry-fix round — 2026-12-04

The shipped A-8 and D-9 exterior lofts already have the late blown hood
cross-section: broad rounded sliding glass, a flattened crowned top, sill
rails, heavy windscreen framing and rear head armour. The captured Huber
and FM 30-30 cross-checks in the source record do not justify an exterior
rewrite, so `build_fw190.py`, `build_fw190d.py`, the LODs, blueprint data and
aircraft data remain unchanged. The A-8 hero view retains the separate flat
internal armoured windscreen pane behind the exterior windscreen; the D-9
uses the same installation at its aft canopy station.

The A-8's 18 ranked defects are now **0**. Continuous sill/track sweeps
improved from 35.13/35.00 mm to a 17.56 mm worst section, the 25.52 mm liner
intrusion is inside skin, the armour retainer/conduit saddles/grip/tank selector
are supported and glazing is 8.42 mm to the exterior. The D-9's 18 defects are
also **0**. Removing double translation from strip/instrument export puts its
armour exactly in the rebate (**90.60 → 0.00 mm**), the 11.26 mm hood becomes
0.00 mm on the 16×21 exterior grid, and all dial, bracing, loom and control
failures are supported. Both frame, floating, skin and pilot checks pass with
no TOML exception or threshold change.

The DCS *Fw 190 A-8 Flight Manual* cockpit diagrams used in the source record
put the Revi 16 B body/reflection plane over the control column
([source record](../art/aircraft-references.md#focke-wulf-fw-190-a-8)).
The model eye is already x=0, so both complete sight assemblies now have
0.00 mm lateral error (from 17.00 mm; the reported sight-line defect magnitude
was 17.50 mm) and 17.50 mm vertical error, inside the 25 mm allowance.

Original-main/final pairs in [`fw190-fix/`](../media/cockpits/fw190-fix/)
cover ground, straight, banked, sun-ahead and sun-behind for both types.
Exterior front, front-3/4 and starboard-side captures show that the A-8 and
D-9 still read as bulged Fw 190 hoods. The geometry correction is most visible
in the D-9: instruments are seated on their panel, the internal glass meets
its rebate and the Revi aperture is on the eye ray. In the A-8 the visible
change is subtler: the continuous bows stay in place while the unsupported
small fittings and 1–3 cm sight offset disappear. Banked and backlit views
show no detached panes or hopping frame segments.

Matched 1280×720 cockpit telemetry against the parent GLBs measured A-8
**5.21 → 5.21 ms (+0.00%)** and D-9 **5.09 → 4.86 ms (−4.52%)**, both below
the +5% comparison cap. G-6/K-4 cockpit smoke, 635 .NET tests, 437 Python
tests, the game build and licence check passed. Takeoff remained byte-identical:
A-8 **812 m**, tick **5658**, hash **182EE44946A04D0F**; D-9 **724 m**, tick
**5191**, hash **F6CA00E3C826E558**.

### P-51D-25/P-47D-25 geometry-fix round — 2026-12-04

The exterior checks kept both builders unchanged. The Mustang still has the
low, frameless sliding bubble with the separate flat armoured front pane, and
the Thunderbolt retains the broad early bubble and swept windscreen. The cited
pilot's-manual/source record in
[`aircraft-references.md`](../art/aircraft-references.md#north-american-p-51d-25-mustang)
and the P-47 D-25 bubble confirmation did not justify a canopy-object rewrite;
only the cockpit GLBs were changed.

The P-51's 18 defects are now **0**. Its hood and armour use the exterior's
exact 18 stations, the armoured pane is sampled at the windscreen/bow ring,
and the rail is a continuous swept member rather than a deep sheet
(`build_p51d_cockpit.py:34`). Armour glazing improves **29.03 → 1.90 mm** and
the hood/armour mount **17.53 → 1.57 mm**. The visor is moved back inside the
shell, the rubber seal stops above the sill, and the visor, seal and track
penetrations are gone (`:78`). Rail section depth is **48.21 → 4.66 mm**.
Release bosses/pins, lever spindles, pedal ribs, hose saddles and console clamps
provide physical support for every formerly floating part (`:169`, `:201`,
`:236`, `:242`, `:252`). The K-14A remains within the eye line at
**10.00 mm lateral / 2.50 mm vertical**. There is no TOML exception.

The P-47's 11 defects are now **0**. Interpolating every armoured-pane vertex
between the exterior's 18 canopy stations removes the flat-chord mismatch
(`build_p47d_cockpit.py:23,47`); glazing is **12.61 → 0.00 mm** and the
hood/armour mount is **3.35 mm**. The 55.14° panel reading was not a real
55° rotation: the floorboard, horizon ball and horizontal upper deck were
classified as panel material and dominated the normal sum. The backing is now
structure and the black forward instrument-panel face is carried on a broad
2 mm mounting web (`:101-106`), giving **55.14 → 16.88°**. The first implementation
put that face behind its olive support and regressed the pilot view; the
reworked face is now ahead of the support while the gauges remain ahead of both.
The black finish is cited to the period AN 01-65BC-1A cockpit diagrams,
cross-checked against the registered DCS figure 43
([source record](../art/aircraft-references.md#republic-p-47d-25-re-thunderbolt)).
Flanges/rails are continuous sweeps,
the rear seal is not duplicated, the closure is inset, and wiring/handles have
real spindles and saddles (`:173`, `:225`, `:267`). Rail depth is
**41.70 → 4.66 mm**. The revised TOML corrects the flange name from
`Inner perimeter flange*` to `Inner flange*`; thresholds and exceptions are
unchanged.

The parent/final authored-part material audit found **zero shared P-51D
colour assignments changed**. P-47D has exactly three intentional shared
material changes, all to prevent non-panel structure from contaminating the
normal: `Deep heelboard` `CockpitCrackle → CockpitPaint`,
`Forged instrument support` `CockpitBlind → CockpitPaint`, and
`Upper deck under windscreen` `CockpitCrackle → CockpitPaint`. The original
black stepped panel was split into an olive structural support plus a new
black `CockpitCrackle` front face and mounting web. All other P-47D shared
parts retained their material assignments; added brackets/saddles are new
geometry rather than recolours.

The left/right owner-eye pairs in
[`us-fix/`](../media/cockpits/us-fix/) show the parent and final at ground,
straight, 25° bank and sun-ahead/behind headings. The Mustang's panel remains
readable and its frames are smooth and seated; the visor and rails no longer
project through the skin. The Thunderbolt's panel changes most visibly: the
dash faces the eye squarely rather than reading as a skewed set of good
components, and the top bow/side rails stay continuous in bank. Fine dark
gauge marks remain the accepted daylight/backlight limitation. Exterior
front, front-3/4 and starboard-side captures show the unchanged bubble
canopies; no exterior builder, LOD, blueprint or impostor changed.

Matched 1280×720 hero-cockpit telemetry against `9ccd240` measured
P-51 **6.25 → 6.25 ms (0.00%)**, **448 draws**, primitives
**761,817 → 751,824**; P-47 **6.25 → 6.25 ms (0.00%)**, draws
**461 → 460**, primitives **808,373 → 801,397**. Both pass the brief's
5% cap. Both cockpit smoke tests passed. Takeoff remained byte-identical:
P-51 **600 m**, tick **4623**, hash **AE27AF53C150EA0C**; P-47
**1169 m**, tick **8068**, hash **70A87CAE539A105F**. The final proof ran
651 .NET tests, 439 Python tests, the game build and licence check.

### Typhoon Mk Ib / Tempest V geometry-fix round — 2026-12-04

The exterior review retained both shipped Hawker bubble lofts. Typhoon is the
late sliding-bubble configuration (not the FM 30-30 car-door source), while
Tempest is the Series-2 bubble documented by the August-1944 recognition card.
Neither `build_typhoon.py` nor `build_tempest.py`, their LODs, blueprint data,
aircraft data or impostors changed.

Typhoon's 15 authored-part defects are now zero. The hero hood uses the
exterior's exact 20 stations and 25-point rings; armour glazing and the hood
mount are sampled on those same vertices (`build_typhoon_cockpit.py:24,41`).
Armour/hood/mount measure **14.99/10.28/5.81 mm → 0.01/0.00/0.00 mm**.
Continuous swept rail webs replace the deep rail/sill sheets and the duplicate
runner is removed because the exterior `CanopyRail*` remains the physical
runner. The worst classified frame section is **6.80 mm**. Rudder, column,
sight, lever and line retainers attach the eight formerly floating ranked
parts; skin penetration is zero. The RAF Mk II remains on the eye line at
**4.50 mm lateral / 4.50 mm vertical**, and a black forward mounting web
separates the readable panel normal from its beveled carrier:
**35.09 → 19.65°**.

Tempest's 19 defects are now zero. The armoured windscreen uses the exact
exterior ring at its front/bow stations and both quarter panes are sampled
along the 25-point bubble cross-sections rather than a straight interpolation
chord (`build_tempest_cockpit.py:489,536`). Quarter glazing improves
**31.99/32.14 → 3.21/3.07 mm**, armour **25.74 → 0.59 mm**, the
hood/armour mount **10.17 → 0.00 mm**, and the worst frame section
**6.18 mm**. The windscreen extrusion is only 4/5 mm inside its pane edge;
mirror, pedal clevises, column flange, harness anchors and radio lead saddles
are physically attached. The redundant hood seal/runner objects are removed in
favour of the continuous bows and exterior tracks. The Gyro Gunsight Mk II is
centred at **0.00 mm lateral / 0.00 mm vertical** and the dedicated black
panel face changes **84.67 → 23.19°**.

Neither threshold nor exemption changed. The `_PART_ID` material audit found
no existing Typhoon or Tempest part recoloured. Each new panel face uses the
exact parent crackle RGB under a distinct `CockpitPanelFace` name; new mounts
use existing frame/steel materials. Joined line/strap/lead parts gain only
their newly authored connector's existing frame/steel slot. Typhoon's
duplicate `Rail runner*`, `Cabin sill roll*` and unused rail screws are
removed, as are Tempest's duplicate `Hood seal*` and `Sliding runner*`.

Matched 1280×720 telemetry against the saved parent GLBs measured Typhoon
**6.82 → 6.60 ms (−3.23%)**, with draws **1,003 → 989** and primitives
**4,804,652 → 4,739,014**; Tempest measured **6.77 → 6.67 ms (−1.48%)**,
with draws **832 → 829** and primitives **4,554,390 → 4,503,429**. Both pass
the brief's +5% cap. Both `cockpit_smoke_test.sh` runs pass. Takeoff remains
byte-identical: Typhoon **647 m**, tick **4948**, hash
**785DDC72173EC74A → 785DDC72173EC74A**; Tempest **667 m**, tick **4911**,
hash **F3170B661EEFC090 → F3170B661EEFC090**.

The parent/final pilot-eye sheets in
[`hawker-fix/`](../media/cockpits/hawker-fix/) cover ground, straight, a
25° replay bank, and sun-ahead/behind headings. Typhoon's final sheet is
deliberately subtle: the bubble, RAF Mk II aperture and readable panel stay
where they were, while lower rail/column fittings no longer project as loose
objects; the exterior late bubble is unchanged. Tempest's displaced mirror and
frame pieces are now on the smooth bubble boundary, the side glass remains
transparent, and the 25° horizon tilt does not move either sight relative to
the aircraft. Both retain dark, non-emissive dials in backlight. The exterior
front, front-3/4 and starboard side views confirm unchanged bubble canopies;
they do not prove a historical finish or replace the cited AP/FM 30-30 fit
records.

### Spitfire LF Mk IX / F Mk XIVe geometry-fix round — 2026-12-04

The IX exterior rebuilt after calibration is retained: glazing remains
**4.61 mm** from the accepted exterior. Its 8 ranked defects are now zero.
The `ArmourPane` gains an exterior-matching hood bridge so the old
**37.62 mm** mount gap becomes **0.00 mm**; the three windscreen armour
extrusions improve **21.03/15.72/15.72 → 5.56 mm worst**. Hidden mounting
flanges/pivots support the boot, compass bracket, brake lever and braided
radio leads (**21.23/11.17/8.39/5.62 mm → PASS**) without moving the panel,
sight, controls, colours or cockpit proportions.

The XIVe clear-view exterior is also retained. `ArmourPane` and both quarter
panes are sampled on the 21-point exterior windscreen surface: the
**65.13 mm** hood/armour mount and **64.38/64.22 mm** glazing offsets become
**0.00 mm** mount and **9.07 mm** worst glazing. The flat hard-coded top beam
and separated pillars are removed in favour of one continuous swept bow
around the low clear-view crown; the rear/front bows, quarter extrusions and
seals are sampled on the same ring. Frame worst is **5.56 mm**. Seat anchors,
column/sill flanges, brake and range-drum links, radio saddles and quarter
supports close every floating failure; the three former skin penetrations
are now inside the frame/glazing volume. The final gate reports **0 defects**.

No threshold changed and no geometry exception was added. The XIVe polished
armour edge remains `CockpitArmourEdge`, now explicitly classified and
measured as a frame rather than exempted. The parent/final `_PART_ID` material
audit found **zero existing-part material assignment changes** for IX or XIVe;
new brackets/ties use existing frame, steel or rail materials.

The matched 1280×720 owner-eye sheets in
[`spitfire-fix/`](../media/cockpits/spitfire-fix/) cover ground, straight,
25° replay bank and sun-ahead/behind. IX is visually unchanged in all five
views. XIVe keeps its panel, sight, seat and clear-view proportions while the
rectangular beam/pillars become a smooth continuous crown. Exterior front,
front-3/4 and starboard-side captures confirm that neither exterior builder,
LODs, blueprint or impostor changed.

Both 1280×720 matched telemetry runs stayed at **6.25 → 6.25 ms (0.00%)**,
draws **482/577** and primitives **1,858,777/2,101,389** for IX/XIVe; the
5% relative cap and absolute render budgets pass. Both cockpit smoke tests,
665 .NET tests, 439 Python tests, the game build and licence check pass.
Takeoff is byte-identical: IX **612 m**, tick **5136**, hash
**CA807B7A96EA1777 → CA807B7A96EA1777**; XIVe **626 m**, tick **5113**,
hash **F11290E35B735CA0 → F11290E35B735CA0**.

### Spitfire LF Mk IX fuselage closures — 2026-12-11

Owner report: from the LF IX seat the terrain showed through the fuselage.
Looking aft (yaw 145°), the whole rear fuselage was missing and the fin,
tailplane and tailwheel floated over the ground. Through the bottom of the
windscreen, beside the reflector sight, there were two terrain slits. Cause:
cockpit view hides the exterior `FuselageCenter` (y −0.80…+0.90 m) and the
airframe skin is back-face culled. The razorback crown (z 0.91 m) is above the
0.72 m eye, so aft the eye looked into the open `FuselageRear` cut. The
windscreen glass ends 3 cm below the forward deck crown (0.71 m), so its bottom
strip looked into the open `FuselageFront` cut. The hero cockpit stopped at
the aft seat bulkhead (sill height). The exterior's aft quarter glazing sits
3 mm outside solid skin, so the decking behind the hood is metal.

`build_spitfire_cockpit.py` now ray-casts the exterior fuselage sections and
adds, in existing materials joined into `CockpitStructure`:

- a closed **windscreen deck fairing**, y 0.742→0.902;
- the **rear decking skin**, y −0.262→−0.805, down to the sill, and
  lower behind the seat bulkhead;
- two decking frames, a crown stringer, and a **closing bulkhead**
  at the `FuselageRear` cut.

The fairing inset tapers 3.8 → 0.3 mm toward the cut, because the eye grazes
that crown. The cost is +7,260 triangles (172,118 → 179,378) and +315 KiB, with
0 new surfaces or draws. The unmodified builder reproduced the shipped GLB
byte for byte, so every other part is unchanged. A back-face diagnostic (back
faces red, sky magenta) shows no hole at seat 0.58, 0.72 or 0.86 m, at ±12 cm
head offset, or looking forward, sideways and aft. Geometry gate: 0
authored-part defects, and every check, frame member and clearance value is
identical to the unmodified cockpit. Matched in-game before/after captures are
in [`spitfire-ix-closure/`](../media/cockpits/spitfire-ix-closure/). Playbook
lesson 73.

### Spitfire F Mk XIVe spine closure — 2026-12-11

The XIVe has the same see-through, in a smaller form. Its cockpit
(`build_spitfire_mk14_cockpit.py`) already replaces the hidden `FuselageCenter`
(y −0.85…+1.15 m) with a tub, a forward cowl deck and an aft spine turtledeck.
Three gaps remained:

- **Turtledeck cap:** the turtledeck was capped at sill height (z 0.642 m),
  1.1 cm below the cut-down spine crown (0.655 m). From the default eye a band
  under the tailplane root showed the open `FuselageRear`.
- **Lowest seat (eye 0.58 m):** the eye is below the crown and looked between
  the aft cockpit bulkhead (top 0.636 m) and the deck into the rear cut. The
  same happened past the bulkhead's sides, which sit 15 mm inside the skin.
- **Deck ends:** both decks stopped short of their cuts (8 mm at the front,
  6 mm at the rear) at a 3.8 mm inset.

Fix:

- Where the exterior spine is closed (aft of y −0.70) the turtledeck follows
  it without the cap. The open hood-well rings are unchanged.
- Both decks gain a ring 2 mm past their cut, and their inset tapers 3.8 →
  0.3 mm over the last 0.10 m.
- A **rear fuselage closing bulkhead** covers the whole section at the cut,
  0.3 mm inside the skin and straddling it (y −0.853…−0.843). It is sampled at
  1°: at 5° its chords sagged under the tight shoulders and left slits.

The cost is +4,476 triangles (81,894 → 86,370) and +404 KiB, with 0 new
surfaces or draws.

The unmodified builder reproduces the shipped GLB geometry (9,410
`CockpitStructure` vertices, none moved by more than 0.01 mm). The exterior-only
back-face render covers seat 0.58, 0.72 and 0.86 m, ±12 cm head offset, and
looking aft, aft-quarter and forward: 36 views in all. Exterior see-through falls
from **28,841 px to 0**.

Geometry gate: identical before and after. The 11 defects are pre-existing on
`main` and none is in a changed part: `HoodPane` 1,157 mm off the exterior
canopy, the eye outside the hood volume, and 9 skin-penetration hits on hood
shoes, sill longeron, column boot and windscreen sill fairing. They appeared
after the 2026-12-04 zero-defect round, when the XIVe exterior was rebuilt,
and are left for a separate fit pass (item 3). In-game before/after captures
are in [`spitfire-ix-closure/`](../media/cockpits/spitfire-ix-closure/).

## Acceptance and verification

- At 1280×720, capture ground, straight flight, banked flight, sun ahead and
  behind, and close-ups of the panel and both sidewalls. Review downscaled
  copies and compare with a period reference in the private report only.
  `--lock-cockpit-look` freezes the review angles set by `--look-yaw` and
  `--look-pitch` (radians); `--cockpit-fov` sets the lens in degrees.
- Compare like-for-like render telemetry with
  `python3 tools/check_render_perf.py --max-regression-pct 20 --baseline-dir "$scratch/round2/before" "$scratch/round2/revised/straight.log"`.
  Capture both sorties with `--disable-vsync --max-fps 0 --resolution 1280x720`,
  `--air-start --camera cockpit --no-hud --bandits 0 --wingmen 0 --telemetry --screenshot-delay 20`;
  use `--legacy-cockpit` only for the baseline.
- Run `tools/cockpit_smoke_test.sh spitfire-mk9`, `dotnet test`,
  `dotnet build game/IronSkies.Game.csproj`, and `python3 tools/check_licenses.py`.
- Run `godot --headless --path game scenes/Main.tscn -- --takeoff-test` and
  verify the distance, finish tick and state hash against the baseline. The
  686 m result below is historical.

**Cockpit fix round, 2026-12-03:** Compared the existing hero cockpits at
the branch point `9ff8558` (render-equivalent to main at capture time) with
the revised cockpits. Both were reimported and run on the locked GPU at
1280×720 in Normandy, uncapped, with a 72° vertical FOV and the same air
start and look angles. `tools/check_render_perf.py --max-regression-pct 20`
passed for all five changed types:

| Type | Baseline → revised median frame time | Change |
| --- | ---: | ---: |
| Bf 109 G-6 | 0.83 → 0.76 ms | −8.43% |
| P-51D-25 | 0.83 → 0.80 ms | −3.61% |
| P-47D-25 | 1.04 → 0.86 ms | −17.31% |
| Typhoon Mk Ib | 0.76 → 0.76 ms | 0.00% |
| Tempest V | 0.93 → 0.86 ms | −7.53% |

Reviewed pilot-eye level, bank and close-panel captures for all five, and
the seven-type comparison (`~/.cache/iron-skies/cockpits-r2/cockpits-72deg.jpg`).
The G-6 has straight Erla framing around a clear sight picture. The Mustang
panel is larger in view, the Thunderbolt's reticle centre clears the bow
with little margin at the top of the ring, and the Typhoon has more room
around its panel. The Tempest shows the smooth hood, distinct service ledge
and right-hand engine instruments, with the gyro pattern on the horizon.
The bank shots show the tilted horizon against the aircraft-fixed reticles.
Fine markings are still hard to read in backlight; gauges remain non-emissive.

`tools/cockpit_smoke_test.sh <id>` passed for `spitfire-mk9`, `tempest-v`,
`bf109-g6`, `fw190-a8`, `p51d-25`, `p47d-25` and `typhoon-1b`. The game build,
all 518 .NET tests and licence check passed. The headless Spitfire takeoff
matched the baseline at **634 m**, finish tick **5210**, and state hash
**`C7B136CFC8D29BA9`**.

**Round 1, 2026-12-03:** Reviewed the ground, straight, bank, panel,
sun-ahead/behind, and raised-eye captures. The 1280×720 Normandy A/B run
measured **0.76 → 0.83 ms** median, **322 → 334** peak frame draws and
**269.6 → 275.0 MiB** texture memory. Absolute render budgets passed;
the **+9.21%** median exceeds the comparison tool's default 5% cap.
Spitfire and legacy Bf 109 cockpit smoke, two-client network smoke, 460 unit
tests, game build, licence check and the **686 m** takeoff passed.

**Round 2, 2026-12-03:** The matched 1280×720 Normandy benchmark measures
**0.76 → 0.88 ms** median (**+15.79%**, within the +20% budget),
**328 → 350** peak frame draws and **269.6 → 275.0 MiB** peak frame texture
memory. These are whole-frame counts, not cockpit-only resources. Absolute
render budgets, Spitfire cockpit smoke, 460 unit tests, game build, licence
check and the **686 m** takeoff passed. Reviewed all requested downscaled
views. The private CH 3349 comparison is an approximate match; the photographed
cockpit shows denser fittings and more tonal variation. The panel remains
usable in backlight, but fine ticks and placards are hard to read there.

**Bf 109 G-6, 2026-12-03:** The matched locked-GPU 1280×720 Normandy
benchmark measures **0.69 → 0.81 ms** median (**+17.39%** against the +20%
budget). Whole-frame peaks are **297 → 273** draws, **280,844 → 388,196**
primitives, **268.7 → 274.1 MiB** texture memory, and **426.8 → 439.5 MiB**
video memory. Absolute render budgets, Bf 109 and Spitfire cockpit smoke,
467 unit tests, game build, licence check and the 686 m Spitfire takeoff passed.
The ground frame shows gear-down lamps; the close panel shows the raised
starboard instruments clear of the sill. The side views show the paired port
wheels and starboard fuel line and breaker box. Backlight still reduces
legibility of fine markings; rear light brings out the painted frames and fittings.
In the banked view the horizon and attitude indicator tilt together while the
reflector remains fixed relative to the aircraft.

**Fw 190 A-8, 2026-12-03:** The matched locked-GPU 1280×720 Normandy
benchmark measures **0.76 → 0.83 ms** median (**+9.21%**). Whole-frame peaks
are **432 → 410** draws, **520,624 → 579,106** primitives,
**408.3 → 413.6 MiB** texture and **567.0 → 576.8 MiB** video memory.
Relative and absolute budgets, A-8 cockpit smoke, 467 unit tests, game
build and licence check passed. The ground and air views show different
gear lamps, the close panel shows the split dash, the side views show
the single lever and electric buttons versus the breaker console, and the
banked view shows the attitude response. The Revi image stays in the glass;
the housing can mask its lower edge, and fine dial marks remain dark when
backlit.

**P-51D-25, 2026-12-03:** The matched locked-GPU 1280×720 Normandy
benchmark measures **0.69 → 0.78 ms** median (**+13.04%**). Whole-frame peaks
are **306 → 280** draws, **284,142 → 342,805** primitives,
**477.6 → 483.0 MiB** texture and **636.3 → 646.0 MiB** video memory.
Relative and absolute budgets, Mustang cockpit smoke, 467 unit tests, game
build and licence check passed. The ground and level views show the gear
lamp change and K-14A pattern; the banked view shows the attitude response.
The close panel shows the flight cluster and lower fuel faces. The port
view shows the quadrant/trim and the starboard view the electrical/radio
boxes; sun ahead obscures fine dial markings, while rear light shows the
green liner and black panel contrast.

**P-47D-25, 2026-12-03:** The locked-GPU 1280×720 Normandy benchmark measures
**0.74 → 0.80 ms** median (**+8.11%**) with each cockpit's default eye.
Whole-frame peaks are **307 → 282** draws, **512,866 → 571,540** primitives,
**397.6 → 403.0 MiB** texture and **555.8 → 565.4 MiB** video memory.
Relative and absolute budgets, Thunderbolt cockpit smoke, 467 unit tests,
game build and licence check passed. The bow clears the panel and the reticle
stays framed through level flight and bank. The ground and air views show
the different gear lamps. The close panel includes the lower dials and
pedals; the side views show the four-lever quadrant and trim, and the cooling
controls and switch box. Backlight reduces dial legibility; rear light brings
out the green cabin finish.

**Typhoon Mk Ib, 2026-12-03:** The locked-GPU 1280×720 Normandy benchmark
measures **0.83 → 0.83 ms** median (**0.00%**) with each cockpit's default
eye. Whole-frame peaks are **316 → 283** draws, **523,168 → 547,215**
primitives, **392.3 → 397.6 MiB** texture and **549.8 → 557.9 MiB** video
memory. Relative and absolute budgets, Typhoon cockpit smoke, 467 unit tests,
game build, licence check and the 686 m Spitfire takeoff passed. The level
and banked views put the reticle in the open gap under the windscreen bow;
the attitude indicator follows the bank. Ground and flight show different
gear lamps. The close panel separates the blind-flying cluster from the
engine gauges, and the side views expose the quadrant and switch box.
Sun ahead darkens the dial markings; sun behind shows the green liner and
adds a reflection at the lower edge of the sight glass.

## Risks and decisions

Restored aircraft may mix equipment from different marks. Record the chosen
fit and any discrepancies. Do not imply that pressure or other readings are
simulated if the required sensor data is absent.

The selected high-back LF IX has the Mk II reflector, not the later gyro sight.
The panel uses dynamic pressure for indicated MPH (no compressibility correction),
MSL feet without a pressure setting, and gauge boost relative to standard sea-level
pressure. The DI and compass use true heading; turn uses body yaw rate and the
slip ball approximates sideslip. Fuel is estimated for the nominal 37-gallon
lower tank from the simulator's single fuel store. Oil, fuel and brake pressure
are not simulated and their instruments are marked `INOP` rather than faking data.
The extra stand-alone fuel-pressure dial is an interpretive addition to the
warning lamp shown in A.P.1565 Part V fig. 1. Dial scales are authored
approximations, not calibration data.

The G-6 cockpit uses the shipped sill and crown stations, but replaces the
rounded silhouette loft in pilot view with straight bows, flat Erla glazing,
and a heavy flat armour windscreen. The exterior frame is split out as
`CanopyFrameLegacy`, visible in exterior and legacy cockpit views. The
pilot panel shows dynamic-pressure IAS in km/h, MSL height in metres, vertical
speed in m/s, true heading, shaft RPM, absolute technical atmospheres (ata),
fluid temperatures in °C, and fuel as a fraction of a nominal 400 L tank.
The turn indication uses body yaw rate; the slip ball is a sideslip proxy.
The inboard indicators show gear endpoint status only. Oil and fuel pressure,
oxygen, the clock and the per-gun SZKK windows are marked `INOP`: the sim
does not supply those readings or expose an individual rounds count for each
window. The panel and dial face scales interpret the late fit, not a particular
restored airframe or a set of calibration specifications.
The cabin's low-poly shadow casters preserve shade from the principal cabin
surfaces and straight bows without drawing rivets and instrument detail into
the shadow map. UV2 retains local contact detail across the visible structure.
Passive glazing uses a simpler
shader than the reflector, and the G-6 paint skips the fine procedural normal
layer to stay within the frame-time budget.

The A-8 follows the shipped blown hood without changing the exterior mesh.
Its panel follows the upper/lower arrangement and its left console carries
a single Kommandogerät power lever and electric gear, flap and trim buttons.
Live readings include indicated km/h, MSL metres, vertical m/s, true heading,
shaft RPM, absolute ata, oil °C and gear/flap positions. The fuel face is
parked on the nominal 232 L forward scale using the simulator's total fuel
fraction; individual tanks and the selector are not simulated. The combined
horizon/slip face uses the shared sideslip proxy. Pressure, oxygen, radio
navigation, propeller angle, the clock and individual SZKK counters are
marked `INOP` rather than estimated.

The P-51D-25 follows the late panel and frameless bubble, and depicts a
K-14A with a collimated diamond pattern, not a lead-computation model.
The live faces use indicated MPH, MSL feet, vertical feet/minute, true
heading, shaft RPM, absolute inHg and engine fluid temperatures in °C.
The two wing gauges show the available fraction on nominal 92 US gal
scales; separate tank quantities, the aft tank, fluid pressures, oxygen,
vacuum, carburettor-air temperature and the clock are not simulated.

The P-47D-25 has the early bubble and N-9 fixed reflector, the stepped
instrument panel and the turbo lever next to the throttle and propeller
controls. The panel sits below the shipped
windscreen bow; neither the exterior nor the legacy eye was changed.
It shows live US-unit flight instruments, shaft RPM, absolute
inHg, oil temperature and load factor. Fuel uses the single sim store's
fraction on the 270 US gal main-tank scale. The displayed turbo lever is
static and the turbo RPM, CHT, carb-air temperature, oxygen, vacuum,
ammeter, clock and pressure subscales are marked `INOP`.

The Typhoon Mk Ib uses the late sliding bubble and an RAF Mk II reflector
rather than a gyro sight. The pilot's notes show earlier door hardware;
the hood, inner tracks and catch instead follow the shipped slider.
The blind-flying panel and right-hand engine instruments
use indicated MPH, MSL feet, feet/minute, true heading, shaft RPM, gauge
boost in lb/in² and temperatures in °C. Fuel maps the single store's
fraction to a nominal 40 imperial gallon main-tank scale; the selector is
static. The flap needle follows physical flap travel and gear lamps show
the end states. Clock, oil pressure, pneumatic pressure, voltage and oxygen
are marked `INOP`.

The Tempest V follows A.P. 2458C-P.N. fig. 1: a low six-instrument flight
cluster below the service ledge, engine dials to the right, and the main
fuel gauge beneath the inter-spar/nose instrument. The separate tanks are not
simulated, so those windows are marked `INOP`; the main gauge shows the sim
fuel fraction on its 76 imp gal scale. The Mk II optic renders a fixed
collimated gyro pattern, not a lead calculation. The high-resolution bubble
follows the shipped outline; the flat central windscreen and clear quarters
replace the legacy loft and its frame only in hero view.

Hero eye datums are estimates in the authored Blender model (forward, up),
not factory seat-adjustment measurements. Use the seat cushion/back and the
reflector clear aperture as the datums, then check the zero-elevation ray in
the common 72° vertical lens. No tilt is added to level the gunsights in a
climb, descent or bank.

For the Bf 109 G-6/K-4, the Smithsonian G-6/R3 CC0 cockpit photograph by
Eric Long shows the Revi body and clear reflector aperture over the centre
control column rather than 36–71 mm to starboard
([source record](../art/aircraft-references.md#messerschmitt-bf-109-g-6)).
That cross-check is the authority for centring the shared late-G/K sight
assembly; no lateral eye offset is justified and the eye remains x=0.

| Type | Nominal eye (m) | Geometry basis |
| --- | --- | --- |
| P-51D-25 | +0.08, +0.748 | AN 01-60JE-1 panel/seat arrangement; pilot station (seat, controls, panel, K-14A) moved 0.18 m forward under the bubble crown on 2026-12-10 (143 mm glass over the eye, was 82 mm); cushion centre −0.171, K-14A aperture +0.690–0.801; panel group 70 mm lower so the glare shield meets the windscreen base |
| P-47D-25 | −0.06, +0.400 | AN 01-65BC-1A bubble arrangement refit on 2026-12-11: panel lowered to `z = -0.174..+0.242` (`15.3°` face angle) matching the cowling/windscreen base so nose cowling and forward horizon show cleanly over the brow; `ReflectorPane` centered at `+0.400` (`0.0 mm` vertical error, ~100 mm below windscreen bow) |
| Typhoon Mk Ib | −0.27, +0.660 | A.P.1804A seating arrangement with the shipped slider; cushion centre −0.420, RAF Mk II aperture +0.631–0.698; the aim ray clears the underside of the bow |
| Tempest V | −0.18, +0.737 | A.P.2458C-P.N. fig. 1 and EJ693 cockpit structure; cushion centre −0.331, Mk II aperture +0.683–0.791 |

Diffuse sky bounce is restricted to cockpit meshes; structural shadows still
come from the sun, and the dials do not emit light.

## Remaining work

1. Close the remaining gap to the Paris landmark art bar: improve equipment
   shapes and material variation, especially in the lower cockpit and in
   backlight. No dedicated raster normal atlas has been baked for this
   revision. The owner accepted this visual target on 2026-12-03; a later
   Spitfire texture pass is separate from the fighter rollout.
   Orchestrator review (2026-12-03, round 2 merged): clearly better than round 1 and
   than the 2D overlay, but it still reads as a well-made game cockpit, not a photo.
   The next pass should be texture-led: a baked high-to-low normal/AO atlas for the
   panel, walls and fittings, painted wear and dirt from period photos as reference
   (not traced), placard text, and the lower-cockpit equipment. Also check the
   heart-shaped dial in the close panel view against AP 1565 (no Spitfire instrument
   has that outline).
   **Owner decision 2026-12-03:** the round-2 Spitfire cockpit "looks good" and is the
   accepted bar. The five-fighter rollout and Tempest fit refresh are complete;
   the texture-led pass remains separate.
2. Bind actual pressure readings when the flight model exposes them.
3. Continue fleet visual/texture work from the now-zero Spitfire geometry
   baseline; use the JSON centroids and inside-cockpit part crops rather than
   visual confidence alone for any new cockpit. Bf 109, Fw 190, P-47D,
   Hawker and the LF IX are closed at zero geometry defects. The F XIVe was
   closed on 2026-12-04, but since its exterior rebuild its gate reports 11
   defects on `main` (`HoodPane` 1,157 mm off the exterior canopy, the eye
   outside the hood volume, 9 skin penetrations). Re-check its cockpit fit
   against the rebuilt exterior and hood node: its `cockpit_geometry.toml` still omits
   `CanopyHoodGlass` from `canopy_objects`/`hull_objects` (the P-51D's stale config had the
   same gap until 2026-12-10), so parts under the sliding hood (hood runner shoes, upper sill
   longeron, the sill coaming faces) are scored as if open to the sky; and a full-vertex run of
   the skin rule finds the side skin's forward keel row ~430 mm off the hull (the gate samples
   only 6 vertices per part and never lands on it). The P-51D is
   not: after the LOD0 rebuild its gate scored 89 on `main` (66 with the hull
   config corrected on 2026-12-10, 68 after the pilot-station fix, 54 after the
   2026-12-11 polish). The 54 are: 50 `skin_penetration` hits seen only from
   viewpoints that look through the exterior's 3 cm windscreen/hood-bow slit or
   from below the hull (the hero cockpit is never drawn in exterior views), the
   `HoodPane` skirt and hood/armour mount gap (item 4), and the pre-existing
   eye-volume and panel-normal measurements.
4. P-51D-25 exterior/cockpit hood match: exterior `CanopyHoodFrame` skirt trim
   shipped in `3a425f4d` (`build_p51d.py --trim-hood-skirt-from-blend`, LOD0/1/2 rebuilt;
   `HoodPane` max gap `104.9 → 27.8 mm`, p95 `72.8 → 4.0 mm`). Close the remaining P-51D
   gate defects (stale floating/skin set from the LOD0 rebuild and panel-normal measurement).
5. `me262-a1a` (233) and `mosquito-fb6` (353) `check_cockpit_geometry.py` counts stem
   from pre-existing narrow `cockpit_geometry.toml` boxes (own builder skin checks report
   0 penetrations); tighten/re-measure boxes later without relaxing real skin checks.
6. Phase 3 Tier 3 heavy/medium bomber geometry polish (`b17g`, `b24j`, `b25j`, `b26b`,
   `lancaster-b1`, `halifax-b3`) remains open after the fleet-wide shader and card-audit upgrades.
7. Gunsight boreline follow-ups (research §3.1). The crosshair is clear on all 14 fighters;
   these are ring-only or margin notes:
   - P-51D: a windscreen top-frame hex bolt sits at +1.15°, inside the K-14 diamond ring.
     Moving the bolts off the centreline would fix it; no eye height clears both the bolt and
     the K-14A scale housing.
   - Fw 190 A-8/D-9: the far crown is tangent to the bottom of the reticle ring through the
     glass.
   - Fw 190 A-8: headroom straight up is 213.5 mm. Its hood slopes down aft, so 220 mm and a
     ≥ 1° crown clearance cannot both hold at z 0.05 m.
   - Fw 190 D-9: the panel-facing angle is 24.8° against the 25° gate. Tilt the upper panel
     back a few degrees before any further eye raise.
   - Consider adding `measure_windscreen_geometry.py --check` to `tools/run_gates.sh`.

## Changelog

- 2026-12-03 — `f6453ec` — define scope, budgets and proof.
- 2026-12-03 — `6621ee9`, `9b5b0f0` — source and model the LF IX fit, bake AO and atlas; correct panel sightlines.
- 2026-12-03 — `eacedfb` — bind live telemetry, preserve legacy overlay and add daylight glazing and collimated reticle.
- 2026-12-03 — `52481e2` and review — lift shaded instruments with local diffuse bounce; record visual and render-cost results.
- 2026-12-03 — `7da1141`, `563da6e`, `1c1fe9e` — replace the canopy frame
  in hero view, remodel the canopy and interior, and close the cutaway skins.
- 2026-12-03 — round 2 review — record locked-GPU captures and the +15.79%
  matched frame-time result; owner accepts round 2 as the rollout bar.
- 2026-12-03 — G-6 implementation — add the Erla interior, local cabin shadow
  casters and live metric panel; add locked pilot-eye capture framing.
- 2026-12-03 — G-6 render pass — simplify passive glazing and paint, clear
  the starboard sightlines and pass the matched frame-time gate at +17.39%.
- 2026-12-03 — A-8 cockpit — add the blown-hood fit and live metric panel;
  verify the pilot-eye views and pass the matched frame-time gate at +9.21%.
- 2026-12-03 — P-51D-25 cockpit — add the late panel, sliding bubble and K-14A
  sight picture; pass the matched frame-time gate at +13.04%.
- 2026-12-03 — P-47D-25 cockpit — fit the stepped dash, N-9 and turbo quadrant
  under the shipped bow; pass the frame-time gate at +8.11%.
- 2026-12-03 — Typhoon Mk Ib cockpit — fit the RAF Mk II and live British
  panel under the sliding bubble; pass the frame-time gate at 0.00%.
- 2026-12-03 — `bf2fc90`, `509f06f`, `f6b9d8b`, `ad542ba` — share hero
  materials, fit the angular G-6 framing and pilot eye datums, and rebuild
  the Tempest V; record seven-type visual proof and the five render budgets.
- 2026-12-03 — orchestrator review after the fix round (merged): improvements accepted (angular Bf 109 frames, Tempest Hawker panel and hood, eye points moved), but the owner reports that canopy frames are still a mess and some cockpits are good components misplaced in space; the seven-cockpit 72° sheet confirms it. Column 7 is not ticked for any type. Further Sol cockpit rounds are stopped until an automated geometric gate exists (parts attached to structure, inside the hull, canopy frames within ~1 cm of the exterior glazing edges, eye on the sight line) or human-made cockpit assets are sourced (owner decision).
- 2026-12-04 — `7dfc983`, `ad77eee` — add the synthetic-tested numpy geometry
  core, Blender wrapper, ten TOML classifications, diagnostics and measured
  baseline. This establishes the gate but does not change cockpit art.
- 2026-12-04 — calibration round — preserve authored part provenance through
  the export join, prove byte-identical position/index geometry for all ten
  GLBs, classify internal Fw 190 armour at its own rebate, replace open-shell
  parity with exterior-view visibility, and rank at most 20 crop-backed defects
  per cockpit. The merged Spitfire IX pane now measures 4.61 mm to the hood.
- 2026-12-04 — `fb2af72` — crop geometry defects from inside-cockpit
  authored-part bounds and dim non-highlighted geometry.
- 2026-12-04 — `75d657f` — fit all 10 G-6 ranked defects plus both K-4 defects:
  ring-fit Erla glass/quarters/bows, attach the fuel and rear-armour parts,
  centre the Revi assemblies and pass both final geometry reports at zero.
- 2026-12-04 — `68452e7` — replace the round/faceted G-6 canopy and
  segmented hero bow with the K-4-derived angular Erla section and continuous
  sweeps; regenerate LOD0/1/2 and impostor without changing blueprint IoU.
- 2026-12-04 — `3ed0b73`, `db82036` — fit all 18 A-8 and 18 D-9 geometry
  defects, centre the Revi assemblies, and pass both final gates at zero.
- 2026-12-04 — `a4557ce`, `4a52d13` — fit all 18 P-51D-25 and 11
  P-47D-25 geometry defects, correct the P-47 panel normal, preserve both
  exterior bubbles and close both final gates at zero.
- 2026-12-04 — `6c09594`, `03e6d8f` — fit all 15 Typhoon and 19 Tempest
  defects to their retained bubble lofts, continuous frames and eye-line
  sights; both final authored-part gates report zero defects.
- 2026-12-04 — `ce0cd73` — replace Tempest's sampled quarter shoulder with a
  continuous analytic bubble sweep after owner-eye review found a faceted
  seam; restore the sill fairing to the outer edge and keep the zero gate.
- 2026-12-04 — `622f791`, `6e6f4f9`, `4eed547` — plan and close the
  Spitfire IX/XIVe geometry round at zero defects, sweep the XIVe bow,
  preserve the IX owner-eye look and retain the tracked Mk XIVe dial atlas.
- 2026-12-05 — `452cedb`, `b98726e`, `2a42ad6` — refit the faceted Me 262 canopy,
  add the W.Nr. 500071 hero cockpit and its live Jumo instruments and trim
  indicators, preserve the fallback footwell, and verify zero geometry
  defects and no measured frame-time regression.
- 2026-12-05 — `3a090b2`, `e2765c6`, `eb64b17` — fit the P-38J-25 cockpit
  and per-engine panel to the existing Lightning exterior; clear the main
  panel from the pilot eye and close the geometry gate at zero defects.
- 2026-12-05 — `14941d7` — fit the two-seat Mosquito FB VI cockpit and paired Merlin
  instruments to its unchanged exterior; geometry gate reports zero defects.
- 2026-12-06 — `1caca8d6` — Spitfire LF Mk IX showcase Phase 2 cockpit: excluded
  `spitfire-cockpit-alexios/` for War Thunder Dagor asset naming indicators; refitted
  Iron Skies' 100% original `build_spitfire_cockpit.py` directly to the new MH434 exterior
  `Canopy` BVH (`glazing_fit` 0.11 mm, `frames_hug_glass` 5.25 mm, `pilot_clearance_view`
  244.19 mm, 0 defects, 248,543 tris, 1,628 parts), upgraded `spitfire_dial_atlas.py` with
  bezel shadows and AP 1565J redlines, added Mk IX crash-pad/floodlight/dimmer/jettison
  hardware, and added dedicated `spitfire_cockpit_finish.gdshader` in `SpitfireCockpit.cs`
  without affecting other aircraft. `cockpit_smoke_test.sh` PASS.
- 2026-12-07 — `aa044963`, `361ffd3f` — Spitfire LF Mk IX showcase round 2 cockpit polish:
  dedicated `spitfire_canopy_glass.gdshader` wired via `SetSpitfireShowcaseGlass` (shared
  `SetGlass` untouched) eliminating the Mk II sight combiner's visible alpha box against bright
  clouds and adding subtle world-space Schlick Fresnel reflections on interior Perspex/windscreen;
  smoothed faceted controls in `build_spitfire_cockpit.py` (36×17 pleated rubber bellows boot,
  64×20 toroidal cord-wrapped spade grip, sculpted Bakelite knobs with locknut collars, 48-seg
  throttle quadrant cheeks, smooth pedal stirrups and gear gate); expanded `spitfire_dial_atlas.py`
  to 6×6 (2048×2048) with 9 operational side-console/footwell stencils; extended
  `spitfire_cockpit_finish.gdshader` across steel/fasteners/brass/rubber/red hardware for
  localized footwell grime, console grease and brushed wear. Cockpit GLB 13.71 MB (262,655 tris),
  `check_cockpit_parts.py` OK, `check_cockpit_fit.py` OK, `check_cockpit_geometry.py` 0 defects,
  `cockpit_smoke_test.sh spitfire-mk9` PASS.
- 2026-12-07 — `fb07fdc5`, `16a0f9c8`, `8502e687`, `9cced71a` — Spitfire LF Mk IX showcase
  round 3 cockpit & canopy updates: added aircraft-local 512×256 equirectangular canopy
  reflection map (`spitfire_canopy_refl_int.png`) wired into `SetSpitfireShowcaseGlass` so
  curved Perspex hood/quarter panes reflect the hero instrument panel, coaming, and wings
  (+0.150 ms at 1280×720 on RX 9060 XT RADV, 0 extra draw calls, +1.0 MB texture VRAM);
  verified seated exterior pilot (`spitfire-mk9_pilot.glb`) hides cleanly in cockpit view
  (`hero_glazing_clear=71.9 mm`, 0 geometry defects); hid take-off prompt under `--no-hud`
  across all aircraft (`HudMessagePolicy.cs` + 4 tests); captured dawn cockpit frame in
  `docs/media/showcase/05-cockpit-dawn.jpg`.
- 2026-12-07 — `17047d97`, `e31b07b2`, `7f7fcd80` — showcase environment pass: wired live
  scene low-sun sky/horizon/sun uniforms (`SkyAtmosphereApplier`) into
  `spitfire_canopy_glass.gdshader` (interior and exterior) so curved Perspex reflections
  pick up dawn/golden-hour warmth while staying bit-identical at midday; upgraded 1944
  airfields/aprons and per-wheel ground contact AO; regenerated all six showcase frames in
  `docs/media/showcase/` (+0.072 ms cockpit dawn, −0.173 ms ground mean at 1280×720).
- 2026-12-08–10 — `0fab0aea`..`c32d412b` — **26/26 ALL FLEET HERO COCKPITS COMPLETE**:
  merged the remaining 13 showcase 3D hero cockpits (`bf110-g4`, `ar234-b2`, `a20g`,
  `ju88-a4`, `b25j`, `b26b`, `he111-h16`, `c47`, `b17g`, `b24j`, `lancaster-b1`,
  `halifax-b3`, `ju52-3m`).
- 2026-12-10 — `feature/0016-fleet-cockpit-life-and-fx` — rolled out calibrated **Showcase
  Cockpit Life** (`FleetCockpitLifeModel.cs`, enabled across all 26 hero cockpits in
  `AircraftVisual.cs` + `Main.cs` with zero per-frame allocations: single/twin piston
  fighters, damped lower-frequency heavy bombers/transports, smooth high-frequency
  low-amplitude turbojet hum on `me262-a1a` & `ar234-b2`, and bit-identical `spitfire-mk9`)
  and data-driven **Showcase Combat & Atmospheric FX** (`SpitfireCombatFx.cs`,
  `FleetCombatFxModel.cs`, `CombatVisual.cs`, `DamageDecals.cs`: real-span GLB wingtip
  vortices, 1–4 engine contrails from real propeller/nacelle positions clearing centreline
  fuselages on single-engine types & `ju52-3m`, per-propeller humid piston prop-tip vapour
  rings skipped on jets, data-driven `AircraftDefinition.Weapons` muzzle flashes/chutes/belting
  skipped on unarmed transports & bombers, hit sparks/decals, and engine damage plumes).
  Added 8 unit tests in `FleetCockpitLifeAndFxTests.cs` (`1,977/1,977` .NET tests, `633`
  Python tests, `licenses` PASS, `destruction` `DF8418CF94B7A721`, 5 takeoff goldens OK,
  `p51d-25`/`b17g`/`me262-a1a` cockpit smoke PASS). 3-run `--globe-profile` 1280×720 median
  `p50` delta: `p51d-25` `0.885 → 0.862 ms` (`−0.023 ms`), `b17g` `1.030 → 0.976 ms`
  (`−0.054 ms`), well inside `<= +0.15 ms`. Visual proofs saved in
  `docs/media/cockpits/fleet-fx-compare/` (`01-b17g-contrails.jpg`, `02-me262-contrails.jpg`,
  `03-p51d-vortices-fire.jpg`, `04-lancaster-cockpit-life.jpg`).
- 2026-12-10 — `feature/0016-fleet-cockpit-night-lighting` — rolled out historically authentic
  **fleet-wide night cockpit illumination** across all 26 hero cockpits and fixed the
  multi-engine/bomber/jet sky-bounce & flood placement bug (`SpitfireCockpitMotionModel.cs`,
  `SpitfireCockpit.cs`, `FighterCockpit.cs`, `cockpit_horizon.gdshader`): anchored both
  `bounce` and `flood` lights to each `Fit`'s actual pilot eye datum (`<= 0.45 m` across all 26
  types) with widened `2.60–3.20 m` radii on side-by-side multi-engine/bomber flight decks while
  keeping single-seat fighters at midday (`>= +5°`) 100% invariant; replaced the `0°` step with a
  C1 monotonic `+5° → −6°` twilight-to-night ramp; added distinct RAF (crimson-red flood + pale
  green-white radium), USAAF (warm amber-red flood + yellow-green fluorescent), and Luftwaffe
  (cool UV-violet/slate *Schwarzlicht* flood + pale-green *Leuchtfarbe*) palettes with zero-bloom
  self-illuminated dial markings, pointers, and horizon-ball markings plus night reflector-sight
  dimming (0 B steady-state allocations). Verified with 6 new unit tests in
  `CockpitNightLightingTests.cs` (`1,999/1,999` .NET tests, `633/633` Python tests, `licenses`
  PASS, `destruction` `DF8418CF94B7A721`, 4 take-off goldens OK, 3 cockpit smoke tests PASS).
  3-run `--globe-profile` 1280×720 night cockpit median `p50` delta: `spitfire-mk9`
  `1.327 → 1.358 ms` (`+0.031 ms`), `lancaster-b1` `1.121 → 1.010 ms` (`−0.111 ms`), both
  within `<= +0.15 ms`. Visual proofs saved in `docs/media/cockpits/night-lighting/`
  (`01-spitfire-mk9-night.jpg`, `02-bf110-g4-night.jpg`, `03-p51d-25-night.jpg`,
  `04-lancaster-b1-night.jpg`).
- 2026-12-10 — P-51D-25 pilot-review fix (`feature/p51d-cockpit-dash-and-canopy`). (1) Dashboard
  "way too high": the eye (y −0.10) sat in the tapering rear of the bubble, 82 mm under the
  glass, with the dash pulled 0.18 m aft to meet it; the coaming (z 0.672) hid the windscreen
  base (4.4° below the eye) and the nose deck (5.7°). The whole pilot station moves 0.18 m
  forward (eye y +0.08, Godot aft −0.08 in `Main.cs`, `FighterCockpit.cs`,
  `SpitfireCockpitMotionModel.cs`) and the panel group 70 mm down. The coaming is now
  0.602 m, level with the 0.600 m windscreen base (11° below the eye), and the reflector stays on the
  eye line on a taller pedestal. (2) "Bars" on the lower canopy: `HoodPane` stopped
  120–160 mm above the sill with the rail and slide track on its edge and open air below. The
  glass now follows the exterior frame skirt to sill + 34 mm onto one slim lower frame; the
  mid-glass track is removed. Gate (`cockpit_geometry.toml` hull now includes the rebuilt
  `CanopyHoodGlass`/`CanopyHoodFrame`, which the stale config omitted; `main` scored 89 with the
  old config): `main` 66 → 68
  authored-part defects. Fixed: head clearance (67 mm), eye encroachment, rail depth ×2,
  headrest. New: `HoodPane` 105 mm below the exterior glass edge (the exterior
  `CanopyHoodFrame` skirt is still opaque there; trimming it is exterior work) and
  below-hull viewpoint hits (five parts) of the same class as the stick and pushrods. Proof:
  `docs/media/cockpits/p51d-25-fix/` (matched before/after, 1280×720).
- 2026-12-10 — `feature/armored-windscreen-refraction` — armoured windscreen refraction: optics model, eye-point compensation with interior counter-shift, setting toggle, matched captures in `docs/media/cockpits/windscreen-refraction/`.
- 2026-12-11 — P-51D-25 owner-review polish (`feature/p51d-cockpit-dials-sight-frames`).
  Owner: "at least one of the instruments has a flipped bitmap; the iron sight and front
  cabin frames are strange". (1) **Flipped dials:** `mesh_object()` runs
  `recalc_face_normals`, which flips lone planar faces arbitrarily and reverses their loop
  order; UVs were then written per loop index, so flipped faces showed their art mirrored
  (manifold pressure, altimeter, carb air, oxygen) or back-facing. All dial faces, live
  cards, needles, placards and the reflector are now `card()` meshes (authored winding, UVs
  per vertex index), and a build-time `audit_cards()` fails the build unless all 56 cards face
  the pilot eye, read unmirrored and upright. Also fixed: wing fuel faces tilted 84° off their
  bezels (facing the floor), the oxygen-regulator face mirrored and outward-facing, both side
  placards facing the wall, panel placards tilted against the panel, every placard squashed
  (square art on 3–5:1 plates; the atlas now draws each placard at its plate aspect,
  `P51_PLACARD_SIZES`), fuel/oil-pressure faces overlapping the oil-temperature bezel and the
  hydraulic gauge buried in the centre pedestal (all three re-laid in the right sub-panel bay),
  ignition/armament plates hanging under the switch strip, and placards crossed by the rudder
  pushrods, flap lever and a sidewall rib. `FighterCockpit.SetAngle` replaced each needle's
  rotation, dropping the 8° panel tilt (and 42° for the floor fuel needles); it now spins tilted
  nodes about their own face normal (identity-rest nodes keep the old path, so other types are
  unchanged). (2) **Front frames:** three stacked arches (exterior hood bow, a cockpit hood bow
  sampled past the end of the hood glass, and diagonal chord "posts") become one windscreen rear
  frame fitted to the exterior windscreen's rear glass edge, its flange tucked under the exterior
  bow; the quarter panes end on it; `HoodPane` now stops at the glass (y 0.95). `ArmourPane` corners
  are unchanged (the refraction model measures them). (3) **K-14A:** the 74 mm "cheek" slabs
  become slim combiner rails on a hinge bar; the gyro drum (inside the crash pad) and wingspan
  knob move to the body flanks; `ReflectorPane` corners and the reticle are unchanged. The P-51D
  has no ring-and-bead; the owner's "iron sight" is the K-14A. (4) Other: floor-side gutters close
  a slot through which the wing showed beside the footwell; the `CabinShadowPanel` proxy now sits
  behind the tilted panel (it stood 15 mm in front of the top dials); crank boss, canopy-release
  bracket, flood-lamp brackets, loom saddles, toe brakes and firewall now meet their structure.
  Gate: `main` 68 → 54 (`floating_parts` 12 → 0; frames config now names the new rear frame).
  `check_cockpit_parts.py` OK, cockpit smoke PASS, 2,603 .NET and 633 Python tests, all take-off goldens OK (P-51D 580 m `090E9306F67D6B91`), licences
  OK. Proof: `docs/media/cockpits/p51d-25-polish/`. Follow-up: 22 other cockpit builders use the same
  per-loop UV-after-`mesh_object` pattern and may carry mirrored dials.
- 2026-12-11 — `feature/0016-spitfire-ix-fuselage-closure` — LF Mk IX owner report: terrain showed
  through the fuselage looking aft and at the windscreen base. The hero cockpit now closes the open
  `FuselageFront`/`FuselageRear` cuts left by the hidden `FuselageCenter`: a windscreen deck fairing,
  rear decking skin, frames and stringer, and a closing bulkhead. +7,260 triangles and 0 new draws;
  the geometry gate is identical to the unmodified cockpit (0 defects). Playbook lesson 73. Proof:
  `docs/media/cockpits/spitfire-ix-closure/`.
- 2026-12-11 — `feature/0016-spitfire-xiv-spine-closure` — F Mk XIVe: the aft turtledeck follows the
  closed spine crown (the sill-height cap left a 1.1 cm slit). Both decks run 2 mm past their cuts with
  the inset tapered to 0.3 mm. A full-section rear fuselage closing bulkhead, sampled at 1°, closes the
  low-seat and side views into the open `FuselageRear`. Exterior see-through over 36 eye/seat/look views:
  28,841 → 0 px. The geometry gate is unchanged (11 pre-existing defects on `main`, none in changed parts).
- 2026-12-11 — Wave 1 (`1d0d1e1e`, `e7e5ac32`) — Shared IL-2 realism pass: `cockpit_horizon.gdshader` darkened to deep matte-black Sperry/Fl 22415 look with bezel vignette & glass glint, `cockpit_glass.gdshader` slimmed to 1.4% combiner bezel + warm-amber reticle + Fresnel sky reflections, `cockpit_finish.gdshader` switched to UV2 curvature edge wear, and `SpitfireCockpit` / `FighterCockpit` gained tighter hooded night spotlights (`docs/media/cockpits/il2-shader-pass/`). Shared `tools/blender/cockpit_card_audit.py` migrated 23 standalone builders plus `p51d-25` and `spitfire-mk9` (`AUDIT.md`), fixing mirrored/back-facing dials and squashed placards (`docs/media/cockpits/fleet-card-audit/`).
- 2026-12-11 — Wave 2 (`0b7b144e`, `15d8d5ed`) — Tier 1 Fighter IL-2 polish: `bf109-g6`, `bf109-k4`, `fw190-a8`, `fw190-d9` gained 9-step recessed bezels with corner screws and Luftwaffe colour bands, slim Revi sun filter, stitched tan leather arch (`fw190`), bolted windscreen gussets (`bf109`), and hoses/looms (`docs/media/cockpits/il2-polish-axis-t1/`); `p38j`, `p47d-25`, `tempest-v`, `typhoon-1b`, `spitfire-mk14` gained riveted smooth bows, raised P-38J yoke, `65/65` card audit pass on `spitfire-mk14`, and trimmed `p51d-25` exterior `CanopyHoodFrame` skirt (`docs/media/cockpits/il2-polish-allied-t1/`).
- 2026-12-11 — Wave 3 (`3bfce61a`, `d96e8473`) — Tier 2 Twins/Jets/Glazed Cabins + `26/26` card-audit closure: `me262-a1a`, `ar234-b2`, `mosquito-fb6`, `bf110-g4` gained recessed color-coded bezels, Ar 234 RF 2C periscope & mushroom grips, Mosquito birch ribs/Type P.8 compass, `bf110-g4` skin-fitted tub (`0` defects), and `spitfire-mk9` placard audit (`21 -> 0` findings, completing `26/26` fleet pass; `docs/media/cockpits/il2-polish-jets-twins/`); `ju88-a4`, `he111-h16`, `a20g`, `c47`, `ju52-3m` gained riveted glazing arches with gussets/latches, tapered fairings, stitched leather rolls, quilted sidewalls/corrugated ducts/Wellblech siding, and `0` geometry/card defects (`docs/media/cockpits/il2-polish-glazed-cabins/`).
- 2026-12-11 — `feature/0016-p47d-panel-sightline-fix` — P-47D-25 dashboard height & sightline fix: lowered `PANEL_XZ` from `z = -0.045..+0.416` (`PANEL_TILT_SLOPE = 0.14`) to `z = -0.174..+0.242` (`0.20` tilt), lowered coaming deck (`0.244 → 0.145`), re-laid all 22 gauges (`≥ 8.9 mm` bezel gap), placed `Gear` & `Limits` cleanly below the rubber brow without clipping, lowered `Mk 8 / K-14` gunsight (`z = 0.348`) & `ReflectorPane` (`z = 0.400`, ~100 mm below windscreen bow), aligned headrest & `Trim` console placard, and moved the synchronized pilot eye datum from `(0, -0.16, 0.485)` to `(0, -0.06, 0.400)` (`Main.cs`, `FighterCockpit.cs`, `SpitfireCockpitMotionModel.cs`, `cockpit_geometry.toml`, `cockpit_card_audit.py`, `measure_windscreen_geometry.py`). Gates: `audit_cards` 72/72 OK, `check_cockpit_geometry.py` 0 defects (`317.6 mm` head clearance, `15.3°` panel angle, `0.0 mm` sight error), cockpit smoke PASS. Proof: `docs/media/cockpits/p47d-25-panel-fix/`.
- 2026-12-12 — `feature/0016-cockpit-gunsight-geometry-pass` — Historical gunsight & cockpit geometry pass across 6 priority fighters (`p47d-25`, `p51d-25`, `p38j`, `spitfire-mk14`, `fw190-a8`, `fw190-d9`):
  - `p47d-25`: replaced lollipop rod/floating cylinder/tall goalposts/`MK 8` museum placard with bolted stepped plinth & forked cradle, K-14A gyro housing + rear mode/dimmer switch box + `NO HAND HOLD` crash pad + semi-circular `120..30` range scale arc + slim lower corner glass clips + routed power loom, sculpted Bakelite stick grip, and upper-right canopy jettison lever (`0` defects, `74/74` card audit).
  - `p51d-25`: lowered/compacted K-14A (`ReflectorPane` `z = 0.706..0.766`) and raised mirror slightly (`mir_z = 0.814`) so combiner clears upper bow/mirror with open sky above; added sculpted K-14A body, `NO HAND HOLD` pad, scale arc, switch box, and slim clips (`57/57` card audit, `54` pre-existing defects unchanged).
  - `p38j`: replaced floating green box/goalposts/museum placard with horizontal windscreen crossbar carrying compact cylindrical N-3B reflector and frameless curved-top glass on short side clips; corrected windscreen side mullions to meet coaming shoulders cleanly (`0` defects, `74/74` card audit).
  - `spitfire-mk14`: replaced pale blotchy flared sidewall illusion with vertical matte BS 381C 283 Grey-Green inner skin + sill coaming and swapped goalpost/`MK IIE` placard for cylindrical G.G.S. Mk IID with range/span rings and slim lower clips (`64/64` card audit, `floating_parts=0`, `frames_hug_glass=0`, `symmetry=0`, `14` total vs `11` baseline).
  - `fw190-a8` & `fw190-d9`: dipped coaming center/sight mount and raised `ReflectorPane` into pilot sightline (`100%` unobstructed orange reticle), removed top horizontal bar, folded slim green sun filter clear of aiming, and upgraded `fw190-d9` to EZ 42 gyro sight with angled crash pad & crisp German/Allied wingspan table (`60/60` and `63/63` card audit, `0` new geometry defects). All 6 preserve pilot eye datums (`ArmoredWindscreenView` rake within `0.5°` of reference) and pass `./tools/cockpit_smoke_test.sh`. Proof: `docs/media/cockpits/gunsight-geometry-pass/`.
- 2026-12-12 — `feature/0016-cockpit-gunsight-geometry-pass` (refinement round) — Gunsight detail and Spitfire sill fit:
  - `p47d-25`, `p51d-25` K-14A: the boxy crash pad, whose `NO HAND HOLD` card sat inside its own front face, is now a sculpted leather cushion (`gunsight_geometry.DCushion`: flat base, superelliptic brow, quarter-round edge roll, 3 mm convex camber). It carries a bold off-white stencil decal (`*PadStencil`, glTF `BLEND`) that follows the camber 0.7 mm proud, so the leather shows between the letters. The straight side posts are now two short chamfered corner ears (`corner_ear`) covering the lower 28 % of each glass edge, on cast cheeks seated on the gyro body. The scale arc is enlarged (r 44/48 mm) so it reads above the brow. P-51D switch box lowered 10 mm so both `Sight` placard lines clear the body's bevelled edge. The P-51D `ReflectorPane` stays at centre z 0.736 (12 mm under the eye, gate limit 25 mm): centring it on 0.748 would push the glass top behind the windscreen header and lose the open sky above it.
  - `spitfire-mk14`: the G.G.S. Mk IID glass is now a tall, flared (98 → 104 mm), crowned combiner (`arched_combiner`, vertex mean on the eye line: 0.0 / 0.0 mm). It is held by slim matte crinkle-black prongs over the lower third of each edge, on bent arms into the range ring. The sill coaming is now a slab from the tub wall top (inside the intrusion box) to just under the fuselage cockpit-opening lip (≤ 4 mm from the skin); before, it stopped ~9 mm short under the hood glass. The side skin's closed-deck/belly band sits 1.0 mm inside the skin with a 3.5 mm gauge (inner face 4.5 mm, was 7.8 mm). Gate 14 → 11 (= `main`): `skin_penetration` 12 → 9, the 3 new hits are gone and nothing new appeared. A full-vertex run of the same skin rule: coaming 264 → 0 failing vertices, side skin 904 → 280 (the remainder is the pre-existing keel row, Remaining work item 3).
  - `fw190-a8`, `fw190-d9`: the Revi 16 B / EZ 42 upright glass posts are replaced by the same low corner ears on seats over the casting (gates unchanged: 18 / 11 pre-existing).
  - New shared code: `tools/blender/gunsight_geometry.py` (pure Python) + `tests/python/test_gunsight_geometry.py` (10 tests), `aircraft_common.decal_material()`. Card audits 74 / 57 / 64 / 60 / 63 with 0 problems; `cockpit_smoke_test.sh` PASS ×5. Proof: `docs/media/cockpits/gunsight-geometry-pass/` (`*-forward-after`, `*-lookdown-after`, new `*-sight-detail`).
- 2026-12-12 — `feature/0016-fw190-sightline-and-refraction` — Gunsight boreline and refraction fix.
  The owner's D-9 screenshot showed the reticle '+' aimed into the cowling crown.
  - **Cause:** both Fw 190s fell through to the generic 0.720 m eye, 38 / 58 mm under the
    cowl crown. Seen from there the crown stood +0.74° / +2.28° above the '+' even through
    the 50 mm glass, and a −2° aim fell inside the pane-border fade (weight 0.52 / 0.60).
  - **Fw 190 fix:**
    - Hero eyes are (0, 0.762, 0.05) and (0, 0.780, 0.05). Bare, the crown is at
      −0.17° / −0.11°; through the glass it is at −1.09° / −1.26°.
    - The Revi 16 B head rides on a pressed cradle and the EZ 42 head on a tall gyro housing.
      The `ReflectorPane` centre is derived from the eye: 0.0 mm offset, down from 11 / 9 mm.
    - The headrests follow the head under the armour plate.
    - Gates show 18 / 11 pre-existing failures with 0 new; card audits 60 / 63 with
      0 problems.
  - **Shared eye table:** `Main`, `MultiplayerMain` and `FighterCockpit` now read
    `GetHeroPilotEyeDatum` / `GetPilotEyeDatum`. The 17 per-aircraft `FighterCockpit` eye
    constants are removed. MP had used 0.72 m for every hero cockpit except three, and a
    0.66 m legacy fallback.
  - **Drift fixes found by the new test:** the P-38J gate config had its eye 0.54 m aft of the
    runtime eye. The windscreen measurement had a stale P-51D z.
  - **Fleet audit (`measure_windscreen_geometry.py --check`)** found and fixed three more
    obstructed boreline cases:
    - Me 262: the '+' sat on the armour top frame. Eye 0.747 → 0.720 and Revi lowered;
      gate 235 → 233 defects (3 pre-existing failures gone, 0 new).
    - Spitfire XIV: the bottom frame was 0.2° under the '+' and a −2° aim left the pane. Eye
      0.720 → 0.755 and the Mk IID head on a riser; card audit 64 / 0, gate 11 / 0 new.
    - Mosquito: the '+' sat on the port mullion and defrost tube. Eye and Mk II sight moved
      28 mm inboard and the tubes moved onto the rebate; card audit 77 / 0, gate 353 / 0 new.
    - Spitfire IX (free fix): eye moved onto its reflector, 0.720 → 0.731, which clears the
      ring off the deck fairing; still 0 defects.
  - **Optics:** `ArmoredWindscreenOptics.FrameEdgeBlendOutsetM` moves the runtime fade band
    outside the glass. The default band is bit-identical. `ArmoredWindscreenView` logs and
    warns on the boreline weight.
  - **Verification:**
    - Tests: 28 optics cases (+6) and `test_hero_eye_datum.py`.
    - `dotnet test` 2,638 / 2,638; Python 647 OK; `check_licenses.py` OK.
    - Captures: `docs/media/cockpits/windscreen-refraction/` (A/B for fw190-a8, fw190-d9,
      me262-a1a, spitfire-mk9, spitfire-mk14, mosquito-fb6) and
      `docs/media/cockpits/gunsight-geometry-pass/` (`tools/capture_gunsight_views.sh`).
