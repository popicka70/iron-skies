#!/usr/bin/env python3
"""Offline ISRD v1 continental major-road corridor graph builder (ADR-0036 / Spec 0068).

Encodes road nodes, edges (with canonical BridgeGeometry.ComputeCellBridgeId hashes),
CSR outgoing edge offsets, and polyline vertices into little-endian zlib-compressed
``ISRD`` v1 binary files byte-compatible with ``src/IronSkies.FlightModel/Traffic/RoadNetworkGraph.cs``.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import math
from pathlib import Path
import struct
import zlib

ISRD_MAGIC = 0x44525349  # "ISRD" little-endian
ISRD_VERSION = 1
FLAG_ZLIB = 1

ROAD_CLASS_ID = {
    "primary": 0,
    "secondary": 1,
    "tertiary": 2,
}

EDGE_FLAG_BRIDGE = 1 << 0
EDGE_FLAG_ONEWAY = 1 << 1
EDGE_FLAG_TUNNEL = 1 << 2
EDGE_FLAG_DISUSED = 1 << 3

CELL_BRIDGE_KEY_BASE = 0xB000_0000_0000_0000
CELL_BRIDGE_KEY_MASK = 0xF000_0000_0000_0000


@dataclass(frozen=True)
class RoadWayInput:
    """One simplified road way in shared UTM 30N local metres."""

    edge_id: int
    points: list[tuple[float, float]]
    road_class: str = "primary"
    width_m: float = 7.0
    is_bridge: bool = False
    one_way: bool = False
    is_tunnel: bool = False
    disused: bool = False
    bridge_structure_id: int = 0


def fnv1a_64_quantized(east_m: float, north_m: float) -> int:
    """Deterministic 64-bit node ID from 0.5 m quantized UTM 30N local coordinates."""
    h = 14695981039346656037
    prime = 1099511628211
    mask = 0xFFFFFFFFFFFFFFFF
    qx = int(math.floor(east_m * 2.0 + 0.5)) & mask
    qy = int(math.floor(north_m * 2.0 + 0.5)) & mask
    for v in (qx, qy):
        h ^= v
        h = (h * prime) & mask
    return h


def compute_cell_bridge_id(
    cell_x: int,
    cell_y: int,
    line_kind: int,
    bridge_type: int,
    points: list[tuple[float, float]],
) -> int:
    """Matches C# ``BridgeGeometry.ComputeCellBridgeId`` bit-for-bit."""
    h = 14695981039346656037
    prime = 1099511628211
    mask = 0xFFFFFFFFFFFFFFFF

    def mix(val: int) -> None:
        nonlocal h
        h ^= val & mask
        h = (h * prime) & mask

    mix(cell_x & 0xFFFFFFFF)
    mix(cell_y & 0xFFFFFFFF)
    mix(line_kind & 0xFF)
    mix(bridge_type & 0xFF)
    mix((len(points) * 2) & 0xFFFFFFFF)
    if len(points) >= 2:
        se = int(math.floor(points[0][0] * 2.0 + 0.5))
        sn = int(math.floor(points[0][1] * 2.0 + 0.5))
        ee = int(math.floor(points[-1][0] * 2.0 + 0.5))
        en = int(math.floor(points[-1][1] * 2.0 + 0.5))
        mid_idx = len(points) // 2
        me = int(math.floor(points[mid_idx][0] * 2.0 + 0.5))
        mn = int(math.floor(points[mid_idx][1] * 2.0 + 0.5))
        for val in (se, sn, me, mn, ee, en):
            mix(val)
    return CELL_BRIDGE_KEY_BASE | (h & (~CELL_BRIDGE_KEY_MASK & mask))


def polyline_length_m(points: list[tuple[float, float]]) -> float:
    total = 0.0
    for i in range(len(points) - 1):
        dx = points[i + 1][0] - points[i][0]
        dy = points[i + 1][1] - points[i][1]
        total += math.hypot(dx, dy)
    return total


def encode_isrd(ways: list[RoadWayInput], compress: bool = True) -> bytes:
    """Builds CSR adjacency and encodes road ways into an ``ISRD`` v1 binary blob."""
    node_map: dict[int, int] = {}
    nodes: list[tuple[int, float, float, int]] = []
    edges: list[tuple[int, int, int, int, int, int, int, int, int, int]] = []
    vertices: list[tuple[float, float]] = []

    def intern_node(east_m: float, north_m: float, kind: int = 0) -> int:
        nid = fnv1a_64_quantized(east_m, north_m)
        existing = node_map.get(nid)
        if existing is not None:
            return existing
        idx = len(nodes)
        node_map[nid] = idx
        nodes.append((nid, float(east_m), float(north_m), kind))
        return idx

    bridge_links = 0
    for way in ways:
        if len(way.points) < 2:
            continue
        start_kind = 1 if way.is_bridge else 0
        start_idx = intern_node(way.points[0][0], way.points[0][1], start_kind)
        end_idx = intern_node(way.points[-1][0], way.points[-1][1], start_kind)
        v_start = len(vertices)
        for pt in way.points:
            vertices.append((float(pt[0]), float(pt[1])))
        length_mm = max(1, int(round(polyline_length_m(way.points) * 1000.0)))
        width_cm = max(1, int(round(way.width_m * 100.0)))
        rc = ROAD_CLASS_ID.get(way.road_class.lower(), 0)
        flags = 0
        if way.is_bridge:
            flags |= EDGE_FLAG_BRIDGE
        if way.one_way:
            flags |= EDGE_FLAG_ONEWAY
        if way.is_tunnel:
            flags |= EDGE_FLAG_TUNNEL
        if way.disused:
            flags |= EDGE_FLAG_DISUSED
        if way.bridge_structure_id != 0:
            bridge_links += 1
        edges.append((
            way.edge_id,
            start_idx,
            end_idx,
            length_mm,
            v_start,
            len(way.points),
            width_cm,
            rc,
            flags,
            way.bridge_structure_id,
        ))

    counts = [0] * len(nodes)
    for e in edges:
        counts[e[1]] += 1
    csr_offsets = [0] * (len(nodes) + 1)
    for i, c in enumerate(counts):
        csr_offsets[i + 1] = csr_offsets[i] + c

    payload = bytearray()
    for nid, east, north, _kind in nodes:
        payload.extend(struct.pack("<Qdd", nid, east, north))
    for _nid, _east, _north, kind in nodes:
        payload.append(kind & 0xFF)
    for off in csr_offsets:
        payload.extend(struct.pack("<I", off))
    for (edge_id, start_idx, end_idx, length_mm, v_start, v_count, width_cm, rc, flags, bridge_id) in edges:
        payload.extend(struct.pack(
            "<QIIIIHHBBHQ",
            edge_id,
            start_idx,
            end_idx,
            length_mm,
            v_start,
            v_count,
            width_cm,
            rc,
            flags,
            0,
            bridge_id,
        ))
    for east, north in vertices:
        payload.extend(struct.pack("<dd", east, north))

    crc = zlib.crc32(payload) & 0xFFFFFFFF
    body = zlib.compress(bytes(payload), level=6) if compress else bytes(payload)
    h_flags = FLAG_ZLIB if compress else 0
    header = struct.pack(
        "<IHHIIIII",
        ISRD_MAGIC,
        ISRD_VERSION,
        h_flags,
        len(nodes),
        len(edges),
        len(vertices),
        bridge_links,
        0,
    ) + struct.pack("<I", crc)
    return header + body


def decode_isrd(blob: bytes) -> dict:
    """Decodes an ``ISRD`` v1 blob back into summary dictionaries for verification."""
    if len(blob) < 32:
        raise ValueError("ISRD blob shorter than 32-byte header")
    magic, version, h_flags, node_count, edge_count, vertex_count, bridge_links, _res, expected_crc = struct.unpack(
        "<IHHIIIIII", blob[:32]
    )
    if magic != ISRD_MAGIC:
        raise ValueError(f"Invalid ISRD magic 0x{magic:08X}")
    if version != ISRD_VERSION:
        raise ValueError(f"Unsupported ISRD version {version}")
    raw = zlib.decompress(blob[32:]) if (h_flags & FLAG_ZLIB) else blob[32:]
    actual_crc = zlib.crc32(raw) & 0xFFFFFFFF
    if actual_crc != expected_crc:
        raise ValueError(f"ISRD CRC32 mismatch: expected 0x{expected_crc:08X}, got 0x{actual_crc:08X}")

    pos = 0
    nodes = []
    for _ in range(node_count):
        nid, east, north = struct.unpack_from("<Qdd", raw, pos)
        nodes.append({"node_id": nid, "east_m": east, "north_m": north, "kind": 0})
        pos += 24
    for i in range(node_count):
        nodes[i]["kind"] = raw[pos]
        pos += 1
    csr_offsets = list(struct.unpack_from(f"<{node_count + 1}I", raw, pos))
    pos += (node_count + 1) * 4
    edges = []
    for _ in range(edge_count):
        edge_id, start_n, end_n, length_mm, v_start, v_count, width_cm, rc, flags, _r, bridge_id = struct.unpack_from(
            "<QIIIIHHBBHQ", raw, pos
        )
        edges.append({
            "edge_id": edge_id,
            "start_node": start_n,
            "end_node": end_n,
            "length_mm": length_mm,
            "vertex_start": v_start,
            "vertex_count": v_count,
            "width_cm": width_cm,
            "road_class": rc,
            "flags": flags,
            "bridge_structure_id": bridge_id,
        })
        pos += 40
    vertices = []
    for _ in range(vertex_count):
        east, north = struct.unpack_from("<dd", raw, pos)
        vertices.append((east, north))
        pos += 16
    return {
        "nodes": nodes,
        "csr_offsets": csr_offsets,
        "edges": edges,
        "vertices": vertices,
        "bridge_links": bridge_links,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build ISRD v1 continental road graph sidecar.")
    parser.add_argument("--output", required=True, type=Path, help="Output .isrd file path.")
    parser.add_argument("--no-compress", action="store_true", help="Write uncompressed payload.")
    parser.add_argument("--self-test", action="store_true", help="Emit a minimal synthetic corridor.")
    args = parser.parse_args(argv)

    if not args.self_test:
        raise SystemExit("Full OSM PBF ingestion runs offline per region; pass --self-test for fixture output.")

    bridge_id = compute_cell_bridge_id(0, 0, 0, 1, [(500.0, 0.0), (620.0, 0.0)])
    ways = [
        RoadWayInput(1, [(0.0, 0.0), (500.0, 0.0)], "primary", 7.5),
        RoadWayInput(2, [(500.0, 0.0), (620.0, 0.0)], "primary", 7.5, is_bridge=True, bridge_structure_id=bridge_id),
        RoadWayInput(3, [(620.0, 0.0), (1200.0, 0.0)], "primary", 7.5),
    ]
    blob = encode_isrd(ways, compress=not args.no_compress)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(blob)
    print(f"Wrote {len(blob)} bytes to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
