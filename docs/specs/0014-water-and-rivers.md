# 0014 — Water and rivers

**Status:** in progress — tooling and runtime merged; regional rollout in progress

**Updated:** 2026-12-03  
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
5. [ ] Roll out one water pack per structures region and retire the four review-only corridors.
6. [ ] Retire the legacy ribbons once every region is covered (keep them only as the missing-pack fallback).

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
  server. Install the same packs on all of them. Packs are generated from one
  shared `EPSG:32630` frame, one DEM and shared pinned extracts, so a duplicated
  tile is expected to be identical; the runtime never blends two packs inside a
  tile.
- **Coverage is per water tile.** `RiverData`/`OsmDetail` suppress the legacy
  Natural Earth ribbons only on tiles a pack provides (`LegacyIntervals`). A
  region is therefore "covered" where its generated tiles exist; a stretch with
  no mapped `waterway=river|canal` or water area still shows the legacy ribbon.
  The rollout reports any such stretch per region instead of inventing water.
- Generated packs are local (ADR-0013): archives under
  `~/.cache/iron-skies/water/archives`, never committed.


## Acceptance and verification

- Run `python3 tools/mapgen/review_water.py <output> --at-altitude` before and after
  installing the runtime and packs. It captures the same 300 m and 1,500 m aircraft
  starts at Paris, Rouen, London, Cologne, Wrocław, Szczecin and Toruń. Omitting
  `--at-altitude` adds the wide top-camera view (700 m above the aircraft).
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
  --river 'La Seine|Seine' --output game/assets/terrain/water-seine-1944/water`.
  The generator verifies the structures lock's PBF hashes. `--river` accepts
  OSM name aliases separated by `|`; `--topology-only` checks connectivity without
  writing meshes. `--bounds` selects review windows on the 8 km grid; separated
  windows are not a full-river topology gate.
- Archive locally with `python3 tools/package_terrain.py --bundle water-seine-1944
  --out "$HOME/.cache/iron-skies/water/archives"`. Install with
  `tools/fetch_terrain_bundle.py --bundle water-seine-1944 --manifest <manifest>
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
is unchanged. The four packs are not full-basin or continent-wide coverage.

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

## Remaining work

1. **Rollout (owner priority):** build, review and install water packs for every theatre region so no
   area falls back to the legacy Natural Earth ribbons; review source gaps and sea transitions per region
   before cutting a pack; report a topology check for each major river basin (Loire, Seine, Somme, Meuse,
   Rhine, Elbe, Weser, Ems, Oder, Vistula, Danube, Po, Rhône, Thames, Severn, Trent, Tagus/Ebro/Douro …).
2. Retire the legacy ribbons once coverage is complete (keep them only as the fallback for missing packs).

## Changelog

- 2026-12-03 — `ca44227` — record the water workstream and acceptance gates.
- 2026-12-03 — `ca60a22` — preserve topology, fit DEM profiles and tile bank geometry.
- 2026-12-03 — `a21d96b` — stream bank geometry, share water levels with carving, and isolate the inland sea fallback.
- 2026-12-03 — `d5fe6b0`, `2b3ddb4` — add matched-altitude captures, ortho overlays and the relative frame-time check.
- 2026-12-03 — evidence closeout — document the matched views, five topology checks and local pack sizes.
