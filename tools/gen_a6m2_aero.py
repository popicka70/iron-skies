#!/usr/bin/env python3
"""Generate game/assets/aircraft/a6m2/aero.csv for the Mitsubishi A6M2 Model 21 Zero.

Wing geometry: span 12.00 m, area 22.44 m^2, aspect ratio AR = 6.417,
Mitsubishi 118 (modified NACA 2315 root -> NACA 3309 tip with 2 deg washout).
Clean drag polar: CD0 = 0.0176 (CD0 + cdRadiator = 0.0206 matching 454 km/h SL
and 533 km/h @ 4,550 m on 940/950 hp Sakae 12), Oswald e = 0.78 (smooth tapered
AR 6.42 wing matching 15.7 m/s SL climb & ~17 s sustained turn), CLmax = 1.48
clean (stall ~126 km/h @ 2,410 kg).

Protected Iron Skies data generator (ADR-0015 / Spec 0181).
"""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game/assets/aircraft/a6m2/aero.csv"

AR = 12.00 * 12.00 / 22.44  # 6.4171
CD0 = 0.0176
OSWALD_E = 0.78
CL0 = 0.20
CL_ALPHA = 4.95  # /rad (high-AR clean tapered wing)
ALPHA_STALL_DEG = 15.5
CM0 = 0.015
CM_ALPHA = -0.52


def cl_of(alpha_deg: float) -> float:
    a_rad = math.radians(alpha_deg)
    cl_lin = CL0 + CL_ALPHA * a_rad
    if alpha_deg <= 12.5:
        if alpha_deg < -10.0:
            return -0.75
        return cl_lin
    if alpha_deg <= ALPHA_STALL_DEG:
        # Smooth crest into CLmax = 1.48
        t = (alpha_deg - 12.5) / (ALPHA_STALL_DEG - 12.5)
        cl_125 = CL0 + CL_ALPHA * math.radians(12.5)
        return cl_125 + (1.48 - cl_125) * math.sin(0.5 * math.pi * t)
    # Gentle progressive post-stall drop (washout keeps Zero docile near stall)
    over = alpha_deg - ALPHA_STALL_DEG
    return max(0.88, 1.48 - 0.042 * over + 0.0008 * over * over)


def cd_of(alpha_deg: float, cl: float) -> float:
    cd_ind = (cl * cl) / (math.pi * OSWALD_E * AR)
    sep = 0.0
    if alpha_deg > 12.5:
        d = alpha_deg - 12.5
        sep = 0.0022 * d * d
    elif alpha_deg < -6.0:
        d = -6.0 - alpha_deg
        sep = 0.0020 * d * d
    return CD0 + cd_ind + sep


def cm_of(alpha_deg: float) -> float:
    a_rad = math.radians(alpha_deg)
    cm = CM0 + CM_ALPHA * a_rad
    if alpha_deg > ALPHA_STALL_DEG:
        cm -= 0.012 * (alpha_deg - ALPHA_STALL_DEG)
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
