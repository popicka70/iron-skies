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
import hashlib
import io
import json
import math
import sys
import tempfile
import tomllib
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
sys.path.insert(0, str(ROOT / "tests" / "data" / "structures"))

import build_structures as bs  # noqa: E402
import check_structures as cs  # noqa: E402
import landmarks as lm  # noqa: E402
import make_mini_osm as mini  # noqa: E402
import structures_common as sc  # noqa: E402
from structures_fixture_content import assert_reference_bytes  # noqa: E402

MINI_OSM = ROOT / "tests" / "data" / "structures" / "mini.osm"
MINI_A = ROOT / "tests" / "data" / "structures" / "mini_a.osm"
MINI_B = ROOT / "tests" / "data" / "structures" / "mini_b.osm"
MINI_POLY = ROOT / "tests" / "data" / "structures" / "mini.poly"
LANDMARKS = ROOT / "tests" / "data" / "structures" / "landmarks.toml"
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
# Footprints (53) = 30 village houses + church + castle + barn + 2 farmstead
# houses + isolated house + supermarket + 1965 house + 4x4 shed + house in the
# retail polygon + 2 L-shaped buildings + 2 outer rings of the multipolygon
# + 2 houses covered by the manual landmark church (see make_mini_osm
# MANUAL_CHURCH_HOUSES; added for spec 0009 step 13a so a landmark can suppress
# kept generic records) + 4 houses straddling x = 0 (the spec 0010 P4a
# tile-edge fixture: two 50 m-apart pairs, one above and one below y = 0, so
# the fixture touches all four 64 km tiles) + the spec 0010 P4a follow-up
# zigzag footprint whose unsimplified centroid is west of x = 0 and whose
# simplify(0.3) centroid is east (TILE_EDGE_ZIGZAG_POINTS) + the two modern-era
# fixtures (a 70 x 12 m apartment bar dropped by `modern_slabs`, and a
# 2,750 m2 building=yes hall in landuse=industrial dropped by `modern_halls`).
# Kept 43 = 53 - 10 dropped:
#   ghsl             the isolated house 1.5 km from the village, no neighbour
#   modern:supermarket  building=supermarket is modern at any size
#   start_date       start_date=1965 is after the 1944 era
#   tiny             the 4x4 m shed is under the 25 m2 floor
#   landuse          the house inside landuse=retail (dropped before the mask,
#                    i.e. it would otherwise have survived as a village house)
#   slab             the 70 x 12 m apartment bar (no city/town core in the fixture)
#   halls            the 2,750 m2 hall in landuse=industrial
#   landmark (3)     the castle way itself plus the two houses under the manual
#                    church plan: their centroids lie inside a replace_generic
#                    landmark ring, so they are suppressed before records.
# The narrow L (NOTCH_L_POINTS) is 576 m2 inside the 500 m village radius, so
# the era rules keep it.
# No density drops: the densest 100 m cell holds 4 houses (village cap 25); the
# narrow L shares its 100 m cell with one other house.
#
# Archetypes (43 + 1 generated tower): house 38 = 30 village houses + the wide
# L + 2 relation rings + 2 manual-church houses - the 2 suppressed ones + the 4
# tile-edge houses + the zigzag ownership house; barn 2 = the farmstead barn +
# the narrow L (576 m2 in a village, rank <= 2, so the area > 500 m2 rule
# classifies it as barn); farmhouse 2 = the two plain houses of the farmstead
# (rural, kept by the cluster); church and church_tower (generated bell tower)
# 1 each. castle is absent: the only castle footprint was the landmark's own
# generic way, suppressed by replace_generic (before step 13a it was the lone
# castle archetype). The slab and hall are dropped before classification, so
# they add nothing here.
# Fits: 43 kept footprints = 41 single-box + 2 L-shapes with 2 boxes, i.e.
# "box": 41, "2box": 2. Everything fits, so no extruded meshes: meshes 0.
# Records 46 = 41 box records + 2x2 L parts + 1 generated church tower record.
# Block prisms 4: the castle's 1,200 m2 prism is suppressed; every other kept
# building is too small (the tile-edge houses' +-1 m net prism is 12x10 = 120
# m2, and the zigzag house's is 12x7 = 84 m2, under the 300 m2 floor). The
# church tower is carried into the block as a record instead of a mesh.
# Lines 11 = 7 kept roads (primary, trunk->primary, bascule, 3 residential
# including the tile-edge road, 20 m residential bridge) + 4 kept rail ways
# (3 segments of the bridged line and the disused branch).
# Landmarks 2 = the OSM castle and the manual church (spec 0009 step 13a).
EXPECTED = {
    "footprints": 53,
    "kept": 43,
    "dropped": {
        "density": 0,
        "ghsl": 1,
        "halls": 1,
        "landmark": 3,
        "landuse": 1,
        "modern:supermarket": 1,
        "slab": 1,
        "start_date": 1,
        "tiny": 1,
    },
    "archetypes": {"barn": 2, "church": 1, "church_tower": 1,
                   "farmhouse": 2, "house": 38},
    "fits": {"2box": 2, "box": 41},
    "records": 46,
    "meshes": 0,
    "blockMeshes": 4,
    "lines": 11,
    "landmarks": 2,
}

# 18 ways carry highway/railway tags: 13 roads (primary, 3x residential,
# motorway, trunk+oneway, trunk, footway, tunnel, 2 bridge ways plus the
# post-war bridge deck whose date comes from its enclosing man_made=bridge
# area and the cable-stayed deck that inherits its modern structure from the
# area) and 5 rail ways (3 segments + tram + disused). Kept 11: primary, trunk,
# bascule, 3 residential, the 20 m residential bridge (minor 4, primary 3) and
# the 4 rail ways; the two post-war decks are dropped as start_date and
# bridge:cable-stayed.
EXPECTED_NETWORK = {
    "ways": 18,
    "kept": 11,
    "kinds": {"minor": 4, "primary": 3, "rail": 4},
    "bridges": {"bascule": 1, "stone_arch": 1, "truss": 1},
    "dropped": {
        "bridge:cable-stayed": 1,
        "drop:motorway": 1,
        "dual_carriageway": 1,
        "highway:footway": 1,
        "railway:tram": 1,
        "start_date": 1,
        "tunnel": 1,
    },
}

# Four 2 km cells and four 8 km blocks: the tile-edge fixture puts one house in
# each quadrant around the origin. Cell 0,0 keeps the village, the zigzag
# ownership house and the tile-edge road (4 minor lines: 2 old residential, the
# 20 m bridge and the edge road). The three other cells each hold one tile-edge
# house; their blocks hold the footprints but no prism (too small) or line.
EXPECTED_CELLS = [
    {"x": -1, "y": -1, "file": "cells/c_-1_-1.bin", "records": 1, "meshes": 0, "lines": 0},
    {"x": -1, "y": 0, "file": "cells/c_-1_0.bin", "records": 1, "meshes": 0, "lines": 0},
    {"x": 0, "y": -1, "file": "cells/c_0_-1.bin", "records": 1, "meshes": 0, "lines": 0},
    {"x": 0, "y": 0, "file": "cells/c_0_0.bin", "records": 43, "meshes": 0, "lines": 4},
]
EXPECTED_BLOCKS = [
    {"x": -1, "y": -1, "file": "blocks/b_-1_-1.bin", "records": 0, "meshes": 0, "lines": 0},
    {"x": -1, "y": 0, "file": "blocks/b_-1_0.bin", "records": 0, "meshes": 0, "lines": 0},
    {"x": 0, "y": -1, "file": "blocks/b_0_-1.bin", "records": 0, "meshes": 0, "lines": 0},
    {"x": 0, "y": 0, "file": "blocks/b_0_0.bin", "records": 1, "meshes": 4, "lines": 7},
]

# Multipolygon building: two separate outer rings in one relation, centred at
# these local metres. Cell 0,0 has its south-west corner at the local origin,
# so the box centres are also the record positions the builder writes.
WING_CENTRES = ((150.0, 420.0), (150.0, 455.0))


def fixture_theatre(lock_dir: Path, *, region_id: str = "fixture",
                    ownership: str | None = None) -> sc.Theatre:
    """A structures-only theatre that needs no terrain meta.json or lock file."""
    config = tomllib.loads(NORMANDY_CONFIG.read_text())
    region = {"bounds_m": list(BOUNDS_M), "tier": TIER}
    if ownership is not None:
        region["ownership"] = ownership
    config.update({
        "era": "normandy",
        "cell_size_m": 2000,
        "block_size_m": 8000,
        "region": region,
    })
    return sc.Theatre(
        id=region_id,
        crs=sc.CRS,
        origin_e=ORIGIN_E,
        origin_n=ORIGIN_N,
        bounds_m=BOUNDS_M,
        tier=TIER,
        config=config,
        lock_path=lock_dir / "structures.lock.json",
    )


def pin_poly(theatre: sc.Theatre, cache: Path, source: Path = MINI_POLY) -> None:
    """Put a pinned outline in the fixture cache and lock file."""
    import shutil

    target = cache / "poly" / "france.poly"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    theatre.lock_path.write_text(json.dumps({"poly": [{
        "region": "europe/france",
        "file": "france.poly",
        "sha256": sc.sha256_file(target),
        "bytes": target.stat().st_size,
    }]}, indent=2, sort_keys=True) + "\n")


def write_local_poly(path: Path, points) -> None:
    """Write a Geofabrik-style .poly ring from local-metre fixture points."""
    from rasterio.warp import transform

    xs = [ORIGIN_E + east for east, _ in points]
    ys = [ORIGIN_N + north for _, north in points]
    lons, lats = transform(sc.CRS, "EPSG:4326", xs, ys)
    lines = ["local", "1"]
    lines.extend(f"    {lon:.7f}    {lat:.7f}" for lon, lat in zip(lons, lats))
    lines.extend(["END", "END", ""])
    path.write_text("\n".join(lines))


def run_build(theatre: sc.Theatre, out_dir: Path,
              osm_file=MINI_OSM, *, tiled: bool = False,
              cache_dir: Path | None = None, workers: int = 1,
              force: bool = False, era_override: dict | None = None,
              prune_buckets: bool = False,
              max_rss_gib: float = bs.DEFAULT_MAX_RSS_GIB,
              registry: list[str] | None = None,
              landmarks_file: Path | None = None,
              ghsl_files: list[Path] | None = None,
              sample_height=None) -> tuple[Path, str]:
    """Run the real builder on the fixture; return its manifest path and log.

    The landmark file is always passed: spec 0009 step 13a makes landmarks part
    of the golden bundle (they suppress three generic footprints).
    """
    buffer = io.StringIO()
    sampler = (lambda east, north: GROUND) if sample_height is None else sample_height
    with contextlib.redirect_stdout(buffer):
        bs.build(theatre, None, osm_file=osm_file,
                 ghsl_files=[] if ghsl_files is None else ghsl_files,
                 sample_height=sampler,
                 out_dir=out_dir,
                 registry=registry or ["fixture"],
                 landmarks_file=landmarks_file or LANDMARKS,
                 tiled=tiled, tile_cache_dir=cache_dir, workers=workers,
                 force=force, era_override=era_override,
                 prune_buckets=prune_buckets, max_rss_gib=max_rss_gib)
    return out_dir / "manifest.json", buffer.getvalue()


def read_build_log(cache_dir: Path) -> list[dict]:
    """The JSONL build log of a tiled fixture run."""
    return [json.loads(line) for line in
            (cache_dir / "build-log.jsonl").read_text().splitlines()]


class HeightSampler:
    """A fixture height sampler whose ``describe()`` keys the tile cache."""

    def __init__(self, version: str):
        self.version = version

    def __call__(self, east: float, north: float) -> float:
        return GROUND

    def describe(self) -> str:
        return self.version


def manual_landmark(slug: str, kind: str, east: float, north: float, *,
                    heading: float = 90.0, length: float = 20.0,
                    width: float = 10.0, height: float = 20.0,
                    replace_generic: bool = True,
                    style: str | None = None) -> str:
    """One ``[[landmark]]`` TOML entry at fixture-local metres."""
    lon, lat = mini.project([(east, north)])[0]
    flag = "true" if replace_generic else "false"
    lines = [
        "", "[[landmark]]", f'id = "{slug}"', f'name = "{slug}"',
        f'kind = "{kind}"', 'source = "manual"',
        f"lat = {lat:.7f}", f"lon = {lon:.7f}",
        f"heading_deg = {heading}", f"length_m = {length}",
        f"width_m = {width}", f"height_m = {height}",
        f"replace_generic = {flag}",
    ]
    if style is not None:
        lines.append(f'style = "{style}"')
    return "\n".join(lines) + "\n"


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


class ProceduralFillTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="iron-skies-fill-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.theatre = fixture_theatre(self.root)
        self.era = sc.load_era("normandy")
        self.osm = self.root / "district.osm"
        self.landmarks = self.root / "absent.toml"
        self.fixture = mini.Fixture()

    def build(self, label, **kwargs):
        self.osm.write_text(self.fixture.xml())
        path, _ = run_build(self.theatre, self.root / label, self.osm,
                            era_override=self.era, landmarks_file=self.landmarks,
                            cache_dir=self.root / f"{label}-cache", **kwargs)
        manifest = json.loads(path.read_text())
        records = decode_records(manifest, path.parent, "cells")
        fill = [(r, x, y) for r, x, y in records if r.flags & sc.FLAG_PROCEDURAL]
        self.assertEqual(cs.check(path), [])
        self.assertEqual(manifest["counts"].get("procedural", 0), len(fill))
        return path, fill

    def test_dropped_district_preserves_exclusions_and_is_reproducible(self):
        from shapely.geometry import box
        from diagnose_rules import bundle_cell_ids, load_bundle_cells

        self.era["fill"] = {"mode": "dropped", "fill_after": ["estates", "levels"]}
        sites = []
        for x, enabled in [(-265, True), (265, False)]:
            lon, lat = mini.project([(x, 100)])[0]
            sites.append({"name": str(x), "lat": lat, "lon": lon,
                          "radius_m": 250, "fill": enabled})
        self.era["drop"]["post_war_estates"] = {"site": sites}
        self.fixture.way([(-520, 100), (520, 100)], {"highway": "residential"})
        for x in range(-500, 500, 20):
            self.fixture.ring(mini.rect(x, 118, 10, 10),
                              {"building": "apartments", "building:levels": "8"})
        blockers = [
            (-440, {"natural": "water"}),
            (-365, {"leisure": "park"}),
            (-215, {"landuse": "industrial"}),
            (-140, {"building": "house", "start_date": "1910"}),
        ]
        for x, tags in blockers:
            self.fixture.ring(mini.rect(x, 100, 27, 70), tags)
        self.fixture.way([(-285, 55), (-285, 145)], {"railway": "tram"})
        self.fixture.way([(-65, 55), (-65, 145)], {"waterway": "stream"})
        one, fill = self.build("one", tiled=True, workers=1)
        two, _ = self.build("two", tiled=True, workers=2)
        single, _ = self.build("single")
        self.assertEqual(cs.digest(one), cs.digest(two))
        self.assertEqual(cs.digest(one), cs.digest(single))
        self.assertEqual(len(bundle_cell_ids(one.parent, load_bundle_cells(one.parent),
                                            (-1, 0))), 1)
        self.assertGreater(len(fill), 10)
        self.assertTrue(any(y < 100 for _, _, y in fill))
        self.assertTrue(any(y > 100 for _, _, y in fill))
        excluded = [box(x - 12, 68, x + 12, 132) for x, _ in blockers]
        excluded += [box(x - 4.9, 56, x + 4.9, 144) for x in (-285, -65)]
        plots = []
        for record, x, y in fill:
            self.assertLess(x, -15)  # no fill in the rubble district
            self.assertGreater(abs(y - 100), 8)
            self.assertLess(abs(y - 100), 16)
            self.assertIn(record.eave, (3.5, 6.5))
            plot = bs.box_polygon(bs.Box(x, y, record.length, record.width, record.yaw))
            self.assertFalse(any(plot.intersects(area) for area in excluded + plots))
            plots.append(plot)

        self.era["fill"]["max_cell_triangles"] = 28  # room for two gabled houses total
        _, limited = self.build("limited", tiled=True)
        self.assertEqual(len(limited), 1)

    def test_perimeter_blocks_fill_all_edges_and_keep_a_courtyard(self):
        from shapely.geometry import Point, box
        from shapely.ops import unary_union

        self.era["fill"] = {"mode": "dropped", "fill_after": ["estates"],
                            "frontage_m": [8, 12], "setback_m": [1, 2],
                            "block_coverage": 0.46, "keep_estate_streets": True}
        lon, lat = mini.project([(150, 150)])[0]
        self.era["drop"]["post_war_estates"] = {
            "site": [{"name": "grid", "lat": lat, "lon": lon, "radius_m": 200}]}
        for i in (100, 180, 260):
            tags = {"highway": "residential"}
            self.fixture.way([(90, i), (270, i)], tags)
            self.fixture.way([(i, 90), (i, 270)], tags)
        for x in range(110, 260, 20):
            for y in range(110, 260, 20):
                self.fixture.ring(mini.rect(x, y, 12, 12), {"building": "apartments"})

        one, fill = self.build("block-one", tiled=True, workers=1)
        two, _ = self.build("block-two", tiled=True, workers=2)
        single, _ = self.build("block-single")
        self.assertEqual(cs.digest(one), cs.digest(two))
        self.assertEqual(cs.digest(one), cs.digest(single))
        block = box(100, 100, 180, 180)
        plots = [bs.box_polygon(bs.Box(x, y, r.length, r.width, r.yaw))
                 for r, x, y in fill if block.contains(Point(x, y))]
        fabric = unary_union(plots)
        self.assertAlmostEqual(fabric.area / block.area, 0.46, delta=0.115)
        for x, y in ((140, 109), (109, 140), (140, 171), (171, 140),
                     (111, 111), (169, 111), (169, 169), (111, 169)):
            self.assertLess(fabric.distance(Point(x, y)), 8)
        self.assertGreater(box(130, 130, 150, 150).difference(fabric).area, 220)

    def test_historic_landuse_opt_in_does_not_override_park_or_expand_region(self):
        from shapely.geometry import box

        lon, lat = mini.project([(130, 100)])[0]
        self.era["drop"]["landuse"] = ["commercial", "retail"]
        self.era["fill"] = {"mode": "dropped", "landuse_sites": [
            {"name": "historic market", "lat": lat, "lon": lon, "radius_m": 120}]}
        self.fixture.way([(10, 100), (470, 100)], {"highway": "residential"})
        self.fixture.ring(mini.rect(240, 100, 450, 130), {"landuse": "commercial"})
        self.fixture.ring(mini.rect(150, 100, 45, 65), {"leisure": "park"})
        for x in range(30, 450, 20):
            self.fixture.ring(mini.rect(x, 120, 10, 10), {"building": "apartments"})
        _, fill = self.build("historic-market", tiled=True)
        self.assertGreater(len(fill), 5)
        park = box(128, 68, 172, 132)
        for record, x, y in fill:
            self.assertLess(x, 250)
            self.assertFalse(bs.box_polygon(
                bs.Box(x, y, record.length, record.width, record.yaw)).intersects(park))

    def test_sparse_requires_a_place_and_a_footprint_deficit(self):
        import numpy as np
        import rasterio
        from rasterio.transform import from_origin
        from rasterio.warp import transform

        self.era["fill"] = {"mode": "sparse"}
        self.fixture.node(*mini.project([(200, 100)])[0], {"place": "village"})
        self.fixture.way([(5, 100), (1100, 100)], {"highway": "residential"})
        # >20% of the GHSL 50% built area, even though the kept building
        # does not itself obstruct either frontage row.
        self.fixture.ring(mini.rect(250, 155, 70, 40), {"building": "house"})
        self.fixture.ring(mini.rect(250, 45, 70, 40), {"building": "house"})
        # Two overlapping mapped outlines cover 744 m², not 1,440 m².
        for x in (448, 449):
            self.fixture.ring(mini.rect(x, 155, 30, 24), {"building": "house"})
        mx, my = transform(sc.CRS, bs.GHSL_CRS, [ORIGIN_E], [ORIGIN_N])
        raster = self.root / "ghsl.tif"
        profile = dict(driver="GTiff", width=30, height=30, count=1, dtype="uint16",
                       crs=bs.GHSL_CRS, transform=from_origin(mx[0] - 1500,
                                                             my[0] + 1500, 100, 100))
        with rasterio.open(raster, "w", **profile) as dst:
            dst.write(np.full((30, 30), 5000, dtype=np.uint16), 1)
        _, fill = self.build("sparse", tiled=True, ghsl_files=[raster])
        self.assertTrue(any(300 < x < 650 for _, x, _ in fill))
        self.assertTrue(any(400 < x < 500 and y > 100 for _, x, y in fill))
        self.assertTrue(all(x < 700 and not 200 <= x < 300 for _, x, _ in fill))

        with rasterio.open(raster, "r+") as dst:
            dst.write(np.full((30, 30), 2000, dtype=np.uint16), 1)
        _, low = self.build("low", tiled=True, ghsl_files=[raster])
        self.assertFalse(low)

    def test_site_block_coverage_and_plot_gap(self):
        from shapely.geometry import Point, box
        from shapely.ops import unary_union

        lon_lo, lat_lo = mini.project([(150, 150)])[0]
        lon_hi, lat_hi = mini.project([(450, 150)])[0]
        self.era["fill"] = {
            "mode": "dropped", "fill_after": ["estates"],
            "frontage_m": [10, 14], "depth_m": [12, 16],
            "setback_m": [0.8, 1.4], "plot_gap_m": [0.5, 1.0],
            "block_coverage": 0.50, "keep_estate_streets": True,
        }
        self.era["drop"]["post_war_estates"] = {"site": [
            {"name": "low-density", "lat": lat_lo, "lon": lon_lo,
             "radius_m": 120, "block_coverage": 0.34},
            {"name": "high-density", "lat": lat_hi, "lon": lon_hi,
             "radius_m": 120, "block_coverage": 0.62},
        ]}
        for ox in (100, 400):
            for i in (0, 80):
                self.fixture.way([(ox - 10, 100 + i), (ox + 90, 100 + i)], {"highway": "residential"})
                self.fixture.way([(ox + i, 90), (ox + i, 190)], {"highway": "residential"})
            for x in range(ox + 15, ox + 75, 20):
                for y in range(115, 175, 20):
                    self.fixture.ring(mini.rect(x, y, 12, 12), {"building": "apartments"})

        one, fill = self.build("site-cov-1", tiled=True, workers=1)
        two, _ = self.build("site-cov-2", tiled=True, workers=2)
        single, _ = self.build("site-cov-s")
        self.assertEqual(cs.digest(one), cs.digest(two))
        self.assertEqual(cs.digest(one), cs.digest(single))

        blk_lo = box(100, 100, 180, 180)
        blk_hi = box(400, 100, 480, 180)
        cov_lo = unary_union([bs.box_polygon(bs.Box(x, y, r.length, r.width, r.yaw))
                              for r, x, y in fill if blk_lo.contains(Point(x, y))]).area / blk_lo.area
        cov_hi = unary_union([bs.box_polygon(bs.Box(x, y, r.length, r.width, r.yaw))
                              for r, x, y in fill if blk_hi.contains(Point(x, y))]).area / blk_hi.area
        self.assertLess(cov_lo, 0.42)
        self.assertGreater(cov_lo, 0.25)
        self.assertGreater(cov_hi, 0.48)

    def test_landuse_sites_restore_levels_and_exclude_harbour(self):
        from shapely.geometry import box

        lon, lat = mini.project([(140, 140)])[0]
        self.era["drop"]["landuse"] = ["commercial", "retail"]
        self.era["drop"]["max_levels"] = 4
        self.era["fill"] = {
            "mode": "dropped", "fill_after": ["levels"],
            "frontage_m": [10, 14], "depth_m": [12, 16],
            "setback_m": [0.8, 1.4], "plot_gap_m": [0.5, 1.0],
            "block_coverage": 0.50,
            "landuse_sites": [
                {"name": "piraeus-urban", "lat": lat, "lon": lon,
                 "radius_m": 160, "block_coverage": 0.45}],
        }
        # Urban street block (x=100..180) with levels=7 drops vs harbour block (x=180..260).
        for y in (100, 180):
            self.fixture.way([(90, y), (270, y)], {"highway": "residential"})
        for x in (100, 180, 260):
            self.fixture.way([(x, 90), (x, 190)], {"highway": "residential"})
        self.fixture.ring(mini.rect(220, 140, 80, 80), {"landuse": "harbour"})
        for x in (125, 155, 205, 235):
            for y in (125, 155):
                self.fixture.ring(mini.rect(x, y, 12, 12),
                                  {"building": "apartments", "building:levels": "7"})

        _, fill = self.build("urban-vs-port", tiled=True)
        urban = box(100, 100, 180, 180)
        harbour = box(180, 100, 260, 180)
        urban_hits = [r for r, x, y in fill if urban.contains(
            bs.box_polygon(bs.Box(x, y, r.length, r.width, r.yaw)).centroid)]
        harbour_hits = [r for r, x, y in fill if harbour.intersects(
            bs.box_polygon(bs.Box(x, y, r.length, r.width, r.yaw)))]
        self.assertGreater(len(urban_hits), 4)
        self.assertEqual(harbour_hits, [])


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

    def test_manifest_bytes_are_identical_without_the_r04_tables(self):
        # The fixture uses the Normandy era, which has no `new_towns`,
        # `post_war_estates` or `ghsl.built_density`. The R04 rules are opt-in,
        # so this digest locks the region-without-the-tables output: a rebuild
        # after the R04 follow-up must not move a byte of it. Re-pinned for the
        # L2 palette fix (merged prisms take their members' dominant archetype and
        # variant instead of house/0): only block files and their manifest sizes moved.
        digest = hashlib.sha256(self.manifest_path.read_bytes()).hexdigest()
        assert_reference_bytes(self, self.manifest_path, digest,
                               "77b278c8d7155b3c8b432731475bcd887401b8f56b6bfdcdcf845de9af753515")

    def test_bundle_bytes_are_identical_without_fill(self):
        # Re-pinned for the L2 palette fix (block files only; cells unchanged).
        assert_reference_bytes(self, self.manifest_path, cs.digest(self.manifest_path)[0],
                               "611907fb85238cb2c641f6413d336087d279c86874a1e8dd9496e4a5655f7d2e")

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

    def assert_ring_matches(self, ring, expected, tolerance=0.05):
        """Same corners in any start order, within a projected-OSM tolerance."""
        self.assertEqual(len(ring), len(expected))
        remaining = list(ring)
        for point in expected:
            nearest = min(remaining, key=lambda candidate: math.hypot(
                candidate[0] - point[0], candidate[1] - point[1]))
            self.assertLess(math.hypot(nearest[0] - point[0],
                                       nearest[1] - point[1]), tolerance)
            remaining.remove(nearest)

    def test_landmarks_file(self):
        # spec 0009 step 13a: the castle comes from its OSM way, the church is a
        # manual 30 x 12 m plan; both are counter-clockwise rings in local
        # metres, sorted by id, keyed by CRC-32 of "fixture:<slug>".
        data = json.loads((self.out / "landmarks.json").read_text())
        self.assertEqual(data["version"], 1)
        entries = data["landmarks"]
        self.assertEqual([entry["id"] for entry in entries],
                         ["fixture-castle", "fixture-church"])
        for entry in entries:
            with self.subTest(landmark=entry["id"]):
                self.assertEqual(entry["key"],
                                 lm.landmark_key("fixture", entry["id"]))
                self.assertEqual(entry["key"] >> 60, 0xF)
                self.assertEqual(entry["cell"], [0, 0])
                ring = entry["ring"]
                self.assertEqual(len(ring), 4)
                self.assertNotEqual(ring[0], ring[-1])
                area = sum(ring[i][0] * ring[(i + 1) % 4][1]
                           - ring[(i + 1) % 4][0] * ring[i][1]
                           for i in range(4)) / 2.0
                self.assertGreater(area, 0.0)          # counter-clockwise
                xs = [point[0] for point in ring]
                ys = [point[1] for point in ring]
                self.assertLessEqual(min(xs), entry["centre"][0])
                self.assertLessEqual(entry["centre"][0], max(xs))
                self.assertLessEqual(min(ys), entry["centre"][1])
                self.assertLessEqual(entry["centre"][1], max(ys))
                self.assertNotIn("params", entry)      # no chimneys set

        castle, church = entries
        self.assertEqual(castle["kind"], "castle")
        self.assertEqual(castle["style"], "medieval")
        self.assertEqual(castle["height_m"], 12.0)
        self.assertTrue(castle["replace_generic"])
        self.assert_ring_matches(
            castle["ring"],
            mini.rect(*mini.CASTLE_CENTRE, *mini.CASTLE_SIZE_M))
        self.assertEqual(church["kind"], "church")
        self.assertEqual(church["style"], "")
        self.assertEqual(church["height_m"], 9.0)
        self.assertTrue(church["replace_generic"])
        self.assert_ring_matches(
            church["ring"],
            mini.rect(*mini.MANUAL_CHURCH_CENTRE, 30.0, 12.0))

    def test_landmark_suppresses_generic_records(self):
        self.assertEqual(self.manifest["counts"]["dropped"]["landmark"], 3)
        self.assertEqual(self.manifest["counts"]["landmarks"], 2)
        cells = decode_records(self.manifest, self.out, "cells")
        for east, north in (mini.CASTLE_CENTRE, *mini.MANUAL_CHURCH_HOUSES):
            with self.subTest(east=east, north=north):
                hits = [record for record, we, wn in cells
                        if math.hypot(we - east, wn - north) < 2.0]
                self.assertEqual(hits, [], "generic record not suppressed")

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
        # bascule -> bascule; the other 8 lines are plain road/rail.
        self.assertEqual(dict(Counter(sc.BRIDGES[line.bridge] for line in lines)),
                         {"none": 8, "stone_arch": 1, "truss": 1, "bascule": 1})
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

    def test_fixture_spans_four_build_tiles(self):
        # The ±8 km fixture region intersects exactly the four 64 km tiles
        # around the origin, and the tile-edge elements put a building in each.
        self.assertEqual(sorted(bs.region_tiles(BOUNDS_M)),
                         [(-1, -1), (-1, 0), (0, -1), (0, 0)])
        with tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
            root = Path(name)
            _manifest, _log = run_build(self.theatre, root / "bundle",
                                        tiled=True, cache_dir=root / "cache")
            buckets = sorted((root / "cache").glob("*.bucket"))
            self.assertEqual([path.name for path in buckets],
                             ["-1_-1.bucket", "-1_0.bucket",
                              "0_-1.bucket", "0_0.bucket"])
            self.assertFalse(list((root / "cache").glob("*.pkl")))
            for path in buckets:
                with self.subTest(tile=path.stem):
                    payload = bs.read_bucket(path)
                    self.assertTrue(payload["buildings"])

    def test_fixture_zigzag_footprint_uses_its_cell_key(self):
        # Spec 0010 P4a follow-up: the fixture carries exactly one footprint
        # whose unsimplified centroid is west of x = 0 and whose simplify(0.3)
        # centroid is east. Only the cell key may choose the tile.
        raw, _landuse, _places = bs.read_osm(self.theatre, MINI_OSM)
        rings = bs.projected_rings(self.theatre, raw, 2, 3)
        splits = []
        for item, ring in zip(raw, rings):
            polygon = bs.polygons_from_rings([[ring[0], *ring[1:]]])[0]
            if polygon is None or polygon.is_empty:
                continue
            original = polygon.centroid
            if not (-8000.0 <= original.x < 8000.0
                    and -8000.0 <= original.y < 8000.0):
                continue
            fp = bs.Footprint(item[0], item[1], polygon)
            if original.x < 0.0 <= bs.output_polygon(fp).centroid.x:
                splits.append(fp)
        self.assertEqual(len(splits), 1)
        fp = splits[0]
        self.assertEqual(bs.tile_of_point(fp.polygon.centroid.x,
                                          fp.polygon.centroid.y), (-1, 0))
        cell = bs.output_cell(fp, self.theatre.cell_size)
        self.assertEqual(cell, (0, 0))
        self.assertEqual(bs.grid_tile("cell", *cell, self.theatre), (0, 0))

    def test_tiled_build_matches_single_pass(self):
        # Spec 0010 P4a gate: the 64 km tile path produces the single-pass
        # bundle byte for byte (manifest, every cell/block and landmarks.json).
        with tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
            root = Path(name)
            tiled_manifest, log = run_build(self.theatre, root / "bundle",
                                            tiled=True, cache_dir=root / "cache")
            self.assertIn("Tiled: 4 tile(s)", log)
            self.assertEqual(cs.check(tiled_manifest), [])
            self.assertEqual(cs.digest(tiled_manifest)[0],
                             cs.digest(self.manifest_path)[0])
            self.assertEqual(tiled_manifest.read_bytes(),
                             self.manifest_path.read_bytes())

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

    def test_multi_extract_disk_location_index_matches_single_extract(self):
        # R06 regression: one shared sparse_file_array index lost ~90 % of the
        # second PBF's buildings (Delft 14,335 -> 1,525). Force the disk index
        # and read the split fixture as two extracts; the bundle must still be
        # byte-identical to the single-extract one.
        want = cs.digest(self.manifest_path)[0]
        with mock.patch.object(bs, "LOCATION_INDEX_THRESHOLD_BYTES", 0), \
                tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
            out = Path(name) / "bundle"
            manifest_path, _log = run_build(self.theatre, out,
                                            osm_file=[MINI_A, MINI_B])
            self.assertEqual(cs.digest(manifest_path)[0], want)

    def test_multi_extract_disk_location_index_tiled_matches(self):
        # The country-scale path uses _bucket_stream(); force its disk index too.
        want = cs.digest(self.manifest_path)[0]
        with mock.patch.object(bs, "LOCATION_INDEX_THRESHOLD_BYTES", 0), \
                tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
            root = Path(name)
            manifest_path, _log = run_build(
                self.theatre, root / "bundle", osm_file=[MINI_A, MINI_B],
                tiled=True, cache_dir=root / "cache")
            self.assertEqual(cs.digest(manifest_path)[0], want)

    def test_multi_extract_uses_one_location_index_per_pbf(self):
        # The R06 bug was a *shared* sparse_file_array: the first PBF sized the
        # array and the second's node ids fell outside it. Assert that the
        # builder asks for a fresh index for each extract (a one-element list).
        with mock.patch.object(bs, "location_storage",
                               wraps=bs.location_storage) as loc, \
                tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
            root = Path(name)
            run_build(self.theatre, root / "bundle", osm_file=[MINI_A, MINI_B],
                      tiled=True, cache_dir=root / "cache")
        calls = [call.args[1] for call in loc.call_args_list
                 if len(call.args) >= 2]
        self.assertEqual([len(pbfs) for pbfs in calls], [1, 1])


TILE_NAMES = ("-1_-1", "-1_0", "0_-1", "0_0")


class ExtractOwnershipFixtureTests(unittest.TestCase):
    """Spec 0010 P7 follow-up: ownership by extract outline on the fixture."""

    @staticmethod
    def product_bytes(out: Path, manifest: dict) -> dict[str, bytes]:
        files = {}
        for entry in manifest["cells"] + manifest["blocks"]:
            files[entry["file"]] = (out / entry["file"]).read_bytes()
        return files

    def test_bounds_key_is_byte_identical_to_absent(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
            temp = Path(name)
            absent, _ = run_build(fixture_theatre(temp / "absent"), temp / "a")
            explicit, _ = run_build(
                fixture_theatre(temp / "explicit", ownership="bounds"),
                temp / "e")
            self.assertEqual(cs.digest(explicit)[0], cs.digest(absent)[0])
            self.assertNotIn("ownership",
                             json.loads(explicit.read_text()))

    def test_extract_outline_covering_the_region_emits_the_same_objects(self):
        # Same objects, same records: only the manifest's provenance fields
        # (the pinned .poly source and ownership = "extracts") differ.
        with tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
            temp = Path(name)
            base_out = temp / "bounds"
            base_manifest, _ = run_build(
                fixture_theatre(temp / "base"), base_out)

            cache = temp / "cache"
            theatre = fixture_theatre(temp, ownership="extracts")
            pin_poly(theatre, cache)
            out = temp / "extracts"
            with mock.patch.object(sc, "CACHE", cache):
                manifest_path, _log = run_build(theatre, out)
            manifest = json.loads(manifest_path.read_text())
            base = json.loads(base_manifest.read_text())
            self.assertEqual(cs.check(manifest_path), [])
            self.assertEqual(manifest["ownership"], "extracts")
            self.assertNotIn("ownership", base)
            self.assertEqual(manifest["counts"], base["counts"])
            self.assertEqual(manifest["cells"], base["cells"])
            self.assertEqual(manifest["blocks"], base["blocks"])
            self.assertEqual(self.product_bytes(out, manifest),
                             self.product_bytes(base_out, base))

    def test_extract_outline_drops_objects_outside_it(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
            temp = Path(name)
            base_out = temp / "bounds"
            base, _ = run_build(fixture_theatre(temp / "base"), base_out)
            base_manifest = json.loads(base.read_text())

            cache = temp / "cache"
            # East half of the fixture region only: every object whose
            # representative/midpoint is west of x = 0 must be left to the
            # region that owns that side.
            poly = temp / "east.poly"
            write_local_poly(poly, [(0.0, -8100.0), (8100.0, -8100.0),
                                    (8100.0, 8100.0), (0.0, 8100.0)])
            theatre = fixture_theatre(temp, ownership="extracts")
            pin_poly(theatre, cache, poly)
            out = temp / "east"
            with mock.patch.object(sc, "CACHE", cache):
                manifest_path, _log = run_build(theatre, out)
            manifest = json.loads(manifest_path.read_text())
            self.assertEqual(cs.check(manifest_path), [])
            self.assertLess(manifest["counts"]["kept"],
                            base_manifest["counts"]["kept"])
            self.assertTrue(manifest["counts"]["kept"] > 0)
            self.assertEqual({entry["x"] for entry in manifest["cells"]}, {0})

    def test_tiled_extract_matches_the_single_pass(self):
        # The tiled path filters owned footprints and ways separately; a
        # shadowed count variable showed up as a wrong manifest "footprints"
        # number while every cell still matched (spec 0010 P7 follow-up).
        with tempfile.TemporaryDirectory(prefix="iron-skies-fixture-") as name:
            temp = Path(name)
            cache = temp / "cache"
            theatre = fixture_theatre(temp, ownership="extracts")
            pin_poly(theatre, cache)
            single_out = temp / "single"
            with mock.patch.object(sc, "CACHE", cache):
                single, _ = run_build(theatre, single_out)
                tiled, _log = run_build(theatre, temp / "tiled",
                                        tiled=True, cache_dir=cache,
                                        force=True)
            self.assertEqual(cs.check(tiled), [])
            self.assertEqual(cs.digest(tiled)[0], cs.digest(single)[0])
            self.assertEqual(json.loads(tiled.read_text())["counts"],
                             json.loads(single.read_text())["counts"])



class CheckerRegistryCrossCheckTests(unittest.TestCase):
    """``check_structures.py --registry``: shared keys are legal, duplicate ids not."""

    @staticmethod
    def write_bundle(root: Path, region_id: str, record_ids, cells=((0, 0),)):
        directory = root / region_id / "structures"
        (directory / "cells").mkdir(parents=True, exist_ok=True)
        cells_out = []
        for x, y in cells:
            records = [sc.Record(id=int(record_id), east=100.0, north=100.0,
                                 elevation=0.0, yaw=0.0, length=10.0, width=6.0,
                                 eave=5.0, roof=sc.ROOF_ID["gable"], pitch=40,
                                 archetype=sc.ARCHETYPE_ID["house"], variant=0,
                                 flags=0)
                       for record_id in record_ids]
            blob = sc.encode_cell(x, y, records, [], [])
            name = f"cells/c_{x}_{y}.bin"
            (directory / name).write_bytes(blob)
            cells_out.append({"x": x, "y": y, "file": name,
                              "records": len(records), "meshes": 0, "lines": 0,
                              "bytes": len(blob)})
        (directory / "manifest.json").write_text(json.dumps({
            "version": sc.FORMAT_VERSION,
            "cellSizeMeters": 2000,
            "blockSizeMeters": 8000,
            "cells": cells_out,
            "blocks": [],
        }))
        return directory

    def registry(self, root: Path) -> Path:
        path = root / "structures-regions.toml"
        path.write_text('regions = ["a", "b"]\n')
        return path

    def test_shared_cell_key_with_disjoint_objects_is_accepted(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-check-") as name:
            root = Path(name)
            self.write_bundle(root, "a", [1])
            self.write_bundle(root, "b", [2])
            issues, stats = cs.registry_cross_check(self.registry(root), root)
            self.assertEqual(issues, [])
            self.assertEqual(stats["sharedCells"], 1)
            self.assertEqual(stats["regions"], ["a", "b"])

    def test_one_object_id_in_two_regions_is_reported(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-check-") as name:
            root = Path(name)
            self.write_bundle(root, "a", [7])
            self.write_bundle(root, "b", [7])
            issues, _stats = cs.registry_cross_check(self.registry(root), root)
            self.assertEqual(len(issues), 1)
            self.assertIn("object id 7", issues[0])
            self.assertIn("a cell 0,0", issues[0])
            self.assertIn("b cell 0,0", issues[0])

    def test_regions_without_a_shared_key_are_fine(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-check-") as name:
            root = Path(name)
            self.write_bundle(root, "a", [1], cells=((0, 0),))
            self.write_bundle(root, "b", [2], cells=((1, 0),))
            issues, stats = cs.registry_cross_check(self.registry(root), root)
            self.assertEqual(issues, [])
            self.assertEqual(stats["sharedCells"], 0)





class RegistryPrefixTests(unittest.TestCase):
    """A region's bundle depends only on itself and the regions listed before it."""

    def test_later_registry_entries_do_not_change_the_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            theatre = fixture_theatre(temp)
            alone, _ = run_build(theatre, temp / "alone")
            # "later-region" has no config: it must never even be loaded.
            followed, _ = run_build(theatre, temp / "followed",
                                    registry=["fixture", "later-region"])
            self.assertEqual(json.loads(followed.read_text())["registry"], ["fixture"])
            self.assertEqual(cs.digest(alone)[0], cs.digest(followed)[0])


class TiledResumeTests(unittest.TestCase):
    """Spec 0010 P4b: parallel tiles, done markers, resume and the build log."""

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="iron-skies-fixture-")
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)
        self.theatre = fixture_theatre(self.root)
        self.out = self.root / "bundle"
        self.cache = self.root / "cache"

    def build(self, **kwargs):
        return run_build(self.theatre, self.out, tiled=True,
                         cache_dir=self.cache, **kwargs)

    def last_statuses(self, log: list[dict]) -> dict[str, str]:
        """Status per tile of the most recent run (log ends bucket+tiles+merge)."""
        entries = [entry for entry in log
                   if entry["tile"] not in ("bucket", "merge")]
        return {entry["tile"]: entry["status"] for entry in entries[-4:]}

    def test_parallel_workers_match_single_pass(self):
        single, _ = run_build(self.theatre, self.root / "single")
        tiled, _ = self.build(workers=2)
        self.assertEqual(cs.digest(tiled)[0], cs.digest(single)[0])
        self.assertEqual(tiled.read_bytes(), single.read_bytes())
        self.assertNotIn("failed",
                         [entry["status"] for entry in read_build_log(self.cache)])

    def test_rerun_skips_every_tile(self):
        manifest, _ = self.build(workers=2)
        before = cs.digest(manifest)[0]
        manifest, _ = self.build(workers=2)
        self.assertEqual(cs.digest(manifest)[0], before)
        log = read_build_log(self.cache)
        self.assertEqual(log[-6]["tile"], "bucket")
        self.assertEqual(log[-6]["status"], "skipped")
        self.assertEqual(self.last_statuses(log),
                         {name: "skipped" for name in TILE_NAMES})
        self.assertEqual(log[-1]["tile"], "merge")
        self.assertEqual(log[-1]["status"], "built")

    def test_deleted_marker_rebuilds_only_that_tile(self):
        manifest, _ = self.build(workers=2)
        before = cs.digest(manifest)[0]
        (self.cache / "0_0.done").unlink()
        manifest, _ = self.build(workers=2)
        self.assertEqual(cs.digest(manifest)[0], before)
        statuses = self.last_statuses(read_build_log(self.cache))
        self.assertEqual(statuses.pop("0_0"), "built")
        self.assertTrue(all(status == "skipped" for status in statuses.values()))

    def test_era_hash_change_rebuilds_all_tiles(self):
        self.build(workers=2)
        era = sc.load_era("normandy")          # the test hook: a modified era
        era["archetypes"]["house"]["eave_m"] = 6.5
        manifest, _ = self.build(workers=2, era_override=era)
        self.assertEqual(cs.check(manifest), [])
        self.assertEqual(self.last_statuses(read_build_log(self.cache)),
                         {name: "built" for name in TILE_NAMES})

    def test_corrupt_output_rebuilds_only_its_tile(self):
        manifest, _ = self.build(workers=2)
        before = cs.digest(manifest)[0]
        data = json.loads(manifest.read_text())
        entry = next(entry for entry in data["cells"]
                     if (entry["x"], entry["y"]) == (0, 0))
        tile = bs.grid_tile("cell", entry["x"], entry["y"], self.theatre)
        self.assertEqual(tile, (0, 0))
        (self.out / entry["file"]).write_bytes(b"corrupt cell")
        manifest, _ = self.build(workers=2)
        self.assertEqual(cs.digest(manifest)[0], before)
        statuses = self.last_statuses(read_build_log(self.cache))
        self.assertEqual(statuses.pop("0_0"), "built")
        self.assertTrue(all(status == "skipped" for status in statuses.values()))

    def test_force_rebuilds_every_tile(self):
        self.build(workers=2)
        self.build(workers=2, force=True)
        log = read_build_log(self.cache)
        self.assertEqual(log[-6]["tile"], "bucket")
        self.assertEqual(log[-6]["status"], "built")
        self.assertEqual(self.last_statuses(log),
                         {name: "built" for name in TILE_NAMES})

    def test_merge_deletes_stale_output_files(self):
        self.build(workers=2)
        stale_cell = self.out / "cells/c_99_99.bin"
        stale_block = self.out / "blocks/b_99_99.bin"
        stale_cell.write_bytes(b"stale")
        stale_block.write_bytes(b"stale")
        self.build(workers=2)                 # all tiles skip, merge cleans up
        self.assertFalse(stale_cell.exists())
        self.assertFalse(stale_block.exists())

    def test_prune_buckets_removes_after_success_and_rerun_matches(self):
        # Spec 0010 P4c: buckets stay by default; --prune-buckets deletes a
        # tile's bucket only once that tile has succeeded. A rerun rebuilds the
        # buckets (resume cannot hash them) but reuses every tile marker and
        # must still produce the identical bundle.
        manifest, _ = self.build(workers=2)
        before = cs.digest(manifest)[0]
        self.assertTrue(list(self.cache.glob("*.bucket")))
        manifest, _ = self.build(workers=2, prune_buckets=True)
        self.assertEqual(cs.digest(manifest)[0], before)
        self.assertFalse(list(self.cache.glob("*.bucket")))
        manifest, _ = self.build(workers=2, prune_buckets=True)
        self.assertEqual(cs.digest(manifest)[0], before)
        statuses = self.last_statuses(read_build_log(self.cache))
        self.assertTrue(all(status == "skipped" for status in statuses.values()))

    def test_small_stream_chunks_keep_the_bundle_identical(self):
        # The streaming pass must not depend on the chunk boundaries: many tiny
        # chunks (one or two objects each) still reproduce the single pass.
        single, _ = run_build(self.theatre, self.root / "single")
        with mock.patch.object(bs, "BUCKET_CHUNK_ITEMS", 2), \
                mock.patch.object(bs, "BUCKET_CHUNK_POINTS", 3):
            tiled, _ = self.build()
        self.assertEqual(cs.digest(tiled)[0], cs.digest(single)[0])
        self.assertEqual(tiled.read_bytes(), single.read_bytes())
        self.assertGreater(len(list(self.cache.glob("*.bucket"))), 0)

    def test_default_build_is_tiled_and_matches_the_single_pass(self):
        # Tiled is the default (spec 0010 P4 follow-up); --single-pass is the
        # opt-out. The two products must stay byte-identical.
        single, _ = run_build(self.theatre, self.root / "single")
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            bs.build(self.theatre, None, osm_file=MINI_OSM, ghsl_files=[],
                     sample_height=lambda east, north: GROUND, out_dir=self.out,
                     registry=["fixture"], landmarks_file=LANDMARKS,
                     tile_cache_dir=self.cache)
        manifest = self.out / "manifest.json"
        self.assertEqual(cs.digest(manifest)[0], cs.digest(single)[0])
        self.assertEqual(manifest.read_bytes(), single.read_bytes())
        self.assertIn("Pass 2:", buffer.getvalue())
        self.assertIn("Tiled:", buffer.getvalue())

    # -- cache-key follow-up: GHSL/heights, landmarks, code (spec 0010 P4) --

    def test_changed_height_source_rebuilds_every_tile(self):
        self.build(sample_height=HeightSampler("v1"))
        before = cs.digest(self.out / "manifest.json")[0]
        manifest, _ = self.build(sample_height=HeightSampler("v2"))
        self.assertEqual(cs.digest(manifest)[0], before)
        log = read_build_log(self.cache)
        self.assertEqual(log[-6]["tile"], "bucket")
        self.assertEqual(log[-6]["status"], "skipped")
        self.assertEqual(self.last_statuses(log),
                         {name: "built" for name in TILE_NAMES})

    def test_unchanged_height_source_reuses_every_tile(self):
        self.build(sample_height=HeightSampler("v1"))
        self.build(sample_height=HeightSampler("v1"))
        log = read_build_log(self.cache)
        self.assertEqual(self.last_statuses(log),
                         {name: "skipped" for name in TILE_NAMES})

    def test_changed_ghsl_input_rebuilds_every_tile(self):
        fake = self.root / "ghsl.tif"
        fake.write_bytes(b"one")
        with mock.patch.object(
                bs, "ghsl_fraction",
                side_effect=lambda theatre, files, xs, ys: [0.0] * len(xs)):
            self.build(ghsl_files=[fake])
            before = cs.digest(self.out / "manifest.json")[0]
            self.build(ghsl_files=[fake])
            log = read_build_log(self.cache)
            self.assertEqual(self.last_statuses(log),
                             {name: "skipped" for name in TILE_NAMES})
            fake.write_bytes(b"two")
            manifest, _ = self.build(ghsl_files=[fake])
        self.assertEqual(cs.digest(manifest)[0], before)
        log = read_build_log(self.cache)
        self.assertEqual(log[-6]["tile"], "bucket")
        self.assertEqual(log[-6]["status"], "skipped")
        self.assertEqual(self.last_statuses(log),
                         {name: "built" for name in TILE_NAMES})

    def write_landmarks(self, name: str, extra: str) -> Path:
        path = self.root / name
        path.write_text(LANDMARKS.read_text() + extra)
        return path

    def build_landmarks(self, path: Path, **kwargs):
        return run_build(self.theatre, self.out, tiled=True,
                         cache_dir=self.cache, landmarks_file=path, **kwargs)

    def test_adding_a_landmark_reuses_buckets_and_rebuilds_only_its_tile(self):
        self.build()
        path = self.write_landmarks(
            "added.toml", manual_landmark("cache-castle", "castle", 600.0, 600.0))
        manifest, _ = self.build_landmarks(path)
        self.assertEqual(cs.check(manifest), [])
        log = read_build_log(self.cache)
        self.assertEqual(log[-6]["tile"], "bucket")
        self.assertEqual(log[-6]["status"], "skipped")
        statuses = self.last_statuses(log)
        self.assertEqual(statuses.pop("0_0"), "built")
        self.assertTrue(all(status == "skipped" for status in statuses.values()),
                        statuses)

    def test_authored_override_is_merge_only_and_removal_restores_bundle_bytes(self):
        extra = manual_landmark("cache-castle", "castle", 600.0, 600.0)
        plain = self.write_landmarks("plain.toml", extra)
        authored = self.write_landmarks("authored.toml", extra +
                                        'model = "castle"\nmodel_heading_deg = 90\n')
        manifest, _ = self.build_landmarks(plain)
        legacy = cs.digest(manifest)[0]
        manifest, _ = self.build_landmarks(authored)
        self.assertEqual(self.last_statuses(read_build_log(self.cache)),
                         {name: "skipped" for name in TILE_NAMES})
        self.assertEqual(cs.check(manifest), [])
        self.assertNotEqual(cs.digest(manifest)[0], legacy)
        manifest, _ = self.build_landmarks(plain)
        self.assertEqual(cs.digest(manifest)[0], legacy)

    def test_moving_a_landmark_across_a_tile_edge_rebuilds_both_tiles(self):
        here = self.write_landmarks(
            "here.toml", manual_landmark("cache-castle", "castle", 600.0, 600.0))
        self.build_landmarks(here)
        there = self.write_landmarks(
            "there.toml", manual_landmark("cache-castle", "castle", -600.0, 600.0))
        self.build_landmarks(there)
        statuses = self.last_statuses(read_build_log(self.cache))
        self.assertEqual(statuses.pop("0_0"), "built")
        self.assertEqual(statuses.pop("-1_0"), "built")
        self.assertTrue(all(status == "skipped" for status in statuses.values()),
                        statuses)

    def test_deleting_a_landmark_rebuilds_its_old_tile(self):
        path = self.write_landmarks(
            "added.toml", manual_landmark("cache-castle", "castle", 600.0, 600.0))
        self.build_landmarks(path)
        self.build_landmarks(LANDMARKS)
        statuses = self.last_statuses(read_build_log(self.cache))
        self.assertEqual(statuses.pop("0_0"), "built")
        self.assertTrue(all(status == "skipped" for status in statuses.values()),
                        statuses)

    def test_bridge_landmark_across_a_tile_edge_rebuilds_both_tiles(self):
        self.build()
        path = self.write_landmarks("bridge.toml", manual_landmark(
            "cache-bridge", "bridge_arch", 0.0, 800.0, length=100.0,
            width=10.0, height=20.0, replace_generic=False, style="through"))
        self.build_landmarks(path)
        statuses = self.last_statuses(read_build_log(self.cache))
        self.assertEqual(statuses.pop("0_0"), "built")
        self.assertEqual(statuses.pop("-1_0"), "built")
        self.assertTrue(all(status == "skipped" for status in statuses.values()),
                        statuses)

    def test_non_replacing_landmark_rebuilds_no_tile(self):
        self.build()
        path = self.write_landmarks("dam.toml", manual_landmark(
            "cache-dam", "castle", 600.0, 600.0, replace_generic=False))
        self.build_landmarks(path)
        self.assertEqual(self.last_statuses(read_build_log(self.cache)),
                         {name: "skipped" for name in TILE_NAMES})

    def test_worker_failure_reports_tile_and_traceback(self):
        original = bs.build_tile

        def failing(theatre, tile, *args, **kwargs):
            if tuple(tile) == (0, 0):
                raise RuntimeError("boom from tile")
            return original(theatre, tile, *args, **kwargs)

        with mock.patch.object(bs, "build_tile", failing), \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                self.build(workers=2)
        self.assertIn("0_0", str(caught.exception))
        failed = [entry for entry in read_build_log(self.cache)
                  if entry["status"] == "failed"]
        self.assertEqual([entry["tile"] for entry in failed], ["0_0"])


if __name__ == "__main__":
    unittest.main()
