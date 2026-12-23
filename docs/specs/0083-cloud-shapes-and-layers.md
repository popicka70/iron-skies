# 0083 — Cloud shapes for every type and real layers

**Status:** proposed
**Updated:** 2026-12-23
**Area:** rendering, atmosphere

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) step W2 and its stop rule,
> [spec 0082](0082-weather-data-and-shared-cloud-field.md) (needed first),
> [spec 0028](0028-volumetric-3d-clouds.md),
> [Nubis Evolved](https://www.guerrilla-games.com/read/nubis-evolved) (reference for methods).

## Goal

Each of the 18 cloud types can be named from the picture, from below, beside, inside and above. Layers
are separate, with clear air between them.

## Current state

Views in ADR-0041 show:

- Fixed in spec 0082: tall clouds were torn vertical columns. They now have round tops from the shared
  cloud maps. Cauliflower detail, cirrus streaks and light on shaded sides are still plain.
- White specks at cloud edges seen from 2,500 m over Caen. Cause unknown: the 2×2 checkerboard, the
  history filter and the detail noise are candidates.
- Fog and stratus tops are blank white; the thunderstorm base is a flat grey plate with a bright slit
  at the horizon.
- One density file (428 lines) handles low and middle clouds; cirrus is one flat sheet.
- Clouds cost 2.5 ms (`High`) and 2.6 ms (`Ultra`) in the London storm at 3608×2030.
- `VolumetricCloudsCompositorEffect.cs` (1,390 lines) may not grow.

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

1. [ ] Find the cause of the white specks with `--cloud-checker 1`, history off and detail off. Fix it
   on today's code if possible.
2. [ ] Cloud test scene: `--cloud-type <id>` fills the sky with one type at a set cover, for captures
   from below, side, inside and above.
3. [ ] Split the compositor effect into resources, passes and uniforms without a change in the picture.
4. [ ] **Prototype:** heap family with the column map; compare shape and cost with today.
5. [ ] Step skipping per layer; check up to six layers.
6. [ ] Cumulus types: fair-weather, streets, broken, towering.
7. [ ] Sheet types with visible texture on top, and fog that follows valleys and terrain height.
8. [ ] Cell types: stratocumulus sheet and rolls, altocumulus field, cirrocumulus.
9. [ ] Cumulonimbus with and without anvil from the cell list.
10. [ ] Cirrus, cirrostratus and lenticularis; scud below rain cloud.
11. [ ] Edges at terrain and aircraft: no halo around wings, mountains reach into the cloud.
12. [ ] `Low` and `Medium` settings; remove `Cloudscape.cs` billboards and `--legacy-clouds`.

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

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
