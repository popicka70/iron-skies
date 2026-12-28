"""Unit tests for the drawing-cleanup helpers in tools/blueprint_extract.py.

Run: python3 -m unittest discover -s tests/python
No reference drawings are needed: the masks are synthetic.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import blueprint_extract as be  # noqa: E402


def ink_mask(image: Image.Image) -> np.ndarray:
    return np.asarray(image) < 128


class ScoreHideTest(unittest.TestCase):
    def test_declared_variant_protrusion_is_copied(self) -> None:
        config = {"score_hide": ["Radar", "FuG212"]}
        self.assertEqual(be.score_hide_names(config), ["Radar", "FuG212"])

    def test_absent_key_is_empty(self) -> None:
        self.assertEqual(be.score_hide_names({}), [])


class CloseInkTest(unittest.TestCase):
    def test_closes_a_thin_white_gap(self) -> None:
        # Black bar split by a 2 px white line: closing must seal the line.
        image = Image.new("L", (40, 20), 255)
        draw = ImageDraw.Draw(image)
        draw.rectangle((4, 4, 35, 15), fill=0)
        draw.rectangle((4, 9, 35, 10), fill=255)
        self.assertTrue((np.asarray(image)[9:11, 10] == 255).all())

        closed = ink_mask(be.close_ink(image, close_px=6, threshold=160))
        self.assertTrue(closed[9:11, 10].all())

    def test_leaves_the_outline_size(self) -> None:
        image = Image.new("L", (40, 20), 255)
        ImageDraw.Draw(image).rectangle((4, 4, 35, 15), fill=0)
        closed = ink_mask(be.close_ink(image, close_px=6, threshold=160))
        self.assertTrue(closed[4:16, 4:36].all())
        self.assertFalse(closed[2:4, :].any())


class DropSmallBlobsTest(unittest.TestCase):
    def test_removes_a_speck_and_keeps_a_body(self) -> None:
        image = Image.new("L", (40, 20), 255)
        draw = ImageDraw.Draw(image)
        draw.rectangle((2, 2, 3, 3), fill=0)      # 4 px speck
        draw.rectangle((10, 5, 30, 15), fill=0)   # 231 px body
        cleaned = ink_mask(be.drop_small_blobs(image, min_px=20, threshold=160))
        self.assertFalse(cleaned[2:4, 2:4].any())
        self.assertTrue(cleaned[5:16, 10:31].all())


class FillHolesTest(unittest.TestCase):
    def test_fills_an_enclosed_background_island(self) -> None:
        mask = np.zeros((10, 10), bool)
        mask[2:8, 2:8] = True
        mask[4:6, 4:6] = False
        filled = be.fill_holes(mask)
        self.assertTrue(filled[4:6, 4:6].all())
        self.assertEqual(int(filled.sum()), 36)

    def test_does_not_fill_a_notch_open_to_the_border(self) -> None:
        mask = np.zeros((10, 10), bool)
        mask[2:8, 2:8] = True
        mask[6:8, 4:6] = False          # notch reaches the bottom border
        filled = be.fill_holes(mask)
        self.assertFalse(filled[6:8, 4:6].any())

    def test_trimmed_mask_corner_is_handled(self) -> None:
        # The mask is trimmed to the ink bbox, so (0, 0) can be aircraft;
        # the helper pads with a background border before flooding.
        mask = np.ones((5, 5), bool)
        mask[1:4, 1:4] = False
        filled = be.fill_holes(mask)
        self.assertTrue(filled[1:4, 1:4].all())


class RotateViewTest(unittest.TestCase):
    def test_zero_and_absent_are_byte_identical(self) -> None:
        image = Image.new("L", (60, 40), 255)
        ImageDraw.Draw(image).rectangle((8, 14, 51, 25), fill=0)
        for degrees in (0.0, None):
            result = be.rotate_view(image, 0.0 if degrees is None else degrees)
            self.assertIs(result, image)
            self.assertEqual(image.tobytes(), be.rotate_view(image, 0.0).tobytes())

    def test_rotates_a_level_bar_by_the_requested_angle(self) -> None:
        image = Image.new("L", (200, 200), 255)
        ImageDraw.Draw(image).rectangle((30, 96, 170, 104), fill=0)
        rotated = be.rotate_view(image, 9.6)
        ink = ink_mask(rotated)
        ys, xs = np.nonzero(ink)
        self.assertGreater(len(xs), 0)
        # PIL's +9.6 deg is counter-clockwise, so a left-to-right bar rises to
        # the right: in image rows (y down) the slope is -tan(9.6 deg).
        slope = np.polyfit(xs, ys, 1)[0]
        self.assertAlmostEqual(np.degrees(np.arctan(slope)), -9.6, delta=1.0)

    def test_mask_fill_is_black_and_corners_are_white(self) -> None:
        mask = np.zeros((40, 80), bool)
        mask[18:22, 10:70] = True
        rotated = be.rotate_view(
            Image.fromarray((mask * 255).astype(np.uint8)), 20.0, mask=True)
        arr = np.asarray(rotated)
        self.assertEqual(arr[0, 0], 0)       # black fill, not white
        self.assertGreater(rotated.width, 80)
        self.assertGreater(rotated.height, 40)


class OpenPxTest(unittest.TestCase):
    """`views.<name>.open_px` erodes thin annotation ink before the flood fill."""

    def _drawing(self) -> Image.Image:
        image = Image.new("L", (120, 80), 255)
        draw = ImageDraw.Draw(image)
        draw.rectangle((20, 20, 90, 60), outline=0, width=7)   # heavy outline
        draw.rectangle((55, 25, 57, 55), fill=0)                # thick body bar
        draw.line((0, 8, 119, 8), fill=0, width=1)              # thin annotation
        draw.line((0, 40, 119, 40), fill=0, width=1)            # thin annotation
        return image

    def test_open_removes_thin_lines_and_keeps_the_outline(self) -> None:
        image = self._drawing()
        mask = be.solid_mask(image, [0, 0, 120, 80], 160, open_px=5.0)
        # Without the opening the 1 px full-width rules extend the flood-filled
        # mask to the full crop width; with it the mask is trimmed to the heavy
        # box (x 20..90, y 20..60) and the box interior is solid.
        self.assertEqual(mask.shape, (41, 71))
        self.assertTrue(mask.all())

    def test_absent_or_zero_open_is_byte_identical(self) -> None:
        image = self._drawing()
        zero = be.solid_mask(image, [0, 0, 120, 80], 160, open_px=0.0)
        absent = be.solid_mask(image, [0, 0, 120, 80], 160)
        self.assertEqual(zero.tobytes(), absent.tobytes())
        # The thin rules are ink inside the crop, so they are part of the mask
        # without the opening (x runs the full width) - the option changes it.
        self.assertEqual(zero.shape[1], 120)


class CleanSourcesTest(unittest.TestCase):
    """`clean_sources` runs each block into its own output."""

    def test_extra_source_does_not_share_the_primary_output(self) -> None:
        import tempfile

        import blueprint_clean as bc

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "build").mkdir()
            primary = root / "docs" / "primary.png"
            card = root / "docs" / "card.png"
            Image.new("L", (20, 20), 255).save(primary)
            Image.new("L", (20, 20), 255).save(card)
            old_root = bc.ROOT
            bc.ROOT = root
            try:
                bc.apply_clean({"input": "docs/primary.png",
                                "output": "build/primary-clean.png", "ops": []})
                bc.apply_clean({"input": "docs/card.png",
                                "output": "build/card-clean.png",
                                "ops": [{"rect": [0, 0, 5, 5], "value": 0}]})
            finally:
                bc.ROOT = old_root
            self.assertTrue((root / "build" / "primary-clean.png").exists())
            self.assertTrue((root / "build" / "card-clean.png").exists())
            self.assertEqual(np.asarray(Image.open(
                root / "build" / "primary-clean.png"))[0, 0], 255)
            self.assertEqual(np.asarray(Image.open(
                root / "build" / "card-clean.png"))[0, 0], 0)


class OpenMaskTest(unittest.TestCase):
    def test_removes_a_thin_stroke_and_keeps_the_body(self) -> None:
        mask = np.zeros((40, 40), bool)
        mask[8:32, 8:32] = True          # thick body
        mask[20, 32:39] = True           # 7 px thin protrusion
        opened = be.open_mask(mask, 9)
        self.assertTrue(opened[8:32, 8:32].all())
        self.assertFalse(opened[20, 34:39].any())

    def test_zero_is_identity(self) -> None:
        mask = np.zeros((10, 10), bool)
        mask[3:6, 3:6] = True
        self.assertEqual(be.open_mask(mask, 0.0).tobytes(), mask.tobytes())


class MaskBlobTest(unittest.TestCase):
    def test_drops_small_islands_only(self) -> None:
        mask = np.zeros((60, 60), bool)
        mask[5:25, 5:25] = True          # 400 px body
        mask[40:42, 40:42] = True        # 4 px speck
        kept = be.drop_small_mask_blobs(mask, 50)
        self.assertTrue(kept[5:25, 5:25].all())
        self.assertFalse(kept[40:42, 40:42].any())
        self.assertEqual(be.drop_small_mask_blobs(mask, 0).tobytes(), mask.tobytes())

class PostCropMaskTest(unittest.TestCase):
    def test_crops_in_canonical_metres(self) -> None:
        mask = np.zeros((100, 100), bool)
        mask[10:90, 10:90] = True
        spec = {"length_m": 10.0, "span_m": 10.0,
                "post_crop_m": [1.0, 2.0, 9.0, 8.0]}
        cropped = be.post_crop_mask(mask, spec)
        self.assertEqual(cropped.shape, (60, 80))
        self.assertTrue(cropped.all())

    def test_absent_or_zero_is_identity(self) -> None:
        mask = np.zeros((20, 20), bool)
        mask[5:15, 5:15] = True
        self.assertIs(be.post_crop_mask(mask, {}), mask)
        self.assertIs(be.post_crop_mask(mask, {"post_crop_m": None}), mask)

    def test_side_without_span_uses_the_length_scale(self) -> None:
        mask = np.zeros((50, 100), bool)
        mask[5:45, 5:95] = True
        spec = {"length_m": 10.0, "post_crop_m": [0.0, 0.0, 10.0, 5.0]}
        cropped = be.post_crop_mask(mask, spec)
        self.assertEqual(cropped.shape, (50, 100))


class PerViewStretchTest(unittest.TestCase):
    """A view may override the config-wide stretch list (lesson 20)."""

    def _views(self, views: dict, extra: dict | None = None) -> dict:
        image = Image.new("L", (240, 120), 255)
        draw = ImageDraw.Draw(image)
        draw.rectangle((20, 40, 219, 79), fill=0)  # 200 px bar, 10 m long at 20 px/m
        tmp = Path(__file__).resolve().parent / "_stretch_fixture.png"
        image.save(tmp)
        try:
            config = {"source": str(tmp), "threshold": 160, "views": views}
            config.update(extra or {})
            return be.extract_views(config, 20.0, tmp.parent)
        finally:
            tmp.unlink(missing_ok=True)

    def test_per_view_stretch_does_not_reach_the_other_view(self) -> None:
        views = {
            "side": {"crop": [0, 0, 240, 120], "length_m": 10.0, "stretch": []},
            "top": {"crop": [0, 0, 240, 120], "length_m": 10.0,
                    "stretch": [{"from_m": 0.0, "to_m": 10.0, "add_m": 2.0}]},
        }
        masks = self._views(views)
        # 20 px/m: side stays 10.0 m, top grows to the 12.0 m stretch result.
        self.assertEqual(masks["side"].shape[1], 200)
        self.assertEqual(masks["top"].shape[1], 240)

    def test_absent_per_view_key_falls_back_to_the_config_list(self) -> None:
        views = {"side": {"crop": [0, 0, 240, 120], "length_m": 10.0}}
        masks = self._views(views, {"stretch": [{"from_m": 0.0, "to_m": 10.0,
                                                 "add_m": 2.0}]})
        self.assertEqual(masks["side"].shape[1], 240)



class MaskEraseRegionsTest(unittest.TestCase):
    def test_clears_only_the_box(self) -> None:
        mask = np.ones((20, 30), bool)
        out = be.erase_mask_regions(mask, 10.0, [[1.0, 1.0, 2.0, 3.0]])
        self.assertFalse(out[10:30, 10:20].any())
        self.assertTrue(out[0:10, :].all())
        self.assertTrue(out[:, 0:10].all())
        self.assertTrue(out[:, 20:].all())

    def test_absent_regions_is_a_no_op(self) -> None:
        mask = np.ones((20, 30), bool)
        self.assertEqual(be.erase_mask_regions(mask, 10.0, []).tobytes(),
                         mask.tobytes())


class ReferenceDirResolutionTest(unittest.TestCase):
    """IRON_SKIES_REFERENCE_DIR routes reference-photos/... cleanly without touching build/."""

    def test_blueprint_clean_and_extract_respect_env_override_and_lowercase_fallback(self) -> None:
        import os
        import tempfile
        from unittest import mock

        import blueprint_clean as bc
        import photoreal_review as pr
        import reference_paths as rp

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "repo"
            ext_refs = base / "external-refs"
            (repo / "build").mkdir(parents=True)
            bp_dir = ext_refs / "aircraft" / "spitfire-mk9" / "blueprints"
            bp_dir.mkdir(parents=True)
            # Save lowercase file on disk while config requests mixed-case name
            lower_file = bp_dir / "spitfire_3view.png"
            img = Image.new("L", (40, 20), 255)
            ImageDraw.Draw(img).rectangle((4, 4, 35, 15), fill=0)
            img.save(lower_file)

            with mock.patch.dict(os.environ, {"IRON_SKIES_REFERENCE_DIR": str(ext_refs)}):
                self.assertEqual(rp.reference_dir(repo), ext_refs)
                resolved = rp.resolve_reference_path(
                    "reference-photos/aircraft/spitfire-mk9/blueprints/Spitfire_3view.png",
                    repo,
                )
                self.assertEqual(resolved, lower_file)
                self.assertEqual(
                    rp.resolve_reference_path("build/blueprint-src/x.png", repo),
                    repo / "build/blueprint-src/x.png",
                )
                self.assertEqual(
                    pr.photo_path({"view": "caen-cockpit", "id": "caen-cockpit-1"}),
                    ext_refs / "photoreal" / "caen-cockpit" / "caen-cockpit-1.jpg",
                )

                old_bc_root = bc.ROOT
                old_be_root = be.ROOT
                bc.ROOT = repo
                be.ROOT = repo
                try:
                    bc.apply_clean({
                        "input": "reference-photos/aircraft/spitfire-mk9/blueprints/Spitfire_3view.png",
                        "output": "build/spitfire-clean.png",
                        "ops": [{"rect": [0, 0, 2, 2], "value": 0}],
                    })
                    self.assertTrue((repo / "build/spitfire-clean.png").is_file())
                    self.assertEqual(
                        np.asarray(Image.open(repo / "build/spitfire-clean.png"))[0, 0], 0
                    )

                    # Refuse to overwrite inside reference-photos/
                    with self.assertRaises(SystemExit):
                        bc.apply_clean({
                            "input": "reference-photos/aircraft/spitfire-mk9/blueprints/Spitfire_3view.png",
                            "output": "reference-photos/aircraft/spitfire-mk9/blueprints/clobber.png",
                            "ops": [],
                        })

                    # blueprint_extract.rasterise reads via IRON_SKIES_REFERENCE_DIR directly
                    gray = be.rasterise(
                        {"source": "reference-photos/aircraft/spitfire-mk9/blueprints/Spitfire_3view.png"},
                        repo / "build",
                    )
                    self.assertEqual(gray.size, (40, 20))
                finally:
                    bc.ROOT = old_bc_root
                    be.ROOT = old_be_root

            # Without env var, defaults back to <repo>/reference-photos
            env_without = {k: v for k, v in os.environ.items() if k != "IRON_SKIES_REFERENCE_DIR"}
            with mock.patch.dict(os.environ, env_without, clear=True):
                self.assertEqual(rp.reference_dir(repo), repo / "reference-photos")


if __name__ == "__main__":
    unittest.main()
