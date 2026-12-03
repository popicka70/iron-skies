"""Validate a world-structures bundle (spec 0009, ADR-0011).

Checks the manifest schema and version, decodes every cell, and enforces:

* the cell file exists, decodes, matches its manifest entry (x, y, counts, bytes);
* every record lies inside its cell (±150 m slack: parts of a large building stay in its centroid cell);
* record IDs are unique across the bundle;
* archetype/roof enums are in range; sizes and heights are plausible;
* per-cell caps (records, meshes, compressed bytes) hold;
* the L2 block cells pass the same checks with their own caps;
* extruded meshes reference valid vertices;
* ``landmarks.json`` (when present) has valid ids, keys, kinds, rings and cells.

Usage:
    python3 tools/check_structures.py game/assets/terrain/normandy-1944/structures/manifest.json
    # reproducibility: aggregate SHA-256 of manifest + cells + blocks (and per-file list)
    python3 tools/check_structures.py <manifest> --digest [--digest-list out.sha256]

Exit status 0 when there are no issues.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "mapgen"))
from landmarks import LANDMARK_KINDS, LANDMARK_VERSION  # noqa: E402
from structures_common import (  # noqa: E402
    ARCHETYPES, BRIDGES, FORMAT_VERSION, LINE_KINDS, ROOFS, decode_cell_full,
    load_registry,
)

MAX_RECORDS_PER_CELL = 12_000
MAX_MESHES_PER_CELL = 1_500
MAX_CELL_BYTES = 512 * 1024
MAX_BLOCK_MESHES = 8_000
MAX_BLOCK_BYTES = 1024 * 1024
LINE_SLACK_M = 650.0   # ≤600 m chunks are assigned by their midpoint
EDGE_SLACK_M = 150.0   # multi-box parts of large buildings stay with the centroid cell
REQUIRED = ("version", "crs", "origin", "cellSizeMeters", "archetypes", "roofs",
            "attribution", "cells", "counts")
LANDMARK_REQUIRED = ("key", "id", "name", "kind", "style", "height_m",
                     "replace_generic", "ring", "centre", "cell")


def landmark_issues(manifest_path: Path, size: float,
                    max_issues: int = 50) -> list[str]:
    """Validate ``landmarks.json`` when the bundle has one (spec 0009 step 13a)."""
    path = manifest_path.parent / "landmarks.json"
    if not path.exists():
        return []
    issues: list[str] = []

    def issue(text: str) -> None:
        if len(issues) < max_issues:
            issues.append(f"landmarks: {text}")

    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        return [f"landmarks: cannot read {path.name}: {error}"]
    if not isinstance(data, dict):
        return [f"landmarks: {path.name} top level is not an object"]
    if data.get("version") != LANDMARK_VERSION:
        issue(f"version {data.get('version')!r} != {LANDMARK_VERSION}")
    entries = data.get("landmarks")
    if not isinstance(entries, list):
        issue("'landmarks' is not a list")
        return issues

    from shapely.geometry import Polygon

    ids: set[str] = set()
    keys: set[int] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            issue(f"entry {index} is not an object")
            continue
        slug = entry.get("id")
        label = f"landmark {slug!r}"
        missing = [key for key in LANDMARK_REQUIRED if key not in entry]
        if missing:
            issue(f"{label}: missing {', '.join(missing)}")
            continue
        if not isinstance(slug, str) or not slug:
            issue(f"{label}: 'id' is not a non-empty string")
        else:
            if slug in ids:
                issue(f"{label}: duplicate id")
            ids.add(slug)

        key = entry["key"]
        if isinstance(key, bool) or not isinstance(key, int) or key < 0:
            issue(f"{label}: key {key!r} is not an unsigned 64-bit integer")
        else:
            if key >> 60 != 0xF:
                issue(f"{label}: key high nibble {key >> 60:#x} != 0xF")
            if key in keys:
                issue(f"{label}: duplicate key {key:#x}")
            keys.add(key)

        if entry["kind"] not in LANDMARK_KINDS:
            issue(f"{label}: kind {entry['kind']!r} is not a landmark kind")

        if "model" in entry:
            model = entry["model"]

            def real(value):
                return type(value) in (float, int) and math.isfinite(value)

            def pair(field, positive=False):
                values = model.get(field)
                return (isinstance(values, list) and len(values) == 2
                        and all(real(x) and (not positive or x > 0) for x in values))

            if (not isinstance(model, dict)
                    or not isinstance(model.get("id"), str)
                    or not re.fullmatch(r"[a-z0-9-]+", model["id"])
                    or not real(model.get("heading_deg"))
                    or not 0 <= model["heading_deg"] < 360
                    or not pair("size_m", positive=True)
                    or not pair("offset_m")):
                issue(f"{label}: invalid authored model placement")

        ring = entry["ring"]
        polygon = None
        if not isinstance(ring, list) or len(ring) < 3:
            issue(f"{label}: ring needs at least 3 points")
        else:
            try:
                polygon = Polygon(ring)
            except Exception as error:  # noqa: BLE001 - malformed coordinates
                issue(f"{label}: ring is malformed ({error})")
            if polygon is not None and not polygon.is_valid:
                issue(f"{label}: ring self-intersects or has zero area")

        centre = entry["centre"]
        if not isinstance(centre, list) or len(centre) != 2 \
                or any(isinstance(value, bool) or not isinstance(value, (int, float))
                       for value in centre):
            issue(f"{label}: centre is not an [e, n] pair")
            continue
        cx, cy = centre
        if polygon is not None:
            minx, miny, maxx, maxy = polygon.bounds
            if not (minx <= cx <= maxx and miny <= cy <= maxy):
                issue(f"{label}: centre {cx},{cy} outside the ring's bounds")
        cell = entry["cell"]
        expected_cell = [math.floor(cx / size), math.floor(cy / size)]
        if cell != expected_cell:
            issue(f"{label}: cell {cell} != floor(centre / {size:g}) "
                  f"= {expected_cell}")
    return issues


def network_issues(manifest: dict) -> list[str]:
    """Validate the network stats, including landmark-suppressed bridge ways."""
    issues: list[str] = []
    network = manifest.get("counts", {}).get("network")
    if network is None:
        return issues
    if not isinstance(network, dict):
        return ["network: counts.network is not an object"]
    bridges = network.get("landmark_bridges")
    if bridges is None:
        return issues
    if not isinstance(bridges, list):
        return ["network: landmark_bridges is not a list"]
    seen: set[int] = set()
    for way_id in bridges:
        if isinstance(way_id, bool) or not isinstance(way_id, int) or way_id <= 0:
            issues.append(f"network: landmark_bridges has invalid way id {way_id!r}")
        elif way_id in seen:
            issues.append(f"network: landmark_bridges repeats way {way_id}")
        else:
            seen.add(way_id)
    if bridges != sorted(bridges):
        issues.append("network: landmark_bridges is not sorted")
    return issues


def registry_cross_check(registry_path: Path, terrain_root: Path,
                         max_issues: int = 50) -> tuple[list[str], dict]:
    """Cross-check every installed region's object ids and shared grid keys.

    Ownership guarantees that two regions may write the same 2 km cell or 8 km
    block key (spec 0010 P7 follow-up): the files' contents are disjoint by
    construction, so a shared key is valid. What must never happen is one object
    id being emitted by two regions in the same product. This is the optional
    ``--registry`` check; per-bundle validation is unchanged.
    """
    issues: list[str] = []
    region_ids = load_registry(registry_path)
    stats = {"regions": [], "sharedCells": 0, "sharedBlocks": 0,
             "cells": 0, "blocks": 0}

    for product, kind in (("cells", "cell"), ("blocks", "block")):
        owners: dict[str, tuple[int, str]] = {}
        keys: dict[tuple[int, int], list[str]] = {}
        for region_id in region_ids:
            manifest_path = terrain_root / region_id / "structures" / "manifest.json"
            if not manifest_path.is_file():
                continue
            if region_id not in stats["regions"]:
                stats["regions"].append(region_id)
            manifest = json.loads(manifest_path.read_text())
            size = float(manifest["cellSizeMeters"] if product == "cells"
                         else manifest.get("blockSizeMeters",
                                           manifest["cellSizeMeters"]))
            for entry in manifest.get(product, []):
                stats[product] += 1
                key = (entry["x"], entry["y"])
                keys.setdefault(key, []).append(region_id)
                path = manifest_path.parent / entry["file"]
                try:
                    x, y, records, meshes, _lines = decode_cell_full(path.read_bytes())
                except Exception as error:  # noqa: BLE001 - report and continue
                    if len(issues) < max_issues:
                        issues.append(f"{region_id} {kind} {entry['x']},{entry['y']}: "
                                      f"decode failed: {error}")
                    continue
                label = f"{region_id} {kind} {entry['x']},{entry['y']}"
                # A block prism id is (block key << 32 | piece index): a synthetic
                # per-block index, not an object id, so two regions sharing a block
                # can legitimately reuse the same index for different geometry.
                # Cell mesh ids are footprint-derived (footprint id << 3), and
                # block records are generated church towers (footprint id << 3 |
                # 7), so both are true object ids and are checked.
                object_ids = [record.id for record in records]
                if product == "cells":
                    object_ids += [mesh.id for mesh in meshes]
                for object_id in object_ids:
                    previous = owners.get(object_id)
                    if previous is not None and previous[0] != region_id:
                        if len(issues) < max_issues:
                            issues.append(
                                f"object id {object_id} emitted by {previous[1]} and "
                                f"{label}")
                    else:
                        owners[object_id] = (object_id, label)
        shared = sum(1 for regions in keys.values() if len(set(regions)) > 1)
        stats["sharedCells" if product == "cells" else "sharedBlocks"] = shared
    return issues, stats


def check(manifest_path: Path, max_issues: int = 50) -> list[str]:
    issues: list[str] = []

    def issue(text: str) -> None:
        if len(issues) < max_issues:
            issues.append(text)

    manifest = json.loads(manifest_path.read_text())
    for key in REQUIRED:
        if key not in manifest:
            issue(f"manifest: missing '{key}'")
    if issues:
        return issues
    if manifest["version"] != FORMAT_VERSION:
        issue(f"manifest: version {manifest['version']} != {FORMAT_VERSION}")
    if manifest["archetypes"] != list(ARCHETYPES):
        issue("manifest: archetype table differs from structures_common.ARCHETYPES")
    if manifest.get("lineKinds", list(LINE_KINDS)) != list(LINE_KINDS):
        issue("manifest: line kind table differs from structures_common.LINE_KINDS")
    if manifest["roofs"] != list(ROOFS):
        issue("manifest: roof table differs from structures_common.ROOFS")
    if not any("OpenStreetMap" in a for a in manifest["attribution"]):
        issue("manifest: OSM attribution missing")

    size = float(manifest["cellSizeMeters"])
    root = manifest_path.parent
    records_total = meshes_total = 0
    products = [("cell", manifest["cells"], size, MAX_RECORDS_PER_CELL,
                 MAX_MESHES_PER_CELL, MAX_CELL_BYTES)]
    if "blocks" in manifest:
        block = float(manifest.get("blockSizeMeters", size))
        products.append(("block", manifest["blocks"], block, MAX_RECORDS_PER_CELL,
                         MAX_BLOCK_MESHES, MAX_BLOCK_BYTES))
    for kind, product, size, max_records, max_meshes, max_bytes in products:
        seen: set[int] = set()
        for entry in product:
            path = root / entry["file"]
            label = f"{kind} {entry['x']},{entry['y']}"
            if not path.exists():
                issue(f"{label}: {entry['file']} missing")
                continue
            blob = path.read_bytes()
            if len(blob) != entry["bytes"]:
                issue(f"{label}: {len(blob)} bytes != manifest {entry['bytes']}")
            if len(blob) > max_bytes:
                issue(f"{label}: {len(blob)} bytes over cap {max_bytes}")
            try:
                x, y, records, meshes, lines = decode_cell_full(blob)
            except Exception as error:  # noqa: BLE001 - report and continue
                issue(f"{label}: decode failed: {error}")
                continue
            if (x, y) != (entry["x"], entry["y"]):
                issue(f"{label}: header says {x},{y}")
            if len(records) != entry["records"] or len(meshes) != entry["meshes"]:
                issue(f"{label}: counts {len(records)}/{len(meshes)} != manifest")
            if len(records) > max_records:
                issue(f"{label}: {len(records)} records over cap {max_records}")
            if len(meshes) > max_meshes:
                issue(f"{label}: {len(meshes)} meshes over cap {max_meshes}")
            if kind == "cell":
                records_total += len(records)
                meshes_total += len(meshes)
            for r in records:
                if r.id in seen:
                    issue(f"{label}: duplicate id {r.id}")
                seen.add(r.id)
                if not (-EDGE_SLACK_M <= r.east <= size + EDGE_SLACK_M
                        and -EDGE_SLACK_M <= r.north <= size + EDGE_SLACK_M):
                    issue(f"{label}: record {r.id} at {r.east:.1f},{r.north:.1f} outside cell")
                if r.archetype >= len(ARCHETYPES) or r.roof >= len(ROOFS):
                    issue(f"{label}: record {r.id} enum out of range")
                if not (0.4 <= r.width <= r.length + 0.1 and r.length <= 400.0):
                    issue(f"{label}: record {r.id} size {r.length:.1f}×{r.width:.1f}")
                if not (1.0 <= r.eave <= 127.5):
                    issue(f"{label}: record {r.id} eave {r.eave}")
                if r.pitch > 85:
                    issue(f"{label}: record {r.id} pitch {r.pitch}")
            for m in meshes:
                if m.id in seen:
                    issue(f"{label}: duplicate id {m.id}")
                seen.add(m.id)
                count = sum(len(ring) for ring in m.rings)
                if not m.rings or len(m.rings[0]) < 3:
                    issue(f"{label}: mesh {m.id} has no outer ring")
                if not m.triangles:
                    issue(f"{label}: mesh {m.id} has no triangles")
                if any(i >= count for tri in m.triangles for i in tri):
                    issue(f"{label}: mesh {m.id} triangle index out of range")
            if len(lines) != entry.get("lines", 0):
                issue(f"{label}: {len(lines)} lines != manifest {entry.get('lines', 0)}")
            for index, line in enumerate(lines):
                if line.kind >= len(LINE_KINDS) or line.bridge >= len(BRIDGES):
                    issue(f"{label}: line {index} enum out of range")
                if len(line.points) < 2:
                    issue(f"{label}: line {index} has {len(line.points)} points")
                if not 1.0 <= line.width <= 20.0:
                    issue(f"{label}: line {index} width {line.width}")
                if any(not (-LINE_SLACK_M <= e <= size + LINE_SLACK_M
                            and -LINE_SLACK_M <= n <= size + LINE_SLACK_M)
                       for e, n in line.points):
                    issue(f"{label}: line {index} leaves the cell by > {LINE_SLACK_M} m")
    counts = manifest["counts"]
    if counts.get("records") != records_total or counts.get("meshes") != meshes_total:
        issue(f"manifest: totals {counts.get('records')}/{counts.get('meshes')} "
              f"!= cells {records_total}/{meshes_total}")
    issues.extend(network_issues(manifest))
    issues.extend(landmark_issues(manifest_path, float(manifest["cellSizeMeters"]),
                                  max(0, max_issues - len(issues))))
    return issues


def digest(manifest_path: Path) -> tuple[str, list[str]]:
    """Aggregate SHA-256 over "<sha256>  <relative path>" lines of every bundle file.

    Covers manifest.json, cells/*.bin and blocks/*.bin in sorted path order, so two
    builds from the same pinned inputs and library versions compare as one string.
    """
    import hashlib

    root = manifest_path.parent
    files = [manifest_path] + sorted(root.glob("cells/*.bin")) + sorted(root.glob("blocks/*.bin"))
    landmarks = root / "landmarks.json"
    if landmarks.exists():
        files.append(landmarks)
    lines = []
    for path in sorted(files, key=lambda f: f.relative_to(root).as_posix()):
        lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  "
                     f"{path.relative_to(root).as_posix()}")
    total = hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()
    return total, lines


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--digest", action="store_true",
                        help="print the aggregate SHA-256 of the bundle files")
    parser.add_argument("--digest-list", type=Path,
                        help="also write the per-file sha256 list (sha256sum format)")
    parser.add_argument("--registry", type=Path,
                        help="cross-check all installed region bundles listed in this "
                             "registry TOML for shared object ids (spec 0010 P7)")
    parser.add_argument("--terrain-root", type=Path,
                        help="terrain root for --registry (default: the manifest's "
                             "two parent directories)")
    args = parser.parse_args(argv)
    if args.digest or args.digest_list:
        total, lines = digest(args.manifest)
        if args.digest_list:
            args.digest_list.write_text("\n".join(lines) + "\n")
        print(f"digest {total}  ({len(lines)} files)")
    issues = check(args.manifest)
    if args.registry:
        terrain_root = args.terrain_root or args.manifest.resolve().parents[2]
        registry_issues, stats = registry_cross_check(args.registry, terrain_root)
        print(f"registry cross-check: {len(stats['regions'])} region(s), "
              f"{stats['sharedCells']} shared cell(s), "
              f"{stats['sharedBlocks']} shared block(s), "
              f"{len(registry_issues)} duplicate object id issue(s)")
        for text in registry_issues:
            print(f"  ISSUE {text}")
        issues.extend(registry_issues)
    manifest = json.loads(args.manifest.read_text())
    counts = manifest.get("counts", {})
    print(f"{args.manifest}: {len(manifest.get('cells', []))} cells, "
          f"{counts.get('records')} records, {counts.get('meshes')} meshes, "
          f"{counts.get('bytes', 0) / 1_048_576:.1f} MiB, "
          f"{counts.get('landmarks', 0)} landmarks")
    for text in issues:
        print(f"  ISSUE {text}")
    print(f"{len(issues)} issue(s)")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
