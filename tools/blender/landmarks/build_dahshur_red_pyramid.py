"""Red Pyramid of Sneferu at Dahshur — mid-1944 (spec 0025, egypt-delta-1944).

104.4 m high (220 m square base), unmistakable shallower 43.3 deg silhouette in
luminous warm iron-oxide rose-terracotta Dahshur limestone running-bond courses,
a handful of surviving pale Tura limestone base casing blocks, high north-face
(+X) entrance portal at ~28 m, faint mudbrick East Mortuary Temple ruins, and an
organic wind-blown desert talus skirt smoothly absorbing GLO-90's +7.7 m north
radar shoulder.

Anchor: way/39918835 (Red Pyramid), 236.420 x 244.649 m envelope, bearing
341.4567 deg. GRADE at W mid-edge (0.0, 122.3 m; 72.76 m MSL).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_dem import egypt_terrain_z  # noqa: E402
from egypt_pyramids import (  # noqa: E402
    clamp,
    desert_talus_apron,
    egypt_palette,
    fbm2,
    hash01,
    pick_ramp,
    sculpted_pyramid,
    summit_ruin_blocks,
)
from landmark_mesh import export  # noqa: E402

SIZE = (236.420, 244.649)
GRADE = (0.0, 122.3)
BASE_Z = -18.0
Z_GRADE = 0.0
APEX_Z = 104.4
PYRAMID_BASE = 220.0
SUMMIT_SIZE = 3.8


def _red_ridge_fn(x, y):
    """Smooth desert talus shoulder covering GLO-90's +7.67 m North (+X) smear."""
    north_w = clamp((x - 62.0) / 56.0, 0.0, 1.0)
    mid_y = max(0.0, 1.0 - (y / 112.0) ** 2)
    return 8.5 * (north_w ** 1.25) * mid_y


def _red_base_casing_fn(pal):
    """Rare surviving pale cream Tura base casing blocks along the lowest corners/flanks."""
    tura = pal["tura"]

    def _fn(face_idx, u_norm, zm):
        if zm > 5.8:
            return False, None
        # Only sparse lower casing blocks survive at the bottom 2-3 courses
        n = fbm2(u_norm * 40.0 + face_idx * 53.0, zm, 12.0, 311.0)
        if zm < 3.6 and abs(u_norm) < 0.72 and n > 0.62:
            return True, tura
        return False, None

    return _fn


def build(m, lod):
    pal = egypt_palette()
    tz = egypt_terrain_z("dahshur-red-pyramid")
    z0 = Z_GRADE + 0.75

    # 1. DEM-conforming desert sand & scree apron (eliminates North & East GLO-90 bites)
    desert_talus_apron(
        m, SIZE[0], SIZE[1], PYRAMID_BASE - 2.0, PYRAMID_BASE - 2.0,
        BASE_Z, Z_GRADE, pal, lod,
        bank_h=3.6, terrain_z=tz, slope_tan=0.94, scatter_boulders=True, seed=307.0,
    )

    # 2. Shallower 43.3 deg luminous iron-oxide rose-terracotta limestone courses
    n_courses = (60, 24, 9)[lod]
    sculpted_pyramid(
        m, z0, APEX_Z, PYRAMID_BASE, SUMMIT_SIZE, n_courses,
        pal["red"], lod,
        block_len=11.0,
        riser_slope=0.86,
        depth_jitter=0.24,
        corner_erosion=0.52,
        missing_rate=0.035,
        casing_fn=_red_base_casing_fn(pal),
        seed=317.0,
    )

    # 3. Eroded summit masonry blocks
    summit_ruin_blocks(m, APEX_Z, SUMMIT_SIZE, pal["red"], lod, seed=331.0)

    # 4. Iconic high North-face (+X) entrance portal at ~28 m height (4 m east of axis)
    if lod < 2:
        t_ent = (28.0 - z0) / (APEX_Z - z0)
        x_ent = 0.5 * (PYRAMID_BASE * (1.0 - t_ent) + SUMMIT_SIZE * t_ent)
        m.block(x_ent + 0.35, -3.8, 26.6, 3.6, 3.6, 3.4, pal["recess"])
        m.block(x_ent + 0.65, -3.8, 30.0, 3.8, 5.8, 1.35, pal["red"][0], top=(2.8, 2.2))
        m.block(x_ent + 0.65, -6.4, 26.4, 3.2, 1.7, 3.8, pal["red"][1])
        m.block(x_ent + 0.65, -1.2, 26.4, 3.2, 1.7, 3.8, pal["red"][1])

        # Faint mudbrick East (-Y) Mortuary Temple foundation stubs seated on east DEM
        ey = -116.8
        ez = max(tz(0.0, ey) + 0.65, Z_GRADE + 0.4)
        m.block(0.0, ey, BASE_Z, 34.0, 8.6, (ez - BASE_Z) + 0.45,
                pal["sand"][1], top=(31.5, 7.6))
        if lod == 0:
            for k in range(6):
                wx = -13.0 + k * 5.2
                wh = 0.75 + 0.95 * hash01(k * 29.3 + 3.0)
                m.block(wx, ey - 2.6, ez + 0.25, 4.2, 1.5, wh, pal["mudbrick"], top=(3.6, 1.2))
            for sx in (-14.8, 14.8):
                m.block(sx, ey, ez + 0.25, 1.6, 6.2, 1.25, pal["mudbrick"], top=(1.3, 5.6))


if __name__ == "__main__":
    export("dahshur-red-pyramid", SIZE, build, grade=GRADE)
