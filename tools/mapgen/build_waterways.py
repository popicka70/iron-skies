#!/usr/bin/env python3
"""Build an optional water pack from pinned structures extracts and installed DEMs."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import struct
import tempfile

import numpy as np
import osmium
from rasterio.warp import transform, transform_bounds
from shapely import (LineString, Point, Polygon, STRtree, box,
                     constrained_delaunay_triangles, make_valid, union_all)

from height_source import HeightSource
from network import parse_year
from river_geometry import (channel_width, merge_ways, network_profile,
                            segment_height, smooth_line, smooth_profile)
from structures_common import (CACHE, CRS, ORIGIN_EASTING, ORIGIN_NORTHING,
                               load_theatre, sha256_file)

TILE = 8000
LAKES = {"lake", "reservoir", "pond", "oxbow", "lagoon"}
BANKS = {"river", "canal", "stream"}


def project(coords):
    lon, lat = zip(*coords)
    x, y = transform("EPSG:4326", CRS, lon, lat)
    return [(e - ORIGIN_EASTING, n - ORIGIN_NORTHING) for e, n in zip(x, y)]


def polygons(geometry):
    if geometry.is_empty:
        return
    if geometry.geom_type == "Polygon":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from polygons(part)


def water_kind(tags):
    if tags.get("natural") != "water" and tags.get("waterway") != "riverbank":
        return None
    kind = tags.get("water")
    if kind in BANKS or tags.get("waterway") == "riverbank":
        return "bank"
    if kind in LAKES or not kind:
        return "lake"
    return None


def read_extracts(entries, extent, work):
    coast_extent = extent.buffer(TILE)
    w, s, e, n = coast_extent.bounds
    geographic = box(*transform_bounds(
        CRS, "EPSG:4326", w + ORIGIN_EASTING, s + ORIGIN_NORTHING,
        e + ORIGIN_EASTING, n + ORIGIN_NORTHING))
    ways, nodes, areas, coastlines = {}, {}, {}, {}
    for path in entries:
        print(f"Reading {path.name}", flush=True)
        with tempfile.TemporaryDirectory(dir=work, prefix="locations-") as scratch:
            processor = (osmium.FileProcessor(path)
                         .with_locations(f"sparse_file_array,{scratch}/nodes")
                         .with_areas(osmium.filter.KeyFilter("natural", "waterway"))
                         .with_filter(osmium.filter.KeyFilter("natural", "waterway")))
            for obj in processor:
                tags = obj.tags
                if obj.is_way() and tags.get("natural") == "coastline":
                    coordinates = [(node.lon, node.lat) for node in obj.nodes
                                   if node.location.valid()]
                    if len(coordinates) >= 2 and geographic.intersects(LineString(coordinates)):
                        line = LineString(project(coordinates))
                        if coast_extent.intersects(line):
                            coastlines.setdefault(obj.id, line)
                    continue
                year = parse_year(tags.get("start_date") or tags.get("opening_date"))
                if year is not None and year > 1944:
                    continue
                if (obj.is_way()
                        and tags.get("waterway") in ("river", "canal")
                        and tags.get("tunnel", "no") == "no" and tags.get("covered") != "yes"):
                    runs = [[]]
                    for node in obj.nodes:
                        if node.location.valid():
                            if not runs[-1] or runs[-1][-1][0] != node.ref:
                                runs[-1].append((node.ref, node.lon, node.lat))
                        elif runs[-1]:
                            runs.append([])
                    kept = []
                    for run in runs:
                        if len(run) < 2:
                            continue
                        coordinates = [(lon, lat) for _, lon, lat in run]
                        if not geographic.intersects(LineString(coordinates)):
                            continue
                        points = project(coordinates)
                        if not extent.intersects(LineString(points)):
                            continue
                        ids = [ref for ref, _, _ in run]
                        nodes.update(zip(ids, points))
                        kept.append((ids, tags.get("name", ""), channel_width(tags)))
                    # Prefer the copy with the most valid nodes at extract boundaries.
                    if kept and sum(len(run[0]) for run in kept) > sum(
                            len(run[0]) for run in ways.get(obj.id, ())):
                        ways[obj.id] = kept
                elif obj.is_area() and obj.id not in areas and (kind := water_kind(tags)):
                    parts = []
                    for outer in obj.outer_rings():
                        ring = [(node.lon, node.lat) for node in outer]
                        if len(ring) < 4 or not geographic.intersects(Polygon(ring).envelope):
                            continue
                        holes = [[(node.lon, node.lat) for node in inner]
                                 for inner in obj.inner_rings(outer)]
                        area = make_valid(Polygon(project(ring), [project(h) for h in holes]))
                        if area.intersects(extent):
                            parts.extend((kind, p) for p in polygons(area) if p.area >= 25)
                    if parts:
                        areas[obj.id] = parts
            del processor
    return nodes, [w for key in sorted(ways) for w in ways[key]], [
        a for key in sorted(areas) for a in areas[key]], list(coastlines.values())


def build_profiles(nodes, ways, lakes, sample):
    heights, edges, shared, chains = [], [], {}, []
    lake_index = STRtree(lakes)
    lake_members = defaultdict(list)
    for ids, name, width in merge_ways(ways):
        points = smooth_line([nodes[node] for node in ids], width)
        if not points:
            continue
        h = smooth_profile([max(0.32, sample(*p) + 0.12) for p in points])
        indices = []
        linked_lakes = set()
        for i, (p, value) in enumerate(zip(points, h)):
            end = ids[0] if i == 0 else ids[-1] if i == len(points) - 1 else None
            j = shared.get(end) if end is not None else None
            if j is None:
                j = len(heights)
                heights.append(value)
                if end is not None:
                    shared[end] = j
            else:
                heights[j] = max(heights[j], value)
            indices.append(j)
            for k in lake_index.query(Point(p), predicate="intersects"):
                lake_members[k].append(j)
                linked_lakes.add(int(k))
        edges.extend(zip(indices, indices[1:]))
        chains.append((name, width, ids[0], ids[-1], points, indices, linked_lakes))
    lake_stations = []
    for k, lake in enumerate(lakes):
        members = lake_members[k]
        station = len(heights)
        if members:
            heights.append(min(heights[i] for i in members))
            edges.extend((a, b) for i in members for a, b in ((station, i), (i, station)))
        else:
            p = lake.representative_point()
            heights.append(max(0.32, sample(p.x, p.y) + 0.12))
        lake_stations.append(station)
    network_profile(heights, edges)
    return chains, heights, [heights[i] for i in lake_stations]


def chain_names(chains):
    """Named chains by total length: ``[(metres, chain count, name), ...]``."""
    summary = defaultdict(lambda: [0, 0.0])
    for name, _, _, _, points, _, _ in chains:
        if not name:
            continue
        entry = summary[name]
        entry[0] += 1
        entry[1] += sum(math.dist(a, b) for a, b in zip(points, points[1:]))
    return sorted(((round(length), count, name)
                   for name, (count, length) in summary.items()), reverse=True)


def connectivity(chains, names, banks=()):
    """Report components through real nodes, lakes and contiguous bank polygons."""
    if not names:
        return {}
    groups = {}

    def root(key):
        while key in groups:
            if groups[key] in groups:
                groups[key] = groups[groups[key]]
            key = groups[key]
        return key

    def join(a, b):
        ra, rb = root(a), root(b)
        if ra != rb:
            groups[rb] = ra

    tree = STRtree(banks)
    for k, bank in enumerate(banks):
        for other in tree.query(bank, predicate="intersects"):
            if other > k:
                join(("bank", k), ("bank", int(other)))
    for _, _, a, b, line, _, lakes in chains:
        join(a, b)
        for k in sorted(lakes):
            join(a, ("lake", k))
        for k in tree.query(LineString(line), predicate="intersects"):
            join(a, ("bank", int(k)))

    report = {}
    for name in names:
        aliases = {token.strip().casefold() for token in name.split("|")}
        selected = [c for c in chains if c[0].strip().casefold() in aliases]
        points = defaultdict(dict)
        for _, _, a, b, line, _, _ in selected:
            points[root(a)].update({a: line[0], b: line[-1]})
        gaps = {}
        for key, ends in points.items():
            others = [p for k, group in points.items() if k != key for p in group.values()]
            if not others:
                continue
            tree = STRtree([Point(p) for p in others])
            nearest = min((math.dist(p, q), p, q) for p in ends.values()
                          for q in [others[tree.nearest(Point(p))]])
            distance, a, b = nearest
            if distance > 50:
                gaps[tuple(sorted((a, b)))] = round(distance, 1)
        report[name] = {"components": len(points), "gapsOver50m": [
            {"a": a, "b": b, "metres": value} for (a, b), value in sorted(gaps.items())]}
    return report


def write_tiles(output, extent, banks, lakes, lake_heights, chains, heights, sample):
    bank_index = STRtree(banks)
    lake_index = STRtree(lakes)
    segments, lines, ribbons = [], [], []
    for _, width, _, _, points, samples, _ in chains:
        for a, b, i, j in zip(points, points[1:], samples, samples[1:]):
            if a == b:
                continue
            line = LineString((a, b))
            lines.append(line)
            segments.append(((*a, heights[i]), (*b, heights[j])))
            midpoint = line.interpolate(0.5, normalized=True)
            if not (bank_index.query(midpoint, predicate="intersects").size
                    or lake_index.query(midpoint, predicate="intersects").size):
                ribbons.append(line.buffer(width / 2, quad_segs=3))
    surfaces = banks + lakes + ribbons
    surface_index, line_index = STRtree(surfaces), STRtree(lines)
    w, s, e, n = extent.bounds
    tiles = []
    written = 0
    for y in range(math.floor(s / TILE), math.ceil(n / TILE)):
        for x in range(math.floor(w / TILE), math.ceil(e / TILE)):
            ox, oy = x * TILE, y * TILE
            tile = extent.intersection(box(ox, oy, ox + TILE, oy + TILE))
            candidates = sorted(surface_index.query(tile, predicate="intersects"))
            if not candidates or tile.area == 0:
                continue
            footprint = union_all([surfaces[i].intersection(tile) for i in candidates])
            boundary = tile.boundary
            vertices, indices = {}, []
            for polygon in polygons(footprint):
                # Simplifying *after* clipping can erase a long, shallow
                # sliver on only one side of the border. Keep exact crossings.
                geometry = (polygon if polygon.intersects(boundary)
                            else polygon.simplify(1.0, preserve_topology=True)).segmentize(40.0)
                for triangle in constrained_delaunay_triangles(geometry).geoms:
                    coords = list(triangle.exterior.coords)[:3]
                    if not triangle.exterior.is_ccw:
                        coords.reverse()
                    indices.extend(vertices.setdefault(p, len(vertices)) for p in coords)
            if not indices:
                continue
            points = [Point(p) for p in vertices]
            nearest = line_index.nearest(points) if lines else [None] * len(points)
            payload = bytearray(struct.pack("<4sII", b"WS01", len(vertices), len(indices)))
            for p, q, i in zip(vertices, points, nearest):
                inside = lake_index.query(q, predicate="intersects")
                if inside.size:
                    h = min(lake_heights[k] for k in inside)
                elif i is not None and lines[i].distance(q) <= 1500:
                    h = segment_height(p, *segments[i])
                else:
                    h = max(0.32, sample(*p) + 0.12)
                payload.extend(struct.pack("<fff", p[0] - ox, p[1] - oy, h))
            payload.extend(np.asarray(indices, dtype="<u4").tobytes())
            (output / f"{x}_{y}.water").write_bytes(payload)
            tiles.append([x, y])
            written += len(payload)
    return tiles, written


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", action="append", required=True, help="structures lock to read")
    parser.add_argument("--output", type=Path, required=True, help="new pack directory")
    parser.add_argument("--bounds", type=float, nargs=4, action="append", metavar=("W", "S", "E", "N"),
                        help="optional subset in local metres on the 8 km grid")
    parser.add_argument("--river", action="append", default=[], help="OSM name for connectivity report")
    parser.add_argument("--list-names", type=int, metavar="N",
                        help="print the N named channels with the most mapped length")
    parser.add_argument("--topology-only", action="store_true", help="report connectivity without writing mesh tiles")
    parser.add_argument("--cache", type=Path, default=CACHE / "osm")
    parser.add_argument("--scratch", type=Path, help="directory for temporary OSM node indexes")
    args = parser.parse_args()
    regions = [load_theatre(name) for name in args.region]
    entries = {}
    for region in regions:
        pins = region.read_lock().get("osm")
        if not pins:
            parser.error(f"{region.id} has no pinned OSM inputs")
        for pin in pins:
            entries[pin["file"]] = pin
    if args.bounds:
        areas = []
        for w, s, e, n in args.bounds:
            if not (w < e and s < n) or any(v % TILE for v in (w, s, e, n)):
                parser.error("--bounds must be an ordered rectangle on the 8 km grid")
            areas.append(box(w, s, e, n))
        extent = union_all(areas)
    else:
        extent = union_all([box(*region.bounds_m) for region in regions])
    paths = []
    for name, pin in entries.items():
        path = args.cache / name
        if not path.is_file() or path.stat().st_size != pin["bytes"] or sha256_file(path) != pin["sha256"]:
            parser.error(f"missing or incorrect pinned extract: {path}")
        paths.append(path)
    args.output.mkdir(parents=True, exist_ok=False)
    if args.scratch is not None:
        args.scratch.mkdir(parents=True, exist_ok=True)
    nodes, ways, areas, coastlines = read_extracts(paths, extent.buffer(3000), args.scratch or args.output)
    # Unlike a local region DEM, Europe's 2 km overview must be the last fallback.
    dem = HeightSource("europe-1944", include_region=False)
    if not dem.sources:
        parser.error("no installed Europe DEM")
    print(f"Height sources: {dem.describe()}", flush=True)
    lakes = [p for kind, p in areas if kind == "lake"]
    banks = [p for kind, p in areas if kind == "bank"]
    chains, heights, lake_heights = build_profiles(nodes, ways, lakes, dem)
    if args.list_names:
        for metres, count, name in chain_names(chains)[:args.list_names]:
            print(f"name {metres:>8} m {count:>4}  {name}")
    topology = connectivity(chains, args.river, banks)
    if args.topology_only:
        (args.output / "connectivity.json").write_text(json.dumps(topology, indent=2) + "\n")
        print(json.dumps(topology))
        return
    tiles, size = write_tiles(args.output, extent, banks, lakes, lake_heights, chains, heights, dem)
    coast = STRtree(coastlines)
    inland = [[x, y] for x, y in tiles if not coast.query(
        box((x - 1) * TILE, (y - 1) * TILE, (x + 2) * TILE, (y + 2) * TILE),
        predicate="intersects").size]
    manifest = {
        "version": 1, "crs": CRS, "origin": [ORIGIN_EASTING, ORIGIN_NORTHING],
        "tileSize": TILE, "tiles": tiles, "inlandTiles": inland, "sources": list(entries.values()),
        "connectivity": topology,
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (args.output / "LICENSE-DATA.txt").write_text(
        "Contains information from OpenStreetMap, which is made available under the "
        "Open Database License (ODbL): https://opendatacommons.org/licenses/odbl/1-0/\n"
        "© OpenStreetMap contributors: https://www.openstreetmap.org/copyright\n"
        f"DEM inputs: {dem.describe()}. See the terrain packs' LICENSE-DATA.txt files.\n")
    print(f"{len(chains)} chains, {len(banks)} banks, {len(lakes)} lakes; "
          f"{len(tiles)} tiles, {size} bytes")
    print(json.dumps(manifest["connectivity"]))


if __name__ == "__main__":
    main()
