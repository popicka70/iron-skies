#!/usr/bin/env python3
"""Generate the estimated Mosquito FB VI polar; see the bundle's validation.md."""

import csv
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "game/assets/aircraft/mosquito-fb6/aero.csv"
ASPECT_RATIO = 16.51 ** 2 / 42.18
STALL_DEG = 15
CL_MAX = 1.063


def main():
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["alpha_deg", "cl", "cd", "cm"])
        for alpha in range(-10, 31):
            rad = math.radians(alpha)
            separated = max(0, alpha - STALL_DEG)
            if separated:
                cl = CL_MAX + (0.78 - CL_MAX) * separated / 15
            elif alpha > 9:
                t = (alpha - 9) / (STALL_DEG - 9)
                cl9 = 0.16 + 4.85 * math.radians(9)
                cl = CL_MAX - (CL_MAX - cl9) * (1 - t) ** 3
            else:
                cl = 0.16 + 4.85 * rad
            cd = 0.0205 + cl * cl / (math.pi * 0.82 * ASPECT_RATIO) + 0.0015 * separated ** 2
            cm = 0.03 - 0.58 * rad
            writer.writerow([alpha, f"{cl:.4f}", f"{cd:.5f}", f"{cm:.4f}"])


if __name__ == "__main__":
    main()
