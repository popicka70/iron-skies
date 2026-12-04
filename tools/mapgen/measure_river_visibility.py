#!/usr/bin/env python3
"""Report projected channel widths and final-frame luma across a bank."""
import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image

EARTH_RADIUS = 6_371_000
# Bank widths from check_water_ortho.py, not a constant-width geometry assumption.
WIDTHS = {"seine": 156.3, "rhine": 350.6, "loire": 263.6, "thames": 293.4}


def projected_width(width, distance, height=3000, pixels=720, fov=72):
    focal = pixels / (2 * math.tan(math.radians(fov / 2)))
    drop = distance**2 / (2 * EARTH_RADIUS)
    ramp = min(1.0, max(0.0, (distance - 8000) / 8000))
    curvature = ramp * ramp * (3 - 2 * ramp)
    slant = math.hypot(distance, height + drop * curvature)
    curvature_slope = (distance * curvature / EARTH_RADIUS
                       + drop * 6 * ramp * (1 - ramp) / 8000)
    cosine = (height + drop * curvature - distance * curvature_slope) / (
        slant * math.hypot(1, curvature_slope))
    cosine = max(0, min(1, cosine))
    cross = width * focal / slant
    return cross, cross * cosine, 0.02 + 0.98 * (1 - cosine)**5


def luma_contrast(path, centre, land):
    with Image.open(path) as image:
        rgb = np.asarray(image.convert("RGB"))
    x, y = centre
    surface = rgb[y, x] @ [0.2126, 0.7152, 0.0722]
    samples = [rgb[y, x] @ [0.2126, 0.7152, 0.0722] for x, y in land]
    return surface - np.median(samples)


def pixel(value):
    try:
        x, y = map(int, value.split(","))
    except ValueError as error:
        raise argparse.ArgumentTypeError("pixel must be x,y") from error
    if not (0 <= x < 1280 and 0 <= y < 720):
        raise argparse.ArgumentTypeError("pixel must be inside the 1280×720 capture")
    return x, y


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, action="append", default=[])
    parser.add_argument("--river-pixel", type=pixel)
    parser.add_argument("--land-pixel", type=pixel, action="append", default=[])
    args = parser.parse_args()
    if args.image and (args.river_pixel is None or not args.land_pixel):
        parser.error("--image requires --river-pixel and at least one --land-pixel")
    for km in (10, 30, 40, 60):
        for river, width in WIDTHS.items():
            cross, radial, fresnel = projected_width(width, km * 1000)
            print(f"{river:6} {km:2} km {cross:.2f} px cross / {radial:.2f} px radial; F={fresnel:.3f}")
    for path in args.image:
        print(f"{path}: water minus land {luma_contrast(path, args.river_pixel, args.land_pixel):+.1f} luma/255")


if __name__ == "__main__":
    main()
