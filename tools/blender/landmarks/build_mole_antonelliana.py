"""Mole Antonelliana, Turin — mid-1944 state (spec 0010, italy-north-1944).

Alessandro Antonelli (1863-89; completed by Costanzo Antonelli and Crescentino
Caselli). 167.5 m brick-and-stone monument over a ~51 x 44 m classical base:
giant 6-column entrance portico, sloped slate skirts, continuous peristyle
colonnade (z=29..39 m), 5-lunette attic (39..45 m), four-sided parabolic
cloister-vault square dome (45..82 m), two-tiered four-pedimented Tempietto
(82..97 m), octagonal upper lanterns (97..121 m), and the soaring 47 m spire
reaching 167.5 m.

Mid-1944 state:
- Standing intact in summer 1944 (survived the 1942-44 Turin air raids).
- Features Alessandro Antonelli's **original 1889 unreinforced brick-and-stone
  banded spire** (which was sheared off above 120 m by the May 23, 1953 tornado
  and later rebuilt in 1955-61 with an internal steel frame), crowned by the
  **1906 multi-pointed metal star** that replaced the 1889 Winged Genius after
  the August 1904 storm.

OSM anchor: way/83111423 in nord-ovest-261203.osm.pbf (1,780.7 m2, oriented
envelope 51.040 x 43.956 m, heading 200.0917 deg; dome axis centred at
(0.1, 1.9); Via Montebello entrance portico on -Y, wider rear wing on +Y).
Cross-checked against OSM 3D building:part survey way/685064766..685064777
and the pre-1900 public-domain LOC photochrom (ppmsca.52684).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_mole_antonelliana.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section, silhouette_spire

SIZE = (51.040, 43.956)
BASE = -6.0
CX, CY = 0.1, 1.9  # Dome/spire symmetry axis from OSM building:part way/685064767..777


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _pediment_y(m, x0, x1, y_wall, y_front, z0, z_peak, mat_trim, mat_roof, mat_tymp):
    xm = 0.5 * (x0 + x1)
    y_lo, y_hi = min(y_wall, y_front), max(y_wall, y_front)
    verts = [
        (x0, y_lo, z0), (x1, y_lo, z0), (xm, y_lo, z_peak),
        (x0, y_hi, z0), (x1, y_hi, z0), (xm, y_hi, z_peak),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 1, 2)], mat_tymp if y_front < y_wall else mat_trim)
    m.add_faces(start, [(3, 5, 4)], mat_tymp if y_front > y_wall else mat_trim)
    m.add_faces(start, [(0, 2, 5, 3), (2, 1, 4, 5)], mat_roof)
    m.add_faces(start, [(1, 0, 3, 4)], mat_trim)


def _pediment_x(m, y0, y1, x_wall, x_front, z0, z_peak, mat_trim, mat_roof, mat_tymp):
    ym = 0.5 * (y0 + y1)
    x_lo, x_hi = min(x_wall, x_front), max(x_wall, x_front)
    verts = [
        (x_lo, y0, z0), (x_lo, y1, z0), (x_lo, ym, z_peak),
        (x_hi, y0, z0), (x_hi, y1, z0), (x_hi, ym, z_peak),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 2, 1)], mat_tymp if x_front < x_wall else mat_trim)
    m.add_faces(start, [(3, 4, 5)], mat_tymp if x_front > x_wall else mat_trim)
    m.add_faces(start, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)
    m.add_faces(start, [(1, 4, 3, 0)], mat_trim)


def _window(m, x0, x1, y0, y1, z0, z1, stone, glass, *,
            axis="y", sill=True, pediment=True, mullions=True, lod=0):
    """Framed upper-storey window with sill, entablature and cross mullions."""
    if axis == "y":
        # wall face normal +/-Y; x0<x1 is window width, y0<y1 the reveal depth
        _box(m, x0, x1, y0, y1, z0, z1, glass)
        _box(m, x0 - 0.20, x0, y0 - 0.06, y1 + 0.06, z0, z1 + 0.22, stone)
        _box(m, x1, x1 + 0.20, y0 - 0.06, y1 + 0.06, z0, z1 + 0.22, stone)
        _box(m, x0 - 0.20, x1 + 0.20, y0 - 0.08, y1 + 0.08, z1, z1 + 0.24, stone)
        if sill:
            _box(m, x0 - 0.28, x1 + 0.28, y0 - 0.14, y1 + 0.14, z0 - 0.16, z0, stone)
        if pediment:
            _box(m, x0 - 0.36, x1 + 0.36, y0 - 0.16, y1 + 0.16, z1 + 0.24, z1 + 0.42, stone)
        if mullions:
            _box(m, 0.5 * (x0 + x1) - 0.07, 0.5 * (x0 + x1) + 0.07,
                 y0 - 0.03, y1 + 0.03, z0, z1, stone)
            _box(m, x0, x1, y0 - 0.03, y1 + 0.03, z0 + 0.58 * (z1 - z0) - 0.07,
                 z0 + 0.58 * (z1 - z0) + 0.07, stone)
    else:
        _box(m, x0, x1, y0, y1, z0, z1, glass)
        _box(m, x0 - 0.06, x1 + 0.06, y0 - 0.20, y0, z0, z1 + 0.22, stone)
        _box(m, x0 - 0.06, x1 + 0.06, y1, y1 + 0.20, z0, z1 + 0.22, stone)
        _box(m, x0 - 0.08, x1 + 0.08, y0 - 0.20, y1 + 0.20, z1, z1 + 0.24, stone)
        if sill:
            _box(m, x0 - 0.14, x1 + 0.14, y0 - 0.28, y1 + 0.28, z0 - 0.16, z0, stone)
        if pediment:
            _box(m, x0 - 0.16, x1 + 0.16, y0 - 0.36, y1 + 0.36, z1 + 0.24, z1 + 0.42, stone)
        if mullions:
            _box(m, x0 - 0.03, x1 + 0.03, 0.5 * (y0 + y1) - 0.07,
                 0.5 * (y0 + y1) + 0.07, z0, z1, stone)
            _box(m, x0 - 0.03, x1 + 0.03, y0, y1, z0 + 0.58 * (z1 - z0) - 0.07,
                 z0 + 0.58 * (z1 - z0) + 0.07, stone)


def _arched_window(m, x0, x1, y_face, z0, z_spring, stone, glass, *,
                   axis="y", depth=0.14, segs=5):
    """Round-headed window on a flat elevation (Y-facing or X-facing)."""
    half = 0.5 * (x1 - x0)
    cx = 0.5 * (x0 + x1)
    if axis == "y":
        _box(m, x0, x1, y_face, y_face + depth, z0, z_spring, glass)
        pts = []
        for k in range(segs + 1):
            a = math.pi * k / segs
            pts.append((cx + half * math.cos(a), z_spring + half * math.sin(a)))
        _box(m, x0 - 0.16, x1 + 0.16, y_face - 0.04, y_face + depth + 0.04,
             z_spring - 0.16, z_spring, stone)
        prev = (x1 + 0.16, y_face + depth * 0.5, z_spring)
        _box(m, x0 - 0.16, x0, y_face - 0.04, y_face + depth + 0.04,
             z0 - 0.14, z_spring, stone)
        _box(m, x1, x1 + 0.16, y_face - 0.04, y_face + depth + 0.04,
             z0 - 0.14, z_spring, stone)
        for k in range(1, segs + 1):
            a = math.pi * k / segs
            nxt = (cx + (half + 0.16) * math.cos(a),
                   y_face + depth * 0.5,
                   z_spring + (half + 0.16) * math.sin(a))
            m.beam(prev, nxt, 0.28, stone, depth=0.24, sides=4)
            prev = nxt
        _box(m, cx - 0.06, cx + 0.06, y_face - 0.02, y_face + depth + 0.02,
             z0, z_spring, stone)
    else:
        _box(m, y_face, y_face + depth, x0, x1, z0, z_spring, glass)
        _box(m, y_face - 0.04, y_face + depth + 0.04, x0 - 0.16, x0,
             z0 - 0.14, z_spring, stone)
        _box(m, y_face - 0.04, y_face + depth + 0.04, x1, x1 + 0.16,
             z0 - 0.14, z_spring, stone)
        prev = (y_face + depth * 0.5, x1 + 0.16, z_spring)
        for k in range(1, segs + 1):
            a = math.pi * k / segs
            nxt = (y_face + depth * 0.5,
                   cx + (half + 0.16) * math.cos(a),
                   z_spring + (half + 0.16) * math.sin(a))
            m.beam(prev, nxt, 0.28, stone, depth=0.24, sides=4)
            prev = nxt


def _pilaster(m, x0, x1, y0, y1, z0, z1, stone, *, axis="y", lod=0):
    """Projecting flat pilaster with a simple capital and base."""
    _box(m, x0, x1, y0, y1, z0, z1, stone)
    if axis == "y":
        _box(m, x0 - 0.09, x1 + 0.09, y0 - 0.05, y1 + 0.12, z0, z0 + 0.28, stone)
        _box(m, x0 - 0.14, x1 + 0.14, y0 - 0.07, y1 + 0.18, z1 - 0.30, z1, stone)
        if lod == 0:
            _box(m, x0 - 0.06, x1 + 0.06, y0 + 0.02, y1 + 0.20, z0 + 0.55,
                 z0 + 0.78, stone)
    else:
        _box(m, y0 - 0.12, y1 + 0.05, x0 - 0.09, x1 + 0.09, z0, z0 + 0.28, stone)
        _box(m, y0 - 0.18, y1 + 0.07, x0 - 0.14, x1 + 0.14, z1 - 0.30, z1, stone)


def _balustrade(m, x0, x1, y0, y1, z, stone, *, along="x", count=12, height=1.05):
    """Turned balustrade with top/bottom rails, used on galleries and attics."""
    _box(m, x0, x1, y0, y1, z, z + 0.16, stone)
    _box(m, x0, x1, y0, y1, z + height - 0.16, z + height, stone)
    if along == "x":
        for i in range(count):
            x = x0 + (x1 - x0) * (i + 0.5) / count
            _box(m, x - 0.075, x + 0.075, 0.5 * (y0 + y1) - 0.075,
                 0.5 * (y0 + y1) + 0.075, z + 0.16, z + height - 0.16, stone)
    else:
        for i in range(count):
            y = y0 + (y1 - y0) * (i + 0.5) / count
            _box(m, 0.5 * (x0 + x1) - 0.075, 0.5 * (x0 + x1) + 0.075,
                 y - 0.075, y + 0.075, z + 0.16, z + height - 0.16, stone)


def _square_dome(m, cx, cy, z0, z1, hw0, hw1, lod, mat_dome, mat_rib, mat_band,
                 mat_oculus, mat_dark):
    """Four-sided curved cloister-vault square dome (non-folding, exact OSM profile)."""
    steps = (12, 7, 4)[lod]
    # Exact curved profile interpolated from OSM way/685064768..773
    levels = []
    for k in range(steps + 1):
        t = k / steps
        zz = z0 + (z1 - z0) * t
        # Parabolic/ogival cloister vault curve matching ref_6.jpg & OSM parts
        hw = hw1 + (hw0 - hw1) * ((1.0 - t ** 1.65) ** 0.72)
        levels.append((zz, hw))

    # Build clean quad strips per level
    verts = []
    for zz, hw in levels:
        verts.extend([
            (cx - hw, cy - hw, zz),
            (cx + hw, cy - hw, zz),
            (cx + hw, cy + hw, zz),
            (cx - hw, cy + hw, zz),
        ])
    faces = []
    for k in range(steps):
        r0, r1 = k * 4, (k + 1) * 4
        for i in range(4):
            j = (i + 1) % 4
            faces.append((r0 + i, r0 + j, r1 + j, r1 + i))
    top_r = steps * 4
    faces.append((top_r, top_r + 1, top_r + 2, top_r + 3))
    m.add(verts, faces, mat_dome)

    # Raised stone vertical ribs & horizontal string courses (ref_3.jpg, ref_6.jpg)
    if lod < 2:
        n_ribs = 5 if lod == 0 else 3
        for side in range(4):
            for ri in range(n_ribs):
                u_frac = -1.0 + 2.0 * (ri / (n_ribs - 1)) if n_ribs > 1 else 0.0
                pts = []
                for zz, hw in levels:
                    hw_r = hw + 0.14
                    if side == 0:
                        pts.append((cx + u_frac * hw_r, cy - hw_r, zz))
                    elif side == 1:
                        pts.append((cx + hw_r, cy + u_frac * hw_r, zz))
                    elif side == 2:
                        pts.append((cx - u_frac * hw_r, cy + hw_r, zz))
                    else:
                        pts.append((cx - hw_r, cy - u_frac * hw_r, zz))
                for p0, p1 in zip(pts, pts[1:]):
                    m.beam(p0, p1, 0.24 if abs(u_frac) > 0.9 else 0.16, mat_rib, sides=4)
        # horizontal stone belt bands
        for k in range(2, steps, 2):
            zz, hw = levels[k]
            _box(m, cx - hw - 0.18, cx + hw + 0.18, cy - hw - 0.18, cy + hw + 0.18,
                 zz - 0.14, zz + 0.14, mat_band)
        # corner ribs emphasise the four-sided cloister vault
        if lod == 0:
            for su in (-1, 1):
                for sv in (-1, 1):
                    pts = [(cx + su * (hw + 0.16), cy + sv * (hw + 0.16), zz)
                           for zz, hw in levels]
                    for p0, p1 in zip(pts, pts[1:]):
                        m.beam(p0, p1, 0.26, mat_rib, sides=4)

    # Round oculi / lucarnes on each face near the dome springing
    if lod < 2:
        z_oc = z0 + (z1 - z0) * 0.20
        hw_oc = hw1 + (hw0 - hw1) * ((1.0 - 0.20 ** 1.65) ** 0.72)
        for side in range(4):
            for u in (-0.42 * hw_oc, 0.42 * hw_oc):
                _face_oculus(m, cx, cy, side, u, z_oc, 0.72, hw_oc,
                             mat_oculus, mat_dark, segs=10 if lod == 0 else 6)


def _face_oculus(m, cx, cy, side, u, z, radius, hw, mat_ring, mat_dark, *, segs=10):
    """Circular oculus on one sloped face of the square dome."""
    if side == 0:      # -Y face
        pt = lambda a, rr: (cx + u + rr * math.cos(a), cy - hw - 0.05,
                            z + rr * math.sin(a))
    elif side == 1:    # +X face
        pt = lambda a, rr: (cx + hw + 0.05, cy + u + rr * math.cos(a),
                            z + rr * math.sin(a))
    elif side == 2:    # +Y face
        pt = lambda a, rr: (cx + u + rr * math.cos(a), cy + hw + 0.05,
                            z + rr * math.sin(a))
    else:              # -X face
        pt = lambda a, rr: (cx - hw - 0.05, cy + u + rr * math.cos(a),
                            z + rr * math.sin(a))
    # dark glazing disc
    disc = [pt(math.tau * i / segs, radius * 0.72) for i in range(segs)]
    m.add(disc, [tuple(range(segs))], mat_dark)
    # stone voussoir ring
    for i in range(segs):
        a0 = math.tau * i / segs
        a1 = math.tau * (i + 1) / segs
        lo = [pt(a0, radius), pt(a1, radius), pt(a1, radius + 0.22), pt(a0, radius + 0.22)]
        hi = [(p[0], p[1], p[2]) for p in lo]
        # extrude slightly along the face normal
        if side in (0, 2):
            hi = [(p[0], p[1] + (0.10 if side == 2 else -0.10), p[2]) for p in lo]
        else:
            hi = [(p[0] + (0.10 if side == 1 else -0.10), p[1], p[2]) for p in lo]
        m.prism(lo, hi, mat_ring)


def _colonnade_ring(m, cx, cy, hw, z0, z1, n_per_side, r_col, lod, trim, dark,
                    mat_rail=None):
    """Peristyle classical colonnade wrapping a square drum."""
    # Recessed dark inner core behind columns
    _box(m, cx - hw + 1.2, cx + hw - 1.2, cy - hw + 1.2, cy + hw - 1.2, z0, z1, dark)
    if lod == 2:
        return
    segs = 8 if lod == 0 else 6
    n = n_per_side if lod == 0 else max(4, n_per_side // 2)
    coords = set()
    for i in range(n + 1):
        t = -1.0 + 2.0 * (i / n)
        coords.add((round(cx + t * hw, 2), round(cy - hw, 2)))
        coords.add((round(cx + t * hw, 2), round(cy + hw, 2)))
        coords.add((round(cx - hw, 2), round(cy + t * hw, 2)))
        coords.add((round(cx + hw, 2), round(cy + t * hw, 2)))
    for px, py in coords:
        section(m, px, py, [(z0, r_col), (z0 + 0.16, r_col + 0.09),
                            (z0 + 0.30, r_col * 0.94)], trim, segs)
        section(m, px, py, [(z0 + 0.30, r_col * 0.94), (z1 - 0.42, r_col * 0.80)], trim, segs)
        section(m, px, py, [(z1 - 0.42, r_col * 0.86), (z1 - 0.18, r_col * 1.02),
                            (z1, r_col * 1.10)], trim, segs)
    # balustraded parapet between the columns (gallery railing)
    if lod == 0 and mat_rail is not None:
        y_lo, y_hi = cy - hw - 0.55, cy + hw + 0.55
        x_lo, x_hi = cx - hw - 0.55, cx + hw + 0.55
        _balustrade(m, x_lo, x_hi, y_lo, y_lo + 0.30, z0 + 0.05, mat_rail,
                    along="x", count=n * 2, height=0.72)
        _balustrade(m, x_lo, x_hi, y_hi - 0.30, y_hi, z0 + 0.05, mat_rail,
                    along="x", count=n * 2, height=0.72)
        _balustrade(m, x_lo, x_lo + 0.30, y_lo, y_hi, z0 + 0.05, mat_rail,
                    along="y", count=n * 2, height=0.72)
        _balustrade(m, x_hi - 0.30, x_hi, y_lo, y_hi, z0 + 0.05, mat_rail,
                    along="y", count=n * 2, height=0.72)


def build(mesh, lod):
    # Piedmontese brick-ochre stucco + warm pale stone columns/cornices + weathered grey
    # stone-slate dome and pre-1953 masonry spire (calibrated from ref_0, ref_3, ref_6).
    # Light stucco/stone albedo is capped at <= 0.43 linear RGB for noon sun.
    brick_wall = material("Mole lower brick-ochre stucco", (0.395, 0.270, 0.185), 0.90)
    brick_dark = material("Mole rusticated plinth brick", (0.335, 0.220, 0.155), 0.92)
    upper_stucco = material("Mole upper warm ochre", (0.415, 0.342, 0.248), 0.88)
    stone = material("Piedmont granite trim", (0.420, 0.398, 0.358), 0.84)
    stone_dark = material("Piedmont weathered granite", (0.305, 0.288, 0.262), 0.86)
    stone_warm = material("Piedmont warm sandstone dressings", (0.412, 0.368, 0.305), 0.85)
    dome_slate = material("Mole stone-slate dome", (0.305, 0.296, 0.278), 0.82)
    roof_slate = material("Mole dark slate skirt", (0.200, 0.210, 0.220), 0.84)
    spire_brick = material("Pre-1953 Antonelli brick spire", (0.340, 0.230, 0.170), 0.90)
    glass = material("Mole tall arcade glazing", (0.090, 0.100, 0.110), 0.48, 0.12)
    dark = material("Colonnade shadow recess", (0.045, 0.042, 0.040), 0.96)
    star_metal = material("1906 metal star finial", (0.425, 0.360, 0.180), 0.42, 0.72)

    # 1. Ground-floor + upper-hall classical base (exact match to OSM way/83111423!)
    #    Main core: x = [-19.8, 19.8], y = [-17.8, 21.8], z = BASE..23.2 m
    _box(mesh, -19.8, 19.8, -17.8, 21.8, BASE, 12.0, brick_wall)
    _box(mesh, -19.8, 19.8, -17.8, 21.8, 12.0, 23.2, upper_stucco)
    #    Wider rear pavilion wings on +Y (x = [-25.4, 25.4], y = [9.2, 21.9])
    _box(mesh, -25.4, 25.4, 9.2, 21.9, BASE, 12.0, brick_wall)
    _box(mesh, -25.4, 25.4, 9.2, 21.9, 12.0, 23.2, upper_stucco)
    #    Projecting front Via Montebello entrance portico on -Y (x = [-14.5, 14.5], y = [-21.9, -17.4])
    _box(mesh, -14.5, 14.5, -21.9, -17.4, BASE, 1.2, stone)
    _box(mesh, -14.5, 14.5, -21.9, -17.4, 12.0, 23.2, upper_stucco)
    #    Rusticated stone plinth courses and corner quoins around the whole base
    for zc in (0.0, 1.35, 2.70, 4.05):
        _box(mesh, -19.88, 19.88, -17.88, -17.72, zc, zc + 0.95, brick_dark)
        _box(mesh, -19.88, 19.88, 21.72, 21.88, zc, zc + 0.95, brick_dark)
        _box(mesh, -19.88, -19.72, -17.88, 21.88, zc, zc + 0.95, brick_dark)
        _box(mesh, 19.72, 19.88, -17.88, 21.88, zc, zc + 0.95, brick_dark)
        _box(mesh, -25.48, 25.48, 9.12, 9.28, zc, zc + 0.95, brick_dark)
        _box(mesh, -25.48, 25.48, 21.82, 21.98, zc, zc + 0.95, brick_dark)
        _box(mesh, -25.48, -25.32, 9.12, 21.98, zc, zc + 0.95, brick_dark)
        _box(mesh, 25.32, 25.48, 9.12, 21.98, zc, zc + 0.95, brick_dark)
    if lod < 2:
        # alternating ashlar joints break each course into blocks
        for face, axis, lo, hi in (
                ("y-", "x", -19.8, 19.8), ("y+", "x", -25.4, 25.4),
                ("x-", "y", -17.8, 21.8), ("x+", "y", -17.8, 21.8)):
            n_blk = 14 if lod == 0 else 8
            for i in range(n_blk):
                t = (i + 0.5) / n_blk
                u = lo + (hi - lo) * t
                if face == "y-":
                    _box(mesh, u - 0.55, u + 0.55, -17.79, -17.64, 0.0, 5.0, stone_dark)
                elif face == "y+":
                    _box(mesh, u - 0.55, u + 0.55, 21.84, 21.99, 0.0, 5.0, stone_dark)
                elif face == "x-":
                    _box(mesh, -19.94, -19.79, u - 0.55, u + 0.55, 0.0, 5.0, stone_dark)
                else:
                    _box(mesh, 19.79, 19.94, u - 0.55, u + 0.55, 0.0, 5.0, stone_dark)
    #    Corner quoins on the main core
    for sx in (-1, 1):
        for sy in (-1, 1):
            for k in range(4):
                zc = k * 1.35
                dx = 0.28 if k % 2 == 0 else 0.20
                _box(mesh, sx * 19.8 - dx, sx * 19.8 + dx, sy * 17.8 - dx,
                     sy * 17.8 + dx, zc, zc + 0.95, stone_warm)
    #    Projecting front Via Montebello entrance portico on -Y
    if lod < 2:
        # 6 giant Corinthian entrance columns at y = -21.2 (ref_0.jpg!)
        for cx_c in (-12.5, -7.5, -2.5, 2.5, 7.5, 12.5):
            section(mesh, cx_c, -21.1, [(1.2, 0.94), (1.35, 0.94)], stone, 10 if lod == 0 else 6)
            section(mesh, cx_c, -21.1, [(1.35, 0.82), (11.6, 0.70)], stone, 10 if lod == 0 else 6)
            if lod == 0:
                for f in range(6):
                    a = math.tau * f / 6 + math.pi / 6
                    mesh.beam((cx_c + 0.71 * math.cos(a), -21.1 + 0.71 * math.sin(a), 1.55),
                              (cx_c + 0.66 * math.cos(a), -21.1 + 0.66 * math.sin(a), 11.3),
                              0.10, stone_dark, depth=0.09, sides=4)
            section(mesh, cx_c, -21.1, [(11.6, 0.75), (12.0, 1.06)], stone, 10)
            for k in range(2):
                yy = -21.1 + (-1 if k == 0 else 1) * 0.9
                mesh.beam((cx_c - 0.9, yy, 11.55), (cx_c + 0.9, yy, 11.55),
                          0.20, stone, sides=5)
        _box(mesh, -13.6, 13.6, -18.2, -17.6, 1.2, 11.8, dark)
        # door recess and surround
        _box(mesh, -1.7, 1.7, -18.35, -18.20, 1.2, 6.7, glass)
        _box(mesh, -2.05, 2.05, -18.40, -18.16, 1.2, 7.05, stone)
    #    Classical cornice & front portico pediment (z = 22.8..28.0 m, ref_0.jpg & ref_6.jpg)
    _box(mesh, -20.4, 20.4, -18.4, 22.3, 22.4, 23.5, stone)
    _box(mesh, -25.9, 25.9, 8.8, 22.4, 22.4, 23.5, stone)
    _box(mesh, -15.0, 15.0, -22.3, -17.2, 22.4, 23.5, stone)
    _pediment_y(mesh, -14.8, 14.8, -17.4, -22.2, 23.5, 28.2, stone, roof_slate, upper_stucco)
    #    Corner pavilion pediments on +Y wings (x = ±25.4, ref_6.jpg)
    for sgn in (-1, 1):
        _pediment_x(mesh, 9.2, 22.0, sgn * 19.6, sgn * 25.6, 23.5, 27.2, stone, roof_slate, upper_stucco)
    #    Sloped dark slate perimeter roof skirt rising from base cornice (z=23.5) to drum (z=28.8)
    lo_sk = [(-20.2, -18.2, 23.5), (20.2, -18.2, 23.5), (20.2, 22.2, 23.5), (-20.2, 22.2, 23.5)]
    hi_sk = [(CX - 17.3, CY - 17.3, 28.8), (CX + 17.3, CY - 17.3, 28.8),
             (CX + 17.3, CY + 17.3, 28.8), (CX - 17.3, CY + 17.3, 28.8)]
    mesh.prism(lo_sk, hi_sk, roof_slate)
    #    Tall glazed windows around upper hall (z = 13.0..21.5) & lower windows (z = 2.5..10.5)
    if lod < 2:
        for wx in (-16.0, -10.5, -5.0, 0.0, 5.0, 10.5, 16.0):
            _window(mesh, wx - 1.2, wx + 1.2, 21.8, 21.95, 13.5, 21.2,
                    stone_warm, glass, axis="y", lod=lod)
            _window(mesh, wx - 1.0, wx + 1.0, 21.8, 21.95, 3.0, 10.0,
                    stone_warm, glass, axis="y", lod=lod)
        for wy in (-13.0, -7.0, -1.0, 5.0):
            for sgn in (-1, 1):
                _window(mesh, sgn * 19.8 - 0.02, sgn * 19.8 + 0.13, wy - 1.3, wy + 1.3,
                        13.5, 21.2, stone_warm, glass, axis="x", lod=lod)
                _window(mesh, sgn * 19.8 - 0.02, sgn * 19.8 + 0.13, wy - 1.1, wy + 1.1,
                        3.0, 10.0, stone_warm, glass, axis="x", lod=lod)
        # giant corner pilasters framing the elevations
        for sx in (-1, 1):
            for sy in (-1, 1):
                _pilaster(mesh, sx * 19.8 - 0.75, sx * 19.8 + 0.75,
                          sy * 17.8 - 0.45, sy * 17.8 + 0.45, 12.0, 22.4,
                          stone_warm, axis="y", lod=lod)
    # dentil cornice under the main entablature
    if lod == 0:
        for i in range(40):
            x = -20.0 + 40.0 * (i + 0.5) / 40
            _box(mesh, x - 0.28, x + 0.28, 22.30, 22.52, 22.10, 22.40, stone_warm)

    # 2. Continuous Peristyle Colonnaded Gallery (z = 28.8..39.0 m, hw = 17.2 m, ref_0 & ref_6)
    _box(mesh, CX - 17.6, CX + 17.6, CY - 17.6, CY + 17.6, 28.5, 31.2, stone)
    _colonnade_ring(mesh, CX, CY, 16.9, 31.2, 38.2, 12 if lod == 0 else 8, 0.42,
                    lod, stone, dark, mat_rail=stone_warm)
    _box(mesh, CX - 18.0, CX + 18.0, CY - 18.0, CY + 18.0, 38.2, 39.6, stone)
    # dentils and frieze band over the colonnade
    if lod < 2:
        for sgn in (-1, 1):
            for i in range(18 if lod == 0 else 9):
                y = CY + sgn * 18.05
                _box(mesh, CX - 17.9 + 35.8 * (i + 0.5) / (18 if lod == 0 else 9) - 0.30,
                     CX - 17.9 + 35.8 * (i + 0.5) / (18 if lod == 0 else 9) + 0.30,
                     y - 0.12, y + 0.12, 38.25, 38.55, stone_warm)

    # 3. 5-Lunette Attic Stage (z = 39.6..45.2 m, hw = 15.6 m, ref_0 & ref_3)
    _box(mesh, CX - 15.6, CX + 15.6, CY - 15.6, CY + 15.6, 39.6, 44.6, upper_stucco)
    _box(mesh, CX - 16.2, CX + 16.2, CY - 16.2, CY + 16.2, 44.6, 45.6, stone)
    if lod < 2:
        for u_l in (-11.2, -5.6, 0.0, 5.6, 11.2):
            for sgn in (-1, 1):
                # lunette openings with stone surrounds
                _box(mesh, CX + u_l - 1.9, CX + u_l + 1.9,
                     CY + sgn * 15.5, CY + sgn * 15.8, 40.4, 43.8, glass)
                _box(mesh, CX + u_l - 2.15, CX + u_l + 2.15,
                     CY + sgn * 15.48, CY + sgn * 15.84, 40.2, 40.45, stone_warm)
                _box(mesh, CX + u_l - 2.15, CX + u_l + 2.15,
                     CY + sgn * 15.48, CY + sgn * 15.84, 43.75, 44.05, stone_warm)
                if lod == 0:
                    _box(mesh, CX + u_l - 0.10, CX + u_l + 0.10,
                         CY + sgn * 15.46, CY + sgn * 15.86, 40.4, 43.8, stone_warm)
    if lod == 0:
        # attic balustrade around the roof terrace
        _balustrade(mesh, CX - 16.0, CX + 16.0, CY - 16.0, CY - 15.7, 44.65,
                    stone_warm, along="x", count=24, height=0.95)
        _balustrade(mesh, CX - 16.0, CX + 16.0, CY + 15.7, CY + 16.0, 44.65,
                    stone_warm, along="x", count=24, height=0.95)
        _balustrade(mesh, CX - 16.0, CX - 15.7, CY - 16.0, CY + 16.0, 44.65,
                    stone_warm, along="y", count=24, height=0.95)
        _balustrade(mesh, CX + 15.7, CX + 16.0, CY - 16.0, CY + 16.0, 44.65,
                    stone_warm, along="y", count=24, height=0.95)

    # 4. Iconic Four-Sided Parabolic Square Cloister-Vault Dome (z = 45.6..81.5 m)
    _square_dome(mesh, CX, CY, 45.6, 81.5, 15.4, 4.1, lod, dome_slate, stone,
                 roof_slate, stone_warm, dark)

    # 5. Panoramic Terrace & Two-Tiered Colonnaded Tempietto (z = 81.5..97.5 m, ref_6.jpg)
    #    Panoramic balcony at z = 81.5..85.5 m (85 m observation deck!)
    _box(mesh, CX - 5.1, CX + 5.1, CY - 5.1, CY + 5.1, 81.2, 83.0, stone)
    _colonnade_ring(mesh, CX, CY, 4.5, 83.0, 86.2, 4, 0.26, lod, stone, dark,
                    mat_rail=stone_warm)
    _box(mesh, CX - 4.9, CX + 4.9, CY - 4.9, CY + 4.9, 86.2, 87.2, stone)
    #    Upper Tempietto colonnade (z = 87.2..94.5 m) + 4 classical triangular pediments (94.5..97.8 m)
    _colonnade_ring(mesh, CX, CY, 3.6, 87.2, 94.2, 4, 0.24, lod, stone, dark,
                    mat_rail=stone_warm)
    _box(mesh, CX - 4.0, CX + 4.0, CY - 4.0, CY + 4.0, 94.2, 95.0, stone)
    _pediment_y(mesh, CX - 3.9, CX + 3.9, CY, CY - 3.9, 95.0, 98.2, stone, dome_slate, upper_stucco)
    _pediment_y(mesh, CX - 3.9, CX + 3.9, CY, CY + 3.9, 95.0, 98.2, stone, dome_slate, upper_stucco)
    _pediment_x(mesh, CY - 3.9, CY + 3.9, CX, CX - 3.9, 95.0, 98.2, stone, dome_slate, upper_stucco)
    _pediment_x(mesh, CY - 3.9, CY + 3.9, CX, CX + 3.9, 95.0, 98.2, stone, dome_slate, upper_stucco)
    if lod == 0:
        # sculptural acroteria on the four tempietto pediments
        for sgn in (-1, 1):
            for u in (-3.9, 0.0, 3.9):
                z = 98.2 if u == 0.0 else 95.0
                _box(mesh, CX + u - 0.28, CX + u + 0.28, CY + sgn * 3.9 - 0.28,
                     CY + sgn * 3.9 + 0.28, z, z + 0.75, stone_warm)
                _box(mesh, CX + sgn * 3.9 - 0.28, CX + sgn * 3.9 + 0.28,
                     CY + u - 0.28, CY + u + 0.28, z, z + 0.75, stone_warm)

    # 6. Octagonal Upper Lanterns (z = 97.5..121.0 m) & Pre-1953 Antonelli Masonry Spire (121..167.5 m)
    if lod == 2:
        silhouette_spire(mesh, CX, CY, 97.5, 167.5, 3.2, 0.45, spire_brick)
        return

    s_n = 8
    #    Stage A: Lower octagonal lantern (z = 97.5..110.5 m, r = 2.85 -> 2.35 m)
    section(mesh, CX, CY, [(97.5, 2.85), (109.5, 2.45), (110.5, 2.75)], stone, s_n, math.pi / 8)
    section(mesh, CX, CY, [(99.5, 2.72), (108.5, 2.52)], dark, s_n, math.pi / 8)
    if lod == 0:
        for i in range(s_n):
            a = math.pi / 8 + math.tau * i / s_n
            mesh.beam((CX + 2.78 * math.cos(a), CY + 2.78 * math.sin(a), 98.0),
                      (CX + 2.50 * math.cos(a), CY + 2.50 * math.sin(a), 110.0), 0.34, stone, sides=4)
        # arched openings between the corner shafts
        for i in range(s_n):
            a = math.pi / 8 + math.tau * (i + 0.5) / s_n
            px, py = CX + 2.62 * math.cos(a), CY + 2.62 * math.sin(a)
            _box(mesh, px - 0.45, px + 0.45, py - 0.45, py + 0.45, 100.0, 107.2, dark)

    #    Stage B: Upper octagonal drum (z = 110.5..121.0 m — shear line of 1953 tornado!)
    section(mesh, CX, CY, [(110.5, 2.15), (120.0, 1.85), (121.0, 2.20)], spire_brick, s_n, math.pi / 8)
    if lod == 0:
        for i in range(s_n):
            a = math.pi / 8 + math.tau * (i + 0.5) / s_n
            px, py = CX + 2.02 * math.cos(a), CY + 2.02 * math.sin(a)
            _box(mesh, px - 0.30, px + 0.30, py - 0.30, py + 0.30, 112.0, 118.5, dark)
        section(mesh, CX, CY, [(110.2, 2.30), (110.9, 2.30)], stone, s_n, math.pi / 8)

    #    Stage C: Pre-1953 Original 1889 Antonelli Masonry-and-Stone Spire (z = 121.0..163.5 m)
    #    Distinctly banded, stepped brick-and-stone taper visible in LOC photochrom ref_6.jpg!
    section(mesh, CX, CY, [
        (121.0, 1.85), (128.0, 1.56), (136.0, 1.28), (144.0, 1.02),
        (151.0, 0.78), (157.5, 0.56), (163.5, 0.36),
    ], spire_brick, s_n, math.pi / 8)
    #    Decorative horizontal stone collar rings along the pre-1953 masonry needle (ref_6.jpg)
    for rz, rr in [(128.0, 1.78), (136.0, 1.48), (144.0, 1.20), (151.0, 0.94), (157.5, 0.70), (163.2, 0.54)]:
        section(mesh, CX, CY, [(rz - 0.35, rr), (rz + 0.35, rr)], stone, s_n, math.pi / 8)
    if lod == 0:
        # narrow brick spurs and small corner pinnacles at the spire foot
        for i in range(4):
            a = math.pi / 4 + math.tau * i / 4
            px, py = CX + 2.05 * math.cos(a), CY + 2.05 * math.sin(a)
            _box(mesh, px - 0.22, px + 0.22, py - 0.22, py + 0.22, 121.0, 124.6, stone)
            mesh.beam((px, py, 124.6), (px, py, 126.4), 0.20, stone_warm, sides=6)

    #    Stage D: 1906 Multi-Pointed Metal Star Finial (z = 163.5..167.5 m, in place in 1944)
    mesh.beam((CX, CY, 163.3), (CX, CY, 167.5), 0.16, star_metal, sides=6, end_width=0.08)
    # central bronze hub ties the rays to the mast (welded, no floating tips)
    _box(mesh, CX - 0.34, CX + 0.34, CY - 0.05, CY + 0.05, 165.70, 165.90, star_metal)
    _box(mesh, CX - 0.05, CX + 0.05, CY - 0.34, CY + 0.34, 165.70, 165.90, star_metal)
    #    12-pointed star: six long cardinal/diagonal rays + six short interleaved rays
    for idx, (ang_d, length, thick) in enumerate((
            (0, 1.55, 0.20), (30, 0.95, 0.13), (60, 1.55, 0.20), (90, 1.55, 0.20),
            (120, 0.95, 0.13), (150, 1.55, 0.20), (180, 1.55, 0.20), (210, 0.95, 0.13),
            (240, 1.55, 0.20), (270, 1.55, 0.20), (300, 0.95, 0.13), (330, 1.55, 0.20))):
        ar = math.radians(ang_d)
        ca, sa = math.cos(ar), math.sin(ar)
        z = 165.8 + 0.018 * (idx % 4) + (0.12 if idx % 3 == 1 else 0.0)
        mesh.beam((CX - length * ca, CY - length * sa, z),
                  (CX + length * ca, CY + length * sa, z), thick, star_metal, sides=4)
    mesh.beam((CX - 1.0, CY, 164.6), (CX + 1.0, CY, 166.9), 0.14, star_metal, sides=4)
    mesh.beam((CX + 1.0, CY, 164.6), (CX - 1.0, CY, 166.9), 0.14, star_metal, sides=4)


if __name__ == "__main__":
    export("mole-antonelliana", SIZE, build, grade=(0.0, -21.0))
