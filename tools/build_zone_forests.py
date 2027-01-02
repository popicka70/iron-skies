#!/usr/bin/env python3
"""Build ESA WorldCover 10 m v200 ISF1 forest bundles for regional scenery zones.

Reuses ``pack_isf1_tile`` from ``tools/build_solomons_forests.py`` and downloads/caches
open ESA WorldCover 10 m v200 GeoTIFFs (CC BY 4.0) via ``tools/mapgen/fetch_canopy_sources.py``.
When WorldCover returns 404 over tiny remote Pacific atolls/volcanic islands (e.g. Midway,
Iwo Jima, Wake, Truk), automatically falls back to rasterizing OpenStreetMap woodland/scrub
areas (ODbL 1.0) from the zone's locked Geofabrik PBF extract.
Outputs git-ignored local packs under ``<terrain-root>/<zone-id>/forests/``.

Usage:
    python3 tools/build_zone_forests.py --all --cache ~/.cache/iron-skies/worldcover \
        --terrain-root /path/to/iron-skies/game/assets/terrain
    python3 tools/build_zone_forests.py --zone singapore-1942 --cache ~/.cache/iron-skies/worldcover
"""

from __future__ import annotations

import argparse
import io
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.crs import CRS
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform as rio_transform, transform_bounds

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import build_solomons_forests as bsf  # noqa: E402
import fetch_canopy_sources as fcs  # noqa: E402

CONFIG_PATH = ROOT / "theatres" / "pacific-1942" / "forest_zones.json"
DEFAULT_OSM_CACHE = Path.home() / ".cache" / "iron-skies" / "osm"
TILE_M = bsf.TILE_M
CELL_M = bsf.CELL_M
MASK_SIDE = bsf.MASK_SIDE
OSM_TREE_NATURAL = frozenset({"wood"})
OSM_SHRUB_NATURAL = frozenset({"scrub", "heath"})
OSM_TREE_LANDUSE = frozenset({"forest", "orchard"})
OSM_MANGROVE_WETLAND = frozenset({"mangrove", "swamp"})


def load_zones(config_path: Path = CONFIG_PATH) -> list[dict]:
    doc = json.loads(config_path.read_text(encoding="utf-8"))
    return list(doc["zones"])


def resolve_zone_osm_pbfs(zid: str, osm_cache: Path, theatres_root: Path = ROOT / "theatres") -> list[Path]:
    """Resolve locked/cached Geofabrik PBF file(s) for ``zid`` from structures.lock.json or structures.toml."""
    if not osm_cache.is_dir():
        return []
    lock_path = theatres_root / zid / "structures.lock.json"
    pbfs: list[Path] = []
    if lock_path.is_file():
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        for item in lock.get("osm", []):
            fn = item.get("file")
            if fn and (osm_cache / fn).is_file():
                pbfs.append(osm_cache / fn)
        if pbfs:
            return pbfs
    toml_path = theatres_root / zid / "structures.toml"
    if toml_path.is_file():
        import tomllib
        cfg = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        for ex in cfg.get("osm", {}).get("extracts", []):
            slug = ex.rsplit("/", 1)[-1]
            matches = sorted(osm_cache.glob(f"{slug}-*.osm.pbf"))
            if matches:
                pbfs.append(matches[-1])
    return pbfs


def extract_osm_vegetation_geoms(
    pbf_paths: list[Path],
    bounds_wgs84: tuple[float, float, float, float],
    crs: CRS,
    include_shrub: bool,
) -> tuple[list[tuple[dict, int]], list[tuple[dict, int]]]:
    """Extract projected OSM woodland/scrub and mangrove GeoJSON polygons inside ``bounds_wgs84``."""
    import osmium

    w_deg, s_deg, e_deg, n_deg = bounds_wgs84
    allowed_nat = set(OSM_TREE_NATURAL) | (set(OSM_SHRUB_NATURAL) if include_shrub else set())
    tree_rings_raw: list[list[list[tuple[float, float]]]] = []
    mangrove_rings_raw: list[list[list[tuple[float, float]]]] = []

    class VegHandler(osmium.SimpleHandler):
        def area(self, a):
            nat = a.tags.get("natural", "")
            lu = a.tags.get("landuse", "")
            wet = a.tags.get("wetland", "")
            is_mangrove = nat == "mangrove" or (nat == "wetland" and wet in OSM_MANGROVE_WETLAND)
            is_tree = (nat in allowed_nat) or (lu in OSM_TREE_LANDUSE)
            if not (is_tree or is_mangrove):
                return
            try:
                outers = list(a.outer_rings())
                if not outers:
                    return
                for outer in outers:
                    coords = [(nd.lon, nd.lat) for nd in outer]
                    if len(coords) < 4:
                        continue
                    xs = [c[0] for c in coords]
                    ys = [c[1] for c in coords]
                    if max(xs) < w_deg or min(xs) > e_deg or max(ys) < s_deg or min(ys) > n_deg:
                        continue
                    rings = [coords]
                    for inner in a.inner_rings(outer):
                        icoords = [(nd.lon, nd.lat) for nd in inner]
                        if len(icoords) >= 4:
                            rings.append(icoords)
                    if is_mangrove:
                        mangrove_rings_raw.append(rings)
                    else:
                        tree_rings_raw.append(rings)
            except Exception:
                return

    handler = VegHandler()
    for pbf in pbf_paths:
        handler.apply_file(str(pbf), locations=True)

    def project_rings(raw_polys: list[list[list[tuple[float, float]]]]) -> list[tuple[dict, int]]:
        out: list[tuple[dict, int]] = []
        for rings in raw_polys:
            proj_rings: list[list[tuple[float, float]]] = []
            for ring in rings:
                lons = [pt[0] for pt in ring]
                lats = [pt[1] for pt in ring]
                px, py = rio_transform("EPSG:4326", crs, lons, lats)
                proj_rings.append(list(zip(px, py)))
            out.append(({"type": "Polygon", "coordinates": proj_rings}, 1))
        return out

    return project_rings(tree_rings_raw), project_rings(mangrove_rings_raw)


def _geom_bbox(geom: dict) -> tuple[float, float, float, float]:
    outer = geom["coordinates"][0]
    xs = [p[0] for p in outer]
    ys = [p[1] for p in outer]
    return (min(xs), min(ys), max(xs), max(ys))


def build_zone(
    zone: dict,
    cache_dir: Path,
    terrain_root: Path,
    workers: int,
    osm_cache: Path = DEFAULT_OSM_CACHE,
) -> dict:
    started = time.monotonic()
    zid = zone["id"]
    crs = CRS.from_string(zone["crs"])
    origin_e = float(zone["origin_e"])
    origin_n = float(zone["origin_n"])
    half_extent = float(zone["half_extent_m"])
    bounds_wgs84 = tuple(float(v) for v in zone["bounds_wgs84"])
    include_shrub = bool(zone.get("include_shrub", False))
    output = terrain_root / zid / "forests"
    tiles_dir = output / "tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)
    for stale in tiles_dir.glob("t_*.bin.gz"):
        stale.unlink()

    tags = fcs.worldcover_tiles_for_bbox(*bounds_wgs84)
    print(f"[{zid}] WorldCover tags={tags} shrub={include_shrub}", flush=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    fcs.ensure_worldcover_tiles(tags, cache_dir)
    tifs = [fcs.tile_path(cache_dir, t) for t in tags if fcs.tile_path(cache_dir, t).is_file()]

    osm_tree_geoms: list[tuple[dict, int, tuple[float, float, float, float]]] = []
    osm_mangrove_geoms: list[tuple[dict, int, tuple[float, float, float, float]]] = []
    source_kind = "worldcover"
    if not tifs:
        pbfs = resolve_zone_osm_pbfs(zid, osm_cache)
        if pbfs:
            print(f"[{zid}] WorldCover missing; falling back to OSM vegetation from {[p.name for p in pbfs]}", flush=True)
            trees_raw, mang_raw = extract_osm_vegetation_geoms(pbfs, bounds_wgs84, crs, include_shrub)
            osm_tree_geoms = [(g, v, _geom_bbox(g)) for g, v in trees_raw]
            osm_mangrove_geoms = [(g, v, _geom_bbox(g)) for g, v in mang_raw]
            source_kind = "osm"
            print(f"[{zid}] OSM vegetation polygons: tree/scrub={len(osm_tree_geoms)}, mangrove={len(osm_mangrove_geoms)}", flush=True)
        else:
            print(f"[{zid}] no WorldCover GeoTIFFs and no OSM PBF found; writing empty manifest", flush=True)

    tif_infos = []
    for tif in tifs:
        with rasterio.open(tif) as ds:
            b = transform_bounds(ds.crs, crs, *ds.bounds)
            tif_infos.append((tif, b))

    tx_min = math.floor(-half_extent / TILE_M)
    tx_max = math.ceil(half_extent / TILE_M) - 1
    ty_min = math.floor(-half_extent / TILE_M)
    ty_max = math.ceil(half_extent / TILE_M) - 1
    all_tiles = [(tx, ty) for tx in range(tx_min, tx_max + 1) for ty in range(ty_min, ty_max + 1)]

    canopy_res = 1024 if half_extent <= 160000.0 else 2048
    canopy_cov = np.zeros((canopy_res, canopy_res), dtype=np.float32)

    def build_one(coord: tuple[int, int]):
        tx, ty = coord
        w = origin_e + tx * TILE_M
        s = origin_n + ty * TILE_M
        e = w + TILE_M
        n = s + TILE_M
        dst_transform = from_origin(w, n, CELL_M, CELL_M)
        if source_kind == "osm":
            tile_trees = [(g, v) for g, v, (bw, bs, be, bn) in osm_tree_geoms if not (be <= w or bw >= e or bn <= s or bs >= n)]
            tile_mang = [(g, v) for g, v, (bw, bs, be, bn) in osm_mangrove_geoms if not (be <= w or bw >= e or bn <= s or bs >= n)]
            if not tile_trees and not tile_mang:
                return None
            tree_mask = (
                rasterize(tile_trees, out_shape=(MASK_SIDE, MASK_SIDE), transform=dst_transform, fill=0, dtype="uint8", all_touched=True) > 0
                if tile_trees else np.zeros((MASK_SIDE, MASK_SIDE), dtype=bool)
            )
            mangrove_mask = (
                rasterize(tile_mang, out_shape=(MASK_SIDE, MASK_SIDE), transform=dst_transform, fill=0, dtype="uint8", all_touched=True) > 0
                if tile_mang else np.zeros((MASK_SIDE, MASK_SIDE), dtype=bool)
            )
        else:
            overlapping = [
                tif for tif, (bw, bs, be, bn) in tif_infos
                if not (be <= w or bw >= e or bn <= s or bs >= n)
            ]
            if not overlapping:
                return None
            dst = np.zeros((MASK_SIDE, MASK_SIDE), dtype=np.uint8)
            for tif in overlapping:
                with rasterio.open(tif) as ds:
                    tmp = np.zeros((MASK_SIDE, MASK_SIDE), dtype=np.uint8)
                    reproject(
                        source=rasterio.band(ds, 1),
                        destination=tmp,
                        src_transform=ds.transform,
                        src_crs=ds.crs,
                        dst_transform=dst_transform,
                        dst_crs=crs,
                        src_nodata=0,
                        dst_nodata=0,
                        resampling=Resampling.nearest,
                    )
                    take = (dst == 0) & (tmp > 0)
                    dst[take] = tmp[take]
            tree_mask = (dst == 10) | (dst == 20) if include_shrub else (dst == 10)
            mangrove_mask = dst == 95
        if not (tree_mask.any() or mangrove_mask.any()):
            return None
        gz_bytes, poly_count = bsf.pack_isf1_tile(tree_mask, mangrove_mask, tx, ty)
        fname = f"t_{tx}_{ty}.bin.gz"
        (tiles_dir / fname).write_bytes(gz_bytes)
        small = (tree_mask | mangrove_mask).astype(np.float32).reshape(25, 40, 25, 40).mean(axis=(1, 3))
        return (tx, ty, fname, len(gz_bytes), poly_count, small)

    manifest_tiles = []
    total_polys = 0
    total_bytes = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for res in pool.map(build_one, all_tiles):
            if res is None:
                continue
            tx, ty, fname, nbytes, npolys, small = res
            manifest_tiles.append({"x": tx, "y": ty, "file": fname, "bytes": nbytes, "polygons": npolys})
            total_polys += npolys
            total_bytes += nbytes
            x0 = int(round((tx * TILE_M + half_extent) / (2.0 * half_extent) * canopy_res))
            x1 = int(round(((tx + 1) * TILE_M + half_extent) / (2.0 * half_extent) * canopy_res))
            y0 = int(round((half_extent - (ty + 1) * TILE_M) / (2.0 * half_extent) * canopy_res))
            y1 = int(round((half_extent - ty * TILE_M) / (2.0 * half_extent) * canopy_res))
            cx0, cx1 = max(0, x0), min(canopy_res, x1)
            cy0, cy1 = max(0, y0), min(canopy_res, y1)
            if cx1 > cx0 and cy1 > cy0 and small is not None:
                resized = np.asarray(
                    Image.fromarray((small * 255.0).astype(np.uint8), "L").resize(
                        (max(1, x1 - x0), max(1, y1 - y0)), Image.Resampling.BILINEAR
                    ),
                    dtype=np.float32,
                ) / 255.0
                sx0, sy0 = cx0 - x0, cy0 - y0
                canopy_cov[cy0:cy1, cx0:cx1] = np.maximum(
                    canopy_cov[cy0:cy1, cx0:cx1],
                    resized[sy0:sy0 + (cy1 - cy0), sx0:sx0 + (cx1 - cx0)],
                )

    manifest_tiles.sort(key=lambda t: (t["x"], t["y"]))
    cov_u8 = np.rint(np.clip(canopy_cov, 0.0, 1.0) * 255.0).astype(np.uint8)
    h_u8 = np.where(cov_u8 > 0, np.uint8(230), np.uint8(0))
    con_u8 = np.zeros_like(cov_u8)
    canopy_rgb = np.dstack((cov_u8, h_u8, con_u8))
    buf = io.BytesIO()
    Image.fromarray(canopy_rgb, "RGB").save(buf, format="PNG", optimize=True)
    (output / "canopy.png.bin").write_bytes(buf.getvalue())

    if source_kind == "osm":
        attribution = "© OpenStreetMap contributors (ODbL 1.0)"
        license_txt = "OpenStreetMap vegetation polygons (wood/scrub/forest): © OpenStreetMap contributors [ODbL 1.0]\n"
    else:
        attribution = "© ESA WorldCover project 2021 (CC BY 4.0)"
        license_txt = (
            "ESA WorldCover 10 m v200 (2021): © ESA WorldCover project 2021 / "
            "Contains modified Copernicus Sentinel data (2021) [CC BY 4.0]\n"
        )

    manifest = {
        "attribution": attribution,
        "canopyFile": "canopy.png.bin",
        "canopyRect": [-half_extent, -half_extent, 2.0 * half_extent, 2.0 * half_extent],
        "canopyResolution": canopy_res,
        "counts": {"polygons": total_polys, "tiles": len(manifest_tiles)},
        "crs": zone["crs"],
        "tileSizeMeters": TILE_M,
        "tiles": manifest_tiles,
        "tool": 2,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    (output / "LICENSE-DATA.txt").write_text(license_txt, encoding="utf-8")
    elapsed = time.monotonic() - started
    print(
        f"[{zid}] ({source_kind}) built {len(manifest_tiles)} tiles, {total_polys} polys, "
        f"{total_bytes / 1_048_576:.2f} MiB in {elapsed:.1f} s -> {output}",
        flush=True,
    )
    return {"id": zid, "source": source_kind, "tiles": len(manifest_tiles), "polygons": total_polys, "bytes": total_bytes}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--zone", action="append", help="Zone id(s) to build (repeatable)")
    parser.add_argument("--all", action="store_true", help="Build every zone in forest_zones.json")
    parser.add_argument("--only-missing", action="store_true", help="Skip zones with non-empty manifest.json")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "iron-skies" / "worldcover")
    parser.add_argument("--osm-cache", type=Path, default=DEFAULT_OSM_CACHE)
    parser.add_argument("--terrain-root", type=Path, default=ROOT / "game" / "assets" / "terrain")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    zones = load_zones(args.config)
    if args.zone:
        wanted = set(args.zone)
        selected = [z for z in zones if z["id"] in wanted]
        missing = wanted - {z["id"] for z in selected}
        if missing:
            raise SystemExit(f"Unknown zone(s): {sorted(missing)}")
    elif args.all:
        selected = zones
    else:
        raise SystemExit("Pass --zone <id> or --all")

    for zone in selected:
        if args.only_missing:
            mpath = args.terrain_root / zone["id"] / "forests" / "manifest.json"
            if mpath.is_file():
                try:
                    if len(json.loads(mpath.read_text(encoding="utf-8")).get("tiles", [])) > 0:
                        print(f"[{zone['id']}] skipping (non-empty manifest exists)", flush=True)
                        continue
                except Exception:
                    pass
        build_zone(zone, args.cache, args.terrain_root, args.workers, osm_cache=args.osm_cache)
    return 0


if __name__ == "__main__":
    sys.exit(main())
