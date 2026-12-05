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

BRIDGE_DATE_KEYS = ("start_date", "opening_date")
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
# Streets a post-war new town or overspill estate would not have had in 1944.
# The R04 build dropped the houses inside `new_towns`/`post_war_estates` but
# still drew the residential lane grid they sit on (r04-crawley-after.jpg);
# these are the residential-scale highway values, so the rule only ever acts on
# the ones the era rules would otherwise keep as `minor`.
POST_WAR_STREET_HIGHWAYS = ("residential", "living_street", "service",
                            "unclassified", "footway", "cycleway")


@dataclass
class Way:
    id: int
    tags: dict
    points: list          # local metres [(east, north), ...]


def parse_year(value: str | None) -> int | None:
    from build_structures import parse_year as _parse

    return _parse(value)


def bridge_date(tags: dict) -> tuple[str, str] | None:
    """The first usable opening date key/value on a bridge object."""
    for key in BRIDGE_DATE_KEYS:
        value = tags.get(key)
        if value and parse_year(value) is not None:
            return key, value
    return None


def bridge_area_ways(ways: list["Way"]) -> list[tuple[list, dict]]:
    """Closed ``man_made=bridge`` ways as ``(ring, tags)`` polygon sources.

    OSM maps most modern road and rail bridges twice: the deck ways carry
    ``bridge=yes`` (usually without ``start_date``) and a separate closed
    ``man_made=bridge`` area carries the name and often the date. The deck way
    is the one the network product needs, so the area is a metadata source, not
    a polygon to draw.
    """
    areas = []
    for way in ways:
        if way.tags.get("man_made") != "bridge":
            continue
        if len(way.points) < 4 or way.points[0] != way.points[-1]:
            continue
        areas.append((way.points, way.tags))
    return areas


def relation_bridge_tags(relations) -> dict[int, dict]:
    """Merge ``type=bridge`` relation tags onto their member way ids.

    ``relations`` yields ``(relation_id, tags, members)`` where members are
    ``(type, ref, role)`` triples. Only way members are recorded. A way in
    several relations keeps the merge of their keys; that is what
    ``inherit_bridge_dates`` reads.
    """
    merged: dict[int, dict] = {}
    for _relation_id, tags, members in relations:
        for member_type, ref, _role in members:
            if member_type == "w":
                merged.setdefault(int(ref), {}).update(tags)
    return merged


def inherit_bridge_dates(ways: list["Way"], areas, relation_tags: dict[int, dict],
                         drop_structures=()) -> int:
    """Copy a post-war date (or modern structure) from an enclosing bridge area
    or bridge relation.

    Generic bridge-deck ways routinely have no ``start_date`` of their own even
    when the bridge is modern; the date sits on the ``man_made=bridge`` area
    that surrounds them or on a ``type=bridge`` relation that lists them. This
    fills the gap *before* ``classify_way`` applies the era year, so a 1959,
    1977 or 1995 bridge is dropped by the same rule as a dated way. It never
    overwrites a date the way already carries, and it only annotates ways that
    are themselves tagged as a bridge, so an approach road inside the area is
    untouched.

    ``drop_structures`` are the era's post-war bridge technologies (a
    cable-stayed deck is the one OSM sometimes maps without any date). A deck
    without ``bridge:structure`` inherits the enclosing area's modern structure,
    which then drops it; period structures are not copied, so ordinary bridges
    keep their existing typing.

    Returns the number of ways that inherited a date or structure.
    """
    if not ways:
        return 0
    from shapely import STRtree
    from shapely.geometry import LineString, Polygon
    from shapely.validation import make_valid

    modern = set(drop_structures)
    polygons = []
    area_tags = []
    for ring, tags in areas:
        if bridge_date(tags) is None and tags.get("bridge:structure") not in modern:
            continue
        polygon = Polygon(ring)
        if not polygon.is_valid:
            polygon = make_valid(polygon)
            pieces = [piece for piece in getattr(polygon, "geoms", [])
                      if piece.geom_type == "Polygon"]
            if not pieces:
                continue
            polygon = max(pieces, key=lambda piece: piece.area)
        polygons.append(polygon)
        area_tags.append(tags)

    def modern_structure(tags: dict) -> str | None:
        structure = tags.get("bridge:structure")
        return structure if structure in modern else None

    def apply(way: "Way", tags: dict) -> bool:
        changed = False
        date = bridge_date(tags)
        if date is not None and bridge_date(way.tags) is None:
            key, value = date
            way.tags[key] = value
            changed = True
        structure = modern_structure(tags)
        if structure is not None and not way.tags.get("bridge:structure"):
            way.tags["bridge:structure"] = structure
            changed = True
        return changed

    candidates = []
    lines = []
    changed = 0
    for way in ways:
        if way.tags.get("bridge") in (None, "no"):
            continue
        relation = relation_tags.get(way.id)
        if relation is not None and apply(way, relation):
            changed += 1
            continue
        if not polygons:
            continue
        candidates.append(way)
        lines.append(LineString(way.points))

    if not candidates:
        return changed
    tree = STRtree(polygons)
    hits = tree.query(lines, predicate="intersects")
    by_way: dict[int, list[int]] = {}
    for way_index, polygon_index in zip(hits[0].tolist(), hits[1].tolist()):
        by_way.setdefault(way_index, []).append(polygon_index)
    for way_index, polygon_indices in by_way.items():
        # Prefer an area that carries a date; otherwise the smallest intersecting
        # area (the bridge's own section rather than a neighbouring junction).
        with_date = [index for index in polygon_indices
                     if bridge_date(area_tags[index]) is not None]
        chosen = (min(with_date, key=lambda index: polygons[index].area)
                  if with_date else
                  min(polygon_indices, key=lambda index: polygons[index].area))
        if apply(candidates[way_index], area_tags[chosen]):
            changed += 1
    return changed



def classify_way(tags: dict, era: dict, way_id: int | None = None) -> tuple[str | None, int, str]:
    """Return (line kind or None, flags, reason) for one OSM way.

    ``way_id`` is optional so the pure-tag unit tests keep working. It is used
    only by the opt-in ``[bridges] keep``/``drop`` lists: a bridge rebuilt on the
    same pre-war piers (Arnhem's 1948 John Frost Bridge, Nijmegen's 1936 Waal
    bridge) is still the 1944 crossing, and its modern OSM way id must survive
    the ``start_date``/structure drops; an undated post-war crossing with no
    structure tag (Luxembourg's 1966 Grand Duchess Charlotte Bridge) is dropped
    by id. Absent lists = off.
    """
    roads = era.get("roads", {})
    railways = era.get("railways", {})
    keep_bridges = era.get("bridges", {}).get("keep", ())
    drop_bridges = era.get("bridges", {}).get("drop", ())
    keep_bridge = (way_id is not None and way_id in keep_bridges
                   and tags.get("bridge") not in (None, "no"))
    # An undated post-war crossing whose OSM way carries no usable structure tag
    # is listed by id in `[bridges] drop` (the inverse of `keep`; absent = off).
    if (way_id is not None and way_id in drop_bridges and not keep_bridge
            and tags.get("bridge") not in (None, "no")):
        return None, 0, "bridge_drop"
    if tags.get("tunnel") in ("yes", "culvert", "building_passage"):
        return None, 0, "tunnel"
    year = parse_year(tags.get("start_date") or tags.get("opening_date"))
    if year is not None and year > era.get("year", 1944) and not keep_bridge:
        return None, 0, "start_date"
    # Bridge technologies with no 1944 precedent. Data-driven so a region can
    # add its own; the deck may inherit the structure from its enclosing
    # man_made=bridge area when OSM does not tag it on the way.
    structure = tags.get("bridge:structure")
    if tags.get("bridge") not in (None, "no") and not keep_bridge \
            and structure in era.get("bridges", {}).get("drop_structures", ()):
        return None, 0, f"bridge:{structure}"
    highway = tags.get("highway")
    if highway and keep_bridge:
        # A pre-war bridge that OSM maps with a modern road class: the Moerdijk
        # road bridge is now the A16 motorway, the Sint Servaasbrug is a
        # cycleway and Venice's Ponte della Libertà is a one-way trunk. Draw
        # the period crossing as a road (primary for a former motorway/trunk,
        # minor for a pedestrianised town bridge) rather than dropping it with
        # the modern-class/dual-carriageway rules.
        if (highway in roads.get("drop", []) or highway not in ROAD_KIND
                or (highway.startswith("trunk")
                    and tags.get("oneway") == "yes")):
            kind = "primary" if highway.startswith(("motorway", "trunk")) \
                else "minor"
            return kind, 0, "bridge_keep"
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


def line_midpoint(points) -> tuple[float, float]:
    """Point at half the polyline's length (not the middle vertex)."""
    total = line_length(points)
    if total <= 0.0:
        return tuple(points[0])
    half = total * 0.5
    for a, b in zip(points, points[1:]):
        segment = math.hypot(b[0] - a[0], b[1] - a[1])
        if segment >= half:
            t = half / segment
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        half -= segment
    return tuple(points[-1])


def post_war_street_reason(tags: dict, points, era: dict) -> tuple[str, str] | None:
    """Why a residential-scale street is post-war, and its zone name.

    Returns ``(reason, site_name)`` or ``None``. Mirrors
    ``build_structures._site_at``: a street is dropped when its midpoint lies
    inside a site's ``radius_m`` and outside every site's ``keep_core_m``, so
    the old high street keeps its streets while the new-town grid goes. The
    tables are opt-in, so a region without them returns ``None`` and its output
    is unchanged; a street with a pre-1945 ``start_date``/``opening_date`` is
    kept (a dated pre-war road can cross a site without being part of its
    post-war grid), and a post-war date was already dropped by
    ``classify_way``.
    """
    highway = tags.get("highway")
    if highway not in POST_WAR_STREET_HIGHWAYS:
        return None
    from build_structures import parse_year

    if parse_year(tags.get("start_date") or tags.get("opening_date")) is not None:
        return None             # dated pre-war; post-war already dropped
    drop = era.get("drop", {})
    fill = era.get("_fill") or {}
    sites = []
    for table, reason in (("new_towns", "new_town_street"),
                          ("post_war_estates", "estate_street")):
        entries = drop.get(table)
        if entries:
            sites.extend((reason, site) for site in entries.get("site", [])
                         if not (table == "post_war_estates" and fill.get("keep_estate_streets")
                                 and site.get("fill", entries.get("fill", True))))
    if not sites:
        return None
    mx, my = line_midpoint(points)
    hit = None
    for reason, site in sites:
        dx = mx - float(site["east_m"])
        dy = my - float(site["north_m"])
        distance2 = dx * dx + dy * dy
        if distance2 > float(site["radius_m"]) ** 2:
            continue
        core = float(site.get("keep_core_m", 0.0))
        if core > 0.0 and distance2 <= core * core:
            return None         # the pre-war high street/old village survives
        if hit is None:
            hit = (reason, site.get("name", ""))
    return hit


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
              cache_dir: Path | None = None, era: dict | None = None,
              *, fill: bool = False) -> list[Way]:
    """Read highway/railway ways from one extract or an ordered list of them.

    A way present in several overlapping extracts is kept once, from the first
    extract in the list; per-file iteration order is otherwise unchanged. Large
    inputs use the disk-backed node index (spec 0010 P4c); the tiled build uses
    the streaming pass instead of this list-returning reader.

    Also reads the two OSM structures that carry a bridge's date when the deck
    way does not: closed ``man_made=bridge`` areas and ``type=bridge``
    relations. The dates are copied onto the member deck ways before era
    classification (``inherit_bridge_dates``), so post-war crossings are dropped
    by the same ``start_date`` rule as a dated way.
    """
    import osmium

    from build_structures import CACHE, location_storage, project
    from structure_fill import WATERWAYS

    west, south, east, north = theatre.wgs84_bounds()
    raw = []
    bridge_area_raw = []
    relations = []
    seen = set()
    seen_relations = set()
    cache = cache_dir if cache_dir is not None else CACHE
    for pbf in pbf_paths(pbfs):
        # Fresh disk index per extract (R06 multi-PBF fix); see read_osm().
        storage, index_path = location_storage(cache, [pbf])
        try:
            keys = ("highway", "railway", "man_made", "type")
            if fill:
                keys += ("waterway",)
            processor = (osmium.FileProcessor(str(pbf))
                         .with_locations(storage=storage)
                         .with_filter(osmium.filter.EntityFilter(
                             osmium.osm.WAY | osmium.osm.RELATION))
                         .with_filter(osmium.filter.KeyFilter(*keys)))
            for obj in processor:
                if obj.is_relation():
                    if obj.tags.get("type") == "bridge" \
                            and obj.id not in seen_relations:
                        seen_relations.add(obj.id)
                        relations.append((
                            obj.id, dict(obj.tags),
                            [(member.type, member.ref, member.role)
                             for member in obj.members]))
                    continue
                tags = dict(obj.tags)
                if obj.id in seen:
                    continue
                is_bridge_area = tags.get("man_made") == "bridge"
                is_waterway = fill and tags.get("waterway") in WATERWAYS
                if "highway" not in tags and "railway" not in tags \
                        and not is_bridge_area and not is_waterway:
                    continue
                try:
                    coords = [(node.lon, node.lat) for node in obj.nodes]
                except osmium.InvalidLocationError:
                    continue
                if len(coords) < 2:
                    continue
                if not any(west <= lon <= east and south <= lat <= north
                           for lon, lat in coords):
                    continue
                seen.add(obj.id)
                if is_bridge_area and len(coords) >= 4 and coords[0] == coords[-1]:
                    bridge_area_raw.append((tags, coords))
                if "highway" in tags or "railway" in tags or is_waterway:
                    raw.append((obj.id, tags, coords))
        finally:
            if index_path is not None:
                index_path.unlink(missing_ok=True)
    lons = np.asarray([c[0] for _, _, coords in raw
                       for c in coords]
                      + [c[0] for _, coords in bridge_area_raw for c in coords])
    lats = np.asarray([c[1] for _, _, coords in raw
                       for c in coords]
                      + [c[1] for _, coords in bridge_area_raw for c in coords])
    xs, ys = project(theatre, lons, lats)
    ways, offset = [], 0
    for way_id, tags, coords in raw:
        n = len(coords)
        ways.append(Way(way_id, tags, list(zip(xs[offset:offset + n].tolist(),
                                               ys[offset:offset + n].tolist()))))
        offset += n
    areas = []
    for tags, coords in bridge_area_raw:
        n = len(coords)
        areas.append((list(zip(xs[offset:offset + n].tolist(),
                               ys[offset:offset + n].tolist())), tags))
        offset += n
    inherit_bridge_dates(ways, areas, relation_bridge_tags(relations),
                         (era or {}).get("bridges", {}).get("drop_structures", ()))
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
    street_site: str | None = None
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
    kind, flags, reason = classify_way(way.tags, era, way.id)
    if kind is None:
        return WayResult(None, reason)
    # Opt-in 1944-water / reclaimed-land rule (spec 0010 R06). A non-bridge way
    # whose midpoint is on water that did not exist in 1944 is a polder or port
    # road. Bridges across 1944 water are exempt; reclaimed-land circles are
    # post-war land, so even a bridge there is dropped. Absent tables = off.
    from build_structures import point_reclaimed_reason, point_water_reason
    mx, my = line_midpoint(way.points)
    reclaimed = point_reclaimed_reason(mx, my, era)
    if reclaimed is not None:
        return WayResult(None, reclaimed)
    if way.tags.get("bridge") in (None, "no"):
        from build_structures import water_exempt
        if not water_exempt(way.tags, era):
            water = point_water_reason(mx, my, lambda: sample_height(mx, my), era)
            if water is not None:
                return WayResult(None, water)
    street = post_war_street_reason(way.tags, way.points, era)
    if street is not None:
        return WayResult(None, street[0], street_site=street[1])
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
                  landmark_bridge_ids: set[int] | frozenset[int] = frozenset(),
                  landmark_rings=()):
    """Return ({(grid, x, y): [Line]}, stats) where grid is 'cell' or 'block'."""
    out: dict[tuple[str, int, int], list[Line]] = defaultdict(list)
    reasons = Counter()
    kinds = Counter()
    bridges = Counter()
    street_drops: Counter = Counter()
    landmark_bridges: set[int] = set()
    suppressed = set(landmark_bridge_ids)
    rings = list(landmark_rings)
    if rings:
        from shapely.geometry import Point

        for way in ways:
            if way.tags.get("bridge") in (None, "no"):
                continue
            if line_length(way.points) < MIN_BRIDGE_M:
                continue
            mx, my = line_midpoint(way.points)
            if any(ring.contains(Point(mx, my)) for ring in rings):
                suppressed.add(way.id)
    for way in ways:
        result = process_way(theatre, era, way, sample_height, suppressed)
        if result.street_site is not None:
            street_drops[result.street_site] += 1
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
    if street_drops:
        stats["street_drops"] = dict(sorted(street_drops.items()))
    return out, stats
