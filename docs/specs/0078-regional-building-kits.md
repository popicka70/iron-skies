# 0078 — Regional building kits

**Status:** proposed
**Updated:** 2026-12-23
**Area:** structures, art, rendering, tools

> **Related:** [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P3,
> [ADR-0011](../adr/0011-world-structures.md), [structures playbook](../structures-playbook.md),
> [spec 0010](0010-europe-structures.md), [spec 0022](0022-destructible-buildings.md).
> Starts only after the exit rule of [spec 0077](0077-composed-ground.md) is passed.

## Goal

London and Caen are recognisable by their ordinary houses, not only by landmarks: correct roof shapes,
chimneys, party walls, window depth and material colours.

## Current state

- `StructureKit.cs` builds shared house shapes. Facades are drawn by formula in
  `structure_common.gdshaderinc` (558 lines).
- Ordinary houses have no chimneys. Windows are painted on without depth. Large buildings have one
  plain roof. Red and cream walls are too saturated from the air.
- Outlines, heights and use come from the map data; destruction works per building.

## Requirements and constraints

- Instanced drawing, present visibility ranges and pools stay. London at 500 m may cost at most +0.6 ms
  GPU (`High`) and no additional main-thread time.
- Destruction, obstacles and network state must not change: same outline and height per building.
- Own models are "all rights reserved" (ADR-0015). Photographs are references only.
- Package growth at most 60 MiB for both cities, reported per commit.

## Design

- **Kit** = roof shapes, wall sections, chimneys, dormers, shopfronts and material set, described in a
  data file per region. A building picks parts from outline, height, use, block position and seed.
- **Windows** use a small depth trick in the shader (frame, recess, glass, curtain or dark room) and
  reflect the sky from spec 0076. No extra triangles from the air.
- **Rows:** neighbours that share a wall form one terrace with party walls and a common roof line.
- **Large sheds** get north-light or multi-span roofs with gutters and vents.

| City | First types |
| --- | --- |
| London | Victorian terrace, Georgian row, 1930s semi, mansion block, corner shop, warehouse, factory shed |
| Caen | limestone town house, half-timbered house, row with slate roof, farmhouse, workshop, station area |

## Plan

1. [ ] Survey: list outline and height classes in both cities, and which ten types cover most roofs.
   Collect licensed photographs per type.
2. [ ] Kit data format, part picker with tests (same seed, same house), fallback to the present kit.
3. [ ] Roofs and chimneys for terrace, semi and town house, three detail levels.
4. [ ] Terrace joining: party walls, common roof line, end houses.
5. [ ] Window and shopfront shader; measured cost before and after.
6. [ ] Wall and roof materials with colours measured from photographs, soot and age variation.
7. [ ] London set complete, reviewed at 150, 500 and 4,000 m.
8. [ ] Caen set complete, same review.
9. [ ] Large sheds, docks and railway buildings.
10. [ ] Damage states: broken roof, open walls and rubble for the new parts.
11. [ ] Update the playbook so further regions are a data and art task, not a code task.

## Acceptance and verification

- Views "London chase", "London suburb", "London at 4,000 m" and "Caen cockpit" win the review.
- Among 50 neighbouring houses at 150 m, no more than three look identical.
- `check_structures.py`, `tools/net_destruction_test.sh`, `--globe-profile` London, full
  `tools/run_gates.sh`.

## Risks and decisions

- Outlines from today's map include post-war houses. The era filter in `tools/mapgen/era` stays the
  place to remove them.
- Unique models per building are rejected: too much memory and no gain from the air.

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
