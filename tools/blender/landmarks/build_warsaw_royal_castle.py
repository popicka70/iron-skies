"""Royal Castle in Warsaw, 1944: the burned-out shell on Castle Square.

The plan is the pinned OSM castle block way/29702133 transcribed into the
oriented-envelope model frame (scratch/ring_to_model.py, heading 345.9 deg):
the block lies between Plac Zamkowy (way/133637274, the +Y facade edge) and
the Ogrody Zamkowe (way/25865137) and encloses the mapped castle courtyard
(way/25865132); the castle itself is unmapped in the pinned extract because it
was destroyed 1939-45.  Model axes: +X along the square facade towards its
north end, the facade facing +Y (the square).

1944 state, from the checked photographs (1940 burn-out facade, 1941 square
view): the ranges stood roofless with empty window reveals, soot-stained
plaster and broken parapets; wooden roof trusses and chimneys still stood on
part of the facade range; Sigismund's Tower stood at the north end of the
square facade, broken above the clock stage without its dome or roof.  The
courtyard was a rubble field inside the standing walls.  This is the modelled
state; the post-1945 demolition and the 1971 reconstruction are not shown.
Colours: soot-grey plaster, dark empty reveals, pale stone trim.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from czech_masonry import CzechMasonry
from gothic import face
from landmark_mesh import export, material

SIZE = (158.4, 100.2)
BASE = -6

# Broken parapet lines per facade-range segment (x0, x1, top).
FACADE_SEGS = [(-65, -53, 13.2), (-53, -41, 14.4), (-41, -29, 12.9),
               (-29, -17, 14.6), (-17, -5, 13.5), (-5, 7, 14.2),
               (7, 17, 12.8), (17, 26, 14.0)]
WEST_SEGS = [(-43, -25, 10.4), (-25, -7, 11.2), (-7, 11, 9.8), (11, 29, 10.8),
             (29, 47, 10.2)]
SOUTH_SEGS = [(-57, -39, 9.4), (-39, -21, 10.1), (-21, -3, 9.0), (-3, 9, 9.8)]
EAST_SEGS = [(-2, 12, 10.6), (12, 26, 9.6), (26, 38, 10.9), (38, 49, 10.0)]
# Southeast lobe of the block (the demolished east annex): low ruin mass.
LOBE = [(30.0, -2.0), (44.0, -26.8), (62.0, -11.0), (79.2, -8.4),
        (76.0, -1.6), (67.3, 15.8), (30.9, -2.1)]
COURT = [(-57.0, -29.0), (16.0, -29.0), (16.0, 29.0), (-57.0, 29.0)]
RUBBLE = [(-52, -24, 5, 9, 3.6), (-30, -8, 7, 6, 4.1), (-8, -20, 8, 7, 3.4),
          (4, 6, 6, 8, 3.8), (-44, 10, 6, 7, 3.5), (-16, 16, 9, 6, 4.0)]
TX, TY = 20.0, 41.0          # Sigismund's Tower, north end of the facade


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.55, .52, .48), trim=(.78, .75, .70),
                     roof=(.30, .29, .28))
    soot = material("Soot-stained castle plaster", (.55, .52, .48), .95,
                    double_sided=True)
    pale = a.trim
    dark = material("Empty window reveals", (.09, .08, .07), .95,
                    double_sided=True)
    timber = material("Charred roof timber", (.22, .16, .12), .92)
    rubble = material("Courtyard rubble field", (.46, .43, .40), .97,
                      double_sided=True)

    # ---- standing ranges with broken parapets ------------------------------
    for x0, x1, top in FACADE_SEGS:
        m.block((x0 + x1) / 2, 39.0, BASE, x1 - x0, 20.0, top - BASE, soot)
    for y0, y1, top in WEST_SEGS:
        m.block(-64.0, (y0 + y1) / 2, BASE, 14.0, y1 - y0, top - BASE, soot)
    for x0, x1, top in SOUTH_SEGS:
        m.block((x0 + x1) / 2, -36.0, BASE, x1 - x0, 14.0, top - BASE, soot)
    for y0, y1, top in EAST_SEGS:
        m.block(23.0, (y0 + y1) / 2, BASE, 14.0, y1 - y0, top - BASE, soot)
    prism_ring(m, LOBE, BASE, 6.0, soot)
    # collapsed south-east band: three descending ruin masses tying the south
    # range to the east annex lobe (the ring edge runs diagonally there)
    m.block(10, -36, BASE, 12, 10, 7.0 - BASE, soot)
    m.block(19.5, -30, BASE, 13, 10, 6.5 - BASE, soot)
    m.block(35, -24, BASE, 22, 12, 6.0 - BASE, soot)
    # courtyard rubble field inside the standing walls
    m.block(-20.5, 0.0, BASE, 73.0, 58.0, BASE + 2.8, rubble)
    if lod < 2:
        for cx, cy, w, d, h in RUBBLE:
            m.block(cx, cy, 2.8, w, d, h - 2.8, rubble)
        # string course and plinth on the facade range
        m.block(-20.0, 49.1, 4.6, 90.0, .5, .5, pale)
        m.block(-20.0, 49.1, 11.9, 90.0, .5, .6, pale)

    # ---- empty window reveals, three storeys on the facade -----------------
    if lod < 2:
        # face() runs u along (-ny, nx) and offsets along the normal, so the
        # normals below keep u on +X (facade) / +Y (west) and push the quads
        # clear of the wall faces.
        ff = face(0, 49.12, 0, 0, -1)
        xs = range(-63, 25, 4 if lod == 0 else 8)
        for x in xs:
            for z in (2.2, 6.2, 10.2):
                m.add([ff(x + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.1), (-.8, 2.1))],
                      [(0, 1, 2, 3)], dark)
                if lod == 0:
                    m.block(x, 49.1, z + 2.3, 2.0, .4, .3, pale)
        wf = face(-71.12, 0, 0, 1, 0)
        for y in range(-38, 45, 4 if lod == 0 else 8):
            for z in (2.2, 6.2):
                m.add([wf(y + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.1), (-.8, 2.1))],
                      [(0, 1, 2, 3)], dark)
        ef = face(30.05, 0, 0, 1, 0)
        for y in range(0, 45, 4 if lod == 0 else 8):
            for z in (2.2, 6.2):
                m.add([ef(y + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.1), (-.8, 2.1))],
                      [(0, 1, 2, 3)], dark)
        sf = face(0, -43.05, 0, 0, -1)
        for x in range(-55, 8, 4 if lod == 0 else 8):
            for z in (2.2, 6.2):
                m.add([sf(x + dx, z + dz, .06) for dx, dz in
                       ((-.8, 0), (.8, 0), (.8, 2.1), (-.8, 2.1))],
                      [(0, 1, 2, 3)], dark)

    # ---- roof-truss remnants and chimneys on the facade range -------------
    if lod < 2:
        for x in range(-4, 25, 4):
            m.block(x, 39.0, 14.0, .35, .35, 2.0, timber)
            m.beam((x, 39.0, 15.8), (x + 4, 39.0, 16.6), .22, timber)
            if lod == 0:
                m.beam((x, 39.0, 14.2), (x + 4, 33.0, 15.4), .18, timber)
        for cx in (-30.0, -8.0, 14.0):
            m.block(cx, 40.0, 13.0, 1.7, 1.7, 4.2, soot)
            m.block(cx, 40.0, 17.2, 2.1, 2.1, .5, pale)

    # ---- Sigismund's Tower: square stage, clock stage, broken top ----------
    m.block(TX, TY, BASE, 13.0, 13.0, 8.0 - BASE, soot)
    m.block(TX, TY, 7.6, 13.8, 13.8, .6, pale)
    m.block(TX, TY, 8.2, 11.5, 11.5, 14.0, soot)
    m.block(TX, TY, 21.8, 12.3, 12.3, .6, pale)
    m.block(TX, TY, 22.4, 11.5, 11.5, 7.6, soot)      # clock stage
    m.block(TX, TY, 29.6, 12.3, 12.3, .6, pale)
    if lod < 2:
        tf = face(TX, TY + 5.8, 0, 0, 1)
        n = 12
        ring = [(1.5 * math.cos(math.tau * i / n), 26.0 + 1.5 * math.sin(math.tau * i / n))
                for i in range(n)]
        m.add([tf(u, z, .06) for u, z in ring], [tuple(range(n))], pale)
        ring2 = [(1.1 * math.cos(math.tau * i / n), 26.0 + 1.1 * math.sin(math.tau * i / n))
                 for i in range(n)]
        m.add([tf(u, z, .10) for u, z in ring2], [tuple(range(n))], dark)
        m.beam((TX, TY + 5.9, 26.0), (TX + .9, TY + 5.9, 26.6), .10, dark)
        m.beam((TX, TY + 5.9, 26.0), (TX, TY + 5.9, 27.0), .10, dark)
        for z in (9.6, 15.0):
            for u in (-2.6, 0.0, 2.6):
                m.add([tf(u + dx, z + dz, .06) for dx, dz in
                       ((-.7, 0), (.7, 0), (.7, 1.9), (-.7, 1.9))],
                      [(0, 1, 2, 3)], dark)
    # broken crown: staggered stump tops, no dome (checked 1940 photo)
    for dx, dy, w, d, h in ((-3.4, -3.4, 6.2, 6.2, 34.6), (3.4, -3.4, 6.2, 6.2, 33.4),
                            (-3.4, 3.4, 6.2, 6.2, 33.0), (3.4, 3.4, 6.2, 6.2, 35.0)):
        m.block(TX + dx, TY + dy, 30.2, w, d, h - 30.2, soot)
    if lod < 2:
        m.block(TX, TY, 30.0, 11.8, 11.8, .5, pale)


if __name__ == "__main__":
    export("warsaw-royal-castle", SIZE, build, grade=(0, -30))
