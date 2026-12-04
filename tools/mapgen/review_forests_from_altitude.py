#!/usr/bin/env python3
"""Capture matched forest detail A/B views and per-run render telemetry."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from rasterio.warp import transform

from structures_common import CRS, ORIGIN_EASTING, ORIGIN_NORTHING, ROOT


ROUTES = {
    "ardennes": ((4.823, 50.142), (4.950, 50.210)),
    "black-forest": ((8.126, 48.513), (8.240, 48.535)),
    "fontainebleau": ((2.625, 48.401), (2.711, 48.461)),
    "normandy": ((-0.626, 48.947), (-0.713, 48.971)),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--site", action="append", choices=ROUTES)
    parser.add_argument("--agl", action="append", type=int,
                        choices=(150, 600, 1000, 2000, 3000, 4000))
    parser.add_argument("--camera", action="append", choices=("chase", "cockpit"))
    parser.add_argument("--sun", action="append", choices=("high", "low"))
    args = parser.parse_args()
    output = args.output.resolve()
    env = dict(os.environ, XDG_DATA_HOME=str(output / "user-data"))
    before, after = output / "before", output / "after"
    before.mkdir(parents=True, exist_ok=True)
    after.mkdir(parents=True, exist_ok=True)

    for site in args.site or ROUTES:
        start, target = ROUTES[site]
        x, y = transform("EPSG:4326", CRS, [start[0], target[0]], [start[1], target[1]])
        points = [[e - ORIGIN_EASTING, n - ORIGIN_NORTHING] for e, n in zip(x, y)]
        for agl in args.agl or (150, 600, 1000, 2000, 4000):
            route = output / f"{site}-{agl}.json"
            route.write_text(json.dumps({
                "theatre": "europe-1944", "agl_m": agl, "speed_ms": 120,
                "paths": [{"name": site, "points": points}],
            }))
            for camera in args.camera or ("chase", "cockpit"):
                view = (["--camera", "cockpit", "--lock-cockpit-look", "--look-pitch", "-0.29"]
                        if camera == "cockpit" else
                        ["--chase-distance", "30", "--chase-pitch", "35"])
                for sun in args.sun or ("high", "low"):
                    name = f"{site}-{agl}-{camera}-{sun}"
                    for directory, extra in ((before, ["--no-forest-detail"]), (after, [])):
                        screenshot = directory / f"{name}.png"
                        if screenshot.exists():
                            continue
                        print(f"{directory.name}/{name}", flush=True)
                        subprocess.run(["pgrep", "-fa", r"^([^ ]*/)?godot.*europe-1944"], check=False)
                        with (directory / f"{name}.log").open("w") as log:
                            subprocess.run([
                                "flock", "/tmp/iron-skies-gpu.lock", "timeout", "180", "godot",
                                "--path", "game", "--resolution", "1280x720", "--disable-vsync",
                                "scenes/Main.tscn", "--", "--no-fullscreen",
                                "--theatre", "europe-1944", "--start-location", "airfield",
                                "--forests-test", str(route), "--no-hud", "--telemetry",
                                "--sun-elevation", "62" if sun == "high" else "15",
                                *view, *extra, "--screenshot", str(screenshot),
                                "--screenshot-delay", "10",
                            ], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
                        if not screenshot.is_file():
                            raise RuntimeError(f"No screenshot written for {directory.name}/{name}")


if __name__ == "__main__":
    main()
