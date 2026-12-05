"""Opt-in, near-LOD period housing along the retained street network."""

from collections import defaultdict
import hashlib
import math

import numpy as np
from shapely import STRtree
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
        "setback_m": [2, 5], "storeys": [1, 2], "archetypes": ["house"],
        "max_cell_records": 1500, "max_cell_triangles": 24000,
        "ghsl_fraction": 0.2, "osm_ratio": 0.2, "drop_distance_m": 35,
    }
    if unknown := configured.keys() - options.keys():
        raise ValueError(f"[fill] unknown keys: {', '.join(sorted(unknown))}")
    options.update(configured)
    mode = options["mode"]
    if mode not in ("dropped", "sparse"):
        raise ValueError("[fill] mode must be 'dropped' or 'sparse'")
    for key in ("frontage_m", "depth_m", "setback_m", "storeys"):
        span = options[key]
        if not isinstance(span, list) or len(span) != 2 or any(
                type(v) not in (int, float) for v in span):
            raise ValueError(f"[fill] {key} must be a two-number array")
        lo, hi = span
        if not (0 < lo <= hi <= (3 if key == "storeys" else 50)):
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
    if mode == "dropped" and not any(rule in SITE_RULES for rule in rules):
        raise ValueError("[fill] dropped mode needs 'estates' or 'new_towns' in fill_after")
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
                active.append(circle)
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
        mapped = sum(patch.intersection(footprints.geometries[i]).area
                     for i in footprints.query(patch, predicate="intersects"))
        if mapped < options["osm_ratio"] * fraction * GHSL_PATCH_M ** 2:
            eligible.add(key)
    return eligible


def _between(bounds, fraction):
    return bounds[0] + (bounds[1] - bounds[0]) * fraction


def _key(x, y, size):
    return math.floor(x / size), math.floor(y / size)


def _network_geometry(theatre, network, ways):
    obstacles, streets = [], []
    for (grid, x, y), lines in network.items():
        size = theatre.cell_size if grid == "cell" else theatre.block_size
        for line in lines:
            shape = LineString([(ex + x * size, ny + y * size) for ex, ny in line.points])
            if line.flags & LINE_BRIDGE:
                continue
            obstacles.append(shape.buffer(line.width / 2 + 0.35))
            if line.kind in STREETS:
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
    active, excluded = _options_for_area(era, bounds)
    if not sparse and not active:
        return 0

    domains = active
    if sparse:
        if not places:
            return 0
        radii = era["ghsl"]["settlement_radius_m"]
        named = era["ghsl"].get("settlement_radius_names", {})
        xs, ys = project(theatre, np.asarray([p[1] for p in places]),
                         np.asarray([p[2] for p in places]))
        domains = []
        for (kind, _, _, name), x, y in zip(places, xs, ys):
            radius = named.get(name, radii.get(kind, 0))
            if radius > 0 and bounds.distance(Point(x, y)) <= radius:
                domains.append(Point(x, y).buffer(radius))
    domains = STRtree(domains)

    reasons = {FILL_REASONS[rule] for rule in options["fill_after"]}
    removed = STRtree([fp.polygon for fp in footprints if fp.reason in reasons])
    if not sparse and not len(removed):
        return 0
    obstacles, streets = _network_geometry(theatre, network, ways)
    obstacles.extend(excluded)
    obstacles.extend(landmark_rings)
    obstacles.extend(fp.polygon for fp in kept)
    # Discarding modern features is not permission to populate them.
    if not sparse:
        obstacles.extend(fp.polygon for fp in footprints
                         if not fp.reason.startswith("keep") and fp.reason not in reasons)
    area_rings = [[outer, *inners] for kind, outer, inners in landuse
                  if kind in EXCLUDED_AREAS or kind in era["drop"].get("landuse", ())]
    obstacles.extend(p for p in polygons_from_rings(area_rings) if p is not None)
    obstacles = STRtree(obstacles)

    size = theatre.cell_size
    seed = int.from_bytes(hashlib.sha256(theatre.id.encode()).digest()[:8], "little")
    spacing = options["frontage_m"][1] + 3
    candidates = defaultdict(list)
    reach = options["depth_m"][1] + options["setback_m"][1] + 8
    street_bounds = bounds.buffer(reach)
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
                key = _key(x, y, size)
                if tile is not None and grid_tile("cell", *key, theatre) != tile:
                    continue
                ox, oy = key[0] * size, key[1] * size
                if output_reserved(theatre, ox, oy, regions):
                    continue
                length, breadth, angle = ((front, depth, yaw) if front >= depth
                                          else (depth, front, yaw + math.pi / 2))
                plot = Box(x, y, length, breadth, angle)
                polygon = box_polygon(plot)
                # Keep plots separated across independently processed cells;
                # clearance also absorbs codec rounding of dimensions and yaw.
                guard = polygon.buffer(0.2)
                if any(_key(px, py, size) != key
                       for px, py in zip(guard.bounds[::2], guard.bounds[1::2])):
                    continue
                if not bounds.covers(guard) or not len(domains.query(guard, predicate="within")):
                    continue
                if len(obstacles.query(guard, predicate="intersects")):
                    continue
                if not sparse and not len(removed.query(
                        polygon, predicate="dwithin", distance=options["drop_distance_m"])):
                    continue
                if theatre.ownership == "extracts" and not all(
                        owns_point(theatre, px, py, regions)
                        for px, py in [(x, y), *polygon.exterior.coords[:-1]]):
                    continue
                candidates[key].append((slot, plot, polygon, guard, _key(x, y, GHSL_PATCH_M)))

    if sparse and candidates:
        patches = {candidate[4] for group in candidates.values() for candidate in group}
        eligible = _patches(theatre, patches, STRtree([fp.polygon for fp in footprints]),
                            ghsl_files, options)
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
        for slot, plot, polygon, guard, patch in sorted(plots, key=lambda item: (
                item[0], item[1].cx, item[1].cy, item[1].yaw)):
            if room == 0 or triangle_room < MIN_KIT_TRIANGLES:
                break
            if sparse and patch not in eligible:
                continue
            if len(rendered.query(guard, predicate="intersects")):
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
            room -= 1
            triangle_room -= cost
            total += 1
        if not cell.records and not cell.meshes:
            del cells[key]
    return total
