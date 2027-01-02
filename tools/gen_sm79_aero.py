#!/usr/bin/env python3
"""Generate game/assets/aircraft/sm79/aero.csv for Savoia-Marchetti SM.79 Sparviero.

Wing geometry: span 21.20 m, area 61.70 m^2, aspect ratio AR = 7.2843,
thick wooden cantilever three-spar low wing equipped with automatic Handley Page
leading-edge slats and slotted flaps/ailerons (historically celebrated high-lift
handling and low landing speed).
Clean drag polar: CD0 = 0.0235 (with cdRadiator = 0.0024 -> CD_p = 0.0259,
matching 430-434 km/h @ 4,000 m and ~375-385 km/h SL on 3x Alfa Romeo 126 RC.34
780/750 hp radials at 10,530 kg), Oswald e = 0.77, CLmax = 1.90 clean with LE slats
(stall ~135 km/h clean, ~118 km/h flaps down).

Protected Iron Skies data generator (ADR-0015 / Spec 0200).
"""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game/assets/aircraft/sm79/aero.csv"

AR = 21.20 * 21.20 / 61.70  # 7.2843
CD0 = 0.0235
OSWALD_E = 0.77
CL0 = 0.24
CL_ALPHA = 5.15  # /rad (high-aspect wooden cantilever bomber wing)
ALPHA_STALL_DEG = 16.5
CL_MAX = 1.90
CM0 = 0.018
CM_ALPHA = -0.58


def cl_of(alpha_deg: float) -> float:
    a_rad = math.radians(alpha_deg)
    cl_lin = CL0 + CL_ALPHA * a_rad
    if alpha_deg <= 13.5:
        if alpha_deg < -10.0:
            return -0.70
        return cl_lin
    if alpha_deg <= ALPHA_STALL_DEG:
        t = (alpha_deg - 13.5) / (ALPHA_STALL_DEG - 13.5)
        cl_135 = CL0 + CL_ALPHA * math.radians(13.5)
        return cl_135 + (CL_MAX - cl_135) * math.sin(0.5 * math.pi * t)
    # Benign Handley Page leading-edge slat post-stall drop
    over = alpha_deg - ALPHA_STALL_DEG
    return max(0.95, CL_MAX - 0.048 * over + 0.0009 * over * over)


def cd_of(alpha_deg: float, cl: float) -> float:
    cd_ind = (cl * cl) / (math.pi * OSWALD_E * AR)
    sep = 0.0
    if alpha_deg > 13.5:
        d = alpha_deg - 13.5
        sep = 0.0022 * d * d
    elif alpha_deg < -6.0:
        d = -6.0 - alpha_deg
        sep = 0.0022 * d * d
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
