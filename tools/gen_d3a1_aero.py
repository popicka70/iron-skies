#!/usr/bin/env python3
"""Generate game/assets/aircraft/d3a1/aero.csv for the Aichi D3A1 Model 11 ("Val").

Wing geometry: span 14.36 m, area 34.90 m^2, aspect ratio AR = 5.9086,
elliptical low wing with upturned outer dihedral and gentle tip washout.
Clean drag polar: CD0 = 0.0246 (with cdRadiator = 0.0024 -> CD_p = 0.0270,
folding fixed spatted undercarriage parasite drag into the baseline airframe,
matching 389 km/h @ 3,000 m and 364 km/h SL on the 1,070/1,075 hp Kinsei 44),
Oswald e = 0.78, CLmax = 1.73 clean (stall ~112 km/h @ 3,650 kg).

Protected Iron Skies data generator (ADR-0015 / Spec 0195).
"""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game/assets/aircraft/d3a1/aero.csv"

AR = 14.36 * 14.36 / 34.90  # 5.9086
CD0 = 0.0246
OSWALD_E = 0.78
CL0 = 0.24
CL_ALPHA = 5.05  # /rad (high-lift elliptical dive-bomber wing)
ALPHA_STALL_DEG = 16.0
CL_MAX = 1.73
CM0 = 0.020
CM_ALPHA = -0.56


def cl_of(alpha_deg: float) -> float:
    a_rad = math.radians(alpha_deg)
    cl_lin = CL0 + CL_ALPHA * a_rad
    if alpha_deg <= 13.0:
        if alpha_deg < -10.0:
            return -0.68
        return cl_lin
    if alpha_deg <= ALPHA_STALL_DEG:
        t = (alpha_deg - 13.0) / (ALPHA_STALL_DEG - 13.0)
        cl_13 = CL0 + CL_ALPHA * math.radians(13.0)
        return cl_13 + (CL_MAX - cl_13) * math.sin(0.5 * math.pi * t)
    # Gentle progressive post-stall drop for carrier deck approach controllability
    over = alpha_deg - ALPHA_STALL_DEG
    return max(0.86, CL_MAX - 0.052 * over + 0.0010 * over * over)


def cd_of(alpha_deg: float, cl: float) -> float:
    cd_ind = (cl * cl) / (math.pi * OSWALD_E * AR)
    sep = 0.0
    if alpha_deg > 13.0:
        d = alpha_deg - 13.0
        sep = 0.0024 * d * d
    elif alpha_deg < -6.0:
        d = -6.0 - alpha_deg
        sep = 0.0022 * d * d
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
