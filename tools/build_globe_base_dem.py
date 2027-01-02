#!/usr/bin/env python3
"""Build the compact global ETOPO1 1/6-degree coarse base DEM fallback (spec 0190)."""

from __future__ import annotations

import argparse
import gzip
import hashlib
from pathlib import Path

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]
WIDTH = 2160
HEIGHT = 1081
STRIDE = 10
DEFAULT_MIN_OCEAN_M = -100


def encode_base_dem(data: np.ndarray, min_ocean_m: int = DEFAULT_MIN_OCEAN_M) -> bytes:
    """Encode a (height, width) elevation grid (metres) as row-wise delta <i2."""
    if data.ndim != 2:
        raise ValueError(f"expected 2D array, got shape {data.shape}")
    clamped = np.maximum(np.rint(data.astype(np.float64)), min_ocean_m)
    if clamped.min() < -32768 or clamped.max() > 32767:
        raise ValueError("base DEM values overflow int16")
    i16 = clamped.astype("<i2")
    diffs = np.diff(i16.astype(np.int32), axis=1)
    if diffs.min() < -32768 or diffs.max() > 32767:
        raise ValueError(f"base DEM row deltas [{int(diffs.min())}, {int(diffs.max())}] overflow int16")
    encoded = i16.copy()
    encoded[:, 1:] = diffs.astype("<i2")
    return encoded.tobytes()


def decode_base_dem(payload: bytes, width: int = WIDTH, height: int = HEIGHT) -> np.ndarray:
    """Decode row-wise delta <i2 base DEM payload into signed int16 metres (height, width)."""
    expected = width * height * 2
    if len(payload) != expected:
        raise ValueError(f"unexpected base DEM payload size {len(payload)} (expected {expected})")
    encoded = np.frombuffer(payload, dtype="<i2").reshape(height, width)
    dem = np.cumsum(encoded, axis=1, dtype=np.int32)
    if dem.min() < -32768 or dem.max() > 32767:
        raise ValueError("decoded base DEM overflows int16")
    return dem.astype("<i2")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tiff", type=Path, help="NOAA ETOPO1_Ice_g_geotiff.tif")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "game/assets/geodesy/etopo1-global-coarse.gz",
        help="output .gz path",
    )
    parser.add_argument(
        "--min-ocean",
        type=int,
        default=DEFAULT_MIN_OCEAN_M,
        help="clamp seafloor depths below this elevation in metres (default: -100)",
    )
    args = parser.parse_args()

    source_sha = hashlib.sha256()
    with args.tiff.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            source_sha.update(chunk)

    with rasterio.open(args.tiff) as source:
        if source.width != WIDTH * STRIDE + 1 or source.height != (HEIGHT - 1) * STRIDE + 1:
            parser.error(
                f"expected ETOPO1 1-arcmin grid ({WIDTH * STRIDE + 1}x{(HEIGHT - 1) * STRIDE + 1}), "
                f"got {source.width}x{source.height}"
            )
        full = source.read(1)

    subsampled = full[::STRIDE, : WIDTH * STRIDE : STRIDE]
    if subsampled.shape != (HEIGHT, WIDTH):
        parser.error(f"unexpected subsampled shape {subsampled.shape}")

    payload = encode_base_dem(subsampled, min_ocean_m=args.min_ocean)
    compressed = gzip.compress(payload, compresslevel=9, mtime=0)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(compressed)
    print(
        f"{args.output}: {len(compressed)} bytes; grid {WIDTH}x{HEIGHT} (1/6 deg, periodic); "
        f"min_ocean={args.min_ocean}m; "
        f"source SHA-256 {source_sha.hexdigest()}; "
        f"gz SHA-256 {hashlib.sha256(compressed).hexdigest()}; "
        f"payload SHA-256 {hashlib.sha256(payload).hexdigest()}"
    )


if __name__ == "__main__":
    main()
