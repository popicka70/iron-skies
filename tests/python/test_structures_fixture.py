"""Offline end-to-end test of the world-structures builder (spec 0010 P6).

Runs the *real* ``tools/mapgen/build_structures.py`` pipeline on the hand-made
``tests/data/structures/mini.osm`` with an empty GHSL tile list and a constant
height sampler: no network, no PBF download, no GHSL tiles, no terrain files.
The fixture theatre is built directly (no ``load_theatre``) so it needs no
``meta.json`` either.

Run: python3 -m unittest discover -s tests/python
Needs numpy, shapely, osmium and rasterio; takes well under a second of work.

The expected numbers below were produced by a run of the builder and then
checked by hand against ``mini.osm`` (arithmetic in the comment on EXPECTED).
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import tomllib
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
sys.path.insert(0, str(ROOT / "tests" / "data" / "structures"))

import build_structures as bs  # noqa: E402
import check_structures as cs  # noqa: E402
import make_mini_osm as mini  # noqa: E402
import structures_common as sc  # noqa: E402

MINI_OSM = ROOT / "tests" / "data" / "structures" / "mini.osm"
MINI_A = ROOT / "tests" / "data" / "structures" / "mini_a.osm"
MINI_B = ROOT / "tests" / "data" / "structures" / "mini_b.osm"
NORMANDY_CONFIG = ROOT / "theatres" / "normandy-1944" / "structures.toml"

# Shared UTM 30N origin (playbook §3.1) and the fixture region bounds on the
# 8 km block grid; every fixture element lies within 1.5 km of the origin.
ORIGIN_E = 691506.364
ORIGIN_N = 5455241.9
BOUNDS_M = (-8000.0, -8000.0, 8000.0, 8000.0)
TIER = "A"
GROUND = 10.0

# --- expected manifest["counts"] -------------------------------------------
#
# Footprints (44) = 30 village houses + church + castle + barn + 2 farmstead
# houses + isolated house + supermarket + 1965 house + 4x4 shed + house in the
# retail polygon + 2 L-shaped buildings + 2 outer rings of the multipolygon.
# Kept 39 = 44 - 5 dropped:
#   ghsl             the isolated house 1.5 km from the village, no neighbour
#   modern:supermarket  building=supermarket is modern at any size
#   start_date       start_date=1965 is after the 1944 era
#   tiny             the 4x4 m shed is under the 25 m2 floor
#   landuse          the house inside landuse=retail (dropped before the mask,
#                    i.e. it would otherwise have survived as a village house)
# The narrow L (NOTCH_L_POINTS) is 576 m2 inside the 500 m village radius, so
# the era rules keep it.
# No density drops: the densest 100 m cell holds 4 houses (village cap 25); the
# narrow L shares its 100 m cell with one other house.
#
# Archetypes (39): house 33 = 30 village houses + the wide L + 2 relation rings;
# barn 2 = the farmstead barn + the narrow L (576 m2 in a village, rank <= 2, so
# the area > 500 m2 rule classifies it as barn); farmhouse 2 = the two plain
# houses of the farmstead (rural, kept by the cluster); church, church_tower
# (generated bell tower) and castle 1 each.
# Fits: 37 single-box footprints + 2 L-shapes with 2 boxes = "box": 37,
# "2box": 2. Everything fits, so no extruded meshes: meshes 0.
# Records 42 = 37 + 2 + 2 L parts + 1 generated church tower record.
# Block prisms 5 = the previous 4 (church 30x12 = 360 m2, castle 40x30 = 1200,
# wide L 26x10 + 8x12 = 356, barn 30x12 = 360) + the narrow L (two 40x8 arms =
# 576 m2; +4/-3 m merge buffer leaves 740 m2). The block builder keeps merged
# pieces of at least 300 m2. Every other kept building is smaller: the largest
# village house is 15x14 m, whose +-1 m net prism (17x16 = 272 m2) stays under
# that floor. The church tower is carried into the block as a record instead of
# a mesh.
# Lines 10 = 6 kept roads (primary, trunk->primary, bascule, 2 residential,
# 20 m residential bridge) + 4 kept rail ways (3 segments of the bridged line
# and the disused branch).
EXPECTED = {
    "footprints": 44,
    "kept": 39,
    "dropped": {
        "density": 0,
        "ghsl": 1,
        "landuse": 1,
        "modern:supermarket": 1,
        "start_date": 1,
        "tiny": 1,
    },
    "archetypes": {"barn": 2, "castle": 1, "church": 1, "church_tower": 1,
                   "farmhouse": 2, "house": 33},
    "fits": {"2box": 2, "box": 37},
    "records": 42,
    "meshes": 0,
    "blockMeshes": 5,
    "lines": 10,
}

# 15 ways carry highway/railway tags: 10 roads (primary, 2x residential,
# motorway, trunk+oneway, trunk, footway, tunnel, 2 bridge ways) and 5 rail ways
# (3 segments + tram + disused). Kept 10: primary, trunk, bascule, 2 residential,
# the 20 m residential bridge (minor 3, primary 3) and the 4 rail ways.
EXPECTED_NETWORK = {
    "ways": 15,
    "kept": 10,
    "kinds": {"minor": 3, "primary": 3, "rail": 4},
    "bridges": {"bascule": 1, "stone_arch": 1, "truss": 1},
    "dropped": {
        "drop:motorway": 1,
        "dual_carriageway": 1,
        "highway:footway": 1,
        "railway:tram": 1,
        "tunnel": 1,
    },
}

# One 2 km cell and one 8 km block: the whole fixture is in the north-east
# quadrant, well inside a single cell/block. Cell lines: 2 residential roads and
# the 20 m residential bridge (minor kinds go to cells). Block lines: 3 primary
# (the primary, the trunk and the bascule) + 4 rail. The block also holds the
# church tower record and the 5 merged prisms.
EXPECTED_CELLS = [
    {"x": 0, "y": 0, "file": "cells/c_0_0.bin", "records": 42, "meshes": 0, "lines": 3},
]
EXPECTED_BLOCKS = [
    {"x": 0, "y": 0, "file": "blocks/b_0_0.bin", "records": 1, "meshes": 5, "lines": 7},
]

# Multipolygon building: two separate outer rings in one relation, centred at
# these local metres. Cell 0,0 has its south-west corner at the local origin,
# so the box centres are also the record positions the builder writes.
WING_CENTRES = ((150.0, 420.0), (150.0, 455.0))


def fixture_theatre(lock_dir: Path) -> sc.Theatre:
    """A structures-only theatre that needs no terrain meta.json or lock file."""
    config = tomllib.loads(NORMANDY_CONFIG.read_text())
    config.update({
        "era": "normandy",
        "cell_size_m": 2000,
        "block_size_m": 8000,
        "region": {"bounds_m": list(BOUNDS_M), "tier": TIER},
    })
    return sc.Theatre(
        id="fixture",
        crs=sc.CRS,
        origin_e=ORIGIN_E,
        origin_n=ORIGIN_N,
        bounds_m=BOUNDS_M,
        tier=TIER,
        config=config,
        lock_path=lock_dir / "structures.lock.json",
    )


def run_build(theatre: sc.Theatre, out_dir: Path,
              osm_file=MINI_OSM) -> tuple[Path, str]:
    """Run the real builder on the fixture; return its manifest path and log.

    The golden numbers are asserted below; the captured progress log is kept on
    the test class for debugging a failure.
    """
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        bs.build(theatre, None, osm_file=osm_file, ghsl_files=[],
                 sample_height=lambda east, north: GROUND, out_dir=out_dir,
                 registry=["fixture"])
    return out_dir / "manifest.json", buffer.getvalue()


def decode_records(manifest: dict, root: Path, product: str):
    """[(record, world east, world north)] for a manifest product."""
    size = float(manifest["cellSizeMeters"] if product == "cells"
                 else manifest["blockSizeMeters"])
    records = []
    for entry in manifest[product]:
        x, y, cell_records, _meshes, _lines = sc.decode_cell_full(
            (root / entry["file"]).read_bytes())
        for record in cell_records:
            records.append((record, x * size + record.east,
                            y * size + record.north))
    return records


class FixtureBuildTests(unittest.TestCase):
    """Build mini.osm once and assert the golden numbers."""

    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory(prefix="iron-skies-fixture-")
        cls.addClassCleanup(cls._temp.cleanup)
        cls.temp = Path(cls._temp.name)
        cls.theatre = fixture_theatre(cls.temp)
        cls.out = cls.temp / "bundle"
        cls.manifest_path, cls.build_log = run_build(cls.theatre, cls.out)
        cls.manifest = json.loads(cls.manifest_path.read_text())

    def test_checker_finds_no_issues(self):
        self.assertEqual(cs.check(self.manifest_path), [])

    def test_manifest_identity(self):
        manifest = self.manifest
        self.assertEqual(manifest["theatre"], "fixture")
        self.assertEqual(manifest["crs"], "EPSG:32630")
        self.assertEqual(manifest["origin"], {"easting": ORIGIN_E, "northing": ORIGIN_N})
        self.assertEqual(manifest["boundsMeters"], list(BOUNDS_M))
        self.assertEqual(manifest["tier"], TIER)
        self.assertEqual(manifest["registry"], ["fixture"])
        self.assertEqual(manifest["era"], "normandy")
        # No lock file for the fixture theatre: sources are empty, attribution
        # still comes from the (copied) Normandy config.
        self.assertEqual(manifest["sources"], {})
        self.assertTrue(any("OpenStreetMap" in a for a in manifest["attribution"]))

    def test_counts(self):
        counts = self.manifest["counts"]
        for key, expected in EXPECTED.items():
            with self.subTest(count=key):
                self.assertEqual(counts[key], expected)
        for key, expected in EXPECTED_NETWORK.items():
            with self.subTest(network=key):
                self.assertEqual(counts["network"][key], expected)

    def test_cell_and_block_files(self):
        for product, expected in (("cells", EXPECTED_CELLS), ("blocks", EXPECTED_BLOCKS)):
            entries = self.manifest[product]
            self.assertEqual(len(entries), len(expected), product)
            for entry, want in zip(entries, expected):
                with self.subTest(product=product, cell=want["file"]):
                    self.assertEqual({k: entry[k] for k in want}, want)
                    self.assertTrue((self.out / entry["file"]).is_file())

    def test_record_ids_are_unique_per_product(self):
        # The L2 block cells carry world-space copies of L1 records (the church
        # tower) on purpose — same feature, two distance bands — so uniqueness
        # holds within the cell product and within the block product, and every
        # block record id also exists in a cell.
        cells = decode_records(self.manifest, self.out, "cells")
        blocks = decode_records(self.manifest, self.out, "blocks")
        cell_ids = [record.id for record, _, _ in cells]
        block_ids = [record.id for record, _, _ in blocks]
        self.assertEqual(len(set(cell_ids)), len(cell_ids))
        self.assertEqual(len(set(block_ids)), len(block_ids))
        self.assertLessEqual(set(block_ids), set(cell_ids))

    def test_multipolygon_rings_get_distinct_ids(self):
        cells = decode_records(self.manifest, self.out, "cells")
        found = []
        for east, north in WING_CENTRES:
            hits = [(record, we, wn) for record, we, wn in cells
                    if abs(we - east) < 1.0 and abs(wn - north) < 1.0]
            self.assertEqual(len(hits), 1, f"one record at {east},{north}")
            found.append(hits[0][0])
        first, second = found
        # id = area id x 8 + outer ring, record = footprint id x 8 + part.
        self.assertNotEqual(first.id, second.id)
        self.assertNotEqual(first.id >> 3, second.id >> 3)   # two footprints
        self.assertEqual(first.id >> 6, second.id >> 6)      # one OSM area

    def test_notch_l_area_is_covered_by_a_block_prism(self):
        # The narrow L's centroid lies in its own notch, so the block builder
        # must use representative_point() for membership weighting; otherwise
        # the merged piece gets weight 0 and is skipped (the L2 notch bug).
        from shapely.geometry import Polygon
        from shapely.ops import unary_union

        footprint = Polygon(mini.NOTCH_L_POINTS)
        self.assertFalse(footprint.contains(footprint.centroid))
        self.assertTrue(footprint.contains(footprint.representative_point()))

        size = float(self.manifest["blockSizeMeters"])
        triangles = []
        for entry in self.manifest["blocks"]:
            _x, _y, _records, meshes, _lines = sc.decode_cell_full(
                (self.out / entry["file"]).read_bytes())
            ox, oy = entry["x"] * size, entry["y"] * size
            for mesh in meshes:
                flat = [point for ring in mesh.rings for point in ring]
                for tri in mesh.triangles:
                    triangles.append(Polygon(
                        [(ox + flat[i][0], oy + flat[i][1]) for i in tri]))
        self.assertTrue(triangles)
        covered = footprint.intersection(unary_union(triangles)).area / footprint.area
        self.assertGreaterEqual(covered, 0.95,
                                f"notch L coverage by block prisms {covered:.3f}")

    def test_network_line_flags(self):
        lines = []
        for product in ("cells", "blocks"):
            for entry in self.manifest[product]:
                _x, _y, _records, _meshes, product_lines = sc.decode_cell_full(
                    (self.out / entry["file"]).read_bytes())
                lines.extend(product_lines)
        self.assertEqual(len(lines), EXPECTED["lines"])
        # 3 bridge ways: 20 m residential -> stone arch, 60 m rail -> truss,
        # bascule -> bascule; the other 7 lines are plain road/rail.
        self.assertEqual(dict(Counter(sc.BRIDGES[line.bridge] for line in lines)),
                         {"none": 7, "stone_arch": 1, "truss": 1, "bascule": 1})
        disused = [line for line in lines if line.flags & sc.LINE_DISUSED]
        self.assertEqual(len(disused), 1)                       # railway=disused
        self.assertEqual(sc.LINE_KINDS[disused[0].kind], "rail")
        movable = [line for line in lines if line.flags & sc.LINE_MOVABLE]
        self.assertEqual(len(movable), 1)                       # bascule
        self.assertEqual(sc.BRIDGES[movable[0].bridge], "bascule")

    def test_empty_ghsl_list_is_an_all_zero_mask(self):
        fractions = bs.ghsl_fraction(self.theatre, [], [-1000.0, 0.0, 1500.0],
                                     [-1000.0, 0.0, 1500.0])
        self.assertFalse(fractions.any())

    def test_build_is_reproducible(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
            other = Path(name) / "bundle"
            other_manifest, _log = run_build(self.theatre, other)
            self.assertEqual(cs.digest(self.manifest_path)[0],
                             cs.digest(other_manifest)[0])

    def test_multi_extract_dedupe_matches_single_extract(self):
        # mini_a is a prefix and mini_b a suffix of the fixture's buildings; both
        # carry every road/rail way, the multipolygon and the village node. Read
        # in either order the builder must keep the first occurrence of each
        # object and produce the single-extract bundle byte for byte.
        want = cs.digest(self.manifest_path)[0]
        for order in ([MINI_A, MINI_B], [MINI_B, MINI_A]):
            with self.subTest(order=[path.name for path in order]), \
                    tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
                out = Path(name) / "bundle"
                manifest_path, _log = run_build(self.theatre, out, osm_file=order)
                self.assertEqual(cs.digest(manifest_path)[0], want)


if __name__ == "__main__":
    unittest.main()
