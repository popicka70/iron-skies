"""Shared ERA5 station definitions, template dataclasses, helpers, and JSON serializer/validator."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

ISA_SEA_LEVEL_TEMP_C = 15.0
ISA_LAPSE_C_PER_M = 0.0065
MAX_REGIONS = 64
MAX_PRESET_SLUG_LEN = 32
PRESETS_PER_MONTH = 8
TOTAL_MONTHLY_PRESETS = 12 * PRESETS_PER_MONTH

ALL_CLOUD_TYPES: frozenset[str] = frozenset(
    {
        "fog",
        "stratus",
        "stratus-fractus",
        "stratocumulus",
        "stratocumulus-rolls",
        "cumulus-humilis",
        "cumulus-streets",
        "cumulus-mediocris",
        "cumulus-congestus",
        "cumulonimbus",
        "cumulonimbus-incus",
        "nimbostratus",
        "altostratus",
        "altocumulus",
        "altocumulus-lenticularis",
        "cirrus",
        "cirrocumulus",
        "cirrostratus",
    }
)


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


@dataclass(frozen=True)
class CloudLayerTemplate:
    """Explicit schema v3 cloud deck definition."""

    base_msl_m: float
    top_msl_m: float
    coverage: float
    cloud_type: str
    density: float | None = None
    cell_size_km: float | None = None
    alignment_deg: float | None = None


@dataclass(frozen=True)
class SynopticFeature:
    """One synoptic disturbance, ridge, or sub-synoptic local cell placed onto Europe."""

    name: str
    lat: float
    lon: float
    inner_km: float
    outer_km: float
    weight: float
    station_ref: str
    temp_delta_c: float = 0.0
    wind_scale: float = 1.0
    wind_add_ms: float = 0.0
    wind_dir_override: float | None = None
    wind_dir_shift: float = 0.0
    turbulence: float = 0.18
    visibility_km: float = 28.0
    fog_top_msl_m: float | None = None
    low_cloud: tuple[float, float, float, bool] | None = None  # v2 legacy (base, top, cov, isStorm)
    mid_cloud: tuple[float, float, float, bool] | None = None
    high_cloud: tuple[float, float, float, bool] | None = None
    precip_kind: str = "none"  # "none" | "rain" | "snow" | "auto"
    precip_intensity: float = 0.0
    thunderstorm: float = 0.0
    use_p90_wind: bool = False
    v3_clouds: tuple[CloudLayerTemplate, ...] = ()


@dataclass(frozen=True)
class MonthlyPresetTemplate:
    month: int
    slug: str
    display_name: str
    summary: str
    archetype: str  # "cyclonic" | "high" | "regional" | "convective" | "fog" | "eastern" | "med" | "jet"
    base_station_refs: tuple[str, ...]
    base_temp_delta_c: float
    base_wind_scale: float
    base_wind_dir_shift: float
    base_turbulence: float
    base_visibility_km: float
    base_haze_top_m: float
    base_cloud_layers: tuple[tuple[float, float, float, bool], ...]
    features: tuple[SynopticFeature, ...]
    schema_version: int = 2
    base_v3_clouds: tuple[CloudLayerTemplate, ...] = ()


# ==================== Shared Legacy v2 Helpers ====================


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


# ==================== Schema v3 Rich Cloud-Type Helpers ====================


def cl(
    base_m: float,
    top_m: float,
    cov: float,
    cloud_type: str,
    *,
    density: float | None = None,
    cell_km: float | None = None,
    align_deg: float | None = None,
) -> CloudLayerTemplate:
    return CloudLayerTemplate(base_m, top_m, cov, cloud_type, density, cell_km, align_deg)


def v3_region(
    name: str,
    lat: float,
    lon: float,
    station: str,
    inner: float,
    outer: float,
    clouds: tuple[CloudLayerTemplate, ...],
    *,
    weight: float = 1.2,
    temp_delta: float = 0.0,
    wind_scale: float = 0.95,
    wind_add: float = 0.0,
    wind_dir: float | None = None,
    turb: float = 0.20,
    vis: float = 32.0,
    fog_top: float | None = 2200.0,
    precip_kind: str = "none",
    precip_int: float = 0.0,
    thunder: float = 0.0,
    use_p90: bool = False,
) -> SynopticFeature:
    return SynopticFeature(
        name=name, lat=lat, lon=lon, inner_km=inner, outer_km=outer, weight=weight,
        station_ref=station, temp_delta_c=temp_delta, wind_scale=wind_scale, wind_add_ms=wind_add,
        wind_dir_override=wind_dir, turbulence=turb, visibility_km=vis, fog_top_msl_m=fog_top,
        precip_kind=precip_kind, precip_intensity=precip_int, thunderstorm=thunder,
        use_p90_wind=use_p90, v3_clouds=clouds,
    )


def v3_med_anchors(
    temp_delta: float = 0.6,
    vis_west: float = 68.0,
    vis_east: float = 78.0,
    wind_scale: float = 0.82,
    wind_dir: float | None = None,
) -> list[SynopticFeature]:
    return [
        v3_region(
            "iberia-clear-ridge", 40.2, -3.9, "madrid", 220, 560,
            (cl(8200, 9600, 0.16, "cirrus"),),
            weight=1.0, temp_delta=temp_delta, wind_scale=wind_scale, wind_dir=wind_dir,
            turb=0.08, vis=vis_west, fog_top=2500,
        ),
        v3_region(
            "tyrrhenian-humilis", 41.6, 12.6, "rome", 210, 530,
            (cl(1650, 2350, 0.20, "cumulus-humilis"),),
            weight=1.0, temp_delta=temp_delta, wind_scale=wind_scale, wind_dir=wind_dir,
            turb=0.10, vis=vis_west + 4.0, fog_top=2500,
        ),
        v3_region(
            "tunis-med-ridge", 36.7, 10.2, "tunis", 220, 560,
            (cl(8600, 9900, 0.12, "cirrus"),),
            weight=1.1, temp_delta=temp_delta + 0.5, wind_scale=wind_scale,
            turb=0.09, vis=vis_east, fog_top=2600,
        ),
        v3_region(
            "libya-aegean-bright", 34.6, 21.8, "benghazi", 270, 660,
            (cl(8800, 10000, 0.08, "cirrus"),),
            weight=1.1, temp_delta=temp_delta + 1.0, wind_scale=wind_scale,
            turb=0.08, vis=vis_east + 5.0, fog_top=2800,
        ),
    ]


def v3_north_clear_anchors(
    temp_delta: float = -0.6,
    vis: float = 64.0,
    wind_scale: float = 0.72,
    wind_dir: float = 45.0,
) -> list[SynopticFeature]:
    return [
        v3_region(
            "uk-channel-bright-ridge", 51.0, -1.0, "london", 200, 520,
            (cl(1400, 2100, 0.22, "cumulus-humilis"), cl(7800, 9100, 0.14, "cirrus")),
            weight=1.05, temp_delta=temp_delta, wind_scale=wind_scale, wind_dir=wind_dir,
            turb=0.10, vis=vis - 4.0, fog_top=2200,
        ),
        v3_region(
            "berlin-warsaw-fair-high", 52.4, 16.4, "berlin", 250, 640,
            (cl(1700, 2400, 0.16, "cumulus-humilis"), cl(8200, 9500, 0.16, "cirrus")),
            weight=1.1, temp_delta=temp_delta - 0.5, wind_scale=wind_scale * 0.9, wind_dir=wind_dir + 10.0,
            turb=0.08, vis=vis + 6.0, fog_top=2300,
        ),
        v3_region(
            "scandinavia-clear-north", 60.0, 9.6, "oslo", 230, 580,
            (cl(8400, 9600, 0.14, "cirrus"),),
            weight=1.05, temp_delta=temp_delta - 1.0, wind_scale=wind_scale * 0.85, wind_dir=wind_dir - 15.0,
            turb=0.08, vis=vis + 8.0, fog_top=2200,
        ),
    ]


def _serialize_v3_layer(layer: CloudLayerTemplate) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "baseMslM": round1(layer.base_msl_m),
        "topMslM": round1(layer.top_msl_m),
        "coverage": round2(clamp(layer.coverage, 0.0, 1.0)),
        "type": layer.cloud_type,
    }
    if layer.density is not None:
        obj["density"] = round2(layer.density)
    if layer.cell_size_km is not None:
        obj["cellSizeKm"] = round2(layer.cell_size_km)
    if layer.alignment_deg is not None:
        obj["alignmentDeg"] = normalize_deg(layer.alignment_deg)
    return obj


def build_preset_json(template: MonthlyPresetTemplate, snapshot: dict[str, Any]) -> dict[str, Any]:
    month_key = f"{template.month:02d}"
    stations = snapshot["stations"]
    is_v3 = template.schema_version >= 3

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

    if is_v3 and template.base_v3_clouds:
        base_clouds = [_serialize_v3_layer(c) for c in template.base_v3_clouds if c.coverage > 0.0]
    else:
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

        turb = round2(clamp(feat.turbulence, 0.02, 0.95))
        turb_floor = round2(clamp(turb * 0.14, 0.0, turb))
        grad_h = round1(clamp(240.0 + wind_speed * 14.0, 220.0, 620.0))
        turb_scale_h = round1(clamp(120.0 + turb * 160.0, 110.0, 280.0))

        cloud_layers: list[dict[str, Any]] = []
        if is_v3 and feat.v3_clouds:
            for layer in feat.v3_clouds:
                if layer.coverage > 0.0:
                    cloud_layers.append(_serialize_v3_layer(layer))
        else:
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
        "version": template.schema_version,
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


def validate_preset_dict(data: dict[str, Any], expected_file_stem: str) -> None:
    assert data["version"] in (2, 3), f"{expected_file_stem}: unexpected schema version {data['version']}"
    assert data["name"] == expected_file_stem
    assert len(data["name"]) <= MAX_PRESET_SLUG_LEN, (
        f"{expected_file_stem}: slug length {len(data['name'])} > {MAX_PRESET_SLUG_LEN}"
    )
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

    def check_layers(layers: list[dict[str, Any]], label: str) -> None:
        if data["version"] >= 3:
            assert len(layers) <= 6, f"{label}: v3 allows at most 6 cloud layers (got {len(layers)})"
        for cl_obj in layers:
            assert 0.0 <= cl_obj["baseMslM"] <= cl_obj["topMslM"], f"{label}: invalid base/top"
            assert 0.0 <= cl_obj["coverage"] <= 1.0, f"{label}: invalid coverage"
            if "type" in cl_obj:
                assert data["version"] >= 3, f"{label}: 'type' requires version 3"
                assert cl_obj["type"] in ALL_CLOUD_TYPES, f"{label}: unknown cloud type {cl_obj['type']}"
                assert "isStormCell" not in cl_obj, f"{label}: omit isStormCell when type is set"

    check_layers(data["cloudLayers"], f"{expected_file_stem}.base")
    regions = data["regions"]
    assert isinstance(regions, list) and 12 <= len(regions) <= MAX_REGIONS, (
        f"{expected_file_stem}: expected 12..{MAX_REGIONS} regions, got {len(regions)}"
    )
    seen_names: set[str] = set()
    temps: list[float] = []
    winds: list[float] = []
    vis_list: list[float] = []
    for r in regions:
        assert r["name"] and r["name"] not in seen_names, f"{expected_file_stem}: duplicate region {r['name']}"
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
        check_layers(r["cloudLayers"], f"{expected_file_stem}.{r['name']}")
        temps.append(r["surfaceTemperatureOffsetC"])
        winds.append(r["surfaceWindSpeedMs"])
        vis_list.append(r["visibilityKm"])

    assert max(temps) - min(temps) >= 4.0, f"{expected_file_stem}: insufficient temperature contrast"
    assert max(winds) - min(winds) >= 2.0, f"{expected_file_stem}: insufficient wind contrast"
    assert max(vis_list) - min(vis_list) >= 12.0, f"{expected_file_stem}: insufficient visibility contrast"
