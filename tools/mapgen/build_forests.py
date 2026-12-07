#!/usr/bin/env python3
"""Build per-theatre forest data from the pinned OSM extracts (spec 0017).

Reads the same Geofabrik PBFs the world-structures pipeline pins in
``theatres/<id>/structures.lock.json`` and writes a compact, deterministic
forest bundle under ``game/assets/terrain/<theatre>/forests/``:

    manifest.json          tile list, species table, canopy rect, digest
    tiles/t_<x>_<y>.bin.gz 16 km tiles: polygons + 16 m coverage/leaf grids
    canopy.png.bin         R = coverage, G = canopy height, B = conifer share

A region build can be cached under ``~/.cache/iron-skies/forests/regions/<id>``
and merged into a larger theatre (``europe-1944``) by ``--regions all``; this
reads every PBF once even when several regions share it.

Placement is deterministic: the runtime seeds a tile-local integer PRNG from
the tile coordinates, so the same bundle yields the same forest on every
client. The builder only decides where forest is and what grows there.

Usage:
    python3 tools/mapgen/build_forests.py --theatre normandy-1944
    python3 tools/mapgen/build_forests.py --theatre europe-1944 --regions all
    python3 tools/mapgen/build_forests.py --theatre wallonia-ardennes-1944 --force

Data: © OpenStreetMap contributors (ODbL 1.0). Generated bundles are an ODbL
Derivative Database: keep them local, never commit or upload them.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import resource
import struct
import sys
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from structures_common import (  # noqa: E402
    CACHE, ORIGIN_EASTING, ORIGIN_NORTHING, ROOT, TERRAIN_ROOT, Theatre,
    load_registry, load_theatre, pbf_paths, sha256_file,
)

TOOL_VERSION = 2
TILE_M = 16000
MASK_CELL_M = 16
SPECIES = ("beech", "oak", "spruce", "pine", "fir", "birch")
SPECIES_INDEX = {name: index for index, name in enumerate(SPECIES)}
LEAF = {"broadleaved": 0, "needleleaved": 1, "mixed": 2}
DEFAULT_SWAMP_MIX = {
    "broadleaved": [["birch", 0.70], ["oak", 0.30]],
    "mixed": [["birch", 0.50], ["oak", 0.15], ["pine", 0.25], ["spruce", 0.10]],
    "needleleaved": [["pine", 0.65], ["spruce", 0.35]],
}
SWAMP_CANOPY_DENSITY = 0.5
SWAMP_CANOPY_HEIGHT = 105.0
SWAMP_HEIGHT_SCALE = 0.65
MAJOR_ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary"}
WATER_KINDS = {"river", "stream", "canal"}
RUNWAY_KINDS = {"runway", "taxiway", "apron"}
ROAD_BUFFER_M = 6.0
WATER_BUFFER_M = 6.0
RUNWAY_BUFFER_M = 40.0
MIN_POLYGON_M2 = 250.0
CANOPY_EUROPE_PX = 4096
EUROPE_HALF_M = 2_000_000.0
EUROPE_CANOPY_M = 2.0 * EUROPE_HALF_M / CANOPY_EUROPE_PX
# Optional east canopy page for regions beyond +2,000 km east (spec 0017 step 3,
# globe only). 2048 x 4096 over [+2M..+4M] x [-2M..+2M] keeps exact 976.6 m/px
# square texels matching the main 4096² page. Absent when no tiles exceed +2M.
CANOPY_EAST_WIDTH_PX = 2048
CANOPY_EAST_HEIGHT_PX = 4096
CANOPY_EAST_RECT = (EUROPE_HALF_M, -EUROPE_HALF_M, EUROPE_HALF_M, 2.0 * EUROPE_HALF_M)

FORESTS_TOML = ROOT / "theatres" / "forests.toml"
REGION_CACHE = CACHE / "forests" / "regions"
LOCATION_CACHE = CACHE / "forests" / "locations"
LOCATION_INDEX_THRESHOLD_BYTES = 512 << 20   # disk index for large extracts


# --------------------------------------------------------------------------
# Tile format
# --------------------------------------------------------------------------

MAGIC = b"ISF1"
SWAMP_MAGIC = b"SWP1"


@dataclass
class Piece:
    """One clipped polygon piece with its attributes (local metres)."""

    osm_id: int
    leaf: int
    weights: tuple[int, ...]
    rings: list[np.ndarray]          # outer first, then holes; Nx2 metres
    height: int = 170                # 0..255 canopy height for the shader
    swamp: bool = False              # True for wetland=swamp (lower, open stand)


def encode_tile(pieces: list[Piece], mask_cells: int = TILE_M // MASK_CELL_M) -> bytes:
    """Encode one 16 km tile: polygons, coverage bits, 2-bit leaf grid, and
    an optional trailing SWP1 block when any piece is a wooded swamp."""
    out = bytearray()
    out += MAGIC
    out += struct.pack("<I", len(pieces))
    for piece in pieces:
        out += struct.pack(
            "<IB6BH", piece.osm_id & 0xFFFFFFFF, piece.leaf, *piece.weights,
            len(piece.rings))
        for ring_index, ring in enumerate(piece.rings):
            out += struct.pack("<BH", 1 if ring_index else 0, len(ring))
            quantized = np.rint(ring).astype("<i2")
            out += quantized.tobytes()

    coverage = np.zeros((mask_cells, mask_cells), dtype=np.uint8)
    leaf = np.full((mask_cells, mask_cells), 3, dtype=np.uint8)
    has_swamp = any(piece.swamp for piece in pieces)
    swamp_grid = np.zeros((mask_cells, mask_cells), dtype=np.uint8) if has_swamp else None
    # Rasterise the net pieces (outer minus holes) into the coarse grids.
    # Draw swamp pieces first, then upland wood so upland takes precedence on
    # any shared boundary cell.
    from PIL import Image, ImageDraw

    coverage_image = Image.fromarray(coverage, mode="L")
    leaf_image = Image.fromarray(leaf, mode="L")
    draw = ImageDraw.Draw(coverage_image)
    leaf_draw = ImageDraw.Draw(leaf_image)
    swamp_image = Image.fromarray(swamp_grid, mode="L") if swamp_grid is not None else None
    swamp_draw = ImageDraw.Draw(swamp_image) if swamp_image is not None else None
    ordered_for_raster = (
        [p for p in pieces if p.swamp] + [p for p in pieces if not p.swamp]
        if has_swamp else pieces
    )
    for piece in ordered_for_raster:
        for ring_index, ring in enumerate(piece.rings):
            points = [(float(x) * mask_cells / TILE_M, float(y) * mask_cells / TILE_M)
                      for x, y in ring]
            if len(points) < 3:
                continue
            if ring_index == 0:
                draw.polygon(points, fill=1)
                leaf_draw.polygon(points, fill=piece.leaf)
                if swamp_draw is not None:
                    swamp_draw.polygon(points, fill=1 if piece.swamp else 0)
            else:
                draw.polygon(points, fill=0)
                leaf_draw.polygon(points, fill=3)
                if swamp_draw is not None:
                    swamp_draw.polygon(points, fill=0)

    coverage = np.asarray(coverage_image, dtype=np.uint8).reshape(-1)
    leaf = np.asarray(leaf_image, dtype=np.uint8).reshape(-1)
    packed_coverage = np.packbits(coverage).tobytes()
    packed_leaf = pack_two_bits(leaf).tobytes()
    out += struct.pack("<II", mask_cells, mask_cells)
    out += struct.pack("<I", len(packed_coverage)) + packed_coverage
    out += struct.pack("<I", len(packed_leaf)) + packed_leaf
    if has_swamp and swamp_image is not None:
        poly_flags = np.packbits(
            np.fromiter((1 if p.swamp else 0 for p in pieces),
                        dtype=np.uint8, count=len(pieces))
        ).tobytes()
        swamp_flat = np.asarray(swamp_image, dtype=np.uint8).reshape(-1)
        packed_swamp_cells = np.packbits(swamp_flat).tobytes()
        out += SWAMP_MAGIC
        out += struct.pack("<I", len(poly_flags)) + poly_flags
        out += struct.pack("<I", len(packed_swamp_cells)) + packed_swamp_cells
    return gzip.compress(bytes(out), 6, mtime=0)


def pack_two_bits(values: np.ndarray) -> np.ndarray:
    values = (values & 3).astype(np.uint8).reshape(-1, 4)
    return (values[:, 0] << 6) | (values[:, 1] << 4) | (values[:, 2] << 2) | values[:, 3]


def decode_tile(blob: bytes) -> dict:
    """Decode a tile (used by the checker); returns polygons and grids."""
    data = gzip.decompress(blob)
    if data[:4] != MAGIC:
        raise ValueError("bad forest tile magic")
    offset = 4
    (count,) = struct.unpack_from("<I", data, offset)
    offset += 4
    pieces = []
    for _ in range(count):
        osm_id, leaf, *rest = struct.unpack_from("<IB6BH", data, offset)
        weights = tuple(rest[:6])
        ring_count = rest[6]
        offset += struct.calcsize("<IB6BH")
        rings = []
        for _ in range(ring_count):
            hole, points = struct.unpack_from("<BH", data, offset)
            offset += 3
            ring = np.frombuffer(data, dtype="<i2", count=points * 2, offset=offset)
            offset += points * 4
            rings.append(ring.reshape(-1, 2))
        pieces.append({"osm_id": osm_id, "leaf": leaf, "weights": weights,
                       "rings": rings, "swamp": False})
    mask_w, mask_h = struct.unpack_from("<II", data, offset)
    offset += 8
    (size,) = struct.unpack_from("<I", data, offset)
    offset += 4
    coverage = np.unpackbits(np.frombuffer(
        data, dtype=np.uint8, count=size, offset=offset))
    offset += size
    (leaf_size,) = struct.unpack_from("<I", data, offset)
    offset += 4
    packed_leaf = np.frombuffer(data, dtype=np.uint8, count=leaf_size, offset=offset)
    offset += leaf_size
    leaf = np.empty(packed_leaf.size * 4, dtype=np.uint8)
    leaf[0::4] = (packed_leaf >> 6) & 3
    leaf[1::4] = (packed_leaf >> 4) & 3
    leaf[2::4] = (packed_leaf >> 2) & 3
    leaf[3::4] = packed_leaf & 3
    swamp_cells = None
    if offset + 4 <= len(data) and data[offset:offset + 4] == SWAMP_MAGIC:
        offset += 4
        (poly_flags_size,) = struct.unpack_from("<I", data, offset)
        offset += 4
        poly_flags = np.unpackbits(np.frombuffer(
            data, dtype=np.uint8, count=poly_flags_size, offset=offset))
        offset += poly_flags_size
        for index, piece in enumerate(pieces):
            if index < poly_flags.size:
                piece["swamp"] = bool(poly_flags[index])
        (swamp_cell_size,) = struct.unpack_from("<I", data, offset)
        offset += 4
        swamp_bits = np.unpackbits(np.frombuffer(
            data, dtype=np.uint8, count=swamp_cell_size, offset=offset))
        swamp_cells = swamp_bits[:mask_w * mask_h].reshape(mask_w, mask_h)
    return {"pieces": pieces, "mask": (mask_w, mask_h),
            "coverage": coverage[:mask_w * mask_h].reshape(mask_w, mask_h),
            "leaf_cells": leaf[:mask_w * mask_h].reshape(mask_w, mask_h),
            "swamp_cells": swamp_cells}


# --------------------------------------------------------------------------
# Config and inputs
# --------------------------------------------------------------------------

@dataclass
class RegionSpec:
    theatre: Theatre
    climate: dict
    species_names: dict
    climate_name: str = "atlantic_lowland"
    swamp_mix: dict = field(default_factory=lambda: dict(DEFAULT_SWAMP_MIX))


def load_config() -> dict:
    return tomllib.loads(FORESTS_TOML.read_text(encoding="utf-8"))


def region_spec(theatre_id: str, config: dict) -> RegionSpec:
    climate_name = config.get("regions", {}).get(theatre_id)
    if climate_name is None:
        climate_name = "atlantic_lowland"
    climate = config["climate"][climate_name]
    swamp_mix = config.get("swamp", DEFAULT_SWAMP_MIX)
    return RegionSpec(load_theatre(theatre_id), climate,
                      config.get("species_names", {}),
                      climate_name=climate_name,
                      swamp_mix=swamp_mix)


def classify_forest_tags(tags: dict) -> tuple[bool, bool]:
    """Return ``(include, is_swamp)`` for an OSM area's tags (spec 0017).

    Includes upland woodland (``natural=wood`` / ``landuse=forest``) and wooded
    swamps (``wetland=swamp``, typically paired with ``natural=wetland``).
    Excludes treeless wetlands (``bog``, ``marsh``, ``reedbed``, ``wet_meadow``,
    ``fen``, ``saltmarsh``, untagged ``natural=wetland``) and ``wetland=mangrove``.

    When an object carries both wood/forest and ``wetland=swamp`` tags, it is
    counted once as upland woodland (``is_swamp=False``) so mapped upland woods
    are neither downgraded nor double-counted.
    """
    is_wood = tags.get("natural") == "wood" or tags.get("landuse") == "forest"
    if is_wood:
        return True, False
    wetland_kind = (tags.get("wetland") or "").strip().lower()
    if wetland_kind == "swamp":
        return True, True
    return False, False


class HeightGrid:
    """The continental 2 km height grid, with geodetic h75 fallback beyond ±2,000 km."""

    def __init__(self) -> None:
        meta = json.loads((TERRAIN_ROOT / "europe-1944" / "meta.json").read_text())
        self.width = int(meta["width"])
        self.height = int(meta["height"])
        self.spacing = float(meta["spacingMeters"])
        self.half = float(meta["halfExtentMeters"])
        path = TERRAIN_ROOT / "europe-1944" / meta["heightmapFile"]
        self.data = np.frombuffer(path.read_bytes(), dtype="<i2").reshape(
            self.height, self.width)
        self._geo_dir: Path | None = None
        self._geo_bounds: tuple[int, int, int, int] | None = None
        self._geo_pages: dict[tuple[int, int], np.ndarray] = {}
        geo_dir = TERRAIN_ROOT / "europe-geodetic-1944"
        geo_cat = geo_dir / "catalog.json"
        if geo_cat.is_file():
            cat = json.loads(geo_cat.read_text(encoding="utf-8"))
            if cat.get("version") == 1 and (geo_dir / "h75").is_dir():
                self._geo_dir = geo_dir
                self._geo_bounds = tuple(int(v) for v in cat["bounds"])

    def _geodetic_height(self, east: float, north: float) -> float | None:
        if self._geo_dir is None or self._geo_bounds is None:
            return None
        import zlib
        from rasterio.warp import transform

        lons, lats = transform("EPSG:32630", "EPSG:4326",
                               [east + ORIGIN_EASTING], [north + ORIGIN_NORTHING])
        lon, lat = float(lons[0]), float(lats[0])
        w, s, e, n = self._geo_bounds
        if not (w <= lon <= e and s <= lat <= n):
            return None
        tx = min(math.floor(lon), e - 1)
        ty = min(math.floor(lat), n - 1)
        page = self._geo_pages.get((tx, ty))
        if page is None:
            p = self._geo_dir / "h75" / f"{tx}_{ty}.bin"
            if not p.is_file():
                return None
            page = np.frombuffer(zlib.decompress(p.read_bytes()), dtype="<i2").reshape(76, 76)
            self._geo_pages[(tx, ty)] = page
        u = (lon - tx) * 75.0
        v = (ty + 1.0 - lat) * 75.0
        i = min(max(int(u), 0), 74)
        j = min(max(int(v), 0), 74)
        fx, fy = u - i, v - j
        top = float(page[j, i]) * (1.0 - fx) + float(page[j, i + 1]) * fx
        bot = float(page[j + 1, i]) * (1.0 - fx) + float(page[j + 1, i + 1]) * fx
        return top * (1.0 - fy) + bot * fy

    def height_at(self, east: float, north: float) -> float:
        if abs(east) > self.half or abs(north) > self.half:
            geo = self._geodetic_height(east, north)
            if geo is not None:
                return geo
        x = (east + self.half) / self.spacing
        y = (north + self.half) / self.spacing
        x = min(max(x, 0.0), self.width - 1.001)
        y = min(max(y, 0.0), self.height - 1.001)
        x0, y0 = int(x), int(y)
        fx, fy = x - x0, y - y0
        a = float(self.data[y0, x0])
        b = float(self.data[y0, x0 + 1])
        c = float(self.data[y0 + 1, x0])
        d = float(self.data[y0 + 1, x0 + 1])
        return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def weights_from(mix: list) -> tuple[int, ...]:
    weights = [0.0] * len(SPECIES)
    for name, value in mix:
        weights[SPECIES_INDEX[name]] += float(value)
    total = sum(weights) or 1.0
    return tuple(max(0, min(255, int(round(weight * 255.0 / total))))
                 for weight in weights)


def explicit_species(tags: dict, names: dict) -> str | None:
    text = " ".join(tags.get(key, "") for key in ("species", "species:en", "name"))
    text = text.lower()
    for species, needles in names.items():
        if any(needle in text for needle in needles):
            return species
    return None


def leaf_from(tags: dict, spec: RegionSpec, elevation: float,
              is_swamp: bool = False) -> int:
    value = (tags.get("leaf_type") or tags.get("wood") or "").lower()
    if value in ("deciduous", "broadleaved", "broadleaf"):
        leaf = 0
    elif value in ("coniferous", "needleleaved", "needleleaf", "evergreen"):
        leaf = 1
    elif value == "mixed":
        leaf = 2
    elif is_swamp:
        # Wooded swamps default to broadleaf/mixed (alder, birch, willow);
        # pure conifer swamp is selected only when leaf_type explicitly says so.
        leaf = 2 if (spec.climate_name == "boreal" or elevation > 450.0) else 0
    else:
        # Untagged: lowland woods in the Atlantic/continental belt are mixed;
        # upland woods are more often conifer. The regional preset supplies the
        # mix, this only picks which column to use.
        leaf = 2 if elevation > 450.0 else (0 if tags.get("natural") == "wood" else 2)
        if elevation > 700.0:
            leaf = 1
    return leaf


def species_weights(tags: dict, spec: RegionSpec, elevation: float,
                    is_swamp: bool = False) -> tuple[int, ...]:
    leaf = leaf_from(tags, spec, elevation, is_swamp=is_swamp)
    explicit = explicit_species(tags, spec.species_names)
    if explicit is not None:
        return weights_from([(explicit, 1.0)])
    if is_swamp:
        mix = spec.swamp_mix[("broadleaved", "needleleaved", "mixed")[leaf]]
        return weights_from(mix)
    mix = spec.climate[("broadleaved", "needleleaved", "mixed")[leaf]]
    weights = list(weights_from(mix))
    # Elevation shift: broadleaf gives way to spruce/fir above 600 m; pine
    # returns on dry low ground. Deterministic, climate-wide.
    if elevation > 600.0 and leaf == 0:
        shift = min(0.65, (elevation - 600.0) / 500.0 * 0.65)
        for index, name in enumerate(SPECIES):
            if name in ("spruce", "fir"):
                weights[index] = int(weights[index] + shift * 255.0)
        weights = _normalise(weights)
    elif elevation < 150.0 and leaf == 1:
        weights[SPECIES_INDEX["pine"]] = int(weights[SPECIES_INDEX["pine"]] * 1.25)
        weights = _normalise(weights)
    return tuple(weights)


def _normalise(weights: list[int]) -> list[int]:
    total = sum(weights) or 1
    return [max(0, min(255, int(round(value * 255.0 / total)))) for value in weights]


def height_for(weights: tuple[int, ...], is_swamp: bool = False) -> int:
    # Species canopy heights (m): beech 28, oak 25, spruce 34, pine 26, fir 33,
    # birch 18. Normalise to the shader's 20 m scale and keep a 0.55 floor
    # (swamps are stunted at ~0.65x upland height, floor 0.35).
    heights = (28, 25, 34, 26, 33, 18)
    total = sum(weights) or 1
    metres = sum(h * w for h, w in zip(heights, weights)) / total
    if is_swamp:
        metres *= SWAMP_HEIGHT_SCALE
        return int(round(min(1.0, max(0.35, metres / 34.0)) * 255.0))
    return int(round(min(1.0, max(0.55, metres / 34.0)) * 255.0))


# --------------------------------------------------------------------------
# PBF reading
# --------------------------------------------------------------------------

@dataclass
class RawRegion:
    spec: RegionSpec
    areas: list = field(default_factory=list)        # (id, tags, outer, inners)
    roads: list = field(default_factory=list)        # (kind, ring lonlat)
    waters: list = field(default_factory=list)
    runways: list = field(default_factory=list)


def osm_paths(theatre: Theatre) -> list[Path]:
    """Cached PBF paths in the structures lock's priority order."""
    entries = theatre.read_lock().get("osm", [])
    if isinstance(entries, dict):        # legacy single-extract lock
        entries = [entries]
    return [CACHE / "osm" / entry["file"] for entry in entries]


def _inside(bounds, lon: float, lat: float) -> bool:
    west, south, east, north = bounds
    return west <= lon <= east and south <= lat <= north


def _bbox_overlaps(bounds, points) -> bool:
    west, south, east, north = bounds
    min_lon = min(p[0] for p in points)
    max_lon = max(p[0] for p in points)
    if max_lon < west or min_lon > east:
        return False
    min_lat = min(p[1] for p in points)
    max_lat = max(p[1] for p in points)
    return not (max_lat < south or min_lat > north)


def read_pbfs(region_ids: list[str], config: dict, workers: int = 1) -> dict[str, RawRegion]:
    """Read every unique PBF once and assign each feature to every matching region."""
    import osmium

    specs = [region_spec(region_id, config) for region_id in region_ids]
    raw = {spec.theatre.id: RawRegion(spec) for spec in specs}
    # pbf path -> ordered regions that list it
    by_pbf: dict[Path, list[RegionSpec]] = {}
    for spec in specs:
        for pbf in osm_paths(spec.theatre):
            by_pbf.setdefault(Path(pbf), []).append(spec)

    seen_areas: dict[str, set[int]] = {spec.theatre.id: set() for spec in specs}
    seen_ways: dict[str, set[int]] = {spec.theatre.id: set() for spec in specs}
    for pbf, pbf_specs in sorted(by_pbf.items()):
        if not pbf.exists():
            raise SystemExit(f"missing PBF {pbf}; run fetch_structure_sources.py")
        started = time.time()
        local_wgs = [(spec, spec.theatre.wgs84_bounds()) for spec in pbf_specs]
        # Country extracts have hundreds of millions of nodes; a memory-backed
        # location index for France alone is tens of gigabytes. Use pyosmium's
        # disk-backed sparse array above the threshold, like structures.
        index_path = None
        storage = "flex_mem"
        if pbf.stat().st_size >= LOCATION_INDEX_THRESHOLD_BYTES:
            LOCATION_CACHE.mkdir(parents=True, exist_ok=True)
            index_path = LOCATION_CACHE / f"locations-{pbf.stem}-{os.getpid()}.sparse"
            index_path.unlink(missing_ok=True)
            storage = f"sparse_file_array,{index_path}"
        areas = ways = 0
        try:
            processor = (
                osmium.FileProcessor(str(pbf))
                .with_locations(storage=storage)
                .with_areas(osmium.filter.KeyFilter(
                    "landuse", "natural", "aeroway", "wetland"))
                .with_filter(osmium.filter.KeyFilter(
                    "landuse", "natural", "aeroway", "wetland", "highway", "waterway"))
            )
            for obj in processor:
                if obj.is_area():
                    tags = dict(obj.tags)
                    is_forest, _is_swamp = classify_forest_tags(tags)
                    is_runway = tags.get("aeroway") in RUNWAY_KINDS
                    if not is_forest and not is_runway:
                        continue
                    try:
                        outer = obj.outer_rings()
                    except osmium.InvalidLocationError:
                        continue
                    for ring in outer:
                        if len(ring) < 3:
                            continue
                        points = [(p.lon, p.lat) for p in ring]
                        targets = [
                            spec for spec, bounds in local_wgs
                            if obj.id not in seen_areas[spec.theatre.id]
                            and _bbox_overlaps(bounds, points)
                        ]
                        if not targets:
                            continue
                        if is_runway:
                            for target in targets:
                                raw[target.theatre.id].runways.append(points)
                        else:
                            inner_points = [
                                [(p.lon, p.lat) for p in inner]
                                for inner in obj.inner_rings(ring)]
                            for target in targets:
                                rid = target.theatre.id
                                raw[rid].areas.append(
                                    (obj.id, tags, points, inner_points))
                                seen_areas[rid].add(obj.id)
                            areas += 1
                    continue

                if not obj.is_way():
                    continue
                tags = dict(obj.tags)
                road = tags.get("highway") in MAJOR_ROADS
                water = tags.get("waterway") in WATER_KINDS
                if not road and not water:
                    continue
                try:
                    nodes = [(node.location.lon, node.location.lat) for node in obj.nodes]
                except osmium.InvalidLocationError:
                    continue
                if len(nodes) < 2:
                    continue
                targets = [
                    spec for spec, bounds in local_wgs
                    if obj.id not in seen_ways[spec.theatre.id]
                    and _bbox_overlaps(bounds, nodes)
                ]
                if not targets:
                    continue
                for target in targets:
                    rid = target.theatre.id
                    seen_ways[rid].add(obj.id)
                    if road:
                        raw[rid].roads.append((tags.get("highway"), nodes))
                    else:
                        raw[rid].waters.append((tags.get("waterway"), nodes))
                ways += 1
        finally:
            if index_path is not None:
                index_path.unlink(missing_ok=True)
        print(f"  {pbf.name}: {areas} wood areas, {ways} road/water ways, "
              f"{time.time() - started:.0f} s", flush=True)
    return raw


# --------------------------------------------------------------------------
# Region build
# --------------------------------------------------------------------------

def project(spec: RegionSpec, lonlat: list[tuple[float, float]]) -> np.ndarray:
    from rasterio.warp import transform

    lons = [point[0] for point in lonlat]
    lats = [point[1] for point in lonlat]
    xs, ys = transform("EPSG:4326", spec.theatre.crs, lons, lats)
    return np.column_stack((np.asarray(xs) - spec.theatre.origin_e,
                            np.asarray(ys) - spec.theatre.origin_n))


def subtract_wood_overlap(swamp_geom, upland_geoms: list, upland_tree):
    """Remove upland wood/forest footprints from a wooded swamp polygon so
    overlapping areas are counted once with zero double density."""
    if upland_tree is None or swamp_geom.is_empty:
        return swamp_geom
    from shapely.ops import unary_union

    hits = upland_tree.query(swamp_geom)
    if not len(hits):
        return swamp_geom
    cut = unary_union([upland_geoms[int(i)] for i in hits])
    return swamp_geom.difference(cut)


def build_region(raw: RawRegion, height: HeightGrid, out: Path,
                 canopy_rect: tuple[float, float, float, float] | None,
                 canopy_px: int, force: bool = False) -> dict:
    from PIL import Image
    from shapely import STRtree
    from shapely.geometry import LineString, Polygon, box
    from shapely.ops import unary_union

    spec = raw.spec
    out.mkdir(parents=True, exist_ok=True)
    west, south, east, north = spec.theatre.bounds_m

    # Project the source rings in one rasterio call and build exclusions.
    all_lonlat = []
    spans = []
    for _, _, outer, inners in raw.areas:
        rings = [outer] + inners
        starts = []
        for ring in rings:
            starts.append((len(all_lonlat), len(all_lonlat) + len(ring)))
            all_lonlat.extend(ring)
        spans.append(starts)
    area_coords = (project(spec, all_lonlat)
                   if all_lonlat else np.empty((0, 2)))
    projected = []
    for starts in spans:
        projected.append([area_coords[start:end] for start, end in starts])

    def _project_batch(sequences: list[list[tuple[float, float]]]) -> list[np.ndarray]:
        flat: list[tuple[float, float]] = []
        slices: list[tuple[int, int]] = []
        for seq in sequences:
            start = len(flat)
            flat.extend(seq)
            slices.append((start, len(flat)))
        if not flat:
            return [np.empty((0, 2)) for _ in sequences]
        coords = project(spec, flat)
        return [coords[start:end] for start, end in slices]

    exclusion_lines = []
    road_coords = _project_batch([nodes for _, nodes in raw.roads if nodes])
    for coords in road_coords:
        if len(coords) >= 2:
            exclusion_lines.append(LineString(coords).buffer(ROAD_BUFFER_M))
    water_coords = _project_batch([nodes for _, nodes in raw.waters if nodes])
    for coords in water_coords:
        if len(coords) >= 2:
            exclusion_lines.append(LineString(coords).buffer(WATER_BUFFER_M))
    runway_coords = []
    runway_projected = _project_batch([ring for ring in raw.runways if len(ring) >= 4])
    for coords in runway_projected:
        if len(coords) >= 4:
            runway_coords.append(Polygon(coords).buffer(RUNWAY_BUFFER_M))
    exclusion = exclusion_lines + runway_coords
    tree = STRtree(exclusion) if exclusion else None
    clip = box(west, south, east, north)

    # Split upland woodland and wooded swamps so upland geometries can be
    # indexed and subtracted from overlapping swamps (count once, no double density).
    upland_items = []
    swamp_items = []
    for item, rings in zip(raw.areas, projected):
        _osm_id, tags, _outer, _inners = item
        included, is_swamp = classify_forest_tags(tags)
        if not included:
            continue
        if is_swamp:
            swamp_items.append((item, rings))
        else:
            upland_items.append((item, rings))

    tiles: dict[tuple[int, int], list[Piece]] = {}
    upland_geoms: list = []
    kept = 0
    swamp_kept = 0
    swamp_area_m2 = 0.0
    dropped = 0

    def _emit_item(item, rings, is_swamp: bool, upland_tree) -> None:
        nonlocal kept, swamp_kept, swamp_area_m2, dropped
        osm_id, tags, _outer, _inners = item
        outer = rings[0]
        inners = rings[1:]
        if len(outer) < 3:
            return
        try:
            geom = Polygon(outer, inners)
            if not geom.is_valid:
                geom = geom.buffer(0)
            if geom.is_empty:
                return
            centroid = geom.representative_point()
            elevation = height.height_at(centroid.x, centroid.y)
            leaf = leaf_from(tags, spec, elevation, is_swamp=is_swamp)
            weights = species_weights(tags, spec, elevation, is_swamp=is_swamp)
            canopy_height = height_for(weights, is_swamp=is_swamp)
            geom = geom.simplify(2.5, preserve_topology=True)
            if geom.area < MIN_POLYGON_M2:
                dropped += 1
                return
            if tree is not None:
                hits = tree.query(geom)
                if len(hits):
                    cut = unary_union([exclusion[int(i)] for i in hits])
                    geom = geom.difference(cut)
                    if geom.is_empty:
                        dropped += 1
                        return
            geom = geom.intersection(clip)
            if geom.is_empty:
                return
            if is_swamp and upland_tree is not None:
                geom = subtract_wood_overlap(geom, upland_geoms, upland_tree)
                if geom.is_empty:
                    dropped += 1
                    return
            if geom.geom_type == "Polygon":
                polygons = [geom]
            elif geom.geom_type in ("MultiPolygon", "GeometryCollection"):
                polygons = [part for part in geom.geoms
                            if part.geom_type == "Polygon"]
            else:
                dropped += 1
                return
            for polygon in polygons:
                if polygon.is_empty or polygon.area < MIN_POLYGON_M2:
                    continue
                if not is_swamp:
                    upland_geoms.append(polygon)
                else:
                    swamp_area_m2 += polygon.area
                min_x, min_y, max_x, max_y = polygon.bounds
                tx0 = math.floor(min_x / TILE_M)
                tx1 = math.floor(max_x / TILE_M)
                ty0 = math.floor(min_y / TILE_M)
                ty1 = math.floor(max_y / TILE_M)
                for ty in range(ty0, ty1 + 1):
                    for tx in range(tx0, tx1 + 1):
                        tile_polygon = polygon
                        if tx0 != tx1 or ty0 != ty1:
                            tile_box = box(tx * TILE_M, ty * TILE_M,
                                           (tx + 1) * TILE_M, (ty + 1) * TILE_M)
                            tile_polygon = polygon.intersection(tile_box)
                        if tile_polygon.is_empty:
                            continue
                        if tile_polygon.geom_type == "Polygon":
                            parts = [tile_polygon]
                        elif tile_polygon.geom_type in ("MultiPolygon",
                                                       "GeometryCollection"):
                            parts = [part for part in tile_polygon.geoms
                                     if part.geom_type == "Polygon"]
                        else:
                            continue
                        for part in parts:
                            if part.is_empty or part.area < MIN_POLYGON_M2:
                                continue
                            part_rings = [np.asarray(part.exterior.coords)[:-1]
                                          - np.array([tx * TILE_M, ty * TILE_M])]
                            part_rings += [
                                np.asarray(ring.coords)[:-1]
                                - np.array([tx * TILE_M, ty * TILE_M])
                                for ring in part.interiors]
                            if any(len(ring) >= 65000 for ring in part_rings):
                                continue
                            tiles.setdefault((tx, ty), []).append(Piece(
                                osm_id=osm_id, leaf=leaf, weights=weights,
                                rings=part_rings, height=canopy_height,
                                swamp=is_swamp))
                            kept += 1
                            if is_swamp:
                                swamp_kept += 1
        except Exception as error:  # noqa: BLE001 - a bad source ring must not stop the build
            dropped += 1
            if dropped < 5:
                print(f"    skip area {osm_id}: {error}", file=sys.stderr)

    for item, rings in upland_items:
        _emit_item(item, rings, is_swamp=False, upland_tree=None)
    upland_tree = STRtree(upland_geoms) if (swamp_items and upland_geoms) else None
    for item, rings in swamp_items:
        _emit_item(item, rings, is_swamp=True, upland_tree=upland_tree)

    # Write the tile files deterministically.
    tiles_dir = out / "tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for (tx, ty) in sorted(tiles):
        pieces = sorted(tiles[(tx, ty)], key=lambda piece: (piece.osm_id,
                                                            1 if piece.swamp else 0,
                                                            piece.rings[0][0][0]))
        name = f"t_{tx}_{ty}.bin.gz"
        path = tiles_dir / name
        blob = encode_tile(pieces)
        path.write_bytes(blob)
        entries.append({"x": tx, "y": ty, "file": name, "bytes": len(blob),
                        "polygons": len(pieces)})

    manifest = {
        "format": 1,
        "tool": TOOL_VERSION,
        "theatre": spec.theatre.id,
        "tileSizeMeters": TILE_M,
        "maskCellMeters": MASK_CELL_M,
        "species": list(SPECIES),
        "canopyFile": "canopy.png.bin",
        "tiles": entries,
        "counts": {
            "tiles": len(entries),
            "polygons": kept,
            "swampPolygons": swamp_kept,
            "swampKm2": round(swamp_area_m2 / 1_000_000.0, 2),
            "dropped": dropped,
        },
    }
    if canopy_rect is not None:
        write_canopy(out / "canopy.png.bin", canopy_rect, canopy_px,
                     tiles, manifest)
        manifest["canopyResolution"] = canopy_px
        manifest["canopyRect"] = list(canopy_rect)
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    manifest["_out"] = str(out)
    return manifest


def write_canopy(path: Path, rect: tuple[float, float, float, float],
                 resolution: int, tiles: dict[tuple[int, int], list[Piece]],
                 manifest: dict) -> None:
    from PIL import Image, ImageDraw, ImageFilter

    # rect is (west, south, width, height), the same origin+size convention as
    # the terrain shader's map_rect.
    west, south, width_m, height_m = rect
    east = west + width_m
    north = south + height_m
    image = Image.new("RGB", (resolution, resolution), (0, 0, 0))
    draw = ImageDraw.Draw(image)
    species_colour = {
        # (height 0..255, conifer 0..255)
        0: (185, 60), 1: (170, 40), 2: (230, 230), 3: (190, 210),
        4: (220, 240), 5: (120, 0),
    }
    for (tx, ty), pieces in sorted(tiles.items()):
        for piece in pieces:
            height, conifer = species_colour[piece.leaf]
            colour = (255, height, conifer)
            for ring_index, ring in enumerate(piece.rings):
                if len(ring) < 3:
                    continue
                points = [
                    ((x + tx * TILE_M - west) / width_m * (resolution - 1),
                     (north - (y + ty * TILE_M)) / height_m * (resolution - 1))
                    for x, y in ring]
                draw.polygon(points, fill=colour if ring_index == 0 else (0, 0, 0))
    # Soften edges so the canopy layer does not end in a staircase at altitude.
    image = image.filter(ImageFilter.GaussianBlur(radius=max(1.0, resolution / 1024.0)))
    path.write_bytes(encode_canopy(image))


def encode_canopy(image) -> bytes:
    import io

    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


# --------------------------------------------------------------------------
# Theatre assembly
# --------------------------------------------------------------------------

def staging_dir(region_id: str) -> Path:
    return REGION_CACHE / region_id


def staging_digest(spec: RegionSpec, height: HeightGrid) -> str:
    """Hash only this region's inputs so adding other regions never invalidates it."""
    digest = hashlib.sha256()
    digest.update(f"{TOOL_VERSION}|{spec.theatre.id}|{spec.theatre.bounds_m}|".encode())
    digest.update(json.dumps(
        {"climate": spec.climate, "climate_name": spec.climate_name,
         "species_names": spec.species_names, "swamp_mix": spec.swamp_mix},
        sort_keys=True).encode())
    for pbf in osm_paths(spec.theatre):
        path = Path(pbf)
        digest.update(f"{path.name}|{path.stat().st_size}|".encode())
    digest.update(str(height.width).encode())
    return digest.hexdigest()


def is_region_cached(region_id: str, spec: RegionSpec, height: HeightGrid,
                     reuse_legacy: bool = False) -> bool:
    out = staging_dir(region_id)
    manifest_path = out / "manifest.json"
    if not manifest_path.exists():
        return False
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digest = staging_digest(spec, height)
    if manifest.get("regionDigest") == digest or manifest.get("digest") == digest:
        return True
    if reuse_legacy and manifest.get("format") == 1 and manifest.get("tool") == TOOL_VERSION:
        tiles = manifest.get("tiles", [])
        return all((out / "tiles" / t["file"]).exists() for t in tiles)
    return False


def ensure_region(region_id: str, raw: RawRegion, height: HeightGrid,
                  force: bool) -> dict:
    """Build a region into the cache (or reuse it) and return its manifest."""
    out = staging_dir(region_id)
    digest = staging_digest(raw.spec, height)
    manifest_path = out / "manifest.json"
    if manifest_path.exists() and not force:
        manifest = json.loads(manifest_path.read_text())
        if manifest.get("regionDigest") == digest or manifest.get("digest") == digest:
            return manifest
    started = time.time()
    manifest = build_region(
        raw, height, out, canopy_rect=None, canopy_px=0, force=force)
    manifest["digest"] = digest
    manifest["regionDigest"] = digest
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    print(f"  built {region_id}: {manifest['counts']['tiles']} tiles, "
          f"{manifest['counts']['polygons']} pieces in {time.time() - started:.0f} s "
          f"(peak RSS {peak_mb:.0f} MiB)", flush=True)
    return manifest


def merge_europe(regions: list[str], height: HeightGrid, output: Path,
                 force: bool) -> dict:
    from PIL import Image, ImageDraw, ImageFilter

    output.mkdir(parents=True, exist_ok=True)
    tiles_dir = output / "tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)
    merged: dict[tuple[int, int], dict] = {}
    seen_ids: set[int] = set()
    canopy = Image.new("RGB", (CANOPY_EUROPE_PX, CANOPY_EUROPE_PX), (0, 0, 0))
    canopy_draw = ImageDraw.Draw(canopy)
    for region_id in regions:
        manifest = json.loads((staging_dir(region_id) / "manifest.json").read_text())
        for entry in manifest["tiles"]:
            key = (entry["x"], entry["y"])
            data = decode_tile((staging_dir(region_id) / "tiles" / entry["file"]).read_bytes())
            bucket = merged.setdefault(key, {"pieces": [], "coverage": None,
                                             "leaf": None})
            for piece in data["pieces"]:
                if piece["osm_id"] in seen_ids:
                    continue
                seen_ids.add(piece["osm_id"])
                bucket["pieces"].append(piece)
            # Rebuild the coarse grids from the final piece list at encode time.

    entries = []
    for (tx, ty) in sorted(merged):
        pieces = []
        for piece in merged[(tx, ty)]["pieces"]:
            rings = [np.asarray(ring, dtype=np.float64) for ring in piece["rings"]]
            pieces.append(Piece(piece["osm_id"], piece["leaf"],
                                tuple(piece["weights"]), rings,
                                height_for(tuple(piece["weights"]))))
        pieces.sort(key=lambda piece: (piece.osm_id, piece.rings[0][0][0]))
        name = f"t_{tx}_{ty}.bin.gz"
        blob = encode_tile(pieces)
        (tiles_dir / name).write_bytes(blob)
        entries.append({"x": tx, "y": ty, "file": name, "bytes": len(blob),
                        "polygons": len(pieces)})
        # Draw into the continental canopy canvas.
        for piece in pieces:
            height, conifer = ((185, 60), (170, 40), (230, 230),
                               (190, 210), (220, 240), (120, 0))[piece.leaf]
            colour = (255, height, conifer)
            for ring_index, ring in enumerate(piece.rings):
                if len(ring) < 3:
                    continue
                points = [
                    ((x + tx * TILE_M + EUROPE_HALF_M) / (2 * EUROPE_HALF_M)
                     * (CANOPY_EUROPE_PX - 1),
                     (EUROPE_HALF_M - (y + ty * TILE_M)) / (2 * EUROPE_HALF_M)
                     * (CANOPY_EUROPE_PX - 1))
                    for x, y in ring]
                canopy_draw.polygon(points, fill=colour if ring_index == 0
                                    else (0, 0, 0))
    canopy = canopy.filter(ImageFilter.GaussianBlur(radius=1.0))
    (output / "canopy.png.bin").write_bytes(encode_canopy(canopy))
    manifest = {
        "format": 1,
        "tool": TOOL_VERSION,
        "theatre": "europe-1944",
        "tileSizeMeters": TILE_M,
        "maskCellMeters": MASK_CELL_M,
        "species": list(SPECIES),
        "canopyFile": "canopy.png.bin",
        "canopyResolution": CANOPY_EUROPE_PX,
        "canopyRect": [-EUROPE_HALF_M, -EUROPE_HALF_M,
                       2 * EUROPE_HALF_M, 2 * EUROPE_HALF_M],
        "tiles": entries,
        "counts": {"tiles": len(entries),
                   "polygons": sum(entry["polygons"] for entry in entries)},
        "attribution": "© OpenStreetMap contributors (ODbL 1.0)",
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


# Leaf-class (height, conifer) values for the coarse far canopy texture:
# 0 = broadleaved, 1 = needleleaved, 2 = mixed, 3 = empty.
CANOPY_LEAF_HEIGHT = np.array([180.0, 225.0, 200.0, 0.0], dtype=np.float32)
CANOPY_LEAF_CONIFER = np.array([30.0, 230.0, 130.0, 0.0], dtype=np.float32)


def _accumulate_canopy_tile(
    cov_acc: np.ndarray, h_acc: np.ndarray, c_acc: np.ndarray,
    tx: int, ty: int, coverage: np.ndarray, leaf_cells: np.ndarray,
    west: float, north: float, span_w: float, span_h: float,
    swamp_cells: np.ndarray | None = None,
) -> None:
    """Area-average a tile's 16 m coverage/leaf/swamp mask into a coarse canopy grid."""
    h_px, w_px = cov_acc.shape
    mh, mw = coverage.shape
    cell_m = TILE_M / mw
    world_e = tx * TILE_M + (np.arange(mw, dtype=np.float64) + 0.5) * cell_m
    world_n = ty * TILE_M + (np.arange(mh, dtype=np.float64) + 0.5) * cell_m
    ux = np.floor((world_e - west) / span_w * w_px).astype(np.int64)
    vy = np.floor((north - world_n) / span_h * h_px).astype(np.int64)
    c_valid = (ux >= 0) & (ux < w_px)
    r_valid = (vy >= 0) & (vy < h_px)
    if not (c_valid.any() and r_valid.any()):
        return
    ux_v = ux[c_valid]
    vy_v = vy[r_valid]
    u0, u1 = int(ux_v.min()), int(ux_v.max()) + 1
    v0, v1 = int(vy_v.min()), int(vy_v.max()) + 1
    cov_sub = coverage[np.ix_(r_valid, c_valid)].astype(np.float32)
    leaf_sub = leaf_cells[np.ix_(r_valid, c_valid)] & 3
    leaf_h = CANOPY_LEAF_HEIGHT[leaf_sub]
    if swamp_cells is not None:
        swamp_sub = swamp_cells[np.ix_(r_valid, c_valid)] > 0
        cov_sub = np.where(swamp_sub, cov_sub * SWAMP_CANOPY_DENSITY, cov_sub)
        leaf_h = np.where(swamp_sub, SWAMP_CANOPY_HEIGHT, leaf_h)
    h_sub = leaf_h * cov_sub
    c_sub = CANOPY_LEAF_CONIFER[leaf_sub] * cov_sub
    nv, nu = v1 - v0, u1 - u0
    vr = vy_v - v0
    uc = ux_v - u0
    for acc, grid in ((cov_acc, cov_sub), (h_acc, h_sub), (c_acc, c_sub)):
        row_sum = np.zeros((nv, grid.shape[1]), dtype=np.float32)
        np.add.at(row_sum, vr, grid)
        block = np.zeros((nv, nu), dtype=np.float32)
        np.add.at(block.T, uc, row_sum.T)
        acc[v0:v1, u0:u1] += block


def _finalize_canopy_image(
    cov_acc: np.ndarray, h_acc: np.ndarray, c_acc: np.ndarray,
    span_w: float, span_h: float,
):
    from PIL import Image

    h_px, w_px = cov_acc.shape
    cells_per_px = (span_w / w_px / MASK_CELL_M) * (span_h / h_px / MASK_CELL_M)
    frac = np.clip(cov_acc / cells_per_px, 0.0, 1.0)
    rgb = np.zeros((h_px, w_px, 3), dtype=np.uint8)
    rgb[..., 0] = np.rint(frac * 255.0).astype(np.uint8)
    nz = cov_acc > 0.0
    if nz.any():
        rgb[..., 1][nz] = np.clip(np.rint(h_acc[nz] / cov_acc[nz]), 0, 255).astype(np.uint8)
        rgb[..., 2][nz] = np.clip(np.rint(c_acc[nz] / cov_acc[nz]), 0, 255).astype(np.uint8)
    return Image.fromarray(rgb, mode="RGB")


def merge_europe_streaming(regions: list[str], height: HeightGrid, output: Path,
                           force: bool) -> dict:
    """Merge the cached region tiles one 16 km tile at a time.

    The first merge loaded every piece from every region into memory (~5 M
    polygons on the full theatre) and the canopy draw added int16 tile origins
    to decoded rings. This streaming pass bounds memory to one tile, dedupes
    identical geometry across overlapping regions (first registry region wins)
    and area-averages each tile's 16 m mask into the coarse canopy pages.
    """
    output.mkdir(parents=True, exist_ok=True)
    tiles_dir = output / "tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)
    order = {region: index for index, region in enumerate(regions)}
    index: dict[tuple[int, int], list[tuple[int, str, str]]] = {}
    for region in regions:
        manifest = json.loads((staging_dir(region) / "manifest.json").read_text())
        for entry in manifest["tiles"]:
            index.setdefault((entry["x"], entry["y"]), []).append(
                (order[region], region, entry["file"]))

    has_east = any((tx + 1) * TILE_M > EUROPE_HALF_M for tx, _ in index)
    main_px = CANOPY_EUROPE_PX
    cov_main = np.zeros((main_px, main_px), dtype=np.float32)
    h_main = np.zeros((main_px, main_px), dtype=np.float32)
    c_main = np.zeros((main_px, main_px), dtype=np.float32)
    east_w = CANOPY_EAST_WIDTH_PX if main_px == 4096 else max(1, main_px // 2)
    east_h = main_px
    cov_east = np.zeros((east_h, east_w), dtype=np.float32) if has_east else None
    h_east = np.zeros((east_h, east_w), dtype=np.float32) if has_east else None
    c_east = np.zeros((east_h, east_w), dtype=np.float32) if has_east else None
    east_west, east_south, east_span_w, east_span_h = CANOPY_EAST_RECT
    east_north = east_south + east_span_h
    entries = []
    total_polygons = 0
    for (tx, ty) in sorted(index):
        sources = sorted(index[(tx, ty)])
        pieces = []
        seen: set[tuple] = set()
        raw_single_blob: bytes | None = None
        raw_single_count = 0
        raw_single_data: dict | None = None
        for _, region, file in sources:
            raw_bytes = (staging_dir(region) / "tiles" / file).read_bytes()
            data = decode_tile(raw_bytes)
            if len(sources) == 1:
                raw_single_blob = raw_bytes
                raw_single_count = len(data["pieces"])
                raw_single_data = data
            for piece in data["pieces"]:
                key = (piece["osm_id"], hash(piece["rings"][0].tobytes()))
                if key in seen:
                    continue
                seen.add(key)
                rings = [np.asarray(ring, dtype=np.float64)
                         for ring in piece["rings"]]
                is_swamp = bool(piece.get("swamp", False))
                pieces.append(Piece(piece["osm_id"], piece["leaf"],
                                    tuple(piece["weights"]), rings,
                                    height_for(tuple(piece["weights"]), is_swamp=is_swamp),
                                    swamp=is_swamp))
        pieces.sort(key=lambda piece: (piece.osm_id, 1 if piece.swamp else 0,
                                       piece.rings[0][0][0]))
        name = f"t_{tx}_{ty}.bin.gz"
        if raw_single_blob is not None and len(pieces) == raw_single_count:
            blob = raw_single_blob
            tile_data = raw_single_data
        else:
            blob = encode_tile(pieces)
            tile_data = decode_tile(blob)
        (tiles_dir / name).write_bytes(blob)
        entries.append({"x": tx, "y": ty, "file": name, "bytes": len(blob),
                        "polygons": len(pieces)})
        total_polygons += len(pieces)
        in_main = tx * TILE_M < EUROPE_HALF_M
        in_east = (cov_east is not None) and ((tx + 1) * TILE_M > east_west)
        assert tile_data is not None
        cov = tile_data["coverage"]
        leaf = tile_data["leaf_cells"]
        swamp_cells = tile_data.get("swamp_cells")
        if in_main:
            _accumulate_canopy_tile(
                cov_main, h_main, c_main, tx, ty, cov, leaf,
                -EUROPE_HALF_M, EUROPE_HALF_M,
                2.0 * EUROPE_HALF_M, 2.0 * EUROPE_HALF_M,
                swamp_cells=swamp_cells)
        if in_east:
            assert cov_east is not None and h_east is not None and c_east is not None
            _accumulate_canopy_tile(
                cov_east, h_east, c_east, tx, ty, cov, leaf,
                east_west, east_north, east_span_w, east_span_h,
                swamp_cells=swamp_cells)

    canopy_img = _finalize_canopy_image(
        cov_main, h_main, c_main, 2.0 * EUROPE_HALF_M, 2.0 * EUROPE_HALF_M)
    (output / "canopy.png.bin").write_bytes(encode_canopy(canopy_img))
    manifest = {
        "format": 1,
        "tool": TOOL_VERSION,
        "theatre": "europe-1944",
        "tileSizeMeters": TILE_M,
        "maskCellMeters": MASK_CELL_M,
        "species": list(SPECIES),
        "canopyFile": "canopy.png.bin",
        "canopyResolution": CANOPY_EUROPE_PX,
        "canopyRect": [-EUROPE_HALF_M, -EUROPE_HALF_M,
                       2 * EUROPE_HALF_M, 2 * EUROPE_HALF_M],
        "tiles": entries,
        "counts": {"tiles": len(entries), "polygons": total_polygons},
        "attribution": "© OpenStreetMap contributors (ODbL 1.0)",
    }
    if cov_east is not None:
        assert h_east is not None and c_east is not None
        canopy_east_img = _finalize_canopy_image(
            cov_east, h_east, c_east, east_span_w, east_span_h)
        (output / "canopy_east.png.bin").write_bytes(encode_canopy(canopy_east_img))
        manifest["canopyEastFile"] = "canopy_east.png.bin"
        manifest["canopyEastResolution"] = [east_w, east_h]
        manifest["canopyEastRect"] = list(CANOPY_EAST_RECT)
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theatre", default="normandy-1944",
                        help="terrain id: a structures region or europe-1944")
    parser.add_argument("--regions", default=None,
                        help="'all' to build every structures region into the theatre")
    parser.add_argument("--region", action="append", default=None,
                        help="limit --regions to these region ids (repeatable)")
    parser.add_argument("--out", type=Path, default=None,
                        help="override output directory (default game/assets/terrain/<theatre>/forests)")
    parser.add_argument("--cache-dir", type=Path, default=None,
                        help="override region cache directory (default ~/.cache/iron-skies/forests/regions)")
    parser.add_argument("--cache-only", action="store_true",
                        help="only build region caches under ~/.cache/iron-skies/forests/regions/")
    parser.add_argument("--merge-only", action="store_true",
                        help="only run the streaming merge from existing region caches")
    parser.add_argument("--reuse-cached", action="store_true",
                        help="reuse valid existing region caches even if legacy digest format differs")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-canopy", action="store_true")
    args = parser.parse_args(argv)

    global REGION_CACHE
    if args.cache_dir is not None:
        REGION_CACHE = args.cache_dir.expanduser()

    config = load_config()
    height = HeightGrid()
    registry = load_registry()
    theatre = args.theatre
    if theatre == "europe-1944" or args.regions == "all":
        regions = args.region or [r for r in registry if r in config["regions"]]
        started = time.time()
        print(f"Forests: {len(regions)} regions -> europe-1944", flush=True)
        if not args.merge_only:
            todo = [
                r for r in regions
                if args.force or not is_region_cached(
                    r, region_spec(r, config), height, reuse_legacy=args.reuse_cached)
            ]
            print(f"Forests: {len(todo)} region(s) to build, "
                  f"{len(regions) - len(todo)} cached", flush=True)
            for region_id in todo:
                raw = read_pbfs([region_id], config)
                ensure_region(region_id, raw[region_id], height, args.force)
                del raw
        if args.cache_only:
            return 0
        output = args.out or (TERRAIN_ROOT / "europe-1944" / "forests")
        manifest = merge_europe_streaming(regions, height, output, args.force)
        peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        print(f"Europe forests: {manifest['counts']['tiles']} tiles, "
              f"{manifest['counts']['polygons']} polygons in "
              f"{time.time() - started:.0f} s (peak RSS {peak_mb:.0f} MiB)",
              flush=True)
        return 0

    if theatre not in registry:
        raise SystemExit(f"{theatre} is not a structures region; use --regions all")
    spec = region_spec(theatre, config)
    if args.cache_only:
        if not args.force and is_region_cached(theatre, spec, height, reuse_legacy=args.reuse_cached):
            print(f"{theatre} forests: cached, skipping", flush=True)
            return 0
        raw = read_pbfs([theatre], config)
        ensure_region(theatre, raw[theatre], height, args.force)
        return 0
    raw = read_pbfs([theatre], config)
    output = args.out or (TERRAIN_ROOT / theatre / "forests")
    meta_path = TERRAIN_ROOT / theatre / "meta.json"
    if meta_path.exists() and not args.no_canopy:
        meta = json.loads(meta_path.read_text())
        half = float(meta["halfExtentMeters"])
        canopy_rect = (-half, -half, 2 * half, 2 * half)
        canopy_px = 2048 if half < 100_000 else CANOPY_EUROPE_PX
    else:
        canopy_rect = None
        canopy_px = 0
    manifest = build_region(raw[theatre], height, output, canopy_rect,
                            canopy_px, args.force)
    print(f"{theatre} forests: {manifest['counts']['tiles']} tiles, "
          f"{manifest['counts']['polygons']} polygons", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
