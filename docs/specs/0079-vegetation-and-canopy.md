# 0079 — Trees, hedges and continuous forest canopy

**Status:** proposed
**Updated:** 2026-12-23
**Area:** vegetation, rendering, tools, art

> **Related:** [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P4,
> [spec 0017](0017-vegetation-forests.md), [spec 0044](0044-ground-photorealism-milestone-b1.md),
> [spec 0049](0049-southern-england-satellite-fused-forests.md). Needs specs 0075 and 0076.

## Goal

Woods read as one rough, deep surface and single trees as real species. No bright green balls and no
visible dither pattern.

## Current state

- Six species (beech, oak, spruce, pine, fir, birch) plus a poplar card in `ForestAssets.cs`. All crowns are lit like spheres, so leaves and gaps do not show.
- Near meshes change to flat cards at 380 to 520 m and to the far canopy at 1,800 to 2,000 m, with
  dithered transitions.
- `ForestStreamer` uses pooled buffers and has strict memory and garbage-collection limits (spec 0033).
- Season colours, wind, snow and wetness already exist as shader inputs.

## Requirements and constraints

- At most +0.5 ms GPU (`High`) over Kent and in the Ardennes; streaming stays without allocation.
- Forest outlines, density and obstacle data do not change.
- Own art or CC0/CC BY sources only; package growth at most 40 MiB.

## Design

- **Species (11):** oak, beech, birch, ash, elm, lime, poplar, Scots pine, spruce, fir, orchard apple. Each
  has three crown shapes. Elm matters: it was common in 1940s England and has almost disappeared.
- **Leaf light:** normals from leaf clusters, light passing through leaves, self-shadow from baked
  crown depth.
- **Middle distance:** cards captured from many directions with depth and normal, so they turn and
  shade correctly and cut into each other.
- **Canopy surface:** from about 1.5 km a height surface built from crown data with matching colour,
  gaps and edge trees. It replaces separate far cards inside woods.
- **Hedges:** continuous strips with gaps, gates and single trees, driven by the field edges of
  spec 0077.

## Plan

1. [ ] Bake tool for direction cards (colour, normal, depth, light passage) with a fixed test tree.
2. [ ] New card shader; compare rotation and lighting with the full mesh at 500 m.
3. [ ] Oak, beech, elm and spruce with three crown shapes each; review close-up and from 300 m.
4. [ ] Remaining species and regional mix tables (England, Normandy, Rhineland, Alps).
5. [ ] Canopy surface with edge trees; remove far cards inside woods.
6. [ ] Transitions without visible dither, checked in frame dumps at 60 fps.
7. [ ] Hedges and orchards from field edges.
8. [ ] Seasons: spring leaf, summer, autumn colours per species, winter branches, snow load.
9. [ ] Tree shadows from the new shapes; check cost in the shadow pass.

## Acceptance and verification

- Views "Kent fields", "Normandy bocage" and "Tyrol valley" win the review.
- Mean difference between mesh and card at the change distance at most 3 % luminance.
- `tools/mapgen/review_lod_transitions.py`, `review_forests_from_altitude.py`.
- `tools/pacing_bench.sh`: no new garbage-collection peaks; full `tools/run_gates.sh`.

## Risks and decisions

- Direction cards need more texture memory. Limit: 96 MiB for all species, compressed.
- Many small gaps cause shimmer. Card detail must fade by pixel size, as in the cloud shader.

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
