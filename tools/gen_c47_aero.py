#!/usr/bin/env python3
"""Generate the C-47A aero table (estimated, shaped to published anchors).

    python3 tools/gen_c47_aero.py

Writes game/assets/aircraft/c47/aero.csv. The table overrides the linear keys in
aircraft.json; see validation.md for the sources and the estimate flags.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game" / "assets" / "aircraft" / "c47" / "aero.csv"

WING_AREA = 91.7
SPAN = 29.11
AR = SPAN * SPAN / WING_AREA
E = 0.78
CD0 = 0.028
CL0 = 0.20
CL_ALPHA = 4.8
ALPHA_STALL = 16.0
CL_MAX = 1.95
CM0 = 0.02
CM_ALPHA = -0.45


def cl(alpha_deg: float) -> float:
    a = math.radians(alpha_deg)
    linear = CL0 + CL_ALPHA * a
    if alpha_deg <= ALPHA_STALL:
        return linear
    # Post-stall blend from the peak to a flat-plate-like value at 30 deg.
    f = min(1.0, (alpha_deg - ALPHA_STALL) / 14.0)
    return CL_MAX + (0.95 - CL_MAX) * f


def cd(alpha_deg: float, cl_value: float) -> float:
    base = CD0 + cl_value * cl_value / (math.pi * E * AR)
    if alpha_deg > ALPHA_STALL:
        base += 0.020 * (alpha_deg - ALPHA_STALL) ** 2 / 14.0
    return base


def cm(alpha_deg: float) -> float:
    return CM0 + CM_ALPHA * math.radians(alpha_deg)


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["alpha_deg", "cl", "cd", "cm"])
        for alpha in range(-10, 31):
            c = cl(alpha)
            writer.writerow([f"{alpha:.0f}", f"{c:.4f}", f"{cd(alpha, c):.5f}",
                             f"{cm(alpha):.4f}"])
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
