#!/usr/bin/env python3
"""Generate game/assets/aircraft/he177/aero.csv for the Heinkel He 177 A-5 Greif.

Wing: 100.0 m2, span 31.44 m, AR = 9.885 (high-aspect-ratio long-range heavy bomber wing
with large Fowler flaps). Clean stall ~155 km/h IAS at 25,800 kg / ~172 km/h at 32,000 kg;
landing flaps stall ~128 km/h IAS. Zero-lift drag Cd0 = 0.0176 shaped to RAE/Heinkel
565 km/h at 6,100 m (2x DB 610 = 5,326 hp @ 5,700 m) and 488 km/h at sea level.
"""
from __future__ import annotations

import math
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "game/assets/aircraft/he177/aero.csv"

CL0 = 0.22
CL_ALPHA = 5.15          # High-aspect-ratio (AR 9.88) wing lift curve slope per rad
ALPHA_STALL = 15.5
CL_PEAK = 1.48           # Clean airfoil CLmax (with Fowler flaps clFlapsPerUnit=0.68 -> ~2.16)
CD0 = 0.0176
OSWALD = 0.81
AR = 31.44 * 31.44 / 100.0
K = 1.0 / (math.pi * OSWALD * AR)
CM0 = 0.025
CM_ALPHA = -0.62


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def eval_point(alpha_deg: float) -> tuple[float, float, float]:
    a = math.radians(alpha_deg)
    cl_lin = CL0 + CL_ALPHA * a
    cl_post = 1.08 * math.sin(2.0 * a)
    if alpha_deg >= 0.0:
        w = smoothstep(ALPHA_STALL - 2.5, ALPHA_STALL + 5.0, alpha_deg)
        cl = cl_lin * (1.0 - w) + cl_post * w
        if alpha_deg < ALPHA_STALL + 3.0:
            cl = min(cl, CL_PEAK)
    else:
        w = smoothstep(13.0, 20.0, -alpha_deg)
        cl = cl_lin * (1.0 - w) + cl_post * w
        if alpha_deg > -16.0:
            cl = max(cl, -1.10)

    cd_attach = CD0 + K * cl * cl
    cd_sep = 1.25 * (math.sin(a) ** 2) + 0.055
    cd = cd_attach * (1.0 - w) + cd_sep * w

    cm_lin = CM0 + CM_ALPHA * a
    cm = cm_lin * (1.0 - 0.55 * w) - 0.16 * math.sin(a) * w
    return cl, cd, cm


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    alphas = (
        [-180, -150, -120, -90, -60, -40, -28, -20, -16, -12, -8, -4, -2]
        + list(range(0, 21, 1))
        + [24, 30, 40, 60, 90, 120, 150, 180]
    )
    lines = ["alpha_deg,cl,cd,cm"]
    for deg in alphas:
        cl, cd, cm = eval_point(float(deg))
        lines.append(f"{deg:.1f},{cl:.5f},{cd:.5f},{cm:.5f}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(alphas)} rows)")


if __name__ == "__main__":
    main()
