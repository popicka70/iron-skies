"""Meidum Pyramid — mid-1944 (spec 0025, egypt-delta-1944).

65.0 m high, surreal steep 3-stepped limestone core tower (stages E5, E6, E7,
~74 deg battered internal backing faces) rising dramatically out of a broad,
radial-gullied conical mound of collapsed outer-casing limestone debris and
golden Sahara sand above the GLO-90 hill (51..58 m MSL).

Anchor: way/89034641 (Maidun Pyramid), 71.894 x 75.560 m envelope (inner tower
& upper talus collar), bearing 340.7175 deg. GRADE at East rim (0.0, -37.7 m;
58.14 m MSL).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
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

SIZE = (71.894, 75.560)
GRADE = (0.0, -37.7)
BASE_Z = -16.0
Z_GRADE = 0.0
APEX_Z = 65.0


def _meidum_talus_mound(m, pal, lod):
    """Build Meidum's iconic gullied conical debris & sand mound (-16 m -> ~24.5 m)."""
    if lod == 2:
        m.block(0.0, 0.0, BASE_Z, 71.6, 75.2, (Z_GRADE + 0.6) - BASE_Z,
                pal["sand"][1], top=(67.5, 69.5))
        m.block(0.0, 0.0, Z_GRADE + 0.4, 67.5, 69.5, 23.8,
                pal["sand"][2], top=(46.2, 46.2))
        return

    n_ang = 32 if lod == 0 else 16
    n_z = 8 if lod == 0 else 5
    hx_base = SIZE[0] * 0.5 - 0.12
    hy_base = SIZE[1] * 0.5 - 0.12
    h_collar = 23.2  # inner collar half-width tucked tightly into E5 (46.6 m)

    # Ring heights from buried skirt (-16 m) up to wavy debris collar (~24.5 m)
    z_fracs = [0.0] + [0.16 + 0.84 * (k / (n_z - 1)) for k in range(1, n_z)]
    rings = []
    for zi, zf in enumerate(z_fracs):
        ring = []
        for ai in range(n_ang):
            ang = (ai / n_ang) * math.tau
            ca, sa = math.cos(ang), math.sin(ang)
            # Superellipse perimeter smoothly morphing from rectangular OSM footprint at base
            # to a rounded-square heaped talus collar hugging the E5 tower at top
            p_exp = 6.0 * (1.0 - zf) + 3.4 * zf
            scale_sq = (abs(ca) ** p_exp + abs(sa) ** p_exp) ** (-1.0 / p_exp)
            ux = ca * scale_sq
            uy = sa * scale_sq

            if zi == 0:
                px = ux * hx_base
                py = uy * hy_base
                pz = BASE_Z
            else:
                t_up = clamp((zf - 0.16) / 0.84, 0.0, 1.0)
                # Concave natural angle-of-repose debris profile
                prof = t_up ** 0.86
                hx = hx_base * (1.0 - prof) + (h_collar - 0.9) * prof
                hy = hy_base * (1.0 - prof) + (h_collar - 0.9) * prof
                # Radial erosion gullies and slumped limestone scree lobes along the flanks
                gully = (
                    0.55 * math.sin(ang * 4.0 + 0.35)
                    + 0.35 * math.sin(ang * 9.0 - 0.8)
                    + (fbm2(ca * 18.0, sa * 18.0, 7.5, 401.0) - 0.5) * 2.2
                )
                rad_mod = 1.0 + 0.045 * gully * math.sin(t_up * math.pi)
                px = clamp(ux * hx * rad_mod, -hx_base, hx_base)
                py = clamp(uy * hy * rad_mod, -hy_base, hy_base)
                # Debris heaps ~2.5 m higher at mid-faces (where collapsed casing slid down)
                # than at exposed corners
                mid_face = 1.0 - 0.55 * abs(math.sin(2.0 * ang))
                z_base_ring = Z_GRADE + t_up * 23.8
                z_wave = (1.8 * mid_face + 1.3 * gully) * (t_up ** 1.15)
                pz = z_base_ring + z_wave
            ring.append((px, py, pz))
        rings.append(ring)

    def _mound_mat(iz, iu, x, y, z, nx, ny, nz):
        # Mix golden desert sand drifts with pale crushed limestone scree streaks
        n = fbm2(x, y, 14.0, 419.0)
        # Upper collar & steeper scree tongues show more crushed limestone debris
        scree_w = clamp((z - 6.0) / 22.0, 0.0, 1.0) * 0.35 + (1.0 - clamp(nz, 0.0, 1.0)) * 0.30
        if n + scree_w > 0.78:
            return pick_ramp(pal["giza"], clamp(0.15 + 0.55 * n, 0.05, 0.85))
        return pick_ramp(pal["sand"], clamp(0.12 + 0.58 * n + scree_w * 0.45, 0.02, 0.98))

    add_loft_grid(m, rings, _mound_mat, closed_u=True, cap_bottom=False, cap_top=True, smooth=True)

    # Scatter tumbled limestone boulders protruding from the collapsed casing debris slope
    if lod == 0:
        for k in range(36):
            ang = hash01(k * 17.9 + 5.0) * math.tau
            t_r = 0.18 + 0.72 * hash01(k * 31.3 + 11.0)
            r = 34.5 * (1.0 - t_r) + 23.8 * t_r
            bx = clamp(math.cos(ang) * r, -hx_base + 2.0, hx_base - 2.0)
            by = clamp(math.sin(ang) * r, -hy_base + 2.0, hy_base - 2.0)
            bz = Z_GRADE + t_r * 22.5 - 0.5
            bw = 1.2 + 2.1 * hash01(k * 43.7)
            bl = 1.0 + 1.8 * hash01(k * 59.1)
            bh = 0.7 + 1.3 * hash01(k * 71.3)
            mat = pick_ramp(pal["giza"], 0.15 + 0.65 * hash01(k * 83.9))
            m.block(bx, by, bz, bw, bl, bh, mat, top=(bw * 0.70, bl * 0.68))


def _meidum_casing_fn(pal, stage_id):
    """Dressed smooth-battered internal backing faces of E5/E6 with eroded broken corners."""
    tura = pal["tura"]

    def _fn(face_idx, u_norm, zm):
        # E5 & E6 preserve crisp smooth dressed backing stone across most of each face,
        # with weathered ragged erosion near corners and vertical settlement fractures.
        n = fbm2(u_norm * 32.0 + face_idx * 47.0, zm * 1.1, 8.5, 431.0 + stage_id * 19.0)
        corner_wear = clamp((abs(u_norm) - 0.76) / 0.24, 0.0, 1.0)
        score = n * 0.52 + corner_wear * 0.62
        if score > 0.64:
            return False, None
        return True, tura

    return _fn


def _meidum_step_scree(m, z_ledge, outer_w, inner_w, pal, lod, seed):
    """Sloped rubble & sand apron heaped onto the wide E5/E6 and E6/E7 step shelves."""
    if lod == 2:
        m.block(0.0, 0.0, z_ledge - 0.15, outer_w + 0.4, outer_w + 0.4, 0.35, pal["sand"][2])
        return
    ho = outer_w * 0.5
    hi = inner_w * 0.5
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
    rings = []
    for f_in, z_add in ((0.02, -0.05), (0.55, 0.45), (1.06, 1.55)):
        ring = []
        for sx, sy in loop:
            px = sx * (ho * (1.0 - f_in) + hi * f_in)
            py = sy * (ho * (1.0 - f_in) + hi * f_in)
            dz = (fbm2(px, py, 9.0, seed) - 0.35) * 0.85 * f_in
            ring.append((px, py, z_ledge + z_add + dz))
        rings.append(ring)

    def _mat(iz, iu, x, y, z, nx, ny, nz):
        return pick_ramp(pal["sand"], clamp(0.20 + 0.60 * fbm2(x, y, 10.0, seed + 7.0), 0.05, 0.95))

    add_loft_grid(m, rings, _mat, closed_u=True, cap_bottom=False, cap_top=False, smooth=True)


def build(m, lod):
    pal = egypt_palette()

    # 1. Iconic broad radial-gullied conical limestone debris & sand talus mound
    _meidum_talus_mound(m, pal, lod)

    # 2. Lower exposed tower stage (E5: z = 20.5 .. 36.8 m) — steep smooth-battered backing
    #    Starts slightly inside talus collar (20.5 m) so zero seam opens anywhere.
    n_e5 = (14, 6, 2)[lod]
    sculpted_pyramid(
        m, 20.5, 36.8, 47.4, 41.8, n_e5,
        pal["giza"], lod,
        block_len=5.8,
        riser_slope=0.84,
        depth_jitter=0.22,
        corner_erosion=0.78,
        missing_rate=0.05,
        casing_fn=_meidum_casing_fn(pal, 1),
        seed=443.0,
    )
    _meidum_step_scree(m, 36.75, 42.0, 35.6, pal, lod, seed=457.0)

    # 3. Tall dramatic middle tower stage (E6: z = 36.8 .. 52.0 m) — steep battered shaft
    n_e6 = (14, 6, 2)[lod]
    sculpted_pyramid(
        m, 36.8, 52.0, 35.8, 30.8, n_e6,
        pal["giza"], lod,
        block_len=5.2,
        riser_slope=0.84,
        depth_jitter=0.24,
        corner_erosion=0.82,
        missing_rate=0.06,
        casing_fn=_meidum_casing_fn(pal, 2),
        seed=461.0,
    )
    _meidum_step_scree(m, 51.95, 31.0, 24.4, pal, lod, seed=467.0)

    # 4. Heavily eroded ruined upper core stump (E7: z = 52.0 .. 65.0 m)
    #    Outer smooth mantle collapsed away here, leaving jagged rough stepped core masonry.
    n_e7 = (12, 5, 2)[lod]
    sculpted_pyramid(
        m, 52.0, APEX_Z, 24.6, 16.8, n_e7,
        pal["giza"], lod,
        block_len=4.6,
        riser_slope=0.52,
        depth_jitter=0.48,
        corner_erosion=1.15,
        missing_rate=0.14,
        seed=479.0,
    )
    summit_ruin_blocks(m, APEX_Z, 16.6, pal["giza"], lod, seed=491.0)

    # 5. North-face (+X) descending-passage entrance opening & tiny East offering chapel stub
    if lod < 2:
        m.block(22.9, 0.0, 24.8, 2.4, 2.4, 2.6, pal["recess"])
        m.block(23.1, 0.0, 27.3, 2.6, 3.8, 0.95, pal["tura"][2])
        # Tiny preserved east mortuary shrine protruding slightly from east talus base
        m.block(0.0, -30.5, Z_GRADE + 1.5, 7.2, 5.4, 3.6, pal["tura"][2], top=(6.6, 4.8))
        m.block(0.0, -33.0, Z_GRADE + 2.0, 2.0, 1.2, 2.1, pal["recess"])


if __name__ == "__main__":
    export("meidum-pyramid", SIZE, build, grade=GRADE)
