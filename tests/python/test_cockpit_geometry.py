"""Synthetic tests for every cockpit geometry gate (no Blender required)."""

from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from cockpit_geometry.checks import (  # noqa: E402
    check_floating,
    check_frames,
    check_glazing,
    check_pilot,
    check_skin,
    check_symmetry,
    game_eye_to_blender,
)
from cockpit_geometry.crops import crop_box  # noqa: E402
from cockpit_geometry.mesh import Mesh, authored_parts, connected_islands  # noqa: E402


def box(name, centre=(0, 0, 0), size=(1, 1, 1), material="Frame"):
    x, y, z = np.asarray(centre)
    sx, sy, sz = np.asarray(size) * 0.5
    vertices = np.array([
        (x-sx, y-sy, z-sz), (x+sx, y-sy, z-sz),
        (x+sx, y+sy, z-sz), (x-sx, y+sy, z-sz),
        (x-sx, y-sy, z+sz), (x+sx, y-sy, z+sz),
        (x+sx, y+sy, z+sz), (x-sx, y+sy, z+sz),
    ])
    triangles = np.array([
        (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
        (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7),
    ])
    return Mesh(name, vertices, triangles, (material,), np.zeros(12, dtype=int))


def quad(name, points, material="Frame", inward=(0, -1, 0)):
    triangles = np.array([(0, 1, 2), (0, 2, 3)])
    normals = np.tile(np.asarray(inward), (2, 1))
    return Mesh(name, np.asarray(points, dtype=float), triangles, (material,),
                np.zeros(2, dtype=int), normals)


class GlazingFitTests(unittest.TestCase):
    def test_surface_bvh_pass_and_fail(self):
        canopy = [quad("Canopy", [(-1, 0, 0), (1, 0, 0), (1, 1, 0), (-1, 1, 0)])]
        good = quad("HoodPane", [(-1, 0, .005), (1, 0, .005),
                                  (1, 1, .005), (-1, 1, .005)], "Glass")
        bad = quad("HoodPane", [(-1, 0, .02), (1, 0, .02),
                                (1, 1, .02), (-1, 1, .02)], "Glass")
        config = {"glazing": {"objects": ["HoodPane"]}}
        self.assertTrue(check_glazing([good], canopy, config)["pass"])
        self.assertFalse(check_glazing([bad], canopy, config)["pass"])

    def test_windscreen_mount_pair_gap_pass_and_fail(self):
        canopy = [quad("Canopy", [(-1, 0, 0), (1, 0, 0), (1, 1, 0), (-1, 1, 0)])]
        hood = quad("HoodPane", [(-1, 0, .001), (-.01, 0, .001),
                                 (-.01, 1, .001), (-1, 1, .001)], "Glass")
        touching = quad("ArmourPane", [(-.01, 0, .001), (1, 0, .001),
                                       (1, 1, .001), (-.01, 1, .001)], "Glass")
        floating = quad("ArmourPane", [(0.01, 0, .001), (1, 0, .001),
                                       (1, 1, .001), (.01, 1, .001)], "Glass")
        config = {
            "glazing": {
                "objects": ["HoodPane", "ArmourPane"],
                "mount_pairs": [["HoodPane", "ArmourPane"]],
            },
        }
        self.assertTrue(check_glazing([hood, touching], canopy, config)["pass"])
        self.assertFalse(check_glazing([hood, floating], canopy, config)["pass"])

    def test_internal_armour_is_measured_to_its_mount_not_exterior(self):
        exterior = [quad("Canopy", [(-1, 1, 0), (1, 1, 0),
                                    (1, 2, 0), (-1, 2, 0)])]
        armour = quad("ArmourPane", [(-.1, 0, .1), (.1, 0, .1),
                                     (.1, .01, .1), (-.1, .01, .1)], "Glass")
        mount = quad("Windscreen armour rebate", [
            (-.1, 0, .105), (.1, 0, .105),
            (.1, .01, .105), (-.1, .01, .105),
        ])
        report = check_glazing([armour, mount], exterior, {
            "glazing": {
                "objects": ["ArmourPane"],
                "internal_objects": ["ArmourPane"],
                "mount_objects": ["Windscreen armour rebate*"],
            },
        })
        self.assertTrue(report["pass"])

    def test_authored_parts_preserve_pre_join_names(self):
        combined = box("CockpitStructure", material="Frame")
        combined.vertex_part_ids = np.array([4] * len(combined.vertices))
        parts = authored_parts([combined], {4: "Seat support"})
        self.assertEqual([part.name for part in parts], ["Seat support"])


class FrameTests(unittest.TestCase):
    def test_sections_are_measured_and_gated(self):
        canopy = [quad("Canopy", [(-1, 0, 0), (1, 0, 0), (1, 1, 0), (-1, 1, 0)])]
        good = box("Bow", (0, .5, .008), (.15, .02, .016), "CockpitFrame")
        oversized = box("Bow", (0, .5, .008), (.15, .06, .05), "CockpitFrame")
        floating = box("Bow", (0, .5, .04), (.15, .02, .016), "CockpitFrame")
        config = {"frames": {"materials": ["*Frame*"]}, "glazing": {"objects": ["HoodPane"]}}
        self.assertTrue(check_frames(connected_islands(good), canopy, config)["pass"])
        self.assertFalse(check_frames(connected_islands(oversized), canopy, config)["pass"])
        self.assertFalse(check_frames(connected_islands(floating), canopy, config)["pass"])


class FloatingTests(unittest.TestCase):
    def test_connected_islands_pass_only_when_supported(self):
        first = box("Panel", material="Steel")
        touching = box("Switch", centre=(0, .502, 0), size=(.02, .04, .04), material="Steel")
        floating = box("Switch", centre=(0, .55, 0), size=(.02, .004, .02), material="Steel")
        exterior = [box("Skin", centre=(0, 0, -2), size=(4, 4, .1))]
        self.assertTrue(check_floating(connected_islands(first) + connected_islands(touching),
                                       exterior, {})["pass"])
        self.assertFalse(check_floating(connected_islands(first) + connected_islands(floating),
                                        exterior, {})["pass"])

    def test_documented_whitelist_has_a_reason(self):
        island = connected_islands(box("ReflectorPane", centre=(0, 0, 0)))
        report = check_floating(island, [], {
            "floating": {"whitelist": {"ReflectorPane*": "glass is held by thin posts"}},
        })
        self.assertTrue(report["pass"])

    def test_subdetail_is_not_an_independent_part_failure(self):
        detail = connected_islands(box("Screw.001", centre=(0, 0, 0)))
        self.assertTrue(check_floating(detail, [], {
            "floating": {"detail_objects": ["*screw*"]},
        })["pass"])


class SkinTests(unittest.TestCase):
    def test_cockpit_penetration_uses_exterior_visibility(self):
        hull = [box("Fuselage", size=(2, 2, 2))]
        inside = connected_islands(box("Seat", size=(.1, .1, .1)))
        outside = connected_islands(box("Seat", centre=(1.1, 0, 0), size=(.1, .1, .1)))
        self.assertTrue(check_skin([inside[0]], hull, inside, {})["pass"])
        self.assertFalse(check_skin([outside[0]], hull, outside, {})["pass"])

    def test_exterior_intrusion_box_is_reported(self):
        exterior = [box("Former", centre=(0, 0, 0), size=(.2, .2, .2))]
        report = check_skin([], exterior, [], {
            "skin": {
                "intrusion_objects": ["Former"],
                "intrusion_box": {"min_m": [-1, -1, -1], "max_m": [1, 1, 1]},
            },
        })
        self.assertFalse(report["pass"])


def pilot_fixture():
    canopy = [box("Canopy", centre=(0, .1, .42), size=(1.2, 1.4, .9), material="Glass")]
    panel = quad("Panel", [(-.2, .1, .18), (.2, .1, .18),
                           (.2, .1, .34), (-.2, .1, .34)], "CockpitCrackle")
    reflector = quad("ReflectorPane", [(-.05, .0, .27), (.05, .0, .27),
                                       (.05, .0, .35), (-.05, .0, .35)], "Glass")
    config = {
        "pilot": {
            "eye_m": [0, -.45, .31],
            "frame_materials": ["*Frame*"],
            "panel_materials": ["*Crackle*"],
            "reflector_objects": ["ReflectorPane"],
            "windscreen_bow_z_m": .4,
        },
    }
    return canopy, [panel, reflector], config


class PilotTests(unittest.TestCase):
    def test_clearance_sight_and_panel_pass_or_fail(self):
        canopy, cockpit, config = pilot_fixture()
        frame = box("Bow", centre=(0, .5, .82), size=(1, .03, .03))
        frame_islands = connected_islands(panel) if False else connected_islands(frame)
        islands = [*connected_islands(cockpit[0]), *connected_islands(cockpit[1]), *frame_islands]
        self.assertTrue(check_pilot(cockpit, islands, canopy, config)["pass"])
        changed = {**config, "pilot": {**config["pilot"], "eye_m": [0, -.45, .05]}}
        self.assertFalse(check_pilot(cockpit, islands, canopy, changed)["pass"])

    def test_main_eye_offset_converts_without_guessing_game_scale(self):
        np.testing.assert_allclose(game_eye_to_blender(.10, .748), (0, -.10, .748))
        canopy, cockpit, config = pilot_fixture()
        report_with_offset = check_pilot(cockpit, connected_islands(cockpit[0]), canopy, {
            **config, "pilot": {**config["pilot"], "eye_m": game_eye_to_blender(.45, .31).tolist()},
        })
        report_without_offset = check_pilot(cockpit, connected_islands(cockpit[0]), canopy, {
            **config, "pilot": {**config["pilot"], "eye_m": game_eye_to_blender(0, .31).tolist()},
        })
        self.assertNotEqual(report_with_offset["details"]["eye_clearance_mm"],
                            report_without_offset["details"]["eye_clearance_mm"])


class SymmetryTests(unittest.TestCase):
    def test_mirror_pairs_match_within_ten_millimetres(self):
        good = box("rail_left#", centre=(-.2, 0, 0), size=(.02, .1, .02))
        match = box("rail_right#", centre=(.205, 0, 0), size=(.02, .1, .02))
        bad = box("rail_right#", centre=(.22, 0, 0), size=(.02, .1, .02))
        config = {"symmetry": {"pairs": [{"left": "rail_left*", "right": "rail_right*"}]}}
        self.assertTrue(check_symmetry(connected_islands(good) + connected_islands(match), config)["pass"])
        self.assertFalse(check_symmetry(connected_islands(good) + connected_islands(bad), config)["pass"])


class CropTests(unittest.TestCase):
    def test_crop_is_centred_on_part_bbox_and_keeps_output_aspect(self):
        bounds = (900, 500, 920, 530)
        crop = crop_box((1280, 720), bounds)
        left, top, right, bottom = crop
        self.assertGreater(right, left)
        self.assertGreater(bottom, top)
        self.assertAlmostEqual((right - left) / (bottom - top), 4 / 3, delta=.01)
        self.assertLessEqual(left, 900)
        self.assertGreaterEqual(right, 920)

    def test_crop_never_exceeds_render(self):
        self.assertEqual(
            crop_box((1280, 720), (1200, 650, 1280, 720)),
            (1067, 560, 1280, 720),
        )


if __name__ == "__main__":
    unittest.main()
