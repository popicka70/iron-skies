"""Dormition Cathedral Ruins, Kyiv Pechersk Lavra — mid-1944 state (spec 0010, ukraine-west-1944).

Founded 1073, transformed in Ukrainian Baroque 1722-1729. Blown up by mines on
3 November 1941 during the German occupation of Kyiv; remained a dramatic ruin
until its reconstruction in 1998-2000.

Mid-1944 state verified from historical photographs (lavra_ruin/ref_00.jpg,
ref_01.jpg, Wikimedia Commons CC BY 3.0):
  - The main nave, central dome, west facade and north/central aisles collapsed
    into jagged low brick wall stubs and a massive brick-and-mortar rubble field.
  - ONLY the southeast chapel of St John the Theologian (Ioann Bohoslov, at the
    +X, +Y corner of the cathedral plan) remained standing with its whitewashed
    Ukrainian Baroque apse/walls, green sheet-metal roof, octagonal drum and
    single gilded Baroque pear-shaped dome + lantern (~38.5 m apex).
  - Directly northwest of the surviving chapel stood a jagged ~21 m masonry
    shard of the eastern crossing pier and torn brick apse wall with exposed
    red-brown brick core and grey lime-plaster interior faces.

OSM anchor: relation/9395269 in pinned ukraine-261204.osm.pbf (area 2,242.93 m2,
envelope 48.094 x 50.585 m, heading 135.8391 deg: +X south-southeast, +Y east-
northeast toward the five apses, -Y west-southwest toward the Great Lavra Bell
Tower & Trinity Gate; GLO-90 relief 2.09 m, 192.11..194.20 m MSL).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_kyiv_lavra_dormition_ruin.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (48.094, 50.585)
BASE = -3.8

# Outer footprint ring in local metres (from relation/9395269)
OUTER_RING = [
    (-24.04, 18.72), (-22.43, 21.14), (-19.31, 22.59), (-16.57, 21.27),
    (-15.49, 19.09), (-14.09, 21.26), (-11.42, 22.40), (-9.21, 21.37),
    (-7.17, 19.00), (-6.38, 21.44), (-3.59, 24.47), (-0.38, 25.29),
    (3.51, 23.84), (5.92, 21.42), (6.78, 19.20), (8.70, 21.66),
    (11.55, 23.20), (14.06, 22.12), (15.89, 19.35), (17.39, 21.58),
    (19.76, 23.06), (22.47, 21.99), (24.05, 18.78), (24.05, -25.16),
    (2.45, -25.18), (2.45, -21.01), (-4.80, -21.01), (-4.80, -25.27),
    (-24.05, -25.29),
]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _poly_prism(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _oct_prism(m, cx, cy, rb, rt, z0, z1, mat, n=8, phase=math.pi / 8.0):
    lo = [(cx + rb * math.cos(phase + math.tau * i / n),
           cy + rb * math.sin(phase + math.tau * i / n), z0) for i in range(n)]
    hi = [(cx + rt * math.cos(phase + math.tau * i / n),
           cy + rt * math.sin(phase + math.tau * i / n), z1) for i in range(n)]
    m.prism(lo, hi, mat)


def _lathe(m, cx, cy, profile, segs, mat, *, phase=0.0, smooth=True):
    start = len(m.verts)
    for z, r in profile:
        rr = max(0.03, r)
        for i in range(segs):
            a = phase + math.tau * i / segs
            m.verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
    faces = []
    for k in range(len(profile) - 1):
        r0 = k * segs
        r1 = (k + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((r0 + i, r0 + j, r1 + j, r1 + i))
    m.add_faces(start, faces, mat, smooth=smooth)
    top = (len(profile) - 1) * segs
    m.add_faces(start, [tuple(reversed(range(segs))), tuple(range(top, top + segs))], mat)


def _pear_dome(m, cx, cy, z_drum0, drum_h, drum_r, dome_h, mat_drum, mat_void,
               mat_trim, mat_gold, mat_gold_rib, lod):
    """Ukrainian Baroque octagonal drum + smooth non-folding pear dome + lantern + cross."""
    segs = 24 if lod == 0 else (16 if lod == 1 else 10)
    phase = math.pi / 8.0
    # Octagonal white drum
    _oct_prism(m, cx, cy, drum_r + 0.30, drum_r + 0.30, z_drum0, z_drum0 + 0.6, mat_trim, 8, phase)
    _oct_prism(m, cx, cy, drum_r, drum_r, z_drum0 + 0.6, z_drum0 + drum_h - 0.55, mat_drum, 8, phase)
    _oct_prism(m, cx, cy, drum_r + 0.42, drum_r + 0.48, z_drum0 + drum_h - 0.55, z_drum0 + drum_h, mat_trim, 8, phase)

    # 8 arched drum windows
    if lod < 2:
        ap = drum_r * math.cos(math.pi / 8.0)
        for i in range(8):
            a = math.tau * i / 8.0
            nx, ny = math.cos(a), math.sin(a)
            tx, ty = -ny, nx
            wx, wy = cx + nx * (ap + 0.04), cy + ny * (ap + 0.04)
            hw = drum_r * 0.20
            pts = [
                (wx - tx * hw, wy - ty * hw),
                (wx + tx * hw, wy + ty * hw),
                (wx + tx * hw + nx * 0.16, wy + ty * hw + ny * 0.16),
                (wx - tx * hw + nx * 0.16, wy - ty * hw + ny * 0.16),
            ]
            _poly_prism(m, pts, z_drum0 + 1.1, z_drum0 + drum_h - 1.35, mat_void)

    # Smooth Ukrainian Baroque pear-shaped gilded dome (never folds or pinches!)
    zd = z_drum0 + drum_h
    profile = [
        (zd,                 drum_r * 1.02),
        (zd + dome_h * 0.12, drum_r * 1.15),
        (zd + dome_h * 0.28, drum_r * 1.18),
        (zd + dome_h * 0.46, drum_r * 1.04),
        (zd + dome_h * 0.64, drum_r * 0.78),
        (zd + dome_h * 0.80, drum_r * 0.54),
        (zd + dome_h * 0.92, drum_r * 0.40),
        (zd + dome_h,        drum_r * 0.34),
    ]
    _lathe(m, cx, cy, profile, segs, mat_gold, phase=phase, smooth=True)

    # Gilded octagonal lantern + small upper pear cupola + cross
    zl = zd + dome_h
    lr = drum_r * 0.33
    lh = dome_h * 0.38
    _oct_prism(m, cx, cy, lr * 1.15, lr * 1.15, zl - 0.1, zl + 0.25, mat_gold_rib, 8, phase)
    _oct_prism(m, cx, cy, lr, lr, zl + 0.25, zl + lh - 0.25, mat_void, 8, phase)
    for i in range(8):
        a = phase + math.tau * i / 8.0
        _oct_prism(m, cx + lr * math.cos(a), cy + lr * math.sin(a),
                   0.13, 0.13, zl + 0.2, zl + lh - 0.2, mat_gold, 6)
    _oct_prism(m, cx, cy, lr * 1.25, lr * 1.30, zl + lh - 0.25, zl + lh + 0.15, mat_gold_rib, 8, phase)

    zc = zl + lh + 0.10
    ch = dome_h * 0.34
    cup_prof = [
        (zc,              lr * 1.05),
        (zc + ch * 0.25,  lr * 1.18),
        (zc + ch * 0.55,  lr * 0.88),
        (zc + ch * 0.82,  lr * 0.36),
        (zc + ch,         0.14),
    ]
    _lathe(m, cx, cy, cup_prof, 14 if lod == 0 else 8, mat_gold, phase=phase, smooth=True)
    # Finial orb + Orthodox cross
    zx = zc + ch
    m.beam((cx, cy, zx - 0.1), (cx, cy, zx + 2.3), 0.11, mat_gold, sides=4)
    m.beam((cx - 0.62, cy, zx + 1.55), (cx + 0.62, cy, zx + 1.55), 0.10, mat_gold, sides=4)
    m.beam((cx - 0.34, cy, zx + 1.95), (cx + 0.34, cy, zx + 1.95), 0.08, mat_gold, sides=4)


def _rubble_mound(m, cx, cy, rx, ry, z0, h, mat, segs=8, seed=0.0):
    """Irregular faceted masonry rubble mound."""
    ring0 = []
    ring1 = []
    for i in range(segs):
        a = math.tau * i / segs + seed
        wob = 0.84 + 0.28 * abs(math.sin(a * 2.3 + seed * 3.1))
        ring0.append((cx + rx * wob * math.cos(a), cy + ry * wob * math.sin(a), z0))
        ring1.append((cx + rx * 0.42 * wob * math.cos(a + 0.25),
                      cy + ry * 0.42 * wob * math.sin(a + 0.25), z0 + h * (0.72 + 0.28 * math.cos(i * 1.7 + seed))))
    apex = (cx + rx * 0.08 * math.cos(seed), cy + ry * 0.08 * math.sin(seed), z0 + h)
    start = len(m.verts)
    m.verts.extend(ring0)
    m.verts.extend(ring1)
    m.verts.append(apex)
    ai = 2 * segs
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((i, j, segs + j, segs + i))
        faces.append((segs + i, segs + j, ai))
    m.add_faces(start, faces, mat)


def _jagged_wall(m, x0, y0, x1, y1, thickness, z_base, heights, mat):
    """Segmented broken masonry wall following segment (x0,y0)->(x1,y1) with varying top heights."""
    dx, dy = x1 - x0, y1 - y0
    length = max(1e-6, math.hypot(dx, dy))
    nx, ny = -dy / length * (thickness * 0.5), dx / length * (thickness * 0.5)
    n = len(heights) - 1
    for i in range(n):
        t0, t1 = i / n, (i + 1) / n
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        h0, h1 = heights[i], heights[i + 1]
        lo = [
            (ax - nx, ay - ny, z_base), (bx - nx, by - ny, z_base),
            (bx + nx, by + ny, z_base), (ax + nx, ay + ny, z_base),
        ]
        hi = [
            (ax - nx, ay - ny, h0), (bx - nx, by - ny, h1),
            (bx + nx, by + ny, h1), (ax + nx, ay + ny, h0),
        ]
        m.prism(lo, hi, mat)


def build(m, lod):
    # Mid-1944 ruined cathedral palette:
    # Surviving SE chapel in weathered off-white stucco + dark green metal roof + gold dome;
    # Blown-up nave & piers in dark weathered red-brown brick (never pink!), grey torn
    # lime-plaster/mortar rubble, charred dark shadow pockets, and earth footings.
    white = material("Lavra weathered white stucco", (0.60, 0.58, 0.53), 0.85)
    trim = material("Lavra Baroque cornice trim", (0.67, 0.65, 0.60), 0.80)
    plaster_grey = material("Torn interior lime plaster", (0.44, 0.42, 0.38), 0.92)
    brick = material("Ruined ancient brick", (0.17, 0.068, 0.038), 0.95)
    brick_dark = material("Blast-charred brick", (0.11, 0.045, 0.028), 0.96)
    rubble_pale = material("Crushed mortar and brick rubble", (0.35, 0.30, 0.25), 0.96)
    rubble_earth = material("Ruin ground and footings", (0.25, 0.22, 0.18), 0.97)
    roof_green = material("Chapel green iron roof", (0.11, 0.24, 0.14), 0.64, 0.18)
    gold = material("Surviving chapel gilded dome", (0.85, 0.66, 0.20), 0.32, 0.72)
    gold_rib = material("Chapel gilded trim", (0.75, 0.56, 0.16), 0.38, 0.68)
    void = material("Window and vault shadow", (0.045, 0.042, 0.040), 0.96, double_sided=True)

    # ------------------------------------------------------------------
    # 1. RUINED FOOTPRINT SLAB & SUNK FOOTINGS (exact OSM outer ring)
    # ------------------------------------------------------------------
    # Footings extend below grade (-3.8 m) to hide the 2.1 m terrain slope;
    # ground level rises only +0.4 m as dark earth/rubble floor (no bright slab!).
    _poly_prism(m, OUTER_RING, BASE, 0.45, rubble_earth)

    # ------------------------------------------------------------------
    # 2. SURVIVING SE CHAPEL OF ST JOHN THE THEOLOGIAN (+X, +Y corner)
    #    Matches lavra_ruin/ref_00.jpg and ref_01.jpg
    # ------------------------------------------------------------------
    # Main chapel block: x = +9.2..+24.0, y = +4.2..+19.2, eaves at z = 15.2 m
    _box(m, 9.2, 24.0, 4.2, 19.2, BASE, 15.2, white)
    _box(m, 8.9, 24.3, 3.9, 19.5, 14.6, 15.4, trim)
    _box(m, 9.0, 24.2, 4.0, 19.4, 7.6, 8.15, trim)

    # Surviving two SE Baroque apses projecting to +Y (matching OSM vertices x=9..24, y=19..23)
    apse1_pts = [(15.8, 18.8), (17.4, 21.5), (19.8, 23.0), (22.5, 21.9), (24.0, 18.8)]
    apse2_pts = [(8.8, 18.8), (10.2, 21.6), (12.4, 22.9), (14.4, 21.8), (15.8, 18.8)]
    for apts in (apse1_pts, apse2_pts):
        _poly_prism(m, apts, BASE, 14.4, white)
        # Green sloped apse roof cap
        cx_a = sum(p[0] for p in apts) / len(apts)
        cy_a = min(p[1] for p in apts)
        ring_a = [(x, y, 14.4) for x, y in apts]
        apex_a = (cx_a, cy_a, 16.5)
        st = len(m.verts)
        m.verts.extend(ring_a)
        m.verts.append(apex_a)
        ai = len(ring_a)
        m.add_faces(st, [(i, (i + 1) % ai, ai) for i in range(ai)], roof_green)

    # Chapel pitched green sheet-metal hipped roof (z = 15.4..18.4 m)
    _poly_prism(m, [(9.0, 4.0), (24.2, 4.0), (24.2, 19.4), (9.0, 19.4)], 15.35, 15.6, roof_green)
    lo_r = [(9.0, 4.0, 15.5), (24.2, 4.0, 15.5), (24.2, 19.4, 15.5), (9.0, 19.4, 15.5)]
    hi_r = [(12.2, 7.2, 18.4), (21.0, 7.2, 18.4), (21.0, 16.2, 18.4), (12.2, 16.2, 18.4)]
    m.prism(lo_r, hi_r, roof_green)

    # Baroque pilasters and arched tall dark windows on surviving chapel SE & E faces
    if lod < 2:
        # South-east (+X = 24.0) wall
        for wy in (7.0, 11.2, 15.4):
            _box(m, 23.95, 24.16, wy - 0.85, wy + 0.85, 2.2, 6.4, void)
            _box(m, 23.95, 24.16, wy - 0.85, wy + 0.85, 9.2, 13.4, void)
        for py in (5.0, 9.1, 13.3, 17.5):
            _box(m, 23.85, 24.30, py - 0.32, py + 0.32, 0.5, 14.8, trim)
        # Apse windows on +Y
        for wx, wy in ((19.8, 22.8), (12.4, 22.7)):
            _box(m, wx - 0.70, wx + 0.70, wy - 0.1, wy + 0.25, 2.5, 6.2, void)
            _box(m, wx - 0.70, wx + 0.70, wy - 0.1, wy + 0.25, 9.2, 12.8, void)
        # Exposed torn interior west wall face of chapel (y = 4.2, facing the blown-up nave!)
        _box(m, 9.6, 23.5, 3.9, 4.35, 0.5, 14.8, plaster_grey)
        _box(m, 14.0, 19.5, 3.8, 4.35, 1.0, 11.8, void)  # torn open arch into the chapel interior!

    # Surviving gilded Ukrainian Baroque pear dome over the SE chapel (apex ~38.6 m!)
    _pear_dome(m, 16.6, 12.6, 18.0, 6.2, 4.1, 6.8,
               white, void, trim, gold, gold_rib, lod)

    # ------------------------------------------------------------------
    # 3. JAGGED STANDING EASTERN CROSSING PIER & TORN APSE WALL SHARD
    #    (Prominent tall ruined masonry wall directly NW of the surviving chapel,
    #     seen in lavra_ruin/ref_00.jpg!)
    # ------------------------------------------------------------------
    # Tall jagged pier rising to ~21.5 m at x = +3.0..+9.5, y = +6.0..+18.5
    _jagged_wall(m, 8.8, 5.5, 8.8, 19.0, 2.6, BASE, [11.5, 16.5, 20.8, 18.2, 13.5], plaster_grey)
    # Torn brick cross-pier & stepped brick gable spine projecting toward -X (center of cathedral)
    _jagged_wall(m, 8.5, 16.8, 1.5, 18.5, 2.4, BASE, [19.5, 21.4, 16.2, 11.8, 6.5], brick)
    _jagged_wall(m, 8.2, 11.0, 3.0, 11.2, 2.2, BASE, [16.8, 14.5, 9.5], brick)
    # Exposed dark brick buttress cheek on the torn corner
    _box(m, 4.8, 7.6, 15.4, 18.4, BASE, 15.8, brick)
    _box(m, 5.2, 7.2, 13.8, 16.0, BASE, 12.2, plaster_grey)

    # Torn remaining wall along the south-east side running SW from the chapel (x = 22.8, y = -12..+4.2)
    _jagged_wall(m, 23.0, 4.2, 23.0, -14.0, 1.9, BASE, [13.5, 10.2, 7.8, 6.5, 4.8, 3.2], brick)
    # Small green-roofed protective wooden shed/lean-to visible against the lower ruin wall in ref_00
    _box(m, 14.0, 22.4, -1.5, 3.8, 0.4, 3.6, brick)
    lo_s = [(13.8, -1.7, 3.6), (22.6, -1.7, 3.6), (22.6, 4.0, 3.6), (13.8, 4.0, 3.6)]
    hi_s = [(14.5, 3.8, 5.4), (22.0, 3.8, 5.4), (22.0, 4.0, 5.4), (14.5, 4.0, 5.4)]
    m.prism(lo_s, hi_s, roof_green)

    # ------------------------------------------------------------------
    # 4. BLOWN-UP CATHEDRAL PERIMETER STUBS & RUBBLE FIELD
    #    Covers the full 48 x 50 m blown-up footprint so the site reads unmistakably
    #    as a demolished cathedral from the air and matches OSM plan IoU >= 0.85.
    # ------------------------------------------------------------------
    # Low jagged broken perimeter brick wall stubs along north, west, and east apse bases
    # (broken into discrete breached sections so it reads as blasted masonry, not an enclosure wall)
    _jagged_wall(m, -23.1, -24.5, -23.1, -6.5, 1.8, BASE, [3.6, 5.0, 2.2, 1.4], brick)
    _jagged_wall(m, -23.1,   3.5, -23.1, 18.5, 1.8, BASE, [2.0, 5.2, 3.8, 2.6, 4.4], brick)
    _jagged_wall(m, -23.5, -24.3, -11.0, -24.3, 1.8, BASE, [3.6, 4.8, 1.8], brick)
    _jagged_wall(m,  11.0, -24.3,  23.5, -24.3, 1.8, BASE, [1.8, 3.9, 3.2], brick)
    _jagged_wall(m,  23.1, -24.5,  23.1, -13.5, 1.8, BASE, [3.4, 2.4, 3.2], brick)

    # Broken curved foundation stubs of the three demolished central/north eastern apses
    for ax, ay, r_ap, h_ap in [(-19.2, 19.2, 3.4, 3.8), (-11.4, 19.2, 3.4, 4.5), (-0.4, 19.5, 5.5, 6.2)]:
        n_s = 7 if lod < 2 else 5
        pts_a = [(ax + r_ap * math.cos(math.pi * i / n_s),
                  ay + r_ap * math.sin(math.pi * i / n_s)) for i in range(n_s + 1)]
        for k in range(n_s):
            ha = h_ap * (0.65 + 0.35 * ((k % 3) / 2.0))
            hb = h_ap * (0.65 + 0.35 * (((k + 1) % 3) / 2.0))
            _jagged_wall(m, pts_a[k][0], pts_a[k][1], pts_a[k + 1][0], pts_a[k + 1][1],
                         1.6, BASE, [ha, hb], brick)

    # Broken interior nave crossing piers (stumps sticking out of the rubble)
    for px, py, ph in [(-10.5, 3.5, 5.8), (-10.5, -9.5, 4.4), (1.5, -9.5, 5.2), (-16.5, -16.0, 3.8)]:
        _box(m, px - 1.6, px + 1.6, py - 1.6, py + 1.6, 0.3, ph, brick_dark)
        if lod < 2:
            _box(m, px - 1.2, px + 1.4, py - 1.1, py + 1.3, ph - 0.5, ph + 1.2, plaster_grey)

    # Massive blast rubble mounds filling the collapsed nave & west bays
    mounds = [
        (-11.0,  9.5, 11.5, 9.0, 5.4, rubble_pale, 0.3),
        ( -1.5,  3.0, 10.5, 9.5, 6.2, brick,       1.1),
        (-13.5, -5.0, 10.0, 9.5, 4.8, brick_dark,  2.0),
        (  0.5, -11.5, 11.0, 9.5, 5.0, rubble_pale, 0.7),
        ( 12.5, -12.0,  9.5, 9.5, 4.4, brick,       1.7),
        (-14.0, -17.5,  8.5, 6.5, 3.6, rubble_pale, 2.6),
        ( 13.0, -19.5,  8.5, 5.5, 3.2, brick_dark,  0.9),
        ( -4.0,  15.0,  8.0, 6.5, 4.9, brick,       1.4),
    ]
    m_segs = 8 if lod == 0 else (6 if lod == 1 else 5)
    for cx, cy, rx, ry, mh, mat_m, sd in mounds:
        _rubble_mound(m, cx, cy, rx, ry, 0.35, mh, mat_m, segs=m_segs, seed=sd)

    # Scattered fallen masonry blocks across the rubble (LOD0/1)
    if lod < 2:
        blocks = [
            (-18.0, 12.0, 3.2, 2.2, 2.4, plaster_grey),
            (-6.5, -2.0,  3.8, 2.5, 3.0, brick),
            ( 4.5, -4.5,  3.0, 3.0, 2.8, plaster_grey),
            (-8.5, -18.5, 3.5, 2.0, 2.2, brick_dark),
            ( 7.5, -17.0, 3.2, 2.4, 2.5, brick),
            (-17.5, -9.5, 2.8, 2.4, 2.6, plaster_grey),
        ]
        for bx, by, bw, bl, bh, bmat in blocks:
            _box(m, bx - bw * 0.5, bx + bw * 0.5, by - bl * 0.5, by + bl * 0.5, 0.4, 0.4 + bh, bmat)


if __name__ == "__main__":
    export("kyiv-lavra-dormition-ruin", SIZE, build, grade=(16.0, 12.0))
