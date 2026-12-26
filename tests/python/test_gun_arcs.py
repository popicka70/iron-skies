"""Unit tests for tools/check_gun_arcs.py (spec 0119)."""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import check_crew_stations as crew  # noqa: E402
import check_gun_arcs as guns  # noqa: E402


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

    def test_he111_waist_guns_spare_the_wing_and_keep_the_rest_of_the_arc(self) -> None:
        tested = {sid: (n, hits) for _, sid, n, hits in guns.check("he111-h16")}
        for sid, start in (("waist_l", -90.0), ("waist_r", 90.0)):
            with self.subTest(station=sid):
                free, hits = tested[sid]
                self.assertEqual({}, dict(hits))
                self.assertGreaterEqual(free, 145)  # of 225; 150 do not meet the airframe
                self.assertTrue(guns.is_free(mount("he111-h16", sid), start, 0.0))

    def test_limited_mounts_spare_their_own_aircraft(self) -> None:
        # Least number of free aims: what does not meet the airframe, less the edge of the cones.
        for aircraft, floors in (("b25j", {"waist_l": 155, "waist_r": 185}), ("b24j", {"ball": 1340, "top": 1215, "waist_l": 220, "waist_r": 220}),
                                 ("a20g", {"dorsal": 1190}), ("bf110-g4", {"rear": 490}), ("il2m3", {"rear": 240}),
                                 ("wellington-bx", {"tail": 760}), ("b17g", {"chin": 495})):
            tested = {sid: (n, hits) for _, sid, n, hits in guns.check(aircraft)}
            for sid, floor in floors.items():
                with self.subTest(aircraft=aircraft, station=sid):
                    self.assertEqual({}, dict(tested[sid][1]))
                    self.assertGreaterEqual(tested[sid][0], floor)
                    gun = mount(aircraft, sid)
                    self.assertTrue(guns.is_free(gun, gun["startAzimuthDeg"], gun["startElevationDeg"]))

    def test_cones_leave_the_clear_aims_ahead_and_astern(self) -> None:
        # Where most attacks come from: a cone fitted only for area once closed these.
        for aircraft, sid, clear in (("b17g", "chin", [(0, 24), (0, 25.5), (10, 24)]), ("b24j", "top", [(180, 2), (175, 2)]),
                                     ("a20g", "dorsal", [(163, 5), (160, 6)]), ("bf110-g4", "rear", [(170, 3), (180, 9)]),
                                     ("wellington-bx", "tail", [(180, 0), (180, -30)])):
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
