"""Roads, railways and bridges for the world-structures bundle (spec 0009 steps 11–12).

Reads highway/railway ways from the pinned regional PBF, applies the era rules,
classifies each way into a line kind, picks a bridge type for ``bridge=*``
segments, simplifies and splits long ways into ≤600 m chunks and assigns each
chunk to a cell: major roads and railways to the 8 km block cells (drawn to
21 km), minor roads to the 2 km instance cells (drawn to 5 km).
"""

from __future__ import annotations

import math
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from structures_common import (  # noqa: E402
    BRIDGE_ID, LINE_BRIDGE, LINE_DISUSED, LINE_KIND_ID, LINE_MOVABLE, MINOR_KIND_START,
    Line, Theatre, pbf_paths,
)

MAX_CHUNK_M = 600.0
# Bridges are kept as one deck per way so the runtime can span the gap between
# abutments. An OSM way can still be tagged bridge=* along a multi-kilometre
# section (a long rail viaduct, or a way whose whole length carries the tag);
# splitting at 1,200 m keeps every rendered piece within the checker's 650 m
# midpoint slack while leaving ordinary bridges (<600 m) as a single deck.
BRIDGE_CHUNK_M = 1200.0
SIMPLIFY_M = 0.8
MIN_BRIDGE_M = 6.0           # shorter "bridges" are culverts: drawn as plain road
WIDTH = {
    "primary": 7.5, "secondary": 6.5, "tertiary": 5.5, "minor": 4.5, "lane": 3.2,
    "rail": 3.8, "narrow_gauge": 3.0, "rail_service": 3.2,
}
ROAD_KIND = {
    "primary": "primary", "primary_link": "primary",
    "trunk": "primary", "trunk_link": "primary",
    "secondary": "secondary", "secondary_link": "secondary",
    "tertiary": "tertiary", "tertiary_link": "tertiary",
    "residential": "minor", "unclassified": "minor", "living_street": "minor",
    "track": "lane",
}


@dataclass
class Way:
    id: int
    tags: dict
    points: list          # local metres [(east, north), ...]


def parse_year(value: str | None) -> int | None:
    from build_structures import parse_year as _parse

    return _parse(value)


def classify_way(tags: dict, era: dict) -> tuple[str | None, int, str]:
    """Return (line kind or None, flags, reason) for one OSM way."""
    roads = era.get("roads", {})
    railways = era.get("railways", {})
    if tags.get("tunnel") in ("yes", "culvert", "building_passage"):
        return None, 0, "tunnel"
    year = parse_year(tags.get("start_date") or tags.get("opening_date"))
    if year is not None and year > era.get("year", 1944):
        return None, 0, "start_date"
    highway = tags.get("highway")
    if highway:
        if highway in roads.get("drop", []):
            return None, 0, f"drop:{highway}"
        # Dual carriageways of trunk roads are post-war; single trunk roads are
        # the old routes nationales.
        if highway.startswith("trunk") and tags.get("oneway") == "yes" \
                and roads.get("drop_oneway_trunk", True):
            return None, 0, "dual_carriageway"
        if highway == "track" and tags.get("tracktype") not in roads.get(
                "track_types", ("grade1", "grade2")):
            return None, 0, "track"
        kind = ROAD_KIND.get(highway)
        return (kind, 0, "road") if kind else (None, 0, f"highway:{highway}")
    railway = tags.get("railway")
    if railway:
        keep = railways.get("keep", ["rail", "narrow_gauge"])
        if railway not in keep:
            return None, 0, f"railway:{railway}"
        for key, value in railways.get("drop_tags", {}).items():
            if tags.get(key) == value:
                return None, 0, f"{key}={value}"
        flags = LINE_DISUSED if railway in ("disused", "abandoned", "preserved") else 0
        if railway == "narrow_gauge":
            return "narrow_gauge", flags, "rail"
        if tags.get("service") in ("yard", "siding", "spur", "crossover"):
            return "rail_service", flags, "rail"
        return "rail", flags, "rail"
    return None, 0, "other"


def line_length(points) -> float:
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:]))


def bridge_type(tags: dict, kind: str, length: float, depth: float) -> tuple[str, int]:
    """Pick a bridge archetype and extra flags from tags, carried mode and size.

    ``depth`` is how far the ground under the deck drops below the abutments.
    """
    movable = tags.get("bridge:movable") or (
        "bascule" if tags.get("bridge") == "movable" else None)
    if movable:
        # Bascules get their own lifting-leaf model; swing/lift spans are girders.
        return ("bascule" if movable == "bascule" else "girder"), LINE_MOVABLE
    structure = tags.get("bridge:structure", "")
    if structure == "arch":
        return ("viaduct" if length > 60 else "stone_arch"), 0
    if structure in ("truss", "suspension", "cable-stayed", "cantilever"):
        return "truss", 0
    if structure in ("beam", "girder", "simple-suspension", "humpback"):
        return ("stone_arch" if structure == "humpback" else "girder"), 0
    if tags.get("bridge") == "viaduct":
        return "viaduct", 0
    rail = kind in ("rail", "narrow_gauge", "rail_service")
    if rail:
        if length < 25:
            return "stone_arch", 0
        if depth > 10:
            return "viaduct", 0
        return ("girder" if length < 40 else "truss"), 0
    if length < 120:
        return ("viaduct" if depth > 12 and length > 40 else "stone_arch"), 0
    return "girder", 0


def split_line(points, max_length: float = MAX_CHUNK_M) -> list[list]:
    """Split a polyline into chunks no longer than max_length (sharing endpoints).

    Long straight segments are subdivided first, so a chunk never exceeds the
    limit even when simplification left a multi-kilometre segment.
    """
    dense = [points[0]]
    for a, b in zip(points, points[1:]):
        segment = math.hypot(b[0] - a[0], b[1] - a[1])
        pieces = max(1, math.ceil(segment / (max_length * 0.5)))
        for k in range(1, pieces + 1):
            t = k / pieces
            dense.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    chunks, current, run = [], [dense[0]], 0.0
    for a, b in zip(dense, dense[1:]):
        segment = math.hypot(b[0] - a[0], b[1] - a[1])
        if run + segment > max_length and len(current) > 1:
            chunks.append(current)
            current, run = [a], 0.0
        current.append(b)
        run += segment
    if len(current) > 1:
        chunks.append(current)
    return chunks


def read_ways(theatre: Theatre, pbfs: Path | list[Path],
              cache_dir: Path | None = None) -> list[Way]:
    """Read highway/railway ways from one extract or an ordered list of them.

    A way present in several overlapping extracts is kept once, from the first
    extract in the list; per-file iteration order is otherwise unchanged. Large
    inputs use the disk-backed node index (spec 0010 P4c); the tiled build uses
    the streaming pass instead of this list-returning reader.
    """
    import osmium

    from build_structures import CACHE, location_storage, project

    west, south, east, north = theatre.wgs84_bounds()
    raw = []
    seen = set()
    storage, index_path = location_storage(
        cache_dir if cache_dir is not None else CACHE, pbfs)
    try:
        for pbf in pbf_paths(pbfs):
            processor = (osmium.FileProcessor(str(pbf))
                         .with_locations(storage=storage)
                         .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
                         .with_filter(osmium.filter.KeyFilter("highway", "railway")))
            for way in processor:
                if way.id in seen:
                    continue
                try:
                    coords = [(n.lon, n.lat) for n in way.nodes]
                except osmium.InvalidLocationError:
                    continue
                if len(coords) < 2:
                    continue
                if not any(west <= lon <= east and south <= lat <= north
                           for lon, lat in coords):
                    continue
                seen.add(way.id)
                raw.append((way.id, dict(way.tags), coords))
    finally:
        if index_path is not None:
            index_path.unlink(missing_ok=True)
    lons = np.asarray([c[0] for _, _, coords in raw for c in coords])
    lats = np.asarray([c[1] for _, _, coords in raw for c in coords])
    xs, ys = project(theatre, lons, lats)
    ways, offset = [], 0
    for way_id, tags, coords in raw:
        n = len(coords)
        ways.append(Way(way_id, tags, list(zip(xs[offset:offset + n].tolist(),
                                               ys[offset:offset + n].tolist()))))
        offset += n
    return ways


@dataclass
class WayResult:
    """One way's classification and region-clipped line chunks.

    ``kind`` is ``None`` for a dropped way; ``kept`` is false for a way that
    classifies but is too short to draw (the single pass counts neither).
    ``bridge`` is the counted bridge archetype, or ``None`` when the way is not
    a bridge. ``chunks`` are ``(grid, x, y, Line)`` in cell/block coordinates.
    """

    kind: str | None
    reason: str = ""
    kept: bool = False
    bridge: str | None = None
    landmark_bridge: int | None = None
    chunks: list = field(default_factory=list)


def process_way(theatre: Theatre, era: dict, way: Way, sample_height,
                landmark_bridge_ids: frozenset[int] | set[int] = frozenset()
                ) -> WayResult:
    """Classify, split and assign one way (shared by both build paths).

    A way whose bridge is drawn by a ``bridge_bascule`` landmark is suppressed:
    emitting the generic deck and frame as well would double the bridge. It is
    reported in ``landmark_bridge`` so the manifest records the way id.
    """
    from shapely.geometry import LineString

    w, s, e, n = theatre.local_bounds()
    kind, flags, reason = classify_way(way.tags, era)
    if kind is None:
        return WayResult(None, reason)
    points = way.points
    if len(points) > 2:
        simplified = LineString(points).simplify(SIMPLIFY_M, preserve_topology=False)
        points = list(simplified.coords)
    length = line_length(points)
    if length < 1.0:
        return WayResult(kind)
    bridge = "none"
    counted_bridge = None
    if (way.id in landmark_bridge_ids
            and way.tags.get("bridge") not in (None, "no")
            and length >= MIN_BRIDGE_M):
        return WayResult(kind, kept=False, landmark_bridge=way.id)
    if way.tags.get("bridge") not in (None, "no") and length >= MIN_BRIDGE_M:
        ends = (sample_height(*points[0]) + sample_height(*points[-1])) * 0.5
        steps = max(2, int(length / 10))
        ground = min(sample_height(points[0][0] + (points[-1][0] - points[0][0]) * t / steps,
                                   points[0][1] + (points[-1][1] - points[0][1]) * t / steps)
                     for t in range(steps + 1))
        bridge, extra = bridge_type(way.tags, kind, length, max(ends - ground, 0.0))
        flags |= LINE_BRIDGE | extra
        counted_bridge = bridge
    width = WIDTH[kind]
    lanes = way.tags.get("lanes")
    if kind in ("primary", "secondary") and lanes and lanes.isdigit() and int(lanes) >= 3:
        width += 2.5
    major = LINE_KIND_ID[kind] < MINOR_KIND_START
    grid, size = ("block", theatre.block_size) if major else ("cell", theatre.cell_size)
    chunks = split_line(points, BRIDGE_CHUNK_M) if bridge != "none" \
        else split_line(points)
    result = WayResult(kind, kept=True, bridge=counted_bridge)
    for chunk in chunks:
        mid = chunk[len(chunk) // 2]
        if not (w <= mid[0] < e and s <= mid[1] < n):
            continue
        key = (math.floor(mid[0] / size), math.floor(mid[1] / size))
        ox, oy = key[0] * size, key[1] * size
        result.chunks.append((
            grid, key[0], key[1],
            Line(LINE_KIND_ID[kind], flags, BRIDGE_ID[bridge], width,
                 [(x - ox, y - oy) for x, y in chunk])))
    return result


def build_network(theatre: Theatre, era: dict, ways: list[Way], sample_height,
                  landmark_bridge_ids: set[int] | frozenset[int] = frozenset()):
    """Return ({(grid, x, y): [Line]}, stats) where grid is 'cell' or 'block'."""
    out: dict[tuple[str, int, int], list[Line]] = defaultdict(list)
    reasons = Counter()
    kinds = Counter()
    bridges = Counter()
    landmark_bridges: set[int] = set()
    for way in ways:
        result = process_way(theatre, era, way, sample_height,
                             landmark_bridge_ids)
        if result.kind is None:
            reasons[result.reason] += 1
            continue
        if result.landmark_bridge is not None:
            landmark_bridges.add(result.landmark_bridge)
            continue
        if not result.kept:
            continue
        for grid, x, y, line in result.chunks:
            out[(grid, x, y)].append(line)
        kinds[result.kind] += 1
        if result.bridge is not None:
            bridges[result.bridge] += 1
    stats = {
        "ways": len(ways),
        "kept": sum(kinds.values()),
        "kinds": dict(sorted(kinds.items())),
        "bridges": dict(sorted(bridges.items())),
        "landmark_bridges": sorted(landmark_bridges),
        "dropped": dict(reasons.most_common(12)),
    }
    return out, stats
