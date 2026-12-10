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

Round 37 (wave 37A, model-only polish): the four-tier belfry gains the
rusticated whitewashed carriage-gateway arch with flanking paired Corinthian
pilasters, crisp stepped string cornices, embossed stucco pilasters, scrolled
cartouches and floral relief ribs over deeper turquoise plaster bays, deep
round-headed belfry archivolts with hung bronze bells, a faceted/ribbed gilded
pear cupola with an open arcaded lantern drum, and a solid -8.0 m foundation
skirt. Footprint, heading, pivot and 76.0 m apex are unchanged.

Wave 43U (model-only polish): the pale Ukrainian Baroque turquoise/blue-grey
plaster and warm white stucco are capped at <= 0.43 linear RGB (deep turquoise
0.405, warm white 0.428, patinated gilt 0.420); the four diminishing storeys
gain true pilaster pairs flanking every bay, projecting cornice mouldings with
a second dentil row, pedimented gablets and scrolled finials on each roof step,
steeper stepped archivolts with inner relief rings and balustraded bell-chamber
sills around the hung bronze bells, and a ribbed gilded lantern cupola with an
open arcade and collar. Footprint, heading, pivot, Grade point and 76.0 m apex
are unchanged.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 4 --python-exit-code 1 \
      --python tools/blender/landmarks/build_kyiv_st_sophia_bell_tower.py \
      -- game/assets/landmarks/kyiv-st-sophia-bell-tower.glb
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (22.792, 20.139)
BASE = -8.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    z0, z1 = min(z0, z1), max(z0, z1)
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


def _arch_band_y(m, y_face, sgn, xc, z0, z1, hw, band, depth, mat, lod):
    """Stepped voussoir band around a round-headed opening on a +/-Y face."""
    spring = z1 - hw * 0.9
    n = 10 if lod == 0 else (7 if lod == 1 else 5)
    yc = y_face + sgn * depth * 0.5
    # vertical jamb bands (solid, embedded into the wall)
    _box(m, xc - hw - band, xc - hw, y_face - 0.02, y_face + sgn * depth, z0, spring + 0.12, mat)
    _box(m, xc + hw, xc + hw + band, y_face - 0.02, y_face + sgn * depth, z0, spring + 0.12, mat)
    pts = [(xc + (hw + band * 0.5) * math.cos(math.pi * i / n),
            spring + ((z1 - spring) + band * 0.5) * math.sin(math.pi * i / n))
           for i in range(n + 1)]
    for a, b in zip(pts, pts[1:]):
        m.beam((a[0], yc, a[1]), (b[0], yc, b[1]), depth, mat, depth=band, sides=4)
    # keystone
    _box(m, xc - band * 0.45, xc + band * 0.45, y_face - 0.02, y_face + sgn * (depth + 0.08),
         z1 - 0.06, z1 + band * 1.1, mat)


def _arch_band_x(m, x_face, sgn, yc, z0, z1, hw, band, depth, mat, lod):
    """Stepped voussoir band around a round-headed opening on a +/-X face."""
    spring = z1 - hw * 0.9
    n = 10 if lod == 0 else (7 if lod == 1 else 5)
    xc = x_face + sgn * depth * 0.5
    _box(m, x_face - 0.02, x_face + sgn * depth, yc - hw - band, yc - hw, z0, spring + 0.12, mat)
    _box(m, x_face - 0.02, x_face + sgn * depth, yc + hw, yc + hw + band, z0, spring + 0.12, mat)
    pts = [(yc + (hw + band * 0.5) * math.cos(math.pi * i / n),
            spring + ((z1 - spring) + band * 0.5) * math.sin(math.pi * i / n))
           for i in range(n + 1)]
    for a, b in zip(pts, pts[1:]):
        m.beam((xc, a[0], a[1]), (xc, b[0], b[1]), depth, mat, depth=band, sides=4)
    _box(m, x_face - 0.02, x_face + sgn * (depth + 0.08), yc - band * 0.45, yc + band * 0.45,
         z1 - 0.06, z1 + band * 1.1, mat)


def _arched_void_y(m, y_face, sgn, xc, z0, z1, hw, mat_void, lod):
    """Tall dark arched opening on +/-Y face."""
    spring = z1 - hw * 0.9
    y_a, y_b = (y_face - 0.20, y_face + 0.16) if sgn > 0 else (y_face - 0.16, y_face + 0.20)
    _box(m, xc - hw, xc + hw, y_a, y_b, z0, spring, mat_void)
    n_arc = 10 if lod == 0 else (6 if lod == 1 else 4)
    yf_out = y_face + sgn * 0.17
    pts = [(xc - hw, yf_out, spring), (xc + hw, yf_out, spring)]
    for i in range(1, n_arc):
        a = math.pi * (i / n_arc)
        pts.append((xc + hw * math.cos(a), yf_out, spring + (z1 - spring) * math.sin(a)))
    face = tuple(range(len(pts))) if sgn < 0 else tuple(reversed(range(len(pts))))
    m.add(pts, [face], mat_void)


def _arched_void_x(m, x_face, sgn, yc, z0, z1, hw, mat_void, lod):
    """Tall dark arched opening on +/-X face."""
    spring = z1 - hw * 0.9
    x_a, x_b = (x_face - 0.20, x_face + 0.16) if sgn > 0 else (x_face - 0.16, x_face + 0.20)
    _box(m, x_a, x_b, yc - hw, yc + hw, z0, spring, mat_void)
    n_arc = 10 if lod == 0 else (6 if lod == 1 else 4)
    xf_out = x_face + sgn * 0.17
    pts = [(xf_out, yc - hw, spring), (xf_out, yc + hw, spring)]
    for i in range(1, n_arc):
        a = math.pi * (i / n_arc)
        pts.append((xf_out, yc + hw * math.cos(a), spring + (z1 - spring) * math.sin(a)))
    face = tuple(range(len(pts))) if sgn > 0 else tuple(reversed(range(len(pts))))
    m.add(pts, [face], mat_void)


def _bell(m, cx, cy, z_top, mat, segs):
    """Hung bronze bell silhouette, closed lathe body with a clapper."""
    profile = [
        (z_top - 1.36, 0.17), (z_top - 1.30, 0.58), (z_top - 1.19, 0.65),
        (z_top - 1.01, 0.58), (z_top - 0.75, 0.45), (z_top - 0.46, 0.29),
        (z_top - 0.20, 0.17), (z_top, 0.09),
    ]
    _lathe_ellip(m, cx, cy, profile, 1.0, 1.0, segs, mat, smooth=True)
    _lathe_ellip(m, cx, cy, [(z_top - 1.68, 0.05), (z_top - 1.51, 0.13),
                             (z_top - 1.30, 0.14)], 1.0, 1.0, max(6, segs // 2), mat)
    # thickened lip ring reads as a cast bell at distance
    _lathe_ellip(m, cx, cy, [(z_top - 1.32, 0.58), (z_top - 1.26, 0.68), (z_top - 1.19, 0.62)],
                 1.0, 1.0, segs, mat, smooth=True)


def _inner_arch_y(m, y_face, sgn, xc, z0, z1, hw, mat, lod):
    """Inner relief archivolt ring standing proud of the dark bell opening."""
    spring = z1 - hw * 0.9
    y0, y1 = y_face + sgn * 0.10, y_face + sgn * 0.19
    _box(m, xc - hw - 0.13, xc - hw, y0, y1, z0, spring, mat)
    _box(m, xc + hw, xc + hw + 0.13, y0, y1, z0, spring, mat)
    n = 8 if lod == 0 else 5
    for i in range(n + 1):
        a = math.pi * i / n
        px = xc + hw * math.cos(a)
        pz = spring + (z1 - spring) * math.sin(a)
        _box(m, px - 0.14, px + 0.14, y0, y1, pz - 0.14, pz + 0.14, mat)
    _box(m, xc - 0.16, xc + 0.16, y0, y1, z1 - 0.10, z1 + 0.22, mat)


def _inner_arch_x(m, x_face, sgn, yc, z0, z1, hw, mat, lod):
    """Inner relief archivolt ring standing proud of a +/-X bell opening."""
    spring = z1 - hw * 0.9
    x0, x1 = x_face + sgn * 0.10, x_face + sgn * 0.19
    _box(m, x0, x1, yc - hw - 0.13, yc - hw, z0, spring, mat)
    _box(m, x0, x1, yc + hw, yc + hw + 0.13, z0, spring, mat)
    n = 8 if lod == 0 else 5
    for i in range(n + 1):
        a = math.pi * i / n
        py = yc + hw * math.cos(a)
        pz = spring + (z1 - spring) * math.sin(a)
        _box(m, x0, x1, py - 0.14, py + 0.14, pz - 0.14, pz + 0.14, mat)
    _box(m, x0, x1, yc - 0.16, yc + 0.16, z1 - 0.10, z1 + 0.22, mat)


def _bell_sill_y(m, y_face, sgn, xc, z0, hw, white, shade, lod):
    """Balustraded sill across the foot of a bell-chamber opening."""
    _box(m, xc - hw, xc + hw, y_face - 0.02, y_face + sgn * 0.22, z0, z0 + 0.14, white)
    if lod != 0:
        return
    n = 4
    for k in range(1, n):
        px = xc - hw + 2 * hw * k / n
        _box(m, px - 0.075, px + 0.075, y_face - 0.01, y_face + sgn * 0.20,
             z0 + 0.14, z0 + 0.62, shade)
    _box(m, xc - hw * 0.92, xc + hw * 0.92, y_face - 0.01, y_face + sgn * 0.23,
         z0 + 0.62, z0 + 0.76, white)


def _bell_sill_x(m, x_face, sgn, yc, z0, hw, white, shade, lod):
    _box(m, x_face - 0.02, x_face + sgn * 0.22, yc - hw, yc + hw, z0, z0 + 0.14, white)
    if lod != 0:
        return
    n = 4
    for k in range(1, n):
        py = yc - hw + 2 * hw * k / n
        _box(m, x_face - 0.01, x_face + sgn * 0.20, py - 0.075, py + 0.075,
             z0 + 0.14, z0 + 0.62, shade)
    _box(m, x_face - 0.01, x_face + sgn * 0.23, yc - hw * 0.92, yc + hw * 0.92,
         z0 + 0.62, z0 + 0.76, white)


def _bell_bay_y(m, y_face, sgn, xc, z0, z1, hw, void, white, bronze, lod, shade):
    _arched_void_y(m, y_face, sgn, xc, z0, z1, hw, void, lod)
    _arch_band_y(m, y_face, sgn, xc, z0, z1, hw, 0.30, 0.30, white, lod)
    if lod == 0:
        _inner_arch_y(m, y_face, sgn, xc, z0, z1, hw, shade, lod)
    _bell_sill_y(m, y_face, sgn, xc, z0, hw, white, shade, lod)
    if lod < 2:
        z_bell = z1 - 0.72
        _bell(m, xc, y_face + sgn * 0.03, z_bell, bronze, 10 if lod == 0 else 8)
        # hanger bar and stirrup, both anchored into the archivolt head
        m.beam((xc, y_face + sgn * 0.10, z_bell + 0.02),
               (xc, y_face + sgn * 0.10, z1 - 0.02), 0.10, white, sides=4)
        m.beam((xc - hw * 0.8, y_face + sgn * 0.12, z1 - 0.20),
               (xc + hw * 0.8, y_face + sgn * 0.12, z1 - 0.20), 0.16, white, sides=4)


def _bell_bay_x(m, x_face, sgn, yc, z0, z1, hw, void, white, bronze, lod, shade):
    _arched_void_x(m, x_face, sgn, yc, z0, z1, hw, void, lod)
    _arch_band_x(m, x_face, sgn, yc, z0, z1, hw, 0.30, 0.30, white, lod)
    if lod == 0:
        _inner_arch_x(m, x_face, sgn, yc, z0, z1, hw, shade, lod)
    _bell_sill_x(m, x_face, sgn, yc, z0, hw, white, shade, lod)
    if lod < 2:
        z_bell = z1 - 0.72
        _bell(m, x_face + sgn * 0.03, yc, z_bell, bronze, 10 if lod == 0 else 8)
        m.beam((x_face + sgn * 0.10, yc, z_bell + 0.02),
               (x_face + sgn * 0.10, yc, z1 - 0.02), 0.10, white, sides=4)
        m.beam((x_face + sgn * 0.12, yc - hw * 0.8, z1 - 0.20),
               (x_face + sgn * 0.12, yc + hw * 0.8, z1 - 0.20), 0.16, white, sides=4)


def _pilaster_y(m, y_face, sgn, xc, z0, z1, width, depth, mat, cap):
    _box(m, xc - width * 0.5, xc + width * 0.5, y_face - 0.06, y_face + sgn * depth, z0, z1, mat)
    _box(m, xc - width * 0.68, xc + width * 0.68, y_face - 0.06,
         y_face + sgn * (depth + 0.10), z1 - 0.34, z1, cap)
    _box(m, xc - width * 0.64, xc + width * 0.64, y_face - 0.06,
         y_face + sgn * (depth + 0.08), z0, z0 + 0.30, cap)


def _pilaster_x(m, x_face, sgn, yc, z0, z1, width, depth, mat, cap):
    _box(m, x_face - 0.06, x_face + sgn * depth, yc - width * 0.5, yc + width * 0.5, z0, z1, mat)
    _box(m, x_face - 0.06, x_face + sgn * (depth + 0.10),
         yc - width * 0.68, yc + width * 0.68, z1 - 0.34, z1, cap)
    _box(m, x_face - 0.06, x_face + sgn * (depth + 0.08),
         yc - width * 0.64, yc + width * 0.64, z0, z0 + 0.30, cap)


def _cartouche_y(m, y_face, sgn, xc, z, white, turquoise):
    """Scrolled white stucco cartouche with a recessed turquoise centre."""
    w, h = 0.95, 1.35
    _box(m, xc - w * 0.5, xc + w * 0.5, y_face - 0.03, y_face + sgn * 0.15, z - h * 0.5, z + h * 0.5, white)
    _box(m, xc - w * 0.30, xc + w * 0.30, y_face - 0.03, y_face + sgn * 0.20,
         z - h * 0.28, z + h * 0.28, turquoise)
    for sz in (-1.0, 1.0):
        m.beam((xc - w * 0.44, y_face + sgn * 0.19, z + sz * h * 0.42),
               (xc + w * 0.44, y_face + sgn * 0.19, z + sz * h * 0.42),
               0.13, white, sides=4)
    # small scrolled ears
    for sx in (-1.0, 1.0):
        m.beam((xc + sx * w * 0.52, y_face + sgn * 0.16, z - h * 0.22),
               (xc + sx * w * 0.74, y_face + sgn * 0.16, z),
               0.11, white, sides=4)
        m.beam((xc + sx * w * 0.74, y_face + sgn * 0.16, z),
               (xc + sx * w * 0.50, y_face + sgn * 0.16, z + h * 0.22),
               0.11, white, sides=4)


def _relief_bay_y(m, y_face, sgn, xc, z0, z1, white):
    """Thin embossed floral/geometric relief ribs on a turquoise bay."""
    for k in range(3):
        x = xc + (k - 1) * 0.42
        m.beam((x, y_face + sgn * 0.12, z0 + 0.4),
               (x, y_face + sgn * 0.12, z1 - 0.4), 0.11, white, sides=4)
    for z in (z0 + 0.9, z1 - 0.9):
        m.beam((xc - 0.55, y_face + sgn * 0.12, z),
               (xc + 0.55, y_face + sgn * 0.12, z), 0.10, white, sides=4)


def _relief_bay_x(m, x_face, sgn, yc, z0, z1, white):
    for k in range(3):
        y = yc + (k - 1) * 0.42
        m.beam((x_face + sgn * 0.12, y, z0 + 0.4),
               (x_face + sgn * 0.12, y, z1 - 0.4), 0.11, white, sides=4)
    for z in (z0 + 0.9, z1 - 0.9):
        m.beam((x_face + sgn * 0.12, yc - 0.55, z),
               (x_face + sgn * 0.12, yc + 0.55, z), 0.10, white, sides=4)


def _gablet_y(m, y_face, sgn, xc, z0, hw, height, white, shade, lod, *, oculus=True):
    """Pedimented Baroque gablet proud of a +/-Y face (tympanum, raking cornice)."""
    _box(m, xc - hw, xc + hw, y_face - 0.04, y_face + sgn * 0.22, z0, z0 + 0.26, shade)
    _box(m, xc - hw * 0.74, xc + hw * 0.74, y_face - 0.04,
         y_face + sgn * 0.30, z0 + 0.26, z0 + 0.40, white)
    m.beam((xc - hw, y_face + sgn * 0.20, z0 + 0.34),
           (xc, y_face + sgn * 0.20, z0 + height), 0.20, white, depth=0.34, sides=4)
    m.beam((xc + hw, y_face + sgn * 0.20, z0 + 0.34),
           (xc, y_face + sgn * 0.20, z0 + height), 0.20, white, depth=0.34, sides=4)
    if oculus and lod == 0:
        _box(m, xc - 0.30, xc + 0.30, y_face - 0.05, y_face + sgn * 0.30,
             z0 + 0.52, z0 + 0.96, white)
        _box(m, xc - 0.18, xc + 0.18, y_face - 0.02, y_face + sgn * 0.34,
             z0 + 0.60, z0 + 0.88, shade)


def _gablet_x(m, x_face, sgn, yc, z0, hw, height, white, shade, lod, *, oculus=True):
    """Pedimented Baroque gablet proud of a +/-X face."""
    _box(m, x_face - 0.04, x_face + sgn * 0.22, yc - hw, yc + hw, z0, z0 + 0.26, shade)
    _box(m, x_face - 0.04, x_face + sgn * 0.30, yc - hw * 0.74, yc + hw * 0.74,
         z0 + 0.26, z0 + 0.40, white)
    m.beam((x_face + sgn * 0.20, yc - hw, z0 + 0.34),
           (x_face + sgn * 0.20, yc, z0 + height), 0.20, white, depth=0.34, sides=4)
    m.beam((x_face + sgn * 0.20, yc + hw, z0 + 0.34),
           (x_face + sgn * 0.20, yc, z0 + height), 0.20, white, depth=0.34, sides=4)
    if oculus and lod == 0:
        _box(m, x_face - 0.05, x_face + sgn * 0.30, yc - 0.30, yc + 0.30,
             z0 + 0.52, z0 + 0.96, white)
        _box(m, x_face - 0.02, x_face + sgn * 0.34, yc - 0.18, yc + 0.18,
             z0 + 0.60, z0 + 0.88, shade)


def _finial(m, cx, cy, z0, z1, gold, gold_rib):
    """Small gilded Baroque obelisk finial on a cornice corner."""
    _box(m, cx - 0.25, cx + 0.25, cy - 0.25, cy + 0.25, z0, z0 + 0.30, gold_rib)
    _oct_prism(m, cx, cy, 0.20, 0.05, z0 + 0.30, z1, gold, 6)
    _oct_prism(m, cx, cy, 0.12, 0.12, z0 + 0.22, z0 + 0.34, gold_rib, 6)


def _paired_pilaster_y(m, y_face, sgn, xc, z0, z1, width, depth, mat, cap, gap=0.34):
    for off in (-gap, gap):
        _pilaster_y(m, y_face, sgn, xc + off, z0, z1, width, depth, mat, cap)


def _paired_pilaster_x(m, x_face, sgn, yc, z0, z1, width, depth, mat, cap, gap=0.34):
    for off in (-gap, gap):
        _pilaster_x(m, x_face, sgn, yc + off, z0, z1, width, depth, mat, cap)


def _dentils(m, hx, hy, z, white, lod, ch=0.0):
    if lod != 0:
        return
    step = 0.82
    x = -hx + 0.6
    while x <= hx - 0.5:
        for sgn, yf in ((1.0, hy), (-1.0, -hy)):
            _box(m, x - 0.16, x + 0.16, yf - 0.03, yf + sgn * 0.26, z, z + 0.24, white)
        x += step
    y = -hy + 0.6
    while y <= hy - 0.5:
        for sgn, xf in ((1.0, hx), (-1.0, -hx)):
            _box(m, xf - 0.03, xf + sgn * 0.26, y - 0.16, y + 0.16, z, z + 0.24, white)
        y += step


def build(m, lod):
    # Authentic St Sophia Bell Tower palette: deep soft turquoise-plaster bays
    # framed by abundant bright white Baroque stucco pilasters, mouldings and
    # broad projecting cornices, crowned by a gilded pear dome with a glazed
    # arcaded lantern and Orthodox cross at 76.0 m.
    plinth = material("St Sophia stone plinth", (0.235, 0.228, 0.205), 0.95)
    turquoise = material("St Sophia pale turquoise plaster", (0.225, 0.390, 0.405), 0.86)
    turquoise_dark = material("St Sophia shaded blue-grey plaster", (0.165, 0.300, 0.320), 0.88)
    white = material("St Sophia warm white stucco trim", (0.428, 0.418, 0.388), 0.78)
    white_shade = material("St Sophia stucco relief shade", (0.352, 0.343, 0.315), 0.83)
    roof_tin = material("St Sophia weathered grey-green tin", (0.285, 0.335, 0.318), 0.68, 0.16)
    gold = material("St Sophia patinated gilt pear dome", (0.420, 0.325, 0.105), 0.42, 0.70)
    gold_rib = material("St Sophia patinated gilt trim", (0.345, 0.258, 0.082), 0.46, 0.64)
    bronze = material("St Sophia bronze bell", (0.300, 0.210, 0.100), 0.48, 0.60)
    void = material("Belfry arch and gate void", (0.035, 0.033, 0.032), 0.96, double_sided=True)

    # ------------------------------------------------------------------
    # FOUNDATION: solid -8.0 m battered limestone skirt (unchanged plan)
    # ------------------------------------------------------------------
    _box(m, -11.25, 11.25, -9.95, 9.95, BASE, -4.2, plinth)
    _box(m, -11.05, 11.05, -9.75, 9.75, -4.2, 0.0, plinth)
    _box(m, -10.95, 10.95, -9.65, 9.65, 0.0, 1.05, white)

    # ------------------------------------------------------------------
    # TIER 1: rectangular carriage-gate block (1.0..13.0 m, 21.6 x 19.0 m)
    # ------------------------------------------------------------------
    hx1, hy1 = 10.8, 9.5
    _box(m, -hx1, -2.4, -hy1, hy1, 1.05, 5.65, turquoise)
    _box(m, 2.4, hx1, -hy1, hy1, 1.05, 5.65, turquoise)
    _box(m, -2.5, 2.5, -hy1 + 0.2, hy1 - 0.2, 0.15, 5.25, void)
    _box(m, -hx1, hx1, -hy1, hy1, 5.25, 12.2, turquoise)

    # Rusticated whitewashed courses across the lower gate storey
    if lod < 2:
        for z in (1.35, 2.45, 3.55, 4.65, 5.55):
            for sgn, yf in ((1.0, hy1), (-1.0, -hy1)):
                for x0, x1 in ((-hx1 + 0.05, -2.55), (2.55, hx1 - 0.05)):
                    _box(m, x0, x1, yf - 0.04, yf + sgn * 0.19, z, z + 0.20, white)
            for sgn, xf in ((1.0, hx1), (-1.0, -hx1)):
                _box(m, xf - 0.04, xf + sgn * 0.19, -hy1 + 0.05, hy1 - 0.05, z, z + 0.20, white)
    # Deep carriage gateway: archivolt, keystone, jamb quoins and broken pediment
    for sgn, yf in ((1.0, hy1), (-1.0, -hy1)):
        _arch_band_y(m, yf, sgn, 0.0, 0.15, 5.25, 2.50, 0.38, 0.34, white, lod)
        if lod < 2:
            # flanking paired Corinthian pilasters
            for px in (-3.55, -4.55, 3.55, 4.55):
                _pilaster_y(m, yf, sgn, px, 0.25, 5.45, 0.38, 0.26, white, white_shade)
            # broken segmental pediment over the portal
            _box(m, -3.35, 3.35, yf - 0.05, yf + sgn * 0.40, 5.55, 5.95, white)
            m.beam((-3.30, yf + sgn * 0.34, 5.90), (0.0, yf + sgn * 0.34, 7.25),
                   0.34, white, depth=0.36, sides=4)
            m.beam((3.30, yf + sgn * 0.34, 5.90), (0.0, yf + sgn * 0.34, 7.25),
                   0.34, white, depth=0.36, sides=4)
            _box(m, -0.34, 0.34, yf - 0.04, yf + sgn * 0.42, 7.05, 7.55, white_shade)
            # recessed niches flanking the gateway
            for nx_n in (-6.45, 6.45):
                _box(m, nx_n - 0.85, nx_n + 0.85, yf - 0.04, yf + sgn * 0.18, 2.20, 5.05, white)
                _box(m, nx_n - 0.58, nx_n + 0.58, yf - 0.04, yf + sgn * 0.24, 2.55, 4.55, white_shade)

    # Tier 1 embossed pilasters, cartouches and relief ribs on the upper storey
    if lod < 2:
        for sgn, yf in ((1.0, hy1), (-1.0, -hy1)):
            for px in (-10.4, 10.4):
                _pilaster_y(m, yf, sgn, px, 5.55, 12.05, 0.40, 0.22, white, white_shade)
            for px in (-7.9, -4.9, -2.8, 2.8, 4.9, 7.9):
                _paired_pilaster_y(m, yf, sgn, px, 5.55, 12.05, 0.32, 0.22,
                                   white, white_shade, gap=0.36)
            for xc in (-9.15, -6.35, -3.85, 0.0, 3.85, 6.35, 9.15):
                if abs(xc) > 1.2:
                    _cartouche_y(m, yf, sgn, xc, 8.45, white, turquoise_dark)
                    _gablet_y(m, yf, sgn, xc, 9.14, 0.66, 0.46, white, turquoise_dark,
                              lod, oculus=False)
                    _relief_bay_y(m, yf, sgn, xc, 9.85, 11.55, white)
        for sgn, xf in ((1.0, hx1), (-1.0, -hx1)):
            for py in (-9.1, 9.1):
                _pilaster_x(m, xf, sgn, py, 5.55, 12.05, 0.40, 0.22, white, white_shade)
            for py in (-6.3, -2.5, 2.5, 6.3):
                _paired_pilaster_x(m, xf, sgn, py, 5.55, 12.05, 0.32, 0.22,
                                   white, white_shade, gap=0.36)
            _box(m, xf - 0.05, xf + sgn * 0.20, -1.6, 1.6, 2.5, 7.4, void)

    # Bold stepped white cornice + sloped tin flashing (12.0..13.45 m)
    _box(m, -hx1 - 0.32, hx1 + 0.32, -hy1 - 0.32, hy1 + 0.32, 11.95, 12.35, white)
    _dentils(m, hx1 + 0.30, hy1 + 0.30, 11.70, white_shade, lod)
    _box(m, -hx1 - 0.52, hx1 + 0.52, -hy1 - 0.52, hy1 + 0.52, 12.30, 12.80, white)
    _box(m, -hx1 - 0.68, hx1 + 0.68, -hy1 - 0.68, hy1 + 0.68, 12.75, 13.20, white_shade)
    m.prism([(-hx1 - 0.64, -hy1 - 0.64, 13.20), (hx1 + 0.64, -hy1 - 0.64, 13.20),
             (hx1 + 0.64, hy1 + 0.64, 13.20), (-hx1 - 0.64, hy1 + 0.64, 13.20)],
            [(-9.8, -8.6, 14.4), (9.8, -8.6, 14.4), (9.8, 8.6, 14.4), (-9.8, 8.6, 14.4)], roof_tin)
    _box(m, -hx1 - 0.22, hx1 + 0.22, -hy1 - 0.22, hy1 + 0.22, 13.15, 13.45, white)
    if lod < 2:
        for sgn, yf in ((1.0, hy1 + 0.22), (-1.0, -hy1 - 0.22)):
            _gablet_y(m, yf, sgn, 0.0, 13.44, 1.95, 1.02, white, white_shade, lod)
        for sgn, xf in ((1.0, hx1 + 0.22), (-1.0, -hx1 - 0.22)):
            _gablet_x(m, xf, sgn, 0.0, 13.44, 1.95, 1.02, white, white_shade, lod)

    # ------------------------------------------------------------------
    # TIER 2: tall rectangular belfry tier (14.4..28.8 m, 19.6 x 17.2 m)
    # ------------------------------------------------------------------
    hx2, hy2 = 9.8, 8.6
    _box(m, -hx2 - 0.22, hx2 + 0.22, -hy2 - 0.22, hy2 + 0.22, 14.30, 15.65, white)
    _box(m, -hx2, hx2, -hy2, hy2, 15.65, 26.8, turquoise)
    for sgn, yf in ((1.0, hy2), (-1.0, -hy2)):
        _bell_bay_y(m, yf, sgn, 0.0, 16.35, 25.15, 2.15, void, white, bronze, lod, white_shade)
        if lod < 2:
            for px in (-9.7, 9.7):
                _pilaster_y(m, yf, sgn, px, 15.65, 26.8, 0.40, 0.22, white, white_shade)
            for px in (-7.2, -4.4, -2.7, 2.7, 4.4, 7.2):
                _paired_pilaster_y(m, yf, sgn, px, 15.65, 26.8, 0.32, 0.22,
                                   white, white_shade, gap=0.34)
            for nx_n in (-5.9, 5.9):
                _cartouche_y(m, yf, sgn, nx_n, 20.2, white, turquoise_dark)
                _relief_bay_y(m, yf, sgn, nx_n, 22.0, 25.2, white)
    for sgn, xf in ((1.0, hx2), (-1.0, -hx2)):
        _bell_bay_x(m, xf, sgn, 0.0, 16.35, 25.15, 1.95, void, white, bronze, lod, white_shade)
        if lod < 2:
            for py in (-8.5, 8.5):
                _pilaster_x(m, xf, sgn, py, 15.65, 26.8, 0.40, 0.22, white, white_shade)
            for py in (-5.8, -2.5, 2.5, 5.8):
                _paired_pilaster_x(m, xf, sgn, py, 15.65, 26.8, 0.32, 0.22,
                                   white, white_shade, gap=0.34)

    # Stepped cornice + tin step (26.6..28.8 m)
    _box(m, -hx2 - 0.36, hx2 + 0.36, -hy2 - 0.36, hy2 + 0.36, 26.55, 26.90, white)
    _dentils(m, hx2 + 0.32, hy2 + 0.32, 26.32, white_shade, lod)
    _box(m, -hx2 - 0.62, hx2 + 0.62, -hy2 - 0.62, hy2 + 0.62, 26.85, 27.30, white)
    _box(m, -hx2 - 0.86, hx2 + 0.86, -hy2 - 0.86, hy2 + 0.86, 27.25, 27.70, white_shade)
    m.prism([(-hx2 - 0.82, -hy2 - 0.82, 27.70), (hx2 + 0.82, -hy2 - 0.82, 27.70),
             (hx2 + 0.82, hy2 + 0.82, 27.70), (-hx2 + 0.82, hy2 + 0.82, 27.70)],
            [(-8.6, -7.6, 28.75), (8.6, -7.6, 28.75), (8.6, 7.6, 28.75), (-8.6, 7.6, 28.75)], roof_tin)
    _box(m, -hx2 - 0.24, hx2 + 0.24, -hy2 - 0.24, hy2 + 0.24, 28.35, 28.65, white)
    if lod < 2:
        for sgn, yf in ((1.0, hy2 + 0.24), (-1.0, -hy2 - 0.24)):
            _gablet_y(m, yf, sgn, 0.0, 28.66, 1.70, 0.92, white, white_shade, lod)
        for sgn, xf in ((1.0, hx2 + 0.24), (-1.0, -hx2 - 0.24)):
            _gablet_x(m, xf, sgn, 0.0, 28.66, 1.70, 0.92, white, white_shade, lod)
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                _finial(m, sx * (hx2 + 0.55), sy * (hy2 + 0.55), 27.72, 28.98,
                        gold, gold_rib)

    # ------------------------------------------------------------------
    # TIER 3: chamfered/octagonal tier with oval oculi (29.1..40.8 m)
    # ------------------------------------------------------------------
    hx3, hy3, ch3 = 8.8, 7.8, 2.0
    _chamfer_prism(m, hx3 + 0.22, hy3 + 0.22, ch3, 29.05, 30.05, white)
    _chamfer_prism(m, hx3, hy3, ch3, 30.05, 38.8, turquoise)
    for sgn, yf in ((1.0, hy3), (-1.0, -hy3)):
        _bell_bay_y(m, yf, sgn, 0.0, 33.30, 36.75, 1.35, void, white, bronze, lod, white_shade)
        if lod < 2:
            for px in (-6.6, 6.6):
                _pilaster_y(m, yf, sgn, px, 30.05, 38.8, 0.34, 0.20, white, white_shade)
            for px in (-4.3, -2.1, 2.1, 4.3):
                _paired_pilaster_y(m, yf, sgn, px, 30.05, 38.8, 0.28, 0.20,
                                   white, white_shade, gap=0.30)
            for nx_n in (-5.3, 5.3):
                _cartouche_y(m, yf, sgn, nx_n, 35.0, white, turquoise_dark)
    for sgn, xf in ((1.0, hx3), (-1.0, -hx3)):
        _bell_bay_x(m, xf, sgn, 0.0, 33.30, 36.75, 1.25, void, white, bronze, lod, white_shade)
        if lod < 2:
            for py in (-5.4, 5.4):
                _pilaster_x(m, xf, sgn, py, 30.05, 38.8, 0.34, 0.20, white, white_shade)
            for py in (-3.5, -1.9, 1.9, 3.5):
                _paired_pilaster_x(m, xf, sgn, py, 30.05, 38.8, 0.28, 0.20,
                                   white, white_shade, gap=0.30)

    _chamfer_prism(m, hx3 + 0.40, hy3 + 0.40, ch3 + 0.05, 38.65, 39.05, white)
    _dentils(m, hx3 + 0.36, hy3 + 0.36, 38.42, white_shade, lod)
    _chamfer_prism(m, hx3 + 0.66, hy3 + 0.66, ch3 + 0.10, 39.00, 39.45, white)
    _chamfer_prism(m, hx3 + 0.88, hy3 + 0.88, ch3 + 0.15, 39.40, 39.90, white_shade)
    _chamfer_prism(m, hx3 + 0.84, hy3 + 0.84, ch3 + 0.15, 39.85, 40.65, roof_tin,
                   hx_top=7.4, hy_top=6.6, ch_top=2.45)
    _chamfer_prism(m, hx3 + 0.22, hy3 + 0.22, ch3, 40.55, 40.85, white)
    if lod == 0:
        for sgn, yf in ((1.0, hy3 + 0.22), (-1.0, -hy3 - 0.22)):
            _gablet_y(m, yf, sgn, 0.0, 40.84, 1.35, 0.78, white, white_shade, lod)
        for sgn, xf in ((1.0, hx3 + 0.22), (-1.0, -hx3 - 0.22)):
            _gablet_x(m, xf, sgn, 0.0, 40.84, 1.35, 0.78, white, white_shade, lod)

    # ------------------------------------------------------------------
    # TIER 4: 1851-52 chamfered octagonal top tier (40.8..52.8 m)
    # ------------------------------------------------------------------
    hx4, hy4, ch4 = 7.4, 6.6, 2.5
    _chamfer_prism(m, hx4 + 0.22, hy4 + 0.22, ch4, 40.75, 41.65, white)
    _chamfer_prism(m, hx4, hy4, ch4, 41.65, 51.6, turquoise)
    for sgn, yf in ((1.0, hy4), (-1.0, -hy4)):
        _bell_bay_y(m, yf, sgn, 0.0, 44.15, 49.55, 1.50, void, white, bronze, lod, white_shade)
        if lod < 2:
            for px in (-4.7, 4.7):
                _pilaster_y(m, yf, sgn, px, 41.65, 51.6, 0.32, 0.19, white, white_shade)
            for px in (-2.3, 2.3):
                _paired_pilaster_y(m, yf, sgn, px, 41.65, 51.6, 0.26, 0.19,
                                   white, white_shade, gap=0.27)
            for nx_n in (-3.5, 3.5):
                _cartouche_y(m, yf, sgn, nx_n, 43.0, white, turquoise_dark)
    for sgn, xf in ((1.0, hx4), (-1.0, -hx4)):
        _bell_bay_x(m, xf, sgn, 0.0, 44.15, 49.55, 1.40, void, white, bronze, lod, white_shade)
        if lod < 2:
            for py in (-3.8, 3.8):
                _pilaster_x(m, xf, sgn, py, 41.65, 51.6, 0.32, 0.19, white, white_shade)
            for py in (-1.9, 1.9):
                _paired_pilaster_x(m, xf, sgn, py, 41.65, 51.6, 0.26, 0.19,
                                   white, white_shade, gap=0.27)

    _chamfer_prism(m, hx4 + 0.36, hy4 + 0.36, ch4 + 0.06, 51.45, 51.85, white)
    _dentils(m, hx4 + 0.32, hy4 + 0.32, 51.22, white_shade, lod)
    _chamfer_prism(m, hx4 + 0.60, hy4 + 0.60, ch4 + 0.12, 51.80, 52.25, white)
    _chamfer_prism(m, hx4 + 0.78, hy4 + 0.78, ch4 + 0.16, 52.20, 52.65, white_shade)
    if lod < 2:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                _finial(m, sx * (hx4 + 0.55), sy * (hy4 + 0.55), 52.62, 53.80,
                        gold, gold_rib)

    # ------------------------------------------------------------------
    # CROWNING GILDED BAROQUE PEAR DOME, LANTERN, CUPOLA & CROSS (52.7..76.0 m)
    # ------------------------------------------------------------------
    segs = 28 if lod == 0 else (18 if lod == 1 else 12)
    dome_prof = [
        (52.65, 7.05), (53.10, 7.45), (53.80, 7.82), (55.40, 7.86),
        (57.20, 7.20), (59.20, 5.75), (61.20, 3.85), (62.80, 2.45), (64.20, 1.85),
    ]
    _lathe_ellip(m, 0.0, 0.0, dome_prof, 1.02, 0.93, segs, gold, smooth=True)

    # Faceted gilded ribs following the pear profile (16 at LOD0, 8 at LOD1)
    if lod < 2:
        n_rib = 16 if lod == 0 else 8
        for r_i in range(n_rib):
            a = math.tau * r_i / n_rib + math.pi / 16.0
            path = [(1.05 * (r + 0.10) * math.cos(a), 0.96 * (r + 0.10) * math.sin(a), z)
                    for z, r in dome_prof]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.24 if lod == 0 else 0.30, gold_rib, sides=4)
        # neck moulding at the dome foot
        _oct_prism(m, 0.0, 0.0, 7.30, 7.42, 52.55, 52.95, gold_rib, 16 if lod == 0 else 10)

    # Tall open glazed/arcaded gilded lantern (64.1..68.3 m)
    phase = math.pi / 8.0
    _oct_prism(m, 0.0, 0.0, 2.20, 2.20, 64.10, 64.55, gold_rib, 8, phase)
    _oct_prism(m, 0.0, 0.0, 1.95, 1.95, 64.55, 64.85, gold, 8, phase)
    _oct_prism(m, 0.0, 0.0, 1.70, 1.70, 64.85, 67.65, void, 8, phase)
    for i in range(8):
        a = phase + math.tau * i / 8.0
        _oct_prism(m, 1.78 * math.cos(a), 1.78 * math.sin(a), 0.16, 0.16, 64.55, 67.85, gold, 6)
    # balustrade and mid-rail read as an open arcaded drum
    if lod < 2:
        for i in range(8):
            a = phase + math.tau * i / 8.0
            _oct_prism(m, 1.62 * math.cos(a), 1.62 * math.sin(a), 0.11, 0.11, 65.05, 65.55, gold_rib, 6)
        _oct_prism(m, 0.0, 0.0, 1.80, 1.80, 66.35, 66.52, gold_rib, 8, phase)
        # gilded balustrade ring and ogee collar at the lantern foot
        for i in range(16 if lod == 0 else 8):
            a = math.tau * i / (16 if lod == 0 else 8)
            _oct_prism(m, 1.96 * math.cos(a), 1.96 * math.sin(a), 0.075, 0.075,
                       64.52, 64.94, gold_rib, 6)
        _oct_prism(m, 0.0, 0.0, 2.02, 2.02, 64.90, 65.04, gold_rib, 8, phase)
    _oct_prism(m, 0.0, 0.0, 2.18, 2.30, 67.65, 68.15, gold_rib, 8, phase)
    _oct_prism(m, 0.0, 0.0, 2.34, 2.30, 68.15, 68.32, gold, 8, phase)

    # Upper gilded pear cupola + spire + Orthodox cross to exact 76.0 m
    cup_prof = [
        (68.30, 1.98), (69.10, 2.26), (70.10, 1.86), (71.10, 0.96),
        (72.00, 0.36), (72.55, 0.15),
    ]
    _lathe_ellip(m, 0.0, 0.0, cup_prof, 1.0, 1.0, 16 if lod == 0 else 10, gold, smooth=True)
    if lod < 2:
        for r_i in range(8):
            a = math.tau * r_i / 8.0
            path = [((r + 0.07) * math.cos(a), (r + 0.07) * math.sin(a), z)
                    for z, r in cup_prof]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.13, gold_rib, sides=4)
    _lathe_ellip(m, 0.0, 0.0, [(72.40, 0.22), (72.62, 0.26), (72.80, 0.18)],
                 1.0, 1.0, 10 if lod == 0 else 6, gold)
    # Orthodox cross (72.8..76.0 m)
    m.beam((0.0, 0.0, 72.55), (0.0, 0.0, 76.0), 0.15, gold, sides=4)
    m.beam((-0.90, 0.0, 74.90), (0.90, 0.0, 74.90), 0.14, gold, sides=4)
    m.beam((-0.48, 0.0, 75.50), (0.48, 0.0, 75.50), 0.11, gold, sides=4)
    m.beam((-0.48, 0.0, 73.90), (0.30, 0.0, 74.18), 0.10, gold, sides=4)
    if lod < 2:
        _lathe_ellip(m, 0.0, 0.0, [(73.05, 0.18), (73.30, 0.22), (73.55, 0.16)],
                     1.0, 1.0, 8 if lod == 0 else 6, gold)


if __name__ == "__main__":
    export("kyiv-st-sophia-bell-tower", SIZE, build, grade=(0.0, 9.9))
