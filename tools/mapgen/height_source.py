"""Offline height estimates for the structure tools (spec 0010 P5).

The structure pipeline needs a ground height for two estimates only: the
``elevation`` field of a building record and the valley depth that picks a
bridge type. The game samples its own terrain stack at run time; this module is
a best-effort offline lookup that works anywhere in the theatre.

Sources, first that covers the point wins:

1. the region's own terrain layer (``<root>/<region>/meta.json`` + heightmap),
   e.g. Normandy 25 m over ±20 km — sampled with the exact bilinear code the
   build used before P5;
2. ``europe-30m-tiles-1944`` (streamed 64 km tiles, zlib int16);
3. ``europe-90m-tiles-1944`` (same catalog format, raw int16);
4. ``europe-250m-1944``, ``europe-500m-1944``, ``europe-1944`` (single files).

Streamed tile indexing follows ``game/scripts/World/TiledDetailTerrain.cs``:
tile x grows east from ``-halfExtent``, tile y grows south from ``+halfExtent``,
the stride is ``tileStride`` samples, each tile stores ``tileSize = stride + 1``
samples and row 0 is the tile's **north** edge. Adjacent tiles overlap by one
sample, so a seam reads the same height from either side. Single-file layers
are south-to-north like ``Heightmap``.

Only installed sets are used (they are git-ignored); a missing set is skipped.
Tiles are decoded lazily with a small LRU. The shared polder/water mask
(``game/assets/water/polder-mask.json``, see ``water_mask.py``) decides whether
a negative sample is dry land (polders, Fens, Romney Marsh) or sea; without the
mask the historic rule applies (a sample ≤ 0 m falls through to the next
source, and a point with no land estimate is 0 m).
"""

from __future__ import annotations

import json
import math
import tomllib
import zlib
from collections import OrderedDict
from pathlib import Path

import numpy as np

from structures_common import CRS, ORIGIN_EASTING, ORIGIN_NORTHING, ROOT, TERRAIN_ROOT, THEATRES
import water_mask

TILE_SETS = ("europe-30m-tiles-1944", "europe-90m-tiles-1944")
LAYER_SETS = ("europe-250m-1944", "europe-500m-1944", "europe-1944")
MAX_TILES = 16          # decoded tiles kept per set (30 m tile ≈ 9 MB)


class _RegionLayer:
    """The region's own heightmap: P5 keeps the pre-P5 bilinear code verbatim."""

    allow_negative = True

    def __init__(self, directory: Path):
        meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
        if meta.get("rowOrder", "south-to-north") != "south-to-north":
            raise ValueError(f"{directory}: unsupported row order "
                             f"{meta.get('rowOrder')!r}")
        self.width = int(meta["width"])
        self.height = int(meta["height"])
        self.spacing = float(meta["spacingMeters"])
        self.half = float(meta["halfExtentMeters"])
        raw = np.fromfile(directory / meta["heightmapFile"], dtype="<i2")
        if raw.size != self.width * self.height:
            raise ValueError(f"{directory}: heightmap has {raw.size} samples, "
                             f"expected {self.width * self.height}")
        self.grid = raw.reshape(self.height, self.width).astype(np.float32)

    def sample(self, x: float, y: float) -> float | None:
        if abs(x) > self.half or abs(y) > self.half:
            return None
        width, height = self.width, self.height
        fx = min(max((x + self.half) / self.spacing, 0.0), width - 1.0)
        fy = min(max((y + self.half) / self.spacing, 0.0), height - 1.0)
        x0, y0 = int(fx), int(fy)
        x1, y1 = min(x0 + 1, width - 1), min(y0 + 1, height - 1)
        tx, ty = fx - x0, fy - y0
        grid = self.grid
        bottom = grid[y0, x0] + (grid[y0, x1] - grid[y0, x0]) * tx
        top = grid[y1, x0] + (grid[y1, x1] - grid[y1, x0]) * tx
        return float(bottom + (top - bottom) * ty)


class _Layer:
    """A single-file continental layer (south-to-north rows, ±half extent)."""

    allow_negative = False

    def __init__(self, directory: Path):
        meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
        if meta.get("rowOrder", "south-to-north") != "south-to-north":
            raise ValueError(f"{directory}: unsupported row order "
                             f"{meta.get('rowOrder')!r}")
        self.path = directory / meta["heightmapFile"]
        self.width = int(meta["width"])
        self.height = int(meta["height"])
        self.spacing = float(meta["spacingMeters"])
        self.half = float(meta["halfExtentMeters"])
        self._grid = None

    @property
    def grid(self) -> np.ndarray:
        if self._grid is None:
            # Demand-paged: the 250 m layer is a 500 MB int16 grid.
            self._grid = np.memmap(self.path, dtype="<i2", mode="r",
                                   shape=(self.height, self.width))
        return self._grid

    def sample(self, x: float, y: float) -> float | None:
        if abs(x) > self.half or abs(y) > self.half:
            return None
        fx = min(max((x + self.half) / self.spacing, 0.0), self.width - 1.0)
        fy = min(max((y + self.half) / self.spacing, 0.0), self.height - 1.0)
        x0, y0 = int(fx), int(fy)
        x1, y1 = min(x0 + 1, self.width - 1), min(y0 + 1, self.height - 1)
        tx, ty = fx - x0, fy - y0
        grid = self.grid
        h00 = float(grid[y0, x0])
        h10 = float(grid[y0, x1])
        h01 = float(grid[y1, x0])
        h11 = float(grid[y1, x1])
        bottom = h00 + (h10 - h00) * tx
        top = h01 + (h11 - h01) * tx
        height = bottom + (top - bottom) * ty
        # Negative heights are real in the polders; HeightSource decides with
        # the shared water mask whether the value is land or sea.
        return height


class _TileSet:
    """A streamed height-tile bundle (catalog.json + tiles/*.r16[z])."""

    allow_negative = False

    def __init__(self, directory: Path):
        catalog = json.loads((directory / "catalog.json").read_text(encoding="utf-8"))
        self.directory = directory
        self.spacing = float(catalog["spacing"])
        self.half = float(catalog["halfExtent"])
        self.size = int(catalog["tileSize"])
        self.stride = int(catalog["tileStride"])
        self.per_axis = int(catalog["tilesPerAxis"])
        self.stride_m = self.stride * self.spacing
        self.entries = {(int(t["x"]), int(t["y"])): t for t in catalog["tiles"]}
        self._tiles: OrderedDict[tuple[int, int], np.ndarray] = OrderedDict()

    @property
    def tile_count(self) -> int:
        return len(self.entries)

    def _load(self, x: int, y: int) -> np.ndarray | None:
        entry = self.entries.get((x, y))
        if entry is None:
            return None            # all-ocean tiles are not written
        path = self.directory / entry["file"]
        if entry.get("compressed"):
            raw = zlib.decompress(path.read_bytes())
            grid = np.frombuffer(raw, dtype="<i2")
        else:
            grid = np.fromfile(path, dtype="<i2")
        if grid.size != self.size * self.size:
            raise ValueError(f"{path}: {grid.size} samples, "
                             f"expected {self.size * self.size}")
        return grid.reshape(self.size, self.size)

    def _tile(self, x: int, y: int) -> np.ndarray | None:
        key = (x, y)
        tile = self._tiles.get(key)
        if tile is not None:
            self._tiles.move_to_end(key)
            return tile
        tile = self._load(x, y)
        if tile is None:
            return None
        self._tiles[key] = tile
        while len(self._tiles) > MAX_TILES:
            self._tiles.popitem(last=False)
        return tile

    def sample(self, x: float, y: float) -> float | None:
        if abs(x) > self.half or abs(y) > self.half:
            return None
        tile_x = min(max(int(math.floor((x + self.half) / self.stride_m)), 0),
                     self.per_axis - 1)
        tile_y = min(max(int(math.floor((self.half - y) / self.stride_m)), 0),
                     self.per_axis - 1)
        tile = self._tile(tile_x, tile_y)
        if tile is None:
            return None

        west = -self.half + tile_x * self.stride_m
        north = self.half - tile_y * self.stride_m
        last = self.size - 1
        fx = (x - west) / self.spacing
        fy = (north - y) / self.spacing
        fx = min(max(fx, 0.0), float(last))
        fy = min(max(fy, 0.0), float(last))
        x0, y0 = int(fx), int(fy)
        x1, y1 = min(x0 + 1, last), min(y0 + 1, last)
        tx, ty = fx - x0, fy - y0
        h00 = float(tile[y0, x0])
        h10 = float(tile[y0, x1])
        h01 = float(tile[y1, x0])
        h11 = float(tile[y1, x1])
        bottom = h00 + (h10 - h00) * tx
        top = h01 + (h11 - h01) * tx
        height = bottom + (top - bottom) * ty
        # Negative heights are real in the polders; HeightSource decides with
        # the shared water mask whether the value is land or sea.
        return height


class _GeodeticSet:
    allow_negative = False
    density = 1200

    def __init__(self, directory: Path, *, crs: str = CRS,
                 origin_e: float = ORIGIN_EASTING,
                 origin_n: float = ORIGIN_NORTHING):
        from rasterio.warp import transform

        self.directory = directory
        self.crs = crs
        self.origin_e = float(origin_e)
        self.origin_n = float(origin_n)
        meta = json.loads((directory / "catalog.json").read_text())
        version = meta.get("version")
        if version not in (1, 2) or meta.get("dem") != "copernicus-glo90":
            raise ValueError(f"{directory}: unsupported geodetic height catalog")
        self.version = int(version)
        self.bounds = meta["bounds"]
        self.pages: set[tuple[int, int]] | None = (
            {(int(p[0]), int(p[1])) for p in meta.get("pages", [])}
            if self.version == 2 else None
        )
        self.transform = transform
        self._tiles = OrderedDict()

    def sample(self, x, y):
        lons, lats = self.transform(self.crs, "EPSG:4326",
                                    [x + self.origin_e], [y + self.origin_n])
        lon, lat = lons[0], lats[0]
        if self.version == 2:
            key = tx, ty = math.floor(lon), math.floor(lat)
            if self.pages is None or key not in self.pages:
                return 0.0
        else:
            w, s, e, n = self.bounds
            if not (w <= lon <= e and s <= lat <= n):
                raise ValueError(f"region height query outside geodetic coverage: {lon:.6f},{lat:.6f}")
            key = tx, ty = min(math.floor(lon), e - 1), min(math.floor(lat), n - 1)
        d = self.density
        tile = self._tiles.get(key)
        if tile is None:
            path = self.directory / f"h{d}" / f"{tx}_{ty}.bin"
            if self.version == 2 and not path.exists():
                return 0.0
            tile = np.frombuffer(zlib.decompress(path.read_bytes()), dtype="<i2").reshape(d + 1, d + 1)
            self._tiles[key] = tile
            if len(self._tiles) > MAX_TILES:
                self._tiles.popitem(last=False)
        else:
            self._tiles.move_to_end(key)
        u, v = (lon - tx) * d, (ty + 1 - lat) * d
        i, j = min(int(u), d - 1), min(int(v), d - 1)
        a = float(tile[j, i]) * (i + 1 - u) + float(tile[j, i + 1]) * (u - i)
        b = float(tile[j + 1, i]) * (i + 1 - u) + float(tile[j + 1, i + 1]) * (u - i)
        return a + (b - a) * (v - j)


class HeightSource:
    """Callable ``(east, north) -> metres`` over every installed height set."""

    def __init__(self, region_id: str, root: Path = TERRAIN_ROOT,
                 water_mask_path: Path | str | None = None, *,
                 include_region: bool = True, sea_level_floor: bool = False):
        self.sources: list[_RegionLayer | _Layer | _TileSet | _GeodeticSet] = []
        self.found: list[str] = []
        self.sea_level_floor = sea_level_floor
        region_cfg: dict = {}
        config = THEATRES / region_id / "structures.toml"
        if config.is_file():
            region_cfg = tomllib.loads(config.read_text()).get("region", {})
        crs = region_cfg.get("crs", CRS)
        origin_e = float(region_cfg.get("origin_e", ORIGIN_EASTING))
        origin_n = float(region_cfg.get("origin_n", ORIGIN_NORTHING))

        if water_mask_path is None:
            if crs == CRS:
                candidate = ROOT / "game" / "assets" / "water" / "polder-mask.json"
                water_mask_path = candidate if candidate.exists() else None
            else:
                water_mask_path = None
        self.mask = water_mask.load(water_mask_path)

        height_source = region_cfg.get("height_source")
        if height_source == "geodetic":
            height_pack = str(region_cfg.get("height_pack") or "europe-geodetic-1944")
            directory = Path(root) / height_pack
            self.sources.append(_GeodeticSet(
                directory, crs=crs, origin_e=origin_e, origin_n=origin_n))
            self.found.append(f"{height_pack} GLO-90")
            return
        if height_source is not None:
            raise ValueError(f"{config}: unsupported region height_source {height_source!r}")

        region_dir = Path(root) / region_id
        region_meta = region_dir / "meta.json"
        if include_region and region_meta.exists():
            heightmap = json.loads(region_meta.read_text(encoding="utf-8")).get(
                "heightmapFile", "heightmap.r16")
            if (region_dir / heightmap).exists():
                layer = _RegionLayer(region_dir)
                self.sources.append(layer)
                self.found.append(f"{region_id} {layer.spacing:g} m "
                                  f"(±{layer.half / 1000:g} km)")

        for name in TILE_SETS:
            directory = Path(root) / name
            if (directory / "catalog.json").exists():
                tiles = _TileSet(directory)
                self.sources.append(tiles)
                self.found.append(f"{name} {tiles.spacing:g} m "
                                  f"({tiles.tile_count} tiles)")

        for name in LAYER_SETS:
            directory = Path(root) / name
            meta_path = directory / "meta.json"
            if not meta_path.exists():
                continue
            heightmap = json.loads(meta_path.read_text(encoding="utf-8")).get(
                "heightmapFile", "heightmap.r16")
            if not (directory / heightmap).exists():
                continue
            layer = _Layer(directory)
            self.sources.append(layer)
            self.found.append(f"{name} {layer.spacing:g} m")

    def describe(self) -> str:
        parts = list(self.found)
        if self.mask is not None:
            parts.append(self.mask.describe())
        return ", ".join(parts) if parts else "none (constant 0 m)"

    def raw_sample(self, x: float, y: float) -> float:
        """Sample the first covering DEM source without clamping negative heights."""
        for source in self.sources:
            height = source.sample(x, y)
            if height is not None:
                return height
        return 0.0

    def __call__(self, x: float, y: float) -> float:
        for source in self.sources:
            height = source.sample(x, y)
            if height is None:
                continue
            if self.mask is not None and self.mask.covers(x, y):
                # Inside the mask, land below 0 m keeps its real height and
                # water is 0 m. Unknown cells fall back to the height rule.
                return 0.0 if self.mask.is_water(x, y, height) else height
            if height <= 0.0 and not source.allow_negative:
                if self.sea_level_floor:
                    return 0.0
                continue
            return height
        return 0.0
