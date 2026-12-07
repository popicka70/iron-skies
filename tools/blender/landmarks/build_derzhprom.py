"""Derzhprom (State Industry Building), Kharkiv — mid-1944 state (spec 0010 R30b).

Sergei Serafimov, Samuil Kravets and Mark Felger, 1925-1928; the first large
monolithic reinforced-concrete complex in the USSR and the tallest building in
Soviet Ukraine (63 m to the roof of the central block, 6-11 storeys; UNESCO
Tentative List description; Kyiv Independent; Copernico). The plan is three
groups of H-shaped blocks linked by skybridges at the 3rd, 5th and 6th floors,
with the height rising from 6 storeys at the periphery to 11 at the centre.

Pinned OSM anchor: relation/1558382 in the Ukraine extract
(ukraine-261204.osm.pbf): outer multipolygon 322.0 x 127.1 m at 17,555 m2
(the four internal courtyards are holes) with the long edge bearing 359.89
deg; +X east (89.8855) faces Freedom Square (model_heading_deg 90). The
authored mass follows the surveyed outer ring as a 16 m slab band, because
the building really is a thin H-plan group round open courts.

Mid-1944 state: on the German retreat in August 1943 the building was mined
and set on fire. It lost its glazing, the facade of the sixth section was
partly destroyed by a bomb, and floors, doors and window frames burned; the
reinforced-concrete frame survived and restoration ran to 1947 (Living the
War; Copernico; moniacs.kh.ua). The model keeps the standing frame with dark
empty window bands, a collapsed bay on the north-east front, soot on the
upper walls and no 1955 television mast. Plain exterior, no insignia.

Reference photographs consulted (shape/state only, none embedded): PD
Dzerzhinsky Square 1943 (TASS chronicle), PD 1930s courtyard view, CC BY 4.0
2005-2025 exteriors (see docs/art/landmark-references.md). Model and precinct
are protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 90):
  +X  east, toward Freedom Square
  +Y  north
  +Z  up from Grade (Kharkiv plateau, ~125 m MSL)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_derzhprom.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (127.117, 322.002)
BASE = -6.0            # footings below the plateau grade
BAND = 16.0            # slab depth of the H-plan groups
FLOOR = 5.4

# Outer ring of relation/1558382 in the model frame (+X east, +Y north), metres.
RING = [
    (-46.6, -99.5), (-42.3, -98.0), (-40.2, -103.6), (-26.5, -98.2), (-28.7, -92.6), (-3.7, -89.4), 
    (-2.5, -104.2), (9.4, -120.5), (16.5, -122.3), (7.9, -130.8), (12.9, -135.9), (-10.0, -151.0), 
    (3.3, -161.0), (28.5, -135.8), (24.1, -131.2), (63.6, -99.1), (55.9, -91.2), (29.6, -109.5), 
    (26.1, -105.8), (29.0, -103.1), (12.9, -84.0), (43.6, -68.3), (27.2, -20.1), (13.9, -24.0), 
    (11.3, -14.1), (-6.2, -18.7), (-7.9, -8.4), (6.3, -7.6), (6.4, 21.0), (-2.8, 22.6), 
    (-0.7, 33.3), (9.7, 31.3), (10.6, 36.7), (27.6, 33.0), (41.8, 75.9), (27.6, 81.5), 
    (31.4, 90.9), (18.8, 98.7), (31.3, 115.5), (56.0, 92.1), (63.6, 98.3), (28.6, 133.3), 
    (32.0, 136.2), (11.5, 161.0), (-4.8, 153.6), (2.2, 144.8), (6.3, 148.1), (21.8, 126.6), 
    (9.4, 116.2), (4.8, 101.9), (-8.2, 107.3), (-12.1, 98.0), (-20.8, 101.6), (-18.0, 108.2), 
    (-30.4, 113.4), (-33.2, 106.7), (-38.4, 108.8), (-58.6, 50.5), (-56.3, 44.3), (-47.0, 42.1), 
    (-45.7, 47.3), (-22.1, 37.4), (-24.6, 25.3), (-44.8, 26.9), (-47.5, -0.7), (-46.3, -13.9), 
    (-25.1, -10.6), (-23.5, -22.8), (-43.1, -32.9), (-44.7, -25.7), (-58.9, -28.8), (-57.3, -36.0), 
    (-63.6, -36.9),
]


def height_at(y: float) -> float:
    """Roof height by distance from the centre: 6, 8 and 9 storeys."""
    a = abs(y)
    if a <= 42.0:
        return 10 * FLOOR                      # 54.0 m central group (11 storeys)
    if a <= 100.0:
        return 8 * FLOOR                       # 43.2 m middle groups
    return 6 * FLOOR                           # 32.4 m outer wings


def _quad(m, p0, p1, n, t, z0, z1, mat):
    """One slab-band segment from outer edge p0-p1 inward by t."""
    (x0, y0), (x1, y1) = p0, p1
    nx, ny = n
    lower = [(x0, y0, z0), (x1, y1, z0),
             (x1 + nx * t, y1 + ny * t, z0), (x0 + nx * t, y0 + ny * t, z0)]
    upper = [(x, y, z1) for x, y, _ in lower]
    m.prism(lower, upper, mat)


def _ribbon(m, p0, p1, n, z0, z1, mat, *, out=0.07):
    """A dark glazing band on the outer face of one ring segment."""
    (x0, y0), (x1, y1) = p0, p1
    nx, ny = n
    ox, oy = -nx * out, -ny * out
    m.add([(x0 + ox, y0 + oy, z0), (x1 + ox, y1 + oy, z0),
           (x1 + ox, y1 + oy, z1), (x0 + ox, y0 + oy, z1)],
          [(0, 1, 2, 3)], mat)


def _step_tower(m, x0, x1, y0, y1, z0, steps, wall, void, trim, lod):
    """A stepped Constructivist tower: (height, inset) from bottom to top."""
    for i, (ztop, inset) in enumerate(steps):
        _box(m, x0 + inset, x1 - inset, y0 + inset, y1 - inset,
             z0 if i == 0 else steps[i - 1][0], ztop, wall)
        if i and lod < 2:
            _box(m, x0 + inset - 0.3, x1 - inset + 0.3,
                 y0 + inset - 0.3, y1 - inset + 0.3,
                 ztop - 0.9, ztop, trim)
    if lod == 0:
        for z in range(3, int(steps[-1][0]) - 3, int(FLOOR)):
            _ribbon(m, (x1 - steps[0][1], y0 + steps[0][1]),
                    (x1 - steps[0][1], y1 - steps[0][1]),
                    (-1, 0), z, z + 2.0, void)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def build(m, lod):
    # Weathered warm-grey concrete, soot-darkened upper walls, empty glazing.
    wall = material("Weathered concrete", (0.30, 0.295, 0.275), 0.92)
    wall_dark = material("Sooted concrete", (0.175, 0.17, 0.16), 0.94)
    trim = material("Pale concrete band", (0.39, 0.38, 0.35), 0.88)
    void = material("Empty window", (0.030, 0.034, 0.038), 0.95)
    roof = material("Burnt flat roof", (0.15, 0.15, 0.14), 0.97)
    rubble = material("Fire-darkened concrete", (0.15, 0.145, 0.135), 0.97)

    n = len(RING)
    # ---- 1. Slab band following the surveyed outer ring -------------------
    for i in range(n):
        p0 = RING[i]
        p1 = RING[(i + 1) % n]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        length = math.hypot(dx, dy)
        if length < 0.5:
            continue
        nx, ny = -dy / length, dx / length      # inward for the CCW ring
        ym = 0.5 * (p0[1] + p1[1])
        xm = 0.5 * (p0[0] + p1[0])
        h = height_at(ym)
        # Collapsed bay on the north-east front (sixth section, August 1943).
        damaged = lod == 0 and xm > 18 and 58 < ym < 84
        if damaged:
            h = 7 * FLOOR
        _quad(m, p0, p1, (nx, ny), BAND, BASE, h, wall)
        # Roof slab and parapet (the 1944 roof was burnt; keep it dark).
        if lod < 2:
            _quad(m, p0, p1, (nx, ny), BAND, h, h + 0.28, roof)
            m.beam((p0[0], p0[1], h + 0.75), (p1[0], p1[1], h + 0.75),
                   0.32, trim, depth=1.3)
        # ---- 2. Horizontal glazing bands on the outer face -----------------
        if lod == 2:
            _ribbon(m, p0, p1, (nx, ny), h - 4.2, h - 2.2, void)
            continue
        floors = int((h - 2.0) / FLOOR)
        step = 1 if lod == 0 else 2
        for f in range(0, floors, step):
            z = 1.2 + f * FLOOR + 2.1
            if z + 2.1 > h - 1.2:
                continue
            if damaged and 58 < ym < 84 and xm > 18 and f > 4:
                continue
            _ribbon(m, p0, p1, (nx, ny), z, z + 2.05, void)
    # ---- 4. Three stepped towers on the east front -----------------------
    # Central 11-storey block to 63 m (roof of the central block, UNESCO).
    _step_tower(m, -18, 6, -14, 22, BASE, [(54.0, 0), (59.0, 1.6), (61.6, 3.2)],
                wall, void, trim, lod)
    _box(m, -15, 3, -11, 19, 61.6, 63.0, wall_dark)
    if lod == 0:
        # soot streaks down the central tower's west and north faces
        _box(m, -14.05, -13.95, -10, 18, 34, 48, wall_dark)
        _box(m, -14, 6, 17.95, 18.05, 38, 48, wall_dark)
    # North and south group towers, 50 m.
    for sy in (1, -1):
        lo, hi = sorted((48 * sy, 74 * sy))
        _step_tower(m, 18, 40, lo, hi, BASE,
                    [(43.2, 0), (45.5, 1.5), (47.0, 3.0)],
                    wall, void, trim, lod)
    # ---- 5. Skybridges across the radial passages ------------------------
    for sy in (1, -1):
        y0, y1 = (40.0, 46.0) if sy > 0 else (-46.0, -40.0)
        for z in (13.5, 22.0, 27.0):
            _box(m, -8, 32, y0, y1, z, z + 3.4, wall)
            if lod == 0:
                _box(m, -7.8, 31.8, y0 + 0.25 if sy > 0 else y0,
                     y1 if sy > 0 else y1 - 0.25, z + 0.9, z + 2.7, void)
    # ---- 6. Burnt roof scars and a collapsed bay -------------------------
    if lod == 0:
        # north-east bay: exposed floor slabs and a jagged parapet
        for i in range(4):
            z = 36.0 - i * 2.4
            _box(m, 20, 41, 60 + i * 1.2, 76 - i * 1.2, z, z + 0.45, rubble)
        _box(m, 21, 40, 59, 77, 29.0, 33.0, rubble)
        # burnt patches on the central roof
        _box(m, -40, -20, -6, 14, 48.6, 48.8, rubble)
        _box(m, 8, 24, 60, 70, 43.2, 43.4, rubble)
    # ---- 7. Ground-floor entrances on the square front -------------------
    if lod < 2:
        for y in (-6.0, 6.0):
            _box(m, 5.9, 6.25, y - 2.2, y + 2.2, 0.2, 6.0, void)


if __name__ == "__main__":
    export("derzhprom", SIZE, build, grade=(0.0, 0.0))
