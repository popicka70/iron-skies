#!/usr/bin/env python3
"""Automated QA validator for game/assets/airfields/airfields.json (Spec 0035 Phase 4).

Checks:
  1. Legacy 'airfield' golden invariance (Normandy local 700, 5900, 1200x44 m, heading 0).
  2. Schema v2 fields, unique IDs, profile/surface validity, 1940-1945 date ordering,
     runway bounds, and continental lat/lon envelope [25..72 N, -50..50 E].
  3. Inter-airfield separation (>= 2.5 km generally, >= 1.2 km within shared clusterId).
  4. Optional --landmarks check against shipped landmark starts (>= 350 m clearance).
  5. Optional --dem check using tools/mapgen/height_source.py when DEM tiles exist locally.
  6. Optional --water check against game/assets/water/polder-mask.json when present.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "game" / "assets" / "airfields" / "airfields.json"
LANDMARK_STARTS_PATH = ROOT / "game" / "assets" / "starts" / "start_locations_landmarks.json"
WATER_MASK_PATH = ROOT / "game" / "assets" / "water" / "polder-mask.json"

VALID_SURFACES = {
    "concrete",
    "slab",
    "class-a",
    "tarmac",
    "asphalt",
    "macadam",
    "grass",
    "turf",
    "sommerfeld",
    "sommerfeld-track",
    "psp",
    "smt",
    "marston",
    "alg",
    "desert",
    "desert-sand",
    "sand",
    "hardpan",
    "limestone",
    "crushed-limestone",
    "caliche",
    "coral",
    "earth",
    "earth-strip",
    "compacted-earth",
    "dirt",
    "gravel",
    "polevoy",
    "snow",
    "winter-snow",
    "ice",
    "packed-snow",
}

EARTH_RADIUS_M = 6371000.0
MIN_SEPARATION_M = 2500.0
MIN_CLUSTER_SEPARATION_M = 1200.0
MIN_LANDMARK_CLEARANCE_M = 350.0
MAX_DEM_SLOPE_WARN_PCT = 4.0
MAX_DEM_SLOPE_ERROR_PCT = 5.0

ORIGIN_EASTING = 691506.364
ORIGIN_NORTHING = 5455241.9

SOLOMONS_REGIONS = {"solomons", "bougainville"}
PACIFIC_WIDE_REGIONS = {"pacific", "pacific-west", "pacific-central"}
PACIFIC_REGIONS = SOLOMONS_REGIONS | PACIFIC_WIDE_REGIONS


def coords_in_region_bounds(lat: float, lon: float, region: str) -> bool:
    reg = region.strip().lower()
    if reg in SOLOMONS_REGIONS:
        return -15.0 <= lat <= 0.0 and 150.0 <= lon <= 168.0
    if reg in PACIFIC_WIDE_REGIONS:
        return -14.0 <= lat <= 29.0 and (lon >= 99.0 or lon <= -153.0)
    return 25.0 <= lat <= 72.0 and -50.0 <= lon <= 50.0


def _sample_geodetic_bundle(
    bundle_dir: Path,
    page_cache: dict[tuple[int, int], object],
    lat_deg: float,
    lon_deg: float,
) -> float | None:
    import numpy as np

    raw_x = int(math.floor(lon_deg))
    x = ((raw_x + 180) % 360 + 360) % 360 - 180
    y = int(math.floor(lat_deg))
    key = (x, y)
    if key not in page_cache:
        loaded = None
        for level in (1200, 300, 75):
            path = bundle_dir / f"h{level}" / f"{x}_{y}.bin"
            if path.is_file():
                arr = np.frombuffer(zlib.decompress(path.read_bytes()), dtype="<i2").reshape(level + 1, level + 1)
                loaded = (level, arr)
                break
        page_cache[key] = loaded
    entry = page_cache[key]
    if entry is None:
        return None
    level, arr = entry  # type: ignore[misc]
    u = (lon_deg - math.floor(lon_deg)) * float(level)
    v = (math.floor(lat_deg) + 1.0 - lat_deg) * float(level)
    c0 = min(level - 1, max(0, int(math.floor(u))))
    r0 = min(level - 1, max(0, int(math.floor(v))))
    fc = u - c0
    fr = v - r0
    h00 = float(arr[r0, c0])
    h01 = float(arr[r0, c0 + 1])
    h10 = float(arr[r0 + 1, c0])
    h11 = float(arr[r0 + 1, c0 + 1])
    return (1.0 - fr) * ((1.0 - fc) * h00 + fc * h01) + fr * ((1.0 - fc) * h10 + fc * h11)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp * 0.5) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl * 0.5) ** 2
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def wgs84_to_utm30n_local(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    """Pure-Python WGS84 -> UTM Zone 30N projection into Iron Skies flat local metres."""
    a = 6378137.0
    f = 1.0 / 298.257223563
    e2 = f * (2.0 - f)
    ep2 = e2 / (1.0 - e2)
    k0 = 0.9996
    lon0 = math.radians(-3.0)

    phi = math.radians(lat_deg)
    lam = math.radians(lon_deg)
    n_val = a / math.sqrt(1.0 - e2 * math.sin(phi) ** 2)
    t_val = math.tan(phi) ** 2
    c_val = ep2 * math.cos(phi) ** 2
    a_val = math.cos(phi) * (lam - lon0)

    m_val = a * (
        (1.0 - e2 / 4.0 - 3.0 * e2 * e2 / 64.0 - 5.0 * (e2 ** 3) / 256.0) * phi
        - (3.0 * e2 / 8.0 + 3.0 * e2 * e2 / 32.0 + 45.0 * (e2 ** 3) / 1024.0) * math.sin(2.0 * phi)
        + (15.0 * e2 * e2 / 256.0 + 45.0 * (e2 ** 3) / 1024.0) * math.sin(4.0 * phi)
        - (35.0 * (e2 ** 3) / 3072.0) * math.sin(6.0 * phi)
    )
    easting = 500000.0 + k0 * n_val * (
        a_val
        + (1.0 - t_val + c_val) * (a_val ** 3) / 6.0
        + (5.0 - 18.0 * t_val + t_val * t_val + 72.0 * c_val - 58.0 * ep2) * (a_val ** 5) / 120.0
    )
    northing = k0 * (
        m_val
        + n_val
        * math.tan(phi)
        * (
            a_val * a_val / 2.0
            + (5.0 - t_val + 9.0 * c_val + 4.0 * c_val * c_val) * (a_val ** 4) / 24.0
            + (61.0 - 58.0 * t_val + t_val * t_val + 600.0 * c_val - 330.0 * ep2) * (a_val ** 6) / 720.0
        )
    )
    return easting - ORIGIN_EASTING, northing - ORIGIN_NORTHING


def point_to_runway_segment_distance_m(
    pt_lat: float,
    pt_lon: float,
    rwy_lat: float,
    rwy_lon: float,
    heading_deg: float,
    length_m: float,
) -> float:
    m_lat = 111320.0
    m_lon = max(1000.0, 111320.0 * math.cos(math.radians(rwy_lat)))
    dx = (pt_lon - rwy_lon) * m_lon
    dy = (pt_lat - rwy_lat) * m_lat
    rad = math.radians(heading_deg)
    ux, uy = math.sin(rad), math.cos(rad)
    half_len = length_m * 0.5
    proj = max(-half_len, min(half_len, dx * ux + dy * uy))
    cx = proj * ux
    cy = proj * uy
    return math.hypot(dx - cx, dy - cy)


def _parse_date(raw: str, *, end_of_span: bool) -> dt.date:
    parts = raw.strip().split("-")
    if len(parts) == 1:
        y = int(parts[0])
        return dt.date(y, 12, 31) if end_of_span else dt.date(y, 1, 1)
    if len(parts) == 2:
        y, m = int(parts[0]), int(parts[1])
        if not end_of_span:
            return dt.date(y, m, 1)
        nxt = dt.date(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1)
        return nxt - dt.timedelta(days=1)
    if len(parts) == 3:
        return dt.date(int(parts[0]), int(parts[1]), int(parts[2]))
    raise ValueError(f"Invalid date '{raw}'")


def _runways_for(entry: dict) -> list[dict]:
    runways = entry.get("runways")
    if isinstance(runways, list) and len(runways) > 0:
        return runways
    return [
        {
            "id": entry["id"],
            "lat": entry["lat"],
            "lon": entry["lon"],
            "headingDeg": entry["headingDeg"],
            "lengthMeters": entry.get("lengthMeters", 1200.0),
            "widthMeters": entry.get("widthMeters", 44.0),
        }
    ]


def validate_catalog(
    catalog_path: Path,
    *,
    check_landmarks: bool = False,
    landmarks_path: Path = LANDMARK_STARTS_PATH,
    check_dem: bool = False,
    check_water: bool = False,
    water_mask_path: Path = WATER_MASK_PATH,
) -> tuple[list[str], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    infos: list[str] = []

    doc = json.loads(catalog_path.read_text(encoding="utf-8"))
    profiles = doc.get("profiles", [])
    airfields = doc.get("airfields", [])
    if not profiles:
        errors.append("Catalog has empty 'profiles' list.")
        return errors, warnings, infos
    if not airfields:
        errors.append("Catalog has empty 'airfields' list.")
        return errors, warnings, infos

    profile_ids: set[str] = set()
    for p in profiles:
        pid = str(p.get("id", "")).strip()
        if not pid:
            errors.append("Profile missing 'id'.")
            continue
        if pid in profile_ids:
            errors.append(f"Duplicate profile id '{pid}'.")
        profile_ids.add(pid)
        surf = str(p.get("surface", "")).strip().lower()
        apron = str(p.get("apronSurface", surf)).strip().lower()
        if surf not in VALID_SURFACES:
            errors.append(f"Profile '{pid}' invalid surface '{surf}'.")
        if apron not in VALID_SURFACES:
            errors.append(f"Profile '{pid}' invalid apronSurface '{apron}'.")

    seen_ids: set[str] = set()
    legacy_found = False

    for idx, entry in enumerate(airfields):
        aid = str(entry.get("id", "")).strip()
        if not aid:
            errors.append(f"airfields[{idx}] missing 'id'.")
            continue
        if aid in seen_ids:
            errors.append(f"Duplicate airfield id '{aid}'.")
        seen_ids.add(aid)

        if str(entry.get("profile", "")).strip() not in profile_ids:
            errors.append(f"Airfield '{aid}' unknown profile '{entry.get('profile')}'.")

        tier = entry.get("tier", 1)
        if tier not in (1, 2, 3):
            errors.append(f"Airfield '{aid}' invalid tier '{tier}'.")

        try:
            a_from = _parse_date(str(entry["activeFrom"]), end_of_span=False) if entry.get("activeFrom") else dt.date(1940, 1, 1)
            a_to = _parse_date(str(entry["activeTo"]), end_of_span=True) if entry.get("activeTo") else dt.date(1945, 12, 31)
            if a_from < dt.date(1940, 1, 1) or a_to > dt.date(1945, 12, 31) or a_from > a_to:
                errors.append(f"Airfield '{aid}' invalid activeFrom/activeTo span ({a_from}..{a_to}).")
        except Exception as exc:
            errors.append(f"Airfield '{aid}' date parse error: {exc}")

        if aid == "airfield":
            legacy_found = True
            if not entry.get("isDefault"):
                errors.append("Legacy 'airfield' must have isDefault=true.")
            if (
                abs(float(entry.get("exactLocalEast", 0.0)) - 700.0) > 1e-6
                or abs(float(entry.get("exactLocalNorth", 0.0)) - 5900.0) > 1e-6
                or abs(float(entry.get("exactGridHeadingDeg", -999.0)) - 0.0) > 1e-6
                or abs(float(entry.get("lengthMeters", 0.0)) - 1200.0) > 1e-6
                or abs(float(entry.get("widthMeters", 0.0)) - 44.0) > 1e-6
                or abs(float(entry.get("lat", 0.0)) - 49.272798) > 1e-5
                or abs(float(entry.get("lon", 0.0)) - (-0.357540)) > 1e-5
            ):
                errors.append("Legacy Normandy 'airfield' coordinates or dimensions drifted.")

        runways = _runways_for(entry)
        if not (1 <= len(runways) <= 3):
            errors.append(f"Airfield '{aid}' runway count {len(runways)} outside [1, 3].")
        region = str(entry.get("region", "")).strip().lower()
        for r_idx, rwy in enumerate(runways):
            lat = float(rwy.get("lat", float("nan")))
            lon = float(rwy.get("lon", float("nan")))
            hdg = float(rwy.get("headingDeg", float("nan")))
            rl = float(rwy.get("lengthMeters", entry.get("lengthMeters", 1200.0)))
            rw = float(rwy.get("widthMeters", entry.get("widthMeters", 44.0)))
            if not coords_in_region_bounds(lat, lon, region):
                errors.append(f"Airfield '{aid}' rwy[{r_idx}] out of map bounds ({lat}, {lon}).")
            if not (0.0 <= hdg < 360.0):
                errors.append(f"Airfield '{aid}' rwy[{r_idx}] headingDeg={hdg} outside [0, 360).")
            if not (600.0 <= rl <= 3200.0):
                errors.append(f"Airfield '{aid}' rwy[{r_idx}] lengthMeters={rl} outside [600, 3200].")
            if not (20.0 <= rw <= 120.0):
                errors.append(f"Airfield '{aid}' rwy[{r_idx}] widthMeters={rw} outside [20, 120].")
            so = rwy.get("surfaceOverride")
            if so is not None and str(so).strip().lower() not in VALID_SURFACES:
                errors.append(f"Airfield '{aid}' rwy[{r_idx}] invalid surfaceOverride '{so}'.")

    if not legacy_found:
        errors.append("Missing required legacy default airfield 'airfield'.")

    # Inter-airfield spatial separation checks (grid-bucketed to stay O(N)).
    cell_deg = 0.25
    buckets: dict[tuple[int, int], list[int]] = {}
    coords = [(float(a["lat"]), float(a["lon"])) for a in airfields]
    for i, (lat, lon) in enumerate(coords):
        key = (math.floor(lat / cell_deg), math.floor(lon / cell_deg))
        buckets.setdefault(key, []).append(i)

    for i, (lat_i, lon_i) in enumerate(coords):
        ci, cj = math.floor(lat_i / cell_deg), math.floor(lon_i / cell_deg)
        cl_i = str(airfields[i].get("clusterId", "")).strip()
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for j in buckets.get((ci + di, cj + dj), ()):
                    if j <= i:
                        continue
                    lat_j, lon_j = coords[j]
                    dist_m = haversine_m(lat_i, lon_i, lat_j, lon_j)
                    cl_j = str(airfields[j].get("clusterId", "")).strip()
                    same_cluster = bool(cl_i and cl_i == cl_j)
                    min_req = MIN_CLUSTER_SEPARATION_M if same_cluster else MIN_SEPARATION_M
                    if dist_m < min_req:
                        errors.append(
                            f"Airfields '{airfields[i]['id']}' and '{airfields[j]['id']}' "
                            f"are only {dist_m:.0f} m apart (min {min_req:.0f} m)."
                        )

    if check_landmarks and landmarks_path.exists():
        lm_doc = json.loads(landmarks_path.read_text(encoding="utf-8"))
        landmarks = lm_doc.get("locations", [])
        for lm in landmarks:
            lm_lat = float(lm["lat"])
            lm_lon = float(lm["lon"])
            for entry in airfields:
                for r_idx, rwy in enumerate(_runways_for(entry)):
                    if abs(lm_lat - float(rwy["lat"])) > 0.1 or abs(lm_lon - float(rwy["lon"])) > 0.2:
                        continue
                    d_m = point_to_runway_segment_distance_m(
                        lm_lat,
                        lm_lon,
                        float(rwy["lat"]),
                        float(rwy["lon"]),
                        float(rwy["headingDeg"]),
                        float(rwy.get("lengthMeters", entry.get("lengthMeters", 1200.0))),
                    )
                    if d_m < MIN_LANDMARK_CLEARANCE_M:
                        errors.append(
                            f"Airfield '{entry['id']}' rwy[{r_idx}] lies {d_m:.0f} m from "
                            f"landmark '{lm['id']}' (min {MIN_LANDMARK_CLEARANCE_M:.0f} m)."
                        )
        infos.append(f"Landmarks check: verified against {len(landmarks)} shipped landmarks.")

    water_mask = None
    if check_water and water_mask_path.exists():
        try:
            sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
            from water_mask import WaterClass, WaterMask  # noqa: E402

            water_mask = WaterMask.load(water_mask_path)
            flagged_water = 0
            for entry in airfields:
                if str(entry.get("region", "")).strip().lower() in PACIFIC_REGIONS:
                    continue
                for r_idx, rwy in enumerate(_runways_for(entry)):
                    e, n = wgs84_to_utm30n_local(float(rwy["lat"]), float(rwy["lon"]))
                    if water_mask.covers(e, n) and water_mask.class_at(e, n) == WaterClass.WATER:
                        errors.append(f"Airfield '{entry['id']}' rwy[{r_idx}] sits inside WaterClass.WATER cell.")
                        flagged_water += 1
            infos.append(f"Water mask check: inspected {len(airfields)} airfields against {water_mask_path.name} ({flagged_water} errors).")
        except Exception as exc:
            infos.append(f"Water mask check skipped: {exc}")
    elif check_water:
        infos.append("Water mask check: polder-mask.json not present, skipped.")

    if check_dem:
        try:
            sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
            from height_source import HeightSource, TERRAIN_ROOT  # noqa: E402

            terrain_arg = TERRAIN_ROOT
            if not terrain_arg.exists() and (ROOT.parent.parent / "iron-skies" / "game" / "assets" / "terrain").exists():
                terrain_arg = ROOT.parent.parent / "iron-skies" / "game" / "assets" / "terrain"
            hs = HeightSource("normandy-1944", root=terrain_arg)
            sources = list(getattr(hs, "sources", []))
            if not sources:
                infos.append("DEM check: no terrain layers installed locally, skipped.")
            else:
                def sample_raw(east: float, north: float) -> float | None:
                    for src in sources:
                        try:
                            val = src.sample(east, north)
                        except Exception:
                            val = None
                        if val is not None:
                            return float(val)
                    return None

                sampled = 0
                for entry in airfields:
                    if str(entry.get("region", "")).strip().lower() in PACIFIC_REGIONS:
                        continue
                    for r_idx, rwy in enumerate(_runways_for(entry)):
                        e_c, n_c = wgs84_to_utm30n_local(float(rwy["lat"]), float(rwy["lon"]))
                        rl = float(rwy.get("lengthMeters", entry.get("lengthMeters", 1200.0)))
                        rad = math.radians(float(rwy["headingDeg"]))
                        fe, fn = math.sin(rad), math.cos(rad)
                        h_s = sample_raw(e_c - fe * rl * 0.5, n_c - fn * rl * 0.5)
                        h_m = sample_raw(e_c, n_c)
                        h_n = sample_raw(e_c + fe * rl * 0.5, n_c + fn * rl * 0.5)
                        if h_s is None or h_m is None or h_n is None:
                            continue
                        sampled += 1
                        if water_mask is None and water_mask_path.exists():
                            try:
                                from water_mask import WaterMask  # noqa: E402
                                water_mask = WaterMask.load(water_mask_path)
                            except Exception:
                                water_mask = None
                        is_polder_land = (
                            water_mask is not None
                            and water_mask.covers(e_c, n_c)
                            and water_mask.class_at(e_c, n_c) == 1
                        )
                        if min(h_s, h_m, h_n) <= -0.5 and not is_polder_land:
                            errors.append(
                                f"Airfield '{entry['id']}' rwy[{r_idx}] submerged DEM elevation "
                                f"({min(h_s, h_m, h_n):.1f} m) outside polder land mask."
                            )
                        grade_pct = abs(h_n - h_s) / max(1.0, rl) * 100.0
                        if grade_pct > MAX_DEM_SLOPE_ERROR_PCT:
                            errors.append(
                                f"Airfield '{entry['id']}' rwy[{r_idx}] DEM longitudinal grade {grade_pct:.2f}% > {MAX_DEM_SLOPE_ERROR_PCT:.1f}%."
                            )
                        elif grade_pct > MAX_DEM_SLOPE_WARN_PCT:
                            warnings.append(
                                f"Airfield '{entry['id']}' rwy[{r_idx}] DEM longitudinal grade {grade_pct:.2f}% > {MAX_DEM_SLOPE_WARN_PCT:.1f}%."
                            )
                infos.append(f"DEM check: sampled {sampled} runway strips via {hs.describe()}.")

            # Pacific geodetic GLO-90 DEM check when pacific-geodetic-1942 is installed locally.
            pac_bundle = terrain_arg / "pacific-geodetic-1942"
            if (pac_bundle / "catalog.json").is_file() and (pac_bundle / "h1200").is_dir():
                pac_cache: dict[tuple[int, int], object] = {}
                pac_sampled = 0
                for entry in airfields:
                    reg = str(entry.get("region", "")).strip().lower()
                    if reg not in PACIFIC_WIDE_REGIONS:
                        continue
                    for r_idx, rwy in enumerate(_runways_for(entry)):
                        r_lat = float(rwy["lat"])
                        r_lon = float(rwy["lon"])
                        rl = float(rwy.get("lengthMeters", entry.get("lengthMeters", 1200.0)))
                        rad = math.radians(float(rwy["headingDeg"]))
                        m_lat = 111320.0
                        m_lon = max(1000.0, 111320.0 * math.cos(math.radians(r_lat)))
                        samples: list[float] = []
                        missing = False
                        for frac in (-0.5, -0.25, 0.0, 0.25, 0.5):
                            d_n = frac * rl * math.cos(rad)
                            d_e = frac * rl * math.sin(rad)
                            s_lat = r_lat + d_n / m_lat
                            s_lon = ((r_lon + d_e / m_lon + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
                            h_val = _sample_geodetic_bundle(pac_bundle, pac_cache, s_lat, s_lon)
                            if h_val is None:
                                missing = True
                                break
                            samples.append(h_val)
                        if missing:
                            errors.append(
                                f"Airfield '{entry['id']}' rwy[{r_idx}] ({r_lat:.4f}, {r_lon:.4f}) "
                                f"missing from installed pacific-geodetic-1942 DEM."
                            )
                            continue
                        pac_sampled += 1
                        min_h = min(samples)
                        if min_h <= 0.0:
                            errors.append(
                                f"Airfield '{entry['id']}' rwy[{r_idx}] submerged/water GLO-90 elevation "
                                f"({min_h:.1f} m <= 0.0 m)."
                            )
                        grade_pct = abs(samples[-1] - samples[0]) / max(1.0, rl) * 100.0
                        if grade_pct > MAX_DEM_SLOPE_ERROR_PCT:
                            errors.append(
                                f"Airfield '{entry['id']}' rwy[{r_idx}] Pacific GLO-90 longitudinal grade "
                                f"{grade_pct:.2f}% > {MAX_DEM_SLOPE_ERROR_PCT:.1f}%."
                            )
                        elif grade_pct > MAX_DEM_SLOPE_WARN_PCT:
                            warnings.append(
                                f"Airfield '{entry['id']}' rwy[{r_idx}] Pacific GLO-90 longitudinal grade "
                                f"{grade_pct:.2f}% > {MAX_DEM_SLOPE_WARN_PCT:.1f}%."
                            )
                infos.append(f"Pacific DEM check: sampled {pac_sampled} runway strips via {pac_bundle.name}.")
            else:
                infos.append("Pacific DEM check: pacific-geodetic-1942 not installed locally, skipped.")
        except Exception as exc:
            infos.append(f"DEM check skipped cleanly ({exc}).")

    return errors, warnings, infos


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=CATALOG_PATH)
    parser.add_argument("--landmarks", action="store_true")
    parser.add_argument("--dem", action="store_true")
    parser.add_argument("--water", action="store_true")
    args = parser.parse_args(argv)

    errors, warnings, infos = validate_catalog(
        args.catalog,
        check_landmarks=args.landmarks,
        check_dem=args.dem,
        check_water=args.water,
    )
    for info in infos:
        print(f"  {info}")
    for w in warnings:
        print(f"WARNING: {w}")
    for err in errors:
        print(f"ERROR: {err}", file=sys.stderr)

    if errors:
        print(f"AIRFIELDS CHECK FAILED: {len(errors)} error(s), {len(warnings)} warning(s).", file=sys.stderr)
        return 1

    print(f"AIRFIELDS CHECK OK: 0 errors, {len(warnings)} warning(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
