"""Wilanow palace: ochre baroque range with wings, risalit and corner towers.

The plan is the pinned OSM ring way/8106732 ("Palac w Wilanowie")
transcribed into the oriented-envelope model frame (scratch/
ring_to_model.py, heading 337.6 deg): a thin horseshoe - palace body along
the south band, two wing ranges opening towards +Y (the garden court) -
plus the stepped forecourt protrusion at -Y.  Model axes: +X towards the
east wing, the court opening towards +Y.

Facts (docs/art/landmark-references.md): the palace was built 1677-85 for
Jan Sobieski and given its baroque dress in the 18th century; the checked
references (CC0 sunset photo of the garden facade, PD Bellotto garden view
and avenue engraving) show warm cream-yellow plaster with white trim, a
balustrade with statues along the roofline, pink niche panels on the wings,
a central risalit with pediment, grey hipped roofs and tall corner towers
with copper caps above the wing ends.  Wilanow was spared in 1944, so the
standing appearance is the 1944 exterior.  Colours read off the checked
photos: ochre plaster, white trim, blue-grey roofs, verdigris tower caps.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import hip_ring, prism_ring, shrink
from czech_masonry import CzechMasonry
from gothic import face
from landmark_mesh import export, material

SIZE = (109.4, 98.4)
BASE = -6
EAVE = 13.0
RIDGE = 16.6

# Pinned OSM ring way/8106732, model-frame metres.
RING = [
    (-29.1, 2.0), (-28.7, 2.0), (-28.7, 2.2), (-28.2, 2.2), (-28.2, 4.1),
    (-27.9, 4.1), (-27.9, 9.5), (-28.2, 9.5), (-28.2, 11.5), (-28.7, 11.5),
    (-28.7, 11.8), (-29.3, 11.7), (-29.3, 14.8), (-28.7, 14.8),
    (-28.7, 17.9), (-29.3, 17.9), (-29.3, 20.9), (-28.6, 20.9),
    (-28.6, 24.0), (-29.3, 24.0), (-29.3, 27.0), (-28.6, 27.0),
    (-28.6, 30.0), (-30.6, 30.0), (-32.1, 30.0), (-35.3, 30.0),
    (-36.5, 30.0), (-36.5, 42.6), (-35.9, 42.6), (-35.9, 49.2),
    (-54.7, 49.2), (-54.7, 32.3), (-46.3, 32.3), (-46.3, 29.2),
    (-41.3, 29.2), (-41.2, 15.7), (-41.6, 15.7), (-41.6, 15.3),
    (-41.6, 14.6), (-41.2, 14.6), (-41.2, 12.4), (-41.5, 12.4),
    (-41.5, 11.3), (-41.2, 11.3), (-41.2, 9.2), (-41.5, 9.2),
    (-41.5, 8.1), (-41.2, 8.0), (-41.2, 5.9), (-41.5, 5.9),
    (-41.5, 4.8), (-41.2, 4.8), (-41.2, 2.6), (-41.6, 2.6),
    (-41.6, 1.5), (-41.2, 1.5), (-41.2, -0.6), (-41.6, -0.6),
    (-41.6, -1.3), (-41.6, -1.8), (-41.3, -1.8), (-41.3, -15.1),
    (-41.6, -15.1), (-41.6, -16.7), (-41.6, -17.4), (-41.3, -17.4),
    (-41.3, -21.6), (-41.6, -21.6), (-41.6, -23.8), (-41.3, -23.8),
    (-41.3, -28.0), (-41.6, -28.0), (-41.6, -29.2), (-40.4, -29.2),
    (-40.4, -28.8), (-37.3, -28.8), (-37.3, -29.1), (-34.3, -29.1),
    (-34.3, -28.7), (-31.2, -28.7), (-31.2, -29.0), (-28.3, -29.0),
    (-28.3, -28.6), (-25.2, -28.6), (-25.2, -28.9), (-16.1, -28.9),
    (-16.1, -28.6), (-13.0, -28.5), (-13.0, -28.8), (-12.5, -28.8),
    (-12.5, -29.2), (-12.1, -29.2), (-12.1, -33.0), (-7.3, -33.0),
    (-7.3, -38.9), (-12.2, -38.9), (-12.2, -49.1), (-6.6, -49.1),
    (-6.6, -44.3), (18.2, -44.3), (18.2, -49.2), (23.8, -49.2),
    (23.8, -39.0), (19.1, -39.0), (19.1, -33.2), (23.9, -33.2),
    (23.9, -29.3), (24.2, -29.3), (24.2, -29.1), (24.8, -29.1),
    (24.8, -28.6), (27.8, -28.6), (27.8, -29.2), (36.9, -29.2),
    (36.9, -28.9), (40.0, -28.9), (40.0, -29.4), (43.0, -29.4),
    (43.0, -29.0), (46.1, -29.0), (46.1, -29.5), (49.1, -29.5),
    (49.1, -28.3), (49.0, -28.3), (49.0, -24.4), (49.3, -24.4),
    (49.3, -23.3), (48.7, -23.3), (48.7, -22.8), (48.5, -22.8),
    (48.5, -16.7), (48.8, -16.7), (48.8, -16.2), (54.7, -16.2),
    (54.7, -7.0), (53.8, -7.0), (53.8, 20.0), (54.6, 20.0),
    (54.6, 29.2), (49.3, 29.2), (48.4, 29.2), (48.4, 29.6),
    (40.8, 29.6), (40.8, 26.5), (41.2, 26.5), (41.2, 23.5),
    (40.8, 23.5), (40.8, 20.4), (41.2, 20.4), (41.2, 17.4),
    (40.8, 17.4), (40.8, 14.3), (41.3, 14.3), (41.3, 11.3),
    (40.8, 11.3), (40.8, 11.0), (40.4, 11.0), (40.4, 8.7),
    (40.1, 8.7), (40.1, 4.1), (40.4, 4.1), (40.4, 1.8),
    (40.9, 1.8), (40.9, 1.5), (41.3, 1.5), (41.3, -1.5),
    (40.9, -1.5), (40.9, -4.6), (41.3, -4.6), (41.3, -7.6),
    (40.9, -7.6), (40.9, -10.7), (41.3, -10.7), (41.3, -13.8),
    (40.9, -13.8), (40.9, -16.8), (41.3, -16.8), (41.3, -22.8),
    (41.0, -22.8), (41.0, -23.1), (40.6, -23.1), (40.6, -23.5),
    (37.3, -23.6), (37.3, -23.1), (37.1, -23.1), (37.1, -22.6),
    (28.0, -22.6), (28.0, -22.9), (27.7, -22.9), (27.7, -23.1),
    (24.7, -23.1), (24.7, -22.8), (23.1, -22.8), (23.1, -23.1),
    (19.5, -23.2), (19.5, -22.7), (18.2, -22.7), (18.3, -23.1),
    (14.7, -23.1), (14.7, -22.7), (13.5, -22.7), (13.5, -23.9),
    (13.8, -23.9), (13.8, -27.2), (13.5, -27.2), (13.5, -27.6),
    (13.1, -27.6), (13.1, -27.8), (10.9, -27.8), (10.9, -27.2),
    (9.8, -27.2), (9.8, -27.8), (7.9, -27.8), (7.9, -27.2),
    (6.8, -27.2), (6.8, -27.8), (5.8, -27.8), (5.0, -27.8),
    (5.0, -27.2), (3.8, -27.2), (3.8, -27.8), (2.0, -27.8),
    (2.0, -27.2), (0.9, -27.2), (0.9, -27.7), (-1.2, -27.7),
    (-1.2, -27.5), (-1.7, -27.5), (-1.7, -27.0), (-2.1, -27.0),
    (-2.1, -23.8), (-1.6, -23.8), (-1.6, -22.5), (-2.8, -22.5),
    (-2.8, -23.0), (-6.4, -23.0), (-6.4, -22.5), (-7.6, -22.5),
    (-7.6, -22.9), (-11.0, -22.9), (-11.0, -22.5), (-12.6, -22.5),
    (-12.6, -23.0), (-15.6, -23.0), (-15.6, -22.6), (-16.0, -22.6),
    (-16.0, -22.3), (-25.0, -22.3), (-25.0, -22.7), (-25.3, -22.7),
    (-25.3, -23.1), (-28.3, -23.1), (-28.3, -22.8), (-28.7, -22.8),
    (-28.7, -22.4),
]
# The stepped forecourt protrusion (-Y) is a lower service range; the main
# horseshoe keeps the straight band edge between its two feet.
_I0 = next(i for i, (x, y) in enumerate(RING) if y < -29.5)
_I1 = next(i for i, (x, y) in enumerate(RING) if abs(x - 19.1) < .01 and y < -33)
MAIN = RING[:_I0] + RING[_I1 + 1:]
PROTR = [(-12.1, -29.2), (-12.1, -33.0), (-7.3, -33.0), (-7.3, -38.9),
         (-12.2, -38.9), (-12.2, -49.1), (-6.6, -49.1), (-6.6, -44.3),
         (18.2, -44.3), (18.2, -49.2), (23.8, -49.2), (23.8, -39.0),
         (19.1, -39.0), (19.1, -33.2), (23.9, -33.2), (23.9, -29.3)]
TOWERS = ((-48.5, 39.5), (47.8, 22.5))


def statues(m, lod, lines, mat, z):
    """Balustrade posts with statue blocks along roof-edge lines."""
    for (x0, y0), (x1, y1) in lines:
        seg = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(seg / (3.5 if lod == 0 else 7.0)))
        for k in range(n + 1):
            t = k / n
            px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            m.block(px, py, z, .22, .22, .8, mat)
            if lod == 0:
                m.block(px, py, z + .8, .34, .34, .6, mat)


def tower(m, a, lod, x, y):
    m.block(x, y, BASE, 9.0, 9.0, 18.0 - BASE, a.wall)
    m.block(x, y, 18.0, 10.0, 10.0, .7, a.trim)
    m.block(x, y, 18.7, 7.4, 7.4, 4.8, a.wall)
    m.block(x, y, 23.5, 8.4, 8.4, .6, a.trim)
    a.round_stage(x, y, [(24.1, 3.2), (27.5, 3.2)], a.wall, 8)
    a.round_stage(x, y, [(27.5, 3.0), (28.3, 2.2), (29.3, 1.2),
                         (30.2, .2)], a.copper, 8)
    if lod < 2:
        m.beam((x, y, 30.2), (x, y, 31.4), .07, a.metal)
        for i in range(8):
            ang = math.tau * i / 8 + math.pi / 8
            u, v = math.cos(ang), math.sin(ang)
            f = face(x + 3.25 * u, y + 3.25 * v, 0, u, v)
            m.add([f(dz, zz, .05) for dz, zz in
                   ((-.4, 24.8), (.4, 24.8), (.4, 26.6), (-.4, 26.6))],
                  [(0, 1, 2, 3)], a.glass)


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.76, .65, .42), trim=(.90, .88, .84),
                     roof=(.30, .34, .38))
    white = a.trim
    dark = material("Open window reveals", (.10, .09, .08), .95,
                    double_sided=True)
    pink = material("Niche panels", (.72, .45, .42), .92, double_sided=True)

    # ---- main horseshoe: prism, cornice, hip cap ---------------------------
    prism_ring(m, MAIN, BASE, EAVE, a.wall)
    v, f = [], []
    n = len(MAIN)
    for i in range(n):
        j = (i + 1) % n
        (x0, y0), (x1, y1) = MAIN[i], MAIN[j]
        base = len(v)
        v.extend([(x0, y0, 12.4), (x1, y1, 12.4), (x1, y1, 13.0),
                  (x0, y0, 13.0)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, white)
    hip_ring(m, MAIN, shrink(MAIN, .96), EAVE, RIDGE, a.roof)
    # ---- forecourt protrusion: lower range with its own hip ----------------
    prism_ring(m, PROTR, BASE, 7.5, a.wall)
    hip_ring(m, PROTR, shrink(PROTR, .90), 7.5, 9.2, a.roof)
    if lod < 2:
        cf = face(0, -49.25, 0, 0, -1)
        for x in range(-10, 23, 6):
            for z in (2.2, 5.0):
                m.add([cf(x + dx, z + dz, .06) for dx, dz in
                       ((-.7, 0), (.7, 0), (.7, 1.8), (-.7, 1.8))],
                      [(0, 1, 2, 3)], dark)

    # ---- central risalit with pediment on the court face -------------------
    m.block(0, -18.2, BASE, 18.0, 8.6, 19.5 - BASE, a.wall)
    m.block(0, -18.2, 19.5, 19.0, 9.4, .6, white)
    if lod < 2:
        tri = [(-8.0, 20.1), (8.0, 20.1), (0.0, 22.8)]
        front = [(x, -14.0, z) for x, z in tri]
        back = [(x, -16.6, z) for x, z in tri]
        m.add(front + back, [(0, 1, 2), (5, 4, 3), (0, 3, 4, 1),
                             (1, 4, 5, 2), (2, 5, 3, 0)], white)
        for sx in (-6.5, 0.0, 6.5):
            m.block(sx, -15.3, 20.1 + (8 - abs(sx)) / 8 * 2.7 - .1,
                    .3, .3, .8, white)
        gf = face(0, -13.94, 0, 0, 1)
        for x in (-6.0, -2.0, 2.0, 6.0):
            for z in (4.0, 8.0, 12.0):
                m.add([gf(-x + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.1), (-.8, 2.1))],
                      [(0, 1, 2, 3)], dark)

    # ---- windows and niche panels on the court and outer faces -------------
    if lod < 2:
        step = 4 if lod == 0 else 8
        arch = ((-1.0, 0), (1.0, 0), (1.0, 2.4), (0.0, 3.2), (-1.0, 2.4))
        bf = face(0, -22.25, 0, 0, 1)      # court face of the palace body
        for x in range(-26, 39, step):
            for z in (4.0, 8.0):
                m.add([bf(-x + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.1), (-.8, 2.1))],
                      [(0, 1, 2, 3)], dark)
            if lod == 0:                   # ground-floor niche panels
                m.add([bf(-x + dx, .6 + dz, .05) for dx, dz in arch],
                      [(0, 1, 2, 3, 4)], pink)
        wf = face(-28.65, 0, 0, 1, 0)      # court face of the west wing
        for y in range(-20, 29, step):
            for z in (4.0, 8.0):
                m.add([wf(y + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.1), (-.8, 2.1))],
                      [(0, 1, 2, 3)], dark)
            if lod == 0:
                m.add([wf(y + dx, .6 + dz, .05) for dx, dz in arch],
                      [(0, 1, 2, 3, 4)], pink)
        ef = face(40.95, 0, 0, -1, 0)      # court face of the east wing
        for y in range(-20, 26, step):
            for z in (4.0, 8.0):
                m.add([ef(-y + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.1), (-.8, 2.1))],
                      [(0, 1, 2, 3)], dark)
            if lod == 0:
                m.add([ef(-y + dx, .6 + dz, .05) for dx, dz in arch],
                      [(0, 1, 2, 3, 4)], pink)
        of = face(-41.65, 0, 0, -1, 0)     # outer face of the west wing
        for y in range(-26, 28, step):
            for z in (4.0, 8.0):
                m.add([of(-y + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.1), (-.8, 2.1))],
                      [(0, 1, 2, 3)], dark)
        xf = face(54.75, 0, 0, 1, 0)       # outer face of the east wing
        for y in range(-14, 28, step):
            for z in (4.0, 8.0):
                m.add([xf(y + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.1), (-.8, 2.1))],
                      [(0, 1, 2, 3)], dark)

    # ---- balustrade statues along the court roofline and corner towers -----
    if lod < 2:
        statues(m, lod, [((-27.0, -22.6), (40.0, -22.6)),
                         ((-28.8, -21.0), (-28.8, 29.0)),
                         ((40.8, -21.0), (40.8, 26.0))], white, EAVE)
        for tx, ty in TOWERS:
            tower(m, a, lod, tx, ty)


if __name__ == "__main__":
    export("wilanow-palace", SIZE, build, grade=(0, -30))