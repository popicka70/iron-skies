#!/usr/bin/env python3
"""Generate game/assets/aircraft/cr42/aero.csv for the Fiat CR.42 Falco.

Wing geometry: Rosatelli Warren-truss sesquiplane (9.70 m upper / 6.50 m lower),
combined wing area 22.40 m^2, equivalent aspect ratio AR = 4.2005, Fiat cambered
airfoil with no landing flaps.
Clean drag polar: CD0 = 0.0312 (includes fixed spatted cantilever gear + Warren-truss
strut interference drag), effective biplane Oswald efficiency e = 0.56 (Munk biplane
interference), CLmax = 1.88 clean (clean stall ~106.3 km/h @ 2,295 kg, within +-5%
of published 105 km/h). Matches ~354 km/h SL, ~432 km/h @ 5,300 m, ~436 km/h @ 6,100 m,
and ~11.8 m/s SL climb rate on the Fiat A.74 RC.38 14-cylinder air-cooled radial.

Protected Iron Skies data generator (ADR-0015 / Spec 0201).
"""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game/assets/aircraft/cr42/aero.csv"

AR = 9.70 * 9.70 / 22.40  # 4.200446
CD0 = 0.0312
OSWALD_E = 0.56
CL0 = 0.28
CL_ALPHA = 5.10  # /rad
ALPHA_CREST_START_DEG = 12.0
ALPHA_STALL_DEG = 17.5
CL_MAX = 1.88
CM0 = 0.018
CM_ALPHA = -0.54


def cl_of(alpha_deg: float) -> float:
    a_rad = math.radians(alpha_deg)
    cl_lin = CL0 + CL_ALPHA * a_rad
    if alpha_deg <= ALPHA_CREST_START_DEG:
        if alpha_deg < -10.0:
            return -0.72
        return cl_lin
    if alpha_deg <= ALPHA_STALL_DEG:
        t = (alpha_deg - ALPHA_CREST_START_DEG) / (ALPHA_STALL_DEG - ALPHA_CREST_START_DEG)
        cl_s = CL0 + CL_ALPHA * math.radians(ALPHA_CREST_START_DEG)
        return cl_s + (CL_MAX - cl_s) * math.sin(0.5 * math.pi * t)
    # Gentle, forgiving biplane stall break (upper wing stalls progressively while lower retains lift)
    over = alpha_deg - ALPHA_STALL_DEG
    return max(1.18, CL_MAX - 0.044 * over + 0.0009 * over * over)


def cd_of(alpha_deg: float, cl: float) -> float:
    cd_ind = (cl * cl) / (math.pi * OSWALD_E * AR)
    sep = 0.0
    if alpha_deg > ALPHA_CREST_START_DEG:
        d = alpha_deg - ALPHA_CREST_START_DEG
        sep = 0.0022 * d * d
    elif alpha_deg < -6.0:
        d = -6.0 - alpha_deg
        sep = 0.0020 * d * d
    return CD0 + cd_ind + sep


def cm_of(alpha_deg: float) -> float:
    a_rad = math.radians(alpha_deg)
    cm = CM0 + CM_ALPHA * a_rad
    if alpha_deg > ALPHA_STALL_DEG:
        cm -= 0.011 * (alpha_deg - ALPHA_STALL_DEG)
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
