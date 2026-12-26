#!/usr/bin/env python3
"""Flyable WW2 VFR weather evaluator for Online Theatre Operations.

Mirrors ``RegionalWeatherMap.SampleAt`` / ``WeatherRegion.FalloffAtDistanceKm``
(``src/IronSkies.FlightModel/Atmosphere/RegionalWeatherMap.cs``) so CI rejects
unflyable low-visibility fog, ground-hugging stratus ceilings, severe crosswind
gales, or thunderstorm cells over an online operation's airfields and AO.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

EARTH_RADIUS_KM = 6_371.0
DEFAULT_CLEAR_VISIBILITY_KM = 80.0
EXTINCTION_LN_50 = 3.912023005428146  # -ln(0.02)

# WW2 VFR-capable thresholds: clouds, seasonal chill, and light showers are welcome,
# but aircraft without GPS/ILS need basic low-altitude visibility and manageable wind.
MIN_FLYABLE_VISIBILITY_KM = 12.0
BROKEN_CEILING_COVERAGE = 0.45
MIN_FLYABLE_CEILING_MSL_M = 600.0
MAX_FLYABLE_SURFACE_WIND_MS = 11.0
MAX_FLYABLE_PRECIPITATION = 0.35
MAX_FLYABLE_THUNDERSTORM = 0.15


@dataclass(frozen=True)
class WeatherPointSample:
    """Evaluated surface/low-altitude weather metrics at a single WGS84 point."""

    visibility_km: float
    surface_wind_ms: float
    precipitation: float
    thunderstorm: float
    low_cloud_coverage: float
    low_cloud_base_msl_m: float


def _haversine_km(lat1_deg: float, lon1_deg: float, lat2_deg: float, lon2_deg: float) -> float:
    lat1 = math.radians(lat1_deg)
    lat2 = math.radians(lat2_deg)
    d_lat = math.radians(lat2_deg - lat1_deg)
    d_lon_deg = ((lon2_deg - lon1_deg + 180.0) % 360.0) - 180.0
    d_lon = math.radians(d_lon_deg)
    s_lat = math.sin(d_lat * 0.5)
    s_lon = math.sin(d_lon * 0.5)
    a = min(1.0, max(0.0, s_lat * s_lat + math.cos(lat1) * math.cos(lat2) * s_lon * s_lon))
    return EARTH_RADIUS_KM * 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _falloff(dist_km: float, inner_km: float, outer_km: float) -> float:
    if dist_km <= inner_km:
        return 1.0
    if dist_km >= outer_km or outer_km <= inner_km:
        return 0.0
    t = (dist_km - inner_km) / (outer_km - inner_km)
    return 0.5 * (1.0 + math.cos(math.pi * t))


def _extinction_per_m(vis_km: float) -> float:
    return EXTINCTION_LN_50 / (max(0.05, vis_km) * 1000.0)


def _visibility_from_extinction(ext: float) -> float:
    return EXTINCTION_LN_50 / (max(1e-9, ext) * 1000.0)


def _low_cloud_band(layers: Any) -> tuple[float, float]:
    best_cov = 0.0
    best_base = 99_999.0
    if not isinstance(layers, list):
        return best_cov, best_base
    for layer in layers:
        if not isinstance(layer, dict):
            continue
        cov = float(layer.get("coverage", 0.0) or 0.0)
        base = float(layer.get("baseMslM", layer.get("baseMeters", 99_999.0)))
        if cov > 0.0 and base < 2500.0:
            if cov > best_cov or (cov == best_cov and base < best_base):
                best_cov = cov
                best_base = base
    return best_cov, best_base


def load_weather_preset_specs(weather_dir: Path) -> dict[str, dict[str, Any]]:
    """Load all weather preset JSON dictionaries under ``weather_dir`` keyed by name."""
    specs: dict[str, dict[str, Any]] = {}
    manifest = weather_dir / "presets.json"
    if manifest.is_file():
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for entry in data.get("presets", []):
            if isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry["name"].strip():
                specs[entry["name"].strip()] = entry

    def _scan_dir(directory: Path, exclude: str | None = None) -> None:
        if not directory.is_dir():
            return
        for path in sorted(directory.glob("*.json")):
            if exclude is not None and path.name == exclude:
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                continue
            if isinstance(data.get("name"), str) and data["name"].strip():
                specs[data["name"].strip()] = data
            elif isinstance(data.get("presets"), list):
                for entry in data["presets"]:
                    if isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry["name"].strip():
                        specs[entry["name"].strip()] = entry

    _scan_dir(weather_dir, exclude="presets.json")
    _scan_dir(weather_dir / "presets")
    _scan_dir(weather_dir / "presets" / "monthly")
    return specs


def sample_regional_weather(preset: dict[str, Any], lat_deg: float, lon_deg: float) -> WeatherPointSample:
    """Evaluate surface visibility, wind, low cloud deck, precipitation, and storms at ``(lat, lon)``."""
    regions = preset.get("regions") or []
    bg_vis = preset.get("visibilityKm")
    bg_wind = float(preset.get("surfaceWindSpeedMs", 0.0) or 0.0)
    bg_wind_dir = float(preset.get("surfaceWindDirectionDeg", 0.0) or 0.0)
    bg_precip = float(preset.get("precipitationIntensity", 0.0) or 0.0)
    bg_ts = float(preset.get("thunderstormActivity", 0.0) or 0.0)
    bg_low_cov, bg_low_base = _low_cloud_band(preset.get("cloudLayers"))

    outside = 1.0
    total_influence = 0.0
    active: list[tuple[float, float, dict[str, Any]]] = []
    for region in regions:
        if not isinstance(region, dict):
            continue
        r_lat = region.get("latDeg")
        r_lon = region.get("lonDeg")
        outer = region.get("outerRadiusKm")
        if r_lat is None or r_lon is None or outer is None:
            continue
        dist = _haversine_km(lat_deg, lon_deg, float(r_lat), float(r_lon))
        f = _falloff(dist, float(region.get("innerRadiusKm", 0.0) or 0.0), float(outer))
        if f > 0.0:
            w = float(region.get("weight", 1.0) or 1.0)
            outside *= 1.0 - f
            total_influence += f * w
            active.append((f, w, region))

    if not active or total_influence <= 0.0:
        vis = float(bg_vis) if bg_vis is not None else DEFAULT_CLEAR_VISIBILITY_KM
        return WeatherPointSample(vis, bg_wind, bg_precip, bg_ts, bg_low_cov, bg_low_base)

    regional_share = min(1.0, max(0.0, 1.0 - outside))
    base_alpha = 1.0 - regional_share
    has_vis = (bg_vis is not None) or any(r.get("visibilityKm") is not None for _, _, r in active)

    ext = 0.0
    wind_e = 0.0
    wind_n = 0.0
    precip = 0.0
    ts = 0.0
    low_cov = 0.0
    low_base_num = 0.0
    low_base_den = 0.0

    def _add_wind(alpha: float, spd: float, dir_deg: float) -> None:
        nonlocal wind_e, wind_n
        rad = math.radians(dir_deg)
        wind_e += alpha * (-spd * math.sin(rad))
        wind_n += alpha * (-spd * math.cos(rad))

    if base_alpha > 0.0:
        _add_wind(base_alpha, bg_wind, bg_wind_dir)
        precip += base_alpha * bg_precip
        ts += base_alpha * bg_ts
        if has_vis:
            ext += base_alpha * _extinction_per_m(float(bg_vis) if bg_vis is not None else DEFAULT_CLEAR_VISIBILITY_KM)
        low_cov += base_alpha * bg_low_cov
        if bg_low_cov > 0.0:
            low_base_num += base_alpha * bg_low_cov * bg_low_base
            low_base_den += base_alpha * bg_low_cov

    for f, w, region in active:
        alpha = regional_share * (f * w / total_influence)
        r_wind = float(region.get("surfaceWindSpeedMs", bg_wind) if region.get("surfaceWindSpeedMs") is not None else bg_wind)
        r_dir = float(region.get("surfaceWindDirectionDeg", bg_wind_dir) if region.get("surfaceWindDirectionDeg") is not None else bg_wind_dir)
        _add_wind(alpha, r_wind, r_dir)
        precip += alpha * float(region.get("precipitationIntensity", bg_precip) if region.get("precipitationIntensity") is not None else bg_precip)
        ts += alpha * float(region.get("thunderstormActivity", bg_ts) if region.get("thunderstormActivity") is not None else bg_ts)
        if has_vis:
            rv = region.get("visibilityKm")
            ext += alpha * _extinction_per_m(float(rv) if rv is not None else DEFAULT_CLEAR_VISIBILITY_KM)
        rl_cov, rl_base = _low_cloud_band(region.get("cloudLayers"))
        low_cov += alpha * rl_cov
        if rl_cov > 0.0:
            low_base_num += alpha * rl_cov * rl_base
            low_base_den += alpha * rl_cov

    vis = _visibility_from_extinction(ext) if has_vis else DEFAULT_CLEAR_VISIBILITY_KM
    low_base = (low_base_num / low_base_den) if low_base_den > 1e-6 else 99_999.0
    return WeatherPointSample(vis, math.hypot(wind_e, wind_n), precip, ts, low_cov, low_base)


def validate_operation_weather_flyability(
    preset_name: str,
    preset_data: dict[str, Any],
    sample_points: list[tuple[str, float, float]],
    prefix: str,
) -> list[str]:
    """Validate that ``preset_data`` provides WW2 VFR-flyable conditions at all ``sample_points``."""
    errors: list[str] = []
    if not sample_points:
        return errors

    worst_vis: tuple[float, str] = (999.0, "")
    worst_ceil: tuple[float, float, str] = (99_999.0, 0.0, "")
    worst_wind: tuple[float, str] = (0.0, "")
    worst_precip: tuple[float, str] = (0.0, "")
    worst_ts: tuple[float, str] = (0.0, "")

    for label, lat, lon in sample_points:
        s = sample_regional_weather(preset_data, lat, lon)
        if s.visibility_km < worst_vis[0]:
            worst_vis = (s.visibility_km, label)
        if s.low_cloud_coverage >= BROKEN_CEILING_COVERAGE and s.low_cloud_base_msl_m < worst_ceil[0]:
            worst_ceil = (s.low_cloud_base_msl_m, s.low_cloud_coverage, label)
        if s.surface_wind_ms > worst_wind[0]:
            worst_wind = (s.surface_wind_ms, label)
        if s.precipitation > worst_precip[0]:
            worst_precip = (s.precipitation, label)
        if s.thunderstorm > worst_ts[0]:
            worst_ts = (s.thunderstorm, label)

    if worst_vis[0] < MIN_FLYABLE_VISIBILITY_KM:
        errors.append(
            f"{prefix}: weather.preset '{preset_name}' is not VFR-flyable at '{worst_vis[1]}' "
            f"(visibility {worst_vis[0]:.1f} km < {MIN_FLYABLE_VISIBILITY_KM:.0f} km minimum)"
        )
    if worst_ceil[0] < MIN_FLYABLE_CEILING_MSL_M:
        errors.append(
            f"{prefix}: weather.preset '{preset_name}' has unflyable low ceiling/fog at '{worst_ceil[2]}' "
            f"(base {worst_ceil[0]:.0f} m MSL, cov {worst_ceil[1]:.2f} < {MIN_FLYABLE_CEILING_MSL_M:.0f} m minimum)"
        )
    if worst_wind[0] > MAX_FLYABLE_SURFACE_WIND_MS:
        errors.append(
            f"{prefix}: weather.preset '{preset_name}' exceeds flyable surface wind at '{worst_wind[1]}' "
            f"({worst_wind[0]:.1f} m/s > {MAX_FLYABLE_SURFACE_WIND_MS:.0f} m/s maximum)"
        )
    if worst_precip[0] > MAX_FLYABLE_PRECIPITATION:
        errors.append(
            f"{prefix}: weather.preset '{preset_name}' has heavy precipitation at '{worst_precip[1]}' "
            f"({worst_precip[0]:.2f} > {MAX_FLYABLE_PRECIPITATION:.2f} maximum)"
        )
    if worst_ts[0] > MAX_FLYABLE_THUNDERSTORM:
        errors.append(
            f"{prefix}: weather.preset '{preset_name}' has thunderstorm activity at '{worst_ts[1]}' "
            f"({worst_ts[0]:.2f} > {MAX_FLYABLE_THUNDERSTORM:.2f} maximum)"
        )
    return errors
