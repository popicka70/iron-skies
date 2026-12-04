#!/usr/bin/env python3
"""Generate the P-38J-25 paint scheme as data.

The national star-and-bar and its bar proportions are copied from the accepted
P-47D-25 scheme (the playbook's worked USAAF star-and-bar) and translated onto
the P-38's booms and outer wings; the rest is original geometry for this type.

Scheme: P-38J-15-LO 42-68131 "Murph III", 55th Fighter Squadron, 20th Fighter
Group, 8th Air Force, RAF Kings Cliffe, June 1944 (IWM FRE 2392 records the
aircraft and code KI-V). Natural metal, olive-drab anti-glare panel, full June
1944 invasion stripes on the booms and wings, black codes, serial on a masked
natural-metal panel on the rear boom.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P47 = ROOT / "art/aircraft/p47d-25/scheme.json"
OUT = ROOT / "art/aircraft/p38j/scheme.json"


def shift(points, du, dv):
    return [[round(x + du, 4), round(y + dv, 4)] for x, y in points]


def main() -> None:
    p47 = json.loads(P47.read_text())
    colors = {
        "nm": [150, 152, 148],
        "nm_dark": [125, 127, 123],
        "od": [82, 78, 52],
        "white": [226, 226, 220],
        "black": [24, 24, 24],
        "blue": [30, 50, 105],
        "serial": [30, 30, 30],
    }

    # Star-and-bar on each boom side: the accepted P-47 side shapes centred at
    # (u, v) = (-4.05, 0.58), shifted to the P-38 boom at (-2.05, 0.15).
    side_star = []
    for shape in p47["views"]["side_starboard"]["shapes"]:
        if shape["color"] in ("blue", "white"):
            side_star.append({
                **{k: v for k, v in shape.items() if k != "points"},
                "points": shift(shape["points"], -0.80, 0.46),
            })

    # Wing star-and-bar: the P-47 plan shapes at x +/-4.05, y 0.58, moved to
    # the P-38 outer wing at x +/-5.35, y -0.60.
    wing_star = []
    for shape in p47["views"]["plan_upper"]["shapes"]:
        if shape["color"] not in ("blue", "white"):
            continue
        pts = shape["points"]
        xs = [p[0] for p in pts]
        if max(xs) > 0:
            du = 5.35 - 4.05
        else:
            du = -5.35 + 4.05
        wing_star.append({
            **{k: v for k, v in shape.items() if k != "points"},
            "points": shift(pts, du, -1.18),
        })

    stripes = []
    # Boom wrap: five 0.42 m bands on the rear boom, each side view. The
    # booms are at |x| 2.48; the side projection paints only the boom/fin
    # faces (paint_side attribute).
    for i in range(5):
        u0 = -5.90 + i * 0.42
        stripes.append({"color": "black" if i % 2 == 0 else "white",
                        "smooth": False, "soft": 0.002,
                        "points": [[u0, -0.62], [u0 + 0.42, -0.62],
                                   [u0 + 0.42, 0.78], [u0, 0.78]]})
    wing_stripes = []
    for i in range(5):
        # outboard wing, chordwise, inboard of the national insignia
        x0 = 2.95 + i * 0.43
        for sign in (-1, 1):
            wing_stripes.append({
                "color": "black" if i % 2 == 0 else "white",
                "smooth": False, "soft": 0.002,
                "points": [[sign * x0, -1.85], [sign * (x0 + 0.43), -1.85],
                           [sign * (x0 + 0.43), 0.20], [sign * x0, 0.20]],
            })
    # Boom top/bottom stripes in plan, same u bands as the side.
    boom_stripes = []
    for i in range(5):
        u0 = -5.90 + i * 0.42
        for sign in (-1, 1):
            boom_stripes.append({
                "color": "black" if i % 2 == 0 else "white",
                "smooth": False, "soft": 0.002,
                "points": [[sign * 2.10, u0], [sign * 2.86, u0],
                           [sign * 2.86, u0 + 0.42], [sign * 2.10, u0 + 0.42]],
            })

    anti_glare = [{
        "color": "od", "smooth": True, "soft": 0.02,
        "points": [[-0.48, 3.55], [-0.55, 2.55], [-0.42, 1.55],
                   [0.42, 1.55], [0.55, 2.55], [0.48, 3.55]],
    }]
    serial_panel = [{
        "color": "nm", "smooth": False, "soft": 0.002,
        "points": [[-7.05, 0.38], [-6.20, 0.38], [-6.20, 0.78], [-7.05, 0.78]],
    }]

    scheme = {
        "note": ("P-38J-15-LO 42-68131 'Murph III', 55th FS, 20th FG, 8th AF, "
                 "RAF Kings Cliffe, June 1944: natural metal, olive-drab "
                 "anti-glare panel, full June 1944 invasion stripes on the booms "
                 "and wings, star-and-bar on the booms and outer wings, squadron "
                 "code KI ahead of the star and individual V aft, serial 42-68131 "
                 "on a masked natural-metal panel on the rear boom. Model metres "
                 "(+X starboard, +Y nose, +Z up). Rasterised by "
                 "tools/textures/gen_paint_scheme.py."),
        "ppm": 120,
        "colors": colors,
        "views": {
            "plan_upper": {
                "u_range": [-8.0, 8.0], "v_range": [-7.9, 3.9], "base": "nm",
                "shapes": anti_glare + wing_stripes + boom_stripes + wing_star,
            },
            "plan_lower": {
                "u_range": [-8.0, 8.0], "v_range": [-7.9, 3.9], "base": "nm_dark",
                "shapes": wing_stripes + boom_stripes + wing_star,
            },
            "side_starboard": {
                "u_range": [-7.9, 3.9], "v_range": [-1.3, 1.3], "base": "nm",
                "shapes": serial_panel + stripes + side_star,
            },
            "side_port": {
                "u_range": [-7.9, 3.9], "v_range": [-1.3, 1.3], "base": "nm",
                "shapes": serial_panel + stripes + side_star,
            },
        },
        "codes": [
            {"view": "side_starboard", "text": "KI", "at": [-1.85, 0.10],
             "height_m": 0.36, "color": "black", "tracking_m": 0.02},
            {"view": "side_starboard", "text": "V", "at": [-3.55, 0.10],
             "height_m": 0.34, "color": "black"},
            {"view": "side_starboard", "text": "42-68131", "at": [-6.85, 0.50],
             "height_m": 0.105, "color": "serial", "tracking_m": 0.004},
            {"view": "side_port", "text": "KI", "at": [-1.85, 0.10],
             "height_m": 0.36, "color": "black", "tracking_m": 0.02, "mirror": True},
            {"view": "side_port", "text": "V", "at": [-3.55, 0.10],
             "height_m": 0.34, "color": "black", "mirror": True},
            {"view": "side_port", "text": "42-68131", "at": [-6.85, 0.50],
             "height_m": 0.105, "color": "serial", "tracking_m": 0.004,
             "mirror": True},
        ],
        "codes_note": ("55th Fighter Squadron, 20th Fighter Group, 8th Air Force, "
                       "RAF Kings Cliffe, June 1944. IWM FRE 2392 records P-38J "
                       "42-68131 coded KI-V 'Murph III'; KI is the 55th FS code "
                       "ahead of the star and V the individual letter aft, USAAF "
                       "practice. The serial 42-68131 is on the rear boom on a "
                       "natural-metal panel clear of the invasion stripes. Full "
                       "June 1944 invasion stripes: five 18 in bands on the booms "
                       "and chordwise on the upper/lower wings inboard of the "
                       "star-and-bar. The nose art is not reproduced."),
    }
    OUT.write_text(json.dumps(scheme, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
