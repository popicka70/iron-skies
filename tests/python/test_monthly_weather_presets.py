"""Tests for the 96 ERA5-grounded monthly continental weather presets (spec 0117)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_monthly_weather_presets as builder  # noqa: E402
from weather_presets import (  # noqa: E402
    ALL_CLOUD_TYPES,
    MAX_PRESET_SLUG_LEN,
    PRESETS_PER_MONTH,
    TOTAL_MONTHLY_PRESETS,
    build_preset_json,
    make_all_monthly_templates,
    validate_preset_dict,
)


class MonthlyWeatherPresetsTests(unittest.TestCase):
    def test_self_test_passes_and_covers_all_18_cloud_types(self) -> None:
        self.assertEqual(0, builder.run_self_test())

    def test_every_month_has_8_distinct_presets_with_valid_slugs_and_local_cells(self) -> None:
        snapshot = json.loads(builder.SNAPSHOT_PATH.read_text(encoding="utf-8"))
        templates = make_all_monthly_templates()
        self.assertEqual(TOTAL_MONTHLY_PRESETS, len(templates))

        by_month: dict[int, list[str]] = {m: [] for m in range(1, 13)}
        v3_count = 0
        local_cell_presets = 0
        used_cloud_types: set[str] = set()

        for tpl in templates:
            self.assertLessEqual(len(tpl.slug), MAX_PRESET_SLUG_LEN, tpl.slug)
            self.assertTrue(tpl.slug.startswith(f"{tpl.month:02d}-"), tpl.slug)
            by_month[tpl.month].append(tpl.slug)

            data = build_preset_json(tpl, snapshot)
            validate_preset_dict(data, tpl.slug)
            if data["version"] == 3:
                v3_count += 1
            if any(r["outerRadiusKm"] <= 200.0 for r in data["regions"]):
                local_cell_presets += 1
            for cl_obj in data["cloudLayers"]:
                if "type" in cl_obj:
                    used_cloud_types.add(cl_obj["type"])
            for r in data["regions"]:
                for cl_obj in r["cloudLayers"]:
                    if "type" in cl_obj:
                        used_cloud_types.add(cl_obj["type"])

        for m in range(1, 13):
            self.assertEqual(PRESETS_PER_MONTH, len(by_month[m]), f"month {m:02d}")
            self.assertEqual(PRESETS_PER_MONTH, len(set(by_month[m])), f"month {m:02d} dupes")

        self.assertEqual(60, v3_count)
        self.assertGreaterEqual(local_cell_presets, 12)
        self.assertEqual(ALL_CLOUD_TYPES, used_cloud_types)


if __name__ == "__main__":
    unittest.main()
