"""Fort Saint-Jean, Marseille — mid-June 1944 state (spec 0010 R14 follow-up).

Clerville's 1668-71 bastioned fort on the north side of the Vieux-Port passe,
built of pink La Couronne limestone around the Hospitaliers' commanderie. The
lower part holds the square Tour du Roi René (1447-52, 28.5 m) and the
commanderie court; the upper part carries the barracks terrace. The round Tour
du Fanal (1644-46) stands at the west tip, and Vauban added the wide ditch and
a low seaward barbette battery. Mid-June 1944 state: intact German-garrisoned
masonry (the ammunition explosion at the Liberation in August 1944 destroyed
several old buildings later); plain exterior, zero insignia.

OSM anchor: way/1096341422 in provence-alpes-cote-d-azur-261203.osm.pbf
(15,353.7 m2, 137.579 x 200.514 m envelope; local +X ENE, +Y SSE). The OSM ring
is the whole promontory fort; the model follows the surveyed ring and its
terrain profile (local z offsets sampled from europe-30m-tiles-1944). A Grade
point at the envelope centre seats the model; the hidden plan-fill slab lies
below the harbour-edge terrain and never renders.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (137.579, 200.514)
BASE = -21.0

# OSM ring in model-local metres; z is the sampled ground relative to the grade
# point at local (0, 0) (europe-30m-tiles-1944, grade 19.25 m MSL).
RING = [
    (37.33, -96.17, -17.00), (51.65, -100.26, -17.59), (57.71, -86.47, -16.42),
    (57.41, -86.39, -16.40), (59.04, -84.75, -16.33), (68.79, -74.97, -16.12),
    (49.24, -15.79, -5.95), (46.93, -15.56, -5.33), (36.45, -14.52, -2.74),
    (35.06, -14.19, -2.48), (34.51, -13.89, -2.40), (33.32, -12.64, -2.08),
    (32.82, -11.00, -2.17), (32.60, 32.23, -5.83), (32.93, 33.69, -5.95),
    (33.94, 35.09, -6.30), (35.49, 35.88, -6.82), (47.43, 38.36, -10.77),
    (49.51, 38.79, -11.46), (68.79, 100.26, -16.64), (-7.99, 77.95, -7.95),
    (-12.07, 76.84, -7.60), (-36.74, 89.72, -12.06), (-54.08, 62.70, -10.35),
    (-55.19, 62.88, -10.61), (-58.33, 62.84, -11.29), (-61.35, 62.03, -11.86),
    (-64.06, 60.46, -12.27), (-66.26, 58.26, -12.62), (-67.86, 55.56, -13.00),
    (-68.74, 52.56, -13.24), (-68.79, 49.42, -13.34), (-68.07, 46.38, -13.14),
    (-66.58, 43.61, -12.70), (-64.47, 41.33, -12.08), (-61.82, 39.65, -11.31),
    (-58.83, 38.70, -10.46), (-45.47, -10.18, -11.30), (-12.03, -46.30, -11.91),
    (-15.93, -49.86, -13.50), (-13.86, -55.16, -14.45), (-13.07, -54.85, -14.25),
    (-7.39, -67.72, -15.77), (39.13, -90.13, -16.36),
]

WALL_H = 9.0
WALL_T = 4.2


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
        z0 = min(a[2], b[2]) - 3.0
        z1 = max(a[2], b[2]) + height
        # battered outer wall: bottom quad at the ring, top pulled inward
        lo = [(a[0], a[1], z0), (b[0], b[1], z0),
              (b[0] + nx * thick, b[1] + ny * thick, z0),
              (a[0] + nx * thick, a[1] + ny * thick, z0)]
        hi = [(a[0] + nx * 1.1, a[1] + ny * 1.1, z1),
              (b[0] + nx * 1.1, b[1] + ny * 1.1, z1),
              (b[0] + nx * thick, b[1] + ny * thick, z1),
              (a[0] + nx * thick, a[1] + ny * thick, z1)]
        m.prism(lo, hi, mat)
        # parapet along the top, set just inside the outer face
        m.beam((a[0] + nx * 0.55, a[1] + ny * 0.55, z1 + height * 0.0 + 0.55),
               (b[0] + nx * 0.55, b[1] + ny * 0.55, z1 + 0.55), 0.55, dark,
               depth=1.1, sides=4)
        if lod == 0 and ln > 4.0:
            steps = max(1, int(ln / 5.0))
            for k in range(steps):
                t = (k + 0.5) / steps
                x = a[0] + (b[0] - a[0]) * t + nx * 0.55
                y = a[1] + (b[1] - a[1]) * t + ny * 0.55
                m.block(x, y, z1 + 1.1, 1.1, 0.9, 0.9, dark)


def _bastion(m, cx, cy, z, r, mat, dark, lod, *, sides=5, phase=0.0):
    section(m, cx, cy, [(z - 3.0, r * 0.94), (z + WALL_H + 1.6, r * 0.84),
                        (z + WALL_H + 2.1, r * 0.78)], mat, sides, phase)
    section(m, cx, cy, [(z + WALL_H + 2.1, r * 0.78), (z + WALL_H + 2.5, r * 0.76)],
            dark, sides, phase)
    if lod == 0:
        for i in range(sides):
            a = phase + math.tau * i / sides
            m.block(cx + r * 0.72 * math.cos(a), cy + r * 0.72 * math.sin(a),
                    z + WALL_H + 2.5, 1.0, 1.0, 0.85, dark)


def _square_tower(m, cx, cy, z, side, height, mat, dark, roof, lod):
    """Tour du Roi René: square machicolated tower with a low pavilion roof."""
    hw = side / 2
    _box(m, cx - hw - 0.4, cx + hw + 0.4, cy - hw - 0.4, cy + hw + 0.4,
         z - 3.0, z + 2.0, dark)
    _box(m, cx - hw, cx + hw, cy - hw, cy + hw, z, z + height * 0.72, mat)
    # corbelled machicolation stage
    _box(m, cx - hw - 0.7, cx + hw + 0.7, cy - hw - 0.7, cy + hw + 0.7,
         z + height * 0.72, z + height * 0.80, dark)
    _box(m, cx - hw - 0.35, cx + hw + 0.35, cy - hw - 0.35, cy + hw + 0.35,
         z + height * 0.80, z + height, mat)
    # crenellated parapet
    for dx, dy, w, d in ((0, hw + 0.35, side + 1.4, 0.7), (0, -hw - 0.35, side + 1.4, 0.7),
                         (hw + 0.35, 0, 0.7, side + 1.4), (-hw - 0.35, 0, 0.7, side + 1.4)):
        _box(m, cx + dx - w / 2, cx + dx + w / 2, cy + dy - d / 2, cy + dy + d / 2,
             z + height, z + height + 0.9, dark)
    if lod < 2:
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            for zz in (0.30, 0.48, 0.64):
                _box(m, cx + nx * hw - 0.5, cx + nx * hw + 0.5,
                     cy + ny * hw - 0.5, cy + ny * hw + 0.5,
                     z + height * zz, z + height * zz + 1.8, dark)
    # low pyramidal/hip cap
    section(m, cx, cy, [(z + height + 0.9, hw), (z + height + 2.4, hw * 0.25)],
            roof, 4, math.pi / 4)


def _round_tower(m, cx, cy, z, r, height, mat, dark, dome, lod):
    """Tour du Fanal: round lighthouse tower with a domed lantern."""
    section(m, cx, cy, [(z - 3.0, r * 1.02), (z + height * 0.74, r * 0.94)],
            mat, (14, 10, 7)[lod])
    section(m, cx, cy, [(z + height * 0.74, r * 1.10), (z + height * 0.80, r * 1.10)],
            dark, (14, 10, 7)[lod])
    section(m, cx, cy, [(z + height * 0.80, r * 0.80), (z + height, r * 0.80)],
            mat, (14, 10, 7)[lod])
    # domed crown + lantern
    section(m, cx, cy, [(z + height, r * 0.85), (z + height + 1.2, r * 0.62),
                        (z + height + 2.4, r * 0.25)], dome, (14, 10, 7)[lod])
    section(m, cx, cy, [(z + height + 2.4, 0.28), (z + height + 3.2, 0.18)],
            dark, 6)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            m.block(cx + r * 0.72 * math.cos(a), cy + r * 0.72 * math.sin(a),
                    z + height * 0.90, 0.7, 0.7, 1.4, dark)


def _barracks(m, x, y, length, width, bearing, z, height, wall, roof, lod):
    a = math.radians(bearing)
    sa, ca = math.sin(a), math.cos(a)
    pts = [(-length / 2, -width / 2), (length / 2, -width / 2),
           (length / 2, width / 2), (-length / 2, width / 2)]
    lo = [(x + u * sa + v * ca, y + u * ca - v * sa, z - 2.0) for u, v in pts]
    hi = [(px, py, z + height) for px, py, _ in lo]
    m.prism(lo, hi, wall)
    top = [(x + (u * sa + v * ca) * 0.94, y + (u * ca - v * sa) * 0.94, z + height + 1.7)
           for u, v in pts]
    m.add([(px, py, z + height) for px, py, _ in lo] + top,
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], roof)


def build(m, lod):
    stone = material("FortJeanPinkLimestone", (0.60, 0.46, 0.38), 0.92)
    stone_d = material("FortJeanWeatheredStone", (0.46, 0.35, 0.29), 0.94)
    trim = material("FortJeanDressedStone", (0.70, 0.58, 0.49), 0.89)
    roof = material("FortJeanTileRoof", (0.43, 0.21, 0.14), 0.93)
    dome = material("FortJeanLeadDome", (0.20, 0.23, 0.24), 0.82, 0.10)
    timber = material("FortJeanTimber", (0.16, 0.11, 0.07), 0.85)
    void = material("FortJeanWindow", (0.03, 0.03, 0.035), 0.96)

    # Hidden below-grade plan fill (below the 1.65 m harbour-edge terrain).
    _ring_slab(m, RING, BASE, stone_d)

    # ---- 1. Bastioned curtain following the surveyed ring -----------------
    _curtain(m, RING, stone, stone_d, lod)

    # ---- 2. Salient bastions around the enceinte --------------------------
    for cx, cy, z, r, sides in (
            (58.0, -86.0, -16.4, 12.0, 5), (57.0, 20.0, -4.0, 11.0, 5),
            (48.0, 36.0, -9.0, 9.0, 5), (66.0, 80.0, -14.0, 11.0, 5),
            (-18.0, 75.0, -8.0, 9.0, 5), (-52.0, 58.0, -11.0, 12.0, 5),
            (-63.0, 39.0, -11.5, 10.0, 5), (-45.0, -8.0, -11.5, 12.0, 5),
            (-10.0, -55.0, -14.0, 10.0, 5), (0.0, -92.0, -17.0, 11.0, 5)):
        phase = math.atan2(cy, cx)
        _bastion(m, cx, cy, z, r, stone, stone_d, lod, sides=sides, phase=phase)

    # ---- 3. Tour du Roi René (square, 28.5 m) and Tour du Fanal ----------
    _square_tower(m, 45.0, 68.0, -14.0, 10.0, 28.5, stone, stone_d, roof, lod)
    _round_tower(m, -64.0, 51.0, -13.0, 4.6, 25.0, stone, stone_d, dome, lod)

    # ---- 4. Interior: commanderie court, barracks terrace, chapel ---------
    _barracks(m, 20.0, 20.0, 30.0, 11.0, 112, -2.0, 8.5, stone, roof, lod)
    _barracks(m, 24.0, 0.0, 26.0, 10.0, 22, -3.0, 7.5, stone, roof, lod)
    _barracks(m, 48.0, 40.0, 22.0, 9.0, 112, -10.0, 7.0, stone, roof, lod)
    _barracks(m, -20.0, 20.0, 24.0, 9.0, 20, -5.0, 6.5, stone, roof, lod)
    _barracks(m, -5.0, 45.0, 18.0, 8.0, 112, -6.0, 6.0, stone, roof, lod)
    # chapel with a small bell gable on the upper terrace
    _box(m, -2.0, 8.0, 4.0, 15.0, -1.0, 7.5, stone)
    _box(m, -2.4, 8.4, 3.6, 4.2, 7.5, 9.8, trim)
    _box(m, 2.4, 3.6, 3.8, 4.5, 9.8, 11.2, trim)
    # commanderie court range on the lower level
    _box(m, 30.0, 42.0, 44.0, 56.0, -12.0, -4.5, stone)
    _box(m, 29.6, 42.4, 43.6, 56.4, -4.5, -3.8, roof)

    # ---- 5. Seaward barbette battery and a few details -------------------
    for i in range(len(RING)):
        a = RING[i]
        b = RING[(i + 1) % len(RING)]
        if a[1] > 55.0 and b[1] > 55.0:
            m.beam((a[0], a[1], a[2] + 1.0), (b[0], b[1], b[2] + 1.0),
                   0.55, stone_d, depth=1.0, sides=4)
    if lod == 0:
        for i in range(6):
            a = math.tau * i / 6
            _box(m, 45.0 + 6.0 * math.cos(a) - 0.7, 45.0 + 6.0 * math.cos(a) + 0.7,
                 68.0 + 6.0 * math.sin(a) - 0.7, 68.0 + 6.0 * math.sin(a) + 0.7,
                 -14.0 + 22.0, -14.0 + 24.0, void)


if __name__ == "__main__":
    export("fort-saint-jean-marseille", SIZE, build, grade=(0.0, 0.0))
