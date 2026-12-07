"""The Admiralty, Leningrad — summer 1944 (siege camouflage on the spire).

Andrey Zakharov's rebuilding of 1806-23 for Peter I's 1704 Admiralty: a
407 m main front with 163 m side wings, two U-shaped (П) ranges set one inside
the other and separated by a 14 m canal (filled in the mid-19th century), the
central tower and 72.5 m gilded spire with the ship (Big Russian Encyclopaedia;
encspb.ru; ru.wikipedia).  The walls were raised from 9.92 m to 16.51 m to take
a third storey (Lavrov/Petrov, *Arkhitektura Admiralteystva*), crowned by
pitched hipped/ridged iron roofs (~20.8 m ridge) and white-columned pedimented
porticos (CC BY 2.0 Admiralty St Petersburg 01.jpg; PD Neva Embankment photo).
The spire is gold leaf on copper, so in 1941 it was hidden under a half-tonne
canvas sheath and the roof was covered too; the cover was only removed on
30 April 1945 (ru.wikipedia "Главное адмиралтейство"; culture.ru; spb.aif.ru).
Summer 1944 therefore has a matte grey sheathed spire and ship, not gold.

Anchor: relation/2612859 (building=yes, tourism=attraction, Q359185), a single
band 37-43 m deep carrying both nested П ranges around the courtyard.
Oriented envelope 432.555 x 182.820 m, long edge bearing 23.0003 deg (+X along
the 407 m garden front, +Y towards the Neva; the U opens north).  Footings
10 m.  Grade datum: model origin at the envelope centre, H0 = 14.899 m MSL
(europe-geodetic-1944, GLO-90).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section
from nw_walls import band, offset_equal, orient_cw

SIZE = (432.555, 182.820)
BASE = -10.0
CORNICE = 16.51       # cited wall height to the cornice (raised from 9.92 m)
EAVE = 16.9           # roof eave immediately above white cornice
RIDGE = 20.8          # ridged roof apex over main and wing ranges
PAV_RIDGE = 21.6      # slightly taller ridged roof over Neva end pavilions

RING = [
    (205.79, 85.11), (204.16, 85.09), (202.18, 85.07), (196.83, 85.04), (196.8, 87.82),
    (194.63, 87.81), (194.55, 91.12), (190.64, 91.02), (190.68, 87.76), (182.37, 87.74),
    (174.7, 87.71), (174.64, 91.16), (170.64, 91.19), (170.59, 87.69), (168.33, 87.67),
    (168.35, 85.37), (151.35, 85.47), (151.26, 65.54), (154.04, 65.57), (154.48, 21.31),
    (154.92, -22.87), (97.57, -23.32), (97.48, -14.58), (58.3, -14.89), (58.38, -23.07),
    (4.1, -23.55), (4.34, -48.12), (174.91, -46.72), (174.57, 8.84), (174.45, 16.64),
    (174.32, 64.29), (183.05, 64.36), (190.56, 64.42), (190.61, 16.25), (190.67, 8.34),
    (191.32, -63.26), (15.34, -64.54), (15.3, -61.62), (-0.71, -61.81), (-16.11, -62.0),
    (-16.08, -64.22), (-193.12, -64.73), (-193.56, -18.62), (-193.58, -15.76), (-194.34, 64.1),
    (-186.38, 64.15), (-178.57, 64.22), (-177.81, -16.44), (-177.77, -19.49), (-177.48, -50.3),
    (-5.1, -48.47), (-5.33, -23.58), (-62.46, -24.5), (-62.56, -14.16), (-102.17, -14.48),
    (-102.2, -11.31), (-138.82, -11.6), (-138.7, -23.91), (-157.97, -24.06), (-158.39, 20.4),
    (-158.81, 64.61), (-155.24, 64.63), (-155.33, 70.88), (-155.54, 87.19), (-174.52, 87.29),
    (-174.61, 89.2), (-176.06, 89.2), (-176.23, 91.41), (-178.91, 91.39), (-178.75, 89.18),
    (-187.46, 89.22), (-195.65, 89.19), (-195.77, 91.3), (-198.38, 91.29), (-198.35, 89.18),
    (-200.06, 89.18), (-200.05, 87.44), (-214.13, 87.41), (-214.11, 82.34), (-214.04, 64.29),
    (-210.55, 64.32), (-210.3, 19.36), (-216.28, 19.38), (-216.28, -20.12), (-210.28, -20.11),
    (-209.6, -63.86), (-212.87, -63.89), (-212.74, -75.53), (-212.62, -85.84), (-193.36, -85.61),
    (-193.46, -83.58), (-174.3, -83.47), (-174.2, -91.41), (-160.6, -91.2), (-154.17, -91.1),
    (-147.61, -90.99), (-135.59, -90.8), (-135.63, -83.26), (-115.46, -83.15), (-115.48, -85.82),
    (-96.26, -85.74), (-96.39, -83.05), (-29.7, -82.69), (-26.0, -82.67), (-22.84, -82.63),
    (-15.82, -82.54), (-15.77, -86.71), (-12.56, -86.66), (-5.99, -86.58), (-2.86, -86.54),
    (0.21, -86.51), (3.26, -86.47), (6.47, -86.44), (7.12, -86.42), (13.0, -86.35),
    (15.65, -86.32), (15.59, -82.44), (59.84, -82.2), (96.83, -81.98), (96.86, -84.14),
    (115.54, -84.0), (115.49, -81.88), (134.97, -81.78), (135.22, -89.23), (148.19, -89.12),
    (154.91, -89.06), (161.41, -89.02), (166.32, -88.98), (174.55, -88.92), (174.35, -81.21),
    (193.62, -80.99), (193.74, -83.31), (210.58, -83.18), (210.5, -75.13), (210.49, -73.58),
    (210.47, -71.96), (209.93, -15.64), (216.28, -15.59), (216.15, 23.03), (209.62, 22.99),
    (209.17, 64.81), (213.04, 64.85), (212.85, 85.17), (205.79, 85.11),
]


def hip_roof(m, x0, x1, y0, y1, z_eave, z_ridge, roof_mat, cap_mat, *,
             axis="x", hip_a=None, hip_b=None, lod=0):
    """Pitched hipped/ridged roof over [x0,x1] x [y0,y1] with optional ridge cap."""
    w, d = x1 - x0, y1 - y0
    xm, ym = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    base = [(x0, y0, z_eave), (x1, y0, z_eave), (x1, y1, z_eave), (x0, y1, z_eave)]
    if axis == "x":
        ha = (d * 0.45) if hip_a is None else hip_a
        hb = (d * 0.45) if hip_b is None else hip_b
        ra = (min(xm, x0 + ha), ym, z_ridge)
        rb = (max(xm, x1 - hb), ym, z_ridge)
        m.add([*base, ra, rb],
              [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], roof_mat)
        if lod < 2 and rb[0] > ra[0] + 1.0:
            m.block((ra[0] + rb[0]) / 2.0, ym, z_ridge - 0.12,
                    rb[0] - ra[0], 0.65, 0.32, cap_mat)
    else:
        ha = (w * 0.45) if hip_a is None else hip_a
        hb = (w * 0.45) if hip_b is None else hip_b
        ra = (xm, min(ym, y0 + ha), z_ridge)
        rb = (xm, max(ym, y1 - hb), z_ridge)
        m.add([*base, ra, rb],
              [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], roof_mat)
        if lod < 2 and rb[1] > ra[1] + 1.0:
            m.block(xm, (ra[1] + rb[1]) / 2.0, z_ridge - 0.12,
                    0.65, rb[1] - ra[1], 0.32, cap_mat)


def gable_pediment(m, cx, cy, span, depth, z_base, z_peak, axis, sign,
                   trim_mat, roof_mat, dark_mat, lod):
    """Projecting Neoclassical triangular pediment + pitched cross-gable roof."""
    hs = span / 2.0
    if axis == "y":
        y_in = cy
        y_out = cy + sign * depth
        # Pediment tympanum + raking gable roof
        p_in = [(cx - hs, y_in, z_base), (cx + hs, y_in, z_base), (cx, y_in, z_peak)]
        p_out = [(cx - hs, y_out, z_base), (cx + hs, y_out, z_base), (cx, y_out, z_peak)]
        if sign < 0:
            faces = [(3, 4, 5), (0, 2, 1), (0, 3, 5, 2), (2, 5, 4, 1)]
        else:
            faces = [(5, 4, 3), (0, 1, 2), (0, 2, 5, 3), (2, 1, 4, 5)]
        m.add([*p_in, *p_out], faces, trim_mat)
        # Roof cap over the pediment gable
        m.add([*p_in, *p_out],
              [(0, 3, 5, 2), (2, 5, 4, 1)] if sign < 0 else [(0, 2, 5, 3), (2, 1, 4, 5)],
              roof_mat)
        # White colonnade beneath the pediment (LOD0/1)
        if lod < 2:
            n_col = 8 if lod == 0 else 4
            cy_col = y_out - sign * 0.9
            for i in range(n_col):
                x = cx - hs + 1.6 + (span - 3.2) * i / (n_col - 1)
                section(m, x, cy_col, ((4.2, 0.58), (15.5, 0.48), (16.4, 0.68)),
                        trim_mat, 8 if lod == 0 else 6)
            m.block(cx, y_out - sign * 1.4, 4.2, span - 1.4, 0.4, 11.4, dark_mat)
    else:
        x_in = cx
        x_out = cx + sign * depth
        p_in = [(x_in, cy - hs, z_base), (x_in, cy + hs, z_base), (x_in, cy, z_peak)]
        p_out = [(x_out, cy - hs, z_base), (x_out, cy + hs, z_base), (x_out, cy, z_peak)]
        if sign > 0:
            faces = [(3, 4, 5), (0, 2, 1), (0, 3, 5, 2), (2, 5, 4, 1)]
        else:
            faces = [(5, 4, 3), (0, 1, 2), (0, 2, 5, 3), (2, 1, 4, 5)]
        m.add([*p_in, *p_out], faces, trim_mat)
        m.add([*p_in, *p_out],
              [(0, 3, 5, 2), (2, 5, 4, 1)] if sign > 0 else [(0, 2, 5, 3), (2, 1, 4, 5)],
              roof_mat)
        if lod < 2:
            n_col = 6 if lod == 0 else 4
            cx_col = x_out - sign * 0.9
            for i in range(n_col):
                y = cy - hs + 1.6 + (span - 3.2) * i / (n_col - 1)
                section(m, cx_col, y, ((4.2, 0.58), (15.5, 0.48), (16.4, 0.68)),
                        trim_mat, 8 if lod == 0 else 6)


def windows_along(m, a, b, z0, mat, *, step=9.0, w=1.7, h=2.5, out=0.12, levels=(4.6, 10.6)):
    """Two window bands along one wall segment, facing out of the ring."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length < step * 0.6:
        return
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    count = max(1, int(length // step))
    for z in levels:
        for k in range(count):
            t = (k + 0.5) * length / count
            cx, cy = ax + ux * t + nx * out, ay + uy * t + ny * out
            m.prism([(cx - ux * w / 2, cy - uy * w / 2, z0 + z),
                     (cx + ux * w / 2, cy + uy * w / 2, z0 + z),
                     (cx + ux * w / 2, cy + uy * w / 2, z0 + z + h),
                     (cx - ux * w / 2, cy - uy * w / 2, z0 + z + h)],
                    [(cx - ux * w / 2 + nx * 0.06, cy - uy * w / 2 + ny * 0.06, z0 + z),
                     (cx + ux * w / 2 + nx * 0.06, cy + uy * w / 2 + ny * 0.06, z0 + z),
                     (cx + ux * w / 2 + nx * 0.06, cy + uy * w / 2 + ny * 0.06, z0 + z + h),
                     (cx - ux * w / 2 + nx * 0.06, cy - uy * w / 2 + ny * 0.06, z0 + z + h)], mat)


def build(mesh, lod):
    wall = material("Admiralty ochre-yellow walls", (0.50, 0.39, 0.175), 0.89)
    wall_dark = material("Shaded ochre", (0.37, 0.285, 0.135), 0.91)
    trim = material("White stone and stucco trim", (0.56, 0.54, 0.48), 0.85)
    roof = material("Weathered iron ridged roof", (0.095, 0.105, 0.115), 0.70, 0.14)
    ridge_cap = material("Roof ridge flashing", (0.145, 0.155, 0.165), 0.65, 0.18)
    canvas = material("Grey camouflage canvas over spire", (0.22, 0.225, 0.22), 0.94)
    dark = material("Dark glazing and arches", (0.03, 0.032, 0.035), 0.95, double_sided=True)
    granite = material("Granite plinth", (0.26, 0.25, 0.23), 0.92)
    m = mesh
    ring = orient_cw(RING)
    n = len(ring)

    # 1. Outer & inner П range walls up to EAVE (16.9 m, matching 16.51 m cornice).
    v, f = [], []
    for i in range(n):
        j = (i + 1) % n
        base = len(v)
        v.extend([(ring[i][0], ring[i][1], BASE), (ring[j][0], ring[j][1], BASE),
                  (ring[j][0], ring[j][1], EAVE), (ring[i][0], ring[i][1], EAVE)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, wall)

    # White cornice band at cited 16.51 m + granite plinth + window rows
    if lod < 2:
        inner1 = offset_equal(ring, 1.4)
        band(m, ring, inner1, CORNICE - 0.5, EAVE + 0.15, trim)
        inner2 = offset_equal(ring, 1.8)
        band(m, ring, inner2, BASE, 1.6, granite)
        step = 9.0 if lod == 0 else 18.0
        for i in range(n):
            windows_along(m, ring[i], ring[(i + 1) % n], 0.0, dark, step=step,
                          levels=(4.6, 10.6) if lod == 0 else (7.0,))

    # 2. Pitched ridged/hipped iron roofs over all wings of the nested П-plan
    #    (replaces the old flat 20 m n-gon cap).  Each roof fits strictly inside
    #    the mapped RING wings and joins seamlessly at the corners.
    #    (a) Outer 407 m south (garden) range
    hip_roof(m, -212.5, 210.5, -83.5, -63.5, EAVE, RIDGE, roof, ridge_cap,
             axis="x", hip_a=10.0, hip_b=10.0, lod=lod)
    #    (b) Outer west wing (south corner to west Neva pavilion)
    hip_roof(m, -210.5, -193.1, -83.5, 64.5, EAVE, RIDGE, roof, ridge_cap,
             axis="y", hip_a=9.0, hip_b=8.0, lod=lod)
    #        West central projecting pavilion cross-ridge
    hip_roof(m, -216.2, -193.5, -20.1, 19.3, EAVE, RIDGE + 0.5, roof, ridge_cap,
             axis="x", hip_a=2.5, hip_b=8.0, lod=lod)
    #    (c) Outer east wing (south corner to east Neva pavilion)
    hip_roof(m, 190.6, 210.4, -83.1, 64.8, EAVE, RIDGE, roof, ridge_cap,
             axis="y", hip_a=9.0, hip_b=8.0, lod=lod)
    #        East central projecting pavilion cross-ridge
    hip_roof(m, 190.8, 216.1, -15.6, 23.0, EAVE, RIDGE + 0.5, roof, ridge_cap,
             axis="x", hip_a=8.0, hip_b=2.5, lod=lod)
    #    (d) Inner south-west range + courtyard projection
    hip_roof(m, -178.0, -5.0, -49.5, -23.6, EAVE, RIDGE, roof, ridge_cap,
             axis="x", hip_a=11.0, hip_b=10.0, lod=lod)
    hip_roof(m, -138.8, -62.5, -24.5, -11.4, EAVE, RIDGE - 0.6, roof, ridge_cap,
             axis="x", hip_a=6.0, hip_b=6.0, lod=lod)
    #    (e) Inner south-east range + courtyard projection
    hip_roof(m, 4.2, 174.9, -48.1, -23.0, EAVE, RIDGE, roof, ridge_cap,
             axis="x", hip_a=10.0, hip_b=11.0, lod=lod)
    hip_roof(m, 58.3, 97.5, -23.3, -14.6, EAVE, RIDGE - 0.6, roof, ridge_cap,
             axis="x", hip_a=4.5, hip_b=4.5, lod=lod)
    #    (f) Inner west wing & inner east wing
    hip_roof(m, -178.5, -158.0, -49.5, 64.6, EAVE, RIDGE, roof, ridge_cap,
             axis="y", hip_a=9.0, hip_b=8.0, lod=lod)
    hip_roof(m, 154.5, 174.8, -48.1, 64.5, EAVE, RIDGE, roof, ridge_cap,
             axis="y", hip_a=9.0, hip_b=8.0, lod=lod)
    #    (g) West and East Neva end pavilions (joining outer + inner wings at river)
    hip_roof(m, -214.0, -155.3, 64.2, 87.5, EAVE, PAV_RIDGE, roof, ridge_cap,
             axis="x", hip_a=11.0, hip_b=11.0, lod=lod)
    hip_roof(m, 151.3, 212.9, 64.3, 85.4, EAVE, PAV_RIDGE, roof, ridge_cap,
             axis="x", hip_a=11.0, hip_b=11.0, lod=lod)

    #    (h) White pedimented porticos on the south garden front & Neva pavilions
    #        (matching Zakharov's twelve-column & six-column classical porticos)
    for sx in (-1, 1):
        # Major dodecastyle south-front porticos at x = +/-155 m (ring juts to y=-91)
        gable_pediment(m, sx * 155.0, -82.0, 38.0, 8.8, EAVE, EAVE + 5.2,
                       "y", -1, trim, roof, dark, lod)
        # Secondary south-front porticos at x = +/-106 m
        gable_pediment(m, sx * 106.0, -82.5, 19.0, 2.8, EAVE, EAVE + 3.2,
                       "y", -1, trim, roof, dark, lod)
    # Neva end pavilion river-front porticos & arched water-gate recesses (facing +Y)
    for cx_p, y_front in ((-187.0, 87.4), (183.0, 85.4)):
        gable_pediment(m, cx_p, y_front - 10.0, 24.0, 12.2, EAVE, EAVE + 4.4,
                       "y", 1, trim, roof, dark, lod)
        # Monumental dark river-gate arch on the courtyard/Neva pavilion face
        m.block(cx_p, y_front - 23.2, 0.5, 8.5, 1.2, 11.5, dark)
    # East/West outer side central pedimented pavilions
    gable_pediment(m, -206.0, -0.4, 38.0, 10.0, EAVE, EAVE + 5.0,
                   "x", -1, trim, roof, dark, lod)
    gable_pediment(m, 206.0, 3.7, 38.0, 10.0, EAVE, EAVE + 5.0,
                   "x", 1, trim, roof, dark, lod)

    # 3. Central tower on the garden (south) front, through the main range:
    tx, ty = 0.0, -76.5
    m.block(tx, ty, 0.0, 24.0, 24.0, 34.0, wall)
    # Entrance archway on both south (garden) and north (courtyard) faces
    m.block(tx, ty - 12.05, 1.0, 10.0, 0.4, 11.5, dark)
    m.block(tx, ty + 12.05, 1.0, 10.0, 0.4, 11.5, dark)
    m.block(tx, ty, 33.5, 26.0, 26.0, 1.6, trim)
    # Ionic colonnade stage (28 columns around the square drum)
    m.block(tx, ty, 35.0, 17.0, 17.0, 10.0, wall_dark)
    if lod < 2:
        n_tc = 20 if lod == 0 else 12
        for i in range(n_tc):
            a = math.tau * i / n_tc
            cx, cy = tx + 9.4 * math.cos(a), ty + 9.4 * math.sin(a)
            section(m, cx, cy, ((35.0, 0.7), (36.2, 0.62), (44.2, 0.5), (45.0, 0.75)),
                    trim, 8 if lod == 0 else 6)
    m.block(tx, ty, 44.6, 19.0, 19.0, 1.4, trim)
    # Dome and lantern
    section(m, tx, ty, [(46.0, 8.4), (48.0, 8.8), (52.0, 6.0), (55.0, 2.4)], roof, 16)
    section(m, tx, ty, [(55.0, 2.2), (56.2, 1.9), (58.2, 1.0)], trim, 8)
    # Sheathed 72.5 m needle with the covered ship silhouette (summer 1944)
    section(m, tx, ty, [(58.0, 1.15), (60.0, 1.05), (70.0, 0.42), (72.0, 0.24)], canvas, 8)
    m.beam((tx, ty, 72.0), (tx, ty, 73.4), 0.35, canvas, sides=5)
    m.beam((tx - 0.8, ty, 72.6), (tx + 0.9, ty, 73.0), 0.26, canvas, sides=5)


if __name__ == "__main__":
    export("admiralty", SIZE, build, grade=(0.0, 0.0))
