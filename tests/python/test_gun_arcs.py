"""Unit tests for tools/check_gun_arcs.py (spec 0119)."""

from __future__ import annotations

import json
import re
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import check_crew_stations as crew  # noqa: E402
import check_gun_arcs as guns  # noqa: E402

# Least number of free aims per mount, 2 % below the values of 2026-12-26: a cone must not close more.
# b25j waist and b26b top: values of 2026-12-27, when nacelles and wing moved to their real places (spec 0136); they block 45 % of the port waist arc.
FREE_AIMS = {
    "a20g": {"dorsal": 1180, "ventral": 97},
    "b17g": {"chin": 494, "cheek_l": 150, "cheek_r": 150, "top": 1223, "ball": 1313, "waist_l": 260, "waist_r": 263, "tail": 465, "radio": 219},
    "b24j": {"nose": 563, "top": 1205, "ball": 1320, "waist_l": 222, "waist_r": 223, "tail": 608},
    "b25j": {"top": 1238, "tail": 372, "waist_l": 110, "waist_r": 126, "nose": 216},
    "b26b": {"top": 1220, "tail": 353, "waist_l": 241, "waist_r": 242, "nose": 216},
    "bf110-g4": {"rear": 489},
    "d3a1": {"rear": 388},
    "g4m1": {"nose": 230, "dorsal": 415, "waist_left": 200, "waist_right": 200, "tail": 270},
    "halifax-b3": {"nose": 176, "dorsal": 1235, "tail": 793},
    "he111-h16": {"nose": 86, "dorsal": 414, "ventral": 257, "waist_l": 145, "waist_r": 145},
    "he177": {"nose": 105, "ventral_fwd": 54, "ventral_aft": 220, "dorsal_fwd": 1100, "dorsal_aft": 1110, "tail": 274},
    "il2m3": {"rear": 238},
    "il4": {"nose": 316, "dorsal": 564, "ventral": 172},
    "ju52-3m": {"dorsal": 1225},
    "ju87d": {"rear": 390},
    "ju88-a4": {"nose": 176, "dorsal_l": 196, "dorsal_r": 196, "ventral": 147},
    "lancaster-b1": {"nose": 823, "mid_upper": 1239, "tail": 793},
    "pe2": {"dorsal": 505, "ventral": 154, "beam_left": 255, "beam_right": 256},
    "po2": {"rear": 521},
    "sm79": {"dorsal": 287, "ventral": 167, "waist_l": 242, "waist_r": 242},
    "tu2": {"dorsal_fwd": 410, "dorsal_aft": 329, "ventral": 157},
    "wellington-bx": {"nose": 840, "tail": 754},
}


def mount(aircraft: str, name: str) -> dict:
    data = json.loads((guns.AIRCRAFT / aircraft / "gunners.json").read_text(encoding="utf-8"))
    return next(m for m in data["mounts"] if m["name"] == name)


class GunArcTests(unittest.TestCase):
    def test_a_wall_beside_the_gun_is_hit_until_a_cone_covers_it(self) -> None:
        wall = np.array([[[5.0, -50.0, -50.0], [5.0, 50.0, -50.0], [5.0, 0.0, 80.0]]])
        scene = crew.GlbScene(Path("synthetic.glb"), [{"name": "Wing"}], {0: np.eye(4)}, {}, {"Wing": [0]},
                              [crew.OpaqueMeshChunk(0, "Wing", "airframe", wall)])
        gun = {"name": "waist", "pivot": [0, 0, 0], "barrelLengthM": 0.5, "azimuth": [60, 120], "elevation": [0, 0]}
        self.assertEqual("Wing", guns.Airframe(scene, gun).hit(90.0, 0.0))
        self.assertIsNone(guns.Airframe(scene, gun).hit(-90.0, 0.0))
        self.assertTrue(guns.is_free(gun, 90.0, 0.0))
        gun["occlusion"] = [{"direction": [0, 1, 0], "halfAngle": 10}]
        self.assertFalse(guns.is_free(gun, 90.0, 0.0))

    def test_a_propeller_counts_as_its_whole_disc(self) -> None:
        # One blade pointing up, 10 m ahead of the gun; the hub is on the bore line.
        blade = np.array([[[-0.1, 0.0, -10.0], [0.1, 0.0, -10.0], [0.0, 2.0, -10.0]]])
        hub = np.array([[[-0.1, -0.1, -10.0], [0.1, -0.1, -10.0], [0.0, 0.1, -10.0]]])
        scene = crew.GlbScene(Path("synthetic.glb"), [{}, {}], {0: np.eye(4), 1: np.eye(4)}, {}, {},
                              [crew.OpaqueMeshChunk(0, "PropellerBladesL", "metal", blade),
                               crew.OpaqueMeshChunk(1, "PropellerHubL", "metal", hub)])
        gun = {"name": "top", "pivot": [0, 0, 0], "barrelLengthM": 0.5}
        self.assertEqual("PropellerBladesL", guns.Airframe(scene, gun).hit(0.0, -10.0))  # 1.8 m below the hub
        self.assertIsNone(guns.Airframe(scene, gun).hit(0.0, -14.0))  # 2.5 m below

    def test_each_barrel_of_a_twin_mount_counts(self) -> None:
        post = np.array([[[0.25, -5.0, -5.0], [0.35, -5.0, -5.0], [0.3, 5.0, -5.0]]])
        scene = crew.GlbScene(Path("synthetic.glb"), [{}], {0: np.eye(4)}, {}, {},
                              [crew.OpaqueMeshChunk(0, "Post", "metal", post)])
        gun = {"name": "top", "pivot": [0, 0, 0], "barrelLengthM": 0.5}
        self.assertIsNone(guns.Airframe(scene, gun).hit(0.0, 0.0))
        self.assertEqual("Post", guns.Airframe(scene, gun | {"barrelLateralOffsetsM": [-0.3, 0.3]}).hit(0.0, 0.0))

    def test_a_wire_is_ignored_and_a_mast_is_not(self) -> None:
        for width, hit in ((0.01, None), (0.05, "Mast")):
            w = width / 2.0
            mast = np.array([[[-w, -5.0, -5.0], [w, -5.0, -5.0], [w, 5.0, -5.0]],
                             [[-w, -5.0, -5.0], [w, 5.0, -5.0], [-w, 5.0, -5.0]]])
            scene = crew.GlbScene(Path("synthetic.glb"), [{}], {0: np.eye(4)}, {}, {},
                                  [crew.OpaqueMeshChunk(0, "Mast", "metal", mast)])
            with self.subTest(width=width):
                self.assertEqual(hit, guns.Airframe(scene, {"name": "a", "pivot": [0, 0, 0], "barrelLengthM": 0.5}).hit(0, 0))

    def test_only_a_fixed_gear_can_be_hit(self) -> None:
        wheel = np.array([[[-1.0, -1.0, -5.0], [1.0, -1.0, -5.0], [0.0, 1.0, -5.0]]])
        scene = crew.GlbScene(Path("synthetic.glb"), [{}], {0: np.eye(4)}, {}, {},
                              [crew.OpaqueMeshChunk(0, "GearWheelL", "rubber", wheel)])
        gun = {"name": "a", "pivot": [0, 0, 0], "barrelLengthM": 0.5}
        self.assertIsNone(guns.Airframe(scene, gun).hit(0.0, 0.0))
        self.assertEqual("GearWheelL", guns.Airframe(scene, gun, fixed_gear=True).hit(0.0, 0.0))

    def test_no_gun_of_the_fleet_hits_its_own_aircraft(self) -> None:
        with ProcessPoolExecutor(max_workers=6) as pool:
            rows = [r for rs in pool.map(guns.check, sorted(p.parent.name for p in guns.AIRCRAFT.glob("*/gunners.json")))
                    for r in rs]
        for aircraft, sid, free, hits in rows:
            with self.subTest(aircraft=aircraft, station=sid):
                self.assertEqual({}, dict(hits))
                self.assertGreaterEqual(free, FREE_AIMS[aircraft][sid])
                gun = mount(aircraft, sid)
                self.assertTrue(guns.is_free(gun, gun["startAzimuthDeg"], gun["startElevationDeg"]))

    def test_cones_leave_the_clear_aims_ahead_and_astern(self) -> None:
        # Where most attacks come from: a cone fitted only for area once closed these.
        for aircraft, sid, clear in (("b17g", "chin", [(0, 24), (0, 25.5), (10, 24)]), ("b24j", "top", [(180, 2), (175, 2)]),
                                     ("a20g", "dorsal", [(163, 5), (160, 6)]), ("bf110-g4", "rear", [(170, 3), (180, 9)]),
                                     ("wellington-bx", "tail", [(180, 0), (180, -30)]),
                                     ("b17g", "top", [(0, 5), (160, 5), (12, 3)]), ("b25j", "top", [(0, 5), (180, 5)]),
                                     ("b26b", "top", [(160, 3), (165, 30), (10, 6)]), ("ju87d", "rear", [(180, 18), (165, 0)]),
                                     ("halifax-b3", "dorsal", [(180, 5), (0, 40)]), ("lancaster-b1", "nose", [(0, 0), (0, -20)])):
            gun = mount(aircraft, sid)
            for az, el in clear:
                with self.subTest(aircraft=aircraft, station=sid, aim=(az, el)):
                    self.assertTrue(guns.is_free(gun, az, el))

    def test_b24_ball_fires_from_the_lowered_ball(self) -> None:
        exterior = crew.load_glb_scene(guns.AIRCRAFT / "b24j/model/b24j_lod0.glb")
        x, y, z = exterior.world_mats[exterior.first_node("BallTurretLift")][:3, 3]
        source = (REPO_ROOT / "game/scripts/AircraftVisual.CrewStations.cs").read_text(encoding="utf-8")
        drop = float(re.search(r"BallTurretDropM = ([0-9.]+)f", source).group(1))
        np.testing.assert_allclose([-z, x, -y + drop], mount("b24j", "ball")["pivot"], atol=0.01)

    def test_ju88_guns_fire_from_where_the_outside_model_shows_them(self) -> None:
        exterior = crew.load_glb_scene(guns.AIRCRAFT / "ju88-a4/model/ju88-a4_lod0.glb")
        for sid in ("nose", "dorsal_l", "dorsal_r", "ventral"):
            with self.subTest(station=sid):
                x, y, z = exterior.world_mats[exterior.first_node(f"ExteriorTurretYaw_{sid}")][:3, 3]
                np.testing.assert_allclose([-z, x, -y], mount("ju88-a4", sid)["pivot"], atol=0.05)


if __name__ == "__main__":
    unittest.main()
