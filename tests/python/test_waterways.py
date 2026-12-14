import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from argparse import ArgumentTypeError

from shapely import LineString, Polygon, Point, box

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "mapgen"))

from unittest import mock

from build_waterways import (DepressionAwareSampler, build_profiles, chain_names,
                             collect_extract_entries, connectivity, dem_source,
                             engineered_edge, inject_historical_reservoirs, inland_tiles,
                             merge_water_configs, round_dock, surface_height,
                             triangulate, water_excluded, water_kind,
                             waterway_excluded, write_tiles)
from structures_common import load_theatre
from check_water_seams import discover, edges, read_tile, seam, spans
from review_water import parse_point
from river_geometry import channel_width, merge_ways, smooth_line, smooth_profile


class HydrographyTests(unittest.TestCase):
    def test_seam_distinguishes_a_missing_bank_from_mismatched_heights(self):
        sections = list(seam([(10, 30, 2, 4), (30, 70, 4, 8)],
                            [(20, 50, 3, 6), (50, 55, 6, 8)], [(0, 80)]))
        unmatched = spans((a, b) for a, b, status, _ in sections if status[0] != status[1])
        self.assertEqual(unmatched, [10, 15])
        self.assertAlmostEqual(max(dz for _, _, _, dz in sections), 1.5)

    def test_merge_preserves_a_split_at_an_interior_confluence(self):
        merged = merge_ways([
            ([1, 2, 3], "Main", 80), ([3, 4], "Main", 80), ([5, 2], "Tributary", 20),
        ])
        self.assertCountEqual([c[0] for c in merged], [[1, 2], [2, 3, 4], [5, 2]])

    def test_smoothing_keeps_junctions_and_bounds_corner_displacement(self):
        points = smooth_line([(0, 0), (100, 0), (100, 100)], 20)
        self.assertEqual((points[0], points[-1]), ((0, 0), (100, 100)))
        self.assertTrue(all(math.dist(a, b) <= 40.01 for a, b in zip(points, points[1:])))
        self.assertTrue(all(min(abs(y), abs(100 - x)) < 5 for x, y in points))
        self.assertFalse(any(x == 100 and y == 0 for x, y in points))

    def test_profile_rejects_spike_and_never_rises_downstream(self):
        profile = smooth_profile([20, 19, 18, 19, 110, 16, 15, 13, 12])
        self.assertEqual(profile, sorted(profile, reverse=True))
        self.assertLess(max(profile), 21)
        self.assertGreater(profile[0], profile[-1])

    def test_lake_binds_disconnected_ends_to_the_same_level(self):
        nodes = {1: (0, 0), 2: (110, 0), 3: (190, 0), 4: (300, 0),
                 5: (500, 0), 6: (600, 0)}
        ways = [([1, 2], "Main", 25), ([3, 4], "Main", 25), ([5, 6], "Main", 25)]
        lake = box(100, -100, 200, 100)
        chains, heights, lakes = build_profiles(nodes, ways, [lake], lambda x, y: 30 - x / 100)
        self.assertEqual(heights[chains[0][5][-1]], lakes[0])
        self.assertEqual(heights[chains[1][5][0]], lakes[0])
        result = connectivity(chains, ["Main"])["Main"]
        self.assertEqual(result["components"], 2)
        self.assertEqual([gap["metres"] for gap in result["gapsOver50m"]], [200.0])

    def test_components_follow_unnamed_reaches_and_touching_banks(self):
        nodes = {1: (0, 0), 2: (100, 0), 3: (200, 0), 4: (300, 0),
                 5: (400, 0), 6: (500, 0)}
        ways = [([1, 2], "A", 25), ([2, 3], "", 25), ([3, 4], "", 25),
                ([5, 6], "B", 25)]
        chains, _, _ = build_profiles(nodes, ways, [], lambda x, y: 1)
        banks = [box(290, -10, 350, 10), box(350, -10, 410, 10)]
        self.assertEqual(connectivity(chains, ["A|B"], banks)["A|B"]["components"], 1)
        self.assertEqual(connectivity(chains, ["A|B"])["A|B"]["components"], 2)

    def test_bank_tiles_do_not_fill_island_and_match_boundary(self):
        bank = Polygon([(7900, 100), (8100, 100), (8100, 200), (7900, 200)],
                       [[(7950, 120), (8050, 120), (8050, 180), (7950, 180)]])
        boundaries = []
        with tempfile.TemporaryDirectory() as output:
            path = Path(output)
            tiles, _ = write_tiles(path, box(0, 0, 16000, 8000), [bank], [], [], [], [],
                                   lambda x, y: x / 1000)
            self.assertEqual(tiles, [[0, 0], [1, 0]])
            for x, y in tiles:
                data = (path / f"{x}_{y}.water").read_bytes()
                magic, v_count, i_count = struct.unpack_from("<4sII", data)
                self.assertEqual(magic, b"WS01")
                vertices = list(struct.iter_unpack("<fff", data[12:12 + v_count * 12]))
                indices = struct.unpack_from(f"<{i_count}I", data, 12 + v_count * 12)
                boundaries.append({(py, h) for px, py, h in vertices if px + x * 8000 == 8000})
                island = Point((7975 if x == 0 else 8025) - x * 8000, 150)
                for i in range(0, i_count, 3):
                    tri = Polygon([vertices[j][:2] for j in indices[i:i + 3]])
                    self.assertFalse(tri.covers(island))
        self.assertEqual(boundaries[0], boundaries[1])

    def test_clipping_preserves_a_shallow_sliver_at_the_tile_boundary(self):
        # A long shallow bay barely enters the east tile. Simplifying the
        # clipped polygon can replace its waterline with a diagonal.
        bank = Polygon([(7950, 100), (8000.25, 100), (8000.10, 220), (7999.75, 300),
                        (8000.25, 310), (8050, 320), (8050, 400), (7950, 400)])
        with tempfile.TemporaryDirectory() as output:
            path = Path(output)
            write_tiles(path, box(0, 0, 16000, 8000), [bank], [], [], [], [],
                        lambda x, y: 1)
            left = edges(path / "0_0.water")[0, 8000]
            right = edges(path / "1_0.water")[0, 0]
            sections = list(seam(left, right, [(99, 401)]))
            self.assertAlmostEqual(sum(b - a for a, b, status, _ in sections if all(status)),
                                   237.857, places=2)
            self.assertFalse(any(status[0] != status[1] for _, _, status, _ in sections))

    def test_collinear_clipped_sliver_does_not_abort_a_tile(self):
        # A zero-area spike left by clipping makes GEOS raise "Unable to find
        # a convex corner" for the whole tile; it contributes no triangles.
        collinear = Polygon([(0, 0), (100, 0), (200, 0), (0, 0)])
        self.assertFalse(collinear.is_valid)
        self.assertEqual(triangulate(collinear), [])
        thin = Polygon([(0, 0), (100, 0), (100, 1), (0, 1)])
        self.assertEqual(len(triangulate(thin)), 2)
        # make_valid splits a self-touching bow-tie into two polygons; the
        # triangulator and the quay pass must both handle the MultiPolygon.
        bow_tie = Polygon([(0, 0), (100, 100), (100, 0), (0, 100), (0, 0)])
        self.assertFalse(bow_tie.is_valid)
        self.assertGreater(len(triangulate(bow_tie)), 0)

    def test_width_units_and_bank_tags(self):
        self.assertAlmostEqual(channel_width({"waterway": "river", "width": "100 ft"}), 30.48)
        self.assertEqual(channel_width({"waterway": "canal", "width": "variable"}), 12)
        self.assertEqual(water_kind({"natural": "water", "water": "river"}), "bank")
        self.assertEqual(water_kind({"natural": "water", "water": "lake"}), "lake")
        self.assertEqual(water_kind({"waterway": "dock"}), "dock")
        self.assertTrue(engineered_edge({"barrier": "wall", "wall": "seawall"}))
        self.assertFalse(engineered_edge({"man_made": "pier"}))

    def test_salt_pan_and_reservoir_era_are_opt_in(self):
        # R18: a salt pan is water only when the region asks for it, so every
        # earlier pack without `[water] include_salt_ponds` is unchanged.
        pan = {"landuse": "salt_pond"}
        self.assertIsNone(water_kind(pan))
        self.assertEqual(water_kind(pan, salt_ponds=True), "lake")
        self.assertEqual(water_kind({"natural": "water", "water": "lake"}, True), "lake")
        # The reservoir class drops unless a pre-war dam is named; the plain
        # lake list is a separate, case-insensitive name test.
        config = {"drop_reservoirs": True,
                  "keep_reservoir_names": ["Lago Omodeo", "Lago Coghinas"],
                  "exclude_names": ["Pozzillo"]}
        self.assertTrue(water_excluded({"water": "reservoir", "name": "Lago del Cedrino"}, config))
        self.assertFalse(water_excluded({"water": "reservoir", "name": "Lago Omodeo"}, config))
        self.assertTrue(water_excluded({"water": "lake", "name": "Lago Pozzillo"}, config))
        self.assertFalse(water_excluded({"water": "lake", "name": "Lago di Pergusa"}, config))
        self.assertFalse(water_excluded({"water": "lake", "name": "Lago Pozzillo"}, {}))

    def test_named_post_war_canal_is_opt_in(self):
        # R24: the Gabčíkovo headrace/tailrace are `waterway=canal` with no
        # start_date, so the date filter cannot see them. The opt-in
        # `exclude_way_names` drops the named ways; absent key = off, so every
        # earlier pack is byte-identical.
        config = {"exclude_way_names": ["Derivačný kanál", "Odpadový kanál"]}
        self.assertTrue(waterway_excluded(
            {"waterway": "canal",
             "name": "Derivačný kanál Vodného diela Gabčíkovo"}, config))
        self.assertTrue(waterway_excluded(
            {"waterway": "canal", "name": "Odpadový kanál Gabčíkovo"}, config))
        self.assertFalse(waterway_excluded(
            {"waterway": "river", "name": "Dunaj"}, config))
        self.assertFalse(waterway_excluded(
            {"waterway": "canal", "name": "Derivačný kanál"}, {}))

    def test_rounding_keeps_berths_and_does_not_close_a_narrow_dock_entrance(self):
        dock = box(0, 0, 100, 50)
        curved = round_dock(dock)
        self.assertLess(curved.area, dock.area)
        self.assertLess(curved.boundary.distance(Point(50, 0)), 0.01)
        narrow_entrance = dock.union(box(100, 24, 120, 26)).union(box(120, 0, 200, 50))
        self.assertTrue(round_dock(narrow_entrance).covers(Point(110, 25)))
        thin_strip = Polygon([(0, 0), (100, 0), (100, 1.5), (0, 1.5)])
        kept = round_dock(thin_strip)
        self.assertFalse(kept.is_empty)
        self.assertEqual(kept, thin_strip)

    def test_inland_margin_unmasks_only_a_tile_away_from_the_coast(self):
        coastline = LineString([(0, 10000), (16000, 10000)])
        tiles = [[0, 0], [0, 1]]
        self.assertEqual(inland_tiles(tiles, [coastline], 8000), [])
        self.assertEqual(inland_tiles(tiles, [coastline], 1000), [[0, 0]])

    def test_quays_end_at_the_riverbank_and_do_not_wall_off_tile_seams(self):
        river = box(7940, 100, 8060, 160)
        lake = box(7900, 220, 7960, 280)
        bar = box(7955, 120, 7975, 140)
        city = box(7800, 0, 8200, 300)
        with tempfile.TemporaryDirectory() as output:
            path = Path(output)
            write_tiles(path, box(0, 0, 16000, 8000), [river], [lake], [1], [], [],
                        lambda x, y: 1, cities=[city], bars=[bar, lake])
            for x in (0, 1):
                vertices, triangles = read_tile(path / f"{x}_0.water")
                sidecar = (path / f"{x}_0.quays").read_bytes()
                magic, count = struct.unpack_from("<4sI", sidecar)
                self.assertEqual(magic, b"WQ01")
                self.assertGreater(count, 0)
                for a, b in struct.iter_unpack("<II", sidecar[8:]):
                    ax, ay = vertices[a, :2]
                    bx, by = vertices[b, :2]
                    self.assertTrue(ay in (100, 160) or ax + x * 8000 in (7940, 8060))
                    self.assertFalse(ax == bx == (8000 if x == 0 else 0))
                    if ay == by == 100:
                        self.assertLess(ax, bx)  # Water lies to the left.
                polygons = [Polygon(vertices[tri, :2]) for tri in triangles]
                if x == 0:
                    self.assertFalse(any(p.covers(Point(7965, 130)) for p in polygons))
                    self.assertTrue(any(p.covers(Point(7930, 250)) for p in polygons))

    def test_geodetic_region_pack_uses_its_own_height_source(self):
        # R17 lies beyond the flat ±2,000 km height sets. The pack must sample
        # the geodetic catalog, and an absent key must keep the legacy stack so
        # every earlier pack is byte-identical.
        class Region:
            id = "balkans-romania-1944"
            config = {"region": {"height_source": "geodetic"}}

        class FlatRegion:
            id = "normandy-1944"
            config = {"region": {"bounds_m": [0, 0, 1, 1]}}

        with mock.patch("build_waterways.HeightSource") as source:
            dem_source([FlatRegion(), Region()])
            source.assert_called_once_with("balkans-romania-1944")
        with mock.patch("build_waterways.HeightSource") as source:
            dem_source([FlatRegion()])
            source.assert_called_once_with("europe-1944", include_region=False)

    def test_chain_names_aggregate_mapped_length_and_ignore_unnamed(self):
        chains = [
            ("L'Orne", 24, 1, 2, [(0, 0), (0, 100)], [], set()),
            ("L'Orne", 24, 2, 3, [(0, 100), (0, 300)], [], set()),
            ("La Dives", 24, 4, 5, [(0, 0), (0, 50)], [], set()),
            ("", 24, 6, 7, [(0, 0), (0, 200)], [], set()),
        ]
        self.assertEqual(chain_names(chains),
                         [(300, 2, "L'Orne"), (50, 1, "La Dives")])

    def test_custom_review_point_parses_and_rejects_bad_names(self):
        self.assertEqual(parse_point("seine-melun:2.66:48.4"),
                         ("seine-melun", 2.66, 48.4))
        for value in ("seine:2.66", "a:b:48.4", "two words:2:48", "a:2:91"):
            with self.assertRaises(ArgumentTypeError):
                parse_point(value)

    def test_uphill_shoreline_ditch_does_not_lift_lake(self):
        nodes = {
            1: (-100, 0), 2: (20, 0),      # inlet into lake
            3: (180, 0), 4: (400, 0),       # uphill ditch starting in lake
            5: (190, 50), 6: (400, 50),     # genuine downhill outlet
        }
        ways = [
            ([1, 2], "Inlet", 20),
            ([3, 4], "Ditch", 10),
            ([5, 6], "Outlet", 30),
        ]
        lake = box(0, -100, 200, 100)

        def dem(x, y):
            if y < 25:
                return 75.0 if x < 0 else (72.0 if x <= 200 else 94.0)
            return 72.0 if x <= 200 else 60.0

        chains, heights, lakes = build_profiles(nodes, ways, [lake], dem)
        self.assertAlmostEqual(lakes[0], 72.12)
        self.assertAlmostEqual(heights[chains[0][5][-1]], 72.12)
        self.assertAlmostEqual(heights[chains[1][5][0]], 72.12)
        self.assertAlmostEqual(heights[chains[2][5][0]], 72.12)
        self.assertLess(heights[chains[2][5][-1]], 70.0)

    def test_owned_tiles_override_earlier_alphabetical_pack_in_discover(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, owned in (("water-a-1944", None), ("water-b-1944", [[0, 0]])):
                water_dir = root / name / "water"
                water_dir.mkdir(parents=True)
                manifest = {"tiles": [[0, 0]], "connectivity": {}}
                if owned is not None:
                    manifest["ownedTiles"] = owned
                (water_dir / "manifest.json").write_text(json.dumps(manifest))
                (water_dir / "0_0.water").write_bytes(b"WS01\x00\x00\x00\x00\x00\x00\x00\x00")
            tiles, _ = discover(root)
            self.assertEqual(tiles[(0, 0)], root / "water-b-1944" / "water" / "0_0.water")

    def test_collect_extract_entries_includes_overlapping_neighbours_without_replacing_own_pins(self):
        class FakeRegion:
            def __init__(self, rid, bounds_m, lock):
                self.id = rid
                self.bounds_m = bounds_m
                self.origin_e = 0.0
                self.origin_n = 0.0
                self._lock = lock

            def read_lock(self):
                return self._lock

        target = FakeRegion(
            "target-1944", (0.0, 0.0, 16000.0, 16000.0),
            {"osm": [{"region": "state-a", "file": "state-a-pin1.osm.pbf", "bytes": 1, "sha256": "a"}]})
        near = FakeRegion(
            "near-1944", (8000.0, 0.0, 24000.0, 16000.0),
            {"osm": [
                {"region": "state-a", "file": "state-a-pin2.osm.pbf", "bytes": 2, "sha256": "b"},
                {"region": "state-b", "file": "state-b-pin2.osm.pbf", "bytes": 3, "sha256": "c"},
            ]})
        far = FakeRegion(
            "far-1944", (50000.0, 0.0, 66000.0, 16000.0),
            {"osm": [{"region": "state-c", "file": "state-c.osm.pbf", "bytes": 4, "sha256": "d"}]})
        theatres = {r.id: r for r in (target, near, far)}

        with (mock.patch("build_waterways.load_registry", return_value=list(theatres)),
              mock.patch("build_waterways.load_theatre", side_effect=lambda rid: theatres[rid])):
            own_only = collect_extract_entries([target], box(*target.bounds_m), include_neighbours=False)
            self.assertEqual(list(own_only), ["state-a-pin1.osm.pbf"])
            with_neighbours = collect_extract_entries([target], box(*target.bounds_m), include_neighbours=True)
            self.assertEqual(list(with_neighbours), ["state-a-pin1.osm.pbf", "state-b-pin2.osm.pbf"])

    def test_cross_border_oxbow_with_shared_extracts_eliminates_tile_seam(self):
        # Region West owns x < 8000 (tile 0,0) and West's extract stops at x = 8000,
        # while a border lake crosses x = 8000 into tile (1,0) owned by East.
        oxbow = box(7900, 1000, 8200, 1450)
        east_channel = box(8100, 2000, 9000, 2100)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            west_dir, east_dir = root / "west", root / "east"
            west_dir.mkdir()
            east_dir.mkdir()
            # Without neighbour extracts on East: East only sees east_channel, leaving a 450 m seam.
            write_tiles(west_dir, box(0, 0, 16000, 8000), [], [oxbow], [50.0], [], [],
                        lambda x, y: 50.0, ownership=box(0, 0, 8000, 8000))
            write_tiles(east_dir, box(0, 0, 16000, 8000), [], [east_channel], [50.0], [], [],
                        lambda x, y: 50.0, ownership=box(8000, 0, 16000, 8000))
            left = edges(west_dir / "0_0.water")[0, 8000]
            right = edges(east_dir / "1_0.water")[0, 0]
            gaps = spans((a, b) for a, b, st, _ in seam(left, right, [(0, 8000)]) if st[0] != st[1])
            self.assertEqual([round(g, 1) for g in gaps], [450.0])

            # With neighbour extracts included on East: East has the full cross-border footprint.
            east_fixed = root / "east_fixed"
            east_fixed.mkdir()
            write_tiles(east_fixed, box(0, 0, 16000, 8000), [], [oxbow, east_channel], [50.0, 50.0],
                        [], [], lambda x, y: 50.0, ownership=box(8000, 0, 16000, 8000))
            right_fixed = edges(east_fixed / "1_0.water")[0, 0]
            sections = list(seam(left, right_fixed, [(0, 8000)]))
            self.assertFalse(any(st[0] != st[1] for _, _, st, _ in sections))
            self.assertEqual(max(dz for _, _, _, dz in sections), 0.0)

    def test_clipped_lake_boundary_vertex_keeps_lake_height_within_geos_rounding(self):
        # Diagonal lake crossing y = 8000 whose clipped intersection vertex sits
        # slightly outside the unclipped polygon due to float64 rounding (as seen
        # at Rhine (79,5)/(79,6) where Michelsbach 1.2 km away overrode the corner).
        lake = Polygon([
            (1000.123456789, 7653.56170996092),
            (1517.345678912, 8243.02993114572),
            (2000.0, 8243.02993114572),
            (1811.712345678, 7653.56170996092),
        ])
        south_chain = ("Stream", 10, 1, 2, [(2200.0, 7500.0), (2200.0, 7900.0)], [0, 1], set())
        north_chain = ("Stream", 10, 3, 4, [(2200.0, 8100.0), (2200.0, 8500.0)], [0, 1], set())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            south = root / "south"
            north = root / "north"
            south.mkdir()
            north.mkdir()
            # Give the nearby stream different clipped heights in south vs north.
            write_tiles(south, box(0, 0, 8000, 16000), [], [lake], [100.12],
                        [south_chain], [103.60, 103.60], lambda x, y: 100.0,
                        ownership=box(0, 0, 8000, 8000))
            write_tiles(north, box(0, 0, 8000, 16000), [], [lake], [100.12],
                        [north_chain], [108.40, 108.40], lambda x, y: 100.0,
                        ownership=box(0, 8000, 8000, 16000))
            va, _ = read_tile(south / "0_0.water")
            vb, _ = read_tile(north / "0_1.water")
            left = edges(south / "0_0.water")[1, 8000]
            right = edges(north / "0_1.water")[1, 0]
            sections = list(seam(left, right, [(0, 8000)]))
            self.assertFalse(any(st[0] != st[1] for _, _, st, _ in sections))
            self.assertEqual(max(dz for _, _, _, dz in sections), 0.0)
            for v in (va, vb):
                lake_heights = [float(h) for x, _, h in v if x < 2100.0]
                self.assertTrue(lake_heights)
                self.assertTrue(all(abs(h - 100.12) < 1e-3 for h in lake_heights))

    def test_lake_dem_spike_does_not_lift_intersecting_lowland_channel(self):
        nodes = {1: (0, 0), 2: (100, 0), 3: (200, 0)}
        ways = [([1, 2], "Canal", 12), ([2, 3], "Canal", 12)]
        pond = box(80, -50, 120, 50)

        def dem(x, y):
            # Pond centre hits a 16.5 m bridge/building spike while the canal is 1 m.
            return 16.5 if 90 <= x <= 110 else 1.0

        chains, heights, lakes = build_profiles(nodes, ways, [pond], dem)
        self.assertLessEqual(lakes[0], 2.2)
        self.assertLessEqual(max(heights[i] for i in chains[0][5]), 2.2)

    def test_merge_water_configs_combines_multiple_regions_without_changing_single_region(self):
        class Region:
            def __init__(self, water):
                self.config = {"water": water} if water is not None else {}

        self.assertEqual(merge_water_configs([Region(None)]), {})
        single = {"drop_reservoirs": True, "exclude_names": ["A"]}
        self.assertEqual(merge_water_configs([Region(None), Region(single)]), single)
        merged = merge_water_configs([
            Region({"drop_reservoirs": True, "allow_depressions": True,
                    "exclude_names": ["A", "B"], "exclude_way_names": ["W1"]}),
            Region({"drop_reservoirs": True, "keep_reservoir_names": ["K1"],
                    "exclude_names": ["B", "C"], "exclude_way_names": ["W2"]}),
        ])
        self.assertTrue(merged["drop_reservoirs"])
        self.assertTrue(merged["allow_depressions"])
        self.assertEqual(merged["keep_reservoir_names"], ["K1"])
        self.assertEqual(merged["exclude_names"], ["A", "B", "C"])
        self.assertEqual(merged["exclude_way_names"], ["W1", "W2"])

    def test_depression_aware_sampler_preserves_deep_inland_basins_and_keeps_coastal_floor(self):
        class FakeDem:
            def __init__(self, values):
                self._values = values

            def __call__(self, x, y):
                raw = self.raw_sample(x, y)
                return 0.0 if raw <= 0.0 else raw

            def raw_sample(self, x, y):
                return self._values[(x, y)]

        # Tile (0,0) has coastline; tile (2,0) is inland (>8 km east of coastline).
        coast = [LineString([(1000, 0), (1000, 8000)])]
        dem = FakeDem({
            (4000, 4000): -2.0,     # coastal lagoon near Mediterranean
            (20000, 4000): -44.0,   # inland Lake Qarun depression
            (21000, 4000): -1.0,    # shallow inland noise above -3 m threshold
            (22000, 4000): 15.0,    # normal inland river
        })
        sampler = DepressionAwareSampler(dem, coast, coast_buffer_m=8000)
        self.assertAlmostEqual(surface_height(sampler, 4000, 4000), 0.32)
        self.assertAlmostEqual(surface_height(sampler, 20000, 4000), -43.88)
        self.assertAlmostEqual(surface_height(sampler, 21000, 4000), 0.32)
        self.assertAlmostEqual(surface_height(sampler, 22000, 4000), 15.12)
        # Default behaviour without DepressionAwareSampler stays clamped at +0.32 m.
        self.assertAlmostEqual(surface_height(dem, 20000, 4000), 0.32)

    def test_north_africa_water_configs_exclude_post_1944_projects_and_keep_1944_water(self):
        regions = [load_theatre(rid) for rid in (
            "egypt-delta-1944", "libya-1944", "tunisia-1944", "algeria-morocco-1944"
        )]
        merged = merge_water_configs(regions)
        self.assertTrue(merged["drop_reservoirs"])
        self.assertTrue(merged["allow_depressions"])

        # Excluded post-1944 features
        self.assertTrue(water_excluded({"water": "reservoir", "name": "سد سيدي سالم"}, merged))
        self.assertTrue(water_excluded({"water": "reservoir", "name": "Barrage Al Wahda"}, merged))
        self.assertTrue(water_excluded({"water": "lake", "name": "بحيرة وادى الريان السفلى"}, merged))
        self.assertTrue(water_excluded({"water": "lake", "name": "Barrage Bin el Ouidane"}, merged))
        self.assertTrue(water_excluded({"natural": "water", "name": "Barrage Al Massira سد المسيرة"}, merged))
        self.assertTrue(water_excluded({"water": "lagoon", "name": "مارينا العلمين"}, merged))
        self.assertTrue(waterway_excluded({"waterway": "canal", "name": "قناة السويس الجديدة"}, merged))
        self.assertTrue(waterway_excluded({"waterway": "canal", "name": "New Delta Canal"}, merged))
        self.assertTrue(waterway_excluded({"waterway": "canal", "name": "Peace Canal"}, merged))

        # Kept 1944 features
        self.assertFalse(water_excluded({"water": "lake", "name": "بحيرة قارون"}, merged))
        self.assertFalse(water_excluded({"water": "lake", "name": "البحيرة المرة الكبرى"}, merged))
        self.assertFalse(water_excluded({"water": "lake", "name": "بحيرة المنزلة"}, merged))
        self.assertFalse(water_excluded({"water": "lake", "name": "بحيرة تونس"}, merged))
        self.assertFalse(water_excluded({"water": "reservoir", "name": "Barrage de Ghrib"}, merged))
        self.assertFalse(water_excluded({"water": "reservoir", "name": "سد الكبير"}, merged))
        self.assertFalse(waterway_excluded({"waterway": "canal", "name": "قناة السويس"}, merged))
        self.assertFalse(waterway_excluded({"waterway": "river", "name": "نهر النيل"}, merged))
        self.assertFalse(waterway_excluded({"waterway": "river", "name": "وادي مجردة"}, merged))

    def test_inject_historical_reservoirs_adds_valid_lakes(self):
        cfg = {
            "historical_reservoirs": [
                {
                    "name": "Lac de Vezins",
                    "coordinates": [
                        [-1.25, 48.55],
                        [-1.24, 48.55],
                        [-1.24, 48.56],
                        [-1.25, 48.56],
                        [-1.25, 48.55],
                    ],
                }
            ]
        }
        lakes = []
        extent = box(-2_000_000, -2_000_000, 2_000_000, 2_000_000)
        added = inject_historical_reservoirs(cfg, extent, lakes)
        self.assertEqual(added, 1)
        self.assertEqual(len(lakes), 1)
        self.assertGreater(lakes[0].area, 10_000)
        self.assertEqual(inject_historical_reservoirs({}, extent, []), 0)
