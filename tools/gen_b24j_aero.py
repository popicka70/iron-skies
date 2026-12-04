#!/usr/bin/env python3
"""Generate the B-24J's estimated clean Davis-wing polar; see validation.md."""
from __future__ import annotations

import csv
import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "game/assets/aircraft/b24j/aero.csv"
AR = 33.53**2 / 97.36
E = 0.72
CD0 = 0.0325
CL0 = 0.23
CL_SLOPE = 5.25
STALL_DEG = 16
CL_MAX = 1.66


def coefficients(degrees: int) -> tuple[float, float, float]:
    alpha = math.radians(degrees)
    if degrees <= STALL_DEG:
        cl = min(CL_MAX, CL0 + CL_SLOPE * alpha)
    else:
        cl = CL_MAX + (0.92 - CL_MAX) * (degrees - STALL_DEG) / (30 - STALL_DEG)
    post_stall = max(0, degrees - STALL_DEG) / (30 - STALL_DEG)
    cd = CD0 + cl**2 / (math.pi * E * AR) + 0.22 * post_stall**2
    cm = 0.035 - 0.51 * alpha - 0.052 * post_stall
    return cl, cd, cm


def main() -> None:
    with OUT.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["alpha_deg", "cl", "cd", "cm"])
        for degrees in range(-10, 31):
            writer.writerow([degrees, *(f"{value:.5f}" for value in coefficients(degrees))])


if __name__ == "__main__":
    main()
