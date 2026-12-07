"""Pont Transbordeur, Marseille — June 1944 (spec 0010, provence-1944).

The 1905 Ferdinand Arnodin transporter bridge across the mouth of the Vieux-Port:
two steel pylons 86.60 m high (240 t each), a 239 m deck 52 m above the sea,
and a 120 m2 / 20 t nacelle shuttling below it (fr.wikipedia "Pont transbordeur
de Marseille").  The Germans blew it up on 22 August 1944 (only the north pylon
fell); mid-1944 means June-early August, so the bridge is modelled standing and
intact.  It is not in modern OSM: the manual placement follows the historical
photos and the quay geometry, with the north pylon at the brief's point
(43.2950, 5.3627) and the south pylon on the Quai de Rive Neuve.

The pinned 30 m tile set does not carve the harbour: the quays sample 6-10 m,
the water in the basin 0.8-3 m.  The model is seated on the north quay
(grade point at the north pylon), so the deck is at 52 m MSL (z=46 m) and the
pylon tops at 92.6 m MSL, the cited values; the pylon feet are buried to the
water.

Frame: manual rectangle 251 x 12 m (the 239 m deck plus the two 6 m pylon
half-bases), heading 180 deg.  +X is south, +Y east; the north pylon is at
x=-119.5, the south at +119.5, the nacelle at x=0.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_pont_transbordeur.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (251.0, 9.0)
DECK_Z = 46.0
PYLON_H = 86.6
SHAFT_H = 84.4
SPAN = 239.0
PYLON_X = SPAN / 2
BASE = -6.0
NACELLE_Z = 37.0


def leg_point(x, y, z):
    return (x, y, z)


def lattice_pylon(m, cx, lod):
    """Four tapered legs, ring beams and X-bracing to 86.6 m."""
    levels = 8 if lod == 0 else (5 if lod == 1 else 3)
    zs = [i * SHAFT_H / levels for i in range(levels + 1)]
    def half(z):
        return 6.0 - (6.0 - 2.6) * (z / SHAFT_H)
    nodes = []
    for z in zs:
        h = half(z)
        nodes.append([(cx + sx * h, sy * h, z) for sx, sy in
                      ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    for k in range(levels):
        w0 = 1.35 - (1.35 - .75) * (k / levels)
        w1 = 1.35 - (1.35 - .75) * ((k + 1) / levels)
        for i in range(4):
            a, b = nodes[k][i], nodes[k + 1][i]
            m.beam(a, b, w0, steel, end_width=w1, sides=4)
        # ring beams at the lower joint
        for i in range(4):
            m.beam(nodes[k][i], nodes[k][(i + 1) % 4], .55, steel, sides=4)
        if lod < 2:
            for i in range(4):
                a = nodes[k][i]
                b = nodes[k + 1][(i + 1) % 4]
                m.beam(a, b, .34, steel, sides=4)
                a = nodes[k][(i + 1) % 4]
                b = nodes[k + 1][i]
                m.beam(a, b, .34, steel, sides=4)
    # top ring, then the shallow arched cable saddle between the leg tops
    top = nodes[-1]
    for i in range(4):
        m.beam(top[i], top[(i + 1) % 4], .55, steel, sides=4)
    h = 2.6
    segs = 6 if lod == 0 else 4
    for y in (-h, h):
        arc = []
        for i in range(segs + 1):
            t = -1.0 + 2.0 * i / segs
            arc.append((cx + t * h, y, SHAFT_H + 2.2 * (1 - t * t)))
        for a, b in zip(arc, arc[1:]):
            m.beam(a, b, .36, steel, sides=4)
    m.beam((cx, -h, PYLON_H), (cx, h, PYLON_H), .40, steel, sides=4)
    m.block(cx, 0.0, PYLON_H - .35, 1.4, 5.8, .35, steel)
    # backstays to the four corners of the end of the manual footprint
    anchor_x = cx + math.copysign(SIZE[0] / 2, cx)
    for sy in (-4.6, 4.6):
        for sx in (-1, 1):
            m.beam((cx + sx * 2.2, sy * .55, SHAFT_H - 1.0),
                   (anchor_x, sy, 0.0), .30, steel, sides=4)
    return nodes


def deck_truss(m, lod):
    """Two arched Warren trusses, the walkway and the railings."""
    bays = 24 if lod == 0 else (12 if lod == 1 else 6)
    xs = [-SPAN / 2 + SPAN * i / bays for i in range(bays + 1)]

    def top_z(x):
        t = x / (SPAN / 2)
        return DECK_Z + 6.2 * (1 - t * t)

    for y in (-4.2, 4.2):
        for i in range(bays):
            x0, x1 = xs[i], xs[i + 1]
            m.beam((x0, y, DECK_Z), (x1, y, DECK_Z), .55, steel, sides=4)
            m.beam((x0, y, top_z(x0)), (x1, y, top_z(x1)), .50, steel, sides=4)
            m.beam((x0, y, top_z(x0)), (x0, y, DECK_Z), .30, steel, sides=4)
            m.beam((x0, y, DECK_Z), (x1, y, top_z(x1)), .24, steel, sides=4)
            m.beam((x1, y, DECK_Z), (x0, y, top_z(x0)), .24, steel, sides=4)
    # deck slab and railings
    m.block(0, 0, DECK_Z - .55, SPAN, 9.2, .55, deck)
    for y in (-4.55, 4.55):
        m.beam((-SPAN / 2, y, DECK_Z + .55), (SPAN / 2, y, DECK_Z + .55),
               .18, steel, sides=4)
        if lod == 0:
            for i in range(0, 25, 2):
                x = -SPAN / 2 + SPAN * i / 24
                m.beam((x, y, DECK_Z), (x, y, DECK_Z + 1.15), .10, steel,
                       sides=4)


def nacelle(m, lod):
    """The 120 m2 passenger gondola hanging 8-9 m under mid-span."""
    z = NACELLE_Z
    m.block(0, 0, z, 12.0, 9.0, 3.2, deck)
    m.block(0, 0, z + 3.2, 11.2, 8.2, .6, steel)
    # dark window band on the four sides
    m.block(0, 0, z + 1.1, 12.08, 9.08, 1.1, void)
    # suspension cables from the deck corners to the gondola roof
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.beam((sx * 5.0, sy * 3.8, DECK_Z - .6),
                   (sx * 4.6, sy * 3.4, z + 3.8), .16, steel, sides=4)
    if lod == 0:
        m.block(0, 0, z - 1.0, 12.4, 9.4, .8, steel)


def build(m, lod):
    global steel, deck, void
    steel = material("Weathered bridge steel", (.095, .10, .10), .58, .55)
    deck = material("Deck and nacelle steel", (.13, .135, .13), .62, .40)
    void = material("Dark opening", (.035, .035, .035), .92)
    stone = material("Quay masonry", (.22, .21, .18), .95)

    # quay abutments under each pylon
    for cx in (-PYLON_X, PYLON_X):
        m.block(cx, 0, BASE, 14.0, 12.0, -BASE + 2.0, stone)
        m.block(cx, 0, 2.0 - .4, 14.6, 12.6, .4, stone)

    lattice_pylon(m, -PYLON_X, lod)
    lattice_pylon(m, PYLON_X, lod)
    deck_truss(m, lod)
    nacelle(m, lod)

    # operator cabin on the north half of the deck
    m.block(-92.0, 2.6, DECK_Z + .1, 7.0, 4.0, 2.8, deck)
    m.block(-92.0, 2.6, DECK_Z + 2.9, 7.6, 4.6, .35, steel)
    if lod == 0:
        m.block(-92.0, 4.62, DECK_Z + 1.0, 5.4, .12, 1.2, void)


if __name__ == "__main__":
    export("pont-transbordeur", SIZE, build, grade=(-PYLON_X, 0.0))
