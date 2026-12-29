"""Shared North Africa & Ottoman/Mamluk/Maghrebi architectural primitives.

Original colour-only PBR helpers (zero textures, Protected ADR-0015) built on
``landmark_mesh.Mesh`` for the Spec 0025 North Africa citadels and mosques.
All applied masonry sits on a strict non-coplanar depth ladder
(``P_GLASS < P_COURSE < P_FRAME < P_HOOD < P_TRIM``) to eliminate z-fighting,
and every foundation skirt extends deep below local grade.
"""

import math
from mathutils import Vector
from mathutils.geometry import tessellate_polygon
from masonry import section

# Fixed outward depth ladder (metres proud of structural wall plane)
P_GLASS = 0.055
P_COURSE = 0.110
P_FRAME = 0.185
P_HOOD = 0.260
P_TRIM = 0.340


# ------------------------------------------------------------------ terrain & polygons

def make_terrain_sampler(xs, ys, grid, grade_xy):
    """Return a bilinear DEM sampler relative to ``grade_xy`` (0 at GRADE)."""
    nx, ny = len(xs) - 1, len(ys) - 1
    x0, x1 = xs[0], xs[-1]
    y0, y1 = ys[0], ys[-1]

    def sample_raw(x, y):
        fx = min(max((x - x0) / (x1 - x0) * nx, 0.0), float(nx))
        fy = min(max((y - y0) / (y1 - y0) * ny, 0.0), float(ny))
        ix = min(int(fx), nx - 1)
        iy = min(int(fy), ny - 1)
        tx, ty = fx - ix, fy - iy
        r0, r1 = grid[iy], grid[iy + 1]
        b0 = r0[ix] * (1.0 - tx) + r0[ix + 1] * tx
        b1 = r1[ix] * (1.0 - tx) + r1[ix + 1] * tx
        return b0 * (1.0 - ty) + b1 * ty

    base_msl = sample_raw(*grade_xy)

    def terrain_z(x, y):
        return sample_raw(x, y) - base_msl

    return terrain_z


def polygon_centroid(ring):
    """Signed-area centroid of a 2D polygon ring."""
    a2 = cx = cy = 0.0
    n = len(ring)
    for i in range(n):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % n]
        cross = x0 * y1 - x1 * y0
        a2 += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(a2) < 1e-6:
        return (sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n)
    return (cx / (3.0 * a2), cy / (3.0 * a2))


def polygon_ground_fill(m, ring, terrain_z, mat, *, dz=0.25, skirt=12.0,
                        inset=1.5, level_z=None):
    """Triangulate ``ring`` (inset inward) as a solid ground deck with perimeter skirt."""
    cx, cy = polygon_centroid(ring)
    n = len(ring)
    pts2d = []
    for x, y in ring:
        dx, dy = cx - x, cy - y
        d = math.hypot(dx, dy)
        if d > inset and d > 1e-3:
            pts2d.append((x + dx / d * inset, y + dy / d * inset))
        else:
            pts2d.append((x, y))

    tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in pts2d]])
    if not tris:
        return
    zs = [((level_z if level_z is not None else terrain_z(x, y)) + dz) for x, y in pts2d]
    z_bot = min(zs) - skirt
    verts = [(x, y, z) for (x, y), z in zip(pts2d, zs)]
    verts.extend((x, y, z_bot) for x, y in pts2d)
    faces = [tuple(t) for t in tris]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, n + i, n + j, j))
    m.add(verts, faces, mat)


# ------------------------------------------------------------------ low-level geometry

def _oriented_box(m, cx, cy, z0, length, width, height, ux, uy, mat, *, taper=1.0):
    """Axis-aligned-to-(ux,uy) rectangular prism from z0 to z0+height."""
    vx, vy = -uy, ux
    hl, hw = length * 0.5, width * 0.5
    lo = [
        (cx - ux * hl - vx * hw, cy - uy * hl - vy * hw, z0),
        (cx + ux * hl - vx * hw, cy + uy * hl - vy * hw, z0),
        (cx + ux * hl + vx * hw, cy + uy * hl + vy * hw, z0),
        (cx - ux * hl + vx * hw, cy - uy * hl + vy * hw, z0),
    ]
    hl2, hw2 = hl * taper, hw * taper
    hi = [
        (cx - ux * hl2 - vx * hw2, cy - uy * hl2 - vy * hw2, z0 + height),
        (cx + ux * hl2 - vx * hw2, cy + uy * hl2 - vy * hw2, z0 + height),
        (cx + ux * hl2 + vx * hw2, cy + uy * hl2 + vy * hw2, z0 + height),
        (cx - ux * hl2 + vx * hw2, cy - uy * hl2 + vy * hw2, z0 + height),
    ]
    m.prism(lo, hi, mat)


def _hipped_roof(m, cx, cy, z0, length, width, height, ux, uy, roof_mat, ridge_mat, lod):
    """True pitched hipped roof with overhanging eaves and optional stone ridge beam."""
    vx, vy = -uy, ux
    hl, hw = length * 0.5, width * 0.5
    # Ridge runs along the longer axis
    if length >= width:
        rl = max(0.25, hl - hw * 0.72)
        rw = 0.08
    else:
        rl = 0.08
        rw = max(0.25, hw - hl * 0.72)
    lo = [
        (cx - ux * hl - vx * hw, cy - uy * hl - vy * hw, z0),
        (cx + ux * hl - vx * hw, cy + uy * hl - vy * hw, z0),
        (cx + ux * hl + vx * hw, cy + uy * hl + vy * hw, z0),
        (cx - ux * hl + vx * hw, cy - uy * hl + vy * hw, z0),
    ]
    hi = [
        (cx - ux * rl - vx * rw, cy - uy * rl - vy * rw, z0 + height),
        (cx + ux * rl - vx * rw, cy + uy * rl - vy * rw, z0 + height),
        (cx + ux * rl + vx * rw, cy + uy * rl + vy * rw, z0 + height),
        (cx - ux * rl + vx * rw, cy - uy * rl + vy * rw, z0 + height),
    ]
    m.prism(lo, hi, roof_mat)
    if lod == 0 and ridge_mat is not None:
        if length >= width:
            m.beam(
                (cx - ux * rl, cy - uy * rl, z0 + height + 0.06),
                (cx + ux * rl, cy + uy * rl, z0 + height + 0.06),
                0.26, ridge_mat, depth=0.22, sides=4,
            )
        else:
            m.beam(
                (cx - vx * rw, cy - vy * rw, z0 + height + 0.06),
                (cx + vx * rw, cy + vy * rw, z0 + height + 0.06),
                0.26, ridge_mat, depth=0.22, sides=4,
            )


def _face_fn(ox, oy, tx, ty, nx, ny):
    """Return projector ``f(u, z, p) -> (x, y, z)`` anchored at ``(ox, oy)``."""
    def f(u, z, p):
        return (ox + tx * u + nx * p, oy + ty * u + ny * p, z)
    return f


def _open_box(m, f, u0, u1, z0, z1, p0, p1, mat):
    """Emit a 5-sided outward-facing relief box on face projector ``f``."""
    v = [
        f(u0, z0, p0), f(u1, z0, p0), f(u1, z1, p0), f(u0, z1, p0),
        f(u0, z0, p1), f(u1, z0, p1), f(u1, z1, p1), f(u0, z1, p1),
    ]
    start = len(m.verts)
    m.verts.extend(v)
    m.add_faces(start, (
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ), mat, smooth=False)


def _arch_opening(m, f, u_mid, z_bot, w, h, dark_mat, frame_mat, *,
                  hood_mat=None, horseshoe=False, mullion=False, sill=True, lod=0):
    """Emit a framed pointed or horseshoe arched opening on the strict depth ladder."""
    hw = w * 0.5
    arch_r = hw * (1.06 if horseshoe else 1.0)
    spring_z = z_bot + max(h * 0.52, h - arch_r * 1.15)
    apex_z = z_bot + h
    n_seg = 4 if lod == 0 else 2

    # 1. Dark recessed opening polygon (at P_GLASS proud of wall)
    arch_pts = []
    if horseshoe:
        a0, a1 = math.pi + 0.32, -0.32
        for k in range(n_seg + 1):
            a = a0 + (a1 - a0) * k / n_seg
            arch_pts.append((u_mid + math.cos(a) * arch_r, spring_z + math.sin(a) * (apex_z - spring_z)))
    else:
        # Pointed Islamic arch profile
        for k in range(n_seg + 1):
            t = k / n_seg
            u = u_mid - hw + w * t
            # Pointed ogive curve peaking cleanly at u_mid
            d = abs(t - 0.5) * 2.0
            z_a = spring_z + (apex_z - spring_z) * ((1.0 - d * d) ** 0.72)
            arch_pts.append((u, z_a))

    # Build dark cavity fan (left jamb base -> arch curve -> right jamb base)
    start = len(m.verts)
    c_u, c_z = u_mid, z_bot + h * 0.45
    ring = [(u_mid - hw, z_bot)] + arch_pts + [(u_mid + hw, z_bot)]
    m.verts.append(f(c_u, c_z, P_GLASS))
    for u, z in ring:
        m.verts.append(f(u, z, P_GLASS))
    faces = []
    for k in range(len(ring) - 1):
        faces.append((0, 1 + k, 2 + k))
    faces.append((0, len(ring), 1))
    m.add_faces(start, faces, dark_mat, smooth=False)

    # 2. Stone jambs, sill, and curved hood moulding on P_FRAME / P_HOOD
    jamb_w = max(0.14, min(0.32, w * 0.14))
    _open_box(m, f, u_mid - hw - jamb_w, u_mid - hw, z_bot, spring_z + 0.08, 0.0, P_FRAME, frame_mat)
    _open_box(m, f, u_mid + hw, u_mid + hw + jamb_w, z_bot, spring_z + 0.08, 0.0, P_FRAME, frame_mat)
    if sill:
        _open_box(m, f, u_mid - hw - jamb_w * 1.25, u_mid + hw + jamb_w * 1.25,
                  z_bot - 0.22, z_bot + 0.04, 0.0, P_HOOD, frame_mat)
    if mullion and lod == 0:
        mw = max(0.10, jamb_w * 0.55)
        _open_box(m, f, u_mid - mw * 0.5, u_mid + mw * 0.5, z_bot, spring_z + 0.15, P_GLASS, P_FRAME, frame_mat)

    h_mat = hood_mat if hood_mat is not None else frame_mat
    # Curved arch hood segments tracing arch_pts at P_HOOD
    if lod > 0:
        # Lean lintel hood at LOD1 (> 400 m)
        _open_box(m, f, u_mid - hw - jamb_w, u_mid + hw + jamb_w,
                  apex_z - 0.08, apex_z + 0.24, 0.0, P_HOOD, h_mat)
        return
    hood_t = max(0.16, jamb_w * 1.05)
    for k in range(len(arch_pts) - 1):
        u0, z0 = arch_pts[k]
        u1, z1 = arch_pts[k + 1]
        du, dz = u1 - u0, z1 - z0
        ln = math.hypot(du, dz) or 1.0
        # Outward radial direction in (u, z)
        ru, rz = -dz / ln, du / ln
        if rz < -0.25:
            ru, rz = -ru, -rz
        q = [
            f(u0, z0, P_GLASS), f(u1, z1, P_GLASS),
            f(u1 + ru * hood_t, z1 + rz * hood_t, P_GLASS),
            f(u0 + ru * hood_t, z0 + rz * hood_t, P_GLASS),
            f(u0, z0, P_HOOD), f(u1, z1, P_HOOD),
            f(u1 + ru * hood_t, z1 + rz * hood_t, P_HOOD),
            f(u0 + ru * hood_t, z0 + rz * hood_t, P_HOOD),
        ]
        s2 = len(m.verts)
        m.verts.extend(q)
        m.add_faces(s2, ((4, 5, 6, 7), (2, 3, 7, 6), (0, 1, 5, 4)), h_mat, smooth=False)


def smooth_revolve(m, x, y, profile, mat, sides, *, smooth=True, cap_top=True):
    """Revolve ``[(z, r), ...]`` around ``(x, y)`` with optional smooth shading."""
    start = len(m.verts)
    for z, r in profile:
        for k in range(sides):
            a = math.tau * k / sides
            m.verts.append((x + r * math.cos(a), y + r * math.sin(a), z))
    faces = []
    for i in range(len(profile) - 1):
        r0 = i * sides
        r1 = (i + 1) * sides
        for k in range(sides):
            kn = (k + 1) % sides
            faces.append((r0 + k, r0 + kn, r1 + kn, r1 + k))
    m.add_faces(start, faces, mat, smooth=smooth)
    if cap_top and profile[-1][1] > 0.01:
        top_r = (len(profile) - 1) * sides
        c_idx = len(m.verts) - start
        m.verts.append((x, y, profile[-1][0]))
        cap_f = [(c_idx, top_r + k, top_r + (k + 1) % sides) for k in range(sides)]
        m.add_faces(start, cap_f, mat, smooth=False)


# ------------------------------------------------------------------ curtain walls & bastions

def ring_curtain(m, ring, terrain_z, wall_mat, trim_mat, lod, *,
                 wall_h=10.0, width=2.2, batter=0.45, skirt=14.0,
                 parapet_h=1.2, merlons=True, merlon_pitch=2.8, level_z=None,
                 base_mat=None, dark_mat=None, cordon=True, embrasures=False,
                 stepped_merlons=True):
    """Build an articulated battered curtain wall with cordon, embrasures & crenellations."""
    n = len(ring)
    a2 = sum(
        ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1]
        for i in range(n)
    )
    if a2 < 0.0:
        ring = list(reversed(ring))
    out_dirs = []
    for i in range(n):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        out_dirs.append((dy / ln, -dx / ln) if ln >= 1e-4 else (1.0, 0.0))

    v_norms = []
    for i in range(n):
        n0 = out_dirs[(i - 1) % n]
        n1 = out_dirs[i]
        sx, sy = n0[0] + n1[0], n0[1] + n1[1]
        ln = math.hypot(sx, sy)
        if ln < 1e-4:
            v_norms.append(n1)
        else:
            dot = max(0.35, n0[0] * (sx / ln) + n0[1] * (sy / ln))
            scale = min(1.8, 1.0 / dot)
            v_norms.append((sx / ln * scale, sy / ln * scale))

    hw_top = width * 0.5
    hw_bot = hw_top + batter
    revet_mat = base_mat if base_mat is not None else wall_mat
    cordon_frac = 0.52  # split battered revetment below / vertical rampart above

    for i in range(n):
        j = (i + 1) % n
        x0, y0 = ring[i]
        x1, y1 = ring[j]
        seg_len = math.hypot(x1 - x0, y1 - y0)
        if seg_len < 0.2:
            continue
        nx0, ny0 = v_norms[i]
        nx1, ny1 = v_norms[j]
        tz0 = level_z if level_z is not None else terrain_z(x0, y0)
        tz1 = level_z if level_z is not None else terrain_z(x1, y1)
        z_bot = min(tz0, tz1) - skirt
        z_top0 = tz0 + wall_h
        z_top1 = tz1 + wall_h

        if base_mat is not None and lod == 0:
            z_mid0 = tz0 + wall_h * cordon_frac
            z_mid1 = tz1 + wall_h * cordon_frac
            hw_mid = hw_top + batter * 0.16
            # Battered stone lower escarpment/revetment
            lo = [
                (x0 + nx0 * hw_bot, y0 + ny0 * hw_bot, z_bot),
                (x1 + nx1 * hw_bot, y1 + ny1 * hw_bot, z_bot),
                (x1 - nx1 * hw_top, y1 - ny1 * hw_top, z_bot),
                (x0 - nx0 * hw_top, y0 - ny0 * hw_top, z_bot),
            ]
            mid = [
                (x0 + nx0 * hw_mid, y0 + ny0 * hw_mid, z_mid0),
                (x1 + nx1 * hw_mid, y1 + ny1 * hw_mid, z_mid1),
                (x1 - nx1 * hw_top, y1 - ny1 * hw_top, z_mid1),
                (x0 - nx0 * hw_top, y0 - ny0 * hw_top, z_mid0),
            ]
            hi = [
                (x0 + nx0 * hw_top, y0 + ny0 * hw_top, z_top0),
                (x1 + nx1 * hw_top, y1 + ny1 * hw_top, z_top1),
                (x1 - nx1 * hw_top, y1 - ny1 * hw_top, z_top1),
                (x0 - nx0 * hw_top, y0 - ny0 * hw_top, z_top0),
            ]
            m.prism(lo, mid, revet_mat)
            m.prism(mid, hi, wall_mat)
            if cordon:
                # Projecting stone torus cordon ring along waist
                c_lo = [
                    (x0 + nx0 * (hw_mid + 0.24), y0 + ny0 * (hw_mid + 0.24), z_mid0 - 0.18),
                    (x1 + nx1 * (hw_mid + 0.24), y1 + ny1 * (hw_mid + 0.24), z_mid1 - 0.18),
                    (x1 + nx1 * (hw_mid - 0.35), y1 + ny1 * (hw_mid - 0.35), z_mid1 - 0.18),
                    (x0 + nx0 * (hw_mid - 0.35), y0 + ny0 * (hw_mid - 0.35), z_mid0 - 0.18),
                ]
                c_hi = [(vx, vy, vz + 0.40) for vx, vy, vz in c_lo]
                m.prism(c_lo, c_hi, trim_mat)
        else:
            lo = [
                (x0 + nx0 * hw_bot, y0 + ny0 * hw_bot, z_bot),
                (x1 + nx1 * hw_bot, y1 + ny1 * hw_bot, z_bot),
                (x1 - nx1 * hw_top, y1 - ny1 * hw_top, z_bot),
                (x0 - nx0 * hw_top, y0 - ny0 * hw_top, z_bot),
            ]
            hi = [
                (x0 + nx0 * hw_top, y0 + ny0 * hw_top, z_top0),
                (x1 + nx1 * hw_top, y1 + ny1 * hw_top, z_top1),
                (x1 - nx1 * hw_top, y1 - ny1 * hw_top, z_top1),
                (x0 - nx0 * hw_top, y0 - ny0 * hw_top, z_top0),
            ]
            m.prism(lo, hi, wall_mat)

        # Projecting cornice coping band
        if lod == 0:
            cop_lo = [
                (x0 + nx0 * (hw_top + 0.26), y0 + ny0 * (hw_top + 0.26), z_top0 - 0.20),
                (x1 + nx1 * (hw_top + 0.26), y1 + ny1 * (hw_top + 0.26), z_top1 - 0.20),
                (x1 + nx1 * (hw_top - 0.55), y1 + ny1 * (hw_top - 0.55), z_top1 - 0.20),
                (x0 + nx0 * (hw_top - 0.55), y0 + ny0 * (hw_top - 0.55), z_top0 - 0.20),
            ]
            cop_hi = [(vx, vy, vz + 0.42) for vx, vy, vz in cop_lo]
            m.prism(cop_lo, cop_hi, trim_mat)

        if parapet_h > 0:
            par_lo = [
                (x0 + nx0 * hw_top, y0 + ny0 * hw_top, z_top0),
                (x1 + nx1 * hw_top, y1 + ny1 * hw_top, z_top1),
                (x1 + nx1 * (hw_top - 0.52), y1 + ny1 * (hw_top - 0.52), z_top1),
                (x0 + nx0 * (hw_top - 0.52), y0 + ny0 * (hw_top - 0.52), z_top0),
            ]
            par_hi = [(vx, vy, vz + parapet_h * (0.60 if merlons and lod == 0 else 1.0))
                      for vx, vy, vz in par_lo]
            m.prism(par_lo, par_hi, wall_mat)

        ux, uy = (x1 - x0) / seg_len, (y1 - y0) / seg_len
        onx, ony = out_dirs[i]

        # Recessed arrow slits / artillery embrasures on LOD0
        if embrasures and dark_mat is not None and lod == 0 and seg_len > 9.0:
            n_emb = max(1, int((seg_len - 4.0) / 8.5))
            for k in range(n_emb):
                t = (k + 0.5) / n_emb
                ex = x0 + (x1 - x0) * t + onx * (hw_top + 0.08)
                ey = y0 + (y1 - y0) * t + ony * (hw_top + 0.08)
                ez = z_top0 + (z_top1 - z_top0) * t - 2.65
                _oriented_box(m, ex, ey, ez, 0.55, 0.16, 1.85, ux, uy, dark_mat)
                _oriented_box(m, ex + onx * 0.05, ey + ony * 0.05, ez + 1.85,
                              0.92, 0.22, 0.24, ux, uy, trim_mat)

        # Stepped Maghrebi/Mamluk crenellations on LOD0
        if merlons and lod == 0 and seg_len > merlon_pitch * 1.15:
            count = max(1, int(seg_len / merlon_pitch))
            for k in range(count):
                t = (k + 0.5) / count
                mx = x0 + (x1 - x0) * t + onx * (hw_top - 0.26)
                my = y0 + (y1 - y0) * t + ony * (hw_top - 0.26)
                mz = z_top0 + (z_top1 - z_top0) * t + parapet_h * 0.60
                mh = parapet_h * 0.62
                _oriented_box(m, mx, my, mz, 1.25, 0.54, mh * 0.58, ux, uy, trim_mat)
                if stepped_merlons:
                    _oriented_box(m, mx, my, mz + mh * 0.58, 0.72, 0.50, mh * 0.45,
                                  ux, uy, trim_mat, taper=0.65)


def bastion_tower(m, x, y, z_bot, z_top, radius, wall_mat, trim_mat, lod, *,
                  sides=None, parapet=True, cap=False, base_mat=None,
                  dark_mat=None, cap_mat=None, finial_mat=None):
    """Articulated cylindrical/polygonal defensive bastion with cordon, slits & corbels."""
    s = sides or (14, 8, 6)[lod]
    h_tot = z_top - z_bot
    z_mid = z_bot + h_tot * 0.56
    if base_mat is not None and lod < 2:
        section(m, x, y, [
            (z_bot, radius * 1.15),
            (z_mid, radius * 1.03),
        ], base_mat, s)
        section(m, x, y, [
            (z_mid - 0.12, radius * 1.03),
            (z_mid + 0.10, radius * 1.09),
            (z_mid + 0.34, radius * 1.02),
        ], trim_mat, s)
        section(m, x, y, [
            (z_mid + 0.30, radius * 1.02),
            (z_top - 0.45, radius),
        ], wall_mat, s)
    else:
        section(m, x, y, [
            (z_bot, radius * 1.14),
            (z_mid, radius * 1.04),
            (z_top - 0.45, radius),
        ], wall_mat, s)

    # Corbelled machicolation collar supporting parapet
    section(m, x, y, [
        (z_top - 0.72, radius * 0.99),
        (z_top - 0.28, radius * 1.09),
        (z_top + 0.14, radius * 1.08),
    ], trim_mat, s)

    # Recessed arrow slits / gun embrasures on LOD0
    if dark_mat is not None and lod == 0 and radius >= 3.0:
        n_slits = max(4, min(8, int(radius)))
        ez = z_top - min(3.4, h_tot * 0.22)
        for k in range(n_slits):
            a = math.tau * k / n_slits
            ca, sa = math.cos(a), math.sin(a)
            ux, uy = -sa, ca
            _oriented_box(m, x + ca * (radius + 0.06), y + sa * (radius + 0.06),
                          ez, 0.50, 0.16, 1.55, ux, uy, dark_mat)

    if parapet:
        n_m = s if lod == 0 else 0
        section(m, x, y, [
            (z_top + 0.14, radius * 1.04),
            (z_top + 0.92, radius * 1.04),
        ], wall_mat, s)
        for k in range(n_m):
            a = math.tau * k / n_m
            ux, uy = -math.sin(a), math.cos(a)
            mx = x + math.cos(a) * radius * 0.98
            my = y + math.sin(a) * radius * 0.98
            _oriented_box(m, mx, my, z_top + 0.90, radius * 0.34, 0.55, 0.55, ux, uy, trim_mat)
            if lod == 0:
                _oriented_box(m, mx, my, z_top + 1.44, radius * 0.20, 0.48, 0.35,
                              ux, uy, trim_mat, taper=0.65)
    if cap:
        cmat = cap_mat if cap_mat is not None else trim_mat
        smooth_revolve(m, x, y, [
            (z_top + 0.15, radius * 0.92),
            (z_top + radius * 0.45, radius * 0.68),
            (z_top + radius * 0.88, 0.14),
        ], cmat, s, smooth=True)
        if finial_mat is not None:
            alem(m, x, y, z_top + radius * 0.86, max(1.0, radius * 0.42), finial_mat, lod)


# ------------------------------------------------------------------ domes & minarets

def ottoman_dome(m, x, y, z, radius, height, dome_mat, drum_mat, trim_mat,
                 dark_mat, lod, *, drum_h=3.2, finial_mat=None, ribs=True,
                 small=False, n_ribs=16):
    """Smooth-revolved Ottoman/Mamluk dome with buttressed arched clerestory drum."""
    sides = (12, 8, 6)[lod] if small else (20, 12, 8)[lod]
    if drum_h > 0:
        # Base collar -> main drum -> projecting top cornice
        section(m, x, y, [
            (z - 0.35, radius * 1.07),
            (z + 0.25, radius * 1.05),
            (z + drum_h * 0.86, radius * 1.02),
            (z + drum_h * 0.93, radius * 1.08),
            (z + drum_h + 0.08, radius * 1.07),
        ], drum_mat, sides)
        if lod < 2 and (not small or drum_h >= 1.5):
            n_win = (16 if lod == 0 else 8) if not small else (8 if lod == 0 else 0)
            for k in range(n_win):
                a = math.tau * k / n_win
                ca, sa = math.cos(a), math.sin(a)
                ux, uy = -sa, ca
                # Arched dark clerestory window recessed at drum perimeter
                wx = x + ca * (radius * 1.03 + 0.03)
                wy = y + sa * (radius * 1.03 + 0.03)
                win_w = max(0.45, radius * (0.20 if not small else 0.26))
                win_h = drum_h * 0.54
                _oriented_box(m, wx, wy, z + drum_h * 0.22, win_w, 0.14, win_h, ux, uy, dark_mat)
                # Alternating drum buttress piers between windows on large domes
                if not small and lod == 0:
                    ba = a + math.pi / n_win
                    bca, bsa = math.cos(ba), math.sin(ba)
                    bux, buy = -bsa, bca
                    bx = x + bca * (radius * 1.05)
                    by = y + bsa * (radius * 1.05)
                    _oriented_box(m, bx, by, z, max(0.32, radius * 0.075),
                                  max(0.42, radius * 0.10), drum_h * 0.88, bux, buy, trim_mat, taper=0.82)

    z0 = z + drum_h
    n_lat = (5, 4, 3)[lod] if small else (8, 5, 3)[lod]
    profile = [(z0 + height * math.sin(t), max(0.10, radius * math.cos(t)))
               for t in (math.pi * 0.5 * i / n_lat for i in range(n_lat))]
    profile.append((z0 + height, 0.06))
    smooth_revolve(m, x, y, profile, dome_mat, sides, smooth=(lod < 2))

    if ribs and lod == 0:
        rc = min(12, n_ribs) if not small else 8
        for k in range(rc):
            a = math.tau * k / rc
            ca, sa = math.cos(a), math.sin(a)
            for p0, p1 in zip(profile[::2], profile[2::2] + [profile[-1]]):
                m.beam(
                    (x + (p0[1] + 0.03) * ca, y + (p0[1] + 0.03) * sa, p0[0]),
                    (x + (p1[1] + 0.03) * ca, y + (p1[1] + 0.03) * sa, p1[0]),
                    max(0.08, radius * 0.017), trim_mat, depth=max(0.08, radius * 0.016),
                )
    if finial_mat is not None:
        alem(m, x, y, z0 + height, max(1.2, radius * 0.28), finial_mat, lod)


def half_dome(m, x, y, z, radius, height, angle_deg, dome_mat, trim_mat, lod):
    """Smooth-shaded Ottoman structural half-dome abutting a central pier/dome."""
    n_arc = (12, 7, 4)[lod]
    n_lat = (8, 5, 3)[lod]
    a0 = math.radians(angle_deg - 90.0)
    a1 = math.radians(angle_deg + 90.0)
    verts = []
    faces = []
    for i in range(n_lat):
        phi = math.pi * 0.5 * i / n_lat
        r = radius * math.cos(phi)
        zz = z + height * math.sin(phi)
        for j in range(n_arc + 1):
            th = a0 + (a1 - a0) * j / n_arc
            verts.append((x + r * math.cos(th), y + r * math.sin(th), zz))
    apex_idx = len(verts)
    verts.append((x, y, z + height))
    stride = n_arc + 1
    for i in range(n_lat - 1):
        for j in range(n_arc):
            p = i * stride + j
            faces.append((p, p + 1, p + 1 + stride, p + stride))
    top_row = (n_lat - 1) * stride
    for j in range(n_arc):
        faces.append((top_row + j, top_row + j + 1, apex_idx))
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces, dome_mat, smooth=(lod < 2))

    # Flat closing back chord
    back_verts = [(x, y, z)] + [verts[i * stride] for i in range(n_lat)] + [verts[i * stride + n_arc] for i in range(n_lat)]
    b_start = len(m.verts)
    m.verts.extend(back_verts)
    b_faces = []
    for i in range(n_lat - 1):
        b_faces.append((0, 1 + i, 2 + i))
        b_faces.append((0, 1 + n_lat + i + 1, 1 + n_lat + i))
    m.add_faces(b_start, b_faces, dome_mat, smooth=False)

    if lod < 2:
        p_l = (x + radius * math.cos(a0), y + radius * math.sin(a0), z)
        p_r = (x + radius * math.cos(a1), y + radius * math.sin(a1), z)
        m.beam(p_l, p_r, 0.36, trim_mat, depth=0.45)


def alem(m, x, y, z, h, mat, lod):
    """Ottoman/Islamic crescent spire finial (three spheres + crescent)."""
    m.beam((x, y, z - 0.1), (x, y, z + h * 0.86), max(0.09, h * 0.06), mat, sides=6)
    if lod < 2:
        for frac, rad in ((0.26, 0.14), (0.52, 0.11), (0.74, 0.08)):
            smooth_revolve(m, x, y, [
                (z + h * (frac - rad * 0.72), h * rad * 0.35),
                (z + h * frac, h * rad),
                (z + h * (frac + rad * 0.72), h * rad * 0.35),
            ], mat, 8 if lod == 0 else 6, smooth=True)
        # Crescent horn pair
        for s in (-1.0, 1.0):
            m.beam(
                (x, y, z + h * 0.84),
                (x + s * h * 0.17, y, z + h * 0.96),
                max(0.07, h * 0.055), mat, sides=4,
            )


def pencil_minaret(m, x, y, z_base, height, radius, wall_mat, trim_mat,
                   spire_mat, finial_mat, lod, *, balconies=3, dark_mat=None):
    """Slender fluted Ottoman pencil minaret with muqarnas sherefes & needle spire."""
    sides = (16, 8, 6)[lod]
    base_h = height * 0.16
    trans_h = height * 0.06
    shaft_h = height * 0.54
    spire_h = height * 0.22
    # Chamfered square plinth + octagonal Turkish-triangle collar
    m.block(x, y, z_base, radius * 2.55, radius * 2.55, base_h, wall_mat,
            top=(radius * 2.25, radius * 2.25))
    m.block(x, y, z_base + base_h - 0.15, radius * 2.38, radius * 2.38, 0.35, trim_mat)
    section(m, x, y, [
        (z_base + base_h + 0.10, radius * 1.38),
        (z_base + base_h + trans_h, radius * 1.02),
    ], trim_mat, 8)

    z_s0 = z_base + base_h + trans_h
    z_shaft_top = z_s0 + shaft_h
    smooth_revolve(m, x, y, [
        (z_s0 - 0.15, radius * 1.02),
        (z_s0 + shaft_h * 0.5, radius * 0.93),
        (z_shaft_top, radius * 0.84),
    ], wall_mat, sides, smooth=(lod < 2), cap_top=False)

    # Subtle vertical stone fluting ribs on LOD0
    if lod == 0:
        for k in range(8):
            a = math.tau * k / 8
            ca, sa = math.cos(a), math.sin(a)
            m.beam(
                (x + radius * 1.01 * ca, y + radius * 1.01 * sa, z_s0),
                (x + radius * 0.83 * ca, y + radius * 0.83 * sa, z_shaft_top),
                max(0.08, radius * 0.065), trim_mat, depth=max(0.08, radius * 0.065), sides=4,
            )

    # Sculpted muqarnas-corbelled sherefe balconies
    for k in range(balconies):
        frac = 0.42 + (0.48 * k / max(1, balconies - 1)) if balconies > 1 else 0.72
        bz = z_s0 + shaft_h * frac
        br = radius * (1.02 - 0.18 * frac)
        # Stepped flaring muqarnas underside + balcony parapet
        if lod == 0:
            section(m, x, y, [
                (bz - 1.15, br * 1.01),
                (bz - 0.75, br * 1.16),
                (bz - 0.35, br * 1.36),
                (bz, br * 1.56),
                (bz + 0.25, br * 1.58),
                (bz + 1.10, br * 1.54),
                (bz + 1.25, br * 1.60),
            ], trim_mat, sides)
        else:
            section(m, x, y, [
                (bz - 0.85, br * 1.02),
                (bz, br * 1.54),
                (bz + 1.15, br * 1.52),
            ], trim_mat, sides)
        if dark_mat is not None and lod == 0:
            # Shadowed gallery doorway on one side
            _oriented_box(m, x + br * 1.02, y, bz + 0.25, 0.22, br * 0.55, 1.55,
                          1.0, 0.0, dark_mat)

    # Conical lead-clad needle spire & gilded crescent alem
    smooth_revolve(m, x, y, [
        (z_shaft_top - 0.12, radius * 0.88),
        (z_shaft_top + 0.35, radius * 0.92),
        (z_shaft_top + spire_h, 0.10),
    ], spire_mat, sides, smooth=(lod < 2))
    alem(m, x, y, z_shaft_top + spire_h, max(2.2, height * 0.065), finial_mat, lod)


def square_minaret(m, x, y, z_base, width, height, wall_mat, trim_mat,
                   roof_mat, dark_mat, finial_mat, lod, *, yaw_deg=0.0,
                   accent_mat=None):
    """Maghrebi / Mamluk square stone minaret with strict depth-ladder arches & lantern."""
    ang = math.radians(yaw_deg)
    ux, uy = math.cos(ang), math.sin(ang)
    vx, vy = -uy, ux
    shaft_h = height * 0.72
    lantern_h = height * 0.18
    cap_h = height * 0.10

    # Main shaft + lower stone plinth
    _oriented_box(m, x, y, z_base, width * 1.04, width * 1.04, height * 0.10, ux, uy, trim_mat)
    _oriented_box(m, x, y, z_base + height * 0.08, width, width, shaft_h - height * 0.08,
                  ux, uy, wall_mat, taper=0.98)

    # Ceramic / ablaq frieze band & projecting gallery cornice
    if accent_mat is not None and lod < 2:
        _oriented_box(m, x, y, z_base + shaft_h - 1.9, width * 1.02, width * 1.02, 1.05,
                      ux, uy, accent_mat)
    _oriented_box(m, x, y, z_base + shaft_h - 0.75, width * 1.12, width * 1.12, 0.85,
                  ux, uy, trim_mat)

    if lod < 2:
        half_w = width * 0.495
        for nx, ny in ((ux, uy), (-ux, -uy), (vx, vy), (-vx, -vy)):
            tx, ty = -ny, nx
            f = _face_fn(x + nx * half_w, y + ny * half_w, tx, ty, nx, ny)
            for z_band, bh in ((height * 0.20, height * 0.19),
                               (height * 0.44, height * 0.17)):
                for sign in (-0.23, 0.23):
                    _arch_opening(
                        m, f, width * sign, z_base + z_band,
                        width * 0.26, bh, dark_mat, trim_mat,
                        hood_mat=accent_mat or trim_mat, horseshoe=True, lod=lod,
                    )
        # Stepped merlons around gallery parapet
        if lod == 0:
            for sx in (-0.44, 0.0, 0.44):
                for sy in (-0.44, 0.44):
                    _oriented_box(m, x + ux * width * sx + vx * width * sy,
                                  y + uy * width * sx + vy * width * sy,
                                  z_base + shaft_h + 0.10, 0.88, 0.88, 1.10,
                                  ux, uy, trim_mat, taper=0.72)
            for sx in (-0.44, 0.44):
                _oriented_box(m, x + ux * width * sx, y + uy * width * sx,
                              z_base + shaft_h + 0.10, 0.88, 0.88, 1.10,
                              ux, uy, trim_mat, taper=0.72)

    # Upper arcaded lantern + ribbed bulbous/hemispherical dome + jamur finial
    lw = width * 0.54
    _oriented_box(m, x, y, z_base + shaft_h, lw, lw, lantern_h, ux, uy, wall_mat)
    _oriented_box(m, x, y, z_base + shaft_h + lantern_h - 0.35, lw * 1.14, lw * 1.14, 0.45,
                  ux, uy, trim_mat)
    if lod < 2:
        for nx, ny in ((ux, uy), (-ux, -uy), (vx, vy), (-vx, -vy)):
            tx, ty = -ny, nx
            f = _face_fn(x + nx * (lw * 0.50), y + ny * (lw * 0.50), tx, ty, nx, ny)
            _arch_opening(m, f, 0.0, z_base + shaft_h + lantern_h * 0.18,
                          lw * 0.42, lantern_h * 0.58, dark_mat, trim_mat,
                          horseshoe=True, lod=lod)
    smooth_revolve(m, x, y, [
        (z_base + shaft_h + lantern_h, lw * 0.50),
        (z_base + shaft_h + lantern_h + cap_h * 0.35, lw * 0.56),
        (z_base + shaft_h + lantern_h + cap_h * 0.75, lw * 0.34),
        (z_base + shaft_h + lantern_h + cap_h, 0.12),
    ], roof_mat, (14, 8, 6)[lod], smooth=(lod < 2))
    alem(m, x, y, z_base + shaft_h + lantern_h + cap_h, max(1.7, height * 0.065),
         finial_mat, lod)


# ------------------------------------------------------------------ articulated wings & portals

def wing_block(m, cx, cy, z_bot, z_eave, length, width, wall_mat, trim_mat,
               dark_mat, lod, *, yaw_deg=0.0, roof_mat=None, roof_h=0.0,
               floors=2, bay_pitch=6.0, arcade_ground=False, parapet_h=0.9,
               z_grade=None, plinth_mat=None, band_mat=None, ridge_mat=None,
               horseshoe=False, pilasters=True, max_bays=12, simple_windows=False):
    """Articulated North African / Ottoman wing with arched bays, string courses & roofs."""
    ang = math.radians(yaw_deg)
    ux, uy = math.cos(ang), math.sin(ang)
    vx, vy = -uy, ux

    # Main wall volume + optional darker grounded plinth band
    if z_grade is not None:
        z_start = z_grade
    elif z_eave <= 0.0:
        z_start = max(z_bot, z_eave - min(14.0, max(6.0, (z_eave - z_bot) * 0.72)))
    else:
        z_start = max(z_bot, -0.5)

    if plinth_mat is not None and z_start > z_bot + 0.5 and lod < 2:
        _oriented_box(m, cx, cy, z_bot, length + 0.36, width + 0.36,
                      (z_start + 1.0) - z_bot, ux, uy, plinth_mat)
        _oriented_box(m, cx, cy, z_start + 0.9, length, width,
                      z_eave - (z_start + 0.9), ux, uy, wall_mat)
    else:
        _oriented_box(m, cx, cy, z_bot, length, width, z_eave - z_bot, ux, uy, wall_mat)

    # Projecting stone eaves / cornice band
    _oriented_box(m, cx, cy, z_eave - 0.52, length + 0.62, width + 0.62, 0.56, ux, uy, trim_mat)

    # Roof or crenellated terrace parapet
    if parapet_h > 0 and roof_h <= 0.1 and lod < 2:
        for sign in (-1.0, 1.0):
            _oriented_box(m, cx + vx * sign * (width * 0.5 - 0.28),
                          cy + vy * sign * (width * 0.5 - 0.28),
                          z_eave, length, 0.56, parapet_h, ux, uy, trim_mat)
            _oriented_box(m, cx + ux * sign * (length * 0.5 - 0.28),
                          cy + uy * sign * (length * 0.5 - 0.28),
                          z_eave, 0.56, width, parapet_h, ux, uy, trim_mat)
    elif roof_mat is not None and roof_h > 0.1:
        _hipped_roof(m, cx, cy, z_eave, length + 0.95, width + 0.95, roof_h,
                     ux, uy, roof_mat, ridge_mat or trim_mat, lod)

    if lod == 2 or length <= bay_pitch * 1.35:
        return

    h_wall = max(2.2, z_eave - z_start)
    # Inter-storey horizontal string course / ablaq band
    b_mat = band_mat if band_mat is not None else trim_mat
    if floors >= 2:
        for fl in range(1, floors):
            sz = z_start + fl * (h_wall / floors) - 0.18
            _oriented_box(m, cx, cy, sz, length + 0.34, width + 0.34, 0.36, ux, uy, b_mat)

    n_bays = min(max_bays, max(2, int((length - 3.0) / bay_pitch)))
    span = length - 3.4
    bay_step = span / n_bays

    # Apply arched facade bays along both long faces on the strict depth ladder
    for side in (-1.0, 1.0):
        nx, ny = vx * side, vy * side
        tx, ty = (ux, uy) if side < 0 else (-ux, -uy)
        f = _face_fn(cx + nx * (width * 0.5), cy + ny * (width * 0.5), tx, ty, nx, ny)

        # Corner & bay-dividing stone pilasters on LOD0
        if pilasters and lod == 0:
            for k in range(n_bays + 1):
                u = -span * 0.5 + k * bay_step
                pw = 0.42 if (k == 0 or k == n_bays) else 0.28
                _open_box(m, f, u - pw * 0.5, u + pw * 0.5,
                          z_start, z_eave - 0.45, 0.0, P_COURSE, trim_mat)

        for k in range(n_bays):
            u = -span * 0.5 + (k + 0.5) * bay_step
            if arcade_ground:
                aw = min(bay_step * 0.62, 3.6)
                ah = min(4.6, h_wall * (0.68 if floors == 1 else 0.44))
                if lod == 0:
                    _arch_opening(m, f, u, z_start + 0.15, aw, ah, dark_mat, trim_mat,
                                  hood_mat=b_mat, horseshoe=horseshoe, sill=False, lod=lod)
                else:
                    _open_box(m, f, u - aw * 0.5, u + aw * 0.5,
                              z_start + 0.15, z_start + 0.15 + ah, 0.0, P_GLASS, dark_mat)
            if lod == 0:
                for fl in range(1 if arcade_ground else 0, floors):
                    fh = h_wall / max(1, floors)
                    wz = z_start + fl * fh + fh * 0.24
                    wh = min(2.45, fh * 0.54)
                    ww = min(bay_step * 0.36, 1.65)
                    if simple_windows:
                        _open_box(m, f, u - ww * 0.5, u + ww * 0.5, wz, wz + wh, 0.0, P_GLASS, dark_mat)
                        _open_box(m, f, u - ww * 0.62, u + ww * 0.62, wz - 0.18, wz + 0.04, 0.0, P_FRAME, trim_mat)
                        _open_box(m, f, u - ww * 0.58, u + ww * 0.58, wz + wh - 0.04, wz + wh + 0.20, 0.0, P_HOOD, b_mat)
                    else:
                        _arch_opening(m, f, u, wz, ww, wh, dark_mat, trim_mat,
                                      hood_mat=b_mat, horseshoe=horseshoe,
                                      mullion=(ww > 1.25), sill=True, lod=lod)


def arched_portal(m, cx, cy, z_base, yaw_deg, width, height, depth,
                  wall_mat, ablaq_mat, trim_mat, dark_mat, lod):
    """Monumental recessed Mamluk/Ottoman pishtaq entrance gateway with ablaq bands."""
    ang = math.radians(yaw_deg)
    ux, uy = math.cos(ang), math.sin(ang)
    vx, vy = -uy, ux
    # Projecting stone gateway frame
    _oriented_box(m, cx, cy, z_base, width, depth, height, ux, uy, wall_mat)
    _oriented_box(m, cx, cy, z_base + height - 0.5, width + 0.55, depth + 0.45, 0.55,
                  ux, uy, trim_mat)
    if lod < 2:
        # Alternating red-and-cream Mamluk ablaq horizontal masonry bands
        n_bands = 4 if lod == 0 else 2
        for k in range(n_bands):
            bz = z_base + height * (0.28 + 0.16 * k)
            _oriented_box(m, cx, cy, bz, width + 0.18, depth + 0.18, 0.42, ux, uy, ablaq_mat)
        # Deep arched portal recess on both front (+vx) and back (-vx) faces
        for side in (-1.0, 1.0):
            nx, ny = vx * side, vy * side
            tx, ty = (ux, uy) if side < 0 else (-ux, -uy)
            f = _face_fn(cx + nx * (depth * 0.5), cy + ny * (depth * 0.5), tx, ty, nx, ny)
            _arch_opening(m, f, 0.0, z_base + 0.1, width * 0.46, height * 0.68,
                          dark_mat, trim_mat, hood_mat=ablaq_mat, horseshoe=False,
                          sill=False, lod=lod)


def courtyard_fountain(m, cx, cy, z, radius, marble_mat, water_mat, trim_mat, lod):
    """Octagonal North African courtyard marble ablution/palace fountain."""
    if lod == 2:
        return
    sides = 8
    section(m, cx, cy, [
        (z - 0.3, radius * 1.15),
        (z + 0.18, radius * 1.12),
        (z + 0.20, radius),
        (z + 0.92, radius),
    ], trim_mat, sides)
    section(m, cx, cy, [
        (z + 0.72, radius * 0.84),
        (z + 0.80, radius * 0.84),
    ], water_mat, sides)
    if lod == 0:
        # Central sculpted marble tier & finial column
        smooth_revolve(m, cx, cy, [
            (z + 0.65, radius * 0.22),
            (z + 1.55, radius * 0.16),
            (z + 1.75, radius * 0.38),
            (z + 1.95, radius * 0.14),
            (z + 2.45, 0.08),
        ], marble_mat, 8, smooth=True)
