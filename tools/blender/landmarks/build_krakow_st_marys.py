"""St Mary's Basilica (Kosciol Mariacki), Krakow (spec 0010 R16b, poland-west-1944).

14th-century Brick Gothic basilica on the NE corner of Rynek Glowny, famous for
its two unequal brick west towers:
  - North Watchtower (Hejnalica, 81.0 m): square brick shaft transitioning to an
    octagonal belfry, topped by the 1478 Late Gothic multi-spired dark lead/copper
    helmet (8 slender corner spirelets around the central spire) encircled by the
    1666 gilded royal crown.
  - South Bell Tower (69.0 m): shorter square brick shaft crowned by the 1592
    Renaissance bulbous copper dome, four corner domed turrets, and double lantern.
  - Baroque west entrance porch (Francesco Placidi, 1750s) with green copper
    cupola between the towers, steep dark-lead nave/choir roof (35 m), red-brick
    buttressed clerestory with white Gothic arched window reveals, and polygonal
    eastern choir apse.

Mid-1944 state: standing intact (plain architectural exterior, no regime flags).

OSM anchor: way/26195267 in pinned malopolskie-261201.osm.pbf; oriented envelope
91.585 x 41.572 m, +X bearing 73.9711 deg (ENE toward choir apse; -X WSW facing
Rynek Glowny).

Height source: flat europe-1944 uses carpathians-west-1944 (50 m Copernicus
GLO-30 mountain patch; 219.90 m MSL, 5.7 m local relief). -10.0 m footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (91.585, 41.572)
BASE = -10.0


def make_materials():
    return {
        # Rich dark Polish Gothic brick (low G/B in linear RGB so it never reads pink)
        "brick": material("MariackiBrick", (0.23, 0.082, 0.052), 0.91),
        "brick_dk": material("MariackiBrickDark", (0.16, 0.058, 0.038), 0.93),
        "stone": material("MariackiStoneTrim", (0.42, 0.40, 0.36), 0.89),
        "roof": material("MariackiLeadRoof", (0.10, 0.11, 0.12), 0.74),
        "copper": material("MariackiPatinaCopper", (0.09, 0.25, 0.19), 0.50, metallic=0.38),
        "copper_dk": material("MariackiDarkCopper", (0.08, 0.12, 0.11), 0.56, metallic=0.45),
        "gold": material("MariackiCrownGold", (0.78, 0.58, 0.14), 0.25, metallic=0.86),
        "dark": material("MariackiWindowGlass", (0.028, 0.032, 0.042), 0.72),
    }


def add_smooth_revolve(m, cx, cy, z0, profile, mat, segs):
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
    hw = w / 2.0
    p0 = [(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)]
    p1 = [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)]
    m.prism(p0, p1, mat)


def add_tower_niches(m, cx, cy, w, z_levels, stone, dark, lod):
    """Characteristic white-plastered Gothic pointed arch niches on brick tower shafts."""
    if lod >= 2:
        return
    hw = w / 2.0
    for z in z_levels:
        for u in (-w * 0.22, w * 0.22):
            for dx, dy, wx, wy in (
                (u, -hw - 0.06, 1.5, 0.18), (u, hw + 0.06, 1.5, 0.18),
                (-hw - 0.06, u, 0.18, 1.5), (hw + 0.06, u, 0.18, 1.5),
            ):
                m.block(cx + dx, cy + dy, z, wx, wy, 4.6, stone)
                m.block(cx + dx * 1.015, cy + dy * 1.015, z + 0.4,
                        wx * (0.62 if wx > 0.5 else 1.0),
                        wy * (0.62 if wy > 0.5 else 1.0), 3.6, dark)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    stone = mats["stone"]
    roof = mats["roof"]
    copper = mats["copper"]
    copper_dk = mats["copper_dk"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Main High Nave (x=-34.5..+8.0, y=-7.2..+8.9) ---
    m.block(-13.2, 0.85, BASE, 42.6, 16.0, -BASE + 24.5, brick)
    m.block(-13.2, 0.85, 24.1, 43.2, 16.6, 0.6, stone)
    add_gable_prism(m, -34.5, 8.2, 0.85, 24.7, 16.4, 10.6, roof)
    # West facade large Gothic window between the two towers (x = -35.0)
    m.block(-34.6, 0.2, 14.0, 0.6, 5.2, 9.6, stone)
    m.block(-34.8, 0.2, 14.5, 0.4, 4.0, 8.4, dark)

    # --- 2. Long Polygonal Eastern Choir (x=+7.8..+45.5, y=-9.8..+8.9) ---
    m.block(23.5, -0.4, BASE, 31.6, 17.6, -BASE + 24.2, brick)
    m.block(23.5, -0.4, 23.8, 32.2, 18.2, 0.6, stone)
    add_gable_prism(m, 7.8, 39.2, -0.4, 24.4, 18.0, 10.4, roof)
    # 5-sided polygonal east apse (x = +39.0 .. +45.6)
    n_ap = 6
    section(m, 39.2, -0.4, [(BASE, 8.6), (24.2, 8.6)], brick, n_ap)
    section(m, 39.2, -0.4, [(24.2, 8.8), (34.4, 0.25)], roof, n_ap)
    # Slender Gothic choir ridge turret / fleche (z = 34.0 .. 44.0)
    section(m, 8.5, 0.0, [(33.5, 1.3), (38.5, 1.05), (44.0, 0.12)], copper, (8, 6, 4)[lod])

    # Clerestory buttresses & tall white-framed Gothic windows along nave & choir
    if lod < 2:
        for bx in (-26.0, -19.0, -12.0, -5.0, 2.0, 11.5, 18.0, 24.5, 31.0, 37.0):
            for sy in (-1, 1):
                y_w = 0.85 + sy * 8.2 if bx < 8.0 else -0.4 + sy * 9.0
                m.block(bx, y_w, BASE, 1.2, 1.6, -BASE + 24.0, brick_dk, top=(1.0, 0.9))
                # White-framed lancet clerestory window
                m.block(bx + 3.2, y_w - sy * 0.1, 15.2, 2.2, 0.3, 7.6, stone)
                m.block(bx + 3.2, y_w + sy * 0.06, 15.6, 1.4, 0.25, 6.6, dark)

    # --- 3. Side Aisles & Flanking Chapels (exact OSM way/26195267 wings) ---
    # South aisle + chapels (x=-32.5..+8.2, y=-20.0..-7.0)
    m.block(-12.2, -13.6, BASE, 40.6, 13.0, -BASE + 12.8, brick)
    m.block(-12.2, -13.6, 12.8, 41.0, 13.4, 4.2, roof, top=(39.5, 2.5))
    # North aisle + chapels (x=-29.5..+8.2, y=+8.8..+20.7)
    m.block(-10.6, 14.8, BASE, 37.8, 11.8, -BASE + 12.8, brick)
    m.block(-10.6, 14.8, 12.8, 38.2, 12.2, 4.2, roof, top=(36.8, 2.4))
    # North sacristy wing along choir (x=+8.0..+33.0, y=+8.8..+17.2)
    m.block(20.5, 13.0, BASE, 24.8, 8.4, -BASE + 11.5, brick)
    add_gable_prism(m, 8.0, 33.0, 13.0, 11.5, 8.6, 3.2, roof)
    # Large Gothic aisle windows with stone tracery frames (visible in mariacki_04.jpg!)
    if lod < 2:
        for wx in (-24.5, -17.5, -10.5, -3.5, 3.5):
            m.block(wx, -20.15, 3.5, 3.2, 0.28, 7.4, stone)
            m.block(wx, -20.28, 3.9, 2.4, 0.20, 6.4, dark)
            m.block(wx, 20.75, 3.5, 3.2, 0.28, 7.4, stone)
            m.block(wx, 20.88, 3.9, 2.4, 0.20, 6.4, dark)

    # --- 4. Baroque West Entrance Porch (x=-45.6..-38.8, y=-4.8..+4.2) ---
    m.block(-42.0, -0.3, BASE, 6.8, 8.8, -BASE + 8.0, stone)
    m.block(-42.0, -0.3, 7.8, 7.4, 9.4, 0.7, stone)
    # Ornate green-copper Baroque porch canopy + lantern (8.5..17.5 m, visible in mariacki_04.jpg)
    add_smooth_revolve(m, -41.6, -0.3, 8.5, [
        (0.0, 2.9), (2.2, 2.7), (4.2, 1.9), (6.0, 2.3), (7.5, 1.2), (8.8, 0.18),
    ], copper, (16, 10, 6)[lod])
    # Flanking low porch corner turrets
    for sy in (-1, 1):
        m.block(-44.8, -0.3 + sy * 2.8, BASE, 1.6, 1.6, -BASE + 9.2, stone)
        section(m, -44.8, -0.3 + sy * 2.8, [(9.2, 0.9), (11.8, 0.1)], copper, 6)

    # --- 5. NORTH WATCHTOWER ("HEJNALICA", 81.0 m, cx=-34.5, cy=+8.3) ---
    nx, ny = -34.5, 8.3
    # Square Gothic brick shaft (0 .. 46.5 m) with stepped setback
    m.block(nx, ny, BASE, 8.6, 8.6, -BASE + 36.0, brick)
    m.block(nx, ny, 35.8, 9.0, 9.0, 0.6, stone)
    m.block(nx, ny, 36.4, 8.2, 8.2, 10.6, brick)
    add_tower_niches(m, nx, ny, 8.6, (15.5, 22.5, 29.5), stone, dark, lod)
    add_tower_niches(m, nx, ny, 8.2, (38.5,), stone, dark, lod)
    # Octagonal brick upper belfry stage (47.0 .. 57.5 m) with crisp white corner ribs
    section(m, nx, ny, [(47.0, 4.35), (57.5, 4.25)], brick, 8, math.pi / 8)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8 + math.pi / 8
            px, py = nx + 4.30 * math.cos(a), ny + 4.30 * math.sin(a)
            m.beam((px, py, 47.0), (px, py, 57.5), 0.48, stone, sides=4)
            # White arched watchman windows on alternating faces
            wa = math.tau * k / 8
            wx, wy = nx + 4.02 * math.cos(wa), ny + 4.02 * math.sin(wa)
            tx, ty = -math.sin(wa) * 0.75, math.cos(wa) * 0.75
            m.add([
                (wx - tx, wy - ty, 49.0), (wx + tx, wy + ty, 49.0),
                (wx + tx, wy + ty, 56.0), (wx - tx, wy - ty, 56.0),
            ], [(0, 1, 2, 3)], stone)
            tx2, ty2 = tx * 0.55, ty * 0.55
            wx2, wy2 = nx + 4.10 * math.cos(wa), ny + 4.10 * math.sin(wa)
            m.add([
                (wx2 - tx2, wy2 - ty2, 49.5), (wx2 + tx2, wy2 + ty2, 49.5),
                (wx2 + tx2, wy2 + ty2, 55.2), (wx2 - tx2, wy2 - ty2, 55.2),
            ], [(0, 1, 2, 3)], dark)

    # Iconic 1478 Gothic multi-spired helmet (57.5 .. 81.0 m!)
    # Overhanging corbelled octagonal watch gallery (57.5 .. 61.2 m)
    section(m, nx, ny, [(57.2, 4.4), (58.2, 5.15), (61.0, 5.15), (61.5, 4.6)], copper_dk, 8, math.pi / 8)
    # Tall central octagonal spire (61.0 .. 78.2 m) + finial orb & cross (81.0 m)
    section(m, nx, ny, [(61.0, 2.55), (72.5, 0.85), (78.2, 0.16)], copper_dk, 8, math.pi / 8)
    # 1666 Gilded royal crown encircling the spire at z = 72.5 .. 74.2 m!
    section(m, nx, ny, [(72.4, 1.35), (73.4, 1.65), (74.1, 1.45)], gold, 12)
    m.beam((nx, ny, 78.0), (nx, ny, 81.0), 0.14, gold, sides=4, end_width=0.05)
    # Eight slender Gothic corner spirelets (61.0 .. 70.5 m) with gilded finials!
    n_sp = 8 if lod < 2 else 4
    for k in range(n_sp):
        a = math.tau * k / n_sp + math.pi / 8
        rx, ry = nx + 3.85 * math.cos(a), ny + 3.85 * math.sin(a)
        section(m, rx, ry, [(60.8, 0.95), (64.0, 0.72), (69.5, 0.10)], copper, (6, 5, 4)[lod])
        if lod < 2:
            m.beam((rx, ry, 69.3), (rx, ry, 71.2), 0.08, gold, sides=4, end_width=0.03)

    # --- 6. SOUTH BELL TOWER (69.0 m, cx=-34.6, cy=-8.9) ---
    sx, sy = -34.6, -8.9
    # Square Gothic brick shaft (0 .. 49.5 m)
    m.block(sx, sy, BASE, 8.8, 8.5, -BASE + 49.5, brick)
    m.block(sx, sy, 49.2, 9.4, 9.1, 0.8, stone)
    add_tower_niches(m, sx, sy, 8.6, (16.5, 25.0, 34.0, 42.5), stone, dark, lod)
    # 1592 Renaissance dark-copper bulbous helmet + double lantern (50.0 .. 69.0 m)
    n_r = (20, 14, 8)[lod]
    add_smooth_revolve(m, sx, sy, 50.0, [
        (0.0, 4.1), (2.2, 4.25), (4.6, 3.2), (6.4, 1.85),
        (9.5, 2.05), (11.2, 1.75), (12.8, 2.15), (14.4, 1.25),
        (16.2, 0.60), (17.4, 0.14),
    ], copper_dk, n_r)
    m.beam((sx, sy, 67.2), (sx, sy, 69.2), 0.14, gold, sides=4, end_width=0.05)
    # Four small Renaissance corner domed turrets around the South Tower helmet (50..56.5 m)
    if lod < 2:
        for dx in (-3.3, 3.3):
            for dy in (-3.1, 3.1):
                section(m, sx + dx, sy + dy, [
                    (50.0, 1.15), (52.5, 1.10), (54.2, 0.72), (55.8, 0.14),
                ], copper_dk, 8)
                m.beam((sx + dx, sy + dy, 55.6), (sx + dx, sy + dy, 57.0), 0.08, gold, sides=4)


if __name__ == "__main__":
    export("krakow-st-marys", SIZE, build, grade=(0.0, 0.0))
