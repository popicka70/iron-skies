"""Dubrovnik City Walls, Minčeta Tower & Fort Lovrijenac — mid-1944 state (spec 0010 R25).

UNESCO-listed fortified circuit of the Republic of Ragusa (13th–17th centuries),
complete ~1,940 m limestone rampart ring enclosing Dubrovnik Old Town, anchored
on Minčeta Tower (way/172454061, 35.184 x 34.943 m, grid bearing 87.2183 deg,
H0 = 36.16 m MSL on dinarides-1944, replace_generic = false so Dubrovnik's
terracotta-roofed old-town fabric inside the walls survives intact).

Architecture modelled:
  - Minčeta Tower (1319; reconstructed 1461–64 by Michelozzo and Juraj Dalmatinac):
    lower battered scarp with triangular glacis buttresses, wide lower cylindrical
    artillery drum with twin torus cordons, square cannon embrasures and domed
    sentry bartizans, tall upper cylindrical tower crowned with overhanging Gothic
    machicolated corbels, crenellations (no flags), and city-side stair turret.
  - Full terrain-following double landward curtain (main wall + lower outer
    forewall / predziđe with semicircular artillery bastions) and sheer seaward
    cliff curtain + Old Port harbour walls traced directly from OSM relation/2294262
    at local dinarides-1944 elevations with deep -43 m subsea/cliff footings.
  - Fort Bokar (way/172456340, cylindrical sea-cliff casemate guarding Pile Gate),
    Fort Sv. Ivan / St John (way/843280380, curved harbour bastion with terracotta
    garrison roof), Fort Revelin (way/172461166, detached eastern fortress guarding
    Ploče Gate), Fort Sv. Margarita (way/668103696, southern cliff bastion),
    Kaše harbour breakwater (way/37407537, 1484), and Fort Lovrijenac
    (way/165354386, detached triangular three-tier fortress atop its sheer
    Adriatic karst sea-cliff west of Pile Gate).
  - Ten intermediate curtain towers (St Luke's Tower, Pile & Ploče gatehouses,
    Puncijela, Sv. Barbara, Sv. Spasitelj, Sv. Jakov, Mrtvo zvono, Kalarinja).

1944 state decision:
  - Dubrovnik was occupied by Italian (1941–43) and German (1943–44) forces and
    liberated by Yugoslav Partisans in October 1944 without heavy aerial bombing;
    the entire 16th-century circuit, all forts, and Kaše breakwater stood intact
    in mid-1944 (pre-1991 shelling). Plain stone parapets with no flags or banners.
"""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (35.184, 34.943)  # Anchor: Minčeta Tower way/172454061
TOWN_CENTER = (110.0, -220.0)
SEA_FOOTING = -43.5      # ~7 m below Adriatic sea level (-36.16 m local)

# Simplified OSM relation/2294262 wall chains in Minčeta local frame (x, y, dz_from_H0)
CHAINS = {
    'L00': [[-131.9, -263.6, -22.9], [-121.6, -231.6, -22.3]],
    'L01': [[-103.2, -174.8, -24.2], [-116.5, -217.2, -22.8]],
    'L02': [[-110.6, -219.0, -22.2], [-116.5, -217.2, -22.8], [-124.4, -230.6, -22.8], [-116.1, -233.5, -21.4], [-127.4, -264.7, -21.6], [-150.0, -261.5, -27.9], [-159.1, -267.4, -29.5], [-158.9, -276.2, -30.5], [-151.9, -281.5, -30.3], [-144.9, -280.4, -28.2], [-133.3, -282.6, -24.7], [-127.5, -287.1, -23.3], [-112.7, -284.2, -18.2], [-75.9, -328.6, -11.1], [-72.2, -340.4, -12.8], [-66.2, -350.6, -13.4], [-60.4, -374.4, -17.6], [-62.6, -382.3, -20.8], [-57.1, -393.0, -23.0], [-15.6, -413.8, -24.3], [8.8, -431.1, -28.8], [12.8, -438.7, -30.1], [18.4, -433.0, -29.4], [50.8, -426.5, -28.9], [77.9, -434.1, -29.9], [97.4, -433.9, -29.9], [146.8, -442.4, -31.7], [153.9, -447.4, -32.6], [162.7, -446.9, -33.1], [186.6, -455.7, -34.8], [200.3, -452.9, -35.0], [199.5, -443.3, -34.6], [202.7, -432.7, -34.0], [210.8, -420.7, -32.3], [224.5, -419.1, -32.6], [243.9, -423.5, -33.9], [269.6, -412.1, -34.2], [271.5, -417.9, -34.6], [290.5, -411.6, -35.4], [306.6, -394.5, -35.5], [349.1, -361.6, -35.0], [356.8, -365.9, -35.3], [373.7, -363.8, -35.6], [378.9, -349.3, -35.5], [370.3, -334.7, -34.7], [408.8, -298.1, -35.4], [424.8, -297.5, -35.7], [424.9, -281.4, -35.5], [412.8, -268.9, -35.0], [411.8, -261.7, -34.9], [415.2, -255.3, -34.9], [416.2, -247.9, -34.8], [414.6, -239.5, -34.7], [409.0, -233.2, -34.6], [395.0, -229.7, -33.9], [388.2, -266.4, -33.4], [334.2, -268.2, -28.6], [282.8, -285.2, -23.9], [273.4, -251.0, -27.6], [288.7, -243.7, -28.6], [279.3, -179.9, -33.8], [245.5, -185.2, -31.3], [244.8, -145.5, -31.6], [259.7, -131.3, -33.1], [267.6, -130.8, -33.5], [293.6, -97.3, -34.2]],
    'L04': [[-17.0, -5.6, -1.1], [-32.2, -28.1, -5.0], [-32.4, -38.5, -7.1], [-42.5, -40.4, -8.1], [-47.8, -50.2, -10.6], [-43.4, -59.9, -12.0], [-52.5, -92.0, -17.8], [-61.3, -94.3, -18.8], [-80.0, -138.2, -23.0], [-93.4, -141.4, -23.6], [-100.5, -148.3, -24.1], [-104.3, -163.2, -24.4], [-107.4, -168.4, -24.6], [-103.2, -174.8, -24.2], [-97.9, -172.7, -24.1]],
    'L05': [[-67.6, -162.0, -22.9], [-63.6, -153.4, -22.6], [-61.1, -140.2, -22.2], [-23.1, -48.1, -8.6], [-16.3, -41.6, -7.0], [-3.2, -19.2, -2.2], [11.9, -15.6, -1.2], [66.6, -35.3, -5.0], [78.7, -38.1, -6.4], [117.6, -59.4, -11.7], [163.5, -75.7, -17.0], [164.6, -69.3, -16.5], [172.2, -68.7, -17.4], [195.4, -69.9, -20.7], [207.8, -67.8, -22.1], [211.1, -73.3, -23.2], [218.2, -67.4, -23.4], [253.4, -56.3, -26.6], [267.0, -53.2, -27.6], [280.1, -52.7, -28.7], [282.7, -62.6, -30.1], [292.6, -64.3, -31.1], [302.5, -60.4, -31.5], [311.2, -70.3, -33.3], [313.5, -83.0, -34.6]],
    'L06': [[271.8, -264.4, -25.9], [276.6, -283.7, -23.8], [288.0, -285.4, -24.1], [334.8, -270.4, -28.6], [370.0, -269.7, -31.6], [374.1, -274.4, -32.2], [383.1, -274.8, -33.1], [382.4, -283.3, -33.2], [399.3, -285.6, -34.9], [395.5, -302.5, -35.0], [366.1, -334.5, -34.4], [376.9, -349.3, -35.5], [372.6, -362.0, -35.6], [357.2, -363.7, -35.3], [348.7, -359.8, -35.0], [308.2, -385.5, -34.9], [292.8, -387.5, -34.7], [274.2, -398.7, -33.7], [275.8, -404.8, -34.2], [269.5, -409.3, -34.0], [243.9, -421.4, -33.7], [226.0, -422.5, -33.1], [226.2, -417.5, -32.5], [213.2, -417.5, -31.9], [207.5, -421.3, -32.3], [195.9, -436.8, -34.3], [197.4, -444.2, -34.6], [182.7, -447.9, -34.2], [173.9, -445.2, -33.5], [172.4, -449.6, -33.8], [164.8, -446.6, -33.1], [154.0, -446.1, -32.5], [147.5, -440.9, -31.6], [104.7, -431.4, -29.6], [91.4, -433.3, -29.7], [78.1, -432.3, -29.7], [49.5, -424.3, -28.1], [42.5, -420.0, -26.6], [36.4, -423.5, -27.8], [27.7, -422.4, -27.1], [22.7, -429.5, -28.9], [15.1, -429.3, -28.7], [7.8, -425.8, -27.9], [1.7, -418.4, -25.0], [-1.4, -410.6, -22.0], [-5.8, -416.5, -24.1], [-15.0, -409.3, -22.6], [-55.5, -391.8, -22.2], [-63.0, -352.5, -12.9], [-70.7, -339.6, -12.2], [-73.0, -331.6, -10.9], [-112.4, -282.2, -18.0], [-127.0, -285.1, -22.9], [-93.5, -178.3, -23.6], [-81.7, -177.9, -23.2], [-74.9, -175.1, -23.1], [-63.9, -150.0, -22.5]],
    'L08': [[165.8, -67.0, -16.4], [167.5, -60.0, -15.9], [162.7, -51.9, -14.4], [153.5, -56.8, -14.1], [118.5, -38.8, -9.6], [112.5, -43.1, -9.6], [85.7, -31.9, -6.0], [85.6, -24.5, -5.4], [81.0, -20.1, -4.7], [74.7, -19.9, -4.1], [69.8, -23.9, -3.8], [49.9, -17.2, -2.4], [49.9, -11.2, -2.0], [45.5, -7.1, -1.6], [39.5, -7.4, -1.4], [35.6, -12.0, -1.6], [17.1, -5.9, -0.4]],
    'L09': [[296.7, -48.4, -29.7], [304.8, -51.0, -30.7], [304.7, -44.1, -30.0], [297.4, -38.4, -28.6], [288.4, -37.0, -27.6], [224.5, -55.6, -22.9], [220.1, -47.5, -21.5], [212.6, -47.5, -20.6], [207.4, -55.2, -20.7], [180.1, -62.2, -17.8]],
    'L10': [[273.5, -124.1, -33.7], [298.4, -114.6, -35.0], [308.0, -122.1, -35.8], [312.7, -105.8, -35.5], [320.5, -104.4, -35.6], [324.9, -99.0, -35.6], [322.1, -90.7, -35.4], [315.9, -88.4, -35.2], [312.7, -68.3, -33.1], [308.4, -60.6, -32.1], [295.2, -55.5, -30.4]],
    'L11': [[296.7, -88.0, -34.1], [286.9, -103.1, -33.8], [264.4, -122.2, -33.0], [242.5, -144.6, -31.4], [242.9, -182.9, -31.0], [278.2, -181.9, -33.7], [285.2, -222.1, -30.8], [282.3, -222.7, -30.7]],
}

# Exact OSM fort polygons in Minčeta local frame (x, y, dz_from_H0)
FORTS = {
    'Kaše': [[425.6, -188.2, -35.7], [434.1, -191.7, -35.8], [439.5, -189.9, -35.9], [444.5, -186.7, -36.0], [448.0, -176.0, -36.1], [449.1, -165.8, -36.1], [453.7, -140.4, -36.2], [460.2, -118.2, -36.2], [456.0, -112.2, -36.2], [444.8, -104.2, -36.2], [440.9, -132.3, -36.2], [443.6, -135.0, -36.2], [440.6, -143.1, -36.2], [438.1, -142.6, -36.2]],
    'Lovrijenac': [[-264.1, -337.1, -36.1], [-266.5, -329.7, -36.0], [-268.6, -325.8, -35.9], [-288.3, -311.7, -35.5], [-305.6, -301.2, -34.8], [-316.9, -299.3, -34.6], [-320.3, -303.4, -34.8], [-317.2, -315.4, -35.3], [-311.3, -327.5, -35.5], [-304.5, -347.3, -35.9], [-301.9, -354.7, -36.1]],
    'Minčeta': [[-6.7, -16.4, -2.1], [-2.5, -17.5, -2.0], [5.1, -17.5, -1.7], [11.9, -15.6, -1.2], [14.9, -11.6, -0.9], [15.1, -11.1, -0.8], [17.1, -5.9, -0.4], [17.6, -1.7, -0.0], [17.3, 3.6, 0.5], [15.5, 8.6, 1.1], [11.3, 13.6, 1.7], [7.1, 16.2, 1.9], [2.9, 17.5, 2.0], [-3.4, 17.4, 1.9], [-8.6, 15.5, 1.6], [-12.3, 12.9, 1.2], [-16.2, 7.5, 0.5], [-17.6, 3.0, -0.1], [-17.6, -3.0, -0.8], [-17.0, -5.6, -1.1], [-16.0, -7.9, -1.4], [-12.5, -12.7, -1.8], [-9.5, -15.3, -2.0]],
    'Bokar': [[-127.4, -264.7, -21.6], [-133.3, -282.6, -24.7], [-144.9, -280.4, -28.2], [-148.4, -281.6, -29.5], [-151.9, -281.5, -30.3], [-155.0, -280.4, -30.5], [-158.9, -276.2, -30.5], [-160.0, -272.0, -30.2], [-159.1, -267.4, -29.5], [-155.6, -263.3, -28.8], [-150.0, -261.5, -27.9], [-143.9, -263.5, -26.3], [-136.5, -263.4, -24.2], [-131.9, -263.6, -22.9]],
    'Revelin': [[319.4, -22.3, -27.1], [374.0, 11.8, -23.7], [375.8, -29.9, -31.2], [336.1, -39.4, -31.4], [329.7, -24.6, -28.1], [322.9, -28.0, -28.4], [320.2, -26.3, -27.9]],
    'Sv. Margarita': [[172.4, -449.6, -33.8], [173.9, -445.2, -33.5], [182.7, -447.9, -34.2], [197.7, -445.1, -34.7], [197.4, -444.2, -34.6], [199.5, -443.3, -34.6], [201.6, -449.4, -34.9], [200.3, -452.9, -35.0], [186.6, -455.7, -34.8], [176.6, -453.9, -34.3], [171.9, -450.9, -33.9]],
    'Sv. Ivan': [[405.8, -231.6, -34.5], [409.0, -233.2, -34.6], [412.8, -236.8, -34.7], [414.6, -239.5, -34.7], [415.5, -242.6, -34.7], [416.2, -247.9, -34.8], [415.8, -250.7, -34.8], [415.2, -255.3, -34.9], [414.0, -257.8, -34.9], [411.8, -261.7, -34.9], [409.2, -265.2, -34.8], [412.8, -268.9, -35.0], [424.9, -281.4, -35.5], [424.8, -297.5, -35.7], [408.8, -298.1, -35.4], [399.4, -306.2, -35.4], [395.9, -302.9, -35.1], [395.5, -302.5, -35.0], [396.3, -299.8, -35.0], [397.2, -296.6, -35.0], [398.7, -288.8, -35.0], [399.0, -287.3, -34.9], [399.3, -285.6, -34.9], [400.7, -278.4, -34.9], [401.0, -276.7, -34.8], [399.2, -276.4, -34.7], [394.2, -275.6, -34.2], [387.4, -274.9, -33.5], [387.7, -269.6, -33.4], [388.1, -266.8, -33.4], [388.2, -266.4, -33.4], [395.0, -229.7, -33.9]],
}


def _poly_area_signed(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i][0], pts[i][1]
        x1, y1 = pts[(i + 1) % n][0], pts[(i + 1) % n][1]
        a += x0 * y1 - x1 * y0
    return 0.5 * a


def _ensure_ccw(pts):
    pts = list(pts)
    if len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.05:
        pts = pts[:-1]
    if _poly_area_signed(pts) < 0:
        pts.reverse()
    return pts


def _orient_outward(chain):
    """Orient polyline so the RIGHT normal (dy, -dx) points away from TOWN_CENTER."""
    score = 0.0
    for i in range(len(chain) - 1):
        x0, y0, _ = chain[i]
        x1, y1, _ = chain[i + 1]
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy)
        if L < 1e-3:
            continue
        nx, ny = dy / L, -dx / L
        mx, my = 0.5 * (x0 + x1) - TOWN_CENTER[0], 0.5 * (y0 + y1) - TOWN_CENTER[1]
        score += (nx * mx + ny * my) * L
    return list(chain) if score >= 0 else list(reversed(chain))


def _trim_near_minceta(chain, r_cut=16.0):
    """Drop vertices strictly inside Minčeta's drum so wall meets cleanly."""
    out = []
    for p in chain:
        if math.hypot(p[0], p[1]) >= r_cut:
            out.append(p)
    return out


def add_quad(bm, v0, v1, v2, v3, mat_idx):
    try:
        f = bm.faces.new((v0, v1, v2, v3))
        f.material_index = mat_idx
        return f
    except ValueError:
        return None


def add_poly_face(bm, verts, mat_idx):
    if len(verts) < 3:
        return None
    try:
        f = bm.faces.new(verts)
        f.material_index = mat_idx
        return f
    except ValueError:
        return None


def add_box(bm, cx, cy, z0, z1, wx, wy, yaw_rad, mat_idx, top_mat=None):
    if top_mat is None:
        top_mat = mat_idx
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    hx, hy = 0.5 * wx, 0.5 * wy
    corners = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    bot = [bm.verts.new((cx + x * c - y * s, cy + x * s + y * c, z0)) for x, y in corners]
    top = [bm.verts.new((cx + x * c - y * s, cy + x * s + y * c, z1)) for x, y in corners]
    for i in range(4):
        j = (i + 1) % 4
        add_quad(bm, bot[i], bot[j], top[j], top[i], mat_idx)
    add_poly_face(bm, top, top_mat)
    add_poly_face(bm, list(reversed(bot)), mat_idx)


def add_frustum(bm, cx, cy, z0, z1, r0, r1, segs, mat_idx, cap_top=True, cap_bot=False, top_mat=None):
    if top_mat is None:
        top_mat = mat_idx
    bot, top = [], []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        bot.append(bm.verts.new((cx + r0 * ca, cy + r0 * sa, z0)))
        top.append(bm.verts.new((cx + r1 * ca, cy + r1 * sa, z1)))
    for i in range(segs):
        j = (i + 1) % segs
        add_quad(bm, bot[i], bot[j], top[j], top[i], mat_idx)
    if cap_top:
        add_poly_face(bm, top, top_mat)
    if cap_bot:
        add_poly_face(bm, list(reversed(bot)), mat_idx)
    return bot, top


def add_prism_poly(bm, pts_xy, z0, z1, mat_side, mat_top, scale_bot=1.0, scale_top=1.0, cap_top=True):
    """Extrude a CCW polygon from z0 to z1 with optional batter scaling about its centroid."""
    pts = _ensure_ccw(pts_xy)
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    bot = [bm.verts.new((cx + (p[0] - cx) * scale_bot, cy + (p[1] - cy) * scale_bot, z0)) for p in pts]
    top = [bm.verts.new((cx + (p[0] - cx) * scale_top, cy + (p[1] - cy) * scale_top, z1)) for p in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        add_quad(bm, bot[i], bot[j], top[j], top[i], mat_side)
    if cap_top:
        add_poly_face(bm, top, mat_top)
    return bot, top


def add_parapet_ring_poly(bm, pts_xy, z0, z1, inset_m, mat_side, mat_top):
    """Build a thick stone perimeter parapet wall around a CCW polygon."""
    pts = _ensure_ccw(pts_xy)
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    inner = []
    for p in pts:
        dx, dy = cx - p[0], cy - p[1]
        d = math.hypot(dx, dy)
        s = min(0.45, inset_m / max(d, 1.0))
        inner.append((p[0] + dx * s, p[1] + dy * s))
    ob = [bm.verts.new((p[0], p[1], z0)) for p in pts]
    ot = [bm.verts.new((p[0], p[1], z1)) for p in pts]
    ib = [bm.verts.new((p[0], p[1], z0)) for p in inner]
    it = [bm.verts.new((p[0], p[1], z1)) for p in inner]
    for i in range(n):
        j = (i + 1) % n
        add_quad(bm, ob[i], ob[j], ot[j], ot[i], mat_side)
        add_quad(bm, it[i], it[j], ib[j], ib[i], mat_side)
        add_quad(bm, ot[i], ot[j], it[j], it[i], mat_top)


def add_merlons_along_poly(bm, pts_xy, z, mat, trim, spacing=3.0):
    """Crenellated parapet ring around a fort/bastion polygon."""
    pts = _ensure_ccw(pts_xy)
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    for i in range(n):
        p0, p1 = pts[i], pts[(i + 1) % n]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        L = math.hypot(dx, dy)
        if L < 1.4:
            continue
        yaw = math.atan2(dy, dx)
        cnt = max(1, int(L / spacing))
        for k in range(cnt):
            t = (k + 0.5) / cnt
            mx = p0[0] + dx * t
            my = p0[1] + dy * t
            # set the merlon inboard of the outer rim so it welds to the parapet
            ddx, ddy = cx - mx, cy - my
            dd = math.hypot(ddx, ddy) or 1.0
            mx += ddx / dd * 0.85
            my += ddy / dd * 0.85
            add_box(bm, mx, my, z - 0.55, z + 1.05,
                    min(1.0, L / cnt * 0.55), 1.05, yaw, mat, trim)


def sweep_curtain_wall(bm, chain, height_fn, half_thick, batter_out,
                       mat_main, mat_dark, mat_trim, add_parapet=True,
                       add_cordon=True, footing_fn=None, mat_emb=None):
    """Sweep a terrain-following battered stone curtain wall along an outward-oriented 3D chain."""
    pts = _orient_outward(chain)
    n = len(pts)
    if n < 2:
        return

    # Compute smooth vertex outward normals (right-hand normal of oriented polyline)
    norms = []
    for i in range(n):
        nx_s, ny_s = 0.0, 0.0
        if i > 0:
            dx = pts[i][0] - pts[i - 1][0]
            dy = pts[i][1] - pts[i - 1][1]
            L = math.hypot(dx, dy)
            if L > 1e-3:
                nx_s += dy / L
                ny_s += -dx / L
        if i < n - 1:
            dx = pts[i + 1][0] - pts[i][0]
            dy = pts[i + 1][1] - pts[i][1]
            L = math.hypot(dx, dy)
            if L > 1e-3:
                nx_s += dy / L
                ny_s += -dx / L
        L = math.hypot(nx_s, ny_s)
        if L < 1e-3:
            norms.append((0.0, 1.0))
        else:
            # Clamp miter factor
            norms.append((nx_s / L, ny_s / L))

    # Build rings along the wall:
    # outer_foot -> outer_cordon -> outer_parapet_top -> inner_parapet_top -> walk_inner -> inner_foot
    ring_verts = []
    for i, (x, y, zg) in enumerate(pts):
        nx, ny = norms[i]
        z_top = height_fn(x, y, zg)
        z_foot = footing_fn(x, y, zg) if footing_fn else min(zg - 16.0, SEA_FOOTING)
        h_total = max(4.0, z_top - z_foot)
        z_cord = z_top - 2.2
        z_par = z_top + (1.6 if add_parapet else 0.0)
        out_top = half_thick
        out_bot = half_thick + min(5.5, batter_out * (z_cord - z_foot))
        in_top = -half_thick
        in_bot = -(half_thick + 0.8)

        v_ob = bm.verts.new((x + nx * out_bot, y + ny * out_bot, z_foot))
        v_oc = bm.verts.new((x + nx * out_top, y + ny * out_top, z_cord))
        v_ot = bm.verts.new((x + nx * out_top, y + ny * out_top, z_par))
        v_pt = bm.verts.new((x + nx * (out_top - 1.1), y + ny * (out_top - 1.1), z_par))
        v_wb = bm.verts.new((x + nx * (out_top - 1.1), y + ny * (out_top - 1.1), z_top))
        v_wi = bm.verts.new((x + nx * in_top, y + ny * in_top, z_top))
        v_ib = bm.verts.new((x + nx * in_bot, y + ny * in_bot, z_foot))
        ring_verts.append((v_ob, v_oc, v_ot, v_pt, v_wb, v_wi, v_ib))

    for i in range(n - 1):
        a = ring_verts[i]
        b = ring_verts[i + 1]
        # Outer battered lower scarp (dark weathered stone below cordon)
        add_quad(bm, a[0], b[0], b[1], a[1], mat_dark if batter_out > 0.12 else mat_main)
        # Outer upper wall + parapet
        add_quad(bm, a[1], b[1], b[2], a[2], mat_main)
        # Parapet coping
        add_quad(bm, a[2], b[2], b[3], a[3], mat_trim)
        if add_parapet:
            add_quad(bm, a[3], b[3], b[4], a[4], mat_main)
        # Wall walk
        add_quad(bm, a[4], b[4], b[5], a[5], mat_trim)
        # Inner city face
        add_quad(bm, a[5], b[5], b[6], a[6], mat_main)

    # Cap ends cleanly
    a0 = ring_verts[0]
    add_poly_face(bm, [a0[0], a0[1], a0[2], a0[3], a0[4], a0[5], a0[6]], mat_main)
    an = ring_verts[-1]
    add_poly_face(bm, [an[6], an[5], an[4], an[3], an[2], an[1], an[0]], mat_main)

    # Crenellated merlons and dark cannon embrasures along the wall-walk parapet
    if add_parapet:
        emb = mat_emb if mat_emb is not None else mat_dark
        for i in range(n - 1):
            x0, y0, zg0 = pts[i]
            x1, y1, zg1 = pts[i + 1]
            dx, dy = x1 - x0, y1 - y0
            L = math.hypot(dx, dy)
            if L < 1.5:
                continue
            yaw = math.atan2(dy, dx)
            nx0, ny0 = norms[i]
            nx1, ny1 = norms[i + 1]
            cnt = max(1, int(L / 3.2))
            for k in range(cnt):
                t = (k + 0.5) / cnt
                mx = x0 + dx * t
                my = y0 + dy * t
                nxm = nx0 + (nx1 - nx0) * t
                nym = ny0 + (ny1 - ny0) * t
                zpar = (height_fn(x0, y0, zg0) + (height_fn(x1, y1, zg1) -
                        height_fn(x0, y0, zg0)) * t) + 1.6
                add_box(bm, mx + nxm * (half_thick - 0.55),
                        my + nym * (half_thick - 0.55), zpar - 0.30,
                        zpar + 1.0, min(1.05, L / cnt * 0.58), 1.05, yaw,
                        mat_main, mat_trim)
            if i % 2 == 0:
                mx = 0.5 * (x0 + x1)
                my = 0.5 * (y0 + y1)
                nxm = 0.5 * (nx0 + nx1)
                nym = 0.5 * (ny0 + ny1)
                zpar = height_fn(mx, my, 0.5 * (zg0 + zg1)) + 1.6
                add_box(bm, mx + nxm * (half_thick + 0.02),
                        my + nym * (half_thick + 0.02), zpar - 1.05,
                        zpar - 0.25, 0.06, 0.70, yaw, emb)

    # Subtle continuous torus cordon moulding along outer face (LOD0 only)
    if add_cordon:
        c_bot, c_top = [], []
        for i, (x, y, zg) in enumerate(pts):
            nx, ny = norms[i]
            z_top = height_fn(x, y, zg)
            z_cord = z_top - 2.2
            out_r = half_thick + 0.38
            c_bot.append(bm.verts.new((x + nx * out_r, y + ny * out_r, z_cord - 0.35)))
            c_top.append(bm.verts.new((x + nx * out_r, y + ny * out_r, z_cord + 0.35)))
        for i in range(n - 1):
            add_quad(bm, c_bot[i], c_bot[i + 1], c_top[i + 1], c_top[i], mat_trim)


def build_minceta(bm, lod, m_main, m_dark, m_trim, m_emb):
    """Build iconic two-tier Minčeta Tower centered at (0, 0), H0 = 36.16 m MSL."""
    segs_lo = (28, 20, 12)[lod]
    segs_hi = (24, 16, 10)[lod]

    # 1. Deep battered lower scarp footing (-16 m to +2.8 m)
    add_frustum(bm, 0.0, 0.0, -16.0, 2.8, 19.6, 17.6, segs_lo, m_dark, cap_top=True)

    # Three projecting triangular glacis / scarp bastions around outer N/NW/NE base (ref_0, ref_2)
    if lod <= 1:
        for ang_deg in (40.0, 95.0, 148.0):
            a = math.radians(ang_deg)
            bx, by = 16.5 * math.cos(a), 16.5 * math.sin(a)
            # Wedge prism pointing outward
            add_box(bm, bx, by, -14.0, 2.2, 7.2, 6.2, a + math.pi / 4.0, m_dark, m_trim)

    # 2. Wide cylindrical lower artillery bastion drum (z = 2.5 to 11.4 m)
    add_frustum(bm, 0.0, 0.0, 2.5, 11.4, 17.5, 17.1, segs_lo, m_main, cap_top=True, top_mat=m_trim)

    # Twin horizontal stone torus cordons (z = 5.4 and z = 9.6 m, matching ref_0 & ref_2)
    if lod <= 1:
        for zc in (5.4, 9.6):
            add_frustum(bm, 0.0, 0.0, zc - 0.32, zc + 0.32, 17.65, 17.65, segs_lo, m_trim, cap_top=True, cap_bot=True)

    # Thick lower parapet ring (z = 11.4 to 13.8 m) — solid closed annular ring (outer + inner + top coping)
    ob = [bm.verts.new((17.05 * math.cos(2 * math.pi * i / segs_lo), 17.05 * math.sin(2 * math.pi * i / segs_lo), 11.4)) for i in range(segs_lo)]
    ot = [bm.verts.new((17.00 * math.cos(2 * math.pi * i / segs_lo), 17.00 * math.sin(2 * math.pi * i / segs_lo), 13.8)) for i in range(segs_lo)]
    ib = [bm.verts.new((15.20 * math.cos(2 * math.pi * i / segs_lo), 15.20 * math.sin(2 * math.pi * i / segs_lo), 11.4)) for i in range(segs_lo)]
    it = [bm.verts.new((15.20 * math.cos(2 * math.pi * i / segs_lo), 15.20 * math.sin(2 * math.pi * i / segs_lo), 13.8)) for i in range(segs_lo)]
    for i in range(segs_lo):
        j = (i + 1) % segs_lo
        add_quad(bm, ob[i], ob[j], ot[j], ot[i], m_main)
        add_quad(bm, it[i], it[j], ib[j], ib[i], m_main)
        add_quad(bm, ot[i], ot[j], it[j], it[i], m_trim)

    # Recessed dark cannon embrasures around the lower parapet (LOD0)
    if lod <= 1:
        for k in range(10):
            a = math.radians(15.0 + k * 22.0)  # N/NW/NE/W outer arc
            ex, ey = 17.055 * math.cos(a), 17.055 * math.sin(a)
            add_box(bm, ex, ey, 11.6, 13.1, 0.045, 1.45, a, m_emb)

    # Two domed cylindrical sentry bartizans on lower drum rim (matching ref_0 & ref_2)
    if lod <= 1:
        for ang_deg in (58.0, 142.0):
            a = math.radians(ang_deg)
            sx, sy = 16.9 * math.cos(a), 16.9 * math.sin(a)
            add_frustum(bm, sx, sy, 12.2, 15.1, 1.05, 1.15, 10, m_trim, cap_top=True)
            add_frustum(bm, sx, sy, 15.1, 16.1, 1.15, 0.25, 10, m_trim, cap_top=True)

    # 3. Upper tall cylindrical tower (offset slightly SW cityward, z = 11.4 to 22.2 m)
    ux, uy = 0.3, -1.2
    add_frustum(bm, ux, uy, 11.2, 22.2, 9.7, 9.5, segs_hi, m_main, cap_top=True, top_mat=m_trim)
    # stone string courses and recessed arrow slits on the upper drum
    if lod <= 1:
        for zc in (14.6, 18.0):
            add_frustum(bm, ux, uy, zc - 0.18, zc + 0.18, 9.62, 9.62,
                        segs_hi, m_trim, cap_top=False)
        for k in range(8):
            a = math.radians(20.0 + k * 45.0)
            add_box(bm, ux + 9.58 * math.cos(a), uy + 9.58 * math.sin(a),
                    15.6, 17.6, 0.045, 0.55, a, m_emb)

    # Overhanging Gothic machicolated corbel ring (z = 21.8 to 23.2 m)
    add_frustum(bm, ux, uy, 21.6, 22.5, 9.5, 10.65, segs_hi, m_dark, cap_top=False)
    add_frustum(bm, ux, uy, 22.5, 23.4, 10.65, 10.65, segs_hi, m_trim, cap_top=True, top_mat=m_trim)
    if lod == 0:
        n_corb = 28
        for i in range(n_corb):
            a = 2.0 * math.pi * i / n_corb
            cx_c = ux + 10.15 * math.cos(a)
            cy_c = uy + 10.15 * math.sin(a)
            add_box(bm, cx_c, cy_c, 21.3, 22.5, 0.95, 0.42, a, m_trim)

    # Upper crenellated parapet (broad merlons around top crown, z = 23.4 to 25.6 m, NO flags!)
    if lod <= 1:
        n_merl = 12
        for i in range(n_merl):
            a0 = 2.0 * math.pi * i / n_merl
            a1 = a0 + 2.0 * math.pi * 0.72 / n_merl
            am = 0.5 * (a0 + a1)
            mx = ux + 10.05 * math.cos(am)
            my = uy + 10.05 * math.sin(am)
            arc_w = 10.1 * (a1 - a0)
            add_box(bm, mx, my, 23.4, 25.6, 1.15, arc_w, am, m_main, m_trim)
    else:
        add_frustum(bm, ux, uy, 23.4, 25.4, 10.6, 10.5, segs_hi, m_main, cap_top=True, top_mat=m_trim)

    # Upper sentry bartizan on NW lip + city-side cantilevered square stair turret (ref_1)
    if lod <= 1:
        a = math.radians(122.0)
        sx, sy = ux + 10.3 * math.cos(a), uy + 10.3 * math.sin(a)
        add_frustum(bm, sx, sy, 23.6, 26.2, 0.95, 1.0, 8, m_trim, cap_top=True)
        add_frustum(bm, sx, sy, 26.2, 27.0, 1.0, 0.2, 8, m_trim, cap_top=True)
    # Square stair turret on S/SW side (ref_1 left side)
    add_box(bm, ux - 6.8, uy - 6.8, 12.0, 25.4, 4.4, 3.8, math.radians(-35.0), m_main, m_trim)


def build_lovrijenac(bm, lod, m_main, m_dark, m_trim, m_cliff, m_emb):
    """Build Fort Lovrijenac (way/165354386) crowning its sheer Adriatic karst sea-cliff."""
    pts_xy = [(p[0], p[1]) for p in FORTS["Lovrijenac"]]
    pts = _ensure_ccw(pts_xy)
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)

    # 1. Sculpted sheer Adriatic karst cliff promontory rising from sea (-43.5 m) to cliff crest (-15.5 m = 20.7 m MSL)
    add_prism_poly(bm, pts, SEA_FOOTING, -26.0, m_cliff, m_cliff, scale_bot=1.52, scale_top=1.24, cap_top=False)
    add_prism_poly(bm, pts, -26.0, -15.5, m_cliff, m_cliff, scale_bot=1.24, scale_top=1.08, cap_top=True)

    # 2. Fortress lower battered masonry plinth (-18.2 m to -8.5 m); its flared
    #    base is wider than the cliff cap so the two surfaces weld together.
    add_prism_poly(bm, pts, -18.2, -8.5, m_dark, m_trim, scale_bot=1.10, scale_top=0.98, cap_top=True)

    # 3. Main fortress walls (-9.4 m to -1.2 m = 35.0 m MSL) + thick parapet to +1.0 m
    add_prism_poly(bm, pts, -9.4, -1.2, m_main, m_trim, scale_bot=0.99, scale_top=0.95, cap_top=True)
    if lod <= 1:
        top_pts = [(cx + (p[0] - cx) * 0.95, cy + (p[1] - cy) * 0.95) for p in pts]
        add_parapet_ring_poly(bm, top_pts, -1.7, 1.0, 2.8, m_main, m_trim)
        add_merlons_along_poly(bm, top_pts, 1.0, m_main, m_trim, 2.8)
        # higher seaward western terrace bastion (Lovrijenac's iconic 3-tier profile)
        add_box(bm, cx - 8.5, cy + 5.0, -1.7, 3.2, 18.0, 15.0, math.radians(-28.0), m_main, m_trim)
        add_box(bm, cx - 8.5, cy + 5.0, 3.2, 4.4, 17.4, 14.4, math.radians(-28.0), m_main, m_trim)
        # recessed arched gunports on the seaward face
        for k in range(3):
            add_box(bm, cx - 14.0 - k * 2.2, cy + 10.0 - k * 7.0, -5.5, -3.5, 0.05, 1.4, math.radians(-28.0), m_emb)
        # weathered string course on the terrace bastion face
        add_box(bm, cx - 8.5, cy + 5.0, 1.8, 2.15, 18.2, 15.2,
                math.radians(-28.0), m_trim, m_trim)


def build_bokar(bm, lod, m_main, m_dark, m_trim, m_cliff, m_emb):
    """Build Fort Bokar (way/172456340), cylindrical sea-cliff casemate guarding Pile Gate."""
    pts_xy = [(p[0], p[1]) for p in FORTS["Bokar"]]
    pts = _ensure_ccw(pts_xy)
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    # Sea-cliff rock pedestal
    add_prism_poly(bm, pts, SEA_FOOTING, -27.5, m_cliff, m_cliff, scale_bot=1.35, scale_top=1.08, cap_top=False)
    # Battered masonry lower casemate (-28.0 to -18.5 m)
    add_prism_poly(bm, pts, -28.0, -18.5, m_dark, m_trim, scale_bot=1.06, scale_top=0.99, cap_top=True)
    # Upper cylindrical bastion (-18.5 to -13.5 m = 22.7 m MSL) + parapet
    add_prism_poly(bm, pts, -18.5, -13.5, m_main, m_trim, scale_bot=0.99, scale_top=0.97, cap_top=True)
    if lod <= 1:
        top_pts = [(cx + (p[0] - cx) * 0.97, cy + (p[1] - cy) * 0.97) for p in pts]
        add_parapet_ring_poly(bm, top_pts, -13.5, -11.6, 2.2, m_main, m_trim)
        add_merlons_along_poly(bm, top_pts, -11.6, m_main, m_trim, 2.6)
        # Upper inner artillery platform
        add_frustum(bm, cx + 2.0, cy + 1.0, -13.5, -10.8, 6.2, 6.0, 12 if lod == 0 else 8, m_main, cap_top=True, top_mat=m_trim)
        # upper casemate parapet band
        add_box(bm, cx, cy, -13.5, -13.2, 13.0, 12.0, 0.0, m_trim, m_trim)


def build_sv_ivan(bm, lod, m_main, m_dark, m_trim, m_roof):
    """Build Fort Sv. Ivan / St John's Fortress (way/843280380) guarding the Old Port."""
    pts_xy = [(p[0], p[1]) for p in FORTS["Sv. Ivan"]]
    # Simplify slightly for LOD1/2
    step = (1, 2, 3)[lod]
    pts = _ensure_ccw(pts_xy[::step])
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)

    # Massive curved sea-fortress rising straight from Adriatic (-43.5 to -16.2 m = 20.0 m MSL)
    add_prism_poly(bm, pts, SEA_FOOTING, -28.0, m_dark, m_dark, scale_bot=1.10, scale_top=1.02, cap_top=False)
    add_prism_poly(bm, pts, -28.0, -16.2, m_main, m_trim, scale_bot=1.02, scale_top=0.98, cap_top=True)
    if lod <= 1:
        top_pts = [(cx + (p[0] - cx) * 0.98, cy + (p[1] - cy) * 0.98) for p in pts]
        add_parapet_ring_poly(bm, top_pts, -16.2, -14.4, 2.4, m_main, m_trim)
        add_merlons_along_poly(bm, top_pts, -14.4, m_main, m_trim, 2.8)
    # Characteristic pitched terracotta garrison roof on the west/harbour wing of Sv. Ivan
    gx, gy = cx - 4.0, cy + 6.0
    add_box(bm, gx, gy, -16.2, -12.8, 12.0, 26.0, math.radians(-10.0), m_main, m_main)
    # Pitched gable roof
    c, s = math.cos(math.radians(-10.0)), math.sin(math.radians(-10.0))
    hw, hl = 6.3, 13.4
    z_eave, z_ridge = -12.8, -9.6
    def pt(lx, ly, lz):
        return bm.verts.new((gx + lx * c - ly * s, gy + lx * s + ly * c, lz))
    v00, v10, v11, v01 = pt(-hw, -hl, z_eave), pt(hw, -hl, z_eave), pt(hw, hl, z_eave), pt(-hw, hl, z_eave)
    vr0, vr1 = pt(0.0, -hl + 2.0, z_ridge), pt(0.0, hl - 2.0, z_ridge)
    add_quad(bm, v00, vr0, vr1, v01, m_roof)
    add_quad(bm, v10, v11, vr1, vr0, m_roof)
    add_poly_face(bm, [v00, v10, vr0], m_roof)
    add_poly_face(bm, [v11, v01, vr1], m_roof)


def build_revelin(bm, lod, m_main, m_dark, m_trim):
    """Build detached eastern Fort Revelin (way/172461166) guarding Ploče Gate."""
    pts = _ensure_ccw([(p[0], p[1]) for p in FORTS["Revelin"]])
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    add_prism_poly(bm, pts, SEA_FOOTING, -23.0, m_dark, m_dark, scale_bot=1.16, scale_top=1.03, cap_top=False)
    add_prism_poly(bm, pts, -23.0, -13.0, m_main, m_trim, scale_bot=1.03, scale_top=0.98, cap_top=True)
    if lod <= 1:
        top_pts = [(cx + (p[0] - cx) * 0.98, cy + (p[1] - cy) * 0.98) for p in pts]
        add_parapet_ring_poly(bm, top_pts, -13.0, -11.2, 2.6, m_main, m_trim)
        add_merlons_along_poly(bm, top_pts, -11.2, m_main, m_trim, 2.8)
        # Stone bridge causeway connecting Revelin SW face toward Ploče Gate
        add_box(bm, 314.0, -43.0, -34.0, -22.5, 22.0, 5.5, math.radians(38.0), m_main, m_trim)


def build_sv_margarita_and_kase(bm, lod, m_main, m_dark, m_trim, m_cliff):
    """Build Fort Sv. Margarita southern sea bastion and Kaše harbour breakwater."""
    # Sv. Margarita (way/668103696)
    pts_m = _ensure_ccw([(p[0], p[1]) for p in FORTS["Sv. Margarita"]])
    add_prism_poly(bm, pts_m, SEA_FOOTING, -28.0, m_cliff, m_cliff, scale_bot=1.25, scale_top=1.05, cap_top=False)
    add_prism_poly(bm, pts_m, -28.0, -14.2, m_main, m_trim, scale_bot=1.04, scale_top=0.98, cap_top=True)
    if lod <= 1:
        cx = sum(p[0] for p in pts_m) / len(pts_m)
        cy = sum(p[1] for p in pts_m) / len(pts_m)
        top_pts = [(cx + (p[0] - cx) * 0.98, cy + (p[1] - cy) * 0.98) for p in pts_m]
        add_parapet_ring_poly(bm, top_pts, -14.2, -12.4, 2.0, m_main, m_trim)
        add_merlons_along_poly(bm, top_pts, -12.4, m_main, m_trim, 2.6)

    # Kaše breakwater (way/37407537, 1484, low masonry mole sheltering Old Port)
    pts_k = _ensure_ccw([(p[0], p[1]) for p in FORTS["Kaše"]])
    add_prism_poly(bm, pts_k, SEA_FOOTING, -32.2, m_dark, m_trim, scale_bot=1.12, scale_top=0.98, cap_top=True)
    if lod <= 1:
        # low parapet on the seaward rim of the mole
        kcx = sum(p[0] for p in pts_k) / len(pts_k)
        kcy = sum(p[1] for p in pts_k) / len(pts_k)
        ktop = [(kcx + (p[0] - kcx) * 0.985, kcy + (p[1] - kcy) * 0.985) for p in pts_k]
        add_merlons_along_poly(bm, ktop, -32.2, m_main, m_trim, 4.0)


def build_curtain_towers(bm, lod, m_main, m_dark, m_trim, m_roof):
    """Add 10 authentic Dubrovnik curtain wall towers & Pile/Ploče gatehouses."""
    # (x, y, z_base, z_top, w, l, yaw_deg, shape, has_roof)
    towers = [
        # North landward wall towers (snapped directly onto L05 main wall)
        (46.0, -25.0, -24.0, 12.2, 11.0, 10.0, -22.0, "round", False),     # St Francis bastion
        (82.0, -37.0, -28.0, 8.8, 10.5, 10.5, -24.0, "square", False),     # St Catherine tower
        (124.0, -56.0, -32.0, 4.2, 11.5, 10.5, -22.0, "square", False),    # St Barbara / Drezvenik
        (188.0, -67.0, -35.0, -2.5, 11.0, 10.0, 12.0, "round", False),     # St Jacob bastion
        (260.0, -56.0, -38.0, -9.0, 11.0, 11.0, 14.0, "square", False),    # Asimon tower
        # Ploče Gate & St Luke's Tower guarding the Old Port entrance
        (308.0, -78.0, SEA_FOOTING, -12.0, 14.5, 13.5, -18.0, "square", True),  # St Luke's Tower (Kula sv. Luke)
        # NW wall & Pile Gate towers (snapped onto L05/L04)
        (-40.0, -82.0, -34.0, 2.5, 11.0, 10.0, 65.0, "square", False),     # Gornji Ugao / Puncijela
        (-86.0, -162.0, -38.0, -6.0, 14.0, 12.5, 70.0, "square", True),    # Pile Gatehouse (Vrata od Pila)
        # Seaward cliff towers snapped directly onto L02 OSM vertices
        (-60.4, -374.4, SEA_FOOTING, -11.5, 12.0, 11.0, -55.0, "round", False),   # Bastion Sv. Spasitelj
        (8.8, -431.1, SEA_FOOTING, -12.0, 12.5, 11.0, -15.0, "square", False),    # Bastion Mrtvo zvono
        (77.9, -434.1, SEA_FOOTING, -12.5, 11.5, 10.5, -5.0, "square", False),    # Bastion Sv. Petar
        (269.6, -412.1, SEA_FOOTING, -12.0, 11.5, 10.5, 22.0, "round", False),    # Bastion Sv. Marija
        (349.1, -361.6, SEA_FOOTING, -11.8, 12.5, 11.5, 38.0, "square", False),   # Bastion Sv. Stjepan
    ]
    for x, y, zb, zt, w, l, yaw_deg, shape, has_roof in towers:
        if lod == 2 and not has_roof and shape == "round":
            continue
        yaw = math.radians(yaw_deg)
        if shape == "round":
            segs = (14, 10, 8)[lod]
            r = 0.5 * w
            add_frustum(bm, x, y, zb, zt, r * 1.08, r, segs, m_main, cap_top=True, top_mat=m_trim)
            if lod <= 1:
                add_frustum(bm, x, y, zt, zt + 1.4, r, r, segs, m_trim, cap_top=True)
        else:
            add_box(bm, x, y, zb, zt, w, l, yaw, m_main, m_trim)
            if has_roof:
                # Hipped terracotta Dalmatian tower roof
                c, s = math.cos(yaw), math.sin(yaw)
                hw, hl = 0.54 * w, 0.54 * l
                zr = zt + 3.6
                def pt(lx, ly, lz):
                    return bm.verts.new((x + lx * c - ly * s, y + lx * s + ly * c, lz))
                v0, v1, v2, v3 = pt(-hw, -hl, zt), pt(hw, -hl, zt), pt(hw, hl, zt), pt(-hw, hl, zt)
                va = pt(0.0, 0.0, zr)
                add_poly_face(bm, [v0, v1, va], m_roof)
                add_poly_face(bm, [v1, v2, va], m_roof)
                add_poly_face(bm, [v2, v3, va], m_roof)
                add_poly_face(bm, [v3, v0, va], m_roof)
            elif lod <= 1:
                c, s = math.cos(yaw), math.sin(yaw)

                def tp(lx, ly):
                    return (x + lx * c - ly * s, y + lx * s + ly * c)

                for lx, ly, wx, wy in (
                        (0.0, -l * 0.5 + 0.30, w * 0.92, 0.55),
                        (0.0, l * 0.5 - 0.30, w * 0.92, 0.55),
                        (-w * 0.5 + 0.30, 0.0, 0.55, l * 0.92),
                        (w * 0.5 - 0.30, 0.0, 0.55, l * 0.92)):
                    px, py = tp(lx, ly)
                    add_box(bm, px, py, zt - 0.30, zt + 1.0, wx, wy, yaw,
                            m_main, m_trim)


def build(mesh, lod):
    mats = [
        material("dalmatian_limestone", (0.35, 0.33, 0.28), roughness=0.84),
        material("weathered_scarp",     (0.21, 0.20, 0.17), roughness=0.90),
        material("coping_trim",         (0.41, 0.39, 0.34), roughness=0.78),
        material("adriatic_karst",      (0.12, 0.12, 0.10), roughness=0.94),
        material("dubrovnik_tile",      (0.38, 0.15, 0.09), roughness=0.76),
        material("embrasure_shadow",    (0.07, 0.07, 0.06), roughness=0.95),
    ]
    bm = bmesh.new()
    m_main, m_dark, m_trim, m_cliff, m_roof, m_emb = range(6)

    cordon = (lod == 0)
    parapet = (lod <= 1)

    # 1. Main Landward City Wall (L05 split cleanly at Minčeta: NW leg idx 0..5, NE leg idx 6..end)
    def land_main_h(x, y, zg):
        return zg + 13.5
    l05_nw = CHAINS["L05"][:6] + [(-2.5, -14.5, -1.0)]
    l05_ne = [(11.5, -11.5, -0.8)] + CHAINS["L05"][6:]
    for leg in (l05_nw, l05_ne):
        sweep_curtain_wall(
            bm, leg, land_main_h,
            half_thick=2.5, batter_out=0.14,
            mat_main=m_main, mat_dark=m_dark, mat_trim=m_trim,
            add_parapet=parapet, add_cordon=cordon,
            footing_fn=lambda x, y, zg: zg - 18.0, mat_emb=m_emb,
        )

    # 2. Lower Outer Landward Forewall / Predziđe (L04 NW, L08 N, L09 NE, L01 & L00 Pile->Bokar)
    def land_fore_h(x, y, zg):
        return zg + 8.0
    for key in ("L04", "L08", "L09", "L01", "L00"):
        pts = _trim_near_minceta(CHAINS[key], 16.5) if key in ("L04", "L08") else CHAINS[key]
        if len(pts) >= 2:
            sweep_curtain_wall(
                bm, pts, land_fore_h,
                half_thick=1.6, batter_out=0.16,
                mat_main=m_main, mat_dark=m_dark, mat_trim=m_trim,
                add_parapet=parapet, add_cordon=False,
                footing_fn=lambda x, y, zg: zg - 18.0, mat_emb=m_emb,
            )

    # 3. Main Seaward Cliff Curtain & Old Port Harbour Wall (L02: Bokar -> South Cliffs -> Sv. Ivan -> Old Port)
    def sea_wall_h(x, y, zg):
        # Tall cliff-top wall along Adriatic south shore, stepping lower along Old Port east quay
        if x > 240.0 and y > -245.0:
            return max(zg + 9.5, -22.5)
        return max(zg + 12.0, -17.5)
    sweep_curtain_wall(
        bm, CHAINS["L02"], sea_wall_h,
        half_thick=2.4, batter_out=0.16,
        mat_main=m_main, mat_dark=m_dark, mat_trim=m_trim,
        add_parapet=parapet, add_cordon=cordon,
        footing_fn=lambda x, y, zg: SEA_FOOTING, mat_emb=m_emb,
    )

    # 4. Old Port / St Luke's Bastion Eastern Quay Walls (L10, L11)
    def port_wall_h(x, y, zg):
        return max(zg + 9.0, -23.0)
    for key in ("L10", "L11"):
        sweep_curtain_wall(
            bm, CHAINS[key], port_wall_h,
            half_thick=1.9, batter_out=0.10,
            mat_main=m_main, mat_dark=m_dark, mat_trim=m_trim,
            add_parapet=parapet, add_cordon=False,
            footing_fn=lambda x, y, zg: SEA_FOOTING, mat_emb=m_emb,
        )

    # 5. Monumental Fortresses & Towers
    build_minceta(bm, lod, m_main, m_dark, m_trim, m_emb)
    build_lovrijenac(bm, lod, m_main, m_dark, m_trim, m_cliff, m_emb)
    build_bokar(bm, lod, m_main, m_dark, m_trim, m_cliff, m_emb)
    build_sv_ivan(bm, lod, m_main, m_dark, m_trim, m_roof)
    build_revelin(bm, lod, m_main, m_dark, m_trim)
    build_sv_margarita_and_kase(bm, lod, m_main, m_dark, m_trim, m_cliff)
    build_curtain_towers(bm, lod, m_main, m_dark, m_trim, m_roof)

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
    export("dubrovnik-walls", SIZE, build, grade=(0.0, 0.0))
