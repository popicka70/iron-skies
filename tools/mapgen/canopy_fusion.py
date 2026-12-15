"""Satellite-fused canopy extraction (Spec 0049 / ADR-0026).

Fuses ESA WorldCover 10 m v200 (CC BY 4.0) and optional local Copernicus
CLMS HRL Tree Cover Density 10 m rasters with pinned OSM woods, orchards,
scrub, and treed hedgerows into 16 km ISF1 forest tiles while strictly
excluding OSM buildings, roads, waterways, airfields, built-up cells, and
coastal/permanent water.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_canopy_sources import DEFAULT_CACHE_DIR, ensure_worldcover_tiles, tile_path, worldcover_tiles_for_bbox  # noqa: E402
from structures_common import CRS, ROOT, TERRAIN_ROOT, decode_cell_full  # noqa: E402

AIRFIELDS_JSON = ROOT / "game" / "assets" / "airfields" / "airfields.json"
TREE_ROW_BUFFER_M = 6.0
BUILDING_BUFFER_M = 6.0
AIRFIELD_CLEAR_PAD_M = 120.0
MIN_SAT_PIXELS = 4             # 4 * 16x16 m = 1,024 m^2 minimum copse
MIN_SCRUB_ORCHARD_M2 = 400.0
SIMPLIFY_TOL_M = 6.0

WC_TREE = 10
WC_SHRUB = 20
WC_BUILT = 50
WC_WATER = 80


def normalize_canopy_source(value: str | None) -> str:
    if not value:
        return "osm"
    tokens = [tok.strip().lower() for tok in value.split(",") if tok.strip()]
    valid = {"osm", "worldcover", "tcd"}
    for tok in tokens:
        if tok not in valid:
            raise ValueError(f"Unknown canopy source token {tok!r}; expected osm|worldcover|worldcover,tcd")
    if tokens == ["osm"]:
        return "osm"
    if "worldcover" not in tokens and "tcd" in tokens:
        tokens.insert(0, "worldcover")
    return ",".join(dict.fromkeys(tok for tok in tokens if tok != "osm"))


def is_fused_source(canopy_source: str) -> bool:
    return normalize_canopy_source(canopy_source) != "osm"


def classify_fused_forest_tags(tags: dict) -> tuple[bool, bool, str]:
    """Return ``(include, is_swamp_stand, kind)`` for OSM areas in fused mode."""
    is_wood = tags.get("natural") == "wood" or tags.get("landuse") == "forest"
    if is_wood:
        return True, False, "wood"
    wetland_kind = (tags.get("wetland") or "").strip().lower()
    if wetland_kind == "swamp":
        return True, True, "swamp"
    if tags.get("landuse") == "orchard":
        return True, True, "orchard"
    if tags.get("natural") == "scrub":
        return True, True, "scrub"
    return False, False, "none"


def load_airfield_clearings(spec) -> list:
    """Return shapely polygons in local metres clearing every WW2 airfield runway."""
    from rasterio.warp import transform
    from shapely.geometry import Polygon

    if not AIRFIELDS_JSON.is_file():
        return []
    data = json.loads(AIRFIELDS_JSON.read_text(encoding="utf-8"))
    entries = data.get("airfields", [])
    west, south, east, north = spec.theatre.bounds_m
    margin = 5000.0

    # Batch-transform geographic airfield centres without exact local coords.
    geo_indices = [
        i for i, a in enumerate(entries)
        if "exactLocalEast" not in a or "exactLocalNorth" not in a
    ]
    geo_xy: dict[int, tuple[float, float]] = {}
    if geo_indices:
        lons = [float(entries[i]["lon"]) for i in geo_indices]
        lats = [float(entries[i]["lat"]) for i in geo_indices]
        xs, ys = transform("EPSG:4326", spec.theatre.crs, lons, lats)
        for idx, x, y in zip(geo_indices, xs, ys):
            geo_xy[idx] = (float(x) - spec.theatre.origin_e,
                           float(y) - spec.theatre.origin_n)

    polys = []
    for i, af in enumerate(entries):
        if i in geo_xy:
            ce, cn = geo_xy[i]
        else:
            ce = float(af["exactLocalEast"])
            cn = float(af["exactLocalNorth"])
        if not (west - margin <= ce <= east + margin and south - margin <= cn <= north + margin):
            continue
        hdg_deg = float(af.get("exactGridHeadingDeg", af.get("headingDeg", 0.0)))
        length = float(af.get("lengthMeters", 1200.0)) + 2.0 * AIRFIELD_CLEAR_PAD_M
        width = max(float(af.get("widthMeters", 45.0)), 180.0) + 2.0 * AIRFIELD_CLEAR_PAD_M
        rad = math.radians(hdg_deg)
        de, dn = math.sin(rad), math.cos(rad)
        re, rn = math.cos(rad), -math.sin(rad)
        hl, hw = 0.5 * length, 0.5 * width
        corners = [
            (ce + hl * de + hw * re, cn + hl * dn + hw * rn),
            (ce + hl * de - hw * re, cn + hl * dn - hw * rn),
            (ce - hl * de - hw * re, cn - hl * dn - hw * rn),
            (ce - hl * de + hw * re, cn - hl * dn + hw * rn),
        ]
        polys.append(Polygon(corners))
    return polys


def tree_rows_to_geoms(spec, tree_row_ways: list[list[tuple[float, float]]],
                       project_fn) -> list:
    """Project OSM ``natural=tree_row`` ways into buffered hedgerow polygons."""
    from shapely.geometry import LineString

    if not tree_row_ways:
        return []
    flat: list[tuple[float, float]] = []
    slices: list[tuple[int, int]] = []
    for nodes in tree_row_ways:
        start = len(flat)
        flat.extend(nodes)
        slices.append((start, len(flat)))
    coords = project_fn(spec, flat)
    geoms = []
    for start, end in slices:
        pts = coords[start:end]
        if len(pts) >= 2:
            poly = LineString(pts).buffer(TREE_ROW_BUFFER_M)
            if not poly.is_empty and poly.area >= 250.0:
                geoms.append(poly)
    return geoms


def synthetic_osm_id(tx: int, ty: int, idx: int, ring: np.ndarray) -> int:
    """Deterministic positive 32-bit tagged ID for satellite-derived polygons."""
    h = hashlib.blake2b(digest_size=4)
    h.update(f"{tx}:{ty}:{idx}:{ring[0][0]:.1f}:{ring[0][1]:.1f}".encode())
    val = int.from_bytes(h.digest(), "little")
    return 0x80000000 | (val & 0x7FFFFFFF)


def open_worldcover_paths(spec, cache_dir: Path | None = None,
                          auto_fetch: bool = False) -> list[Path]:
    wc_dir = cache_dir or DEFAULT_CACHE_DIR
    west, south, east, north = spec.theatre.wgs84_bounds()
    tags = worldcover_tiles_for_bbox(west, south, east, north)
    if auto_fetch:
        return ensure_worldcover_tiles(tags, cache_dir=wc_dir)
    paths = [tile_path(wc_dir, tag) for tag in tags if tile_path(wc_dir, tag).is_file()]
    if not paths:
        raise SystemExit(
            f"Missing ESA WorldCover tiles for {spec.theatre.id} in {wc_dir}; "
            f"run python3 tools/mapgen/fetch_canopy_sources.py --region {spec.theatre.id}")
    return paths


def reproject_rasters_to_tile(
    raster_paths: list[Path],
    tx: int, ty: int,
    origin_e: float, origin_n: float,
    tile_m: int, cell_m: int,
    resampling_name: str = "nearest",
    dtype=np.uint8,
) -> np.ndarray:
    """Sample overlapping GeoTIFFs onto a 16 km tile's grid in UTM 30N."""
    import rasterio
    from rasterio.warp import Resampling, reproject, transform_bounds
    from rasterio.transform import from_origin

    dim = tile_m // cell_m
    west_utm = tx * tile_m + origin_e
    south_utm = ty * tile_m + origin_n
    east_utm = west_utm + tile_m
    north_utm = south_utm + tile_m
    dst = np.zeros((dim, dim), dtype=dtype)
    dst_tf = from_origin(west_utm, north_utm, float(cell_m), float(cell_m))
    resampling = Resampling.bilinear if resampling_name == "bilinear" else Resampling.nearest

    for path in raster_paths:
        with rasterio.open(path) as src:
            sw, ss, se, sn = transform_bounds(
                CRS, src.crs, west_utm, south_utm, east_utm, north_utm, densify_pts=8)
            sb = src.bounds
            if se < sb.left or sw > sb.right or sn < sb.bottom or ss > sb.top:
                continue
            tmp = np.zeros((dim, dim), dtype=dtype)
            reproject(
                source=rasterio.band(src, 1),
                destination=tmp,
                src_transform=src.transform,
                src_crs=src.crs,
                dst_transform=dst_tf,
                dst_crs=CRS,
                resampling=resampling,
                dst_nodata=0,
            )
            mask = tmp > 0
            if resampling_name == "bilinear":
                dst = np.maximum(dst, tmp)
            else:
                dst[mask] = tmp[mask]
    return dst


def _dilate_mask(mask: np.ndarray, radius: int) -> np.ndarray:
    from PIL import Image, ImageFilter

    if not mask.any() or radius <= 0:
        return mask
    img = Image.fromarray((mask.astype(np.uint8)) * 255)
    return np.asarray(img.filter(ImageFilter.MaxFilter(2 * radius + 1))) > 0


def rasterize_structure_cells_mask(
    cells_dir: Path | None,
    tx: int, ty: int,
    tile_m: int = 16000,
    cell_m: int = 16,
    struct_pad_m: float = BUILDING_BUFFER_M + 2.0,
) -> np.ndarray | None:
    """Rasterize 2 km structure cells (Records, Meshes, Lines) overlapping a 16 km tile."""
    if cells_dir is None or not cells_dir.is_dir():
        return None
    dim = tile_m // cell_m
    mask = np.zeros((dim, dim), dtype=bool)
    step_cells = max(1, int(round(tile_m / 2000.0)))
    cx0 = tx * step_cells
    cy0 = ty * step_cells
    found_any = False

    def _paint_box(min_e: float, min_n: float, max_e: float, max_n: float) -> None:
        c0 = max(0, int(math.floor(min_e / cell_m)))
        c1 = min(dim - 1, int(math.floor(max_e / cell_m)))
        r0 = max(0, int(math.floor((tile_m - max_n) / cell_m)))
        r1 = min(dim - 1, int(math.floor((tile_m - min_n) / cell_m)))
        if c0 <= c1 and r0 <= r1:
            mask[r0:r1 + 1, c0:c1 + 1] = True

    for dcy in range(step_cells):
        cy = cy0 + dcy
        off_n = dcy * 2000.0
        for dcx in range(step_cells):
            cx = cx0 + dcx
            p = cells_dir / f"c_{cx}_{cy}.bin"
            if not p.is_file():
                continue
            found_any = True
            off_e = dcx * 2000.0
            _gx, _gy, records, meshes, lines = decode_cell_full(p.read_bytes())
            for r in records:
                half = 0.5 * max(float(r.length), float(r.width)) + struct_pad_m
                e = off_e + float(r.east)
                n = off_n + float(r.north)
                _paint_box(e - half, n - half, e + half, n + half)
            for m in meshes:
                if not m.rings or not m.rings[0]:
                    continue
                es = [off_e + pt[0] for pt in m.rings[0]]
                ns = [off_n + pt[1] for pt in m.rings[0]]
                _paint_box(min(es) - struct_pad_m, min(ns) - struct_pad_m,
                           max(es) + struct_pad_m, max(ns) + struct_pad_m)
            for line in lines:
                pts = line.points
                if len(pts) < 2:
                    continue
                pad = 0.5 * float(line.width) + 4.0
                for i in range(len(pts) - 1):
                    x0, y0 = off_e + pts[i][0], off_n + pts[i][1]
                    x1, y1 = off_e + pts[i + 1][0], off_n + pts[i + 1][1]
                    dist = math.hypot(x1 - x0, y1 - y0)
                    steps = max(1, int(math.ceil(dist / (cell_m * 0.75))))
                    for s in range(steps + 1):
                        t = s / steps
                        px = x0 + (x1 - x0) * t
                        py = y0 + (y1 - y0) * t
                        _paint_box(px - pad, py - pad, px + pad, py + pad)

    return mask if found_any else None


def extract_tile_gap_fill_polygons(
    wc_grid: np.ndarray,
    existing_geoms_local: list,
    exclusion_geoms_local: list,
    building_geoms_local: list,
    cell_m: int,
    tile_m: int,
    tcd_grid: np.ndarray | None = None,
    min_pixels: int = MIN_SAT_PIXELS,
    pre_excl_mask: np.ndarray | None = None,
) -> list:
    """Derive clean vector copses from WorldCover (+ optional TCD) in tile-local metres."""
    from affine import Affine
    from rasterio.features import rasterize, shapes
    from shapely.geometry import Polygon, box

    dim = tile_m // cell_m
    if wc_grid.shape != (dim, dim):
        raise ValueError(f"Expected {(dim, dim)} grid, got {wc_grid.shape}")

    sat_tree = wc_grid == WC_TREE
    if tcd_grid is not None:
        sat_tree = (sat_tree & (tcd_grid >= 20)) | (tcd_grid >= 35)
    if not sat_tree.any():
        return []

    # Tile-local transform: row 0 = north edge (tile_m), decreasing south by cell_m.
    local_tf = Affine(float(cell_m), 0.0, 0.0, 0.0, -float(cell_m), float(tile_m))

    # Exclude built-up pixels (dilated 32 m to keep suburban yards treeless unless mapped in OSM)
    # and water/nodata pixels (dilated 32 m to keep coastal banks clean).
    excl_mask = _dilate_mask(wc_grid == WC_BUILT, 2) | _dilate_mask(
        (wc_grid == WC_WATER) | (wc_grid == 0), 2
    )
    if pre_excl_mask is not None:
        excl_mask |= pre_excl_mask

    # Dilate existing mapped OSM woodlands slightly (16 m) to avoid sliver rings at borders.
    if existing_geoms_local:
        osm_rast = rasterize(
            [(g, 1) for g in existing_geoms_local if not g.is_empty],
            out_shape=(dim, dim),
            transform=local_tf,
            fill=0,
            dtype=np.uint8,
            all_touched=True,
        ) > 0
        excl_mask |= _dilate_mask(osm_rast, 1)

    # Rasterize exclusion vectors (roads, waters, runways, airfields, building boxes).
    vec_shapes = [
        (g, 1) for g in (exclusion_geoms_local + building_geoms_local) if not g.is_empty
    ]
    if vec_shapes:
        vec_rast = rasterize(
            vec_shapes,
            out_shape=(dim, dim),
            transform=local_tf,
            fill=0,
            dtype=np.uint8,
            all_touched=True,
        ) > 0
        excl_mask |= vec_rast

    cand = (sat_tree & (~excl_mask)).astype(np.uint8)
    if not cand.any():
        return []

    tile_clip = box(0.0, 0.0, float(tile_m), float(tile_m))
    raw_min_area = float(min_pixels * cell_m * cell_m)
    min_area = raw_min_area * 0.75
    polys: list[Polygon] = []
    for geom_dict, val in shapes(cand, mask=cand > 0, connectivity=8, transform=local_tf):
        if int(val) != 1:
            continue
        coords = geom_dict.get("coordinates", ())
        if not coords or len(coords[0]) < 4:
            continue
        inners = [ring for ring in coords[1:] if len(ring) >= 4 and Polygon(ring).area >= 512.0]
        poly = Polygon(coords[0], inners)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty or poly.area < raw_min_area:
            continue
        poly = poly.simplify(SIMPLIFY_TOL_M, preserve_topology=True).intersection(tile_clip)
        if poly.is_empty:
            continue
        parts = ([poly] if poly.geom_type == "Polygon"
                 else [p for p in poly.geoms if p.geom_type == "Polygon"]
                 if poly.geom_type in ("MultiPolygon", "GeometryCollection")
                 else [])
        for part in parts:
            if not part.is_empty and part.area >= min_area:
                polys.append(part)
    return polys


def fuse_region_tiles(
    tiles: dict,
    spec,
    height_grid,
    exclusion: list,
    exclusion_tree,
    canopy_source: str,
    piece_cls,
    species_weights_fn,
    height_for_fn,
    project_fn,
    tile_m: int = 16000,
    cell_m: int = 16,
    worldcover_dir: Path | None = None,
    tcd_dir: Path | None = None,
) -> dict[str, int]:
    """Append WorldCover (+ optional TCD) gap-fill copses to region tiles in-place."""
    from shapely.affinity import translate
    from shapely.geometry import Polygon, box

    src_norm = normalize_canopy_source(canopy_source)
    if src_norm == "osm":
        return {"satPolygons": 0, "tilesScanned": 0}

    wc_paths = open_worldcover_paths(spec, cache_dir=worldcover_dir, auto_fetch=False)
    tcd_paths = sorted(tcd_dir.glob("*.tif")) if (tcd_dir is not None and tcd_dir.is_dir()) else []
    cells_dir = TERRAIN_ROOT / spec.theatre.id / "structures" / "cells"
    if not cells_dir.is_dir():
        cells_dir = None

    west, south, east, north = spec.theatre.bounds_m
    tx0 = math.floor(west / tile_m)
    tx1 = math.floor((east - 1e-6) / tile_m)
    ty0 = math.floor(south / tile_m)
    ty1 = math.floor((north - 1e-6) / tile_m)

    sat_count = 0
    tiles_scanned = 0
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            wc_grid = reproject_rasters_to_tile(
                wc_paths, tx, ty, spec.theatre.origin_e, spec.theatre.origin_n,
                tile_m, cell_m, resampling_name="nearest", dtype=np.uint8,
            )
            if not (wc_grid == WC_TREE).any():
                continue
            tiles_scanned += 1
            tcd_grid = None
            if tcd_paths and "tcd" in src_norm:
                tcd_grid = reproject_rasters_to_tile(
                    tcd_paths, tx, ty, spec.theatre.origin_e, spec.theatre.origin_n,
                    tile_m, cell_m, resampling_name="bilinear", dtype=np.uint8,
                )

            t_box = box(tx * tile_m, ty * tile_m, (tx + 1) * tile_m, (ty + 1) * tile_m)
            ox, oy = float(tx * tile_m), float(ty * tile_m)
            existing_local = []
            for p in tiles.get((tx, ty), ()):
                if len(p.rings) >= 1 and len(p.rings[0]) >= 3:
                    existing_local.append(Polygon(p.rings[0], p.rings[1:]))

            excl_local = []
            if exclusion_tree is not None:
                for idx in exclusion_tree.query(t_box):
                    excl_local.append(translate(exclusion[int(idx)], xoff=-ox, yoff=-oy))

            struct_mask = rasterize_structure_cells_mask(cells_dir, tx, ty, tile_m, cell_m)
            new_polys = extract_tile_gap_fill_polygons(
                wc_grid, existing_local, excl_local, [],
                cell_m=cell_m, tile_m=tile_m, tcd_grid=tcd_grid,
                pre_excl_mask=struct_mask,
            )
            # Clip gap-fill polygons inside theatre bounds if tile straddles edge.
            local_region = translate(box(west, south, east, north), xoff=-ox, yoff=-oy)
            for idx, poly in enumerate(new_polys):
                poly = poly.intersection(local_region)
                if poly.is_empty or poly.area < MIN_SAT_PIXELS * cell_m * cell_m * 0.75:
                    continue
                parts = ([poly] if poly.geom_type == "Polygon"
                         else [g for g in poly.geoms if g.geom_type == "Polygon"]
                         if poly.geom_type in ("MultiPolygon", "GeometryCollection")
                         else [])
                for part in parts:
                    if part.area < 400.0:
                        continue
                    c = part.representative_point()
                    elev = height_grid.height_at(c.x + ox, c.y + oy)
                    if elev <= 0.5:
                        continue
                    leaf = 2 if elev > 300.0 else 0
                    tags = {"leaf_type": "mixed" if leaf == 2 else "broadleaved"}
                    weights = species_weights_fn(tags, spec, elev, is_swamp=False)
                    h_val = height_for_fn(weights, is_swamp=False)
                    rings = [np.asarray(part.exterior.coords)[:-1]] + [
                        np.asarray(r.coords)[:-1] for r in part.interiors
                    ]
                    if any(len(r) >= 65000 for r in rings):
                        continue
                    sat_id = synthetic_osm_id(tx, ty, idx, rings[0])
                    tiles.setdefault((tx, ty), []).append(
                        piece_cls(osm_id=sat_id, leaf=leaf, weights=weights,
                                  rings=rings, height=h_val, swamp=False)
                    )
                    sat_count += 1
    return {"satPolygons": sat_count, "tilesScanned": tiles_scanned}
