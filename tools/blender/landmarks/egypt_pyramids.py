"""Shared archaeological masonry & desert terrain helpers for Egyptian monuments.

Original colour-only PBR geometry (zero textures, Protected ADR-0015) calibrated
for Iron Skies' physical atmosphere and AgX tonemapping (all light stone tones
<= 0.43 linear RGB). Replaces giant uniform zebra-striped pyramid steps with
running-bond weathered limestone blocks, organic 3D geological colour mottling,
eroded arris corners, smooth bevelled Tura casing mantles with ragged break
lines, carved demolition breaches, and wind-blown desert sand/scree talus skirts.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import material  # noqa: E402


# ------------------------------------------------------------------ numerics

def hash01(v):
    return (math.sin(v * 12.9898 + 78.233) * 43758.5453) % 1.0


def hash3(x, y, z):
    return hash01(x * 127.1 + y * 311.7 + z * 74.7)


def _lat2(ix, iy, seed):
    return hash01(ix * 127.1 + iy * 311.7 + seed * 74.7)


def vnoise2(x, y, scale, seed=0.0):
    fx, fy = x / scale, y / scale
    ix, iy = math.floor(fx), math.floor(fy)
    tx, ty = fx - ix, fy - iy
    tx = tx * tx * (3.0 - 2.0 * tx)
    ty = ty * ty * (3.0 - 2.0 * ty)
    a = _lat2(ix, iy, seed)
    b = _lat2(ix + 1, iy, seed)
    c = _lat2(ix, iy + 1, seed)
    d = _lat2(ix + 1, iy + 1, seed)
    return (a * (1.0 - tx) + b * tx) * (1.0 - ty) + (c * (1.0 - tx) + d * tx) * ty


def _lat3(ix, iy, iz, seed):
    return hash01(ix * 127.1 + iy * 311.7 + iz * 191.9 + seed * 74.7)


def vnoise3(x, y, z, scale, seed=0.0):
    fx, fy, fz = x / scale, y / scale, z / scale
    ix, iy, iz = math.floor(fx), math.floor(fy), math.floor(fz)
    tx, ty, tz = fx - ix, fy - iy, fz - iz
    tx = tx * tx * (3.0 - 2.0 * tx)
    ty = ty * ty * (3.0 - 2.0 * ty)
    tz = tz * tz * (3.0 - 2.0 * tz)
    c000 = _lat3(ix, iy, iz, seed)
    c100 = _lat3(ix + 1, iy, iz, seed)
    c010 = _lat3(ix, iy + 1, iz, seed)
    c110 = _lat3(ix + 1, iy + 1, iz, seed)
    c001 = _lat3(ix, iy, iz + 1, seed)
    c101 = _lat3(ix + 1, iy, iz + 1, seed)
    c011 = _lat3(ix, iy + 1, iz + 1, seed)
    c111 = _lat3(ix + 1, iy + 1, iz + 1, seed)
    x00 = c000 * (1.0 - tx) + c100 * tx
    x10 = c010 * (1.0 - tx) + c110 * tx
    x01 = c001 * (1.0 - tx) + c101 * tx
    x11 = c011 * (1.0 - tx) + c111 * tx
    return (x00 * (1.0 - ty) + x10 * ty) * (1.0 - tz) + (x01 * (1.0 - ty) + x11 * ty) * tz


def fbm2(x, y, scale, seed=0.0):
    return (
        0.55 * vnoise2(x, y, scale, seed)
        + 0.30 * vnoise2(x, y, scale * 0.43, seed + 17.3)
        + 0.15 * vnoise2(x, y, scale * 0.19, seed + 41.9)
    )


def fbm3(x, y, z, scale, seed=0.0):
    return (
        0.55 * vnoise3(x, y, z, scale, seed)
        + 0.30 * vnoise3(x, y, z, scale * 0.41, seed + 23.1)
        + 0.15 * vnoise3(x, y, z, scale * 0.18, seed + 57.7)
    )


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def pick_ramp(ramp, t):
    idx = int(clamp(t, 0.0, 0.9999) * len(ramp))
    return ramp[idx]


# ------------------------------------------------------------------ palette

def egypt_palette():
    """Return AgX-calibrated (<= 0.43 linear RGB) sunlit Egyptian stone & Sahara sand."""
    giza = (
        material("Giza nummulitic sunlit 0", (0.428, 0.362, 0.242), 0.92),
        material("Giza nummulitic buff 1", (0.412, 0.344, 0.226), 0.93),
        material("Giza warm honey 2", (0.394, 0.326, 0.210), 0.93),
        material("Giza ochre core 3", (0.374, 0.306, 0.194), 0.94),
        material("Giza aged tawny 4", (0.352, 0.285, 0.178), 0.94),
        material("Giza warm amber 5", (0.330, 0.264, 0.162), 0.95),
        material("Giza weathered stone 6", (0.305, 0.240, 0.146), 0.95),
        material("Giza recessed core 7", (0.262, 0.204, 0.122), 0.96),
    )
    tura = (
        material("Tura fine cream 0", (0.430, 0.386, 0.288), 0.85),
        material("Tura warm cream 1", (0.414, 0.368, 0.268), 0.87),
        material("Tura weathered cream 2", (0.394, 0.346, 0.246), 0.89),
        material("Tura sandblasted 3", (0.372, 0.322, 0.224), 0.90),
    )
    granite = (
        material("Aswan pink granite 0", (0.384, 0.262, 0.196), 0.88),
        material("Aswan rose granite 1", (0.352, 0.236, 0.174), 0.89),
        material("Aswan red granite 2", (0.320, 0.210, 0.152), 0.91),
        material("Aswan shadow granite 3", (0.278, 0.180, 0.128), 0.92),
    )
    red = (
        material("Dahshur sunlit rose 0", (0.428, 0.302, 0.198), 0.92),
        material("Dahshur terracotta 1", (0.402, 0.278, 0.178), 0.93),
        material("Dahshur iron ochre 2", (0.374, 0.254, 0.160), 0.93),
        material("Dahshur rust stone 3", (0.344, 0.230, 0.142), 0.94),
        material("Dahshur deep rust 4", (0.306, 0.200, 0.122), 0.95),
    )
    saqqara = (
        material("Saqqara pale cream 0", (0.428, 0.372, 0.262), 0.91),
        material("Saqqara golden 1", (0.406, 0.348, 0.240), 0.92),
        material("Saqqara weathered 2", (0.382, 0.322, 0.218), 0.93),
        material("Saqqara ochre 3", (0.352, 0.294, 0.194), 0.94),
        material("Saqqara recess 4", (0.304, 0.248, 0.160), 0.95),
    )
    sand = (
        material("Sahara sunlit sand 0", (0.430, 0.388, 0.290), 0.96),
        material("Sahara plateau sand 1", (0.416, 0.372, 0.272), 0.96),
        material("Desert limestone scree 2", (0.394, 0.348, 0.248), 0.96),
        material("Shaded scree sand 3", (0.366, 0.318, 0.222), 0.97),
    )
    return {
        "giza": giza,
        "tura": tura,
        "granite": granite,
        "red": red,
        "saqqara": saqqara,
        "sand": sand,
        "plateau": material("Giza Mokattam bedrock", (0.396, 0.344, 0.242), 0.95),
        "core_light": giza[1],
        "core_mid": giza[3],
        "core_dark": giza[5],
        "tura_warm": tura[1],
        "granite_pink": granite[0],
        "granite_red": granite[2],
        "red_ochre": red[0],
        "red_mid": red[2],
        "red_dark": red[4],
        "basalt": material("Mortuary temple basalt", (0.095, 0.088, 0.078), 0.86),
        "basalt_lt": material("Dusty weathered basalt", (0.148, 0.134, 0.112), 0.90),
        "mudbrick": material("Weathered desert mudbrick", (0.328, 0.264, 0.178), 0.96),
        "recess": material("Shadowed tomb recess", (0.036, 0.030, 0.024), 0.98),
        "iron": material("1874 survey mast iron", (0.085, 0.080, 0.074), 0.62, 0.45),
        "sand_talus": sand[1],
    }


# ------------------------------------------------------------------ primitives

def quad_out(m, a, b, c, d, mat, out_nrm, *, smooth=False):
    """Emit a quad whose winding aligns with ``out_nrm``."""
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    ox, oy, oz = out_nrm
    if nx * ox + ny * oy + nz * oz < 0.0:
        a, b, c, d = a, d, c, b
    start = len(m.verts)
    m.verts.extend((a, b, c, d))
    m.add_faces(start, [(0, 1, 2, 3)], mat, smooth=smooth)


def tri_out(m, a, b, c, mat, out_nrm, *, smooth=False):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    ox, oy, oz = out_nrm
    if nx * ox + ny * oy + nz * oz < 0.0:
        b, c = c, b
    start = len(m.verts)
    m.verts.extend((a, b, c))
    m.add_faces(start, [(0, 1, 2)], mat, smooth=smooth)


def add_loft_grid(m, rings, mat_fn, *, closed_u=True, cap_bottom=False, cap_top=False,
                  smooth=True, auto_outward=True):
    """Emit a grid of rings ``[[(x,y,z), ...], ...]`` with per-quad material callback.

    When ``auto_outward=True`` and ``closed_u=True``, checks average signed normal
    orientation relative to each ring's centroid and flips winding automatically so
    a lofted tube/body can never end up inside-out / back-face culled.
    """
    nz_r = len(rings)
    nu = len(rings[0])
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)

    u_count = nu if closed_u else nu - 1

    # Auto-detect whether natural winding (p00, p10, p11, p01) points outward or inward
    flip = False
    if auto_outward and closed_u and nz_r >= 2 and nu >= 3:
        centers = [
            (sum(p[0] for p in r) / nu, sum(p[1] for p in r) / nu, sum(p[2] for p in r) / nu)
            for r in rings
        ]
        signed_sum = 0.0
        for iz in range(nz_r - 1):
            mx = 0.5 * (centers[iz][0] + centers[iz + 1][0])
            my = 0.5 * (centers[iz][1] + centers[iz + 1][1])
            mz = 0.5 * (centers[iz][2] + centers[iz + 1][2])
            for iu in range(u_count):
                jn = (iu + 1) % nu
                p00 = rings[iz][iu]
                p10 = rings[iz][jn]
                p11 = rings[iz + 1][jn]
                p01 = rings[iz + 1][iu]
                cx = 0.25 * (p00[0] + p10[0] + p11[0] + p01[0])
                cy = 0.25 * (p00[1] + p10[1] + p11[1] + p01[1])
                cz = 0.25 * (p00[2] + p10[2] + p11[2] + p01[2])
                ux, uy, uz = p10[0] - p00[0], p10[1] - p00[1], p10[2] - p00[2]
                vx, vy, vz = p01[0] - p00[0], p01[1] - p00[1], p01[2] - p00[2]
                nx = uy * vz - uz * vy
                ny = uz * vx - ux * vz
                nz = ux * vy - uy * vx
                signed_sum += nx * (cx - mx) + ny * (cy - my) + nz * (cz - mz)
        flip = signed_sum < 0.0

    for iz in range(nz_r - 1):
        r0 = iz * nu
        r1 = (iz + 1) * nu
        for iu in range(u_count):
            jn = (iu + 1) % nu
            p00 = rings[iz][iu]
            p10 = rings[iz][jn]
            p11 = rings[iz + 1][jn]
            p01 = rings[iz + 1][iu]
            cx = 0.25 * (p00[0] + p10[0] + p11[0] + p01[0])
            cy = 0.25 * (p00[1] + p10[1] + p11[1] + p01[1])
            cz = 0.25 * (p00[2] + p10[2] + p11[2] + p01[2])
            ux, uy, uz = p10[0] - p00[0], p10[1] - p00[1], p10[2] - p00[2]
            vx, vy, vz = p01[0] - p00[0], p01[1] - p00[1], p01[2] - p00[2]
            nx = uy * vz - uz * vy
            ny = uz * vx - ux * vz
            nz = ux * vy - uy * vx
            if flip:
                nx, ny, nz = -nx, -ny, -nz
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            mat = mat_fn(iz, iu, cx, cy, cz, nx / ln, ny / ln, nz / ln)
            quad = (r0 + iu, r1 + iu, r1 + jn, r0 + jn) if flip else (r0 + iu, r0 + jn, r1 + jn, r1 + iu)
            m.add_faces(start, [quad], mat, smooth=smooth)

    if cap_bottom:
        c = (
            sum(p[0] for p in rings[0]) / nu,
            sum(p[1] for p in rings[0]) / nu,
            sum(p[2] for p in rings[0]) / nu,
        )
        c_idx = len(m.verts)
        m.verts.append(c)
        mat = mat_fn(0, 0, c[0], c[1], c[2], 0.0, 0.0, -1.0)
        faces = (
            [(c_idx - start, iu, (iu + 1) % nu) for iu in range(nu)]
            if flip else
            [(c_idx - start, (iu + 1) % nu, iu) for iu in range(nu)]
        )
        m.add_faces(start, faces, mat, smooth=False)

    if cap_top:
        top_r = (nz_r - 1) * nu
        c = (
            sum(p[0] for p in rings[-1]) / nu,
            sum(p[1] for p in rings[-1]) / nu,
            sum(p[2] for p in rings[-1]) / nu,
        )
        c_idx = len(m.verts)
        m.verts.append(c)
        mat = mat_fn(nz_r - 2, 0, c[0], c[1], c[2], 0.0, 0.0, 1.0)
        faces = (
            [(c_idx - start, top_r + (iu + 1) % nu, top_r + iu) for iu in range(nu)]
            if flip else
            [(c_idx - start, top_r + iu, top_r + (iu + 1) % nu) for iu in range(nu)]
        )
        m.add_faces(start, faces, mat, smooth=False)


# ------------------------------------------------------------------ face mapping

# 4 cardinal faces of a pyramid in local metres:
#   face 0: +X (North)  -> outward (+1, 0), tangent along +Y
#   face 1: -Y (East)   -> outward (0, -1), tangent along +X
#   face 2: -X (South)  -> outward (-1, 0), tangent along -Y
#   face 3: +Y (West)   -> outward (0, +1), tangent along -X
_FACE_AXES = (
    (1.0, 0.0, 0.0, 1.0),
    (0.0, -1.0, 1.0, 0.0),
    (-1.0, 0.0, 0.0, -1.0),
    (0.0, 1.0, -1.0, 0.0),
)


def _face_pt(face_idx, n_dist, u_coord, z, cx=0.0, cy=0.0):
    nx, ny, tx, ty = _FACE_AXES[face_idx]
    return (cx + nx * n_dist + tx * u_coord, cy + ny * n_dist + ty * u_coord, z)


def _open_face_block(m, face_idx, u0, u1, z0, z1, d_back, d_bot, d_top, mat,
                     cx=0.0, cy=0.0, *, cap_sides=True, cap_bottom=False,
                     u0_top=None, u1_top=None):
    """Emit a 3D weathered stone block anchored into the backing core at ``d_back``.

    Optional ``u0_top, u1_top`` taper the top lateral edges flush along the pyramid's
    diagonal corner hips (used for smooth dressed Tura casing mantles).
    """
    nx, ny, tx, ty = _FACE_AXES[face_idx]
    ut0 = u0 if u0_top is None else u0_top
    ut1 = u1 if u1_top is None else u1_top
    b00 = _face_pt(face_idx, d_back, u0, z0, cx, cy)
    b10 = _face_pt(face_idx, d_back, u1, z0, cx, cy)
    b11 = _face_pt(face_idx, d_back, ut1, z1, cx, cy)
    b01 = _face_pt(face_idx, d_back, ut0, z1, cx, cy)
    f00 = _face_pt(face_idx, d_bot, u0, z0, cx, cy)
    f10 = _face_pt(face_idx, d_bot, u1, z0, cx, cy)
    f11 = _face_pt(face_idx, d_top, ut1, z1, cx, cy)
    f01 = _face_pt(face_idx, d_top, ut0, z1, cx, cy)

    # Front battered riser (outward normal leans up with pyramid slope)
    quad_out(m, f00, f10, f11, f01, mat, (nx, ny, 0.35))
    # Top step ledge tread
    quad_out(m, f01, f11, b11, b01, mat, (0.0, 0.0, 1.0))
    if cap_sides:
        quad_out(m, b00, f00, f01, b01, mat, (-tx, -ty, 0.0))
        quad_out(m, f10, b10, b11, f11, mat, (tx, ty, 0.0))
    if cap_bottom:
        quad_out(m, b00, b10, f10, f00, mat, (0.0, 0.0, -1.0))


# ------------------------------------------------------------------ sculpted pyramid

def _organic_stone_t(x, y, z, z0, z1, seed, *, course_idx=0):
    """Organic 3D geological stone-tone index in [0..1], zero zebra striping."""
    h_frac = clamp((z - z0) / max(z1 - z0, 1.0), 0.0, 1.0)
    # Macro geological patches (~55 m), medium weathering (~18 m), subtle block jitter
    macro = fbm3(x, y, z * 1.4, 52.0, seed)
    # Vertical desert rain/erosion streaks (elongated vertically along z)
    streak = vnoise3(x, y, z * 0.18, 13.0, seed + 83.2)
    # Slight quarry-bedding nuance (soft, non-periodic, never alternating bands!)
    bed = vnoise2(z * 0.65, course_idx * 0.17, 6.5, seed + 131.5)
    # Individual stone variation
    blk = hash3(math.floor(x * 0.31), math.floor(y * 0.31), course_idx + seed)
    # Base gets slightly lighter/dustier from wind-blown sand; mid-height slightly richer ochre
    dust_bias = -0.14 * (1.0 - clamp(h_frac * 3.5, 0.0, 1.0))
    # Subtle darker weathering near eroded upper crown
    crown_bias = 0.06 * clamp((h_frac - 0.72) * 3.5, 0.0, 1.0)
    t = 0.40 * macro + 0.22 * streak + 0.14 * bed + 0.24 * blk + dust_bias + crown_bias
    return clamp(t, 0.02, 0.98)


def _indent_offset(u_norm, indent_m):
    """Optional subtle 8-sided apothem indentation (e.g. Khufu's ~0.9 m midline hollow)."""
    if indent_m <= 0.0:
        return 0.0
    return indent_m * (1.0 - abs(u_norm))


def sculpted_pyramid(
    m,
    z0,
    z1,
    base_w,
    top_w,
    n_courses,
    core_ramp,
    lod,
    *,
    base_l=None,
    top_l=None,
    cx=0.0,
    cy=0.0,
    block_len=10.5,
    indent_m=0.0,
    riser_slope=0.86,
    depth_jitter=0.24,
    corner_erosion=0.48,
    missing_rate=0.035,
    casing_fn=None,
    breach_fn=None,
    seed=11.0,
):
    """Build a watertight sculpted Egyptian pyramid with running-bond weathered blocks.

    * ``core_ramp``: sequence of 4-8 calibrated stone materials (light -> dark).
    * ``casing_fn(face_idx, u_norm, z)``: optional callback returning
      ``(is_smooth_casing, mat_ramp)`` for smooth Tura casing caps / patches.
    * ``breach_fn(face_idx, u_norm, z)``: optional callback returning inward
      carved recess depth in metres (0 = intact; > 0 = carved demolition cleft).
    """
    bl = base_l if base_l is not None else base_w
    tl = top_l if top_l is not None else top_w
    height = z1 - z0
    if height <= 0.05:
        return

    def half_span(z_val):
        t = clamp((z_val - z0) / height, 0.0, 1.0)
        hx = 0.5 * (base_w * (1.0 - t) + top_w * t)
        hy = 0.5 * (bl * (1.0 - t) + tl * t)
        return hx, hy

    # 1. Watertight recessed solid backing core (prevents any crack or hollow slit).
    #    Subdivided slightly vertically so LOD2 also looks naturally weathered, not flat plastic.
    core_inset = 1.15 if lod < 2 else 0.20
    if lod == 2:
        # Clean faceted multi-band LOD2 silhouette (strictly low triangle count, warm varied stone)
        n_bands = max(4, min(10, n_courses))
        dz = height / n_bands
        for i in range(n_bands):
            za = z0 + i * dz
            zb = z0 + (i + 1) * dz
            hxa, hya = half_span(za)
            hxb, hyb = half_span(zb)
            zm = 0.5 * (za + zb)
            if casing_fn is not None:
                is_c, c_ramp = casing_fn(0, 0.0, zm)
                if is_c:
                    mat = pick_ramp(c_ramp, 0.35 + 0.3 * hash01(i + seed))
                else:
                    mat = pick_ramp(core_ramp, 0.35 + 0.35 * vnoise2(zm * 0.2, seed, 4.0))
            else:
                mat = pick_ramp(core_ramp, 0.32 + 0.38 * vnoise2(zm * 0.2, seed, 4.0))
            # Slightly stepped/battered bands at far LOD
            m.block(cx, cy, za, hxa * 2.0, hya * 2.0, dz + 0.04, mat,
                    top=(hxb * 2.0, hyb * 2.0))
        return

    # Inner recessed core for LOD0/LOD1: stays strictly inside the blocks (and behind breaches)
    # Use warm mid-tone limestone (never darkest stone) & generous 2.4 m inset so LOD1 courses
    # never experience core bleed-through on smaller pyramids (e.g. Giza Queens G1-a/b/c).
    core_inset = 2.40 if lod < 2 else 0.20
    core_mat = core_ramp[len(core_ramp) // 2]
    hx0, hy0 = half_span(z0)
    hx1, hy1 = half_span(z1)
    core_steps = 4
    for s in range(core_steps):
        za = z0 + height * (s / core_steps)
        zb = z0 + height * ((s + 1) / core_steps)
        xa, ya = half_span(za)
        xb, yb = half_span(zb)
        ins_a = min(core_inset + indent_m + (0.65 if lod == 1 else 0.35), min(xa, ya) * 0.45)
        ins_b = min(core_inset + indent_m + (0.65 if lod == 1 else 0.35), min(xb, yb) * 0.45)
        if breach_fn is not None:
            ins_a = min(ins_a + 4.8, min(xa, ya) * 0.58)
            ins_b = min(ins_b + 4.8, min(xb, yb) * 0.58)
        m.block(cx, cy, za, max(0.8, (xa - ins_a) * 2.0), max(0.8, (ya - ins_a) * 2.0),
                (zb - za) + 0.06, core_mat,
                top=(max(0.6, (xb - ins_b) * 2.0), max(0.6, (yb - ins_b) * 2.0)))

    # 2. Running-bond segmented weathered masonry courses across all 4 faces
    dz = height / n_courses
    eff_blen = block_len if lod == 0 else block_len * 1.95

    for ci in range(n_courses):
        za = z0 + ci * dz
        zb = za + dz
        zm = 0.5 * (za + zb)
        hxa, hya = half_span(za)
        hxb, hyb = half_span(zb)

        for fi in range(4):
            # Face 0/2 (+X/-X) span along Y (half-width = hy, outward dist = hx)
            # Face 1/3 (-Y/+Y) span along X (half-width = hx, outward dist = hy)
            if fi in (0, 2):
                d_nom_a, d_nom_b = hxa, hxb
                span_a, span_b = hya, hyb
            else:
                d_nom_a, d_nom_b = hya, hyb
                span_a, span_b = hxa, hxb

            full_span = span_a * 2.0
            n_seg = max(2, int(round(full_span / eff_blen)))
            # Stagger running-bond joints by half a block on alternating courses
            stagger = (0.38 if (ci + fi) % 2 == 1 else 0.0) * (full_span / n_seg)

            # Build segment intervals along [-span_a .. +span_a]
            edges = [-span_a]
            for k in range(1, n_seg):
                pos = -span_a + (full_span * k / n_seg) + (stagger - 0.19 * (full_span / n_seg))
                if -span_a + 0.6 < pos < span_a - 0.6:
                    edges.append(pos)
            edges.append(span_a)

            for si in range(len(edges) - 1):
                ua = edges[si]
                ub = edges[si + 1]
                um = 0.5 * (ua + ub)
                u_norm = clamp(um / max(span_a, 1.0), -1.0, 1.0)
                is_corner = (si == 0) or (si == len(edges) - 2)

                # World-ish midpoint for coherent 3D geological noise
                px, py, pz = _face_pt(fi, d_nom_a, um, zm, cx, cy)
                indent = _indent_offset(u_norm, indent_m)

                # Check carved breach (e.g. Menkaure 1196 CE demolition gash)
                breach_d = breach_fn(fi, u_norm, zm) if breach_fn is not None else 0.0
                if breach_d > 0.05:
                    # Emit deeply recessed stepped broken masonry lining the breach cleft
                    b_jit = (hash3(ci, si, fi + seed * 3.1) - 0.5) * 0.65
                    d_bot = max(1.0, d_nom_a - indent - breach_d + b_jit)
                    d_top = max(0.8, d_nom_b - indent - breach_d * 0.96 + b_jit)
                    d_back = max(0.4, d_top - 1.6)
                    # Darker shadowed limestone inside the deep cleft
                    tone_t = clamp(0.68 + 0.30 * hash3(ci * 1.7, si, fi), 0.0, 0.99)
                    mat = pick_ramp(core_ramp, tone_t)
                    _open_face_block(
                        m, fi, ua, ub, za, zb + 0.03,
                        d_back, d_bot, d_top, mat, cx, cy,
                        cap_sides=True, cap_bottom=(ci > 0),
                    )
                    continue

                # Check smooth Tura limestone casing (Khafre apex cap, Bent Pyramid faces)
                is_casing = False
                c_ramp = None
                if casing_fn is not None:
                    is_casing, c_ramp = casing_fn(fi, u_norm, zm)

                if is_casing and c_ramp is not None:
                    # Smooth dressed Tura casing projecting cleanly (+0.48 m) proud of rough core.
                    # Lateral edges taper exactly from span_a -> span_b at corners so diagonal
                    # pyramid hips close razor-smooth with zero stair-step sawtooth.
                    micro = (hash3(ci * 2.3, si * 1.7, fi + seed) - 0.5) * 0.03
                    c_proud = 0.48 + micro
                    d_bot = d_nom_a - indent + c_proud
                    d_top = d_nom_b - indent + c_proud
                    d_back = max(0.5, d_nom_b - indent - 0.85)
                    scale_top = span_b / max(span_a, 0.1)
                    c_ua = -(span_a + c_proud) if si == 0 else ua
                    c_ub = (span_a + c_proud) if si == len(edges) - 2 else ub
                    c_ua_top = -(span_b + c_proud) if si == 0 else ua * scale_top
                    c_ub_top = (span_b + c_proud) if si == len(edges) - 2 else ub * scale_top
                    t_c = clamp(
                        0.45 * fbm3(px, py, pz, 28.0, seed + 19.0)
                        + 0.30 * vnoise3(px, py, pz * 0.25, 11.0, seed + 61.0)
                        + 0.25 * hash3(ci, si, fi + seed),
                        0.02, 0.98,
                    )
                    mat = pick_ramp(c_ramp, t_c)
                    _open_face_block(
                        m, fi, c_ua, c_ub, za, zb + 0.03,
                        d_back, d_bot, d_top, mat, cx, cy,
                        cap_sides=True, cap_bottom=True,
                        u0_top=c_ua_top, u1_top=c_ub_top,
                    )
                    continue

                # Standard weathered stepped core limestone block
                h_rnd = hash3(ci * 3.7, si * 5.3, fi + seed)
                h_rnd2 = hash3(ci * 7.1, si * 2.9, fi + seed + 13.0)

                # Occasional missing / quarried block recess creates authentic dark pockets
                is_missing = (h_rnd < missing_rate) and (ci > 2) and (ci < n_courses - 2)
                if is_missing:
                    d_off = -depth_jitter * 1.35 - 0.35 * h_rnd2
                else:
                    d_off = (h_rnd - 0.5) * 2.0 * depth_jitter

                # Eroded weathered corners (staggered broken corner arrises instead of razor edges)
                c_ua, c_ub = ua, ub
                if is_corner and corner_erosion > 0.0:
                    e_cut = corner_erosion * (0.25 + 0.75 * h_rnd2)
                    if si == 0:
                        c_ua = ua + e_cut * 0.55
                    if si == len(edges) - 2:
                        c_ub = ub - e_cut * 0.55
                    d_off -= e_cut * 0.35

                # Course riser batter: partially sloped weathered stone face (NOT 90 deg Lego stair)
                # Slightly taper top corner edge inward so diagonal arrises look weathered, not blocky
                scale_top = span_b / max(span_a, 0.1)
                ut_a = c_ua * (0.35 + 0.65 * scale_top) if si == 0 else c_ua
                ut_b = c_ub * (0.35 + 0.65 * scale_top) if si == len(edges) - 2 else c_ub
                d_bot = d_nom_a - indent + d_off
                d_top = d_bot * (1.0 - riser_slope) + (d_nom_b - indent + d_off * 0.85) * riser_slope
                d_back = max(0.3, min(d_nom_a, d_nom_b) - indent - 1.35)

                # Slight vertical course-top irregularity for weathered stone blocks
                z_top = zb + 0.04 + (h_rnd2 - 0.5) * min(0.14, dz * 0.10)
                tone_t = _organic_stone_t(px, py, pz, z0, z1, seed, course_idx=ci)
                if is_missing:
                    tone_t = clamp(tone_t + 0.20, 0.0, 0.96)
                mat = pick_ramp(core_ramp, tone_t)

                _open_face_block(
                    m, fi, c_ua, c_ub, za, z_top,
                    d_back, d_bot, d_top, mat, cx, cy,
                    cap_sides=True, cap_bottom=False,
                    u0_top=ut_a, u1_top=ut_b,
                )


# ------------------------------------------------------------------ desert talus apron

def desert_talus_apron(
    m,
    size_x,
    size_y,
    inner_x,
    inner_y,
    z_base,
    z_grade,
    pal,
    lod,
    *,
    cx=0.0,
    cy=0.0,
    bank_h=3.2,
    ridge_fn=None,
    terrain_z=None,
    slope_tan=1.25,
    scatter_boulders=True,
    seed=3.0,
):
    """Build a DEM-conforming wind-blown desert sand & scree apron around a pyramid.

    When ``terrain_z(x, y)`` is provided, the outer perimeter lip feathers cleanly
    below local GLO-90 sand (zero rectangular tray rim) while the inner scree
    collar sweeps smoothly above any GLO-90 radar lump and tucks straight into the
    pyramid's sloped flank along ``slope_tan`` (zero concave white terrain bites).
    """
    hx_out = size_x * 0.5 - 0.08
    hy_out = size_y * 0.5 - 0.08
    hx_in = min(inner_x * 0.5, hx_out - 1.2)
    hy_in = min(inner_y * 0.5, hy_out - 1.2)

    if lod == 2:
        top_extra = 0.0
        if terrain_z is not None:
            top_extra = max(
                0.0,
                terrain_z(cx + hx_in, cy), terrain_z(cx - hx_in, cy),
                terrain_z(cx, cy + hy_in), terrain_z(cx, cy - hy_in),
            ) * 0.6
        elif ridge_fn is not None:
            top_extra = max(
                ridge_fn(hx_in, 0.0), ridge_fn(-hx_in, 0.0),
                ridge_fn(0.0, hy_in), ridge_fn(0.0, -hy_in),
            ) * 0.5
        m.block(cx, cy, z_base, size_x - 0.16, size_y - 0.16,
                (z_grade + 0.8 + top_extra) - z_base, pal["sand"][0],
                top=(inner_x + 2.5, inner_y + 2.5))
        return

    per_side = 16 if lod == 0 else 8
    loop = []
    for k in range(per_side):
        loop.append((1.0, -1.0 + 2.0 * k / per_side))
    for k in range(per_side):
        loop.append((1.0 - 2.0 * k / per_side, 1.0))
    for k in range(per_side):
        loop.append((-1.0, 1.0 - 2.0 * k / per_side))
    for k in range(per_side):
        loop.append((-1.0 + 2.0 * k / per_side, -1.0))

    # 4 concentric rings: buried skirt -> outer feather lip -> mid drift -> inner slope collar
    rings = [[], [], [], []]
    for sx, sy in loop:
        x_out = cx + sx * hx_out
        y_out = cy + sy * hy_out
        x_base = cx + sx * hx_in
        y_base = cy + sy * hy_in
        x_mid = 0.5 * (x_out + x_base)
        y_mid = 0.5 * (y_out + y_base)

        mid_f = 1.0 - 0.42 * (min(abs(sx), abs(sy)) ** 1.4)
        drift = (fbm2(x_base, y_base, 30.0, seed + 5.0) - 0.30) * bank_h * 0.72 * mid_f

        if terrain_z is not None:
            tz_out = terrain_z(x_out, y_out)
            tz_mid = terrain_z(x_mid, y_mid)
            tz_base = terrain_z(x_base, y_base)
            # Sample deeper along the lower pyramid flank so broad GLO-90 radar domes
            # (Khufu East +20 m, Red North +22 m) are 100% enveloped by smooth desert sand.
            x_p1 = cx + sx * max(1.0, hx_in - 12.0)
            y_p1 = cy + sy * max(1.0, hy_in - 12.0)
            x_p2 = cx + sx * max(1.0, hx_in - 24.0)
            y_p2 = cy + sy * max(1.0, hy_in - 24.0)
            tz_p1 = terrain_z(x_p1, y_p1)
            tz_p2 = terrain_z(x_p2, y_p2)

            # Outer edge feathers softly below GLO-90 sand where flat, or hugs local hump cleanly
            z1 = tz_out - 0.18
            # Mid-apron rises generously above convex GLO-90 ridges (prevents any white hole)
            hump_boost = 1.65 if max(tz_out, tz_mid, tz_base) > z_grade + 1.5 else 0.75
            z2 = max(tz_mid + hump_boost, tz_out + 0.95, z_grade + bank_h * 0.36) + drift * 0.55
            # Inner collar banks smoothly ABOVE every GLO-90 radar lump along the lower flank
            z3_dem = max(
                tz_base + 3.2,
                tz_mid + 2.5,
                tz_p1 + 2.4,
                tz_p2 * 0.96 + 1.8,
            )
            z3 = max(z3_dem, z_grade + bank_h) + drift
            # Pull inner ring inward along the pyramid's batter slope so it tucks cleanly INTO stone
            extra_h = max(0.0, z3 - (z_grade + 0.75))
            slope_retreat = extra_h / max(slope_tan, 0.5)
            in_rx = max(2.0, hx_in - slope_retreat - 4.2)
            in_ry = max(2.0, hy_in - slope_retreat - 4.2)
            x_in = cx + sx * in_rx
            y_in = cy + sy * in_ry
            mid_retreat = min(slope_retreat * 0.32, 6.5)
            x_mid = cx + sx * max(in_rx + 1.8, 0.5 * (hx_out + hx_in) - mid_retreat)
            y_mid = cy + sy * max(in_ry + 1.8, 0.5 * (hy_out + hy_in) - mid_retreat)
        else:
            extra_out = max(0.0, ridge_fn(x_out, y_out)) if ridge_fn is not None else 0.0
            extra_in = max(0.0, ridge_fn(x_base, y_base)) if ridge_fn is not None else 0.0
            z1 = z_grade - 0.35 + extra_out * 0.85
            z2 = z_grade + bank_h * 0.42 + (extra_in * 0.72 + drift) * 0.72
            z3 = z_grade + bank_h + extra_in + drift
            x_in = cx + sx * max(2.0, hx_in - 3.2)
            y_in = cy + sy * max(2.0, hy_in - 3.2)

        rings[0].append((x_out, y_out, z_base))
        rings[1].append((x_out, y_out, z1))
        rings[2].append((x_mid, y_mid, z2))
        rings[3].append((x_in, y_in, z3))

    sand_ramp = pal["sand"]

    def _sand_mat(iz, iu, x, y, z, nx, ny, nz):
        n = fbm2(x, y, 22.0, seed + 31.0)
        slope_bias = (1.0 - clamp(nz, 0.0, 1.0)) * 0.32
        return pick_ramp(sand_ramp, clamp(0.08 + 0.52 * n + slope_bias, 0.02, 0.96))

    add_loft_grid(m, rings, _sand_mat, closed_u=True, cap_bottom=False, cap_top=True, smooth=True)

    # Scatter fallen weathered limestone boulders along the scree collar
    if scatter_boulders and lod == 0:
        n_boulders = max(12, int((inner_x + inner_y) * 0.08))
        for k in range(n_boulders):
            h0 = hash01(k * 17.3 + seed * 11.1)
            h1 = hash01(k * 29.7 + seed * 5.3)
            h2 = hash01(k * 43.1 + seed * 2.7)
            fi = k % 4
            u = (h0 * 1.84 - 0.92) * (hy_in if fi in (0, 2) else hx_in)
            d = (hx_in if fi in (0, 2) else hy_in) + 1.4 + h1 * min(4.5, max(1.0, (hx_out - hx_in) * 0.50))
            bx, by, _ = _face_pt(fi, d, u, 0.0, cx, cy)
            if abs(bx - cx) > hx_out - 1.8 or abs(by - cy) > hy_out - 1.8:
                continue
            if terrain_z is not None:
                bz = max(terrain_z(bx, by) + 0.55, z_grade + bank_h * 0.35)
            else:
                extra = ridge_fn(bx, by) if ridge_fn is not None else 0.0
                bz = z_grade + max(0.0, extra) * 0.85 + bank_h * (0.25 + 0.45 * (1.0 - h1)) - 0.4
            bw = 1.1 + 1.8 * h2
            bl = 0.9 + 1.6 * hash01(k * 53.3 + seed)
            bh = 0.60 + 1.05 * hash01(k * 71.9 + seed)
            mat = pick_ramp(pal["giza"], 0.15 + 0.55 * h2)
            m.block(bx, by, bz - 0.35, bw, bl, bh + 0.35, mat, top=(bw * 0.72, bl * 0.68))


# ------------------------------------------------------------------ summit & temples

def summit_ruin_blocks(m, z_top, summit_w, ramp, lod, *, cx=0.0, cy=0.0,
                       seed=7.0, has_mast=False, mast_mat=None):
    """Build irregular ancient weathered masonry blocks on a pyramid's flat summit."""
    m.block(cx, cy, z_top - 0.45, summit_w + 0.8, summit_w + 0.8, 0.55, pick_ramp(ramp, 0.35))
    if lod == 2:
        return
    # Clustered irregular weathered summit capstones
    n_blk = 14 if lod == 0 else 6
    span = max(1.2, summit_w * 0.38)
    for k in range(n_blk):
        a = hash01(k * 19.1 + seed) * math.tau
        r = span * (0.20 + 0.72 * hash01(k * 37.3 + seed))
        bx = cx + math.cos(a) * r
        by = cy + math.sin(a) * r
        bw = clamp(summit_w * (0.14 + 0.14 * hash01(k * 11.7 + seed)), 0.75, 3.6)
        bl = clamp(summit_w * (0.13 + 0.13 * hash01(k * 23.3 + seed)), 0.70, 3.2)
        bh = 0.55 + 0.95 * hash01(k * 41.9 + seed)
        mat = pick_ramp(ramp, 0.20 + 0.58 * hash01(k * 59.3 + seed))
        m.block(bx, by, z_top - 0.15, bw, bl, bh, mat, top=(bw * 0.86, bl * 0.84))

    if has_mast and mast_mat is not None:
        # 1874 Gill iron triangulation pole & three diagonal tripod struts
        mast_h = 6.2
        m.beam((cx, cy, z_top - 0.1), (cx, cy, z_top + mast_h), 0.18, mast_mat, sides=4)
        if lod == 0:
            for k in range(3):
                ang = k * math.tau / 3.0 + 0.4
                m.beam(
                    (cx + math.cos(ang) * 2.4, cy + math.sin(ang) * 2.4, z_top - 0.1),
                    (cx, cy, z_top + mast_h * 0.62),
                    0.11, mast_mat, sides=4,
                )


def ruined_mortuary_temple(
    m,
    cx,
    cy,
    z_base,
    z_floor,
    pal,
    lod,
    *,
    length=48.0,
    width=12.0,
    has_basalt=True,
    wall_ramp=None,
    seed=19.0,
):
    """Build an archaeologically detailed eastern mortuary temple ruin on a solid podium."""
    ramp = wall_ramp if wall_ramp is not None else pal["giza"]
    # Solid battered limestone bedrock terrace podium down to z_base
    m.block(cx, cy, z_base, length + 5.0, width + 3.6, (z_floor - z_base) + 0.28,
            pal["plateau"], top=(length + 2.4, width + 1.8))

    # Courtyard paving: dark volcanic basalt slabs (Khufu) or weathered limestone flags
    if has_basalt:
        m.block(cx, cy, z_floor + 0.12, length - 1.0, width - 1.0, 0.42, pal["basalt"])
        if lod == 0:
            # Subtle dusty basalt flagstone variation patches
            n_patch = max(4, int(length / 7.5))
            for k in range(n_patch):
                px = cx - (length * 0.42) + (length * 0.84) * (k + 0.5) / n_patch
                py = cy + (hash01(k * 13.7 + seed) - 0.5) * width * 0.42
                pw = 2.8 + 2.6 * hash01(k * 27.1 + seed)
                pl = 2.2 + 2.4 * hash01(k * 39.3 + seed)
                m.block(px, py, z_floor + 0.40, pw, pl, 0.18, pal["basalt_lt"])
    else:
        m.block(cx, cy, z_floor + 0.12, length - 1.0, width - 1.0, 0.42, pick_ramp(ramp, 0.30))

    if lod == 2:
        return

    hw = width * 0.44
    hl = length * 0.47
    # Broken segmented perimeter walls with jagged eroded heights
    n_seg = 9 if lod == 0 else 5
    seg_l = (length - 2.0) / n_seg
    for k in range(n_seg):
        wx = cx - hl + (k + 0.5) * seg_l
        # Leave central east gateway gap open
        if abs(wx - cx) < seg_l * 0.65:
            continue
        wh = 1.35 + 1.65 * hash01(k * 17.9 + seed)
        mat = pick_ramp(ramp, 0.25 + 0.55 * hash01(k * 31.3 + seed))
        m.block(wx, cy - hw, z_floor + 0.25, seg_l * 0.94, 1.85, wh, mat,
                top=(seg_l * 0.84, 1.45))

    # Flanking north/south ruined walls
    for sx in (-hl, hl):
        for k in range(3 if lod == 0 else 2):
            wy = cy - hw + (k + 0.5) * (width * 0.82) / (3 if lod == 0 else 2)
            wh = 1.2 + 1.5 * hash01(k * 23.1 + sx + seed)
            mat = pick_ramp(ramp, 0.30 + 0.50 * hash01(k * 41.7 + sx))
            m.block(cx + sx, wy, z_floor + 0.25, 1.85, width * 0.26, wh, mat,
                    top=(1.45, width * 0.22))

    if lod == 0:
        # Surviving granite/limestone square pillar stubs & broken offering-hall blocks
        step = max(4.6, length / 8.0)
        px = cx - hl + step * 0.75
        idx = 0
        while px < cx + hl - 1.8:
            for py in (cy - hw * 0.48, cy + hw * 0.48):
                h_pil = 0.85 + 1.45 * hash01(idx * 19.3 + seed)
                pmat = pal["granite"][idx % 2] if has_basalt else pick_ramp(pal["tura"], idx % 3)
                m.block(px, py, z_floor + 0.45, 1.22, 1.22, h_pil, pmat, top=(1.10, 1.10))
                idx += 1
            px += step


def stepped_pyramid_tiers(
    m,
    z0,
    z1,
    base_w,
    top_w,
    n_tiers,
    mats,
    lod,
    *,
    base_l=None,
    top_l=None,
    batter=0.985,
):
    """Compatibility wrapper forwarding to ``sculpted_pyramid`` for callers."""
    sculpted_pyramid(
        m, z0, z1, base_w, top_w, n_tiers, mats, lod,
        base_l=base_l, top_l=top_l, riser_slope=clamp(1.0 - batter, 0.15, 0.75),
    )


def mortuary_temple_stub(m, cx, cy, z_base, z_floor, pal, lod, *, length=34.0, width=11.0):
    """Compatibility wrapper forwarding to ``ruined_mortuary_temple``."""
    ruined_mortuary_temple(m, cx, cy, z_base, z_floor, pal, lod, length=length, width=width)
