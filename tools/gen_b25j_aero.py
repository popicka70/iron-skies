#!/usr/bin/env python3
"""Generate the B-25J aero table (estimated, shaped to published anchors).

    python3 tools/gen_b25j_aero.py

Writes game/assets/aircraft/b25j/aero.csv. The table overrides the linear keys
in `aircraft.json`; see `validation.md` for the sources and the estimate flags.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game" / "assets" / "aircraft" / "b25j" / "aero.csv"

WING_AREA = 56.7          # 610 sq ft, published (gross, includes the centre section)
SPAN = 20.60              # 67 ft 7 in
AR = SPAN * SPAN / WING_AREA
E = 0.82                  # estimate (induced-drag efficiency)
# Fitted so the data model reaches 272 mph at 13,000 ft (3,960 m) at 33,510 lb
# on the published power curve; includes the turrets and package-gun blisters.
CD0 = 0.0324
CL0 = 0.12                # estimate (wing incidence)
CL_ALPHA = 4.60           # per rad, estimate for AR 7.48 with a NACA 23000 section
ALPHA_STALL = 14.5        # degrees (clean), calibrated to the 104 mph clean stall
CL_MAX = 1.42             # estimate, matches 104 mph at 23,000 lb (CL 1.36) plus 3-D


def cl(alpha_deg: float) -> float:
    a = math.radians(alpha_deg)
    linear = CL0 + CL_ALPHA * a
    if alpha_deg <= ALPHA_STALL:
        return linear
    # Post-stall blend from the peak to a flat-plate-like value at 30 deg.
    f = min(1.0, (alpha_deg - ALPHA_STALL) / 15.5)
    return CL_MAX + (0.90 - CL_MAX) * f


def cd(alpha_deg: float, cl_value: float) -> float:
    base = CD0 + cl_value * cl_value / (math.pi * E * AR)
    if alpha_deg > ALPHA_STALL:
        base += 0.020 * (alpha_deg - ALPHA_STALL) ** 2 / 15.0
    return base


def cm(alpha_deg: float) -> float:
    # Static margin ~11 % MAC (wing LE at 25 % MAC origin, tailplane aft).
    return 0.02 - 0.50 * math.radians(alpha_deg)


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
