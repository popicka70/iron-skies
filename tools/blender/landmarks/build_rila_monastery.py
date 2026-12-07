"""Rila Monastery — mid-1944 state (spec 0010, R28).

The monastery of St Ivan of Rila in the Rila mountains (1,147 m): an irregular
pentagon of 22-24 m stone walls enclosing 8,800 m2, a 3,200 m2 courtyard, the
four-storey residential ranges (300 chambers), the five-domed church of the
Nativity of the Virgin (Pavel Ioanov, 1834-1837) and the 23 m Hrelyo tower
(1334-1335) with its 1844 belfry (UNESCO; bulgariamonasteries.com;
visitbulgaria.com). The pinned OSM way/432365600 is the walled complex: an
oriented envelope of 167.53 x 131.42 m at a long-edge bearing of 215.30 deg.

Mid-1944: the monastery stood intact and active throughout the war; the model
is the standing National-Revival complex with its red-and-white banded church,
green copper domes, red-tile residential roofs and the Hrelyo tower. Plain
monastic exterior, no regime insignia.

Colour references (CC0 and PD, shape/colour only): "Rila Monastry at Sunset in
the Summer.jpg" (CC0) and "Le monastere de Rila (Bulgarie) (Baumfeld) -
btv1b53251509k.jpg" (BnF, public domain). Model and precinct are protected
project assets (ADR-0015).

Coordinate frame (model_heading_deg = 215.3028):
  +X  bears 215.3 deg (SW, along the OSM long edge)
  +Y  bears 125.3 deg (SE)
  +Z  up from Grade (valley floor, GLO-90 ~1,147 m MSL)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_rila_monastery.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (167.53, 131.42)

# Outer wall outline in the OBB frame (OSM way/432365600, metres).
RING = [[83.77, 34.84], [67.52, 65.11], [4.84, 65.59], [-4.22, 65.71],
        [-4.29, 63.31], [-53.61, 62.6], [-74.76, 62.71], [-74.51, 65.24],
        [-83.71, 65.71], [-83.77, 49.9], [-77.16, 49.61], [-79.72, -16.46],
        [-77.61, -16.6], [-81.37, -56.06], [-83.08, -55.9], [-83.46, -59.68],
        [-62.49, -62.33], [-62.45, -65.71], [-55.17, -65.6], [-55.04, -59.98],
        [-0.25, -33.74], [0.91, -36.12], [10.83, -30.75], [9.46, -28.69],
        [44.72, -6.83], [60.61, 17.98], [69.11, 27.74], [83.77, 34.84]]
# Delaunay triangulation of RING (fills the walled plan for the fit check).
FILL = [[[-83.71, 65.71], [-83.77, 49.9], [-74.76, 62.71]],
        [[-83.71, 65.71], [-74.76, 62.71], [-74.51, 65.24]],
        [[-4.22, 65.71], [-4.29, 63.31], [4.84, 65.59]],
        [[67.52, 65.11], [4.84, 65.59], [60.61, 17.98]],
        [[67.52, 65.11], [60.61, 17.98], [69.11, 27.74]],
        [[67.52, 65.11], [69.11, 27.74], [83.77, 34.84]],
        [[44.72, -6.83], [60.61, 17.98], [4.84, 65.59]],
        [[44.72, -6.83], [4.84, 65.59], [-4.29, 63.31]],
        [[44.72, -6.83], [-4.29, 63.31], [9.46, -28.69]],
        [[10.83, -30.75], [9.46, -28.69], [0.91, -36.12]],
        [[0.91, -36.12], [9.46, -28.69], [-0.25, -33.74]],
        [[-55.17, -65.6], [-55.04, -59.98], [-62.49, -62.33]],
        [[-55.17, -65.6], [-62.49, -62.33], [-62.45, -65.71]],
        [[-83.46, -59.68], [-62.49, -62.33], [-81.37, -56.06]],
        [[-83.46, -59.68], [-81.37, -56.06], [-83.08, -55.9]],
        [[-83.77, 49.9], [-77.16, 49.61], [-74.76, 62.71]],
        [[-74.76, 62.71], [-77.16, 49.61], [-53.61, 62.6]],
        [[-53.61, 62.6], [-77.16, 49.61], [-77.61, -16.6]],
        [[-53.61, 62.6], [-77.61, -16.6], [-0.25, -33.74]],
        [[-53.61, 62.6], [-0.25, -33.74], [-4.29, 63.31]],
        [[-4.29, 63.31], [-0.25, -33.74], [9.46, -28.69]],
        [[-0.25, -33.74], [-77.61, -16.6], [-55.04, -59.98]],
        [[-55.04, -59.98], [-77.61, -16.6], [-81.37, -56.06]],
        [[-55.04, -59.98], [-81.37, -56.06], [-62.49, -62.33]],
        [[-79.72, -16.46], [-77.61, -16.6], [-77.16, 49.61]]]


def _quad(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _quad_z(m, pts3, mat):
    start = len(m.verts)
    m.verts.extend(pts3)
    m.add_faces(start, [(0, 1, 2, 3)], mat)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def _cyl(m, cx, cy, r, z0, z1, segs, mat):
    lo = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _dome(m, cx, cy, r, z0, height, segs, rings, mat):
    levels = []
    for k in range(rings + 1):
        phi = 0.5 * math.pi * k / rings
        levels.append((z0 + height * math.sin(phi), max(0.05, r * math.cos(phi))))
    levels.append((z0 + height, 0.05))
    rings_v = [[(cx + r2 * math.cos(math.tau * i / segs),
                 cy + r2 * math.sin(math.tau * i / segs), z)
                for i in range(segs)] for z, r2 in levels]
    start = len(m.verts)
    for ring in rings_v:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings_v) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings_v) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=True)


def build(m, lod):
    stone = material("Warm monastery stone", (0.33, 0.30, 0.25), 0.92)
    whitewash = material("Whitewashed plaster", (0.66, 0.64, 0.58), 0.86)
    brick = material("Red-brown brick band", (0.21, 0.075, 0.048), 0.88)
    tile = material("Deep red tile roof", (0.19, 0.065, 0.042), 0.84)
    copper = material("Weathered copper dome", (0.15, 0.35, 0.27), 0.72)
    roof_dark = material("Dark roof", (0.12, 0.12, 0.11), 0.80)
    timber = material("Dark timber gallery", (0.20, 0.12, 0.07), 0.86)
    void = material("Window void", (0.04, 0.04, 0.038), 0.95)

    z_base = -8.0
    z_wall = -50.0   # the walled close is rigid on the valley slope
    # Hidden fit fill (buried in the valley floor; not a visible apron).
    start = len(m.verts)
    for tri in FILL:
        base = len(m.verts)
        m.verts.extend([(x, y, -30.0) for x, y in tri])
        m.add_faces(base, [(0, 1, 2)], stone)

    # ---- 1. Perimeter wall/ranges: one thick wall segment per ring edge ----
    area2 = sum((RING[i][0] * RING[i + 1][1] - RING[i + 1][0] * RING[i][1])
                for i in range(len(RING) - 1))
    sign = 1.0 if area2 > 0 else -1.0
    for i in range(len(RING) - 1):
        (x0, y0), (x1, y1) = RING[i], RING[i + 1]
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length < 0.5:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = -uy * sign, ux * sign
        depth = 10.0
        quad = [(x0, y0), (x1, y1),
                (x1 + nx * depth, y1 + ny * depth),
                (x0 + nx * depth, y0 + ny * depth)]
        _quad(m, quad, z_wall, 19.5, stone)
        # pitched red-tile roof, rising inward from the wall head
        _quad_z(m, [(x0, y0, 19.5), (x1, y1, 19.5),
                    (x1 + nx * (depth - 1.5), y1 + ny * (depth - 1.5), 22.0),
                    (x0 + nx * (depth - 1.5), y0 + ny * (depth - 1.5), 22.0)],
                tile)
        if lod == 0 and length > 14.0:
            # two rows of small cell windows on the outer face
            n = max(1, int(length // 5))
            for k in range(n):
                t = (k + 0.5) / n
                cx = x0 + dx * t
                cy = y0 + dy * t
                for wz in (4.0, 8.2, 12.4):
                    _box(m, cx - 0.75, cx + 0.75, cy - 0.75, cy + 0.75,
                         wz, wz + 1.6, void)

    # ---- 2. Inner courtyard gallery (white piers, timber upper gallery) ----
    if lod == 0:
        for i in range(len(RING) - 1):
            (x0, y0), (x1, y1) = RING[i], RING[i + 1]
            dx, dy = x1 - x0, y1 - y0
            length = math.hypot(dx, dy)
            if length < 14.0:
                continue
            ux, uy = dx / length, dy / length
            nx, ny = -uy * sign, ux * sign
            for k in range(6):
                t = (k + 0.5) / 6
                cx = x0 + dx * t + nx * 8.6
                cy = y0 + dy * t + ny * 8.6
                _box(m, cx - 0.45, cx + 0.45, cy - 0.45, cy + 0.45,
                     1.2, 8.0, whitewash)
            m.beam((x0 + nx * 8.6, y0 + ny * 8.6, 8.5),
                   (x1 + nx * 8.6, y1 + ny * 8.6, 8.5), 0.5, timber,
                   depth=0.6)

    # ---- 3. Five-domed Church of the Nativity (banded red/white walls) ----
    cx, cy = 4.0, 8.0
    bw, bl = 20.0, 13.0
    # banded body: alternate 0.9 m stone/white and brick courses to 13 m
    z = 0.0
    band = 0
    while z < 13.0:
        h = min(0.9, 13.0 - z)
        mat = brick if band % 2 == 0 else whitewash
        _box(m, cx - bw / 2, cx + bw / 2, cy - bl / 2, cy + bl / 2, z, z + h, mat)
        z += h
        band += 1
    _box(m, cx - bw / 2 - 0.4, cx + bw / 2 + 0.4, cy - bl / 2 - 0.4,
         cy + bl / 2 + 0.4, 13.0, 13.8, whitewash)
    # five domes: central + four corner drums
    _cyl(m, cx, cy, 4.6, 13.8, 21.0, 24 if lod == 0 else 14, whitewash)
    _cyl(m, cx, cy, 4.9, 21.0, 21.8, 24 if lod == 0 else 14, brick)
    _dome(m, cx, cy, 4.6, 21.8, 6.2, 24 if lod == 0 else 14,
          8 if lod == 0 else 5, copper)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            wx, wy = cx + 4.62 * math.cos(a), cy + 4.62 * math.sin(a)
            _box(m, wx - 0.5, wx + 0.5, wy - 0.5, wy + 0.5, 16.0, 20.0, void)
    for sx, sy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
        dx, dy = cx + sx * 8.0, cy + sy * 4.0
        _cyl(m, dx, dy, 2.3, 13.8, 18.6, 16 if lod == 0 else 10, whitewash)
        _dome(m, dx, dy, 2.3, 18.6, 3.2, 16 if lod == 0 else 10,
              5 if lod == 0 else 4, copper)

    # ---- 4. Hrelyo tower and 1844 belfry ----
    tx, ty = cx - 15.0, cy + 9.0
    _box(m, tx - 4.0, tx + 4.0, ty - 4.0, ty + 4.0, z_base, 23.0, stone)
    _box(m, tx - 4.3, tx + 4.3, ty - 4.3, ty + 4.3, 22.4, 23.2, whitewash)
    _box(m, tx - 1.7, tx + 1.7, ty - 1.7, ty + 1.7, 23.0, 27.0, whitewash)
    _dome(m, tx, ty, 1.8, 27.0, 2.2, 10 if lod == 0 else 6,
          4 if lod == 0 else 3, copper)
    if lod <= 1:
        for k in (-2.0, 2.0):
            _box(m, tx + k - 0.7, tx + k + 0.7, ty - 4.15, ty - 3.9,
                 8.0, 10.0, void)
            _box(m, tx + k - 0.7, tx + k + 0.7, ty + 3.9, ty + 4.15,
                 8.0, 10.0, void)
            _box(m, tx - 4.15, tx - 3.9, ty + k - 0.7, ty + k + 0.7,
                 8.0, 10.0, void)
            _box(m, tx + 3.9, tx + 4.15, ty + k - 0.7, ty + k + 0.7,
                 8.0, 10.0, void)
    # 1844 belfry attached to the tower's west side
    _box(m, tx - 6.2, tx - 4.2, ty - 2.0, ty + 2.0, z_base, 26.0, whitewash)
    _dome(m, tx - 5.2, ty, 2.1, 26.0, 2.0, 10 if lod == 0 else 6,
          4 if lod == 0 else 3, copper)

    # ---- 5. Gate porches on the main south-west and north walls ----
    _box(m, -8.0, 4.0, 61.0, 66.0, -50.0, 18.0, stone)
    _box(m, -8.4, 4.4, 60.7, 66.3, 17.4, 18.4, whitewash)
    _box(m, -4.0, 0.0, 65.9, 66.2, 0.0, 8.0, timber)


if __name__ == "__main__":
    export("rila-monastery", SIZE, build, grade=(0.0, 0.0))
