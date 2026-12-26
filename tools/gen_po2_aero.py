#!/usr/bin/env python3
"""Generate aerodynamic lookup table (`aero.csv`) for the Polikarpov Po-2 (U-2VS).

Biplane TsAGI-541 cambered airfoil (total area 33.15 m^2, span 11.40 m, AR 3.920,
equivalent biplane Oswald efficiency e = 0.75, strut-and-wire fixed-gear CD0 = 0.0315,
clean CLmax = 1.40 giving ~67.9 km/h clean stall at 1,030 kg normal loaded mass).

Run:
    python3 tools/gen_po2_aero.py > game/assets/aircraft/po2/aero.csv
"""

from __future__ import annotations

import math


def main() -> None:
    ar = 11.40 * 11.40 / 33.15  # 3.92036
    e = 0.75
    k = 1.0 / (math.pi * e * ar)
    cd0 = 0.0315
    cl0 = 0.28
    cl_alpha = 4.35  # biplane 3D lift-curve slope (per rad)
    alpha_stall_deg = 16.5

    print("alpha,cl,cd,cm")
    for deg in range(-10, 31):
        a = math.radians(deg)
        cl_lin = cl0 + cl_alpha * a
        if deg <= 11:
            cl = cl_lin
            sep = 0.0
        elif deg <= alpha_stall_deg:
            # Gentle rounded biplane stall peak (TsAGI-541 docile stall around CLmax = 1.40)
            t = (deg - 11.0) / (alpha_stall_deg - 11.0)
            cl_peak = 1.40
            cl_11 = cl0 + cl_alpha * math.radians(11.0)
            # Smooth Hermite transition from linear slope to flat peak
            s = t * (2.0 - t)
            cl = cl_11 + (cl_peak - cl_11) * s
            sep = 0.022 * (t ** 2.4)
        else:
            # Benign post-stall rolloff (famous Po-2 gentle mushing stall!)
            over = (deg - alpha_stall_deg) / (30.0 - alpha_stall_deg)
            cl = 1.40 - 0.42 * (over ** 1.35)
            sep = 0.022 + 0.48 * (over ** 1.45)

        cd = cd0 + k * cl * cl + sep
        # Positive longitudinal static stability (cm0 slightly positive, dCm/da = -0.58/rad)
        cm = 0.032 - 0.58 * a
        if deg > alpha_stall_deg:
            cm -= 0.14 * ((deg - alpha_stall_deg) / 13.5)

        print(f"{deg:.1f},{cl:.4f},{cd:.5f},{cm:.4f}")


if __name__ == "__main__":
    main()
