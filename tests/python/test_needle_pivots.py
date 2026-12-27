"""A gauge needle turns about its own node, so that point must lie on the needle (found on the P-51D, spec 0140)."""

import json
import struct
import unittest
from pathlib import Path

import numpy as np

AIRCRAFT = Path(__file__).resolve().parents[2] / "game/assets/aircraft"
SLACK_M = 0.012  # some needles start beyond the hub cap


def needles(path: Path):
    """Name and mesh bounds, in the frame of the node, of every ``Needle*`` of a cockpit file."""
    raw = path.read_bytes()
    gltf = json.loads(raw[20:20 + struct.unpack("<I", raw[12:16])[0]])
    for node in gltf["nodes"]:
        if node.get("name", "").startswith("Needle") and "mesh" in node:
            box = [gltf["accessors"][p["attributes"]["POSITION"]] for p in gltf["meshes"][node["mesh"]]["primitives"]]
            yield node["name"], np.min([b["min"] for b in box], axis=0), np.max([b["max"] for b in box], axis=0)


class NeedlePivotTests(unittest.TestCase):
    def test_every_needle_turns_about_its_own_hub(self):
        off, seen = [], 0
        for path in sorted(AIRCRAFT.glob("*/model/*_cockpit.glb")):
            for name, low, high in needles(path):
                seen += 1
                gap = float(np.linalg.norm(np.maximum(0.0, np.maximum(low, -high))))
                if gap > SLACK_M:
                    off.append(f"{path.parts[-3]} {name}: {gap * 1000:.0f} mm")
        self.assertGreater(seen, 100, "no cockpit files (git lfs pull?)")
        self.assertEqual(off, [])


if __name__ == "__main__":
    unittest.main()
