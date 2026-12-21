#!/usr/bin/env python3
"""Validate maritime cruising lanes and docked berths against terrain and water masks.

Checks every waypoint, every 500 m interpolated segment, and every docked berth
against:
  * ``game/assets/terrain/europe-1944/heightmap.r16`` (ETOPO1, south-to-north int16)
  * ``game/assets/terrain/europe-1944/landcover.png`` (north-to-south RGBA, R = water)
  * ``game/assets/water/polder-mask.json`` (WaterMask 1944 land/water override grid)
  * ``game/assets/terrain/normandy-1944/heightmap.r16`` & ``landcover.png`` (when inside bounds)
  * Optional high-res ``water-*/water/*.water`` tiles (read-only; defaults to
    local repo terrain dir or ``/home/pavel/GitHub/iron-skies/game/assets/terrain``)

Also cross-checks vessel IDs, ``deckAaaMountIds``, and ``hazardProfileId`` references.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from rasterio.warp import transform as warp_transform

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools" / "mapgen"))
import water_mask as wm_mod  # noqa: E402

ORIGIN_EASTING = 691506.364
ORIGIN_NORTHING = 5455241.9
CRS = "EPSG:32630"
WATER_TILE_SIZE = 8000
WATER_MAGIC = 0x31305357  # "WS01"
DEFAULT_WATER_FALLBACK_ROOT = Path("/home/pavel/GitHub/iron-skies/game/assets/terrain")
SAMPLE_STEP_M = 500.0
OPEN_SEA_CLEARANCE_M = 1500.0
APPROACH_CLEARANCE_M = 250.0
BERTH_MIN_CLEARANCE_M = 100.0


def latlon_to_local(lat: float, lon: float) -> tuple[float, float]:
    xs, ys = warp_transform("EPSG:4326", CRS, [lon], [lat])
    return xs[0] - ORIGIN_EASTING, ys[0] - ORIGIN_NORTHING


def local_to_latlon(east_m: float, north_m: float) -> tuple[float, float]:
    lons, lats = warp_transform(
        CRS, "EPSG:4326", [east_m + ORIGIN_EASTING], [north_m + ORIGIN_NORTHING]
    )
    return lats[0], lons[0]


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
        # Keep only (east, north) for fast barycentric point-in-triangle tests.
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
        # Fast bounding box reject before barycentric check.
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
    def __init__(self, water_root: Path) -> None:
        self.europe = TerrainGrid(REPO_ROOT / "game" / "assets" / "terrain" / "europe-1944")
        self.normandy = TerrainGrid(REPO_ROOT / "game" / "assets" / "terrain" / "normandy-1944")
        self.polder = wm_mod.load(REPO_ROOT / "game" / "assets" / "water" / "polder-mask.json")
        self.waterways = WaterwayTileIndex(water_root)
        self.water_root = water_root

    def check_point(self, east_m: float, north_m: float) -> dict[str, object]:
        eu_h = self.europe.height_at(east_m, north_m) if self.europe.covers(east_m, north_m) else float("nan")
        eu_lc = self.europe.landcover_is_water(east_m, north_m) if self.europe.covers(east_m, north_m) else None
        pm_cls = self.polder.class_at(east_m, north_m) if self.polder is not None else wm_mod.WaterClass.UNKNOWN
        ww = self.waterways.sample(east_m, north_m)
        norm_covered = self.normandy.covers(east_m, north_m)
        norm_h = self.normandy.height_at(east_m, north_m) if norm_covered else None
        norm_lc = self.normandy.landcover_is_water(east_m, north_m) if norm_covered else None

        # Strict coarse water: height < 0.0 (or polder water override) and landcover water.
        if pm_cls == wm_mod.WaterClass.LAND:
            eu_ok = False
        elif pm_cls == wm_mod.WaterClass.WATER:
            eu_ok = True
        else:
            eu_ok = (eu_h < 0.0) and (eu_lc is not False)

        # Waterway tiles (WS01) are an additive polygon mask for rivers/harbours/estuaries,
        # NOT a mask over open ocean (matching NavigableWaterQuery.cs).
        if ww is not None:
            ww_ok, ww_inland = ww
        else:
            ww_ok, ww_inland = None, False

        # Normandy local agreement (when inside normandy-1944 heightmap).
        # Copernicus GLO-30 stores open ocean at 0.0 m with landcover R=255 (water).
        norm_ok = (
            None
            if norm_h is None
            else ((norm_h <= 0.05) and (norm_lc is not False))
        )

        is_water = (ww_ok is True) or (eu_ok and (norm_ok is not False))
        if norm_ok is False:
            is_water = False
        if pm_cls == wm_mod.WaterClass.LAND:
            is_water = False
        return {
            "is_water": is_water,
            "eu_ok": eu_ok,
            "eu_h": eu_h,
            "eu_lc": eu_lc,
            "pm_cls": pm_cls,
            "ww_ok": ww_ok,
            "ww_inland": ww_inland,
            "norm_ok": norm_ok,
            "norm_h": norm_h,
            "norm_lc": norm_lc,
        }

    def nearest_land_m(
        self, east_m: float, north_m: float, max_radius_m: float, step_m: float = 250.0, rays: int = 16
    ) -> float:
        """Estimate distance to nearest land/non-water point via radial probes."""
        r = step_m
        while r <= max_radius_m + 1e-6:
            for k in range(rays):
                ang = (2.0 * math.pi * k) / rays
                pe = east_m + math.cos(ang) * r
                pn = north_m + math.sin(ang) * r
                info = self.check_point(pe, pn)
                if not info["is_water"]:
                    return r
            r += step_m
        return max_radius_m + step_m


def is_in_channel_or_biscay_scope(east_m: float, north_m: float) -> bool:
    return -950_000.0 <= east_m <= 120_000.0 and -700_000.0 <= north_m <= 310_000.0


def validate_catalogs(oracle: WaterOracle, verbose: bool = False) -> list[str]:
    errors: list[str] = []
    vessels_data = json.loads((REPO_ROOT / "game" / "assets" / "vehicles" / "vessels.json").read_text("utf-8"))
    aaa_data = json.loads((REPO_ROOT / "game" / "assets" / "combat" / "aaa_catalog.json").read_text("utf-8"))
    hazard_data = json.loads(
        (REPO_ROOT / "game" / "assets" / "structures" / "hazard_properties.json").read_text("utf-8")
    )

    vessel_ids = {v["id"] for v in vessels_data["vessels"]}
    aaa_ids = {e["id"] for e in aaa_data["equipment"]}
    hazard_ids = {p["id"] for p in hazard_data["profiles"]}

    for v in vessels_data["vessels"]:
        vid = v["id"]
        for m in v.get("deckAaaMountIds", []):
            if m not in aaa_ids:
                errors.append(f"vessels.json:{vid}: unknown deckAaaMountId '{m}'")
        hp = v.get("hazardProfileId", "")
        if hp and hp not in hazard_ids:
            errors.append(f"vessels.json:{vid}: unknown hazardProfileId '{hp}'")

    lanes_data = json.loads((REPO_ROOT / "game" / "assets" / "traffic" / "maritime_lanes.json").read_text("utf-8"))
    if lanes_data.get("version") != 1:
        errors.append(f"maritime_lanes.json: expected version 1, got {lanes_data.get('version')}")

    seen_lane_ids: set[int] = set()
    seen_lane_names: set[str] = set()
    total_cruising = 0
    channel_biscay_lanes = 0
    checked_samples = 0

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

        vcount = int(lane.get("vesselCount", 1))
        vids = lane.get("vesselIds", [])
        for vid in vids:
            if vid not in vessel_ids:
                errors.append(f"lane {lname}: unknown vesselId '{vid}'")
        total_cruising += vcount

        wps = lane["waypoints"]
        if len(wps) < 2:
            errors.append(f"lane {lname}: fewer than 2 waypoints")
            continue

        is_river = kind == "RiverBarge"
        is_approach = bool(lane.get("harbourApproach", False)) or ("approach" in lname) or ("estuary" in lname) or ("rade" in lname) or ("normandy" in lname)
        in_scope = any(is_in_channel_or_biscay_scope(w["eastM"], w["northM"]) for w in wps)
        if is_river or not in_scope:
            if verbose:
                print(f"[SKIP] lane {lid} {lname} (kind={kind}, in_scope={in_scope})")
            continue

        channel_biscay_lanes += 1
        req_clear = APPROACH_CLEARANCE_M if is_approach else OPEN_SEA_CLEARANCE_M
        lane_errs = 0
        min_clear_seen = float("inf")
        min_eu_h = float("inf")
        max_eu_h = float("-inf")

        segments = list(range(len(wps) - 1))
        if lane.get("loop", False) and len(wps) > 2:
            segments.append(len(wps) - 1)

        for si in segments:
            a = wps[si]
            b = wps[(si + 1) % len(wps)]
            dx = float(b["eastM"]) - float(a["eastM"])
            dy = float(b["northM"]) - float(a["northM"])
            seg_len = math.hypot(dx, dy)
            steps = max(1, int(math.ceil(seg_len / SAMPLE_STEP_M)))
            end_k = steps if si == segments[-1] else steps - 1
            for k in range(end_k + 1):
                t = k / steps
                e = float(a["eastM"]) + dx * t
                n = float(a["northM"]) + dy * t
                info = oracle.check_point(e, n)
                checked_samples += 1
                if math.isfinite(info["eu_h"]):
                    min_eu_h = min(min_eu_h, info["eu_h"])
                    max_eu_h = max(max_eu_h, info["eu_h"])
                if not info["is_water"]:
                    lat, lon = local_to_latlon(e, n)
                    errors.append(
                        f"lane {lname} seg {si} t={t:.2f} ({e:.0f},{n:.0f} | {lat:.4f}N,{lon:.4f}E): "
                        f"NOT WATER eu_h={info['eu_h']:.1f} eu_lc={info['eu_lc']} "
                        f"ww_ok={info['ww_ok']} norm_h={info['norm_h']}"
                    )
                    lane_errs += 1
                    continue
                clear_m = oracle.nearest_land_m(e, n, req_clear, step_m=250.0)
                min_clear_seen = min(min_clear_seen, clear_m)
                if clear_m < req_clear:
                    lat, lon = local_to_latlon(e, n)
                    errors.append(
                        f"lane {lname} seg {si} t={t:.2f} ({e:.0f},{n:.0f} | {lat:.4f}N,{lon:.4f}E): "
                        f"clearance {clear_m:.0f} m < required {req_clear:.0f} m"
                    )
                    lane_errs += 1

        if verbose or lane_errs > 0:
            status = "OK" if lane_errs == 0 else f"FAIL({lane_errs})"
            print(
                f"[{status}] lane {lid} {lname}: vessels={vcount} req>={req_clear:.0f}m "
                f"min_clear={min_clear_seen:.0f}m eu_h=[{min_eu_h:.1f},{max_eu_h:.1f}]"
            )

    berths_path = REPO_ROOT / "game" / "assets" / "traffic" / "maritime_berths.json"
    berth_count = 0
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
            if vid not in vessel_ids:
                errors.append(f"berth {bname}: unknown vesselId '{vid}'")
            e = float(b["eastMeters"])
            n = float(b["northMeters"])
            info = oracle.check_point(e, n)
            checked_samples += 1
            clear_m = oracle.nearest_land_m(e, n, 500.0, step_m=50.0, rays=16) if info["is_water"] else 0.0
            if not info["is_water"]:
                lat, lon = local_to_latlon(e, n)
                errors.append(
                    f"berth {bname} ({b['harbour']} | {e:.0f},{n:.0f} | {lat:.4f}N,{lon:.4f}E): "
                    f"NOT WATER eu_h={info['eu_h']:.1f} eu_lc={info['eu_lc']} "
                    f"ww_ok={info['ww_ok']} norm_h={info['norm_h']}"
                )
            elif clear_m < BERTH_MIN_CLEARANCE_M:
                lat, lon = local_to_latlon(e, n)
                errors.append(
                    f"berth {bname} ({b['harbour']} | {e:.0f},{n:.0f} | {lat:.4f}N,{lon:.4f}E): "
                    f"clearance {clear_m:.0f} m < {BERTH_MIN_CLEARANCE_M:.0f} m"
                )
            elif verbose:
                lat, lon = local_to_latlon(e, n)
                print(
                    f"[OK] berth {bid} {bname} ({b['harbour']}): {vid} "
                    f"({e:.0f},{n:.0f} | {lat:.4f}N,{lon:.4f}E) eu_h={info['eu_h']:.1f} "
                    f"ww_ok={info['ww_ok']} norm_h={info['norm_h']} clear={clear_m:.0f}m"
                )

    print(
        f"Summary: water_tiles={len(oracle.waterways.paths)} (from {oracle.water_root}), "
        f"total_lanes={len(lanes_data['lanes'])}, channel_biscay_lanes={channel_biscay_lanes}, "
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
        clr = oracle.nearest_land_m(e, n, 2500.0, step_m=100.0, rays=16) if info["is_water"] else 0.0
        print(
            f"{label:28s} E={e:9.0f} N={n:9.0f} ({lat:.4f}N,{lon:7.4f}E) "
            f"water={str(info['is_water']):5s} eu_h={info['eu_h']:6.1f} lc={info['eu_lc']} "
            f"ww={info['ww_ok']} norm_h={info['norm_h']} clear={clr:.0f}m"
        )


def resolve_water_root(override: str | None) -> Path:
    if override:
        return Path(override)
    local_root = REPO_ROOT / "game" / "assets" / "terrain"
    if any(p.is_dir() and p.name.startswith("water-") for p in local_root.iterdir()):
        return local_root
    if DEFAULT_WATER_FALLBACK_ROOT.exists():
        return DEFAULT_WATER_FALLBACK_ROOT
    return local_root


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--water-root", help="Terrain directory containing water-*/ packs")
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument("--probe", action="append", default=[], help="Probe ll:lat,lon,label or en:e,n,label")
    args = parser.parse_args()

    oracle = WaterOracle(resolve_water_root(args.water_root))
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
