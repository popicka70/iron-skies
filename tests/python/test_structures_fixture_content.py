"""The content comparison that stands in for the byte lock on some hosts must notice real changes."""

from __future__ import annotations

import copy
import json
import math
import unittest

from structures_fixture_content import CONTENT, assert_reference_bytes, differences


class ContentComparisonTests(unittest.TestCase):
    def setUp(self):
        self.want = json.loads(CONTENT.read_text())
        self.got = copy.deepcopy(self.want)
        self.cell = self.got["cells"]["cells/c_0_0.bin"]
        self.mesh = self.got["cells"]["blocks/b_0_0.bin"]["meshes"][0]

    def assert_noticed(self, part: str):
        found = differences(self.got, self.want)
        self.assertEqual(len(found), 1, found)
        self.assertIn(part, found[0])

    def test_same_content_has_no_differences(self):
        self.assertEqual(differences(self.got, self.want), [])

    def test_notices_a_house_moved_by_a_centimetre(self):
        self.cell["records"][5]["east"] += 0.01
        self.assert_noticed("/records/5/east")

    def test_notices_another_palette_variant(self):
        self.mesh["variant"] += 1
        self.assert_noticed("/meshes/0/variant")

    def test_notices_a_missing_building_and_a_lost_triangle(self):
        del self.cell["records"][5]
        self.assert_noticed("/records")
        self.cell["records"] = copy.deepcopy(self.want["cells"]["cells/c_0_0.bin"]["records"])
        self.mesh["triangleArea"] -= 1.0
        self.assert_noticed("/triangleArea")

    def test_yaw_compares_over_the_half_turn(self):
        record = self.cell["records"][0]
        record["yaw"] += math.pi
        self.assertEqual(differences(self.got, self.want), [])
        record["yaw"] += 0.001
        self.assert_noticed("/yaw")

    def test_unlisted_geos_versions_keep_the_byte_comparison(self):
        for geos in ((3, 14, 1), (3, 15, 0), (3, 12, 0)):
            with self.subTest(geos=geos), self.assertRaises(AssertionError):
                assert_reference_bytes(self, CONTENT, "other", "reference", geos)


if __name__ == "__main__":
    unittest.main()
