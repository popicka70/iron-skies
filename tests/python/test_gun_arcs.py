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
        self.assertEqual("Wing", guns.own_part_hit(scene, gun, 90.0, 0.0))
        self.assertIsNone(guns.own_part_hit(scene, gun, -90.0, 0.0))
        self.assertTrue(guns.is_free(gun, 90.0, 0.0))
        gun["occlusion"] = [{"direction": [0, 1, 0], "halfAngle": 10}]
        self.assertFalse(guns.is_free(gun, 90.0, 0.0))

    def test_he111_waist_guns_spare_the_wing_and_keep_the_rest_of_the_arc(self) -> None:
        tested = {sid: (n, hits) for _, sid, n, hits in guns.check("he111-h16")}
        for sid, start in (("waist_l", -90.0), ("waist_r", 90.0)):
            with self.subTest(station=sid):
                free, hits = tested[sid]
                self.assertEqual({}, dict(hits))
                self.assertGreaterEqual(free, 145)  # of 225; 150 do not meet the airframe
                self.assertTrue(guns.is_free(mount("he111-h16", sid), start, 0.0))

    def test_b25_waist_and_b24_ball_spare_their_own_aircraft(self) -> None:
        # Least number of free aims: what does not meet the airframe, less the edge of the cones.
        for aircraft, floors in (("b25j", {"waist_l": 155, "waist_r": 185}), ("b24j", {"ball": 1340})):
            tested = {sid: (n, hits) for _, sid, n, hits in guns.check(aircraft)}
            for sid, floor in floors.items():
                with self.subTest(aircraft=aircraft, station=sid):
                    self.assertEqual({}, dict(tested[sid][1]))
                    self.assertGreaterEqual(tested[sid][0], floor)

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
