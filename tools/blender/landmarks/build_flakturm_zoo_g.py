"""Flakturm I Zoo — G-Tower (Gefechtsturm), Berlin (spec 0010 R09, germany-north-1944).

Friedrich Tamms, built Oct 1940 - Apr 1941 (Generation-1 heavy reinforced-concrete
anti-aircraft fortress, 70.5 x 70.5 m footprint, ~39 m roof deck, walls 2.5-3.5 m
thick, roof 3.5-5 m thick, four corner heavy gun bastions carrying twin 12.8 cm
FlaK 40 Zwilling mounts, wrap-around cantilevered light-flak gallery).

Mid-1944 state: fully operational and intact (demolished by British Royal Engineers
in 1947-48; absent from modern OSM). Plain utilitarian wartime concrete only — no
flags, banners or regime markings.

Round 43 (wave 43E, model-only polish) rebuilds the G-Tower inside the unchanged
70.5 x 70.5 m placement, 355 deg heading, -14.0 m footing and 45.5 m gun apex:
multi-lift poured-concrete formwork banding with rain staining, stepped gallery
decks with parapets and steel railings, four cantilevered octagonal corner gun
bastions on corbelled galleries, fully articulated twin 12.8 cm FlaK 40 Zwilling
mounts (turntables, armoured shields, elevating cradles, twin barrels with recoil
reculperators and muzzle brakes, blast screens and ready-ammunition lockers),
recessed casemate embrasures with heavy steel blast shutters, lintels and sills,
lower flak/ammunition/searchlight aprons, concrete stair turrets and hoist ribs,
and rooftop fire-control shelters with armoured rangefinder cupolas, periscope
masts and a small Wuerzburg director.  The Grade/apex/placement contract is
identical to the previous build.

Placement: manual rectangle (the Grodno/Brest pattern) at the historical Zoo north
site (52.50955 N, 13.33670 E, 70.5 x 70.5 m, heading 355 deg), paired with the
detached L-Tower (flakturm-zoo-l) ~195 m north across the Landwehrkanal.

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 41.41 m MSL,
local urban/tree DSM span ~14.9 m). Deep -14.0 m concrete footings with no flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (70.500, 70.500)
BASE = -14.0
DECK = 39.1
APEX = 45.5          # muzzle crown of the twin 12.8 cm FlaK 40 barrels


def make_materials():
    return {
        "conc": material("FlakConcrete", (0.166, 0.164, 0.157), 0.94),
        "conc_lt": material("FlakConcreteLift", (0.196, 0.193, 0.184), 0.93),
        "conc_dk": material("FlakConcreteDark", (0.121, 0.119, 0.113), 0.95),
        "conc_top": material("FlakConcreteDeck", (0.205, 0.202, 0.192), 0.92),
        "stain": material("FlakConcreteStain", (0.092, 0.091, 0.086), 0.96),
        "plinth": material("FlakPlinth", (0.103, 0.102, 0.096), 0.96),
        "steel": material("FlakSteel", (0.070, 0.076, 0.080), 0.54, metallic=0.62),
        "steel_lt": material("FlakSteelLight", (0.116, 0.122, 0.124), 0.50, metallic=0.58),
        "dark": material("ShutterRecess", (0.026, 0.028, 0.034), 0.86),
    }


def chamfer_ring(hx, hy, c):
    """Counter-clockwise chamfered rectangle ring (viewed from +Z)."""
    return [(-hx + c, -hy), (hx - c, -hy), (hx, -hy + c), (hx, hy - c),
            (hx - c, hy), (-hx + c, hy), (-hx, hy - c), (-hx, -hy + c)]


def radial_box(m, cx, cy, a, r, z, w, d, h, mat):
    """Axis-tangential box centred on a circle: merlon, corbel or bracket."""
    ca, sa = math.cos(a), math.sin(a)

    def ring(zz):
        return [(cx + ca * r - sa * du + ca * dv,
                 cy + sa * r + ca * du + sa * dv, zz)
                for du, dv in ((-w / 2, -d / 2), (w / 2, -d / 2),
                               (w / 2, d / 2), (-w / 2, d / 2))]
    m.prism(ring(z), ring(z + h), mat)


def local_box(m, cx, cy, yaw, z, u0, u1, v0, v1, h, mat):
    """Box in a yaw-rotated local frame (u forward, v sideways)."""
    c, s = math.cos(yaw), math.sin(yaw)

    def pt(u, v, zz):
        return (cx + u * c - v * s, cy + u * s + v * c, zz)
    lo = [pt(u0, v0, z), pt(u1, v0, z), pt(u1, v1, z), pt(u0, v1, z)]
    m.prism(lo, [(x, y, z + h) for x, y, _ in lo], mat)


def embrasure(m, axis, u, face, sign, z, wide, tall, mats, *, shutter=0.55):
    """Recessed slit with a dark inner void, heavy steel shutter, lintel and sill."""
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


def add_twin_flak40(m, cx, cy, z0, yaw_rad, mats, lod):
    """12.8 cm FlaK 40 Zwilling twin heavy AA gun on the corner gun-tub deck."""
    steel = mats["steel"]
    steel_lt = mats["steel_lt"]
    dark = mats["dark"]
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)

    def pt(u, v, z):
        return (cx + u * c - v * s, cy + u * s + v * c, z)

    # Armoured turntable ring and rotating carriage.
    n = (14, 10, 8)[lod]
    section(m, cx, cy, [(z0, 2.75), (z0 + 0.35, 2.55), (z0 + 0.72, 2.30)],
            steel, n, math.pi / n)
    section(m, cx, cy, [(z0 + 0.72, 2.18), (z0 + 0.92, 2.02)], dark, n, math.pi / n)

    # Boxy armoured splinter shield around the gun crew (sloped top).
    lo = [pt(-2.0, -2.35, z0 + 0.78), pt(1.7, -2.35, z0 + 0.78),
          pt(1.7, 2.35, z0 + 0.78), pt(-2.0, 2.35, z0 + 0.78)]
    hi = [pt(-1.8, -2.15, z0 + 2.62), pt(1.5, -2.15, z0 + 2.62),
          pt(1.5, 2.15, z0 + 2.62), pt(-1.8, 2.15, z0 + 2.62)]
    m.prism(lo, hi, steel)
    # Shield stiffener ribs and vision/loading ports.
    if lod < 2:
        for v in (-1.55, -0.55, 0.55, 1.55):
            m.beam(pt(0.0, v, z0 + 1.0), pt(0.0, v, z0 + 2.55), 0.10, steel_lt, sides=4)
        for v in (-1.0, 1.0):
            m.block(*pt(1.72, v, z0 + 1.95)[:2], z0 + 1.95, 0.12, 0.60, 0.52, dark)
    # Trunnion cradle, elevating gear and counter-recoil springs.
    m.beam(pt(-0.4, 0.0, z0 + 2.35), pt(1.2, 0.0, z0 + 3.35), 0.85, steel_lt,
           sides=8 if lod < 2 else 6, end_width=0.55)
    for side in (-0.78, 0.78):
        m.beam(pt(-0.2, side, z0 + 2.22), pt(0.9, side, z0 + 3.10), 0.34, steel,
               sides=6, end_width=0.24)

    # Twin long 12.8 cm barrels, elevated ~42 deg toward the outer quadrant.
    muzzle = 6.42
    for side in (-0.78, 0.78):
        a = pt(0.9, side, z0 + 2.55)
        b = pt(muzzle, side, z0 + 6.30)          # muzzle crown ~45.52 m
        m.beam(a, b, 0.30, steel, sides=(10, 8, 6)[lod], end_width=0.21)
        if lod < 2:
            # Recoil recuperator housing, cradle sleeve and muzzle brake.
            m.beam(pt(0.5, side, z0 + 2.20), pt(2.8, side, z0 + 3.95), 0.44, steel,
                   sides=6, end_width=0.34)
            m.beam(pt(muzzle - 0.75, side, z0 + 6.12), pt(muzzle + 0.28, side, z0 + 6.345),
                   0.36, steel_lt, sides=6, end_width=0.29)
            for u in (3.4, 4.6, 5.6):
                m.beam(pt(u, side, z0 + 3.15 + 0.42 * (u - 0.9)),
                       pt(u + 0.14, side, z0 + 3.15 + 0.42 * (u - 0.9)), 0.40, steel,
                       sides=6, end_width=0.40)
    # Gunner seats and hand wheels.
    if lod == 0:
        for v in (-1.5, 1.5):
            m.block(*pt(-1.65, v, z0 + 0.95)[:2], z0 + 0.95, 0.55, 0.55, 0.55, steel)
        for v in (-2.3, 2.3):
            m.beam(pt(0.3, v, z0 + 1.75), pt(0.55, v * 0.82, z0 + 2.15), 0.16, steel_lt,
                   sides=8)

    # Side blast screens and rear splinter wall, seated on the gun-tub deck.
    for v in (-3.15, 3.15):
        local_box(m, cx, cy, yaw_rad, z0 + 0.06, -1.5, 2.5, v - 0.10, v + 0.10,
                  2.85, steel)
        if lod < 2:
            local_box(m, cx, cy, yaw_rad, z0 + 0.06, 2.45, 2.65, -3.15, 3.15,
                      2.15, steel)
    if lod < 2:
        local_box(m, cx, cy, yaw_rad, z0 + 0.06, -2.36, -2.14, -2.45, 2.45,
                  1.65, steel)
    # Ready-ammunition lockers on the turntable deck.
    for v in (-2.2, 2.2):
        local_box(m, cx, cy, yaw_rad, z0 + 0.72, -1.1, -0.2, v - 0.35, v + 0.35,
                  1.05, mats["conc_dk"])


def build(m, lod):
    mats = make_materials()
    conc = mats["conc"]
    conc_lt = mats["conc_lt"]
    dark_c = mats["conc_dk"]
    top_c = mats["conc_top"]
    stain = mats["stain"]
    plinth = mats["plinth"]
    steel = mats["steel"]
    steel_lt = mats["steel_lt"]
    dark = mats["dark"]

    # --- 1. Deep reinforced-concrete foundation & battered base plinth -----
    m.block(0.0, 0.0, BASE, 62.0, 62.0, -BASE + 4.5, plinth)
    corner_c = 25.4   # corner bastion centre; gallery flare reaches +-37.8
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(sx * corner_c, sy * corner_c, BASE, 19.6, 19.6, -BASE + 4.5, plinth)
    # Battered foot course and a deep shadow reveal at grade.
    m.block(0.0, 0.0, -2.4, 63.0, 63.0, 2.4, plinth, top=(61.0, 61.0))
    m.block(0.0, 0.0, 0.0, 61.2, 61.2, 0.55, dark_c)

    # --- 1b. Lower flak ammunition / searchlight aprons between bastions --
    # Kept inside the 62 m base footprint so the plan union is unchanged.
    for sgn in (-1, 1):
        m.block(0.0, sgn * 27.2, 0.2, 26.0, 5.8, 2.2, conc)
        m.block(sgn * 27.2, 0.0, 0.2, 5.8, 26.0, 2.2, conc)
        m.block(0.0, sgn * 30.0, 2.3, 26.0, 0.28, 0.42, top_c)
        m.block(sgn * 30.0, 0.0, 2.3, 0.28, 26.0, 0.42, top_c)
        # Recessed searchlight bays and ammunition niches under the apron lip.
        if lod < 2:
            for u in (-9.0, -3.0, 3.0, 9.0):
                m.block(u, sgn * 30.05, 0.55, 3.6, 0.22, 1.35, dark)
                m.block(sgn * 30.05, u, 0.55, 0.22, 3.6, 1.35, dark)
        # Searchlight platform rails seated on the apron coping.
        if lod == 0:
            for u in range(-11, 12, 3):
                m.beam((u, sgn * 30.0, 2.72), (u, sgn * 30.0, 3.35), 0.07, steel, sides=4)
            m.beam((-12.5, sgn * 30.0, 3.30), (12.5, sgn * 30.0, 3.30), 0.08, steel)

    # --- 2. Main monolithic concrete body (60.4 x 60.4 m, z = 4.5 .. 34.5) -
    m.block(0.0, 0.0, 4.5, 60.4, 60.4, 30.0, conc)
    # Multi-lift poured-concrete formwork banding.
    bands = 11
    for k in range(bands):
        z = 5.4 + k * 2.64
        mat = conc_lt if k % 2 == 0 else dark_c
        for sy in (-1, 1):
            m.block(0.0, sy * 30.22, z, 60.52, 0.16, 0.30, mat)
        for sx in (-1, 1):
            m.block(sx * 30.22, 0.0, z, 0.16, 60.52, 0.30, mat)
    # Weathering / rain streaks down the long faces.
    if lod < 2:
        for u in (-26.0, -19.5, -12.5, -5.0, 3.0, 10.5, 18.0, 25.0):
            for sy in (-1, 1):
                m.block(u, sy * 30.21, 4.7, 1.15, 0.11, 29.0, stain)
        for u in (-25.0, -15.0, -4.0, 7.0, 17.0, 25.5):
            m.block(u, -30.21, 4.7, 0.70, 0.11, 14.0, stain)

    # Stairwell and ammunition-hoist ribs (vertical projecting piers).
    for sx in (-1, 1):
        for u in (-21.0, -12.0, 0.0, 12.0, 21.0):
            m.block(u, sx * 30.45, 4.5, 0.85, 0.55, 29.8, conc_lt)
    for sy in (-1, 1):
        for v in (-21.0, -12.0, 0.0, 12.0, 21.0):
            m.block(sy * 30.45, v, 4.5, 0.55, 0.85, 29.8, conc_lt)
    # External stair turrets with dark stair slots and head-houses.
    for tx, ty, tw, td in ((-16.5, 30.6, 4.2, 3.4), (17.0, -30.6, 4.2, 3.4)):
        ring0 = [(tx + x, ty + y) for x, y in chamfer_ring(tw / 2, td / 2, 0.55)]
        m.prism([(x, y, 1.0) for x, y in ring0],
                [(x, y, 31.5) for x, y in ring0], conc_lt)
        m.prism([(x, y, 31.5) for x, y in ring0],
                [(tx + (x - tx) * 0.84, ty + (y - ty) * 0.84, 33.2) for x, y in ring0],
                dark_c)
        if lod < 2:
            for z in (5.5, 10.0, 14.5, 19.0, 23.5, 27.5):
                m.block(tx, ty, z, 0.75, 0.12, 1.20, dark)

    # --- 3. Recessed casemate embrasures with heavy steel shutters ---------
    if lod < 2:
        rows = (8.0, 14.2, 20.4, 26.2) if lod == 0 else (9.2, 17.0, 25.0)
        cols = (-24.0, -18.0, -12.0, -6.0, 0.0, 6.0, 12.0, 18.0, 24.0) if lod == 0 \
            else (-20.0, -10.0, 0.0, 10.0, 20.0)
        for r_i, z in enumerate(rows):
            for c_i, u in enumerate(cols):
                for sy in (-1, 1):
                    embrasure(m, 0, u, sy * 30.20, sy, z, 1.55, 2.15, mats,
                              shutter=0.55 if (r_i + c_i) % 3 else 0.0)
                for sx in (-1, 1):
                    embrasure(m, 1, u, sx * 30.20, sx, z, 1.55, 2.15, mats,
                              shutter=0.55 if (r_i + c_i + 1) % 3 else 0.0)
    # Armoured entrance bunker hoods on the north and south faces.
    for sy in (-1, 1):
        m.block(0.0, sy * 31.6, BASE, 9.6, 3.6, -BASE + 6.8, dark_c)
        m.block(0.0, sy * 33.45, 0.2, 4.4, 0.30, 4.4, dark)
        m.block(0.0, sy * 33.05, 4.6, 5.1, 0.55, 0.65, conc_lt)
        if lod < 2:
            for u in (-1.5, 1.5):
                m.block(u, sy * 33.50, 0.6, 1.4, 0.18, 3.2, steel)

    # --- 4. Four massive corner gun bastions (z = 4.5 .. 39.1 m) -----------
    c_sides = (16, 12, 8)[lod]
    for sx in (-1, 1):
        for sy in (-1, 1):
            bx, by = sx * corner_c, sy * corner_c
            # Lower square-chamfered shaft.
            section(m, bx, by, [(4.5, 10.6), (27.2, 10.4)], conc, c_sides,
                    math.pi / c_sides)
            # Corbel table under the cantilevered gallery.
            if lod < 2:
                n_corb = 16 if lod == 0 else 10
                for i in range(n_corb):
                    a = math.pi / n_corb + math.tau * i / n_corb
                    radial_box(m, bx, by, a, 10.9, 25.9, 0.85, 0.95, 1.35, dark_c)
            # Cantilevered wrap-around light-flak gallery ("Schwalbennest").
            section(m, bx, by, [
                (27.2, 10.4), (28.0, 12.6), (29.8, 12.6), (30.0, 11.4),
            ], dark_c, c_sides, math.pi / c_sides)
            # Gallery parapet rim and steel railing.
            section(m, bx, by, [(29.8, 11.2), (30.08, 11.2)], top_c, c_sides,
                    math.pi / c_sides)
            if lod == 0:
                for i in range(16):
                    a = math.tau * i / 16
                    px, py = bx + 11.7 * math.cos(a), by + 11.7 * math.sin(a)
                    m.beam((px, py, 30.0), (px, py, 31.05), 0.075, steel, sides=4)
                for i in range(16):
                    a0, a1 = math.tau * i / 16, math.tau * (i + 1) / 16
                    m.beam((bx + 11.7 * math.cos(a0), by + 11.7 * math.sin(a0), 31.0),
                           (bx + 11.7 * math.cos(a1), by + 11.7 * math.sin(a1), 31.0),
                           0.08, steel)
            # Upper heavy gun bastion turret rising to the 39.1 m deck.
            section(m, bx, by, [(29.8, 9.8), (38.4, 9.7)], conc, c_sides,
                    math.pi / c_sides)
            # Armoured observation slit band on the turret.
            if lod < 2:
                for i in range(8 if lod == 0 else 6):
                    a = math.pi / 8 + math.tau * i / (8 if lod == 0 else 6)
                    radial_box(m, bx, by, a, 9.72, 33.4, 1.15, 0.12, 0.72, dark)
                    radial_box(m, bx, by, a, 9.80, 33.32, 0.72, 0.14, 0.88, steel)
            # Thick armoured concrete gun-tub parapet rim.
            section(m, bx, by, [(38.4, 9.9), (39.1, 9.9)], top_c, c_sides,
                    math.pi / c_sides)
            # Ready-use ammunition locker bunkers flanking the gun tub.
            if lod < 2:
                m.block(bx - sx * 6.5, by, 35.0, 3.2, 5.2, 3.6, dark_c)
                m.block(bx, by - sy * 6.5, 35.0, 5.2, 3.2, 3.6, dark_c)
            # Twin 12.8 cm FlaK 40 Zwilling mount pointing outward.
            yaw = math.atan2(sy, sx)
            add_twin_flak40(m, bx, by, 39.05, yaw, mats, lod)

    # --- 5. Wrap-around light-flak gallery along the four curtain faces ----
    for sgn in (-1, 1):
        for along in (0, 1):
            cx, cy = (0.0, sgn * 31.6) if along == 0 else (sgn * 31.6, 0.0)
            w, l = (42.0, 3.8) if along == 0 else (3.8, 42.0)
            m.block(cx, cy, 27.2, w, l, 1.30, dark_c)
            m.block(cx, cy + (0 if along == 0 else 0), 28.5, w, l, 1.50, conc)
            # Parapet and dark embrasure slot.
            m.block(cx, cy, 28.5, w + (1.0 if along == 0 else 0),
                    l + (0 if along == 0 else 1.0), 1.5, conc)
            # Projecting rectangular light-flak sponsons at the curtain midpoints.
            if along == 0:
                m.block(0.0, sgn * 34.4, 27.5, 8.8, 2.4, 2.5, conc)
                m.block(0.0, sgn * 35.25, 28.0, 7.2, 0.35, 1.85, dark)
            else:
                m.block(sgn * 34.4, 0.0, 27.5, 2.4, 8.8, 2.5, conc)
                m.block(sgn * 35.25, 0.0, 28.0, 0.35, 7.2, 1.85, dark)

    # --- 6. Main roof deck & central command / ammunition blockhouse ------
    m.block(0.0, 0.0, 34.5, 58.0, 58.0, 0.65, top_c)
    # Perimeter roof parapet walls between the corner bastions.
    for sgn in (-1, 1):
        m.block(0.0, sgn * 29.5, 34.5, 36.0, 1.4, 2.1, conc)
        m.block(sgn * 29.5, 0.0, 34.5, 1.4, 36.0, 2.1, conc)
    # Central armoured command / hoist penthouse.
    m.block(0.0, 0.0, 35.0, 20.0, 20.0, 3.6, conc)
    m.block(0.0, 0.0, 38.6, 20.8, 20.8, 0.5, top_c)
    # Concrete blast partition walls dividing the upper deck.
    m.block(0.0, 0.0, 35.0, 32.0, 1.2, 2.2, dark_c)
    m.block(0.0, 0.0, 35.0, 1.2, 32.0, 2.2, dark_c)
    # Observation slit band of the command blockhouse, partly shuttered.
    if lod < 2:
        for sy in (-1, 1):
            m.block(0.0, sy * 10.06, 37.35, 14.4, 0.12, 0.90, dark)
            for u in (-5.0, -2.5, 0.0, 2.5, 5.0):
                m.block(u, sy * 10.15, 37.35, 0.95, 0.10, 0.90, steel)
        for sx in (-1, 1):
            m.block(sx * 10.06, 0.0, 37.35, 0.12, 14.4, 0.90, dark)
            for v in (-4.0, 0.0, 4.0):
                m.block(sx * 10.15, v, 37.35, 0.10, 1.15, 0.90, steel)
    # Roof access hatches and vent stacks.
    m.block(-6.0, -4.0, 39.1, 1.9, 1.7, 0.72, steel)
    m.block(6.2, 4.2, 39.1, 1.2, 1.2, 1.45, dark_c)
    m.block(3.4, -6.0, 39.1, 1.0, 1.0, 1.10, dark_c)

    # --- 7. Rooftop fire-control shelters and armoured rangefinder cupolas -
    for sy in (-1, 1):
        cy = sy * 16.0
        n_s = (12, 9, 6)[lod]
        section(m, 0.0, cy, [(34.2, 3.25), (35.7, 3.05), (37.55, 2.95)], conc,
                n_s, math.pi / n_s)
        section(m, 0.0, cy, [(37.55, 2.98), (38.05, 2.98)], dark, n_s, math.pi / n_s)
        section(m, 0.0, cy, [(38.05, 2.95), (38.68, 2.65), (39.28, 1.75), (39.55, 0.35)],
                top_c, n_s, math.pi / n_s)
        if lod < 2:
            for i in range(6):
                a = math.tau * i / 6
                m.block(2.94 * math.cos(a), cy + 2.94 * math.sin(a), 37.68,
                        0.60, 0.60, 0.34, steel)
        # Armoured optics hood projecting from the cupola.
        m.beam((0.0, cy, 38.35), (0.0, cy + sy * 1.65, 38.35), 0.95, steel,
               sides=6, end_width=0.55)
    # Central open-topped fire-control director shelter (Kommandogeraet).
    section(m, 0.0, 0.0, [(39.1, 4.35), (40.7, 4.10)], conc, (16, 12, 8)[lod],
            math.pi / 16)
    section(m, 0.0, 0.0, [(40.7, 4.18), (41.15, 4.18)], top_c, (16, 12, 8)[lod],
            math.pi / 16)
    if lod < 2:
        for i in range(12 if lod == 0 else 8):
            a = math.tau * i / (12 if lod == 0 else 8)
            radial_box(m, 0.0, 0.0, a, 4.18, 40.05, 0.95, 0.14, 0.75, dark)
    # Optical rangefinder bar and periscope masts.
    m.beam((-3.9, 0.0, 41.35), (3.9, 0.0, 41.35), 0.55, steel_lt, sides=8,
           end_width=0.40)
    for sx in (-1, 1):
        m.beam((sx * 2.2, 0.0, 41.4), (sx * 2.2, 0.0, 44.1), 0.16, steel_lt, sides=6)
        m.beam((sx * 2.2, -0.5, 43.9), (sx * 2.2, 0.5, 43.9), 0.09, steel, sides=4)
    # Small Wuerzburg director dish on a stub mast at the deck centre.
    add_wuerzburg_director(m, 0.0, -8.6, 39.1, mats, lod)

    # Steel walkways and railings along the inner deck edge.
    if lod < 2:
        for sy in (-1, 1):
            m.block(0.0, sy * 6.85, 34.2, 42.0, 0.70, 0.10, steel)
            for u in range(-20, 21, 3):
                m.beam((u, sy * 7.0, 34.3), (u, sy * 7.0, 35.25), 0.055, steel, sides=4)
            m.beam((-20.0, sy * 7.0, 35.2), (20.0, sy * 7.0, 35.2), 0.06, steel)


def add_wuerzburg_director(m, cx, cy, z0, mats, lod):
    """Small Wuerzburg fire-control director: pedestal, cabin and 3 m dish."""
    steel = mats["steel"]
    steel_lt = mats["steel_lt"]
    dark = mats["dark"]
    n = (12, 8, 6)[lod]
    section(m, cx, cy, [(z0, 1.45), (z0 + 0.30, 1.30), (z0 + 0.55, 1.12)], steel, n,
            math.pi / n)
    # Battered pedestal legs.
    for i in range(4):
        a = math.pi / 4 + math.tau * i / 4
        m.beam((cx + 1.20 * math.cos(a), cy + 1.20 * math.sin(a), z0 + 0.5),
               (cx + 0.72 * math.cos(a), cy + 0.72 * math.sin(a), z0 + 1.9),
               0.16, steel, sides=4, end_width=0.11)
    section(m, cx, cy, [(z0 + 1.9, 1.05), (z0 + 2.05, 1.12), (z0 + 2.75, 1.00)],
            steel_lt, n, math.pi / n)
    section(m, cx, cy, [(z0 + 2.75, 1.16), (z0 + 2.98, 1.18)], steel, n, math.pi / n)
    if lod < 2:
        for i in range(6):
            a = math.tau * i / 6
            m.block(cx + 1.02 * math.cos(a), cy + 1.02 * math.sin(a), z0 + 2.25,
                    0.25, 0.25, 0.20, dark)
    # Simple tilted parabolic dish on a yoke.
    elev, az = math.radians(28.0), math.radians(-125.0)
    nx, ny, nz = (math.cos(elev) * math.cos(az), math.cos(elev) * math.sin(az),
                  math.sin(elev))
    ux, uy, uz = -math.sin(az), math.cos(az), 0.0
    vx, vy, vz = -math.sin(elev) * math.cos(az), -math.sin(elev) * math.sin(az), math.cos(elev)
    center = (cx + 0.15 * nx, cy + 0.15 * ny, z0 + 3.55)
    segs = (12, 8, 5)[lod]
    rings = ((1.45, 0.0), (0.95, 0.30), (0.30, 0.55))
    front, back = [], []
    for rr, dd in rings:
        for i in range(segs):
            a = math.tau * i / segs
            px = center[0] + rr * (math.cos(a) * ux + math.sin(a) * vx) + dd * nx
            py = center[1] + rr * (math.cos(a) * uy + math.sin(a) * vy) + dd * ny
            pz = center[2] + rr * (math.cos(a) * uz + math.sin(a) * vz) + dd * nz
            front.append((px, py, pz))
            back.append((px - 0.13 * nx, py - 0.13 * ny, pz - 0.13 * nz))
    faces = []
    off = len(front)
    for k in range(len(rings) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
            faces.append((off + k * segs + j, off + k * segs + i,
                          off + (k + 1) * segs + i, off + (k + 1) * segs + j))
    last = len(rings) - 1
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((last * segs + i, last * segs + j, off + last * segs + j,
                      off + last * segs + i))
    faces.append(tuple(range(segs)))
    faces.append(tuple(reversed(range(off, off + segs))))
    start = len(m.verts)
    m.verts.extend(front + back)
    m.add_faces(start, faces, steel_lt, smooth=True)
    m.beam((cx, cy, z0 + 3.0), (center[0] - 0.2 * nx, center[1] - 0.2 * ny,
                              center[2] - 0.2 * nz), 0.34, steel, sides=6,
           end_width=0.24)


if __name__ == "__main__":
    export("flakturm-zoo-g", SIZE, build)
