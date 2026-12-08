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

Round 11 (model-only polish, wave 21A): the 239 m transporter boom is a real
three-dimensional box girder — twin Warren lattice planes with top and bottom
chords, vertical bays, transverse portal bracing and overhead trolley rails —
the nacelle is an open-sided suspended ferry platform with fenced railings, an
operator cab and vertical hanger cables, and each pylon sits on a coursed
masonry anchorage pier with the backstays landing inside the manual envelope.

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
TRUSS_Y = 4.1


def lattice_pylon(m, cx, lod):
    """Four tapered legs on a masonry pier, ring beams, X-bracing to 86.6 m."""
    levels = 9 if lod == 0 else (6 if lod == 1 else 3)

    def half(z):
        return 6.0 - (6.0 - 2.6) * (z / SHAFT_H)

    zs = [i * SHAFT_H / levels for i in range(levels + 1)]
    nodes = []
    for z in zs:
        h = half(z)
        nodes.append([(cx + sx * h, sy * h, z) for sx, sy in
                      ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    for k in range(levels):
        w0 = 1.45 - (1.45 - .80) * (k / levels)
        w1 = 1.45 - (1.45 - .80) * ((k + 1) / levels)
        for i in range(4):
            a, b = nodes[k][i], nodes[k + 1][i]
            m.beam(a, b, w0, steel, end_width=w1, sides=4)
        # ring beams at the lower and upper joints
        for i in range(4):
            m.beam(nodes[k][i], nodes[k][(i + 1) % 4], .55, steel, sides=4)
        if lod == 0:
            for i in range(4):
                m.beam(nodes[k + 1][i], nodes[k + 1][(i + 1) % 4],
                       .38, steel, sides=4)
        # face X-bracing (lattice)
        for i in range(4):
            a = nodes[k][i]
            b = nodes[k + 1][(i + 1) % 4]
            m.beam(a, b, .36, steel, sides=4)
            a = nodes[k][(i + 1) % 4]
            b = nodes[k + 1][i]
            m.beam(a, b, .36, steel, sides=4)
        # transverse diagonal between opposite faces at mid level (3D truss)
        if lod == 0 and k % 2 == 0:
            m.beam(nodes[k][0], nodes[k + 1][2], .22, steel, sides=4)
            m.beam(nodes[k][2], nodes[k + 1][0], .22, steel, sides=4)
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
    # backstays: two pairs land on the masonry pier inside the manual envelope
    anchor_x = math.copysign(SIZE[0] / 2 - 0.8, cx)
    for sy in (-3.4, 3.4):
        for sx in (-1, 1):
            m.beam((cx + sx * 2.2, sy * .55, SHAFT_H - 1.0),
                   (anchor_x, sy, 1.9), .30, steel, sides=4)
    return nodes


def masonry_pier(m, cx, lod):
    """Coursed anchorage pier tying the pylon feet to the quay."""
    m.block(cx, 0, BASE, 11.0, 9.0, -BASE + 1.4, stone)
    m.block(cx, 0, 1.4, 11.8, 9.0, .55, stone_light)
    m.block(cx, 0, 1.95, 10.8, 8.6, .45, stone)
    m.block(cx, 0, 2.4, 9.6, 7.8, .35, stone_light)
    if lod < 2:
        for i in range(4):
            z = BASE + 1.3 + i * 1.75
            m.block(cx, 0, z, 11.14, 9.14, .18, stone_dark)
    if lod == 0:
        # corner quoins read as cut masonry at close range
        for sx in (-1, 1):
            for sy in (-1, 1):
                for i in range(3):
                    m.block(cx + sx * 5.28, sy * 4.30, BASE + 1.7 + i * 1.9,
                            .5, .5, 1.1, stone_light)


def deck_truss(m, lod):
    """239 m box girder: twin Warren lattice planes, chords and trolley rails."""
    bays = 26 if lod == 0 else (13 if lod == 1 else 6)
    xs = [-SPAN / 2 + SPAN * i / bays for i in range(bays + 1)]

    def top_z(x):
        t = x / (SPAN / 2)
        return DECK_Z + 6.0 + 1.8 * (1 - t * t)

    for y in (-TRUSS_Y, TRUSS_Y):
        for i in range(bays):
            x0, x1 = xs[i], xs[i + 1]
            # bottom and top chords
            m.beam((x0, y, DECK_Z), (x1, y, DECK_Z), .70, steel, sides=4)
            m.beam((x0, y, top_z(x0)), (x1, y, top_z(x1)), .62, steel,
                   sides=4)
            # vertical posts at both ends of every bay
            m.beam((x0, y, DECK_Z), (x0, y, top_z(x0)), .42, steel, sides=4)
            # Warren diagonals (two in each bay at LOD0, one at LOD1/2)
            m.beam((x0, y, DECK_Z), (x1, y, top_z(x1)), .34, steel, sides=4)
            m.beam((x1, y, DECK_Z), (x0, y, top_z(x0)), .34, steel, sides=4)
        m.beam((xs[-1], y, DECK_Z), (xs[-1], y, top_z(xs[-1])), .42, steel,
               sides=4)
    # transverse portal bracing and the top/bottom cross struts
    for i, x in enumerate(xs):
        m.beam((x, -TRUSS_Y, DECK_Z), (x, TRUSS_Y, DECK_Z), .55, steel,
               sides=4)
        m.beam((x, -TRUSS_Y, top_z(x)), (x, TRUSS_Y, top_z(x)), .45, steel,
               sides=4)
        if lod == 0 and i % 3 == 0:
            m.beam((x, -TRUSS_Y, top_z(x)), (x, TRUSS_Y, DECK_Z), .20, steel,
                   sides=4)
            m.beam((x, TRUSS_Y, top_z(x)), (x, -TRUSS_Y, DECK_Z), .20, steel,
                   sides=4)
    # overhead trolley rails slung under the bottom chord
    for y in (-1.0, 1.0):
        m.beam((-SPAN / 2, y, DECK_Z - .52), (SPAN / 2, y, DECK_Z - .52),
               .18, track, sides=4)
    for i in range(0, bays + 1, 2):
        x = xs[i]
        m.beam((x, -1.0, DECK_Z - .50), (x, 1.0, DECK_Z - .50), .20, track,
               sides=4)
    # walkway pavement and its railings
    m.block(0, 0, DECK_Z + .38, SPAN, 7.4, .30, deck)
    for y in (-3.85, 3.85):
        m.beam((-SPAN / 2, y, DECK_Z + 1.65), (SPAN / 2, y, DECK_Z + 1.65),
               .16, steel, sides=4)
        if lod < 2:
            step = 4 if lod == 0 else 8
            for i in range(0, bays + 1, step):
                x = xs[i]
                m.beam((x, y, DECK_Z + .68), (x, y, DECK_Z + 1.65), .12,
                       steel, sides=4)


def nacelle(m, lod):
    """Open-sided suspended ferry platform with railings and operator cab."""
    z = NACELLE_Z
    # platform slab and its under-frame
    m.block(0, 0, z, 11.6, 8.6, .38, deck)
    for sx in (-4.6, 0.0, 4.6):
        m.beam((sx, -3.9, z - .22), (sx, 3.9, z - .22), .26, steel, sides=4)
    for sy in (-3.9, 3.9):
        m.beam((-5.4, sy, z - .22), (5.4, sy, z - .22), .26, steel, sides=4)
    # fenced deck railings: posts, top rail and mid rail
    if lod < 2:
        n_side = 6 if lod == 0 else 3
        for sy in (-4.2, 4.2):
            for i in range(n_side + 1):
                x = -5.8 + 11.6 * i / n_side
                m.beam((x, sy, z + .38), (x, sy, z + 1.48), .11, steel,
                       sides=4)
            m.beam((-5.8, sy, z + 1.48), (5.8, sy, z + 1.48), .14, steel,
                   sides=4)
            m.beam((-5.8, sy, z + .95), (5.8, sy, z + .95), .10, steel,
                   sides=4)
        for sx in (-5.8, 5.8):
            for i in range(4):
                y = -4.2 + 8.4 * i / 3
                m.beam((sx, y, z + .38), (sx, y, z + 1.48), .11, steel,
                       sides=4)
            m.beam((sx, -4.2, z + 1.48), (sx, 4.2, z + 1.48), .14, steel,
                   sides=4)
            m.beam((sx, -4.2, z + .95), (sx, 4.2, z + .95), .10, steel,
                   sides=4)
    # operator cab at the south end: four posts, roof, console and glazing band
    cab_x = 3.7
    if lod == 0:
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.beam((cab_x + sx * 1.35, sy * 1.25, z + .38),
                       (cab_x + sx * 1.35, sy * 1.25, z + 2.55), .13,
                       steel, sides=4)
        m.block(cab_x, 0, z + 2.55, 3.1, 2.9, .22, steel)
        m.block(cab_x, 0, z + .38, 2.35, 2.0, .95, deck)  # console/benches
        m.block(cab_x, 1.26, z + 1.35, 2.4, .06, .75, void)
        m.block(cab_x, -1.26, z + 1.35, 2.4, .06, .75, void)
        m.block(cab_x + 1.52, 0, z + 1.35, .06, 2.1, .75, void)
        # small benches along the north edge
        for sx in (-2.7, -0.6, 1.5):
            m.block(sx, -3.4, z + .38, 1.5, .55, .42, deck)
    else:
        m.block(cab_x, 0, z + .38, 2.9, 2.5, 2.2, steel)
    # trolley carriage riding the rails above the platform
    m.block(0, 0, DECK_Z - .95, 3.4, 2.6, .75, steel)
    for sy in (-1.0, 1.0):
        m.block(0, sy, DECK_Z - .55, 3.0, .34, .34, track)
    if lod == 0:
        m.block(1.1, 0, DECK_Z - .90, .9, 1.4, .55, steel_dark)
    # vertical hanger cables from the carriage to the platform corners
    for sx in (-4.5, 4.5):
        for sy in (-3.5, 3.5):
            m.beam((sx * .45, sy * .38, DECK_Z - 1.0),
                   (sx, sy, z + .38), .15, steel, sides=4)
    for sx in (-1, 1):
        m.beam((sx * .5, 0.0, DECK_Z - 1.0), (sx * 4.5, 0.0, z + .38),
               .13, steel, sides=4)


def build(m, lod):
    global steel, steel_dark, deck, void, track, stone, stone_light, stone_dark
    steel = material("Weathered bridge steel", (.085, .090, .090), .58, .55)
    steel_dark = material("Dark ironwork", (.045, .048, .048), .62, .45)
    deck = material("Deck and nacelle steel", (.13, .135, .13), .62, .40)
    void = material("Dark opening", (.035, .035, .035), .92)
    track = material("Trolley rail steel", (.16, .165, .16), .40, .80)
    stone = material("Quay masonry", (.30, .27, .22), .95)
    stone_light = material("Masonry coping", (.37, .33, .27), .93)
    stone_dark = material("Masonry course joint", (.22, .20, .17), .96)

    for cx in (-PYLON_X, PYLON_X):
        masonry_pier(m, cx, lod)

    lattice_pylon(m, -PYLON_X, lod)
    lattice_pylon(m, PYLON_X, lod)
    deck_truss(m, lod)
    nacelle(m, lod)

    # deck-level operator cabin and the matching south-end winch house keep
    # the plan symmetric about mid-span (the 1944 machinery sat at both ends)
    for cx, sy in ((-92.0, 2.6), (92.0, -2.6)):
        m.block(cx, sy, DECK_Z + .68, 7.0, 4.0, 2.8, deck)
        m.block(cx, sy, DECK_Z + 3.48, 7.6, 4.6, .35, steel)
        if lod == 0:
            m.block(cx, sy + math.copysign(2.02, sy), DECK_Z + 1.58,
                    5.4, .12, 1.2, void)


if __name__ == "__main__":
    export("pont-transbordeur", SIZE, build, grade=(-PYLON_X, 0.0))
