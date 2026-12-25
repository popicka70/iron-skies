#!/usr/bin/env python3
"""Build Iron Skies' 96 monthly continental European weather presets (8/month) from Open-Meteo ERA5 climatology.

Data source:
    Open-Meteo Historical Weather API (Copernicus ERA5 reanalysis), licensed under CC BY 4.0.
    Every HTTP request sends the anonymous repo User-Agent with zero personal data.

Usage:
    # Fetch real 5-year ERA5 monthly climatology and save compact snapshot JSON:
    python3 tools/build_monthly_weather_presets.py --fetch-era5

    # Generate all 96 continental presets deterministically from the committed snapshot:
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
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

from weather_presets import (  # noqa: E402
    ALL_CLOUD_TYPES,
    ISA_LAPSE_C_PER_M,
    PRESETS_PER_MONTH,
    STATIONS,
    TOTAL_MONTHLY_PRESETS,
    StationSpec,
    build_preset_json,
    circular_mean_deg,
    clamp,
    make_all_monthly_templates,
    percentile,
    round1,
    round2,
    validate_preset_dict,
)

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
        print(
            f"[era5] Fetching batch {start // batch_size + 1}/{(len(STATIONS) + batch_size - 1) // batch_size}: {names}..."
        )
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


def generate_all_presets(snapshot: dict[str, Any], out_dir: Path = MONTHLY_OUT_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    templates = make_all_monthly_templates()
    expected_files: set[str] = set()
    written: list[Path] = []
    for tpl in templates:
        data = build_preset_json(tpl, snapshot)
        path = out_dir / f"{tpl.slug}.json"
        expected_files.add(path.name)
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        path.write_text(text, encoding="utf-8")
        written.append(path)

    for existing in sorted(out_dir.glob("*.json")):
        if existing.name not in expected_files:
            existing.unlink()

    return written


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

    for st in STATIONS:
        jan_t = stations[st.id]["monthly"]["01"]["tempMeanC"]
        jul_t = stations[st.id]["monthly"]["07"]["tempMeanC"]
        assert jul_t > jan_t + 6.0, f"{st.id}: expected July ({jul_t}) warmer than Jan ({jan_t})"

    templates = make_all_monthly_templates()
    assert len(templates) == TOTAL_MONTHLY_PRESETS, (
        f"Expected {TOTAL_MONTHLY_PRESETS} templates, got {len(templates)}"
    )
    by_month: dict[int, int] = {m: 0 for m in range(1, 13)}
    seen_slugs: set[str] = set()
    used_cloud_types: set[str] = set()
    for tpl in templates:
        assert tpl.slug not in seen_slugs, f"Duplicate slug {tpl.slug}"
        seen_slugs.add(tpl.slug)
        by_month[tpl.month] += 1
        generated = build_preset_json(tpl, snapshot)
        validate_preset_dict(generated, tpl.slug)
        for cl_obj in generated["cloudLayers"]:
            if "type" in cl_obj:
                used_cloud_types.add(cl_obj["type"])
        for reg in generated["regions"]:
            for cl_obj in reg["cloudLayers"]:
                if "type" in cl_obj:
                    used_cloud_types.add(cl_obj["type"])
        disk_path = MONTHLY_OUT_DIR / f"{tpl.slug}.json"
        assert disk_path.exists(), f"Missing generated preset on disk: {disk_path}"
        on_disk = json.loads(disk_path.read_text(encoding="utf-8"))
        assert on_disk == generated, f"Preset on disk drifted from deterministic generator: {disk_path}"

    for m in range(1, 13):
        assert by_month[m] == PRESETS_PER_MONTH, (
            f"Month {m:02d} has {by_month[m]} presets (expected {PRESETS_PER_MONTH})"
        )

    missing_types = sorted(ALL_CLOUD_TYPES - used_cloud_types)
    assert not missing_types, f"Expanded presets did not cover all 18 cloud types: missing {missing_types}"

    assert "@" not in USER_AGENT
    assert "IronSkies-reference-fetch/1.0" in USER_AGENT

    print(
        f"PASS: ERA5 snapshot ({len(STATIONS)} stations x 12 months, {snapshot['period']}) "
        f"and all {TOTAL_MONTHLY_PRESETS} monthly continental presets ({PRESETS_PER_MONTH}/month, "
        f"{len(used_cloud_types)}/{len(ALL_CLOUD_TYPES)} cloud types) verified deterministically."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build monthly continental weather presets from ERA5 climatology.")
    parser.add_argument(
        "--fetch-era5", action="store_true", help="Fetch fresh ERA5 climatology via anonymous Open-Meteo API."
    )
    parser.add_argument(
        "--generate", action="store_true", help=f"Generate all {TOTAL_MONTHLY_PRESETS} monthly presets from snapshot."
    )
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
