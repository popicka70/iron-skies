"""Hluboka castle: white neo-Gothic wings round a court, copper roofs, tower.

The wall mass follows the pinned OSM ring of relation/444348 (outer
way/51849028, 223 nodes, 4,816 m2 plan, oriented envelope 115.3 x 66.0 m with
the long edge at bearing 138.9 deg).  Model axes: +X along that edge (SE),
+Y towards the NE garden side; the town and the west front face -Y.

Round 3 rework.  The checked reference photos (see docs/art/landmark-references.md)
show Hluboka as a *range of wings around courtyards* with steep pitched roofs,
not a single roofed block, and a skyline crowded with crenellated turrets and
gables.  The ring is therefore modelled as a 12 m deep wall band (outer face on
the ring, inner face on a miter-offset) carrying a pitched roof -- a ridge at
the band mid-depth and two slopes down to the outer eave and the inner eave --
over an open courtyard floor at grade.  The courtyard stays open in the model
but the floor slab keeps the projected plan solid so the fit IoU holds.
Heights: the main tower crown is 52 m above the courtyard (cs.wikipedia, tour
routes); the range eaves sit at 15.5 m and the ridge near 22.5 m.  Colours are
read off the checked photos (white limewash, sandstone dressing, verdigris
copper roofs, tan shutter panels).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export, material

SIZE = (115.3, 66.0)
EAVE = 15.5
BASE = -12                       # footings into the terrace slope
DEPTH = 12.0                     # wing band depth
RISE = 7.0                       # ridge rise over the eave (>=45 deg pitch)

# Outer ring of relation/444348 in model metres (origin = oriented-envelope
# centre, +X along the long edge), rounded to 0.1 m; winding is clockwise,
# so an edge (dx, dy) has its outward normal (-dy, dx).
RING = [
    (-42.0,-24.2), (-40.8,-22.9), (-41.2,-22.5), (-41.4,-22.8),
    (-41.8,-22.4), (-41.5,-22.2), (-47.2,-16.3), (-47.4,-16.6),
    (-47.8,-16.2), (-47.5,-16.0), (-48.7,-14.7), (-50.0,-16.0),
    (-53.9,-16.1), (-56.7,-13.4), (-56.7,-9.5), (-54.1,-6.6),
    (-52.1,-6.5), (-52.2,-5.7), (-55.0,-4.9), (-56.2,-6.2),
    (-57.5,-5.0), (-57.5,-2.8), (-55.9,-2.8), (-55.9,-0.3),
    (-56.0,2.0), (-57.6,2.0), (-57.6,4.1), (-56.4,5.5),
    (-55.1,4.2), (-52.3,5.2), (-52.3,5.9), (-54.2,5.9),
    (-57.1,8.5), (-57.2,12.4), (-54.6,15.2), (-50.7,15.3),
    (-49.3,14.0), (-41.6,22.8), (-42.9,23.9), (-42.9,24.9),
    (-43.4,24.8), (-43.3,24.6), (-44.5,24.0), (-45.2,25.3),
    (-45.0,26.4), (-44.8,26.4), (-44.6,26.5), (-44.5,26.7),
    (-44.4,26.9), (-44.4,27.1), (-44.5,27.2), (-44.7,27.4),
    (-44.9,27.4), (-44.8,28.0), (-44.7,28.7), (-43.7,29.4),
    (-43.0,28.3), (-43.0,29.1), (-39.4,32.8), (-34.2,33.0),
    (-30.5,29.4), (-30.5,24.2), (-29.5,24.0), (-27.3,27.2),
    (-28.4,29.0), (-27.2,29.8), (-25.9,27.8), (-18.6,27.1),
    (-17.0,28.9), (-15.9,28.0), (-17.3,26.3), (-15.6,22.6),
    (-13.4,22.6), (-13.4,21.2), (-15.7,21.2), (-16.2,20.3),
    (-16.4,17.2), (-15.5,16.2), (-15.7,14.7), (-12.8,14.4),
    (-12.8,14.8), (-12.3,14.7), (-12.3,14.4), (-10.5,14.2),
    (-10.3,15.6), (-9.1,16.6), (-8.2,15.4), (-8.4,13.9),
    (-2.2,13.2), (-2.1,14.7), (-0.9,15.6), (0.1,14.5),
    (-0.1,13.0), (5.9,12.3), (6.1,13.8), (7.4,14.6),
    (8.2,13.6), (8.0,11.5), (13.5,10.7), (13.5,10.9),
    (15.0,12.1), (18.3,11.8), (19.7,10.5), (19.6,10.0),
    (27.4,8.5), (29.3,7.8), (29.4,8.1), (31.1,8.7),
    (34.5,7.3), (35.3,5.8), (35.2,5.6), (40.9,3.8),
    (41.1,4.4), (41.3,5.0), (41.7,5.4), (42.1,5.9),
    (42.5,6.3), (43.0,6.6), (45.7,7.4), (46.2,7.4),
    (47.3,7.2), (47.8,7.0), (48.4,6.7), (48.9,6.3),
    (49.4,5.9), (50.2,4.9), (50.4,4.4), (50.6,3.8),
    (50.8,3.3), (50.8,2.1), (50.6,1.0), (53.6,-1.3),
    (56.1,-3.4), (56.8,-2.7), (56.9,-2.7), (57.6,-3.4),
    (57.6,-3.5), (56.9,-4.4), (56.7,-10.2), (57.3,-10.2),
    (57.4,-10.3), (57.4,-11.2), (57.3,-11.3), (56.7,-11.3),
    (56.6,-15.8), (57.2,-15.9), (57.3,-16.0), (57.3,-16.8),
    (57.2,-16.9), (56.5,-16.9), (56.4,-20.7), (57.2,-21.6),
    (57.2,-21.7), (56.5,-22.4), (56.3,-22.4), (55.7,-21.7),
    (52.6,-23.9), (50.9,-25.2), (50.8,-29.7), (47.9,-32.8),
    (43.4,-33.0), (40.1,-29.8), (40.1,-26.8), (29.3,-26.9),
    (29.4,-27.6), (29.1,-27.6), (29.1,-29.0), (28.0,-29.0),
    (27.9,-27.6), (27.6,-27.6), (27.6,-27.0), (24.0,-27.0),
    (24.1,-29.3), (23.3,-30.2), (18.0,-30.2), (17.2,-29.4),
    (17.1,-27.7), (15.1,-27.7), (15.3,-28.4), (15.1,-28.5),
    (15.4,-29.8), (14.3,-30.1), (13.9,-28.8), (13.6,-28.9),
    (13.3,-27.8), (8.9,-28.0), (8.9,-29.1), (7.7,-30.4),
    (1.9,-30.6), (0.6,-29.4), (0.6,-28.3), (-3.8,-28.5),
    (-4.0,-29.3), (-4.3,-29.2), (-4.6,-30.5), (-5.7,-30.3),
    (-5.7,-28.9), (-6.0,-28.9), (-5.9,-28.7), (-7.6,-28.6),
    (-7.5,-30.0), (-8.3,-30.8), (-13.2,-30.9), (-14.1,-30.0),
    (-14.2,-28.2), (-16.1,-28.3), (-16.1,-28.5), (-16.3,-28.5),
    (-16.3,-29.8), (-17.4,-29.9), (-17.5,-28.5), (-17.8,-28.5),
    (-17.8,-28.3), (-23.5,-28.4), (-23.5,-28.8), (-24.0,-28.8),
    (-24.0,-28.4), (-29.4,-28.5), (-29.4,-29.2), (-33.0,-32.9),
    (-38.2,-33.0), (-41.9,-29.4), (-42.0,-24.2),
]


def dedupe(ring, min_gap=.35):
    """Merge ring vertices closer than min_gap (0.1 m rounding leaves
    near-duplicates whose sliver cap triangles render as stray lines)."""
    out = []
    for p in ring:
        if not out or math.dist(p, out[-1]) >= min_gap:
            out.append(p)
    while len(out) > 1 and math.dist(out[0], out[-1]) < min_gap:
        out.pop()
    return out


def simplify(ring, min_step):
    """Drop ring points closer than min_step to the previous kept point."""
    keep = [ring[0]]
    for p in ring[1:]:
        if math.dist(p, keep[-1]) >= min_step:
            keep.append(p)
    return keep if len(keep) >= 12 else ring


def offset_ring(ring, d):
    """Miter-offset every vertex of the clockwise ring by d metres outward."""
    out = []
    for i in range(len(ring)):
        ax, ay = ring[i - 1]
        px, py = ring[i]
        bx, by = ring[(i + 1) % len(ring)]
        e1x, e1y = px - ax, py - ay
        e2x, e2y = bx - px, by - py
        l1, l2 = math.hypot(e1x, e1y), math.hypot(e2x, e2y)
        n1x, n1y = -e1y / l1, e1x / l1
        n2x, n2y = -e2y / l2, e2x / l2
        den = max(.3, 1 + n1x * n2x + n1y * n2y)
        out.append((px + d * (n1x + n2x) / den, py + d * (n1y + n2y) / den))
    return out


def smooth_loop(pts, iters=4, w=.5):
    """Laplacian-smooth a closed loop toward its neighbours; tames the spikes
    a miter offset leaves where the round end caps invert."""
    out = list(pts)
    n = len(pts)
    for _ in range(iters):
        nxt = []
        for i in range(n):
            a, b = out[i - 1], out[(i + 1) % n]
            nxt.append((w * pts[i][0] + (1 - w) * .5 * (a[0] + b[0]),
                        w * pts[i][1] + (1 - w) * .5 * (a[1] + b[1])))
        out = nxt
    return out


def convex_hull(points):
    """Monotone-chain hull, CCW, for the courtyard floor cap."""
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def wall_ring(m, ring, z0, z1, mat):
    """Open vertical band round a clockwise ring (no caps: the courtyard stays open)."""
    v, f = [], []
    n = len(ring)
    for i in range(n):
        p, q = ring[i], ring[(i + 1) % n]
        b = len(v)
        v.extend([(p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1), (p[0], p[1], z1)])
        f.append((b, b + 1, b + 2, b + 3))
    m.add(v, f, mat)


def band_walls(m, outer, inner, z0, z1, mat):
    """Closed wall band: outer face on `outer`, inner face on `inner`.

    The two loops are independent closed strips, so they may have different
    vertex counts (the inner one comes from the convex-hull body ring)."""
    v, f = [], []

    def quad(a, b, c, d):
        base = len(v)
        v.extend([a, b, c, d])
        f.append((base, base+1, base+2, base+3))
    for loop, flip in ((outer, False), (inner, True)):
        n = len(loop)
        for i in range(n):
            p, q = loop[i], loop[(i+1) % n]
            if flip:
                quad((q[0], q[1], z0), (p[0], p[1], z0),
                     (p[0], p[1], z1), (q[0], q[1], z1))
            else:
                quad((p[0], p[1], z0), (q[0], q[1], z0),
                     (q[0], q[1], z1), (p[0], p[1], z1))
    m.add(v, f, mat)


def roof_band(m, eave_ring, ridge_ring, inner_ring, eave, rise, mat):
    """Pitched roof over the band: two slopes meeting at the ridge loop."""
    n = len(eave_ring)
    v, f = [], []

    def tri(a, b, c):
        base = len(v)
        v.extend([a, b, c])
        f.append((base, base+1, base+2))
    for i in range(n):
        j = (i+1) % n
        o0, o1 = eave_ring[i], eave_ring[j]
        r0, r1 = ridge_ring[i], ridge_ring[j]
        q0, q1 = inner_ring[i], inner_ring[j]
        tri((o0[0], o0[1], eave), (o1[0], o1[1], eave), (r1[0], r1[1], eave+rise))
        tri((o0[0], o0[1], eave), (r1[0], r1[1], eave+rise), (r0[0], r0[1], eave+rise))
        tri((r0[0], r0[1], eave+rise), (r1[0], r1[1], eave+rise), (q1[0], q1[1], eave))
        tri((r0[0], r0[1], eave+rise), (q1[0], q1[1], eave), (q0[0], q0[1], eave))
    m.add(v, f, mat)


def ring_merlons(m, ring, z, mat, *, pitch=2.6, height=1.25):
    """Crenellation merlons along every outer edge of the ring."""
    for i in range(len(ring)):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % len(ring)]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < pitch * .8:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = -uy, ux                      # outward for CW winding
        count = max(1, round(length / pitch))
        step = length / count
        w = step * .46
        for k in range(count):
            t = (k + .5) * step
            cx, cy = ax + ux * t + nx * .12, ay + uy * t + ny * .12
            lower = [(cx + ux * s * w / 2 + nx * e * .25,
                      cy + uy * s * w / 2 + ny * e * .25, z)
                     for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            m.prism(lower, [(x, y, z + height) for x, y, _ in lower], mat)


def ring_crown(m, cx, cy, radius, z, mat, count=10):
    for i in range(count):
        ang = math.tau * i / count
        m.block(cx + radius * math.cos(ang), cy + radius * math.sin(ang), z,
                .55, .55, 1.2, mat)


def turret(m, a, cx, cy, radius, top, mat, lod, *, cone=None):
    """Round turret: shaft, cornice band, crenellated or copper cone crown."""
    sides = (12, 8, 6)[lod]
    a.round_stage(cx, cy, [(BASE, radius), (top - 1.6, radius)], mat, sides)
    a.round_stage(cx, cy, [(top - 1.6, radius + .35), (top - .8, radius + .35)],
                  a.trim, sides)
    if cone is not None and lod < 2:
        a.round_stage(cx, cy, [(top - .8, radius + .1), (cone, .12)],
                      a.copper, sides)
    else:
        a.round_stage(cx, cy, [(top - .8, radius + .05), (top, radius + .05)],
                      mat, sides)
        if lod < 2:
            ring_crown(m, cx, cy, radius - .2, top, mat)


def ring_machicolation(m, ring, z, mat, lod, *, pitch=2.6, proj=.42):
    """Corbel brackets carrying a machicolated parapet along every ring edge."""
    if lod != 0:
        return
    for i in range(len(ring)):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % len(ring)]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < pitch * .8:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = -uy, ux                      # outward for the clockwise ring
        count = max(1, round(length / pitch))
        step = length / count
        for k in range(count):
            t = (k + .5) * step
            cx, cy = ax + ux * t + nx * (proj * .52), ay + uy * t + ny * (proj * .52)
            m.block(cx, cy, z - proj, .44, .44, proj, mat, top=(.30, .34))


def bartizan(m, a, x, y, z0, radius, top, mat, lod, *, cone=None):
    """Corbelled corner bartizan turret with a crenellated or conical crown."""
    sides = (10, 8, 6)[lod]
    a.round_stage(x, y, [(z0 - 1.5, radius * .40), (z0, radius * .95)], mat, sides)
    a.round_stage(x, y, [(z0, radius * .95), (top - 1.2, radius)], mat, sides)
    a.round_stage(x, y, [(top - 1.2, radius + .18), (top - .58, radius + .18)],
                  a.trim, sides)
    if cone is not None and lod < 2:
        a.round_stage(x, y, [(top - .58, radius + .06), (cone, .10)], a.copper, sides)
    else:
        a.round_stage(x, y, [(top - .58, radius + .06), (top, radius + .06)], mat, sides)
        if lod < 2:
            ring_crown(m, x, y, radius - .10, top, mat, 8)


def mini_turret(m, a, x, y, radius, top, mat, lod, *, cone=None):
    """Slender crenellated accent turret standing on the eave line."""
    sides = (10, 8, 6)[lod]
    a.round_stage(x, y, [(top - 6.5, radius), (top - 1.1, radius)], mat, sides)
    a.round_stage(x, y, [(top - 1.1, radius + .22), (top - .5, radius + .22)],
                  a.trim, sides)
    if cone is not None and lod < 2:
        a.round_stage(x, y, [(top - .5, radius + .08), (cone, .1)], a.copper, sides)
    else:
        a.round_stage(x, y, [(top - .5, radius), (top, radius)], mat, sides)
        if lod < 2:
            ring_crown(m, x, y, max(.3, radius - .18), top, mat, count=8)


def build(m, lod):
    # Palette capped at <= 0.418 linear RGB (wave 43V): bright cream/ivory
    # stucco that never glares white, carved sandstone dressings and dark slate
    # roofs (the 1871 exterior).
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.418, .400, .352), trim=(.398, .340, .256),
                     roof=(.088, .104, .116))
    a.copper = material("Hluboka dark slate roofs", (.088, .104, .116), .70, .10,
                        double_sided=True)
    a.shell = material("Hluboka cream stucco shell", (.418, .400, .352), .93,
                       double_sided=True)
    a.iron = material("Conservatory wrought iron", (.150, .152, .150), .55, .55)
    render, dressing = a.shell, a.trim
    tan = material("Hluboka shutter panels", (.372, .262, .152), .9)
    terrace = material("Terrace ashlar", (.392, .368, .312), .95)
    court = material("Courtyard paving", (.404, .376, .318), .95)

    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.6))[lod]

    # The roof band follows the true ring; the courtyard floor is capped with
    # the convex hull of the (possibly self-touching) inner offset so the cap
    # stays valid and the projected plan stays solid for the fit check.
    inner = smooth_loop(offset_ring(ring, -DEPTH))
    ridge = smooth_loop(offset_ring(ring, -DEPTH * .5))
    eave_ring = offset_ring(ring, .4)

    # ---- wall band + pitched roof over an open courtyard -------------------
    band_walls(m, ring, inner, -2, EAVE, a.shell)
    # battered stone footing / terrace base on the downhill side (the terrain
    # covers it on the uphill side, so the -12 m footings never read as a
    # blank wall)
    foot = offset_ring(ring, .55)
    wall_ring(m, foot, BASE, 0.55, render)
    wall_ring(m, offset_ring(ring, .42), 0.55, 0.95, dressing)
    roof_band(m, eave_ring, ridge, inner, EAVE, RISE, a.copper)

    # cornice and crenellated parapet at the eave
    m.prism([(x, y, EAVE - .7) for x, y in offset_ring(ring, .3)],
            [(x, y, EAVE + .05) for x, y in offset_ring(ring, .3)], dressing)
    if lod < 2:
        ring_machicolation(m, offset_ring(ring, .42), EAVE - .72, dressing, lod)
        ring_merlons(m, offset_ring(ring, .3), EAVE + .05, render)

    # courtyard floor at grade: a centroid fan over the inner loop keeps the
    # projected plan solid (the whole ring reads filled) for the fit check
    ccx = sum(p[0] for p in inner) / len(inner)
    ccy = sum(p[1] for p in inner) / len(inner)
    v, f = [], []

    def tri(a, b, c):
        base = len(v)
        v.extend([a, b, c])
        f.append((base, base+1, base+2))
    n = len(inner)
    for i in range(n):
        p, q = inner[i], inner[(i + 1) % n]
        tri((ccx, ccy, .6), (p[0], p[1], .6), (q[0], q[1], .6))
        tri((p[0], p[1], BASE), (q[0], q[1], BASE), (q[0], q[1], .6))
        tri((p[0], p[1], BASE), (q[0], q[1], .6), (p[0], p[1], .6))
    m.add(v, f, court)

    # ---- end pavilions, corner turrets and the small copper spire ----------
    # The checked front views show prominent round crenellated end towers
    # rising above the range roofs, so the pavilions stand at ~25 m.
    turret(m, a, -50.5, -4, 7.2, 25.0, render, lod)
    turret(m, a, 50, -6, 7.2, 25.0, render, lod)
    turret(m, a, -35, 26, 4.6, 21.5, render, lod)
    turret(m, a, 36, -2, 4.0, 20.5, render, lod, cone=27.0)
    a.stage(-16, -13, 4.4, 4.4, EAVE - 2, 24, corners=False, stone=render)
    a.round_stage(-16, -13, [(24, 2.5), (27.5, 1.9), (33.5, .1)], a.copper, 8)

    # ---- the main tower: round shaft, crenellated crown at 52 m ------------
    tx, ty = 8, -14
    tsides = (16, 12, 8)[lod]
    a.round_stage(tx, ty, [(BASE, 5.6), (30, 5.4), (34, 5.0)], render, tsides)
    if lod < 2:
        for i in range(8):                    # dressing shafts on the corners
            ang = math.tau * i / 8 + math.pi / 8
            m.block(tx + 5.1 * math.cos(ang), ty + 5.1 * math.sin(ang), 2,
                    .8, .8, 31, dressing)
    a.round_stage(tx, ty, [(34, 5.9), (35.6, 5.9)], dressing, tsides)  # corbel
    a.round_stage(tx, ty, [(35.6, 4.7), (46, 4.6)], render, tsides)
    # moulded string courses and the corbelled machicolation under the crown
    a.round_stage(tx, ty, [(35.6, 4.78), (36.0, 4.78)], dressing, tsides)
    a.round_stage(tx, ty, [(44.9, 4.66), (45.2, 4.66)], dressing, tsides)
    if lod < 2:
        for i in range(16):
            ang = math.tau * i / 16 + math.pi / 16
            m.block(tx + 4.72 * math.cos(ang), ty + 4.72 * math.sin(ang),
                    44.9, .42, .42, .95, dressing, top=(.30, .30))
        for i in range(4):
            ang = math.pi / 4 + math.tau * i / 4
            a.arch(face(tx + 4.35 * math.cos(ang), ty + 4.35 * math.sin(ang), 0,
                        math.cos(ang), math.sin(ang)), 0, 38.2, 1.2, 3.0,
                   pane=a.glass)
    if lod == 0:
        tower_face = face(tx, ty - 4.7, 0, 0, -1)
        a.arch(tower_face, 0, 37.5, 1.5, 3.4)
        a.arch(tower_face, 0, 42.5, 1.3, 2.6)
        m.block(tx, ty - 5.15, 46.6, 2.6, .3, 2.6, dressing)   # clock surround
        m.block(tx, ty - 5.4, 47.0, 1.9, .2, 1.9, a.dark)      # clock face
    a.round_stage(tx, ty, [(46, 5.3), (47.4, 5.3)], dressing, tsides)
    a.round_stage(tx, ty, [(47.4, 5.0), (50.6, 5.0)], render, tsides)
    if lod < 2:
        ring_crown(m, tx, ty, 4.7, 50.6, render, 8)
        for i in (-1, 1):
            for j in (-1, 1):
                pinnacle(m, tx + i * 4.4, ty + j * 4.4, 50.6, .9, 3.4,
                         dressing, lod)
        # four corner bartizan turrets around the watchtower crown
        for i in range(4):
            ang = math.pi / 4 + math.tau * i / 4
            bartizan(m, a, tx + 4.95 * math.cos(ang), ty + 4.95 * math.sin(ang),
                     45.0, .62, 50.3, render, lod, cone=52.6)
        # open watch gallery windows on the crown stage
        for i in range(8):
            ang = math.tau * i / 8 + math.pi / 8
            a.arch(face(tx + 4.95 * math.cos(ang), ty + 4.95 * math.sin(ang), 0,
                        math.cos(ang), math.sin(ang)), 0, 47.9, .95, 2.2,
                   pane=a.dark)

    # ---- west front: gate bay, portal, oriel, coat of arms -----------------
    m.block(-5, -30.5, BASE, 14, 7, 21.5 - BASE, render)
    m.block(-5, -30.5, 21.5, 14.4, 7.4, .85, render)
    if lod < 2:
        m.prism([(-12, -34.2, 22.35), (2, -34.2, 22.35), (2, -33.6, 22.35),
                 (-12, -33.6, 22.35)],
                [(-12, -34.2, 23.2), (2, -34.2, 23.2), (2, -33.6, 23.2),
                 (-12, -33.6, 23.2)], render)
        for x in range(-11, 2, 3):
            m.block(x, -33.9, 23.2, 1.3, .5, 1.2, render)
    gate = face(-5, -34.0, 0, 0, -1)
    a.arch(gate, 0, .6, 3.6, 6.2, pane=a.dark)          # portal
    m.block(-5, -35.2, 7.4, 5.2, 2.6, .5, dressing)      # oriel balcony
    a.round_stage(-5, -35.4, [(7.9, 2.5), (14.2, 2.5)], render, 3, 0)
    m.block(-5, -35.6, 14.2, 4.6, 2.2, .6, dressing)
    m.block(-5, -34.2, 15.6, 2.8, .5, 3.2, dressing)     # coat-of-arms slab
    m.block(-5, -34.4, 16.1, 2.0, .3, 2.2, a.dark)
    if lod == 0:
        for u in (-3.6, 3.6):
            m.block(-5 + u, -34.15, 8.2, 1.5, .35, 2.6, tan)

    # ---- Gothic oriel bays flanking the gate front -------------------------
    if lod < 2:
        for ox in (-10.4, 0.4):
            m.block(ox, -34.0, 7.4, 2.4, 1.0, 1.0, dressing, top=(1.9, .8))
            m.block(ox, -34.5, 8.4, 2.9, 1.7, 4.9, render)
            m.block(ox, -34.5, 13.1, 3.4, 2.1, .45, dressing)
            for nx, ny in ((0, -1), (-1, 0), (1, 0)):
                a.arch(face(ox + nx * 1.45, -34.5 + ny * .85, 0, nx, ny), 0, 9.0,
                       1.15, 2.9, pane=a.glass)
            m.add([(ox - 1.85, -35.7, 13.55), (ox + 1.85, -35.7, 13.55),
                   (ox + 1.85, -33.3, 13.55), (ox - 1.85, -33.3, 13.55),
                   (ox - 0.6, -34.5, 15.6), (ox + 0.6, -34.5, 15.6)],
                  [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], a.copper)
            if lod == 0:
                m.block(ox, -34.5, 15.5, .34, .34, .9, dressing)

    # ---- courtyard wing and the glazed ironwork conservatory ---------------
    if lod < 2:
        a.range(-15, 4, 24, 7.2, 0, 11.2, 16.0, render, roof=a.copper,
                bay_pitch=4.2)
        if lod == 0:
            for px in (-25.0, -19.0, -13.0, -7.0, -1.0):
                m.block(px, 7.9, 11.2, 1.0, 1.0, 2.2, dressing)
                m.block(px, 7.9, 13.4, 1.2, 1.2, .22, dressing)
        # glazed conservatory: stone base, iron posts, glass walls and roof
        m.block(34, 4, 0, 13.6, 6.8, .85, terrace)
        m.block(34, 4, .85, 14.0, 7.2, .28, dressing)
        for px in (27.4, 30.8, 34.0, 37.2, 40.6):
            for py in (0.8, 7.2):
                m.block(px, py, 1.13, .26, .26, 4.9, a.iron)
        for px in (27.4, 40.6):
            m.block(px, 4.0, 1.13, .26, 6.6, 4.9, a.iron)
        for nx, ny, span in ((0, -1, 13.4), (0, 1, 13.4), (-1, 0, 6.6), (1, 0, 6.6)):
            f = face(34 + nx * 6.9, 4 + ny * 3.4, 0, nx, ny)
            m.add([f(-span / 2, 1.13, .02), f(span / 2, 1.13, .02),
                   f(span / 2, 5.9, .02), f(-span / 2, 5.9, .02)],
                  [(0, 1, 2, 3)], a.glass)
            for k in range(1, 4):
                fz = 1.13 + 4.77 * k / 4
                m.beam(f(-span / 2, fz, .06), f(span / 2, fz, .06), .12, a.iron,
                       sides=4)
        m.add([(27.3, 0.6, 6.0), (40.7, 0.6, 6.0), (40.7, 7.4, 6.0),
               (27.3, 7.4, 6.0), (34.0, 4.0, 8.4)],
              [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], a.glass)
        m.beam((27.3, 0.6, 6.0), (40.7, 0.6, 6.0), .16, a.iron, sides=4)
        m.beam((27.3, 7.4, 6.0), (40.7, 7.4, 6.0), .16, a.iron, sides=4)
        m.beam((34.0, 4.0, 8.35), (34.0, 4.0, 8.4), .16, a.iron, sides=4)

    # ---- window bays on the ring's outer front and rear faces --------------
    if lod < 2:
        for i in range(len(ring)):
            ax, ay = ring[i]
            bx, by = ring[(i + 1) % len(ring)]
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy)
            nx, ny = -dy / length, dx / length     # outward
            if ny > -.4 or length < 5:
                continue
            mx, my = (ax + bx) / 2, (ay + by) / 2
            if abs(mx + 5) < 9 and my < -26:       # keep clear of the gate bay
                continue
            f = face(mx, my, 0, nx, ny)
            bays = max(1, round(length / (4.0 if lod == 0 else 6.5)))
            for k in range(bays):
                u = length * ((k + .5) / bays - .5)
                a.arch(f, u, 2.6, 1.5, 3.4, pane=a.glass)
                if lod == 0:
                    a.arch(f, u, 8.6, 1.3, 3.0, pane=a.glass)

    # ---- skyline accents: crenellated turrets and pinnacles ----------------
    # Bays stand on real ring edges whose outward normal faces front (-Y) or
    # rear (+Y), so none of them float off the wall; spacing keeps ~15-20 m.
    if lod < 2:
        taken = []
        for i in range(len(ring)):
            ax, ay = ring[i]
            bx, by = ring[(i + 1) % len(ring)]
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy)
            nx, ny = -dy / length, dx / length
            if length < 6 or abs(ny) < .7:
                continue
            mx, my = (ax + bx) / 2, (ay + by) / 2
            if ny < 0 and abs(mx + 5) < 8:      # keep the gate bay clear
                continue
            if any(abs(mx - px) < 7 and abs(my - py) < 4 for px, py in taken):
                continue
            taken.append((mx, my))
            mini_turret(m, a, mx + nx * .4, my + ny * .4, 1.5, EAVE + 4.2,
                        render, lod)
            if lod == 0:
                pinnacle(m, mx + nx * .4, my + ny * .4, EAVE + 4.2, .7, 2.6,
                         dressing, lod)
        # slender copper-capped pinnacles at the four plan corners
        corners = [max(ring, key=lambda p: p[0] + p[1]),
                   min(ring, key=lambda p: p[0] + p[1]),
                   max(ring, key=lambda p: p[0] - p[1]),
                   min(ring, key=lambda p: p[0] - p[1])]
        for cx, cy in corners:
            mini_turret(m, a, cx, cy, 1.7, EAVE + 5.0, render, lod,
                        cone=EAVE + 9)
            if lod == 0:
                pinnacle(m, cx, cy, EAVE + 5.0, .7, 2.4, dressing, lod)

    # ---- terrace and steps in front of the gate ----------------------------
    m.block(-5, -33.4, -10, 36, 3.2, 10.0, terrace)
    m.block(-5, -33.4, 0, 36.6, 3.6, .5, dressing)
    for i in range(3):
        m.block(-5, -35.2 - i * 1.0, -10, 6 - i * 1.2, 1.0,
                10.2 - i * 3.2, terrace)


if __name__ == "__main__":
    export("hluboka-castle", SIZE, build, grade=(-5, -30))