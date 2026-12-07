"""Bell Tower of Saint Sophia Cathedral, Kyiv — mid-1944 state (spec 0010, ukraine-west-1944).

Built 1699-1706, rebuilt in Ukrainian Baroque 1744-1748 by J. G. Schaedel,
4th tier and gilded Baroque pear dome added 1851-1852 by P. Sparro. Total
height 76.0 m to the tip of the gilded cross. Distinctive four receding
turquoise-mint and white stucco tiers over the arched entrance gate from
Sofiivska Square. Survived WWII intact.

OSM anchor: way/27830522 in pinned ukraine-261204.osm.pbf (area 436.51 m2,
envelope 22.792 x 20.139 m, heading 122.3439 deg: +X SE along the wider 22.8 m
front facade, +Y NE facing Sofiivska Square, -Y SW into the St Sophia yard;
GLO-90 ground 191.23 m MSL, relief 0.96 m). Tier heights cross-checked against
OSM building:parts way/27830522 (13 m), 425938065 (27 m), 425938066 (38 m),
425938067 (51 m), 425938068 (70 m), 425938064 (76 m).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_kyiv_st_sophia_bell_tower.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (22.792, 20.139)
BASE = -3.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _chamfer_ring(hx, hy, ch, z):
    """CCW 8-point chamfered rectangle (square/rectangular plan with cut corners)."""
    return [
        (-hx + ch, -hy, z), (hx - ch, -hy, z),
        (hx, -hy + ch, z),  (hx, hy - ch, z),
        (hx - ch, hy, z),   (-hx + ch, hy, z),
        (-hx, hy - ch, z),  (-hx, -hy + ch, z),
    ]


def _chamfer_prism(m, hx, hy, ch, z0, z1, mat, *, hx_top=None, hy_top=None, ch_top=None):
    lo = _chamfer_ring(hx, hy, ch, z0)
    hi = _chamfer_ring(hx_top or hx, hy_top or hy, ch_top if ch_top is not None else ch, z1)
    m.prism(lo, hi, mat)


def _oct_prism(m, cx, cy, rb, rt, z0, z1, mat, n=8, phase=math.pi / 8.0):
    lo = [(cx + rb * math.cos(phase + math.tau * i / n),
           cy + rb * math.sin(phase + math.tau * i / n), z0) for i in range(n)]
    hi = [(cx + rt * math.cos(phase + math.tau * i / n),
           cy + rt * math.sin(phase + math.tau * i / n), z1) for i in range(n)]
    m.prism(lo, hi, mat)


def _lathe_ellip(m, cx, cy, profile, sx, sy, segs, mat, *, phase=0.0, smooth=True):
    """Smooth non-folding elliptical/round Baroque dome from [(z, r), ...]."""
    start = len(m.verts)
    for z, r in profile:
        rr = max(0.03, r)
        for i in range(segs):
            a = phase + math.tau * i / segs
            m.verts.append((cx + rr * sx * math.cos(a), cy + rr * sy * math.sin(a), z))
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


def _arched_void_y(m, y_face, sgn, xc, z0, z1, hw, mat_void, mat_white, lod):
    """Tall arched opening on +/-Y face."""
    spring = z1 - hw * 0.9
    y_a, y_b = (y_face - 0.15, y_face + 0.18) if sgn > 0 else (y_face - 0.18, y_face + 0.15)
    _box(m, xc - hw, xc + hw, y_a, y_b, z0, spring, mat_void)
    n_arc = 8 if lod == 0 else 5
    yf_out = y_face + sgn * 0.18
    pts = [(xc - hw, yf_out, spring), (xc + hw, yf_out, spring)]
    for i in range(1, n_arc):
        a = math.pi * (i / n_arc)
        pts.append((xc + hw * math.cos(a), yf_out, spring + (z1 - spring) * math.sin(a)))
    face = tuple(range(len(pts))) if sgn < 0 else tuple(reversed(range(len(pts))))
    m.add(pts, [face], mat_void)
    if lod < 2:
        for sx in (-1.0, 1.0):
            _box(m, xc + sx * (hw + 0.18) - 0.18, xc + sx * (hw + 0.18) + 0.18,
                 y_a, y_b + sgn * 0.08, z0, spring, mat_white)


def _arched_void_x(m, x_face, sgn, yc, z0, z1, hw, mat_void, mat_white, lod):
    """Tall arched opening on +/-X face."""
    spring = z1 - hw * 0.9
    x_a, x_b = (x_face - 0.15, x_face + 0.18) if sgn > 0 else (x_face - 0.18, x_face + 0.15)
    _box(m, x_a, x_b, yc - hw, yc + hw, z0, spring, mat_void)
    n_arc = 8 if lod == 0 else 5
    xf_out = x_face + sgn * 0.18
    pts = [(xf_out, yc - hw, spring), (xf_out, yc + hw, spring)]
    for i in range(1, n_arc):
        a = math.pi * (i / n_arc)
        pts.append((xf_out, yc + hw * math.cos(a), spring + (z1 - spring) * math.sin(a)))
    face = tuple(range(len(pts))) if sgn > 0 else tuple(reversed(range(len(pts))))
    m.add(pts, [face], mat_void)
    if lod < 2:
        for sy in (-1.0, 1.0):
            _box(m, x_a, x_b + sgn * 0.08,
                 yc + sy * (hw + 0.18) - 0.18, yc + sy * (hw + 0.18) + 0.18, z0, spring, mat_white)


def build(m, lod):
    # Authentic St Sophia Bell Tower palette (st_sophia/ref_00.jpg, ref_02.jpg, ref_07.jpg):
    # Pale celadon/turquoise-mint Baroque wall panels framed by abundant off-white
    # pilasters, stucco mouldings & broad projecting cornices, crowned by a massive
    # gleaming gilded pear dome, octagonal lantern, small cupola and cross to 76.0 m.
    plinth = material("St Sophia stone plinth", (0.28, 0.27, 0.25), 0.94)
    turquoise = material("St Sophia turquoise-mint stucco", (0.37, 0.52, 0.50), 0.85)
    white = material("St Sophia white stucco trim", (0.65, 0.64, 0.59), 0.80)
    roof_tin = material("St Sophia weathered grey-green tin", (0.36, 0.42, 0.39), 0.68, 0.16)
    gold = material("St Sophia gilded pear dome", (0.86, 0.67, 0.20), 0.30, 0.72)
    gold_rib = material("St Sophia gilded trim", (0.76, 0.57, 0.16), 0.36, 0.68)
    void = material("Belfry arch and gate void", (0.042, 0.040, 0.038), 0.96, double_sided=True)

    # ------------------------------------------------------------------
    # TIER 1: Rectangular gatehouse base (z = BASE..13.0 m, 21.6 x 19.0 m)
    # ------------------------------------------------------------------
    hx1, hy1 = 10.8, 9.5
    _box(m, -hx1 - 0.12, hx1 + 0.12, -hy1 - 0.12, hy1 + 0.12, BASE, 1.0, plinth)
    # Flanking piers around vaulted entrance passage along Y (-2.4..+2.4, z=0..5.2)
    _box(m, -hx1, -2.4, -hy1, hy1, 1.0, 5.6, turquoise)
    _box(m,  2.4,  hx1, -hy1, hy1, 1.0, 5.6, turquoise)
    _box(m, -2.45, 2.45, -hy1 + 0.2, hy1 - 0.2, BASE, 5.3, void)
    _box(m, -hx1, hx1, -hy1, hy1, 5.3, 12.2, turquoise)
    # Bold projecting white cornice + sloped metal flashing (z = 12.2..13.8 m)
    _box(m, -hx1 - 0.35, hx1 + 0.35, -hy1 - 0.35, hy1 + 0.35, 12.0, 13.0, white)
    _box(m, -hx1 - 0.58, hx1 + 0.58, -hy1 - 0.58, hy1 + 0.58, 12.8, 13.45, white)
    m.prism([(-hx1 - 0.55, -hy1 - 0.55, 13.45), (hx1 + 0.55, -hy1 - 0.55, 13.45),
             (hx1 + 0.55, hy1 + 0.55, 13.45), (-hx1 - 0.55, hy1 + 0.55, 13.45)],
            [(-9.8, -8.6, 14.4), (9.8, -8.6, 14.4), (9.8, 8.6, 14.4), (-9.8, 8.6, 14.4)], roof_tin)

    # White paired Baroque pilasters, broken entrance pediment & niches on Tier 1
    if lod < 2:
        for sgn, yf in ((1.0, hy1), (-1.0, -hy1)):
            for px in (-10.4, -7.9, -4.9, -2.8, 2.8, 4.9, 7.9, 10.4):
                _box(m, px - 0.35, px + 0.35, yf - 0.1, yf + sgn * 0.32, 1.0, 12.1, white)
            # Broken Baroque pediment over entrance portal
            _box(m, -3.5, 3.5, yf - 0.1, yf + sgn * 0.45, 5.4, 6.2, white)
            m.beam((-3.4, yf + sgn * 0.42, 6.1), (0.0, yf + sgn * 0.42, 7.6), 0.36, white, depth=0.42, sides=4)
            m.beam((3.4, yf + sgn * 0.42, 6.1), (0.0, yf + sgn * 0.42, 7.6), 0.36, white, depth=0.42, sides=4)
            # Recessed white niches flanking portal
            for nx_n in (-6.4, 6.4):
                _box(m, nx_n - 0.85, nx_n + 0.85, yf - 0.05, yf + sgn * 0.22, 2.4, 6.8, white)
        for sgn, xf in ((1.0, hx1), (-1.0, -hx1)):
            for py in (-9.1, -6.3, -2.5, 2.5, 6.3, 9.1):
                _box(m, xf - 0.1, xf + sgn * 0.32, py - 0.35, py + 0.35, 1.0, 12.1, white)
            _box(m, xf - 0.1, xf + sgn * 0.18, -1.6, 1.6, 2.5, 7.4, void)

    # ------------------------------------------------------------------
    # TIER 2: Tall rectangular belfry tier (z = 14.4..27.5 m, 19.6 x 17.2 m)
    # ------------------------------------------------------------------
    hx2, hy2 = 9.8, 8.6
    _box(m, -hx2 - 0.2, hx2 + 0.2, -hy2 - 0.2, hy2 + 0.2, 14.3, 15.6, white)
    _box(m, -hx2, hx2, -hy2, hy2, 15.6, 26.8, turquoise)
    # Deep tall central belfry arches on all 4 sides (ref_02.jpg!)
    for sgn, yf in ((1.0, hy2), (-1.0, -hy2)):
        _arched_void_y(m, yf, sgn, 0.0, 16.5, 25.0, 2.15, void, white, lod)
        if lod < 2:
            for px in (-9.7, -7.2, -4.4, -2.7, 2.7, 4.4, 7.2, 9.7):
                _box(m, px - 0.36, px + 0.36, yf - 0.1, yf + sgn * 0.35, 15.6, 26.8, white)
            for nx_n in (-5.8, 5.8):
                _box(m, nx_n - 0.75, nx_n + 0.75, yf - 0.05, yf + sgn * 0.22, 19.2, 23.6, white)
    for sgn, xf in ((1.0, hx2), (-1.0, -hx2)):
        _arched_void_x(m, xf, sgn, 0.0, 16.5, 25.0, 1.95, void, white, lod)
        if lod < 2:
            for py in (-8.5, -5.8, -2.5, 2.5, 5.8, 8.5):
                _box(m, xf - 0.1, xf + sgn * 0.35, py - 0.36, py + 0.36, 15.6, 26.8, white)

    # Bold projecting cornice + tin step (z = 26.8..28.8 m)
    _box(m, -hx2 - 0.6, hx2 + 0.6, -hy2 - 0.6, hy2 + 0.6, 26.6, 27.6, white)
    _box(m, -hx2 - 1.0, hx2 + 1.0, -hy2 - 1.0, hy2 + 1.0, 27.5, 28.2, white)
    m.prism([(-hx2 - 0.95, -hy2 - 0.95, 28.2), (hx2 + 0.95, -hy2 - 0.95, 28.2),
             (hx2 + 0.95, hy2 + 0.95, 28.2), (-hx2 - 0.95, hy2 + 0.95, 28.2)],
            [(-8.6, -7.6, 29.1), (8.6, -7.6, 29.1), (8.6, 7.6, 29.1), (-8.6, 7.6, 29.1)], roof_tin)

    # ------------------------------------------------------------------
    # TIER 3: Chamfered square/octagonal tier with oval oculi (z = 29.1..39.8 m)
    # ------------------------------------------------------------------
    hx3, hy3, ch3 = 8.8, 7.8, 2.0
    _chamfer_prism(m, hx3 + 0.2, hy3 + 0.2, ch3, 29.0, 30.0, white)
    _chamfer_prism(m, hx3, hy3, ch3, 30.0, 38.8, turquoise)
    # Oval dark oculus openings on the 4 cardinal faces (distinctive in ref_00.jpg!)
    for sgn, yf in ((1.0, hy3), (-1.0, -hy3)):
        _arched_void_y(m, yf, sgn, 0.0, 33.4, 36.8, 1.35, void, white, lod)
        if lod < 2:
            for px in (-6.4, -4.2, -2.1, 2.1, 4.2, 6.4):
                _box(m, px - 0.30, px + 0.30, yf - 0.1, yf + sgn * 0.30, 30.0, 38.8, white)
    for sgn, xf in ((1.0, hx3), (-1.0, -hx3)):
        _arched_void_x(m, xf, sgn, 0.0, 33.4, 36.8, 1.25, void, white, lod)
        if lod < 2:
            for py in (-5.4, -3.5, -1.9, 1.9, 3.5, 5.4):
                _box(m, xf - 0.1, xf + sgn * 0.30, py - 0.30, py + 0.30, 30.0, 38.8, white)

    _chamfer_prism(m, hx3 + 0.55, hy3 + 0.55, ch3 + 0.1, 38.6, 39.5, white)
    _chamfer_prism(m, hx3 + 0.85, hy3 + 0.85, ch3 + 0.15, 39.4, 40.0, white)
    _chamfer_prism(m, hx3 + 0.82, hy3 + 0.82, ch3 + 0.15, 40.0, 40.8, roof_tin,
                   hx_top=7.4, hy_top=6.6, ch_top=2.4)

    # ------------------------------------------------------------------
    # TIER 4: 1851-52 chamfered octagonal top tier (z = 40.8..52.5 m)
    # ------------------------------------------------------------------
    hx4, hy4, ch4 = 7.4, 6.6, 2.5
    _chamfer_prism(m, hx4 + 0.2, hy4 + 0.2, ch4, 40.7, 41.6, white)
    _chamfer_prism(m, hx4, hy4, ch4, 41.6, 51.6, turquoise)
    for sgn, yf in ((1.0, hy4), (-1.0, -hy4)):
        _arched_void_y(m, yf, sgn, 0.0, 44.2, 49.6, 1.50, void, white, lod)
        if lod < 2:
            for px in (-4.6, -2.2, 2.2, 4.6):
                _box(m, px - 0.28, px + 0.28, yf - 0.1, yf + sgn * 0.28, 41.6, 51.6, white)
    for sgn, xf in ((1.0, hx4), (-1.0, -hx4)):
        _arched_void_x(m, xf, sgn, 0.0, 44.2, 49.6, 1.40, void, white, lod)
        if lod < 2:
            for py in (-3.8, -1.9, 1.9, 3.8):
                _box(m, xf - 0.1, xf + sgn * 0.28, py - 0.28, py + 0.28, 41.6, 51.6, white)

    _chamfer_prism(m, hx4 + 0.55, hy4 + 0.55, ch4 + 0.15, 51.4, 52.3, white)
    _chamfer_prism(m, hx4 + 0.80, hy4 + 0.80, ch4 + 0.20, 52.2, 52.8, white)

    # ------------------------------------------------------------------
    # CROWNING MASSIVE GILDED BAROQUE PEAR DOME, LANTERN, CUPOLA & CROSS (52.8..76.0 m)
    # ------------------------------------------------------------------
    segs = 28 if lod == 0 else (18 if lod == 1 else 12)
    # Smooth, lush Ukrainian Baroque pear dome (ref_02.jpg)
    dome_prof = [
        (52.7, 7.15),
        (53.8, 7.80),
        (55.4, 7.85),
        (57.2, 7.20),
        (59.2, 5.75),
        (61.2, 3.85),
        (62.8, 2.45),
        (64.2, 1.85),
    ]
    _lathe_ellip(m, 0.0, 0.0, dome_prof, 1.02, 0.93, segs, gold, smooth=True)

    # Tall slender gilded octagonal lantern (z = 64.1..68.2 m)
    phase = math.pi / 8.0
    _oct_prism(m, 0.0, 0.0, 2.05, 2.05, 64.1, 64.55, gold_rib, 8, phase)
    _oct_prism(m, 0.0, 0.0, 1.65, 1.65, 64.55, 67.8, void, 8, phase)
    for i in range(8):
        a = phase + math.tau * i / 8.0
        _oct_prism(m, 1.68 * math.cos(a), 1.68 * math.sin(a), 0.15, 0.15, 64.5, 67.9, gold, 6)
    _oct_prism(m, 0.0, 0.0, 2.10, 2.25, 67.8, 68.3, gold_rib, 8, phase)

    # Upper gilded pear cupola + spire + Orthodox cross to exact 76.0 m
    cup_prof = [
        (68.25, 1.95),
        (69.10, 2.25),
        (70.10, 1.85),
        (71.10, 0.95),
        (72.00, 0.35),
        (72.60, 0.16),
    ]
    _lathe_ellip(m, 0.0, 0.0, cup_prof, 1.0, 1.0, 16 if lod == 0 else 10, gold, smooth=True)
    # Cross (72.6..76.0 m)
    m.beam((0.0, 0.0, 72.5), (0.0, 0.0, 76.0), 0.15, gold, sides=4)
    m.beam((-0.90, 0.0, 74.9), (0.90, 0.0, 74.9), 0.14, gold, sides=4)
    m.beam((-0.48, 0.0, 75.5), (0.48, 0.0, 75.5), 0.11, gold, sides=4)
    m.beam((-0.48, 0.0, 73.9), (0.48, 0.0, 74.15), 0.10, gold, sides=4)


if __name__ == "__main__":
    export("kyiv-st-sophia-bell-tower", SIZE, build, grade=(0.0, 9.9))
