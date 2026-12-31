#!/usr/bin/env python3
"""Crop the pinned PROJ-data NGA EGM2008 grid to the Europe theatre plus one node."""

import argparse
import gzip
import hashlib
import tomllib
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parents[1]
SOURCE_HASH = "4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tiff", type=Path, help="https://cdn.proj.org/us_nga_egm08_25.tif")
    parser.add_argument("--theatre", default="europe-1944", help="theatre directory under theatres/")
    parser.add_argument("--output", type=Path, default=None, help="override output .gz path")
    args = parser.parse_args()
    if hashlib.sha256(args.tiff.read_bytes()).hexdigest() != SOURCE_HASH:
        parser.error("unexpected SHA-256 for PROJ-data source")
    theatre = tomllib.loads((ROOT / "theatres" / args.theatre / "theatre.toml").read_text())
    geodesy = theatre["geodesy"]
    b = geodesy.get("geoid_bounds", geodesy["bounds"])
    west, east = int((b["west"] + 180) * 24) - 1, int((b["east"] + 180) * 24) + 1
    north, south = int((90 - b["north"]) * 24) - 1, int((90 - b["south"]) * 24) + 1
    with rasterio.open(args.tiff) as source:
        data = source.read(1, window=Window(west, north, east - west + 1, south - north + 1))
    cm = np.rint(data.astype(np.float64) * 100).astype("<i2")
    # Store the first sample of each row, then signed successive centimetre differences.
    cm[:, 1:] = np.diff(cm, axis=1)
    payload = cm.tobytes()
    if args.output is not None:
        output = args.output
    else:
        slug = args.theatre.split("-")[0]
        output = ROOT / f"game/assets/geodesy/egm2008-{slug}.gz"
    output.parent.mkdir(exist_ok=True)
    output.write_bytes(gzip.compress(payload, compresslevel=9, mtime=0))
    print(f"{output}: {output.stat().st_size} bytes; grid {cm.shape[1]}x{cm.shape[0]}; "
          f"bounds W={b['west']} S={b['south']} E={b['east']} N={b['north']}; "
          f"payload SHA-256 {hashlib.sha256(payload).hexdigest()}")


if __name__ == "__main__":
    main()
