"""Fort Saint-Nicolas, Marseille — mid-June 1944 state (spec 0010 R14 follow-up).

Clerville's citadel (1660-64) on the south side of the Vieux-Port passe, built
of pink La Couronne limestone: the Haut Fort, a diamond of four corner
bastions with demi-lunes around a small plateau, and the Bas Fort with Vauban's
fausse braye and swallow-tail work toward the harbour. The 1862 boulevard
Charles Livon cut the two works apart; the fort remained a military prison
until the end of the war. Mid-June 1944 state: intact German-garrisoned
masonry, plain exterior, zero insignia.

OSM anchor: way/27254413 in provence-alpes-cote-d-azur-261203.osm.pbf
(16,792.1 m2, 171.069 x 171.293 m envelope; local +X north, +Y west). The OSM
ring covers both works; the model follows the surveyed ring and its terrain
profile (local z offsets sampled from europe-30m-tiles-1944, 22.26-39.26 m
MSL over the ring, grade 44.83 m MSL at the envelope centre). The hidden
plan-fill slab lies below the lowest ring terrain and never renders.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (171.069, 171.293)
BASE = -26.0

# OSM ring in model-local metres; z is sampled ground relative to the grade
# point at local (0, 0) (europe-30m-tiles-1944, 44.83 m MSL).
RING = [
    (85.54, -26.13, -15.96), (63.37, -8.33, -8.37), (57.97, -7.13, -6.52),
    (71.13, 27.14, -13.75), (34.67, 25.01, -6.11), (26.93, 35.49, -6.34),
    (25.81, 36.72, -6.41), (24.37, 39.02, -6.64), (16.98, 49.96, -7.88),
    (24.43, 55.16, -9.59), (27.29, 57.25, -10.31), (25.90, 59.65, -10.58),
    (10.80, 85.65, -14.58), (-15.20, 68.07, -9.43), (-10.46, 56.99, -7.41),
    (-28.12, 45.44, -5.56), (-78.56, 56.29, -13.14), (-75.87, 47.91, -11.34),
    (-61.66, 3.43, -7.12), (-68.06, 1.34, -9.32), (-85.53, -19.10, -16.09),
    (-63.78, -37.08, -10.31), (-56.95, -38.25, -8.38), (-58.18, -54.74, -11.56),
    (-59.38, -70.92, -16.32), (-47.30, -69.47, -13.85), (-26.79, -67.91, -11.01),
    (-25.89, -62.11, -8.17), (-15.07, -60.32, -6.42), (-2.39, -85.65, -20.14),
    (17.24, -65.77, -8.33), (38.43, -72.13, -12.18), (37.21, -79.05, -15.85),
    (73.78, -85.65, -22.57), (60.48, -49.66, -6.50), (66.88, -46.08, -8.88),
]

WALL_H = 8.0
WALL_T = 4.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _inward(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dy) or 1.0
    return (-dy / ln, dx / ln), ln


def _ring_slab(m, ring, z, mat):
    m.prism([(x, y, z) for x, y, _ in ring], [(x, y, z + 0.8) for x, y, _ in ring], mat)


def _curtain(m, ring, mat, dark, lod, *, height=WALL_H, thick=WALL_T):
    n = len(ring)
    for i in range(n):
        a = ring[i]
        b = ring[(i + 1) % n]
        (nx, ny), ln = _inward(a, b)
        if ln < 0.6:
            continue
        z0 = min(a[2], b[2]) - 2.5
        z1 = max(a[2], b[2]) + height
        lo = [(a[0], a[1], z0), (b[0], b[1], z0),
              (b[0] + nx * thick, b[1] + ny * thick, z0),
              (a[0] + nx * thick, a[1] + ny * thick, z0)]
        hi = [(a[0] + nx * 1.0, a[1] + ny * 1.0, z1),
              (b[0] + nx * 1.0, b[1] + ny * 1.0, z1),
              (b[0] + nx * thick, b[1] + ny * thick, z1),
              (a[0] + nx * thick, a[1] + ny * thick, z1)]
        m.prism(lo, hi, mat)
        m.beam((a[0] + nx * 0.5, a[1] + ny * 0.5, z1 + 0.5),
               (b[0] + nx * 0.5, b[1] + ny * 0.5, z1 + 0.5), 0.5, dark,
               depth=1.0, sides=4)
        if lod == 0 and ln > 4.0:
            steps = max(1, int(ln / 5.0))
            for k in range(steps):
                t = (k + 0.5) / steps
                x = a[0] + (b[0] - a[0]) * t + nx * 0.5
                y = a[1] + (b[1] - a[1]) * t + ny * 0.5
                m.block(x, y, z1 + 1.0, 1.0, 0.85, 0.85, dark)


def _bastion(m, cx, cy, z, r, mat, dark, lod, *, sides=5, phase=0.0, height=WALL_H):
    section(m, cx, cy, [(z - 2.5, r * 0.94), (z + height + 1.4, r * 0.84),
                        (z + height + 1.9, r * 0.78)], mat, sides, phase)
    section(m, cx, cy, [(z + height + 1.9, r * 0.78), (z + height + 2.3, r * 0.76)],
            dark, sides, phase)
    if lod == 0:
        for i in range(sides):
            a = phase + math.tau * i / sides
            m.block(cx + r * 0.72 * math.cos(a), cy + r * 0.72 * math.sin(a),
                    z + height + 2.3, 0.95, 0.95, 0.8, dark)


def _barracks(m, x, y, length, width, bearing, z, height, wall, roof, lod, void):
    a = math.radians(bearing)
    sa, ca = math.sin(a), math.cos(a)
    pts = [(-length / 2, -width / 2), (length / 2, -width / 2),
           (length / 2, width / 2), (-length / 2, width / 2)]
    lo = [(x + u * sa + v * ca, y + u * ca - v * sa, z - 2.0) for u, v in pts]
    hi = [(px, py, z + height) for px, py, _ in lo]
    m.prism(lo, hi, wall)
    top = [(x + (u * sa + v * ca) * 0.94, y + (u * ca - v * sa) * 0.94, z + height + 1.6)
           for u, v in pts]
    m.add([(px, py, z + height) for px, py, _ in lo] + top,
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], roof)
    if lod < 2:
        n = max(2, int(length / 6.0))
        for i in range(n):
            u = -length / 2 + length * (i + 0.5) / n
            for sgn in (-1, 1):
                wx = x + u * sa + sgn * (width / 2 + 0.05) * ca
                wy = y + u * ca - sgn * (width / 2 + 0.05) * sa
                m.block(wx, wy, z + 1.6, 0.12, 1.0, 1.4, void)


def build(m, lod):
    stone = material("FortNicolasPinkLimestone", (0.60, 0.46, 0.38), 0.92)
    stone_d = material("FortNicolasWeatheredStone", (0.45, 0.34, 0.28), 0.94)
    trim = material("FortNicolasDressedStone", (0.70, 0.58, 0.49), 0.89)
    roof = material("FortNicolasTileRoof", (0.42, 0.21, 0.145), 0.93)
    roof_d = material("FortNicolasDarkRoof", (0.14, 0.16, 0.16), 0.90)
    timber = material("FortNicolasTimber", (0.16, 0.11, 0.07), 0.85)
    void = material("FortNicolasWindow", (0.03, 0.03, 0.035), 0.96)

    _ring_slab(m, RING, BASE, stone_d)

    # ---- 1. Bastioned enceinte following the surveyed ring ---------------
    _curtain(m, RING, stone, stone_d, lod)

    # ---- 2. Corner bastions and demi-lunes ------------------------------
    for cx, cy, z, r, sides, h in (
            (85.54, -26.13, -15.96, 12.0, 5, 9.0),
            (10.80, 85.65, -14.58, 12.0, 5, 9.0),
            (-85.53, -19.10, -16.09, 12.0, 5, 9.0),
            (-2.39, -85.65, -20.14, 12.0, 5, 9.0),
            (71.13, 27.14, -13.75, 9.0, 5, 8.0),
            (24.43, 55.16, -9.59, 9.0, 5, 8.0),
            (-78.56, 56.29, -13.14, 10.0, 5, 8.0),
            (-58.18, -54.74, -11.56, 9.0, 5, 8.0),
            (37.21, -79.05, -15.85, 9.0, 5, 8.0),
            (60.48, -49.66, -6.50, 9.0, 5, 8.0)):
        phase = math.atan2(cy, cx)
        _bastion(m, cx, cy, z, r, stone, stone_d, lod, sides=sides, phase=phase, height=h)

    # ---- 3. Haut Fort interior ranges on the central plateau -------------
    _barracks(m, -6.0, -8.0, 34.0, 10.0, 8, -2.2, 9.0, stone, roof, lod, void)
    _barracks(m, 20.0, 4.0, 26.0, 9.0, 98, -2.0, 8.0, stone, roof, lod, void)
    _barracks(m, -22.0, 18.0, 24.0, 9.0, 8, -3.5, 7.0, stone, roof, lod, void)
    # chapel with a small bell gable
    _box(m, -12.0, -2.0, 16.0, 27.0, -3.0, 6.5, stone)
    _box(m, -12.4, -1.6, 15.6, 16.2, 6.5, 9.6, trim)
    _box(m, -8.2, -5.8, 15.8, 16.4, 9.6, 11.5, trim)
    # powder magazine / storehouse
    _box(m, 6.0, 18.0, -28.0, -18.0, -4.0, 2.1, stone)
    _box(m, 5.6, 18.4, -28.4, -17.6, 2.1, 3.0, roof_d)

    # ---- 4. Bas Fort ranges toward the harbour --------------------------
    _barracks(m, 67.0, -17.0, 24.0, 8.0, 8, -11.0, 7.0, stone, roof, lod, void)
    _barracks(m, 62.0, -38.0, 20.0, 8.0, 98, -10.0, 6.5, stone, roof, lod, void)
    _barracks(m, 0.0, -55.0, 26.0, 9.0, 8, -9.0, 7.0, stone, roof, lod, void)
    _barracks(m, -40.0, -55.0, 22.0, 8.0, 98, -12.0, 6.5, stone, roof, lod, void)

    # ---- 5. Gateway and low seaward details -----------------------------
    _box(m, -2.4, 2.4, -87.0, -85.0, -18.0, -10.0, trim)
    _box(m, -1.4, 1.4, -87.1, -84.9, -18.0, -12.5, timber)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            _box(m, 3.0 + 5.5 * math.cos(a) - 0.6, 3.0 + 5.5 * math.cos(a) + 0.6,
                 -24.0 + 5.5 * math.sin(a) - 0.6, -24.0 + 5.5 * math.sin(a) + 0.6,
                 -1.0, 1.0, void)


if __name__ == "__main__":
    export("fort-saint-nicolas-marseille", SIZE, build, grade=(0.0, 0.0))
