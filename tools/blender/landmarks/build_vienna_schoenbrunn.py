"""Schloss Schoenbrunn (Schoenbrunn Palace), Vienna — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Imperial Habsburg Baroque summer palace by Johann Bernhard Fischer von Erlach
and Nikolaus Pacassi (1696-1749). Published dimensions: ~184 m grand east-west
facade, 60 m deep flanking Cour d'Honneur (Ehrenhof) wings, central Great
Gallery risalit with raised attic pavilion (~26.5 m) and sweeping twin outdoor
staircase, painted in signature 'Schoenbrunner Gelb' ochre with dark green
window shutters and classical balustrade parapets.

Mid-1944 state:
- Standing intact in mid-1944 (the main palace escaped earlier raids; the
  direct bomb strike that tore through the central wing roof over the Great
  Gallery occurred on 19 February 1945). Plain Baroque architectural exterior
  only; no flags or insignia.

OSM anchor: way/8756754 in austria-261201.osm.pbf (7,559.0 m2, oriented
envelope 184.554 x 60.832 m, +X bearing 95.1971 deg E along the main palace
axis, +Y north Cour d'Honneur facade with sweeping twin staircase, -Y south
parterre garden facade).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_origin 199.26 m
MSL, footprint span 7.79 m from 194.08 to 201.87 m). Deep -12.0 m rusticated
base footings prevent floating across the 185 m length.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (184.554, 60.832)
BASE = -12.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _hip_roof(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, *, inset_x=4.5, inset_y=4.5):
    """Baroque mansard/hipped roof block cleanly tapered inward."""
    ix = min(inset_x, (x1 - x0) * 0.42)
    iy = min(inset_y, (y1 - y0) * 0.42)
    lo = [(x0, y0, z_eave), (x1, y0, z_eave), (x1, y1, z_eave), (x0, y1, z_eave)]
    hi = [(x0 + ix, y0 + iy, z_ridge), (x1 - ix, y0 + iy, z_ridge),
          (x1 - ix, y1 - iy, z_ridge), (x0 + ix, y1 - iy, z_ridge)]
    m.prism(lo, hi, mat_roof)


def _window_row_y(m, x0, x1, y_wall, ny, z_specs, spacing, mat_shutter, mat_pilaster, lod):
    """Baroque green-shuttered windows + classical pilaster rhythm along X-running wall."""
    if lod == 2:
        return
    count = max(2, int((x1 - x0) / spacing))
    off = 0.08 * ny
    for z0, h, w in z_specs:
        for k in range(count):
            cx = x0 + (x1 - x0) * ((k + 0.5) / count)
            hw = w * 0.5
            pts = [
                (cx - hw, y_wall + off, z0), (cx + hw, y_wall + off, z0),
                (cx + hw, y_wall + off, z0 + h), (cx - hw, y_wall + off, z0 + h),
            ]
            m.add(pts, [(0, 1, 2, 3) if ny < 0 else (1, 0, 3, 2)], mat_shutter)
    # Vertical Baroque pilasters between bays on LOD0
    if lod == 0 and mat_pilaster is not None:
        for k in range(count + 1):
            px = x0 + (x1 - x0) * (k / count)
            _box(m, px - 0.32, px + 0.32,
                 y_wall + (0.0 if ny > 0 else -0.28),
                 y_wall + (0.28 if ny > 0 else 0.0),
                 6.0, 18.8, mat_pilaster)


def _window_row_x(m, y0, y1, x_wall, nx, z_specs, spacing, mat_shutter, lod):
    if lod == 2:
        return
    count = max(2, int((y1 - y0) / spacing))
    off = 0.08 * nx
    for z0, h, w in z_specs:
        for k in range(count):
            cy = y0 + (y1 - y0) * ((k + 0.5) / count)
            hw = w * 0.5
            pts = [
                (x_wall + off, cy - hw, z0), (x_wall + off, cy + hw, z0),
                (x_wall + off, cy + hw, z0 + h), (x_wall + off, cy - hw, z0 + h),
            ]
            m.add(pts, [(0, 1, 2, 3) if nx > 0 else (1, 0, 3, 2)], mat_shutter)


def build(m, lod):
    # Calibrated Schoenbrunner Gelb ochre stucco + dark green shutters (ref_5.jpg & ref_6.jpg)
    mats = {
        "yellow": material("SchoenbrunnYellow", (0.54, 0.41, 0.18), 0.88),
        "yellow_base": material("SchoenbrunnRusticated", (0.45, 0.35, 0.16), 0.91),
        "trim": material("SchoenbrunnCreamTrim", (0.64, 0.56, 0.38), 0.86),
        "stone": material("SchoenbrunnStairStone", (0.58, 0.55, 0.49), 0.86),
        "shutter": material("SchoenbrunnGreenShutter", (0.07, 0.13, 0.08), 0.82),
        "roof": material("SchoenbrunnDarkRoof", (0.18, 0.13, 0.11), 0.86),
        "copper": material("SchoenbrunnCopperTrim", (0.14, 0.31, 0.23), 0.54, metallic=0.35),
    }
    yellow = mats["yellow"]
    y_base = mats["yellow_base"]
    trim = mats["trim"]
    stone = mats["stone"]
    shutter = mats["shutter"]
    roof = mats["roof"]

    # Standard 3-storey Baroque window rhythm: ground rusticated, tall piano nobile, mezzanine
    win_3 = [(1.6, 3.0, 1.5), (7.0, 5.2, 1.8), (13.8, 3.2, 1.6)]

    # --- 1. Main Central Corps de Logis (x = -50.1..+49.3, y = -25.7..-6.1) ---
    _box(m, -50.1, 49.3, -25.7, -6.1, BASE, 5.8, y_base)
    _box(m, -50.1, 49.3, -25.7, -6.1, 5.8, 19.2, yellow)
    # Classical string course, projecting eaves cornice & roof balustrade parapet
    _box(m, -50.5, 49.7, -26.1, -5.7, 5.5, 6.2, trim)
    _box(m, -50.6, 49.8, -26.2, -5.6, 18.8, 19.7, trim)
    _box(m, -50.2, 49.4, -25.8, -6.0, 19.7, 21.0, stone)
    # Hipped dark roof tucked cleanly behind the Baroque parapet
    _hip_roof(m, -49.5, 48.7, -25.0, -6.8, 19.7, 24.4, roof, inset_x=4.5, inset_y=4.5)

    # Flanking Corps de Logis facades (west & east of central risalit)
    for x0, x1 in ((-49.0, -20.0), (20.0, 48.5)):
        _window_row_y(m, x0, x1, -25.7, -1, win_3, 4.2, shutter, trim, lod)
        _window_row_y(m, x0, x1, -6.1, 1, win_3, 4.2, shutter, trim, lod)

    # --- 2. Central Great Gallery Risalit & Raised 4th-Storey Attic Pavilion (x = -19.2..+19.2) ---
    # South garden projection to y = -29.7, north Cour d'Honneur projection to y = -2.8
    _box(m, -19.2, 19.2, -29.6, -2.8, BASE, 5.8, y_base)
    _box(m, -19.2, 19.2, -29.6, -2.8, 5.8, 20.0, yellow)
    _box(m, -19.6, 19.6, -30.0, -2.4, 19.6, 20.6, trim)
    # Raised 4th-storey Baroque attic belvedere (z = 20.4 .. 25.4 m + stone balustrade to 26.8 m — ref_6.jpg!)
    _box(m, -16.8, 16.8, -27.2, -5.2, 20.4, 25.4, yellow)
    _box(m, -17.2, 17.2, -27.6, -4.8, 25.1, 25.9, trim)
    _box(m, -16.9, 16.9, -27.3, -5.1, 25.9, 27.1, stone)
    _hip_roof(m, -16.2, 16.2, -26.5, -5.9, 25.9, 28.4, roof, inset_x=3.5, inset_y=3.5)

    # Central risalit windows (piano nobile + attic storey)
    _window_row_y(m, -17.5, 17.5, -29.6, -1, win_3, 4.4, shutter, trim, lod)
    _window_row_y(m, -17.5, 17.5, -2.8, 1, win_3, 4.4, shutter, trim, lod)
    _window_row_y(m, -15.5, 15.5, -27.2, -1, [(21.2, 3.0, 1.8)], 4.4, shutter, trim, lod)
    _window_row_y(m, -15.5, 15.5, -5.2, 1, [(21.2, 3.0, 1.8)], 4.4, shutter, trim, lod)

    # Iconic North Cour d'Honneur Sweeping Twin Baroque Entrance Staircase (y = -2.8 .. +5.6 — ref_6.jpg!)
    # Open columned carriage porch below landing deck at z = 6.2 m
    _box(m, -13.5, 13.5, -2.8, 1.4, BASE, 0.2, stone)
    _box(m, -13.2, 13.2, -2.8, 0.4, 0.2, 5.6, mats["shutter"])
    for cx in (-11.2, -7.2, -3.2, 3.2, 7.2, 11.2):
        _box(m, cx - 0.55, cx + 0.55, 0.4, 1.4, 0.0, 5.8, stone)
    _box(m, -13.8, 13.8, -2.8, 1.6, 5.6, 7.0, stone)
    # Twin angled descending stair ramps flanking left (-X) and right (+X) out to y = +5.6
    for sgn in (-1, 1):
        m.prism(
            [(sgn * 10.5, 1.2, BASE), (sgn * 16.5, 1.2, BASE),
             (sgn * 15.5, 5.6, BASE), (sgn * 11.2, 5.6, BASE)],
            [(sgn * 10.5, 1.2, 6.0), (sgn * 16.5, 1.2, 5.0),
             (sgn * 15.5, 5.6, 1.2), (sgn * 11.2, 5.6, 1.2)],
            stone,
        )

    # --- 3. Inner Courtyard Link Pavilions (matching OSM pts 31..33 & 85..87: y = -6.2..+7.6) ---
    for x0, x1 in ((-52.7, -35.5), (36.1, 52.6)):
        _box(m, x0, x1, -6.2, 7.6, BASE, 5.8, y_base)
        _box(m, x0, x1, -6.2, 7.6, 5.8, 19.2, yellow)
        _box(m, x0 - 0.3, x1 + 0.3, -6.5, 7.9, 18.8, 19.7, trim)
        _box(m, x0, x1, -6.2, 7.6, 19.7, 20.9, stone)
        _hip_roof(m, x0 + 0.6, x1 - 0.6, -5.6, 7.0, 19.7, 24.0, roof, inset_x=3.5, inset_y=3.5)
        _window_row_y(m, x0 + 1.0, x1 - 1.0, 7.6, 1, win_3, 4.0, shutter, trim, lod)

    # --- 4. Twin Grand Forward Flanking Wings with Recessed Interior Courtyards ---
    # Each wing (West x=-92.1..-52.6, East x=+52.5..+92.2) frames a Baroque light-court with
    # 4 separate pitched roofs (never a single broad flat roof slab!)
    for x0, x1, y0, y1 in (
        (-92.1, -52.6, -23.7, 30.4),
        (52.5, 92.2, -24.1, 30.4),
    ):
        # Recessed courtyard base inside wing
        _box(m, x0 + 10.5, x1 - 10.5, y0 + 10.5, y1 - 10.5, BASE, 0.2, stone)
        # Four perimeter ranges around the wing courtyard
        ranges = [
            (x0, x1, y0, y0 + 11.5),      # South range
            (x0, x1, y1 - 11.5, y1),      # North range
            (x0, x0 + 11.5, y0, y1),      # Outer/West range
            (x1 - 11.5, x1, y0, y1),      # Inner/East range
        ]
        for rx0, rx1, ry0, ry1 in ranges:
            _box(m, rx0, rx1, ry0, ry1, BASE, 5.8, y_base)
            _box(m, rx0, rx1, ry0, ry1, 5.8, 19.2, yellow)
            _box(m, rx0 - 0.3, rx1 + 0.3, ry0 - 0.3, ry1 + 0.3, 5.5, 6.2, trim)
            _box(m, rx0 - 0.35, rx1 + 0.35, ry0 - 0.35, ry1 + 0.35, 18.8, 19.7, trim)
            _box(m, rx0, rx1, ry0, ry1, 19.7, 21.0, stone)
            _hip_roof(m, rx0 + 0.5, rx1 - 0.5, ry0 + 0.5, ry1 - 0.5, 19.7, 24.4, roof, inset_x=4.5, inset_y=4.5)
    # South corner garden projections matching OSM pts 2..6 & 21..25
    for x0, x1, y0, y1 in (
        (-89.1, -50.1, -30.4, -23.5),
        (49.3, 87.2, -28.7, -23.9),
    ):
        _box(m, x0, x1, y0, y1, BASE, 5.8, y_base)
        _box(m, x0, x1, y0, y1, 5.8, 19.2, yellow)
        _box(m, x0 - 0.3, x1 + 0.3, y0 - 0.3, y1 + 0.3, 5.5, 6.2, trim)
        _box(m, x0 - 0.35, x1 + 0.35, y0 - 0.35, y1 + 0.35, 18.8, 19.7, trim)
        _box(m, x0, x1, y0, y1, 19.7, 21.0, stone)
        _hip_roof(m, x0 + 0.5, x1 - 0.5, y0 + 0.5, y1 - 0.5, 19.7, 23.6, roof, inset_x=3.5, inset_y=2.5)

    # Rhythmic green-shuttered Baroque windows on both Grand Flanking Wings
    _window_row_y(m, -88.0, -51.0, -30.4, -1, win_3, 4.4, shutter, trim, lod)
    _window_row_y(m, -91.0, -53.5, 30.4, 1, win_3, 4.4, shutter, trim, lod)
    _window_row_y(m, 50.5, 86.5, -28.7, -1, win_3, 4.4, shutter, trim, lod)
    _window_row_y(m, 53.5, 91.0, 30.4, 1, win_3, 4.4, shutter, trim, lod)
    _window_row_x(m, -22.5, 29.0, -92.1, -1, win_3, 4.8, shutter, lod)
    _window_row_x(m, -23.0, 29.0, 92.2, 1, win_3, 4.8, shutter, lod)
    _window_row_x(m, 8.5, 29.0, -52.6, 1, win_3, 4.6, shutter, lod)
    _window_row_x(m, 8.5, 29.0, 52.5, -1, win_3, 4.6, shutter, lod)

    # Classical parapet vases/urn pedestals along central attic & wing cornices (LOD0)
    if lod == 0:
        for px in (-80, -65, -42, -28, -14, -6, 6, 14, 28, 42, 65, 80):
            pz = 27.1 if abs(px) <= 16 else 21.0
            py_n = -5.1 if abs(px) <= 16 else (30.1 if abs(px) >= 54 else -6.0)
            py_s = -27.2 if abs(px) <= 16 else (-29.5 if abs(px) >= 54 else -25.7)
            _box(m, px - 0.45, px + 0.45, py_n - 0.45, py_n + 0.45, pz, pz + 1.5, stone)
            _box(m, px - 0.45, px + 0.45, py_s - 0.45, py_s + 0.45, pz, pz + 1.5, stone)


export("vienna-schoenbrunn", SIZE, build, grade=(0.0, -15.0))
