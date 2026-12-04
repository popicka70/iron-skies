# Spitfire LF Mk IX — MK392, spring 1944

[Exhausts before and after](exhaust.jpg) · [Windscreen and hood](hood.jpg) · [Radiator](radiator.jpg) · [Port markings](port-codes.jpg) · [Starboard markings](starboard-codes.jpg)

The old paint represented a generic ZX-A. The replacement depicts J. E. Johnson's JE-J with 144 (RCAF) Wing, 2nd TAF, before the invasion stripes. Compare **round one against the rework** in the [skin, walkway and hood crops](review-1.jpg) and the [gear and lettering crops](review-2.jpg). The other seventeen pairs compare the shipped original against the final reimport, not against an intermediate bake.

## Review rework

| Defect | Change, measurement and visual evidence |
|---|---|
| Smooth shell | Original seam paths are sampled against the packed mesh UVs. Signed height differentiates incised joints, flush fasteners, rear domed heads and slotted cowl catches; the same footprint supplies AO and a narrow paint shadow so joints survive mipmapping. The tank-cover joints stand out at [5 m](skin-5m.jpg); the major wing and cowl breaks still read at [15 m](skin-15m.jpg), not individual flush rivets. Some joints are more pronounced than the underlying skin ripple. |
| Soft camouflage | Changed the green masks to a 10 mm Gaussian radius and narrowed the colour interpolation where side and upper projections meet. At model Y = +3.10 m on the port projection master, the 10–90% transition measured **5.35 → 2.67 cm** (blue channel 62–110, 240 px/m). This is a master measurement, not a claim that every rendered seam measures 2.67 cm. [Hood and root comparisons](review-1.jpg). The target follows the [secondary account of one-inch allowable overspray](https://www.tapatalk.com/groups/locate_and_cement/so-how-were-real-spitfires-painted-back-in-the-day-t10052.html), not an individual airframe paint inspection. |
| Speckled walkway | Removed the filled strip and mottling. The IXc stencil drawing shows a narrow boundary following the spar and turning aft inboard; the model now has that boundary rather than a simulated grit patch. [Root](walkway.jpg), [whole wing](skin-15m.jpg). |
| Inboard blister | Measured [Eduard 8281, **p. 18**, upper plan](https://www.eduard.com/out/media/8281.pdf). On a levelled private crop: centreline x≈484, tip ≈1023, fairing centre ≈684; (684−484)/(1023−484) × 5.615 = **2.08 m**. At that station LE/TE ≈152/373, fairing midpoint ≈259: **48.4% chord**. Model centre moved **1.12 → 2.08 m**, **45.5 → 48.5% chord**. [5 m view](skin-5m.jpg) shows it outside the root walkway. The visual muzzle stays at its pre-existing station, so the cover and muzzle do not form a geometrically consistent installation. No hardpoint change was authorized. |
| Faceted tyre / blank inner wheel | **40 → 80** tyre segments around the circumference. The 5 exterior hub recesses were on the far face in the review camera: the newly detailed inboard brake drum, retaining nuts and central cap are now visible, as are the oleo gland, articulated link shape and curved hose. Contact, pivot, rake and door were retained. [Matched gear crop](review-2.jpg). |
| Port serial in shade | [IWM CL 604, Bazenville, July 1944](https://www.iwm.org.uk/collections/item/object/205211619) shows Johnson, the wing and the exhausts, **not the rear fuselage**. The two other [published MK392 photographs identified here](https://www.key.aero/forum/historic-aviation/100141-johnson-s-normandy-spitfire) are later configurations. No spring broadside was verified that would justify moving the serial. Both serial centres remain Y = −3.23 m, Z = +0.155 m. The final digit is still shaded on [port](port-codes.jpg); [starboard](starboard-codes.jpg) is clear. |

## What changed, and what the evidence supports

The elliptical planform retains a thin section and nominal two-degree tip twist. The Merlin nose has shaped shoulders, six hollow ejectors per side and a four-blade Rotol with yellow tips. The paired underwing radiators have recessed matrices. The C-wing covers and blisters, rounded rudder, fixed tailwheel, raked main legs and doors, armoured screen, hood, mirror, mast, pitot and navigation lenses are exterior geometry. The straight-on pictures establish stance and span; they are not measurements of section thickness or twist.

Identity and the early C-wing interpretation: [Info Eduard, May 2024](https://info.eduard.com/en/05-2024-1/markings-for-spitfire-mkixc-late-1-48) and [discussion of MK392's changing fit](https://imodeler.com/2014/10/johnnie-johnsons-mk392/). The model uses a [Mk III IFF rod, not the earlier tailplane wires](https://www.britmodeller.com/forums/index.php?/topic/235036440-spitfire-all-marks-radio-antennae-wires/), and omits the [retractable landing lamps](https://www.tapatalk.com/groups/hyperscale/spitfire-landing-light-question-t178620.html). These are variant decisions from secondary sources, not photographic verification of the underside of MK392. The visual C-wing layout is not a change to the simulator's armament.

Outline and primary fuselage breaks follow [Marek Cel's CC0 Mk Vb drawing](https://commons.wikimedia.org/wiki/File:Supermarine_Spitfire_Mk_Vb_3-view.svg), with the existing 0.35 m nose adjustment. Eduard's IXc plan was a dimensional reference for the fairing, cover divisions and walkway, not a transfer texture or factory rivet schedule. All paths and textures are original. Roundels, codes, serial and stains are baked into the skin. The project exterior and textures are CC BY 4.0; lettering uses the bundled OFL Black Ops One face. No photo pixels, profiles or private references ship.

## Measured on this branch

| Gate | Original (`b43e834`) | MK392 |
|---|---:|---:|
| Side / top IoU, unchanged masks, no tolerance | 0.9579 / 0.9752 | 0.9687 / 0.9773 |
| Mean outline error, side / top | 2.4 / 10.4 cm | 1.8 / 13.3 cm |
| Cockpit-to-exterior max, armour / quarters / hood | 35.625 / 80.202 / 14.954 mm | 0.000 / 0.979 / 4.662 mm |
| LOD0 triangles / GLB bytes | 21,248 / 11,038,436 | 36,437 / 7,756,412 |
| Takeoff / finish tick / hash | 612 m / 5136 / `CA807B7A96EA1777` | identical after final reimport |
| 36-ship `stream`, median frame time | 9.94 ms | 6.20 ms (−37.63%; limit +10%) |

LOD1: **15,318 tris, 644,816 bytes**; LOD2: **5,435 tris, 275,524 bytes**; transparent side impostor: **951 × 951, 20,623 bytes**. Embedded albedo and tangent normal are 4096² (1,961,968 and 1,395,555 bytes); packed ORM is 2048² (3,091,383 bytes). LOD0 passed `validate_aircraft.py` with no missing contract nodes, warnings or failures. All six compared exterior port centres moved **0.0 mm** at measurement precision. No edits to flight data, loadouts, cockpit GLB or game runtime. `dotnet test`: 625 passed; game build and licence check passed.

The plan area score improved but the column-by-column plan envelope worsened: thin projections count little in IoU. Neither score certifies the IXc-specific fittings on a Vb reference. Cockpit fit is one-way nearest-surface distance from *every vertex* of the three named cockpit panes to the exterior `Canopy`, not a claim about all solid frame intersections. Vertex counts: 4 / 2,706 / 5,141; final mean distances: 0.000 / 0.250 / 0.641 mm.

The performance comparison used the main-equivalent original game and a freshly imported rebuild, both at 1920 × 1080 with vsync disabled. Against round one's **5.86 ms**, the new **6.20 ms** is **+5.80%**, also within budget. A single shared-machine sortie per version is a budget check, not a causal speedup. The chase frame shows a banking player above the coastline and a HUD count of 36; it does not put 36 LOD0 aircraft in the camera frustum.

## Visual inspection

Each linked pair has the original on the left and MK392 on the right, from matching game cameras. [Full 1280 × 720 detail frames](details/) and the [nine gallery snapshots](../snapshots/spitfire-mk9/) are separate from the downscaled pairs.

The [actual 8 m chase camera](chase-8m.jpg) shows why the gallery alone is not enough: in side shadow the large cowl breaks and tank frames read, as do the exhaust lips, but the individual flush wing fasteners do not. In the [5 m gallery view](skin-5m.jpg) the root paint is clean and the broad blister is outboard; some shadowing remains around the side/upper paint projection blend. The [15 m gallery view](skin-15m.jpg) shows the walkway turns and spar joints without a field of isolated black dots.

| Views inspected | What reads in the renderer |
|---|---|
| [Front](front.jpg), [front low](front-3-4-low.jpg), [front high](front-3-4-high.jpg) | Narrow track and long-span stance head-on; the low angle silhouettes the wing, while the high angle separates the upper roundels, spinner and cockpit. The cowl shoulders are subtler than the exhausts. |
| [Port](port-side.jpg), [starboard](starboard-side.jpg), [top](top.jpg) | Long nose, high back and rounded rudder in profile; the ellipse and upper-wing roundels read clearly from above. Read the serial in the detail crops, not the whole-airframe shot. |
| [Rear](rear.jpg), [rear low](rear-3-4-low.jpg), [rear high](rear-3-4-high.jpg) | Tailwheel stance and wing edges are visible low down; the high view separates the tailplane, fin flash and camouflage. Little individual skin relief survives this distance. |
| [Port codes](port-codes.jpg), [starboard codes](starboard-codes.jpg) | JE–roundel–J on port; J–roundel–JE on starboard. MK392 reads on each, but the port final digit is in tailplane shadow. The stencil breaks are conspicuous; this is not period-perfect RAF lettering. |
| [Exhaust](exhaust.jpg), [hood](hood.jpg) | Six separate flared mouths replace six solid ends. Cowl reflections no longer contain the old cross-hatched fragments. Flat armour, narrow frame rails and mirror replace the rounded front; the dark hood makes the interior hard to see here. |
| [Radiator](radiator.jpg), [gear](gear.jpg) | The matrix sits inside the duct; the gear door does not occlude it. The hose crosses the bright drum and the scissor joint separates from the strut. The radiator's lower corners remain angular. |
| [Walkway](walkway.jpg), [tail](tail.jpg) | The filled patch is gone. The upper cover is now mostly outside the root camera. The rounded rudder and tailwheel read; the elevator tapes remain faint. |

Working images inspected as reduced sheets/crops: the private reference contact sheets showed restoration finishes, especially PH-OUQ 14's individual exhaust lips, 15's tyre/door/radiator, 11's side profile and 04's stance. They were used for form, not wartime markings. Side/plan drawing crops and the baseline alignment showed the elliptical reference and nose adjustment. Baseline gallery/detail sheets showed raised roundels, plugged exhausts and fragmented skin; the first rebuild's gallery/cowl crop still showed bake fragments. Albedo/normal/ORM thumbnails and the final technical sheet showed separate roundels, a mostly neutral tangent normal, occupied AO islands and a prop-visible billboard. The silhouette overlays retain small projection disagreements. Before/after sortie frames show the aircraft in chase view, not a close inspection of the formation. No private reference photographs are included.

## Reproduce the checks

From the repository root, use a lane-local scratch and Godot data directory. Before heavy work check `free -g`; before GPU work check `pgrep -fa 'godot.*europe-1944'` and wait for an active sortie. Run the formation and captures once per asset version into separate directories; do not compare a cached import to a new GLB.

```bash
S=$HOME/.cache/iron-skies/spitfire-astra
M=game/assets/aircraft/spitfire-mk9/model
export XDG_DATA_HOME="$S/user" SHOT_DIR="$S/after" RANGE_DIR="$S/after-range"
mkdir -p "$SHOT_DIR" "$S/score" "$RANGE_DIR"
bl() { flock /tmp/iron-skies-blender.lock blender --background --threads 6 "$@"; }
gpu() { flock /tmp/iron-skies-gpu.lock "$@"; }
bl --python tools/blender/validate_aircraft.py -- --glb "$M/spitfire-mk9_lod0.glb" --id spitfire-mk9 --span 11.23 --length 9.47
python3 tools/blueprint_extract.py --aircraft spitfire-mk9 --out "$S/score"
gpu flock /tmp/iron-skies-blender.lock python3 tools/blueprint_score.py --aircraft spitfire-mk9 --out "$S/score" --json "$S/after.json"
bl --python-exit-code 1 --python docs/media/aircraft/spitfire-mk9-astra/fit.py -- "$M/spitfire-mk9_lod0.glb" "$M/spitfire-mk9_cockpit.glb"
gpu godot --headless --path game --import
gpu godot --path game --resolution 1280x720 -- --gallery --gallery-aircraft spitfire-mk9 --gallery-shot-all "$SHOT_DIR"
gpu godot --path game --resolution 1280x720 --script "$PWD/docs/media/aircraft/spitfire-mk9-astra/detail.gd" -- --gallery-aircraft spitfire-mk9
gpu godot --path game --resolution 1280x720 scenes/Main.tscn -- --aircraft spitfire-mk9 \
  --air-start --start-location airfield --theatre europe-1944 --no-hud --chase-yaw 110 \
  --chase-pitch 18 --chase-distance 8 --screenshot "$SHOT_DIR/close-flight.png" --screenshot-delay 4
godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft spitfire-mk9 --start-location airfield --theatre europe-1944
gpu godot --path game --resolution 1920x1080 --disable-vsync scenes/Main.tscn -- \
  --formation stream --formation-type spitfire-mk9 --formation-size 36 --aircraft spitfire-mk9 \
  --air-start --start-location airfield --theatre europe-1944 --telemetry \
  --screenshot "$SHOT_DIR/formation.png" --screenshot-delay 16 > "$SHOT_DIR/formation.log" 2>&1
python3 tools/check_render_perf.py --baseline-dir "$S/before" --max-regression-pct 10 "$S/after/formation.log"
```

**Next art pass:** find a dated pre-invasion broadside before changing the serial; seek a factory skin schedule to refine the spacing and contrast of the current joints. The elevator tapes and angular radiator corners deserve attention before adding more geometry.
