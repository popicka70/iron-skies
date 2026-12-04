# Terrain and city LOD review

## Reproduce the comparison

Use the worker branch for after and `aca9386` plus autopilot commit `639f855`
with the original 120 m ortho tiles for before. Both use the same height,
hydrography, forest and structures bundles.
The positions below are local east/north metres in `europe-1944`. Altitudes are
MSL, not AGL.

| Site | East | North |
| --- | ---: | ---: |
| London | 7810 | 254922 |
| Paris | 201013 | -29902 |
| Normandy bocage, west of Caen | -19300 | -10600 |

```bash
lane="$HOME/.cache/iron-skies/lod-london"
pgrep -fa 'godot.*europe-1944'
XDG_DATA_HOME="$lane/xdg" flock /tmp/iron-skies-gpu.lock godot --path game \
  --resolution 1280x720 scenes/Main.tscn -- --theatre europe-1944 --air-start --autopilot \
  --spawn-east 7810 --spawn-north 254922 --altitude 2743 --heading 270 \
  --camera chase --bandits 0 --no-hud --screenshot "$lane/review.png" --screenshot-delay 10
```

The review grid uses altitudes 1000, 2743 and 4000, headings 0/90/180/270, and
chase and cockpit cameras. For diagnostics, `--lod-debug` tints the terrain
geometry and water separately; `--lod-debug-ortho`, `--lod-debug-photo`,
`--lod-debug-canopy` and `--lod-debug-structures` isolate other contributors.
To run the grid per version with isolated data and one GPU lock per window:

```bash
python3 tools/mapgen/review_lod_transitions.py --project game \
  --out "$lane/ap-after" --data-home "$lane/ap-xdg"
```

`--mode banks` instead captures fixed Thames and Seine views at 300 and 1,000 m,
and `--mode perf` captures the 2,743 m west-facing chase and cockpit views for
each site with VSync disabled, reporting the median of the last five `mspf`
samples before the screenshot marker per view. Pass `--project` for the frozen
before project and use distinct `--out` paths for each version and mode. To
isolate the tile upgrade, run both versions of the bundle on the same after code
with `--altitude 2743 --heading 270 --camera chase`, omitting `--site` to capture
all three sites. Use the same VSync setting for both sets.

Build the before/after review sheets once each render has finished:

```bash
python3 tools/mapgen/sheet_lod_transitions.py --before "$lane/ap-before" \
  --after "$lane/ap-after" --out docs/media/terrain/lod-transitions
```

For `--mode banks`, pass the two bank output directories. For `--mode ortho`,
pass the unchanged-ortho set as `--before` and the upgraded set as `--after`.
Each sheet is at most 1,200 px per side. The default rejects missing captures;
`--partial` labels each missing panel explicitly.

## Optional 30 m ortho upgrade

Build in separate scratch space, never over a shared terrain symlink:

```bash
TMPDIR="$lane" OPENBLAS_NUM_THREADS=1 python3 tools/build_ortho_batch.py \
  --source s2gm --quarter 2024/Q3 --resolution 30 --workers 2 \
  --tile 31,27 --tile 31,26 --tile 34,31 --tile 30,31 --tile 31,31 \
  --out "$lane/hires" --no-license
python3 tools/check_ortho_tiles.py "$lane/hires" --verbose
```

In a **local** copy of `game/assets/terrain/europe-30m-tiles-1944/ortho/`, replace
only `tile_31_27.jpg.bin`, `tile_31_26.jpg.bin`, `tile_34_31.jpg.bin`,
`tile_30_31.jpg.bin`, and `tile_31_31.jpg.bin` from `$lane/hires/ortho/`.
No `.jpg`, `.import`, catalog, height, water or structures replacement is needed.
The five generated runtime files total 6.5 MiB, a net increase of 6.04 MiB over
the files they replace. All five checked at 0.00% fill
and no-data, and the two same-resolution seams averaged 6.76 and 7.69/255.
The matching-source 30 m tiles, box-resampled to 535×535, differed from the
installed originals by at most 0.14/255 mean luma and 0.77/255 median luma.
The mean exposure already matches, so no additional gain was applied.

**Use all five tiles for the sharper mid band; keep them optional.** The in-engine
[imagery-only A/B](autopilot-ortho-control.jpg) uses the same final code, 2,743 m
west-facing chase camera and autopilot on both sides. Over London, neighbourhood
and field texture connects the foreground roofs to the Thames bends instead of
melting into blur; bright blotches still stand out. Over Paris, more of the street
pattern and riverside park texture carries into the distance, but the pale city
blocks are still prominent. Over the bocage, the finer field pattern is obvious;
the bright blue coastal strip at the right is present with either tile set.
The lighting, structure and fallback fixes work without these tiles, but do not
give the same mid-distance sharpness.

The [matched 12 km source crops](ortho-120m-vs-30m.jpg) isolate imagery detail
from the renderer. The mean absolute horizontal luma step on the displayed
540×310 crops rose from 1.06 to 5.85/255 in London, 0.91 to 5.30/255 in Paris,
and 1.42 to 3.77/255 in Normandy. Each crop's mean luma changed by less than
0.45/255.

## Close river banks

These are autopilot, 10 s, 1280×720 captures. The overview sheets fix the
camera target across versions. The detail sheets crop the original pixels
without resizing.

| River | 300 m MSL | 1,000 m MSL |
| --- | --- | --- |
| [Thames](bank-thames.jpg) ([detail](bank-thames-detail.jpg)) | The foreground natural bank's left-to-right curve has a less harsh pixel edge. The light angular strip on land still has the same corners; it is not the water edge. | The bend has the same outline. Water is darker and the finely stepped shoreline is less apparent, but the angular stretches along the built shore are still visible. |
| [Seine](bank-seine.jpg) ([detail](bank-seine-detail.jpg)) | The pale strip inside the bend is there in both renders and is brighter with the new photo. The antialiasing does not remove its outline or straighten the built quays. | The bend and bridges still read cleanly. The inside strip and bright, segmented quay edges remain conspicuous; this is not a full fix for the owner's jagged-bank report. |

## What the London previews show

[The west-facing layer diagnostics](london-2743-layer-diagnostics.jpg) put the
pale wedge on the blue near river, over an intact yellow terrain chunk. Much of
the bright smear survives in the unlit ortho; the detailed canopy mask follows
woodland rather than the bright patches. Disabling structures removes the dark
marks but does not remove the photo's bright patches.

| London at 2,743 m, chase | Matched preview observation |
| --- | --- |
| [270°, west](london-2743-chase-west.jpg) | The pale surface on the left resolves as dark water; visible ripples remain. The middle distance gains recognizable streets and fields rather than broad smears. There is still a visible handoff between near geometry and the photo, and some photographed roofs remain bright. |
| [90°, east](london-2743-chase-east.jpg) | The ground texture carries through more of the middle distance and the distant pink roof band is less saturated. Near and mid Thames shading still differ; the far reach is bluer than the foreground. |

## Wings-level matrix

The 18 sheets cover 72 matched views (144 frames) at 1280×720. Each sheet
pairs `aca9386` plus autopilot with the final renderer and the five 30 m tiles.
Rows are north, east, south and west. The cockpit masks much of the foreground;
chase is more useful for judging the near handoff. At 2,743 m the two London
sheets and Paris chase used default VSync. The other sheets used `--uncapped`
on both sides to avoid slow display pacing; all shots trigger at the same
simulation tick.

No missing-terrain grey wedge is apparent in the final sheets. That does not
make the handoff invisible: roof blocks still stand out at city edges, pale
photo patches remain, and the foreground Thames and distant water still
differ in colour.

| Site / MSL | Chase, north / east / south / west | Cockpit, north / east / south / west |
| --- | --- | --- |
| London / 1,000 m | [Sheet](autopilot-london-1000-chase.jpg): more detail beyond the foreground roofs / near Thames stays dark, with blue water and bright banks farther on / dark water replaces the lighter foreground river, but the far dark roof strip stays / more clarity beyond the park, with a blurred tan patch inside it. | [Sheet](autopilot-london-1000-cockpit.jpg): greener cover behind the houses / detail fills the mid band but pale patches stay / greener left side, with a hard dark row still at right / less blurred streets beyond the immediate roofs. |
| London / 2,743 m | [Sheet](autopilot-london-2743-chase.jpg): finer street texture around the northern lakes / Thames bends read more continuously but switch from dark to blue / suburbs carry beyond the foreground roofs, with a dark strip still visible to the right / sharper western river and field shapes, with bright roads and photo patches still visible. | [Sheet](autopilot-london-2743-cockpit.jpg): sharper land around the right-side lake / clearer texture through the pink city band / less blurred green fringe, with a dark roof line on the right / western detail carries farther but a bright patch remains by the right wing. |
| London / 4,000 m | [Sheet](autopilot-london-4000-chase.jpg): block and lake edges are clearer, with a pink strip at right / bends line up more clearly but still change colour / sharper suburbs, with a dark row on the right / river and street shapes separate, but the diagonal pale strip on the left persists and is distinct from the glint wedge. | [Sheet](autopilot-london-4000-cockpit.jpg): slightly sharper green and red bands at the sides / similar distant coast, with less prominent red roof bands / dark line at lower right softens but is not gone / small gains around water and streets beneath the wings. |
| Paris / 1,000 m | [Sheet](autopilot-paris-1000-chase.jpg): more texture along the rail corridor, but white rooftops still dominate / park outline improves behind the foreground blocks / more of the road grid reads through the shadowed suburbs / Seine edges are easier to follow but strips of bare-looking ground persist beside the water. | [Sheet](autopilot-paris-1000-cockpit.jpg): slight gain past the rail yards / greener and more defined park at right / fewer blurred gaps between the southern suburbs / improved riverside texture but the dark-to-white roof contrast stays. |
| Paris / 2,743 m | [Sheet](autopilot-paris-2743-chase.jpg): clearer grain between the Seine and foreground roofs / sharper parks, but white rooftops remain heavy / the river now reads through the suburbs, with pale banks / the western parks and bend sharpen without hiding the glaring pale blocks. | [Sheet](autopilot-paris-2743-cockpit.jpg): river and outskirts better defined at left / bright city band barely changes at left / more detail around the river left of the nose / subtle gain above the pale blocks at right. |
| Paris / 4,000 m | [Sheet](autopilot-paris-4000-chase.jpg): the loop of the Seine reads through a sharper street grid / park edges sharpen, but bright roof bands remain / riverbank and suburb texture reads more continuously / foreground park and bend no longer smear together, but white roofs still dominate the right. | [Sheet](autopilot-paris-4000-cockpit.jpg): slightly less blur below the right horizon / the white city at left still stands out / subtle extra grain around the left-side river / sharper riverside ground on the right, with similar distant texture. |
| Bocage / 1,000 m | [Sheet](autopilot-bocage-1000-chase.jpg): sharper mid-distance fields at left, with large soft fields still close / almost unchanged on the already crisp east side / field detail carries farther to the right, but not as sharply as at left / clearer field boundaries behind the near trees, with pronounced softness in the foreground. | [Sheet](autopilot-bocage-1000-cockpit.jpg): fields at left resolve sooner, with a bright blue sea strip / little change across the already sharp ground / the right field band breaks into clearer patches / the western field pattern now reads on both sides of the nose. |
| Bocage / 2,743 m | [Sheet](autopilot-bocage-2743-chase.jpg): left fields now connect to the already crisp right side, but the sea is vivid blue / little change where fields were already sharp; pale flecks remain near the horizon / right-side terrain is less blurred, still softer than the left edge / individual fields are clear through the middle distance, with the blue coastal stripe still visible. | [Sheet](autopilot-bocage-2743-cockpit.jpg): fields sharpen left of the nose / already sharp fields change little, with blue water and horizon flecks in both / more legible fields at left and meanders at right / patches at left resolve into fields, with the bright coast still at right. |
| Bocage / 4,000 m | [Sheet](autopilot-bocage-4000-chase.jpg): the west half of the north-facing field mosaic sharpens; a colour boundary and blue shore remain / little change in the already crisp fields or white flecks / the fields and roads at right are much clearer, though a texture contrast remains / strong gain across the fields with little change to the bright coastline. | [Sheet](autopilot-bocage-4000-cockpit.jpg): more detail on the left but the blue sea dominates both / white flecks and saturated water persist near the left shore / right-side fields and river sharpen slightly / a small gain near the wings with much the same view to the horizon. |

## Frame time and gate status

**The +5% gate did not pass:** London chase, London cockpit and Paris chase
exceeded it. Three uncapped passes used Godot 4.7.2 .NET, Vulkan Forward+,
Radeon RX 9060 XT, 1280×720, 2,743 m MSL and heading 270. Each sample below is
the median of the last five FPS reports before the screenshot marker.
Pass 1 ran the baseline suite then the final suite; passes 2 and 3 paired
individual views, with the final renderer first in pass 3. The aggregate
compares the two medians across the three passes; all values are ms/frame.
The 120 m control was measured once in pass 2 with the same final code.
The first bocage cockpit after window resized to 3608×2030 and was discarded;
the first column for that view is a later replacement pair at 1280×720.

| View | Pass 1 | Pass 2 | Pass 3 | Aggregate | Final, original tiles |
| --- | ---: | ---: | ---: | ---: | ---: |
| London chase | 2.65 → 2.74 | 2.57 → 2.70 | 2.57 → 2.74 | 2.57 → 2.74 (**+6.61%**) | 2.71 |
| London cockpit | 2.65 → 2.81 | 2.59 → 3.02 | 2.64 → 2.80 | 2.64 → 2.81 (**+6.44%**) | 2.68 |
| Paris chase | 3.31 → 3.54 | 3.27 → 3.42 | 3.16 → 3.48 | 3.27 → 3.48 (**+6.42%**) | 3.41 |
| Paris cockpit | 3.04 → 3.23 | 3.01 → 3.16 | 3.59 → 3.19 | 3.04 → 3.19 (+4.93%) | 3.15 |
| Bocage chase | 0.99 → 1.06 | 0.97 → 0.98 | 1.26 → 1.03 | 0.99 → 1.03 (+4.04%) | 1.01 |
| Bocage cockpit | 1.16 → 1.18 | 1.16 → 1.16 | 1.16 → 1.17 | 1.16 → 1.17 (+0.86%) | 1.15 |

Individual runs vary. The original-ortho control was close to the upgraded
renderer in five of six views in its pass, so these results do not isolate
the regression to the new tiles. Do not compare this result with the earlier
London previews' VSync-limited 6.28 → 6.26 ms delivered cadence.

Other gates on this branch: game build, 665 .NET tests, 442 Python tests, licence
audit, floating-origin precision (0.0252 mm worst), takeoff 612 m with hash
`CA807B7A96EA1777`, mission `landed=1`, and `net_smoke_test.sh 7951`.

Images contain modified Copernicus Sentinel data 2024 and OpenStreetMap data
© OpenStreetMap contributors.
