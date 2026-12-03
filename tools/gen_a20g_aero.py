#!/usr/bin/env python3
"""Generate the A-20G aero table (estimated, shaped to published anchors).

    python3 tools/gen_a20g_aero.py

Writes game/assets/aircraft/a20g/aero.csv. The table overrides the linear keys
in `aircraft.json`; see `validation.md` for the sources and the estimate flags.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game" / "assets" / "aircraft" / "a20g" / "aero.csv"

WING_AREA = 43.18         # 464.8 sq ft, published
SPAN = 18.694             # 61 ft 4 in
AR = SPAN * SPAN / WING_AREA
E = 0.82                  # estimate (induced-drag efficiency)
CD0 = 0.023               # fitted to 339 mph at 12,400 ft / 24,127 lb with 1,350 hp per engine
CL0 = 0.12                # estimate
CL_ALPHA = 4.80           # per rad, estimate for AR 8.1 with NACA 23018/23010
ALPHA_STALL = 16.0        # degrees (clean)
CL_MAX = 2.12             # estimate, calibrated to the 98 mph landing/stall figure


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
