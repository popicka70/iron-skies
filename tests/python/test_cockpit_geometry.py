"""Synthetic tests for every cockpit geometry gate (no Blender required)."""

import json
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from cockpit_geometry.bar_ends import measure as measure_bars  # noqa: E402
from cockpit_geometry.layout import measure as measure_layout  # noqa: E402
from cockpit_geometry.checks import (  # noqa: E402
    check_bezel_overlaps,
    check_floating,
    check_frames,
    check_geometry,
    check_glazing,
    check_pilot,
    check_sight_armour_clearance,
    check_skin,
    check_symmetry,
    game_eye_to_blender,
)
from cockpit_geometry.crops import crop_box  # noqa: E402
from cockpit_geometry.fleet_audit import OPEN_COCKPIT_SEE_THROUGH_EXEMPT, audit_configs  # noqa: E402
from cockpit_geometry.mesh import Mesh, TriangleBVH, authored_parts, connected_islands  # noqa: E402
from cockpit_geometry.see_through import EXTENDED_HEADS, HEADS, measure  # noqa: E402
from cockpit_geometry.sight_view import measure as measure_sight  # noqa: E402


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


class SeeThroughTests(unittest.TestCase):
    """A pilot in a box: closed below, a window ahead, and a nose deck behind an instrument panel."""

    CONFIG = {"pilot": {"eye_m": [0, 0, 0]}, "see_through": {"deck_objects": ["Deck"]}}

    def area(self, *extra, config=None, panes=True):
        tub = [quad("Tub", [(-3, -3, -1), (3, -3, -1), (3, 3, -1), (-3, 3, -1)]),
               quad("Deck", [(-3, 1, -.2), (3, 1, -.2), (3, 2, -.2), (-3, 2, -.2)]), *extra]
        glass = [quad("HoodPane", [(-9, 2.1, -2), (9, 2.1, -2), (9, 2.1, 5), (-9, 2.1, 5)], "Glass")] if panes else []
        hull = [quad("FuselageFront", [(-9, 4, -9), (9, 4, -9), (9, 4, 9), (-9, 4, 9)])]
        return measure(tub + glass, hull, tub, config or self.CONFIG, TriangleBVH, step_deg=4.0, yaw_deg=20.0,
                       pitch_deg=(-40.0, 0.0))

    def test_view_out_beneath_the_deck_is_a_hole_even_through_glass(self):
        self.assertGreater(self.area()["area_deg2"], 0)

    def test_a_closed_panel_leaves_no_hole_and_the_window_is_allowed(self):
        panel = quad("Panel", [(-3, 1, -1), (3, 1, -1), (3, 1, -.2), (-3, 1, -.2)])
        self.assertEqual(self.area(panel)["area_deg2"], 0)

    def test_shadow_proxies_and_glass_materials_close_nothing(self):
        points = [(-3, 1, -1), (3, 1, -1), (3, 1, -.2), (-3, 1, -.2)]
        hidden = quad("CabinShadowPanel", points), quad("Filter", points, "SunFilterGlass")
        self.assertEqual(self.area(*hidden)["area_deg2"], self.area()["area_deg2"])

    def test_no_number_when_nothing_can_be_measured(self):
        self.assertNotIn("area_deg2", self.area(panes=False))
        wrong = {**self.CONFIG, "see_through": {"deck_objects": ["Renamed deck"]}}
        self.assertNotIn("area_deg2", self.area(config=wrong))

    def test_extended_forward_up_head_catches_slit_invisible_from_seat(self):
        # A slit in the forward floor at y in [0.85, 1.05], z=-1 is shielded from the nominal eye
        # (0, 0, 0) and (+/-0.10, 0, 0) by a panel top at y=0.45, z=-0.40 (rays grazing the top hit
        # z=-1 at y=1.125, past the slit). Leaning forward and up to (0, 0.14, 0.08) steepens the
        # grazing ray so it hits z=-1 at y=0.838, exposing the slit into open air beneath the hull.
        floor_aft = quad("FloorAft", [(-3, -3, -1), (3, -3, -1), (3, 0.85, -1), (-3, 0.85, -1)])
        floor_fwd = quad("FloorFwd", [(-3, 1.05, -1), (3, 1.05, -1), (3, 3.0, -1), (-3, 3.0, -1)])
        firewall = quad("Firewall", [(-3, 2.1, -1), (3, 2.1, -1), (3, 2.1, -0.2), (-3, 2.1, -0.2)])
        panel = quad("Panel", [(-3, 0.45, -1), (3, 0.45, -1), (3, 0.45, -0.40), (-3, 0.45, -0.40)])
        glass = quad("HoodPane", [(-9, 2.1, -0.2), (9, 2.1, -0.2), (9, 2.1, 5), (-9, 2.1, 5)], "Glass")
        hull = quad("FuselageFront", [(-9, 4, -0.5), (9, 4, -0.5), (9, 4, 9), (-9, 4, 9)])
        solids = [floor_aft, floor_fwd, firewall, panel]
        cfg = {"pilot": {"eye_m": [0, 0, 0]}, "see_through": {"deck_objects": []}}
        res = measure([*solids, glass], [hull], solids,
                      cfg, TriangleBVH, step_deg=2.0, yaw_deg=10.0, pitch_deg=(-70.0, 0.0))
        self.assertEqual(res["baseline_area_deg2"], 0.0, res)
        self.assertEqual(res["area_deg2"], 0.0, "extended heads must remain report-only by default")
        self.assertGreater(res["extended_area_deg2"], 0.0, res)
        self.assertEqual(res["all_heads_area_deg2"], res["extended_area_deg2"])
        self.assertEqual(len(res["extended_views"]), len(EXTENDED_HEADS))
        # When require_extended_heads is enabled, area_deg2 reflects the extended heads too.
        cfg_req = {"pilot": {"eye_m": [0, 0, 0]},
                   "see_through": {"deck_objects": [], "require_extended_heads": True}}
        res_req = measure([*solids, glass], [hull], solids,
                          cfg_req, TriangleBVH, step_deg=2.0, yaw_deg=10.0, pitch_deg=(-70.0, 0.0))
        self.assertEqual(res_req["area_deg2"], res_req["extended_area_deg2"])
        self.assertGreater(res_req["area_deg2"], 0.0)

    def test_extended_head_offset_clamps_inside_low_canopy_roof(self):
        # Low canopy roof at z=0.05: requesting +0.08 m upward must clamp to z=0.03 (20 mm margin)
        # instead of poking outside the roof and reporting fake holes.
        floor = quad("Floor", [(-3, -3, -1), (3, -3, -1), (3, 3, -1), (-3, 3, -1)])
        wall_l = quad("WallL", [(-2, -3, -1), (-2, 3, -1), (-2, 3, 0.05), (-2, -3, 0.05)])
        wall_r = quad("WallR", [(2, -3, -1), (2, 3, -1), (2, 3, 0.05), (2, -3, 0.05)])
        roof = quad("HoodPane", [(-3, -3, 0.05), (3, -3, 0.05), (3, 3, 0.05), (-3, 3, 0.05)], "Glass")
        front = quad("ArmourPane", [(-3, 2, -1), (3, 2, -1), (3, 2, 0.05), (-3, 2, 0.05)], "Glass")
        hull = quad("FuselageFront", [(-9, 4, -9), (9, 4, -9), (9, 4, 9), (-9, 4, 9)])
        cfg = {"pilot": {"eye_m": [0, 0, 0]},
               "see_through": {"deck_objects": [], "extended_heads": [[0.0, 0.0, 0.08]]}}
        res = measure([floor, wall_l, wall_r, roof, front], [hull], [floor, wall_l, wall_r],
                      cfg, TriangleBVH, step_deg=5.0, yaw_deg=30.0, pitch_deg=(-60.0, 0.0))
        view = res["extended_views"][0]
        self.assertTrue(view["clamped"])
        self.assertAlmostEqual(view["head_m"][2], 0.03, places=3)
        self.assertEqual(view["area_deg2"], 0.0)


class SightViewTests(unittest.TestCase):
    CONFIG = {"pilot": {"eye_m": [0, 0, 0]}, "sight_view": {
        "body_objects": ["Pad"], "exterior_objects": ["Nose"], "view_limits": ["Nose", "Windscreen *"],
        "reference_ratio": 0.1, "reference_height": 0.5}}

    def view(self, *extra, exterior=()):
        parts = [quad("ReflectorPane", [(-.1, 1, 0), (.1, 1, 0), (.1, 1, .2), (-.1, 1, .2)], "Glass"),
                 quad("Pad", [(-.1, .9, -.1), (.1, .9, -.1), (.1, .9, 0), (-.1, .9, 0)]), *extra]
        return measure_sight(parts, list(exterior), self.CONFIG, TriangleBVH, step_deg=0.5)

    def test_clips_within_the_reference_are_accepted_and_tall_ones_are_not(self):
        clip = lambda top: quad("Clip", [(.08, .95, 0), (.1, .95, 0), (.1, .95, top), (.08, .95, top)])
        low, tall = self.view(clip(.08)), self.view(clip(.19))
        self.assertEqual((low["excess"], low["high"]), (0, 0))
        self.assertGreater(tall["high"], 0)
        self.assertGreater(tall["ratio"], low["ratio"])

    def test_view_limits_do_not_count_but_a_cap_on_the_cowling_does(self):
        nose = quad("Nose", [(-.5, 3, 0), (.5, 3, 0), (.5, 3, .2), (-.5, 3, .2)])
        cap = quad("Cap", [(-.1, 2, 0), (.1, 2, 0), (.1, 2, .2), (-.1, 2, .2)])
        self.assertEqual(self.view(exterior=[nose])["ratio"], 0)
        self.assertGreater(self.view(cap)["excess"], 0)

    def test_no_number_without_the_sight(self):
        self.assertNotIn("excess", measure_sight([], [], self.CONFIG, TriangleBVH))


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

    def test_inside_box_covers_a_part_seen_through_an_opening(self):
        walls = [box("Port", centre=(-1, 0, 0), size=(.1, 2, 2)), box("Starboard", centre=(1, 0, 0), size=(.1, 2, 2))]
        gauge = connected_islands(box("Gauge", size=(.1, .1, .1)))
        self.assertFalse(check_skin([gauge[0]], walls, gauge, {})["pass"])
        inside = {"skin": {"inside_boxes": [{"min_m": [-.5, -.5, -.5], "max_m": [.5, .5, .5]}]}}
        self.assertTrue(check_skin([gauge[0]], walls, gauge, inside)["pass"])

    def test_inside_box_must_stay_in_the_hull(self):
        walls = [box("Port", centre=(-1, 0, 0), size=(.1, 2, 2)), box("Starboard", centre=(1, 0, 0), size=(.1, 2, 2))]
        bulge = connected_islands(box("Bulge", centre=(1.3, 0, 0), size=(.1, .1, .1)))
        wide = {"skin": {"inside_boxes": [{"min_m": [-.5, -.5, -.5], "max_m": [1.5, .5, .5]}]}}
        failures = check_skin([bulge[0]], walls, bulge, wide)["failures"]
        self.assertEqual({"skin.inside_boxes", "Bulge"}, {f["part"].split("#")[0] for f in failures})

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

    def test_panel_angle_limit_can_follow_a_measured_panel(self):
        canopy, cockpit, config = pilot_fixture()
        frame = box("Bow", centre=(0, .5, .82), size=(1, .03, .03))
        islands = [*connected_islands(cockpit[0]), *connected_islands(cockpit[1]), *connected_islands(frame)]
        angle = check_pilot(cockpit, islands, canopy, config)["details"]["panel_face_angle_deg"]
        for limit, expected in ((angle - .5, False), (angle + .5, True)):
            report = check_pilot(cockpit, islands, canopy, {**config, "thresholds": {"panel_angle_deg": limit}})
            self.assertEqual(expected, report["pass"], report["failures"])

    def test_open_cockpit_skips_hood_enclosure_but_keeps_clearances(self):
        # Open-cockpit windscreen ahead of pilot (no enclosing hood volume around eye).
        windscreen = [quad("Canopy", [(-.25, .25, .15), (.25, .25, .15),
                                      (.25, .15, .45), (-.25, .15, .45)], "Glass")]
        _, cockpit, config = pilot_fixture()
        frame = box("Windscreen rail", centre=(0, .15, .45), size=(.5, .02, .02))
        islands = [*connected_islands(cockpit[0]), *connected_islands(cockpit[1]), *connected_islands(frame)]
        # Closed-cockpit default fails because eye is not enclosed by a hood.
        self.assertFalse(check_pilot(cockpit, islands, windscreen, config)["pass"])
        # Open-cockpit flag passes when head & eye clearances and panel/reflector geometry are healthy.
        open_cfg = {**config, "pilot": {**config["pilot"], "open_cockpit": True}}
        report = check_pilot(cockpit, islands, windscreen, open_cfg)
        self.assertTrue(report["pass"], report["failures"])
        self.assertTrue(report["details"]["open_cockpit"])
        # Head clearance (< 80 mm to windscreen/frame) still fails even for open cockpits.
        too_close = {**config, "pilot": {**config["pilot"], "open_cockpit": True, "eye_m": [0, .16, .31]}}
        self.assertFalse(check_pilot(cockpit, islands, windscreen, too_close)["pass"])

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


class HardenedWave0ChecksTests(unittest.TestCase):
    def test_sight_armour_clearance_catches_penetration_and_allows_dummy_stub(self):
        armour = box("ArmourPane", centre=(0, .50, .75), size=(.30, .04, .30), material="Glass")
        behind = quad("ReflectorPane", [(-.04, .40, .70), (.04, .40, .70),
                                        (.04, .42, .78), (-.04, .42, .78)], "Glass")
        penetrating = quad("ReflectorPane", [(-.04, .45, .70), (.04, .45, .70),
                                             (.04, .54, .80), (-.04, .54, .80)], "Glass")
        dummy_ok = quad("ReflectorPane", [(-.005, .49, .74), (.005, .49, .74),
                                          (.005, .49, .75), (-.005, .49, .75)], "Glass")
        dummy_bad = quad("ReflectorPane", [(-.005, .53, .74), (.005, .53, .74),
                                           (.005, .53, .75), (-.005, .53, .75)], "Glass")
        sight_bad = box("EZ 42 body", centre=(0, .50, .75), size=(.05, .04, .05), material="Dark")
        self.assertTrue(check_sight_armour_clearance([armour, behind], [armour, behind], {})["pass"])
        res_bad = check_sight_armour_clearance([armour, penetrating], [armour, penetrating], {})
        self.assertFalse(res_bad["pass"])
        self.assertGreater(res_bad["failures"][0]["measured_mm"], 55.0)
        self.assertTrue(check_sight_armour_clearance([armour, dummy_ok], [armour, dummy_ok], {})["pass"])
        self.assertFalse(check_sight_armour_clearance([armour, dummy_bad], [armour, dummy_bad], {})["pass"])
        self.assertFalse(check_sight_armour_clearance([armour, behind], [armour, behind, sight_bad], {})["pass"])

    def test_bridging_gusset_catches_unanchored_third_corner(self):
        rail = box("Upper rail", centre=(0, 0, .5), size=(1.0, .06, .04))
        side = box("Side frame", centre=(.40, 0, .25), size=(.04, .06, .5))
        exterior = [box("Skin", centre=(0, 0, -.02), size=(2, 2, .04))]
        # Gusset with top corners touching rail (z=0.48), third corner 60 mm inboard of side frame
        pts_bad = np.array([(.20, 0, .48), (.36, 0, .48), (.32, 0, .35)])
        gusset_bad = Mesh("Windscreen upper gusset", pts_bad, np.array([(0, 1, 2)]), ("Frame",))
        pts_good = np.array([(.20, 0, .48), (.38, 0, .48), (.38, 0, .35)])
        gusset_good = Mesh("Windscreen upper gusset", pts_good, np.array([(0, 1, 2)]), ("Frame",))
        self.assertFalse(check_floating([rail, side, gusset_bad], exterior, {})["pass"])
        self.assertTrue(check_floating([rail, side, gusset_good], exterior, {})["pass"])

    def test_skin_penetration_exceptions_capped_at_eight(self):
        hull = [box("Fuselage", size=(2, 2, 2))]
        ok_cfg = {"skin": {"penetration_exceptions": {f"Part{i}": "reason" for i in range(8)}}}
        bad_cfg = {"skin": {"penetration_exceptions": {f"Part{i}": "reason" for i in range(9)}}}
        self.assertTrue(check_skin([], hull, [], ok_cfg)["pass"])
        res_bad = check_skin([], hull, [], bad_cfg)
        self.assertFalse(res_bad["pass"])
        self.assertEqual(res_bad["failures"][0]["measured_count"], 9)

    def test_quarter_panes_required_when_present_in_raw_glb(self):
        canopy = [quad("Canopy", [(-1, 0, 0), (1, 0, 0), (1, 1, 0), (-1, 1, 0)])]
        hood = quad("HoodPane", [(-1, 0, .002), (1, 0, .002), (1, 1, .002), (-1, 1, .002)], "Glass")
        quarter = quad("QuarterPanes", [(-1, 0, .002), (1, 0, .002), (1, 1, .002), (-1, 1, .002)], "Glass")
        cfg_missing = {"glazing": {"objects": ["HoodPane"]}}
        cfg_present = {"glazing": {"objects": ["HoodPane", "QuarterPanes"]}}
        self.assertFalse(check_glazing([hood, quarter], canopy, cfg_missing, raw_cockpit=[hood, quarter])["pass"])
        self.assertTrue(check_glazing([hood, quarter], canopy, cfg_present, raw_cockpit=[hood, quarter])["pass"])

    def test_joined_glass_subparts_cannot_be_silently_skipped(self):
        # Regression: a raw HoodPane or QuarterPanes mesh joined from multiple authored parts
        # must fail glazing_fit if any authored sub-part is not matched by [glazing].objects,
        # even when the outer raw node name itself matches (e.g. "QuarterPanes" without "*").
        canopy = [quad("Canopy", [(-1, 0, 0), (1, 0, 0), (1, 1, 0), (-1, 1, 0)])]
        verts = np.array([
            (-1, 0, .002), (0, 0, .002), (0, 1, .002), (-1, 1, .002),
            (0, 0, .025), (1, 0, .025), (1, 1, .025), (0, 1, .025),
        ], dtype=float)
        tris = np.array([(0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7)], dtype=int)
        pids = np.array([1, 1, 1, 1, 2, 2, 2, 2], dtype=int)
        raw_quarter = Mesh("QuarterPanes", verts, tris, ("Glass",), np.zeros(4, dtype=int), vertex_part_ids=pids)
        raw_hood = Mesh("HoodPane", verts, tris, ("Glass",), np.zeros(4, dtype=int),
                        vertex_part_ids=np.array([3, 3, 3, 3, 4, 4, 4, 4], dtype=int))
        registry = {1: "QuarterPanes", 2: "QuarterPanes.001", 3: "HoodPane", 4: "HoodPaneR"}
        parts = authored_parts([raw_quarter, raw_hood], registry)

        # Without wildcards, raw node names match "QuarterPanes"/"HoodPane" but sub-parts .001 and HoodPaneR do not.
        cfg_exact = {"glazing": {"objects": ["QuarterPanes", "HoodPane"]}}
        rep_exact = check_glazing(parts, canopy, cfg_exact, raw_cockpit=[raw_quarter, raw_hood], part_registry=registry)
        self.assertFalse(rep_exact["pass"])
        skipped_names = {item["name"] for item in rep_exact["details"]["skipped_objects"]}
        self.assertEqual(skipped_names, {"QuarterPanes.001", "HoodPaneR"})
        # The skipped sub-parts are also measured so defects are immediately visible.
        for item in rep_exact["details"]["skipped_objects"]:
            self.assertAlmostEqual(item["max_mm"], 25.0, delta=0.5)

        # Distinct pre-join names inside HoodPane (e.g. Fw 190 "Blown hood glazing", Mosquito "Canopy glazing pane")
        # are also caught when only "HoodPane*" is configured.
        reg_named = {3: "Blown hood glazing", 4: "Windscreen glazing"}
        parts_named = authored_parts([raw_hood], reg_named)
        cfg_wild = {"glazing": {"objects": ["HoodPane*"]}}
        rep_named = check_glazing(parts_named, canopy, cfg_wild, raw_cockpit=[raw_hood], part_registry=reg_named)
        self.assertFalse(rep_named["pass"])
        self.assertEqual({i["name"] for i in rep_named["details"]["skipped_objects"]},
                         {"Blown hood glazing", "Windscreen glazing"})

        # Once all sub-parts are matched (and fit within threshold), glazing_fit passes with 0 skipped.
        good_verts = verts.copy()
        good_verts[4:, 2] = 0.002
        raw_good = Mesh("HoodPane", good_verts, tris, ("Glass",), np.zeros(4, dtype=int),
                        vertex_part_ids=np.array([3, 3, 3, 3, 4, 4, 4, 4], dtype=int))
        parts_good = authored_parts([raw_good], reg_named)
        cfg_ok = {"glazing": {"objects": ["HoodPane*", "Blown hood glazing*", "Windscreen glazing*"]}}
        rep_ok = check_glazing(parts_good, canopy, cfg_ok, raw_cockpit=[raw_good], part_registry=reg_named)
        self.assertTrue(rep_ok["pass"], rep_ok["failures"])
        self.assertEqual(rep_ok["details"]["skipped_objects"], [])

    def test_bezel_overlap_catches_intersecting_dials_and_skips_concentric(self):
        def ring(name, cx, cz, r):
            angles = np.linspace(0, 2 * np.pi, 16, endpoint=False)
            v_front = np.column_stack([cx + r * np.cos(angles), np.full(16, .50), cz + r * np.sin(angles)])
            v_back = np.column_stack([cx + r * np.cos(angles), np.full(16, .51), cz + r * np.sin(angles)])
            verts = np.vstack([v_front, v_back])
            tris = np.array([(i, (i + 1) % 16, 16 + i) for i in range(16)])
            return Mesh(name, verts, tris, ("Black",))

        b1 = ring("Airspeed bezel", -0.05, 0.40, 0.045)
        b2_overlap = ring("Horizon bezel", 0.03, 0.40, 0.045)  # 80 mm apart, sum 90 mm -> 10 mm overlap
        b2_clear = ring("Horizon bezel", 0.05, 0.40, 0.045)    # 100 mm apart -> clear
        b1_inner = ring("Airspeed colour bezel", -0.05, 0.40, 0.040)
        self.assertFalse(check_bezel_overlaps([b1, b2_overlap], {})["pass"])
        self.assertTrue(check_bezel_overlaps([b1, b2_clear, b1_inner], {})["pass"])

    def test_control_column_warning_and_strict_failure(self):
        canopy = [box("Canopy", centre=(0, .1, .42), size=(1.2, 1.4, .9), material="Glass")]
        tub = box("Cockpit tub", centre=(0, .1, .05), size=(.9, 1.0, .16), material="Frame")
        panel = quad("Panel", [(-.2, .1, .13), (.2, .1, .13), (.2, .1, .34), (-.2, .1, .34)], "CockpitCrackle")
        reflector = quad("ReflectorPane", [(-.05, .0, .27), (.05, .0, .27), (.05, .0, .35), (-.05, .0, .35)], "Glass")
        armour = quad("ArmourPane", [(-.1, .8, .25), (.1, .8, .25), (.1, .8, .40), (-.1, .8, .40)], "Glass")
        hood = quad("HoodPane", [(-.5, -.4, .87), (.5, -.4, .87), (.5, .4, .87), (-.5, .4, .87)], "Glass")
        frame = box("Frame rail", centre=(0, .1, .86), size=(1.2, .02, .02), material="Frame")
        cfg = {
            "aircraft": "test",
            "exterior": {"canopy_objects": ["Canopy"], "hull_objects": ["Canopy"]},
            "glazing": {"objects": ["HoodPane", "ArmourPane"]},
            "frames": {"materials": ["*Frame*"]},
            "floating": {"whitelist": {"ReflectorPane*": "carried by posts", "ArmourPane*": "in windscreen"}},
            "pilot": {
                "eye_m": [0, -.45, .31],
                "frame_materials": ["*Frame*"],
                "panel_materials": ["*Crackle*"],
                "reflector_objects": ["ReflectorPane"],
                "windscreen_bow_z_m": .4,
            },
        }
        cockpit = [tub, panel, reflector, armour, hood, frame]
        rep_warn = check_geometry([canopy[0]], cockpit, cfg)
        self.assertFalse(rep_warn["control_column_exported"])
        self.assertTrue(any("ControlColumn" in w for w in rep_warn["warnings"]))
        self.assertTrue(rep_warn["pass"])
        strict_cfg = {**cfg, "controls": {"require_control_column": True}}
        self.assertFalse(check_geometry([canopy[0]], cockpit, strict_cfg)["pass"])
        col = box("ControlColumn", centre=(0, -.1, .23), size=(.03, .03, .2))
        rep_ok = check_geometry([canopy[0]], [*cockpit, col], strict_cfg)
        self.assertTrue(rep_ok["control_column_exported"])
        self.assertTrue(rep_ok["pass"])


class BarEndTests(unittest.TestCase):
    """A bow 2 m wide and 1 m high (sides and top as one box frame), with a bar and two braces."""

    CONFIG = {"bar_ends": {"bars": ["Bar*"], "bow_brace": {
        "objects": ["Brace", "Brace.*"], "bow_objects": ["Bow"], "inset": [.2, .32], "drop": [.22, .36]}}}

    def bow(self):
        parts = [box("Bow", (-1, 0, .5), (.02, .02, 1)), box("Bow", (1, 0, .5), (.02, .02, 1)),
                 box("Bow", (0, 0, 1), (2, .02, .02))]
        offsets = np.cumsum([0] + [len(p.vertices) for p in parts[:-1]])
        return Mesh("Bow", np.concatenate([p.vertices for p in parts]),
                    np.concatenate([p.triangles + o for p, o in zip(parts, offsets)]), ("Frame",),
                    np.zeros(sum(len(p.triangles) for p in parts), dtype=int))

    @staticmethod
    def rod(name, start, end, r=.004):
        a, b = np.asarray(start, float), np.asarray(end, float)
        side = np.cross(b - a, (0, 1, 0))
        side *= r / np.linalg.norm(side)
        up = np.array((0, r, 0))
        mesh = box(name)
        mesh.vertices[:] = [p + s * side + u * up for u in (-1, 1) for p, s in ((a, -1), (a, 1), (b, 1), (b, -1))]
        return mesh

    def braces(self, low=.7):
        return [self.rod(n, (s * .25, 0, .995), (s * .995, 0, low)) for n, s in (("Brace", 1), ("Brace.001", -1))]

    def problems(self, *parts):
        return measure_bars([self.bow(), *parts], self.CONFIG, TriangleBVH)

    def test_bar_between_two_parts_and_braces_as_on_the_photo_pass(self):
        result = self.problems(self.rod("Bar", (-.995, 0, .3), (.995, 0, .3)), *self.braces())
        self.assertEqual(result["problems"], 0, result)

    def test_bar_that_stops_in_the_air_or_on_glass_has_a_free_end(self):
        bar = self.rod("Bar", (-.995, 0, .3), (.4, 0, .3))
        glass = quad("QuarterPanes", [(-1, .004, 0), (1, .004, 0), (1, .004, 1), (-1, .004, 1)], "Glass")
        bolt = box("Bar bolt", (.4, 0, .3), (.01, .01, .01))
        for extra in ((), (glass,), (bolt,)):
            result = self.problems(bar, *extra, *self.braces())
            self.assertEqual([round(f["end_m"][0], 1) for f in result["free_ends"]], [.4], result)

    def test_braces_that_are_missing_or_too_low_are_problems(self):
        bar = self.rod("Bar", (-.995, 0, .3), (.995, 0, .3))
        self.assertEqual(self.problems(bar)["problems"], 2)
        self.assertEqual(self.problems(bar, self.braces()[0])["problems"], 1)
        self.assertEqual(self.problems(bar, *self.braces(low=.4))["problems"], 2)

    def test_details_and_shadows_are_excluded_from_wildcard_bars(self):
        bar = self.rod("Inner Bow", (-.995, 0, .3), (.995, 0, .3))
        rivet = box("Inner Bow rivet", (0.2, 0, 0.5), (.006, .006, .006))
        shadow = box("Inner Bow shadow", (0.4, 0, 0.5), (.05, .05, .05))
        cfg = {
            "bar_ends": {"bars": ["Inner *"]},
            "floating": {"detail_objects": ["*rivet*"]},
        }
        result = measure_bars([self.bow(), bar, rivet, shadow], cfg, TriangleBVH)
        self.assertEqual(result["bars"], 1, result)
        self.assertEqual(result["problems"], 0, result)

    def test_shadow_proxies_never_count_as_bar_supports(self):
        # ShadowOnly tubes (e.g. "Canopy shadow *" split out of CabinShadowCanopy)
        # sit directly on top of bars and must not spoof a structural support.
        bar = self.rod("Inner Bar", (-.995, 0, .3), (.4, 0, .3))
        shadow_tube = self.rod("Canopy shadow 0_0", (-.995, 0, .3), (.4, 0, .3))
        cfg = {"bar_ends": {"bars": ["Inner *"]}}
        result = measure_bars([self.bow(), bar, shadow_tube], cfg, TriangleBVH)
        self.assertEqual(result["bars"], 1, result)
        self.assertEqual([round(f["end_m"][0], 1) for f in result["free_ends"]], [.4], result)


class LayoutTests(unittest.TestCase):
    """A panel 0.6 m wide that belongs 1.37 m ahead of the origin."""

    CONFIG = {"pilot": {"eye_m": [0.0, 0.74, 0.71]}, "layout": {"item": [
        {"name": "panel", "objects": ["Panel*"], "y_mid": [1.37, .02], "x_size": [.6, .01], "source": "photo"},
        {"name": "eye", "eye": True, "y_mid": [.74, .05]}]}}

    def test_parts_at_their_stations_pass(self):
        halves = [box("Panel", (-.15, 1.38, .3), (.3, .01, .4)), box("Panel.001", (.15, 1.38, .3), (.3, .01, .4))]
        result = measure_layout(halves, self.CONFIG)
        self.assertEqual((result["problems"], result["excess_mm"], result["values"]), (0, 0.0, 3), result)

    def test_a_panel_too_far_aft_is_reported_beyond_the_tolerance_only(self):
        result = measure_layout([box("Panel", (0, 1.0, .3), (.6, .01, .4))], self.CONFIG)
        self.assertEqual([(r["item"], r["key"], r["off_mm"]) for r in result["off"]], [("panel", "y_mid", 350.0)])

    def test_a_missing_part_and_a_wrong_eye_are_problems(self):
        config = {**self.CONFIG, "pilot": {"eye_m": [0.0, 0.46, 0.748]}}
        result = measure_layout([], config)
        self.assertEqual(result["problems"], 3, result)
        self.assertEqual(result["excess_mm"], 1230.0)

    def test_a_misspelled_key_is_an_error(self):
        for item in ({"name": "a", "objects": ["Panel"], "y_mean": [1, 0]}, {"name": "a", "y_mid": [1, 0]},
                     {"name": "a", "objects": ["Panel"]}):
            with self.assertRaises(ValueError):
                measure_layout([], {**self.CONFIG, "layout": {"item": [item]}})


class FleetConfigCoverageTests(unittest.TestCase):
    def test_all_shipped_cockpit_configs_cover_glazing_see_through_and_bar_ends(self):
        report = audit_configs()
        self.assertGreaterEqual(report["aircraft_count"], 47)
        self.assertEqual(report["errors"], [], "\n".join(report["errors"]))
        self.assertTrue(report["pass"])
        # At least the three Bf 109s must remain strictly gated on [bar_ends], and every type must define [layout].
        by_id = {entry["aircraft"]: entry for entry in report["entries"]}
        for bf109 in ("bf109-f2", "bf109-g6", "bf109-k4"):
            self.assertTrue(by_id[bf109]["bar_ends_gated"], bf109)
        for aircraft, entry in by_id.items():
            self.assertGreater(entry["layout_items"], 0, aircraft)

    def test_all_shipped_cockpit_configs_gate_layout_stations(self):
        repo_root = Path(__file__).resolve().parents[2]
        flyable = sorted(p.parent.name for p in (repo_root / "game/assets/aircraft").glob("*/aircraft.json"))
        config_paths = sorted((repo_root / "art/aircraft").glob("*/cockpit_geometry.toml"))
        configured = [p.parent.name for p in config_paths]
        self.assertGreaterEqual(len(flyable), 47)
        self.assertEqual(configured, flyable)

        missing = []
        for cfg_path in config_paths:
            cfg = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
            items = cfg.get("layout", {}).get("item", [])
            if not isinstance(items, list) or not items:
                missing.append(cfg_path.parent.name)
        self.assertEqual(missing, [], f"Aircraft missing [layout] [[layout.item]] entries: {missing}")

        report = audit_configs(repo_root)
        self.assertTrue(report["pass"], "\n".join(report["errors"]))
        by_id = {entry["aircraft"]: entry for entry in report["entries"]}
        self.assertEqual(sorted(by_id), flyable)
        for aircraft in flyable:
            self.assertGreater(by_id[aircraft]["layout_items"], 0, aircraft)

    def test_all_closed_cockpits_gate_extended_see_through_heads(self):
        repo_root = Path(__file__).resolve().parents[2]
        config_paths = sorted((repo_root / "art/aircraft").glob("*/cockpit_geometry.toml"))
        self.assertGreaterEqual(len(config_paths), 47)

        gated = set()
        ungated = set()
        for cfg_path in config_paths:
            aircraft = cfg_path.parent.name
            cfg = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
            if cfg.get("see_through", {}).get("require_extended_heads") is True:
                gated.add(aircraft)
            else:
                ungated.add(aircraft)

        self.assertEqual(
            ungated,
            set(OPEN_COCKPIT_SEE_THROUGH_EXEMPT),
            f"Only open-cockpit aircraft {sorted(OPEN_COCKPIT_SEE_THROUGH_EXEMPT)} may omit "
            f"[see_through].require_extended_heads = true; unexpected: {sorted(ungated)}",
        )
        self.assertEqual(len(gated), len(config_paths) - len(OPEN_COCKPIT_SEE_THROUGH_EXEMPT))

        report = audit_configs(repo_root)
        self.assertTrue(report["pass"], "\n".join(report["errors"]))
        by_id = {entry["aircraft"]: entry for entry in report["entries"]}
        for aircraft in gated:
            self.assertTrue(by_id[aircraft]["see_through_extended_gated"], aircraft)
        for aircraft in OPEN_COCKPIT_SEE_THROUGH_EXEMPT:
            self.assertFalse(by_id[aircraft]["see_through_extended_gated"], aircraft)

    def test_audit_configs_rejects_ungated_closed_cockpit(self):
        minimal_toml = (
            '[exterior]\ncanopy_objects = ["Canopy"]\n'
            '[glazing]\nobjects = ["ArmourPane*"]\n'
            '[frames]\nobjects = ["Inner *"]\n'
            '[pilot]\neye_m = [0.0, 0.0, 0.7]\nwindscreen_bow_z_m = 0.85\n'
            '[see_through]\ndeck_objects = ["Deck"]\n'
            '[bar_ends]\ngate = true\nbars = ["Inner *"]\n'
            '[[layout.item]]\nname = "pilot eye"\neye = true\ny_mid = [0.0, 0.05]\nsource = "synthetic"\n'
        )
        parts_json = json.dumps({"parts": {"1": "Deck", "2": "Inner Bow"}, "meshes": []})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for aircraft in ("demo-fighter", "po2"):
                cfg_dir = root / "art/aircraft" / aircraft
                cfg_dir.mkdir(parents=True)
                (cfg_dir / "cockpit_geometry.toml").write_text(minimal_toml, encoding="utf-8")
                model_dir = root / "game/assets/aircraft" / aircraft / "model"
                model_dir.mkdir(parents=True)
                (model_dir / f"{aircraft}_cockpit_parts.json").write_text(parts_json, encoding="utf-8")
            report = audit_configs(root)
            self.assertFalse(report["pass"])
            by_id = {entry["aircraft"]: entry for entry in report["entries"]}
            self.assertEqual(by_id["po2"]["errors"], [])
            self.assertTrue(
                any("require_extended_heads" in err for err in by_id["demo-fighter"]["errors"]),
                by_id["demo-fighter"]["errors"],
            )

    def test_audit_configs_rejects_missing_or_empty_layout(self):
        base_toml = (
            '[exterior]\ncanopy_objects = ["Canopy"]\n'
            '[glazing]\nobjects = ["ArmourPane*"]\n'
            '[frames]\nobjects = ["Inner *"]\n'
            '[pilot]\neye_m = [0.0, 0.0, 0.7]\nwindscreen_bow_z_m = 0.85\n'
            '[see_through]\ndeck_objects = ["Deck"]\nrequire_extended_heads = true\n'
            '[bar_ends]\ngate = true\nbars = ["Inner *"]\n'
        )
        valid_layout = (
            '[[layout.item]]\nname = "pilot eye"\neye = true\ny_mid = [0.0, 0.05]\nsource = "synthetic"\n'
            '[[layout.item]]\nname = "glare deck"\nobjects = ["Deck"]\ny_mid = [0.5, 0.03]\nsource = "synthetic"\n'
        )
        cases = {
            "missing-layout": base_toml,
            "empty-layout": base_toml + "[layout]\nitem = []\n",
            "valid-layout": base_toml + valid_layout,
        }
        parts_json = json.dumps({"parts": {"1": "Deck", "2": "Inner Bow"}, "meshes": []})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for aircraft, toml_text in cases.items():
                cfg_dir = root / "art/aircraft" / aircraft
                cfg_dir.mkdir(parents=True)
                (cfg_dir / "cockpit_geometry.toml").write_text(toml_text, encoding="utf-8")
                model_dir = root / "game/assets/aircraft" / aircraft / "model"
                model_dir.mkdir(parents=True)
                (model_dir / f"{aircraft}_cockpit_parts.json").write_text(parts_json, encoding="utf-8")
            report = audit_configs(root)
            self.assertFalse(report["pass"])
            by_id = {entry["aircraft"]: entry for entry in report["entries"]}
            self.assertEqual(by_id["valid-layout"]["errors"], [])
            self.assertEqual(by_id["valid-layout"]["layout_items"], 2)
            for bad_id in ("missing-layout", "empty-layout"):
                self.assertEqual(by_id[bad_id]["layout_items"], 0, bad_id)
                self.assertTrue(
                    any("[layout]" in err for err in by_id[bad_id]["errors"]),
                    by_id[bad_id]["errors"],
                )


if __name__ == "__main__":
    unittest.main()
