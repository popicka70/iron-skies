"""The hero pilot eye datum has one source of truth: SpitfireCockpitMotionModel.GetHeroPilotEyeDatum.

The Python mirrors (windscreen measurement, card audit, geometry-gate configs) must not drift
from it, otherwise the gates measure an eye the player never uses. No Blender required.
"""

from pathlib import Path
import re
import sys
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "blender"))

import cockpit_card_audit  # noqa: E402
import measure_windscreen_geometry  # noqa: E402

SOURCE = ROOT / "game" / "scripts" / "SpitfireCockpitMotionModel.cs"
FLOAT = r"(-?\d+(?:\.\d+)?)f"
ROW = re.compile(rf'"([a-z0-9-]+)"\s*=>\s*\(\s*{FLOAT},\s*{FLOAT},\s*{FLOAT}\s*\)')
DEFAULT = re.compile(rf"_\s*=>\s*\(\s*{FLOAT},\s*{FLOAT},\s*{FLOAT}\s*\)")


def csharp_eye_table() -> tuple[dict[str, tuple[float, float, float]], tuple[float, float, float]]:
    text = SOURCE.read_text(encoding="utf-8")
    start = text.index("GetHeroPilotEyeDatum(string? aircraftId) =>")
    body = text[start:text.index("};", start)]
    rows = {m.group(1): tuple(float(v) for v in m.group(2, 3, 4)) for m in ROW.finditer(body)}
    default = DEFAULT.search(body)
    if default is None:
        raise AssertionError("GetHeroPilotEyeDatum has no default arm")
    return rows, tuple(float(v) for v in default.groups())


class HeroEyeDatumTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rows, cls.default = csharp_eye_table()

    def eye(self, aircraft: str) -> tuple[float, float, float]:
        return self.rows.get(aircraft, self.default)

    def test_parser_reads_the_whole_table(self) -> None:
        self.assertGreaterEqual(len(self.rows), 22)
        self.assertEqual(self.default, (0.0, 0.72, 0.05))
        self.assertEqual(self.rows["fw190-a8"], (0.0, 0.762, 0.05))
        self.assertEqual(self.rows["fw190-d9"], (0.0, 0.783, 0.2))

    def test_windscreen_measurement_uses_the_runtime_eye(self) -> None:
        self.assertEqual(len(measure_windscreen_geometry.ALL_EYES), 29)
        for aircraft, eye in measure_windscreen_geometry.ALL_EYES.items():
            with self.subTest(aircraft=aircraft):
                self.assertEqual(eye, self.eye(aircraft))

    def test_card_audit_uses_the_runtime_eye(self) -> None:
        self.assertEqual(cockpit_card_audit.DEFAULT_EYE_GODOT, self.default)
        for aircraft, eye in cockpit_card_audit.PILOT_EYE_GODOT.items():
            with self.subTest(aircraft=aircraft):
                self.assertEqual(eye, self.eye(aircraft))
        for aircraft, eye in self.rows.items():
            with self.subTest(aircraft=aircraft):
                self.assertEqual(cockpit_card_audit.PILOT_EYE_GODOT.get(aircraft), eye,
                                 "every explicit runtime row needs a card-audit row")

    def test_geometry_gate_configs_use_the_runtime_eye(self) -> None:
        configs = sorted((ROOT / "art" / "aircraft").glob("*/cockpit_geometry.toml"))
        self.assertGreater(len(configs), 20)
        for path in configs:
            config = tomllib.loads(path.read_text(encoding="utf-8"))
            eye_m = config.get("pilot", {}).get("eye_m")
            if eye_m is None:
                continue
            x, y, z = self.eye(config["aircraft"])
            with self.subTest(aircraft=config["aircraft"]):
                # Blender space is (x, -z, y) of the Godot datum.
                for got, want in zip(eye_m, (x, -z, y)):
                    self.assertAlmostEqual(got, want, places=9)


if __name__ == "__main__":
    unittest.main()
