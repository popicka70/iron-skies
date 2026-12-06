"""Mir Castle (spec 0010, Belarus batch) — 1944 state.

The 1522-founded Radziwill palace-castle: five round towers (four corner,
one gate) joined by a curtain square about 75 m per side, with the
three-storey Renaissance palace attached to the north and east court faces.

1944 state (evidence in docs/art/landmark-references.md, R30): the
masonry stands complete but the castle was long neglected and "partly
roofless" after 19th-20th century decay and the WWII ghetto use:
post-1944 residents occupied only the rooms fit for habitation (the last
family left in 1962), the 1971 conservation covered the walls only, and
the 1978 restoration decision implies the palace roofs had to be
reconstructed from archival images.  The pre-war PD photographs (IS PAN
1901-39, Wikimedia Commons) show the tower tents standing, so this model
keeps the five tent roofs and renders the palace wings as roofless shells
with their window rows open to the sky.

Massing from the OSM tower ways (229530949-52/55, circle fits about the
way centroids, r 5.75-6.46 m) and the PD photographs: smooth white
plastered cylinders with a wide-eaved low dark tent (apex 29 m, gate
31.5 m), curtain walk 11.5 m, palace wings 11.5 m deep-footed three
storeys with rectangular window rows on the court faces.

Frame: the model is authored in the placement frame of the manual toml
rectangle (heading 100.86 deg, 83.213 x 75.818 m); +X runs along the
north wall NW->NE, origin at the plan bbox centre.  Tower centres and the
wall lines come from mir_frame.py (shapely circle fits of the OSM rings).
Ground: the castle hill is taken by the terrain; footings seat 2.5 m
below the sampled grade.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_bratislava_ruin import court_floor
from build_hluboka_castle import band_walls, dedupe, offset_ring
from landmark_mesh import export, material

SIZE = (83.213, 75.818)     # the manual ring's oriented envelope
BASE = -2.5                 # footings below the sampled grade
WALL_TOP = 11.5             # curtain walk (sources: walls 10-12 m)
SHAFT_TOP = 21.5            # corner-tower shaft top
GATE_TOP = 23.5             # gate tower shaft top (six storeys)

# OSM circle fits about the way centroids, in the placement frame:
# centre, radius.
TOWERS = {
    "gate": ((-33.01, 0.28), 6.29),
    "se": ((31.64, -30.95), 6.36),
    "ne": ((34.55, 30.85), 6.46),
    "nw": ((-29.37, 30.56), 5.90),
    "sw": ((-35.26, -30.63), 5.75),
}

# Curtain wall centre lines between tower centres (gate mid-west).
WALLS = [("sw", "se"), ("se", "ne"), ("ne", "nw"), ("nw", "gate"),
         ("gate", "sw")]
WALL_OUT, WALL_IN = 1.0, 2.0    # faces outside/inside the centre line

# Palace wings (roofless shells): court-face line, extent along it, depth.
# North wing face at y = 20.8 against the curtain inner face; east wing
# face at x = 23.5; the two shells overlap at the north-east corner.
PALACE_N = ((-29.37, 20.8), (34.55, 20.8), 7.8)
PALACE_E = ((23.5, -30.95), (23.5, 30.85), 7.5)

# Window rows on the palace court faces: (z sill, height), pitch metres.
ROWS = [(1.6, 1.9), (5.0, 1.9), (8.4, 1.9)]
PITCH = 3.4


def circle(cx, cy, r, segs):
    return [(cx + math.cos(math.tau * i / segs) * r,
             cy + math.sin(math.tau * i / segs) * r)
            for i in range(segs)]


def cone(m, cx, cy, z, r, h, mat, segs):
    verts = [(cx + math.cos(math.tau * i / segs) * r,
              cy + math.sin(math.tau * i / segs) * r, z)
             for i in range(segs)] + [(cx, cy, z + h)]
    m.add(verts, [[i, (i + 1) % segs, segs] for i in range(segs)], mat)


def wall_band(m, a, b, z0, z1, mat):
    """Straight curtain segment from tower centre a to b (ends buried)."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    l = math.hypot(ux, uy)
    ux, uy = ux / l, uy / l
    nx, ny = uy, -ux
    ext = 1.5   # run the ends into the towers
    ax, ay = a[0] - ux * ext, a[1] - uy * ext
    bx, by = b[0] + ux * ext, b[1] + uy * ext

    def quad(p, q, w, flip):
        ox, oy = nx * w, ny * w
        if flip:
            m.add([(q[0] + ox, q[1] + oy, z0), (p[0] + ox, p[1] + oy, z0),
                   (p[0] + ox, p[1] + oy, z1), (q[0] + ox, q[1] + oy, z1)],
                  [(0, 1, 2, 3)], mat)
        else:
            m.add([(p[0] + ox, p[1] + oy, z0), (q[0] + ox, q[1] + oy, z0),
                   (q[0] + ox, q[1] + oy, z1), (p[0] + ox, p[1] + oy, z1)],
                  [(0, 1, 2, 3)], mat)
    quad((ax, ay), (bx, by), WALL_OUT, False)
    quad((ax, ay), (bx, by), -WALL_IN, True)
    # walk cap
    m.add([(ax + nx * WALL_OUT, ay + ny * WALL_OUT, z1),
           (bx + nx * WALL_OUT, by + ny * WALL_OUT, z1),
           (bx - nx * WALL_IN, by - ny * WALL_IN, z1),
           (ax - nx * WALL_IN, ay - ny * WALL_IN, z1)],
          [(0, 1, 2, 3)], mat)


def dark_quad(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    """One dark window panel straddling a flat face."""
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] +
          [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def build(mesh, lod):
    plaster = material("Mir plaster", (.87, .85, .79), .9)
    trim = material("Mir dressings", (.78, .76, .70), .88)
    roof = material("Mir tent roofs", (.36, .17, .11), .8)
    dark = material("Window void", (.06, .05, .045), .98, double_sided=True)
    court = material("Court earth", (.40, .36, .29), .97)
    m = mesh

    segs = {0: 24, 1: 16, 2: 10}[lod]

    # curtain wall segments
    for ka, kb in WALLS:
        wall_band(m, TOWERS[ka][0], TOWERS[kb][0], BASE, WALL_TOP, plaster)
    if lod < 2:
        # cornice strip under the walk
        for ka, kb in WALLS:
            a, b = TOWERS[ka][0], TOWERS[kb][0]
            ux, uy = b[0] - a[0], b[1] - a[1]
            l = math.hypot(ux, uy)
            ux, uy = ux / l, uy / l
            nx, ny = uy, -ux
            for w, flip in ((WALL_OUT + .12, False), (-WALL_IN - .12, True)):
                p, q = (a[0] - ux * 1.5, a[1] - uy * 1.5), (b[0] + ux * 1.5, b[1] + uy * 1.5)
                ox, oy = nx * w, ny * w
                m.add([(p[0] + ox, p[1] + oy, WALL_TOP - .7),
                       (q[0] + ox, q[1] + oy, WALL_TOP - .7),
                       (q[0] + ox, q[1] + oy, WALL_TOP),
                       (p[0] + ox, p[1] + oy, WALL_TOP)],
                      [(0, 1, 2, 3)] if not flip else [(3, 2, 1, 0)], trim)

    # corner towers: plain plastered cylinders, cornice, tent roofs
    for name in ("sw", "nw", "ne", "se"):
        (cx, cy), r = TOWERS[name]
        outer = circle(cx, cy, r, segs)
        inner = circle(cx, cy, r - 2.2, segs)
        band_walls(m, outer, inner, BASE, SHAFT_TOP, plaster)
        m.add([(x, y, SHAFT_TOP) for x, y in outer] +
              [(x, y, SHAFT_TOP) for x, y in inner][::-1],
              [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i)
               for i in range(segs)], plaster)
        if lod < 2:
            band_walls(m, circle(cx, cy, r + .15, segs),
                       circle(cx, cy, r - .1, segs), SHAFT_TOP - .8,
                       SHAFT_TOP, trim)
        cone(m, cx, cy, SHAFT_TOP, r + 1.0, 6.0, roof, {0: 16, 1: 10, 2: 6}[lod])

    # gate tower: cylinder with a west-east passage (openings low on both
    # faces), arcade band above, tent roof
    (gx, gy), gr = TOWERS["gate"]
    gseg = {0: 32, 1: 20, 2: 12}[lod]
    if lod == 2:
        band_walls(m, circle(gx, gy, gr, gseg),
                   circle(gx, gy, gr - 2.2, gseg), BASE, GATE_TOP, plaster)
    else:
        gap = math.radians(22)
        v, f = [], []

        def strip(pa, pb, r, z0):
            base = len(v)
            v.extend([(pa[0] * r + gx, pa[1] * r + gy, z0),
                      (pb[0] * r + gx, pb[1] * r + gy, z0),
                      (pb[0] * r + gx, pb[1] * r + gy, GATE_TOP),
                      (pa[0] * r + gx, pa[1] * r + gy, GATE_TOP)])
            f.append((base, base + 1, base + 2, base + 3))

        for i in range(gseg):
            a, b = math.tau * i / gseg, math.tau * (i + 1) / gseg
            mid = (a + b) / 2
            # opening sectors around the west and east faces start at 4.6 m
            z0 = 4.6 if abs(math.cos(mid)) > math.cos(gap) else BASE
            strip((math.cos(a), math.sin(a)), (math.cos(b), math.sin(b)),
                  gr, z0)
            strip((math.cos(b), math.sin(b)), (math.cos(a), math.sin(a)),
                  gr - 2.2, z0)
        # jambs: radial side walls of the two openings
        for edge in (gap, math.pi - gap, math.pi + gap, math.tau - gap):
            ca, sa = math.cos(edge), math.sin(edge)
            base = len(v)
            v.extend([(gx + ca * (gr - 2.2), gy + sa * (gr - 2.2), BASE),
                      (gx + ca * gr, gy + sa * gr, BASE),
                      (gx + ca * gr, gy + sa * gr, 4.6),
                      (gx + ca * (gr - 2.2), gy + sa * (gr - 2.2), 4.6)])
            f.append((base, base + 1, base + 2, base + 3))
        m.add(v, f, plaster)
        # the passage: dark prism flush with both faces
        tx0, tx1 = gx - gr + .3, gx + gr - .3
        ty0, ty1, tz = gy - 1.7, gy + 1.7, 3.6
        v = [(tx0, ty0, BASE), (tx1, ty0, BASE), (tx1, ty1, BASE), (tx0, ty1, BASE),
             (tx0, ty0, tz), (tx1, ty0, tz), (tx1, ty1, tz), (tx0, ty1, tz)]
        f = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
             (4, 5, 6, 7)]
        m.add(v, f, dark)
    # top cap + arcade band + tent
    m.add([(x, y, GATE_TOP) for x, y in circle(gx, gy, gr, gseg)] +
          [(x, y, GATE_TOP) for x, y in circle(gx, gy, gr - 2.2, gseg)][::-1],
          [(i, (i + 1) % gseg, gseg + (i + 1) % gseg, gseg + i)
           for i in range(gseg)], plaster)
    if lod < 2:
        band_walls(m, circle(gx, gy, gr + .15, gseg),
                   circle(gx, gy, gr - .1, gseg), GATE_TOP - .8, GATE_TOP, trim)
        # blind arcade: shallow dark recesses under the eaves, four faces
        for k in range(8):
            ang = math.tau * k / 8 + math.pi / 8
            if abs(math.sin(ang)) > .9:
                continue
            px = gx + math.cos(ang) * gr
            py = gy + math.sin(ang) * gr
            dark_quad(m, px, py, -math.sin(ang), math.cos(ang),
                      math.cos(ang), math.sin(ang), GATE_TOP - 4.6, 1.5, 3.0,
                      dark, .10)
    cone(m, gx, gy, GATE_TOP, gr + 1.0, 6.5, roof, {0: 16, 1: 10, 2: 6}[lod])

    # palace wings: roofless three-storey shells, court faces windowed
    for (x0, y0), (x1, y1), depth in (PALACE_N, PALACE_E):
        if x0 == x1:   # east wing, face normal -X
            ux, uy, nx, ny = 0.0, 1.0, -1.0, 0.0
        else:          # north wing, face normal -Y
            ux, uy, nx, ny = 1.0, 0.0, 0.0, -1.0
        # court face band (solid shell wall)
        m.add([(x0, y0, BASE), (x1, y1, BASE), (x1, y1, WALL_TOP),
               (x0, y0, WALL_TOP)], [(0, 1, 2, 3)], plaster)
        # outer face buried against the curtain; end returns
        ex0, ey0 = x0 - nx * depth, y0 - ny * depth
        ex1, ey1 = x1 - nx * depth, y1 - ny * depth
        m.add([(x0, y0, BASE), (ex0, ey0, BASE), (ex0, ey0, WALL_TOP),
               (x0, y0, WALL_TOP)], [(0, 1, 2, 3)], plaster)
        m.add([(x1, y1, BASE), (ex1, ey1, BASE), (ex1, ey1, WALL_TOP),
               (x1, y1, WALL_TOP)], [(0, 1, 2, 3)], plaster)
        # open top: rim cap so the shell reads wall-like from above
        m.add([(x0, y0, WALL_TOP), (x1, y1, WALL_TOP),
               (ex1, ey1, WALL_TOP), (ex0, ey0, WALL_TOP)],
              [(0, 1, 2, 3)], trim)
        if lod < 2:
            # cornice under the rim + three window rows
            m.add([(x0 + ox * .10, y0 + oy * .10, WALL_TOP - .6),
                   (x1 + ox * .10, y1 + oy * .10, WALL_TOP - .6),
                   (x1 + ox * .10, y1 + oy * .10, WALL_TOP),
                   (x0 + ox * .10, y0 + oy * .10, WALL_TOP)],
                  [(0, 1, 2, 3)], trim)
            length = math.hypot(x1 - x0, y1 - y0)
            n = int(length // PITCH)
            for row, (zh, wh) in enumerate(ROWS):
                for i in range(1, n):
                    t = i / n
                    wx, wy = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                    dark_quad(m, wx, wy, ux, uy, nx, ny, zh, 1.3, wh,
                              dark, .14 if lod == 0 else .08)
                    for zs2, zh2 in ((zh - .18, .18), (zh + wh, .18)):
                        m.add([(wx - ux * .85 + ox * .06, wy - uy * .85 + oy * .06, zs2),
                               (wx + ux * .85 + ox * .06, wy + uy * .85 + oy * .06, zs2),
                               (wx + ux * .85 + ox * .06, wy + uy * .85 + oy * .06, zs2 + zh2),
                               (wx - ux * .85 + ox * .06, wy - uy * .85 + oy * .06, zs2 + zh2)],
                              [(0, 1, 2, 3)], trim)
            # string courses between storeys
            for zs in (4.7, 8.1):
                m.add([(x0 + ox * .08, y0 + oy * .08, zs),
                       (x1 + ox * .08, y1 + oy * .08, zs),
                       (x1 + ox * .08, y1 + oy * .08, zs + .3),
                       (x0 + ox * .08, y0 + oy * .08, zs + .3)],
                      [(0, 1, 2, 3)], trim)

    # chimney stacks standing on the roofless palace rims
    if lod < 2:
        for cxq, cyq in ((-24.0, 24.7), (26.0, 24.7), (27.2, -24.0)):
            m.block(cxq, cyq, WALL_TOP, 1.0, 1.0, 2.2, trim)

    # courtyard floor at grade over the whole square
    inner = [(-33.16, -28.64), (-30.42, -0.22), (-27.65, 28.56),
             (32.45, 28.84), (29.73, -28.94)]
    court_floor(m, dedupe(inner), court)

    # the 16th-century earth rampart: a low ground-coloured berm around the
    # curtain (UNESCO/mirzamak.by: irregular quadrilateral of earthworks with
    # small bastions at the corners).  Kept at +0.5 m so the terrain hides it,
    # per the Nesvizh earthwork rule; it is not a visible terrace.
    if True:
        poly = [TOWERS[k][0] for k in ("sw", "gate", "nw", "ne", "se")]
        berm_out = offset_ring(poly, 6.0)
        berm_in = offset_ring(poly, 1.0)
        v, f = [], []
        n = len(berm_out)
        for i in range(n):
            a, b = berm_out[i], berm_out[(i + 1) % n]
            c, d = berm_in[(i + 1) % n], berm_in[i]
            base = len(v)
            v.extend([(a[0], a[1], BASE), (b[0], b[1], BASE),
                      (c[0], c[1], 0.5), (d[0], d[1], 0.5)])
            f.append((base, base + 1, base + 2, base + 3))
            base = len(v)
            v.extend([(a[0], a[1], 0.5), (b[0], b[1], 0.5),
                      (c[0], c[1], 0.5), (d[0], d[1], 0.5)])
            f.append((base, base + 3, base + 2, base + 1))
        m.add(v, f, court)


if __name__ == "__main__":
    export("mir-castle", SIZE, build)