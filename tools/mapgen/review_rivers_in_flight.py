#!/usr/bin/env python3
"""Capture matched cockpit or exterior river views with telemetry."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from rasterio.warp import transform

from structures_common import CRS, ORIGIN_EASTING, ORIGIN_NORTHING, ROOT

SMALL_ROUTES = {
    "orne-caen": ((-0.372, 49.162), (-0.343, 49.191)),
    "saint-quentin": ((3.270, 49.817), (3.275, 49.860)),
}

# Start and bearing of the existing deterministic AGL fly-through.
ROUTES = {
    "seine": ((2.28, 48.91), (1.09, 49.435)),
    "rhine": ((6.99, 50.902), (6.81, 51.07)),
    "thames": ((-0.090, 51.498), (0.32, 51.52)),
    "loire": ((0.79, 47.411), (0.25, 47.296)),
    "loire-clear": ((0.79, 47.411), (0.25, 47.46)),
    "meuse": ((4.816, 50.135), (4.927, 50.22)),
    **SMALL_ROUTES,
}
NEAR_ROUTES = {
    "rouen": ((1.132, 49.432), (1.02, 49.445)),
    "rhine": ((6.99, 50.902), (6.81, 51.07)),
    "tower-bridge": ((-0.100, 51.5105), (-0.052, 51.5008)),
    "loire-bars": ((0.878, 47.396), (0.810, 47.400)),
    **SMALL_ROUTES,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--project", type=Path, default=ROOT / "game")
    parser.add_argument("--route", action="append")
    parser.add_argument("--altitude", type=int, action="append")
    parser.add_argument("--exterior", action="store_true", help="150/300 m chase and 1,000 m look-down")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, XDG_DATA_HOME=str(output / "user-data"))
    routes = NEAR_ROUTES if args.exterior else ROUTES
    altitudes = (150, 300, 1000) if args.exterior else (300, 1000, 3000)
    if any(route not in routes for route in args.route or ()) or any(
            altitude not in altitudes for altitude in args.altitude or ()):
        parser.error(f"routes: {', '.join(routes)}; altitudes: {altitudes}")
    for route in args.route or routes:
        start, target = routes[route]
        x, y = transform("EPSG:4326", CRS, [start[0], target[0]], [start[1], target[1]])
        points = [[e - ORIGIN_EASTING, n - ORIGIN_NORTHING] for e, n in zip(x, y)]
        for altitude in args.altitude or altitudes:
            stem = output / f"{route}-{altitude}"
            path = stem.with_suffix(".json")
            screenshot = stem.with_suffix(".png")
            screenshot.unlink(missing_ok=True)
            path.write_text(json.dumps({
                "theatre": "europe-1944", "agl_m": altitude, "speed_ms": 120,
                "paths": [{"name": route, "points": points}],
            }))
            camera = (["--camera", "cockpit", "--lock-cockpit-look", "--look-pitch", "-0.14"]
                      if not args.exterior else
                      ["--chase-distance", "24", "--chase-pitch", "85" if altitude == 1000 else "27"])
            subprocess.run(["pgrep", "-fa", r"^([^ ]*/)?godot.*europe-1944"], check=False)
            with stem.with_suffix(".log").open("w") as log:
                subprocess.run([
                    "flock", "/tmp/iron-skies-gpu.lock", "timeout", "180", "godot",
                    "--path", str(args.project.resolve()), "--resolution", "1280x720",
                    "--disable-vsync",
                    "scenes/Main.tscn", "--", "--no-fullscreen", "--theatre", "europe-1944",
                    "--structures-test", str(path), "--start-location", "airfield",
                    *camera,
                    "--no-hud", "--telemetry", "--screenshot", str(screenshot),
                    "--screenshot-delay", "12",
                ], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
            if not screenshot.is_file():
                raise RuntimeError(f"No screenshot written; see {stem.with_suffix('.log')}")


if __name__ == "__main__":
    main()
