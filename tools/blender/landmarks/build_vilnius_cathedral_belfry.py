"""Vilnius Cathedral Belfry (Varpines bokstas) — Vilnius, Lithuania (spec 0010 R20a, baltics-1944).

Detached 57 m bell tower standing on Cathedral Square SW of Vilnius Cathedral:
battered cylindrical medieval Lower Castle defensive tower base (14th c.)
supporting three stepped octagonal plastered stages (16th-19th c. belfry and
clock attic with four round black-and-gold clock dials), crowned by a dark-
copper Baroque ogee cupola, slender octagonal spire, and gilded cross reaching
57.0 m (52 m to roof base of cross finial).

Mid-1944 state: standing intact (survived the July 1944 Battle of Vilnius).
Round 41 (wave 41A, model-only polish) enriches the battered 14th-c. cylindrical
fortress base with moulded plinth rings, plaster/brick patina bands and deep
splayed loop embrasures; the three stepped octagonal stages gain chamfered
corner pilasters, moulded cornices/stringcourses, deep arched belfry openings
with louvered timber and bronze bell frames, and four gilded-rim clock dials;
the dark-copper Baroque cupola gains stepped ribs, an openwork octagonal lantern,
a slender spire and the gilded Latin cross.  Height 57.0 m, shaft 43.0 m,
65 deg heading and the existing ground-level footing are unchanged.

OSM anchor: way/81304730 (Varpines bokstas, man_made=tower, height=57) in
lithuania-261204.osm.pbf; oriented envelope 14.865 x 14.872 m, bearing
64.7381 deg.

Height source: europe-30m-tiles-1944 (tile 56,15; H0 = 95.18 m MSL, flat
Cathedral Square 94.69..95.68 m MSL). Deep -5.0 m footings.

Protected project asset (ADR-0015).  Photos consulted (none embedded):
  - File:Southern facade of Vilnius Cathedral.jpg (PD)
  - File:Vilnius Cathedral and Belfry (6369857717).jpg (CC BY 2.0)
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (14.865, 14.872)
BASE = -5.0
PH = math.pi / 8.0


def make_materials():
    return {
        # Matches Vilnius Cathedral muted warm ivory-cream plaster (linear RGB calibrated)
        "stucco": material("VilniusBelfryStucco", (0.37, 0.34, 0.285), 0.89),
        "stucco_light": material("VilniusBelfryStuccoLight", (0.44, 0.405, 0.345), 0.87),
        "stucco_dark": material("VilniusBelfryStuccoShade", (0.295, 0.268, 0.222), 0.91),
        "trim": material("VilniusBelfryTrim", (0.41, 0.38, 0.325), 0.87),
        "plinth": material("VilniusBelfryPlinth", (0.18, 0.165, 0.145), 0.94),
        "brick": material("VilniusBelfryBrickPatina", (0.255, 0.150, 0.095), 0.92),
        # Dark oxidized brown-patinated copper cupola & spire (per CC BY 2.0 photo)
        "copper": material("VilniusBelfryCopper", (0.105, 0.080, 0.068), 0.58, metallic=0.38),
        "copper_light": material("VilniusBelfryCopperRib", (0.165, 0.125, 0.095), 0.52, metallic=0.45),
        "gold": material("VilniusBelfryGold", (0.68, 0.52, 0.17), 0.28, metallic=0.84),
        "timber": material("VilniusBelfryLouvre", (0.150, 0.098, 0.058), 0.90),
        "bronze": material("VilniusBelfryBell", (0.175, 0.120, 0.052), 0.46, metallic=0.70),
        "dark": material("VilniusBelfryOpening", (0.032, 0.035, 0.042), 0.82),
    }


def lathe(m, cx, cy, levels, mat, sides, *, phase=0.0, smooth=False,
          cap_bottom=True, cap_top=True):
    rings = []
    for z, rr in levels:
        rings.append([(cx + rr * math.cos(phase + math.tau * i / sides),
                       cy + rr * math.sin(phase + math.tau * i / sides), z)
                      for i in range(sides)])
    verts = [p for ring in rings for p in ring]
    faces = []
    for k in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j,
                          (k + 1) * sides + j, (k + 1) * sides + i))
    if cap_bottom:
        faces.append(tuple(reversed(range(sides))))
    if cap_top:
        top = (len(rings) - 1) * sides
        faces.append(tuple(top + i for i in range(sides)))
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces, mat, smooth=smooth)


def oriented_trapezoid(m, cx, cy, nx, ny, tx, ty, z0, z1, half_t_in, half_t_out,
                       r_in, r_out, mat):
    lo = [(cx + tx * half_t_in - nx * r_in, cy + ty * half_t_in - ny * r_in, z0),
          (cx - tx * half_t_in - nx * r_in, cy - ty * half_t_in - ny * r_in, z0),
          (cx - tx * half_t_out + nx * r_out, cy - ty * half_t_out + ny * r_out, z0),
          (cx + tx * half_t_out + nx * r_out, cy + ty * half_t_out + ny * r_out, z0)]
    m.prism(lo, [(x, y, z1) for x, y, _ in lo], mat)


def tier_pilaster(m, radius, angle, z0, z1, mat, groove, steps=3):
    """Chamfered/paired corner pilaster on an octagonal stage (embedded at the corner)."""
    nx, ny = math.cos(angle), math.sin(angle)
    tx, ty = -ny, nx
    for k in range(steps):
        za = z0 + (z1 - z0) * k / steps
        zb = z0 + (z1 - z0) * (k + 1) / steps
        cx, cy = radius * nx, radius * ny
        oriented_trapezoid(m, cx, cy, nx, ny, tx, ty, za, zb,
                           0.36, 0.20, 0.02, 0.16, mat)
        # Central shadow groove implies the paired pilaster.
        oriented_trapezoid(m, cx, cy, nx, ny, tx, ty, za, zb,
                           0.055, 0.035, 0.20, 0.225, groove)


def arch_outline(w, h, point=0.72):
    hw = w * 0.5
    return [(-hw, 0.0), (hw, 0.0), (hw, h * point), (0.0, h), (-hw, h * point)]


def face_opening(m, cx, cy, nx, ny, tx, ty, z0, w, h, frame_w, void, frame,
                 panel_in=-0.03, panel_out=0.06, frame_off=0.05):
    outline = arch_outline(w, h)
    inner = [(cx + tx * u + nx * panel_in, cy + ty * u + ny * panel_in, z0 + v)
             for u, v in outline]
    outer = [(x + nx * (panel_out - panel_in), y + ny * (panel_out - panel_in), z)
             for x, y, z in inner]
    m.prism(inner, outer, void)
    for a, b in zip(outline, outline[1:] + outline[:1]):
        m.beam((cx + tx * a[0] + nx * frame_off, cy + ty * a[0] + ny * frame_off,
                z0 + a[1]),
               (cx + tx * b[0] + nx * frame_off, cy + ty * b[0] + ny * frame_off,
                z0 + b[1]), frame_w, frame, depth=frame_w)
    m.block(cx + nx * (frame_off - 0.04), cy + ny * (frame_off - 0.04), z0 - 0.12,
            w + 2 * frame_w, 0.22, 0.16, frame)


def louvered_bell(m, cx, cy, nx, ny, tx, ty, z0, w, h, timber, bronze, dark, lod):
    """Timber louvres and a suspended bronze bell inside a deep belfry arch."""
    for k in range(5 if lod == 0 else 3):
        zz = z0 + h * (0.46 + k * 0.09)
        m.beam((cx - tx * w * 0.38 + nx * 0.06, cy - ty * w * 0.38 + ny * 0.06, zz),
               (cx + tx * w * 0.38 + nx * 0.06, cy + ty * w * 0.38 + ny * 0.06, zz),
               0.11, timber, depth=0.10)
    if lod == 0:
        # Yoke beam and hanging bell, both anchored in the opening jambs.
        m.beam((cx - tx * w * 0.40 + nx * 0.02, cy - ty * w * 0.40 + ny * 0.02, z0 + h * 0.38),
               (cx + tx * w * 0.40 + nx * 0.02, cy + ty * w * 0.40 + ny * 0.02, z0 + h * 0.38),
               0.16, timber, depth=0.16)
        bcx = cx + nx * 0.10
        bcy = cy + ny * 0.10
        bz = z0 + h * 0.38
        lathe(m, bcx, bcy, [(bz - 0.82, 0.34), (bz - 0.78, 0.52), (bz - 0.55, 0.58),
                            (bz - 0.25, 0.50), (bz - 0.05, 0.38), (bz, 0.30)], bronze, 8,
              smooth=True, cap_bottom=True, cap_top=True)


def clock_dial(m, cx, cy, nx, ny, tx, ty, z, r, dark, gold, lod):
    n = 16 if lod == 0 else 10
    pts = [(cx + tx * r * math.cos(math.tau * i / n) + nx * 0.06,
            cy + ty * r * math.cos(math.tau * i / n) + ny * 0.06,
            z + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], dark)
    if lod == 0:
        # Gilded stone rim ring.
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            m.beam((a[0] + nx * 0.06, a[1] + ny * 0.06, a[2]),
                   (b[0] + nx * 0.06, b[1] + ny * 0.06, b[2]), 0.10, gold, sides=4)
        # Twelve hour marks.
        for i in range(12):
            a = math.tau * i / 12
            mx = cx + tx * r * 0.80 * math.cos(a) + nx * 0.11
            my = cy + ty * r * 0.80 * math.cos(a) + ny * 0.11
            mz = z + r * 0.80 * math.sin(a)
            m.beam((mx, my, mz), (mx + nx * 0.04, my + ny * 0.04, mz),
                   0.13, gold, sides=4)
        # Hands.
        m.beam((cx + nx * 0.11, cy + ny * 0.11, z),
               (cx + tx * r * 0.55 + nx * 0.11, cy + ty * r * 0.55 + ny * 0.11, z),
               0.10, gold, sides=4)
        m.beam((cx + nx * 0.11, cy + ny * 0.11, z),
               (cx + nx * 0.11, cy + ny * 0.11, z + r * 0.72),
               0.10, gold, sides=4)


def cupola(m, mats, lod):
    copper = mats["copper"]
    rib = mats["copper_light"]
    gold = mats["gold"]
    cup_segs = (28, 18, 10)[lod]
    profile = [
        (43.05, 5.05), (43.45, 5.02), (43.80, 4.86), (44.05, 4.92),
        (44.60, 4.55), (45.10, 4.10), (45.65, 3.55), (46.05, 3.30),
        (46.45, 2.85), (47.00, 2.22), (47.55, 1.70), (48.10, 1.42),
    ]
    lathe(m, 0.0, 0.0, profile, copper, cup_segs, smooth=(lod < 2))
    # Standing ribs along the bell profile.
    if lod < 2:
        ribs = 16 if lod == 0 else 10
        path = [(z, rr) for z, rr in profile[:-1]]
        for j in range(ribs):
            a = math.tau * j / ribs
            ca, sa = math.cos(a), math.sin(a)
            for p, q in zip(path, path[1:]):
                m.beam((p[1] * ca, p[1] * sa, p[0]),
                       (q[1] * ca, q[1] * sa, q[0]),
                       max(0.09, p[1] * 0.024), rib, depth=0.08)
        # Stepped collar rings.
        for z, rr in ((43.85, 4.92), (45.10, 4.12), (46.45, 2.88), (47.60, 1.72)):
            lathe(m, 0.0, 0.0, [(z - 0.08, rr + 0.05), (z + 0.08, rr + 0.05)],
                  rib, cup_segs, smooth=True, cap_bottom=True, cap_top=True)

    # Openwork octagonal lantern above the cupola.
    lz0, lz1 = 48.10, 50.55
    lantern_r = 1.40
    if lod < 2:
        for k in range(8):
            a = PH + math.tau * k / 8
            cx, cy = lantern_r * math.cos(a), lantern_r * math.sin(a)
            m.block(cx, cy, lz0, 0.26, 0.26, lz1 - lz0, copper)
        for z in (lz0 + 0.10, lz1 - 0.08):
            lathe(m, 0.0, 0.0, [(z, lantern_r + 0.10), (z + 0.16, lantern_r + 0.10)],
                  copper, 8, phase=PH, smooth=False)
        # Arched heads between the lantern posts.
        for k in range(8):
            a0 = PH + math.tau * k / 8
            a1 = PH + math.tau * (k + 1) / 8
            m.beam((lantern_r * math.cos(a0), lantern_r * math.sin(a0), lz1 - 0.55),
                   (lantern_r * math.cos(a1), lantern_r * math.sin(a1), lz1 - 0.55),
                   0.16, copper, depth=0.16)
    else:
        lathe(m, 0.0, 0.0, [(lz0, lantern_r + 0.10), (lz1, lantern_r * 0.72)],
              copper, 8, phase=PH)

    # Small ribbed cap above the lantern, then the spire and gilded cross.
    lathe(m, 0.0, 0.0, [
        (lz1, 1.55), (50.95, 1.36), (51.65, 0.96), (52.35, 0.52),
        (53.00, 0.18), (53.45, 0.10),
    ], copper, (16, 12, 8)[lod], smooth=(lod < 2))
    if lod < 2:
        for k in range(8):
            a = PH + math.tau * k / 8
            ca, sa = math.cos(a), math.sin(a)
            for (z0, r0), (z1, r1) in zip(
                    [(lz1, 1.55), (50.95, 1.36), (51.65, 0.96), (52.35, 0.52)],
                    [(50.95, 1.36), (51.65, 0.96), (52.35, 0.52), (53.00, 0.18)]):
                m.beam((r0 * ca, r0 * sa, z0), (r1 * ca, r1 * sa, z1),
                       0.08, rib, depth=0.06)
    # Gilded orb, stem and Latin cross to 57.0 m.
    lathe(m, 0.0, 0.0, [(53.40, 0.26), (53.95, 0.46), (54.45, 0.30),
                        (54.90, 0.13), (57.00, 0.06)], gold, (8, 6, 4)[lod],
          smooth=(lod == 0))
    m.block(0.0, 0.0, 55.55, 0.14, 1.55, 0.16, gold)


def build(m, lod):
    mats = make_materials()
    stucco = mats["stucco"]
    stucco_light = mats["stucco_light"]
    stucco_dark = mats["stucco_dark"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    brick = mats["brick"]
    dark = mats["dark"]
    gold = mats["gold"]
    timber = mats["timber"]
    bronze = mats["bronze"]

    c_segs = (28, 16, 10)[lod]

    # --- 1. Battered cylindrical medieval fortress base (z = -5.0 .. 17.6 m) ---
    lathe(m, 0.0, 0.0, [
        (BASE, 7.50), (0.00, 7.46), (0.30, 7.48), (0.62, 7.38),
        (1.00, 7.36), (1.18, 7.44), (1.50, 7.30),
        (6.50, 6.72), (12.50, 6.20), (17.20, 5.95),
    ], stucco, c_segs, smooth=(lod < 2))
    # Plinth moulding rings and plaster/brick patina bands (proud, embedded shells).
    for z, rr, mat in ((0.62, 7.40, plinth), (1.12, 7.45, trim),
                       (2.70, 7.16, brick), (4.60, 6.94, stucco_dark),
                       (8.10, 6.58, brick), (11.20, 6.31, stucco_dark),
                       (14.30, 6.10, brick), (16.60, 5.98, trim)):
        lathe(m, 0.0, 0.0, [(z, rr + 0.05), (z + 0.28, rr + 0.05)], mat, c_segs,
              smooth=(lod < 2))

    # Deep splayed loop embrasures on the fortress base.
    if lod < 2:
        for z_s, rr, count in ((6.9, 6.69, 12 if lod == 0 else 8),
                               (12.8, 6.19, 10 if lod == 0 else 8)):
            for k in range(count):
                a = math.tau * (k + 0.5) / count
                nx, ny = math.cos(a), math.sin(a)
                tx, ty = -ny, nx
                cx, cy = rr * nx, rr * ny
                face_opening(m, cx, cy, nx, ny, tx, ty, z_s, 0.62, 1.65,
                             0.14 if lod == 0 else 0.17, dark, plinth,
                             panel_in=-0.04, panel_out=0.05, frame_off=0.03)

    # --- 2. Octagonal Tier 1 (z = 17.85 .. 26.0 m) ---
    oct_r1 = 5.96
    lathe(m, 0.0, 0.0, [(17.15, 6.30), (17.85, 6.30)], trim, 8, phase=PH, smooth=False)
    lathe(m, 0.0, 0.0, [(17.80, oct_r1), (25.60, oct_r1 - 0.07)], stucco, 8,
          phase=PH, smooth=False)
    for z, rr, mat in ((17.95, oct_r1 + 0.10, trim), (20.60, oct_r1 + 0.04, stucco_light),
                       (25.60, oct_r1 + 0.26, trim)):
        lathe(m, 0.0, 0.0, [(z, rr), (z + (0.70 if z > 25 else 0.34), rr)], mat, 8,
              phase=PH, smooth=False)
    if lod < 2:
        for k in range(8):
            tier_pilaster(m, oct_r1 - 0.02, PH + math.tau * k / 8, 18.05, 25.55,
                          stucco_light, stucco_dark, steps=2 if lod == 0 else 1)
    if lod < 2:
        ap1 = (oct_r1 - 0.02) * math.cos(PH)
        for k in range(8):
            ang = math.pi / 4.0 + math.tau * k / 8
            nx, ny = math.cos(ang), math.sin(ang)
            tx, ty = -ny, nx
            cx, cy = ap1 * nx, ap1 * ny
            face_opening(m, cx, cy, nx, ny, tx, ty, 19.10, 1.55, 4.75,
                         0.17, dark, stucco_light, panel_in=-0.03,
                         panel_out=0.06, frame_off=0.05)

    # --- 3. Octagonal Tier 2 — Main Belfry (z = 26.3 .. 36.4 m) ---
    oct_r2 = 5.62
    lathe(m, 0.0, 0.0, [(26.25, oct_r2), (35.70, oct_r2 - 0.06)], stucco, 8,
          phase=PH, smooth=False)
    for z, rr, mat in ((26.40, oct_r2 + 0.10, trim), (30.50, oct_r2 + 0.04, stucco_light),
                       (35.70, oct_r2 + 0.40, trim)):
        lathe(m, 0.0, 0.0, [(z, rr), (z + (0.70 if z > 35 else 0.36), rr)], mat, 8,
              phase=PH, smooth=False)
    if lod < 2:
        for k in range(8):
            tier_pilaster(m, oct_r2 - 0.02, PH + math.tau * k / 8, 26.50, 35.65,
                          stucco_light, stucco_dark, steps=2 if lod == 0 else 1)
    if lod < 2:
        ap2 = (oct_r2 - 0.02) * math.cos(PH)
        for k in range(8):
            ang = math.pi / 4.0 + math.tau * k / 8
            nx, ny = math.cos(ang), math.sin(ang)
            tx, ty = -ny, nx
            cx, cy = ap2 * nx, ap2 * ny
            face_opening(m, cx, cy, nx, ny, tx, ty, 27.50, 1.85, 6.35,
                         0.20, dark, stucco_light, panel_in=-0.04,
                         panel_out=0.06, frame_off=0.06)
            louvered_bell(m, cx, cy, nx, ny, tx, ty, 27.50, 1.85, 6.35,
                          timber, bronze, dark, lod)

    # --- 4. Octagonal Tier 3 — Clock Attic (z = 36.4 .. 43.1 m) ---
    oct_r3 = 5.05
    lathe(m, 0.0, 0.0, [(36.35, oct_r3), (42.40, oct_r3 - 0.05)], stucco, 8,
          phase=PH, smooth=False)
    for z, rr, mat in ((36.50, oct_r3 + 0.08, trim), (39.10, oct_r3 + 0.03, stucco_light),
                       (42.40, oct_r3 + 0.40, trim)):
        lathe(m, 0.0, 0.0, [(z, rr), (z + (0.70 if z > 42 else 0.34), rr)], mat, 8,
              phase=PH, smooth=False)
    if lod < 2:
        for k in range(8):
            tier_pilaster(m, oct_r3 - 0.02, PH + math.tau * k / 8, 36.60, 42.35,
                          stucco_light, stucco_dark, steps=2 if lod == 0 else 1)
    if lod < 2:
        ap3 = (oct_r3 - 0.02) * math.cos(PH)
        for k in range(8):
            ang = math.pi / 4.0 + math.tau * k / 8
            nx, ny = math.cos(ang), math.sin(ang)
            tx, ty = -ny, nx
            cx, cy = ap3 * nx, ap3 * ny
            if k % 2 == 0:
                face_opening(m, cx, cy, nx, ny, tx, ty, 37.60, 1.60, 3.65,
                             0.17, dark, stucco_light, panel_in=-0.03,
                             panel_out=0.06, frame_off=0.05)
                louvered_bell(m, cx, cy, nx, ny, tx, ty, 37.60, 1.60, 3.65,
                              timber, bronze, dark, 2)
            else:
                clock_dial(m, cx, cy, nx, ny, tx, ty, 39.55, 1.30, dark, gold, lod)

    # --- 5. Dark-copper Baroque ogee cupola, lantern, spire and cross (z = 43.1 .. 57.0) ---
    cupola(m, mats, lod)


if __name__ == "__main__":
    export("vilnius-cathedral-belfry", SIZE, build)
