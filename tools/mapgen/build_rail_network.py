#!/usr/bin/env python3
"""Build connected continental railway graphs in ISRN v1 format (Spec 0062, ADR-0032).

Reads already-pinned regional Geofabrik OSM PBF extracts and ``era/<region>.toml``
rules without modifying ``StructureCell`` v2 (ISST v2). Preserves railway tunnels
bounded by ``TunnelPortal`` nodes, parses historical track gauges
(1435/1520/1668/1000/750 mm) with strict gauge breaks, stitches cross-border
endpoints within <= 15 m, mirrors ``BridgeGeometry.ComputeCellBridgeId`` for
automatic ADR-0023 collapsed-bridge coupling, simplifies polylines to <= 1.0 m
lateral error, and emits zlib-compressed little-endian ``ISRN`` v1 binary files.
"""

from __future__ import annotations

import argparse
import math
import struct
import sys
import tomllib
import zlib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from network import MIN_BRIDGE_M, bridge_type, line_length, parse_year  # noqa: E402
from structures_common import (  # noqa: E402
    BRIDGE_ID,
    CRS,
    ERA_ROOT,
    LINE_KIND_ID,
    MINOR_KIND_START,
    ORIGIN_EASTING,
    ORIGIN_NORTHING,
    pbf_paths,
)

ISRN_MAGIC = b"ISRN"
ISRN_VERSION = 1
ISRN_FLAG_ZLIB = 1

FNV_OFFSET = 14695981039346656037
FNV_PRIME = 1099511628211
MASK64 = 0xFFFFFFFFFFFFFFFF
CELL_BRIDGE_KEY_BASE = 0xB000000000000000
CELL_BRIDGE_KEY_MASK = 0xF000000000000000

NODE_ENDPOINT = 0
NODE_SWITCH = 1
NODE_STATION = 2
NODE_MARSHALLING_YARD = 3
NODE_TUNNEL_PORTAL = 4
NODE_DEPOT = 5
NODE_BORDER_STITCH = 6
NODE_BRIDGE_ABUTMENT = 7

TRACK_MAINLINE_DOUBLE = 0
TRACK_MAINLINE_SINGLE = 1
TRACK_BRANCH = 2
TRACK_YARD_SIDING = 3
TRACK_NARROW_GAUGE = 4

EDGE_FLAG_TUNNEL = 1
EDGE_FLAG_ELECTRIFIED_1944 = 2
EDGE_FLAG_BRIDGE = 4
EDGE_FLAG_DOUBLE_TRACK = 8
EDGE_FLAG_DISUSED = 16

YARD_STATION = 0
YARD_MARSHALLING = 1
YARD_DEPOT = 2
YARD_PORT_TERMINAL = 3

SIMPLIFY_MAX_ERROR_M = 1.0
BORDER_STITCH_MAX_M = 15.0
MAX_EDGE_LENGTH_M = 10000.0
COORD_QUANT_M = 0.5
STANDARD_GAUGE_MM = 1435
SUPPORTED_GAUGES = (1435, 1520, 1668, 1000, 750)
DEFAULT_MIN_CURVE_M = 50000.0


def _fnv_mix_u64(h: int, value: int) -> int:
    return ((h ^ (value & MASK64)) * FNV_PRIME) & MASK64


def compute_node_id(east_m: float, north_m: float, gauge_mm: int) -> int:
    """Deterministic 64-bit FNV-1a ID over 0.5 m quantized coords and gauge."""
    qe = math.floor(east_m * 2.0 + 0.5)
    qn = math.floor(north_m * 2.0 + 0.5)
    h = FNV_OFFSET
    h = _fnv_mix_u64(h, qe)
    h = _fnv_mix_u64(h, qn)
    h = _fnv_mix_u64(h, gauge_mm)
    return h


def compute_edge_id(start_node_id: int, end_node_id: int, mid_east_m: float, mid_north_m: float,
                    gauge_mm: int, ordinal: int = 0) -> int:
    qe = math.floor(mid_east_m * 2.0 + 0.5)
    qn = math.floor(mid_north_m * 2.0 + 0.5)
    h = FNV_OFFSET
    h = _fnv_mix_u64(h, start_node_id)
    h = _fnv_mix_u64(h, end_node_id)
    h = _fnv_mix_u64(h, qe)
    h = _fnv_mix_u64(h, qn)
    h = _fnv_mix_u64(h, gauge_mm)
    h = _fnv_mix_u64(h, ordinal)
    return h


def compute_cell_bridge_id(cell_x: int, cell_y: int, line_kind_id: int,
                           bridge_id: int, cell_rel_points: list[tuple[float, float]]) -> int:
    """Exact mirror of C# ``BridgeGeometry.ComputeCellBridgeId`` (ADR-0023)."""
    h = FNV_OFFSET
    h = _fnv_mix_u64(h, cell_x & 0xFFFFFFFF)
    h = _fnv_mix_u64(h, cell_y & 0xFFFFFFFF)
    h = _fnv_mix_u64(h, line_kind_id & 0xFF)
    h = _fnv_mix_u64(h, bridge_id & 0xFF)
    point_floats = len(cell_rel_points) * 2
    h = _fnv_mix_u64(h, point_floats & 0xFFFFFFFF)
    if point_floats >= 4:
        s_e = math.floor(cell_rel_points[0][0] * 2.0 + 0.5)
        s_n = math.floor(cell_rel_points[0][1] * 2.0 + 0.5)
        e_e = math.floor(cell_rel_points[-1][0] * 2.0 + 0.5)
        e_n = math.floor(cell_rel_points[-1][1] * 2.0 + 0.5)
        mid_idx = point_floats // 4
        m_e = math.floor(cell_rel_points[mid_idx][0] * 2.0 + 0.5)
        m_n = math.floor(cell_rel_points[mid_idx][1] * 2.0 + 0.5)
        h = _fnv_mix_u64(h, s_e)
        h = _fnv_mix_u64(h, s_n)
        h = _fnv_mix_u64(h, m_e)
        h = _fnv_mix_u64(h, m_n)
        h = _fnv_mix_u64(h, e_e)
        h = _fnv_mix_u64(h, e_n)
    return CELL_BRIDGE_KEY_BASE | (h & (~CELL_BRIDGE_KEY_MASK & MASK64))


def compute_source_fingerprint(tokens: Iterable[str]) -> int:
    h = FNV_OFFSET
    for token in sorted(tokens):
        for b in token.encode("utf-8"):
            h = _fnv_mix_u64(h, b)
        h = _fnv_mix_u64(h, 0xFF)
    return h


def parse_gauge_mm(tags: dict, is_narrow_gauge: bool = False) -> int:
    """Parse OSM ``gauge`` tag into canonical historical gauge families."""
    raw = tags.get("gauge")
    if raw:
        for part in str(raw).replace(",", ";").split(";"):
            digits = "".join(ch for ch in part.strip() if ch.isdigit())
            if not digits:
                continue
            val = int(digits)
            if 1400 <= val <= 1460:
                return 1435
            if 1500 <= val <= 1550:
                return 1520
            if 1640 <= val <= 1700:
                return 1668
            if 950 <= val <= 1100:
                return 1000
            if 500 <= val < 950:
                return 750
    return 1000 if is_narrow_gauge else STANDARD_GAUGE_MM


def parse_date_ymd(value: str | None, *, is_upper: bool = False) -> int:
    if not value:
        return 0
    year = parse_year(str(value))
    if year is None:
        return 0
    year = max(1, min(9999, year))
    return year * 10000 + (1231 if is_upper else 101)


def classify_rail_way(tags: dict, era: dict, way_id: int | None = None
                      ) -> tuple[str | None, int, int, int, int, str]:
    """Return ``(kind, track_class, edge_flags, gauge_mm, active_to_ymd, reason)``."""
    railways = era.get("railways", {})
    era_year = int(era.get("year", 1944))
    keep_bridges = era.get("bridges", {}).get("keep", ())
    drop_bridges = era.get("bridges", {}).get("drop", ())
    is_bridge = tags.get("bridge") not in (None, "no")
    keep_bridge = way_id is not None and way_id in keep_bridges and is_bridge

    if way_id is not None and way_id in drop_bridges and not keep_bridge and is_bridge:
        return None, 0, 0, STANDARD_GAUGE_MM, 0, "bridge_drop"

    railway = tags.get("railway")
    if not railway:
        return None, 0, 0, STANDARD_GAUGE_MM, 0, "not_rail"

    keep = railways.get("keep", ["rail", "narrow_gauge", "disused", "abandoned", "preserved"])
    if railway not in keep:
        return None, 0, 0, STANDARD_GAUGE_MM, 0, f"railway:{railway}"

    for key, bad_value in railways.get("drop_tags", {}).items():
        if tags.get(key) == bad_value:
            return None, 0, 0, STANDARD_GAUGE_MM, 0, f"{key}={bad_value}"

    start_year = parse_year(tags.get("start_date") or tags.get("opening_date"))
    if start_year is not None and start_year > era_year and not keep_bridge:
        return None, 0, 0, STANDARD_GAUGE_MM, 0, "start_date"

    end_year = parse_year(tags.get("end_date") or tags.get("closed_date"))
    if end_year is not None and end_year < 1940:
        return None, 0, 0, STANDARD_GAUGE_MM, 0, "closed_prewar"

    is_narrow = railway == "narrow_gauge"
    gauge_mm = parse_gauge_mm(tags, is_narrow_gauge=is_narrow)
    service = tags.get("service", "")

    if is_narrow or gauge_mm in (1000, 750):
        kind = "narrow_gauge"
    elif service in ("yard", "siding", "spur", "crossover"):
        kind = "rail_service"
    else:
        kind = "rail"

    flags = 0
    if tags.get("tunnel") in ("yes", "culvert", "building_passage"):
        flags |= EDGE_FLAG_TUNNEL
    if railway in ("disused", "abandoned", "preserved"):
        flags |= EDGE_FLAG_DISUSED

    tracks_raw = tags.get("tracks")
    tracks = int(tracks_raw) if tracks_raw and str(tracks_raw).isdigit() else 1
    double_track = tracks >= 2
    if double_track:
        flags |= EDGE_FLAG_DOUBLE_TRACK

    electrified = tags.get("electrified")
    if electrified in ("contact_line", "rail", "yes"):
        elec_year = parse_year(tags.get("electrified:start_date"))
        if elec_year is None or elec_year <= era_year:
            flags |= EDGE_FLAG_ELECTRIFIED_1944

    if kind == "narrow_gauge":
        track_class = TRACK_NARROW_GAUGE
    elif kind == "rail_service":
        track_class = TRACK_YARD_SIDING
    elif double_track:
        track_class = TRACK_MAINLINE_DOUBLE
    elif tags.get("usage") == "main":
        track_class = TRACK_MAINLINE_SINGLE
    else:
        track_class = TRACK_BRANCH

    active_to_ymd = parse_date_ymd(tags.get("end_date") or tags.get("closed_date"), is_upper=True)
    return kind, track_class, flags, gauge_mm, active_to_ymd, "ok"


def _point_to_segment_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx = bx - ax
    dy = by - ay
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len_sq))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplify_polyline(points: list[tuple[float, float]],
                      max_error_m: float = SIMPLIFY_MAX_ERROR_M) -> list[tuple[float, float]]:
    """Iterative Ramer-Douglas-Peucker simplification keeping endpoints exact."""
    if len(points) <= 2:
        return list(points)
    keep = [False] * len(points)
    keep[0] = True
    keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        lo, hi = stack.pop()
        if hi <= lo + 1:
            continue
        ax, ay = points[lo]
        bx, by = points[hi]
        best_dist = -1.0
        best_idx = lo
        for i in range(lo + 1, hi):
            px, py = points[i]
            d = _point_to_segment_dist(px, py, ax, ay, bx, by)
            if d > best_dist:
                best_dist = d
                best_idx = i
        if best_dist > max_error_m:
            keep[best_idx] = True
            stack.append((lo, best_idx))
            stack.append((best_idx, hi))
    return [pt for pt, k in zip(points, keep) if k]


def compute_min_curve_radius_m(points: list[tuple[float, float]]) -> float:
    if len(points) < 3:
        return DEFAULT_MIN_CURVE_M
    min_r = DEFAULT_MIN_CURVE_M
    for i in range(1, len(points) - 1):
        ax, ay = points[i - 1]
        bx, by = points[i]
        cx, cy = points[i + 1]
        a = math.hypot(bx - ax, by - ay)
        b = math.hypot(cx - bx, cy - by)
        c = math.hypot(cx - ax, cy - ay)
        if a < 0.5 or b < 0.5 or c < 0.5:
            continue
        area2 = abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax))
        if area2 <= 1e-6:
            continue
        radius = (a * b * c) / (2.0 * area2)
        if radius < min_r:
            min_r = radius
    return max(30.0, min(DEFAULT_MIN_CURVE_M, min_r))


def compute_max_grade_bp(points: list[tuple[float, float]], flags: int,
                         sample_height: Callable[[float, float], float] | None) -> int:
    if sample_height is None or (flags & (EDGE_FLAG_TUNNEL | EDGE_FLAG_BRIDGE)):
        return 0
    max_grade = 0.0
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        ds = math.hypot(bx - ax, by - ay)
        if ds < 1.0:
            continue
        dz = abs(sample_height(bx, by) - sample_height(ax, ay))
        grade = dz / ds
        if grade > max_grade:
            max_grade = grade
    return min(65535, int(round(max_grade * 10000.0)))


@dataclass
class RailWay:
    id: int
    tags: dict
    points: list[tuple[float, float]]
    node_tags: dict[int, dict] = field(default_factory=dict)


@dataclass
class RailYardInput:
    east_m: float
    north_m: float
    kind: int
    name: str
    gauge_mm: int = STANDARD_GAUGE_MM
    siding_count: int = 2
    capacity_cars: int = 24


@dataclass
class RailNodeRecord:
    node_id: int
    east_m: float
    north_m: float
    kind: int
    track_count: int
    gauge_mm: int
    active_from_ymd: int = 0
    active_to_ymd: int = 0


@dataclass
class RailEdgeRecord:
    edge_id: int
    start_node: int
    end_node: int
    points: list[tuple[float, float]]
    track_class: int
    flags: int
    gauge_mm: int
    max_grade_bp: int
    length_m: float
    min_curve_radius_m: float
    bridge_structure_id: int = 0
    active_from_ymd: int = 0
    active_to_ymd: int = 0


@dataclass
class RailYardRecord:
    yard_id: int
    anchor_node: int
    east_m: float
    north_m: float
    siding_count: int
    capacity_cars: int
    kind: int
    name: str


@dataclass
class RailGraphData:
    nodes: list[RailNodeRecord]
    edges: list[RailEdgeRecord]
    yards: list[RailYardRecord]
    source_fingerprint: int = 0


def _quant_key(east_m: float, north_m: float, gauge_mm: int) -> tuple[int, int, int]:
    return (math.floor(east_m * 2.0 + 0.5), math.floor(north_m * 2.0 + 0.5), gauge_mm)


def _split_long_points(points: list[tuple[float, float]],
                       max_len_m: float = MAX_EDGE_LENGTH_M) -> list[list[tuple[float, float]]]:
    if line_length(points) <= max_len_m:
        return [points]
    pieces: list[list[tuple[float, float]]] = []
    cur = [points[0]]
    run = 0.0
    for a, b in zip(points, points[1:]):
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        if seg > max_len_m:
            steps = math.ceil(seg / max_len_m)
            for k in range(1, steps + 1):
                t = k / steps
                pt = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                cur.append(pt)
                if len(cur) >= 2 and (k < steps or run + seg / steps >= max_len_m * 0.5):
                    pieces.append(cur)
                    cur = [pt]
                    run = 0.0
            continue
        if run + seg > max_len_m and len(cur) > 1:
            pieces.append(cur)
            cur = [a]
            run = 0.0
        cur.append(b)
        run += seg
    if len(cur) > 1:
        pieces.append(cur)
    return pieces


def _stitch_border_nodes(nodes: list[RailNodeRecord], edges: list[RailEdgeRecord],
                         max_dist_m: float = BORDER_STITCH_MAX_M) -> tuple[list[RailNodeRecord], list[RailEdgeRecord]]:
    """Stitch degree-1 open endpoints within ``<= max_dist_m`` of matching gauge."""
    degree = [0] * len(nodes)
    for e in edges:
        degree[e.start_node] += 1
        degree[e.end_node] += 1

    cell_size = max(1.0, max_dist_m)
    buckets: dict[tuple[int, int, int], list[int]] = defaultdict(list)
    for idx, node in enumerate(nodes):
        if degree[idx] == 1 and node.kind in (NODE_ENDPOINT, NODE_BORDER_STITCH):
            gx = math.floor(node.east_m / cell_size)
            gy = math.floor(node.north_m / cell_size)
            buckets[(gx, gy, node.gauge_mm)].append(idx)

    remap = list(range(len(nodes)))
    stitched: set[int] = set()
    max_d2 = max_dist_m * max_dist_m

    for idx, node in enumerate(nodes):
        if degree[idx] != 1 or node.kind not in (NODE_ENDPOINT, NODE_BORDER_STITCH):
            continue
        if remap[idx] != idx:
            continue
        gx = math.floor(node.east_m / cell_size)
        gy = math.floor(node.north_m / cell_size)
        best_j = -1
        best_d2 = max_d2
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for j in buckets.get((gx + ox, gy + oy, node.gauge_mm), ()):
                    if j <= idx or remap[j] != j:
                        continue
                    dx = nodes[j].east_m - node.east_m
                    dy = nodes[j].north_m - node.north_m
                    d2 = dx * dx + dy * dy
                    if d2 <= best_d2:
                        best_d2 = d2
                        best_j = j
        if best_j >= 0:
            remap[best_j] = idx
            stitched.add(idx)

    if not stitched:
        return nodes, edges

    # Compact unused nodes.
    used_old = sorted(set(remap))
    compact = {old: new for new, old in enumerate(used_old)}
    new_nodes: list[RailNodeRecord] = []
    for old in used_old:
        n = nodes[old]
        kind = NODE_BORDER_STITCH if old in stitched else n.kind
        new_nodes.append(RailNodeRecord(
            node_id=n.node_id,
            east_m=n.east_m,
            north_m=n.north_m,
            kind=kind,
            track_count=n.track_count,
            gauge_mm=n.gauge_mm,
            active_from_ymd=n.active_from_ymd,
            active_to_ymd=n.active_to_ymd,
        ))

    new_edges: list[RailEdgeRecord] = []
    for e in edges:
        s_new = compact[remap[e.start_node]]
        e_new = compact[remap[e.end_node]]
        if s_new == e_new:
            continue
        pts = list(e.points)
        pts[0] = (new_nodes[s_new].east_m, new_nodes[s_new].north_m)
        pts[-1] = (new_nodes[e_new].east_m, new_nodes[e_new].north_m)
        new_edges.append(RailEdgeRecord(
            edge_id=e.edge_id,
            start_node=s_new,
            end_node=e_new,
            points=pts,
            track_class=e.track_class,
            flags=e.flags,
            gauge_mm=e.gauge_mm,
            max_grade_bp=e.max_grade_bp,
            length_m=line_length(pts),
            min_curve_radius_m=e.min_curve_radius_m,
            bridge_structure_id=e.bridge_structure_id,
            active_from_ymd=e.active_from_ymd,
            active_to_ymd=e.active_to_ymd,
        ))
    return new_nodes, new_edges


def build_rail_graph(ways: list[RailWay], era: dict,
                     yards_in: list[RailYardInput] = (),
                     *,
                     sample_height: Callable[[float, float], float] | None = None,
                     block_size_m: float = 8000.0,
                     cell_size_m: float = 2000.0,
                     stitch_distance_m: float = BORDER_STITCH_MAX_M,
                     source_fingerprint: int = 0) -> tuple[RailGraphData, dict]:
    """Convert filtered OSM railway ways into a connected ``RailGraphData``."""
    nodes: list[RailNodeRecord] = []
    node_map: dict[tuple[int, int, int], int] = {}
    edges: list[RailEdgeRecord] = []
    dropped: dict[str, int] = defaultdict(int)
    gauge_counts: dict[int, int] = defaultdict(int)
    tunnel_count = 0
    bridge_count = 0

    def get_or_add_node(east_m: float, north_m: float, gauge_mm: int,
                        track_count: int = 1, active_from: int = 0, active_to: int = 0) -> int:
        key = _quant_key(east_m, north_m, gauge_mm)
        idx = node_map.get(key)
        if idx is not None:
            existing = nodes[idx]
            if track_count > existing.track_count:
                existing.track_count = track_count
            return idx
        idx = len(nodes)
        node_map[key] = idx
        nodes.append(RailNodeRecord(
            node_id=compute_node_id(east_m, north_m, gauge_mm),
            east_m=east_m,
            north_m=north_m,
            kind=NODE_ENDPOINT,
            track_count=track_count,
            gauge_mm=gauge_mm,
            active_from_ymd=active_from,
            active_to_ymd=active_to,
        ))
        return idx

    edge_ordinals: dict[tuple[int, int], int] = defaultdict(int)

    for way in ways:
        if len(way.points) < 2:
            dropped["degenerate"] += 1
            continue
        kind, track_class, flags, gauge_mm, active_to_ymd, reason = classify_rail_way(
            way.tags, era, way.id)
        if kind is None:
            dropped[reason] += 1
            continue
        active_from_ymd = parse_date_ymd(way.tags.get("start_date") or way.tags.get("opening_date"))
        simplified = simplify_polyline(way.points, SIMPLIFY_MAX_ERROR_M)
        total_len = line_length(simplified)
        if total_len < 1.0:
            dropped["too_short"] += 1
            continue

        is_bridge = way.tags.get("bridge") not in (None, "no") and total_len >= MIN_BRIDGE_M
        bridge_structure_id = 0
        if is_bridge:
            depth = 0.0
            if sample_height is not None:
                ends = (sample_height(*simplified[0]) + sample_height(*simplified[-1])) * 0.5
                low = min(sample_height(*simplified[0]), sample_height(*simplified[len(simplified) // 2]),
                          sample_height(*simplified[-1]))
                depth = max(0.0, ends - low)
            b_name, _extra = bridge_type(way.tags, kind, total_len, depth)
            flags |= EDGE_FLAG_BRIDGE
            line_kind_id = LINE_KIND_ID[kind]
            size = block_size_m if line_kind_id < MINOR_KIND_START else cell_size_m
            mid = simplified[len(simplified) // 2]
            cx = math.floor(mid[0] / size)
            cy = math.floor(mid[1] / size)
            ox, oy = cx * size, cy * size
            rel_pts = [(x - ox, y - oy) for x, y in simplified]
            bridge_structure_id = compute_cell_bridge_id(cx, cy, line_kind_id, BRIDGE_ID[b_name], rel_pts)
            bridge_count += 1

        if flags & EDGE_FLAG_TUNNEL:
            tunnel_count += 1

        track_count = 2 if (flags & EDGE_FLAG_DOUBLE_TRACK) else 1
        pieces = _split_long_points(simplified, MAX_EDGE_LENGTH_M) if not is_bridge else [simplified]
        for piece in pieces:
            p_len = line_length(piece)
            if p_len < 1.0:
                continue
            s_idx = get_or_add_node(piece[0][0], piece[0][1], gauge_mm, track_count, active_from_ymd, active_to_ymd)
            e_idx = get_or_add_node(piece[-1][0], piece[-1][1], gauge_mm, track_count, active_from_ymd, active_to_ymd)
            if s_idx == e_idx:
                continue
            pair_key = (min(s_idx, e_idx), max(s_idx, e_idx))
            ordinal = edge_ordinals[pair_key]
            edge_ordinals[pair_key] = ordinal + 1
            mid = piece[len(piece) // 2]
            edges.append(RailEdgeRecord(
                edge_id=compute_edge_id(nodes[s_idx].node_id, nodes[e_idx].node_id, mid[0], mid[1], gauge_mm, ordinal),
                start_node=s_idx,
                end_node=e_idx,
                points=piece,
                track_class=track_class,
                flags=flags,
                gauge_mm=gauge_mm,
                max_grade_bp=compute_max_grade_bp(piece, flags, sample_height),
                length_m=p_len,
                min_curve_radius_m=compute_min_curve_radius_m(piece),
                bridge_structure_id=bridge_structure_id,
                active_from_ymd=active_from_ymd,
                active_to_ymd=active_to_ymd,
            ))
            gauge_counts[gauge_mm] += 1

    # Stitch border endpoints within <= 15 m.
    nodes, edges = _stitch_border_nodes(nodes, edges, stitch_distance_m)

    # Classify node kinds from incident edges (tunnel portals, bridge abutments, switches).
    incident_flags: list[int] = [0] * len(nodes)
    incident_count: list[int] = [0] * len(nodes)
    tunnel_incident: list[int] = [0] * len(nodes)
    bridge_incident: list[int] = [0] * len(nodes)
    for e in edges:
        for idx in (e.start_node, e.end_node):
            incident_count[idx] += 1
            incident_flags[idx] |= e.flags
            if e.flags & EDGE_FLAG_TUNNEL:
                tunnel_incident[idx] += 1
            if e.flags & EDGE_FLAG_BRIDGE:
                bridge_incident[idx] += 1

    for idx, node in enumerate(nodes):
        if node.kind == NODE_BORDER_STITCH:
            continue
        if tunnel_incident[idx] > 0 and tunnel_incident[idx] < incident_count[idx]:
            node.kind = NODE_TUNNEL_PORTAL
        elif tunnel_incident[idx] > 0 and incident_count[idx] == 1:
            node.kind = NODE_TUNNEL_PORTAL
        elif bridge_incident[idx] > 0 and bridge_incident[idx] < incident_count[idx]:
            node.kind = NODE_BRIDGE_ABUTMENT
        elif incident_count[idx] >= 3:
            node.kind = NODE_SWITCH

    # Attach yards/stations/depots to nearest matching-gauge node (creating anchor if far).
    yards_out: list[RailYardRecord] = []
    for y_idx, y in enumerate(yards_in):
        best_node = -1
        best_d2 = 500.0 * 500.0
        for ni, node in enumerate(nodes):
            if node.gauge_mm != y.gauge_mm:
                continue
            dx = node.east_m - y.east_m
            dy = node.north_m - y.north_m
            d2 = dx * dx + dy * dy
            if d2 < best_d2:
                best_d2 = d2
                best_node = ni
        if best_node < 0:
            best_node = len(nodes)
            nodes.append(RailNodeRecord(
                node_id=compute_node_id(y.east_m, y.north_m, y.gauge_mm),
                east_m=y.east_m,
                north_m=y.north_m,
                kind=NODE_MARSHALLING_YARD if y.kind == YARD_MARSHALLING else (
                    NODE_DEPOT if y.kind == YARD_DEPOT else NODE_STATION),
                track_count=max(1, y.siding_count),
                gauge_mm=y.gauge_mm,
            ))
        else:
            if y.kind == YARD_MARSHALLING:
                nodes[best_node].kind = NODE_MARSHALLING_YARD
            elif y.kind == YARD_DEPOT and nodes[best_node].kind == NODE_ENDPOINT:
                nodes[best_node].kind = NODE_DEPOT
            elif y.kind == YARD_STATION and nodes[best_node].kind in (NODE_ENDPOINT, NODE_SWITCH):
                nodes[best_node].kind = NODE_STATION
        yard_id = _fnv_mix_u64(compute_node_id(y.east_m, y.north_m, y.gauge_mm), y_idx + 1)
        yards_out.append(RailYardRecord(
            yard_id=yard_id,
            anchor_node=best_node,
            east_m=y.east_m,
            north_m=y.north_m,
            siding_count=max(1, min(65535, y.siding_count)),
            capacity_cars=max(1, min(65535, y.capacity_cars)),
            kind=y.kind,
            name=y.name[:255],
        ))

    graph = RailGraphData(nodes=nodes, edges=edges, yards=yards_out, source_fingerprint=source_fingerprint)
    stats = {
        "nodes": len(nodes),
        "edges": len(edges),
        "yards": len(yards_out),
        "tunnels": tunnel_count,
        "bridges": bridge_count,
        "gauges": dict(sorted(gauge_counts.items())),
        "dropped": dict(sorted(dropped.items())),
    }
    return graph, stats


def encode_isrn(graph: RailGraphData, *, compress: bool = True) -> bytes:
    """Encode ``RailGraphData`` into the little-endian ``ISRN`` v1 binary format."""
    node_count = len(graph.nodes)
    edge_count = len(graph.edges)
    yard_count = len(graph.yards)

    adj: list[list[tuple[int, int]]] = [[] for _ in range(node_count)]
    vertices_buf = bytearray()
    edges_buf = bytearray()
    vertex_count = 0

    for ei, e in enumerate(graph.edges):
        start_node = graph.nodes[e.start_node]
        first_v = vertex_count
        v_count = len(e.points)
        if v_count > 65535:
            raise ValueError(f"Edge {e.edge_id} exceeds uint16 vertex cap ({v_count})")
        for px, py in e.points:
            de_mm = int(round((px - start_node.east_m) * 1000.0))
            dn_mm = int(round((py - start_node.north_m) * 1000.0))
            vertices_buf += struct.pack("<ii", de_mm, dn_mm)
        vertex_count += v_count

        edges_buf += struct.pack(
            "<QIIIHBBHHddQii",
            e.edge_id & MASK64,
            e.start_node,
            e.end_node,
            first_v,
            v_count,
            e.track_class & 0xFF,
            e.flags & 0xFF,
            e.gauge_mm & 0xFFFF,
            e.max_grade_bp & 0xFFFF,
            float(e.length_m),
            float(e.min_curve_radius_m),
            e.bridge_structure_id & MASK64,
            int(e.active_from_ymd),
            int(e.active_to_ymd),
        )
        adj[e.start_node].append((ei, e.end_node))
        adj[e.end_node].append((ei, e.start_node))

    nodes_buf = bytearray()
    for n in graph.nodes:
        nodes_buf += struct.pack(
            "<QddBBHii",
            n.node_id & MASK64,
            float(n.east_m),
            float(n.north_m),
            n.kind & 0xFF,
            n.track_count & 0xFF,
            n.gauge_mm & 0xFFFF,
            int(n.active_from_ymd),
            int(n.active_to_ymd),
        )

    yards_buf = bytearray()
    for y in graph.yards:
        name_bytes = y.name.encode("utf-8")[:255]
        # Exact 36 B header: Q(8)+I(4)+d(8)+d(8)+H(2)+H(2)+B(1)+B(1)+H(2) = 36 B
        yards_buf += struct.pack(
            "<QIddHHBBH",
            y.yard_id & MASK64,
            y.anchor_node,
            float(y.east_m),
            float(y.north_m),
            y.siding_count & 0xFFFF,
            y.capacity_cars & 0xFFFF,
            y.kind & 0xFF,
            len(name_bytes),
            0,
        )
        yards_buf += name_bytes

    csr_offsets_buf = bytearray()
    csr_refs_buf = bytearray()
    offset = 0
    for ni in range(node_count):
        csr_offsets_buf += struct.pack("<I", offset)
        for ei, neighbor in sorted(adj[ni]):
            csr_refs_buf += struct.pack("<II", ei, neighbor)
            offset += 1
    csr_offsets_buf += struct.pack("<I", offset)

    header = struct.pack(
        "<IIIIIIQ",
        node_count,
        edge_count,
        vertex_count,
        yard_count,
        node_count + 1,
        offset,
        graph.source_fingerprint & MASK64,
    )
    payload = bytes(header) + bytes(nodes_buf) + bytes(edges_buf) + bytes(vertices_buf) + bytes(yards_buf) + bytes(csr_offsets_buf) + bytes(csr_refs_buf)
    flags = ISRN_FLAG_ZLIB if compress else 0
    body = zlib.compress(payload, level=6) if compress else payload
    envelope = struct.pack("<4sHHI", ISRN_MAGIC, ISRN_VERSION, flags, len(payload))
    return envelope + body


def decode_isrn(data: bytes) -> RailGraphData:
    """Decode an ``ISRN`` v1 binary blob back into ``RailGraphData``."""
    if len(data) < 12:
        raise ValueError("Truncated ISRN envelope")
    magic, version, flags, uncomp_len = struct.unpack_from("<4sHHI", data, 0)
    if magic != ISRN_MAGIC or version != ISRN_VERSION:
        raise ValueError(f"Unsupported ISRN header: magic={magic!r}, version={version}")
    body = data[12:]
    payload = zlib.decompress(body) if (flags & ISRN_FLAG_ZLIB) else body
    if len(payload) != uncomp_len:
        raise ValueError(f"ISRN length mismatch: expected {uncomp_len}, got {len(payload)}")

    pos = 0
    node_count, edge_count, vertex_count, yard_count, csr_off_count, _csr_ref_count, fp = struct.unpack_from(
        "<IIIIIIQ", payload, pos)
    pos += 32

    nodes: list[RailNodeRecord] = []
    for _ in range(node_count):
        nid, e_m, n_m, kind, tracks, gauge, af, at = struct.unpack_from("<QddBBHii", payload, pos)
        pos += 36
        nodes.append(RailNodeRecord(nid, e_m, n_m, kind, tracks, gauge, af, at))

    raw_edges = []
    for _ in range(edge_count):
        raw_edges.append(struct.unpack_from("<QIIIHBBHHddQii", payload, pos))
        pos += 60

    verts: list[tuple[int, int]] = []
    for _ in range(vertex_count):
        verts.append(struct.unpack_from("<ii", payload, pos))
        pos += 8

    edges: list[RailEdgeRecord] = []
    for eid, s_idx, e_idx, fv, vc, tc, ef, gauge, mg, length_m, min_r, bid, af, at in raw_edges:
        sn = nodes[s_idx]
        pts = [(sn.east_m + de * 0.001, sn.north_m + dn * 0.001) for de, dn in verts[fv:fv + vc]]
        edges.append(RailEdgeRecord(eid, s_idx, e_idx, pts, tc, ef, gauge, mg, length_m, min_r, bid, af, at))

    yards: list[RailYardRecord] = []
    for _ in range(yard_count):
        yid, anchor, e_m, n_m, sidings, cap, yk, name_len, _res = struct.unpack_from("<QIddHHBBH", payload, pos)
        pos += 36
        name = payload[pos:pos + name_len].decode("utf-8")
        pos += name_len
        yards.append(RailYardRecord(yid, anchor, e_m, n_m, sidings, cap, yk, name))

    if csr_off_count != node_count + 1:
        raise ValueError("Invalid CSR offset count")
    return RailGraphData(nodes=nodes, edges=edges, yards=yards, source_fingerprint=fp)


def read_rail_ways_from_pbf(pbfs: Path | list[Path],
                            bounds_wgs84: tuple[float, float, float, float] | None = None
                            ) -> tuple[list[RailWay], list[RailYardInput]]:
    """Read railway ways and yard/station nodes from pinned OSM PBF extracts."""
    import osmium
    from rasterio.warp import transform as warp_transform

    def project(lon: float, lat: float) -> tuple[float, float]:
        xs, ys = warp_transform("EPSG:4326", CRS, [lon], [lat])
        return xs[0] - ORIGIN_EASTING, ys[0] - ORIGIN_NORTHING

    ways: list[RailWay] = []
    yards: list[RailYardInput] = []
    seen_ways: set[int] = set()
    west, south, east, north = bounds_wgs84 if bounds_wgs84 else (-180.0, -90.0, 180.0, 90.0)

    for pbf in pbf_paths(pbfs):
        fp = osmium.FileProcessor(str(pbf)).with_locations()
        for obj in fp:
            if obj.is_node():
                rtag = obj.tags.get("railway")
                if rtag in ("station", "halt", "yard", "depot", "turntable"):
                    lon, lat = obj.location.lon, obj.location.lat
                    if not (west <= lon <= east and south <= lat <= north):
                        continue
                    px, py = project(lon, lat)
                    kind = YARD_STATION
                    if rtag == "yard" or obj.tags.get("yard") == "marshalling":
                        kind = YARD_MARSHALLING
                    elif rtag in ("depot", "turntable"):
                        kind = YARD_DEPOT
                    yards.append(RailYardInput(
                        east_m=px,
                        north_m=py,
                        kind=kind,
                        name=obj.tags.get("name", ""),
                        gauge_mm=parse_gauge_mm(dict(obj.tags)),
                    ))
            elif obj.is_way():
                if obj.id in seen_ways or "railway" not in obj.tags:
                    continue
                raw_coords: list[tuple[float, float]] = []
                in_box = False
                for n in obj.nodes:
                    if not n.location.valid():
                        continue
                    lon, lat = n.location.lon, n.location.lat
                    if west <= lon <= east and south <= lat <= north:
                        in_box = True
                    raw_coords.append((lon, lat))
                if in_box and len(raw_coords) >= 2:
                    lons = [c[0] for c in raw_coords]
                    lats = [c[1] for c in raw_coords]
                    xs, ys = warp_transform("EPSG:4326", CRS, lons, lats)
                    pts_local = [(x - ORIGIN_EASTING, y - ORIGIN_NORTHING) for x, y in zip(xs, ys)]
                    seen_ways.add(obj.id)
                    ways.append(RailWay(id=obj.id, tags=dict(obj.tags), points=pts_local))
    return ways, yards


def load_era(region: str) -> dict:
    path = ERA_ROOT / f"{region}.toml"
    if not path.exists():
        return {"year": 1944, "railways": {"keep": ["rail", "narrow_gauge", "disused", "abandoned", "preserved"]}}
    return tomllib.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build ISRN v1 continental railway graph sidecar.")
    parser.add_argument("--region", default="normandy", help="Era rule name under tools/mapgen/era/.")
    parser.add_argument("--pbf", action="append", required=True, help="Input OSM PBF path(s).")
    parser.add_argument("--out", required=True, help="Output .isrn file path.")
    parser.add_argument("--bbox", nargs=4, type=float, metavar=("W", "S", "E", "N"),
                        help="Optional WGS84 bounding box filter.")
    parser.add_argument("--no-compress", action="store_true", help="Emit uncompressed ISRN v1.")
    args = parser.parse_args(argv)

    era = load_era(args.region)
    pbfs = [Path(p) for p in args.pbf]
    ways, yards = read_rail_ways_from_pbf(pbfs, tuple(args.bbox) if args.bbox else None)
    fp = compute_source_fingerprint([args.region] + [p.name for p in pbfs])
    graph, stats = build_rail_graph(ways, era, yards, source_fingerprint=fp)
    blob = encode_isrn(graph, compress=not args.no_compress)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(blob)
    print(f"Wrote {out_path} ({len(blob):,} B): {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
