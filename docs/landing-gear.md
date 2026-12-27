# Landing gear: how to build and check an undercarriage

Spec [0136](specs/0136-landing-gear-from-real-geometry.md), ADR [0065](adr/0065-data-driven-landing-gear.md). Every aircraft with a
retractable undercarriage has:

| File | Content |
|---|---|
| `docs/research/landing-gear/<id>.md` | What the real gear looks like and how it moves, with sources |
| `art/aircraft/<id>/gear_reference.toml` | The measurable facts (track, tyres, motion, doors, stowed state) |
| `art/aircraft/<id>/gear.toml` | The build spec: trunnion, wheel up and down, struts, doors, wells, braces |
| `game/assets/aircraft/<id>/gear.json` | Generated: the motion that the game plays |

Three tools share one set of mathematics (`tools/gear_kinematics.py`, in the game `game/scripts/LandingGearRigModel.cs`):

```bash
python3 tools/gear_probe.py <id> [--third] [--bare] [--at X Y] [--x X] [--y Y ...] [--span M]   # drawing sheet with a grid
flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 --python tools/blender/build_gear.py -- <id> --draft
flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 --python tools/blender/audit_gear.py -- <id> --draft --sheet
```

`--draft` writes to `build/gear/<id>/`; without it the builder writes the shipped `.blend`, LOD0 and `gear.json`. Then run
`blender -b --python tools/blender/build_lods.py -- --aircraft <id>`.

## Frame

Metres, builder coordinates: **+X starboard, +Y nose, +Z up**. Everything in `[main]` is the **starboard** leg with the **gear down**; the
port side is mirrored. `[third]` is the tail or nose leg and is drawn in place. Outlines of doors and wells are seen
**from below** as `[x, y]`; with `plane = "yz"` they are seen from the side as `[y, z]`.

The physics stands on `gear[].contact` in `aircraft.json` (x forward, y starboard, z down). The origin of some models is up to 1.2 m behind the
centre of gravity, so there the main contact is ahead of or behind the wheel that is drawn. The rule: **the straight ground line through the main and
the third contact touches both drawn wheels**, and the track is the real one. The audit prints the contacts that fit (`should be`). In the game
the ground pushes each drawn wheel into its oleo, whatever the attitude is.

## Order of work

1. Read the research and the reference. Look at the photos that it names.
2. `gear_probe.py` with and without `--bare`, main and `--third`: where is the skin, how thick is the wing or nacelle at the
   well, where are old holes.
3. Fix three points: the trunnion `pivot`, the wheel centre down `wheel`, the wheel centre up `stowed`. **The distance from the trunnion to both
   wheel positions is the same**, unless the real leg shortens; the builder prints both. If they do not fit, the leg is too
   short or the trunnion is in the wrong place: change that, never the scale of the leg.
4. Close old openings with `[[heal]]`, then draw wells and doors, then struts, then braces and jacks.
5. Build, audit, look at the sheet and at `--view <front|below|side|above|third> <t>` pictures; repeat until the audit passes and
   the pictures match the photos.

## `gear.toml`

```toml
base = "<sha256 of the .blend in Git LFS before the gear work>"   # `git show origin/main:art/aircraft/<id>/<id>.blend`
base_size = 13307781
remove = ["ExteriorWheelWell"]        # old objects that are no gear nodes (every Gear* node goes by itself)
keep = []                             # old Gear* objects that stay as they are

[materials]                           # colour as the eye sees it; only for materials that the scene lacks or that are wrong
wheel_well = [0.16, 0.19, 0.15]
door_inner = [0.24, 0.27, 0.22]

[[heal]]                              # new skin over an old hole; the outline must lie on sound skin, 2-5 cm outside the hole
name = "wing well"
outline = [[x, y], ...]
donor = [0.0, -0.9]                   # the paint is taken this far away (a place without markings)
mirror = true                         # both sides; false for a hole on the centre line
plane = "xy"                          # seen from below; "top" for a hole in an upper skin, "yz" from the side
step = 0.05                           # grid of the patch
crown = 0.14                          # the middle stands out this far, where the belly is rounder than its edges tell

[[loft]]                              # an old moulded bay goes, one smooth surface comes between two sound sections
name = "tail belly"
mirror = false
centre = [0.0, 0.0]                   # x and z of an axis along the body
span = [-4.60, -3.10]                 # the sections (y)
angles = [-165, -15]                  # part of the section: 0 outboard, -90 down, -180 inboard
reach = 0.80                          # radius within which skin is taken away
donor = 1.5                           # the paint is taken this far towards the nose

[[clean]]                             # delete old loose geometry in a box (|x| when mirror = true)
object = "ExteriorDark"
box = [x0, x1, y0, y1, z0, z1]
materials = ["dark"]                  # optional

[[shift]]                             # a group in the wrong place: engines with nacelles, or a wing; runs before reshape
name = "nacelles"
delta = [0, 0, -0.62]                 # outboard, nose, up
objects = ["PropellerL", "PropellerR"]   # move as they are, with their children
box = [x0, x1, y0, y1, z0, z1]        # |x|; loose parts that lie completely inside move, in every other mesh
reach = 1.4                           # optional: only parts that reach this far from the centre line
keep = ["ExteriorGlassClear"]         # optional: meshes that stay
list = true                           # print what moves
# The engines in aircraft.json, stores in loadouts.json and other places outside the model must follow by hand.

[[warp]]                              # move skin smoothly, for example a fuselage that is too narrow; after shift, before reshape
name = "wider fuselage"
delta = [0.09, 0, 0]                  # outboard, nose, up
x = [0.1, 0.7, 0.8, 1.6]              # [none, full, full, none], distance from the centre line; the same for y and z
y = [-2.4, -1.6, 1.0, 1.8]
z = [-9.0, -8.0, -0.2, 0.2]
keep = []                             # meshes that stay

[[lay]]                               # a loose sheet of skin whose edge ends above the skin below it; after warp
name = "fairing behind the canopy"
object = "FuselageRear"
y = [-2.557, -2.15]                   # the edge, and where the sheet starts to come down

[[tip]]                               # fin and rudder end in two different tips: one smooth side outline for both; after lay
name = "fin and rudder"
centre = { Fin = [y, z], Rudder = [y, z] }   # at the hinge; what is higher moves on its ray from here, UVs and paint move along
cove = [-5.09, -5.015]                # y range of the hinge cove, a tall loose part that only stays below the outline
outline = [[y, z], ...]               # from the leading edge over the top to the trailing edge; follow the old outline at both ends

[[twin]]                              # a part of one side is damaged or missing: put the mirror image of the other side there
objects = ["ExteriorStatic"]
to = "port"                           # the side that is replaced
box = [0.0, 0.74, -1.3, 2.2, -0.6, -0.1]   # |x|, y, z

[[reshape]]                           # an airframe without room for the real wheel: move the rings of a lofted nacelle
name = "nacelle"
x = 2.85                              # centre line of the nacelle, both sides
old = [[y, centre_z, half_width, half_height], ...]   # rings as the builder made them; only vertices on them move
new = [[...], ...]                    # the same number of rings, from a drawing

[[move]]                              # skin that was cut off with a panel it does not belong to
object = "ExtCap_waist_l_skin"
to = "ExteriorStatic"
box = [x0, x1, y0, y1, z0, z1]        # |x|

[[slot]]                              # gap in parts that run through the nacelle
objects = ["FlapL", "FlapR"]
x = [2.38, 3.32]                      # |x|

[main]
retracts = true
pivot = [x, y, z]                     # trunnion
wheel = [x, y, z]                     # wheel centre, gear down, oleo extended
stowed = [x, y, z]                    # wheel centre, gear up
axle = [1, 0, 0]                      # axle direction, gear down (camber: [1, 0, -0.05])
stowed_axle = [0, 0, 1]               # axle direction, gear up; leave it out when the wheel only follows the swing
window = [0.12, 0.86]                 # part of the time in which the leg moves; the rest is for doors
late = ["R", 0.15]                    # this side starts later
hide = 0.999                          # optional: do not draw the leg after this time (only when nothing of it can be seen)
tyre = { dia = 0.686, width = 0.216, rim = 0.32, style = "spokes:8", tread = "block", out = 1 }
wheel_on = "GearOleo"                 # node that carries the wheel (default: the last [[main.node]])
```

`pivot`, `wheel`, `stowed` and both axle directions define **one** rotation about one canted axis, as in the real aircraft. A wheel that
turns 90 degrees while the leg swings (P-40, F4U, Ju 88) is `stowed_axle`, too: a real bevel gear does the same. Use a separate `node`
with `deg` only when the picture needs the turn late or early.

**`node`** (list): a moving part between leg and wheel. `{ name = "GearOleo", pivot = [...], on = "GearMain", dir = [0, 0, 1], move = 0.12,
oleo = 0.2 }`. `move`: metres by which the leg shortens during retraction; `oleo`: travel on the ground; `axis` + `deg`: an own turn;
`keys = [[t, fraction], ...]`: an own timing; `on = "airframe"`: a node that does not hang on the leg.

**`part`** (list): `kind`, `on` (node, default `GearMain`; `airframe` = fixed), `mat` (`metal_strut`, `chrome`, `metal_hub`, `dark`, ...).

| kind | fields |
|---|---|
| `tube` | `a`, `b`, `r` (or `[r0, r1]`) |
| `oleo` | `a`, `b`, `r`, `stroke`, `split`, `low_on` (node of the piston) |
| `fork` | `a` crown, `b` axle, `gap` inner width, `r`, `sides` = both / in / out |
| `bar` | `a`, `b`, `width`, `height`, `wide` direction of the width |
| `plate` | `points`, `thickness` |
| `mudguard` | `radius`, `width`, `start`, `end` degrees (0 up, positive to the tail) |
| `hose` | `points`, `r` |
| `lathe` | `centre`, `axis`, `profile` = [[radius, offset], ...] |
| `wheel` | a second wheel: `centre`, `dia`, `width`, ... |
| `existing` | `objects` of the old model (`{S}` = R/L), `shift`, `scale`, `about`, `materials` |

**`link`** (list): parts whose length or angle follows from their two ends.

- `kind = "slide"`: jack or telescopic strut, cylinder at `a` (airframe), rod at `b` (leg). The builder prints the shortest and the longest
  length and warns when one rod cannot do it.
- `kind = "fold"`: two bars with a knee. `bend` is the direction in which the knee goes; without `knee` the brace is straight with the
  gear down. **It is longest with the gear down**: the audit reports `link_mm` when it cannot reach.
- `from = "GearMain", on = "GearOleo", width = 0.09`: scissor links between leg and piston.

**`well`** (list): `outline`, `depth`, `ribs` (spacing, 0 = none), `clearance` to the far skin, `range` = heights that count as outer skin, `pair` (both
sides of the centre line), `plane`. Skin and old parts inside the well go away by themselves.

**`door`** (list): `name`, `outline`, then either `on = "GearMain"` (carried by the leg) or `hinge = [p, q]` + `open` degrees (it always opens
outwards). `shut_when_down = true`: opens for the leg and closes again. `keys = [[t, 0..1], ...]` for another sequence; `pair = true` for
two halves on the centre line (draw the starboard one). Outlines of doors that meet must share their edge.

## Audit

| Value | Limit | Meaning |
|---|---|---|
| `poke`, `side` | 0 | Points of the gear that come out of the top of the wing or nacelle, or out of the side of the fuselage |
| `clash_wheel`, `clash_leg` | 0, 6 | Wheel or leg cuts the skin away from the trunnion |
| `clash_door` | 10 | Wheel or leg goes through a door |
| `struts` | 30 cm² | Struts and braces seen from below with a flush gear up, also through a door on the same leg |
| `bay_out` | 250 | Points of a well that hang below the closed skin and doors: give the well a `range`. Seams inside an open bay count too (C-47 91, Hs 129 206, both checked by eye), so look at the place with `--view below 1 --at X Y Z WIDTH` |
| `bay_top_cm2` | 25 | Wells that can be seen from above or beside, gear up: skin is missing over them, or the roof comes through. Glass does not count as cover |
| `hollow_cm2` | 150 | Area you can look through, because the game does not draw the back of a face |
| `exposed` | reference | Share of the wheel that is seen from below with the gear up |
| `open_cm2` | 150 | Open well with the gear up, when the reference says flush |
| `link_mm` | 1 | A brace that cannot reach |
| `contact_mm` | 20 | Wheels against the ground line through the contact points of `aircraft.json`, and the track |
| `track`, `wheelbase`, tyres | 4 %, 4 %, 6–8 % | Against `gear_reference.toml` |

### Traps
- `range` on a `[[heal]]`, `well` or `door`: the automatic range takes the first surface up to the first jump. A large old hole or an inner shell of a
  nacelle misleads it, and then a strip of old skin or a step stays.
- `nearest = true` on a `well`: the roof stays under the first skin more than 0.25 m above, not under the last one. Use it where a second skin runs a few
  centimetres under the outer one (wing inside a nacelle: He 111, Pe-2, C-47): otherwise that skin hangs under the roof with its back to the viewer, and
  `check_airframe_skin.py` reports `inside-out ... below`. Not where the wing is thinner than 0.25 m: there the roof comes out on top (`bay_top_cm2`); split the
  well and give the part under the second skin a smaller `depth` (P-51D). `close_skin = true` at the top of the file backs what is left (slow: minutes per aircraft).
- Wells of one leg may touch along an edge: there is no wall between them, only the step of the roof. `roof = 0.46` on a well with `liner = false`
  says how high its own plates stand, so that the well beside it closes the rest.
- A nose well under a cockpit: the canopy is no skin for the builder, so nothing stops the roof. Give the depth yourself and stay below the floor.
- `under = "ExteriorStatic"` on a `well`: the roof stays below this object. Without it the roof measures up to the last skin above, which is the
  fuselage where it stands over the wing root, and then the roof comes out of the wing (`bay_top_cm2`).
- `ring` of a `[[heal]]` (default 0.12 m): how far the surroundings shape the patch. On a round nacelle with steep edges the default makes a bulge of
  several centimetres; 0.014 follows the old floor. `donor` must clear the old hole and the whole nacelle, or the patch takes the wrong paint.
- A `fold` link flips its knee when the line of the brace turns past its airframe end during the swing. It shows as `clash_door`. Put `a` beyond the
  stowed `b`.
- Scenes without a `chrome` or `dark` material need them in `[materials]`.
- `gear_probe.py` knows the usual names of old wheels only; without a match it centres on the contact point.

- A `well` under `[main]` that touches the centre line gets a wall in the middle. Give the main wells `liner = false` and draw the whole lining as one
  outline under `[third]`, 6 mm larger (Hurricane).
- The roof of a well is limited by the topmost skin only: at a wing root under a bulging fuselage it can come out of the fairing. A shallow liner with
  `clear = false` and a deep well with `liner = false` solve it (La-7).
- An old moulded bay with a lip: do not stack patches, use one `[[loft]]` between two sound sections (Typhoon, Mosquito).
- `[accept]` in `gear_reference.toml` raises a limit for one aircraft; `third_fixed = true` accepts a tail wheel that stays down. Always with the reason.
- `[[clean]]` selects by the centre of a face: long faces of an old well need several boxes.
- `[[clean]]` misses an end cap that is one large polygon, and `clear` leaves long faces whose centre has nothing above it. A second `well` with
  `plane = "top"`, `liner = false`, `clear = false` and a **tight** `range` cuts them exactly (Me 262).
- A `[[clean]]` box that reaches the height of the wing top takes outer skin with it, and **no audit value shows it** when there is no well under the hole
  (Mosquito wing roots). `tools/blender/lost_skin.py` compares the build with the shipped model; run it after every new box.
- The audit does not see a wheel that cuts the wall of its well. Look at a view from above too.
- A door cut across thin overlapping faces gets dark triangles: a `[[heal]]` over the sound skin with `donor = [0, 0]` first (P-39 wing joint).
- A second inside-out skin under the belly gives false `poke`: `[[clean]]` the strip, then `[[heal]]` it (B-24).
- A second `node` hangs on the leg unless it has `on = "<first node>"`; without it the wheel does not turn, and nothing warns.
- An airframe can be wrong too (B-25 nacelle 1.4 m too short). Compare it with a drawing before you bend the gear to fit.

### A wheel that lies flat in a wing (learned on the P-51D)
1. Put strut, fork and wheel where a photo shows them. A strut beside the wheel needs twice the depth of a strut above it.
2. `audit_gear.py --fit` prints the stowed place with the most room between upper skin and doors. Follow it in steps of 2-3 cm: the numbers change
   when the well moves with it. Keep the distance trunnion-wheel equal by moving the trunnion a few centimetres.
3. The well follows the **circle of the tyre**, then the strut. Door outlines equal the well outlines: the builder makes the gap itself.
4. Still a few contacts: thinner fork arm, `thickness = 0.005` on the doors, tyre width up to 5 % less. In that order.
5. A heal patch that crosses the corner of the fuselage gets dents: end it at the corner.

`stowed <part>: below 12 mm, above 30 mm, OUT of the lower skin by 25 mm at (...)` says how to move `stowed`.

## Lessons

- The struts lie **below** the wheel in a stowed wing gear when the wheel sits inboard of the leg, and above it otherwise: take the side
  from a photo first; it decides whether everything fits.
- Heal first, then cut. A door that is cut from skin with an old hole has the hole; the builder warns.
- Keep a heal outline off sharp corners (fuselage side, nacelle lip): the patch continues the slope that it finds at its edge.
- A tail wheel hangs under the fuselage: with the aircraft level its bottom is far above the main wheels. Check the ground angle:
  `atan((main z - tail z) / wheelbase)` is 10–14 degrees for most tail draggers.
