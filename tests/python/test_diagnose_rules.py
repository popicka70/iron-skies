"""Tests for tools/mapgen/diagnose_rules.py (spec 0010 P4 follow-up).

The tool must decide footprints with the build's own code path, so most of
these tests compare it with the real builder on ``tests/data/structures``
fixtures: the same bucket cache key, the same bucket payload, the same
per-tile decisions and — the gate the brief asks for — the same "after" count
as the cells the build wrote, including a box that crosses a 64 km tile edge.

Run: python3 -m unittest discover -s tests/python
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
sys.path.insert(0, str(ROOT / "tests" / "data" / "structures"))
sys.path.insert(0, str(ROOT / "tests" / "python"))

import build_structures as bs  # noqa: E402
import diagnose_rules as dr  # noqa: E402
import make_mini_osm as mini  # noqa: E402
import structures_common as sc  # noqa: E402
import test_structures_fixture as fixture  # noqa: E402

ERA_ROOT = ROOT / "tools" / "mapgen" / "era"
ORIGIN_BOX = mini.project([(0.0, 0.0)])[0]        # local (0, 0) as (lon, lat)


def fixture_box(name: str = "centre", *, control: bool = False) -> dr.Box:
    """A 2 km box centred on the fixture origin (crosses both 64 km edges)."""
    return dr.Box(name=name, lat=ORIGIN_BOX[1], lon=ORIGIN_BOX[0],
                  control=control)


def estate_era(path: Path, radius_m: float = 1000.0) -> Path:
    """The Normandy era plus one post-war estate circle over the fixture."""
    text = (ERA_ROOT / "normandy.toml").read_text()
    text += ("\n[drop.post_war_estates]\n"
             "[[drop.post_war_estates.site]]\n"
             'name = "fixture estate"\n'
             f"lat = {ORIGIN_BOX[1]:.7f}\n"
             f"lon = {ORIGIN_BOX[0]:.7f}\n"
             f"radius_m = {radius_m:g}\n"
             "keep_core_m = 0\n")
    path.write_text(text)
    return path


def resolved_landmarks(theatre: sc.Theatre):
    from landmarks import load_landmarks, resolve_landmarks

    specs = load_landmarks(fixture.LANDMARKS)
    return resolve_landmarks(theatre, specs, fixture.MINI_OSM)


def constant_height(east: float, north: float) -> float:
    return fixture.GROUND


def has_key(table: dict, key: str) -> bool:
    node = table
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


def key_paths(value, prefix: str = "") -> set[str]:
    """Every key path of a TOML tree, descending into lists of tables."""
    paths: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            path = f"{prefix}{key}"
            paths.add(path)
            paths |= key_paths(item, path + ".")
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                paths |= key_paths(item, prefix)
    return paths


class ParseBoxTests(unittest.TestCase):
    def test_plain_box(self):
        box = dr.parse_box("51.025,6.895,chorweiler")
        self.assertEqual((box.name, box.lat, box.lon, box.control),
                         ("chorweiler", 51.025, 6.895, False))

    def test_control_suffix_is_removed_from_the_name(self):
        box = dr.parse_box("50.938,6.958,altstadt:control")
        self.assertEqual((box.name, box.control), ("altstadt", True))

    def test_name_may_contain_commas(self):
        box = dr.parse_box("50.7,7.1,Bonn, government quarter")
        self.assertEqual(box.name, "Bonn, government quarter")
        self.assertFalse(box.control)
        box = dr.parse_box("50.7,7.1,Bonn, government quarter:control")
        self.assertEqual((box.name, box.control),
                         ("Bonn, government quarter", True))

    def test_bad_specs_are_rejected(self):
        for spec in ("51.0,6.0", "lat,6.895,name", "51.0,6.895,",
                     "91.0,6.895,name", "51.0,181.0,name",
                     "51.0,6.895,:control"):
            with self.subTest(spec=spec), self.assertRaises(SystemExit):
                dr.parse_box(spec)


class CellSelectionTests(unittest.TestCase):
    def test_box_inside_one_cell(self):
        box = dr.Box("a", 0.0, 0.0, east=1000.0, north=1000.0)
        self.assertEqual(dr.cells_of_box(box, 2000.0, 2000.0), [(0, 0)])

    def test_box_on_a_tile_edge_crosses_four_cells(self):
        # The spec 0010 P4 fixture box: the 64 km tile edge at x = 0 and y = 0
        # is also a 2 km cell edge, so the box touches four cells in four tiles.
        box = dr.Box("edge", 0.0, 0.0, east=0.0, north=0.0)
        self.assertEqual(dr.cells_of_box(box, 2000.0, 2000.0),
                         [(-1, -1), (-1, 0), (0, -1), (0, 0)])

    def test_cell_aligned_box_takes_the_touched_cells_only(self):
        box = dr.Box("a", 0.0, 0.0, east=2000.0, north=2000.0)
        self.assertEqual(dr.cells_of_box(box, 2000.0, 2000.0),
                         [(0, 0), (0, 1), (1, 0), (1, 1)])

    def test_cell_rect_includes_the_decision_margin(self):
        self.assertEqual(dr.cell_rect((2, 3), 2000.0, 200.0),
                         (3800.0, 5800.0, 6200.0, 8200.0))


class BaselineTests(unittest.TestCase):
    def test_default_keys_are_absent_from_the_reference_era(self):
        # The only exception is the bridge-structure drop list, which the
        # reference era already had (R03 follow-up) and every later region
        # extends; it is a pure drop table, so it is stripped by default too.
        reference = tomllib.loads((ERA_ROOT / "normandy.toml").read_text())
        self.assertEqual(dr.present_keys(reference, dr.OPT_IN_KEYS),
                         ("bridges.drop_structures",))

    def test_every_region_key_is_covered_by_one_of_the_two_lists(self):
        # A new opt-in table added to an era file must be classified, or the
        # default baseline silently stops being "before the table existed".
        reference = key_paths(tomllib.loads((ERA_ROOT / "normandy.toml").read_text()))
        prefixes = dr.OPT_IN_KEYS + dr.EXTRA_OPT_IN_KEYS
        for path in sorted(ERA_ROOT.glob("*.toml")):
            extra = {key for key in key_paths(tomllib.loads(path.read_text()))
                     if key not in reference}
            uncovered = {key for key in extra
                         if not any(key == prefix or key.startswith(prefix + ".")
                                    for prefix in prefixes)}
            self.assertEqual(uncovered, set(), path.name)

    def test_every_listed_key_exists_somewhere(self):
        used = set()
        for path in ERA_ROOT.glob("*.toml"):
            used |= set(dr.present_keys(tomllib.loads(path.read_text()),
                                        dr.OPT_IN_KEYS + dr.EXTRA_OPT_IN_KEYS))
        self.assertEqual(used, set(dr.OPT_IN_KEYS + dr.EXTRA_OPT_IN_KEYS))

    def test_strip_removes_the_present_tables_and_nothing_else(self):
        era = sc.load_era("rheinland")
        baseline, keys = dr.strip_opt_in(era)
        present = dr.present_keys(era, keys)
        self.assertIn("drop.post_war_estates", present)
        for key in present:
            self.assertEqual(dr.present_keys(baseline, (key,)), ())
        for key in ("drop.modern_slabs", "bridges", "drop.max_levels",
                    "ghsl", "archetypes"):
            with self.subTest(key=key):
                self.assertTrue(has_key(baseline, key))
                self.assertTrue(has_key(era, key))       # original untouched

    def test_extra_keys_are_stripped_on_request(self):
        era = sc.load_era("rheinland")
        baseline, keys = dr.strip_opt_in(era, ("drop.modern_slabs",))
        self.assertIn("drop.modern_slabs", keys)
        self.assertEqual(dr.present_keys(baseline, ("drop.modern_slabs",)), ())
        self.assertEqual(dr.present_keys(baseline, ("drop.modern_halls",)),
                         ("drop.modern_halls",))

    def test_strip_ignores_absent_parents(self):
        self.assertEqual(dr.strip_keys({"drop": {}}, ("keep.military", "a.b.c")),
                         {"drop": {}})

    def test_era_by_name_and_by_path(self):
        era, label, path = dr.load_era_spec(None, "rheinland")
        self.assertEqual((label, path.name), ("rheinland", "rheinland.toml"))
        candidate = Path(tempfile.mkdtemp()) / "candidate.toml"
        candidate.write_text(path.read_text())
        era2, label2, path2 = dr.load_era_spec(str(candidate), "rheinland")
        self.assertEqual((label2, path2), ("candidate", candidate))
        self.assertEqual(bs.value_hash(era), bs.value_hash(era2))

    def test_missing_or_invalid_era_is_rejected(self):
        with self.assertRaises(SystemExit):
            dr.load_era_spec("no-such-era", "rheinland")
        path = Path(tempfile.mkdtemp()) / "broken.toml"
        path.write_text("region = 'x'\n")
        with self.assertRaises(SystemExit):
            dr.load_era_spec(str(path), "rheinland")


# ---------------------------------------------------------------------------
# Bucket cache, bucket decoding and the per-tile decisions vs the real build
# ---------------------------------------------------------------------------

class FixtureBuildCase(unittest.TestCase):
    """Build the golden fixture once per class (tiled, its own cache)."""

    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory(prefix="iron-skies-diagnose-")
        cls.addClassCleanup(cls._temp.cleanup)
        cls.root = Path(cls._temp.name)
        cls.theatre = fixture.fixture_theatre(cls.root)
        cls.bundle = cls.root / "bundle"
        cls.cache = cls.root / "cache"
        cls.manifest_path, cls.log = fixture.run_build(
            cls.theatre, cls.bundle, tiled=True, cache_dir=cls.cache)
        cls.manifest = json.loads(cls.manifest_path.read_text())

    def diagnose(self, boxes, **kwargs):
        kwargs.setdefault("tile_cache", self.cache)
        kwargs.setdefault("registry", ["fixture"])
        kwargs.setdefault("landmarks_file", fixture.LANDMARKS)
        kwargs.setdefault("ghsl_files", [])
        kwargs.setdefault("sample_height", constant_height)
        kwargs.setdefault("osm_file", fixture.MINI_OSM)
        with contextlib.redirect_stdout(io.StringIO()):
            return dr.diagnose(self.theatre, boxes, **kwargs)


class BucketCacheTests(FixtureBuildCase):
    def test_bucket_key_matches_the_cache_marker(self):
        # Drift guard: build_tiled's marker key and the tool's must stay equal
        # or every diagnosis re-reads the PBF, which is what the key exists for.
        marker = json.loads((self.cache / "buckets.done").read_text())
        regions = bs.region_entries(self.theatre, ["fixture"])
        key = dr.bucket_cache_key(
            self.theatre, self.cache, ghsl_files=[], sample_height=constant_height,
            landmarks_file=fixture.LANDMARKS, regions=regions)
        self.assertEqual(dr.bucket_marker_key(key), marker["key"])

    def test_reused_buckets_are_not_rewritten(self):
        marker = self.cache / "buckets.done"
        before = marker.read_bytes()
        report = self.diagnose([fixture_box()])
        self.assertTrue(report["buckets"]["reused"])
        self.assertEqual(marker.read_bytes(), before)

    def test_stale_cache_runs_the_bucket_pass(self):
        # A missing marker is "stale" exactly as for the build: pass 1 runs,
        # the marker is rewritten with the same key and the box counts do not
        # change. (The fixture's PBF is the mini extract; a real region's is
        # the pinned Geofabrik file.)
        before = self.diagnose([fixture_box()])
        markers = sorted(self.cache.glob("*.done"))
        marker = self.cache / "buckets.done"
        key = json.loads(marker.read_text())["key"]
        marker.unlink()
        after = self.diagnose([fixture_box()])
        self.assertTrue(before["buckets"]["reused"])
        self.assertFalse(after["buckets"]["reused"])
        self.assertEqual(after["boxes"][0]["keptAfter"],
                         before["boxes"][0]["keptAfter"])
        self.assertEqual(json.loads(marker.read_text())["key"], key)
        # Only the bucket marker and the log change: the tile markers are the
        # build's and a diagnosis never rewrites one.
        self.assertEqual(sorted(self.cache.glob("*.done")), markers)

    def test_windowed_bucket_read_equals_the_full_read(self):
        path = self.cache / "0_0.bucket"
        full = bs.read_bucket(path)
        windowed = dr.read_bucket_windows(path, [(-20000.0, -20000.0, 20000.0, 20000.0)])
        for key in ("buildings", "landuse", "places", "ways"):
            self.assertEqual(windowed[key], full[key], key)

    def test_window_drops_only_far_objects(self):
        path = self.cache / "0_0.bucket"
        full = bs.read_bucket(path)
        window = (-600.0, -600.0, 700.0, 700.0)
        windowed = dr.read_bucket_windows(path, [window])
        self.assertLess(len(windowed["buildings"]), len(full["buildings"]))
        self.assertTrue(windowed["buildings"])
        kept_ids = {item[1] for item in windowed["buildings"]}
        w, s, e, n = window
        for item in full["buildings"]:
            xs = [point[0] for point in item[3]]
            ys = [point[1] for point in item[3]]
            low = (min(xs), min(ys))
            high = (max(xs), max(ys))
            hits = low[0] <= e and high[0] >= w and low[1] <= n and high[1] >= s
            self.assertEqual(item[1] in kept_ids, hits, item[1])


class DecisionParityTests(FixtureBuildCase):
    def era_and_regions(self):
        era = sc.load_era("normandy")
        bs.prepare_era_sites(era, self.theatre)
        return era, bs.region_entries(self.theatre, ["fixture"])

    def test_footprint_decisions_match_a_real_build_tile(self):
        # The tool repeats build_tile's footprint sequence (build_structures.py
        # "Pass 2"); a change there must fail here instead of drifting silently.
        tile = (0, 0)
        payload = bs.read_bucket(self.cache / "0_0.bucket")
        era, regions = self.era_and_regions()
        rings = bs._landmark_rings(resolved_landmarks(self.theatre))
        defaults, roof_tags = bs.archetype_defaults(era)
        (self.root / "parity" / "cells").mkdir(parents=True, exist_ok=True)
        (self.root / "parity" / "blocks").mkdir(parents=True, exist_ok=True)
        with contextlib.redirect_stdout(io.StringIO()):
            partial = bs.build_tile(
                self.theatre, tile, payload, ghsl_files=[],
                sample_height=constant_height, era=era, defaults=defaults,
                roof_tags=roof_tags, out=self.root / "parity", regions=regions,
                landmark_rings=rings, cache_dir=self.cache)
            owned, kept = dr.footprint_decisions(
                self.theatre, tile, payload, era, regions, constant_height, [],
                rings)
        self.assertEqual(len(owned), partial["footprints"])
        self.assertEqual(len(kept), partial["kept"])
        self.assertLessEqual({fp.id for fp in kept}, {fp.id for fp in owned})

    def test_crop_does_not_change_a_decision(self):
        # The windowed payload is a subset of the bucket; every decision for a
        # footprint it keeps must be the full-tile decision.
        era, regions = self.era_and_regions()
        rings = bs._landmark_rings(resolved_landmarks(self.theatre))
        box = fixture_box()
        cells = dr.cells_of_box(box, 2000.0, self.theatre.cell_size)
        windows = [dr.cell_rect(cell, self.theatre.cell_size,
                                bs.TILE_DECISION_MARGIN_M) for cell in cells]
        path = self.cache / "0_0.bucket"
        full = bs.read_bucket(path)
        crop = dr.read_bucket_windows(path, windows)
        owned_full, kept_full = dr.footprint_decisions(
            self.theatre, (0, 0), full, era, regions, constant_height, [], rings)
        owned_crop, kept_crop = dr.footprint_decisions(
            self.theatre, (0, 0), crop, era, regions, constant_height, [], rings)
        full_state = dr.decision_map(owned_full, kept_full)
        crop_state = dr.decision_map(owned_crop, kept_crop)
        self.assertTrue(crop_state)
        self.assertEqual(crop_state,
                         {key: full_state[key] for key in crop_state})


class BuildAgreementTests(FixtureBuildCase):
    def test_after_kept_count_matches_the_built_cells_in_a_tile_edge_box(self):
        # The spec 0010 P4 gate: the "after" kept count of a box must equal
        # what the built bundle contains there. The box is centred on the
        # fixture origin, so it crosses the x = 0 and y = 0 64 km tile edges and
        # is served by all four tiles.
        box = fixture_box()
        report = self.diagnose([box], verify_bundle=self.bundle)
        result = report["boxes"][0]
        self.assertEqual(sorted(tuple(cell) for cell in result["cells"]),
                         [(-1, -1), (-1, 0), (0, -1), (0, 0)])
        self.assertEqual(len({bs.grid_tile("cell", *cell, self.theatre)
                              for cell in result["cells"]}), 4)

        w, s, e, n = box.rect(2000.0)
        size = float(self.manifest["cellSizeMeters"])
        ids = set()
        for entry in self.manifest["cells"]:
            x, y, records, _meshes, _lines = sc.decode_cell_full(
                (self.bundle / entry["file"]).read_bytes())
            for record in records:
                east, north = x * size + record.east, y * size + record.north
                if w <= east < e and s <= north < n:
                    ids.add(record.id >> 3)
        self.assertEqual(result["keptAfter"], len(ids))
        # 43 kept footprints in the fixture; the three at the 1.3 km farmstead
        # are outside every quadrant box, so 40 remain.
        self.assertEqual(result["keptAfter"], 40)
        for counts in result["verify"].values():
            self.assertEqual((counts["toolOnly"], counts["bundleOnly"]), (0, 0))

    def test_verify_reports_a_bundle_built_with_another_era(self):
        era_path = estate_era(self.root / "estate-era.toml")
        report = self.diagnose([fixture_box()], era_value=str(era_path),
                               verify_bundle=self.bundle)
        counts = report["boxes"][0]["verify"]
        self.assertTrue(any(entry["bundleOnly"] for entry in counts.values()))


class FixtureEraOverrideTests(FixtureBuildCase):
    def test_estate_circle_drops_the_fixture_and_is_attributed(self):
        era_path = estate_era(self.root / "estate-era.toml")
        report = self.diagnose([fixture_box(control=True)],
                               era_value=str(era_path))
        result = report["boxes"][0]
        self.assertLess(result["keptAfter"], result["keptBefore"])
        self.assertIn("estate", result["dropsAfter"])
        self.assertNotIn("estate", result["dropsBefore"])
        self.assertLess(result["percent"], 0.0)
        self.assertEqual(report["exit"], 1)            # control moved
        self.assertEqual(report["controls"]["failed"], ["centre"])

    def test_control_within_tolerance_passes(self):
        era_path = estate_era(self.root / "estate-era.toml")
        report = self.diagnose([fixture_box(control=True)],
                               era_value=str(era_path),
                               control_tolerance=100.0)
        self.assertEqual(report["exit"], 0)
        self.assertEqual(report["controls"]["failed"], [])

    def test_unchanged_control_is_zero(self):
        report = self.diagnose([fixture_box(control=True)])
        result = report["boxes"][0]
        self.assertEqual(result["percent"], 0.0)
        self.assertEqual(result["keptBefore"], result["keptAfter"])
        self.assertEqual(report["exit"], 0)

    def test_baseline_none_reports_the_current_era_only(self):
        report = self.diagnose([fixture_box()], baseline_value="none")
        result = report["boxes"][0]
        self.assertIsNone(report["baseline"])
        self.assertIsNone(result["keptBefore"])
        self.assertIsNone(result["percent"])
        self.assertGreater(result["keptAfter"], 0)

    def test_detail_rows_are_the_largest_changed_footprints(self):
        era_path = estate_era(self.root / "estate-era.toml")
        report = self.diagnose([fixture_box()], era_value=str(era_path), detail=2)
        rows = report["boxes"][0]["changed"]
        self.assertEqual(len(rows), 2)
        areas = [row["areaM2"] for row in rows]
        self.assertEqual(areas, sorted(areas, reverse=True))
        for row in rows:
            self.assertIn(row["after"], ("estate", "landmark"))
            self.assertTrue(row["before"].startswith("keep"))
            self.assertGreater(row["obb"]["lengthM"], 0.0)
            self.assertIsInstance(row["footprintId"], int)
            self.assertEqual(row["osmArea"], row["footprintId"] >> 3)

    def test_network_summary_counts_post_war_streets(self):
        era_path = estate_era(self.root / "estate-era.toml")
        report = self.diagnose([fixture_box()], era_value=str(era_path))
        network = report["boxes"][0]["network"]
        self.assertGreater(network["ways"], 0)
        self.assertGreater(network["kept"], 0)
        self.assertGreaterEqual(network["streetDrops"].get("fixture estate", 0), 3)

    def test_network_can_be_skipped(self):
        report = self.diagnose([fixture_box()], network=False)
        self.assertNotIn("network", report["boxes"][0])

    def test_osm_ways_and_osm_relations_are_stripped_and_attributed(self):
        # mini.osm contains way/2030 (church, kept by [keep]) and relation/3000
        # (a 2-outer-ring multipolygon building=yes). Listing them under [drop]
        # drops all 3 footprints against the stripped baseline and surfaces
        # way/relation ids and rings in --detail.
        text = (ERA_ROOT / "normandy.toml").read_text()
        text = text.replace(
            'landuse = ["retail", "commercial"]',
            'landuse = ["retail", "commercial"]\nosm_ways = [2030]\nosm_relations = [3000]',
            1,
        )
        era_path = self.root / "osm-drop-era.toml"
        era_path.write_text(text)
        report = self.diagnose([fixture_box()], era_value=str(era_path), detail=5)
        self.assertIn("drop.osm_ways", report["baseline"]["stripped"])
        self.assertIn("drop.osm_relations", report["baseline"]["stripped"])
        result = report["boxes"][0]
        self.assertEqual(result["keptAfter"], result["keptBefore"] - 3)
        self.assertEqual(result["dropsAfter"].get("osm_way"), 1)
        self.assertEqual(result["dropsAfter"].get("osm_relation"), 2)
        by_key = {(row["osmSource"], row["ring"]): row for row in result["changed"]}
        self.assertEqual(
            set(by_key),
            {("way/2030", 0), ("relation/3000", 0), ("relation/3000", 1)},
        )
        self.assertEqual(by_key[("way/2030", 0)]["after"], "osm_way")
        self.assertTrue(by_key[("way/2030", 0)]["before"].startswith("keep"))
        for ring in (0, 1):
            self.assertEqual(by_key[("relation/3000", ring)]["after"], "osm_relation")
            self.assertTrue(by_key[("relation/3000", ring)]["before"].startswith("keep"))


class ReportShapeTests(FixtureBuildCase):
    def test_report_is_stable_and_complete(self):
        first = self.diagnose([fixture_box(), fixture_box("second")])
        second = self.diagnose([fixture_box(), fixture_box("second")])
        self.assertEqual(first["boxes"], second["boxes"])
        self.assertEqual(first["era"]["label"], "normandy")
        self.assertEqual(first["baseline"]["label"],
                         "current minus opt-in tables")
        # The fixture era (normandy) has one listed key: the bridge-structure
        # drop list, which the reference era itself defines.
        self.assertEqual(first["baseline"]["stripped"],
                         ["bridges.drop_structures"])
        for key in ("generator", "theatre", "sizeMeters",
                    "controlTolerancePercent", "buckets", "controls",
                    "seconds", "timings", "peakRssMb", "exit"):
            self.assertIn(key, first)
        for key in ("name", "lat", "lon", "centre", "control", "cells",
                    "footprints", "keptBefore", "keptAfter", "delta",
                    "percent", "dropsBefore", "dropsAfter"):
            self.assertIn(key, first["boxes"][0])

    def test_box_outside_the_region_is_rejected(self):
        with self.assertRaises(SystemExit):
            self.diagnose([dr.Box(name="far", lat=0.0, lon=0.0)])

    def test_main_writes_json_and_returns_the_report_exit_code(self):
        report = self.diagnose([fixture_box(control=True)])
        out = self.root / "report.json"
        buffer = io.StringIO()
        with mock.patch.object(dr.sc, "load_theatre", return_value=self.theatre), \
                mock.patch.object(dr, "diagnose", return_value=report), \
                contextlib.redirect_stdout(buffer):
            code = dr.main(["--theatre", "fixture",
                            "--box", "%.6f,%.6f,centre:control"
                            % (ORIGIN_BOX[1], ORIGIN_BOX[0]),
                            "--json", str(out)])
        self.assertEqual(code, 0)
        self.assertTrue(out.is_file())
        written = json.loads(out.read_text())
        self.assertEqual(written["theatre"], "fixture")
        self.assertIn("control gate: ok", buffer.getvalue())
        self.assertIn("wrote ", buffer.getvalue())

        report["exit"] = 1
        with mock.patch.object(dr.sc, "load_theatre", return_value=self.theatre), \
                mock.patch.object(dr, "diagnose", return_value=report), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(dr.main(["--theatre", "fixture",
                                      "--box", "0,0,x"]), 1)

    def test_cli_requires_a_box(self):
        with contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as raised:
            dr.main(["--theatre", "rhine-ruhr-1944"])
        self.assertEqual(raised.exception.code, 2)

    def test_print_report_flags_a_failed_control(self):
        report = self.diagnose([fixture_box(control=True)])
        report["boxes"][0]["percent"] = -6.5
        report["controls"]["failed"] = ["centre"]
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            dr.print_report(report, colour=True)
        output = buffer.getvalue()
        self.assertIn("control gate: FAIL", output)
        self.assertIn("\x1b[31m", output)          # red control
        self.assertNotIn("\x1b[31m", dr.print_report.__name__)


if __name__ == "__main__":
    unittest.main()
