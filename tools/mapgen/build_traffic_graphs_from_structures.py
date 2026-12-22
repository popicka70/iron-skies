#!/usr/bin/env python3
"""Compile compact ISRD v1 (road) and ISRN v1 (rail) graphs from StructureCell v2 packs.

Reads existing ``game/assets/terrain/<region>/structures/{manifest.json,blocks/*.bin,cells/*.bin}``
without modifying ``StructureCell`` v2 (``ISST`` v2) or re-downloading OSM PBFs. Preserves
exact canonical ``BridgeGeometry.ComputeCellBridgeId`` links for ADR-0023 collapsed-bridge
coupling, stitches 8 km block / 2 km cell border splits, contracts degree-2 non-bridge chains
for fast A* routing, and extracts railway station/depot yard anchors from ``station``
(archetype 17) buildings and ``rail_service`` sidings.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path
import struct
import sys
import time
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_rail_network as brn  # noqa: E402
import build_road_network as brd  # noqa: E402

ISST_MAGIC = b"ISST"
ISST_VERSION = 2

# StructureCell.LineKind ordinals (src/IronSkies.FlightModel/World/StructureCell.cs)
KIND_PRIMARY = 0
KIND_SECONDARY = 1
KIND_TERTIARY = 2
KIND_RAIL = 3
KIND_NARROW_GAUGE = 4
KIND_MINOR = 5
KIND_LANE = 6
KIND_RAIL_SERVICE = 7

LINE_FLAG_BRIDGE = 1
LINE_FLAG_DISUSED = 2

ARCH_INDUSTRIAL = 15
ARCH_HANGAR = 16
ARCH_STATION = 17

ROAD_SIMPLIFY_M = 2.0
RAIL_SIMPLIFY_M = 1.0
MAX_MERGED_EDGE_M = 8000.0
ENDPOINT_QUANT_M = 0.5
BORDER_STITCH_M = 6.0
STATION_CLUSTER_M = 250.0


@dataclass
class DecodedLine:
    cell_x: int
    cell_y: int
    kind: int
    flags: int
    bridge: int
    width_m: float
    abs_points: list[tuple[float, float]]
    bridge_id: int


@dataclass
class DecodedCell:
    x: int
    y: int
    lines: list[DecodedLine]
    stations: list[tuple[float, float]]


def decode_isst_bytes(compressed: bytes, grid_size_m: float, *, want_stations: bool = False) -> DecodedCell:
    """Decode one compressed ``ISST`` v2 block or cell file."""
    raw = zlib.decompress(compressed)
    if len(raw) < 32 or raw[:4] != ISST_MAGIC:
        raise ValueError("Invalid ISST magic or truncated header")
    version, = struct.unpack_from("<H", raw, 4)
    if version != ISST_VERSION:
        raise ValueError(f"Unsupported ISST version {version}")
    cx, cy, rec_count, mesh_count, line_count = struct.unpack_from("<iiIII", raw, 8)
    origin_e = cx * grid_size_m
    origin_n = cy * grid_size_m
    off = 32

    stations: list[tuple[float, float]] = []
    if want_stations and rec_count > 0:
        for _ in range(rec_count):
            arch = raw[off + 29]
            if arch == ARCH_STATION:
                rel_e, rel_n = struct.unpack_from("<ff", raw, off + 8)
                stations.append((origin_e + rel_e, origin_n + rel_n))
            off += 32
    else:
        off += rec_count * 32

    for _ in range(mesh_count):
        arch = raw[off + 8]
        rings, tris = struct.unpack_from("<HH", raw, off + 20)
        off += 24
        ring_sizes = struct.unpack_from(f"<{rings}H", raw, off)
        off += rings * 2
        pts_count = sum(ring_sizes)
        if want_stations and arch == ARCH_STATION and pts_count > 0:
            rel_e, rel_n = struct.unpack_from("<ff", raw, off)
            stations.append((origin_e + rel_e, origin_n + rel_n))
        off += pts_count * 8 + tris * 6

    lines: list[DecodedLine] = []
    for _ in range(line_count):
        kind = raw[off]
        flags = raw[off + 1]
        bridge = raw[off + 2]
        width_m, = struct.unpack_from("<f", raw, off + 4)
        pts_count, = struct.unpack_from("<H", raw, off + 8)
        off += 12
        if pts_count < 2:
            off += pts_count * 8
            continue
        coords = struct.unpack_from(f"<{pts_count * 2}f", raw, off)
        off += pts_count * 8

        is_bridge = (flags & LINE_FLAG_BRIDGE) != 0 and bridge != 0
        rel_pts = [(coords[i], coords[i + 1]) for i in range(0, pts_count * 2, 2)]
        bridge_id = (
            brd.compute_cell_bridge_id(cx, cy, kind, bridge, rel_pts)
            if is_bridge
            else 0
        )
        abs_pts = [(origin_e + x, origin_n + y) for x, y in rel_pts]
        lines.append(DecodedLine(cx, cy, kind, flags, bridge, width_m, abs_pts, bridge_id))

    return DecodedCell(cx, cy, lines, stations)


def _polyline_length(pts: list[tuple[float, float]]) -> float:
    total = 0.0
    for i in range(len(pts) - 1):
        total += math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
    return total


def _quant_node_key(e: float, n: float) -> tuple[int, int]:
    return (math.floor(e / ENDPOINT_QUANT_M + 0.5), math.floor(n / ENDPOINT_QUANT_M + 0.5))


def _stitch_and_merge_chains(
    segments: list[tuple[list[tuple[float, float]], int, int, float, int]],
    *,
    simplify_m: float,
    stitch_m: float = BORDER_STITCH_M,
    max_len_m: float = MAX_MERGED_EDGE_M,
) -> list[tuple[list[tuple[float, float]], int, int, float, int]]:
    """Stitch nearby degree-1 endpoints and merge degree-2 non-bridge compatible chains.

    Each segment tuple is ``(points, class_key, flags, width_m, bridge_id)``.
    Bridge segments (``bridge_id != 0``) are never merged so ADR-0023 bridge IDs stay exact.
    """
    if not segments:
        return []

    nodes: list[tuple[float, float]] = []
    node_map: dict[tuple[int, int], int] = {}

    def intern(pt: tuple[float, float]) -> int:
        k = _quant_node_key(pt[0], pt[1])
        idx = node_map.get(k)
        if idx is not None:
            return idx
        idx = len(nodes)
        node_map[k] = idx
        nodes.append(pt)
        return idx

    edges: list[list] = []
    for pts, cls_key, flags, width_m, bridge_id in segments:
        if len(pts) < 2:
            continue
        s_idx = intern(pts[0])
        e_idx = intern(pts[-1])
        if s_idx == e_idx:
            continue
        edges.append([s_idx, e_idx, list(pts), cls_key, flags, width_m, bridge_id])

    if not edges:
        return []

    # Stitch degree-1 endpoints within stitch_m (block/cell border cuts).
    deg = [0] * len(nodes)
    for e in edges:
        deg[e[0]] += 1
        deg[e[1]] += 1

    cell = max(1.0, stitch_m)
    buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
    for ni, (nx, ny) in enumerate(nodes):
        if deg[ni] == 1:
            buckets[(math.floor(nx / cell), math.floor(ny / cell))].append(ni)

    remap = list(range(len(nodes)))
    max_d2 = stitch_m * stitch_m
    for ni, (nx, ny) in enumerate(nodes):
        if deg[ni] != 1 or remap[ni] != ni:
            continue
        gx, gy = math.floor(nx / cell), math.floor(ny / cell)
        best_j = -1
        best_d2 = max_d2
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for j in buckets.get((gx + ox, gy + oy), ()):
                    if j <= ni or remap[j] != j:
                        continue
                    dx = nodes[j][0] - nx
                    dy = nodes[j][1] - ny
                    d2 = dx * dx + dy * dy
                    if d2 <= best_d2:
                        best_d2 = d2
                        best_j = j
        if best_j >= 0:
            remap[best_j] = ni

    # Apply endpoint stitch.
    adj: dict[int, list[int]] = defaultdict(list)
    active = [True] * len(edges)
    for ei, e in enumerate(edges):
        e[0] = remap[e[0]]
        e[1] = remap[e[1]]
        if e[0] == e[1]:
            active[ei] = False
            continue
        e[2][0] = nodes[e[0]]
        e[2][-1] = nodes[e[1]]
        adj[e[0]].append(ei)
        adj[e[1]].append(ei)

    # Contract degree-2 vertices where both incident edges are non-bridge and compatible.
    for ni in range(len(nodes)):
        inc = [ei for ei in adj.get(ni, ()) if active[ei]]
        if len(inc) != 2:
            continue
        e0_idx, e1_idx = inc
        if e0_idx == e1_idx:
            continue
        e0 = edges[e0_idx]
        e1 = edges[e1_idx]
        if e0[6] != 0 or e1[6] != 0:
            continue  # preserve bridge edges untouched
        if e0[3] != e1[3] or e0[4] != e1[4]:
            continue  # different class or flags

        pts0 = e0[2] if e0[1] == ni else list(reversed(e0[2]))
        other0 = e0[0] if e0[1] == ni else e0[1]
        pts1 = e1[2] if e1[0] == ni else list(reversed(e1[2]))
        other1 = e1[1] if e1[0] == ni else e1[0]
        if other0 == other1:
            continue

        merged_pts = pts0 + pts1[1:]
        if _polyline_length(merged_pts) > max_len_m:
            continue

        # Replace e0 with merged edge and deactivate e1.
        e0[0] = other0
        e0[1] = other1
        e0[2] = merged_pts
        e0[5] = 0.5 * (e0[5] + e1[5])
        active[e1_idx] = False
        adj[other1] = [x for x in adj[other1] if x != e1_idx]
        adj[other1].append(e0_idx)

    out: list[tuple[list[tuple[float, float]], int, int, float, int]] = []
    for ei, e in enumerate(edges):
        if not active[ei]:
            continue
        pts = brn.simplify_polyline(e[2], simplify_m)
        if len(pts) < 2 or _polyline_length(pts) < 1.0:
            continue
        out.append((pts, e[3], e[4], e[5], e[6]))
    return out


def cluster_stations(
    raw_stations: list[tuple[float, float]],
    cluster_radius_m: float = STATION_CLUSTER_M,
) -> list[tuple[float, float, int]]:
    """Cluster nearby station footprints into canonical station hub anchors ``(e, n, count)``."""
    if not raw_stations:
        return []
    cell = max(50.0, cluster_radius_m)
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    centers: list[list[float]] = []  # [sum_e, sum_n, count]
    r2 = cluster_radius_m * cluster_radius_m

    for e, n in sorted(raw_stations):
        gx, gy = math.floor(e / cell), math.floor(n / cell)
        found = -1
        best_d2 = r2
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for cid in grid.get((gx + ox, gy + oy), ()):
                    c = centers[cid]
                    ce, cn = c[0] / c[2], c[1] / c[2]
                    d2 = (e - ce) ** 2 + (n - cn) ** 2
                    if d2 <= best_d2:
                        best_d2 = d2
                        found = cid
        if found >= 0:
            centers[found][0] += e
            centers[found][1] += n
            centers[found][2] += 1.0
        else:
            cid = len(centers)
            centers.append([e, n, 1.0])
            grid[(gx, gy)].append(cid)

    return [(c[0] / c[2], c[1] / c[2], int(c[2])) for c in centers]


def build_graphs_from_decoded_cells(
    region_name: str,
    block_cells: list[DecodedCell],
    detail_cells: list[DecodedCell],
    *,
    include_tertiary: bool = True,
    compress: bool = True,
) -> tuple[bytes, bytes, dict]:
    """Build ``(isrd_bytes, isrn_bytes, stats)`` from decoded block and detail cells."""
    road_raw: list[tuple[list[tuple[float, float]], int, int, float, int]] = []
    rail_raw: list[tuple[list[tuple[float, float]], int, int, float, int]] = []
    raw_stations: list[tuple[float, float]] = []

    allowed_road_kinds = {KIND_PRIMARY, KIND_SECONDARY}
    if include_tertiary:
        allowed_road_kinds.add(KIND_TERTIARY)

    for cell in block_cells:
        for line in cell.lines:
            if line.kind in allowed_road_kinds:
                r_flags = 0
                if line.bridge_id != 0:
                    r_flags |= brd.EDGE_FLAG_BRIDGE
                if line.flags & LINE_FLAG_DISUSED:
                    r_flags |= brd.EDGE_FLAG_DISUSED
                road_raw.append((line.abs_points, line.kind, r_flags, max(3.5, line.width_m), line.bridge_id))
            elif line.kind in (KIND_RAIL, KIND_NARROW_GAUGE):
                gauge = 1000 if line.kind == KIND_NARROW_GAUGE else brn.STANDARD_GAUGE_MM
                t_cls = brn.TRACK_NARROW_GAUGE if line.kind == KIND_NARROW_GAUGE else brn.TRACK_MAINLINE_SINGLE
                e_flags = 0
                if line.bridge_id != 0:
                    e_flags |= brn.EDGE_FLAG_BRIDGE
                if line.flags & LINE_FLAG_DISUSED:
                    e_flags |= brn.EDGE_FLAG_DISUSED
                cls_key = (gauge << 8) | t_cls
                rail_raw.append((line.abs_points, cls_key, e_flags, max(2.8, line.width_m), line.bridge_id))

    for cell in detail_cells:
        raw_stations.extend(cell.stations)
        for line in cell.lines:
            if line.kind == KIND_RAIL_SERVICE:
                e_flags = 0
                if line.bridge_id != 0:
                    e_flags |= brn.EDGE_FLAG_BRIDGE
                if line.flags & LINE_FLAG_DISUSED:
                    e_flags |= brn.EDGE_FLAG_DISUSED
                cls_key = (brn.STANDARD_GAUGE_MM << 8) | brn.TRACK_YARD_SIDING
                rail_raw.append((line.abs_points, cls_key, e_flags, max(2.6, line.width_m), line.bridge_id))

    road_merged = _stitch_and_merge_chains(road_raw, simplify_m=ROAD_SIMPLIFY_M)
    rail_merged = _stitch_and_merge_chains(rail_raw, simplify_m=RAIL_SIMPLIFY_M)

    # Encode ISRD v1 road graph.
    road_class_names = {KIND_PRIMARY: "primary", KIND_SECONDARY: "secondary", KIND_TERTIARY: "tertiary"}
    road_ways: list[brd.RoadWayInput] = []
    road_bridges = 0
    for idx, (pts, kind, flags, width_m, bridge_id) in enumerate(road_merged):
        is_br = bridge_id != 0 or (flags & brd.EDGE_FLAG_BRIDGE) != 0
        if bridge_id != 0:
            road_bridges += 1
        mid = pts[len(pts) // 2]
        eid = brn.compute_edge_id(
            brd.fnv1a_64_quantized(pts[0][0], pts[0][1]),
            brd.fnv1a_64_quantized(pts[-1][0], pts[-1][1]),
            mid[0], mid[1], kind, idx,
        )
        road_ways.append(brd.RoadWayInput(
            edge_id=eid,
            points=pts,
            road_class=road_class_names.get(kind, "tertiary"),
            width_m=width_m,
            is_bridge=is_br,
            one_way=False,
            is_tunnel=False,
            disused=(flags & brd.EDGE_FLAG_DISUSED) != 0,
            bridge_structure_id=bridge_id,
        ))
    isrd_bytes = brd.encode_isrd(road_ways, compress=compress)

    # Build RailGraphData & encode ISRN v1.
    rail_nodes: list[brn.RailNodeRecord] = []
    rail_node_map: dict[tuple[int, int, int], int] = {}
    rail_edges: list[brn.RailEdgeRecord] = []
    edge_ordinals: dict[tuple[int, int], int] = defaultdict(int)
    rail_bridges = 0

    def intern_rail_node(e: float, n: float, gauge: int) -> int:
        key = brn._quant_key(e, n, gauge)
        idx = rail_node_map.get(key)
        if idx is not None:
            return idx
        idx = len(rail_nodes)
        rail_node_map[key] = idx
        rail_nodes.append(brn.RailNodeRecord(
            node_id=brn.compute_node_id(e, n, gauge),
            east_m=e,
            north_m=n,
            kind=brn.NODE_ENDPOINT,
            track_count=1,
            gauge_mm=gauge,
        ))
        return idx

    for pts, cls_key, flags, _width_m, bridge_id in rail_merged:
        gauge = (cls_key >> 8) & 0xFFFF
        t_cls = cls_key & 0xFF
        s_idx = intern_rail_node(pts[0][0], pts[0][1], gauge)
        e_idx = intern_rail_node(pts[-1][0], pts[-1][1], gauge)
        if s_idx == e_idx:
            continue
        pair = (min(s_idx, e_idx), max(s_idx, e_idx))
        ordinal = edge_ordinals[pair]
        edge_ordinals[pair] = ordinal + 1
        mid = pts[len(pts) // 2]
        if bridge_id != 0:
            rail_bridges += 1
        rail_edges.append(brn.RailEdgeRecord(
            edge_id=brn.compute_edge_id(
                rail_nodes[s_idx].node_id, rail_nodes[e_idx].node_id, mid[0], mid[1], gauge, ordinal),
            start_node=s_idx,
            end_node=e_idx,
            points=pts,
            track_class=t_cls,
            flags=flags,
            gauge_mm=gauge,
            max_grade_bp=0,
            length_m=_polyline_length(pts),
            min_curve_radius_m=brn.compute_min_curve_radius_m(pts),
            bridge_structure_id=bridge_id,
        ))

    rail_nodes, rail_edges = brn._stitch_border_nodes(rail_nodes, rail_edges, brn.BORDER_STITCH_MAX_M)

    # Classify switches and bridge abutments.
    inc_cnt = [0] * len(rail_nodes)
    br_inc = [0] * len(rail_nodes)
    for re in rail_edges:
        for ni in (re.start_node, re.end_node):
            inc_cnt[ni] += 1
            if re.flags & brn.EDGE_FLAG_BRIDGE:
                br_inc[ni] += 1
    for ni, rn in enumerate(rail_nodes):
        if rn.kind == brn.NODE_BORDER_STITCH:
            continue
        if br_inc[ni] > 0 and br_inc[ni] < inc_cnt[ni]:
            rn.kind = brn.NODE_BRIDGE_ABUTMENT
        elif inc_cnt[ni] >= 3:
            rn.kind = brn.NODE_SWITCH

    # Attach clustered station buildings to nearest standard-gauge rail node using spatial hash.
    station_clusters = cluster_stations(raw_stations)
    node_grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    for ni, rn in enumerate(rail_nodes):
        if rn.gauge_mm == brn.STANDARD_GAUGE_MM:
            node_grid[(math.floor(rn.east_m / 500.0), math.floor(rn.north_m / 500.0))].append(ni)

    yards: list[brn.RailYardRecord] = []
    for yi, (se, sn, cnt) in enumerate(station_clusters):
        gx, gy = math.floor(se / 500.0), math.floor(sn / 500.0)
        best_n = -1
        best_d2 = 600.0 * 600.0
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for ni in node_grid.get((gx + ox, gy + oy), ()):
                    dx = rail_nodes[ni].east_m - se
                    dy = rail_nodes[ni].north_m - sn
                    d2 = dx * dx + dy * dy
                    if d2 < best_d2:
                        best_d2 = d2
                        best_n = ni
        if best_n < 0:
            continue
        rail_nodes[best_n].kind = brn.NODE_STATION
        sidings = min(12, max(2, cnt + (inc_cnt[best_n] // 2)))
        y_kind = brn.YARD_MARSHALLING if sidings >= 6 else brn.YARD_STATION
        yard_id = brn._fnv_mix_u64(brn.compute_node_id(se, sn, brn.STANDARD_GAUGE_MM), yi + 1)
        yards.append(brn.RailYardRecord(
            yard_id=yard_id,
            anchor_node=best_n,
            east_m=rail_nodes[best_n].east_m,
            north_m=rail_nodes[best_n].north_m,
            siding_count=sidings,
            capacity_cars=min(120, sidings * 12),
            kind=y_kind,
            name=f"{region_name}-station-{yi + 1}",
        ))

    # Fallback: if no station buildings were present (e.g. --skip-cells), promote high-degree junctions.
    if not yards and rail_nodes:
        high_deg = [ni for ni, c in enumerate(inc_cnt) if c >= 3 and rail_nodes[ni].gauge_mm == brn.STANDARD_GAUGE_MM]
        kept_pts: list[tuple[float, float]] = []
        for ni in high_deg:
            rn = rail_nodes[ni]
            if any((rn.east_m - pe) ** 2 + (rn.north_m - pn) ** 2 < 4000.0 ** 2 for pe, pn in kept_pts):
                continue
            kept_pts.append((rn.east_m, rn.north_m))
            rn.kind = brn.NODE_STATION
            yard_id = brn._fnv_mix_u64(rn.node_id, len(yards) + 1)
            yards.append(brn.RailYardRecord(
                yard_id=yard_id,
                anchor_node=ni,
                east_m=rn.east_m,
                north_m=rn.north_m,
                siding_count=min(8, inc_cnt[ni]),
                capacity_cars=min(96, inc_cnt[ni] * 12),
                kind=brn.YARD_STATION,
                name=f"{region_name}-junction-{len(yards) + 1}",
            ))

    fp = brn.compute_source_fingerprint([region_name, f"blocks:{len(block_cells)}", f"cells:{len(detail_cells)}"])
    rail_graph = brn.RailGraphData(nodes=rail_nodes, edges=rail_edges, yards=yards, source_fingerprint=fp)
    isrn_bytes = brn.encode_isrn(rail_graph, compress=compress)

    stats = {
        "region": region_name,
        "blocks_read": len(block_cells),
        "cells_read": len(detail_cells),
        "road_edges": len(road_ways),
        "road_bridges": road_bridges,
        "isrd_bytes": len(isrd_bytes),
        "rail_nodes": len(rail_nodes),
        "rail_edges": len(rail_edges),
        "rail_bridges": rail_bridges,
        "rail_yards": len(yards),
        "isrn_bytes": len(isrn_bytes),
    }
    return isrd_bytes, isrn_bytes, stats


def build_region(
    terrain_root: Path,
    region: str,
    out_dir: Path | None,
    *,
    skip_cells: bool = False,
    include_tertiary: bool = True,
    compress: bool = True,
) -> dict:
    """Compile one region's ``roads.isrd`` and ``rail.isrn`` from its structures directory."""
    t0 = time.perf_counter()
    struct_dir = terrain_root / region / "structures"
    manifest_path = struct_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing structures manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    block_size = float(manifest.get("blockSizeMeters") or 8000.0)
    cell_size = float(manifest.get("cellSizeMeters") or 2000.0)

    blocks_dir = struct_dir / "blocks"
    block_cells: list[DecodedCell] = []
    if blocks_dir.is_dir():
        for bin_path in sorted(blocks_dir.glob("*.bin")):
            block_cells.append(decode_isst_bytes(bin_path.read_bytes(), block_size, want_stations=False))

    detail_cells: list[DecodedCell] = []
    cells_dir = struct_dir / "cells"
    if not skip_cells and cells_dir.is_dir():
        for bin_path in sorted(cells_dir.glob("*.bin")):
            detail_cells.append(decode_isst_bytes(bin_path.read_bytes(), cell_size, want_stations=True))

    isrd_bytes, isrn_bytes, stats = build_graphs_from_decoded_cells(
        region,
        block_cells,
        detail_cells,
        include_tertiary=include_tertiary,
        compress=compress,
    )

    dest = (out_dir / region) if out_dir is not None else (terrain_root / region / "traffic")
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "roads.isrd").write_bytes(isrd_bytes)
    (dest / "rail.isrn").write_bytes(isrn_bytes)
    stats["elapsed_s"] = round(time.perf_counter() - t0, 2)
    stats["out_dir"] = str(dest)
    return stats


def discover_regions(terrain_root: Path) -> list[str]:
    regions: list[str] = []
    for p in sorted(terrain_root.glob("*/structures/manifest.json")):
        regions.append(p.parent.parent.name)
    return regions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compile ISRD/ISRN traffic graphs from StructureCell v2 packs.")
    parser.add_argument("--terrain-root", type=Path, default=Path("game/assets/terrain"))
    parser.add_argument("--region", action="append", default=[], help="Region directory name (repeatable).")
    parser.add_argument("--all", action="store_true", help="Process all installed structure regions.")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output base directory (default: <terrain>/<region>/traffic).")
    parser.add_argument("--skip-cells", action="store_true", help="Skip 2 km cells (faster; omits rail sidings and station buildings).")
    parser.add_argument("--no-tertiary", action="store_true", help="Exclude tertiary roads (primary + secondary only).")
    parser.add_argument("--no-compress", action="store_true", help="Write uncompressed ISRD/ISRN payloads.")
    args = parser.parse_args(argv)

    targets = discover_regions(args.terrain_root) if args.all else list(args.region)
    if not targets:
        parser.error("Specify --region <name> or --all.")

    for reg in targets:
        stats = build_region(
            args.terrain_root,
            reg,
            args.out_dir,
            skip_cells=args.skip_cells,
            include_tertiary=not args.no_tertiary,
            compress=not args.no_compress,
        )
        print(
            f"[traffic-extract] {stats['region']}: "
            f"roads={stats['road_edges']} (bridges={stats['road_bridges']}, {stats['isrd_bytes'] / 1024:.1f} KiB) "
            f"rail={stats['rail_edges']} nodes={stats['rail_nodes']} yards={stats['rail_yards']} "
            f"(bridges={stats['rail_bridges']}, {stats['isrn_bytes'] / 1024:.1f} KiB) "
            f"in {stats['elapsed_s']:.2f}s -> {stats['out_dir']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
