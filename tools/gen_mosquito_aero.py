#!/usr/bin/env python3
"""Generate the estimated Mosquito FB VI polar; see the bundle's validation.md."""

import csv
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "game/assets/aircraft/mosquito-fb6/aero.csv"
ASPECT_RATIO = 16.51 ** 2 / 42.18
STALL_DEG = 15
CL_MAX = 1.40


def main():
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["alpha_deg", "cl", "cd", "cm"])
        for alpha in range(-10, 31):
            rad = math.radians(alpha)
            separated = max(0, alpha - STALL_DEG)
            if separated:
                cl = CL_MAX + (0.86 - CL_MAX) * separated / 15
            elif alpha > 10:
                t = (alpha - 10) / (STALL_DEG - 10)
                cl10 = 0.16 + 4.85 * math.radians(10)
                cl = CL_MAX - (CL_MAX - cl10) * (1 - t) ** 2.2
            else:
                cl = 0.16 + 4.85 * rad
            cd = 0.0205 + cl * cl / (math.pi * 0.82 * ASPECT_RATIO) + 0.0018 * separated ** 2
            cm = 0.03 - 0.58 * rad
            writer.writerow([alpha, f"{cl:.4f}", f"{cd:.5f}", f"{cm:.4f}"])


if __name__ == "__main__":
    main()
