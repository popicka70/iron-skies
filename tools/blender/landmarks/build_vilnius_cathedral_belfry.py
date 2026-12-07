"""Vilnius Cathedral Belfry (Varpines bokstas) — Vilnius, Lithuania (spec 0010 R20a, baltics-1944).

Detached 57 m bell tower standing on Cathedral Square SW of Vilnius Cathedral:
battered cylindrical medieval Lower Castle defensive tower base (14th c.)
supporting three stepped octagonal plastered stages (16th-19th c. belfry and
clock attic with four round black-and-gold clock dials), crowned by a dark-
copper Baroque ogee cupola, slender octagonal spire, and gilded cross reaching
57.0 m (52 m to roof base of cross finial).

Mid-1944 state: standing intact (survived the July 1944 Battle of Vilnius).
Plain architectural exterior only.

OSM anchor: way/81304730 (Varpines bokstas, man_made=tower, height=57) in
lithuania-261204.osm.pbf; oriented envelope 14.865 x 14.872 m, bearing
64.7381 deg.

Height source: europe-30m-tiles-1944 (tile 56,15; H0 = 95.18 m MSL, flat
Cathedral Square 94.69..95.68 m MSL). Deep -5.0 m footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (14.865, 14.872)
BASE = -5.0


def make_materials():
    return {
        # Matches Vilnius Cathedral muted warm ivory-cream plaster (linear RGB calibrated)
        "stucco": material("VilniusBelfryStucco", (0.37, 0.34, 0.285), 0.89),
        "trim": material("VilniusBelfryTrim", (0.41, 0.38, 0.325), 0.87),
        "plinth": material("VilniusBelfryPlinth", (0.18, 0.165, 0.145), 0.94),
        # Dark oxidized brown-patinated copper cupola & spire (per CC BY 2.0 photo)
        "copper": material("VilniusBelfryCopper", (0.105, 0.080, 0.068), 0.58, metallic=0.38),
        "gold": material("VilniusBelfryGold", (0.68, 0.52, 0.17), 0.28, metallic=0.84),
        "dark": material("VilniusBelfryOpening", (0.032, 0.035, 0.042), 0.82),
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


def add_face_arch(m, dist, ang, z0, w, h, mat):
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa, ca
    hw = w / 2.0
    spring = z0 + h * 0.72
    cx, cy = dist * ca, dist * sa
    pts = [
        (cx - tx * hw, cy - ty * hw, z0),
        (cx + tx * hw, cy + ty * hw, z0),
        (cx + tx * hw, cy + ty * hw, spring),
        (cx + tx * hw * 0.55, cy + ty * hw * 0.55, z0 + h * 0.90),
        (cx, cy, z0 + h),
        (cx - tx * hw * 0.55, cy - ty * hw * 0.55, z0 + h * 0.90),
        (cx - tx * hw, cy - ty * hw, spring),
    ]
    m.add(pts, [tuple(range(len(pts)))], mat)


def add_clock_dial(m, dist, ang, z, r, dark_mat, gold_mat, lod):
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa, ca
    cx, cy = dist * ca, dist * sa
    n = 14 if lod == 0 else 8
    pts = [(cx + tx * r * math.cos(math.tau * i / n),
            cy + ty * r * math.cos(math.tau * i / n),
            z + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], dark_mat)
    if lod == 0:
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            m.beam((a[0] + ca * 0.05, a[1] + sa * 0.05, a[2]),
                   (b[0] + ca * 0.05, b[1] + sa * 0.05, b[2]), 0.11, gold_mat, sides=4)
        c0 = (cx + ca * 0.08, cy + sa * 0.08, z)
        m.beam(c0, (c0[0], c0[1], z + r * 0.68), 0.10, gold_mat, sides=4)
        m.beam(c0, (c0[0] + tx * r * 0.55, c0[1] + ty * r * 0.55, z + r * 0.18), 0.10, gold_mat, sides=4)


def build(m, lod):
    mats = make_materials()
    stucco = mats["stucco"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    gold = mats["gold"]
    dark = mats["dark"]

    c_segs = (28, 16, 10)[lod]
    ph = math.pi / 8.0

    # --- 1. Battered Cylindrical Medieval Fortress Base (z = -5.0 .. 17.6 m) ---
    add_cylinder_sharp(m, 0.0, 0.0, [(BASE, 7.50), (1.0, 7.38)], plinth, c_segs)
    add_cylinder_sharp(m, 0.0, 0.0, [
        (1.0, 7.38), (6.5, 6.72), (12.5, 6.20), (17.2, 5.95),
    ], stucco, c_segs)
    add_cylinder_sharp(m, 0.0, 0.0, [(17.2, 6.28), (17.85, 6.28)], trim, c_segs)
    if lod < 2:
        for z_s, rr in [(7.2, 6.66), (12.8, 6.20)]:
            for k in range(6 if lod == 0 else 4):
                add_face_arch(m, rr + 0.08, math.tau * k / (6 if lod == 0 else 4), z_s, 0.85, 1.85, dark)

    # --- 2. Octagonal Tier 1 (z = 17.85 .. 26.0 m) ---
    add_cylinder_sharp(m, 0.0, 0.0, [(17.85, 5.95), (25.6, 5.88)], stucco, 8, phase=ph, smooth=False)
    add_cylinder_sharp(m, 0.0, 0.0, [(25.6, 6.25), (26.3, 6.25)], trim, 8, phase=ph, smooth=False)
    if lod < 2:
        # 4 tall recessed arched windows on cardinal octagonal faces (cos(pi/8) * r = apothem)
        ap1 = 5.92 * math.cos(ph) + 0.08
        for k in range(4):
            add_face_arch(m, ap1, math.tau * k / 4.0, 19.2, 1.55, 4.8, dark)

    # --- 3. Octagonal Tier 2 — Main Belfry (z = 26.3 .. 36.2 m) ---
    add_cylinder_sharp(m, 0.0, 0.0, [(26.3, 5.62), (35.7, 5.56)], stucco, 8, phase=ph, smooth=False)
    add_cylinder_sharp(m, 0.0, 0.0, [(35.7, 6.02), (36.4, 6.02)], trim, 8, phase=ph, smooth=False)
    if lod < 2:
        ap2 = 5.59 * math.cos(ph) + 0.08
        for k in range(8):
            add_face_arch(m, ap2, math.tau * k / 8.0, 27.6, 1.85, 6.4, dark)

    # --- 4. Octagonal Tier 3 — Clock Attic (z = 36.4 .. 43.0 m) ---
    add_cylinder_sharp(m, 0.0, 0.0, [(36.4, 5.05), (42.4, 5.00)], stucco, 8, phase=ph, smooth=False)
    add_cylinder_sharp(m, 0.0, 0.0, [(42.4, 5.45), (43.1, 5.45)], trim, 8, phase=ph, smooth=False)
    if lod < 2:
        ap3 = 5.02 * math.cos(ph) + 0.09
        for k in range(8):
            ang = math.tau * k / 8.0
            if k % 2 == 0:
                add_face_arch(m, ap3, ang, 37.5, 1.65, 3.8, dark)
            else:
                add_clock_dial(m, ap3, ang, 39.8, 1.35, dark, gold, lod)

    # --- 5. Dark-Copper Baroque Ogee Cupola, Octagonal Spire & Cross (z = 43.1 .. 57.0 m) ---
    cup_segs = (20, 14, 8)[lod]
    add_cylinder_sharp(m, 0.0, 0.0, [
        (43.1, 4.95), (44.2, 4.75), (45.6, 3.70), (47.0, 2.25), (48.0, 1.55),
    ], copper, cup_segs)
    add_cylinder_sharp(m, 0.0, 0.0, [
        (48.0, 1.55), (50.8, 0.92), (53.2, 0.20),
    ], copper, 8, phase=ph, smooth=False)
    # Gilded orb & tall decorative cross reaching 57.0 m
    add_cylinder_sharp(m, 0.0, 0.0, [
        (53.0, 0.22), (53.6, 0.48), (54.2, 0.20), (57.0, 0.08),
    ], gold, (8, 6, 4)[lod])
    m.block(0.0, 0.0, 55.6, 0.14, 1.55, 0.16, gold)


if __name__ == "__main__":
    export("vilnius-cathedral-belfry", SIZE, build)
