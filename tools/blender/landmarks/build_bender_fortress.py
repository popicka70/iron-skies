"""Bender (Tighina) Fortress — mid-1944 state (spec 0010 R30c, moldova-1944).

The 15th-century Moldavian earth-and-timber fort on the Dniester was taken by
Suleiman the Magnificent in 1538 and rebuilt in stone by 1541 to a design
traditionally attributed to Mimar Sinan. The citadel is a quadrangle of about
80 x 53 m (about 9,000 m2) with four corner towers (three round, one
octagonal) and four square mid-side towers, walls almost 3 m thick and towers
10-12 m high plus 2 m parapets. The lower fortress (1584) and the outer
bastioned enceinte (1617) add six corner bastions and four half-bastions over
a perimeter of about 1.8 km, with a wall and rampart about 14-15 m thick at
the base (EU-CBM/UNDP Bender fortress report; MoldSU; Tighina Fortress).

Mid-1944 state: the fortress was a military base; the 1944 aerial photograph
(public domain) shows the citadel and outer enceinte standing with the towers
open and roofless, the interior used for barracks, and no post-2008
restoration. The model keeps the weathered dark Dniester rubble-limestone
walls with worn horizontal courses, open tower tops with interior sills and
long barracks ranges, with no flags or insignia.

Anchor: relation/7612783 (the citadel, building=yes) so the collision hull
stays on the citadel instead of a 1 km box over the whole fortress; the
outer way/83052164 circuit is authored in the same frame and its interior
generic buildings are removed by the precinct in
game/assets/landmarks/precincts.tres. Citadel envelope 138.640 x 106.389 m,
long edge bearing 144.5809 deg; +X SSE, +Y NE. The outer circuit extends
about 640 m east and 610 m south of the citadel centre.

Reference photographs consulted (shape/state only, none embedded): PD 1944
aerials `BenderFortressAerial1944.jpg` and `Бендерская крепость 1944.jpg`,
plus CC BY 4.0 modern views and the EU-CBM/UNDP report. Model and precinct
are protected project assets (ADR-0015).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_bender_fortress.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (138.640, 106.389)
BASE = -4.0

OUTER = [
    (558.7, 87.1), (543.5, 60.7), (464.1, 65.3), (377.3, 70.4), (190.2, 59.7), (179.7, 92.0),
    (177.2, 102.3), (174.5, 113.8), (85.3, 128.9), (73.2, 211.7), (70.4, 259.2), (40.5, 253.5),
    (31.9, 242.9), (5.7, 239.9), (0.4, 234.4), (-112.5, 212.3), (-168.2, 201.4), (-273.9, 181.4),
    (-272.2, 169.6), (-378.0, 154.3), (-381.3, 127.9), (-401.3, 101.9), (-396.7, 90.3),
    (-387.7, 68.1), (-352.2, 79.3), (-302.5, 65.6), (-299.2, 45.1), (-279.5, 43.1), (-271.9, 42.3),
    (-159.9, 30.8), (-168.4, -131.3), (-180.6, -130.9), (-181.8, -147.7), (-189.8, -147.8),
    (-183.1, -246.6), (-195.8, -248.7), (-342.9, -273.3), (-389.9, -286.3), (-390.0, -289.3),
    (-363.2, -349.4), (-383.3, -358.6), (-385.5, -359.6), (-366.1, -429.6), (-340.8, -498.6),
    (-332.3, -499.3), (-279.7, -503.6), (-183.7, -511.4), (-117.3, -534.6), (-63.5, -554.5),
    (80.4, -564.8), (132.4, -583.0), (230.0, -611.9), (241.7, -606.9), (311.9, -461.5),
    (317.6, -456.1), (387.6, -390.0), (431.4, -290.0), (518.6, -184.9), (551.5, -64.2),
    (531.7, -58.0), (508.0, 27.5), (521.5, 33.5), (546.5, 45.0), (551.0, 55.0), (558.7, 87.1),
]

CITADEL = [
    (-66.7, 22.6), (-67.0, 20.2), (-66.4, 18.0), (-65.2, 16.0), (-63.3, 14.6), (-61.1, 13.8),
    (-58.8, 13.8), (-56.6, 14.5), (-35.6, -22.4), (-44.6, -27.3), (-38.3, -38.9), (-29.2, -33.9),
    (-10.5, -66.3), (-12.4, -67.0), (-15.1, -71.2), (-14.6, -76.1), (-11.3, -79.7), (-6.4, -80.5),
    (-2.0, -78.2), (0.1, -73.7), (-0.1, -71.2), (22.9, -53.3), (28.7, -61.1), (35.5, -56.1),
    (42.2, -51.1), (35.8, -42.6), (59.8, -24.1), (60.8, -25.9), (67.4, -26.3), (72.4, -21.8),
    (72.8, -15.4), (68.4, -10.5), (61.8, -10.1), (59.1, -13.1), (32.0, 25.6), (39.6, 30.8),
    (32.3, 41.5), (24.8, 36.3), (1.1, 69.9), (4.1, 71.9), (5.3, 78.2), (1.7, 83.7), (-4.8, 84.9),
    (-10.3, 81.2), (-11.6, 74.9), (-9.6, 71.9), (-27.6, 53.8), (-34.2, 60.2), (-43.3, 51.0),
    (-36.7, 44.5), (-55.7, 25.5), (-56.5, 26.3), (-57.5, 27.3), (-59.6, 27.6), (-62.0, 27.4),
    (-64.1, 26.4), (-65.7, 24.7), (-66.7, 22.6),
]

# Eight citadel towers: (x, y, shape, side or diameter, height).
# Corner towers: three round and one octagonal; mid-side towers are square.
TOWERS = [
    (-66.0, 20.0, "round", 13.0, 13.0),
    (-8.0, -74.0, "round", 13.0, 13.0),
    (68.0, -18.0, "oct", 12.0, 13.0),
    (0.0, 78.0, "round", 13.0, 13.0),
    (-39.0, -25.0, "square", 11.0, 12.0),
    (40.0, -50.0, "square", 12.0, 13.0),
    (35.0, 35.0, "square", 11.0, 12.0),
    (-33.0, 52.0, "square", 11.0, 12.0),
]

# Long interior barracks ranges seen in the 1944 aerial: (x, y, length, width, bearing, height).
BARRACKS = [
    (-250, 180, 90, 11, 335, 6.5),
    (-80, -250, 95, 11, 65, 6.5),
    (150, 100, 80, 10, 20, 6.0),
    (300, -100, 90, 10, 335, 6.5),
    (450, -250, 80, 10, 65, 6.0),
    (400, 50, 70, 10, 20, 6.0),
]


def _segments(ring):
    for i in range(len(ring) - 1):
        yield ring[i], ring[i + 1]


def _inward(p0, p1):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ln = math.hypot(dx, dy) or 1.0
    return (-dy / ln, dx / ln), ln


def _band(m, ring, thick, z0, z1, mat, *, batter=0.0):
    """One battered wall/rampart band along a CCW ring."""
    for p0, p1 in _segments(ring):
        (nx, ny), ln = _inward(p0, p1)
        if ln < 0.4:
            continue
        lo = [(p0[0], p0[1], z0), (p1[0], p1[1], z0),
              (p1[0] + nx * thick, p1[1] + ny * thick, z0),
              (p0[0] + nx * thick, p0[1] + ny * thick, z0)]
        hi = [(p0[0] + nx * batter, p0[1] + ny * batter, z1),
              (p1[0] + nx * batter, p1[1] + ny * batter, z1),
              (p1[0] + nx * thick, p1[1] + ny * thick, z1),
              (p0[0] + nx * thick, p0[1] + ny * thick, z1)]
        m.prism(lo, hi, mat)


def _parapet(m, ring, offset, z, width, height, mat, *, step=6.0, merlons=False):
    for p0, p1 in _segments(ring):
        (nx, ny), ln = _inward(p0, p1)
        if ln < 0.4:
            continue
        a = (p0[0] + nx * offset, p0[1] + ny * offset)
        b = (p1[0] + nx * offset, p1[1] + ny * offset)
        m.beam((a[0], a[1], z + height * 0.5), (b[0], b[1], z + height * 0.5),
               width, mat, depth=height)
        if merlons:
            n = max(1, int(ln / step))
            for i in range(n):
                t = (i + 0.5) / n
                x = a[0] + (b[0] - a[0]) * t
                y = a[1] + (b[1] - a[1]) * t
                m.block(x, y, z + height, 1.8, 1.1, 1.35, mat)


def _courses(m, ring, z0, z1, batter, levels, mat, *, out=0.12, width=0.30):
    """Worn horizontal rubble-limestone courses on a battered outer face."""
    for z in levels:
        t = (z - z0) / (z1 - z0)
        off = batter * t - out
        for p0, p1 in _segments(ring):
            (nx, ny), ln = _inward(p0, p1)
            if ln < 0.5:
                continue
            a = (p0[0] + nx * off, p0[1] + ny * off)
            b = (p1[0] + nx * off, p1[1] + ny * off)
            m.beam((a[0], a[1], z), (b[0], b[1], z), width, mat, depth=0.17)


def _buttresses(m, ring, z0, z1, batter, mat, *, every=2, width=0.9, out=0.55):
    """Shallow salient buttresses at alternate ring vertices."""
    for i in range(0, len(ring), every):
        p = ring[i]
        prev = ring[i - 1]
        nxt = ring[(i + 1) % len(ring)]
        ax, ay = p[0] - prev[0], p[1] - prev[1]
        bx, by = nxt[0] - p[0], nxt[1] - p[1]
        la, lb = math.hypot(ax, ay) or 1.0, math.hypot(bx, by) or 1.0
        nx = -((ay / la) + (by / lb)) * 0.5
        ny = ((ax / la) + (bx / lb)) * 0.5
        ln = math.hypot(nx, ny) or 1.0
        nx, ny = nx / ln, ny / ln
        # the vertex normal from the two inward edge normals points outward
        _oblique(m, p[0], p[1], nx, ny, z0, z1, batter, width, out, mat)


def _oblique(m, x, y, nx, ny, z0, z1, batter, width, out, mat):
    tx, ty = -ny, nx
    lo = [(x + tx * width / 2, y + ty * width / 2, z0),
          (x - tx * width / 2, y - ty * width / 2, z0),
          (x - tx * width / 2 - nx * out, y - ty * width / 2 - ny * out, z0),
          (x + tx * width / 2 - nx * out, y + ty * width / 2 - ny * out, z0)]
    hi = [(px + nx * batter, py + ny * batter, z1) for px, py, _ in lo]
    m.prism(lo, hi, mat)


def _embrasures(m, ring, z, spacing, mat, frame, *, width=1.1, height=1.5):
    for p0, p1 in _segments(ring):
        (nx, ny), ln = _inward(p0, p1)
        if ln < 6.0:
            continue
        n = max(1, int(ln / spacing))
        for i in range(n):
            t = (i + 0.5) / n
            x = p0[0] + (p1[0] - p0[0]) * t
            y = p0[1] + (p1[1] - p0[1]) * t
            m.block(x + nx * 0.28, y + ny * 0.28, z, width, 0.55, height, mat)
            m.block(x + nx * 0.18, y + ny * 0.18, z - 0.2,
                    width + 0.55, 0.42, 0.28, frame)


def _round_tower(m, x, y, r, z0, z1, mat, stone_dark, lod):
    segs = 12 if lod == 0 else (8 if lod == 1 else 6)
    _lathe(m, x, y, [(z0, r), (z1 - 1.2, r), (z1 - 1.2, r + 0.5), (z1, r + 0.5)],
           segs, mat)
    # open top rim and an interior masonry sill
    _lathe(m, x, y, [(z1, r + 0.5), (z1 + 2.0, r + 0.5), (z1 + 2.0, r - 0.6)],
           segs, stone_dark, cap=False)
    if lod <= 1:
        _lathe(m, x, y, [(z1 - 0.75, r - 0.55), (z1 - 0.35, r - 0.55)],
               segs, stone_dark)
        if lod == 0:
            for z in (z0 + 2.2, z0 + 5.2, z0 + 8.2):
                if z0 + 1.0 < z < z1 - 2.0:
                    _lathe(m, x, y, [(z, r + 0.07), (z + 0.17, r + 0.07)],
                           segs, stone_dark)


def _square_tower(m, x, y, side, z0, z1, mat, stone_dark, lod):
    h = side / 2
    m.block(x, y, z0, side, side, z1 - z0, mat)
    # hollow parapet: four wall strips, open centre
    for dx, dy, w, d in ((0, h, side + 0.8, 0.7), (0, -h, side + 0.8, 0.7),
                         (h, 0, 0.7, side + 0.8), (-h, 0, 0.7, side + 0.8)):
        m.block(x + dx, y + dy, z1, w, d, 2.0, stone_dark)
    if lod <= 1:
        # interior masonry sill so the open top does not read through
        m.block(x, y, z1 - 0.8, side - 1.0, side - 1.0, 0.42, stone_dark)
        for z in (z0 + 2.4, z0 + 5.6, z0 + 8.8):
            if z0 + 1.0 < z < z1 - 1.5:
                m.block(x, y, z, side + 0.24, side + 0.24, 0.18, stone_dark)


def _oct_tower(m, x, y, r, z0, z1, mat, stone_dark, lod):
    _lathe(m, x, y, [(z0, r * 0.92), (z1, r * 0.92)], 8, mat, phase=math.pi / 8)
    _lathe(m, x, y, [(z1, r), (z1 + 2.0, r), (z1 + 2.0, r - 1.0)], 8,
           stone_dark, phase=math.pi / 8, cap=False)
    if lod <= 1:
        _lathe(m, x, y, [(z1 - 0.75, r - 1.05), (z1 - 0.35, r - 1.05)],
               8, stone_dark, phase=math.pi / 8)


def _lathe(m, cx, cy, levels, segs, mat, *, smooth=False, phase=0.0, cap=True):
    rings = [[(cx + r * math.cos(phase + math.tau * i / segs),
               cy + r * math.sin(phase + math.tau * i / segs), z)
              for i in range(segs)] for z, r in levels]
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
    if cap:
        faces.append(tuple(reversed(range(segs))))
        top = (len(rings) - 1) * segs
        faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=smooth)


def _barracks(m, x, y, length, width, bearing, height, wall, roof, lod):
    a = math.radians(bearing)
    sa, ca = math.sin(a), math.cos(a)
    pts = [(-length / 2, -width / 2), (length / 2, -width / 2),
           (length / 2, width / 2), (-length / 2, width / 2)]
    lo = [(x + u * sa + v * ca, y + u * ca - v * sa, BASE) for u, v in pts]
    hi = [(px, py, height) for px, py, _ in lo]
    m.prism(lo, hi, wall)
    top = [(x + (u * sa + v * ca) * 0.92, y + (u * ca - v * sa) * 0.92, height + 1.6)
           for u, v in pts]
    m.add([(px, py, height) for px, py, _ in lo] + top,
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], roof)


def _gate_arch(m, x0, x1, y, z0, w, h, void, trim):
    """A recessed round-headed gate on the -Y face of the gatehouse."""
    r = w / 2
    cx = 0.5 * (x0 + x1)
    m.block(cx, y - 0.10, z0 + h - r, w, 0.30, r, void)
    m.block(cx, y - 0.10, z0, w, 0.30, h - r, void)
    # dark half-disc under the arch
    centre = (cx, y - 0.09, z0 + h - r)
    arc = [(cx + r * math.cos(math.pi * i / 10.0), y - 0.09,
            z0 + h - r + r * math.sin(math.pi * i / 10.0)) for i in range(11)]
    m.add([centre, *arc],
          [(0, i + 1, i + 2) for i in range(10)], void)
    for i in range(9):
        a = math.pi * (i + 0.5) / 9.0
        px = cx + (r + 0.16) * math.cos(a)
        pz = z0 + h - r + (r + 0.16) * math.sin(a)
        m.block(px, y - 0.22, pz - 0.16, 0.34, 0.34, 0.32, trim)


def build(m, lod):
    stone = material("Weathered Dniester limestone", (0.170, 0.157, 0.132), 0.95)
    stone2 = material("Worn limestone course", (0.128, 0.118, 0.096), 0.96)
    stone_dark = material("Damp limestone", (0.088, 0.081, 0.066), 0.96)
    earth = material("Rampart turf", (0.105, 0.095, 0.062), 0.98)
    earth2 = material("Worn turf scarp", (0.072, 0.065, 0.043), 0.98)
    roof = material("Dark tile roof", (0.13, 0.105, 0.080), 0.94)
    timber = material("Timber gate", (0.14, 0.09, 0.05), 0.85)
    void = material("Open tower void", (0.022, 0.020, 0.018), 0.97)

    # ---- 1. Outer bastioned enceinte: stone revetment + turf rampart -----
    _band(m, OUTER, 15.0, BASE, 4.6, stone, batter=1.4)
    _band(m, OUTER, 15.0, 4.6, 8.2, earth, batter=3.0)
    # worn horizontal courses and alternate tone bands
    if lod == 0:
        _courses(m, OUTER, BASE, 4.6, 1.4, (0.2, 1.5, 2.8, 4.0), stone2,
                 out=0.14, width=0.34)
        _courses(m, OUTER, 4.6, 8.2, 3.0, (5.4, 6.6, 7.7), earth2,
                 out=0.12, width=0.26)
    if lod == 0:
        _buttresses(m, OUTER, BASE, 5.2, 1.4, stone2, every=2, width=1.0, out=0.6)
    _parapet(m, OUTER, 3.0, 8.2, 1.0, 1.4, earth,
             step=8.0 if lod == 0 else 14.0, merlons=lod == 0)
    # stone cordon where the scarp meets the turf, and a top coping
    if lod == 0:
        _courses(m, OUTER, BASE, 4.6, 1.4, (4.48,), stone_dark, out=0.16,
                 width=0.42)
    if lod == 0:
        # recessed stone embrasures in the long batteries
        _embrasures(m, OUTER, 4.15, 26.0, void, stone2, width=1.15, height=1.6)

    # ---- 2. Citadel walls and eight roofless towers ----------------------
    _band(m, CITADEL, 4.2, BASE, 10.6, stone, batter=0.35)
    if lod == 0:
        _courses(m, CITADEL, BASE, 10.6, 0.35, (0.6, 2.6, 4.6, 6.6, 8.6),
                 stone2, out=0.12, width=0.30)
        _courses(m, CITADEL, BASE, 10.6, 0.35, (9.9,), stone_dark, out=0.14,
                 width=0.40)
    _parapet(m, CITADEL, 0.4, 10.6, 0.90, 1.45, stone_dark,
             step=3.4 if lod == 0 else 7.0, merlons=lod == 0)
    # machicolation course under the crenellations
    if lod == 0:
        _courses(m, CITADEL, BASE, 10.6, 0.35, (10.15,), stone2, out=0.30,
                 width=0.55)
        _embrasures(m, CITADEL, 6.4, 9.0, void, stone2, width=0.72, height=1.35)
    for x, y, shape, side, height in TOWERS:
        if shape == "round":
            _round_tower(m, x, y, side / 2, BASE, height, stone, stone_dark, lod)
        elif shape == "oct":
            _oct_tower(m, x, y, side / 2, BASE, height, stone, stone_dark, lod)
        else:
            _square_tower(m, x, y, side, BASE, height, stone, stone_dark, lod)
    # citadel gate: a projecting gatehouse with a recessed round-headed arch
    _box(m, 35.2, 44.8, -55.8, -44.2, BASE, 12.4, stone)
    if lod == 0:
        _courses(m, [(35.2, -55.8), (44.8, -55.8), (44.8, -44.2),
                     (35.2, -44.2), (35.2, -55.8)], BASE, 12.4, 0.0,
                 (2.0, 4.0, 6.0, 8.0, 10.0), stone2, out=0.10, width=0.26)
        _gate_arch(m, 36.6, 43.4, -55.8, 0.0, 3.4, 6.8, void, stone2)
        _box(m, 34.9, 45.1, -56.1, -55.4, 11.9, 12.7, stone_dark)
        # timber gate leaf set back in the passage
        _box(m, 38.1, 41.9, -53.9, -53.7, 0.0, 5.8, timber)
    if lod == 0:
        for bx in (35.6, 40.0, 44.4):
            m.block(bx, -55.8, 12.4, 1.5, 1.4, 1.5, stone_dark)

    # ---- 3. Barracks ranges inside the outer enceinte --------------------
    for x, y, length, width, bearing, height in BARRACKS:
        _barracks(m, x, y, length, width, bearing, height, stone_dark, roof, lod)
        if lod == 0:
            # stone plinth and door/window voids on the long ranges
            for u in (-0.32, 0.0, 0.32):
                a = math.radians(bearing)
                sa, ca = math.sin(a), math.cos(a)
                px = x + u * length * sa
                py = y + u * length * ca
                m.block(px, py, height - 2.4, 1.1, 0.34, 1.7, void)



def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


if __name__ == "__main__":
    export("bender-fortress", SIZE, build, grade=(0.0, 0.0))
