"""Shared North Africa & Ottoman/Mamluk/Almohad architectural primitives.

Colour-only PBR helpers (zero textures) built on ``landmark_mesh.Mesh`` for
the Spec 0025 North Africa landmarks. All coordinates are local metres with
+Z up; faces are offset cleanly to prevent z-fighting and foundation skirts
extend well below local grade.
"""

import math
from mathutils import Vector
from mathutils.geometry import tessellate_polygon
from masonry import section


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


def ring_curtain(m, ring, terrain_z, wall_mat, trim_mat, lod, *,
                 wall_h=10.0, width=2.2, batter=0.45, skirt=14.0,
                 parapet_h=1.2, merlons=True, merlon_pitch=2.6, level_z=None):
    """Build a continuous battered curtain wall & parapet around ``ring``."""
    n = len(ring)
    # Normalize to CCW (+Z area) so outward normals and m.prism winding always match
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
        if ln < 1e-4:
            out_dirs.append((1.0, 0.0))
            continue
        out_dirs.append((dy / ln, -dx / ln))

    # Vertex-averaged outward normal for watertight mitred corners
    v_norms = []
    for i in range(n):
        n0 = out_dirs[(i - 1) % n]
        n1 = out_dirs[i]
        sx, sy = n0[0] + n1[0], n0[1] + n1[1]
        ln = math.hypot(sx, sy)
        if ln < 1e-4:
            v_norms.append(n1)
        else:
            # Clamp mitre factor to avoid spikes on acute corners
            dot = max(0.35, n0[0] * (sx / ln) + n0[1] * (sy / ln))
            scale = min(1.8, 1.0 / dot)
            v_norms.append((sx / ln * scale, sy / ln * scale))

    hw_top = width * 0.5
    hw_bot = hw_top + batter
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

        # Coping band & outer parapet
        if lod < 2:
            cop_lo = [
                (x0 + nx0 * (hw_top + 0.18), y0 + ny0 * (hw_top + 0.18), z_top0 - 0.15),
                (x1 + nx1 * (hw_top + 0.18), y1 + ny1 * (hw_top + 0.18), z_top1 - 0.15),
                (x1 + nx1 * (hw_top - 0.5), y1 + ny1 * (hw_top - 0.5), z_top1 - 0.15),
                (x0 + nx0 * (hw_top - 0.5), y0 + ny0 * (hw_top - 0.5), z_top0 - 0.15),
            ]
            cop_hi = [(vx, vy, vz + 0.35) for vx, vy, vz in cop_lo]
            m.prism(cop_lo, cop_hi, trim_mat)

        if parapet_h > 0:
            par_lo = [
                (x0 + nx0 * hw_top, y0 + ny0 * hw_top, z_top0),
                (x1 + nx1 * hw_top, y1 + ny1 * hw_top, z_top1),
                (x1 + nx1 * (hw_top - 0.45), y1 + ny1 * (hw_top - 0.45), z_top1),
                (x0 + nx0 * (hw_top - 0.45), y0 + ny0 * (hw_top - 0.45), z_top0),
            ]
            par_hi = [(vx, vy, vz + parapet_h * (0.65 if merlons and lod == 0 else 1.0))
                      for vx, vy, vz in par_lo]
            m.prism(par_lo, par_hi, wall_mat)

        if merlons and lod == 0 and seg_len > merlon_pitch * 1.15:
            count = max(1, int(seg_len / merlon_pitch))
            ux, uy = (x1 - x0) / seg_len, (y1 - y0) / seg_len
            onx, ony = out_dirs[i]
            for k in range(count):
                t = (k + 0.5) / count
                mx = x0 + (x1 - x0) * t + onx * (hw_top - 0.25)
                my = y0 + (y1 - y0) * t + ony * (hw_top - 0.25)
                mz = z_top0 + (z_top1 - z_top0) * t + parapet_h * 0.65
                _oriented_box(m, mx, my, mz, 1.15, 0.52, parapet_h * 0.65,
                              ux, uy, trim_mat)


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


def bastion_tower(m, x, y, z_bot, z_top, radius, wall_mat, trim_mat, lod, *,
                  sides=None, parapet=True, cap=False):
    """Cylindrical/polygonal defensive bastion tower with coping and crenellations."""
    s = sides or (12, 8, 6)[lod]
    section(m, x, y, [
        (z_bot, radius * 1.12),
        (z_bot + 0.55 * (z_top - z_bot), radius * 1.04),
        (z_top - 0.35, radius),
    ], wall_mat, s)
    section(m, x, y, [
        (z_top - 0.45, radius * 0.99),
        (z_top - 0.15, radius * 1.07),
        (z_top + 0.12, radius * 1.05),
    ], trim_mat, s)
    if parapet:
        n_m = s if lod == 0 else (s // 2 if lod == 1 else 0)
        section(m, x, y, [
            (z_top + 0.12, radius * 1.02),
            (z_top + 0.95, radius * 1.02),
        ], wall_mat, s)
        for k in range(n_m):
            a = math.tau * k / n_m
            ux, uy = -math.sin(a), math.cos(a)
            _oriented_box(m, x + math.cos(a) * radius * 0.95,
                          y + math.sin(a) * radius * 0.95,
                          z_top + 0.92, radius * 0.34, 0.55, 0.72, ux, uy, trim_mat)
    if cap:
        section(m, x, y, [
            (z_top + 0.1, radius * 0.92),
            (z_top + radius * 0.85, 0.18),
        ], trim_mat, s)


def ottoman_dome(m, x, y, z, radius, height, dome_mat, drum_mat, trim_mat,
                 dark_mat, lod, *, drum_h=3.2, finial_mat=None, ribs=True,
                 small=False):
    """Drummed Ottoman lead/stone hemisphere dome with clerestory and finial."""
    sides = (14, 10, 6)[lod] if small else (20, 14, 8)[lod]
    if drum_h > 0:
        section(m, x, y, [
            (z - 0.3, radius * 1.04),
            (z + drum_h * 0.85, radius * 1.02),
            (z + drum_h, radius * 1.06),
        ], drum_mat, sides)
        if lod < 2 and not small:
            n_win = 10 if lod == 0 else 6
            for k in range(n_win):
                a = math.tau * k / n_win
                ca, sa = math.cos(a), math.sin(a)
                m.beam((x + radius * 0.98 * ca, y + radius * 0.98 * sa, z + drum_h * 0.50),
                       (x + radius * 1.07 * ca, y + radius * 1.07 * sa, z + drum_h * 0.50),
                       radius * 0.14, dark_mat, depth=drum_h * 0.52, sides=4)
    z0 = z + drum_h
    n_lat = (6, 4, 3)[lod] if small else (8, 6, 4)[lod]
    profile = [(z0 + height * math.sin(t), max(0.12, radius * math.cos(t)))
               for t in (math.pi * 0.5 * i / n_lat for i in range(n_lat))]
    profile.append((z0 + height, 0.08))
    section(m, x, y, profile, dome_mat, sides)
    if ribs and lod == 0:
        for k in range(12):
            a = math.tau * k / 12
            ca, sa = math.cos(a), math.sin(a)
            for p0, p1 in zip(profile[:-1], profile[1:]):
                m.beam((x + p0[1] * ca, y + p0[1] * sa, p0[0]),
                       (x + p1[1] * ca, y + p1[1] * sa, p1[0]),
                       max(0.08, radius * 0.018), trim_mat, depth=max(0.07, radius * 0.015))
    if finial_mat is not None:
        alem(m, x, y, z0 + height, max(1.2, radius * 0.28), finial_mat, lod)


def half_dome(m, x, y, z, radius, height, angle_deg, dome_mat, trim_mat, lod):
    """Ottoman structural half-dome abutting a central pier/dome."""
    n_arc = (10, 7, 4)[lod]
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
    # Close flat back chord at angle_deg +/- 90
    back_base = len(verts)
    verts.append((x, y, z))
    for i in range(n_lat):
        p_left = i * stride
        p_right = i * stride + n_arc
        if i < n_lat - 1:
            faces.append((back_base, p_left, (i + 1) * stride))
            faces.append((back_base, (i + 1) * stride + n_arc, p_right))
    m.add(verts, faces, dome_mat)
    # Collar arch rib on the open chord
    if lod < 2:
        p_l = (x + radius * math.cos(a0), y + radius * math.sin(a0), z)
        p_r = (x + radius * math.cos(a1), y + radius * math.sin(a1), z)
        m.beam(p_l, p_r, 0.35, trim_mat, depth=0.45)


def alem(m, x, y, z, h, mat, lod):
    """Ottoman/Islamic crescent spire finial (three spheres + crescent)."""
    m.beam((x, y, z - 0.1), (x, y, z + h * 0.85), max(0.09, h * 0.06), mat, sides=6)
    if lod < 2:
        for frac, rad in ((0.28, 0.14), (0.54, 0.11), (0.74, 0.08)):
            section(m, x, y, [
                (z + h * (frac - rad * 0.7), h * rad * 0.4),
                (z + h * frac, h * rad),
                (z + h * (frac + rad * 0.7), h * rad * 0.4),
            ], mat, 8 if lod == 0 else 6)
        # Crescent silhouette
        m.beam((x - h * 0.18, y, z + h * 0.90), (x + h * 0.18, y, z + h * 0.90),
               max(0.08, h * 0.07), mat, sides=4)


def pencil_minaret(m, x, y, z_base, height, radius, wall_mat, trim_mat,
                   spire_mat, finial_mat, lod, *, balconies=3):
    """Slender Ottoman pencil minaret with polygonal shaft, sherefes and needle spire."""
    sides = (12, 8, 6)[lod]
    base_h = height * 0.16
    shaft_h = height * 0.60
    spire_h = height * 0.22
    # Square chamfered plinth
    m.block(x, y, z_base, radius * 2.5, radius * 2.5, base_h, wall_mat,
            top=(radius * 2.15, radius * 2.15))
    # Main slender fluted/polygonal shaft
    z_shaft_top = z_base + base_h + shaft_h
    section(m, x, y, [
        (z_base + base_h - 0.2, radius * 1.02),
        (z_base + base_h + shaft_h * 0.5, radius * 0.94),
        (z_shaft_top, radius * 0.86),
    ], wall_mat, sides)
    # Sherefe cantilevered balconies
    for k in range(balconies):
        bz = z_base + base_h + shaft_h * (0.48 + 0.24 * k)
        br = radius * (0.94 - 0.03 * k)
        section(m, x, y, [
            (bz - 0.65, br * 0.98),
            (bz, br * 1.48),
            (bz + 0.55, br * 1.50),
            (bz + 1.05, br * 1.44),
        ], trim_mat, sides)
    # Conical lead-clad spire & crescent alem
    section(m, x, y, [
        (z_shaft_top - 0.1, radius * 0.90),
        (z_shaft_top + spire_h, 0.12),
    ], spire_mat, sides)
    alem(m, x, y, z_shaft_top + spire_h, max(2.0, height * 0.06), finial_mat, lod)


def square_minaret(m, x, y, z_base, width, height, wall_mat, trim_mat,
                   roof_mat, dark_mat, finial_mat, lod, *, yaw_deg=0.0):
    """Almohad / Ziri / Mamluk square stone minaret with blind arches & lantern."""
    ang = math.radians(yaw_deg)
    ux, uy = math.cos(ang), math.sin(ang)
    vx, vy = -uy, ux
    shaft_h = height * 0.74
    lantern_h = height * 0.16
    cap_h = height * 0.08
    # Main square shaft
    _oriented_box(m, x, y, z_base, width, width, shaft_h, ux, uy, wall_mat, taper=0.97)
    # Cornice & crenellated gallery platform
    _oriented_box(m, x, y, z_base + shaft_h - 0.6, width * 1.06, width * 1.06, 0.8,
                  ux, uy, trim_mat)
    # Blind recessed panels & paired arched openings on each of the 4 faces
    if lod < 2:
        for nx, ny in ((ux, uy), (-ux, -uy), (vx, vy), (-vx, -vy)):
            tx, ty = -ny, nx
            for z_band, bh in ((height * 0.22, height * 0.20),
                               (height * 0.48, height * 0.18)):
                for sign in (-0.22, 0.22):
                    px = x + nx * (width * 0.495) + tx * (width * sign)
                    py = y + ny * (width * 0.495) + ty * (width * sign)
                    _oriented_box(m, px, py, z_base + z_band, 0.14, width * 0.24, bh,
                                  nx, ny, dark_mat)
                    # Stone frame strip
                    _oriented_box(m, px + nx * 0.02, py + ny * 0.02,
                                  z_base + z_band - 0.18, 0.10, width * 0.30, 0.20,
                                  nx, ny, trim_mat)
        # Corner merlons around the main parapet
        if lod == 0:
            for sx in (-0.42, 0.0, 0.42):
                for sy in (-0.42, 0.42):
                    mx = x + ux * width * sx + vx * width * sy
                    my = y + uy * width * sx + vy * width * sy
                    _oriented_box(m, mx, my, z_base + shaft_h + 0.2, 0.9, 0.9, 1.15,
                                  ux, uy, trim_mat)
                if sx != 0.0:
                    mx = x + ux * width * sx
                    my = y + uy * width * sx
                    for sy in (-0.42, 0.42):
                        pass
            for sy in (0.0,):
                for sx in (-0.42, 0.42):
                    _oriented_box(m, x + ux * width * sx, y + uy * width * sx,
                                  z_base + shaft_h + 0.2, 0.9, 0.9, 1.15, ux, uy, trim_mat)

    # Upper square lantern stage + dome/pyramid cap + jamur finial
    lw = width * 0.52
    _oriented_box(m, x, y, z_base + shaft_h, lw, lw, lantern_h, ux, uy, wall_mat)
    _oriented_box(m, x, y, z_base + shaft_h + lantern_h - 0.3, lw * 1.12, lw * 1.12, 0.4,
                  ux, uy, trim_mat)
    if lod < 2:
        for nx, ny in ((ux, uy), (-ux, -uy), (vx, vy), (-vx, -vy)):
            px = x + nx * (lw * 0.505)
            py = y + ny * (lw * 0.505)
            _oriented_box(m, px, py, z_base + shaft_h + lantern_h * 0.25,
                          0.12, lw * 0.36, lantern_h * 0.48, nx, ny, dark_mat)
    section(m, x, y, [
        (z_base + shaft_h + lantern_h, lw * 0.54),
        (z_base + shaft_h + lantern_h + cap_h * 0.65, lw * 0.36),
        (z_base + shaft_h + lantern_h + cap_h, 0.14),
    ], roof_mat, (12, 8, 4)[lod])
    alem(m, x, y, z_base + shaft_h + lantern_h + cap_h, max(1.6, height * 0.06),
         finial_mat, lod)


def wing_block(m, cx, cy, z_bot, z_eave, length, width, wall_mat, trim_mat,
               dark_mat, lod, *, yaw_deg=0.0, roof_mat=None, roof_h=0.0,
               floors=2, bay_pitch=6.0, arcade_ground=False, parapet_h=0.9,
               z_grade=None):
    """Oriented North African / Ottoman courtyard wing with recessed bays and optional tile roof."""
    ang = math.radians(yaw_deg)
    ux, uy = math.cos(ang), math.sin(ang)
    vx, vy = -uy, ux
    _oriented_box(m, cx, cy, z_bot, length, width, z_eave - z_bot, ux, uy, wall_mat)
    _oriented_box(m, cx, cy, z_eave - 0.45, length + 0.5, width + 0.5, 0.48, ux, uy, trim_mat)
    if parapet_h > 0 and roof_h <= 0.1:
        # Flat Mediterranean terrace parapet around edge
        for sign in (-1.0, 1.0):
            _oriented_box(m, cx + vx * sign * (width * 0.5 - 0.28),
                          cy + vy * sign * (width * 0.5 - 0.28),
                          z_eave, length, 0.55, parapet_h, ux, uy, trim_mat)
            _oriented_box(m, cx + ux * sign * (length * 0.5 - 0.28),
                          cy + uy * sign * (length * 0.5 - 0.28),
                          z_eave, 0.55, width, parapet_h, ux, uy, trim_mat)
    elif roof_mat is not None and roof_h > 0.1:
        _oriented_box(m, cx, cy, z_eave, length + 0.7, width + 0.7, roof_h,
                      ux, uy, roof_mat, taper=0.22)

    if lod < 2 and length > bay_pitch * 1.4:
        n_bays = max(2, int((length - 3.0) / bay_pitch))
        if z_grade is not None:
            z_start = z_grade
        elif z_eave <= 0.0:
            z_start = max(z_bot, z_eave - min(14.0, max(6.0, (z_eave - z_bot) * 0.72)))
        else:
            z_start = max(z_bot, -0.5)
        h_wall = max(2.0, z_eave - z_start)
        for side in (-1.0, 1.0):
            for k in range(n_bays):
                u = (k + 0.5 - n_bays * 0.5) * (length - 3.6) / n_bays
                bx = cx + ux * u + vx * side * (width * 0.5 + 0.04)
                by = cy + uy * u + vy * side * (width * 0.5 + 0.04)
                if arcade_ground:
                    _oriented_box(m, bx, by, z_start + 0.2, bay_pitch * 0.52, 0.14,
                                  min(4.2, h_wall * 0.42), ux, uy, dark_mat)
                if lod == 0:
                    for fl in range(1 if arcade_ground else 0, floors):
                        wz = z_start + (fl + 0.35) * (h_wall / max(1, floors))
                        wh = min(2.2, (h_wall / max(1, floors)) * 0.48)
                        _oriented_box(m, bx, by, wz, 1.35, 0.12, wh, ux, uy, dark_mat)
                        _oriented_box(m, bx, by, wz - 0.16, 1.65, 0.20, 0.18, ux, uy, trim_mat)
