"""St Olaf's Church (Oleviste kirik) — Tallinn, Estonia (spec 0010 R20a, baltics-1944).

Late Gothic triple-aisled limestone basilica and St Mary's Chapel (1512-1521)
with its soaring 123.7 m west tower and needle spire (tallest building in the
world 1549-1625 at 159 m; rebuilt to 123.7 m after lightning fires in 1625,
1820, and 1931; observation platform at 60 m with four corner green-copper
pinnacles).

Mid-1944 state: standing intact at 123.7 m (survived the 9 March 1944 Soviet
bombing that gutted St Nicholas Church). Plain architectural exterior only; no
post-1944 Soviet surveillance antennas.

OSM anchor: way/26889368 (Oleviste kirik) in estonia-261204.osm.pbf; area
2,428.1 m2, oriented envelope 69.348 x 46.412 m, long-edge bearing 66.9710 deg
(+X ENE toward polygonal choir apse, -X WSW west tower).

Height source: europe-30m-tiles-1944 (tile 52,8; H_centre = 26.54 m MSL, ring
range 22.58..28.84 m MSL). Deep -8.0 m stone footings, grounded at west tower
entrance (-28.0, +4.3).

Wave 29A (model-only): deep traceried lancets with stone jambs and mullions on
the clerestory, aisles, chapel and choir; two-stage weathered buttress piers;
recessed tower lancets and belfry louvres; a crisp stone gallery balustrade;
spire arris ribs and standing seams; gabled dormer lucarnes at the spire base;
enriched corner pinnacles and ridge fleches.  The 123.7 m apex, -8.0 m footing
and plan are unchanged.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (69.348, 46.412)
BASE = -8.0


def make_materials():
    return {
        "tower_plaster": material("StOlafTowerPlaster", (0.48, 0.455, 0.405), 0.90),
        "limestone": material("StOlafLimestone", (0.265, 0.25, 0.22), 0.94),
        "limestone_dark": material("StOlafLimestoneShadow", (0.185, 0.175, 0.155), 0.95),
        "plinth": material("StOlafPlinth", (0.165, 0.155, 0.14), 0.96),
        "trim": material("StOlafTrim", (0.37, 0.35, 0.31), 0.90),
        "copper_green": material("StOlafCopperGreen", (0.11, 0.255, 0.205), 0.54, metallic=0.35),
        "copper_dark": material("StOlafCopperDark", (0.115, 0.095, 0.082), 0.58, metallic=0.38),
        "copper_seam": material("StOlafCopperSeam", (0.235, 0.205, 0.165), 0.50, metallic=0.42),
        "gold": material("StOlafGoldCross", (0.64, 0.48, 0.16), 0.32, metallic=0.80),
        "dark": material("StOlafWindow", (0.032, 0.036, 0.042), 0.80, double_sided=True),
        "shutter": material("StOlafBelfryShutter", (0.09, 0.175, 0.145), 0.78, double_sided=True),
    }


# ---------------- extrusion helpers (facade frame: u along wall, d outward) ----------------

def _ccw(ring):
    area = 0.0
    for (u0, z0), (u1, z1) in zip(ring, ring[1:] + ring[:1]):
        area += u0 * z1 - u1 * z0
    return ring if area > 0.0 else list(reversed(ring))


def _frame(cx, cy, nx, ny):
    tx, ty = -ny, nx

    def f(u, z, d=0.0):
        return (cx + tx * u + nx * d, cy + ty * u + ny * d, z)

    return f


def _extrude(m, frame, ring, d0, d1, mat):
    ring = _ccw(list(ring))
    m.prism([frame(u, z, d0) for u, z in ring],
            [frame(u, z, d1) for u, z in ring], mat)


def _pointed_outline(u0, z0, w, h, segs):
    half = w * 0.5
    spring = z0 + h * 0.63
    pts = [(u0 - half, z0), (u0 - half, spring)]
    for i in range(1, segs):
        a = math.pi - (math.pi / 3.0) * i / segs
        pts.append((u0 + 2.0 * half * math.cos(a) + half, spring + 2.0 * half * math.sin(a)))
    pts.append((u0, spring + 1.7320508 * half))
    for i in range(1, segs):
        a = (math.pi / 3.0) * (1.0 - i / segs)
        pts.append((u0 + 2.0 * half * math.cos(a) - half, spring + 2.0 * half * math.sin(a)))
    pts += [(u0 + half, spring), (u0 + half, z0)]
    return pts


def _circle(m, frame, u0, z0, r, mat, segs, d):
    pts = [(u0 + r * math.cos(math.tau * i / segs),
            z0 + r * math.sin(math.tau * i / segs)) for i in range(segs)]
    m.add([frame(u, z, d) for u, z in pts], [tuple(range(segs))], mat)


def add_lancet(m, cx, cy, z0, w, h, nx, ny, void, stone, lod, *,
               mullion=False, tracery=False, louvers=0, depth=1.0, sill=True):
    """Deep pointed lancet with stone jambs, archivolts and optional tracery."""
    frame = _frame(cx, cy, nx, ny)
    outline = _pointed_outline(0.0, z0, w, h, 6 if lod == 0 else 4)
    m.add([frame(u, z, 0.02 * depth) for u, z in outline],
          [tuple(range(len(outline)))], void)
    if lod > 1:
        return
    _extrude(m, frame, _pointed_outline(0.0, z0, w, h, 6) +
             list(reversed(_pointed_outline(0.0, z0, w - 0.34, h - 0.24, 6))),
             0.0, 0.13 * depth, stone)
    half = w * 0.5
    spring = z0 + h * 0.63
    for s in (-1, 1):
        uu = s * (half + 0.09)
        _extrude(m, frame, [(uu - 0.10, z0), (uu + 0.10, z0),
                            (uu + 0.10, spring), (uu - 0.10, spring)],
                 0.0, 0.17 * depth, stone)
        _extrude(m, frame, [(uu - 0.16, spring - 0.16), (uu + 0.16, spring - 0.16),
                            (uu + 0.16, spring + 0.10), (uu - 0.16, spring + 0.10)],
                 0.0, 0.22 * depth, stone)
    if sill:
        _extrude(m, frame, [(-half - 0.14, z0 - 0.20), (half + 0.14, z0 - 0.20),
                            (half + 0.14, z0), (-half - 0.14, z0)],
                 0.0, 0.24 * depth, stone)
    if mullion and lod == 0:
        _extrude(m, frame, [(-0.08, z0), (0.08, z0), (0.08, spring + h * 0.03),
                            (-0.08, spring + h * 0.03)], 0.05 * depth, 0.20 * depth,
                 stone)
    if tracery and lod == 0:
        r = min(0.48, w * 0.20)
        _circle(m, frame, 0.0, spring + h * 0.20, r + 0.11, stone, 10, 0.19 * depth)
        _circle(m, frame, 0.0, spring + h * 0.20, r, void, 10, 0.22 * depth)
    if louvers:
        for i in range(louvers):
            zz = z0 + 1.0 + (spring - z0 - 1.2) * i / max(1, louvers - 1)
            _extrude(m, frame, [(-half * 0.70, zz), (half * 0.70, zz),
                                (half * 0.70, zz + 0.09), (-half * 0.70, zz + 0.09)],
                     0.10 * depth, 0.24 * depth, stone)


def add_cylinder_sharp(m, cx, cy, levels, mat, sides, *, phase=0.0, smooth=False):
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
        cap = [(cx + rr * math.cos(phase + math.tau * i / sides),
                cy + rr * math.sin(phase + math.tau * i / sides), zz) for i in range(sides)]
        m.add(cap, [tuple(reversed(range(sides))) if rev else tuple(range(sides))], mat)


def add_pitched_roof(m, cx, cy, z0, z1, length_x, width_y, mat, *, axis="x", hip_inset=0.0):
    hx, hy = length_x / 2.0, width_y / 2.0
    lo = [(cx - hx, cy - hy, z0), (cx + hx, cy - hy, z0),
          (cx + hx, cy + hy, z0), (cx - hx, cy + hy, z0)]
    if axis == "x":
        rx = max(0.15, hx - hip_inset)
        hi = [(cx - rx, cy - 0.15, z1), (cx + rx, cy - 0.15, z1),
              (cx + rx, cy + 0.15, z1), (cx - rx, cy + 0.15, z1)]
    else:
        ry = max(0.15, hy - hip_inset)
        hi = [(cx - 0.15, cy - ry, z1), (cx + 0.15, cy - ry, z1),
              (cx + 0.15, cy + ry, z1), (cx - 0.15, cy + ry, z1)]
    m.prism(lo, hi, mat)


def add_seams_x(m, cx, cy, z_eave, z_ridge, half_x, half_y, mat, lod, count=10):
    """Standing seams down a pitched x-axis roof, one per bay."""
    if lod > 1:
        return
    n = count if lod == 0 else count // 2
    for i in range(n):
        x = cx - half_x + 0.4 + (2.0 * half_x - 0.8) * i / max(1, n - 1)
        m.beam((x, cy - half_y + 0.1, z_eave + 0.06), (x, cy, z_ridge + 0.03),
               0.11, mat, sides=4)
        m.beam((x, cy + half_y - 0.1, z_eave + 0.06), (x, cy, z_ridge + 0.03),
               0.11, mat, sides=4)
    m.beam((cx - half_x + 0.3, cy, z_ridge + 0.02),
           (cx + half_x - 0.3, cy, z_ridge + 0.02), 0.14, mat, sides=4)


def add_ridge_turret(m, cx, cy, z0, h_shaft, h_spire, r, copper_mat, dark_mat, gold_mat, lod):
    segs = (8, 8, 6)[lod]
    add_cylinder_sharp(m, cx, cy, [(z0, r * 1.15), (z0 + h_shaft, r)], copper_mat, segs,
                       phase=math.pi / 8)
    add_cylinder_sharp(m, cx, cy, [(z0 + h_shaft, r * 0.82),
                                   (z0 + h_shaft + 3.2, r * 0.82)],
                       dark_mat, segs, phase=math.pi / 8)
    if lod == 0:
        for i in range(6):
            a = math.tau * i / 6
            m.block(cx + r * 0.80 * math.cos(a), cy + r * 0.80 * math.sin(a),
                    z0 + h_shaft + 0.5, 0.22, 0.22, 2.3, copper_mat)
    add_cylinder_sharp(m, cx, cy, [
        (z0 + h_shaft + 3.2, r * 1.15),
        (z0 + h_shaft + 3.2 + h_spire * 0.35, r * 0.65),
        (z0 + h_shaft + 3.2 + h_spire, 0.08),
    ], copper_mat, segs, phase=math.pi / 8)
    if lod == 0:
        for i in range(6):
            a = math.tau * i / 6
            m.beam((cx + r * 0.7 * math.cos(a), cy + r * 0.7 * math.sin(a),
                    z0 + h_shaft + 3.5),
                   (cx, cy, z0 + h_shaft + 3.2 + h_spire), 0.07, dark_mat, sides=4)
    m.beam((cx, cy, z0 + h_shaft + 3.2 + h_spire),
           (cx, cy, z0 + h_shaft + 3.2 + h_spire + 1.4), 0.09, gold_mat, sides=4)
    m.beam((cx - 0.42, cy, z0 + h_shaft + 3.2 + h_spire + 0.95),
           (cx + 0.42, cy, z0 + h_shaft + 3.2 + h_spire + 0.95), 0.08, gold_mat, sides=4)


def add_stepped_buttress(m, x, y, top, stone, plinth, lod, *, depth=1.25, width=1.55):
    m.block(x, y, BASE, width + 0.25, depth + 0.25, 3.1 - BASE, plinth)
    if lod < 2:
        m.block(x, y, 3.1, width, depth, 6.4, stone, top=(width * 0.86, depth * 0.82))
        m.block(x, y, 9.5, width * 0.78, depth * 0.72, top - 9.5 - 1.2, stone,
                top=(width * 0.55, depth * 0.50))
        if lod == 0:
            m.block(x, y, top - 1.2, width * 0.42, depth * 0.42, 0.9, stone,
                    top=(0.06, 0.06))
    else:
        m.block(x, y, 3.1, width * 0.9, depth * 0.8, top - 3.1, stone,
                top=(width * 0.5, depth * 0.5))


def build(m, lod):
    mats = make_materials()
    plaster = mats["tower_plaster"]
    stone = mats["limestone"]
    stone_dark = mats["limestone_dark"]
    plinth = mats["plinth"]
    trim = mats["trim"]
    green = mats["copper_green"]
    dark_cu = mats["copper_dark"]
    seam = mats["copper_seam"]
    gold = mats["gold"]
    dark = mats["dark"]
    shutter = mats["shutter"]

    # --- 1. Massive square plastered west tower (x = -34.67..-20.2, y = -3.6..+12.2) ---
    tx, ty = -27.45, +4.30
    tw, tl = 14.45, 15.80
    m.block(tx, ty, BASE, tw + 0.10, tl + 0.10, -BASE + 2.8, plinth)
    m.block(tx, ty, 2.8, tw, tl, 56.6, plaster)
    # corner pilaster strips (kept inside the pinned envelope on the west face)
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                x0, x1 = sorted((tx + sx * (tw / 2 - 0.55), tx + sx * (tw / 2 + 0.02)))
                y0, y1 = sorted((ty + sy * (tl / 2 - 0.55), ty + sy * (tl / 2 + 0.10)))
                m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), 2.8, x1 - x0, y1 - y0, 56.6,
                        trim)
                m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), 2.8, x1 - x0 + 0.10,
                        y1 - y0 + 0.10, 1.2, trim)
    # string courses: separate strips so the west face stays flush
    for hz in (20.2, 37.0, 51.0):
        _box = m.block
        _box(tx, ty - tl / 2 - 0.06, hz, tw + 0.12, 0.22, 0.42, trim)
        _box(tx, ty + tl / 2 + 0.06, hz, tw + 0.12, 0.22, 0.42, trim)
        _box(tx - tw / 2 + 0.10, ty, hz, 0.20, tl, 0.42, trim)
        _box(tx + tw / 2 + 0.08, ty, hz, 0.20, tl, 0.42, trim)
    # Stone cornice & observation platform
    m.block(tx, ty, 59.4, tw + 0.20, tl + 0.20, 0.9, trim)
    m.block(tx, ty, 60.3, tw + 0.10, tl + 0.10, 0.4, plinth)
    if lod < 2:
        # crisp stone gallery balustrade round the platform
        for sy, ny in ((-1, -1), (1, 1)):
            yy = ty + ny * (tl / 2 + 0.06)
            for i in range(9 if lod == 0 else 5):
                xx = tx - tw / 2 + 0.25 + (tw - 0.5) * i / (8 if lod == 0 else 4)
                m.block(xx, yy, 60.7, 0.16, 0.16, 1.05, trim)
            m.block(tx, yy, 61.70, tw + 0.10, 0.18, 0.18, trim)
            m.block(tx, yy, 60.55, tw + 0.10, 0.18, 0.18, trim)
        for sx, nx in ((-1, -1), (1, 1)):
            xx = tx + nx * (tw / 2)
            for i in range(9 if lod == 0 else 5):
                yy = ty - tl / 2 + 0.25 + (tl - 0.5) * i / (8 if lod == 0 else 4)
                m.block(xx, yy, 60.7, 0.16, 0.16, 1.05, trim)
            m.block(xx, ty, 61.70, 0.18, tl + 0.10, 0.18, trim)
            m.block(xx, ty, 60.55, 0.18, tl + 0.10, 0.18, trim)
        # inner dark iron railing (kept behind the stone parapet)
        for sy in (-1, 1):
            m.block(tx, ty + sy * (tl / 2 - 0.10), 60.5, tw - 0.4, 0.10, 1.0, dark)
        for sx in (-1, 1):
            m.block(tx + sx * (tw / 2 - 0.10), ty, 60.5, 0.10, tl - 0.4, 1.0, dark)
        # tall west portal (flattened against the envelope), north/south entries
        add_lancet(m, tx - tw / 2, ty, 0.2, 4.2, 15.5, -1, 0, dark, trim, lod,
                   depth=0.12, mullion=False, tracery=False)
        add_lancet(m, tx, ty - tl / 2, 1.5, 3.0, 9.5, 0, -1, dark, trim, lod,
                   depth=1.0, mullion=False, tracery=False)
        add_lancet(m, tx, ty + tl / 2, 1.5, 3.0, 9.5, 0, +1, dark, trim, lod,
                   depth=1.0, mullion=False, tracery=False)
        # paired mid-height traceried lancets
        for off in (-2.5, +2.5):
            add_lancet(m, tx - tw / 2, ty + off, 25.5, 1.4, 4.4, -1, 0, dark, trim, lod,
                       depth=0.12, mullion=True, tracery=True)
            add_lancet(m, tx + off, ty - tl / 2, 25.5, 1.4, 4.4, 0, -1, dark, trim, lod,
                       mullion=True, tracery=True)
            add_lancet(m, tx + off, ty + tl / 2, 25.5, 1.4, 4.4, 0, +1, dark, trim, lod,
                       mullion=True, tracery=True)
        # upper belfry register: four green-shuttered pointed arches per face
        for off in (-4.2, -1.4, +1.4, +4.2):
            add_lancet(m, tx - tw / 2, ty + off, 42.5, 1.85, 7.2, -1, 0, shutter, trim, lod,
                       depth=0.12, louvers=6)
            add_lancet(m, tx + off, ty - tl / 2, 42.5, 1.85, 7.2, 0, -1, shutter, trim, lod,
                       louvers=6)
            add_lancet(m, tx + off, ty + tl / 2, 42.5, 1.85, 7.2, 0, +1, shutter, trim, lod,
                       louvers=6)
            add_lancet(m, tx + tw / 2, ty + off, 42.5, 1.85, 7.2, +1, 0, shutter, trim, lod,
                       louvers=6)
        if lod == 0:
            for off in (-3.8, 0.0, +3.8):
                add_lancet(m, tx - tw / 2, ty + off, 51.8, 2.2, 5.4, -1, 0, dark, trim, lod,
                           depth=0.12, mullion=False, tracery=True)
                add_lancet(m, tx + off, ty - tl / 2, 51.8, 2.2, 5.4, 0, -1, dark, trim, lod,
                           mullion=False, tracery=True)
                add_lancet(m, tx + off, ty + tl / 2, 51.8, 2.2, 5.4, 0, +1, dark, trim, lod,
                           mullion=False, tracery=True)

    # --- 2. Four corner green-copper octagonal pinnacles (z = 60.3..71.0 m) ---
    for sx in (-1, 1):
        for sy in (-1, 1):
            px = tx + sx * (tw / 2 - 1.15)
            py = ty + sy * (tl / 2 - 1.15)
            add_cylinder_sharp(m, px, py, [(60.3, 1.30), (62.5, 0.95), (70.5, 0.08)],
                               green, (8, 6, 4)[lod], phase=math.pi / 8)
            if lod == 0:
                for i in range(4):
                    a = math.pi / 8 + math.tau * i / 4
                    m.beam((px + 1.12 * math.cos(a), py + 1.12 * math.sin(a), 61.0),
                           (px, py, 70.4), 0.07, dark_cu, sides=4)
            m.beam((px, py, 70.4), (px, py, 71.8), 0.08, gold, sides=4)

    # --- 3. Soaring 123.7 m octagonal needle spire (z = 60.3..123.7 m) ---
    s_segs = (16, 10, 8)[lod]
    ph = math.pi / 8
    add_cylinder_sharp(m, tx, ty, [(60.3, 6.75), (62.8, 5.65), (66.0, 4.75)],
                       green, s_segs, phase=ph)
    add_cylinder_sharp(m, tx, ty, [(66.0, 4.75), (76.0, 3.65), (92.5, 2.38)],
                       dark_cu, s_segs, phase=ph)
    add_cylinder_sharp(m, tx, ty, [(92.5, 2.38), (100.5, 1.76)], green, s_segs, phase=ph)
    add_cylinder_sharp(m, tx, ty, [(100.5, 1.76), (111.5, 0.95)], dark_cu, s_segs, phase=ph)
    add_cylinder_sharp(m, tx, ty, [(111.5, 0.95), (117.5, 0.48), (121.0, 0.16)],
                       green, s_segs, phase=ph)
    # gilded orb and slender cross reaching 123.7 m
    add_cylinder_sharp(m, tx, ty, [(120.8, 0.22), (121.3, 0.52), (121.8, 0.22),
                                   (123.7, 0.08)], gold, (8, 6, 4)[lod])
    m.block(tx, ty, 122.6, 0.14, 1.15, 0.16, gold)
    if lod <= 1:
        # eight arris ribs and standing seams down the spire
        profile = [(60.3, 6.75), (66.0, 4.75), (76.0, 3.65), (92.5, 2.38),
                   (100.5, 1.76), (111.5, 0.95), (121.0, 0.16)]
        for k in range(8):
            a = ph + math.tau * k / 8
            path = [(tx + rr * math.cos(a), ty + rr * math.sin(a), zz)
                    for zz, rr in profile]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.15 if lod == 0 else 0.20, seam, sides=4)
        for zz, rr in ((76.0, 3.72), (92.5, 2.45), (100.5, 1.83)):
            add_cylinder_sharp(m, tx, ty, [(zz - 0.16, rr + 0.06), (zz + 0.16, rr + 0.06)],
                               seam, (16, 10, 8)[lod], phase=ph)
    if lod < 2:
        # four gabled dormer lucarnes at the spire base
        for k in range(4):
            a = k * math.pi / 2.0 + math.pi / 4.0
            ca, sa = math.cos(a), math.sin(a)
            px, py = tx + 6.20 * ca, ty + 6.20 * sa
            m.block(px, py, 61.8, 2.0, 1.7, 3.2, green)
            add_lancet(m, px + 0.55 * ca, py + 0.55 * sa, 62.4, 0.85, 2.0,
                       ca, sa, dark, trim, lod, depth=0.5, mullion=False, tracery=False)
            # small gable over the lucarne
            g = [(px - 1.1 * ca - 0.9 * sa, py - 1.1 * sa + 0.9 * ca, 65.0),
                 (px - 1.1 * ca + 0.9 * sa, py - 1.1 * sa - 0.9 * ca, 65.0),
                 (px + 0.55 * ca, py + 0.55 * sa, 66.5)]
            m.prism([(x, y, z) for x, y, z in g],
                    [(x + 0.18 * ca, y + 0.18 * sa, z) for x, y, z in g], seam)

    # --- 4. High central Gothic nave (x = -20.5..+10.5, y = -3.6..+12.4) ---
    m.block(-5.0, +4.4, BASE, 31.0, 16.0, -BASE + 23.2, stone)
    m.block(-5.0, +4.4, 23.0, 31.6, 16.6, 0.6, trim)
    add_pitched_roof(m, -5.0, +4.4, 23.5, 36.8, 31.8, 16.8, green, axis="x",
                     hip_inset=1.5)
    add_seams_x(m, -5.0, +4.4, 23.5, 36.8, 15.5, 8.1, seam, lod, 10)
    if lod < 2:
        for xw in (-16.0, -10.5, -5.0, +0.5, +6.0):
            add_lancet(m, xw, +12.4, 17.5, 1.8, 4.6, 0, +1, dark, trim, lod,
                       mullion=True, tracery=True)
            add_lancet(m, xw, -3.6, 17.5, 1.8, 4.6, 0, -1, dark, trim, lod,
                       mullion=True, tracery=True)

    # --- 5. Wide north and south side aisles + buttresses ---
    # North aisle: x = -30.5..+24.0, y = +12.2..+22.1
    m.block(-3.25, +17.15, BASE, 54.5, 9.9, -BASE + 16.2, stone)
    m.block(-3.25, +17.15, 16.0, 55.0, 10.3, 0.5, trim)
    add_pitched_roof(m, -3.25, +17.15, 16.4, 22.8, 55.2, 10.6, dark_cu, axis="x",
                     hip_inset=3.0)
    add_seams_x(m, -3.25, +17.15, 16.4, 22.8, 27.0, 5.0, seam, lod, 14)
    for xb in (-29.0, -20.7, -13.1, -5.5, +1.0, +9.7, +17.0, +23.5):
        add_stepped_buttress(m, xb, +22.35, 22.4, stone, plinth, lod, depth=1.15, width=1.30)
    # South aisle: x = -30.3..+8.3, y = -14.1..-3.6
    m.block(-11.0, -8.85, BASE, 38.6, 10.5, -BASE + 16.2, stone)
    m.block(-11.0, -8.85, 16.0, 39.0, 10.9, 0.5, trim)
    add_pitched_roof(m, -11.0, -8.85, 16.4, 22.6, 39.2, 11.1, dark_cu, axis="x",
                     hip_inset=2.5)
    add_seams_x(m, -11.0, -8.85, 16.4, 22.6, 19.2, 5.2, seam, lod, 10)
    for xb in (-29.6, -21.4, -15.5, +1.3, +8.0):
        add_stepped_buttress(m, xb, -14.35, 22.2, stone, plinth, lod, depth=1.15, width=1.30)
    # South porch / vestibule projecting to y = -23.2 at x = -4.6
    m.block(-4.6, -18.5, BASE, 8.6, 9.4, -BASE + 12.2, stone)
    add_pitched_roof(m, -4.6, -18.5, 12.2, 16.6, 9.0, 9.2, dark_cu, axis="y",
                     hip_inset=1.5)
    if lod < 2:
        add_lancet(m, -4.6, -23.2, 1.4, 2.6, 7.8, 0, -1, dark, trim, lod,
                   mullion=False, tracery=True, depth=0.10)
    # tall pointed aisle windows between buttresses
    if lod < 2:
        for xw in (-25.0, -17.0, -9.3, -2.2, +5.3, +13.3, +20.2):
            add_lancet(m, xw, +22.1, 4.0, 2.2, 10.0, 0, +1, dark, trim, lod,
                       mullion=True, tracery=True)
        for xw in (-25.5, -18.5, -11.5, +4.8):
            add_lancet(m, xw, -14.1, 4.0, 2.2, 10.0, 0, -1, dark, trim, lod,
                       mullion=True, tracery=True)

    # --- 6. High east choir & polygonal apse (x = +10.0..+34.6, y = -6.9..+13.0) ---
    m.block(+19.5, +3.05, BASE, 19.0, 19.9, -BASE + 22.4, stone)
    m.block(+19.5, +3.05, 22.2, 19.4, 20.3, 0.6, trim)
    add_pitched_roof(m, +19.5, +3.05, 22.7, 33.8, 19.6, 20.6, dark_cu, axis="x",
                     hip_inset=3.0)
    add_seams_x(m, +19.5, +3.05, 22.7, 33.8, 8.8, 9.9, seam, lod, 7)
    # polygonal eastern apse projection reaching x = +34.6 m
    add_cylinder_sharp(m, +27.5, +3.2, [(BASE, 7.0), (21.5, 6.9)], stone,
                       (8, 8, 6)[lod], phase=math.pi / 8)
    add_cylinder_sharp(m, +27.5, +3.2, [(21.5, 7.2), (22.2, 7.2)], trim,
                       (8, 8, 6)[lod], phase=math.pi / 8)
    add_cylinder_sharp(m, +27.5, +3.2, [(22.2, 7.1), (32.8, 0.35)], dark_cu,
                       (8, 8, 6)[lod], phase=math.pi / 8)
    if lod < 2:
        for i in range(5):
            a = -math.pi / 2 + math.pi * (i + 0.5) / 5
            px, py = 27.5 + 6.85 * math.cos(a), 3.2 + 6.85 * math.sin(a)
            m.block(px, py, 1.0, 0.55, 0.55, 19.4, trim)
        for a in (-1.2, -0.5, 0.2, 0.9):
            add_lancet(m, 27.5 + 6.95 * math.cos(a), 3.2 + 6.95 * math.sin(a),
                       3.2, 1.7, 7.8, math.cos(a), math.sin(a), dark, trim, lod,
                       mullion=True, tracery=True)

    # --- 7. St Mary's Chapel (SE Late Gothic chapel, x = +8.3..+25.9, y = -20.5..-6.9) ---
    m.block(+16.8, -13.6, BASE, 16.8, 13.4, -BASE + 16.8, stone)
    m.block(+16.8, -13.6, 16.6, 17.2, 13.8, 0.55, trim)
    add_pitched_roof(m, +16.8, -13.6, 17.1, 24.0, 17.4, 14.0, dark_cu, axis="x",
                     hip_inset=4.0)
    add_seams_x(m, +16.8, -13.6, 17.1, 24.0, 7.5, 6.8, seam, lod, 6)
    for xb in (+8.8, +14.7, +20.9, +25.4):
        add_stepped_buttress(m, xb, -20.15, 17.2, stone, plinth, lod, depth=1.05, width=1.15)
    if lod < 2:
        for xw in (+11.8, +17.8, +23.2):
            add_lancet(m, xw, -20.3, 4.5, 2.0, 9.8, 0, -1, dark, trim, lod,
                       mullion=True, tracery=True)

    # --- 8. Two slender green-copper ridge turrets (nave east gable & St Mary's Chapel) ---
    add_ridge_turret(m, +9.5, +4.4, 34.5, 3.8, 11.5, 1.25, green, dark_cu, gold, lod)
    add_ridge_turret(m, +23.5, -13.6, 22.5, 4.5, 14.5, 1.45, green, dark_cu, gold, lod)


if __name__ == "__main__":
    export("tallinn-st-olafs", SIZE, build, grade=(-28.0, +4.3))
