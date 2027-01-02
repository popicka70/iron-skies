#!/usr/bin/env python3
"""Generate game/assets/aircraft/ki43/aero.csv for the Nakajima Ki-43-II Hayabusa ("Oscar").

Wing geometry: clipped span 10.84 m, area 21.40 m^2, aspect ratio AR = 5.4909,
Nakajima NN-12 / NN-2 modified tapered airfoil (thick ~18% root tapering to ~9% tip
with generous washout for exceptionally docile low-speed handling).
Clean drag polar: CD0 = 0.0200 (CD0 + cdRadiator = 0.0228 matching ~478 km/h SL,
530 km/h @ 4,000 m, and ~544 km/h @ 5,400 m on Nakajima Ha-115 1,150/1,130/980 hp),
Oswald e = 0.78 (matching ~16.5 m/s SL initial climb rate), CLmax = 1.84 clean
(clean stall ~116.8 km/h @ 2,590 kg, within +-1.6% of published 115 km/h; with
Nakajima Fowler butterfly combat flaps clFlapsPerUnit = 0.64 -> ~100.6 km/h, within
+-2.7% of published 98 km/h).

Protected Iron Skies data generator (ADR-0015 / Spec 0198).
"""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game/assets/aircraft/ki43/aero.csv"

AR = 10.84 * 10.84 / 21.40  # 5.490916
CD0 = 0.0200
OSWALD_E = 0.78
CL0 = 0.24
CL_ALPHA = 5.35  # /rad
ALPHA_CREST_START_DEG = 13.0
ALPHA_STALL_DEG = 18.0
CL_MAX = 1.84
CM0 = 0.016
CM_ALPHA = -0.50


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
    # Gentle progressive post-stall roll-off characteristic of the Ki-43 wing
    over = alpha_deg - ALPHA_STALL_DEG
    return max(1.02, CL_MAX - 0.044 * over + 0.0009 * over * over)


def cd_of(alpha_deg: float, cl: float) -> float:
    cd_ind = (cl * cl) / (math.pi * OSWALD_E * AR)
    sep = 0.0
    if alpha_deg > ALPHA_CREST_START_DEG:
        d = alpha_deg - ALPHA_CREST_START_DEG
        sep = 0.0021 * d * d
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
