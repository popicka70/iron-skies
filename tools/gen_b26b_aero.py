#!/usr/bin/env python3
"""Generate the B-26B aero table (estimated, shaped to published anchors).

    python3 tools/gen_b26b_aero.py

Writes game/assets/aircraft/b26b/aero.csv. The table overrides the linear keys
in `aircraft.json`; see `validation.md` for the sources and the estimate flags.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game" / "assets" / "aircraft" / "b26b" / "aero.csv"

WING_AREA = 61.1          # 658 sq ft, published
SPAN = 21.641             # 71 ft 0 in
AR = SPAN * SPAN / WING_AREA
E = 0.83                  # estimate (induced-drag efficiency)
CD0 = 0.027               # fitted to 282 mph at 15,000 ft / 37,000 lb with 1,490 hp
CL0 = 0.15                # estimate
CL_ALPHA = 4.70           # per rad, estimate for AR 7.66 with NACA 2213/2209
ALPHA_STALL = 15.5        # degrees (clean)
CL_MAX = 1.72             # estimate, calibrated to the published landing speed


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
    # Separated-drag rise past the stall (turret drag included in CD0).
    if alpha_deg > ALPHA_STALL:
        base += 0.022 * (alpha_deg - ALPHA_STALL) ** 2 / 14.0
    return base


def cm(alpha_deg: float) -> float:
    # Static margin ~12 % MAC; the wing is well forward of the tailplane.
    return 0.02 - 0.55 * math.radians(alpha_deg)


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
