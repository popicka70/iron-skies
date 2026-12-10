"""Holy Gate and Trinity Gate Church, Kyiv Pechersk Lavra — mid-1944 state (spec 0010, ukraine-west-1944).

Built 1106-1108 over the main western gate of the Kyiv Pechersk Lavra, adorned in
Ukrainian Baroque in the 1720s-1730s (scrolled gables, gilded pear-shaped dome,
pale sky-blue/white stucco and painted fresco panels). Survived WWII intact.

Round 35 (Wave 35A, model-only, no bundle rebuild): the intact 1944 Holy Gate
and Trinity Gate Church are deepened. The gatehouse keeps its vaulted Holy Gate
portal, now a semicircular stone archivolt with quoined jambs, a gilded icon
panel and iron-bound doors, and both flanking monastery-wall wings carry
recessed embrasures under hipped terracotta-tiled parapets. The cream-and-
whitewash Baroque upper church gains coupled Corinthian pilasters with bases,
fluted shafts and volute capitals, sculpted arched window surrounds with
keystones and hood moulds, framed fresco panels, crisp entablatures and
double-curved Mazepa/Cossack scrolled gables with gilded volutes and finials.
The tall octagonal drum is blind-arcaded with lancets and corbel bands, and the
richly ribbed gilded bulbous Ukrainian Baroque pear dome carries a moulded
neck, an arcaded lantern and the Orthodox cross to 30.5 m. A deep stepped
-8 m limestone foundation skirt seats the whole gate on the monastery wall.

OSM anchor: way/81247718 in pinned ukraine-261204.osm.pbf (area 245.97 m2,
envelope 17.775 x 16.032 m, heading 124.5012 deg: +X SE along the monastery wall,
+Y NE inward through the Holy Gate toward the Great Lavra Bell Tower; GLO-90
ground 194.03 m MSL, relief 0.58 m).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_kyiv_lavra_trinity_gate.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (17.775, 16.032)
BASE = -8.0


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


def _pilaster(m, x, y, z0, z1, w, white, gold, *, axis="y", side=1.0):
    """Coupled Corinthian pilaster: base, fluted shaft, volute capital."""
    depth = 0.24
    if axis == "y":
        x0, x1 = x - w * 0.5, x + w * 0.5
        y0, y1 = y, y + side * depth
    else:
        x0, x1 = x, x + side * depth
        y0, y1 = y - w * 0.5, y + w * 0.5
    _box(m, x0, x1, y0, y1, z0, z0 + 0.34, white)
    _box(m, x0 - 0.03, x1 + 0.03, y0 - 0.02, y1 + 0.02, z0 + 0.30, z1 - 0.42, white)
    if axis == "y":
        for f in (-0.22, 0.22):
            _box(m, x + f * w - 0.035, x + f * w + 0.035,
                 y + side * 0.01, y + side * (depth + 0.015),
                 z0 + 0.40, z1 - 0.50, gold)
    else:
        for f in (-0.22, 0.22):
            _box(m, x + side * 0.01, x + side * (depth + 0.015),
                 y + f * w - 0.035, y + f * w + 0.035,
                 z0 + 0.40, z1 - 0.50, gold)
    _box(m, x0 - 0.06, x1 + 0.06, y0 - 0.04, y1 + 0.05, z1 - 0.44, z1 - 0.16, white)
    _box(m, x0 - 0.10, x1 + 0.10, y0 - 0.06, y1 + 0.08, z1 - 0.18, z1, white)
    # volutes
    for q in (-1, 1):
        if axis == "y":
            vx = x + q * w * 0.47
            vy = y + side * (depth + 0.05)
        else:
            vx = x + side * (depth + 0.05)
            vy = y + q * w * 0.47
        _box(m, vx - 0.055, vx + 0.055, vy - 0.055, vy + 0.055,
             z1 - 0.40, z1 - 0.16, gold)


def _window(m, x, y, z0, z1, w, white, void, dark_gold, *, axis="y", side=1.0,
            lod=0, hood=True):
    """Sculpted Baroque window: arched dark opening, frame, sill, keystone."""
    r = w * 0.5
    spring = z1 - r
    if axis == "y":
        x0, x1 = x - w * 0.5, x + w * 0.5
        fy = y + side * 0.06
        _box(m, x0, x1, y, fy, spring - 0.10, spring + 0.10, white)
        arch = [(x + r * math.cos(math.pi * k / 6.0), fy,
                 spring + r * math.sin(math.pi * k / 6.0)) for k in range(7)]
        pts = [(x0, fy, z0), (x1, fy, z0)] + list(reversed(arch))
        m.add(pts, [tuple(range(len(pts)))], void)
        _box(m, x0 - 0.10, x1 + 0.10, y, y + side * 0.20, z0 - 0.18, z0, white)
        _box(m, x0 - 0.12, x1 + 0.12, y + side * 0.01, y + side * 0.10,
             z0, z0 + 0.10, white)
        for q in (-1, 1):
            _box(m, x + q * (r + 0.10) - 0.09, x + q * (r + 0.10) + 0.09,
                 y, y + side * 0.16, z0, z1 - r * 0.15, white)
        _box(m, x - 0.13, x + 0.13, y, y + side * 0.16,
             spring + r - 0.28, spring + r + 0.12, white)
        if hood:
            _box(m, x0 - 0.28, x1 + 0.28, y, y + side * 0.13,
                 spring + r, spring + r + 0.22, white)
            for q in (-1, 1):
                _box(m, x + q * (r + 0.26) - 0.10, x + q * (r + 0.26) + 0.10,
                     y, y + side * 0.18, spring + r - 0.30, spring + r + 0.22,
                     white)
    else:
        y0, y1 = y - w * 0.5, y + w * 0.5
        fx = x + side * 0.06
        _box(m, x, fx, y0, y1, spring - 0.10, spring + 0.10, white)
        arch = [(fx, y + r * math.cos(math.pi * k / 6.0),
                 spring + r * math.sin(math.pi * k / 6.0)) for k in range(7)]
        pts = [(fx, y0, z0), (fx, y1, z0)] + list(reversed(arch))
        m.add(pts, [tuple(range(len(pts)))], void)
        _box(m, x, x + side * 0.20, y0 - 0.10, y1 + 0.10, z0 - 0.18, z0, white)
        for q in (-1, 1):
            _box(m, x, x + side * 0.16, y + q * (r + 0.10) - 0.09,
                 y + q * (r + 0.10) + 0.09, z0, z1 - r * 0.15, white)
        _box(m, x, x + side * 0.16, y - 0.13, y + 0.13,
             spring + r - 0.28, spring + r + 0.12, white)


def _baroque_gable_y(m, y_face, half_w, z_base, z_peak, thick, mat_wall,
                     mat_gold, sgn=1.0):
    """Double-curved Ukrainian Baroque scrolled fronton facing +/-Y with
    gilded coping, volute scrolls and finials."""
    pts_2d = [
        (-half_w, z_base),
        (-half_w * 0.94, z_base + (z_peak - z_base) * 0.22),
        (-half_w * 0.86, z_base + (z_peak - z_base) * 0.46),
        (-half_w * 0.68, z_base + (z_peak - z_base) * 0.38),
        (-half_w * 0.54, z_base + (z_peak - z_base) * 0.60),
        (-half_w * 0.28, z_base + (z_peak - z_base) * 0.83),
        (0.0, z_peak),
        (half_w * 0.28, z_base + (z_peak - z_base) * 0.83),
        (half_w * 0.54, z_base + (z_peak - z_base) * 0.60),
        (half_w * 0.68, z_base + (z_peak - z_base) * 0.38),
        (half_w * 0.86, z_base + (z_peak - z_base) * 0.46),
        (half_w * 0.94, z_base + (z_peak - z_base) * 0.22),
        (half_w, z_base),
    ]
    y0 = y_face - thick * 0.5
    y1 = y_face + thick * 0.5
    for i in range(len(pts_2d) - 1):
        xa, za = pts_2d[i]
        xb, zb = pts_2d[i + 1]
        lo = [(xa, y0, z_base), (xb, y0, z_base), (xb, y1, z_base), (xa, y1, z_base)]
        hi = [(xa, y0, za), (xb, y0, zb), (xb, y1, zb), (xa, y1, za)]
        m.prism(lo, hi, mat_wall)
        m.beam((xa, y_face + sgn * 0.12, za + 0.10),
               (xb, y_face + sgn * 0.12, zb + 0.10), 0.20, mat_gold,
               depth=0.30, sides=4)
    # paired volute scrolls on the shoulders and gold finials at the crest
    for q in (-1, 1):
        for k in range(3):
            sx = q * half_w * (0.74 - 0.10 * k)
            sz = z_base + (z_peak - z_base) * (0.46 + 0.06 * k)
            _box(m, sx - 0.10, sx + 0.10, y_face - 0.02, y_face + sgn * 0.16,
                 sz, sz + 0.16, mat_gold)
        m.beam((q * half_w * 0.56, y_face + sgn * 0.12, z_peak - 0.55),
               (q * half_w * 0.56, y_face + sgn * 0.12, z_peak + 0.35),
               0.10, mat_gold, sides=4)
    m.beam((0.0, y_face + sgn * 0.12, z_peak - 0.10),
           (0.0, y_face + sgn * 0.12, z_peak + 0.55), 0.12, mat_gold, sides=4)
    m.block(0.0, y_face, z_peak + 0.52, 0.20, 0.20, 0.20, mat_gold)


def _baroque_gable_x(m, x_face, half_w, z_base, z_peak, thick, mat_wall,
                     mat_gold, sgn=1.0):
    """Ukrainian Baroque fronton facing +/-X (flank gable)."""
    pts_2d = [
        (-half_w, z_base),
        (-half_w * 0.90, z_base + (z_peak - z_base) * 0.34),
        (-half_w * 0.60, z_base + (z_peak - z_base) * 0.56),
        (-half_w * 0.30, z_base + (z_peak - z_base) * 0.82),
        (0.0, z_peak),
        (half_w * 0.30, z_base + (z_peak - z_base) * 0.82),
        (half_w * 0.60, z_base + (z_peak - z_base) * 0.56),
        (half_w * 0.90, z_base + (z_peak - z_base) * 0.34),
        (half_w, z_base),
    ]
    x0 = x_face - thick * 0.5
    x1 = x_face + thick * 0.5
    for i in range(len(pts_2d) - 1):
        ya, za = pts_2d[i]
        yb, zb = pts_2d[i + 1]
        lo = [(x0, ya, z_base), (x1, ya, z_base), (x1, yb, z_base), (x0, yb, z_base)]
        hi = [(x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb)]
        m.prism(lo, hi, mat_wall)
        m.beam((x_face + sgn * 0.12, ya, za + 0.10),
               (x_face + sgn * 0.12, yb, zb + 0.10), 0.20, mat_gold,
               depth=0.30, sides=4)
    m.beam((x_face + sgn * 0.12, 0.0, z_peak - 0.10),
           (x_face + sgn * 0.12, 0.0, z_peak + 0.45), 0.12, mat_gold, sides=4)
    m.block(x_face, 0.0, z_peak + 0.42, 0.20, 0.20, 0.20, mat_gold)


def _cartouche(m, y_face, z_c, w, h, gold, mat, sgn=1.0, *, axis="y", x_face=0.0):
    """Gilded framed Baroque cartouche on a gable field."""
    if axis == "y":
        _box(m, -w * 0.5, w * 0.5, y_face, y_face + sgn * 0.12,
             z_c - h * 0.5, z_c + h * 0.5, gold)
        _box(m, -w * 0.5 + 0.14, w * 0.5 - 0.14, y_face + sgn * 0.03,
             y_face + sgn * 0.16, z_c - h * 0.5 + 0.14, z_c + h * 0.5 - 0.14, mat)
    else:
        _box(m, x_face, x_face + sgn * 0.12, -w * 0.5, w * 0.5,
             z_c - h * 0.5, z_c + h * 0.5, gold)
        _box(m, x_face + sgn * 0.03, x_face + sgn * 0.16, -w * 0.5 + 0.14,
             w * 0.5 - 0.14, z_c - h * 0.5 + 0.14, z_c + h * 0.5 - 0.14, mat)


def _corner_drum(m, cx, cy, z0, lod, lime, white, gold, gold_rib, void):
    """Small octagonal corner drum with a ribbed warm-gilt pear dome and cross."""
    r = 1.18
    _oct_prism(m, cx, cy, r + 0.26, r + 0.26, z0, z0 + 0.55, white, 8, math.pi / 8.0)
    _oct_prism(m, cx, cy, r, r, z0 + 0.55, z0 + 3.55, lime, 8, math.pi / 8.0)
    _oct_prism(m, cx, cy, r + 0.26, r + 0.30, z0 + 3.45, z0 + 3.80, white, 8, math.pi / 8.0)
    if lod < 2:
        ap = r * math.cos(math.pi / 8.0)
        for i in range(4):
            a = math.tau * i / 4.0
            nx, ny = math.cos(a), math.sin(a)
            tx, ty = -ny, nx
            wx, wy = cx + nx * (ap + 0.04), cy + ny * (ap + 0.04)
            hw = 0.27 if lod == 0 else 0.34
            pts = [(wx - tx * hw, wy - ty * hw), (wx + tx * hw, wy + ty * hw),
                   (wx + tx * hw + nx * 0.12, wy + ty * hw + ny * 0.12),
                   (wx - tx * hw + nx * 0.12, wy - ty * hw + ny * 0.12)]
            m.prism([(x, y, z0 + 1.05) for x, y in pts],
                    [(x, y, z0 + 2.75) for x, y in pts], void)
    # pear dome
    dome_top = z0 + 7.25
    prof = [
        (z0 + 3.75, 1.48),
        (z0 + 4.10, 1.66),
        (z0 + 4.75, 1.62),
        (z0 + 5.45, 1.26),
        (z0 + 6.20, 0.72),
        (z0 + 6.90, 0.30),
        (dome_top, 0.17),
    ]
    segs = 16 if lod == 0 else (12 if lod == 1 else 8)
    _lathe(m, cx, cy, prof, segs, gold, phase=math.pi / 8.0, smooth=True)
    if lod < 2:
        for j in range(8 if lod == 0 else 4):
            a = math.pi / 8.0 + math.tau * j / 8.0
            for (za, ra), (zb, rb) in zip(prof, prof[1:]):
                m.beam((cx + ra * math.cos(a), cy + ra * math.sin(a), za),
                       (cx + rb * math.cos(a), cy + rb * math.sin(a), zb),
                       0.075, gold_rib, depth=0.09, sides=4)
    # small lantern + cupola + cross
    _oct_prism(m, cx, cy, 1.20, 1.20, dome_top - 0.10, dome_top + 0.18, gold_rib, 8, math.pi / 8.0)
    _oct_prism(m, cx, cy, 0.86, 0.86, dome_top + 0.18, dome_top + 0.88, void, 8, math.pi / 8.0)
    _oct_prism(m, cx, cy, 1.02, 1.08, dome_top + 0.86, dome_top + 1.08, gold_rib, 8, math.pi / 8.0)
    _lathe(m, cx, cy, [(dome_top + 1.06, 0.92), (dome_top + 1.38, 0.78),
                       (dome_top + 1.86, 0.30), (dome_top + 2.08, 0.10)],
           10 if lod == 0 else 7, gold, phase=math.pi / 8.0, smooth=True)
    top = dome_top + 2.80
    m.beam((cx, cy, top - 1.55), (cx, cy, top), 0.085, gold, sides=4)
    m.beam((cx - 0.42, cy, top - 0.72), (cx + 0.42, cy, top - 0.72), 0.075, gold, sides=4)
    m.beam((cx - 0.24, cy, top - 0.35), (cx + 0.24, cy, top - 0.35), 0.060, gold, sides=4)


def build(m, lod):
    # Verified from lavra/ref_04.jpg, ref_05.jpg, ref_06.jpg, ref_07.jpg:
    # Powder-blue/grey-blue stucco ground, crisp off-white Baroque pilasters & relief,
    # muted ochre-umber painted fresco panels, emerald-green sheet-metal roof,
    # and gilded Ukrainian Baroque pear dome + lantern + cross.
    plinth = material("Lavra stone plinth", (0.22, 0.21, 0.19), 0.94)
    lime = material("Trinity Gate weathered lime stucco", (0.42, 0.40, 0.36), 0.86)
    white = material("Trinity Gate warm lime trim", (0.43, 0.42, 0.38), 0.82)
    fresco = material("Trinity Gate fresco panels", (0.30, 0.21, 0.14), 0.90)
    roof_green = material("Ukrainian Baroque green iron", (0.09, 0.20, 0.12), 0.62, 0.18)
    roof_tile = material("Monastery wall terracotta", (0.28, 0.11, 0.06), 0.90)
    gold = material("Trinity Gate muted warm-gilt dome", (0.43, 0.31, 0.10), 0.34, 0.70)
    gold_rib = material("Trinity Gate muted gilded trim", (0.38, 0.27, 0.085), 0.40, 0.66)
    void = material("Gatehouse vault and window void", (0.040, 0.038, 0.036), 0.96, double_sided=True)
    iron = material("Gate ironwork", (0.055, 0.050, 0.045), 0.80)

    # ------------------------------------------------------------------
    # 1. DEEP STEPPED FOUNDATION SKIRT (to -8 m) AND MAIN GATEHOUSE BODY
    #    (way/81247718: x = -8.8..+8.8, y = -5.8..+7.5)
    # ------------------------------------------------------------------
    hw = 8.75
    y0, y1 = -5.80, 7.50
    yc = 0.5 * (y0 + y1)
    _box(m, -8.82, 8.82, -8.00, 7.55, BASE, BASE + 1.4, plinth)
    _box(m, -8.80, 8.80, -7.98, 7.52, BASE + 1.4, 1.05, plinth)
    # Lower piers flanking the TWIN vaulted defensive gate passages.  The
    # 17th-century Holy Gate is a pair of deep arched carriage passages split
    # by a broad central pier, not one central opening.
    pass_c = (-2.85, 2.85)
    pass_r = 1.45
    pier = 0.95
    _box(m, -hw, pass_c[0] - pass_r - 0.15, y0, y1, 0.9, 1.35, plinth)
    _box(m, pass_c[1] + pass_r + 0.15, hw, y0, y1, 0.9, 1.35, plinth)
    _box(m, -pier, pier, y0, y1, 0.9, 1.35, plinth)
    _box(m, -hw, pass_c[0] - pass_r - 0.15, y0, y1, 1.35, 5.2, lime)
    _box(m, pass_c[1] + pass_r + 0.15, hw, y0, y1, 1.35, 5.2, lime)
    _box(m, -pier, pier, y0, y1, 1.35, 5.2, lime)
    # Dark interior vaults & semicircular arch spandrels over each passage
    for cx in pass_c:
        _box(m, cx - pass_r, cx + pass_r, y0 + 0.15, y1 - 0.15,
             BASE + 1.2, 4.75, void)
    for yf_arch, d_a in ((y0, 0.35), (y1 - 0.35, 0.35)):
        n_a = 10 if lod == 0 else 5
        for cx in pass_c:
            for k in range(n_a):
                a0 = math.pi * (k / n_a)
                a1 = math.pi * ((k + 1) / n_a)
                xa, za = cx + pass_r * math.cos(a0), 2.75 + 1.55 * math.sin(a0)
                xb, zb = cx + pass_r * math.cos(a1), 2.75 + 1.55 * math.sin(a1)
                lo = [(xb, yf_arch, zb), (xa, yf_arch, za),
                      (xa, yf_arch + d_a, za), (xb, yf_arch + d_a, zb)]
                hi = [(xb, yf_arch, 5.1), (xa, yf_arch, 5.1),
                      (xa, yf_arch + d_a, 5.1), (xb, yf_arch + d_a, 5.1)]
                m.prism(lo, hi, white)
        # stone archivolts around both passages
        if lod < 2:
            for cx in pass_c:
                for k in range(8 if lod == 0 else 5):
                    a0 = math.pi * (k / (8 if lod == 0 else 5))
                    a1 = math.pi * ((k + 1) / (8 if lod == 0 else 5))
                    xa = cx + (pass_r + 0.30) * math.cos(a0)
                    za = 2.75 + 1.80 * math.sin(a0)
                    xb = cx + (pass_r + 0.30) * math.cos(a1)
                    zb = 2.75 + 1.80 * math.sin(a1)
                    m.beam((xa, yf_arch + (0.30 if yf_arch == y0 else -0.05), za),
                           (xb, yf_arch + (0.30 if yf_arch == y0 else -0.05), zb),
                           0.26, white, depth=0.42, sides=4)
            # quoined jambs on both sides of each passage
            for cx in pass_c:
                for q in (-1, 1):
                    xj = cx + q * (pass_r + 0.22)
                    for zz in (0.6, 1.55, 2.50, 3.45, 4.40):
                        _box(m, xj - 0.24, xj + 0.24,
                             yf_arch + (0.02 if yf_arch == y0 else -0.05),
                             yf_arch + (0.30 if yf_arch == y0 else 0.23),
                             zz, zz + 0.78, white)
            # gilded icon panel on the central defensive pier
            if yf_arch == y0 and lod == 0:
                _box(m, -0.62, 0.62, y0 - 0.10, y0 + 0.02, 2.45, 4.25, gold_rib)
                _box(m, -0.45, 0.45, y0 - 0.13, y0 + 0.02, 2.62, 4.08, fresco)
        # iron-bound door leaves folded open against each passage reveal
        if lod == 0 and yf_arch == y0:
            for cx, q in ((pass_c[0], -1), (pass_c[1], 1)):
                xd = cx + q * (pass_r - 0.05)
                _box(m, xd - 0.10, xd + 0.10, yf_arch + 0.1, yf_arch + 2.6,
                     0.05, 4.15, iron)
                for zz in (0.8, 1.8, 2.8, 3.8):
                    _box(m, xd - 0.06, xd + 0.14, yf_arch + 0.08, yf_arch + 2.65,
                         zz, zz + 0.12, gold_rib)

    # Upper church sanctuary above the gate vault (z = 4.9..13.2 m)
    _box(m, -hw, hw, y0, y1, 4.9, 13.2, lime)
    # Projecting white Baroque entablatures
    _box(m, -hw - 0.35, hw + 0.35, y0 - 0.35, y1 + 0.35, 4.7, 5.25, white)
    _box(m, -hw - 0.45, hw + 0.45, y0 - 0.45, y1 + 0.45, 12.55, 13.10, white)
    _box(m, -hw - 0.55, hw + 0.55, y0 - 0.55, y1 + 0.55, 13.05, 13.40, white)

    # ------------------------------------------------------------------
    # 2. FLANKING MONASTERY-WALL WINGS (+X and -X curtain stubs) with
    #    recessed embrasures and hipped terracotta-tiled parapets
    # ------------------------------------------------------------------
    for sx0, sx1 in ((-8.80, -5.20), (5.20, 8.80)):
        _box(m, sx0, sx1, -7.95, y0, BASE, 0.7, plinth)
        _box(m, sx0, sx1, -7.95, y0, 0.7, 4.35, white)
        # recessed embrasure on the outer (-Y) face
        if lod < 2:
            ex = 0.5 * (sx0 + sx1)
            _box(m, ex - 0.75, ex + 0.75, -7.98, -7.70, 1.5, 3.7, void)
            _box(m, ex - 0.95, ex + 0.95, -8.02, -7.88, 3.6, 3.95, white)
            _box(m, ex - 0.95, ex + 0.95, -8.02, -7.88, 1.25, 1.55, white)
        # hipped terracotta-tiled parapet cap
        lo_r = [(sx0 - 0.15, -8.10, 4.35), (sx1 + 0.15, -8.10, 4.35),
                (sx1 + 0.15, y0 + 0.15, 4.35), (sx0 - 0.15, y0 + 0.15, 4.35)]
        hi_r = [(sx0 + 0.30, -7.35, 5.05), (sx1 - 0.30, -7.35, 5.05),
                (sx1 - 0.30, y0 - 0.25, 5.05), (sx0 + 0.30, y0 - 0.25, 5.05)]
        m.prism(lo_r, hi_r, roof_tile)
        if lod == 0:
            # tile courses / ridge ribs
            for k in range(3):
                f = (k + 0.5) / 3
                xa = sx0 + (sx1 - sx0) * f
                m.beam((xa, -8.05, 4.40), (xa, y0 + 0.10, 4.40), 0.10,
                       roof_tile, depth=0.22, sides=4)
            xm = (sx0 + sx1) * 0.5
            m.beam((xm, -7.60, 5.02), (xm, y0 - 0.4, 5.02),
                   0.13, roof_tile, sides=4)

    # Outer (-Y) gate porch & curved Baroque entrance canopy
    _box(m, -3.5, 3.5, y0 - 0.70, y0, 4.6, 5.4, white)
    _baroque_gable_y(m, y0 - 0.45, 3.4, 5.3, 7.1, 0.55, white, gold, sgn=-1.0)
    # Inner (+Y) porch trim
    _box(m, -3.4, 3.4, y1, y1 + 0.60, 4.6, 5.4, white)
    _baroque_gable_y(m, y1 + 0.35, 3.3, 5.3, 6.9, 0.50, white, gold, sgn=1.0)

    # Ornate Baroque undulating gables on outer (-Y) and inner (+Y) faces + hipped green metal roof
    _baroque_gable_y(m, y0 - 0.05, hw - 0.2, 13.2, 15.6, 0.55, white, gold, sgn=-1.0)
    _baroque_gable_y(m, y1 + 0.05, hw - 0.2, 13.2, 15.6, 0.55, white, gold, sgn=1.0)
    _baroque_gable_x(m, -hw + 0.1, 4.6, 13.2, 15.3, 0.50, white, gold, sgn=-1.0)
    _baroque_gable_x(m, hw - 0.1, 4.6, 13.2, 15.3, 0.50, white, gold, sgn=1.0)
    if lod < 2:
        _cartouche(m, y0 - 0.33, 14.45, 1.7, 1.05, gold_rib, lime, -1.0)
        _cartouche(m, y1 + 0.33, 14.45, 1.7, 1.05, gold_rib, lime, 1.0)
    # Main emerald-green hipped roof (z = 13.3..15.7 m)
    lo_r = [(-hw - 0.2, y0 - 0.2, 13.3), (hw + 0.2, y0 - 0.2, 13.3),
            (hw + 0.2, y1 + 0.2, 13.3), (-hw - 0.2, y1 + 0.2, 13.3)]
    hi_r = [(-3.8, yc - 3.3, 15.7), (3.8, yc - 3.3, 15.7), (3.8, yc + 3.3, 15.7), (-3.8, yc + 3.3, 15.7)]
    m.prism(lo_r, hi_r, roof_green)
    if lod == 0:
        for k in range(5):
            f = (k + 0.5) / 5
            xa = -hw + 2 * hw * f
            m.beam((xa, y0 - 0.1, 13.35), (xa, y1 + 0.1, 13.35), 0.09,
                   roof_green, depth=0.18, sides=4)
        m.beam((-3.8, yc, 15.65), (3.8, yc, 15.65), 0.12, roof_green, sides=4)

    # ------------------------------------------------------------------
    # 2b. FOUR TALL CORNER OCTAGONAL DRUMS WITH PEAR DOMES AND CROSSES
    #     (the gate church reads as a central-domed five-drum composition)
    # ------------------------------------------------------------------
    for cx, cy in ((-5.75, y0 + 2.15), (5.75, y0 + 2.15),
                   (-5.75, y1 - 2.15), (5.75, y1 - 2.15)):
        _corner_drum(m, cx, cy, 12.80, lod, lime, white, gold, gold_rib, void)

    # Facade articulation on outer (-Y) and inner (+Y) Baroque fronts:
    # coupled Corinthian pilasters, framed fresco panels, arched church windows
    if lod < 2:
        for sgn, yf in ((-1.0, y0), (1.0, y1)):
            # coupled pilasters at the corners and flanking the central bay
            for px in (-8.25, -4.8, -4.35, -2.0, -1.62, 1.62, 2.0, 4.35, 4.8, 8.25):
                _pilaster(m, px, yf, 1.35, 12.6, 0.62, white, gold_rib,
                          axis="y", side=sgn)
            # three tall upper arched windows + central gilded icon panel
            for wx in (-6.8, 0.0, 6.8):
                _window(m, wx, yf, 7.6, 12.0, 1.55, white, void, gold_rib,
                        axis="y", side=sgn, lod=lod)
            # framed ochre-brown vertical fresco panels between pilasters
            if lod == 0:
                for fx, fz0, fz1 in ((-3.15, 5.6, 12.0), (3.15, 5.6, 12.0),
                                     (-7.4, 11.5, 12.6), (7.4, 11.5, 12.6)):
                    _box(m, fx - 0.62, fx + 0.62, yf - 0.05, yf + sgn * 0.10,
                         fz0, fz1, fresco)
                    _box(m, fx - 0.70, fx + 0.70, yf - 0.06, yf + sgn * 0.12,
                         fz1 - 0.10, fz1, white)
                # finial rods at gable corners
                for cx_f in (-7.4, 7.4):
                    m.beam((cx_f, yf, 14.4), (cx_f, yf, 16.5), 0.10, gold, sides=4)

        # East/west flank walls (-X, +X) pilasters & windows
        for sgn, xf in ((-1.0, -hw), (1.0, hw)):
            for py in (yc - 4.4, yc, yc + 4.4):
                _pilaster(m, xf, py, 1.35, 12.6, 0.58, white, gold_rib,
                          axis="x", side=sgn)
            for wy, wz0, wz1 in ((yc - 2.2, 7.6, 11.6), (yc + 2.2, 7.6, 11.6)):
                _window(m, xf, wy, wz0, wz1, 1.40, white, void, gold_rib,
                        axis="x", side=sgn, lod=lod)

    # ------------------------------------------------------------------
    # 3. CROWNING OCTAGONAL DRUM, GILDED PEAR DOME, LANTERN & CROSS
    #    (z = 15.2..30.5 m)
    # ------------------------------------------------------------------
    phase = math.pi / 8.0
    drum_r = 3.35
    _oct_prism(m, 0.0, yc, drum_r + 0.34, drum_r + 0.34, 15.2, 15.85, white, 8, phase)
    _oct_prism(m, 0.0, yc, drum_r, drum_r, 15.85, 19.2, lime, 8, phase)
    _oct_prism(m, 0.0, yc, drum_r + 0.30, drum_r + 0.38, 19.05, 19.55, white, 8, phase)
    _oct_prism(m, 0.0, yc, drum_r + 0.42, drum_r + 0.46, 19.50, 19.78, white, 8, phase)

    if lod < 2:
        ap = drum_r * math.cos(math.pi / 8.0)
        for i in range(8):
            a = math.tau * i / 8.0
            nx, ny = math.cos(a), math.sin(a)
            tx, ty = -ny, nx
            # tall lancet
            wx, wy = nx * (ap + 0.05), yc + ny * (ap + 0.05)
            hw_d = 0.36 if lod == 0 else 0.30
            pts = [
                (wx - tx * hw_d, wy - ty * hw_d),
                (wx + tx * hw_d, wy + ty * hw_d),
                (wx + tx * hw_d + nx * 0.14, wy + ty * hw_d + ny * 0.14),
                (wx - tx * hw_d + nx * 0.14, wy - ty * hw_d + ny * 0.14),
            ]
            m.prism([(x, y, 16.2) for x, y in pts],
                    [(x, y, 18.5) for x, y in pts], void)
            # arched dark head and white surround
            if lod == 0:
                m.add([(wx - tx * hw_d, wy - ty * hw_d, 18.45),
                       (wx + tx * hw_d, wy + ty * hw_d, 18.45),
                       (wx + tx * hw_d - nx * 0.02, wy + ty * hw_d - ny * 0.02, 18.85),
                       (wx - tx * hw_d - nx * 0.02, wy - ty * hw_d - ny * 0.02, 18.85)],
                      [(0, 1, 2, 3)], void)
                for q in (-1, 1):
                    _box(m, wx + tx * q * (hw_d + 0.12) - 0.06,
                         wx + tx * q * (hw_d + 0.12) + 0.06,
                         wy + ty * q * (hw_d + 0.12) - 0.06,
                         wy + ty * q * (hw_d + 0.12) + 0.06,
                         16.2, 18.5, white)
            # blind arcade between the lancets
            if lod == 0:
                a2 = math.tau * (i + 0.5) / 8.0
                bx, by = math.cos(a2) * (ap + 0.03), yc + math.sin(a2) * (ap + 0.03)
                btx, bty = -math.sin(a2), math.cos(a2)
                m.add([(bx - btx * 0.32, by - bty * 0.32, 16.4),
                       (bx + btx * 0.32, by + bty * 0.32, 16.4),
                       (bx + btx * 0.32, by + bty * 0.32, 17.7),
                       (bx - btx * 0.32, by - bty * 0.32, 17.7)],
                      [(0, 1, 2, 3)], void)
                m.beam((bx - btx * 0.42, by - bty * 0.42, 17.65),
                       (bx + btx * 0.42, by + bty * 0.42, 17.65), 0.12, white,
                       sides=4)
        # corbel table under the drum cornice
        for i in range(16):
            a = math.tau * i / 16.0
            m.block(math.cos(a) * (drum_r + 0.20),
                    yc + math.sin(a) * (drum_r + 0.20), 19.05,
                    0.26, 0.26, 0.18, white)

    # Smooth gilded Ukrainian Baroque pear dome (z = 19.6..24.4 m)
    segs = 24 if lod == 0 else (16 if lod == 1 else 10)
    dome_prof = [
        (19.72, 3.42),
        (20.20, 3.86),
        (21.05, 3.92),
        (22.05, 3.40),
        (23.00, 2.45),
        (23.80, 1.62),
        (24.40, 1.25),
    ]
    _lathe(m, 0.0, yc, dome_prof, segs, gold, phase=phase, smooth=True)
    if lod < 2:
        # gilded ribs following the pear profile
        n_rib = 8 if lod == 0 else 4
        for j in range(n_rib):
            a = phase + math.tau * j / 8.0
            for (z0, r0), (z1, r1) in zip(dome_prof, dome_prof[1:]):
                m.beam((math.cos(a) * r0, yc + math.sin(a) * r0, z0),
                       (math.cos(a) * r1, yc + math.sin(a) * r1, z1),
                       0.10, gold_rib, depth=0.12, sides=4)
        # neck moulding
        _oct_prism(m, 0.0, yc, 1.36, 1.36, 24.30, 24.50, gold_rib, 8, phase)

    # Gilded octagonal lantern (z = 24.35..26.5 m)
    _oct_prism(m, 0.0, yc, 1.38, 1.38, 24.45, 24.72, gold_rib, 8, phase)
    _oct_prism(m, 0.0, yc, 1.15, 1.15, 24.72, 26.25, void, 8, phase)
    for i in range(8):
        a = phase + math.tau * i / 8.0
        _oct_prism(m, 1.18 * math.cos(a), yc + 1.18 * math.sin(a), 0.12, 0.12, 24.66, 26.3, gold, 6)
    _oct_prism(m, 0.0, yc, 1.45, 1.52, 26.25, 26.60, gold_rib, 8, phase)

    # Upper small gilded pear cupola + slender spire + Orthodox cross
    cup_prof = [
        (26.55, 1.22),
        (27.05, 1.36),
        (27.60, 1.05),
        (28.15, 0.42),
        (28.60, 0.14),
    ]
    _lathe(m, 0.0, yc, cup_prof, 14 if lod == 0 else 8, gold, phase=phase, smooth=True)
    m.beam((0.0, yc, 28.5), (0.0, yc, 30.5), 0.10, gold, sides=4)
    m.beam((-0.55, yc, 29.85), (0.55, yc, 29.85), 0.09, gold, sides=4)
    m.beam((-0.30, yc, 30.20), (0.30, yc, 30.20), 0.07, gold, sides=4)


if __name__ == "__main__":
    export("kyiv-lavra-trinity-gate", SIZE, build, grade=(0.0, -5.8))
