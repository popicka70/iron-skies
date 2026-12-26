"""Holes and inside-out skin on the aircraft that tools/check_airframe_skin.py holds to a limit (spec 0119)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_airframe_skin  # noqa: E402
import check_cockpit_parts  # noqa: E402


class AirframeSkinTests(unittest.TestCase):
    def test_reviewed_aircraft_have_closed_outward_skin(self) -> None:
        result = subprocess.run([sys.executable, str(ROOT / "tools" / "check_airframe_skin.py")],
                                capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_file_that_is_not_a_glb_is_named(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glb = Path(tmp) / "a.glb"
            glb.write_text("version https://git-lfs.github.com/spec/v1\noid sha256:0\nsize 9\n")
            for read in (check_airframe_skin.load, check_cockpit_parts.geometry_hash):
                with self.assertRaisesRegex(ValueError, "git lfs pull"):
                    read(glb)


if __name__ == "__main__":
    unittest.main()
