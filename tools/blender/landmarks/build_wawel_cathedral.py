"""Wawel Cathedral (Archcathedral Basilica of SS. Stanislaus & Wenceslaus), Krakow
(spec 0010 R16b, poland-west-1944).

Gothic royal coronation cathedral (1320-1364) surrounded by 18 royal chapels
including Bartolomeo Berrecci's Renaissance Sigismund Chapel (Kaplica
Zygmuntowska, 1519-1533) with its iconic gilded gold dome, the adjacent
dark-bronze-domed Vasa Chapel (1664-1676), and three unequal towers:
  - Clock Tower (Wieza Zegarowa, NW corner, ~65 m to gilded finial, multi-tier
    green patinated copper Baroque helmet of 1716);
  - Sigismund Tower (Wieza Zygmuntowska, north flank, ~48 m, housing the 1520
    Sigismund Bell under a green copper Baroque cupola);
  - Silver Bells' Tower (Wieza Srebrnych Dzwonow, SW corner, ~37 m, 12th-c.
    Romanesque limestone lower block, Gothic brick upper belfry, dark slate
    pyramidal roof).

Mid-1944 state: standing intact (plain architectural exterior, no regime flags).

OSM anchor: way/85151350 in pinned malopolskie-261201.osm.pbf; oriented envelope
80.931 x 40.803 m, +X bearing 56.8918 deg (ENE toward east choir/castle),
+Y bearing 326.89 deg (NNW). Includes abutting Sigismund Tower (way/396000369,
suppressed via precincts.tres).

Height source: flat europe-1944 uses carpathians-west-1944 (50 m Copernicus
GLO-30 mountain patch; centre 232.27 m, range 228.90..232.98 m MSL, 4.08 m
relief). Uses ground_fit = "max_skirt" with -12.0 m footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (80.931, 40.803)
BASE = -12.0


def make_materials():
    return {
        "limestone": material("WawelCatLimestone", (0.38, 0.36, 0.31), 0.90),
        "sandstone": material("WawelCatSandstone", (0.34, 0.29, 0.22), 0.91),
        "brick": material("WawelCatBrick", (0.24, 0.085, 0.055), 0.91),
        "slate": material("WawelCatSlate", (0.11, 0.12, 0.13), 0.76),
        "copper": material("WawelCatCopper", (0.09, 0.27, 0.20), 0.48, metallic=0.38),
        # Gleaming gilded gold for Sigismund Chapel dome (reads unmistakably gold in-game)
        "gold": material("SigismundGiltGold", (0.78, 0.57, 0.13), 0.24, metallic=0.88),
        "bronze": material("VasaDarkBronze", (0.14, 0.10, 0.07), 0.46, metallic=0.55),
        "dark": material("WawelCatWindow", (0.03, 0.035, 0.045), 0.72),
    }


def add_smooth_revolve(m, cx, cy, z0, profile, mat, segs):
    """Smooth revolved dome/helmet from [(dz, r), ...] profile with zero folding."""
    verts = []
    for dz, r in profile:
        for i in range(segs):
            a = math.tau * i / segs
            verts.append((cx + r * math.cos(a), cy + r * math.sin(a), z0 + dz))
    faces = []
    for k in range(len(profile) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    top_s = (len(profile) - 1) * segs
    faces.append(tuple(range(top_s, top_s + segs)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)


def add_gable_prism(m, x0, x1, cy, z0, w, rise, mat):
    """Triangular-prism pitched roof spanning x0..x1 centred at cy."""
    hw = w / 2.0
    p0 = [(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)]
    p1 = [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)]
    m.prism(p0, p1, mat)


def add_cross_gable_prism(m, cx, y0, y1, z0, w, rise, mat):
    """Triangular-prism pitched roof spanning y0..y1 centred at cx."""
    hw = w / 2.0
    p0 = [(cx - hw, y0, z0), (cx + hw, y0, z0), (cx, y0, z0 + rise)]
    p1 = [(cx - hw, y1, z0), (cx + hw, y1, z0), (cx, y1, z0 + rise)]
    m.prism(p0, p1, mat)


def add_chapel_dome(m, cx, cy, z0, size_xy, wall_h, drum_h, dome_h,
                    wall_mat, dome_mat, lantern_mat, dark, lod, *, gilded_lantern=False):
    """Renaissance/Baroque square chapel + octagonal drum + smooth dome + lantern."""
    # Square sandstone chapel body
    m.block(cx, cy, BASE, size_xy, size_xy, -BASE + wall_h, wall_mat)
    m.block(cx, cy, wall_h - 0.5, size_xy + 0.7, size_xy + 0.7, 0.7, wall_mat)
    # Corner pilasters
    if lod < 2:
        hs = size_xy / 2.0 - 0.1
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(cx + sx * hs, cy + sy * hs, 0.0, 0.85, 0.85, wall_h, wall_mat)
    # Octagonal stone drum with oculus windows
    drum_r = size_xy * 0.44
    z_drum = wall_h + 0.2
    section(m, cx, cy, [(z_drum, drum_r), (z_drum + drum_h, drum_r)], wall_mat, 8, math.pi / 8)
    section(m, cx, cy, [(z_drum + drum_h - 0.35, drum_r * 1.07),
                        (z_drum + drum_h + 0.25, drum_r * 1.07)], wall_mat, 8, math.pi / 8)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            px, py = cx + (drum_r * 0.94) * math.cos(a), cy + (drum_r * 0.94) * math.sin(a)
            tx, ty = -math.sin(a) * 0.65, math.cos(a) * 0.65
            zc = z_drum + drum_h * 0.50
            m.add([
                (px - tx, py - ty, zc - 0.7), (px + tx, py + ty, zc - 0.7),
                (px + tx, py + ty, zc + 0.7), (px - tx, py - ty, zc + 0.7),
            ], [(0, 1, 2, 3)], dark)
    # Smooth hemispherical/slightly-pointed Renaissance dome
    z_dome = z_drum + drum_h + 0.20
    n_rings = (12, 8, 5)[lod]
    n_segs = (28, 18, 12)[lod]
    r_base = drum_r * 0.96
    prof = []
    for k in range(n_rings + 1):
        t = k / n_rings
        ang = t * math.pi * 0.5
        dz = dome_h * math.sin(ang)
        rr = max(0.35, r_base * (math.cos(ang) ** 0.88))
        prof.append((dz, rr))
    add_smooth_revolve(m, cx, cy, z_dome, prof, dome_mat, n_segs)
    # Lantern & finial cross
    z_lan = z_dome + dome_h - 0.15
    lan_r = r_base * 0.28
    lan_h = dome_h * 0.58
    section(m, cx, cy, [(z_lan, lan_r), (z_lan + lan_h, lan_r)],
            dome_mat if gilded_lantern else wall_mat, 8, math.pi / 8)
    add_smooth_revolve(m, cx, cy, z_lan + lan_h, [
        (0.0, lan_r * 1.08), (0.6, lan_r * 0.85), (1.3, lan_r * 0.32), (1.8, 0.08),
    ], dome_mat, (14, 10, 6)[lod])
    z_top = z_lan + lan_h + 1.75
    m.beam((cx, cy, z_top), (cx, cy, z_top + 2.3), 0.14, lantern_mat, sides=4, end_width=0.06)
    m.beam((cx - 0.55, cy, z_top + 1.6), (cx + 0.55, cy, z_top + 1.6), 0.12, lantern_mat, sides=4)


def build(m, lod):
    mats = make_materials()
    stone = mats["limestone"]
    sand = mats["sandstone"]
    brick = mats["brick"]
    slate = mats["slate"]
    copper = mats["copper"]
    gold = mats["gold"]
    bronze = mats["bronze"]
    dark = mats["dark"]

    # --- 1. Main Gothic Nave & Choir (x=-33.3..+22.5, y=-9.8..+7.2) ---
    # Clerestory walls (limestone & brick) to z = 18.0 m, steep dark slate roof to 28.8 m
    m.block(-5.4, -1.3, BASE, 55.8, 16.4, -BASE + 18.0, stone)
    m.block(-5.4, -1.3, 17.6, 56.6, 17.0, 0.7, stone)
    add_gable_prism(m, -33.5, 22.8, -1.3, 18.3, 17.0, 10.6, slate)

    # Tall red-brick Gothic West Front Gable (x = -33.6, visible in all views)
    m.block(-33.4, -1.3, 17.5, 1.4, 16.4, 11.8, brick, top=(1.4, 0.8))
    # Gothic pointed west portal & lancet window
    m.block(-33.7, -1.3, 1.0, 0.6, 4.2, 6.0, dark)
    m.block(-33.7, -1.3, 9.2, 0.5, 3.6, 7.2, dark)

    # Gothic clerestory buttresses & tall lancet windows along nave & choir
    if lod < 2:
        for bx in (-29.0, -23.0, -17.0, -11.0, 2.0, 8.0, 14.0, 20.0):
            for sy in (-1, 1):
                by = -1.3 + sy * 8.4
                m.block(bx, by, 10.0, 1.3, 1.4, 8.2, stone, top=(1.1, 0.8))
                # Tall Gothic window between buttresses
                m.block(bx + 3.0, -1.3 + sy * 8.28, 11.2, 1.8, 0.25, 5.5, dark)

    # --- 2. Transept (x=-11.2..+0.2, y=-12.6..+10.3) & Crossing Fleche ---
    m.block(-5.5, -1.2, BASE, 11.4, 22.8, -BASE + 18.2, stone)
    add_cross_gable_prism(m, -5.5, -12.8, 10.5, 18.2, 11.8, 10.6, slate)
    # Iconic Gothic red-brick south transept gable with white tracery strips (visible behind domes!)
    m.block(-5.5, -12.6, 17.8, 11.4, 1.2, 11.4, brick, top=(0.9, 1.2))
    m.block(-5.5, -12.9, 10.0, 3.0, 0.3, 6.8, dark)
    # Slender Gothic crossing ridge turret / fleche (z = 27.5 .. 35.5)
    section(m, -5.5, -1.2, [(27.2, 1.35), (31.0, 1.15), (35.5, 0.12)], copper, (8, 6, 4)[lod])

    # --- 3. Lower Ambulatory, Eastern & Side Chapels (exact OSM way/85151350 plan) ---
    # Eastern ambulatory & behind-choir chapels (x=+22..+39.5, y=-17.5..+14.8)
    m.block(28.5, -1.5, BASE, 13.0, 31.5, -BASE + 11.2, stone)
    add_gable_prism(m, 22.0, 34.8, -1.5, 11.2, 31.8, 4.8, slate)
    # East axial chapel projecting to x = +40.4
    m.block(36.8, -1.2, BASE, 7.2, 11.2, -BASE + 10.5, stone)
    add_gable_prism(m, 33.2, 40.4, -1.2, 10.5, 11.4, 3.6, slate)

    # South choir chapels east of Sigismund Chapel (x=+3.5..+32.6, y=-19.0..-9.5)
    m.block(18.0, -14.2, BASE, 29.0, 9.6, -BASE + 10.8, stone)
    m.block(18.0, -14.2, 10.4, 29.6, 10.2, 0.6, sand)
    add_gable_prism(m, 3.6, 32.6, -14.2, 11.0, 9.8, 3.4, slate)
    if lod < 2:
        for wx in (8.0, 13.5, 19.0, 24.5, 29.5):
            m.block(wx, -19.1, 3.2, 2.0, 0.3, 5.2, dark)
            m.block(wx - 2.6, -19.0, 0.0, 0.8, 0.5, 10.6, sand)
        for wy in (-12.0, -5.0, 3.0, 10.0):
            m.block(35.1, wy, 3.2, 0.3, 2.0, 5.2, dark)

    # North aisle & chapels (x=-31.5..+21.0, y=+7.0..+18.5)
    m.block(-5.5, 12.8, BASE, 52.5, 11.5, -BASE + 10.6, stone)
    add_gable_prism(m, -31.5, 20.8, 12.8, 10.6, 11.6, 3.6, slate)
    if lod < 2:
        for wx in (-15.0, -8.5, -2.0, 4.5, 11.0, 17.5):
            m.block(wx, 18.6, 3.0, 2.0, 0.3, 5.0, dark)

    # West entrance chapels (x=-40.4..-31.5, y=-14.3..+13.2):
    # SW Holy Cross Chapel (x=-40.4..-31.5, y=-14.3..-2.0) with small green copper cupola
    m.block(-36.2, -8.2, BASE, 8.6, 12.2, -BASE + 11.0, brick)
    add_smooth_revolve(m, -36.2, -8.2, 11.0, [
        (0.0, 4.0), (1.4, 3.6), (2.8, 2.2), (3.8, 0.7), (4.6, 0.15),
    ], copper, (16, 10, 6)[lod])
    # NW Chapel of Queen Sophia (x=-40.4..-31.5, y=+2.1..+13.2)
    m.block(-36.2, 7.6, BASE, 8.5, 11.0, -BASE + 10.8, stone)
    add_gable_prism(m, -40.4, -31.8, 7.6, 10.8, 11.2, 3.5, slate)
    # West entry porch connecting the two west chapels
    m.block(-34.2, 0.2, BASE, 3.2, 5.2, -BASE + 7.5, stone)

    # --- 4. ICONIC SOUTH ROYAL CHAPELS: VASA + GILDED SIGISMUND CHAPEL ---
    # 4a. Vasa Chapel (Kaplica Wazow, x=-14.4, y=-15.4) — dark bronze dome
    add_chapel_dome(m, -14.4, -15.4, 0.0, 9.8, 11.4, 4.2, 5.4,
                    sand, bronze, gold, dark, lod, gilded_lantern=False)

    # 4b. Sigismund Chapel (Kaplica Zygmuntowska, x=-1.0, y=-15.5) — GLEAMING GILDED GOLD DOME!
    add_chapel_dome(m, -1.0, -15.5, 0.0, 9.7, 11.8, 4.4, 5.8,
                    sand, gold, gold, dark, lod, gilded_lantern=True)

    # --- 5. THREE UNEQUAL CATHEDRAL TOWERS ---
    # 5a. Clock Tower (Wieza Zegarowa, NW corner, x=-25.8, y=+14.8, tallest ~65 m!)
    cx, cy = -25.8, 14.8
    # Heavy medieval limestone & red-brick lower shaft (0 .. 31.0 m)
    m.block(cx, cy, BASE, 12.2, 11.2, -BASE + 14.0, stone)
    m.block(cx, cy, 14.0, 11.6, 10.8, 17.2, brick)
    m.block(cx, cy, 31.0, 12.6, 11.8, 1.1, stone)
    # Upper Baroque clock stage (32.1 .. 41.5 m)
    m.block(cx, cy, 32.1, 10.4, 10.0, 9.4, stone)
    m.block(cx, cy, 41.3, 11.4, 11.0, 1.0, stone)
    # Four dark clock/belfry openings
    if lod < 2:
        for dx, dy, wx, wy in ((0, -5.1, 3.2, 0.3), (0, 5.1, 3.2, 0.3),
                               (-5.3, 0, 0.3, 3.2), (5.3, 0, 0.3, 3.2)):
            m.block(cx + dx, cy + dy, 34.0, wx, wy, 5.2, dark)
    # Multi-tier green-patinated copper Baroque helmet (42.3 .. 63.0 m) + gilded finial (65.5 m)
    n_c = (20, 14, 8)[lod]
    add_smooth_revolve(m, cx, cy, 42.3, [
        (0.0, 5.6), (1.8, 5.8), (3.8, 4.4), (5.4, 2.7),
        (7.5, 3.2), (10.5, 2.9), (12.0, 3.4), (13.8, 2.2),
        (16.2, 1.6), (18.4, 0.7), (20.4, 0.16),
    ], copper, n_c)
    m.beam((cx, cy, 62.5), (cx, cy, 65.5), 0.16, gold, sides=4, end_width=0.05)

    # 5b. Silver Bells' Tower (Wieza Srebrnych Dzwonow, SW corner, x=-23.5, y=-13.5, ~37 m)
    sx, sy = -23.5, -13.5
    # 12th-c. Romanesque pale limestone lower block (0..13.5 m)
    m.block(sx, sy, BASE, 10.0, 10.0, -BASE + 13.5, stone)
    # Gothic red-brick upper shaft (13.5..28.5 m)
    m.block(sx, sy, 13.5, 9.5, 9.5, 15.0, brick)
    m.block(sx, sy, 28.2, 10.2, 10.2, 0.7, stone)
    # Paired arched belfry openings on all 4 faces
    if lod < 2:
        for k in (-1.8, 1.8):
            for dx, dy, wx, wy in ((k, -4.85, 1.6, 0.3), (k, 4.85, 1.6, 0.3),
                                   (-4.85, k, 0.3, 1.6), (4.85, k, 0.3, 1.6)):
                m.block(sx + dx, sy + dy, 23.0, wx, wy, 4.2, dark)
    # Steep dark-slate pyramidal roof (28.9 .. 37.5 m)
    m.block(sx, sy, 28.9, 10.4, 10.4, 8.6, slate, top=(0.35, 0.35))
    m.beam((sx, sy, 37.4), (sx, sy, 39.0), 0.12, gold, sides=4, end_width=0.04)

    # 5c. Sigismund Tower (Wieza Zygmuntowska, North flank, x=+14.6, y=+25.0, ~49 m)
    zx, zy = 14.6, 25.0
    m.block(zx, zy, BASE, 12.6, 12.6, -BASE + 30.5, brick)
    m.block(zx, zy, 30.2, 13.4, 13.4, 1.0, stone)
    if lod < 2:
        for dx, dy, wx, wy in ((0, -6.4, 3.0, 0.3), (0, 6.4, 3.0, 0.3),
                               (-6.4, 0, 0.3, 3.0), (6.4, 0, 0.3, 3.0)):
            m.block(zx + dx, zy + dy, 22.5, wx, wy, 5.2, dark)
    # Tall verdigris-copper bulbous Baroque cupola + slender lantern + spire (31.2 .. 48.5 m)
    add_smooth_revolve(m, zx, zy, 31.2, [
        (0.0, 6.2), (1.8, 6.4), (4.2, 4.8), (6.2, 2.3),
        (8.8, 2.5), (11.2, 2.2), (13.0, 1.2), (15.5, 0.35), (17.2, 0.12),
    ], copper, n_c)
    m.beam((zx, zy, 48.2), (zx, zy, 50.5), 0.15, gold, sides=4, end_width=0.05)


if __name__ == "__main__":
    export("wawel-cathedral", SIZE, build, grade=(0.0, 0.0))
