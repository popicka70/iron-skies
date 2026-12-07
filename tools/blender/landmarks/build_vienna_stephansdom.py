"""St. Stephen's Cathedral (Stephansdom), Vienna — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Gothic-Romanesque metropolitan cathedral of Vienna in weathered St. Margarethen
limestone (13th-c. Romanesque west front with Riesentor and twin 65 m
Heidentuerme, 14th-c. Albertine Hall Choir, monumental 60 m steep mosaic glazed-
tile nave roof with side gables, 136.7 m Gothic South Tower 'Steffl' completed
1433, and unfinished 68.3 m North Tower capped with a 1578 green copper
Renaissance cupola). Published dimensions: ~107 m length, ~70 m across towers
(~39 m nave width), 136.7 m south spire, 68.3 m north cupola, 60.0 m nave roof
ridge.

Mid-1944 state:
- Standing completely intact in mid-1944 (the cathedral escaped earlier 1944
  air raids; the catastrophic roof fire that destroyed the medieval timber roof
  truss and shattered the Pummerin bell occurred on 11-12 April 1945 during the
  Battle of Vienna). Weathered pre-cleaning soot-toned Viennese limestone with
  its unmistakable zigzag patterned glazed-tile roof (230,000 tiles modelled
  directly as geometric chevron bands, zero textures).

OSM anchor: way/212496461 in austria-261201.osm.pbf (5,830.8 m2, oriented
envelope 112.119 x 73.240 m, +X bearing 110.3697 deg ESE toward the triple-
apsed Albertine east choir, -X WNW Romanesque west front, -Y Steffl 136.7 m
south tower, +Y 68.3 m north tower).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_origin 178.82 m
MSL, local urban DSM span 14.44 m from 176.01 to 190.45 m). Deep -16.0 m stone
footings keep every buttress grounded without lifting the nave onto the DSM
bump at the west corner.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (112.119, 73.240)
BASE = -16.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _pointed_lancet(m, cx, cy, z0, w, h, nx, ny, mat_void, mat_trim, lod):
    tx, ty = -ny, nx
    hw = w * 0.5
    spring = z0 + h * 0.75
    off = 0.08
    pts = [
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring),
        (cx + tx * hw * 0.52 + nx * off, cy + ty * hw * 0.52 + ny * off, z0 + h * 0.90),
        (cx + nx * off, cy + ny * off, z0 + h),
        (cx - tx * hw * 0.52 + nx * off, cy - ty * hw * 0.52 + ny * off, z0 + h * 0.90),
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring),
    ]
    m.add(pts, [(0, 1, 2, 3, 4, 5, 6)], mat_void)
    if lod == 0:
        m.beam((cx + nx * 0.13, cy + ny * 0.13, z0),
               (cx + nx * 0.13, cy + ny * 0.13, z0 + h * 0.93), 0.14, mat_trim, sides=4)


def _pinnacle(m, cx, cy, z0, r, h, mat, lod):
    section(m, cx, cy, [
        (z0, r), (z0 + h * 0.35, r * 0.84), (z0 + h, 0.06),
    ], mat, (6, 4, 4)[lod], math.pi / 4.0)


def _add_mosaic_gable_roof(m, x0, x1, y0, y1, z_eave, z_ridge, mats, lod, *,
                           hip_east=0.0, bands=6, waves=6):
    """Steep Stephansdom roof with geometric zigzag chevron mosaic glazed-tile bands."""
    ym = 0.5 * (y0 + y1)
    xr1 = x1 - hip_east
    # Solid gable end walls & structural roof shell
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (xr1, ym, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1)], mats["stone"])
    m.add_faces(st, [(3, 4, 5)], mats["tile_dark"] if hip_east > 0.5 else mats["stone"])
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1), (1, 4, 3, 0)], mats["tile_dark"])

    # Zigzag glazed-tile chevron mosaic overlay on both north & south slopes (LOD0 & LOD1)
    if lod == 2:
        return
    palette = [mats["tile_green"], mats["tile_gold"], mats["tile_cream"], mats["tile_green"],
               mats["tile_dark"], mats["tile_cream"]]
    n_w = waves if lod == 0 else max(3, waves // 2)
    n_b = bands if lod == 0 else max(3, bands // 2)
    x_len = xr1 - x0 - 1.2
    xs = [x0 + 0.6 + x_len * (i / (2 * n_w)) for i in range(2 * n_w + 1)]
    amp = 0.085  # zigzag amplitude in slope-t parameter

    for side in (-1, 1):
        y_edge = y0 if side < 0 else y1
        # Outward slope normal for tiny +0.10 m offset preventing z-fighting
        dy = ym - y_edge
        dz = z_ridge - z_eave
        ln = math.hypot(dy, dz)
        ny_o = (-dz / ln) * (1.0 if side < 0 else -1.0)
        nz_o = abs(dy) / ln
        off = 0.11

        for b in range(n_b):
            t0 = 0.05 + 0.88 * (b / n_b)
            t1 = 0.05 + 0.88 * ((b + 0.62) / n_b)
            bmat = palette[b % len(palette)]
            for i in range(2 * n_w):
                xa, xb = xs[i], xs[i + 1]
                da = amp if (i % 2 == 0) else -amp
                db = amp if ((i + 1) % 2 == 0) else -amp
                ta0 = max(0.01, min(0.98, t0 + da))
                ta1 = max(0.02, min(0.99, t1 + da))
                tb0 = max(0.01, min(0.98, t0 + db))
                tb1 = max(0.02, min(0.99, t1 + db))

                def pt(x, t):
                    yy = y_edge + (ym - y_edge) * t + ny_o * off
                    zz = z_eave + (z_ridge - z_eave) * t + nz_o * off
                    return (x, yy, zz)

                quad = [pt(xa, ta0), pt(xb, tb0), pt(xb, tb1), pt(xa, ta1)]
                m.add(quad, [(0, 1, 2, 3) if side < 0 else (1, 0, 3, 2)], bmat)


def _build_steffl(m, cx, cy, mats, lod):
    """Iconic 136.7 m Gothic South Tower ('Steffl', 1359-1433 — ref_1.jpg)."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    void = mats["void"]
    gold = mats["gold"]

    hw = 7.75
    # Deep footing & massive buttressed square Gothic shaft (z = BASE .. 61.5 m)
    _box(m, cx - hw - 0.5, cx + hw + 0.5, cy - hw - 0.5, cy + hw + 0.5, BASE, 4.0, dark_st)
    _box(m, cx - hw, cx + hw, cy - hw, cy + hw, 4.0, 61.5, stone)

    # Corner stepped buttress piers & intermediate vertical ribs matching OSM pts 24..66
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box(m, cx + sx * (hw - 0.4) - 1.5, cx + sx * (hw - 0.4) + 1.5,
                 cy + sy * (hw - 0.4) - 1.5, cy + sy * (hw - 0.4) + 1.5, BASE, 58.0, dark_st)
            _pinnacle(m, cx + sx * (hw + 0.3), cy + sy * (hw + 0.3), 57.5, 1.55, 16.5, trim, lod)
    # Mid-face buttresses + tall Gothic pointed lancets on all 4 faces
    for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        if lod < 2:
            _pointed_lancet(m, cx + nx * hw, cy + ny * hw, 12.0, 3.6, 15.0, nx, ny, void, trim, lod)
            _pointed_lancet(m, cx + nx * hw, cy + ny * hw, 32.0, 3.8, 16.5, nx, ny, void, trim, lod)
            # Giant triangular Gothic Wimperg gable crowning each face at z = 54..73 m (ref_1.jpg)
            tx, ty = -ny, nx
            gx, gy = cx + nx * (hw + 0.2), cy + ny * (hw + 0.2)
            m.add([
                (gx - tx * 5.2, gy - ty * 5.2, 54.0),
                (gx + tx * 5.2, gy + ty * 5.2, 54.0),
                (gx - nx * 1.4, gy - ny * 1.4, 73.5),
            ], [(0, 1, 2)], trim)
            # Crown pinnacles flanking the gablet
            _pinnacle(m, gx - tx * 4.8, gy - ty * 4.8, 59.0, 1.05, 17.0, trim, lod)
            _pinnacle(m, gx + tx * 4.8, gy + ty * 4.8, 59.0, 1.05, 17.0, trim, lod)

    # Seamless Gothic octagonal spire transition & watch-room drum (z = 61.0 .. 83.0 m)
    section(m, cx, cy, [
        (61.0, 6.95), (71.5, 6.15), (73.0, 6.55), (74.2, 5.75), (83.0, 4.95),
    ], stone, 8, math.pi / 8.0)
    if lod < 2:
        # 8 upper octagonal spirelet pinnacles clustering tightly around the taper (ref_1.jpg!)
        for k in range(8):
            a = math.tau * k / 8
            _pinnacle(m, cx + 5.25 * math.cos(a), cy + 5.25 * math.sin(a), 72.5, 1.05, 16.5, trim, lod)
        # Tall dark octagonal bell-stage lancets
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8.0
            ca, sa = math.cos(a), math.sin(a)
            _pointed_lancet(m, cx + 5.75 * ca, cy + 5.75 * sa, 62.5, 1.9, 9.2, ca, sa, void, trim, lod)

    # Soaring slender Gothic octagonal stone spire (z = 83.0 .. 131.5 m) with subtle rib-crockets
    section(m, cx, cy, [
        (83.0, 4.85), (96.0, 3.45), (110.0, 2.15), (123.0, 1.05),
        (130.5, 0.52), (131.8, 0.88), (132.8, 0.42),
    ], trim, 8, math.pi / 8.0)
    if lod == 0:
        # 8 slender corner spire ribs giving the rich textured Gothic Steffl profile
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8.0
            ca, sa = math.cos(a), math.sin(a)
            m.beam((cx + 4.9 * ca, cy + 4.9 * sa, 83.0),
                   (cx + 0.55 * ca, cy + 0.55 * sa, 130.5), 0.34, stone, sides=4)

    # Crowning stone finial flower + gilded Habsburg orb & double cross to exact 136.7 m!
    section(m, cx, cy, [
        (132.6, 0.25), (133.8, 0.65), (134.8, 0.22), (136.7, 0.06),
    ], gold, (8, 6, 4)[lod])


def _build_north_tower(m, cx, cy, mats, lod):
    """Unfinished 68.3 m North Tower (Adlerturm) with 1578 green copper Renaissance cupola."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    copper = mats["copper"]
    gold = mats["gold"]
    void = mats["void"]

    hw = 7.6
    _box(m, cx - hw - 0.5, cx + hw + 0.5, cy - hw - 0.5, cy + hw + 0.5, BASE, 4.0, dark_st)
    _box(m, cx - hw, cx + hw, cy - hw, cy + hw, 4.0, 54.0, stone)
    # Corner buttresses matching OSM pts 114..139
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box(m, cx + sx * (hw - 0.4) - 1.4, cx + sx * (hw - 0.4) + 1.4,
                 cy + sy * (hw - 0.4) - 1.4, cy + sy * (hw - 0.4) + 1.4, BASE, 53.5, dark_st)
    # Stone cornice gallery capping the unfinished Gothic shaft at z = 53.5..55.5 m
    _box(m, cx - hw - 0.9, cx + hw + 0.9, cy - hw - 0.9, cy + hw + 0.9, 53.5, 55.6, trim)
    if lod < 2:
        for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            _pointed_lancet(m, cx + nx * hw, cy + ny * hw, 12.0, 3.4, 14.0, nx, ny, void, trim, lod)
            _pointed_lancet(m, cx + nx * hw, cy + ny * hw, 31.0, 3.6, 15.0, nx, ny, void, trim, lod)
        for sx in (-1, 1):
            for sy in (-1, 1):
                _pinnacle(m, cx + sx * (hw + 0.2), cy + sy * (hw + 0.2), 55.5, 1.0, 6.5, trim, lod)

    # Hans Saphoy's 1578 Renaissance green copper bell-cupola & open lantern (z = 55.5 .. 68.3 m)
    n_c = (20, 12, 8)[lod]
    section(m, cx, cy, [
        (55.5, 6.2), (57.5, 5.8), (59.5, 4.2), (61.2, 2.8),
    ], copper, n_c)
    section(m, cx, cy, [(61.0, 2.45), (64.4, 2.45)], trim, 8, math.pi / 8.0)
    section(m, cx, cy, [(64.4, 2.65), (65.8, 1.85), (67.2, 0.45)], copper, n_c)
    section(m, cx, cy, [(67.0, 0.18), (68.3, 0.05)], gold, 6)


def build(m, lod):
    # Calibrated weathered Viennese Leithakalk limestone (warm soot-toned grey-buff,
    # non-glaring at noon) + Stephansdom's iconic multi-colour glazed roof tiles
    mats = {
        "stone": material("StephansdomLimestone", (0.31, 0.28, 0.22), 0.90),
        "stone_dark": material("StephansdomSootStone", (0.21, 0.19, 0.15), 0.94),
        "trim": material("StephansdomCarvedStone", (0.39, 0.35, 0.28), 0.88),
        "tile_dark": material("StephansdomTileSlate", (0.12, 0.14, 0.13), 0.72),
        "tile_green": material("StephansdomTileGreen", (0.10, 0.27, 0.16), 0.62),
        "tile_gold": material("StephansdomTileGold", (0.58, 0.44, 0.12), 0.60),
        "tile_cream": material("StephansdomTileCream", (0.60, 0.56, 0.46), 0.68),
        "copper": material("StephansdomNorthCupola", (0.11, 0.29, 0.21), 0.50, metallic=0.38),
        "gold": material("StephansdomGoldCross", (0.76, 0.58, 0.18), 0.28, metallic=0.86),
        "void": material("StephansdomWindow", (0.04, 0.04, 0.05), 0.85),
    }
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    void = mats["void"]

    # --- 1. Romanesque West Front (-X = -55.0 .. -40.5, y = -22.5 .. +22.5) ---
    _box(m, -54.8, -40.5, -22.0, 22.0, BASE, 24.5, stone)
    # Projecting Riesentor (Giant's Door) central west porch (x = -56.0..-54.5, y = -5.4..+5.3)
    _box(m, -56.0, -54.5, -5.4, 5.3, BASE, 15.0, trim)
    _pointed_lancet(m, -56.0, 0.0, 0.4, 5.2, 10.5, -1, 0, void, trim, lod)
    _pointed_lancet(m, -54.8, 0.0, 16.0, 4.4, 7.2, -1, 0, void, trim, lod)

    # Twin 65 m Romanesque Heidentuerme (Heathen Towers, x = -48.2, y = +-14.8)
    for sgn in (-1, 1):
        ty = sgn * 14.8
        _box(m, -54.6, -42.5, ty - 5.2, ty + 5.2, 24.0, 44.5, stone)
        section(m, -48.5, ty, [(44.5, 4.5), (50.5, 4.2)], trim, 8, math.pi / 8.0)
        section(m, -48.5, ty, [(50.5, 4.35), (58.0, 2.2), (65.0, 0.12)], trim, 8, math.pi / 8.0)
        if lod < 2:
            _pointed_lancet(m, -54.6, ty, 30.0, 2.2, 6.0, -1, 0, void, trim, lod)
            _pointed_lancet(m, -54.6, ty, 38.0, 2.0, 4.5, -1, 0, void, trim, lod)

    # --- 2. Broad Three-Aisled Gothic Hall Nave (x = -41.0 .. +20.0, y = -22.5 .. +22.5) ---
    _box(m, -41.0, 20.0, -21.5, 21.5, BASE, 23.6, stone)
    # Flanking outer side-chapels & vestibules matching OSM pts 14..22 & 140..148
    _box(m, -30.4, -4.0, -30.5, -21.2, BASE, 15.5, stone)
    _box(m, -30.4, -4.0, 21.2, 34.0, BASE, 15.5, stone)
    # Pitched roofs over the north & south side chapels
    _add_mosaic_gable_roof(m, -30.5, -4.0, -30.8, -21.0, 15.5, 21.8, mats, 2)
    _add_mosaic_gable_roof(m, -30.5, -4.0, 21.0, 34.2, 15.5, 22.5, mats, 2)

    # Colossal 60.0 m Steep Mosaic Glazed-Tile Nave Roof (x = -42.0 .. +21.0, y = -21.8 .. +21.8)!
    _add_mosaic_gable_roof(m, -42.0, 21.0, -21.8, 21.8, 23.6, 60.0, mats, lod, bands=7, waves=7)

    # Four Iconic Tall Ornate Gothic Triangular Side Gables along BOTH Nave Flanks (ref_3.jpg!)
    for sgn in (-1, 1):
        yw = sgn * 21.6
        for gx in (-34.0, -21.5, -9.0, 14.0):
            # Each gable rises from z = 23.5 m to z = 39.5 m with flanking buttress pinnacles
            hw = 5.4
            pts = [
                (gx - hw, yw, 23.4), (gx + hw, yw, 23.4), (gx, yw, 39.5),
                (gx - hw, yw - sgn * 2.2, 23.4), (gx + hw, yw - sgn * 2.2, 23.4), (gx, yw - sgn * 2.2, 39.5),
            ]
            m.add(pts, [(0, 1, 2) if sgn < 0 else (1, 0, 2),
                        (4, 3, 5) if sgn < 0 else (3, 4, 5),
                        (0, 2, 5, 3), (1, 4, 5, 2)], trim)
            if lod < 2:
                _pinnacle(m, gx, yw + sgn * 0.2, 39.2, 0.55, 4.2, trim, lod)
                _pinnacle(m, gx - hw, yw + sgn * 0.6, 23.4, 0.85, 11.5, trim, lod)
                _pointed_lancet(m, gx, yw, 7.0, 3.6, 13.5, 0, sgn, void, trim, lod)

    # --- 3. Iconic 136.7 m South Tower ('Steffl') & 68.3 m North Tower ('Adlerturm') ---
    _build_steffl(m, 4.6, -28.0, mats, lod)
    _build_north_tower(m, 4.6, 28.0, mats, lod)

    # --- 4. Albertine Hall Choir (x = +19.5 .. +55.5, y = -18.8 .. +18.8) ---
    _box(m, 19.5, 46.5, -18.8, 18.8, BASE, 24.2, stone)
    # Three polygonal Gothic east apses (central choir + flanking side choirs matching OSM pts 85..100!)
    # Central main apse projecting to x = +55.8, y = -6.8..+6.8
    m.prism(
        [(46.0, -7.2, BASE), (52.5, -6.2, BASE), (55.8, -2.8, BASE),
         (55.8, 2.8, BASE), (52.5, 6.2, BASE), (46.0, 7.2, BASE)],
        [(46.0, -7.2, 24.2), (52.5, -6.2, 24.2), (55.8, -2.8, 24.2),
         (55.8, 2.8, 24.2), (52.5, 6.2, 24.2), (46.0, 7.2, 24.2)],
        stone,
    )
    # Flanking NE and SE choir apses/sacristies matching OSM pts 86..98 (to x = 51.7 / 55.1, y = +-16.5)
    _box(m, 44.0, 51.7, -16.6, -6.8, BASE, 23.0, stone)
    _box(m, 44.0, 55.0, 6.8, 16.5, BASE, 23.0, stone)

    # Steep Mosaic Glazed-Tile Albertine Choir Roof (z = 24.2 .. 46.5 m, hipped east)
    _add_mosaic_gable_roof(m, 19.5, 51.8, -19.0, 19.0, 24.2, 46.5, mats, lod,
                           hip_east=7.8, bands=5, waves=4)

    # Choir exterior buttresses & tall Gothic lancets
    for bx in (26.0, 34.0, 41.5):
        _box(m, bx - 0.8, bx + 0.8, -20.8, -18.5, BASE, 23.6, dark_st)
        _box(m, bx - 0.8, bx + 0.8, 18.5, 20.8, BASE, 23.6, dark_st)
        if lod < 2:
            _pointed_lancet(m, bx - 3.6, -18.8, 6.5, 3.2, 14.5, 0, -1, void, trim, lod)
            _pointed_lancet(m, bx - 3.6, 18.8, 6.5, 3.2, 14.5, 0, 1, void, trim, lod)
    if lod < 2:
        _pointed_lancet(m, 55.8, 0.0, 6.5, 3.4, 15.0, 1, 0, void, trim, lod)


export("vienna-stephansdom", SIZE, build, grade=(0.0, 0.0))
