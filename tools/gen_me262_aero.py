#!/usr/bin/env python3
"""Generate the Messerschmitt Me 262 A-1a aero table.

    python3 tools/gen_me262_aero.py

Writes game/assets/aircraft/me262-a1a/aero.csv. The table overrides the
linear keys in `aircraft.json`; see `validation.md` for the sources and the
estimate flags. The clean polar is fitted to the published 870 km/h at
6,000 m and 830 km/h at sea level at the 6,473 kg normal loaded mass, with
the two-parameter turbojet lapse (k = 0.375, curvature 0.75; the effective
exponent is ~0.72 at 6 km and ~0.97 at the 11.45 km ceiling).
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game" / "assets" / "aircraft" / "me262-a1a" / "aero.csv"

WING_AREA = 21.7          # m^2, published
SPAN = 12.60              # m, published
AR = SPAN * SPAN / WING_AREA
E = 0.80                  # estimate (clean jet, high aspect ratio)
CD0 = 0.017               # fitted to 830 km/h SL / 870 km/h at 6,000 m
CL0 = 0.10                # estimate
CL_ALPHA = 4.50           # per rad, estimate for AR 7.32 (2pi/1.4 ~ 4.5)
ALPHA_STALL = 15.0        # degrees (clean)
CL_MAX = 1.50             # estimate, ~203 km/h clean stall at 6,473 kg


def cl(alpha_deg: float) -> float:
    a = math.radians(alpha_deg)
    linear = CL0 + CL_ALPHA * a
    if alpha_deg <= ALPHA_STALL:
        return linear
    f = min(1.0, (alpha_deg - ALPHA_STALL) / 14.0)
    return CL_MAX + (0.95 - CL_MAX) * f


def cd(alpha_deg: float, cl_value: float) -> float:
    base = CD0 + cl_value * cl_value / (math.pi * E * AR)
    if alpha_deg > ALPHA_STALL:
        base += 0.022 * (alpha_deg - ALPHA_STALL) ** 2 / 14.0
    return base


def cm(alpha_deg: float) -> float:
    # Static margin ~12 % MAC; low wing, long tail arm.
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
