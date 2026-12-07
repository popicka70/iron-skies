"""Saint Sophia Cathedral, Kyiv — mid-1944 state (spec 0010, ukraine-west-1944).

11th-century Rus cathedral (founded 1011/1037) encased in its iconic 1685-1707
Ukrainian Baroque exterior: whitewashed walls with flying buttresses, five
eastern apses, stepped emerald-green sheet-metal roofs, and 13 green-and-gold
Baroque pear domes (the central dome fully gilded, 12 surrounding domes dark
emerald-green with gilded lanterns, cupolas and crosses). Survived WWII intact.

OSM anchor: way/27830282 in pinned ukraine-261204.osm.pbf (area 2,688.17 m2,
envelope 47.236 x 68.312 m, heading 28.8811 deg: +X east toward the five apses,
-X west entrance facade, +Y north, -Y south; GLO-90 ground 193.77 m MSL,
relief 2.01 m). Dome positions cross-checked against OSM building:part records
(way/433842667..433842714).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_kyiv_st_sophia_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (47.236, 68.312)
BASE = -3.2


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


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


def _hip_roof(m, x0, x1, y0, y1, z0, z1, inset_x, inset_y, mat):
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    hi = [(x0 + inset_x, y0 + inset_y, z1), (x1 - inset_x, y0 + inset_y, z1),
          (x1 - inset_x, y1 - inset_y, z1), (x0 + inset_x, y1 - inset_y, z1)]
    m.prism(lo, hi, mat)


def _semicircular_apse(m, cx, cy, r, z_bot, z_eave, z_peak, mat_wall, mat_trim, mat_roof, mat_void, lod):
    segs = 10 if lod == 0 else (7 if lod == 1 else 5)
    pts = [(cx - 0.5, cy - r)]
    for i in range(segs + 1):
        a = -math.pi * 0.5 + math.pi * (i / segs)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    pts.append((cx - 0.5, cy + r))
    m.prism([(x, y, z_bot) for x, y in pts], [(x, y, z_eave) for x, y in pts], mat_wall)
    # Cornice
    cpts = [(cx - 0.5, cy - (r + 0.28))]
    for i in range(segs + 1):
        a = -math.pi * 0.5 + math.pi * (i / segs)
        cpts.append((cx + (r + 0.28) * math.cos(a), cy + (r + 0.28) * math.sin(a)))
    cpts.append((cx - 0.5, cy + (r + 0.28)))
    m.prism([(x, y, z_eave - 0.45) for x, y in cpts], [(x, y, z_eave + 0.15) for x, y in cpts], mat_trim)
    # Half-conical green metal roof
    ring = [(cx + (r + 0.25) * math.cos(-math.pi * 0.5 + math.pi * (i / segs)),
             cy + (r + 0.25) * math.sin(-math.pi * 0.5 + math.pi * (i / segs)),
             z_eave + 0.15) for i in range(segs + 1)]
    apex = (cx - 0.3, cy, z_peak)
    st = len(m.verts)
    m.verts.extend(ring)
    m.verts.append(apex)
    ai = segs + 1
    m.add_faces(st, [(i, i + 1, ai) for i in range(segs)] + [(segs, 0, ai)], mat_roof)
    # Apse windows
    if lod < 2:
        for ang in (-0.42, 0.0, 0.42):
            wx, wy = cx + (r + 0.05) * math.cos(ang), cy + (r + 0.05) * math.sin(ang)
            nx, ny = math.cos(ang), math.sin(ang)
            tx, ty = -ny, nx
            hw = 0.48
            wpts = [
                (wx - tx * hw, wy - ty * hw), (wx + tx * hw, wy + ty * hw),
                (wx + tx * hw + nx * 0.15, wy + ty * hw + ny * 0.15),
                (wx - tx * hw + nx * 0.15, wy - ty * hw + ny * 0.15),
            ]
            m.prism([(x, y, 2.2) for x, y in wpts], [(x, y, 5.4) for x, y in wpts], mat_void)


def _baroque_dome(m, cx, cy, z_base, drum_h, drum_r, dome_h, mat_drum, mat_trim, mat_void,
                  mat_dome, mat_gold, mat_gold_rib, lod, *, cross_h=2.4):
    """Smooth Ukrainian Baroque drum + pear dome + gilded lantern + small gilded cupola + cross."""
    segs = 20 if lod == 0 else (14 if lod == 1 else 8)
    n_drum = 12 if drum_r > 4.0 else 8
    phase = math.pi / n_drum
    # White cylindrical/polygonal drum
    _oct_prism(m, cx, cy, drum_r + 0.25, drum_r + 0.25, z_base, z_base + 0.55, mat_trim, n_drum, phase)
    _oct_prism(m, cx, cy, drum_r, drum_r, z_base + 0.55, z_base + drum_h - 0.45, mat_drum, n_drum, phase)
    _oct_prism(m, cx, cy, drum_r + 0.35, drum_r + 0.42, z_base + drum_h - 0.45, z_base + drum_h, mat_trim, n_drum, phase)

    # Drum arched windows
    if lod < 2:
        ap = drum_r * math.cos(math.pi / n_drum)
        n_win = n_drum if lod == 0 else n_drum // 2
        for i in range(n_win):
            a = math.tau * i / n_win
            nx, ny = math.cos(a), math.sin(a)
            tx, ty = -ny, nx
            wx, wy = cx + nx * (ap + 0.04), cy + ny * (ap + 0.04)
            hw = drum_r * (0.14 if n_drum == 12 else 0.20)
            wpts = [
                (wx - tx * hw, wy - ty * hw), (wx + tx * hw, wy + ty * hw),
                (wx + tx * hw + nx * 0.14, wy + ty * hw + ny * 0.14),
                (wx - tx * hw + nx * 0.14, wy - ty * hw + ny * 0.14),
            ]
            m.prism([(x, y, z_base + 1.0) for x, y in wpts],
                    [(x, y, z_base + drum_h - 1.1) for x, y in wpts], mat_void)

    # Smooth Baroque pear-shaped main dome (never folds or facets visibly!)
    zd = z_base + drum_h
    prof = [
        (zd,                 drum_r * 1.02),
        (zd + dome_h * 0.15, drum_r * 1.15),
        (zd + dome_h * 0.32, drum_r * 1.16),
        (zd + dome_h * 0.52, drum_r * 0.98),
        (zd + dome_h * 0.72, drum_r * 0.68),
        (zd + dome_h * 0.88, drum_r * 0.44),
        (zd + dome_h,        drum_r * 0.34),
    ]
    _lathe(m, cx, cy, prof, segs, mat_dome, phase=phase, smooth=True)

    # Gilded lantern + small gilded pear cupola + Orthodox cross (on ALL 13 domes!)
    zl = zd + dome_h
    lr = max(0.75, drum_r * 0.34)
    lh = max(1.35, dome_h * 0.38)
    _oct_prism(m, cx, cy, lr * 1.16, lr * 1.16, zl - 0.1, zl + 0.22, mat_gold_rib, 8, math.pi / 8)
    _oct_prism(m, cx, cy, lr, lr, zl + 0.22, zl + lh - 0.22, mat_void, 8, math.pi / 8)
    if lod < 2:
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8.0
            _oct_prism(m, cx + lr * math.cos(a), cy + lr * math.sin(a),
                       0.10, 0.10, zl + 0.18, zl + lh - 0.18, mat_gold, 5)
    else:
        _oct_prism(m, cx, cy, lr * 1.04, lr * 1.04, zl + 0.22, zl + lh - 0.22, mat_gold, 8, math.pi / 8)
    _oct_prism(m, cx, cy, lr * 1.24, lr * 1.30, zl + lh - 0.22, zl + lh + 0.14, mat_gold_rib, 8, math.pi / 8)

    zc = zl + lh + 0.10
    ch = max(1.15, dome_h * 0.34)
    cup = [
        (zc,              lr * 1.04),
        (zc + ch * 0.28,  lr * 1.18),
        (zc + ch * 0.60,  lr * 0.82),
        (zc + ch * 0.86,  lr * 0.34),
        (zc + ch,         0.12),
    ]
    _lathe(m, cx, cy, cup, 12 if lod == 0 else 8, mat_gold, smooth=True)
    zx = zc + ch
    m.beam((cx, cy, zx - 0.1), (cx, cy, zx + cross_h), 0.11, mat_gold, sides=4)
    m.beam((cx - cross_h * 0.26, cy, zx + cross_h * 0.68),
           (cx + cross_h * 0.26, cy, zx + cross_h * 0.68), 0.09, mat_gold, sides=4)
    m.beam((cx - cross_h * 0.14, cy, zx + cross_h * 0.84),
           (cx + cross_h * 0.14, cy, zx + cross_h * 0.84), 0.07, mat_gold, sides=4)


def _baroque_pediment_x(m, x_face, y_mid, half_w, z_base, z_peak, mat_wall, mat_roof, sgn=-1.0):
    """Curved Ukrainian Baroque fronton facing +/-X."""
    xs = (x_face - 0.3, x_face + 0.3)
    pts = [
        (-half_w, z_base), (-half_w * 0.72, z_base + (z_peak - z_base) * 0.42),
        (-half_w * 0.35, z_base + (z_peak - z_base) * 0.82), (0.0, z_peak),
        (half_w * 0.35, z_base + (z_peak - z_base) * 0.82),
        (half_w * 0.72, z_base + (z_peak - z_base) * 0.42), (half_w, z_base),
    ]
    for (ya, za), (yb, zb) in zip(pts, pts[1:]):
        lo = [(xs[0], y_mid + ya, z_base), (xs[1], y_mid + ya, z_base),
              (xs[1], y_mid + yb, z_base), (xs[0], y_mid + yb, z_base)]
        hi = [(xs[0], y_mid + ya, za), (xs[1], y_mid + ya, za),
              (xs[1], y_mid + yb, zb), (xs[0], y_mid + yb, zb)]
        m.prism(lo, hi, mat_wall)
        m.beam((x_face + sgn * 0.15, y_mid + ya, za + 0.14),
               (x_face + sgn * 0.15, y_mid + yb, zb + 0.14), 0.24, mat_roof, depth=0.35, sides=4)


def _baroque_pediment_y(m, y_face, x_mid, half_w, z_base, z_peak, mat_wall, mat_roof, sgn=1.0):
    """Curved Ukrainian Baroque fronton facing +/-Y."""
    ys = (y_face - 0.3, y_face + 0.3)
    pts = [
        (-half_w, z_base), (-half_w * 0.72, z_base + (z_peak - z_base) * 0.42),
        (-half_w * 0.35, z_base + (z_peak - z_base) * 0.82), (0.0, z_peak),
        (half_w * 0.35, z_base + (z_peak - z_base) * 0.82),
        (half_w * 0.72, z_base + (z_peak - z_base) * 0.42), (half_w, z_base),
    ]
    for (xa, za), (xb, zb) in zip(pts, pts[1:]):
        lo = [(x_mid + xa, ys[0], z_base), (x_mid + xb, ys[0], z_base),
              (x_mid + xb, ys[1], z_base), (x_mid + xa, ys[1], z_base)]
        hi = [(x_mid + xa, ys[0], za), (x_mid + xb, ys[0], zb),
              (x_mid + xb, ys[1], zb), (x_mid + xa, ys[1], za)]
        m.prism(lo, hi, mat_wall)
        m.beam((x_mid + xa, y_face + sgn * 0.15, za + 0.14),
               (x_mid + xb, y_face + sgn * 0.15, zb + 0.14), 0.24, mat_roof, depth=0.35, sides=4)


def build(m, lod):
    # Off-white Ukrainian Baroque stucco (avoids noon glare), emerald-green iron
    # roofs & 12 outer pear domes, gleaming gold central dome + gilded lanterns/cupolas.
    plinth = material("St Sophia stone plinth", (0.28, 0.27, 0.24), 0.94)
    white = material("St Sophia whitewashed stucco", (0.63, 0.61, 0.56), 0.84)
    trim = material("St Sophia cornice stucco", (0.68, 0.66, 0.61), 0.80)
    green_roof = material("St Sophia green iron roof", (0.10, 0.24, 0.13), 0.62, 0.18)
    green_dome = material("St Sophia emerald Baroque dome", (0.09, 0.25, 0.13), 0.48, 0.22)
    gold = material("St Sophia gilded dome", (0.86, 0.67, 0.20), 0.30, 0.72)
    gold_rib = material("St Sophia gilded trim", (0.76, 0.57, 0.16), 0.36, 0.68)
    void = material("Cathedral window void", (0.045, 0.042, 0.040), 0.96, double_sided=True)

    # ------------------------------------------------------------------
    # 1. OUTER LOWER GALLERY (matches OSM way/27830282: x=-20.6..+19.2, y=-31.1..+31.6)
    # ------------------------------------------------------------------
    _box(m, -20.6, 19.2, -31.1, 31.6, BASE, 1.1, plinth)
    _box(m, -20.5, 19.1, -31.0, 31.5, 1.1, 7.6, white)
    _box(m, -20.8, 19.4, -31.3, 31.8, 7.2, 7.8, trim)
    _hip_roof(m, -20.8, 19.4, -31.3, 31.8, 7.8, 10.6, 4.2, 5.2, green_roof)

    # Five semicircular eastern apses along +X (matching OSM ring protrusions at x=+19..+23.6)
    apses = [
        (19.0,  19.6, 3.0,  7.5,  9.2),
        (18.8,  11.8, 3.6,  9.4, 11.4),
        (19.0,   1.6, 4.7, 10.8, 13.0),  # central main sanctuary apse
        (18.8,  -9.2, 3.6,  9.4, 11.4),
        (19.2, -18.0, 3.2,  7.5,  9.2),
    ]
    for ax, ay, ar, ae, ap in apses:
        _semicircular_apse(m, ax, ay, ar, BASE, ae, ap, white, trim, green_roof, void, lod)

    # Characteristic external Baroque buttresses around W, N, S perimeter (matching OSM ring stubs!)
    buttresses = [
        # West (-X) buttresses
        (-23.5,  29.5, 3.0, 2.8, 6.2), (-23.4,  22.3, 3.0, 3.0, 6.2),
        (-22.1,  -4.2, 2.2, 3.2, 5.4), (-23.4, -12.2, 3.2, 2.6, 6.2),
        (-23.3, -19.5, 3.2, 2.6, 6.2),
        # North (+Y) buttresses
        (-20.4, 32.8, 2.8, 2.6, 6.2), (-7.0, 32.9, 2.5, 2.4, 6.2),
        (  2.1, 33.1, 2.5, 2.4, 6.2), (11.9, 33.4, 2.6, 2.6, 6.2),
        ( 17.1, 33.9, 2.6, 2.6, 6.2), (20.2, 29.8, 3.4, 4.4, 6.2),
        # South (-Y) buttresses
        (-7.0, -33.5, 2.8, 3.2, 6.2), (7.1, -33.0, 2.8, 3.2, 6.2),
        (20.4, -30.5, 5.6, 4.8, 6.2),
    ]
    for bx, by, bw, bl, bh in buttresses:
        _box(m, bx - bw * 0.5, bx + bw * 0.5, by - bl * 0.5, by + bl * 0.5, BASE, bh, white)
        _box(m, bx - bw * 0.52, bx + bw * 0.52, by - bl * 0.52, by + bl * 0.52, bh, bh + 0.45, green_roof)

    # ------------------------------------------------------------------
    # 2. SECOND-TIER UPPER GALLERY & CROSS-IN-SQUARE CORE (z = 7.6..15.2 m)
    # ------------------------------------------------------------------
    # North & South second-tier wings (OSM way/433842667, 433842668)
    _box(m, -16.8, 16.4, -27.5, 27.8, 7.6, 11.2, white)
    _box(m, -17.1, 16.7, -27.8, 28.1, 10.8, 11.4, trim)
    _hip_roof(m, -17.1, 16.7, -27.8, 28.1, 11.4, 14.2, 4.0, 5.0, green_roof)

    # Central elevated 11th-century Byzantine core under Baroque roofs
    _box(m, -10.0, 15.2, -13.5, 14.8, 11.0, 15.0, white)
    _box(m, -10.3, 15.5, -13.8, 15.1, 14.6, 15.2, trim)
    _hip_roof(m, -10.3, 15.5, -13.8, 15.1, 15.2, 17.8, 3.2, 3.5, green_roof)

    # Ornate Ukrainian Baroque scrolled pediments on West, North & South facades
    _baroque_pediment_x(m, -20.5,  0.5, 9.5, 7.6, 13.8, white, green_roof, sgn=-1.0)
    _baroque_pediment_y(m,  31.5,  1.0, 9.0, 7.6, 13.6, white, green_roof, sgn=1.0)
    _baroque_pediment_y(m, -31.0,  1.0, 9.0, 7.6, 13.6, white, green_roof, sgn=-1.0)
    _baroque_pediment_x(m, -16.8,  0.5, 7.0, 11.2, 15.4, white, green_roof, sgn=-1.0)

    # Facade windows & pilasters on ground and upper galleries
    if lod < 2:
        # West (-X = -20.5) entrance portal + windows
        _box(m, -20.7, -20.4, -2.1, 3.1, 1.1, 5.8, void)
        for wy in (-24.5, -15.5, -8.0, 9.0, 16.5, 25.5):
            _box(m, -20.65, -20.45, wy - 0.85, wy + 0.85, 2.2, 5.6, void)
        # North (+Y = 31.5) & South (-Y = -31.0) ground-gallery windows
        for yf, sgn in ((31.5, 1.0), (-31.0, -1.0)):
            for wx in (-14.5, -10.5, -2.5, 4.5, 13.5):
                _box(m, wx - 0.85, wx + 0.85, yf - 0.1, yf + sgn * 0.16, 2.2, 5.6, void)
        # Second-tier gallery windows on inner walls (y = +/-27.5)
        for yf, sgn in ((27.8, 1.0), (-27.5, -1.0)):
            for wx in (-12.0, -6.0, 0.0, 6.0, 12.0):
                _box(m, wx - 0.72, wx + 0.72, yf - 0.1, yf + sgn * 0.16, 8.2, 10.3, void)

    # ------------------------------------------------------------------
    # 3. THE ICONIC 13 UKRAINIAN BAROQUE GREEN-AND-GOLD DOMES
    #    Positions from pinned OSM building:parts (way/433842672..433842714)
    # ------------------------------------------------------------------
    # (1) Central Main Gilded Dome (apex ~32.2 m with cross)
    _baroque_dome(m, 4.5, 1.3, 15.5, 4.8, 5.5, 6.2,
                  white, trim, void, gold, gold, gold_rib, lod, cross_h=3.0)

    # (2-5) Inner Ring of 4 Emerald-Green & Gold Domes (apex ~27.8 m)
    for dx, dy in [(11.4, 9.3), (-4.3, 7.9), (11.6, -7.5), (-3.3, -7.3)]:
        _baroque_dome(m, dx, dy, 15.6, 4.0, 3.0, 4.2,
                      white, trim, void, green_dome, gold, gold_rib, lod, cross_h=2.2)

    # (6-11) Outer Ring of 6 Tall Baroque Emerald-Green & Gold Domes (apex ~26.5 m)
    for dx, dy in [(-13.7, 17.3), (-0.2, 23.4), (11.6, 16.6),
                   (-12.8, -17.7), (0.6, -23.0), (10.8, -16.5)]:
        _baroque_dome(m, dx, dy, 11.4, 4.2, 3.5, 4.8,
                      white, trim, void, green_dome, gold, gold_rib, lod, cross_h=2.4)

    # (12-13) Western Flanking Emerald-Green & Gold Domes (completing the 13 domes, apex ~22.8 m)
    for dx, dy in [(-14.2, 7.6), (-14.2, -7.2)]:
        _baroque_dome(m, dx, dy, 10.6, 3.2, 2.7, 3.8,
                      white, trim, void, green_dome, gold, gold_rib, lod, cross_h=2.0)


if __name__ == "__main__":
    export("kyiv-st-sophia-cathedral", SIZE, build, grade=(-20.0, 0.5))
