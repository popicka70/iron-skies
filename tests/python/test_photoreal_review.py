"""Tests of the photograph comparison (spec 0074): view data, numbers, sheet and blind vote.

Run: python3 -m unittest tests/python/test_photoreal_review.py
Small synthetic pictures only; no game run and no network.
"""

from __future__ import annotations

import contextlib
import io
import json
import random
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_licenses  # noqa: E402
import photoreal_review as review  # noqa: E402

CATALOG = ROOT / "game/assets/weather/catalog/cloud-types.json"


def save(path: Path, value: int, size: tuple[int, int] = (64, 36)) -> None:
    Image.new("RGB", size, (value, value, value)).save(path)


class ViewDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.views = review.load_views()

    def test_two_sets_of_twelve_with_unique_ids(self) -> None:
        self.assertEqual(24, len({v["id"] for v in self.views}))
        self.assertEqual(12, len(review.load_views("L")))
        self.assertEqual(12, len(review.load_views("W")))

    def test_every_view_is_complete_and_in_range(self) -> None:
        for v in self.views:
            with self.subTest(view=v["id"]):
                date.fromisoformat(v["date"])
                self.assertTrue(0 <= v["timeUtcHours"] <= 24)
                self.assertTrue(0 <= v["headingDeg"] < 360)
                self.assertGreater(v["frame"], 200)
                self.assertIn(v["camera"]["mode"], ("fixed", "chase", "cockpit"))
                self.assertEqual(v["airborne"], v["start"] is not None)
                self.assertTrue((ROOT / "data/photoreal/weather" / f"{v['weather']}.json").exists())
                for box in filter(None, v["regions"].values()):
                    x0, y0, x1, y1 = box
                    self.assertTrue(0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1, box)

    def test_weather_files_name_themselves_and_use_known_cloud_types(self) -> None:
        known = set(json.dumps(json.loads(CATALOG.read_text(encoding="utf-8"))).split('"'))
        for path in sorted((ROOT / "data/photoreal/weather").glob("*.json")):
            weather = json.loads(path.read_text(encoding="utf-8"))
            with self.subTest(weather=path.stem):
                self.assertEqual(path.stem, weather["name"])
                layers = weather["cloudLayers"] + [c for r in weather.get("regions", []) for c in r["cloudLayers"]]
                for layer in layers:
                    self.assertIn(layer["type"], known)
                    self.assertLess(layer["baseMslM"], layer["topMslM"])

    def test_game_options_follow_the_camera(self) -> None:
        fixed = review.game_args(review.load_views(only="cumulus-below")[0])
        self.assertEqual("0,0,500,65", fixed[fixed.index("--screenshot-offset-cam") + 1])
        side = review.game_args(review.load_views(only="london-cockpit-side")[0])
        self.assertAlmostEqual(-np.pi / 2, float(side[side.index("--look-yaw") + 1]), places=3)
        parked = review.game_args(review.load_views(only="aircraft-parked")[0])
        self.assertNotIn("--air-start", parked)
        self.assertEqual("grass", parked[parked.index("--airfield-surface") + 1])


class NumberTests(unittest.TestCase):
    def test_region_numbers_count_black_and_white(self) -> None:
        rgb = np.full((10, 10, 3), 128.0)
        rgb[:2] = 0.0
        rgb[2:3] = 255.0
        s = review.region_stats(rgb)
        self.assertEqual((20.0, 10.0, 128.0, 0.0),
                         (s["crushed_pct"], s["clipped_pct"], s["p50"], s["saturation_pct"]))

    def test_sky_and_contrast_know_up_from_down(self) -> None:
        sky = np.repeat(np.linspace(50, 200, 40)[:, None, None], 3, axis=2)
        self.assertGreater(review.zenith_to_horizon(np.repeat(sky, 8, axis=1)), 3.0)
        ground = np.full((40, 40, 3), 100.0)
        ground[30:, ::2] = 200.0
        contrast = review.contrast_by_distance(ground)
        self.assertEqual([0.0, 0.0, 0.0], contrast[:3])
        self.assertGreater(contrast[3], 30.0)

    def test_repeat_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            a, b, c = (Path(tmp) / n for n in ("a.png", "b.png", "c.png"))
            save(a, 100), save(b, 100), save(c, 101)
            self.assertEqual(0, review.main(["diff", str(a), str(b)]))
            self.assertEqual(1, review.main(["diff", str(a), str(c)]))

    def test_gpu_time_comes_from_the_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "x.log"
            self.assertIsNone(review.gpu_ms(log))
            log.write_text("noise\n[frame-dump] gpu_ms p50=7.25 p95=8.50 frames=120\n", encoding="utf-8")
            self.assertEqual({"p50": 7.25, "p95": 8.5}, review.gpu_ms(log))


class SheetTests(unittest.TestCase):
    def test_public_sheet_leaves_out_share_alike_photographs(self) -> None:
        self.assertTrue(review.is_public({"licence": "CC BY 4.0"}))
        self.assertTrue(review.is_public({"licence": "Public domain"}))
        self.assertFalse(review.is_public({"licence": "CC BY-SA 4.0"}))

    def test_caption_cuts_a_long_author_but_never_the_licence(self) -> None:
        text = review.caption({"author": "A" * 90, "licence": "CC BY 2.0"})
        self.assertTrue(text.endswith("..., CC BY 2.0"))
        self.assertLessEqual(len(text), 58)
        self.assertEqual(review.caption({"author": "Tswgb", "licence": "Public domain"}), "Tswgb, Public domain")

    def test_sheet_has_a_row_per_view_and_stays_small(self) -> None:
        views = review.load_views("W")
        with tempfile.TemporaryDirectory() as tmp:
            new = Path(tmp)
            save(new / f"{views[0]['id']}.png", 200)
            image = review.make_sheet(views, [], new, None, public=True)
            self.assertEqual((800, 12 * 245), image.size)
            self.assertEqual((200, 200, 200), image.getpixel((600, 100)))
            review.save_jpeg(image, new / "sheet.jpg")
            self.assertLessEqual((new / "sheet.jpg").stat().st_size, review.SHEET_MAX_BYTES)


class VoteTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.views = review.load_views("L")
        for name, value in (("old", 40), ("new", 220)):
            (self.dir / name).mkdir()
            for v in self.views:
                save(self.dir / name / f"{v['id']}.png", value)

    def vote(self, better, worse=lambda bright: "") -> tuple[dict, str]:
        """Votes by looking at the pictures only, as a person does."""
        out, shown = self.dir / "vote", io.StringIO()
        views = review.prepare_vote(self.views, self.dir / "old", self.dir / "new", out, random.Random(3))
        replies = []
        for v in views:
            pair = np.asarray(Image.open(out / f"{v['id']}.pair.jpg").convert("L"))
            bright = "l" if pair[:, :60].mean() > pair[:, -60:].mean() else "r"
            replies += [better(bright), worse(bright)]
        answers = iter(replies)
        with contextlib.redirect_stdout(shown):
            result = review.run_vote(views, out, read=lambda _: next(answers))
        return result, shown.getvalue()

    def test_new_wins_whichever_side_it_is_on(self) -> None:
        result, _ = self.vote(lambda bright: bright)
        self.assertEqual((12, 9, True), (result["new_wins"], result["wins_needed"], result["accepted"]))

    def test_one_clearly_worse_view_rejects_the_step(self) -> None:
        first = iter([True] + [False] * 11)
        result, _ = self.vote(lambda bright: bright, lambda bright: bright if next(first) else "")
        self.assertEqual([self.views[0]["id"]], result["new_clearly_worse"])
        self.assertFalse(result["accepted"])

    def test_same_is_no_win(self) -> None:
        result, _ = self.vote(lambda _: "s")
        self.assertEqual((0, False), (result["new_wins"], result["accepted"]))

    def test_order_varies_and_stays_hidden_until_the_end(self) -> None:
        _, shown = self.vote(lambda bright: bright)
        out = self.dir / "vote"
        names = [p.name for p in out.iterdir() if not p.name.startswith(".")]
        self.assertEqual(sorted([f"{v['id']}.pair.jpg" for v in self.views] + ["result.json"]), sorted(names))
        self.assertNotIn("new", shown)
        self.assertNotIn("old", shown)
        key = (out / ".key").read_bytes()
        self.assertNotIn(b"left", key)
        self.assertEqual({"left", "right"}, set(json.loads(review.base64.b85decode(key)).values()))


class ReferenceTests(unittest.TestCase):
    def test_every_view_has_photographs_with_a_full_source(self) -> None:
        self.assertEqual([], check_licenses.reference_photo_violations())
        count = {v["id"]: 0 for v in review.load_views()}
        for ref in review.load_references():
            count[ref["view"]] += 1
        for view, n in count.items():
            self.assertTrue(2 <= n <= 4, f"{view}: {n}")


if __name__ == "__main__":
    unittest.main()
