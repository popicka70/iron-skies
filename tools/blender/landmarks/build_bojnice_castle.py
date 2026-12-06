"""Bojnice Castle on its travertine rock (spec 0010 R24).

way/117683843 in the pinned Slovakia extract: the irregular castle
compound outline, a ~107 x 86 m oriented envelope bearing 179.3 deg.
Count Jan Ferenc Palfy's romantic rebuild of 1888-1910 turned the
medieval fortress into an imitation of the Loire chateaux (Wikipedia,
Bojnice Castle); that neo-Gothic/neo-Renaissance silhouette is the 1944
state -- the fire that destroyed the towers broke out on 9 May 1950 and
the towers were rebuilt to the same design by autumn 1951, so the
modelled intact form is also the 1944 form.

Checked photographs (docs/art/landmark-references.md): pale cream
masonry, crenellated parapets, slender round towers with steep conical
copper roofs and corbelled bartizans, crenellated square towers, and a
courtyard loggia with an arcade under a steep pyramidal roof with
pinnacles.  No published tower heights were found, so the silhouette
heights (curtain 11 m, wing eaves 12-16 m, main tower apex ~46 m) are
read off the photographs and the 107 x 86 m footprint.

Ground: the sampled terrain (HeightSource, hungary-slovakia-1944) is
within +1/-10 m of the centre across the rock top and falls away steeply
outside, so the walls seat on footings 12 m below the centre grade.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch5_masonry import Church
from build_hluboka_castle import (band_walls, dedupe, offset_ring,
                                  ring_merlons, simplify, smooth_loop)
from gothic import face
from landmark_mesh import export, material

SIZE = (107.2, 86.2)         # the ring's oriented envelope (model_placement)
BASE = -12.0                 # footings; rock top within +1/-10 m of centre
CURTAIN = 11.0               # crenellated curtain-wall eave

# way/117683843 in the ring's oriented-envelope frame (origin = envelope
# centre, +X along the long edge, bearing 179.3 deg), metres, rounded.
RING = [[-38.5, -39.4], [-39.4, -37.6], [-40.1, -36.1], [-41.6, -33.1],
        [-34.3, -29.7], [-30.9, -28.1], [-38.8, -0.1], [-45.3, -1.0],
        [-49.3, -1.5], [-53.6, 4.9], [-48.6, 11.0], [-44.8, 10.0],
        [-42.9, 11.1], [-14.4, 40.6], [-5.7, 43.1], [-4.9, 40.2],
        [24.4, 35.2], [34.2, 26.6], [35.1, 25.9], [42.4, 36.9],
        [53.6, 31.8], [50.4, 19.2], [50.6, 11.9], [50.8, 8.6],
        [53.1, -1.3], [53.6, -14.1], [49.1, -18.5], [47.9, -17.9],
        [44.7, -24.1], [39.3, -30.1], [34.0, -36.2], [33.4, -38.8],
        [31.8, -41.0], [29.5, -42.2], [26.6, -42.2], [24.5, -41.3],
        [-20.5, -43.1], [-27.6, -37.4], [-37.1, -42.2]]


def _hash(i):
    return (math.sin(i * 12.9898) * 43758.5453) % 1.0


def _signed_area(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
               - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring)))


def curtain(m, ring, c, lod):
    """The crenellated compound wall; courts stay open inside it."""
    inner = smooth_loop(offset_ring(smooth_loop(ring, 5, .35), -2.4), 3, .5)
    band_walls(m, ring, inner, BASE, CURTAIN, c.wall)
    m.prism([(x, y, CURTAIN - .7) for x, y in offset_ring(ring, .3)],
            [(x, y, CURTAIN + .05) for x, y in offset_ring(ring, .3)], c.trim)
    if lod < 2:
        ring_merlons(m, offset_ring(ring, .3), CURTAIN + .05, c.wall, pitch=3.1)
    # Courtyard floor at grade (centroid fan over the inner loop).
    ccx = sum(p[0] for p in inner) / len(inner)
    ccy = sum(p[1] for p in inner) / len(inner)
    v, f = [], []

    def tri(a, b, cc):
        base = len(v)
        v.extend([a, b, cc])
        f.append((base, base + 1, base + 2))
    n = len(inner)
    for i in range(n):
        p, q = inner[i], inner[(i + 1) % n]
        tri((ccx, ccy, .3), (p[0], p[1], .3), (q[0], q[1], .3))
        tri((p[0], p[1], BASE), (q[0], q[1], BASE), (q[0], q[1], .3))
        tri((p[0], p[1], BASE), (q[0], q[1], .3), (p[0], p[1], .3))
    m.add(v, f, c.court)


def wing(m, c, x, y, w, d, eave, rise, *, along="x"):
    """One wing block with its own steep pitched roof (Czech-batch rule:
    separate blocks, never a folded roof over the compound outline)."""
    c.stage(x, y, w, d, BASE, eave, corners=False, stone=c.wall)
    for z in (4.5, eave - .8):
        m.block(x, y, z, w + .5, d + .5, .55, c.trim)
    if lod_ok(c, 1):
        for sy in (-1, 1):
            f = face(x, y + sy * d / 2, 0, 0, sy)
            for i in range(max(2, int(w // 8))):
                u = (i + .5) / max(2, int(w // 8)) - .5
                c.window(f, u * w * .8, 5.2, 1.6, 3.4, lights=1, pane=c.dark)
    if along == "x":
        c.gable(x - w / 2, x + w / 2, y, d, eave, eave + rise, hips=1.6,
                mat=c.roof)
    else:
        c.gable(y - d / 2, y + d / 2, x, w, eave, eave + rise, hips=1.6,
                mat=c.roof, cross=True)


def lod_ok(c, lo):
    return c.lod <= lo


def round_tower(m, c, x, y, r, shaft_top, cone_top, *, gallery=False,
                bartizan=False):
    """Slender round tower with a steep conical copper roof."""
    sides = (14, 10, 7)[c.lod]
    c.round_stage(x, y, [(BASE, r * 1.12), (shaft_top, r)], c.wall, sides)
    if c.lod < 2:
        for i in range(4 if c.lod == 0 else 2):
            a = math.tau * i / 4 + .4
            f = face(x + math.cos(a) * r, y + math.sin(a) * r, 0,
                     math.cos(a), math.sin(a))
            c.window(f, 0, shaft_top * .45, 1.3, 2.6, pane=c.dark)
            c.window(f, 0, shaft_top * .75, 1.3, 2.6, pane=c.dark)
    c.round_stage(x, y, [(shaft_top - .6, r + .3), (shaft_top + .1, r + .3)],
                  c.trim, sides)
    if gallery and c.lod < 2:
        c.round_stage(x, y, [(shaft_top * .62, r + .5),
                             (shaft_top * .62 + .5, r + .5)], c.trim, sides)
    if bartizan and c.lod < 2:
        c.round_stage(x, y, [(shaft_top - 5.0, r + .8),
                             (shaft_top - 4.2, r + 1.0),
                             (shaft_top - 2.6, r + .4)], c.trim, sides)
    c.round_stage(x, y, [(shaft_top + .1, r + .15), (cone_top, .12)],
                  c.copper, sides)
    if c.lod < 2:
        m.beam((x, y, cone_top - .3), (x, y, cone_top + 1.6), .16, c.trim,
               sides=6)


def square_tower(m, c, x, y, w, top, *, merlons=True):
    c.stage(x, y, w, w, BASE, top, corners=True, stone=c.wall)
    if c.lod < 2:
        f = face(x, y - w / 2, 0, 0, -1)
        c.window(f, 0, top * .5, 1.5, 3.0, pane=c.dark)
        f = face(x, y + w / 2, 0, 0, 1)
        c.window(f, 0, top * .5, 1.5, 3.0, pane=c.dark)
    if merlons:
        c.parapet(x, y, w + .3, w + .3, top)


def loggia(m, c, x, y, length, *, lod):
    """Courtyard arcade loggia under a steep pyramidal roof (photo 2)."""
    c.stage(x, y, length, 5.0, BASE, 12.0, corners=False, stone=c.wall)
    if lod < 2:
        f = face(x, y - 2.5, 0, 0, -1)
        n = max(3, int(length // 4))
        for i in range(n):
            u = (i + .5) / n - .5
            c.arch(f, u * length * .86, 1.0, 2.6, 5.6)
    c.gable(x - length / 2, x + length / 2, y, 6.4, 12.0, 19.0, hips=1.2,
            mat=c.roof)
    if lod == 0:
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(x + sx * (length / 2 - .4), y + sy * 2.6, 12.0,
                        .7, .7, 3.2, c.trim, top=(.2, .2))


def build(mesh, lod):
    c = Church(mesh, lod, stone=(.80, .76, .66), trim=(.70, .64, .52),
               roof=(.32, .44, .38), base=BASE)
    c.copper = material("Bojnice copper roof", (.34, .50, .42), .60, .12,
                        double_sided=True)
    c.court = material("Bojnice court gravel", (.50, .46, .38), .96)

    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.6))[lod]
    if _signed_area(ring) > 0:
        ring = ring[::-1]

    curtain(mesh, ring, c, lod)
    # Wing masses inside the curtain, each with its own roof.
    wing(mesh, c, 5.0, 16.0, 34.0, 26.0, 16.0, 9.0)          # main block
    wing(mesh, c, -32.0, 10.0, 22.0, 30.0, 13.0, 7.5, along="y")   # west
    wing(mesh, c, 5.0, -24.0, 40.0, 18.0, 13.0, 7.5)         # south
    wing(mesh, c, 38.0, 2.0, 16.0, 30.0, 12.0, 7.0, along="y")     # east
    # The tall central round tower with gallery and conical copper roof.
    round_tower(mesh, c, 5.0, 16.0, 6.0, 34.0, 46.0,
                gallery=True, bartizan=True)
    # Slender corner turrets on the curtain corners (photo proportions).
    round_tower(mesh, c, -36.0, -35.0, 3.4, 20.0, 28.0)
    round_tower(mesh, c, 28.0, -38.0, 3.2, 19.0, 27.0)
    round_tower(mesh, c, 46.0, 30.0, 3.4, 20.0, 28.0)
    round_tower(mesh, c, -46.0, 6.0, 3.2, 18.5, 26.0)
    # Crenellated square towers at the north and south gates.
    square_tower(mesh, c, -12.0, 37.0, 7.0, 19.0)
    square_tower(mesh, c, 24.0, -38.0, 6.5, 17.5)
    loggia(mesh, c, 5.0, -2.0, 26.0, lod=lod)


if __name__ == "__main__":
    export("bojnice-castle", SIZE, build, grade=(5, -24))