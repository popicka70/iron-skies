"""Bent Pyramid of Sneferu at Dahshur — mid-1944 (spec 0025, egypt-delta-1944).

101.1 m high (189.4 m base), iconic two-slope bent silhouette: steep 54.5 deg
lower stage rising to the 47.4 m bend line (122.6 m square), then bending to
the shallower 43.4 deg upper pyramid. Retains ~75% of its smooth dressed Tura
limestone outer casing with organically ragged stripped patches exposing
recessed golden-ochre core masonry, twin north & west entrances, east stelae
offering chapel ruin, and a wind-blown desert talus skirt.

Anchor: way/39918834 (Bent Pyramid), 205.648 x 204.207 m envelope, bearing
341.3097 deg. GRADE at South mid-edge (-102.8, 0.0 m; 65.79 m MSL).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import (  # noqa: E402
    clamp,
    desert_talus_apron,
    egypt_palette,
    fbm2,
    pick_ramp,
    sculpted_pyramid,
    summit_ruin_blocks,
)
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


def _bent_ridge_fn(x, y):
    """Smoothly cover GLO-90's +2.64 m East (-Y) mid-edge ridge."""
    east_w = clamp((-y - 68.0) / 34.0, 0.0, 1.0)
    mid_x = max(0.0, 1.0 - (x / 92.0) ** 2)
    return 3.1 * east_w * mid_x


def _bent_casing_fn(pal):
    """Authentic Bent Pyramid smooth Tura casing (~75% intact) with ragged stripped core patches."""
    tura = pal["tura"]

    def _fn(face_idx, u_norm, zm):
        # Coherent organic patch noise along each face (never rectangular stickers!)
        patch = fbm2(u_norm * 55.0 + face_idx * 91.0, zm * 0.85, 22.0, 107.0)
        fine = fbm2(u_norm * 85.0 - face_idx * 37.0, zm * 1.4, 9.5, 149.0)
        val = 0.70 * patch + 0.30 * fine

        # Corner arrises have weathered robbed casing strips (ragged jagged edges)
        corner_strip = clamp((abs(u_norm) - 0.78) / 0.22, 0.0, 1.0)
        # Lowest base courses (z < 9..16 m) were heavily quarried for village limestone
        base_strip = clamp((13.5 - zm) / 13.5, 0.0, 1.0)
        # Extreme summit crown stripped to rough core
        top_strip = clamp((zm - 92.0) / 9.0, 0.0, 1.0)
        # Slight horizontal weathering scar just below/at the 47.4 m bend transition
        bend_strip = max(0.0, 1.0 - abs(zm - BEND_Z) / 3.8) * 0.24

        # Face-specific famous robbed patches (South/West lower corner scars, East upper scar)
        face_bias = 0.0
        if face_idx == 2 and zm < 36.0 and u_norm < 0.25:
            face_bias += 0.26 * (1.0 - zm / 36.0)
        elif face_idx == 3 and zm < 40.0 and u_norm > -0.20:
            face_bias += 0.22 * (1.0 - zm / 40.0)
        elif face_idx == 1 and 48.0 < zm < 78.0 and -0.35 < u_norm < 0.45:
            face_bias += 0.20

        # Stripped threshold: > 0 means exposed core, <= 0 means intact smooth Tura casing
        strip_score = (
            val * 0.58
            + corner_strip * 0.42
            + base_strip * 0.48
            + top_strip * 0.65
            + bend_strip
            + face_bias
        )
        if strip_score > 0.62:
            return False, None
        return True, tura

    return _fn


def build(m, lod):
    pal = egypt_palette()
    z0 = Z_GRADE + 0.65

    # 1. Organic desert sand & scree talus apron (-14 m skirt, covers East GLO-90 ridge)
    desert_talus_apron(
        m, SIZE[0], SIZE[1], PYRAMID_BASE - 2.0, PYRAMID_BASE - 2.0,
        BASE_Z, Z_GRADE, pal, lod,
        bank_h=3.6, ridge_fn=_bent_ridge_fn, scatter_boulders=True, seed=211.0,
    )

    casing_fn = _bent_casing_fn(pal)

    # 2. Lower steep 54.5 deg stage (z = 0.65 .. 47.4 m)
    n_low = (28, 12, 5)[lod]
    sculpted_pyramid(
        m, z0, BEND_Z, PYRAMID_BASE, BEND_WIDTH, n_low,
        pal["giza"], lod,
        block_len=10.5,
        riser_slope=0.58,
        depth_jitter=0.35,
        corner_erosion=0.52,
        missing_rate=0.05,
        casing_fn=casing_fn,
        seed=223.0,
    )

    # 3. Upper shallower 43.4 deg stage (z = 47.4 .. 101.1 m)
    n_hi = (30, 13, 6)[lod]
    sculpted_pyramid(
        m, BEND_Z, APEX_Z, BEND_WIDTH, SUMMIT_SIZE, n_hi,
        pal["giza"], lod,
        block_len=10.0,
        riser_slope=0.58,
        depth_jitter=0.32,
        corner_erosion=0.50,
        missing_rate=0.04,
        casing_fn=casing_fn,
        seed=239.0,
    )

    # 4. Eroded summit capstone ruin
    summit_ruin_blocks(m, APEX_Z, SUMMIT_SIZE, pal["tura"], lod, seed=251.0)

    # 5. Iconic twin entrances (North +X at 11.8 m; unique West +Y at 33.3 m) & East chapel stubs
    if lod < 2:
        # North entrance on steep lower face (+X)
        t_n = (11.8 - z0) / (BEND_Z - z0)
        x_n = 0.5 * (PYRAMID_BASE * (1.0 - t_n) + BEND_WIDTH * t_n)
        m.block(x_n + 0.55, 0.0, 10.6, 2.6, 3.0, 2.9, pal["recess"])
        m.block(x_n + 0.70, 0.0, 13.4, 2.8, 4.4, 1.15, pal["tura"][1])

        # Unique West entrance on steep lower face (+Y, high at 33.3 m)
        t_w = (33.3 - z0) / (BEND_Z - z0)
        y_w = 0.5 * (PYRAMID_BASE * (1.0 - t_w) + BEND_WIDTH * t_w)
        m.block(-12.0, y_w + 0.55, 32.1, 3.0, 2.6, 2.8, pal["recess"])
        m.block(-12.0, y_w + 0.70, 34.8, 4.4, 2.8, 1.1, pal["tura"][0])

        # Small East (-Y) offering chapel ruin & twin limestone round-topped stelae stubs
        ey = -97.6
        ez = Z_GRADE + 2.8
        m.block(0.0, ey, BASE_Z, 18.0, 6.8, (ez - BASE_Z) + 0.4, pal["plateau"], top=(16.5, 5.8))
        m.block(-5.5, ey, ez + 0.3, 1.6, 5.2, 1.8, pal["mudbrick"], top=(1.3, 4.8))
        m.block(5.5, ey, ez + 0.3, 1.6, 5.2, 1.8, pal["mudbrick"], top=(1.3, 4.8))
        if lod == 0:
            # Twin weathered stelae remnants flanking the offering altar
            for sx in (-2.4, 2.4):
                m.block(sx, ey - 1.1, ez + 0.3, 1.35, 0.72, 3.2, pal["tura"][2], top=(1.15, 0.58))
            m.block(0.0, ey + 0.8, ez + 0.3, 2.4, 1.8, 1.05, pal["tura"][1])


if __name__ == "__main__":
    export("dahshur-bent-pyramid", SIZE, build, grade=GRADE)
