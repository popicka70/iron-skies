"""Holy Gate and Trinity Gate Church, Kyiv Pechersk Lavra — mid-1944 state (spec 0010, ukraine-west-1944).

Built 1106-1108 over the main western gate of the Kyiv Pechersk Lavra, adorned in
Ukrainian Baroque in the 1720s-1730s (scrolled gables, gilded pear-shaped dome,
pale sky-blue/white stucco and painted fresco panels). Survived WWII intact.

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
BASE = -3.0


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


def _baroque_gable_y(m, y_face, half_w, z_base, z_peak, thick, mat_wall, mat_gold, sgn=1.0):
    """Undulating Ukrainian Baroque scrolled fronton facing +/-Y with gilded coping."""
    # Profile across X: (-half_w .. +half_w)
    pts_2d = [
        (-half_w,        z_base),
        (-half_w * 0.85, z_base + (z_peak - z_base) * 0.45),
        (-half_w * 0.55, z_base + (z_peak - z_base) * 0.35),
        (-half_w * 0.28, z_base + (z_peak - z_base) * 0.82),
        ( 0.0,           z_peak),
        ( half_w * 0.28, z_base + (z_peak - z_base) * 0.82),
        ( half_w * 0.55, z_base + (z_peak - z_base) * 0.35),
        ( half_w * 0.85, z_base + (z_peak - z_base) * 0.45),
        ( half_w,        z_base),
    ]
    y0 = y_face - thick * 0.5
    y1 = y_face + thick * 0.5
    # Extrude gable slab cleanly via vertical columns to avoid concave polygon issues
    for i in range(len(pts_2d) - 1):
        xa, za = pts_2d[i]
        xb, zb = pts_2d[i + 1]
        lo = [(xa, y0, z_base), (xb, y0, z_base), (xb, y1, z_base), (xa, y1, z_base)]
        hi = [(xa, y0, za), (xb, y0, zb), (xb, y1, zb), (xa, y1, za)]
        m.prism(lo, hi, mat_wall)
        # Gilded wavy coping trim along crest
        m.beam((xa, y_face + sgn * 0.12, za + 0.12),
               (xb, y_face + sgn * 0.12, zb + 0.12), 0.24, mat_gold, depth=0.34, sides=4)


def build(m, lod):
    # Verified from lavra/ref_04.jpg, ref_05.jpg, ref_06.jpg, ref_07.jpg:
    # Powder-blue/grey-blue stucco ground, crisp off-white Baroque pilasters & relief,
    # muted ochre-umber painted fresco panels, emerald-green sheet-metal roof,
    # and gilded Ukrainian Baroque pear dome + lantern + cross.
    plinth = material("Lavra stone plinth", (0.28, 0.27, 0.25), 0.94)
    blue_wall = material("Trinity Gate powder-blue stucco", (0.40, 0.50, 0.54), 0.84)
    white = material("Trinity Gate white stucco trim", (0.65, 0.63, 0.59), 0.80)
    fresco = material("Trinity Gate fresco panels", (0.36, 0.26, 0.17), 0.88)
    roof_green = material("Ukrainian Baroque green iron", (0.11, 0.24, 0.14), 0.62, 0.18)
    gold = material("Trinity Gate gilded dome", (0.85, 0.66, 0.20), 0.32, 0.72)
    gold_rib = material("Trinity Gate gilded trim", (0.76, 0.57, 0.16), 0.38, 0.68)
    void = material("Gatehouse vault and window void", (0.042, 0.040, 0.038), 0.96, double_sided=True)

    # ------------------------------------------------------------------
    # 1. MAIN GATEHOUSE BODY (matching way/81247718: x = -8.8..+8.8, y = -5.8..+7.5)
    #    Open Holy Gate vaulted passage through the middle along Y
    # ------------------------------------------------------------------
    hw = 8.75
    y0, y1 = -5.80, 7.50
    yc = 0.5 * (y0 + y1)
    # Left & right lower piers flanking the vaulted Holy Gate passage (passage x = -2.15..+2.15, z = 0..4.8)
    _box(m, -hw, -2.15, y0, y1, BASE, 1.0, plinth)
    _box(m,  2.15,  hw, y0, y1, BASE, 1.0, plinth)
    _box(m, -hw, -2.15, y0, y1, 1.0, 5.2, blue_wall)
    _box(m,  2.15,  hw, y0, y1, 1.0, 5.2, blue_wall)
    # Dark interior passage walls & semicircular arch spandrel over the Holy Gate
    _box(m, -2.20, 2.20, y0 + 0.15, y1 - 0.15, BASE, 4.75, void)
    for yf_arch, d_a in ((y0, 0.35), (y1 - 0.35, 0.35)):
        n_a = 8 if lod == 0 else 5
        for k in range(n_a):
            a0 = math.pi * (k / n_a)
            a1 = math.pi * ((k + 1) / n_a)
            xa, za = 2.15 * math.cos(a0), 2.75 + 2.05 * math.sin(a0)
            xb, zb = 2.15 * math.cos(a1), 2.75 + 2.05 * math.sin(a1)
            lo = [(xb, yf_arch, zb), (xa, yf_arch, za), (xa, yf_arch + d_a, za), (xb, yf_arch + d_a, zb)]
            hi = [(xb, yf_arch, 5.1), (xa, yf_arch, 5.1), (xa, yf_arch + d_a, 5.1), (xb, yf_arch + d_a, 5.1)]
            m.prism(lo, hi, white)
    # Upper church sanctuary above the gate vault (z = 4.9..13.2 m)
    _box(m, -hw, hw, y0, y1, 4.9, 13.2, blue_wall)
    # Projecting white Baroque cornices
    _box(m, -hw - 0.35, hw + 0.35, y0 - 0.35, y1 + 0.35, 4.7, 5.25, white)
    _box(m, -hw - 0.45, hw + 0.45, y0 - 0.45, y1 + 0.45, 12.6, 13.35, white)

    # Matching NW flanking monastery-wall wing stub (way/81247718 corner: x=-8.8..-5.2, y=-8.0..-5.8)
    _box(m, -8.80, -5.20, -7.95, y0, BASE, 5.0, white)
    _box(m, -8.85, -5.15, -8.00, y0, 4.95, 5.35, roof_green)
    # Outer (-Y) gate porch & curved Baroque entrance canopy
    _box(m, -3.5, 3.5, y0 - 0.70, y0, 4.6, 5.4, white)
    _baroque_gable_y(m, y0 - 0.45, 3.4, 5.3, 7.1, 0.55, white, gold, sgn=-1.0)
    # Inner (+Y) porch trim
    _box(m, -3.4, 3.4, y1, y1 + 0.60, 4.6, 5.4, white)
    _baroque_gable_y(m, y1 + 0.35, 3.3, 5.3, 6.9, 0.50, white, gold, sgn=1.0)

    # Ornate Baroque undulating gables on outer (-Y) and inner (+Y) faces + hipped green metal roof
    _baroque_gable_y(m, y0 - 0.05, hw - 0.2, 13.2, 15.6, 0.55, white, gold, sgn=-1.0)
    _baroque_gable_y(m, y1 + 0.05, hw - 0.2, 13.2, 15.6, 0.55, white, gold, sgn=1.0)
    # Main emerald-green hipped roof (z = 13.3..15.7 m)
    lo_r = [(-hw - 0.2, y0 - 0.2, 13.3), (hw + 0.2, y0 - 0.2, 13.3),
            (hw + 0.2,  y1 + 0.2, 13.3), (-hw - 0.2,  y1 + 0.2, 13.3)]
    hi_r = [(-3.8, yc - 3.3, 15.7), (3.8, yc - 3.3, 15.7), (3.8, yc + 3.3, 15.7), (-3.8, yc + 3.3, 15.7)]
    m.prism(lo_r, hi_r, roof_green)

    # Facade articulation on outer (-Y) and inner (+Y) Baroque fronts:
    # White vertical pilasters, ochre fresco panels, and arched church windows (ref_07.jpg)
    if lod < 2:
        for sgn, yf in ((-1.0, y0), (1.0, y1)):
            for px in (-8.3, -4.4, -2.1, 2.1, 4.4, 8.3):
                _box(m, px - 0.34, px + 0.34, yf - 0.15, yf + sgn * 0.28, 1.0, 12.8, white)
            # Three tall upper arched windows + central gilded icon panel
            for wx in (-6.3, 0.0, 6.3):
                _box(m, wx - 0.85, wx + 0.85, yf - 0.10, yf + sgn * 0.16, 7.6, 11.1, void)
                _box(m, wx - 1.05, wx + 1.05, yf - 0.05, yf + sgn * 0.22, 7.3, 7.65, white)
                _box(m, wx - 1.05, wx + 1.05, yf - 0.05, yf + sgn * 0.22, 11.05, 11.45, white)
            # Muted ochre-brown vertical fresco panels between pilasters
            if lod == 0:
                for fx in (-3.25, 3.25):
                    _box(m, fx - 0.72, fx + 0.72, yf - 0.05, yf + sgn * 0.10, 5.6, 12.0, fresco)
                for fx in (-6.3, 6.3):
                    _box(m, fx - 0.80, fx + 0.80, yf - 0.05, yf + sgn * 0.10, 11.5, 12.6, fresco)
                # Finial sunburst rods at gable corners
                for cx_f in (-7.4, 7.4):
                    m.beam((cx_f, yf, 14.4), (cx_f, yf, 16.5), 0.10, gold, sides=4)

        # East/west flank walls (-X, +X) pilasters & windows
        for sgn, xf in ((-1.0, -hw), (1.0, hw)):
            for py in (yc - 4.4, yc, yc + 4.4):
                _box(m, xf - 0.15, xf + sgn * 0.24, py - 0.32, py + 0.32, 1.0, 12.8, white)
            for wy in (yc - 2.2, yc + 2.2):
                _box(m, xf - 0.10, xf + sgn * 0.16, wy - 0.75, wy + 0.75, 7.6, 10.9, void)

    # ------------------------------------------------------------------
    # 2. CROWNING OCTAGONAL DRUM, GILDED PEAR DOME, LANTERN & CROSS (z = 15.2..30.5 m)
    # ------------------------------------------------------------------
    phase = math.pi / 8.0
    drum_r = 3.35
    _oct_prism(m, 0.0, yc, drum_r + 0.28, drum_r + 0.28, 15.2, 15.8, white, 8, phase)
    _oct_prism(m, 0.0, yc, drum_r, drum_r, 15.8, 19.2, blue_wall, 8, phase)
    _oct_prism(m, 0.0, yc, drum_r + 0.36, drum_r + 0.44, 19.1, 19.65, white, 8, phase)

    if lod < 2:
        ap = drum_r * math.cos(math.pi / 8.0)
        for i in range(8):
            a = math.tau * i / 8.0
            nx, ny = math.cos(a), math.sin(a)
            tx, ty = -ny, nx
            wx, wy = nx * (ap + 0.04), yc + ny * (ap + 0.04)
            hw_d = 0.62
            pts = [
                (wx - tx * hw_d, wy - ty * hw_d),
                (wx + tx * hw_d, wy + ty * hw_d),
                (wx + tx * hw_d + nx * 0.15, wy + ty * hw_d + ny * 0.15),
                (wx - tx * hw_d + nx * 0.15, wy - ty * hw_d + ny * 0.15),
            ]
            m.prism([(x, y, 16.3) for x, y in pts], [(x, y, 18.6) for x, y in pts], void)

    # Smooth gilded Ukrainian Baroque pear dome (z = 19.6..24.4 m)
    segs = 24 if lod == 0 else (16 if lod == 1 else 10)
    dome_prof = [
        (19.55, 3.40),
        (20.15, 3.88),
        (21.05, 3.92),
        (22.05, 3.40),
        (23.00, 2.45),
        (23.80, 1.62),
        (24.40, 1.25),
    ]
    _lathe(m, 0.0, yc, dome_prof, segs, gold, phase=phase, smooth=True)

    # Gilded octagonal lantern (z = 24.35..26.5 m)
    _oct_prism(m, 0.0, yc, 1.38, 1.38, 24.35, 24.65, gold_rib, 8, phase)
    _oct_prism(m, 0.0, yc, 1.15, 1.15, 24.65, 26.25, void, 8, phase)
    for i in range(8):
        a = phase + math.tau * i / 8.0
        _oct_prism(m, 1.18 * math.cos(a), yc + 1.18 * math.sin(a), 0.12, 0.12, 24.6, 26.3, gold, 6)
    _oct_prism(m, 0.0, yc, 1.45, 1.52, 26.25, 26.60, gold_rib, 8, phase)

    # Upper small gilded pear cupola + slender spire + cross (z = 26.55..30.5 m)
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
