"""Bled Castle (Blejski grad / Burg Veldes) — mid-1944 state (spec 0010 R25).

Medieval cliff-top fortress perched 130 m above Lake Bled (first mentioned 1004;
present Romanesque/Gothic/Renaissance two-courtyard layout 11th–17th centuries),
mapped to pinned OSM relation/18012745 (slovenia-261204.osm.pbf; 83.395 x 56.141 m,
grid bearing 289.9439 deg, H0 = 557.53 m MSL on
europe-30m-tiles-1944, ground_fit = "max_skirt").

Architecture modelled directly from Slovenian GURS/OSM member polygons:
  - Sheer flared pale-grey Alpine karst cliff pedestal (-26 m to grade) and
    battered stone retaining terraces stepping up from the Lower Courtyard
    (rel/18012753, z = 0 m) to the Upper Courtyard (rel/18012750, z = +3.5 m).
  - Upper Courtyard: tall 3-storey Main Residential Palas / Knight's Hall
    (rel/18012751) with steep half-hipped terracotta roof, central bent
    Bishop's / Museum wing (rel/18012752) with twin pitched terracotta roofs,
    and cliff-edge Chapel / Watch Pavilion (way/1293737593) with steep
    pyramidal-hipped terracotta roof.
  - Lower Courtyard: Round Romanesque Corner Watchtower (rel/18012746) with
    conical terracotta roof, North Printing/Gallery wing (rel/18012749),
    square Entrance Gatehouse Tower (rel/18012748), NW covered rampart gallery
    (rel/18012747), and battered stone lakefront curtain walls (ways 390061162,
    1313596359, 1313596361, 1313596363).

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
CLIFF_BASE = -26.0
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


def add_prism(bm, pts, z0, z1, m_side, m_top, scale_bot=1.0, scale_top=1.0, cap_top=True):
    pts = _ccw(pts)
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    bot = [bm.verts.new((cx + (p[0] - cx) * scale_bot, cy + (p[1] - cy) * scale_bot, z0)) for p in pts]
    top = [bm.verts.new((cx + (p[0] - cx) * scale_top, cy + (p[1] - cy) * scale_top, z1)) for p in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        add_quad(bm, bot[i], bot[j], top[j], top[i], m_side)
    if cap_top:
        add_face(bm, top, m_top)
    return bot, top


def add_hipped_block(bm, cx, cy, z0, zeave, zridge, w, l, yaw_rad, m_wall, m_roof,
                     overhang=0.45, ridge_ratio=0.58, gable=False):
    """Add a rectangular wing block with a pitched hipped or gable terracotta roof."""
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
    # Ridge runs along local X (length w >= l) or local Y (l > w)
    if w >= l:
        rr = rw if gable else rw * ridge_ratio
        r0, r1 = pt(-rr, 0.0, zridge), pt(rr, 0.0, zridge)
        add_quad(bm, e0, e1, r1, r0, m_roof)
        add_quad(bm, e2, e3, r0, r1, m_roof)
        add_face(bm, [e1, e2, r1], m_wall if gable else m_roof)
        add_face(bm, [e3, e0, r0], m_wall if gable else m_roof)
    else:
        rr = rl if gable else rl * ridge_ratio
        r0, r1 = pt(0.0, -rr, zridge), pt(0.0, rr, zridge)
        add_quad(bm, e1, e2, r1, r0, m_roof)
        add_quad(bm, e3, e0, r0, r1, m_roof)
        add_face(bm, [e0, e1, r0], m_wall if gable else m_roof)
        add_face(bm, [e2, e3, r1], m_wall if gable else m_roof)


def add_windows_row(bm, cx, cy, yaw_rad, half_thick, span_start, span_end, z_list, count,
                    win_w, win_h, m_win, side=1.0):
    """Place recessed dark rectangular window panes along one facade (side=+1 or -1 in local Y)."""
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    ly = side * (half_thick + 0.06)
    for z in z_list:
        for i in range(count):
            t = (i + 0.5) / count
            lx = span_start + t * (span_end - span_start)
            x0, x1 = lx - 0.5 * win_w, lx + 0.5 * win_w
            z0, z1 = z - 0.5 * win_h, z + 0.5 * win_h
            def pt(ax, az):
                return bm.verts.new((cx + ax * c - ly * s, cy + ax * s + ly * c, az))
            v0, v1, v2, v3 = pt(x0, z0), pt(x1, z0), pt(x1, z1), pt(x0, z1)
            if side > 0:
                add_quad(bm, v1, v0, v3, v2, m_win)
            else:
                add_quad(bm, v0, v1, v2, v3, m_win)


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
        material("bled_plaster",    (0.56, 0.51, 0.41), roughness=0.84),  # 0 warm Alpine cream-ochre stucco
        material("bled_stone",      (0.36, 0.35, 0.31), roughness=0.90),  # 1 medieval grey-buff masonry walls
        material("karst_cliff",     (0.28, 0.28, 0.25), roughness=0.95),  # 2 sheer pale-grey Julian karst crag
        material("bled_terracotta", (0.46, 0.17, 0.09), roughness=0.74),  # 3 Alpine orange-red roof tiles
        material("courtyard_pave",  (0.32, 0.31, 0.27), roughness=0.92),  # 4 cobblestone courtyards
        material("window_dark",     (0.08, 0.08, 0.09), roughness=0.45),  # 5 shuttered/glazed openings
        material("timber_trim",     (0.20, 0.13, 0.08), roughness=0.86),  # 6 dark Alpine timber eaves/galleries
    ]
    bm = bmesh.new()
    m_plas, m_stone, m_cliff, m_roof, m_pave, m_win, m_wood = range(7)

    # 1. Sheer flared Alpine karst cliff pedestal & Lower Courtyard retaining terrace
    # Covers max_skirt cleanly down to -26 m (1.038 flare > runtime vertical skirt) while keeping plan IoU > 0.90
    add_prism(bm, OUTER_RING, CLIFF_BASE, -6.5, m_cliff, m_cliff, scale_bot=1.04, scale_top=1.02, cap_top=False)
    add_prism(bm, OUTER_RING, -6.5, 0.25, m_stone, m_pave, scale_bot=1.02, scale_top=1.00, cap_top=True)

    # 2. Stepped Upper Courtyard plateau (rel/18012750, z = +0.25 to +3.5 m)
    add_prism(bm, UPPER_COURT, 0.0, UPPER_Z, m_stone, m_pave, scale_bot=1.01, scale_top=1.00, cap_top=True)

    # 3. Main Residential Palas / Knight's Hall (rel/18012751 — exact polygon base + twin pitched wing blocks)
    # Stone cellar + lower terrace conforming to exact OSM footprint
    add_prism(bm, PALAS_RING, -12.0, UPPER_Z + 1.2, m_stone, m_stone, scale_bot=1.02, scale_top=1.00, cap_top=True)
    # Main W/NW 3-storey Palas wing (tallest mass on left of ref_1.jpg)
    add_hipped_block(bm, 30.8, 12.5, -8.0, 15.2, 20.6, 26.8, 14.2, math.radians(78.0),
                     m_plas, m_roof, overhang=0.55, ridge_ratio=0.52)
    # Southern cliff-facing gable/hipped Palas arm (extending along +Y/+X corner)
    add_hipped_block(bm, 29.0, 22.5, -8.0, 13.6, 17.6, 18.2, 10.4, math.radians(4.0),
                     m_plas, m_roof, overhang=0.50, ridge_ratio=0.58)
    # Lower northern Palas wing connecting down toward NW rampart gallery
    add_hipped_block(bm, 24.5, -2.5, -8.0, 11.4, 15.6, 17.5, 11.8, math.radians(-58.0),
                     m_plas, m_roof, overhang=0.45, ridge_ratio=0.55)
    if lod <= 1:
        # Renaissance window rows on Palas lake-facing, outer W, & courtyard facades
        add_windows_row(bm, 30.8, 12.5, math.radians(78.0), 7.1, -10.0, 10.0, [8.2, 12.0], 5, 1.3, 2.0, m_win, side=1.0)
        add_windows_row(bm, 30.8, 12.5, math.radians(78.0), 7.1, -10.0, 10.0, [8.2, 12.0], 5, 1.3, 2.0, m_win, side=-1.0)
        add_windows_row(bm, 29.0, 22.5, math.radians(4.0), 5.2, -6.5, 6.5, [7.8, 11.2], 4, 1.2, 1.9, m_win, side=1.0)

    # 4. Central Dividing Wing / Museum & Bishop's Wing (rel/18012752 — bent chevron)
    add_prism(bm, CENTER_WING, -4.0, 3.8, m_stone, m_stone, scale_bot=1.01, scale_top=1.00, cap_top=True)
    # West arm (towards Palas)
    add_hipped_block(bm, 5.5, 0.8, 2.8, 11.8, 16.4, 21.5, 9.6, math.radians(23.0),
                     m_plas, m_roof, overhang=0.45, ridge_ratio=0.62)
    # East arm (towards east terrace)
    add_hipped_block(bm, -11.5, 1.2, 0.0, 11.0, 15.4, 22.5, 9.4, math.radians(-26.0),
                     m_plas, m_roof, overhang=0.45, ridge_ratio=0.62)
    if lod == 0:
        add_windows_row(bm, 5.5, 0.8, math.radians(23.0), 4.8, -8.0, 8.0, [6.2, 9.5], 5, 1.1, 1.7, m_win, side=-1.0)
        add_windows_row(bm, -11.5, 1.2, math.radians(-26.0), 4.7, -8.5, 8.5, [5.6, 8.8], 5, 1.1, 1.7, m_win, side=-1.0)

    # 5. Cliff-Edge Chapel / Watch Pavilion (way/1293737593 — iconic pointed red peak on south cliff rim)
    c_cx = sum(p[0] for p in CHAPEL_RING) / len(CHAPEL_RING)
    c_cy = sum(p[1] for p in CHAPEL_RING) / len(CHAPEL_RING)
    add_prism(bm, CHAPEL_RING, 0.0, UPPER_Z + 0.5, m_stone, m_stone, scale_bot=1.02, scale_top=1.00, cap_top=True)
    add_hipped_block(bm, c_cx, c_cy, UPPER_Z, 11.6, 17.8, 8.6, 7.6, math.radians(22.0),
                     m_plas, m_roof, overhang=0.55, ridge_ratio=0.14)  # steep near-pyramidal peak!
    if lod <= 1:
        add_windows_row(bm, c_cx, c_cy, math.radians(22.0), 3.8, -2.8, 2.8, [8.0], 2, 1.0, 2.2, m_win, side=1.0)

    # 6. Round Romanesque NE Watchtower (rel/18012746 — conical red roof)
    rt_cx = sum(p[0] for p in ROUND_TOWER) / len(ROUND_TOWER)
    rt_cy = sum(p[1] for p in ROUND_TOWER) / len(ROUND_TOWER)
    segs = (18, 12, 8)[lod]
    add_frustum(bm, rt_cx, rt_cy, -18.0, 2.5, 4.9, 4.4, segs, m_stone, cap_top=False)
    add_frustum(bm, rt_cx, rt_cy, 2.5, 11.2, 4.4, 4.3, segs, m_plas, cap_top=True, m_top=m_wood)
    add_frustum(bm, rt_cx, rt_cy, 10.9, 17.2, 4.85, 0.25, segs, m_roof, cap_top=True)

    # 7. North Printing Works / Wine Cellar Gallery Wing (rel/18012749)
    add_prism(bm, NORTH_WING, -14.0, 2.2, m_stone, m_stone, scale_bot=1.02, scale_top=1.00, cap_top=True)
    add_hipped_block(bm, -13.5, -22.5, -8.0, 8.6, 12.6, 24.5, 8.8, math.radians(-14.0),
                     m_plas, m_roof, overhang=0.45, ridge_ratio=0.65)
    if lod == 0:
        add_windows_row(bm, -13.5, -22.5, math.radians(-14.0), 4.4, -9.5, 9.5, [5.4], 5, 1.1, 1.6, m_win, side=1.0)
        add_windows_row(bm, -13.5, -22.5, math.radians(-14.0), 4.4, -9.0, 9.0, [5.4], 5, 1.0, 1.5, m_win, side=-1.0)

    # 8. Square Entrance Gatehouse Tower (rel/18012748)
    gh_cx = sum(p[0] for p in GATEHOUSE) / len(GATEHOUSE)
    gh_cy = sum(p[1] for p in GATEHOUSE) / len(GATEHOUSE)
    add_prism(bm, GATEHOUSE, -14.0, 2.5, m_stone, m_stone, scale_bot=1.02, scale_top=1.00, cap_top=True)
    add_hipped_block(bm, gh_cx, gh_cy, -8.0, 12.4, 17.2, 8.2, 7.4, math.radians(17.0),
                     m_plas, m_roof, overhang=0.50, ridge_ratio=0.18)
    # Dark arched entrance portal on N outer side
    if lod <= 1:
        add_windows_row(bm, gh_cx, gh_cy, math.radians(17.0), 3.7, -1.5, 1.5, [2.2], 1, 2.4, 3.6, m_win, side=-1.0)

    # 9. NW Covered Rampart Gallery (rel/18012747)
    add_prism(bm, NW_GALLERY, -12.0, 4.2, m_stone, m_stone, scale_bot=1.02, scale_top=1.00, cap_top=True)
    add_hipped_block(bm, 15.8, -17.4, -6.0, 7.6, 10.2, 20.5, 4.6, math.radians(40.0),
                     m_wood, m_roof, overhang=0.35, ridge_ratio=0.72)

    # 10. Lakefront & East Battered Curtain Walls + Parapets (OSM wall chains)
    sweep_wall(bm, WALL_SOUTH, -6.0, UPPER_Z + 2.4, 1.8, m_stone, m_stone)
    sweep_wall(bm, WALL_EAST, -6.0, 3.6, 1.8, m_stone, m_stone)
    sweep_wall(bm, WALL_NE, -6.0, 3.8, 1.8, m_stone, m_stone)
    if lod <= 1:
        # Interior ramp retaining wall in lower courtyard
        sweep_wall(bm, WALL_RETAIN, 0.0, 2.2, 1.2, m_stone, m_stone)
        # Small lakefront bastion turret on SE cliff projection (-20, 18)
        add_frustum(bm, -21.5, 17.5, -10.0, UPPER_Z + 3.4, 3.6, 3.4, 10, m_stone, cap_top=True)
        add_frustum(bm, -21.5, 17.5, UPPER_Z + 3.2, UPPER_Z + 6.4, 3.7, 0.25, 10, m_roof, cap_top=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    verts = [(v.co.x - 1.262, v.co.y - 0.851, v.co.z) for v in bm.verts]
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
