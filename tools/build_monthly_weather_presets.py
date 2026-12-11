#!/usr/bin/env python3
"""Build Iron Skies' 36 monthly continental European weather presets from Open-Meteo ERA5 climatology.

Data source:
    Open-Meteo Historical Weather API (Copernicus ERA5 reanalysis), licensed under CC BY 4.0.
    Every HTTP request sends the anonymous repo User-Agent with zero personal data.

Usage:
    # Fetch real 10-year ERA5 monthly climatology and save compact snapshot JSON:
    python3 tools/build_monthly_weather_presets.py --fetch-era5

    # Generate all 36 continental presets deterministically from the committed snapshot:
    python3 tools/build_monthly_weather_presets.py --generate

    # Run offline deterministic validation & self-test (no network access):
    python3 tools/build_monthly_weather_presets.py --self-test
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT_PATH = ROOT / "data" / "weather" / "era5_europe_monthly_climatology.json"
MONTHLY_OUT_DIR = ROOT / "game" / "assets" / "weather" / "presets" / "monthly"

USER_AGENT = "IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)"
ERA5_ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"
ERA5_START_DATE = "2020-01-01"
ERA5_END_DATE = "2024-12-31"
ERA5_DAILY_VARS = (
    "temperature_2m_mean,"
    "temperature_2m_min,"
    "temperature_2m_max,"
    "wind_speed_10m_mean,"
    "wind_speed_10m_max,"
    "wind_direction_10m_dominant,"
    "precipitation_sum,"
    "rain_sum,"
    "snowfall_sum,"
    "cloud_cover_mean,"
    "relative_humidity_2m_mean,"
    "surface_pressure_mean,"
    "weather_code"
)

ISA_SEA_LEVEL_TEMP_C = 15.0
ISA_LAPSE_C_PER_M = 0.0065
MAX_REGIONS = 64


@dataclass(frozen=True)
class StationSpec:
    id: str
    name: str
    lat: float
    lon: float
    elev_m: float
    zone: str


STATIONS: tuple[StationSpec, ...] = (
    StationSpec("london", "London / Thames", 51.51, -0.13, 25.0, "atlantic_nw"),
    StationSpec("brest", "Brest / Brittany", 48.39, -4.49, 95.0, "atlantic_nw"),
    StationSpec("normandy", "Normandy / Channel", 49.27, -0.36, 65.0, "atlantic_nw"),
    StationSpec("paris", "Paris Basin", 48.86, 2.35, 65.0, "west_inland"),
    StationSpec("berlin", "Berlin / North Plain", 52.52, 13.40, 40.0, "central_north"),
    StationSpec("prague", "Prague / Bohemia", 50.08, 14.44, 300.0, "central_inland"),
    StationSpec("innsbruck", "Alps / Innsbruck", 47.27, 11.40, 580.0, "alpine"),
    StationSpec("warsaw", "Warsaw / Vistula", 52.23, 21.01, 110.0, "east_plain"),
    StationSpec("bergen", "Bergen / North Sea", 60.39, 5.32, 40.0, "nordic_west"),
    StationSpec("oslo", "Oslo / Skagerrak", 59.91, 10.75, 90.0, "nordic_east"),
    StationSpec("rome", "Rome / Tyrrhenian", 41.90, 12.50, 45.0, "med_central"),
    StationSpec("madrid", "Madrid / Iberia", 40.42, -3.70, 650.0, "iberia"),
    StationSpec("gibraltar", "Gibraltar / Strait", 36.14, -5.35, 10.0, "med_west"),
    StationSpec("tunis", "Tunis / Central N. Africa", 36.81, 10.18, 15.0, "north_africa"),
    StationSpec("benghazi", "Benghazi / Eastern Med", 32.12, 20.09, 25.0, "north_africa_east"),
    StationSpec("athens", "Athens / Aegean", 37.98, 23.73, 70.0, "med_east"),
)

STATION_BY_ID: dict[str, StationSpec] = {s.id: s for s in STATIONS}

MONTH_NAMES: tuple[str, ...] = (
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def season_for_month(month: int) -> str:
    if month in (12, 1, 2):
        return "winter"
    if month in (9, 10, 11):
        return "autumn"
    return "summer"


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def round1(value: float) -> float:
    return round(float(value), 1)


def round2(value: float) -> float:
    return round(float(value), 2)


def normalize_deg(deg: float) -> float:
    return round1(deg % 360.0)


def circular_mean_deg(angles_deg: list[float]) -> float:
    if not angles_deg:
        return 250.0
    sx = sum(math.sin(math.radians(a)) for a in angles_deg)
    cx = sum(math.cos(math.radians(a)) for a in angles_deg)
    if abs(sx) < 1e-9 and abs(cx) < 1e-9:
        return 250.0
    return (math.degrees(math.atan2(sx, cx)) + 360.0) % 360.0


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = clamp((len(s) - 1) * p, 0.0, float(len(s) - 1))
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return s[lo]
    t = idx - lo
    return s[lo] * (1.0 - t) + s[hi] * t


def _aggregate_daily_payload(station: StationSpec, daily: dict[str, Any]) -> dict[str, dict[str, float]]:
    times: list[str] = daily["time"]
    buckets: dict[int, dict[str, list[float]]] = {
        m: {
            "t_mean": [],
            "t_min": [],
            "t_max": [],
            "w_mean": [],
            "w_max": [],
            "w_dir": [],
            "precip": [],
            "rain": [],
            "snow": [],
            "cloud": [],
            "rh": [],
            "pres": [],
            "wmo": [],
        }
        for m in range(1, 13)
    }

    for i, date_str in enumerate(times):
        month = int(date_str[5:7])
        b = buckets[month]

        def add_if_valid(key: str, field: str) -> None:
            v = daily[field][i]
            if v is not None and math.isfinite(float(v)):
                b[key].append(float(v))

        add_if_valid("t_mean", "temperature_2m_mean")
        add_if_valid("t_min", "temperature_2m_min")
        add_if_valid("t_max", "temperature_2m_max")
        add_if_valid("w_mean", "wind_speed_10m_mean")
        add_if_valid("w_max", "wind_speed_10m_max")
        add_if_valid("w_dir", "wind_direction_10m_dominant")
        add_if_valid("precip", "precipitation_sum")
        add_if_valid("rain", "rain_sum")
        add_if_valid("snow", "snowfall_sum")
        add_if_valid("cloud", "cloud_cover_mean")
        add_if_valid("rh", "relative_humidity_2m_mean")
        add_if_valid("pres", "surface_pressure_mean")
        add_if_valid("wmo", "weather_code")

    monthly_out: dict[str, dict[str, float]] = {}
    for m in range(1, 13):
        b = buckets[m]
        n = max(1, len(b["t_mean"]))
        t_mean = sum(b["t_mean"]) / n
        t_min = sum(b["t_min"]) / max(1, len(b["t_min"]))
        t_max = sum(b["t_max"]) / max(1, len(b["t_max"]))
        w_mean = sum(b["w_mean"]) / max(1, len(b["w_mean"]))
        w_p90 = percentile(b["w_max"], 0.90)
        w_dir = circular_mean_deg(b["w_dir"])
        precip_mean = sum(b["precip"]) / max(1, len(b["precip"]))
        rain_days = sum(1 for v in b["rain"] if v >= 1.0) / max(1, len(b["rain"]))
        snow_days = sum(1 for v in b["snow"] if v >= 0.3) / max(1, len(b["snow"]))
        storm_days = (
            sum(
                1
                for idx in range(min(len(b["wmo"]), len(b["precip"]), len(b["t_max"])))
                if b["wmo"][idx] >= 80 or (b["precip"][idx] >= 14.0 and b["t_max"][idx] >= 16.0)
            )
            / max(1, min(len(b["wmo"]), len(b["precip"]), len(b["t_max"])))
        )
        cloud_frac = (sum(b["cloud"]) / max(1, len(b["cloud"]))) / 100.0
        rh_frac = (sum(b["rh"]) / max(1, len(b["rh"]))) / 100.0
        pres_sfc = sum(b["pres"]) / max(1, len(b["pres"]))
        pres_msl = pres_sfc * math.pow(1.0 + (ISA_LAPSE_C_PER_M * station.elev_m) / (t_mean + 273.15), 5.255)
        sea_level_temp_c = t_mean + ISA_LAPSE_C_PER_M * station.elev_m
        freezing_msl = max(0.0, sea_level_temp_c / ISA_LAPSE_C_PER_M)

        monthly_out[f"{m:02d}"] = {
            "tempMeanC": round2(t_mean),
            "tempMinC": round2(t_min),
            "tempMaxC": round2(t_max),
            "seaLevelTempC": round2(sea_level_temp_c),
            "freezingLevelMslM": round1(freezing_msl),
            "windSpeedMeanMs": round2(w_mean),
            "windSpeedP90Ms": round2(w_p90),
            "windDirectionDeg": round1(w_dir),
            "precipMmPerDay": round2(precip_mean),
            "rainDaysFrac": round2(rain_days),
            "snowDaysFrac": round2(snow_days),
            "stormDaysFrac": round2(storm_days),
            "cloudCoverFrac": round2(clamp(cloud_frac, 0.0, 1.0)),
            "humidityFrac": round2(clamp(rh_frac, 0.0, 1.0)),
            "mslPressureHpa": round1(pres_msl),
        }

    return monthly_out


def fetch_batch_era5(batch: tuple[StationSpec, ...]) -> list[dict[str, dict[str, float]]]:
    params = urllib.parse.urlencode(
        {
            "latitude": ",".join(f"{s.lat:.2f}" for s in batch),
            "longitude": ",".join(f"{s.lon:.2f}" for s in batch),
            "start_date": ERA5_START_DATE,
            "end_date": ERA5_END_DATE,
            "daily": ERA5_DAILY_VARS,
            "wind_speed_unit": "ms",
            "timezone": "UTC",
        }
    )
    url = f"{ERA5_ENDPOINT}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_err: Exception | None = None
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            last_err = exc
            wait_s = 12.0 * (attempt + 1) if exc.code == 429 else 2.5 * (attempt + 1)
            print(f"[era5] HTTP {exc.code}, retrying in {wait_s:.0f}s...")
            time.sleep(wait_s)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_err = exc
            time.sleep(3.0 * (attempt + 1))
    else:
        raise RuntimeError(f"Failed fetching ERA5 batch: {last_err}")

    items = payload if isinstance(payload, list) else [payload]
    if len(items) != len(batch):
        raise RuntimeError(f"Expected {len(batch)} station payloads, got {len(items)}")
    return [_aggregate_daily_payload(st, item["daily"]) for st, item in zip(batch, items)]


def fetch_all_era5_climatology() -> dict[str, Any]:
    stations_data: dict[str, Any] = {}
    batch_size = 4
    for start in range(0, len(STATIONS), batch_size):
        batch = STATIONS[start : start + batch_size]
        names = ", ".join(s.id for s in batch)
        print(f"[era5] Fetching batch {start // batch_size + 1}/{(len(STATIONS) + batch_size - 1) // batch_size}: {names}...")
        results = fetch_batch_era5(batch)
        for st, monthly in zip(batch, results):
            stations_data[st.id] = {
                "name": st.name,
                "latDeg": st.lat,
                "lonDeg": st.lon,
                "elevationM": st.elev_m,
                "zone": st.zone,
                "monthly": monthly,
            }
        if start + batch_size < len(STATIONS):
            time.sleep(4.0)

    return {
        "schemaVersion": 1,
        "source": "Open-Meteo Historical Weather API (Copernicus ERA5 Reanalysis)",
        "licence": "CC BY 4.0",
        "attribution": "Weather data by Open-Meteo.com (Copernicus ERA5 reanalysis), CC BY 4.0",
        "period": f"{ERA5_START_DATE}..{ERA5_END_DATE}",
        "stations": stations_data,
    }


@dataclass(frozen=True)
class SynopticFeature:
    """One synoptic disturbance or ridge placed onto Europe for a monthly preset."""

    name: str
    lat: float
    lon: float
    inner_km: float
    outer_km: float
    weight: float
    station_ref: str
    # Anomalies / overrides applied relative to the station's real ERA5 monthly baseline:
    temp_delta_c: float = 0.0
    wind_scale: float = 1.0
    wind_add_ms: float = 0.0
    wind_dir_override: float | None = None
    wind_dir_shift: float = 0.0
    turbulence: float = 0.18
    visibility_km: float = 28.0
    fog_top_msl_m: float | None = None
    low_cloud: tuple[float, float, float, bool] | None = None  # (base, top, cov, isStorm)
    mid_cloud: tuple[float, float, float, bool] | None = None
    high_cloud: tuple[float, float, float, bool] | None = None
    precip_kind: str = "none"  # "none" | "rain" | "snow" | "auto"
    precip_intensity: float = 0.0
    thunderstorm: float = 0.0
    use_p90_wind: bool = False


@dataclass(frozen=True)
class MonthlyPresetTemplate:
    month: int
    slug: str
    display_name: str
    summary: str
    archetype: str  # "cyclonic" | "high" | "regional"
    base_station_refs: tuple[str, ...]
    base_temp_delta_c: float
    base_wind_scale: float
    base_wind_dir_shift: float
    base_turbulence: float
    base_visibility_km: float
    base_haze_top_m: float
    base_cloud_layers: tuple[tuple[float, float, float, bool], ...]
    features: tuple[SynopticFeature, ...]


def _make_monthly_templates() -> list[MonthlyPresetTemplate]:
    """36 rich continental presets (3 per month x 12 months), each with 14-16 regions."""
    templates: list[MonthlyPresetTemplate] = []

    def add(
        month: int,
        slug: str,
        display_name: str,
        summary: str,
        archetype: str,
        base_refs: tuple[str, ...],
        base_temp_delta: float,
        base_wind_scale: float,
        base_wind_dir_shift: float,
        base_turb: float,
        base_vis: float,
        base_haze: float,
        base_clouds: tuple[tuple[float, float, float, bool], ...],
        features: list[SynopticFeature],
    ) -> None:
        templates.append(
            MonthlyPresetTemplate(
                month=month,
                slug=slug,
                display_name=display_name,
                summary=summary,
                archetype=archetype,
                base_station_refs=base_refs,
                base_temp_delta_c=base_temp_delta,
                base_wind_scale=base_wind_scale,
                base_wind_dir_shift=base_wind_dir_shift,
                base_turbulence=base_turb,
                base_visibility_km=base_vis,
                base_haze_top_m=base_haze,
                base_cloud_layers=base_clouds,
                features=tuple(features),
            )
        )

    # Helper builders for common European regional anchors grounded in real ERA5 station baselines.
    def med_clear_anchors(
        temp_delta: float = 0.5,
        vis_west: float = 65.0,
        vis_east: float = 75.0,
        wind_scale: float = 0.85,
        wind_dir_med: float | None = None,
    ) -> list[SynopticFeature]:
        return [
            SynopticFeature(
                "iberia-ridge", 40.3, -3.8, 220, 560, 1.0, "madrid",
                temp_delta_c=temp_delta, wind_scale=wind_scale, wind_dir_override=wind_dir_med,
                turbulence=0.08, visibility_km=vis_west, fog_top_msl_m=2400,
                high_cloud=(7400, 9000, 0.20, False),
            ),
            SynopticFeature(
                "tyrrhenian-fair", 41.7, 12.6, 210, 540, 1.0, "rome",
                temp_delta_c=temp_delta, wind_scale=wind_scale, wind_dir_override=wind_dir_med,
                turbulence=0.10, visibility_km=vis_west + 4.0, fog_top_msl_m=2400,
                low_cloud=(1600, 2400, 0.22, False),
            ),
            SynopticFeature(
                "tunisia-coast-clear", 36.6, 10.2, 230, 580, 1.1, "tunis",
                temp_delta_c=temp_delta + 0.5, wind_scale=wind_scale,
                turbulence=0.09, visibility_km=vis_east, fog_top_msl_m=2600,
                high_cloud=(8000, 9500, 0.14, False),
            ),
            SynopticFeature(
                "cyrenaica-aegean-clear", 34.8, 21.8, 280, 680, 1.1, "benghazi",
                temp_delta_c=temp_delta + 1.0, wind_scale=wind_scale,
                turbulence=0.08, visibility_km=vis_east + 5.0, fog_top_msl_m=2800,
                high_cloud=(8200, 9600, 0.10, False),
            ),
        ]

    def storm_core(
        name: str,
        lat: float,
        lon: float,
        station: str,
        inner: float,
        outer: float,
        *,
        weight: float = 1.6,
        temp_delta: float = -1.5,
        wind_add: float = 4.5,
        wind_dir: float | None = None,
        turb: float = 0.68,
        vis: float = 4.2,
        fog_top: float = 1900.0,
        low_base: float = 480.0,
        low_top: float = 2300.0,
        low_cov: float = 0.94,
        mid_top: float = 6800.0,
        mid_cov: float = 0.84,
        precip_kind: str = "rain",
        precip_int: float = 0.84,
        thunder: float = 0.42,
        is_storm: bool = True,
    ) -> SynopticFeature:
        return SynopticFeature(
            name=name, lat=lat, lon=lon, inner_km=inner, outer_km=outer, weight=weight,
            station_ref=station, temp_delta_c=temp_delta, wind_scale=1.15, wind_add_ms=wind_add,
            wind_dir_override=wind_dir, turbulence=turb, visibility_km=vis, fog_top_msl_m=fog_top,
            low_cloud=(low_base, low_top, low_cov, is_storm),
            mid_cloud=(2700.0, mid_top, mid_cov, is_storm),
            precip_kind=precip_kind, precip_intensity=precip_int, thunderstorm=thunder,
            use_p90_wind=True,
        )

    def rain_band(
        name: str,
        lat: float,
        lon: float,
        station: str,
        inner: float,
        outer: float,
        *,
        weight: float = 1.25,
        temp_delta: float = -0.8,
        wind_add: float = 2.0,
        wind_dir: float | None = None,
        turb: float = 0.42,
        vis: float = 7.5,
        low_base: float = 650.0,
        low_cov: float = 0.88,
        mid_cov: float = 0.72,
        precip_kind: str = "rain",
        precip_int: float = 0.58,
        thunder: float = 0.12,
    ) -> SynopticFeature:
        return SynopticFeature(
            name=name, lat=lat, lon=lon, inner_km=inner, outer_km=outer, weight=weight,
            station_ref=station, temp_delta_c=temp_delta, wind_scale=1.05, wind_add_ms=wind_add,
            wind_dir_override=wind_dir, turbulence=turb, visibility_km=vis, fog_top_msl_m=1800.0,
            low_cloud=(low_base, 2200.0, low_cov, False),
            mid_cloud=(2900.0, 5600.0, mid_cov, False),
            precip_kind=precip_kind, precip_intensity=precip_int, thunderstorm=thunder,
            use_p90_wind=True,
        )

    def snow_cell(
        name: str,
        lat: float,
        lon: float,
        station: str,
        inner: float,
        outer: float,
        *,
        weight: float = 1.5,
        temp_delta: float = -4.5,
        wind_add: float = 3.2,
        wind_dir: float | None = None,
        turb: float = 0.52,
        vis: float = 2.6,
        precip_int: float = 0.78,
        thunder: float = 0.08,
    ) -> SynopticFeature:
        return SynopticFeature(
            name=name, lat=lat, lon=lon, inner_km=inner, outer_km=outer, weight=weight,
            station_ref=station, temp_delta_c=temp_delta, wind_scale=1.1, wind_add_ms=wind_add,
            wind_dir_override=wind_dir, turbulence=turb, visibility_km=vis, fog_top_msl_m=2400.0,
            low_cloud=(420.0, 2100.0, 0.95, True),
            mid_cloud=(2500.0, 5800.0, 0.85, False),
            precip_kind="snow", precip_intensity=precip_int, thunderstorm=thunder,
            use_p90_wind=True,
        )

    def fog_bank(
        name: str,
        lat: float,
        lon: float,
        station: str,
        inner: float,
        outer: float,
        *,
        weight: float = 1.4,
        temp_delta: float = -1.5,
        vis: float = 1.6,
        fog_top: float = 420.0,
        low_cov: float = 0.72,
    ) -> SynopticFeature:
        return SynopticFeature(
            name=name, lat=lat, lon=lon, inner_km=inner, outer_km=outer, weight=weight,
            station_ref=station, temp_delta_c=temp_delta, wind_scale=0.35, wind_add_ms=0.0,
            turbulence=0.04, visibility_km=vis, fog_top_msl_m=fog_top,
            low_cloud=(120.0, 520.0, low_cov, False),
            precip_kind="none", precip_intensity=0.0, thunderstorm=0.0,
        )

    def high_ridge(
        name: str,
        lat: float,
        lon: float,
        station: str,
        inner: float,
        outer: float,
        *,
        weight: float = 1.15,
        temp_delta: float = 1.5,
        wind_scale: float = 0.55,
        wind_dir: float | None = None,
        vis: float = 68.0,
        low_cov: float = 0.14,
        high_cov: float = 0.18,
    ) -> SynopticFeature:
        return SynopticFeature(
            name=name, lat=lat, lon=lon, inner_km=inner, outer_km=outer, weight=weight,
            station_ref=station, temp_delta_c=temp_delta, wind_scale=wind_scale,
            wind_dir_override=wind_dir, turbulence=0.06, visibility_km=vis, fog_top_msl_m=2400.0,
            low_cloud=(1700.0, 2500.0, low_cov, False) if low_cov > 0.0 else None,
            high_cloud=(7400.0, 9200.0, high_cov, False) if high_cov > 0.0 else None,
            precip_kind="none", precip_intensity=0.0, thunderstorm=0.0,
        )

    def overcast_deck(
        name: str,
        lat: float,
        lon: float,
        station: str,
        inner: float,
        outer: float,
        *,
        weight: float = 1.15,
        temp_delta: float = -0.5,
        wind_scale: float = 0.85,
        wind_dir: float | None = None,
        vis: float = 14.0,
        low_base: float = 750.0,
        low_cov: float = 0.86,
        mid_cov: float = 0.45,
        precip_kind: str = "none",
        precip_int: float = 0.0,
    ) -> SynopticFeature:
        return SynopticFeature(
            name=name, lat=lat, lon=lon, inner_km=inner, outer_km=outer, weight=weight,
            station_ref=station, temp_delta_c=temp_delta, wind_scale=wind_scale,
            wind_dir_override=wind_dir, turbulence=0.18, visibility_km=vis, fog_top_msl_m=1500.0,
            low_cloud=(low_base, 1900.0, low_cov, False),
            mid_cloud=(3100.0, 4800.0, mid_cov, False) if mid_cov > 0.0 else None,
            precip_kind=precip_kind, precip_intensity=precip_int, thunderstorm=0.0,
        )

    def convective_cluster(
        name: str,
        lat: float,
        lon: float,
        station: str,
        inner: float,
        outer: float,
        *,
        weight: float = 1.75,
        temp_delta: float = 2.5,
        wind_add: float = 4.0,
        wind_dir: float | None = None,
        vis: float = 5.0,
        precip_int: float = 0.86,
        thunder: float = 0.85,
    ) -> SynopticFeature:
        return SynopticFeature(
            name=name, lat=lat, lon=lon, inner_km=inner, outer_km=outer, weight=weight,
            station_ref=station, temp_delta_c=temp_delta, wind_scale=1.1, wind_add_ms=wind_add,
            wind_dir_override=wind_dir, turbulence=0.72, visibility_km=vis, fog_top_msl_m=2400.0,
            low_cloud=(950.0, 2600.0, 0.88, True),
            mid_cloud=(2800.0, 9800.0, 0.90, True),
            high_cloud=(9200.0, 11800.0, 0.72, True),
            precip_kind="rain", precip_intensity=precip_int, thunderstorm=thunder,
            use_p90_wind=True,
        )

    # ==================== JANUARY (01) ====================
    add(
        1, "01-atlantic-bomb-cyclone", "Jan — Atlantic Bomb Cyclone",
        "Deep winter North Atlantic low pounding Britain, Normandy, and the North Sea with SW gales and rain squalls while blizzards sweep the Alps and Norway.",
        "cyclonic", ("paris", "prague", "berlin"), 0.5, 1.15, 0.0, 0.24, 24.0, 1900.0,
        ((1400, 2600, 0.55, False), (5200, 7400, 0.45, False)),
        [
            storm_core("irish-sea-bomb-low", 53.2, -4.8, "london", 190, 560, weight=1.7, wind_add=7.0, wind_dir=235, turb=0.78, vis=3.6, precip_int=0.88, thunder=0.35),
            storm_core("channel-gale-front", 49.6, -1.2, "normandy", 160, 480, weight=1.6, wind_add=5.5, wind_dir=248, turb=0.68, vis=4.5, precip_int=0.82, thunder=0.28),
            rain_band("brittany-biscay-squalls", 47.4, -4.5, "brest", 170, 470, wind_add=4.8, wind_dir=255, vis=5.5, precip_int=0.74, thunder=0.22),
            rain_band("north-sea-front", 55.0, 3.2, "london", 190, 520, wind_add=5.0, wind_dir=215, vis=6.0, precip_int=0.68, thunder=0.18),
            rain_band("paris-rhine-rainband", 49.5, 4.5, "paris", 160, 440, wind_add=2.5, wind_dir=235, vis=8.5, precip_int=0.55),
            snow_cell("norway-fjord-blizzard", 60.4, 6.2, "bergen", 190, 520, temp_delta=-2.5, wind_add=5.5, wind_dir=190, vis=2.2, precip_int=0.86),
            snow_cell("oslo-skagerrak-snow", 59.6, 11.2, "oslo", 160, 440, temp_delta=-2.0, wind_add=3.0, wind_dir=175, vis=3.0, precip_int=0.72),
            snow_cell("alpine-crest-blizzard", 46.8, 10.6, "innsbruck", 160, 420, temp_delta=-3.5, wind_add=4.0, wind_dir=275, vis=2.0, precip_int=0.85),
            overcast_deck("north-german-gloom", 52.8, 12.8, "berlin", 190, 500, wind_dir=225, vis=12.0, low_cov=0.84, precip_kind="auto", precip_int=0.25),
            overcast_deck("bohemia-vistula-cold", 51.2, 18.8, "warsaw", 220, 580, temp_delta=-2.5, wind_dir=195, vis=16.0, low_cov=0.76, precip_kind="snow", precip_int=0.30),
            *med_clear_anchors(temp_delta=0.8, vis_west=58.0, vis_east=72.0),
        ],
    )
    add(
        1, "01-siberian-high-frost", "Jan — Siberian High Freeze",
        "Vast continental anticyclone locking Central and Eastern Europe in clear sub-zero arctic air, freezing valley fog in the Rhine and Po, and snow squalls over the Balkans/Aegean.",
        "high", ("berlin", "prague", "paris"), -5.5, 0.72, 95.0, 0.08, 48.0, 1400.0,
        ((2400, 3200, 0.18, False),),
        [
            high_ridge("vistula-arctic-dome", 52.8, 22.0, "warsaw", 300, 780, weight=1.6, temp_delta=-8.5, wind_scale=0.65, wind_dir=65, vis=72.0, low_cov=0.08, high_cov=0.12),
            high_ridge("berlin-prague-freeze", 51.4, 13.8, "berlin", 240, 620, weight=1.4, temp_delta=-7.2, wind_scale=0.60, wind_dir=75, vis=64.0, low_cov=0.10, high_cov=0.15),
            high_ridge("scandinavia-clear-cold", 59.8, 11.8, "oslo", 250, 640, weight=1.3, temp_delta=-6.5, wind_scale=0.55, wind_dir=50, vis=75.0, low_cov=0.06, high_cov=0.10),
            high_ridge("paris-normandy-crisp", 49.0, 0.8, "normandy", 210, 540, temp_delta=-5.0, wind_scale=0.70, wind_dir=85, vis=54.0, low_cov=0.18),
            fog_bank("rhine-freezing-fog", 50.6, 7.2, "paris", 95, 250, weight=1.7, temp_delta=-5.8, vis=1.3, fog_top=380, low_cov=0.78),
            fog_bank("po-valley-inversion-fog", 45.1, 10.6, "innsbruck", 110, 270, weight=1.7, temp_delta=-4.0, vis=1.2, fog_top=440, low_cov=0.82),
            fog_bank("london-thames-frost-mist", 51.5, -0.2, "london", 90, 240, weight=1.5, temp_delta=-4.5, vis=2.1, fog_top=360, low_cov=0.65),
            overcast_deck("north-sea-lake-effect", 54.8, 2.5, "london", 140, 380, temp_delta=-4.0, wind_dir=70, vis=9.0, low_cov=0.82, precip_kind="snow", precip_int=0.38),
            snow_cell("aegean-balkan-snow-trough", 39.2, 23.2, "athens", 170, 460, temp_delta=-6.5, wind_add=4.5, wind_dir=25, vis=3.2, precip_int=0.72),
            rain_band("central-med-cold-low", 36.8, 14.5, "tunis", 170, 440, temp_delta=-2.5, wind_add=3.5, wind_dir=45, vis=7.0, precip_int=0.60, thunder=0.25),
            rain_band("atlantic-approach-brest", 48.2, -7.8, "brest", 160, 420, temp_delta=-1.0, wind_add=3.0, wind_dir=150, vis=9.0, precip_int=0.45),
            high_ridge("iberia-winter-sun", 39.6, -4.4, "madrid", 230, 580, temp_delta=-1.5, wind_scale=0.65, wind_dir=60, vis=74.0, low_cov=0.08),
            high_ridge("alps-above-inversion", 46.9, 10.2, "innsbruck", 140, 340, temp_delta=-5.5, wind_scale=0.50, wind_dir=80, vis=82.0, low_cov=0.05),
            high_ridge("cyrenaica-dry-breeze", 32.5, 20.4, "benghazi", 230, 580, temp_delta=-1.0, wind_scale=0.90, wind_dir=35, vis=65.0, low_cov=0.20),
        ],
    )
    add(
        1, "01-alpine-foehn-squalls", "Jan — Alpine Foehn & Genoa Low",
        "Deep Genoa cyclone lashing northern Italy and the southern Alps with heavy snow and rain while warm southerly foehn clears Bavaria and polar troughs sweep the North Sea.",
        "regional", ("paris", "berlin", "warsaw"), -0.8, 1.0, 20.0, 0.22, 30.0, 1800.0,
        ((1500, 2800, 0.45, False),),
        [
            storm_core("genoa-winter-cyclone", 43.8, 9.8, "rome", 150, 430, weight=1.8, temp_delta=-2.0, wind_add=6.0, wind_dir=165, vis=3.8, precip_int=0.86, thunder=0.45),
            snow_cell("south-alps-heavy-snow", 46.3, 10.4, "innsbruck", 150, 380, weight=1.7, temp_delta=-3.0, wind_add=5.0, wind_dir=175, vis=1.9, precip_int=0.92),
            high_ridge("bavaria-bohemia-foehn", 49.4, 13.0, "prague", 170, 440, weight=1.4, temp_delta=4.8, wind_scale=1.15, wind_dir=175, vis=76.0, low_cov=0.10, high_cov=0.35),
            rain_band("tyrrhenian-adriatic-front", 41.2, 14.5, "rome", 180, 480, wind_add=4.0, wind_dir=195, vis=6.5, precip_int=0.70, thunder=0.30),
            storm_core("north-sea-polar-trough", 57.5, 2.8, "bergen", 180, 500, weight=1.6, temp_delta=-2.5, wind_add=6.0, wind_dir=315, vis=3.2, precip_kind="snow", precip_int=0.80, thunder=0.25),
            rain_band("uk-channel-squalls", 51.2, -1.0, "london", 160, 440, temp_delta=-1.2, wind_add=3.5, wind_dir=300, vis=7.0, precip_int=0.62, thunder=0.16),
            overcast_deck("normandy-paris-showers", 48.8, 1.8, "paris", 160, 430, wind_dir=285, vis=13.0, low_cov=0.78, precip_kind="rain", precip_int=0.32),
            snow_cell("norway-west-squalls", 60.6, 6.0, "bergen", 160, 420, temp_delta=-3.0, wind_add=4.5, wind_dir=320, vis=2.5, precip_int=0.78),
            overcast_deck("poland-cold-advection", 52.6, 20.6, "warsaw", 220, 560, temp_delta=-2.0, wind_dir=145, vis=18.0, low_cov=0.72, precip_kind="snow", precip_int=0.28),
            high_ridge("iberia-atlantic-high", 39.2, -5.2, "madrid", 240, 600, temp_delta=1.0, wind_scale=0.65, wind_dir=350, vis=72.0, low_cov=0.12),
            rain_band("tunis-sicily-squalls", 37.2, 11.2, "tunis", 150, 380, wind_add=3.5, wind_dir=275, vis=7.5, precip_int=0.58, thunder=0.28),
            high_ridge("aegean-warm-sector", 37.6, 23.8, "athens", 200, 520, temp_delta=2.0, wind_scale=0.95, wind_dir=185, vis=58.0, low_cov=0.25),
            high_ridge("cyrenaica-warm-ridge", 32.3, 20.2, "benghazi", 240, 580, temp_delta=2.5, wind_scale=0.80, wind_dir=195, vis=68.0, low_cov=0.12),
            overcast_deck("berlin-prefrontal-deck", 52.6, 13.4, "berlin", 160, 420, temp_delta=1.0, wind_dir=160, vis=20.0, low_cov=0.64),
        ],
    )

    # ==================== FEBRUARY (02) ====================
    add(
        2, "02-north-sea-blizzard-trough", "Feb — North Sea Blizzard Trough",
        "Arctic maritime plunge driving heavy snow squalls and NNW gales across Norway, Britain, Low Countries, and Germany while Iberia and North Africa stay bright and dry.",
        "cyclonic", ("paris", "berlin", "prague"), -3.2, 1.15, 40.0, 0.28, 22.0, 1700.0,
        ((1100, 2400, 0.62, False),),
        [
            snow_cell("north-sea-arctic-plunge", 56.2, 3.8, "bergen", 200, 540, weight=1.7, temp_delta=-5.0, wind_add=6.5, wind_dir=340, turb=0.72, vis=2.2, precip_int=0.88, thunder=0.22),
            snow_cell("norway-coast-blizzard", 60.3, 6.2, "bergen", 180, 480, weight=1.6, temp_delta=-5.5, wind_add=5.5, wind_dir=335, vis=1.9, precip_int=0.90),
            snow_cell("north-germany-snow-bands", 52.8, 12.2, "berlin", 180, 480, weight=1.5, temp_delta=-5.2, wind_add=4.5, wind_dir=325, vis=2.6, precip_int=0.80),
            snow_cell("low-countries-channel-squalls", 51.0, 2.2, "london", 160, 430, weight=1.5, temp_delta=-4.5, wind_add=4.8, wind_dir=345, vis=3.0, precip_int=0.74, thunder=0.18),
            snow_cell("alpine-north-upslope", 47.4, 11.2, "innsbruck", 160, 400, weight=1.6, temp_delta=-5.8, wind_add=4.0, wind_dir=345, vis=2.0, precip_int=0.88),
            snow_cell("bohemia-poland-flurries", 51.2, 18.6, "warsaw", 210, 540, temp_delta=-5.0, wind_add=3.5, wind_dir=320, vis=3.4, precip_int=0.68),
            rain_band("normandy-brest-sleet", 48.8, -2.6, "brest", 150, 400, temp_delta=-3.5, wind_add=4.0, wind_dir=340, vis=6.0, precip_kind="auto", precip_int=0.60, thunder=0.14),
            overcast_deck("paris-cold-cumulus", 48.4, 2.6, "paris", 150, 390, temp_delta=-3.8, wind_dir=335, vis=12.0, low_cov=0.78, precip_kind="snow", precip_int=0.35),
            rain_band("adriatic-cold-front", 42.6, 15.2, "rome", 160, 420, temp_delta=-2.5, wind_add=4.0, wind_dir=25, vis=7.0, precip_int=0.62, thunder=0.24),
            high_ridge("scandinavia-east-cold", 59.8, 14.5, "oslo", 180, 460, temp_delta=-6.0, wind_scale=0.80, wind_dir=350, vis=45.0, low_cov=0.35),
            *med_clear_anchors(temp_delta=-0.8, vis_west=66.0, vis_east=74.0, wind_dir_med=345),
        ],
    )
    add(
        2, "02-biscay-warm-sector", "Feb — Biscay Warm Sector",
        "Mild moist Atlantic warm front shrouding Western and Central Europe in low stratus, coastal fog, and steady drizzle while Alpine peaks see heavy wet snow.",
        "regional", ("paris", "normandy", "berlin"), 2.4, 0.95, -15.0, 0.16, 14.0, 1400.0,
        ((650, 1900, 0.78, False), (3200, 5200, 0.55, False)),
        [
            rain_band("biscay-warm-front-core", 47.8, -4.6, "brest", 180, 500, weight=1.5, temp_delta=2.8, wind_add=3.5, wind_dir=225, vis=4.5, low_base=320, low_cov=0.96, precip_int=0.72),
            rain_band("channel-normandy-drizzle", 49.6, -0.5, "normandy", 160, 440, weight=1.4, temp_delta=2.5, wind_add=2.8, wind_dir=235, vis=4.2, low_base=300, low_cov=0.95, precip_int=0.62),
            fog_bank("dover-london-advection-fog", 51.3, 0.4, "london", 110, 290, weight=1.6, temp_delta=2.2, vis=1.8, fog_top=460, low_cov=0.92),
            overcast_deck("paris-low-stratus", 48.6, 3.2, "paris", 170, 440, temp_delta=2.4, wind_dir=230, vis=6.5, low_base=420, low_cov=0.92, precip_kind="rain", precip_int=0.38),
            overcast_deck("berlin-rhine-grey", 52.2, 12.6, "berlin", 200, 520, temp_delta=1.8, wind_dir=240, vis=8.5, low_base=500, low_cov=0.90, precip_kind="rain", precip_int=0.34),
            overcast_deck("prague-bohemia-mist", 49.9, 14.6, "prague", 160, 420, temp_delta=1.2, wind_dir=245, vis=7.0, low_base=480, low_cov=0.88, precip_kind="auto", precip_int=0.30),
            snow_cell("alps-wet-snowpack", 46.8, 10.6, "innsbruck", 150, 390, weight=1.5, temp_delta=-0.5, wind_add=2.5, wind_dir=250, vis=2.8, precip_int=0.72),
            snow_cell("norway-warm-occlusion", 60.2, 6.0, "bergen", 180, 480, temp_delta=0.5, wind_add=4.0, wind_dir=205, vis=3.2, precip_int=0.74),
            overcast_deck("warsaw-cold-wedge", 52.4, 21.4, "warsaw", 220, 560, temp_delta=-1.8, wind_dir=180, vis=12.0, low_cov=0.84, precip_kind="snow", precip_int=0.36),
            high_ridge("oslo-finnmark-cold", 59.9, 12.2, "oslo", 160, 400, temp_delta=-1.0, wind_scale=0.75, wind_dir=165, vis=28.0, low_cov=0.55),
            *med_clear_anchors(temp_delta=1.8, vis_west=62.0, vis_east=76.0),
        ],
    )
    add(
        2, "02-mediterranean-bora-ridge", "Feb — Continental Ridge & Bora",
        "Strong Central European high pressure driving crisp clear skies from France to Poland alongside fierce dry NE Bora winds over the Adriatic and Rhône Mistral.",
        "high", ("berlin", "prague", "paris"), -1.5, 0.75, 45.0, 0.10, 62.0, 2100.0,
        ((7200, 8800, 0.16, False),),
        [
            high_ridge("central-europe-winter-high", 50.6, 13.2, "prague", 280, 720, weight=1.5, temp_delta=-2.2, wind_scale=0.50, wind_dir=55, vis=76.0, low_cov=0.06),
            high_ridge("france-normandy-sun", 49.0, 0.6, "normandy", 230, 580, temp_delta=-0.8, wind_scale=0.65, wind_dir=65, vis=68.0, low_cov=0.14),
            high_ridge("poland-clear-frost", 52.4, 21.2, "warsaw", 250, 620, temp_delta=-3.5, wind_scale=0.55, wind_dir=40, vis=72.0, low_cov=0.08),
            high_ridge("london-channel-bright", 51.6, -0.4, "london", 180, 460, temp_delta=-0.5, wind_scale=0.70, wind_dir=75, vis=58.0, low_cov=0.22),
            SynopticFeature("adriatic-bora-gale", 44.2, 14.8, 130, 360, 1.7, "rome", temp_delta_c=-3.2, wind_scale=1.3, wind_add_ms=8.0, wind_dir_override=45, turbulence=0.66, visibility_km=42.0, fog_top_msl_m=2200, low_cloud=(1800, 2600, 0.25, False), use_p90_wind=True),
            SynopticFeature("rhone-mistral-jet", 43.6, 4.8, 120, 340, 1.6, "paris", temp_delta_c=-1.0, wind_scale=1.25, wind_add_ms=7.5, wind_dir_override=345, turbulence=0.58, visibility_km=68.0, fog_top_msl_m=2400, high_cloud=(7800, 9200, 0.12, False), use_p90_wind=True),
            rain_band("ionian-aegean-low", 37.8, 21.8, "athens", 180, 480, temp_delta=-1.5, wind_add=4.5, wind_dir=35, vis=6.5, precip_int=0.68, thunder=0.32),
            rain_band("libya-med-showers", 33.2, 19.6, "benghazi", 160, 420, temp_delta=-1.0, wind_add=3.2, wind_dir=355, vis=9.0, precip_int=0.45, thunder=0.18),
            fog_bank("po-danube-morning-mist", 45.2, 10.4, "innsbruck", 95, 240, weight=1.5, temp_delta=-2.0, vis=2.2, fog_top=380, low_cov=0.55),
            overcast_deck("norway-coastal-cloud", 60.4, 5.5, "bergen", 170, 450, temp_delta=-1.5, wind_dir=205, vis=16.0, low_cov=0.78, precip_kind="snow", precip_int=0.35),
            high_ridge("oslo-crisp-sun", 59.8, 11.4, "oslo", 170, 440, temp_delta=-3.0, wind_scale=0.60, wind_dir=30, vis=70.0, low_cov=0.12),
            high_ridge("iberia-clear-ridge", 40.0, -4.2, "madrid", 240, 600, temp_delta=0.8, wind_scale=0.65, wind_dir=45, vis=74.0, low_cov=0.08),
            high_ridge("gibraltar-levanter-breeze", 36.2, -5.2, "gibraltar", 160, 420, temp_delta=0.5, wind_scale=1.1, wind_dir=95, vis=52.0, low_cov=0.22),
            high_ridge("tunis-clear-cool", 36.8, 10.2, "tunis", 190, 480, temp_delta=-0.5, wind_scale=0.95, wind_dir=20, vis=60.0, low_cov=0.18),
        ],
    )

    # ==================== MARCH (03) ====================
    add(
        3, "03-equinoctial-channel-gales", "Mar — Equinoctial Channel Gales",
        "Vigorous March frontal train racing across Biscay, the Channel, and the North Sea with gusty WSW gales, heavy showers, and late-winter Alpine/Nordic snow.",
        "cyclonic", ("paris", "berlin", "prague"), 0.2, 1.15, 0.0, 0.24, 28.0, 2100.0,
        ((1500, 2700, 0.50, False), (5800, 7800, 0.40, False)),
        [
            storm_core("channel-equinox-gale", 50.2, -1.8, "normandy", 170, 500, weight=1.7, wind_add=6.0, wind_dir=252, turb=0.72, vis=4.2, precip_int=0.84, thunder=0.36),
            storm_core("brest-biscay-storm", 48.0, -5.2, "brest", 170, 470, weight=1.6, wind_add=6.2, wind_dir=260, turb=0.70, vis=4.6, precip_int=0.80, thunder=0.30),
            rain_band("london-north-sea-front", 53.2, 1.8, "london", 190, 520, wind_add=4.8, wind_dir=240, vis=6.0, precip_int=0.70, thunder=0.22),
            rain_band("paris-rhine-squalls", 49.4, 4.8, "paris", 160, 440, wind_add=3.0, wind_dir=245, vis=8.0, precip_int=0.58, thunder=0.18),
            snow_cell("bergen-fjord-gale", 60.4, 5.8, "bergen", 180, 480, temp_delta=-1.8, wind_add=5.2, wind_dir=220, vis=2.6, precip_int=0.80),
            snow_cell("alps-late-winter-snow", 46.9, 10.8, "innsbruck", 150, 390, temp_delta=-2.5, wind_add=3.8, wind_dir=280, vis=2.5, precip_int=0.78),
            overcast_deck("berlin-blustery-front", 52.6, 13.4, "berlin", 180, 480, wind_dir=245, vis=12.0, low_cov=0.82, precip_kind="rain", precip_int=0.40),
            overcast_deck("prague-warsaw-prefront", 51.2, 18.2, "warsaw", 220, 560, temp_delta=0.8, wind_dir=215, vis=22.0, low_cov=0.62, precip_kind="rain", precip_int=0.20),
            overcast_deck("oslo-sleet-deck", 59.8, 11.0, "oslo", 170, 440, temp_delta=-1.2, wind_dir=200, vis=9.0, low_cov=0.85, precip_kind="snow", precip_int=0.48),
            *med_clear_anchors(temp_delta=1.0, vis_west=64.0, vis_east=76.0),
        ],
    )
    add(
        3, "03-continental-spring-high", "Mar — Early Spring Blocking High",
        "Calm sunny anticyclone bringing crisp high-visibility skies across France, Germany, and Poland with morning river-valley mist and breezy desert dust over Libya.",
        "high", ("paris", "berlin", "prague"), 1.6, 0.65, -25.0, 0.08, 66.0, 2300.0,
        ((2400, 3200, 0.16, False), (7600, 9200, 0.18, False)),
        [
            high_ridge("europe-central-spring-high", 50.8, 11.4, "prague", 290, 740, weight=1.5, temp_delta=2.4, wind_scale=0.50, wind_dir=120, vis=78.0, low_cov=0.10),
            high_ridge("france-channel-fair", 49.2, 0.2, "normandy", 230, 580, temp_delta=2.0, wind_scale=0.60, wind_dir=135, vis=68.0, low_cov=0.16),
            high_ridge("poland-baltic-sun", 52.5, 21.0, "warsaw", 250, 620, temp_delta=1.5, wind_scale=0.55, wind_dir=110, vis=74.0, low_cov=0.10),
            high_ridge("uk-crisp-spring", 52.2, -1.2, "london", 190, 480, temp_delta=1.6, wind_scale=0.68, wind_dir=150, vis=58.0, low_cov=0.22),
            fog_bank("rhine-morning-mist", 50.4, 7.4, "paris", 85, 220, weight=1.5, temp_delta=-0.8, vis=2.0, fog_top=360, low_cov=0.58),
            fog_bank("po-valley-mist", 45.1, 10.6, "innsbruck", 95, 240, weight=1.5, temp_delta=-0.5, vis=2.2, fog_top=380, low_cov=0.52),
            overcast_deck("norway-atlantic-brush", 60.5, 5.4, "bergen", 170, 450, wind_dir=210, vis=15.0, low_cov=0.74, precip_kind="rain", precip_int=0.30),
            high_ridge("oslo-clear-spring", 59.8, 11.4, "oslo", 180, 460, temp_delta=1.0, wind_scale=0.60, wind_dir=170, vis=68.0, low_cov=0.16),
            high_ridge("alps-bluebird-spring", 46.8, 10.4, "innsbruck", 160, 400, temp_delta=1.8, wind_scale=0.55, wind_dir=155, vis=85.0, low_cov=0.08),
            high_ridge("iberia-warm-sun", 40.0, -4.0, "madrid", 240, 600, temp_delta=2.2, wind_scale=0.65, wind_dir=130, vis=76.0, low_cov=0.10),
            high_ridge("italy-clear-spring", 41.8, 12.6, "rome", 210, 520, temp_delta=1.8, wind_scale=0.65, wind_dir=145, vis=70.0, low_cov=0.14),
            high_ridge("aegean-bright", 38.0, 23.8, "athens", 210, 520, temp_delta=1.5, wind_scale=0.75, wind_dir=35, vis=72.0, low_cov=0.12),
            SynopticFeature("libya-spring-ghibli", 32.2, 19.8, 210, 540, 1.5, "benghazi", temp_delta_c=4.8, wind_scale=1.25, wind_add_ms=5.5, wind_dir_override=165, turbulence=0.45, visibility_km=7.5, fog_top_msl_m=2200, high_cloud=(8200, 9600, 0.25, False), use_p90_wind=True),
            high_ridge("tunis-warm-haze", 36.8, 10.2, "tunis", 190, 480, temp_delta=2.2, wind_scale=0.90, wind_dir=155, vis=38.0, low_cov=0.16),
        ],
    )
    add(
        3, "03-genoa-low-snowline", "Mar — Genoa Cyclone & Alpine Snow",
        "Deep western Mediterranean cyclone wrapping torrential rain and thunder across Rome and Tunis with heavy Alpine snow while brisk NE winds clear Northern Europe.",
        "regional", ("paris", "berlin", "warsaw"), -0.8, 0.95, 35.0, 0.16, 44.0, 2100.0,
        ((2000, 3200, 0.34, False),),
        [
            storm_core("genoa-tyrrhenian-cyclone", 42.4, 10.8, "rome", 170, 470, weight=1.8, temp_delta=-1.8, wind_add=5.8, wind_dir=175, vis=4.0, precip_int=0.88, thunder=0.60),
            snow_cell("alps-heavy-march-snow", 46.6, 10.4, "innsbruck", 160, 410, weight=1.7, temp_delta=-3.2, wind_add=4.2, wind_dir=155, vis=2.1, precip_int=0.90),
            rain_band("tunis-sicily-front", 37.2, 11.6, "tunis", 170, 460, wind_add=4.5, wind_dir=285, vis=5.5, precip_int=0.76, thunder=0.48),
            rain_band("provence-adriatic-rain", 43.8, 7.2, "rome", 140, 380, temp_delta=-1.5, wind_add=3.8, wind_dir=75, vis=6.5, precip_int=0.66, thunder=0.28),
            rain_band("aegean-warm-front", 38.2, 22.8, "athens", 170, 450, temp_delta=1.0, wind_add=3.5, wind_dir=170, vis=8.5, precip_int=0.52, thunder=0.25),
            overcast_deck("bohemia-danube-shield", 49.4, 15.2, "prague", 170, 440, temp_delta=-1.2, wind_dir=65, vis=12.0, low_cov=0.86, precip_kind="auto", precip_int=0.38),
            high_ridge("berlin-warsaw-dry-ne", 52.6, 17.5, "warsaw", 250, 620, temp_delta=-1.8, wind_scale=0.85, wind_dir=60, vis=62.0, low_cov=0.20),
            high_ridge("channel-uk-breezy-clear", 50.8, -0.8, "london", 210, 540, temp_delta=-0.6, wind_scale=0.95, wind_dir=55, vis=56.0, low_cov=0.24),
            high_ridge("paris-normandy-crisp", 48.6, 1.4, "paris", 180, 460, temp_delta=-0.8, wind_scale=0.90, wind_dir=50, vis=58.0, low_cov=0.22),
            high_ridge("scandinavia-high", 60.0, 9.5, "oslo", 240, 600, temp_delta=-2.0, wind_scale=0.65, wind_dir=45, vis=70.0, low_cov=0.14),
            rain_band("east-iberia-wrap", 39.8, -1.2, "madrid", 150, 380, temp_delta=-1.8, wind_add=2.5, wind_dir=20, vis=9.0, precip_int=0.45),
            high_ridge("gibraltar-atlantic-clear", 36.2, -5.8, "gibraltar", 180, 460, temp_delta=0.2, wind_scale=0.85, wind_dir=330, vis=64.0, low_cov=0.16),
            high_ridge("benghazi-warm-southerly", 32.4, 20.4, "benghazi", 220, 560, temp_delta=2.8, wind_scale=1.05, wind_dir=185, vis=48.0, low_cov=0.14),
            overcast_deck("brest-atlantic-clouds", 48.4, -5.0, "brest", 150, 380, wind_dir=65, vis=24.0, low_cov=0.58),
        ],
    )

    # ==================== APRIL (04) ====================
    add(
        4, "04-april-showers-polar-trough", "Apr — April Showers & Squalls",
        "Unstable maritime polar air bursting with brisk convective showers, brief hail squalls, and sunny breaks from England and Normandy to Berlin and Prague.",
        "cyclonic", ("paris", "berlin", "prague"), -1.4, 1.12, 15.0, 0.30, 26.0, 2300.0,
        ((1300, 2900, 0.52, False),),
        [
            storm_core("channel-april-squalls", 50.4, -0.8, "normandy", 150, 440, weight=1.6, temp_delta=-2.2, wind_add=4.5, wind_dir=295, turb=0.66, vis=5.5, low_base=750, low_cov=0.82, mid_top=7200, mid_cov=0.76, precip_int=0.76, thunder=0.50),
            rain_band("uk-brisk-showers", 52.6, -1.4, "london", 160, 430, temp_delta=-2.0, wind_add=4.0, wind_dir=305, vis=7.5, precip_int=0.64, thunder=0.34),
            storm_core("rhine-north-german-squalls", 52.2, 10.6, "berlin", 160, 450, weight=1.55, temp_delta=-2.4, wind_add=4.2, wind_dir=290, turb=0.62, vis=5.8, precip_int=0.74, thunder=0.52),
            rain_band("bohemia-showers", 50.0, 14.8, "prague", 150, 400, temp_delta=-1.8, wind_add=3.0, wind_dir=285, vis=8.5, precip_int=0.58, thunder=0.35),
            snow_cell("alps-april-snow-squalls", 46.9, 10.6, "innsbruck", 140, 360, temp_delta=-3.5, wind_add=3.5, wind_dir=310, vis=3.2, precip_int=0.70, thunder=0.20),
            rain_band("bergen-north-sea-trough", 59.4, 5.2, "bergen", 180, 480, temp_delta=-2.2, wind_add=4.5, wind_dir=315, vis=6.5, precip_kind="auto", precip_int=0.66, thunder=0.22),
            rain_band("brest-postfrontal-showers", 48.2, -4.6, "brest", 140, 380, temp_delta=-1.5, wind_add=3.2, wind_dir=305, vis=9.5, precip_int=0.50, thunder=0.22),
            overcast_deck("warsaw-cumulus-field", 52.3, 21.0, "warsaw", 200, 520, temp_delta=-1.5, wind_dir=280, vis=18.0, low_cov=0.68, precip_kind="rain", precip_int=0.35),
            overcast_deck("oslo-chilly-showers", 59.9, 11.0, "oslo", 160, 420, temp_delta=-1.8, wind_dir=300, vis=14.0, low_cov=0.72, precip_kind="auto", precip_int=0.36),
            *med_clear_anchors(temp_delta=0.2, vis_west=68.0, vis_east=78.0),
        ],
    )
    add(
        4, "04-azores-ridge-fair", "Apr — Azores Spring Ridge",
        "Expansive Azores fair-weather ridge spreading mild sunshine, scattered spring cumulus, and 60–85 km visibility from Iberia across France, Britain, and the Alps.",
        "high", ("paris", "normandy", "prague"), 2.2, 0.72, -10.0, 0.08, 70.0, 2500.0,
        ((2100, 3000, 0.18, False),),
        [
            high_ridge("biscay-france-ridge", 47.6, -0.5, "normandy", 260, 660, weight=1.5, temp_delta=2.8, wind_scale=0.58, wind_dir=250, vis=76.0, low_cov=0.14),
            high_ridge("uk-mild-spring", 52.0, -1.2, "london", 200, 520, temp_delta=2.4, wind_scale=0.70, wind_dir=255, vis=64.0, low_cov=0.20),
            high_ridge("central-europe-fair", 50.6, 13.0, "prague", 250, 620, temp_delta=2.2, wind_scale=0.62, wind_dir=265, vis=72.0, low_cov=0.16),
            high_ridge("alps-clear-spring", 46.8, 10.6, "innsbruck", 170, 440, temp_delta=2.0, wind_scale=0.55, wind_dir=240, vis=84.0, low_cov=0.14),
            high_ridge("iberia-warm-ridge", 40.2, -4.0, "madrid", 250, 620, temp_delta=2.6, wind_scale=0.65, wind_dir=220, vis=78.0, low_cov=0.10),
            high_ridge("italy-adriatic-fair", 42.0, 13.0, "rome", 220, 540, temp_delta=2.0, wind_scale=0.65, wind_dir=245, vis=72.0, low_cov=0.14),
            high_ridge("warsaw-breezy-fair", 52.4, 21.2, "warsaw", 220, 560, temp_delta=1.2, wind_scale=0.78, wind_dir=285, vis=62.0, low_cov=0.24),
            rain_band("norway-far-north-front", 60.8, 5.6, "bergen", 160, 440, wind_add=3.0, wind_dir=235, vis=10.0, precip_int=0.50),
            overcast_deck("oslo-passing-clouds", 59.8, 11.2, "oslo", 160, 420, wind_dir=240, vis=26.0, low_cov=0.52),
            high_ridge("gibraltar-clear", 36.2, -5.4, "gibraltar", 170, 440, temp_delta=1.8, wind_scale=0.75, wind_dir=260, vis=68.0, low_cov=0.12),
            high_ridge("tunis-med-sun", 36.8, 10.2, "tunis", 200, 520, temp_delta=1.8, wind_scale=0.75, wind_dir=290, vis=74.0, low_cov=0.10),
            high_ridge("athens-aegean-clear", 38.0, 23.8, "athens", 210, 540, temp_delta=1.5, wind_scale=0.80, wind_dir=350, vis=78.0, low_cov=0.10),
            high_ridge("benghazi-clear-warm", 32.2, 20.2, "benghazi", 240, 600, temp_delta=2.0, wind_scale=0.75, wind_dir=340, vis=80.0, low_cov=0.06),
            fog_bank("seine-dawn-haze", 48.9, 2.2, "paris", 70, 190, weight=1.2, temp_delta=0.5, vis=4.5, fog_top=350, low_cov=0.35),
        ],
    )
    add(
        4, "04-scirocco-med-front", "Apr — Scirocco & Central Front",
        "Warm dusty southerly Scirocco surging from North Africa into Italy ahead of a long wet spring cold front draped from Brittany through Bohemia to Poland.",
        "regional", ("paris", "prague", "berlin"), 1.2, 1.02, -25.0, 0.22, 26.0, 2200.0,
        ((1700, 3000, 0.48, False), (6200, 8200, 0.44, False)),
        [
            SynopticFeature("libya-tunis-scirocco", 34.4, 14.5, 240, 620, 1.6, "tunis", temp_delta_c=5.5, wind_scale=1.3, wind_add_ms=5.8, wind_dir_override=160, turbulence=0.48, visibility_km=6.5, fog_top_msl_m=2400, high_cloud=(7800, 9600, 0.35, False), use_p90_wind=True),
            SynopticFeature("rome-sicily-scirocco-haze", 40.6, 13.4, 190, 500, 1.5, "rome", temp_delta_c=4.5, wind_scale=1.2, wind_add_ms=4.5, wind_dir_override=165, turbulence=0.40, visibility_km=9.0, fog_top_msl_m=2200, mid_cloud=(3400, 5800, 0.65, False), use_p90_wind=True),
            rain_band("brest-normandy-front", 48.6, -2.6, "brest", 160, 440, temp_delta=-1.2, wind_add=3.5, wind_dir=235, vis=6.5, precip_int=0.68, thunder=0.22),
            storm_core("rhine-bohemia-front-core", 50.2, 11.8, "prague", 170, 460, weight=1.65, temp_delta=0.5, wind_add=4.0, wind_dir=220, vis=4.8, precip_int=0.82, thunder=0.60),
            rain_band("warsaw-frontal-rain", 52.2, 20.6, "warsaw", 190, 500, temp_delta=1.0, wind_add=3.2, wind_dir=205, vis=7.0, precip_int=0.64, thunder=0.35),
            rain_band("alps-foehn-to-rain", 46.8, 10.6, "innsbruck", 140, 360, temp_delta=2.0, wind_add=3.5, wind_dir=180, vis=7.5, precip_int=0.58, thunder=0.28),
            overcast_deck("paris-frontal-overcast", 48.8, 2.8, "paris", 160, 420, wind_dir=230, vis=9.0, low_cov=0.84, precip_kind="rain", precip_int=0.48),
            overcast_deck("london-cool-north-sector", 52.0, -0.6, "london", 170, 450, temp_delta=-1.8, wind_dir=315, vis=20.0, low_cov=0.62),
            overcast_deck("berlin-cool-backside", 52.8, 13.4, "berlin", 160, 420, temp_delta=-1.0, wind_dir=260, vis=14.0, low_cov=0.76, precip_kind="rain", precip_int=0.35),
            high_ridge("scandinavia-cool-ridge", 60.0, 9.2, "oslo", 230, 580, temp_delta=-1.5, wind_scale=0.70, wind_dir=30, vis=60.0, low_cov=0.22),
            high_ridge("iberia-postfront-clear", 40.0, -4.6, "madrid", 230, 580, temp_delta=-0.5, wind_scale=0.80, wind_dir=295, vis=66.0, low_cov=0.18),
            high_ridge("gibraltar-clear", 36.2, -5.4, "gibraltar", 170, 420, temp_delta=0.4, wind_scale=0.85, wind_dir=285, vis=64.0, low_cov=0.14),
            high_ridge("aegean-warm-haze", 37.8, 24.0, "athens", 210, 540, temp_delta=3.2, wind_scale=0.95, wind_dir=175, vis=36.0, low_cov=0.18),
            high_ridge("benghazi-hot-dust", 32.1, 20.6, "benghazi", 220, 540, temp_delta=5.0, wind_scale=1.15, wind_dir=160, vis=11.0, low_cov=0.08),
        ],
    )

    # ==================== MAY (05) ====================
    add(
        5, "05-channel-warm-front", "May — Channel Warm Front",
        "Slow-moving spring warm front blanketing Brittany, Normandy, and southern England in multi-deck rain and low ceilings while warm sunshine holds over Italy and Eastern Europe.",
        "cyclonic", ("paris", "berlin", "prague"), 1.0, 0.92, -10.0, 0.16, 36.0, 2300.0,
        ((2000, 3200, 0.36, False), (6800, 8600, 0.38, False)),
        [
            rain_band("channel-warm-front-band", 50.0, -1.4, "normandy", 170, 480, weight=1.6, temp_delta=-0.8, wind_add=3.8, wind_dir=235, vis=5.0, low_base=450, low_cov=0.94, precip_int=0.76, thunder=0.20),
            rain_band("brest-atlantic-rain", 48.2, -4.8, "brest", 170, 460, weight=1.5, temp_delta=-0.5, wind_add=4.2, wind_dir=242, vis=5.4, low_base=420, low_cov=0.94, precip_int=0.78, thunder=0.22),
            rain_band("london-southern-uk-rain", 51.8, -0.4, "london", 160, 430, temp_delta=-1.2, wind_add=3.2, wind_dir=220, vis=6.2, low_base=520, low_cov=0.92, precip_int=0.68, thunder=0.16),
            overcast_deck("paris-benelux-shield", 49.0, 3.8, "paris", 170, 440, wind_dir=225, vis=10.0, low_base=650, low_cov=0.86, precip_kind="rain", precip_int=0.42),
            overcast_deck("north-sea-front-edge", 54.4, 3.6, "london", 180, 480, wind_dir=205, vis=11.0, low_cov=0.82, precip_kind="rain", precip_int=0.38),
            overcast_deck("bergen-coastal-showers", 60.2, 5.6, "bergen", 170, 440, wind_dir=210, vis=12.0, low_cov=0.80, precip_kind="rain", precip_int=0.44),
            high_ridge("berlin-warsaw-warm-ridge", 52.2, 18.2, "warsaw", 250, 640, temp_delta=2.4, wind_scale=0.68, wind_dir=155, vis=66.0, low_cov=0.18),
            high_ridge("prague-alps-fair", 48.2, 12.6, "prague", 210, 520, temp_delta=2.0, wind_scale=0.65, wind_dir=170, vis=64.0, low_cov=0.22),
            high_ridge("oslo-bright-spring", 59.8, 11.4, "oslo", 180, 460, temp_delta=1.2, wind_scale=0.70, wind_dir=165, vis=58.0, low_cov=0.26),
            *med_clear_anchors(temp_delta=1.5, vis_west=70.0, vis_east=82.0),
        ],
    )
    add(
        5, "05-central-europe-convection", "May — Central European Thunderheads",
        "Humid warm continental air sparking towering afternoon cumulonimbus and heavy thunderstorms from Bavaria and Prague to Warsaw while the Atlantic stays bright and breezy.",
        "regional", ("berlin", "prague", "warsaw"), 2.8, 0.85, -15.0, 0.24, 34.0, 2600.0,
        ((1800, 3200, 0.42, False), (7000, 9200, 0.35, False)),
        [
            convective_cluster("bohemia-bavaria-supercells", 49.8, 13.6, "prague", 150, 420, weight=1.8, temp_delta=3.2, wind_add=4.5, wind_dir=215, vis=4.6, precip_int=0.88, thunder=0.86),
            convective_cluster("alpine-foothills-storms", 47.2, 11.2, "innsbruck", 130, 360, weight=1.75, temp_delta=2.5, wind_add=4.0, wind_dir=230, vis=4.4, precip_int=0.90, thunder=0.88),
            convective_cluster("warsaw-vistula-thunder", 52.0, 20.6, "warsaw", 160, 440, weight=1.7, temp_delta=3.4, wind_add=4.2, wind_dir=205, vis=5.0, precip_int=0.82, thunder=0.80),
            rain_band("berlin-elbe-showers", 52.6, 13.2, "berlin", 150, 400, temp_delta=2.4, wind_add=3.0, wind_dir=225, vis=7.5, precip_int=0.64, thunder=0.55),
            rain_band("rhine-convective-line", 50.2, 7.8, "paris", 140, 380, temp_delta=2.2, wind_add=2.8, wind_dir=240, vis=8.5, precip_int=0.58, thunder=0.52),
            high_ridge("uk-channel-postfront-fair", 50.6, -1.6, "normandy", 210, 540, temp_delta=0.2, wind_scale=0.85, wind_dir=275, vis=64.0, low_cov=0.22),
            high_ridge("brest-paris-bright", 48.4, 0.8, "paris", 190, 480, temp_delta=0.8, wind_scale=0.75, wind_dir=265, vis=66.0, low_cov=0.20),
            high_ridge("scandinavia-cool-clear", 60.0, 8.8, "oslo", 230, 580, temp_delta=-0.5, wind_scale=0.75, wind_dir=290, vis=68.0, low_cov=0.18),
            overcast_deck("north-italy-anvils", 44.6, 11.2, "rome", 140, 360, temp_delta=2.0, wind_dir=195, vis=16.0, low_cov=0.58, precip_kind="rain", precip_int=0.40),
            *med_clear_anchors(temp_delta=1.8, vis_west=68.0, vis_east=80.0),
        ],
    )
    add(
        5, "05-nordic-high-mistral", "May — Baltic High & Rhône Mistral",
        "Strong Scandinavian anticyclone keeping Northern and Central Europe crystal clear while channeling fierce dry NW Mistral gales down the Rhône into the western Mediterranean.",
        "high", ("berlin", "oslo", "warsaw"), 1.0, 0.78, 30.0, 0.12, 72.0, 2600.0,
        ((2400, 3300, 0.14, False),),
        [
            high_ridge("scandinavia-baltic-high", 59.6, 11.6, "oslo", 290, 740, weight=1.6, temp_delta=2.5, wind_scale=0.52, wind_dir=55, vis=82.0, low_cov=0.08),
            high_ridge("bergen-fjord-sun", 60.4, 5.4, "bergen", 200, 500, temp_delta=2.8, wind_scale=0.60, wind_dir=70, vis=76.0, low_cov=0.10),
            high_ridge("berlin-poland-blue", 52.4, 16.8, "berlin", 260, 660, temp_delta=1.5, wind_scale=0.65, wind_dir=50, vis=78.0, low_cov=0.10),
            high_ridge("uk-channel-crisp", 50.8, -1.2, "london", 220, 560, temp_delta=1.2, wind_scale=0.78, wind_dir=65, vis=68.0, low_cov=0.16),
            high_ridge("paris-prague-fair", 49.4, 6.8, "paris", 220, 560, temp_delta=1.4, wind_scale=0.70, wind_dir=45, vis=72.0, low_cov=0.14),
            SynopticFeature("rhone-gulf-lion-mistral", 43.4, 4.8, 150, 400, 1.75, "paris", temp_delta_c=0.5, wind_scale=1.35, wind_add_ms=8.0, wind_dir_override=335, turbulence=0.64, visibility_km=72.0, fog_top_msl_m=2600, high_cloud=(8000, 9400, 0.10, False), use_p90_wind=True),
            rain_band("tyrrhenian-sicily-trough", 39.8, 13.8, "rome", 160, 440, temp_delta=-1.0, wind_add=3.8, wind_dir=315, vis=7.0, precip_int=0.62, thunder=0.40),
            rain_band("aegean-showers", 38.2, 23.4, "athens", 160, 420, temp_delta=-0.5, wind_add=3.0, wind_dir=350, vis=9.0, precip_int=0.48, thunder=0.28),
            high_ridge("alps-clear-ridge", 46.8, 10.6, "innsbruck", 160, 400, temp_delta=1.2, wind_scale=0.65, wind_dir=35, vis=84.0, low_cov=0.12),
            high_ridge("iberia-sunny", 40.0, -4.2, "madrid", 240, 600, temp_delta=1.8, wind_scale=0.70, wind_dir=30, vis=78.0, low_cov=0.08),
            high_ridge("gibraltar-east-breeze", 36.2, -5.4, "gibraltar", 160, 420, temp_delta=1.0, wind_scale=1.0, wind_dir=90, vis=60.0, low_cov=0.16),
            high_ridge("tunis-breezy-clear", 36.8, 10.2, "tunis", 180, 460, temp_delta=0.5, wind_scale=1.1, wind_dir=325, vis=58.0, low_cov=0.18),
            high_ridge("benghazi-clear-dry", 32.2, 20.2, "benghazi", 240, 600, temp_delta=1.5, wind_scale=0.85, wind_dir=345, vis=78.0, low_cov=0.06),
            high_ridge("brest-atlantic-sun", 48.2, -4.6, "brest", 160, 420, temp_delta=1.5, wind_scale=0.75, wind_dir=70, vis=64.0, low_cov=0.18),
        ],
    )

    # ==================== JUNE (06) ====================
    add(
        6, "06-normandy-overlord-front", "Jun — Channel Overlord Front",
        "Classic June 1944 Atlantic frontal trough bringing low broken ceilings, rain squalls, and gusty WNW winds across the Channel and Normandy while Central Europe and the Med shine.",
        "cyclonic", ("paris", "berlin", "prague"), 0.5, 0.96, 0.0, 0.18, 42.0, 2400.0,
        ((2100, 3300, 0.34, False), (6800, 8500, 0.32, False)),
        [
            storm_core("normandy-overlord-squall", 49.5, -0.5, "normandy", 120, 360, weight=1.8, temp_delta=-2.2, wind_add=5.2, wind_dir=285, turb=0.68, vis=4.2, low_base=480, low_cov=0.95, precip_int=0.84, thunder=0.45),
            rain_band("english-channel-trough", 50.4, -1.6, "london", 180, 500, weight=1.5, temp_delta=-1.8, wind_add=4.2, wind_dir=275, vis=5.8, low_base=580, low_cov=0.90, precip_int=0.74, thunder=0.30),
            rain_band("brest-atlantic-front", 48.2, -4.8, "brest", 160, 440, temp_delta=-1.5, wind_add=4.0, wind_dir=280, vis=6.5, precip_int=0.68, thunder=0.22),
            rain_band("north-sea-front-wave", 54.0, 3.0, "london", 190, 520, temp_delta=-1.6, wind_add=3.8, wind_dir=260, vis=7.0, precip_int=0.62, thunder=0.20),
            overcast_deck("paris-rhine-broken-deck", 49.0, 4.6, "paris", 170, 450, temp_delta=-0.5, wind_dir=265, vis=15.0, low_base=950, low_cov=0.74, precip_kind="rain", precip_int=0.32),
            rain_band("bergen-nordic-front", 60.2, 5.8, "bergen", 180, 480, temp_delta=-1.2, wind_add=3.5, wind_dir=230, vis=8.0, precip_int=0.60),
            high_ridge("berlin-warsaw-warm-fair", 52.3, 18.0, "warsaw", 250, 640, temp_delta=2.0, wind_scale=0.72, wind_dir=205, vis=68.0, low_cov=0.18),
            high_ridge("prague-alps-fair-cu", 47.8, 12.2, "innsbruck", 200, 500, temp_delta=1.8, wind_scale=0.65, wind_dir=210, vis=66.0, low_cov=0.22),
            high_ridge("oslo-summer-mild", 59.8, 11.4, "oslo", 170, 440, temp_delta=0.5, wind_scale=0.75, wind_dir=215, vis=52.0, low_cov=0.32),
            *med_clear_anchors(temp_delta=1.5, vis_west=74.0, vis_east=86.0),
        ],
    )
    add(
        6, "06-azores-summer-fair", "Jun — Continental Summer High",
        "Expansive Azores ridge delivering warm high-visibility skies (70–95 km), scattered fair-weather cumulus, and gentle breezes from Normandy to Poland and the Mediterranean.",
        "high", ("paris", "berlin", "prague"), 2.4, 0.68, -10.0, 0.08, 76.0, 2800.0,
        ((2300, 3200, 0.16, False),),
        [
            high_ridge("france-channel-summer-high", 49.0, 0.5, "normandy", 260, 680, weight=1.4, temp_delta=2.6, wind_scale=0.60, wind_dir=250, vis=78.0, low_cov=0.14),
            high_ridge("uk-warm-clear", 52.2, -1.0, "london", 210, 540, temp_delta=2.4, wind_scale=0.68, wind_dir=245, vis=68.0, low_cov=0.18),
            high_ridge("central-europe-blue", 51.0, 13.8, "berlin", 270, 680, temp_delta=2.6, wind_scale=0.60, wind_dir=255, vis=76.0, low_cov=0.14),
            high_ridge("warsaw-warm-sun", 52.4, 21.4, "warsaw", 250, 620, temp_delta=2.2, wind_scale=0.65, wind_dir=260, vis=74.0, low_cov=0.14),
            high_ridge("alps-summer-visibility", 46.8, 10.6, "innsbruck", 180, 450, temp_delta=2.2, wind_scale=0.55, wind_dir=225, vis=88.0, low_cov=0.16),
            high_ridge("scandinavia-midsummer", 60.0, 9.5, "oslo", 250, 620, temp_delta=2.0, wind_scale=0.68, wind_dir=230, vis=76.0, low_cov=0.18),
            overcast_deck("bergen-atlantic-fringe", 60.6, 4.8, "bergen", 150, 380, temp_delta=0.8, wind_dir=220, vis=26.0, low_cov=0.52),
            high_ridge("brest-sea-breeze", 48.2, -4.6, "brest", 170, 440, temp_delta=1.8, wind_scale=0.75, wind_dir=260, vis=64.0, low_cov=0.18),
            high_ridge("iberia-hot-clear", 40.2, -4.0, "madrid", 250, 620, temp_delta=2.8, wind_scale=0.65, wind_dir=240, vis=82.0, low_cov=0.06),
            high_ridge("italy-summer-sun", 41.8, 12.6, "rome", 230, 560, temp_delta=2.2, wind_scale=0.65, wind_dir=250, vis=78.0, low_cov=0.10),
            high_ridge("tunis-med-clear", 36.8, 10.2, "tunis", 210, 540, temp_delta=2.0, wind_scale=0.75, wind_dir=315, vis=82.0, low_cov=0.06),
            high_ridge("athens-aegean-clear", 38.0, 23.8, "athens", 220, 560, temp_delta=1.8, wind_scale=0.85, wind_dir=15, vis=84.0, low_cov=0.06),
            high_ridge("benghazi-clear-desert", 32.2, 20.2, "benghazi", 260, 640, temp_delta=2.0, wind_scale=0.75, wind_dir=350, vis=86.0, low_cov=0.04),
            high_ridge("gibraltar-strait-clear", 36.2, -5.4, "gibraltar", 170, 440, temp_delta=1.5, wind_scale=0.85, wind_dir=265, vis=72.0, low_cov=0.10),
        ],
    )
    add(
        6, "06-alpine-summer-storms", "Jun — Alpine & Danube Supercells",
        "Intense pre-frontal heat over Central Europe igniting severe Alpine, Bavarian, and Bohemian thunderstorm clusters while cooler Atlantic air clears Britain and France.",
        "regional", ("paris", "berlin", "prague"), 2.0, 0.90, -10.0, 0.24, 38.0, 2700.0,
        ((2000, 3400, 0.34, False),),
        [
            convective_cluster("alps-innsbruck-supercell", 47.1, 11.2, "innsbruck", 140, 380, weight=1.85, temp_delta=3.2, wind_add=5.2, wind_dir=240, vis=4.0, precip_int=0.92, thunder=0.92),
            convective_cluster("prague-danube-thunder", 49.6, 14.8, "prague", 150, 420, weight=1.8, temp_delta=3.6, wind_add=4.8, wind_dir=225, vis=4.5, precip_int=0.88, thunder=0.88),
            convective_cluster("po-veneto-hailstorms", 45.4, 11.4, "rome", 120, 340, weight=1.7, temp_delta=3.0, wind_add=4.5, wind_dir=215, vis=4.8, precip_int=0.84, thunder=0.82),
            rain_band("warsaw-prefront-storms", 52.2, 20.8, "warsaw", 170, 460, temp_delta=3.4, wind_add=3.5, wind_dir=200, vis=6.5, precip_int=0.70, thunder=0.68),
            rain_band("berlin-storm-outflow", 52.6, 13.4, "berlin", 150, 400, temp_delta=2.4, wind_add=3.2, wind_dir=245, vis=7.5, precip_int=0.62, thunder=0.58),
            high_ridge("uk-normandy-fresh-clear", 50.4, -1.4, "normandy", 220, 560, temp_delta=-0.6, wind_scale=0.85, wind_dir=285, vis=68.0, low_cov=0.20),
            high_ridge("paris-brest-clearing", 48.5, 1.0, "paris", 190, 480, temp_delta=0.2, wind_scale=0.80, wind_dir=275, vis=64.0, low_cov=0.22),
            high_ridge("bergen-oslo-cool-clear", 60.0, 8.6, "oslo", 230, 580, temp_delta=-0.4, wind_scale=0.75, wind_dir=295, vis=70.0, low_cov=0.18),
            *med_clear_anchors(temp_delta=2.4, vis_west=70.0, vis_east=82.0),
        ],
    )

    # ==================== JULY (07) ====================
    add(
        7, "07-heatwave-continental-dome", "Jul — Continental Heat Dome",
        "Scorching high-pressure heat dome spanning Iberia, France, Central Europe, and North Africa with warm summer haze, high cloud bases, and isolated late-day Alpine heat storms.",
        "high", ("paris", "berlin", "prague"), 4.5, 0.65, -20.0, 0.14, 52.0, 3200.0,
        ((2800, 3800, 0.12, False),),
        [
            high_ridge("iberia-scorching-dome", 40.2, -4.0, "madrid", 270, 680, weight=1.5, temp_delta=5.2, wind_scale=0.60, wind_dir=205, vis=58.0, low_cov=0.04, high_cov=0.08),
            high_ridge("france-paris-heatwave", 48.2, 2.2, "paris", 240, 600, weight=1.45, temp_delta=5.5, wind_scale=0.58, wind_dir=185, vis=48.0, low_cov=0.10, high_cov=0.14),
            high_ridge("germany-bohemia-heat", 50.8, 13.6, "berlin", 250, 620, weight=1.4, temp_delta=5.0, wind_scale=0.60, wind_dir=175, vis=50.0, low_cov=0.12, high_cov=0.16),
            high_ridge("poland-hot-ridge", 52.3, 21.2, "warsaw", 240, 600, temp_delta=4.4, wind_scale=0.62, wind_dir=165, vis=54.0, low_cov=0.12),
            high_ridge("italy-hot-haze", 41.8, 12.6, "rome", 230, 560, temp_delta=4.2, wind_scale=0.65, wind_dir=235, vis=52.0, low_cov=0.08),
            convective_cluster("alpine-heat-thunderstorm", 46.8, 10.6, "innsbruck", 100, 280, weight=1.8, temp_delta=4.2, wind_add=3.8, wind_dir=220, vis=5.5, precip_int=0.78, thunder=0.84),
            high_ridge("uk-channel-warm-haze", 51.2, -0.8, "london", 200, 520, temp_delta=4.0, wind_scale=0.72, wind_dir=195, vis=44.0, low_cov=0.18),
            high_ridge("scandinavia-warm-sun", 60.0, 10.4, "oslo", 230, 580, temp_delta=3.2, wind_scale=0.70, wind_dir=210, vis=68.0, low_cov=0.16),
            overcast_deck("bergen-atlantic-breeze", 60.6, 4.8, "bergen", 150, 380, temp_delta=1.5, wind_dir=225, vis=24.0, low_cov=0.52),
            high_ridge("brest-atlantic-relief", 48.2, -4.8, "brest", 160, 420, temp_delta=2.5, wind_scale=0.80, wind_dir=245, vis=50.0, low_cov=0.20),
            high_ridge("tunis-desert-heat", 36.6, 10.2, "tunis", 220, 560, temp_delta=4.5, wind_scale=0.80, wind_dir=180, vis=46.0, low_cov=0.04),
            high_ridge("benghazi-saharan-clear", 32.2, 20.2, "benghazi", 260, 640, temp_delta=3.8, wind_scale=0.85, wind_dir=350, vis=62.0, low_cov=0.02),
            high_ridge("athens-hot-meltemi", 38.0, 23.8, "athens", 220, 560, temp_delta=3.2, wind_scale=1.15, wind_dir=20, vis=72.0, low_cov=0.04),
            high_ridge("gibraltar-warm-clear", 36.2, -5.4, "gibraltar", 170, 440, temp_delta=3.0, wind_scale=0.85, wind_dir=260, vis=58.0, low_cov=0.06),
        ],
    )
    add(
        7, "07-cold-front-squall-line", "Jul — Mid-Summer Cold Front",
        "Sharp Atlantic cold front slicing from the North Sea through Paris and the Rhine to the Alps with violent thunderstorm squall lines, heavy rain, and crisp clearing behind.",
        "cyclonic", ("paris", "berlin", "prague"), 0.8, 1.05, 5.0, 0.24, 34.0, 2500.0,
        ((1900, 3200, 0.42, False), (6800, 8800, 0.38, False)),
        [
            convective_cluster("rhine-ruhr-squall-line", 50.8, 7.2, "paris", 140, 390, weight=1.85, temp_delta=-1.2, wind_add=5.8, wind_dir=275, vis=3.8, precip_int=0.92, thunder=0.90),
            convective_cluster("paris-normandy-front-storms", 48.8, 1.8, "normandy", 140, 380, weight=1.75, temp_delta=-1.8, wind_add=5.0, wind_dir=285, vis=4.2, precip_int=0.88, thunder=0.82),
            convective_cluster("north-sea-front-line", 54.4, 5.5, "berlin", 160, 440, weight=1.7, temp_delta=-2.0, wind_add=5.2, wind_dir=270, vis=4.6, precip_int=0.84, thunder=0.72),
            convective_cluster("swiss-alpine-front-cells", 46.8, 9.6, "innsbruck", 130, 350, weight=1.8, temp_delta=-0.8, wind_add=4.8, wind_dir=265, vis=4.0, precip_int=0.90, thunder=0.88),
            rain_band("bergen-oslo-occluded-front", 59.8, 7.2, "bergen", 180, 480, temp_delta=-1.5, wind_add=4.0, wind_dir=230, vis=7.0, precip_int=0.66, thunder=0.28),
            high_ridge("berlin-warsaw-prefront-heat", 52.2, 19.6, "warsaw", 240, 600, temp_delta=4.2, wind_scale=0.80, wind_dir=190, vis=56.0, low_cov=0.20),
            high_ridge("prague-prefront-warm", 50.0, 15.2, "prague", 160, 420, temp_delta=3.5, wind_scale=0.85, wind_dir=205, vis=48.0, low_cov=0.28),
            high_ridge("uk-brest-cool-clearing", 50.8, -3.2, "london", 200, 520, temp_delta=-2.5, wind_scale=0.95, wind_dir=305, vis=68.0, low_cov=0.24),
            *med_clear_anchors(temp_delta=2.4, vis_west=74.0, vis_east=84.0),
        ],
    )
    add(
        7, "07-north-atlantic-cyclonic", "Jul — North Atlantic Summer Low",
        "Unsettled cyclonic westerlies streaming low overcast and frequent rain bands across Britain, Normandy, and Norway while the Mediterranean and North Africa bake in clear air.",
        "regional", ("paris", "berlin", "prague"), -0.8, 1.08, 10.0, 0.22, 34.0, 2300.0,
        ((1600, 2900, 0.48, False),),
        [
            storm_core("north-atlantic-summer-low", 56.4, -3.5, "london", 190, 540, weight=1.65, temp_delta=-2.5, wind_add=5.0, wind_dir=245, vis=4.8, precip_int=0.80, thunder=0.32),
            rain_band("channel-normandy-rain", 49.8, -1.2, "normandy", 160, 450, weight=1.5, temp_delta=-2.0, wind_add=3.8, wind_dir=255, vis=6.0, low_base=620, low_cov=0.88, precip_int=0.72, thunder=0.24),
            rain_band("brest-brittany-showers", 48.2, -4.8, "brest", 160, 420, temp_delta=-1.8, wind_add=4.0, wind_dir=260, vis=6.5, precip_int=0.68, thunder=0.20),
            rain_band("bergen-oslo-rainband", 60.2, 6.8, "bergen", 190, 500, temp_delta=-1.8, wind_add=4.2, wind_dir=220, vis=6.5, precip_int=0.72, thunder=0.18),
            overcast_deck("paris-rhine-grey-summer", 49.4, 4.8, "paris", 170, 440, temp_delta=-1.2, wind_dir=250, vis=14.0, low_cov=0.78, precip_kind="rain", precip_int=0.38),
            overcast_deck("berlin-north-plain-cloud", 52.6, 13.2, "berlin", 180, 460, temp_delta=-1.0, wind_dir=255, vis=18.0, low_cov=0.72, precip_kind="rain", precip_int=0.32),
            high_ridge("alps-prague-partly-fair", 48.2, 13.4, "prague", 190, 480, temp_delta=0.6, wind_scale=0.78, wind_dir=260, vis=58.0, low_cov=0.28),
            high_ridge("warsaw-warm-bright", 52.3, 21.2, "warsaw", 220, 560, temp_delta=1.4, wind_scale=0.75, wind_dir=230, vis=64.0, low_cov=0.22),
            *med_clear_anchors(temp_delta=2.0, vis_west=76.0, vis_east=88.0),
        ],
    )

    # ==================== AUGUST (08) ====================
    add(
        8, "08-mediterranean-meltemi-high", "Aug — Etesian & Azores High",
        "Classic August fair-weather anticyclone over Western and Central Europe paired with strong dry northerly Meltemi winds over Greece/Aegean and blazing clear skies in North Africa.",
        "high", ("paris", "berlin", "prague"), 2.2, 0.72, 10.0, 0.10, 74.0, 2900.0,
        ((2400, 3400, 0.14, False),),
        [
            high_ridge("france-uk-azores-high", 49.4, -0.4, "normandy", 260, 680, weight=1.45, temp_delta=2.4, wind_scale=0.62, wind_dir=270, vis=76.0, low_cov=0.14),
            high_ridge("germany-poland-summer", 51.8, 15.8, "berlin", 270, 680, temp_delta=2.5, wind_scale=0.60, wind_dir=280, vis=74.0, low_cov=0.14),
            high_ridge("alps-prague-sun", 47.6, 12.0, "innsbruck", 190, 480, temp_delta=2.0, wind_scale=0.58, wind_dir=260, vis=84.0, low_cov=0.16),
            high_ridge("iberia-dry-heat", 40.0, -4.2, "madrid", 250, 620, temp_delta=2.8, wind_scale=0.68, wind_dir=250, vis=80.0, low_cov=0.06),
            high_ridge("italy-clear-warm", 41.8, 12.6, "rome", 220, 560, temp_delta=2.4, wind_scale=0.68, wind_dir=285, vis=76.0, low_cov=0.08),
            SynopticFeature("aegean-meltemi-gale", 37.8, 24.4, 190, 500, 1.7, "athens", temp_delta_c=1.0, wind_scale=1.35, wind_add_ms=7.5, wind_dir_override=15, turbulence=0.52, visibility_km=82.0, fog_top_msl_m=2800, high_cloud=(8600, 9800, 0.05, False), use_p90_wind=True),
            high_ridge("benghazi-clear-etesian", 32.4, 20.4, "benghazi", 250, 620, temp_delta=1.8, wind_scale=1.05, wind_dir=355, vis=80.0, low_cov=0.04),
            high_ridge("tunis-med-clear", 36.8, 10.2, "tunis", 210, 520, temp_delta=2.2, wind_scale=0.80, wind_dir=330, vis=78.0, low_cov=0.06),
            high_ridge("scandinavia-mild-fair", 59.8, 10.6, "oslo", 220, 560, temp_delta=1.4, wind_scale=0.72, wind_dir=245, vis=68.0, low_cov=0.20),
            rain_band("bergen-north-atlantic-edge", 60.6, 4.8, "bergen", 150, 390, wind_add=2.8, wind_dir=230, vis=11.0, precip_int=0.48),
            high_ridge("london-warm-breeze", 51.8, -0.6, "london", 180, 460, temp_delta=2.0, wind_scale=0.72, wind_dir=260, vis=64.0, low_cov=0.18),
            high_ridge("brest-atlantic-fair", 48.2, -4.6, "brest", 160, 420, temp_delta=1.5, wind_scale=0.75, wind_dir=275, vis=62.0, low_cov=0.18),
            high_ridge("gibraltar-strait-sun", 36.2, -5.4, "gibraltar", 170, 440, temp_delta=1.6, wind_scale=0.85, wind_dir=265, vis=70.0, low_cov=0.08),
            high_ridge("warsaw-clear-east", 52.4, 21.8, "warsaw", 210, 540, temp_delta=2.2, wind_scale=0.65, wind_dir=285, vis=74.0, low_cov=0.14),
        ],
    )
    add(
        8, "08-rhine-elba-thunderstorms", "Aug — Rhine-Bohemia Storm Complex",
        "Humid tropical-maritime plume feeding a massive thunderstorm complex with frequent lightning and severe turbulence from eastern France across Germany, Prague, and Poland.",
        "regional", ("berlin", "prague", "warsaw"), 2.4, 0.92, -20.0, 0.28, 30.0, 2600.0,
        ((1800, 3300, 0.44, False), (7200, 9600, 0.42, False)),
        [
            convective_cluster("rhine-main-mcs", 50.2, 8.2, "paris", 150, 420, weight=1.85, temp_delta=2.8, wind_add=5.5, wind_dir=225, vis=3.9, precip_int=0.92, thunder=0.92),
            convective_cluster("bohemia-saxony-supercells", 50.4, 14.2, "prague", 150, 420, weight=1.85, temp_delta=3.0, wind_add=5.2, wind_dir=215, vis=4.0, precip_int=0.90, thunder=0.90),
            convective_cluster("berlin-brandenburg-storms", 52.6, 13.4, "berlin", 150, 410, weight=1.75, temp_delta=2.6, wind_add=4.8, wind_dir=220, vis=4.6, precip_int=0.86, thunder=0.84),
            convective_cluster("warsaw-east-squall", 52.2, 20.8, "warsaw", 170, 460, weight=1.7, temp_delta=3.2, wind_add=4.5, wind_dir=200, vis=5.0, precip_int=0.82, thunder=0.80),
            convective_cluster("alps-north-storm-cells", 47.2, 11.0, "innsbruck", 130, 350, weight=1.75, temp_delta=2.2, wind_add=4.6, wind_dir=235, vis=4.2, precip_int=0.88, thunder=0.86),
            rain_band("paris-champagne-trailing", 48.8, 3.2, "paris", 140, 380, temp_delta=1.2, wind_add=3.0, wind_dir=250, vis=7.5, precip_int=0.62, thunder=0.45),
            high_ridge("uk-channel-poststorm-clear", 50.8, -1.8, "london", 210, 540, temp_delta=-0.6, wind_scale=0.85, wind_dir=285, vis=66.0, low_cov=0.22),
            high_ridge("brest-atlantic-fresh", 48.2, -4.8, "brest", 160, 420, temp_delta=-0.8, wind_scale=0.82, wind_dir=290, vis=64.0, low_cov=0.22),
            high_ridge("scandinavia-clear-north", 60.0, 9.6, "oslo", 230, 580, temp_delta=0.6, wind_scale=0.72, wind_dir=265, vis=68.0, low_cov=0.18),
            *med_clear_anchors(temp_delta=2.5, vis_west=72.0, vis_east=84.0),
        ],
    )
    add(
        8, "08-biscay-atlantic-swell", "Aug — Late-Summer Biscay Trough",
        "Deepening Biscay depression pushing brisk SW winds, heavy showers, and low cloud decks across Brittany, Normandy, and England while Eastern Europe stays warm and dry.",
        "cyclonic", ("paris", "berlin", "prague"), 0.8, 1.02, -5.0, 0.20, 38.0, 2400.0,
        ((1800, 3100, 0.40, False),),
        [
            storm_core("biscay-late-summer-low", 47.4, -5.6, "brest", 170, 480, weight=1.75, temp_delta=-1.5, wind_add=5.5, wind_dir=240, vis=4.4, precip_int=0.86, thunder=0.52),
            storm_core("channel-normandy-rain-core", 49.6, -1.2, "normandy", 150, 430, weight=1.65, temp_delta=-1.2, wind_add=4.8, wind_dir=235, vis=4.8, precip_int=0.82, thunder=0.45),
            rain_band("london-uk-frontal-rain", 52.0, -0.8, "london", 170, 460, temp_delta=-1.4, wind_add=4.0, wind_dir=225, vis=6.0, precip_int=0.72, thunder=0.30),
            rain_band("paris-loire-showers", 48.4, 2.4, "paris", 150, 400, temp_delta=-0.4, wind_add=3.2, wind_dir=225, vis=7.5, precip_int=0.62, thunder=0.35),
            rain_band("north-sea-front", 54.6, 3.2, "london", 180, 480, temp_delta=-1.0, wind_add=3.8, wind_dir=215, vis=7.5, precip_int=0.58, thunder=0.22),
            overcast_deck("bergen-norway-rain", 60.2, 5.6, "bergen", 180, 460, wind_dir=205, vis=10.0, low_cov=0.82, precip_kind="rain", precip_int=0.50),
            high_ridge("berlin-warsaw-warm-dry", 52.2, 18.2, "warsaw", 250, 640, temp_delta=2.8, wind_scale=0.68, wind_dir=165, vis=68.0, low_cov=0.16),
            high_ridge("prague-alps-warm-sun", 48.2, 12.8, "prague", 210, 540, temp_delta=2.4, wind_scale=0.65, wind_dir=180, vis=66.0, low_cov=0.18),
            high_ridge("oslo-fair-prefront", 59.8, 11.6, "oslo", 170, 440, temp_delta=1.2, wind_scale=0.72, wind_dir=180, vis=58.0, low_cov=0.24),
            *med_clear_anchors(temp_delta=1.8, vis_west=74.0, vis_east=86.0),
        ],
    )

    # ==================== SEPTEMBER (09) ====================
    add(
        9, "09-equinox-atlantic-depression", "Sep — Equinox Atlantic Depression",
        "First major autumn Atlantic gale sweeping Britain, Normandy, and the North Sea with driving rain and strong SW winds while warm dry air lingers over Italy and Greece.",
        "cyclonic", ("paris", "berlin", "prague"), 0.0, 1.12, 0.0, 0.24, 28.0, 2100.0,
        ((1500, 2800, 0.50, False), (5600, 7600, 0.42, False)),
        [
            storm_core("irish-sea-equinox-low", 53.6, -4.4, "london", 190, 540, weight=1.75, temp_delta=-1.6, wind_add=6.5, wind_dir=245, turb=0.76, vis=3.8, precip_int=0.88, thunder=0.40),
            storm_core("channel-normandy-gale", 49.6, -1.0, "normandy", 160, 460, weight=1.65, temp_delta=-1.2, wind_add=5.4, wind_dir=252, turb=0.68, vis=4.4, precip_int=0.82, thunder=0.32),
            rain_band("brest-biscay-front", 48.0, -4.8, "brest", 160, 450, wind_add=4.8, wind_dir=260, vis=5.5, precip_int=0.74, thunder=0.26),
            rain_band("north-sea-front-rain", 55.2, 3.8, "london", 190, 520, wind_add=5.0, wind_dir=225, vis=6.0, precip_int=0.70, thunder=0.24),
            rain_band("paris-rhine-rainband", 49.4, 4.8, "paris", 160, 440, wind_add=3.0, wind_dir=240, vis=8.0, precip_int=0.58, thunder=0.18),
            rain_band("bergen-oslo-gale-rain", 60.2, 6.6, "bergen", 190, 500, temp_delta=-1.0, wind_add=5.2, wind_dir=210, vis=5.5, precip_int=0.78),
            overcast_deck("berlin-prefront-cloud", 52.6, 13.4, "berlin", 180, 460, wind_dir=230, vis=14.0, low_cov=0.78, precip_kind="rain", precip_int=0.36),
            high_ridge("warsaw-prague-mild-east", 51.4, 18.8, "warsaw", 220, 580, temp_delta=1.8, wind_scale=0.75, wind_dir=200, vis=58.0, low_cov=0.26),
            high_ridge("alps-south-foehn-fair", 46.6, 10.8, "innsbruck", 160, 420, temp_delta=2.0, wind_scale=0.75, wind_dir=195, vis=64.0, low_cov=0.24),
            *med_clear_anchors(temp_delta=1.6, vis_west=72.0, vis_east=82.0),
        ],
    )
    add(
        9, "09-indian-summer-morning-mist", "Sep — Indian Summer & Valley Fog",
        "Calm golden autumn anticyclone over Central Europe with dense early-morning radiation fog in the Rhine, Seine, and Po valleys lifting into brilliant high-visibility skies.",
        "high", ("paris", "berlin", "prague"), 2.0, 0.58, -15.0, 0.06, 68.0, 2200.0,
        ((2600, 3400, 0.12, False),),
        [
            high_ridge("central-europe-indian-summer", 50.8, 12.4, "prague", 280, 720, weight=1.45, temp_delta=2.8, wind_scale=0.48, wind_dir=135, vis=76.0, low_cov=0.08),
            high_ridge("france-normandy-golden", 49.0, 0.2, "normandy", 220, 560, temp_delta=2.4, wind_scale=0.55, wind_dir=145, vis=66.0, low_cov=0.14),
            high_ridge("poland-clear-autumn", 52.4, 21.2, "warsaw", 250, 620, temp_delta=2.2, wind_scale=0.52, wind_dir=125, vis=74.0, low_cov=0.10),
            high_ridge("uk-mild-clear", 52.0, -1.2, "london", 190, 480, temp_delta=2.0, wind_scale=0.65, wind_dir=165, vis=58.0, low_cov=0.18),
            fog_bank("rhine-valley-radiation-fog", 50.5, 7.2, "paris", 95, 240, weight=1.75, temp_delta=-1.2, vis=1.3, fog_top=380, low_cov=0.76),
            fog_bank("seine-channel-morning-mist", 49.1, 1.4, "paris", 90, 230, weight=1.65, temp_delta=-0.8, vis=1.7, fog_top=360, low_cov=0.68),
            fog_bank("po-valley-dense-fog", 45.1, 10.6, "innsbruck", 110, 270, weight=1.75, temp_delta=-1.0, vis=1.2, fog_top=420, low_cov=0.80),
            high_ridge("alps-crystal-peaks", 46.9, 10.4, "innsbruck", 140, 340, temp_delta=2.6, wind_scale=0.45, wind_dir=160, vis=88.0, low_cov=0.06),
            overcast_deck("bergen-atlantic-mist", 60.4, 5.2, "bergen", 160, 420, wind_dir=215, vis=14.0, low_cov=0.72, precip_kind="rain", precip_int=0.32),
            high_ridge("oslo-crisp-autumn", 59.8, 11.4, "oslo", 180, 460, temp_delta=1.4, wind_scale=0.58, wind_dir=185, vis=68.0, low_cov=0.16),
            *med_clear_anchors(temp_delta=2.0, vis_west=74.0, vis_east=84.0),
        ],
    )
    add(
        9, "09-western-med-medicane-trough", "Sep — Western Med Storm Trough",
        "Warm September Mediterranean fueling intense coastal thunderstorms and torrential rain across Rome, Tunis, and southern France while cool dry northerlies clear Northern Europe.",
        "regional", ("paris", "berlin", "warsaw"), -0.6, 0.85, 35.0, 0.14, 52.0, 2200.0,
        ((2200, 3300, 0.28, False),),
        [
            convective_cluster("tyrrhenian-medicane-core", 40.4, 11.6, "rome", 160, 440, weight=1.9, temp_delta=0.5, wind_add=6.5, wind_dir=155, vis=3.6, precip_int=0.94, thunder=0.92),
            convective_cluster("tunis-sicily-squalls", 37.0, 11.2, "tunis", 160, 430, weight=1.8, temp_delta=0.2, wind_add=5.5, wind_dir=280, vis=4.2, precip_int=0.88, thunder=0.86),
            rain_band("provence-liguria-deluge", 43.8, 6.8, "rome", 150, 400, temp_delta=-0.6, wind_add=4.5, wind_dir=95, vis=5.0, precip_int=0.82, thunder=0.68),
            rain_band("alps-south-rain-shield", 46.4, 10.6, "innsbruck", 140, 360, temp_delta=-1.2, wind_add=3.5, wind_dir=135, vis=6.0, precip_int=0.72, thunder=0.35),
            rain_band("east-iberia-coastal-storms", 39.8, -0.8, "madrid", 140, 380, temp_delta=-1.0, wind_add=3.5, wind_dir=45, vis=7.0, precip_int=0.64, thunder=0.45),
            high_ridge("uk-channel-cool-clear", 50.8, -1.2, "london", 220, 560, temp_delta=-1.0, wind_scale=0.78, wind_dir=25, vis=66.0, low_cov=0.18),
            high_ridge("paris-normandy-dry", 48.8, 1.4, "paris", 190, 480, temp_delta=-0.6, wind_scale=0.75, wind_dir=35, vis=62.0, low_cov=0.20),
            high_ridge("berlin-warsaw-crisp-high", 52.4, 16.8, "berlin", 260, 660, temp_delta=-1.2, wind_scale=0.65, wind_dir=40, vis=72.0, low_cov=0.14),
            high_ridge("scandinavia-autumn-clear", 60.0, 9.6, "oslo", 240, 600, temp_delta=-1.5, wind_scale=0.65, wind_dir=20, vis=74.0, low_cov=0.14),
            high_ridge("prague-clear-north", 50.0, 14.6, "prague", 170, 440, temp_delta=-0.8, wind_scale=0.70, wind_dir=45, vis=60.0, low_cov=0.22),
            high_ridge("gibraltar-clear", 36.2, -5.6, "gibraltar", 170, 440, temp_delta=0.2, wind_scale=0.80, wind_dir=320, vis=68.0, low_cov=0.12),
            high_ridge("athens-warm-southerly", 38.0, 23.8, "athens", 210, 540, temp_delta=2.0, wind_scale=0.90, wind_dir=185, vis=62.0, low_cov=0.18),
            high_ridge("benghazi-warm-clear", 32.2, 20.4, "benghazi", 240, 600, temp_delta=2.2, wind_scale=0.85, wind_dir=165, vis=68.0, low_cov=0.08),
            high_ridge("brest-atlantic-crisp", 48.4, -4.8, "brest", 160, 400, temp_delta=-0.6, wind_scale=0.80, wind_dir=35, vis=62.0, low_cov=0.20),
        ],
    )

    # ==================== OCTOBER (10) ====================
    add(
        10, "10-north-sea-autumn-gale", "Oct — North Sea Autumn Gale",
        "Deep North Sea autumn storm bringing fierce westerly gales, heavy rain squalls, and embedded thunder across Britain, Low Countries, and northern Germany with clear skies in North Africa.",
        "cyclonic", ("paris", "berlin", "prague"), -0.4, 1.18, 5.0, 0.28, 24.0, 1900.0,
        ((1300, 2600, 0.56, False), (5200, 7400, 0.45, False)),
        [
            storm_core("north-sea-deep-low", 55.6, 3.6, "london", 200, 560, weight=1.8, temp_delta=-1.8, wind_add=7.2, wind_dir=260, turb=0.80, vis=3.6, precip_int=0.90, thunder=0.55),
            storm_core("dover-low-countries-gale", 51.4, 2.4, "london", 160, 460, weight=1.7, temp_delta=-1.4, wind_add=6.0, wind_dir=270, turb=0.72, vis=4.2, precip_int=0.84, thunder=0.42),
            rain_band("normandy-brest-squalls", 49.0, -2.4, "normandy", 170, 470, temp_delta=-1.2, wind_add=4.8, wind_dir=275, vis=5.5, precip_int=0.74, thunder=0.28),
            rain_band("north-germany-gale-front", 52.8, 12.6, "berlin", 180, 480, temp_delta=-1.0, wind_add=5.0, wind_dir=250, vis=6.0, precip_int=0.72, thunder=0.30),
            rain_band("bergen-oslo-storm-wrap", 60.0, 7.6, "bergen", 200, 520, temp_delta=-2.0, wind_add=5.8, wind_dir=145, vis=4.8, precip_kind="auto", precip_int=0.80, thunder=0.22),
            overcast_deck("paris-prague-gusty-front", 49.4, 8.8, "prague", 190, 480, wind_dir=255, vis=11.0, low_cov=0.82, precip_kind="rain", precip_int=0.48),
            snow_cell("alps-high-october-snow", 46.8, 10.6, "innsbruck", 140, 360, temp_delta=-2.5, wind_add=3.5, wind_dir=285, vis=3.2, precip_int=0.72),
            overcast_deck("warsaw-blustery-prefront", 52.3, 21.0, "warsaw", 210, 540, temp_delta=0.6, wind_dir=215, vis=18.0, low_cov=0.72, precip_kind="rain", precip_int=0.32),
            *med_clear_anchors(temp_delta=1.2, vis_west=68.0, vis_east=80.0),
        ],
    )
    add(
        10, "10-central-inversion-fog", "Oct — Autumn Inversion & Fog",
        "Stagnant continental high trapping widespread low stratus and dense valley fog across Paris, the Rhine, Prague, and the Po Valley while Alpine summits gleam above the inversion.",
        "high", ("paris", "berlin", "prague"), -0.8, 0.52, 30.0, 0.05, 18.0, 950.0,
        ((420, 1100, 0.62, False),),
        [
            fog_bank("rhine-ruhr-dense-fog", 50.8, 7.2, "paris", 120, 300, weight=1.8, temp_delta=-1.8, vis=1.1, fog_top=460, low_cov=0.92),
            fog_bank("paris-seine-fog", 48.9, 2.2, "paris", 110, 280, weight=1.7, temp_delta=-1.5, vis=1.4, fog_top=420, low_cov=0.88),
            fog_bank("bohemia-danube-fog", 49.8, 14.6, "prague", 120, 300, weight=1.75, temp_delta=-2.0, vis=1.2, fog_top=520, low_cov=0.92),
            fog_bank("po-valley-autumn-fog", 45.1, 10.6, "innsbruck", 120, 300, weight=1.8, temp_delta=-1.4, vis=1.0, fog_top=480, low_cov=0.94),
            fog_bank("london-thames-mist", 51.5, -0.2, "london", 100, 260, weight=1.6, temp_delta=-1.0, vis=1.8, fog_top=400, low_cov=0.84),
            overcast_deck("berlin-poland-stratus", 52.4, 16.8, "berlin", 240, 600, temp_delta=-1.4, wind_scale=0.55, wind_dir=110, vis=6.0, low_base=360, low_cov=0.90),
            high_ridge("alps-above-inversion-sun", 46.8, 10.2, "innsbruck", 130, 320, weight=1.5, temp_delta=2.4, wind_scale=0.45, wind_dir=160, vis=88.0, low_cov=0.04),
            overcast_deck("normandy-channel-haze", 49.6, -1.2, "normandy", 150, 380, wind_scale=0.60, wind_dir=140, vis=5.5, low_base=380, low_cov=0.78),
            rain_band("bergen-atlantic-drizzle", 60.4, 5.4, "bergen", 170, 440, wind_add=2.5, wind_dir=215, vis=8.5, precip_int=0.52),
            high_ridge("oslo-crisp-inversion", 59.8, 11.4, "oslo", 180, 460, temp_delta=-1.0, wind_scale=0.55, wind_dir=170, vis=48.0, low_cov=0.30),
            *med_clear_anchors(temp_delta=1.5, vis_west=66.0, vis_east=78.0),
        ],
    )
    add(
        10, "10-biscay-alpine-front", "Oct — Atlantic-to-Alps Cold Front",
        "Sweeping October cold front pouring steady rain across France and Germany and dumping early autumn snow across the high Alps while the Aegean remains warm and breezy.",
        "regional", ("paris", "berlin", "prague"), -0.5, 1.02, -5.0, 0.22, 28.0, 2100.0,
        ((1500, 2900, 0.52, False),),
        [
            rain_band("biscay-france-rainband", 47.6, -2.2, "brest", 180, 480, weight=1.55, temp_delta=-1.2, wind_add=4.0, wind_dir=250, vis=5.5, precip_int=0.76, thunder=0.28),
            storm_core("rhine-swabia-front-core", 49.4, 8.6, "paris", 160, 440, weight=1.7, temp_delta=-1.0, wind_add=4.5, wind_dir=245, vis=4.5, precip_int=0.84, thunder=0.45),
            snow_cell("alps-early-snowstorm", 46.8, 10.6, "innsbruck", 150, 380, weight=1.75, temp_delta=-3.5, wind_add=4.2, wind_dir=270, vis=2.2, precip_int=0.86),
            rain_band("po-adriatic-frontal-rain", 44.6, 12.2, "rome", 150, 400, temp_delta=0.5, wind_add=3.8, wind_dir=205, vis=6.0, precip_int=0.74, thunder=0.42),
            rain_band("bohemia-berlin-front", 51.2, 13.8, "prague", 170, 450, temp_delta=-0.6, wind_add=3.2, wind_dir=235, vis=7.0, precip_int=0.64, thunder=0.22),
            overcast_deck("normandy-uk-postfront", 50.8, -1.2, "london", 190, 480, temp_delta=-2.0, wind_dir=300, vis=24.0, low_cov=0.58, precip_kind="rain", precip_int=0.28),
            high_ridge("warsaw-warm-prefront", 52.4, 21.4, "warsaw", 220, 560, temp_delta=1.8, wind_scale=0.78, wind_dir=185, vis=52.0, low_cov=0.32),
            overcast_deck("bergen-oslo-cool", 60.0, 7.6, "bergen", 200, 500, temp_delta=-1.8, wind_dir=280, vis=16.0, low_cov=0.72, precip_kind="auto", precip_int=0.38),
            high_ridge("iberia-cool-clear", 40.0, -4.6, "madrid", 230, 580, temp_delta=-1.0, wind_scale=0.80, wind_dir=305, vis=66.0, low_cov=0.18),
            high_ridge("gibraltar-clear", 36.2, -5.4, "gibraltar", 170, 440, temp_delta=0.2, wind_scale=0.80, wind_dir=295, vis=68.0, low_cov=0.14),
            rain_band("rome-tunis-front-tail", 38.6, 11.4, "tunis", 160, 420, temp_delta=0.8, wind_add=3.0, wind_dir=245, vis=9.0, precip_int=0.50, thunder=0.30),
            high_ridge("athens-warm-southerly", 38.0, 23.8, "athens", 210, 540, temp_delta=2.4, wind_scale=0.90, wind_dir=185, vis=66.0, low_cov=0.14),
            high_ridge("benghazi-warm-clear", 32.2, 20.4, "benghazi", 240, 600, temp_delta=2.5, wind_scale=0.80, wind_dir=175, vis=74.0, low_cov=0.06),
            overcast_deck("paris-front-backside", 48.8, 2.4, "paris", 140, 360, temp_delta=-1.5, wind_dir=285, vis=15.0, low_cov=0.66, precip_kind="rain", precip_int=0.30),
        ],
    )

    # ==================== NOVEMBER (11) ====================
    add(
        11, "11-channel-november-storm", "Nov — November Channel Storm",
        "Ferocious Atlantic cyclone pounding Brest, Normandy, London, and the North Sea with gale-force winds, driving rain, and turbulent low ceilings across Western Europe.",
        "cyclonic", ("paris", "berlin", "prague"), 0.4, 1.18, 0.0, 0.28, 20.0, 1800.0,
        ((1200, 2500, 0.64, False), (4800, 7000, 0.50, False)),
        [
            storm_core("channel-november-cyclone", 50.0, -1.6, "normandy", 180, 520, weight=1.85, temp_delta=-0.6, wind_add=7.2, wind_dir=248, turb=0.80, vis=3.4, low_base=420, low_cov=0.96, precip_int=0.92, thunder=0.45),
            storm_core("brest-biscay-gale", 48.0, -5.0, "brest", 170, 480, weight=1.75, temp_delta=-0.4, wind_add=7.0, wind_dir=258, turb=0.76, vis=3.8, precip_int=0.88, thunder=0.38),
            storm_core("london-north-sea-gale", 52.8, 1.6, "london", 180, 500, weight=1.7, temp_delta=-0.8, wind_add=6.2, wind_dir=235, turb=0.72, vis=4.2, precip_int=0.82, thunder=0.32),
            rain_band("paris-rhine-driving-rain", 49.4, 5.2, "paris", 170, 460, wind_add=4.2, wind_dir=235, vis=5.8, precip_int=0.72, thunder=0.20),
            rain_band("berlin-front-rain", 52.6, 13.2, "berlin", 180, 480, wind_add=3.8, wind_dir=220, vis=7.0, precip_int=0.64, thunder=0.16),
            snow_cell("bergen-oslo-winter-gale", 60.2, 6.8, "bergen", 190, 500, temp_delta=-2.0, wind_add=5.5, wind_dir=185, vis=2.6, precip_int=0.82),
            snow_cell("alps-november-snow", 46.8, 10.6, "innsbruck", 150, 390, temp_delta=-2.2, wind_add=4.0, wind_dir=260, vis=2.4, precip_int=0.82),
            overcast_deck("prague-warsaw-prefront", 51.2, 18.2, "warsaw", 220, 560, temp_delta=0.6, wind_dir=195, vis=14.0, low_cov=0.82, precip_kind="rain", precip_int=0.34),
            *med_clear_anchors(temp_delta=1.0, vis_west=62.0, vis_east=74.0),
        ],
    )
    add(
        11, "11-early-winter-arctic-outbreak", "Nov — Early Arctic Outbreak",
        "Sharp northerly arctic plunge sweeping first heavy winter snowstorms across Norway, Poland, Berlin, and the Alps with stormy cold-air advection reaching the central Mediterranean.",
        "regional", ("berlin", "prague", "warsaw"), -4.2, 1.12, 55.0, 0.26, 24.0, 1700.0,
        ((1100, 2400, 0.58, False),),
        [
            snow_cell("poland-arctic-blizzard", 52.4, 20.6, "warsaw", 210, 560, weight=1.7, temp_delta=-6.5, wind_add=5.0, wind_dir=355, vis=2.2, precip_int=0.86),
            snow_cell("berlin-bohemia-snow-trough", 51.4, 13.8, "berlin", 190, 500, weight=1.65, temp_delta=-5.8, wind_add=4.8, wind_dir=345, vis=2.5, precip_int=0.82),
            snow_cell("alps-north-blizzard", 47.2, 11.2, "innsbruck", 160, 410, weight=1.75, temp_delta=-6.2, wind_add=4.5, wind_dir=350, vis=1.9, precip_int=0.90),
            snow_cell("scandinavia-arctic-gale", 60.0, 8.2, "oslo", 210, 540, weight=1.6, temp_delta=-6.0, wind_add=5.2, wind_dir=10, vis=2.4, precip_int=0.80),
            rain_band("north-sea-snow-showers", 54.6, 2.8, "london", 170, 450, temp_delta=-4.2, wind_add=4.5, wind_dir=350, vis=5.0, precip_kind="auto", precip_int=0.68, thunder=0.22),
            storm_core("adriatic-tyrrhenian-cold-low", 41.8, 14.2, "rome", 160, 440, weight=1.7, temp_delta=-3.0, wind_add=5.5, wind_dir=20, vis=4.5, precip_int=0.82, thunder=0.58),
            rain_band("tunis-med-cold-front", 36.8, 11.4, "tunis", 160, 420, temp_delta=-2.2, wind_add=4.0, wind_dir=345, vis=6.5, precip_int=0.66, thunder=0.40),
            overcast_deck("paris-normandy-cold-breeze", 49.0, 0.8, "normandy", 190, 480, temp_delta=-3.8, wind_dir=15, vis=18.0, low_cov=0.64, precip_kind="auto", precip_int=0.26),
            high_ridge("uk-west-crisp-cold", 51.8, -2.6, "london", 160, 420, temp_delta=-3.5, wind_scale=0.85, wind_dir=15, vis=48.0, low_cov=0.28),
            high_ridge("brest-cold-clear", 48.2, -4.8, "brest", 160, 400, temp_delta=-2.8, wind_scale=0.85, wind_dir=25, vis=52.0, low_cov=0.24),
            high_ridge("iberia-sunny-cool", 39.8, -4.4, "madrid", 240, 600, temp_delta=-1.8, wind_scale=0.75, wind_dir=20, vis=70.0, low_cov=0.10),
            high_ridge("gibraltar-clear", 36.2, -5.4, "gibraltar", 170, 440, temp_delta=-0.8, wind_scale=0.85, wind_dir=35, vis=66.0, low_cov=0.12),
            rain_band("aegean-cold-front", 38.0, 23.4, "athens", 170, 440, temp_delta=-2.5, wind_add=4.2, wind_dir=20, vis=7.0, precip_int=0.62, thunder=0.35),
            high_ridge("benghazi-breezy-clear", 32.2, 20.4, "benghazi", 230, 580, temp_delta=-0.5, wind_scale=0.95, wind_dir=350, vis=58.0, low_cov=0.18),
        ],
    )
    add(
        11, "11-continental-grey-stratus", "Nov — Anticyclonic Gloom & Stratus",
        "Persistent November high-pressure inversion draping gloomy low stratus, drizzle, and valley mist across France, Germany, and Bohemia while Spain and North Africa stay sunny.",
        "high", ("paris", "berlin", "prague"), -0.8, 0.58, 25.0, 0.06, 9.5, 900.0,
        ((380, 1250, 0.86, False),),
        [
            overcast_deck("paris-normandy-grey-stratus", 49.0, 1.4, "paris", 210, 540, weight=1.4, temp_delta=-0.8, wind_scale=0.55, wind_dir=125, vis=5.5, low_base=340, low_cov=0.94, precip_kind="rain", precip_int=0.22),
            overcast_deck("berlin-elba-overcast", 52.4, 13.2, "berlin", 220, 560, weight=1.4, temp_delta=-1.2, wind_scale=0.55, wind_dir=115, vis=5.0, low_base=320, low_cov=0.95, precip_kind="rain", precip_int=0.20),
            fog_bank("rhine-bohemia-inversion", 50.2, 10.8, "prague", 140, 360, weight=1.75, temp_delta=-1.8, vis=1.4, fog_top=520, low_cov=0.95),
            fog_bank("po-valley-november-fog", 45.1, 10.6, "innsbruck", 120, 300, weight=1.8, temp_delta=-1.2, vis=1.1, fog_top=480, low_cov=0.96),
            fog_bank("london-thames-gloom", 51.5, -0.3, "london", 110, 290, weight=1.6, temp_delta=-0.6, vis=2.0, fog_top=440, low_cov=0.90),
            overcast_deck("warsaw-grey-cold", 52.3, 21.2, "warsaw", 230, 580, temp_delta=-1.8, wind_scale=0.58, wind_dir=105, vis=6.5, low_base=360, low_cov=0.92),
            high_ridge("alps-sunny-inversion-top", 46.8, 10.4, "innsbruck", 130, 320, weight=1.5, temp_delta=2.5, wind_scale=0.45, wind_dir=150, vis=86.0, low_cov=0.05),
            rain_band("bergen-coastal-rain", 60.4, 5.4, "bergen", 170, 450, wind_add=3.0, wind_dir=210, vis=7.0, precip_int=0.60),
            overcast_deck("oslo-grey-chill", 59.8, 11.2, "oslo", 170, 440, temp_delta=-1.0, wind_scale=0.60, wind_dir=175, vis=9.0, low_base=420, low_cov=0.88),
            overcast_deck("brest-channel-mist", 48.2, -4.6, "brest", 150, 390, wind_scale=0.70, wind_dir=160, vis=6.5, low_base=380, low_cov=0.86, precip_kind="rain", precip_int=0.24),
            *med_clear_anchors(temp_delta=1.4, vis_west=66.0, vis_east=78.0),
        ],
    )

    # ==================== DECEMBER (12) ====================
    add(
        12, "12-north-sea-polar-low", "Dec — North Sea Polar Low",
        "Deep winter polar low spinning fierce snow-and-sleet squalls, thundersnow over the North Sea, and howling gales across Britain, Norway, and northern Germany.",
        "cyclonic", ("paris", "berlin", "prague"), -2.2, 1.18, 25.0, 0.30, 20.0, 1700.0,
        ((1100, 2500, 0.62, False), (4800, 7200, 0.48, False)),
        [
            storm_core("north-sea-polar-low-core", 56.6, 3.2, "bergen", 190, 540, weight=1.85, temp_delta=-4.2, wind_add=7.2, wind_dir=330, turb=0.82, vis=2.2, low_base=420, low_cov=0.96, precip_kind="snow", precip_int=0.92, thunder=0.48),
            snow_cell("norway-coast-polar-gale", 60.4, 5.8, "bergen", 180, 480, weight=1.7, temp_delta=-4.8, wind_add=6.0, wind_dir=340, vis=1.9, precip_int=0.90, thunder=0.25),
            storm_core("uk-channel-sleet-gale", 51.6, 0.4, "london", 170, 480, weight=1.65, temp_delta=-3.2, wind_add=5.6, wind_dir=315, turb=0.72, vis=3.6, precip_kind="auto", precip_int=0.82, thunder=0.35),
            snow_cell("north-germany-snow-squalls", 52.8, 12.6, "berlin", 180, 480, weight=1.6, temp_delta=-4.0, wind_add=4.8, wind_dir=305, vis=2.6, precip_int=0.80, thunder=0.22),
            rain_band("normandy-brest-cold-squalls", 49.0, -2.2, "normandy", 160, 440, temp_delta=-2.4, wind_add=4.5, wind_dir=310, vis=5.2, precip_kind="auto", precip_int=0.72, thunder=0.24),
            snow_cell("alps-north-snow-dump", 47.2, 11.0, "innsbruck", 150, 390, weight=1.65, temp_delta=-4.5, wind_add=4.0, wind_dir=325, vis=2.1, precip_int=0.86),
            snow_cell("prague-warsaw-snow-bands", 51.2, 18.4, "warsaw", 210, 540, temp_delta=-3.8, wind_add=3.8, wind_dir=300, vis=3.0, precip_int=0.72),
            overcast_deck("paris-cold-showers", 48.6, 2.8, "paris", 160, 420, temp_delta=-2.5, wind_dir=305, vis=10.0, low_cov=0.80, precip_kind="auto", precip_int=0.44),
            snow_cell("oslo-fjord-snow", 59.8, 11.2, "oslo", 160, 420, temp_delta=-4.5, wind_add=3.5, wind_dir=350, vis=2.8, precip_int=0.70),
            *med_clear_anchors(temp_delta=-0.4, vis_west=64.0, vis_east=74.0, wind_dir_med=325),
        ],
    )
    add(
        12, "12-alpine-christmas-blizzard", "Dec — Alpine & Central Blizzard",
        "Major Mediterranean-fed Vb winter cyclone dumping heavy blizzards and whiteout conditions from the Alps through Prague and Warsaw while western France clears in crisp cold air.",
        "regional", ("berlin", "prague", "warsaw"), -3.5, 1.05, 50.0, 0.24, 26.0, 1800.0,
        ((1200, 2600, 0.56, False),),
        [
            snow_cell("alps-vb-blizzard-core", 47.0, 11.4, "innsbruck", 170, 450, weight=1.85, temp_delta=-5.2, wind_add=5.5, wind_dir=35, turb=0.68, vis=1.7, precip_int=0.95, thunder=0.16),
            snow_cell("bohemia-danube-whiteout", 49.8, 14.8, "prague", 170, 460, weight=1.8, temp_delta=-5.5, wind_add=5.0, wind_dir=30, turb=0.62, vis=1.9, precip_int=0.92),
            snow_cell("poland-heavy-snowstorm", 52.0, 20.4, "warsaw", 210, 540, weight=1.75, temp_delta=-5.8, wind_add=4.8, wind_dir=45, turb=0.58, vis=2.1, precip_int=0.88),
            snow_cell("berlin-saxony-snow-shield", 52.5, 13.4, "berlin", 160, 420, temp_delta=-4.8, wind_add=4.0, wind_dir=35, vis=2.6, precip_int=0.78),
            storm_core("adriatic-italy-vb-feeder", 42.6, 14.2, "rome", 160, 440, weight=1.7, temp_delta=-1.5, wind_add=5.5, wind_dir=150, vis=4.2, precip_int=0.84, thunder=0.52),
            rain_band("aegean-warm-sector-rain", 38.2, 23.0, "athens", 170, 440, temp_delta=1.0, wind_add=4.0, wind_dir=175, vis=7.0, precip_int=0.62, thunder=0.32),
            high_ridge("france-normandy-crisp-clear", 49.0, 0.2, "normandy", 230, 580, temp_delta=-3.2, wind_scale=0.72, wind_dir=20, vis=64.0, low_cov=0.16),
            high_ridge("uk-cold-bright", 52.0, -1.4, "london", 200, 500, temp_delta=-3.0, wind_scale=0.75, wind_dir=15, vis=58.0, low_cov=0.20),
            high_ridge("scandinavia-cold-ridge", 60.0, 9.2, "oslo", 240, 600, temp_delta=-5.0, wind_scale=0.60, wind_dir=40, vis=68.0, low_cov=0.14),
            high_ridge("iberia-sunny-cool", 39.8, -4.4, "madrid", 240, 600, temp_delta=-1.2, wind_scale=0.70, wind_dir=25, vis=72.0, low_cov=0.10),
            rain_band("tunis-med-showers", 37.0, 11.2, "tunis", 150, 380, temp_delta=-1.0, wind_add=3.5, wind_dir=295, vis=8.0, precip_int=0.52, thunder=0.24),
            high_ridge("gibraltar-clear", 36.2, -5.4, "gibraltar", 170, 440, temp_delta=-0.4, wind_scale=0.80, wind_dir=350, vis=66.0, low_cov=0.12),
            high_ridge("benghazi-warm-clear", 32.2, 20.4, "benghazi", 240, 600, temp_delta=1.5, wind_scale=0.85, wind_dir=195, vis=70.0, low_cov=0.10),
            high_ridge("brest-atlantic-bright", 48.2, -4.8, "brest", 160, 420, temp_delta=-2.2, wind_scale=0.75, wind_dir=25, vis=60.0, low_cov=0.18),
        ],
    )
    add(
        12, "12-winter-atlantic-mild-front", "Dec — Mild Atlantic Winter Front",
        "Strong zonal westerly jet pumping mild, wet, windy Atlantic air across Ireland, Normandy, Paris, and Berlin with lowland rain and heavy snow on Nordic and Alpine ridges.",
        "high", ("paris", "normandy", "berlin"), 3.0, 1.10, -10.0, 0.20, 18.0, 1700.0,
        ((850, 2100, 0.72, False), (3400, 5600, 0.55, False)),
        [
            rain_band("brest-channel-mild-rain", 49.0, -2.6, "brest", 180, 500, weight=1.55, temp_delta=3.2, wind_add=4.5, wind_dir=248, vis=5.0, low_base=420, low_cov=0.94, precip_int=0.78, thunder=0.16),
            rain_band("london-normandy-zonal", 50.6, -0.4, "london", 170, 460, weight=1.5, temp_delta=3.4, wind_add=4.2, wind_dir=250, vis=5.8, low_base=480, low_cov=0.92, precip_int=0.70),
            rain_band("paris-rhine-wet-west", 49.4, 5.4, "paris", 170, 450, temp_delta=3.2, wind_add=3.4, wind_dir=245, vis=7.0, low_base=520, low_cov=0.90, precip_int=0.62),
            rain_band("berlin-north-plain-rain", 52.6, 13.0, "berlin", 190, 500, temp_delta=2.8, wind_add=3.6, wind_dir=250, vis=7.5, low_cov=0.88, precip_int=0.58),
            snow_cell("bergen-oslo-wet-blizzard", 60.2, 6.8, "bergen", 190, 500, weight=1.6, temp_delta=0.5, wind_add=5.2, wind_dir=215, vis=2.6, precip_int=0.82),
            snow_cell("alps-high-zonal-snow", 46.8, 10.6, "innsbruck", 150, 390, weight=1.55, temp_delta=0.2, wind_add=3.8, wind_dir=270, vis=2.8, precip_int=0.78),
            overcast_deck("prague-warsaw-mild-cloud", 51.2, 18.2, "warsaw", 220, 560, temp_delta=2.2, wind_dir=240, vis=12.0, low_cov=0.84, precip_kind="rain", precip_int=0.38),
            overcast_deck("north-sea-gale-deck", 55.0, 3.4, "london", 180, 480, temp_delta=2.5, wind_scale=1.25, wind_dir=252, vis=8.0, low_cov=0.88, precip_kind="rain", precip_int=0.55),
            *med_clear_anchors(temp_delta=1.8, vis_west=66.0, vis_east=78.0),
        ],
    )

    return templates


def build_preset_json(template: MonthlyPresetTemplate, snapshot: dict[str, Any]) -> dict[str, Any]:
    month_key = f"{template.month:02d}"
    stations = snapshot["stations"]

    # Compute ERA5 baseline across template's base reference stations.
    ref_rows = [stations[sid]["monthly"][month_key] for sid in template.base_station_refs]
    base_sea_temp = sum(r["seaLevelTempC"] for r in ref_rows) / len(ref_rows) + template.base_temp_delta_c
    base_temp_offset = round1(clamp(base_sea_temp - ISA_SEA_LEVEL_TEMP_C, -40.0, 35.0))
    base_freezing = round1(max(0.0, (ISA_SEA_LEVEL_TEMP_C + base_temp_offset) / ISA_LAPSE_C_PER_M))

    base_wind_speed = round2(
        clamp(
            (sum(r["windSpeedMeanMs"] for r in ref_rows) / len(ref_rows)) * template.base_wind_scale,
            1.2,
            22.0,
        )
    )
    base_wind_dir = normalize_deg(
        circular_mean_deg([r["windDirectionDeg"] for r in ref_rows]) + template.base_wind_dir_shift
    )

    base_clouds = [
        {
            "baseMslM": round1(c[0]),
            "topMslM": round1(c[1]),
            "coverage": round2(clamp(c[2], 0.0, 1.0)),
            "isStormCell": bool(c[3]),
        }
        for c in template.base_cloud_layers
    ]

    regions_json: list[dict[str, Any]] = []
    for feat in template.features:
        row = stations[feat.station_ref]["monthly"][month_key]
        sea_temp = row["seaLevelTempC"] + feat.temp_delta_c
        temp_offset = round1(clamp(sea_temp - ISA_SEA_LEVEL_TEMP_C, -42.0, 38.0))
        freezing = round1(max(0.0, (ISA_SEA_LEVEL_TEMP_C + temp_offset) / ISA_LAPSE_C_PER_M))

        raw_wind = row["windSpeedP90Ms"] if feat.use_p90_wind else row["windSpeedMeanMs"]
        wind_speed = round2(clamp(raw_wind * feat.wind_scale + feat.wind_add_ms, 0.8, 30.0))
        wind_dir = (
            normalize_deg(feat.wind_dir_override)
            if feat.wind_dir_override is not None
            else normalize_deg(row["windDirectionDeg"] + feat.wind_dir_shift)
        )

        # Modulate turbulence smoothly with wind speed + convective/frontal activity.
        turb = round2(clamp(feat.turbulence, 0.02, 0.95))
        turb_floor = round2(clamp(turb * 0.14, 0.0, turb))
        grad_h = round1(clamp(240.0 + wind_speed * 14.0, 220.0, 620.0))
        turb_scale_h = round1(clamp(120.0 + turb * 160.0, 110.0, 280.0))

        cloud_layers: list[dict[str, Any]] = []
        for layer in (feat.low_cloud, feat.mid_cloud, feat.high_cloud):
            if layer is not None and layer[2] > 0.0:
                cloud_layers.append(
                    {
                        "baseMslM": round1(layer[0]),
                        "topMslM": round1(layer[1]),
                        "coverage": round2(clamp(layer[2], 0.0, 1.0)),
                        "isStormCell": bool(layer[3]),
                    }
                )

        precip_kind = feat.precip_kind
        precip_int = round2(clamp(feat.precip_intensity, 0.0, 1.0))
        if precip_kind == "none":
            precip_int = 0.0
        elif precip_int <= 0.0:
            precip_kind = "none"

        reg_obj: dict[str, Any] = {
            "name": feat.name,
            "latDeg": round2(feat.lat),
            "lonDeg": round2(feat.lon),
            "innerRadiusKm": round1(feat.inner_km),
            "outerRadiusKm": round1(feat.outer_km),
            "weight": round2(feat.weight),
            "surfaceWindSpeedMs": wind_speed,
            "surfaceWindDirectionDeg": wind_dir,
            "gradientHeightM": grad_h,
            "surfaceTurbulence": turb,
            "turbulenceScaleHeightM": turb_scale_h,
            "turbulenceFloor": turb_floor,
            "visibilityKm": round1(max(0.8, feat.visibility_km)),
            "surfaceTemperatureOffsetC": temp_offset,
            "freezingLevelMslM": freezing,
            "cloudLayers": cloud_layers,
            "precipitationKind": precip_kind,
            "precipitationIntensity": precip_int,
            "thunderstormActivity": round2(clamp(feat.thunderstorm, 0.0, 1.0)),
        }
        if feat.fog_top_msl_m is not None:
            reg_obj["fogTopMslM"] = round1(feat.fog_top_msl_m)
        regions_json.append(reg_obj)

    if len(regions_json) > MAX_REGIONS:
        raise ValueError(f"{template.slug} exceeds {MAX_REGIONS} regions ({len(regions_json)})")

    return {
        "version": 2,
        "name": template.slug,
        "displayName": template.display_name,
        "summary": template.summary,
        "month": template.month,
        "scope": "continental",
        "season": season_for_month(template.month),
        "surfaceWindSpeedMs": base_wind_speed,
        "surfaceWindDirectionDeg": base_wind_dir,
        "shearExponent": 0.142857,
        "gradientHeightM": 320.0,
        "surfaceTurbulence": round2(clamp(template.base_turbulence, 0.0, 1.0)),
        "turbulenceScaleHeightM": 160.0,
        "turbulenceFloor": round2(clamp(template.base_turbulence * 0.14, 0.0, template.base_turbulence)),
        "visibilityKm": round1(template.base_visibility_km),
        "hazeTopM": round1(template.base_haze_top_m),
        "surfaceTemperatureOffsetC": base_temp_offset,
        "freezingLevelMslM": base_freezing,
        "cloudLayers": base_clouds,
        "precipitationKind": "none",
        "precipitationIntensity": 0.0,
        "thunderstormActivity": 0.0,
        "regions": regions_json,
    }


def generate_all_presets(snapshot: dict[str, Any], out_dir: Path = MONTHLY_OUT_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    templates = _make_monthly_templates()
    expected_files: set[str] = set()
    written: list[Path] = []
    for tpl in templates:
        data = build_preset_json(tpl, snapshot)
        path = out_dir / f"{tpl.slug}.json"
        expected_files.add(path.name)
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        path.write_text(text, encoding="utf-8")
        written.append(path)

    # Remove stale files if any were renamed.
    for existing in sorted(out_dir.glob("*.json")):
        if existing.name not in expected_files:
            existing.unlink()

    return written


def validate_preset_dict(data: dict[str, Any], expected_file_stem: str) -> None:
    assert data["version"] == 2
    assert data["name"] == expected_file_stem
    assert data["scope"] == "continental"
    assert isinstance(data["month"], int) and 1 <= data["month"] <= 12
    assert data["season"] in ("summer", "autumn", "winter")
    assert 0.0 <= data["surfaceWindSpeedMs"] <= 35.0
    assert 0.0 <= data["surfaceTurbulence"] <= 1.0
    assert data["turbulenceFloor"] <= data["surfaceTurbulence"]
    assert data["visibilityKm"] > 0.0
    assert data["hazeTopM"] > 0.0
    assert -80.0 <= data["surfaceTemperatureOffsetC"] <= 60.0
    assert data["freezingLevelMslM"] >= 0.0
    regions = data["regions"]
    assert isinstance(regions, list) and 12 <= len(regions) <= MAX_REGIONS, (
        f"{expected_file_stem}: expected 12..{MAX_REGIONS} regions, got {len(regions)}"
    )
    seen_names: set[str] = set()
    temps: list[float] = []
    winds: list[float] = []
    vis_list: list[float] = []
    for r in regions:
        assert r["name"] and r["name"] not in seen_names
        seen_names.add(r["name"])
        assert -90.0 <= r["latDeg"] <= 90.0
        assert -180.0 <= r["lonDeg"] <= 180.0
        assert 0.0 <= r["innerRadiusKm"] <= r["outerRadiusKm"]
        assert r["outerRadiusKm"] > 0.0
        assert r["weight"] > 0.0
        assert 0.0 <= r["surfaceWindSpeedMs"] <= 35.0
        assert 0.0 <= r["surfaceTurbulence"] <= 1.0
        assert r["turbulenceFloor"] <= r["surfaceTurbulence"]
        assert r["visibilityKm"] > 0.0
        assert -80.0 <= r["surfaceTemperatureOffsetC"] <= 60.0
        assert r["freezingLevelMslM"] >= 0.0
        assert r["precipitationKind"] in ("none", "rain", "snow", "auto")
        assert 0.0 <= r["precipitationIntensity"] <= 1.0
        if r["precipitationKind"] == "none":
            assert r["precipitationIntensity"] == 0.0
        assert 0.0 <= r["thunderstormActivity"] <= 1.0
        for cl in r["cloudLayers"]:
            assert 0.0 <= cl["baseMslM"] <= cl["topMslM"]
            assert 0.0 <= cl["coverage"] <= 1.0
        temps.append(r["surfaceTemperatureOffsetC"])
        winds.append(r["surfaceWindSpeedMs"])
        vis_list.append(r["visibilityKm"])

    # Every continental preset must show meaningful spatial contrast across Europe.
    assert max(temps) - min(temps) >= 4.0, f"{expected_file_stem}: insufficient temperature contrast"
    assert max(winds) - min(winds) >= 2.0, f"{expected_file_stem}: insufficient wind contrast"
    assert max(vis_list) - min(vis_list) >= 12.0, f"{expected_file_stem}: insufficient visibility contrast"


def run_self_test() -> int:
    if not SNAPSHOT_PATH.exists():
        print(f"FAIL: missing ERA5 snapshot at {SNAPSHOT_PATH}", file=sys.stderr)
        return 1

    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    assert snapshot["schemaVersion"] == 1
    assert "CC BY 4.0" in snapshot["licence"]
    stations = snapshot["stations"]
    assert len(stations) == len(STATIONS), f"Expected {len(STATIONS)} stations, got {len(stations)}"
    for st in STATIONS:
        assert st.id in stations, f"Missing station {st.id}"
        monthly = stations[st.id]["monthly"]
        assert len(monthly) == 12
        for m in range(1, 13):
            row = monthly[f"{m:02d}"]
            assert -35.0 <= row["tempMeanC"] <= 42.0
            assert 0.5 <= row["windSpeedMeanMs"] <= 20.0
            assert row["windSpeedP90Ms"] >= row["windSpeedMeanMs"]
            assert 0.0 <= row["cloudCoverFrac"] <= 1.0
            assert 960.0 <= row["mslPressureHpa"] <= 1050.0

    # Verify seasonal physics in ERA5 snapshot (July warmer than January across Europe).
    for st in STATIONS:
        jan_t = stations[st.id]["monthly"]["01"]["tempMeanC"]
        jul_t = stations[st.id]["monthly"]["07"]["tempMeanC"]
        assert jul_t > jan_t + 6.0, f"{st.id}: expected July ({jul_t}) warmer than Jan ({jan_t})"

    templates = _make_monthly_templates()
    assert len(templates) == 36, f"Expected 36 templates, got {len(templates)}"
    by_month: dict[int, int] = {m: 0 for m in range(1, 13)}
    for tpl in templates:
        by_month[tpl.month] += 1
        generated = build_preset_json(tpl, snapshot)
        validate_preset_dict(generated, tpl.slug)
        disk_path = MONTHLY_OUT_DIR / f"{tpl.slug}.json"
        assert disk_path.exists(), f"Missing generated preset on disk: {disk_path}"
        on_disk = json.loads(disk_path.read_text(encoding="utf-8"))
        assert on_disk == generated, f"Preset on disk drifted from deterministic generator: {disk_path}"

    for m in range(1, 13):
        assert by_month[m] == 3, f"Month {m:02d} has {by_month[m]} presets (expected 3)"

    # Verify User-Agent privacy rule (no personal emails/usernames).
    assert "@" not in USER_AGENT
    assert "IronSkies-reference-fetch/1.0" in USER_AGENT

    print(
        f"PASS: ERA5 snapshot ({len(STATIONS)} stations x 12 months, {snapshot['period']}) "
        f"and all 36 monthly continental presets verified deterministically."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build monthly continental weather presets from ERA5 climatology.")
    parser.add_argument("--fetch-era5", action="store_true", help="Fetch fresh ERA5 climatology via anonymous Open-Meteo API.")
    parser.add_argument("--generate", action="store_true", help="Generate all 36 monthly presets from snapshot.")
    parser.add_argument("--self-test", action="store_true", help="Run offline deterministic self-test.")
    args = parser.parse_args(argv)

    if not (args.fetch_era5 or args.generate or args.self_test):
        args.generate = True
        args.self_test = True

    if args.fetch_era5:
        snapshot = fetch_all_era5_climatology()
        SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT_PATH.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote ERA5 snapshot to {SNAPSHOT_PATH}")

    if args.generate:
        if not SNAPSHOT_PATH.exists():
            print(f"Error: {SNAPSHOT_PATH} does not exist. Run with --fetch-era5 first.", file=sys.stderr)
            return 1
        snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
        written = generate_all_presets(snapshot)
        print(f"Generated {len(written)} monthly continental weather presets in {MONTHLY_OUT_DIR}")

    if args.self_test:
        return run_self_test()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
