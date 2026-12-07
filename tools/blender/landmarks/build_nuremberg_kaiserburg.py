"""Imperial Castle (Kaiserburg), Nuremberg — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Medieval imperial castle complex perched on the sandstone Burgberg crag north
of Nuremberg's Altstadt: western Imperial Core (Palas, Kemenate, Kaiserkapelle,
Heidenturm 35 m, Kastellanhaus), central Freiung and Vorhof (Sinwellturm ~41 m
cylindrical keep, Tiefer Brunnen, Finanzstadel, Himmelsstallung, Hasenburg,
Burgamtsmannhaus, Walburgiskapelle), and eastern Burggrafenburg/Imperial Stables
(Fuenfeckturm 44 m, 1495 Kaiserstallung, 1377 Luginsland watchtower).

Mid-1944 state:
- Standing intact prior to the autumn 1944 raids and the devastating 2 January
  1945 RAF firestorm that gutted the Palas and Imperial Core (leaving Sinwell
  Tower and the Double Chapel standing). Plain architectural exterior only;
  no flags or regime insignia.

Placement:
- Manual ridge frame (49.457909 N, 11.076648 E, heading 71.58 deg ENE,
  262.0 x 98.0 m) unifying all 15 surveyed OSM building footprints from
  bayern-261201.osm.pbf (ways 32113831, 32113829, 32125633, 32112921, 32112923,
  32113834, 32112919, 23448852, 32113837, 81521646, 32240479, 137276710,
  138142239, 32112127, 32112126) in one coordinate frame.

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_centre 349.45 m
MSL, ridge relief spanning -10.3 m to +0.8 m across the 15 buildings). Every
wing is seated at its surveyed local terrain elevation dH with battered
Franconian Keuper sandstone retaining walls descending to BASE = -24.0 m so no
wing floats or buries on the Burgberg crag.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (262.0, 98.0)
BASE = -24.0


def _rot_pt(cx, cy, lx, ly, ang_deg):
    r = math.radians(ang_deg)
    ca, sa = math.cos(r), math.sin(r)
    return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca)


def _rot_box(m, cx, cy, length, width, z0, z1, ang_deg, mat):
    hl, hw = length * 0.5, width * 0.5
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    lo = [(*_rot_pt(cx, cy, lx, ly, ang_deg), z0) for lx, ly in corners]
    hi = [(*_rot_pt(cx, cy, lx, ly, ang_deg), z1) for lx, ly in corners]
    m.prism(lo, hi, mat)


def _rot_gable_wing(m, cx, cy, length, width, z_base, z_eave, z_ridge, ang_deg,
                    mat_wall, mat_roof, mat_gable=None, *, hip=0.0,
                    mat_void=None, lod=0, windows=True):
    """Oriented castle wing with separate walls, deep footing, and steep pitched roof."""
    mat_gable = mat_gable or mat_wall
    _rot_box(m, cx, cy, length, width, BASE, z_base + 1.2, ang_deg, mat_wall)
    _rot_box(m, cx, cy, length, width, z_base + 1.2, z_eave, ang_deg, mat_wall)

    # Steep pitched roof overhanging slightly (0.45 m)
    hl = length * 0.5 + 0.45
    hw = width * 0.5 + 0.45
    hr = max(0.2, hl - hip)
    p00 = (*_rot_pt(cx, cy, -hl, -hw, ang_deg), z_eave)
    p01 = (*_rot_pt(cx, cy, -hl, hw, ang_deg), z_eave)
    p0r = (*_rot_pt(cx, cy, -hr, 0.0, ang_deg), z_ridge)
    p10 = (*_rot_pt(cx, cy, hl, -hw, ang_deg), z_eave)
    p11 = (*_rot_pt(cx, cy, hl, hw, ang_deg), z_eave)
    p1r = (*_rot_pt(cx, cy, hr, 0.0, ang_deg), z_ridge)
    st = len(m.verts)
    m.verts.extend([p00, p01, p0r, p10, p11, p1r])
    end_mat = mat_roof if hip > 0.5 else mat_gable
    m.add_faces(st, [(0, 2, 1), (3, 4, 5)], end_mat)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1), (1, 4, 3, 0)], mat_roof)

    # Rhythmic window openings along both long walls
    if windows and mat_void is not None and lod < 2:
        n_win = max(2, int(length // 5.2))
        wall_h = z_eave - z_base
        tiers = [z_eave - 3.6] if wall_h < 9.5 else [z_eave - 3.6, z_eave - 7.8]
        r = math.radians(ang_deg)
        ca, sa = math.cos(r), math.sin(r)
        for tz in tiers:
            if tz < z_base + 1.5:
                continue
            for side in (-1, 1):
                nx, ny = -sa * side, ca * side
                tx, ty = ca, sa
                for k in range(n_win):
                    u = -length * 0.40 + length * 0.80 * ((k + 0.5) / n_win)
                    wx, wy = _rot_pt(cx, cy, u, side * (width * 0.5 + 0.06), ang_deg)
                    ww, wh = 0.85, 2.1
                    m.add([
                        (wx - tx * ww, wy - ty * ww, tz),
                        (wx + tx * ww, wy + ty * ww, tz),
                        (wx + tx * ww, wy + ty * ww, tz + wh),
                        (wx - tx * ww, wy - ty * ww, tz + wh),
                    ], [(0, 1, 2, 3) if side < 0 else (1, 0, 3, 2)], mat_void)


def _rot_pyramid_roof(m, cx, cy, length, width, z_eave, z_apex, ang_deg, mat_roof):
    hl, hw = length * 0.5 + 0.45, width * 0.5 + 0.45
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    pts = [(*_rot_pt(cx, cy, lx, ly, ang_deg), z_eave) for lx, ly in corners]
    pts.append((cx, cy, z_apex))
    st = len(m.verts)
    m.verts.extend(pts)
    m.add_faces(st, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (3, 2, 1, 0)], mat_roof)


def _curtain_wall(m, pts_xy, z_top, thickness, mat_wall, mat_cap):
    """Continuous battered Franconian sandstone bastion/curtain wall down to BASE."""
    for (x0, y0), (x1, y1) in zip(pts_xy, pts_xy[1:]):
        dx, dy = x1 - x0, y1 - y0
        seg = math.hypot(dx, dy)
        if seg < 0.5:
            continue
        ang = math.degrees(math.atan2(dy, dx))
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        _rot_box(m, cx, cy, seg + thickness * 0.6, thickness, BASE, z_top, ang, mat_wall)
        _rot_box(m, cx, cy, seg + thickness * 0.7, thickness + 0.55, z_top, z_top + 0.75, ang, mat_cap)


def _build_sinwellturm(m, cx, cy, z0, mats, lod):
    """Iconic 13th-c. cylindrical Sinwell Tower (~41 m above bastion; ref_1.jpg & ref_7.jpg)."""
    n_c = (24, 16, 10)[lod]
    # Massive circular sandstone base bastion + rusticated cylindrical shaft (z0..z0+24.5 m)
    section(m, cx, cy, [
        (BASE, 6.2), (z0, 5.8), (z0 + 2.5, 5.2), (z0 + 21.5, 4.95),
    ], mats["sandstone_dark"], n_c)
    # Corbelled stone ring transition (ref_7.jpg: stepped circular corbelling)
    section(m, cx, cy, [
        (z0 + 21.5, 4.95), (z0 + 23.0, 5.35), (z0 + 24.4, 5.80), (z0 + 25.0, 5.95),
    ], mats["sandstone"], n_c)
    # Overhanging Renaissance blue-grey/slate watch storey with small square windows (ref_7.jpg)
    section(m, cx, cy, [
        (z0 + 25.0, 5.90), (z0 + 28.4, 5.90),
    ], mats["slate_blue"], n_c)
    if lod < 2:
        for k in range(10):
            ang = math.tau * k / 10
            ca, sa = math.cos(ang), math.sin(ang)
            tx, ty = -sa * 0.55, ca * 0.55
            wx, wy = cx + 5.98 * ca, cy + 5.98 * sa
            m.add([
                (wx - tx, wy - ty, z0 + 26.1), (wx + tx, wy + ty, z0 + 26.1),
                (wx + tx, wy + ty, z0 + 27.6), (wx - tx, wy - ty, z0 + 27.6),
            ], [(0, 1, 2, 3)], mats["void"])
    # Flaring conical-bell red clay-tile roof skirt (z0+28.3..z0+32.6 m)
    section(m, cx, cy, [
        (z0 + 28.3, 6.65), (z0 + 29.8, 5.45), (z0 + 31.6, 3.85), (z0 + 32.8, 2.95),
    ], mats["tile"], n_c)
    # Octagonal verdigris copper lantern turret (ref_7.jpg: z0+32.6..z0+35.4 m)
    section(m, cx, cy, [
        (z0 + 32.6, 2.85), (z0 + 35.4, 2.85),
    ], mats["copper"], 8, math.pi / 8.0)
    if lod < 2:
        for k in range(8):
            ang = math.tau * k / 8
            ca, sa = math.cos(ang), math.sin(ang)
            tx, ty = -sa * 0.42, ca * 0.42
            wx, wy = cx + 2.75 * ca, cy + 2.75 * sa
            m.add([
                (wx - tx, wy - ty, z0 + 33.4), (wx + tx, wy + ty, z0 + 33.4),
                (wx + tx, wy + ty, z0 + 34.6), (wx - tx, wy - ty, z0 + 34.6),
            ], [(0, 1, 2, 3)], mats["void"])
    # Upper flaring conical red clay-tile spire (z0+35.3..z0+40.2 m) + copper finial rod to z0+42.2 m
    section(m, cx, cy, [
        (z0 + 35.3, 3.50), (z0 + 37.4, 1.95), (z0 + 40.2, 0.20),
    ], mats["tile"], n_c)
    section(m, cx, cy, [
        (z0 + 40.0, 0.14), (z0 + 41.1, 0.34), (z0 + 42.4, 0.05),
    ], mats["copper"], (8, 6, 4)[lod])


def build(m, lod):
    # Calibrated Franconian Keuper sandstone (warm rose-brown/grey-brown ashlar per ref_3.jpg & ref_7.jpg)
    mats = {
        "sandstone": material("KaiserburgSandstone", (0.31, 0.23, 0.18), 0.90),
        "sandstone_dark": material("KaiserburgRusticated", (0.22, 0.17, 0.14), 0.93),
        "brick": material("KaiserburgTowerBrick", (0.27, 0.09, 0.035), 0.90),
        "plaster": material("KaiserburgGablePlaster", (0.50, 0.44, 0.36), 0.90),
        "half_timber": material("KaiserburgTimberWall", (0.40, 0.33, 0.26), 0.90),
        "tile": material("KaiserburgClayTile", (0.35, 0.085, 0.025), 0.86),
        "tile_dark": material("KaiserburgWeatheredTile", (0.24, 0.06, 0.02), 0.88),
        "slate_blue": material("SinwellWatchStorey", (0.24, 0.27, 0.32), 0.84),
        "copper": material("SinwellCopperLantern", (0.17, 0.36, 0.28), 0.52, metallic=0.35),
        "courtyard": material("KaiserburgCobbleCourt", (0.19, 0.17, 0.14), 0.96),
        "void": material("KaiserburgWindowVoid", (0.04, 0.04, 0.05), 0.85),
    }

    # --- 1. Fortified Burgberg Sandstone Bastion Ramparts & Courtyard Terraces ---
    # Inner Burghof & Freiung bastion wall circuit (south cliff face + west Kemenate bastion + east wall)
    south_wall = [
        (-127.0, 12.0), (-118.0, -4.0), (-95.0, -16.0), (-68.0, -24.0),
        (-54.0, -41.5), (-11.0, -45.0), (14.0, -29.0), (40.0, -16.5),
        (56.0, 8.0), (125.0, 14.0), (127.0, 42.0), (54.0, 44.0),
        (18.0, 41.0), (-6.0, 40.0), (-30.0, 34.0), (-82.0, 44.0),
        (-125.0, 44.0), (-127.0, 12.0),
    ]
    _curtain_wall(m, south_wall, 1.8, 3.6, mats["sandstone_dark"], mats["sandstone"])

    # Terrain-toned dark cobble-earth terrace decks ONLY inside the real courtyards
    # (Burghof west at dH=-5.5, Vorhof central at dH=-1.8, East terrace at dH=-6.5)
    m.prism(
        [(-122, 2, BASE), (-56, -15, BASE), (-56, 35, BASE), (-122, 41, BASE)],
        [(-122, 2, -5.2), (-56, -15, -5.2), (-56, 35, -5.2), (-122, 41, -5.2)],
        mats["courtyard"],
    )
    m.prism(
        [(-56, -38, BASE), (36, -16, BASE), (36, 34, BASE), (-56, 28, BASE)],
        [(-56, -38, -2.0), (36, -16, -2.0), (36, 34, -2.0), (-56, 28, -2.0)],
        mats["courtyard"],
    )
    m.prism(
        [(36, 6, BASE), (124, 15, BASE), (124, 41, BASE), (36, 41, BASE)],
        [(36, 6, -6.4), (124, 15, -6.4), (124, 41, -6.4), (36, 41, -6.4)],
        mats["courtyard"],
    )

    # --- 2. Western Imperial Core (Kemenate, Palas, Kastellanhaus, Kaiserkapelle, Heidenturm) ---
    # Kemenate (way/32113831: cx=-108.4, cy=28.8, L-shaped imperial wing with 2 distinct pitched blocks)
    _rot_gable_wing(m, -113.0, 29.0, 30.5, 14.5, -8.5, 7.5, 16.5, 42.8,
                    mats["sandstone"], mats["tile"], mats["plaster"], mat_void=mats["void"], lod=lod)
    _rot_gable_wing(m, -101.5, 22.5, 22.0, 13.0, -8.2, 6.8, 15.0, 132.8,
                    mats["sandstone"], mats["tile_dark"], mats["plaster"], mat_void=mats["void"], lod=lod)

    # Palas (way/32113829: cx=-93.24, cy=4.36, 30.8x20.6 m, ang=153.6 deg — ref_3.jpg: red-brown sandstone + cream gables)
    _rot_gable_wing(m, -93.24, 4.36, 30.8, 17.5, -7.8, 10.2, 20.4, 153.6,
                    mats["sandstone"], mats["tile"], mats["plaster"], mat_void=mats["void"], lod=lod)
    # Palas corner stair turret (ref_3.jpg: slender sandstone & brick stair turret with conical tile spire)
    section(m, -106.5, 10.8, [(BASE, 2.4), (10.5, 2.3), (12.8, 2.2)], mats["brick"], (10, 8, 6)[lod])
    section(m, -106.5, 10.8, [(12.7, 2.55), (19.5, 0.12)], mats["tile"], (10, 8, 6)[lod])

    # Kastellanhaus (way/32125633: cx=-66.32, cy=18.23, 27.8x16.4 m, ang=67.5 deg)
    _rot_gable_wing(m, -66.32, 18.23, 27.8, 15.5, -0.5, 11.2, 19.8, 67.5,
                    mats["sandstone"], mats["tile"], mats["plaster"], mat_void=mats["void"], lod=lod)

    # Kaiserkapelle (Imperial Double Chapel, way/32112921: cx=-76.64, cy=-9.68, 13.8x11.5 m)
    _rot_gable_wing(m, -76.64, -9.68, 14.5, 11.5, -7.8, 8.8, 16.2, 169.7,
                    mats["sandstone"], mats["tile_dark"], mats["sandstone"], mat_void=mats["void"], lod=lod)

    # Heidenturm (Heathen Tower, way/32112923: cx=-66.43, cy=-11.56, 8.2x8.2 m, height 35 m — ref_7.jpg!)
    # Lower sandstone + upper dark brick shaft + steep pyramidal clay-tile roof + plain lightning rod (no flag)
    _rot_box(m, -66.43, -11.56, 8.5, 8.3, BASE, 9.5, 75.7, mats["sandstone"])
    _rot_box(m, -66.43, -11.56, 8.2, 8.0, 9.5, 22.8, 75.7, mats["brick"])
    _rot_box(m, -66.43, -11.56, 8.6, 8.4, 18.8, 19.6, 75.7, mats["sandstone_dark"])
    _rot_pyramid_roof(m, -66.43, -11.56, 8.4, 8.2, 22.8, 30.2, 75.7, mats["tile"])
    m.beam((-66.43, -11.56, 30.0), (-66.43, -11.56, 34.5), 0.14, mats["sandstone_dark"], sides=4)

    # --- 3. Central Freiung & Vorhof (Sinwellturm, Tiefer Brunnen, Finanzstadel, Himmelsstallung, etc.) ---
    # Sinwellturm (way/23448852: cx=-8.06, cy=-13.37, dH=-2.51 — towering cylindrical keep!)
    _build_sinwellturm(m, -8.06, -13.37, -2.5, mats, lod)

    # Tiefer Brunnen (Deep Well house, way/32113834: cx=-36.93, cy=-2.11, 14.0x7.3 m)
    _rot_gable_wing(m, -36.93, -2.11, 14.0, 7.3, -2.0, 4.2, 10.4, 163.4,
                    mats["half_timber"], mats["tile"], mats["plaster"], mat_void=mats["void"], lod=lod)

    # Himmelsstallung (way/32112919: cx=-36.59, cy=-30.93, 32.4x8.8 m)
    _rot_gable_wing(m, -36.59, -30.93, 32.4, 8.8, -8.8, 3.2, 9.6, 158.5,
                    mats["sandstone"], mats["tile_dark"], mats["plaster"], mat_void=mats["void"], lod=lod)

    # Hasenburg (way/81521646: cx=-16.70, cy=-36.33, 13.3x8.6 m)
    _rot_gable_wing(m, -16.70, -36.33, 13.3, 8.6, -9.2, 2.8, 9.4, 68.5,
                    mats["sandstone"], mats["tile"], mats["plaster"], mat_void=mats["void"], lod=lod)

    # Finanzstadel (way/32113837: cx=-8.46, cy=4.73, 22.7x15.0 m, dH=+0.83)
    _rot_gable_wing(m, -8.46, 4.73, 22.7, 14.5, 0.6, 10.5, 19.0, 73.6,
                    mats["sandstone"], mats["tile_dark"], mats["plaster"], hip=3.0, mat_void=mats["void"], lod=lod)

    # Burgamtsmannhaus (way/32240479: cx=+5.60, cy=+24.01, 27.9x20.6 m, dH=-2.45)
    _rot_gable_wing(m, 5.60, 24.01, 27.9, 17.5, -2.5, 8.8, 17.2, 90.4,
                    mats["half_timber"], mats["tile"], mats["plaster"], hip=2.5, mat_void=mats["void"], lod=lod)

    # Walburgiskapelle (way/137276710: cx=+26.99, cy=-11.51, 20.7x9.6 m, dH=-3.89)
    _rot_gable_wing(m, 26.99, -11.51, 20.7, 9.6, -3.8, 7.2, 14.0, 120.9,
                    mats["sandstone"], mats["tile"], mats["sandstone"], hip=2.5, mat_void=mats["void"], lod=lod)

    # --- 4. Eastern Burggrafenburg & Imperial Stables (Fuenfeckturm, Kaiserstallung, Luginsland) ---
    # Fuenfeckturm (Pentagonal Tower, way/138142239: cx=+62.56, cy=+32.94, dH=-6.87, height ~36-44 m from base!)
    _rot_box(m, 62.56, 32.94, 13.8, 12.6, BASE, 14.0, 149.9, mats["sandstone_dark"])
    # Half-timbered upper storey overhanging slightly
    _rot_box(m, 62.56, 32.94, 14.4, 13.2, 14.0, 20.2, 149.9, mats["half_timber"])
    _rot_pyramid_roof(m, 62.56, 32.94, 14.8, 13.6, 20.2, 31.8, 149.9, mats["tile"])

    # Kaiserstallung (1495 Imperial Stables/Granary, way/32112127: cx=+90.85, cy=+27.91, 53.4x23.0 m, ang=12.8 deg!)
    # Monumental Franconian granary hall with huge steep clay-tile gable roof
    _rot_gable_wing(m, 90.85, 27.91, 53.4, 22.0, -6.2, 8.8, 23.6, 12.8,
                    mats["sandstone"], mats["tile"], mats["plaster"], mat_void=mats["void"], lod=lod)
    # Characteristic rows of roof dormers on Kaiserstallung
    if lod == 0:
        for u in (-18.0, -9.0, 0.0, 9.0, 18.0):
            for sgn in (-1, 1):
                dx, dy = _rot_pt(90.85, 27.91, u, sgn * 6.5, 12.8)
                _rot_box(m, dx, dy, 2.2, 2.2, 12.6, 15.2, 12.8, mats["tile_dark"])

    # Luginsland (1377 tall watchtower at east end, way/32112126: cx=+121.46, cy=+34.20, 10.2x10.1 m, dH=-10.28!)
    _rot_box(m, 121.46, 34.20, 10.2, 10.0, BASE, 18.5, 6.5, mats["sandstone"])
    _rot_box(m, 121.46, 34.20, 10.8, 10.6, 18.5, 23.5, 6.5, mats["sandstone_dark"])
    _rot_pyramid_roof(m, 121.46, 34.20, 11.2, 11.0, 23.5, 34.0, 6.5, mats["tile"])
    # 4 iconic corner bartizan spirelets on Luginsland
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                bx, by = _rot_pt(121.46, 34.20, sx * 5.2, sy * 5.1, 6.5)
                section(m, bx, by, [(18.2, 1.15), (23.2, 1.15)], mats["sandstone"], 6)
                section(m, bx, by, [(23.2, 1.35), (27.8, 0.08)], mats["tile"], 6)


export("nuremberg-kaiserburg", SIZE, build, grade=(0.0, 0.0))
