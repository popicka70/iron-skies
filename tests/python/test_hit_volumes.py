"""The drawn wing, tailplane and fin of every aircraft lie inside its hit volumes (specs 0121 and 0122)."""

from __future__ import annotations

import json
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import numpy as np  # noqa: E402

import aerial_wires  # noqa: E402
import build_hit_volumes as hit  # noqa: E402

COVERED = 0.95  # share of the skin of each panel
FULL = 0.40     # share of the boxes of a panel that is panel: a larger box is hit beside the aircraft


def measure(aircraft: str) -> tuple[str, dict[str, float], dict[str, float], list[str], tuple]:
    folder = hit.AIRCRAFT / aircraft
    frame = hit.Airframe(aircraft, json.loads((folder / "aircraft.json").read_text()), hit.Skin(aircraft))
    boxes = hit.read_boxes(folder / "damage.json")
    full = {} if aircraft in hit.BIPLANE else {
        n: hit.fill(frame.s, m, boxes[n]) for n, m in frame.panels().items() if n.endswith(("L", "R"))}
    # A flap node that also holds skin of the tail swings it when the flaps go down (mosquito-fb6).
    tail = max((hi[0] for lo, hi in boxes["TailplaneR"]), default=-99.0) if not frame.tailless else -99.0
    strays = sorted({str(n) for n in frame.s.node[frame.x < tail] if "Flap" in str(n)})
    rear = max(hi[0] for _, hi in boxes["FuselageRear"])
    drawn = [np.round(w["path"], 2).tolist() for w in aerial_wires.find(frame.s.t, frame.s.names, rear)]
    written = [np.round(w["path"], 2).tolist() for w in json.loads((folder / "damage.json").read_text()).get("wires", [])]
    return aircraft, hit.coverage(frame, boxes), full, strays, ([len(w) for w in drawn], [len(w) for w in written],
        max((np.abs(np.subtract(a, b)).max() for a, b in zip(drawn, written) if len(a) == len(b)), default=0.0))


class HitVolumeTests(unittest.TestCase):
    def test_every_aircraft_has_measured_volumes_on_its_skin(self) -> None:
        ids = sorted(p.parent.name for p in hit.AIRCRAFT.glob("*/aircraft.json"))
        self.assertGreaterEqual(len(ids), 47)
        for a in ids:
            self.assertTrue((hit.AIRCRAFT / a / "damage.json").is_file(), f"{a}: run tools/build_hit_volumes.py --write --aircraft {a}")
        drawn = [a for a in ids if not self.is_pointer(a)]
        if not drawn:
            self.skipTest("the models are Git LFS pointers")
        with ProcessPoolExecutor(6) as pool:
            for aircraft, cover, full, strays, (drawn_wires, written_wires, off) in pool.map(measure, drawn):
                with self.subTest(aircraft=aircraft):
                    self.assertGreaterEqual(min(cover.values()), COVERED, cover)
                    self.assertEqual(strays, [])
                    self.assertEqual(drawn_wires, written_wires, "aerial wires: run build_hit_volumes.py --write")
                    self.assertLess(off, 0.03)
                    if full:
                        self.assertGreaterEqual(min(full.values()), FULL, full)

    def test_the_cockpit_volume_is_where_the_pilot_sits(self) -> None:
        # The eye point of the P-51D moved by 28 cm and its volume stayed behind (spec 0139): nothing compared the two.
        for path in sorted(hit.AIRCRAFT.glob("*/damage.json")):
            with self.subTest(aircraft=path.parent.name):
                lo, hi = hit.read_boxes(path)["Cockpit"][0]
                look = hit.eye(path.parent.name)
                np.testing.assert_allclose([hi[0] - look[0], lo[2] - look[2]], [0.90, -0.13], atol=0.03,
                                           err_msg="run tools/build_hit_volumes.py --write")

    def test_an_upright_wire_runs_up_whatever_its_rounding_noise(self) -> None:
        ring = np.array([[.004, 0, 0], [0, .004, 0], [-.004, 0, 0], [0, -.004, 0]])
        for lean in (-1e-9, 0.0, 1e-9):
            rod = np.concatenate([ring + (0, 0, -1.6), ring + (lean, 0, -2.5)])
            path = aerial_wires.path_of(rod, aerial_wires.MIN_LEAD_IN)
            self.assertAlmostEqual(path[0][2], -1.6, 3)
            self.assertAlmostEqual(path[-1][2], -2.5, 3)

    def test_only_a_wire_to_the_fin_its_lead_in_and_its_mast_are_found(self) -> None:
        def rod(a: tuple, b: tuple, r: float) -> np.ndarray:
            a, b = np.array(a, float), np.array(b, float)
            u = np.cross(b - a, (0, 1, 0) if abs((b - a)[1]) < 1 else (1, 0, 0))
            u = u / np.linalg.norm(u) * r
            v = np.cross(b - a, u) / np.linalg.norm(b - a)
            ring = [u, -u / 2 + v, -u / 2 - v]
            return np.array([t for i in range(3) for j in [(i + 1) % 3]
                             for t in ((a + ring[i], a + ring[j], b + ring[i]), (b + ring[i], a + ring[j], b + ring[j]))])

        mast = rod((-.2, 0, -.4), (0, 0, -1), .02)
        body = np.array([[(3, 0, 0), (-6, 0, 0), (-6, 0, -.1)]], float)
        pieces = {"wire": rod((0, 0, -1), (-5, 0, -2), .004), "lead": rod((-1, 0, -1.2), (-1.05, 0, -.4), .004),
                  "strut": rod((0, .5, -1), (-5, .5, -2), .03), "rail": rod((0, 0, .8), (-5, 0, .8), .004), "mast": mast, "body": body}
        names = np.concatenate([[n] * len(t) for n, t in pieces.items()])
        found = aerial_wires.find(np.concatenate(list(pieces.values())), names, -1.0)
        self.assertEqual(len(found), 3)
        np.testing.assert_allclose(found[2]["end"], (-.2, 0, -.4), atol=.02)
        for wire in found[:2]:
            np.testing.assert_allclose(wire["end"], (-5, 0, -2), atol=.01)

    @staticmethod
    def is_pointer(aircraft: str) -> bool:
        with (hit.AIRCRAFT / aircraft / "model" / f"{aircraft}_lod0.glb").open("rb") as f:
            return f.read(4) != b"glTF"


if __name__ == "__main__":
    unittest.main()
