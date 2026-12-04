#!/usr/bin/env python3
"""Generate the Arado Ar 234 B-2 aero table (estimated, shaped to published anchors).

    python3 tools/gen_ar234_aero.py

Writes game/assets/aircraft/ar234-b2/aero.csv. The table overrides the linear keys
in `aircraft.json`; see `validation.md` for the sources and the estimate flags.
The clean polar is fitted to the published 742 km/h at 6,000 m at an 8,000 kg
test mass with the S3 turbojet lapse (k = 0.70, the low end of the measured
0.7-0.8 range).
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game" / "assets" / "aircraft" / "ar234-b2" / "aero.csv"

WING_AREA = 26.4          # m^2, published
SPAN = 14.41              # m, published
AR = SPAN * SPAN / WING_AREA
E = 0.80                  # estimate (clean jet, high aspect ratio)
CD0 = 0.0185              # fitted to 742 km/h at 6,000 m / 8,000 kg / k = 0.70
CL0 = 0.10                # estimate
CL_ALPHA = 5.00           # per rad, estimate for AR 7.87, thin section (2pi/1.25 ~ 5.0)
ALPHA_STALL = 15.0        # degrees (clean)
CL_MAX = 1.52             # estimate, calibrated to the ~200 km/h landing speed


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
        base += 0.022 * (alpha_deg - ALPHA_STALL) ** 2 / 14.0
    return base


def cm(alpha_deg: float) -> float:
    # Static margin ~12 % MAC; the shoulder wing is well forward of the tailplane.
    return 0.02 - 0.58 * math.radians(alpha_deg)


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
