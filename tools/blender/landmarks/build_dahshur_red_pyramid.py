"""Red Pyramid of Sneferu at Dahshur — mid-1944 (spec 0025, egypt-delta-1944).

104.4 m high (220 m square base), unmistakable shallower 43.3 deg silhouette in
warm iron-oxide reddish-ochre Dahshur limestone courses, with a north-face (+X)
upper entrance shadow recess.

Anchor: way/39918835 (Red Pyramid), 236.420 x 244.649 m envelope, bearing
341.4567 deg. GRADE at W mid-edge (0.0, 122.3 m; 72.75 m MSL) with -18 m
desert-limestone apron skirt covering all corners (62.1..64.5 m MSL) and a
raised north-axis apron shoulder to stay above the 80.4 m GLO-90 radar smear.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import egypt_palette, stepped_pyramid_tiers  # noqa: E402
from landmark_mesh import export  # noqa: E402

SIZE = (236.420, 244.649)
GRADE = (0.0, 122.3)
BASE_Z = -18.0
Z_GRADE = 0.0
APEX_Z = 104.4
PYRAMID_BASE = 220.0
SUMMIT_SIZE = 3.8


def build(m, lod):
    pal = egypt_palette()

    # 1. Broad Dahshur desert-sand & limestone socket apron (-18 m skirt)
    m.block(0.0, 0.0, BASE_Z, 236.2, 244.4, (Z_GRADE + 0.6) - BASE_Z,
            pal["sand_talus"], top=(226.0, 226.0))
    # Raised north-edge sand/limestone apron shoulder to cover GLO-90's +7.7 m north smear
    m.block(111.5, 0.0, BASE_Z, 12.5, 92.0, 8.2 - BASE_Z,
            pal["sand_talus"], top=(6.0, 68.0))
    m.block(0.0, 0.0, Z_GRADE + 0.4, 223.0, 223.0, 0.5, pal["red_mid"])

    # 2. Shallower 43.3 deg reddish-ochre stepped limestone courses (z = 0.8 .. 104.4 m)
    z0 = Z_GRADE + 0.8
    n_tiers = (38, 18, 8)[lod]
    stepped_pyramid_tiers(
        m, z0, APEX_Z, PYRAMID_BASE, SUMMIT_SIZE, n_tiers,
        (pal["red_ochre"], pal["red_mid"], pal["red_dark"]), lod, batter=0.96,
    )
    m.block(0.0, 0.0, APEX_Z - 0.25, SUMMIT_SIZE + 0.5, SUMMIT_SIZE + 0.5, 0.35,
            pal["red_ochre"])

    # 3. North-face (+X) high entrance opening (at ~28 m height)
    if lod < 2:
        t_ent = (28.0 - z0) / (APEX_Z - z0)
        x_ent = 0.5 * (PYRAMID_BASE * (1.0 - t_ent) + SUMMIT_SIZE * t_ent)
        m.block(x_ent + 0.4, -3.5, 26.8, 3.4, 4.2, 3.6, pal["recess"])
        m.block(x_ent + 0.6, -3.5, 30.3, 3.6, 5.4, 1.4, pal["red_ochre"], top=(3.6, 1.2))


if __name__ == "__main__":
    export("dahshur-red-pyramid", SIZE, build, grade=GRADE)
