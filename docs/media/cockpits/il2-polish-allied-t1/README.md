# Tier 1 Allied fighters geometry polish, Mk XIVe card audit, P-51D hood skirt — 2026-12-11

Phase 3 (Tier 1 Allied fighters) of the
[IL-2 cockpit reference study](../../../research/il2-bos-cockpit-reference-study.md),
spec 0016 Wave 2 lane 2B, plus spec 0016 remaining-work item 4 (P-51D exterior
`CanopyHoodFrame` skirt). Branch `feature/0016-cockpit-polish-allied-t1`.

The IL-2 *Great Battles* screenshots were compared privately at ≤1200 px from the
git-ignored `reference-photos/il2-bos-cockpits/`. **Every image in this directory is an
Iron Skies capture or render**; none is derived from a reference image.

## What the side-by-side found (and what was already there)

The study's Pillar 1–2 gap list predates the December fleet rounds. On `main` the five
builders already sweep 37-point bows with flange lips, seals and slotted screws, recess
dial faces ~10 mm behind chamfered bezels with four corner screws, and carry corrugated
oxygen hoses, knurled trim wheels, pleated boots and wire looms. The gaps that remained
in matched pilot-eye views were:

| Aircraft | Gap against the IL-2 reference | Fix |
| --- | --- | --- |
| `p38j` | Yoke at y 0.43 m, z 0.27–0.44 m: 62–68° below the sightline, invisible from the seat even looking 35° down (IL-2: half-wheel framing the lower panel) | Yoke, boss, Dive Recovery placard/toggle, spokes, grips and triggers raised 70 mm and moved 40 mm forward; column and trigger cable re-routed; moulded finger ribs on both grips. Boss stays 47 mm clear of the switch-box toggles |
| `p38j` | Bows were the 21-point glazing ring linearly subdivided: flat facets and a kink at the crown; bare rails, one red latch | Screen, hinge and rear-fairing bows resampled at 61 points on the analytic canopy loft (same 4 mm inset; chord sag ≤ 1 mm); domed rivet rows between the screws on the screen and hinge bows; paired red release latches |
| `p47d-25`, `tempest-v`, `typhoon-1b` | Bows read as bare extrusions next to IL-2's riveted, flanged channels | Domed rivet rows on the inner face of every hood/windscreen bow between the existing screws |
| `spitfire-mk14` | Not on `cockpit_card_audit` (owned by a parallel lane in Wave 1); starboard oxygen dial wound toward the wall; placards stretched up to 1.57×; two indicator tiles stretched onto non-square plates | Migrated (below) |
| `p51d-25` | Exterior hood skirt opaque 13–15 cm above the sill; cockpit `HoodPane` already glazed to sill + 34 mm | Trimmed (below) |

Hawker windscreens are flat armoured trapezoids on the real aircraft and in the IL-2
references, so their straight top members were kept. The P-47D-25 is a bubble-top with no
overhead bows; its fore bow sits ~20° above the 0.485 m eye. The Mk XIVe hood bows already
carried rivet rows; its geometry was left untouched apart from the cards, so the 2026-12-11
spine closure is preserved exactly.

## `spitfire-mk14` on `cockpit_card_audit`

* Every dial face, glass cover, horizon/compass card, needle, placard and the reflector pane
  is built with `create_card()` (authored winding, UVs per vertex) and registered; `export()`
  fails on any unregistered atlas object.
* `face_side()` wound the screen-right axis the wrong way (`ry = -nx`): the starboard
  oxygen regulator dial faced the wall and showed blank from the seat. Now `ry = nx`.
* `SPIT14_PLACARDS` aspects are the measured plate width/height (12 of 19 were off by
  13–57 %); every style, including the vertical undercarriage indicator and the yellow
  main-fuel plate, is painted with `strip_size()` + `letterbox_square()` and sampled with
  `placard_uv_corners()`. The `full_tile` path is gone.
* **65 cards, 0 problems, 0 notes.** Triangles 86,370 → 86,370. Every mesh in the GLB has
  the identical vertex set to `main` (3 card triangle diagonals re-split); the spine,
  turtledeck, deck rings and closing bulkhead are untouched. Geometry gate 11 → 11 (the same
  pre-existing entries, none new).

Proof: [`spitfire-mk14-card-audit-closeups.jpg`](spitfire-mk14-card-audit-closeups.jpg)
(Blender workbench from the pilot eye, `main` left, branch right): oxygen dial blank →
readable; FUSES & SWITCHES / T.R. 1143 plates at true aspect; yellow MAIN FUEL plate gains
its ON lettering; UNDERCARRIAGE UP/DOWN indicator unstretched.

## P-51D-25 exterior `CanopyHoodFrame` skirt (spec 0016 item 4)

`build_p51d.py` gains `trim_hood_frame_skirt()`. It bisects the lp41 frame along the sill
curve + 34 mm (the cockpit's `HOOD_SILL_RISE`, piecewise planes, side faces only) and moves
every side face between that cut and the local glass edge (+20 mm lip), over the glazed
span y −0.56…0.92 m, into `CanopyHoodGlass` with the glass material. The front bow, the
rear fairing tip and a slim lower frame stay opaque. The lp41 hood glass is itself an
~11 mm solid shell, so the 15 mm skirt shell moves whole. 669 faces moved.

The lp41 atlas unwrap is not run-to-run reproducible (a fast rebuild changed UVs on 18
meshes, which would misalign the shipped 4K skin), so the trim is applied by a new
re-export mode that opens the saved source scene. A plain re-export of
`art/aircraft/p51d-25/p51d-25.blend` is byte-identical to the shipped LOD0:

```bash
flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
  --python tools/blender/build_p51d.py -- --trim-hood-skirt-from-blend
flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
  --python tools/blender/build_lods.py -- --aircraft p51d-25
```

The full pipeline calls the same function after the atlas bake, so a future full rebuild
keeps the trim.

| | `main` | branch |
| --- | ---: | ---: |
| LOD0 `CanopyHoodFrame` / `CanopyHoodGlass` vertices | 1,885 / 1,323 | 1,553 / 2,191 |
| LOD1 / LOD2 frame, glass | 1,053, 686 / 421, 292 | 854, 1,125 / 338, 490 |
| Other meshes in LOD0/1/2 | — | identical |
| `blueprint_score` side / top / front IoU | 0.885 / 0.931 / 0.908 | 0.885 / 0.931 / 0.908 |
| Gate `HoodPane` glazing fit max / p95 / mean | 104.9 / 72.8 / 11.0 mm | 27.8 / 4.0 / 2.2 mm |
| Gate defects | 54 | 54 |
| Cockpit card audit | 56 cards, 0 problems | 56 cards, 0 problems |

* The side IoU is below the 0.93 target on `main` already (the lp41 rebuild); the trim does
  not change any silhouette.
* The 13 `HoodPane` vertices still over 10 mm are all on its front ring (y 0.95 m), where the
  glass seats inside the opaque front bow; that is a physical seat, not skirt.
* Cockpit refit (`build_p51d_cockpit.py`): with the glazing now down to the sill + 34 mm, the
  cockpit `Canopy rail inner face` is classified as a frame member, and one 1.46 m curved
  sweep measured 40.6 mm deep from its own curvature (22 × 12 mm profile). It is swept in
  three overlapping lengths, as the P-47 rails are; no other cockpit part moved (cockpit
  76,503 → 76,551 triangles).

Proof: [`p51d-25-hood-skirt-workbench.jpg`](p51d-25-hood-skirt-workbench.jpg) (side and
front-¾, frame red, glass blue; `main` left, branch right) and the in-game gallery pairs
`p51d-25-exterior-{port,f34}-{before,after}.jpg`.

## Gates

| Aircraft | Card audit | Geometry gate `main` → branch | Triangles `main` → branch |
| --- | --- | --- | ---: |
| `p47d-25` | 72 cards, 0 problems | 0 → 0 (pass) | 73,178 → 74,090 |
| `p38j` | 75 cards, 0 problems | 0 → 0 (pass) | 54,571 → 57,435 |
| `tempest-v` | 66 cards, 0 problems | 7 → 7 (pre-existing; no new entries) | 75,534 → 76,218 |
| `typhoon-1b` | 65 cards, 0 problems | 41 → 41 (pre-existing; no new entries) | 72,405 → 73,621 |
| `spitfire-mk14` | 65 cards, 0 problems (new) | 11 → 11 (pre-existing; no new entries) | 86,370 → 86,370 |
| `p51d-25` | 56 cards, 0 problems | 54 → 54 (same entries) | 76,503 → 76,551 |

"Same entries" compares the (check, part) sets of the two JSON reports. Each unmodified
`main` builder reproduced its shipped GLB byte for byte before editing.
`check_cockpit_parts.py` passes for all six (shipped geometry = gate copy, no `_PART_ID`).
No surface or draw was added. All `.glb.import` files are untouched (cockpits keep
`meshes/generate_lods=false`, `gltf/embedded_image_handling=2`).

| Check | Result |
| --- | --- |
| `python3 tools/check_takeoffs.py` | all 27 runs OK and on their goldens; `p51d-25` 580 m, tick 4498, hash `090E9306F67D6B91`; Spitfire default 642 m, `158A6D94A28E7DF9` |
| `cockpit_smoke_test.sh` | pass: `p47d-25`, `p38j`, `tempest-v`, `typhoon-1b`, `spitfire-mk14`, `p51d-25` |
| `check_licenses.py` | all assets registered |
| `dotnet test` | 2620 passed |

## Captures

In-engine, 1280×720, isolated profile, after `godot --headless --path game --import`.
`midday` / `night` are air-start cockpit views (`--sun-elevation 55` / `-10`,
`--lock-cockpit-look`); `look-down` / `look-left` are gallery cockpit views
(`--gallery-cockpit`, pitch −35° / yaw 60°).

| Aircraft | Midday | Night | Look down | Look left |
| --- | --- | --- | --- | --- |
| `p47d-25` | [before](p47d-25-midday-before.jpg) · [after](p47d-25-midday-after.jpg) | [before](p47d-25-night-before.jpg) · [after](p47d-25-night-after.jpg) | [before](p47d-25-look-down-before.jpg) · [after](p47d-25-look-down-after.jpg) | [before](p47d-25-look-left-before.jpg) · [after](p47d-25-look-left-after.jpg) |
| `p38j` | [before](p38j-midday-before.jpg) · [after](p38j-midday-after.jpg) | [before](p38j-night-before.jpg) · [after](p38j-night-after.jpg) | [before](p38j-look-down-before.jpg) · [after](p38j-look-down-after.jpg) | [before](p38j-look-left-before.jpg) · [after](p38j-look-left-after.jpg) |
| `tempest-v` | [before](tempest-v-midday-before.jpg) · [after](tempest-v-midday-after.jpg) | [before](tempest-v-night-before.jpg) · [after](tempest-v-night-after.jpg) | [before](tempest-v-look-down-before.jpg) · [after](tempest-v-look-down-after.jpg) | [before](tempest-v-look-left-before.jpg) · [after](tempest-v-look-left-after.jpg) |
| `typhoon-1b` | [before](typhoon-1b-midday-before.jpg) · [after](typhoon-1b-midday-after.jpg) | [before](typhoon-1b-night-before.jpg) · [after](typhoon-1b-night-after.jpg) | [before](typhoon-1b-look-down-before.jpg) · [after](typhoon-1b-look-down-after.jpg) | [before](typhoon-1b-look-left-before.jpg) · [after](typhoon-1b-look-left-after.jpg) |
| `spitfire-mk14` | [before](spitfire-mk14-midday-before.jpg) · [after](spitfire-mk14-midday-after.jpg) | [before](spitfire-mk14-night-before.jpg) · [after](spitfire-mk14-night-after.jpg) | [before](spitfire-mk14-look-down-before.jpg) · [after](spitfire-mk14-look-down-after.jpg) | [before](spitfire-mk14-look-left-before.jpg) · [after](spitfire-mk14-look-left-after.jpg) |
| `p51d-25` | [before](p51d-25-midday-before.jpg) · [after](p51d-25-midday-after.jpg) | [before](p51d-25-night-before.jpg) · [after](p51d-25-night-after.jpg) | [before](p51d-25-look-down-before.jpg) · [after](p51d-25-look-down-after.jpg) | [before](p51d-25-look-left-before.jpg) · [after](p51d-25-look-left-after.jpg) |
| `p51d-25` exterior | [port before](p51d-25-exterior-port-before.jpg) · [after](p51d-25-exterior-port-after.jpg) | [front-¾ before](p51d-25-exterior-f34-before.jpg) · [after](p51d-25-exterior-f34-after.jpg) | | |

Workbench pilot-eye proofs (cockpit GLB only, `main` left, branch right):
[`p38j-yoke-bow-workbench.jpg`](p38j-yoke-bow-workbench.jpg) (forward, look-down with the
raised yoke, left bow),
[`spitfire-mk14-card-audit-closeups.jpg`](spitfire-mk14-card-audit-closeups.jpg),
[`p51d-25-hood-skirt-workbench.jpg`](p51d-25-hood-skirt-workbench.jpg).

## Not done here (next)

* Tempest (7), Typhoon (41), Mk XIVe (11) and P-51D (54) geometry-gate defects are
  pre-existing fit issues against the December exterior rebuilds (spec 0016 item 3/4);
  this lane added none and fixed none of them except the P-51D hood skirt measurement.
* P-51D `HoodPane`/`ArmourPane` mount gap (149 mm), eye-in-hood-volume and panel-normal
  (35.9°) measurements are unchanged.
* `--look-yaw` has no effect in air-start cockpit screenshots (pitch works); the side
  views here use the gallery cockpit mode instead.
