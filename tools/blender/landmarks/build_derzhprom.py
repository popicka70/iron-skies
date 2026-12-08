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
empty window bays, a collapsed bay on the north-east front, soot on the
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
RECESS = 0.62          # depth of the empty glazing bay behind the frame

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


def _normal(p0, p1):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy) or 1.0
    return dx / length, dy / length, -dy / length, dx / length, length


def _seg_band(m, p0, p1, n, d0, d1, z0, z1, mat):
    """A wall/slab segment between inward offsets d0..d1 from the ring line."""
    nx, ny = n
    a0 = (p0[0] + nx * d0, p0[1] + ny * d0, z0)
    a1 = (p1[0] + nx * d0, p1[1] + ny * d0, z0)
    b1 = (p1[0] + nx * d1, p1[1] + ny * d1, z0)
    b0 = (p0[0] + nx * d1, p0[1] + ny * d1, z0)
    lower = [a0, a1, b1, b0]
    upper = [(x, y, z1) for x, y, _ in lower]
    m.prism(lower, upper, mat)


def _panel(m, p0, p1, n, d, z0, z1, mat):
    """An outward-facing quad set at inward offset d (dark glazing/soot)."""
    nx, ny = n
    a = (p0[0] + nx * d, p0[1] + ny * d, z0)
    b = (p1[0] + nx * d, p1[1] + ny * d, z0)
    m.add([a, b, (b[0], b[1], z1), (a[0], a[1], z1)],
          [(0, 1, 2, 3)], mat)


def _obox(m, x, y, tx, ty, nx, ny, half, d0, d1, z0, z1, mat):
    """An oriented box: half-width along the tangent, span d0..d1 along n."""
    pts = []
    for u, d in ((-half, d0), (half, d0), (half, d1), (-half, d1)):
        pts.append((x + tx * u + nx * d, y + ty * u + ny * d, z0))
    m.prism(pts, [(px, py, z1) for px, py, _ in pts], mat)


def _step_tower(m, x0, x1, y0, y1, z0, steps, wall, void, trim, lod, *,
                east_fins=True):
    """A stepped Constructivist tower: (height, inset) from bottom to top."""
    for i, (ztop, inset) in enumerate(steps):
        zb = z0 if i == 0 else steps[i - 1][0]
        _box(m, x0 + inset, x1 - inset, y0 + inset, y1 - inset, zb, ztop, wall)
        if i and lod < 2:
            _box(m, x0 + inset - 0.45, x1 - inset + 0.45,
                 y0 + inset - 0.45, y1 - inset + 0.45,
                 ztop - 1.0, ztop, trim)
        if lod == 0:
            # projecting vertical fins and glazing bands on all four faces
            for xx in ((x0 + inset, x1 - inset) if east_fins
                       else (x0 + inset,)):
                for yy in (y0 + inset + 2.0, y1 - inset - 2.0):
                    _box(m, xx - 0.45, xx + 0.45, yy - 0.55, yy + 0.55,
                         zb, ztop - 0.8, trim)
            for yy in (y0 + inset, y1 - inset):
                for xx in (x0 + inset + 2.0, x1 - inset - 2.0):
                    _box(m, xx - 0.55, xx + 0.55, yy - 0.45, yy + 0.45,
                         zb, ztop - 0.8, trim)
            floors = int((ztop - zb - 2.0) / FLOOR)
            for f in range(1, floors):
                zz = zb + f * FLOOR
                _box(m, x0 + inset - 0.13, x1 - inset + 0.13,
                     y0 + inset - 0.13, y1 - inset + 0.13, zz, zz + 2.0, void)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def build(m, lod):
    # Weathered warm Kharkiv grey-buff concrete with soot-darkened upper walls.
    wall = material("Weathered concrete", (0.245, 0.228, 0.196), 0.93)
    wall_dark = material("Sooted concrete", (0.135, 0.126, 0.108), 0.95)
    trim = material("Pale concrete band", (0.305, 0.286, 0.242), 0.90)
    void = material("Empty window", (0.018, 0.022, 0.026), 0.96)
    roof = material("Burnt flat roof", (0.115, 0.112, 0.10), 0.97)
    rubble = material("Fire-darkened concrete", (0.125, 0.118, 0.10), 0.97)

    n = len(RING)
    # ---- 1. Reinforced-concrete frame round the surveyed outer ring -------
    for i in range(n):
        p0 = RING[i]
        p1 = RING[(i + 1) % n]
        tx, ty, nx, ny, length = _normal(p0, p1)
        if length < 0.5:
            continue
        xm = 0.5 * (p0[0] + p1[0])
        ym = 0.5 * (p0[1] + p1[1])
        h = height_at(ym)
        # Collapsed bay on the north-east front (sixth section, August 1943).
        damaged = lod == 0 and xm > 18 and 55 < ym < 88
        if damaged:
            h = 7 * FLOOR
        # Set-back core wall leaves a true RECESS-deep glazing bay.
        _seg_band(m, p0, p1, (nx, ny), RECESS, BAND, BASE, h, wall)
        # Roof slab and burnt parapet (the collapsed bay keeps a broken crest).
        if lod < 2 and not damaged:
            _seg_band(m, p0, p1, (nx, ny), 0.0, BAND, h, h + 0.30, roof)
            _obox(m, xm, ym, tx, ty, nx, ny, length * 0.5,
                  -0.07, 0.34, h + 0.62, h + 0.98, trim)
        elif damaged and lod == 0:
            # surviving lower ledge keeps the surveyed wall line; above it the
            # crest is broken into jagged stubs with gaps.
            _obox(m, xm, ym, tx, ty, nx, ny, length * 0.5,
                  -0.07, 0.12, h - 2.4, h - 2.0, wall)
            for k in range(3):
                t0 = k / 3.0
                t1 = (k + 0.62) / 3.0
                cx = p0[0] + (p1[0] - p0[0]) * 0.5 * (t0 + t1)
                cy = p0[1] + (p1[1] - p0[1]) * 0.5 * (t0 + t1)
                ztop = h - 0.15 * k
                _obox(m, cx, cy, tx, ty, nx, ny, length * (t1 - t0) * 0.5,
                      -0.07, 0.55, ztop - 1.9, ztop, rubble)
        # Vertical pilaster at every ring vertex (the concrete frame).
        if lod < 2:
            _obox(m, p0[0], p0[1], tx, ty, nx, ny, 0.55,
                  -0.07, 0.80, BASE, h, wall)
        # ---- 2. Spandrel ribs and empty glazing bays ---------------------
        floors = max(1, int((h - 2.0) / FLOOR))
        step = 1 if lod == 0 else 2
        for f in range(0, floors, step):
            zb = 1.1 + f * FLOOR
            zt = zb + 3.30
            if zt > h - 1.0:
                break
            # projecting concrete spandrel between the storeys
            _obox(m, xm, ym, tx, ty, nx, ny, length * 0.5,
                  -0.07, 0.72, zt - 0.55, zt, trim)
            if lod == 2:
                continue
            zb2 = zt
            zt2 = min(h - 1.0, zb2 + 1.95)
            if zt2 - zb2 < 0.5:
                continue
            if damaged and f > 4:
                continue
            _panel(m, p0, p1, (nx, ny), RECESS - 0.03, zb2, zt2, void)
            if lod == 0 and length > 1.4:
                count = max(1, int(length / 5.4))
                for k in range(1, count):
                    t = k / count
                    _obox(m, p0[0] + (p1[0] - p0[0]) * t,
                          p0[1] + (p1[1] - p0[1]) * t,
                          tx, ty, nx, ny, 0.22, 0.0, 0.46,
                          zb2, zt2, wall)
    # ---- 4. Three stepped towers on the east front -----------------------
    # Central 11-storey block to 63 m: a narrow crown clearly above 54 m.
    _step_tower(m, -18, 6, -14, 22, BASE,
                [(54.0, 0), (57.6, 1.0), (60.4, 2.5), (62.1, 4.1)],
                wall, void, trim, lod, east_fins=False)
    _box(m, -13.5, 1.5, -9.5, 17.5, 62.1, 63.0, trim)
    if lod == 0:
        # soot streaks on the central tower's west and north faces
        _box(m, -18.10, -17.96, -12, 20, 36, 52, wall_dark)
        _box(m, -16, 4, 21.96, 22.10, 38, 52, wall_dark)
        _box(m, 5.96, 6.10, -8, 8, 44, 53, wall_dark)
    # North and south group towers, 50 m.
    for sy in (1, -1):
        lo, hi = sorted((48 * sy, 74 * sy))
        _step_tower(m, 18, 40, lo, hi, BASE,
                    [(43.2, 0), (45.8, 1.2), (47.6, 2.8), (49.4, 4.2)],
                    wall, void, trim, lod, east_fins=False)
    # ---- 5. Skybridges across the radial passages ------------------------
    for sy in (1, -1):
        y0, y1 = (40.0, 46.0) if sy > 0 else (-46.0, -40.0)
        for z in (13.5, 22.0, 27.0):
            _box(m, -8, 32, y0, y1, z, z + 3.4, wall)
            if lod < 2:
                # soffit girders under the deck
                for gy in (y0 + 1.0, y1 - 1.0):
                    _box(m, -8.0, 32.0, gy - 0.45, gy + 0.45,
                         z - 0.95, z, trim)
                # parapets
                _box(m, -8.0, 32.0, y0, y0 + 0.35, z + 3.4, z + 4.0, trim)
                _box(m, -8.0, 32.0, y1 - 0.35, y1, z + 3.4, z + 4.0, trim)
            if lod == 0:
                # end piers carrying the span over the passage
                for px in (-7.4, 31.4):
                    _box(m, px - 0.7, px + 0.7, y0 + 0.6, y1 - 0.6,
                         z - 0.95, z, wall_dark)
                _box(m, -7.8, 31.8, y0 + 0.25 if sy > 0 else y0,
                     y1 if sy > 0 else y1 - 0.25, z + 0.9, z + 2.7, void)
    # ---- 6. Burnt roof scars and a collapsed bay -------------------------
    if lod == 0:
        # north-east bay: exposed floor slabs, tumbled rubble, jagged parapet
        for i in range(4):
            z = 35.6 - i * 2.6
            _box(m, 20.5, 40.5, 59.5 + i * 1.1, 75.5 - i * 1.1,
                 z - 0.22, z + 0.22, rubble)
        _box(m, 21.5, 39.5, 58.5, 76.5, 28.8, 33.2, rubble)
        # individual fallen slabs at slightly different heights: no coplanar faces
        _box(m, 24.0, 30.5, 62.0, 68.0, 30.4, 31.0, wall_dark)
        _box(m, 31.0, 37.0, 66.0, 72.0, 27.2, 28.0, wall_dark)
        _box(m, 26.5, 33.0, 56.1, 59.0, 25.0, 26.1, wall_dark)
        # burnt patches proud of the roof slab
        _box(m, -40, -20, -6, 14, 48.66, 48.92, rubble)
        _box(m, 8, 24, 60, 70, 43.24, 43.50, rubble)
    # ---- 7. Ground-floor entrances on the square front -------------------
    if lod < 2:
        for y in (-6.0, 6.0):
            _box(m, 5.9, 6.25, y - 2.2, y + 2.2, 0.2, 6.0, void)
            _box(m, 5.8, 6.30, y - 2.6, y + 2.6, 6.0, 6.8, trim)


if __name__ == "__main__":
    export("derzhprom", SIZE, build, grade=(0.0, 0.0))
