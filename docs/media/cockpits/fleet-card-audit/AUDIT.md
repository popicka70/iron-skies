# Fleet dial & placard card audit — 2026-12-11

Phase 1 of the [IL-2 cockpit reference study](../../../research/il2-bos-cockpit-reference-study.md)
(spec 0016, Wave 1 lane 1B). Branch `feature/0016-fleet-dial-card-audit`.

## Result

| | |
| --- | --- |
| Cockpits audited | 25 (all except `spitfire-mk14`, owned by a parallel session) |
| Builders that now fail the build on a bad card | 23 standalone builders + `p51d-25` |
| Cards per cockpit | 51–109 (dial faces, glass covers, horizon/compass cards, needles, placards, counters) |
| Final audit | **0 problems** on 23 builders + `p51d-25`; `spitfire-mk9` report-only (21 findings, below) |
| Needle spin-axis notes | **0** fleet-wide (see "Tilted needles") |
| Rebuilt GLBs | 22 (`bf110-g4` blocked, below); `spitfire-mk9` and `p51d-25` rebuild geometry-identical (not re-shipped) |

The audit lives in [`tools/blender/cockpit_card_audit.py`](../../../../tools/blender/cockpit_card_audit.py)
and runs at the start of every builder's `export()`. A build fails if any registered card

* faces away from the pilot eye (`n · to_eye <= 0.05`) or, for `facing="up"`, does not face up;
* has degenerate UVs or mirrored art (`(dP/du × dP/dv) · n <= 0`);
* reads upside down or sideways (`dP/dv · up_ref < 0.3`; `up_ref` = world up for wall/panel
  cards, the horizontal direction away from the eye for console/floor cards);
* stretches its art (world texel aspect off 1:1 by more than 10 %).

It also fails on any atlas-material object that was built outside `card()` (no unaudited cards).
The eye is each aircraft's Godot `GetHeroPilotEyeDatum` converted to Blender `(x, -z, y)`.
Each run writes `build/card_audit/<id>.json` (centre, normal, `n·e`, upright, texel aspect,
needle spin axis for every card).

## Root causes found

1. **`mesh_object()` on lone planar faces** (all 23 standalone builders). `recalc_face_normals`
   has no inside/outside for a single quad or disc and flips it arbitrarily; per-loop UVs then
   mirror the art, and a flipped single-sided card is culled from the seat. Fifteen bomber/twin
   builders papered over it with a post-hoc `flip_normals()` per helper; the fighters did not.
   All card helpers (`badge`, `face`, `face_oriented`, `face_side`, `needle`, `pane`) and every
   inline atlas card now use `create_card()` (authored winding kept, UVs per `vertex_index`).
2. **Swapped `placard_side()` winding** (`bf109-g6`, `fw190-a8`, `fw190-d9`; same bug in
   `spitfire-mk9`). Both branches were wound for the opposite wall, so every side-wall placard
   faced the skin: invisible from the seat (see the BORDNETZ and FuG 16 proofs).
3. **Placard aspect not tied to the plate.** Placards were painted into a strip of a declared
   aspect, then stretched into a square cell, with a 128 px minimum height that capped wide
   strips at 6:1. The declared aspect rarely matched the plate: about 160 placard aspects across 23 cockpits
   were off by 10 % to 3.7× (bomber overhead strips worst), and 18 console plates ran their text
   across the plate's short side (squashed 11–25×, e.g. C-47 / B-25J / B-26B `FuelHyd`, Ju 88 / He 111 / Bf 110 / A-20G
   `Electrical`, Lancaster / Halifax `Engineer`).
4. **Mirrored flight-engineer dials** (`lancaster-b1`, `halifax-b3`, `ju52-3m`): `face_side()`
   wrote `u = .5 - .5·s·y/r`; the screen-right axis is `+s·y`.
5. **Fonts** (`bf109-g6`, `bf109-k4`): the font list missed Fedora's
   `/usr/share/fonts/liberation-sans-fonts/`, so Pillow's fallback font drew tofu for Ö/Ü/Ä,
   × and — (SZKK 3 — SCHUSSZÄHLER, HÖHENFLOSSE, KÜHLERKLAPPEN). One shared `load_font()` now
   serves all builders (Liberation Sans Bold, SIL OFL; `fc-match` fallback).

## Placard painting (all 23 standalone builders)

* `strip_size(aspect)` paints at the true plate aspect (no 128 px clamp); `letterbox_square()`
  centres the strip in the square cell; `badge()` samples only that band
  (`placard_uv_corners`). Texels are 1:1 on every plate, exactly like `P51_PLACARD_SIZES`.
* Each placard's aspect in `*_PLACARDS` is the measured plate aspect (the audit enforces it).
* Strips of 8:1 and wider (bomber overhead/limit strips, up to 18:1) use `wide_strip()`:
  no rivets, one or two lines, whichever gives larger text. They are still only 19–40 atlas
  pixels tall; very long legends on 16–18:1 strips stay small (inherent to the plate size).
* Where one atlas key served two plates of different shape and the 6×6 atlas was full
  (B-25J/B-26B overhead), the console copy takes the strip's aspect (thinner plate, same slot);
  near-equal pairs share a compromise aspect (Radio, Oxygen, BombSwitch, DiveBrake).

## Per-aircraft changes (beyond the fleet-wide card/painter switch)

| Aircraft | First audit run | Fixes |
| --- | ---: | --- |
| bf109-g6 | 14 | placard_side winding (10 side placards); starboard oxygen dial rewound; 10 aspects; umlaut font |
| bf109-k4 | 10 | 10 aspects; umlaut font |
| fw190-a8 | 10 | placard_side winding (Latch); 6 console placards read along the console; oxygen dial 12 o'clock outboard; 6 aspects |
| fw190-d9 | 17 | as A-8 (7 console placards, MW 50, Latch); aspects |
| me262-a1a | 11 | starboard console oxygen dials rotated (12 o'clock outboard); counters 2:1; 7 aspects |
| p47d-25 | 3 | Radio console placard reads along the console; 2 aspects |
| tempest-v | 4 | 4 aspects |
| typhoon-1b | 1 | 1 aspect |
| p38j | 3 | 3 aspects |
| mosquito-fb6 | 4 | T.1154/R.1155 rack placard faced aft (away from the crew) — now faces forward like the rack dials, 0.132 m wide on the shared slot; 4 aspects |
| bf110-g4 | 9 | counters 2.86:1; Electrical plate reads across; 7 aspects — **GLB not rebuilt**, see Blocked |
| ar234-b2 | 9 | 9 aspects |
| a20g | 6 | Electrical reads across the console; 5 aspects |
| ju88-a4 | 10 | Electrical reads across; DiveBrake shared aspect (overhead plate 26 → 24 mm); 8 aspects |
| b25j | 12 | FuelHyd reads across; overhead console copy on the strip slot; shared Radio/Oxygen; 5 aspects |
| b26b | 12 | as B-25J; GearFlap pedestal audited against aircraft-forward (shared pedestal, level with the eye) |
| he111-h16 | 10 | Electrical reads across; BombSwitch shared aspect; 7 aspects |
| c47 | 9 | FuelHyd reads across; 8 aspects |
| b17g / b24j | 6 / 6 | Interphone reads across; 5 aspects each |
| lancaster-b1 / halifax-b3 | 9 / 9 | engineer dials unmirrored (3 each); Radio and Engineer read across; 4 aspects each |
| ju52-3m | 10 | co-pilot wall dials unmirrored (2); Radio and FuelBus read across; Oxygen reads along the console, moved 15 mm clear of the regulator box; 5 aspects |

"First audit run" counts only the first problem per card; fixing orientation exposed further
stretch, which the follow-up runs caught. "Reads across" means the designer's plate footprint is
kept and the text runs across the aircraft with its top forward (all are 0.2–0.5 m forward of
the eye); swapping the plate dimensions instead collided with the C-47 fuel-selector manifold.

## Protected cockpits

* **`p51d-25`**: its local `audit_cards()` now delegates to the shared audit (adds the stretch
  and needle-axis checks): **0 problems**, 56 cards. Rebuild is geometry-identical
  (`geometry_hash` a7da1e1a…); the shipped GLB is unchanged.
* **`spitfire-mk9`**: a read-only audit hook (`fail=False`) inspects every atlas card and planar
  needle before the join; it edits nothing, and the rebuild is geometry-identical
  (`c8804eb3…`). The Mk IX does **not** pass — 21 findings left for the owner of
  `spitfire_dial_atlas.py` (outside this lane's files):
  * 6 side-wall placards wound away from the eye (`ThrottleStencil`, `PropPitch`, `ElevTrim`,
    `OxygenValve`, `RadioTR`, `Jettison`): the same swapped `placard_side()` branches.
  * 2 floor labels read sideways (`RudderTrim`, `GearGate`, upright 0.00).
  * 13 stretched faces: placards are painted as square 512 px tiles (`Starting` 6.9×,
    `Flaps` 3.2×, `FuelLamp` 3.0×, `Sight` 2.8×, `Ignition` 2.8×, `FootRest` 2.7× ×2,
    `Cooling` 1.3×, `FuelCock` 0.44×), plus the oil-pressure strip (0.41×), undercarriage
    indicator face and its two lamp windows (0.65×). Fix: paint at plate aspect in
    `spitfire_dial_atlas.py` (`strip_size` + `letterbox_square`), map bands with
    `placard_uv_corners`, swap the `placard_side()` branches, then set `fail=True`.

## Blocked

* **`bf110-g4` GLB not rebuilt.** The builder's own exterior-penetration check fails on
  `Pilot cockpit tub shell` (4 vertices, 3.32 mm at y = 0.781, z = 0.639) against the
  2026-12-10 exterior (`adc0c1b0`), which postdates the cockpit (`19550970`, 2026-12-09).
  Unmodified HEAD fails identically. The card fixes are in the builder and audit at 0 problems;
  they ship with the next tub refit.

## Tilted needles (`FighterCockpit.SetAngle`)

`SetAngle` spins a needle about its node's local +Z (Godot), i.e. Blender local −Y, composed
with the rest basis when that is not identity. For every live needle and rotating card in all
25 cockpits the audit measured: spin axis within 2° of the needle's own face normal, axis
pointing at the eye (clockwise sweep), and needle coplanar with its dial (within 2°).
**No tilted-panel needle needs a `.cs` change.** The tilted dials (P-51D 8° panel and 42° floor
fuel gauges; B-26B `face(tilt_deg)`) either carry their tilt in the node rest basis (P-51D) or
have no live needle (B-26B tilted faces are static).

## Gates

| Check | Result |
| --- | --- |
| Card audit | 0 problems on 22 shipped + `bf110-g4` builder + `p51d-25` |
| `.glb.import` | untouched (`meshes/generate_lods=false`, `gltf/embedded_image_handling=2`) |
| `*_cockpit_parts.json` | unchanged except `mosquito-fb6` (`Radio backing.001` → `Radio rack backing`, `Radio.001` → `Radio rack label`) |
| `check_cockpit_geometry.py` | 14 of 22 pass, 0 defects (`p47d-25`, `p38j`, `ar234-b2`, `a20g`, `ju88-a4`, `b25j`, `b26b`, `he111-h16`, `c47`, `b17g`, `b24j`, `lancaster-b1`, `halifax-b3`, `ju52-3m`). 8 fail (`bf109-g6`, `bf109-k4`, `fw190-a8`, `fw190-d9`, `typhoon-1b`, `tempest-v`, `me262-a1a`, `mosquito-fb6`) on structural parts only (glazing, skin, eye volume, seats) — no card, needle, placard or backing plate among the defects. HEAD's builders give identical counts (`fw190-a8` 18, `typhoon-1b` 41): pre-existing against the December exterior refits. |
| `cockpit_smoke_test.sh` | pass: bf109-g6, bf109-k4, fw190-a8, p47d-25, typhoon-1b, tempest-v, p38j, me262-a1a, mosquito-fb6, c47, b17g, ju88-a4 (+ b26b, lancaster-b1) |
| `check_licenses.py` | all assets registered |
| `dotnet test` | 2620 passed |

## Other observations (not fixed here)

* `bf109-g6`: the Trim placard sits 37 mm outboard of and just below the canopy-latch placard,
  which hides it from the eye (layout, Phase 3).
* `p47d-25` tachometer: no mirror in the current build (that builder already used a
  winding-preserving helper for dials); unchanged before/after.
* `fighter_cockpit_geometry.py`, `fighter_dial_atlas.py`, `twin_cockpit_geometry.py` and
  `tempest_dial_atlas.py` are imported by no builder (every cockpit bakes its own atlas). They
  were left untouched; `docs/aircraft-playbook.md` §7 still tells the Bf 109 G-6 to run
  `fighter_dial_atlas.py`, which no longer applies. Candidates for removal.

## Proofs

Pilot-eye Blender Workbench close-ups (flat albedo, back-face culling on, magenta = nothing),
`main` GLB on the left, this branch on the right:

* `bf109-g6-electrical_label.jpg`: starboard BORDNETZ placard was culled (wound to the wall); now upright.
* `bf109-g6-szkk.jpg`: tofu → SZKK 3 — SCHUSSZÄHLER, 2× MG 131 (font); 6.6:1 plate.
* `bf109-g6-power_label.jpg`: port GASHEBEL placard was culled; now visible.
* `fw190-a8-radio_label.jpg`: FuG 16 ZY console placard was culled; reads along the console.
* `fw190-a8-oxygen_regulator_dial.jpg`: console oxygen dial, 12 o'clock outboard.
* `lancaster-b1-engineer_voltmeter_dial.jpg`: mirrored numerals → correct.
* `lancaster-b1-engineer.jpg`, `c47-fuelhyd.jpg`, `ju88-a4-electrical.jpg`, `b26b-fuelhyd.jpg`:
  text squashed 11–25× → 1:1.
* `c47-overhead.jpg`, `c47-limits.jpg`, `ju88-a4-magneto.jpg`, `ju88-a4-warning.jpg`,
  `tempest-v-*.jpg`, `p47d-25-*.jpg`, `b26b-gearflap.jpg`: aspect corrections.

Reproduce: `flock /tmp/iron-skies-blender.lock blender --background --python-exit-code 1
--python tools/blender/build_<type>_cockpit.py` prints `<id> card audit: N cards, 0 problems`.
