"""Znamensky Cathedral, Kursk — mid-1944 state (spec 0010, russia-west-1944).

Built 1816-26 in Russian Classicism (77 x 32 m core, 20 m central dome, ~42 m
with lantern; OSM way/240478077 measures 86.728 x 45.226 m incl. porticoes & apse).
Closed in 1932 and converted into Cinema "Oktyabr" in 1935-37, when both
western needle-spired bell towers and all four small corner cupolas were
demolished. During the February 1943 German retreat from Kursk, the building
was set on fire and explosions stripped the outer metal dome cladding and
timber framework, leaving the massive bare brick dome shell, scorched 12-window
drum, gutted dark window voids, and Classicist porticoes standing unrestored
through 1944 (rebuilt with a parabolic dome in the late 1940s-50s; NW bell tower
and corner cupolas reconstructed only after 1992).

Coordinate frame (model_heading_deg = 51):
  +X  bears 51 deg (ENE, toward the semicircular eastern apse)
  +Y  bears 321 deg (NNW, north 6-column portico facing Red Square)
  +Z  up from Grade (GLO-90 at centre = 192.91 m MSL; gentle -2.3 m slope to W)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_znamensky_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (86.728, 45.226)


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _cylinder(m, cx, cy, r_bot, r_top, z0, z1, segs, mat):
    lo = [(cx + r_bot * math.cos(math.tau * i / segs),
           cy + r_bot * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r_top * math.cos(math.tau * i / segs),
           cy + r_top * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _poly_prism(m, pts, z0, z1, mat):
    lo = [(x, y, z0) for x, y in pts]
    hi = [(x, y, z1) for x, y in pts]
    m.prism(lo, hi, mat)


def _column(m, cx, cy, z0, z1, r, segs, mat_trim, mat_plinth=None):
    if mat_plinth is not None:
        _box(m, cx - r * 1.32, cx + r * 1.32, cy - r * 1.32, cy + r * 1.32, z0, z0 + 0.55, mat_plinth)
        z_shaft0 = z0 + 0.55
    else:
        z_shaft0 = z0
    _cylinder(m, cx, cy, r, r * 0.86, z_shaft0, z1 - 0.55, segs, mat_trim)
    _box(m, cx - r * 1.28, cx + r * 1.28, cy - r * 1.28, cy + r * 1.28, z1 - 0.55, z1, mat_trim)


def _pediment_y(m, x0, x1, y_wall, y_front, z_base, z_peak, mat_trim, mat_roof, mat_tymp):
    """Triangular classical pediment facing +Y (y_front > y_wall) or -Y (y_front < y_wall)."""
    xm = 0.5 * (x0 + x1)
    y_lo, y_hi = min(y_wall, y_front), max(y_wall, y_front)
    verts = [
        (x0, y_lo, z_base), (x1, y_lo, z_base), (xm, y_lo, z_peak),
        (x0, y_hi, z_base), (x1, y_hi, z_base), (xm, y_hi, z_peak),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    # Facing tympanum (outward normal)
    m.add_faces(start, [(0, 1, 2)], mat_tymp if y_front < y_wall else mat_trim)
    m.add_faces(start, [(3, 5, 4)], mat_tymp if y_front > y_wall else mat_trim)
    # Sloped roofs + soffit
    m.add_faces(start, [(0, 2, 5, 3), (2, 1, 4, 5)], mat_roof)
    m.add_faces(start, [(1, 0, 3, 4)], mat_trim)
    # Projecting raking cornice beams on front face
    dy = 0.22 if y_front > y_wall else -0.22
    m.beam((x0 - 0.35, y_front + dy, z_base), (xm, y_front + dy, z_peak + 0.22), 0.48, mat_trim, depth=0.52)
    m.beam((x1 + 0.35, y_front + dy, z_base), (xm, y_front + dy, z_peak + 0.22), 0.48, mat_trim, depth=0.52)


def _pediment_x(m, y0, y1, x_wall, x_front, z_base, z_peak, mat_trim, mat_roof, mat_tymp):
    """Triangular classical pediment facing -X (west facade)."""
    ym = 0.5 * (y0 + y1)
    x_lo, x_hi = min(x_wall, x_front), max(x_wall, x_front)
    verts = [
        (x_lo, y0, z_base), (x_lo, y1, z_base), (x_lo, ym, z_peak),
        (x_hi, y0, z_base), (x_hi, y1, z_base), (x_hi, ym, z_peak),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 2, 1)], mat_tymp if x_front < x_wall else mat_trim)
    m.add_faces(start, [(3, 4, 5)], mat_tymp if x_front > x_wall else mat_trim)
    m.add_faces(start, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)
    m.add_faces(start, [(1, 4, 3, 0)], mat_trim)
    dx = -0.22 if x_front < x_wall else 0.22
    m.beam((x_front + dx, y0 - 0.35, z_base), (x_front + dx, ym, z_peak + 0.22), 0.48, mat_trim, depth=0.52)
    m.beam((x_front + dx, y1 + 0.35, z_base), (x_front + dx, ym, z_peak + 0.22), 0.48, mat_trim, depth=0.52)


def _gabled_roof_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable):
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 2, 1), (3, 4, 5), (1, 4, 3, 0)], mat_gable)
    m.add_faces(start, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)


def _pyramidal_roof(m, x0, x1, y0, y1, z0, z1, inset, mat_roof):
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    hi = [(x0 + inset, y0 + inset, z1), (x1 - inset, y0 + inset, z1),
          (x1 - inset, y1 - inset, z1), (x0 + inset, y1 - inset, z1)]
    m.prism(lo, hi, mat_roof)


def _semicircular_apse(m, cx, cy, r, z_plinth_bot, z_plinth_top, z_eave, z_roof,
                       segs, mat_plinth, mat_wall, mat_trim, mat_roof, mat_void, lod):
    # Counter-clockwise polygon for +X semicircle
    pts = [(cx - 0.6, cy - r)]
    for i in range(segs + 1):
        a = -math.pi * 0.5 + math.pi * (i / segs)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    pts.append((cx - 0.6, cy + r))

    _poly_prism(m, pts, z_plinth_bot, z_plinth_top, mat_plinth)
    _poly_prism(m, pts, z_plinth_top, z_eave, mat_wall)

    cpts = [(cx - 0.6, cy - (r + 0.45))]
    for i in range(segs + 1):
        a = -math.pi * 0.5 + math.pi * (i / segs)
        cpts.append((cx + (r + 0.45) * math.cos(a), cy + (r + 0.45) * math.sin(a)))
    cpts.append((cx - 0.6, cy + (r + 0.45)))
    _poly_prism(m, cpts, z_eave - 0.85, z_eave + 0.35, mat_trim)

    # Half-conical roof rising cleanly to (cx, cy, z_roof)
    r_eave = r + 0.42
    ring = [(cx + r_eave * math.cos(-math.pi * 0.5 + math.pi * (i / segs)),
             cy + r_eave * math.sin(-math.pi * 0.5 + math.pi * (i / segs)),
             z_eave + 0.35) for i in range(segs + 1)]
    apex = (cx - 0.3, cy, z_roof)
    start = len(m.verts)
    m.verts.extend(ring)
    m.verts.append(apex)
    ai = segs + 1
    faces = [(i, i + 1, ai) for i in range(segs)] + [(segs, 0, ai)]
    m.add_faces(start, faces, mat_roof)

    if lod <= 1:
        n_bays = 7
        c_segs = 8 if lod == 0 else 6
        for i in range(n_bays + 1):
            a = -math.pi * 0.44 + math.pi * 0.88 * (i / n_bays)
            _column(m, cx + (r + 0.16) * math.cos(a), cy + (r + 0.16) * math.sin(a),
                    z_plinth_top, z_eave - 0.85, 0.38, c_segs, mat_trim)
        for i in range(n_bays):
            a = -math.pi * 0.44 + math.pi * 0.88 * ((i + 0.5) / n_bays)
            wx, wy = cx + (r + 0.04) * math.cos(a), cy + (r + 0.04) * math.sin(a)
            tx, ty = -math.sin(a), math.cos(a)
            nx, ny = math.cos(a), math.sin(a)
            for za, zb, hw in [(1.8, 6.2, 0.85), (7.3, 9.2, 0.78)]:
                wpts = [
                    (wx - tx * hw, wy - ty * hw),
                    (wx + tx * hw, wy + ty * hw),
                    (wx + tx * hw + nx * 0.16, wy + ty * hw + ny * 0.16),
                    (wx - tx * hw + nx * 0.16, wy - ty * hw + ny * 0.16),
                ]
                _poly_prism(m, wpts, za, zb, mat_void)


def _lathe_dome(m, cx, cy, r_base, z_base, height, segs, rings, mat_dome, mat_soot):
    """Non-folding hemispherical masonry inner dome shell (Feb 1943 fire-stripped state)."""
    start = len(m.verts)
    for k in range(rings + 1):
        phi = (math.pi * 0.46) * (k / rings)  # clean stop at oculus collar
        rk = r_base * math.cos(phi)
        zk = z_base + height * math.sin(phi)
        for i in range(segs):
            a = math.tau * i / segs
            m.verts.append((cx + rk * math.cos(a), cy + rk * math.sin(a), zk))

    dome_faces = []
    rib_faces = []
    soot_faces = []
    for k in range(rings):
        row0 = k * segs
        row1 = (k + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            f = (row0 + i, row0 + j, row1 + j, row1 + i)
            # Continuous fire-darkened upper crown & subtle weathered lower base ring
            # (no artificial rectangular patches)
            if k >= rings - 2:
                soot_faces.append(f)
            elif k == 0:
                rib_faces.append(f)
            else:
                dome_faces.append(f)

    if dome_faces:
        m.add_faces(start, dome_faces, mat_dome, smooth=True)
    if rib_faces:
        m.add_faces(start, rib_faces, mat_soot, smooth=True)
    if soot_faces:
        m.add_faces(start, soot_faces, mat_soot, smooth=True)

    # Cap top oculus cleanly
    top_row = rings * segs
    m.add_faces(start, [tuple(top_row + i for i in range(segs))], mat_soot)

    # 12 subtle radial masonry/iron-strap ribs on the stripped brick dome (LOD0/1)
    if segs >= 20:
        n_ribs = 12
        for r_i in range(n_ribs):
            a = math.tau * r_i / n_ribs
            ca, sa = math.cos(a), math.sin(a)
            pts = []
            for k in range(rings + 1):
                phi = (math.pi * 0.46) * (k / rings)
                rk = (r_base + 0.08) * math.cos(phi)
                zk = z_base + (height + 0.06) * math.sin(phi)
                pts.append((cx + rk * ca, cy + rk * sa, zk))
            for k in range(rings):
                m.beam(pts[k], pts[k + 1], 0.18, mat_soot, depth=0.14, sides=4)


def build(m, lod):
    # Mid-1944 palette: weathered Classicist ochre-buff stucco (soot-dulled, zero pink
    # cast in game), weathered grey-white Tuscan columns & trim, bare dark umber-red
    # brick inner dome exposed by the Feb 1943 fire/explosions, dark charred roofs/voids.
    wall = material("Weathered Classicist ochre stucco", (0.46, 0.36, 0.24), 0.89)
    wall_soot = material("Soot-stained stucco", (0.31, 0.25, 0.18), 0.93)
    trim = material("Classicist whitewashed trim", (0.66, 0.63, 0.58), 0.80)
    plinth = material("Dark granite plinth", (0.25, 0.24, 0.22), 0.93)
    brick_dome = material("Bare brick dome core (1943)", (0.25, 0.125, 0.08), 0.94)
    soot_dome = material("Fire-blackened masonry dome", (0.14, 0.105, 0.092), 0.96)
    roof = material("Scorched iron roof", (0.15, 0.145, 0.14), 0.78, 0.18)
    void = material("Burned window void", (0.042, 0.040, 0.038), 0.96)

    z_plinth_bot = -3.2   # deep below W slope (-2.3 m), no floating or bright apron
    z_plinth_top = 0.85
    z_eave = 11.4         # OSM main cornice 11.4-11.7 m
    z_attic = 15.2        # OSM square chetverik attic 15-16 m
    z_roof_peak = 16.6

    col_segs = 10 if lod == 0 else (7 if lod == 1 else 6)

    # 1. Central Square Block (Chetverik): X=[-5.5, 29.7], Y=[-18.2, 18.2]
    _box(m, -5.6, 29.8, -18.3, 18.3, z_plinth_bot, z_plinth_top, plinth)
    _box(m, -5.5, 29.7, -18.2, 18.2, z_plinth_top, z_eave, wall)
    _box(m, -5.95, 30.15, -18.65, 18.65, z_eave - 1.15, z_eave + 0.35, trim)
    _box(m, -5.4, 29.6, -18.0, 18.0, z_eave + 0.35, z_attic, wall)
    _box(m, -5.7, 29.9, -18.3, 18.3, z_attic - 0.45, z_attic + 0.2, trim)
    _pyramidal_roof(m, -5.7, 29.9, -18.3, 18.3, z_attic + 0.2, z_roof_peak, 6.2, roof)

    if lod <= 1:
        for side_y, sgn in [(18.2, 1.0), (-18.2, -1.0)]:
            for cx in [-4.5, -2.5, 26.8, 28.8]:
                _column(m, cx, side_y + sgn * 0.24, z_plinth_top, z_eave - 1.15, 0.42, col_segs, trim)
            for wx in [-3.5, 27.8]:
                _box(m, wx - 0.85, wx + 0.85, side_y - 0.14, side_y + 0.14, 1.9, 6.3, void)
                _box(m, wx - 0.80, wx + 0.80, side_y - 0.14, side_y + 0.14, 7.5, 9.4, void)

    # 2. North (+Y, Red Square) & South (-Y, Courtyard) 6-Column Tuscan Porticoes
    for sgn, y_wall, y_outer in [(1.0, 18.2, 22.5), (-1.0, -18.2, -22.5)]:
        y_lo, y_hi = min(y_wall, y_outer), max(y_wall, y_outer)
        _box(m, -2.1, 26.1, y_lo - 0.1, y_hi + 0.1, z_plinth_bot, z_plinth_top, plinth)
        if lod <= 1:
            sy0 = y_outer - 0.2 if sgn > 0 else y_outer - 0.9
            sy1 = y_outer + 0.9 if sgn > 0 else y_outer + 0.2
            _box(m, -2.0, 26.0, sy0, sy1, z_plinth_bot, 0.35, plinth)

        _box(m, -2.0, 26.0, y_lo, y_hi, z_eave - 1.35, z_eave + 0.35, trim)
        _pediment_y(m, -2.0, 26.0, y_wall, y_outer, z_eave + 0.35, 15.5, trim, roof, wall_soot)

        cy_col = y_outer - sgn * 0.82
        for cx in [-0.9, 4.3, 9.5, 14.5, 19.7, 24.9]:
            _column(m, cx, cy_col, z_plinth_top, z_eave - 1.35, 0.62, col_segs, trim, plinth)
        if lod <= 1:
            for cx in [-0.9, 24.9]:
                _column(m, cx, y_wall + sgn * 1.4, z_plinth_top, z_eave - 1.35, 0.56, col_segs, trim, plinth)
            # Central burned doorway + 4 two-tier bays on portico back wall
            _box(m, 10.5, 13.5, y_wall - 0.16, y_wall + 0.16, z_plinth_top, 7.6, void)
            for wx in [1.7, 6.9, 17.1, 22.3]:
                _box(m, wx - 0.95, wx + 0.95, y_wall - 0.16, y_wall + 0.16, 1.8, 6.4, void)
                _box(m, wx - 0.88, wx + 0.88, y_wall - 0.16, y_wall + 0.16, 7.5, 9.4, void)

    # 3. Western Refectory Wing (-X): NO 1935-demolished bell towers
    x_w0, x_w1 = -43.3, -5.5
    y_w0, y_w1 = -14.4, 12.4
    _box(m, x_w0 - 0.15, x_w1, y_w0 - 0.15, y_w1 + 0.15, z_plinth_bot, z_plinth_top, plinth)
    _box(m, x_w0, x_w1, y_w0, y_w1, z_plinth_top, z_eave, wall)
    _box(m, x_w0 - 0.4, x_w1, y_w0 - 0.4, y_w1 + 0.4, z_eave - 1.1, z_eave + 0.35, trim)
    _gabled_roof_x(m, x_w0 - 0.3, x_w1 + 0.2, y_w0 - 0.35, y_w1 + 0.35,
                   z_eave + 0.35, 15.0, roof, wall_soot)

    # West entrance pediment & engaged 6-column colonnade
    _pediment_x(m, y_w0 + 2.2, y_w1 - 2.2, x_w0 + 2.6, x_w0 - 0.45,
                z_eave + 0.35, 14.9, trim, roof, wall_soot)
    if lod <= 1:
        for cy in [-10.8, -6.8, -2.8, 1.2, 5.2, 9.2]:
            _column(m, x_w0 - 0.22, cy, z_plinth_top, z_eave - 1.1, 0.48, col_segs, trim, plinth)
        _box(m, x_w0 - 0.16, x_w0 + 0.16, -2.0, 0.4, z_plinth_top, 6.8, void)
        for wy in [-8.8, -4.8, 3.2, 7.2]:
            _box(m, x_w0 - 0.16, x_w0 + 0.16, wy - 0.85, wy + 0.85, 2.0, 6.1, void)
            _box(m, x_w0 - 0.16, x_w0 + 0.16, wy - 0.80, wy + 0.80, 7.4, 9.3, void)

        # Colonnaded N & S flanks of refectory wing
        flank_cols = [-41.8, -36.5, -31.2, -25.9, -20.6, -15.3, -10.0]
        for side_y, sgn in [(y_w1, 1.0), (y_w0, -1.0)]:
            for cx in flank_cols:
                _column(m, cx, side_y + sgn * 0.24, z_plinth_top, z_eave - 1.1, 0.44, col_segs, trim)
            for i in range(len(flank_cols) - 1):
                wx = 0.5 * (flank_cols[i] + flank_cols[i + 1])
                _box(m, wx - 0.9, wx + 0.9, side_y - 0.14, side_y + 0.14, 1.9, 6.2, void)
                _box(m, wx - 0.85, wx + 0.85, side_y - 0.14, side_y + 0.14, 7.4, 9.3, void)

    # 4. Semicircular Eastern Apse (+X)
    apse_segs = 16 if lod == 0 else (12 if lod == 1 else 8)
    _semicircular_apse(m, 29.8, 0.5, 13.5, z_plinth_bot, z_plinth_top, z_eave, 15.0,
                       apse_segs, plinth, wall, trim, roof, void, lod)

    # 5. Central Cylindrical Rotunda Drum & 1944 Bare-Brick Hemispherical Dome
    #    (NO 4 corner cupolas — demolished 1935; outer metal dome cladding & lantern
    #     stripped in the Feb 1943 fire/explosions)
    dx, dy = 12.3, -0.1
    drum_segs = 36 if lod == 0 else (24 if lod == 1 else 16)
    z_drum0, z_drum1 = 15.4, 25.0
    r_drum = 11.35

    _cylinder(m, dx, dy, r_drum + 0.9, r_drum + 0.9, z_drum0, z_drum0 + 1.6, drum_segs, trim)
    _cylinder(m, dx, dy, r_drum, r_drum, z_drum0 + 1.6, z_drum1 - 1.1, drum_segs, wall)
    _cylinder(m, dx, dy, r_drum + 0.55, r_drum + 0.55, z_drum1 - 1.1, z_drum1, drum_segs, trim)
    _cylinder(m, dx, dy, r_drum + 0.95, r_drum + 0.95, z_drum1, z_drum1 + 0.65, drum_segs, trim)
    _cylinder(m, dx, dy, r_drum + 0.15, r_drum + 0.15, z_drum1 + 0.65, z_drum1 + 1.5, drum_segs, wall_soot)

    if lod <= 1:
        n_win = 12
        dcol_segs = 8 if lod == 0 else 6
        for i in range(n_win):
            a_win = math.tau * (i + 0.5) / n_win
            wx, wy = dx + (r_drum + 0.04) * math.cos(a_win), dy + (r_drum + 0.04) * math.sin(a_win)
            tx, ty = -math.sin(a_win), math.cos(a_win)
            nx, ny = math.cos(a_win), math.sin(a_win)
            hw = 1.25
            wpts = [
                (wx - tx * hw, wy - ty * hw),
                (wx + tx * hw, wy + ty * hw),
                (wx + tx * hw + nx * 0.22, wy + ty * hw + ny * 0.22),
                (wx - tx * hw + nx * 0.22, wy - ty * hw + ny * 0.22),
            ]
            _poly_prism(m, wpts, z_drum0 + 2.3, z_drum1 - 2.3, void)
            # Arched window head + white sill & keystone lintel
            wpts_top = [
                (wx - tx * (hw * 0.72), wy - ty * (hw * 0.72)),
                (wx + tx * (hw * 0.72), wy + ty * (hw * 0.72)),
                (wx + tx * (hw * 0.72) + nx * 0.22, wy + ty * (hw * 0.72) + ny * 0.22),
                (wx - tx * (hw * 0.72) + nx * 0.22, wy - ty * (hw * 0.72) + ny * 0.22),
            ]
            _poly_prism(m, wpts_top, z_drum1 - 2.3, z_drum1 - 1.6, void)
            spts = [
                (wx - tx * (hw + 0.18), wy - ty * (hw + 0.18)),
                (wx + tx * (hw + 0.18), wy + ty * (hw + 0.18)),
                (wx + tx * (hw + 0.18) + nx * 0.32, wy + ty * (hw + 0.18) + ny * 0.32),
                (wx - tx * (hw + 0.18) + nx * 0.32, wy - ty * (hw + 0.18) + ny * 0.32),
            ]
            _poly_prism(m, spts, z_drum0 + 2.05, z_drum0 + 2.35, trim)

            if lod == 0:
                for da in (-0.09, 0.09):
                    ap = math.tau * i / n_win + da
                    _column(m, dx + (r_drum + 0.26) * math.cos(ap), dy + (r_drum + 0.26) * math.sin(ap),
                            z_drum0 + 1.6, z_drum1 - 1.1, 0.36, dcol_segs, trim)
            else:
                ap = math.tau * i / n_win
                _column(m, dx + (r_drum + 0.28) * math.cos(ap), dy + (r_drum + 0.28) * math.sin(ap),
                        z_drum0 + 1.6, z_drum1 - 1.1, 0.45, dcol_segs, trim)

    # Bare-brick hemispherical dome core (z = 26.45 .. 37.25 m)
    dome_segs = 32 if lod == 0 else (20 if lod == 1 else 14)
    dome_rings = 10 if lod == 0 else (7 if lod == 1 else 5)
    _lathe_dome(m, dx, dy, r_drum - 0.25, z_drum1 + 1.45, 10.8,
                dome_segs, dome_rings, brick_dome, soot_dome)

    # Stripped circular masonry oculus/cupola base ring at crown (no spire/cross in 1944)
    _cylinder(m, dx, dy, 1.95, 1.85, 37.1, 38.45, 14 if lod <= 1 else 10, wall_soot)
    _cylinder(m, dx, dy, 2.15, 2.15, 38.45, 38.80, 14 if lod <= 1 else 10, trim)


if __name__ == "__main__":
    export("znamensky-cathedral", SIZE, build, grade=(0.0, 0.0))
