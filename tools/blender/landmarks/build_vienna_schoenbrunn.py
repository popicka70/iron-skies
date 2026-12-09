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


def _course_ring(m, x0, x1, y0, y1, z, mat, *, thick=0.13, proud=0.10):
    """Thin projecting string course around a rectangular block."""
    _box(m, x0 - proud, x1 + proud, y0 - proud, y0 + thick, z, z + 0.14, mat)
    _box(m, x0 - proud, x1 + proud, y1 - thick, y1 + proud, z, z + 0.14, mat)
    _box(m, x0 - proud, x0 + thick, y0, y1, z, z + 0.14, mat)
    _box(m, x1 - thick, x1 + proud, y0, y1, z, z + 0.14, mat)


def _stepped_pediment(m, cx, cy, half, depth, z0, rise, mat, lod, *, axis="x"):
    """Smooth-reading stepped triangular pediment / broken gable."""
    n = (8, 5, 3)[lod]
    if axis == "x":
        for i in range(n):
            w = 2.0 * half * (1.0 - i / n)
            z = z0 + rise * i / n
            _box(m, cx - w * 0.5, cx + w * 0.5, cy - depth * 0.5, cy + depth * 0.5,
                 z0, z + rise / n + 0.02, mat)
    else:
        for i in range(n):
            w = 2.0 * half * (1.0 - i / n)
            z = z0 + rise * i / n
            _box(m, cx - depth * 0.5, cx + depth * 0.5, cy - w * 0.5, cy + w * 0.5,
                 z0, z + rise / n + 0.02, mat)


def _balustrade(m, x0, x1, y, z, ny, mat, lod, *, spacing=1.25):
    """Row of turned-looking balusters and a coping rail along an X-running parapet."""
    if lod != 0:
        return
    _box(m, x0, x1, y - 0.14, y + 0.14, z, z + 0.16, mat)
    x = x0 + spacing * 0.5
    while x < x1:
        _box(m, x - 0.13, x + 0.13, y - 0.10, y + 0.10, z + 0.16, z + 0.78, mat)
        _box(m, x - 0.17, x + 0.17, y - 0.13, y + 0.13, z + 0.34, z + 0.50, mat)
        x += spacing
    _box(m, x0, x1, y - 0.16, y + 0.16, z + 0.78, z + 0.94, mat)


def _urn(m, x, y, z, mat, lod):
    """Small allegorical vase / trophy silhouette on the parapet."""
    _box(m, x - 0.34, x + 0.34, y - 0.34, y + 0.34, z, z + 0.22, mat)
    _box(m, x - 0.20, x + 0.20, y - 0.20, y + 0.20, z + 0.22, z + 0.95, mat)
    _box(m, x - 0.32, x + 0.32, y - 0.32, y + 0.32, z + 0.95, z + 1.20, mat)
    if lod == 0:
        _box(m, x - 0.10, x + 0.10, y - 0.10, y + 0.10, z + 1.20, z + 1.40, mat)


def _chimney(m, x, y, z_roof, mat, lod, *, height=2.2, w=0.9):
    _box(m, x - w * 0.5, x + w * 0.5, y - w * 0.5, y + w * 0.5,
         z_roof - 0.7, z_roof + height, mat)
    _box(m, x - w * 0.62, x + w * 0.62, y - w * 0.62, y + w * 0.62,
         z_roof + height, z_roof + height + 0.22, mat)


def _dormer(m, x, y, z, mat_roof, mat_stone, lod, *, w=1.4, h=1.3, depth=0.7):
    _box(m, x - w * 0.5, x + w * 0.5, y - depth * 0.5, y + depth * 0.5,
         z, z + h, mat_stone)
    _box(m, x - w * 0.42, x + w * 0.42, y - depth * 0.58, y + depth * 0.58,
         z + h, z + h + 0.42, mat_roof)


def _window_row_y(m, x0, x1, y_wall, ny, z_specs, spacing, mat_shutter, mat_pilaster, lod,
                  mat_trim=None, mat_glass=None):
    """Baroque recessed glazing, green shutters, white architraves and pilaster rhythm
    along an X-running wall. ny = +1 / -1 is the outward face direction."""
    if lod == 2:
        return
    count = max(2, int((x1 - x0) / spacing))
    if lod == 1:
        off = 0.07 * ny
        for z0, h, w in z_specs:
            for k in range(count):
                cx = x0 + (x1 - x0) * ((k + 0.5) / count)
                hw = w * 0.5
                m.add([(cx - hw, y_wall + off, z0), (cx + hw, y_wall + off, z0),
                       (cx + hw, y_wall + off, z0 + h), (cx - hw, y_wall + off, z0 + h)],
                      [(0, 1, 2, 3) if ny < 0 else (1, 0, 3, 2)], mat_shutter)
        return
    trim = mat_trim or mat_shutter
    glass = mat_glass or mat_shutter
    for z0, h, w in z_specs:
        for k in range(count):
            cx = x0 + (x1 - x0) * ((k + 0.5) / count)
            hw = w * 0.5
            # Dark recessed glazing at the back of the reveal.
            yg0 = y_wall + 0.01 * ny
            yg1 = y_wall + 0.07 * ny
            m.add([(cx - hw * 0.56, yg0, z0), (cx + hw * 0.56, yg0, z0),
                   (cx + hw * 0.56, yg0, z0 + h), (cx - hw * 0.56, yg0, z0 + h)],
                  [(0, 1, 2, 3) if ny < 0 else (1, 0, 3, 2)], glass)
            # Green shutters flanking the opening.
            for s in (-1.0, 1.0):
                scx = cx + s * (hw - w * 0.11)
                m.add([(scx - w * 0.11, y_wall + 0.08 * ny, z0),
                       (scx + w * 0.11, y_wall + 0.08 * ny, z0),
                       (scx + w * 0.11, y_wall + 0.08 * ny, z0 + h),
                       (scx - w * 0.11, y_wall + 0.08 * ny, z0 + h)],
                      [(0, 1, 2, 3) if ny < 0 else (1, 0, 3, 2)], mat_shutter)
            # Crisp white architrave: sill, lintel and jambs.
            ya = y_wall + 0.02 * ny
            yb = y_wall + 0.14 * ny
            lo, hi = min(ya, yb), max(ya, yb)
            _box(m, cx - hw - 0.12, cx + hw + 0.12, lo, hi, z0 - 0.14, z0, trim)
            _box(m, cx - hw - 0.12, cx + hw + 0.12, lo, hi, z0 + h, z0 + h + 0.20, trim)
            _box(m, cx - hw - 0.12, cx - hw, lo, hi, z0, z0 + h, trim)
            _box(m, cx + hw, cx + hw + 0.12, lo, hi, z0, z0 + h, trim)
    # Giant-order Corinthian pilasters between bays on LOD0.
    if lod == 0 and mat_pilaster is not None:
        for k in range(count + 1):
            px = x0 + (x1 - x0) * (k / count)
            ya = y_wall if ny > 0 else y_wall - 0.46
            yb = y_wall + 0.46 if ny > 0 else y_wall
            _box(m, px - 0.40, px + 0.40, ya, yb, 5.9, 6.7, mat_pilaster)       # base
            _box(m, px - 0.32, px + 0.32, ya + 0.08, yb - 0.08, 6.7, 18.0, mat_pilaster)
            _box(m, px - 0.46, px + 0.46, ya, yb, 18.0, 18.8, mat_pilaster)     # capital
            _box(m, px - 0.52, px + 0.52, ya + 0.02, yb - 0.02, 18.8, 19.05, mat_pilaster)


def _window_row_x(m, y0, y1, x_wall, nx, z_specs, spacing, mat_shutter, lod,
                  mat_trim=None, mat_glass=None):
    if lod == 2:
        return
    count = max(2, int((y1 - y0) / spacing))
    if lod == 1:
        off = 0.07 * nx
        for z0, h, w in z_specs:
            for k in range(count):
                cy = y0 + (y1 - y0) * ((k + 0.5) / count)
                hw = w * 0.5
                m.add([(x_wall + off, cy - hw, z0), (x_wall + off, cy + hw, z0),
                       (x_wall + off, cy + hw, z0 + h), (x_wall + off, cy - hw, z0 + h)],
                      [(0, 1, 2, 3) if nx > 0 else (1, 0, 3, 2)], mat_shutter)
        return
    trim = mat_trim or mat_shutter
    glass = mat_glass or mat_shutter
    for z0, h, w in z_specs:
        for k in range(count):
            cy = y0 + (y1 - y0) * ((k + 0.5) / count)
            hw = w * 0.5
            xg = x_wall + 0.01 * nx
            m.add([(xg, cy - hw * 0.56, z0), (xg, cy + hw * 0.56, z0),
                   (xg, cy + hw * 0.56, z0 + h), (xg, cy - hw * 0.56, z0 + h)],
                  [(0, 1, 2, 3) if nx > 0 else (1, 0, 3, 2)], glass)
            for s in (-1.0, 1.0):
                scy = cy + s * (hw - w * 0.11)
                m.add([(x_wall + 0.08 * nx, scy - w * 0.11, z0),
                       (x_wall + 0.08 * nx, scy + w * 0.11, z0),
                       (x_wall + 0.08 * nx, scy + w * 0.11, z0 + h),
                       (x_wall + 0.08 * nx, scy - w * 0.11, z0 + h)],
                      [(0, 1, 2, 3) if nx > 0 else (1, 0, 3, 2)], mat_shutter)
            xa = x_wall + 0.02 * nx
            xb = x_wall + 0.14 * nx
            lo, hi = min(xa, xb), max(xa, xb)
            _box(m, lo, hi, cy - hw - 0.12, cy + hw + 0.12, z0 - 0.14, z0, trim)
            _box(m, lo, hi, cy - hw - 0.12, cy + hw + 0.12, z0 + h, z0 + h + 0.20, trim)
            _box(m, lo, hi, cy - hw - 0.12, cy - hw, z0, z0 + h, trim)
            _box(m, lo, hi, cy + hw, cy + hw + 0.12, z0, z0 + h, trim)


def build(m, lod):
    # Calibrated Schoenbrunner Gelb ochre stucco + dark green shutters (ref_5.jpg & ref_6.jpg)
    mats = {
        "yellow": material("SchoenbrunnYellow", (0.54, 0.41, 0.18), 0.88),
        "yellow_base": material("SchoenbrunnRusticated", (0.45, 0.35, 0.16), 0.91),
        "trim": material("SchoenbrunnCreamTrim", (0.64, 0.56, 0.38), 0.86),
        "stone": material("SchoenbrunnStairStone", (0.58, 0.55, 0.49), 0.86),
        "stone_dk": material("SchoenbrunnPlinthStone", (0.40, 0.38, 0.33), 0.90),
        "shutter": material("SchoenbrunnGreenShutter", (0.07, 0.13, 0.08), 0.82),
        "glass": material("SchoenbrunnRecessedGlass", (0.045, 0.055, 0.065), 0.42,
                          metallic=0.12),
        "roof": material("SchoenbrunnDarkRoof", (0.18, 0.13, 0.11), 0.86),
        "copper": material("SchoenbrunnCopperTrim", (0.14, 0.31, 0.23), 0.54, metallic=0.35),
        "chimney": material("SchoenbrunnChimney", (0.34, 0.27, 0.19), 0.92),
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
    if lod == 0:
        for z in (1.25, 2.55, 3.85, 5.10):
            _course_ring(m, -50.1, 49.3, -25.7, -6.1, z, trim, thick=0.11, proud=0.09)
    _course_ring(m, -50.1, 49.3, -25.7, -6.1, -0.35, mats["stone_dk"], thick=0.18, proud=0.14)
    # Classical string course, projecting eaves cornice & roof balustrade parapet
    _box(m, -50.5, 49.7, -26.1, -5.7, 5.5, 6.2, trim)
    _box(m, -50.6, 49.8, -26.2, -5.6, 18.8, 19.7, trim)
    _box(m, -50.2, 49.4, -25.8, -6.0, 19.7, 21.0, stone)
    # Hipped dark roof tucked cleanly behind the Baroque parapet
    _hip_roof(m, -49.5, 48.7, -25.0, -6.8, 19.7, 24.4, roof, inset_x=4.5, inset_y=4.5)
    if lod < 2:
        # Copper ridge and hip caps, chimney stacks and dormers on the long roof.
        _box(m, -45.0, 44.0, -16.1, -15.7, 24.2, 24.55, mats["copper"])
        for x in (-44.0, -34.0, -24.0, -14.0, -4.0, 6.0, 16.0, 26.0, 36.0, 44.0):
            _chimney(m, x, -16.6, 24.4, mats["chimney"], lod, height=1.9, w=0.85)
        for x in (-40.0, -30.0, -20.0, 22.0, 32.0, 42.0):
            _dormer(m, x, -24.4, 21.1, roof, trim, lod, w=1.3, h=1.2, depth=0.6)

    # Flanking Corps de Logis facades (west & east of central risalit)
    for x0, x1 in ((-49.0, -20.0), (20.0, 48.5)):
        _window_row_y(m, x0, x1, -25.7, -1, win_3, 4.2, shutter, trim, lod, mat_trim=trim, mat_glass=mats["glass"])
        _window_row_y(m, x0, x1, -6.1, 1, win_3, 4.2, shutter, trim, lod, mat_trim=trim, mat_glass=mats["glass"])

    # --- 2. Central Great Gallery Risalit & Raised 4th-Storey Attic Pavilion (x = -19.2..+19.2) ---
    # South garden projection to y = -29.7, north Cour d'Honneur projection to y = -2.8
    _box(m, -19.2, 19.2, -29.6, -2.8, BASE, 5.8, y_base)
    _box(m, -19.2, 19.2, -29.6, -2.8, 5.8, 20.0, yellow)
    if lod == 0:
        for z in (1.25, 2.55, 3.85, 5.10):
            _course_ring(m, -19.2, 19.2, -29.6, -2.8, z, trim, thick=0.11, proud=0.09)
    _course_ring(m, -19.2, 19.2, -29.6, -2.8, -0.35, mats["stone_dk"], thick=0.18, proud=0.14)
    _box(m, -19.6, 19.6, -30.0, -2.4, 19.6, 20.6, trim)
    # Broad central risalit pediment over the garden facade (the attic/roof rises behind).
    _stepped_pediment(m, 0.0, -29.55, 17.2, 0.90, 20.55, 3.60, mats["yellow"], lod)
    if lod < 2:
        _box(m, -17.4, 17.4, -30.10, -29.35, 20.55, 20.95, trim)
        _box(m, -1.4, 1.4, -30.05, -29.40, 21.55, 23.05, mats["copper"])
        for x in (-17.3, 17.3):
            _urn(m, x, -29.55, 20.95, mats["stone"], lod)
    # Raised 4th-storey Baroque attic belvedere (z = 20.4 .. 25.4 m + stone balustrade to 26.8 m — ref_6.jpg!)
    _box(m, -16.8, 16.8, -27.2, -5.2, 20.4, 25.4, yellow)
    _box(m, -17.2, 17.2, -27.6, -4.8, 25.1, 25.9, trim)
    _box(m, -16.9, 16.9, -27.3, -5.1, 25.9, 27.1, stone)
    _hip_roof(m, -16.2, 16.2, -26.5, -5.9, 25.9, 28.4, roof, inset_x=3.5, inset_y=3.5)
    # Triangular pediments over the garden and courtyard attic facades.
    _stepped_pediment(m, 0.0, -27.05, 14.6, 0.85, 25.9, 2.50, mats["yellow"], lod)
    _stepped_pediment(m, 0.0, -5.35, 14.6, 0.85, 25.9, 2.50, mats["yellow"], lod)
    if lod < 2:
        # Pediment raking cornices and a tympanum oculus.
        for yy in (-27.48, -5.78):
            _box(m, -14.8, 14.8, yy - 0.10, yy + 0.10, 26.15, 26.55, trim)
            _box(m, -1.2, 1.2, yy - 0.12, yy + 0.12, 26.65, 27.45, mats["copper"])
        _box(m, -17.1, 17.1, -27.55, -26.55, 27.0, 27.18, trim)
        _box(m, -17.1, 17.1, -5.85, -4.85, 27.0, 27.18, trim)
        # Corner urns / trophies on the attic parapet.
        for x in (-16.9, 16.9):
            for y in (-27.2, -5.1):
                _urn(m, x, y, 27.1, mats["stone"], lod)

    # Central risalit windows (piano nobile + attic storey)
    _window_row_y(m, -17.5, 17.5, -29.6, -1, win_3, 4.4, shutter, trim, lod, mat_trim=trim, mat_glass=mats["glass"])
    _window_row_y(m, -17.5, 17.5, -2.8, 1, win_3, 4.4, shutter, trim, lod, mat_trim=trim, mat_glass=mats["glass"])
    _window_row_y(m, -15.5, 15.5, -27.2, -1, [(21.2, 3.0, 1.8)], 4.4, shutter, None, lod, mat_trim=trim, mat_glass=mats["glass"])
    _window_row_y(m, -15.5, 15.5, -5.2, 1, [(21.2, 3.0, 1.8)], 4.4, shutter, None, lod, mat_trim=trim, mat_glass=mats["glass"])

    # Iconic North Cour d'Honneur Sweeping Twin Baroque Entrance Staircase (y = -2.8 .. +5.6 — ref_6.jpg!)
    # Open columned carriage porch below landing deck at z = 6.2 m
    _box(m, -13.5, 13.5, -2.8, 1.4, BASE, 0.2, stone)
    _box(m, -13.2, 13.2, -2.8, 0.4, 0.2, 5.6, mats["shutter"])
    # Three-bay giant-order portico: column bases, shafts and Corinthian capitals.
    for cx in (-11.2, -7.2, -3.2, 3.2, 7.2, 11.2):
        _box(m, cx - 0.72, cx + 0.72, 0.20, 1.55, 0.0, 0.55, trim)
        _box(m, cx - 0.55, cx + 0.55, 0.40, 1.35, 0.55, 4.60, stone)
        _box(m, cx - 0.72, cx + 0.72, 0.30, 1.45, 4.60, 5.10, trim)
        _box(m, cx - 0.85, cx + 0.85, 0.24, 1.52, 5.10, 5.55, trim)
        if lod == 0:
            _box(m, cx - 0.10, cx + 0.10, 0.42, 1.32, 0.7, 4.4, mats["yellow"])
    # Porch entablature, dentil frieze and balustraded terrace.
    _box(m, -13.8, 13.8, -2.8, 1.6, 5.6, 6.55, stone)
    _box(m, -14.0, 14.0, -2.9, 1.7, 6.55, 6.95, trim)
    if lod == 0:
        for k in range(22):
            _box(m, -13.2 + k * 1.22, -12.9 + k * 1.22, 1.55, 1.72, 5.90, 6.42, trim)
    _box(m, -14.0, 14.0, -2.9, 1.7, 6.95, 7.25, stone)
    _balustrade(m, -13.6, 13.6, 1.70, 7.25, 1, mats["stone"], lod, spacing=1.35)
    _balustrade(m, -13.6, 13.6, -2.90, 7.25, -1, mats["stone"], lod, spacing=1.35)
    if lod == 0:
        for x in (-14.0, 14.0):
            _urn(m, x, 1.68, 8.2, mats["stone"], lod)
            _urn(m, x, -2.88, 8.2, mats["stone"], lod)
    # Curved Baroque carriage ramps sweeping out to y = +5.6 with balustrade cheeks.
    for sgn in (-1, 1):
        m.prism(
            [(sgn * 10.5, 1.2, BASE), (sgn * 16.5, 1.2, BASE),
             (sgn * 15.5, 5.6, BASE), (sgn * 11.2, 5.6, BASE)],
            [(sgn * 10.5, 1.2, 6.0), (sgn * 16.5, 1.2, 5.0),
             (sgn * 15.5, 5.6, 1.2), (sgn * 11.2, 5.6, 1.2)],
            stone,
        )
        if lod < 2:
            for i in range(7):
                t = (i + 0.5) / 7.0
                ang = -0.55 * t
                rx = sgn * (10.5 + 5.4 * t)
                ry = 1.2 + 4.4 * t
                rz = 6.0 - 4.6 * t
                _box(m, rx - 0.18, rx + 0.18, ry - 0.55, ry + 0.55,
                     rz + 0.2, rz + 1.05, stone)
            _urn(m, sgn * 16.0, 5.6, 1.5, mats["stone"], lod)
    # Central carriage doorway with a stone archivolt.
    if lod < 2:
        _box(m, -2.2, 2.2, 0.36, 0.50, 0.2, 3.6, stone)
        _box(m, -2.5, 2.5, 0.34, 0.52, 3.6, 3.85, trim)
        _box(m, -1.2, 1.2, 0.34, 0.52, 3.85, 4.35, trim)

    # --- 3. Inner Courtyard Link Pavilions (matching OSM pts 31..33 & 85..87: y = -6.2..+7.6) ---
    for x0, x1 in ((-52.7, -35.5), (36.1, 52.6)):
        _box(m, x0, x1, -6.2, 7.6, BASE, 5.8, y_base)
        _box(m, x0, x1, -6.2, 7.6, 5.8, 19.2, yellow)
        if lod == 0:
            for z in (1.25, 2.55, 3.85, 5.10):
                _course_ring(m, x0, x1, -6.2, 7.6, z, trim, thick=0.11, proud=0.09)
        _course_ring(m, x0, x1, -6.2, 7.6, -0.35, mats["stone_dk"], thick=0.18, proud=0.14)
        _box(m, x0 - 0.3, x1 + 0.3, -6.5, 7.9, 18.8, 19.7, trim)
        _box(m, x0, x1, -6.2, 7.6, 19.7, 20.9, stone)
        _hip_roof(m, x0 + 0.6, x1 - 0.6, -5.6, 7.0, 19.7, 24.0, roof, inset_x=3.5, inset_y=3.5)
        _window_row_y(m, x0 + 1.0, x1 - 1.0, 7.6, 1, win_3, 4.0, shutter, trim, lod, mat_trim=trim, mat_glass=mats["glass"])
        if lod < 2:
            _chimney(m, x0 + 3.0, 2.0, 24.0, mats["chimney"], lod, height=1.7, w=0.8)
            _chimney(m, x1 - 4.0, -1.0, 24.0, mats["chimney"], lod, height=1.5, w=0.8)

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
            if lod == 0:
                for z in (1.25, 2.55, 3.85, 5.10):
                    _course_ring(m, rx0, rx1, ry0, ry1, z, trim, thick=0.11, proud=0.09)
            _course_ring(m, rx0, rx1, ry0, ry1, -0.35, mats["stone_dk"], thick=0.18, proud=0.14)
            _box(m, rx0 - 0.3, rx1 + 0.3, ry0 - 0.3, ry1 + 0.3, 5.5, 6.2, trim)
            _box(m, rx0 - 0.35, rx1 + 0.35, ry0 - 0.35, ry1 + 0.35, 18.8, 19.7, trim)
            _box(m, rx0, rx1, ry0, ry1, 19.7, 21.0, stone)
            _hip_roof(m, rx0 + 0.5, rx1 - 0.5, ry0 + 0.5, ry1 - 0.5, 19.7, 24.4, roof, inset_x=4.5, inset_y=4.5)
            if lod < 2:
                if (rx1 - rx0) >= (ry1 - ry0):
                    _box(m, rx0 + 4.0, rx1 - 4.0, 0.5 * (ry0 + ry1) - 0.22,
                         0.5 * (ry0 + ry1) + 0.22, 24.2, 24.55, mats["copper"])
                else:
                    _box(m, 0.5 * (rx0 + rx1) - 0.22, 0.5 * (rx0 + rx1) + 0.22,
                         ry0 + 4.0, ry1 - 4.0, 24.2, 24.55, mats["copper"])
                _chimney(m, rx0 + 0.5 * (rx1 - rx0), ry0 + 0.5 * (ry1 - ry0),
                         24.4, mats["chimney"], lod, height=1.8, w=0.85)
    # South corner garden projections matching OSM pts 2..6 & 21..25
    for x0, x1, y0, y1 in (
        (-89.1, -50.1, -30.4, -23.5),
        (49.3, 87.2, -28.7, -23.9),
    ):
        _box(m, x0, x1, y0, y1, BASE, 5.8, y_base)
        _box(m, x0, x1, y0, y1, 5.8, 19.2, yellow)
        if lod == 0:
            for z in (1.25, 2.55, 3.85, 5.10):
                _course_ring(m, x0, x1, y0, y1, z, trim, thick=0.11, proud=0.09)
        _course_ring(m, x0, x1, y0, y1, -0.35, mats["stone_dk"], thick=0.18, proud=0.14)
        _box(m, x0 - 0.3, x1 + 0.3, y0 - 0.3, y1 + 0.3, 5.5, 6.2, trim)
        _box(m, x0 - 0.35, x1 + 0.35, y0 - 0.35, y1 + 0.35, 18.8, 19.7, trim)
        _box(m, x0, x1, y0, y1, 19.7, 21.0, stone)
        _hip_roof(m, x0 + 0.5, x1 - 0.5, y0 + 0.5, y1 - 0.5, 19.7, 23.6, roof, inset_x=3.5, inset_y=2.5)
        if lod < 2:
            _chimney(m, 0.5 * (x0 + x1), 0.5 * (y0 + y1), 23.6, mats["chimney"], lod,
                     height=1.6, w=0.8)

    # --- 4b. End pavilions articulating the west wing and the east Theater wing ---
    _box(m, -92.1, -83.8, -22.0, 28.4, 19.7, 22.6, yellow)
    _box(m, -92.4, -83.4, -22.4, 28.8, 22.2, 23.0, trim)
    _hip_roof(m, -91.5, -84.4, -21.4, 27.8, 22.9, 25.0, roof, inset_x=2.0, inset_y=3.0)
    _stepped_pediment(m, -91.95, 3.2, 20.0, 0.6, 22.6, 2.0, mats["yellow"], lod, axis="y")
    _box(m, 83.8, 92.2, -18.0, 30.4, 19.7, 22.8, yellow)
    _box(m, 83.4, 92.4, -18.4, 30.8, 22.4, 23.2, trim)
    _hip_roof(m, 84.4, 91.6, -17.4, 29.8, 23.1, 25.2, roof, inset_x=2.0, inset_y=3.0)
    _stepped_pediment(m, 92.0, 6.0, 20.0, 0.5, 22.8, 2.0, mats["yellow"], lod, axis="y")
    if lod < 2:
        for x in (-88.0, -86.0):
            _chimney(m, x, 25.0, 25.0, mats["chimney"], lod, height=1.6, w=0.8)
        _urn(m, -91.9, -21.8, 23.0, mats["stone"], lod)
        _urn(m, -91.9, 28.2, 23.0, mats["stone"], lod)
        _urn(m, 91.9, -17.8, 23.2, mats["stone"], lod)
        _urn(m, 91.9, 30.2, 23.2, mats["stone"], lod)
        # East Theater stage house / fly tower behind the garden front.
        _box(m, 80.0, 91.0, 12.0, 28.0, 19.7, 24.2, yellow)
        _hip_roof(m, 80.6, 90.4, 12.6, 27.4, 24.0, 26.0, roof, inset_x=2.0, inset_y=2.0)
        _chimney(m, 86.0, 20.0, 26.0, mats["chimney"], lod, height=1.5, w=0.7)

    # Rhythmic green-shuttered Baroque windows on both Grand Flanking Wings
    _window_row_y(m, -88.0, -51.0, -30.4, -1, win_3, 4.4, shutter, trim, lod, mat_trim=trim, mat_glass=mats["glass"])
    _window_row_y(m, -91.0, -53.5, 30.4, 1, win_3, 4.4, shutter, trim, lod, mat_trim=trim, mat_glass=mats["glass"])
    _window_row_y(m, 50.5, 86.5, -28.7, -1, win_3, 4.4, shutter, trim, lod, mat_trim=trim, mat_glass=mats["glass"])
    _window_row_y(m, 53.5, 91.0, 30.4, 1, win_3, 4.4, shutter, trim, lod, mat_trim=trim, mat_glass=mats["glass"])
    _window_row_x(m, -22.5, 29.0, -92.1, -1, win_3, 4.8, shutter, lod, mat_trim=trim, mat_glass=mats["glass"])
    _window_row_x(m, -23.0, 29.0, 92.2, 1, win_3, 4.8, shutter, lod, mat_trim=trim, mat_glass=mats["glass"])
    _window_row_x(m, 8.5, 29.0, -52.6, 1, win_3, 4.6, shutter, lod, mat_trim=trim, mat_glass=mats["glass"])
    _window_row_x(m, 8.5, 29.0, 52.5, -1, win_3, 4.6, shutter, lod, mat_trim=trim, mat_glass=mats["glass"])

    # Classical parapet vases/urn pedestals along central attic & wing cornices (LOD0)
    if lod == 0:
        # Continuous turned balustrade along the garden and courtyard parapets.
        for y, ny in ((-25.8, -1), (-6.0, 1)):
            _balustrade(m, -50.2, -19.2, y, 21.0, ny, mats["stone"], lod, spacing=1.60)
            _balustrade(m, 19.2, 49.4, y, 21.0, ny, mats["stone"], lod, spacing=1.60)
        for y, ny in ((-30.15, -1), (30.15, 1)):
            _balustrade(m, -89.1, -50.1, y, 21.0, ny, mats["stone"], lod, spacing=1.75)
            _balustrade(m, 49.3, 87.2, y, 21.0, ny, mats["stone"], lod, spacing=1.75)
        for px in (-80, -65, -42, -28, -14, -6, 6, 14, 28, 42, 65, 80):
            pz = 27.1 if abs(px) <= 16 else 21.0
            py_n = -5.1 if abs(px) <= 16 else (30.1 if abs(px) >= 54 else -6.0)
            py_s = -27.2 if abs(px) <= 16 else (-29.5 if abs(px) >= 54 else -25.7)
            _box(m, px - 0.45, px + 0.45, py_n - 0.45, py_n + 0.45, pz, pz + 1.5, stone)
            _box(m, px - 0.45, px + 0.45, py_s - 0.45, py_s + 0.45, pz, pz + 1.5, stone)


export("vienna-schoenbrunn", SIZE, build, grade=(0.0, -15.0))
