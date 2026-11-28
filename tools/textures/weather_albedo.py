#!/usr/bin/env python3
"""Apply restrained, deterministic weathering to a baked aircraft albedo in place.

Paint fading and grime are low-amplitude multiplicative noise; the baked scheme
keeps its colours and edges. Chips are left out on purpose: at atlas scale they
read as noise, not wear.

Usage:
    python3 tools/textures/weather_albedo.py <albedo.png> [--seed 7] [--amount 0.06]
"""

from __future__ import annotations

import argparse

import numpy as np
from PIL import Image

from texture_common import anisotropic_noise, periodic_noise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("albedo")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--amount", type=float, default=0.06)
    args = parser.parse_args()

    image = Image.open(args.albedo).convert("RGB")
    size = image.width
    rng = np.random.default_rng(args.seed)
    work = 1024
    blotch = periodic_noise(work, work / 60.0, rng)
    streak = anisotropic_noise(work, work / 30.0, work / 300.0, rng)
    factor = 1.0 + args.amount * (blotch - 0.5) * 2.0 - 0.5 * args.amount * streak
    factor_image = Image.fromarray(((factor - 0.8) / 0.4 * 255).clip(0, 255).astype(np.uint8))
    factor = np.asarray(factor_image.resize((size, image.height), Image.Resampling.BICUBIC),
                        np.float32) / 255.0 * 0.4 + 0.8
    pixels = np.asarray(image, np.float32) * factor[..., None]
    Image.fromarray(pixels.clip(0, 255).astype(np.uint8)).save(args.albedo)
    print(f"weathered {args.albedo}")


if __name__ == "__main__":
    main()
