"""Unit tests for tools/check_station_arcs.py (spec 0119)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import check_crew_stations as crew  # noqa: E402
import check_station_arcs as arcs  # noqa: E402

MOUNT = {"name": "ventral", "azimuth": [170, 190], "elevation": [-20, -2]}


def scene(nodes: list[tuple[str, list[int], tuple[float, float, float]]],
          chunks: list[tuple[int, str, np.ndarray]]) -> crew.GlbScene:
    mats, parents = {}, {}
    for i, (_, children, pos) in enumerate(nodes):
        mats[i] = np.eye(4)
        mats[i][:3, 3] = pos
        parents.update({c: i for c in children})
    return crew.GlbScene(
        Path("synthetic.glb"), [{"name": n, "children": c} for n, c, _ in nodes], mats, parents,
        {n: [i] for i, (n, _, _) in enumerate(nodes)},
        [crew.OpaqueMeshChunk(i, nodes[i][0], mat, tris) for i, mat, tris in chunks])


def station() -> crew.GlbScene:
    return scene([("Station_ventral_Root", [1], (0, 0, 0)), ("TurretYaw_ventral", [2], (0, 0, 0)),
                  ("TurretPitch_ventral", [3], (0, 0, 0)), ("EyeTrack_ventral", [], (0, 0.1, 0.5))], [])


def wall(facing_eye: bool) -> np.ndarray:
    """A 10 m wall one metre behind the pivot; the gunner looks aft, along glTF +Z."""
    a, b, c = (-10.0, -10.0, 1.0), (10.0, -10.0, 1.0), (0.0, 20.0, 1.0)
    return np.array([[a, c, b] if facing_eye else [a, b, c]])


class StationArcTests(unittest.TestCase):
    def blocked(self, wall_node: int, material: str, facing_eye: bool = True, tail_leg_up: bool = False) -> int:
        exterior = scene([("Hull", [], (0, 0, 0)), ("ExteriorHideCap_ventral", [2], (0, 0, 0)),
                          ("Plug", [], (0, 0, 0)), ("GearTail", [], (0, 0, 0)),
                          ("GunnerHead_ventral", [5], (0, 0, 0)), ("GunnerHead_nose", [6], (0, 0, 0)),
                          ("SharedLiner", [], (0, 0, 0))], [(wall_node, material, wall(facing_eye))])
        tested, hits = arcs.blocked_aims(station(), exterior, MOUNT, tail_leg_up)
        self.assertEqual(tested, arcs.AZ_STEPS * arcs.EL_STEPS)
        return sum(hits.values())

    def test_exterior_bulkhead_blocks_the_whole_arc(self) -> None:
        self.assertEqual(self.blocked(0, "cabin_dark"), arcs.AZ_STEPS * arcs.EL_STEPS)

    def test_parts_under_the_hide_cap_do_not_block(self) -> None:
        self.assertEqual(self.blocked(2, "cabin_dark"), 0)

    def test_a_part_shared_by_two_gunners_does_not_block(self) -> None:
        self.assertEqual(self.blocked(6, "cabin_dark"), 0)

    def test_a_seat_that_turns_with_the_turret_blocks_the_raised_gun(self) -> None:
        # A plate 0.3 m behind the pivot, top edge below the resting eye: in view only when the gun rises.
        a, b, c = (-5.0, -5.0, 0.3), (5.0, -5.0, 0.3), (0.0, 0.0, 0.3)
        plate = np.array([[a, b, c]])
        nodes = [("Station_ventral_Root", [1], (0, 0, 0)), ("TurretYaw_ventral", [2, 4], (0, 0, 0)),
                 ("TurretPitch_ventral", [3, 5], (0, 0, 0)), ("EyeTrack_ventral", [], (0, 0.1, 0.5)),
                 ("Seat", [], (0, 0, 0)), ("SwingingSeat", [], (0, 0, 0))]
        mount = {"name": "ventral", "azimuth": [-90, 90], "elevation": [0, 60]}
        nothing = scene([("Hull", [], (0, 0, 0))], [])
        _, hits = arcs.blocked_aims(scene(nodes, [(4, "canvas", plate)]), nothing, mount)
        self.assertGreater(hits["Seat"], 0)
        self.assertEqual(hits["Seat"] % arcs.AZ_STEPS, 0)
        self.assertLess(hits["Seat"], arcs.AZ_STEPS * arcs.EL_STEPS)
        _, hits = arcs.blocked_aims(scene(nodes, [(5, "canvas", plate)]), nothing, mount)
        self.assertEqual(sum(hits.values()), 0)

    def test_only_front_faces_of_the_skin_block(self) -> None:
        self.assertEqual(self.blocked(0, "airframe", facing_eye=False), 0)
        self.assertGreater(self.blocked(0, "airframe", facing_eye=True), 0)

    def test_aims_in_an_occlusion_cone_are_skipped(self) -> None:
        cone = {"direction": [-1, 0, 0], "halfAngle": 90}
        self.assertEqual(arcs.arc_aims({**MOUNT, "occlusion": [cone]}), [])

    def test_a_retracted_tail_leg_does_not_block(self) -> None:
        self.assertGreater(self.blocked(3, "tyre"), 0)
        self.assertEqual(self.blocked(3, "tyre", tail_leg_up=True), 0)

    def test_only_a_retractable_tail_leg_vanishes(self) -> None:
        self.assertTrue(arcs.tail_leg_vanishes("tu2"))
        self.assertFalse(arcs.tail_leg_vanishes("ju87d"))
        self.assertFalse(arcs.tail_leg_vanishes("bf110-g4"))

    def test_vvs_ventral_gunners_see_out(self) -> None:
        for aircraft in ("pe2", "tu2", "il4"):
            with self.subTest(aircraft=aircraft):
                rows = {sid: (tested, hits) for _, sid, tested, hits in arcs.check(aircraft)}
                tested, hits = rows["ventral"]
                self.assertGreater(tested, 50)
                self.assertEqual(sum(hits.values()), 0, hits)

    def test_turret_collar_and_cabin_liner_are_out_of_the_view(self) -> None:
        for aircraft, stations in {"a20g": ("dorsal",), "b25j": ("top",), "b26b": ("top",),
                                   "ju88-a4": ("nose", "dorsal_l", "dorsal_r")}.items():
            rows = {sid: (tested, hits) for _, sid, tested, hits in arcs.check(aircraft)}
            for station in stations:
                with self.subTest(aircraft=aircraft, station=station):
                    tested, hits = rows[station]
                    self.assertLessEqual(sum(hits.values()) / tested, arcs.LIMITS[(aircraft, station)], hits)
                    self.assertFalse({"ExteriorMetalStrut", "ExteriorSkin", "CabinLiner"} & set(hits), hits)

    def test_kit_turrets_keep_seat_and_sill_out_of_the_view(self) -> None:
        for aircraft, stations in {"b17g": ("top", "tail"), "halifax-b3": ("dorsal", "tail"),
                                   "lancaster-b1": ("nose", "mid_upper", "tail"),
                                   "wellington-bx": ("nose", "tail")}.items():
            rows = {sid: hits for _, sid, _, hits in arcs.check(aircraft)}
            for station in stations:
                with self.subTest(aircraft=aircraft, station=station):
                    self.assertFalse([part for part in rows[station] if part.startswith(("Turret", "Details_"))])

    def test_ju87_static_gun_and_b24_deck_are_out_of_the_view(self) -> None:
        for aircraft, station in (("ju87d", "rear"), ("b24j", "nose"), ("b24j", "tail")):
            with self.subTest(aircraft=aircraft, station=station):
                tested, hits = {sid: (n, h) for _, sid, n, h in arcs.check(aircraft)}[station]
                self.assertLessEqual(sum(hits.values()) / tested, arcs.LIMITS[(aircraft, station)], hits)
                self.assertFalse({"RearGunStatic", "NoseTurretDeck"} & set(hits), hits)

    def test_vvs_dorsal_stations_see_past_the_outside_gun_and_the_rail(self) -> None:
        for aircraft, station in (("tu2", "dorsal_fwd"), ("tu2", "dorsal_aft"), ("pe2", "dorsal"), ("il4", "dorsal")):
            with self.subTest(aircraft=aircraft, station=station):
                tested, hits = {sid: (n, h) for _, sid, n, h in arcs.check(aircraft)}[station]
                self.assertLessEqual(sum(hits.values()) / tested, arcs.LIMITS[(aircraft, station)], hits)
                self.assertNotIn("ArmamentDetails", hits)


if __name__ == "__main__":
    unittest.main()
