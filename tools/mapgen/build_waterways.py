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
                     constrained_delaunay_triangles, make_valid, prepare, union_all)
from shapely.errors import GEOSException

from height_source import HeightSource
from network import parse_year
from river_geometry import (channel_width, merge_ways, network_profile,
                            segment_height, smooth_line, smooth_profile)
from structures_common import (CACHE, CRS, ORIGIN_EASTING, ORIGIN_NORTHING,
                               RegionBounds, load_registry, load_theatre,
                               owner_of_point, ownership_geometry, poly_geometry,
                               sha256_file)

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


def water_kind(tags, salt_ponds=False):
    if tags.get("waterway") == "dock" or tags.get("water") == "dock":
        return "dock"
    # Opt-in (absent = off): Mediterranean salt pans are mapped as
    # `landuse=salt_pond`, not `natural=water`, but they are shallow water in
    # the 1944 landscape (Trapani's Salina Salinella). The R18 water config
    # enables this; every earlier pack is byte-identical without the flag.
    if salt_ponds and tags.get("landuse") == "salt_pond":
        return "lake"
    if tags.get("natural") != "water" and tags.get("waterway") != "riverbank":
        return None
    kind = tags.get("water")
    if kind in BANKS or tags.get("waterway") == "riverbank":
        return "bank"
    if kind in LAKES or not kind:
        return "lake"
    return None


def water_excluded(tags, config):
    """Is this mapped lake a post-war reservoir or a listed modern lake?

    Opt-in through the region's ``[water]`` table (R18). ``drop_reservoirs``
    removes every ``water=reservoir`` area unless its name contains one of
    ``keep_reservoir_names`` (the 1923-27 Sicilian/Sardinian dams); the
    ``exclude_names`` list handles artificial lakes mapped without
    ``water=reservoir``. Absent table = nothing excluded, so earlier packs are
    byte-identical. Names are case-insensitive substrings, like the era name
    escapes.
    """
    name = tags.get("name", "").lower()
    if config.get("drop_reservoirs") and tags.get("water") == "reservoir":
        keep = [word.lower() for word in config.get("keep_reservoir_names", [])]
        if not any(word in name for word in keep):
            return True
    return any(word.lower() in name for word in config.get("exclude_names", []))


def waterway_excluded(tags, config):
    """Is this mapped river/canal a post-war engineered waterway?

    Opt-in through the same region ``[water]`` table (R24). The Gabčíkovo
    headrace and its tailrace are mapped as ``waterway=canal`` with no
    ``start_date``, so the date filter cannot see them and R18's lake-only
    ``exclude_names`` never runs. ``exclude_way_names`` removes a named
    river/canal way; absent key = nothing excluded, so earlier packs are
    byte-identical. Names are case-insensitive substrings.
    """
    name = tags.get("name", "").lower()
    return any(word.lower() in name for word in config.get("exclude_way_names", []))


def engineered_edge(tags):
    return (tags.get("man_made") == "quay" or tags.get("barrier") == "retaining_wall"
            or tags.get("embankment") in ("yes", "dyke")
            or tags.get("man_made") == "embankment"
            or tags.get("barrier") == "wall")


def round_dock(dock):
    # Round protruding and recessed corners, not long straight berth faces.
    # Limit the fillet by basin size and keep narrow entrances/components.
    radius = min(3.0, dock.minimum_clearance / 2)
    if radius < 0.25:
        return dock
    rounded = dock.buffer(-radius, quad_segs=3).buffer(radius, quad_segs=3)
    rounded = rounded.buffer(radius, quad_segs=3).buffer(-radius, quad_segs=3)
    if (rounded.is_empty or rounded.geom_type != "Polygon"
            or len(rounded.interiors) != len(dock.interiors)):
        return dock
    distance = dock.boundary.hausdorff_distance(rounded.boundary)
    if not math.isfinite(distance) or distance > radius:
        return dock
    return rounded


def read_extracts(entries, extent, work, water_config=None):
    water_config = water_config or {}
    coast_extent = extent.buffer(TILE)
    w, s, e, n = coast_extent.bounds
    geographic = box(*transform_bounds(
        CRS, "EPSG:4326", w + ORIGIN_EASTING, s + ORIGIN_NORTHING,
        e + ORIGIN_EASTING, n + ORIGIN_NORTHING))
    ways, nodes, areas, coastlines, edges, cities = {}, {}, {}, {}, {}, {}
    for path in entries:
        print(f"Reading {path.name}", flush=True)
        with tempfile.TemporaryDirectory(dir=work, prefix="locations-") as scratch:
            processor = (osmium.FileProcessor(path)
                         .with_locations(f"sparse_file_array,{scratch}/nodes")
                         .with_areas(osmium.filter.KeyFilter("natural", "waterway", "water",
                                                            "landuse", "industrial", "man_made"))
                         .with_filter(osmium.filter.KeyFilter("natural", "waterway", "water",
                                                             "landuse", "industrial", "man_made", "barrier",
                                                             "embankment", "place")))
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
                if obj.is_node() and tags.get("place") == "city":
                    if geographic.covers(Point(obj.lon, obj.lat)):
                        city = Point(project([(obj.lon, obj.lat)])[0]).buffer(4000)
                        if city.intersects(extent):
                            cities.setdefault(obj.id, city)
                    continue
                if obj.is_way() and engineered_edge(tags):
                    coordinates = [(node.lon, node.lat) for node in obj.nodes
                                   if node.location.valid()]
                    if len(coordinates) >= 2 and geographic.intersects(LineString(coordinates)):
                        line = LineString(project(coordinates))
                        if extent.intersects(line):
                            margin = 3 if tags.get("barrier") == "wall" and not tags.get("wall") else 7
                            edges.setdefault(obj.id, line.buffer(margin, cap_style="flat"))
                if (obj.is_way()
                        and tags.get("waterway") in ("river", "canal")
                        and tags.get("tunnel", "no") == "no" and tags.get("covered") != "yes"
                        and not waterway_excluded(tags, water_config)):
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
                elif obj.is_area():
                    kind = water_kind(tags, water_config.get("include_salt_ponds", False))
                    if kind is None and (tags.get("landuse") in ("port", "harbour")
                                         or tags.get("industrial") == "port"
                                         or tags.get("man_made") == "quay"):
                        kind = "port"
                    if kind is None and tags.get("natural") in ("sand", "shingle"):
                        kind = "bar"
                    if kind is None:
                        continue
                    if kind == "lake" and water_excluded(tags, water_config):
                        continue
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
                        existing = areas.get(obj.id)
                        if (existing is None
                                or sum(p.area for _, p in parts) > sum(p.area for _, p in existing) + 1e-3):
                            areas[obj.id] = parts
            del processor
    return (nodes, [w for key in sorted(ways) for w in ways[key]],
            [a for key in sorted(areas) for a in areas[key]], list(coastlines.values()),
            [edges[k] for k in sorted(edges)], [cities[k] for k in sorted(cities)])


def surface_height(sample, x, y):
    if getattr(sample, "handles_floor", False):
        return sample(x, y)
    return max(0.32, sample(x, y) + 0.12)


class DepressionAwareSampler:
    """Preserve real below-sea-level inland depression elevations (e.g. Lake Qarun -44 m).

    Coastal tiles within ``coast_buffer_m`` of mapped coastlines keep the
    ``>= 0.32 m`` sea-level floor so estuaries and coastal lagoons sit above the
    0.30 m sea plane. Inland endorheic basins (``raw <= -3.0 m`` on inland tiles)
    keep ``raw + 0.12`` so their water sits on the depression floor instead of
    floating above it.
    """

    handles_floor = True

    def __init__(self, dem, coastlines, coast_buffer_m):
        self._dem = dem
        self._coast = STRtree(coastlines)
        self._margin = max(int(coast_buffer_m), 0)

    def __call__(self, x, y):
        tx, ty = math.floor(x / TILE), math.floor(y / TILE)
        tile_coast_box = box(
            tx * TILE - self._margin, ty * TILE - self._margin,
            (tx + 1) * TILE + self._margin, (ty + 1) * TILE + self._margin)
        if self._coast.query(tile_coast_box, predicate="intersects").size:
            return max(0.32, self._dem(x, y) + 0.12)
        raw = self._dem.raw_sample(x, y)
        if raw <= -3.0:
            return raw + 0.12
        return max(0.32, self._dem(x, y) + 0.12)


def merge_water_configs(regions):
    """Combine opt-in ``[water]`` tables across ``regions``.

    When zero or one region defines ``[water]``, the result is identical to
    reading that table directly so earlier single-region packs stay unchanged.
    """
    configs = [r.config["water"] for r in regions if r.config.get("water")]
    if not configs:
        return {}
    if len(configs) == 1:
        return dict(configs[0])
    merged = {}
    for flag in ("drop_reservoirs", "include_salt_ponds", "allow_depressions"):
        if any(cfg.get(flag) for cfg in configs):
            merged[flag] = True
    for key in ("keep_reservoir_names", "exclude_names", "exclude_way_names", "historical_reservoirs"):
        seen = []
        for cfg in configs:
            for item in cfg.get(key, ()):
                if item not in seen:
                    seen.append(item)
        if seen:
            merged[key] = seen
    return merged


def inject_historical_reservoirs(water_config, extent, lakes):
    """Append opt-in ``[water] historical_reservoirs`` lon/lat polygons into ``lakes``."""
    entries = (water_config or {}).get("historical_reservoirs")
    if not entries:
        return 0
    added = 0
    for entry in entries:
        coords = entry.get("coordinates") or entry.get("ring")
        if not coords or len(coords) < 3:
            continue
        poly = make_valid(Polygon(project(coords)))
        for p in polygons(poly):
            if p.area >= 25 and p.intersects(extent):
                lakes.append(p)
                added += 1
    return added


def build_profiles(nodes, ways, lakes, sample):
    heights, edges, shared, chains = [], [], {}, []
    lake_index = STRtree(lakes)
    lake_members = defaultdict(list)
    raw_chains = []
    for ids, name, width in merge_ways(ways):
        points = smooth_line([nodes[node] for node in ids], width)
        if not points:
            continue
        raw_samples = [surface_height(sample, *p) for p in points]
        h = smooth_profile(raw_samples)
        indices = []
        linked_lakes = set()
        point_lakes = []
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
            hits = [int(k) for k in lake_index.query(Point(p), predicate="intersects")]
            point_lakes.append(hits)
            for k in hits:
                lake_members[k].append(j)
                linked_lakes.add(k)
        edges.extend(zip(indices, indices[1:]))
        chains.append((name, width, ids[0], ids[-1], points, indices, linked_lakes))
        raw_chains.append((raw_samples, indices, point_lakes))
    lake_stations = []
    lake_dem_levels = []
    for k, lake in enumerate(lakes):
        p = lake.representative_point()
        lake_dem = surface_height(sample, p.x, p.y)
        if lake_members[k]:
            # A small pond's representative point can hit a bridge/building DEM spike;
            # never let it lift intersecting channels by more than 1 m above their profile.
            lake_dem = min(lake_dem, max(heights[i] for i in lake_members[k]) + 1.0)
        station = len(heights)
        heights.append(lake_dem)
        lake_stations.append(station)
        lake_dem_levels.append(lake_dem)
        for i in lake_members[k]:
            # Only direct inlets into the lake station so uphill shoreline
            # ditches cannot drag large lake basins above their DEM level.
            edges.append((i, station))
    for raw_samples, indices, point_lakes in raw_chains:
        if raw_samples[-1] > raw_samples[0]:
            continue
        for pos in range(len(indices) - 1):
            nxt = indices[pos + 1]
            for k in point_lakes[pos]:
                if k not in point_lakes[pos + 1] and heights[nxt] <= lake_dem_levels[k] + 1.0:
                    edges.append((lake_stations[k], nxt))
    network_profile(heights, edges)
    for k, members in lake_members.items():
        level = heights[lake_stations[k]]
        for i in members:
            heights[i] = min(heights[i], level)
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


def exposed_bars(banks, bars):
    """Dry out mapped sediment only where it overlaps a mapped channel."""
    index = STRtree(banks)
    for bar in bars:
        overlaps = index.query(bar, predicate="intersects")
        if overlaps.size:
            yield from polygons(bar.intersection(union_all([banks[i] for i in overlaps])))


def triangulate(geometry):
    """Triangulate a clipped water polygon, dropping GEOS-degenerate slivers.

    Clipping at a tile border can leave a zero-area spike or a nearly collinear
    polygon; GEOS raises ``Unable to find a convex corner`` for the whole tile.
    Repair the polygon and retry the parts; a part that still fails has no
    visible area and contributes no triangles.
    """
    if geometry.is_empty:
        return []
    if not geometry.is_valid:
        geometry = make_valid(geometry)
    parts = [geometry] if geometry.geom_type == "Polygon" else list(polygons(geometry))
    triangles = []
    for part in parts:
        if part.is_empty or part.area <= 1e-6:
            continue
        try:
            triangles.extend(constrained_delaunay_triangles(part).geoms)
        except GEOSException:
            continue
    return triangles


def refine_long_edges(coords, indices: list[int], max_edge: float = 300.0,
                      max_passes: int = 16) -> tuple[list[tuple[float, ...]], list[int]]:
    """Conformally bisect any triangle edge longer than ``max_edge`` metres.

    Accepts 2D ``(x, y)`` or 3D ``(x, y, h)`` vertex tuples. Preserves existing
    vertex indices ``0..len(coords)-1`` (so ``quay_edges`` stay valid) and
    never splits boundary edges already segmentized to ``<= 40 m``.
    """
    pts = list(coords)
    tris = list(indices)
    is_3d = bool(pts) and len(pts[0]) >= 3
    limit_sq = max_edge * max_edge
    for _ in range(max_passes):
        edge_mid: dict[tuple[int, int], int] = {}
        for t in range(0, len(tris), 3):
            a, b, c = tris[t], tris[t + 1], tris[t + 2]
            for u, v in ((a, b), (b, c), (c, a)):
                key = (u, v) if u < v else (v, u)
                if key in edge_mid:
                    continue
                pu, pv = pts[u], pts[v]
                dx, dy = pv[0] - pu[0], pv[1] - pu[1]
                if dx * dx + dy * dy > limit_sq:
                    edge_mid[key] = len(pts)
                    if is_3d:
                        pts.append(((pu[0] + pv[0]) * 0.5, (pu[1] + pv[1]) * 0.5, (pu[2] + pv[2]) * 0.5))
                    else:
                        pts.append(((pu[0] + pv[0]) * 0.5, (pu[1] + pv[1]) * 0.5))
        if not edge_mid:
            break
        new_tris: list[int] = []
        for t in range(0, len(tris), 3):
            v0, v1, v2 = tris[t], tris[t + 1], tris[t + 2]
            m0 = edge_mid.get((v0, v1) if v0 < v1 else (v1, v0), -1)
            m1 = edge_mid.get((v1, v2) if v1 < v2 else (v2, v1), -1)
            m2 = edge_mid.get((v2, v0) if v2 < v0 else (v0, v2), -1)
            mask = (1 if m0 >= 0 else 0) | (2 if m1 >= 0 else 0) | (4 if m2 >= 0 else 0)
            if mask == 0:
                new_tris.extend((v0, v1, v2))
            elif mask == 1:
                new_tris.extend((v0, m0, v2, m0, v1, v2))
            elif mask == 2:
                new_tris.extend((v0, v1, m1, v0, m1, v2))
            elif mask == 4:
                new_tris.extend((v0, v1, m2, m2, v1, v2))
            elif mask == 3:
                p_m0, p_v2 = pts[m0], pts[v2]
                p_v0, p_m1 = pts[v0], pts[m1]
                d02 = (p_m0[0] - p_v2[0]) ** 2 + (p_m0[1] - p_v2[1]) ** 2
                d10 = (p_v0[0] - p_m1[0]) ** 2 + (p_v0[1] - p_m1[1]) ** 2
                if d02 <= d10:
                    new_tris.extend((v0, m0, v2, m0, v1, m1, m0, m1, v2))
                else:
                    new_tris.extend((v0, m0, m1, m0, v1, m1, v0, m1, v2))
            elif mask == 6:
                p_m1, p_v0 = pts[m1], pts[v0]
                p_v1, p_m2 = pts[v1], pts[m2]
                d10 = (p_m1[0] - p_v0[0]) ** 2 + (p_m1[1] - p_v0[1]) ** 2
                d21 = (p_v1[0] - p_m2[0]) ** 2 + (p_v1[1] - p_m2[1]) ** 2
                if d10 <= d21:
                    new_tris.extend((v0, v1, m1, m1, v2, m2, v0, m1, m2))
                else:
                    new_tris.extend((v0, v1, m2, v1, m1, m2, m2, m1, v2))
            elif mask == 5:
                p_m2, p_v1 = pts[m2], pts[v1]
                p_v2, p_m0 = pts[v2], pts[m0]
                d21 = (p_m2[0] - p_v1[0]) ** 2 + (p_m2[1] - p_v1[1]) ** 2
                d02 = (p_v2[0] - p_m0[0]) ** 2 + (p_v2[1] - p_m0[1]) ** 2
                if d21 <= d02:
                    new_tris.extend((v0, m0, m2, m0, v1, m2, m2, v1, v2))
                else:
                    new_tris.extend((v0, m0, m2, m0, v1, v2, m0, v2, m2))
            else:
                new_tris.extend((v0, m0, m2, m0, v1, m1, m2, m1, v2, m0, m1, m2))
        tris = new_tris
    return pts, tris


def write_tiles(output, extent, banks, lakes, lake_heights, chains, heights, sample,
                *, docks=(), engineered=(), cities=(), bars=(), ownership=None):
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
    bank_context = [*engineered, *(dock.buffer(1) for dock in docks)]
    context_index, city_index, bar_index = STRtree(bank_context), STRtree(cities), STRtree(bars)
    w, s, e, n = extent.bounds
    tiles = []
    written = 0
    for y in range(math.floor(s / TILE), math.ceil(n / TILE)):
        for x in range(math.floor(w / TILE), math.ceil(e / TILE)):
            ox, oy = x * TILE, y * TILE
            tile_box = box(ox, oy, ox + TILE, oy + TILE)
            if ownership is not None and not ownership.intersects(tile_box):
                continue
            tile = extent.intersection(tile_box)
            candidates = sorted(surface_index.query(tile, predicate="intersects"))
            if not candidates or tile.area == 0:
                continue
            footprint = union_all([surfaces[i].intersection(tile) for i in candidates])
            sediments = bar_index.query(tile, predicate="intersects")
            if sediments.size:
                wet_banks = union_all([banks[i].intersection(tile)
                                      for i in bank_index.query(tile, predicate="intersects")])
                footprint = footprint.difference(
                    union_all([bars[i].intersection(wet_banks) for i in sediments]))
            boundary = tile.boundary
            vertices, indices = {}, []
            quay_edges = []
            contexts = [bank_context[i] for i in context_index.query(tile, predicate="intersects")]
            urban = city_index.query(tile, predicate="intersects")
            if urban.size:
                # The city-centre fallback only classifies mapped riverbanks,
                # not park lakes, centreline ribbons, or new sediment cutouts.
                mapped_edges = union_all([banks[i].exterior.buffer(2) for i in
                                          bank_index.query(tile, predicate="intersects")])
                contexts.extend(cities[i].intersection(mapped_edges) for i in urban)
            context = union_all(contexts)
            prepare(context)
            for polygon in polygons(footprint):
                # Simplifying *after* clipping can erase a long, shallow
                # sliver on only one side of the border. Keep exact crossings.
                geometry = (polygon if polygon.intersects(boundary)
                            else polygon.simplify(1.0, preserve_topology=True)).segmentize(40.0)
                for triangle in triangulate(geometry):
                    coords = list(triangle.exterior.coords)[:3]
                    if not triangle.exterior.is_ccw:
                        coords.reverse()
                    indices.extend(vertices.setdefault(p, len(vertices)) for p in coords)
                if not context.is_empty:
                    # CCW exterior / CW holes puts land on the right of each edge.
                    for part in polygons(geometry):
                        rings = [part.exterior, *part.interiors]
                        for j, ring in enumerate(rings):
                            coords = list(ring.coords)
                            if ring.is_ccw != (j == 0):
                                coords.reverse()
                            for a, b in zip(coords, coords[1:]):
                                if a not in vertices or b not in vertices or a == b:
                                    continue
                                edge = LineString((a, b))
                                if (not boundary.covers(edge) and context.intersects(edge)
                                        and (context.covers(edge)
                                             or context.intersection(edge).length >= edge.length * 0.6)):
                                    quay_edges.extend((vertices[a], vertices[b]))
            if not indices:
                continue
            vertices, indices = refine_long_edges(vertices, indices, max_edge=300.0)
            points = [Point(p) for p in vertices]
            nearest = line_index.nearest(points) if lines else [None] * len(points)
            payload = bytearray(struct.pack("<4sII", b"WS01", len(vertices), len(indices)))
            for p, q, i in zip(vertices, points, nearest):
                # Clipped/segmentized lake corners can sit ~1e-11 m outside the
                # source polygon from GEOS snap-rounding; match within 1 mm so
                # boundary vertices keep the lake surface height on both tiles.
                inside = lake_index.query(q, predicate="dwithin", distance=1e-3)
                if inside.size:
                    h = min(lake_heights[k] for k in inside)
                elif i is not None and lines[i].distance(q) <= 1500:
                    h = segment_height(p, *segments[i])
                else:
                    h = surface_height(sample, *p)
                payload.extend(struct.pack("<fff", p[0] - ox, p[1] - oy, h))
            payload.extend(np.asarray(indices, dtype="<u4").tobytes())
            (output / f"{x}_{y}.water").write_bytes(payload)
            if quay_edges:
                quay = struct.pack("<4sI", b"WQ01", len(quay_edges))
                quay += np.asarray(quay_edges, dtype="<u4").tobytes()
                (output / f"{x}_{y}.quays").write_bytes(quay)
                written += len(quay)
            tiles.append([x, y])
            written += len(payload)
    return tiles, written


def inland_tiles(tiles, coastlines, margin):
    coast = STRtree(coastlines)
    return [[x, y] for x, y in tiles if not coast.query(
        box(x * TILE - margin, y * TILE - margin, (x + 1) * TILE + margin, (y + 1) * TILE + margin),
        predicate="intersects").size]


def dem_source(regions):
    """The height source for a pack.

    A region whose ``[region] height_source = "geodetic"`` sits beyond the flat
    ±2,000 km height sets (R17), so the pack samples that region's geodetic
    catalog. Absent key = the legacy Europe stack, so every earlier pack is
    byte-identical.
    """
    for region in regions:
        if region.config.get("region", {}).get("height_source") == "geodetic":
            dem = HeightSource(region.id)
            dem.sea_level_floor = True
            return dem
    dem = HeightSource("europe-1944", include_region=False)
    dem.sea_level_floor = True
    return dem


def collect_extract_entries(regions, extent, *, include_neighbours=False, ownership=None,
                            cache_root=CACHE):
    """Return pinned OSM entries for ``regions``, optionally adding overlapping neighbours.

    Target regions' own pins are placed first and win per ``pin["region"]`` so
    overlapping neighbour pins with different snapshot dates never replace them.
    """
    entries = {}
    seen_regions = set()
    for region in regions:
        pins = region.read_lock().get("osm")
        if not pins:
            raise SystemExit(f"{region.id} has no pinned OSM inputs")
        for pin in pins:
            seen_regions.add(pin["region"])
            entries.setdefault(pin["file"], pin)
    if not include_neighbours:
        return entries

    target_area = (extent.buffer(3000) if ownership is None
                   else ownership.buffer(TILE * 2).intersection(extent.buffer(3000)))
    target_ids = {region.id for region in regions}
    for region_id in load_registry():
        if region_id in target_ids:
            continue
        other = load_theatre(region_id)
        if not target_area.intersects(box(*other.bounds_m)):
            continue
        lock = other.read_lock()
        poly_by_region = {
            entry.get("region"): cache_root / "poly" / entry["file"]
            for entry in lock.get("poly", ())
        }
        for pin in lock.get("osm", ()):
            pin_region = pin["region"]
            if pin_region in seen_regions:
                continue
            poly_path = poly_by_region.get(pin_region)
            if poly_path is not None:
                if not poly_path.is_file():
                    raise SystemExit(
                        f"missing extract outline {poly_path}; run fetch_structure_sources.py")
                if not target_area.intersects(poly_geometry(poly_path, other.origin_e, other.origin_n)):
                    continue
            seen_regions.add(pin_region)
            entries.setdefault(pin["file"], pin)
    return entries


def refine_ws01_tile(path: Path, max_edge: float = 300.0) -> tuple[bool, int]:
    """Conformally refine any edges > ``max_edge`` in an existing ``WS01`` tile.

    Preserves vertex indices ``0..vc-1`` so companion ``.quays`` files stay valid.
    Returns ``(modified, refined_triangle_count)``.
    """
    blob = path.read_bytes()
    magic, vc, ic = struct.unpack_from("<4sII", blob, 0)
    if magic != b"WS01" or ic < 3:
        return False, 0
    verts = np.frombuffer(blob, "<f4", count=vc * 3, offset=12).reshape(-1, 3)
    tris_np = np.frombuffer(blob, "<u4", count=ic, offset=12 + vc * 12).reshape(-1, 3)
    xy = verts[:, :2]
    d0 = xy[tris_np[:, 1]] - xy[tris_np[:, 0]]
    d1 = xy[tris_np[:, 2]] - xy[tris_np[:, 1]]
    d2 = xy[tris_np[:, 0]] - xy[tris_np[:, 2]]
    limit_sq = (max_edge + 0.5) ** 2
    max_sq = float(max(
        (d0[:, 0] ** 2 + d0[:, 1] ** 2).max(),
        (d1[:, 0] ** 2 + d1[:, 1] ** 2).max(),
        (d2[:, 0] ** 2 + d2[:, 1] ** 2).max(),
    ))
    if max_sq <= limit_sq:
        return False, 0
    pts_3d = [(float(v[0]), float(v[1]), float(v[2])) for v in verts]
    new_pts, new_tris = refine_long_edges(pts_3d, tris_np.ravel().tolist(), max_edge=max_edge)
    out = bytearray(struct.pack("<4sII", b"WS01", len(new_pts), len(new_tris)))
    out.extend(np.asarray(new_pts, dtype="<f4").tobytes())
    out.extend(np.asarray(new_tris, dtype="<u4").tobytes())
    tmp = path.with_suffix(".water.tmp")
    tmp.write_bytes(out)
    tmp.replace(path)
    return True, len(new_tris) // 3


def refine_water_pack(pack_dir: Path, max_edge: float = 300.0) -> tuple[int, int]:
    """Refine every ``WS01`` tile in ``pack_dir`` (or ``pack_dir/water``) in place."""
    water_dir = pack_dir / "water" if (pack_dir / "water").is_dir() else pack_dir
    files = sorted(water_dir.glob("*.water"))
    touched = 0
    for f in files:
        modified, _ = refine_ws01_tile(f, max_edge=max_edge)
        if modified:
            touched += 1
    return touched, len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refine-pack", type=Path, action="append", default=[],
                        help="conformally bisect triangles >300 m in existing water pack(s) and exit")
    parser.add_argument("--region", action="append", default=[], help="structures lock to read")
    parser.add_argument("--output", type=Path, default=None, help="new pack directory")
    parser.add_argument("--bounds", type=float, nargs=4, action="append", metavar=("W", "S", "E", "N"),
                        help="optional subset in local metres on the 8 km grid")
    parser.add_argument("--river", action="append", default=[], help="OSM name for connectivity report")
    parser.add_argument("--list-names", type=int, metavar="N",
                        help="print the N named channels with the most mapped length")
    parser.add_argument("--topology-only", action="store_true", help="report connectivity without writing mesh tiles")
    parser.add_argument("--cache", type=Path, default=CACHE / "osm")
    parser.add_argument("--scratch", type=Path, help="directory for temporary OSM node indexes")
    parser.add_argument("--coast-buffer-m", type=int, default=TILE,
                        help="coastline uncertainty margin before marking a tile inland (default: 8000)")
    parser.add_argument("--clip-to-ownership", action="store_true",
                        help="emit only tiles intersecting the regions' ownership areas")
    parser.add_argument("--owned-tiles", action="store_true",
                        help="record ownedTiles in manifest.json using the region ownership registry")
    parser.add_argument("--include-neighbours", action="store_true",
                        help="also read overlapping registry regions' pinned extracts within the build extent")
    args = parser.parse_args()
    if args.refine_pack:
        for pack in args.refine_pack:
            touched, total = refine_water_pack(pack)
            print(f"[refine-pack] {pack.name}: refined {touched}/{total} tiles (<= 300 m)", flush=True)
        return
    if not args.region or args.output is None:
        parser.error("--region and --output are required unless --refine-pack is given")
    if not 0 <= args.coast_buffer_m <= TILE:
        parser.error("--coast-buffer-m must be in [0, 8000]")
    regions = [load_theatre(name) for name in args.region]
    water_config = merge_water_configs(regions)
    if args.bounds:
        areas = []
        for w, s, e, n in args.bounds:
            if not (w < e and s < n) or any(v % TILE for v in (w, s, e, n)):
                parser.error("--bounds must be an ordered rectangle on the 8 km grid")
            areas.append(box(w, s, e, n))
        extent = union_all(areas)
    else:
        extent = union_all([box(*region.bounds_m) for region in regions])
    ownership = None
    if args.clip_to_ownership:
        ownership = union_all([ownership_geometry(region) if region.ownership == "extracts"
                               else box(*region.bounds_m) for region in regions])
        prepare(ownership)
    entries = collect_extract_entries(
        regions, extent, include_neighbours=args.include_neighbours, ownership=ownership)
    paths = []
    for name, pin in entries.items():
        path = args.cache / name
        if not path.is_file() or path.stat().st_size != pin["bytes"] or sha256_file(path) != pin["sha256"]:
            parser.error(f"missing or incorrect pinned extract: {path}")
        paths.append(path)
    args.output.mkdir(parents=True, exist_ok=False)
    if args.scratch is not None:
        args.scratch.mkdir(parents=True, exist_ok=True)
    read_extent = extent.intersection(ownership.buffer(TILE)) if ownership is not None else extent
    nodes, ways, areas, coastlines, engineered, cities = read_extracts(
        paths, read_extent.buffer(3000), args.scratch or args.output, water_config)
    # A geodetic region samples its own catalog; every other region keeps the
    # legacy Europe stack, where the 2 km overview must be the last fallback.
    dem = dem_source(regions)
    if not dem.sources:
        parser.error("no installed Europe DEM")
    print(f"Height sources: {dem.describe()}", flush=True)
    surface_sample = (
        DepressionAwareSampler(dem, coastlines, args.coast_buffer_m)
        if water_config.get("allow_depressions")
        else dem
    )
    lakes = [p for kind, p in areas if kind == "lake"]
    banks = [p for kind, p in areas if kind == "bank"]
    docks = [round_dock(p) for kind, p in areas if kind == "dock"]
    ports = [p.buffer(10) for kind, p in areas if kind == "port"]
    bars = [p for kind, p in areas if kind == "bar"]
    lakes.extend(docks)
    inject_historical_reservoirs(water_config, extent, lakes)
    chains, heights, lake_heights = build_profiles(nodes, ways, lakes, surface_sample)
    if args.list_names:
        for metres, count, name in chain_names(chains)[:args.list_names]:
            print(f"name {metres:>8} m {count:>4}  {name}")
    topology = connectivity(chains, args.river, banks)
    if args.topology_only:
        (args.output / "connectivity.json").write_text(json.dumps(topology, indent=2) + "\n")
        print(json.dumps(topology))
        return
    tiles, size = write_tiles(args.output, extent, banks, lakes, lake_heights, chains, heights,
                              surface_sample, docks=docks, engineered=[*engineered, *ports], cities=cities,
                              bars=bars, ownership=ownership)
    manifest = {
        "version": 1, "crs": CRS, "origin": [ORIGIN_EASTING, ORIGIN_NORTHING],
        "tileSize": TILE, "tiles": tiles,
        "inlandTiles": inland_tiles(tiles, coastlines, args.coast_buffer_m),
        "sources": list(entries.values()),
        "connectivity": topology,
    }
    if args.owned_tiles:
        registry_regions = []
        for region_id in load_registry():
            theatre = load_theatre(region_id)
            geom = ownership_geometry(theatre) if theatre.ownership == "extracts" else None
            registry_regions.append(
                RegionBounds(theatre.id, theatre.bounds_m, theatre.ownership, geom))
        region_ids = {region.id for region in regions}
        manifest["ownedTiles"] = [
            [x, y] for x, y in tiles
            if owner_of_point(x * TILE + TILE / 2, y * TILE + TILE / 2, registry_regions) in region_ids
        ]
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (args.output / "LICENSE-DATA.txt").write_text(
        "Contains information from OpenStreetMap, which is made available under the "
        "Open Database License (ODbL): https://opendatacommons.org/licenses/odbl/1-0/\n"
        "© OpenStreetMap contributors: https://www.openstreetmap.org/copyright\n"
        f"DEM inputs: {dem.describe()}. See the terrain packs' LICENSE-DATA.txt files.\n")
    print(f"{len(chains)} chains, {len(banks)} banks, {len(lakes)} lakes; "
          f"{len(tiles)} tiles, {size} bytes")
    cutouts = [p.intersection(extent).area for p in exposed_bars(banks, bars)]
    print(f"{len(docks)} dock polygons, {len(ports)} port areas, "
          f"{sum(area > 0 for area in cutouts)} sediment cutouts ({sum(cutouts):.0f} m²), "
          f"{sum(1 for _ in args.output.glob('*.quays'))} quay tiles")
    print(json.dumps(manifest["connectivity"]))


if __name__ == "__main__":
    main()
