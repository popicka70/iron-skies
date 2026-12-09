"""The Hradcany palace ranges, courtyards, towers, Golden Lane and South Gardens in 1944."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import PragueMasonry, rotated, _open_box
from gothic import face
from landmark_mesh import export, material


SIZE = (569.575, 186.748)
GRADE = (-250, 0)

# 30 m DEM elevation grid (relative to GRADE (-250, 0) at 263.76 m MSL),
# x in [-280..280] step 20 (29 cols), y in [-100..80] step 10 (19 rows).
_DEM_XS = tuple(range(-280, 290, 20))
_DEM_YS = tuple(range(-100, 90, 10))
_DEM_GRID = (
    # y = -100 .. 80
    (-11.2,-11.5,-12.2,-12.5,-11.8,-10.0,-9.1,-9.4,-10.4,-11.5,-13.3,-15.8,-17.7,-19.8,-22.0,-23.7,-27.0,-32.4,-37.2,-41.2,-44.5,-47.1,-49.7,-53.0,-55.6,-58.3,-59.0,-60.0,-61.3),
    (-7.7,-8.8,-9.2,-9.4,-8.5,-6.5,-5.6,-6.1,-6.9,-8.2,-10.3,-12.9,-15.0,-17.2,-19.3,-21.3,-24.7,-29.7,-34.4,-38.5,-41.8,-44.3,-47.5,-50.4,-53.6,-57.7,-57.7,-59.3,-60.6),
    (-5.6,-6.2,-6.4,-6.5,-5.4,-3.5,-2.6,-2.9,-4.0,-5.3,-7.1,-10.0,-12.1,-14.5,-16.1,-18.4,-22.1,-26.2,-31.3,-35.3,-38.5,-41.3,-44.1,-47.2,-51.3,-54.3,-55.8,-58.3,-59.3),
    (-4.1,-3.9,-4.3,-3.8,-2.5,-1.5,0.3,-0.3,-1.9,-2.9,-4.1,-7.0,-9.2,-11.0,-12.7,-15.2,-18.4,-22.4,-27.6,-31.3,-34.6,-37.5,-39.9,-43.4,-47.8,-50.6,-53.5,-55.2,-57.5),
    (-3.1,-2.4,-2.6,-1.5,-1.0,0.3,2.2,0.9,-0.4,-1.1,-1.7,-4.3,-5.8,-7.4,-9.2,-11.4,-14.5,-18.6,-22.7,-27.2,-30.5,-32.9,-35.4,-38.8,-43.3,-46.8,-49.6,-51.5,-55.2),
    (-2.5,-1.8,-1.3,-0.4,0.2,1.8,2.0,1.7,0.8,-0.6,-0.6,-1.9,-2.2,-3.7,-5.2,-7.4,-10.3,-13.9,-17.6,-22.6,-25.7,-28.2,-30.8,-33.4,-38.2,-41.9,-44.2,-47.2,-50.7),
    (-2.0,-1.2,-0.7,-0.0,1.1,1.7,1.6,2.2,0.5,-0.4,-0.1,0.3,0.5,-0.1,-1.3,-3.3,-6.0,-9.2,-12.4,-17.5,-20.9,-23.5,-25.7,-27.9,-32.6,-35.5,-38.2,-42.0,-45.0),
    (-1.1,-0.7,-0.7,0.1,1.1,1.0,1.0,1.2,-0.1,-0.7,0.7,2.0,2.6,2.9,2.1,0.5,-2.3,-4.7,-7.8,-12.9,-16.1,-18.7,-20.6,-22.8,-26.0,-28.6,-31.8,-36.3,-39.3),
    (0.3,-0.5,-0.6,-0.0,0.4,0.2,0.2,0.1,-1.0,-0.3,1.6,3.0,4.0,5.4,5.0,2.7,0.6,-1.2,-5.2,-8.7,-11.8,-14.2,-15.6,-17.8,-19.8,-22.1,-26.2,-30.5,-33.8),
    (1.2,-0.2,-0.4,-0.7,-0.4,-0.4,-0.2,-0.6,-1.4,0.5,2.6,4.2,5.4,6.9,5.3,4.0,2.7,0.1,-3.3,-5.3,-8.3,-10.0,-11.3,-13.1,-14.1,-17.9,-20.9,-24.9,-29.5),
    (1.7,0.3,-0.5,-1.3,-1.1,-0.4,-0.3,-1.0,-0.5,1.2,3.9,5.6,6.6,6.8,5.2,4.2,2.1,0.1,-2.1,-3.1,-5.5,-6.4,-8.0,-8.7,-11.0,-14.8,-16.4,-21.4,-25.6),
    (2.0,0.6,-0.6,-1.5,-0.7,-0.1,-0.3,-0.5,0.2,1.9,5.1,7.3,7.3,6.3,4.7,3.3,1.3,-0.5,-1.4,-2.2,-3.3,-4.1,-5.1,-5.5,-9.7,-12.4,-14.5,-18.8,-22.5),
    (2.2,0.7,-0.7,-0.8,0.2,0.5,0.6,0.1,0.6,2.9,6.2,8.9,7.3,6.1,4.1,2.1,0.1,-0.9,-0.9,-1.5,-2.1,-2.7,-2.7,-5.5,-8.9,-10.8,-13.6,-16.8,-20.6),
    (1.9,0.8,-0.4,0.3,1.4,1.7,1.9,1.1,1.1,3.7,7.3,8.5,7.2,5.8,3.2,1.0,-0.7,-1.1,-0.8,-1.3,-1.2,-1.6,-3.0,-5.8,-8.6,-10.4,-12.7,-15.6,-19.6),
    (1.5,0.9,0.6,1.3,2.5,3.1,3.5,1.8,1.1,4.2,5.9,7.1,7.0,4.6,2.2,0.1,-1.1,-1.4,-1.4,-1.6,-1.2,-2.0,-3.5,-6.1,-8.5,-10.2,-11.8,-15.2,-18.6),
    (0.9,1.2,1.2,2.2,3.2,4.6,4.2,1.8,1.0,2.7,3.9,5.3,5.1,2.9,1.1,-0.8,-1.7,-2.0,-2.6,-2.2,-2.2,-3.2,-4.4,-6.9,-8.9,-10.1,-12.0,-15.1,-17.7),
    (0.4,1.0,1.5,2.1,3.5,6.1,3.0,1.3,0.3,-0.3,1.3,1.8,2.5,0.7,-0.7,-2.2,-2.4,-3.8,-4.1,-3.4,-4.4,-4.6,-6.2,-8.3,-9.8,-11.3,-13.1,-15.4,-18.5),
    (-0.1,0.6,0.8,1.5,3.5,3.5,1.4,0.2,-2.4,-3.6,-2.4,-3.2,-2.0,-2.2,-3.2,-4.1,-4.8,-6.1,-5.9,-6.6,-7.0,-7.0,-9.1,-10.2,-11.8,-13.1,-14.7,-17.1,-20.2),
    (-0.9,-0.4,-0.6,0.4,1.0,0.4,-0.7,-2.8,-5.3,-6.9,-7.7,-8.8,-7.0,-5.8,-6.5,-6.9,-7.9,-8.7,-9.5,-10.1,-9.9,-11.1,-12.4,-13.3,-15.2,-15.5,-17.3,-19.6,-22.4),
)


def terrain_z(x, y):
    """Bilinear sample of the installed 30 m DEM relative to GRADE (-250, 0)."""
    fx = min(max((x + 280.0) / 20.0, 0.0), 28.0)
    fy = min(max((y + 100.0) / 10.0, 0.0), 18.0)
    ix = min(int(fx), 27)
    iy = min(int(fy), 17)
    tx, ty = fx - ix, fy - iy
    r0, r1 = _DEM_GRID[iy], _DEM_GRID[iy + 1]
    b0 = r0[ix] * (1.0 - tx) + r0[ix + 1] * tx
    b1 = r1[ix] * (1.0 - tx) + r1[ix + 1] * tx
    return b0 * (1.0 - ty) + b1 * ty


def _ground_quad_patch(m, x0, x1, y0, y1, nx, ny, dz, mat, *, skirt=2.6):
    """Build a terrain-conforming surface patch with perimeter skirt."""
    dx = (x1 - x0) / nx
    dy = (y1 - y0) / ny
    top = [[(x0 + i * dx, y0 + j * dy, terrain_z(x0 + i * dx, y0 + j * dy) + dz)
            for i in range(nx + 1)] for j in range(ny + 1)]
    verts = [pt for row in top for pt in row]
    faces = []
    stride = nx + 1
    for j in range(ny):
        for i in range(nx):
            a = j * stride + i
            faces.append((a, a + 1, a + 1 + stride, a + stride))
    if skirt > 0:
        ring_idx = ([i for i in range(nx)]
                    + [j * stride + nx for j in range(ny)]
                    + [ny * stride + i for i in range(nx, 0, -1)]
                    + [j * stride for j in range(ny, 0, -1)])
        base_start = len(verts)
        for idx in ring_idx:
            vx, vy, vz = verts[idx]
            verts.append((vx, vy, vz - skirt))
        rn = len(ring_idx)
        for k in range(rn):
            nk = (k + 1) % rn
            faces.append((ring_idx[k], base_start + k, base_start + nk, ring_idx[nk]))
    m.add(verts, faces, mat)


def _courtyard_paving(m, lod, x0, x1, y0, y1, nx, ny, dz, cobble, kerb, seam,
                      *, walk_w=1.8, cross_x=None, cross_y=None):
    """Patterned granite courtyard floor with perimeter flagstone kerbs & axial walks."""
    _ground_quad_patch(m, x0, x1, y0, y1, nx, ny, dz, cobble, skirt=3.0)
    if lod >= 2:
        return
    # Perimeter flagstone kerb strips seated slightly proud (+0.04 m) with skirts into base
    ww = min(walk_w, (x1 - x0) * .18, (y1 - y0) * .18)
    _ground_quad_patch(m, x0, x1, y0, y0 + ww, nx, 1, dz + .045, kerb, skirt=.22)
    _ground_quad_patch(m, x0, x1, y1 - ww, y1, nx, 1, dz + .045, kerb, skirt=.22)
    _ground_quad_patch(m, x0, x0 + ww, y0 + ww, y1 - ww, 1, ny, dz + .045, kerb, skirt=.22)
    _ground_quad_patch(m, x1 - ww, x1, y0 + ww, y1 - ww, 1, ny, dz + .045, kerb, skirt=.22)
    if cross_x is not None:
        cx, cw = cross_x
        _ground_quad_patch(m, cx - cw / 2, cx + cw / 2, y0 + ww, y1 - ww, 1, ny, dz + .05, kerb, skirt=.22)
    if cross_y is not None:
        cy, ch = cross_y
        _ground_quad_patch(m, x0 + ww, x1 - ww, cy - ch / 2, cy + ch / 2, nx, 1, dz + .05, kerb, skirt=.22)
    if lod == 0:
        # Subtle dark granite drainage/cobble grid bands
        span_x, span_y = x1 - x0, y1 - y0
        if span_x > 26:
            for frac in (.33, .67):
                gx = x0 + span_x * frac
                _ground_quad_patch(m, gx - .28, gx + .28, y0 + ww, y1 - ww, 1, ny, dz + .025, seam, skirt=.18)
        if span_y > 26:
            for frac in (.33, .67):
                gy = y0 + span_y * frac
                _ground_quad_patch(m, x0 + ww, x1 - ww, gy - .28, gy + .28, nx, 1, dz + .025, seam, skirt=.18)


def _radial_plaza(m, lod, cx, cy, dz, radii, mats, *, sides=16):
    """Concentric segmented stone plaza rings anchored into the courtyard floor."""
    if lod >= 2:
        return
    n = sides if lod == 0 else max(8, sides // 2)
    z_top = terrain_z(cx, cy) + dz
    z_bot = z_top - .35
    for idx, (r_in, r_out, mat, off_z) in enumerate(zip(radii[:-1], radii[1:], mats, (.06, .04, .055))):
        zt = z_top + off_z
        lo, hi = [], []
        for i in range(n):
            a = math.tau * i / n
            ca, sa = math.cos(a), math.sin(a)
            lo.append((cx + r_in * ca, cy + r_in * sa, zt))
            hi.append((cx + r_out * ca, cy + r_out * sa, zt))
        verts = [*lo, *hi]
        faces = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
        # Outer drop skirt to ground
        sk_start = len(verts)
        for i in range(n):
            a = math.tau * i / n
            verts.append((cx + r_out * math.cos(a), cy + r_out * math.sin(a), z_bot))
        for i in range(n):
            ni = (i + 1) % n
            faces.append((n + i, sk_start + i, sk_start + ni, n + ni))
        m.add(verts, faces, mat)
    if lod == 0:
        r_max = radii[-1]
        for k in range(8):
            a = math.tau * k / 8
            p0 = (cx + radii[0] * math.cos(a), cy + radii[0] * math.sin(a), z_top + .065)
            p1 = (cx + r_max * math.cos(a), cy + r_max * math.sin(a), z_top + .065)
            m.beam(p0, p1, .34, mats[-1], depth=.10)


def _retaining_wall(a, points, width, *, parapet_h=1.0, buttresses=False,
                    balustrade=False, bottom_pad=9.0, wall_mat=None):
    """Build a terrain-grounded bastioned retaining wall with buttresses & coping."""
    m, lod = a.m, a.lod
    wmat = wall_mat or a.wall
    for (x0, y0, z0), (x1, y1, z1) in zip(points, points[1:]):
        dx, dy = x1 - x0, y1 - y0
        seg_len = math.hypot(dx, dy)
        if seg_len < .2:
            continue
        nx, ny = -dy / seg_len * width / 2, dx / seg_len * width / 2
        bot = min(terrain_z(x0, y0), terrain_z(x1, y1), z0, z1) - bottom_pad
        lo = [(x0 - nx, y0 - ny, bot), (x1 - nx, y1 - ny, bot),
              (x1 + nx, y1 + ny, bot), (x0 + nx, y0 + ny, bot)]
        hi = [(x0 - nx, y0 - ny, z0), (x1 - nx, y1 - ny, z1),
              (x1 + nx, y1 + ny, z1), (x0 + nx, y0 + ny, z0)]
        m.prism(lo, hi, wmat)
        # Coping band & lower cornice string course
        m.beam((x0, y0, z0 + .12), (x1, y1, z1 + .12), width + .38, a.trim, depth=.30)
        if lod == 0:
            m.beam((x0, y0, z0 - 1.6), (x1, y1, z1 - 1.6), width + .22, a.trim, depth=.24)
        if parapet_h > 0:
            if balustrade and lod == 0:
                m.beam((x0, y0, z0 + parapet_h), (x1, y1, z1 + parapet_h),
                       width * .56, a.trim, depth=.22)
                posts = max(2, int(seg_len / 4.0))
                for pi in range(posts + 1):
                    t = pi / posts
                    px, py, pz = x0 + dx * t, y0 + dy * t, z0 + (z1 - z0) * t
                    m.block(px, py, pz + .15, .44, .44, parapet_h - .15, a.trim)
            else:
                m.beam((x0, y0, z0 + parapet_h * .55), (x1, y1, z1 + parapet_h * .55),
                       width * .52, a.trim, depth=parapet_h * .85)
        if buttresses and lod < 2 and seg_len > 7.5:
            count = max(1, int(seg_len / (8.0 if lod == 0 else 15.0)))
            ux, uy = -dy / seg_len, dx / seg_len
            if uy > 0:
                ux, uy = -ux, -uy
            for k in range(count):
                t = (k + .5) / count
                bx, by, bz = x0 + dx * t, y0 + dy * t, z0 + (z1 - z0) * t
                bbot = terrain_z(bx + ux * 1.6, by + uy * 1.6) - 6.0
                m.block(bx + ux * (width * .5 + .48), by + uy * (width * .5 + .48),
                        bbot, 1.25, 1.25, bz - bbot - .2, wmat, top=(.76, .76))
                if lod == 0:
                    m.block(bx + ux * (width * .5 + .45), by + uy * (width * .5 + .45),
                            bz - .24, .88, .88, .26, a.trim)


def _stair_flight(a, x0, y0, z0, x1, y1, z1, width, steps):
    """Build a stepped granite staircase with flanking stone balustrades."""
    m, lod = a.m, a.lod
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    ln = math.hypot(dx, dy)
    if ln < .2:
        return
    nx, ny = -dy / ln, dx / ln
    n = steps if lod == 0 else max(3, steps // 3)
    for k in range(n):
        t0, t1 = k / n, (k + 1) / n
        mx, my = x0 + dx * (t0 + t1) / 2, y0 + dy * (t0 + t1) / 2
        sz_top = z0 + dz * t0
        sz_bot = min(z0, z1) - 4.0
        ang = math.degrees(math.atan2(dy, dx))
        start = len(m.verts)
        m.block(0, 0, sz_bot, ln / n + .10, width, sz_top - sz_bot + .22, a.trim)
        rotated(m, start, mx, my, ang)
    for side in (-1, 1):
        ox, oy = nx * side * (width / 2 + .4), ny * side * (width / 2 + .4)
        m.beam((x0 + ox, y0 + oy, z0 + .85), (x1 + ox, y1 + oy, z1 + .85), .78, a.wall, depth=1.55)


def _matyas_gate(a, x, y, yaw):
    """1614 Mannerist/Early Baroque Matyas Gate proud triumphal archway on both E & W faces."""
    m, lod = a.m, a.lod
    start = len(m.verts)
    gate_stone = material("Matyas Gate warm sandstone", (.395, .336, .250), .88)
    for side in (-1, 1):
        # Projecting triumphal pavilion proud of the 15 m range (+/- 7.5 m)
        f = face(side * 7.45, 0, 0, side, 0)
        _open_box(m, f, -6.4, 6.4, -1.5, 12.6, -0.3, 1.15, gate_stone)
        # Rusticated central carriage arch + 2 flanking arched portals with deep reveals
        a.arched_opening(f, 0, .0, 4.0, 8.2, trim=gate_stone, pane=a.dark, depth=1.45, n_seg=6)
        for u in (-4.1, 4.1):
            a.arched_opening(f, u, .0, 2.0, 4.8, trim=gate_stone, pane=a.dark, depth=1.35, n_seg=4)
        if lod < 2:
            # Paired engaged Tuscan columns on pedestals flanking portals
            for u in (-5.65, -2.55, 2.55, 5.65):
                _open_box(m, f, u - .48, u + .48, -0.2, 2.0, 1.0, 1.55, gate_stone)
                _open_box(m, f, u - .36, u + .36, 2.0, 10.6, 1.0, 1.50, gate_stone)
                _open_box(m, f, u - .46, u + .46, 10.4, 10.9, 1.0, 1.62, gate_stone)
            # Entablature architrave, frieze & projecting cornice
            _open_box(m, f, -6.7, 6.7, 10.9, 12.5, .95, 1.80, gate_stone)
            # Attic relief tablet & scrolled Baroque pediment + heraldic cartouche (1614 crest)
            _open_box(m, f, -4.8, 4.8, 12.5, 15.6, .85, 1.45, gate_stone)
            a.pediment_cap(f, 0, 15.6, 8.2, 2.5, 1.48, gate_stone, style="seg")
            _open_box(m, f, -1.35, 1.35, 13.0, 15.0, 1.35, 1.72, a.trim)
            if lod == 0:
                _open_box(m, f, -0.75, 0.75, 13.4, 14.6, 1.65, 1.85, a.gold)
                for u in (-5.2, 5.2):
                    m.block(side * 8.5, side * u, 12.5, .95, .95, 3.0, gate_stone, top=(.14, .14))
                    m.block(side * 8.5, side * u, 15.5, .26, .26, .45, a.gold, top=(.04, .04))
    rotated(m, start, x, y, yaw)


def _cour_dhonneur_fence(a):
    """Wrought-iron 1st Courtyard fence, monumental gate piers & Battling Titans sculptures."""
    m, lod = a.m, a.lod
    x0, y0, x1, y1 = -275.0, -58.0, -282.0, -6.0
    dx, dy = x1 - x0, y1 - y0
    _retaining_wall(a, [(x0, y0, terrain_z(x0, y0) + 1.55),
                        (x1, y1, terrain_z(x1, y1) + 1.55)],
                    1.20, parapet_h=0, bottom_pad=3.5, wall_mat=a.trim)
    for ti, big in ((.08, False), (.25, False), (.42, True), (.58, True), (.75, False), (.92, False)):
        px, py = x0 + dx * ti, y0 + dy * ti
        pz = terrain_z(px, py) + .75
        pw = 2.25 if big else 1.15
        ph = 5.8 if big else 4.1
        m.block(px, py, pz - 1.5, pw + .3, pw + .3, 2.4, a.wall)
        m.block(px, py, pz + .9, pw, pw, ph - .9, a.trim)
        m.block(px, py, pz + ph, pw + .42, pw + .42, .48, a.trim)
        if big:
            # Multi-part Battling Titans sculptural silhouettes on gate piers
            m.block(px, py, pz + ph + .46, 1.45, 1.45, 1.9, a.wall, top=(.95, .85))
            if lod == 0:
                m.block(px - .25, py + .12, pz + ph + 2.30, .78, .78, 1.35, a.wall, top=(.42, .42))
                m.block(px + .32, py - .18, pz + ph + 1.95, .65, .65, 1.15, a.wall, top=(.25, .25))
                m.block(px - .35, py + .20, pz + ph + 3.45, .42, .42, .85, a.wall, top=(.15, .15))
        else:
            m.block(px, py, pz + ph + .46, .75, .75, .95, a.trim, top=(.32, .32))
            if lod == 0:
                m.block(px, py, pz + ph + 1.38, .45, .45, .60, a.wall, top=(.12, .12))
    z_lo = terrain_z((x0 + x1) / 2, (y0 + y1) / 2) + 1.75
    z_hi = z_lo + 2.65
    m.beam((x0, y0, z_hi), (x1, y1, z_hi), .14, a.iron, depth=.14)
    m.beam((x0, y0, z_lo + .25), (x1, y1, z_lo + .25), .14, a.iron, depth=.14)
    if lod == 0:
        m.beam((x0, y0, (z_lo + z_hi) * .52), (x1, y1, (z_lo + z_hi) * .52), .10, a.iron, depth=.10)
        n_bars = 40
        for k in range(1, n_bars):
            t = k / n_bars
            bx, by = x0 + dx * t, y0 + dy * t
            bz = terrain_z(bx, by) + 1.55
            m.block(bx, by, bz, .10, .10, 2.95, a.iron)


def _kohls_fountain(a, x, y):
    """1686 Baroque Kohl's Fountain in the 2nd Courtyard with lion buttresses & twin bowls."""
    m, lod = a.m, a.lod
    z0 = terrain_z(x, y) + 1.30
    water = material("Fountain water", (.048, .082, .095), .22)
    a.round_stage(x, y, [(z0 - 1.2, 5.2), (z0 + .22, 4.95)], a.trim, sides=8)
    a.round_stage(x, y, [(z0 + .22, 4.45), (z0 + .46, 4.30)], a.wall, sides=8)
    a.round_stage(x, y, [(z0 + .46, 3.95), (z0 + 1.48, 4.18)], a.trim, sides=(12, 8, 8)[lod])
    a.round_stage(x, y, [(z0 + 1.32, 3.72), (z0 + 1.35, .10)], water, sides=(12, 8, 8)[lod])
    if lod == 0:
        for k in range(8):
            ang = math.tau * k / 8
            px, py = x + 4.02 * math.cos(ang), y + 4.02 * math.sin(ang)
            m.block(px, py, z0 + .42, .48, .48, 1.12, a.wall, top=(.34, .34))
        for k in range(4):
            ang = math.tau * k / 4 + math.pi / 4
            lx, ly = x + 1.35 * math.cos(ang), y + 1.35 * math.sin(ang)
            m.block(lx, ly, z0 + 1.25, .68, .68, 1.45, a.wall, top=(.42, .42))
    a.round_stage(x, y, [(z0 + 1.2, 1.25), (z0 + 2.6, .85), (z0 + 3.1, 1.65),
                         (z0 + 3.45, 1.78), (z0 + 3.62, .52), (z0 + 5.2, .16)],
                  a.trim, sides=(10, 6, 6)[lod])
    if lod < 2:
        a.round_stage(x, y, [(z0 + 3.46, 1.52), (z0 + 3.48, .10)], water, sides=8)


def _holy_cross_chapel(a, x, y, yaw):
    """1756-67 Chapel of the Holy Cross in the SE corner of the 2nd Courtyard."""
    m, lod = a.m, a.lod
    start = len(m.verts)
    z0 = terrain_z(x, y) + .25
    plaster = material("Holy Cross warm cream", (.405, .342, .238), .94)
    m.block(0, 0, z0 - 8.0, 13.5, 31.0, 11.4, a.wall)
    m.block(0, 0, z0 + 3.4, 13.5, 31.0, 14.8, plaster)
    m.block(0, 0, z0 + 17.5, 14.1, 31.6, .68, a.trim)
    a.hip_or_mansard_roof(0, 0, 14.2, 31.6, z0 + 18.2, z0 + 23.8, a.tile, style="hip")
    if lod < 2:
        fw = face(-6.75, 0, 0, -1, 0)
        # Granite portico entrance steps projecting into 2nd Courtyard
        for si in range(4):
            m.block(-7.4 - si * .48, 0, z0 - .8, 1.1, 7.6 - si * .4, 1.1 + (3 - si) * .28, a.trim)
        for u in (-4.4, -1.8, 1.8, 4.4):
            _open_box(m, fw, u - .38, u + .38, z0 + 3.2, z0 + 17.5, -0.02, .24, a.trim)
            _open_box(m, fw, u - .46, u + .46, z0 + 16.9, z0 + 17.5, -0.02, .32, a.trim)
        a.arched_opening(fw, 0, z0 + .6, 2.7, 5.4, trim=a.trim, pane=a.dark, depth=.24)
        a.recessed_window(fw, 0, z0 + 8.1, 2.2, 4.5, pediment_kind="tri", pane=a.glass, keystone=True)
        a.pediment_cap(fw, 0, z0 + 18.2, 9.6, 3.2, .48, a.trim, style="tri")
        if lod == 0:
            _open_box(m, fw, -2.4, 2.4, z0 + 18.5, z0 + 19.6, -0.02, .56, a.wall)
        for side in (-1, 1):
            fs = face(side * 6.75, 0, 0, side, 0)
            for u in (-11.0, -5.5, 0.0, 5.5, 11.0):
                a.recessed_window(fs, u, z0 + 5.6, 1.45, 4.4,
                                  pediment_kind="seg" if lod == 0 else "none", keystone=(lod == 0))
                a.recessed_window(fs, u, z0 + 12.1, 1.35, 2.35, mullions=False)
    # Octagonal patinated copper drum with arched lantern windows & onion cupola
    a.round_stage(0, 0, [(z0 + 23.0, 3.35), (z0 + 25.8, 3.15)], plaster, sides=(8, 6, 6)[lod])
    if lod == 0:
        for k in range(8):
            ang = math.tau * k / 8
            fx, fy = 3.18 * math.cos(ang), 3.18 * math.sin(ang)
            f_drum = face(fx, fy, 0, math.cos(ang), math.sin(ang))
            a.recessed_window(f_drum, 0, z0 + 23.6, .85, 1.5, mullions=False, sill=False, pane=a.dark)
    a.onion(0, 0, z0 + 25.8, z0 + 32.6, 2.85, roof=a.copper)
    a.cross(0, 0, z0 + 32.6, .95, mat=a.gold)
    rotated(m, start, x, y, yaw)


def _vladislav_hall(a, x, y, yaw):
    """Late-Gothic/Renaissance Vladislav Hall (stepped buttresses, 3-tier cross-mullion bays, triple fleches)."""
    m, lod = a.m, a.lod
    start = len(m.verts)
    length, width = 58.0, 17.4
    floor, eave, ridge = -6.0, 19.4, 31.4
    hall_plaster = material("Vladislav Hall warm ochre plaster", (.395, .308, .198), .95)
    m.block(0, 0, floor - 14.0, length, width, 4.4 - (floor - 14.0), a.wall)
    m.block(0, 0, 4.4, length, width, eave - 4.4, hall_plaster)
    # Crisp string course & carved cornice frieze
    m.block(0, 0, 4.3, length + .45, width + .45, .36, a.trim)
    m.block(0, 0, eave - .65, length + .68, width + .68, .65, a.trim)
    if lod == 0:
        m.block(0, 0, eave - 1.35, length + .28, width + .28, .70, a.wall)
    a.hip_or_mansard_roof(0, 0, length + .7, width + .7, eave, ridge, a.tile, style="hip", chimneys=0)

    # 5 tall Benedikt Ried Renaissance cross-mullion bays between 6 stepped sandstone buttresses
    bays = (-20.0, -10.0, 0.0, 10.0, 20.0)
    piers = (-25.0, -15.0, -5.0, 5.0, 15.0, 25.0)
    for side in (-1, 1):
        f = face(0, side * width / 2, 0, 0, side)
        for bx in bays:
            a.recessed_window(f, bx, 6.2, 3.10, 9.6, pediment_kind="none", mullions=True, pane=a.dark)
            if lod == 0:
                # 3-tier transoms + Renaissance cornice lintel over each monumental window
                for tz in (9.2, 12.6):
                    m.add([f(bx - 1.55, tz - .07, .118), f(bx + 1.55, tz - .07, .118),
                           f(bx + 1.55, tz + .07, .118), f(bx - 1.55, tz + .07, .118)],
                          [(0, 1, 2, 3)], a.trim)
                _open_box(m, f, bx - 1.95, bx + 1.95, 15.9, 16.35, -0.02, .24, a.trim)
        if lod < 2:
            for px in piers:
                by = side * (width / 2 + .65)
                # Two-stage stepped Gothic sandstone buttress with sloped weathering caps & pinnacle
                m.block(px, by, -14.0, 1.65, 1.95, 22.0, a.wall, top=(1.45, 1.65))
                m.block(px, side * (width / 2 + .45), 8.0, 1.35, 1.45, 10.6, a.trim, top=(1.05, 1.05))
                if lod == 0:
                    m.block(px, side * (width / 2 + .45), 18.6, 1.10, 1.10, 1.4, a.trim, top=(.25, .25))
    # Prominent triple Bohemian transverse saddle ridge gablets + tall patinated copper fleches
    for gx in (-16.0, 0.0, 16.0):
        m.block(gx, 0, eave + 6.4, 5.8, width * .74, 7.6, a.tile, top=(4.6, .35))
        m.block(gx, 0, eave + 6.4, 6.0, width * .76, .48, a.trim)
        if lod < 2:
            a.round_stage(gx, 0, [(ridge + 1.0, 1.18), (ridge + 3.4, 1.05)], a.copper, sides=8)
            a.round_stage(gx, 0, [(ridge + 3.4, 1.12), (ridge + 9.6, .10)], a.copper, sides=8)
            a.cross(gx, 0, ridge + 9.6, .90, mat=a.gold)
    if lod == 0:
        for lx in (-20.0, -10.0, 10.0, 20.0):
            for side in (-1, 1):
                m.block(lx, side * 6.4, eave + .6, 2.2, 2.3, 2.3, hall_plaster)
                m.block(lx, side * 6.4, eave + 2.9, 2.5, 2.6, 2.2, a.tile, top=(.15, 1.9))

    # Riders' Staircase & Old Royal Palace north-east arcaded courtyard portico (facing St George's Sq)
    a.arcade_gallery(2.0, width / 2 + 2.6, 36.0, 5.2, 180.0, -4.0, 11.5, 6, hall_plaster,
                       a.trim, back_mat=a.dark, second_tier=(lod == 0))
    a.hip_or_mansard_roof(2.0, width / 2 + 2.6, 36.4, 5.6, 11.5, 14.5, a.tile, style="hip")
    rotated(m, start, x, y, yaw)


def _all_saints_chapel(a, x, y):
    """All Saints' Chapel adjoining east of Vladislav Hall: buttressed polygonal apse & copper fleche."""
    m, lod = a.m, a.lod
    a.palace_wing(x, y, 22.0, 14.5, 0, -6.0, 17.5, 25.4, a.wall,
                  roof=a.tile, basement=14.0, plinth_h=4.0, floors=1,
                  bay_pitch=4.5, sides="NS", roof_style="gable", pediments="none",
                  pilasters=True, dormers=0, chimneys=0)
    a.apse(x + 11.0, y, 6.8, 7.2, 17.5, 25.0, bottom=-18.0, mat=a.wall)
    if lod < 2:
        for ang_deg in (-55, -18, 18, 55):
            r = math.radians(ang_deg)
            bx, by = x + 11.0 + 6.9 * math.cos(r), y + 7.3 * math.sin(r)
            m.block(bx, by, -16.0, 1.35, 1.35, 33.2, a.trim, top=(.78, .78))
            if lod == 0:
                fa = face(x + 11.0 + 6.7 * math.cos(r), y + 7.1 * math.sin(r), 0, math.cos(r), math.sin(r))
                a.lean_lancet(fa, 0, 5.5, 1.8, 8.2, lights=2, pane=a.dark)
    a.round_stage(x + 2.0, y, [(24.6, 1.55), (27.8, 1.35)], a.copper, sides=(8, 6, 4)[lod])
    a.round_stage(x + 2.0, y, [(27.8, 1.45), (34.8, .10)], a.copper, sides=(8, 6, 4)[lod])
    a.cross(x + 2.0, y, 34.8, .95, mat=a.gold)


def _defensive_tower(a, x, y, radius, floor, eave, apex, *, kind="round", yaw=0):
    """Mihulka, White Tower, Daliborka (round) or Black Tower (square Romanesque)."""
    m, lod = a.m, a.lod
    if kind == "square":
        start = len(m.verts)
        soot = material("Black Tower weathered dark sandstone", (.172, .154, .134), .95)
        w = radius * 2.0
        m.block(0, 0, floor - 14.0, w * 1.04, w * 1.04, 16.0, soot, top=(w, w))
        m.block(0, 0, floor + 2.0, w, w, eave - (floor + 2.0), soot)
        m.block(0, 0, eave - .60, w + .7, w + .7, .60, a.trim)
        for z in (floor + 5.5, floor + 12.5, eave - 3.0):
            if z < eave - 1.5:
                m.block(0, 0, z, w + .38, w + .38, .36, a.trim)
        if lod == 0:
            # Corbelled machicolation brackets under eaves
            for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                f = face(nx * w / 2, ny * w / 2, 0, nx, ny)
                for u in (-w * .34, -w * .11, w * .11, w * .34):
                    _open_box(m, f, u - .24, u + .24, eave - 1.45, eave - .55, -0.02, .42, a.trim)
        if lod < 2:
            for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                f = face(nx * w / 2, ny * w / 2, 0, nx, ny)
                for z in (eave - 9.2, eave - 4.5):
                    a.arched_opening(f, 0, z, 1.15, 2.2, trim=a.trim, pane=a.dark, depth=.16)
        m.block(0, 0, eave, w + .95, w + .95, apex - eave, a.slate, top=(w * .22, .22))
        if lod == 0:
            half_bot = (w + .95) / 2
            for nx, ny, top_r in ((1, 0, w * .11), (-1, 0, w * .11), (0, 1, .11), (0, -1, .11)):
                r = w * .34
                z_roof = eave + (apex - eave) * (half_bot - r) / (half_bot - top_r)
                m.block(nx * r, ny * r, z_roof - 1.1, 1.3, 1.3, 2.2, a.slate, top=(.2, .9))
        a.cross(0, 0, apex, .95)
        rotated(m, start, x, y, yaw)
        return

    sides = (16, 10, 8)[lod]
    a.round_stage(x, y, [(floor - 12.0, radius * 1.10), (floor + 2.0, radius * 1.02),
                         (eave - 3.4, radius * .96)], a.wall, sides=sides)
    for z_ring in (floor + 4.0, floor + 11.0):
        if z_ring < eave - 4.0:
            a.round_stage(x, y, [(z_ring, radius * 1.01), (z_ring + .32, radius * 1.01)],
                          a.trim, sides=sides)
    if kind == "mihulka":
        a.round_stage(x, y, [(eave - 3.4, radius * .96), (eave - 2.8, radius * 1.10),
                             (eave, radius * 1.10)], a.trim, sides=sides)
        a.round_stage(x, y, [(eave, radius * 1.12), (eave + .5, radius * 1.18),
                             (apex - 2.6, 1.15)], a.slate, sides=sides)
        a.round_stage(x, y, [(apex - 2.6, 1.05), (apex - 1.2, 1.05), (apex - .2, .12)],
                      a.copper, sides=8)
    else:
        a.round_stage(x, y, [(eave - 3.4, radius * .96), (eave - .45, radius * .99)],
                      a.wall, sides=sides)
        a.round_stage(x, y, [(eave - .45, radius * 1.06), (eave + .30, radius * 1.10),
                             (apex - .7, .14)], a.slate, sides=sides)
    a.cross(x, y, apex - .5, .85)
    if lod == 0:
        # Stone machicolation corbels around upper ring
        for k in range(10):
            ang = math.tau * k / 10
            cx, cy = x + radius * 1.01 * math.cos(ang), y + radius * 1.01 * math.sin(ang)
            m.block(cx, cy, eave - (3.8 if kind == "mihulka" else 1.1), .44, .44, .65, a.trim)
    if lod < 2:
        for k in range(6 if lod == 0 else 2):
            ang = math.tau * k / (6 if lod == 0 else 2)
            nx, ny = math.cos(ang), math.sin(ang)
            f = face(x + nx * radius * .98, y + ny * radius * .98, 0, nx, ny)
            a.arched_opening(f, 0, eave - 6.0, 1.05, 2.2, trim=a.trim, pane=a.dark, depth=.14)
            if kind == "mihulka":
                fg = face(x + nx * radius * 1.095, y + ny * radius * 1.095, 0, nx, ny)
                a.recessed_window(fg, 0, eave - 2.3, 1.35, 1.45, mullions=False, pane=a.dark)


def _golden_lane_cottage(a, x, y, w, d, z, eave, ridge, wall_mat, roof_mat):
    """Authentic Golden Lane cottage with half-timbered upper gable, casements & chimney."""
    m, lod = a.m, a.lod
    a.palace_wing(x, y, w, d, 0, z, eave, ridge, wall_mat, roof=roof_mat,
                  basement=6.0, plinth_h=1.1, floors=2, bay_pitch=3.1,
                  sides="NSEW", roof_style="gable", pediments="none",
                  pilasters=False, dormers=(1 if lod == 0 else 0), chimneys=(1 if lod == 0 else 0))
    if lod == 0:
        for side in (-1, 1):
            fg = face(x + side * (w / 2), y, 0, side, 0)
            _open_box(m, fg, -d * .38, d * .38, eave - .05, eave + .25, -0.02, .10, a.timber)
            _open_box(m, fg, -0.14, 0.14, eave, ridge - .4, -0.02, .10, a.timber)
            _open_box(m, fg, -d * .22, d * .22, eave + (ridge - eave) * .42,
                      eave + (ridge - eave) * .42 + .18, -0.02, .10, a.timber)


def _bellevue_pavilion(a, x, y, kerb):
    """Plecnik's Moravian Bastion / Bellevue colonnade pavilion in Na Valech garden."""
    m, lod = a.m, a.lod
    bz = terrain_z(x, y) + 4.1
    m.block(x, y, bz - 15.0, 14.8, 9.6, 15.0, a.wall)
    m.block(x, y, bz - .1, 15.4, 10.2, .45, a.trim)
    m.block(x, y, bz + .35, 14.4, 9.0, .18, kerb)
    if lod < 2:
        a.parapet(x, y, 14.8, 9.6, bz + .35, merlons=False)
        # 6 slender sandstone pergola columns + timber/copper beam roof
        cols = (-5.2, 0.0, 5.2)
        for cx in cols:
            for cy in (y - 2.6, y + 2.6):
                m.block(x + cx, cy, bz + .3, .62, .62, 4.4, a.trim, top=(.50, .50))
        m.block(x, y, bz + 4.7, 12.2, 6.4, .52, a.trim)
        m.block(x, y, bz + 5.22, 12.6, 6.8, .75, a.copper, top=(11.4, 5.6))


def _rajska_pavilion_and_fountain(a, kerb):
    """Plecnik's Rajska Garden colonnade terrace, Bowl Fountain & grand approach stairs."""
    m, lod = a.m, a.lod
    # Bowl Fountain (Zula monolithic bowl at (-170, -82))
    fx, fy = -170.0, -82.0
    fz = terrain_z(fx, fy) + 1.15
    water = material("Bowl fountain water", (.048, .082, .095), .22)
    a.round_stage(fx, fy, [(fz - .8, 3.8), (fz + .22, 3.5)], kerb, sides=10)
    a.round_stage(fx, fy, [(fz + .22, 1.15), (fz + 1.05, .85), (fz + 1.45, 2.35),
                           (fz + 1.72, 2.48), (fz + 1.80, 2.15)], a.trim, sides=(12, 8, 8)[lod])
    a.round_stage(fx, fy, [(fz + 1.73, 2.12), (fz + 1.76, .10)], water, sides=10)

    # West Rajska terrace colonnade pavilion (-154, -77)
    px, py = -154.0, -77.0
    pz = terrain_z(px, py) + 1.25
    if lod < 2:
        m.block(px, py, pz - 2.0, 12.0, 4.6, 2.2, kerb)
        for cx in (-4.8, -1.6, 1.6, 4.8):
            m.block(px + cx, py - 1.6, pz + .2, .52, .52, 3.8, a.trim, top=(.42, .42))
            m.block(px + cx, py + 1.6, pz + .2, .52, .52, 3.8, a.trim, top=(.42, .42))
        m.block(px, py, pz + 4.0, 11.4, 4.4, .44, a.trim)
        m.block(px, py, pz + 4.44, 11.8, 4.8, .65, a.copper, top=(10.6, 3.6))


def _bull_staircase(a, x, y, kerb):
    """Plecnik's open 4-pier Bull Staircase baldachin canopy & descending granite flight."""
    m, lod = a.m, a.lod
    bs_top = terrain_z(x, y) + .4
    # Raised terrace landing anchored deep below terrain
    m.block(x, y, bs_top - 4.0, 9.2, 6.8, 4.3, a.wall)
    m.block(x, y, bs_top + .3, 9.0, 6.6, .22, kerb)
    # 4 corner sandstone piers + bronze-toned bull-capital blocks
    for sx in (-3.4, 3.4):
        for sy in (-2.2, 2.2):
            m.block(x + sx, y + sy, bs_top + .3, .95, .95, 4.2, a.trim, top=(.82, .82))
            if lod == 0:
                m.block(x + sx, y + sy, bs_top + 4.1, 1.15, 1.15, .55, a.wall)
    m.block(x, y, bs_top + 4.65, 9.4, 7.0, .62, a.trim)
    m.block(x, y, bs_top + 5.27, 9.8, 7.4, 2.3, a.copper, top=(.55, .55))
    a.cross(x, y, bs_top + 7.57, .65, mat=a.gold)
    _stair_flight(a, x, y - 2.6, bs_top + .4, x - 2.0, y - 14.0, terrain_z(x - 2.0, y - 14.0) + 1.2, 5.4, 14)


def _garden_trees(a, pts, cypress, linden):
    """Pure colour-only geometric garden cypresses & linden trees (0 textures, rooted in bed)."""
    m, lod = a.m, a.lod
    if lod >= 2:
        return
    sides = 8 if lod == 0 else 5
    for idx, (tx, ty, kind) in enumerate(pts):
        tz = terrain_z(tx, ty) + 1.05
        # Trunk anchored -1.2 m into garden bed and extending into crown
        m.block(tx, ty, tz - 1.2, .38, .38, 3.6, a.timber, top=(.26, .26))
        if kind == "cypress":
            h = 6.4 + (idx % 3) * 1.1
            a.round_stage(tx, ty, [
                (tz + 1.0, .95), (tz + h * .45, 1.12), (tz + h * .78, .68), (tz + h, .12)
            ], cypress, sides=sides)
        else:
            r = 2.05 + (idx % 3) * .35
            a.round_stage(tx, ty, [
                (tz + 1.8, r * .65), (tz + 2.8, r), (tz + 4.2, r * .88), (tz + 5.1, .28)
            ], linden, sides=sides)


def _crag_outcrops(m, lod, points, crag_dark, crag_mid):
    """Continuous jagged Prague slate/limestone cliff ledges anchored below the south bastions."""
    if lod >= 2:
        return
    step_len = 8.5 if lod == 0 else 16.0
    for seg_i, ((x0, y0, z0), (x1, y1, z1)) in enumerate(zip(points, points[1:])):
        dx, dy = x1 - x0, y1 - y0
        seg = math.hypot(dx, dy)
        if seg < 6.0:
            continue
        nx, ny = -dy / seg, dx / seg
        if ny > 0:
            nx, ny = -nx, -ny
        steps = max(2, int(seg / step_len))
        ang_base = math.degrees(math.atan2(dy, dx))
        for k in range(steps):
            t = (k + .5) / steps
            off = 1.4 + ((k + seg_i) % 3) * .55
            cx, cy = x0 + dx * t + nx * off, y0 + dy * t + ny * off
            cz_top = terrain_z(cx, cy) + .85 + ((k * 2 + seg_i) % 3) * .45
            cz_bot = terrain_z(cx + nx * 4.5, cy + ny * 4.5) - 7.0
            w = step_len * 1.45 + ((k + seg_i) % 2) * 2.2
            d = 4.2 + ((k + 1) % 3) * 1.2
            yaw = ang_base + (((k * 7 + seg_i) % 5) - 2) * 4.5
            start = len(m.verts)
            m.block(0, 0, cz_bot, w, d, max(4.5, cz_top - cz_bot),
                    crag_dark if (k + seg_i) % 2 == 0 else crag_mid, top=(w * .52, d * .32))
            if lod == 0:
                m.block(1.2, -1.3, cz_bot, w * .65, d * .58, max(3.5, cz_top - cz_bot - .65),
                        crag_mid if (k + seg_i) % 2 == 0 else crag_dark, top=(w * .36, d * .26))
            rotated(m, start, cx, cy, yaw)


def build(m, lod):
    a = PragueMasonry(m, lod, base=-35, stone=(.265, .228, .178),
                      trim=(.365, .312, .236), roof=(.062, .070, .066))
    tile = material("Weathered Prague clay tiles", (.205, .068, .032), .94)
    tile_aged = material("Aged Prague clay tiles", (.175, .058, .028), .95)
    # Calibrated 1944 linear RGBs (all <= 0.43 linear to avoid noon sun chalk glare)
    plaster = [material("Palace limewash " + name, color, .95) for name, color in (
        ("cream", (.405, .338, .235)),
        ("warm buff", (.428, .372, .282)),
        ("ochre", (.392, .288, .172)),
        ("rose", (.372, .205, .142)),
        ("sage", (.328, .358, .278)),
        ("terracotta", (.365, .175, .112)),
        ("amber", (.415, .302, .155)),
        ("sky sage", (.275, .322, .338)),
        ("umber", (.285, .225, .165)),
    )]

    # Note: prague-st-vitus occupies x=[-143.3,-14.1], y=[-6.2,57.3] (GRADE z=+0.93)
    #       prague-st-george occupies x=[46.0,97.6], y=[2.7,31.9] (GRADE z=-0.22)

    # 1. Patterned granite courtyard paving (1st, 2nd, 3rd Courtyards, St George's Sq, Cloister)
    granite = material("Courtyard granite cobble", (.215, .202, .182), .94)
    kerb = material("Courtyard flagstone kerb", (.315, .295, .265), .92)
    seam = material("Courtyard drainage granite", (.142, .135, .122), .95)
    _courtyard_paving(m, lod, -278, -245, -58, -6, 8, 10, 1.25, granite, kerb, seam,
                      walk_w=1.6, cross_y=(-31, 4.8))
    _courtyard_paving(m, lod, -238, -184, -57, 55, 10, 16, 1.35, granite, kerb, seam,
                      walk_w=2.0, cross_x=(-212, 4.4), cross_y=(-22, 4.4))
    _radial_plaza(m, lod, -212, -22, 1.35, (4.8, 7.6, 10.6, 13.8), (kerb, seam, kerb))
    # 3rd Courtyard West & South + St George's Square (strictly clearing St Vitus & St George)
    _courtyard_paving(m, lod, -163, -144.2, -7.2, 48, 3, 8, 1.05, granite, kerb, seam, walk_w=1.4)
    _courtyard_paving(m, lod, -144.5, -14.5, -42, -7.2, 12, 6, .95, granite, kerb, seam,
                      walk_w=1.8, cross_x=(-114, 4.2), cross_y=(-21, 4.2))
    _radial_plaza(m, lod, -114, -21, .95, (2.8, 5.6, 8.2, 11.0), (kerb, seam, kerb))
    _courtyard_paving(m, lod, -13.5, 45.2, -2.5, 32.0, 8, 6, .85, granite, kerb, seam,
                      walk_w=1.6, cross_y=(16, 4.0))
    # St George's Cloister & East Palace inner courtyards
    _courtyard_paving(m, lod, 52, 89, 37, 62, 4, 3, .75, granite, kerb, seam, walk_w=2.4)
    _courtyard_paving(m, lod, 71, 101, -22, -8, 2, 1, .55, granite, kerb, seam, walk_w=1.5)
    _courtyard_paving(m, lod, 111, 143, -15, 3, 2, 1, .55, granite, kerb, seam, walk_w=1.5)
    _courtyard_paving(m, lod, 168, 190, -2, 12, 2, 1, .55, granite, kerb, seam, walk_w=1.4)
    _courtyard_paving(m, lod, 214, 234, 0, 12, 1, 1, .55, granite, kerb, seam, walk_w=1.3)

    # 2. First Courtyard (Pacassi U-wings, wrought-iron Titans fence, Matyas Gate)
    _cour_dhonneur_fence(a)
    a.palace_wing(-265, 2, 34, 15, -4, 0, 15.5, 22.8, plaster[0],
                  roof=tile, plinth_h=3.6, floors=4, bay_pitch=4.2, sides="SWN", roof_style="mansard",
                  dormers=3, chimneys=2, rustication=True, frieze=True, attic_windows=True)
    a.palace_wing(-259, -65, 34, 16, -8, -1, 15.5, 22.8, plaster[0],
                  roof=tile, plinth_h=4.0, floors=4, bay_pitch=4.2, sides="NWS", roof_style="mansard",
                  dormers=3, chimneys=2, rustication=True, frieze=True, attic_windows=True)
    a.palace_wing(-244, -28, 62, 15, 87, -1, 16.2, 24.0, plaster[0],
                  roof=tile, plinth_h=4.0, floors=4, bay_pitch=4.3, sides="NS", roof_style="mansard",
                  dormers=5, chimneys=2, rustication=True, frieze=True, attic_windows=True)
    _matyas_gate(a, -244, -31, -3)

    # 3. Second Courtyard (4-wing quadrangle, Spanish Hall, Kohl's Fountain, Holy Cross Chapel)
    a.palace_wing(-246, 38, 68, 16, 88, 0, 16.5, 24.2, plaster[1],
                  roof=tile, plinth_h=3.8, floors=4, bay_pitch=4.2, sides="NS", roof_style="mansard",
                  dormers=5, chimneys=2, rustication=True, frieze=True, attic_windows=True)
    a.palace_wing(-215, 68, 66, 22, 2, 0, 18.4, 26.2, plaster[1],
                  roof=tile, plinth_h=4.2, floors=4, bay_pitch=4.0, sides="SN", roof_style="mansard",
                  dormers=6, chimneys=3, rustication=True, frieze=True, attic_windows=True, risalit=True)
    a.palace_wing(-164, 65, 42, 19, -4, 0, 16.5, 24.2, plaster[1],
                  roof=tile, plinth_h=3.8, floors=4, bay_pitch=4.2, sides="SN", roof_style="mansard",
                  dormers=3, chimneys=2, rustication=True, frieze=True, attic_windows=True)
    a.palace_wing(-214, -67, 64, 19, -8, -1, 16.8, 24.6, plaster[0],
                  roof=tile, plinth_h=4.2, floors=4, bay_pitch=4.1, sides="NS", roof_style="mansard",
                  dormers=5, chimneys=2, rustication=True, frieze=True, attic_windows=True, risalit=True)
    a.palace_wing(-181, 14, 72, 15, 88, 0, 16.5, 24.0, plaster[1],
                  roof=tile_aged, plinth_h=3.8, floors=4, bay_pitch=4.3, sides="NS", roof_style="hip",
                  dormers=4, chimneys=2, rustication=True, frieze=True, attic_windows=True)
    a.palace_wing(-181, -46, 36, 15, 88, -1, 16.5, 23.6, plaster[0],
                  roof=tile, plinth_h=4.0, floors=4, bay_pitch=4.2, sides="NSE", roof_style="hip",
                  dormers=2, chimneys=1, rustication=True, frieze=True, attic_windows=True)
    _kohls_fountain(a, -212, -22)
    _holy_cross_chapel(a, -190, -32, 2)

    # 4. Third Courtyard, Obelisk, Bull Staircase, Old Royal Palace & Vladislav Hall
    a.palace_wing(-158, -17, 30, 15, 85, 0, 15.5, 22.4, plaster[1],
                  roof=tile, plinth_h=3.6, floors=4, bay_pitch=4.2, sides="NS", roof_style="hip",
                  pediments="none", chimneys=1, rustication=True, frieze=True)
    a.palace_wing(-135, -16, 20, 15, -2, 0, 15.5, 22.0, plaster[2],
                  roof=tile_aged, plinth_h=3.6, floors=4, bay_pitch=4.2, sides="NSE", roof_style="hip", pediments="none")
    a.palace_wing(-152, -49, 64, 21, -10, -1, 16.6, 24.6, plaster[0],
                  roof=tile, plinth_h=4.2, floors=4, bay_pitch=4.1, sides="NS", roof_style="hip",
                  dormers=5, chimneys=2, rustication=True, frieze=True, attic_windows=True, risalit=True)
    a.palace_wing(-105, -39, 36, 16, -4, -1, 15.5, 22.6, plaster[0],
                  roof=tile, plinth_h=3.8, floors=4, bay_pitch=4.1, sides="N", roof_style="hip",
                  pediments="alt", chimneys=1, rustication=True, frieze=True)
    a.palace_wing(-99, -62, 44, 17, -12, -2, 16.8, 24.2, plaster[1],
                  roof=tile, plinth_h=4.6, floors=4, bay_pitch=4.1, sides="SEW", roof_style="hip",
                  dormers=3, chimneys=2, rustication=True, frieze=True, attic_windows=True)
    a.palace_wing(-66, -48, 32, 18, -6, -2, 17.0, 24.0, plaster[0],
                  roof=tile, plinth_h=4.6, floors=4, bay_pitch=4.1, sides="SN", roof_style="hip",
                  dormers=2, chimneys=1, rustication=True, frieze=True, attic_windows=True)
    a.palace_wing(-54, -27, 34, 14, 80, -2, 15.5, 22.6, plaster[2],
                  roof=tile_aged, plinth_h=4.0, floors=4, bay_pitch=4.2, sides="NS", roof_style="hip",
                  pediments="none", rustication=True)

    # Plecnik's Monolith Obelisk in 3rd Courtyard
    oz = terrain_z(-114, -21) + .75
    m.block(-114, -21, oz - 2.0, 4.2, 4.2, 2.7, a.trim)
    m.block(-114, -21, oz + .7, 2.6, 2.6, .65, a.trim)
    m.block(-114, -21, oz + 1.35, 1.12, 1.12, 15.4, granite, top=(.60, .60))
    m.block(-114, -21, oz + 16.75, .60, .60, .92, a.gold, top=(.04, .04))

    _bull_staircase(a, -65, -51, kerb)

    # Old Royal Palace: Vladislav Hall, Theresian arcaded wing, All Saints' Chapel, Ludwig Wing
    _vladislav_hall(a, -6, -33, 3)
    a.arcade_gallery(-10, -50, 44.0, 9.0, 2.0, -8.0, 4.2, 9, plaster[2], a.trim,
                       back_mat=a.dark, second_tier=False)
    a.hip_or_mansard_roof(-10, -50, 44.4, 9.4, 4.2, 7.2, tile, style="hip")
    _all_saints_chapel(a, 22, -12)
    a.palace_wing(34, -39, 24, 16, 88, -10, 15.4, 23.2, plaster[2],
                  roof=tile, basement=18, plinth_h=10.2, floors=4, bay_pitch=4.0, sides="SEW",
                  roof_style="hip", dormers=2, chimneys=1, rustication=True, frieze=True, attic_windows=True)

    # North Canonry / Chapter ranges (y >= 59, clearing St Vitus y <= 57.3) & Mihulka
    for args in (
        (-124, 71, 44, 16, -2, -1, 14.0, 21.0, 2, "NSW"),
        (-72, 68, 22, 14, -3, -3, 13.0, 19.0, 2, "NS"),
        (-37, 67, 42, 13, -1, -2, 14.8, 21.0, 1, "NS"),
        (-2, 68, 28, 16, -2, -2, 13.2, 20.0, 0, "NS"),
        (28, 61, 32, 13, -3, -2, 15.5, 22.5, 0, "NSE"),
    ):
        a.palace_wing(*args[:8], plaster[args[8]], roof=tile_aged, bay_pitch=4.2,
                      sides=args[9], roof_style="hip", pediments="none", chimneys=1, frieze=True)
    _defensive_tower(a, -73, 84, 8.8, -10, 20.5, 31.8, kind="mihulka")

    # 5. St George's Convent (4-wing cloister quadrangle, clearing St George y <= 31.9)
    a.palace_wing(49, 55, 42, 11, 91, -4, 12.0, 17.4, plaster[3],
                  roof=tile, bay_pitch=4.3, sides="NS", roof_style="hip", pediments="none", frieze=True)
    a.palace_wing(72, 69, 44, 13, 0, -5, 12.0, 18.0, plaster[2],
                  roof=tile, bay_pitch=4.3, sides="NS", roof_style="hip", pediments="none", chimneys=1, frieze=True)
    a.palace_wing(95, 54.5, 40, 11, 91, -6, 11.5, 17.4, plaster[1],
                  roof=tile_aged, bay_pitch=4.3, sides="NS", roof_style="hip", pediments="none", frieze=True)
    a.palace_wing(72, 36.8, 36, 8, 0, -4, 11.0, 16.4, plaster[0],
                  roof=tile, bay_pitch=4.2, sides="NS", roof_style="hip", pediments="none")

    # 6. Rosenberg Palace (3 open courtyards), Burgrave's House & Lobkowicz Palace (2 courtyards)
    for args in (
        (76, -29, 54, 12, 6, -12, 11.0, 18.5, 0, "SW", "alt", 3, 2, True, 11.2, 3),
        (130, -21, 56, 12, 8, -14, 10.5, 18.0, 0, "S", "alt", 3, 2, True, 10.8, 3),
        (180, -12, 50, 12, 9, -15, 10.0, 17.5, 0, "SE", "alt", 3, 2, True, 8.8, 4),
        (86, -4.6, 42, 10.4, 7, -10, 11.5, 18.0, 1, "N", "none", 0, 1, False, 6.0, 3),
        (130, 5, 48, 11, 8, -12, 11.0, 17.5, 1, "N", "none", 0, 1, False, 6.0, 3),
        (178, 15, 48, 11, 8, -14, 10.5, 17.0, 1, "N", "none", 0, 1, False, 6.0, 3),
        (53, -17, 28, 11, 96, -10, 11.5, 18.0, 0, "NS", "none", 0, 1, False, 6.0, 3),
        (106, -11, 28, 11, 96, -12, 11.0, 17.5, 1, "NS", "none", 0, 1, False, 6.0, 3),
        (156, -2, 28, 11, 96, -13, 10.5, 17.0, 1, "NS", "none", 0, 1, False, 6.0, 3),
        (200, 4, 34, 12, 94, -14, 10.0, 17.0, 1, "NSE", "none", 1, 1, False, 6.0, 3),
        (118, 65, 48, 13, 2, -6, 10.5, 17.2, 0, "NSEW", "none", 2, 1, False, 4.0, 3),
        (132, 43, 40, 14, 92, -6, 12.5, 19.2, 3, "NSEW", "none", 2, 1, True, 4.5, 4),
        (112, 34, 24, 12, 0, -5, 11.0, 17.0, 0, "SW", "none", 0, 0, False, 4.0, 3),
        (235, -6, 56, 12, 4, -16, 10.0, 17.5, 0, "SEW", "alt", 3, 2, True, 7.2, 4),
        (234, 14, 52, 12, -2, -16, 9.8, 17.2, 3, "N", "none", 0, 1, False, 6.0, 3),
        (210, 4, 26, 11, 90, -15, 9.8, 17.0, 0, "NS", "none", 0, 0, False, 6.0, 3),
        (238, 4, 22, 10, 90, -16, 9.5, 16.5, 1, "NS", "none", 0, 0, False, 6.0, 3),
        (264, 5, 28, 14, 85, -18, 9.2, 16.8, 2, "NSEW", "alt", 2, 1, True, 7.2, 4),
    ):
        a.palace_wing(*args[:8], plaster[args[8]], roof=tile, basement=16, bay_pitch=4.2,
                      plinth_h=args[14], floors=args[15],
                      sides=args[9], roof_style="hip", pediments=args[10],
                      dormers=args[11], chimneys=args[12], rustication=args[13],
                      frieze=True, attic_windows=args[13])
    # Renaissance/Baroque 2-tier arcaded courtyard galleries on Rosenberg & Lobkowicz inner faces
    for gx, gy, gl, gyaw, gz0, gz1, gmat in (
        (86, -8.5, 36, 7, -10.0, 11.2, plaster[1]),
        (130, 0.5, 40, 8, -12.0, 10.7, plaster[1]),
        (178, 10.5, 40, 8, -14.0, 10.2, plaster[1]),
        (234, 9.5, 42, -2, -16.0, 9.5, plaster[3]),
    ):
        a.arcade_gallery(gx, gy, gl, 3.2, gyaw, gz0, gz1, 7, gmat, a.trim,
                           back_mat=a.dark, second_tier=(lod == 0))

    # 7. Golden Lane (Zlatá ulička) cottages, eastern ward cottages & towers
    for args in (
        (161, 56, 18, 12, 0, -9, 4.0, 11.0, 5),
        (179, 38, 13, 11, 90, -10, 2.5, 8.5, 6),
        (198, 51, 30, 16, 85, -10, 4.0, 13.0, 0),
        (224, 56, 28, 11, -2, -12, 3.0, 10.0, 7),
        (250, 56, 28, 12, -1, -13, 2.5, 10.0, 8),
    ):
        a.palace_wing(*args[:8], plaster[args[8]], roof=tile, basement=12, floors=2,
                      bay_pitch=4.0, sides="NSEW", roof_style="hip", pediments="none",
                      pilasters=False, dormers=1, chimneys=1)
    golden_hues = (5, 6, 7, 1, 8, 3, 6, 4, 5, 7, 2)
    for j, (cx, cy) in enumerate(((154, 66), (164, 67), (173, 67), (184, 68), (195, 68),
                                  (204, 68), (213, 69), (225, 68), (234, 68), (244, 68), (254, 66))):
        cz = terrain_z(cx, cy) - 1.2
        _golden_lane_cottage(a, cx, cy, 9.2, 6.8, cz,
                              cz + 4.4 + (.6 if j % 3 else 0),
                              cz + 8.4 + (j % 3) * .35,
                              plaster[golden_hues[j]], tile if j % 2 == 0 else tile_aged)

    _defensive_tower(a, 149, 73, 5.2, -8, 12.2, 19.6, kind="round")
    _defensive_tower(a, 266, 34, 5.5, -16, 10.8, 22.8, kind="square", yaw=82)
    _defensive_tower(a, 274, 79, 5.5, -22, 0.8, 11.2, kind="round")

    # 8. Deer Moat Curtain Walls (North battlements + West flank)
    north_wall = [(x, 73.0 + (x - 58) * .02, terrain_z(x, 73) + 4.4)
                  for x in (58, 97, 138, 165, 211, 249, 274)]
    _retaining_wall(a, north_wall, 1.80, parapet_h=1.20, buttresses=True, bottom_pad=10.0)
    west_north_wall = [(-255, 73, terrain_z(-255, 73) + 4.6), (-220, 82, terrain_z(-220, 82) + 4.6),
                       (-160, 82, terrain_z(-160, 82) + 4.6), (-105, 84, terrain_z(-105, 84) + 4.6),
                       (-78, 84, terrain_z(-78, 84) + 4.6)]
    _retaining_wall(a, west_north_wall, 1.70, parapet_h=1.0, buttresses=True, bottom_pad=10.0)

    # 9. South Gardens, Terrace Pavilions, Boxwood Parterres, Trees & Rugged Slate Crags
    lawn = material("South Garden terraced lawn", (.095, .158, .058), .96)
    gravel = material("South Garden limestone gravel", (.335, .290, .218), .95)
    hedge = material("Clipped garden boxwood hedge", (.052, .098, .036), .96)
    cypress = material("Garden cypress foliage", (.042, .082, .032), .96)
    linden = material("Garden linden canopy", (.076, .135, .046), .96)
    crag_dark = material("Prague Ordovician slate crag", (.074, .068, .058), .97)
    crag_mid = material("Prague limestone rock outcrop", (.108, .098, .084), .96)

    upper_south_w = [
        (-267, -64, terrain_z(-267, -64) + 3.4), (-237, -70, terrain_z(-237, -70) + 3.4),
        (-198, -76, terrain_z(-198, -76) + 3.4), (-147, -86, terrain_z(-147, -86) + 3.6),
        (-129, -89, terrain_z(-129, -89) + 3.6), (-89, -73, terrain_z(-89, -73) + 3.7),
        (-69, -62, terrain_z(-69, -62) + 3.9),
    ]
    upper_south_e = [
        (-61, -59, terrain_z(-61, -59) + 4.0), (-34, -52, terrain_z(-34, -52) + 4.2),
        (-14, -57, terrain_z(-14, -57) + 4.2), (30, -48, terrain_z(30, -48) + 4.6),
        (58, -43, terrain_z(58, -43) + 4.6), (92, -33, terrain_z(92, -33) + 4.6),
        (120, -29, terrain_z(120, -29) + 4.4), (152, -23, terrain_z(152, -23) + 4.4),
        (196, -15, terrain_z(196, -15) + 4.4), (242, -8, terrain_z(242, -8) + 4.4),
        (267, 0, terrain_z(267, 0) + 4.2), (277, 13, terrain_z(277, 13) + 4.2),
    ]
    upper_south = [*upper_south_w, *upper_south_e]
    lower_south = [
        (-198, -76, terrain_z(-198, -76) + 2.9),
        (-196, -84, terrain_z(-196, -84) + 2.8), (-164, -91, terrain_z(-164, -91) + 2.8),
        (-136, -98, terrain_z(-136, -98) + 3.0), (-102, -92, terrain_z(-102, -92) + 3.0),
        (-72, -84, terrain_z(-72, -84) + 3.0), (-43, -76, terrain_z(-43, -76) + 3.0),
        (-13, -70, terrain_z(-13, -70) + 3.0), (15, -66, terrain_z(15, -66) + 3.0),
        (47, -61, terrain_z(47, -61) + 3.0), (82, -55, terrain_z(82, -55) + 3.0),
        (114, -46, terrain_z(114, -46) + 3.0), (143, -38, terrain_z(143, -38) + 3.0),
        (152, -23, terrain_z(152, -23) + 3.4),
    ]

    def _interp_y(pts, qx):
        for (ax, ay, _), (bx, by, _) in zip(pts, pts[1:]):
            if ax <= qx <= bx and bx > ax:
                return ay + (by - ay) * (qx - ax) / (bx - ax)
        return pts[0][1] if qx < pts[0][0] else pts[-1][1]

    # Southwest Rajska / Hartig upper garden terrace filling the entire corner behind upper_south_w
    rt_xs = [-196 + i * (74.0 / 6) for i in range(7)]
    rt_verts, rt_faces = [], []
    for gx in rt_xs:
        yb = _interp_y(upper_south_w, gx) - .2
        yt = -50.0
        for j in range(4):
            gy = yb + (yt - yb) * j / 3
            rt_verts.append((gx, gy, terrain_z(gx, gy) + 1.45))
    for i in range(len(rt_xs) - 1):
        for j in range(3):
            a_i = i * 4 + j
            rt_faces.append((a_i, a_i + 4, a_i + 5, a_i + 1))
    rt_ring = ([j for j in range(4)]
               + [i * 4 + 3 for i in range(1, len(rt_xs))]
               + [(len(rt_xs) - 1) * 4 + j for j in range(2, -1, -1)]
               + [i * 4 for i in range(len(rt_xs) - 2, 0, -1)])
    rt_sk = len(rt_verts)
    for idx in rt_ring:
        vx, vy, vz = rt_verts[idx]
        rt_verts.append((vx, vy, vz - 3.5))
    rn = len(rt_ring)
    for k in range(rn):
        nk = (k + 1) % rn
        rt_faces.append((rt_ring[k], rt_sk + k, rt_sk + nk, rt_ring[nk]))
    m.add(rt_verts, rt_faces, gravel)

    # Raised gravel garden bed (+1.10 m above DEM) to prevent any DEM triangle poke-through
    g_xs = [-195 + i * (335.0 / 20) for i in range(21)]
    g_verts, g_faces = [], []
    ny_g = 5
    for gx in g_xs:
        yb = _interp_y(lower_south, gx) + .35
        yt = _interp_y(upper_south, gx) + .75
        for j in range(ny_g + 1):
            gy = yb + (yt - yb) * j / ny_g
            g_verts.append((gx, gy, terrain_z(gx, gy) + 1.10))
    stride_g = ny_g + 1
    for i in range(len(g_xs) - 1):
        for j in range(ny_g):
            a_idx = i * stride_g + j
            g_faces.append((a_idx, a_idx + stride_g, a_idx + stride_g + 1, a_idx + 1))
    # Add skirt around gravel bed so it anchors cleanly into slope
    g_ring = ([j for j in range(stride_g)]
              + [i * stride_g + ny_g for i in range(1, len(g_xs))]
              + [(len(g_xs) - 1) * stride_g + j for j in range(ny_g - 1, -1, -1)]
              + [i * stride_g for i in range(len(g_xs) - 2, 0, -1)])
    g_sk_start = len(g_verts)
    for idx in g_ring:
        vx, vy, vz = g_verts[idx]
        g_verts.append((vx, vy, vz - 3.2))
    gn = len(g_ring)
    for k in range(gn):
        nk = (k + 1) % gn
        g_faces.append((g_ring[k], g_sk_start + k, g_sk_start + nk, g_ring[nk]))
    m.add(g_verts, g_faces, gravel)

    # Sculpted geometric boxwood parterre lawn beds (+1.36 m above DEM) with cross-walks
    tree_pts = []
    for lx0, lx1 in ((-188, -142), (-128, -76), (-62, -16), (-2, 46), (56, 114)):
        nx_p, ny_p = 5, 3
        p_verts, p_faces = [], []
        for ii in range(nx_p + 1):
            px = lx0 + (lx1 - lx0) * ii / nx_p
            yb = _interp_y(lower_south, px) + 2.4
            yt = max(yb + 2.2, _interp_y(upper_south, px) - 1.6)
            for jj in range(ny_p + 1):
                py = yb + (yt - yb) * jj / ny_p
                p_verts.append((px, py, terrain_z(px, py) + 1.36))
        sp = ny_p + 1
        for ii in range(nx_p):
            for jj in range(ny_p):
                a_i = ii * sp + jj
                p_faces.append((a_i, a_i + sp, a_i + sp + 1, a_i + 1))
        m.add(p_verts, p_faces, lawn)
        if lod < 2:
            # Perimeter boxwood borders + axial gravel/stone cross-walk
            mx = (lx0 + lx1) / 2
            myb = _interp_y(lower_south, mx) + 2.4
            myt = max(myb + 2.2, _interp_y(upper_south, mx) - 1.6)
            my = (myb + myt) / 2
            _ground_quad_patch(m, mx - .85, mx + .85, myb, myt, 1, 2, 1.40, kerb, skirt=.25)
            _ground_quad_patch(m, lx0, lx1, my - .80, my + .80, 3, 1, 1.40, kerb, skirt=.25)
            for frac in (.10, .90):
                pts = []
                for hx in (lx0 + 1.0, mx, lx1 - 1.0):
                    yb = _interp_y(lower_south, hx) + 2.4
                    yt = max(yb + 2.2, _interp_y(upper_south, hx) - 1.6)
                    hy = yb + (yt - yb) * frac
                    pts.append((hx, hy, terrain_z(hx, hy) + 1.66))
                for p0, p1 in zip(pts, pts[1:]):
                    m.beam(p0, p1, .72, hedge, depth=.82)
            if lod == 0:
                # Clipped boxwood corner quadrants & alternating cypress/linden garden trees
                for tx, kind in ((lx0 + 4.5, "cypress"), (lx1 - 4.5, "linden")):
                    yb = _interp_y(lower_south, tx) + 2.4
                    yt = max(yb + 2.2, _interp_y(upper_south, tx) - 1.6)
                    tree_pts.append((tx, (yb + yt) / 2, kind))
                m.block(mx, my, terrain_z(mx, my) + 1.25, 2.2, 2.2, .65, hedge, top=(1.6, 1.6))

    _garden_trees(a, tree_pts, cypress, linden)
    _rajska_pavilion_and_fountain(a, kerb)
    _retaining_wall(a, upper_south_w, 2.0, parapet_h=(1.05 if lod < 2 else 0),
                    buttresses=True, balustrade=True, bottom_pad=10.0)
    _retaining_wall(a, upper_south_e, 2.0, parapet_h=(1.05 if lod < 2 else 0),
                    buttresses=True, balustrade=True, bottom_pad=10.0)
    _bellevue_pavilion(a, 28, -54, kerb)

    _retaining_wall(a, lower_south, 1.8, parapet_h=(.95 if lod < 2 else 0),
                    buttresses=True, balustrade=False, bottom_pad=9.5)
    _crag_outcrops(m, lod, [*lower_south, *upper_south_e[7:]], crag_dark, crag_mid)

    if lod < 2:
        _stair_flight(a, -182, -70, terrain_z(-182, -70) + 2.8,
                      -182, -84, terrain_z(-182, -84) + 1.1, 5.2, 12)
        _stair_flight(a, 271, 22, terrain_z(271, 22) + 1.2,
                      286, -2, terrain_z(280, -2) + .4, 4.8, 12)


if __name__ == "__main__":
    export("prague-castle", SIZE, build, grade=GRADE)
