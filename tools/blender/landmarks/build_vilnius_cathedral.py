"""Vilnius Cathedral Basilica of St Stanislaus and St Vladislav — Lithuania (spec 0010 R20a, baltics-1944).

Neoclassical temple cathedral redesigned 1783-1801 by Laurynas Gucevicius
around the medieval nave and the 1623-1636 Baroque Chapel of St Casimir:
six-column Doric west portico with triangular pediment crowned by three
rooftop statues (St Helena holding a tall gilded cross, St Stanislaus, and
St Casimir — all standing in 1944 before their 1950 Soviet removal), six-column
Doric side loggias over ochre-tinted inner walls, shallow dark roof, and twin
domed eastern corner chapels (St Casimir SE, Sacristy NE) with ribbed dark-
copper domes and white colonnaded lanterns.

Mid-1944 state: standing intact with the three pediment statues in place
(survived the July 1944 Battle of Vilnius). Plain architectural exterior only.

OSM anchor: way/4870323 in lithuania-261204.osm.pbf; oriented envelope
76.402 x 62.270 m, long-edge bearing 66.2387 deg (+X ENE toward east end,
-X WSW toward the Doric west portico and Cathedral Square).

Height source: europe-30m-tiles-1944 (tile 56,15; H0 = 102.79 m MSL, ring
range 97.65..106.40 m MSL rising toward Castle Hill on the NE). Deep -10.0 m
plinth footings, grounded at (0.0, 0.0).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (76.402, 62.270)
BASE = -10.0


def make_materials():
    return {
        # Muted warm ivory-cream Neoclassical stucco (linear RGB calibrated against noon glare)
        "stucco": material("VilniusCathedralStucco", (0.37, 0.34, 0.285), 0.89),
        # Warm ochre-sand recessed loggia wall (visible in Southern facade PD photo)
        "loggia_wall": material("VilniusCathedralLoggia", (0.31, 0.245, 0.165), 0.91),
        "trim": material("VilniusCathedralTrim", (0.41, 0.38, 0.325), 0.87),
        "plinth": material("VilniusCathedralPlinth", (0.165, 0.15, 0.13), 0.94),
        # Dark weathered copper/slate roof & twin chapel domes (per historic PD view)
        "roof": material("VilniusCathedralRoof", (0.09, 0.092, 0.095), 0.72, metallic=0.25),
        "gold": material("VilniusCathedralGold", (0.68, 0.52, 0.17), 0.28, metallic=0.84),
        "dark": material("VilniusCathedralWindow", (0.035, 0.038, 0.045), 0.80),
    }


def add_cylinder_sharp(m, cx, cy, levels, mat, sides, *, phase=0.0, smooth=True):
    verts = []
    for zz, rr in levels:
        for i in range(sides):
            a = phase + math.tau * i / sides
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    side_faces = []
    for k in range(len(levels) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            side_faces.append((k * sides + i, k * sides + j,
                               (k + 1) * sides + j, (k + 1) * sides + i))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, side_faces, mat, smooth=smooth)
    for idx, rev in ((0, True), (-1, False)):
        zz, rr = levels[idx]
        if rr > 0.04:
            cap = [(cx + rr * math.cos(phase + math.tau * i / sides),
                    cy + rr * math.sin(phase + math.tau * i / sides), zz) for i in range(sides)]
            m.add(cap, [tuple(reversed(range(sides))) if rev else tuple(range(sides))], mat)


def add_doric_column(m, cx, cy, z0, h, r, stucco, trim, lod):
    segs = (14, 10, 6)[lod]
    # Square plinth base + tapered Doric shaft + echinus & abacus capital
    m.block(cx, cy, z0, r * 2.35, r * 2.35, 0.65, trim)
    add_cylinder_sharp(m, cx, cy, [
        (z0 + 0.65, r),
        (z0 + h - 0.95, r * 0.80),
        (z0 + h - 0.45, r * 1.12),
    ], stucco, segs)
    m.block(cx, cy, z0 + h - 0.45, r * 2.45, r * 2.45, 0.45, trim)


def add_chapel_dome(m, cx, cy, z_base, mats, lod):
    """Baroque domed chapel (St Casimir SE & Sacristy NE) with ribbed dome & colonnaded lantern."""
    stucco = mats["stucco"]
    trim = mats["trim"]
    roof = mats["roof"]
    gold = mats["gold"]
    dark = mats["dark"]
    segs = (24, 16, 8)[lod]

    # Octagonal/circular drum (z = z_base .. z_base + 3.2 m)
    add_cylinder_sharp(m, cx, cy, [(z_base, 6.4), (z_base + 2.8, 6.3)], stucco, segs)
    add_cylinder_sharp(m, cx, cy, [(z_base + 2.8, 6.7), (z_base + 3.4, 6.7)], trim, segs)
    # Smooth hemispherical/ogival dark-copper dome (z_base + 3.4 .. z_base + 9.8 m)
    n_rings = (10, 7, 4)[lod]
    prof = []
    for k in range(n_rings + 1):
        t = k / n_rings
        ang = t * math.pi * 0.48
        prof.append((z_base + 3.4 + 6.4 * math.sin(ang), max(1.3, 6.2 * math.cos(ang))))
    add_cylinder_sharp(m, cx, cy, prof, roof, segs)
    # 8 subtle standing ribs on dome
    if lod == 0:
        for j in range(8):
            a = math.tau * j / 8.0
            ca, sa = math.cos(a), math.sin(a)
            pts = [(cx + (rr + 0.08) * ca, cy + (rr + 0.08) * sa, zz) for zz, rr in prof]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.16, roof, depth=0.14, sides=4)
    # White colonnaded octagonal lantern cupola (z_base + 9.8 .. z_base + 14.2 m)
    lan_z = z_base + 9.8
    add_cylinder_sharp(m, cx, cy, [(lan_z - 0.2, 1.85), (lan_z + 0.4, 1.85)], trim, 8, phase=math.pi / 8)
    add_cylinder_sharp(m, cx, cy, [(lan_z + 0.4, 1.15), (lan_z + 3.4, 1.15)], dark, 8, phase=math.pi / 8)
    for k in range(8 if lod < 2 else 4):
        a = math.tau * k / (8 if lod < 2 else 4)
        px, py = cx + 1.55 * math.cos(a), cy + 1.55 * math.sin(a)
        m.beam((px, py, lan_z + 0.4), (px, py, lan_z + 3.4), 0.26, stucco, sides=4)
    add_cylinder_sharp(m, cx, cy, [
        (lan_z + 3.4, 1.85), (lan_z + 4.3, 1.45), (lan_z + 5.2, 0.15),
    ], roof, 8, phase=math.pi / 8)
    # Gilded finial cross
    m.beam((cx, cy, lan_z + 5.1), (cx, cy, lan_z + 6.6), 0.10, gold, sides=4)
    m.block(cx, cy, lan_z + 6.0, 0.12, 0.72, 0.12, gold)


def add_statue(m, cx, cy, z0, h, mat, *, cross_mat=None):
    """Stylised Neoclassical rooftop figure (St Helena, St Stanislaus, St Casimir)."""
    m.block(cx, cy, z0, 1.1, 1.1, 0.85, mat)
    m.block(cx, cy, z0 + 0.85, 0.75, 0.85, h * 0.58, mat, top=(0.55, 0.65))
    m.block(cx, cy, z0 + 0.85 + h * 0.58, 0.42, 0.44, h * 0.20, mat)
    if cross_mat is not None:
        # St Helena's tall gilded cross (iconic on Vilnius Cathedral pediment!)
        m.beam((cx, cy, z0 + 0.8), (cx, cy, z0 + h + 2.8), 0.18, cross_mat, sides=4)
        m.block(cx, cy, z0 + h + 1.4, 0.18, 2.2, 0.22, cross_mat)


def build(m, lod):
    mats = make_materials()
    stucco = mats["stucco"]
    loggia = mats["loggia_wall"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Main Basilica Body (x = -28.5..+38.2, y = -26.9..+26.9) ---
    # Deep plinth foundation (-10.0 .. +1.6 m) covering full temple + side colonnades
    m.block(+4.8, 0.0, BASE, 66.8, 53.8, -BASE + 1.6, plinth)
    # Recessed ochre-tan inner cella walls (x = -28.4..+38.0, y = -22.2..+22.2, z = 1.6..17.6 m)
    m.block(+4.8, 0.0, 1.6, 66.4, 44.4, 16.0, loggia)
    # Full-width Neoclassical entablature cornice & attic parapet (x = -28.6..+38.2, y = -26.9..+26.9)
    m.block(+4.8, 0.0, 16.5, 67.2, 54.0, 1.8, stucco)
    m.block(+4.8, 0.0, 18.3, 67.8, 54.6, 0.75, trim)
    # Corner pilasters framing the side colonnades at x = -27.2 and x = +20.6
    for sy in (-1, 1):
        m.block(-27.2, sy * 24.4, 1.6, 2.6, 4.8, 15.0, stucco)
        m.block(+21.4, sy * 24.4, 1.6, 2.6, 4.8, 15.0, stucco)
        # Six Doric columns along BOTH North and South side loggias (x = -21.5..+15.5, per PD photo!)
        for i in range(6):
            cx_col = -21.5 + i * 7.4
            add_doric_column(m, cx_col, sy * 25.5, 1.6, 14.9, 0.85, stucco, trim, lod)
        # Tall classical windows & statue niches on recessed loggia walls
        if lod < 2:
            for i in range(7):
                wx = -24.5 + i * 7.4
                m.block(wx, sy * 22.3, 9.6, 1.85, 0.25, 5.2, dark)
                if lod == 0:
                    m.block(wx, sy * 22.28, 3.0, 1.5, 0.22, 4.0, trim)
            # Side doors at center of loggias
            m.block(-3.0, sy * 22.32, 1.6, 3.0, 0.28, 5.6, dark)

    # Shallow Classical temple pitched roof (z = 18.8 .. 24.6 m, matching historic photo!)
    m.block(+4.8, 0.0, 18.8, 66.2, 48.0, 5.8, roof, top=(60.0, 0.4))

    # --- 2. Iconic Six-Column Doric West Portico (x = -38.2..-28.4, y = -17.0..+16.4) ---
    # Stepped stylobate podium extending down to BASE
    m.block(-33.3, -0.3, BASE, 9.8, 33.4, -BASE + 1.6, plinth)
    # Front stylobate steps on -X
    if lod < 2:
        for k in range(3):
            m.block(-38.3 - k * 0.45, -0.3, 1.1 - k * 0.45, 0.6, 33.4 + k * 0.8, 0.5, trim)
    # Six monumental Doric columns across the west front (y = -14.8 .. +14.2)
    for i in range(6):
        cy_col = -14.8 + i * 5.8
        add_doric_column(m, -36.8, cy_col, 1.6, 14.9, 1.05, stucco, trim, lod)
    # Portico entablature & wide triangular Classical pediment (z = 16.5..24.8 m)
    m.block(-33.3, -0.3, 16.5, 10.2, 33.8, 2.5, stucco)
    m.block(-33.3, -0.3, 18.9, 10.6, 34.4, 0.65, trim)
    # Triangular pediment prism (depth x = -38.4..-28.4, width y = -17.3..+16.7, peak z = 24.8 m)
    ped_front = [(-38.4, -17.3, 19.5), (-38.4, +16.7, 19.5), (-38.4, -0.3, 24.8)]
    ped_back = [(-28.2, -17.3, 19.5), (-28.2, +16.7, 19.5), (-28.2, -0.3, 24.8)]
    m.prism(ped_front, ped_back, stucco)
    # Pediment raking cornice slopes
    m.beam((-38.55, -17.6, 19.5), (-38.55, -0.3, 25.05), 0.75, trim, depth=0.85, sides=4)
    m.beam((-38.55, +17.0, 19.5), (-38.55, -0.3, 25.05), 0.75, trim, depth=0.85, sides=4)
    # Main west cathedral door & recessed west niches
    if lod < 2:
        m.block(-28.45, -0.3, 1.6, 0.45, 4.2, 7.6, dark)
        for ny_n in (-11.5, -6.2, +5.6, +10.9):
            m.block(-28.45, ny_n, 2.4, 0.35, 2.0, 4.6, trim)
            m.block(-28.45, ny_n, 10.0, 0.35, 2.0, 4.2, trim)
    # Three historic rooftop pediment statues (standing in 1944; removed by Soviets in 1950!)
    add_statue(m, -37.8, -0.3, 24.9, 3.8, trim, cross_mat=gold)  # St Helena with tall gold cross
    if lod < 2:
        add_statue(m, -37.8, -16.0, 19.6, 3.4, trim)             # St Stanislaus
        add_statue(m, -37.8, +15.4, 19.6, 3.4, trim)             # St Casimir

    # --- 3. Twin Eastern Domed Baroque Chapels (exact OSM wings x = +20.8..+38.2, y = +-31.1) ---
    for sy in (-1, 1):
        ccx, ccy = +29.5, sy * 23.0
        # Projecting chapel cube (x = +20.8..+38.2, y = +-15.0..+-31.1)
        m.block(ccx, ccy, BASE, 17.4, 16.2, -BASE + 1.6, plinth)
        m.block(ccx, ccy, 1.6, 17.2, 16.0, 17.2, stucco)
        m.block(ccx, ccy, 18.6, 17.8, 16.6, 0.8, trim)
        # Baroque dome + white colonnaded lantern cupola (reaches z = 35.5 m!)
        add_chapel_dome(m, ccx, ccy, 19.2, mats, lod)
        if lod < 2:
            # Arched chapel windows on outer east & side walls
            m.block(+38.2, ccy, 7.5, 0.30, 2.6, 5.4, dark)
            m.block(ccx, sy * 31.1, 7.5, 2.6, 0.30, 5.4, dark)

    # Rear east facade pediment & central doorway (x = +38.2)
    if lod < 2:
        for ny_e in (-6.0, 0.0, +6.0):
            m.block(+38.25, ny_e, 7.5, 0.25, 2.2, 5.2, dark)


if __name__ == "__main__":
    export("vilnius-cathedral", SIZE, build, grade=(0.0, 0.0))
