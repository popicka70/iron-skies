"""Unit tests for the world-structures pipeline (spec 0009).

Run: python3 -m unittest discover -s tests/python
Needs numpy and shapely; no network, PBF or GHSL data.
"""

from __future__ import annotations

import copy
import json
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

from shapely.geometry import Polygon  # noqa: E402

import build_structures as bs  # noqa: E402
import check_structures as cs  # noqa: E402
import landmarks as lm  # noqa: E402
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

    def test_box_over_the_plausibility_cap_is_split(self):
        # A 504 x 85 m works building becomes two boxes, each under 400 m
        # (spec 0010 P4c: the R02 checker caps a record length at 400 m).
        boxes, score = bs.decompose(rect(0, 0, 504, 85))
        self.assertEqual(len(boxes), 2)
        self.assertLessEqual(max(box.length for box in boxes),
                             bs.MAX_OBB_LENGTH_M)
        self.assertGreater(score, bs.OBB_MIN_FILL)

    def test_three_boxes_may_still_be_too_long_so_records_extrude(self):
        # 913 m cannot fit three <=400 m boxes; generate_records must emit the
        # pre-triangulated extrusion instead of a >400 m record.
        polygon = rect(0, 0, 913, 11)
        boxes, _score = bs.decompose(polygon)
        self.assertGreater(max(b.length for b in boxes), bs.MAX_OBB_LENGTH_M)
        theatre = sc.Theatre(
            id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING, bounds_m=(-8000.0, -8000.0, 8000.0, 8000.0),
            tier="A", config={}, lock_path=Path("structures.lock.json"))
        fp = footprint(polygon, {"building": "barn"})
        cells, _archetypes, fits, _first, _towers = bs.generate_records(
            theatre, [fp], DEFAULTS, ROOF_TAGS, lambda east, north: 10.0)
        cell = cells[(0, 0)]
        self.assertEqual(cell.records, [])
        self.assertEqual(len(cell.meshes), 1)
        self.assertEqual(fits["extruded"], 1)

    def test_multipart_part_centre_is_clamped_to_the_checker_slack(self):
        # A 3-box part of a building on a cell edge must stay within the
        # validator's 150 m overhang (the R10 cell 604,-6 case).
        self.assertEqual(bs.clamp_part_local(-153.9, 2000.0), -150.0)
        self.assertEqual(bs.clamp_part_local(2150.0, 2000.0), 2150.0)
        self.assertEqual(bs.clamp_part_local(2300.0, 2000.0), 2150.0)
        self.assertEqual(bs.CELL_EDGE_SLACK_M, cs.EDGE_SLACK_M)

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

    def test_triangulation_repairs_a_self_intersecting_piece(self):
        # A merged far-LOD block piece can be a bowtie after a buffer/union (a
        # cadastre duplicate); GEOS refuses to triangulate it. The repair must
        # return a usable mesh instead of failing the tile.
        bowtie = Polygon([(0, 0), (20, 20), (20, 0), (0, 20)])
        self.assertFalse(bowtie.is_valid)
        rings, triangles = bs.triangulate(bowtie)
        self.assertGreaterEqual(len(triangles), 1)
        self.assertGreaterEqual(len(rings[0]), 3)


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


class EraModernRuleTests(unittest.TestCase):
    """Spec 0009 item 5: post-war slabs and modern halls (data-driven, opt-in)."""

    def era_without(self, key):
        import copy
        era = copy.deepcopy(ERA)
        era["drop"].pop(key, None)
        return era

    def slab(self, tags=None, length=70.0, width=12.0, core="city",
             distance=5000.0, **kwargs):
        return footprint(rect(0, 0, length, width), tags or {"building": "apartments"},
                         ghsl=1.0, core_kind=core, core_distance=distance, **kwargs)

    def hall(self, tags=None, length=55.0, width=50.0, landuse=("industrial",),
             **kwargs):
        return footprint(rect(0, 0, length, width),
                         tags or {"building": "yes"}, ghsl=1.0,
                         landuse_kinds=landuse, **kwargs)

    def test_mapped_height_catches_a_tower_without_levels(self):
        # Paris La Défense/Créteil: a few post-war towers carry a height but no
        # building:levels. The optional min_height_m branch drops them.
        import copy
        era = copy.deepcopy(ERA)
        era["drop"]["modern_slabs"]["min_height_m"] = 30
        tower = self.slab({"building": "apartments", "height": "100"},
                          length=42.0, width=24.0)
        self.assertEqual(bs.drop_reason(tower, era), "slab")
        low = self.slab({"building": "apartments", "height": "20"},
                        length=42.0, width=24.0)
        self.assertIsNone(bs.drop_reason(low, era))
        inside = self.slab({"building": "apartments", "height": "100"},
                           length=42.0, width=24.0, distance=500.0)
        self.assertIsNone(bs.drop_reason(inside, era))
        # Without the key, the height alone is not a slab.
        self.assertIsNone(bs.drop_reason(tower, ERA))

    def test_long_apartment_bar_outside_core_is_a_slab(self):
        self.assertEqual(bs.drop_reason(self.slab(), ERA), "slab")

    def test_long_apartment_bar_inside_core_is_kept(self):
        self.assertIsNone(bs.drop_reason(self.slab(distance=500.0), ERA))

    def test_long_residential_house_needs_levels(self):
        # 60-90 m only counts with building:levels >= min_levels ...
        self.assertIsNone(bs.drop_reason(
            self.slab({"building": "yes"}, length=70.0, width=14.0), ERA))
        self.assertEqual(bs.drop_reason(
            self.slab({"building": "yes", "building:levels": "5"},
                      length=70.0, width=14.0), ERA), "slab")
        self.assertIsNone(bs.drop_reason(
            self.slab({"building": "yes", "building:levels": "4"},
                      length=70.0, width=14.0), ERA))

    def test_very_long_block_is_a_slab_without_levels(self):
        self.assertEqual(bs.drop_reason(
            self.slab({"building": "yes"}, length=100.0, width=14.0), ERA), "slab")

    def test_heritage_apartment_is_kept_before_the_slab_rule(self):
        self.assertIsNone(bs.drop_reason(
            self.slab({"building": "apartments", "heritage": "3"}), ERA))

    def test_schottisch_keeps_airfield_buildings_outside_the_ghsl_mask(self):
        # R19: RAF Leuchars/Kinloss hangars and East Fortune's control tower
        # are rural in 1975, so the GHSL mask would drop them after the hall
        # and slab rules had spared them. keep_tags/keep_building/
        # keep_name_contains on [ghsl] are data-driven; absent = off.
        era = copy.deepcopy(sc.load_era("schottisch"))
        for key in ("post_war_airports", "post_war_estates", "new_towns"):
            era["drop"].pop(key, None)
        hangar = footprint(rect(0, 0, 40, 25), {"building": "hangar"},
                           ghsl=0.0, settlement="rural")
        self.assertIsNone(bs.drop_reason(hangar, era))
        aeroway = footprint(rect(0, 0, 40, 25), {"building": "yes",
                                                 "aeroway": "hangar"},
                            ghsl=0.0, settlement="rural")
        self.assertIsNone(bs.drop_reason(aeroway, era))
        tower = footprint(rect(0, 0, 15, 12), {"building": "yes",
                                               "name": "Control Tower"},
                          ghsl=0.0, settlement="rural")
        self.assertIsNone(bs.drop_reason(tower, era))
        # Without the R19 keys the same rural hangar falls to the mask.
        england = copy.deepcopy(sc.load_era("englisch"))
        for key in ("post_war_airports", "post_war_estates", "new_towns"):
            england["drop"].pop(key, None)
        self.assertEqual(bs.drop_reason(hangar, england), "ghsl")
        self.assertEqual(bs.drop_reason(aeroway, england), "ghsl")

    def test_schottisch_osm_id_keep_list_is_data_driven(self):
        # A genuine 1944 hangar with no building class/name/date: the pinned
        # OSM way id is the only handle. Absent list = off (earlier regions
        # byte-identical).
        era = copy.deepcopy(sc.load_era("schottisch"))
        fp = footprint(rect(0, 0, 30, 20), {"building": "yes"},
                       ghsl=0.0, settlement="rural")
        fp.id = 2686376970 << 3
        self.assertIn(2686376970, era["keep"]["osm_ids"])
        self.assertIsNone(bs.drop_reason(fp, era))
        england = copy.deepcopy(sc.load_era("englisch"))
        for key in ("post_war_airports", "post_war_estates", "new_towns"):
            england["drop"].pop(key, None)
        self.assertEqual(bs.drop_reason(fp, england), "ghsl")

    def test_slab_rule_absent_is_off(self):
        self.assertIsNone(bs.drop_reason(self.slab(), self.era_without("modern_slabs")))

    def test_schottisch_keeps_period_hangars_out_of_modern_slabs(self):
        # R19: a long wartime hangar mapped `building=yes` (East Fortune,
        # Leuchars, Kinloss) is not a 1960s slab. The escape is data
        # (keep_tags/keep_name_contains on modern_slabs); absent key = off, so
        # R11 and earlier regions keep the old output.
        era = copy.deepcopy(sc.load_era("schottisch"))
        for key in ("post_war_airports", "post_war_estates", "new_towns"):
            era["drop"].pop(key, None)
        hangar = self.slab({"building": "yes", "aeroway": "hangar"},
                           length=100.0, width=30.0)
        self.assertIsNone(bs.drop_reason(hangar, era))
        works = self.slab({"building": "yes", "name": "John Brown Fitting Shop"},
                          length=100.0, width=30.0)
        self.assertIsNone(bs.drop_reason(works, era))
        unnamed = self.slab({"building": "yes"}, length=100.0, width=30.0)
        self.assertEqual(bs.drop_reason(unnamed, era), "slab")
        # No table keys in the reference era: the same hangar is a slab.
        self.assertEqual(bs.drop_reason(hangar, ERA), "slab")
        self.assertNotIn("keep_tags", ERA["drop"]["modern_slabs"])

    def test_large_hall_in_industrial_landuse_is_dropped(self):
        self.assertEqual(bs.drop_reason(self.hall(), ERA), "halls")

    def test_hall_below_area_threshold_is_kept(self):
        self.assertIsNone(bs.drop_reason(self.hall(width=40.0), ERA))  # 2,200 m2

    def test_tagged_hall_outside_a_zone_is_dropped(self):
        self.assertEqual(bs.drop_reason(
            self.hall({"building": "industrial"}, landuse=(), length=60.0), ERA),
            "halls")

    def test_railway_and_port_buildings_are_kept(self):
        self.assertIsNone(bs.drop_reason(
            self.hall({"building": "warehouse", "railway": "goods_shed"}), ERA))
        self.assertIsNone(bs.drop_reason(
            self.hall({"building": "warehouse"}, landuse=("port",)), ERA))
        self.assertIsNone(bs.drop_reason(
            self.hall({"building": "warehouse"}, landuse=("railway",)), ERA))

    def test_named_mill_or_station_is_kept(self):
        for name in ("Moulin de Clopée", "Ancienne Gare", "Usine des Aciers"):
            with self.subTest(name=name):
                self.assertIsNone(bs.drop_reason(
                    self.hall({"building": "warehouse", "name": name}), ERA))

    def test_modern_works_without_a_start_date_is_dropped(self):
        # Factem (Bayeux ZA, 4,086 m2) is building=yes + man_made=works with no
        # start_date; a 1944 works is already kept by [keep] max_start_date.
        self.assertEqual(bs.drop_reason(
            self.hall({"building": "yes", "man_made": "works", "name": "Factem"}),
            ERA), "halls")

    def test_old_works_start_date_is_kept_by_keep_rules(self):
        self.assertIsNone(bs.drop_reason(
            self.hall({"building": "yes", "man_made": "works",
                       "start_date": "1913"}), ERA))

    def test_hall_rule_absent_is_off(self):
        self.assertIsNone(bs.drop_reason(self.hall(), self.era_without("modern_halls")))

    def test_englisch_keeps_period_hangars_and_works_out_of_modern_halls(self):
        # R11: a wartime hangar carries `aeroway`, and the named 1944 works
        # (Rolls-Royce Derby, Castle Bromwich, Don Valley, Barrow, Liverpool
        # docks) must not be dropped as modern business-park halls. The escapes
        # are data (keep_tags/keep_name_contains), so R04's england era keeps
        # the same hangar as a hall: absent key = off, earlier bundles unchanged.
        era = copy.deepcopy(sc.load_era("englisch"))
        era["drop"].pop("post_war_airports", None)
        era["drop"].pop("post_war_estates", None)
        era["drop"].pop("new_towns", None)
        for tags in (
                {"building": "hangar", "aeroway": "hangar"},
                {"building": "yes", "aeroway": "hangar"},
                {"building": "yes", "name": "Rolls-Royce Derby works"},
                {"building": "yes", "name": "Castle Bromwich Works"},
                {"building": "yes", "name": "Don Valley Steelworks"},
                {"building": "yes", "name": "Barrow Shipyard"},
                {"building": "yes", "name": "Albert Dock warehouse"}):
            with self.subTest(tags=tags):
                self.assertIsNone(bs.drop_reason(self.hall(tags), era))
        self.assertEqual(bs.drop_reason(self.hall({"building": "industrial"}), era),
                         "halls")
        self.assertEqual(bs.drop_reason(
            self.hall({"building": "yes", "aeroway": "hangar"}),
            sc.load_era("england")), "halls")

    def test_landuse_drop_list_is_data_driven(self):
        # Retail/commercial polygons still drop every building (the pre-existing
        # rule); industrial landuse no longer drops small period buildings.
        retail = self.hall({"building": "yes"}, length=12.0, width=9.0,
                           landuse=("retail",))
        self.assertEqual(bs.drop_reason(retail, ERA), "landuse")
        small = self.hall({"building": "yes"}, length=12.0, width=9.0,
                          landuse=("industrial",))
        self.assertIsNone(bs.drop_reason(small, ERA))

    def test_bunker_pens_escape_the_modern_rules_in_the_new_eras(self):
        # The four 1944 U-boat bases are huge concrete halls in port/industrial
        # zones. `building=bunker` / `man_made=bunker` is a period tag, so the
        # new eras keep them before the slab/hall rules run. A 200 x 80 m
        # `building=bunker` in an industrial zone is a hall candidate otherwise.
        bunker = {"building": "bunker", "man_made": "bunker",
                  "military": "bunker"}
        for name in ("bretagne", "loire"):
            with self.subTest(era=name):
                era = sc.load_era(name)
                self.assertIsNone(bs.drop_reason(
                    self.hall(bunker), era))
                self.assertIsNone(bs.drop_reason(
                    self.hall({"building": "yes", "man_made": "bunker"}), era))
                self.assertIsNone(bs.drop_reason(
                    self.hall({"building": "yes", "military": "bunker"}), era))

    def test_bunker_escape_is_data_only_and_earlier_eras_are_unchanged(self):
        # Absent the new list entries, the earlier era files still drop the same
        # bunker as a modern hall (the "absent key = off" rule: R01-R21 bundles
        # stay byte-identical).
        bunker = {"building": "bunker", "man_made": "bunker",
                  "military": "bunker"}
        for name in ("normandy", "nord", "lorraine"):
            with self.subTest(era=name):
                era = sc.load_era(name)
                self.assertEqual(bs.drop_reason(self.hall(bunker), era), "halls")
                self.assertEqual(bs.drop_reason(
                    self.hall({"building": "yes", "military": "bunker"}), era),
                    "halls")

    def test_sueddeutsch_keeps_the_r10_works_bunkers_and_flak_towers(self):
        # R10: Schweinfurt/Regensburg/Augsburg armament works, the Nuremberg
        # party buildings, the Vienna flak towers and the alpine bunkers are
        # period fabric. A named hall, `man_made=works`, a `building=bunker`/
        # `flak_tower` or `military=bunker`/`flak_tower` must escape the slab
        # and hall rules; an unnamed modern hall in the same zone still drops.
        era = sc.load_era("sueddeutsch")
        # The site circles need projection; this test is about the keep tags,
        # so use the same era without the two circle tables.
        era = copy.deepcopy(era)
        era["drop"].pop("post_war_estates", None)
        era["drop"].pop("post_war_airports", None)
        for tags in ({"building": "industrial", "man_made": "works"},
                     {"building": "yes", "name": "Kugelfischer"},
                     {"building": "yes", "name": "Messerschmitt Werk"},
                     {"building": "yes", "name": "Reichsparteitag Kongresshalle"},
                     {"building": "flak_tower"},
                     {"building": "yes", "military": "flak_tower"},
                     {"building": "yes", "military": "bunker"},
                     {"building": "bunker"}):
            with self.subTest(tags=tags):
                self.assertIsNone(bs.drop_reason(self.hall(tags), era))
        # The rule still removes a plain post-war hall in an industrial zone.
        self.assertEqual(bs.drop_reason(
            self.hall({"building": "industrial"}, landuse=()), era), "halls")
        # Absent keys = off: the same tower is a hall candidate in Normandy.
        self.assertEqual(bs.drop_reason(
            self.hall({"building": "flak_tower"}), sc.load_era("normandy")),
            "halls")

    def test_norddeutsch_flak_towers_and_bunkers_escape_the_modern_rules(self):
        # R09: Hamburg's Elbe II/Fink II pens and the Berlin/Hamburg flak
        # towers are huge concrete masses in port/industrial zones. 1944 OSM
        # tags them `building=bunker|flak_tower`, `man_made=bunker` or
        # `military=bunker|flak_tower`; all must be kept before the slab/hall
        # rules, like the R08 U-boat pens.
        era = sc.load_era("norddeutsch")
        for tags in ({"building": "bunker"},
                     {"building": "flak_tower"},
                     {"building": "yes", "military": "bunker"},
                     {"building": "yes", "military": "flak_tower"},
                     {"building": "yes", "man_made": "bunker"}):
            with self.subTest(tags=tags):
                self.assertIsNone(bs.drop_reason(self.hall(tags), era))
        # The same plain flak tower is still a hall candidate in an era without
        # the R09 keep lists (absent key = off).
        self.assertEqual(bs.drop_reason(
            self.hall({"building": "flak_tower"}), sc.load_era("normandy")),
            "halls")
        # A 1944 works is period fabric too (VW Wolfsburg, Salzgitter,
        # Peenemünde, Kiel Germaniawerft), even when OSM gives no start_date.
        self.assertIsNone(bs.drop_reason(
            self.hall({"building": "industrial", "man_made": "works"}), era))


    def test_mitteldeutsch_keeps_named_works_out_of_modern_halls(self):
        # R22: the 1944 synthetic-fuel and aircraft works are large
        # `building=yes|industrial` halls in industrial landuse, so the modern-
        # hall rule would remove them. The escapes are data (keep_name_contains
        # on modern_halls); absent key = off for the earlier regions.
        era = copy.deepcopy(sc.load_era("mitteldeutsch"))
        for key in ("post_war_airports", "post_war_estates", "new_towns"):
            era["drop"].pop(key, None)
        for name in ("Leuna works", "Buna", "Brabag Tröglitz", "Böhlen",
                     "Erla Flugzeugwerk", "ATG Leipzig", "Junkers",
                     "Henschel", "Fieseler", "Merck"):
            with self.subTest(name=name):
                self.assertIsNone(bs.drop_reason(
                    self.hall({"building": "yes", "name": name}), era))
        self.assertEqual(
            bs.drop_reason(self.hall({"building": "industrial"}), era), "halls")
        # R01's normandy era has the same hall rule without the R22 names.
        self.assertEqual(bs.drop_reason(
            self.hall({"building": "yes", "name": "Leuna works"}), ERA), "halls")

    def test_mitteldeutsch_keeps_works_and_hangars_out_of_modern_slabs(self):
        # A long `building=yes` works hall or an `aeroway=hangar` is not a GDR
        # Plattenbau. The escape is data (keep_tags/keep_name_contains on
        # modern_slabs); absent key = off, so earlier bundles are unchanged.
        era = copy.deepcopy(sc.load_era("mitteldeutsch"))
        for key in ("post_war_airports", "post_war_estates", "new_towns"):
            era["drop"].pop(key, None)
        works = self.slab({"building": "yes", "name": "Junkers Halle"},
                          length=100.0, width=30.0)
        hangar = self.slab({"building": "yes", "aeroway": "hangar"},
                           length=100.0, width=30.0)
        unnamed = self.slab({"building": "yes"}, length=100.0, width=30.0)
        self.assertIsNone(bs.drop_reason(works, era))
        self.assertIsNone(bs.drop_reason(hangar, era))
        self.assertEqual(bs.drop_reason(unnamed, era), "slab")
        self.assertEqual(bs.drop_reason(hangar, ERA), "slab")
        self.assertNotIn("keep_tags", ERA["drop"]["modern_slabs"])

    def test_mitteldeutsch_keeps_period_airfields_outside_the_ghsl_mask(self):
        # R22 reuses R19's data-driven [ghsl] escapes so the 1944 airfield and
        # works fabric that is rural in 1975 is not removed by the mask.
        era = copy.deepcopy(sc.load_era("mitteldeutsch"))
        for key in ("post_war_airports", "post_war_estates", "new_towns"):
            era["drop"].pop(key, None)
        hangar = footprint(rect(0, 0, 40, 25), {"building": "hangar"},
                           ghsl=0.0, settlement="rural")
        aeroway = footprint(rect(0, 0, 40, 25),
                            {"building": "yes", "aeroway": "hangar"},
                            ghsl=0.0, settlement="rural")
        works = footprint(rect(0, 0, 40, 25),
                          {"building": "yes", "name": "Leuna works"},
                          ghsl=0.0, settlement="rural")
        for fp in (hangar, aeroway, works):
            self.assertIsNone(bs.drop_reason(fp, era))
        # Without the R22 keys the same rural hangar falls to the mask.
        self.assertEqual(bs.drop_reason(hangar, ERA), "ghsl")
        self.assertEqual(bs.drop_reason(aeroway, ERA), "ghsl")


class PostWarHeritageTests(unittest.TestCase):
    """Spec 0010 R07: modern heritage-listed towers (data-driven, opt-in)."""

    def era_with(self):
        era = copy.deepcopy(ERA)
        era["drop"]["post_war_heritage"] = {
            "min_levels": 5,
            "min_height_m": 30,
            "building": ["office", "government", "commercial", "apartments", "yes"],
            "keep_building": ["church", "farm"],
            "site": [{"name": "Bonn", "east_m": 0.0, "north_m": 0.0,
                      "radius_m": 500.0}],
        }
        return era

    def test_heritage_highrise_inside_the_site_is_dropped(self):
        fp = footprint(rect(0, 0, 40, 25),
                       {"building": "government", "heritage": "yes",
                        "building:levels": "30"})
        self.assertEqual(bs.drop_reason(fp, self.era_with()), "post_war_heritage")
        # The same footprint is protected by [keep] without the table.
        self.assertIsNone(bs.drop_reason(fp, ERA))

    def test_mapped_height_catches_a_tower_without_levels(self):
        fp = footprint(rect(0, 0, 30, 30),
                       {"building": "office", "heritage": "yes", "height": "115"})
        self.assertEqual(bs.drop_reason(fp, self.era_with()), "post_war_heritage")

    def test_low_period_heritage_building_is_kept(self):
        fp = footprint(rect(0, 0, 30, 18),
                       {"building": "yes", "historic": "yes", "building:levels": "2"})
        self.assertIsNone(bs.drop_reason(fp, self.era_with()))

    def test_highrise_outside_the_site_is_kept(self):
        fp = footprint(rect(2000, 0, 40, 25),
                       {"building": "government", "heritage": "yes",
                        "building:levels": "30"})
        self.assertIsNone(bs.drop_reason(fp, self.era_with()))

    def test_non_heritage_highrise_is_not_caught_by_this_rule(self):
        # 5 storeys is above the table's min_levels but below max_levels 6, so
        # only the heritage rule could drop it; without a heritage tag it stays.
        fp = footprint(rect(0, 0, 40, 25),
                       {"building": "government", "building:levels": "5"}, ghsl=1.0)
        self.assertIsNone(bs.drop_reason(fp, self.era_with()))

    def test_keep_building_is_protected(self):
        fp = footprint(rect(0, 0, 30, 18),
                       {"building": "church", "heritage": "yes",
                        "building:levels": "6"})
        self.assertIsNone(bs.drop_reason(fp, self.era_with()))

    def test_absent_table_is_off(self):
        self.assertIsNone(bs.drop_reason(
            footprint(rect(0, 0, 40, 25),
                      {"building": "government", "heritage": "yes",
                       "building:levels": "30"}), ERA))


class DropOsmIdTests(unittest.TestCase):
    """Opt-in `[drop] osm_ways` and `[drop] osm_relations` (spec 0010)."""

    @staticmethod
    def way_fp(way_id: int, tags=None, *, ring: int = 0, area_side: float = 20.0,
               **kwargs):
        kwargs.setdefault("ghsl", 1.0)
        fp = footprint(rect(0, 0, area_side, area_side), tags or {"building": "yes"},
                       **kwargs)
        fp.id = ((way_id << 1) << 3) | ring
        return fp

    @staticmethod
    def rel_fp(rel_id: int, tags=None, *, ring: int = 0, area_side: float = 20.0,
               **kwargs):
        kwargs.setdefault("ghsl", 1.0)
        fp = footprint(rect(0, 0, area_side, area_side), tags or {"building": "yes"},
                       **kwargs)
        fp.id = (((rel_id << 1) | 1) << 3) | ring
        return fp

    def test_footprint_osm_source_decodes_way_and_relation_ids_across_rings(self):
        for ring in range(8):
            way_fp_id = ((27830307 << 1) << 3) | ring
            rel_fp_id = (((27830307 << 1) | 1) << 3) | ring
            self.assertEqual(bs.footprint_osm_source(way_fp_id), ("way", 27830307))
            self.assertEqual(bs.footprint_osm_source(rel_fp_id), ("relation", 27830307))

    def test_osm_way_drops_matching_way_only(self):
        era = copy.deepcopy(ERA)
        era["drop"]["osm_ways"] = [123456]
        for ring in (0, 3):
            self.assertEqual(
                bs.drop_reason(self.way_fp(123456, ring=ring), era), "osm_way")
        # Same numeric id as a relation must not match osm_ways.
        self.assertIsNone(bs.drop_reason(self.rel_fp(123456), era))
        # Unlisted way is unaffected.
        self.assertIsNone(bs.drop_reason(self.way_fp(654321), era))

    def test_osm_relation_drops_matching_relation_only(self):
        era = copy.deepcopy(ERA)
        era["drop"]["osm_relations"] = [98765]
        for ring in (0, 2):
            self.assertEqual(
                bs.drop_reason(self.rel_fp(98765, ring=ring), era), "osm_relation")
        # Same numeric id as a closed way must not match osm_relations.
        self.assertIsNone(bs.drop_reason(self.way_fp(98765), era))
        self.assertIsNone(bs.drop_reason(self.rel_fp(56789), era))

    def test_absent_or_empty_lists_are_off(self):
        fp_way = self.way_fp(27830307, {"building": "yes", "amenity": "place_of_worship"})
        fp_rel = self.rel_fp(3000, {"building": "yes"})
        self.assertNotIn("osm_ways", ERA["drop"])
        self.assertNotIn("osm_relations", ERA["drop"])
        self.assertIsNone(bs.drop_reason(fp_way, ERA))
        self.assertIsNone(bs.drop_reason(fp_rel, ERA))
        empty = copy.deepcopy(ERA)
        empty["drop"]["osm_ways"] = []
        empty["drop"]["osm_relations"] = []
        self.assertIsNone(bs.drop_reason(fp_way, empty))
        self.assertIsNone(bs.drop_reason(fp_rel, empty))

    def test_beats_keep_rules_and_keep_osm_ids(self):
        era = copy.deepcopy(ERA)
        era["drop"]["osm_ways"] = [424242]
        era["drop"]["osm_relations"] = [535353]
        # Even if the exact area id is also in [keep] osm_ids, [drop] wins.
        era["keep"]["osm_ids"] = [424242 << 1, (535353 << 1) | 1]
        for tags in (
            {"building": "yes", "amenity": "place_of_worship"},
            {"building": "church"},
            {"building": "yes", "historic": "memorial"},
            {"building": "yes", "heritage": "yes"},
            {"building": "yes", "start_date": "1108"},
            {"building": "yes"},
        ):
            with self.subTest(tags=tags):
                self.assertEqual(bs.drop_reason(self.way_fp(424242, tags), era), "osm_way")
                self.assertEqual(
                    bs.drop_reason(self.rel_fp(535353, tags), era), "osm_relation")

    def test_order_relative_to_tiny_water_and_post_war_heritage(self):
        era = copy.deepcopy(ERA)
        era["drop"]["osm_ways"] = [77777]
        era["drop"]["post_war_heritage"] = {
            "min_levels": 5, "min_height_m": 30,
            "building": ["yes"], "keep_building": [],
            "site": [{"name": "test", "east_m": 0.0, "north_m": 0.0, "radius_m": 500.0}],
        }
        # Explicit osm_way beats post_war_heritage so diagnostics name the override.
        tall = self.way_fp(77777, {"building": "yes", "historic": "memorial", "height": "104.5"})
        self.assertEqual(bs.drop_reason(tall, era), "osm_way")
        # Tiny and 1944 water still run first.
        tiny = self.way_fp(77777, {"building": "yes"}, area_side=4.0)
        self.assertEqual(bs.drop_reason(tiny, era), "tiny")
        wet = self.way_fp(77777, {"building": "yes"}, water_reason="water_1944")
        self.assertEqual(bs.drop_reason(wet, era), "water_1944")

    def test_kyiv_st_michaels_dropped_and_refectory_kept_in_ruthenian(self):
        era = sc.load_era("ruthenian")
        cathedral = self.way_fp(27830307, {
            "building": "yes", "amenity": "place_of_worship",
            "name": "Михайлівський собор",
        })
        bell_tower = self.way_fp(514344711, {
            "building": "yes", "name": "Дзвінниця Михайлівського собору",
        })
        refectory = self.way_fp(53264541, {
            "building": "yes", "amenity": "place_of_worship",
            "name": "Трапезний храм Іоана Богослова",
        })
        self.assertEqual(bs.drop_reason(cathedral, era), "osm_way")
        self.assertEqual(bs.drop_reason(bell_tower, era), "osm_way")
        self.assertIsNone(bs.drop_reason(refectory, era))

    def test_brest_bayonet_obelisk_dropped_in_polisheast(self):
        era = copy.deepcopy(sc.load_era("polisheast"))
        theatre = sc.load_theatre("poland-east-1944")
        bs.prepare_era_sites(era, theatre)
        obelisk = self.way_fp(996636721, {
            "building": "yes", "historic": "memorial", "man_made": "obelisk",
            "height": "104.5", "name": "Штык-абеліск",
        }, area_side=5.2, ghsl=0.0, settlement="rural")
        self.assertEqual(bs.drop_reason(obelisk, era), "osm_way")
        without = copy.deepcopy(era)
        without["drop"].pop("osm_ways", None)
        # Without osm_ways, `historic=memorial` keeps it via [keep].
        self.assertIsNone(bs.drop_reason(obelisk, without))


class NorthAfricaAncientAndPlateauTests(unittest.TestCase):
    """Opt-in ancient/ruin drops, Giza/Saqqara plateau exclusions, and pyramid safeguard."""

    @staticmethod
    def way_fp(way_id: int, tags: dict, *, side: float = 40.0, **kwargs):
        kwargs.setdefault("ghsl", 1.0)
        fp = footprint(rect(0, 0, side, side), tags, **kwargs)
        fp.id = (way_id << 1) << 3
        return fp

    def test_northafrica_drops_unauthored_pyramids_ruins_temples_and_sites(self):
        era = copy.deepcopy(sc.load_era("northafrica"))
        era["drop"].pop("post_war_estates", None)
        cases = [
            ("historic", {"building": "yes", "historic": "archaeological_site"}, "drop_historic:archaeological_site"),
            ("temple", {"building": "temple", "historic": "temple"}, "drop_historic:temple"),
            ("ruins", {"building": "ruins", "historic": "ruins"}, "drop_historic:ruins"),
            ("pyramide", {"building": "pyramide", "roof:shape": "pyramidal"}, "drop_building:pyramide"),
            ("sphinx", {"building": "sphinx", "historic": "monument"}, "drop_building:sphinx"),
            ("tomb_pyramid", {"building": "yes", "historic": "tomb", "tomb": "pyramid"}, "drop_tomb:pyramid"),
            ("ancient_civ", {"building": "yes", "historic": "tomb", "historic:civilization": "ancient_egyptian"}, "drop_civ:ancient_egyptian"),
        ]
        for label, tags, expected in cases:
            with self.subTest(label=label):
                self.assertEqual(
                    bs.drop_reason(self.way_fp(123, tags), era), expected)
                # Absent keys in European reference era keep historic/ruins unchanged.
                self.assertIsNone(bs.drop_reason(self.way_fp(123, tags), ERA))

    def test_northafrica_preserves_cairo_qarafa_historic_tombs(self):
        era = copy.deepcopy(sc.load_era("northafrica"))
        era["drop"].pop("post_war_estates", None)
        qarafa = self.way_fp(1255595054, {"building": "yes", "historic": "tomb"}, side=10.0)
        self.assertIsNone(bs.drop_reason(qarafa, era))

    def test_northafrica_drops_giza_plateau_post_war_intruders_but_keeps_nazlet(self):
        from rasterio.warp import transform
        era = copy.deepcopy(sc.load_era("northafrica"))
        theatre = sc.load_theatre("egypt-delta-1944")
        bs.prepare_era_sites(era, theatre)

        def proj_fp(way_id: int, lat: float, lon: float, tags: dict):
            xs, ys = transform("EPSG:4326", theatre.crs, [lon], [lat])
            east, north = xs[0] - theatre.origin_e, ys[0] - theatre.origin_n
            fp = footprint(rect(east, north, 20.0, 20.0), tags, ghsl=1.0, settlement="city")
            fp.id = (way_id << 1) << 3
            return fp

        # Explicit osm_ways tourist/modern intruders
        self.assertEqual(bs.drop_reason(proj_fp(906925189, 29.97545, 31.14084, {"building": "yes"}), era), "osm_way")
        self.assertEqual(bs.drop_reason(proj_fp(1000072213, 29.96774, 31.13189, {"building": "yes"}), era), "osm_way")
        self.assertEqual(bs.drop_reason(proj_fp(1475159065, 29.97355, 31.14079, {"building": "hotel"}), era), "osm_way")
        self.assertEqual(bs.drop_reason(proj_fp(1496517907, 29.97608, 31.14193, {"building": "yes"}), era), "osm_way")
        # Plateau modern utility/barracks inside the Giza Plateau estate circle
        self.assertEqual(bs.drop_reason(proj_fp(688577396, 29.98138, 31.12182, {"building": "yes"}), era), "estate")
        # Pre-1944 Nazlet El-Samman village east of the Sphinx survives
        self.assertIsNone(bs.drop_reason(proj_fp(999999001, 29.9750, 31.1425, {"building": "yes"}), era))

    def test_pyramid_from_ground_safeguard(self):
        era = sc.load_era("northafrica")
        defaults, roof_tags = bs.archetype_defaults(era)
        box = bs.Box(0.0, 0.0, 240.0, 240.0, 0.0)
        fp = self.way_fp(4420396, {
            "building": "yes", "historic": "tomb", "tomb": "pyramid",
            "roof:shape": "pyramidal", "height": "136",
        }, side=240.0)
        eave, roof, pitch = bs.heights_and_roof(fp, "barn", box, defaults, roof_tags, era)
        self.assertEqual(roof, "pyramid")
        self.assertLessEqual(eave, 2.5)
        self.assertGreaterEqual(pitch, 45)
        # Without the opt-in key (e.g. Normandy), old behaviour is untouched.
        eave_eu, _, _ = bs.heights_and_roof(fp, "barn", box, DEFAULTS, ROOF_TAGS, ERA)
        self.assertGreater(eave_eu, 50.0)


class CoreDistanceTests(unittest.TestCase):
    """The historic-core test uses the nearest city/town node (spec 0009 item 5)."""

    def test_nearest_city_or_town_is_measured(self):
        from rasterio.warp import transform

        def lonlat(east, north):
            return transform(sc.CRS, "EPSG:4326",
                             [sc.ORIGIN_EASTING + east],
                             [sc.ORIGIN_NORTHING + north])

        def place(kind, east, north, name):
            lons, lats = lonlat(east, north)
            return (kind, lons[0], lats[0], name)

        theatre = sc.Theatre("t", sc.CRS, sc.ORIGIN_EASTING, sc.ORIGIN_NORTHING,
                             (-1000.0, -1000.0, 5000.0, 1000.0), "A", {},
                             Path("/tmp/does-not-exist.lock"))
        places = [place("village", 50.0, 0.0, "V"),
                  place("town", 100.0, 0.0, "T"),
                  place("city", 3000.0, 0.0, "C")]
        near = footprint(rect(0.0, 0.0, 10.0, 10.0))
        far = footprint(rect(2000.0, 0.0, 10.0, 10.0))
        bs.assign_core_distance([near, far], places, theatre)
        self.assertEqual(near.core_kind, "town")
        self.assertEqual(near.core_name, "T")
        self.assertAlmostEqual(near.core_distance, 100.0, places=1)
        self.assertEqual(far.core_kind, "city")
        self.assertEqual(far.core_name, "C")
        self.assertAlmostEqual(far.core_distance, 1000.0, places=1)


class EraSiteRuleTests(unittest.TestCase):
    """Spec 0010 R04: new towns, post-war airports and the London levels core."""

    def era_with(self, **tables):
        import copy
        era = copy.deepcopy(ERA)
        for key in ("new_towns", "post_war_airports", "levels_core"):
            era["drop"].pop(key, None)
        era["drop"].update(tables)
        return era

    @staticmethod
    def site(**kwargs):
        entry = {"name": "Test", "east_m": 0.0, "north_m": 0.0, "radius_m": 2000.0,
                 "keep_core_m": 300.0}
        entry.update(kwargs)
        return entry

    def house(self, x=1000.0, y=0.0, tags=None, **kwargs):
        return footprint(rect(x, y, 12.0, 9.0), tags or {"building": "house"},
                         ghsl=1.0, **kwargs)

    def test_new_town_drops_the_undated_post_war_street(self):
        era = self.era_with(new_towns={"site": [self.site()]})
        self.assertEqual(bs.drop_reason(self.house(), era), "new_town")

    def test_new_town_keeps_the_old_core(self):
        era = self.era_with(new_towns={"site": [self.site()]})
        self.assertIsNone(bs.drop_reason(self.house(x=100.0), era))

    def test_new_town_keeps_buildings_outside_the_site(self):
        era = self.era_with(new_towns={"site": [self.site()]})
        self.assertIsNone(bs.drop_reason(self.house(x=2500.0), era))

    def test_new_town_core_protects_inside_an_overlapping_wider_site(self):
        # Basildon's wide circle overlaps Pitsea's old core; the narrow entry's
        # keep core must win wherever it is in the list.
        wide = self.site(name="Wide", radius_m=5000.0, keep_core_m=300.0)
        narrow = self.site(name="Narrow", east_m=1000.0, radius_m=1500.0,
                           keep_core_m=400.0)
        for sites in ([wide, narrow], [narrow, wide]):
            with self.subTest(order=[s["name"] for s in sites]):
                era = self.era_with(new_towns={"site": sites})
                self.assertIsNone(bs.drop_reason(self.house(x=1000.0), era))

    def test_new_town_keeps_period_buildings_before_the_rule(self):
        era = self.era_with(new_towns={"site": [self.site()]})
        self.assertIsNone(bs.drop_reason(
            self.house(tags={"building": "church"}), era))
        self.assertIsNone(bs.drop_reason(
            self.house(tags={"building": "house", "start_date": "1935"}), era))
        self.assertEqual(bs.drop_reason(
            self.house(tags={"building": "house", "start_date": "1962"}), era),
            "start_date")

    def test_new_town_rule_absent_is_off(self):
        self.assertIsNone(bs.drop_reason(self.house(), self.era_with()))

    def test_post_war_estate_drops_houses_and_keeps_core_entries(self):
        era = self.era_with(post_war_estates={"site": [
            self.site(name="Estate", radius_m=3000.0, keep_core_m=0.0),
            self.site(name="Old village", east_m=1000.0, radius_m=400.0,
                      keep_core_m=400.0)]})
        self.assertEqual(bs.drop_reason(self.house(x=-2000.0), era), "estate")
        self.assertIsNone(bs.drop_reason(self.house(x=1000.0), era))

    def test_post_war_estate_rule_absent_is_off(self):
        self.assertIsNone(bs.drop_reason(self.house(), self.era_with()))

    def test_englisch_milton_keynes_site_projects_and_keeps_old_cores(self):
        # R11 data check: the new-town circle must land on central Milton
        # Keynes, while Bletchley's core-only entry protects the old town even
        # though the wide circle also contains it.
        era = copy.deepcopy(sc.load_era("englisch"))
        theatre = sc.Theatre("test", sc.CRS, sc.ORIGIN_EASTING,
                             sc.ORIGIN_NORTHING,
                             (-500000.0, 0.0, 200000.0, 600000.0), "A", {},
                             Path("/tmp/does-not-exist.lock"))
        bs.prepare_era_sites(era, theatre)
        sites = {site["name"]: site for site in era["drop"]["new_towns"]["site"]}
        mk = sites["Milton Keynes"]
        bletchley = sites["Milton Keynes (Bletchley)"]
        self.assertEqual(
            bs.drop_reason(self.house(x=mk["east_m"] + 1000.0,
                                      y=mk["north_m"] - 500.0), era),
            "new_town")
        self.assertIsNone(bs.drop_reason(
            self.house(x=bletchley["east_m"], y=bletchley["north_m"]), era))
        self.assertIsNone(bs.drop_reason(
            self.house(x=mk["east_m"] + 9000.0, y=mk["north_m"]), era))

    def test_settlement_radius_names_override_one_place(self):
        # The London place=city node gets 8,000 m; a village node keeps its
        # rank radius. Absent the table, the city keeps 3,000 m.
        from rasterio.warp import transform

        def place(kind, east, north, name):
            lons, lats = transform(sc.CRS, "EPSG:4326",
                                   [sc.ORIGIN_EASTING + east],
                                   [sc.ORIGIN_NORTHING + north])
            return (kind, lons[0], lats[0], name)

        theatre = sc.Theatre("t", sc.CRS, sc.ORIGIN_EASTING, sc.ORIGIN_NORTHING,
                             (-1000.0, -1000.0, 9000.0, 1000.0), "A", {},
                             Path("/tmp/does-not-exist.lock"))
        places = [place("city", 0.0, 0.0, "London"),
                  place("village", 6000.0, 0.0, "V")]
        fp = footprint(rect(5000.0, 0.0, 10.0, 10.0))
        era = copy.deepcopy(ERA)
        bs.assign_settlements([fp], places, era, theatre)
        self.assertEqual(fp.settlement, "rural")
        era["ghsl"]["settlement_radius_names"] = {"London": 8000}
        bs.assign_settlements([fp], places, era, theatre)
        self.assertEqual(fp.settlement, "city")

    def test_built_density_promotes_outer_london_and_leaves_rural(self):
        era = copy.deepcopy(ERA)
        era["ghsl"]["built_density"] = {"radius_m": 400, "step_m": 400,
                                        "town_fraction": 0.30,
                                        "city_fraction": 0.50}
        rural_a = footprint(rect(0.0, 0.0, 10.0, 10.0))
        rural_b = footprint(rect(100.0, 0.0, 10.0, 10.0))
        urban = footprint(rect(200.0, 0.0, 10.0, 10.0))
        city = footprint(rect(300.0, 0.0, 10.0, 10.0))
        village = footprint(rect(400.0, 0.0, 10.0, 10.0), settlement="village")
        bs.assign_built_density(
            [rural_a, rural_b, urban, city, village], era,
            [0.05, 0.29, 0.35, 0.60, 0.05])
        self.assertEqual(rural_a.settlement, "rural")
        self.assertEqual(rural_b.settlement, "rural")
        self.assertEqual(urban.settlement, "town")
        self.assertEqual(city.settlement, "city")
        self.assertEqual(village.settlement, "village")

    def test_built_density_absent_is_off(self):
        fp = footprint(rect(0.0, 0.0, 10.0, 10.0))
        era = copy.deepcopy(ERA)
        era["ghsl"].pop("built_density", None)
        bs.assign_built_density([fp], era, [0.99])
        self.assertEqual(fp.settlement, "rural")

    def test_post_war_airport_drops_terminals_and_hangars(self):
        era = self.era_with(post_war_airports={
            "aeroway": ["terminal", "hangar"], "site": [self.site()]})
        self.assertEqual(bs.drop_reason(
            self.house(tags={"building": "yes", "aeroway": "terminal"}), era),
            "airport")
        self.assertEqual(bs.drop_reason(
            self.house(tags={"building": "hangar"}), era), "airport")

    def test_post_war_airport_keeps_other_buildings_and_named_pre_war(self):
        era = self.era_with(post_war_airports={
            "aeroway": ["terminal", "hangar"],
            "site": [self.site(keep_name_contains=["Beehive"])]})
        # The village around Heathrow is not aeroway-tagged.
        self.assertIsNone(bs.drop_reason(self.house(tags={"building": "yes"}), era))
        # Gatwick's 1936 Beehive terminal survives by name.
        self.assertIsNone(bs.drop_reason(
            self.house(tags={"building": "yes", "aeroway": "terminal",
                             "name": "The Beehive"}), era))

    def test_post_war_airport_building_classes_are_opt_in(self):
        # R10: Munich MUC and Vienna Schwechat map their terminals as
        # `building=transportation`. The optional table list adds that class;
        # without it only `building=hangar` is dropped (earlier regions stay
        # byte-identical).
        era = self.era_with(post_war_airports={
            "aeroway": ["terminal", "hangar"],
            "building": ["hangar", "transportation"],
            "site": [self.site()]})
        self.assertEqual(bs.drop_reason(
            self.house(tags={"building": "transportation",
                             "name": "Terminal 1"}), era), "airport")
        old = self.era_with(post_war_airports={
            "aeroway": ["terminal", "hangar"], "site": [self.site()]})
        self.assertIsNone(bs.drop_reason(
            self.house(tags={"building": "transportation",
                             "name": "Terminal 1"}), old))

    def test_post_war_airport_rule_absent_is_off(self):
        self.assertIsNone(bs.drop_reason(
            self.house(tags={"building": "yes", "aeroway": "terminal"}),
            self.era_with()))

    def test_levels_core_raises_the_cap_inside_the_named_city(self):
        era = self.era_with(levels_core={"max_levels": 8, "radius_m": 3000,
                                         "names": ["London"]})
        mansion = self.house(tags={"building": "apartments", "building:levels": "7"},
                             core_name="London", core_distance=1000.0)
        self.assertIsNone(bs.drop_reason(mansion, era))
        far = self.house(tags={"building": "apartments", "building:levels": "7"},
                         core_name="London", core_distance=4000.0)
        self.assertEqual(bs.drop_reason(far, era), "levels")
        other = self.house(tags={"building": "apartments", "building:levels": "7"},
                           core_name="Canterbury", core_distance=500.0)
        self.assertEqual(bs.drop_reason(other, era), "levels")

    def test_levels_core_absent_keeps_the_flat_cap(self):
        mansion = self.house(tags={"building": "apartments", "building:levels": "7"},
                             core_name="London", core_distance=500.0)
        self.assertEqual(bs.drop_reason(mansion, self.era_with()), "levels")

    def test_prepare_era_sites_projects_lat_lon_once(self):
        era = self.era_with(new_towns={"site": [{
            "name": "Test", "lat": 51.5, "lon": -0.1,
            "radius_m": 2000.0, "keep_core_m": 300.0}]})
        theatre = sc.Theatre("t", sc.CRS, sc.ORIGIN_EASTING, sc.ORIGIN_NORTHING,
                             (-96000.0, 160000.0, 128000.0, 320000.0), "A", {},
                             Path("/tmp/does-not-exist.lock"))
        bs.prepare_era_sites(era, theatre)
        site = era["drop"]["new_towns"]["site"][0]
        self.assertLess(abs(site["east_m"]), 30000.0)
        self.assertGreater(site["north_m"], 240000.0)
        # A footprint at the projected centre is inside the site and outside
        # its 300 m core, so the rule applies.
        inside = self.house(x=site["east_m"] + 1000.0, y=site["north_m"])
        self.assertEqual(bs.drop_reason(inside, era), "new_town")


class DenmarkNorwayEraTests(unittest.TestCase):
    """R15 `nordisk` era/palette and the named 1944-works escapes."""

    def drop_era(self):
        # The site circles need WGS84 projection by prepare_era_sites(); these
        # drop-rule tests are not about the circles, so leave them out.
        era = copy.deepcopy(sc.load_era("nordisk"))
        for table in ("post_war_estates", "post_war_airports"):
            era["drop"].pop(table, None)
        return era

    def era_without(self, table, key):
        era = self.drop_era()
        if table is None:
            era["drop"].pop(key, None)
        elif table in era:
            era[table].pop(key, None)
        else:
            era["drop"][table].pop(key, None)
        return era

    def test_nordisk_era_and_palette_cover_the_r15_region(self):
        era = sc.load_era("nordisk")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "nordisk")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        for table in ("modern_slabs", "modern_halls", "post_war_estates",
                      "post_war_airports"):
            self.assertIn(table, era["drop"])
        self.assertIn("Burmeister",
                      era["drop"]["modern_halls"]["keep_name_contains"])
        self.assertIn("Vemork",
                      era["drop"]["landuse_keep_name_contains"])
        self.assertEqual(era["keep"]["osm_ids"], [115727591, 25607883])
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Copenhagen Ørestad", "Høje Gladsaxe",
                     "Oslo Bjørvika/Barcode", "Oslo Groruddalen",
                     "Stavanger Forus", "Esbjerg Business Park (Seaport)"):
            self.assertIn(site, estates)
        airports = {site["name"] for site in era["drop"]["post_war_airports"]["site"]}
        for site in ("Oslo Gardermoen 1998 terminal",
                     "Copenhagen Kastrup post-war terminal"):
            self.assertIn(site, airports)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        for name in ("København", "Aarhus", "Odense", "Oslo", "Bergen",
                     "Stavanger"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 2500)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/nordisk.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertGreaterEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_named_1944_work_survives_the_modern_hall_rule(self):
        # A shipyard/works hall mapped as a plain industrial building in a
        # commercial zone is kept by the name escape; an unnamed post-war hall
        # in the same zone is dropped. Absent key = the hall still drops.
        era = self.drop_era()
        work = footprint(rect(0, 0, 80, 40),
                         {"building": "industrial",
                          "name": "Burmeister & Wain Skibsværft"},
                         ghsl=1.0, landuse_kinds=("commercial",))
        self.assertIsNone(bs.drop_reason(work, era))
        anonymous = footprint(rect(0, 0, 80, 40),
                              {"building": "industrial"},
                              ghsl=1.0, landuse_kinds=("commercial",))
        self.assertEqual(bs.drop_reason(anonymous, era), "halls")
        without = self.era_without("modern_halls", "keep_name_contains")
        self.assertEqual(bs.drop_reason(work, without), "halls")

    def test_named_period_work_survives_a_retail_landuse(self):
        # The R13 landuse_keep_name_contains escape: Shellhus/Vemork/Herøya
        # mapped inside a retail polygon survive; an unnamed block drops.
        era = self.drop_era()
        shellhus = footprint(rect(0, 0, 20, 10),
                             {"building": "yes", "name": "Shellhuset"},
                             ghsl=1.0, landuse_kinds=("retail",))
        self.assertIsNone(bs.drop_reason(shellhus, era))
        unnamed = footprint(rect(0, 0, 20, 10), {"building": "yes"},
                            ghsl=1.0, landuse_kinds=("retail",))
        self.assertEqual(bs.drop_reason(unnamed, era), "landuse")
        without = self.era_without(None, "landuse_keep_name_contains")
        self.assertEqual(bs.drop_reason(shellhus, without), "landuse")

    def test_pinned_shellhuset_and_bw_hallerne_survive(self):
        # The two pinned 1944 targets are `building=apartments`/industrial, so
        # the apartment/hall area thresholds would remove them; `keep.osm_ids`
        # runs before those rules. Absent list = they drop.
        era = self.drop_era()
        shellhus = footprint(
            rect(0, 0, 50, 40),
            {"building": "apartments", "name": "Shellhuset"},
            id=115727591 * 8, ghsl=1.0, core_kind="city", core_distance=5000.0)
        self.assertIsNone(bs.drop_reason(shellhus, era))
        without = self.drop_era()
        without["keep"].pop("osm_ids", None)
        self.assertIsNotNone(bs.drop_reason(shellhus, without))

    def test_named_works_bar_is_not_a_modern_slab(self):
        # A long works/farm bar named Burmeister/Vemork is not a post-war slab;
        # the same bar without the name is. Absent key = it drops as a slab.
        era = self.drop_era()
        bar = footprint(rect(0, 0, 100, 12),
                        {"building": "yes", "name": "Vemork Kraftverk"},
                        ghsl=1.0, core_kind="city", core_distance=5000.0)
        self.assertIsNone(bs.drop_reason(bar, era))
        anonymous = footprint(rect(0, 0, 100, 12), {"building": "yes"},
                              ghsl=1.0, core_kind="city", core_distance=5000.0)
        self.assertEqual(bs.drop_reason(anonymous, era), "slab")
        without = self.era_without("modern_slabs", "keep_name_contains")
        self.assertEqual(bs.drop_reason(bar, without), "slab")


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

    def test_england_era_file_is_complete_and_has_the_r04_tables(self):
        era = sc.load_era("england")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "england")
        self.assertEqual(era["drop"]["max_levels"], 5)
        self.assertIn("London", era["drop"]["levels_core"]["names"])
        self.assertTrue(era["drop"]["new_towns"]["site"])
        self.assertIn("terminal", era["drop"]["post_war_airports"]["aeroway"])
        for site in era["drop"]["new_towns"]["site"]:
            with self.subTest(site=site["name"]):
                self.assertGreater(site["radius_m"], 0)
                # radius_m == keep_core_m is a core-only entry (protects an
                # old village inside another site's circle, drops nothing).
                self.assertGreaterEqual(site["radius_m"], site["keep_core_m"])

    def test_england_palette_covers_every_archetype(self):
        palette_path = ROOT / "game/assets/structures/palettes/england.json"
        palette = json.loads(palette_path.read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        for name, entry in palette["archetypes"].items():
            with self.subTest(archetype=name):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_englisch_era_and_palette_cover_the_r11_region(self):
        # R11's one era/palette covers the British range; the diagnosis-driven
        # circle tables are present and the palette has eight variants per
        # archetype over the extended wall/roof rows.
        era = sc.load_era("englisch")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "englisch")
        self.assertEqual(era["drop"]["max_levels"], 5)
        self.assertIn("aeroway", era["drop"]["modern_halls"]["keep_tags"])
        self.assertIn("Rolls-Royce",
                      era["drop"]["modern_halls"]["keep_name_contains"])
        for table in ("new_towns", "post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        new_towns = {site["name"] for site in era["drop"]["new_towns"]["site"]}
        for site in ("Milton Keynes", "Milton Keynes (Bletchley)", "Telford",
                     "Telford (Wellington)", "Warrington (Birchwood)"):
            self.assertIn(site, new_towns)
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Peterborough Orton", "Sheffield Park Hill",
                     "Birmingham Bull Ring", "Cardiff Bay", "Sizewell nuclear power station",
                     "Hinkley Point nuclear power station",
                     "Wylfa nuclear power station", "Drax power station",
                     "Ratcliffe power station", "Didcot power station",
                     "Watford Gap services (M1)", "Keele services (M6)",
                     "Leigh Delamere services (M4)", "Magor services (M4)"):
            self.assertIn(site, estates)
        airports = {site["name"] for site in era["drop"]["post_war_airports"]["site"]}
        for site in ("Manchester Airport terminal", "East Midlands Airport terminal",
                     "Birmingham Airport terminal"):
            self.assertIn(site, airports)
        for table in (era["drop"]["new_towns"], era["drop"]["post_war_estates"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site["keep_core_m"])
        for site in era["drop"]["post_war_airports"]["site"]:
            with self.subTest(site=site["name"]):
                self.assertGreater(site["radius_m"], 0)
        for name in ("Birmingham", "Manchester", "Liverpool", "Leeds",
                     "Sheffield", "Bristol", "Cardiff", "Swansea"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 2500)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/englisch.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertGreaterEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_schottisch_era_and_palette_cover_the_r19_region(self):
        # R19's one era/palette covers the British north range; the diagnosis-
        # driven tables are present and the palette has eight variants per
        # archetype over the extended wall/roof rows. The new slabs escape
        # (aeroway/named works) is data-driven, so R11's era is unchanged.
        era = sc.load_era("schottisch")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "schottisch")
        self.assertEqual(era["drop"]["max_levels"], 5)
        self.assertIn("aeroway", era["drop"]["modern_halls"]["keep_tags"])
        self.assertIn("aeroway", era["drop"]["modern_slabs"]["keep_tags"])
        self.assertIn("John Brown",
                      era["drop"]["modern_slabs"]["keep_name_contains"])
        for table in ("new_towns", "post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        new_towns = {site["name"] for site in era["drop"]["new_towns"]["site"]}
        for site in ("East Kilbride", "Glenrothes", "Cumbernauld",
                     "Livingston", "Irvine", "Washington", "Peterlee",
                     "Newton Aycliffe"):
            self.assertIn(site, new_towns)
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Sellafield/Windscale", "Torness power station",
                     "Hunterston power station", "Hartlepool power station",
                     "Glasgow Red Road", "Glasgow Hutchesontown",
                     "Aberdeen Altens", "Redcar blast furnace"):
            self.assertIn(site, estates)
        airports = {site["name"] for site in era["drop"]["post_war_airports"]["site"]}
        for site in ("Edinburgh Airport terminal", "Glasgow Airport terminal",
                     "Aberdeen Airport terminal"):
            self.assertIn(site, airports)
        for table in (era["drop"]["new_towns"], era["drop"]["post_war_estates"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site["keep_core_m"])
        for name in ("Glasgow", "Edinburgh", "Aberdeen", "Dundee",
                     "Newcastle upon Tyne", "Sunderland"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 2500)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/schottisch.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertGreaterEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_mitteldeutsch_era_and_palette_cover_the_r22_region(self):
        # R22's one era/palette covers Hesse east of R07, Thuringia, Saxony and
        # Sachsen-Anhalt south of R09's 52.0 N edge. The opt-in tables are the
        # GDR Plattenbau estates, the post-war airport, the 1997 Leuna refinery
        # annexe and GSI/ESOC; the named works escapes are data-driven.
        era = sc.load_era("mitteldeutsch")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "mitteldeutsch")
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertIn("aeroway", era["drop"]["modern_halls"]["keep_tags"])
        self.assertIn("aeroway", era["drop"]["modern_slabs"]["keep_tags"])
        for name in ("Leuna", "Buna", "Brabag", "Böhlen", "Erla", "ATG",
                     "Junkers", "Henschel", "Fieseler", "Merck"):
            self.assertIn(name,
                          era["drop"]["modern_halls"]["keep_name_contains"])
        for table in ("new_towns", "post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        estates = {site["name"]
                   for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Leipzig-Grünau", "Halle-Neustadt", "Dresden-Gorbitz",
                     "Dresden-Prohlis", "Erfurt-Herrenberg",
                     "Erfurt-Südost", "Chemnitz Fritz-Heckert",
                     "Jena-Lobeda", "Leuna refinery 1997", "Darmstadt GSI",
                     "Darmstadt ESOC"):
            self.assertIn(site, estates)
        airports = {site["name"]
                    for site in era["drop"]["post_war_airports"]["site"]}
        self.assertIn("Leipzig/Halle airport", airports)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        for name in ("Leipzig", "Dresden", "Halle", "Chemnitz", "Erfurt",
                     "Kassel", "Darmstadt", "Jena"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 2500)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/mitteldeutsch.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertGreaterEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_mitteldeutsch_bridge_drop_list(self):
        # R22: the 2013 Dresden Waldschlößchenbrücke has no date on its deck
        # ways or its area and is not a cable-stayed deck, so its way ids are
        # listed. The period bridges keep themselves: Blaues Wunder (1893),
        # Augustusbrücke (area 1910), Göltzschtal/Elstertal (area 1846-51).
        era = sc.load_era("mitteldeutsch")
        for way_id in (27114933, 132572494, 277710970, 277710971):
            self.assertIn(way_id, era["bridges"]["drop"])
        self.assertEqual(
            net.classify_way({"bridge": "yes", "highway": "secondary"},
                             era, 27114933)[2], "bridge_drop")
        kind, _flags, reason = net.classify_way(
            {"bridge": "cantilever", "highway": "secondary",
             "start_date": "1893"}, era, 30129851)
        self.assertEqual((kind, reason), ("secondary", "road"))
        kind, _flags, reason = net.classify_way(
            {"bridge": "viaduct", "railway": "rail",
             "start_date": "1846..1851"}, era, 172835897)
        self.assertEqual((kind, reason), ("rail", "rail"))
        self.assertEqual(
            net.classify_way({"bridge": "yes", "highway": "motorway"},
                             era, 145174269)[2], "drop:motorway")

    def test_insulare_era_and_palette_cover_the_r18_islands(self):
        # R18's one era/palette covers Sicily, Sardinia, Corsica and Malta.
        # The pipeline has no per-island palette switch, so the four wall
        # families are blended in one palette; the works/shipyard escapes are
        # data. The `[water]` table is opt-in and only R18 defines it.
        era = sc.load_era("insulare")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "insulare")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertIn("aeroway", era["drop"]["modern_halls"]["keep_tags"])
        self.assertIn("aeroway", era["drop"]["modern_slabs"]["keep_tags"])
        for name in ("Cantiere", "Arsenale", "Salina", "Miniera"):
            self.assertIn(name,
                          era["drop"]["modern_halls"]["keep_name_contains"])
            self.assertIn(name,
                          era["drop"]["modern_slabs"]["keep_name_contains"])
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Priolo Augusta Melilli petrochemical belt",
                     "Gela petrochemical belt", "Milazzo refinery",
                     "Sarroch refinery", "Porto Torres petrochemical belt",
                     "Palermo ZEN", "Catania Librino",
                     "Costa Smeralda resorts"):
            self.assertIn(site, estates)
        airports = {site["name"] for site in era["drop"]["post_war_airports"]["site"]}
        for site in ("Palermo Punta Raisi", "Olbia Costa Smeralda",
                     "Catania Fontanarossa terminal", "Cagliari Elmas terminal",
                     "Trapani Birgi terminal", "Comiso terminal",
                     "Alghero Fertilia terminal", "Bastia Poretta terminal",
                     "Ajaccio terminal", "Luqa terminal"):
            self.assertIn(site, airports)
        # The 1944 airfields are never whole-airport circles: their names do
        # not appear, only tight terminal sites.
        self.assertNotIn("Catania Fontanarossa", airports)
        self.assertNotIn("Luqa", airports)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        self.assertTrue(era["drop"]["reclaimed_land"]["site"])
        for name in ("Palermo", "Catania", "Cagliari", "Valletta", "Bastia",
                     "Ajaccio"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 2000)
        # R18 bridges: the A18/A19/A20 decks drop with the motorway class, the
        # SS131 dual carriageways with the one-way-trunk rule, and the one
        # undated Nuorese trunk-link ramp that OSM tags `oneway=no` is listed.
        self.assertIn(27277867, era["bridges"]["drop"])
        self.assertEqual(net.classify_way(
            {"bridge": "yes", "highway": "trunk_link", "oneway": "no"},
            era, 27277867)[2], "bridge_drop")
        self.assertEqual(net.classify_way(
            {"bridge": "yes", "highway": "trunk", "oneway": "yes"},
            era, 1)[2], "dual_carriageway")
        self.assertEqual(net.classify_way(
            {"bridge": "viaduct", "highway": "motorway"}, era, 2)[2],
            "drop:motorway")
        self.assertEqual(net.classify_way(
            {"bridge": "yes", "railway": "narrow_gauge", "start_date": "C19"},
            era, 3)[:1], ("narrow_gauge",))

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/insulare.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertGreaterEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

        theatre = sc.load_theatre("med-islands-1944")
        water = theatre.config["water"]
        self.assertTrue(water["include_salt_ponds"])
        self.assertTrue(water["drop_reservoirs"])
        self.assertIn("Lago Omodeo", water["keep_reservoir_names"])
        self.assertIn("Pozzillo", " ".join(water["exclude_names"]))
        # Absent `[water]` is the previous behaviour; only R18 defines it.
        self.assertNotIn("water", sc.load_theatre("italy-north-1944").config)

    def test_provencal_era_and_palette_cover_the_r14_region(self):
        # R14's one era/palette covers Provence and the Lower Rhone. The
        # opt-in tables are the Marseille grands ensembles, the Fos/Sophia/
        # Port-Grimaud post-war sites and the six airport circles; the tower
        # and port works escape the slab/hall rules by tag and name.
        era = sc.load_era("provencal")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "provencal")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertIn("naval_base", era["keep"]["military"])
        for name in ("Arsenal", "Chantier", "Dock", "Gare"):
            self.assertIn(name, era["drop"]["modern_halls"]["keep_name_contains"])
        for name in ("Hangar", "Arsenal", "Chantier", "Dock"):
            self.assertIn(name, era["drop"]["modern_slabs"]["keep_name_contains"])
        self.assertIn("aeroway", era["drop"]["modern_slabs"]["keep_tags"])
        # The Fos steelworks is deliberately *not* protected: `Usine` and
        # `Haut-fourneau` would keep the post-1965 plant.
        joined = " ".join(era["drop"]["modern_halls"]["keep_name_contains"])
        self.assertNotIn("Usine", joined)
        self.assertNotIn("Haut-fourneau", joined)
        for table in ("post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Marseille La Castellane / Plan d'Aou",
                     "Marseille Frais-Vallon / La Rose",
                     "Fos-sur-Mer steel and port", "Sophia-Antipolis",
                     "Port-Grimaud"):
            self.assertIn(site, estates)
        airports = {site["name"] for site in era["drop"]["post_war_airports"]["site"]}
        for site in ("Marseille Provence (Marignane)", "Istres-Le Tubé",
                     "Hyères-Le Palyvestre", "Nice Côte d'Azur",
                     "Cannes-Mandelieu", "Avignon-Caumont"):
            self.assertIn(site, airports)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        for name in ("Marseille", "Toulon", "Nice", "Avignon", "Arles",
                     "Aix-en-Provence", "Cannes", "Grasse", "Hyères"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 1500)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/provencal.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertGreaterEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_rhodanien_era_and_palette_cover_the_r34_region(self):
        # R34 (france-southeast-1944) is the architectural crossroads: Burgundy,
        # Lyon/Rhône, Franche-Comté/Jura, the Alps, Auvergne and Languedoc. The
        # era is derived from `provencal` and `lorraine`; neither is edited.
        # Opt-in tables are the diagnosed post-war Lyon/Grenoble/Montpellier/
        # Dijon/Besançon estates, the Rhône nuclear plants and the Alpine ski
        # resorts, plus the four post-war airports.
        era = sc.load_era("rhodanien")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["region"], "rhodanien")
        self.assertEqual(era["palette"], "rhodanien")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertIn("bunker", era["keep"]["military"])
        self.assertTrue(era["keep"]["max_start_date"] >= 1944)
        # The 1944 works (Le Creusot, Saint-Étienne's Manufacture d'armes,
        # Michelin Cataroux) escape the slab and hall rules by name/tag.
        for name in ("Manufacture", "Arsenal", "Hangar"):
            self.assertIn(name, era["drop"]["modern_slabs"]["keep_name_contains"])
        for name in ("Usine", "Forges", "Manufacture", "Gare"):
            self.assertIn(name, era["drop"]["modern_halls"]["keep_name_contains"])
        self.assertIn("aeroway", era["drop"]["modern_slabs"]["keep_tags"])
        self.assertIn("aeroway", era["drop"]["modern_halls"]["keep_tags"])
        self.assertIn("railway", era["drop"]["modern_halls"]["keep_tags"])
        large_modern = {e["building"]: e["area_m2"]
                        for e in era["drop"]["large_modern"]}
        for vessel in ("ship", "boat", "houseboat"):
            self.assertEqual(large_modern.get(vessel), 0)
        # The motorway class and the 1944-less cable-stayed decks drop.
        self.assertIn("motorway", era["roads"]["drop"])
        self.assertEqual(sorted(era["bridges"]["drop_structures"]),
                         ["cable-stayed", "extradosed"])
        # Mid-June 1944, before the 2 September 1944 demolitions: the period
        # Lyon/Saône/Isère crossings and their same-site post-war rebuilds are
        # `keep`; genuinely new post-war decks are `drop`.
        keep = set(era["bridges"]["keep"])
        drop = set(era["bridges"]["drop"])
        self.assertFalse(keep & drop)
        for way_id in (4193308,    # Pont de la Guillotière
                       4268703,    # Pont Pasteur
                       4231272,    # Pont Kitchener-Marchand
                       16633903,   # Pont de la Mulatière (modern trunk_link)
                       4278359,    # Pont Frédéric Mistral (same site, 1905)
                       85497266,   # Pont Marius Gontard
                       26748354,   # Pont de la Porte de France (1893 site)
                       137382157): # Pont du Drac (1938)
            self.assertIn(way_id, keep)
        for way_id in (5237770,    # Pont Winston Churchill (1982)
                       4255604,    # Pont de Lattre de Tassigny (1956)
                       4302243,    # Pont Alphonse Juin (1973)
                       286854460,  # Pont Raymond Poincaré (1989 deck)
                       203623542,  # Pont de la Cécile
                       4265158,    # Pont d'Oxford (1991)
                       28425607):  # Pont RN85 aval (1999 Jarrie bypass)
            self.assertIn(way_id, drop)
        # Poincaré's 1937-44 structure was never opened and the current deck is
        # post-war, so it is not a period crossing.
        self.assertNotIn(286854460, keep)
        # `keep` and `drop` are opt-in data: absent = off. A modern date on a
        # kept crossing survives; the same way without the list drops.
        modern = {"bridge": "yes", "highway": "primary", "start_date": "1952"}
        self.assertEqual(net.classify_way(modern, era, 4231272)[2], "road")
        self.assertEqual(net.classify_way(modern, era, 9999999)[2],
                         "start_date")
        undated = {"bridge": "yes", "highway": "primary"}
        self.assertEqual(net.classify_way(undated, era, 286854460)[2],
                         "bridge_drop")
        without = copy.deepcopy(era)
        without["bridges"].pop("keep")
        without["bridges"].pop("drop")
        self.assertEqual(net.classify_way(undated, without, 286854460)[2],
                         "road")
        for table in ("post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Lyon Part-Dieu", "Lyon La Duchère",
                     "Vénissieux Les Minguettes", "Grenoble Villeneuve",
                     "Grenoble Olympic quarter", "Montpellier La Paillade",
                     "Montpellier Antigone", "Dijon Grésilles",
                     "Besançon Planoise", "La Grande-Motte",
                     "Bugey nuclear plant", "Saint-Alban nuclear plant",
                     "Creys-Malville (Superphénix)", "Cruas nuclear plant",
                     "Courchevel 1850", "Les Arcs 1800", "Avoriaz",
                     "Chamrousse 1750"):
            self.assertIn(site, estates)
        airports = {site["name"] for site in era["drop"]["post_war_airports"]["site"]}
        for site in ("Lyon Satolas", "Grenoble-Alpes (Saint-Geoirs)",
                     "Montpellier-Méditerranée", "Clermont-Ferrand Auvergne"):
            self.assertIn(site, airports)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        # Metropolis radii: Lyon 5 km; the regional capitals keep their
        # 19th-century belts.
        self.assertGreaterEqual(
            era["ghsl"]["settlement_radius_names"]["Lyon"], 5000)
        for name in ("Grenoble", "Saint-Étienne", "Clermont-Ferrand",
                     "Montpellier", "Dijon"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 2500)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/rhodanien.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertGreaterEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_rhodanien_water_table_keeps_only_pre_war_reservoirs(self):
        # R34's `[water]` table is opt-in; absent = off, so earlier bundles and
        # packs are unchanged. The four kept reservoirs all predate 1944.
        region = sc.load_theatre("france-southeast-1944").config
        water = region["water"]
        self.assertTrue(water["drop_reservoirs"])
        self.assertEqual(sorted(water["keep_reservoir_names"]),
                         ["Chaumeçon", "Crescent", "Girotte", "Settons"])
        for name in ("Génissiat", "Vouglans", "Serre-Ponçon", "Sainte-Croix"):
            self.assertIn(name, water["exclude_names"])
        for name in ("Donzère", "Caderousse", "Sauveterre"):
            self.assertIn(name, water["exclude_way_names"])

    def test_padano_era_and_palette_cover_the_r13_region(self):
        # R13's one era/palette covers the Po valley and northern Italy. The
        # opt-in tables are the Gratosoglio/Le Vallette/Fiera Rho post-war
        # sites and the Malpensa/Linate airport circles; the 1944 works and
        # hangars escape the slab/hall rules by tag and name.
        era = sc.load_era("padano")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "padano")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertIn("bunker", era["keep"]["military"])
        for name in ("train_station", "church", "farm", "barn"):
            self.assertIn(name, era["keep"]["building"])
        for name in ("works", "chimney", "water_tower", "crane"):
            self.assertIn(name, era["keep"]["man_made"])
        for name in ("Mirafiori", "Lingotto", "Breda", "Falck", "Innocenti",
                     "Corpo"):
            self.assertIn(name, era["drop"]["modern_halls"]["keep_name_contains"])
            self.assertIn(name, era["drop"]["modern_slabs"]["keep_name_contains"])
        for key in ("aeroway", "railway"):
            self.assertIn(key, era["drop"]["modern_halls"]["keep_tags"])
            self.assertIn(key, era["drop"]["modern_slabs"]["keep_tags"])
        self.assertIn("retail", era["drop"]["modern_halls"]["building"])
        for hull in ("ship", "boat", "houseboat"):
            rule = next(r for r in era["drop"]["large_modern"]
                        if r["building"] == hull)
            self.assertEqual(rule["area_m2"], 0)
        for table in ("post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Milano Gratosoglio", "Torino Le Vallette",
                     "Fiera Milano Rho"):
            self.assertIn(site, estates)
        airports = {site["name"] for site in era["drop"]["post_war_airports"]["site"]}
        for site in ("Milano Malpensa", "Milano Linate"):
            self.assertIn(site, airports)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        fiera = next(site for site in era["drop"]["post_war_estates"]["site"]
                     if site["name"] == "Fiera Milano Rho")
        self.assertEqual(fiera["radius_m"], 1000)
        self.assertLess(fiera["lon"], 9.08)   # halls, not Pero's old core
        self.assertIn("aeroway", era["ghsl"]["keep_tags"])
        self.assertIn("hangar", era["ghsl"]["keep_building"])
        self.assertIn("Ex Fiat Lingotto",
                      era["drop"]["landuse_keep_name_contains"])
        self.assertIn(2744560110, era["keep"]["osm_ids"])
        for name in ("Milano", "Torino", "Genova", "Bologna", "Venezia",
                     "Verona", "Padova", "Brescia", "Bergamo", "Trieste",
                     "Bolzano", "Parma", "Ferrara", "Mantova", "Vicenza",
                     "Aosta", "Belluno", "Sondrio"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 1500)
        self.assertIn("tram", era["railways"]["keep"])
        for structure in ("cable-stayed", "extradosed"):
            self.assertIn(structure, era["bridges"]["drop_structures"])

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/padano.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertGreaterEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_romano_era_and_palette_cover_the_r12_region(self):
        # R12's one era/palette covers Lazio, the Abruzzo/Campania Apennines and
        # northern Apulia. The opt-in tables are the Rome/Naples post-war ZUP
        # circles and the Fiumicino airport; the 1944 works and airfield
        # hangars escape the slab/hall rules by tag and name.
        era = sc.load_era("romano")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "romano")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 7)
        self.assertIn("bunker", era["keep"]["military"])
        for name in ("train_station", "church", "farm", "barn"):
            self.assertIn(name, era["keep"]["building"])
        for name in ("works", "chimney", "water_tower", "crane"):
            self.assertIn(name, era["keep"]["man_made"])
        for name in ("Alfa Romeo", "Ilva", "Bagnoli", "Castellammare",
                     "Stabilimento", "Officine", "Cantiere"):
            self.assertIn(name, era["drop"]["modern_halls"]["keep_name_contains"])
            self.assertIn(name, era["drop"]["modern_slabs"]["keep_name_contains"])
        # The post-war Pomigliano FIAT plant must not be protected by name.
        self.assertNotIn("Fiat", " ".join(
            era["drop"]["modern_halls"]["keep_name_contains"]))
        for key in ("aeroway", "railway"):
            self.assertIn(key, era["drop"]["modern_halls"]["keep_tags"])
            self.assertIn(key, era["drop"]["modern_slabs"]["keep_tags"])
        self.assertIn("retail", era["drop"]["modern_halls"]["building"])
        for hull in ("ship", "boat", "houseboat"):
            rule = next(r for r in era["drop"]["large_modern"]
                        if r["building"] == hull)
            self.assertEqual(rule["area_m2"], 0)
        for table in ("post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        estates = {site["name"]: site
                   for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Roma Corviale", "Roma Tor Bella Monaca",
                     "Roma Laurentino 38", "Roma Spinaceto",
                     "Napoli Scampia Vele", "Napoli Centro Direzionale",
                     "Fiumicino airport"):
            self.assertIn(site, estates)
        # Corrected centres from the pinned OSM: Scampia's neighbourhood node,
        # the Centro Direzionale station and the Spinaceto village node.
        self.assertAlmostEqual(estates["Napoli Scampia Vele"]["lon"], 14.241)
        self.assertAlmostEqual(estates["Napoli Centro Direzionale"]["lat"], 40.858)
        self.assertAlmostEqual(estates["Roma Spinaceto"]["lat"], 41.7877)
        airports = {site["name"] for site in era["drop"]["post_war_airports"]["site"]}
        self.assertEqual(airports, {"Fiumicino"})
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        self.assertIn("aeroway", era["ghsl"]["keep_tags"])
        self.assertIn("hangar", era["ghsl"]["keep_building"])
        self.assertIn("Alfa Romeo",
                      era["drop"]["landuse_keep_name_contains"])
        self.assertNotIn("osm_ids", era["keep"])
        for name in ("Roma", "Napoli", "Salerno", "Foggia", "Pescara", "Bari",
                     "Latina", "L'Aquila", "Viterbo", "Caserta", "Anzio",
                     "Gaeta", "Sulmona", "Lucera"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 1500)
        self.assertIn("tram", era["railways"]["keep"])
        for structure in ("cable-stayed", "extradosed"):
            self.assertIn(structure, era["bridges"]["drop_structures"])
        self.assertEqual(era["bridges"]["keep"], [])
        self.assertIn(10669888, era["bridges"]["drop"])
        self.assertIn(846894172, era["bridges"]["drop"])

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/romano.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertEqual(len(palette["walls"]), 16)
        self.assertEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_romano_estate_circles_project_and_are_opt_in(self):
        era = copy.deepcopy(sc.load_era("romano"))
        theatre = sc.Theatre("t", sc.CRS, sc.ORIGIN_EASTING,
                             sc.ORIGIN_NORTHING,
                             (1000000.0, -872000.0, 1424000.0, -568000.0),
                             "A", {}, Path("/tmp/does-not-exist.lock"))
        bs.prepare_era_sites(era, theatre)
        sites = {site["name"]: site
                 for site in era["drop"]["post_war_estates"]["site"]}
        corviale = sites["Roma Corviale"]
        house = footprint(rect(corviale["east_m"], corviale["north_m"], 12, 9),
                         {"building": "house"}, ghsl=1.0)
        self.assertEqual(bs.drop_reason(house, era), "estate")
        # Casetta Mattei's old core is 1.1 km north of the estate centre and
        # outside the 1,000 m circle.
        old_core = footprint(rect(corviale["east_m"],
                                  corviale["north_m"] + 1100.0, 12, 9),
                             {"building": "house"}, ghsl=1.0)
        self.assertIsNone(bs.drop_reason(old_core, era))
        # Absent table = off, so the same footprint is an ordinary house.
        without = copy.deepcopy(era)
        without["drop"].pop("post_war_estates")
        self.assertIsNone(bs.drop_reason(house, without))

    def test_romano_fiumicino_terminal_drops_and_ciampino_hangar_stays(self):
        from rasterio.warp import transform

        era = copy.deepcopy(sc.load_era("romano"))
        theatre = sc.Theatre("t", sc.CRS, sc.ORIGIN_EASTING,
                             sc.ORIGIN_NORTHING,
                             (1000000.0, -872000.0, 1424000.0, -568000.0),
                             "A", {}, Path("/tmp/does-not-exist.lock"))
        bs.prepare_era_sites(era, theatre)
        fiumicino = next(site for site in era["drop"]["post_war_airports"]["site"]
                         if site["name"] == "Fiumicino")
        terminal = footprint(rect(fiumicino["east_m"], fiumicino["north_m"],
                                  40, 30),
                             {"building": "yes", "aeroway": "terminal"},
                             ghsl=1.0)
        # The whole Fiumicino site is inside the estate circle, so the estate
        # rule fires first; with that table stripped the airport rule is the
        # one that drops the terminal.
        self.assertIn(bs.drop_reason(terminal, era), ("estate", "airport"))
        only_airport = copy.deepcopy(era)
        only_airport["drop"].pop("post_war_estates")
        self.assertEqual(bs.drop_reason(terminal, only_airport), "airport")
        # Ciampino is a 1944 field and is deliberately not in the airport
        # table; its hangar survives the GHSL mask by building tag.
        xs, ys = transform("EPSG:4326", sc.CRS, [12.5910], [41.7989])
        hangar = footprint(rect(xs[0] - sc.ORIGIN_EASTING,
                                ys[0] - sc.ORIGIN_NORTHING, 30, 20),
                           {"building": "hangar", "aeroway": "hangar"},
                           ghsl=0.0)
        self.assertIsNone(bs.drop_reason(hangar, era))
        # Absent airport table = off: with the estate circle stripped too the
        # terminal is an ordinary building.
        without = copy.deepcopy(only_airport)
        without["drop"].pop("post_war_airports")
        self.assertIsNone(bs.drop_reason(terminal, without))

    def test_romano_bridge_tables_absent_are_off(self):
        era = sc.load_era("romano")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "bridge:structure": "cable-stayed",
             "highway": "primary"}, era, 1)
        self.assertEqual(reason, "bridge:cable-stayed")
        # The undated Pescara coastal viaduct is listed by id; absent the table
        # it is an ordinary secondary deck.
        self.assertEqual(net.classify_way(
            {"bridge": "viaduct", "highway": "secondary"}, era, 10669888)[2],
            "bridge_drop")
        without = copy.deepcopy(era)
        without["bridges"].pop("drop_structures")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "bridge:structure": "cable-stayed",
             "highway": "primary"}, without, 1)
        self.assertEqual((kind, reason), ("primary", "road"))
        without["bridges"].pop("drop")
        self.assertEqual(net.classify_way(
            {"bridge": "viaduct", "highway": "secondary"}, without, 10669888)[2],
            "road")

    def test_padano_works_escape_the_modern_slab_and_hall_rules(self):
        # R13: the 1944 works are escaped by name/tag. The Ex Fiat Lingotto
        # hall (51,558 m² building=retail) is above both the large_modern retail
        # threshold and the hall threshold; the Fiat Mirafiori `Corpo` halls are
        # large industrial buildings in an industrial landuse. With the escape
        # they stay; without it the same footprints drop, so the table is data
        # only and earlier eras are unchanged.
        era = copy.deepcopy(sc.load_era("padano"))
        for key in ("post_war_airports", "post_war_estates"):
            era["drop"].pop(key, None)
        lingotto = footprint(rect(0, 0, 200.0, 120.0),
                             {"building": "retail", "name": "Ex Fiat Lingotto",
                              "building:levels": "5"},
                             ghsl=1.0, landuse_kinds=())
        self.assertIsNone(bs.drop_reason(lingotto, era))
        self.assertEqual(bs.drop_reason(
            footprint(rect(0, 0, 200.0, 120.0),
                      {"building": "retail", "building:levels": "5"},
                      ghsl=1.0, landuse_kinds=()), era),
            "modern:retail")
        corpo = footprint(rect(0, 0, 200.0, 120.0),
                          {"building": "industrial", "name": "Corpo 1"},
                          ghsl=1.0, landuse_kinds=("industrial",))
        self.assertIsNone(bs.drop_reason(corpo, era))
        self.assertEqual(bs.drop_reason(
            footprint(rect(0, 0, 200.0, 120.0),
                      {"building": "industrial"},
                      ghsl=1.0, landuse_kinds=("industrial",)), era),
            "modern:industrial")
        slab = footprint(rect(0, 0, 90.0, 20.0),
                         {"building": "yes", "name": "Breda works"},
                         ghsl=1.0, core_kind="city", core_distance=5000.0)
        self.assertIsNone(bs.drop_reason(slab, era))
        self.assertEqual(bs.drop_reason(
            footprint(rect(0, 0, 90.0, 20.0), {"building": "yes"},
                      ghsl=1.0, core_kind="city", core_distance=5000.0),
            era), "slab")

    def test_padano_landuse_work_escape_and_airfield_ghsl_keep(self):
        # R13 diagnosis: `Ex Fiat Lingotto` is building=retail inside a
        # commercial landuse, so the landuse drop removed the 1923 factory
        # before the hall name escape could run. The named-work escape skips
        # only that drop. Airfield hangars stand outside the 1975 built-up mask
        # (Aviano, Villafranca) and need the R19 ghsl tag/building escapes.
        era = copy.deepcopy(sc.load_era("padano"))
        era["drop"].pop("post_war_airports", None)
        era["drop"].pop("post_war_estates", None)
        lingotto = footprint(rect(0, 0, 200.0, 120.0),
                             {"building": "retail", "name": "Ex Fiat Lingotto"},
                             ghsl=1.0, landuse_kinds=("commercial",))
        self.assertIsNone(bs.drop_reason(lingotto, era))
        shop = footprint(rect(0, 0, 15.0, 10.0), {"building": "house"},
                         ghsl=1.0, landuse_kinds=("commercial",))
        self.assertEqual(bs.drop_reason(shop, era), "landuse")
        hangar = footprint(rect(0, 0, 30.0, 20.0),
                           {"building": "hangar", "aeroway": "hangar"}, ghsl=0.0)
        self.assertIsNone(bs.drop_reason(hangar, era))
        unnamed = footprint(rect(0, 0, 30.0, 20.0), {"building": "yes"}, ghsl=0.0)
        self.assertEqual(bs.drop_reason(unnamed, era), "ghsl")

    def test_provencal_bridge_drop_list(self):
        # R14: the Pont de l'Europe at Avignon is a second crossing built
        # 1973-75 with no 1944 predecessor and no OSM start_date on its deck.
        # Its ways are listed by id; the period crossings (Daladier's 1972
        # same-site rebuild, the 1854/1915 rail bridges, Pont du Royaume) stay.
        era = sc.load_era("provencal")
        for way_id in (28210153, 28210155, 28210148, 28210151,
                       807386040, 807386043, 1533951367, 1533951369):
            self.assertIn(way_id, era["bridges"]["drop"])
        self.assertEqual(
            net.classify_way({"bridge": "yes", "highway": "primary"},
                             era, 28210153)[2], "bridge_drop")
        # Absent key = off: the same deck is an ordinary primary road.
        without = copy.deepcopy(era)
        without["bridges"].pop("drop")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "primary"}, without, 28210153)
        self.assertEqual((kind, reason), ("primary", "road"))
        # A period crossing with no id in the list still keeps itself.
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "secondary",
             "start_date": "1854"}, era, 1)
        self.assertEqual((kind, reason), ("secondary", "road"))
        # Tarascon's cable-stayed deck drops by structure, not by id.
        self.assertEqual(
            net.classify_way({"bridge": "yes", "bridge:structure":
                              "cable-stayed", "highway": "primary"},
                             era, 16704991)[2], "bridge:cable-stayed")

    def test_r16_modern_river_ships_are_dropped(self):
        # Prague/Wrocław/Szczecin map modern cruise ships and botels as
        # `building=ship|boat|houseboat` polygons on the river; the review
        # showed one as a large white hull at Prague. They are not 1944
        # structures and the large_modern entry drops every area size.
        import copy
        for era_name in ("czech", "polishwest"):
            with self.subTest(era=era_name):
                era = copy.deepcopy(sc.load_era(era_name))
                for building in ("ship", "boat", "houseboat"):
                    fp = footprint(rect(0, 0, 30, 8),
                                   {"building": building, "name": "Botel"},
                                   ghsl=1.0)
                    self.assertEqual(bs.drop_reason(fp, era),
                                     f"modern:{building}")

    def test_czech_and_polishwest_eras_cover_the_r16_bundles(self):
        # R16 is split by extract and palette (spec 0010 split rule): R16a
        # Czechia uses `czech`, R16b western Poland uses `polishwest`. Both
        # have the full archetype defaults, eight palette variants and the
        # diagnosis-driven estate/airport tables; the unnamed works halls are
        # pinned in `keep.osm_ids` (the R19 escape, absent = off).
        for era_name, palette_name, sites, airports in (
                ("czech", "czech",
                 {"Prague Jižní Město", "Prague Černý Most", "Brno Líšeň",
                  "Brno Bohunice", "Ostrava-Poruba", "Temelín", "Dukovany"},
                 {"Prague Václav Havel", "Brno Tuřany", "Ostrava Mošnov"}),
                ("polishwest", "polishwest",
                 {"Wrocław Kozanów", "Wrocław Nowy Dwór",
                  "Poznań Winogrady", "Poznań Rataje",
                  "Szczecin Pogodno", "Szczecin Słoneczne",
                  "Katowice Tysiąclecia", "Gdańsk Przymorze"},
                 {"Katowice Pyrzowice", "Wrocław Strachowice",
                  "Gdańsk Rębiechowo"})):
            with self.subTest(era=era_name):
                era = sc.load_era(era_name)
                defaults, roof_tags = bs.archetype_defaults(era)
                self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
                self.assertTrue(roof_tags)
                self.assertEqual(era["palette"], palette_name)
                self.assertEqual(era["drop"]["max_levels"], 6)
                self.assertTrue(era["keep"]["osm_ids"])
                estate_names = {site["name"]
                                for site in era["drop"]["post_war_estates"]["site"]}
                self.assertTrue(sites <= estate_names)
                airport_names = {site["name"]
                                 for site in era["drop"]["post_war_airports"]["site"]}
                self.assertTrue(airports <= airport_names)
                for table in (era["drop"]["post_war_estates"],
                              era["drop"]["post_war_airports"]):
                    for site in table["site"]:
                        with self.subTest(site=site["name"]):
                            self.assertGreater(site["radius_m"], 0)
                            self.assertGreaterEqual(
                                site["radius_m"], site.get("keep_core_m", 0))
                self.assertIn("aeroway",
                              era["drop"]["modern_halls"]["keep_tags"])
                palette = json.loads(
                    (ROOT / f"game/assets/structures/palettes/{palette_name}.json")
                    .read_text())
                self.assertEqual(sorted(palette["archetypes"]),
                                 sorted(sc.ARCHETYPES))
                self.assertGreaterEqual(len(palette["walls"]), 12)
                self.assertGreaterEqual(len(palette["roofs"]), 8)
                for archetype, entry in palette["archetypes"].items():
                    with self.subTest(archetype=archetype):
                        self.assertEqual(len(entry["walls"]), 8)
                        self.assertEqual(len(entry["roofs"]), 8)
                        self.assertTrue(all(0 <= i < len(palette["walls"])
                                            for i in entry["walls"]))
                        self.assertTrue(all(0 <= i < len(palette["roofs"])
                                            for i in entry["roofs"]))
                        self.assertIn(entry["style"], range(8))

    def test_r16_unnamed_works_halls_are_pinned(self):
        # Blechhammer, Monowitz, the Stettin shipyard and Danzig Schichau have
        # no start_date on their large halls. `keep.osm_ids` keeps the pinned
        # 1944 stand-ins; absent/empty = off, so the same hall falls to the
        # modern-hall rule (the R19 lesson).
        import copy
        for era_name, osm_id in (("czech", 86317710),
                                 ("polishwest", 877882334)):
            with self.subTest(era=era_name):
                era = copy.deepcopy(sc.load_era(era_name))
                fp = footprint(rect(0, 0, 90, 60),
                               {"building": "yes", "building:levels": "1"},
                               ghsl=1.0, landuse_kinds=("industrial",))
                fp.id = osm_id << 3
                self.assertIsNone(bs.drop_reason(fp, era))
                without = copy.deepcopy(era)
                without["keep"]["osm_ids"] = []
                self.assertEqual(bs.drop_reason(fp, without), "halls")
                without["keep"].pop("osm_ids")
                self.assertEqual(bs.drop_reason(fp, without), "halls")

    def test_r16_bridge_drop_lists(self):
        # R16a: the 1964 Zbraslavský most deck has no date; the period Vltava
        # decks (Charles 1402) are not listed. R16b: the 1970s Trasa Zamkowa
        # decks over the Stettin Oder are undated secondary; the period Oder
        # decks are not listed. Absent lists = off for earlier regions.
        czech = sc.load_era("czech")
        self.assertIn(1410999032, czech["bridges"]["drop"])
        self.assertNotIn(4053134, czech["bridges"]["drop"])
        polish = sc.load_era("polishwest")
        self.assertIn(23472484, polish["bridges"]["drop"])
        self.assertNotIn(160082728, polish["bridges"]["drop"])
        self.assertEqual(
            net.classify_way({"bridge": "yes", "highway": "secondary"},
                             czech, 1410999032)[2], "bridge_drop")
        self.assertEqual(
            net.classify_way({"bridge": "yes", "highway": "secondary"},
                             polish, 23472484)[2], "bridge_drop")
        self.assertEqual(
            net.classify_way({"bridge": "yes", "highway": "pedestrian",
                              "start_date": "1402"}, czech, 4053134),
            ("minor", 0, "bridge_keep"))

    def test_schottisch_bridge_drop_list(self):
        # R19 post-war crossings with no usable date/structure on the deck:
        # Skye (1995, undated trunk viaduct) is dropped by id, as are the Tay
        # Road, Forth Road and Kessock decks as a second guard. The period
        # crossings (Forth rail 1890, Tay rail 1887, Tyne 1928, High Level
        # 1849, Swing 1876, Ribblehead 1874, Glenfinnan 1901, Connel 1903) are
        # kept by the generic rules and are not listed. Absent = off.
        era = sc.load_era("schottisch")
        for way_id in (31962991, 207433996, 209424575, 4545833, 4475944):
            self.assertIn(way_id, era["bridges"]["drop"])
        self.assertNotIn(31962991, era["bridges"]["keep"])

    def test_englisch_bridge_keep_and_drop_lists(self):
        # R11 named crossings: the same-site 1972-80 Britannia rebuild and the
        # pedestrian Iron Bridge are drawn by id; the 1961 Tamar and Silver
        # Jubilee decks and the 1981 Humber decks are dropped by id because OSM
        # gives them no date. Absent lists = off (england keeps the same deck).
        era = sc.load_era("englisch")
        self.assertIn(36934852, era["bridges"]["keep"])
        self.assertIn(33181114, era["bridges"]["keep"])
        self.assertIn(3578235, era["bridges"]["keep"])
        for way_id in (155866686, 5007045, 3996808):
            self.assertIn(way_id, era["bridges"]["drop"])
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "primary"}, era, 155866686)
        self.assertEqual((kind, reason), (None, "bridge_drop"))
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "pedestrian"}, era, 33181114)
        self.assertEqual(kind, "minor")
        self.assertEqual(reason, "bridge_keep")
        old = sc.load_era("england")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "primary"}, old, 155866686)
        self.assertEqual((kind, reason), ("primary", "road"))

    def test_pannonian_era_and_palette_cover_the_r24_region(self):
        # R24's one era/palette covers Hungary and Slovakia. The opt-in tables
        # are the Budapest panel estates, Dunaújváros/Paks, Petržalka and the
        # Košice VSŽ site plus the 1950 Ferihegy airport circle; the 1944
        # works escape the slab/hall rules by tag and name.
        era = sc.load_era("pannonian")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "pannonian")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertIn("bunker", era["keep"]["military"])
        for name in ("train_station", "church", "farm", "barn"):
            self.assertIn(name, era["keep"]["building"])
        for name in ("works", "chimney", "water_tower", "crane"):
            self.assertIn(name, era["keep"]["man_made"])
        for name in ("Weiss", "Csepel", "Rába", "MÁVAG", "Apollo",
                     "Dubnica", "Zbrojovka"):
            self.assertIn(name, era["drop"]["modern_halls"]["keep_name_contains"])
            self.assertIn(name, era["drop"]["modern_slabs"]["keep_name_contains"])
        for key in ("aeroway", "railway"):
            self.assertIn(key, era["drop"]["modern_halls"]["keep_tags"])
            self.assertIn(key, era["drop"]["modern_slabs"]["keep_tags"])
        for hull in ("ship", "boat", "houseboat"):
            rule = next(r for r in era["drop"]["large_modern"]
                        if r["building"] == hull)
            self.assertEqual(rule["area_m2"], 0)
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Budapest Újpalota", "Budapest Békásmegyer",
                     "Budapest Havanna", "Budapest Óbuda panel",
                     "Budapest Óbuda lakótelep",
                     "Dunaújváros", "Paks", "Bratislava Petržalka",
                     "Bratislava Slovnaft", "Budapest Ferihegy (all)",
                     "Košice VSŽ"):
            self.assertIn(site, estates)
        for name in ("ZŤS", "Závody ťažkého strojárstva"):
            self.assertIn(name, era["drop"]["modern_halls"]["keep_name_contains"])
        airports = {site["name"] for site in era["drop"]["post_war_airports"]["site"]}
        self.assertIn("Budapest Ferihegy", airports)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        for name in ("Budapest", "Debrecen", "Szeged", "Miskolc", "Pécs",
                     "Győr", "Eger", "Bratislava", "Košice", "Banská Bystrica",
                     "Banská Štiavnica", "Levoča", "Bardejov"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 1400)
        self.assertIn("tram", era["railways"]["keep"])
        for structure in ("cable-stayed", "extradosed"):
            self.assertIn(structure, era["bridges"]["drop_structures"])
        # The Dubnica arms-works halls are pinned because OSM has no date or
        # name on them; `keep.osm_ids` is the only handle (the R19 lesson).
        self.assertIn(117015236, era["keep"]["osm_ids"])
        self.assertIn(117015368, era["keep"]["osm_ids"])
        # R24 bridges: the post-war Árpád and Most Apollo decks drop by id
        # (no OSM date), the same-site Budapest/Esztergom/Komárom decks stay.
        for way_id in (27834269, 46689592, 354070587, 114432157):
            self.assertIn(way_id, era["bridges"]["drop"])
        self.assertEqual(net.classify_way(
            {"bridge": "yes", "highway": "primary"}, era, 27834269)[2],
            "bridge_drop")
        self.assertEqual(net.classify_way(
            {"bridge": "yes", "highway": "primary"}, era, 26490814)[2],
            "road")
        self.assertEqual(net.classify_way(
            {"bridge": "yes", "railway": "rail"}, era, 251645252)[2], "rail")

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/pannonian.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertGreaterEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_pannonian_works_escape_the_modern_hall_and_slab_rules(self):
        # R24 diagnosis: the 1944 oil/arms works (Manfréd Weiss, Rába,
        # Dubnica) are large industrial halls. The name escapes keep them out
        # of `modern_halls`/`large_modern` and the `man_made=works` + period
        # date does the same without a name. An unnamed modern hall still
        # drops.
        era = copy.deepcopy(sc.load_era("pannonian"))
        era["drop"].pop("post_war_estates", None)
        era["drop"].pop("post_war_airports", None)
        for name in ("Manfréd Weiss Acélművek", "Rába Vagongyár",
                     "Dubnická zbrojovka"):
            fp = footprint(rect(0, 0, 60, 50),
                           {"building": "industrial", "name": name},
                           ghsl=1.0, landuse_kinds=("industrial",))
            with self.subTest(name=name):
                self.assertIsNone(bs.drop_reason(fp, era))
        works = footprint(rect(0, 0, 60, 50),
                          {"building": "warehouse", "man_made": "works",
                           "start_date": "1900"},
                          ghsl=1.0, landuse_kinds=("industrial",))
        self.assertIsNone(bs.drop_reason(works, era))
        unnamed = footprint(rect(0, 0, 60, 50), {"building": "industrial"},
                            ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(unnamed, era), "halls")
        # R24: the 23 unnamed Dubnica arms-works halls are pinned by OSM area
        # id, so the hall rule cannot drop the 1944 works fabric.
        pinned = footprint(rect(0, 0, 320, 188), {"building": "yes"},
                           ghsl=1.0, landuse_kinds=("industrial",))
        pinned.id = 117015236 << 3
        self.assertIsNone(bs.drop_reason(pinned, era))

    def test_sueddeutsch_era_and_palette_cover_the_r10_region(self):
        # R10's one era/palette covers the Franconian/Swabian, Old Bavarian,
        # alpine, Vierkanthof and Gründerzeit range; the diagnosis-driven
        # circle tables are present and the palette has eight variants.
        era = sc.load_era("sueddeutsch")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "sueddeutsch")
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertIn("bunker", era["keep"]["military"])
        self.assertIn("flak_tower", era["keep"]["military"])
        self.assertIn("Kugelfischer", era["drop"]["modern_halls"]["keep_name_contains"])
        for table in ("post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        names = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Munich Neuperlach", "Nuremberg Langwasser",
                     "Vienna Alterlaa", "Ingolstadt refineries",
                     "Zwentendorf nuclear plant"):
            self.assertIn(site, names)
        for site in era["drop"]["post_war_estates"]["site"]:
            self.assertGreater(site["radius_m"], 0)
            self.assertGreaterEqual(site["radius_m"], site["keep_core_m"])
        for site in era["drop"]["post_war_airports"]["site"]:
            self.assertGreater(site["radius_m"], 0)
        self.assertEqual(
            {site["name"] for site in era["drop"]["post_war_airports"]["site"]},
            {"Munich airport MUC", "Vienna Schwechat terminal"})
        self.assertIn("transportation",
                      era["drop"]["post_war_airports"]["building"])
        self.assertIn(11362300, era["bridges"]["keep"])
        self.assertIn(371685474, era["bridges"]["keep"])
        # The alpine farmhouse mix is the wide low-pitch roof, not the
        # North German steep Hallenhaus.
        eave, roofs, (pitch_lo, pitch_hi) = defaults["farmhouse"]
        self.assertLessEqual(pitch_hi, 32)
        self.assertIn("gable", roofs)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/sueddeutsch.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_nord_era_file_is_complete_and_has_the_r05_tables(self):
        era = sc.load_era("nord")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "nord")
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertIn("modern_slabs", era["drop"])
        self.assertIn("modern_halls", era["drop"])
        self.assertIn("cable-stayed", era["bridges"]["drop_structures"])
        sites = era["drop"]["new_towns"]["site"]
        names = {site["name"] for site in sites}
        self.assertIn("Villeneuve-d'Ascq", names)
        self.assertIn("Villeneuve-d'Ascq (Annappes)", names)
        self.assertIn("Villeneuve-d'Ascq (Ascq)", names)
        self.assertIn("Villeneuve-d'Ascq (Flers-Bourg)", names)
        self.assertIn("Grande-Synthe", names)
        for site in sites:
            with self.subTest(site=site["name"]):
                self.assertGreater(site["radius_m"], 0)
                # radius_m == keep_core_m is a core-only entry.
                self.assertGreaterEqual(site["radius_m"], site["keep_core_m"])
        estates = era["drop"]["post_war_estates"]["site"]
        self.assertIn("Euralille (Grand Palais)",
                      {site["name"] for site in estates})
        # The textile belt and the mining basin are keyed by name because the
        # 900 m rank radius classifies their terraces as rural farmhouses.
        for name in ("Roubaix", "Tourcoing", "Liévin", "Hénin-Beaumont"):
            with self.subTest(name=name):
                self.assertGreaterEqual(
                    era["ghsl"]["settlement_radius_names"][name], 2500)

    def test_nord_palette_covers_every_archetype(self):
        palette_path = ROOT / "game/assets/structures/palettes/nord.json"
        palette = json.loads(palette_path.read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        for name, entry in palette["archetypes"].items():
            with self.subTest(archetype=name):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_nord_sites_drop_the_new_town_and_keep_the_old_cores(self):
        # The R05 tables are data, but the coordinates must actually project to
        # the right local metres: a house 1 km from the modern Villeneuve centre
        # is a new_town drop, while the Annappes core and Fort-Mardyck survive.
        era = copy.deepcopy(sc.load_era("nord"))
        theatre = sc.Theatre("nord-test", sc.CRS, sc.ORIGIN_EASTING,
                             sc.ORIGIN_NORTHING,
                             (112000.0, 48000.0, 264000.0, 232000.0), "A", {},
                             Path("/tmp/does-not-exist.lock"))
        bs.prepare_era_sites(era, theatre)
        sites = {site["name"]: site
                 for site in era["drop"]["new_towns"]["site"]}

        def house(site, offset=0.0):
            return footprint(rect(site["east_m"] + offset, site["north_m"],
                                  12.0, 9.0), {"building": "house"}, ghsl=1.0)

        self.assertEqual(bs.drop_reason(house(sites["Villeneuve-d'Ascq"]),
                                        era), "new_town")
        self.assertIsNone(bs.drop_reason(
            house(sites["Villeneuve-d'Ascq (Annappes)"]), era))
        self.assertIsNone(bs.drop_reason(house(sites["Fort-Mardyck"]), era))
        self.assertEqual(bs.drop_reason(house(sites["Grande-Synthe"], 800.0),
                                        era), "new_town")
        estates = {site["name"]: site
                   for site in era["drop"]["post_war_estates"]["site"]}
        self.assertEqual(bs.drop_reason(house(estates["Euralille (Grand Palais)"]),
                                        era), "estate")
        # Absent key = off (other regions and a table-less R05 are unchanged).
        no_sites = copy.deepcopy(era)
        no_sites["drop"].pop("new_towns", None)
        self.assertIsNone(bs.drop_reason(
            house(sites["Villeneuve-d'Ascq"]), no_sites))
        no_estates = copy.deepcopy(era)
        no_estates["drop"].pop("post_war_estates", None)
        self.assertIsNone(bs.drop_reason(
            house(estates["Euralille (Grand Palais)"]), no_estates))

    def test_nord_town_radius_names_classify_textile_and_mining_terraces(self):
        # assign_settlements keys the radius by the place node's name. Liévin
        # (town) at 2 km and Roubaix at 3 km are townhouse fabric with the R05
        # overrides, rural with the rank radii alone.
        from rasterio.warp import transform

        def place(kind, east, north, name):
            lons, lats = transform(sc.CRS, "EPSG:4326",
                                   [sc.ORIGIN_EASTING + east],
                                   [sc.ORIGIN_NORTHING + north])
            return (kind, lons[0], lats[0], name)

        theatre = sc.Theatre("nord-test", sc.CRS, sc.ORIGIN_EASTING,
                             sc.ORIGIN_NORTHING,
                             (112000.0, 48000.0, 264000.0, 232000.0), "A", {},
                             Path("/tmp/does-not-exist.lock"))
        era = copy.deepcopy(sc.load_era("nord"))
        places = [place("town", 0.0, 0.0, "Liévin"),
                  place("town", 20000.0, 0.0, "Roubaix")]

        def pair():
            return (footprint(rect(2000.0, 0.0, 10.0, 10.0)),
                    footprint(rect(23000.0, 0.0, 10.0, 10.0)))

        lievin, roubaix = pair()
        bs.assign_settlements([lievin, roubaix], places, era, theatre)
        self.assertEqual(lievin.settlement, "town")
        self.assertEqual(roubaix.settlement, "town")
        no_names = copy.deepcopy(era)
        no_names["ghsl"].pop("settlement_radius_names", None)
        lievin, roubaix = pair()
        bs.assign_settlements([lievin, roubaix], places, no_names, theatre)
        self.assertEqual(lievin.settlement, "rural")
        self.assertEqual(roubaix.settlement, "rural")


    def test_bretagne_and_loire_era_files_are_complete(self):
        # R08a/R08b: both new era files carry every archetype, the post-war
        # circle tables and the built-density table; the palettes cover every
        # archetype with eight variants.
        for name, sites in (("bretagne", ("Rennes Villejean", "Rennes Maurepas",
                                          "Brest Bellevue")),
                            ("loire", ("Orléans-La Source", "Nantes Bellevue",
                                       "Tours Les Fontaines / Rives du Cher"))):
            with self.subTest(era=name):
                era = sc.load_era(name)
                defaults, roof_tags = bs.archetype_defaults(era)
                self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
                self.assertTrue(roof_tags)
                self.assertEqual(era["palette"], name)
                self.assertIn("post_war_estates", era["drop"])
                self.assertIn("post_war_airports", era["drop"])
                self.assertIn("built_density", era["ghsl"])
                self.assertIn("terminal",
                              era["drop"]["post_war_airports"]["aeroway"])
                names = {site["name"]
                         for site in era["drop"]["post_war_estates"]["site"]}
                for site in sites:
                    self.assertIn(site, names)
                for site in (era["drop"]["post_war_estates"]["site"]
                             + era["drop"]["post_war_airports"]["site"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site["keep_core_m"])
                if name == "bretagne":
                    self.assertIn(120303414, era["bridges"]["drop"])
                    self.assertIn(1423115033, era["bridges"]["keep"])
                else:
                    self.assertIn(234973995, era["bridges"]["drop"])
                    malakoff = {site["name"]: site
                                for site in era["drop"]["post_war_estates"]["site"]}
                    self.assertEqual(malakoff["Nantes Malakoff"]["radius_m"], 1100)

                palette = json.loads(
                    (ROOT / f"game/assets/structures/palettes/{name}.json")
                    .read_text())
                self.assertEqual(sorted(palette["archetypes"]),
                                 sorted(sc.ARCHETYPES))
                for archetype, entry in palette["archetypes"].items():
                    with self.subTest(era=name, archetype=archetype):
                        self.assertEqual(len(entry["walls"]), 8)
                        self.assertEqual(len(entry["roofs"]), 8)
                        self.assertTrue(all(0 <= i < len(palette["walls"])
                                            for i in entry["walls"]))
                        self.assertTrue(all(0 <= i < len(palette["roofs"])
                                            for i in entry["roofs"]))
                        self.assertIn(entry["style"], range(8))


class CellCapTests(unittest.TestCase):
    """Spec 0010 R04: the 2 km cell record cap mirrors the checker."""
    def record(self, rid, length, archetype="house", flags=sc.FLAG_DESTRUCTIBLE):
        return bs.Record(rid, 0.0, 0.0, 0.0, 0.0, length, 10.0, 5.0, 1, 40,
                         sc.ARCHETYPE_ID[archetype], 0, flags)

    def test_over_cap_cell_drops_smallest_and_keeps_towers_and_landmarks(self):
        cell = bs.Cell()
        tower = self.record(1, 7.0, "church_tower", sc.FLAG_MULTIPART)
        landmark = self.record(2, 8.0, "castle", sc.FLAG_LANDMARK)
        cell.records = [tower, landmark]
        for i in range(bs.MAX_CELL_RECORDS + 5):
            cell.records.append(self.record(100 + i, 10.0 + i * 0.01))
        dropped = bs.cap_cell_records({(-2, 3): cell})
        self.assertEqual(dropped, 7)
        self.assertEqual(len(cell.records), bs.MAX_CELL_RECORDS)
        ids = {r.id for r in cell.records}
        self.assertIn(tower.id, ids)
        self.assertIn(landmark.id, ids)
        self.assertNotIn(100, ids)      # the smallest house went first
        self.assertIn(100 + bs.MAX_CELL_RECORDS + 4, ids)

    def test_cell_under_the_cap_is_untouched(self):
        cell = bs.Cell()
        cell.records = [self.record(1, 10.0), self.record(2, 12.0)]
        before = list(cell.records)
        self.assertEqual(bs.cap_cell_records({(0, 0): cell}), 0)
        self.assertEqual(cell.records, before)


class ClassifyTests(unittest.TestCase):
    def test_bunker_is_a_fort_not_a_barn(self):
        # Brest's Base sous-marine is `building=yes` + `historic=bunker` on the
        # harbour edge; it must read as a concrete fort, not a 331 x 197 m barn.
        fp = footprint(rect(0.0, 0.0, 100.0, 60.0),
                       {"building": "yes", "historic": "bunker"},
                       settlement="rural")
        self.assertEqual(bs.classify(fp), "fort")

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


class WaterRuleTests(unittest.TestCase):
    """Spec 0010 R06: opt-in 1944-water and reclaimed-land drops."""

    class Mask:
        def __init__(self, classes):
            self.classes = classes

        def covers(self, east, north):
            return (east, north) in self.classes

        def class_at(self, east, north):
            return self.classes.get((east, north), 0)

    def water_era(self, **table):
        era = copy.deepcopy(ERA)
        era["drop"]["water_1944"] = {"fallback_height_m": 0.5, **table}
        return era

    def test_water_rule_absent_is_off(self):
        era = copy.deepcopy(ERA)
        era["drop"].pop("water_1944", None)
        fp = footprint(rect(0, 0, 12, 9), {"building": "farm"})
        bs.mark_water([fp], era, lambda e, n: 0.0)
        self.assertEqual(fp.water_reason, "")
        self.assertIsNone(bs.drop_reason(fp, era))
        self.assertIsNone(bs.point_water_reason(0.0, 0.0, 0.0, era))

    def test_mask_class_two_drops_and_land_keeps(self):
        era = self.water_era()
        mask = self.Mask({(100.0, 100.0): 2, (200.0, 100.0): 1})
        self.assertEqual(
            bs.point_water_reason(100.0, 100.0, 5.0, era, mask), "water_1944")
        self.assertIsNone(bs.point_water_reason(200.0, 100.0, -4.0, era, mask))

    def test_unknown_mask_cell_falls_back_to_height(self):
        era = self.water_era()
        mask = self.Mask({})
        self.assertEqual(
            bs.point_water_reason(300.0, 100.0, 0.5, era, mask), "water_1944")
        self.assertIsNone(bs.point_water_reason(300.0, 100.0, 1.0, era, mask))

    def test_water_runs_before_farm_keep(self):
        era = self.water_era()
        fp = footprint(rect(0, 0, 80, 20), {"building": "farm"}, water_reason="water_1944")
        self.assertEqual(bs.drop_reason(fp, era), "water_1944")

    def test_period_structures_on_water_are_exempt(self):
        era = self.water_era(keep_name_contains=["Afsluitdijk"])
        self.assertTrue(bs.water_exempt(
            {"highway": "trunk", "start_date": "1932"}, era))
        self.assertTrue(bs.water_exempt(
            {"highway": "trunk", "name": "Afsluitdijk"}, era))
        self.assertFalse(bs.water_exempt({"highway": "trunk"}, era))

    def test_reclaimed_land_circle_drops(self):
        era = copy.deepcopy(ERA)
        era["drop"]["reclaimed_land"] = {"site": [
            {"name": "reclaimed", "east_m": 1000.0, "north_m": 500.0,
             "radius_m": 500.0, "keep_core_m": 0.0}]}
        self.assertEqual(bs.point_reclaimed_reason(1200.0, 600.0, era),
                         "reclaimed_land")
        self.assertIsNone(bs.point_reclaimed_reason(1600.0, 500.0, era))
        era["drop"].pop("reclaimed_land")
        self.assertIsNone(bs.point_reclaimed_reason(1200.0, 600.0, era))

    def test_mark_water_uses_the_representative_point(self):
        # L-shape whose centroid lies in the notch but whose representative
        # point is on the solid arm (playbook §7); the mask is queried at the
        # representative point.
        era = self.water_era()
        polygon = Polygon([(0, 0), (30, 0), (30, 8), (8, 8), (8, 30), (0, 30)])
        fp = footprint(polygon, {"building": "farm"})
        mask = self.Mask({})
        queried = []

        class RecordingMask(self.Mask):
            def class_at(self, east, north):
                queried.append((east, north))
                return 1

        # Replace the real mask by patching the loader inside mark_water.
        with mock.patch.object(bs.water_mask, "load", return_value=RecordingMask({})):
            bs.mark_water([fp], era, lambda e, n: 0.0)
        self.assertEqual(fp.water_reason, "")
        self.assertTrue(queried)
        point = polygon.representative_point()
        self.assertAlmostEqual(queried[0][0], point.x, places=6)
        self.assertAlmostEqual(queried[0][1], point.y, places=6)


class NetworkTests(unittest.TestCase):
    def kind(self, tags):
        return net.classify_way(tags, ERA)[0]

    def theatre(self):
        return sc.Theatre(
            id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING,
            bounds_m=(-8000.0, -8000.0, 8000.0, 8000.0), tier="A",
            config={}, lock_path=Path("structures.lock.json"))

    def test_landmark_bridge_way_is_suppressed(self):
        # Pegasus Bridge: a primary-way bascule whose deck the landmark draws.
        tags = {"highway": "primary", "bridge": "movable",
                "bridge:movable": "bascule"}
        way = net.Way(30319467, tags, [(-60.0, 0.0), (0.0, 0.0)])
        result = net.process_way(self.theatre(), ERA, way, lambda e, n: 0.0,
                                 {30319467})
        self.assertEqual(result.kind, "primary")
        self.assertFalse(result.kept)
        self.assertEqual(result.landmark_bridge, 30319467)
        self.assertEqual(result.chunks, [])

        # The same way without the landmark becomes an ordinary bridge line.
        result = net.process_way(self.theatre(), ERA, way, lambda e, n: 0.0)
        self.assertTrue(result.kept)
        self.assertEqual(result.bridge, "bascule")
        self.assertTrue(result.chunks)

    def test_bridge_keep_list_overrides_a_post_war_date(self):
        tags = {"highway": "primary", "bridge": "yes", "start_date": "1948"}
        self.assertIsNone(net.classify_way(tags, ERA)[0])
        era = copy.deepcopy(ERA)
        era["bridges"]["keep"] = [4242, 4243, 4244]
        self.assertEqual(net.classify_way(tags, era, 4242)[0], "primary")
        self.assertIsNone(net.classify_way(tags, era, 9999)[0])
        # Absent list = off (the same way with an id is still dropped).
        self.assertIsNone(net.classify_way(tags, ERA, 4242)[0])

    def test_bridge_keep_maps_modern_road_classes(self):
        era = copy.deepcopy(ERA)
        era["bridges"]["keep"] = [4242, 4243, 4244]
        motorway = {"highway": "motorway", "bridge": "viaduct",
                    "start_date": "1955"}
        cycleway = {"highway": "cycleway", "bridge": "yes",
                    "start_date": "1298"}
        self.assertEqual(net.classify_way(motorway, era, 4243)[0], "primary")
        self.assertEqual(net.classify_way(cycleway, era, 4244)[0], "minor")
        # Venice's Ponte della Libertà (1933) is a one-way trunk today: the
        # dual-carriageway rule would drop it, so a kept id maps it to primary.
        trunk = {"highway": "trunk", "bridge": "yes", "oneway": "yes",
                 "start_date": "1933"}
        self.assertEqual(net.classify_way(trunk, era, 4242)[0], "primary")
        self.assertIsNone(net.classify_way(trunk, ERA, 4242)[0])
        # The list is still a *bridge* list: a motorway with a kept id but no
        # bridge tag stays dropped.
        no_bridge = {"highway": "motorway"}
        self.assertIsNone(net.classify_way(no_bridge, era, 4242)[0])

    def test_bridge_drop_list_drops_an_undated_post_war_crossing(self):
        # Luxembourg's 1966 Pont Grande-Duchesse Charlotte is mapped as an
        # undated primary deck over a `man_made=bridge` area with no structure
        # tag, so neither the date nor the structure rule can see it.
        tags = {"highway": "primary", "bridge": "yes"}
        self.assertEqual(net.classify_way(tags, ERA, 9882486)[0], "primary")
        era = copy.deepcopy(ERA)
        era["bridges"]["drop"] = [9882486]
        self.assertIsNone(net.classify_way(tags, era, 9882486)[0])
        self.assertEqual(net.classify_way(tags, era, 9999)[0], "primary")
        # Absent list = off (R01–R07 stay byte-identical).
        self.assertEqual(net.classify_way(tags, ERA, 9882486)[0], "primary")
        # A non-bridge way with a listed id is untouched, and `keep` wins if a
        # way ever appears in both lists.
        no_bridge = {"highway": "primary"}
        self.assertEqual(net.classify_way(no_bridge, era, 9882486)[0], "primary")
        era["bridges"]["keep"] = [9882486]
        self.assertEqual(net.classify_way(tags, era, 9882486)[0], "primary")

    def test_way_on_water_is_dropped_but_a_bridge_is_kept(self):
        era = copy.deepcopy(ERA)
        era["drop"]["water_1944"] = {"fallback_height_m": 0.5}
        road = net.Way(1, {"highway": "residential"}, [(0.0, 0.0), (100.0, 0.0)])
        bridge = net.Way(2, {"highway": "primary", "bridge": "yes"},
                         [(0.0, 0.0), (100.0, 0.0)])
        # The fixture origin is south of the polder mask, so an unknown cell
        # falls back to the height rule and 0 m is water.
        result = net.process_way(self.theatre(), era, road, lambda e, n: 0.0)
        self.assertIsNone(result.kind)
        self.assertEqual(result.reason, "water_1944")
        result = net.process_way(self.theatre(), era, bridge, lambda e, n: 0.0)
        self.assertEqual(result.kind, "primary")
        self.assertTrue(result.kept)

    def test_build_network_records_landmark_bridges(self):
        ways = [net.Way(30319467,
                        {"highway": "primary", "bridge": "movable",
                         "bridge:movable": "bascule"},
                        [(-60.0, 0.0), (0.0, 0.0)]),
                net.Way(1, {"highway": "primary"}, [(-60.0, 20.0), (0.0, 20.0)])]
        network, stats = net.build_network(self.theatre(), ERA, ways,
                                           lambda e, n: 0.0, {30319467})
        self.assertEqual(stats["landmark_bridges"], [30319467])
        self.assertEqual(stats["bridges"], {})
        self.assertEqual(stats["kinds"], {"primary": 1})
        lines = [line for chunks in network.values() for line in chunks]
        self.assertEqual(len(lines), 1)
        self.assertFalse(lines[0].flags & sc.LINE_BRIDGE)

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

    def test_cable_stayed_bridge_is_dropped(self):
        # Brotonne 1977 has no start_date in OSM; the structure alone dates it.
        self.assertIsNone(self.kind({"highway": "primary", "bridge": "yes",
                                     "bridge:structure": "cable-stayed"}))
        self.assertEqual(self.kind({"highway": "primary", "bridge": "yes",
                                    "bridge:structure": "suspension"}), "primary")

    def test_modern_structure_inherited_from_area(self):
        # The area carries cable-stayed; an untagged deck inherits it and drops.
        area = net.Way(1, {"man_made": "bridge",
                           "bridge:structure": "cable-stayed"},
                       [(-60.0, -20.0), (60.0, -20.0), (60.0, 20.0),
                        (-60.0, 20.0), (-60.0, -20.0)])
        deck = net.Way(2, {"highway": "primary", "bridge": "yes"},
                       [(-50.0, 0.0), (50.0, 0.0)])
        self.assertEqual(net.inherit_bridge_dates(
            [deck], net.bridge_area_ways([area]), {},
            ERA["bridges"]["drop_structures"]), 1)
        self.assertEqual(deck.tags["bridge:structure"], "cable-stayed")
        self.assertIsNone(net.classify_way(deck.tags, ERA)[0])
        # A period structure is not copied, so ordinary bridge typing is stable.
        arch = net.Way(3, {"man_made": "bridge", "bridge:structure": "arch"},
                       [(-60.0, -20.0), (60.0, -20.0), (60.0, 20.0),
                        (-60.0, 20.0), (-60.0, -20.0)])
        plain = net.Way(4, {"highway": "primary", "bridge": "yes"},
                        [(-50.0, 0.0), (50.0, 0.0)])
        self.assertEqual(net.inherit_bridge_dates(
            [plain], net.bridge_area_ways([arch]), {},
            ERA["bridges"]["drop_structures"]), 0)
        self.assertNotIn("bridge:structure", plain.tags)

    def test_bridge_date_inherited_from_area(self):
        # A modern deck way often carries no date of its own; the enclosing
        # man_made=bridge area does (Pont de Brotonne, 1977).
        area = net.Way(1, {"man_made": "bridge", "start_date": "1977"},
                       [(-60.0, -20.0), (60.0, -20.0), (60.0, 20.0),
                        (-60.0, 20.0), (-60.0, -20.0)])
        deck = net.Way(2, {"highway": "primary", "bridge": "yes"},
                       [(-50.0, 0.0), (50.0, 0.0)])
        self.assertEqual(net.inherit_bridge_dates(
            [deck], net.bridge_area_ways([area]), {}), 1)
        self.assertEqual(deck.tags["start_date"], "1977")
        self.assertIsNone(net.classify_way(deck.tags, ERA)[0])

    def test_bridge_date_inherited_from_relation(self):
        relation = (500, {"type": "bridge", "opening_date": "1995"},
                    [("w", 2, ""), ("n", 3, "")])
        tags = net.relation_bridge_tags([relation])
        self.assertEqual(tags[2]["opening_date"], "1995")
        self.assertNotIn(3, tags)  # non-way members are not way ids
        deck = net.Way(2, {"highway": "primary", "bridge": "yes"},
                       [(-40.0, 0.0), (40.0, 0.0)])
        self.assertEqual(net.inherit_bridge_dates([deck], [], tags), 1)
        self.assertEqual(deck.tags["opening_date"], "1995")
        self.assertIsNone(net.classify_way(deck.tags, ERA)[0])

    def test_bridge_date_does_not_override_or_touch_other_ways(self):
        area = net.Way(1, {"man_made": "bridge", "start_date": "1977"},
                       [(-60.0, -20.0), (60.0, -20.0), (60.0, 20.0),
                        (-60.0, 20.0), (-60.0, -20.0)])
        dated = net.Way(2, {"highway": "primary", "bridge": "yes",
                            "start_date": "1935"}, [(-50.0, 0.0), (50.0, 0.0)])
        road = net.Way(3, {"highway": "primary"}, [(-50.0, 5.0), (50.0, 5.0)])
        self.assertEqual(net.inherit_bridge_dates(
            [dated, road], net.bridge_area_ways([area]), {}), 0)
        self.assertEqual(dated.tags["start_date"], "1935")
        self.assertNotIn("start_date", road.tags)

    def test_post_war_motorway_bridge_is_dropped(self):
        # A motorway deck is dropped as a road whether or not it is a bridge;
        # the post-war crossing then never becomes a bridge line.
        for highway in ("motorway", "motorway_link"):
            with self.subTest(highway=highway):
                tags = {"highway": highway, "bridge": "yes"}
                self.assertIsNone(self.kind(tags))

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

    def test_long_bridge_is_split_within_midpoint_slack(self):
        # Paris R03 found a rail way tagged bridge=yes over 7.9 km. It must be
        # chunked, or its midpoint assignment leaves the block by kilometres.
        way = net.Way(77, {"railway": "rail", "bridge": "yes"},
                      [(0.0, 0.0), (0.0, 7900.0)])
        result = net.process_way(self.theatre(), ERA, way, lambda e, n: 0.0)
        self.assertTrue(result.kept)
        self.assertEqual(result.bridge, "truss")
        self.assertGreater(len(result.chunks), 1)
        for _grid, _x, _y, line in result.chunks:
            self.assertTrue(line.flags & sc.LINE_BRIDGE)
            self.assertLessEqual(net.line_length(line.points),
                                 net.BRIDGE_CHUNK_M + 1e-6)

    def test_block_over_cap_drops_smallest_prisms(self):
        meshes, areas = [], []
        ring = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]
        triangles = [(0, 1, 2), (0, 2, 3)]
        for index in range(bs.BLOCK_MAX_MESHES + 10):
            meshes.append(sc.Mesh(index, 0, 0, 0, 0, 3.0, 0.0, [ring], triangles))
            areas.append(float(index))
        blob, dropped, kept = bs.encode_block_within_caps(
            1, 2, [], meshes, areas, [])
        _x, _y, _records, out, _lines = sc.decode_cell_full(blob)
        self.assertEqual((dropped, kept, len(out)),
                         (10, bs.BLOCK_MAX_MESHES, bs.BLOCK_MAX_MESHES))
        self.assertEqual(min(mesh.id for mesh in out), 10)

    def test_codec_round_trip_with_lines(self):
        lines = [sc.Line(sc.LINE_KIND_ID["rail"], sc.LINE_BRIDGE, sc.BRIDGE_ID["truss"], 3.8,
                         [(1.5, 2.5), (80.0, 2.5)])]
        x, y, records, meshes, out = sc.decode_cell_full(sc.encode_cell(1, 2, [], [], lines))
        self.assertEqual((records, meshes), ([], []))
        self.assertEqual(out[0].kind, sc.LINE_KIND_ID["rail"])
        self.assertEqual(out[0].bridge, sc.BRIDGE_ID["truss"])
        self.assertEqual(out[0].points, [(1.5, 2.5), (80.0, 2.5)])


class PostWarStreetTests(unittest.TestCase):
    """Spec 0010 R04 follow-up: new-town/estate street grids are not 1944."""

    def theatre(self):
        return sc.Theatre(
            id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING,
            bounds_m=(-8000.0, -8000.0, 8000.0, 8000.0), tier="A",
            config={}, lock_path=Path("structures.lock.json"))

    def era(self, **tables):
        era = copy.deepcopy(ERA)
        for key in ("new_towns", "post_war_estates"):
            era["drop"].pop(key, None)
        era["drop"].update(tables)
        return era

    @staticmethod
    def site(**kwargs):
        entry = {"name": "Test", "east_m": 0.0, "north_m": 0.0, "radius_m": 2000.0,
                 "keep_core_m": 300.0}
        entry.update(kwargs)
        return entry

    @staticmethod
    def street(tags=None, points=None):
        return (points or [(-100.0, 500.0), (100.0, 500.0)],
                tags or {"highway": "residential"})

    def test_new_town_drops_the_residential_lane_grid(self):
        era = self.era(new_towns={"site": [self.site()]})
        points, tags = self.street()
        self.assertEqual(net.post_war_street_reason(tags, points, era),
                         ("new_town_street", "Test"))

    def test_midpoint_outside_the_site_or_inside_the_core_is_kept(self):
        era = self.era(new_towns={"site": [self.site()]})
        outside = [(-3000.0, 0.0), (-2500.0, 0.0)]
        self.assertIsNone(net.post_war_street_reason(
            {"highway": "residential"}, outside, era))
        core = [(-100.0, 0.0), (100.0, 0.0)]
        self.assertIsNone(net.post_war_street_reason(
            {"highway": "residential"}, core, era))

    def test_major_roads_and_dated_pre_war_streets_survive(self):
        era = self.era(new_towns={"site": [self.site()]})
        points, _ = self.street()
        for highway in ("primary", "secondary", "tertiary", "trunk"):
            self.assertIsNone(net.post_war_street_reason(
                {"highway": highway}, points, era))
        self.assertIsNone(net.post_war_street_reason(
            {"highway": "residential", "start_date": "1935"}, points, era))

    def test_absent_tables_are_off(self):
        points, tags = self.street()
        self.assertIsNone(net.post_war_street_reason(tags, points, ERA))
        way = net.Way(1, tags, points)
        result = net.process_way(self.theatre(), ERA, way, lambda e, n: 0.0)
        self.assertEqual(result.kind, "minor")
        self.assertTrue(result.kept)
        self.assertIsNone(result.street_site)

    def test_build_network_reports_drops_per_zone(self):
        era = self.era(new_towns={"site": [self.site()]})
        ways = [net.Way(1, {"highway": "residential"},
                        [(-100.0, 1000.0), (100.0, 1000.0)]),
                net.Way(2, {"highway": "primary"},
                        [(-100.0, 100.0), (100.0, 100.0)])]
        network, stats = net.build_network(self.theatre(), era, ways,
                                           lambda e, n: 0.0)
        self.assertEqual(stats["street_drops"], {"Test": 1})
        self.assertEqual(stats["kinds"], {"primary": 1})
        lines = [line for chunks in network.values() for line in chunks]
        self.assertEqual(len(lines), 1)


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

    def test_wgs84_bounds_enclose_the_whole_rectangle(self):
        # A UTM edge is not a WGS84 parallel: the R19 north edge reaches
        # 58.813 N at local east -192 km, above both north corners (58.750 N
        # west, 58.771 N east). The OSM read filter uses this box; corner-only
        # sampling dropped the Cape Wrath buildings on the east extension.
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            self.write_region(root, [-424000, 528000, 0, 1064000])
            with mock.patch.object(sc, "THEATRES", root):
                theatre = sc.load_theatre("fixture-region-1944")
        west, south, east, north = theatre.wgs84_bounds()
        from rasterio.warp import transform

        w, s, e, n = theatre.read_bounds()
        steps = 256
        xs: list[float] = []
        ys: list[float] = []
        for index in range(steps + 1):
            t = index / steps
            x = w + (e - w) * t
            y = s + (n - s) * t
            xs.extend((x, x, w, e))
            ys.extend((s, n, y, y))
        lons, lats = transform(
            theatre.crs, "EPSG:4326",
            [theatre.origin_e + x for x in xs],
            [theatre.origin_n + y for y in ys])
        self.assertGreaterEqual(min(lons), west)
        self.assertGreaterEqual(min(lats), south)
        self.assertLessEqual(max(lons), east)
        self.assertLessEqual(max(lats), north)
        self.assertGreater(north, 58.81)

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


class LandmarkSchemaTests(unittest.TestCase):
    """landmarks.toml schema and footprint helpers (spec 0009 step 13a)."""

    def write_toml(self, text: str) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "landmarks.toml"
        path.write_text(text)
        return path

    def theatre(self) -> sc.Theatre:
        return sc.Theatre(
            id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING,
            bounds_m=(-8000.0, -8000.0, 8000.0, 8000.0), tier="A",
            config={}, lock_path=Path("structures.lock.json"))

    OSM_ENTRY = (
        '[[landmark]]\n'
        'id = "a-castle"\n'
        'name = "A Castle"\n'
        'kind = "castle"\n'
        'source = "osm"\n'
        'osm = "way/42"\n'
        'height_m = 10.0\n')

    MANUAL_ENTRY = (
        '[[landmark]]\n'
        'id = "a-church"\n'
        'name = "A Church"\n'
        'kind = "church"\n'
        'source = "manual"\n'
        'lat = 49.22\n'
        'lon = -0.36\n'
        'heading_deg = 90.0\n'
        'length_m = 30.0\n'
        'width_m = 12.0\n'
        'height_m = 9.0\n')

    NODE_ENTRY = (
        '[[landmark]]\n'
        'id = "a-light"\n'
        'name = "A Light"\n'
        'kind = "lighthouse"\n'
        'source = "osm"\n'
        'osm = "node/42"\n'
        'heading_deg = 0.0\n'
        'length_m = 8.0\n'
        'width_m = 8.0\n'
        'height_m = 38.0\n')

    CATHEDRAL_ENTRY = (
        '[[landmark]]\n'
        'id = "a-cathedral"\n'
        'name = "A Cathedral"\n'
        'kind = "cathedral"\n'
        'source = "manual"\n'
        'lat = 49.22\n'
        'lon = -0.36\n'
        'heading_deg = 90.0\n'
        'length_m = 120.0\n'
        'width_m = 40.0\n'
        'height_m = 30.0\n')

    LINEAR_ENTRY = (
        '[[landmark]]\n'
        'id = "a-bridge"\n'
        'name = "A Bridge"\n'
        'kind = "bridge_bascule"\n'
        'source = "osm"\n'
        'osm = "way/42"\n'
        'width_m = 9.0\n'
        'height_m = 3.0\n')

    DAM_ENTRY = (
        '[[landmark]]\n'
        'id = "a-dam"\n'
        'name = "A Dam"\n'
        'kind = "dam"\n'
        'source = "osm"\n'
        'osm = "way/42"\n'
        'width_m = 9.0\n'
        'height_m = 30.0\n')

    WORKS_ENTRY = (
        '[[landmark]]\n'
        'id = "a-works"\n'
        'name = "A Works"\n'
        'kind = "works"\n'
        'source = "osm"\n'
        'osm = "way/42"\n'
        'height_m = 30.0\n')

    BELFRY_ENTRY = (
        '[[landmark]]\n'
        'id = "a-belfry"\n'
        'name = "A Belfry"\n'
        'kind = "belfry"\n'
        'source = "manual"\n'
        'lat = 49.22\n'
        'lon = -0.36\n'
        'heading_deg = 0.0\n'
        'length_m = 8.0\n'
        'width_m = 8.0\n'
        'height_m = 75.0\n')

    ARCH_ENTRY = (
        '[[landmark]]\n'
        'id = "an-arch"\n'
        'name = "An Arch Bridge"\n'
        'kind = "bridge_arch"\n'
        'source = "osm"\n'
        'osm = "way/42"\n'
        'width_m = 9.0\n'
        'height_m = 24.0\n')

    PEN_ENTRY = (
        '[[landmark]]\n'
        'id = "a-pen"\n'
        'name = "A U-boat Pen"\n'
        'kind = "pen"\n'
        'source = "osm"\n'
        'osm = "way/42"\n'
        'height_m = 20.0\n')

    def test_missing_file_means_no_landmarks(self):
        self.assertEqual(lm.load_landmarks(Path("/nonexistent/landmarks.toml")), [])

    def test_osm_entry_defaults(self):
        spec = lm.load_landmarks(self.write_toml(self.OSM_ENTRY))[0]
        self.assertEqual(spec.style, "")
        self.assertTrue(spec.replace_generic)
        self.assertIsNone(spec.chimneys)
        self.assertIsNone(spec.west_towers_m)
        self.assertIsNone(spec.crossing_m)
        self.assertIsNone(spec.crossing_spire)
        self.assertIsNone(spec.west_spire)
        self.assertIsNone(spec.west_tower_side)
        self.assertIsNone(spec.crossing_dome)
        self.assertEqual(lm.osm_area_id(spec.osm), 84)          # way 42 → 2×42
        self.assertEqual(lm.osm_area_id("relation/42"), 85)     # relation → 2n+1

    def test_authored_model_fits_envelope_without_changing_procedural_bytes(self):
        ring = ((0., 0.), (20., 0.), (20., 10.), (0., 10.))
        centre = (9., 4.)
        plain = lm.load_landmarks(self.write_toml(self.OSM_ENTRY))[0]
        authored = lm.load_landmarks(self.write_toml(
            self.OSM_ENTRY + 'model = "model-castle"\nmodel_heading_deg = 358\n'))[0]
        legacy = lm.Landmark(plain, ring, centre)
        override = lm.Landmark(authored, ring, centre)
        with mock.patch.object(lm, "landmark_key", return_value=0xF000000000000001):
            entry = lm.landmark_entry("fixture", legacy, (0, 0))
            with_model = lm.landmark_entry("fixture", override, (0, 0))
        self.assertEqual(json.dumps(entry).encode(), (
            b'{"key": 17293822569102704641, "id": "a-castle", "name": "A Castle", '
            b'"kind": "castle", "style": "", "height_m": 10.0, "replace_generic": true, '
            b'"ring": [[0.0, 0.0], [20.0, 0.0], [20.0, 10.0], [0.0, 10.0]], '
            b'"centre": [9.0, 4.0], "cell": [0, 0]}'))
        self.assertEqual(with_model.pop("model"), {
            "id": "model-castle", "heading_deg": 0.0,
            "size_m": [10., 20.], "offset_m": [1., 1.],
        })
        self.assertEqual(json.dumps(with_model), json.dumps(entry))
        self.assertEqual(bs.landmark_cache_payload(legacy), bs.landmark_cache_payload(override))

    def test_authored_model_requires_safe_slug_and_direction_hint(self):
        for extra in ('model = "../bad"\nmodel_heading_deg = 90\n',
                      'model = "safe"\n', 'model_heading_deg = 90\n',
                      'model = "safe"\nmodel_heading_deg = 360\n'):
            with self.subTest(extra=extra), self.assertRaisesRegex(SystemExit, "model"):
                lm.load_landmarks(self.write_toml(self.OSM_ENTRY + extra))

    def test_authored_model_supports_bascule_fallback(self):
        entry = (
            '[[landmark]]\n'
            'id = "a-bridge"\n'
            'name = "A Bridge"\n'
            'kind = "bridge_bascule"\n'
            'source = "osm"\n'
            'osm = "way/42"\n'
            'width_m = 20.0\n'
            'height_m = 65.0\n'
            'model = "a-bridge"\n'
            'model_heading_deg = 20\n')
        spec = lm.load_landmarks(self.write_toml(entry))[0]
        self.assertEqual(spec.model, "a-bridge")
        self.assertEqual(spec.kind, "bridge_bascule")

    def test_authored_model_supports_pen_shell(self):
        # Round 2: a pen may opt into an authored shell; absent `model` is the
        # procedural recipe and the old bundle bytes (other regions' pens).
        ring = ((0., 0.), (20., 0.), (20., 10.), (0., 10.))
        centre = (9., 4.)
        base = self.PEN_ENTRY + 'roof_m = 5.6\nbays = 11\nwater_deg = 225.0\n'
        plain = lm.load_landmarks(self.write_toml(base))[0]
        shell = lm.load_landmarks(self.write_toml(
            base + 'model = "model-pen"\nmodel_heading_deg = 315.3\n'))[0]
        self.assertEqual(shell.model, "model-pen")
        self.assertEqual(shell.kind, "pen")
        with mock.patch.object(lm, "landmark_key", return_value=0xF000000000000001):
            entry = lm.landmark_entry("fixture", lm.Landmark(plain, ring, centre), (0, 0))
            with_model = lm.landmark_entry("fixture", lm.Landmark(shell, ring, centre), (0, 0))
        self.assertNotIn("model", entry)
        self.assertEqual(with_model["model"]["id"], "model-pen")
        self.assertEqual(with_model.pop("model")["size_m"], [10.0, 20.0])
        self.assertEqual(json.dumps(with_model), json.dumps(entry))

    def test_authored_model_still_rejects_bridge_arch_and_dam(self):
        for entry in (self.ARCH_ENTRY, self.DAM_ENTRY):
            with self.subTest(kind=entry), self.assertRaisesRegex(SystemExit, "model"):
                lm.load_landmarks(self.write_toml(
                    entry + 'model = "a-model"\nmodel_heading_deg = 20\n'))


        # Spec 0010 Belarus round 3: `ground_fit = "max_skirt"` is an opt-in
        # key on an authored model; absent keeps the single-contact placement
        # and the old bundle bytes.
        ring = ((0., 0.), (20., 0.), (20., 10.), (0., 10.))
        centre = (9., 4.)
        base = self.OSM_ENTRY + 'model = "model-castle"\nmodel_heading_deg = 358\n'
        plain = lm.load_landmarks(self.write_toml(base))[0]
        skirt = lm.load_landmarks(self.write_toml(
            base + 'ground_fit = "max_skirt"\n'))[0]
        self.assertEqual(skirt.ground_fit, "max_skirt")
        self.assertIsNone(plain.ground_fit)
        with mock.patch.object(lm, "landmark_key", return_value=0xF000000000000001):
            entry = lm.landmark_entry("fixture", lm.Landmark(plain, ring, centre), (0, 0))
            fitted = lm.landmark_entry("fixture", lm.Landmark(skirt, ring, centre), (0, 0))
        self.assertNotIn("ground_fit", entry)
        self.assertEqual(fitted.pop("ground_fit"), "max_skirt")
        self.assertEqual(json.dumps(fitted), json.dumps(entry))

    def test_ground_fit_rejects_invalid_values(self):
        base = self.OSM_ENTRY + 'model = "model-castle"\nmodel_heading_deg = 358\n'
        for extra, reason in (('ground_fit = "flat"\n', "ground_fit"),
                              ('ground_fit = 1\n', "ground_fit")):
            with self.subTest(extra=extra), self.assertRaisesRegex(SystemExit, reason):
                lm.load_landmarks(self.write_toml(base + extra))
        with self.assertRaisesRegex(SystemExit, "ground_fit"):
            lm.load_landmarks(self.write_toml(
                self.OSM_ENTRY + 'ground_fit = "max_skirt"\n'))

    def test_ground_fit_absent_in_every_shipped_landmarks_toml_except_opt_ins(self):
        # Regression guard for bundle bytes: no shipped toml opts in except
        # the round-3 Belarus/Poland-east fixes, and every entry without the
        # key emits no "ground_fit" field.
        opt_ins = {("belarus-1944", "nesvizh-castle"),
                   ("poland-east-1944", "brest-fortress"),
                   ("poland-east-1944", "st-johns-warsaw"),
                   ("poland-east-1944", "branicki-palace"),
                   ("italy-north-1944", "basilica-di-superga"),
                   ("ukraine-west-1944", "kyiv-st-andrew-church"),
                   ("ukraine-west-1944", "lviv-st-george-cathedral"),
                   ("italy-central-south-1944", "monte-cassino-abbey"),
                   ("italy-central-south-1944", "st-peters-basilica"),
                   ("italy-central-south-1944", "colosseum"),
                   ("italy-central-south-1944", "castel-sant-angelo"),
                   ("italy-central-south-1944", "pantheon-rome"),
                   ("italy-central-south-1944", "castel-nuovo"),
                   ("poland-west-1944", "wawel-castle"),
                   ("poland-west-1944", "wawel-cathedral"),
                   ("yugoslavia-nw-1944", "ljubljana-castle"),
                   ("yugoslavia-nw-1944", "bled-castle"),
                   ("denmark-norway-1944", "kronborg-castle"),
                   ("denmark-norway-1944", "akershus-fortress"),
                   ("denmark-norway-1944", "bergen-hakonshallen"),
                   ("denmark-norway-1944", "bergen-rosenkrantz-tower"),
                   ("denmark-norway-1944", "bergen-bryggen"),
                   ("baltics-1944", "tallinn-toompea-castle"),
                   ("baltics-1944", "vilnius-gediminas-tower"),
                   ("baltics-1944", "narva-hermann-castle"),
                   ("balkans-south-1944", "gjirokaster-castle"),
                   ("france-southeast-1944", "fourviere"),
                   ("france-southeast-1944", "hospices-beaune"),
                   ("france-southeast-1944", "clermont-cathedral"),
                   ("france-southeast-1944", "bastille"),
                   ("france-southeast-1944", "vichy-opera")}
        ring = ((0., 0.), (20., 0.), (20., 10.), (0., 10.))
        for path in sorted(lm.THEATRES.glob("*/landmarks.toml")):
            theatre = path.parent.name
            for spec in lm.load_landmarks(path):
                entry = lm.landmark_entry(
                    theatre, lm.Landmark(spec, ring, (0., 0.)), (0, 0))
                if (theatre, spec.id) in opt_ins:
                    self.assertEqual(entry.get("ground_fit"), "max_skirt")
                else:
                    self.assertNotIn("ground_fit", entry,
                                     f"{theatre}/{spec.id} must not opt in")

    def test_tower_fields_parsed(self):
        text = (
            self.MANUAL_ENTRY +
            'west_towers_m = 46.0\n'
            'crossing_m = 70.0\n'
            'crossing_spire = false\n')
        spec = lm.load_landmarks(self.write_toml(text))[0]
        self.assertEqual(spec.west_towers_m, 46.0)
        self.assertEqual(spec.crossing_m, 70.0)
        self.assertIs(spec.crossing_spire, False)

    def test_zero_tower_fields_are_present(self):
        text = self.MANUAL_ENTRY + 'west_towers_m = 0\ncrossing_m = 0\n'
        spec = lm.load_landmarks(self.write_toml(text))[0]
        self.assertEqual(spec.west_towers_m, 0.0)
        self.assertEqual(spec.crossing_m, 0.0)
        self.assertIsNone(spec.crossing_spire)

    def test_tower_fields_validation(self):
        cases = {
            "west negative": self.MANUAL_ENTRY + 'west_towers_m = -1.0\n',
            "crossing negative": self.MANUAL_ENTRY + 'crossing_m = -1.0\n',
            "west below ridge": self.MANUAL_ENTRY + 'west_towers_m = 9.0\n',
            "crossing below ridge": self.MANUAL_ENTRY + 'crossing_m = 9.0\n',
            "west on castle": self.OSM_ENTRY + 'west_towers_m = 40.0\n',
            "crossing on castle": self.OSM_ENTRY + 'crossing_m = 40.0\n',
            "spire flag on castle": self.OSM_ENTRY + 'crossing_spire = true\n',
            "spire flag not bool": self.MANUAL_ENTRY + 'crossing_spire = "yes"\n',
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                path = self.write_toml(text)
                with self.assertRaises(SystemExit) as raised:
                    lm.load_landmarks(path)
                self.assertIn("[[landmark]]", str(raised.exception))
                self.assertIn("a-church" if "castle" not in label else "a-castle",
                              str(raised.exception))

    def test_landmark_entry_emits_only_present_tower_fields(self):
        ring = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0))
        plain = lm.load_landmarks(self.write_toml(self.MANUAL_ENTRY))[0]
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(plain, ring, (5.0, 5.0)), (0, 0))
        for key in ("west_towers_m", "crossing_m", "crossing_spire"):
            self.assertNotIn(key, entry)
        text = (self.MANUAL_ENTRY + 'west_towers_m = 46.0\n'
                'crossing_m = 70.0\ncrossing_spire = false\n')
        spec = lm.load_landmarks(self.write_toml(text))[0]
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(spec, ring, (5.0, 5.0)), (0, 0))
        self.assertEqual(entry["west_towers_m"], 46.0)
        self.assertEqual(entry["crossing_m"], 70.0)
        self.assertIs(entry["crossing_spire"], False)

    def test_keep_and_chimney_overrides_parsed_and_emitted(self):
        ring = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0))
        castle = lm.load_landmarks(self.write_toml(
            self.OSM_ENTRY + 'keep_m = 27.0\n'))[0]
        self.assertEqual(castle.keep_m, 27.0)
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(castle, ring, (5.0, 5.0)), (0, 0))
        self.assertEqual(entry["keep_m"], 27.0)
        works = lm.load_landmarks(self.write_toml(
            self.WORKS_ENTRY + 'chimneys = 2\nchimney_m = 103.0\n'))[0]
        self.assertEqual(works.chimney_m, 103.0)
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(works, ring, (5.0, 5.0)), (0, 0))
        self.assertEqual(entry["chimney_m"], 103.0)
        self.assertEqual(entry["params"], {"chimneys": 2})

    def test_keep_and_chimney_overrides_validation(self):
        cases = {
            "keep on church": self.MANUAL_ENTRY + 'keep_m = 40.0\n',
            "keep below walls": self.OSM_ENTRY + 'keep_m = 9.0\n',
            "chimney on castle": self.OSM_ENTRY + 'chimney_m = 100.0\n',
            "chimney without count": self.WORKS_ENTRY + 'chimney_m = 100.0\n',
            "chimney below works": self.WORKS_ENTRY
            + 'chimneys = 2\nchimney_m = 20.0\n',
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(SystemExit):
                    lm.load_landmarks(self.write_toml(text))

    def test_west_tower_silhouette_and_dome_parsed(self):
        text = (self.CATHEDRAL_ENTRY + 'west_towers_m = 58.0\n'
                'west_spire = false\nwest_tower_side = "south"\n'
                'crossing_m = 90.0\ncrossing_dome = true\n')
        spec = lm.load_landmarks(self.write_toml(text))[0]
        self.assertIs(spec.west_spire, False)
        self.assertEqual(spec.west_tower_side, "south")
        self.assertIs(spec.crossing_dome, True)

    def test_west_tower_side_default_is_absent(self):
        spec = lm.load_landmarks(self.write_toml(self.CATHEDRAL_ENTRY))[0]
        self.assertIsNone(spec.west_spire)
        self.assertIsNone(spec.west_tower_side)
        self.assertIsNone(spec.crossing_dome)

    def test_west_tower_silhouette_and_dome_validation(self):
        cases = {
            "west_spire on castle": self.OSM_ENTRY + 'west_spire = false\n',
            "west_spire not bool": self.MANUAL_ENTRY + 'west_spire = "no"\n',
            "side on church": self.MANUAL_ENTRY + 'west_tower_side = "south"\n',
            "side value": self.CATHEDRAL_ENTRY + 'west_tower_side = "east"\n',
            "dome on castle": self.OSM_ENTRY + 'crossing_dome = true\n',
            "dome not bool": self.MANUAL_ENTRY + 'crossing_dome = 1\n',
            "dome without crossing": self.MANUAL_ENTRY + 'crossing_dome = true\n',
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(SystemExit) as raised:
                    lm.load_landmarks(self.write_toml(text))
                self.assertIn("[[landmark]]", str(raised.exception))

    def test_west_tower_silhouette_and_dome_emitted_only_when_present(self):
        ring = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0))
        plain = lm.load_landmarks(self.write_toml(self.CATHEDRAL_ENTRY))[0]
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(plain, ring, (5.0, 5.0)), (0, 0))
        for key in ("west_spire", "west_tower_side", "crossing_dome"):
            self.assertNotIn(key, entry)
        text = (self.CATHEDRAL_ENTRY + 'west_towers_m = 58.0\n'
                'west_spire = false\nwest_tower_side = "south"\n'
                'crossing_m = 90.0\ncrossing_dome = true\n')
        spec = lm.load_landmarks(self.write_toml(text))[0]
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(spec, ring, (5.0, 5.0)), (0, 0))
        self.assertIs(entry["west_spire"], False)
        self.assertEqual(entry["west_tower_side"], "south")
        self.assertIs(entry["crossing_dome"], True)

    def test_belfry_fields_parsed_and_emitted(self):
        ring = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0))
        plain = lm.load_landmarks(self.write_toml(self.BELFRY_ENTRY))[0]
        self.assertIsNone(plain.shaft_m)
        self.assertIsNone(plain.top)
        self.assertEqual(plain.width_m, 8.0)
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(plain, ring, (5.0, 5.0)), (0, 0))
        self.assertEqual(entry["width_m"], 8.0)
        self.assertNotIn("shaft_m", entry)
        self.assertNotIn("top", entry)
        text = self.BELFRY_ENTRY + 'shaft_m = 61.0\ntop = "lantern"\n'
        spec = lm.load_landmarks(self.write_toml(text))[0]
        self.assertEqual(spec.shaft_m, 61.0)
        self.assertEqual(spec.top, "lantern")
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(spec, ring, (5.0, 5.0)), (0, 0))
        self.assertEqual(entry["shaft_m"], 61.0)
        self.assertEqual(entry["top"], "lantern")

    def test_belfry_fields_validation(self):
        cases = {
            "shaft on castle": self.OSM_ENTRY + 'shaft_m = 6.0\n',
            "top on church": self.MANUAL_ENTRY + 'top = "spire"\n',
            "shaft not below height": self.BELFRY_ENTRY + 'shaft_m = 75.0\n',
            "shaft negative": self.BELFRY_ENTRY + 'shaft_m = -1.0\n',
            "bad top": self.BELFRY_ENTRY + 'top = "onion"\n',
            "top not string": self.BELFRY_ENTRY + 'top = 1\n',
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(SystemExit) as raised:
                    lm.load_landmarks(self.write_toml(text))
                self.assertIn("[[landmark]]", str(raised.exception))

    def test_belfry_closed_way_accepts_width_as_recipe_parameter(self):
        text = self.OSM_ENTRY.replace('kind = "castle"', 'kind = "belfry"')
        text += 'width_m = 9.0\n'
        spec = lm.load_landmarks(self.write_toml(text))[0]
        theatre = self.theatre()
        points = [(-0.36, 49.22), (-0.3599, 49.22), (-0.3599, 49.2201),
                  (-0.36, 49.2201), (-0.36, 49.22)]
        ring, centre, linear = lm.shape_ring(theatre, spec, points, closed=True)
        self.assertFalse(linear)
        self.assertGreaterEqual(len(ring), 3)
        # The same width on a closed castle way is still rejected.
        castle = lm.load_landmarks(self.write_toml(
            self.OSM_ENTRY + 'width_m = 9.0\n'))[0]
        with self.assertRaises(SystemExit):
            lm.shape_ring(theatre, castle, points, closed=True)


    def test_arch_bridge_fields_parsed_and_emitted(self):
        ring = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0))
        plain = lm.load_landmarks(self.write_toml(self.ARCH_ENTRY))[0]
        self.assertIsNone(plain.spans)
        self.assertIsNone(plain.towers_m)
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(plain, ring, (5.0, 5.0)), (0, 0))
        self.assertNotIn("params", entry)
        self.assertNotIn("towers_m", entry)
        text = (self.ARCH_ENTRY + 'spans = 3\nstyle = "through"\n'
                'towers_m = 18.0\n')
        spec = lm.load_landmarks(self.write_toml(text))[0]
        self.assertEqual(spec.spans, 3)
        self.assertEqual(spec.style, "through")
        self.assertEqual(spec.towers_m, 18.0)
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(spec, ring, (5.0, 5.0)), (0, 0))
        self.assertEqual(entry["params"], {"spans": 3})
        self.assertEqual(entry["towers_m"], 18.0)
        # A deck arch with neither spans nor towers emits only the style.
        deck = lm.load_landmarks(self.write_toml(
            self.ARCH_ENTRY + 'style = "deck"\n'))[0]
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(deck, ring, (5.0, 5.0)), (0, 0))
        self.assertEqual(entry["style"], "deck")
        self.assertNotIn("params", entry)
        self.assertNotIn("towers_m", entry)

    def test_arch_bridge_fields_validation(self):
        cases = {
            "spans on castle": self.OSM_ENTRY + 'spans = 2\n',
            "zero spans": self.ARCH_ENTRY + 'spans = 0\n',
            "fractional spans": self.ARCH_ENTRY + 'spans = 1.5\n',
            "boolean spans": self.ARCH_ENTRY + 'spans = true\n',
            "bad arch style": self.ARCH_ENTRY + 'style = "suspension"\n',
            "towers on arch": self.ARCH_ENTRY + 'towers = 2\n',
            "towers_m on church": self.MANUAL_ENTRY + 'towers_m = 8.0\n',
            "zero towers_m": self.ARCH_ENTRY + 'towers_m = 0.0\n',
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(SystemExit) as raised:
                    lm.load_landmarks(self.write_toml(text))
                self.assertIn("[[landmark]]", str(raised.exception))

    def test_dam_crest_towers_parsed_and_emitted(self):
        ring = ((0.0, 0.0), (100.0, 0.0), (100.0, 9.0), (0.0, 9.0))
        plain = lm.load_landmarks(self.write_toml(self.DAM_ENTRY))[0]
        self.assertIsNone(plain.towers)
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(plain, ring, (50.0, 4.5)), (0, 0))
        self.assertNotIn("params", entry)
        spec = lm.load_landmarks(self.write_toml(
            self.DAM_ENTRY + 'towers = 2\n'))[0]
        self.assertEqual(spec.towers, 2)
        self.assertIsNone(spec.towers_m)
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(spec, ring, (50.0, 4.5)), (0, 0))
        self.assertEqual(entry["params"], {"towers": 2})
        self.assertNotIn("towers_m", entry)
        spec = lm.load_landmarks(self.write_toml(
            self.DAM_ENTRY + 'towers = 2\ntowers_m = 12.0\n'))[0]
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(spec, ring, (50.0, 4.5)), (0, 0))
        self.assertEqual(entry["params"], {"towers": 2})
        self.assertEqual(entry["towers_m"], 12.0)

    def test_dam_crest_towers_validation(self):
        cases = {
            "towers on church": self.MANUAL_ENTRY + 'towers = 2\n',
            "negative towers": self.DAM_ENTRY + 'towers = -1\n',
            "fractional towers": self.DAM_ENTRY + 'towers = 1.5\n',
            "towers_m without towers": self.DAM_ENTRY + 'towers_m = 8.0\n',
            "zero towers_m": self.DAM_ENTRY + 'towers = 2\ntowers_m = 0.0\n',
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(SystemExit) as raised:
                    lm.load_landmarks(self.write_toml(text))
                self.assertIn("[[landmark]]", str(raised.exception))

    def test_dam_upstream_bearing_parsed_and_emitted(self):
        spec = lm.load_landmarks(self.write_toml(self.DAM_ENTRY + 'upstream_deg = 90\n'))[0]
        self.assertEqual(spec.upstream_deg, 90.0)
        ring = ((0.0, 0.0), (100.0, 0.0), (100.0, 9.0), (0.0, 9.0))
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(spec, ring, (50.0, 4.5)), (0, 0))
        self.assertEqual(entry["params"], {"upstream_deg": 90.0})
        # Absent key → no params object, so existing landmarks stay byte-identical.
        plain = lm.load_landmarks(self.write_toml(self.DAM_ENTRY))[0]
        self.assertIsNone(plain.upstream_deg)
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(plain, ring, (50.0, 4.5)), (0, 0))
        self.assertNotIn("params", entry)

    def test_dam_upstream_bearing_validation(self):
        cases = {
            "negative": self.DAM_ENTRY + 'upstream_deg = -1\n',
            "above 360": self.DAM_ENTRY + 'upstream_deg = 361\n',
            "on a castle": self.OSM_ENTRY + 'upstream_deg = 90\n',
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(SystemExit) as raised:
                    lm.load_landmarks(self.write_toml(text))
                self.assertIn("upstream_deg", str(raised.exception))

    def test_pen_fields_parsed_and_emitted(self):
        ring = ((0.0, 0.0), (80.0, 0.0), (80.0, 40.0), (0.0, 40.0))
        plain = lm.load_landmarks(self.write_toml(self.PEN_ENTRY))[0]
        self.assertIsNone(plain.roof_m)
        self.assertIsNone(plain.bays)
        self.assertIsNone(plain.water_deg)
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(plain, ring, (40.0, 20.0)), (0, 0))
        self.assertNotIn("params", entry)
        text = (self.PEN_ENTRY + 'roof_m = 4.0\nbays = 8\n'
                'water_deg = 205.0\n')
        spec = lm.load_landmarks(self.write_toml(text))[0]
        self.assertEqual(spec.roof_m, 4.0)
        self.assertEqual(spec.bays, 8)
        self.assertEqual(spec.water_deg, 205.0)
        entry = lm.landmark_entry(
            "fixture", lm.Landmark(spec, ring, (40.0, 20.0)), (0, 0))
        self.assertEqual(entry["params"],
                         {"roof_m": 4.0, "bays": 8, "water_deg": 205.0})

    def test_pen_fields_validation(self):
        cases = {
            "roof on castle": self.OSM_ENTRY + 'roof_m = 4.0\n',
            "roof zero": self.PEN_ENTRY + 'roof_m = 0.0\n',
            "roof above height": self.PEN_ENTRY + 'roof_m = 20.0\n',
            "bays on castle": self.OSM_ENTRY + 'bays = 4\n',
            "bays negative": self.PEN_ENTRY + 'bays = -1\n',
            "bays fractional": self.PEN_ENTRY + 'bays = 1.5\n',
            "bays boolean": self.PEN_ENTRY + 'bays = true\n',
            "water on castle": self.OSM_ENTRY + 'water_deg = 200.0\n',
            "water negative": self.PEN_ENTRY + 'water_deg = -1.0\n',
            "water above 360": self.PEN_ENTRY + 'water_deg = 361.0\n',
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(SystemExit) as raised:
                    lm.load_landmarks(self.write_toml(text))
                self.assertIn("[[landmark]]", str(raised.exception))

    def test_node_entry_supplies_rectangle(self):
        spec = lm.load_landmarks(self.write_toml(self.NODE_ENTRY))[0]
        self.assertEqual(lm.osm_object_ref(spec.osm), ("node", 42))
        self.assertEqual((spec.heading_deg, spec.length_m, spec.width_m),
                         (0.0, 8.0, 8.0))
        with self.assertRaises(SystemExit):
            lm.osm_area_id(spec.osm)

    def test_linear_way_is_buffered_to_the_ring(self):
        spec = lm.load_landmarks(self.write_toml(self.LINEAR_ENTRY))[0]
        theatre = self.theatre()
        # ~110 m of easting at this latitude; 9 m wide, flat caps.
        points = [(-0.36, 49.22), (-0.3585, 49.22)]
        ring, centre, linear = lm.shape_ring(theatre, spec, points, closed=False)
        self.assertTrue(linear)
        polygon = Polygon(ring)
        self.assertTrue(polygon.is_valid)
        corners = list(polygon.minimum_rotated_rectangle.exterior.coords)
        edges = [math.dist(corners[i], corners[i + 1]) for i in range(4)]
        self.assertAlmostEqual(min(edges), 9.0, delta=0.1)
        xs, ys = lm._project(theatre, [p[0] for p in points],
                             [p[1] for p in points])
        self.assertAlmostEqual(max(edges), math.dist((xs[0], ys[0]),
                                                     (xs[1], ys[1])), delta=1.0)
        from shapely.geometry import Point
        self.assertTrue(polygon.contains(Point(centre)))

    def test_linear_way_without_width_fails(self):
        spec = lm.load_landmarks(
            self.write_toml(self.LINEAR_ENTRY.replace('width_m = 9.0\n', '')))[0]
        with self.assertRaises(SystemExit) as raised:
            lm.shape_ring(self.theatre(), spec,
                          [(-0.36, 49.22), (-0.3585, 49.22)], closed=False)
        self.assertIn("width_m", str(raised.exception))

    def test_closed_way_rejects_linear_fields(self):
        spec = lm.load_landmarks(self.write_toml(self.LINEAR_ENTRY))[0]
        with self.assertRaises(SystemExit) as raised:
            lm.shape_ring(self.theatre(), spec,
                          [(-0.36, 49.22), (-0.35, 49.22), (-0.35, 49.21),
                           (-0.36, 49.22)], closed=True)
        self.assertIn("closed way", str(raised.exception))

    def test_key_high_nibble_and_slug_crc(self):
        import zlib
        key = lm.landmark_key("normandy-1944", "caen-castle")
        self.assertEqual(key, 0xF000000000000000
                         | zlib.crc32(b"normandy-1944:caen-castle"))
        self.assertEqual(key >> 60, 0xF)

    def test_manual_rectangle_heading_east(self):
        spec = lm.load_landmarks(self.write_toml(self.MANUAL_ENTRY))[0]
        theatre = self.theatre()
        ring, centre = lm.manual_ring(theatre, spec.lat, spec.lon,
                                      spec.heading_deg, spec.length_m, spec.width_m)
        # Heading 90° is east: the 30 m axis runs east/west, the 12 m across.
        xs = [e for e, _ in ring]
        ys = [n for _, n in ring]
        self.assertAlmostEqual(max(xs) - min(xs), 30.0, places=2)
        self.assertAlmostEqual(max(ys) - min(ys), 12.0, places=2)
        self.assertAlmostEqual(centre[0], (min(xs) + max(xs)) / 2.0, places=2)
        self.assertAlmostEqual(centre[1], (min(ys) + max(ys)) / 2.0, places=2)
        # Counter-clockwise (positive signed area) and not closed.
        area = sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
                   - ring[(i + 1) % len(ring)][0] * ring[i][1] for i in range(4)) / 2
        self.assertAlmostEqual(area, 360.0, places=1)
        self.assertNotEqual(ring[0], ring[-1])

    def test_invalid_entries_fail_loudly_and_name_the_entry(self):
        cases = {
            "unknown key": self.OSM_ENTRY + 'colour = "red"\n',
            "missing name": self.OSM_ENTRY.replace('name = "A Castle"\n', ""),
            "bad slug": self.OSM_ENTRY.replace('id = "a-castle"', 'id = "A Castle"'),
            "bad kind": self.OSM_ENTRY.replace('kind = "castle"', 'kind = "obelisk"'),
            "bad source": self.OSM_ENTRY.replace('source = "osm"', 'source = "web"'),
            "osm source without osm": self.OSM_ENTRY.replace('osm = "way/42"\n', ""),
            "osm source with manual fields": self.OSM_ENTRY + 'lat = 49.2\n',
            "node missing size": self.NODE_ENTRY.replace('width_m = 8.0\n', ""),
            "node with lat": self.NODE_ENTRY + 'lat = 49.2\n',
            "way with heading": self.LINEAR_ENTRY + 'heading_deg = 12.0\n',
            "bad osm reference": self.OSM_ENTRY.replace('way/42', 'area/42'),
            "manual source without size": self.MANUAL_ENTRY.replace(
                'width_m = 12.0\n', ""),
            "manual source with osm": self.MANUAL_ENTRY + 'osm = "way/42"\n',
            "non-bool replace_generic": self.OSM_ENTRY + 'replace_generic = "yes"\n',
            "height not positive": self.OSM_ENTRY.replace('height_m = 10.0',
                                                          'height_m = 0.0'),
            "duplicate id": self.OSM_ENTRY + self.OSM_ENTRY,
        }
        for label, text in cases.items():
            with self.subTest(case=label):
                path = self.write_toml(text)
                with self.assertRaises(SystemExit) as raised:
                    lm.load_landmarks(path)
                self.assertIn("[[landmark]]", str(raised.exception))
                slug = ("A Castle" if label == "bad slug"
                        else "a-light" if label.startswith("node")
                        else "a-bridge" if label.startswith("way")
                        else "a-church" if label.startswith("manual")
                        else "a-castle")
                self.assertIn(slug, str(raised.exception))


class LandmarkCheckerTests(unittest.TestCase):
    """check_structures.landmark_issues validates landmarks.json (step 13a)."""

    def entry(self, **overrides):
        entry = {
            "key": 0xF000000000000001,
            "id": "a-castle",
            "name": "A Castle",
            "kind": "castle",
            "style": "",
            "height_m": 10.0,
            "replace_generic": True,
            "ring": [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]],
            "centre": [5.0, 5.0],
            "cell": [0, 0],
        }
        entry.update(overrides)
        return entry

    def issues(self, entries, version=1):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        (root / "landmarks.json").write_text(
            json.dumps({"version": version, "landmarks": entries}))
        return cs.landmark_issues(root / "manifest.json", 2000.0)

    def test_valid_file(self):
        self.assertEqual(self.issues([self.entry()]), [])

    def test_authored_model_placement(self):
        model = {"id": "castle", "heading_deg": 90, "size_m": [10, 10], "offset_m": [0, 0]}
        self.assertEqual(self.issues([self.entry(model=model)]), [])
        for bad in (None, model | {"id": "../castle"}, model | {"heading_deg": 360},
                    model | {"size_m": [0, 10]}, model | {"offset_m": [0, True]}):
            with self.subTest(bad=bad):
                self.assertIn("invalid authored model placement",
                              " ".join(self.issues([self.entry(model=bad)])))

    def test_bad_version(self):
        self.assertTrue(any("version" in text for text in self.issues(
            [self.entry()], version=2)))

    def test_duplicate_ids_and_keys(self):
        self.assertTrue(any("duplicate id" in text for text in self.issues(
            [self.entry(), self.entry(key=0xF000000000000002)])))
        self.assertTrue(any("duplicate key" in text for text in self.issues(
            [self.entry(), self.entry(id="another")])))

    def test_key_high_nibble(self):
        self.assertTrue(any("high nibble" in text for text in self.issues(
            [self.entry(key=0x1000000000000001)])))

    def test_unknown_kind(self):
        self.assertTrue(any("kind" in text for text in self.issues(
            [self.entry(kind="obelisk")])))

    def test_rings(self):
        self.assertTrue(any("3 points" in text for text in self.issues(
            [self.entry(ring=[[0.0, 0.0], [10.0, 0.0]])])))
        bowtie = [[0.0, 0.0], [10.0, 10.0], [10.0, 0.0], [0.0, 10.0]]
        self.assertTrue(any("self-intersects" in text for text in self.issues(
            [self.entry(ring=bowtie)])))

    def test_centre_and_cell(self):
        self.assertTrue(any("outside" in text for text in self.issues(
            [self.entry(centre=[20.0, 5.0])])))
        self.assertTrue(any("cell" in text for text in self.issues(
            [self.entry(cell=[1, 0])])))
        # A centre past 2,000 m belongs to cell 1, and the checker accepts it.
        self.assertEqual(self.issues([self.entry(
            ring=[[2000.0, 0.0], [2010.0, 0.0], [2010.0, 10.0], [2000.0, 10.0]],
            centre=[2005.0, 5.0], cell=[1, 0])]), [])


class NetworkStatsCheckerTests(unittest.TestCase):
    """check_structures.network_issues validates landmark-suppressed bridges."""

    def manifest(self, bridges):
        return {"counts": {"network": {"landmark_bridges": bridges}}}

    def test_valid_and_missing(self):
        self.assertEqual(cs.network_issues(self.manifest([30319467])), [])
        self.assertEqual(cs.network_issues(self.manifest([])), [])
        self.assertEqual(cs.network_issues({"counts": {}}), [])

    def test_invalid_ids(self):
        for bridges in ([0], ["30319467"], [True], [30319467, 30319467],
                        [5, 1]):
            with self.subTest(bridges=bridges):
                self.assertTrue(cs.network_issues(self.manifest(bridges)))


class TileTests(unittest.TestCase):
    """64 km build-tile index math and the bucket intersection rule (P4a)."""

    def test_tile_of_point_handles_aligned_and_negative_points(self):
        self.assertEqual(bs.tile_of_point(0.0, 0.0), (0, 0))
        self.assertEqual(bs.tile_of_point(-1.0, -1.0), (-1, -1))
        self.assertEqual(bs.tile_of_point(bs.TILE_SIZE_M, 0.0), (1, 0))
        self.assertEqual(bs.tile_of_point(bs.TILE_SIZE_M - 0.001, 0.0), (0, 0))

    def test_tile_bounds_are_aligned_to_multiples_of_64_km(self):
        self.assertEqual(bs.tile_bounds((0, 0)), (0.0, 0.0, 64000.0, 64000.0))
        self.assertEqual(bs.tile_bounds((-1, -2)),
                         (-64000.0, -128000.0, 0.0, -64000.0))

    def test_fixture_region_spans_four_tiles(self):
        self.assertEqual(sorted(bs.region_tiles((-8000.0, -8000.0, 8000.0, 8000.0))),
                         [(-1, -1), (-1, 0), (0, -1), (0, 0)])

    def test_region_tiles_exclude_the_tile_at_an_open_east_edge(self):
        # [0, 64000) lies in exactly one tile column/row; the tile starting at
        # east/north is not part of the region.
        self.assertEqual(bs.region_tiles((0.0, 0.0, 64000.0, 64000.0)), [(0, 0)])

    def test_bucket_rule_includes_the_3_km_read_margin(self):
        tiles = [(0, 0)]
        self.assertEqual(bs.tiles_for_bbox((500.0, 500.0, 600.0, 600.0), tiles),
                         [(0, 0)])
        # 2.9 km west of the tile reaches it through the margin; 3.1 km does not.
        self.assertEqual(bs.tiles_for_bbox((-2900.0, 500.0, -2800.0, 600.0), tiles),
                         [(0, 0)])
        self.assertEqual(bs.tiles_for_bbox((-3100.0, 500.0, -3050.0, 600.0), tiles),
                         [])

    def test_bucket_rule_splits_an_origin_straddling_object(self):
        # The fixture's tile-edge house pair straddles x = 0 and must land in
        # both tile columns so each side can count the other as a neighbour.
        tiles = [(-1, 0), (0, 0)]
        self.assertEqual(sorted(bs.tiles_for_bbox((-25.0, 200.0, 25.0, 210.0), tiles)),
                         [(-1, 0), (0, 0)])

    def test_output_cell_follows_the_simplified_centroid_at_a_tile_edge(self):        # A 10 x 5 m footprint with a 0.29 m zig-zag on its west edge: the
        # unsimplified centroid is west of x = 0, the simplify(0.3) centroid
        # east. Output ownership must use the cell key (east) and the tile must
        # be derived from that cell, not from the old centroid (west).
        polygon = Polygon([(-4.975, 0.0), (5.025, 0.0), (5.025, 5.0),
                           (-4.975, 5.0), (-4.975, 4.375), (-5.265, 2.5),
                           (-4.975, 0.625)])
        fp = footprint(polygon, {"building": "house"})
        original = polygon.centroid
        simplified = bs.output_polygon(fp).centroid
        self.assertLess(original.x, 0.0)
        self.assertGreater(simplified.x, 0.0)
        theatre = sc.Theatre(
            id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING, bounds_m=(-8000.0, -8000.0, 8000.0, 8000.0),
            tier="A", config={}, lock_path=Path("structures.lock.json"))
        # The old rule (original centroid) chose the west tile.
        self.assertEqual(bs.tile_of_point(original.x, original.y), (-1, 0))
        # The one ownership point is the cell key from the simplified centroid.
        cell = bs.output_cell(fp, theatre.cell_size)
        self.assertEqual(cell, (0, 0))
        self.assertEqual(bs.grid_tile("cell", *cell, theatre), (0, 0))

    def test_generated_tower_can_fall_in_the_neighbouring_block_tile(self):
        # A 400 m nave whose centroid is just east of the 64 km edge puts its
        # west-end tower in block (7, 0), which tile (0, 0) owns (spec 0010 P4c).
        polygon = Polygon([(63900.0, -100.0), (64300.0, -100.0),
                           (64300.0, 100.0), (63900.0, 100.0)])
        fp = footprint(polygon, {"building": "church"})
        theatre = sc.Theatre(
            id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING, bounds_m=(-8000.0, -8000.0, 8000.0, 8000.0),
            tier="A", config={}, lock_path=Path("structures.lock.json"))
        self.assertEqual(bs.grid_tile("cell", *bs.output_cell(fp, 2000.0), theatre),
                         (1, 0))
        towers = bs.generate_margin_towers(
            theatre, [fp], ERA, [], lambda east, north: 10.0)
        self.assertEqual(len(towers), 1)
        tower = towers[0]
        self.assertLess(tower.east, bs.TILE_SIZE_M)
        block = (math.floor(tower.east / 8000.0), math.floor(tower.north / 8000.0))
        self.assertEqual(block, (7, 0))
        self.assertEqual(bs.grid_tile("block", *block, theatre), (0, 0))

    def test_build_blocks_skips_a_tower_block_owned_by_another_tile(self):
        # That tower is written by the block owner, not by the footprint's tile.
        tower = bs.Record(1, 63900.0, 1000.0, 10.0, 0.0,
                          6.0, 6.0, 20.0, sc.ROOF_ID["spire"], 75,
                          sc.ARCHETYPE_ID["church_tower"], 0,
                          sc.FLAG_DESTRUCTIBLE | sc.FLAG_MULTIPART)
        theatre = sc.Theatre(
            id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING, bounds_m=(-8000.0, -8000.0, 128000.0, 8000.0),
            tier="A", config={}, lock_path=Path("structures.lock.json"))
        with tempfile.TemporaryDirectory() as name:
            out = Path(name)
            entries, _skipped = bs.build_blocks(
                theatre, [], [tower], out, {}, [], clean=False, summary=False,
                tile=(1, 0))
            self.assertEqual(entries, [])
            self.assertFalse((out / "blocks/b_7_0.bin").exists())
            entries, _skipped = bs.build_blocks(
                theatre, [], [tower], out, {}, [], clean=False, summary=False,
                tile=(0, 0))
            self.assertEqual([entry["file"] for entry in entries],
                             ["blocks/b_7_0.bin"])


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


def write_local_poly(path: Path, points) -> None:
    """Write a Geofabrik-style .poly ring from local-metre fixture points."""
    from rasterio.warp import transform

    xs = [sc.ORIGIN_EASTING + east for east, _ in points]
    ys = [sc.ORIGIN_NORTHING + north for _, north in points]
    lons, lats = transform(sc.CRS, "EPSG:4326", xs, ys)
    lines = ["local", "1"]
    lines.extend(f"    {lon:.7f}    {lat:.7f}" for lon, lat in zip(lons, lats))
    lines.extend(["END", "END", ""])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines))


class ExtractOwnershipTests(unittest.TestCase):
    """``ownership = "extracts"``: per-object ownership by the country outline."""

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="iron-skies-own-")
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)

    def test_parse_ownership_defaults_to_bounds_and_rejects_typos(self):
        self.assertEqual(sc.parse_ownership({}, "x"), "bounds")
        self.assertEqual(sc.parse_ownership({"ownership": "extracts"}, "x"),
                         "extracts")
        with self.assertRaises(SystemExit):
            sc.parse_ownership({"ownership": "rectangle"}, "x")

    def test_read_poly_and_project_a_local_ring(self):
        path = self.root / "square.poly"
        write_local_poly(path, [(-100.0, -100.0), (100.0, -100.0),
                                (100.0, 100.0), (-100.0, 100.0)])
        rings = sc.read_poly(path)
        self.assertEqual(len(rings), 1)
        self.assertFalse(rings[0][0])
        geometry = sc.poly_geometry(path)
        self.assertTrue(geometry.covers(Polygon([(-99, -99), (99, -99),
                                                 (99, 99), (-99, 99)])))
        self.assertFalse(geometry.covers(Polygon([(101, 101), (102, 101),
                                                  (102, 102), (101, 102)])))

    def test_point_in_out_and_overlap_first_region_wins(self):
        small = self.root / "small.poly"
        write_local_poly(small, [(-500.0, -500.0), (500.0, -500.0),
                                 (500.0, 500.0), (-500.0, 500.0)])
        geometry = sc.poly_geometry(small)
        rectangle = sc.RegionBounds("a", (-8000.0, -8000.0, 8000.0, 8000.0))
        outline = sc.RegionBounds("b", (-8000.0, -8000.0, 8000.0, 8000.0),
                                  "extracts", geometry)
        # Outside the outline but inside both rectangles: the bounds region.
        self.assertEqual(sc.owner_of_point(2000.0, 0.0, [rectangle, outline]), "a")
        # Inside the outline: the earlier region still wins while it is first.
        self.assertEqual(sc.owner_of_point(0.0, 0.0, [rectangle, outline]), "a")
        self.assertEqual(sc.owner_of_point(0.0, 0.0, [outline, rectangle]), "b")
        # Nobody owns a point outside every rectangle and every outline.
        self.assertIsNone(sc.owner_of_point(9000.0, 0.0, [rectangle, outline]))

    def test_object_ownership_uses_the_representative_point(self):
        # A concave footprint whose centroid is outside it: the representative
        # point is inside, so extract membership follows the polygon, not the
        # centroid (the same rule as the L2 prism merge).
        from shapely.geometry import Polygon

        notch = Polygon([(0, 0), (100, 0), (100, 20), (20, 20),
                         (20, 100), (0, 100)])
        self.assertFalse(notch.contains(notch.centroid))
        self.assertTrue(notch.contains(notch.representative_point()))

    def test_geographic_clip_follows_a_parallel_on_the_ground(self):
        # R17: a UTM rectangle cannot follow a latitude. The clip is a projected
        # WGS84 rectangle, so a point on the target parallel is inside even when
        # its northing differs from the rectangle's south edge by >100 km.
        from rasterio.warp import transform

        clip = sc.geographic_clip_geometry([24.0, 44.5, 26.0, 45.5])
        lons, lats = transform("EPSG:4326", sc.CRS, [25.0, 25.0, 25.0],
                               [44.5, 45.0, 45.8])
        points = [(x - sc.ORIGIN_EASTING, y - sc.ORIGIN_NORTHING)
                  for x, y in zip(lons, lats)]
        self.assertTrue(clip.covers(Polygon([(points[1][0] - 1, points[1][1] - 1),
                                             (points[1][0] + 1, points[1][1] - 1),
                                             (points[1][0] + 1, points[1][1] + 1),
                                             (points[1][0] - 1, points[1][1] + 1)])))
        self.assertFalse(clip.covers(Polygon([(points[2][0] - 1, points[2][1] - 1),
                                              (points[2][0] + 1, points[2][1] - 1),
                                              (points[2][0] + 1, points[2][1] + 1),
                                              (points[2][0] - 1, points[2][1] + 1)])))

    def test_ownership_clip_is_opt_in_and_intersects_the_outline(self):
        from rasterio.warp import transform

        centre = transform("EPSG:4326", sc.CRS, [25.0], [45.0])
        cx, cy = centre[0][0] - sc.ORIGIN_EASTING, centre[1][0] - sc.ORIGIN_NORTHING
        outline = self.root / "big.poly"
        write_local_poly(outline, [(cx - 100_000, cy - 100_000),
                                   (cx + 100_000, cy - 100_000),
                                   (cx + 100_000, cy + 100_000),
                                   (cx - 100_000, cy + 100_000)])

        def theatre(config):
            return sc.Theatre(
                id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
                origin_n=sc.ORIGIN_NORTHING,
                bounds_m=(cx - 100_000, cy - 100_000,
                          cx + 100_000, cy + 100_000),
                tier="A", config=config, lock_path=outline)

        base = {"region": {"ownership": "extracts"}}
        clipped = {"region": {"ownership": "extracts",
                              "ownership_clip_deg": [24.0, 44.5, 26.0, 45.5]}}
        with mock.patch.object(sc, "poly_paths", return_value=[outline]):
            unclipped = sc.ownership_geometry(theatre(base))
            area = sc.ownership_geometry(theatre(clipped))
        self.assertGreater(unclipped.area, area.area)
        # The clip keeps the centre and removes the northern strip.
        from shapely.geometry import Point
        self.assertTrue(area.covers(Point(cx, cy)))
        self.assertFalse(area.covers(Point(cx, cy + 80_000)))

    def test_earlier_bounds_region_reserves_a_cell_but_extracts_region_shares(self):
        bounds = sc.RegionBounds("old", (-8000.0, -8000.0, 8000.0, 8000.0))
        extracts = sc.RegionBounds("new", (-8000.0, -8000.0, 8000.0, 8000.0),
                                   "extracts", Polygon([(-8000, -8000),
                                                        (8000, -8000),
                                                        (8000, 8000),
                                                        (-8000, 8000)]))
        new = sc.Theatre(
            id="new", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING, bounds_m=(-8000.0, -8000.0, 8000.0,
                                                   8000.0),
            tier="A", config={"region": {"ownership": "extracts"}},
            lock_path=Path("structures.lock.json"))
        self.assertTrue(bs.output_reserved(new, 0.0, 0.0, [bounds, extracts]))
        self.assertFalse(bs.output_reserved(new, 0.0, 0.0, [extracts]))
        # A bounds-only theatre keeps the old first-rectangle rule.
        old = sc.Theatre(
            id="old", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING, bounds_m=(-8000.0, -8000.0, 8000.0,
                                                   8000.0),
            tier="A", config={}, lock_path=Path("structures.lock.json"))
        self.assertTrue(bs.output_reserved(old, 0.0, 0.0, [extracts, bounds]))


class PolyFetchTests(unittest.TestCase):
    """``fetch_structure_sources.fetch_poly`` pins .poly files like PBFs."""

    def test_fetch_and_verify_a_pinned_outline(self):
        import shutil
        import fetch_structure_sources as fetch

        with tempfile.TemporaryDirectory(prefix="iron-skies-poly-") as name:
            root = Path(name)
            source = (ROOT / "tests" / "data" / "structures" / "mini.poly")
            theatre = sc.Theatre(
                id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
                origin_n=sc.ORIGIN_NORTHING, bounds_m=(-8000.0, -8000.0,
                                                       8000.0, 8000.0),
                tier="A",
                config={"region": {"bounds_m": [-8000, -8000, 8000, 8000],
                                   "tier": "A", "ownership": "extracts"},
                        "osm": {"provider": "geofabrik",
                                "extracts": ["europe/france"],
                                "licence": "ODbL 1.0",
                                "attribution": "© OpenStreetMap contributors"}},
                lock_path=root / "structures.lock.json")
            cache = root / "cache"

            def fake_download(_url, destination):
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)

            with mock.patch.object(fetch, "CACHE", cache), \
                    mock.patch.object(fetch, "download", fake_download):
                lock: dict = {}
                fetch.fetch_poly(theatre, lock, repin=False)
                self.assertEqual([entry["region"] for entry in lock["poly"]],
                                 ["europe/france"])
                self.assertEqual(lock["poly"][0]["file"], "france.poly")
                self.assertEqual(lock["poly"][0]["sha256"],
                                 sc.sha256_file(cache / "poly" / "france.poly"))
                # A second run verifies the pin without downloading again.
                fetch.fetch_poly(theatre, lock, repin=False)
                # A changed file against the pinned hash is a hard error.
                (cache / "poly" / "france.poly").write_text("tampered\n")
                with self.assertRaises(SystemExit):
                    fetch.fetch_poly(theatre, lock, repin=False)

    def test_bounds_region_does_not_touch_the_lock(self):
        import fetch_structure_sources as fetch

        theatre = sc.Theatre(
            id="fixture", crs=sc.CRS, origin_e=sc.ORIGIN_EASTING,
            origin_n=sc.ORIGIN_NORTHING, bounds_m=(-8000.0, -8000.0, 8000.0,
                                                   8000.0),
            tier="A", config={"region": {"bounds_m": [-8000, -8000, 8000, 8000],
                                         "tier": "A"}},
            lock_path=Path("structures.lock.json"))
        lock = {"osm": []}
        fetch.fetch_poly(theatre, lock, repin=False)
        self.assertEqual(lock, {"osm": []})



class CodeHashTests(unittest.TestCase):
    """Spec 0010 P4 follow-up: the code hash is over semantics, not bytes."""

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="iron-skies-code-")
        self.addCleanup(self._temp.cleanup)
        self.dir = Path(self._temp.name)
        source = Path(bs.__file__).resolve().parent
        for name in bs.CODE_FILES:
            shutil.copyfile(source / name, self.dir / name)

    def test_comment_and_docstring_edits_keep_the_hash(self):
        before = bs.code_hash(self.dir)
        path = self.dir / "build_structures.py"
        text = path.read_text()
        text = text.replace('"""Build the world-structures bundle',
                            '"""Build the world-structures bundle (reviewed)')
        text += "\n# a comment must not invalidate every tile\n"
        path.write_text(text)
        self.assertEqual(bs.code_hash(self.dir), before)

    def test_code_change_changes_the_hash(self):
        before = bs.code_hash(self.dir)
        path = self.dir / "network.py"
        path.write_text(path.read_text() + "\n_SEMANTIC_MARKER = 1\n")
        self.assertNotEqual(bs.code_hash(self.dir), before)

    def test_output_version_is_part_of_the_hash(self):
        before = bs.code_hash(self.dir)
        with mock.patch.object(bs, "OUTPUT_VERSION", bs.OUTPUT_VERSION + 1):
            self.assertNotEqual(bs.code_hash(self.dir), before)

    def test_code_files_cover_every_tile_import(self):
        for name in ("build_structures.py", "network.py", "structures_common.py",
                     "landmarks.py", "height_source.py", "water_mask.py"):
            self.assertIn(name, bs.CODE_FILES)


class PolisheastR23Tests(unittest.TestCase):
    """Spec 0010 R23: eastern Poland era, palette and the COP works escapes."""

    def test_polisheast_era_and_palette_cover_the_r23_region(self):
        era = sc.load_era("polisheast")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "polisheast")
        self.assertEqual(era["drop"]["max_levels"], 6)

        estate_names = {site["name"]
                        for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Warsaw Muranów", "Warsaw Ursynów", "Warsaw Bródno",
                     "Nowa Huta", "Nowa Huta steelworks",
                     "Lublin LSM", "Lublin Czechów"):
            self.assertIn(site, estate_names)
        heritage_names = {site["name"]
                          for site in era["drop"]["post_war_heritage"]["site"]}
        self.assertIn("Warsaw MDM", heritage_names)
        self.assertIn("Palace of Culture and Science", heritage_names)
        airport_names = {site["name"]
                         for site in era["drop"]["post_war_airports"]["site"]}
        self.assertIn("Warsaw Okęcie", airport_names)
        # Rakowice is the 1944 airfield: its hangars must not be circled.
        self.assertNotIn("Kraków Rakowice", airport_names)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        self.assertIn("aeroway", era["drop"]["modern_halls"]["keep_tags"])
        self.assertIn("PZL", era["drop"]["modern_halls"]["keep_name_contains"])
        self.assertIn("PZL", era["drop"]["modern_slabs"]["keep_name_contains"])

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/polisheast.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertEqual(len(palette["walls"]), 16)
        self.assertEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

        theatre = sc.load_theatre("poland-east-1944")
        self.assertEqual(theatre.config["region"]["ownership"], "extracts")
        self.assertEqual(theatre.config["osm"]["extracts"], ["europe/poland"])
        water = theatre.config["water"]
        self.assertTrue(water["drop_reservoirs"])
        self.assertIn("Rożnów", water["keep_reservoir_names"])
        excluded = " ".join(water["exclude_names"])
        for name in ("Zegrze", "Solina", "Dobczyce", "Siemianówka"):
            self.assertIn(name, excluded)
        # Absent `[water]` is the previous behaviour; only R18 and R23 use it.
        self.assertNotIn("water", sc.load_theatre("poland-west-1944").config)

    def test_cop_works_escape_the_modern_slab_and_hall_rules(self):
        # R23: the 1937-39 COP plants (PZL Mielec/Rzeszów, Huta Stalowa Wola)
        # and Okęcie are long `building=yes` halls in industrial landuse with no
        # date. They are kept by the tag/name escapes; a generic hall of the
        # same shape drops. Stripping the name list proves the escapes are the
        # data path (absent key = off, earlier regions byte-identical).
        era = copy.deepcopy(sc.load_era("polisheast"))
        for key in ("post_war_airports", "post_war_estates", "new_towns"):
            era["drop"].pop(key, None)
        for name in ("PZL Mielec", "Zakłady Lotnicze Rzeszów",
                     "Huta Stalowa Wola", "Okęcie works"):
            with self.subTest(name=name):
                hall = footprint(rect(0, 0, 120, 60),
                                 {"building": "yes", "name": name},
                                 ghsl=1.0, landuse_kinds=("industrial",))
                self.assertIsNone(bs.drop_reason(hall, era))
                slab = footprint(rect(0, 0, 120, 14),
                                 {"building": "yes", "name": name},
                                 ghsl=1.0, core_kind="city", core_distance=5000.0)
                self.assertIsNone(bs.drop_reason(slab, era))
        generic = footprint(rect(0, 0, 120, 60),
                            {"building": "yes"},
                            ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(generic, era), "halls")
        # The post-war Dalmacijacement works are not a 1944 name; they drop.
        post_war = footprint(rect(0, 0, 120, 60),
                             {"building": "yes", "name": "Dalmacijacement"},
                             ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(post_war, era), "halls")
        without = copy.deepcopy(era)
        without["drop"]["modern_halls"]["keep_name_contains"] = []
        without["drop"]["modern_slabs"]["keep_name_contains"] = []
        hall = footprint(rect(0, 0, 120, 60),
                         {"building": "yes", "name": "PZL Mielec"},
                         ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(hall, without), "halls")
        without["drop"].pop("modern_halls")
        without["drop"].pop("modern_slabs")
        self.assertIsNone(bs.drop_reason(hall, without))
        # The unnamed COP halls have no name to escape with; the pinned area
        # ids in keep.osm_ids are the R19/R16b data path (absent = off).
        pinned = footprint(rect(0, 0, 120, 60),
                           {"building": "yes"},
                           ghsl=1.0, landuse_kinds=("industrial",))
        pinned.id = 718634036 << 3
        self.assertIsNone(bs.drop_reason(pinned, era))
        no_ids = copy.deepcopy(era)
        no_ids["keep"]["osm_ids"] = []
        self.assertEqual(bs.drop_reason(pinned, no_ids), "halls")

    def test_polisheast_drops_the_palace_of_culture_and_mdm(self):
        # The Palace of Culture carries `historic` + `start_date=1955`, so
        # `[keep]` would protect it; `[drop.post_war_heritage]` runs first and
        # removes it. A church in the same circle stays. MDM's historic blocks
        # are removed by the estate circle. Absent tables = off.
        import numpy as np
        theatre = sc.load_theatre("poland-east-1944")
        era = copy.deepcopy(sc.load_era("polisheast"))
        bs.prepare_era_sites(era, theatre)
        palace_e, palace_n = bs.project(
            theatre, np.asarray([21.0058]), np.asarray([52.2317]))
        palace = footprint(
            rect(palace_e[0], palace_n[0], 180, 120),
            {"building": "public", "historic": "yes", "heritage": "1",
             "building:levels": "4", "start_date": "1955"})
        self.assertEqual(bs.drop_reason(palace, era), "post_war_heritage")
        church = footprint(
            rect(palace_e[0] + 80.0, palace_n[0], 20, 12),
            {"building": "church", "historic": "yes"})
        self.assertIsNone(bs.drop_reason(church, era))
        mdm_e, mdm_n = bs.project(
            theatre, np.asarray([21.016]), np.asarray([52.223]))
        mdm = footprint(
            rect(mdm_e[0], mdm_n[0], 45, 30),
            {"building": "apartments", "historic": "yes",
             "building:levels": "6"})
        self.assertEqual(bs.drop_reason(mdm, era), "post_war_heritage")
        without = copy.deepcopy(era)
        without["drop"].pop("post_war_heritage", None)
        without["drop"].pop("post_war_estates", None)
        self.assertIsNone(bs.drop_reason(palace, without))
        self.assertIsNone(bs.drop_reason(mdm, without))

    def test_polisheast_bridge_keep_and_drop_lists(self):
        # Undated post-war Warsaw/Sandomierz decks are dropped by id; the
        # same-site Kierbedź/Śląsko-Dąbrowski deck is kept, and the period
        # Poniatowski/Średnicowy/Gdański-rail crossings are not listed. Absent
        # lists = off (polishwest keeps the same deck as an ordinary road).
        era = sc.load_era("polisheast")
        for way_id in (354780453, 4925779, 242607702, 1498061492, 198517310,
                       62255193):
            self.assertIn(way_id, era["bridges"]["drop"])
        self.assertIn(1028356267, era["bridges"]["keep"])
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "primary"}, era, 354780453)
        self.assertEqual((kind, reason), (None, "bridge_drop"))
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "secondary"}, era, 1028356267)
        self.assertIsNotNone(kind)
        self.assertNotEqual(reason, "bridge_drop")
        # Poniatowski is undated and not listed: the generic rule keeps it.
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "secondary"}, era, 303805844)
        self.assertEqual((kind, reason), ("secondary", "road"))
        old = sc.load_era("polishwest")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "primary"}, old, 354780453)
        self.assertEqual((kind, reason), ("primary", "road"))


class BalticEraTests(unittest.TestCase):
    """R20a baltics-1944: one era/palette, Soviet estates, ports and bridges."""

    def theatre(self):
        return sc.Theatre("baltics-1944", sc.CRS, sc.ORIGIN_EASTING,
                          sc.ORIGIN_NORTHING,
                          (1128000.0, 784000.0, 1832000.0, 1584000.0), "A", {},
                          Path("/tmp/does-not-exist.lock"))

    def test_baltic_era_and_palette_cover_the_r20a_region(self):
        era = sc.load_era("baltic")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "baltic")
        self.assertEqual(era["drop"]["max_levels"], 6)
        for name in ("Rūpnīca", "Fabrika", "Osta", "Lidosta", "Paviljons"):
            self.assertIn(name,
                          era["drop"]["modern_halls"]["keep_name_contains"])
            self.assertIn(name,
                          era["drop"]["modern_slabs"]["keep_name_contains"])
        for table in ("new_towns", "post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        estates = {site["name"]
                   for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Riga Imanta", "Riga Purvciems", "Riga Plavnieki",
                     "Riga Ziepniekkalns", "Tallinn Lasnamaee",
                     "Tallinn Mustamaee", "Tallinn Vaike-Oismaee",
                     "Vilnius Lazdynai", "Vilnius Karoliniskes",
                     "Vilnius Justiniskes", "Vilnius Fabijoniskes",
                     "Kaunas Silainiai", "Kaunas Dainava", "Visaginas",
                     "Ignalina plant", "Kohtla-Jarve centre", "Narva post-war rebuild"):
            self.assertIn(site, estates)
        airports = {site["name"]
                    for site in era["drop"]["post_war_airports"]["site"]}
        for site in ("Riga International", "Vilnius International",
                     "Kaunas International", "Pajuostis airbase",
                     "Amari airbase"):
            self.assertIn(site, airports)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/baltic.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertGreaterEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_baltic_keeps_central_market_pavilions_out_of_large_modern(self):
        # The five 1930 Riga Central Market pavilions are mapped
        # building=retail inside a landuse=retail zone and are larger than both
        # thresholds. The name escapes on modern_halls and
        # landuse_keep_name_contains are the stable handle. Absent keys = off.
        era = sc.load_era("baltic")
        bs.prepare_era_sites(era, self.theatre())
        pavilion = footprint(rect(0, 0, 80, 50),
                             {"building": "retail", "name": "Zivju paviljons"},
                             ghsl=1.0, landuse_kinds=("retail",))
        self.assertIsNone(bs.drop_reason(pavilion, era))
        without_landuse = copy.deepcopy(era)
        without_landuse["drop"].pop("landuse_keep_name_contains", None)
        self.assertEqual(bs.drop_reason(pavilion, without_landuse), "landuse")
        stripped = copy.deepcopy(without_landuse)
        for table in (stripped["drop"]["modern_halls"],
                      stripped["drop"]["modern_slabs"]):
            table.pop("keep_name_contains", None)
        self.assertEqual(bs.drop_reason(pavilion, stripped), "modern:retail")

    def test_baltic_named_works_escape_modern_halls(self):
        # A named period works hall in an industrial zone > 2,500 m2 is not a
        # modern business-park hall; an unnamed one of the same size is.
        era = sc.load_era("baltic")
        bs.prepare_era_sites(era, self.theatre())
        named = footprint(rect(0, 0, 55, 50),
                          {"building": "yes", "name": "Rīgas Rūpnīca"},
                          ghsl=1.0, landuse_kinds=("industrial",))
        self.assertIsNone(bs.drop_reason(named, era))
        unnamed = footprint(rect(0, 0, 55, 50), {"building": "yes"},
                            ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(unnamed, era), "halls")
        without = copy.deepcopy(era)
        without["drop"]["modern_halls"].pop("keep_name_contains", None)
        self.assertEqual(bs.drop_reason(named, without), "halls")

    def test_baltic_estate_sites_project_and_absent_table_is_off(self):
        era = copy.deepcopy(sc.load_era("baltic"))
        bs.prepare_era_sites(era, self.theatre())
        imanta = next(site for site in era["drop"]["post_war_estates"]["site"]
                      if site["name"] == "Riga Imanta")
        house = footprint(rect(0, 0, 12, 9), {"building": "house"},
                          ghsl=1.0, core_kind="city", core_distance=6000.0)
        house.polygon = rect(imanta["east_m"] + 50.0,
                             imanta["north_m"] - 50.0, 12, 9)
        self.assertEqual(bs.drop_reason(house, era), "estate")
        without = copy.deepcopy(era)
        without["drop"].pop("post_war_estates", None)
        self.assertIsNone(bs.drop_reason(house, without))

    def test_baltic_bridge_drop_list(self):
        # Riga Akmens/Vansu/Salu/Dienvidu, Kaunas Ciurlionis and Vilnius
        # Mindaugo are post-war and undated in OSM; the period 1893/1901/1882
        # Vilnius crossings and the undated Daugava rail site stay.
        era = sc.load_era("baltic")
        for way_id in (23443792, 23692402, 37732348, 27187248, 386060652):
            self.assertIn(way_id, era["bridges"]["drop"])
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "secondary"}, era, 23443792)
        self.assertEqual((kind, reason), (None, "bridge_drop"))
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "secondary"}, era, 5070057)
        self.assertEqual((kind, reason), ("secondary", "road"))
        old = sc.load_era("polisheast")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "secondary"}, old, 23443792)
        self.assertEqual((kind, reason), ("secondary", "road"))


class GreeceEraTests(unittest.TestCase):
    """R26 greece-1944: elliniko era/palette, the Athens cap and works escapes."""

    def theatre(self):
        return sc.Theatre("greece-1944", sc.CRS, sc.ORIGIN_EASTING,
                          sc.ORIGIN_NORTHING,
                          (1664000.0, -1376000.0, 2720000.0, -320000.0), "A", {},
                          Path("/tmp/does-not-exist.lock"))

    def test_elliniko_era_and_palette_cover_the_r26_region(self):
        era = sc.load_era("elliniko")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "elliniko")
        self.assertEqual(era["drop"]["max_levels"], 5)
        core = era["drop"]["levels_core"]
        self.assertEqual(core["max_levels"], 4)
        for name in ("Αθήνα", "Athens"):
            self.assertIn(name, core["names"])
        # Piraeus keeps the regional cap on purpose (its own city node).
        self.assertNotIn("Πειραιάς", core["names"])
        for table in ("modern_slabs", "modern_halls", "levels_core",
                      "post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/elliniko.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_elliniko_athens_core_lowers_the_storey_cap(self):
        # The region cap is 5; inside the Athens/Piraeus core it is 4, so a
        # 5-storey polykatoikia drops while the same block in Corfu (5-storey
        # period stock) stays. Absent `levels_core` = the regional cap only.
        era = sc.load_era("elliniko")
        bs.prepare_era_sites(era, self.theatre())
        athens = footprint(rect(0, 0, 18, 14),
                           {"building": "yes", "building:levels": "5"},
                           ghsl=1.0, core_kind="city", core_name="Αθήνα",
                           core_distance=2500.0)
        self.assertEqual(bs.drop_reason(athens, era), "levels")
        corfu = footprint(rect(0, 0, 18, 14),
                          {"building": "yes", "building:levels": "5"},
                          ghsl=1.0, core_kind="city", core_name="Κέρκυρα",
                          core_distance=500.0)
        self.assertIsNone(bs.drop_reason(corfu, era))
        outside = footprint(rect(0, 0, 18, 14),
                            {"building": "yes", "building:levels": "5"},
                            ghsl=1.0, core_kind="city", core_name="Αθήνα",
                            core_distance=12000.0)
        self.assertIsNone(bs.drop_reason(outside, era))
        without = copy.deepcopy(era)
        without["drop"].pop("levels_core", None)
        self.assertIsNone(bs.drop_reason(athens, without))

    def test_elliniko_named_works_escape_modern_halls_and_slabs(self):
        # The Piraeus/Eleusis works, the shipyards and the airfield hangars are
        # the 1944 must-stay fabric. A named works hall in an industrial zone
        # > 2,500 m2 survives; an unnamed one is a modern hall. A long
        # `aeroway` hangar is not a post-war slab. Absent keys = off.
        era = sc.load_era("elliniko")
        bs.prepare_era_sites(era, self.theatre())
        named = footprint(rect(0, 0, 55, 50),
                          {"building": "yes", "name": "Ναυπηγεία Σκαραμαγκά"},
                          ghsl=1.0, landuse_kinds=("industrial",))
        self.assertIsNone(bs.drop_reason(named, era))
        unnamed = footprint(rect(0, 0, 55, 50), {"building": "yes"},
                            ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(unnamed, era), "halls")
        without = copy.deepcopy(era)
        without["drop"]["modern_halls"].pop("keep_name_contains", None)
        self.assertEqual(bs.drop_reason(named, without), "halls")
        hangar = footprint(rect(0, 0, 95, 30),
                           {"building": "yes", "aeroway": "hangar"},
                           ghsl=1.0, core_kind="city", core_distance=6000.0)
        self.assertIsNone(bs.drop_reason(hangar, era))
        stripped = copy.deepcopy(era)
        stripped["drop"]["modern_slabs"].pop("keep_tags", None)
        self.assertEqual(bs.drop_reason(hangar, stripped), "slab")

    def test_elliniko_must_stay_sites_and_reservoirs(self):
        era = sc.load_era("elliniko")
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Kypseli polykatoikia belt", "Peristeri polykatoikia belt",
                     "Nea Smyrni polykatoikia belt", "Kallithea polykatoikia belt",
                     "Marousi polykatoikia belt", "OAKA Olympic complex",
                     "Faliro Olympic complex", "Aspropyrgos refineries",
                     "Thessaloniki post-war belt"):
            self.assertIn(site, estates)
        airports = {site["name"]
                    for site in era["drop"]["post_war_airports"]["site"]}
        self.assertIn("Athens Spata airport", airports)
        # The 1944 airfields are never circled as a whole.
        for site in airports:
            self.assertNotIn("Eleusis", site)
            self.assertNotIn("Tatoi", site)
            self.assertNotIn("Maleme", site)
        config = sc.load_theatre("greece-1944").config
        self.assertEqual(config["region"]["height_source"], "geodetic")
        water = config["water"]
        self.assertTrue(water["drop_reservoirs"])
        # Lake Marathon (1929) and Lake Karla (drained 1962, reflooded, mapped
        # as a reservoir today) were water in 1944 and must stay.
        keep = " ".join(water["keep_reservoir_names"])
        self.assertIn("Μαραθ", keep)
        self.assertIn("Κάρλα", keep)


class SwitzerlandEraTests(unittest.TestCase):
    """R27 switzerland-1944: helvetisch era/palette, works escapes and sites."""

    def theatre(self):
        return sc.Theatre("switzerland-1944", sc.CRS, sc.ORIGIN_EASTING,
                          sc.ORIGIN_NORTHING,
                          (472000.0, -352000.0, 872000.0, -56000.0), "A", {},
                          Path("/tmp/does-not-exist.lock"))

    def test_helvetisch_era_and_palette_cover_the_r27_region(self):
        era = sc.load_era("helvetisch")
        bs.prepare_era_sites(era, self.theatre())
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "helvetisch")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        for table in ("modern_slabs", "modern_halls", "new_towns",
                      "post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        # Steep Mittelland burgher roofs vs the shallow alpine chalet roofs:
        # the Swiss range must be visible in the archetype pitches.
        self.assertGreaterEqual(defaults["house"][2][0], 40)
        self.assertLessEqual(defaults["farmhouse"][2][1], 28)
        # The lake cruise ships/botels are not 1944 buildings.
        large = {rule["building"] for rule in era["drop"]["large_modern"]}
        self.assertTrue({"ship", "boat", "houseboat"} <= large)
        # Lucerne's old town is mapped `landuse=retail` ("Altstadt"), so the
        # era drops no landuse zone; modern shops still fall to large_modern.
        self.assertEqual(era["drop"]["landuse"], [])
        old_town = footprint(rect(0, 0, 14, 10), {"building": "house"},
                             ghsl=1.0, landuse_kinds=("retail",))
        self.assertIsNone(bs.drop_reason(old_town, era))
        supermarket = footprint(rect(0, 0, 50, 30),
                                {"building": "supermarket"},
                                ghsl=1.0, landuse_kinds=("retail",))
        self.assertEqual(bs.drop_reason(supermarket, era), "modern:supermarket")
        for name in ("Zürich", "Genève", "Basel", "Bern"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 3500)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/helvetisch.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertEqual(len(palette["walls"]), 16)
        self.assertEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))
        # The Ticino granite-slab roof and the Bernese sandstone wall exist.
        self.assertIn("granite slab", " ".join(palette["roofNames"]))
        self.assertIn("sandstone", " ".join(palette["wallNames"]))

    def test_helvetisch_named_works_escape_modern_halls_and_slabs(self):
        # The Sulzer/Oerlikon/BBC works, the SBB main workshops and the Basel
        # Rhine-port halls are the 1944 must-stay fabric. A named works hall in
        # an industrial/commercial zone survives the modern-hall rule; an
        # unnamed one drops. A long `railway`/`aeroway` building is not a
        # post-war slab. Absent name lists = off (data-only escapes).
        era = sc.load_era("helvetisch")
        bs.prepare_era_sites(era, self.theatre())
        work = footprint(rect(0, 0, 55, 50),
                         {"building": "yes", "name": "Sulzer Winterthur"},
                         ghsl=1.0, landuse_kinds=("industrial",))
        self.assertIsNone(bs.drop_reason(work, era))
        yard = footprint(rect(0, 0, 55, 50),
                         {"building": "industrial",
                          "name": "SBB Hauptwerkstätte"},
                         ghsl=1.0, landuse_kinds=("commercial",))
        self.assertIsNone(bs.drop_reason(yard, era))
        anonymous = footprint(rect(0, 0, 55, 50), {"building": "yes"},
                              ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(anonymous, era), "halls")
        without = copy.deepcopy(era)
        without["drop"]["modern_halls"].pop("keep_name_contains", None)
        self.assertEqual(bs.drop_reason(work, without), "halls")
        # 95 m `building=yes` with a railway tag: a goods shed/yard building,
        # not a slab; without the tag escape it is a post-war slab.
        shed = footprint(rect(0, 0, 95, 30),
                         {"building": "yes", "railway": "goods_shed"},
                         ghsl=1.0, core_kind="city", core_distance=6000.0)
        self.assertIsNone(bs.drop_reason(shed, era))
        stripped = copy.deepcopy(era)
        stripped["drop"]["modern_slabs"].pop("keep_tags", None)
        self.assertEqual(bs.drop_reason(shed, stripped), "slab")
        # The 1944 airbase hangars: a `building=hangar` in an industrial zone
        # escapes by tag (Emmen H1/H7), and the unnamed long `building=yes`
        # halls are pinned by OSM area id (Emmen H2/H6, Dübendorf WG 1).
        hangar = footprint(rect(0, 0, 110, 83),
                           {"building": "hangar", "name": "H1"},
                           ghsl=1.0, landuse_kinds=("industrial",))
        self.assertIsNone(bs.drop_reason(hangar, era))
        without_building = copy.deepcopy(era)
        without_building["drop"]["modern_halls"].pop("keep_building", None)
        self.assertEqual(bs.drop_reason(hangar, without_building), "halls")
        pinned = footprint(rect(0, 0, 94, 71),
                           {"building": "yes", "name": "H2 / H6"},
                           ghsl=1.0, landuse_kinds=("industrial",))
        pinned.id = 176673378 << 3
        self.assertIn(176673378, era["keep"]["osm_ids"])
        self.assertIsNone(bs.drop_reason(pinned, era))
        without_ids = copy.deepcopy(era)
        without_ids["keep"].pop("osm_ids", None)
        self.assertEqual(bs.drop_reason(pinned, without_ids), "halls")
        # The keys are opt-in: R10's era has no keep_building and drops both.
        sueddeutsch = sc.load_era("sueddeutsch")
        self.assertNotIn("keep_building", sueddeutsch["drop"]["modern_halls"])
        self.assertEqual(bs.drop_reason(hangar, sueddeutsch), "halls")
        # The same opt-in escape is read by the slab rule; exercise it with a
        # synthetic era that adds hangar to the slab building classes.
        slab_era = copy.deepcopy(era)
        slab_era["drop"]["modern_slabs"]["building"].append("hangar")
        hangar_bar = footprint(rect(0, 0, 110, 30),
                               {"building": "hangar"}, ghsl=1.0,
                               core_kind="city", core_distance=6000.0)
        self.assertIsNone(bs.drop_reason(hangar_bar, slab_era))
        slab_era["drop"]["modern_slabs"].pop("keep_building", None)
        self.assertEqual(bs.drop_reason(hangar_bar, slab_era), "slab")

    def test_helvetisch_must_stay_sites_and_post_war_airports(self):
        era = sc.load_era("helvetisch")
        estates = {site["name"]
                   for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Zürich Hardau", "Geneva Lignon", "Bern Tscharnergut",
                     "CERN Meyrin", "Verbier", "Crans-Montana",
                     "Basel Rhine port tank farms", "Zürich Kloten airport"):
            self.assertIn(site, estates)
        airports = {site["name"]
                    for site in era["drop"]["post_war_airports"]["site"]}
        self.assertIn("Geneva Cointrin terminals", airports)
        # The 1944 Swiss Air Force bases are never circled.
        for site in airports:
            for base in ("Dübendorf", "Payerne", "Thun", "Meiringen", "Emmen"):
                self.assertNotIn(base, site)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))

    def test_helvetisch_period_bridges_are_kept(self):
        # The Lucerne covered bridges are pedestrian decks (not in ROAD_KIND):
        # the keep list draws them as minor crossings. The Basel decks are
        # same-site pre-war crossings; the Felsenau motorway viaduct drops with
        # the motorway class.
        era = sc.load_era("helvetisch")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "footway", "name": "Kapellbrücke"},
            era, 265741898)
        self.assertEqual((kind, reason), ("minor", "bridge_keep"))
        dropped, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "footway"}, era, 1)
        self.assertEqual((dropped, reason), (None, "highway:footway"))
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "motorway", "name": "Felsenauviadukt"},
            era, 5204883)
        self.assertEqual((kind, reason), (None, "drop:motorway"))
        kind, _flags, reason = net.classify_way(
            {"bridge": "viaduct", "railway": "narrow_gauge",
             "start_date": "1903"}, era, 22986000)
        self.assertEqual((kind, reason), ("narrow_gauge", "rail"))
        self.assertTrue({265741898, 13251973, 183597236} <= set(era["bridges"]["keep"]))

    def test_switzerland_config_and_water_pack_inputs(self):
        config = sc.load_theatre("switzerland-1944").config
        self.assertEqual(config["region"]["bounds_m"],
                         [472000, -352000, 872000, -56000])
        self.assertEqual(config["region"]["ownership"], "extracts")
        self.assertEqual(config["osm"]["extracts"],
                         ["europe/switzerland", "europe/liechtenstein"])
        self.assertEqual(config["era"], "helvetisch")
        self.assertEqual(config["region"]["palette"], "helvetisch")
        water = config["water"]
        self.assertTrue(water["drop_reservoirs"])
        keep = " ".join(water["keep_reservoir_names"])
        for lake in ("Sihl", "Wägital", "Grimsel"):
            self.assertIn(lake, keep)


if __name__ == "__main__":
    unittest.main()

class IlirskiR25Tests(unittest.TestCase):
    """Spec 0010 R25: Yugoslavian north-west era, palette and works escapes."""

    def test_ilirski_era_and_palette_cover_the_r25_region(self):
        era = sc.load_era("ilirski")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "ilirski")
        # Playbook §5.2 Balkans: 5 storeys in the cities, 20 m2 minimum.
        self.assertEqual(era["drop"]["max_levels"], 5)
        self.assertEqual(era["drop"]["min_area_m2"], 20)

        estate_names = {site["name"]
                        for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Zagreb Novi Zagreb", "Zagreb Dubrava",
                     "Ljubljana BTC/Fužine", "Split 3",
                     "Sarajevo Novi Grad/Alipašino Polje"):
            self.assertIn(site, estate_names)
        airport_names = {site["name"]
                         for site in era["drop"]["post_war_airports"]["site"]}
        self.assertIn("Zagreb Pleso (1962)", airport_names)
        self.assertIn("Ljubljana Brnik (1963)", airport_names)
        self.assertIn("Split Kaštela (1966)", airport_names)

class BalkansEraTests(unittest.TestCase):
    """R28 balkans-south-1944: balkanski era/palette, estates and works escapes."""

    def theatre(self):
        return sc.Theatre("balkans-south-1944", sc.CRS, sc.ORIGIN_EASTING,
                          sc.ORIGIN_NORTHING,
                          (1512000.0, -848000.0, 2552000.0, -32000.0), "A", {},
                          Path("/tmp/does-not-exist.lock"))

    def test_balkanski_era_and_palette_cover_the_r28_region(self):
        era = sc.load_era("balkanski")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "balkanski")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertEqual(era["ghsl"]["built_fraction"], 0.10)
        for table in ("modern_slabs", "modern_halls", "post_war_estates",
                      "post_war_airports"):
            self.assertIn(table, era["drop"])
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Sofia Mladost", "Sofia Lyulin", "Sofia Druzhba",
                     "Plovdiv Trakia", "Varna Mladost", "Burgas Meden Rudnik",
                     "Burgas Neftochim refinery", "Nis Duvaniste",
                     "Skopje post-1963 centre", "Podgorica post-war centre",
                     "Golden Sands resort", "Sunny Beach resort",
                     "Durres beach strip"):
            self.assertIn(site, estates)
        airports = {site["name"]
                    for site in era["drop"]["post_war_airports"]["site"]}
        for site in ("Burgas airport", "Varna airport",
                     "Plovdiv Krumovo airport", "Tirana Rinas airport",
                     "Podgorica airport"):
            self.assertIn(site, airports)
        # The wartime fields are never listed as post-war airports.
        for site in airports:
            for keep in ("Vrazhdebna", "Bozhurishte", "Nis", "Lesnovo"):
                self.assertNotIn(keep, site)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/ilirski.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertEqual(len(palette["walls"]), 16)

        for name in ("София", "Пловдив", "Варна", "Бургас", "Скопје",
                     "Тирана", "Ниш"):
            self.assertGreaterEqual(
                era["ghsl"]["settlement_radius_names"][name], 2000)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/balkanski.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertGreaterEqual(len(palette["walls"]), 12)
        self.assertEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

        theatre = sc.load_theatre("yugoslavia-nw-1944")
        self.assertEqual(theatre.config["region"]["bounds_m"],
                         [1048000, -632000, 1688000, 0])
        self.assertEqual(theatre.config["region"]["ownership"], "extracts")
        self.assertEqual(theatre.config["osm"]["extracts"],
                         ["europe/slovenia", "europe/croatia",
                          "europe/bosnia-herzegovina"])
        water = theatre.config["water"]
        self.assertTrue(water["drop_reservoirs"])
        excluded = " ".join(water["exclude_names"])
        for name in ("Jablaničko", "Buško", "Peruća", "Dubrava"):
            self.assertIn(name, excluded)
        # Absent `[water]` is the previous behaviour; only R17/R18/R23/R25 use it.
        self.assertNotIn("water", sc.load_theatre("italy-north-1944").config)

    def test_ilirski_works_escape_the_modern_slab_and_hall_rules(self):
        # R25: the 1944 refineries, harbours, shipyards and works are long
        # `building=yes` halls in industrial landuse with no date. They are kept
        # by the name escapes; a generic hall of the same shape drops. Stripping
        # the name list proves the escapes are the data path (absent key = off,
        # earlier regions byte-identical).
        era = copy.deepcopy(sc.load_era("ilirski"))
        for key in ("post_war_airports", "post_war_estates", "new_towns"):
            era["drop"].pop(key, None)
        for name in ("Rafinerija Sisak", "Rafinerija Brod",
                     "Tvornica Maribor", "Brodogradilište Uljanik",
                     "Tvornica Jugoturbina", "Željezara Sisak",
                     "Tvornica cementa", "Aerodrom Borongaj"):
            with self.subTest(name=name):
                hall = footprint(rect(0, 0, 120, 60),
                                 {"building": "yes", "name": name},
                                 ghsl=1.0, landuse_kinds=("industrial",))
                self.assertIsNone(bs.drop_reason(hall, era))
                slab = footprint(rect(0, 0, 120, 14),
                                 {"building": "yes", "name": name},
                                 ghsl=1.0, core_kind="city",
                                 core_distance=5000.0)
                self.assertIsNone(bs.drop_reason(slab, era))
        generic = footprint(rect(0, 0, 120, 60),
                            {"building": "yes"},
                            ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(generic, era), "halls")
        # The post-war Dalmacijacement works are not a 1944 name; they drop.
        post_war = footprint(rect(0, 0, 120, 60),
                             {"building": "yes", "name": "Dalmacijacement"},
                             ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(post_war, era), "halls")
        without = copy.deepcopy(era)
        without["drop"]["modern_halls"]["keep_name_contains"] = []
        without["drop"]["modern_slabs"]["keep_name_contains"] = []
        hall = footprint(rect(0, 0, 120, 60),
                         {"building": "yes", "name": "Rafinerija Sisak"},
                         ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(hall, without), "halls")
        # A 1944 works hall carrying `man_made=works` is kept by [keep].
        works = footprint(rect(0, 0, 120, 60),
                          {"building": "industrial", "man_made": "works"})
        self.assertIsNone(bs.drop_reason(works, era))
        # R01's normandy era has the same hall rule without the R25 names.
        self.assertEqual(bs.drop_reason(hall, sc.load_era("normandy")), "halls")

    def test_ilirski_bridge_keep_and_drop_lists(self):
        # Mostar's Stari Most (1566) is a pedestrian deck today, so the generic
        # rule would drop it as `highway:pedestrian`; `[bridges] keep` draws the
        # 1944 crossing as a minor bridge. The undated Krk (1980) main spans and
        # the Pelješac approach viaduct are listed in `[bridges] drop`; the
        # dated Pelješac main decks and the 2005 Maslenica deck drop by
        # `start_date` without an id. Absent lists = off (normandy keeps the
        # same Krk deck as an ordinary primary road).
        era = sc.load_era("ilirski")
        self.assertIn(33924615, era["bridges"]["keep"])
        for way_id in (93567081, 24025835, 901227238):
            self.assertIn(way_id, era["bridges"]["drop"])
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "pedestrian", "name": "Stari most"},
            era, 33924615)
        self.assertEqual((kind, reason), ("minor", "bridge_keep"))
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "primary"}, era, 93567081)
        self.assertEqual((kind, reason), (None, "bridge_drop"))
        old = sc.load_era("normandy")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "primary"}, old, 93567081)
        self.assertEqual((kind, reason), ("primary", "road"))

    def test_balkanski_estate_circles_land_on_the_estates_and_keep_cores(self):
        # The WGS84 circles project once; Sofia Mladost must drop a plain house
        # and the Skopje Čaršija core-only entry must keep one inside the
        # post-1963 centre circle.
        era = copy.deepcopy(sc.load_era("balkanski"))
        bs.prepare_era_sites(era, self.theatre())
        sites = {site["name"]: site
                 for site in era["drop"]["post_war_estates"]["site"]}
        mladost = sites["Sofia Mladost"]
        self.assertEqual(
            self.house_at(mladost["east_m"] + 300.0,
                          mladost["north_m"], era),
            "estate")
        carsija = sites["Skopje Carsija old bazaar (core only)"]
        self.assertIsNone(self.house_at(carsija["east_m"],
                                        carsija["north_m"], era))
        # An old/historic building survives before the circle rule.
        self.assertIsNone(self.house_at(mladost["east_m"],
                                        mladost["north_m"], era,
                                        tags={"building": "church"}))
        # Absent table = off (the earlier regions are byte-identical).
        without = copy.deepcopy(era)
        without["drop"].pop("post_war_estates", None)
        self.assertIsNone(self.house_at(mladost["east_m"] + 300.0,
                                        mladost["north_m"], without))

    @staticmethod
    def house_at(x, y, era, tags=None):
        return bs.drop_reason(
            footprint(rect(x, y, 12.0, 9.0), tags or {"building": "house"},
                      ghsl=1.0), era)

    def test_balkanski_named_works_escape_modern_halls_and_slabs(self):
        # The 1944 ports, rail yards, mines and works are the must-stay fabric.
        # A named works hall in an industrial zone > 2,500 m2 survives; an
        # unnamed one is a modern hall; a long period named works bar is not a
        # slab. Absent keys = off.
        era = sc.load_era("balkanski")
        bs.prepare_era_sites(era, self.theatre())
        named = footprint(rect(0, 0, 60, 50),
                          {"building": "yes", "name": "Завод за захар"},
                          ghsl=1.0, landuse_kinds=("industrial",))
        self.assertIsNone(bs.drop_reason(named, era))
        unnamed = footprint(rect(0, 0, 60, 50), {"building": "yes"},
                            ghsl=1.0, landuse_kinds=("industrial",))
        self.assertEqual(bs.drop_reason(unnamed, era), "halls")
        without = copy.deepcopy(era)
        without["drop"]["modern_halls"].pop("keep_name_contains", None)
        self.assertEqual(bs.drop_reason(named, without), "halls")
        bar = footprint(rect(0, 0, 100, 12),
                        {"building": "yes", "name": "Depo"},
                        ghsl=1.0, core_kind="city", core_distance=6000.0)
        self.assertIsNone(bs.drop_reason(bar, era))
        anonymous_bar = footprint(rect(0, 0, 100, 12), {"building": "yes"},
                                  ghsl=1.0, core_kind="city",
                                  core_distance=6000.0)
        self.assertEqual(bs.drop_reason(anonymous_bar, era), "slab")
        stripped = copy.deepcopy(era)
        stripped["drop"]["modern_slabs"].pop("keep_name_contains", None)
        self.assertEqual(bs.drop_reason(bar, stripped), "slab")

    def test_balkanski_water_table_drops_post_war_reservoirs(self):
        config = sc.load_theatre("balkans-south-1944").config
        self.assertEqual(config["region"]["height_source"], "geodetic")
        self.assertEqual(config["region"]["ownership_clip_deg"],
                         [18.4, 39.6, 28.7, 43.5])
        water = config["water"]
        self.assertTrue(water["drop_reservoirs"])
        names = " ".join(water["exclude_names"])
        for reservoir in ("Искър", "Доспат", "Маврово", "Fierza", "Koman",
                          "Vau i Dejës", "Gazivode"):
            self.assertIn(reservoir, names)
        # Lake Ohrid/Prespa/Skadar are natural and must not be excluded.
        for lake in ("Охрид", "Ohrid", "Преспа", "Prespa", "Скадар", "Skadar"):
            self.assertNotIn(lake, names)


class SuomiEraTests(unittest.TestCase):
    """R29 finland-south-1944 / karelia-isthmus-1944: suomi era, clips, circles."""

    def theatre(self):
        return sc.Theatre("finland-south-1944", sc.CRS, sc.ORIGIN_EASTING,
                          sc.ORIGIN_NORTHING,
                          (1016000.0, 1392000.0, 1664000.0, 1896000.0), "A", {},
                          Path("/tmp/does-not-exist.lock"))

    def test_suomi_era_and_palette_cover_the_r29_region(self):
        era = sc.load_era("suomi")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "suomi")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertEqual(era["ghsl"]["built_fraction"], 0.10)
        self.assertEqual(era["density"]["max_per_ha"],
                         {"city": 40, "town": 25, "village": 15, "rural": 4})
        for table in ("modern_slabs", "modern_halls",
                      "post_war_estates", "post_war_airports"):
            self.assertIn(table, era["drop"])
        estates = {site["name"] for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Helsinki Itakeskus", "Helsinki Kontula", "Helsinki Pasila",
                     "Espoo Tapiola", "Turku Varissuo",
                     "Vyborg Soviet estates", "Vyborg old town (core only)",
                     "Loviisa nuclear plant", "Olkiluoto nuclear site",
                     "Kotka Mussalo container terminal",
                     "Hamina container terminal"):
            self.assertIn(site, estates)
        airports = {site["name"]
                    for site in era["drop"]["post_war_airports"]["site"]}
        for site in ("Helsinki-Vantaa airport", "Turku airport terminal",
                     "Tampere-Pirkkala airport"):
            self.assertIn(site, airports)
        for site in airports:
            for keep in ("Malmi", "Utti", "Immola"):
                self.assertNotIn(keep, site)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/suomi.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertEqual(len(palette["walls"]), 16)
        self.assertEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_suomi_configs_split_the_isthmus_and_keep_the_62n_cut(self):
        # One ownership clip is intersected with the union of every extract
        # outline, so the Karelian Isthmus is a companion bundle with its own
        # clip. The Finnish clip stops at 62 N even though the snapped UTM
        # rectangle reaches ~64 N in the west (grid convergence).
        finland = sc.load_theatre("finland-south-1944")
        self.assertEqual(finland.bounds_m,
                         (1016000.0, 1392000.0, 1664000.0, 1896000.0))
        self.assertEqual(finland.config["region"]["ownership_clip_deg"],
                         [20.5, 59.7, 31.0, 62.0])
        self.assertEqual(finland.config["region"]["height_source"], "geodetic")
        self.assertEqual(finland.config["osm"]["extracts"], ["europe/finland"])
        isthmus = sc.load_theatre("karelia-isthmus-1944")
        self.assertEqual(isthmus.bounds_m,
                         (1408000.0, 1608000.0, 1616000.0, 1816000.0))
        self.assertEqual(isthmus.config["region"]["ownership_clip_deg"],
                         [27.8, 60.15, 30.6, 61.3])
        self.assertEqual(isthmus.config["region"]["height_source"], "geodetic")
        self.assertEqual(isthmus.config["osm"]["extracts"],
                         ["russia/northwestern-fed-district"])
        regions = sc.load_registry()
        self.assertIn("finland-south-1944", regions)
        self.assertIn("karelia-isthmus-1944", regions)
        self.assertEqual(len(regions), len(set(regions)))

    def test_suomi_flat_six_storey_cap_keeps_period_blocks_and_drops_towers(self):
        # The diagnosis rejected the Helsinki `levels_core` raise to 7: it
        # restored the 2010s Kluuvi/Kaisa-talo blocks along with the period
        # seven-storey stock. The flat cap keeps a 6-storey functionalist block
        # and drops a 7-storey post-war tower.
        era = sc.load_era("suomi")
        self.assertNotIn("levels_core", era["drop"])
        bs.prepare_era_sites(era, self.theatre())
        period = footprint(rect(0, 0, 20, 15),
                           {"building": "apartment", "building:levels": "6"},
                           ghsl=1.0, core_name="Helsinki",
                           core_distance=1000.0, core_kind="city")
        self.assertIsNone(bs.drop_reason(period, era))
        tower = footprint(rect(0, 0, 20, 15),
                          {"building": "apartment", "building:levels": "7"},
                          ghsl=1.0, core_name="Helsinki",
                          core_distance=1000.0, core_kind="city")
        self.assertEqual(bs.drop_reason(tower, era), "levels")

    def test_suomi_undated_post_war_waterfront_bridges_drop_by_id(self):
        # The 2010s Sompasaari/Kalasamaa decks and the 1990s Ruoholahden silta
        # have no start_date, so they are listed by way id; Pitkäsilta stays.
        era = sc.load_era("suomi")
        drop = set(era["bridges"]["drop"])
        for way in (324488711, 324488712, 725918180, 956664102,
                    986936382, 637973475, 637973481, 205152108):
            self.assertIn(way, drop)
        self.assertNotIn(23952344, drop)
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "residential"}, era, 324488711)
        self.assertIsNone(kind)
        self.assertEqual(reason, "bridge_drop")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "secondary"}, era, 23952344)
        self.assertIsNotNone(kind)
        self.assertEqual(reason, "road")

    def test_suomi_estate_and_airport_circles_are_opt_in(self):
        era = sc.load_era("suomi")
        bs.prepare_era_sites(era, self.theatre())
        sites = {site["name"]: site
                 for site in era["drop"]["post_war_estates"]["site"]}
        tapiola = sites["Espoo Tapiola"]
        house = footprint(rect(tapiola["east_m"] + 300.0,
                               tapiola["north_m"], 12.0, 9.0),
                          {"building": "house"}, ghsl=1.0)
        self.assertEqual(bs.drop_reason(house, era), "estate")
        old = sites["Vyborg old town (core only)"]
        # The old town core survives even inside the wider Soviet-estate circle.
        self.assertIsNone(bs.drop_reason(
            footprint(rect(old["east_m"], old["north_m"], 12.0, 9.0),
                      {"building": "house"}, ghsl=1.0), era))
        airport = {site["name"]: site
                   for site in era["drop"]["post_war_airports"]["site"]}
        vantaa = airport["Helsinki-Vantaa airport"]
        hangar = footprint(rect(vantaa["east_m"], vantaa["north_m"], 30.0, 20.0),
                           {"building": "hangar", "aeroway": "hangar"}, ghsl=1.0)
        self.assertEqual(bs.drop_reason(hangar, era), "airport")
        without = copy.deepcopy(era)
        without["drop"].pop("post_war_estates", None)
        without["drop"].pop("post_war_airports", None)
        self.assertIsNone(bs.drop_reason(house, without))
        self.assertIsNone(bs.drop_reason(hangar, without))


class PonticR30Tests(unittest.TestCase):
    """R30 `pontic` era/palette and the three southern/eastern bundles."""

    REGIONS = ("ukraine-south-1944", "ukraine-east-1944", "moldova-1944")

    def test_era_and_palette_cover_the_r30_regions(self):
        era = sc.load_era("pontic")
        self.assertEqual(era["region"], "pontic")
        self.assertEqual(era["palette"], "pontic")
        self.assertEqual(era["year"], 1944)
        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/pontic.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertEqual(len(palette["walls"]), 16)
        self.assertEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            self.assertEqual(len(entry["walls"]), 8, archetype)
            self.assertEqual(len(entry["roofs"]), 8, archetype)
            self.assertTrue(all(0 <= i < len(palette["walls"])
                                for i in entry["walls"]))
            self.assertTrue(all(0 <= i < len(palette["roofs"])
                                for i in entry["roofs"]))
        self.assertTrue(era["drop"]["new_towns"]["site"])
        self.assertTrue(era["drop"]["post_war_estates"]["site"])

    def test_bundles_are_geodetic_globe_regions(self):
        registry = sc.load_registry()
        for region in self.REGIONS:
            self.assertIn(region, registry)
            theatre = sc.load_theatre(region)
            self.assertEqual(theatre.config["era"], "pontic")
            self.assertEqual(theatre.config["region"]["palette"], "pontic")
            self.assertEqual(theatre.config["region"]["height_source"], "geodetic")
            self.assertEqual(theatre.config["region"]["ownership"], "extracts")
            clip = theatre.config["region"].get("ownership_clip_deg")
            if region == "moldova-1944":
                self.assertIsNone(clip)      # the Moldova extract is the clip
            else:
                self.assertEqual(len(clip), 4)
        south = sc.load_theatre("ukraine-south-1944")
        east = sc.load_theatre("ukraine-east-1944")
        self.assertEqual(south.config["region"]["ownership_clip_deg"][2], 35.0)
        self.assertEqual(east.config["region"]["ownership_clip_deg"][0], 35.0)
        self.assertEqual(south.config["region"]["ownership_clip_deg"][3], 47.5)

    def test_water_table_is_present_only_in_the_first_bundle(self):
        south = sc.load_theatre("ukraine-south-1944").config
        east = sc.load_theatre("ukraine-east-1944").config
        moldova = sc.load_theatre("moldova-1944").config
        self.assertIn("water", south)
        self.assertTrue(south["water"]["drop_reservoirs"])
        self.assertNotIn("water", east)
        self.assertNotIn("water", moldova)

    def test_absent_opt_in_tables_are_off(self):
        era = copy.deepcopy(sc.load_era("pontic"))
        theatre = sc.load_theatre("ukraine-south-1944")
        bs.prepare_era_sites(era, theatre)
        town = {site["name"]: site for site in era["drop"]["new_towns"]["site"]}
        enerhodar = town["Enerhodar (Zaporizhzhia NPP, 1970)"]
        house = footprint(rect(enerhodar["east_m"], enerhodar["north_m"],
                               12.0, 9.0), {"building": "house"}, ghsl=1.0)
        self.assertEqual(bs.drop_reason(house, era), "new_town")
        without = copy.deepcopy(era)
        without["drop"].pop("new_towns", None)
        self.assertIsNone(bs.drop_reason(house, without))
        estate = {site["name"]: site
                  for site in era["drop"]["post_war_estates"]["site"]}
        cheryomushky = estate["Odessa Cheryomushky"]
        post_war = footprint(rect(cheryomushky["east_m"], cheryomushky["north_m"],
                                  12.0, 9.0), {"building": "house"}, ghsl=1.0)
        self.assertEqual(bs.drop_reason(post_war, era), "estate")
        without["drop"].pop("post_war_estates", None)
        self.assertIsNone(bs.drop_reason(post_war, without))

    def test_kerch_bridge_drops_by_id_and_period_crossings_stay(self):
        era = sc.load_era("pontic")
        for way_id in (768607169, 585581810, 724661649, 1101872552):
            self.assertIn(way_id, era["bridges"]["drop"])
        # The Kakhovka HPP dam road and rail deck (1950-56) had no 1944 deck.
        for way_id in (239203195, 239203199):
            self.assertIn(way_id, era["bridges"]["drop"])
            kind, _flags, reason = net.classify_way(
                {"bridge": "yes", "highway": "primary"}, era, way_id)
            self.assertIsNone(kind)
            self.assertEqual(reason, "bridge_drop")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "secondary"}, era, 768607169)
        self.assertIsNone(kind)
        self.assertEqual(reason, "bridge_drop")
        # Bender's 1877 Dniester railway bridge is a period crossing.
        self.assertIn(28584681, era["bridges"]["keep"])
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "railway": "rail"}, era, 28584681)
        self.assertIsNotNone(kind)
        # The 1932 DniproHES dam road and the Zaporizhzhia crossings stay too.
        for way_id in (810577360, 57016216, 29499427):
            self.assertIn(way_id, era["bridges"]["keep"])

    def test_earlier_bundles_still_use_ruthenian(self):
        for region in ("belarus-1944", "ukraine-west-1944"):
            theatre = sc.load_theatre(region)
            self.assertEqual(theatre.config["era"], "ruthenian")
            self.assertEqual(theatre.config["region"]["palette"], "ruthenian")
        era = sc.load_era("ruthenian")
        self.assertEqual(era["region"], "ruthenian")
        self.assertEqual(era["palette"], "ruthenian")


class IngrianEraTests(unittest.TestCase):
    """R31 russia-northwest-1944 / russia-svir-1944: ingrian era, clips, circles."""

    def test_ingrian_era_and_palette_cover_the_r31_region(self):
        era = sc.load_era("ingrian")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "ingrian")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertEqual(era["ghsl"]["built_fraction"], 0.10)
        self.assertEqual(era["density"]["max_per_ha"],
                         {"city": 50, "town": 30, "village": 20, "rural": 6})
        self.assertEqual(era["fill"]["mode"], "sparse")
        for table in ("modern_slabs", "modern_halls", "post_war_estates",
                      "post_war_airports", "reclaimed_land"):
            self.assertIn(table, era["drop"])
        estates = {site["name"]
                   for site in era["drop"]["post_war_estates"]["site"]}
        for site in ("Leningrad Kupchino", "Leningrad Grazhdanka",
                     "Leningrad Rzhevka", "Leningrad Lakhta Center",
                     "Sosnovy Bor nuclear plant", "Ust-Luga port",
                     "Kirishi town", "Kirishi refinery",
                     "Novgorod post-war west bank",
                     "Novgorod post-war east bank",
                     "Pskov post-war east bank", "Pskov post-war south",
                     "Velikiye Luki post-war rebuild",
                     "Pushkin/Tsarskoye Selo post-war town",
                     "Peterhof post-war town", "Gatchina post-war town",
                     "Pavlovsk post-war town",
                     "Lodeynoye Pole west estates",
                     "Lodeynoye Pole east estates",
                     "Lodeynoye Pole south estate",
                     "Olonets post-war estates", "Olonets west estate",
                     "Olonets north estate"):
            self.assertIn(site, estates)
        airports = {site["name"]
                    for site in era["drop"]["post_war_airports"]["site"]}
        self.assertIn("Pulkovo airport terminal", airports)
        for site in airports:
            for keep in ("Levashovo", "Gorelovo"):
                self.assertNotIn(keep, site)
        for table in (era["drop"]["post_war_estates"],
                      era["drop"]["post_war_airports"]):
            for site in table["site"]:
                with self.subTest(site=site["name"]):
                    self.assertGreater(site["radius_m"], 0)
                    self.assertGreaterEqual(site["radius_m"],
                                            site.get("keep_core_m", 0))
        # The Neva drawbridges and period Volkhov crossings are kept by
        # omission; the undated post-war Neva decks are listed by id.
        self.assertEqual(era["bridges"]["keep"], [])
        drop = set(era["bridges"]["drop"])
        for way in (317391534, 143868613, 143874150, 117802273,
                    156494646, 156494647,
                    157365375, 157365373, 305095448,
                    333119579, 333119586, 117802281,
                    374827148, 36921682):
            self.assertIn(way, drop)
        for way in (362796524, 309915522, 775822956, 242442740,
                    23084534, 23647370, 309641819):
            self.assertNotIn(way, drop)
        self.assertIn("cable-stayed", era["bridges"]["drop_structures"])
        self.assertIn("motorway", era["roads"]["drop"])
        water = sc.load_theatre("russia-northwest-1944").config["water"]
        self.assertTrue(water["drop_reservoirs"])
        keep = " ".join(water["keep_reservoir_names"])
        for reservoir in ("Volkhov", "Волхов"):
            self.assertIn(reservoir, keep)
        exclude = " ".join(water["exclude_names"])
        for reservoir in ("Nizhne-Svir", "Verkhne-Svir", "Нижнесвир"):
            self.assertIn(reservoir, exclude)
        for lake in ("Ладож", "Ilmen", "Peipus", "Pskov"):
            self.assertNotIn(lake, exclude)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/ingrian.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertEqual(len(palette["walls"]), 16)
        self.assertEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_ingrian_configs_split_the_svir_without_overlapping_karelia(self):
        # One ownership clip is intersected with the extract outline, so the
        # Svir front/east Ladoga shore is a companion bundle: the main clip
        # stops at 60.15 N (R29's Karelia clip) and the companion starts there
        # and at 30.6 E. Both are globe-only geodetic regions.
        main = sc.load_theatre("russia-northwest-1944")
        self.assertEqual(main.bounds_m,
                         sc.projected_region_bounds(27.3, 55.6, 36.0, 60.15))
        self.assertEqual(main.config["region"]["ownership_clip_deg"],
                         [27.3, 55.6, 36.0, 60.15])
        self.assertEqual(main.config["region"]["height_source"], "geodetic")
        self.assertEqual(main.config["osm"]["extracts"],
                         ["russia/northwestern-fed-district"])
        self.assertGreater(main.bounds_m[2], 2_000_000.0)   # beyond the old square
        svir = sc.load_theatre("russia-svir-1944")
        self.assertEqual(svir.bounds_m,
                         sc.projected_region_bounds(30.6, 60.15, 36.0, 61.3))
        self.assertEqual(svir.config["region"]["ownership_clip_deg"],
                         [30.6, 60.15, 36.0, 61.3])
        self.assertEqual(svir.config["region"]["height_source"], "geodetic")
        karelia = sc.load_theatre("karelia-isthmus-1944")
        karelia_clip = karelia.config["region"]["ownership_clip_deg"]
        self.assertLessEqual(main.config["region"]["ownership_clip_deg"][3],
                             karelia_clip[1])
        self.assertGreaterEqual(svir.config["region"]["ownership_clip_deg"][0],
                                karelia_clip[2])
        self.assertLessEqual(svir.config["region"]["ownership_clip_deg"][1],
                             karelia_clip[1])
        regions = sc.load_registry()
        self.assertIn("russia-northwest-1944", regions)
        self.assertIn("russia-svir-1944", regions)
        self.assertEqual(len(regions), len(set(regions)))

    def test_ingrian_post_war_circles_are_opt_in(self):
        era = sc.load_era("ingrian")
        bs.prepare_era_sites(era, sc.load_theatre("russia-northwest-1944"))
        sites = {site["name"]: site
                 for site in era["drop"]["post_war_estates"]["site"]}
        kupchino = sites["Leningrad Kupchino"]
        house = footprint(rect(kupchino["east_m"] + 300.0,
                               kupchino["north_m"], 12.0, 9.0),
                          {"building": "house"}, ghsl=1.0)
        self.assertEqual(bs.drop_reason(house, era), "estate")
        # A period block inside the 3.5 km Leningrad core keeps its levels; the
        # flat 6-storey cap drops a post-war 7-storey tower.
        period = footprint(rect(0, 0, 20, 15),
                           {"building": "apartment", "building:levels": "6"},
                           ghsl=1.0, core_name="Санкт-Петербург",
                           core_distance=1000.0, core_kind="city")
        self.assertIsNone(bs.drop_reason(period, era))
        tower = footprint(rect(0, 0, 20, 15),
                          {"building": "apartment", "building:levels": "7"},
                          ghsl=1.0, core_name="Санкт-Петербург",
                          core_distance=1000.0, core_kind="city")
        self.assertEqual(bs.drop_reason(tower, era), "levels")
        # Absent tables = off: the same house survives without the estate table
        # and a Vasilievsky west-end point survives without reclaimed_land.
        without = copy.deepcopy(era)
        without["drop"].pop("post_war_estates", None)
        self.assertIsNone(bs.drop_reason(house, without))
        vas = era["drop"]["reclaimed_land"]["site"][0]
        self.assertEqual(bs.point_reclaimed_reason(
            vas["east_m"], vas["north_m"], era), "reclaimed_land")
        without["drop"].pop("reclaimed_land", None)
        self.assertIsNone(bs.point_reclaimed_reason(
            vas["east_m"], vas["north_m"], without))

    def test_ingrian_coordinates_keep_the_1944_targets(self):
        # Spot-check the road/rail class rules and the named work escapes: the
        # 1944 KAD ring and flood dam are motorway class and drop, while a named
        # shipyard/plant inside a retail/commercial polygon is exempt.
        era = sc.load_era("ingrian")
        bs.prepare_era_sites(era, sc.load_theatre("russia-northwest-1944"))
        kind, _flags, reason = net.classify_way(
            {"highway": "motorway"}, era, 1)
        self.assertIsNone(kind)
        self.assertEqual(reason, "drop:motorway")
        kind, _flags, reason = net.classify_way(
            {"highway": "primary"}, era, 1)
        self.assertIsNotNone(kind)
        self.assertEqual(reason, "road")
        works = footprint(rect(0, 0, 40, 20),
                          {"building": "yes", "name": "Балтийский завод"},
                          landuse="retail", ghsl=1.0)
        self.assertIsNone(bs.drop_reason(works, era))
        # The 1965 Alexander Nevsky deck drops by id; the 1916 Palace Bridge
        # (movable, primary) and the 1911 Bolsheokhtinsky stay.
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "primary"}, era, 317391534)
        self.assertIsNone(kind)
        self.assertEqual(reason, "bridge_drop")
        kind, _flags, reason = net.classify_way(
            {"bridge": "movable", "highway": "primary"}, era, 362796524)
        self.assertIsNotNone(kind)
        self.assertEqual(reason, "road")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "secondary"}, era, 242442740)
        self.assertIsNotNone(kind)
        self.assertEqual(reason, "road")


if __name__ == "__main__":
    unittest.main()


class MergedBlockPaletteTests(unittest.TestCase):
    """L2 prisms take the palette entry covering most of their floor area."""

    @staticmethod
    def _fp(fp_id: int, size: float, archetype: str) -> "bs.Footprint":
        fp = bs.Footprint(fp_id, {"building": "yes"},
                          Polygon([(0, 0), (size, 0), (size, size), (0, size)]))
        fp.archetype = archetype
        return fp

    def test_largest_floor_area_wins(self):
        members = [self._fp(8, 10.0, "house"), self._fp(16, 10.0, "house"),
                   self._fp(24, 40.0, "industrial")]
        archetype, variant = bs.dominant_palette_key(members, [0, 1, 2])
        self.assertEqual(archetype, sc.ARCHETYPE_ID["industrial"])
        self.assertEqual(variant, bs.footprint_variant(members[2]))

    def test_same_key_areas_add_up(self):
        a, b = self._fp(8, 10.0, "house"), self._fp(8, 10.0, "house")   # same id → same variant
        big = self._fp(24, 12.0, "industrial")
        archetype, _ = bs.dominant_palette_key([a, b, big], [0, 1, 2])
        self.assertEqual(archetype, sc.ARCHETYPE_ID["house"])            # 200 m² > 144 m²

    def test_no_members_falls_back_to_house(self):
        self.assertEqual(bs.dominant_palette_key([], []), (sc.ARCHETYPE_ID["house"], 0))

    def test_unknown_archetype_counts_as_house(self):
        fp = self._fp(8, 10.0, "")
        archetype, _ = bs.dominant_palette_key([fp], [0])
        self.assertEqual(archetype, sc.ARCHETYPE_ID["house"])


class CentralRussianR32Tests(unittest.TestCase):
    """R32 russia-west-1944: centralrussian era/palette, circles and bridges."""

    def theatre(self):
        return sc.Theatre("russia-west-1944", sc.CRS, sc.ORIGIN_EASTING,
                          sc.ORIGIN_NORTHING,
                          (1888000.0, 632000.0, 2784000.0, 1536000.0), "A", {},
                          Path("/tmp/does-not-exist.lock"))

    def test_centralrussian_era_and_palette_cover_the_r32_region(self):
        era = sc.load_era("centralrussian")
        defaults, roof_tags = bs.archetype_defaults(era)
        self.assertEqual(sorted(defaults), sorted(sc.ARCHETYPES))
        self.assertTrue(roof_tags)
        self.assertEqual(era["palette"], "centralrussian")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(era["drop"]["max_levels"], 6)
        self.assertEqual(era["drop"]["min_area_m2"], 20)
        # Sparse central-Russian fill: outside the dense city cores the OSM
        # fabric is villages, not continuous blocks.
        self.assertEqual(era["fill"]["ghsl_fraction"], 0.20)
        self.assertEqual(era["fill"]["osm_ratio"], 0.40)
        self.assertEqual(era["fill"]["max_cell_records"], 1600)

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/centralrussian.json")
            .read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertEqual(len(palette["walls"]), 16)
        self.assertEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_centralrussian_config_is_globe_only_with_a_geodetic_source(self):
        theatre = sc.load_theatre("russia-west-1944")
        self.assertEqual(theatre.bounds_m,
                         (1888000.0, 632000.0, 2784000.0, 1536000.0))
        config = theatre.config
        self.assertEqual(config["era"], "centralrussian")
        self.assertEqual(config["region"]["palette"], "centralrussian")
        self.assertEqual(config["region"]["ownership"], "extracts")
        self.assertEqual(config["osm"]["extracts"],
                         ["russia/central-fed-district"])
        # The clipped target 30.7-39.4 E / 49.9-55.4 N is inside the snapped
        # rectangle; the clip removes the UTM convergence overreach.
        self.assertEqual(config["region"]["ownership_clip_deg"],
                         [30.7, 49.9, 39.4, 55.4])
        self.assertEqual(config["region"]["height_source"], "geodetic")
        self.assertIn("russia-west-1944", sc.load_registry())

    def test_r32_circles_are_opt_in_and_protect_the_historic_cores(self):
        era = sc.load_era("centralrussian")
        bs.prepare_era_sites(era, self.theatre())
        sites = {site["name"]: site
                 for site in era["drop"]["post_war_estates"]["site"]}
        left_bank = sites["Voronezh left bank"]
        self.assertEqual(bs.drop_reason(
            footprint(rect(left_bank["east_m"], left_bank["north_m"],
                           12.0, 9.0), {"building": "house"}, ghsl=1.0), era),
            "estate")
        # The Voronezh historic-centre entry is a protected core of its full
        # radius: its pre-war grid survives the post-war circle.
        historic = sites["Voronezh historic centre (sparse)"]
        self.assertIsNone(bs.drop_reason(
            footprint(rect(historic["east_m"], historic["north_m"],
                           12.0, 9.0), {"building": "house"}, ghsl=1.0), era))
        airport = {site["name"]: site
                   for site in era["drop"]["post_war_airports"]["site"]}
        kursk = airport["Kursk Vostochny terminal"]
        self.assertEqual(bs.drop_reason(
            footprint(rect(kursk["east_m"], kursk["north_m"], 30.0, 20.0),
                      {"building": "hangar", "aeroway": "hangar"}, ghsl=1.0),
            era), "airport")
        # Absent opt-in tables are off, so earlier regions are unchanged.
        without = copy.deepcopy(era)
        without["drop"].pop("post_war_estates", None)
        without["drop"].pop("post_war_airports", None)
        self.assertIsNone(bs.drop_reason(
            footprint(rect(left_bank["east_m"], left_bank["north_m"],
                           12.0, 9.0), {"building": "house"}, ghsl=1.0),
            without))
        self.assertIsNone(bs.drop_reason(
            footprint(rect(kursk["east_m"], kursk["north_m"], 30.0, 20.0),
                      {"building": "hangar", "aeroway": "hangar"}, ghsl=1.0),
            without))

    def test_r32_undated_post_war_decks_drop_and_the_stone_decks_stay(self):
        era = sc.load_era("centralrussian")
        drop = set(era["bridges"]["drop"])
        self.assertEqual(len(drop), 36)
        for way in (78353441, 1009869684, 27495701, 24674102, 9929269,
                    97233907):
            self.assertIn(way, drop)
        # The old masonry decks are kept by omission, not pinned.
        for way in (27402947, 36977721):
            self.assertNotIn(way, drop)
            kind, _flags, reason = net.classify_way(
                {"bridge": "yes", "highway": "secondary"}, era, way)
            self.assertIsNotNone(kind)
            self.assertEqual(reason, "road")
        kind, _flags, reason = net.classify_way(
            {"bridge": "yes", "highway": "secondary"}, era, 78353441)
        self.assertIsNone(kind)
        self.assertEqual(reason, "bridge_drop")

    def test_r32_water_pack_drops_the_post_war_reservoirs(self):
        import build_waterways as bw
        water = sc.load_theatre("russia-west-1944").config["water"]
        self.assertTrue(water["drop_reservoirs"])
        names = " ".join(water["exclude_names"])
        for name in ("Voronezh", "Воронеж", "Tsimlyansk", "Novovoronezh"):
            self.assertIn(name, names)
        self.assertTrue(bw.water_excluded(
            {"water": "reservoir", "name": "Воронежское водохранилище"}, water))
        self.assertTrue(bw.water_excluded(
            {"water": "reservoir"}, water))
        self.assertTrue(bw.water_excluded(
            {"water": "lake", "name": "Voronezh reservoir"}, water))
        # Absent key = off: the same reservoir stays in an earlier pack.
        self.assertFalse(bw.water_excluded(
            {"water": "reservoir", "name": "Воронежское водохранилище"}, {}))


class RegistryCrossCheckLowMemTests(unittest.TestCase):
    """Low-memory numpy cross-check and regression tests for check_structures."""

    @staticmethod
    def _make_record(rid: int) -> sc.Record:
        return sc.Record(
            id=int(rid), east=100.0, north=100.0, elevation=0.0, yaw=0.0,
            length=10.0, width=6.0, eave=5.0, roof=sc.ROOF_ID["gable"],
            pitch=40, archetype=sc.ARCHETYPE_ID["house"], variant=0, flags=0)

    @staticmethod
    def _make_mesh(mid: int) -> sc.Mesh:
        return sc.Mesh(
            id=int(mid), archetype=sc.ARCHETYPE_ID["house"], variant=0, flags=0,
            roof=sc.ROOF_ID["gable"], eave=5.0, elevation=0.0,
            rings=[[(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]],
            triangles=[(0, 1, 2), (0, 2, 3)])

    def _write_bundle(self, root: Path, region_id: str, cells=(), blocks=()) -> None:
        directory = root / region_id / "structures"
        (directory / "cells").mkdir(parents=True, exist_ok=True)
        (directory / "blocks").mkdir(parents=True, exist_ok=True)
        manifest = {
            "version": sc.FORMAT_VERSION,
            "cellSizeMeters": 2000,
            "blockSizeMeters": 8000,
            "cells": [],
            "blocks": [],
        }
        for kind, prefix, items, out_key in (
            ("cells", "c", cells, "cells"),
            ("blocks", "b", blocks, "blocks"),
        ):
            for x, y, rec_ids, mesh_ids in items:
                records = [self._make_record(rid) for rid in rec_ids]
                meshes = [self._make_mesh(mid) for mid in mesh_ids]
                blob = sc.encode_cell(x, y, records, meshes, [])
                rel = f"{kind}/{prefix}_{x}_{y}.bin"
                (directory / rel).write_bytes(blob)
                manifest[out_key].append({
                    "x": x, "y": y, "file": rel,
                    "records": len(records), "meshes": len(meshes),
                    "lines": 0, "bytes": len(blob),
                })
        (directory / "manifest.json").write_text(json.dumps(manifest))

    @staticmethod
    def _write_registry(root: Path, region_ids: list[str]) -> Path:
        path = root / "structures-regions.toml"
        quoted = ", ".join(f'"{rid}"' for rid in region_ids)
        path.write_text(f"regions = [{quoted}]\n")
        return path

    def test_cross_region_duplicate_cell_record_id_is_detected(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-rcheck-") as tmp:
            root = Path(tmp)
            oid = (1 << 63) + 1234567
            self._write_bundle(root, "region-a", cells=[(1, 2, [oid], [])])
            self._write_bundle(root, "region-b", cells=[(3, 4, [oid], [])])
            issues, stats = cs.registry_cross_check(
                self._write_registry(root, ["region-a", "region-b"]), root)
            self.assertEqual(
                issues,
                [f"object id {oid} emitted by region-a cell 1,2 and region-b cell 3,4"])
            self.assertEqual(stats["regions"], ["region-a", "region-b"])
            self.assertEqual(stats["cells"], 2)
            self.assertEqual(stats["sharedCells"], 0)

    def test_cross_region_duplicate_cell_mesh_id_is_detected(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-rcheck-") as tmp:
            root = Path(tmp)
            mid = 999888777 << 3
            self._write_bundle(root, "region-a", cells=[(0, 0, [10], [mid])])
            self._write_bundle(root, "region-b", cells=[(0, 0, [20], [mid])])
            issues, stats = cs.registry_cross_check(
                self._write_registry(root, ["region-a", "region-b"]), root)
            self.assertEqual(
                issues,
                [f"object id {mid} emitted by region-a cell 0,0 and region-b cell 0,0"])
            self.assertEqual(stats["sharedCells"], 1)

    def test_same_region_duplicate_cell_and_block_ids_are_not_flagged(self):
        # Regression test: previously owners[object_id] = (object_id, label)
        # compared int != str and falsely flagged same-region duplicates.
        with tempfile.TemporaryDirectory(prefix="iron-skies-rcheck-") as tmp:
            root = Path(tmp)
            self._write_bundle(
                root, "region-a",
                cells=[
                    (0, 0, [100, 100], [200]),
                    (0, 1, [100], [200]),
                ],
                blocks=[
                    (0, 0, [300, 300], [400]),
                    (0, 1, [300], [400]),
                ],
            )
            self._write_bundle(
                root, "region-b",
                cells=[(1, 0, [101], [201])],
                blocks=[(1, 0, [301], [401])],
            )
            issues, stats = cs.registry_cross_check(
                self._write_registry(root, ["region-a", "region-b"]), root)
            self.assertEqual(issues, [])
            self.assertEqual(stats["cells"], 3)
            self.assertEqual(stats["blocks"], 3)

    def test_cross_region_block_prism_reuse_allowed_but_block_record_flagged(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-rcheck-") as tmp:
            root = Path(tmp)
            prism_id = (0 << 32) | 1
            tower_id = (424242 << 3) | 7
            # Shared block prism mesh ID across regions is legal.
            self._write_bundle(
                root, "region-a",
                blocks=[(0, 0, [(10 << 3) | 7], [prism_id])],
            )
            self._write_bundle(
                root, "region-b",
                blocks=[(0, 0, [(20 << 3) | 7], [prism_id])],
            )
            issues, stats = cs.registry_cross_check(
                self._write_registry(root, ["region-a", "region-b"]), root)
            self.assertEqual(issues, [])
            self.assertEqual(stats["sharedBlocks"], 1)

            # Shared block record ID (church tower) IS a cross-region collision.
            self._write_bundle(
                root, "region-b",
                blocks=[(0, 0, [tower_id], [prism_id])],
            )
            self._write_bundle(
                root, "region-a",
                blocks=[(0, 0, [tower_id], [prism_id])],
            )
            issues, _stats = cs.registry_cross_check(
                self._write_registry(root, ["region-a", "region-b"]), root)
            self.assertEqual(
                issues,
                [f"object id {tower_id} emitted by region-a block 0,0 and region-b block 0,0"])

    def test_max_issues_caps_reported_collisions(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-rcheck-") as tmp:
            root = Path(tmp)
            shared_ids = list(range(1000, 1080))
            self._write_bundle(root, "region-a", cells=[(0, 0, shared_ids, [])])
            self._write_bundle(root, "region-b", cells=[(0, 0, shared_ids, [])])
            issues, stats = cs.registry_cross_check(
                self._write_registry(root, ["region-a", "region-b"]),
                root, max_issues=7)
            self.assertEqual(len(issues), 7)
            for issue in issues:
                self.assertIn("emitted by region-a cell 0,0 and region-b cell 0,0", issue)
            self.assertEqual(stats["cells"], 2)
            self.assertEqual(stats["sharedCells"], 1)

    def test_decode_failure_reported_without_stopping_cross_check(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-rcheck-") as tmp:
            root = Path(tmp)
            self._write_bundle(root, "region-a", cells=[(0, 0, [77], [])])
            self._write_bundle(root, "region-b", cells=[(0, 0, [77], [])])
            # Corrupt region-a's cell 1,0 file
            bad_path = root / "region-a" / "structures" / "cells" / "c_1_0.bin"
            bad_path.write_bytes(b"not-zlib")
            manifest_path = root / "region-a" / "structures" / "manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["cells"].append({
                "x": 1, "y": 0, "file": "cells/c_1_0.bin",
                "records": 0, "meshes": 0, "lines": 0, "bytes": 8,
            })
            manifest_path.write_text(json.dumps(manifest))

            issues, stats = cs.registry_cross_check(
                self._write_registry(root, ["region-a", "region-b"]), root)
            self.assertEqual(len(issues), 2)
            self.assertTrue(any("region-a cell 1,0: decode failed:" in i for i in issues))
            self.assertTrue(any(
                "object id 77 emitted by region-a cell 0,0 and region-b cell 0,0" == i
                for i in issues))
            self.assertEqual(stats["cells"], 3)


class NorthAfricaPhase3Tests(unittest.TestCase):
    """Spec 0025 Phase 3: North Africa era, palette, bounds and registry configs."""

    REGIONS = (
        "tunisia-1944",
        "libya-1944",
        "egypt-delta-1944",
        "algeria-morocco-1944",
    )

    def test_northafrica_era_and_palette_are_complete(self):
        era = sc.load_era("northafrica")
        self.assertEqual(era["region"], "northafrica")
        self.assertEqual(era["palette"], "northafrica")
        self.assertEqual(era["year"], 1944)
        self.assertEqual(sorted(era["archetypes"]), sorted(sc.ARCHETYPES))

        palette = json.loads(
            (ROOT / "game/assets/structures/palettes/northafrica.json").read_text())
        self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
        self.assertEqual(len(palette["walls"]), 16)
        self.assertEqual(len(palette["roofs"]), 8)
        for archetype, entry in palette["archetypes"].items():
            with self.subTest(archetype=archetype):
                self.assertEqual(len(entry["walls"]), 8)
                self.assertEqual(len(entry["roofs"]), 8)
                self.assertTrue(all(0 <= i < len(palette["walls"])
                                    for i in entry["walls"]))
                self.assertTrue(all(0 <= i < len(palette["roofs"])
                                    for i in entry["roofs"]))
                self.assertIn(entry["style"], range(8))

    def test_north_africa_regions_registered_with_geodetic_and_extracts(self):
        registry = sc.load_registry()
        eu_end = registry.index("france-southeast-1944")
        for idx, region in enumerate(self.REGIONS):
            self.assertIn(region, registry)
            self.assertGreater(registry.index(region), eu_end + idx)
            theatre = sc.load_theatre(region)
            self.assertEqual(theatre.config["era"], "northafrica")
            self.assertEqual(theatre.config["region"]["palette"], "northafrica")
            self.assertEqual(theatre.config["region"]["height_source"], "geodetic")
            self.assertEqual(theatre.ownership, "extracts")
            self.assertTrue(all(ext.startswith("africa/")
                                for ext in theatre.config["osm"]["extracts"]))
            clip = theatre.config["region"].get("ownership_clip_deg")
            if region == "tunisia-1944":
                self.assertIsNone(clip)
            else:
                self.assertEqual(len(clip), 4)
                self.assertGreaterEqual(clip[1], 26.5)
                self.assertLessEqual(clip[3], 37.5)
                self.assertEqual(theatre.bounds_m,
                                 sc.projected_region_bounds(*clip))


