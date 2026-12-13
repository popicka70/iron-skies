#!/usr/bin/env python3
"""Unit tests for tools/airfields/build_airfield_catalog.py and tools/check_airfields.py."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "airfields"))

import build_airfield_catalog as builder  # noqa: E402
import check_airfields as checker  # noqa: E402


def _make_base_catalog() -> dict:
    return {
        "version": 2,
        "defaultProfile": "normandy-alg",
        "theatreDefaults": {"normandy-1944": "normandy-alg"},
        "profiles": [
            {
                "id": "normandy-alg",
                "name": "Normandy ALG",
                "surface": "sommerfeld",
                "apronSurface": "sommerfeld",
                "paintedCentreline": False,
                "thresholdMarkers": True,
            }
        ],
        "airfields": [
            {
                "id": "airfield",
                "name": "Normandy — Carpiquet Airfield (ALG)",
                "country": "France",
                "profile": "normandy-alg",
                "lat": 49.272798,
                "lon": -0.35754,
                "headingDeg": 0.0,
                "lengthMeters": 1200.0,
                "widthMeters": 44.0,
                "isDefault": True,
                "exactLocalEast": 700.0,
                "exactLocalNorth": 5900.0,
                "exactGridHeadingDeg": 0.0,
                "tier": 1,
                "activeFrom": "1940-01-01",
                "activeTo": "1945-12-31",
            }
        ],
    }


class AirfieldCatalogToolTests(unittest.TestCase):
    def test_shipped_catalog_matches_builder_and_passes_qa(self) -> None:
        self.assertEqual(0, builder.main(["--check"]))
        errors, warnings, _ = checker.validate_catalog(
            ROOT / "game" / "assets" / "airfields" / "airfields.json",
            check_landmarks=True,
            check_water=True,
        )
        self.assertEqual([], errors)
        self.assertEqual([], warnings)

    def test_builder_sorts_default_first_then_alphabetical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            profiles_p = tmp_dir / "profiles.json"
            profiles_p.write_text(
                json.dumps(
                    {
                        "version": 2,
                        "defaultProfile": "normandy-alg",
                        "theatreDefaults": {},
                        "profiles": _make_base_catalog()["profiles"],
                    }
                ),
                encoding="utf-8",
            )
            regions_dir = tmp_dir / "regions"
            regions_dir.mkdir()
            (regions_dir / "test.json").write_text(
                json.dumps(
                    {
                        "region": "test-region",
                        "airfields": [
                            {
                                "id": "z-strip",
                                "name": "Zulu",
                                "country": "France",
                                "profile": "normandy-alg",
                                "lat": 48.0,
                                "lon": 1.0,
                                "headingDeg": 90.0,
                            },
                            _make_base_catalog()["airfields"][0],
                            {
                                "id": "a-strip",
                                "name": "Alpha",
                                "country": "France",
                                "profile": "normandy-alg",
                                "lat": 47.0,
                                "lon": 2.0,
                                "headingDeg": 45.0,
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            cat = builder.build_catalog_dict(profiles_p, regions_dir)
            ids = [a["id"] for a in cat["airfields"]]
            self.assertEqual(["airfield", "a-strip", "z-strip"], ids)

    def test_builder_rejects_duplicate_ids_and_bad_dates(self) -> None:
        with self.assertRaises(ValueError):
            builder.validate_airfield(
                {
                    "id": "bad-dates",
                    "name": "Bad Dates",
                    "country": "France",
                    "profile": "normandy-alg",
                    "lat": 48.0,
                    "lon": 1.0,
                    "headingDeg": 0.0,
                    "activeFrom": "1944-08-01",
                    "activeTo": "1944-06-01",
                },
                {"normandy-alg"},
                "france",
            )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            profiles_p = tmp_dir / "profiles.json"
            profiles_p.write_text(
                json.dumps(
                    {
                        "version": 2,
                        "defaultProfile": "normandy-alg",
                        "theatreDefaults": {},
                        "profiles": _make_base_catalog()["profiles"],
                    }
                ),
                encoding="utf-8",
            )
            regions_dir = tmp_dir / "regions"
            regions_dir.mkdir()
            entry = {
                "id": "dup-id",
                "name": "Dup",
                "country": "France",
                "profile": "normandy-alg",
                "lat": 48.0,
                "lon": 1.0,
                "headingDeg": 0.0,
            }
            (regions_dir / "r1.json").write_text(json.dumps({"airfields": [entry, entry]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                builder.build_catalog_dict(profiles_p, regions_dir)

    def test_checker_flags_synthetic_defects(self) -> None:
        cases = []

        # 1. Duplicate ID
        c1 = _make_base_catalog()
        c1["airfields"].append({**c1["airfields"][0], "isDefault": False, "lat": 48.0})
        cases.append(("Duplicate airfield id", c1))

        # 2. Missing profile
        c2 = _make_base_catalog()
        c2["airfields"].append(
            {
                "id": "bad-prof",
                "name": "Bad Prof",
                "country": "France",
                "profile": "nonexistent-profile",
                "lat": 48.0,
                "lon": 1.0,
                "headingDeg": 0.0,
            }
        )
        cases.append(("unknown profile", c2))

        # 3. activeFrom > activeTo
        c3 = _make_base_catalog()
        c3["airfields"].append(
            {
                "id": "bad-span",
                "name": "Bad Span",
                "country": "France",
                "profile": "normandy-alg",
                "lat": 48.0,
                "lon": 1.0,
                "headingDeg": 0.0,
                "activeFrom": "1944-09-01",
                "activeTo": "1944-06-01",
            }
        )
        cases.append(("invalid activeFrom/activeTo span", c3))

        # 4. Out of bounds coordinates
        c4 = _make_base_catalog()
        c4["airfields"].append(
            {
                "id": "oob-strip",
                "name": "OOB",
                "country": "Unknown",
                "profile": "normandy-alg",
                "lat": 12.0,
                "lon": 1.0,
                "headingDeg": 0.0,
            }
        )
        cases.append(("out of map bounds", c4))

        # 5. Too-close non-cluster airfields (< 2.5 km)
        c5 = _make_base_catalog()
        c5["airfields"].append(
            {
                "id": "too-close",
                "name": "Too Close",
                "country": "France",
                "profile": "normandy-alg",
                "lat": 48.0,
                "lon": 2.0,
                "headingDeg": 0.0,
            }
        )
        c5["airfields"].append(
            {
                "id": "too-close-2",
                "name": "Too Close 2",
                "country": "France",
                "profile": "normandy-alg",
                "lat": 48.012,
                "lon": 2.0,
                "headingDeg": 0.0,
            }
        )
        cases.append(("only", c5))

        # 6. Mutated legacy airfield coordinates
        c6 = _make_base_catalog()
        c6["airfields"][0]["exactLocalEast"] = 750.0
        cases.append(("Legacy Normandy 'airfield'", c6))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            for idx, (needle, payload) in enumerate(cases):
                p = tmp_dir / f"case_{idx}.json"
                p.write_text(json.dumps(payload), encoding="utf-8")
                errors, _, _ = checker.validate_catalog(p)
                self.assertTrue(
                    any(needle in err for err in errors),
                    f"Case {idx} expected '{needle}' error, got {errors}",
                )

            # 7. Landmark collision < 350 m
            c7 = _make_base_catalog()
            c7["airfields"].append(
                {
                    "id": "lm-hit",
                    "name": "Landmark Hit",
                    "country": "France",
                    "profile": "normandy-alg",
                    "lat": 48.5,
                    "lon": 2.5,
                    "headingDeg": 0.0,
                }
            )
            cat_p = tmp_dir / "cat_lm.json"
            lm_p = tmp_dir / "lm.json"
            cat_p.write_text(json.dumps(c7), encoding="utf-8")
            lm_p.write_text(
                json.dumps({"locations": [{"id": "test-cathedral", "lat": 48.501, "lon": 2.5}]}),
                encoding="utf-8",
            )
            errors, _, _ = checker.validate_catalog(cat_p, check_landmarks=True, landmarks_path=lm_p)
            self.assertTrue(any("test-cathedral" in err for err in errors), f"Expected landmark hit: {errors}")


if __name__ == "__main__":
    unittest.main()
