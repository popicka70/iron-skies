---
updated: 2026-12-13
covers:
  - "tools/mapgen/**"
  - "theatres/**"
  - "tools/blender/build_*landmark*.py"
  - "tools/check_structures.py"
  - "game/assets/landmarks/**"
  - "docs/structures-playbook.md"
related_adrs:
  - "0011"
  - "0013"
  - "0015"
  - "0016"
related_specs:
  - "0009"
  - "0010"
  - "0022"
  - "0025"
---

# World Structures & Historical Landmarks

Compact L2 operational guide for continental OSM structures (`0009`/`0010`) and hero landmarks. **Always read [`docs/structures-playbook.md`](../structures-playbook.md) before editing recipes.**

## Non-Negotiable Invariants

- **Follow `structures-playbook.md`:** Never invent ad-hoc building filters, palette hashes, or landmark export conventions; follow the documented archetype/material pipeline.
- **Generated structure/forest bundles stay out of git:** `game/assets/terrain/*-1944/{structures,forests,osm}` are local-only build outputs (ADR-0013), verified byte-reproducibly via `check_structures.py --digest`.
- **Landmark material discipline:** Export consolidated landmark GLBs (`<= 2` surfaces, colour-only PBR textures sized safely, single material family shared cleanly with runtime prewarming per spec 0029) and never commit `reference-photos/` or CC BY labels on original art (ADR-0015).
- **Respect host RAM limits (`<= 16–24 GiB`):** Run at most two `build_structures.py --workers 2` processes concurrently, and at most one `check_structures.py --registry` process (`~21 GB` RSS); offload heavy region builds to `pop9` when appropriate.

## Owner Feedback & Lessons Learned

- **Regional authenticity & polish:** Owner explicitly prioritizes iconic European/North African landmarks matching real architecture (e.g., Prague Castle, Slovakian landmarks, Egyptian pyramids rendered as stepped/true pyramids rather than generic box buildings).
- **Use capable spatial models for flagship landmarks:** Assign flagship landmark geometry/proportion passes to Claude or `grog3d` multi-angle evaluation when available; verify every landmark visually against cropped reference images before merging.
- **Destruction parity (spec 0022):** Buildings stream cleanly in 2 km cells / 8 km L2 blocks with CW `cull_back` winding and integrate with `StructureObstacleField` and `DestructionNetProtocol`.
- **No riverborne OSM buildings (`StructureStreamer.cs`, `WaterwayData.cs`, `era/england.toml`):** `StructureStreamer.Decode()` skips generic instanced/baked buildings whose centre lies inside an installed `WaterwayData` (`WS01`) polygon (`WaterwayData.Tile.ContainsPoint`), while `england.toml` adds pre-`[keep]` `[drop]` tags for ships/houseboats/floating piers (`building=ship|houseboat|bridge`, `man_made=pier`, `floating=yes`), keeping authored landmarks and bridge decks intact.

## Key Entry Points

- Full L3 playbook & recipes: [`docs/structures-playbook.md`](../structures-playbook.md)
- Pipeline scripts: `tools/mapgen/build_structures.py`, `tools/mapgen/landmarks.py`, `tools/check_structures.py`
- Region specs: `theatres/<id>/structures.toml`, `theatres/structures-regions.toml`

## Verification

- `python3 -m unittest discover -s tests/python`
- `python3 tools/check_structures.py --digest <bundle>/manifest.json`
- `python3 tools/check_licenses.py` and in-game flyover verification around `start_locations_landmarks.json`.
