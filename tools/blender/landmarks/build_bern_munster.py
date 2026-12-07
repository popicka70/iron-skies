"""Bern Münster (Cathedral of St. Vincent) — mid-1944 state (spec 0010, switzerland-1944).

Late-Gothic Swiss Reformed cathedral (1421–1575; Neo-Gothic openwork octagonal
belfry & spire completed 1889–1893 by August Beyer). Published dimensions: 84.2 m
length, 33.68 m width (~88.0 x 38.3 m overall incl. buttresses), 100.6 m
western spire (tallest church tower in Switzerland). Intact in mid-1944.

OSM anchor: way/7996249 in switzerland-261204.osm.pbf (2,642.1 m2, oriented
envelope 87.966 x 38.300 m, long edge bearing 77.8107 deg; +X ENE toward the
east choir apse, -X WSW toward Münsterplatz).
Height source: europe-30m-tiles-1944 (centre 545.38 m MSL, ring 541.49..546.03 m
MSL, 4.54 m span above the Münsterplattform Aare terrace). Seated at centre
with BASE = -8.0 m stone footings so the south/west flanks stay grounded cleanly.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (87.966, 38.300)
BASE = -8.0


def _taper(m, x: float, y: float, levels, sides: int, phase: float, mat):
    rings = [
        [(x + r * math.cos(phase + i * math.tau / sides),
          y + r * math.sin(phase + i * math.tau / sides), z)
         for i in range(sides)]
        for z, r in levels
    ]
    top = tuple(range((len(rings) - 1) * sides, len(rings) * sides))
    faces = [tuple(reversed(range(sides))), top]
    for k in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j,
                          (k + 1) * sides + j, (k + 1) * sides + i))
    m.add([p for ring in rings for p in ring], faces, mat)


def _pinnacle(m, x: float, y: float, z0: float, h: float, w: float, mat, lod: int):
    if lod == 2 and h < 7.5:
        return
    sides = (6, 4, 4)[lod]
    r0 = w * 0.56
    levels = [
        (z0, r0),
        (z0 + h * 0.34, r0 * 0.84),
        (z0 + h * 0.40, r0 * 0.92),
        (z0 + h * 0.90, r0 * 0.14),
        (z0 + h, 0.04),
    ] if lod == 0 else [
        (z0, r0),
        (z0 + h * 0.36, r0 * 0.80),
        (z0 + h, 0.05),
    ]
    _taper(m, x, y, levels, sides, math.pi / sides, mat)


def _lancet(m, x: float, y: float, z0: float, w: float, h: float,
            nx: float, ny: float, void_mat, trim_mat, lod: int):
    tx, ty = -ny, nx
    hw = w * 0.5
    spring = z0 + h * 0.70
    off = 0.09
    pts = [
        (x - tx * hw + nx * off, y - ty * hw + ny * off, z0),
        (x + tx * hw + nx * off, y + ty * hw + ny * off, z0),
        (x + tx * hw + nx * off, y + ty * hw + ny * off, spring),
        (x + tx * (hw * 0.50) + nx * off, y + ty * (hw * 0.50) + ny * off, z0 + h * 0.90),
        (x + nx * off, y + ny * off, z0 + h),
        (x - tx * (hw * 0.50) + nx * off, y - ty * (hw * 0.50) + ny * off, z0 + h * 0.90),
        (x - tx * hw + nx * off, y - ty * hw + ny * off, spring),
    ]
    m.add(pts, [(0, 1, 2, 3, 4, 5, 6)], void_mat)
    if lod == 0:
        m.beam((x + nx * 0.13, y + ny * 0.13, z0),
               (x + nx * 0.13, y + ny * 0.13, z0 + h * 0.88),
               0.14, trim_mat, sides=4)


def _gable_x(m, x0: float, x1: float, y0: float, y1: float,
             z_eave: float, z_ridge: float, roof_mat, gable_mat):
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge),
    ]
    s = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(s, [(0, 2, 1), (3, 4, 5), (1, 4, 3, 0)], gable_mat)
    m.add_faces(s, [(0, 3, 5, 2), (2, 5, 4, 1)], roof_mat)


def _lean_to_roof(m, x0: float, x1: float, y_outer: float, y_inner: float,
                  z_outer: float, z_inner: float, roof_mat, wall_mat):
    """Sloped aisle lean-to roof from outer wall eave up to clerestory base."""
    verts = [
        (x0, y_outer, z_outer), (x1, y_outer, z_outer),
        (x1, y_inner, z_inner), (x0, y_inner, z_inner),
        (x0, y_inner, z_outer), (x1, y_inner, z_outer),
    ]
    s = len(m.verts)
    m.verts.extend(verts)
    if y_outer < y_inner:
        m.add_faces(s, [(0, 1, 2, 3)], roof_mat)
        m.add_faces(s, [(0, 3, 4), (1, 5, 2)], wall_mat)
    else:
        m.add_faces(s, [(3, 2, 1, 0)], roof_mat)
        m.add_faces(s, [(4, 3, 0), (2, 5, 1)], wall_mat)


def _build_west_front_and_tower(m, mats, lod: int):
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    void = mats["void"]
    gold = mats["gold"]

    # Wide west frontispiece & narthex portals (x = -42.3..-33.0, y = -17.3..+17.3)
    m.block(-37.65, 0.0, BASE, 9.3, 34.6, 1.5 - BASE, plinth)
    m.block(-37.65, 0.0, 1.5, 9.3, 34.6, 11.2, stone)
    m.block(-37.65, 0.0, 12.7, 9.5, 35.0, 0.9, trim)

    # Outer aisle west parapet gables (y = -17.3..-6.8 and +6.8..+17.3)
    for sign in (-1, 1):
        y_out = sign * 17.3
        y_in = sign * 6.8
        _lean_to_roof(m, -42.3, -33.0, y_out, y_in, 12.7, 16.5, roof, stone)
        # Corner west front buttress piers & pinnacles
        for bx in (-42.3, -37.6):
            by = sign * (16.5 if bx < -40.0 else 18.2)
            m.block(bx, by, BASE, 1.8, 1.8, 13.8 - BASE, trim)
            _pinnacle(m, bx, by, 13.8, 5.5, 1.15, trim, lod)

    # Three pointed west portal bays (tall central Last Judgement portal + side aisle portals)
    if lod < 2:
        _lancet(m, -42.3, 0.0, 0.2, 6.2, 10.6, -1, 0, void, trim, lod)
        for sy in (-11.6, 11.6):
            _lancet(m, -42.3, sy, 0.2, 4.4, 8.4, -1, 0, void, trim, lod)

    # Central massive square west tower (x = -42.3..-29.5, y = -6.4..+6.4)
    tcx = -35.9
    hw = 6.4
    m.block(tcx, 0.0, BASE, 12.8, 12.8, 1.5 - BASE, plinth)
    m.block(tcx, 0.0, 1.5, 12.8, 12.8, 27.5, stone)
    # West portal flanking diagonal buttresses matching OSM tips (-43.98, +-6.19)
    for sy in (-1, 1):
        m.block(-42.6, sy * 6.4, BASE, 2.6, 2.2, 27.5 - BASE, trim)
        _pinnacle(m, -42.6, sy * 6.4, 27.5, 7.2, 1.35, trim, lod)
        m.block(-29.5, sy * 6.4, 12.5, 1.8, 1.8, 28.5 - 12.5, trim)
        _pinnacle(m, -29.5, sy * 6.4, 28.5, 6.5, 1.25, trim, lod)

    # String courses & lower gallery cornice at z = 29.0 m
    m.block(tcx, 0.0, 28.6, 13.8, 13.8, 1.1, trim)

    # Upper square belfry stage (z = 29.5..52.5 m, 11.2 x 11.2 m)
    m.block(tcx, 0.0, 29.5, 11.2, 11.2, 23.0, stone)
    for sx in (-1, 1):
        for sy in (-1, 1):
            bx, by = tcx + sx * 5.6, sy * 5.6
            m.block(bx, by, 29.5, 1.6, 1.6, 23.5, trim)
            if lod < 2:
                _pinnacle(m, bx, by, 53.0, 7.6, 1.25, trim, lod)
    m.block(tcx, 0.0, 52.0, 12.2, 12.2, 1.3, trim)

    # West upper window + tall belfry lancets on all 4 faces
    if lod < 2:
        _lancet(m, -42.3, 0.0, 16.5, 3.8, 9.2, -1, 0, void, trim, lod)
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            _lancet(m, tcx + nx * 5.6, ny * 5.6, 33.2, 2.6, 15.2, nx, ny, void, trim, lod)

    # Octagonal lantern drum stage (z = 52.5..68.5 m)
    _taper(m, tcx, 0.0, [(52.5, 5.25), (67.2, 5.05), (68.0, 5.45), (68.6, 4.75)],
           8, math.pi / 8, stone)
    # 8 octagonal crown pinnacles + small NE octagonal stair turret
    for k in range(8):
        a = math.pi / 8 + k * math.tau / 8
        _pinnacle(m, tcx + 5.35 * math.cos(a), 5.35 * math.sin(a),
                  52.5, 13.5 if k % 2 == 0 else 10.5, 1.25, trim, lod)
    if lod < 2:
        _taper(m, tcx + 4.9, 4.9, [(29.5, 1.35), (63.5, 1.25), (67.8, 0.12)],
               8, math.pi / 8, trim)
        for k in range(8):
            a = k * math.tau / 8
            nx, ny = math.cos(a), math.sin(a)
            _lancet(m, tcx + 5.05 * nx, 5.05 * ny, 55.2, 1.55, 9.6, nx, ny, void, trim, lod)

    # Soaring Neo-Gothic openwork octagonal spire (z = 68.5..100.6 m, completed 1893)
    if lod == 2:
        _taper(m, tcx, 0.0, [(68.2, 4.65), (81.0, 2.85), (93.0, 1.15), (99.4, 0.22)],
               8, math.pi / 8, trim)
    else:
        _taper(m, tcx, 0.0, [(68.5, 3.95), (81.0, 2.35), (93.0, 0.90), (98.8, 0.18)],
               8, math.pi / 8, void if lod == 0 else stone)
        for k in range(8):
            a = math.pi / 8 + k * math.tau / 8
            ca, sa = math.cos(a), math.sin(a)
            p0 = (tcx + 4.55 * ca, 4.55 * sa, 68.3)
            p1 = (tcx + 2.80 * ca, 2.80 * sa, 81.0)
            p2 = (tcx + 1.12 * ca, 1.12 * sa, 93.0)
            p3 = (tcx + 0.26 * ca, 0.26 * sa, 99.2)
            m.beam(p0, p1, 0.56, trim, sides=4, end_width=0.40)
            m.beam(p1, p2, 0.40, trim, sides=4, end_width=0.25)
            m.beam(p2, p3, 0.25, trim, sides=4, end_width=0.14)
        for tz, tr in ((72.2, 4.00), (76.5, 3.42), (81.0, 2.82), (86.0, 2.15), (91.0, 1.45), (95.5, 0.80)):
            _taper(m, tcx, 0.0, [(tz, tr), (tz + 0.55, tr * 0.96)], 8, math.pi / 8, trim)
    # Finial bud & gilded cross reaching 100.6 m
    m.beam((tcx, 0.0, 98.8), (tcx, 0.0, 100.6), 0.22, gold, sides=4)
    m.beam((tcx, -0.85, 99.8), (tcx, 0.85, 99.8), 0.18, gold, sides=4)


def _build_nave_and_choir(m, mats, lod: int):
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    copper = mats["copper"]
    void = mats["void"]
    gold = mats["gold"]

    # Main 3-aisled nave body (x = -33.0..+16.5, total width 34.2 m)
    # Lower side aisles (y = -17.1..+17.1, z = BASE..12.2 m)
    m.block(-8.25, 0.0, BASE, 49.5, 34.2, 1.5 - BASE, plinth)
    m.block(-8.25, 0.0, 1.5, 49.5, 34.2, 10.7, stone)
    # Aisle lean-to roofs (z = 12.2..16.5 m)
    for sign in (-1, 1):
        _lean_to_roof(m, -33.0, 16.5, sign * 17.2, sign * 7.2, 12.2, 16.5, roof, stone)

    # Central tall nave clerestory (x = -29.5..+29.5, y = -7.3..+7.3, z = 12.2..22.2 m)
    m.block(0.0, 0.0, 12.2, 59.0, 14.6, 10.0, stone)
    # Steep pitched clay-tile nave & choir roof (z_eave = 22.2 m, z_ridge = 35.6 m)
    _gable_x(m, -29.8, 29.8, -7.6, 7.6, 22.2, 35.6, roof, stone)

    # Rhythmic exterior buttress piers + tall Gothic pinnacles along both nave flanks
    for bx in (-25.6, -15.5, -7.7, 0.0, 7.8, 15.6):
        for sign in (-1, 1):
            by = sign * 17.5
            m.block(bx, by, BASE, 1.75, 1.9, 12.8 - BASE, trim)
            _pinnacle(m, bx, by, 12.8, 5.8, 1.15, trim, lod)
            if lod < 2:
                # Clerestory flying buttress strut
                m.beam((bx, sign * 16.8, 12.6), (bx, sign * 7.3, 19.6), 0.72, trim, sides=4)

    # Narrower choir aisle / chapel bays (x = +16.5..+28.3, y = -14.0..+14.0)
    m.block(22.4, 0.0, BASE, 11.8, 28.0, 1.5 - BASE, plinth)
    m.block(22.4, 0.0, 1.5, 11.8, 28.0, 10.7, stone)
    for sign in (-1, 1):
        _lean_to_roof(m, 16.5, 28.3, sign * 14.1, sign * 7.2, 12.2, 16.2, roof, stone)
        m.block(22.2, sign * 14.9, BASE, 1.5, 2.0, 12.6 - BASE, trim)
        _pinnacle(m, 22.2, sign * 14.9, 12.6, 5.4, 1.1, trim, lod)

    # Nave aisle and clerestory lancet windows
    if lod < 2:
        for wx in (-29.5, -20.5, -11.6, -3.8, 3.9, 11.7, 19.5, 25.4):
            for sign in (-1, 1):
                wy_a = sign * (17.1 if wx < 16.5 else 14.0)
                _lancet(m, wx, wy_a, 3.4, 2.3, 7.4, 0, sign, void, trim, lod)
                _lancet(m, wx, sign * 7.3, 15.8, 2.1, 5.2, 0, sign, void, trim, lod)

    # Polygonal 5/8 East Choir Apse (x = +28.3..+42.2, y = -7.9..+7.9)
    apse_ring = [
        (28.3, -7.8), (35.5, -7.8), (39.4, -5.6),
        (42.2, -1.9), (42.2, 1.9), (39.4, 5.6), (35.5, 7.8), (28.3, 7.8),
    ]
    m.prism([(x, y, BASE) for x, y in apse_ring],
            [(x, y, 1.5) for x, y in apse_ring], plinth)
    m.prism([(x, y, 1.5) for x, y in apse_ring],
            [(x, y, 22.2) for x, y in apse_ring], stone)
    # Steep polygonal apse roof (ridge x = 29.5..35.0, z = 35.4 m)
    eave_ring = [
        (29.0, -8.0), (35.7, -8.0), (39.7, -5.8),
        (42.5, -2.0), (42.5, 2.0), (39.7, 5.8), (35.7, 8.0), (29.0, 8.0),
    ]
    verts = [(x, y, 22.2) for x, y in eave_ring] + [(29.0, 0.0, 35.6), (35.2, 0.0, 35.0)]
    s = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(s, [
        (0, 1, 9, 8), (1, 2, 9), (2, 3, 9), (3, 4, 9),
        (4, 5, 9), (5, 6, 9), (6, 7, 8, 9),
    ], roof)

    # Apse radiating buttresses matching OSM projections
    for bx, by in ((33.3, 8.2), (38.9, 6.8), (42.8, 3.0), (42.8, -3.0), (38.9, -6.8), (33.3, -8.2)):
        m.block(bx, by, BASE, 1.6, 1.6, 21.8 - BASE, trim)
        _pinnacle(m, bx, by, 21.8, 5.0, 1.05, trim, lod)

    if lod < 2:
        for wx, wy, nx, ny in (
            (37.6, 6.8, 0.50, 0.87), (41.0, 3.8, 0.82, 0.57),
            (42.2, 0.0, 1.0, 0.0),
            (41.0, -3.8, 0.82, -0.57), (37.6, -6.8, 0.50, -0.87),
        ):
            _lancet(m, wx, wy, 5.2, 2.1, 13.5, nx, ny, void, trim, lod)

    # South sacristy / chapter annex tucked into SE choir angle (matches OSM x=28.3..39.0, y=-13.8..-7.8)
    m.block(33.5, -10.8, BASE, 10.6, 6.2, 1.5 - BASE, plinth)
    m.block(33.5, -10.8, 1.5, 10.6, 6.2, 10.0, stone)
    _lean_to_roof(m, 28.2, 38.9, -13.9, -7.8, 11.5, 14.8, roof, stone)

    # Slender copper-clad choir ridge turret (Dachreiter) at x = +26.5 m
    _taper(m, 26.5, 0.0, [(34.0, 1.25), (38.8, 1.15), (44.8, 0.10)], 6, 0.0, copper)
    if lod < 2:
        m.beam((26.5, 0.0, 44.5), (26.5, 0.0, 46.8), 0.12, gold, sides=4)


def build(m, lod: int):
    mats = {
        # Bernese grey-green/olive molasse sandstone calibrated for noon sun
        "stone": material("BernSandstone", (0.24, 0.23, 0.17), 0.88),
        "trim": material("BernSandstoneTrim", (0.29, 0.28, 0.21), 0.85),
        "plinth": material("BernPlinth", (0.15, 0.145, 0.11), 0.94),
        # Deep weathered Bernese clay-tile roof & patinated copper Dachreiter
        "roof": material("BernClayTile", (0.24, 0.085, 0.05), 0.78),
        "copper": material("BernVerdigrisCopper", (0.16, 0.28, 0.22), 0.56, metallic=0.30),
        "void": material("BernWindowVoid", (0.04, 0.04, 0.05), 0.85),
        "gold": material("BernGildedCross", (0.64, 0.50, 0.16), 0.34, metallic=0.80),
    }
    _build_west_front_and_tower(m, mats, lod)
    _build_nave_and_choir(m, mats, lod)


if __name__ == "__main__":
    export("bern-munster", SIZE, build)
