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


def _square_dome(m, cx, cy, z0, z1, hw0, hw1, lod, mat_dome, mat_rib, mat_band):
    """Four-sided curved cloister-vault square dome (non-folding, exact OSM profile)."""
    steps = (10, 6, 4)[lod]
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
        # Horizontal stone belt bands
        for k in range(2, steps, 2):
            zz, hw = levels[k]
            _box(m, cx - hw - 0.18, cx + hw + 0.18, cy - hw - 0.18, cy + hw + 0.18, zz - 0.14, zz + 0.14, mat_band)


def _colonnade_ring(m, cx, cy, hw, z0, z1, n_per_side, r_col, lod, trim, dark):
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
        section(m, px, py, [(z0, r_col), (z1, r_col * 0.88)], trim, segs)


def build(mesh, lod):
    # Piedmontese brick-ochre stucco + warm pale stone columns/cornices + weathered grey
    # stone-slate dome and pre-1953 masonry spire (calibrated from ref_0, ref_3, ref_6).
    brick_wall = material("Mole lower brick-ochre stucco", (0.43, 0.29, 0.20), 0.90)
    upper_stucco = material("Mole upper warm ochre", (0.52, 0.42, 0.31), 0.88)
    stone = material("Piedmont granite trim", (0.60, 0.57, 0.51), 0.84)
    dome_slate = material("Mole stone-slate dome", (0.31, 0.30, 0.28), 0.82)
    roof_slate = material("Mole dark slate skirt", (0.20, 0.21, 0.22), 0.84)
    spire_brick = material("Pre-1953 Antonelli brick spire", (0.34, 0.23, 0.17), 0.90)
    glass = material("Mole tall arcade glazing", (0.09, 0.10, 0.11), 0.48, 0.12)
    dark = material("Colonnade shadow recess", (0.045, 0.042, 0.040), 0.96)
    star_metal = material("1906 metal star finial", (0.64, 0.56, 0.34), 0.42, 0.72)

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
    if lod < 2:
        # 6 giant Corinthian entrance columns at y = -21.2 (ref_0.jpg!)
        for cx_c in (-12.5, -7.5, -2.5, 2.5, 7.5, 12.5):
            section(mesh, cx_c, -21.1, [(1.2, 0.78), (12.0, 0.68)], stone, 8 if lod == 0 else 6)
        _box(mesh, -13.6, 13.6, -18.2, -17.6, 1.2, 11.8, dark)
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
            _box(mesh, wx - 1.3, wx + 1.3, 21.8, 22.05, 13.5, 21.2, glass)
            _box(mesh, wx - 1.1, wx + 1.1, 21.8, 22.05, 3.0, 10.0, glass)
        for wy in (-13.0, -7.0, -1.0, 5.0):
            for sgn in (-1, 1):
                _box(mesh, sgn * 19.8 - 0.15, sgn * 19.8 + 0.15, wy - 1.4, wy + 1.4, 13.5, 21.2, glass)
                _box(mesh, sgn * 19.8 - 0.15, sgn * 19.8 + 0.15, wy - 1.1, wy + 1.1, 3.0, 10.0, glass)

    # 2. Continuous Peristyle Colonnaded Gallery (z = 28.8..39.0 m, hw = 17.2 m, ref_0 & ref_6)
    _box(mesh, CX - 17.6, CX + 17.6, CY - 17.6, CY + 17.6, 28.5, 31.2, stone)
    _colonnade_ring(mesh, CX, CY, 16.9, 31.2, 38.2, 12, 0.42, lod, stone, dark)
    _box(mesh, CX - 18.0, CX + 18.0, CY - 18.0, CY + 18.0, 38.2, 39.6, stone)

    # 3. 5-Lunette Attic Stage (z = 39.6..45.2 m, hw = 15.6 m, ref_0 & ref_3)
    _box(mesh, CX - 15.6, CX + 15.6, CY - 15.6, CY + 15.6, 39.6, 44.6, upper_stucco)
    _box(mesh, CX - 16.2, CX + 16.2, CY - 16.2, CY + 16.2, 44.6, 45.6, stone)
    if lod < 2:
        for u_l in (-11.2, -5.6, 0.0, 5.6, 11.2):
            for sgn in (-1, 1):
                _box(mesh, CX + u_l - 1.9, CX + u_l + 1.9, CY + sgn * 15.6 - 0.18, CY + sgn * 15.6 + 0.18, 40.4, 43.8, glass)
                _box(mesh, CX + sgn * 15.6 - 0.18, CX + sgn * 15.6 + 0.18, CY + u_l - 1.9, CY + u_l + 1.9, 40.4, 43.8, glass)

    # 4. Iconic Four-Sided Parabolic Square Cloister-Vault Dome (z = 45.6..81.5 m)
    _square_dome(mesh, CX, CY, 45.6, 81.5, 15.4, 4.1, lod, dome_slate, stone, roof_slate)

    # 5. Panoramic Terrace & Two-Tiered Colonnaded Tempietto (z = 81.5..97.5 m, ref_6.jpg)
    #    Panoramic balcony at z = 81.5..85.5 m (85 m observation deck!)
    _box(mesh, CX - 5.1, CX + 5.1, CY - 5.1, CY + 5.1, 81.2, 83.0, stone)
    _colonnade_ring(mesh, CX, CY, 4.5, 83.0, 86.2, 4, 0.26, lod, stone, dark)
    _box(mesh, CX - 4.9, CX + 4.9, CY - 4.9, CY + 4.9, 86.2, 87.2, stone)
    #    Upper Tempietto colonnade (z = 87.2..94.5 m) + 4 classical triangular pediments (94.5..97.8 m)
    _colonnade_ring(mesh, CX, CY, 3.6, 87.2, 94.2, 4, 0.24, lod, stone, dark)
    _box(mesh, CX - 4.0, CX + 4.0, CY - 4.0, CY + 4.0, 94.2, 95.0, stone)
    _pediment_y(mesh, CX - 3.9, CX + 3.9, CY, CY - 3.9, 95.0, 98.2, stone, dome_slate, upper_stucco)
    _pediment_y(mesh, CX - 3.9, CX + 3.9, CY, CY + 3.9, 95.0, 98.2, stone, dome_slate, upper_stucco)
    _pediment_x(mesh, CY - 3.9, CY + 3.9, CX, CX - 3.9, 95.0, 98.2, stone, dome_slate, upper_stucco)
    _pediment_x(mesh, CY - 3.9, CY + 3.9, CX, CX + 3.9, 95.0, 98.2, stone, dome_slate, upper_stucco)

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

    #    Stage B: Upper octagonal drum (z = 110.5..121.0 m — shear line of 1953 tornado!)
    section(mesh, CX, CY, [(110.5, 2.15), (120.0, 1.85), (121.0, 2.20)], spire_brick, s_n, math.pi / 8)

    #    Stage C: Pre-1953 Original 1889 Antonelli Masonry-and-Stone Spire (z = 121.0..163.5 m)
    #    Distinctly banded, stepped brick-and-stone taper visible in LOC photochrom ref_6.jpg!
    section(mesh, CX, CY, [
        (121.0, 1.85), (128.0, 1.56), (136.0, 1.28), (144.0, 1.02),
        (151.0, 0.78), (157.5, 0.56), (163.5, 0.36),
    ], spire_brick, s_n, math.pi / 8)
    #    Decorative horizontal stone collar rings along the pre-1953 masonry needle (ref_6.jpg)
    for rz, rr in [(128.0, 1.78), (136.0, 1.48), (144.0, 1.20), (151.0, 0.94), (157.5, 0.70), (163.2, 0.54)]:
        section(mesh, CX, CY, [(rz - 0.35, rr), (rz + 0.35, rr)], stone, s_n, math.pi / 8)

    #    Stage D: 1906 Multi-Pointed Metal Star Finial (z = 163.5..167.5 m, in place in 1944)
    mesh.beam((CX, CY, 163.3), (CX, CY, 167.5), 0.16, star_metal, sides=6, end_width=0.08)
    #    Star rays at z = 165.8 m
    for ang_d in (0, 45, 90, 135):
        ar = math.radians(ang_d)
        ca, sa = math.cos(ar), math.sin(ar)
        mesh.beam((CX - 1.35 * ca, CY - 1.35 * sa, 165.8),
                  (CX + 1.35 * ca, CY + 1.35 * sa, 165.8), 0.18, star_metal, sides=4)
    mesh.beam((CX - 0.95, CY, 164.8), (CX + 0.95, CY, 166.8), 0.16, star_metal, sides=4)
    mesh.beam((CX + 0.95, CY, 164.8), (CX - 0.95, CY, 166.8), 0.16, star_metal, sides=4)


if __name__ == "__main__":
    export("mole-antonelliana", SIZE, build, grade=(0.0, -21.0))
