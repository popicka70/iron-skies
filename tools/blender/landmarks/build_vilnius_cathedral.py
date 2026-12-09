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
        "bronze": material("VilniusCathedralBronze", (0.20, 0.135, 0.060), 0.46, metallic=0.55),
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


def add_fluted_shaft(m, cx, cy, levels, mat, sides, *, flutes=0, depth=0.10):
    """Tapered shaft whose ring radius is scalloped into Doric flutes."""
    rings = []
    for z, r in levels:
        ring = []
        for i in range(sides):
            a = math.tau * i / sides
            if flutes:
                r_i = r * (1.0 - depth * 0.5 * (1.0 + math.cos(flutes * a)))
            else:
                r_i = r
            ring.append((cx + r_i * math.cos(a), cy + r_i * math.sin(a), z))
        rings.append(ring)
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j,
                          (k + 1) * sides + j, (k + 1) * sides + i))
    faces.append(tuple(reversed(range(sides))))
    top = (len(rings) - 1) * sides
    faces.append(tuple(top + i for i in range(sides)))
    m.add_faces(start, faces, mat, smooth=True)


def add_doric_column(m, cx, cy, z0, h, r, stucco, trim, lod):
    segs = (24, 16, 8)[lod]
    # Square plinth base + fluted tapered Doric shaft + echinus & abacus capital
    m.block(cx, cy, z0, r * 2.35, r * 2.35, 0.62, trim)
    m.block(cx, cy, z0 + 0.62, r * 2.08, r * 2.08, 0.14, trim)
    add_fluted_shaft(m, cx, cy, [
        (z0 + 0.76, r * 0.98),
        (z0 + h - 1.05, r * 0.80),
    ], stucco, segs, flutes=(12 if lod == 0 else (8 if lod == 1 else 0)),
        depth=0.11)
    # Doric echinus (flared cushion) and square abacus.
    add_cylinder_sharp(m, cx, cy, [
        (z0 + h - 1.05, r * 0.82),
        (z0 + h - 0.72, r * 1.04),
        (z0 + h - 0.48, r * 1.16),
    ], stucco, segs)
    m.block(cx, cy, z0 + h - 0.48, r * 2.42, r * 2.42, 0.48, trim)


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
    if lod <= 1:
        # Eight oculi and a moulded base course around the drum.
        add_cylinder_sharp(m, cx, cy, [(z_base + 0.15, 6.55), (z_base + 0.42, 6.55)],
                           trim, segs)
        for j in range(8):
            a = math.tau * (j + 0.5) / 8.0
            px, py = cx + 6.32 * math.cos(a), cy + 6.32 * math.sin(a)
            m.block(px, py, z_base + 1.30, 0.52, 0.52, 0.56, dark)
            m.block(px, py, z_base + 1.24, 0.66, 0.66, 0.10, trim)
            m.block(px, py, z_base + 1.82, 0.66, 0.66, 0.10, trim)
    # Smooth hemispherical/ogival dark-copper dome (z_base + 3.4 .. z_base + 9.8 m)
    n_rings = (10, 7, 4)[lod]
    prof = []
    for k in range(n_rings + 1):
        t = k / n_rings
        ang = t * math.pi * 0.48
        prof.append((z_base + 3.4 + 6.4 * math.sin(ang), max(1.3, 6.2 * math.cos(ang))))
    add_cylinder_sharp(m, cx, cy, prof, roof, segs)
    # Ribbed patinated-copper dome with collar bands.
    if lod <= 1:
        ribs = 16 if lod == 0 else 8
        for j in range(ribs):
            a = math.tau * j / ribs
            ca, sa = math.cos(a), math.sin(a)
            pts = [(cx + (rr + 0.07) * ca, cy + (rr + 0.07) * sa, zz) for zz, rr in prof]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.13, roof, depth=0.11, sides=4)
        for frac in (0.42, 0.72):
            k = int(round(frac * n_rings))
            zz, rr = prof[k]
            add_cylinder_sharp(m, cx, cy, [(zz - 0.06, rr + 0.09), (zz + 0.06, rr + 0.09)],
                               trim, segs)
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


def _row_x(m, x0, x1, y, sgn, z0, h, spacing, mat, *, width=0.36, depth=0.10):
    n = max(1, int((x1 - x0) / spacing))
    for i in range(n):
        xx = x0 + (i + 0.5) * (x1 - x0) / n
        m.block(xx, y + sgn * depth * 0.5, z0, (x1 - x0) / n * width,
                depth, h, mat)


def _row_y(m, y0, y1, x, sgn, z0, h, spacing, mat, *, width=0.36, depth=0.10):
    n = max(1, int((y1 - y0) / spacing))
    for i in range(n):
        yy = y0 + (i + 0.5) * (y1 - y0) / n
        m.block(x + sgn * depth * 0.5, yy, z0, depth,
                (y1 - y0) / n * width, h, mat)


def _coffer(m, cx, cy, z, half, depth, frame, panel):
    """A shallow sunken ceiling coffer (frame + dark panel)."""
    m.block(cx, cy, z - depth, 2 * half + 0.16, 2 * half + 0.16, 0.16, frame)
    m.block(cx, cy, z - depth - 0.02, 2 * half, 2 * half, 0.10, panel)


def _niche(m, x, y, z0, w, h, sign, frame, dark):
    """A framed sculpture niche on an east/west wall (sign = wall normal)."""
    m.block(x + sign * 0.06, y, z0, 0.12, w, h, dark)
    m.block(x + sign * 0.13, y - w * 0.5 - 0.10, z0, 0.20, 0.18, h + 0.2, frame)
    m.block(x + sign * 0.13, y + w * 0.5 + 0.10, z0, 0.20, 0.18, h + 0.2, frame)
    m.block(x + sign * 0.13, y, z0 + h + 0.10, 0.20, w + 0.38, 0.18, frame)
    m.block(x + sign * 0.13, y, z0 - 0.10, 0.20, w + 0.38, 0.18, frame)


def build(m, lod):
    mats = make_materials()
    stucco = mats["stucco"]
    loggia = mats["loggia_wall"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    gold = mats["gold"]
    dark = mats["dark"]
    bronze = mats["bronze"]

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
            # Ashlar string courses and pilaster bays on the recessed cella wall.
            for zz in (4.2, 7.6, 11.0, 14.4):
                m.block(4.8, sy * 22.28, zz, 66.2, 0.12, 0.14, trim)
            for px in (-25.2, -17.8, -10.4, -3.0, 4.4, 11.8, 19.2):
                m.block(px, sy * 22.38, 1.6, 0.85, 0.34, 14.9, stucco)
                m.block(px, sy * 22.42, 1.6, 1.07, 0.44, 0.34, trim)
                m.block(px, sy * 22.42, 16.0, 1.07, 0.44, 0.50, trim)

    # Triglyph frieze and dentil cornice around the main entablature.
    if lod <= 1:
        for sy in (-1, 1):
            _row_x(m, -28.1, 37.7, sy * 27.02, sy, 16.70, 0.88, 1.55,
                   trim, width=0.38, depth=0.10)
            _row_x(m, -28.1, 37.7, sy * 27.08, sy, 18.02, 0.22, 0.72,
                   trim, width=0.50, depth=0.10)
        for sx, xx in ((-1, -28.72), (1, 38.32)):
            _row_y(m, -26.6, 26.6, xx, sx, 16.70, 0.88, 1.55,
                   trim, width=0.38, depth=0.10)
            _row_y(m, -26.6, 26.6, xx, sx, 18.02, 0.22, 0.72,
                   trim, width=0.50, depth=0.10)

    # Shallow Classical temple pitched roof (z = 18.8 .. 24.6 m, matching historic photo!)
    m.block(+4.8, 0.0, 18.8, 66.2, 48.0, 5.8, roof, top=(66.0, 0.4))
    if lod < 2:
        # Standing-seam slate courses and a ridge cresting band.
        n_seam = 30 if lod == 0 else 14
        for i in range(n_seam):
            xx = -24.0 + 57.0 * (i + 0.5) / n_seam
            for s in (-1.0, 1.0):
                m.beam((xx, s * 23.9, 18.92), (xx, s * 0.22, 24.56), 0.055,
                       trim, depth=0.035, sides=4)
        m.block(4.8, 0.0, 24.55, 60.0, 0.22, 0.18, trim)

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
        # Coffered pronaos soffit under the portico entablature.
        for iy in (-9.5, 0.0, 9.5):
            for ix in (-36.4, -33.2, -30.0):
                _coffer(m, ix, iy, 16.46, 1.15, 0.16, trim, dark)
        # Carved relief panels and figures in the pediment tympanum.
        tri = [(-38.44, -16.4, 19.95), (-38.44, 15.8, 19.95),
               (-38.44, -0.3, 24.42)]
        m.add(tri, [(0, 2, 1)], dark)
        for s in (-1.0, 1.0):
            m.beam((-38.47, -0.3, 24.45), (-38.47, s * 16.2, 19.92), 0.16,
                   trim, depth=0.10)
        m.beam((-38.47, -16.4, 19.92), (-38.47, 15.8, 19.92), 0.16, trim,
               depth=0.10)
        for iy, h in ((-10.0, 1.5), (-5.0, 1.8), (0.0, 2.0), (5.0, 1.8), (10.0, 1.5)):
            m.block(-38.52, iy, 20.30, 0.30, 0.55, h, trim)
        # Main bronze west portal in a moulded aedicule.
        m.block(-28.56, -0.3, 1.6, 0.32, 3.5, 6.6, bronze)
        for s in (-1.0, 1.0):
            m.block(-28.60, -0.3 + s * 1.95, 1.6, 0.24, 0.42, 6.9, trim)
        m.block(-28.60, -0.3, 8.35, 0.24, 4.5, 0.42, trim)
        m.block(-28.60, -0.3, 7.90, 0.22, 4.1, 0.28, gold)
        # Four sculpture niches with standing figures on the portico back wall.
        for ny_n in (-11.5, -6.2, 5.6, 10.9):
            _niche(m, -28.4, ny_n, 2.4, 1.7, 4.6, -1.0, trim, dark)
            add_statue(m, -27.9, ny_n, 2.6, 2.5, trim)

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
            # Corner pilasters, string courses and dentil cornice.
            for sx in (-1.0, 1.0):
                for syy in (-1.0, 1.0):
                    m.block(ccx + sx * 8.0, ccy + syy * 7.4, 1.6, 0.9, 0.9,
                            16.8, stucco)
                    m.block(ccx + sx * 8.05, ccy + syy * 7.45, 1.6, 1.15,
                            1.15, 0.36, trim)
                    m.block(ccx + sx * 8.05, ccy + syy * 7.45, 18.0, 1.15,
                            1.15, 0.40, trim)
            for zz in (5.4, 9.4, 13.4):
                m.block(ccx, ccy, zz, 17.6, 16.4, 0.13, trim)
            _row_y(m, ccy - 7.4, ccy + 7.4, ccx + 8.72, 1.0, 18.28, 0.20,
                   0.7, trim, width=0.5, depth=0.10)
            _row_y(m, ccy - 7.4, ccy + 7.4, ccx - 8.72, -1.0, 18.28, 0.20,
                   0.7, trim, width=0.5, depth=0.10)
            # Framed arched chapel windows on the outer walls.
            for wy in (ccy - 4.2, ccy + 4.2):
                m.block(ccx + 8.62, wy, 6.0, 0.22, 2.0, 5.6, dark)
                m.block(ccx + 8.66, wy - 1.18, 5.7, 0.28, 0.30, 6.2, trim)
                m.block(ccx + 8.66, wy + 1.18, 5.7, 0.28, 0.30, 6.2, trim)
                m.block(ccx + 8.66, wy, 11.7, 0.28, 2.65, 0.30, trim)
            for wx in (ccx - 4.0, ccx + 4.0):
                m.block(wx, sy * 31.05, 6.0, 2.0, 0.22, 5.6, dark)
                m.block(wx - 1.18, sy * 31.09, 5.7, 0.30, 0.28, 6.2, trim)
                m.block(wx + 1.18, sy * 31.09, 5.7, 0.30, 0.28, 6.2, trim)
                m.block(wx, sy * 31.09, 11.7, 2.65, 0.28, 0.30, trim)

    # Rear east facade pediment & central doorway (x = +38.2)
    if lod < 2:
        for ny_e in (-6.0, 0.0, +6.0):
            m.block(+38.25, ny_e, 7.5, 0.25, 2.2, 5.2, dark)
        # Rear pediment, pilasters and attic band.
        m.block(38.30, 0.0, 19.02, 0.34, 28.4, 0.40, stucco)
        rear = [(38.30, -14.0, 19.42), (38.30, 14.0, 19.42), (38.30, 0.0, 23.6)]
        m.add(rear, [(0, 1, 2)], stucco)
        for s in (-1.0, 1.0):
            m.beam((38.32, 0.0, 23.62), (38.32, s * 14.0, 19.38), 0.35,
                   trim, depth=0.40)
        for py in (-12.5, -8.0, 8.0, 12.5):
            m.block(38.36, py, 1.6, 0.34, 0.9, 16.4, stucco)
        m.block(38.38, 0.0, 18.02, 0.30, 24.0, 0.22, trim)


if __name__ == "__main__":
    export("vilnius-cathedral", SIZE, build, grade=(0.0, 0.0))
