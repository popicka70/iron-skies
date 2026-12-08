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
No intact Baroque pitched roof is added.  Colours: soot-grey plaster, dark
empty reveals, pale stone trim.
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
BASE = -10.0

# Broken parapet lines per facade-range segment (x0, x1, top).
FACADE_SEGS = [(-65, -53, 13.2), (-53, -41, 14.4), (-41, -29, 12.9),
               (-29, -17, 14.6), (-17, -5, 13.5), (-5, 7, 14.2),
               (7, 17, 12.8), (17, 26, 14.0)]
WEST_SEGS = [(-43, -25, 11.4), (-25, -7, 12.2), (-7, 11, 10.8), (11, 29, 11.8),
             (29, 47, 11.2)]
SOUTH_SEGS = [(-57, -39, 10.4), (-39, -21, 11.1), (-21, -3, 10.0), (-3, 9, 10.8)]
EAST_SEGS = [(-2, 12, 11.6), (12, 26, 10.6), (26, 38, 11.9), (38, 49, 11.0)]
# Southeast lobe of the block (the demolished east annex): low ruin mass.
LOBE = [(30.0, -2.0), (44.0, -26.8), (62.0, -11.0), (79.2, -8.4),
        (76.0, -1.6), (67.3, 15.8), (30.9, -2.1)]
COURT = [(-57.0, -29.0), (16.0, -29.0), (16.0, 29.0), (-57.0, 29.0)]
RUBBLE = [(-52, -24, 5, 9, 3.6), (-30, -8, 7, 6, 4.1), (-8, -20, 8, 7, 3.4),
          (4, 6, 6, 8, 3.8), (-44, 10, 6, 7, 3.5), (-16, 16, 9, 6, 4.0),
          (-36, -14, 4, 5, 3.0), (-2, 18, 5, 4, 3.2)]
TX, TY = 20.0, 41.0          # Sigismund's Tower, north end of the facade


def _facade_top(x):
    for x0, x1, top in FACADE_SEGS:
        if x0 <= x <= x1:
            return top
    return 13.0


def _reveal(m, f, u, z, w, h, glass, trim, lod, *, pediment=False):
    """A charred window reveal with a pale stone surround and optional hood."""
    hw = w * 0.5
    m.add([f(u - hw, z, .055), f(u + hw, z, .055),
           f(u + hw, z + h, .055), f(u - hw, z + h, .055)],
          [(0, 1, 2, 3)], glass)
    if lod >= 2:
        return
    m.beam(f(u - hw - .09, z - .06, .025), f(u - hw - .09, z + h + .09, .025),
           .16, trim)
    m.beam(f(u + hw + .09, z - .06, .025), f(u + hw + .09, z + h + .09, .025),
           .16, trim)
    m.beam(f(u - hw - .09, z + h + .09, .025), f(u + hw + .09, z + h + .09, .025),
           .16, trim)
    m.beam(f(u - hw - .16, z - .14, .02), f(u + hw + .16, z - .14, .02),
           .22, trim)
    if pediment and lod == 0:
        apex = z + h + .62
        m.beam(f(u - hw - .16, z + h + .05, .015), f(u, apex, .015), .15, trim)
        m.beam(f(u, apex, .015), f(u + hw + .16, z + h + .05, .015), .15, trim)


def _jagged_crest(m, x0, x1, y, top, mat, lod, seed=0):
    """Broken parapet teeth along a wall head."""
    if lod == 2:
        return
    step = 5.0 if lod == 0 else 9.0
    n = max(1, int((x1 - x0) / step))
    for i in range(n):
        x = x0 + (x1 - x0) * (i + .5) / n
        h = .45 + .35 * ((i * 7 + seed) % 3)
        m.block(x, y, top - .10, .90, 1.0, h, mat)


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.55, .52, .48), trim=(.78, .75, .70),
                     roof=(.30, .29, .28))
    soot = material("Soot-stained castle plaster", (.55, .52, .48), .95,
                    double_sided=True)
    soot_dark = material("Charred damp plaster", (.40, .38, .35), .96,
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
        _jagged_crest(m, x0, x1, 39.0, top, soot_dark, lod, seed=int(x0))
    for y0, y1, top in WEST_SEGS:
        m.block(-64.0, (y0 + y1) / 2, BASE, 14.0, y1 - y0, top - BASE, soot)
        if lod < 2:
            for k in range(max(1, int((y1 - y0) / 6))):
                yy = y0 + (y1 - y0) * (k + .5) / max(1, int((y1 - y0) / 6))
                m.block(-64.0, yy, top - .10, 1.0, .9,
                        .45 + .3 * (k % 3), soot_dark)
    for x0, x1, top in SOUTH_SEGS:
        m.block((x0 + x1) / 2, -36.0, BASE, x1 - x0, 14.0, top - BASE, soot)
        _jagged_crest(m, x0, x1, -36.0, top, soot_dark, lod, seed=int(x0) + 2)
    for y0, y1, top in EAST_SEGS:
        m.block(23.0, (y0 + y1) / 2, BASE, 14.0, y1 - y0, top - BASE, soot)
        if lod < 2:
            for k in range(max(1, int((y1 - y0) / 6))):
                yy = y0 + (y1 - y0) * (k + .5) / max(1, int((y1 - y0) / 6))
                m.block(23.0, yy, top - .10, .9, 1.0,
                        .45 + .3 * ((k + 1) % 3), soot_dark)
    prism_ring(m, LOBE, BASE, 6.0, soot)
    # collapsed south-east band: three descending ruin masses tying the south
    # range to the east annex lobe (the ring edge runs diagonally there)
    m.block(10, -36, BASE, 12, 10, 7.0 - BASE, soot)
    m.block(19.5, -30, BASE, 13, 10, 6.5 - BASE, soot)
    m.block(35, -24, BASE, 22, 12, 6.0 - BASE, soot)

    # ---- corner pavilions (Saxon/Baroque massing), kept inside the ring ----
    for px, py, pw, pd, top in ((-58.0, -34.0, 10.0, 8.0, 18.2),
                                (-58.0, 40.0, 10.0, 8.0, 17.4),
                                (20.0, 42.0, 10.0, 8.0, 17.8)):
        m.block(px, py, BASE, pw, pd, top - BASE, soot)
        if lod < 2:
            for sxx in (-1, 1):
                for syy in (-1, 1):
                    m.block(px + sxx * (pw / 2 - .55), py + syy * (pd / 2 - .55),
                            3.0, .72, .72, top - 3.8, pale)
            m.block(px, py, top - .55, pw + .20, pd + .20, .45, pale)

    # ---- rusticated ground plinth and pilaster bays on the square front ----
    if lod < 2:
        # alternating rustication courses (only where the ring carries the front)
        for z in (0.5, 1.3, 2.1, 2.9):
            m.block(-1.5, 49.06, z, 55.0, .18, .34, soot_dark)
        # projecting pilaster strips with capitals
        for x in range(-27, 26, 6):
            top = _facade_top(x)
            if top <= 5.0:
                continue
            m.block(x, 49.12, 3.4, .56, .26, top - 4.2, soot)
            m.block(x, 49.16, top - 1.1, .72, .34, .45, pale)
        # string courses
        m.block(-1.5, 49.10, 3.6, 55.0, .24, .45, pale)
        m.block(-1.5, 49.10, 10.9, 55.0, .20, .36, pale)

    # ---- empty window reveals, three storeys on the facade -----------------
    if lod < 2:
        ff = face(0, 49.12, 0, 0, -1)
        xs = range(-63, 25, 4 if lod == 0 else 8)
        for x in xs:
            for z in (2.2, 6.2, 10.2):
                if z + 2.1 > _facade_top(x):
                    continue
                _reveal(m, ff, x, z, 1.6, 2.1, dark, pale, lod,
                        pediment=(z > 5 and lod == 0))
        wf = face(-71.12, 0, 0, 1, 0)
        for y in range(-38, 45, 4 if lod == 0 else 8):
            for z in (2.2, 6.2):
                _reveal(m, wf, y, z, 1.6, 2.1, dark, pale, lod,
                        pediment=(lod == 0))
        ef = face(30.05, 0, 0, 1, 0)
        for y in range(0, 45, 4 if lod == 0 else 8):
            for z in (2.2, 6.2):
                _reveal(m, ef, y, z, 1.6, 2.1, dark, pale, lod,
                        pediment=(lod == 0))
        sf = face(0, -43.05, 0, 0, -1)
        for x in range(-55, 8, 4 if lod == 0 else 8):
            for z in (2.2, 6.2):
                _reveal(m, sf, x, z, 1.6, 2.1, dark, pale, lod)

    # ---- inner courtyard faces: empty reveals and burnt floor beams --------
    if lod < 2:
        # The courtyard faces use the face() helper's u axis, which is mirrored
        # for +Y normals (x = x0 - ny*u).  Keep the normal pointing out of the
        # masonry (-Y here) so u stays world +X, and stop every row at its own
        # wall end: the block ring is interrupted at the south-east collapse.
        nf = face(0, 28.90, 0, 0, -1)     # facade range inner (courtyard) face
        for x in range(-54, 14, 6 if lod == 0 else 10):
            for z in (2.4, 6.4, 10.0):
                _reveal(m, nf, x, z, 1.5, 2.0, dark, pale, lod)
        of = face(0, -28.90, 0, 0, -1)    # south range inner face
        for x in range(-54, 8, 6 if lod == 0 else 10):
            for z in (2.4, 6.4):
                _reveal(m, of, x, z, 1.5, 2.0, dark, pale, lod)
        wif = face(-56.95, 0, 0, 1, 0)
        for y in range(-26, 28, 6 if lod == 0 else 10):
            for z in (2.4, 6.4):
                _reveal(m, wif, y, z, 1.5, 2.0, dark, pale, lod)
        eif = face(15.95, 0, 0, -1, 0)    # east range inner face; u mirrors to -Y
        for u in range(-28, 2, 6 if lod == 0 else 10):
            for z in (2.4, 6.4):
                _reveal(m, eif, u, z, 1.5, 2.0, dark, pale, lod)
        # charred floor beams projecting into the open courts, and partition stubs
        # (each row stops where its own wall run ends at the collapsed corner)
        for x in range(-52, 14, 8):
            for z in (4.3, 8.4):
                m.beam((x, 29.0, z), (x, 27.2, z), .24, timber)
        for x in range(-52, 8, 8):
            for z in (4.3, 8.4):
                m.beam((x, -29.0, z), (x, -27.2, z), .24, timber)
        for y in range(-26, 27, 8):
            for z in (4.2, 8.2):
                m.beam((-57.0, y, z), (-55.2, y, z), .24, timber)
        for y in range(0, 27, 8):
            for z in (4.2, 8.2):
                m.beam((16.0, y, z), (14.2, y, z), .24, timber)
        for cx, cy, w, d, h in ((-44, -6, 1.2, 7.0, 5.2), (-22, 12, 6.5, 1.2, 4.4),
                                (8, -12, 1.2, 6.0, 3.6), (-8, 22, 5.0, 1.2, 4.8)):
            m.block(cx, cy, 0.0, w, d, h, soot_dark)
            m.block(cx, cy, h, w * 1.15, d * 1.15, .35, pale)

    # ---- main courtyard gateway on the square front -----------------------
    if lod < 2:
        m.block(10.0, 49.15, BASE, 9.0, .55, 16.4 - BASE, soot)
        m.block(10.0, 49.20, 15.8, 9.5, .75, .55, pale)
        if lod == 0:
            for x in (6.2, 8.4, 11.6, 13.8):
                m.block(x, 49.20, 15.2, .45, .60, 1.1, soot)
        gf = face(10.0, 49.42, 0, 0, 1)
        _reveal(m, gf, 0.0, .0, 5.4, 7.4, dark, pale, lod, pediment=False)
        for u in (-2.4, 2.4):
            m.beam(gf(u, 0.0, .02), gf(u, 7.0, .02), .20, pale)

    # ---- roof-truss remnants and chimneys on the facade range -------------
    if lod < 2:
        for x in range(-4, 25, 4):
            top = _facade_top(x)
            m.block(x, 39.0, top - .25, .35, .35, 2.0, timber)
            m.beam((x, 39.0, top + 1.55), (x + 4, 39.0, top + 2.35), .22, timber)
            if lod == 0:
                m.beam((x, 39.0, top - .05), (x + 4, 33.0, top + 1.15), .18, timber)
        for cx in (-30.0, -8.0, 14.0):
            top = _facade_top(cx)
            m.block(cx, 40.0, top - .45, 1.7, 1.7, 4.2, soot)
            m.block(cx, 40.0, top + 3.75, 2.1, 2.1, .5, pale)

    # ---- courtyard rubble field inside the standing walls -----------------
    # Hidden foundation slab (below grade) and the visible rubble floor/mounds.
    m.block(-20.5, 0.0, BASE, 73.0, 58.0, 2.8, rubble)
    if lod < 2:
        m.block(-20.5, 0.0, 0.0, 73.0, 58.0, .55, rubble)
        for cx, cy, w, d, h in RUBBLE:
            m.block(cx, cy, 0.0, w, d, h, rubble)
            # tumbled slabs and charred beams on the piles
            if lod == 0:
                m.block(cx + w * .28, cy - d * .20, h - .9, w * .22, d * .18,
                        .65, pale)
                m.beam((cx - w * .3, cy - d * .3, h - .2),
                       (cx + w * .15, cy + d * .25, h + .35), .20, timber)

    # ---- Sigismund's Tower: square stage, clock stage, broken top ----------
    m.block(TX, TY, BASE, 13.0, 13.0, 8.0 - BASE, soot)
    m.block(TX, TY, 7.6, 13.8, 13.8, .6, pale)
    m.block(TX, TY, 8.2, 11.5, 11.5, 14.0, soot)
    m.block(TX, TY, 21.8, 12.3, 12.3, .6, pale)
    m.block(TX, TY, 22.4, 11.5, 11.5, 7.6, soot)      # clock stage
    m.block(TX, TY, 29.6, 12.3, 12.3, .6, pale)
    if lod < 2:
        # corner pilasters and string courses on the standing shaft
        for sxx in (-1, 1):
            for syy in (-1, 1):
                m.block(TX + sxx * 5.5, TY + syy * 5.5, 0.0, .62, .62, 28.0, pale)
        m.block(TX, TY, 3.5, 13.4, 13.4, .40, pale)
        m.block(TX, TY, 18.1, 13.1, 13.1, .40, pale)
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
        # exposed broken copper stump seated on the staggered crown (no dome)
        if lod == 0:
            m.block(TX, TY, 33.0, 5.8, 5.8, 2.0, material(
                "Torn copper dome stump", (.18, .27, .22), .72))


if __name__ == "__main__":
    export("warsaw-royal-castle", SIZE, build, grade=(0, -30))
