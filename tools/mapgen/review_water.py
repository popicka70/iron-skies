#!/usr/bin/env python3
"""Capture matched European water views (run from a built worktree)."""
import argparse
import os
from pathlib import Path
import re
import subprocess

from PIL import Image, ImageDraw
from rasterio.warp import transform

from structures_common import CRS, ORIGIN_EASTING, ORIGIN_NORTHING, ROOT

SITES = {
    "paris": (2.346, 48.853),
    "rouen": (1.090, 49.435),
    "london": (-0.075, 51.507),
    "cologne": (6.969, 50.938),
    "wroclaw": (17.043, 51.115),
    "szczecin": (14.566, 53.423),
    "vistula": (18.610, 53.010),  # Torun, within the pinned Polish extracts
}
TIGHT_NORTH_OFFSETS = {"paris": 220, "rouen": 350, "london": -220, "vistula": -380}


def parse_point(value):
    """``name:lon:lat`` for a review site outside the built-in list."""
    fields = value.split(":")
    if len(fields) != 3:
        raise argparse.ArgumentTypeError(
            f"{value!r} is not name:lon:lat")
    name = fields[0].strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        raise argparse.ArgumentTypeError(
            f"{name!r} must be letters, digits, dot, dash or underscore")
    try:
        lon, lat = float(fields[1]), float(fields[2])
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"{value!r}: {error}") from error
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise argparse.ArgumentTypeError(f"{value!r}: coordinates out of range")
    return name, lon, lat


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--site", choices=SITES, action="append")
    parser.add_argument("--point", type=parse_point, action="append", default=[],
                        metavar="NAME:LON:LAT",
                        help="add a review site on a major river")
    parser.add_argument("--project", type=Path, default=ROOT / "game")
    parser.add_argument("--at-altitude", action="store_true",
                        help="close-to-vertical chase view at the aircraft altitude, not top camera +700 m")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    running = subprocess.run(["pgrep", "-fa", "godot.*europe-1944"],
                             check=False, capture_output=True, text=True)
    for line in running.stdout.splitlines():
        if " godot --path " in line:
            print(line[:200], flush=True)
    env = dict(os.environ, XDG_DATA_HOME=str(output / "user-data"))
    sites = {site: SITES[site] for site in args.site or ()}
    sites.update({name: (lon, lat) for name, lon, lat in args.point})
    if not sites:
        sites = dict(SITES)
    for site, (lon, lat) in sites.items():
        final = output / f"{site}.jpg"
        if final.exists():
            continue
        x, y = transform("EPSG:4326", CRS, [lon], [lat])
        sheet = Image.new("RGB", (1100, 340))
        for column, altitude in enumerate((300, 1500)):
            stem = output / f"{site}-{altitude}"
            raw = stem.with_suffix(".png")
            # The stock air start flies north at about 120 m/s. Lead the target
            # by the nine-second settling flight when using the tight camera.
            north = y[0] - ORIGIN_NORTHING
            if args.at_altitude:
                north += TIGHT_NORTH_OFFSETS.get(site, 0) - 1080
            view = (["--chase-distance", "8", "--chase-pitch", "85"]
                    if args.at_altitude else ["--camera", "top"])
            with stem.with_suffix(".log").open("w") as log:
                subprocess.run([
                    "flock", "/tmp/iron-skies-gpu.lock", "timeout", "160", "godot",
                    "--path", str(args.project.resolve()), "--resolution", "1280x720",
                    "scenes/Main.tscn", "--", "--theatre", "europe-1944",
                    "--air-start", "--spawn-east", f"{x[0] - ORIGIN_EASTING:.3f}",
                    "--spawn-north", f"{north:.3f}",
                    "--altitude", str(altitude), *view, "--no-hud",
                    "--telemetry", "--screenshot", str(raw), "--screenshot-delay", "9",
                ], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
            with Image.open(raw) as image:
                sheet.paste(image.resize((550, 309), Image.Resampling.LANCZOS),
                            (column * 550, 0))
            raw.unlink()
            ImageDraw.Draw(sheet).text((column * 550 + 10, 318),
                                      f"{site} / {altitude} m spawn", fill="white")
        sheet.save(final, quality=86)


if __name__ == "__main__":
    main()
