"""Validation tests for fleet modular livery manifests and Bf 109 assets (ADR-0073 / Spec 0178)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
LIVERIES_DIR = ROOT / "game" / "assets" / "liveries"
AIRCRAFT_DIR = ROOT / "game" / "assets" / "aircraft"


class LiveryAssetsTests(unittest.TestCase):
    def test_markings_manifest_and_atlases_valid_with_clean_luftwaffe_tail_quadrant(self) -> None:
        manifest_path = LIVERIES_DIR / "markings.json"
        self.assertTrue(manifest_path.is_file())
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        markings = data.get("markings", [])
        self.assertGreaterEqual(len(markings), 10)

        ids = {m["id"] for m in markings}
        for req in ("slovak-snp-1944", "slovak-svz-1941", "luftwaffe-1944", "hungarian-mkhl", "none"):
            self.assertIn(req, ids)

        for entry in markings:
            atlas = entry.get("atlas", "")
            if not atlas:
                continue
            p = LIVERIES_DIR / "markings" / atlas
            self.assertTrue(p.is_file(), f"Missing markings atlas: {p}")
            img = Image.open(p)
            self.assertEqual(img.size, (1024, 1024), f"{atlas} must be 1024x1024")
            self.assertEqual(img.mode, "RGBA", f"{atlas} must be RGBA")
            arr = np.asarray(img)
            # Q3 (bottom-right) fin/rudder quadrant MUST be 100% transparent when finRudder is False.
            if not entry.get("finRudder", False):
                q3_alpha = arr[512:, 512:, 3]
                self.assertEqual(int(q3_alpha.max()), 0, f"{atlas} Q3 fin quadrant must be transparent")
            else:
                q3_alpha = arr[512:, 512:, 3]
                self.assertGreater(int((q3_alpha > 128).sum()), 1000, f"{atlas} Q3 fin flash appears empty")

    def test_immatriculations_manifest_valid(self) -> None:
        path = LIVERIES_DIR / "immatriculations.json"
        self.assertTrue(path.is_file())
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get("immatriculations", [])
        self.assertGreaterEqual(len(items), 14)
        ids = [m["id"] for m in items]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate immatriculation IDs")
        for req in ("snp-white-2-bozik", "svz-white-7", "lw-yellow-7-ii", "none", "custom"):
            self.assertIn(req, ids)

    def test_bf109_family_livery_configs_and_unmarked_camos(self) -> None:
        markings_ids = {m["id"] for m in json.loads((LIVERIES_DIR / "markings.json").read_text(encoding="utf-8"))["markings"]}
        immat_ids = {m["id"] for m in json.loads((LIVERIES_DIR / "immatriculations.json").read_text(encoding="utf-8"))["immatriculations"]}

        for ac in ("bf109-g6", "bf109-f2", "bf109-k4"):
            cfg_path = AIRCRAFT_DIR / ac / "livery.json"
            self.assertTrue(cfg_path.is_file(), f"Missing {cfg_path}")
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(cfg["aircraftId"], ac)
            camos = cfg["camouflages"]
            self.assertGreaterEqual(len(camos), 12)
            camo_ids = {c["id"] for c in camos}
            self.assertIn(cfg["defaultCamouflage"], camo_ids)
            self.assertIn(cfg["defaultMarkings"], markings_ids)
            self.assertIn(cfg["defaultImmatriculation"], immat_ids)

            camo_dir = AIRCRAFT_DIR / ac / "camo"
            self.assertTrue((camo_dir / "LICENSE").is_file())
            for camo in camos:
                tex = camo_dir / camo["texture"]
                self.assertTrue(tex.is_file(), f"Missing camo texture: {tex}")
                with Image.open(tex) as im:
                    self.assertEqual(im.size, (2048, 2048), f"{tex} must be 2048x2048")


if __name__ == "__main__":
    unittest.main()
