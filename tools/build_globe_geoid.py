#!/usr/bin/env python3
"""Crop the pinned PROJ-data NGA EGM2008 grid or build the lossless global 2.5' grid."""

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
GLOBAL_WIDTH = 8640
GLOBAL_HEIGHT = 4321


def encode_global_2d_cross_i8(data: np.ndarray) -> bytes:
    """Losslessly encode a 2.5' geoid grid (metres) as <i2 seed + int8 2D-cross cm residuals."""
    if data.ndim != 2:
        raise ValueError(f"expected 2D array, got shape {data.shape}")
    if np.isnan(data).any():
        raise ValueError("global geoid grid contains NaN samples")
    cm = np.rint(data.astype(np.float64) * 100.0).astype(np.int32)
    d2 = np.empty_like(cm)
    d2[0, 0] = cm[0, 0]
    d2[0, 1:] = cm[0, 1:] - cm[0, :-1]
    d2[1:, 0] = cm[1:, 0] - cm[:-1, 0]
    d2[1:, 1:] = cm[1:, 1:] - cm[1:, :-1] - cm[:-1, 1:] + cm[:-1, :-1]
    seed = int(d2[0, 0])
    if not (-32768 <= seed <= 32767):
        raise ValueError(f"seed value {seed} overflows int16")
    residuals = d2.copy()
    residuals[0, 0] = 0
    rmin, rmax = int(residuals.min()), int(residuals.max())
    if rmin < -128 or rmax > 127:
        raise ValueError(f"2D-cross residuals [{rmin}, {rmax}] overflow int8")
    return np.asarray([seed], dtype="<i2").tobytes() + residuals.astype(np.int8).tobytes()


def decode_global_2d_cross_i8(payload: bytes, width: int = GLOBAL_WIDTH, height: int = GLOBAL_HEIGHT) -> np.ndarray:
    """Decode encode_global_2d_cross_i8 back to signed int16 centimetres (height, width)."""
    expected = 2 + width * height
    if len(payload) != expected:
        raise ValueError(f"unexpected global geoid payload size {len(payload)} (expected {expected})")
    seed = int(np.frombuffer(payload, dtype="<i2", count=1)[0])
    residuals = np.frombuffer(payload, dtype=np.int8, offset=2).reshape(height, width).astype(np.int32)
    if residuals[0, 0] != 0:
        raise ValueError(f"expected zero sentinel at [0, 0], got {residuals[0, 0]}")
    residuals = residuals.copy()
    residuals[0, 0] = seed
    # Inverse of 2D cross-difference is sequential row + col cumulative sum.
    cm = np.cumsum(np.cumsum(residuals, axis=1, dtype=np.int32), axis=0, dtype=np.int32)
    if cm.min() < -32768 or cm.max() > 32767:
        raise ValueError("decoded global geoid overflows int16")
    return cm.astype("<i2")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tiff", type=Path, help="https://cdn.proj.org/us_nga_egm08_25.tif")
    parser.add_argument("--theatre", default="europe-1944", help="theatre directory under theatres/")
    parser.add_argument("--global", dest="is_global", action="store_true",
                        help="build full periodic 8640x4321 global grid (lossless 2D-cross int8 cm)")
    parser.add_argument("--output", type=Path, default=None, help="override output .gz path")
    args = parser.parse_args()
    if hashlib.sha256(args.tiff.read_bytes()).hexdigest() != SOURCE_HASH:
        parser.error("unexpected SHA-256 for PROJ-data source")

    if args.is_global:
        with rasterio.open(args.tiff) as source:
            data = source.read(1)
        if data.shape != (GLOBAL_HEIGHT, GLOBAL_WIDTH):
            parser.error(f"expected global shape ({GLOBAL_HEIGHT}, {GLOBAL_WIDTH}), got {data.shape}")
        payload = encode_global_2d_cross_i8(data)
        output = args.output if args.output is not None else ROOT / "game/assets/geodesy/egm2008-global.gz"
        output.parent.mkdir(parents=True, exist_ok=True)
        compressed = gzip.compress(payload, compresslevel=9, mtime=0)
        output.write_bytes(compressed)
        print(f"{output}: {len(compressed)} bytes; grid {GLOBAL_WIDTH}x{GLOBAL_HEIGHT}; "
              f"bounds W=-180 S=-90 E=180 N=90 (periodic); "
              f"gz SHA-256 {hashlib.sha256(compressed).hexdigest()}; "
              f"payload SHA-256 {hashlib.sha256(payload).hexdigest()}")
        return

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
