"""Generate the mini.osm-style fixtures for the structures golden test (spec 0010 P6/P3).

``mini.osm`` is a tiny, self-contained OSM XML file: one village, ~30 houses, a
church, a castle, a farmstead, every drop rule, a multipolygon building with two
outer rings, and the road/rail/bridge cases the pipeline knows about.
``mini_a.osm`` and ``mini_b.osm`` are two overlapping extracts of the same data:
each is complete for the objects it contains, and together they duplicate at
least five buildings, every road/rail way and the village node (spec 0010 P3).
It is read by ``tests/python/test_structures_fixture.py`` through the *real*
builder, so no network, PBF download, GHSL tile or terrain file is needed.

Geometry is authored in local game metres (east, north from the shared UTM 30N
origin) and projected to lat/lon here. The committed files are what the test
reads; rerun this script only when the fixture itself must change:

    python3 tests/data/structures/make_mini_osm.py

Everything fits inside the ±8,000 m fixture region bounds
(``bounds_m=(-8000, -8000, 8000, 8000)``) and within a few hundred metres of the
shared origin (49.2200° N, −0.3700° E), i.e. well under 1.5 km.

Data: © OpenStreetMap contributors (ODbL 1.0) — hand-authored, not a real place.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

ORIGIN_E = 691506.364
ORIGIN_N = 5455241.9
CRS = "EPSG:32630"


def project(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Local metres -> (lon, lat), rounded to 1e-7° (about 1 cm)."""
    from rasterio.warp import transform

    xs = [ORIGIN_E + e for e, _ in points]
    ys = [ORIGIN_N + n for _, n in points]
    lons, lats = transform(CRS, "EPSG:4326", xs, ys)
    return [(round(lon, 7), round(lat, 7)) for lon, lat in zip(lons, lats)]


def rect(cx: float, cy: float, length: float, width: float,
         yaw_deg: float = 0.0) -> list[tuple[float, float]]:
    c, s = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    hl, hw = length / 2, width / 2
    corners = []
    for dl, dw in ((-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)):
        corners.append((cx + dl * c - dw * s, cy + dl * s + dw * c))
    return corners


class Fixture:
    """Collects OSM elements and writes them as OSM XML."""

    def __init__(self) -> None:
        self.nodes: list[tuple[int, float, float, dict]] = []
        self.ways: list[tuple[int, list[int], dict]] = []
        self.relations: list[tuple[int, list[list[int]], dict]] = []
        self.next_node = 1000
        self.next_way = 2000
        self.next_relation = 3000

    def node(self, lon: float, lat: float, tags: dict | None = None) -> int:
        node_id = self.next_node
        self.next_node += 1
        self.nodes.append((node_id, lon, lat, tags or {}))
        return node_id

    def _nodes_for(self, points) -> list[int]:
        return [self.node(lon, lat) for lon, lat in project(points)]

    def way(self, points, tags: dict) -> int:
        way_id = self.next_way
        self.next_way += 1
        self.ways.append((way_id, self._nodes_for(points), dict(tags)))
        return way_id

    def ring(self, points, tags: dict) -> int:
        """Closed way (last node repeats the first)."""
        way_id = self.next_way
        self.next_way += 1
        refs = self._nodes_for(points)
        self.ways.append((way_id, refs + [refs[0]], dict(tags)))
        return way_id

    def multipolygon(self, rings, tags: dict) -> int:
        """One relation whose outer members are separate closed ways."""
        relation_id = self.next_relation
        self.next_relation += 1
        self.relations.append((relation_id, [self.ring(r, {}) for r in rings], dict(tags)))
        return relation_id

    def xml(self, way_ids: set[int] | None = None,
            relation_ids: set[int] | None = None) -> str:
        """Serialise the fixture, optionally only the selected ways/relations.

        Nodes are kept when they are tagged (the village place node) or used by a
        selected way, so a subset stays complete for every object it contains.
        Element order is the full fixture's order in every subset.
        """
        ways = [w for w in self.ways if way_ids is None or w[0] in way_ids]
        relations = [r for r in self.relations
                     if relation_ids is None or r[0] in relation_ids]
        needed = {ref for _, refs, _ in ways for ref in refs}
        nodes = [n for n in self.nodes
                 if way_ids is None or n[0] in needed or n[3]]
        lats = [node[2] for node in nodes]
        lons = [node[1] for node in nodes]
        lines = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<osm version="0.6" generator="iron-skies make_mini_osm.py">',
            f'  <bounds minlat="{min(lats):.7f}" minlon="{min(lons):.7f}" '
            f'maxlat="{max(lats):.7f}" maxlon="{max(lons):.7f}"/>',
        ]
        for node_id, lon, lat, tags in nodes:
            tag_xml = "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items())
            lines.append(f'  <node id="{node_id}" lat="{lat}" lon="{lon}" '
                         f'version="1">{tag_xml}</node>')
        for way_id, refs, tags in ways:
            tag_xml = "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items())
            nd = "".join(f'<nd ref="{ref}"/>' for ref in refs)
            lines.append(f'  <way id="{way_id}" version="1">{nd}{tag_xml}</way>')
        for relation_id, members, tags in relations:
            tag_xml = "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items())
            mem = "".join(f'<member type="way" ref="{ref}" role="outer"/>'
                          for ref in members)
            lines.append(f'  <relation id="{relation_id}" version="1">{mem}{tag_xml}</relation>')
        lines.append("</osm>")
        return "\n".join(lines) + "\n"


# Narrow L-shaped footprint (two 40 x 8 m arms) whose centroid lies in the
# notch. Shared with the test so the asserted area cannot drift from the
# fixture. Local metres (east, north).
NOTCH_L_POINTS = [(300.0, 250.0), (340.0, 250.0), (340.0, 258.0),
                  (308.0, 258.0), (308.0, 290.0), (300.0, 290.0)]

# Castle way and plan. Way ids are assigned in creation order, so this is the
# id the *committed* mini.osm carries for the historic=castle way below.
# tests/data/structures/landmarks.toml references it; test_structures_fixture.py
# asserts the resolved ring against these local-metre corners.
CASTLE_WAY_ID = 2031
CASTLE_CENTRE = (760.0, 300.0)
CASTLE_SIZE_M = (40.0, 30.0)

# Two plain village houses under the manual landmark church in
# tests/data/structures/landmarks.toml (spec 0009 step 13a). They are appended
# last so existing node and way ids do not shift. The 30 x 12 m east-west church
# plan centred at MANUAL_CHURCH_CENTRE covers both house centroids, so both
# generic records are suppressed (reason "landmark").
MANUAL_CHURCH_CENTRE = (198.5, 401.0)
MANUAL_CHURCH_HOUSES = ((192.0, 400.0), (205.0, 402.0))

# Footprint whose original centroid is just west of x = 0 and whose
# simplify(0.3) centroid is just east (spec 0010 P4a follow-up). The 0.29 m
# zig-zag is below the simplify tolerance, so the simplified centroid crosses
# the x = 0 64 km tile / 2 km cell / 8 km block edge. Ownership must follow
# that cell key; the test asserts the split and the chosen tile.
TILE_EDGE_ZIGZAG_POINTS = [
    (-4.975, 400.0), (5.025, 400.0), (5.025, 405.0), (-4.975, 405.0),
    (-4.975, 404.375), (-5.265, 402.5), (-4.975, 400.625),
]


def build_fixture() -> Fixture:
    fixture = Fixture()

    # --- village centre (place=village: houses inside 500 m survive the GHSL rule)
    lon, lat = project([(0.0, 0.0)])[0]
    fixture.node(lon, lat, {"place": "village", "name": "Fixtureville"})

    # --- 30 ordinary houses inside the 500 m village radius.
    # 25 on a 5x5 lattice (55 m spacing keeps them out of each other's 4 m block
    # merge buffer and under the 25-per-hectare density cap) ...
    houses: list[tuple[float, float]] = []
    for row in range(5):
        for col in range(5):
            houses.append((50.0 + 55.0 * col, 50.0 + 55.0 * row))
    # ... plus 5 between the lattice rows so the village is not a perfect grid.
    houses += [(330.0, 110.0), (350.0, 215.0), (330.0, 320.0),
               (215.0, 345.0), (105.0, 350.0)]
    for index, (east, north) in enumerate(houses):
        length = 8.0 + (index * 7) % 8          # 8..15 m
        width = 8.0 + (index * 5) % 7           # 8..14 m
        yaw = (index * 13) % 90                 # some are not axis-aligned
        fixture.ring(rect(east, north, length, width, yaw), {"building": "house"})

    # --- church (30 x 12 m): church archetype + a generated bell tower
    fixture.ring(rect(430.0, 120.0, 30.0, 12.0), {"building": "church"})

    # --- castle: kept by the era keep-tags even outside the village
    fixture.ring(rect(760.0, 300.0, 40.0, 30.0),
                 {"building": "yes", "historic": "castle", "castle_type": "defensive"})

    # --- farmstead 1.3 km from the village: the barn (kept by its own era tag)
    # plus two ordinary houses within 60 m of it. These two are rural, outside
    # the GHSL mask and inside no settlement, so the *farmstead cluster* rule is
    # the only thing keeping them.
    fixture.ring(rect(1300.0, 200.0, 30.0, 12.0), {"building": "barn"})
    fixture.ring(rect(1330.0, 232.0, 10.0, 8.0), {"building": "yes"})
    fixture.ring(rect(1268.0, 240.0, 9.0, 7.0), {"building": "yes"})

    # --- isolated rural house with no neighbours: dropped by the GHSL mask
    fixture.ring(rect(1450.0, 300.0, 12.0, 9.0), {"building": "house"})

    # --- drop rules
    fixture.ring(rect(200.0, 450.0, 40.0, 30.0), {"building": "supermarket"})
    fixture.ring(rect(350.0, 430.0, 12.0, 9.0),
                 {"building": "house", "start_date": "1965"})
    fixture.ring(rect(110.0, 440.0, 4.0, 4.0), {"building": "shed"})
    fixture.ring(rect(370.0, 300.0, 12.0, 9.0), {"building": "house"})
    fixture.ring(rect(370.0, 300.0, 40.0, 30.0), {"landuse": "retail"})

    # --- L-shaped building: needs more than one oriented box. The horizontal
    # arm is wide enough that the footprint centroid stays inside the merged
    # block-prism candidate (the control case for the "centroid within piece"
    # block membership rule).
    l_shape = [(415.0, 190.0), (441.0, 190.0), (441.0, 200.0), (423.0, 200.0),
               (423.0, 212.0), (415.0, 212.0)]
    fixture.ring(l_shape, {"building": "yes"})

    # --- multipolygon building with two outer rings (two wings): one area id,
    # two footprints, ids differ by the outer-ring index.
    fixture.multipolygon(
        [rect(150.0, 420.0, 20.0, 10.0), rect(150.0, 455.0, 20.0, 10.0)],
        {"building": "yes", "type": "multipolygon"})

    # --- roads. Kept: primary, 2x residential, trunk (old route nationale).
    # Dropped: motorway, trunk+oneway (dual carriageway), footway, tunnel.
    fixture.way([(600.0, 500.0), (1000.0, 500.0)], {"highway": "primary"})
    fixture.way([(60.0, 620.0), (400.0, 620.0)], {"highway": "residential"})
    fixture.way([(100.0, 700.0), (380.0, 780.0)], {"highway": "residential"})
    fixture.way([(700.0, 900.0), (1100.0, 900.0)], {"highway": "motorway"})
    fixture.way([(700.0, 980.0), (1100.0, 980.0)],
                {"highway": "trunk", "oneway": "yes"})
    fixture.way([(1150.0, 400.0), (1420.0, 400.0)], {"highway": "trunk"})
    fixture.way([(500.0, 100.0), (560.0, 100.0)], {"highway": "footway"})
    fixture.way([(700.0, 1060.0), (1000.0, 1060.0)],
                {"highway": "residential", "tunnel": "yes"})

    # --- bridges: 20 m residential (stone arch) and a bascule over a road
    fixture.way([(820.0, 500.0), (840.0, 500.0)],
                {"highway": "residential", "bridge": "yes"})
    fixture.way([(900.0, 700.0), (1000.0, 700.0)],
                {"highway": "primary", "bridge": "movable", "bridge:movable": "bascule"})

    # --- railways: a line whose middle way is a 60 m bridge (truss), a tram
    # (dropped) and a disused branch (kept, flagged disused).
    fixture.way([(200.0, 1200.0), (450.0, 1200.0)], {"railway": "rail"})
    fixture.way([(450.0, 1200.0), (510.0, 1200.0)],
                {"railway": "rail", "bridge": "yes"})
    fixture.way([(510.0, 1200.0), (760.0, 1200.0)], {"railway": "rail"})
    fixture.way([(300.0, 1300.0), (600.0, 1300.0)], {"railway": "tram"})
    fixture.way([(400.0, 1200.0), (400.0, 1380.0)], {"railway": "disused"})

    # --- narrow L whose centroid falls in its own notch (the L2 block bug):
    # two 40 x 8 m arms joined at a corner, so the centroid (312.9, 262.9) is
    # outside the polygon while representative_point() is inside. Before the
    # fix the block builder gave the merged piece no weight and dropped its
    # prism; the test asserts the area is covered by a block prism now.
    # It sits inside the 500 m village radius (centroid 409 m from the centre)
    # and >20 m from every other building, so it is kept and merged alone.
    # Added last so existing fixture node/way ids do not shift.
    fixture.ring(NOTCH_L_POINTS, {"building": "yes"})

    # --- two ordinary village houses under the manual landmark church (spec
    # 0009 step 13a). Appended after everything else so existing ids do not
    # shift; the era rules keep both (village, no drop tag), then the landmark's
    # replace_generic ring suppresses them before any record is generated.
    for east, north in MANUAL_CHURCH_HOUSES:
        fixture.ring(rect(east, north, 10.0, 9.0), {"building": "house"})

    # --- tile-edge fixture (spec 0010 P4a). A residential road crosses x = 0,
    # and two house pairs sit 25 m either side of x = 0 (50 m apart, so each has
    # a neighbour inside the 60 m farmstead radius across the tile edge). The
    # pair is repeated below y = 0 so the fixture actually touches all four
    # 64 km tiles around the origin. Appended last so existing ids do not shift.
    fixture.way([(-250.0, 250.0), (250.0, 250.0)], {"highway": "residential"})
    for east, north in ((-25.0, 200.0), (25.0, 200.0),
                        (-25.0, -200.0), (25.0, -200.0)):
        fixture.ring(rect(east, north, 10.0, 8.0), {"building": "house"})

    # --- output-ownership fixture (spec 0010 P4a follow-up). Its unsimplified
    # centroid lies just west of x = 0 and its simplify(0.3) centroid just east,
    # so only the cell key may decide the tile. It spans the x = 0 tile, cell
    # and block edge; appended last so existing ids do not shift.
    fixture.ring(TILE_EDGE_ZIGZAG_POINTS, {"building": "house"})

    # --- modern-era drop fixtures (spec 0009 remaining work 5). Appended last
    # so existing node/way ids do not shift.
    # A 70 x 12 m apartment bar inside the village radius: there is no city/town
    # node in the fixture, so the slab rule (no historic core) drops it. Without
    # the rule a village would keep it.
    fixture.ring(rect(200.0, -100.0, 70.0, 12.0), {"building": "apartments"})
    # A 55 x 50 m (2,750 m2) building=yes hall inside landuse=industrial: the
    # modern-hall rule drops it. The 80 x 80 m zone contains no other fixture.
    fixture.ring(rect(350.0, -150.0, 80.0, 80.0), {"landuse": "industrial"})
    fixture.ring(rect(350.0, -150.0, 55.0, 50.0), {"building": "yes"})

    # --- post-war bridge area (spec 0010 R03 follow-up). The deck way carries
    # only bridge=yes; the enclosing man_made=bridge area carries start_date
    # 1962. Without date inheritance the deck survives as a residential bridge
    # line (12 lines); with it the era rule drops the crossing and the expected
    # line count stays at 11. Appended last so existing ids do not shift.
    fixture.ring(rect(1500.0, 1400.0, 80.0, 30.0),
                 {"man_made": "bridge", "start_date": "1962"})
    fixture.way([(1470.0, 1400.0), (1530.0, 1400.0)],
                {"highway": "residential", "bridge": "yes"})

    # --- post-war bridge structure (spec 0010 R03 follow-up). The area has no
    # start_date; the deck has no bridge:structure. The reader copies the
    # modern structure from the area and the era rule drops the deck, so the
    # expected line count is unchanged. Appended last.
    fixture.ring(rect(1800.0, 1600.0, 80.0, 30.0),
                 {"man_made": "bridge", "bridge:structure": "cable-stayed"})
    fixture.way([(1770.0, 1600.0), (1830.0, 1600.0)],
                {"highway": "primary", "bridge": "yes"})

    return fixture


def split_fixture(fixture: Fixture) -> tuple[str, str]:
    """Split the fixture into two overlapping extracts (spec 0010 P3).

    ``mini_a.osm`` is a prefix and ``mini_b.osm`` a suffix of the building list
    (10 of 42 buildings appear in both, more than the required 5); every way,
    the multipolygon relation and the tagged village node appear in both, so at
    least 2 ways and the village node overlap. Each half is complete for every
    object it contains, and reading ``a`` then ``b`` visits objects in the full
    fixture's order.
    """
    building_ids = [way_id for way_id, _refs, tags in fixture.ways
                    if "building" in tags]
    shared = {way_id for way_id, _refs, tags in fixture.ways
              if "building" not in tags}
    shared |= {ref for _relation_id, members, _tags in fixture.relations
               for ref in members}
    size = len(building_ids) * 5 // 8
    start = len(building_ids) - size
    relation_ids = {relation_id for relation_id, _members, _tags in fixture.relations}
    return (fixture.xml(shared | set(building_ids[:size]), relation_ids),
            fixture.xml(shared | set(building_ids[start:]), relation_ids))


def main(argv: list[str]) -> int:
    destination = Path(argv[0]) if argv else Path(__file__).with_name("mini.osm")
    fixture = build_fixture()
    destination.write_text(fixture.xml())
    half_a, half_b = split_fixture(fixture)
    destination.with_name("mini_a.osm").write_text(half_a)
    destination.with_name("mini_b.osm").write_text(half_b)
    lats = [node[2] for node in fixture.nodes]
    lons = [node[1] for node in fixture.nodes]
    print(f"{destination}: {len(fixture.nodes)} nodes, {len(fixture.ways)} ways, "
          f"{len(fixture.relations)} relations")
    for name, text in (("mini_a.osm", half_a), ("mini_b.osm", half_b)):
        print(f"  {name}: {text.count('<node ')} nodes, {text.count('<way ')} ways")
    print(f"  extent lat {min(lats):.4f}..{max(lats):.4f} "
          f"lon {min(lons):.4f}..{max(lons):.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
