"""Bled Castle (Blejski grad / Burg Veldes) — mid-1944 state (spec 0010 R25).

Medieval cliff-top fortress perched 130 m above Lake Bled (first mentioned 1004;
present Romanesque/Gothic/Renaissance two-courtyard layout 11th–17th centuries),
mapped to pinned OSM relation/18012745 (slovenia-261204.osm.pbf; 83.395 x 56.141 m,
grid bearing 289.9439 deg, H0 = 557.53 m MSL on
europe-30m-tiles-1944, ground_fit = "max_skirt").

Architecture modelled directly from Slovenian GURS/OSM member polygons:
  - Sheer flared dark-grey Alpine karst cliff pedestal (-26 m to grade) with
    stepped strata ribs and battered curtain buttresses, and battered stone
    retaining terraces stepping up from the Lower Courtyard (rel/18012753,
    z = 0 m) to the Upper Courtyard (rel/18012750, z = +3.5 m).
  - Upper Courtyard: tall 3-storey Main Residential Palas / Knight's Hall
    (rel/18012751) with steep half-hipped terracotta roof, central bent
    Bishop's / Museum wing (rel/18012752) with twin pitched terracotta roofs,
    and cliff-edge Chapel / Watch Pavilion (way/1293737593).
  - Lower Courtyard: Round Romanesque Corner Watchtower (rel/18012746),
    North Printing/Gallery wing (rel/18012749), square Entrance Gatehouse
    Tower (rel/18012748), NW covered rampart gallery (rel/18012747), and
    battered stone lakefront curtain walls.

Wave 28A model-only polish: deep recessed stone-framed window reveals with
timber shutters and roof dormers, timber gallery walk and crenellated/
machicolated wall-walk parapets, corner bartizans, arched courtyard gatehouse
and wellhead, articulated gothic chapel apse and bell-cote, stepped Renaissance
gables and chimneys, plus stepped karst strata ribs and battered curtain
buttresses. Envelope, pivot, heading, apex and skirt unchanged.

1944 state decision:
  - Bled Castle survived WWII structurally intact; post-war 1988 outbuilding
    (way/1293737591) is omitted. Plain stone parapets and roofs, no flags/banners.
"""

import math
import sys
from pathlib import Path

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (83.395, 56.141)
CLIFF_BASE = -36.0
UPPER_Z = 3.5

OUTER_RING = [(-33.14, -17.12), (-41.7, -8.78), (-40.59, -7.74), (-31.99, -1.93), (-33.92, 0.65), (-35.97, 2.31), (-35.03, 6.39), (-25.67, 12.03), (-22.89, 10.54), (-21.11, 11.73), (-20.65, 13.52), (-23.0, 14.44), (-24.2, 17.87), (-21.82, 20.76), (-18.31, 21.57), (-16.91, 19.03), (-14.24, 22.06), (-3.73, 26.06), (3.51, 28.07), (22.96, 26.12), (41.7, 28.07), (37.46, 6.23), (32.65, -3.51), (24.87, -11.28), (10.34, -23.9), (8.3, -24.65), (4.3, -25.81), (1.13, -26.73), (-4.0, -28.07), (-13.85, -27.56), (-23.55, -22.81), (-25.75, -21.73), (-26.95, -22.97), (-28.53, -23.65), (-30.26, -23.68), (-31.86, -23.03), (-33.04, -21.86), (-33.64, -20.56), (-33.75, -18.8)]
UPPER_COURT = [(-21.11, 11.73), (-20.65, 13.52), (-23.0, 14.44), (-24.2, 17.87), (-21.82, 20.76), (-18.31, 21.57), (-16.91, 19.03), (-14.24, 22.06), (-3.73, 26.06), (3.51, 28.07), (22.96, 26.12), (23.54, 19.49), (30.25, 19.73), (29.7, 16.51), (28.95, 13.2), (17.05, 3.27), (13.97, 8.7), (9.85, 7.03), (7.88, 6.05), (-0.68, 2.78), (-5.55, 5.18), (-17.53, 10.42), (-19.0, 11.01)]
PALAS_RING = [(22.96, 26.12), (41.7, 28.07), (37.46, 6.23), (32.65, -3.51), (24.87, -11.28), (23.77, -9.72), (16.14, 0.6), (15.18, 2.19), (17.05, 3.27), (28.95, 13.2), (29.7, 16.51), (30.25, 19.73), (23.54, 19.49)]
CENTER_WING = [(-17.53, 10.42), (-5.55, 5.18), (-0.68, 2.78), (7.88, 6.05), (9.85, 7.03), (13.97, 8.7), (17.05, 3.27), (15.18, 2.19), (16.14, 0.6), (13.44, -0.63), (4.27, -4.49), (-1.93, -6.39), (-10.02, -3.72), (-22.25, 1.18)]
CHAPEL_RING = [(7.54, 18.57), (4.9, 26.05), (-1.06, 23.93), (1.57, 16.46)]
ROUND_TOWER = [(-25.75, -21.73), (-26.95, -22.97), (-28.53, -23.65), (-30.26, -23.68), (-31.86, -23.03), (-33.04, -21.86), (-33.64, -20.56), (-33.75, -18.8), (-33.14, -17.12), (-31.58, -15.6), (-29.49, -15.03), (-27.59, -15.44), (-26.18, -16.46), (-25.44, -17.62), (-25.07, -19.13), (-25.25, -20.63)]
NORTH_WING = [(-25.44, -17.62), (-22.07, -16.5), (-12.49, -19.75), (-8.17, -21.16), (-4.19, -20.74), (-3.67, -24.5), (0.3, -23.85), (1.13, -26.73), (-4.0, -28.07), (-13.85, -27.56), (-23.55, -22.81), (-25.75, -21.73), (-25.25, -20.63), (-25.07, -19.13)]
GATEHOUSE = [(1.13, -26.73), (0.3, -23.85), (-0.45, -21.24), (2.95, -20.25), (5.59, -19.49), (6.72, -19.16), (7.56, -22.08), (8.3, -24.65), (4.3, -25.81)]
NW_GALLERY = [(23.77, -9.72), (24.87, -11.28), (10.34, -23.9), (8.3, -24.65), (7.56, -22.08), (10.22, -21.0), (11.21, -20.36)]

WALL_SOUTH = [(22.96, 26.12), (3.51, 28.07), (-3.73, 26.06), (-14.24, 22.06), (-16.91, 19.03), (-18.31, 21.57), (-21.82, 20.76), (-24.2, 17.87), (-23.0, 14.44), (-20.65, 13.52), (-21.11, 11.73)]
WALL_EAST = [(-25.67, 12.03), (-35.03, 6.39), (-35.97, 2.31), (-33.92, 0.65), (-31.99, -1.93), (-40.59, -7.74)]
WALL_NE = [(-40.59, -7.74), (-41.7, -8.78), (-33.14, -17.12)]
WALL_RETAIN = [(4.63, -10.8), (18.03, -9.81), (17.89, -7.88), (-9.63, -9.9), (-9.48, -11.84), (-4.82, -11.49), (4.63, -10.8)]

M = {}


def _signed_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return 0.5 * a


def _ccw(pts):
    pts = list(pts)
    if len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.05:
        pts = pts[:-1]
    if _signed_area(pts) < 0:
        pts.reverse()
    return pts


def add_quad(bm, v0, v1, v2, v3, mat_idx):
    try:
        f = bm.faces.new((v0, v1, v2, v3))
        f.material_index = mat_idx
        return f
    except ValueError:
        return None


def add_face(bm, verts, mat_idx):
    if len(verts) < 3:
        return None
    try:
        f = bm.faces.new(verts)
        f.material_index = mat_idx
        return f
    except ValueError:
        return None


def add_prism(bm, pts, z0, z1, m_side, m_top, scale_bot=1.0, scale_top=1.0, cap_top=True,
              scale_bot_y=None):
    pts = _ccw(pts)
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    sy0 = scale_bot if scale_bot_y is None else scale_bot_y
    bot = [bm.verts.new((cx + (p[0] - cx) * scale_bot, cy + (p[1] - cy) * sy0, z0)) for p in pts]
    top = [bm.verts.new((cx + (p[0] - cx) * scale_top, cy + (p[1] - cy) * scale_top, z1)) for p in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        add_quad(bm, bot[i], bot[j], top[j], top[i], m_side)
    if cap_top:
        add_face(bm, top, m_top)
    return bot, top


def add_local_box(bm, ox, oy, ux, uy, vx, vy, a0, a1, b0, b1, z0, z1, mi):
    corners = ((a0, b0), (a1, b0), (a1, b1), (a0, b1))
    low = [bm.verts.new((ox + ux * a + vx * b, oy + uy * a + vy * b, z0)) for a, b in corners]
    high = [bm.verts.new((ox + ux * a + vx * b, oy + uy * a + vy * b, z1)) for a, b in corners]
    for i in range(4):
        j = (i + 1) % 4
        add_quad(bm, low[i], low[j], high[j], high[i], mi)
    add_face(bm, high, mi)
    add_face(bm, list(reversed(low)), mi)


def add_hipped_block(bm, cx, cy, z0, zeave, zridge, w, l, yaw_rad, m_wall, m_roof,
                     overhang=0.45, ridge_ratio=0.58, gable=False):
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)

    def pt(lx, ly, lz):
        return bm.verts.new((cx + lx * c - ly * s, cy + lx * s + ly * c, lz))

    hw, hl = 0.5 * w, 0.5 * l
    wb = [pt(-hw, -hl, z0), pt(hw, -hl, z0), pt(hw, hl, z0), pt(-hw, hl, z0)]
    wt = [pt(-hw, -hl, zeave), pt(hw, -hl, zeave), pt(hw, hl, zeave), pt(-hw, hl, zeave)]
    for i in range(4):
        j = (i + 1) % 4
        add_quad(bm, wb[i], wb[j], wt[j], wt[i], m_wall)

    rw, rl = hw + overhang, hl + overhang
    e0, e1, e2, e3 = pt(-rw, -rl, zeave - 0.15), pt(rw, -rl, zeave - 0.15), pt(rw, rl, zeave - 0.15), pt(-rw, rl, zeave - 0.15)
    if w >= l:
        rr = rw if gable else rw * ridge_ratio
        r0, r1 = pt(-rr, 0.0, zridge), pt(rr, 0.0, zridge)
        add_quad(bm, e0, e1, r1, r0, m_roof)
        add_quad(bm, e2, e3, r0, r1, m_roof)
        add_face(bm, [e1, e2, r1], m_wall if gable else m_roof)
        add_face(bm, [e3, e0, r0], m_wall if gable else m_roof)
        # clay ridge cap
        r0b, r1b = pt(-rr, 0.0, zridge + 0.16), pt(rr, 0.0, zridge + 0.16)
        add_quad(bm, r0, r1, r1b, r0b, m_roof)
    else:
        rr = rl if gable else rl * ridge_ratio
        r0, r1 = pt(0.0, -rr, zridge), pt(0.0, rr, zridge)
        add_quad(bm, e1, e2, r1, r0, m_roof)
        add_quad(bm, e3, e0, r0, r1, m_roof)
        add_face(bm, [e0, e1, r0], m_wall if gable else m_roof)
        add_face(bm, [e2, e3, r1], m_wall if gable else m_roof)
        r0b, r1b = pt(0.0, -rr, zridge + 0.16), pt(0.0, rr, zridge + 0.16)
        add_quad(bm, r0, r1, r1b, r0b, m_roof)


def add_window(bm, cx, cy, yaw_rad, half_thick, lx, z, w, h, side,
               m_frame, m_glass, m_wood, lod, *, arched=False, shutter=True):
    """Recessed stone-framed window with glazing bars and timber shutters."""
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    ly = side * half_thick
    ox = cx + lx * c - ly * s
    oy = cy + lx * s + ly * c
    ux, uy = c, s
    vx, vy = side * (-s), side * c
    fr = 0.28
    # glazing plane just proud of the wall
    add_local_box(bm, ox, oy, ux, uy, vx, vy, -w / 2, w / 2, 0.02, 0.04, z, z + h, m_glass)
    # sill, jambs, head
    add_local_box(bm, ox, oy, ux, uy, vx, vy, -w / 2 - 0.18, w / 2 + 0.18, -0.02, fr,
                  z - 0.20, z, m_frame)
    add_local_box(bm, ox, oy, ux, uy, vx, vy, -w / 2 - 0.18, -w / 2, -0.02, fr, z, z + h, m_frame)
    add_local_box(bm, ox, oy, ux, uy, vx, vy, w / 2, w / 2 + 0.18, -0.02, fr, z, z + h, m_frame)
    if arched and lod < 2:
        seg = (5, 3)[lod]
        for i in range(seg):
            a0 = -w / 2 + w * i / seg
            a1 = -w / 2 + w * (i + 1) / seg
            mid = 0.5 * (a0 + a1)
            t = min(1.0, abs(mid) / (0.5 * w))
            ztop = z + h + 0.34 * math.sqrt(max(0.0, 1 - t * t))
            add_local_box(bm, ox, oy, ux, uy, vx, vy, a0, a1, -0.02, fr, z + h - 0.05, ztop + 0.1, m_frame)
    else:
        add_local_box(bm, ox, oy, ux, uy, vx, vy, -w / 2 - 0.18, w / 2 + 0.18, -0.02, fr,
                      z + h - 0.05, z + h + 0.24, m_frame)
    if lod == 0:
        # glazing mullion / transom
        add_local_box(bm, ox, oy, ux, uy, vx, vy, -0.05, 0.05, 0.04, 0.07, z + 0.05, z + h - 0.05, m_frame)
        add_local_box(bm, ox, oy, ux, uy, vx, vy, -w / 2 + 0.05, w / 2 - 0.05, 0.04, 0.07,
                      z + h * 0.60, z + h * 0.60 + 0.08, m_frame)
    if shutter and lod < 2:
        for sgn in (-1, 1):
            a0 = sgn * (w / 2 + 0.05) if sgn > 0 else -w / 2 - 0.58
            a1 = sgn * (w / 2 + 0.58) if sgn > 0 else -w / 2 - 0.05
            add_local_box(bm, ox, oy, ux, uy, vx, vy, a0, a1, 0.02, 0.10, z + 0.04, z + h - 0.04, m_wood)
            if lod == 0:
                for zz in (z + 0.12, z + h - 0.12):
                    add_local_box(bm, ox, oy, ux, uy, vx, vy, a0, a1, 0.10, 0.12, zz - 0.02, zz + 0.02, m_frame)


def add_wall_walk(bm, pts, z_top, m_parapet, m_merlon, lod, *, machicolation=False):
    """Crenellated parapet with embrasures and optional corbelled machicolation."""
    if len(pts) < 2:
        return
    # walk surface / parapet base
    sweep_wall(bm, pts, z_top - 0.35, z_top + 0.25, 1.8, m_parapet, m_parapet)
    if lod == 2:
        return
    total = 0.0
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy)
        if L < 0.3:
            continue
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        # merlons every ~1.7 m with an embrasure gap
        t = 0.45
        while t < L - 0.2:
            mx, my = x0 + ux * t, y0 + uy * t
            add_local_box(bm, mx, my, ux, uy, nx, ny, -0.52, 0.52, -0.42, 0.42,
                          z_top + 0.20, z_top + 1.05, m_merlon)
            t += 1.75
        if machicolation:
            t = 0.9
            while t < L - 0.2:
                mx, my = x0 + ux * t, y0 + uy * t
                add_local_box(bm, mx, my, ux, uy, nx, ny, -0.28, 0.28, 0.60, 1.05,
                              z_top - 1.15, z_top - 0.35, m_parapet)
                t += 1.9


def add_bartizan(bm, x, y, z_top, r, m_wall, m_roof, lod, *, out=(1.0, 0.0)):
    """Corbelled corner bartizan with conical terracotta cap."""
    ox = x - out[0] * 0.45
    oy = y - out[1] * 0.45
    segs = (12, 8, 6)[lod]
    add_frustum(bm, ox, oy, z_top - 1.7, z_top - 0.2, r * 0.42, r, segs, m_wall, cap_top=False)
    add_frustum(bm, ox, oy, z_top - 0.2, z_top + 2.6, r, r * 0.96, segs, m_wall, cap_top=True)
    add_frustum(bm, ox, oy, z_top + 2.5, z_top + 4.6, r * 1.10, 0.12, segs, m_roof, cap_top=True)
    if lod == 0:
        for a in (0.0, math.pi / 2, math.pi, -math.pi / 2):
            add_local_box(bm, ox, oy, -math.sin(a), math.cos(a), math.cos(a), math.sin(a),
                          -0.22, 0.22, 0.0, 0.06, z_top + 0.7, z_top + 1.9, M["glass"])


def add_chimney(bm, x, y, z0, h, m_wall, m_cap):
    add_local_box(bm, x, y, 1, 0, 0, 1, -0.55, 0.55, -0.55, 0.55, z0, z0 + h, m_wall)
    add_local_box(bm, x, y, 1, 0, 0, 1, -0.75, 0.75, -0.75, 0.75, z0 + h, z0 + h + 0.25, m_cap)


def add_dormer(bm, x, y, z, m_wall, m_roof, m_glass, lod, *, sgn=1.0):
    add_local_box(bm, x, y, 1, 0, 0, 1, -0.85, 0.85, -0.75, 0.75, z, z + 1.5, m_wall)
    add_local_box(bm, x, y + sgn * 0.72, 1, 0, 0, 1, -0.55, 0.55, 0.0, 0.06, z + 0.35, z + 1.25, m_glass)
    add_local_box(bm, x, y, 1, 0, 0, 1, -1.0, 1.0, -0.95, 0.95, z + 1.5, z + 1.75, m_roof)


def add_stepped_gable(bm, cx, cy, yaw_rad, half_span, z_eave, z_apex, thick, m_wall, m_cap, lod):
    """Stepped Renaissance gable in the plane normal to the wing's local X axis."""
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    ux, uy = -s, c          # span across the wing width (local Y)
    vx, vy = c, s           # wall normal (local X)
    n = (7, 5, 3)[lod]
    dy = 2.0 * half_span / n
    for i in range(n):
        a0 = -half_span + dy * i
        a1 = a0 + dy
        mid = 0.5 * (a0 + a1)
        ratio = 1.0 - min(1.0, abs(mid) / half_span)
        zt = z_eave + (z_apex - z_eave) * ratio
        add_local_box(bm, cx, cy, ux, uy, vx, vy, a0, a1, -thick / 2, thick / 2,
                      z_eave - 0.2, zt, m_wall)
        add_local_box(bm, cx, cy, ux, uy, vx, vy, a0, a1, -thick / 2 - 0.05, thick / 2 + 0.05,
                      zt, zt + 0.18, m_cap)


def add_windows_row(bm, cx, cy, yaw_rad, half_thick, span_start, span_end, z_list, count,
                    win_w, win_h, m_frame, m_glass, m_wood, lod, side=1.0, *, arched=False):
    for z in z_list:
        for i in range(count):
            t = (i + 0.5) / count
            lx = span_start + t * (span_end - span_start)
            add_window(bm, cx, cy, yaw_rad, half_thick, lx, z, win_w, win_h, side,
                       m_frame, m_glass, m_wood, lod, arched=arched)


def add_frustum(bm, cx, cy, z0, z1, r0, r1, segs, m_side, cap_top=True, m_top=None):
    if m_top is None:
        m_top = m_side
    bot, top = [], []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        bot.append(bm.verts.new((cx + r0 * ca, cy + r0 * sa, z0)))
        top.append(bm.verts.new((cx + r1 * ca, cy + r1 * sa, z1)))
    for i in range(segs):
        j = (i + 1) % segs
        add_quad(bm, bot[i], bot[j], top[j], top[i], m_side)
    if cap_top:
        add_face(bm, top, m_top)


def sweep_wall(bm, pts, z0, z1, thick, m_side, m_top):
    if len(pts) < 2:
        return
    ht = 0.5 * thick
    n = len(pts)
    norms = []
    for i in range(n):
        nx, ny = 0.0, 0.0
        if i > 0:
            dx, dy = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
            L = math.hypot(dx, dy)
            if L > 1e-3:
                nx += -dy / L; ny += dx / L
        if i < n - 1:
            dx, dy = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
            L = math.hypot(dx, dy)
            if L > 1e-3:
                nx += -dy / L; ny += dx / L
        L = math.hypot(nx, ny)
        norms.append((nx / L, ny / L) if L > 1e-3 else (0.0, 1.0))

    rings = []
    for (x, y), (nx, ny) in zip(pts, norms):
        lb = bm.verts.new((x - nx * ht, y - ny * ht, z0))
        rb = bm.verts.new((x + nx * ht, y + ny * ht, z0))
        rt = bm.verts.new((x + nx * ht, y + ny * ht, z1))
        lt = bm.verts.new((x - nx * ht, y - ny * ht, z1))
        rings.append((lb, rb, rt, lt))
    for i in range(n - 1):
        a, b = rings[i], rings[i + 1]
        add_quad(bm, a[1], b[1], b[2], a[2], m_side)
        add_quad(bm, b[0], a[0], a[3], b[3], m_side)
        add_quad(bm, a[3], a[2], b[2], b[3], m_top)
    add_face(bm, [rings[0][0], rings[0][1], rings[0][2], rings[0][3]], m_side)
    add_face(bm, [rings[-1][3], rings[-1][2], rings[-1][1], rings[-1][0]], m_side)


def build(mesh, lod):
    mats = [
        material("bled_plaster",    (0.40, 0.35, 0.27), roughness=0.84),  # 0 warm Alpine cream-ochre stucco
        material("bled_stone",      (0.22, 0.21, 0.185), roughness=0.90),  # 1 medieval grey-buff masonry walls
        material("karst_cliff",     (0.085, 0.085, 0.073), roughness=0.96),  # 2 sheer dark-grey Julian karst crag
        material("bled_terracotta", (0.40, 0.15, 0.08), roughness=0.74),  # 3 Alpine orange-red roof tiles
        material("courtyard_pave",  (0.22, 0.21, 0.18), roughness=0.92),  # 4 cobblestone courtyards
        material("window_dark",     (0.035, 0.035, 0.042), roughness=0.45),  # 5 shuttered/glazed openings
        material("timber_trim",     (0.20, 0.13, 0.08), roughness=0.86),  # 6 dark Alpine timber eaves/galleries
        material("stone_trim",      (0.33, 0.31, 0.275), roughness=0.88),  # 7 dressed window frames
        material("karst_mid",       (0.115, 0.114, 0.098), roughness=0.95),  # 8 karst strata lift
        material("karst_dark",      (0.060, 0.059, 0.051), roughness=0.97),  # 9 karst fissure band
        material("roof_dark",       (0.25, 0.095, 0.052), roughness=0.80),  # 10 shaded tile courses
        material("timber_dark",     (0.13, 0.085, 0.050), roughness=0.90),  # 11 shutters/gallery
        material("iron_dark",       (0.10, 0.10, 0.10), roughness=0.55, metallic=0.45),  # 12 iron
    ]
    global M
    M = {"glass": 5, "frame": 7, "wood": 11, "stone": 1, "plaster": 0, "roof": 3}

    bm = bmesh.new()
    m_plas, m_stone, m_cliff, m_roof, m_pave, m_glass, m_wood, m_frame, m_karst_mid, m_karst_dk, m_roof_dk, m_wood_dk, m_iron = range(13)

    # 1. Sheer flared Alpine karst cliff pedestal, stacked in strata courses
    def cliff_scale(z):
        return 1.06 + (1.03 - 1.06) * (z - CLIFF_BASE) / (-6.5 - CLIFF_BASE)

    strata = [
        (CLIFF_BASE, -32.0, m_cliff),
        (-32.0, -28.0, m_karst_mid),
        (-28.0, -24.0, m_cliff),
        (-24.0, -20.0, m_karst_dk),
        (-20.0, -16.0, m_cliff),
        (-16.0, -12.0, m_karst_mid),
        (-12.0, -9.0, m_cliff),
        (-9.0, -6.5, m_karst_dk),
    ]
    for z0, z1, mat in strata:
        add_prism(bm, OUTER_RING, z0, z1, mat, mat,
                  scale_bot=cliff_scale(z0), scale_top=cliff_scale(z1), cap_top=False)
    add_prism(bm, OUTER_RING, -6.5, 0.25, m_stone, m_pave, scale_bot=1.03, scale_top=1.01, cap_top=True)

    # Battered curtain buttresses rooted in the crag skirt
    if lod < 2:
        for k in range(0, len(OUTER_RING), 5):
            px, py = OUTER_RING[k]
            L = math.hypot(px, py) or 1.0
            nx, ny = px / L, py / L
            add_local_box(bm, px, py, -ny, nx, nx, ny, -1.15, 1.15, -0.2, 0.55,
                          -5.5, 2.6, m_stone)
            add_local_box(bm, px, py, -ny, nx, nx, ny, -1.30, 1.30, -0.2, 0.65,
                          2.6, 3.0, m_karst_dk)

    # 2. Stepped Upper Courtyard plateau (rel/18012750, z = +0.25 to +3.5 m)
    add_prism(bm, UPPER_COURT, 0.0, UPPER_Z, m_stone, m_pave, scale_bot=1.01, scale_top=1.00, cap_top=True)

    # 3. Main Residential Palas / Knight's Hall (rel/18012751)
    add_prism(bm, PALAS_RING, -12.0, UPPER_Z + 1.2, m_stone, m_stone, scale_bot=1.02, scale_top=1.00, cap_top=True)
    add_hipped_block(bm, 30.8, 12.5, -8.0, 15.2, 20.6, 26.8, 14.2, math.radians(78.0),
                     m_plas, m_roof, overhang=0.55, ridge_ratio=0.52)
    add_hipped_block(bm, 29.0, 22.5, -8.0, 13.6, 17.6, 18.2, 10.4, math.radians(4.0),
                     m_plas, m_roof, overhang=0.50, ridge_ratio=0.58)
    add_hipped_block(bm, 24.5, -2.5, -8.0, 11.4, 15.6, 17.5, 11.8, math.radians(-58.0),
                     m_plas, m_roof, overhang=0.45, ridge_ratio=0.55)
    if lod <= 1:
        add_windows_row(bm, 30.8, 12.5, math.radians(78.0), 7.1, -10.0, 10.0, [8.2, 12.0], 5, 1.3, 2.0, m_frame, m_glass, m_wood, lod, side=1.0)
        add_windows_row(bm, 30.8, 12.5, math.radians(78.0), 7.1, -10.0, 10.0, [8.2, 12.0], 5, 1.3, 2.0, m_frame, m_glass, m_wood, lod, side=-1.0)
        add_windows_row(bm, 29.0, 22.5, math.radians(4.0), 5.2, -6.5, 6.5, [7.8, 11.2], 4, 1.2, 1.9, m_frame, m_glass, m_wood, lod, side=1.0)
        add_windows_row(bm, 29.0, 22.5, math.radians(4.0), 5.2, -6.5, 6.5, [7.8, 11.2], 4, 1.2, 1.9, m_frame, m_glass, m_wood, lod, side=-1.0)
        add_windows_row(bm, 24.5, -2.5, math.radians(-58.0), 5.9, -8.0, 8.0, [7.6, 10.4], 4, 1.2, 1.9, m_frame, m_glass, m_wood, lod, side=1.0)
        # dormers on the Palas roof slope
        add_dormer(bm, 26.5, 18.5, 16.0, m_plas, m_roof, m_glass, lod)
        add_dormer(bm, 33.5, 6.8, 17.2, m_plas, m_roof, m_glass, lod, sgn=-1.0)
        add_chimney(bm, 34.6, 18.0, 18.4, 2.6, m_plas, m_roof_dk)
        add_chimney(bm, 27.4, 4.6, 15.6, 2.3, m_plas, m_roof_dk)

    # Timber gallery walk on the Palas courtyard side (local +Y, facing the upper court)
    if lod < 2:
        gyaw = math.radians(78.0)
        gc, gs = math.cos(gyaw), math.sin(gyaw)
        gvx, gvy = -gs, gc                 # outward normal toward the courtyard
        gox = 30.8 + gvx * 7.65
        goy = 12.5 + gvy * 7.65
        gx0, gx1 = -10.0, 10.0
        # deck
        add_local_box(bm, gox, goy, gc, gs, gvx, gvy, gx0, gx1, -0.55, 0.55, 6.6, 7.0, m_wood)
        for i in range(7):
            a = gx0 + (gx1 - gx0) * i / 6
            add_local_box(bm, gox, goy, gc, gs, gvx, gvy, a - 0.13, a + 0.13, -0.13, 0.13,
                          6.7, 9.6, m_wood)
        add_local_box(bm, gox, goy, gc, gs, gvx, gvy, gx0, gx1, -0.09, 0.09, 9.2, 9.55, m_wood)
        add_local_box(bm, gox, goy, gc, gs, gvx, gvy, gx0, gx1, -0.07, 0.07, 7.9, 8.15, m_wood)
        # lean-to pent roof over the gallery
        add_local_box(bm, gox, goy, gc, gs, gvx, gvy, gx0, gx1, -0.35, 1.0, 9.55, 9.95, m_roof_dk)

    # 4. Central Dividing Wing / Museum & Bishop's Wing (rel/18012752)
    add_prism(bm, CENTER_WING, -4.0, 3.8, m_stone, m_stone, scale_bot=1.01, scale_top=1.00, cap_top=True)
    add_hipped_block(bm, 5.5, 0.8, 2.8, 11.8, 16.4, 21.5, 9.6, math.radians(23.0),
                     m_plas, m_roof, overhang=0.45, ridge_ratio=0.62)
    add_hipped_block(bm, -11.5, 1.2, 0.0, 11.0, 15.4, 22.5, 9.4, math.radians(-26.0),
                     m_plas, m_roof, overhang=0.45, ridge_ratio=0.62)
    if lod == 0:
        add_windows_row(bm, 5.5, 0.8, math.radians(23.0), 4.8, -8.0, 8.0, [6.2, 9.5], 5, 1.1, 1.7, m_frame, m_glass, m_wood, lod, side=-1.0)
        add_windows_row(bm, -11.5, 1.2, math.radians(-26.0), 4.7, -8.5, 8.5, [5.6, 8.8], 5, 1.1, 1.7, m_frame, m_glass, m_wood, lod, side=-1.0)
        add_windows_row(bm, 5.5, 0.8, math.radians(23.0), 4.8, -8.0, 8.0, [6.2, 9.5], 5, 1.1, 1.7, m_frame, m_glass, m_wood, lod, side=1.0)
        add_windows_row(bm, -11.5, 1.2, math.radians(-26.0), 4.7, -8.5, 8.5, [5.6, 8.8], 5, 1.1, 1.7, m_frame, m_glass, m_wood, lod, side=-1.0)
        add_windows_row(bm, -11.5, 1.2, math.radians(-26.0), 4.7, -8.5, 8.5, [5.6, 8.8], 5, 1.1, 1.7, m_frame, m_glass, m_wood, lod, side=1.0)
        # end-face windows on both Bishop's-wing arms
        for ecx, ecy, eyaw, ehw, ehl, ebase in (
                (5.5, 0.8, math.radians(23.0), 10.75, 4.8, 5.6),
                (-11.5, 1.2, math.radians(-26.0), 11.25, 4.7, 5.0)):
            for sgn in (-1, 1):
                for sy in (-0.35, 0.35):
                    add_window(bm, ecx, ecy, eyaw + math.pi / 2, ehw, sy * ehl,
                               ebase, 1.0, 1.6, sgn, m_frame, m_glass, m_wood, lod)
        add_dormer(bm, 1.0, 4.5, 12.6, m_plas, m_roof, m_glass, lod, sgn=1.0)
        add_chimney(bm, -9.5, 3.0, 13.8, 2.2, m_plas, m_roof_dk)

    # 5. Cliff-Edge Chapel / Watch Pavilion with apse and bell-cote
    c_cx = sum(p[0] for p in CHAPEL_RING) / len(CHAPEL_RING)
    c_cy = sum(p[1] for p in CHAPEL_RING) / len(CHAPEL_RING)
    add_prism(bm, CHAPEL_RING, 0.0, UPPER_Z + 0.5, m_stone, m_stone, scale_bot=1.02, scale_top=1.00, cap_top=True)
    add_hipped_block(bm, c_cx, c_cy, UPPER_Z, 11.6, 17.8, 8.6, 7.6, math.radians(22.0),
                     m_plas, m_roof, overhang=0.55, ridge_ratio=0.14)
    if lod <= 1:
        add_windows_row(bm, c_cx, c_cy, math.radians(22.0), 3.8, -2.8, 2.8, [8.0], 2, 1.0, 2.2, m_frame, m_glass, m_wood, lod, side=1.0, arched=True)
        add_windows_row(bm, c_cx, c_cy, math.radians(22.0), 3.8, -2.8, 2.8, [8.0], 2, 1.0, 2.2, m_frame, m_glass, m_wood, lod, side=-1.0, arched=True)
        # gothic apse on the south end
        add_frustum(bm, c_cx, c_cy - 3.6, UPPER_Z, 9.4, 1.9, 1.9, (12, 8)[min(lod, 1)], m_stone, cap_top=False)
        add_frustum(bm, c_cx, c_cy - 3.6, 9.4, 10.6, 1.95, 0.2, (12, 8)[min(lod, 1)], m_roof, cap_top=True)
        add_window(bm, c_cx, c_cy - 3.6, 0.0, 1.85, 0.0, 3.9, 0.9, 2.4, -1.0,
                   m_frame, m_glass, m_wood, lod, arched=True, shutter=False)
        # short-end elevation windows
        for sgn in (-1, 1):
            add_window(bm, c_cx, c_cy, math.radians(22.0) + math.pi / 2, 4.3, 0.0, 7.6, 0.9, 1.8, sgn,
                       m_frame, m_glass, m_wood, lod, arched=True)
        # bell-cote on the chapel ridge
        add_local_box(bm, c_cx, c_cy, 1, 0, 0, 1, -0.85, 0.85, -0.45, 0.45, 16.8, 19.6, m_plas)
        add_local_box(bm, c_cx, c_cy, 1, 0, 0, 1, -0.42, 0.42, -0.48, 0.48, 17.5, 18.9, m_glass)
        add_local_box(bm, c_cx, c_cy, 1, 0, 0, 1, -1.05, 1.05, -0.60, 0.60, 19.6, 20.0, m_roof)
        add_local_box(bm, c_cx, c_cy, 1, 0, 0, 1, -0.10, 0.10, -0.55, 0.55, 19.95, 21.1, m_roof_dk)
        if lod == 0:
            add_local_box(bm, c_cx, c_cy, 1, 0, 0, 1, -0.18, 0.18, -0.10, 0.10, 18.0, 18.7, m_iron)

    # 6. Round Romanesque NE Watchtower (rel/18012746)
    rt_cx = sum(p[0] for p in ROUND_TOWER) / len(ROUND_TOWER)
    rt_cy = sum(p[1] for p in ROUND_TOWER) / len(ROUND_TOWER)
    segs = (18, 12, 8)[lod]
    add_frustum(bm, rt_cx, rt_cy, -18.0, 2.5, 4.9, 4.4, segs, m_stone, cap_top=False)
    add_frustum(bm, rt_cx, rt_cy, 2.5, 11.2, 4.4, 4.3, segs, m_plas, cap_top=True, m_top=m_wood)
    add_frustum(bm, rt_cx, rt_cy, 10.9, 17.2, 4.85, 0.25, segs, m_roof, cap_top=True)
    if lod < 2:
        for ang in (-0.9, 0.0, 0.9, math.pi):
            add_window(bm, rt_cx, rt_cy, ang + math.pi / 2, 4.33, 0.0, 4.2, 0.7, 1.4, -1.0,
                       m_frame, m_glass, m_wood, lod, shutter=False)

    # 7. North Printing Works / Wine Cellar Gallery Wing
    add_prism(bm, NORTH_WING, -14.0, 2.2, m_stone, m_stone, scale_bot=1.02, scale_top=1.00, cap_top=True)
    add_hipped_block(bm, -13.5, -22.5, -8.0, 8.6, 12.6, 24.5, 8.8, math.radians(-14.0),
                     m_plas, m_roof, overhang=0.45, ridge_ratio=0.65)
    if lod == 0:
        add_windows_row(bm, -13.5, -22.5, math.radians(-14.0), 4.4, -9.5, 9.5, [5.4], 5, 1.1, 1.6, m_frame, m_glass, m_wood, lod, side=1.0)
        add_windows_row(bm, -13.5, -22.5, math.radians(-14.0), 4.4, -9.0, 9.0, [5.4], 5, 1.0, 1.5, m_frame, m_glass, m_wood, lod, side=-1.0)
        add_dormer(bm, -16.0, -24.0, 10.4, m_plas, m_roof, m_glass, lod, sgn=-1.0)
        add_chimney(bm, -8.0, -22.0, 11.2, 2.2, m_plas, m_roof_dk)
    # stepped Renaissance gable on the Palas lake-facing south arm
    if lod < 2:
        pyaw = math.radians(4.0)
        pc, ps = math.cos(pyaw), math.sin(pyaw)
        gx = 29.0 + pc * -8.9
        gy = 22.5 + ps * -8.9
        add_stepped_gable(bm, gx, gy, pyaw, 5.2, 13.6, 17.6, 0.9, m_plas, m_frame, lod)

    # 8. Square Entrance Gatehouse Tower with arched portal
    gh_cx = sum(p[0] for p in GATEHOUSE) / len(GATEHOUSE)
    gh_cy = sum(p[1] for p in GATEHOUSE) / len(GATEHOUSE)
    add_prism(bm, GATEHOUSE, -14.0, 2.5, m_stone, m_stone, scale_bot=1.02, scale_top=1.00, cap_top=True)
    add_hipped_block(bm, gh_cx, gh_cy, -8.0, 12.4, 17.2, 8.2, 7.4, math.radians(17.0),
                     m_plas, m_roof, overhang=0.50, ridge_ratio=0.18)
    if lod <= 1:
        # arched entrance portal on the lower-courtyard (north) face
        gyaw = math.radians(17.0)
        gc, gs = math.cos(gyaw), math.sin(gyaw)
        gvx, gvy = -gs, gc
        gx = gh_cx + gvx * 3.75
        gy = gh_cy + gvy * 3.75
        add_local_box(bm, gx, gy, gc, gs, gvx, gvy, -1.15, 1.15, 0.0, 0.06, 0.0, 3.6, m_glass)
        add_local_box(bm, gx, gy, gc, gs, gvx, gvy, -1.5, -1.15, 0.0, 0.30, 0.0, 3.7, m_frame)
        add_local_box(bm, gx, gy, gc, gs, gvx, gvy, 1.15, 1.5, 0.0, 0.30, 0.0, 3.7, m_frame)
        for i in range(7):
            a0 = -1.5 + 3.0 * i / 7
            a1 = -1.5 + 3.0 * (i + 1) / 7
            mid = 0.5 * (a0 + a1)
            zt = 3.6 + 0.55 * math.sqrt(max(0.0, 1.0 - (mid / 1.5) ** 2))
            add_local_box(bm, gx, gy, gc, gs, gvx, gvy, a0, a1, 0.0, 0.30, 3.55, zt + 0.10, m_frame)
        add_chimney(bm, gh_cx, gh_cy, 13.5, 2.2, m_plas, m_roof_dk)

    # 9. NW Covered Rampart Gallery
    add_prism(bm, NW_GALLERY, -12.0, 4.2, m_stone, m_stone, scale_bot=1.02, scale_top=1.00, cap_top=True)
    add_hipped_block(bm, 15.8, -17.4, -6.0, 7.6, 10.2, 20.5, 4.6, math.radians(40.0),
                     m_wood, m_roof, overhang=0.35, ridge_ratio=0.72)

    # 10. Lakefront & East Battered Curtain Walls + crenellated wall walks
    sweep_wall(bm, WALL_SOUTH, -6.0, UPPER_Z + 2.4, 1.8, m_stone, m_stone)
    sweep_wall(bm, WALL_EAST, -6.0, 3.6, 1.8, m_stone, m_stone)
    sweep_wall(bm, WALL_NE, -6.0, 3.8, 1.8, m_stone, m_stone)
    if lod <= 1:
        sweep_wall(bm, WALL_RETAIN, 0.0, 2.2, 1.2, m_stone, m_stone)
    add_wall_walk(bm, WALL_SOUTH, UPPER_Z + 2.4, m_stone, m_stone, lod, machicolation=True)
    add_wall_walk(bm, WALL_EAST, 3.6, m_stone, m_stone, lod, machicolation=True)
    add_wall_walk(bm, WALL_NE, 3.8, m_stone, m_stone, lod, machicolation=True)

    # Corner bartizans on the lakefront curtain
    if lod <= 1:
        add_bartizan(bm, -20.65, 13.52, UPPER_Z + 2.6, 1.20, m_plas, m_roof, lod, out=(-0.7, 0.7))
        add_bartizan(bm, 3.51, 28.07, UPPER_Z + 2.6, 1.25, m_plas, m_roof, lod, out=(0.0, 1.0))
        add_bartizan(bm, -35.97, 2.31, 3.8, 1.10, m_plas, m_roof, lod, out=(-1.0, 0.0))

    # 11. Lower-courtyard wellhead with timber winch frame
    if lod < 2:
        wcx, wcy = 2.5, -12.0
        segs_w = (12, 8)[lod]
        add_frustum(bm, wcx, wcy, 0.0, 0.55, 1.15, 1.10, segs_w, m_stone, cap_top=False)
        add_frustum(bm, wcx, wcy, 0.55, 0.95, 0.95, 0.95, segs_w, m_frame, cap_top=False)
        for sx in (-0.9, 0.9):
            add_local_box(bm, wcx + sx, wcy, 1, 0, 0, 1, -0.10, 0.10, -0.10, 0.10, 0.0, 2.1, m_wood)
        add_local_box(bm, wcx, wcy, 1, 0, 0, 1, -1.15, 1.15, -0.09, 0.09, 2.05, 2.20, m_wood)
        add_local_box(bm, wcx, wcy, 1, 0, 0, 1, -1.35, 1.35, -0.55, 0.55, 2.20, 2.45, m_roof_dk)
        add_local_box(bm, wcx, wcy, 1, 0, 0, 1, -0.06, 0.06, -0.06, 0.06, 0.9, 1.9, m_iron)
        add_local_box(bm, wcx, wcy, 1, 0, 0, 1, -0.28, 0.28, -0.12, 0.12, 1.75, 2.05, m_glass)

    # 12. A small timber gallery / rampart shelter on the lower east wall
    if lod == 0:
        add_local_box(bm, -3.5, -9.8, 1, 0, 0, 1, -4.5, 4.5, -0.55, 0.55, 2.2, 2.6, m_wood)
        for px in (-8.0, -6.5, -5.0, -3.5, -2.0, 0.5, 1.0):
            add_local_box(bm, px, -9.3, 1, 0, 0, 1, -0.10, 0.10, -0.10, 0.10, 2.5, 4.1, m_wood)
        add_local_box(bm, -3.5, -9.3, 1, 0, 0, 1, -4.6, 4.6, -0.08, 0.08, 3.75, 3.92, m_wood)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    verts = [(v.co.x, v.co.y, v.co.z) for v in bm.verts]
    by_mat = [[] for _ in mats]
    for f in bm.faces:
        if len(f.verts) >= 3:
            by_mat[f.material_index].append(tuple(v.index for v in f.verts))
    start = len(mesh.verts)
    mesh.verts.extend(verts)
    for mi, faces in enumerate(by_mat):
        if faces:
            mesh.add_faces(start, faces, mats[mi])
    bm.free()


if __name__ == "__main__":
    export("bled-castle", SIZE, build, grade=(0.0, 0.0))
