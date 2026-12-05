"""Zamosc town hall: rose Mannerist block, 52 m tower, fan-shaped double stair.

The plan is the pinned OSM ring way/684368527 ("Ratusz", Zamosc) transcribed
into the oriented-envelope model frame (scratch/ring_to_model.py, heading
82.3 deg): a 34 x 24 m two-storey block on the north side of the Great Market
Square with a narrow neck and a curved fan-stair band in front of it.  Model
axes: +X along the market front; the front and the stair face -Y (the square,
confirmed by the Rynek Wielki ring way/1135994986 lying at -Y).

Facts (docs/art/landmark-references.md): the town hall was begun in 1591 to
Bernardo Morando's designs; the Mannerist-Baroque rebuild of 1639-51
(Jaroszewicz/Wolff) added a storey and raised the tower; the guardroom (1758)
and the fan-shaped double stair (1767-70) stand in front of the first-floor
portal; the slender lantern dome above the belfry dates to 1770.  The tower is
52 m: four-sided lower stage, eight-sided upper stage (square-below/octagon-
above split read off the checked close-up photo).  Zamosc's old town survived
1944, so the 1944 exterior is the standing appearance.  Colours read off the
checked photos: dusty rose plaster, white trim, stair and arcade, verdigris
copper domes.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import CzechMasonry
from gothic import face
from landmark_mesh import export, material

SIZE = (34.0, 43.8)
BASE = -6
EAVE = 11.6          # main-block eaves: two storeys under the attic band
PARAPET = 13.4

# Pinned OSM ring way/684368527, model-frame metres (origin at the oriented
# envelope centre, +X along the market front, stair/square towards -Y).
BLOCK = [(-17.0, -2.0), (17.0, -2.0), (17.0, 22.0), (-17.0, 22.0)]
STAIR = [
    (-4.2, -2.0), (-4.2, -4.1), (-1.9, -4.0), (-1.8, -8.4), (-1.7, -14.5),
    (-3.8, -14.5), (-5.8, -14.5), (-6.9, -14.5), (-9.5, -14.5),
    (-10.6, -14.7), (-11.5, -15.2), (-12.4, -15.8), (-13.2, -16.4),
    (-13.9, -17.3), (-14.4, -18.1), (-14.9, -19.1), (-15.2, -20.2),
    (-15.3, -21.2), (-15.3, -21.9), (-14.5, -21.9), (-13.7, -21.9),
    (-12.0, -21.9), (-12.0, -21.1), (-11.9, -20.3), (-11.6, -19.5),
    (-11.1, -18.9), (-10.6, -18.4), (-9.8, -17.9), (-8.9, -17.6),
    (-8.0, -17.5), (-6.9, -17.5), (-5.8, -17.5), (-3.8, -17.5),
    (-1.8, -17.5), (0.3, -17.6), (2.4, -17.6), (4.2, -17.6), (6.3, -17.6),
    (7.7, -17.7), (9.9, -17.7), (10.9, -17.9), (11.6, -18.3), (12.4, -18.8),
    (12.9, -19.5), (13.3, -20.2), (13.4, -20.9), (13.5, -21.9),
    (15.0, -21.9), (16.9, -21.9), (16.8, -20.8), (16.5, -19.6),
    (16.1, -18.7), (15.6, -17.8), (15.1, -17.1), (14.5, -16.6),
    (13.9, -16.1), (13.1, -15.7), (12.4, -15.4), (11.6, -15.1),
    (10.8, -14.9), (7.8, -14.8), (6.4, -14.7), (4.3, -14.6), (2.4, -14.6),
    (2.3, -8.4), (2.3, -4.0), (5.0, -4.0), (5.0, -1.9),
]
# Index ranges of the fan-stair outline: outer left arm + tip face, outer
# right arm + tip face, and the inner sweep between the two arms.
STAIR_OUT_L = range(9, 22)
STAIR_OUT_R = range(46, 60)
STAIR_TOP = 4.2      # first-floor portal level the fan stair lands on


def prism_ring(m, ring, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in ring], [(x, y, z1) for x, y in ring], mat)


def band_ring(m, ring, z0, z1, mat):
    """Open cornice band: side quads only, no caps (a capped prism would
    lid the whole block with a white plate)."""
    v, f = [], []
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        (x0, y0), (x1, y1) = ring[i], ring[j]
        base = len(v)
        v.extend([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, mat)


def grow(ring, fx, fy):
    return [(x * fx, y * fy) for x, y in ring]


def vertical_disk(m, cx, cz, r, y0, y1, mat, n=12):
    """Flat n-gon disk in a vertical plane (clock faces), axis along Y."""
    ring = [(cx + r * math.cos(math.tau * i / n), cz + r * math.sin(math.tau * i / n))
            for i in range(n)]
    m.prism([(x, y0, z) for x, z in ring], [(x, y1, z) for x, z in ring], mat)


def ogee_dome(a, x, y, z0, apex, r, lod):
    """Slender copper dome with a small lantern (the 1770 crown)."""
    h = apex - z0
    a.round_stage(x, y, [(z0, r), (z0 + h * .18, r * .98), (z0 + h * .42, r * .74),
                         (z0 + h * .68, r * .40), (z0 + h * .88, r * .13)],
                  a.copper, (16, 10, 6)[lod])
    a.round_stage(x, y, [(z0 + h * .92, r * .30), (z0 + h * .97, r * .30)],
                  a.trim, (10, 8, 6)[lod])
    a.round_stage(x, y, [(z0 + h * .97, r * .22), (apex, r * .05)],
                  a.copper, (10, 8, 6)[lod])
    a.m.beam((x, y, apex), (x, y, apex + 1.4), .09, a.metal, sides=6)


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.62, .40, .38), trim=(.90, .89, .86),
                     roof=(.16, .19, .20))
    a.copper = material("Verdigris copper domes", (.24, .44, .42), .62, .12,
                        double_sided=True)
    a.shell = material("Zamosc rose plaster", (.62, .40, .38), .93,
                       double_sided=True)
    white = a.trim
    dark = material("Open shutters and reveals", (.10, .08, .07), .95,
                    double_sided=True)
    glass = a.glass

    # ---- main block: rose walls, white banding, attic with oval niches ------
    prism_ring(m, BLOCK, BASE, EAVE, a.shell)
    band_ring(m, grow(BLOCK, 1.02, 1.06), EAVE - 1.9, EAVE - 1.4, white)
    band_ring(m, grow(BLOCK, 1.03, 1.08), PARAPET - .9, PARAPET - .4, white)
    if lod < 2:
        # attic oval niches and window storeys on the market front
        f = face(0, -2.0, 0, 0, -1)
        for u in range(-15, 16, 3) if lod == 0 else range(-15, 16, 6):
            if abs(u) < 6:
                continue
            for t in range(8):
                a0, a1 = math.tau * t / 8, math.tau * (t + 1) / 8
                m.beam(f(u + .7 * math.cos(a0), 12.3 + .55 * math.sin(a0), .10),
                       f(u + .7 * math.cos(a1), 12.3 + .55 * math.sin(a1), .10),
                       .12, white)
            for z in (2.2, 6.4):
                m.block(u, -2.05, z, 1.9, .25, 2.9, white)
                m.block(u, -2.14, z + .15, 1.5, .18, 2.5, glass)
                if lod == 0:
                    m.block(u, -2.1, z + 2.9, 2.1, .3, .3, white)
                    m.block(u, -2.1, z - .25, 2.1, .3, .25, white)
        # ground-floor arcade under the first storey (checked photo: arched
        # loggia across the market front)
        f = face(0, -2.02, 0, 0, -1)
        n_arc = (8, 5)[lod]
        for u in range(-15, 16, 3) if lod == 0 else range(-15, 16, 6):
            if abs(u) < 6:
                continue
            pts = [(-.8, 0), (.8, 0)] + [(.8 * math.cos(t), 2.4 + .8 * math.sin(t))
                                         for t in (i * math.pi / n_arc for i in range(n_arc + 1))]
            m.add([f(u + x, .6 + z, .06) for x, z in pts],
                  [tuple(range(len(pts)))], dark)
            for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
                m.beam(f(u + x0, z0, .1), f(u + x1, z1, .1), .16, white)
        for sx in (-1, 1):
            f = face(sx * 17.0, 10.0, 0, sx, 0)
            for u in range(-8, 13, 4):
                for z in (2.2, 6.4):
                    m.add([f(u + dx, z + dz, .06) for dx, dz in
                           ((-.8, 0), (.8, 0), (.8, 2.6), (-.8, 2.6))],
                          [(0, 1, 2, 3)], glass)

    # shallow hipped roof behind the parapet
    m.block(0, 10.0, EAVE - .4, 32.0, 20.0, 1.6, a.roof, top=(24.0, 10.0))

    # ---- corner pinnacles: slim octagonal drums with verdigris spires -------
    for cx, cy in ((-16.4, -1.4), (16.4, -1.4), (-16.4, 21.4), (16.4, 21.4)):
        a.round_stage(cx, cy, [(PARAPET - .4, 1.2), (PARAPET + 2.2, 1.2)],
                      white, 8)
        a.round_stage(cx, cy, [(PARAPET + 2.2, 1.4), (PARAPET + 2.8, 1.4)],
                      white, 8)
        a.round_stage(cx, cy, [(PARAPET + 2.8, 1.0), (PARAPET + 5.6, .10)],
                      a.copper, 8)

    # ---- the 52 m tower on the front axis ----------------------------------
    tx, ty = 0.2, 2.5
    # square lower stage with battered white buttresses and rose panels
    m.block(tx, ty, BASE, 9.6, 9.6, 25.6 - BASE, a.shell)
    if lod < 2:
        for i, j in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            m.block(tx + i * 4.7, ty + j * 4.7, BASE, 1.5, 1.5, 25.6 - BASE,
                    white, top=(1.1, 1.1))
        for z in (7.5, 15.0):
            m.block(tx, ty, z, 10.0, 10.0, .5, white)
        f = face(tx, ty - 4.85, 0, 0, -1)
        for z in (9.0, 16.5):
            for u in (-2.4, 2.4):
                m.add([f(u + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.4), (-.8, 2.4))],
                      [(0, 1, 2, 3)], glass)
                m.beam(f(u - .9, z + 2.5, .1), f(u + .9, z + 2.5, .1), .14, white)
    m.block(tx, ty, 25.2, 10.6, 10.6, .8, white)          # main cornice
    # octagonal clock stage
    a.round_stage(tx, ty, [(26.0, 4.6), (36.0, 4.6)], a.shell, 8, math.pi / 8)
    if lod < 2:
        for i in range(8):
            ang = math.pi / 8 + math.tau * i / 8
            u, v = math.cos(ang), math.sin(ang)
            if lod == 0:
                m.beam((tx + 4.45 * u, ty + 4.45 * v, 26.0),
                       (tx + 4.45 * u, ty + 4.45 * v, 36.0), .16, white)
            if i != 6:
                f = face(tx + 4.4 * u, ty + 4.4 * v, 0, u, v)
                m.add([f(dx, z, .05) for dx, z in
                       ((-.9, 28.0), (.9, 28.0), (.9, 31.4), (-.9, 31.4))],
                      [(0, 1, 2, 3)], glass)
        vertical_disk(m, tx, 30.8, 1.6, ty - 4.75, ty - 4.55, white)
        vertical_disk(m, tx, 30.8, 1.25, ty - 4.85, ty - 4.65,
                      material("Clock face", (.85, .84, .78), .6))
        m.beam((tx - .8, ty - 4.9, 30.8), (tx + .8, ty - 4.9, 30.8), .08, dark)
        m.beam((tx, ty - 4.9, 30.8), (tx, ty - 4.9, 31.9), .08, dark)
    m.block(tx, ty, 35.6, 9.8, 9.8, .7, white)            # cornice
    # belfry stage with tall openings
    a.round_stage(tx, ty, [(36.3, 4.1), (43.0, 4.1)], a.shell, 8, math.pi / 8)
    if lod < 2:
        for i in range(8):
            ang = math.pi / 8 + math.tau * i / 8
            u, v = math.cos(ang), math.sin(ang)
            f = face(tx + 3.9 * u, ty + 3.9 * v, 0, u, v)
            m.add([f(dx, z, .05) for dx, z in
                   ((-1.1, 37.4), (1.1, 37.4), (1.1, 41.6), (-1.1, 41.6))],
                  [(0, 1, 2, 3)], dark)
            if lod == 0:
                m.beam(f(-1.1, 37.4, .1), f(-1.1, 41.6, .1), .14, white)
                m.beam(f(1.1, 37.4, .1), f(1.1, 41.6, .1), .14, white)
    m.block(tx, ty, 42.6, 9.0, 9.0, .7, white)
    # verdigris double dome and lantern, apex ~52 m
    ogee_dome(a, tx, ty, 43.3, 50.6, 4.3, lod)
    if lod < 2:
        a.cross(tx, ty, 51.2, 1.1)

    # ---- fan-shaped double stair (1767-70): stacked terrace treads ---------
    # The fan outline (STAIR indices 4..63) closed across the neck foot; each
    # terrace is the outline shrunk towards the portal head, so the treads read
    # as the fan itself rather than a podium with steps hidden inside it.
    fan = STAIR[4:64]
    neck = [(-1.9, -4.1), (2.3, -4.1), (2.3, -2.0), (-1.9, -2.0)]
    pivot = (0.2, -2.0)
    treads = [(1.00, BASE, 1.15), (0.80, 1.15, 2.30),
              (0.62, 2.30, 3.35), (0.45, 3.35, STAIR_TOP)]
    for fx, z0, z1 in treads:
        ring = [(pivot[0] + (x - pivot[0]) * fx, pivot[1] + (y - pivot[1]) * fx)
                for x, y in fan]
        prism_ring(m, ring, z0, z1, white)
    prism_ring(m, neck, BASE, STAIR_TOP, white)
    if lod < 2:
        # balustrade on the outer fan edge and up the neck sides
        n_b = (10, 6)[lod]
        for chain in ([STAIR[i] for i in STAIR_OUT_L],
                      [STAIR[i] for i in STAIR_OUT_R]):
            for (x0, y0), (x1, y1) in zip(chain, chain[1:]):
                for k in range(n_b):
                    t0, t1 = k / n_b, (k + 1) / n_b
                    xa, ya = x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0
                    xb, yb = x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1
                    if lod == 0:
                        m.block(xa, ya, 1.15, .22, .22, .9, white)
                    m.beam((xa, ya, 1.15 + .9), (xb, yb, 1.15 + .9),
                           .16, white, depth=.5)
        for sx in (-1, 1):
            x = pivot[0] + sx * 2.1
            m.beam((x, -4.1, STAIR_TOP + .9), (x, -14.4, STAIR_TOP + .9),
                   .16, white, depth=.5)
            if lod == 0:
                for k in range(6):
                    y = -4.3 - k * 1.9
                    m.block(x, y, STAIR_TOP, .22, .22, .9, white)
        # portal in the tower front and the coat of arms above it
        pf = face(tx, ty - 4.85, 0, 0, -1)
        m.add([pf(dx, 4.8 + dz, .06) for dx, dz in
               ((-1.3, 0), (1.3, 0), (1.3, 3.4), (-1.3, 3.4))],
              [(0, 1, 2, 3)], dark)
        for (x0, z0), (x1, z1) in (((-1.3, 4.8), (-1.3, 8.2)), ((1.3, 4.8), (1.3, 8.2)),
                                   ((-1.3, 8.2), (0, 9.3)), ((0, 9.3), (1.3, 8.2))):
            m.beam(pf(x0, z0, .12), pf(x1, z1, .12), .2, white)
        m.block(tx, ty - 4.9, 12.4, 2.6, .4, 2.6, white)      # coat-of-arms slab
        m.block(tx, ty - 5.0, 12.8, 1.8, .3, 1.8, dark)


if __name__ == "__main__":
    export("zamosc-town-hall", SIZE, build, grade=(0, -12))