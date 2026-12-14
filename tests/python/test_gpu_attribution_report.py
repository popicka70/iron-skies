"""Unit tests for the GPU attribution report (spec 0038 lane L3).

Run: python3 -m unittest tests/python/test_gpu_attribution_report.py
Synthetic traces and a synthetic --gpu-profile log only; no game run.
"""

from __future__ import annotations

import io
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests" / "python"))

import gpu_attribution_report as gar  # noqa: E402
from test_pacing_report import write_trace  # noqa: E402


def frames(gpu_ms: float, n: int = 11, draws: int = 1200) -> list[dict]:
    return [{"frame_ms": gpu_ms + 0.5, "ticks": 4, "gpu_ms": gpu_ms + (i % 3) * 0.01, "draw_calls": draws}
            for i in range(n)]


PROFILE = """\
GPU PROFILE (total 3.0ms):
\t-Render Depth Pre-Pass: 3.0ms
[spawn] handoff=1000.0 ms
GPU PROFILE (total 10.0ms):
\t-Render Depth Pre-Pass: 4.0ms
\t-Process SSAO: 2.0ms
GPU PROFILE (total 12.0ms):
\t-Render Depth Pre-Pass: 6.0ms
\t-Process SSAO: 2.0ms
\t-Glow: 1.0ms
"""


class NameTests(unittest.TestCase):
    def test_parse_name(self) -> None:
        info = gar.parse_name("spit-side-london-storm.ultra.vsync-off.cloud-high")
        self.assertEqual((info["scenario"], info["quality"], info["variant"], info["res"]),
                         ("storm", "ultra", "cloud-high", None))
        info = gar.parse_name("spit-side-london-clear.ultra.vsync-off.p-no-ssao")
        self.assertEqual(info["variant"], "p-no-ssao")
        info = gar.parse_name("spit-side-london-clear.high.vsync-off.base.1600x900")
        self.assertEqual((info["variant"], info["res"]), ("base", "1600x900"))
        info = gar.parse_name("spit-side-london-clear.ultra.vsync-off.base-r2")
        self.assertEqual((info["variant"], info["rep"]), ("base", "2"))
        info = gar.parse_name("spit-side-london-clear.ultra.vsync-off.cloud-checker-2")
        self.assertEqual((info["variant"], info["rep"]), ("cloud-checker-2", None))
        self.assertIsNone(gar.parse_name("report"))


class TableTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_ablation_table_deltas_and_repeats(self) -> None:
        write_trace(self.dir / "spit-side-london-clear.ultra.vsync-off.base.csv", frames(16.0))
        write_trace(self.dir / "spit-side-london-clear.ultra.vsync-off.no-ssao.csv", frames(14.5))
        write_trace(self.dir / "spit-side-london-clear.ultra.vsync-off.no-ssao-r2.csv", frames(14.5))
        write_trace(self.dir / "spit-side-london-storm.ultra.vsync-off.base.csv", frames(23.0))
        # a different resolution tag must not leak into the untagged table
        write_trace(self.dir / "spit-side-london-clear.ultra.vsync-off.base.1600x900.csv", frames(5.0))
        runs = gar.load_runs(self.dir, None)
        self.assertEqual(set(runs), {("ultra", "clear"), ("ultra", "storm")})
        self.assertEqual(len(runs[("ultra", "clear")]["no-ssao"]), 2, "-r2 is a repeat of the same variant")
        table = gar.ablation_table(runs)
        self.assertIn("| `base` | 16.01 | 23.01 |", table)
        self.assertRegex(table, r"\| `no-ssao` \| 14\.51 \(-1\.50\) x2 \| - \|")
        tagged = gar.load_runs(self.dir, "1600x900")
        self.assertAlmostEqual(gar.mean_of(tagged[("ultra", "clear")]["base"], "gpu"), 5.01, places=2)

    def test_profile_table_skips_warmup_and_pre_handoff(self) -> None:
        (self.dir / "spit-side-london-clear.ultra.vsync-off.p-base.log").write_text(PROFILE, encoding="utf-8")
        profiles = gar.load_profiles(self.dir, None, skip=0)
        mean = profiles[("ultra", "clear", "base")]
        self.assertAlmostEqual(mean["Render Depth Pre-Pass"], 5.0)  # the pre-handoff block is ignored
        self.assertAlmostEqual(mean["Glow"], 0.5)                   # absent from one block: averaged in
        self.assertAlmostEqual(mean["(total reported)"], 11.0)
        skipped = gar.load_profiles(self.dir, None, skip=1)
        self.assertAlmostEqual(skipped[("ultra", "clear", "base")]["Render Depth Pre-Pass"], 6.0)
        table = gar.profile_table(profiles)
        self.assertIn("| Process SSAO | 2.00 |", table)
        (self.dir / "spit-side-london-clear.ultra.vsync-off.p-no-ssao.log").write_text(
            PROFILE.replace("\t-Process SSAO: 2.0ms\n", ""), encoding="utf-8")
        two = gar.profile_table(gar.load_profiles(self.dir, None, skip=0))
        self.assertIn("| pass | ultra clear | ultra clear no-ssao |", two)
        self.assertIn("| Process SSAO | 2.00 | 0.00 |", two.replace("| - |", "| 0.00 |"))

    def test_main_prints_both_tables(self) -> None:
        write_trace(self.dir / "spit-side-london-clear.high.vsync-off.base.csv", frames(7.0))
        (self.dir / "spit-side-london-clear.high.vsync-off.p-base.log").write_text(PROFILE, encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            rc = gar.main([str(self.dir), "--skip", "0"])
        self.assertEqual(rc, 0)
        self.assertRegex(out.getvalue(), re.compile(r"variant .*high clear.*\n.*\n\| `base`", re.S))
        self.assertIn("(total reported)", out.getvalue())


class FrameTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def write_frames(self, name: str, offset: int) -> Path:
        from PIL import Image
        import numpy as np
        d = self.dir / name
        d.mkdir()
        base = (np.arange(64 * 48 * 3, dtype=np.uint32) % 200 + 20).astype(np.uint8).reshape(48, 64, 3)
        for i in range(3):
            frame = base.copy()
            if offset:
                frame[0:8, 0:8] += offset
            Image.fromarray(frame).save(d / f"f{i + 1:04d}.png")
        return d

    def test_identical_and_changed_frames(self) -> None:
        a = self.write_frames("a", 0)
        same = self.write_frames("same", 0)
        diff = self.write_frames("diff", 4)
        self.assertEqual(gar.compare(a, same)["luma_psnr_min"], float("inf"))
        res = gar.compare(a, diff)
        self.assertEqual(res["frames"], 3)
        self.assertEqual(res["max_abs_diff"], 4.0)
        # 64 of 3072 pixels differ by 4: mse = 16 * 64 / 3072 = 1/3 -> about 52.9 dB
        self.assertAlmostEqual(res["luma_psnr_min"], 10 * __import__("math").log10(255 * 255 * 3), places=1)

    def test_roi_restricts_the_comparison(self) -> None:
        a = self.write_frames("a", 0)
        diff = self.write_frames("diff", 4)
        # the changed 8x8 block is at the top-left: a region elsewhere is identical
        self.assertEqual(gar.compare(a, diff, (16, 16, 32, 24))["luma_psnr_min"], float("inf"))
        self.assertLess(gar.compare(a, diff, (0, 0, 16, 16))["luma_psnr_min"], 45.0)

    def test_sheet_is_at_most_1200_px_wide(self) -> None:
        a = self.write_frames("a", 0)
        b = self.write_frames("b", 4)
        out = self.dir / "sheet.png"
        width, height = gar.sheet(out, "f0001.png", (0, 0, 64, 48), [("a", a), ("b", b), ("c", a)])
        self.assertLessEqual(width, 1200)
        self.assertTrue(out.exists())
        with redirect_stdout(io.StringIO()):
            rc = gar.main(["sheet", str(out), "--frame", "f0002.png", "--crop", "0,0,32,24",
                           "--label", f"a={a}", "--label", f"b={b}"])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
