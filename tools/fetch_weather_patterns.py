#!/usr/bin/env python3
"""Fetch real-world meteorological reference patterns, ERA5 synoptic grids, and coastlines.

Data sources (all open/free, anonymous User-Agent with zero personal data):
  * NASA EOSDIS GIBS WMS (MODIS Terra/Aqua, VIIRS SNPP True Color) — Public Domain.
    Downloaded into git-ignored ``reference-photos/weather/`` for visual reference only.
  * Open-Meteo Historical Weather API (Copernicus ERA5 reanalysis) — CC BY 4.0.
    Compact 9x7 gridded synoptic snapshots saved to ``data/weather/era5_synoptic_patterns.json``.
  * Natural Earth 110m Land (``ne_110m_land.geojson``) — Public Domain.
    Filtered/rounded Europe + North Africa polygons saved to
    ``data/weather/europe_coastlines_ne110m.json``.

Usage:
    python3 tools/fetch_weather_patterns.py --all
    python3 tools/fetch_weather_patterns.py --satellite
    python3 tools/fetch_weather_patterns.py --era5
    python3 tools/fetch_weather_patterns.py --coastlines
    python3 tools/fetch_weather_patterns.py --self-test
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from reference_paths import reference_dir  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REF_DIR = reference_dir(ROOT) / "weather"
REF_MANIFEST = REF_DIR / "manifest.json"
ERA5_OUT = ROOT / "data" / "weather" / "era5_synoptic_patterns.json"
COAST_OUT = ROOT / "data" / "weather" / "europe_coastlines_ne110m.json"

USER_AGENT = "IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)"

GIBS_WMS_URL = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"
GIBS_FALLBACK_LAYERS: tuple[str, ...] = (
    "MODIS_Terra_CorrectedReflectance_TrueColor",
    "VIIRS_SNPP_CorrectedReflectance_TrueColor",
    "MODIS_Aqua_CorrectedReflectance_TrueColor",
)
SAT_BBOX = "30,-22,66,34"  # WMS 1.3.0 EPSG:4326 order: minLat,minLon,maxLat,maxLon
SAT_WIDTH = 1200
SAT_HEIGHT = 800
SAT_MIN_BYTES = 30_000

ERA5_ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"
ERA5_LONS: tuple[float, ...] = (-10.0, -5.0, 0.0, 5.0, 10.0, 15.0, 20.0, 25.0, 28.0)
ERA5_LATS: tuple[float, ...] = (34.0, 39.0, 44.0, 49.0, 54.0, 58.0, 62.0)
ERA5_HOURLY_VARS = (
    "pressure_msl,"
    "cloud_cover,"
    "cloud_cover_low,"
    "cloud_cover_mid,"
    "cloud_cover_high,"
    "wind_speed_10m,"
    "wind_direction_10m,"
    "precipitation,"
    "temperature_2m"
)

NE_LAND_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
    "master/geojson/ne_110m_land.geojson"
)
NE_50M_LAND_URL = (
    "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
    "master/geojson/ne_50m_land.geojson"
)
GLOBAL_COAST_OUT = ROOT / "data" / "weather" / "global_coastlines_ne110m.json"
GLOBAL_COAST_CS = ROOT / "src" / "IronSkies.FlightModel" / "Atmosphere" / "GlobalCoastlinesData.cs"
# Pacific WW2 island groups omitted or collapsed at 1:110m scale (min_lat, min_lon, max_lat, max_lon).
PACIFIC_DETAIL_BOXES: tuple[tuple[str, float, float, float, float], ...] = (
    ("singapore", 1.15, 103.55, 1.50, 104.12),
    ("oahu_maui_kauai", 20.45, -160.35, 22.30, -155.90),
    ("guam_marianas", 13.15, 144.55, 15.35, 145.90),
    ("okinawa", 25.95, 127.45, 27.00, 128.40),
    ("leyte_cebu", 9.65, 123.30, 11.65, 125.60),
    ("solomons_guadalcanal", -10.85, 155.40, -5.00, 162.55),
    ("new_britain_rabaul", -6.50, 148.20, -2.50, 153.20),
    ("midway", 28.10, -177.50, 28.35, -177.25),
)
COAST_LAT_MIN = 29.0
COAST_LAT_MAX = 64.0
COAST_LON_MIN = -13.0
COAST_LON_MAX = 32.0

SATELLITE_CASES: tuple[dict[str, str], ...] = (
    {
        "file": "01-atlantic-cyclone-ciara-2020-02-09.jpg",
        "date": "2020-02-09",
        "title": "Storm Ciara (North Atlantic extratropical cyclone)",
        "synoptic_type": "extratropical_cyclone",
        "cloud_genera": "Cb, Ns, As, Sc, Ci",
        "traits": "Deep comma cloud spiral across British Isles and North Sea with cold front band and warm conveyor belt.",
    },
    {
        "file": "02-atlantic-cyclone-eunice-2022-02-18.jpg",
        "date": "2022-02-18",
        "title": "Storm Eunice (explosive Shapiro-Keyser cyclone)",
        "synoptic_type": "explosive_cyclone",
        "cloud_genera": "Cb, Ns, Sc, Ci",
        "traits": "Tight sting-jet cyclonic wrap, pronounced dry slot punching behind cold front across Channel.",
    },
    {
        "file": "03-atlantic-cyclone-ciaran-2023-11-02.jpg",
        "date": "2023-11-02",
        "title": "Storm Ciaran (deep Channel/Brittany bomb low)",
        "synoptic_type": "bomb_cyclone",
        "cloud_genera": "Cb, Ns, As, Sc, Ci",
        "traits": "Dramatic CCW comma spiral entering English Channel with sweeping occlusion and cellular cold-sector cumulus.",
    },
    {
        "file": "04-atlantic-cyclone-isha-2024-01-21.jpg",
        "date": "2024-01-21",
        "title": "Storm Isha (broad winter frontal system)",
        "synoptic_type": "extratropical_cyclone",
        "cloud_genera": "Ns, As, Cs, Sc",
        "traits": "Long baroclinic cloud shield spanning Atlantic to Scandinavia with sharp clearing behind frontal passage.",
    },
    {
        "file": "05-mediterranean-cyclone-daniel-2023-09-05.jpg",
        "date": "2023-09-05",
        "title": "Storm Daniel (Mediterranean omega-block cut-off low)",
        "synoptic_type": "mediterranean_cyclone",
        "cloud_genera": "Cb, Ns, Ac, Ci",
        "traits": "Compact spiralling convective vortex over Ionian/Aegean flanked by clear Mediterranean ridges.",
    },
    {
        "file": "06-europe-blocking-high-2022-07-18.jpg",
        "date": "2022-07-18",
        "title": "Summer Blocking High (clear continental dome)",
        "synoptic_type": "blocking_high",
        "cloud_genera": "Cu humilis, Ci",
        "traits": "Broad cloud-free anticyclonic core over Western/Central Europe with Atlantic frontal fringe to northwest.",
    },
    {
        "file": "07-north-sea-cold-outbreak-2023-03-08.jpg",
        "date": "2023-03-08",
        "title": "North Sea Cold-Air Outbreak (open/closed cellular Cu/Sc)",
        "synoptic_type": "cold_air_outbreak",
        "cloud_genera": "Cu, Sc, Cb",
        "traits": "Classic maritime cloud streets and open-cell honeycomb convection streaming off snow/ice margins into North Sea.",
    },
    {
        "file": "08-europe-summer-front-2023-08-04.jpg",
        "date": "2023-08-04",
        "title": "Summer Frontal Band & Alpine Convection",
        "synoptic_type": "summer_front",
        "cloud_genera": "Cb, Cu congestus, Ac, Ci",
        "traits": "Diagonal SW-NE frontal stripe with bright isolated convective clusters over central Europe.",
    },
)

ERA5_CASES: tuple[dict[str, str], ...] = (
    {"id": "2020-02-09-ciara", "date": "2020-02-09", "label": "Storm Ciara", "regime": "cyclonic"},
    {"id": "2023-11-02-ciaran", "date": "2023-11-02", "label": "Storm Ciaran", "regime": "cyclonic"},
    {"id": "2023-09-05-daniel", "date": "2023-09-05", "label": "Storm Daniel", "regime": "med_low"},
    {"id": "2022-07-18-blocking-high", "date": "2022-07-18", "label": "Summer Blocking High", "regime": "high"},
    {"id": "2023-03-08-cold-outbreak", "date": "2023-03-08", "label": "North Sea Cold Outbreak", "regime": "cold_trough"},
)


def _http_get_bytes(url: str, timeout: int = 60, max_attempts: int = 5) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_err: Exception | None = None
    for attempt in range(max_attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            last_err = exc
            wait_s = 12.0 * (attempt + 1) if exc.code == 429 else 3.0 * (attempt + 1)
            print(f"[fetch] HTTP {exc.code} for {url[:90]}..., retrying in {wait_s:.0f}s", file=sys.stderr)
            time.sleep(wait_s)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            wait_s = 3.0 * (attempt + 1)
            print(f"[fetch] error ({exc}) for {url[:90]}..., retrying in {wait_s:.0f}s", file=sys.stderr)
            time.sleep(wait_s)
    raise RuntimeError(f"Failed fetching {url}: {last_err}")


def fetch_satellite() -> None:
    ref_dir = reference_dir(ROOT) / "weather" if os.environ.get("IRON_SKIES_REFERENCE_DIR", "").strip() else REF_DIR
    ref_manifest = ref_dir / "manifest.json"
    ref_dir.mkdir(parents=True, exist_ok=True)
    manifest_items: list[dict[str, Any]] = []

    for case in SATELLITE_CASES:
        out_path = ref_dir / case["file"]
        chosen_layer = ""
        blob = b""
        for layer in GIBS_FALLBACK_LAYERS:
            params = urllib.parse.urlencode(
                {
                    "SERVICE": "WMS",
                    "VERSION": "1.3.0",
                    "REQUEST": "GetMap",
                    "BBOX": SAT_BBOX,
                    "CRS": "EPSG:4326",
                    "WIDTH": str(SAT_WIDTH),
                    "HEIGHT": str(SAT_HEIGHT),
                    "LAYERS": layer,
                    "STYLES": "",
                    "FORMAT": "image/jpeg",
                    "TIME": case["date"],
                }
            )
            url = f"{GIBS_WMS_URL}?{params}"
            data = _http_get_bytes(url, timeout=60, max_attempts=4)
            is_jpeg = len(data) >= 4 and data[:2] == b"\xff\xd8" and data[-2:] == b"\xff\xd9"
            if is_jpeg and len(data) >= SAT_MIN_BYTES:
                chosen_layer = layer
                blob = data
                break
            print(
                f"[satellite] {case['file']} layer {layer} returned {len(data)} bytes "
                f"(jpeg={is_jpeg}); trying fallback...",
                file=sys.stderr,
            )
            time.sleep(1.0)

        if not blob:
            raise RuntimeError(
                f"All NASA GIBS layers failed or returned < {SAT_MIN_BYTES} bytes for {case['file']} ({case['date']})."
            )

        out_path.write_bytes(blob)
        print(f"[satellite] saved {out_path.relative_to(ROOT)} ({len(blob):,} bytes, {chosen_layer})")
        manifest_items.append(
            {
                **case,
                "layer": chosen_layer,
                "bytes": len(blob),
                "width": SAT_WIDTH,
                "height": SAT_HEIGHT,
                "bboxEpsg4326": [30.0, -22.0, 66.0, 34.0],
                "source": "NASA EOSDIS GIBS WMS",
                "licence": "Public Domain (US Government / NASA)",
            }
        )
        time.sleep(0.5)

    manifest = {
        "schemaVersion": 1,
        "note": "Reference-only satellite imagery (git-ignored under reference-photos/). Never committed.",
        "source": "NASA EOSDIS Global Imagery Browse Services (GIBS) WMS",
        "licence": "Public Domain (US Government / NASA)",
        "cases": manifest_items,
    }
    ref_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    shown = ref_manifest.relative_to(ROOT) if ref_manifest.is_relative_to(ROOT) else ref_manifest
    print(f"[satellite] wrote {shown}")


def _extract_noon_index(times: list[str], target_date: str) -> int:
    target = f"{target_date}T12:00"
    for i, t in enumerate(times):
        if t == target:
            return i
    if len(times) > 12:
        return 12
    return 0


def _num_or_none(value: Any, decimals: int = 1) -> float | None:
    if value is None:
        return None
    f = float(value)
    if not math.isfinite(f):
        return None
    return round(f, decimals)


def fetch_era5() -> None:
    ERA5_OUT.parent.mkdir(parents=True, exist_ok=True)
    points: list[tuple[float, float]] = [
        (lat, lon) for lat in ERA5_LATS for lon in ERA5_LONS
    ]
    batch_size = 9  # 7 respectful batches (one latitude row per batch)

    snapshots: list[dict[str, Any]] = []
    for case in ERA5_CASES:
        date_str = case["date"]
        print(f"[era5] fetching synoptic grid for {case['id']} ({date_str} 12:00 UTC)...")
        grid_values: dict[str, list[float | None]] = {
            "pressureMslHpa": [],
            "cloudCoverPct": [],
            "cloudLowPct": [],
            "cloudMidPct": [],
            "cloudHighPct": [],
            "windSpeedMs": [],
            "windDirDeg": [],
            "precipMm": [],
            "tempC": [],
        }

        for b_start in range(0, len(points), batch_size):
            batch = points[b_start : b_start + batch_size]
            params = urllib.parse.urlencode(
                {
                    "latitude": ",".join(f"{lat:.1f}" for lat, _ in batch),
                    "longitude": ",".join(f"{lon:.1f}" for _, lon in batch),
                    "start_date": date_str,
                    "end_date": date_str,
                    "hourly": ERA5_HOURLY_VARS,
                    "wind_speed_unit": "ms",
                    "timezone": "UTC",
                }
            )
            url = f"{ERA5_ENDPOINT}?{params}"
            raw = _http_get_bytes(url, timeout=60, max_attempts=5)
            payload = json.loads(raw.decode("utf-8"))
            items = payload if isinstance(payload, list) else [payload]
            if len(items) != len(batch):
                raise RuntimeError(f"Expected {len(batch)} ERA5 points, got {len(items)} for {date_str}")

            for item in items:
                hourly = item["hourly"]
                idx = _extract_noon_index(hourly["time"], date_str)
                grid_values["pressureMslHpa"].append(_num_or_none(hourly["pressure_msl"][idx], 1))
                grid_values["cloudCoverPct"].append(_num_or_none(hourly["cloud_cover"][idx], 0))
                grid_values["cloudLowPct"].append(_num_or_none(hourly["cloud_cover_low"][idx], 0))
                grid_values["cloudMidPct"].append(_num_or_none(hourly["cloud_cover_mid"][idx], 0))
                grid_values["cloudHighPct"].append(_num_or_none(hourly["cloud_cover_high"][idx], 0))
                grid_values["windSpeedMs"].append(_num_or_none(hourly["wind_speed_10m"][idx], 1))
                grid_values["windDirDeg"].append(_num_or_none(hourly["wind_direction_10m"][idx], 0))
                grid_values["precipMm"].append(_num_or_none(hourly["precipitation"][idx], 2))
                grid_values["tempC"].append(_num_or_none(hourly["temperature_2m"][idx], 1))

            if b_start + batch_size < len(points):
                time.sleep(1.5)

        snapshots.append(
            {
                "id": case["id"],
                "date": date_str,
                "utcHour": 12,
                "label": case["label"],
                "regime": case["regime"],
                "grid": grid_values,
            }
        )
        time.sleep(2.0)

    out_doc = {
        "schemaVersion": 1,
        "source": "Open-Meteo Historical Weather API (Copernicus ERA5 Reanalysis)",
        "licence": "CC BY 4.0",
        "attribution": "Weather data by Open-Meteo.com (Copernicus ERA5 reanalysis), CC BY 4.0",
        "latitudes": list(ERA5_LATS),
        "longitudes": list(ERA5_LONS),
        "snapshots": snapshots,
    }
    ERA5_OUT.write_text(json.dumps(out_doc, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"[era5] wrote {ERA5_OUT.relative_to(ROOT)} ({ERA5_OUT.stat().st_size:,} bytes)")


def _clip_segment_to_box(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    xmin: float,
    ymin: float,
    xmax: float,
    ymax: float,
) -> tuple[float, float, float, float] | None:
    """Liang-Barsky line segment clip to axis-aligned box."""
    dx = x1 - x0
    dy = y1 - y0
    t0 = 0.0
    t1 = 1.0
    for p, q in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if abs(p) < 1e-12:
            if q < 0.0:
                return None
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return None
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return None
                if r < t1:
                    t1 = r
    return (x0 + t0 * dx, y0 + t0 * dy, x0 + t1 * dx, y0 + t1 * dy)


def _ring_intersects_box(ring: list[list[float]]) -> bool:
    for pt in ring:
        lon, lat = pt[0], pt[1]
        if COAST_LON_MIN <= lon <= COAST_LON_MAX and COAST_LAT_MIN <= lat <= COAST_LAT_MAX:
            return True
    xs = [pt[0] for pt in ring]
    ys = [pt[1] for pt in ring]
    return not (
        max(xs) < COAST_LON_MIN
        or min(xs) > COAST_LON_MAX
        or max(ys) < COAST_LAT_MIN
        or min(ys) > COAST_LAT_MAX
    )


def _clip_ring_to_polylines(ring: list[list[float]]) -> list[list[list[float]]]:
    """Clip a GeoJSON ring into rounded [lat, lon] polylines inside the Europe bbox."""
    if len(ring) < 3 or not _ring_intersects_box(ring):
        return []

    fully_inside = all(
        COAST_LON_MIN <= pt[0] <= COAST_LON_MAX and COAST_LAT_MIN <= pt[1] <= COAST_LAT_MAX
        for pt in ring
    )
    if fully_inside:
        rounded = [[round(pt[1], 2), round(pt[0], 2)] for pt in ring]
        return [rounded] if len(rounded) >= 3 else []

    # Sutherland-Hodgman polygon clipping preserves closed filled land polygons cleanly!
    def clip_edge(
        pts: list[tuple[float, float]],
        inside_fn: Any,
        intersect_fn: Any,
    ) -> list[tuple[float, float]]:
        if not pts:
            return []
        out: list[tuple[float, float]] = []
        prev = pts[-1]
        prev_in = inside_fn(prev)
        for curr in pts:
            curr_in = inside_fn(curr)
            if curr_in:
                if not prev_in:
                    out.append(intersect_fn(prev, curr))
                out.append(curr)
            elif prev_in:
                out.append(intersect_fn(prev, curr))
            prev = curr
            prev_in = curr_in
        return out

    def lerp_x(a: tuple[float, float], b: tuple[float, float], x: float) -> tuple[float, float]:
        t = (x - a[0]) / (b[0] - a[0]) if abs(b[0] - a[0]) > 1e-12 else 0.0
        return (x, a[1] + t * (b[1] - a[1]))

    def lerp_y(a: tuple[float, float], b: tuple[float, float], y: float) -> tuple[float, float]:
        t = (y - a[1]) / (b[1] - a[1]) if abs(b[1] - a[1]) > 1e-12 else 0.0
        return (a[0] + t * (b[0] - a[0]), y)

    poly: list[tuple[float, float]] = [(float(pt[0]), float(pt[1])) for pt in ring]
    if len(poly) >= 2 and poly[0] == poly[-1]:
        poly = poly[:-1]

    poly = clip_edge(poly, lambda p: p[0] >= COAST_LON_MIN, lambda a, b: lerp_x(a, b, COAST_LON_MIN))
    poly = clip_edge(poly, lambda p: p[0] <= COAST_LON_MAX, lambda a, b: lerp_x(a, b, COAST_LON_MAX))
    poly = clip_edge(poly, lambda p: p[1] >= COAST_LAT_MIN, lambda a, b: lerp_y(a, b, COAST_LAT_MIN))
    poly = clip_edge(poly, lambda p: p[1] <= COAST_LAT_MAX, lambda a, b: lerp_y(a, b, COAST_LAT_MAX))
    if len(poly) < 3:
        return []

    dedup: list[list[float]] = []
    for lon, lat in poly:
        pt = [round(lat, 2), round(lon, 2)]
        if not dedup or dedup[-1] != pt:
            dedup.append(pt)
    if len(dedup) >= 2 and dedup[0] == dedup[-1]:
        dedup.pop()
    if len(dedup) < 3:
        return []
    dedup.append(list(dedup[0]))
    return [dedup]


def fetch_coastlines() -> None:
    COAST_OUT.parent.mkdir(parents=True, exist_ok=True)
    raw = _http_get_bytes(NE_LAND_URL, timeout=60, max_attempts=4)
    geojson = json.loads(raw.decode("utf-8"))

    polygons: list[list[list[float]]] = []
    for feature in geojson.get("features", []):
        geom = feature.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        if gtype == "Polygon":
            poly_list = [coords]
        elif gtype == "MultiPolygon":
            poly_list = coords
        else:
            continue

        for poly in poly_list:
            if not poly:
                continue
            outer_ring = poly[0]
            clipped = _clip_ring_to_polylines(outer_ring)
            polygons.extend(clipped)

    out_doc = {
        "schemaVersion": 1,
        "source": "Natural Earth 110m Land (ne_110m_land.geojson)",
        "licence": "Public Domain",
        "bboxLatLon": [COAST_LAT_MIN, COAST_LON_MIN, COAST_LAT_MAX, COAST_LON_MAX],
        "coordOrder": "lat,lon",
        "polygons": polygons,
    }
    COAST_OUT.write_text(json.dumps(out_doc, separators=(",", ":")) + "\n", encoding="utf-8")
    print(
        f"[coastlines] wrote {COAST_OUT.relative_to(ROOT)} "
        f"({len(polygons)} polygons, {COAST_OUT.stat().st_size:,} bytes)"
    )


def _rdp_simplify_ring(ring: list[tuple[float, float]], eps_deg: float) -> list[tuple[float, float]]:
    if len(ring) <= 5 or eps_deg <= 0.0:
        return ring

    def perp_dist(pt: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        if dx == 0.0 and dy == 0.0:
            return math.hypot(pt[0] - a[0], pt[1] - a[1])
        t = max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / (dx * dx + dy * dy)))
        return math.hypot(pt[0] - (a[0] + t * dx), pt[1] - (a[1] + t * dy))

    def rdp(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
        if len(pts) <= 2:
            return pts
        best_i = 0
        best_d = -1.0
        a, b = pts[0], pts[-1]
        for i in range(1, len(pts) - 1):
            d = perp_dist(pts[i], a, b)
            if d > best_d:
                best_d = d
                best_i = i
        if best_d > eps_deg:
            left = rdp(pts[: best_i + 1])
            right = rdp(pts[best_i:])
            return left[:-1] + right
        return [a, b]

    return rdp(ring)


def _extract_ring_latlon(raw_ring: list[list[float]], eps_deg: float, min_span_deg: float) -> list[list[float]]:
    pts = [(float(p[0]), float(p[1])) for p in raw_ring if len(p) >= 2]
    if len(pts) < 4:
        return []
    lons = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    # Drop Antarctica below -78°S (outside Mercator weather map bounds).
    if max(lats) < -78.0:
        return []
    if (max(lons) - min(lons)) < min_span_deg and (max(lats) - min(lats)) < min_span_deg:
        return []
    if pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 3:
        return []
    # Keep closed loop continuity when simplifying.
    half = len(pts) // 2
    simp = _rdp_simplify_ring(pts[: half + 1], eps_deg)[:-1] + _rdp_simplify_ring(pts[half:] + [pts[0]], eps_deg)[:-1]
    dedup: list[list[float]] = []
    for lon, lat in simp:
        cl_lat = max(-82.0, min(84.0, lat))
        pt = [round(cl_lat, 2), round(lon, 2)]
        if not dedup or dedup[-1] != pt:
            dedup.append(pt)
    if len(dedup) >= 2 and dedup[0] == dedup[-1]:
        dedup.pop()
    if len(dedup) < 3:
        return []
    dedup.append(list(dedup[0]))
    return dedup


def _ring_bbox_overlaps(raw_ring: list[list[float]], min_lat: float, min_lon: float, max_lat: float, max_lon: float) -> bool:
    r_lats = [float(p[1]) for p in raw_ring if len(p) >= 2]
    r_lons = [float(p[0]) for p in raw_ring if len(p) >= 2]
    if not r_lats:
        return False
    # Only include small/medium islands inside the detail box (avoid duplicating Eurasia/New Guinea!).
    if max(r_lons) - min(r_lons) > 8.0 or max(r_lats) - min(r_lats) > 8.0:
        return False
    return not (max(r_lats) < min_lat or min(r_lats) > max_lat or max(r_lons) < min_lon or min(r_lons) > max_lon)


def _iter_outer_rings(geojson: dict[str, Any]):
    for feature in geojson.get("features", []):
        geom = feature.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        if gtype == "Polygon":
            poly_list = [coords]
        elif gtype == "MultiPolygon":
            poly_list = coords
        else:
            continue
        for poly in poly_list:
            if poly and poly[0]:
                yield poly[0]


def fetch_global_coastlines() -> None:
    GLOBAL_COAST_OUT.parent.mkdir(parents=True, exist_ok=True)
    raw110 = _http_get_bytes(NE_LAND_URL, timeout=60, max_attempts=4)
    gj110 = json.loads(raw110.decode("utf-8"))
    raw50 = _http_get_bytes(NE_50M_LAND_URL, timeout=60, max_attempts=4)
    gj50 = json.loads(raw50.decode("utf-8"))

    polys: list[dict[str, Any]] = []
    idx = 0
    for outer in _iter_outer_rings(gj110):
        ring = _extract_ring_latlon(outer, eps_deg=0.22, min_span_deg=0.6)
        if ring:
            polys.append({"name": f"land_{idx}", "points": ring})
            idx += 1

    # Add 1:50m Pacific WW2 island groups omitted or collapsed at 1:110m scale.
    existing_centers = []
    for p in polys:
        pts = p["points"][:-1]
        existing_centers.append((sum(x[0] for x in pts) / len(pts), sum(x[1] for x in pts) / len(pts)))

    added_50m = 0
    for outer in _iter_outer_rings(gj50):
        matched_name = None
        for bname, min_lat, min_lon, max_lat, max_lon in PACIFIC_DETAIL_BOXES:
            if _ring_bbox_overlaps(outer, min_lat, min_lon, max_lat, max_lon):
                matched_name = bname
                break
        if matched_name is None:
            continue
        ring = _extract_ring_latlon(outer, eps_deg=0.05, min_span_deg=0.14)
        if not ring:
            continue
        pts = ring[:-1]
        clat = sum(x[0] for x in pts) / len(pts)
        clon = sum(x[1] for x in pts) / len(pts)
        # Skip islands already closely represented by 110m (except Singapore/Guam/etc.).
        if any(abs(clat - el) < 0.25 and abs(clon - en) < 0.25 for el, en in existing_centers):
            continue
        existing_centers.append((clat, clon))
        polys.append({"name": f"pac_{matched_name}_{added_50m}", "points": ring})
        added_50m += 1

    total_verts = sum(len(p["points"]) for p in polys)
    out_doc = {
        "schemaVersion": 1,
        "source": "Natural Earth 110m Land + 50m Pacific islands (ne_110m_land.geojson, ne_50m_land.geojson)",
        "licence": "Public Domain",
        "coordOrder": "lat,lon",
        "polygonCount": len(polys),
        "vertexCount": total_verts,
        "polygons": polys,
    }
    GLOBAL_COAST_OUT.write_text(json.dumps(out_doc, separators=(",", ":")) + "\n", encoding="utf-8")

    lines = [
        "// Generated from data/weather/global_coastlines_ne110m.json (Natural Earth 110m + 50m Pacific Land, Public Domain).",
        "// Pure double-precision WGS84 (latDeg, lonDeg) closed polygons for the global spawn-centered weather map.",
        "// Zero float, zero System.Math, zero Godot references.",
        "",
        "namespace IronSkies.FlightModel.Atmosphere;",
        "",
        "/// <summary>",
        f"/// Public-domain Natural Earth 110m global land polygons plus 50m Pacific WW2 islands",
        f"/// ({len(polys)} polygons, {total_verts} vertices) for the global weather forecast map.",
        "/// </summary>",
        "public static class GlobalCoastlinesData",
        "{",
        f"    public const int TotalVertexCount = {total_verts};",
        "",
        "    public static readonly WeatherMapPolyline[] Polygons =",
        "    {",
    ]
    for poly in polys:
        flat = [f"{lat:.2f},{lon:.2f}" for lat, lon in poly["points"]]
        # Pack compactly so the generated file stays well under the 1200-line file-size cap.
        joined = ",".join(flat)
        lines.append(f'        new("{poly["name"]}", true, new double[] {{ {joined} }}),')
    lines.extend(["    };", "}", ""])
    GLOBAL_COAST_CS.write_text("\n".join(lines), encoding="utf-8")
    print(
        f"[global-coastlines] wrote {GLOBAL_COAST_OUT.relative_to(ROOT)} and "
        f"{GLOBAL_COAST_CS.relative_to(ROOT)} ({len(polys)} polygons, {added_50m} 50m Pacific, "
        f"{total_verts} verts, {len(lines)} lines, {GLOBAL_COAST_CS.stat().st_size:,} bytes)"
    )


def self_test() -> int:
    errors: list[str] = []

    if not ERA5_OUT.is_file():
        errors.append(f"Missing {ERA5_OUT.relative_to(ROOT)}")
    else:
        era5 = json.loads(ERA5_OUT.read_text(encoding="utf-8"))
        lats = era5.get("latitudes", [])
        lons = era5.get("longitudes", [])
        expected_n = len(lats) * len(lons)
        snaps = era5.get("snapshots", [])
        if expected_n != 63:
            errors.append(f"Expected 63 ERA5 grid points, got {expected_n}")
        if len(snaps) < 5:
            errors.append(f"Expected >= 5 ERA5 snapshots, got {len(snaps)}")
        if "CC BY 4.0" not in era5.get("licence", ""):
            errors.append("ERA5 JSON missing CC BY 4.0 licence field")

        for snap in snaps:
            sid = snap.get("id", "?")
            grid = snap.get("grid", {})
            for key in (
                "pressureMslHpa",
                "cloudCoverPct",
                "cloudLowPct",
                "cloudMidPct",
                "cloudHighPct",
                "windSpeedMs",
                "windDirDeg",
                "precipMm",
                "tempC",
            ):
                vals = grid.get(key, [])
                if len(vals) != expected_n:
                    errors.append(f"{sid}.{key}: expected {expected_n} values, got {len(vals)}")
                for v in vals:
                    if v is not None and not math.isfinite(float(v)):
                        errors.append(f"{sid}.{key}: non-finite value {v!r}")

            pres = [float(v) for v in grid.get("pressureMslHpa", []) if v is not None]
            if not pres:
                errors.append(f"{sid}: empty pressureMslHpa")
            else:
                p_min, p_max = min(pres), max(pres)
                if p_min < 930.0 or p_max > 1060.0:
                    errors.append(f"{sid}: unrealistic MSL pressure range {p_min}..{p_max} hPa")
                if snap.get("regime") == "cyclonic" and p_min >= 990.0:
                    errors.append(f"{sid}: cyclonic case expected min pressure < 990 hPa, got {p_min}")
                if snap.get("regime") == "high" and p_max <= 1018.0:
                    errors.append(f"{sid}: high-pressure case expected max pressure > 1018 hPa, got {p_max}")

    if not COAST_OUT.is_file():
        errors.append(f"Missing {COAST_OUT.relative_to(ROOT)}")
    else:
        coast = json.loads(COAST_OUT.read_text(encoding="utf-8"))
        polys = coast.get("polygons", [])
        if len(polys) < 5:
            errors.append(f"Expected >= 5 Europe/North Africa land polygons, got {len(polys)}")
        if coast.get("licence") != "Public Domain":
            errors.append("Coastlines JSON missing Public Domain licence field")
        for i, poly in enumerate(polys):
            if len(poly) < 4:
                errors.append(f"Coast polygon #{i} has fewer than 4 vertices ({len(poly)})")
                continue
            for pt in poly:
                if len(pt) != 2:
                    errors.append(f"Coast polygon #{i} vertex {pt!r} is not [lat, lon]")
                    break
                lat, lon = float(pt[0]), float(pt[1])
                if not (COAST_LAT_MIN - 0.1 <= lat <= COAST_LAT_MAX + 0.1 and COAST_LON_MIN - 0.1 <= lon <= COAST_LON_MAX + 0.1):
                    errors.append(f"Coast polygon #{i} vertex out of bbox: {pt!r}")
                    break

    if errors:
        for e in errors:
            print(f"[self-test] FAIL: {e}", file=sys.stderr)
        return 1

    print("[self-test] OK: ERA5 synoptic patterns and Natural Earth coastlines validated.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="Fetch satellite, ERA5, and coastlines")
    parser.add_argument("--satellite", action="store_true", help="Fetch NASA GIBS satellite images into reference-photos/weather/")
    parser.add_argument("--era5", action="store_true", help="Fetch gridded ERA5 synoptic snapshots")
    parser.add_argument("--coastlines", action="store_true", help="Fetch Natural Earth 110m land polygons")
    parser.add_argument("--global-coastlines", action="store_true", help="Fetch Natural Earth 110m global + 50m Pacific land polygons and generate GlobalCoastlinesData.cs")
    parser.add_argument("--self-test", action="store_true", help="Validate committed JSON datasets offline")
    args = parser.parse_args()

    if not any((args.all, args.satellite, args.era5, args.coastlines, args.global_coastlines, args.self_test)):
        parser.print_help()
        return 1

    if args.all or args.satellite:
        fetch_satellite()
    if args.all or args.era5:
        fetch_era5()
    if args.all or args.coastlines:
        fetch_coastlines()
    if args.global_coastlines:
        fetch_global_coastlines()
    if args.self_test or args.all:
        return self_test()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
