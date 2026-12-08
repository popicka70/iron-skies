"""Opt-in, near-LOD period housing along the retained street network."""

from collections import defaultdict
import hashlib
import math

import numpy as np
from shapely import STRtree
from shapely import normalize, polygonize, union_all
from shapely.geometry import LineString, Point, box

from structures_common import (ARCHETYPE_ID, FLAG_DESTRUCTIBLE, FLAG_PROCEDURAL,
                               LINE_BRIDGE, LINE_KIND_ID, ROOF_ID, Record)


SITE_RULES = {"estates": ("post_war_estates", "estate"),
              "new_towns": ("new_towns", "new_town")}
FILL_REASONS = {"levels": "levels", "start_date": "start_date",
                **{key: reason for key, (_, reason) in SITE_RULES.items()}}
EXCLUDED_AREAS = frozenset({
    "water", "wetland", "reservoir", "basin", "park", "recreation_ground",
    "village_green", "garden", "nature_reserve", "pitch", "sports_centre",
    "golf_course", "cemetery", "forest", "military", "railway", "industrial",
    "retail", "commercial", "port", "harbour", "quarry", "brownfield",
    "construction", "aerodrome", "grass", "allotments", "farmland", "orchard",
})
AREA_KEYS = ("landuse", "natural", "leisure", "water", "waterway", "aeroway")
MODERN_COMMERCIAL = frozenset({"retail", "commercial"})
WATERWAYS = frozenset({"river", "stream", "canal", "drain", "ditch", "tidal_channel"})
STREETS = frozenset(LINE_KIND_ID[kind] for kind in ("minor", "tertiary", "secondary"))
# StructureKit.cs triangle counts, including the eight wall triangles.
KIT_TRIANGLES = {ROOF_ID[name]: count for name, count in {
    "flat": 10, "gable": 14, "hip": 14, "half_hip": 14, "mansard": 22,
    "pyramid": 12, "spire": 12, "sawtooth": 32, "shed": 14, "barrel": 40,
}.items()}
MIN_KIT_TRIANGLES = min(KIT_TRIANGLES.values())
GHSL_PATCH_M = 100


def excluded_area(tags):
    if tags.get("natural") == "water" or tags.get("water"):
        return "water"
    if tags.get("waterway") == "riverbank":
        return "water"
    if tags.get("landuse") == "meadow" or tags.get("natural") == "wood":
        return "forest"
    return next((tags[key] for key in AREA_KEYS if tags.get(key) in EXCLUDED_AREAS), None)


def settings(era, region):
    configured = region.get("fill", era.get("fill"))
    if configured is None:
        return None
    if not isinstance(configured, dict):
        raise ValueError("[fill] must be a table")
    options = {
        "mode": None, "fill_after": [], "frontage_m": [8, 14], "depth_m": [10, 16],
        "setback_m": [2, 5], "plot_gap_m": [1, 3], "storeys": [1, 2],
        "archetypes": ["house"],
        "max_cell_records": 1500, "max_cell_triangles": 24000,
        "ghsl_fraction": 0.2, "osm_ratio": 0.2, "drop_distance_m": 35,
        "block_coverage": None, "landuse_sites": [], "keep_estate_streets": False,
    }
    if unknown := configured.keys() - options.keys():
        raise ValueError(f"[fill] unknown keys: {', '.join(sorted(unknown))}")
    options.update(configured)
    mode = options["mode"]
    if mode not in ("dropped", "sparse"):
        raise ValueError("[fill] mode must be 'dropped' or 'sparse'")
    for key in ("frontage_m", "depth_m", "setback_m", "plot_gap_m", "storeys"):
        span = options[key]
        if not isinstance(span, list) or len(span) != 2 or any(
                type(v) not in (int, float) for v in span):
            raise ValueError(f"[fill] {key} must be a two-number array")
        lo, hi = span
        if key == "plot_gap_m":
            if not (0 <= lo <= hi <= 20):
                raise ValueError("[fill] invalid plot_gap_m range")
        elif not (0 < lo <= hi <= (3 if key == "storeys" else 50)):
            raise ValueError(f"[fill] invalid {key} range")
        if key == "storeys" and any(type(v) is not int for v in (lo, hi)):
            raise ValueError("[fill] storeys must be integers")
        if key in ("frontage_m", "depth_m") and lo < 4:
            raise ValueError(f"[fill] {key} must be at least 4 m")
    mix = options["archetypes"]
    if (not isinstance(mix, list) or not mix
            or any(name not in ("house", "townhouse", "farmhouse") for name in mix)):
        raise ValueError("[fill] archetypes must be a nonempty list of period housing types")
    rules = options["fill_after"]
    if (not isinstance(rules, list) or any(
            not isinstance(rule, str) or rule not in FILL_REASONS for rule in rules)):
        raise ValueError("[fill] unknown fill_after drop rule")
    sites = options["landuse_sites"]
    if not isinstance(sites, list) or any(
            not isinstance(site, dict)
            or not {"name", "lat", "lon", "radius_m"} <= set(site)
            or not set(site) <= {"name", "lat", "lon", "radius_m", "block_coverage"}
            or not isinstance(site["name"], str)
            or any(type(site[key]) not in (float, int) or not lo < site[key] < hi
                   for key, lo, hi in (("lat", -90, 90), ("lon", -180, 180),
                                       ("radius_m", 0, 2000)))
            or ("block_coverage" in site and (
                type(site["block_coverage"]) not in (float, int)
                or not 0 < site["block_coverage"] <= 0.75))
            for site in sites):
        raise ValueError("[fill] invalid landuse_sites: expected named geographic circles")
    if mode == "dropped" and not sites and not any(rule in SITE_RULES for rule in rules):
        raise ValueError("[fill] dropped mode needs estate, new-town or land-use sites")
    if mode == "sparse" and sites:
        raise ValueError("[fill] landuse_sites is for dropped mode only")
    if type(options["keep_estate_streets"]) is not bool or (
            options["keep_estate_streets"] and (mode != "dropped" or "estates" not in rules)):
        raise ValueError("[fill] keep_estate_streets requires dropped mode with estates")
    if mode == "sparse" and rules:
        raise ValueError("[fill] fill_after is for dropped mode only")
    for key, limit in (("max_cell_records", 12_000), ("max_cell_triangles", 180_000)):
        if type(options[key]) is not int or not 0 < options[key] <= limit:
            raise ValueError(f"[fill] {key} must be an integer in [1, {limit}]")
    for key in ("ghsl_fraction", "osm_ratio"):
        if not 0 < options[key] <= 1:
            raise ValueError(f"[fill] {key} must be in (0, 1]")
    if not 0 < options["drop_distance_m"] <= 100:
        raise ValueError("[fill] drop_distance_m must be in (0, 100]")
    if mode == "sparse" and era["ghsl"].get("epoch", 1975) != 1975:
        raise ValueError("[fill] sparse mode requires GHSL epoch 1975")
    coverage = options["block_coverage"]
    if coverage is not None and (mode != "dropped" or type(coverage) not in (int, float)
                                 or not 0 < coverage <= 0.75):
        raise ValueError("[fill] block_coverage must be in (0, 0.75] for dropped mode")
    return options


def _options_for_area(era, bounds):
    options = era["_fill"]
    active, excluded = [], []
    for rule, (table, _) in SITE_RULES.items():
        spec = era["drop"].get(table, {})
        enabled = rule in options["fill_after"]
        for site in spec.get("site", ()):
            centre = Point(site["east_m"], site["north_m"])
            radius = site["radius_m"]
            if bounds.distance(centre) > radius:
                continue
            # Shrink inclusion and expand exclusion by using opposite
            # approximations of the true circle boundary.
            circle = centre.buffer(radius, quad_segs=32)
            if enabled and site.get("fill", spec.get("fill", True)):
                site_cov = site.get("block_coverage")
                if site_cov is not None and (
                        type(site_cov) not in (float, int) or not 0 < site_cov <= 0.75):
                    raise ValueError("[fill] site block_coverage must be in (0, 0.75]")
                active.append((circle, site_cov))
                if core := site.get("keep_core_m", 0):
                    excluded.append(centre.buffer(core + 0.1, quad_segs=32))
            else:
                excluded.append(circle.buffer(radius * 0.001))
    for table in ("post_war_airports", "reclaimed_land", "post_war_heritage"):
        spec = era["drop"].get(table, {})
        for site in spec.get("site", ()):
            centre = Point(site["east_m"], site["north_m"])
            radius = site["radius_m"]
            if bounds.distance(centre) <= radius:
                excluded.append(centre.buffer(radius * 1.001, quad_segs=32))
    return active, excluded


def _patches(theatre, centres, footprints, ghsl_files, options):
    from build_structures import ghsl_fraction

    keys = sorted(centres)
    xs = [x * GHSL_PATCH_M + GHSL_PATCH_M / 2 for x, _ in keys]
    ys = [y * GHSL_PATCH_M + GHSL_PATCH_M / 2 for _, y in keys]
    fractions = ghsl_fraction(theatre, ghsl_files, xs, ys, pixel_only=True)
    eligible = set()
    for key, x, y, fraction in zip(keys, xs, ys, fractions):
        if fraction <= options["ghsl_fraction"]:
            continue
        half = GHSL_PATCH_M / 2
        patch = box(x - half, y - half, x + half, y + half)
        mapped = _covered_area(footprints, patch)
        if mapped < options["osm_ratio"] * fraction * GHSL_PATCH_M ** 2:
            eligible.add(key)
    return eligible


def _covered_area(footprints, area):
    hits = footprints.query(area, predicate="intersects")
    return union_all(footprints.geometries[hits]).intersection(area).area


def _between(bounds, fraction):
    return bounds[0] + (bounds[1] - bounds[0]) * fraction


def _key(x, y, size):
    return math.floor(x / size), math.floor(y / size)


def _network_geometry(theatre, network, ways, *, blocks=False):
    obstacles, streets = [], []
    for (grid, x, y), lines in network.items():
        size = theatre.cell_size if grid == "cell" else theatre.block_size
        for line in lines:
            shape = LineString([(ex + x * size, ny + y * size) for ex, ny in line.points])
            if line.flags & LINE_BRIDGE:
                continue
            obstacles.append(shape.buffer(line.width / 2 + 0.35))
            if line.kind in STREETS or (blocks and line.kind == LINE_KIND_ID["primary"]):
                streets.append((shape, line.width))
    for way in ways:
        tags = way.tags
        if tags.get("tunnel") not in (None, "no") or tags.get("bridge") not in (None, "no"):
            continue
        waterway = tags.get("waterway")
        if waterway in WATERWAYS or tags.get("railway") not in (None, "no"):
            radius = 12 if waterway in ("river", "canal") else 5
            obstacles.append(LineString(way.points).buffer(radius))
    return obstacles, streets


def _street_blocks(streets, domains):
    nearby = [line for line, _ in streets
              if len(domains.query(line, predicate="dwithin", distance=200))]
    if not nearby:
        return []
    noded = union_all(nearby, grid_size=0.25)
    lines = list(noded.geoms) if noded.geom_type == "MultiLineString" else [noded]
    return sorted((normalize(p) for p in polygonize(lines).geoms
                   if 350 <= p.area <= 40_000 and len(domains.query(p, predicate="intersects"))),
                  key=lambda p: p.wkb)


def _block_plots(block, streets, street_tree, options, seed):
    from build_structures import mix64, unit

    edge = block.simplify(0.35).exterior
    for a, b in zip(edge.coords, list(edge.coords)[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < options["frontage_m"][0]:
            continue
        dx, dy = dx / length, dy / length
        mid = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        indices = street_tree.query(mid, predicate="dwithin", distance=0.5)
        if not len(indices):
            continue
        half_road = max(streets[i][1] for i in indices) / 2
        nx, ny = (dy, -dx) if not edge.is_ccw else (-dy, dx)
        edge_seed = mix64(seed ^ 0xB10C)
        for coordinate in (*a, *b):
            edge_seed = mix64(edge_seed ^ round(coordinate * 4))
        # Reserve space at corners for the intersecting frontage.
        dense = options["block_coverage"] is not None
        if dense:
            corner_a = max(
                (streets[i][1] for i in street_tree.query(Point(a), predicate="dwithin", distance=1.0)),
                default=half_road * 2) / 2 + 0.75
            corner_b = max(
                (streets[i][1] for i in street_tree.query(Point(b), predicate="dwithin", distance=1.0)),
                default=half_road * 2) / 2 + 0.75
        else:
            corner_a = corner_b = half_road + 1.0
        row_step = (options["depth_m"][0] + options["depth_m"][1]) / 2 + 1.5
        min_front = max(4.0, options["frontage_m"][0] * 0.6) if dense else options["frontage_m"][0]
        for row in range(2):
            offset_along = corner_a + row * 4
            i = 0
            while offset_along + min_front <= length - corner_b:
                slot = mix64(edge_seed ^ mix64(2 * i + row))
                front = min(_between(options["frontage_m"], unit(slot, 1)),
                            length - corner_b - offset_along)
                depth = _between(options["depth_m"], unit(slot, 2))
                setback = _between(options["setback_m"], unit(slot, 3))
                inset = half_road + setback + depth / 2 + row * row_step
                along = offset_along + front / 2
                yield (slot, a[0] + along * dx + inset * nx, a[1] + along * dy + inset * ny,
                       front, depth, math.atan2(dy, dx), 0 if row == 0 else 1)
                gap = _between(options["plot_gap_m"], unit(slot, 8))
                offset_along += front + gap
                i += 1


def _courtyard_plots(block, options, seed):
    from build_structures import mix64, unit

    # A single staggered lattice in the block's dominant orientation can fill
    # short gaps the rear rows miss in angled or irregular blocks.
    rectangle = block.minimum_rotated_rectangle
    ring = list(rectangle.exterior.coords)
    a, b = max(zip(ring, ring[1:]), key=lambda edge: math.dist(*edge))
    length = math.dist(a, b)
    dx, dy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    width = rectangle.area / length
    dense = options["block_coverage"] is not None
    min_width = 16 if dense else 20
    if width < min_width:
        return
    nx, ny = -dy, dx
    centre = block.centroid
    if (centre.x - a[0]) * nx + (centre.y - a[1]) * ny < 0:
        nx, ny = -nx, -ny
    block_seed = mix64(seed ^ 0xC047)
    for coordinate in (*a, *b):
        block_seed = mix64(block_seed ^ round(coordinate * 4))
    boundary = block.boundary
    yaw = math.atan2(dy, dx)
    step = 7 if dense else 8
    margin = 7 if dense else 10
    for j, across in enumerate(range(margin, int(width) - margin + 1, step)):
        for i, along in enumerate(range(margin + (step // 2) * (j % 2),
                                        int(length) - margin + 1, step)):
            x = a[0] + along * dx + across * nx
            y = a[1] + along * dy + across * ny
            point = Point(x, y)
            if not block.contains(point):
                continue
            edge_dist = boundary.distance(point)
            if edge_dist < margin:
                continue
            slot = mix64(mix64(block_seed ^ i) ^ j)
            front = _between(options["frontage_m"], unit(slot, 1))
            depth = _between(options["depth_m"], unit(slot, 2))
            ring_tier = 2 if edge_dist < 18 else 3
            yield (slot, x, y, front, depth, yaw, ring_tier)
            if dense and (front > 10 or depth > 10):
                yield (slot ^ 0x5555, x, y, min(front, 9.0), min(depth, 9.0), yaw, ring_tier + 2)


def add_fill(theatre, era, cells, footprints, kept, landuse, places, network,
             ways, landmark_rings, ghsl_files, sample_height, defaults, roof_tags,
             regions, *, tile=None):
    from build_structures import (Box, Footprint, VARIANTS, WATER_MASK_PATH, box_polygon,
                                  grid_tile, heights_and_roof, mix64, output_reserved,
                                  owns_point, polygons_from_rings, project,
                                  tile_bounds, unit, water_mask)

    options = era["_fill"]
    sparse = options["mode"] == "sparse"
    bounds = box(*theatre.local_bounds())
    if tile is not None:
        bounds = bounds.intersection(box(*tile_bounds(tile)))
    active_pairs, excluded = _options_for_area(era, bounds)
    historic_pairs = []
    for site in options["landuse_sites"]:
        xs, ys = project(theatre, np.array([site["lon"]]), np.array([site["lat"]]))
        centre = Point(xs[0], ys[0])
        if bounds.distance(centre) <= site["radius_m"]:
            historic_pairs.append((centre.buffer(site["radius_m"], quad_segs=32),
                                   site.get("block_coverage")))
    if not sparse and not active_pairs and not historic_pairs:
        return 0

    domain_pairs = active_pairs + historic_pairs
    historic = [circle for circle, _ in historic_pairs]
    if sparse:
        if not places:
            return 0
        radii = era["ghsl"]["settlement_radius_m"]
        named = era["ghsl"].get("settlement_radius_names", {})
        xs, ys = project(theatre, np.asarray([p[1] for p in places]),
                         np.asarray([p[2] for p in places]))
        domain_pairs = []
        for (kind, _, _, name), x, y in zip(places, xs, ys):
            radius = named.get(name, radii.get(kind, 0))
            if radius > 0 and bounds.distance(Point(x, y)) <= radius:
                domain_pairs.append((Point(x, y).buffer(radius), None))
    domains = STRtree([circle for circle, _ in domain_pairs])
    historic_tree = STRtree(historic)

    reasons = {FILL_REASONS[rule] for rule in options["fill_after"]}
    removed = STRtree([fp.polygon for fp in footprints if fp.reason in reasons])
    commercial_drops = STRtree([fp.polygon for fp in footprints
                                if historic and fp.reason == "landuse"
                                and not MODERN_COMMERCIAL.isdisjoint(fp.landuse_kinds)])
    if not sparse and not len(removed) and not len(commercial_drops):
        return 0
    coverage = options["block_coverage"]
    obstacles, streets = _network_geometry(theatre, network, ways, blocks=coverage is not None)
    obstacles.extend(excluded)
    obstacles.extend(landmark_rings)
    obstacles.extend(fp.polygon for fp in kept)
    kept_footprints = STRtree([fp.polygon for fp in kept]) if coverage is not None else None
    # Discarding modern features is not permission to populate them.
    if not sparse:
        obstacles.extend(fp.polygon for fp in footprints
                         if not fp.reason.startswith("keep") and fp.reason not in reasons
                         and not (historic and fp.reason == "landuse"
                                  and not MODERN_COMMERCIAL.isdisjoint(fp.landuse_kinds)))
    commercial_rings = [[outer, *inners] for kind, outer, inners in landuse
                        if historic and kind in MODERN_COMMERCIAL]
    commercial = STRtree([p for p in polygons_from_rings(commercial_rings) if p is not None])
    area_rings = [[outer, *inners] for kind, outer, inners in landuse
                  if (kind in EXCLUDED_AREAS or kind in era["drop"].get("landuse", ()))
                  and not (historic and kind in MODERN_COMMERCIAL)]
    obstacles.extend(p for p in polygons_from_rings(area_rings) if p is not None)
    obstacles = STRtree(obstacles)

    size = theatre.cell_size
    seed = int.from_bytes(hashlib.sha256(theatre.id.encode()).digest()[:8], "little")
    spacing = options["frontage_m"][1] + 3
    candidates = defaultdict(list)
    reach = options["depth_m"][1] + options["setback_m"][1] + 8
    street_bounds = bounds.buffer(reach)
    blocks = _street_blocks(streets, domains) if coverage is not None else []
    block_tree = STRtree(blocks)

    def candidate(slot, x, y, front, depth, yaw, *, block=None, row=0):
        key = _key(x, y, size)
        if tile is not None and grid_tile("cell", *key, theatre) != tile:
            return
        if output_reserved(theatre, key[0] * size, key[1] * size, regions):
            return
        length, breadth, angle = ((front, depth, yaw) if front >= depth
                                  else (depth, front, yaw + math.pi / 2))
        plot = Box(x, y, length, breadth, angle)
        polygon = box_polygon(plot)
        # Match across build tiles and absorb codec rounding.
        guard = polygon.buffer(0.2)
        if any(_key(px, py, size) != key
               for px, py in zip(guard.bounds[::2], guard.bounds[1::2])):
            return
        if not bounds.covers(guard) or not len(domains.query(guard, predicate="within")):
            return
        if block is None:
            hits = block_tree.query(Point(x, y), predicate="within")
            if len(hits):
                block, row = int(hits[0]), 6
        if block is not None and not blocks[block].covers(guard):
            return
        if len(obstacles.query(guard, predicate="intersects")):
            return
        if not sparse:
            props = {"predicate": "dwithin", "distance": options["drop_distance_m"]}
            historic_plot = len(historic_tree.query(guard, predicate="within"))
            if not historic_plot and len(commercial.query(guard, predicate="intersects")):
                return
            if not (len(domains.query(guard, predicate="within"))
                    and len(removed.query(polygon, **props))) and not (
                        historic_plot and len(commercial_drops.query(polygon, **props))):
                return
        if theatre.ownership == "extracts" and not all(
                owns_point(theatre, px, py, regions)
                for px, py in [(x, y), *polygon.exterior.coords[:-1]]):
            return
        tier = 0 if (coverage is None or block is not None) else 1
        candidates[key].append((tier, row, slot, plot, polygon, guard,
                                _key(x, y, GHSL_PATCH_M), block))

    if blocks:
        street_tree = STRtree([line for line, _ in streets])
        for index, block in enumerate(blocks):
            for slot, x, y, front, depth, yaw, row in _block_plots(block, streets, street_tree,
                                                                  options, seed):
                candidate(slot, x, y, front, depth, yaw, block=index, row=row)
            for slot, x, y, front, depth, yaw, crow in _courtyard_plots(block, options, seed):
                candidate(slot, x, y, front, depth, yaw, block=index, row=crow)

    for street, width in streets:
        if not street_bounds.intersects(street) or not len(
                domains.query(street, predicate="dwithin", distance=reach)):
            continue
        for side, phase in ((1, 0.5), (-1, 0.85)):
            for i in range(math.ceil(street.length / spacing)):
                distance = (i + phase) * spacing
                if distance + spacing / 4 >= street.length:
                    break
                a = street.interpolate(distance - spacing / 4)
                b = street.interpolate(distance + spacing / 4)
                if a.equals(b):
                    continue
                yaw = math.atan2(b.y - a.y, b.x - a.x)
                x, y = street.interpolate(distance).coords[0]
                # Seed from the frontage cell as well as the stable geometric slot.
                cx, cy = _key(x, y, size)
                slot = mix64(seed ^ mix64(cx) ^ (mix64(cy) << 1)
                             ^ mix64(round(x * 100)) ^ (mix64(round(y * 100)) << 1)
                             ^ mix64(side))
                front = _between(options["frontage_m"], unit(slot, 1))
                depth = _between(options["depth_m"], unit(slot, 2))
                setback = _between(options["setback_m"], unit(slot, 3))
                offset = side * (width / 2 + setback + depth / 2)
                x -= math.sin(yaw) * offset
                y += math.cos(yaw) * offset
                candidate(slot, x, y, front, depth, yaw)

    if sparse and candidates:
        patches = {item[6] for group in candidates.values() for item in group}
        eligible = _patches(theatre, patches, STRtree([fp.polygon for fp in footprints]),
                            ghsl_files, options)
    block_targets = {}
    if coverage is not None and blocks:
        for index, blk in enumerate(blocks):
            pt = blk.representative_point()
            target = coverage
            for idx in domains.query(pt, predicate="within"):
                if domain_pairs[idx][1] is not None:
                    target = float(domain_pairs[idx][1])
                    break
            block_targets[index] = target
    mask = water_mask.load(WATER_MASK_PATH) if candidates else None
    fallback = era["drop"].get("water_1944", {}).get("fallback_height_m", 0.5)
    total = 0
    for key, plots in sorted(candidates.items()):
        cell = cells[key]
        # Existing prisms cost two caps and two wall triangles per edge.
        triangles = sum(KIT_TRIANGLES[record.roof] for record in cell.records) + sum(
            2 * (len(mesh.triangles) + sum(len(ring) for ring in mesh.rings))
            for mesh in cell.meshes)
        room = options["max_cell_records"] - len(cell.records)
        triangle_room = options["max_cell_triangles"] - triangles
        if room <= 0 or triangle_room < MIN_KIT_TRIANGLES:
            if not cell.records and not cell.meshes:
                del cells[key]
            continue
        occupied = defaultdict(list)
        ox, oy = key[0] * size, key[1] * size
        rendered = STRtree([box_polygon(Box(
            record.east + ox, record.north + oy, record.length, record.width, record.yaw))
            for record in cell.records])
        built_area = {}
        for tier, row, slot, plot, polygon, guard, patch, block in sorted(plots, key=lambda item: (
                item[0], item[1], item[2], item[3].cx, item[3].cy, item[3].yaw)):
            if room == 0 or triangle_room < MIN_KIT_TRIANGLES:
                break
            if sparse and patch not in eligible:
                continue
            if len(rendered.query(guard, predicate="intersects")):
                continue
            if block is not None and block not in built_area:
                piece = blocks[block].intersection(box(ox, oy, ox + size, oy + size))
                built_area[block] = (block_targets[block] * piece.area
                                     - _covered_area(kept_footprints, piece))
            if block is not None and built_area[block] < polygon.area / 2:
                continue
            x, y = plot.cx, plot.cy
            w, s, e, n = guard.bounds
            pad = 25
            bins = [(ix, iy) for ix in range(math.floor(w / pad), math.floor(e / pad) + 1)
                    for iy in range(math.floor(s / pad), math.floor(n / pad) + 1)]
            if any(guard.intersects(other) for k in bins for other in occupied[k]):
                continue
            elevation = sample_height(x, y)
            heights = [(x, y, elevation)] + [(px, py, sample_height(px, py))
                                             for px, py in polygon.exterior.coords[:-1]]
            if any(mask.is_water(px, py, h, fallback) if mask is not None else h <= fallback
                   for px, py, h in heights):
                continue
            mix = options["archetypes"]
            archetype = mix[int(unit(slot, 4) * len(mix))]
            lo, hi = options["storeys"]
            storeys = lo + int(unit(slot, 5) * (hi - lo + 1))
            record_id = (1 << 63) | (slot >> 1)
            fp = Footprint(record_id, {"building:levels": str(storeys)}, polygon)
            eave, roof, pitch = heights_and_roof(fp, archetype, plot, defaults, roof_tags)
            roof_id = ROOF_ID[roof]
            cost = KIT_TRIANGLES[roof_id]
            if cost > triangle_room:
                continue
            cell.records.append(Record(
                record_id, x - ox, y - oy, elevation, plot.yaw, plot.length, plot.width,
                eave, roof_id, pitch, ARCHETYPE_ID[archetype],
                int(unit(slot, 7) * VARIANTS), FLAG_PROCEDURAL | FLAG_DESTRUCTIBLE))
            for k in bins:
                occupied[k].append(guard)
            if block is not None:
                built_area[block] -= polygon.area
            room -= 1
            triangle_room -= cost
            total += 1
        if not cell.records and not cell.meshes:
            del cells[key]
    return total
