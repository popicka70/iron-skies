"""Peleș Castle, Sinaia — June 1944 (spec 0010, balkans-romania-1944).

The pinned Romania extract maps the castle as way/1454368027 (building=yes,
historic=castle, castle_type=palace, Q917702): 2,780 m2, oriented envelope
113.11 x 60.75 m at 74.8241 deg, with 25 `building:part` outlines inside
(podium 8.2 m, terraces 4-5.5 m, ranges 16-20 m, tower base 21 m).  Johannes
Schultz, Carol Benesch and Karel Liman built the Neo-Renaissance castle
1873-1914 for King Carol I; the main central tower is 66 m high and the floor
plan is 3,200 m2 over 170 rooms (en.wikipedia "Peleș Castle"; the 66 m tower is
also in the R17 region row).  June 1944: standing and intact; the royal family's
departure in 1947, nationalisation and the 1975-90 closure are later and no
source records war damage to the building.

The castle sits on a terraced Carpathian slope: GLO-90 samples 904-955 m around
it (922.6 m at the OSM centre), a 45 m fall from the hill behind (-X) to the
valley in front (+X).  The model therefore carries a deep 25 m terrace/basement
mass so the east retaining wall reaches the valley ground while the west side
is cut into the hill, and the castle floor sits 8 m above the model's grade
datum.  This is the authoring compromise for a 90 m DEM that cannot cut a
terrace: from the valley the castle reads on its retaining terrace; the uphill
side is buried in the hill as the real building is.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 74.8241 deg (downhill, out of the main façade).  The ranges follow
the mapped building:part rectangles, the great tower rises over its 12.6 x 11.8
m base, and the long east terrace (the mapped strip at y -14..-10) runs to the
east balustrade.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_peles_castle.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (113.106, 60.75)
BASE = -12.0
FLOOR = 8.0

RING = [
    (-54.4, -30.4), (-44.8, -30.4), (-44.8, -20.1), (-42.2, -20.1),
    (-42.2, -15.3), (-28.9, -15.2), (-23.0, -15.1), (-22.8, -26.0),
    (-24.5, -26.0), (-24.5, -30.4), (-23.8, -30.4), (-22.7, -30.4),
    (-21.4, -30.4), (12.6, -30.4), (15.4, -30.4), (17.9, -30.4),
    (23.2, -30.4), (23.2, -13.6), (56.5, -13.7), (56.6, -9.8),
    (23.3, -9.7), (23.3, 0.6), (22.4, 1.6), (21.0, 1.6), (16.9, 1.6),
    (16.9, 2.6), (16.9, 7.8), (16.9, 8.5), (16.9, 10.5), (16.9, 12.8),
    (17.0, 16.4), (17.0, 21.6), (17.0, 30.3), (-1.5, 30.4),
    (-1.6, 13.1), (-1.6, 8.8), (-5.3, 8.9), (-9.3, 8.9), (-9.3, 5.6),
    (-21.7, 5.7), (-21.7, 1.9), (-28.9, 2.0), (-28.9, -3.0),
    (-39.5, -3.1), (-50.1, -3.2), (-50.0, -15.3), (-54.4, -15.3),
    (-56.5, -15.3), (-56.6, -20.1), (-54.4, -20.1),
]


def hip_roof(m, x0, y0, x1, y1, z, rise, mat, *, inset=0.35):
    w, l = x1 - x0, y1 - y0
    if l >= w:
        r0 = (x0 + w / 2, y0 + l * inset, z + rise)
        r1 = (x0 + w / 2, y1 - l * inset, z + rise)
    else:
        r0 = (x0 + w * inset, y0 + l / 2, z + rise)
        r1 = (x1 - w * inset, y0 + l / 2, z + rise)
    base = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    if l >= w:
        m.add([*base, r0, r1],
              [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5)], mat)
    else:
        m.add([*base, r0, r1],
              [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5)], mat)


def block(m, x0, y0, x1, y1, z, h, mat, roof, rise, lod, *, dormers=0):
    m.block((x0 + x1) / 2, (y0 + y1) / 2, z, x1 - x0, y1 - y0, h, mat)
    hip_roof(m, x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, z + h, rise, roof)
    if lod == 0 and dormers:
        n = dormers
        for i in range(n):
            t = (i + 0.5) / n
            px = x0 + (x1 - x0) * 0.5
            py = y0 + (y1 - y0) * t
            m.block(px, py, z + h + rise * 0.45, 2.6, 2.0, 2.4, mat)
            hip_roof(m, px - 1.3, py - 1.0, px + 1.3, py + 1.0,
                     z + h + rise * 0.45 + 2.4, 1.4, roof)


def build(m, lod):
    stone = material("peles_stone", (0.31, 0.285, 0.23), 0.90)
    trim = material("peles_trim", (0.38, 0.35, 0.28), 0.86)
    timber = material("peles_timber", (0.12, 0.075, 0.05), 0.92)
    slate = material("peles_slate", (0.085, 0.09, 0.105), 0.86)
    glass = material("peles_glass", (0.055, 0.06, 0.07), 0.4, 0.1)
    terrace = material("peles_terrace", (0.24, 0.22, 0.18), 0.95)
    dark = material("peles_dark", (0.08, 0.075, 0.07), 0.95)

    # ---- terrace mass: three stepped retaining tiers ---------------------
    cx = sum(x for x, _ in RING) / len(RING)
    cy = sum(y for _, y in RING) / len(RING)
    for z0, z1, scale in ((BASE, -4.0, 1.0), (-4.0, 2.0, 0.975),
                          (2.0, FLOOR, 0.95)):
        ring = [(cx + (x - cx) * scale, cy + (y - cy) * scale)
                for x, y in RING]
        m.prism([(x, y, z0) for x, y in ring],
                [(x, y, z1) for x, y in ring], terrace)
    # terrace balustrade along the east edge and the east walk
    if lod < 2:
        for i in range(25):
            m.block(23.6, -29.0 + i * 2.4, FLOOR, 0.45, 0.45, 1.1, trim)
        m.block(23.6, 0.0, FLOOR + 1.0, 0.6, 58.0, 0.25, trim)
        for i in range(20):
            m.block(24.4 + i * 1.6, -9.8, FLOOR, 0.4, 0.4, 1.0, trim)
            m.block(24.4 + i * 1.6, -13.6, FLOOR, 0.4, 0.4, 1.0, trim)
        m.block(40.0, -9.8, FLOOR + 0.9, 32.0, 0.5, 0.25, trim)
        m.block(40.0, -13.6, FLOOR + 0.9, 32.0, 0.5, 0.25, trim)

    # ---- castle ranges (mapped building:part rectangles) -----------------
    block(m, -50.1, -15.3, -22.7, -3.0, FLOOR, 18.0, stone, slate, 7.0, lod)
    block(m, -28.9, -15.2, -1.7, 2.0, FLOOR, 18.0, stone, slate, 7.0, lod)
    block(m, -1.8, -8.6, 17.0, 30.4, FLOOR, 19.0, stone, slate, 7.5, lod)
    block(m, 6.7, -30.4, 23.3, -0.7, FLOOR, 20.0, stone, slate, 8.0, lod,
          dormers=5)
    block(m, -54.5, -30.4, -44.7, -15.3, FLOOR, 16.0, stone, slate, 6.0, lod)
    block(m, 7.8, 16.4, 17.0, 21.8, FLOOR, 18.0, stone, slate, 6.5, lod)
    block(m, 7.8, 2.6, 16.9, 7.9, FLOOR, 18.0, stone, slate, 6.5, lod)

    # half-timber upper bands on the main façades
    if lod == 0:
        for z0, hz in ((FLOOR + 13.0, 3.2), (FLOOR + 16.8, 2.4)):
            m.beam((23.35, -30.0, z0), (23.35, -0.7, z0), 0.3, timber,
                   depth=0.25)
            m.beam((23.35, -30.0, z0 + hz), (23.35, -0.7, z0 + hz), 0.3,
                   timber, depth=0.25)
        for i in range(10):
            py = -29.0 + i * 3.1
            m.beam((23.4, py, FLOOR + 13.0), (23.4, py, FLOOR + 19.2), 0.3,
                   timber, depth=0.25)

    # ---- great central tower --------------------------------------------
    m.block(0.45, -24.7, FLOOR, 12.7, 11.9, 21.0, stone)
    m.block(0.45, -24.7, FLOOR + 21.0, 11.0, 11.0, 18.0, stone)
    # clock stage with four dark faces
    m.block(0.45, -24.7, FLOOR + 39.0, 12.0, 12.0, 4.2, stone)
    for dx, dy in ((-6.0, 0.0), (6.0, 0.0), (0.0, -6.0), (0.0, 6.0)):
        m.block(0.45 + dx, -24.7 + dy, FLOOR + 40.4, 2.6 if dx == 0 else 0.3,
                2.6 if dy == 0 else 0.3, 2.6, glass)
    m.block(0.45, -24.7, FLOOR + 43.2, 12.6, 12.6, 0.7, trim)
    # steep pyramid spire with four corner pinnacles
    ax, ay = 0.45, -24.7
    apex = 63.6
    base = [(ax - 5.8, ay - 5.8, FLOOR + 43.9),
            (ax + 5.8, ay - 5.8, FLOOR + 43.9),
            (ax + 5.8, ay + 5.8, FLOOR + 43.9),
            (ax - 5.8, ay + 5.8, FLOOR + 43.9)]
    m.add([*base, (ax, ay, apex)],
          [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], slate)
    for dx, dy in ((-5.2, -5.2), (5.2, -5.2), (5.2, 5.2), (-5.2, 5.2)):
        m.block(ax + dx, ay + dy, FLOOR + 43.9, 1.6, 1.6, 2.6, stone)
        m.add([(ax + dx - 0.8, ay + dy - 0.8, FLOOR + 46.5),
               (ax + dx + 0.8, ay + dy - 0.8, FLOOR + 46.5),
               (ax + dx + 0.8, ay + dy + 0.8, FLOOR + 46.5),
               (ax + dx - 0.8, ay + dy + 0.8, FLOOR + 46.5),
               (ax + dx, ay + dy, FLOOR + 50.5)],
              [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], slate)
    # finial
    m.beam((ax, ay, apex), (ax, ay, apex + 2.4), 0.35, trim, sides=6)

    # ---- secondary turrets ---------------------------------------------
    m.block(21.65, -0.05, FLOOR + 20.0, 3.3, 3.3, 4.0, stone)
    m.add([(20.0, -1.7, FLOOR + 24.0), (23.3, -1.7, FLOOR + 24.0),
           (23.3, 1.6, FLOOR + 24.0), (20.0, 1.6, FLOOR + 24.0),
           (21.65, -0.05, FLOOR + 44.0)],
          [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], slate)
    m.block(-3.45, 5.35, FLOOR + 18.0, 3.7, 3.7, 6.0, stone)
    m.add([(-5.3, 1.8, FLOOR + 24.0), (-1.6, 1.8, FLOOR + 24.0),
           (-1.6, 8.9, FLOOR + 24.0), (-5.3, 8.9, FLOOR + 24.0),
           (-3.45, 5.35, FLOOR + 38.0)],
          [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], slate)

    # ---- windows and entrance arcade -----------------------------------
    if lod == 0:
        # east façade: arcaded ground floor behind the main door
        for i in range(7):
            py = -27.0 + i * 3.9
            m.beam((23.5, py, FLOOR + 0.8), (23.5, py, FLOOR + 5.2), 0.3,
                   dark, depth=2.4)
        for z0 in (FLOOR + 7.0, FLOOR + 11.4, FLOOR + 15.6):
            for i in range(9):
                py = -28.5 + i * 3.4
                m.beam((23.5, py, z0), (23.5, py, z0 + 2.4), 0.25, glass,
                       depth=1.3)
        # north-east block windows on the +Y facade
        for z0 in (FLOOR + 7.0, FLOOR + 11.4, FLOOR + 15.6):
            for i in range(5):
                px = 0.5 + i * 3.3
                m.beam((px, 30.6, z0), (px, 30.6, z0 + 2.4), 1.3, glass,
                       depth=0.25)
        # south face of the whole east range
        for z0 in (FLOOR + 7.0, FLOOR + 11.4, FLOOR + 15.6):
            for i in range(12):
                px = -20.0 + i * 3.4
                m.beam((px, -30.5, z0), (px, -30.5, z0 + 2.4), 1.3, glass,
                       depth=0.25)
        # west ranges: courtyard windows
        for z0 in (FLOOR + 6.0, FLOOR + 11.0):
            for i in range(6):
                px = -48.0 + i * 4.0
                m.beam((px, -2.9, z0), (px, -2.9, z0 + 2.4), 1.4, glass,
                       depth=0.25)

    # courtyard floor (inside the ranges) is the terrace top; no roof
    # chimney stacks
    for cx, cy in ((-40.0, -8.0), (-12.0, -6.0), (12.0, 24.0)):
        m.block(cx, cy, FLOOR + 20.0, 1.6, 1.6, 4.0, stone)
        m.block(cx, cy, FLOOR + 24.0, 1.9, 1.9, 0.5, trim)


if __name__ == "__main__":
    export("peles-castle", SIZE, build, grade=(0.0, 0.0))
