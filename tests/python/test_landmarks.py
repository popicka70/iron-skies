"""Validation checks for authored landmark precincts in precincts.tres."""

import json
import math
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PRECINCTS_PATH = ROOT / "game/assets/landmarks/precincts.tres"
TERRAIN_DIR = ROOT / "game/assets/terrain"
KEY_RE = re.compile(r"^[a-z0-9-]+$")
MAX_NORMALIZED_EXTENT = 250.0
MAX_SILHOUETTE_EXTENT = 5000.0
MAX_WORLD_SPAN_M = 16_000.0


def _extract_dict_body(text: str, field_name: str, type_prefix: str) -> str:
    pattern = re.compile(
        rf"{re.escape(field_name)}\s*=\s*{re.escape(type_prefix)}\(\{{(.*?)\}}\)",
        re.S,
    )
    match = pattern.search(text)
    if not match:
        raise AssertionError(f"Could not find {field_name} in {PRECINCTS_PATH}")
    return match.group(1)


def _polygon_signed_area(ring: list[tuple[float, float]]) -> float:
    min_e = min(e for e, _ in ring)
    min_n = min(n for _, n in ring)
    area = 0.0
    j = len(ring) - 1
    for i, (ei, ni) in enumerate(ring):
        ej, nj = ring[j]
        area += (ej - min_e) * (ni - min_n) - (ei - min_e) * (nj - min_n)
        j = i
    return area


class LandmarkPrecinctDataTests(unittest.TestCase):
    def test_precincts_tres_polygons_and_silhouettes_are_valid(self):
        text = PRECINCTS_PATH.read_text(encoding="utf-8")

        poly_body = _extract_dict_body(
            text, "Polygons", "Dictionary[String, PackedVector2Array]"
        )
        polygons: dict[str, list[tuple[float, float]]] = {}
        for match in re.finditer(
            r'"([^"]+)"\s*:\s*PackedVector2Array\(([^)]*)\)', poly_body
        ):
            key = match.group(1)
            self.assertNotIn(key, polygons, f"Duplicate Polygons key: {key}")
            self.assertRegex(key, KEY_RE, f"Invalid Polygons key: {key}")

            raw = [s.strip() for s in match.group(2).split(",") if s.strip()]
            self.assertEqual(
                len(raw) % 2, 0, f"Polygons[{key}] has odd coordinate count"
            )
            coords = [float(x) for x in raw]
            self.assertTrue(
                all(math.isfinite(x) for x in coords),
                f"Polygons[{key}] contains non-finite coordinate",
            )
            pts = [(coords[i], coords[i + 1]) for i in range(0, len(coords), 2)]
            self.assertGreaterEqual(
                len(pts), 3, f"Polygons[{key}] has fewer than 3 vertices"
            )
            self.assertNotEqual(
                _polygon_signed_area(pts), 0.0, f"Polygons[{key}] has zero area"
            )
            max_abs = max(max(abs(x), abs(y)) for x, y in pts)
            self.assertLessEqual(
                max_abs,
                MAX_NORMALIZED_EXTENT,
                f"Polygons[{key}] normalized extent {max_abs} exceeds {MAX_NORMALIZED_EXTENT}",
            )
            polygons[key] = pts

        self.assertGreater(len(polygons), 0)

        sil_body = _extract_dict_body(
            text, "Silhouettes", "Dictionary[String, Vector2]"
        )
        silhouettes: dict[str, tuple[float, float]] = {}
        for match in re.finditer(r'"([^"]+)"\s*:\s*Vector2\(([^)]*)\)', sil_body):
            key = match.group(1)
            self.assertNotIn(key, silhouettes, f"Duplicate Silhouettes key: {key}")
            self.assertRegex(key, KEY_RE, f"Invalid Silhouettes key: {key}")
            raw = [s.strip() for s in match.group(2).split(",") if s.strip()]
            self.assertEqual(len(raw), 2, f"Silhouettes[{key}] must have 2 values")
            vals = (float(raw[0]), float(raw[1]))
            self.assertTrue(
                all(math.isfinite(v) and 0.0 < v <= MAX_SILHOUETTE_EXTENT for v in vals),
                f"Silhouettes[{key}] has out-of-range dimensions: {vals}",
            )
            silhouettes[key] = vals

        self.assertGreater(len(silhouettes), 0)

        # When local terrain bundles are installed, confirm every matching landmark
        # transforms to a valid world-space precinct within MAX_WORLD_SPAN_M.
        for lpath in sorted(TERRAIN_DIR.glob("*/structures/landmarks.json")):
            data = json.loads(lpath.read_text(encoding="utf-8"))
            for entry in data.get("landmarks", []):
                model = entry.get("model")
                if not model or model.get("id") not in polygons:
                    continue
                size = model.get("size_m") or []
                offset = model.get("offset_m") or []
                heading = model.get("heading_deg")
                centre = entry.get("centre")
                if (
                    len(size) != 2
                    or len(offset) != 2
                    or centre is None
                    or len(centre) < 2
                    or heading is None
                ):
                    continue
                angle = math.radians(90.0 - float(heading))
                c, s = math.cos(angle), math.sin(angle)
                e0 = float(centre[0]) + float(offset[0])
                n0 = float(centre[1]) + float(offset[1])
                ring = [
                    (
                        e0 + px * size[0] * c - py * size[1] * s,
                        n0 + px * size[0] * s + py * size[1] * c,
                    )
                    for px, py in polygons[model["id"]]
                ]
                span_e = max(e for e, _ in ring) - min(e for e, _ in ring)
                span_n = max(n for _, n in ring) - min(n for _, n in ring)
                self.assertLessEqual(
                    max(span_e, span_n),
                    MAX_WORLD_SPAN_M,
                    f"{lpath.parent.parent.name}/{entry.get('id')} span ({span_e:.1f}, {span_n:.1f}) exceeds {MAX_WORLD_SPAN_M}",
                )
                self.assertNotEqual(_polygon_signed_area(ring), 0.0)

    def test_prague_silhouette_profiles_preserve_cathedral_step(self):
        text = PRECINCTS_PATH.read_text(encoding="utf-8")
        sil_body = _extract_dict_body(
            text, "Silhouettes", "Dictionary[String, Vector2]"
        )
        silhouettes = {}
        for match in re.finditer(r'"([^"]+)"\s*:\s*Vector2\(([^)]*)\)', sil_body):
            raw = [float(s.strip()) for s in match.group(2).split(",") if s.strip()]
            silhouettes[match.group(1)] = (raw[0], raw[1])

        for key in (
            "prague-castle",
            "prague-st-vitus",
            "prague-st-george",
            "prague-tyn",
            "prague-old-town-hall",
        ):
            self.assertIn(key, silhouettes)

        castle_w, castle_scale = silhouettes["prague-castle"]
        vitus_w, vitus_scale = silhouettes["prague-st-vitus"]
        self.assertGreaterEqual(castle_w, 15.0)
        self.assertLessEqual(castle_scale, 1.5)
        self.assertLessEqual(vitus_w, 15.0)
        self.assertGreaterEqual(vitus_scale, 2.4)
        self.assertLessEqual(vitus_scale, 3.5)
