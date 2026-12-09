"""Pyramid of Khafre (Giza) — mid-1944 (spec 0025, egypt-delta-1944).

136.4 m high (originally 143.5 m), steeper 53.1 deg nummulitic limestone core
courses, unmistakable surviving smooth pale Tura limestone apex cap over the
upper ~28% of the pyramid, pink-grey Aswan granite lower courses, and eastern
Mortuary Temple ruin stub.

Anchor: way/4420396 (Pyramid of Khafre), 240.383 x 240.156 m oriented envelope,
bearing 341.0445 deg. GRADE on West plateau rim (0.0, 120.0 m; 76.71 m MSL)
bypasses the ~12 m GLO-90 radar hump at the centre; -14 m pale limestone skirt
seats all corners cleanly without StructureStreamer's dark earth max_skirt.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import egypt_palette, mortuary_temple_stub, stepped_pyramid_tiers  # noqa: E402
from landmark_mesh import export  # noqa: E402

SIZE = (240.383, 240.156)
GRADE = (0.0, 120.0)
BASE_Z = -14.0
Z_GRADE = 0.0
APEX_Z = 136.4
PYRAMID_BASE = 215.25
CAP_Z = 98.0
CAP_TOP_SIZE = 2.6


def build(m, lod):
    pal = egypt_palette()

    # 1. Giza plateau limestone socket apron & battered pale skirt (-14 m)
    m.block(0.0, 0.0, BASE_Z, 240.2, 240.0, (Z_GRADE + 0.5) - BASE_Z,
            pal["plateau"], top=(223.0, 223.0))
    m.block(0.0, 0.0, Z_GRADE + 0.3, 220.5, 220.5, 0.5, pal["core_mid"])

    # 2. Pink-grey Aswan granite lower casing courses (z = 0.8 .. 4.2 m)
    granite_h = 3.4
    z_core0 = Z_GRADE + 0.8 + granite_h
    w_granite_top = PYRAMID_BASE * (1.0 - (granite_h / (APEX_Z - Z_GRADE - 0.8)))
    m.block(0.0, 0.0, Z_GRADE + 0.8, PYRAMID_BASE, PYRAMID_BASE, granite_h + 0.05,
            pal["granite_pink"], top=(w_granite_top, w_granite_top))

    # 3. Stepped nummulitic limestone core below the smooth apex cap
    t_cap = (CAP_Z - (Z_GRADE + 0.8)) / (APEX_Z - (Z_GRADE + 0.8))
    w_cap_base = PYRAMID_BASE * (1.0 - t_cap) + CAP_TOP_SIZE * t_cap
    n_tiers = (32, 16, 7)[lod]
    stepped_pyramid_tiers(
        m, z_core0, CAP_Z, w_granite_top, w_cap_base, n_tiers,
        (pal["core_light"], pal["core_mid"], pal["core_dark"]), lod,
    )

    # 4. Iconic smooth pale cream Tura limestone apex cap (top ~28% of pyramid)
    # Slight projecting casing collar where the smooth casing overhangs the core
    collar_w = w_cap_base + 1.8
    m.block(0.0, 0.0, CAP_Z - 0.4, collar_w, collar_w, 1.4,
            pal["tura_warm"], top=(w_cap_base + 0.6, w_cap_base + 0.6))
    cap_mid_z = CAP_Z + (APEX_Z - CAP_Z) * 0.45
    cap_mid_w = (w_cap_base + 0.6) * 0.55 + CAP_TOP_SIZE * 0.45
    m.block(0.0, 0.0, CAP_Z + 0.9, w_cap_base + 0.6, w_cap_base + 0.6,
            cap_mid_z - (CAP_Z + 0.9), pal["tura"], top=(cap_mid_w, cap_mid_w))
    m.block(0.0, 0.0, cap_mid_z - 0.05, cap_mid_w, cap_mid_w,
            APEX_Z - cap_mid_z + 0.05, pal["tura"], top=(CAP_TOP_SIZE, CAP_TOP_SIZE))
    if lod < 2:
        m.block(0.0, 0.0, APEX_Z - 0.2, CAP_TOP_SIZE + 0.4, CAP_TOP_SIZE + 0.4, 0.4,
                pal["tura_warm"])

    # 5. East Mortuary Temple ruin stub (-Y side, stepped above mid-east DEM +4.3 m hump)
    mortuary_temple_stub(m, 0.0, -114.0, BASE_Z, Z_GRADE + 4.4, pal, lod,
                         length=44.0, width=11.5)


if __name__ == "__main__":
    export("giza-khafre-pyramid", SIZE, build, grade=GRADE)
