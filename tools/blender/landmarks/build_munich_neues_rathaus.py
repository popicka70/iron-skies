"""Neues Rathaus (New Town Hall), Munich — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Neo-Gothic municipal palace on the north side of Marienplatz by Georg von
Hauberrisser (built 1867-1909). Published dimensions: ~100 m Marienplatz south
facade, ~9,159 m2 footprint enclosing six courtyards (including the Prunkhof),
85 m central Rathausturm (Glockenspiel clock tower) topped by the gilded
Muenchner Kindl.

Mid-1944 state:
- Standing structurally intact following the 24/25 April 1944 RAF night raid on
  Munich's Altstadt (the heavier damage to the rear Landschaftstrasse wing and
  roof sections occurred later in Dec 1944 / Jan 1945; the 85 m Glockenspiel
  tower survived the war intact). A weathered dark emergency roof repair patch
  sits on the north-east Landschaftstrasse wing. Plain architectural exterior
  only; no flags or banners.

OSM anchor: relation/147095 in bayern-261201.osm.pbf (9,532.9 m2 outer ring,
oriented envelope 113.947 x 91.821 m, +X bearing 97.1363 deg ESE along
Marienplatz, -Y south Marienplatz facade with the Rathausturm projecting at
x = -22.5, y = -45.5).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_origin 529.34 m
MSL, footprint span 8.52 m from 522.53 to 531.05 m). Deep -12.0 m limestone
footings prevent any floating on the Marienplatz-to-Marienhof slope.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (113.947, 91.821)
BASE = -12.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _gable_roof_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable, *, hip=0.0):
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0 + hip, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (x1 - hip, ym, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    end_mat = mat_roof if hip > 0.5 else mat_gable
    m.add_faces(st, [(0, 2, 1), (3, 4, 5)], end_mat)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1), (1, 4, 3, 0)], mat_roof)


def _gable_roof_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable, *, hip=0.0):
    xm = 0.5 * (x0 + x1)
    verts = [
        (x0, y0, z_eave), (x1, y0, z_eave), (xm, y0 + hip, z_ridge),
        (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1 - hip, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    end_mat = mat_roof if hip > 0.5 else mat_gable
    m.add_faces(st, [(0, 1, 2), (3, 5, 4)], end_mat)
    m.add_faces(st, [(0, 2, 5, 3), (2, 1, 4, 5), (1, 0, 3, 4)], mat_roof)


def _pinnacle(m, cx, cy, z0, r, h, mat, lod):
    section(m, cx, cy, [
        (z0, r), (z0 + h * 0.42, r * 0.85), (z0 + h, 0.06),
    ], mat, (6, 4, 4)[lod], math.pi / 4.0)


def _clock_dial(m, cx, cy, cz, r, nx, ny, mat_dial, mat_dark, lod):
    tx, ty = -ny, nx
    n = (14, 8, 6)[lod]
    pts = [(cx + nx * 0.12 + tx * r * math.cos(math.tau * i / n),
            cy + ny * 0.12 + ty * r * math.cos(math.tau * i / n),
            cz + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], mat_dial)
    if lod < 2:
        r2 = r * 0.65
        pts2 = [(cx + nx * 0.18 + tx * r2 * math.cos(math.tau * i / n),
                 cy + ny * 0.18 + ty * r2 * math.cos(math.tau * i / n),
                 cz + r2 * math.sin(math.tau * i / n)) for i in range(n)]
        m.add(pts2, [tuple(range(n))], mat_dark)


def _window_band_y(m, x0, x1, y_wall, ny, z_tiers, spacing, w, h, mat_void, lod):
    """Rhythmic Neo-Gothic window bays along an X-running facade."""
    if lod == 2:
        return
    count = max(2, int((x1 - x0) / spacing))
    off = 0.08 * ny
    for z0 in z_tiers:
        for k in range(count):
            cx = x0 + (x1 - x0) * ((k + 0.5) / count)
            hw = w * 0.5
            pts = [
                (cx - hw, y_wall + off, z0), (cx + hw, y_wall + off, z0),
                (cx + hw, y_wall + off, z0 + h), (cx - hw, y_wall + off, z0 + h),
            ]
            m.add(pts, [(0, 1, 2, 3) if ny < 0 else (1, 0, 3, 2)], mat_void)


def _window_band_x(m, y0, y1, x_wall, nx, z_tiers, spacing, w, h, mat_void, lod):
    if lod == 2:
        return
    count = max(2, int((y1 - y0) / spacing))
    off = 0.08 * nx
    for z0 in z_tiers:
        for k in range(count):
            cy = y0 + (y1 - y0) * ((k + 0.5) / count)
            hw = w * 0.5
            pts = [
                (x_wall + off, cy - hw, z0), (x_wall + off, cy + hw, z0),
                (x_wall + off, cy + hw, z0 + h), (x_wall + off, cy - hw, z0 + h),
            ]
            m.add(pts, [(0, 1, 2, 3) if nx > 0 else (1, 0, 3, 2)], mat_void)


def _build_rathausturm(m, cx, cy, mats, lod):
    """Iconic 85 m Neo-Gothic Glockenspiel Clock Tower (ref_1.jpg)."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    copper = mats["copper"]
    gold = mats["gold"]
    void = mats["void"]

    hw = 6.2
    # Deep footing & main square Neo-Gothic tower shaft (z = BASE .. 54.0 m)
    _box(m, cx - hw - 0.3, cx + hw + 0.3, cy - hw - 0.3, cy + hw + 0.3, BASE, 3.0, dark_st)
    _box(m, cx - hw, cx + hw, cy - hw, cy + hw, 3.0, 54.0, stone)
    # Recessed grand pointed entry portal & lower windows on south Marienplatz tower base
    _window_band_y(m, cx - 3.2, cx + 3.2, cy - hw, -1, [0.4], 6.4, 3.8, 7.6, void, lod)
    _window_band_y(m, cx - 4.0, cx + 4.0, cy - hw, -1, [11.5, 16.5], 2.6, 1.4, 3.2, void, lod)

    # Projecting twin semi-octagonal front corner turret piers matching OSM pts 7..23 (y = -45.5)
    for sx in (-1, 1):
        section(m, cx + sx * 6.1, cy - 5.2, [(BASE, 1.35), (42.0, 1.25), (46.5, 0.12)], trim, (8, 6, 4)[lod])

    # Projecting Glockenspiel oriel bay on south Marienplatz face (z = 22.0 .. 37.5 m) + verdigris gable hood
    _box(m, cx - 3.6, cx + 3.6, cy - hw - 2.0, cy - hw + 0.4, 22.0, 35.5, trim)
    _box(m, cx - 2.6, cx + 2.6, cy - hw - 2.1, cy - hw - 1.8, 24.5, 33.8, void)
    _gable_roof_y(m, cx - 3.8, cx + 3.8, cy - hw - 2.3, cy - hw + 0.5, 35.4, 41.2, copper, trim)

    # Ornate projecting stone gallery cornices (z = 38.0, 53.5 m)
    _box(m, cx - hw - 0.65, cx + hw + 0.65, cy - hw - 0.65, cy + hw + 0.65, 37.6, 39.0, trim)
    _box(m, cx - hw - 0.85, cx + hw + 0.85, cy - hw - 0.85, cy + hw + 0.85, 53.2, 55.2, trim)

    # Four circular clock dials at z = 48.0 m + tall paired belfry lancets below (z = 40..46 m)
    for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        _clock_dial(m, cx + nx * hw, cy + ny * hw, 48.6, 2.05, nx, ny, mats["clock"], void, lod)
        if lod < 2:
            tx, ty = -ny, nx
            for du in (-2.0, 2.0):
                wx, wy = cx + nx * (hw + 0.08) + tx * du, cy + ny * (hw + 0.08) + ty * du
                pts = [
                    (wx - tx * 0.9, wy - ty * 0.9, 40.0), (wx + tx * 0.9, wy + ty * 0.9, 40.0),
                    (wx + tx * 0.9, wy + ty * 0.9, 45.6), (wx - tx * 0.9, wy - ty * 0.9, 45.6),
                ]
                m.add(pts, [(0, 1, 2, 3)], void)

    # Four corner pinnacle turrets flanking the upper octagon (z = 54.0 .. 67.5 m)
    for sx in (-1, 1):
        for sy in (-1, 1):
            _pinnacle(m, cx + sx * 5.2, cy + sy * 5.2, 54.0, 1.45, 13.5, trim, lod)

    # Octagonal upper Neo-Gothic belfry lantern stage (z = 54.5 .. 68.5 m)
    section(m, cx, cy, [(54.5, 4.45), (67.8, 4.15)], stone, 8, math.pi / 8.0)
    section(m, cx, cy, [(67.4, 4.55), (68.6, 4.55)], trim, 8, math.pi / 8.0)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa * 0.72, ca * 0.72
            wx, wy = cx + 4.18 * ca, cy + 4.18 * sa
            m.add([
                (wx - tx, wy - ty, 56.5), (wx + tx, wy + ty, 56.5),
                (wx + tx, wy + ty, 65.5), (wx - tx, wy - ty, 65.5),
            ], [(0, 1, 2, 3)], void)

    # Steep Neo-Gothic pinnacled stone spire (z = 68.4 .. 81.8 m) + gilded Muenchner Kindl to 85.0 m
    section(m, cx, cy, [
        (68.4, 3.85), (73.5, 2.35), (78.5, 1.15), (81.8, 0.30),
    ], trim, 8, math.pi / 8.0)
    if lod == 0:
        for k in range(4):
            a = k * math.pi * 0.5
            _pinnacle(m, cx + 3.4 * math.cos(a), cy + 3.4 * math.sin(a), 68.4, 0.75, 6.2, trim, lod)
    # Gilded finial & Muenchner Kindl silhouette (z = 81.6 .. 85.0 m)
    section(m, cx, cy, [
        (81.6, 0.24), (82.8, 0.45), (84.2, 0.32), (85.0, 0.08),
    ], gold, (8, 6, 4)[lod])


def build(m, lod):
    # Calibrated weathered warm grey-tan Bavarian Muschelkalk/limestone (ref_1.jpg:
    # distinctly warm grey-ochre, NEVER glaring white at noon!)
    mats = {
        "stone": material("RathausLimestone", (0.31, 0.28, 0.23), 0.90),
        "stone_dark": material("RathausBaseStone", (0.22, 0.20, 0.17), 0.93),
        "trim": material("RathausCarvedTrim", (0.38, 0.35, 0.29), 0.88),
        "slate": material("RathausDarkSlate", (0.14, 0.15, 0.17), 0.84),
        "slate_alt": material("RathausWeatheredSlate", (0.19, 0.17, 0.16), 0.88),
        "patch": material("RathausPatch1944", (0.11, 0.10, 0.09), 0.94),
        "copper": material("RathausCopperGreen", (0.12, 0.28, 0.21), 0.52, metallic=0.35),
        "clock": material("RathausClockDial", (0.64, 0.61, 0.54), 0.76),
        "gold": material("RathausGiltKindl", (0.76, 0.58, 0.18), 0.28, metallic=0.86),
        "court": material("RathausPrunkhofCobble", (0.18, 0.17, 0.15), 0.96),
        "void": material("RathausWindowVoid", (0.04, 0.04, 0.05), 0.85),
    }
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    slate = mats["slate"]
    void = mats["void"]

    # --- 1. Enclosed Interior Courtyard Cobble Base (sunk inside the 4 wings, no exterior apron) ---
    _box(m, -48.0, 44.0, -38.0, 40.0, BASE, 0.0, mats["court"])

    # --- 2. Four Main Neo-Gothic Perimeter Wings + Interior Cross-Wings (Separate Pitched Roofs!) ---
    # South Marienplatz Grand Wing (x = -52.5..+48.0, y = -43.3..-27.5, eave 22.8 m, ridge 31.2 m)
    _box(m, -52.5, 48.0, -43.3, -27.5, BASE, 3.0, dark_st)
    _box(m, -52.5, 48.0, -43.3, -27.5, 3.0, 22.8, stone)
    _box(m, -52.8, 48.3, -43.7, -27.2, 22.4, 23.4, trim)
    _gable_roof_x(m, -52.6, 48.1, -43.5, -27.3, 22.8, 31.4, slate, stone, hip=3.0)
    # Ground-floor pointed arcade recesses + 3 storeys of Gothic windows along Marienplatz
    _window_band_y(m, -50.0, -29.5, -43.3, -1, [1.0], 4.8, 2.8, 5.2, void, lod)
    _window_band_y(m, -50.0, -29.5, -43.3, -1, [8.6, 13.8, 18.2], 4.4, 1.8, 3.2, void, lod)
    _window_band_y(m, -15.0, 46.5, -43.3, -1, [1.0], 4.8, 2.8, 5.2, void, lod)
    _window_band_y(m, -15.0, 46.5, -43.3, -1, [8.6, 13.8, 18.2], 4.4, 1.8, 3.2, void, lod)

    # North Landschaftstrasse Wing (x = -56.8..+56.5, y = +30.5..+45.9, eave 22.0 m, ridge 30.2 m)
    _box(m, -56.8, 56.5, 30.5, 45.9, BASE, 22.0, stone)
    _box(m, -57.0, 56.7, 30.2, 46.1, 21.6, 22.5, trim)
    _gable_roof_x(m, -56.9, 56.6, 30.3, 46.0, 22.0, 30.2, slate, stone, hip=3.0)
    _window_band_y(m, -54.0, 54.0, 45.9, 1, [6.5, 11.8, 16.8], 4.8, 1.8, 3.2, void, lod)
    # Subtle mid-1944 wartime repair patch on NE Landschaftstrasse roof slope (post-Apr 1944 raid)
    if lod < 2:
        m.add([
            (22.0, 38.8, 29.8), (42.0, 38.8, 29.8),
            (42.0, 44.6, 23.8), (22.0, 44.6, 23.8),
        ], [(0, 1, 2, 3)], mats["patch"])

    # West Weinstrasse Wing (following slight OSM taper: x = -56.9..-40.0 north, -53.2..-38.5 south)
    _box(m, -56.6, -40.5, -10.0, 31.0, BASE, 22.2, stone)
    _gable_roof_y(m, -56.8, -40.3, -10.0, 31.2, 22.2, 30.4, slate, stone)
    _box(m, -53.8, -39.0, -30.0, -9.5, BASE, 22.2, stone)
    _gable_roof_y(m, -54.0, -38.8, -30.2, -9.5, 22.2, 30.4, slate, stone)
    _window_band_x(m, -36.0, 40.0, -56.6, -1, [6.5, 11.8, 16.8], 5.2, 1.8, 3.2, void, lod)

    # East Dienerstrasse Wing (stepped matching OSM pts 30..40: x = +35..+48.5 south, +39..+54.8 north)
    _box(m, 34.5, 48.2, -28.0, 2.0, BASE, 22.2, stone)
    _gable_roof_y(m, 34.3, 48.4, -28.0, 2.2, 22.2, 30.4, slate, stone)
    _box(m, 37.5, 53.8, 1.5, 31.0, BASE, 22.2, stone)
    _gable_roof_y(m, 37.3, 54.0, 1.5, 31.2, 22.2, 30.4, slate, stone)
    _window_band_x(m, -26.0, 1.0, 48.2, 1, [6.5, 11.8, 16.8], 5.0, 1.8, 3.2, void, lod)
    _window_band_x(m, 3.0, 30.0, 53.8, 1, [6.5, 11.8, 16.8], 5.0, 1.8, 3.2, void, lod)

    # Interior Courtyard Cross-Wings (dividing the 6 courtyards — each with its own steep pitched roof!)
    # Central N-S cross-wing (separating West Prunkhof from East courtyards)
    _box(m, -10.5, 2.5, -28.0, 31.0, BASE, 21.2, stone)
    _gable_roof_y(m, -10.7, 2.7, -28.2, 31.2, 21.2, 28.8, mats["slate_alt"], stone)
    # East-West middle divider cross-wing
    _box(m, -41.0, 38.0, -2.5, 9.5, BASE, 20.6, stone)
    _gable_roof_x(m, -41.2, 38.2, -2.7, 9.7, 20.6, 28.0, mats["slate_alt"], stone)

    # --- 3. Iconic 85 m Glockenspiel Tower (Rathausturm at x = -22.5, y = -39.5) ---
    _build_rathausturm(m, -22.5, -39.5, mats, lod)

    # --- 4. East Central Marienplatz Grand Neo-Gothic Gable & Twin Needle Turrets (ref_1.jpg!) ---
    # Grand triangular Neo-Gothic stepped gable bay at x = +12.5..+31.5, y = -43.3
    gx0, gx1 = 12.5, 31.5
    gxm = 0.5 * (gx0 + gx1)
    _box(m, gx0, gx1, -44.2, -42.5, BASE, 23.2, trim)
    # Rich Neo-Gothic arcade + 3 tiers of tall traceried windows + upper gable blind tracery (ref_1.jpg)
    _window_band_y(m, gx0 + 1.2, gx1 - 1.2, -44.2, -1, [0.8], 4.2, 2.8, 5.6, void, lod)
    _window_band_y(m, gx0 + 1.2, gx1 - 1.2, -44.2, -1, [8.5, 14.5], 4.2, 2.5, 4.4, void, lod)
    _window_band_y(m, gx0 + 3.5, gx1 - 3.5, -44.2, -1, [20.5], 4.0, 2.2, 4.2, void, lod)
    _window_band_y(m, gx0 + 6.0, gx1 - 6.0, -44.2, -1, [26.2], 3.5, 1.8, 3.8, void, lod)
    # Horizontal Neo-Gothic balustrade & cornice bands across the grand bay
    for bz in (7.4, 13.6, 19.6, 22.8):
        _box(m, gx0 - 0.25, gx1 + 0.25, -44.65, -43.8, bz, bz + 0.65, stone)
    # Steep triangular gable wall rising to z = 38.5 m with crowning central spirelet
    g_pts = [
        (gx0, -44.2, 23.0), (gx1, -44.2, 23.0), (gxm, -44.2, 38.5),
        (gx0, -42.0, 23.0), (gx1, -42.0, 23.0), (gxm, -42.0, 38.5),
    ]
    m.add(g_pts, [(0, 1, 2), (4, 3, 5), (0, 2, 5, 3), (1, 4, 5, 2)], trim)
    _gable_roof_y(m, gx0, gx1, -43.5, -32.0, 23.0, 34.5, slate, trim)
    # Pinnacles stepping up the central gable (ref_1.jpg)
    if lod < 2:
        for dx, pz, ph in ((-6.0, 28.5, 6.2), (-2.5, 33.8, 7.5), (0.0, 38.2, 6.8), (2.5, 33.8, 7.5), (6.0, 28.5, 6.2)):
            _pinnacle(m, gxm + dx, -43.6, pz, 0.55, ph, trim, lod)

    # Twin slender dark-slate/copper needle turrets flanking the grand gable (ref_1.jpg: ~48.5 m!)
    for tx in (gx0 - 0.5, gx1 + 0.5):
        section(m, tx, -43.5, [(0.0, 2.2), (28.5, 2.0)], trim, (8, 6, 4)[lod])
        section(m, tx, -43.5, [(28.5, 2.25), (36.5, 1.25), (48.5, 0.08)], slate, (8, 6, 4)[lod])

    # --- 5. Wurmeck Corner Turret (SW corner x = -52.5, y = -41.5) & NE Corner Turret ---
    section(m, -52.4, -41.5, [(BASE, 3.0), (26.5, 2.7)], trim, (12, 8, 6)[lod])
    section(m, -52.4, -41.5, [(26.4, 3.05), (33.0, 1.55), (42.5, 0.08)], mats["copper"], (12, 8, 6)[lod])
    # Secondary corner turrets on NE and NW corners
    for cx, cy in ((54.2, 43.8), (-54.8, 43.8)):
        section(m, cx, cy, [(BASE, 2.4), (24.5, 2.2)], trim, (8, 6, 4)[lod])
        section(m, cx, cy, [(24.4, 2.5), (35.5, 0.08)], slate, (8, 6, 4)[lod])

    # Decorative roofline gables/dormers along Marienplatz (LOD0)
    if lod == 0:
        for dx in (-44.0, -36.0, -6.0, 3.0, 40.0):
            _pinnacle(m, dx, -43.4, 23.0, 0.85, 6.5, trim, lod)


export("munich-neues-rathaus", SIZE, build, grade=(0.0, -35.0))
