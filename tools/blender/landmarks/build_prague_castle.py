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


def _ground_quad_patch(m, x0, x1, y0, y1, nx, ny, dz, mat, *, skirt=2.2):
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
        # Perimeter ring dropped below terrain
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


def _retaining_wall(a, points, width, *, parapet_h=1.0, buttresses=False,
                    balustrade=False, bottom_pad=8.0, wall_mat=None):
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
        # Coping band
        m.beam((x0, y0, z0 + .12), (x1, y1, z1 + .12), width + .34, a.trim, depth=.28)
        if parapet_h > 0:
            if balustrade and lod == 0:
                m.beam((x0, y0, z0 + parapet_h), (x1, y1, z1 + parapet_h),
                       width * .56, a.trim, depth=.22)
                posts = max(2, int(seg_len / 4.2))
                for pi in range(posts + 1):
                    t = pi / posts
                    px, py, pz = x0 + dx * t, y0 + dy * t, z0 + (z1 - z0) * t
                    m.block(px, py, pz + .15, .44, .44, parapet_h - .15, a.trim)
            else:
                m.beam((x0, y0, z0 + parapet_h * .55), (x1, y1, z1 + parapet_h * .55),
                       width * .52, a.trim, depth=parapet_h * .85)
        if buttresses and lod < 2 and seg_len > 7.5:
            count = max(1, int(seg_len / (8.5 if lod == 0 else 15.0)))
            ux, uy = -dy / seg_len, dx / seg_len  # outward south normal if left-to-right
            if uy > 0:
                ux, uy = -ux, -uy
            for k in range(count):
                t = (k + .5) / count
                bx, by, bz = x0 + dx * t, y0 + dy * t, z0 + (z1 - z0) * t
                bbot = terrain_z(bx + ux * 1.6, by + uy * 1.6) - 4.0
                m.block(bx + ux * (width * .5 + .45), by + uy * (width * .5 + .45),
                        bbot, 1.15, 1.15, bz - bbot - .2, wmat, top=(.72, .72))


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
        sz_bot = min(z0, z1) - 3.5
        ang = math.degrees(math.atan2(dy, dx))
        start = len(m.verts)
        m.block(0, 0, sz_bot, ln / n + .08, width, sz_top - sz_bot + .22, a.trim)
        rotated(m, start, mx, my, ang)
    for side in (-1, 1):
        ox, oy = nx * side * (width / 2 + .4), ny * side * (width / 2 + .4)
        m.beam((x0 + ox, y0 + oy, z0 + .85), (x1 + ox, y1 + oy, z1 + .85), .75, a.wall, depth=1.35)


def _matyas_gate(a, x, y, yaw):
    """1614 Mannerist/Early Baroque Matyas Gate triumphal archway on both E & W faces."""
    m, lod = a.m, a.lod
    start = len(m.verts)
    gate_stone = material("Matyas Gate warm sandstone", (.385, .325, .240), .90)
    for side in (-1, 1):
        f = face(side * 7.6, 0, 0, side, 0)
        _open_box(m, f, -6.0, 6.0, -1.0, 12.2, -0.2, .75, gate_stone)
        # Central carriage archway + 2 flanking pedestrian arches with deep dark reveals
        a.recessed_window(f, 0, .0, 3.8, 7.6, mullions=False, pane=a.dark, trim=gate_stone)
        for u in (-3.8, 3.8):
            a.recessed_window(f, u, .0, 1.9, 4.5, mullions=False, pane=a.dark, trim=gate_stone)
        if lod < 2:
            for u in (-5.2, -2.3, 2.3, 5.2):
                _open_box(m, f, u - .44, u + .44, 0.0, 10.6, .65, 1.18, gate_stone)
            _open_box(m, f, -6.3, 6.3, 10.6, 12.0, .65, 1.38, gate_stone)
            _open_box(m, f, -4.5, 4.5, 12.0, 14.8, .65, 1.08, gate_stone)
            a.pediment_cap(f, 0, 14.8, 7.6, 2.2, 1.08, gate_stone, style="tri")
            for u in (-4.8, 4.8):
                m.block(side * 8.3, side * u, 12.0, .85, .85, 2.4, gate_stone, top=(.15, .15))
    rotated(m, start, x, y, yaw)


def _cour_dhonneur_fence(a):
    """Wrought-iron 1st Courtyard fence, monumental gate piers & Titans silhouettes."""
    m, lod = a.m, a.lod
    # Runs across the west opening of 1st Courtyard from (-275, -58) to (-282, -6)
    x0, y0, x1, y1 = -275.0, -58.0, -282.0, -6.0
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy)
    ux, uy = dx / ln, dy / ln
    # Low sandstone plinth wall
    _retaining_wall(a, [(x0, y0, terrain_z(x0, y0) + 1.45),
                        (x1, y1, terrain_z(x1, y1) + 1.45)],
                    1.15, parapet_h=0, bottom_pad=3.0, wall_mat=a.trim)
    # Central gate piers at t = 0.43 and 0.57 + side piers
    for ti, big in ((.08, False), (.25, False), (.42, True), (.58, True), (.75, False), (.92, False)):
        px, py = x0 + dx * ti, y0 + dy * ti
        pz = terrain_z(px, py) + .65
        pw = 2.1 if big else 1.1
        ph = 5.5 if big else 3.9
        m.block(px, py, pz - 1.5, pw, pw, ph + 1.5, a.trim)
        m.block(px, py, pz + ph, pw + .35, pw + .35, .42, a.trim)
        if big:
            # Carved sandstone Titans (Battling Giants) silhouettes on the gate piers
            m.block(px, py, pz + ph + .42, 1.35, 1.35, 1.85, a.wall, top=(.85, .75))
            if lod == 0:
                m.block(px - .2, py + .1, pz + ph + 2.27, .75, .75, 1.15, a.wall, top=(.35, .35))
        else:
            m.block(px, py, pz + ph + .42, .65, .65, .85, a.trim, top=(.25, .25))
    # Wrought-iron top/bottom rails & vertical pickets
    z_lo = terrain_z((x0 + x1) / 2, (y0 + y1) / 2) + 1.65
    z_hi = z_lo + 2.55
    m.beam((x0, y0, z_hi), (x1, y1, z_hi), .14, a.iron, depth=.14)
    m.beam((x0, y0, z_lo + .2), (x1, y1, z_lo + .2), .14, a.iron, depth=.14)
    if lod == 0:
        n_bars = 36
        for k in range(1, n_bars):
            t = k / n_bars
            bx, by = x0 + dx * t, y0 + dy * t
            bz = terrain_z(bx, by) + 1.45
            m.block(bx, by, bz, .10, .10, 2.75, a.iron)


def _kohls_fountain(a, x, y):
    """1686 Baroque Kohl's Fountain in the 2nd Courtyard."""
    m, lod = a.m, a.lod
    z0 = terrain_z(x, y) + 1.15
    water = material("Fountain water", (.048, .082, .095), .22)
    a.round_stage(x, y, [(z0 - 1.0, 4.8), (z0 + .35, 4.5)], a.trim, sides=8)
    a.round_stage(x, y, [(z0 + .35, 3.9), (z0 + 1.35, 4.1)], a.wall, sides=(12, 8, 8)[lod])
    a.round_stage(x, y, [(z0 + 1.15, 3.65), (z0 + 1.18, .1)], water, sides=8)
    a.round_stage(x, y, [(z0 + 1.1, 1.35), (z0 + 2.4, .95), (z0 + 3.0, 1.45),
                         (z0 + 3.4, .55), (z0 + 4.9, .18)], a.trim, sides=(8, 6, 6)[lod])


def _holy_cross_chapel(a, x, y, yaw):
    """1756-67 Chapel of the Holy Cross in the SE corner of the 2nd Courtyard."""
    m, lod = a.m, a.lod
    start = len(m.verts)
    z0 = terrain_z(x, y)
    plaster = material("Holy Cross cream limewash", (.620, .550, .425), .94)
    m.block(0, 0, z0 - 8.0, 13.5, 31.0, 11.2, a.wall)
    m.block(0, 0, z0 + 3.2, 13.5, 31.0, 14.8, plaster)
    m.block(0, 0, z0 + 17.4, 14.0, 31.5, .62, a.trim)
    a.hip_or_mansard_roof(0, 0, 14.2, 31.6, z0 + 18.0, z0 + 23.4, a.tile, style="hip")
    # West portico facing 2nd Courtyard + south/north articulated flanks
    if lod < 2:
        fw = face(-6.75, 0, 0, -1, 0)
        for u in (-4.4, -1.8, 1.8, 4.4):
            _open_box(m, fw, u - .36, u + .36, z0 + 3.2, z0 + 17.4, -0.01, .20, a.trim)
        a.recessed_window(fw, 0, z0 + .5, 2.8, 5.2, mullions=False, pane=a.dark)
        a.recessed_window(fw, 0, z0 + 8.0, 2.2, 4.4, pediment_kind="tri", pane=a.glass)
        a.pediment_cap(fw, 0, z0 + 18.0, 9.2, 3.0, .45, a.trim, style="tri")
        for side in (-1, 1):
            fs = face(side * 6.75, 0, 0, side, 0)
            for u in (-10.5, -5.2, 0.0, 5.2, 10.5):
                a.recessed_window(fs, u, z0 + 5.8, 1.5, 4.4, pediment_kind="seg" if lod == 0 else "none")
                a.recessed_window(fs, u, z0 + 12.0, 1.4, 2.4, mullions=False)
    # Octagonal patinated copper drum & cupola
    a.round_stage(0, 0, [(z0 + 22.8, 3.2), (z0 + 25.4, 3.0)], plaster, sides=(8, 6, 6)[lod])
    a.onion(0, 0, z0 + 25.4, z0 + 31.8, 2.75, roof=a.copper)
    a.cross(0, 0, z0 + 31.8, .9, mat=a.gold)
    rotated(m, start, x, y, yaw)


def _vladislav_hall(a, x, y, yaw):
    """Late-Gothic/Renaissance Vladislav Hall (5 tall bays, stepped buttresses, triple roofs)."""
    m, lod = a.m, a.lod
    start = len(m.verts)
    length, width = 58.0, 17.2
    floor, eave, ridge = -6.0, 19.2, 30.4
    hall_plaster = material("Vladislav Hall warm ochre plaster", (.495, .392, .265), .95)
    m.block(0, 0, floor - 14.0, length, width, 4.2 - (floor - 14.0), a.wall)
    m.block(0, 0, 4.2, length, width, eave - 4.2, hall_plaster)
    m.block(0, 0, eave - .55, length + .6, width + .6, .55, a.trim)
    a.hip_or_mansard_roof(0, 0, length + .6, width + .6, eave, ridge, a.tile, style="hip", chimneys=0)

    # 5 tall late-Gothic/Renaissance mullioned bays between 6 stepped buttresses
    bays = (-20.0, -10.0, 0.0, 10.0, 20.0)
    piers = (-25.0, -15.0, -5.0, 5.0, 15.0, 25.0)
    for side in (-1, 1):
        f = face(0, side * width / 2, 0, 0, side)
        for bx in bays:
            a.recessed_window(f, bx, 6.8, 2.75, 8.2, pediment_kind="none", mullions=True, pane=a.dark)
            if lod == 0:
                # Extra mullion bars to read as Benedikt Ried Renaissance cross-mullions
                m.add([f(bx - 1.38, 9.6, .06), f(bx + 1.38, 9.6, .06),
                       f(bx + 1.38, 9.72, .06), f(bx - 1.38, 9.72, .06)], [(0, 1, 2, 3)], a.trim)
                m.add([f(bx - 1.38, 12.3, .06), f(bx + 1.38, 12.3, .06),
                       f(bx + 1.38, 12.42, .06), f(bx - 1.38, 12.42, .06)], [(0, 1, 2, 3)], a.trim)
        if lod < 2:
            for px in piers:
                m.block(px, side * (width / 2 + .55), -14.0, 1.35, 1.35, 32.2, a.trim, top=(.85, .85))
    # Triple Bohemian steep ridge saddle roofs / gablets + spirelets
    for gx in (-16.0, 0.0, 16.0):
        m.block(gx, 0, eave + 4.5, 4.4, width * .62, 6.8, a.tile, top=(3.6, .35))
        if lod < 2:
            a.round_stage(gx, 0, [(ridge - .4, .55), (ridge + 5.2, .08)], a.copper, sides=6)
    if lod == 0:
        for lx in (-20.0, -10.0, 10.0, 20.0):
            for side in (-1, 1):
                m.block(lx, side * 6.2, eave + .8, 2.2, 2.2, 2.2, hall_plaster)
                m.block(lx, side * 6.2, eave + 3.0, 2.4, 2.4, 2.1, a.tile, top=(.15, 1.8))

    rotated(m, start, x, y, yaw)


def _all_saints_chapel(a, x, y):
    """All Saints' Chapel adjoining east of Vladislav Hall: buttressed polygonal apse & copper fleche."""
    m, lod = a.m, a.lod
    a.palace_wing(x, y, 22.0, 14.5, 0, -6.0, 17.5, 25.2, a.wall,
                  roof=a.tile, basement=14.0, plinth_h=4.0, floors=1,
                  bay_pitch=5.2, sides="NS", roof_style="gable", pediments="none",
                  pilasters=True, dormers=0, chimneys=0)
    # Polygonal eastern Gothic apse (x = x+11 .. x+17.5)
    a.apse(x + 11.0, y, 6.8, 7.2, 17.5, 24.8, bottom=-18.0, mat=a.wall)
    if lod < 2:
        for ang_deg in (-55, -18, 18, 55):
            r = math.radians(ang_deg)
            bx, by = x + 11.0 + 6.9 * math.cos(r), y + 7.3 * math.sin(r)
            m.block(bx, by, -16.0, 1.25, 1.25, 32.5, a.trim, top=(.80, .80))
    # Patinated green copper fleche
    a.round_stage(x + 2.0, y, [(24.6, 1.45), (27.5, 1.25)], a.copper, sides=(8, 6, 4)[lod])
    a.round_stage(x + 2.0, y, [(27.5, 1.35), (34.2, .10)], a.copper, sides=(8, 6, 4)[lod])
    a.cross(x + 2.0, y, 34.2, .9, mat=a.gold)


def _defensive_tower(a, x, y, radius, floor, eave, apex, *, kind="round", yaw=0):
    """Mihulka, White Tower, Daliborka (round) or Black Tower (square Romanesque)."""
    m, lod = a.m, a.lod
    if kind == "square":
        start = len(m.verts)
        soot = material("Black Tower weathered dark sandstone", (.182, .162, .140), .95)
        w = radius * 2.0
        m.block(0, 0, floor - 14.0, w, w, eave - (floor - 14.0), soot)
        m.block(0, 0, eave - .55, w + .6, w + .6, .55, a.trim)
        for z in (floor + 6.0, floor + 13.0):
            if z < eave - 1.5:
                m.block(0, 0, z, w + .35, w + .35, .36, a.trim)
        if lod < 2:
            for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                f = face(nx * w / 2, ny * w / 2, 0, nx, ny)
                for z in (eave - 8.5, eave - 4.2):
                    a.recessed_window(f, 0, z, 1.05, 1.9, mullions=False, pane=a.dark)
        # Tall steep dark-slate hipped/pyramidal roof
        m.block(0, 0, eave, w + .8, w + .8, apex - eave, a.slate, top=(w * .24, .22))
        a.cross(0, 0, apex, .95)
        rotated(m, start, x, y, yaw)
        return

    sides = (14, 10, 8)[lod]
    a.round_stage(x, y, [(floor - 12.0, radius * 1.06), (floor, radius),
                         (eave - 3.2, radius * .95)], a.wall, sides=sides)
    if kind == "mihulka":
        # Timber/plaster overhanging cannon gallery on corbels
        a.round_stage(x, y, [(eave - 3.2, radius * .95), (eave - 2.7, radius * 1.07),
                             (eave, radius * 1.07)], a.trim, sides=sides)
        a.round_stage(x, y, [(eave, radius * 1.08), (eave + .45, radius * 1.14),
                             (apex - .8, .16)], a.slate, sides=sides)
    else:
        a.round_stage(x, y, [(eave - 3.2, radius * .95), (eave - .4, radius * .97)],
                      a.wall, sides=sides)
        a.round_stage(x, y, [(eave - .4, radius * 1.03), (eave + .25, radius * 1.07),
                             (apex - .7, .14)], a.slate, sides=sides)
    a.cross(x, y, apex - .7, .85)
    if lod < 2:
        for k in range(4 if lod == 0 else 2):
            ang = math.tau * k / (4 if lod == 0 else 2)
            nx, ny = math.cos(ang), math.sin(ang)
            f = face(x + nx * radius * .96, y + ny * radius * .96, 0, nx, ny)
            a.recessed_window(f, 0, eave - 5.2, 1.15, 2.3, mullions=False, pane=a.dark)
            if kind == "mihulka":
                a.recessed_window(f, 0, eave - 2.3, 1.3, 1.4, mullions=False, pane=a.dark)


def build(m, lod):
    a = PragueMasonry(m, lod, base=-35, stone=(.315, .270, .212),
                      trim=(.475, .410, .312), roof=(.068, .076, .070))
    tile = material("Weathered Prague clay tiles", (.215, .072, .034), .94)
    plaster = [material("Palace limewash " + name, color, .95) for name, color in (
        ("cream", (.535, .452, .328)),
        ("warm white", (.595, .532, .418)),
        ("ochre", (.468, .356, .232)),
        ("rose", (.432, .258, .182)),
        ("pale sage", (.442, .465, .362)),
    )]

    # Note: prague-st-vitus occupies x=[-143.3,-14.1], y=[-6.2,57.3] (GRADE z=+0.93)
    #       prague-st-george occupies x=[46.0,97.6], y=[2.7,31.9] (GRADE z=-0.22)

    # 1. Courtyard granite paving (1st, 2nd, 3rd courtyards, St George's Sq, Convent cloister)
    granite = material("Courtyard granite paving", (.305, .288, .258), .94)
    if lod < 2:
        _ground_quad_patch(m, -278, -245, -58, -6, 8, 10, 1.15, granite, skirt=2.8)   # 1st Courtyard
        _ground_quad_patch(m, -238, -184, -57, 55, 10, 16, 1.25, granite, skirt=3.0)  # 2nd Courtyard
        _ground_quad_patch(m, -145, -72, -42, -7, 8, 6, .75, granite, skirt=2.5)     # 3rd Courtyard W/S
        _ground_quad_patch(m, 52, 89, 38, 62, 4, 3, .55, granite, skirt=2.2)         # St George Cloister

    # 2. First Courtyard (Pacassi U-wings, wrought-iron Titans fence, Matyas Gate)
    _cour_dhonneur_fence(a)
    a.palace_wing(-265, 2, 34, 15, -4, 0, 15.5, 22.5, plaster[0],
                  roof=tile, sides="SWN", roof_style="mansard", dormers=2, chimneys=2)
    a.palace_wing(-259, -65, 34, 16, -8, -1, 15.5, 22.5, plaster[0],
                  roof=tile, sides="NWS", roof_style="mansard", dormers=2, chimneys=2)
    a.palace_wing(-244, -28, 62, 15, 87, -1, 16.2, 23.8, plaster[0],
                  roof=tile, sides="NS", roof_style="mansard", dormers=4, chimneys=2)
    _matyas_gate(a, -244, -31, -3)

    # 3. Second Courtyard (4-wing quadrangle, Spanish Hall, Kohl's Fountain, Holy Cross Chapel)
    a.palace_wing(-246, 38, 68, 16, 88, 0, 16.5, 24.0, plaster[1],
                  roof=tile, sides="NS", roof_style="mansard", dormers=4, chimneys=2)
    a.palace_wing(-215, 68, 66, 22, 2, 0, 18.2, 25.8, plaster[1],
                  roof=tile, sides="SN", roof_style="mansard", bay_pitch=5.6, dormers=5, chimneys=2)
    a.palace_wing(-164, 65, 42, 19, -4, 0, 16.5, 24.0, plaster[1],
                  roof=tile, sides="SN", roof_style="mansard", dormers=2, chimneys=1)
    a.palace_wing(-214, -67, 64, 19, -8, -1, 16.8, 24.5, plaster[0],
                  roof=tile, sides="NS", roof_style="mansard", dormers=4, chimneys=2)
    a.palace_wing(-181, 14, 72, 15, 88, 0, 16.5, 24.0, plaster[1],
                  roof=tile, sides="NS", roof_style="hip", dormers=3, chimneys=1)
    a.palace_wing(-181, -46, 36, 15, 88, -1, 16.5, 23.5, plaster[0],
                  roof=tile, sides="NSE", roof_style="hip", dormers=2, chimneys=1)
    _kohls_fountain(a, -212, -22)
    _holy_cross_chapel(a, -190, -32, 2)

    # 4. Third Courtyard, Obelisk, Bull Staircase, Old Royal Palace & Vladislav Hall
    a.palace_wing(-158, -17, 30, 15, 85, 0, 15.5, 22.2, plaster[1],
                  roof=tile, sides="NS", roof_style="hip", pediments="none", chimneys=1)
    a.palace_wing(-135, -16, 20, 15, -2, 0, 15.5, 22.0, plaster[2],
                  roof=tile, sides="NSE", roof_style="hip", pediments="none")
    a.palace_wing(-152, -49, 64, 21, -10, -1, 16.5, 24.5, plaster[0],
                  roof=tile, sides="NS", roof_style="hip", dormers=3, chimneys=2)
    a.palace_wing(-105, -39, 36, 16, -4, -1, 15.5, 22.5, plaster[0],
                  roof=tile, sides="N", roof_style="hip", pediments="none", chimneys=1)
    a.palace_wing(-99, -62, 44, 17, -12, -2, 16.8, 24.0, plaster[1],
                  roof=tile, sides="SEW", roof_style="hip", dormers=2, chimneys=1)
    a.palace_wing(-66, -48, 32, 18, -6, -2, 17.0, 23.8, plaster[0],
                  roof=tile, sides="SN", roof_style="hip", dormers=2, chimneys=1)
    a.palace_wing(-54, -27, 34, 14, 80, -2, 15.5, 22.5, plaster[2],
                  roof=tile, sides="NS", roof_style="hip", pediments="none")

    # Plecnik's Monolith Obelisk in 3rd Courtyard
    oz = terrain_z(-114, -21) + .55
    m.block(-114, -21, oz - 2.0, 3.8, 3.8, 2.6, a.trim)
    m.block(-114, -21, oz + .6, 2.4, 2.4, .55, a.trim)
    m.block(-114, -21, oz + 1.15, 1.05, 1.05, 15.2, granite, top=(.58, .58))
    m.block(-114, -21, oz + 16.35, .58, .58, .85, a.gold, top=(.04, .04))

    # Bull Staircase canopy & flight descending into the South Gardens
    bs_top = terrain_z(-65, -49)
    m.block(-65, -51, bs_top - 2.0, 8.5, 6.0, 6.2, a.trim)
    m.block(-65, -51, bs_top + 4.2, 9.2, 6.8, 1.8, a.copper, top=(8.6, 5.2))
    _stair_flight(a, -65, -53, bs_top + .2, -67, -64, terrain_z(-67, -64) + .4, 5.4, 12)

    # Old Royal Palace: Vladislav Hall overlooking South Gardens, low Theresian gallery, All Saints, Ludwig
    _vladislav_hall(a, -6, -33, 3)
    a.palace_wing(-10, -50, 44, 9, 2, -8, 4.2, 7.2, plaster[2],
                  roof=tile, sides="S", roof_style="hip", floors=1, pediments="none")
    _all_saints_chapel(a, 22, -12)
    a.palace_wing(34, -39, 24, 16, 88, -10, 15.2, 23.0, plaster[2],
                  roof=tile, basement=18, sides="SEW", roof_style="hip", dormers=2, chimneys=1)

    # North Canonry / Chapter ranges (y >= 59, clearing St Vitus y <= 57.3) & Mihulka
    for args in (
        (-124, 71, 44, 16, -2, -1, 14.0, 21.0, 2, "NSW"),
        (-72, 68, 22, 14, -3, -3, 13.0, 19.0, 2, "NS"),
        (-37, 67, 42, 13, -1, -2, 14.8, 21.0, 1, "NS"),
        (-2, 68, 28, 16, -2, -2, 13.2, 20.0, 0, "NS"),
        (28, 61, 32, 13, -3, -2, 15.5, 22.5, 0, "NSE"),
    ):
        a.palace_wing(*args[:8], plaster[args[8]], roof=tile, sides=args[9],
                      roof_style="hip", pediments="none", chimneys=1)
    _defensive_tower(a, -73, 84, 8.8, -10, 20.5, 31.5, kind="mihulka")

    # 5. St George's Convent (4-wing cloister quadrangle, clearing St George y <= 31.9)
    a.palace_wing(49, 55, 42, 11, 91, -4, 12.0, 17.2, plaster[3],
                  roof=tile, sides="NS", roof_style="hip", pediments="none")
    a.palace_wing(72, 69, 44, 13, 0, -5, 12.0, 18.0, plaster[2],
                  roof=tile, sides="NS", roof_style="hip", pediments="none", chimneys=1)
    a.palace_wing(95, 52, 44, 11, 91, -6, 11.5, 17.2, plaster[1],
                  roof=tile, sides="NS", roof_style="hip", pediments="none")
    a.palace_wing(72, 36, 36, 8, 0, -4, 11.0, 16.2, plaster[0],
                  roof=tile, sides="NS", roof_style="hip", pediments="none")

    # 6. Rosenberg Palace (3 open courtyards), Burgrave's House & Lobkowicz Palace (2 courtyards)
    for args in (
        (76, -29, 54, 12, 6, -12, 11.0, 18.5, 0, "SW", "alt", 2),
        (130, -21, 56, 12, 8, -14, 10.5, 18.0, 0, "S", "alt", 2),
        (180, -12, 50, 12, 9, -15, 10.0, 17.5, 0, "SE", "alt", 2),
        (86, -4, 42, 11, 7, -10, 11.5, 18.0, 1, "NS", "none", 0),
        (130, 5, 48, 11, 8, -12, 11.0, 17.5, 1, "NS", "none", 0),
        (178, 15, 48, 11, 8, -14, 10.5, 17.0, 1, "NS", "none", 0),
        (53, -17, 28, 11, 96, -10, 11.5, 18.0, 0, "NS", "none", 0),
        (106, -11, 28, 11, 96, -12, 11.0, 17.5, 1, "NS", "none", 0),
        (156, -2, 28, 11, 96, -13, 10.5, 17.0, 1, "NS", "none", 0),
        (200, 4, 34, 12, 94, -14, 10.0, 17.0, 1, "NSE", "none", 0),
        (118, 65, 48, 13, 2, -6, 10.5, 17.2, 0, "NSEW", "none", 1),
        (132, 43, 40, 14, 92, -6, 12.5, 19.2, 3, "NSEW", "none", 1),
        (112, 34, 24, 12, 0, -5, 11.0, 17.0, 0, "SW", "none", 0),
        (235, -6, 56, 12, 4, -16, 10.0, 17.5, 0, "SEW", "alt", 2),
        (234, 14, 52, 12, -2, -16, 9.8, 17.2, 3, "NSE", "none", 0),
        (210, 4, 26, 11, 90, -15, 9.8, 17.0, 0, "NS", "none", 0),
        (238, 4, 22, 10, 90, -16, 9.5, 16.5, 1, "NS", "none", 0),
        (264, 5, 28, 14, 85, -18, 9.2, 16.8, 2, "NSEW", "alt", 1),
    ):
        a.palace_wing(*args[:8], plaster[args[8]], roof=tile, basement=16,
                      sides=args[9], roof_style="hip", pediments=args[10], dormers=args[11])
    if lod < 2:
        _ground_quad_patch(m, 71, 101, -22, -8, 2, 1, .34, granite, skirt=2.0)
        _ground_quad_patch(m, 111, 143, -15, 3, 2, 1, .34, granite, skirt=2.0)
        _ground_quad_patch(m, 168, 190, -2, 12, 2, 1, .34, granite, skirt=2.0)
        _ground_quad_patch(m, 214, 234, 0, 12, 1, 1, .34, granite, skirt=2.0)

    # 7. Golden Lane (Zlatá ulička) cottages, eastern ward cottages & towers
    for args in (
        (161, 56, 18, 12, 0, -9, 4.0, 11.0, 1),
        (179, 38, 13, 11, 90, -10, 2.5, 8.5, 0),
        (198, 51, 30, 16, 85, -10, 4.0, 13.0, 0),
        (224, 56, 28, 11, -2, -12, 3.0, 10.0, 1),
        (250, 56, 28, 12, -1, -13, 2.5, 10.0, 0),
    ):
        a.palace_wing(*args[:8], plaster[args[8]], roof=tile, basement=12, floors=2,
                      sides="NSEW", roof_style="hip", pediments="none", pilasters=False)
    for j, (cx, cy) in enumerate(((154, 66), (164, 67), (173, 67), (184, 68), (195, 68),
                                  (204, 68), (213, 69), (225, 68), (234, 68), (244, 68), (254, 66))):
        cz = terrain_z(cx, cy) - 1.2
        a.palace_wing(cx, cy, 9.2, 6.8, 0, cz, cz + 4.4 + (.6 if j % 3 else 0),
                      cz + 8.2 + (j % 3) * .35, plaster[j % 5], roof=tile, basement=6,
                      plinth_h=1.2, floors=2, bay_pitch=3.6, sides="NSEW",
                      roof_style="hip", pediments="none", pilasters=False)

    _defensive_tower(a, 149, 73, 5.2, -8, 11.7, 19.0, kind="round")
    _defensive_tower(a, 266, 34, 5.5, -16, 10.5, 22.5, kind="square", yaw=82)
    _defensive_tower(a, 274, 79, 5.5, -22, 0.5, 10.8, kind="round")

    # 8. Deer Moat Curtain Walls (North battlements + West flank)
    north_wall = [(x, 73.0 + (x - 58) * .02, terrain_z(x, 73) + 4.2)
                  for x in (58, 97, 138, 165, 211, 249, 274)]
    _retaining_wall(a, north_wall, 1.75, parapet_h=1.15, buttresses=True, bottom_pad=10.0)
    west_north_wall = [(-255, 73, terrain_z(-255, 73) + 4.5), (-220, 82, terrain_z(-220, 82) + 4.5),
                       (-160, 82, terrain_z(-160, 82) + 4.5), (-105, 84, terrain_z(-105, 84) + 4.5),
                       (-78, 84, terrain_z(-78, 84) + 4.5)]
    _retaining_wall(a, west_north_wall, 1.65, parapet_h=.95, buttresses=True, bottom_pad=10.0)

    # 9. South Gardens & Retaining Slope (terraced lawns, gravel walks, hedges, balustrades, stairs)
    lawn = material("South Garden terraced lawn", (.112, .182, .068), .96)
    gravel = material("South Garden limestone gravel", (.395, .342, .258), .95)
    hedge = material("Clipped garden boxwood hedge", (.066, .118, .044), .96)

    upper_south = [
        (-267, -64, terrain_z(-267, -64) + 3.2), (-237, -70, terrain_z(-237, -70) + 3.2),
        (-198, -76, terrain_z(-198, -76) + 3.2), (-147, -86, terrain_z(-147, -86) + 3.5),
        (-129, -89, terrain_z(-129, -89) + 3.5), (-89, -73, terrain_z(-89, -73) + 3.5),
        (-65, -60, terrain_z(-65, -60) + 3.8), (-34, -52, terrain_z(-34, -52) + 4.0),
        (-14, -57, terrain_z(-14, -57) + 4.0), (30, -48, terrain_z(30, -48) + 4.5),
        (58, -43, terrain_z(58, -43) + 4.5), (92, -33, terrain_z(92, -33) + 4.5),
        (120, -29, terrain_z(120, -29) + 4.2), (152, -23, terrain_z(152, -23) + 4.2),
        (196, -15, terrain_z(196, -15) + 4.2), (242, -8, terrain_z(242, -8) + 4.2),
        (267, 0, terrain_z(267, 0) + 4.0), (277, 13, terrain_z(277, 13) + 4.0),
    ]
    lower_south = [
        (-198, -76, terrain_z(-198, -76) + 2.6),
        (-196, -84, terrain_z(-196, -84) + 2.5), (-164, -91, terrain_z(-164, -91) + 2.5),
        (-136, -98, terrain_z(-136, -98) + 2.8), (-102, -92, terrain_z(-102, -92) + 2.8),
        (-72, -84, terrain_z(-72, -84) + 2.8), (-43, -76, terrain_z(-43, -76) + 2.8),
        (-13, -70, terrain_z(-13, -70) + 2.8), (15, -66, terrain_z(15, -66) + 2.8),
        (47, -61, terrain_z(47, -61) + 2.8), (82, -55, terrain_z(82, -55) + 2.8),
        (114, -46, terrain_z(114, -46) + 2.8), (143, -38, terrain_z(143, -38) + 2.8),
        (152, -23, terrain_z(152, -23) + 3.2),
    ]

    def _interp_y(pts, qx):
        for (ax, ay, _), (bx, by, _) in zip(pts, pts[1:]):
            if ax <= qx <= bx and bx > ax:
                return ay + (by - ay) * (qx - ax) / (bx - ax)
        return pts[0][1] if qx < pts[0][0] else pts[-1][1]

    # Gravel garden bed strictly bounded between upper_south and lower_south (+0.52 m above DEM)
    g_xs = [-195 + i * (335.0 / 16) for i in range(17)]
    g_verts = []
    g_faces = []
    ny_g = 5
    for i, gx in enumerate(g_xs):
        yb = _interp_y(lower_south, gx) + .4
        yt = _interp_y(upper_south, gx) + .8
        for j in range(ny_g + 1):
            gy = yb + (yt - yb) * j / ny_g
            g_verts.append((gx, gy, terrain_z(gx, gy) + .52))
    stride_g = ny_g + 1
    for i in range(len(g_xs) - 1):
        for j in range(ny_g):
            a_idx = i * stride_g + j
            g_verts_stride = a_idx + stride_g
            g_faces.append((a_idx, g_verts_stride, g_verts_stride + 1, a_idx + 1))
    m.add(g_verts, g_faces, gravel)

    # Manicured green parterre lawn panels raised cleanly above gravel (+0.78 m above DEM)
    for lx0, lx1 in ((-188, -142), (-128, -76), (-62, -16), (-2, 46), (56, 114)):
        nx_p, ny_p = 5, 3
        p_verts, p_faces = [], []
        for ii in range(nx_p + 1):
            px = lx0 + (lx1 - lx0) * ii / nx_p
            yb = _interp_y(lower_south, px) + 2.4
            yt = _interp_y(upper_south, px) - 1.6
            if yt <= yb + 2.0:
                yt = yb + 2.0
            for jj in range(ny_p + 1):
                py = yb + (yt - yb) * jj / ny_p
                p_verts.append((px, py, terrain_z(px, py) + .78))
        sp = ny_p + 1
        for ii in range(nx_p):
            for jj in range(ny_p):
                a_i = ii * sp + jj
                p_faces.append((a_i, a_i + sp, a_i + sp + 1, a_i + 1))
        m.add(p_verts, p_faces, lawn)
        if lod < 2:
            for frac in (.10, .90):
                pts = []
                for hx in (lx0 + 1.0, (lx0 + lx1) / 2, lx1 - 1.0):
                    yb = _interp_y(lower_south, hx) + 2.4
                    yt = max(yb + 2.0, _interp_y(upper_south, hx) - 1.6)
                    hy = yb + (yt - yb) * frac
                    pts.append((hx, hy, terrain_z(hx, hy) + 1.18))
                for p0, p1 in zip(pts, pts[1:]):
                    m.beam(p0, p1, .70, hedge, depth=.78)
            if lod == 0:
                for tx in (lx0 + 4.5, (lx0 + lx1) / 2, lx1 - 4.5):
                    yb = _interp_y(lower_south, tx) + 2.4
                    yt = max(yb + 2.0, _interp_y(upper_south, tx) - 1.6)
                    ty = (yb + yt) / 2
                    tz = terrain_z(tx, ty) + .78
                    a.round_stage(tx, ty, [(tz, .90), (tz + 1.1, .72), (tz + 2.6, .12)],
                                  hedge, sides=6)

    _retaining_wall(a, upper_south, 2.0, parapet_h=(1.05 if lod < 2 else 0),
                    buttresses=True, balustrade=True, bottom_pad=10.0)

    bz = terrain_z(28, -54) + 3.8
    m.block(28, -54, bz - 14.0, 14.0, 9.0, 14.0, a.wall)
    if lod < 2:
        m.block(28, -54, bz - .1, 14.6, 9.6, .4, a.trim)
        a.parapet(28, -54, 14.4, 9.4, bz + .3, merlons=False)

    _retaining_wall(a, lower_south, 1.7, parapet_h=(.9 if lod < 2 else 0),
                    buttresses=True, balustrade=False, bottom_pad=9.0)

    if lod < 2:
        _stair_flight(a, -182, -73, terrain_z(-182, -73) + 2.8,
                      -182, -86, terrain_z(-182, -86) + .3, 5.0, 10)
        _stair_flight(a, 271, 22, terrain_z(271, 22) + 1.0,
                      286, -2, terrain_z(280, -2) + .2, 4.8, 12)


if __name__ == "__main__":
    export("prague-castle", SIZE, build, grade=GRADE)
