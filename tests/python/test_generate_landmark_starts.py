"""Unit tests for tools/generate_landmark_starts.py and freshness of generated landmark starts."""

from __future__ import annotations

import json
import math
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import generate_landmark_starts as gen  # noqa: E402


class GenerateLandmarkStartsTests(unittest.TestCase):
    def test_country_from_extract_maps_known_european_and_russian_extracts(self) -> None:
        self.assertEqual(gen.country_from_extract("europe/france/basse-normandie"), "France")
        self.assertEqual(gen.country_from_extract("europe/united-kingdom/scotland"), "United Kingdom")
        self.assertEqual(gen.country_from_extract("europe/czech-republic"), "Czechia")
        self.assertEqual(gen.country_from_extract("europe/bosnia-herzegovina"), "Bosnia and Herzegovina")
        self.assertEqual(gen.country_from_extract("europe/macedonia"), "North Macedonia")
        self.assertEqual(gen.country_from_extract("russia/northwestern-fed-district"), "Russia")
        self.assertEqual(gen.country_from_extract("africa/egypt"), "Egypt")
        self.assertEqual(gen.country_from_extract("africa/algeria"), "Algeria")
        self.assertEqual(gen.country_from_extract("africa/morocco"), "Morocco")
        self.assertEqual(gen.country_from_extract("africa/tunisia"), "Tunisia")
        self.assertEqual(gen.country_from_extract("africa/libya"), "Libya")
        with self.assertRaises(ValueError):
            gen.country_from_extract("antarctica/unknown")

    def test_approach_south_of_places_spawn_2500m_due_south(self) -> None:
        target_lat, target_lon = 49.1829, -0.3707
        spawn_lat, spawn_lon = gen.approach_south_of(target_lat, target_lon, 2500.0)
        self.assertEqual(spawn_lon, target_lon)
        self.assertLess(spawn_lat, target_lat)
        # Approximate meridional arc length check (~2500 m within 5 m).
        dist_m = (target_lat - spawn_lat) * 111_215.0
        self.assertTrue(math.isclose(dist_m, 2500.0, abs_tol=15.0), f"got {dist_m:.1f} m")

    def test_build_landmark_starts_from_synthetic_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            theatres_dir = tmp_path / "theatres"
            terrain_dir = tmp_path / "terrain"
            cache_dir = tmp_path / "cache"

            # Region 1: manual lat/lon inside flat Europe square (France).
            r1 = theatres_dir / "demo-west-1944"
            r1.mkdir(parents=True)
            (r1 / "structures.toml").write_text(
                '[osm]\nextracts = ["europe/france/basse-normandie"]\n'
                '[region]\nbounds_m = [-24000, -24000, 24000, 24000]\ntier = "A"\n',
                encoding="utf-8",
            )
            (r1 / "landmarks.toml").write_text(
                '[[landmark]]\nid = "demo-tower"\nname = "Demo Tower"\n'
                'kind = "tower"\nsource = "manual"\nlat = 49.18\nlon = -0.37\n'
                'heading_deg = 0.0\nlength_m = 20.0\nwidth_m = 20.0\nheight_m = 40.0\n',
                encoding="utf-8",
            )

            # Region 2: built landmarks.json beyond +-2000 km (Ukraine, globe_only).
            r2 = theatres_dir / "demo-east-1944"
            r2.mkdir(parents=True)
            (r2 / "structures.toml").write_text(
                '[osm]\nextracts = ["europe/ukraine"]\n'
                '[region]\nbounds_m = [2100000, 600000, 2300000, 800000]\ntier = "B"\n',
                encoding="utf-8",
            )
            (r2 / "landmarks.toml").write_text(
                '[[landmark]]\nid = "demo-kyiv"\nname = "Demo Kyiv Cathedral"\n'
                'kind = "cathedral"\nsource = "osm"\nosm = "way/1"\nheight_m = 30.0\n',
                encoding="utf-8",
            )
            lj_dir = terrain_dir / "demo-east-1944" / "structures"
            lj_dir.mkdir(parents=True)
            (lj_dir / "landmarks.json").write_text(
                json.dumps(
                    {
                        "version": 1,
                        "landmarks": [
                            {"id": "demo-kyiv", "centre": [2154482.0, 691586.0]}
                        ],
                    }
                ),
                encoding="utf-8",
            )

            payload = gen.build_landmark_starts(
                theatres_dir=theatres_dir,
                terrain_dir=terrain_dir,
                cache_dir=cache_dir,
            )
            self.assertEqual(payload["version"], 1)
            self.assertEqual(payload["altitude_reference"], "agl")
            by_id = {entry["id"]: entry for entry in payload["locations"]}
            self.assertEqual(set(by_id.keys()), {"landmark-demo-tower", "landmark-demo-kyiv"})

            west = by_id["landmark-demo-tower"]
            self.assertEqual(west["country"], "France")
            self.assertFalse(west["globe_only"])
            self.assertEqual(west["region_id"], "demo-west-1944")
            self.assertLess(west["lat"], 49.18)

            east = by_id["landmark-demo-kyiv"]
            self.assertEqual(east["country"], "Ukraine")
            self.assertTrue(east["globe_only"])
            self.assertEqual(east["region_id"], "demo-east-1944")

    def test_every_repo_landmark_exists_in_generated_file(self) -> None:
        self.assertTrue(
            gen.DEFAULT_OUTPUT.exists(),
            f"Missing {gen.DEFAULT_OUTPUT}; run: python3 tools/generate_landmark_starts.py",
        )
        generated = json.loads(gen.DEFAULT_OUTPUT.read_text(encoding="utf-8"))
        gen_by_id = {entry["id"]: entry for entry in generated.get("locations", [])}

        expected_ids: set[str] = set()
        missing: list[str] = []
        for toml_path in sorted((ROOT / "theatres").glob("*/landmarks.toml")):
            region_id = toml_path.parent.name
            data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
            for lm in data.get("landmark", []):
                expected_id = f"landmark-{lm['id']}"
                expected_ids.add(expected_id)
                if expected_id not in gen_by_id:
                    missing.append(f"{region_id}/{lm['id']}")
                else:
                    self.assertEqual(gen_by_id[expected_id]["region_id"], region_id)
                    self.assertEqual(gen_by_id[expected_id]["kind"], "landmark")

        self.assertFalse(
            missing,
            "Landmarks missing from start_locations_landmarks.json "
            f"(run `python3 tools/generate_landmark_starts.py`): {missing[:10]}",
        )
        self.assertEqual(
            set(gen_by_id.keys()),
            expected_ids,
            "Stale landmark entries in start_locations_landmarks.json; "
            "run `python3 tools/generate_landmark_starts.py`.",
        )


if __name__ == "__main__":
    unittest.main()
