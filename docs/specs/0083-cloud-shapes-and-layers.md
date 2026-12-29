# 0083 — Cloud shapes for every type and real layers

**Status:** implemented, vote and naming test open (underside relief & noon contrast extended in [0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md))
**Updated:** 2026-12-29
**Area:** rendering, atmosphere

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) step W2 and its stop rule,
> [spec 0082](0082-weather-data-and-shared-cloud-field.md) (needed first),
> [spec 0028](0028-volumetric-3d-clouds.md),
> [Nubis Evolved](https://www.guerrilla-games.com/read/nubis-evolved) (reference for methods).

## Goal

Each of the 18 cloud types can be named from the picture, from below, beside, inside and above. Layers
are separate, with clear air between them.

## Current state

See Results. Before this spec, tall clouds were extruded columns with cone-shaped noise, stratus tops
were blank, cirrus was one flat sheet and white specks sat on cloud edges.

## Requirements and constraints

- Clouds with shadow map: at most 3.0 ms (`High`) and 4.0 ms (`Ultra`) in the worst weather view at
  3608×2030; 0 ms under a clear sky.
- No shimmer, no dark outlines, no hard slabs (owner feedback in the weather wiki).
- Rivers, craters, smoke and shadows stay hidden behind clouds (spec 0058 include).
- `Low` runs the same system with fewer steps, so the old billboard clouds can go.

## Design

- **Shape from volume:** the 250 m map gives base, top, type and cover per column. The outline changes
  with height through a profile per type and 3D noise, instead of extruding a 2D mask.
- **Shape families:** sheets (stratus, nimbostratus, altostratus), cells (stratocumulus, altocumulus,
  cirrocumulus), heaps (cumulus to cumulonimbus), waves (lenticularis), fibres (cirrus, anvil, virga).
  A family is one small function; a type is only data for it.
- **Heaps** grow from a flat base with several rising domes, sharp rounded tops and soft dissolving
  edges. Old cells lose their base first.
- **Storms** use the cell list: tower, overshooting top, anvil in the high-level wind, dark rain base.
- **High cloud** becomes a thin volume with fibres bent by the wind change with height.
- **Ray steps** skip clear air using the column map and place samples only inside layers. This is what
  makes six layers affordable.

## Plan

1. [x] White specks: gone. The coarse search looked for a smooth cloud and began the fine steps behind the
   knobs of the real one; the pieces it missed were the specks, and they also drew contour lines.
2. [x] Cloud test scene: `--cloud-type <id>[:cover]`.
3. [x] Compositor effect split: `.Uniforms.cs`, `.Shadows.cs`; the main file fell from 1,285 to 1,088 lines.
4. [x] Heap family from distances in metres to the rim of the map (results below).
5. [ ] Step skipping per layer. Not needed for the time limit so far; up to six layers not measured.
6. [x] Cumulus types: fair-weather, streets, broken, towering.
7. [x] Sheets with texture on top. [ ] Fog that follows valleys and terrain height.
8. [x] Stratocumulus, altocumulus, cirrocumulus. [ ] Direction of stratocumulus rolls.
9. [x] Cumulonimbus with and without anvil, as cells and as a layer. [ ] Overshooting top, fibrous anvil edge.
10. [x] Cirrus fibres bent by eddies, cirrostratus, lenses of finite length. [ ] Cirrus as a volume; scud.
11. [ ] Edges at terrain and aircraft: nothing new seen in the review views, not tested on purpose.
12. [ ] `Low` and `Medium` settings; remove `Cloudscape.cs` billboards and `--legacy-clouds`.

## Results

- One function `vc_sample_matter` gives extinction, distance to the top and to the base in metres. Heaps:
  the map gives the outline, the height profile and noise of 1.3 km, 640 m, 320 m and finer move the
  surface. Sheets: the noise lifts the top and opens seams between the elements.
- `HeapReach` (1.8) and the cubic dome are shared by the model and the shader, so an AI pilot loses sight
  behind the cloud that is drawn. The hashes in `CloudFieldModelTests` and `WeatherNetProtocol.Version`
  (3) changed with them. A mature storm is drawn up to 16 % narrower half way up than the model has it.
- The noise hash is made of integers now. The old one from `sin()` drew rows of equal knobs.
- Cost at 3608×2030 over London, whole frame, GPU median: storm 7.82 ms `High` and 15.90 ms `Ultra`
  (before: 7.83 and 16.06), with specs 0083 and 0084 together. Clear sky 6.88 and 14.27 ms.
- Views: `build/review/before75-ultra` and `after84-ultra`; one picture per type with `--cloud-type`.

## Acceptance and verification

- Naming test: from one unlabelled picture per type the owner names at least 15 of 18.
- No tall cloud whose outline is the same at 20 % and 80 % of its height (automatic check on the test
  scene).
- Frame dumps at 60 fps through 20 s of straight flight and a fast roll: shimmer value not above today's.
- Clear air between two layers: extinction 0 in the model and no visible haze in the picture.
- `gpu_attribution.sh` clear and storm; `run_gates.sh`; captures in `--globe` mode after clearing the
  imported cloud shaders (see weather wiki).

## Risks and decisions

- More layers may exceed `High`. Fallback: the two layers nearest to the view keep full steps, others
  get half.
- If near clouds still look poor inside 2 km, the ADR stop rule leads to a voxel volume there.

## Remaining work

- Owner: naming test and blind vote. The command is in spec 0084 (and [spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md)).
- Open points of the plan: 5, 7 (valley fog, with spec 0086), 8 (rolls), 9, 10, 11, 12.
- Plain stratocumulus undersides and low noon heap contrast are now addressed in [spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md) (PR #208; `stratocumulus-broken` sky `grad` `2.66–2.79×`, `repeat` diff `0.0002 / 255`).
- Shimmer in a fast roll was not measured; straight-flight and `repeat` captures have no jumps.

## Changelog

- 2026-12-23 — Proposed.
- 2026-12-24 — Shapes, test scene, noise and search for the surface rewritten.
- 2026-12-29 — Underside billow relief, thickness pockets, and noon lobe contrast implemented in [spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md) (PR #208).
