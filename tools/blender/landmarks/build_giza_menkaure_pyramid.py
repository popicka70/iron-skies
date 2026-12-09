"""Pyramid of Menkaure (Giza) — mid-1944 (spec 0025, egypt-delta-1944).

65.5 m high (103.4 m base), stepped buff/ochre nummulitic limestone upper
courses over 16 distinctive lower courses of reddish-brown Aswan granite, with
the 1196 CE demolition breach gash on the north (+X) face and eastern Mortuary
Temple ruin stub.

Anchor: way/4420398 (Pyramid of Menkaure), 112.992 x 108.812 m envelope,
bearing 341.5138 deg. GRADE on West plateau rim (0.0, 54.4 m; 79.22 m MSL).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import egypt_palette, mortuary_temple_stub, stepped_pyramid_tiers  # noqa: E402
from landmark_mesh import export  # noqa: E402

SIZE = (112.992, 108.812)
GRADE = (0.0, 54.4)
BASE_Z = -14.0
Z_GRADE = 0.0
APEX_Z = 65.5
PYRAMID_BASE = 103.4
SUMMIT_SIZE = 7.6
GRANITE_TOP_Z = 17.2


def build(m, lod):
    pal = egypt_palette()

    # 1. Limestone plateau socket apron & battered pale skirt (-14 m)
    m.block(0.0, 0.0, BASE_Z, 112.8, 108.6, (Z_GRADE + 0.5) - BASE_Z,
            pal["plateau"], top=(107.0, 105.0))
    m.block(0.0, 0.0, Z_GRADE + 0.3, 105.5, 105.5, 0.45, pal["core_mid"])

    # 2. Lower 16 courses of reddish-brown Aswan granite (z = 0.7 .. 17.2 m)
    z0 = Z_GRADE + 0.7
    t_gran = (GRANITE_TOP_Z - z0) / (APEX_Z - z0)
    w_gran_top = PYRAMID_BASE * (1.0 - t_gran) + SUMMIT_SIZE * t_gran
    n_gran = (9, 5, 2)[lod]
    stepped_pyramid_tiers(
        m, z0, GRANITE_TOP_Z, PYRAMID_BASE, w_gran_top, n_gran,
        (pal["granite_red"], pal["granite_pink"]), lod, batter=0.988,
    )

    # 3. Upper stepped nummulitic limestone core (z = 17.2 .. 65.5 m)
    n_upper = (22, 11, 5)[lod]
    stepped_pyramid_tiers(
        m, GRANITE_TOP_Z, APEX_Z, w_gran_top, SUMMIT_SIZE, n_upper,
        (pal["core_light"], pal["core_mid"], pal["core_dark"]), lod,
    )
    m.block(0.0, 0.0, APEX_Z - 0.25, SUMMIT_SIZE + 0.6, SUMMIT_SIZE + 0.6, 0.4,
            pal["core_light"])

    # 4. Distinctive north-face (+X) 12th-century demolition breach gash
    if lod < 2:
        for bz, bh, bw in ((8.0, 11.0, 13.0), (19.0, 11.0, 11.5), (30.0, 10.5, 9.5)):
            t = (bz + bh * 0.5 - z0) / (APEX_Z - z0)
            x_face = 0.5 * (PYRAMID_BASE * (1.0 - t) + SUMMIT_SIZE * t)
            m.block(x_face - 1.2, 0.0, bz, 5.2, bw, bh, pal["recess"],
                    top=(4.4, bw * 0.88))
            if lod == 0:
                # Jagged limestone flanking cheeks of the gash
                for sy in (-1.0, 1.0):
                    m.block(x_face + 0.2, sy * (bw * 0.5 + 1.4), bz, 3.2, 2.6, bh * 0.92,
                            pal["core_dark"], top=(2.2, 2.2))

    # 5. East Mortuary Temple ruin stub (-Y side)
    mortuary_temple_stub(m, 0.0, -51.5, BASE_Z, Z_GRADE + 0.4, pal, lod,
                         length=28.0, width=5.6)


if __name__ == "__main__":
    export("giza-menkaure-pyramid", SIZE, build, grade=GRADE)
