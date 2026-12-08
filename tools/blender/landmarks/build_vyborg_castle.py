"""Vyborg (Viipuri) Castle and St. Olaf's Tower — mid-June 1944 (spec 0010 R29 companion).

Anchor: relation/19317626 (historic=castle, Vyborg Castle) in the pinned
north-western federal district extract (northwestern-fed-district-261204.osm.pbf).
Oriented envelope: 116.523 x 159.951 m, long edge (+X model, north) bearing
0.4264 deg, +Y west, Z up; placement origin H0 = 6.95 m MSL (GLO-90).

Mid-June 1944 state (just before Vyborg fell on 20 June 1944):
The castle complex and St. Olaf's Tower (48.6 m to the finial) survived the
1939-40 Winter War and stood intact with St. Olaf's square shaft, octagonal upper
drum, observation gallery, and dark weathered sheet-metal Baroque cupola; the
Main and East granite buildings, North wing, Wine Cellar, Paradise Tower (21 m
with dome), Shoemaker's Tower, eastern bailey barracks and curved stone bastion,
Southern curtain wall, and Commandant's House all stood. Plain architectural
exteriors only (no flags, banners, or regime insignia).

Round 11 (model-only polish, wave 21A): the island yard gains the Smithy and
Arsenal ranges along the southern curtain, the Commandant's House gets a
dressed plinth, string course, pilasters, recessed framed window bays and a
sixth chimney, the seawall gets a coursed coping and the east bastion
alternating merlons and gun slits, St. Olaf's Tower gets string courses,
recessed framed windows, a corbelled gallery balustrade and copper rib/seam
detail on the cupola, and the south curtain carries an articulated granite
courtyard gateway.

Ground: the island outer seawall drops to 2.94..6.84 m MSL (dz = -3.91..-0.02 m
from H0), while the inner castle knoll rises to ~6.95 m MSL. Every outer seawall
vertex carries its sampled GLO-90 dz with footings to BASE = -12.0 m (below bay
water level), a sloped green glacis/terrace fills inside the retaining seawall,
and the hidden fit-check island slab sits at -12.0..-10.5 m so no apron shows
above terrain or water.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (116.523, 159.951)
BASE = -12.0

# Outer island seawall ring (relation/19317626) in model frame (x, y, dz from H0).
OUTER_RING = [
    (-37.89, 62.94, -3.03), (-44.41, 57.73, -3.19), (-58.23, 44.66, -3.47),
    (-58.26, 43.73, -3.44), (-58.05, 42.89, -3.39), (-56.77, 41.87, -3.26),
    (-54.46, 40.54, -3.05), (-54.52, 40.08, -3.04), (-54.64, 38.34, -2.98),
    (-54.66, 36.94, -2.92), (-54.87, 26.13, -2.52), (-58.26, -66.80, -3.71),
    (-10.27, -79.98, -2.23), (33.41, -68.14, -1.12), (41.11, -50.55, -0.02),
    (42.11, -49.97, -0.10), (52.98, -43.60, -1.02), (58.26, 32.67, -3.87),
    (50.34, 46.45, -3.71), (36.34, 67.72, -3.90), (12.02, 79.98, -3.91),
    (-4.00, 78.20, -3.53), (-18.62, 73.46, -3.05),
]

# St. Olaf's Tower (relation/4231010) square base corners in model frame.
OLAF_BASE = [
    (-10.64, -19.15), (6.30, -25.84), (12.96, -8.90), (-3.92, -2.18),
]
OLAF_CTR = (1.16, -14.04)
OLAF_ANGLE = math.atan2(-25.84 - (-19.15), 6.30 - (-10.64))

# Main & East Building split into two crisp rectangular blocks matching relation/4231005.
# South-west hall (long NNE-SSW wing):
MAIN_HALL = [
    (-33.5, -42.5), (-18.6, -5.0), (-6.8, -9.5), (-18.2, -43.0),
]
# North-west wing (East Building in historical plan, projecting toward Shoemaker's Tower):
EAST_WING = [
    (-31.8, -48.2), (-17.5, -42.0), (-4.5, -56.5), (-17.5, -58.0),
]

# North Wing (relation/4231009).
NORTH_WING = [
    (-12.5, -46.8), (-0.5, -28.2), (11.5, -36.0), (-3.5, -56.5),
]

# Wine Cellar (relation/19317649).
WINE_CELLAR = [
    (4.28, -26.45), (10.03, -16.29), (20.23, -22.85), (14.42, -33.10),
]

# Shoemaker's Tower (relation/4231011).
SHOEMAKER = [
    (-17.71, -57.82), (-8.21, -63.17), (-11.57, -67.40), (-16.51, -73.63),
    (-22.77, -64.56),
]

# Commandant's House (relation/19317627) clean footprint.
COMMANDANT = [
    (-56.2, 41.8), (-54.8, 26.5), (-42.0, 25.4), (-41.0, 44.0),
    (-37.0, 50.0), (-44.4, 57.2), (-57.6, 44.5),
]

# 1944 island yard ranges along the southern curtain: the Smithy and the Arsenal.
SMITHY = [
    (-31.0, 30.5), (-26.6, 29.2), (-25.6, 12.0), (-30.0, 13.2),
]
ARSENAL = [
    (-29.6, 9.5), (-25.0, 8.3), (-23.8, -9.0), (-28.4, -7.8),
]

# Eastern outer bailey barracks (south/east 2-storey wing inside rel/19317598).
BARRACKS_QUADS = [
    ((-34.2, 39.0), (-32.2, 42.3), (-21.0, 32.0), (-33.2, 34.0)),
    ((-32.2, 42.3), (-25.5, 50.8), (-6.5, 46.0), (-21.0, 32.0)),
    ((-25.5, 50.8), (-14.0, 58.6), (9.0, 50.3), (-6.5, 46.0)),
    ((-14.0, 58.6), (-3.5, 62.6), (19.5, 49.5), (9.0, 50.3)),
    ((-3.5, 62.6), (10.0, 64.0), (22.5, 36.8), (19.5, 49.5)),
]

# Curved east-north-east bastion curtain wall points (east half of rel/19317598).
BASTION_WALL = [
    (10.0, 63.0), (21.5, 61.5), (32.1, 52.8), (35.5, 47.4),
    (42.2, 20.5), (39.8, -4.8), (38.0, -30.0), (20.2, -22.9),
]

# Southern curtain wall centerline points (relation/19317778).
SOUTH_WALL = [
    (-34.5, 36.5), (-34.7, 24.1), (-32.8, 8.4), (-32.5, -9.8), (-33.6, -41.3),
]


def signed_area(ring):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def orient_cw(ring):
    return list(ring) if signed_area(ring) < 0 else list(reversed(ring))


def orient_ccw(ring):
    return list(ring) if signed_area(ring) > 0 else list(reversed(ring))


def offset_cw(ring, d):
    """Miter-offset a clockwise ring inward (d > 0)."""
    n = len(ring)
    out = []
    for i in range(n):
        ax, ay = ring[i - 1]
        px, py = ring[i]
        bx, by = ring[(i + 1) % n]
        e1x, e1y = px - ax, py - ay
        e2x, e2y = bx - px, by - py
        l1, l2 = math.hypot(e1x, e1y), math.hypot(e2x, e2y)
        if l1 < 1e-6 or l2 < 1e-6:
            out.append((px, py))
            continue
        n1x, n1y = -e1y / l1, e1x / l1
        n2x, n2y = -e2y / l2, e2x / l2
        den = max(0.35, 1.0 + n1x * n2x + n1y * n2y)
        dx, dy = -d * (n1x + n2x) / den, -d * (n1y + n2y) / den
        lim = d * 1.4
        mag = math.hypot(dx, dy)
        if mag > lim:
            dx, dy = dx * lim / mag, dy * lim / mag
        out.append((px + dx, py + dy))
    return out


def add_poly_prism(m, ring, z0, z1, mat):
    ccw = orient_ccw(ring)
    lo = [(x, y, z0) for x, y in ccw]
    hi = [(x, y, z1) for x, y in ccw]
    m.prism(lo, hi, mat)
    return ccw


def add_quad_ridge_roof(m, quad, z_eave, z_peak, mat, *, hip_start=True, hip_end=True):
    """Exact gable/hip roof fitted cleanly to a 4-vertex quad (p0,p1,p2,p3) along (p0-p1)/(p3-p2)."""
    p0, p1, p2, p3 = quad
    r0 = ((p0[0] + p3[0]) / 2, (p0[1] + p3[1]) / 2)
    r1 = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
    dx, dy = r1[0] - r0[0], r1[1] - r0[1]
    L = math.hypot(dx, dy)
    t = min(0.18, 2.5 / L) if L > 4.0 else 0.0
    r0h = (r0[0] + dx * t, r0[1] + dy * t) if hip_start else r0
    r1h = (r1[0] - dx * t, r1[1] - dy * t) if hip_end else r1
    verts = [
        (p0[0], p0[1], z_eave), (p1[0], p1[1], z_eave),
        (p2[0], p2[1], z_eave), (p3[0], p3[1], z_eave),
        (r0h[0], r0h[1], z_peak), (r1h[0], r1h[1], z_peak),
    ]
    faces = [(0, 1, 5, 4), (2, 3, 4, 5)]
    if hip_start:
        faces.append((3, 0, 4))
    if hip_end:
        faces.append((1, 2, 5))
    m.add(verts, faces, mat)


def add_poly_pitched_roof(m, ring, z_eave, z_peak, mat):
    ccw = orient_ccw(ring)
    n = len(ccw)
    cx = sum(p[0] for p in ccw) / n
    cy = sum(p[1] for p in ccw) / n
    verts = [(x, y, z_eave) for x, y in ccw] + [(cx, cy, z_peak)]
    faces = [(i, (i + 1) % n, n) for i in range(n)]
    m.add(verts, faces, mat)


def add_window_grid(m, a, b, z_rows, w, h, pitch, dark, *, margin=2.0):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < 2 * margin + w:
        return
    ux, uy = dx / length, dy / length
    nx, ny = uy, -ux
    usable = length - 2 * margin
    count = max(1, int(usable // pitch))
    step = usable / count
    v, f = [], []
    for k in range(count):
        t = margin + (k + 0.5) * step
        cx, cy = ax + ux * t, ay + uy * t
        for z in z_rows:
            base = len(v)
            v.extend([
                (cx - ux * w / 2 + nx * 0.08, cy - uy * w / 2 + ny * 0.08, z),
                (cx + ux * w / 2 + nx * 0.08, cy + uy * w / 2 + ny * 0.08, z),
                (cx + ux * w / 2 + nx * 0.08, cy + uy * w / 2 + ny * 0.08, z + h),
                (cx - ux * w / 2 + nx * 0.08, cy - uy * w / 2 + ny * 0.08, z + h),
            ])
            f.append((base, base + 1, base + 2, base + 3))
    if f:
        m.add(v, f, dark)


def add_window_bays(m, a, b, z_rows, w, h, pitch, dark, trim, *, margin=2.0,
                    framed=True):
    """Window rows with projecting stone sills, lintels and jamb surrounds."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < 2 * margin + w:
        return
    ux, uy = dx / length, dy / length
    nx, ny = uy, -ux
    usable = length - 2 * margin
    count = max(1, int(usable // pitch))
    step = usable / count
    for k in range(count):
        t = margin + (k + 0.5) * step
        cx, cy = ax + ux * t, ay + uy * t
        for z in z_rows:
            e0 = (cx - ux * (w / 2) + nx * 0.07,
                  cy - uy * (w / 2) + ny * 0.07, z)
            e1 = (cx + ux * (w / 2) + nx * 0.07,
                  cy + uy * (w / 2) + ny * 0.07, z)
            m.add([
                (e0[0], e0[1], z), (e1[0], e1[1], z),
                (e1[0], e1[1], z + h), (e0[0], e0[1], z + h),
            ], [(0, 1, 2, 3)], dark)
            if not framed:
                continue
            # sill and lintel project 0.24 m; the dark pane stays recessed
            m.beam((e0[0] + nx * .10, e0[1] + ny * .10, z - .07),
                   (e1[0] + nx * .10, e1[1] + ny * .10, z - .07),
                   .24, trim, depth=.16)
            m.beam((e0[0] + nx * .10, e0[1] + ny * .10, z + h + .07),
                   (e1[0] + nx * .10, e1[1] + ny * .10, z + h + .07),
                   .24, trim, depth=.16)
            for sx in (-1, 1):
                jx = cx + ux * sx * (w / 2 + .08) + nx * .09
                jy = cy + uy * sx * (w / 2 + .08) + ny * .09
                m.beam((jx, jy, z - .12), (jx, jy, z + h + .12), .18, trim,
                       depth=.18)


def add_pilasters(m, a, b, count, z0, z1, width, mat, *, margin=1.6):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < 2 * margin:
        return
    ux, uy = dx / length, dy / length
    nx, ny = uy, -ux
    usable = length - 2 * margin
    for k in range(count + 1):
        t = margin + usable * k / count
        cx, cy = ax + ux * t + nx * .08, ay + uy * t + ny * .08
        m.beam((cx, cy, z0), (cx, cy, z1), width, mat, depth=.20)


def add_seawall_coping(m, ring, inner, tops, mat):
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        p, q = ring[i], ring[j]
        ip, iq = inner[i], inner[j]
        op = (p[0] + (ip[0] - p[0]) * .06 / 2.8,
              p[1] + (ip[1] - p[1]) * .06 / 2.8)
        oq = (q[0] + (iq[0] - q[0]) * .06 / 2.8,
              q[1] + (iq[1] - q[1]) * .06 / 2.8)
        cp = (p[0] + (ip[0] - p[0]) * 1.15 / 2.8,
              p[1] + (ip[1] - p[1]) * 1.15 / 2.8)
        cq = (q[0] + (iq[0] - q[0]) * 1.15 / 2.8,
              q[1] + (iq[1] - q[1]) * 1.15 / 2.8)
        lo = [(op[0], op[1], tops[i] - .18), (oq[0], oq[1], tops[j] - .18),
              (cq[0], cq[1], tops[j] - .18), (cp[0], cp[1], tops[i] - .18)]
        hi = [(x, y, tops[i] + .16) for x, y, _ in lo]
        m.prism(lo, hi, mat)


def add_embrasures(m, wall, z_top, lod, stone, dark):
    """Alternating merlons and dark gun slits along a bastion curtain."""
    for k in range(len(wall) - 1):
        ax, ay = wall[k]
        bx, by = wall[k + 1]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        step = 3.6
        n = max(1, int(L / step))
        for i in range(n + 1):
            t = (i + 0.5) * L / (n + 1)
            cx, cy = ax + ux * t, ay + uy * t
            if lod == 0 or i % 2 == 0:
                # merlon on the wall head
                m.block(cx + nx * 1.35, cy + ny * 1.35, z_top, 1.05, 1.05, .90,
                        stone)
            if lod == 0:
                # recessed gun slit on the outer face
                m.block(cx + nx * 1.92, cy + ny * 1.92, z_top - 2.1,
                        .62, .14, .46, dark)


def add_gateway(m, lod, granite, trim, dark):
    """Main granite courtyard gateway in the southern curtain wall."""
    gx, gy = -32.9, 10.5
    for sy in (-2.5, 2.5):
        m.block(gx, gy + sy, -4.0, 2.6, 2.6, 13.6, granite)
        m.block(gx, gy + sy, 9.6, 2.9, 2.9, .45, trim)
        if lod < 2:
            m.block(gx + 1.35, gy + sy, 3.0, .25, 1.0, 4.2, dark)
    # segmental arch spanning the opening and a recessed dark passage
    m.block(gx, gy, 5.0, 2.4, 4.4, 1.1, granite)
    m.block(gx, gy, 6.1, 2.9, 4.9, .45, trim)
    m.block(gx + 1.24, gy, -1.2, .18, 3.5, 6.2, dark)
    if lod == 0:
        for i in range(7):
            bxp = gx + 1.34
            m.block(bxp, gy - 1.6 + i * .53, 5.0, .22, .42, .9, trim)
        m.block(gx - 1.25, gy, -1.2, .18, 3.5, 6.2, dark)



def add_olaf_tower(m, lod, stone_white, roof_dark, trim, dark, copper_rib):
    """St. Olaf's Tower: square shaft -> octagonal drum -> gallery -> Baroque cupola -> spire (48.6 m)."""
    cx, cy = OLAF_CTR
    add_poly_prism(m, OLAF_BASE, -5.0, 26.2, stone_white)
    if lod < 2:
        # coursed string-courses break the tall square shaft
        for z in (12.1, 19.7):
            ring = [(cx + (x - cx) * 1.025, cy + (y - cy) * 1.025)
                    for x, y in OLAF_BASE]
            add_poly_prism(m, ring, z, z + .28, trim)
    sq_cornice = [(cx + (x - cx) * 1.04, cy + (y - cy) * 1.04) for x, y in OLAF_BASE]
    add_poly_prism(m, sq_cornice, 25.8, 26.6, trim)

    r_oct = 8.35
    oct_pts = [
        (cx + r_oct * math.cos(OLAF_ANGLE + math.pi / 8 + i * math.tau / 8),
         cy + r_oct * math.sin(OLAF_ANGLE + math.pi / 8 + i * math.tau / 8))
        for i in range(8)
    ]
    add_poly_prism(m, oct_pts, 26.2, 37.8, stone_white)
    if lod < 2:
        for z in (29.6, 34.1):
            ring = [(cx + (x - cx) * 1.018, cy + (y - cy) * 1.018)
                    for x, y in oct_pts]
            add_poly_prism(m, ring, z, z + .26, trim)

    oct_cornice = [
        (cx + (r_oct + 0.55) * math.cos(OLAF_ANGLE + math.pi / 8 + i * math.tau / 8),
         cy + (r_oct + 0.55) * math.sin(OLAF_ANGLE + math.pi / 8 + i * math.tau / 8))
        for i in range(8)
    ]
    add_poly_prism(m, oct_cornice, 37.4, 38.1, trim)
    if lod < 2:
        # corbel table under the gallery, then a posts-and-rails balustrade
        for i in range(16):
            a = OLAF_ANGLE + math.pi / 8 + i * math.tau / 16
            m.block(cx + (r_oct + .28) * math.cos(a),
                    cy + (r_oct + .28) * math.sin(a), 37.55, .34, .34, .55,
                    trim)
        for i in range(8):
            a = oct_cornice[i]
            b = oct_cornice[(i + 1) % 8]
            m.beam((a[0], a[1], 39.15), (b[0], b[1], 39.15), 0.22, trim)
            m.beam((a[0], a[1], 38.70), (b[0], b[1], 38.70), 0.14, trim)
        for i in range(8):
            a = oct_cornice[i]
            b = oct_cornice[(i + 1) % 8]
            for p in (a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)):
                m.beam((p[0], p[1], 38.15), (p[0], p[1], 39.15), .20, trim)

    if lod < 2:
        ccw_sq = orient_ccw(OLAF_BASE)
        for i in range(4):
            add_window_bays(m, ccw_sq[i], ccw_sq[(i + 1) % 4], (9.6, 19.5),
                            2.2, 2.2, 6.5, dark, trim, margin=2.5,
                            framed=(lod == 0))
        for i in range(8):
            add_window_bays(m, oct_pts[i], oct_pts[(i + 1) % 8], (28.9, 33.5),
                            1.9, 2.0, 4.5, dark, trim, margin=1.6,
                            framed=(lod == 0))

    sides = (16, 12, 8)[lod]
    # Bell-curved Baroque cupola (38.1 to 45.6 m) + orb & spire to 48.6 m
    profile = [
        (38.1, 7.9),
        (39.0, 8.2),
        (40.6, 7.8),
        (42.3, 6.6),
        (43.9, 4.4),
        (45.1, 1.7),
        (45.8, 0.60),
    ]
    rings = [
        [(cx + r * math.cos(OLAF_ANGLE + i * math.tau / sides),
          cy + r * math.sin(OLAF_ANGLE + i * math.tau / sides), z)
         for i in range(sides)]
        for z, r in profile
    ]
    verts = [p for ring in rings for p in ring]
    faces = [tuple(reversed(range(sides))), tuple(range((len(rings) - 1) * sides, len(rings) * sides))]
    for k in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j, (k + 1) * sides + j, (k + 1) * sides + i))
    m.add(verts, faces, roof_dark)
    # copper standing-seam ribs and horizontal seams on the cupola
    if lod < 2:
        n_rib = 16 if lod == 0 else 8
        prev = None
        for z, r in profile:
            ring = [(cx + r * math.cos(OLAF_ANGLE + i * math.tau / n_rib),
                     cy + r * math.sin(OLAF_ANGLE + i * math.tau / n_rib), z)
                    for i in range(n_rib)]
            if prev is not None:
                for i in range(n_rib):
                    m.beam(prev[i], ring[i], .10, copper_rib, depth=.06)
                if lod == 0:
                    for i in range(n_rib):
                        j = (i + 1) % n_rib
                        m.beam(ring[i], ring[j], .07, copper_rib, depth=.05)
            prev = ring
    m.beam((cx, cy, 45.6), (cx, cy, 48.6), 0.35, roof_dark, sides=6, end_width=0.08)


def add_paradise_tower(m, lod, stone, roof_dark, trim, dark):
    cx, cy = -34.39, -45.17
    r = 4.05
    sides = (16, 12, 8)[lod]
    rings = [
        [(cx + r * math.cos(i * math.tau / sides), cy + r * math.sin(i * math.tau / sides), z)
         for i in range(sides)]
        for z in (-5.0, 15.8)
    ]
    m.prism(rings[0], rings[1], stone)
    c_lo = [(cx + (r + 0.3) * math.cos(i * math.tau / sides),
             cy + (r + 0.3) * math.sin(i * math.tau / sides), 15.4) for i in range(sides)]
    c_hi = [(x, y, 16.0) for x, y, _ in c_lo]
    m.prism(c_lo, c_hi, trim)
    cup_prof = [(16.0, 4.15), (17.2, 3.9), (18.6, 2.7), (19.6, 1.0), (21.0, 0.12)]
    c_rings = [
        [(cx + rr * math.cos(i * math.tau / sides), cy + rr * math.sin(i * math.tau / sides), zz)
         for i in range(sides)]
        for zz, rr in cup_prof
    ]
    verts = [p for ring in c_rings for p in ring]
    faces = [tuple(reversed(range(sides))), tuple(range((len(c_rings) - 1) * sides, len(c_rings) * sides))]
    for k in range(len(c_rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j, (k + 1) * sides + j, (k + 1) * sides + i))
    m.add(verts, faces, roof_dark)
    if lod < 2:
        for i in range(0, sides, 2):
            a = i * math.tau / sides
            fx, fy = cx + (r + 0.08) * math.cos(a), cy + (r + 0.08) * math.sin(a)
            ux, uy = -math.sin(a), math.cos(a)
            for wz in (6.5, 11.0):
                m.add([
                    (fx - ux * 0.55, fy - uy * 0.55, wz),
                    (fx + ux * 0.55, fy + uy * 0.55, wz),
                    (fx + ux * 0.55, fy + uy * 0.55, wz + 1.5),
                    (fx - ux * 0.55, fy - uy * 0.55, wz + 1.5),
                ], [(0, 1, 2, 3)], dark)


def build(mesh, lod):
    granite = material("Vyborg granite seawall", (0.23, 0.21, 0.19), 0.94)
    fieldstone = material("Castle grey-brown fieldstone", (0.24, 0.22, 0.20), 0.93)
    olaf_white = material("St. Olaf limewashed stone", (0.54, 0.52, 0.47), 0.90)
    plaster = material("Commandant and barracks stucco", (0.45, 0.41, 0.34), 0.90)
    trim = material("Granite cornice and dressings", (0.34, 0.32, 0.29), 0.90)
    roof_dark = material("Weathered dark metal roof", (0.055, 0.060, 0.058), 0.72, 0.15, double_sided=True)
    turf = material("Castle island glacis turf", (0.14, 0.17, 0.10), 0.98)
    earth = material("Hidden island fit-check base", (0.11, 0.10, 0.08), 0.98)
    dark = material("Window and gate openings", (0.028, 0.030, 0.032), 0.98, double_sided=True)
    granite_light = material("Granite coping and quoins", (0.31, 0.29, 0.26), 0.93)
    copper_rib = material("Cupola copper seam ribs", (0.10, 0.13, 0.12), 0.58, 0.35)
    m = mesh

    # 1. Outer island seawall & filled glacis berm
    ring_cw = orient_cw([(x, y) for x, y, _ in OUTER_RING])
    dz_cw = [z for _, _, z in OUTER_RING]
    if signed_area([(x, y) for x, y, _ in OUTER_RING]) >= 0:
        dz_cw = list(reversed(dz_cw))
    n = len(ring_cw)
    inner_cw = offset_cw(ring_cw, 2.8)
    wall_tops = [z + 3.4 for z in dz_cw]
    berm_tops = [z + 2.8 for z in dz_cw]

    # Hidden below-water fit-check prism
    m.add(
        [(x, y, BASE) for x, y in ring_cw] + [(x, y, BASE + 1.5) for x, y in ring_cw],
        [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        + [tuple(range(n)), tuple(reversed(range(n, 2 * n)))],
        earth,
    )

    # Outer stone seawall retaining band
    v, f = [], []
    for i in range(n):
        j = (i + 1) % n
        p, q = ring_cw[i], ring_cw[j]
        ip, iq = inner_cw[i], inner_cw[j]
        base = len(v)
        v.extend([
            (p[0], p[1], BASE), (q[0], q[1], BASE),
            (q[0], q[1], wall_tops[j]), (p[0], p[1], wall_tops[i]),
            (iq[0], iq[1], berm_tops[j]), (ip[0], ip[1], berm_tops[i]),
            (ip[0], ip[1], wall_tops[i]), (iq[0], iq[1], wall_tops[j]),
        ])
        f.extend([
            (base, base + 1, base + 2, base + 3),
            (base + 4, base + 5, base + 6, base + 7),
            (base + 3, base + 2, base + 7, base + 6),
        ])
    m.add(v, f, granite)
    add_seawall_coping(m, ring_cw, inner_cw, wall_tops, granite_light)

    # Continuous grassy glacis terrace inside the seawall sloping smoothly to the courtyard centre
    cx_g = sum(p[0] for p in inner_cw) / n
    cy_g = sum(p[1] for p in inner_cw) / n
    gv = [(x, y, z) for (x, y), z in zip(inner_cw, berm_tops)] + [(cx_g, cy_g, -1.6)]
    gf = [(n, (i + 1) % n, i) for i in range(n)]
    m.add(gv, gf, turf)

    # Raised central castle knoll under Main Building & St. Olaf's Tower
    citadel_mound = [
        (-35.0, -45.0), (-34.0, 20.0), (22.0, 20.0), (24.0, -32.0),
    ]
    add_poly_prism(m, citadel_mound, BASE, -0.8, turf)

    # 2. Main & East Building (rel/4231005) — two joined fieldstone blocks + fitted pitched roofs
    for quad in (MAIN_HALL, EAST_WING):
        q_ccw = add_poly_prism(m, quad, -5.0, 14.2, fieldstone)
        add_quad_ridge_roof(m, q_ccw, 14.2, 19.6, roof_dark)
        if lod < 2:
            for i in range(4):
                add_window_grid(m, q_ccw[i], q_ccw[(i + 1) % 4],
                                (3.5, 7.5, 11.2), 1.5, 2.0, 4.8, dark, margin=2.2)

    # 3. North Wing (rel/4231009)
    north_ccw = add_poly_prism(m, NORTH_WING, -5.0, 10.6, fieldstone)
    add_quad_ridge_roof(m, north_ccw, 10.6, 14.5, roof_dark)
    if lod < 2:
        for i in range(4):
            add_window_grid(m, north_ccw[i], north_ccw[(i + 1) % 4],
                            (3.0, 6.8), 1.4, 1.8, 5.2, dark, margin=2.0)

    # 3b. Island yard ranges: Smithy and Arsenal wings along the south curtain
    for quad, eave, peak in ((SMITHY, 6.4, 9.2), (ARSENAL, 7.4, 10.6)):
        q_ccw = add_poly_prism(m, quad, -5.0, eave, plaster)
        add_quad_ridge_roof(m, q_ccw, eave, peak, roof_dark)
        if lod < 2:
            rows = (1.4, 4.4) if eave > 7 else (1.4,)
            for i in range(4):
                if lod == 0:
                    add_window_bays(m, q_ccw[i], q_ccw[(i + 1) % 4], rows,
                                    1.3, 1.7, 4.6, dark, trim, margin=1.8)
                else:
                    add_window_grid(m, q_ccw[i], q_ccw[(i + 1) % 4], rows,
                                    1.3, 1.7, 4.6, dark, margin=1.8)
        if lod == 0:
            m.block((quad[0][0] + quad[2][0]) / 2,
                    (quad[0][1] + quad[2][1]) / 2, eave - 1.0, 1.1, 1.1,
                    2.8, trim)

    # 4. Wine Cellar (rel/19317649)
    add_poly_prism(m, WINE_CELLAR, -4.0, 8.6, fieldstone)
    add_quad_ridge_roof(m, orient_ccw(WINE_CELLAR), 8.6, 11.6, roof_dark)

    # 5. Shoemaker's Tower (rel/4231011)
    add_poly_prism(m, SHOEMAKER, -5.0, 11.2, fieldstone)
    add_poly_pitched_roof(m, SHOEMAKER, 11.2, 15.0, roof_dark)

    # 6. Paradise Tower (rel/4231008) — round tower to 21 m
    add_paradise_tower(m, lod, fieldstone, roof_dark, trim, dark)

    # 7. St. Olaf's Tower (rel/4231010) — 48.6 m landmark keep
    add_olaf_tower(m, lod, olaf_white, roof_dark, trim, dark, copper_rib)

    # 8. Southern curtain wall (rel/19317778) and turret (rel/19318477)
    for k in range(len(SOUTH_WALL) - 1):
        ax, ay = SOUTH_WALL[k]
        bx, by = SOUTH_WALL[k + 1]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        nx, ny = -uy * 1.4, ux * 1.4
        seg = [(ax - nx, ay - ny), (bx - nx, by - ny), (bx + nx, by + ny), (ax + nx, ay + ny)]
        add_poly_prism(m, seg, -5.0, 8.2, granite)
    tx, ty = -32.51, -9.76
    tsides = (12, 8, 6)[lod]
    tr = 2.2
    t_lo = [(tx + tr * math.cos(i * math.tau / tsides), ty + tr * math.sin(i * math.tau / tsides), -4.0)
            for i in range(tsides)]
    t_hi = [(x, y, 10.8) for x, y, _ in t_lo]
    m.prism(t_lo, t_hi, granite)
    m.add([*t_hi, (tx, ty, 13.4)], [(i, (i + 1) % tsides, tsides) for i in range(tsides)], roof_dark)

    # 8b. Main granite courtyard gateway in the southern curtain
    add_gateway(m, lod, granite, trim, dark)

    # 9. Curved Eastern Outer Bailey: 2-storey Barracks wing + stone Bastion curtain wall
    for k, q in enumerate(BARRACKS_QUADS):
        add_poly_prism(m, q, -5.0, 7.6, plaster)
        add_quad_ridge_roof(m, q, 7.6, 10.8, roof_dark,
                            hip_start=(k == 0), hip_end=(k == len(BARRACKS_QUADS) - 1))
        if lod == 0:
            add_window_grid(m, q[0], q[1], (1.6, 4.6), 1.3, 1.7, 4.8, dark, margin=1.5)
            add_window_grid(m, q[2], q[3], (1.6, 4.6), 1.3, 1.7, 4.8, dark, margin=1.5)
    for k in range(len(BASTION_WALL) - 1):
        ax, ay = BASTION_WALL[k]
        bx, by = BASTION_WALL[k + 1]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        nx, ny = -uy * 1.9, ux * 1.9
        seg = [(ax - nx, ay - ny), (bx - nx, by - ny), (bx + nx, by + ny), (ax + nx, ay + ny)]
        add_poly_prism(m, seg, -5.0, 4.6, granite)
    add_embrasures(m, BASTION_WALL, 4.6, lod, granite_light, dark)

    # 10. Commandant's House (rel/19317627) at SW corner.  The body is inset
    # 5 cm so the exact-footprint plinth and string-course project without
    # pushing the plan outside the surveyed island ring.
    ccx = sum(p[0] for p in COMMANDANT) / len(COMMANDANT)
    ccy = sum(p[1] for p in COMMANDANT) / len(COMMANDANT)
    cmd_body = [(ccx + (x - ccx) * .96, ccy + (y - ccy) * .96)
                for x, y in COMMANDANT]
    cmd_ccw = add_poly_prism(m, cmd_body, -6.0, 7.6, plaster)
    add_quad_ridge_roof(m, [(-56.2, 41.8), (-54.8, 26.5), (-42.0, 25.4), (-41.0, 44.0)], 7.6, 10.8, roof_dark)
    add_quad_ridge_roof(m, [(-57.6, 44.5), (-44.4, 57.2), (-37.0, 50.0), (-41.0, 44.0)], 7.6, 10.8, roof_dark)
    # dressed plinth, string course and pilasters on the Commandant's House
    add_poly_prism(m, COMMANDANT, -6.0, 0.85, granite_light)
    if lod < 2:
        add_poly_prism(m, COMMANDANT, 3.85, 4.12, trim)
        for i in range(len(cmd_ccw)):
            a, b = cmd_ccw[i], cmd_ccw[(i + 1) % len(cmd_ccw)]
            n_pil = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 4.8))
            add_pilasters(m, a, b, n_pil, 0.9, 7.15, .24, trim)
    if lod < 2:
        for i in range(len(cmd_ccw)):
            if lod == 0:
                add_window_bays(m, cmd_ccw[i], cmd_ccw[(i + 1) % len(cmd_ccw)],
                                (1.25, 4.45), 1.25, 1.65, 4.8, dark, trim,
                                margin=2.0)
            else:
                add_window_grid(m, cmd_ccw[i], cmd_ccw[(i + 1) % len(cmd_ccw)],
                                (1.25, 4.45), 1.3, 1.7, 4.8, dark, margin=2.0)
    if lod == 0:
        for chx, chy, chz in [(-24.0, -22.0, 19.2), (-18.0, -34.0, 19.2), (-18.0, -52.0, 19.2),
                              (-48.0, 35.0, 10.5), (-46.5, 48.0, 10.5),
                              (-40.5, 33.0, 10.5)]:
            m.block(chx, chy, chz - 1.5, 1.3, 1.3, 3.0, trim)


if __name__ == "__main__":
    export("vyborg-castle", SIZE, build)
