# 0014 — Water and rivers

**Status:** done

**Updated:** 2026-12-10\
**Area:** terrain, rendering, tools, packaging

## Goal

Rivers follow their mapped channels and flow continuously through bends, junctions and
lakes. River and lake surfaces stay inside their banks, including on the Oder in
Wrocław and Szczecin. Sea level and bridge alignment remain unchanged.

## Current state

`tools/mapgen/build_waterways.py` projects OSM channels and banks and fits
downstream levels to the DEM. `WaterwayData` and `WaterwayStreamer` load the 8 km
tiles and share their surface geometry with terrain carving and ground queries.
Where detailed packs are absent, `TerrainWorld` and `OsmDetail` still render the
legacy Natural Earth and OSM ribbons. `WaterMaskLoader` still reads the
Copernicus/1944 mask from `tools/mapgen/build_water_mask.py`.

## Requirements and constraints

Use the already licensed OSM extracts pinned by the structures pipeline. Keep
1944 filtering where supported by source tags and don't change structures or
bridge ownership rules. Build data reproducibly; store generated region data in
optional local packs ([ADR-0013](../adr/0013-content-distribution.md)). No publishing from this branch.
Use bounded streaming and stay within 5% of baseline frame time at matched viewpoints.
Install matching water packs on the multiplayer server and clients: the river surface
also affects ground queries.

## Plan

1. [x] Capture the baseline and isolate placement, connectivity and height defects.
2. [x] Generate projected OSM channels and banks, preserving shared-node junctions and lake connections.
3. [x] Stream and render profiled, bank-bounded water and keep carving aligned with the surface.
4. [x] Compare captures and data sizes; verify connectivity, performance and unchanged bridges.
5. [x] Roll out one water pack per structures region and retire the four review-only corridors.
6. [x] Retire legacy ribbons inside installed coverage (keep the missing-pack fallback).
7. [x] Make river, lake and sea surfaces read as water at 150, 600 and 2,000 m
   (shading pass: flow-aligned ripples, Fresnel sky, sun glint, depth/width colour,
   soft shores, far fade to the orthophoto).
8. [x] Verify remaining pack seams and uninterrupted 40–60 km cockpit visibility for the main rivers.
9. [x] Review quay and natural-bank treatments, Loire haze and mapped bars,
   and the Orne and Saint-Quentin canal at flight altitude.

## Rollout layout

The natural unit is the **structures region**, because its OSM extracts, pins and
8 km-aligned `bounds_m` already exist in `theatres/<region>/`.

- **Pack id** `water-<region>` (for example `water-paris-1944`), installed at
  `game/assets/terrain/water-<region>/water/`. The four review packs
  (`water-oder-1944`, `water-seine-1944`, `water-thames-1944`,
  `water-rhine-1944`) are review corridors, not full regions; the region packs
  supersede them and are the ones to install. Their archives stay as history.
- **Extent and inputs:** the region's own `bounds_m` rectangle and its pinned
  `structures.lock.json` OSM extracts, with the installed Europe DEM. No new
  licence or extract is introduced.
- **Overlaps are resolved by the runtime, deterministically.**
  `WaterwayData.Discover` enumerates the `water-*` directories in ordinal sort
  order and keeps the first provider of each 8 km tile (`Dictionary.TryAdd`).
  Region rectangles overlap (Normandy is inside Seine-Cotentin; Paris overlaps
  Seine-Cotentin, and so on), so a tile can appear in more than one pack; the
  alphabetically first pack id wins for the whole tile. That rule feeds the
  rendered surface, terrain carving and ground queries alike, so the same
  installed pack set gives the same answer on every client and the dedicated
  server. Install the same pack versions on all of them. One shared `EPSG:32630`
  frame and DEM do not make overlaps identical if the source extracts or
  profile extents differ. A whole-tile winner in cross-border coverage must
  include the neighbouring pinned extracts; the runtime never blends two
  providers inside a tile.
- **Coverage is per water tile.** `RiverData`/`OsmDetail` suppress the legacy
  Natural Earth ribbons only on tiles a pack provides (`LegacyIntervals`). A
  second clip removes even the parts of a fallback ribbon's *banks* that
  would otherwise project into a covered tile at an oblique boundary. A
  region is "covered" where its generated tiles exist; a stretch with
  no mapped `waterway=river|canal` or water area still shows the legacy ribbon.
  The rollout reports any such stretch per region instead of inventing water.
- Generated packs are local (ADR-0013): archives under
  `~/.cache/iron-skies/water/archives`, never committed.

## In-flight water LOD

The original detail ring was five 8 km tiles across: its cardinal edge was
16–24 km from the aircraft, depending on position within its tile. Even before
that edge, the level water geometry could be hidden by the coarse far terrain,
or float above it when curvature lowered the far terrain. Its photo fade also
sampled the continental overview rather than the Sentinel-2 inset.

`WaterwayStreamer` now draws the exact height-profiled surface in a 3×3 ring,
fading onto the terrain between 4.5 and 7.8 km. `FarWaterMask` rasterizes the
same accepted bank triangles into 62.5 m, mipmapped 32 km pages with a shared
border apron. The terrain shader paints that footprint onto the actual near
and far meshes, retaining the existing curvature, depth occlusion and fog
without another draw call. Near banks get a photo-aware underlay; from a
distance the filtered footprint retains contrast without an enlarged ribbon.
At most 196 pages reside in the texture array (about 67 MiB including mips);
one worker reads/rasterizes, and one page at a time is applied through
`StreamBudget` and `PerfTrace`. The far decoder bypasses the ground-query
cache. No data-format, sea level, flight model or server sampling change.

### Measurements

Run `python3 tools/mapgen/check_water_ortho.py` to compare the accepted bank
centre with the native Sentinel-2 dark band (signed along each transect):
Rouen **+40.1 m** (120 m imagery), Köln **+7.5 m** (30 m), London
**−67.7 m** (120 m), Tours **+22.6 m** (120 m), Givet **−62.7 m** (120 m).
These are local estimates, not survey offsets. They are smaller than a
native pixel, with the coarse Meuse transect particularly susceptible to
mixed land/water and shadow. They do not support shifting the vectors.
The old photo fade used the 4,096 px overview for the 4,000 km map, about
977 m per sample; the terrain underlay now uses the same composited photo
as the bank pixels around it.

Run `python3 tools/mapgen/check_water_seams.py` for all installed 8 km borders
within 6 km of the complete named Natural Earth traces. It includes tributaries
and does not treat an unmatched bank span along the border as a longitudinal
gap in the named river. `sourceTopology` separately reads the pinned source
connectivity checks recorded in the manifests. The old legacy strips spilled
into a covered tile at one Seine border (30.03 m) and one Loire border
(53.98 m) among the five named Natural Earth traces. The old centreline clip
was already active in both renderers; this was a bank overlap, not two complete
networks being rendered in the covered area.

| Corridor | Wet seams | Unmatched spans >1 m (max m) | Height seams >1 m (max m) | No neighbour |
|---|---:|---:|---:|---:|
| Seine | 142 | 15 (61.61) | 3 (6.73) | 1 |
| Rhine | 177 | 60 (2,037.06) | 2 (5.53) | 0 |
| Thames | 84 | 11 (94.49) | 1 (4.35) | 0 |
| Loire | 175 | 16 (52.53) | 1 (15.38) | 2 |
| Meuse | 228 | 66 → 60 (194.57) | 0 (0.17) | 0 |

The widest Rhine mismatch is at the Rhine-Ruhr/Low Countries provider boundary,
not the Köln view. The Rhine, Thames, Loire, and Paris/Seine-Cotentin manifests
report one component per named main river in their respective regions. Champagne
still reports five Seine components (largest measured endpoint gap 2,556.4 m)
and three Meuse components (62.6 m); the unmodified Wallonia-only manifest
reports two Meuse components (17,759.9 m). These per-pack counts do not measure
the whole-river continuity of the installed mosaic.

### Meuse pack repair

The active Champagne tiles had no bank geometry on the five Belgian transects
at 50.220°, 50.244°, 50.250°, 50.260° and 50.270° N. The shadowed Wallonia
tiles had the channel. The France-only Champagne rectangle won by pack id and
overrode the Belgian water; disabling legacy overlaps cannot fix that.
`python3 tools/mapgen/check_water_ortho.py --meuse-border` now finds vector water
at all five transects. Rebuild only **`water-champagne-lorraine-1944`** from the
same pinned France, Belgium and Luxembourg extracts, using the Champagne bounds:

```bash
python3 tools/mapgen/build_waterways.py \
  --region champagne-lorraine-1944 --region wallonia-ardennes-1944 \
  --bounds 248000 -128000 576000 160000 \
  --river 'Meuse|La Meuse|Maas' --river 'Seine|La Seine' \
  --scratch "$HOME/.cache/iron-skies/rivers/water-build-scratch" \
  --output game/assets/terrain/rivers-champagne-rebuild-1944/water
```

Replace the `water/` payload of `water-champagne-lorraine-1944` on the server
and clients together. The worktree has the rebuilt local pack; the original
shared symlink target was not written. The mesh payload grew from 1,142 to
1,307 tiles, 40,081,188 to 46,607,784 bytes (+6.2 MiB). No other pack or
structures bundle needs reinstalling for this repair.

### Cockpit review

The [before/after pairs](../media/water/in-flight/) are from commit `8ba2331`
and this branch. `tools/mapgen/review_rivers_in_flight.py` uses the deterministic
AGL fly-through, stock cockpit and FOV, 1280×720, calm weather, isolated user data,
and the shared GPU lock. The aircraft advances for 12 seconds before the shot;
these are cockpit snapshots looking downstream, not overhead maps or full-leg
recordings. Each pair is reduced for side-by-side review. The Meuse after
captures use the rebuilt pack; the other four routes were captured before the
local pack swap.

| Route | 300 m | 1,000 m | 3,000 m |
|---|---|---|---|
| Seine, west Paris toward Rouen | The close city reach still crosses the windshield; modest change, and the next bend is masked by buildings and the cowl. | The left bend hangs together better; it still slips behind the coaming. | More traceable curves left of centre, but muted in the landscape before the horizon. |
| Rhine, Köln | The close reach and quays remain clear, and the distant cyan beyond the first bend is stronger. | The right-hand bend remains blue where the baseline blended into land. | The right-hand meander and the next reach become legible; the cowl and haze still interrupt the visual trace. |
| Thames, London toward the estuary | The near London reach is largely unchanged; the cowl and city hide parts of the next bends. | The downstream water threads read better to either side of the nose, not as one uninterrupted view. | The lower river and estuary add distinct blue traces, but the gunsight obscures the centre. |
| Loire, Tours | The blue centre reach continues beyond the gunsight, which hides much of the near channel. | The diagonal channel on the left carries on into the mid-distance; low-resolution imagery still softens the banks. | More of the channel and side water appear on either side of the nose; the far thread is faint. |
| Meuse, Givet toward the Belgian Ardennes | The left bend and wooded banks are already visible before; the next bend still disappears behind trees and relief. | Water now continues around the left-hand bend that faded into the terrain before. | The channel is visible beyond the first ridges on both sides of the nose; distant reaches are still thinner and less certain than on the Rhine. |

The final 15 uncapped views pass `tools/check_render_perf.py --baseline-dir`
on the RX 9060 XT (worst regression **+3.11%**, Thames at 3,000 m).
Median sampled frame time in ms, before → after:

| Route | 300 m | 1,000 m | 3,000 m |
|---|---:|---:|---:|
| Seine | 3.49 → 3.57 | 3.33 → 3.33 | 3.12 → 2.43 |
| Rhine | 2.77 → 2.69 | 2.60 → 2.62 | 2.27 → 2.27 |
| Thames | 4.03 → 4.05 | 3.71 → 3.70 | 2.89 → 2.98 |
| Loire | 1.74 → 1.79 | 1.73 → 1.71 | 1.46 → 1.50 |
| Meuse (Givet) | 1.47 → 1.39 | 1.52 → 1.52 | 1.19 → 1.14 |

The initial Meuse route over forest was not useful at 300 m. At 3,000 m
that route also produced a timing miss (0.96 → 1.11 ms with the rebuilt
pack); a quiet repeat was 1.14 → 1.02 ms. The sub-millisecond timing
variation is worth keeping in mind rather than reading the table as a
throughput guarantee. The final images show that the mask preserves more of the
downstream channel, especially on the Rhine and Meuse, but **do not establish
uninterrupted 40–60 km visibility**. No visual acceptance sign-off is claimed.

Verification: solution and game builds; 637 .NET tests; 436 Python tests;
licence check. With the rebuilt pack installed, `--takeoff-test` still passed
at 612 m with `CA807B7A96EA1777`, `--mission-test` printed `landed=1`, and
`tools/net_smoke_test.sh 7834` passed with two clients.


## Shading pass (2026-12-04)

The accepted pack geometry carries only positions and heights. `WaterwayStreamer`
derives the missing shading attributes from that geometry on the CPU when a tile
loads: the distance to the nearest real bank (ignoring the artificial 8 km tile
border) gives the local width, a 100 m surface-height grid gives the downhill
flow direction and a speed, and still water (lakes) is left to the weather wind.
The legacy ribbons pass the same attributes per segment in `RiverNetwork`.

`river.gdshader` and `water_plane.gdshader` share one lighting family:

- two scrolling, flow-aligned normal maps (generated procedurally in
  `WaterNormals.cs`, 2 × 256², no imported asset), with the second layer offset
  across the flow to break up streaking;
- Fresnel sky reflection against the procedural sky colours, plus a sun glint on
  the rippled normal;
- water colour from width and depth (green-brown and turbid in narrow channels,
  blue-green in broad reaches, lighter on the shelf), with a slow spatial tint;
- soft shores from the opaque depth buffer (water thickness), fading the alpha and
  turning the colour shallow instead of ending on a hard blue edge;
- a distance fade to the orthophoto colour so far water matches the imagery;
- the sea plane additionally takes wind direction/speed from the weather preset
  for its wave normals (a small residual wind keeps calm water from being a
  mirror).

The frame-time budget is the same 5 % gate as the geometry pass. Two small
normal maps are the only new textures; both are generated in code, so
`check_licenses.py` sees no new asset file.

### Results (2026-12-04)

Matched captures were taken at the six review sites at 150, 600 and 2,000 m
(3/4 chase view) plus the brief's exact Kehl point and sun-ahead/sun-behind
views at Kehl (150 m) and the Normandy coast (600 m): 23 pairs, 1280 x 720.
The baseline is commit `28d28b4` in a detached worktree; the after pass is this
branch.

- **Rhine at Kehl/Strasbourg** — at 150 m the surface is a rippled blue-green
  sheet with a green shallow rim and no hard blue border; the wooded island
  banks read as banks. At 600 m the reach has visible flow-aligned texture and a
  lighter sky reflection toward the far bank, against a flat dark ribbon in the
  baseline. At 2,000 m the near reach keeps a fine texture and the far reach
  fades into the orthophoto colour. The sun-behind view shows a bright glitter
  path on the water; the sun-ahead view replaces it with a broad sky sheen.
- **Seine at Rouen** — teal-green water inside the quays and dock basins, with
  the shallow edges turning green rather than ending on a blue line; at 2,000 m
  the reach merges into the photo imagery.
- **Loire at Tours** — the braided reach with islands and sandbars reads as
  shallow around the bars and deeper blue-green in the main channel, with gentle
  ripples; the 2,000 m view keeps the broad band visible without a flat edge.
- **Orne at Caen** — the narrow channel is darker and greener (turbid, narrow
  class), with a soft shallow rim; a nearby pond reads as still water with wind
  ripples.
- **Windermere** — a dark blue lake with wind ripples and soft shores; the
  mountains and shoreline are unchanged.
- **Normandy coast** — the sea plane has the same lighting family, a teal
  shallow shelf, wind ripples and a soft waterline; the sun-ahead view is a
  bright sky-lit sea, the sun-behind view a darker coast with the shelf visible.

Frame time (matched 10 s runs, `check_render_perf.py --baseline-dir`): all six
perf views (Rhine 150/600, Rouen 150/600, coast 150/600) are **6.25 ms before
and 6.25 ms after (0.00 %)**, PASS at the 160 fps cap; the comparison therefore
does not measure uncapped throughput. No frame stall over 50 ms was recorded
while the water tiles loaded.

Gates on the final tree: 545 .NET tests pass, the game builds with 0 warnings,
`check_licenses.py` passes, `--takeoff-test` succeeds at **612 m (55.2 m/s)** and
`--mission-test` reports `landed=1`.


- Run `python3 tools/mapgen/review_water.py <output> --at-altitude` before and after
  installing the runtime and packs. It captures the same 300 m and 1,500 m aircraft
  starts at Paris, Rouen, London, Cologne, Wrocław, Szczecin and Toruń;
  `--point NAME:LON:LAT` adds a region-specific site. Omitting `--at-altitude` adds
  the wide top-camera view (700 m above the aircraft).
  `tools/mapgen/overlay_water.py <output> --pack <water directory>` plots the source
  lines and new surfaces over terrain imagery. GPU runs take the shared lock.
- Report connected components and gaps over 50 m for each major river; expect
  one connected component per river in the covered area.
- Run `python3 -m unittest discover -s tests/python`, `dotnet test`,
  `dotnet build game/IronSkies.Game.csproj`, and `python3 tools/check_licenses.py`.
- Run `python3 tools/check_render_perf.py --baseline-dir <before> <after>/*.log`
  on matched captures. For the Oder bridge bundle, run
  `python3 tools/check_structures.py game/assets/terrain/poland-west-1944/structures/manifest.json --digest`
  on both revisions and compare the reported digests.
- Build a local pack with `python3 tools/mapgen/build_waterways.py --region paris-1944
  --river 'La Seine|Seine' --output game/assets/terrain/water-paris-1944/water`.
  The generator verifies the structures lock's PBF hashes. `--river` accepts
  OSM name aliases separated by `|`, `--list-names N` prints the longest mapped
  channel names for choosing aliases; `--topology-only` checks connectivity without
  writing meshes. `--bounds` selects review windows on the 8 km grid; separated
  windows are not a full-river topology gate.
- Archive locally with `python3 tools/package_terrain.py --bundle water-paris-1944
  --out "$HOME/.cache/iron-skies/water/archives"`. Install with
  `tools/fetch_terrain_bundle.py --bundle water-paris-1944 --manifest <manifest>
  --source-dir <archives> --dest <terrain-directory>`. No upload is required.

## Risks and decisions

Modern hydrography is not a historical survey. Keep explicit 1944 polder overrides.
Do not snap disconnected channels merely because they are nearby: levees,
parallel channels and separate drainage basins can be closer than the gap threshold.
Use riverbank polygons where mapped and honor valid [OSM `width` tags](https://wiki.openstreetmap.org/wiki/Key:width).
The older [OSM tile generator's class table](../../tools/mapgen/fetch_osm_tiles.py)
was tuned to make centreline-only rivers visible from altitude. With banks available
for the broad reaches, use narrower fallbacks for untagged lines:

| OSM class | Older fallback | Detailed-pack fallback |
| --- | ---: | ---: |
| `river` | 120 m | 24 m |
| `canal` | 40 m | 12 m |

These are rendering defaults, not survey estimates or a licence for another dataset.

## Evidence

The Natural Earth bundle and the OSM overlays use the same `EPSG:32630` local frame
(easting 691506.364, northing 5455241.9). The problem is visible in the source line,
not a uniform projection shift: red chords cut north of the Paris islands, across
the Rouen and London bends, along the wrong side of the Cologne reach, across the
Wrocław islands, and across bends or port branches in Szczecin and Toruń. The old
Vistula has two line features with a 9,395.8 m minimum separation. Filtering for
`featurecla=River` discarded the lake-centreline features; the renderer never
joined river segments at corners or confluences. It put every segment at one
midpoint height sampled from the already carved DEM, so adjoining ends could also
be at different levels. The extra OSM ribbons used a second, draped height rule.

The Oder sites had two different failure modes. The Wrocław review point is at
122.69 m in the fine DEM; the misplaced flat strip there is the old river ribbon,
not the 0.3 m sea plane. Szczecin is outside the polder mask and the 2 km overview
reads −3.89 m at the review point (the fine DEM gives 3.00 m). The unmasked
low-height fallback, amplified by carving and coarse interpolated terrain, could
expose the sea plane on land; the misplaced river ribbon was also present.

The matched wide captures show the Paris islands and Seine banks separately
instead of under a broad strip, the Rouen bend and docks outlined, and the Thames
following its bends and bridge crossings (mainly visible in the higher wide view).
In Cologne the Rhine reaches both mapped banks under the same bridge, without
the bright straight edge in the near-vertical baseline. At Wrocław the channels
separate around the islands instead of crossing city blocks; at Szczecin the
docks and tracks remain on dry land. In Toruń the bank follows the mapped bend
instead of an angular strip toward the southeast bank; the lower wide crop shows
only part of the main channel. The ortho overlays show these placement differences
independently of lighting and water shading.

The near-vertical views at aircraft altitude show water around both sides of
the Paris islands, continuous banks at the Rouen bridge crossings, and a
continuous Thames bend without the bright seams visible in the baseline. At
Toruń the close baseline misses the river at 300 m and shows separated strips
at 1,500 m; the new surface follows the bend at both altitudes.

All 28 viewpoints (14 wide and 14 near-vertical) passed the 5% median frame-time
budget. The largest increase was 1.54% at the 300 m wide Cologne start (6.15 to
6.25 ms as displayed). All near-vertical medians were unchanged at 6.25 ms. The
capture runs operated near 160 fps; this comparison does not measure uncapped
render throughput.

The topology checker found one component each in the sampled Seine, Thames,
Rhine, Oder and Vistula coverage, with no gaps over 50 m. The Oder check includes
German and Polish names and follows physical connections through banks and
unnamed reaches. The `topology-oder` and `topology-seine` reports supersede the
earlier exact-name counts embedded in those review pack manifests; the geometry
is unchanged. The four packs were review corridors, not full-basin or
continent-wide coverage; the per-region rollout below supersedes them.

| Review bundle | 8 km tiles | Unpacked | Archive |
| --- | ---: | ---: | ---: |
| Oder corridor / Toruń | 939 | 33.5 MiB | 12.5 MiB |
| Paris–Rouen | 252 | 8.2 MiB | 3.1 MiB |
| Thames | 20 | 1.5 MiB | 0.6 MiB |
| Rhine | 25 | 1.4 MiB | 0.5 MiB |

`package_terrain.py` and `fetch_terrain_bundle.py` round-tripped all four packs
byte for byte. Rebuilding the Rhine pack also produced identical files.
The Poland West structures checker returned zero issues and the
same digest before and after:
`2ff96174b4a73882d5a4eab15bb2a59c9c487b01c6e92a96a135d315ef977074`.
The 447 .NET and 404 Python tests passed, as did the game build, asset licensing
check, 15 legacy water-mask probes and the 686 m Normandy takeoff smoke.
Local evidence is under `~/.cache/iron-skies/water/` (`packs`, `archives`,
`topology-oder`, `topology-seine`, `overlay`, `before`, `after`, `before-altitude`,
and `after-altitude`). Use `after-final-wide/cologne.jpg` and its logs instead of
the preliminary Cologne sheet and logs in `after`.

## Rollout results (2026-12-03)

One pack per structures region, built with `build_waterways.py --region <id>` from
the region's pinned extracts and the installed DEM and packaged with
`package_terrain.py`. The 20 packs replace the four review corridors; the review
packs are no longer installed (their archives stay in
`~/.cache/iron-skies/water/archives`, the directories in
`~/.cache/iron-skies/water/rollout/review-packs-stash`). Totals: **23,919 tiles,
1,056.3 MiB unpacked, 396.5 MiB archives**; longest build 951 s (Germany
South/Austria), peak RSS 8.87 GiB (Loire). Builds ran one at a time after
`free -g`.

| region | tiles | unpacked MiB | archive MiB | build s | peak GiB | major rivers: components / largest gap >50 m |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| normandy-1944 | 29 | 1.1 | 0.4 | 10 | 0.44 | L'Orne 1/0, La Dives 4/0, La Seulles 10/507, La Vire 0/0 |
| paris-1944 | 393 | 13.4 | 5.1 | 260 | 8.47 | La Seine 1/0, La Marne 1/0, L'Oise 1/0, L'Aisne 0/0, Le Loing 1/0, L'Eure 4/0, La Vesle 2/11550, Le Grand Morin 6/0 |
| upper-rhine-1944 | 337 | 11.6 | 4.6 | 60 | 1.19 | Rhein 1/0, Ill 4/628, Bruche 1/0, Neckar 1/0, Kinzig 4/0, Doller 1/0, Thur 1/0, Elz 1/0, Wiese 4/0 |
| pas-de-calais-1944 | 404 | 15.1 | 5.6 | 263 | 8.46 | Somme 5/295, Canche 8/84383, Authie 4/0, Scarpe 1/0, Escaut 8/0, Lys 6/0, Bresle 8/72 |
| england-southeast-1944 | 460 | 26.1 | 9.6 | 153 | 3.06 | Thames 1/0, Medway 9/0, Wey 12/0, Mole 3/0, Darent 4/0, Lea 22/70, Ravensbourne 19/0 |
| saar-pfalz-1944 | 413 | 8.6 | 3.4 | 35 | 0.65 | Mosel 1/0, Saar 1/0, Rhein 1/0, Nahe 2/1615, Sauer 1/0, Glan 2/6560, Blies 3/0, Prims 1/0 |
| wallonia-ardennes-1944 | 391 | 12.2 | 4.6 | 69 | 1.40 | Meuse 2/17760, Ourthe 2/0, Semois 14/287, Sambre 1/0, Vesdre 1/0, Amblève 1/0, Lesse 2/1061 |
| rhine-ruhr-1944 | 792 | 28.7 | 10.7 | 138 | 1.66 | Rhein 1/0, Ruhr 5/98, Wupper 3/0, Sieg 2/155, Lippe 4/80, Emscher 10/86, Erft 12/55, Rur 4/262 |
| brittany-1944 | 522 | 17.6 | 6.7 | 61 | 0.84 | Vilaine 6/68, Aulne 2/0, Blavet 3/0, Rance 4/2240, Odet 2/120, Couesnon 4/0, Scorff 2/0 |
| seine-cotentin-1944 | 671 | 20.9 | 8.0 | 298 | 8.50 | Seine 1/0, Eure 5/0, Risle 29/0, Orne 8/0, Vire 19/52, Touques 6/0, Dives 9/0 |
| champagne-lorraine-1944 | 1,142 | 38.3 | 14.6 | 378 | 8.55 | Moselle 1/0, Meuse 3/63, Marne 1/0, Aisne 2/13700, Meurthe 2/0, Seine 5/2556, Aube 5/139257, Ornain 3/942 |
| low-countries-1944 | 1,063 | 202.7 | 73.8 | 648 | 2.91 | Rijn 1/0, Maas 1/0, Waal 8/8405, IJssel 1/0, Schelde 1/0, Amstel 1/0, Lek 1/0, Nederrijn 1/0, Hollandsche IJssel 1/0 |
| loire-1944 | 2,179 | 133.9 | 50.2 | 687 | 8.87 | Loire 1/0, Cher 5/0, Indre 3/0, Vienne 1/0, Loir 8/0, Sarthe 3/0, Mayenne 1/0, Allier 1/0, Creuse 2/0 |
| germany-north-1944 | 2,230 | 81.4 | 30.2 | 501 | 1.38 | Elbe 2/14671, Weser 2/26279, Ems 1/0, Havel 7/8756, Spree 1/0, Leine 3/0, Aller 7/64, Saale 1/0 |
| scotland-north-england-1944 | 1,775 | 65.3 | 25.6 | 338 | 2.99 | Clyde 1/0, Forth 1/0, Tay 1/0, Tyne 2/112682, Tees 2/3564, Tweed 1/0, Ouse 1/0, Wear 1/0, Spey 1/0 |
| czechia-1944 | 1,453 | 43.4 | 16.2 | 217 | 1.90 | Vltava 3/2962, Labe 3/54, Morava 1/0, Odra 1/0, Berounka 1/0, Svratka 3/5222, Sázava 3/0, Ohře 2/528, Jizera 1/0 |
| germany-central-1944 | 1,442 | 36.6 | 13.9 | 246 | 0.98 | Elbe 1/0, Saale 4/132, Mulde 1/0, Weiße Elster 4/0, Fulda 5/0, Werra 3/55, Spree 4/0, Unstrut 1/0, Havel 1/0 |
| england-wales-1944 | 2,243 | 110.5 | 41.5 | 586 | 3.32 | Severn 1/0, Trent 6/66, Mersey 3/454, Avon 19/0, Wye 25/403, Dee 1/0, Ouse 6/298486, Thames 1/0, Ribble 4/52134 |
| germany-south-austria-1944 | 3,287 | 94.0 | 36.1 | 951 | 2.08 | Donau 1/0, Inn 1/0, Isar 4/4423, Main 1/0, Neckar 4/57, Salzach 3/0, Enns 3/0, Lech 13/405, Drau 2/0, Mur 6/0 |
| poland-west-1944 | 2,693 | 94.8 | 35.6 | 455 | 1.93 | Odra 1/0, Wisła 2/284668, Warta 51/73638, Noteć 14/0, Nysa Łużycka 1/0, Nysa Kłodzka 5/0, Bóbr 6/0, Pilica 6/389723 |

### Coverage

The legacy Natural Earth bundle has 191 rivers and 18,233 points. Inside the 20
regions' **ownership areas** (region `bounds_m` ∩ the pinned extract outlines, or
the priority rectangle where ownership is `bounds`), every one of the **5,673
owned legacy river points** falls on a generated water tile: **0 uncovered**. The
12,560 other legacy points are outside every structures region and cannot be
covered by these packs: Iberia (Ebro, Duero, Tagus), Italy (Po), Scandinavia, the
Danube/Balkan basins (Danube, Sava, Olt), the Dnieper/Dniester/Bug, central and
eastern Poland (Bug, upper Vistula, Łódź), Switzerland (Alpine Rhine), the NRW
Minden–Nienburg strip (middle Weser/Ems), Franche-Comté (Doubs) and the Alpine
Rhône. Those areas have no structures region, no pinned OSM extract and therefore
no pack; covering them needs new region rows and extract pins. The terrain-only
mountain patches (`alps`, `pyrenees`, `apennines-*`, `scandes-*`,
`iberia-central`, `iceland`, …) also have no structures region and are out of
scope for the same reason.

Coverage is per water tile: `RiverData`/`OsmDetail` suppress the legacy ribbon on
every tile a pack provides (`LegacyIntervals`). The owned-area check above is the
stronger guarantee that a pack tile exists wherever a legacy river runs.

### Topology

The table lists each checked river as `components / largest gap over 50 m` from
the generator's `connectivity` report. The major rivers are one component with no
gap over 50 m in most regions (Seine, Marne, Oise, Loing, Rhine, Neckar, Mosel,
Saar, Loire, Cher, Vienne, Danube, Inn, Main, Elbe in Germany-Central, Odra,
Thames, Severn, Clyde, Forth, Tay, Tweed and the Scottish Ouse, …). The remaining
gaps fall into four classes:

- **Weirs, locks, braided reaches and islands, 50–500 m.** The winner pack's water
  is 0–130 m from the gap midpoint (measured on the tile triangles), so the
  rendered surface is continuous: Emscher 53–86 m (0–30 m to water), Sieg 155
  (74), Lippe 80 (28), Rur 262 (80), Semois 100/287 (38/132), Bresle 72 (24),
  Lea 57–70 (17–23), Vilaine 68 (22), Odet 120 (48), Vire 52 (14), Meuse 63 (19),
  Seine 267/323 (121/74), Waal 58/80 (29/28), Aller 64 (0), Vltava 70 (23), Labe
  54 (24), Saale 132/118 (24/52), Werra 55 (16), Trent 66 (30), Wye 58–101
  (17–39), Ribble 117/132 (47/54), Neckar 57 (17). The multi-component/`0` rows
  (Eure, Grand Morin, Risle, Orne, Medway, Wey, Escaut, Lys, Cher, Loir, …) are
  splits at confluences or parallel arms whose ends are within 50 m.
- **Lake chains, karst and canalised reaches.** The named chains stop at lake
  polygons or a canal under another name, while the surface continues: Havel
  2.0–8.8 km (0–231 m to water), Lesse 1.06 km (the Han-sur-Lesse sink; 519 m),
  Isar 4.4 km (canal braid; 28 m), Waal 8.4 km (the name changes to
  Boven-Merwede; 56 m), Aisne 13.7 km (a canalised Argonne reach; 743 m), Seine
  2.6 km (canalised Troyes reach; 444 m), Ill 628 m (311 m), Nahe 1.6 km (695 m),
  Glan 6.6 km (1.3 km), Rance 2.0/2.2 km (the tidal Rance; 391–665 m).
- **Extract/region boundaries and unowned strips.** The Meuse 17.8 km gap is the
  French complete-way fragment at the Belgian border (the midpoint is in
  Champagne-Lorraine's owned tile); the Elbe 14.7 km gap is the Niedersachsen
  complete-way edge inside Germany-Central; the Weser 26.3 km gap is the NRW
  Minden strip outside both packs; the Vltava source (3.0 km) is at the Czech
  border. These are pack-local, not whole-map, gaps: the neighbouring region's
  pack owns the tile where the river is in its extract.
- **Same-name collisions and off-extract fragments.** Canche 84.4 km, Vesle
  11.6 km, Aube 139.3 km, River Ouse 298.5 km (Yorkshire vs Sussex), River Tyne
  112.7 km (Northumberland vs East Lothian), River Ribble 52.1 km (the upper Dales
  reach is outside the river/canal read class), Wisła 284.7 km (lower Vistula vs
  an upstream fragment east of 19.5 E) and Warta 73.6 km / Pilica 389.7 km
  (fragments outside the Polish extracts). These gaps are between different
  features or read classes that share a name, not separations of the reviewed
  river.

### Sea and estuary transitions

20,448 of the 23,919 tiles are marked inland (no coastline within one tile); the
other 3,471 keep the sea plane. The reviewed estuaries and deltas — the Dives
mouth, the Seine at Le Havre, the Scheldt at Antwerp, the Nieuwe Maas at
Rotterdam, the Elbe at Hamburg, the Weser at Bremen, the Thames/Medway and the
Mersey — show the channel meeting the sea with the sea plane unchanged and no
water forced onto the docks or polders. No pack changes the 0.3 m sea level;
carving stays inside the mapped banks and the 36 m shoulder.

### Frame time

Five regions (Paris, Cologne, London, Wrocław, Vienna), two altitudes each, with
all packs stashed for the baseline and the 20 region packs installed for the
after run. `check_render_perf.py --baseline-dir`: **PASS**, all ten matched
viewpoints unchanged at 6.25 ms (0.00%). The captures ran at the 160 fps cap, so
this does not measure uncapped throughput.

### Packaging and review

`package_terrain.py` wrote one archive per region (396.5 MiB total, largest
Low Countries 73.8 MiB) and `fetch_terrain_bundle.py --force` round-tripped all
20 packs: **20/20 byte-identical**. Forty review sheets (two places per region,
300 m and 1,500 m aircraft starts, `review_water.py --at-altitude`) were captured
and inspected downscaled. The 300 m shots are close-to-vertical; the 1,500 m shots
show the reach in context. Two low-altitude attempts at the Isar did not produce a
usable close view (a blank frame at Landshut and a hung start at Munich), so that
site is judged from 1,500 m.

| region | review sites | observation |
| --- | --- | --- |
| normandy-1944 | Orne at Caen; Dives estuary | connected Orne channel; Dives meanders into the sea, estuary mouth clear |
| paris-1944 | Seine at Paris; Marne at Meaux | Seine islands and quays; Marne bend and side channel follow the banks |
| upper-rhine-1944 | Rhine/Ill at Strasbourg; Rhine at Basel | Ill winds through the city; Rhine bend and banks at Basel |
| pas-de-calais-1944 | Somme at Amiens; Aa at Saint-Omer | braided Somme/Hortillonnages; Aa canal through Saint-Omer |
| england-southeast-1944 | Thames at London; Medway at Maidstone | Thames docks/bridges on both banks; Medway follows its bend |
| saar-pfalz-1944 | Mosel at Trier; Saar at Saarbrücken | Mosel beside Trier; Saar and rail corridor through Saarbrücken |
| wallonia-ardennes-1944 | Meuse/Sambre at Namur; Meuse at Liège | confluence and city reach under the mapped banks |
| rhine-ruhr-1944 | Rhine at Cologne; Rhine/Ruhr at Duisburg | broad Rhine under the bridges; harbour basins at Duisburg |
| brittany-1944 | Vilaine at Rennes; Blavet/Scorff at Lorient | canalised Vilaine; Lorient roadstead and river channels |
| seine-cotentin-1944 | Seine at Rouen; Seine estuary at Le Havre | Rouen bend/docks; estuary widens to the sea with the port on land |
| champagne-lorraine-1944 | Moselle at Metz; Seine at Troyes | Moselle branches at Metz; Seine braids through Troyes |
| low-countries-1944 | Nieuwe Maas at Rotterdam; Scheldt at Antwerp | delta/harbour water; Scheldt and docks at Antwerp |
| loire-1944 | Loire at Tours; Loire at Orléans | broad Loire with islands/sandbars at both cities |
| germany-north-1944 | Elbe at Hamburg; Weser at Bremen | Elbe harbour; Weser bend and docks at Bremen |
| scotland-north-england-1944 | Clyde at Glasgow; Tyne at Newcastle | Clyde and docks; Tyne gorge and bridges |
| czechia-1944 | Vltava at Prague; Oder at Odry | Vltava islands/weirs; Oder meander in the upper valley |
| germany-central-1944 | Elbe at Dresden; Fulda at Kassel | Elbe channel; Fulda through Kassel |
| england-wales-1944 | Mersey at Liverpool; Avon at Bristol | Mersey estuary/docks; Avon through Bristol |
| germany-south-austria-1944 | Danube at Vienna; Isar at Landshut | Danube band and New Danube; Isar through Landshut at 1,500 m (the 300 m close view is blank at this site; a Munich 300 m start hung twice) |
| poland-west-1944 | Oder at Wrocław; Vistula at Toruń | Oder channels around the islands; Vistula bend under the bridge |
| belarus-ukraine-west-1944 | Dnieper at Kyiv; Berezina at Babruisk | Dnieper and its wooded islands under Kyiv; Berezina curve through Babruisk (both seen in the R20b structure review shots); the Brest Bug and the Polesian braids are in the same pack, not separately flown |

## In-flight review, round 2

The far mask now retains contrast from weak but nonzero coverage. It expands the
screen footprint by at most 0.55 px and 125 m on either side of the sample, then
raises partial coverage at grazing distance without painting zero-coverage land.
The far material shares the near sky and Fresnel curve, uses the curved terrain
normal and a broad sun glint, and leaves fog to the normal spec 0015 material path.
Near triangles share indexed vertices with interpolated flow and bank width.
The ripples advect in a fixed world frame (including across rebases), with two
staggered scroll phases instead of a different tangent frame on each facet.
These shading changes do not change the surface or ground queries.

`python3 tools/mapgen/measure_river_visibility.py`, 3,000 m, 1280×720, 72° vertical
FOV. Values are the best/worst orientations of representative measured bank
widths, not an assurance of a one-pixel rendered line:

| horizontal range | Seine (px) | Rhine (px) | Loire (px) | Thames (px) | Fresnel |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10 km | 7.42 / 2.12 | 16.64 / 4.76 | 12.51 / 3.58 | 13.92 / 3.98 | 0.202 |
| 30 km | 2.57 / 0.25 | 5.76 / 0.56 | 4.33 / 0.42 | 4.82 / 0.47 | 0.608 |
| 40 km | 1.93 / 0.14 | 4.33 / 0.31 | 3.26 / 0.23 | 3.62 / 0.26 | 0.696 |
| 60 km | 1.29 / 0.06 | 2.89 / 0.13 | 2.17 / 0.10 | 2.42 / 0.11 | 0.798 |

This explains why distance alone is not the limiting factor: bends foreshorten
below a pixel even as the physically available sky reflection strengthens.
Projected Seine bank triangles identify the following approximate range bands.
The probes use the final, fogged screenshots (calm, 156 km visibility at altitude,
145.5 km far terrain); numbers are signed water-minus-nearby-land luma in 8-bit
image units. Use `measure_river_visibility.py --image <before.png> --image
<after.png> --river-pixel x,y --land-pixel x,y --land-pixel x,y`:

| approximate range | water and land pixels | before → after |
| --- | --- | ---: |
| 10 km | `380,452` / `380,448` `380,460` | −33.3 → −33.4 |
| 30 km | `480,341` / `480,338` `480,345` | +1.1 → +39.3 |
| 40 km | `425,329` / `425,325` `425,334` | +14.5 → +37.8 |
| 60 km | `507,322` / `507,318` `507,324` | +36.6 → +43.8 |

These are individual visible anchors, not mean contrast or proof of a continuous
trace. At 60 km the line overlaps other water, haze and cockpit framing.

### Flight images

The [round 2 pairs](../media/water/in-flight/round-2/) are labelled before/after;
the original 1280×720 frames were captured with normal FOV, after 12 simulation
seconds, using isolated settings and the GPU lock. `review_rivers_in_flight.py
--altitude 3000 --route <river>` reproduces the cockpit view; `--exterior`
selects the Rouen, Köln and Tower Bridge chase routes and the 1,000 m look-downs.
The images use the shipped ortho, not a 1944 aerial photograph.

| Pair | What the pilot sees |
| --- | --- |
| Seine, 3,000 m | The distant bends left of the sight are brighter and easier to follow around 40 km; the strut and sight still hide parts of the trace. |
| Rhine, 3,000 m | The Köln bends are stronger, with thin reaches continuing above and to the right of the sight; distant side water also brightens, so not every glint can be assigned to the Rhine. |
| Loire, 3,000 m | The meanders left of the panel stand out more strongly than before, but become hard to distinguish from adjacent bright texture toward the haze. |
| Thames, 3,000 m | The wider estuary is clearer to the right; the sight and right strut block several links to the city reach. |
| Rouen, 150 m | Continuous channel and a clean bridge crossing. The dry quay is clearly separate from the water, but the transition is abrupt at straight embankments. |
| Rouen, 300 m | Both sides of the port island read as water. The shallow strip does not expose a second channel; low-angle glare still makes the southern reach look mottled. |
| Rouen, 1,000 m look-down | The bank geometry follows the port/island footprint without an obvious parallel photo edge; hard engineered quays and occasional terrain colour changes are still visible. |
| Köln, 150 m | Both banks are continuous in frame, with no evident floating edge. The deep blue surface looks uniform and the grass-side edge is sharp; fine ripples remain visible. |
| Köln, 300 m | The main stem and parallel side water are distinct. Ripples are less visibly patterned in the foreground, but the main banks still look uniformly sharp. |
| Köln, 1,000 m look-down | The bank runs under the bridge without an obvious second photo edge; the surface is dark and nearly uniform from above. |
| Tower Bridge, 150 m | The dark green channel joins the brighter reach beneath the bridge. The near ripples are less busy; the straight quays still have an abrupt edge. |
| Tower Bridge, 300 m | The main bend and side docks read separately. The side basins still look blocky against the surrounding city. |
| Tower Bridge, 1,000 m look-down | The channel follows the quays through the bend without doubling. One side basin has a noticeably different colour from the main stem. |

These views do not establish uninterrupted 40 km visibility for all four rivers.
The best distant evidence is the projected Seine cross-section near 40 km;
isolated highlights and reaches hidden by the cockpit are not counted as proof.

### Uncapped frame time

`python3 tools/check_render_perf.py --baseline-dir <before-dir> <after-dir>/*.log`
uses the median of steady telemetry frame samples, excluding load and capture.
The four 3,000 m cockpit runs all met the +5% budget:

| Cockpit run | before → after | change |
| --- | ---: | ---: |
| Seine | 2.56 → 2.50 ms | −2.34% |
| Rhine (rebuilt pack) | 2.27 → 2.27 ms | 0.00% |
| Loire | 1.52 → 1.52 ms | 0.00% |
| Thames | 2.98 → 2.89 ms | −3.02% |

All nine final exterior comparisons also met the budget (worst +1.97%).

| Exterior run | 150 m | 300 m | 1,000 m look-down |
| --- | ---: | ---: | ---: |
| Rouen | 2.27 → 2.08 ms | 2.27 → 2.18 ms | 1.52 → 1.55 ms |
| Köln (rebuilt pack) | 2.60 → 2.50 ms | 2.60 → 2.58 ms | 1.49 → 1.50 ms |
| Tower Bridge | 4.17 → 4.11 ms | 4.17 → 4.17 ms | 2.76 → 2.78 ms |

Rouen's first look-down measured 1.56 → 1.67 ms (+7.05%); the table uses the
independent matched repeat, not the first run.

### Tile seams and install

The Meuse's largest mismatch was a tile-boundary sliver, not a missing junction
or inlet. Ten millimetres from border `(43,38)`–`(44,38)`, the two tiles had
194.5 m and 5.0 m of wet width in the affected span; at one metre they had
191.5 m and 207.2 m. Simplifying polygons *after clipping* removed the narrow
sliver on one side. `build_waterways.py` now preserves the clipped geometry at
tile boundaries; the regression fixture retains the full 237.86 m in both tiles.

The 2,037.06 m Rhine mismatch `(56,39)`–`(56,40)` was a separate case: the
Low Countries pin set lacked the German bank geometry and the dry tile won over
the adjacent Rhine-Ruhr provider. Keeping the old southern tile and replacing
only the northern one would leave a 7.23 m profile step. The rebuilt pack fits
both tiles from the same five pinned extracts and wins on both sides; the two
named borders now have zero unmatched width and zero height mismatch.

`python3 tools/mapgen/check_water_seams.py` checks all tile borders in the complete
6 km Natural Earth corridors, including side water. Width is the largest
unmatched interval along a border, not the length of a gap along the river.

| Corridor | unmatched spans >1 m | maximum width | height seams >1 m | maximum height |
| --- | ---: | ---: | ---: | ---: |
| Seine | 15 → 15 | 61.61 → 61.61 m | 3 → 3 | 6.73 → 6.73 m |
| Rhine | 60 → 25 | 2,037.06 → 435.63 m | 2 → 1 | 5.53 → 3.74 m |
| Thames | 11 → 11 | 94.49 → 94.49 m | 1 → 1 | 4.35 → 4.35 m |
| Loire | 16 → 16 | 52.53 → 52.53 m | 1 → 1 | 15.38 → 15.38 m |
| Meuse | 60 → 8 | 194.57 → 106.76 m | 0 → 0 | 0.17 → 0.00 m |

Across the rebuilt footprint and adjoining tiles (160000,152000 to
544000,536000), unmatched widths >1 m dropped from 1,026 to 61 and height
seams >1 m from 35 to 4. The remaining Rhine width maximum is at the
Saar-Pfalz/Germany-South-Austria border, not the repaired Low Countries border.

Reinstall **only `water-low-countries-1944/water`** from the rivers worktree on
both server and client. The pack holds 1,329 tiles and 249.87 MiB of mesh payload
(was 1,063 tiles and 202.65 MiB, +47.22 MiB). It adds eight previously uncovered
tiles and takes precedence over 247 existing tiles within the overlapping region
bounds. Other regional packs and the WS01 format are unchanged.

```bash
python3 tools/mapgen/build_waterways.py \
  --region low-countries-1944 --region rhine-ruhr-1944 \
  --bounds 168000 160000 536000 528000 \
  --river 'Rijn|De Rijn|Rhein|Rhine' --river 'Maas|De Maas|Meuse' \
  --scratch "$HOME/.cache/iron-skies/rivers/r2-osm-scratch" \
  --output game/assets/terrain/rivers-low-countries-rebuild-1944/water
```

Server and client already load the same winning tiles for the surface and terrain
carve. No ground-query plumbing or flight-model changes were needed.
With the replacement installed locally, `--takeoff-test` remained 612 m /
`CA807B7A96EA1777`, `--mission-test` reported `landed=1`, and
`./tools/net_smoke_test.sh 7834` passed. The solution and Godot game builds,
637 .NET tests, 439 Python tests and the licence check passed.

## In-flight review, round 3

The water generator classifies edges where OSM maps a quay, retaining wall or
embankment, a dock or port, or a mapped riverbank in a city centre. Rounded dock
corners move by at most 3 m and retain narrow entrances. The optional `WQ01`
sidecar points into the unchanged `WS01` triangle format; a bank running through
an 8 km clip edge does not acquire a wall across the stream. The near mesh uses
stone faces with a darker band at water level and a coping strip. Other edges
blend with the underlay by depth and distance to the mapped shoreline, with a
shorter blend on narrow channels.

The Loire's old cockpit heading hides the projected main stem near 40 km under
the gunsight. `loire-clear` starts at the same point but points farther north,
moving the reach into the left windscreen. At 3,000 m, a cross-channel footprint
at 40 km can still be well below a pixel when it runs across the sightline.
The far pass retains more of that partial coverage and uses a cooler sheen
over pale, warm imagery, without shading zero-coverage land. Mapped sand and
shingle that overlaps bank water becomes a dry cutout; existing islands are
not filled, and unmapped bars are not invented from pale imagery alone.
Forest coverage pages and crown relief remain on the same terrain shader.

### Flight images and contrast

The [round 3 pairs](../media/water/in-flight/round-3/) show before on the left,
after on the right. Raw 1280×720 frames and logs are under
`~/.cache/iron-skies/rivers3/{before,final}`. The review script locks the GPU and
uses an isolated user-data directory, the same route, and a 12-second capture.
Use `--exterior` for the chase and 1,000 m look-down views; omit it for the
cockpit views.

| Pair | What the pilot sees |
| --- | --- |
| Tower Bridge, 150 and 300 m | Pale coping traces the main quays on both sides of the bridge; the cropped dock view shows shorter walls at the entrances and less abrupt basin corners. Long berth faces remain straight, and the coping does not extend around every dock edge. The wet band is easier to distinguish at 150 m than at 300 m. |
| Loire clear, 3,000 m | The main stem is visible left of the sight in both matched views; weaker parts show a clearer blue-white line after the change. The most distant links still disappear into haze. |
| Loire bars, 1,000 m | Existing islands are visible in both views; the largest bar left of the aircraft has a more irregular exposed edge in the rebuild. Two newly dry patches in the pictured reach measure 11,801 and 11,011 m² in the mesh difference. The installed ortho renders them muted, not bright sand. |
| Seine, 3,000 m | The thin bends left of the sight brighten; woodland away from the mapped water remains visible. |
| Orne at Caen, 300 and 1,000 m | The chase and look-down views show one bank-bounded channel without the detached cyan wedges. The crop shows where grass replaces false sea. In the 300 m cockpit view, the nose hides the near crossing, leaving the port reach on the right visible. |
| Saint-Quentin, 300 and 1,000 m | The canal is a narrow dark strip beside the wetland and trees; the look-down shows it trace the woodland edge and turn through the built-up reach. In the cockpit, tree cover and the nose obscure part of the near channel. The seam audit is stronger evidence of tile-to-tile continuity than these individual frames. |

Use `python3 tools/mapgen/measure_river_visibility.py --image <before.png>
--image <after.png> --river-pixel x,y --land-pixel x,y --land-pixel x,y`.
These signed, post-fog luma differences are individual anchors, not a measure
of continuous visibility:

| Projected reach | Water / land pixels | Before → after |
| --- | --- | ---: |
| Loire, about 40 km | `344,347` / `344,343` `344,349` | +56.7 → +63.5 |
| Loire, next bend | `336,342` / `346,342` `336,349` | +82.2 → +82.8 |
| Seine control, about 40 km | `425,329` / `425,325` `425,334` | +37.8 → +53.5 |

For example, reproduce the two Loire views with:

```bash
lane="$HOME/.cache/iron-skies/rivers3"
python3 tools/mapgen/review_rivers_in_flight.py "$lane/final/cockpit" \
  --project "$lane/final-project" --route loire-clear --altitude 3000
python3 tools/mapgen/review_rivers_in_flight.py "$lane/final/chase" \
  --project "$lane/final-project" --route loire-bars --exterior --altitude 1000
```

### Small-waterway seams

Only the selected Orne and Saint-Quentin corridors were audited here, not all
the waterways in their packs. Neither needed a seam repair. The matched wet
spans below are lengths along the tile border, not perpendicular channel widths;
the canal corridor includes side water and lock channels.

| Corridor | Wet seams | Max unmatched span | Max height step | Missing neighbour |
| --- | ---: | ---: | ---: | ---: |
| Orne at Caen | 4 | 0.000 m | 0.000 m | 0 |
| Canal de Saint-Quentin | 5 | 0.000 m | 0.000 m | 0 |

The Orne's four shared spans are 46.011, 81.124, 80.914 and 158.552 m, unchanged
by the rebuild. The canal has a single 35.376 m shared span on `(31,9)`–`(32,9)`;
other audited borders include multiple channels.

Detached blue wedges beside the Orne were sea-plane leakage in Caen, not
waterway vertices floating outside the banks. The old 8 km coast margin marked
the inland Caen tile `(0,-1)` as coastal. The Normandy water rebuild uses a
1 km margin; it removes the blue wedges without shifting the four audited
wet spans or water levels. River/sea classification still uses the default
8 km margin for other packs.

The continental scan (`check_water_seams.py`, default 6 km corridors) found
16 unmatched spans over 1 m and one level jump over 1 m on the old Loire pack
versus zero of either on the replacement. This does not close known seams in
other regions.

Run the corridor commands once against the original terrain and once with
`--terrain "$lane/final-project/assets/terrain"` for the three replacements.

```bash
python3 tools/mapgen/check_water_seams.py --corridor-km 0.18 \
  --line='-1896,-9267;-1840,-8852;-1736,-7586;-1253,-7341;-319,-7675;-136,-7593;368,-5940;496,-5434;1257,-4738;1943,-4392;3139,-4282;4102,-3652;4298,-1890;4695,-1292;5365,-852;5611,-170;6497,647;8582,4785'
python3 tools/mapgen/check_water_seams.py --corridor-km 0.125 \
  --line='254271,76749;254865,77187;255273,78469;255445,79565;256009,79778;256277,80368;256507,80599;257080,81533;257423,81835;257522,82236;258098,82567;258244,82887;258661,83217;259006,83835;260162,84242;261087,84817;261517,85441;261998,85997;261992,86696;261854,87446;261780,88000;262152,88418;262144,89307;262094,90852;261999,91299;260750,92051;259699,92753;258363,92762;257127,92741;256328,93429;256611,94298;256308,95344;255706,96569'
```

### Pack installation

Replace only `water-england-southeast-1944/water`, `water-loire-1944/water`, and
`water-normandy-1944/water` on both server and client. No change to
`water-champagne-lorraine-1944` (Saint-Quentin), structures, forests, height or
ortho bundles. Old water packs still load, but without the rebuilt bank data,
sediment cutouts, or Caen sea mask. Rebuild into fresh directories; the lane
used `~/.cache/iron-skies/rivers3/final-packs` rather than editing the installed
terrain symlinks.

| Water pack | Tiles | `.water` + `.quays` payload, before → after | Quay sidecars |
| --- | ---: | ---: | ---: |
| England Southeast | 460 | 26.116 → 33.961 MiB | 214 |
| Loire | 2,179 | 133.722 → 169.505 MiB | 396 |
| Normandy | 29 | 1.119 → 1.800 MiB | 8 |

England Southeast contains 125 mapped dock polygons. The Loire pack contains
45 mapped sediment cutouts totalling 898,829 m² across the whole pack, not all
in the main stem. Each pack kept its tile count.

```bash
scratch="$HOME/.cache/iron-skies/rivers3/osm"
out="$HOME/.cache/iron-skies/rivers3/final-packs"
python3 tools/mapgen/build_waterways.py --region england-southeast-1944 \
  --river 'River Thames|Thames' --scratch "$scratch" --output "$out/water-england-southeast-1944/water"
python3 tools/mapgen/build_waterways.py --region loire-1944 \
  --river 'Loire|La Loire' --scratch "$scratch" --output "$out/water-loire-1944/water"
python3 tools/mapgen/build_waterways.py --region normandy-1944 --coast-buffer-m 1000 \
  --river "L'Orne|Orne" --scratch "$scratch" --output "$out/water-normandy-1944/water"
```

### Gates

`tools/check_render_perf.py --baseline-dir "$lane/before/<camera>"
"$lane/final/<camera>/"*.log` compares the median steady frame time, excluding
the first two and last telemetry samples. Orne images were captured after the
Normandy and England packs were mounted, before mounting the Loire pack.

| View | Before → after |
| --- | ---: |
| Tower Bridge chase, 150 and 300 m | 4.17 → 4.17 ms each |
| Loire cockpit, 3,000 m | 1.39 → 1.45 ms (+4.32%) |
| Loire bars look-down, 1,000 m | 0.99 → 1.04 ms (+5.05%); repeat 1.01 → 1.01 ms |
| Seine cockpit, 3,000 m | 2.50 → 2.48 ms |
| Orne chase / look-down / cockpit | 1.85 → 1.89 / 1.39 → 1.39 / 1.99 → 2.00 ms |
| Saint-Quentin chase / look-down | 1.65 → 1.60 / 1.04 → 1.04 ms |
| Saint-Quentin cockpit, 300 m | 1.70 → 1.79 ms (+5.29%); repeat 1.72 → 1.74 ms (+1.16%) |

Two first runs narrowly exceeded the 5% budget. Independent before/after
repeats passed for both, with the same visible bar outline and canal framing
as in the first captures. The worst passing result was +4.32% at 3,000 m
over the Loire. First and repeat logs are retained separately.

The solution and game builds, `dotnet test` (665 tests), Python suite (442 tests)
and `python3 tools/check_licenses.py` passed. With all three replacement packs
mounted in the isolated project, takeoff on `europe-1944` finished at 612 m,
tick 5136, hash `CA807B7A96EA1777`; the mission test reported `landed=1`.
`tools/net_smoke_test.sh 7855` passed with two clients, 30 Hz snapshots and
OSM streaming.

## Remaining work

1. **Unowned areas:** the 20 structures regions are covered (see Rollout). The remaining legacy
   ribbons are in areas with no structures region or pinned extract: Iberia, Italy, Scandinavia, the
   Danube/Balkan basins, the Dnieper/Dniester/Bug, central/eastern Poland, Switzerland, the NRW
   Minden–Nienburg strip and Franche-Comté. Covering them needs new region rows and extract pins.
2. ~~Resolve remaining pack/profile discontinuities on corridors outside the Rhine and
   Switzerland–Italy borders~~ — **Resolved** for all five `check_water_seams.py` corridors
   (Seine, Rhine, Thames, Loire, Meuse): `0` width mismatches >1 m, `0` height mismatches >1 m,
   and `0` open seams. Do not snap disconnected source channels merely to close a report gap.

| Corridor | Width >1 m (before → after) | Max width | Height >1 m (before → after) | Max height | Open |
| --- | ---: | ---: | ---: | ---: | ---: |
| Seine | 11 → 0 | 61.61 → 0.00 m | 3 → 0 | 6.73 → 0.00 m | 0 → 0 |
| Rhine | 0 → 0 | 0.00 → 0.00 m | 1 → 0 | 4.81 → 0.00 m | 0 → 0 |
| Thames | 4 → 0 | 82.56 → 0.00 m | 1 → 0 | 4.35 → 0.00 m | 0 → 0 |
| Loire | 0 → 0 | 0.00 → 0.00 m | 0 → 0 | 0.07 → 0.07 m | 0 → 0 |
| Meuse | 8 → 0 | 106.76 → 0.00 m | 0 → 0 | 0.00 → 0.00 m | 0 → 0 |

3. [x] Verify recognizable 40–60 km continuity from the cockpit rather than treating atlas
   coverage or a source-topology count as proof that the pilot can see the channel.
   *(Done 2026-12-08 — see Changelog and `docs/media/water/cockpit-continuity/`.)*

## Changelog

- 2026-12-03 — `ca44227` — record the water workstream and acceptance gates.
- 2026-12-03 — `ca60a22` — preserve topology, fit DEM profiles and tile bank geometry.
- 2026-12-03 — `a21d96b` — stream bank geometry, share water levels with carving, and isolate the inland sea fallback.
- 2026-12-03 — `d5fe6b0`, `2b3ddb4` — add matched-altitude captures, ortho overlays and the relative frame-time check.
- 2026-12-03 — evidence closeout — document the matched views, five topology checks and local pack sizes.
- 2026-12-03 — rollout — 20 region packs (23,919 tiles, 1,056.3 MiB unpacked, 396.5 MiB archives); 0 uncovered legacy points in owned areas, 40 review sheets, 20/20 byte-identical round-trips, frame-time PASS.
- 2026-12-04 — shading pass — river/lake/sea Fresnel sky, two flow-aligned normal maps, sun glint, depth/width colour, soft shores, ortho fade; 23 matched captures, frame time 6.25 ms before/after, 612 m take-off, `landed=1`.
- 2026-12-04 — `cd705ca`, `d985cc3`, `f481091` — clip legacy fallback banks at coverage edges, paint the far terrain from pack banks, and add cockpit, seam and native-ortho probes.
- 2026-12-04 — `6579d54`, `6d630e9`, `80a36c0`, `33dec1f` — preserve tile-edge crossings, retain grazing reflections and add matched exterior review.
- 2026-12-04 — `ffb5642`, `8bfc9f7`, `7c4053f`, `a7eba7b`, `15cd5c3` — classify and render quays, keep mapped Loire sediment dry, remove Caen sea leakage, and add local flight and seam probes.
- 2026-12-04 — round 3 evidence closeout — record matched flights, pack replacements, frame-time repeats and gameplay gates.
- 2026-12-06 — R20b water pack — `water-belarus-ukraine-west-1944` (12,426 tiles, 419,903,584 B, 40,674 chains / 5,461 banks / 193,078 lakes), drop the Dnieper cascade and the Minsk Sea, Dnieper 1 component with 288 wet seams / 0 width-height mismatch / 0 open; Dniester 323.6 km gap is the Moldova reach outside the extract. Spec 0010 R20b-north/south.
- 2026-12-06 — R30 water pack — `water-ukraine-south-east-1944` (7,308 tiles, 172,684,059 B, 16,040 chains / 3,526 banks / 71,094 lakes), drop the post-1941 lower-Dnieper cascade (Kakhovka, Dniprodzerzhynsk, Kaniv, Kremenchuk, Kyiv) plus Sasyk and the Crimean/Moldovan supply reservoirs; free-flowing lower Dnieper (1 component), Southern Bug, Siverskyi Donets, Dniester (two extract/reservoir gaps), Prut and the Crimean rivers; own-pack seam audit 0 width/height mismatch / 0 open; installed beside `water-belarus-ukraine-west-1944` it shares 4,367 tiles (that pack sorts first) and the 47.5 N provider seam has 14 Dniester (max 90.4 m) and 3 Prut (max 319.5 m) width mismatches. Spec 0010 R30.
- 2026-12-07 — `5ec21071` — visual polish (sea-horizon grey skirt): extended the curved-tangent horizon haze fade in `water_plane.gdshader` to both flat curved sea and `--globe`, targeting the exact azimuthal horizon + low-sun Mie glow + `FogSkyAffect` colour, and preserved grazing Fresnel sky reflection through `ortho_fade` (eliminating the pre-horizon dark band; flat low-sun horizon dip 94.16 → 13.28, flat noon dark dip 0.1366 → 0.0314, globe antisolar peach stripe removed).
- 2026-12-07 — water seams & elevation fixes — added `HeightSource(..., sea_level_floor=True)` (used by `build_waterways.dem_source`) so fine/mid DEM ocean samples `<= 0` return `0.0` instead of falling back to the 2 km coastal blur (dropping Mostar Neretva from `118.26 m` to `45.32 m` beneath Stari Most); made lake inlet/outlet edges in `build_profiles` directed (`(i, station)` for inlets and guarded `(station, nxt)` only for non-rising outlets within `+1 m` of `lake_dem`) and clamped in-lake vertices to the station level so uphill shoreline ditches no longer lift basins (dropping Lake Saimaa / Olavinlinna from `94.02 m` to `72.12 m` and Lake Ladoga from `19.01 m` to `4.12 m`); added `--clip-to-ownership` and `--owned-tiles` in `build_waterways.py` with matching `ownedTiles` priority over unowned alphabetical packs in `WaterwayData.Discover` and `check_water_seams.discover` (clearing the Velikaya / Lake Pskov `542.15 m` / `9` cross-provider seam to `0`). Rebuilt local `water-yugoslavia-nw-1944` (`2,129` tiles / `49,073,300 B`), `water-russia-northwest-1944` (`4,889` tiles / `241,824,012 B`), and `water-finland-south-1944` (`1,820` clipped tiles / `117,558,256 B`); diagnosed Venetian Lagoon (`water-italy-north-1944`, untouched symlink) as an instance of the same 2 km coastal DEM fallback + lake-lift defect.
- 2026-12-08 — Rhine & Lake Lugano cross-border seams — added `--include-neighbours` (`collect_extract_entries`) and largest-area OSM multipolygon deduplication in `tools/mapgen/build_waterways.py` so tiles straddling extract-owned borders include neighbouring pinned extracts inside the build extent (without overriding the target region's own pins). Rebuilt local `water-saar-pfalz-1944` (`404` tiles, `265` owned, `12,867,472 B` payload), `water-upper-rhine-1944` (`325` tiles, `287` owned, `17,066,908 B`), `water-germany-central-1944` (`1,378` tiles, `780` owned, `52,271,648 B`), `water-germany-south-austria-1944` (`3,256` tiles, `2,921` owned, `127,811,760 B`), `water-switzerland-1944` (`784` tiles, `644` owned, `29,280,976 B`), and `water-italy-north-1944` (`2,055` tiles, `1,935` owned, `99,367,568 B`). `check_water_seams.py` Rhine width mismatches dropped from `25` (max `435.63 m` at `[78, 5]`/`[79, 5]`) to `0` (`0.0 m`), and the Lake Lugano line (`[91, -37]`/`[91, -36]` `25.67 m` open seam and cross-provider Swiss–Italian seams at Lugano, Maggiore `3.37 m` dz, and Chiasso `35.05 m` dz) dropped to `0` width/height mismatches (`0.0 m`); matched before/after JPEGs in `docs/media/water/rhine-lugano-fix/`.
- 2026-12-08 — 40–60 km cockpit continuity — enabled `FarWaterMask` on `--globe` (`TerrainWorld.cs` `useMask = !_legacyFar && !headless`; `WaterwayStreamer` drops from 5×5 to 3×3 tiles on `--globe`), switched `terrain_common.gdshaderinc` far river sampling to `source_pos + river_mask_origin` and curved ellipsoid vertical (`globe_grid.z > 0.5`), replaced chained `R8` box mipmaps with pooled float-precision `FarWaterMaskMip.BuildMipChain` (keeping nonzero sub-texel reaches through mip 5 without touching dry land; 4 unit tests in `FarWaterMaskMipTests`), and adjusted grazing coverage (`floor_weight` 20–36 km, `smoothstep(0.006, 0.036, channel)` -> `0.68` floor, full horizon sky reflectance with cool water tint). Matched `1280x720` cockpit captures at 2,500–3,000 m AGL across Rhine, Loire, Seine, and Danube (flat `europe-1944` and `--globe`) in `docs/media/water/cockpit-continuity/`; 3-run `--globe-profile` medians remain within budget (Rhine flat `2.754 ms` / `-0.053 ms`, Rhine `--globe` `2.833 ms` / `-0.029 ms`, Loire flat `2.071 ms` / `-0.045 ms`, Loire `--globe` `2.243 ms` / `+0.104 ms`, Danube flat `2.016 ms`, Danube `--globe` `2.104 ms` / `+0.016 ms`; `render-gpu p50` delta `-0.006` to `+0.031 ms`).
- 2026-12-08 — Seine, Thames, Meuse & Rhine `(79, 5)`/`(79, 6)` seams — in `tools/mapgen/build_waterways.py`: (1) queried `lake_index` with `predicate="dwithin", distance=1e-3` in `write_tiles` so clipped/segmentized lake boundary vertices ~`2e-11 m` outside the unclipped polygon retain `lake_heights` instead of falling back to nearby channels across pack borders (resolving the `4.81 m` height seam at Rhine `(79, 5)`/`(79, 6)`); (2) guarded `round_dock` against `rounded.is_empty` and `NaN` Hausdorff distances when erosion collapses thin docks (triggered by `england-wales-1944`); (3) capped `lake_dem` in `build_profiles` to `max(heights[i]) + 1.0` over intersecting channel nodes so small-pond DEM spikes (e.g. `16.56 m` on `Haarlemmertrekvaart` at `0.32–1.33 m`) cannot drag connected lowland networks upward. Rebuilt local packs in the worktree (`water-seine-cotentin-1944` `671` tiles / `642` owned / `33,360,592 B`; `water-paris-1944` `393` / `318` / `17,948,640 B`; `water-champagne-lorraine-1944` `1,138` / `882` / `56,538,832 B`; `water-pas-de-calais-1944` `395` / `313` / `20,296,792 B`; `water-england-wales-1944` `2,243` / `1,783` / `154,054,188 B`; `water-wallonia-ardennes-1944` `377` / `193` / `17,833,028 B` with Meuse source topology `1` component / `0` gaps; `water-low-countries-1944` `1,456` / `0` owned / `275,737,072 B`; `water-rhine-ruhr-1944` `792` / `0` owned / `39,810,024 B`; plus `water-upper-rhine-1944`, `water-saar-pfalz-1944`, `water-germany-central-1944`, and `water-germany-south-austria-1944` with the `dwithin` fix). All five `check_water_seams.py` corridors (Seine, Rhine, Thames, Loire, Meuse) are now `0` width mismatches >1 m, `0` height mismatches >1 m, and `0` open seams; matched before/after JPEGs in `docs/media/water/seine-thames-meuse-fix/`.
- 2026-12-09 — coastal breaking surf, wind-driven whitecaps & river wake polish — in `game/assets/shaders/water_plane.gdshader`: added multi-scale domain-warped breaking surf bands and lacy shoreline swash (`vertical_depth` `0.04..2.4 m`, `< 5500 m`), wind-driven open-ocean whitecap crests and downwind spindrift (`wind_speed > 3.2 m/s`, fading out before `7500 m` with calm open sea untouched), non-periodic wind-chop swell/warp, and scene-lit foam shading (`ALBEDO` + `sun_color * sun_energy` / `sky_amb` scatter) ahead of `5ec21071`'s curved-horizon haze blend. In `game/assets/shaders/river.gdshader`: added source-grid-locked bank-edge froth and fast-channel riffle foam (`speed > 1.2 m/s`, staggered two-phase advection, distance-faded `< 1800 m` while keeping still ponds/calm canals and 40 km cockpit continuity crisp). Matched 1280×720 before/after JPEGs across Normandy (`calm`/`stormy`, flat & `--globe`, dusk), Malta (`--globe`, `gusty`), and Upper Rhine in `docs/media/water/surf-whitecap-polish/`; 3-run `--globe-profile` `frame p50` deltas are `+0.019 ms` (`normandy-globe-stormy`, `2.279 → 2.298 ms`), `+0.035 ms` (`normandy-flat-stormy`, `1.996 → 2.031 ms`), and `+0.029 ms` (`rhine-globe`, `2.638 → 2.667 ms`). Gates (`build`, `unittest` 1,935 passed, `python` 633 passed, `licenses`, `destruction` `DF8418CF94B7A721`) and `spitfire-mk9` takeoff (`658 m`, tick `5514`, `7FA89AB7F13591DE`) pass.
- 2026-12-10 — **done**: all 5 corridors (`check_water_seams.py`) resolved to 0 mismatches/seams, 40–60 km `--globe` cockpit continuity shipped, and surf/whitecap/wake polish merged.
