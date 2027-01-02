#!/usr/bin/env python3
"""Generate game/assets/aircraft/g4m1/aero.csv for the Mitsubishi G4M1 Model 11 ("Betty").

Wing geometry: span 24.89 m, area 78.13 m^2, aspect ratio AR = 7.9292 (thick tapered
mid-wing integral wet-wing box carrying 4,900 L of avgas).
Clean drag polar: CD0 = 0.0270 (with cdRadiator = 0.0024 -> CD_p = 0.0294, matching
428 km/h @ 4,200 m and ~380 km/h SL on twin Mitsubishi MK4A Kasei 11 14-cyl radials),
Oswald e = 0.80, CLmax = 1.54 clean (stall ~128 km/h IAS @ 9,500 kg; ~106 km/h full flaps).

Protected Iron Skies data generator (ADR-0015 / Spec 0196).
"""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "game/assets/aircraft/g4m1/aero.csv"

AR = 24.89 * 24.89 / 78.13  # 7.9292
CD0 = 0.0270
OSWALD_E = 0.80
K = 1.0 / (math.pi * OSWALD_E * AR)
CL0 = 0.22
CL_ALPHA = 5.08  # /rad (high-AR tapered bomber wing)
ALPHA_STALL_DEG = 15.5
CL_MAX = 1.54
CM0 = 0.024
CM_ALPHA = -0.60


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def eval_point(alpha_deg: float) -> tuple[float, float, float]:
    a = math.radians(alpha_deg)
    cl_lin = CL0 + CL_ALPHA * a
    cl_post = 1.06 * math.sin(2.0 * a)
    if alpha_deg >= 0.0:
        w = smoothstep(ALPHA_STALL_DEG - 2.5, ALPHA_STALL_DEG + 5.0, alpha_deg)
        cl = cl_lin * (1.0 - w) + cl_post * w
        if alpha_deg < ALPHA_STALL_DEG + 3.0:
            cl = min(cl, CL_MAX)
    else:
        w = smoothstep(13.0, 20.0, -alpha_deg)
        cl = cl_lin * (1.0 - w) + cl_post * w
        if alpha_deg > -16.0:
            cl = max(cl, -1.08)

    cd_attach = CD0 + K * cl * cl
    cd_sep = 1.24 * (math.sin(a) ** 2) + 0.055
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
