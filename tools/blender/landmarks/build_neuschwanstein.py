"""Neuschwanstein Castle (Schloss Neuschwanstein) — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

19th-century Romanesque Revival alpine palace built by King Ludwig II of Bavaria
(1869-1886, architects Eduard Riedel, Georg von Dollmann, Julius Hofmann) on a
narrow rocky spur above Hohenschwangau in the Bavarian Alps.

Mid-1944 state:
- Completely intact (never bombed in WWII; used by the ERR as a repository for
  looted art from 1941 until captured intact by US forces in May 1945).
- Plain architectural exterior only; no regime flags, banners or insignia.

OSM anchor: way/221601969 in bayern-261201.osm.pbf (8,074.8 m2 castle and crag
terrace perimeter, oriented envelope 161.575 x 67.054 m, +X bearing 57.9881 deg
ENE from the Palas toward the red-brick Gatehouse). All wing and tower positions
and heights are taken directly from the surveyed OSM building parts
(way/221599090 Palas, way/223110819 west wing, way/223140032 east wing,
way/1573767747 & 221599097 65 m North Tower, way/223140028 52 m South Tower,
way/221599087 Kemenate, way/223311650 Ritterhaus, way/221599098 & 223069514
45 m Viereckturm, way/221599096 & 951894999 red-brick Torbau).

Height source: alps-1944 (50 m alpine detail heightmap, which overrides
europe-30m-tiles-1944 in MountainPatchManager). H_origin = 938.79 m MSL; the
50 m ridge slopes steeply from +14.6 m at the north Ritterhaus edge (-16, +18)
down to -28 m at the SE Torbau cliff. Seating via grade=(-16.0, 18.0) keeps
the Upper Courtyard and Palas completely clear of the alpine ridge while the
stepped Lower Courtyard (-6 m) and deep rusticated limestone cliff walls
(BASE = -58.0 m) plunge cleanly into the forested mountainside.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (161.575, 67.054)
BASE = -58.0

# Exact OSM outer castle & crag perimeter (way/221601969, local metres, CCW).
OUTER_RING = [
    (-80.8, 7.0), (-73.8, -24.0), (-51.6, -20.9), (-27.0, -23.6),
    (-4.4, -33.5), (15.4, -30.4), (38.5, -32.8), (59.4, -33.5),
    (66.5, -31.4), (69.5, -22.2), (69.9, -9.4), (79.9, -4.5),
    (80.8, 12.8), (72.6, 22.9), (49.7, 30.0), (4.0, 33.5),
    (-16.9, 25.9), (-38.4, 19.5), (-69.3, 10.8),
]


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat, top=top)


def _extrude_ring(m, ring, z0, z1, mat, *, cap_top=True, cap_bottom=False):
    n = len(ring)
    st = len(m.verts)
    for x, y in ring:
        m.verts.append((x, y, z0))
    for x, y in ring:
        m.verts.append((x, y, z1))
    faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    if cap_top:
        faces.append(tuple(range(n, 2 * n)))
    if cap_bottom:
        faces.append(tuple(reversed(range(n))))
    m.add_faces(st, faces, mat)


def _rot_pt(x, y, cx, cy, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    dx, dy = x - cx, y - cy
    return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)


def _gable_box(m, cx, cy, lx, ly, z0, z_eave, z_ridge, wall_mat, roof_mat, *,
               ang=0.0, ridge_along="x", gable_mat=None):
    """Pitched-roof wing block (rotated by ang rad around (cx, cy))."""
    if gable_mat is None:
        gable_mat = wall_mat
    hx, hy = 0.5 * lx, 0.5 * ly
    c_loc = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    c = [_rot_pt(cx + px, cy + py, cx, cy, ang) for px, py in c_loc]
    # Vertical walls
    _extrude_ring(m, c, z0, z_eave, wall_mat, cap_top=False, cap_bottom=False)
    # Pitched gable roof
    if ridge_along == "x":
        r0 = _rot_pt(cx - hx, cy, cx, cy, ang)
        r1 = _rot_pt(cx + hx, cy, cx, cy, ang)
        verts = [
            (c[0][0], c[0][1], z_eave), (c[1][0], c[1][1], z_eave),
            (c[2][0], c[2][1], z_eave), (c[3][0], c[3][1], z_eave),
            (r0[0], r0[1], z_ridge), (r1[0], r1[1], z_ridge),
        ]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(0, 1, 5, 4), (2, 3, 4, 5)], roof_mat)
        m.add_faces(st, [(3, 0, 4), (1, 2, 5)], gable_mat)
    else:
        r0 = _rot_pt(cx, cy - hy, cx, cy, ang)
        r1 = _rot_pt(cx, cy + hy, cx, cy, ang)
        verts = [
            (c[0][0], c[0][1], z_eave), (c[1][0], c[1][1], z_eave),
            (c[2][0], c[2][1], z_eave), (c[3][0], c[3][1], z_eave),
            (r0[0], r0[1], z_ridge), (r1[0], r1[1], z_ridge),
        ]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(1, 2, 5, 4), (3, 0, 4, 5)], roof_mat)
        m.add_faces(st, [(0, 1, 4), (2, 3, 5)], gable_mat)


def _hip_box(m, cx, cy, lx, ly, z0, z_eave, z_ridge, wall_mat, roof_mat, *, ang=0.0):
    hx, hy = 0.5 * lx, 0.5 * ly
    c_loc = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    c = [_rot_pt(cx + px, cy + py, cx, cy, ang) for px, py in c_loc]
    _extrude_ring(m, c, z0, z_eave, wall_mat, cap_top=False, cap_bottom=False)
    inset = min(hx, hy) * 0.72
    if lx >= ly:
        r0 = _rot_pt(cx - max(0.2, hx - inset), cy, cx, cy, ang)
        r1 = _rot_pt(cx + max(0.2, hx - inset), cy, cx, cy, ang)
        verts = [
            (c[0][0], c[0][1], z_eave), (c[1][0], c[1][1], z_eave),
            (c[2][0], c[2][1], z_eave), (c[3][0], c[3][1], z_eave),
            (r0[0], r0[1], z_ridge), (r1[0], r1[1], z_ridge),
        ]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(0, 1, 5, 4), (2, 3, 4, 5), (3, 0, 4), (1, 2, 5)], roof_mat)
    else:
        r0 = _rot_pt(cx, cy - max(0.2, hy - inset), cx, cy, ang)
        r1 = _rot_pt(cx, cy + max(0.2, hy - inset), cx, cy, ang)
        verts = [
            (c[0][0], c[0][1], z_eave), (c[1][0], c[1][1], z_eave),
            (c[2][0], c[2][1], z_eave), (c[3][0], c[3][1], z_eave),
            (r0[0], r0[1], z_ridge), (r1[0], r1[1], z_ridge),
        ]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(1, 2, 5, 4), (3, 0, 4, 5), (0, 1, 4), (2, 3, 5)], roof_mat)


def _window_rows(m, x0, x1, y_face, z_levels, n_win, w_win, h_win, ny_dir, mat, *, ang=0.0, cx=0.0, cy=0.0):
    """Neo-Romanesque dark window bays along a horizontal facade."""
    span = (x1 - x0) / n_win
    off = 0.14 * ny_dir
    for z in z_levels:
        for i in range(n_win):
            xm = x0 + (i + 0.5) * span
            pa = _rot_pt(xm - 0.5 * w_win, y_face + off, cx, cy, ang)
            pb = _rot_pt(xm + 0.5 * w_win, y_face + off, cx, cy, ang)
            if ny_dir < 0:
                verts = [(pa[0], pa[1], z), (pb[0], pb[1], z), (pb[0], pb[1], z + h_win), (pa[0], pa[1], z + h_win)]
            else:
                verts = [(pb[0], pb[1], z), (pa[0], pa[1], z), (pa[0], pa[1], z + h_win), (pb[0], pb[1], z + h_win)]
            m.add(verts, [(0, 1, 2, 3)], mat)


def _conical_tower(m, cx, cy, z0, z_corbel, z_eave, z_tip, r_shaft, r_corbel, r_upper,
                   wall_mat, roof_mat, dark_mat, lod, *, machicolations=True,
                   sides=0, belvedere=False):
    """Neuschwanstein pale-limestone stair tower with corbelled gallery & spire.

    sides=0 keeps the round tower; sides=8 makes the octagonal stair tower. A
    belvedere cuts eight arched openings into the upper watch stage.
    """
    n = sides or (16, 12, 8)[lod]
    # Main limestone shaft
    section(m, cx, cy, [(z0, r_shaft * 1.04), (z_corbel, r_shaft)], wall_mat, n)
    if machicolations:
        # Corbelled Romanesque machicolation ring + cantilevered upper watch stage
        section(m, cx, cy, [
            (z_corbel, r_shaft),
            (z_corbel + 1.4, r_corbel),
            (z_corbel + 3.0, r_corbel),
            (z_corbel + 3.2, r_upper),
            (z_eave - 1.2, r_upper),
            (z_eave, r_upper * 1.12),
        ], wall_mat, n)
        if lod < 2:
            # Dark shadow band under corbelled gallery
            section(m, cx, cy, [(z_corbel + 0.2, r_shaft * 1.03),
                                (z_corbel + 1.1, r_corbel * 0.96)], dark_mat, n)
    else:
        section(m, cx, cy, [(z_corbel, r_shaft), (z_eave, r_upper)], wall_mat, n)
    if belvedere and lod <= 1:
        # Eight arched belvedere openings in the watch stage.
        z_b = z_corbel + 3.7
        for i in range(8):
            a = math.tau * (i + 0.5) / 8
            px, py = cx + r_upper * 0.96 * math.cos(a), cy + r_upper * 0.96 * math.sin(a)
            w = 0.95
            m.beam((px, py, z_b + 0.15), (px, py, z_eave - 1.55), w, dark_mat,
                   sides=4)
            m.beam((px, py, z_b), (px, py, z_b + 0.28), w + 0.32, wall_mat,
                   sides=4)
            m.beam((px, py, z_eave - 1.55), (px, py, z_eave - 1.22),
                   w + 0.32, wall_mat, sides=4)
        if lod == 0:
            # Stepped corbel brackets under the gallery ring.
            for i in range(16):
                a = math.tau * (i + 0.5) / 16
                px, py = cx + (r_shaft + 0.18) * math.cos(a), cy + (r_shaft + 0.18) * math.sin(a)
                m.block(px, py, z_corbel - 0.45, 0.24, 0.24, 0.55, wall_mat)
    # Steep conical slate/copper spire with flared eaves & finial needle
    r_eave = (r_upper * 1.16) if machicolations else (r_upper * 1.12)
    z_mid = z_eave + (z_tip - z_eave) * 0.45
    section(m, cx, cy, [
        (z_eave - 0.3, r_eave),
        (z_mid, r_eave * 0.42),
        (z_tip - 1.8, 0.25),
        (z_tip, 0.05),
    ], roof_mat, n)
    if lod <= 1:
        # Slate collar bands and a small finial ball.
        section(m, cx, cy, [(z_eave + (z_tip - z_eave) * 0.30, r_eave * 0.60),
                            (z_eave + (z_tip - z_eave) * 0.33, r_eave * 0.56)],
                dark_mat, n)
        section(m, cx, cy, [(z_tip - 1.35, 0.30), (z_tip - 1.05, 0.18)],
                wall_mat, n)


def _arch_window(m, axis, sign, face, u, z0, w, h, trim, dark):
    """A Romanesque round-arched window: dark recess, stepped arch, stone frame."""
    def bx(u0, u1, d0, d1, za, zb, mat):
        if axis == "y":
            _box(m, u0, u1, min(face + sign * d0, face + sign * d1),
                 max(face + sign * d0, face + sign * d1), za, zb, mat)
        else:
            _box(m, min(face + sign * d0, face + sign * d1),
                 max(face + sign * d0, face + sign * d1), u0, u1, za, zb, mat)

    bx(u - w / 2, u + w / 2, 0.02, 0.10, z0, z0 + h * 0.78, dark)
    for frac, ww in ((0.78, 0.42), (0.88, 0.28), (0.96, 0.14)):
        bx(u - w * ww, u + w * ww, 0.03, 0.11, z0 + h * frac,
           z0 + h * (frac + 0.10), dark)
    for s in (-1.0, 1.0):
        bx(u + s * w / 2 - 0.09, u + s * w / 2 + 0.09, 0.0, 0.16,
           z0 - 0.10, z0 + h * 0.82, trim)
    bx(u - w / 2 - 0.09, u + w / 2 + 0.09, 0.0, 0.17,
       z0 - 0.24, z0 - 0.06, trim)
    for frac, ww in ((0.80, 0.50), (0.90, 0.34), (0.99, 0.18)):
        bx(u - w * ww, u + w * ww, 0.0, 0.16, z0 + h * frac,
           z0 + h * (frac + 0.10), trim)


def _quoins(m, x0, x1, y0, y1, z0, z1, n, mat, *, size=0.42, proud=0.05):
    """Alternating dressed corner stones on an axis-aligned block."""
    for k in range(n):
        zz = z0 + (z1 - z0) * k / n
        off = (k % 2) * size * 0.5
        for xx, sx in ((x0, -1.0), (x1, 1.0)):
            for yy, sy in ((y0, -1.0), (y1, 1.0)):
                m.block(xx + sx * proud * 0.5, yy + sy * proud * 0.5, zz,
                        size, size, (z1 - z0) / n * 0.82, mat)


def _string_course(m, x0, x1, y0, y1, z, mat, *, h=0.16, proud=0.06):
    _box(m, x0 - proud, x1 + proud, y0 - proud, y0 + 0.02, z, z + h, mat)
    _box(m, x0 - proud, x1 + proud, y1 - 0.02, y1 + proud, z, z + h, mat)
    _box(m, x0 - proud, x0 + 0.02, y0 - proud, y1 + proud, z, z + h, mat)
    _box(m, x1 - 0.02, x1 + proud, y0 - proud, y1 + proud, z, z + h, mat)


def _roof_seams(m, cx, cy, lx, ly, z_eave, z_ridge, mat, n, *, ang=0.0):
    hx, hy = 0.5 * lx, 0.5 * ly
    for i in range(n):
        xx = cx - hx + lx * (i + 0.5) / n
        for s in (-1.0, 1.0):
            a = _rot_pt(xx, cy + s * hy, cx, cy, ang)
            b = _rot_pt(xx, cy + s * 0.03, cx, cy, ang)
            m.beam((a[0], a[1], z_eave + 0.03), (b[0], b[1], z_ridge - 0.02),
                   0.08, mat, depth=0.05)


def _crow_steps(m, x, y0, y1, z_eave, z_ridge, mat, *, sign=1.0, n=7):
    """Stepped crow-stone blocks along both raking edges of a gable at x."""
    yc = 0.5 * (y0 + y1)
    half = 0.5 * (y1 - y0)
    for i in range(n):
        t = (i + 0.5) / n
        zz = z_eave + (z_ridge - z_eave) * t
        for sgn in (-1.0, 1.0):
            yy = yc + sgn * half * (1.0 - t)
            m.block(x + sign * 0.17, yy, zz, 0.38, 0.72, 0.58, mat)
    m.block(x + sign * 0.17, yc, z_ridge - 0.15, 0.38, 1.20, 0.55, mat)


def _dormer(m, cx, cy, z_eave, w, d, h, wall_mat, roof_mat, *, ang=0.0):
    _gable_box(m, cx, cy, w, d, z_eave - 0.8, z_eave + h * 0.6, z_eave + h, wall_mat, roof_mat,
               ang=ang, ridge_along="y")


def build(m, lod):
    # Calibrated Bavarian alpine limestone palette (noon-safe off-white, never glaring!)
    mats = {
        "stone": material("NeuschwansteinLimestone", (0.420, 0.400, 0.360), 0.88),
        "stone_warm": material("NeuschwansteinSandstone", (0.395, 0.365, 0.305), 0.90),
        "crag": material("NeuschwansteinCliffWall", (0.24, 0.23, 0.21), 0.96),
        "crag_dark": material("NeuschwansteinCliffShadow", (0.17, 0.17, 0.15), 0.96),
        "brick": material("NeuschwansteinTorbauBrick", (0.30, 0.08, 0.028), 0.88),
        "slate": material("NeuschwansteinBlueSlate", (0.09, 0.11, 0.14), 0.78),
        "spire": material("NeuschwansteinSpireCopper", (0.13, 0.20, 0.18), 0.72),
        "win": material("NeuschwansteinWindow", (0.06, 0.07, 0.09), 0.55),
        "court": material("NeuschwansteinCourtyard", (0.33, 0.32, 0.29), 0.94),
    }

    # --- 1. Naturalistic Stepped Alpine Crag Retaining Foundation (traces way/221601969) ---
    # Sunk low around the cliff base (z = -18 m) so it reads as weathered rocky bastion
    # footings emerging from the forested ridge — NEVER a bright flat apron — while matching
    # the surveyed OSM castle/terrace boundary cleanly.
    _extrude_ring(m, OUTER_RING, BASE, -18.0, mats["crag_dark"], cap_top=True, cap_bottom=False)
    if lod == 0:
        # Weathered limestone strata ledges on the crag face.
        for k, zz in enumerate((-50.0, -43.0, -36.0, -29.0, -23.0)):
            ring = [(x * 1.004, y * 1.004) for x, y in OUTER_RING]
            _extrude_ring(m, ring, zz, zz + 0.55,
                          mats["crag"] if k % 2 == 0 else mats["crag_dark"],
                          cap_top=True, cap_bottom=False)

    # Upper Courtyard rock-and-stone bastion terrace (z = 0.0 m)
    upper_court = [
        (-74.0, -21.0), (-50.5, -18.0), (-15.0, -24.5), (10.5, -24.5),
        (33.0, -24.0), (33.0, -10.0), (36.4, -6.0), (36.4, -1.0),
        (32.5, 2.5), (32.5, 14.5), (-14.5, 18.5), (-52.0, 10.5), (-76.0, 2.5),
    ]
    _extrude_ring(m, upper_court, BASE, 0.0, mats["crag"], cap_top=True, cap_bottom=False)
    # Courtyard gravel surface inset slightly on top
    _extrude_ring(m, [(-17.0, -12.5), (32.0, -12.5), (32.0, 5.5), (-17.0, 5.5)], -0.2, 0.15,
                  mats["court"], cap_top=True, cap_bottom=False)

    # Lower Courtyard bastion terrace (east, z_low = -6.0 m matching real 6 m drop & alpine slope!)
    z_low = -6.0
    lower_court = [
        (32.5, -28.0), (59.5, -28.5), (65.0, -22.0), (65.0, 16.0),
        (36.0, 15.0), (32.5, 5.5),
    ]
    _extrude_ring(m, lower_court, BASE, z_low, mats["crag"], cap_top=True, cap_bottom=False)
    # South bastion retaining wall parapet along way/221599099 (x = 10..60, y = -28..-22)
    _box(m, 10.0, 60.0, -28.2, -25.0, BASE, z_low + 3.2, mats["crag"])
    # Curved bastion retaining wall separating upper and lower courtyards (way/221599104)
    _box(m, 32.0, 35.5, -24.0, 5.5, BASE, 0.6, mats["stone_warm"])

    # --- 2. PALAS (West Throne Hall + East Singers' Hall) — THE Iconic Silhouette! ---
    # 2a. West Palas wing (way/223110819: x = -75.8..-50.4, y = -19.7..+7.6, rotated -13 deg)
    ang_w = math.radians(-13.5)
    cx_w, cy_w = -62.8, -6.2
    _gable_box(m, cx_w, cy_w, 25.4, 21.8, -6.0, 31.5, 44.5, mats["stone"], mats["slate"],
               ang=ang_w, ridge_along="x")
    if lod == 0:
        _roof_seams(m, cx_w, cy_w, 25.4, 21.8, 31.5, 44.5, mats["slate"],
                    12, ang=ang_w)
        # Dressed corner stones following the rotated wing corners.
        for dx, dy in ((-12.7, -10.9), (12.7, -10.9), (12.7, 10.9), (-12.7, 10.9)):
            px, py = _rot_pt(cx_w + dx, cy_w + dy, cx_w, cy_w, ang_w)
            for k in range(7):
                m.block(px, py, -2.0 + k * 4.2, 0.55, 0.55, 0.62,
                        mats["stone_warm"] if k % 2 == 0 else mats["stone"])
    # Deep rusticated foundation plinth under West Palas
    _box(m, -75.5, -50.5, -19.2, 7.2, BASE, -5.5, mats["crag"])
    # Iconic 2-tier projecting loggia balcony on the West Gable facade (way/223145713, ref_1 & ref_3!)
    _gable_box(m, -74.0, -9.0, 3.2, 11.2, 14.0, 23.2, 24.8, mats["stone_warm"], mats["slate"],
               ang=ang_w, ridge_along="y")
    if lod < 2:
        # Two-tier Romanesque arcaded loggia on the west gable.
        for z_bal in (15.5, 19.8):
            for dy in (-3.6, -1.8, 0.0, 1.8, 3.6):
                p = _rot_pt(-75.7, -9.0 + dy, -74.0, -9.0, ang_w)
                _box(m, p[0] - 0.5, p[0] + 0.5, p[1] - 0.5, p[1] + 0.5,
                     z_bal, z_bal + 2.4, mats["win"])
                if lod == 0:
                    for xa, xb, ya, yb, za, zb in (
                            (-0.64, -0.46, -0.64, 0.64, z_bal - 0.2, z_bal + 2.58),
                            (0.46, 0.64, -0.64, 0.64, z_bal - 0.2, z_bal + 2.58),
                            (-0.64, 0.64, -0.64, 0.64, z_bal + 2.38, z_bal + 2.58),
                            (-0.64, 0.64, -0.64, 0.64, z_bal - 0.2, z_bal - 0.02)):
                        _box(m, p[0] + xa, p[0] + xb, p[1] + ya, p[1] + yb,
                             za, zb, mats["stone_warm"])
                    _box(m, p[0] - 0.34, p[0] + 0.34, p[1] - 0.34, p[1] + 0.34,
                         z_bal + 2.40, z_bal + 2.62, mats["win"])
                    _box(m, p[0] - 0.20, p[0] + 0.20, p[1] - 0.20, p[1] + 0.20,
                         z_bal + 2.58, z_bal + 2.74, mats["win"])
            if lod == 0:
                for dy in (-4.5, -2.7, -0.9, 0.9, 2.7, 4.5):
                    px, py = _rot_pt(-75.5, -9.0 + dy, -74.0, -9.0, ang_w)
                    section(m, px, py, [(z_bal - 0.1, 0.20), (z_bal + 0.2, 0.16),
                                        (z_bal + 2.4, 0.16), (z_bal + 2.7, 0.25)],
                            mats["stone_warm"], 6)
        # Twin slender corner bartizan turrets pinned cleanly to the rotated West Gable corners
        for dy_b in (-10.6, 10.6):
            bx, by = _rot_pt(cx_w - 12.6, cy_w + dy_b, cx_w, cy_w, ang_w)
            _conical_tower(m, bx, by, 25.0, 31.0, 34.5, 42.0, 1.25, 1.45, 1.25,
                           mats["stone"], mats["slate"], mats["win"], lod, machicolations=False)
        # West Palas south & north Romanesque window rows
        _window_rows(m, cx_w - 10.0, cx_w + 10.0, cy_w - 10.9, (6.0, 13.0, 20.0, 26.2), 5, 1.7, 3.0, -1,
                     mats["win"], ang=ang_w, cx=cx_w, cy=cy_w)
        _window_rows(m, cx_w - 10.0, cx_w + 10.0, cy_w + 10.9, (12.0, 19.0, 26.0), 4, 1.7, 3.0, 1,
                     mats["win"], ang=ang_w, cx=cx_w, cy=cy_w)

    # 2b. East Palas / Singers' Hall wing (way/223140032: x = -51.4..-16.9, y = -10.9..+5.4)
    _gable_box(m, -34.1, -2.7, 34.6, 16.3, -4.0, 31.0, 43.2, mats["stone"], mats["slate"], ridge_along="x")
    if lod == 0:
        _roof_seams(m, -34.1, -2.7, 34.6, 16.3, 31.0, 43.2, mats["slate"], 16)
        _quoins(m, -51.4, -16.8, -10.85, 5.45, -2.0, 31.0, 8,
                mats["stone_warm"], size=0.5)
        for zz in (5.8, 12.4, 18.8, 25.2, 30.4):
            _string_course(m, -51.4, -16.8, -10.85, 5.45, zz, mats["stone_warm"])
        _crow_steps(m, -16.9, -10.9, 5.4, 31.0, 43.2, mats["stone"],
                    sign=1.0, n=7)
    # South courtyard gallery/arcade wing (way/223069512: x = -32.5..-21.4, y = -14.2..-10.0, h = 20 m)
    _gable_box(m, -27.0, -12.1, 11.2, 4.2, -4.0, 18.2, 20.4, mats["stone"], mats["slate"], ridge_along="x")
    # North projecting bays: Stair bay (way/223179004) & Wintergarten (way/223179003) & North annex (way/223140029)
    _hip_box(m, -30.8, 5.5, 4.8, 11.4, -2.0, 33.5, 39.2, mats["stone"], mats["slate"])
    _hip_box(m, -24.0, 7.2, 9.2, 4.2, -2.0, 27.5, 29.5, mats["stone"], mats["slate"])
    _hip_box(m, -49.0, 3.2, 4.8, 9.4, -2.0, 33.0, 36.2, mats["stone"], mats["slate"])

    if lod < 2:
        # Twin east gable corner bartizan turrets (way/223145711 & way/223145712, height 39 m!)
        for bx, by in ((-17.5, 5.3), (-16.9, -9.7)):
            _conical_tower(m, bx, by, 24.0, 30.5, 33.0, 40.5, 1.15, 1.35, 1.15,
                           mats["stone"], mats["slate"], mats["win"], lod, machicolations=False)
        # Signature roof dormers along the East Palas south & north steep slate slopes (ref_3!)
        for dx in (-43.0, -35.5, -28.0, -21.5):
            _dormer(m, dx, -9.6, 31.5, 2.2, 2.6, 4.6, mats["stone"], mats["slate"])
            _dormer(m, dx, 4.2, 31.5, 2.2, 2.6, 4.6, mats["stone"], mats["slate"])
        # Romanesque arched window tiers on the East Palas south, north and gable faces.
        if lod == 0:
            for zz in (6.5, 13.0, 19.5, 25.5):
                for i in range(7):
                    xx = -47.0 + 27.5 * (i + 0.5) / 7
                    _arch_window(m, "y", -1, -10.85, xx, zz, 1.7, 3.0,
                                 mats["stone_warm"], mats["win"])
            for zz in (12.5, 19.5, 25.5):
                for i in range(6):
                    xx = -47.0 + 27.5 * (i + 0.5) / 6
                    _arch_window(m, "y", 1, 5.45, xx, zz, 1.7, 3.0,
                                 mats["stone_warm"], mats["win"])
            for zg in (12.0, 19.0, 26.0, 33.5):
                for yg in (-5.5, -2.7, 0.1):
                    if zg > 31.0 and abs(yg + 2.7) > 1.0:
                        continue
                    _arch_window(m, "x", 1, -16.9, yg, zg, 1.6, 2.8,
                                 mats["stone_warm"], mats["win"])

    # --- 3. TWIN PALAS ROUND TOWERS (65 m North Tower & 52 m South Tower) ---
    # 3a. 65 m North Stair Tower (Treppenturm: way/1573767747 & way/221599097 at (-55.6, +8.2))
    _conical_tower(m, -55.6, 8.2, -6.0, 40.5, 51.0, 65.0, 3.85, 4.55, 3.15,
                   mats["stone"], mats["spire"], mats["win"], lod,
                   machicolations=True, sides=8, belvedere=True)
    if lod == 0:
        for zz in (6.0, 14.0, 22.0, 31.0):
            for a in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
                px, py = -55.6 + 3.8 * math.cos(a), 8.2 + 3.8 * math.sin(a)
                m.block(px, py, zz, 0.30, 0.30, 1.5, mats["win"])
    # Attached upper bartizan turret on west flank of North Tower (way/223116018 at (-58.4, 6.8), h = 61 m)
    if lod < 2:
        _conical_tower(m, -58.4, 6.8, 42.0, 52.0, 55.5, 61.5, 0.95, 1.15, 0.95,
                       mats["stone"], mats["spire"], mats["win"], lod, machicolations=False)
    # 3b. 52 m South Round Tower (way/223140028 at (-48.0, -13.5)) — foreground star of ref_3.jpg!
    _conical_tower(m, -48.0, -13.5, -8.0, 36.5, 42.0, 52.5, 2.85, 3.45, 2.55,
                   mats["stone"], mats["spire"], mats["win"], lod, machicolations=True)
    if lod == 0:
        for zz in (2.0, 10.0, 18.0, 27.0):
            for a in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
                px, py = -48.0 + 2.8 * math.cos(a), -13.5 + 2.8 * math.sin(a)
                m.block(px, py, zz, 0.28, 0.28, 1.4, mats["win"])

    # --- 4. KEMENATE (Bower) & Dramatic South Cliff Buttress Arch (ref_3.jpg centre!) ---
    # Main Kemenate block (way/221599087: x = -14.6..+9.8, y = -23.2..-13.2, h = 18 m)
    _gable_box(m, -2.4, -18.2, 24.4, 10.0, -4.0, 13.5, 19.0, mats["stone"], mats["slate"], ridge_along="x")
    if lod == 0:
        _roof_seams(m, -2.4, -18.2, 24.4, 10.0, 13.5, 19.0, mats["slate"], 10)
        _quoins(m, -14.6, 9.8, -23.2, -13.2, -2.0, 13.5, 5,
                mats["stone_warm"], size=0.46)
        for zz in (3.0, 7.0, 11.5):
            _string_course(m, -14.6, 9.8, -23.2, -13.2, zz, mats["stone_warm"])
    # Transverse projecting south wing & polygonal apse (way/1573767741/7742: x = -5.6..+0.1, y = -25.8..-12.1)
    _gable_box(m, -2.8, -19.0, 5.7, 13.4, -4.0, 13.8, 19.5, mats["stone"], mats["slate"], ridge_along="y")
    # SW Kemenate corner tower (way/223110824: x = -17.2..-11.6, y = -23.8..-18.5, h = 22 m)
    _box(m, -17.2, -11.6, -23.8, -18.5, -4.0, 17.5, mats["stone"])
    _box(m, -17.2, -11.6, -23.8, -18.5, 17.5, 22.8, mats["slate"], top=(0.2, 0.2))
    # Connecting bridge between Palas and Kemenate (way/223071829)
    _gable_box(m, -18.0, -16.2, 6.8, 5.0, -4.0, 10.5, 12.6, mats["stone"], mats["slate"], ridge_along="x")
    # Massive rusticated cliff piers + deep vertical stone arch plunging down the south rock face (ref_3!)
    _box(m, -17.0, -6.5, -24.8, -19.0, BASE, -3.5, mats["crag"])
    _box(m, -0.5, 10.2, -24.8, -19.0, BASE, -3.5, mats["crag"])
    _box(m, -6.5, -0.5, -24.5, -20.5, -10.0, -3.5, mats["crag"])
    _box(m, -6.2, -0.8, -23.8, -20.0, BASE, -10.0, mats["crag_dark"])  # deep recessed arch shadow
    if lod == 0:
        for zz in (3.5, 8.8):
            for i in range(6):
                xx = -13.0 + 21.5 * (i + 0.5) / 6
                _arch_window(m, "y", -1, -23.25, xx, zz, 1.35, 2.4,
                             mats["stone_warm"], mats["win"])
        for zz in (4.5, 9.2):
            for xx in (-3.6, -1.6):
                _arch_window(m, "y", -1, -25.75, xx, zz, 1.15, 2.1,
                             mats["stone_warm"], mats["win"])

    # --- 5. RITTERHAUS (Knights' House) & North Connecting Gallery ---
    # Central tall Ritterhaus gable block (way/1573692063: x = -4.8..+5.6, y = +9.6..+19.1, h = 31 m)
    _gable_box(m, 0.4, 14.3, 10.4, 9.5, -2.0, 26.2, 31.5, mats["stone"], mats["slate"], ridge_along="x")
    if lod == 0:
        _roof_seams(m, 0.4, 14.3, 10.4, 9.5, 26.2, 31.5, mats["slate"], 8)
        _quoins(m, -4.8, 5.6, 9.55, 19.05, -2.0, 26.2, 6,
                mats["stone_warm"], size=0.44)
        for zz in (4.5, 10.5, 17.0, 23.0):
            _string_course(m, -4.8, 5.6, 9.55, 19.05, zz, mats["stone_warm"])
        for zz in (4.8, 11.5, 18.5, 23.5):
            for i in range(3):
                xx = -3.5 + 8.0 * (i + 0.5) / 3
                _arch_window(m, "y", 1, 19.05, xx, zz, 1.35, 2.6,
                             mats["stone_warm"], mats["win"])
                _arch_window(m, "y", -1, 9.55, xx, zz, 1.35, 2.6,
                             mats["stone_warm"], mats["win"])
    # Flanking side-hipped wings (way/1573692064, 1573692065, 1573767744)
    _hip_box(m, -6.5, 13.5, 4.0, 7.8, -2.0, 22.5, 26.5, mats["stone"], mats["slate"])
    _hip_box(m, 8.9, 12.3, 6.8, 4.8, -2.0, 22.5, 26.5, mats["stone"], mats["slate"])
    _hip_box(m, -11.5, 12.0, 6.4, 5.2, -2.0, 17.0, 19.5, mats["stone"], mats["slate"])
    # Slender Ritterhaus round stair turret (way/223069511 at (6.8, 16.0), r = 2.05 m, h = 36 m)
    _conical_tower(m, 6.8, 16.0, -2.0, 28.0, 31.5, 36.8, 2.0, 2.25, 2.0,
                   mats["stone"], mats["slate"], mats["win"], lod, machicolations=False)
    # Long north courtyard connecting gallery (way/223069513: x = -19.5..+28.0, y = +5.3..+10.5, h = 19 m)
    _gable_box(m, 4.2, 7.9, 47.5, 5.2, -2.0, 16.5, 19.2, mats["stone"], mats["slate"], ridge_along="x")

    # --- 6. VIERECKTURM (45 m Square Tower with Cylindrical Belfry — iconic right-centre of ref_3!) ---
    # Square shaft (way/221599098: x = 27.8..37.2, y = 5.4..15.1, z = -6..28 m)
    _box(m, 27.8, 37.2, 5.4, 15.1, BASE, 28.0, mats["stone"])
    # Overhanging corbelled square watch-gallery (way/223069515: x = 27.0..38.1, y = 4.6..15.9, z = 28..33 m)
    _box(m, 27.0, 38.1, 4.6, 15.9, 28.0, 33.2, mats["stone"])
    if lod < 2:
        _box(m, 27.4, 37.6, 5.0, 15.5, 27.1, 28.0, mats["win"])  # corbel machicolation shadow
        # Subtle crenellation parapet band around gallery + slender vertical tower windows
        _box(m, 26.8, 38.3, 4.4, 16.1, 32.8, 33.6, mats["stone_warm"])
        if lod == 0:
            _quoins(m, 27.8, 37.2, 5.4, 15.1, -4.0, 27.8, 8,
                    mats["stone_warm"], size=0.46)
            for zz in (2.0, 9.0, 16.0, 23.0):
                _string_course(m, 27.8, 37.2, 5.4, 15.1, zz, mats["stone_warm"])
            for zv in (10.0, 16.5, 22.5):
                for xx in (29.6, 32.4, 35.2):
                    _arch_window(m, "y", -1, 5.4, xx, zv, 1.35, 2.4,
                                 mats["stone_warm"], mats["win"])
                for yy in (8.6, 11.8):
                    _arch_window(m, "x", 1, 37.2, yy, zv, 1.35, 2.4,
                                 mats["stone_warm"], mats["win"])
            # Merloned parapet around the corbelled watch gallery.
            for i in range(10):
                xx = 27.2 + 10.7 * (i + 0.5) / 10
                _box(m, xx - 0.36, xx + 0.36, 4.35, 4.95, 33.4, 34.3, mats["stone"])
                _box(m, xx - 0.36, xx + 0.36, 15.55, 16.15, 33.4, 34.3, mats["stone"])
            for i in range(7):
                yy = 4.9 + 11.4 * (i + 0.5) / 7
                _box(m, 26.75, 27.35, yy - 0.36, yy + 0.36, 33.4, 34.3, mats["stone"])
                _box(m, 37.75, 38.35, yy - 0.36, yy + 0.36, 33.4, 34.3, mats["stone"])
        elif lod == 1:
            for zv in (10.0, 16.5, 22.5):
                _box(m, 31.8, 33.2, 5.2, 5.6, zv, zv + 2.4, mats["win"])
                _box(m, 37.0, 37.4, 9.6, 11.0, zv, zv + 2.4, mats["win"])
    # Cylindrical upper drum + circular cantilevered turret + conical slate cap (way/1573767743 & 223069514)
    _conical_tower(m, 32.5, 10.3, 32.8, 37.5, 40.5, 46.2, 3.35, 4.25, 4.05,
                   mats["stone"], mats["slate"], mats["win"], lod, machicolations=True)

    # --- 7. TORBAU (Red-Brick East Gatehouse — way/221599096 & 951894999) ---
    # Seated at Lower Courtyard grade z_low = -6.0 m; iconic vivid red brick over sandstone plinth!
    # North connecting wall-house (way/221599086: x = 36.9..55.2, y = 10.6..14.4, h = 14 m above z_low)
    _gable_box(m, 46.0, 12.5, 18.3, 3.8, BASE, z_low + 11.5, z_low + 14.5, mats["stone"], mats["slate"], ridge_along="x")
    # Sandstone base plinth across full Torbau width (x = 54.4..62.6, y = -21.4..+14.5)
    _box(m, 54.4, 62.6, -21.4, 14.5, BASE, z_low + 10.5, mats["stone_warm"])
    # Red-brick North & South Torbau wings (way/223110818 & 223110825)
    _hip_box(m, 58.4, 7.5, 7.0, 14.0, z_low + 10.2, z_low + 15.8, z_low + 18.8, mats["brick"], mats["slate"])
    _hip_box(m, 58.9, -14.2, 6.6, 14.2, z_low + 10.2, z_low + 15.8, z_low + 18.8, mats["brick"], mats["slate"])
    # Central taller red-brick Gate Tower with crow-stepped gables (way/951894999 & 223110820)
    _gable_box(m, 58.5, -3.4, 8.2, 13.8, z_low + 10.2, z_low + 18.8, z_low + 24.5, mats["brick"], mats["slate"],
               ridge_along="y")
    # East entrance arch portal shadow (way/223110823)
    _box(m, 62.2, 64.0, -7.2, 0.5, z_low, z_low + 10.5, mats["stone_warm"])
    if lod == 0:
        # Sandstone-framed arched gate portal in the east face.
        _arch_window(m, "x", 1, 64.0, -3.4, z_low, 4.2, 8.2,
                     mats["stone_warm"], mats["win"])
        # Windows along the two red-brick Torbau wing faces.
        for wy in (-17.5, -13.5, -9.5):
            _arch_window(m, "x", 1, 62.20, wy, z_low + 11.6, 1.45, 2.7,
                         mats["stone_warm"], mats["win"])
        for wy in (4.5, 8.5, 12.0):
            _arch_window(m, "x", 1, 61.90, wy, z_low + 11.6, 1.45, 2.7,
                         mats["stone_warm"], mats["win"])
        # Sandstone Gatehouse cresting along the gate-tower ridge.
        for i in range(9):
            yy = -10.1 + 13.2 * (i + 0.5) / 9
            _box(m, 58.1, 58.9, yy - 0.42, yy + 0.42, z_low + 24.4,
                 z_low + 25.2, mats["stone_warm"])
        _box(m, 58.15, 58.85, -10.2, 3.4, z_low + 25.15, z_low + 25.45,
             mats["stone_warm"])
        # Crenellated sandstone cresting along the north wall-house ridge.
        for i in range(8):
            xx = 37.5 + 17.0 * (i + 0.5) / 8
            _box(m, xx - 0.45, xx + 0.45, 11.9, 13.1, z_low + 14.35,
                 z_low + 15.15, mats["stone_warm"])
    elif lod == 1:
        _box(m, 63.8, 64.2, -5.0, -1.8, z_low + 0.5, z_low + 6.5, mats["win"])
        for wy in (-17.5, -13.5, -9.5, 4.5, 8.5, 12.0):
            _box(m, 62.0, 62.42, wy - 0.65, wy + 0.65, z_low + 11.8,
                 z_low + 14.3, mats["win"])
    # Twin circular sandstone flanking towers at NE (way/221599083) and SE (way/221599084, visible far right of ref_3!)
    _conical_tower(m, 61.5, 14.6, BASE, z_low + 18.5, z_low + 21.0, z_low + 25.5, 2.25, 2.55, 2.25,
                   mats["stone_warm"], mats["slate"], mats["win"], lod, machicolations=False)
    _conical_tower(m, 62.9, -21.6, BASE, z_low + 19.0, z_low + 22.5, z_low + 25.8, 2.2, 2.55, 2.35,
                   mats["stone_warm"], mats["slate"], mats["win"], lod, machicolations=True)


export("neuschwanstein", SIZE, build, grade=(-16.0, 18.0))
