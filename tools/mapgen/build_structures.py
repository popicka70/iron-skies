"""Build the world-structures bundle for one theatre (spec 0009, ADR-0011).

Reads the pinned regional OSM PBF and GHSL 1975 tiles (see
``fetch_structure_sources.py``), applies the era rules, classifies every kept
footprint into an archetype, fits oriented boxes (≤3 per footprint) or keeps a
pre-triangulated extrusion for poor fits, and writes:

    game/assets/terrain/<id>/structures/manifest.json
    game/assets/terrain/<id>/structures/cells/c_<x>_<y>.bin

Usage:
    python3 tools/mapgen/build_structures.py --theatre normandy-1944
    python3 tools/mapgen/build_structures.py --theatre normandy-1944 --workers 4
    python3 tools/mapgen/build_structures.py --theatre normandy-1944 --single-pass

The build is tiled by default: one bucketing pass, one build per 64 km tile,
then a merge that must produce the single-pass bundle byte for byte
(spec 0010 P4a). ``--workers N`` builds tiles in parallel (spec 0010 P4b);
``buckets.done`` and per-tile ``<x>_<y>.done`` markers in
``~/.cache/iron-skies/tiles/<id>/`` keyed by the input, config and semantic
code hashes make a rerun skip finished tiles, and ``--force`` ignores every
marker. ``--single-pass`` is the un-tiled reference path, kept for fixtures and
tests. Each run appends one JSON line per step to ``build-log.jsonl`` in the
same cache.

Data: © OpenStreetMap contributors (ODbL 1.0); GHSL © European Union, CC BY 4.0.
The output is an ODbL Derivative Database: keep it local, never commit it.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import math
import multiprocessing
import os
import pickle
import re
import sys
import time
import traceback
import zipfile
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from height_source import HeightSource  # noqa: E402
import water_mask  # noqa: E402
from landmarks import (  # noqa: E402
    LANDMARK_VERSION, default_landmarks_path, landmark_bridge_ways,
    landmark_entry, load_landmarks, resolve_landmarks,
)
from structures_common import (  # noqa: E402
    ARCHETYPE_ID, ARCHETYPES, BRIDGES, CACHE, ERA_ROOT, FLAG_DESTRUCTIBLE,
    LINE_KINDS, FLAG_EXTRUDED, FLAG_LANDMARK, FLAG_MULTIPART, FORMAT_VERSION,
    REGISTRY_PATH, ROOT, ROOF_ID, ROOFS, TERRAIN_ROOT, Mesh, Record, RegionBounds,
    Theatre, encode_cell, load_era, load_registry, load_theatre, owner_of,
    owner_of_point, ownership_geometry, pbf_paths, poly_digest, read_margin_m,
    sha256_file,
)

GENERATOR = "tools/mapgen/build_structures.py 1"
WATER_MASK_PATH = ROOT / "game" / "assets" / "water" / "polder-mask.json"
OBB_MIN_FILL = 0.80          # footprint area / box area accepted as a box
MAX_OBB_LENGTH_M = 400.0     # longer boxes are split (checker's plausibility cap)
# Multi-box parts of a large building stay with the footprint's centroid cell;
# the checker allows this much overhang past the cell edge. Keep the two values
# in sync (tools/check_structures.py EDGE_SLACK_M): a part centre beyond the
# slack is clamped so a building on a cell boundary passes the validator.
CELL_EDGE_SLACK_M = 150.0


def clamp_part_local(value: float, size: float) -> float:
    """Clamp a multi-box part centre to the checker's overhang slack."""
    return min(max(value, -CELL_EDGE_SLACK_M), size + CELL_EDGE_SLACK_M)
MAX_CELL_RECORDS = 12_000    # mirrors tools/check_structures.py's per-cell cap
MAX_PARTS = 3
MAX_OUTER_RINGS = 8          # outer rings kept per multipolygon building
SETTLEMENT_RANK = {"city": 4, "town": 3, "village": 2, "hamlet": 1, "rural": 0}
# Landuse kinds read from OSM. Retail/commercial are dropped outright by
# [drop] landuse; industrial/railway/port/harbour are carried so the modern-hall
# rule can tell a 1944 works from a business park (spec 0009 era tuning).
LANDUSE_KINDS = ("retail", "commercial", "industrial", "railway", "port",
                 "harbour", "farmyard")

# Build tiles divide a region for parallel/resumable builds (spec 0010 P4).
# 64 km squares aligned to the shared 8 km block grid: a 2 km cell and an 8 km
# block always lie in exactly one tile, so each output file has one writer.
TILE_SIZE_M = 64000.0
TILE_CACHE_ROOT = CACHE / "tiles"
TILE_DECISION_MARGIN_M = 200.0  # margin of margin footprints that can change a decision

# Streaming pass 1 (spec 0010 P4c). Objects are projected and bucketed in
# chunks so peak memory does not grow with the size of the PBF; the node
# location index moves to disk for large inputs, and buckets hold columnar
# numpy arrays (float64 coordinates, a tag string table) compressed chunk-wise.
BUCKET_FORMAT_VERSION = 1
BUCKET_CHUNK_ITEMS = 50_000        # objects per projection/bucket chunk
BUCKET_CHUNK_POINTS = 400_000      # ring vertices per chunk (whichever comes first)
LOCATION_INDEX_THRESHOLD_BYTES = 1 << 30   # 1 GiB: in-memory below, file above
DEFAULT_MAX_RSS_GIB = 12.0
TILE_PEAK_ESTIMATE_MB = 2048.0     # first-run guess when no tile has been measured


def tile_of_point(x: float, y: float) -> tuple[int, int]:
    """The 64 km tile containing local point (east, north)."""
    return (math.floor(x / TILE_SIZE_M), math.floor(y / TILE_SIZE_M))


def tile_bounds(tile: tuple[int, int]) -> tuple[float, float, float, float]:
    """(west, south, east, north) local metres of a tile."""
    tx, ty = tile
    return (tx * TILE_SIZE_M, ty * TILE_SIZE_M,
            (tx + 1) * TILE_SIZE_M, (ty + 1) * TILE_SIZE_M)


def region_tiles(bounds: tuple[float, float, float, float]) -> list[tuple[int, int]]:
    """Every 64 km tile intersecting region ``bounds_m`` (east/north exclusive)."""
    w, s, e, n = bounds
    tx0 = math.floor(w / TILE_SIZE_M)
    tx1 = math.ceil(e / TILE_SIZE_M) - 1
    ty0 = math.floor(s / TILE_SIZE_M)
    ty1 = math.ceil(n / TILE_SIZE_M) - 1
    return [(tx, ty) for ty in range(ty0, ty1 + 1)
            for tx in range(tx0, tx1 + 1)]


def bbox_of_points(points) -> tuple[float, float, float, float] | None:
    """Axis-aligned (min east, min north, max east, max north) of points."""
    iterator = iter(points)
    try:
        first = next(iterator)
    except StopIteration:
        return None
    minx = maxx = first[0]
    miny = maxy = first[1]
    for x, y in iterator:
        if x < minx:
            minx = x
        elif x > maxx:
            maxx = x
        if y < miny:
            miny = y
        elif y > maxy:
            maxy = y
    return (minx, miny, maxx, maxy)


def bbox_of_rings(rings) -> tuple[float, float, float, float] | None:
    return bbox_of_points((point for ring in rings for point in ring))


def tiles_for_bbox(bbox: tuple[float, float, float, float],
                   tiles: list[tuple[int, int]],
                   margin: float = read_margin_m) -> list[tuple[int, int]]:
    """Tiles whose bounds expanded by ``margin`` intersect ``bbox``.

    An object goes into every such tile so a tile can rebuild its neighbours,
    settlements and landuse from the 3 km read margin even when the object
    itself lies just outside the tile (spec 0010 P4a).
    """
    bx0, by0, bx1, by1 = bbox
    hits = []
    for tile in tiles:
        x0, y0, x1, y1 = tile_bounds(tile)
        if (bx0 <= x1 + margin and bx1 >= x0 - margin
                and by0 <= y1 + margin and by1 >= y0 - margin):
            hits.append(tile)
    return hits


def grid_tile(grid: str, x: int, y: int, theatre: Theatre) -> tuple[int, int]:
    """Tile owning the cell/block with grid indices ``(x, y)``."""
    size = theatre.block_size if grid == "block" else theatre.cell_size
    per_tile = TILE_SIZE_M / size
    if per_tile != int(per_tile):
        raise SystemExit(f"cell/block size {size:g} m does not divide the "
                         f"{TILE_SIZE_M:g} m build tile")
    factor = int(per_tile)
    return (x // factor, y // factor)


# --------------------------------------------------------------------------
# Resume markers and the build log (spec 0010 P4b)
# --------------------------------------------------------------------------

# Sources whose semantics can change a tile's output. The code hash is over the
# Python syntax tree (comments and docstrings stripped), so a comment edit does
# not rebuild every tile; add a module here when a tile starts importing it.
# Keep this list complete: build_tile imports build_structures, network,
# structures_common, landmarks, height_source (through the sampler) and
# water_mask (directly and through height_source).
CODE_FILES = ("build_structures.py", "network.py", "structures_common.py",
              "landmarks.py", "height_source.py", "water_mask.py", "structure_fill.py")

# Bump for any output-format or semantic change that is not visible in the
# CODE_FILES syntax trees (e.g. a change driven only by a data file this cache
# does not key, or a behaviour encoded in a generated constant). Every done
# marker then invalidates. The output format has its own FORMAT_VERSION; this
# is the build-cache generation. History:
#   1 — 2026-12-01: first semantic code hash (AST + this constant).
OUTPUT_VERSION = 1


def _strip_docstrings(tree: ast.AST) -> ast.AST:
    """Remove module/class/function docstrings (comments are already absent)."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            body = getattr(node, "body", None)
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                node.body = body[1:] or [ast.Pass()]
    return tree


def code_hash(source_dir: Path | None = None, *,
              version: int | None = None) -> str:
    """SHA-256 over the generators' semantics (AST) and ``OUTPUT_VERSION``.

    ``source_dir``/``version`` are test hooks; production uses the directory of
    this module and ``OUTPUT_VERSION``. A comment or docstring edit leaves the
    AST unchanged, while a code change or a version bump changes the hash.
    """
    digest = hashlib.sha256()
    digest.update(b"OUTPUT_VERSION\0")
    digest.update(str(OUTPUT_VERSION if version is None else version).encode("utf-8"))
    digest.update(b"\0")
    here = Path(__file__).resolve().parent if source_dir is None else Path(source_dir)
    for name in CODE_FILES:
        source = (here / name).read_text(encoding="utf-8")
        tree = _strip_docstrings(ast.parse(source, filename=name))
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(ast.dump(tree, annotate_fields=True,
                               include_attributes=False).encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def file_hash(path: Path | None) -> str:
    """SHA-256 of a file's bytes; a missing file hashes the empty string."""
    if path is None or not Path(path).exists():
        return hashlib.sha256(b"").hexdigest()
    return sha256_file(Path(path))


def value_hash(value) -> str:
    """Deterministic SHA-256 of a JSON value (sorted keys, compact)."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_marker(path: Path) -> dict | None:
    """A done marker dict, or None when the file is absent or unreadable."""
    try:
        marker = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return marker if isinstance(marker, dict) else None


def write_marker(path: Path, marker: dict) -> None:
    path.write_text(json.dumps(marker, indent=1) + "\n")


def write_bridge_metadata(path: Path, areas, relation_tags) -> None:
    """Write the bridge-area rings and relation tags for a resumed tile build.

    Deck ways routinely have no date; the enclosing area/relation is the only
    source (spec 0010 R03 follow-up). Pass 1 sees them, but a resumed build
    skips pass 1, so the sidecar is part of the bucket marker key.
    """
    payload = pickle.dumps({"areas": areas, "relations": relation_tags},
                           protocol=4)
    path.write_bytes(zlib.compress(payload, 9))


def read_bridge_metadata(path: Path) -> tuple[list, dict]:
    """Inverse of ``write_bridge_metadata``; missing means no bridge metadata."""
    if not path.is_file():
        return [], {}
    data = pickle.loads(zlib.decompress(path.read_bytes()))
    return data.get("areas", []), data.get("relations", {})


def marker_outputs_valid(marker: dict, bundle_root: Path, cache_dir: Path) -> bool:
    """True when every output a tile listed still exists with its hash."""
    outputs = marker.get("outputs")
    if not isinstance(outputs, list) or not outputs:
        return False
    try:
        for entry in outputs:
            base = bundle_root if entry["root"] == "bundle" else cache_dir
            path = base / entry["file"]
            if not path.is_file() or sha256_file(path) != entry["sha256"]:
                return False
    except (KeyError, TypeError, OSError):
        return False
    return True


def peak_rss_mb() -> float:
    """Peak resident set of this process in MiB (Linux reports KiB)."""
    try:
        import resource
    except ImportError:  # pragma: no cover - Windows
        return 0.0
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def current_rss_bytes() -> int:
    """Current resident set of this process in bytes, or the peak on non-Linux.

    ``ru_maxrss`` is the high-water mark, so the streaming pass uses this
    current value to decide when to shorten a chunk; the build log keeps the
    per-phase peak (``peak_rss_mb``).
    """
    try:
        with open("/proc/self/statm", "r", encoding="ascii") as handle:
            pages = int(handle.read().split()[1])
        return pages * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError):
        return int(peak_rss_mb() * 1_048_576)


def location_storage(cache_dir: Path, pbfs) -> tuple[str, Path | None]:
    """pyosmium location storage for these PBFs (spec 0010 P4c).

    Small inputs keep the in-memory ``flex_mem`` index (fast); a total PBF
    size at or above ``LOCATION_INDEX_THRESHOLD_BYTES`` uses a disk-backed
    ``sparse_file_array`` so the node locations of a country-sized extract do
    not have to fit in RAM. The caller deletes the file afterwards.
    """
    total = sum(Path(pbf).stat().st_size for pbf in pbf_paths(pbfs))
    if total < LOCATION_INDEX_THRESHOLD_BYTES:
        return "flex_mem", None
    cache_dir.mkdir(parents=True, exist_ok=True)
    index_path = cache_dir / "locations.sparse"
    index_path.unlink(missing_ok=True)
    return f"sparse_file_array,{index_path}", index_path


def append_build_log(cache_dir: Path, tile: str, status: str, seconds: float,
                     *, footprints=None, records=None, lines=None,
                     byte_count=None, peak=None, extra: dict | None = None) -> None:
    """Append one JSON line to ``<cache>/build-log.jsonl`` (spec 0010 P4b)."""
    entry = {
        "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tile": tile,
        "status": status,
        "seconds": round(seconds, 3),
        "footprints": footprints,
        "records": records,
        "lines": lines,
        "bytes": byte_count,
        "peak_rss_mb": round(peak_rss_mb() if peak is None else peak, 1),
    }
    if extra:
        entry.update(extra)
    with (cache_dir / "build-log.jsonl").open("a") as handle:
        handle.write(json.dumps(entry) + "\n")


def measured_tile_peak_mb(cache_dir: Path) -> float:
    """Largest tile-build peak RSS recorded in this cache's build log, or 0.

    Spec 0010 P4c uses the measured per-tile peak to cap workers; a fresh
    cache has no measurement and the caller falls back to an estimate.
    """
    path = cache_dir / "build-log.jsonl"
    if not path.exists():
        return 0.0
    peak = 0.0
    try:
        for line in path.read_text().splitlines():
            entry = json.loads(line)
            if entry.get("status") != "built":
                continue
            if entry.get("tile") in ("bucket", "merge"):
                continue
            peak = max(peak, float(entry.get("peak_rss_mb") or 0.0))
    except (OSError, ValueError):
        return 0.0
    return peak


def partial_stats(partial: dict) -> dict:
    """Log counters of one tile partial (cells + blocks)."""
    cells = partial.get("cells", [])
    blocks = partial.get("blocks", [])
    return {
        "footprints": partial.get("footprints"),
        "records": sum(entry["records"] for entry in cells),
        "lines": sum(entry["lines"] for entry in cells + blocks),
        "byte_count": sum(entry["bytes"] for entry in cells + blocks),
    }


# --------------------------------------------------------------------------
# Deterministic helpers
# --------------------------------------------------------------------------

def mix64(value: int) -> int:
    """SplitMix64 finaliser: stable per-ID pseudo-randomness across runs."""
    value = (value + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
    value = ((value ^ (value >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    value = ((value ^ (value >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    return value ^ (value >> 31)


def unit(seed: int, salt: int) -> float:
    return (mix64(seed * 31 + salt) >> 11) / float(1 << 53)


def parse_year(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"(1[0-9]{3}|20[0-9]{2})", value)
    return int(match.group(1)) if match else None


def parse_metres(value: str | None) -> float | None:
    if not value:
        return None
    match = re.match(r"\s*([0-9]+(?:[.,][0-9]+)?)", value)
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


# --------------------------------------------------------------------------
# Geometry
# --------------------------------------------------------------------------

@dataclass
class Box:
    cx: float
    cy: float
    length: float
    width: float
    yaw: float      # long axis angle from east, radians in [0, pi)


def oriented_box(polygon) -> Box:
    rect = polygon.minimum_rotated_rectangle
    coords = list(rect.exterior.coords)[:4]
    if len(coords) < 4:
        minx, miny, maxx, maxy = polygon.bounds
        return Box((minx + maxx) / 2, (miny + maxy) / 2,
                   max(maxx - minx, 0.5), max(maxy - miny, 0.5), 0.0)
    (x0, y0), (x1, y1), (x2, y2) = coords[0], coords[1], coords[2]
    a = math.hypot(x1 - x0, y1 - y0)
    b = math.hypot(x2 - x1, y2 - y1)
    if a >= b:
        length, width, yaw = a, b, math.atan2(y1 - y0, x1 - x0)
    else:
        length, width, yaw = b, a, math.atan2(y2 - y1, x2 - x1)
    centre = rect.centroid
    return Box(centre.x, centre.y, max(length, 0.5), max(width, 0.5),
               yaw % math.pi)


def box_polygon(box: Box):
    from shapely.geometry import Polygon

    c, s = math.cos(box.yaw), math.sin(box.yaw)
    hl, hw = box.length / 2, box.width / 2
    corners = []
    for dl, dw in ((-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)):
        corners.append((box.cx + dl * c - dw * s, box.cy + dl * s + dw * c))
    return Polygon(corners)


def fill_ratio(polygon, boxes: list[Box]) -> float:
    """Intersection-over-union of the footprint and the union of its boxes."""
    from shapely.ops import unary_union

    union = unary_union([box_polygon(b) for b in boxes])
    inter = polygon.intersection(union).area
    total = polygon.union(union).area
    return inter / total if total > 0 else 0.0


def split_polygon(polygon, box: Box, t: float):
    """Cut a footprint across its box long axis at fraction t (0..1)."""
    from shapely.geometry import Polygon

    c, s = math.cos(box.yaw), math.sin(box.yaw)
    big = (box.length + box.width) * 2.0
    offset = (t - 0.5) * box.length
    px, py = box.cx + offset * c, box.cy + offset * s
    # Half-plane "behind" the cut as a large rectangle.
    nx, ny = -s, c
    behind = Polygon([
        (px + nx * big, py + ny * big),
        (px - nx * big, py - ny * big),
        (px - nx * big - c * big, py - ny * big - s * big),
        (px + nx * big - c * big, py + ny * big - s * big),
    ])
    return polygon.intersection(behind), polygon.difference(behind)


def largest_polygon(geometry):
    if geometry.is_empty:
        return None
    if geometry.geom_type == "Polygon":
        return geometry
    parts = [g for g in getattr(geometry, "geoms", []) if g.geom_type == "Polygon"]
    return max(parts, key=lambda g: g.area) if parts else None


def decompose(polygon, max_parts: int = MAX_PARTS) -> tuple[list[Box], float]:
    """Approximate a footprint with ≤max_parts oriented boxes.

    Greedy: start with the minimum rotated rectangle; while the fit is below
    OBB_MIN_FILL, split the worst-fitting part across its long axis at the cut
    that maximises the overall IoU. A box longer than MAX_OBB_LENGTH_M is split
    even when the fit is already good, because the runtime/checker treats a
    single >400 m building record as implausible (spec 0010 P4c: a 913 m OSM
    footprint must become several records); balanced cuts are preferred then.
    """
    parts = [polygon]
    boxes = [oriented_box(polygon)]
    score = fill_ratio(polygon, boxes)
    while len(boxes) < max_parts:
        oversized = [index for index, box in enumerate(boxes)
                     if box.length > MAX_OBB_LENGTH_M]
        if not oversized and score >= OBB_MIN_FILL:
            break
        if oversized:
            worst = max(oversized, key=lambda index: boxes[index].length)
        else:
            fills = [p.area / max(b.length * b.width, 1e-6)
                     for p, b in zip(parts, boxes)]
            worst = int(np.argmin(fills))
        candidates = []
        for t in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
            a, b = split_polygon(parts[worst], boxes[worst], t)
            a, b = largest_polygon(a), largest_polygon(b)
            if a is None or b is None or a.area < 4.0 or b.area < 4.0:
                continue
            candidate_parts = parts[:worst] + [a, b] + parts[worst + 1:]
            candidate_boxes = [oriented_box(p) for p in candidate_parts]
            candidate = fill_ratio(polygon, candidate_boxes)
            candidates.append((candidate, candidate_parts, candidate_boxes,
                               max(box.length for box in candidate_boxes)))
        if not candidates:
            break
        if oversized:
            # Balance the parts: the shortest longest-box first, then the fit.
            best = min(candidates, key=lambda item: (item[3], -item[0]))
        else:
            best = max(candidates, key=lambda item: item[0])
            if best[0] <= score + 0.01:
                break
        score, parts, boxes = best[0], best[1], best[2]
    return boxes, score


def triangulate(polygon) -> tuple[list[list[tuple[float, float]]], list[tuple[int, int, int]]]:
    """Rings (outer first, counter-clockwise) and constrained triangles.

    A merged far-LOD block piece can be self-intersecting after the buffer/union
    of two footprints that overlap in the cadastre; GEOS then raises
    ``IllegalStateException`` instead of triangulating it. Repair the polygon and
    use its largest valid part (or, if the repair yields no polygon, its convex
    hull) rather than failing a whole 64 km tile. Valid polygons are untouched,
    so every existing bundle is byte-identical.
    """
    import shapely

    try:
        return _triangulate(polygon)
    except shapely.errors.GEOSException:
        fixed = shapely.make_valid(polygon)
        polygons = [part for part in shapely.get_parts(fixed)
                    if part.geom_type == "Polygon" and part.area > 0]
        target = max(polygons, key=lambda part: part.area) if polygons \
            else polygon.convex_hull
        return _triangulate(target)


def _triangulate(polygon) -> tuple[list[list[tuple[float, float]]], list[tuple[int, int, int]]]:
    import shapely
    from shapely.geometry.polygon import orient

    polygon = orient(polygon, 1.0)
    rings = [list(polygon.exterior.coords)[:-1]]
    rings += [list(r.coords)[:-1] for r in polygon.interiors]
    index = {}
    for ring in rings:
        for point in ring:
            index.setdefault((round(point[0], 3), round(point[1], 3)), len(index))
    flat = [p for ring in rings for p in ring]
    lookup = {}
    for i, (x, y) in enumerate(flat):
        lookup.setdefault((round(x, 3), round(y, 3)), i)
    triangles = []
    result = shapely.constrained_delaunay_triangles(polygon)
    for tri in getattr(result, "geoms", []):
        ids = []
        for x, y in list(tri.exterior.coords)[:3]:
            key = (round(x, 3), round(y, 3))
            if key not in lookup:
                break
            ids.append(lookup[key])
        if len(ids) == 3:
            triangles.append(tuple(ids))
    return rings, triangles


# --------------------------------------------------------------------------
# Era rules and classification
# --------------------------------------------------------------------------

@dataclass
class Footprint:
    id: int                  # osmium area id × 8 + outer-ring index
    tags: dict
    polygon: object          # shapely Polygon, local metres
    output_polygon: object = None   # simplified polygon whose centroid keys the cell
    settlement: str = "rural"
    ghsl: float = 0.0
    landuse_kinds: tuple = ()   # landuse polygons containing the centroid
    in_farmyard: bool = False
    core_distance: float = float("inf")   # metres to the nearest city/town node
    core_kind: str = ""                   # "city"/"town" of that node
    core_name: str = ""                   # OSM name of that node (levels_core)
    neighbours: int = 0
    water_reason: str = ""                  # 1944 water / reclaimed land (opt-in)
    reason: str = ""
    archetype: str = ""
    eave: float = 0.0
    source_index: int = 0            # position in the global OSM read sequence
    order_key: tuple = (0, 0)        # (100 m cell first source index, position)


def footprint_osm_source(footprint_id: int) -> tuple[str, int]:
    """Decode ``footprint_id`` back to ``("way" | "relation", osm_id)``.

    ``read_osm`` and ``_bucket_stream`` pack ``footprint_id = (area_id << 3) |
    ring_index`` (up to ``MAX_OUTER_RINGS = 8`` outer rings), and libosmium
    encodes ``Area.id`` as ``(way_id << 1) | 0`` for a closed way
    (``area.from_way() == True``) and ``(relation_id << 1) | 1`` for a
    multipolygon relation (``area.from_way() == False``).
    """
    area_id = footprint_id >> 3
    return ("relation" if (area_id & 1) else "way", area_id >> 1)


def keep_reason(tags: dict, era: dict, footprint_id: int | None = None) -> str | None:
    keep = era["keep"]
    # R19: a few genuine 1944 hangars/technical buildings have no `building`
    # class, name, date or heritage tag in OSM (RAF Drem's five C-type sheds,
    # Leuchars's main hangars). The pinned PBF ids are the only data handle;
    # the list is opt-in (absent = off) and must be re-checked on a repin.
    ids = keep.get("osm_ids")
    if ids and footprint_id is not None and (footprint_id >> 3) in ids:
        return "osm_id"
    for key in keep.get("tags", []):
        if key in tags and tags[key] != "no":
            return f"tag:{key}"
    if tags.get("building") in keep.get("building", []):
        return f"building:{tags['building']}"
    if tags.get("amenity") in keep.get("amenity", []):
        return f"amenity:{tags['amenity']}"
    if tags.get("man_made") in keep.get("man_made", []):
        return f"man_made:{tags['man_made']}"
    if tags.get("military") in keep.get("military", []):
        return f"military:{tags['military']}"
    year = parse_year(tags.get("start_date") or tags.get("building:start_date"))
    if year is not None and year <= keep.get("max_start_date", 1944):
        return "start_date"
    return None


def _outside_core(fp: Footprint, slabs: dict) -> bool:
    """True when the footprint lies outside the nearest city/town historic core."""
    radius = float(slabs.get("core_radius_m", {}).get(fp.core_kind, 0.0))
    return fp.core_distance > radius


def prepare_era_sites(era: dict, theatre: Theatre) -> None:
    """Project the era file's site circles once per build (spec 0010 R04).

    ``[drop.new_towns]`` and ``[drop.post_war_airports]`` hold WGS84 lat/lon
    (human-checkable, like the region comment) and radii in metres. The era
    rules test footprints in local metres, so each site is projected with the
    same CRS as the OSM geometry and gains ``east_m``/``north_m``. Absent
    tables are untouched, so regions without them are unaffected.
    """
    for table in (era.get("drop", {}).get("new_towns"),
                  era.get("drop", {}).get("post_war_estates"),
                  era.get("drop", {}).get("post_war_airports"),
                  era.get("drop", {}).get("post_war_heritage"),
                  era.get("drop", {}).get("reclaimed_land")):
        if not table:
            continue
        for site in table.get("site", []):
            xs, ys = project(theatre, np.asarray([site["lon"]], dtype=np.float64),
                             np.asarray([site["lat"]], dtype=np.float64))
            site["east_m"] = float(xs[0])
            site["north_m"] = float(ys[0])


def _site_at(fp: Footprint, sites) -> dict | None:
    """The first site circle containing the footprint centroid.

    A ``keep_core_m`` circle protects the footprint outright, even when another
    site's wider circle also contains it (Basildon's 5.2 km circle overlaps
    Pitsea's old core; the core must survive).
    """
    centre = fp.polygon.centroid
    hit = None
    for site in sites:
        dx = centre.x - float(site["east_m"])
        dy = centre.y - float(site["north_m"])
        distance2 = dx * dx + dy * dy
        if distance2 > float(site["radius_m"]) ** 2:
            continue
        core = float(site.get("keep_core_m", 0.0))
        if core > 0.0 and distance2 <= core * core:
            return None          # the pre-war village/town core survives
        if hit is None:
            hit = site
    return hit


def point_water_reason(x: float, y: float, height: float, era: dict,
                       mask=None) -> str | None:
    """Why a point is 1944 water (the opt-in ``[drop.water_1944]`` rule).

    Absent table = off. The shared polder mask decides class-2 water (sea,
    lakes, rivers, and the two June 1944 IJsselmeer overrides) and class-1 land;
    an unknown cell falls back to the height rule. The mask is loaded lazily and
    only when the rule is enabled, so regions without the table never open it.
    """
    table = era.get("drop", {}).get("water_1944")
    if not table:
        return None
    if mask is None:
        mask = water_mask.load(WATER_MASK_PATH)
    if mask is not None:
        water_class = mask.class_at(x, y)
        if water_class == water_mask.WaterClass.WATER:
            return "water_1944"
        if water_class == water_mask.WaterClass.LAND:
            return None
    value = height() if callable(height) else height
    return "water_1944" if value <= float(table.get("fallback_height_m", 0.5)) else None


def point_reclaimed_reason(x: float, y: float, era: dict) -> str | None:
    """Why a point lies on post-war reclaimed land (opt-in).

    Circles from ``[drop.reclaimed_land]`` are projected once by
    ``prepare_era_sites``. Absent table = off.
    """
    sites = era.get("drop", {}).get("reclaimed_land", {}).get("site", [])
    for site in sites:
        dx = x - float(site["east_m"])
        dy = y - float(site["north_m"])
        if dx * dx + dy * dy <= float(site["radius_m"]) ** 2:
            return "reclaimed_land"
    return None


def water_exempt(tags: dict, era: dict) -> bool:
    """A period structure that legitimately stands on 1944 water.

    The Afsluitdijk (1932) crosses the IJsselmeer on a dike whose 125 m WBM
    cells read as water; a pre-war dated building on a dike or lock is period
    fabric too. Only the water rule uses this; the reclaimed-land rule has no
    pre-war exceptions (no 1944 structure stood on land that did not exist).
    """
    table = era.get("drop", {}).get("water_1944") or {}
    year = parse_year(tags.get("start_date") or tags.get("opening_date")
                      or tags.get("building:start_date"))
    if year is not None and year <= era.get("year", 1944):
        return True
    name = tags.get("name", "").lower()
    return any(word.lower() in name for word in table.get("keep_name_contains", []))


def mark_water(footprints: list[Footprint], era: dict, sample_height) -> None:
    """Set ``Footprint.water_reason`` for the opt-in water/reclaimed rules.

    Uses each footprint's representative point (playbook §7: a concave
    footprint's centroid can lie outside the polygon). Called from
    ``build_footprints`` only when a table is present, so absent tables leave
    every earlier region byte-identical.
    """
    water = era.get("drop", {}).get("water_1944")
    reclaimed = era.get("drop", {}).get("reclaimed_land")
    if (not water and not reclaimed) or not footprints or sample_height is None:
        return
    mask = water_mask.load(WATER_MASK_PATH) if water else None
    for fp in footprints:
        if water_exempt(fp.tags, era):
            continue
        point = fp.polygon.representative_point()
        reason = point_reclaimed_reason(point.x, point.y, era)
        if reason is None and water:
            reason = point_water_reason(
                point.x, point.y, lambda: sample_height(point.x, point.y), era, mask)
        fp.water_reason = reason or ""


def post_war_site_reason(fp: Footprint, era: dict) -> str | None:
    """Why a footprint belongs to a post-war new town or airport (spec 0010 R04).

    Both tables are opt-in: without them every region keeps the previous output
    byte for byte. The rules run after the ``start_date``/``levels`` drops, so
    an explicitly dated post-war building is already gone and a pre-war dated
    building was kept by ``[keep]``; this rule only handles the undated mass
    that OSM rarely dates (a 1950s Crawley semi has no ``start_date``).

    * ``[drop.new_towns]`` drops every footprint inside a site circle outside
      the site's ``keep_core_m`` (the old settlement around the given point).
    * ``[drop.post_war_estates]`` does the same for post-war overspill estates
      with no old core inside them (``keep_core_m = 0``).
    * ``[drop.post_war_airports]`` drops only footprints whose ``aeroway`` tag
      is in the site's list (a terminal or hangar), so the wartime airfields
      that are the game's bases survive. ``keep_name_contains`` protects a
      genuine pre-war building such as Gatwick's Beehive terminal.
    """
    drop = era["drop"]
    for table, reason in (("new_towns", "new_town"),
                          ("post_war_estates", "estate")):
        sites = drop.get(table)
        if sites and _site_at(fp, sites.get("site", [])):
            return reason
    airports = drop.get("post_war_airports")
    if airports:
        site = _site_at(fp, airports.get("site", []))
        if site is not None:
            aeroway = fp.tags.get("aeroway", "")
            kinds = site.get("aeroway", airports.get("aeroway", []))
            # Terminals are usually `aeroway=terminal`; some countries map the
            # terminal mass as `building=transportation` instead (Munich MUC,
            # Vienna Schwechat), so an optional `building` list adds those
            # classes. Absent key = only `building=hangar` (earlier regions are
            # byte-identical).
            building = fp.tags.get("building", "")
            building_kinds = site.get("building", airports.get("building", ["hangar"]))
            if (kinds and aeroway not in kinds
                    and building not in building_kinds
                    and building != "hangar"):
                return None
            keep = site.get("keep_name_contains",
                            airports.get("keep_name_contains", []))
            name = fp.tags.get("name", "").lower()
            if any(word.lower() in name for word in keep):
                return None
            return "airport"
    return None


def osm_drop_reason(fp: Footprint, era: dict) -> str | None:
    """Drop specific diagnosed post-war buildings by real OSM way/relation id.

    Opt-in ``[drop] osm_ways = [...]`` and ``[drop] osm_relations = [...]``
    (absent or empty = off, so regions without the keys stay byte-identical).
    Uses human-checkable OSM way/relation ids (openstreetmap.org/way/<id> or
    /relation/<id>), not libosmium's shifted area ids, and matches every outer
    ring of the object. Runs before ``[keep]`` so a rebuilt church
    (``amenity=place_of_worship``) or post-war memorial (``historic=memorial``)
    can be removed without widening a heuristic rule.
    """
    drop = era["drop"]
    ways = drop.get("osm_ways")
    relations = drop.get("osm_relations")
    if not ways and not relations:
        return None
    kind, osm_id = footprint_osm_source(fp.id)
    if kind == "way":
        if ways and osm_id in ways:
            return "osm_way"
    elif relations and osm_id in relations:
        return "osm_relation"
    return None


def post_war_heritage_reason(fp: Footprint, era: dict) -> str | None:
    """Why a modern heritage-listed building is still post-war (opt-in).

    ``[drop.post_war_heritage]`` exists for the few post-war buildings that
    carry ``heritage``/``historic`` and therefore survive every other rule
    through ``[keep]`` (Bonn's 1969 Langer Eugen, a 115 m government high-rise
    listed as a monument). It runs before ``[keep]``, like the water rule, but
    only inside the listed circles and only for footprints whose levels or
    mapped height reach the table's thresholds, so the Gronau villas and the
    1949 provisional parliament in the same quarter stay. Absent table = off.
    """
    table = era["drop"].get("post_war_heritage")
    if not table:
        return None
    tags = fp.tags
    if "heritage" not in tags and "historic" not in tags:
        return None
    building = tags.get("building", "yes")
    if building in table.get("keep_building", []):
        return None
    kinds = table.get("building", [])
    if kinds and building not in kinds:
        return None
    levels = parse_metres(tags.get("building:levels"))
    height = parse_metres(tags.get("height"))
    min_levels = float(table.get("min_levels", 5))
    min_height = float(table.get("min_height_m", 30))
    if not ((levels is not None and levels >= min_levels)
            or (height is not None and height >= min_height)):
        return None
    centre = fp.polygon.centroid
    for site in table.get("site", []):
        dx = centre.x - float(site["east_m"])
        dy = centre.y - float(site["north_m"])
        if dx * dx + dy * dy <= float(site["radius_m"]) ** 2:
            return "post_war_heritage"
    return None


def levels_cap(fp: Footprint, drop: dict) -> float:
    """Storey cap: ``max_levels``, or ``levels_core.max_levels`` in the core.

    ``[drop.levels_core]`` is opt-in. It sets the cap for footprints whose
    nearest city/town node is named in ``names`` and lies within ``radius_m``,
    so inner London's period 6-8 storey blocks survive without letting 1970s
    town-centre blocks through in Canterbury or Oxford (R04 raises); R26 lowers
    it for the Athens basin, whose 1944 stock is 2-4 storeys.
    """
    cap = float(drop.get("max_levels", 6))
    core = drop.get("levels_core")
    if core and fp.core_name in core.get("names", []) \
            and fp.core_distance <= float(core.get("radius_m", 0.0)):
        return float(core.get("max_levels", cap))
    return cap


def is_modern_slab(fp: Footprint, era: dict) -> bool:
    """A post-war slab/tower block outside the historic core (spec 0009 item 5).

    ``[drop.modern_slabs]`` is opt-in: without the table every region keeps the
    old output byte for byte. Length/levels come from the footprint's oriented
    box, so the test is on the real bar/tower plan, not its area. Industrial,
    railway and port zones belong to ``modern_halls`` instead: a 100 m goods
    shed is not a slab.
    """
    slabs = era["drop"].get("modern_slabs")
    if not slabs:
        return False
    tags = fp.tags
    building = tags.get("building", "yes")
    if building not in slabs.get("building", []):
        return False
    # R19 escape hatch (data-driven, absent = off): a long period hangar or
    # works mapped `building=yes` is not a post-war slab. The same tag/name
    # escapes as `modern_halls`; the airport circles still drop modern hangars.
    if any(key in tags and tags[key] != "no"
           for key in slabs.get("keep_tags", [])):
        return False
    if building in slabs.get("keep_building", []):
        return False
    name = tags.get("name", "").lower()
    if any(word.lower() in name for word in slabs.get("keep_name_contains", [])):
        return False
    if set(fp.landuse_kinds) & {"industrial", "railway", "port", "harbour"}:
        return False
    if not _outside_core(fp, slabs):
        return False
    min_length = float(slabs.get("min_length_m", 60))
    any_length = float(slabs.get("length_any_levels_m", 90))
    # A mapped height above the period ceiling is a tower whatever its plan.
    # Paris needs this branch for the few La Défense/Créteil towers that carry
    # no `building:levels`; it is off unless a region sets `min_height_m`.
    min_height = float(slabs.get("min_height_m", 0.0))
    if min_height > 0.0:
        height = parse_metres(tags.get("height"))
        if height is not None and height >= min_height:
            return True
    # Cheap prefilter: an OBB is never longer than the bounding-box diagonal.
    bounds = fp.polygon.bounds
    diagonal = math.hypot(bounds[2] - bounds[0], bounds[3] - bounds[1])
    lengths = [v for v in (min_length, any_length) if v > 0]
    if not lengths:
        return False
    shortest = min(lengths)
    if diagonal < shortest:
        return False
    length = oriented_box(fp.polygon).length
    if any_length > 0 and length >= any_length:
        return True
    if min_length <= 0 or length < min_length:
        return False
    levels = parse_metres(tags.get("building:levels"))
    if levels is not None and levels >= float(slabs.get("min_levels", 5)):
        return True
    return building in slabs.get("level_implied", [])


def _hall_kept(fp: Footprint, era: dict, halls: dict) -> bool:
    """Period/port/railway/mill escapes for the modern-hall rule."""
    tags = fp.tags
    for key in halls.get("keep_tags", []):
        if key in tags and tags[key] != "no":
            return True
    if tags.get("building") in halls.get("keep_building", []):
        return True
    if set(halls.get("keep_landuse", [])) & set(fp.landuse_kinds):
        return True
    if tags.get("man_made") in halls.get("keep_man_made", []):
        year = parse_year(tags.get("start_date") or tags.get("building:start_date"))
        if year is not None and year <= era.get("year", 1944):
            return True
    name = tags.get("name", "").lower()
    if any(word.lower() in name for word in halls.get("keep_name_contains", [])):
        return True
    return False


def hall_candidate(fp: Footprint, halls: dict) -> bool:
    """A footprint large enough and in a modern employment zone or tag class."""
    if fp.polygon.area < float(halls.get("min_area_m2", 2500)):
        return False
    tags = fp.tags
    zone = bool(set(halls.get("landuse", [])) & set(fp.landuse_kinds))
    tagged = tags.get("building", "yes") in halls.get("building", [])
    return zone or tagged


def is_modern_hall(fp: Footprint, era: dict) -> bool:
    """A large modern industrial/commercial hall (spec 0009 item 5).

    ``[drop.modern_halls]`` is opt-in. The zone test uses the landuse polygons
    read from OSM (industrial/railway/port/harbour as well as retail/commercial)
    and the tag test catches tagged halls outside a mapped zone.
    """
    halls = era["drop"].get("modern_halls")
    if not halls or not hall_candidate(fp, halls):
        return False
    return not _hall_kept(fp, era, halls)


def tag_drop_reason(fp: Footprint, era: dict) -> str | None:
    """Drop footprints matching opt-in ``[drop]`` tag lists before ``[keep]``.

    Absent or empty lists are off, so earlier regions stay byte-identical.
    Used in North Africa to drop unauthored ancient pyramids, ruins, temples,
    archaeological sites and ancient tombs so GLO-90 desert mounds show cleanly
    instead of generic boxy buildings while preserving period Islamic tombs
    (Cairo's City of the Dead).
    """
    drop = era["drop"]
    tags = fp.tags
    historic_drop = drop.get("historic")
    if historic_drop and tags.get("historic") in historic_drop:
        return f"drop_historic:{tags['historic']}"
    building_drop = drop.get("building")
    if building_drop and tags.get("building") in building_drop:
        return f"drop_building:{tags['building']}"
    tomb_drop = drop.get("tomb")
    if tomb_drop and tags.get("tomb") in tomb_drop:
        return f"drop_tomb:{tags['tomb']}"
    civ_drop = drop.get("historic_civilization")
    if civ_drop and tags.get("historic:civilization") in civ_drop:
        return f"drop_civ:{tags['historic:civilization']}"
    man_made_drop = drop.get("man_made")
    if man_made_drop and tags.get("man_made") in man_made_drop:
        return f"drop_man_made:{tags['man_made']}"
    if drop.get("floating") and tags.get("floating") == "yes":
        return "drop_floating"
    return None


def drop_reason(fp: Footprint, era: dict) -> str | None:
    """Return why a footprint is dropped, or None to keep it."""
    tags = fp.tags
    drop = era["drop"]
    area = fp.polygon.area
    if area < drop.get("min_area_m2", 25):
        return "tiny"
    # 1944 water and post-war reclaimed land run before [keep]: a Flevoland
    # `building=farm` must not survive through the farm protection.
    if fp.water_reason:
        return fp.water_reason
    # Explicit per-id post-war overrides run before [keep] (and before the
    # heuristic heritage circle): a demolished-and-rebuilt church or a post-war
    # memorial tagged `historic=memorial` would otherwise survive via [keep].
    osm_drop = osm_drop_reason(fp, era)
    if osm_drop:
        return osm_drop
    # A modern heritage-listed tower also runs before [keep] (opt-in, R07):
    # without this, `heritage` protects Bonn's 1969 Langer Eugen forever.
    heritage = post_war_heritage_reason(fp, era)
    if heritage:
        return heritage
    tag_drop = tag_drop_reason(fp, era)
    if tag_drop:
        return tag_drop
    if keep_reason(tags, era, fp.id):
        return None
    year = parse_year(tags.get("start_date") or tags.get("building:start_date"))
    if year is not None and year >= drop.get("min_start_date", 1945):
        return "start_date"
    levels = parse_metres(tags.get("building:levels"))
    if levels is not None and levels > levels_cap(fp, drop):
        return "levels"
    building = tags.get("building", "yes")
    halls = drop.get("modern_halls")
    # A period railway/port/mill building that happens to be a large modern-tag
    # candidate (e.g. a 3,000 m2 building=warehouse goods shed) is exempt from
    # both the modern-type area thresholds and the hall rule, but still goes
    # through landuse/GHSL/settlement below (spec 0009 era tuning).
    exempt_hall = bool(halls) and hall_candidate(fp, halls) and _hall_kept(fp, era, halls)
    if not exempt_hall:
        for rule in drop.get("large_modern", []):
            if building == rule["building"] and area >= rule["area_m2"]:
                return f"modern:{building}"
    if is_modern_slab(fp, era):
        return "slab"
    if halls and not exempt_hall and hall_candidate(fp, halls):
        return "halls"
    landuse = set(drop.get("landuse", ["retail", "commercial"]))
    if landuse & set(fp.landuse_kinds):
        # A named period work can sit inside a modern retail/commercial landuse
        # polygon (Turin's Ex Fiat Lingotto is in `landuse=commercial`). The
        # escape is data-driven and absent by default, so earlier regions are
        # byte-identical; it only skips this one drop and the GHSL/settlement
        # rules below still apply.
        name = tags.get("name", "").lower()
        if not any(word.lower() in name
                   for word in drop.get("landuse_keep_name_contains", [])):
            return "landuse"
    site_reason = post_war_site_reason(fp, era)
    if site_reason:
        return site_reason
    ghsl = era["ghsl"]
    # R19 data-driven escapes for period airfield/works buildings outside the
    # 1975 built-up mask (RAF Leuchars/Kinloss hangars, Rosyth/Clydebank works,
    # East Fortune's control tower). Absent keys = off, so earlier regions are
    # byte-identical; the post-war airport circles above still drop the modern
    # terminals/hangars before this point.
    if any(key in tags and tags[key] != "no"
           for key in ghsl.get("keep_tags", [])):
        return None
    if tags.get("building") in ghsl.get("keep_building", []):
        return None
    name = tags.get("name", "").lower()
    if any(word.lower() in name for word in ghsl.get("keep_name_contains", [])):
        return None
    if fp.ghsl >= ghsl.get("built_fraction", 0.15):
        return None
    if fp.settlement != "rural":
        return None
    if fp.in_farmyard:
        return None
    cluster = ghsl.get("farmstead_cluster", {})
    if cluster.get("min_buildings", 2) <= fp.neighbours + 1 <= cluster.get("max_buildings", 12):
        return None
    return "ghsl"


def classify(fp: Footprint) -> str:
    t = fp.tags
    building = t.get("building", "yes")
    historic = t.get("historic", "")
    castle_type = t.get("castle_type", "")
    area = fp.polygon.area
    levels = parse_metres(t.get("building:levels"))
    if historic == "castle" or building == "castle":
        if castle_type in ("palace", "stately", "manor", "chateau"):
            return "chateau"
        if castle_type in ("fortress", "defensive", "citadel", "castrum"):
            return "castle"
        return "chateau" if area < 2500 and castle_type == "" and "name" in t else "castle"
    if historic in ("manor",) or building == "manor":
        return "manor"
    if historic in ("fort", "bunker") or t.get("military") == "bunker":
        return "fort"
    if building == "cathedral":
        return "cathedral"
    if historic == "monastery" or building == "monastery" or t.get("amenity") == "monastery":
        return "abbey"
    if building in ("church", "chapel") or t.get("amenity") == "place_of_worship":
        return "chapel" if building == "chapel" or area < 150 else "church"
    man_made = t.get("man_made", "")
    if man_made == "lighthouse":
        return "lighthouse"
    if man_made == "water_tower" or building == "water_tower":
        return "water_tower"
    if man_made == "windmill" or building == "windmill":
        return "windmill"
    if man_made == "chimney":
        return "chimney"
    if building == "hangar" or t.get("aeroway") == "hangar":
        return "hangar"
    if building in ("train_station", "transportation") or t.get("railway") == "station":
        return "station"
    if building in ("industrial", "warehouse", "factory", "manufacture"):
        return "industrial"
    if building in ("barn", "farm_auxiliary", "cowshed", "stable", "sty"):
        return "barn"
    if building in ("shed", "hut", "outbuilding"):
        return "shed"
    if building == "farm":
        return "farmhouse"
    rank = SETTLEMENT_RANK[fp.settlement]
    if fp.settlement == "rural" or fp.in_farmyard:
        if area > 350:
            return "barn"
        return "shed" if area < 45 else "farmhouse"
    if area < 40:
        return "shed"
    if building == "apartments" or (levels is not None and levels >= 4):
        return "apartment"
    if rank >= 3 and (building in ("terrace", "residential", "yes", "house", "commercial",
                                   "retail", "civic", "public", "office")):
        return "townhouse" if area < 600 else "apartment" if area < 1500 else "industrial"
    if area > 500 and rank <= 2:
        return "barn"
    return "house"


# Region data (per-archetype eave/roof mix/pitch and the global roof:shape tag
# map) lives in tools/mapgen/era/<region>.toml; only algorithm constants stay here.
VARIANTS = 8


def archetype_defaults(era: dict) -> tuple[dict, dict]:
    """Parse the era file's ``[archetypes.*]`` and ``[roof_tags]`` tables.

    Returns ``(defaults, roof_tags)`` where ``defaults[archetype]`` is
    ``(eave_m, roofs, (pitch_lo, pitch_hi))``. Fails loudly on a missing or
    malformed table so a new region cannot silently build with wrong defaults.
    """
    tables = era.get("archetypes", {})
    defaults = {}
    for name in ARCHETYPES:
        table = tables.get(name)
        if table is None:
            raise SystemExit(f"era rules: no [archetypes.{name}] table "
                             f"({len(ARCHETYPES)} archetypes required)")
        try:
            eave = float(table["eave_m"])
            roofs = tuple(table["roofs"])
            pitch_lo, pitch_hi = (int(value) for value in table["pitch"])
        except (KeyError, TypeError, ValueError) as exc:
            raise SystemExit(f"era rules: [archetypes.{name}] is incomplete or "
                             f"malformed ({exc})") from None
        if not roofs:
            raise SystemExit(f"era rules: [archetypes.{name}] roofs is empty")
        for roof in roofs:
            if roof not in ROOFS:
                raise SystemExit(f"era rules: [archetypes.{name}] roof {roof!r} "
                                 f"is not in structures_common.ROOFS")
        if pitch_lo > pitch_hi:
            raise SystemExit(f"era rules: [archetypes.{name}] pitch "
                             f"{pitch_lo} > {pitch_hi}")
        defaults[name] = (eave, roofs, (pitch_lo, pitch_hi))

    roof_tags = {}
    for tag, roof in era.get("roof_tags", {}).items():
        if roof not in ROOFS:
            raise SystemExit(f"era rules: [roof_tags] {tag} = {roof!r} "
                             f"is not in structures_common.ROOFS")
        roof_tags[tag] = roof
    return defaults, roof_tags


def heights_and_roof(fp: Footprint, archetype: str, box: Box,
                     defaults: dict, roof_tags: dict,
                     era: dict | None = None) -> tuple[float, str, int]:
    eave_default, roofs, (pitch_lo, pitch_hi) = defaults[archetype]
    t = fp.tags
    seed = fp.id
    roof = roof_tags.get(t.get("roof:shape", ""), "")
    if not roof:
        roof = roofs[int(unit(seed, 1) * len(roofs)) % len(roofs)]
        # Large footprints cannot carry a single pitched roof plausibly.
        if roof in ("gable", "hip", "half_hip") and box.width > 22 and archetype in (
                "industrial", "apartment", "townhouse"):
            roof = "flat" if archetype == "apartment" else "sawtooth"
    pitch = int(round(pitch_lo + (pitch_hi - pitch_lo) * unit(seed, 2)))
    if roof == "flat":
        pitch = 0
    height = parse_metres(t.get("height"))
    levels = parse_metres(t.get("building:levels"))
    pyramid_from_ground = bool(
        (era or {}).get("heights", {}).get("pyramid_from_ground", False))
    is_pyramid_monument = (
        roof == "pyramid"
        and (t.get("roof:shape") == "pyramidal"
             or t.get("tomb") == "pyramid"
             or t.get("building") in ("pyramid", "pyramide"))
    )
    if pyramid_from_ground and is_pyramid_monument:
        if height is not None and 2.0 <= height <= 160.0:
            eave = min(2.5, height)
            half_span = max(min(box.width, box.length) * 0.5, 0.5)
            pitch = min(max(int(round(math.degrees(
                math.atan2(max(height - eave, 0.5), half_span)))), 15), 75)
        else:
            eave = min(2.5, eave_default)
        return min(eave, 127.0), roof, pitch
    if height is not None and 2.0 <= height <= 160.0:
        roof_height = 0.0 if roof == "flat" else min(
            box.width * 0.5 * math.tan(math.radians(pitch)), height * 0.45)
        eave = max(2.5, height - roof_height)
    elif levels is not None and 1 <= levels <= 30:
        eave = levels * 3.0 + 0.6
    else:
        eave = eave_default * (0.85 + 0.3 * unit(seed, 3))
    return min(eave, 127.0), roof, pitch


def tower_box(box: Box, archetype: str, seed: int) -> Box:
    """Bell tower at the west end of a church nave (churches face east)."""
    side = min(box.width * (0.9 if archetype == "cathedral" else 0.75),
               12.0 if archetype == "cathedral" else 7.5)
    side = max(side, 3.5)
    c, s = math.cos(box.yaw), math.sin(box.yaw)
    # Pick the end of the long axis that lies further west.
    sign = -1.0 if c >= 0 else 1.0
    offset = box.length / 2 - side / 2
    return Box(box.cx + sign * offset * c, box.cy + sign * offset * s, side, side, box.yaw)


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------

def project(theatre: Theatre, lons: np.ndarray, lats: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    from rasterio.warp import transform

    xs, ys = transform("EPSG:4326", theatre.crs, lons.tolist(), lats.tolist())
    return (np.asarray(xs) - theatre.origin_e, np.asarray(ys) - theatre.origin_n)


def read_osm(theatre: Theatre, pbfs: Path | list[Path],
             cache_dir: Path | None = None, *, fill: bool = False):
    """Collect buildings, places and relevant landuse polygons inside the bounds.

    ``pbfs`` is one extract or an ordered list (priority order). Objects present
    in several overlapping Geofabrik extracts are kept once, from the first
    extract that contains them: buildings by footprint id (area id × 8 + outer
    ring), landuse by area id, places by node id. Otherwise each file is read in
    its own iteration order, so a single extract reproduces the old output.

    Large inputs use the disk-backed node index (spec 0010 P4c); the tiled
    build uses the streaming pass instead of this list-returning reader.
    """
    import osmium
    from structure_fill import AREA_KEYS, excluded_area

    west, south, east, north = theatre.wgs84_bounds()

    def inside(lon: float, lat: float) -> bool:
        return west <= lon <= east and south <= lat <= north

    buildings = []      # (area id, tags, [outer lon/lat], [[inner lon/lat]...])
    landuse = []        # (kind, outer, inners)
    places = []         # (kind, lon, lat, name)
    seen_buildings, seen_landuse, seen_places = set(), set(), set()
    cache = cache_dir if cache_dir is not None else CACHE
    for pbf in pbf_paths(pbfs):
        # A fresh index per extract: pyosmium truncates sparse_file_array per
        # FileProcessor, so one shared index lost nodes from the second PBF.
        storage, index_path = location_storage(cache, [pbf])
        try:
            area_keys = ("building", *AREA_KEYS) if fill else ("building", "landuse")
            processor = (osmium.FileProcessor(str(pbf))
                         .with_locations(storage=storage)
                         .with_areas(osmium.filter.KeyFilter(*area_keys))
                         .with_filter(osmium.filter.KeyFilter(*area_keys, "place")))
            for obj in processor:
                if obj.is_node():
                    if obj.id in seen_places:
                        continue
                    kind = obj.tags.get("place")
                    if kind in ("city", "town", "village", "hamlet") and inside(
                            obj.location.lon, obj.location.lat):
                        seen_places.add(obj.id)
                        places.append((kind, obj.location.lon, obj.location.lat,
                                       obj.tags.get("name", "")))
                    continue
                if not obj.is_area():
                    continue
                tags = dict(obj.tags)
                is_building = "building" in tags and tags["building"] != "no"
                kind = tags.get("landuse")
                if kind not in LANDUSE_KINDS:
                    kind = excluded_area(tags) if fill else None
                if not is_building and kind is None:
                    continue
                if not is_building:
                    if obj.id in seen_landuse:
                        continue
                    seen_landuse.add(obj.id)
                for ring_index, outer in enumerate(obj.outer_rings()):
                    first = outer[0]
                    if not inside(first.lon, first.lat) or ring_index >= MAX_OUTER_RINGS:
                        break
                    ring = [(n.lon, n.lat) for n in outer]
                    inners = [[(n.lon, n.lat) for n in inner]
                              for inner in obj.inner_rings(outer)]
                    if is_building:
                        # Footprint id = area id × 8 + outer ring: unique per polygon.
                        footprint_id = (obj.id << 3) | ring_index
                        if footprint_id in seen_buildings:
                            continue
                        seen_buildings.add(footprint_id)
                        buildings.append((footprint_id, tags, ring, inners))
                    else:
                        landuse.append((kind, ring, inners))
        finally:
            if index_path is not None:
                index_path.unlink(missing_ok=True)
    return buildings, landuse, places


def projected_rings(theatre: Theatre, items, ring_index: int, inner_index: int):
    """Project every item's rings in one batched call.

    Returns one ``[outer, inner, ...]`` list per item, coordinates in local
    metres. Projection is elementwise, so a subset of items yields exactly the
    same coordinates as the whole list; the tiled build buckets these local
    rings instead of re-projecting per tile (spec 0010 P4a).
    """
    lons, lats, spans = [], [], []
    for item in items:
        rings = [item[ring_index]] + list(item[inner_index])
        item_spans = []
        for ring in rings:
            start = len(lons)
            lons.extend(p[0] for p in ring)
            lats.extend(p[1] for p in ring)
            item_spans.append((start, len(lons)))
        spans.append(item_spans)
    xs, ys = project(theatre, np.asarray(lons), np.asarray(lats))
    return [[list(zip(xs[a:b], ys[a:b])) for a, b in item_spans]
            for item_spans in spans]


def polygons_from_rings(ring_sets):
    """Build shapely polygons from local-metres ``[outer, inner, ...]`` rings."""
    from shapely.geometry import Polygon
    from shapely.validation import make_valid

    polygons = []
    for rings in ring_sets:
        try:
            polygon = Polygon(rings[0], [r for r in rings[1:] if len(r) >= 4])
            if not polygon.is_valid:
                polygon = largest_polygon(make_valid(polygon))
        except Exception:  # noqa: BLE001 - degenerate OSM ring
            polygon = None
        polygons.append(polygon)
    return polygons


def to_polygons(theatre: Theatre, items, ring_index: int, inner_index: int):
    """Project all rings in one batched call and build shapely polygons."""
    return polygons_from_rings(projected_rings(theatre, items, ring_index, inner_index))


GHSL_RESOLUTION_M = 100.0
GHSL_CRS = "ESRI:54009"          # GHSL Mollweide, 100 m tiles
GHSL_NODATA = 65535


def _ghsl_samples(theatre: Theatre, paths: list[Path], xs, ys,
                  offsets=((0.0, 0.0),), *, pixel_only: bool = False) -> np.ndarray:
    """Built-up fractions sampled at ``xs, ys`` plus every metre offset.

    Returns an array shaped ``(len(offsets), len(xs))``. A warp's approximation
    depends on the destination window, so warping the mask made it change with
    the region's extent (and differed between neighbouring regions). Sampling
    each point in the ESRI:54009 source instead keeps the value for a building
    identical whichever region builds it.

    Each tile is read once, windowed to the read bounds transformed to
    ESRI:54009 (+2 pixels). A point's value is the max over the 3×3 source
    pixels around its pixel (a building at a mask edge counts as inside),
    nodata → 0, over 10,000 m² and clipped; overlapping tiles take the max.
    """
    xs = np.asarray(xs, dtype=np.float64)
    ys = np.asarray(ys, dtype=np.float64)
    result = np.zeros((len(offsets), xs.size), dtype=np.float64)
    if not paths or xs.size == 0:
        return result

    import zipfile

    import rasterio
    from rasterio.warp import transform, transform_bounds
    from rasterio.windows import Window, from_bounds

    w, s, e, n = theatre.read_bounds()
    left, bottom, right, top = transform_bounds(
        theatre.crs, GHSL_CRS,
        theatre.origin_e + w, theatre.origin_n + s,
        theatre.origin_e + e, theatre.origin_n + n)

    for path in paths:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                name = next(x for x in archive.namelist() if x.endswith(".tif"))
            source = f"/vsizip/{path}/{name}"
        else:
            source = str(path)
        with rasterio.open(source) as src:
            bounds = from_bounds(left, bottom, right, top, transform=src.transform)
            col0 = max(int(math.floor(bounds.col_off)) - 2, 0)
            row0 = max(int(math.floor(bounds.row_off)) - 2, 0)
            col1 = min(int(math.ceil(bounds.col_off + bounds.width)) + 2, src.width)
            row1 = min(int(math.ceil(bounds.row_off + bounds.height)) + 2, src.height)
            if col1 <= col0 or row1 <= row0:
                continue
            window = Window(col0, row0, col1 - col0, row1 - row0)
            data = src.read(1, window=window)
            nodata = src.nodata if src.nodata is not None else GHSL_NODATA
            data = np.where(data == nodata, 0, data)

            for index, (dx, dy) in enumerate(offsets):
                mx, my = transform(theatre.crs, GHSL_CRS,
                                   (xs + dx + theatre.origin_e).tolist(),
                                   (ys + dy + theatre.origin_n).tolist())
                rows, cols = rasterio.transform.rowcol(
                    src.transform, np.asarray(mx, dtype=np.float64),
                    np.asarray(my, dtype=np.float64))
                rows = np.asarray(rows, dtype=np.int64)
                cols = np.asarray(cols, dtype=np.int64)
                tile = np.zeros(xs.shape, dtype=np.int64)
                neighbours = (0,) if pixel_only else (-1, 0, 1)
                for dr in neighbours:
                    rr = rows + dr
                    row_ok = (rr >= row0) & (rr < row0 + data.shape[0])
                    for dc in neighbours:
                        cc = cols + dc
                        valid = row_ok & (cc >= col0) & (cc < col0 + data.shape[1])
                        if not valid.any():
                            continue
                        value = data[np.clip(rr - row0, 0, data.shape[0] - 1),
                                     np.clip(cc - col0, 0, data.shape[1] - 1)]
                        np.maximum(tile, np.where(valid, value, 0), out=tile)
                result[index] = np.maximum(result[index], tile / 10_000.0)
    # GHS-BUILT-S stores built-up m² per 100 m cell (0..10,000).
    return np.clip(result, 0.0, 1.0)


def ghsl_fraction(theatre: Theatre, paths: list[Path], xs, ys, *,
                  pixel_only: bool = False) -> np.ndarray:
    """Built-up fraction (0..1) at local points, sampled in the source raster."""
    return _ghsl_samples(theatre, paths, xs, ys, pixel_only=pixel_only)[0]


def ghsl_neighbourhood_density(theatre: Theatre, paths: list[Path], xs, ys,
                               radius_m: float, step_m: float) -> np.ndarray:
    """Mean 1975 built-up fraction in a square neighbourhood around each point.

    ``radius_m`` is the half-width and ``step_m`` the sample spacing, so a
    400 m radius at a 400 m step is a 3×3 grid. The mean smooths the edges of
    the 100 m GHS cells: a single dense cell in a village does not make the
    village urban, while continuous outer-London fabric reads at 0.4–0.5. The
    offsets are fixed and sample the source raster directly, so the value for a
    footprint is identical in the single pass and a build tile.
    """
    radius = max(float(radius_m), 0.0)
    step = max(float(step_m), 1.0)
    count = int(round(radius / step))
    offsets = tuple((i * step, j * step)
                    for i in range(-count, count + 1)
                    for j in range(-count, count + 1))
    return _ghsl_samples(theatre, paths, xs, ys, offsets).mean(axis=0)


def height_sampler(theatre: Theatre):
    """Best available offline ground estimate anywhere in the theatre.

    Region heightmap → 30 m tiles → 90 m tiles → 250/500 m → 2 km base
    (spec 0010 P5); prints the sources that are installed once per build.
    """
    sampler = HeightSource(theatre.id)
    print(f"Height sources: {sampler.describe()}")
    return sampler


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

BLOCK_BUFFER_M = 4.0          # close gaps between neighbours before merging
BLOCK_SIMPLIFY_M = 6.0
BLOCK_MIN_AREA_M2 = 300.0
# Per-block L2 caps, kept in sync with tools/check_structures.py. Central Paris
# exceeds them (9,517 prisms / 1.09 MiB in one 8 km block). Rather than fail the
# bundle, drop the smallest merged prisms until both caps hold: at 5–20 km a
# sub-500 m² piece is under a pixel, and the L2 product is town massing, not a
# cadastral copy. Only blocks over a cap are touched, so other regions keep
# their byte-identical output.
BLOCK_MAX_MESHES = 8_000
BLOCK_MAX_BYTES = 1024 * 1024
OUTPUT_SIMPLIFY_M = 0.3      # the single pass's cell-key / fit polygon tolerance


def cell_of_polygon(polygon, size: float) -> tuple[int, int]:
    """(x, y) cell index of a polygon centroid."""
    c = polygon.centroid
    return (math.floor(c.x / size), math.floor(c.y / size))


def output_polygon(fp: Footprint):
    """The one simplified polygon whose centroid keys the output cell.

    The single pass simplifies a footprint once for the fit and the cell key
    (spec 0010 P4a). The tiled build must use the same point for ownership and
    for the block key, never the unsimplified centroid, so a footprint within
    the simplify tolerance of a 64 km edge cannot be written by two tiles.
    """
    if fp.output_polygon is None:
        fp.output_polygon = fp.polygon.simplify(OUTPUT_SIMPLIFY_M,
                                                preserve_topology=True)
    return fp.output_polygon


def output_cell(fp: Footprint, size: float) -> tuple[int, int]:
    """Cell key of ``fp``: the simplified-polygon centroid used by the output."""
    return cell_of_polygon(output_polygon(fp), size)


def encode_block_within_caps(x: int, y: int, records, meshes, mesh_areas,
                             block_lines) -> tuple[bytes, int, int]:
    """Encode a block, dropping its smallest prisms until the L2 caps hold.

    Returns ``(blob, dropped, kept)``. Sorting by ``(area, id)`` is deterministic,
    and the surviving meshes keep their original piece order, so a rebuild from
    the same inputs writes the same bytes.
    """
    thinned = 0
    if len(meshes) > BLOCK_MAX_MESHES:
        drop = len(meshes) - BLOCK_MAX_MESHES
        order = sorted(range(len(meshes)), key=lambda i: (mesh_areas[i], meshes[i].id))
        dropped = set(order[:drop])
        meshes = [mesh for i, mesh in enumerate(meshes) if i not in dropped]
        mesh_areas = [area for i, area in enumerate(mesh_areas) if i not in dropped]
        thinned += drop
    blob = encode_cell(x, y, records, meshes, block_lines)
    while len(blob) > BLOCK_MAX_BYTES and meshes:
        drop = max(1, len(meshes) // 50)
        order = sorted(range(len(meshes)), key=lambda i: (mesh_areas[i], meshes[i].id))
        dropped = set(order[:drop])
        meshes = [mesh for i, mesh in enumerate(meshes) if i not in dropped]
        mesh_areas = [area for i, area in enumerate(mesh_areas) if i not in dropped]
        thinned += drop
        blob = encode_cell(x, y, records, meshes, block_lines)
    return blob, thinned, len(meshes)


def footprint_variant(fp: Footprint) -> int:
    """Palette variant of a building (stable per OSM id)."""
    return int(unit(fp.id, 7) * VARIANTS) % VARIANTS


def dominant_palette_key(members: list[Footprint], indices: list[int]) -> tuple[int, int]:
    """Area-weighted most common (archetype id, variant) among merged members.

    The L2 prism takes the wall/roof palette entry that covers most of its floor
    area, so the merged blocks carry the same colour mix as the L0/L1 buildings
    they replace (before this every prism was house variant 0: one colour for the
    whole mid distance). Ties break on the smaller key, so builds stay byte-stable.
    """
    area: dict[tuple[int, int], float] = defaultdict(float)
    for i in indices:
        fp = members[i]
        archetype = ARCHETYPE_ID.get(fp.archetype or "house", ARCHETYPE_ID["house"])
        area[(archetype, footprint_variant(fp))] += fp.polygon.area
    if not area:
        return ARCHETYPE_ID["house"], 0
    return min(area, key=lambda k: (-area[k], k))


def build_blocks(theatre: Theatre, kept: list[Footprint], towers: list[Record],
                 out: Path, lines: dict | None = None,
                 regions: list[RegionBounds] | None = None,
                 clean: bool = True, summary: bool = True,
                 tile: tuple[int, int] | None = None) -> tuple[list[dict], int]:
    """L2 product: per block cell, buffered footprints merged into prisms.

    Each merged piece becomes an extruded mesh whose eave is the area-weighted
    mean of the member buildings; church towers are carried as records so
    spires still read at 5–20 km. A block over the L2 mesh/byte caps drops its
    smallest prisms (deterministically) until both hold, so a very dense city
    block cannot fail the bundle. Same codec as instance cells. Blocks owned by
    an earlier region in ``regions`` are skipped; returns (entries, skipped).
    When ``tile`` is given the block key must belong to that build tile.
    """
    from shapely import STRtree
    from shapely.ops import unary_union

    size = theatre.block_size
    groups: dict[tuple[int, int], list[Footprint]] = defaultdict(list)
    for fp in kept:
        c = output_polygon(fp).centroid
        groups[(math.floor(c.x / size), math.floor(c.y / size))].append(fp)
    tower_groups: dict[tuple[int, int], list[Record]] = defaultdict(list)
    for t in towers:
        tower_groups[(math.floor(t.east / size), math.floor(t.north / size))].append(t)

    block_dir = out / "blocks"
    block_dir.mkdir(parents=True, exist_ok=True)
    if clean:
        for stale in block_dir.glob("b_*.bin"):
            stale.unlink()
    entries = []
    skipped = 0
    lines = lines or {}
    regions = regions or []
    for key in sorted(set(groups) | set(tower_groups) | set(lines)):
        if tile is not None:
            block_tile = grid_tile("block", key[0], key[1], theatre)
            if block_tile != tile:
                if key in groups or key in lines:
                    raise RuntimeError(
                        f"tile {tile} tried to write block {key} owned by tile "
                        f"{block_tile}")
                # A generated tower sits at the nave's west end and may fall in
                # the neighbouring tile's block. That tile has the footprint in
                # its read margin and generates the same tower itself (spec
                # 0010 P4c), so only the block owner writes it.
                continue
        ox, oy = key[0] * size, key[1] * size
        if output_reserved(theatre, ox, oy, regions):
            skipped += 1
            continue
        members = groups.get(key, [])
        meshes = []
        mesh_areas: list[float] = []
        if members:
            merged = unary_union([fp.polygon.buffer(BLOCK_BUFFER_M, join_style="mitre")
                                  for fp in members])
            merged = merged.buffer(-BLOCK_BUFFER_M * 0.75, join_style="mitre")
            pieces = [g for g in getattr(merged, "geoms", [merged])
                      if g.geom_type == "Polygon"]
            # A concave footprint's centroid can lie outside it (an L whose
            # centroid falls in the notch), which would leave its merged piece
            # with weight 0 and drop the prism. representative_point() is
            # always inside the polygon.
            points = [fp.polygon.representative_point() for fp in members]
            tree = STRtree(pieces) if pieces else None
            weight = np.zeros(len(pieces))
            height = np.zeros(len(pieces))
            piece_members: list[list[int]] = [[] for _ in pieces]
            if tree is not None:
                hits = tree.query(points, predicate="within")
                for fp_index, piece_index in zip(hits[0].tolist(), hits[1].tolist()):
                    area = members[fp_index].polygon.area
                    weight[piece_index] += area
                    height[piece_index] += area * members[fp_index].eave
                    piece_members[piece_index].append(fp_index)
            for index, piece in enumerate(pieces):
                if piece.area < BLOCK_MIN_AREA_M2 or weight[index] <= 0:
                    continue
                piece = piece.simplify(BLOCK_SIMPLIFY_M, preserve_topology=True)
                if piece.is_empty or piece.geom_type != "Polygon":
                    continue
                rings, triangles = triangulate(piece)
                if not triangles or sum(len(r) for r in rings) > 65000:
                    continue
                local = [[(x - ox, y - oy) for x, y in ring] for ring in rings]
                piece_id = (key[0] & 0xFFFF) << 48 | (key[1] & 0xFFFF) << 32 | index
                archetype_id, variant = dominant_palette_key(members, piece_members[index])
                meshes.append(Mesh(piece_id, archetype_id, variant, FLAG_EXTRUDED,
                                   ROOF_ID["flat"], float(height[index] / weight[index]),
                                   0.0, local, triangles))
                mesh_areas.append(piece.area)
        records = [Record(t.id, t.east - ox, t.north - oy, t.elevation, t.yaw, t.length,
                          t.width, t.eave, t.roof, t.pitch, t.archetype, t.variant, t.flags)
                   for t in sorted(tower_groups.get(key, []), key=lambda r: r.id)]
        block_lines = lines.get(key, [])
        blob, thinned, kept_meshes = encode_block_within_caps(
            key[0], key[1], records, meshes, mesh_areas, block_lines)
        if thinned:
            print(f"Block {key[0]},{key[1]}: dropped {thinned} smallest prism(s) "
                  f"for the L2 cap ({kept_meshes} left, {len(blob)} bytes)")
        name = f"blocks/b_{key[0]}_{key[1]}.bin"
        (out / name).write_bytes(blob)
        entries.append({"x": key[0], "y": key[1], "file": name, "records": len(records),
                        "meshes": kept_meshes, "lines": len(block_lines),
                        "bytes": len(blob)})
    if summary:
        print(f"Blocks: {len(entries)} block cells, "
              f"{sum(e['meshes'] for e in entries)} merged prisms, "
              f"{sum(e['bytes'] for e in entries) / 1_048_576:.1f} MiB")
    return entries, skipped


@dataclass
class Cell:
    records: list = field(default_factory=list)
    meshes: list = field(default_factory=list)


def assign_settlements(footprints: list[Footprint], places, era, theatre: Theatre) -> None:
    if not places:
        return
    radii = era["ghsl"]["settlement_radius_m"]
    # Optional per-node override keyed by the OSM place name (spec 0010 R04):
    # the London place=city node needs the playbook's 8,000 m radius so the
    # inner suburbs classify as a city, but applying 8,000 m to every
    # place=city node would swallow the Kent/Sussex villages around Canterbury
    # and Chichester. Absent table = the rank radii only.
    named = era["ghsl"].get("settlement_radius_names", {})
    lons = np.asarray([p[1] for p in places])
    lats = np.asarray([p[2] for p in places])
    px, py = project(theatre, lons, lats)
    kinds = [p[0] for p in places]
    order = sorted(range(len(places)), key=lambda i: -SETTLEMENT_RANK[kinds[i]])
    cx = np.asarray([fp.polygon.centroid.x for fp in footprints])
    cy = np.asarray([fp.polygon.centroid.y for fp in footprints])
    assigned = np.zeros(len(footprints), dtype=bool)
    for i in order:
        radius = named.get(places[i][3], radii.get(kinds[i], 0))
        if radius <= 0:
            continue
        d2 = (cx - px[i]) ** 2 + (cy - py[i]) ** 2
        hit = (d2 <= radius * radius) & ~assigned
        for index in np.nonzero(hit)[0]:
            footprints[index].settlement = kinds[i]
        assigned |= hit


def assign_built_density(footprints: list[Footprint], era: dict, values) -> None:
    """Promote footprints in continuous built-up fabric to a town/city class.

    ``[ghsl.built_density]`` is opt-in (absent = off). The settlement radius is
    keyed to a ``place`` node, so the 1944 London conurbation beyond the 8 km
    override classified as rural even where the 1975 GHSL mask shows continuous
    built-up fabric: Edgware, Kingston and Bromley rendered as farmhouses. The
    mean built-up fraction in a neighbourhood (``ghsl_neighbourhood_density``)
    separates that fabric (0.37–0.53 in the R04 diagnosis) from every rural
    control (0.02–0.09), so a footprint at or above ``town_fraction`` becomes a
    town and at or above ``city_fraction`` a city. The class is only raised,
    never lowered, and the tables are absent in other regions.
    """
    table = era.get("ghsl", {}).get("built_density")
    if not table or not footprints:
        return
    town = float(table.get("town_fraction", 0.30))
    city = float(table.get("city_fraction", 0.50))
    for fp, value in zip(footprints, values):
        target = "city" if value >= city else "town" if value >= town else None
        if target is not None and SETTLEMENT_RANK[target] > SETTLEMENT_RANK[fp.settlement]:
            fp.settlement = target


def assign_core_distance(footprints: list[Footprint], places, theatre: Theatre) -> None:
    """Metres to the nearest ``place=city|town`` node (spec 0009 era tuning).

    The historic-core test needs the *nearest city/town*, not the settlement the
    footprint was assigned to: a 1970s ZUP can sit inside its own modern commune
    radius but far from the pre-war city core. Called from ``build_footprints``,
    so the single pass and a build tile see identical values.
    """
    if not footprints or not places:
        return
    core = [(kind, lon, lat, name) for kind, lon, lat, name in places
            if kind in ("city", "town")]
    if not core:
        return
    from shapely import STRtree
    from shapely.geometry import Point

    px, py = project(theatre, np.asarray([p[1] for p in core]),
                     np.asarray([p[2] for p in core]))
    tree = STRtree([Point(float(x), float(y)) for x, y in zip(px, py)])
    nearest = np.atleast_1d(tree.nearest([fp.polygon.centroid for fp in footprints]))
    for fp, index in zip(footprints, nearest.tolist()):
        kind, _, _, name = core[int(index)]
        centre = fp.polygon.centroid
        fp.core_kind = kind
        fp.core_name = name
        fp.core_distance = math.hypot(centre.x - float(px[index]),
                                      centre.y - float(py[index]))


def mark_landuse(footprints: list[Footprint], landuse, polygons) -> None:
    from shapely import STRtree

    if not footprints:
        return
    groups = [(kind, polygon) for (kind, _, _), polygon in zip(landuse, polygons)
              if polygon is not None]
    if not groups:
        return
    kinds = [kind for kind, _ in groups]
    tree = STRtree([polygon for _, polygon in groups])
    centroids = [fp.polygon.centroid for fp in footprints]
    pairs = tree.query(centroids, predicate="within")
    hits: dict[int, set] = {}
    for fp_index, polygon_index in zip(pairs[0].tolist(), pairs[1].tolist()):
        hits.setdefault(fp_index, set()).add(kinds[polygon_index])
    for fp_index, found in hits.items():
        footprints[fp_index].landuse_kinds = tuple(sorted(found))
        footprints[fp_index].in_farmyard = "farmyard" in found


def count_neighbours(footprints: list[Footprint], radius: float) -> None:
    from shapely import STRtree

    if not footprints:
        return
    centroids = [fp.polygon.centroid for fp in footprints]
    tree = STRtree(centroids)
    pairs = tree.query(centroids, predicate="dwithin", distance=radius)
    counts = np.bincount(pairs[0], minlength=len(footprints)) - 1
    for fp, count in zip(footprints, counts.tolist()):
        fp.neighbours = count


def build_footprints(theatre: Theatre, building_items, landuse_items, places,
                     ghsl_files, era: dict, sample_height=None) -> list[Footprint]:
    """Region-filtered footprints with GHSL, settlement, landuse and neighbours.

    ``building_items`` are ``(source_index, footprint id, tags, outer, inners)``
    with local-metres rings; ``landuse_items`` are ``(kind, outer, inners)``.
    ``places`` stay in lon/lat (``assign_settlements`` projects them). The same
    function serves the single pass (all items) and a build tile (its bucket),
    so the per-footprint inputs are identical in both paths.
    """
    polygons = polygons_from_rings([[item[3], *item[4]] for item in building_items])
    w, s, e, n = theatre.local_bounds()
    footprints = []
    for item, polygon in zip(building_items, polygons):
        if polygon is None or polygon.is_empty:
            continue
        c = polygon.centroid
        if not (w <= c.x < e and s <= c.y < n):
            continue
        footprint = Footprint(item[1], item[2], polygon)
        footprint.source_index = item[0]
        footprints.append(footprint)

    centroids = [fp.polygon.centroid for fp in footprints]
    fractions = ghsl_fraction(theatre, ghsl_files,
                              [c.x for c in centroids], [c.y for c in centroids])
    for fp, fraction in zip(footprints, fractions):
        fp.ghsl = float(fraction)
    assign_settlements(footprints, places, era, theatre)
    built = era.get("ghsl", {}).get("built_density")
    if built and footprints:
        density = ghsl_neighbourhood_density(
            theatre, ghsl_files, [c.x for c in centroids], [c.y for c in centroids],
            built.get("radius_m", 400.0), built.get("step_m", 400.0))
        assign_built_density(footprints, era, density)
    assign_core_distance(footprints, places, theatre)
    landuse_items = [item for item in landuse_items if item[0] in LANDUSE_KINDS]
    landuse_polygons = polygons_from_rings(
        [[item[1], *item[2]] for item in landuse_items])
    mark_landuse(footprints, landuse_items, landuse_polygons)
    mark_water(footprints, era, sample_height)
    count_neighbours(footprints, era["ghsl"]["farmstead_cluster"]["radius_m"])
    return footprints


def apply_era(footprints: list[Footprint], era: dict, landmark_rings) -> tuple:
    """Era filter, density cap and landmark suppression for ``footprints``.

    Returns ``(kept, reasons, reason_first, suppressed)``. ``reasons`` is the
    insertion-ordered ``Counter`` the manifest writes; ``reason_first`` maps a
    drop reason to the earliest global source index so the tiled merge can
    reproduce that order exactly.
    """
    reasons = Counter()
    reason_first: dict[str, int] = {}
    kept = []
    for fp in footprints:
        why = drop_reason(fp, era)
        if why is None:
            fp.reason = "keep:" + (keep_reason(fp.tags, era, fp.id) or "rules")
            kept.append(fp)
        else:
            fp.reason = why
            reasons[why] += 1
            if why not in reason_first:
                reason_first[why] = fp.source_index
    kept = apply_density(kept, era)
    reasons["density"] = sum(1 for fp in footprints if fp.reason == "density")
    suppressed = 0
    if landmark_rings and kept:
        from shapely import STRtree

        tree = STRtree(landmark_rings)
        pairs = tree.query([fp.polygon.centroid for fp in kept], predicate="within")
        hit = set(pairs[0].tolist())
        suppressed = len(hit)
        kept = [fp for index, fp in enumerate(kept) if index not in hit]
        if suppressed:
            reasons["landmark"] = suppressed
    return kept, reasons, reason_first, suppressed


def apply_density(kept: list[Footprint], era: dict) -> list[Footprint]:
    caps = era["density"]["max_per_ha"]
    cells = defaultdict(list)
    for fp in kept:
        c = fp.polygon.centroid
        cells[(math.floor(c.x / 100.0), math.floor(c.y / 100.0))].append(fp)
    result = []
    for members in cells.values():
        cell_first = min(fp.source_index for fp in members)
        cap = caps.get(max(members, key=lambda f: SETTLEMENT_RANK[f.settlement]).settlement,
                       caps.get("rural", 8))
        if len(members) <= cap:
            ordered = members
        else:
            protected = [f for f in members if f.reason.startswith("keep")]
            rest = sorted((f for f in members if not f.reason.startswith("keep")),
                          key=lambda f: -f.polygon.area)
            room = max(cap - len(protected), 0)
            for f in rest[room:]:
                f.reason = "density"
            ordered = protected + rest[:room]
        # Global kept order key: 100 m cells first appear in raw footprint order
        # (a 100 m cell is wholly inside one 64 km tile, and the tiled build
        # passes every member within its 200 m decision margin), then the
        # per-cell output position. The tiled merge sorts fit keys by this key.
        for position, fp in enumerate(ordered):
            fp.order_key = (cell_first, position)
        result.extend(ordered)
    return result


def region_entries(theatre: Theatre, registry: list[str]) -> list[RegionBounds]:
    """Resolve registry ids to bounds and ownership areas.

    Each region's ``structures.toml`` decides its ownership kind. A region with
    ``ownership = "extracts"`` also loads its pinned Geofabrik outlines here
    (spec 0010 P7 follow-up); bounds-only regions carry no geometry and keep
    today's byte-identical output.
    """
    if theatre.id not in registry:
        raise SystemExit(f"{theatre.id} is not listed in the structure ownership "
                         f"registry theatres/structures-regions.toml "
                         f"(regions = {registry})")
    regions = []
    for region_id in registry:
        config = theatre if region_id == theatre.id else load_theatre(region_id)
        ownership = config.ownership
        geometry = None
        digest = ""
        if ownership == "extracts":
            geometry = ownership_geometry(config)
            digest = poly_digest(config)
        regions.append(RegionBounds(region_id, config.bounds_m, ownership,
                                    geometry, digest))
    return regions


def owns_point(theatre: Theatre, x: float, y: float,
               regions: list[RegionBounds]) -> bool:
    """Does this (extracts-owned) theatre own the object point ``(x, y)``?"""
    return owner_of_point(x, y, regions) == theatre.id


def output_reserved(theatre: Theatre, x0: float, y0: float,
                    regions: list[RegionBounds]) -> bool:
    """Is this cell/block already written whole by an earlier region?

    A bounds-owned region writes every cell in its rectangle, so an extracts
    region must not write that key too: its objects inside the rectangle belong
    to the earlier region anyway, and a way crossing the border would otherwise
    be emitted twice. An earlier *extracts* region may share the key (the two
    bundles' contents are disjoint), so only bounds regions reserve a key.
    """
    if not regions:
        return False
    if theatre.ownership != "extracts":
        return owner_of(x0, y0, regions) != theatre.id
    for region in regions:
        if region.id == theatre.id or region.ownership != "bounds":
            continue
        w, s, e, n = region.bounds_m
        if w <= x0 < e and s <= y0 < n:
            return True
    return False


def owned_footprints(footprints: list, theatre: Theatre,
                     regions: list[RegionBounds]) -> list:
    """Keep the footprints whose representative point this region owns.

    Only called for ``ownership = "extracts"``; a bounds-only region keeps its
    old per-cell rule and must not enter this path (byte-identical output).
    """
    kept = []
    for footprint in footprints:
        point = footprint.polygon.representative_point()
        if owns_point(theatre, point.x, point.y, regions):
            kept.append(footprint)
    return kept


def owned_ways(ways: list, theatre: Theatre,
               regions: list[RegionBounds]) -> list:
    """Keep the ways whose length midpoint this region owns."""
    from network import line_midpoint

    kept = []
    for way in ways:
        x, y = line_midpoint(way.points)
        if owns_point(theatre, x, y, regions):
            kept.append(way)
    return kept


def landmark_flags(fp: Footprint, archetype: str) -> int:
    """Record flags shared by the generic record and its generated tower."""
    flags = FLAG_DESTRUCTIBLE
    if archetype in ("castle", "chateau", "cathedral", "abbey", "manor", "lighthouse") \
            or ("name" in fp.tags and archetype in ("church", "fort", "windmill")):
        flags |= FLAG_LANDMARK
    return flags


def tower_record(fp: Footprint, archetype: str, main_box: Box, elevation: float,
                 variant: int, flags: int) -> Record:
    """The generated bell tower as a world-space record (L2 block carry)."""
    tower = tower_box(main_box, archetype, fp.id)
    tower_eave = (45.0 + 20.0 * unit(fp.id, 9)) if archetype == "cathedral" \
        else (18.0 + 12.0 * unit(fp.id, 9))
    tower_roof = "spire" if unit(fp.id, 10) < 0.7 else "pyramid"
    return Record(
        (fp.id << 3) | 7, tower.cx, tower.cy, elevation, tower.yaw,
        tower.length, tower.width, tower_eave, ROOF_ID[tower_roof],
        75, ARCHETYPE_ID["church_tower"], variant, flags | FLAG_MULTIPART)


def generate_margin_towers(theatre: Theatre, footprints: list[Footprint],
                           era: dict, landmark_rings, sample_height) -> list[Record]:
    """Towers for church footprints in a tile's read margin (spec 0010 P4c).

    A tower sits at the west end of the nave, up to half a building length from
    the footprint centroid, so near a 64 km tile edge it can fall in a block
    owned by the neighbouring tile. That neighbour has the footprint in its
    bucket's 3 km read margin; generating the identical tower there lets
    exactly the tile that owns the tower's block write it, which keeps the
    single-pass output (one writer per block file).

    The conditions mirror ``drop_reason``/``apply_era``: a church is kept by
    its tags unless it is tiny, and suppressed only when its centroid lies in a
    ``replace_generic`` landmark ring.
    """
    if not footprints:
        return []
    from shapely import STRtree

    minimum = era["drop"].get("min_area_m2", 25)
    candidates = []
    centroids = []
    for fp in footprints:
        archetype = classify(fp)
        if archetype not in ("church", "cathedral"):
            continue
        if fp.polygon.area < minimum:
            continue
        candidates.append((fp, archetype))
        centroids.append(fp.polygon.centroid)
    if landmark_rings and candidates:
        tree = STRtree(landmark_rings)
        pairs = tree.query(centroids, predicate="within")
        suppressed = set(pairs[0].tolist())
        candidates = [candidate for index, candidate in enumerate(candidates)
                      if index not in suppressed]
    towers = []
    for fp, archetype in candidates:
        polygon = output_polygon(fp)
        boxes, _score = decompose(polygon)
        if not boxes:
            continue
        main_box = max(boxes, key=lambda b: b.length * b.width)
        centre = polygon.centroid
        elevation = sample_height(centre.x, centre.y)
        variant = int(unit(fp.id, 7) * VARIANTS) % VARIANTS
        towers.append(tower_record(fp, archetype, main_box, elevation, variant,
                                   landmark_flags(fp, archetype)))
    return towers


def generate_records(theatre: Theatre, kept: list[Footprint], defaults: dict,
                     roof_tags: dict, sample_height,
                     era: dict | None = None) -> tuple:
    """Classify kept footprints and fit oriented boxes (or keep extrusions).

    Returns ``(cells, archetypes, fits, fit_first, towers)``. Cell record order
    is irrelevant (records and meshes are sorted by id before encoding), but
    ``fit_first`` records the earliest global kept-order key for each fit type
    so the tiled merge reproduces the single pass's ``fits`` dict order.
    """
    cells: dict[tuple[int, int], Cell] = defaultdict(Cell)
    archetypes = Counter()
    fits = Counter()
    fit_first: dict[str, tuple] = {}
    towers: list[Record] = []          # world-space copies for the L2 blocks
    size = theatre.cell_size
    for fp in kept:
        archetype = classify(fp)
        fp.archetype = archetype
        polygon = output_polygon(fp)
        boxes, score = decompose(polygon)
        c = polygon.centroid
        key = cell_of_polygon(polygon, size)
        ox, oy = key[0] * size, key[1] * size
        flags = landmark_flags(fp, archetype)
        variant = footprint_variant(fp)
        elevation = sample_height(c.x, c.y)
        main_box = max(boxes, key=lambda b: b.length * b.width)
        eave, roof, pitch = heights_and_roof(fp, archetype, main_box, defaults, roof_tags, era)
        fp.eave = eave
        cell = cells[key]
        # A footprint that no ≤3-box decomposition fits within the checker's
        # 400 m plausibility cap is carried as its pre-triangulated extrusion
        # instead of an impossibly long box (e.g. the 913 m Maintenon aqueduct).
        boxes_plausible = max(box.length for box in boxes) <= MAX_OBB_LENGTH_M
        if boxes_plausible and (score >= OBB_MIN_FILL
                                or archetype in ("church", "chapel", "cathedral")):
            fit = "box" if len(boxes) == 1 else f"{len(boxes)}box"
            fits[fit] += 1
            fit_first.setdefault(fit, fp.order_key)
            for part, box in enumerate(boxes):
                part_flags = flags | (FLAG_MULTIPART if len(boxes) > 1 else 0)
                # A 3-box part of a long building near a cell edge can put its
                # centre more than the checker's slack outside the centroid
                # cell. The part stays with the centroid cell (one writer per
                # key) but its centre is clamped to the allowed overhang; the
                # box itself may still cross the edge visually.
                local_x = clamp_part_local(box.cx - ox, size)
                local_y = clamp_part_local(box.cy - oy, size)
                cell.records.append(Record(
                    (fp.id << 3) | part, local_x, local_y, elevation, box.yaw,
                    box.length, box.width, eave, ROOF_ID[roof], pitch,
                    ARCHETYPE_ID[archetype], variant, part_flags))
        else:
            fits["extruded"] += 1
            fit_first.setdefault("extruded", fp.order_key)
            rings, triangles = triangulate(polygon)
            local = [[(x - ox, y - oy) for x, y in ring] for ring in rings]
            flat_roof = "flat" if archetype in ("industrial", "apartment", "castle", "fort") \
                else "hip"
            cell.meshes.append(Mesh(fp.id << 3, ARCHETYPE_ID[archetype], variant,
                                    flags | FLAG_EXTRUDED, ROOF_ID[flat_roof],
                                    eave, elevation, local, triangles))
        archetypes[archetype] += 1
        if archetype in ("church", "cathedral"):
            tower = tower_record(fp, archetype, main_box, elevation, variant, flags)
            towers.append(tower)
            cell.records.append(Record(
                tower.id, tower.east - ox, tower.north - oy, tower.elevation,
                tower.yaw, tower.length, tower.width, tower.eave, tower.roof,
                tower.pitch, tower.archetype, tower.variant, tower.flags))
            archetypes["church_tower"] += 1
    cap_cell_records(cells)
    return cells, archetypes, fits, fit_first, towers


def cap_cell_records(cells: dict) -> int:
    """Thin 2 km cells over the checker's 12,000-record cap (spec 0010 R04).

    Central London's densest cells (Westminster/Soho and the City) reach 12,218
    and 13,688 records, about 3,400 records/km², while
    ``tools/check_structures.py`` caps a cell at 12,000. Landmark and generated
    church-tower records are protected; the smallest remaining boxes go first,
    the same trade-off as the L2 block prism cap. A cell under the cap is left
    untouched, so every other region stays byte-identical.
    """
    dropped = 0
    for key in sorted(cells):
        cell = cells[key]
        if len(cell.records) <= MAX_CELL_RECORDS:
            continue
        protected = [r for r in cell.records
                     if r.flags & FLAG_LANDMARK
                     or r.archetype == ARCHETYPE_ID["church_tower"]]
        protected_ids = {r.id for r in protected}
        ordered = sorted((r for r in cell.records if r.id not in protected_ids),
                         key=lambda r: (-(r.length * r.width), r.id))
        room = max(MAX_CELL_RECORDS - len(protected), 0)
        keep = protected + ordered[:room]
        lost = len(cell.records) - len(keep)
        cell.records = keep
        dropped += lost
        print(f"Cell {key[0]},{key[1]}: dropped {lost} smallest record(s) "
              f"for the 2 km cap ({len(keep)} left)")
    return dropped


def write_cells(theatre: Theatre, cells: dict, cell_lines: dict, out: Path,
                regions: list[RegionBounds],
                tile: tuple[int, int] | None = None) -> tuple[list[dict], int, int]:
    """Encode and write this region's owned 2 km cells; return entries/bytes.

    When ``tile`` is given the cell key must belong to that build tile: exactly
    one point (the output polygon centroid) decides which tile writes a cell.
    """
    size = theatre.cell_size
    entries = []
    total_bytes = 0
    skipped = 0
    for key in sorted(cells):
        if tile is not None:
            cell_tile = grid_tile("cell", key[0], key[1], theatre)
            if cell_tile != tile:
                raise RuntimeError(
                    f"tile {tile} tried to write cell {key} owned by tile "
                    f"{cell_tile}")
        if output_reserved(theatre, key[0] * size, key[1] * size, regions):
            skipped += 1
            continue
        x, y = key
        cell = cells[key]
        cell.records.sort(key=lambda r: r.id)
        cell.meshes.sort(key=lambda m: m.id)
        lines_here = cell_lines.get((x, y), [])
        blob = encode_cell(x, y, cell.records, cell.meshes, lines_here)
        name = f"cells/c_{x}_{y}.bin"
        (out / name).write_bytes(blob)
        total_bytes += len(blob)
        entries.append({"x": x, "y": y, "file": name, "records": len(cell.records),
                        "meshes": len(cell.meshes), "lines": len(lines_here),
                        "bytes": len(blob)})
    return entries, skipped, total_bytes


def write_landmarks(theatre: Theatre, landmarks, regions: list[RegionBounds],
                    out: Path) -> tuple[list[dict], int]:
    """Write the theatre-wide ``landmarks.json`` (spec 0009 step 13a).

    A landmark goes to the region that owns its centre cell (the same ownership
    rule as cells), sorted by slug so the file is stable across runs.
    """
    size = theatre.cell_size
    entries = []
    skipped = 0
    for landmark in landmarks:
        cx, cy = landmark.centre
        cell_key = (math.floor(cx / size), math.floor(cy / size))
        if theatre.ownership == "extracts":
            owned = owns_point(theatre, cx, cy, regions)
        else:
            owned = owner_of(cell_key[0] * size, cell_key[1] * size,
                             regions) == theatre.id
        if not owned:
            skipped += 1
            continue
        entries.append(landmark_entry(theatre.id, landmark, cell_key))
    entries.sort(key=lambda entry: entry["id"])
    path = out / "landmarks.json"
    if entries:
        path.write_text(
            json.dumps({"version": LANDMARK_VERSION, "landmarks": entries},
                       indent=1) + "\n")
    elif path.exists():
        # No landmarks: do not leave a file from an earlier build behind, so a
        # landmark-free region's bundle stays byte-identical to before step 13a.
        path.unlink()
    return entries, skipped


def assemble_manifest(theatre: Theatre, registry: list[str], era: dict,
                      counts: dict, entries: list[dict],
                      block_entries: list[dict], out: Path) -> dict:
    """Build and write ``manifest.json`` + ``LICENSE-DATA.txt`` (fixed order)."""
    lock = theatre.read_lock()
    manifest = {
        "version": FORMAT_VERSION,
        "generator": GENERATOR,
        "theatre": theatre.id,
        "tier": theatre.tier,
        "registry": list(registry),
        "crs": theatre.crs,
        "origin": {"easting": theatre.origin_e, "northing": theatre.origin_n},
        "cellSizeMeters": theatre.cell_size,
        "blockSizeMeters": theatre.block_size,
        "boundsMeters": list(theatre.local_bounds()),
        "era": era.get("region"),
        "year": era.get("year"),
        "palette": theatre.config.get("region", {}).get("palette") or era.get("palette"),
        "archetypes": list(ARCHETYPES),
        "roofs": list(ROOFS),
        "lineKinds": list(LINE_KINDS),
        "bridges": list(BRIDGES),
        "counts": counts,
        "sources": lock,
        "attribution": [
            theatre.config["osm"]["attribution"] + " (" + theatre.config["osm"]["licence"] + ")",
            theatre.config["ghsl"]["attribution"] + " (" + theatre.config["ghsl"]["licence"] + ")",
        ],
        "cells": entries,
        "blocks": block_entries,
    }
    if theatre.ownership == "extracts":
        # Only present when it differs from today's rule, so a bounds-only
        # region's manifest stays byte-identical (spec 0010 P7 follow-up).
        manifest["ownership"] = "extracts"
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (out / "LICENSE-DATA.txt").write_text(
        "World structures bundle — ODbL 1.0 Derivative Database.\n\n"
        + "\n".join(manifest["attribution"]) + "\n")
    return manifest


def clean_output(out: Path) -> None:
    """Remove stale cell/block files before a build (keeps one writer per file)."""
    cell_dir = out / "cells"
    cell_dir.mkdir(parents=True, exist_ok=True)
    for stale in cell_dir.glob("c_*.bin"):
        stale.unlink()
    block_dir = out / "blocks"
    block_dir.mkdir(parents=True, exist_ok=True)
    for stale in block_dir.glob("b_*.bin"):
        stale.unlink()


def _landmark_rings(landmarks) -> list:
    from shapely.geometry import Polygon

    return [Polygon(landmark.ring) for landmark in landmarks
            if landmark.spec.replace_generic]


# Landmark kinds that suppress a generic bridge deck even with
# ``replace_generic = false``: a linear deck by way id, an area by midpoint.
LANDMARK_BRIDGE_KINDS = ("bridge_bascule", "bridge_arch")


def landmark_cache_payload(landmark) -> dict:
    """Canonical landmark data a tile's cells/blocks can depend on."""
    spec = asdict(landmark.spec)
    # Authored placement is merge-only; keep the procedural tile keys unchanged.
    del spec["model"], spec["model_heading_deg"]
    return {
        "spec": spec,
        "ring": [[round(e, 3), round(n, 3)] for e, n in landmark.ring],
        "centre": [round(landmark.centre[0], 3), round(landmark.centre[1], 3)],
        "linear": landmark.linear,
        "osm_kind": landmark.osm_kind,
        "osm_id": landmark.osm_id,
    }


def landmark_tile_keys(landmarks, tiles) -> dict[tuple[int, int], str]:
    """Per-tile hash of the resolved landmarks that can change that tile.

    Only landmarks that suppress generic output matter to a tile's cells and
    blocks: a ``replace_generic`` footprint ring (footprint centroids) or a
    ``bridge_bascule``/``bridge_arch`` ring/way (deck midpoints). A tile's key
    includes just the landmarks whose ring intersects its decision area --
    the tile bounds plus the same ``TILE_DECISION_MARGIN_M`` that ``build_tile``
    applies to suppression; everything else is merge-only output. Hashing the
    current set per tile makes a deleted or moved-away landmark change the old
    tile's key, and a ``replace_generic = false`` non-bridge landmark appears in
    no key at all.
    """
    from shapely.geometry import Polygon, box

    relevant = []
    for landmark in landmarks:
        if not (landmark.spec.replace_generic
                or landmark.spec.kind in LANDMARK_BRIDGE_KINDS):
            continue
        relevant.append((landmark, Polygon(landmark.ring)))
    keys = {}
    for tile in tiles:
        w, s, e, n = tile_bounds(tile)
        margin = TILE_DECISION_MARGIN_M
        area = box(w - margin, s - margin, e + margin, n + margin)
        payload = sorted(
            (landmark_cache_payload(landmark) for landmark, polygon in relevant
             if polygon.intersects(area)),
            key=lambda item: item["spec"]["id"])
        keys[tile] = value_hash(payload)
    return keys


def _bridge_rings(landmarks) -> list:
    """Footprints of bridge landmarks whose generic deck lines are suppressed.

    A linear bridge landmark (Pegasus, Müngsten) is suppressed by way id; a
    closed bridge area (Tower Bridge, a `bridge_arch` area) contains its deck
    ways instead, so the network drops any bridge way whose midpoint lies inside
    the landmark footprint.
    """
    from shapely.geometry import Polygon

    return [Polygon(landmark.ring) for landmark in landmarks
            if landmark.spec.kind in ("bridge_bascule", "bridge_arch")]


def landmark_ring_bridge_ways(ways, rings) -> set[int]:
    """Way ids of bridge decks whose midpoint lies inside a bridge footprint."""
    if not rings:
        return set()
    from shapely.geometry import Point

    from network import MIN_BRIDGE_M, line_length, line_midpoint

    found = set()
    for way in ways:
        if way.tags.get("bridge") in (None, "no"):
            continue
        if line_length(way.points) < MIN_BRIDGE_M:
            continue
        mx, my = line_midpoint(way.points)
        point = Point(mx, my)
        if any(ring.contains(point) for ring in rings):
            found.add(way.id)
    return found


def build_single(theatre: Theatre, osm_file, ghsl_files, sample_height,
                 out_dir: Path, registry: list[str], regions: list[RegionBounds],
                 landmark_specs, era: dict, defaults: dict, roof_tags: dict) -> dict:
    """The reference single pass over the whole region."""
    t0 = time.time()
    fill = era.get("_fill")
    raw, landuse_raw, places = read_osm(theatre, osm_file, fill=fill is not None)
    print(f"OSM: {len(raw)} buildings, {len(landuse_raw)} landuse, "
          f"{len(places)} places ({time.time() - t0:.0f} s)")
    landmarks = resolve_landmarks(theatre, landmark_specs, osm_file) if landmark_specs else []

    building_rings = projected_rings(theatre, raw, 2, 3)
    building_items = [(index, item[0], item[1], rings[0], rings[1:])
                      for index, (item, rings) in enumerate(zip(raw, building_rings))]
    landuse_rings = projected_rings(theatre, landuse_raw, 1, 2)
    landuse_items = [(item[0], rings[0], rings[1:])
                     for item, rings in zip(landuse_raw, landuse_rings)]
    footprints = build_footprints(theatre, building_items, landuse_items, places,
                                  ghsl_files, era, sample_height)
    if theatre.ownership == "extracts":
        all_footprints = len(footprints)
        footprints = owned_footprints(footprints, theatre, regions)
        print(f"Ownership: {len(footprints)} of {all_footprints} footprint(s) "
              "inside this region's extract outlines")
    print(f"Projected {len(footprints)} footprints ({time.time() - t0:.0f} s)")

    kept, reasons, _reason_first, suppressed = apply_era(
        footprints, era, _landmark_rings(landmarks))
    # Landmarks replace generic records before any record is generated: a
    # footprint whose centroid lies inside a replace_generic landmark is the
    # landmark's own generic body (a castle way) or a bystander the kit will
    # rebuild (a house under a manual church plan), so it must not also become
    # a box or prism.
    print(f"Era filter: kept {len(kept)} / {len(footprints)} "
          f"({len(kept) / max(len(footprints), 1):.0%}); dropped {dict(reasons.most_common())}")
    if landmarks:
        print(f"Landmarks: {len(landmarks)} resolved, {suppressed} generic "
              "footprint(s) suppressed")

    cells, archetypes, fits, _fit_first, towers = generate_records(
        theatre, kept, defaults, roof_tags, sample_height, era=era)

    out = out_dir
    clean_output(out)
    from network import build_network, read_ways

    t_net = time.time()
    landmark_bridges = set(landmark_bridge_ways(landmarks))
    bridge_rings = _bridge_rings(landmarks)
    ways = read_ways(theatre, osm_file, era=era, fill=fill is not None)
    fill_ways = ways
    if fill:
        ways = [way for way in ways if "highway" in way.tags or "railway" in way.tags]
    if theatre.ownership == "extracts":
        all_ways = len(ways)
        ways = owned_ways(ways, theatre, regions)
        print(f"Ownership: {len(ways)} of {all_ways} way(s) inside this "
              "region's extract outlines")
    network, network_stats = build_network(
        theatre, era, ways, sample_height, landmark_bridges, bridge_rings)
    if fill:
        from structure_fill import add_fill

        count = add_fill(theatre, era, cells, footprints, kept, landuse_items,
                         places, network, fill_ways, _landmark_rings(landmarks), ghsl_files,
                         sample_height, defaults, roof_tags, regions)
    cell_lines = {(k[1], k[2]): v for k, v in network.items() if k[0] == "cell"}
    block_lines = {(k[1], k[2]): v for k, v in network.items() if k[0] == "block"}
    print(f"Network: {network_stats['kept']} of {network_stats['ways']} ways; "
          f"kinds {network_stats['kinds']}; bridges {network_stats['bridges']}; "
          f"landmark bridges {network_stats['landmark_bridges']}; "
          f"dropped {network_stats['dropped']} ({time.time() - t_net:.0f} s)")
    if network_stats.get("street_drops"):
        print(f"Post-war streets: {network_stats['street_drops']}")
    for key in cell_lines:
        cells[key]   # defaultdict: cells with only roads still get a file
    entries, skipped_cells, total_bytes = write_cells(
        theatre, cells, cell_lines, out, regions)
    block_entries, skipped_blocks = build_blocks(
        theatre, kept, towers, out, block_lines, regions)
    print(f"Ownership: skipped {skipped_cells} cell(s) and {skipped_blocks} block(s) "
          f"owned by an earlier region (registry {registry})")

    landmark_entries, skipped_landmarks = write_landmarks(theatre, landmarks, regions, out)
    if landmarks:
        print(f"Landmarks: {len(landmark_entries)} written, {skipped_landmarks} "
              f"owned by an earlier region (landmarks.json)")

    counts = {
        "footprints": len(footprints),
        "kept": len(kept),
        "dropped": dict(reasons),
        "archetypes": dict(sorted(archetypes.items())),
        "fits": dict(fits),
        "records": sum(e["records"] for e in entries),
        "meshes": sum(e["meshes"] for e in entries),
        "bytes": total_bytes,
        "blockMeshes": sum(e["meshes"] for e in block_entries),
        "lines": sum(e["lines"] for e in entries) + sum(e["lines"] for e in block_entries),
        "network": network_stats,
        "blockBytes": sum(e["bytes"] for e in block_entries),
        "landmarks": len(landmark_entries),
    }
    if fill:
        counts["procedural"] = count
    manifest = assemble_manifest(theatre, registry, era, counts, entries,
                                 block_entries, out)
    print(f"Archetypes: {dict(archetypes.most_common())}")
    print(f"Fits: {dict(fits)}")
    print(f"Wrote {len(entries)} cells, {manifest['counts']['records']} records, "
          f"{manifest['counts']['meshes']} meshes, {total_bytes / 1_048_576:.1f} MiB "
          f"→ {out} ({time.time() - t0:.0f} s)")
    return manifest


def _string_table(values: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Index array + unique string table for a chunk's tag/kind strings."""
    unique: dict[str, int] = {}
    table: list[str] = []
    indices = np.empty(len(values), dtype=np.int64)
    for position, value in enumerate(values):
        index = unique.get(value)
        if index is None:
            index = len(table)
            unique[value] = index
            table.append(value)
        indices[position] = index
    if table:
        return indices, np.asarray(table, dtype=str)
    return indices, np.zeros(0, dtype="<U1")


def _ring_arrays(items, outer_of, inners_of) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Columnar rings: object→ring offsets, ring→vertex offsets, float64 xy.

    Coordinates stay float64 so a bucket round-trip is bit-identical to the
    single pass (spec 0010 P4c).
    """
    object_offsets = [0]
    ring_offsets = [0]
    coordinates: list[tuple[float, float]] = []
    for item in items:
        rings = [outer_of(item), *inners_of(item)]
        for ring in rings:
            coordinates.extend((float(x), float(y)) for x, y in ring)
            ring_offsets.append(len(coordinates))
        object_offsets.append(len(ring_offsets) - 1)
    return (np.asarray(object_offsets, dtype=np.int64),
            np.asarray(ring_offsets, dtype=np.int64),
            np.asarray(coordinates, dtype=np.float64).reshape(-1, 2))


def _rings_from_arrays(object_offsets, ring_offsets, xy) -> list[list[list]]:
    """Inverse of ``_ring_arrays``: one ``[outer, inner...]`` list per object."""
    flat = xy.tolist()
    rings: list[list[list]] = []
    for object_index in range(len(object_offsets) - 1):
        start = int(object_offsets[object_index])
        stop = int(object_offsets[object_index + 1])
        rings.append([[tuple(point) for point in flat[int(ring_offsets[r]):
                                                      int(ring_offsets[r + 1])]]
                      for r in range(start, stop)])
    return rings


def _tag_key(tags: dict) -> str:
    """Deterministic tag serialisation (order inside a dict never matters)."""
    return json.dumps(tags, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def encode_bucket_chunk(part: dict) -> bytes:
    """One chunk of a tile's objects as a compressed-by-the-container npz."""
    buildings = part["buildings"]
    landuse = part["landuse"]
    places = part["places"]
    ways = part["ways"]

    b_src = np.asarray([item[0] for item in buildings], dtype=np.int64)
    b_id = np.asarray([item[1] for item in buildings], dtype=np.int64)
    b_tag, b_tags = _string_table([_tag_key(item[2]) for item in buildings])
    b_obj, b_ring, b_xy = _ring_arrays(buildings, lambda item: item[3],
                                       lambda item: item[4])

    l_kind, l_kinds = _string_table([item[0] for item in landuse])
    l_obj, l_ring, l_xy = _ring_arrays(landuse, lambda item: item[1],
                                       lambda item: item[2])

    p_kind, p_kinds = _string_table([item[0] for item in places])
    p_lon = np.asarray([item[1] for item in places], dtype=np.float64)
    p_lat = np.asarray([item[2] for item in places], dtype=np.float64)
    p_name, p_names = _string_table([item[3] for item in places])

    w_src = np.asarray([item[0] for item in ways], dtype=np.int64)
    w_tile = np.asarray([item[1] for item in ways], dtype=np.int32).reshape(-1, 2)
    w_id = np.asarray([item[2] for item in ways], dtype=np.int64)
    w_tag, w_tags = _string_table([_tag_key(item[3]) for item in ways])
    w_obj, w_ring, w_xy = _ring_arrays(ways, lambda item: item[4],
                                       lambda item: ())

    buffer = io.BytesIO()
    np.savez(buffer,
             b_src=b_src, b_id=b_id, b_tag=b_tag, b_tags=b_tags,
             b_obj=b_obj, b_ring=b_ring, b_xy=b_xy,
             l_kind=l_kind, l_kinds=l_kinds, l_obj=l_obj, l_ring=l_ring, l_xy=l_xy,
             p_kind=p_kind, p_kinds=p_kinds, p_lon=p_lon, p_lat=p_lat,
             p_name=p_name, p_names=p_names,
             w_src=w_src, w_tile=w_tile, w_id=w_id, w_tag=w_tag, w_tags=w_tags,
             w_obj=w_obj, w_ring=w_ring, w_xy=w_xy)
    return buffer.getvalue()


def decode_bucket_chunk(data: bytes) -> dict:
    """Inverse of ``encode_bucket_chunk``; reproduces the payload lists."""
    with np.load(io.BytesIO(data), allow_pickle=False) as arrays:
        b_src, b_id, b_tag = arrays["b_src"], arrays["b_id"], arrays["b_tag"]
        b_tags = arrays["b_tags"]
        l_kind, l_kinds = arrays["l_kind"], arrays["l_kinds"]
        p_kind, p_kinds = arrays["p_kind"], arrays["p_kinds"]
        p_lon, p_lat = arrays["p_lon"], arrays["p_lat"]
        p_name, p_names = arrays["p_name"], arrays["p_names"]
        w_src, w_tile, w_id = arrays["w_src"], arrays["w_tile"], arrays["w_id"]
        w_tag, w_tags = arrays["w_tag"], arrays["w_tags"]

        building_rings = _rings_from_arrays(arrays["b_obj"], arrays["b_ring"],
                                            arrays["b_xy"])
        landuse_rings = _rings_from_arrays(arrays["l_obj"], arrays["l_ring"],
                                          arrays["l_xy"])
        way_rings = _rings_from_arrays(arrays["w_obj"], arrays["w_ring"],
                                       arrays["w_xy"])

        buildings = [
            (int(src), int(identifier),
             json.loads(str(b_tags[int(tag_index)])), rings[0], rings[1:])
            for src, identifier, tag_index, rings in zip(
                b_src, b_id, b_tag, building_rings)]
        landuse = [
            (str(l_kinds[int(kind)]), rings[0], rings[1:])
            for kind, rings in zip(l_kind, landuse_rings)]
        places = [
            (str(p_kinds[int(kind)]), float(lon), float(lat),
             str(p_names[int(name)]))
            for kind, lon, lat, name in zip(p_kind, p_lon, p_lat, p_name)]
        ways = [
            (int(src), (int(tile[0]), int(tile[1])), int(way_id),
             json.loads(str(w_tags[int(tag_index)])), rings[0])
            for src, tile, way_id, tag_index, rings in zip(
                w_src, w_tile, w_id, w_tag, way_rings)]
    return {"buildings": buildings, "landuse": landuse, "places": places,
            "ways": ways}


class BucketWriter:
    """A per-tile zip of compressed columnar chunks (spec 0010 P4c).

    Members are written one chunk at a time so appending never holds the whole
    tile in memory. zlib level 9 (still a single-threaded deflate) takes the
    Normandy buckets to ≈25 % of the P4a pickles; fixed member timestamps keep
    the file bytes reproducible for a given chunking.
    """

    def __init__(self, path: Path):
        self.path = path
        self.chunks = 0
        self._zip = zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED,
                                    compresslevel=9)

    def add(self, part: dict) -> None:
        info = zipfile.ZipInfo(f"chunk{self.chunks:06d}",
                               date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        self._zip.writestr(info, encode_bucket_chunk(part), compresslevel=9)
        self.chunks += 1

    def close(self) -> None:
        self._zip.close()

    def __enter__(self) -> "BucketWriter":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def read_bucket(path: Path) -> dict:
    """Load a tile bucket into the payload lists the tile builder consumes."""
    payload = {"buildings": [], "landuse": [], "places": [], "ways": []}
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            chunk = decode_bucket_chunk(archive.read(name))
            for key in payload:
                payload[key].extend(chunk[key])
    return payload


def _chunk_limit(max_rss_bytes: int) -> int:
    """Objects per stream chunk; shorter when this process nears the cap."""
    if not max_rss_bytes:
        return BUCKET_CHUNK_ITEMS
    rss = current_rss_bytes()
    if rss > max_rss_bytes * 0.90:
        return 500
    if rss > max_rss_bytes * 0.75:
        return 5_000
    return BUCKET_CHUNK_ITEMS


def _project_points(theatre: Theatre, point_lists):
    """Project a list of ``[(lon, lat), ...]`` in one batched call."""
    lons, lats, spans = [], [], []
    for points in point_lists:
        start = len(lons)
        lons.extend(point[0] for point in points)
        lats.extend(point[1] for point in points)
        spans.append((start, len(lons)))
    xs, ys = project(theatre, np.asarray(lons), np.asarray(lats))
    return [list(zip(xs[a:b], ys[a:b])) for a, b in spans]


def _bucket_stream(theatre: Theatre, pbfs, cache_dir: Path,
                   tiles: list[tuple[int, int]],
                   max_rss_bytes: int, *, fill: bool = False) -> dict:
    """Pass 1: stream the PBF(s) into per-tile compact bucket files.

    One combined pass yields areas (building/landuse), place nodes and the
    highway/railway ways in their per-file iteration order, so the per-category
    source indices and object order are exactly those of the single-pass
    readers. Objects accumulate in a chunk (``BUCKET_CHUNK_ITEMS`` objects or
    ``BUCKET_CHUNK_POINTS`` vertices); a chunk is projected with one batched
    transform, bucketed, written and dropped, so peak memory does not grow
    with the number of objects beyond the node-location index. The index is
    disk-backed for country-sized PBFs and deleted afterwards.
    """
    import osmium
    from structure_fill import AREA_KEYS, WATERWAYS, excluded_area

    west, south, east, north = theatre.wgs84_bounds()

    def inside(lon: float, lat: float) -> bool:
        return west <= lon <= east and south <= lat <= north

    for stale in cache_dir.glob("*.bucket"):
        stale.unlink()
    cache_dir.mkdir(parents=True, exist_ok=True)

    tile_xs = [tile[0] for tile in tiles]
    tile_ys = [tile[1] for tile in tiles]
    min_tx, max_tx, min_ty, max_ty = min(tile_xs), max(tile_xs), min(tile_ys), max(tile_ys)

    seen_buildings: set[int] = set()
    seen_landuse: set[int] = set()
    seen_places: set[int] = set()
    seen_ways: set[int] = set()
    bridge_area_raw: list = []
    bridge_relations: list = []
    seen_bridge_areas: set[int] = set()
    seen_relations: set[int] = set()
    building_index = 0
    way_index = 0

    chunk: dict = {"buildings": [], "landuse": [], "places": [], "ways": []}
    state = {"items": 0, "points": 0, "chunks": 0, "limit": BUCKET_CHUNK_ITEMS}
    writers = {tile: BucketWriter(cache_dir / f"{tile[0]}_{tile[1]}.bucket")
               for tile in tiles}

    def flush() -> None:
        nonlocal building_index, way_index
        if not any(chunk.values()):
            return
        per_tile = {tile: {"buildings": [], "landuse": [], "places": [], "ways": []}
                    for tile in tiles}

        rings = projected_rings(theatre, chunk["buildings"], 3, 4)
        for item, projected in zip(chunk["buildings"], rings):
            outer, inners = projected[0], projected[1:]
            bbox = bbox_of_rings([outer, *inners])
            if bbox is None:
                continue
            for tile in tiles_for_bbox(bbox, tiles):
                per_tile[tile]["buildings"].append(
                    (item[0], item[1], item[2], outer, inners))

        rings = projected_rings(theatre, chunk["landuse"], 1, 2)
        for item, projected in zip(chunk["landuse"], rings):
            outer, inners = projected[0], projected[1:]
            bbox = bbox_of_rings([outer, *inners])
            if bbox is None:
                continue
            for tile in tiles_for_bbox(bbox, tiles):
                per_tile[tile]["landuse"].append((item[0], outer, inners))

        if chunk["places"]:
            lons = np.asarray([place[1] for place in chunk["places"]])
            lats = np.asarray([place[2] for place in chunk["places"]])
            px, py = project(theatre, lons, lats)
            for place, easting, northing in zip(chunk["places"], px.tolist(),
                                                py.tolist()):
                # Every tile needs every city/town node: `assign_core_distance`
                # tests the historic core of the *nearest* city/town, which may
                # be many kilometres away (spec 0009 era tuning). Cities/towns
                # are few, so duplicating them to the whole region is cheap and
                # keeps tiled output identical to the single pass.
                place_tiles = (tiles if place[0] in ("city", "town")
                               else tiles_for_bbox((easting, northing, easting,
                                                    northing), tiles))
                for tile in place_tiles:
                    per_tile[tile]["places"].append(place)

        projected_ways = _project_points(
            theatre, [item[3] for item in chunk["ways"]])
        for way, points in zip(chunk["ways"], projected_ways):
            bbox = bbox_of_points(points)
            if bbox is None:
                continue
            bucket = tiles_for_bbox(bbox, tiles)
            if not bucket:
                # A way read only from the outer lon/lat envelope may still carry
                # network statistics; give it a deterministic home tile.
                tx, ty = tile_of_point(points[0][0], points[0][1])
                bucket = [(min(max(tx, min_tx), max_tx),
                           min(max(ty, min_ty), max_ty))]
            stats_tile = min(bucket)
            item = (way[0], stats_tile, way[1], way[2], points)
            for tile in bucket:
                per_tile[tile]["ways"].append(item)

        for tile in tiles:
            if any(per_tile[tile].values()):
                writers[tile].add(per_tile[tile])
        state["chunks"] += 1
        state["items"] = 0
        state["points"] = 0
        state["limit"] = _chunk_limit(max_rss_bytes)
        for key in chunk:
            chunk[key] = []

    for pbf in pbf_paths(pbfs):
        # One fresh index per extract: see osm_processors()/read_osm(). A
        # shared sparse_file_array lost ~90 % of the second PBF's buildings.
        storage, index_path = location_storage(cache_dir, [pbf])
        print(f"Node locations: {storage.split(',', 1)[0]} ({Path(pbf).name})"
              + (f" ({index_path})" if index_path else ""))
        try:
            area_keys = ("building", *AREA_KEYS) if fill else ("building", "landuse")
            processor = (osmium.FileProcessor(str(pbf))
                         .with_locations(storage=storage)
                         .with_areas(osmium.filter.KeyFilter(*area_keys))
                         .with_filter(osmium.filter.KeyFilter(
                             *area_keys, "place", "highway", "railway",
                             "man_made", "type")))
            for obj in processor:
                if obj.is_node():
                    if obj.id in seen_places:
                        continue
                    kind = obj.tags.get("place")
                    if kind in ("city", "town", "village", "hamlet") and inside(
                            obj.location.lon, obj.location.lat):
                        seen_places.add(obj.id)
                        chunk["places"].append(
                            (kind, obj.location.lon, obj.location.lat,
                             obj.tags.get("name", "")))
                        state["items"] += 1
                elif obj.is_area():
                    tags = dict(obj.tags)
                    is_building = "building" in tags and tags["building"] != "no"
                    kind = tags.get("landuse")
                    if kind not in LANDUSE_KINDS:
                        kind = excluded_area(tags) if fill else None
                    if not is_building and kind is None:
                        continue
                    if not is_building:
                        if obj.id in seen_landuse:
                            continue
                        seen_landuse.add(obj.id)
                    for ring_index, outer in enumerate(obj.outer_rings()):
                        first = outer[0]
                        if not inside(first.lon, first.lat) \
                                or ring_index >= MAX_OUTER_RINGS:
                            break
                        ring = [(node.lon, node.lat) for node in outer]
                        inners = [[(node.lon, node.lat) for node in inner]
                                  for inner in obj.inner_rings(outer)]
                        points = len(ring) + sum(len(inner) for inner in inners)
                        if is_building:
                            # Footprint id = area id × 8 + outer ring: unique per polygon.
                            footprint_id = (obj.id << 3) | ring_index
                            if footprint_id in seen_buildings:
                                continue
                            seen_buildings.add(footprint_id)
                            chunk["buildings"].append(
                                (building_index, footprint_id, tags, ring, inners))
                            building_index += 1
                        else:
                            chunk["landuse"].append((kind, ring, inners))
                        state["items"] += 1
                        state["points"] += points
                elif obj.is_relation():
                    # A type=bridge relation lists the deck ways and may carry
                    # the name/start_date the deck ways lack (spec 0010 R03
                    # follow-up). It is not an area; keep it as metadata.
                    if obj.tags.get("type") == "bridge" \
                            and obj.id not in seen_relations:
                        seen_relations.add(obj.id)
                        bridge_relations.append((
                            obj.id, dict(obj.tags),
                            [(member.type, member.ref, member.role)
                             for member in obj.members]))
                elif obj.is_way():
                    tags = dict(obj.tags)
                    is_bridge_area = tags.get("man_made") == "bridge"
                    is_waterway = fill and tags.get("waterway") in WATERWAYS
                    if "highway" not in tags and "railway" not in tags \
                            and not is_bridge_area and not is_waterway:
                        continue
                    if obj.id in seen_ways:
                        continue
                    try:
                        coords = [(node.lon, node.lat) for node in obj.nodes]
                    except osmium.InvalidLocationError:
                        continue
                    if len(coords) < 2:
                        continue
                    if not any(inside(lon, lat) for lon, lat in coords):
                        continue
                    seen_ways.add(obj.id)
                    if is_bridge_area and len(coords) >= 4 \
                            and coords[0] == coords[-1]:
                        bridge_area_raw.append((tags, coords))
                    if "highway" not in tags and "railway" not in tags and not is_waterway:
                        continue
                    chunk["ways"].append((way_index, obj.id, tags, coords))
                    way_index += 1
                    state["items"] += 1
                    state["points"] += len(coords)

                if state["items"] >= state["limit"] \
                        or state["points"] >= BUCKET_CHUNK_POINTS:
                    flush()
        finally:
            if index_path is not None:
                index_path.unlink(missing_ok=True)
    flush()
    for writer in writers.values():
        writer.close()

    bridge_areas = []
    if bridge_area_raw:
        points = _project_points(theatre, [item[1] for item in bridge_area_raw])
        bridge_areas = [(ring, tags) for (tags, _), ring in
                        zip(bridge_area_raw, points)]
    from network import relation_bridge_tags
    print(f"Bridge metadata: {len(bridge_areas)} man_made=bridge area(s), "
          f"{len(bridge_relations)} type=bridge relation(s)")

    return {"buildings": building_index, "ways": way_index,
            "places": len(seen_places), "chunks": state["chunks"],
            "chunkLimit": state["limit"],
            "bridge_areas": bridge_areas,
            "bridge_way_dates": relation_bridge_tags(bridge_relations)}


def build_tile(theatre: Theatre, tile: tuple[int, int], payload: dict,
               *, ghsl_files, sample_height, era: dict, defaults: dict,
               roof_tags: dict, out: Path, regions: list[RegionBounds],
               landmark_rings, cache_dir: Path,
               landmark_bridge_ids: set[int] | frozenset[int] = frozenset(),
               landmark_bridge_rings=(),
               bridge_areas=None, bridge_way_dates=None) -> dict:
    """Pass 2: build the cells, blocks and count aggregates owned by one tile."""
    from network import Way, inherit_bridge_dates, process_way

    fill = era.get("_fill")
    footprints = build_footprints(theatre, payload["buildings"],
                                  payload["landuse"], payload["places"],
                                  ghsl_files, era, sample_height)
    if theatre.ownership == "extracts":
        footprints = owned_footprints(footprints, theatre, regions)
    # One ownership point: the footprint's output cell (simplified centroid).
    # A tile outputs a footprint iff that cell lies in the tile; the tile is
    # derived from the cell key, never from the unsimplified centroid.
    size = theatre.cell_size
    owned = [fp for fp in footprints
             if grid_tile("cell", *output_cell(fp, size), theatre) == tile]
    owned_indices = {fp.source_index for fp in owned}

    # Density groups (100 m cells keyed by the original centroid, as in the
    # single pass) and landmark suppression need margin footprints too. The
    # bucket already carries a 3 km read margin; 200 m is enough for a 100 m
    # cell or a landmark ring that crosses the tile edge, and region bounds
    # were applied by build_footprints. Decisions are computed for these
    # margin footprints exactly as in the single pass; only owned ones output.
    bw, bs, be, bn = tile_bounds(tile)
    margin = TILE_DECISION_MARGIN_M
    context = [fp for fp in footprints
               if fp.source_index in owned_indices
               or (bw - margin <= fp.polygon.centroid.x < be + margin
                   and bs - margin <= fp.polygon.centroid.y < bn + margin)]
    kept_all, _reasons, _reason_first, _suppressed = apply_era(
        context, era, landmark_rings)
    kept_indices = {fp.source_index for fp in kept_all}
    kept = [fp for fp in kept_all if fp.source_index in owned_indices]

    reasons = Counter()
    reason_first: dict[str, int] = {}
    suppressed = 0
    for fp in owned:
        if fp.reason.startswith("keep"):
            if fp.source_index not in kept_indices:
                suppressed += 1
            continue
        reasons[fp.reason] += 1
        reason_first.setdefault(fp.reason, fp.source_index)
    if suppressed:
        reasons["landmark"] = suppressed

    cells, archetypes, fits, fit_first, towers = generate_records(
        theatre, kept, defaults, roof_tags, sample_height, era=era)
    # A footprint in the read margin may own a tower whose block belongs to
    # this tile (spec 0010 P4c). Generate those towers here so exactly the
    # block owner writes them; owned footprints already produced theirs.
    towers += generate_margin_towers(
        theatre,
        [fp for fp in footprints if fp.source_index not in owned_indices],
        era, landmark_rings, sample_height)

    cell_lines: dict[tuple[int, int], list] = defaultdict(list)
    block_lines: dict[tuple[int, int], list] = defaultdict(list)
    net_ways = 0
    net_kinds: Counter = Counter()
    net_bridges: Counter = Counter()
    net_street: Counter = Counter()
    net_dropped: Counter = Counter()
    net_first: dict[str, int] = {}
    net_landmark_bridges: set[int] = set()
    tile_ways = [Way(way_id, tags, points)
                 for _index, _stats_tile, way_id, tags, points in payload["ways"]]
    fill_ways = tile_ways
    if fill:
        tile_ways = [way for way in tile_ways if "highway" in way.tags or "railway" in way.tags]
        payload = {**payload, "ways": [item for item in payload["ways"]
                                       if "highway" in item[3] or "railway" in item[3]]}
    if theatre.ownership == "extracts":
        owned_way_list = owned_ways(tile_ways, theatre, regions)
        owned_ids = {way.id for way in owned_way_list}
        tile_ways = owned_way_list
        payload = {**payload,
                   "ways": [item for item in payload["ways"]
                            if item[2] in owned_ids]}
    inherited = inherit_bridge_dates(tile_ways, bridge_areas or [],
                                     bridge_way_dates or {},
                                     era.get("bridges", {}).get("drop_structures", ()))
    if inherited:
        print(f"Tile {tile[0]}_{tile[1]}: {inherited} deck way(s) inherited "
              "bridge date/structure", flush=True)
    suppressed_bridges = set(landmark_bridge_ids) | landmark_ring_bridge_ways(
        tile_ways, landmark_bridge_rings)
    fill_network = defaultdict(list) if fill else None
    for (index, stats_tile, way_id, tags, points), way in zip(payload["ways"],
                                                              tile_ways):
        result = process_way(theatre, era, way, sample_height, suppressed_bridges)
        for grid, x, y, line in result.chunks:
            if fill_network is not None:
                fill_network[(grid, x, y)].append(line)
            if grid_tile(grid, x, y, theatre) == tile:
                target = block_lines if grid == "block" else cell_lines
                target[(x, y)].append(line)
        if tuple(stats_tile) == tile:
            net_ways += 1
            if result.street_site is not None:
                net_street[result.street_site] += 1
            if result.landmark_bridge is not None:
                net_landmark_bridges.add(result.landmark_bridge)
            elif result.kind is None:
                net_dropped[result.reason] += 1
                net_first.setdefault(result.reason, index)
            elif result.kept:
                net_kinds[result.kind] += 1
                if result.bridge is not None:
                    net_bridges[result.bridge] += 1
    if fill:
        from structure_fill import add_fill

        count = add_fill(theatre, era, cells, footprints, kept_all, payload["landuse"],
                         payload["places"], fill_network, fill_ways, landmark_rings,
                         ghsl_files, sample_height, defaults, roof_tags, regions, tile=tile)
    for key in cell_lines:
        cells[key]   # defaultdict: cells with only roads still get a file

    entries, skipped_cells, total_bytes = write_cells(
        theatre, cells, cell_lines, out, regions, tile=tile)
    block_entries, skipped_blocks = build_blocks(
        theatre, kept, towers, out, block_lines, regions, clean=False,
        summary=False, tile=tile)

    partial = {
        "tile": [tile[0], tile[1]],
        "bounds": list(tile_bounds(tile)),
        "footprints": len(owned),
        "kept": len(kept),
        "reasons": dict(reasons),
        "reason_first": reason_first,
        "suppressed": suppressed,
        "archetypes": dict(archetypes),
        "fits": dict(fits),
        "fit_first": {key: list(value) for key, value in fit_first.items()},
        "cells": entries,
        "blocks": block_entries,
        "skippedCells": skipped_cells,
        "skippedBlocks": skipped_blocks,
        "bytes": total_bytes,
        "network": {
            "ways": net_ways,
            "kinds": dict(net_kinds),
            "bridges": dict(net_bridges),
            "landmarkBridges": sorted(net_landmark_bridges),
            "dropped": dict(net_dropped),
            "droppedFirst": net_first,
            **({"streetDrops": dict(sorted(net_street.items()))}
               if net_street else {}),
        },
    }
    if fill:
        partial["procedural"] = count
        print(f"Tile {tile[0]}_{tile[1]}: {count} procedural records", flush=True)
    with (cache_dir / f"{tile[0]}_{tile[1]}.json").open("w") as handle:
        json.dump(partial, handle, indent=1)
    return partial


# The tile worker receives only a bucket path and a tile key over the task
# queue; everything else (theatre, era rules, sampler, output paths) is handed
# to the process once through the pool initializer. That keeps the per-tile
# work file-based and picklable, as the spec requires (spec 0010 P4b).
_TILE_CONTEXT: dict | None = None


def _init_tile_worker(context: dict) -> None:
    global _TILE_CONTEXT
    _TILE_CONTEXT = context


def _tile_task(task: dict) -> dict:
    """Build one tile in a worker process; return the traceback instead of raising.

    The parent logs the failure with the tile key, keeps the other tiles
    running, and fails the build after they finish (spec 0010 P4b).
    """
    context = _TILE_CONTEXT
    if context is None:  # pragma: no cover - a pool without the initializer
        raise RuntimeError("tile worker started without a context")
    tile = tuple(task["tile"])
    start = time.time()
    try:
        payload = read_bucket(Path(task["bucket"]))
        partial = build_tile(
            context["theatre"], tile, payload,
            ghsl_files=context["ghsl_files"],
            sample_height=context["sample_height"],
            era=context["era"], defaults=context["defaults"],
            roof_tags=context["roof_tags"], out=context["out"],
            regions=context["regions"],
            landmark_rings=context["landmark_rings"],
            cache_dir=context["cache_dir"],
            landmark_bridge_ids=context.get("landmark_bridge_ids", frozenset()),
            landmark_bridge_rings=context.get("landmark_bridge_rings", ()),
            bridge_areas=context.get("bridge_areas", []),
            bridge_way_dates=context.get("bridge_way_dates", {}))
        out = context["out"]
        outputs = [{"root": "bundle", "file": entry["file"],
                    "sha256": sha256_file(out / entry["file"])}
                   for entry in partial["cells"] + partial["blocks"]]
        cache_dir = context["cache_dir"]
        partial_name = f"{tile[0]}_{tile[1]}.json"
        outputs.append({"root": "cache", "file": partial_name,
                        "sha256": sha256_file(cache_dir / partial_name)})
        return {"tile": list(tile), "status": "built",
                "seconds": time.time() - start, "partial": partial,
                "outputs": outputs, "peak_rss_mb": peak_rss_mb()}
    except Exception:  # noqa: BLE001 - the parent reports tile + traceback
        return {"tile": list(tile), "status": "failed",
                "seconds": time.time() - start,
                "traceback": traceback.format_exc(),
                "peak_rss_mb": peak_rss_mb()}


def clean_stale_outputs(out: Path, entries: list[dict],
                        block_entries: list[dict]) -> int:
    """Delete bundle files no current tile partial lists (region shrink).

    Runs in the merge only, after the manifest is written; tile builds never
    delete anything (spec 0010 P4b).
    """
    removed = 0
    for directory, pattern, listed in (
            ("cells", "c_*.bin", {entry["file"] for entry in entries}),
            ("blocks", "b_*.bin", {entry["file"] for entry in block_entries})):
        for path in sorted((out / directory).glob(pattern)):
            if path.relative_to(out).as_posix() not in listed:
                path.unlink()
                removed += 1
    return removed


def merge_partials(theatre: Theatre, registry: list[str], era: dict,
                   partials: list[dict], landmarks, regions: list[RegionBounds],
                   out: Path, tile_count: int, timings: dict,
                   bucket_bytes: int) -> dict:
    """Merge per-tile partials into the single-pass bundle manifest."""
    merge_start = time.time()
    footprints = sum(part["footprints"] for part in partials)
    kept = sum(part["kept"] for part in partials)

    reason_totals: Counter = Counter()
    reason_first: dict[str, int] = {}
    for part in partials:
        reason_totals.update(part["reasons"])
        for key, value in part["reason_first"].items():
            if key not in reason_first or value < reason_first[key]:
                reason_first[key] = value
    dropped = {key: int(reason_totals[key])
               for key in sorted(reason_first, key=lambda key: reason_first[key])}
    dropped["density"] = int(reason_totals.get("density", 0))
    if reason_totals.get("landmark", 0):
        dropped["landmark"] = int(reason_totals["landmark"])

    archetypes: Counter = Counter()
    fit_totals: Counter = Counter()
    fit_first: dict[str, tuple] = {}
    for part in partials:
        archetypes.update(part["archetypes"])
        fit_totals.update(part["fits"])
        for key, value in part["fit_first"].items():
            value = tuple(value)
            if key not in fit_first or value < fit_first[key]:
                fit_first[key] = value
    fits = {key: int(fit_totals[key])
            for key in sorted(fit_totals, key=lambda key: fit_first[key])}

    net_ways = 0
    net_kinds: Counter = Counter()
    net_bridges: Counter = Counter()
    net_street: Counter = Counter()
    net_landmark_bridges: set[int] = set()
    net_dropped: Counter = Counter()
    net_first: dict[str, int] = {}
    for part in partials:
        network = part["network"]
        net_ways += network["ways"]
        net_kinds.update(network["kinds"])
        net_bridges.update(network["bridges"])
        net_street.update(network.get("streetDrops", {}))
        net_landmark_bridges.update(network.get("landmarkBridges", []))
        net_dropped.update(network["dropped"])
        for key, value in network["droppedFirst"].items():
            if key not in net_first or value < net_first[key]:
                net_first[key] = value
    network_order = sorted(net_dropped,
                           key=lambda key: (-net_dropped[key], net_first[key]))
    network_stats = {
        "ways": net_ways,
        "kept": sum(net_kinds.values()),
        "kinds": dict(sorted(net_kinds.items())),
        "bridges": dict(sorted(net_bridges.items())),
        "landmark_bridges": sorted(net_landmark_bridges),
        "dropped": {key: int(net_dropped[key]) for key in network_order[:12]},
    }
    if net_street:
        network_stats["street_drops"] = dict(sorted(net_street.items()))
        print(f"Post-war streets: {network_stats['street_drops']}")

    entries = sorted((entry for part in partials for entry in part["cells"]),
                     key=lambda entry: (entry["x"], entry["y"]))
    block_entries = sorted((entry for part in partials for entry in part["blocks"]),
                           key=lambda entry: (entry["x"], entry["y"]))
    skipped_cells = sum(part["skippedCells"] for part in partials)
    skipped_blocks = sum(part["skippedBlocks"] for part in partials)

    landmark_entries, skipped_landmarks = write_landmarks(theatre, landmarks, regions, out)
    if landmarks:
        print(f"Landmarks: {len(landmark_entries)} written, {skipped_landmarks} "
              f"owned by an earlier region (landmarks.json)")

    counts = {
        "footprints": footprints,
        "kept": kept,
        "dropped": dropped,
        "archetypes": dict(sorted(archetypes.items())),
        "fits": fits,
        "records": sum(e["records"] for e in entries),
        "meshes": sum(e["meshes"] for e in entries),
        "bytes": sum(e["bytes"] for e in entries),
        "blockMeshes": sum(e["meshes"] for e in block_entries),
        "lines": sum(e["lines"] for e in entries) + sum(e["lines"] for e in block_entries),
        "network": network_stats,
        "blockBytes": sum(e["bytes"] for e in block_entries),
        "landmarks": len(landmark_entries),
    }
    if era.get("_fill"):
        counts["procedural"] = sum(part["procedural"] for part in partials)
    manifest = assemble_manifest(theatre, registry, era, counts, entries,
                                 block_entries, out)
    removed = clean_stale_outputs(out, entries, block_entries)
    if removed:
        print(f"Cleaned {removed} stale cell/block file(s) no partial lists")
    timings["merge"] = time.time() - merge_start
    timings["total"] = (timings["read"] + timings["bucket"]
                        + timings["tiles"] + timings["merge"])
    print(f"Ownership: skipped {skipped_cells} cell(s) and {skipped_blocks} block(s) "
          f"owned by an earlier region (registry {registry})")
    print(f"Tiled: {tile_count} tile(s), bucket {bucket_bytes / 1_048_576:.1f} MiB; "
          f"pass 1 {timings['read'] + timings['bucket']:.0f} s, "
          f"tiles {timings['tiles']:.0f} s, merge {timings['merge']:.0f} s")
    print(f"Archetypes: {dict(archetypes.most_common())}")
    print(f"Fits: {fits}")
    print(f"Wrote {len(entries)} cells, {manifest['counts']['records']} records, "
          f"{manifest['counts']['meshes']} meshes, "
          f"{counts['bytes'] / 1_048_576:.1f} MiB → {out} "
          f"({timings['total']:.0f} s)")
    return manifest


def build_tiled(theatre: Theatre, osm_file, ghsl_files, sample_height,
                out_dir: Path, registry: list[str], regions: list[RegionBounds],
                landmark_specs, era: dict, defaults: dict, roof_tags: dict,
                cache_dir: Path | None, *, workers: int = 1,
                force: bool = False, input_hashes: dict | None = None,
                max_rss_gib: float = DEFAULT_MAX_RSS_GIB,
                prune_buckets: bool = False) -> dict:
    """Bucket once, build each 64 km tile (optionally in parallel), merge.

    Resume (spec 0010 P4b): ``buckets.done`` keys the bucketing pass by the
    pinned PBF hashes, bounds, read margin, ownership and code; a tile's
    ``<x>_<y>.done`` keys it by the bucket hash, era/config/registry/code/GHSL/
    height hashes, the hash of its resolved suppressing landmarks and the hashes
    of every file it wrote. A valid marker is skipped without reading the PBF;
    ``force`` ignores all markers. Only the merge deletes stale bundle files.

    Country scale (spec 0010 P4c): pass 1 streams in chunks, buckets are the
    compact per-tile zip format, the node index is disk-backed for large PBFs,
    ``max_rss_gib`` shortens chunks and limits workers, and
    ``prune_buckets`` deletes a tile's bucket once that tile has succeeded.
    """
    t0 = time.time()
    hashes = input_hashes or {}
    cache = cache_dir if cache_dir is not None else (TILE_CACHE_ROOT / theatre.id)
    cache.mkdir(parents=True, exist_ok=True)
    tiles = region_tiles(theatre.local_bounds())
    bucket_paths = {tile: cache / f"{tile[0]}_{tile[1]}.bucket" for tile in tiles}
    bridge_path = cache / "bridge-metadata.bin"
    lock = theatre.read_lock()
    bucket_key = {
        "pbfs": [entry.get("sha256") for entry in lock.get("osm", [])],
        "bounds": list(theatre.local_bounds()),
        "readMarginM": read_margin_m,
        "code": hashes.get("code"),
        # Ownership kind and pinned extract-outline digest: a changed .poly must
        # invalidate the bucket pass as well as every tile (spec 0010 P7 follow-up).
        "ownership": hashes.get("registry"),
        "bucketFormat": BUCKET_FORMAT_VERSION,
        "bridges": sha256_file(bridge_path) if bridge_path.is_file() else None,
    }
    if era.get("_fill"):
        bucket_key["fillInputs"] = True

    landmarks = resolve_landmarks(theatre, landmark_specs, osm_file) if landmark_specs else []
    landmark_rings = _landmark_rings(landmarks)

    marker_path = cache / "buckets.done"
    marker = None if force else read_marker(marker_path)
    reusable = (marker is not None and marker.get("key") == bucket_key
                and all(path.is_file() for path in bucket_paths.values()))
    t_read = t_bucket = t0
    if reusable:
        bucket_bytes = sum(path.stat().st_size for path in bucket_paths.values())
        print(f"Buckets: reusing {len(tiles)} bucket(s) from {cache} "
              f"({bucket_bytes / 1_048_576:.1f} MiB)")
        append_build_log(cache, "bucket", "skipped", 0.0,
                         byte_count=bucket_bytes, extra={"phase": "bucket"})
    else:
        # One streaming pass over the PBF(s): areas, place nodes and ways are
        # projected, bucketed and written chunk by chunk (spec 0010 P4c).
        stats = _bucket_stream(theatre, osm_file, cache, tiles,
                               int(max_rss_gib * 1_073_741_824),
                               fill=bool(era.get("_fill")))
        # Bridge areas and relation tags are needed by every tile; a sidecar
        # keeps them available to a resumed build without another PBF pass.
        write_bridge_metadata(bridge_path, stats.pop("bridge_areas", []),
                              stats.pop("bridge_way_dates", {}))
        bucket_key["bridges"] = sha256_file(bridge_path)
        t_read = t0                    # one streaming pass covers read + bucket
        t_bucket = time.time()
        bucket_bytes = sum(path.stat().st_size for path in bucket_paths.values())
        write_marker(marker_path, {"version": 1, "key": bucket_key,
                                   "tiles": [list(tile) for tile in tiles]})
        append_build_log(cache, "bucket", "built", t_bucket - t0,
                         byte_count=bucket_bytes,
                         extra={"phase": "bucket", **stats})
        print(f"Tiles: {len(tiles)} build tile(s) {sorted(tiles)}; "
              f"{stats['buildings']} buildings, {stats['ways']} ways, "
              f"{stats['places']} places; bucket {bucket_bytes / 1_048_576:.1f} MiB "
              f"in {stats['chunks']} chunk(s) ({t_bucket - t0:.0f} s)")

    bridge_areas, bridge_way_dates = read_bridge_metadata(bridge_path)

    out = out_dir
    # Create the product directories but never delete here: the merge removes
    # files no partial lists, so a resumed build keeps skipped tiles' outputs.
    (out / "cells").mkdir(parents=True, exist_ok=True)
    (out / "blocks").mkdir(parents=True, exist_ok=True)
    tile_hashes = {
        "era": hashes.get("era"),
        "config": hashes.get("config"),
        "registry": hashes.get("registry"),
        "code": hashes.get("code"),
        # Elevations are baked into every record and GHSL decides the era mask,
        # so both inputs invalidate tiles even though the bucket pass ignores
        # them (spec 0010 P4 follow-up).
        "ghsl": hashes.get("ghsl"),
        "heights": hashes.get("heights"),
    }
    # A landmark edit must rebuild only the tiles its suppression can reach;
    # the merge rewrites landmarks.json for every build anyway.
    tile_landmarks = landmark_tile_keys(landmarks, tiles)
    tile_keys = {}
    for tile in tiles:
        path = bucket_paths[tile]
        # --prune-buckets may have removed a bucket after an earlier success:
        # the marker's other input hashes plus its output list still validate
        # the tile, so a missing bucket hashes as None.
        tile_keys[tile] = {
            "bucket": sha256_file(path) if path.is_file() else None,
            **tile_hashes,
            "landmark": tile_landmarks[tile],
        }

    partials: dict[tuple[int, int], dict] = {}
    scheduled = []
    rebuilt: Counter = Counter()
    reused_tiles = 0
    tile_start = time.time()
    for tile in sorted(tiles):
        name = f"{tile[0]}_{tile[1]}"
        partial_path = cache / f"{name}.json"
        marker = None if force else read_marker(cache / f"{name}.done")
        if (marker is not None and marker.get("key") == tile_keys[tile]
                and marker_outputs_valid(marker, out, cache)
                and partial_path.is_file()):
            partial = json.loads(partial_path.read_text())
            partials[tile] = partial
            reused_tiles += 1
            append_build_log(cache, name, "skipped", 0.0, **partial_stats(partial))
            if prune_buckets:
                # A validated tile marker means its output is complete, so a
                # kept bucket is not needed even though this run skipped it.
                bucket_paths[tile].unlink(missing_ok=True)
        else:
            scheduled.append(tile)
            if force:
                rebuilt["force"] += 1
            elif marker is None:
                rebuilt["no done marker"] += 1
            elif marker.get("key") != tile_keys[tile]:
                old_key = marker.get("key") or {}
                for part, value in tile_keys[tile].items():
                    if old_key.get(part) != value:
                        rebuilt[part] += 1
            else:
                # The key matches but an output file is gone or no longer hashes
                # as recorded (a partial or cell/block was edited or truncated).
                rebuilt["missing/corrupt output"] += 1

    if scheduled:
        print(f"Pass 2: {len(tiles)} tile(s): {reused_tiles} reused, "
              f"{len(scheduled)} rebuilt")
        for reason, count in sorted(rebuilt.items()):
            print(f"  rebuilt ({reason}): {count} tile(s)")
    else:
        print(f"Pass 2: {len(tiles)} tile(s): all {reused_tiles} reused")

    context = {
        "theatre": theatre,
        "ghsl_files": ghsl_files,
        "sample_height": sample_height,
        "era": era,
        "defaults": defaults,
        "roof_tags": roof_tags,
        "out": out,
        "regions": regions,
        "landmark_rings": landmark_rings,
        "landmark_bridge_rings": _bridge_rings(landmarks),
        "landmark_bridge_ids": frozenset(landmark_bridge_ways(landmarks)),
        "bridge_areas": bridge_areas,
        "bridge_way_dates": bridge_way_dates,
        "cache_dir": cache,
    }

    def accept(result: dict) -> None:
        tile = tuple(result["tile"])
        name = f"{tile[0]}_{tile[1]}"
        if result["status"] == "failed":
            failures.append((tile, result["traceback"]))
            append_build_log(cache, name, "failed", result["seconds"],
                             peak=result["peak_rss_mb"])
            return
        partials[tile] = result["partial"]
        write_marker(cache / f"{name}.done",
                     {"version": 1, "tile": list(tile),
                      "key": tile_keys[tile], "outputs": result["outputs"]})
        append_build_log(cache, name, "built", result["seconds"],
                         peak=result["peak_rss_mb"],
                         **partial_stats(result["partial"]))
        if prune_buckets:
            # The tile has succeeded and its outputs are hashed in the marker;
            # the bucket is no longer needed for this run (resume rebuilds it).
            bucket_paths[tile].unlink(missing_ok=True)

    failures: list[tuple[tuple[int, int], str]] = []
    if scheduled:
        effective_workers = workers
        if workers > 1:
            measured = measured_tile_peak_mb(cache)
            peak_mb = measured or TILE_PEAK_ESTIMATE_MB
            fits = max(1, int(max_rss_gib * 1024.0 // peak_mb))
            effective_workers = min(workers, fits)
            source = "measured" if measured else "estimated"
            print(f"Workers: {workers} requested, {effective_workers} used "
                  f"({max_rss_gib:g} GiB cap, {peak_mb:.0f} MiB/tile {source})")
        jobs = [{"tile": list(tile), "bucket": str(bucket_paths[tile])}
                for tile in scheduled]
        _init_tile_worker(context)
        if effective_workers > 1:
            try:
                mp_context = multiprocessing.get_context("fork")
            except ValueError:  # pragma: no cover - Windows
                mp_context = multiprocessing.get_context()
            with ProcessPoolExecutor(max_workers=effective_workers,
                                     mp_context=mp_context,
                                     initializer=_init_tile_worker,
                                     initargs=(context,)) as pool:
                futures = {pool.submit(_tile_task, job): tuple(job["tile"])
                           for job in jobs}
                for future in as_completed(futures):
                    tile = futures[future]
                    try:
                        accept(future.result())
                    except Exception:  # noqa: BLE001 - worker died / unpickling
                        failures.append((tile, traceback.format_exc()))
                        append_build_log(cache, f"{tile[0]}_{tile[1]}", "failed", 0.0)
        else:
            for job in jobs:
                accept(_tile_task(job))
    t_tiles = time.time()

    if failures:
        for tile, text in failures:
            print(f"Build tile {tile[0]}_{tile[1]} failed:\n{text}", file=sys.stderr)
        raise SystemExit(
            f"Tiled build failed: {len(failures)} of {len(tiles)} tile(s) failed "
            f"({', '.join(f'{tile[0]}_{tile[1]}' for tile, _ in failures)})")

    ordered = [partials[tile] for tile in sorted(tiles)]
    timings = {
        "read": t_read - t0,
        "bucket": t_bucket - t_read,
        "tiles": t_tiles - max(t_bucket, tile_start),
        "merge": 0.0,
        "total": 0.0,
    }
    manifest = merge_partials(theatre, registry, era, ordered, landmarks,
                              regions, out, len(tiles), timings, bucket_bytes)
    append_build_log(cache, "merge", "built", timings["merge"],
                     footprints=manifest["counts"]["footprints"],
                     records=manifest["counts"]["records"],
                     lines=manifest["counts"]["lines"],
                     byte_count=(manifest["counts"]["bytes"]
                                 + manifest["counts"]["blockBytes"]))
    return manifest


def landmarks_only(theatre: Theatre, *, out_dir: Path | None = None,
                   registry: list[str] | None = None,
                   landmarks_file: Path | None = None) -> dict:
    """Rewrite only ``landmarks.json`` and the manifest fields it feeds.

    This is the merge step's landmark half without rebuilding cells or blocks
    (spec 0009 step 13e). It resolves the footprints from the pinned PBF(s),
    rewrites ``landmarks.json`` byte-for-byte as a full build would, and updates
    ``counts.landmarks`` in the existing manifest. No cell, block, source or
    attribution file is touched.
    """
    from fetch_structure_sources import osm_paths

    if registry is None:
        registry = load_registry()
    if theatre.id in registry:
        registry = list(registry[:registry.index(theatre.id) + 1])
    regions = region_entries(theatre, registry)
    if out_dir is None:
        out_dir = theatre.output_dir()
    if landmarks_file is None:
        landmarks_file = default_landmarks_path(theatre.id)
    manifest_path = out_dir / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"{manifest_path}: no bundle manifest; run a full build "
                         "before --landmarks-only")

    # replace_generic footprints suppress generic records inside the cells and a
    # bridge landmark suppresses its way's or area's generic bridge line, so a
    # landmarks-only rewrite is valid while that set is unchanged. A new
    # replace_generic = false landmark of another kind (a dam, say) touches only
    # landmarks.json and is safe here; adding or removing suppression is not.
    def suppression_keys(entries):
        return sorted((e["id"], e.get("kind"), json.dumps(e.get("ring")))
                      for e in entries
                      if e.get("replace_generic")
                      or e.get("kind") in ("bridge_bascule", "bridge_arch"))

    old_path = out_dir / "landmarks.json"
    old_bytes = old_path.read_bytes() if old_path.is_file() else None
    old_entries = json.loads(old_bytes)["landmarks"] if old_bytes else []

    landmark_specs = load_landmarks(landmarks_file)
    landmarks = (resolve_landmarks(theatre, landmark_specs, osm_paths(theatre))
                 if landmark_specs else [])
    entries, skipped = write_landmarks(theatre, landmarks, regions, out_dir)
    if suppression_keys(entries) != suppression_keys(old_entries):
        if old_bytes is not None:
            old_path.write_bytes(old_bytes)
        elif old_path.exists():
            old_path.unlink()
        raise SystemExit("--landmarks-only: replace_generic footprints changed, which "
                         "affects generic suppression in the cells; run a full build")

    manifest = json.loads(manifest_path.read_text())
    counts = manifest.setdefault("counts", {})
    counts["landmarks"] = len(entries)
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"Landmarks: {len(entries)} written, {skipped} owned by an earlier "
          f"region (landmarks.json); manifest counts.landmarks = {len(entries)}")
    return manifest


def build(theatre: Theatre, args, *, osm_file: Path | list[Path] | None = None,
          ghsl_files: list[Path] | None = None, sample_height=None,
          out_dir: Path | None = None, registry: list[str] | None = None,
          landmarks_file: Path | None = None, tiled: bool = True,
          tile_cache_dir: Path | None = None, workers: int = 1,
          force: bool = False, era_override: dict | None = None,
          max_rss_gib: float = DEFAULT_MAX_RSS_GIB,
          prune_buckets: bool = False) -> dict:
    """Build one theatre bundle.

    ``osm_file`` is one PBF path or an ordered list of them (several Geofabrik
    extracts, first occurrence wins). The other keyword arguments exist so
    ``test_structures_fixture.py`` can run this real pipeline offline on a tiny
    hand-made OSM file; they default to today's pinned inputs and outputs (lock
    file, GHSL tiles, theatre heightmap, bundle directory,
    ``theatres/structures-regions.toml``). ``ghsl_files=[]`` yields zeros for
    every footprint (``ghsl_fraction`` starts from zeros). ``registry`` is the
    ownership order; the builder writes only cells and blocks this theatre owns.
    ``landmarks_file`` defaults to ``theatres/<id>/landmarks.toml``; a missing
    file means the region has no landmarks (spec 0009 step 13a).

    ``tiled=True`` (the default) runs the 64 km build-tile path (spec 0010 P4a):
    one bucketing pass over the inputs, then each tile builds its owned
    cells/blocks and a JSON partial, then the partials merge into the same
    manifest. ``tiled=False`` is the single reference pass, kept for fixtures
    and tests (``--single-pass`` on the command line). ``tile_cache_dir``
    overrides ``~/.cache/iron-skies/tiles/<id>`` (tests use a temporary path).
    ``workers`` builds tiles in parallel (spec 0010 P4b), ``force`` ignores the
    resume markers, and ``era_override`` replaces the loaded era rules (a test
    hook: its content hash keys the tiles like the era file does).
    """
    from fetch_structure_sources import ghsl_paths, osm_paths
    from structure_fill import settings as fill_settings

    if registry is None:
        registry = load_registry()
    # Only this region and the regions before it can own its cells, so the
    # manifest and the tile keys use that prefix: appending a later region to
    # the registry must not change (or invalidate) an earlier region's bundle.
    if theatre.id in registry:
        registry = list(registry[:registry.index(theatre.id) + 1])
    regions = region_entries(theatre, registry)
    if osm_file is None:
        osm_file = osm_paths(theatre)
    if ghsl_files is None:
        ghsl_files = ghsl_paths(theatre)
    if sample_height is None:
        sample_height = height_sampler(theatre)
    if out_dir is None:
        out_dir = theatre.output_dir()
    if landmarks_file is None:
        landmarks_file = default_landmarks_path(theatre.id)

    landmark_specs = load_landmarks(landmarks_file)
    era_name = theatre.config.get("era", "normandy")
    if era_override is not None:
        from copy import deepcopy

        era = deepcopy(era_override)
        era_digest = value_hash(era_override)
    else:
        era = load_era(era_name)
        era_digest = file_hash(ERA_ROOT / f"{era_name}.toml")
    prepare_era_sites(era, theatre)
    if fill := fill_settings(era, theatre.config):
        if fill["mode"] == "sparse" and not ghsl_files:
            raise ValueError("[fill] sparse mode requires GHSL 1975 raster inputs")
        era["_fill"] = fill
    defaults, roof_tags = archetype_defaults(era)
    if tiled:
        config_path = theatre.lock_path.with_name("structures.toml")
        input_hashes = {
            "code": code_hash(),
            "era": era_digest,
            "config": file_hash(config_path),
            "registry": value_hash([(region.id, list(region.bounds_m),
                                     region.ownership, region.poly_sha)
                                    for region in regions]),
            "landmarks": file_hash(landmarks_file),
            # GHSL decides the era mask and the installed height sources decide
            # elevations and bridge types, so both invalidate tiles too.
            "ghsl": value_hash(sorted(file_hash(Path(path)) for path in ghsl_files)),
            "heights": value_hash(sample_height.describe()
                                  if hasattr(sample_height, "describe") else "custom"),
        }
        if fill:
            input_hashes["era"] = value_hash([era_digest, fill])
        return build_tiled(theatre, osm_file, ghsl_files, sample_height,
                           out_dir, registry, regions, landmark_specs, era,
                           defaults, roof_tags, tile_cache_dir, workers=workers,
                           force=force, input_hashes=input_hashes,
                           max_rss_gib=max_rss_gib,
                           prune_buckets=prune_buckets)
    return build_single(theatre, osm_file, ghsl_files, sample_height,
                        out_dir, registry, regions, landmark_specs, era,
                        defaults, roof_tags)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--theatre", required=True)
    parser.add_argument("--single-pass", action="store_true",
                        help="build the whole region in one pass (no tile reuse; "
                             "fixtures and tests only)")
    parser.add_argument("--tiled", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--workers", type=int, default=1,
                        help="per-tile builder processes with the tiled build "
                             "(default 1)")
    parser.add_argument("--force", action="store_true",
                        help="ignore the bucket/tile done markers and rebuild")
    parser.add_argument("--max-rss-gib", type=float, default=DEFAULT_MAX_RSS_GIB,
                        help="memory cap for pass 1 chunking and tile workers "
                             f"(default {DEFAULT_MAX_RSS_GIB:g})")
    parser.add_argument("--prune-buckets", action="store_true",
                        help="delete a tile's bucket once that tile has succeeded")
    parser.add_argument("--landmarks-only", action="store_true",
                        help="rewrite only landmarks.json and counts.landmarks "
                             "in the existing bundle (spec 0009 step 13e)")
    parser.add_argument("--tile-cache", type=Path, default=None,
                        help="bucket/marker directory (default ~/.cache/iron-skies/"
                             "tiles/<id>); use separate ones for parallel worktrees")
    args = parser.parse_args(argv)
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    if args.single_pass and args.tiled:
        parser.error("--single-pass and --tiled are mutually exclusive")
    if args.workers > 1 and args.single_pass:
        parser.error("--workers requires the tiled build (default)")
    if args.prune_buckets and args.single_pass:
        parser.error("--prune-buckets requires the tiled build (default)")
    if args.max_rss_gib <= 0:
        parser.error("--max-rss-gib must be positive")
    if args.landmarks_only:
        if args.single_pass or args.force or args.prune_buckets:
            parser.error("--landmarks-only cannot be combined with --single-pass, "
                         "--force or --prune-buckets")
        landmarks_only(load_theatre(args.theatre))
        return 0
    build(load_theatre(args.theatre), args, tiled=not args.single_pass,
          workers=args.workers, force=args.force,
          max_rss_gib=args.max_rss_gib, prune_buckets=args.prune_buckets,
          tile_cache_dir=args.tile_cache)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
