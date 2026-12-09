"""Lublin castle: neo-Gothic ward, Romanesque round donjon, Holy Trinity chapel.

The plan is the pinned OSM ward ring way/48500136 ("Zamek w Lublinie")
transcribed into the oriented-envelope model frame (scratch/ring_to_model.py,
heading 344 deg): a U-shaped ward open to the south-west (-Y) with the 14th
century round donjon bulging from the inner face of the west range and the
cream gatehouse closing the ward mouth.  Model axes: +X towards the north
range, the ward mouth towards -Y.

Facts (docs/art/landmark-references.md): the Gothic donjon (from 1341) is the
round brick tower with a corbelled cornice and conical cap seen in the 1860
print; the courtyard ranges were rebuilt as the 1824-26 starosta/prison wings
with arcaded ground floors, white trim and zinc roofs (checked courtyard
photo); the entrance gatehouse with its twin crenellated turrets and oculus
pair is cream plaster (checked 2015 photo).  The Gothic Holy Trinity Chapel
stands against the north range with its stepped gable and tall traceried
windows.  Lublin was largely undamaged in 1944, so the standing appearance is
the 1944 exterior.  Colours read off the checked photos: pale cream stucco,
white trim, blue-grey zinc roofs, and the donjon's brick-red banded masonry.

Wave 43F (model-only): inside the unchanged ward ring, gate prism, footings
and 31.2 m donjon envelope, the ward gains a battered plinth, moulded string
courses, a corbelled cornice, individual merlons, stepped Gothic buttresses,
pointed traceried window bays on both faces and a taller central gate tower
with a stepped gable; the donjon gains Romanesque masonry banding, slit and
arched windows, a corbelled cornice and a conical cap; and the Holy Trinity
Chapel is added as a stepped-gable Gothic volume with tall traceried windows,
buttresses and a flèche.  Light stucco is capped at <=0.43 linear RGB;
0 textures.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import section

SIZE = (64.4, 116.6)
BASE = -6
EAVE = 12.5          # wing eaves under the crenellated parapet
PARAPET = 14.0
DONJON = (-20.6, -3.1)
DONJON_R = 6.3

# Pinned OSM ward ring way/48500136, model-frame metres (origin at the
# oriented envelope centre, +X towards the north range, mouth towards -Y).
RING = [
    (32.2, 51.8), (32.2, 54.3), (29.5, 54.4), (29.5, 53.6), (10.3, 53.9),
    (10.4, 55.3), (11.0, 55.7), (11.1, 57.2), (10.4, 57.8), (9.1, 57.8),
    (8.4, 57.2), (2.7, 57.3), (-4.1, 57.3), (-4.9, 58.3), (-6.4, 58.2),
    (-6.9, 57.5), (-6.8, 56.3), (-6.2, 55.7), (-6.2, 54.4), (-25.3, 54.8),
    (-25.3, 55.7), (-28.0, 55.8), (-28.0, 54.0), (-28.1, 53.1), (-26.9, 53.1),
    (-28.5, 6.2), (-32.1, 6.2), (-32.2, -8.8), (-29.1, -8.9), (-31.1, -55.6),
    (-32.2, -55.7), (-32.1, -58.2), (-29.5, -58.3), (-29.5, -57.5),
    (-18.7, -57.9), (-19.7, -43.2), (-17.8, -11.4), (-19.6, -11.1),
    (-21.1, -10.5), (-22.3, -9.6), (-23.5, -8.6), (-24.3, -7.4), (-25.0, -6.0),
    (-25.4, -4.5), (-25.4, -3.0), (-25.2, -1.4), (-24.8, 0.0), (-24.0, 1.4),
    (-23.0, 2.5), (-21.8, 3.5), (-20.5, 4.2), (-18.9, 4.7), (-17.5, 4.8),
    (-16.2, 42.3), (-7.8, 41.9), (2.6, 41.5), (18.5, 40.9), (16.6, -3.3),
    (14.8, -43.3), (10.2, -43.2), (9.7, -55.5), (26.7, -56.5), (27.1, -49.6),
    (30.3, -49.6), (32.2, -10.6), (29.0, -10.6), (30.8, 51.7),
]
# Outer (ward-side) boundary index ranges for merlons, and the inner
# (courtyard-side) range for the arcade/balustrade.
OUT_WEST = range(25, 35)
OUT_NORTH = range(1, 25)
OUT_EAST = range(60, 67)
OUTER = list(range(0, 35)) + list(range(60, 67)) + [0]
INNER = range(37, 60)

# Gatehouse prism: the ward-mouth polygon between the two ring arm feet
# (ring indices 33..37 and 54..56), so the plan stays inside the pinned ring.
GATE = [(-18.7, -57.9), (-19.3, -49.9), (10.0, -49.9), (9.7, -55.5)]


def inset_ring(ring, d):
    """Offset a CCW ring inward by ``d`` (mitered), so surface details proud
    of the wall stay inside the pinned OSM footprint."""
    n = len(ring)
    out = []
    for i in range(n):
        a, p, b = ring[i - 1], ring[i], ring[(i + 1) % n]
        u1 = (p[0] - a[0], p[1] - a[1])
        u2 = (b[0] - p[0], b[1] - p[1])
        l1 = math.hypot(*u1) or 1.0
        l2 = math.hypot(*u2) or 1.0
        n1 = (-u1[1] / l1, u1[0] / l1)
        n2 = (-u2[1] / l2, u2[0] / l2)
        mx, my = n1[0] + n2[0], n1[1] + n2[1]
        ml = math.hypot(mx, my)
        if ml < 1e-6:
            mx, my = n1
            ml = 1.0
        mx, my = mx / ml, my / ml
        k = d / max(0.40, mx * n1[0] + my * n1[1])
        out.append((p[0] + mx * k, p[1] + my * k))
    return out


RING_IN = inset_ring(RING, 0.55)

OUTER_CHAINS = ([RING[i] for i in OUTER],)


def band_ring(m, ring, z0, z1, mat):
    v, f = [], []
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        (x0, y0), (x1, y1) = ring[i], ring[j]
        base = len(v)
        v.extend([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, mat)


def merlons(m, chain, z, mat, pitch, size=(1.3, .7, 1.1)):
    for (x0, y0), (x1, y1) in zip(chain, chain[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg < 0.5:
            continue
        n = max(1, int(seg / pitch))
        for k in range(n):
            t = (k + 0.5) / n
            m.block(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, z,
                    size[0], size[1], size[2], mat)


def segments(chain):
    for (x0, y0), (x1, y1) in zip(chain, chain[1:]):
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if ln > 0.6:
            yield (x0, y0), (x1, y1), dx / ln, dy / ln, ln



def bay(m, f, u, z, w, h, dark, trim, lod, *, lights=1, frame=.17):
    """Pointed window bay: stone surround plate behind a dark glass plate."""
    r = w / 2
    spring = max(0.3, h - r * 1.04)
    n = (5, 3, 2)[lod]

    def outline(rad, dz):
        pts = [(-rad, -dz), (rad, -dz), (rad, spring)]
        pts += [(rad * math.cos(t), spring + rad * 1.04 * math.sin(t))
                for t in (math.pi * i / n for i in range(1, n))]
        pts += [(-rad, spring)]
        return pts

    outer = outline(r + frame, frame)
    m.add([f(u + a, z + b, .03) for a, b in outer],
          [tuple(range(len(outer)))], trim)
    inner = outline(r, 0.0)
    m.add([f(u + a, z + b, .07) for a, b in inner],
          [tuple(range(len(inner)))], dark)
    if lod == 0 and lights > 1:
        m.beam(f(u, z, .09), f(u, z + spring, .09), .09, trim)
        m.beam(f(u - r, z + spring * .55, .09),
               f(u + r, z + spring * .55, .09), .08, trim)


def buttress(m, x, y, ux, uy, z, top, stone, trim, w=1.05, d=0.95,
             simple=False):
    """Stepped Gothic buttress standing on the outer face."""
    nx, ny = uy, -ux                      # outward for the CCW ring
    m.block(x + nx * d / 2, y + ny * d / 2, z, w, d, top - z, stone,
            top=(w * .72, d * .72))
    m.block(x + nx * (d / 2 + .05), y + ny * (d / 2 + .05), top - .55,
            w * 1.06, d * 1.06, .55, trim)
    if not simple and top > z + 4:
        m.block(x + nx * (d / 2 + .10), y + ny * (d / 2 + .10),
                top * .48, w * 1.02, d * 1.02, .35, trim)


def outer_bays(m, ch, c, lod):
    """Pointed window bays between the buttresses along one outer chain."""
    for (x0, y0), (x1, y1), ux, uy, ln in segments(ch):
        if ln < 3.5:
            continue
        nx, ny = uy, -ux
        f = face(x0 + ux * ln / 2 + nx * .05, y0 + uy * ln / 2 + ny * .05,
                 0, nx, ny)
        n = max(1, int(ln // (7.2 if lod == 0 else 10.0)))
        for k in range(n):
            u = ln * (k + .5) / n - ln / 2
            bay(m, f, u, 2.1, 1.55, 6.2, c.glass, c.trim, lod,
                lights=2 if lod == 0 else 1)


def arcades(m, c, inner, lod):
    for (x0, y0), (x1, y1), ux, uy, ln in segments(inner):
        nx, ny = -uy, ux                  # courtyard face of the ring
        f = face(x0 + nx * .05, y0 + ny * .05, 0, nx, ny)
        n = max(1, int(ln // (6.2 if lod == 0 else 8.5)))
        for k in range(n):
            u = ln * (k + .5) / n - ln / 2
            bay(m, f, u, .5, 2.5, 4.4, c.dark, c.trim, lod, lights=1,
                frame=.22)
        if lod == 0:
            nu = max(1, int(ln // 19.0))
            for k in range(nu):
                bay(m, f, ln * (k + .5) / nu - ln / 2, 6.9, 1.2, 2.5,
                    c.glass, c.trim, lod)
        if lod < 2:
            m.beam((x0 + nx * .3, y0 + ny * .3, 6.4),
                   (x1 + nx * .3, y1 + ny * .3, 6.4), .16, c.trim, depth=.45)
            m.beam((x0 + nx * .3, y0 + ny * .3, 11.6),
                   (x1 + nx * .3, y1 + ny * .3, 11.6), .20, c.trim, depth=.55)


def bartizan(m, c, x, y, z, r, top, lod):
    """Corbelled corner bartizan with a stone cap."""
    section(m, x, y, [(z - 1.6, r * .30), (z, r), (z + .28, r * 1.04)],
            c.trim, (10, 8, 6)[lod])
    section(m, x, y, [(z + .28, r * .94), (top - 1.3, r * .94)], c.wall,
            (10, 8, 6)[lod])
    section(m, x, y, [(top - 1.3, r * 1.02), (top - .95, r * 1.02)],
            c.trim, (10, 8, 6)[lod])
    if lod < 2:
        section(m, x, y, [(top - .95, r * 0.98), (top, r * .30)],
                c.roof, (10, 8, 6)[lod])
        for k in range(4):
            a = math.tau * (k + .5) / 4
            f = face(x + r * .92 * math.cos(a), y + r * .92 * math.sin(a), 0,
                     math.cos(a), math.sin(a))
            c.window(f, 0, top - 1.9, .45, 1.1, lights=1, pane=c.dark)
    else:
        section(m, x, y, [(top - .95, r * .98), (top, r * .30)],
                c.roof, 6)


def chapel(m, c, x0, x1, y0, y1, z, eave, lod):
    """Holy Trinity Chapel: stepped-gable Gothic volume against the north range."""
    w, d = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    m.block(cx, cy, z - 1.0, w + .7, d + .7, .9, c.trim)
    m.block(cx, cy, z, w, d, eave - z, c.wall)
    # tall traceried windows on the long south face
    f = face(cx, y0 - .04, 0, 0, -1)
    for k in range(4):
        u = (k + .5) / 4 * w - w / 2
        c.window(f, u, z + 3.4, 1.5, 5.4, lights=3, pane=c.glass)
    # stepped gable facing the court
    steps = ((w, eave - 2.2), (w * .82, eave + 1.0), (w * .60, eave + 3.4),
             (w * .38, eave + 5.4), (w * .16, eave + 6.6))
    low = eave - 2.2
    for width, top in steps:
        m.block(cx, y0 + .25, low, width, 1.0, top - low, c.wall)
        m.block(cx, y0 + .25, top - .28, width + .28, 1.16, .28, c.trim)
        low = top
    # buttresses and pinnacles at the gable shoulders
    if lod < 2:
        for sx in (-1, 1):
            bx = cx + sx * (w / 2 + .35)
            m.block(bx, y0 + .5, z - .5, 1.1, 1.3, eave - z - .5, c.wall,
                    top=(.8, 1.0))
            m.block(bx, y0 + .5, eave - 3.4, 1.16, 1.36, .4, c.trim)
            pinnacle(m, bx, y0 + .5, eave - .5, .95, 4.2, c.trim, lod)
        # ridge flèche
        section(m, cx, cy + .4, [(eave + 1.0, 1.6), (eave + 2.3, 1.4),
                                 (eave + 4.6, .55), (eave + 6.4, .12)],
                c.roof, (8, 6, 4)[lod])
    # hipped roof behind the gable
    m.add([(x0 - .5, y0 - .5, eave), (x1 + .5, y0 - .5, eave),
           (x1 + .5, y1 + .5, eave), (x0 - .5, y1 + .5, eave),
           (cx, y0 + d * .30, eave + 5.4), (cx, y1 - d * .18, eave + 5.4)],
          [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], c.roof)


def build(m, lod):
    c = CzechMasonry(m, lod, base=BASE,
                     stone=(.421, .396, .345), trim=(.429, .424, .407),
                     roof=(.300, .322, .350))
    cream = material("Lublin cream plaster", (.428, .402, .354), .93)
    rose = material("Lublin rose wing plaster", (.430, .366, .336), .93)
    zinc = material("Blue-grey zinc roofs", (.238, .258, .286), .68,
                    double_sided=True)
    white = c.trim
    dark = material("Open reveals and arcades", (.055, .050, .045), .96,
                    double_sided=True)
    brick = material("Donjon banded brick", (.402, .230, .170), .93)
    glass = c.glass

    # ---- ward ranges: cream/rose prism with zinc cap and merloned parapet --
    prism_ring(m, RING_IN, BASE + 1.0, EAVE, rose)
    prism_ring(m, [(x - .10, y - .10) for x, y in RING_IN],
               BASE, BASE + 1.0, c.wall)
    # pitched zinc roof over the ward band: slopes from the ring boundary
    # up to a ridge ring inset 5.5 m into the band
    ridge = inset_ring(RING_IN, 5.5)
    for i in range(len(RING_IN)):
        j = (i + 1) % len(RING_IN)
        ax, ay = RING_IN[i]
        bx, by = RING_IN[j]
        rax, ray = ridge[i]
        rbx, rby = ridge[j]
        m.add([(ax, ay, EAVE), (bx, by, EAVE),
               (rbx, rby, EAVE + 2.35), (rax, ray, EAVE + 2.35)],
              [(0, 1, 2, 3)], zinc)
    if lod < 2:
        for i in range(len(ridge)):
            j = (i + 1) % len(ridge)
            m.beam((ridge[i][0], ridge[i][1], EAVE + 2.35),
                   (ridge[j][0], ridge[j][1], EAVE + 2.35), .30, white,
                   depth=.42)
    band_ring(m, RING_IN, EAVE - 1.75, EAVE - 1.30, white)
    band_ring(m, RING_IN, PARAPET - .95, PARAPET - .35, white)
    # corbel table under the parapet, string courses and plinth
    if lod == 0:
        for chain in OUTER_CHAINS:
            for (x0, y0), (x1, y1), ux, uy, ln in segments(chain):
                nx, ny = uy, -ux
                n = max(1, int(ln // 3.0))
                for k in range(n):
                    t = (k + .5) / n
                    m.block(x0 + ux * ln * t + nx * .22,
                            y0 + uy * ln * t + ny * .22, EAVE - .85,
                            .62, .55, .55, white)
        band_ring(m, RING_IN, 1.0, 1.45, white)
        band_ring(m, RING_IN, 7.4, 7.7, white)
    if lod < 2:
        chains_in = ([RING_IN[i] for i in OUTER],)
        for chain in chains_in:
            merlons(m, chain, PARAPET, white, (3.0, 4.4)[lod])
        # courtyard face: arcaded ground floor and balustrade above
        inner = [RING_IN[i] for i in INNER]
        arcades(m, c, inner, lod)
        # outer face buttresses and pointed bays
        for chain in chains_in:
            for (x0, y0), (x1, y1), ux, uy, ln in segments(chain):
                n = max(1, int(ln // (11.0 if lod == 0 else 15.0)))
                for k in range(n + 1):
                    t = k / n
                    buttress(m, x0 + ux * ln * t, y0 + uy * ln * t,
                             ux, uy, BASE + 1.0, EAVE - .6, c.wall, white,
                             simple=(lod != 0))
            outer_bays(m, chain, c, lod)

    # roof chimneys break up the long zinc slopes
    if lod == 0:
        chain = [RING_IN[i] for i in OUTER]
        for (x0, y0), (x1, y1) in zip(chain, chain[1:]):
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy) or 1.0
            ux, uy = dx / ln, dy / ln
            if ln < 8.0:
                continue
            n = max(1, int(ln // 15.0))
            for k in range(n):
                t = (k + .5) / n
                px = x0 + dx * t - uy * 5.5
                py = y0 + dy * t + ux * 5.5
                m.block(px, py, EAVE + 1.9, 1.0, 1.0, 2.4, c.wall,
                        top=(.8, .8))
                m.block(px, py, EAVE + 4.3, 1.3, 1.3, .28, white)

    # ---- corner turrets and bartizans on the ward corners ------------------
    for cx, cy in ((-30.2, -56.6), (-29.4, 54.6), (30.8, 52.6), (26.0, -51.0)):
        c.round_stage(cx, cy, [(BASE, 1.9), (16.5, 1.9)], cream, 10)
        c.round_stage(cx, cy, [(16.5, 2.2), (17.3, 2.2)], cream, 10)
        if lod < 2:
            merlons(m, [(cx + 2.0 * math.cos(math.tau * i / 10),
                         cy + 2.0 * math.sin(math.tau * i / 10))
                        for i in range(11)], 17.3, cream, 1.7)
            if lod == 0:
                for k in range(2):
                    a = math.tau * k / 2
                    f = face(cx + 1.88 * math.cos(a), cy + 1.88 * math.sin(a),
                             0, math.cos(a), math.sin(a))
                    bay(m, f, 0, 9.5, .45, 1.6, dark, c.trim, lod)
            c.m.beam((cx, cy, 17.3), (cx, cy, 19.6), .07, c.metal)
    # corbelled bartizans high on the outer corners
    if lod < 2:
        for bx, by in ((-31.4, -12.0), (30.0, 22.0)):
            bartizan(m, c, bx, by, 8.6, 1.15, 13.6, lod)

    # ---- gatehouse closing the ward mouth ----------------------------------
    prism_ring(m, GATE, BASE, 15.5, cream)
    band_ring(m, GATE, 14.6, 15.2, white)
    if lod < 2:
        # central raised gate tower with a stepped gable
        gx, gy = -4.6, -54.6
        m.block(gx, gy, BASE, 12.4, 6.4, 19.4 - BASE, cream)
        m.block(gx, gy, 19.4 - .5, 12.9, 6.9, .5, white)
        for k in range(4):
            w = 12.9 - k * 2.6
            m.block(gx, gy, 19.4 + k * 1.1, w, 6.9, 1.1, cream)
            m.block(gx, gy, 19.4 + (k + 1) * 1.1 - .22, w + .3, 7.1, .22, white)
        m.block(gx, gy, 19.4 + 4.4, 1.5, .9, 2.2, white, top=(.3, .3))
        # detail plane on the raked front edge of the gate prism
        gf = face(gx, gy - 3.2, 0, 0, -1)
        pts = [(-2.7, 0), (2.7, 0), (2.7, 4.4)] + [
            (2.7 * math.cos(t), 4.4 + 3.3 * math.sin(t))
            for t in (i * math.pi / 8 for i in range(9))] + [(-2.7, 4.4)]
        m.add([gf(u, z, .07) for u, z in pts], [tuple(range(len(pts)))], dark)
        for (u0, z0), (u1, z1) in zip(pts, pts[1:]):
            m.beam(gf(u0, z0, .13), gf(u1, z1, .13), .24, white)
        for cu in (-4.4, 4.4):           # oculus pair, checked photo
            ring = [(cu + 1.35 * math.cos(math.tau * i / 12),
                     9.8 + 1.35 * math.sin(math.tau * i / 12)) for i in range(12)]
            m.add([gf(u, z, .06) for u, z in ring], [tuple(range(12))], white)
            ring2 = [(cu + .72 * math.cos(math.tau * i / 10),
                      9.8 + .72 * math.sin(math.tau * i / 10)) for i in range(10)]
            m.add([gf(u, z, .10) for u, z in ring2], [tuple(range(10))], dark)
    if lod < 2:
        for chain in ([GATE[3], GATE[0]], [GATE[0], GATE[1]],
                      [GATE[2], GATE[3]]):
            merlons(m, chain, 15.5, cream, 2.6)
        for gx, gy in ((-18.2, -56.8), (9.2, -54.6)):  # gate corner turrets
            c.round_stage(gx, gy, [(BASE, 2.3), (19.5, 2.3)], cream, 10)
            c.round_stage(gx, gy, [(19.5, 2.6), (20.4, 2.6)], cream, 10)
            if lod == 0:
                merlons(m, [(gx + 2.4 * math.cos(math.tau * i / 10),
                             gy + 2.4 * math.sin(math.tau * i / 10))
                            for i in range(11)], 20.4, cream, 1.6)
                for k in range(3):
                    a = math.tau * k / 3
                    f = face(gx + 2.22 * math.cos(a), gy + 2.22 * math.sin(a),
                             0, math.cos(a), math.sin(a))
                    bay(m, f, 0, 10.0, .5, 2.2, dark, c.trim, lod)
                c.m.beam((gx, gy, 20.4), (gx, gy, 22.6), .07, c.metal)

    # ---- round donjon: banded shaft, corbel table and conical cap ----------
    dx, dy = DONJON
    r = DONJON_R
    c.round_stage(dx, dy, [(BASE, r * 1.04), (2.2, r * 1.00)], brick, 20)
    c.round_stage(dx, dy, [(2.2, r * 1.00), (22.0, r * .95)], brick, 20)
    for zz in (5.6, 10.4, 15.2, 19.6):
        c.round_stage(dx, dy, [(zz, r * .965), (zz + .34, r * .965)],
                      c.trim, 20)
    if lod < 2:
        # Romanesque slit windows and the upper arched lights
        for i in range(6):
            a = math.tau * i / 6
            f = face(dx + (r * .955) * math.cos(a),
                     dy + (r * .955) * math.sin(a), 0,
                     math.cos(a), math.sin(a))
            bay(m, f, 0, 8.6, .40, 1.55, dark, c.trim, lod)
        for i in range(6):
            a = math.tau * (i + .5) / 6
            bay(m, face(dx + (r * .99) * math.cos(a),
                        dy + (r * .99) * math.sin(a), 0,
                        math.cos(a), math.sin(a)),
                0, 15.9, .78, 2.1, dark, c.trim, lod, frame=.14)
    # corbelled cornice table
    c.round_stage(dx, dy, [(22.0, r * 1.02), (22.8, r * 1.16), (23.6, r * .92)],
                  c.trim, 20)
    c.round_stage(dx, dy, [(23.6, r * .84), (26.8, r * .80)], cream, 20)
    if lod < 2:
        for i in range(4):
            a = math.tau * (i + .5) / 4
            bay(m, face(dx + (r * .802) * math.cos(a),
                        dy + (r * .802) * math.sin(a), 0,
                        math.cos(a), math.sin(a)),
                0, 24.3, .62, 1.8, dark, c.trim, lod)
        if lod == 0:
            for i in range(16):
                a = math.tau * (i + .5) / 16
                m.block(dx + (r * 1.03) * math.cos(a),
                        dy + (r * 1.03) * math.sin(a),
                        21.6, .42, .42, .55, c.trim)
    c.round_stage(dx, dy, [(26.8, r * .86), (27.4, r * .86)], c.trim, 20)
    # crenellated parapet + conical cap and lantern finial
    if lod < 2:
        merlons(m, [(dx + (r * .84) * math.cos(math.tau * i / 16),
                     dy + (r * .84) * math.sin(math.tau * i / 16))
                    for i in range(17)], 27.4, cream, 1.15)
    c.round_stage(dx, dy, [(27.4, r * .30), (28.6, r * .24)], cream, 12)
    section(m, dx, dy, [(28.6, r * .46), (29.3, r * .38), (30.6, .10)],
            zinc, 16)
    c.m.beam((dx, dy, 30.6), (dx, dy, 31.2), .09, c.metal)

    # ---- Holy Trinity Chapel against the north range -----------------------
    chapel(m, c, 1.0, 15.0, 34.0, 46.0, BASE + 1.0, 18.4, lod)

    # a worn paving strip along the arcade, inside the ward band
    if lod < 2:
        for (x0, y0), (x1, y1) in zip([RING_IN[i] for i in INNER],
                                      [RING_IN[i] for i in INNER][1:]):
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy) or 1.0
            px, py = -dy / ln * 1.5, dx / ln * 1.5
            m.add([(x0, y0, .02), (x1, y1, .02),
                   (x1 + px, y1 + py, .02), (x0 + px, y0 + py, .02)],
                  [(0, 1, 2, 3)], c.dark)


if __name__ == "__main__":
    export("lublin-castle", SIZE, build, grade=(0, -30))
