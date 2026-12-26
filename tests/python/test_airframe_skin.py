"""Holes and inside-out skin on the aircraft that tools/check_airframe_skin.py holds to a limit (spec 0119)."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class AirframeSkinTests(unittest.TestCase):
    def test_reviewed_aircraft_have_closed_outward_skin(self) -> None:
        result = subprocess.run([sys.executable, str(ROOT / "tools" / "check_airframe_skin.py")],
                                capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
