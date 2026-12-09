"""Bouzov castle: Neo-Gothic ridge castle extruded from its OSM curtain ring.

The footprint is the pinned OSM castle ring way/331183877 (pinned PBF
czech-republic-261201): a 59.8 x 59.4 m outline whose long edge bears 72.8
deg; coordinates are the game/check_fit frame (the model_rings.json dump is
left-handed, so y is flipped and the ring re-wound clockwise).  Like Kokořín
the model extrudes the ring: a ridge base prism, a crenellated curtain band
with its corbel table, and a photo-driven interior - palace range along the
north with a stepped gable at its west end, chapel range west, gate block
south between two round turrets, and the keep tower north-east with the tall
steep spire of the distance view.

Checked photos (Commons, PD: "Hrad Bouzov - pohled z dalky 1" and
"Hrad Bouzov - z podhradi 1"; licences in docs/assets-and-licensing.md) show
pale stone walls, red tile roofs, stepped and crenellated gables, corbelled
parapets and round corner turrets with conical caps, so the cone crowns use
the red tile material instead of Hluboka's verdigris.  en.wikipedia first
mentions the castle in 1317 and dates the Neo-Gothic reconstruction to
1895-1910 under Archduke Eugen (plans by Georg von Hauberrisser); its
dominating eight-storey watchtower is cited at 58 m above the castle base,
which with the ~14 m ridge puts the spire apex at 44 m above the courtyard -
the height the model builds to.

Interior ranges are placed from the photographs inside the OSM ring (the ring
is the only castle geometry in the extract); the ring itself carries the fit.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import (band_walls, dedupe, offset_ring,
                                  ring_merlons, simplify, smooth_loop)
from build_kokorin_castle import pyramid
from build_pernstejn_castle import ridge_roof
from czech_masonry import CzechMasonry
from gothic import face, pinnacle
from landmark_mesh import export, material
from masonry import section

SIZE = (59.8, 59.4)
BASE = -14
WALL_TOP = 8.0

# Pinned OSM castle ring way/331183877, game-frame metres (0.1 m), clockwise.
RING = [
 [
  -20.5,
  -14.1
 ],
 [
  -20.5,
  -12.9
 ],
 [
  -20.2,
  -9.4
 ],
 [
  -20.7,
  -6.6
 ],
 [
  -23.2,
  -7.1
 ],
 [
  -25.2,
  -1.5
 ],
 [
  -22.7,
  -0.8
 ],
 [
  -24.1,
  4.5
 ],
 [
  -24.3,
  5.8
 ],
 [
  -25.5,
  5.5
 ],
 [
  -26.6,
  9.9
 ],
 [
  -25.3,
  10.2
 ],
 [
  -25.7,
  11.7
 ],
 [
  -29.8,
  11.4
 ],
 [
  -29.9,
  15.8
 ],
 [
  -25.7,
  16.2
 ],
 [
  -25.7,
  17.0
 ],
 [
  -25.7,
  17.7
 ],
 [
  -25.6,
  18.4
 ],
 [
  -25.5,
  19.1
 ],
 [
  -25.2,
  20.4
 ],
 [
  -25.0,
  21.4
 ],
 [
  -24.7,
  22.1
 ],
 [
  -24.4,
  22.9
 ],
 [
  -24.1,
  23.5
 ],
 [
  -25.6,
  28.0
 ],
 [
  -21.6,
  29.7
 ],
 [
  -20.2,
  25.2
 ],
 [
  -18.1,
  25.8
 ],
 [
  -10.2,
  26.2
 ],
 [
  -5.0,
  26.2
 ],
 [
  2.7,
  25.7
 ],
 [
  12.2,
  25.5
 ],
 [
  14.3,
  29.7
 ],
 [
  18.7,
  28.1
 ],
 [
  16.4,
  23.6
 ],
 [
  18.9,
  21.4
 ],
 [
  21.7,
  18.3
 ],
 [
  25.9,
  20.6
 ],
 [
  26.9,
  19.3
 ],
 [
  24.0,
  17.4
 ],
 [
  25.7,
  14.6
 ],
 [
  23.5,
  13.4
 ],
 [
  24.5,
  11.7
 ],
 [
  25.3,
  9.3
 ],
 [
  23.2,
  3.3
 ],
 [
  26.8,
  2.3
 ],
 [
  25.2,
  -1.9
 ],
 [
  21.2,
  -0.4
 ],
 [
  20.8,
  -1.8
 ],
 [
  17.7,
  -5.5
 ],
 [
  21.4,
  -8.6
 ],
 [
  20.5,
  -13.3
 ],
 [
  21.4,
  -12.9
 ],
 [
  21.8,
  -12.8
 ],
 [
  22.6,
  -12.7
 ],
 [
  23.2,
  -12.7
 ],
 [
  23.9,
  -12.7
 ],
 [
  25.5,
  -12.9
 ],
 [
  29.0,
  -16.8
 ],
 [
  29.6,
  -18.4
 ],
 [
  29.9,
  -20.1
 ],
 [
  29.7,
  -21.5
 ],
 [
  29.3,
  -22.2
 ],
 [
  29.0,
  -22.7
 ],
 [
  28.7,
  -23.3
 ],
 [
  28.4,
  -23.7
 ],
 [
  28.0,
  -24.2
 ],
 [
  27.5,
  -24.5
 ],
 [
  27.0,
  -24.8
 ],
 [
  26.4,
  -25.1
 ],
 [
  25.4,
  -25.3
 ],
 [
  24.4,
  -25.4
 ],
 [
  23.0,
  -25.3
 ],
 [
  22.2,
  -25.2
 ],
 [
  20.7,
  -24.7
 ],
 [
  20.0,
  -26.6
 ],
 [
  18.8,
  -26.4
 ],
 [
  18.1,
  -29.7
 ],
 [
  14.4,
  -28.8
 ],
 [
  15.1,
  -25.5
 ],
 [
  7.0,
  -23.9
 ],
 [
  6.9,
  -24.3
 ],
 [
  5.1,
  -23.9
 ],
 [
  5.2,
  -23.4
 ],
 [
  0.1,
  -22.6
 ],
 [
  -1.7,
  -22.2
 ],
 [
  -3.5,
  -21.8
 ],
 [
  -4.0,
  -23.9
 ],
 [
  -4.8,
  -23.8
 ],
 [
  -4.5,
  -21.9
 ],
 [
  -6.6,
  -21.2
 ],
 [
  -5.4,
  -16.7
 ],
 [
  -11.3,
  -16.4
 ],
 [
  -11.7,
  -17.4
 ],
 [
  -13.3,
  -17.2
 ],
 [
  -13.0,
  -15.1
 ],
 [
  -18.1,
  -14.1
 ],
 [
  -18.4,
  -16.3
 ],
 [
  -20.5,
  -16.1
 ]
]


def stepped_gable(m, poly, y0, y1, mat):
    """Extrude an X-Z stepped-gable profile across Y (two caps + sides)."""
    n = len(poly)
    v = [(x, y0, z) for x, z in poly] + [(x, y1, z) for x, z in poly]
    f = [tuple(range(n)), tuple(reversed(range(n, 2 * n)))]
    for i in range(n):
        j = (i + 1) % n
        f.append((i, j, n + j, n + i))
    m.add(v, f, mat)


def _merlon_ring(m, cx, cy, r, z, n, mat, *, w=0.9, d=0.55, h=0.95):
    for i in range(n):
        a = math.tau * i / n
        ca, sa = math.cos(a), math.sin(a)

        def ring(zz):
            return [(cx + ca * r - sa * du + ca * dv,
                     cy + sa * r + ca * du + sa * dv, zz)
                    for du, dv in ((-w / 2, -d / 2), (w / 2, -d / 2),
                                   (w / 2, d / 2), (-w / 2, d / 2))]
        m.prism(ring(z), ring(z + h), mat)


def _corbels(m, cx, cy, r, z, n, mat, *, depth=0.65, w=0.55):
    for i in range(n):
        a = math.tau * i / n
        m.beam((cx + r * math.cos(a), cy + r * math.sin(a), z),
               (cx + (r - depth) * math.cos(a), cy + (r - depth) * math.sin(a), z - 0.55),
               w, mat, sides=4)


def _turret_detail(m, a, cx, cy, radius, top, cone, lod, *, tile):
    """Corbelled round turret with a crenellated gallery and conical crown."""
    sides = (16, 12, 8)[lod]
    a.round_stage(cx, cy, [(BASE, radius), (top - 2.2, radius * .98)], a.wall, sides)
    a.round_stage(cx, cy, [(top - 2.2, radius + .18), (top - 1.9, radius + .18)],
                  a.trim, sides)
    if lod < 2:
        _corbels(m, cx, cy, radius + .10, top - 2.25, 10 if lod == 0 else 6, a.trim,
                 depth=.55, w=.42)
    a.round_stage(cx, cy, [(top - 1.9, radius + .42), (top - 0.9, radius + .42)],
                  a.wall, sides)
    if lod < 2:
        _merlon_ring(m, cx, cy, radius + .42, top - 0.9, 10 if lod == 0 else 6,
                     a.wall, w=.55, d=.42, h=.9)
    a.round_stage(cx, cy, [(top - 0.9, radius + .15), (cone, .10)], tile, sides)
    if lod == 0:
        a.cross(cx, cy, cone, 0.55)


def _dormer(m, x, y, z, w, d, h, stone, tile, dark):
    m.block(x, y, z, w, d, h, stone)
    pyramid(m, x, y, w, d, z + h, z + h + 0.9, tile)
    m.block(x, y - d / 2 - 0.03, z + 0.35, w * 0.46, 0.10, h * 0.52, dark)


def _oriel(m, x, y, z0, z1, w, d, stone, trim, glass):
    """Corbelled bay window projecting from a wall face."""
    m.block(x, y, z0, w, d, z1 - z0, stone)
    m.block(x, y, z0 - 0.9, w * .66, d * .66, 0.9, trim, top=(w * .32, d * .32))
    m.block(x, y - d / 2 - 0.03, z0 + 0.5, w * .62, 0.10, z1 - z0 - 1.0, glass)
    m.block(x, y, z1, w + .22, d + .22, 0.30, trim)


def _quoins(m, x, y, z0, z1, stone, trim, lod):
    if lod == 2:
        return
    n = max(2, int((z1 - z0) / 1.35))
    for i in range(n):
        z = z0 + i * (z1 - z0) / n
        off = 0.16 if i % 2 else 0.0
        m.block(x, y, z, 0.58 + off, 0.58 + off, (z1 - z0) / n * 0.92, trim,
                top=(0.5, 0.5))


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.405, .385, .350), trim=(.428, .408, .372),
                     roof=(.315, .145, .078))
    tile = material("Bouzov red clay tile", (.345, .125, .072), .90,
                    double_sided=True)
    slate = material("Bouzov dark slate spire", (.140, .150, .175), .82,
                     double_sided=True)
    a.tile = tile
    a.roof = tile
    a.copper = tile
    stone = a.wall
    dressing = a.trim
    dark = a.dark
    glass = a.glass
    rock = material("Bouzov ridge rock", (.300, .285, .260), .95,
                    double_sided=True)
    court = material("Bouzov court paving", (.395, .365, .315), .95)
    timber = material("Bouzov drawbridge timber", (.155, .100, .055), .92)
    iron = material("Bouzov iron straps", (.090, .092, .095), .55, metallic=0.55)
    gold = material("Bouzov gilded heraldry and clock", (.428, .332, .112), .42,
                    metallic=0.52)

    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.2))[lod]

    # ---- ridge base and curtain band --------------------------------------
    foot = offset_ring(smooth_loop(dedupe(RING), iters=8), 1.5)
    m.prism([(x, y, BASE) for x, y in reversed(foot)],
            [(x, y, 0.0) for x, y in reversed(foot)], rock)
    # Stratified rock courses at the foot.
    if lod < 2:
        for z in (-10.5, -7.2, -3.8):
            m.prism([(x, y, z) for x, y in reversed(foot)],
                    [(x * 0.995, y * 0.995, z + 0.35) for x, y in reversed(foot)],
                    stone)
    inner = smooth_loop(offset_ring(ring, -3.0))
    band_walls(m, ring, inner, -2, WALL_TOP, stone)
    # Coursed ashlar string courses and a coped parapet.
    for z in (2.0, 4.0, 6.0):
        band_walls(m, offset_ring(ring, .10), offset_ring(inner, -.10),
                   z, z + 0.16, dressing)
    m.prism([(x, y, WALL_TOP - .7) for x, y in offset_ring(ring, .25)],
            [(x, y, WALL_TOP + .05) for x, y in offset_ring(ring, .25)],
            dressing)
    if lod < 2:
        ring_merlons(m, offset_ring(ring, .25), WALL_TOP + .05, stone)
    # Arrow loops and a few pointed windows along the curtain.
    if lod < 2:
        for i in range(10 if lod == 0 else 6):
            px, py = ring[int(i * len(ring) / (10 if lod == 0 else 6))]
            m.block(px, py, 3.4, 0.42, 0.32, 1.45, dark)
            m.block(px, py, 3.2, 0.62, 0.40, 0.28, dressing)

    ccx = sum(p[0] for p in inner) / len(inner)
    ccy = sum(p[1] for p in inner) / len(inner)
    v, f = [], []

    def tri(p, q, r):
        base = len(v)
        v.extend([p, q, r])
        f.append((base, base + 1, base + 2))
    n = len(inner)
    for i in range(n):
        p, q = inner[i], inner[(i + 1) % n]
        tri((ccx, ccy, .6), (p[0], p[1], .6), (q[0], q[1], .6))

    # ---- round turrets on the four curtain corners -------------------------
    for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        c = max(((p, sx * p[0] + sy * p[1]) for p in ring),
                key=lambda t: t[1])[0]
        _turret_detail(m, a, c[0], c[1], 1.8, 11.0, 15.0, lod, tile=tile)

    # ---- south gatehouse barbican, merloned, between two turrets ----------
    m.block(0, -22.0, 0, 10.0, 5.0, 12.0, stone)
    m.block(0, -24.45, 0.0, 6.8, 0.5, 7.2, stone)
    m.block(0, -24.55, 0.7, 3.2, 0.35, 5.2, dark)
    # Pointed arch surround and threshold.
    for sgn in (-1.0, 1.0):
        m.block(sgn * 2.15, -24.62, 0.6, 0.55, 0.42, 5.4, dressing)
        m.block(sgn * 1.7, -24.62, 6.0, 1.55, 0.42, 0.45, dressing)
    m.block(0, -24.62, 0.0, 4.5, 0.40, 0.55, dressing)
    # Raised timber drawbridge leaf with iron straps and chains.
    m.block(0, -24.20, 0.9, 3.3, 0.35, 4.4, timber)
    for z in (1.4, 2.6, 3.8):
        m.block(0, -24.02, z, 3.1, 0.12, 0.22, iron)
    for sgn in (-1.0, 1.0):
        m.beam((sgn * 1.35, -24.0, 5.1), (sgn * 2.3, -24.3, 6.7), 0.10, iron, sides=4)
    # Machicolated gallery and crenellations above the gate.
    if lod < 2:
        for i in range(7 if lod == 0 else 4):
            m.block(-4.2 + i * 1.4, -24.75, 8.8, 0.9, 0.55, 0.9, dressing)
        for i in range(6):
            m.block(-4.6 + i * 1.84, -24.55, 12.0, 1.1, 0.55, 1.05, stone)
    # Coats of arms panel above the gate.
    m.block(0, -24.62, 7.0, 2.8, 0.30, 1.6, dressing)
    m.block(0, -24.82, 7.2, 1.9, 0.18, 1.1, gold)
    _turret_detail(m, a, -6.8, -22.0, 1.5, 12.5, 16.5, lod, tile=tile)
    _turret_detail(m, a, 6.8, -22.0, 1.5, 12.5, 16.5, lod, tile=tile)

    # ---- courtyard well and arcades ---------------------------------------
    section(m, 0.0, -4.0, [(0.58, 1.25), (0.92, 1.25), (1.35, 1.05)], dressing,
            (16, 12, 8)[lod])
    if lod < 2:
        for sgn in (-1.0, 1.0):
            m.beam((sgn * 1.5, -4.0, 0.9), (sgn * 1.5, -4.0, 3.3), 0.18, timber, sides=4)
        m.block(0.0, -4.0, 3.3, 4.0, 4.0, 0.45, tile, top=(2.2, 2.2))
        m.block(0.0, -4.0, 3.75, 2.4, 2.4, 0.35, dressing, top=(1.8, 1.8))

    # ---- palace range north with the stepped gable at its west end --------
    palace = [(-18, 16), (14, 16), (14, 24), (-18, 24)]
    m.prism([(x, y, -2) for x, y in palace],
            [(x, y, 12) for x, y in palace], stone)
    ridge_roof(m, palace, 12, 3.0, tile)
    stepped_gable(m, [(-18, 12), (-18, 14.5), (-17.2, 14.5), (-17.2, 16.2),
                      (-16.4, 16.2), (-16.4, 17.9), (-15.6, 17.9),
                      (-15.6, 19.2), (-14.6, 19.2), (-14.6, 12)], 16, 24,
                  stone)
    m.prism([(x, y, 11.4) for x, y in offset_ring(palace, .25)],
            [(x, y, 12.02) for x, y in offset_ring(palace, .25)], dressing)
    for x, y in ((-18, 16), (14, 16), (14, 24), (-18, 24)):
        _quoins(m, x, y, 0.0, 11.8, stone, dressing, lod)
    if lod < 2:
        # Pointed windows on the courtyard face and the stepped-gable front.
        fpal = face(0, 16.0, 0, 0, -1)
        for x in (-14.8, -11.2, -7.6, -4.0, 0.0, 3.8, 7.6, 11.2):
            a.window(fpal, x, 3.2, 1.15, 2.9, lights=2, pane=glass)
            a.window(fpal, x, 7.2, 1.15, 2.7, lights=2, pane=glass)
        # Bay oriel projecting into the court.
        _oriel(m, -7.0, 15.0, 5.2, 10.2, 3.0, 2.0, stone, dressing, glass)
        # Roof dormers and chimney stacks.
        for x in (-12.0, -3.0, 7.0):
            _dormer(m, x, 18.0, 13.2, 1.7, 1.5, 1.4, stone, tile, dark)
        for x in (-9.0, 2.0, 11.0):
            m.block(x, 21.8, 12.0, 1.1, 1.1, 4.2, stone, top=(0.9, 0.9))
            m.block(x, 21.8, 15.6, 1.5, 1.5, 0.55, dressing)
        # Pinnacles on the stepped gable.
        for x, z in ((-17.2, 14.5), (-16.4, 16.2), (-15.6, 17.9)):
            pinnacle(m, x, 16.0, z, 0.75, 2.4, dressing, lod)

    # ---- chapel range west --------------------------------------------------
    chapel = [(-24, -6), (-16, -6), (-16, 8), (-24, 8)]
    m.prism([(x, y, -2) for x, y in chapel],
            [(x, y, 9) for x, y in chapel], stone)
    ridge_roof(m, chapel, 9, 2.5, tile)
    m.prism([(x, y, 8.4) for x, y in offset_ring(chapel, .25)],
            [(x, y, 9.02) for x, y in offset_ring(chapel, .25)], dressing)
    for x, y in ((-24, -6), (-16, -6), (-16, 8), (-24, 8)):
        _quoins(m, x, y, 0.0, 8.8, stone, dressing, lod)
    if lod < 2:
        # Tall chapel lancets on the east and west faces.
        fe = face(-16.0, 0, 0, 1, 0)
        fw = face(-24.0, 0, 0, -1, 0)
        for u in (-4.0, 0.0, 4.0):
            a.window(fe, u, 2.2, 1.4, 4.6, lights=3, pane=glass)
            a.window(fw, u, 2.2, 1.4, 4.6, lights=3, pane=glass)
        # Buttresses and a small flèche on the ridge.
        for y in (-4.0, 0.5, 5.0):
            m.block(-16.4, y, 0.0, 0.8, 1.2, 7.2, stone, top=(0.5, 0.5))
            m.block(-23.6, y, 0.0, 0.8, 1.2, 7.2, stone, top=(0.5, 0.5))
        section(m, -20.0, 1.0, [(9.0, 1.15), (10.4, 0.75), (13.0, 0.08)], slate,
                (8, 6, 4)[lod])
        _dormer(m, -20.0, -3.0, 9.9, 1.3, 1.3, 1.1, stone, tile, dark)

    # ---- east range closing the court's east side --------------------------
    east = [(16, -14), (24, -14), (24, 2), (16, 2)]
    m.prism([(x, y, -2) for x, y in east],
            [(x, y, 10) for x, y in east], stone)
    ridge_roof(m, east, 10, 2.6, tile)
    m.prism([(x, y, 9.4) for x, y in offset_ring(east, .25)],
            [(x, y, 10.02) for x, y in offset_ring(east, .25)], dressing)
    for x, y in ((16, -14), (24, -14), (24, 2), (16, 2)):
        _quoins(m, x, y, 0.0, 9.8, stone, dressing, lod)
    if lod < 2:
        # Courtyard arcade at ground level and a gallery above.
        feast = face(16.0, 0, 0, -1, 0)
        for y in (-11.0, -6.5, -2.0):
            a.arch(feast, -y, 0.9, 2.1, 3.2, pane=dark)
            m.block(15.55, y + 0.1, 0.0, 0.55, 0.55, 4.1, dressing)
        m.block(15.65, -6.0, 4.1, 0.55, 15.6, 0.55, dressing)
        for y in (-11.0, -6.5, -2.0):
            a.window(feast, -y, 5.2, 1.2, 2.6, lights=2, pane=glass)
        # West-facing bay oriel projecting into the courtyard.
        m.block(14.55, -6.0, 5.2, 2.9, 3.2, 4.2, stone)
        m.block(14.55, -6.0, 4.3, 1.7, 2.0, 0.9, dressing, top=(1.0, 1.1))
        m.block(13.08, -6.0, 5.6, 0.10, 1.9, 2.9, glass)
        m.block(14.55, -6.0, 9.4, 3.0, 3.3, 0.30, dressing)
        for y in (-11.0, 1.0):
            _dormer(m, 18.5, y, 11.0, 1.6, 1.4, 1.3, stone, tile, dark)
        m.block(20.0, -12.5, 9.8, 1.0, 1.0, 3.8, stone, top=(0.8, 0.8))
        m.block(20.0, -12.5, 13.2, 1.4, 1.4, 0.5, dressing)

    # ---- keep tower north-east with the tall steep slate spire -----------
    kx, ky = 19.0, 19.0
    sides = (16, 12, 8)[lod]
    a.round_stage(kx, ky, [(BASE, 5.0), (2.0, 4.7), (24.2, 4.4)], stone, sides)
    for z in (7.8, 12.0, 16.0, 20.0):
        a.round_stage(kx, ky, [(z, 4.50), (z + 0.35, 4.50)], dressing, sides)
    if lod < 2:
        _corbels(m, kx, ky, 4.45, 24.3, 16 if lod == 0 else 10, dressing,
                 depth=.65, w=.48)
    a.round_stage(kx, ky, [(24.2, 4.55), (25.0, 5.15), (26.4, 5.15)], stone, sides)
    if lod < 2:
        _merlon_ring(m, kx, ky, 5.15, 26.4, 16 if lod == 0 else 10, stone,
                     w=.62, d=.48, h=.95)
    a.round_stage(kx, ky, [(26.4, 4.25), (33.6, 4.00)], stone, sides)
    if lod < 2:
        _corbels(m, kx, ky, 4.00, 33.9, 12 if lod == 0 else 8, dressing,
                 depth=.50, w=.38)
    a.round_stage(kx, ky, [(33.6, 4.18), (34.2, 4.18)], dressing, sides)
    # Clock face on the south face of the watchtower.
    if lod < 2:
        m.block(kx, ky - 4.06, 29.8, 2.25, 0.24, 2.25, dark)
        m.block(kx, ky - 4.16, 29.85, 2.45, 0.16, 2.45, dressing)
        m.block(kx, ky - 4.22, 30.0, 1.95, 0.10, 1.95, dark)
        for i in range(12):
            ang = math.tau * i / 12
            m.block(kx + 0.95 * math.cos(ang), ky - 4.24,
                    30.95 + 0.95 * math.sin(ang), 0.16, 0.08, 0.16, gold)
        m.beam((kx, ky - 4.28, 31.0), (kx, ky - 4.28, 31.75), 0.09, gold, sides=4)
        m.beam((kx, ky - 4.28, 31.0), (kx + 0.65, ky - 4.28, 30.7), 0.09,
               gold, sides=4)
    # Steep slate spire to the 44.0 m apex.
    a.round_stage(kx, ky, [(34.2, 4.10), (34.8, 3.40), (42.6, 0.48), (44.0, 0.10)],
                  slate, sides)
    if lod == 0:
        a.cross(kx, ky, 43.55, 0.42)
    # Two corbelled bartizans on the gallery.
    if lod < 2:
        for sgn in (-1.0, 1.0):
            _turret_detail(m, a, kx + sgn * 4.7, ky - 2.8, 0.95, 27.4, 32.0, lod,
                           tile=tile)

    m.add(v, f, court)


if __name__ == "__main__":
    export("bouzov-castle", SIZE, build)
