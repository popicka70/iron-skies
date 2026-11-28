"""Unit tests for the world-structures pipeline (spec 0009).

Run: python3 -m unittest discover -s tests/python
Needs numpy and shapely; no network, PBF or GHSL data.
"""

from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

from shapely.geometry import Polygon  # noqa: E402

import build_structures as bs  # noqa: E402
import network as net  # noqa: E402
import structures_common as sc  # noqa: E402

ERA = sc.load_era("normandy")
DEFAULTS, ROOF_TAGS = bs.archetype_defaults(ERA)


def rect(cx, cy, length, width, yaw=0.0):
    return bs.box_polygon(bs.Box(cx, cy, length, width, yaw))


def footprint(polygon, tags=None, **kwargs):
    fp = bs.Footprint(id=1234, tags=tags or {"building": "yes"}, polygon=polygon)
    for key, value in kwargs.items():
        setattr(fp, key, value)
    return fp


class OrientedBoxTests(unittest.TestCase):
    def test_rotated_rectangle_recovers_size_and_yaw(self):
        box = bs.oriented_box(rect(10.0, -5.0, 20.0, 8.0, math.radians(30)))
        self.assertAlmostEqual(box.length, 20.0, places=3)
        self.assertAlmostEqual(box.width, 8.0, places=3)
        self.assertAlmostEqual(box.yaw, math.radians(30), places=3)
        self.assertAlmostEqual(box.cx, 10.0, places=3)
        self.assertAlmostEqual(box.cy, -5.0, places=3)

    def test_yaw_is_folded_into_half_turn(self):
        box = bs.oriented_box(rect(0, 0, 12, 6, math.radians(200)))
        self.assertGreaterEqual(box.yaw, 0.0)
        self.assertLess(box.yaw, math.pi)
        self.assertAlmostEqual(box.yaw, math.radians(20), places=3)


class DecomposeTests(unittest.TestCase):
    def test_rectangle_is_one_box(self):
        boxes, score = bs.decompose(rect(0, 0, 15, 9))
        self.assertEqual(len(boxes), 1)
        self.assertGreater(score, 0.99)

    def test_l_shape_needs_two_boxes(self):
        l_shape = Polygon([(0, 0), (30, 0), (30, 8), (8, 8), (8, 30), (0, 30)])
        one = bs.fill_ratio(l_shape, [bs.oriented_box(l_shape)])
        boxes, score = bs.decompose(l_shape)
        self.assertLess(one, bs.OBB_MIN_FILL)
        self.assertGreaterEqual(len(boxes), 2)
        self.assertLessEqual(len(boxes), bs.MAX_PARTS)
        self.assertGreaterEqual(score, bs.OBB_MIN_FILL)

    def test_triangulation_covers_courtyard_block(self):
        block = Polygon([(0, 0), (40, 0), (40, 40), (0, 40)],
                        [[(12, 12), (28, 12), (28, 28), (12, 28)]])
        rings, triangles = bs.triangulate(block)
        self.assertEqual(len(rings), 2)
        area = 0.0
        flat = [p for ring in rings for p in ring]
        for i, j, k in triangles:
            (x0, y0), (x1, y1), (x2, y2) = flat[i], flat[j], flat[k]
            area += abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)) / 2
        self.assertAlmostEqual(area, block.area, delta=0.5)


class EraRuleTests(unittest.TestCase):
    def test_tiny_is_dropped_even_if_historic(self):
        self.assertEqual(bs.drop_reason(footprint(rect(0, 0, 4, 4),
                                                  {"building": "yes"}), ERA), "tiny")

    def test_church_outside_mask_is_kept(self):
        fp = footprint(rect(0, 0, 30, 12), {"building": "church"}, ghsl=0.0)
        self.assertIsNone(bs.drop_reason(fp, ERA))

    def test_post_war_start_date_is_dropped(self):
        fp = footprint(rect(0, 0, 12, 8), {"building": "house", "start_date": "1962"},
                       ghsl=1.0)
        self.assertEqual(bs.drop_reason(fp, ERA), "start_date")

    def test_supermarket_is_dropped(self):
        fp = footprint(rect(0, 0, 60, 40), {"building": "supermarket"}, ghsl=1.0)
        self.assertEqual(bs.drop_reason(fp, ERA), "modern:supermarket")

    def test_tower_block_is_dropped(self):
        fp = footprint(rect(0, 0, 40, 14), {"building": "yes", "building:levels": "11"},
                       ghsl=1.0)
        self.assertEqual(bs.drop_reason(fp, ERA), "levels")

    def test_isolated_rural_house_outside_mask_is_dropped(self):
        fp = footprint(rect(0, 0, 12, 9), {"building": "house"}, ghsl=0.0, neighbours=0)
        self.assertEqual(bs.drop_reason(fp, ERA), "ghsl")

    def test_farmstead_cluster_outside_mask_is_kept(self):
        fp = footprint(rect(0, 0, 12, 9), {"building": "yes"}, ghsl=0.0, neighbours=3)
        self.assertIsNone(bs.drop_reason(fp, ERA))

    def test_village_house_outside_mask_is_kept(self):
        fp = footprint(rect(0, 0, 12, 9), {"building": "house"}, ghsl=0.0,
                       settlement="village")
        self.assertIsNone(bs.drop_reason(fp, ERA))


class EraDefaultsTests(unittest.TestCase):
    def test_era_file_covers_every_archetype(self):
        defaults, roof_tags = bs.archetype_defaults(ERA)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        for name, (eave, roofs, (pitch_lo, pitch_hi)) in defaults.items():
            with self.subTest(archetype=name):
                self.assertGreater(eave, 0.0)
                self.assertTrue(roofs)
                self.assertLessEqual(pitch_lo, pitch_hi)
                for roof in roofs:
                    self.assertIn(roof, sc.ROOFS)
        self.assertTrue(roof_tags)
        for tag, roof in roof_tags.items():
            with self.subTest(tag=tag):
                self.assertIn(roof, sc.ROOFS)

    def test_missing_archetype_table_is_loud(self):
        broken = {"archetypes": {k: v for k, v in ERA["archetypes"].items()
                                 if k != "house"}}
        with self.assertRaises(SystemExit):
            bs.archetype_defaults(broken)


class ClassifyTests(unittest.TestCase):
    def test_landmarks_and_types(self):
        cases = [
            ({"building": "yes", "historic": "castle", "castle_type": "defensive"}, "castle"),
            ({"building": "yes", "historic": "castle", "castle_type": "stately"}, "chateau"),
            ({"building": "cathedral"}, "cathedral"),
            ({"building": "yes", "amenity": "place_of_worship"}, "church"),
            ({"building": "barn"}, "barn"),
            ({"building": "yes", "man_made": "lighthouse"}, "lighthouse"),
            ({"building": "hangar"}, "hangar"),
        ]
        for tags, expected in cases:
            with self.subTest(tags=tags):
                self.assertEqual(bs.classify(footprint(rect(0, 0, 30, 15), tags)), expected)

    def test_settlement_drives_house_type(self):
        town = footprint(rect(0, 0, 14, 9), {"building": "yes"}, settlement="city")
        rural = footprint(rect(0, 0, 14, 9), {"building": "yes"}, settlement="rural")
        self.assertEqual(bs.classify(town), "townhouse")
        self.assertEqual(bs.classify(rural), "farmhouse")

    def test_height_from_levels_and_tag(self):
        box = bs.Box(0, 0, 14, 9, 0)
        levels = footprint(rect(0, 0, 14, 9), {"building": "yes", "building:levels": "3"})
        eave, _, _ = bs.heights_and_roof(levels, "townhouse", box, DEFAULTS, ROOF_TAGS)
        self.assertAlmostEqual(eave, 9.6)
        tagged = footprint(rect(0, 0, 14, 9),
                           {"building": "yes", "height": "12 m", "roof:shape": "flat"})
        eave, roof, pitch = bs.heights_and_roof(tagged, "townhouse", box, DEFAULTS, ROOF_TAGS)
        self.assertEqual((eave, roof, pitch), (12.0, "flat", 0))

    def test_church_tower_sits_at_west_end(self):
        nave = bs.Box(100.0, 50.0, 40.0, 12.0, 0.0)   # long axis east-west
        tower = bs.tower_box(nave, "church", 1)
        self.assertLess(tower.cx, nave.cx)
        self.assertAlmostEqual(tower.length, tower.width)


class CodecTests(unittest.TestCase):
    def test_round_trip(self):
        records = [sc.Record(42 << 3, 123.25, 1999.5, 31.0, 1.0, 18.3, 9.1, 7.5,
                             sc.ROOF_ID["mansard"], 48, sc.ARCHETYPE_ID["townhouse"], 5,
                             sc.FLAG_DESTRUCTIBLE)]
        meshes = [sc.Mesh(77 << 3, sc.ARCHETYPE_ID["apartment"], 2, sc.FLAG_EXTRUDED,
                          sc.ROOF_ID["flat"], 12.0, 20.0,
                          [[(0, 0), (10, 0), (10, 10), (0, 10)]], [(0, 1, 2), (0, 2, 3)])]
        x, y, out, out_meshes = sc.decode_cell(sc.encode_cell(-3, 7, records, meshes))
        self.assertEqual((x, y), (-3, 7))
        r = out[0]
        self.assertEqual(r.id, 42 << 3)
        self.assertAlmostEqual(r.east, 123.25)
        self.assertAlmostEqual(r.yaw, 1.0, places=4)
        self.assertAlmostEqual(r.length, 18.3, places=5)
        self.assertEqual((r.eave, r.pitch, r.variant), (7.5, 48, 5))
        self.assertEqual(out_meshes[0].triangles, [(0, 1, 2), (0, 2, 3)])
        self.assertEqual(out_meshes[0].rings[0][2], (10.0, 10.0))

    def test_record_is_32_bytes(self):
        self.assertEqual(sc.RECORD.size, 32)

    def test_ids_are_deterministic(self):
        self.assertEqual(bs.unit(99, 1), bs.unit(99, 1))
        self.assertNotEqual(bs.unit(99, 1), bs.unit(100, 1))


class NetworkTests(unittest.TestCase):
    def kind(self, tags):
        return net.classify_way(tags, ERA)[0]

    def test_era_road_rules(self):
        self.assertIsNone(self.kind({"highway": "motorway"}))
        self.assertIsNone(self.kind({"highway": "trunk", "oneway": "yes"}))
        self.assertEqual(self.kind({"highway": "trunk"}), "primary")
        self.assertEqual(self.kind({"highway": "unclassified"}), "minor")
        self.assertIsNone(self.kind({"highway": "track", "tracktype": "grade4"}))
        self.assertEqual(self.kind({"highway": "track", "tracktype": "grade1"}), "lane")
        self.assertIsNone(self.kind({"highway": "footway"}))
        self.assertIsNone(self.kind({"highway": "primary", "start_date": "1972"}))
        self.assertIsNone(self.kind({"highway": "primary", "tunnel": "yes"}))

    def test_era_railway_rules(self):
        self.assertEqual(self.kind({"railway": "rail"}), "rail")
        self.assertEqual(self.kind({"railway": "rail", "service": "yard"}), "rail_service")
        self.assertIsNone(self.kind({"railway": "tram"}))
        self.assertIsNone(self.kind({"railway": "rail", "highspeed": "yes"}))
        kind, flags, _ = net.classify_way({"railway": "disused"}, ERA)
        self.assertEqual(kind, "rail")
        self.assertTrue(flags & sc.LINE_DISUSED)

    def test_bridge_types(self):
        pegasus = {"bridge": "movable", "bridge:movable": "bascule"}
        self.assertEqual(net.bridge_type(pegasus, "primary", 78, 3), ("bascule", sc.LINE_MOVABLE))
        swing = {"bridge": "movable", "bridge:movable": "swing"}
        self.assertEqual(net.bridge_type(swing, "primary", 60, 3), ("girder", sc.LINE_MOVABLE))
        self.assertEqual(net.bridge_type({"bridge": "yes"}, "minor", 15, 2)[0], "stone_arch")
        self.assertEqual(net.bridge_type({"bridge": "yes"}, "rail", 120, 25)[0], "viaduct")
        self.assertEqual(net.bridge_type({"bridge": "yes"}, "rail", 70, 4)[0], "truss")
        self.assertEqual(net.bridge_type({"bridge": "viaduct"}, "rail", 300, 0)[0], "viaduct")

    def test_split_line_bounds_chunk_length(self):
        line = [(0.0, 0.0), (2500.0, 0.0), (2500.0, 40.0)]
        chunks = net.split_line(line, 600.0)
        self.assertGreater(len(chunks), 4)
        for chunk in chunks:
            self.assertLessEqual(net.line_length(chunk), 600.0 + 1e-6)
        for a, b in zip(chunks, chunks[1:]):
            self.assertEqual(a[-1], b[0])
        self.assertEqual(chunks[0][0], line[0])
        self.assertEqual(chunks[-1][-1], line[-1])

    def test_codec_round_trip_with_lines(self):
        lines = [sc.Line(sc.LINE_KIND_ID["rail"], sc.LINE_BRIDGE, sc.BRIDGE_ID["truss"], 3.8,
                         [(1.5, 2.5), (80.0, 2.5)])]
        x, y, records, meshes, out = sc.decode_cell_full(sc.encode_cell(1, 2, [], [], lines))
        self.assertEqual((records, meshes), ([], []))
        self.assertEqual(out[0].kind, sc.LINE_KIND_ID["rail"])
        self.assertEqual(out[0].bridge, sc.BRIDGE_ID["truss"])
        self.assertEqual(out[0].points, [(1.5, 2.5), (80.0, 2.5)])


class RegionConfigTests(unittest.TestCase):
    """Region configs are structures.toml only; terrain meta.json is optional."""

    def write_region(self, root: Path, bounds, tier: str = "A",
                     osm: str | None = None) -> None:
        directory = root / "fixture-region-1944"
        directory.mkdir(parents=True)
        osm = osm if osm is not None else (
            '[osm]\n'
            'provider = "geofabrik"\n'
            'extracts = ["europe/france/basse-normandie"]\n')
        (directory / "structures.toml").write_text(
            'era = "normandy"\n'
            "cell_size_m = 2000\n"
            "block_size_m = 8000\n\n"
            "[region]\n"
            f"bounds_m = {list(bounds)!r}\n"
            f"tier = {tier!r}\n\n"
            f"{osm}")

    def test_structures_only_region_needs_no_meta_json(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            self.write_region(root, [-24000, -24000, 24000, 24000])
            with mock.patch.object(sc, "THEATRES", root):
                theatre = sc.load_theatre("fixture-region-1944")
            self.assertFalse((sc.TERRAIN_ROOT / theatre.id / "meta.json").exists())
            self.assertEqual(theatre.bounds_m, (-24000.0, -24000.0, 24000.0, 24000.0))
            self.assertEqual(theatre.tier, "A")
            self.assertEqual(theatre.crs, sc.CRS)
            self.assertEqual(theatre.origin_e, sc.ORIGIN_EASTING)
            self.assertEqual(theatre.origin_n, sc.ORIGIN_NORTHING)
            self.assertEqual(theatre.local_bounds(), theatre.bounds_m)
            self.assertEqual(theatre.read_bounds(),
                             (-27000.0, -27000.0, 27000.0, 27000.0))
            self.assertEqual(theatre.cell_size, 2000.0)
            self.assertEqual(theatre.block_size, 8000.0)

    def test_invalid_region_bounds_are_rejected(self):
        cases = {
            "not a multiple of 8000": ([-24000, -23000, 24000, 24000], "A"),
            "west not west of east": ([24000, -24000, -24000, 24000], "A"),
            "south not south of north": ([-24000, 24000, 24000, -24000], "A"),
            "west equals east": ([-24000, -24000, -24000, 24000], "A"),
            "three numbers": ([-24000, -24000, 24000], "A"),
            "unknown tier": ([-24000, -24000, 24000, 24000], "C"),
        }
        for label, (bounds, tier) in cases.items():
            with self.subTest(case=label), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                self.write_region(root, bounds, tier)
                with mock.patch.object(sc, "THEATRES", root):
                    with self.assertRaises(SystemExit):
                        sc.load_theatre("fixture-region-1944")

    def test_osm_extracts_replace_region(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            self.write_region(root, [-24000, -24000, 24000, 24000])
            with mock.patch.object(sc, "THEATRES", root):
                theatre = sc.load_theatre("fixture-region-1944")
            self.assertEqual(theatre.config["osm"]["extracts"],
                             ["europe/france/basse-normandie"])

    def test_osm_region_and_empty_extracts_are_rejected(self):
        cases = {
            "old region key": (
                '[osm]\nprovider = "geofabrik"\n'
                'region = "europe/france/basse-normandie"\n'),
            "empty extracts": (
                '[osm]\nprovider = "geofabrik"\nextracts = []\n'),
            "missing osm table": "",
        }
        for label, osm in cases.items():
            with self.subTest(case=label), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                self.write_region(root, [-24000, -24000, 24000, 24000], osm=osm)
                with mock.patch.object(sc, "THEATRES", root):
                    with self.assertRaises(SystemExit):
                        sc.load_theatre("fixture-region-1944")


class OwnershipTests(unittest.TestCase):
    """The first listed region owns a cell/block by its south-west corner."""

    @staticmethod
    def region(region_id, bounds):
        return sc.RegionBounds(region_id, tuple(float(v) for v in bounds))

    def test_first_region_in_priority_order_wins(self):
        a = self.region("a", (-8000, -8000, 8000, 8000))
        b = self.region("b", (-8000, -8000, 8000, 8000))
        self.assertEqual(sc.owner_of(0.0, 0.0, [a, b]), "a")
        self.assertEqual(sc.owner_of(0.0, 0.0, [b, a]), "b")

    def test_west_south_inclusive_east_north_exclusive(self):
        west = self.region("west", (-8000, -8000, 0, 8000))
        east = self.region("east", (0, -8000, 8000, 8000))
        self.assertEqual(sc.owner_of(-8000.0, -8000.0, [west, east]), "west")
        self.assertEqual(sc.owner_of(-0.5, 0.0, [west, east]), "west")
        self.assertEqual(sc.owner_of(-8000.0, -0.5, [west, east]), "west")
        self.assertEqual(sc.owner_of(0.0, 0.0, [west, east]), "east")
        self.assertIsNone(sc.owner_of(8000.0, 0.0, [west, east]))
        self.assertIsNone(sc.owner_of(0.0, 8000.0, [west, east]))

    def test_theatre_must_be_listed_in_the_registry(self):
        theatre = sc.Theatre(
            id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING, bounds_m=(-8000.0, -8000.0, 8000.0, 8000.0),
            tier="A", config={}, lock_path=Path("structures.lock.json"))
        with self.assertRaises(SystemExit):
            bs.region_entries(theatre, [])

    def test_registry_resolves_this_theatre_from_its_own_bounds(self):
        theatre = sc.Theatre(
            id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING, bounds_m=(-8000.0, -8000.0, 8000.0, 8000.0),
            tier="A", config={}, lock_path=Path("structures.lock.json"))
        self.assertEqual(bs.region_entries(theatre, ["fixture"]),
                         [sc.RegionBounds("fixture",
                                          (-8000.0, -8000.0, 8000.0, 8000.0))])


if __name__ == "__main__":
    unittest.main()
