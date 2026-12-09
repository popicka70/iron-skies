"""Saint George's Cathedral (Sobor Sviatoho Yura), Lviv — mid-1944 state (spec 0010, ukraine-west-1944).

Bernard Meretyn and sculptor Johann Georg Pinsel, 1744-1760 (Baroque-Rococo),
crowning St George's Hill above Lviv. Greek-cross cathedral uniquely oriented
with its soaring Rococo entrance facade facing east (+X) toward the Metropolitan
Palace and city, approached by a double-branch stone balustrade staircase and
crowned by Pinsel's equestrian statue of St George slaying the dragon, flanking
saints (St Athanasius and St Leo), rows of carved stone Rococo urns/finials,
a tall chamfered Baroque central drum with lucarne oculi, a dark ribbed dome,
and a gilded lantern cupola and cross (~46 m apex). Survived WWII intact.

OSM anchor: way/165546187 in pinned ukraine-261204.osm.pbf (area 887.88 m2,
envelope 43.690 x 24.993 m, heading 73.7829 deg: +X ENE out the main Rococo
entrance facade toward the Metropolitan Palace, -X WSW altar/sanctuary;
GLO-90 ground 318.76 m MSL, relief 2.13 m, 317.72..319.86 m MSL). Uses
ground_fit = "max_skirt" with BASE = -5.5 m for clean hilltop seating.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_lviv_st_george_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import figure

SIZE = (43.690, 24.993)
BASE = -5.5


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _cyl(m, cx, cy, rb, rt, z0, z1, segs, mat, *, smooth=False):
    lo = [(cx + rb * math.cos(math.tau * i / segs),
           cy + rb * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + rt * math.cos(math.tau * i / segs),
           cy + rt * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    if not smooth:
        m.prism(lo, hi, mat)
        return
    st = len(m.verts)
    m.verts.extend(lo)
    m.verts.extend(hi)
    m.add_faces(st, [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i) for i in range(segs)], mat, smooth=True)
    m.add_faces(st, [tuple(reversed(range(segs))), tuple(range(segs, 2 * segs))], mat)


def _chamfer_ring(cx, cy, hx, hy, ch, z):
    return [
        (cx - hx + ch, cy - hy, z), (cx + hx - ch, cy - hy, z),
        (cx + hx, cy - hy + ch, z), (cx + hx, cy + hy - ch, z),
        (cx + hx - ch, cy + hy, z), (cx - hx + ch, cy + hy, z),
        (cx - hx, cy + hy - ch, z), (cx - hx, cy - hy + ch, z),
    ]


def _chamfer_prism(m, cx, cy, hx, hy, ch, z0, z1, mat, *, hx_t=None, hy_t=None, ch_t=None):
    lo = _chamfer_ring(cx, cy, hx, hy, ch, z0)
    hi = _chamfer_ring(cx, cy, hx_t or hx, hy_t or hy, ch_t if ch_t is not None else ch, z1)
    m.prism(lo, hi, mat)


def _lathe(m, cx, cy, profile, segs, mat, *, sx=1.0, sy=1.0, phase=0.0, smooth=True):
    st = len(m.verts)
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
    m.add_faces(st, faces, mat, smooth=smooth)
    top = (len(profile) - 1) * segs
    m.add_faces(st, [tuple(reversed(range(segs))), tuple(range(top, top + segs))], mat)


def _urn(m, cx, cy, z0, scale, mat, lod):
    """Characteristic Meretyn/Pinsel Rococo stone flame-urn finial (ref_01, ref_02)."""
    if lod == 2:
        return
    segs = 8 if lod == 0 else 5
    prof = [
        (z0,               0.32 * scale),
        (z0 + 0.35 * scale, 0.22 * scale),
        (z0 + 0.85 * scale, 0.44 * scale),
        (z0 + 1.35 * scale, 0.32 * scale),
        (z0 + 1.75 * scale, 0.14 * scale),
        (z0 + 2.10 * scale, 0.05 * scale),
    ]
    _lathe(m, cx, cy, prof, segs, mat, smooth=False)


def _gable_roof(m, x0, x1, y0, y1, z0, z1, mat_roof, mat_gable, *, along_x=True):
    xm, ym = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    if along_x:
        verts = [(x0, y0, z0), (x0, y1, z0), (x0, ym, z1),
                 (x1, y0, z0), (x1, y1, z0), (x1, ym, z1)]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(0, 2, 1), (3, 4, 5)], mat_gable)
        m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)
    else:
        verts = [(x0, y0, z0), (x1, y0, z0), (xm, y0, z1),
                 (x0, y1, z0), (x1, y1, z0), (xm, y1, z1)]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(0, 1, 2), (3, 5, 4)], mat_gable)
        m.add_faces(st, [(0, 2, 5, 3), (2, 1, 4, 5)], mat_roof)


def _equestrian_st_george(m, cx, cy, z0, mat_stone, lod):
    """Pinsel's iconic equestrian statue of St George slaying the dragon atop the main front."""
    # Pedestal & rearing horse body + rider + raised spear/dragon mass (facing +X)
    _box(m, cx - 1.1, cx + 1.1, cy - 1.0, cy + 1.0, z0, z0 + 1.0, mat_stone)
    # Rearing horse torso & legs
    m.beam((cx - 0.55, cy, z0 + 1.0), (cx + 0.55, cy, z0 + 2.55), 0.68, mat_stone, depth=0.58, sides=6)
    m.beam((cx + 0.45, cy, z0 + 2.45), (cx + 0.90, cy, z0 + 3.25), 0.36, mat_stone, sides=6, end_width=0.22)
    m.beam((cx - 0.55, cy - 0.22, z0 + 1.0), (cx - 0.35, cy - 0.22, z0 + 1.95), 0.22, mat_stone, sides=5)
    m.beam((cx - 0.55, cy + 0.22, z0 + 1.0), (cx - 0.35, cy + 0.22, z0 + 1.95), 0.22, mat_stone, sides=5)
    m.beam((cx + 0.45, cy - 0.22, z0 + 2.1), (cx + 0.95, cy - 0.25, z0 + 1.7), 0.20, mat_stone, sides=5)
    m.beam((cx + 0.45, cy + 0.22, z0 + 2.1), (cx + 0.95, cy + 0.25, z0 + 1.7), 0.20, mat_stone, sides=5)
    # St George rider torso, head, billowing cloak & lance thrusting downward at the dragon
    m.beam((cx - 0.05, cy, z0 + 2.2), (cx - 0.05, cy, z0 + 3.75), 0.48, mat_stone, sides=6, end_width=0.30)
    m.beam((cx - 0.05, cy, z0 + 3.75), (cx + 0.05, cy, z0 + 4.30), 0.32, mat_stone, sides=6, end_width=0.22)
    if lod < 2:
        # Dragon beneath hooves & diagonal spear
        m.beam((cx + 0.1, cy - 0.45, z0 + 1.05), (cx + 0.9, cy + 0.45, z0 + 1.35), 0.36, mat_stone, sides=5)
        m.beam((cx - 0.4, cy + 0.3, z0 + 4.1), (cx + 1.05, cy - 0.2, z0 + 1.2), 0.10, mat_stone, sides=4)


def _window_x(m, x_face, y, width, z0, z1, white, glass, *, dirn=1, arch=True,
              pediment=None, lod=0):
    """Framed arched window in a wall whose face normal is +/- X."""
    _box(m, x_face + dirn * 0.02, x_face + dirn * 0.18, y - width * 0.5,
         y + width * 0.5, z0, z1, glass)
    _box(m, x_face + dirn * 0.05, x_face + dirn * 0.30, y - width * 0.5 - 0.24,
         y - width * 0.5, z0 - 0.20, z1 + 0.20, white)
    _box(m, x_face + dirn * 0.05, x_face + dirn * 0.30, y + width * 0.5,
         y + width * 0.5 + 0.24, z0 - 0.20, z1 + 0.20, white)
    _box(m, x_face + dirn * 0.05, x_face + dirn * 0.34, y - width * 0.5 - 0.34,
         y + width * 0.5 + 0.34, z0 - 0.22, z0, white)
    _box(m, x_face + dirn * 0.05, x_face + dirn * 0.34, y - width * 0.5 - 0.34,
         y + width * 0.5 + 0.34, z1, z1 + 0.24, white)
    # stone mullion and transom
    _box(m, x_face + dirn * 0.10, x_face + dirn * 0.24, y - 0.07, y + 0.07,
         z0, z1, white)
    _box(m, x_face + dirn * 0.10, x_face + dirn * 0.24, y - width * 0.45,
         y + width * 0.45, z0 + 0.55 * (z1 - z0) - 0.07,
         z0 + 0.55 * (z1 - z0) + 0.07, white)
    if width > 1.8:
        for mull in (-0.30, 0.30):
            _box(m, x_face + dirn * 0.10, x_face + dirn * 0.24, y + mull * width - 0.05,
                 y + mull * width + 0.05, z0, z1, white)
    if arch:
        apex = z1 + width * 0.55
        _box(m, x_face + dirn * 0.08, x_face + dirn * 0.32, y - 0.16, y + 0.16,
             z1, apex, white)
        for sgn in (-1, 1):
            m.beam((x_face + dirn * 0.22, y + sgn * width * 0.5, z1),
                   (x_face + dirn * 0.24, y, apex), 0.26, white, depth=0.24, sides=4)
    if lod == 0:
        # keystone
        _box(m, x_face + dirn * 0.10, x_face + dirn * 0.40, y - 0.22, y + 0.22,
             z1 + width * 0.40, z1 + width * 0.72, white)
    if pediment == "broken":
        span = width * 0.5 + 0.65
        _box(m, x_face + dirn * 0.06, x_face + dirn * 0.38, y - span, y - 0.42,
             z1 + 0.35, z1 + 0.60, white)
        _box(m, x_face + dirn * 0.06, x_face + dirn * 0.38, y + 0.42, y + span,
             z1 + 0.35, z1 + 0.60, white)
        m.beam((x_face + dirn * 0.22, y - span, z1 + 0.58),
               (x_face + dirn * 0.22, y - 0.42, z1 + 1.45), 0.30, white,
               depth=0.26, sides=4)
        m.beam((x_face + dirn * 0.22, y + span, z1 + 0.58),
               (x_face + dirn * 0.22, y + 0.42, z1 + 1.45), 0.30, white,
               depth=0.26, sides=4)
        _urn(m, x_face + dirn * 0.18, y, z1 + 1.45, 0.55, white, lod)
    elif pediment == "segment":
        span = width * 0.5 + 0.55
        for sgn in (-1, 1):
            m.beam((x_face + dirn * 0.22, y + sgn * span, z1 + 0.55),
                   (x_face + dirn * 0.22, y, z1 + 1.25), 0.28, white,
                   depth=0.24, sides=4)


def _window_y(m, y_face, x, width, z0, z1, white, glass, *, dirn=1, arch=True,
              pediment=None, lod=0):
    _box(m, x - width * 0.5, x + width * 0.5, y_face + dirn * 0.02,
         y_face + dirn * 0.18, z0, z1, glass)
    _box(m, x - width * 0.5 - 0.24, x - width * 0.5, y_face + dirn * 0.05,
         y_face + dirn * 0.30, z0 - 0.20, z1 + 0.20, white)
    _box(m, x + width * 0.5, x + width * 0.5 + 0.24, y_face + dirn * 0.05,
         y_face + dirn * 0.30, z0 - 0.20, z1 + 0.20, white)
    _box(m, x - width * 0.5 - 0.34, x + width * 0.5 + 0.34, y_face + dirn * 0.05,
         y_face + dirn * 0.34, z0 - 0.22, z0, white)
    _box(m, x - width * 0.5 - 0.34, x + width * 0.5 + 0.34, y_face + dirn * 0.05,
         y_face + dirn * 0.34, z1, z1 + 0.24, white)
    _box(m, x - 0.07, x + 0.07, y_face + dirn * 0.10, y_face + dirn * 0.24,
         z0, z1, white)
    _box(m, x - width * 0.45, x + width * 0.45, y_face + dirn * 0.10,
         y_face + dirn * 0.24, z0 + 0.55 * (z1 - z0) - 0.07,
         z0 + 0.55 * (z1 - z0) + 0.07, white)
    if width > 1.8:
        for mull in (-0.30, 0.30):
            _box(m, x + mull * width - 0.05, x + mull * width + 0.05,
                 y_face + dirn * 0.10, y_face + dirn * 0.24, z0, z1, white)
    if arch:
        apex = z1 + width * 0.55
        _box(m, x - 0.16, x + 0.16, y_face + dirn * 0.08, y_face + dirn * 0.32,
             z1, apex, white)
        for sgn in (-1, 1):
            m.beam((x + sgn * width * 0.5, y_face + dirn * 0.22, z1),
                   (x, y_face + dirn * 0.24, apex), 0.26, white, depth=0.24, sides=4)
    if lod == 0:
        _box(m, x - 0.22, x + 0.22, y_face + dirn * 0.10, y_face + dirn * 0.40,
             z1 + width * 0.40, z1 + width * 0.72, white)
    if pediment == "broken":
        span = width * 0.5 + 0.65
        _box(m, x - span, x - 0.42, y_face + dirn * 0.06, y_face + dirn * 0.38,
             z1 + 0.35, z1 + 0.60, white)
        _box(m, x + 0.42, x + span, y_face + dirn * 0.06, y_face + dirn * 0.38,
             z1 + 0.35, z1 + 0.60, white)
        m.beam((x - span, y_face + dirn * 0.22, z1 + 0.58),
               (x - 0.42, y_face + dirn * 0.22, z1 + 1.45), 0.30, white,
               depth=0.26, sides=4)
        m.beam((x + span, y_face + dirn * 0.22, z1 + 0.58),
               (x + 0.42, y_face + dirn * 0.22, z1 + 1.45), 0.30, white,
               depth=0.26, sides=4)
        _urn(m, x, y_face + dirn * 0.18, z1 + 1.45, 0.55, white, lod)


def _pilaster_x(m, x_face, y, z0, z1, white, *, dirn=1, width=0.55, lod=0):
    _box(m, x_face + dirn * 0.02, x_face + dirn * 0.34, y - width * 0.5,
         y + width * 0.5, z0, z1, white)
    _box(m, x_face + dirn * 0.02, x_face + dirn * 0.46, y - width * 0.65,
         y + width * 0.65, z0, z0 + 0.30, white)
    _box(m, x_face + dirn * 0.02, x_face + dirn * 0.48, y - width * 0.72,
         y + width * 0.72, z1 - 0.32, z1, white)
    if lod == 0:
        for k in range(3):
            _box(m, x_face + dirn * 0.32, x_face + dirn * 0.40, y - width * 0.42,
                 y + width * 0.42, z0 + 0.55 + 1.2 * k, z0 + 0.66 + 1.2 * k, white)


def _pilaster_y(m, y_face, x, z0, z1, white, *, dirn=1, width=0.55, lod=0):
    _box(m, x - width * 0.5, x + width * 0.5, y_face + dirn * 0.02,
         y_face + dirn * 0.34, z0, z1, white)
    _box(m, x - width * 0.65, x + width * 0.65, y_face + dirn * 0.02,
         y_face + dirn * 0.46, z0, z0 + 0.30, white)
    _box(m, x - width * 0.72, x + width * 0.72, y_face + dirn * 0.02,
         y_face + dirn * 0.48, z1 - 0.32, z1, white)


def _balustrade_x(m, x0, x1, y, z, white, *, count=10, height=1.0, depth=0.24):
    _box(m, x0, x1, y - depth, y + depth, z, z + 0.16, white)
    _box(m, x0, x1, y - depth, y + depth, z + height - 0.16, z + height, white)
    for i in range(count):
        x = x0 + (x1 - x0) * (i + 0.5) / count
        _box(m, x - 0.075, x + 0.075, y - 0.08, y + 0.08, z + 0.16,
             z + height - 0.16, white)


def _balustrade_y(m, y0, y1, x, z, white, *, count=10, height=1.0, depth=0.24):
    _box(m, x - depth, x + depth, y0, y1, z, z + 0.16, white)
    _box(m, x - depth, x + depth, y0, y1, z + height - 0.16, z + height, white)
    for i in range(count):
        y = y0 + (y1 - y0) * (i + 0.5) / count
        _box(m, x - 0.08, x + 0.08, y - 0.075, y + 0.075, z + 0.16,
             z + height - 0.16, white)


def _stairs(m, x_in, x_out, y_half, z_top, white, plinth, lod):
    """Double-branch ceremonial stair with balustrades, newels and lantern urns."""
    # landing against the facade
    _box(m, x_in, x_out, -2.2, 2.2, BASE, z_top, plinth)
    _box(m, x_in, x_out, -2.2, 2.2, z_top, z_top + 0.12, white)
    # two descending flights along +/-Y
    n = 8
    for sgn in (-1, 1):
        for k in range(n):
            t0 = k / n
            t1 = (k + 1) / n
            y0 = sgn * (2.2 + (y_half - 2.2) * t0)
            y1 = sgn * (2.2 + (y_half - 2.2) * t1)
            z = z_top * (1.0 - t1)
            _box(m, x_in, x_out, min(y0, y1), max(y0, y1), BASE, z, plinth)
            _box(m, x_in, x_out, min(y0, y1), max(y0, y1), z - 0.10, z, white)
        # outer balustrade descending with the flight
        for k in range(n):
            t0 = k / n
            t1 = (k + 1) / n
            y0 = sgn * (2.2 + (y_half - 2.2) * t0)
            y1 = sgn * (2.2 + (y_half - 2.2) * t1)
            z = z_top * (1.0 - t1)
            _box(m, x_out - 0.35, x_out, min(y0, y1), max(y0, y1),
                 z, z + 0.22, white)
            if lod == 0:
                _box(m, x_out - 0.30, x_out - 0.05, min(y0, y1) + 0.05,
                     max(y0, y1) - 0.05, z + 0.22, z + 0.75, white)
                _box(m, x_out - 0.30, x_out - 0.05, min(y0, y1) + 0.05,
                     max(y0, y1) - 0.05, z + 0.75, z + 0.86, white)
    # newel posts and lamp urns at the foot of both flights
    for sgn in (-1, 1):
        y = sgn * (y_half - 0.35)
        _box(m, x_in - 0.15, x_out, y - 0.35, y + 0.35, BASE, 1.35, white)
        _box(m, x_in - 0.30, x_out, y - 0.48, y + 0.48, 1.20, 1.55, white)
        if lod < 2:
            _urn(m, 0.5 * (x_in + x_out), y, 1.55, 0.95, white, lod)
    # cheek walls flanking the landing
    for sgn in (-1, 1):
        _box(m, x_in, x_out, sgn * 2.2 - 0.28, sgn * 2.2 + 0.28, z_top,
             z_top + 1.0, white)


def build(m, lod):
    # Authentic St George's Cathedral palette (st_george/ref_01.jpg, ref_02.jpg):
    # Warm pale Baroque yellow-ochre walls, crisp off-white Corinthian pilasters &
    # weathered limestone Rococo sculptures/urns, dark charcoal-slate metal dome
    # and roofs, gilded lantern domelet and cross.  Plaster/stone albedo is capped
    # at <= 0.43 linear RGB so Roman noon sunlight never clips.
    plinth = material("Hillside limestone plinth", (0.340, 0.320, 0.280), 0.94)
    ochre = material("St George Rococo yellow-ochre", (0.420, 0.365, 0.190), 0.85)
    ochre_light = material("St George sunlit ochre", (0.428, 0.390, 0.235), 0.84)
    ochre_dark = material("St George weathered ochre", (0.338, 0.284, 0.158), 0.87)
    white = material("St George cream-white trim", (0.425, 0.412, 0.375), 0.80)
    white_shade = material("St George shaded white trim", (0.355, 0.342, 0.310), 0.83)
    statue_stone = material("Carved sandstone statues", (0.412, 0.388, 0.338), 0.88)
    roof_slate = material("Weathered slate-grey iron roof", (0.200, 0.220, 0.240), 0.64, 0.22)
    roof_light = material("Weathered iron roof standing seams", (0.268, 0.286, 0.300), 0.62, 0.20)
    dome_dark = material("Dark ribbed Baroque dome", (0.140, 0.160, 0.180), 0.56, 0.26)
    gold = material("Gilded lantern cap and cross", (0.430, 0.340, 0.110), 0.32, 0.72)
    void = material("Cathedral arched glazing", (0.045, 0.045, 0.048), 0.46, 0.12, double_sided=True)

    z_terrace = 2.6   # Raised stone podium level above main entrance stairs
    z_eave = 19.2     # Main church entablature height

    # ------------------------------------------------------------------
    # 1. STONE PODIUM & GREEK-CROSS BAROQUE CATHEDRAL BODY (way/165546187)
    # ------------------------------------------------------------------
    # Central transept/nave cross core: x = -13.0..+12.2, y = -12.45..+12.45
    _box(m, -13.1, 12.2, -12.48, 12.48, BASE, z_terrace, plinth)
    _box(m, -13.0, 12.1, -12.40, 12.40, z_terrace, z_eave, ochre)
    # West sanctuary/altar arm (-X): x = -21.8..-13.0, y = -6.95..+6.95
    _box(m, -21.82, -12.8, -6.96, 6.96, BASE, z_terrace, plinth)
    _box(m, -21.75, -12.8, -6.90, 6.90, z_terrace, z_eave, ochre)
    # East entrance narthex & soaring Rococo main facade (+X): x = +12.0..+18.4, y = -6.95..+6.95
    _box(m, 11.8, 18.5, -6.96, 6.96, BASE, z_terrace, plinth)
    _box(m, 11.8, 18.3, -6.90, 6.90, z_terrace, z_eave, ochre)

    # moulded plinth band and weathered foot course around the podium
    for x0, x1, y0, y1 in ((-13.14, 12.24, -12.52, 12.52),
                           (-21.86, -12.76, -7.00, 7.00),
                           (11.76, 18.54, -7.00, 7.00)):
        _box(m, x0, x1, y0, y1, z_terrace - 0.55, z_terrace - 0.02, white_shade)
        _box(m, x0 - 0.08, x1 + 0.08, y0 - 0.08, y1 + 0.08,
             z_terrace - 0.30, z_terrace - 0.05, plinth)

    # Grand double-branch ceremonial Baroque entrance staircase on +X (x = 18.3..21.82)
    _stairs(m, 18.3, 21.82, 6.95, z_terrace, white, plinth, lod)

    # Bold projecting white Baroque entablature around the entire Greek cross
    _box(m, -13.4, 12.5, -12.8, 12.8, z_eave - 1.2, z_eave + 0.35, white)
    _box(m, -22.1, -12.6, -7.3, 7.3, z_eave - 1.2, z_eave + 0.35, white)
    _box(m, 11.6, 18.7, -7.3, 7.3, z_eave - 1.2, z_eave + 0.35, white)
    if lod == 0:
        # dentil course under the core cornice (only where the cornice exists)
        for i in range(22):
            x = -13.20 + 25.4 * (i + 0.5) / 22
            _box(m, x - 0.22, x + 0.22, -12.84, -12.72, z_eave - 1.31,
                 z_eave - 1.10, white_shade)
            _box(m, x - 0.22, x + 0.22, 12.72, 12.84, z_eave - 1.31,
                 z_eave - 1.10, white_shade)

    # Separate pitched dark slate-grey roofs over the four cross arms
    _gable_roof(m, -21.9, 18.4, -7.1, 7.1, z_eave + 0.3, z_eave + 3.8, roof_slate, white, along_x=True)
    _gable_roof(m, -7.4,  7.4, -12.6, 12.6, z_eave + 0.3, z_eave + 3.8, roof_slate, white, along_x=False)
    if lod == 0:
        # ridge cresting on both long roofs (seams follow the ridge only)
        _box(m, -21.9, 18.4, -0.10, 0.10, z_eave + 3.8, z_eave + 4.05, roof_light)
        _box(m, -0.10, 0.10, -12.6, 12.6, z_eave + 3.8, z_eave + 4.05, roof_light)
    # Lower corner chapels nestled in the 4 inner corners of the cross (z = z_terrace..16.5 m)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            cx_c = -0.4 + sx * 9.8
            cy_c = sy * 9.5
            _box(m, cx_c - 2.6, cx_c + 2.6, cy_c - 2.5, cy_c + 2.5, z_eave - 2.8, z_eave - 0.6, roof_slate)
            if lod == 0:
                _box(m, cx_c - 2.8, cx_c + 2.8, cy_c - 2.7, cy_c + 2.7,
                     z_eave - 3.0, z_eave - 2.8, white_shade)

    # ------------------------------------------------------------------
    # 2. SOARING ROCOCO MAIN FACADE (+X = +18.3), PINSEL'S ST GEORGE & SAINTS
    #    Directly matches st_george/ref_01.jpg and ref_02.jpg!
    # ------------------------------------------------------------------
    # Tall tiered Baroque-Rococo attic wall rising above the east front (z = 19.2..26.5 m)
    _box(m, 16.5, 18.5, -7.1, 7.1, z_eave, 23.0, ochre)
    _box(m, 16.3, 18.7, -7.3, 7.3, 22.6, 23.3, white)
    _box(m, 16.6, 18.4, -3.6, 3.6, 23.0, 26.8, ochre_light)
    _box(m, 16.4, 18.6, -4.0, 4.0, 26.4, 27.1, white)
    # Corner flanking Rococo piers on the facade attic
    for sy in (-1.0, 1.0):
        _box(m, 16.2, 18.8, sy * 5.8 - 1.3, sy * 5.8 + 1.3, z_eave, 23.8, white)
        _urn(m, 17.5, sy * 6.5, 23.8, 1.05, statue_stone, lod)
        _urn(m, 17.5, sy * 5.0, 23.8, 0.95, statue_stone, lod)
        if lod == 0:
            _box(m, 16.0, 16.3, sy * 5.8 - 1.55, sy * 5.8 + 1.55, z_eave + 0.3,
                 23.6, white_shade)
    if lod < 2:
        # paired Corinthian pilasters on the main facade and attic
        for py in (-6.6, -5.2, -2.5, 2.5, 5.2, 6.6):
            _pilaster_x(m, 18.3, py, z_terrace, z_eave - 1.2, white, lod=lod)
        for py in (-3.4, 3.4):
            _pilaster_x(m, 18.5, py, z_eave, 23.0, white, lod=lod)
        # portal with nested archivolts and recessed void
        _box(m, 18.30, 18.52, -1.75, 1.75, z_terrace, z_terrace + 5.4, void)
        for k, half in enumerate((1.95, 2.35)):
            _box(m, 18.30 + 0.10 * k, 18.52 + 0.16 * k, -half, -1.75,
                 z_terrace, z_terrace + 4.0, white)
            _box(m, 18.30 + 0.10 * k, 18.52 + 0.16 * k, 1.75, half,
                 z_terrace, z_terrace + 4.0, white)
            m.beam((18.40 + 0.12 * k, -half, z_terrace + 4.0),
                   (18.40 + 0.12 * k, 0.0, z_terrace + 4.0 + half), 0.28,
                   white, depth=0.24, sides=4)
            m.beam((18.40 + 0.12 * k, half, z_terrace + 4.0),
                   (18.40 + 0.12 * k, 0.0, z_terrace + 4.0 + half), 0.28,
                   white, depth=0.24, sides=4)
        # large upper window and oculus above the portal
        _window_x(m, 18.3, 0.0, 2.5, z_terrace + 7.4, z_terrace + 12.8,
                  white, void, dirn=1, arch=True, pediment="broken", lod=lod)
        _window_x(m, 18.4, 0.0, 1.5, z_eave + 0.7, z_eave + 2.4,
                  white, void, dirn=1, arch=False, lod=lod)
        # two flanking niches with statues
        for sy in (-1.0, 1.0):
            _box(m, 18.3, 18.45, sy * 3.7 - 0.7, sy * 3.7 + 0.7,
                 z_terrace + 3.0, z_terrace + 8.4, void)
            _box(m, 18.3, 18.52, sy * 3.7 - 0.95, sy * 3.7 + 0.95,
                 z_terrace + 2.7, z_terrace + 3.0, white)
            def _f_front(u, z, p=0.0, y0=sy * 4.6):
                return (18.6 + p, y0 + u, z)
            figure(m, _f_front, 0.0, 19.4, 3.1, statue_stone, lod, pose=0 if sy < 0 else 1)
    if lod < 2:
        # sweeping attic balustrade across the east front
        _balustrade_y(m, -6.9, 6.9, 18.4, 23.35, white, count=8, height=0.9, depth=0.16)
    # Crowning Pinsel equestrian statue of St George slaying the dragon (z = 27.1..31.6 m!)
    _equestrian_st_george(m, 17.5, 0.0, 27.1, statue_stone, lod)

    # West, North & South Rococo scrolled gables + stone urns (ref_01.jpg!)
    for sy in (-1.0, 1.0):
        yf = sy * 12.4
        _box(m, -6.5, 6.0, yf - 0.55, yf + 0.55, z_eave, 22.4, ochre)
        _box(m, -6.8, 6.3, yf - 0.70, yf + 0.70, 22.1, 22.7, white)
        _box(m, -3.2, 2.8, yf - 0.50, yf + 0.50, 22.7, 25.0, ochre_light)
        _urn(m, -0.2, yf, 25.0, 1.05, statue_stone, lod)
        for ux in (-5.6, 5.2):
            _urn(m, ux, yf, 22.7, 0.95, statue_stone, lod)
        if lod < 2:
            # paired pilasters and two arched windows on each transept gable
            for px in (-5.6, -2.8, 2.4, 5.2, 7.6):
                _pilaster_y(m, yf, px, z_terrace, z_eave - 1.2, white, dirn=sy, lod=lod)
            for wx in (-4.2, 0.0, 4.4):
                _window_y(m, yf, wx, 1.6, z_terrace + 5.5, z_terrace + 11.8,
                          white, void, dirn=sy, arch=True, lod=lod)
    # West (-X = -21.75) gable + urns
    _box(m, -21.9, -20.8, -6.8, 6.8, z_eave, 22.2, ochre)
    _box(m, -22.1, -20.7, -7.0, 7.0, 21.9, 22.5, white)
    _urn(m, -21.4,  0.0, 22.5, 1.10, statue_stone, lod)
    _urn(m, -21.4, -6.2, 22.5, 0.95, statue_stone, lod)
    _urn(m, -21.4,  6.2, 22.5, 0.95, statue_stone, lod)
    if lod < 2:
        for py in (-6.5, -3.2, 3.2, 6.5):
            _pilaster_x(m, -21.75, py, z_terrace, z_eave - 1.2, white, dirn=-1, lod=lod)
        _window_x(m, -21.75, 0.0, 2.2, z_terrace + 6.0, z_terrace + 12.5,
                  white, void, dirn=-1, arch=True, pediment="broken", lod=lod)
        _balustrade_y(m, -6.9, 6.9, -21.5, 22.5, white, count=8, height=0.85, depth=0.16)

    # Side-wall windows, corner quoins and roof-line balustrade on the cross arms
    if lod < 2:
        for sy in (-1.0, 1.0):
            for wx in (-19.5, -15.0):
                _window_y(m, sy * 6.90, wx, 1.35, z_terrace + 4.8, z_terrace + 11.4,
                          white, void, dirn=sy, arch=True, lod=lod)
            for wx in (14.6, 16.8):
                _window_y(m, sy * 6.90, wx, 1.25, z_terrace + 4.8, z_terrace + 11.4,
                          white, void, dirn=sy, arch=True, lod=lod)
        # corner quoins on the Greek-cross re-entrant corners
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                _box(m, sx * 12.35 - 0.28, sx * 12.35 + 0.28,
                     sy * 6.95 - 0.28, sy * 6.95 + 0.28,
                     z_terrace, z_eave, white_shade)
        # swept balustrade on the cross-arm parapets
        _balustrade_x(m, -13.0, 12.2, -12.8, z_eave + 0.35, white,
                      count=14, height=0.92, depth=0.16)
        _balustrade_x(m, -13.0, 12.2, 12.8, z_eave + 0.35, white,
                      count=14, height=0.92, depth=0.16)
        _balustrade_y(m, -6.8, 6.8, -21.85, z_eave + 0.35, white,
                      count=10, height=0.92, depth=0.16)
    # roof dormers on the long south/north slopes
    if lod == 0:
        for wx in (-16.0, -9.0, -2.0, 5.0, 11.0):
            for sy in (-1.0, 1.0):
                _dormer_y(m, wx, sy * 4.4, z_eave + 1.2, white, void, sy)
        # cross finials on the gable apices
        for wx in (-13.4, 12.0):
            _box(m, wx - 0.18, wx + 0.18, -0.18, 0.18, z_eave + 4.0, z_eave + 4.7, white)
            _box(m, wx - 0.65, wx + 0.65, -0.10, 0.10, z_eave + 4.55, z_eave + 4.75, white)
        # corner urns on the cross-arm parapets
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                _urn(m, sx * 12.2, sy * 6.8, z_eave + 0.35, 0.75, statue_stone, lod)

    # ------------------------------------------------------------------
    # 3. TALL CHAMFERED BAROQUE DRUM, DARK RIBBED DOME, LANTERN & CROSS (20..46 m)
    #    Matches st_george/ref_01.jpg and ref_02.jpg
    # ------------------------------------------------------------------
    dcx, dcy = -0.3, 0.0
    z_dr0, z_dr1 = z_eave + 0.5, 31.2   # tall monumental Baroque drum (11.5 m high!)
    dhx, dhy, dch = 7.4, 6.8, 2.2
    _chamfer_prism(m, dcx, dcy, dhx + 0.4, dhy + 0.4, dch, z_dr0, z_dr0 + 1.5, white)
    _chamfer_prism(m, dcx, dcy, dhx, dhy, dch, z_dr0 + 1.5, z_dr1 - 1.0, ochre)
    # Bold projecting Baroque drum cornice + parapet balustrade
    _chamfer_prism(m, dcx, dcy, dhx + 0.65, dhy + 0.65, dch + 0.1, z_dr1 - 1.0, z_dr1 + 0.25, white)
    _chamfer_prism(m, dcx, dcy, dhx + 0.35, dhy + 0.35, dch, z_dr1 + 0.25, z_dr1 + 1.15, white)

    # Drum paired white pilasters, tall arched windows, and crowning ring of 8 stone urns!
    if lod < 2:
        for sy in (-1.0, 1.0):
            yf = dcy + sy * dhy
            _box(m, dcx - 1.35, dcx + 1.35, yf - 0.1, yf + sy * 0.20, z_dr0 + 3.2, z_dr1 - 2.4, void)
            for px in (-4.4, -2.5, 2.5, 4.4):
                _box(m, dcx + px - 0.32, dcx + px + 0.32, yf - 0.1, yf + sy * 0.34, z_dr0 + 1.5, z_dr1 - 1.0, white)
                _box(m, dcx + px - 0.42, dcx + px + 0.42, yf - 0.10, yf + sy * 0.42,
                     z_dr0 + 1.5, z_dr0 + 1.85, white)
                _box(m, dcx + px - 0.45, dcx + px + 0.45, yf - 0.10, yf + sy * 0.44,
                     z_dr1 - 1.35, z_dr1 - 1.06, white)
            # window arch head and keystone
            m.beam((dcx - 1.35, yf + sy * 0.28, z_dr1 - 2.4),
                   (dcx, yf + sy * 0.30, z_dr1 - 1.3), 0.26, white_shade, depth=0.22, sides=4)
            m.beam((dcx + 1.35, yf + sy * 0.28, z_dr1 - 2.4),
                   (dcx, yf + sy * 0.30, z_dr1 - 1.3), 0.26, white_shade, depth=0.22, sides=4)
        # chamfer faces get paired pilasters and a small oculus
        for sx in (-1.0, 1.0):
            xf = dcx + sx * dhx
            _box(m, xf - 0.1, xf + sx * 0.20, dcy - 1.35, dcy + 1.35, z_dr0 + 3.2, z_dr1 - 2.4, void)
            for py in (-3.8, -2.2, 2.2, 3.8):
                _box(m, xf - 0.1, xf + sx * 0.34, dcy + py - 0.32, dcy + py + 0.32, z_dr0 + 1.5, z_dr1 - 1.0, white)
            # circular oculus on the chamfer face
            _oculus(m, xf + sx * 0.20, dcy, z_dr0 + 6.6, 0.85, white, void,
                    axis="x", dirn=sx, segs=8 if lod == 0 else 6)
        # Ring of 8 carved stone urns + 4 oval lucarne dormers around the dome base (ref_01!)
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                _urn(m, dcx + sx * (dhx - 0.9), dcy + sy * (dhy - 0.9), z_dr1 + 1.15, 0.95, statue_stone, lod)
        for dx_l, dy_l in ((dhx - 0.4, 0), (-dhx + 0.4, 0), (0, dhy - 0.4), (0, -dhy + 0.4)):
            _box(m, dcx + dx_l - 0.8, dcx + dx_l + 0.8, dcy + dy_l - 0.8, dcy + dy_l + 0.8, z_dr1 + 0.9, z_dr1 + 3.2, white)
            _box(m, dcx + dx_l - 0.45, dcx + dx_l + 0.45, dcy + dy_l - 0.45, dcy + dy_l + 0.45, z_dr1 + 1.4, z_dr1 + 2.6, void)
            _urn(m, dcx + dx_l, dcy + dy_l, z_dr1 + 3.2, 0.55, statue_stone, lod)
        # four statues in drum-face niches
        if lod == 0:
            for x0, y0, pose in ((dcx, dcy + dhy + 0.18, 0),
                                 (dcx, dcy - dhy - 0.18, 1),
                                 (dcx + dhx + 0.18, dcy, 0),
                                 (dcx - dhx - 0.18, dcy, 1)):
                def _f_drum(u, z, p=0.0, x0=x0, y0=y0):
                    return (x0 + p, y0 + u, z)
                figure(m, _f_drum, 0.0, z_dr0 + 2.1, 2.3, statue_stone, lod, pose=pose)
        # balustrade between dome-base urns
        if lod == 0:
            _balustrade_x(m, dcx - dhx + 0.5, dcx + dhx - 0.5, dcy - dhy + 0.2,
                          z_dr1 + 1.15, white, count=10, height=0.75, depth=0.14)
            _balustrade_x(m, dcx - dhx + 0.5, dcx + dhx - 0.5, dcy + dhy - 0.2,
                          z_dr1 + 1.15, white, count=10, height=0.75, depth=0.14)

    # Dark slate-ribbed Baroque dome (z = 32.0..37.6 m)
    dome_segs = 24 if lod == 0 else (16 if lod == 1 else 10)
    dome_prof = [
        (32.0, 6.65),
        (33.2, 6.20),
        (34.6, 5.20),
        (35.9, 3.85),
        (37.0, 2.55),
        (37.7, 1.95),
    ]
    _lathe(m, dcx, dcy, dome_prof, dome_segs, dome_dark, sx=1.04, sy=0.96, smooth=True)
    if lod < 2:
        n_ribs = 20 if lod == 0 else 8
        for i in range(n_ribs):
            a = math.pi / n_ribs + math.tau * i / n_ribs
            ca, sa = math.cos(a), math.sin(a)
            pts = [(dcx + (r + 0.12) * 1.04 * ca, dcy + (r + 0.12) * 0.96 * sa, z) for z, r in dome_prof]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.20 if i % 2 == 0 else 0.12, white_shade, depth=0.16, sides=4)
        # small lucarne oculi around the dome base
        if lod == 0:
            for i in range(8):
                a = math.tau * i / 8
                px = dcx + 5.9 * 1.04 * math.cos(a)
                py = dcy + 5.9 * 0.96 * math.sin(a)
                _oculus(m, px, py, 33.4, 0.55, white, void, axis="y", dirn=1 if math.sin(a) > 0 else -1, segs=6)

    # White Baroque octagonal lantern (37.6..41.2 m) + gilded domelet + cross to 46.0 m
    _cyl(m, dcx, dcy, 2.15, 2.15, 37.6, 38.05, 8, white)
    _cyl(m, dcx, dcy, 1.85, 1.85, 38.05, 40.8, 8, void)
    for i in range(8):
        a = math.pi / 8.0 + math.tau * i / 8.0
        _cyl(m, dcx + 1.88 * math.cos(a), dcy + 1.88 * math.sin(a), 0.18, 0.18, 38.0, 40.9, 5, white)
        if lod == 0:
            _box(m, dcx + 1.88 * math.cos(a) - 0.12, dcx + 1.88 * math.cos(a) + 0.12,
                 dcy + 1.88 * math.sin(a) - 0.12, dcy + 1.88 * math.sin(a) + 0.12,
                 40.9, 41.15, white)
    _cyl(m, dcx, dcy, 2.25, 2.35, 40.8, 41.25, 8, white)
    # Gilded crown cupola + orb + cross (41.25..46.0 m)
    cap_prof = [
        (41.20, 2.00), (41.80, 1.88), (42.50, 1.25), (43.10, 0.55), (43.55, 0.16),
    ]
    _lathe(m, dcx, dcy, cap_prof, 14 if lod == 0 else 8, gold, smooth=True)
    m.beam((dcx, dcy, 43.4), (dcx, dcy, 46.0), 0.12, gold, sides=4)
    m.beam((dcx + 0.02, dcy, 45.05), (dcx + 0.70, dcy, 45.05), 0.10, gold, sides=4)
    m.beam((dcx - 0.02, dcy, 45.05), (dcx - 0.70, dcy, 45.05), 0.10, gold, sides=4)
    m.beam((dcx + 0.02, dcy, 45.55), (dcx + 0.36, dcy, 45.55), 0.08, gold, sides=4)
    m.beam((dcx - 0.02, dcy, 45.55), (dcx - 0.36, dcy, 45.55), 0.08, gold, sides=4)


def _dormer_y(m, x, y_face, z, white, glass, sy):
    """Gabled roof dormer with a small arched light and finial."""
    _box(m, x - 0.75, x + 0.75, y_face - 0.55, y_face + 0.55, z, z + 1.25, white)
    _box(m, x - 0.42, x + 0.42, y_face + sy * 0.50, y_face + sy * 0.62,
         z + 0.25, z + 0.95, glass)
    _box(m, x - 0.92, x + 0.92, y_face - 0.62, y_face + 0.62, z + 1.20, z + 1.38, white)
    _box(m, x - 0.12, x + 0.12, y_face - 0.12, y_face + 0.12, z + 1.38, z + 2.05, white)
    _box(m, x - 0.55, x + 0.55, y_face - 0.08, y_face + 0.08, z + 1.80, z + 1.94, white)


def _oculus(m, cx, cy, z, radius, ring_mat, dark_mat, *, axis="x", dirn=1, segs=8):
    """Small circular lucarne on a cardinal face (axis x or y)."""
    if axis == "x":
        def p(a, r):
            return (cx + dirn * (0.10 + 0.04 * (r > radius)), cy + r * math.cos(a),
                    z + r * math.sin(a))
    else:
        def p(a, r):
            return (cx + r * math.cos(a), cy + dirn * (0.10 + 0.04 * (r > radius)),
                    z + r * math.sin(a))
    disc = [p(math.tau * i / segs, radius * 0.72) for i in range(segs)]
    m.add(disc, [tuple(range(segs))], dark_mat)
    for i in range(segs):
        a0 = math.tau * i / segs
        a1 = math.tau * (i + 1) / segs
        lo = [p(a0, radius), p(a1, radius), p(a1, radius + 0.18), p(a0, radius + 0.18)]
        hi = []
        for q in lo:
            if axis == "x":
                hi.append((q[0] + dirn * 0.10, q[1], q[2]))
            else:
                hi.append((q[0], q[1] + dirn * 0.10, q[2]))
        m.prism(lo, hi, ring_mat)


if __name__ == "__main__":
    export("lviv-st-george-cathedral", SIZE, build, grade=(18.5, 0.0))
