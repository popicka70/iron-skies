# Forests from altitude — spec 0017

The left side of each pair uses the original coarse canopy (`--no-forest-detail`);
the right side adds polygon coverage and crown shading. Both keep the same tree
meshes and billboards, terrain, rivers, orthophoto, and fog. Godot rendered at
1280×720 with the default FOV for each camera; these contact sheets are downscaled.
High sun is 62°; low sun is 15°. The paths hold the requested AGL over the
terrain rather than a fixed altitude above sea level.

The 17 sheets contain 37 matched pairs. The altitude matrix covers all four
sites at 1,000, 2,000 and 4,000 m in
high-sun chase and low-sun cockpit. Low-sun chase is included at 2,000 m,
and high-sun chase at 150 and 600 m. This is not a full crossing of every
camera and sun combination.

## What changed

The 120 m imagery still supplies colour rather than deciding where trees end.
[`ForestStreamer`](../../../../game/scripts/World/ForestStreamer.cs#L620)
rerasterizes the polygon rings already in each ISF1 tile. Four 8 m-spaced
samples produce fractional coverage in each 16 m RG8 texel. The second
channel is the coverage-weighted sum of the spruce, pine and fir fractions.
The pages have mipmaps and use a nine-slot ring. Page expansion runs on one
worker; the main thread uploads within the shared stream budget. Air starts
prewarm on the loading screen. Each GPU layer is 2.54 MiB with mipmaps,
22.89 MiB total; one in-flight raster uses a 4 MB sample buffer and 2 MB
unmipped output, plus row intersections and the temporary Godot image.

The [terrain shader](../../../../game/assets/shaders/terrain.gdshader#L175)
blends the coverage over the old canopy between 700 and 1,000 m AGL and
hands it back to the old canopy between 8.5 and 14.5 km horizontally.
Absolute map coordinates keep the 14 m crown field fixed through
[render-origin rebases](../../../../game/scripts/World/TerrainWorld.cs#L847).
The crown field changes both colour and lighting normals but does not raise
the terrain. A fully weighted page skips the coarse canopy sample; crown
grain replaces the two much finer ground-noise octaves inside resolved
stands. The existing river underlay and far river shading remain in the
shared shader.

No bundle rebuild or installation is required; the baseline continental
`europe-1944/forests` bundle was used throughout. Clearings and cuts must
already exist in the source polygons. A thin ride can still disappear when
it is subpixel or missing from OSM; the rest of the imagery is no sharper.

## Alternatives

- **Existing ortho plus coarse canopy:** the Ardennes 3,000 m pair shows the
  original smooth green patches on the left. The right restores stand edges
  in the foreground while the Meuse bend and distant terrain remain visible.
- **Reuse the binary 16 m placement grid directly:** the early 2,000 m
  Ardennes test restored large boundaries. In tile `(22, 8)`, an independent
  Rasterio raster of the same rings with four centre samples per 16 m texel
  counted 19,845 texels marked fully wooded by the placement grid that
  had partial or zero cover. Keeping partial occupancy retains more narrow
  openings at the same GPU page size.
- **Anisotropic mask fetch:** the initial 2,000 m prototype measured
  1.19 → 1.25 ms (+5.04%). The lighter trilinear pass, also using
  squared-distance gates, measured 1.25 → 1.25 ms on its next run.
  These are whole-frame comparisons, not isolated sampler timings.
  A finer aerial mosaic or signed-distance bundle was not built or timed.
- **Keep both ground-noise octaves under the canopy:** skipping just the
  redundant coarse sample was not enough at Fontainebleau (4,000 m,
  35 seconds: 1.19 → 1.25 ms, +5.04%). Using only crown grain inside the
  resolved stands reached 1.19 → 1.19 ms in the same pass.

## What the pairs show

| Pair | On-screen result |
| --- | --- |
| [Ardennes: chase, high sun](ardennes-chase-high.jpg) | At 1,000 m, the existing trees gain a dark bed around the village and its roads. At 2,000 m, the clearings and scalloped stand edges next to the Meuse are visible between sparse billboard rows. At 4,000 m, the foreground breaks into parcels; the distant green backdrop is still soft. |
| [Ardennes: cockpit, low sun](ardennes-cockpit-low.jpg) | The clearest change is the dark stand along the lower-left window at 1,000 m. At 2,000 and 4,000 m the difference is much less visible with the foreground below the instrument panel. The river and horizon remain continuous. |
| [Ardennes: chase, low sun](ardennes-chase-low.jpg) | At 2,000 m the sunlit edges beyond the dark foreground become distinct. The pronounced foreground shadow and striping are visible on both sides. |
| [Ardennes: 150 and 600 m](ardennes-low-level.jpg) | Near the lane at 150 m, the alternating broadleaf and needleleaf tree meshes are unchanged. At 600 m the distant billboards and village still have the same silhouette and colour. |
| [Ardennes: 3,000 m gate framing](ardennes-perf.jpg) | The Meuse remains visible on both sides, with the largest difference in the foreground woods. Long runs farther along this route show an unrelated grey terrain patch in both variants, so the 10-second shot is used here. |
| [Black Forest: chase, high sun](black-forest-chase-high.jpg) | At 1,000 m the tree instances still do most of the work; the canopy fills exposed vegetation underneath. At 2,000 m the pale gaps and tracks across the wooded hills stand out. At 4,000 m dark stands frame the lighter valley and settlements, though individual crowns are barely resolved. |
| [Black Forest: chase, low sun](black-forest-chase-low.jpg) | The 2,000 m frame shows the strongest crown relief: lit hillsides are visibly stippled up to the shaded gaps, with the original deep valley shadows still present. |
| [Black Forest: cockpit, low sun](black-forest-cockpit-low.jpg) | At 1,000 m the darker stand is visible below the side windows. The differences at 2,000 and 4,000 m are subtle; the camera looks toward the far canopy and the dash hides the near slope. |
| [Black Forest: 150 and 600 m](black-forest-low-level.jpg) | At 150 m the open slope and trees beside the farm buildings look the same. At 600 m the existing tree rows and pale pasture tracks retain the same shape. |
| [Fontainebleau: chase, high sun](fontainebleau-chase-high.jpg) | At 1,000 m there is a textured floor under the dense billboards. At 2,000 m the Seine-side stands and small open glades are easier to separate, although the billboard rows are still visible. At 4,000 m the woods look continuous except for the mapped glades, parcel boundaries and straight routes. |
| [Fontainebleau: chase, low sun](fontainebleau-chase-low.jpg) | At 2,000 m the clearing near the sightline and the far woodland margin are distinct; deep foreground shade and billboard striping still obscure detail. The Seine is visible in both frames. |
| [Fontainebleau: cockpit, low sun](fontainebleau-cockpit-low.jpg) | The wooded floor is more solid beneath the side windows at 1,000 m. At 2,000 m the Seine and woodland margin are visible, but at 4,000 m most visible ground is already in the distance blend. |
| [Fontainebleau: 150 and 600 m](fontainebleau-low-level.jpg) | At 150 m, bright foreground crowns meet the same dark stand and open glade. At 600 m the track and large clearing have the same silhouette; billboard rows remain visible in both frames. |
| [Normandy: chase, high sun](normandy-chase-high.jpg) | The 1,000 m view is dominated by fields and hedgerows. At 2,000 and 4,000 m the wooded gullies and thin stands cut through the background, but the improvement is local: broad fields still show the soft mosaic. |
| [Normandy: chase, low sun](normandy-chase-low.jpg) | At 2,000 m the change is limited to a few dark gullies and small stands. Strong shadow striping, visible in both frames, dominates the foreground. |
| [Normandy: cockpit, low sun](normandy-cockpit-low.jpg) | The near dark tree line is visible at 1,000 m. At 2,000 m and 4,000 m the canopy change is hard to distinguish; the coastline and hazy backdrop remain in place. |
| [Normandy: 150 and 600 m](normandy-low-level.jpg) | No visible canopy change in these pairs. The same near trees, long hedgerows, farm buildings and roads remain, including the tree rows visible across the 600 m valley. |

## Spec performance gates

| A/B pass | Median frame, before → after | Forest telemetry, after |
| --- | --- | --- |
| Normandy, 150 m, 50 s | 1.25 → 1.04 ms (−16.80%; within gate) | 3.1 ms worst build step, 7.6 ms GC/min, 0 hitches; pass |
| Normandy, 600 m, 10 s | 1.13 → 1.14 ms (+0.88%; within gate) | Render-cost check |
| Ardennes, 3,000 m, 40 s, final shader | 1.04 → 1.07 ms (+2.88%; within gate) | 0.2 ms worst build step, 16.2 ms GC/min, 0 hitches; pass |
| Fontainebleau, 4,000 m, 35 s, final shader | 1.19 → 1.19 ms (+0.00%; within gate) | Render-cost retest |
| Black Forest, 2,000 m, cockpit, low sun, 30 s, final shader | 1.21 → 1.25 ms (+3.31%; within gate) | Render-cost retest |
| Fontainebleau, 2,000 m, chase, low sun, 30 s, final shader | 1.39 → 1.39 ms (+0.00%; within gate) | Render-cost retest |

Steady medians are from `check_render_perf.py`; the short 10-second passes
failed the extrapolated GC/min gate on both sides at both sites. The long
passes use the same commands and limits with more samples. The negative
deltas on short or lightly loaded passes should not be read as a speedup.
At 3,000 m in the short Ardennes pair, Godot reported 1,265.2 → 1,289.4 MB
of textures; at 150 m in the short Normandy pair it reported 1,053.8 MB
on both sides.

The sequence spans the renderer tuning commits; early sheets demonstrate the
same mask and crown shape, but still have the original subpixel ground grain.
The low-sun cockpit pairs are useful for checking the horizon handoff, not
for judging individual crowns behind the instrument panel.

Five of the 37 original short frame comparisons exceeded +5%; each met
the frame-time limit in a separate longer retest. Black Forest at 4,000 m chase
measured +20.19% in its image run, then −22.68% over 35 seconds. The latter
is a frame comparison only: that route's separate altitude tracking check
reported 54.3% within tolerance. Normandy at 2,000 m chase measured
+11.20%, then +0.00% over 35 seconds. These
are not evidence of a speedup. Fontainebleau at 4,000 m chase was +21.93%
in the short run before shader tuning; the final longer result is above.
Black Forest cockpit and Fontainebleau chase at 2,000 m in low sun
initially measured +5.04% and +7.87%, respectively; both passed their
longer final-shader runs. Two long Ardennes trials were discarded because
the window resized to 3608×2030. The final gate used the runner's locked
1280×720 window.

## Gameplay and content gates

The C# build succeeded with no warnings or errors. `dotnet test` ran 651
tests; `python3 -m unittest discover -s tests/python` ran 439. The licence
checker passed. With isolated game data in `europe-1944`, `--takeoff-test`
reported 612 m, tick 5136, hash `CA807B7A96EA1777`; `--mission-test`
reported `landed=1`. `./tools/net_smoke_test.sh 7937` passed with two clients.

## Reproduce

```bash
python3 tools/mapgen/review_forests_from_altitude.py \
  "$HOME/.cache/iron-skies/forest-alt/polygons" \
  --agl 1000 --agl 2000 --agl 4000 --camera chase --sun high
python3 tools/mapgen/review_forests_from_altitude.py \
  "$HOME/.cache/iron-skies/forest-alt/polygons" \
  --agl 1000 --agl 2000 --agl 4000 --camera cockpit --sun low
python3 tools/mapgen/review_forests_from_altitude.py \
  "$HOME/.cache/iron-skies/forest-alt/polygons" --agl 2000 --camera chase --sun low
python3 tools/mapgen/review_forests_from_altitude.py \
  "$HOME/.cache/iron-skies/forest-alt/polygons" --agl 150 --agl 600 --camera chase --sun high
python3 tools/mapgen/review_forests_from_altitude.py \
  "$HOME/.cache/iron-skies/forest-alt/fixed-gate" \
  --site ardennes --agl 3000 --camera chase --sun high --seconds 40
python3 tools/mapgen/review_forests_from_altitude.py \
  "$HOME/.cache/iron-skies/forest-alt/long" \
  --site normandy --agl 150 --camera chase --sun high --seconds 50
python3 tools/check_render_perf.py \
  --baseline-dir "$HOME/.cache/iron-skies/forest-alt/polygons/before" \
  "$HOME"/.cache/iron-skies/forest-alt/polygons/after/*.log
```

The runner sets an isolated `XDG_DATA_HOME`, checks for other Godot runs,
and takes the shared GPU lock for each capture. Use separate outputs for
different capture delays. The last command reports the short-run outliers;
compare their longer logs separately as described above.
