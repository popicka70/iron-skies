"""Basilica di Superga, Turin — mid-1944 state (spec 0010, italy-north-1944).

Filippo Juvarra (1717-31), Piedmontese Late Baroque royal basilica and
monastery crowning the 672 m Superga hill overlooking Turin. Features an
8-column Pantheon-style Corinthian pronaos portico, a circular rotunda topped
by a coupled-column drum and 75 m ribbed dark-lead dome with octagonal lantern,
twin 60 m Borrominesque bell towers with ogee lead spires, and the four-winged
monastery cloister behind the church.

Mid-1944 state:
- Standing intact in summer 1944 (suffered only minor wartime blast damage,
  repaired post-war; predates the 4 May 1949 Grande Torino air disaster).

Sloped hilltop placement:
- The 30 m DEM rises 17.6 m from the front portico brow (666.4 m MSL) to the
  rear monastery summit (683.6 m MSL), dropping back to 666.0 m at the east
  terrace. The toml entry opts into ``ground_fit = "max_skirt"`` and all
  substructures carry deep dark stone/earth retaining walls to BASE = -24.0 m,
  preventing both summit burial and downhill floating.

OSM anchor: relation/13136043 in nord-ovest-261203.osm.pbf (6,891.1 m2,
oriented envelope 141.065 x 66.471 m, heading 63.7346 deg; -X WSW out the
front portico toward Turin, +X ENE into the rear monastery cloister).
Cross-checked against OSM 3D parts way/977001250..1254 and relation/13136042.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_basilica_di_superga.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import dome as masonry_dome, section

SIZE = (141.065, 66.471)
BASE = -24.0  # Deep hillside retaining walls for 17.6 m Superga summit relief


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


def _build_bell_tower(m, cx, cy, lod, ochre, marble, lead, dark, retainer):
    """60 m Borrominesque bell tower (ref_4.jpg: clock podium, open colonnaded belfry, ogee spire)."""
    # Below-grade retaining wall + lower circular/square tower shaft (z = BASE..22.5 m)
    _box(m, cx - 6.8, cx + 6.8, cy - 6.8, cy + 6.8, BASE, 0.0, retainer)
    _box(m, cx - 6.5, cx + 6.5, cy - 6.5, cy + 6.5, 0.0, 21.0, ochre)
    _box(m, cx - 7.1, cx + 7.1, cy - 7.1, cy + 7.1, 20.6, 22.0, marble)
    # Clock & attic pedestal (z = 22.0..28.5 m)
    _box(m, cx - 5.4, cx + 5.4, cy - 5.4, cy + 5.4, 22.0, 28.0, ochre)
    _box(m, cx - 5.8, cx + 5.8, cy - 5.8, cy + 5.8, 27.6, 28.6, marble)
    # Open colonnaded belfry chamber (z = 28.6..43.2 m, ref_4.jpg!)
    _box(m, cx - 3.6, cx + 3.6, cy - 3.6, cy + 3.6, 28.6, 42.4, dark)
    # Corner piers & paired marble Corinthian columns
    col_segs = (8, 6, 4)[lod]
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box(m, cx + sx * 3.8 - 1.0, cx + sx * 3.8 + 1.0,
                 cy + sy * 3.8 - 1.0, cy + sy * 3.8 + 1.0, 28.6, 42.6, ochre)
            if lod < 2:
                section(m, cx + sx * 4.6, cy + sy * 4.6, [(28.6, 0.52), (42.4, 0.44)], marble, col_segs)
    # Bold projecting cornice (z = 42.4..43.8 m)
    _box(m, cx - 5.6, cx + 5.6, cy - 5.6, cy + 5.6, 42.4, 43.8, marble)
    # Upper oval-window attic (z = 43.8..48.6 m) + 4 corner urn finials
    _box(m, cx - 3.8, cx + 3.8, cy - 3.8, cy + 3.8, 43.8, 48.2, ochre)
    _box(m, cx - 4.3, cx + 4.3, cy - 4.3, cy + 4.3, 48.0, 48.8, marble)
    if lod == 0:
        for sx in (-1, 1):
            for sy in (-1, 1):
                section(m, cx + sx * 4.8, cy + sy * 4.8,
                        [(43.8, 0.45), (45.2, 0.55), (46.8, 0.15)], marble, 6)
    # Borrominesque dark-lead curved ogee spire + orb + cross (z = 48.8..60.0 m, ref_4.jpg!)
    sp_segs = (12, 8, 6)[lod]
    section(m, cx, cy, [
        (48.8, 3.6), (50.4, 3.85), (52.4, 2.35), (54.8, 1.45),
        (56.8, 1.15), (57.8, 0.45),
    ], lead, sp_segs)
    m.beam((cx, cy, 57.6), (cx, cy, 60.4), 0.18, marble, sides=6, end_width=0.08)


def _build_rotunda_and_dome(m, lod, ochre, marble, lead, dark, glass, retainer):
    """Circular rotunda (x=-39.1, y=-1.0, r=16 m), coupled-column drum & 75 m dome."""
    cx, cy = -39.1, -1.0
    segs = (32, 20, 12)[lod]
    # 1. Below-grade retaining drum + lower rotunda wall (z = BASE..21.5 m, r = 16.0 m)
    section(m, cx, cy, [(BASE, 16.4), (0.0, 16.2)], retainer, segs)
    section(m, cx, cy, [(0.0, 16.0), (20.4, 16.0)], ochre, segs)
    section(m, cx, cy, [(20.2, 16.7), (21.5, 16.7)], marble, segs)
    # Balustrade ring (z = 21.5..23.2 m)
    section(m, cx, cy, [(21.5, 15.8), (23.2, 15.8)], marble, segs)
    if lod < 2:
        # 16 marble pilasters around lower rotunda (ref_0.jpg)
        for i in range(16 if lod == 0 else 8):
            a = math.tau * i / (16 if lod == 0 else 8)
            px, py = cx + 16.1 * math.cos(a), cy + 16.1 * math.sin(a)
            m.beam((px, py, 0.5), (px, py, 20.2), 0.95, marble, sides=4)

    # 2. High Baroque Drum with 8 Coupled-Column Pairs & 8 Arched Windows (z = 22.5..41.8 m, r = 11.4 m)
    r_d = 11.4
    section(m, cx, cy, [(22.5, r_d + 0.5), (24.5, r_d + 0.4)], marble, segs)
    section(m, cx, cy, [(24.5, r_d), (40.4, r_d)], ochre, segs)
    section(m, cx, cy, [(40.4, r_d + 0.85), (41.8, r_d + 0.85)], marble, segs)
    if lod < 2:
        col_s = 8 if lod == 0 else 6
        for i in range(8):
            # Coupled Corinthian marble columns between the 8 windows (ref_0.jpg, ref_1.jpg!)
            a_col = math.tau * i / 8.0
            for da in (-0.075, 0.075):
                ca, sa = math.cos(a_col + da), math.sin(a_col + da)
                section(m, cx + (r_d + 0.65) * ca, cy + (r_d + 0.65) * sa,
                        [(24.5, 0.52), (40.4, 0.45)], marble, col_s)
            # Tall arched drum window centered between column pairs
            a_w = math.tau * (i + 0.5) / 8.0
            ca, sa = math.cos(a_w), math.sin(a_w)
            tx, ty = -sa, ca
            wx, wy = cx + (r_d + 0.08) * ca, cy + (r_d + 0.08) * sa
            hw = 1.65
            pts = [
                (wx - tx * hw, wy - ty * hw), (wx + tx * hw, wy + ty * hw),
                (wx + tx * hw + ca * 0.25, wy + ty * hw + sa * 0.25),
                (wx - tx * hw + ca * 0.25, wy - ty * hw + sa * 0.25),
            ]
            m.prism([(x, y, 27.5) for x, y in pts], [(x, y, 37.5) for x, y in pts], glass)

    # 3. Double-Curved Dark Lead Ribbed Dome (z = 41.8..61.8 m, r = 11.4 m, ref_0 & ref_1)
    #    Uses masonry.dome with 8 bold marble ribs — smooth, never folds at apex!
    masonry_dome(m, cx, cy, 41.6, r_d + 0.1, 20.4, lead, marble, lod, ogive=0.82, ribs=8)

    # 4. Tall Octagonal Marble Lantern + Cupola + Cross reaching 75.0 m (ref_1.jpg)
    lan_s = (8, 8, 6)[lod]
    section(m, cx, cy, [(61.5, 3.15), (62.8, 3.45)], marble, lan_s, math.pi / 8)
    section(m, cx, cy, [(62.8, 2.75), (69.5, 2.65)], dark, lan_s, math.pi / 8)
    if lod < 2:
        for i in range(lan_s):
            a = math.pi / 8 + math.tau * i / lan_s
            m.beam((cx + 2.95 * math.cos(a), cy + 2.95 * math.sin(a), 62.6),
                   (cx + 2.85 * math.cos(a), cy + 2.85 * math.sin(a), 69.8), 0.42, marble, sides=4)
    section(m, cx, cy, [(69.5, 3.1), (70.4, 3.2)], marble, lan_s, math.pi / 8)
    section(m, cx, cy, [(70.4, 2.75), (72.0, 1.95), (73.4, 0.55)], lead, lan_s, math.pi / 8)
    m.beam((cx, cy, 73.2), (cx, cy, 75.4), 0.18, marble, sides=6, end_width=0.06)


def _build_portico(m, lod, ochre, marble, roof, dark, retainer):
    """8-column Pantheon-style Corinthian front portico (x = -70.5..-52.8, y = -8.5..+7.1)."""
    # Deep hillside retaining plinth + grand entrance platform
    _box(m, -70.6, -52.5, -8.6, 7.2, BASE, 0.0, retainer)
    _box(m, -70.6, -52.5, -8.6, 7.2, 0.0, 2.0, marble)
    # Recessed sanctuary front wall behind portico (x = -54.5..-52.2)
    _box(m, -55.0, -52.2, -8.4, 7.0, 2.0, 19.5, ochre)
    if lod < 2:
        _box(m, -55.2, -54.8, -2.8, 1.6, 2.0, 11.5, dark)
    # 8 giant Corinthian columns (4 across front x=-69.2, 2 mid-flank x=-63.5, 2 rear x=-57.8, ref_1 & ref_2)
    col_segs = (10, 8, 6)[lod]
    for cy_c in (-7.2, -2.6, 1.6, 6.0):
        section(m, -69.2, cy_c, [(2.0, 0.86), (18.6, 0.74)], marble, col_segs)
    for cx_c in (-63.5, -57.8):
        for cy_c in (-7.2, 6.0):
            section(m, cx_c, cy_c, [(2.0, 0.86), (18.6, 0.74)], marble, col_segs)
    # Heavy classical entablature (z = 18.6..21.2 m) + triangular Pantheon pediment (21.2..26.0 m)
    _box(m, -70.8, -52.2, -8.8, 7.4, 18.6, 21.2, marble)
    _pediment_x(m, -8.8, 7.4, -52.2, -70.8, 21.2, 26.2, marble, roof, ochre)


def _build_monastery(m, lod, ochre, marble, roof, dark, retainer, court_earth):
    """Four-winged Baroque monastery cloister behind the church (x = -23.5..+70.5, y = -33.2..+33.2)."""
    # Connecting wings between rotunda, twin bell towers, and monastery (x = -25..-4)
    _box(m, -25.5, -3.6, -16.6, 15.8, BASE, 0.0, retainer)
    _box(m, -25.5, -3.6, -16.6, 15.8, 0.0, 19.8, ochre)
    _box(m, -25.8, -3.4, -17.0, 16.2, 19.4, 20.6, marble)
    _hip_roof(m, -25.6, -3.4, -16.8, 16.0, 20.6, 24.4, roof, hip_x=4.0, hip_y=4.0)

    # Sunk dark earth-stone cloister courtyard floor strictly inside monastery wings
    _box(m, -4.0, 50.0, -21.0, 21.0, BASE, -0.20, court_earth)

    # Separate 4 monastery wings with their own pitched terracotta hipped roofs (never one flat slab!)
    wings = [
        (-23.4, 61.2, -33.2, -20.0, 17.8, 22.0),   # South monastery range
        (-20.6, 60.4, 20.0, 33.2, 17.8, 22.0),     # North monastery range
        (48.0, 61.4, -21.5, 21.5, 17.8, 22.0),     # East cloister range
        (-16.0, -3.6, -21.5, 21.5, 17.8, 21.6),    # West cloister range
        (60.0, 70.5, -15.4, 14.3, 18.2, 22.6),     # Projecting East rear apse / royal pavilion
    ]
    for x0, x1, y0, y1, z_eave, z_ridge in wings:
        _box(m, x0, x1, y0, y1, BASE, 0.0, retainer)
        _box(m, x0, x1, y0, y1, 0.0, z_eave, ochre)
        _box(m, x0 - 0.35, x1 + 0.35, y0 - 0.35, y1 + 0.35, z_eave - 0.85, z_eave + 0.3, marble)
        _hip_roof(m, x0 - 0.5, x1 + 0.5, y0 - 0.5, y1 + 0.5, z_eave + 0.3, z_ridge, roof, hip_x=3.5, hip_y=3.5)

    # Baroque shuttered window rhythm along outer South, North, East monastery walls (ref_0.jpg)
    if lod < 2:
        step = 6.5 if lod == 0 else 13.0
        for sgn, yw in [(-1, -33.2), (1, 33.2)]:
            nx = int((56.0 - (-18.0)) / step)
            for i in range(nx):
                wx = -16.0 + (i + 0.5) * (72.0 / nx)
                for za, zb in [(3.2, 7.6), (10.2, 14.8)]:
                    _box(m, wx - 1.0, wx + 1.0, yw + sgn * 0.05 - 0.14, yw + sgn * 0.05 + 0.14, za, zb, dark)
        for wy in (-11.0, -4.0, 3.0, 10.0):
            for za, zb in [(3.2, 7.6), (10.2, 14.8)]:
                _box(m, 70.38, 70.66, wy - 1.0, wy + 1.0, za, zb, dark)


def build(mesh, lod):
    # Juvarra's iconic Piedmontese golden-ochre stucco + crisp pale marble order +
    # dark weathered brown-lead dome/spires + warm terracotta monastery roofs (ref_0..4).
    ochre = material("Superga golden-ochre stucco", (0.55, 0.35, 0.14), 0.88)
    marble = material("Superga pale marble order", (0.66, 0.63, 0.57), 0.82)
    lead = material("Superga dark lead dome", (0.14, 0.11, 0.10), 0.68, 0.24)
    roof = material("Piedmont terracotta roof", (0.28, 0.11, 0.048), 0.90)
    glass = material("Baroque drum glazing", (0.08, 0.09, 0.10), 0.45, 0.14)
    dark = material("Belfry and window shadow", (0.045, 0.042, 0.040), 0.96)
    retainer = material("Hillside stone retaining wall", (0.24, 0.22, 0.18), 0.95)
    court_earth = material("Cloister courtyard earth", (0.13, 0.13, 0.10), 0.97)

    _build_portico(mesh, lod, ochre, marble, roof, dark, retainer)
    _build_rotunda_and_dome(mesh, lod, ochre, marble, lead, dark, glass, retainer)
    # Twin 60 m Borrominesque bell towers matching OSM way/977001250 & way/977001251
    _build_bell_tower(mesh, -30.6, -25.3, lod, ochre, marble, lead, dark, retainer)
    _build_bell_tower(mesh, -28.1, 24.5, lod, ochre, marble, lead, dark, retainer)
    _build_monastery(mesh, lod, ochre, marble, roof, dark, retainer, court_earth)


if __name__ == "__main__":
    export("basilica-di-superga", SIZE, build, grade=(-39.1, -1.0))
