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
                                  ring_merlons, simplify, smooth_loop, turret)
from build_kokorin_castle import pyramid
from build_pernstejn_castle import ridge_roof
from czech_masonry import CzechMasonry
from landmark_mesh import export, material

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


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.79, .77, .71), trim=(.85, .82, .74),
                     roof=(.40, .13, .08))
    tile = material("Bouzov red tile", (.40, .13, .08), .9,
                    double_sided=True)
    a.copper = tile                     # red cone crowns, not verdigris
    stone = material("Bouzov stone", (.79, .77, .71), .93, double_sided=True)
    rock = material("Bouzov ridge rock", (.33, .30, .26), .95,
                    double_sided=True)
    court = material("Bouzov court paving", (.48, .44, .37), .95)
    dressing = a.trim

    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.2))[lod]

    # ---- ridge base and curtain band --------------------------------------
    # The base is a smoothed, widened copy of the ring: the raw ring's
    # survey notches would read as gear teeth under the castle, but a ridge
    # is an organic mass wider than the curtain it carries.
    foot = offset_ring(smooth_loop(dedupe(RING), iters=8), 1.5)
    m.prism([(x, y, BASE) for x, y in reversed(foot)],
            [(x, y, 0.0) for x, y in reversed(foot)], rock)
    inner = smooth_loop(offset_ring(ring, -3.0))
    band_walls(m, ring, inner, -2, WALL_TOP, stone)
    m.prism([(x, y, WALL_TOP - .7) for x, y in offset_ring(ring, .25)],
            [(x, y, WALL_TOP + .05) for x, y in offset_ring(ring, .25)],
            dressing)
    if lod < 2:
        ring_merlons(m, offset_ring(ring, .25), WALL_TOP + .05, stone)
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
        turret(m, a, c[0], c[1], 1.8, 11.0, stone, lod, cone=15.0)

    # ---- gate block south, merloned, between two turrets -------------------
    m.block(0, -22.0, 0, 12.0, 5.0, 10.0, stone)
    m.prism([(-6.3, -24.8, 9.6), (6.3, -24.8, 9.6), (6.3, -19.2, 9.6),
             (-6.3, -19.2, 9.6)],
            [(-6.0, -24.5, 10.2), (6.0, -24.5, 10.2), (6.0, -19.5, 10.2),
             (-6.0, -19.5, 10.2)], dressing)
    if lod < 2:
        for i in range(5):
            m.block(-4.8 + i * 2.4, -24.6, 10.2, .9, .5, 1.0, stone)
    turret(m, a, -6.8, -22.0, 1.5, 12.5, stone, lod, cone=16.0)
    turret(m, a, 6.8, -22.0, 1.5, 12.5, stone, lod, cone=16.0)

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

    # ---- chapel range west --------------------------------------------------
    chapel = [(-24, -6), (-16, -6), (-16, 8), (-24, 8)]
    m.prism([(x, y, -2) for x, y in chapel],
            [(x, y, 9) for x, y in chapel], stone)
    ridge_roof(m, chapel, 9, 2.5, tile)
    m.prism([(x, y, 8.4) for x, y in offset_ring(chapel, .25)],
            [(x, y, 9.02) for x, y in offset_ring(chapel, .25)], dressing)

    # ---- east range closing the court's east side --------------------------
    east = [(16, -14), (24, -14), (24, 2), (16, 2)]
    m.prism([(x, y, -2) for x, y in east],
            [(x, y, 10) for x, y in east], stone)
    ridge_roof(m, east, 10, 2.6, tile)
    m.prism([(x, y, 9.4) for x, y in offset_ring(east, .25)],
            [(x, y, 10.02) for x, y in offset_ring(east, .25)], dressing)

    # ---- keep tower north-east with the tall steep spire -------------------
    kx, ky = 19.0, 19.0
    m.prism([(kx - 3.5, ky - 3.5, BASE), (kx + 3.5, ky - 3.5, BASE),
             (kx + 3.5, ky + 3.5, BASE), (kx - 3.5, ky + 3.5, BASE)],
            [(kx - 3.5, ky - 3.5, 26.0), (kx + 3.5, ky - 3.5, 26.0),
             (kx + 3.5, ky + 3.5, 26.0), (kx - 3.5, ky + 3.5, 26.0)], stone)
    m.prism([(x, y, 25.6) for x, y in
             ((kx - 3.9, ky - 3.9), (kx + 3.9, ky - 3.9), (kx + 3.9, ky + 3.9),
              (kx - 3.9, ky + 3.9))],
            [(x, y, 27.4) for x, y in
             ((kx - 3.7, ky - 3.7), (kx + 3.7, ky - 3.7), (kx + 3.7, ky + 3.7),
              (kx - 3.7, ky + 3.7))], dressing)
    pyramid(m, kx, ky, 7.8, 7.8, 27.4, 44.0, tile)
    if lod < 2:
        turret(m, a, kx + 4.6, ky - 4.6, 1.1, 27.0, stone, lod, cone=31.0)
        turret(m, a, kx - 4.6, ky + 4.6, 1.1, 27.0, stone, lod, cone=31.0)

    m.add(v, f, court)


if __name__ == "__main__":
    export("bouzov-castle", SIZE, build)
