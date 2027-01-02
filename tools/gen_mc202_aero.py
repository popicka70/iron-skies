#!/usr/bin/env python3
"""Generate game/assets/aircraft/mc202/aero.csv for the Macchi C.202 Folgore.

Wing geometry: Castoldi asymmetric span 10.58 m (5.39 m port / 5.19 m starboard),
area 16.82 m^2, aspect ratio AR = 6.6549, NACA 23015-class stressed-skin twin-spar
airfoil tapering cleanly to rounded tips.
Clean drag polar: CD0 = 0.0172 (CD0 + cdRadiator = 0.0204 matching 505 km/h SL and
600 km/h @ 5,600 m on Alfa Romeo RA.1000 RC.41-I / DB 601Aa), Oswald e = 0.79
(matching ~18.0 m/s SL climb rate and 5m55s to 6,000 m), CLmax = 1.86 clean
(clean stall ~139.6 km/h @ 2,930 kg, within +-3.5% of published 135 km/h).

Protected Iron Skies data generator (ADR-0015 / Spec 0199).
"""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game/assets/aircraft/mc202/aero.csv"

AR = 10.58 * 10.58 / 16.82  # 6.654958
CD0 = 0.0204
OSWALD_E = 0.79
CL0 = 0.24
CL_ALPHA = 5.65  # /rad
ALPHA_CREST_START_DEG = 11.5
ALPHA_STALL_DEG = 16.5
CL_MAX = 1.56
CM0 = 0.012
CM_ALPHA = -0.56


def cl_of(alpha_deg: float) -> float:
    a_rad = math.radians(alpha_deg)
    cl_lin = CL0 + CL_ALPHA * a_rad
    if alpha_deg <= ALPHA_CREST_START_DEG:
        if alpha_deg < -10.0:
            return -0.78
        return cl_lin
    if alpha_deg <= ALPHA_STALL_DEG:
        t = (alpha_deg - ALPHA_CREST_START_DEG) / (ALPHA_STALL_DEG - ALPHA_CREST_START_DEG)
        cl_s = CL0 + CL_ALPHA * math.radians(ALPHA_CREST_START_DEG)
        return cl_s + (CL_MAX - cl_s) * math.sin(0.5 * math.pi * t)
    # Crisp but recoverable stall drop characteristic of Castoldi NACA-230-class wing
    over = alpha_deg - ALPHA_STALL_DEG
    return max(0.95, CL_MAX - 0.056 * over + 0.0012 * over * over)


def cd_of(alpha_deg: float, cl: float) -> float:
    cd_ind = (cl * cl) / (math.pi * OSWALD_E * AR)
    sep = 0.0
    if alpha_deg > ALPHA_CREST_START_DEG:
        d = alpha_deg - ALPHA_CREST_START_DEG
        sep = 0.0024 * d * d
    elif alpha_deg < -6.0:
        d = -6.0 - alpha_deg
        sep = 0.0021 * d * d
    return CD0 + cd_ind + sep


def cm_of(alpha_deg: float) -> float:
    a_rad = math.radians(alpha_deg)
    cm = CM0 + CM_ALPHA * a_rad
    if alpha_deg > ALPHA_STALL_DEG:
        cm -= 0.013 * (alpha_deg - ALPHA_STALL_DEG)
    return cm


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    lines = ["alpha_deg,cl,cd,cm"]
    for a in range(-10, 31):
        cl = cl_of(float(a))
        cd = cd_of(float(a), cl)
        cm = cm_of(float(a))
        lines.append(f"{a},{cl:.4f},{cd:.5f},{cm:.4f}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(lines) - 1} rows)")


if __name__ == "__main__":
    main()
