"""St Isaac's Cathedral, Leningrad — summer 1944 (dome painted grey).

Auguste de Montferrand, 1818-58: 101.5 m to the cross, 111.3 x 97.6 m with the
porticoes, four monumental 8-column Rapakivi red-granite Corinthian porticoes
with bronze capitals, sculpted bronze pediment tympana and acroteria, four
corner bell-turrets, and the 25.8 m outer dome on a 24-column drum
(cathedral.ru; St Petersburg Encyclopaedia; PD photo St. Isaac's Cathedral in
St. Petersburg - Northern Facade, 2006-06-03 (3).jpg).  In July 1941 the gilded
dome, corner cupolas and cross were painted warship grey so they would merge
with the sky; the paint was washed off in 1946 (spb.aif.ru; news.ru; RIA
Novosti 1946 photo).  Summer 1944 therefore has grey domes and weathered
Ruskeala marble/granite walls, not gold.

Anchor: relation/3229838 (building=cathedral, Q215423), the four-portico cross
footprint.  Oriented envelope 98.235 x 84.050 m, long edge bearing 23.9069 deg;
the mapped ring is the cross itself, so the model's central block and four
porticoes fill it.  Footings 9 m; Grade datum H0 = 5.6 m MSL (GLO-90).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (98.235, 84.050)
BASE = -9.0
C = (0.0, 2.4)          # central-block centre in the mapped ring


def box(m, x0, x1, y0, y1, z0, z1, mat):
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    m.prism([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], mat)


def corinthian_col(m, cx, cy, z0, z_top, r, shaft_mat, bronze_mat, trim_mat, lod):
    """Monolithic red-granite Corinthian column with bronze base and capital."""
    n = (12, 8, 6)[lod]
    # Square plinth + bronze Attic torus base
    m.block(cx, cy, z0, r * 2.75, r * 2.75, 0.75, trim_mat)
    section(m, cx, cy, ((z0 + 0.75, r * 1.25), (z0 + 1.35, r * 1.15),
                        (z0 + 1.65, r * 1.02)), bronze_mat, n)
    # Monolithic Rapakivi red-granite shaft with slight classical entasis
    z_cap0 = z_top - 2.55
    section(m, cx, cy, ((z0 + 1.65, r), (z0 + 8.0, r * 0.96),
                        (z_cap0, r * 0.85)), shaft_mat, n)
    # Dark bronze flared Corinthian capital + abacus
    section(m, cx, cy, ((z_cap0, r * 0.88), (z_cap0 + 1.35, r * 1.24),
                        (z_top - 0.55, r * 1.48)), bronze_mat, n)
    m.block(cx, cy, z_top - 0.55, r * 3.1, r * 3.1, 0.55, trim_mat)


def gable_prism(m, axis, a0, a1, u_in, u_out, z0, z_peak, mat_face, mat_roof):
    """Closed 3D triangular prism roof spanning from u_in to u_out (always outward normals)."""
    mid = (a0 + a1) / 2.0
    lo, hi = (u_in, u_out) if u_in < u_out else (u_out, u_in)
    if axis == "x":
        p0 = [(lo, a0, z0), (lo, a1, z0), (lo, mid, z_peak)]
        p1 = [(hi, a0, z0), (hi, a1, z0), (hi, mid, z_peak)]
        # End triangles facing -X (p0) and +X (p1)
        m.add(p0, [(0, 2, 1)], mat_face)
        m.add(p1, [(0, 1, 2)], mat_face)
        # Two pitched roof slopes + bottom soffit
        m.add([*p0, *p1], [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)
        m.add([*p0, *p1], [(0, 1, 4, 3)], mat_face)
    else:
        p0 = [(a0, lo, z0), (a1, lo, z0), (mid, lo, z_peak)]
        p1 = [(a0, hi, z0), (a1, hi, z0), (mid, hi, z_peak)]
        # End triangles facing -Y (p0) and +Y (p1)
        m.add(p0, [(0, 1, 2)], mat_face)
        m.add(p1, [(0, 2, 1)], mat_face)
        # Two pitched roof slopes + bottom soffit
        m.add([*p0, *p1], [(0, 2, 5, 3), (2, 1, 4, 5)], mat_roof)
        m.add([*p0, *p1], [(0, 3, 4, 1)], mat_face)


def statue_cluster(m, cx, cy, z0, h, w, mat):
    """Simplified classical bronze acroterion / kneeling angel silhouette."""
    m.block(cx, cy, z0, w * 1.15, w * 1.15, h * 0.25, mat)
    m.block(cx, cy, z0 + h * 0.25, w * 0.72, w * 0.72, h * 0.50, mat)
    m.block(cx, cy, z0 + h * 0.75, w * 0.42, w * 0.42, h * 0.25, mat)


def portico(m, axis, a0, a1, inner, outer, stone, trim, granite, bronze, roof, dark, lod):
    """Monumental Montferrand octastyle portico with layered entablature, 3D pediment & reliefs."""
    sign = 1.0 if outer > inner else -1.0
    depth = abs(outer - inner)
    front = outer
    span = a1 - a0
    mid = (a0 + a1) / 2.0
    lo, hi = min(inner, outer), max(inner, outer)

    # 1. Solid below-grade foundation + 3-step granite stylobate (z = -0.5..+1.35 m)
    if axis == "x":
        box(m, lo, hi, a0, a1, BASE, 0.0, stone)
        for k in range(3):
            ins = k * 0.75
            z0 = -0.1 + k * 0.48
            box(m, lo + (ins if sign < 0 else 0.0),
                hi - (ins if sign > 0 else 0.0),
                a0 + ins, a1 - ins, z0, z0 + 0.50, trim)
    else:
        box(m, a0, a1, lo, hi, BASE, 0.0, stone)
        for k in range(3):
            ins = k * 0.75
            z0 = -0.1 + k * 0.48
            box(m, a0 + ins, a1 - ins,
                lo + (ins if sign < 0 else 0.0),
                hi - (ins if sign > 0 else 0.0), z0, z0 + 0.50, trim)

    # 2. Monolithic Rapakivi red-granite Corinthian colonnade (z = 1.35..28.6 m)
    col_margin = 2.6
    u_outer = front - sign * 2.5
    n_front = 8 if lod == 0 else (6 if lod == 1 else 4)
    col_r = 0.90
    for i in range(n_front):
        a = a0 + col_margin + (span - 2 * col_margin) * i / (n_front - 1)
        cx, cy = (u_outer, a) if axis == "x" else (a, u_outer)
        corinthian_col(m, cx, cy, 1.35, 28.6, col_r, granite, bronze, trim, lod)

    # Side return & inner columns on deeper porticoes (creates real colonnade depth)
    if lod < 2 and depth > 11.0:
        u_mid = inner + sign * (depth * 0.48)
        # Two flank return columns on each side
        for side_a in (a0 + col_margin, a1 - col_margin):
            cx, cy = (u_mid, side_a) if axis == "x" else (side_a, u_mid)
            corinthian_col(m, cx, cy, 1.35, 28.6, col_r, granite, bronze, trim, lod)
        if lod == 0:
            # Inner row framing the monumental bronze portal (4 columns)
            for frac in (0.16, 0.34, 0.66, 0.84):
                a = a0 + col_margin + (span - 2 * col_margin) * frac
                u_in_col = inner + sign * 3.8
                cx, cy = (u_in_col, a) if axis == "x" else (a, u_in_col)
                corinthian_col(m, cx, cy, 1.35, 28.6, col_r * 0.92,
                               granite, bronze, trim, lod)
    elif lod == 0:
        # Shallower east/west portico: 1 flank return column on each side
        u_mid = inner + sign * (depth * 0.45)
        for side_a in (a0 + col_margin, a1 - col_margin):
            cx, cy = (u_mid, side_a) if axis == "x" else (side_a, u_mid)
            corinthian_col(m, cx, cy, 1.35, 28.6, col_r, granite, bronze, trim, lod)

    # 3. Monumental recessed bronze portal & flanking classical niches on the INNER wall
    if axis == "x":
        box(m, inner, inner + sign * 0.7, mid - 4.2, mid + 4.2, 1.35, 16.5, bronze)
        box(m, inner, inner + sign * 0.95, mid - 5.2, mid + 5.2, 16.5, 18.0, trim)
        if lod == 0:
            for da in (-12.5, 12.5):
                box(m, inner, inner + sign * 0.5, mid + da - 2.2, mid + da + 2.2,
                    5.0, 14.5, dark)
    else:
        box(m, mid - 4.2, mid + 4.2, inner, inner + sign * 0.7, 1.35, 16.5, bronze)
        box(m, mid - 5.2, mid + 5.2, inner, inner + sign * 0.95, 16.5, 18.0, trim)
        if lod == 0:
            for da in (-13.5, 13.5):
                box(m, mid + da - 2.2, mid + da + 2.2, inner, inner + sign * 0.5,
                    5.0, 14.5, dark)

    # 4. Layered Classical Entablature: architrave + red-granite frieze + projecting cornice
    z_arch0, z_arch1 = 28.6, 30.1
    z_frieze1 = 31.8
    z_corn1 = 33.4
    if axis == "x":
        box(m, lo, hi, a0 + 0.5, a1 - 0.5, z_arch0, z_arch1, trim)
        box(m, lo, hi, a0 + 0.65, a1 - 0.65, z_arch1, z_frieze1, granite)
        box(m, lo - (0.65 if sign < 0 else 0.0), hi + (0.65 if sign > 0 else 0.0),
            a0 - 0.5, a1 + 0.5, z_frieze1, z_corn1, trim)
    else:
        box(m, a0 + 0.5, a1 - 0.5, lo, hi, z_arch0, z_arch1, trim)
        box(m, a0 + 0.65, a1 - 0.65, lo, hi, z_arch1, z_frieze1, granite)
        box(m, a0 - 0.5, a1 + 0.5, lo - (0.65 if sign < 0 else 0.0),
            hi + (0.65 if sign > 0 else 0.0), z_frieze1, z_corn1, trim)

    # Dentil course beneath the projecting cornice (LOD0)
    if lod == 0:
        n_dent = int(span / 1.5)
        u_dent = front + sign * 0.25
        for i in range(n_dent):
            a = a0 + 0.8 + (span - 1.6) * i / max(1, n_dent - 1)
            if axis == "x":
                box(m, u_dent - 0.35, u_dent + 0.35, a - 0.32, a + 0.32,
                    z_frieze1 - 0.45, z_frieze1 + 0.05, trim)
            else:
                box(m, a - 0.32, a + 0.32, u_dent - 0.35, u_dent + 0.35,
                    z_frieze1 - 0.45, z_frieze1 + 0.05, trim)

    # 5. Full 3D Pitched Classical Pediment + Recessed Tympanum + Bronze Sculptural Reliefs
    z_ped0 = z_corn1
    z_ped_peak = z_ped0 + 7.2  # ~40.6 m apex
    u_tymp = front - sign * 0.95
    # Main gable roof body behind the recessed tympanum
    gable_prism(m, axis, a0 - 0.4, a1 + 0.4, inner, u_tymp,
                z_ped0, z_ped_peak, stone, roof)

    # Boldly projecting 3D raking cornice beams framing the recessed tympanum
    u_rake = front + sign * 0.35
    if axis == "x":
        m.beam((u_rake, a0 - 0.6, z_ped0 + 0.25), (u_rake, mid, z_ped_peak + 0.35),
               1.25, trim, depth=1.85)
        m.beam((u_rake, a1 + 0.6, z_ped0 + 0.25), (u_rake, mid, z_ped_peak + 0.35),
               1.25, trim, depth=1.85)
        # Shadow undercut right inside the raking cornice
        if lod < 2:
            m.beam((front - sign * 0.35, a0 + 1.8, z_ped0 + 0.45),
                   (front - sign * 0.35, mid, z_ped_peak - 0.55),
                   0.55, dark, depth=0.75)
            m.beam((front - sign * 0.35, a1 - 1.8, z_ped0 + 0.45),
                   (front - sign * 0.35, mid, z_ped_peak - 0.55),
                   0.55, dark, depth=0.75)
    else:
        m.beam((a0 - 0.6, u_rake, z_ped0 + 0.25), (mid, u_rake, z_ped_peak + 0.35),
               1.25, trim, depth=1.85)
        m.beam((a1 + 0.6, u_rake, z_ped0 + 0.25), (mid, u_rake, z_ped_peak + 0.35),
               1.25, trim, depth=1.85)
        if lod < 2:
            m.beam((a0 + 1.8, front - sign * 0.35, z_ped0 + 0.45),
                   (mid, front - sign * 0.35, z_ped_peak - 0.55),
                   0.55, dark, depth=0.75)
            m.beam((a1 - 1.8, front - sign * 0.35, z_ped0 + 0.45),
                   (mid, front - sign * 0.35, z_ped_peak - 0.55),
                   0.55, dark, depth=0.75)

    # Vitali dark-bronze high-relief sculptural frieze inside the triangular tympanum
    if lod < 2:
        u_rel = front - sign * 0.48
        # Seven stepped sculptural figures tapering neatly inside the pediment triangle
        figs = [
            (0.0, 4.4, 3.2),
            (-4.2, 3.7, 2.5), (4.2, 3.7, 2.5),
            (-8.5, 2.9, 2.3), (8.5, 2.9, 2.3),
            (-13.2, 1.9, 2.4), (13.2, 1.9, 2.4),
        ]
        if lod == 1:
            figs = figs[:5]
        for da, fh, fw in figs:
            if abs(da) > span * 0.38:
                continue
            if axis == "x":
                box(m, u_rel - 0.45, u_rel + 0.45, mid + da - fw / 2, mid + da + fw / 2,
                    z_ped0 + 0.15, z_ped0 + 0.15 + fh, bronze)
            else:
                box(m, mid + da - fw / 2, mid + da + fw / 2, u_rel - 0.45, u_rel + 0.45,
                    z_ped0 + 0.15, z_ped0 + 0.15 + fh, bronze)

    # Pediment apex & corner bronze acroteria / apostle statues
    if lod < 2:
        u_st = front - sign * 0.15
        if axis == "x":
            statue_cluster(m, u_st, mid, z_ped_peak + 0.5, 3.4, 1.4, bronze)
            statue_cluster(m, u_st, a0 + 0.4, z_ped0 + 0.5, 2.5, 1.2, bronze)
            statue_cluster(m, u_st, a1 - 0.4, z_ped0 + 0.5, 2.5, 1.2, bronze)
        else:
            statue_cluster(m, mid, u_st, z_ped_peak + 0.5, 3.4, 1.4, bronze)
            statue_cluster(m, a0 + 0.4, u_st, z_ped0 + 0.5, 2.5, 1.2, bronze)
            statue_cluster(m, a1 - 0.4, u_st, z_ped0 + 0.5, 2.5, 1.2, bronze)


def bell_turret(m, tx, ty, stone, trim, granite, grey_dome, bronze, dark, lod):
    """One of St Isaac's four corner square bell-turrets (campanili) around the dome."""
    # Square attic pedestal
    m.block(tx, ty, 33.5, 10.6, 10.6, 6.2, stone)
    m.block(tx, ty, 39.5, 11.4, 11.4, 1.0, trim)
    # Open belfry chamber with four corner piers + red-granite columns
    m.block(tx, ty, 40.5, 6.4, 6.4, 8.6, dark)
    for sx in (-1, 1):
        for sy in (-1, 1):
            px, py = tx + sx * 4.2, ty + sy * 4.2
            m.block(px, py, 40.5, 2.0, 2.0, 8.6, stone)
            if lod == 0:
                section(m, tx + sx * 4.9, ty + sy * 2.5,
                        ((40.5, 0.42), (48.4, 0.36)), granite, 8)
                section(m, tx + sx * 2.5, ty + sy * 4.9,
                        ((40.5, 0.42), (48.4, 0.36)), granite, 8)
    # Belfry entablature + four small pediments + 1944 grey-painted cupola
    m.block(tx, ty, 49.1, 11.2, 11.2, 1.4, trim)
    gable_prism(m, "x", ty - 4.8, ty + 4.8, tx - 5.2, tx + 5.2, 50.5, 53.0, trim, grey_dome)
    gable_prism(m, "y", tx - 4.8, tx + 4.8, ty - 5.2, ty + 5.2, 50.5, 53.0, trim, grey_dome)
    section(m, tx, ty, [(51.0, 3.8), (53.2, 3.5), (55.2, 2.0), (56.2, 0.6)],
            grey_dome, (16, 12, 8)[lod])
    m.beam((tx, ty, 56.2), (tx, ty, 58.6), 0.22, bronze, sides=5)


def build(mesh, lod):
    stone = material("Weathered Ruskeala grey marble", (0.24, 0.235, 0.22), 0.91)
    trim = material("Dressed limestone entablature", (0.35, 0.34, 0.315), 0.87)
    granite = material("Rapakivi red-brown granite", (0.23, 0.135, 0.105), 0.86)
    bronze = material("Patinated dark bronze", (0.075, 0.072, 0.062), 0.58, 0.38)
    grey_dome = material("Grey-painted dome, 1944", (0.11, 0.115, 0.12), 0.84, 0.06)
    roof = material("Dark metal roof", (0.06, 0.065, 0.07), 0.76, 0.12)
    dark = material("Dark glazing and recesses", (0.032, 0.034, 0.038), 0.96, double_sided=True)
    m = mesh

    # 1. Central block (68.6 x 60.7 m) with stepped attic cornice and low roof.
    box(m, -34.3, 34.3, -27.7, 33.0, BASE, 33.0, stone)
    box(m, -34.9, 34.9, -28.3, 33.6, 32.0, 33.6, trim)
    box(m, -33.8, 33.8, -27.2, 32.5, 33.6, 35.4, roof)
    # Corner stone pilasters and red-granite frieze band on main body
    box(m, -34.5, 34.5, -27.9, 33.2, 30.2, 31.8, granite)

    # 2. Four upgraded Neoclassical octastyle porticoes on the exact mapped projections.
    portico(m, "x", -28.2, 25.0, -34.3, -49.12, stone, trim, granite, bronze, roof, dark, lod)
    portico(m, "x", -27.7, 25.6, 34.3, 49.12, stone, trim, granite, bronze, roof, dark, lod)
    portico(m, "y", -34.3, 32.2, -27.7, -42.03, stone, trim, granite, bronze, roof, dark, lod)
    portico(m, "y", -34.3, 32.2, 33.0, 42.02, stone, trim, granite, bronze, roof, dark, lod)

    # 3. Four corner square bell-turrets (campanili) framing the central drum
    dx, dy = C
    for sx in (-1, 1):
        for sy in (-1, 1):
            bell_turret(m, dx + sx * 25.5, dy + sy * 21.5,
                        stone, trim, granite, grey_dome, bronze, dark, lod)

    # 4. Central 24-column drum, 1944 grey-painted dome, lantern and 101.5 m cross.
    section(m, dx, dy, [(34.0, 13.4), (35.2, 14.0), (52.0, 14.0), (53.2, 13.4)],
            stone, (32, 24, 12)[lod])
    if lod < 2:
        nc = 24 if lod == 0 else 12
        for i in range(nc):
            a = math.tau * i / nc
            cx, cy = dx + 14.2 * math.cos(a), dy + 14.2 * math.sin(a)
            section(m, cx, cy, ((35.2, 0.78), (36.4, 0.70), (50.0, 0.58)),
                    granite, 8 if lod == 0 else 6)
            section(m, cx, cy, ((50.0, 0.62), (51.4, 0.88)), bronze, 8 if lod == 0 else 6)
    section(m, dx, dy, [(52.8, 13.6), (54.0, 13.0), (56.0, 13.4)],
            trim, (32, 20, 12)[lod])
    # Grey-painted dome (1944 siege paint, slightly ogival)
    section(m, dx, dy, [(56.0, 12.9), (60.0, 12.7), (66.0, 11.1),
                        (72.0, 7.3), (77.0, 3.6), (79.7, 3.2)],
            grey_dome, (32, 20, 12)[lod])
    section(m, dx, dy, [(79.6, 3.4), (81.0, 3.6), (82.0, 2.7)], trim, 16)
    section(m, dx, dy, [(82.0, 2.4), (84.0, 2.2), (87.0, 1.4), (89.0, 0.5)],
            grey_dome, 16)
    # Lantern and cross
    section(m, dx, dy, [(89.0, 0.7), (90.5, 0.55), (93.0, 0.3)], trim, 8)
    m.beam((dx, dy, 93.0), (dx, dy, 99.0), 0.35, grey_dome, sides=6)
    m.beam((dx - 0.9, dy, 97.0), (dx + 0.9, dy, 97.0), 0.22, grey_dome, sides=5)
    m.beam((dx, dy, 99.0), (dx, dy, 101.5), 0.28, grey_dome, sides=5)

    # 5. Recessed window bays on the central block (near LOD)
    if lod == 0:
        for y in (-27.8, 33.1):
            for x in range(-30, 31, 6):
                if abs(x) < 12:
                    continue
                box(m, x - 1.2, x + 1.2, y - 0.3, y + 0.3, 6.0, 15.0, dark)
        for x in (-34.4, 34.4):
            for y in range(-22, 29, 7):
                if abs(y - 2.4) < 10:
                    continue
                box(m, x - 0.3, x + 0.3, y - 1.2, y + 1.2, 6.0, 15.0, dark)


if __name__ == "__main__":
    export("st-isaacs-cathedral", SIZE, build, grade=(0.0, 0.0))
