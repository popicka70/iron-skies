#!/usr/bin/env python3
"""Writes the small climate table of the weather generator (spec 0085).

Input:  data/weather/era5_europe_monthly_climatology.json (Open-Meteo / ERA5, CC BY 4.0)
Output: game/assets/weather/climate/stations.json

Use --check to compare without writing.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data/weather/era5_europe_monthly_climatology.json"
TARGET = ROOT / "game/assets/weather/climate/stations.json"


def build(climatology: dict) -> str:
    rows = []
    for key, station in climatology["stations"].items():
        months = [station["monthly"][f"{m:02d}"] for m in range(1, 13)]
        rows.append({
            "id": key,
            "zone": station["zone"],
            "latDeg": station["latDeg"],
            "lonDeg": station["lonDeg"],
            "elevationM": station["elevationM"],
            "seaLevelTempC": [round(m["seaLevelTempC"], 1) for m in months],
            "windSpeedMs": [round(m["windSpeedMeanMs"], 1) for m in months],
            "windFromDeg": [round(m["windDirectionDeg"]) for m in months],
            "cloudCover": [m["cloudCoverFrac"] for m in months],
            # A day with both counts twice in the source; one minus the product removes most of that.
            "wetDays": [round(1 - (1 - m["rainDaysFrac"]) * (1 - m["snowDaysFrac"]), 2) for m in months],
            "stormDays": [m["stormDaysFrac"] for m in months],
            "humidity": [m["humidityFrac"] for m in months],
        })
    lines = ",\n".join("    " + json.dumps(row, separators=(", ", ": ")) for row in rows)
    source = f"{climatology['attribution']}, {climatology['period']}; made by tools/build_weather_climate.py"
    return '{\n  "source": ' + json.dumps(source) + ',\n  "stations": [\n' + lines + "\n  ]\n}\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = build(json.loads(SOURCE.read_text(encoding="utf-8")))
    if args.check:
        same = TARGET.exists() and TARGET.read_text(encoding="utf-8") == text
        print("OK" if same else f"{TARGET} is out of date; run tools/build_weather_climate.py")
        return 0 if same else 1
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text, encoding="utf-8")
    print(f"wrote {TARGET.relative_to(ROOT)} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
