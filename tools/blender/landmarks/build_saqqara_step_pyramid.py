"""Step Pyramid of Djoser at Saqqara — mid-1944 (spec 0025, egypt-delta-1944).

62.5 m high, 6-stepped rectangular weathered limestone mastaba pyramid
(109 m N-S x 121 m E-W core; 123.0 x 133.4 m OSM footprint with north mortuary
temple ruin & inclined Serdab chamber) built in fine running-bond Saqqara
limestone courses with historical masonry slumping, eroded corners, wind-blown
terrace scree cushions, and a battered limestone enclosure plinth.

Anchor: way/33909574 (Pyramid of Djoser), 122.999 x 133.398 m envelope,
bearing 345.1515 deg. GRADE at NW rim (30.7, 66.7 m; 59.66 m MSL).
"""

import math
import sys
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_dem import egypt_terrain_z  # noqa: E402
from egypt_pyramids import (  # noqa: E402
    add_loft_grid,
    clamp,
    egypt_palette,
    fbm2,
    hash01,
    pick_ramp,
    sculpted_pyramid,
    summit_ruin_blocks,
)
from landmark_mesh import export  # noqa: E402

SIZE = (122.999, 133.398)
GRADE = (30.7, 66.7)
BASE_Z = -10.0
Z_GRADE = 0.0

# 13-vertex CCW base ring from way/33909574 (local metres)
DJOSER_RING = (
    (59.45, 66.69), (-61.50, 66.70), (-61.45, -1.39), (-61.42, -66.70),
    (-9.61, -66.69), (12.03, -66.70), (53.44, -66.70), (53.40, -26.33),
    (59.51, -26.34), (61.50, -26.34), (61.49, -11.60), (59.51, -11.61),
    (59.48, 23.74),
)

# 6 authentic battered mastaba tiers: (z_bot, z_top, x_bot, y_bot, x_top, y_top)
TIERS = (
    (0.45, 11.2, 111.0, 123.0, 105.8, 117.8),
    (11.0, 21.8, 93.2, 105.0, 88.2, 100.0),
    (21.6, 32.4, 75.6, 86.6, 70.8, 81.8),
    (32.2, 43.0, 58.2, 68.6, 53.8, 64.2),
    (42.8, 53.0, 41.6, 51.0, 37.8, 47.2),
    (52.8, 62.5, 25.6, 34.0, 21.2, 29.4),
)


def _extrude_ring(m, ring, tz, z_bot, mat):
    n = len(ring)
    tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in ring]])
    top_zs = [tz(x, y) - 0.15 for x, y in ring]
    verts = [(x, y, z_bot) for x, y in ring] + [(x, y, z) for (x, y), z in zip(ring, top_zs)]
    faces = [(c, b, a) for a, b, c in tris]
    faces.extend((n + a, n + b, n + c) for a, b, c in tris)
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    m.add(verts, faces, mat)


def _terrace_scree_cushion(m, cx, cy, z_ledge, ox, oy, ix, iy, pal, lod, seed):
    """Bank wind-blown sand and tumbled Saqqara limestone scree onto a step terrace."""
    if lod == 2:
        m.block(cx, cy, z_ledge - 0.15, ox + 0.3, oy + 0.3, 0.30, pal["sand"][1])
        return
    per = 8 if lod == 0 else 4
    loop = []
    for k in range(per):
        loop.append((1.0, -1.0 + 2.0 * k / per))
    for k in range(per):
        loop.append((1.0 - 2.0 * k / per, 1.0))
    for k in range(per):
        loop.append((-1.0, 1.0 - 2.0 * k / per))
    for k in range(per):
        loop.append((-1.0 + 2.0 * k / per, -1.0))

    hox, hoy = ox * 0.5, oy * 0.5
    hix, hiy = ix * 0.5, iy * 0.5
    rings = []
    # Outer terrace lip -> mid scree bench -> heaped cushion tucked into next tier
    for frac_in, z_off, drift_amp in ((0.03, -0.05, 0.28), (0.52, 0.42, 0.55), (1.06, 1.25, 0.85)):
        ring = []
        for sx, sy in loop:
            px = cx + sx * (hox * (1.0 - frac_in) + hix * frac_in)
            py = cy + sy * (hoy * (1.0 - frac_in) + hiy * frac_in)
            # Slightly thicker scree drifts at mid-faces than exposed corners
            mid_w = 1.0 - 0.40 * min(abs(sx), abs(sy))
            dz = (fbm2(px, py, 16.0, seed) - 0.35) * drift_amp * mid_w
            ring.append((px, py, z_ledge + z_off + max(-0.15, dz)))
        rings.append(ring)

    def _mat(iz, iu, x, y, z, nx, ny, nz):
        t = clamp(0.22 + 0.58 * fbm2(x, y, 14.0, seed + 19.0) + (1.0 - clamp(nz, 0.0, 1.0)) * 0.25, 0.02, 0.98)
        return pick_ramp(pal["sand"], t)

    add_loft_grid(m, rings, _mat, closed_u=True, cap_bottom=False, cap_top=False, smooth=True)


def _djoser_slump_fn(tier_idx):
    """Subtle historical collapsed masonry pockets on Djoser's 1944 weathered faces."""
    def _fn(face_idx, u_norm, zm):
        # Historic collapsed accretion scars on lower South (-X, fi=2), West (+Y, fi=3),
        # and mid-East (-Y, fi=1) flanks — gives authentic tumbled 1944 archaeological look.
        if tier_idx == 0 and face_idx == 2 and -0.45 < u_norm < 0.35:
            n = fbm2(u_norm * 20.0, zm, 8.0, 41.0)
            if n > 0.46:
                return (n - 0.46) * 5.2
        if tier_idx in (0, 1) and face_idx == 3 and -0.30 < u_norm < 0.50:
            n = fbm2(u_norm * 18.0, zm, 9.0, 73.0)
            if n > 0.52:
                return (n - 0.52) * 4.2
        if tier_idx == 1 and face_idx == 1 and -0.55 < u_norm < 0.10:
            n = fbm2(u_norm * 18.0, zm, 8.5, 97.0)
            if n > 0.54:
                return (n - 0.54) * 3.6
        if tier_idx == 2 and face_idx == 2 and -0.25 < u_norm < 0.40:
            n = fbm2(u_norm * 16.0, zm, 7.5, 113.0)
            if n > 0.55:
                return (n - 0.55) * 3.2
        return 0.0
    return _fn


def build(m, lod):
    pal = egypt_palette()
    saqqara = pal["saqqara"]
    tz = egypt_terrain_z("saqqara-step-pyramid")

    # 1. Exact 13-vertex Saqqara limestone terrace socket conforming softly below local sand
    _extrude_ring(m, DJOSER_RING, tz, BASE_Z, pal["sand"][0])

    # Ground-level drifted limestone rubble / sand apron banking around tier 1 base
    cx, cy = -3.0, 0.0
    if lod < 2:
        _terrace_scree_cushion(m, cx, cy, Z_GRADE + 0.10, 121.0, 131.5, 109.8, 121.8, pal, lod, seed=9.0)

    # 2. Six monumental battered stepped mastaba tiers in fine coursed Saqqara limestone
    courses_per_tier = (7, 4, 1)[lod]
    for idx, (zb, zt, xb, yb, xt, yt) in enumerate(TIERS):
        if lod == 2:
            mat = saqqara[idx % 3]
            m.block(cx, cy, zb, xb, yb, (zt - zb) + 0.08, mat, top=(xt, yt))
        else:
            sculpted_pyramid(
                m,
                zb,
                zt,
                xb,
                xt,
                courses_per_tier,
                saqqara,
                lod,
                base_l=yb,
                top_l=yt,
                cx=cx,
                cy=cy,
                block_len=6.8,
                riser_slope=0.78,
                depth_jitter=0.24,
                corner_erosion=0.62 + 0.05 * idx,
                missing_rate=0.055,
                breach_fn=_djoser_slump_fn(idx),
                seed=61.0 + idx * 17.3,
            )
            # Step terrace scree cushion bridging tier idx top to tier idx+1 base
            if idx < len(TIERS) - 1:
                _, _, nxb, nyb, _, _ = TIERS[idx + 1]
                _terrace_scree_cushion(
                    m, cx, cy, zt - 0.05, xt, yt, nxb, nyb, pal, lod, seed=21.0 + idx * 11.7
                )
            else:
                summit_ruin_blocks(
                    m, zt, xt * 0.88, saqqara, lod, cx=cx, cy=cy, seed=89.0
                )

    # Scattered fallen limestone rubble chunks on the wide lower step ledges & base
    if lod == 0:
        for idx in range(len(TIERS) - 1):
            _, zt, _, _, xt, yt = TIERS[idx]
            _, _, nxb, nyb, _, _ = TIERS[idx + 1]
            for k in range(10):
                h0 = hash01(idx * 31.3 + k * 17.7)
                h1 = hash01(idx * 19.1 + k * 29.3)
                side = k % 4
                if side in (0, 2):
                    sx = 1.0 if side == 0 else -1.0
                    bx = cx + sx * (0.5 * nxb + 0.35 + h0 * max(0.5, 0.5 * (xt - nxb) - 1.2))
                    by = cy + (h1 * 1.8 - 0.9) * (0.5 * nyb)
                else:
                    sy = 1.0 if side == 1 else -1.0
                    by = cy + sy * (0.5 * nyb + 0.35 + h0 * max(0.5, 0.5 * (yt - nyb) - 1.2))
                    bx = cx + (h1 * 1.8 - 0.9) * (0.5 * nxb)
                bw = 1.1 + 1.5 * hash01(k * 43.1 + idx)
                bh = 0.55 + 0.85 * hash01(k * 59.3 + idx)
                m.block(bx, by, zt - 0.15, bw, bw * 0.85, bh, pick_ramp(saqqara, 0.25 + 0.55 * h0),
                        top=(bw * 0.72, bw * 0.65))

    # 3. North-side (+X) Serdab shrine & ruined North Mortuary Temple inside DJOSER_RING
    if lod < 2:
        # Inclined Serdab chamber nestled against Tier 1 north-east base
        m.block(56.2, -18.5, Z_GRADE + 0.40, 7.6, 12.6, 3.35, saqqara[1], top=(5.6, 11.4))
        m.block(59.4, -18.5, Z_GRADE + 1.05, 1.3, 2.8, 2.1, pal["recess"])
        # Low Serdab courtyard enclosure walls
        m.block(59.6, -24.8, Z_GRADE + 0.40, 3.2, 1.4, 2.1, saqqara[2], top=(2.8, 1.2))
        m.block(59.6, -12.2, Z_GRADE + 0.40, 3.2, 1.4, 2.1, saqqara[2], top=(2.8, 1.2))

        # Ruined North Mortuary Temple platform & segmented low walls
        m.block(55.4, 15.0, Z_GRADE + 0.40, 7.8, 42.0, 0.75, pal["sand"][2])
        n_w = 7 if lod == 0 else 4
        for k in range(n_w):
            wy = -4.0 + k * (38.0 / n_w)
            wh = 1.15 + 1.65 * hash01(k * 23.7 + 5.0)
            m.block(58.4, wy, Z_GRADE + 0.85, 1.65, 4.4, wh, pick_ramp(saqqara, 0.2 + 0.55 * hash01(k * 13.1)),
                    top=(1.35, 3.9))
        if lod == 0:
            # Engaged column drum stubs & ruined interior court partition walls
            for k in range(6):
                wy = -1.5 + k * 6.4
                m.block(54.8, wy, Z_GRADE + 0.85, 3.6, 1.15, 0.9 + 1.1 * hash01(k * 37.1), saqqara[2])
                col_h = 0.95 + 0.8 * hash01(k * 47.3)
                m.beam((56.8, wy + 2.6, Z_GRADE + 0.85),
                       (56.8, wy + 2.6, Z_GRADE + 0.85 + col_h),
                       0.92, saqqara[0], sides=8)

        # Low stepped south/west courtyard enclosure wall ruins along DJOSER_RING perimeter
        if lod == 0:
            for k in range(8):
                wy = -56.0 + k * 15.5
                wh = 0.85 + 1.15 * hash01(k * 19.3 + 9.0)
                m.block(-60.2, wy, Z_GRADE + 0.40, 1.5, 9.8, wh, pick_ramp(saqqara, 0.25 + 0.5 * hash01(k * 7.7)),
                        top=(1.2, 8.8))


if __name__ == "__main__":
    export("saqqara-step-pyramid", SIZE, build, grade=GRADE)
