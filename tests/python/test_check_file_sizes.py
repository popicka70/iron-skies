"""Unit tests for tools/check_file_sizes.py."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import check_file_sizes as cfs  # noqa: E402


def _write_lines(path: Path, count: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(f"// line {i}" for i in range(count)) + "\n", encoding="utf-8")


class CheckFileSizesTests(unittest.TestCase):
    def test_pass_under_cap_and_excluded_blender_build_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_lines(root / "game" / "scripts" / "Small.cs", 1200)
            _write_lines(root / "tools" / "helper.py", 300)
            _write_lines(root / "tools" / "blender" / "build_spitfire.py", 2500)
            _write_lines(root / "tools" / "blender" / "cockpits" / "build_cockpit.py", 2800)
            baseline = root / "tools" / "file_size_baseline.json"
            cfs.save_baseline(baseline, {})

            violations, scanned = cfs.check_file_sizes(root, baseline)
            self.assertEqual(violations, [])
            self.assertEqual(scanned, 2)

    def test_fail_over_cap_when_not_baselined(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_lines(root / "src" / "Big.cs", 1201)
            baseline = root / "tools" / "file_size_baseline.json"
            cfs.save_baseline(baseline, {})

            violations, _ = cfs.check_file_sizes(root, baseline)
            self.assertEqual(len(violations), 1)
            self.assertEqual(violations[0].kind, "exceeds-cap")
            self.assertEqual(violations[0].path, "src/Big.cs")

    def test_ratchet_allows_exact_baseline_and_fails_on_plus_one_growth(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "game" / "scripts" / "Legacy.cs"
            _write_lines(target, 1500)
            baseline = root / "tools" / "file_size_baseline.json"
            cfs.save_baseline(baseline, {"game/scripts/Legacy.cs": 1500})

            violations, _ = cfs.check_file_sizes(root, baseline)
            self.assertEqual(violations, [])

            _write_lines(target, 1501)
            violations, _ = cfs.check_file_sizes(root, baseline)
            self.assertEqual(len(violations), 1)
            self.assertEqual(violations[0].kind, "ratchet-growth")

    def test_stale_baseline_fails_until_pruned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small = root / "game" / "scripts" / "Refactored.cs"
            shrunk = root / "tools" / "script.py"
            _write_lines(small, 900)
            _write_lines(shrunk, 1300)
            baseline = root / "tools" / "file_size_baseline.json"
            cfs.save_baseline(
                baseline,
                {
                    "game/scripts/Refactored.cs": 2400,
                    "tools/Deleted.cs": 1800,
                    "tools/script.py": 1400,
                },
            )

            violations, _ = cfs.check_file_sizes(root, baseline)
            kinds = {v.path: v.kind for v in violations}
            self.assertEqual(kinds["game/scripts/Refactored.cs"], "stale-baseline")
            self.assertEqual(kinds["tools/Deleted.cs"], "stale-baseline")
            self.assertNotIn("tools/script.py", kinds)

            pruned = cfs.prune_baseline(root, baseline)
            self.assertEqual(pruned, {"tools/script.py": 1300})
            saved = json.loads(baseline.read_text(encoding="utf-8"))
            self.assertEqual(saved["files"], {"tools/script.py": 1300})

            violations_after, _ = cfs.check_file_sizes(root, baseline)
            self.assertEqual(violations_after, [])

    def test_prune_never_raises_or_adds_entries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_lines(root / "tools" / "grew.py", 1500)
            _write_lines(root / "tools" / "new_big.py", 1400)
            baseline = root / "tools" / "file_size_baseline.json"
            cfs.save_baseline(baseline, {"tools/grew.py": 1350})

            pruned = cfs.prune_baseline(root, baseline)
            self.assertEqual(pruned, {"tools/grew.py": 1350})
            violations, _ = cfs.check_file_sizes(root, baseline)
            kinds = {v.path: v.kind for v in violations}
            self.assertEqual(kinds["tools/grew.py"], "ratchet-growth")
            self.assertEqual(kinds["tools/new_big.py"], "exceeds-cap")


if __name__ == "__main__":
    unittest.main()
