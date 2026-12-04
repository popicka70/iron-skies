#!/usr/bin/env python3
"""Per-pixel difference between the merge-on and --no-merge gallery renders
(spec 0011 W2-09 rework defect 3: visual equivalence must be proven by numbers).

Usage: python3 tools/merge_pixel_diff.py <merge-dir> <nomerge-dir>

For every <aircraft>_<view>.png present in both dirs, reports the mean absolute
difference (0-255) and the fraction of pixels differing by more than 8/255.
"""
import os
import sys

import numpy as np
from PIL import Image


def main() -> int:
    merge_dir, nomerge_dir = sys.argv[1], sys.argv[2]
    names = sorted(n for n in os.listdir(merge_dir) if n.endswith(".png"))
    if not names:
        print("no images in", merge_dir)
        return 1
    worst_mean = 0.0
    worst_frac = 0.0
    for name in names:
        other = os.path.join(nomerge_dir, name)
        if not os.path.exists(other):
            print(f"{name}: MISSING in {nomerge_dir}")
            continue
        a = np.asarray(Image.open(os.path.join(merge_dir, name)).convert("RGB"),
                       dtype=np.int16)
        b = np.asarray(Image.open(other).convert("RGB"), dtype=np.int16)
        if a.shape != b.shape:
            print(f"{name}: SIZE MISMATCH {a.shape} vs {b.shape}")
            continue
        diff = np.abs(a - b)
        mean = float(diff.mean())
        frac = float((diff.max(axis=2) > 8).mean())
        worst_mean = max(worst_mean, mean)
        worst_frac = max(worst_frac, frac)
        print(f"{name}: meanAbsDiff={mean:.4f} frac>8/255={frac * 100:.4f}%")
    print(f"WORST: meanAbsDiff={worst_mean:.4f} frac>8/255={worst_frac * 100:.4f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())