---
name: structures-region
description: Build, extend or debug Iron Skies world structures (buildings, roads, railways, bridges, dams, landmarks) for a region of the Europe theatre. Use when adding a region to spec 0010, writing era rules or palettes, changing classification, the roof kit, the network or the structure shaders, or when buildings/roads look wrong or missing in game.
---

# World structures for a region

Follow [`docs/structures-playbook.md`](../../../docs/structures-playbook.md) exactly; it
is the single source of how structures are built. Do not invent a new approach — if the
playbook does not cover a case, extend the playbook in the same change.

Work queue and status: [`docs/specs/0010-europe-structures.md`](../../../docs/specs/0010-europe-structures.md)
(regions table, sub-tasks P1–P12, C1–C4). Reference implementation:
[`docs/specs/0009-world-structures-normandy.md`](../../../docs/specs/0009-world-structures-normandy.md).

## Loop

1. Pick the first unticked sub-task or region column in spec 0010; branch
   `feature/0010-<short>`; mark it `[~]`.
2. Data first: era rules (`tools/mapgen/era/`), palette (`game/assets/structures/palettes/`),
   region config. Values from playbook §5–§6; keep key structure identical.
3. Code changes start with a unit test in `tests/python/test_structures.py`.
4. Build → `tools/check_structures.py` 0 issues → unit tests → in-game standard poses
   (playbook §4.6) → telemetry gate (§4.7).
5. Record numbers in the spec row, commit JPEGs to `docs/media/structures/`, changelog
   line, push, open a pull request, merge it when green, watch CI.

## Never

- Commit generated bundles (`game/assets/terrain/**/structures/`).
- Reorder enums or change the binary format without bumping `FORMAT_VERSION` in both
  `structures_common.py` and `StructureCell.cs`.
- Write cells owned by another region, or renumber IDs.
- Leave debug lifts/logs in (`grep -n DEBUG game/scripts`).
