#!/usr/bin/env python3
"""Generate the estimated Halifax B.III clean polar; see validation.md."""
import csv
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "game/assets/aircraft/halifax-b3/aero.csv"
INDUCED = 1 / (math.pi * 0.76 * 31.75**2 / 118.451376)


def coefficients(degrees: int) -> tuple[float, float, float]:
    alpha = math.radians(degrees)
    post_stall = max(0, degrees - 16) / 14
    cl = 0.22 + 5.035 * min(alpha, math.radians(16)) - 0.71 * post_stall
    cd = 0.0295 + INDUCED * cl**2 + 0.22 * post_stall**2
    cm = 0.035 - 0.54 * alpha - 0.05 * post_stall
    return cl, cd, cm


if __name__ == "__main__":
    with OUT.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["alpha_deg", "cl", "cd", "cm"])
        for degrees in range(-10, 31):
            writer.writerow([degrees, *(f"{value:.5f}" for value in coefficients(degrees))])
