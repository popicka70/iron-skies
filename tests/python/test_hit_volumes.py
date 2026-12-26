"""The drawn wing, tailplane and fin of every aircraft lie inside its hit volumes (specs 0121 and 0122)."""

from __future__ import annotations

import json
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_hit_volumes as hit  # noqa: E402

COVERED = 0.95  # share of the skin of each panel
FULL = 0.40     # share of the boxes of a panel that is panel: a larger box is hit beside the aircraft


def measure(aircraft: str) -> tuple[str, dict[str, float], dict[str, float], list[str]]:
    folder = hit.AIRCRAFT / aircraft
    frame = hit.Airframe(aircraft, json.loads((folder / "aircraft.json").read_text()), hit.Skin(aircraft))
    boxes = hit.read_boxes(folder / "damage.json")
    full = {} if aircraft in hit.BIPLANE else {
        n: hit.fill(frame.s, m, boxes[n]) for n, m in frame.panels().items() if n.endswith(("L", "R"))}
    # A flap node that also holds skin of the tail swings it when the flaps go down (mosquito-fb6).
    tail = max((hi[0] for lo, hi in boxes["TailplaneR"]), default=-99.0) if not frame.tailless else -99.0
    strays = sorted({str(n) for n in frame.s.node[frame.x < tail] if "Flap" in str(n)})
    return aircraft, hit.coverage(frame, boxes), full, strays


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
            for aircraft, cover, full, strays in pool.map(measure, drawn):
                with self.subTest(aircraft=aircraft):
                    self.assertGreaterEqual(min(cover.values()), COVERED, cover)
                    self.assertEqual(strays, [])
                    if full:
                        self.assertGreaterEqual(min(full.values()), FULL, full)

    @staticmethod
    def is_pointer(aircraft: str) -> bool:
        with (hit.AIRCRAFT / aircraft / "model" / f"{aircraft}_lod0.glb").open("rb") as f:
            return f.read(4) != b"glTF"


if __name__ == "__main__":
    unittest.main()
