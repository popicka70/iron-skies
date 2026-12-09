"""Bent Pyramid of Sneferu at Dahshur — mid-1944 (spec 0025, egypt-delta-1944).

101.1 m high (189.4 m base), iconic two-slope bent silhouette: steep 54.5 deg
lower stage rising to the 47.4 m bend line (122.6 m square), then bending to
the shallower 43.4 deg upper pyramid, clad over most faces in smooth pale cream
Tura limestone casing with exposed warm ochre core stone patches.

Anchor: way/39918834 (Bent Pyramid), 205.648 x 204.207 m envelope, bearing
341.3097 deg. GRADE at South mid-edge (-102.8, 0.0 m; 65.78 m MSL) with -14 m
apron skirt covering all corners (60.0..62.0 m MSL).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import egypt_palette, stepped_pyramid_tiers  # noqa: E402
from landmark_mesh import export  # noqa: E402

SIZE = (205.648, 204.207)
GRADE = (-102.8, 0.0)
BASE_Z = -14.0
Z_GRADE = 0.0
PYRAMID_BASE = 189.4
BEND_Z = 47.4
BEND_WIDTH = 122.6
APEX_Z = 101.1
SUMMIT_SIZE = 4.2


def build(m, lod):
    pal = egypt_palette()

    # 1. Dahshur limestone/sand plateau apron & -14 m skirt
    m.block(0.0, 0.0, BASE_Z, 205.4, 204.0, (Z_GRADE + 0.5) - BASE_Z,
            pal["sand_talus"], top=(195.0, 195.0))
    m.block(0.0, 0.0, Z_GRADE + 0.3, 191.5, 191.5, 0.45, pal["tura_warm"])

    z0 = Z_GRADE + 0.7
    # 2. Lower steep 54.5 deg stage (z = 0.7 .. 47.4 m) — smooth cream Tura casing
    #    with stepped masonry core bands exposed on lower corners
    if lod == 2:
        m.block(0.0, 0.0, z0, PYRAMID_BASE, PYRAMID_BASE, (BEND_Z - z0) + 0.05,
                pal["tura"], top=(BEND_WIDTH, BEND_WIDTH))
        m.block(0.0, 0.0, BEND_Z, BEND_WIDTH, BEND_WIDTH, (APEX_Z - BEND_Z) + 0.05,
                pal["tura_warm"], top=(SUMMIT_SIZE, SUMMIT_SIZE))
    else:
        n_low = 14 if lod == 0 else 7
        stepped_pyramid_tiers(
            m, z0, BEND_Z, PYRAMID_BASE, BEND_WIDTH, n_low,
            (pal["tura"], pal["tura"], pal["tura_warm"], pal["core_light"]),
            lod, batter=0.90,
        )
        # Subtle projecting bevelled cornice line at the 47.4 m bend angle change
        m.block(0.0, 0.0, BEND_Z - 0.35, BEND_WIDTH + 0.9, BEND_WIDTH + 0.9, 0.75,
                pal["tura_warm"], top=(BEND_WIDTH + 0.1, BEND_WIDTH + 0.1))

        # 3. Upper shallower 43.4 deg stage (z = 47.4 .. 101.1 m)
        n_hi = 16 if lod == 0 else 8
        stepped_pyramid_tiers(
            m, BEND_Z, APEX_Z, BEND_WIDTH, SUMMIT_SIZE, n_hi,
            (pal["tura"], pal["tura_warm"], pal["tura"], pal["core_light"]),
            lod, batter=0.92,
        )
        # Surviving smooth Tura casing veneer panels on upper & lower middle faces
        if lod == 0:
            for side in (-1.0, 1.0):
                # Lower west/east and north/south smooth casing patches
                m.block(side * 79.0, 0.0, 1.2, 6.0, 96.0, 34.0,
                        pal["tura"], top=(2.0, 56.0))
                m.block(0.0, side * 79.0, 1.2, 96.0, 6.0, 34.0,
                        pal["tura"], top=(56.0, 2.0))

    m.block(0.0, 0.0, APEX_Z - 0.2, SUMMIT_SIZE + 0.4, SUMMIT_SIZE + 0.4, 0.3,
            pal["tura_warm"])


if __name__ == "__main__":
    export("dahshur-bent-pyramid", SIZE, build, grade=GRADE)
