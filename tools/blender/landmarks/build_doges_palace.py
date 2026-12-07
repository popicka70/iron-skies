"""Doge's Palace (Palazzo Ducale), Venice — mid-1944 state (spec 0010, italy-north-1944).

Venetian Gothic masterpiece (south Molo wing 1340-1410, west Piazzetta wing
1424-42, east Rio di Palazzo Renaissance wing 1483-1550) framing an open
central courtyard next to St Mark's Basilica and the Bacino di San Marco.
Features the famous inverted visual massing: two delicate pale Istrian marble
pointed-arch open loggias below (z = 0..12.2 m) carrying a massive warm
ochre-rose & cream Verona-marble diamond-diapered upper story (z = 12.2..24.2 m)
pierced by giant Gothic windows, central Istrian balconies, lacy white Gothic
roofline cresting, and low-pitched grey lead hipped roofs (z = 24.5..30.0 m).

Mid-1944 state:
- Standing intact (Venice escaped strategic area bombing).

OSM anchor: way/138803915 in nord-est-261203.osm.pbf (5,860.0 m2, oriented
envelope 147.819 x 78.761 m, heading 335.3548 deg):
  -X = South Molo waterfront wing facing Bacino di San Marco (x = -73.9..-45.0)
  +Y = West Piazzetta wing facing Piazzetta San Marco (y = +19.5..+39.4)
  -Y = East Rio di Palazzo wing facing Bridge of Sighs / canal (y = -39.4..-13.7)
  +X = North inner wing & Porta della Carta adjoining St Mark's Basilica.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_doges_palace.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (147.819, 78.761)
BASE = -18.0  # Deep footings for Molo lagoon edge (1.1 m) to north wing (16.3 m GLO-30)


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _hip_roof(m, x0, x1, y0, y1, z0, z1, mat, *, hip_x=None, hip_y=None):
    dx, dy = x1 - x0, y1 - y0
    hx = min(dx * 0.45, dy * 0.48) if hip_x is None else hip_x
    hy = min(dy * 0.45, dx * 0.48) if hip_y is None else hip_y
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    if dx >= dy:
        ra = (x0 + hx, 0.5 * (y0 + y1), z1)
        rb = (x1 - hx, 0.5 * (y0 + y1), z1)
        m.add([*lo, ra, rb], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)
    else:
        ra = (0.5 * (x0 + x1), y0 + hy, z1)
        rb = (0.5 * (x0 + x1), y1 - hy, z1)
        m.add([*lo, ra, rb], [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], mat)


def _gothic_facade_strip(m, p0, p1, nx, ny, lod, istrian, verona, dark, roof_crest):
    """Articulate a Venetian Gothic facade (South Molo or West Piazzetta, doges_palace_10.jpg):
    ground open arcade + double-rhythm upper loggia + massive Verona marble upper wall +
    large Gothic windows + central Istrian marble balcony & lacy roofline cresting."""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length

    def quad_face(s0, s1, z0, z1, off, thick, mat):
        ax, ay = x0 + ux * s0, y0 + uy * s0
        bx, by = x0 + ux * s1, y0 + uy * s1
        lo = [
            (ax + nx * off, ay + ny * off, z0),
            (bx + nx * off, by + ny * off, z0),
            (bx + nx * (off + thick), by + ny * (off + thick), z0),
            (ax + nx * (off + thick), ay + ny * (off + thick), z0),
        ]
        # Ensure CCW
        area2 = sum((lo[i][0] * lo[(i + 1) % 4][1] - lo[(i + 1) % 4][0] * lo[i][1]) for i in range(4))
        if area2 < 0:
            lo.reverse()
        hi = [(p[0], p[1], z1) for p in lo]
        m.prism(lo, hi, mat)

    # 1. Recessed dark colonnade shadow corridor behind the two open marble loggias (z = 0..12.0 m)
    quad_face(1.0, length - 1.0, 0.0, 12.0, -2.6, 1.4, dark)
    # 2. Horizontal marble floor slab between ground arcade & upper loggia (z = 5.4..6.6 m)
    quad_face(0.0, length, 5.4, 6.6, -1.6, 1.8, istrian)
    # 3. Upper loggia balustrade & quatrefoil frieze band (z = 6.6..7.6 & 10.6..12.4 m)
    quad_face(0.0, length, 6.6, 7.6, -0.35, 0.55, istrian)
    quad_face(0.0, length, 10.8, 12.4, -1.4, 1.65, istrian)
    # 4. Ground-floor & upper-loggia marble colonnade shafts (double rhythm on upper loggia!)
    n_ground = max(6, int(round(length / 4.2))) if lod < 2 else 6
    for i in range(n_ground + 1):
        s = length * (i / n_ground)
        quad_face(max(0.0, s - 0.35), min(length, s + 0.35), 0.0, 5.6, -0.45, 0.65, istrian)
    if lod < 2:
        n_upper = n_ground * 2 if lod == 0 else n_ground
        for i in range(n_upper + 1):
            s = length * (i / n_upper)
            quad_face(max(0.0, s - 0.22), min(length, s + 0.22), 7.5, 10.9, -0.35, 0.50, istrian)

    # 5. Giant Gothic upper-story windows (6-7 grand windows along upper Verona marble wall)
    n_win = 6 if length < 77 else 7
    if lod < 2:
        for i in range(n_win):
            sm = length * ((i + 0.5) / n_win)
            is_mid = (i == n_win // 2)
            if is_mid:
                # Monumental carved white Istrian marble central balcony & Gothic spire (doges_palace_10.jpg!)
                quad_face(sm - 3.6, sm + 3.6, 12.2, 26.8, 0.0, 1.4, istrian)
                quad_face(sm - 2.0, sm + 2.0, 14.0, 21.2, 1.15, 0.35, dark)
                quad_face(sm - 1.4, sm + 1.4, 26.8, 30.2, 0.2, 0.9, istrian)
            else:
                quad_face(sm - 2.1, sm + 2.1, 14.2, 20.6, 0.0, 0.28, dark)
                if lod == 0:
                    # Circular oculus window above/between main bays
                    quad_face(sm - 0.7, sm + 0.7, 21.6, 23.0, 0.0, 0.25, dark)

    # 6. White Istrian marble upper cornice & Gothic crenellated roof cresting (z = 24.0..26.3 m)
    quad_face(-0.4, length + 0.4, 23.8, 24.6, -0.4, 0.9, istrian)
    if lod < 2:
        n_cr = max(8, int(length / (2.6 if lod == 0 else 5.2)))
        for i in range(n_cr):
            sm = length * ((i + 0.5) / n_cr)
            quad_face(sm - 0.55, sm + 0.55, 24.6, 26.2, -0.1, 0.45, roof_crest)


def build(mesh, lod):
    # Calibrated from 1890s PD photochrom (doges_palace_10.jpg):
    # Warm Verona dusty rose-ochre marble upper facade (NEVER neon pink in game!),
    # crisp pale Istrian stone loggias & balconies, warm brick Renaissance east canal wing,
    # weathered grey lead hipped roofs.
    istrian = material("Venetian Istrian marble", (0.64, 0.61, 0.55), 0.82)
    verona = material("Verona ochre-rose diaper marble", (0.50, 0.31, 0.20), 0.86)
    brick_east = material("Renaissance Venetian brick wing", (0.38, 0.21, 0.14), 0.90)
    lead_roof = material("Doges Palace weathered lead roof", (0.25, 0.26, 0.27), 0.74, 0.22)
    tile_roof = material("Venetian terracotta roof", (0.28, 0.11, 0.05), 0.90)
    dark = material("Loggia and window shadow", (0.042, 0.040, 0.038), 0.96, double_sided=True)
    footing = material("Lagoon stone footings", (0.20, 0.19, 0.16), 0.98)

    # 1. South Molo Waterfront Wing (x = -73.6..-45.0, y = -38.4..+37.2, height 24.2 m, roof 30.0 m)
    #    Core upper Verona marble mass sits on recessed ground loggias!
    _box(mesh, -73.6, -45.0, -38.4, 37.2, BASE, 0.0, footing)
    _box(mesh, -71.0, -45.0, -38.4, 34.8, 0.0, 12.2, istrian)
    _box(mesh, -73.6, -45.0, -38.4, 37.2, 12.2, 24.2, verona)
    _hip_roof(mesh, -73.0, -45.2, -38.0, 36.8, 24.2, 30.0, lead_roof, hip_x=8.5, hip_y=8.5)

    # 2. West Piazzetta Wing (x = -46.0..+5.0, y = +19.5..+39.2, height 24.2 m, roof 29.0 m)
    _box(mesh, -46.0, 5.0, 19.5, 39.2, BASE, 0.0, footing)
    _box(mesh, -46.0, 5.0, 19.5, 36.6, 0.0, 12.2, istrian)
    _box(mesh, -46.0, 5.0, 19.5, 39.2, 12.2, 24.2, verona)
    _hip_roof(mesh, -46.5, 4.8, 19.6, 38.8, 24.2, 29.0, lead_roof, hip_x=7.0, hip_y=7.0)

    # 3. East Rio di Palazzo Renaissance Wing (x = -51.0..+68.2, y = -39.2..-13.8, height 23.5..28.5 m)
    #    Matches OSM parts way/431003719, 810476268, 452881848, 452881858!
    _box(mesh, -46.0, 32.6, -39.2, -13.8, BASE, 0.0, footing)
    _box(mesh, -46.0, 32.6, -39.2, -13.8, 0.0, 10.5, istrian)
    _box(mesh, -46.0, 32.6, -39.2, -13.8, 10.5, 23.6, brick_east)
    _hip_roof(mesh, -46.2, 32.6, -39.2, -13.8, 23.6, 29.0, tile_roof, hip_x=6.5, hip_y=6.5)
    #    NE projecting wing along Rio di Palazzo (x = +32.5..+68.2, y = -39.2..-22.6)
    _box(mesh, 32.5, 68.2, -39.2, -22.6, BASE, 0.0, footing)
    _box(mesh, 32.5, 68.2, -39.2, -22.6, 0.0, 22.5, brick_east)
    _hip_roof(mesh, 32.4, 68.2, -39.2, -22.6, 22.5, 27.2, tile_roof, hip_x=5.0, hip_y=5.0)
    #    Narrow connector at x = +32..+40, y = -23..-13.5
    _box(mesh, 32.2, 40.2, -23.0, -13.5, BASE, 22.0, brick_east)
    _hip_roof(mesh, 32.2, 40.2, -23.0, -13.5, 22.0, 25.5, tile_roof, hip_x=2.5, hip_y=2.5)

    # 4. North Courtyard Wing / Arco Foscari & Porta della Carta (x = +4.5..+13.5, y = -13.8..+34.0)
    _box(mesh, 4.5, 13.5, -13.8, 34.0, BASE, 0.0, footing)
    _box(mesh, 4.5, 13.5, -13.8, 34.0, 0.0, 16.5, istrian)
    _hip_roof(mesh, 4.5, 13.5, -13.8, 34.0, 16.5, 19.2, lead_roof, hip_x=2.5, hip_y=2.5)
    #    Small low staircase/courtyard portico wing (way/810476265: x=+23.8..+30.8, y=-14..+2.7)
    _box(mesh, 23.8, 30.8, -14.0, 2.7, BASE, 12.8, istrian)
    _hip_roof(mesh, 23.8, 30.8, -14.0, 2.7, 12.8, 14.8, tile_roof, hip_x=2.0, hip_y=2.0)

    # 5. Open Venetian Gothic Facades on South Molo (-X) & West Piazzetta (+Y) (doges_palace_10.jpg!)
    _gothic_facade_strip(mesh, (-73.6, -38.4), (-73.6, 37.2), -1.0, 0.0, lod, istrian, verona, dark, istrian)
    _gothic_facade_strip(mesh, (-73.6, 39.0), (5.0, 39.0), 0.0, 1.0, lod, istrian, verona, dark, istrian)

    # 6. East Rio di Palazzo Renaissance windows (along -Y facade facing canal)
    if lod < 2:
        for i in range(14 if lod == 0 else 7):
            wx = -42.0 + i * (104.0 / (14 if lod == 0 else 7))
            for za, zb in [(4.0, 8.2), (12.0, 16.5), (18.2, 21.8)]:
                _box(mesh, wx - 1.1, wx + 1.1, -39.4, -39.1, za, zb, dark)

    # Open courtyard left un-slabbed so way/138803915's C-shaped footprint matches cleanly.


if __name__ == "__main__":
    export("doges-palace", SIZE, build, grade=(-58.0, 0.0))
