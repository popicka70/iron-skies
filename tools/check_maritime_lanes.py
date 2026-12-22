#!/usr/bin/env python3
"""Validate continental maritime ports, cruising lanes, and docked berths.

Checks 100% of lanes (including North Sea, Baltic, Mediterranean, North Africa,
Black Sea, and navigable rivers), 100% of ports, and 100% of docked berths against:
  * ``europe-geodetic-1944/h300`` (Copernicus GLO-90, [-14..42, 26..64] deg)
  * ``europe-1944/heightmap.r16`` & ``landcover.png`` (ETOPO1 +/-2000 km)
  * ``normandy-1944/heightmap.r16`` & ``landcover.png`` (Copernicus GLO-30 +/-20 km)
  * ``game/assets/water/polder-mask.json`` (1944 land/water override grid)
  * ``water-*/water/*.water`` (WS01 8 km high-res inland/coastal waterway tiles)

Also enforces:
  * Valid ``originPortId`` / ``destPortId`` references against ``maritime_ports.json``
  * Non-overlapping docked berths (``dist >= 0.6 * (L1 + L2) + 40 m``)
  * Valid ``vessels.json`` ``modelPath`` GLB files on disk for every referenced vessel ID
  * Valid ``deckAaaMountIds`` and ``hazardProfileId`` cross-references
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools" / "mapgen"))
import water_mask as wm_mod  # noqa: E402

ORIGIN_EASTING = 691506.364
ORIGIN_NORTHING = 5455241.9
CRS = "EPSG:32630"
WATER_TILE_SIZE = 8000
WATER_MAGIC = 0x31305357  # "WS01"
DEFAULT_TERRAIN_FALLBACK_ROOT = Path("/home/pavel/GitHub/iron-skies/game/assets/terrain")
SAMPLE_STEP_M = 500.0
RIVER_SAMPLE_STEP_M = 200.0
OPEN_SEA_CLEARANCE_M = 1200.0
APPROACH_CLEARANCE_M = 250.0
BERTH_MIN_CLEARANCE_M = 100.0
PORT_APPROACH_MIN_CLEARANCE_M = 250.0


_WGS84_A = 6378137.0
_WGS84_F = 1.0 / 298.257223563
_WGS84_N = _WGS84_F / (2.0 - _WGS84_F)
_N2, _N3, _N4 = _WGS84_N**2, _WGS84_N**3, _WGS84_N**4
_A_HAT = (_WGS84_A / (1.0 + _WGS84_N)) * (1.0 + _N2 / 4.0 + _N4 / 64.0) * 0.9996
_E_ECC = math.sqrt(_WGS84_F * (2.0 - _WGS84_F))
_LON0 = math.radians(-3.0)
_ALPHA = (
    0.5 * _WGS84_N - (2.0 / 3.0) * _N2 + (5.0 / 16.0) * _N3 + (41.0 / 180.0) * _N4,
    (13.0 / 48.0) * _N2 - (3.0 / 5.0) * _N3 + (557.0 / 1440.0) * _N4,
    (61.0 / 240.0) * _N3 - (103.0 / 140.0) * _N4,
    (49561.0 / 161280.0) * _N4,
)
_BETA = (
    0.5 * _WGS84_N - (2.0 / 3.0) * _N2 + (37.0 / 96.0) * _N3 - (1.0 / 360.0) * _N4,
    (1.0 / 48.0) * _N2 + (1.0 / 15.0) * _N3 - (437.0 / 1440.0) * _N4,
    (17.0 / 480.0) * _N3 - (37.0 / 840.0) * _N4,
    (4397.0 / 161280.0) * _N4,
)
_DELTA = (
    2.0 * _WGS84_N - (2.0 / 3.0) * _N2 - 2.0 * _N3 + (116.0 / 45.0) * _N4,
    (7.0 / 3.0) * _N2 - (8.0 / 5.0) * _N3 - (227.0 / 45.0) * _N4,
    (56.0 / 15.0) * _N3 - (136.0 / 35.0) * _N4,
    (4279.0 / 630.0) * _N4,
)


def latlon_to_local(lat: float, lon: float) -> tuple[float, float]:
    phi = math.radians(lat)
    lam = math.radians(lon) - _LON0
    sin_p = math.sin(phi)
    t = math.sinh(math.atanh(sin_p) - _E_ECC * math.atanh(_E_ECC * sin_p))
    xi0 = math.atan2(t, math.cos(lam))
    eta0 = math.atanh(math.sin(lam) / math.hypot(1.0, t))
    xi = xi0 + (
        _ALPHA[0] * math.sin(2.0 * xi0) * math.cosh(2.0 * eta0)
        + _ALPHA[1] * math.sin(4.0 * xi0) * math.cosh(4.0 * eta0)
        + _ALPHA[2] * math.sin(6.0 * xi0) * math.cosh(6.0 * eta0)
        + _ALPHA[3] * math.sin(8.0 * xi0) * math.cosh(8.0 * eta0)
    )
    eta = eta0 + (
        _ALPHA[0] * math.cos(2.0 * xi0) * math.sinh(2.0 * eta0)
        + _ALPHA[1] * math.cos(4.0 * xi0) * math.sinh(4.0 * eta0)
        + _ALPHA[2] * math.cos(6.0 * xi0) * math.sinh(6.0 * eta0)
        + _ALPHA[3] * math.cos(8.0 * xi0) * math.sinh(8.0 * eta0)
    )
    return (500000.0 + _A_HAT * eta) - ORIGIN_EASTING, (_A_HAT * xi) - ORIGIN_NORTHING


def local_to_latlon(east_m: float, north_m: float) -> tuple[float, float]:
    xi = (north_m + ORIGIN_NORTHING) / _A_HAT
    eta = (east_m + ORIGIN_EASTING - 500000.0) / _A_HAT
    xi0 = xi - (
        _BETA[0] * math.sin(2.0 * xi) * math.cosh(2.0 * eta)
        + _BETA[1] * math.sin(4.0 * xi) * math.cosh(4.0 * eta)
        + _BETA[2] * math.sin(6.0 * xi) * math.cosh(6.0 * eta)
        + _BETA[3] * math.sin(8.0 * xi) * math.cosh(8.0 * eta)
    )
    eta0 = eta - (
        _BETA[0] * math.cos(2.0 * xi) * math.sinh(2.0 * eta)
        + _BETA[1] * math.cos(4.0 * xi) * math.sinh(4.0 * eta)
        + _BETA[2] * math.cos(6.0 * xi) * math.sinh(6.0 * eta)
        + _BETA[3] * math.cos(8.0 * xi) * math.sinh(8.0 * eta)
    )
    chi = math.asin(max(-1.0, min(1.0, math.sin(xi0) / math.cosh(eta0))))
    phi = chi + (
        _DELTA[0] * math.sin(2.0 * chi)
        + _DELTA[1] * math.sin(4.0 * chi)
        + _DELTA[2] * math.sin(6.0 * chi)
        + _DELTA[3] * math.sin(8.0 * chi)
    )
    lam = _LON0 + math.atan2(math.sinh(eta0), math.cos(xi0))
    return math.degrees(phi), math.degrees(lam)


class TerrainGrid:
    """Matches game/scripts/World/Heightmap.cs and landcover.png encoding exactly."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
        if meta["rowOrder"] != "south-to-north":
            raise ValueError(f"{directory}: unsupported rowOrder {meta['rowOrder']!r}")
        self.id: str = meta["id"]
        self.width = int(meta["width"])
        self.height = int(meta["height"])
        self.spacing = float(meta["spacingMeters"])
        self.half_extent = float(meta["halfExtentMeters"])
        raw = np.fromfile(directory / meta["heightmapFile"], dtype="<i2")
        if raw.size != self.width * self.height:
            raise ValueError(f"{directory}: heightmap size mismatch")
        self.heights = raw.reshape(self.height, self.width)

        lc_path = directory / "landcover.png"
        if lc_path.exists():
            rgba = np.asarray(Image.open(lc_path).convert("RGBA"))
            self.lc_water = rgba[..., 0] > 127  # north-to-south
            self.lc_size = rgba.shape[0]
        else:
            self.lc_water = None
            self.lc_size = 0

    def covers(self, east_m: float, north_m: float, margin_m: float = 0.0) -> bool:
        lim = self.half_extent - margin_m
        return -lim <= east_m <= lim and -lim <= north_m <= lim

    def height_at(self, east_m: float, north_m: float) -> float:
        fx = (east_m + self.half_extent) / self.spacing
        fy = (north_m + self.half_extent) / self.spacing
        fx = max(0.0, min(self.width - 1.0, fx))
        fy = max(0.0, min(self.height - 1.0, fy))
        x0 = int(fx)
        y0 = int(fy)
        x1 = min(x0 + 1, self.width - 1)
        y1 = min(y0 + 1, self.height - 1)
        tx = fx - x0
        ty = fy - y0
        h00 = float(self.heights[y0, x0])
        h10 = float(self.heights[y0, x1])
        h01 = float(self.heights[y1, x0])
        h11 = float(self.heights[y1, x1])
        bottom = h00 + (h10 - h00) * tx
        top = h01 + (h11 - h01) * tx
        return bottom + (top - bottom) * ty

    def landcover_is_water(self, east_m: float, north_m: float) -> bool | None:
        if self.lc_water is None:
            return None
        u = (east_m + self.half_extent) / (2.0 * self.half_extent)
        v = (self.half_extent - north_m) / (2.0 * self.half_extent)
        col = max(0, min(self.lc_size - 1, int(u * self.lc_size)))
        row = max(0, min(self.lc_size - 1, int(v * self.lc_size)))
        return bool(self.lc_water[row, col])


class GeodeticGrid:
    """Matches game/scripts/World/GeodeticTerrain.cs h300 (Copernicus GLO-90) layout."""

    def __init__(self, directory: Path, density: int = 300) -> None:
        self.directory = directory
        self.density = density
        self.hdir = directory / f"h{density}"
        self.available = False
        self.bounds = (0, 0, 0, 0)
        self._cache: dict[tuple[int, int], np.ndarray | None] = {}
        cat_path = directory / "catalog.json"
        if cat_path.exists() and self.hdir.exists():
            cat = json.loads(cat_path.read_text(encoding="utf-8"))
            b = cat.get("bounds", [0, 0, 0, 0])
            self.bounds = (int(b[0]), int(b[1]), int(b[2]), int(b[3]))
            self.available = True

    def covers_ll(self, lat: float, lon: float) -> bool:
        if not self.available:
            return False
        w, s, e, n = self.bounds
        return w <= lon <= e and s <= lat <= n

    def _load(self, key: tuple[int, int]) -> np.ndarray | None:
        if key in self._cache:
            return self._cache[key]
        path = self.hdir / f"{key[0]}_{key[1]}.bin"
        if not path.exists():
            self._cache[key] = None
            return None
        raw = zlib.decompress(path.read_bytes())
        side = self.density + 1
        arr = np.frombuffer(raw, dtype="<i2").reshape(side, side)
        self._cache[key] = arr
        return arr

    def sample_ll(self, lat: float, lon: float) -> tuple[float, float] | None:
        """Returns (bilinear_height_m, max_cell_corner_m) or None if uncovered."""
        if not self.covers_ll(lat, lon):
            return None
        w, s, e, n = self.bounds
        kw = min(int(math.floor(lon)), e - 1)
        ks = min(int(math.floor(lat)), n - 1)
        page = self._load((kw, ks))
        if page is None:
            return None
        x = (lon - kw) * self.density
        y = (ks + 1.0 - lat) * self.density
        i = max(0, min(self.density - 1, int(x)))
        j = max(0, min(self.density - 1, int(y)))
        tx = x - i
        ty = y - j
        h00 = float(page[j, i])
        h10 = float(page[j, i + 1])
        h01 = float(page[j + 1, i])
        h11 = float(page[j + 1, i + 1])
        top = h00 + (h10 - h00) * tx
        bot = h01 + (h11 - h01) * tx
        return top + (bot - top) * ty, max(h00, h10, h01, h11)


class WaterwayTileIndex:
    """Read-only index over installed water-*/water/*.water (WS01) tiles."""

    def __init__(self, terrain_root: Path) -> None:
        self.paths: dict[tuple[int, int], Path] = {}
        self.inland: set[tuple[int, int]] = set()
        self._cache: dict[tuple[int, int], tuple[np.ndarray, np.ndarray] | None] = {}
        if not terrain_root.exists():
            return
        priorities: dict[tuple[int, int], int] = {}
        for entry in sorted(terrain_root.iterdir()):
            if not entry.is_dir() or not entry.name.startswith("water-"):
                continue
            water_dir = entry / "water"
            manifest_path = water_dir / "manifest.json"
            if not manifest_path.exists():
                continue
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if (
                manifest.get("version") != 1
                or manifest.get("tileSize") != WATER_TILE_SIZE
                or manifest.get("crs") != CRS
            ):
                continue
            origin = manifest.get("origin", [0.0, 0.0])
            if abs(origin[0] - ORIGIN_EASTING) > 0.01 or abs(origin[1] - ORIGIN_NORTHING) > 0.01:
                continue
            inland_set = {(int(t[0]), int(t[1])) for t in manifest.get("inlandTiles", [])}
            owned_set = {(int(t[0]), int(t[1])) for t in manifest.get("ownedTiles", [])}
            for t in manifest.get("tiles", []):
                key = (int(t[0]), int(t[1]))
                tile_path = water_dir / f"{key[0]}_{key[1]}.water"
                if not tile_path.exists():
                    continue
                prio = 1 if key in owned_set else 0
                if key not in priorities or prio > priorities[key]:
                    priorities[key] = prio
                    self.paths[key] = tile_path
                    if key in inland_set:
                        self.inland.add(key)
                    else:
                        self.inland.discard(key)

    def _load(self, key: tuple[int, int]) -> tuple[np.ndarray, np.ndarray] | None:
        if key in self._cache:
            return self._cache[key]
        path = self.paths.get(key)
        if path is None:
            self._cache[key] = None
            return None
        data = path.read_bytes()
        if len(data) < 12:
            self._cache[key] = None
            return None
        magic, vcount, icount = struct.unpack_from("<III", data, 0)
        if magic != WATER_MAGIC or len(data) != 12 + 12 * vcount + 4 * icount:
            self._cache[key] = None
            return None
        verts = np.frombuffer(data, dtype="<f4", count=vcount * 3, offset=12).reshape(vcount, 3)
        tris = np.frombuffer(data, dtype="<u4", count=icount, offset=12 + 12 * vcount).reshape(-1, 3)
        en = verts[:, :2].astype(np.float64)
        self._cache[key] = (en, tris)
        return self._cache[key]

    def sample(self, east_m: float, north_m: float) -> tuple[bool, bool] | None:
        """Returns (is_water, is_inland) if tile covers point, else None."""
        tx = math.floor(east_m / WATER_TILE_SIZE)
        ty = math.floor(north_m / WATER_TILE_SIZE)
        key = (tx, ty)
        if key not in self.paths:
            return None
        loaded = self._load(key)
        if loaded is None:
            return None
        en, tris = loaded
        lx = east_m - tx * WATER_TILE_SIZE
        ly = north_m - ty * WATER_TILE_SIZE
        a = en[tris[:, 0]]
        b = en[tris[:, 1]]
        c = en[tris[:, 2]]
        minx = np.minimum(np.minimum(a[:, 0], b[:, 0]), c[:, 0])
        maxx = np.maximum(np.maximum(a[:, 0], b[:, 0]), c[:, 0])
        miny = np.minimum(np.minimum(a[:, 1], b[:, 1]), c[:, 1])
        maxy = np.maximum(np.maximum(a[:, 1], b[:, 1]), c[:, 1])
        cand = np.nonzero((lx >= minx) & (lx <= maxx) & (ly >= miny) & (ly <= maxy))[0]
        if cand.size == 0:
            return False, (key in self.inland)
        ac = a[cand]
        bc = b[cand]
        cc = c[cand]
        bx = bc[:, 0] - ac[:, 0]
        bn = bc[:, 1] - ac[:, 1]
        cx = cc[:, 0] - ac[:, 0]
        cn = cc[:, 1] - ac[:, 1]
        det = bx * cn - bn * cx
        dx = lx - ac[:, 0]
        dn = ly - ac[:, 1]
        valid = np.abs(det) > 1e-6
        if not np.any(valid):
            return False, (key in self.inland)
        det = det[valid]
        dx = dx[valid]
        dn = dn[valid]
        bx = bx[valid]
        bn = bn[valid]
        cx = cx[valid]
        cn = cn[valid]
        u = (dx * cn - dn * cx) / det
        v = (bx * dn - bn * dx) / det
        hit = bool(np.any((u >= -1e-6) & (v >= -1e-6) & (u + v <= 1.0 + 1e-6)))
        return hit, (key in self.inland)


class WaterOracle:
    def __init__(self, terrain_root: Path) -> None:
        self.terrain_root = terrain_root
        eu_dir = terrain_root / "europe-1944"
        if not (eu_dir / "meta.json").exists():
            eu_dir = REPO_ROOT / "game" / "assets" / "terrain" / "europe-1944"
        norm_dir = terrain_root / "normandy-1944"
        if not (norm_dir / "meta.json").exists():
            norm_dir = REPO_ROOT / "game" / "assets" / "terrain" / "normandy-1944"
        self.europe = TerrainGrid(eu_dir)
        self.normandy = TerrainGrid(norm_dir)
        self.geodetic = GeodeticGrid(terrain_root / "europe-geodetic-1944", density=300)
        self.polder = wm_mod.load(REPO_ROOT / "game" / "assets" / "water" / "polder-mask.json")
        self.waterways = WaterwayTileIndex(terrain_root)

    def check_point(self, east_m: float, north_m: float) -> dict[str, object]:
        eu_cov = self.europe.covers(east_m, north_m)
        eu_h = self.europe.height_at(east_m, north_m) if eu_cov else float("nan")
        eu_lc = self.europe.landcover_is_water(east_m, north_m) if eu_cov else None
        pm_cls = self.polder.class_at(east_m, north_m) if self.polder is not None else wm_mod.WaterClass.UNKNOWN
        ww = self.waterways.sample(east_m, north_m)
        norm_cov = self.normandy.covers(east_m, north_m)
        norm_h = self.normandy.height_at(east_m, north_m) if norm_cov else None
        norm_lc = self.normandy.landcover_is_water(east_m, north_m) if norm_cov else None

        lat, lon = local_to_latlon(east_m, north_m)
        geo = self.geodetic.sample_ll(lat, lon)
        geo_h = geo[0] if geo is not None else float("nan")
        geo_max = geo[1] if geo is not None else float("nan")
        geo_sea = (geo is not None) and (geo_h <= 0.05) and (geo_max <= 0.05)

        if ww is not None:
            ww_ok, ww_inland = ww
        else:
            ww_ok, ww_inland = None, False

        # Strict polder overrides first.
        if pm_cls == wm_mod.WaterClass.LAND:
            is_water = False
            eu_ok = False
        elif pm_cls == wm_mod.WaterClass.WATER:
            is_water = True
            eu_ok = True
        else:
            if eu_cov:
                # Inside europe-1944 (+/-2000 km): require bathymetry < 0 & landcover water
                # (or verified WS01 polygon). Also reject if GLO-90 geodetic DEM says solid land > 2 m.
                eu_ok = (eu_h < 0.0) and (eu_lc is not False)
                if geo is not None and geo_h > 2.0 and ww_ok is not True:
                    eu_ok = False
            else:
                # Outside +/-2000 km (Aegean, E Med, Egypt, Black Sea): use GLO-90 geodetic sea (== 0 m).
                eu_ok = geo_sea

            norm_ok = None if norm_h is None else ((norm_h <= 0.05) and (norm_lc is not False))
            is_water = (ww_ok is True) or (eu_ok and (norm_ok is not False))
            if norm_ok is False and ww_ok is not True:
                is_water = False

        return {
            "is_water": is_water,
            "eu_ok": eu_ok,
            "eu_h": eu_h,
            "eu_lc": eu_lc,
            "geo_h": geo_h,
            "geo_max": geo_max,
            "pm_cls": pm_cls,
            "ww_ok": ww_ok,
            "ww_inland": ww_inland,
            "norm_h": norm_h,
            "lat": lat,
            "lon": lon,
        }

    def nearest_land_m(
        self, east_m: float, north_m: float, max_radius_m: float, step_m: float = 250.0, rays: int = 16
    ) -> float:
        r = step_m
        while r <= max_radius_m + 1e-6:
            for k in range(rays):
                ang = (2.0 * math.pi * k) / rays
                pe = east_m + math.cos(ang) * r
                pn = north_m + math.sin(ang) * r
                if not self.check_point(pe, pn)["is_water"]:
                    return r
            r += step_m
        return max_radius_m + step_m


def _load_vessel_catalog() -> tuple[dict[str, dict], list[str]]:
    errors: list[str] = []
    vessels_data = json.loads((REPO_ROOT / "game" / "assets" / "vehicles" / "vessels.json").read_text("utf-8"))
    aaa_data = json.loads((REPO_ROOT / "game" / "assets" / "combat" / "aaa_catalog.json").read_text("utf-8"))
    hazard_data = json.loads(
        (REPO_ROOT / "game" / "assets" / "structures" / "hazard_properties.json").read_text("utf-8")
    )

    vessels_by_id: dict[str, dict] = {}
    aaa_ids = {e["id"] for e in aaa_data["equipment"]}
    hazard_ids = {p["id"] for p in hazard_data["profiles"]}

    for v in vessels_data["vessels"]:
        vid = v["id"]
        vessels_by_id[vid] = v
        for m in v.get("deckAaaMountIds", []):
            if m not in aaa_ids:
                errors.append(f"vessels.json:{vid}: unknown deckAaaMountId '{m}'")
        hp = v.get("hazardProfileId", "")
        if hp and hp not in hazard_ids:
            errors.append(f"vessels.json:{vid}: unknown hazardProfileId '{hp}'")

    return vessels_by_id, errors


def _check_vessel_glb(vid: str, vessels_by_id: dict[str, dict], context: str, errors: list[str]) -> None:
    spec = vessels_by_id.get(vid)
    if spec is None:
        errors.append(f"{context}: unknown vesselId '{vid}'")
        return
    mpath = (spec.get("modelPath") or "").strip()
    if not mpath:
        errors.append(f"{context}: vesselId '{vid}' has empty modelPath (procedural box fallback forbidden)")
        return
    if mpath.startswith("res://"):
        rel = mpath[len("res://") :]
        if not (REPO_ROOT / "game" / rel).exists():
            errors.append(f"{context}: vesselId '{vid}' missing GLB '{mpath}'")


def validate_catalogs(oracle: WaterOracle, verbose: bool = False) -> list[str]:
    vessels_by_id, errors = _load_vessel_catalog()
    checked_samples = 0

    # 1. Validate maritime_ports.json
    ports_path = REPO_ROOT / "game" / "assets" / "traffic" / "maritime_ports.json"
    port_ids: set[int] = set()
    port_count = 0
    if not ports_path.exists():
        errors.append("maritime_ports.json is missing")
    else:
        ports_data = json.loads(ports_path.read_text("utf-8"))
        if ports_data.get("version") != 1:
            errors.append(f"maritime_ports.json: expected version 1, got {ports_data.get('version')}")
        seen_pslugs: set[str] = set()
        for p in ports_data.get("ports", []):
            port_count += 1
            pid = int(p["portId"])
            pslug = str(p["id"])
            if pid <= 0 or pid in port_ids:
                errors.append(f"port {pslug}: invalid or duplicate portId {pid}")
            port_ids.add(pid)
            if pslug in seen_pslugs:
                errors.append(f"port {pslug}: duplicate id")
            seen_pslugs.add(pslug)
            ae = float(p["approachEastMeters"])
            an = float(p["approachNorthMeters"])
            info = oracle.check_point(ae, an)
            checked_samples += 1
            if not info["is_water"]:
                errors.append(
                    f"port {pslug} approach ({ae:.0f},{an:.0f} | {info['lat']:.4f}N,{info['lon']:.4f}E): "
                    f"NOT WATER eu_h={info['eu_h']} geo_h={info['geo_h']} ww={info['ww_ok']}"
                )
            else:
                clr = oracle.nearest_land_m(ae, an, PORT_APPROACH_MIN_CLEARANCE_M, step_m=125.0, rays=8)
                if clr < PORT_APPROACH_MIN_CLEARANCE_M:
                    errors.append(
                        f"port {pslug} approach ({info['lat']:.4f}N,{info['lon']:.4f}E): "
                        f"clearance {clr:.0f}m < {PORT_APPROACH_MIN_CLEARANCE_M:.0f}m"
                    )

    # 2. Validate 100% of maritime_lanes.json (ZERO skips!)
    lanes_data = json.loads((REPO_ROOT / "game" / "assets" / "traffic" / "maritime_lanes.json").read_text("utf-8"))
    if lanes_data.get("version") != 1:
        errors.append(f"maritime_lanes.json: expected version 1, got {lanes_data.get('version')}")

    seen_lane_ids: set[int] = set()
    seen_lane_names: set[str] = set()
    total_cruising = 0

    for lane in lanes_data["lanes"]:
        lid = int(lane["laneId"])
        lname = str(lane["id"])
        kind = str(lane["kind"])
        if lid in seen_lane_ids:
            errors.append(f"lane {lname}: duplicate laneId {lid}")
        seen_lane_ids.add(lid)
        if lname in seen_lane_names:
            errors.append(f"lane {lname}: duplicate id")
        seen_lane_names.add(lname)

        orig_pid = int(lane.get("originPortId", 0))
        dest_pid = int(lane.get("destPortId", 0))
        if orig_pid != 0 and orig_pid not in port_ids:
            errors.append(f"lane {lname}: unknown originPortId {orig_pid}")
        if dest_pid != 0 and dest_pid not in port_ids:
            errors.append(f"lane {lname}: unknown destPortId {dest_pid}")

        vcount = int(lane.get("vesselCount", 1))
        for vid in lane.get("vesselIds", []):
            _check_vessel_glb(vid, vessels_by_id, f"lane {lname}", errors)
        total_cruising += vcount

        wps = lane["waypoints"]
        if len(wps) < 2:
            errors.append(f"lane {lname}: fewer than 2 waypoints")
            continue

        is_river = kind == "RiverBarge"
        is_approach = (
            bool(lane.get("harbourApproach", False))
            or ("approach" in lname)
            or ("estuary" in lname)
            or ("rade" in lname)
            or ("normandy" in lname)
            or (orig_pid != 0 and dest_pid != 0)
        )
        req_clear = 0.0 if is_river else (APPROACH_CLEARANCE_M if is_approach else OPEN_SEA_CLEARANCE_M)
        step_m = RIVER_SAMPLE_STEP_M if is_river else SAMPLE_STEP_M

        lane_errs = 0
        min_clear_seen = float("inf")
        segments = list(range(len(wps) - 1))
        if lane.get("loop", False) and len(wps) > 2:
            segments.append(len(wps) - 1)

        for si in segments:
            a = wps[si]
            b = wps[(si + 1) % len(wps)]
            dx = float(b["eastM"]) - float(a["eastM"])
            dy = float(b["northM"]) - float(a["northM"])
            seg_len = math.hypot(dx, dy)
            steps = max(1, int(math.ceil(seg_len / step_m)))
            end_k = steps if si == segments[-1] else steps - 1
            for k in range(end_k + 1):
                t = k / steps
                e = float(a["eastM"]) + dx * t
                n = float(a["northM"]) + dy * t
                info = oracle.check_point(e, n)
                checked_samples += 1
                if not info["is_water"]:
                    errors.append(
                        f"lane {lname} seg {si} t={t:.2f} ({e:.0f},{n:.0f} | {info['lat']:.4f}N,{info['lon']:.4f}E): "
                        f"NOT WATER eu_h={info['eu_h']} geo_h={info['geo_h']} ww={info['ww_ok']}"
                    )
                    lane_errs += 1
                    continue
                if req_clear > 0.0:
                    clear_m = oracle.nearest_land_m(e, n, req_clear, step_m=250.0, rays=8)
                    min_clear_seen = min(min_clear_seen, clear_m)
                    if clear_m < req_clear:
                        errors.append(
                            f"lane {lname} seg {si} t={t:.2f} ({e:.0f},{n:.0f} | {info['lat']:.4f}N,{info['lon']:.4f}E): "
                            f"clearance {clear_m:.0f}m < required {req_clear:.0f}m"
                        )
                        lane_errs += 1

        if verbose or lane_errs > 0:
            status = "OK" if lane_errs == 0 else f"FAIL({lane_errs})"
            clr_str = "river" if is_river else f"{min_clear_seen:.0f}m"
            print(f"[{status}] lane {lid} {lname}: kind={kind} vessels={vcount} min_clear={clr_str}")

    # 3. Validate 100% of maritime_berths.json + inter-berth hull clearance
    berths_path = REPO_ROOT / "game" / "assets" / "traffic" / "maritime_berths.json"
    berth_count = 0
    placed_berths: list[tuple[str, float, float, float]] = []
    if berths_path.exists():
        berths_data = json.loads(berths_path.read_text("utf-8"))
        if berths_data.get("version") != 1:
            errors.append(f"maritime_berths.json: expected version 1, got {berths_data.get('version')}")
        seen_bids: set[int] = set()
        seen_bnames: set[str] = set()
        for b in berths_data["berths"]:
            berth_count += 1
            bid = int(b["berthId"])
            bname = str(b["id"])
            if bid in seen_bids:
                errors.append(f"berth {bname}: duplicate berthId {bid}")
            seen_bids.add(bid)
            if bname in seen_bnames:
                errors.append(f"berth {bname}: duplicate id")
            seen_bnames.add(bname)
            vid = str(b["vesselId"])
            _check_vessel_glb(vid, vessels_by_id, f"berth {bname}", errors)
            e = float(b["eastMeters"])
            n = float(b["northMeters"])
            info = oracle.check_point(e, n)
            checked_samples += 1
            clear_m = oracle.nearest_land_m(e, n, 300.0, step_m=50.0, rays=8) if info["is_water"] else 0.0
            if not info["is_water"]:
                errors.append(
                    f"berth {bname} ({b['harbour']} | {e:.0f},{n:.0f} | {info['lat']:.4f}N,{info['lon']:.4f}E): "
                    f"NOT WATER eu_h={info['eu_h']} geo_h={info['geo_h']} ww={info['ww_ok']}"
                )
            elif clear_m < BERTH_MIN_CLEARANCE_M:
                errors.append(
                    f"berth {bname} ({b['harbour']} | {e:.0f},{n:.0f} | {info['lat']:.4f}N,{info['lon']:.4f}E): "
                    f"clearance {clear_m:.0f}m < {BERTH_MIN_CLEARANCE_M:.0f}m"
                )
            vlen = float(vessels_by_id.get(vid, {}).get("lengthM", 100.0))
            placed_berths.append((bname, e, n, vlen))

        # Check pairwise non-overlap across all berths.
        for i in range(len(placed_berths)):
            n1, e1, y1, l1 = placed_berths[i]
            for j in range(i + 1, len(placed_berths)):
                n2, e2, y2, l2 = placed_berths[j]
                if abs(e1 - e2) > 600.0 or abs(y1 - y2) > 600.0:
                    continue
                dist = math.hypot(e1 - e2, y1 - y2)
                req = 0.6 * (l1 + l2) + 40.0
                if dist < req:
                    errors.append(
                        f"berth overlap: '{n1}' & '{n2}' dist={dist:.1f}m < required {req:.1f}m"
                    )

    print(
        f"Summary: terrain_root={oracle.terrain_root}, geodetic={oracle.geodetic.available}, "
        f"water_tiles={len(oracle.waterways.paths)}, ports={port_count}, "
        f"total_lanes={len(lanes_data['lanes'])}, skipped_lanes=0, "
        f"cruising_vessels={total_cruising}, berths={berth_count}, "
        f"samples_checked={checked_samples}, violations={len(errors)}"
    )
    return errors


def probe_coords(oracle: WaterOracle, specs: list[str]) -> None:
    for spec in specs:
        parts = [p.strip() for p in spec.split(",")]
        if len(parts) == 3 and parts[0].startswith("ll:"):
            lat, lon = float(parts[0][3:]), float(parts[1])
            e, n = latlon_to_local(lat, lon)
            label = parts[2]
        elif len(parts) == 3 and parts[0].startswith("en:"):
            e, n = float(parts[0][3:]), float(parts[1])
            lat, lon = local_to_latlon(e, n)
            label = parts[2]
        else:
            print(f"Bad probe spec '{spec}' (use ll:lat,lon,label or en:e,n,label)")
            continue
        info = oracle.check_point(e, n)
        clr = oracle.nearest_land_m(e, n, 2500.0, step_m=100.0, rays=8) if info["is_water"] else 0.0
        print(
            f"{label:28s} E={e:9.0f} N={n:9.0f} ({lat:.4f}N,{lon:7.4f}E) "
            f"water={str(info['is_water']):5s} eu_h={info['eu_h']:6.1f} geo_h={info['geo_h']:6.1f} "
            f"ww={info['ww_ok']} clear={clr:.0f}m"
        )


def resolve_terrain_root(override: str | None) -> Path:
    if override:
        return Path(override)
    local_root = REPO_ROOT / "game" / "assets" / "terrain"
    if (local_root / "europe-geodetic-1944" / "catalog.json").exists() and any(
        p.is_dir() and p.name.startswith("water-") for p in local_root.iterdir()
    ):
        return local_root
    if DEFAULT_TERRAIN_FALLBACK_ROOT.exists():
        return DEFAULT_TERRAIN_FALLBACK_ROOT
    return local_root


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--terrain-root", "--water-root", dest="terrain_root",
                        help="Terrain directory containing europe-geodetic-1944, europe-1944, and water-*/ packs")
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("--probe", action="append", default=[], help="Probe ll:lat,lon,label or en:e,n,label")
    args = parser.parse_args()

    oracle = WaterOracle(resolve_terrain_root(args.terrain_root))
    if args.probe:
        probe_coords(oracle, args.probe)
        return 0

    errors = validate_catalogs(oracle, verbose=args.verbose)
    if errors:
        print("\nVIOLATIONS:", file=sys.stderr)
        for err in errors[:100]:
            print(f"  - {err}", file=sys.stderr)
        if len(errors) > 100:
            print(f"  ... ({len(errors) - 100} more)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
