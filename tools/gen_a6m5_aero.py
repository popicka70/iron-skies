#!/usr/bin/env python3
"""Generate game/assets/aircraft/a6m5/aero.csv for the Mitsubishi A6M5 Model 52 Zero.

Wing geometry: clipped rounded span 11.00 m, area 21.30 m^2, aspect ratio AR = 5.6808,
Mitsubishi 118 (modified NACA 2315 root -> NACA 3309 clipped tip with 2 deg washout).
Clean drag polar: CD0 = 0.0178 (CD0 + cdRadiator = 0.0204 matching 488 km/h SL and
565 km/h @ 6,000 m on the 1,130 hp Sakae 21 with individual thrust exhaust stacks),
Oswald e = 0.77 (clipped-tip AR 5.68 wing matching 15.5-16.0 m/s SL climb & faster roll),
CLmax = 1.48 clean (stall ~133-134 km/h @ 2,733 kg normal combat weight).

Protected Iron Skies data generator (ADR-0015 / Spec 0197).
"""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game/assets/aircraft/a6m5/aero.csv"

AR = 11.00 * 11.00 / 21.30  # 5.68075
CD0 = 0.0178
OSWALD_E = 0.77
CL0 = 0.195
CL_ALPHA = 4.78  # /rad (clipped-tip AR 5.68 tapered wing vs A6M2 AR 6.42)
ALPHA_STALL_DEG = 15.8
CM0 = 0.014
CM_ALPHA = -0.54


def cl_of(alpha_deg: float) -> float:
    a_rad = math.radians(alpha_deg)
    cl_lin = CL0 + CL_ALPHA * a_rad
    if alpha_deg <= 12.8:
        if alpha_deg < -10.0:
            return -0.74
        return cl_lin
    if alpha_deg <= ALPHA_STALL_DEG:
        # Smooth crest into CLmax = 1.48
        t = (alpha_deg - 12.8) / (ALPHA_STALL_DEG - 12.8)
        cl_128 = CL0 + CL_ALPHA * math.radians(12.8)
        return cl_128 + (1.48 - cl_128) * math.sin(0.5 * math.pi * t)
    # Gentle progressive post-stall drop (wing washout preserves docile stall behavior)
    over = alpha_deg - ALPHA_STALL_DEG
    return max(0.86, 1.48 - 0.044 * over + 0.0008 * over * over)


def cd_of(alpha_deg: float, cl: float) -> float:
    cd_ind = (cl * cl) / (math.pi * OSWALD_E * AR)
    sep = 0.0
    if alpha_deg > 12.8:
        d = alpha_deg - 12.8
        sep = 0.0023 * d * d
    elif alpha_deg < -6.0:
        d = -6.0 - alpha_deg
        sep = 0.0021 * d * d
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
