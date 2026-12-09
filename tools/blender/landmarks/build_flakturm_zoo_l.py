"""Flakturm I Zoo — L-Tower (Leitturm), Berlin (spec 0010 R09, germany-north-1944).

Friedrich Tamms, built Oct 1940 - Apr 1941 (Generation-1 reinforced-concrete
fire-control and radar command tower paired with Flakturm Zoo G-Tower; 50.0 x 23.0 m
footprint, ~39.8 m roof deck, crowned by a FuMG 65 Wuerzburg-Riese 7.4 m parabolic
fire-control radar dish on a concrete rooftop turntable).

Mid-1944 state: operational and intact (demolished in 1947-48; absent from OSM).
Plain utilitarian concrete only — no flags, banners or regime markings.

Round 43 (wave 43A, model-only polish) rebuilds the L-Tower inside the unchanged
50 x 23 m manual rectangle, 85 deg heading, -14.0 m footing and +48.61 m radar apex:
multi-lift poured-concrete formwork banding, a chamfered projecting observation/blast
gallery on concrete corbels, recessed embrasures with heavy steel shutters, lintels
and sills, two external blast stair turrets, armoured rangefinder cupolas, steel
walkways and railings on the deck, and a fully articulated latticed Wuerzburg-Riese
(pedestal truss, armoured cabin, counterweight arm, dipole feed horn and segmented
parabolic dish).  The Grade/apex/placement contract is unchanged.

Placement: manual rectangle at the historical Tiergarten site north of the
Landwehrkanal (52.51130 N, 13.33640 E, 50.0 x 23.0 m, heading 85 deg E-W long
axis), ~195 m north of the G-Tower.

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 40.5 m MSL).
Deep -14.0 m concrete footings with no bright flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (50.000, 23.000)
BASE = -14.0
DECK = 39.8          # top of the command blockhouse / radar platform
APEX = 48.61         # top rim of the tilted Wuerzburg-Riese dish


def make_materials():
    return {
        "conc": material("FlakConcrete", (0.168, 0.166, 0.158), 0.94),
        "conc_lt": material("FlakConcreteLift", (0.196, 0.193, 0.183), 0.93),
        "conc_dk": material("FlakConcreteDark", (0.122, 0.121, 0.114), 0.95),
        "conc_top": material("FlakConcreteDeck", (0.205, 0.202, 0.192), 0.92),
        "stain": material("FlakConcreteStain", (0.098, 0.097, 0.090), 0.96),
        "plinth": material("FlakPlinth", (0.104, 0.103, 0.096), 0.96),
        "steel": material("FlakSteel", (0.072, 0.079, 0.082), 0.54, metallic=0.62),
        "steel_lt": material("FlakSteelLight", (0.118, 0.124, 0.126), 0.50, metallic=0.58),
        "dish": material("RadarDishSteel", (0.146, 0.152, 0.155), 0.48, metallic=0.55),
        "dark": material("ShutterRecess", (0.028, 0.030, 0.036), 0.86),
    }


def chamfer_ring(hx, hy, c):
    """Counter-clockwise chamfered rectangle ring (viewed from +Z)."""
    return [(-hx + c, -hy), (hx - c, -hy), (hx, -hy + c), (hx, hy - c),
            (hx - c, hy), (-hx + c, hy), (-hx, hy - c), (-hx, -hy + c)]


def embrasure(m, axis, u, face, sign, z, wide, tall, mats, *, shutter=0.55):
    """Recessed slit with a dark inner void, heavy steel shutter, lintel and sill.

    ``axis`` is 0 for a long (north/south, normal +/-Y) wall and 1 for an end
    (east/west, normal +/-X) wall.  ``u`` is the position along the wall and
    ``face`` the wall plane coordinate; ``sign`` is its outward direction.
    """
    steel = mats["steel"]
    dark = mats["dark"]
    lintel = mats["conc_lt"]
    sill = mats["conc_dk"]
    if axis == 0:
        m.block(u, face + sign * 0.015, z, wide, 0.10, tall, dark)
        if shutter > 0:
            m.block(u - wide * (0.5 - shutter * 0.5),
                    face + sign * 0.095, z + 0.12, wide * shutter, 0.09, tall - 0.24, steel)
        m.block(u, face + sign * 0.07, z + tall + 0.02, wide + 0.34, 0.16, 0.16, lintel)
        m.block(u, face + sign * 0.07, z - 0.18, wide + 0.28, 0.16, 0.15, sill)
    else:
        m.block(face + sign * 0.015, u, z, 0.10, wide, tall, dark)
        if shutter > 0:
            m.block(face + sign * 0.095, u - wide * (0.5 - shutter * 0.5),
                    z + 0.12, 0.09, wide * shutter, tall - 0.24, steel)
        m.block(face + sign * 0.07, u, z + tall + 0.02, 0.16, wide + 0.34, 0.16, lintel)
        m.block(face + sign * 0.07, u, z - 0.18, 0.16, wide + 0.28, 0.15, sill)


def add_wuerzburg_riese(m, cx, cy, z0, mats, lod):
    """FuMG 65 Wuerzburg-Riese: latticed pedestal, cabin, counterweight and 7.4 m dish."""
    steel = mats["steel"]
    steel_lt = mats["steel_lt"]
    dish = mats["dish"]
    dark = mats["dark"]

    elev = math.radians(32.0)
    az = math.radians(-55.0)
    nx = math.cos(elev) * math.cos(az)
    ny = math.cos(elev) * math.sin(az)
    nz = math.sin(elev)
    ux, uy, uz = -math.sin(az), math.cos(az), 0.0
    vx = -math.sin(elev) * math.cos(az)
    vy = -math.sin(elev) * math.sin(az)
    vz = math.cos(elev)

    # --- rotating turntable base ring on the command-deck roof ---
    section(m, cx, cy, [(z0, 2.55), (z0 + 0.45, 2.45)], steel, (16, 12, 8)[lod], math.pi / 16)
    section(m, cx, cy, [(z0 + 0.45, 2.35), (z0 + 0.62, 2.15)], dark, (16, 12, 8)[lod], math.pi / 16)

    # --- open latticed pedestal truss (four battered legs) ---
    z_leg0, z_leg1 = z0 + 0.55, z0 + 3.55
    r0, r1 = 1.95, 1.15
    legs = 4
    leg_pts = [(math.cos(math.pi / 4 + math.tau * i / legs),
                math.sin(math.pi / 4 + math.tau * i / legs)) for i in range(legs)]
    for u, v in leg_pts:
        a = (cx + r0 * u, cy + r0 * v, z_leg0)
        b = (cx + r1 * u, cy + r1 * v, z_leg1)
        m.beam(a, b, 0.20, steel, sides=4, end_width=0.14)
    if lod < 2:
        for k in (0.34, 0.68):
            zz = z_leg0 + (z_leg1 - z_leg0) * k
            rr = r0 + (r1 - r0) * k
            ring = [(cx + rr * math.cos(math.pi / 4 + math.tau * i / legs),
                     cy + rr * math.sin(math.pi / 4 + math.tau * i / legs), zz) for i in range(legs)]
            for i in range(legs):
                m.beam(ring[i], ring[(i + 1) % legs], 0.09, steel, sides=4)
            if lod == 0:
                for i in range(legs):
                    j = (i + 1) % legs
                    m.beam(ring[i], (ring[j][0], ring[j][1], zz - (z_leg1 - z_leg0) * 0.30),
                           0.07, steel, sides=4)

    # --- armoured rotating cabin & crew platform ---
    section(m, cx, cy, [(z_leg1, 1.72), (z_leg1 + 0.25, 1.80), (z_leg1 + 1.55, 1.66)],
            steel_lt, (14, 10, 8)[lod], math.pi / 14)
    if lod < 2:
        for i in range(6):
            a = math.tau * i / 6
            m.block(cx + 1.62 * math.cos(a), cy + 1.62 * math.sin(a), z_leg1 + 0.95,
                    0.34, 0.34, 0.26, dark)
    section(m, cx, cy, [(z_leg1 + 1.55, 1.86), (z_leg1 + 1.92, 1.90)], steel,
            (16, 12, 8)[lod], math.pi / 16)   # turntable bearing

    # --- counterweight arm opposite the dish ---
    arm_len = 2.5
    m.beam((cx, cy, z_leg1 + 1.9), (cx - arm_len * nx, cy - arm_len * ny, z_leg1 + 1.9),
           0.24, steel, sides=4, end_width=0.18)
    if lod < 2:
        m.block(cx - arm_len * nx, cy - arm_len * ny, z_leg1 + 1.55, 0.85, 0.85, 0.75, dark)

    # --- segmented parabolic dish (front concave toward +normal) ---
    dz_c = z0 + 5.672
    segs = (20, 14, 9)[lod]
    rings = [(3.70, 0.00), (3.28, 0.22), (2.52, 0.62), (1.52, 1.00), (0.42, 1.20)]

    def dish_pt(r, a, depth):
        ca, sa = math.cos(a), math.sin(a)
        return (
            cx + r * (ca * ux + sa * vx) + depth * nx,
            cy + r * (ca * uy + sa * vy) + depth * ny,
            dz_c + r * (ca * uz + sa * vz) + depth * nz,
        )

    front, back = [], []
    for rr, dd in rings:
        for i in range(segs):
            a = math.tau * i / segs
            front.append(dish_pt(rr, a, dd))
            back.append(dish_pt(rr, a, dd - 0.20))
    faces = []
    off = len(front)
    for k in range(len(rings) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j, (k + 1) * segs + i))
            faces.append((off + k * segs + j, off + k * segs + i,
                          off + (k + 1) * segs + i, off + (k + 1) * segs + j))
    last = len(rings) - 1
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((last * segs + i, last * segs + j, off + last * segs + j, off + last * segs + i))
    faces.append(tuple(range(segs)))                     # outer hub (rim)
    faces.append(tuple(reversed(range(off, off + segs))))  # inner hub
    start = len(m.verts)
    m.verts.extend(front + back)
    m.add_faces(start, faces, dish, smooth=True)

    # radial stiffening ribs on the rear of the dish
    if lod < 2:
        n_ribs = 10 if lod == 0 else 6
        for i in range(n_ribs):
            a = math.tau * i / n_ribs
            m.beam(dish_pt(0.55, a, 1.10), dish_pt(3.62, a, 0.04), 0.10, steel, sides=4)

    # mounting yoke from the turntable bearing to the dish back
    m.beam((cx, cy, z_leg1 + 1.92), (cx - 0.30 * nx, cy - 0.30 * ny, dz_c - 0.55 * nz),
           0.62, steel, sides=6, end_width=0.46)
    if lod < 2:
        m.beam((cx, cy, z_leg1 + 1.5), (cx, cy, dz_c - 1.0), 0.18, steel, sides=4)

    # --- focus feed horn on three struts ---
    focus = (cx + 3.05 * nx, cy + 3.05 * ny, dz_c + 3.05 * nz)
    horn_a = (focus[0] - 0.35 * nx, focus[1] - 0.35 * ny, focus[2] - 0.35 * nz)
    horn_b = (focus[0] + 0.55 * nx, focus[1] + 0.55 * ny, focus[2] + 0.55 * nz)
    m.beam(horn_a, horn_b, 0.26, steel_lt, sides=6, end_width=0.44)
    for i in range(3):
        a = math.tau * i / 3
        rim = dish_pt(3.55, a, 0.02)
        m.beam(rim, horn_b, 0.075, steel, sides=4)


def build(m, lod):
    mats = make_materials()
    conc = mats["conc"]
    conc_lt = mats["conc_lt"]
    dark_c = mats["conc_dk"]
    top_c = mats["conc_top"]
    stain = mats["stain"]
    plinth = mats["plinth"]
    steel = mats["steel"]
    dark = mats["dark"]

    # --- 1. Deep footing, battered base and main shaft ---
    m.prism([(x, y, BASE) for x, y in chamfer_ring(24.60, 11.10, 2.0)],
            [(x, y, -9.4) for x, y in chamfer_ring(24.60, 11.10, 2.0)], plinth)
    m.prism([(x, y, -9.4) for x, y in chamfer_ring(24.25, 10.85, 2.0)],
            [(x, y, 3.1) for x, y in chamfer_ring(23.35, 9.75, 1.7)], plinth)
    m.block(0.0, 0.0, 3.1, 46.4, 19.4, 30.7, conc)
    # Slightly proud foot course where the shaft meets the plinth
    m.block(0.0, 0.0, 3.1, 46.7, 19.7, 0.55, dark_c)

    # Multi-lift poured-concrete formwork banding (alternating lift tones)
    bands = 11
    for k in range(bands):
        z = 5.0 + k * 2.62
        mat = conc_lt if k % 2 == 0 else dark_c
        for sy in (-1, 1):
            m.block(0.0, sy * 9.73, z, 46.62, 0.14, 0.26, mat)
        for sx in (-1, 1):
            m.block(sx * 23.32, 0.0, z, 0.14, 19.46, 0.26, mat)
    # Weathering / rain streaks down the long faces
    if lod < 2:
        for u in (-19.0, -11.5, -3.5, 6.0, 14.5, 20.0):
            for sy in (-1, 1):
                m.block(u, sy * 9.72, 2.6, 0.9, 0.10, 25.5, stain)
        for u in (-19.0, -9.0, 2.0, 12.0, 20.5):
            m.block(u, -9.72, 2.6, 0.55, 0.10, 12.0, stain)

    # --- 2. External blast stair turrets on the north and south flanks ---
    for tx, ty, tw, td in ((-15.5, 9.55, 3.4, 3.6), (14.0, -9.55, 3.2, 3.6)):
        ring0 = [(tx + x, ty + y) for x, y in chamfer_ring(tw / 2, td / 2, 0.55)]
        for z0, z1, inset in ((-8.5, 0.5, 0.10), (0.5, 20.0, 0.0), (20.0, 30.6, 0.10)):
            m.prism([(x, y, z0) for x, y in ring0],
                    [(tx + (x - tx) * (1 - inset / (tw / 2)), ty + (y - ty) * (1 - inset / (td / 2)), z1)
                     for x, y in ring0], conc if z1 < 20.0 else conc_lt)
        if lod < 2:
            for z in (4.5, 10.5, 16.5, 22.5, 27.0):
                m.block(tx, ty + (td / 2 + 0.02) * (1 if ty > 0 else -1), z, 0.75, 0.10, 1.25, dark)
        # concrete stair head-house cap
        m.prism([(x, y, 30.6) for x, y in ring0],
                [(tx + (x - tx) * 0.86, ty + (y - ty) * 0.86, 32.0) for x, y in ring0], dark_c)

    # --- 3. Projecting chamfered observation / blast gallery on corbels ---
    g0 = chamfer_ring(24.75, 11.25, 2.7)
    g1 = chamfer_ring(24.95, 11.35, 2.5)
    m.prism([(x, y, 25.1) for x, y in g0], [(x, y, 27.4) for x, y in g1], conc_lt)
    # deep shadow reveal under the cantilever + corbels
    m.prism([(x, y, 24.55) for x, y in chamfer_ring(24.0, 10.6, 2.4)],
            [(x, y, 25.1) for x, y in g0], dark_c)
    if lod < 2:
        for sy in (-1, 1):
            for u in range(-21, 22, 3):
                m.block(u, sy * 10.55, 24.35, 0.75, 1.05, 0.85, conc, top=(0.55, 0.55))
        for sx in (-1, 1):
            for v in range(-8, 9, 4):
                m.block(sx * 23.9, v, 24.35, 1.05, 0.75, 0.85, conc, top=(0.55, 0.55))
    # gallery parapet with a continuous dark embrasure slot
    p0 = chamfer_ring(24.95, 11.35, 2.5)
    m.prism([(x, y, 27.4) for x, y in p0], [(x, y, 28.35) for x, y in p0], conc)
    m.prism([(x, y, 27.45) for x, y in chamfer_ring(25.02, 11.42, 2.5)],
            [(x, y, 27.82) for x, y in chamfer_ring(25.02, 11.42, 2.5)], dark)
    # steel railing on the gallery walkway
    if lod == 0:
        for sy in (-1, 1):
            for u in range(-22, 23, 2):
                m.beam((u, sy * 11.05, 28.35), (u, sy * 11.05, 29.15), 0.06, steel, sides=4)
            m.beam((-24.0, sy * 11.05, 29.12), (24.0, sy * 11.05, 29.12), 0.07, steel, sides=4)
            m.beam((-24.0, sy * 11.05, 28.72), (24.0, sy * 11.05, 28.72), 0.06, steel, sides=4)

    # --- 4. Recessed embrasures with heavy steel shutters, lintels and sills ---
    if lod < 2:
        rows = (7.6, 13.4, 19.2, 24.0) if lod == 0 else (9.0, 17.0, 23.4)
        cols = (-18.5, -11.0, -3.5, 4.0, 11.5, 18.5) if lod == 0 else (-15.0, -5.0, 5.0, 15.0)
        end_cols = (-6.0, -2.0, 2.0, 6.0) if lod == 0 else (-4.0, 0.0, 4.0)
        for r_i, z in enumerate(rows):
            for c_i, u in enumerate(cols):
                for sy in (-1, 1):
                    embrasure(m, 0, u, sy * 9.70, sy, z, 1.55, 2.15, mats,
                              shutter=0.55 if (r_i + c_i) % 3 else 0.0)
            for c_i, v in enumerate(end_cols):
                for sx in (-1, 1):
                    embrasure(m, 1, v, sx * 23.20, sx, z, 1.45, 2.05, mats,
                              shutter=0.55 if (r_i + c_i) % 2 else 0.0)
    # armored entrance hoods on the south face
    for sy in (-1, 1):
        m.block(0.0, sy * 10.15, BASE, 8.2, 3.2, -BASE + 6.5, dark_c)
        m.block(0.0, sy * 11.28, 0.4, 3.6, 0.32, 3.9, dark)
        m.block(0.0, sy * 11.10, 4.35, 4.1, 0.55, 0.6, conc_lt)

    # --- 5. Upper command deck & central armoured fire-control blockhouse ---
    m.block(0.0, 0.0, 33.8, 46.6, 19.6, 0.55, top_c)
    # parapet walls between the deck corners, with embrasure gaps
    for sy in (-1, 1):
        m.block(0.0, sy * 9.05, 34.35, 46.6, 1.0, 2.25, conc)
    for sx in (-1, 1):
        m.block(sx * 22.8, 0.0, 34.35, 1.0, 19.4, 2.25, conc)
    if lod < 2:
        for sy in (-1, 1):
            for u in range(-18, 19, 4):
                m.block(u, sy * 9.58, 35.2, 1.5, 0.14, 0.95, dark)
        for sx in (-1, 1):
            for v in range(-6, 7, 3):
                m.block(sx * 23.33, v, 35.2, 0.14, 1.3, 0.95, dark)

    # central blockhouse
    m.block(0.0, 0.0, 34.0, 16.8, 12.8, 5.4, conc)
    m.block(0.0, 0.0, 39.4, 17.4, 13.4, 0.4, top_c)
    m.block(0.0, 0.0, 34.0, 17.2, 13.2, 0.35, dark_c)
    # observation slit band, partly shuttered
    if lod < 2:
        for sy in (-1, 1):
            m.block(0.0, sy * 6.44, 37.15, 11.4, 0.10, 0.9, dark)
            for u in (-4.4, -1.4, 1.4, 4.4):
                m.block(u, sy * 6.52, 37.15, 1.35, 0.10, 0.9, steel)
        for sx in (-1, 1):
            m.block(sx * 8.44, 0.0, 37.15, 0.10, 9.4, 0.9, dark)
            for v in (-3.2, 0.0, 3.2):
                m.block(sx * 8.52, v, 37.15, 0.10, 1.15, 0.9, steel)
    # roof access hatch & vent stacks
    m.block(-5.6, -3.4, 39.8, 1.8, 1.6, 0.7, steel)
    m.block(5.8, 3.6, 39.8, 1.1, 1.1, 1.4, dark_c)
    # concrete blast wall between deck and radar platform
    m.block(0.0, 5.4, 39.8, 12.0, 0.7, 1.5, dark_c)

    # --- 6. Armoured rangefinder cupolas on the deck wings ---
    for sx in (-1, 1):
        cx = sx * 16.2
        n_s = (12, 9, 6)[lod]
        section(m, cx, 0.0, [(34.2, 3.25), (35.7, 3.05), (37.6, 2.95)], conc, n_s, math.pi / n_s)
        section(m, cx, 0.0, [(37.6, 2.98), (38.12, 2.98)], dark, n_s, math.pi / n_s)
        section(m, cx, 0.0, [(38.12, 2.95), (38.75, 2.65), (39.35, 1.75), (39.62, 0.35)],
                top_c, n_s, math.pi / n_s)
        if lod < 2:
            for i in range(6):
                a = math.tau * i / 6
                m.block(cx + 2.94 * math.cos(a), 2.94 * math.sin(a), 37.72,
                        0.6, 0.6, 0.34, steel)
        # armoured optics hood projecting from the cupola
        m.beam((cx, 0.0, 38.4), (cx + sx * 1.6, 0.0, 38.4), 0.9, steel, sides=6, end_width=0.55)
    # steel walkway with railings along the inner deck edge
    if lod < 2:
        for sy in (-1, 1):
            m.block(0.0, sy * 6.85, 34.2, 42.0, 0.7, 0.10, steel)
            for u in range(-20, 21, 3):
                m.beam((u, sy * 7.0, 34.3), (u, sy * 7.0, 35.25), 0.055, steel, sides=4)
            m.beam((-20.0, sy * 7.0, 35.2), (20.0, sy * 7.0, 35.2), 0.06, steel, sides=4)

    # --- 7. FuMG 65 Wuerzburg-Riese radar on the central platform ---
    add_wuerzburg_riese(m, 0.0, 0.0, DECK, mats, lod)


if __name__ == "__main__":
    export("flakturm-zoo-l", SIZE, build)
