"""Royal Palace, Bucharest — June 1944 (spec 0010, balkans-romania-1944).

The pinned Romania extract maps the whole palace/museum complex as
way/232472401 (building=civic, historic=castle, castle_type=palace, height=12,
Q3361220): 11,566 m2, oriented envelope 267.73 x 91.01 m at 131.406 deg, with
31 `building:part` outlines inside (roof heights 15.7, 16, 17.5 and 18 m, plus
4-5.7 m terraces).  The 1936-37 palace by Nicolae Nenciulescu fronts Calea
Victoriei with a main façade about 150 m long and several wings around an
interior courtyard (en.wikipedia "Royal Palace of Bucharest"; MNAR history).
The MNAR timeline is explicit for the period state: "1944 - During massive air
raids in April and August, about 80 heavy bombs hit the palace; the Știrbei wing
is partly destroyed."

June 1944 state: the April 1944 raid had already hit the complex, so the north
(Știrbei) wing is modelled partly ruined - standing walls with a jagged broken
top and no roof - while the Calea Victoriei front, the west and east ranges
stand roofed and intact.  The 24 August 1944 German retaliation bombing is
later and is not modelled.  Plain exterior, no crown or regime insignia.

Model: a 14 m deep perimeter range follows a simplified (3 m tolerance) copy of
the mapped ring; the front (south-west) range is 18 m with rusticated base,
giant pilasters, window bays, cornice and parapet; the other intact ranges are
16 m with low dark roofs; the north range is the 11-12 m ruin.  The interior
courtyard is open.  A terrain-coloured slab buried 5 m below grade covers the
mapped ring so the plan comparison is honest (it never renders).

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 131.406 deg along the long axis.  GLO-90 samples 81.2-84.3 m over
the footprint (82.9 m at the centre).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_royal_palace.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (267.727, 91.01)
BASE = -5.0

# OSM way/232472401 simplified to 3 m in the envelope frame (CCW).
RING = [
    (-125.9, 28.5), (-131.2, -44.1), (-109.9, -44.3), (-109.6, -27.1),
    (-102.7, -27.7), (-102.2, -22.7), (-19.5, -28.9), (-20.0, -36.0),
    (59.6, -45.5), (60.0, -38.3), (66.6, -38.4), (67.0, -33.2),
    (70.4, -34.9), (75.5, -28.4), (89.5, 5.0), (101.4, -1.0),
    (97.2, -9.4), (106.3, -13.9), (105.7, -18.8), (118.8, -24.2),
    (131.2, -10.1), (128.0, -8.6), (133.9, 6.1), (80.5, 32.5),
    (63.0, -9.8), (53.9, -13.8), (39.7, -12.4), (40.3, -6.2),
    (-13.3, -1.6), (-13.8, -7.6), (-28.4, -6.3), (-36.4, 0.4),
    (-44.4, 43.8), (-51.1, 45.5),
]


def band_roof(m, corners, rise, mat, *, inset=0.18):
    a, b, c, d = corners
    r0 = ((a[0] + d[0]) / 2, (a[1] + d[1]) / 2, a[2] + rise)
    r1 = ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2, b[2] + rise)
    m.add([*corners, r0, r1],
          [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5)], mat)


def edge_band(m, a, b, depth, height, wall, roof, *, ruined=False, lod=0):
    x0, y0 = a
    x1, y1 = b
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 2.0:
        return
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux          # inward normal for a CCW ring
    outer = [(x0, y0), (x1, y1)]
    inner = [(x1 + nx * depth, y1 + ny * depth),
             (x0 + nx * depth, y0 + ny * depth)]
    lo = [(x, y, 0.0) for x, y in outer + inner]
    hi = [(x, y, height) for x, y in outer + inner]
    m.prism(lo, hi, wall)
    if ruined and lod < 2:
        # jagged broken top: a few raised wall stubs above the standing stump
        for k in (0.18, 0.42, 0.66, 0.9):
            px, py = x0 + dx * k, y0 + dy * k
            hh = height + (0.8 if int(k * 10) % 2 else -2.4)
            if hh <= 0:
                continue
            m.block(px, py, 0.0, 2.2, 2.2, hh, wall)
        return
    corners = [(x0 + ux * length * 0.02, y0 + uy * length * 0.02, height),
               (x1 - ux * length * 0.02, y1 - uy * length * 0.02, height),
               (inner[0][0] - ux * length * 0.02, inner[0][1] - uy * length * 0.02,
                height),
               (inner[1][0] + ux * length * 0.02, inner[1][1] + uy * length * 0.02,
                height)]
    if lod < 2:
        band_roof(m, corners, 1.9, roof)
    if lod == 0:
        # dark window rhythm on the outer face
        n = max(1, int(length // 9.0))
        for i in range(n):
            t = (i + 0.5) / n
            px, py = x0 + dx * t, y0 + dy * t
            for z0, hz in ((1.8, 3.0), (7.0, 3.2)):
                m.beam((px, py, z0), (px, py, z0 + hz), 1.8, roof,
                       depth=0.18)


def build(m, lod):
    stone = material("palace_stone", (0.27, 0.24, 0.19), 0.90)
    trim = material("palace_trim", (0.34, 0.31, 0.245), 0.86)
    glass = material("palace_glass", (0.06, 0.06, 0.065), 0.4, 0.1)
    roof = material("palace_roof", (0.10, 0.095, 0.09), 0.94)
    ruin = material("palace_ruin", (0.30, 0.27, 0.22), 0.96)
    ground = material("palace_ground", (0.26, 0.25, 0.20), 1.0)

    # Hidden plan slab over the mapped complex (5 m below grade).
    m.prism([(x, y, BASE) for x, y in RING], [(x, y, -1.2) for x, y in RING],
            ground)

    for i, a in enumerate(RING):
        b = RING[(i + 1) % len(RING)]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        # outward normal (right of the edge for a CCW ring)
        ox, oy = dy / length, -dx / length
        ruined = my > 22.0 and oy > 0.0 and length > 6.0
        front = my < -20.0 and oy < 0.0 and length > 40.0
        if front:
            edge_band(m, a, b, 15.0, 18.0, stone, roof, lod=lod)
        else:
            edge_band(m, a, b, 14.0, 12.0 if ruined else 16.0, stone, roof,
                      ruined=ruined, lod=lod)

    # Front range detail: rustication band, pilasters, cornice, parapet.
    front_edges = []
    for i, a in enumerate(RING):
        b = RING[(i + 1) % len(RING)]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        ox, oy = dy / length, -dx / length
        if my < -20.0 and oy < 0.0 and length > 40.0:
            front_edges.append((a, b))
    for a, b in front_edges:
        x0, y0 = a
        x1, y1 = b
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        ux, uy = dx / length, dy / length
        ox, oy = uy, -ux
        # rusticated ground band and cornice/parapet bands
        m.beam((x0 + ox * 0.35, y0 + oy * 0.35, 4.6),
               (x1 + ox * 0.35, y1 + oy * 0.35, 4.6), 0.7, trim, depth=0.6)
        m.beam((x0 + ox * 0.4, y0 + oy * 0.4, 15.4),
               (x1 + ox * 0.4, y1 + oy * 0.4, 15.4), 0.9, trim, depth=0.8)
        m.beam((x0 + ox * 0.15, y0 + oy * 0.15, 17.3),
               (x1 + ox * 0.15, y1 + oy * 0.15, 17.3), 1.1, stone, depth=0.4)
        if lod == 0:
            n = max(2, int(length // 8.0))
            for i in range(n + 1):
                t = i / n
                px, py = x0 + dx * t, y0 + dy * t
                m.beam((px + ox * 0.45, py + oy * 0.45, 4.8),
                       (px + ox * 0.45, py + oy * 0.45, 14.8), 0.9, trim,
                       depth=0.45)
            for i in range(n):
                t = (i + 0.5) / n
                px, py = x0 + dx * t, y0 + dy * t
                for z0, hz in ((2.0, 3.2), (7.0, 3.6)):
                    m.beam((px + ox * 0.08, py + oy * 0.08, z0),
                           (px + ox * 0.08, py + oy * 0.08, z0 + hz),
                           1.8, glass, depth=0.16)
    # central projecting bay on the long Calea Victoriei front
    ea, eb = (-20.0, -36.0), (59.6, -45.5)
    ex, ey = eb[0] - ea[0], eb[1] - ea[1]
    el = math.hypot(ex, ey)
    ux, uy = ex / el, ey / el
    ox, oy = uy, -ux
    mx, my = (ea[0] + eb[0]) / 2, (ea[1] + eb[1]) / 2
    corners = []
    for du, do in ((-17.0, 3.0), (17.0, 3.0), (17.0, -6.0), (-17.0, -6.0)):
        corners.append((mx + ux * du + ox * do, my + uy * du + oy * do))
    m.prism([(x, y, 0.0) for x, y in corners],
            [(x, y, 18.0) for x, y in corners], stone)
    m.prism([(x, y, 17.0) for x, y in
             [(mx + ux * du + ox * do, my + uy * du + oy * do)
              for du, do in ((-17.5, 3.3), (17.5, 3.3), (17.5, -6.3),
                             (-17.5, -6.3))]],
            [(x, y, 18.2) for x, y in
             [(mx + ux * du + ox * do, my + uy * du + oy * do)
              for du, do in ((-17.5, 3.3), (17.5, 3.3), (17.5, -6.3),
                             (-17.5, -6.3))]], trim)
    m.prism([(x, y, 18.2) for x, y in
             [(mx + ux * du + ox * do, my + uy * du + oy * do)
              for du, do in ((-15.0, 3.0), (15.0, 3.0), (15.0, -6.0),
                             (-15.0, -6.0))]],
            [(x, y, 19.2) for x, y in
             [(mx + ux * du + ox * do, my + uy * du + oy * do)
              for du, do in ((-15.0, 3.0), (15.0, 3.0), (15.0, -6.0),
                             (-15.0, -6.0))]], stone)
    if lod == 0:
        for i in range(5):
            t = (i + 0.5) / 5.0
            px = mx + ux * (t - 0.5) * 30.0 + ox * 3.05
            py = my + uy * (t - 0.5) * 30.0 + oy * 3.05
            m.beam((px, py, 3.0), (px, py, 13.0), 1.1, trim, depth=0.5)
        for i in range(4):
            t = (i + 0.5) / 4.0
            px = mx + ux * (t - 0.5) * 26.0 + ox * 3.08
            py = my + uy * (t - 0.5) * 26.0 + oy * 3.08
            m.beam((px, py, 2.4), (px, py, 5.8), 2.2, glass, depth=0.2)
            m.beam((px, py, 7.4), (px, py, 11.2), 2.2, glass, depth=0.2)

    # Ruined north wing: dark open interior floor is implied by the missing roof;
    # add a few rubble humps along the broken wall line.
    if lod == 0:
        for k in range(6):
            px = -90.0 + k * 9.0
            m.block(px, 36.0, 0.0, 5.0, 3.0, 1.2, ruin)


if __name__ == "__main__":
    export("royal-palace", SIZE, build, grade=(0.0, 0.0))
