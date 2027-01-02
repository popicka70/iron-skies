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
import gc
import json
import math
import re
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "mapgen"))
from landmarks import LANDMARK_KINDS, LANDMARK_VERSION  # noqa: E402
from structures_common import (  # noqa: E402
    ARCHETYPES, BRIDGES, CELL_MAGIC, FORMAT_VERSION, HEADER, LINE_HEADER,
    LINE_KINDS, MESH_HEADER, RECORD, ROOFS, decode_cell_full, load_registry,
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


_CROSS_CHECK_BUCKETS = 16
_HASH_MULT = 11400714819323198485  # floor(2^64 / phi) for uniform bucket hashing


def _decode_object_ids(blob: bytes, include_meshes: bool):
    """Return a 1-D uint64 array of object ids from one compressed cell/block."""
    import numpy as np

    data = zlib.decompress(blob)
    (magic, version, _flags, x, y, count, mesh_count, line_count,
     _reserved) = HEADER.unpack_from(data, 0)
    if magic != CELL_MAGIC or version != FORMAT_VERSION:
        raise ValueError(f"bad cell header {magic!r} v{version}")
    offset = HEADER.size
    rec_end = offset + count * RECORD.size
    if rec_end > len(data):
        raise ValueError(f"cell {x},{y}: truncated records")
    if count:
        rec_dtype = np.dtype({"names": ["id"], "formats": ["<u8"],
                              "offsets": [0], "itemsize": RECORD.size})
        rec_ids = np.array(
            np.frombuffer(data, dtype=rec_dtype, count=count, offset=offset)["id"],
            dtype="<u8", copy=True)
    else:
        rec_ids = np.empty(0, dtype="<u8")
    offset = rec_end

    mesh_ids: list[int] = []
    for _ in range(mesh_count):
        mid, _arch, _var, _flags, _roof, _eave, _z, ring_count, tri_count = (
            MESH_HEADER.unpack_from(data, offset))
        offset += MESH_HEADER.size
        if include_meshes:
            mesh_ids.append(mid)
        sizes = struct.unpack_from(f"<{ring_count}H", data, offset)
        offset += 2 * ring_count + 8 * sum(sizes) + 6 * tri_count
        if offset > len(data):
            raise ValueError(f"cell {x},{y}: truncated mesh")

    for _ in range(line_count):
        _k, _f, _b, _r, _w, point_count, _r2 = LINE_HEADER.unpack_from(data, offset)
        offset += LINE_HEADER.size + 8 * point_count
        if offset > len(data):
            raise ValueError(f"cell {x},{y}: truncated line")

    if offset != len(data):
        raise ValueError(f"cell {x},{y}: {len(data) - offset} trailing bytes")
    if mesh_ids:
        return np.concatenate((rec_ids, np.asarray(mesh_ids, dtype="<u8")))
    return rec_ids


def _find_cross_region_collisions(
    bucket_chunks: list[list[tuple[object, int]]], max_colliding_ids: int,
) -> tuple[set[int], set[int]]:
    """Sort each hash bucket and return colliding (object_ids, region_indices)."""
    import numpy as np

    colliding_ids: set[int] = set()
    colliding_regions: set[int] = set()
    for bucket in range(_CROSS_CHECK_BUCKETS):
        chunks = bucket_chunks[bucket]
        bucket_chunks[bucket] = []
        if not chunks or len(colliding_ids) >= max_colliding_ids:
            chunks.clear()
            continue
        total = sum(len(sub) for sub, _ in chunks)
        b_ids = np.empty(total, dtype="<u8")
        b_regs = np.empty(total, dtype="<u2")
        pos = 0
        for idx in range(len(chunks)):
            sub, r_idx = chunks[idx]
            chunks[idx] = None  # drop reference while copying to avoid 2x peak
            n = len(sub)
            b_ids[pos:pos + n] = sub
            b_regs[pos:pos + n] = r_idx
            pos += n
            del sub
        chunks.clear()

        order = np.argsort(b_ids, kind="quicksort")
        s_ids = b_ids[order]
        del b_ids
        s_regs = b_regs[order]
        del b_regs, order

        if len(s_ids) > 1:
            dup_mask = (s_ids[1:] == s_ids[:-1]) & (s_regs[1:] != s_regs[:-1])
            if np.any(dup_mask):
                dup_ids = np.unique(s_ids[1:][dup_mask])
                for raw_oid in dup_ids.tolist():
                    if len(colliding_ids) >= max_colliding_ids:
                        break
                    lo = int(np.searchsorted(s_ids, raw_oid, side="left"))
                    hi = int(np.searchsorted(s_ids, raw_oid, side="right"))
                    colliding_ids.add(raw_oid)
                    for r_idx in np.unique(s_regs[lo:hi]).tolist():
                        colliding_regions.add(r_idx)
            del dup_mask
        del s_ids, s_regs
    return colliding_ids, colliding_regions


def _emit_collision_issues(
    issues: list[str], region_ids: list[str], terrain_root: Path,
    product: str, kind: str, colliding_ids: set[int],
    colliding_regions: set[int], max_issues: int,
) -> None:
    """Scan only colliding regions to format exact cross-region issue labels."""
    import numpy as np

    bad_arr = np.array(sorted(colliding_ids), dtype="<u8")
    owners: dict[int, tuple[str, str]] = {}
    for region_idx in sorted(colliding_regions):
        if len(issues) >= max_issues:
            break
        region_id = region_ids[region_idx]
        manifest_path = terrain_root / region_id / "structures" / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        for entry in manifest.get(product, []):
            if len(issues) >= max_issues:
                break
            path = manifest_path.parent / entry["file"]
            try:
                ids = _decode_object_ids(
                    path.read_bytes(), include_meshes=(product == "cells"))
            except Exception:  # noqa: BLE001 - already reported in main pass
                continue
            hits = ids[np.isin(ids, bad_arr)]
            if not hits.size:
                continue
            label = f"{region_id} {kind} {entry['x']},{entry['y']}"
            for object_id in hits.tolist():
                previous = owners.get(object_id)
                if previous is not None and previous[0] != region_id:
                    if len(issues) < max_issues:
                        issues.append(
                            f"object id {object_id} emitted by {previous[1]} "
                            f"and {label}")
                else:
                    owners[object_id] = (region_id, label)


def registry_cross_check(registry_path: Path, terrain_root: Path,
                         max_issues: int = 50) -> tuple[list[str], dict]:
    """Cross-check every installed region's object ids and shared grid keys.

    Ownership guarantees that two regions may write the same 2 km cell or 8 km
    block key (spec 0010 P7 follow-up): the files' contents are disjoint by
    construction, so a shared key is valid. What must never happen is one object
    id being emitted by two regions in the same product. This is the optional
    ``--registry`` check; per-bundle validation is unchanged.
    """
    import numpy as np

    issues: list[str] = []
    region_ids = load_registry(registry_path)
    if len(region_ids) > 0xFFFF:
        raise ValueError(f"too many regions ({len(region_ids)} > 65535)")
    stats = {"regions": [], "sharedCells": 0, "sharedBlocks": 0,
             "cells": 0, "blocks": 0}
    seen_regions: set[str] = set()

    for product, kind in (("cells", "cell"), ("blocks", "block")):
        keys: dict[tuple[str, tuple[float, ...], int, int], int] = {}
        bucket_chunks: list[list[tuple[object, int]]] = [
            [] for _ in range(_CROSS_CHECK_BUCKETS)
        ]
        include_meshes = product == "cells"
        for region_idx, region_id in enumerate(region_ids):
            manifest_path = terrain_root / region_id / "structures" / "manifest.json"
            if not manifest_path.is_file():
                continue
            if region_id not in seen_regions:
                seen_regions.add(region_id)
                stats["regions"].append(region_id)
            manifest = json.loads(manifest_path.read_text())
            frame_crs = str(manifest.get("crs", ""))
            raw_origin = manifest.get("origin", ())
            frame_origin = (
                (float(raw_origin.get("easting", 0.0)), float(raw_origin.get("northing", 0.0)))
                if isinstance(raw_origin, dict)
                else tuple(float(v) for v in raw_origin)
            )
            region_chunks: list[np.ndarray] = []
            for entry in manifest.get(product, []):
                stats[product] += 1
                key = (frame_crs, frame_origin, entry["x"], entry["y"])
                prev_region = keys.get(key)
                if prev_region is None:
                    keys[key] = region_idx
                elif prev_region != region_idx and prev_region != -1:
                    keys[key] = -1
                path = manifest_path.parent / entry["file"]
                try:
                    # A block prism id is (block key << 32 | piece index): a synthetic
                    # per-block index, not an object id, so two regions sharing a block
                    # can legitimately reuse the same index for different geometry.
                    # Cell mesh ids are footprint-derived (footprint id << 3), and
                    # block records are generated church towers (footprint id << 3 |
                    # 7), so both are true object ids and are checked.
                    ids = _decode_object_ids(path.read_bytes(), include_meshes)
                except Exception as error:  # noqa: BLE001 - report and continue
                    if len(issues) < max_issues:
                        issues.append(f"{region_id} {kind} {entry['x']},{entry['y']}: "
                                      f"decode failed: {error}")
                    continue
                if ids.size:
                    region_chunks.append(ids)
            if region_chunks:
                reg_ids = (region_chunks[0] if len(region_chunks) == 1
                           else np.concatenate(region_chunks))
                region_chunks.clear()
                with np.errstate(over="ignore"):
                    buckets = (reg_ids * np.uint64(_HASH_MULT)) >> np.uint64(60)
                for bucket in range(_CROSS_CHECK_BUCKETS):
                    sub = reg_ids[buckets == bucket]
                    if sub.size:
                        bucket_chunks[bucket].append((sub, region_idx))
                del reg_ids, buckets

        shared = sum(1 for owner in keys.values() if owner == -1)
        stats["sharedCells" if product == "cells" else "sharedBlocks"] = shared
        del keys

        remaining = max(0, max_issues - len(issues))
        colliding_ids, colliding_regions = _find_cross_region_collisions(
            bucket_chunks, remaining)
        del bucket_chunks
        gc.collect()
        if colliding_ids and len(issues) < max_issues:
            _emit_collision_issues(
                issues, region_ids, terrain_root, product, kind,
                colliding_ids, colliding_regions, max_issues)
            gc.collect()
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
