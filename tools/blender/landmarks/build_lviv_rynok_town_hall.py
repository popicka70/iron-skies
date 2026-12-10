"""Lviv Town Hall (Ratusha) and Rynok Square Burgher Houses — mid-1944 state (spec 0010, ukraine-west-1944).

Lviv's historic Market Square (Ploshcha Rynok) survived WWII almost intact
(Lviv was occupied until 27 July 1944). Anchored on the central Town Hall
(Ratusha, 1827-1835 by J. Markl, F. Trescher & A. Vondrashka; 65 m clock tower
rebuilt 1851), a four-wing Viennese Classicist quadrangle enclosing an open
courtyard, surrounded across the cobblestone square by the four perimeter rows
of 43 distinct 16th-19th c. Galician burgher houses (kamienice) — including the
dark-stone Black House (Chorna Kamianytsia) and Korniakt Palace on the east row
— each modelled as an individual townhouse block with its own pitched/gabled
roof, dormers, chimneys and varied stucco palette.

OSM anchor: relation/3578153 (Town Hall, area 5,269.73 m2, envelope
82.089 x 67.666 m, heading 49.7878 deg; tower way/683613329 at local
(-17.35, -0.86), height 65 m; GLO-90 ground 293.33 m MSL, relief 2.39 m).
Surrounding 43 burgher house positions come directly from the pinned OSM
footprints around Rynok Square (leaving all 8 radiating corner streets open);
precincts.tres suppresses the overlapping generic records for both the Town
Hall and the four fronting burgher-house rows (playbook §7).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_lviv_rynok_town_hall.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material

SIZE = (82.089, 67.666)
BASE = -4.2   # covers ~3 m relief across the full Rynok square ensemble


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _gable_roof(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable, *, ridge_along_x=True, hip=0.0):
    xm, ym = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    if hip > 0.0:
        if ridge_along_x:
            ra, rb = (x0 + hip, ym, z_ridge), (x1 - hip, ym, z_ridge)
            base = [(x0, y0, z_eave), (x1, y0, z_eave), (x1, y1, z_eave), (x0, y1, z_eave)]
            m.add([*base, ra, rb], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat_roof)
        else:
            ra, rb = (xm, y0 + hip, z_ridge), (xm, y1 - hip, z_ridge)
            base = [(x0, y0, z_eave), (x1, y0, z_eave), (x1, y1, z_eave), (x0, y1, z_eave)]
            m.add([*base, ra, rb], [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], mat_roof)
        return
    if ridge_along_x:
        verts = [
            (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
            (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge),
        ]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(0, 2, 1), (3, 4, 5)], mat_gable)
        m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)
    else:
        verts = [
            (x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
            (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge),
        ]
        st = len(m.verts)
        m.verts.extend(verts)
        m.add_faces(st, [(0, 1, 2), (3, 5, 4)], mat_gable)
        m.add_faces(st, [(0, 2, 5, 3), (2, 1, 4, 5)], mat_roof)


def _framed_window(m, cx, cy, w, h, z0, axis, sign, trim, void, lod, *,
                   jw=0.22, depth=0.14, sill=True, hood=False):
    """Recessed window with proud jambs/sill/hood on an axis-aligned wall."""
    if axis == "y":
        facec = cy
        lo = facec + sign * 0.012
        hi = facec + sign * 0.055
        _box(m, cx - w / 2, cx + w / 2, min(lo, hi), max(lo, hi),
             z0, z0 + h, void)
    else:
        facec = cx
        lo = facec + sign * 0.012
        hi = facec + sign * 0.055
        _box(m, min(lo, hi), max(lo, hi), cy - w / 2, cy + w / 2,
             z0, z0 + h, void)
    if lod >= 2:
        return
    p0 = facec + sign * 0.02
    p1 = facec + sign * depth
    dp0, dp1 = min(p0, p1), max(p0, p1)
    if axis == "y":
        _box(m, cx - w / 2 - jw, cx - w / 2, dp0, dp1,
             z0 - .04, z0 + h + .04, trim)
        _box(m, cx + w / 2, cx + w / 2 + jw, dp0, dp1,
             z0 - .04, z0 + h + .04, trim)
    else:
        _box(m, dp0, dp1, cy - w / 2 - jw, cy - w / 2,
             z0 - .04, z0 + h + .04, trim)
        _box(m, dp0, dp1, cy + w / 2, cy + w / 2 + jw,
             z0 - .04, z0 + h + .04, trim)
    if axis == "y":
        if sill:
            _box(m, cx - w / 2 - jw, cx + w / 2 + jw, min(p0, p1), max(p0, p1),
                 z0 - .18, z0, trim)
        _box(m, cx - w / 2 - jw, cx + w / 2 + jw, min(p0, p1), max(p0, p1),
             z0 + h, z0 + h + .16 + (.10 if hood else 0), trim)
    else:
        if sill:
            _box(m, min(p0, p1), max(p0, p1), cy - w / 2 - jw, cy + w / 2 + jw,
                 z0 - .18, z0, trim)
        _box(m, min(p0, p1), max(p0, p1), cy - w / 2 - jw, cy + w / 2 + jw,
             z0 + h, z0 + h + .16 + (.10 if hood else 0), trim)


def _clock_disc(m, cx, cy, cz, nx, ny, r, mat_face, mat_gold):
    """Recessed clock dial: a proud gilded annulus over a dark face and hands."""
    f = face(cx, cy, 0, nx, ny)
    segs = 16
    outer = [(r + .16) * math.cos(math.tau * i / segs) for i in range(segs)]
    outz = [(r + .16) * math.sin(math.tau * i / segs) for i in range(segs)]
    innr = [r * .82 * math.cos(math.tau * i / segs) for i in range(segs)]
    innz = [r * .82 * math.sin(math.tau * i / segs) for i in range(segs)]
    for i in range(segs):
        j = (i + 1) % segs
        m.add([f(outer[i], cz + outz[i], .11), f(outer[j], cz + outz[j], .11),
               f(innr[j], cz + innz[j], .11), f(innr[i], cz + innz[i], .11)],
              [(0, 1, 2, 3)], mat_gold)
    m.add([f(innr[i], cz + innz[i], .045) for i in range(segs)],
          [tuple(range(segs))], mat_face)
    m.beam(f(0, cz, .13), f(0, cz + r * .62, .13), .13, mat_gold, sides=4)
    m.beam(f(0, cz, .13), f(r * .50, cz + r * .14, .13), .11, mat_gold, sides=4)
    m.block(cx + nx * .13, cy + ny * .13, cz - .10, .16, .16, .20, mat_gold)


def _dome(m, cx, cy, z0, radius, height, mat, segs=16, rings=5):
    """Ribbed cupola shell (open bottom) with a ring at each course."""
    start = len(m.verts)
    for k in range(rings + 1):
        phi = (math.pi * .5) * (k / rings)
        rr = radius * math.cos(phi)
        z = z0 + height * math.sin(phi)
        for i in range(segs):
            a = math.tau * i / segs
            m.verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
    faces = []
    for k in range(rings):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    m.add_faces(start, faces, mat, smooth=True)
    return start


def _burgher_house(m, x0, x1, y0, y1, eave_h, roof_h, ridge_x,
                   wall_mat, roof_mat, trim_mat, void_mat, brick_mat, lod, *,
                   attic=False, square_side=None):
    """Individual Galician burgher house (kamienica) with its own pitched roof & windows."""
    _box(m, x0, x1, y0, y1, BASE, eave_h, wall_mat)
    # Cornice belt
    _box(m, x0 - 0.18, x1 + 0.18, y0 - 0.18, y1 + 0.18, eave_h - 0.45, eave_h + 0.12, trim_mat)
    # Pitched/gabled roof (separate per house!)
    _gable_roof(m, x0 - 0.12, x1 + 0.12, y0 - 0.12, y1 + 0.12,
                eave_h + 0.10, eave_h + roof_h, roof_mat, wall_mat, ridge_along_x=ridge_x, hip=1.2)
    # Renaissance attic parapet on the square-facing facade for prominent kamienice
    if attic and square_side is not None:
        if square_side == "+y":
            _box(m, x0, x1, y1 - 0.55, y1 + 0.15, eave_h, eave_h + 1.85, trim_mat)
        elif square_side == "-y":
            _box(m, x0, x1, y0 - 0.15, y0 + 0.55, eave_h, eave_h + 1.85, trim_mat)
        elif square_side == "+x":
            _box(m, x1 - 0.55, x1 + 0.15, y0, y1, eave_h, eave_h + 1.85, trim_mat)
        elif square_side == "-x":
            _box(m, x0 - 0.15, x0 + 0.55, y0, y1, eave_h, eave_h + 1.85, trim_mat)

    # Brick chimney stack on each house roof (LOD0/1)
    if lod < 2:
        xm, ym = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        _box(m, xm - 0.55, xm + 0.55, ym - 0.45, ym + 0.45,
             eave_h + roof_h * 0.45, eave_h + roof_h + 1.25, brick_mat)

    # Window rows on the square-facing facade (LOD0 only to keep tris lean & crisp)
    if lod == 0 and square_side is not None:
        n_floors = max(2, min(4, int((eave_h - 2.5) // 3.2)))
        if square_side in ("+y", "-y"):
            yf = y1 if square_side == "+y" else y0
            sgn = 1.0 if square_side == "+y" else -1.0
            span = x1 - x0
            n_cols = max(2, min(5, int(span // 3.0)))
            for f in range(n_floors):
                zw = 4.2 + f * 3.1
                if zw + 1.7 > eave_h - 0.5:
                    break
                for c in range(n_cols):
                    wx = x0 + span * (c + 0.5) / n_cols
                    _box(m, wx - 0.52, wx + 0.52, yf - 0.08, yf + sgn * 0.14, zw, zw + 1.75, void_mat)
            # Ground-floor dark shop/portal arch
            xm = 0.5 * (x0 + x1)
            _box(m, xm - 1.15, xm + 1.15, yf - 0.08, yf + sgn * 0.14, 0.3, 3.2, void_mat)
        else:
            xf = x1 if square_side == "+x" else x0
            sgn = 1.0 if square_side == "+x" else -1.0
            span = y1 - y0
            n_cols = max(2, min(5, int(span // 3.0)))
            for f in range(n_floors):
                zw = 4.2 + f * 3.1
                if zw + 1.7 > eave_h - 0.5:
                    break
                for c in range(n_cols):
                    wy = y0 + span * (c + 0.5) / n_cols
                    _box(m, xf - 0.08, xf + sgn * 0.14, wy - 0.52, wy + 0.52, zw, zw + 1.75, void_mat)
            ym = 0.5 * (y0 + y1)
            _box(m, xf - 0.08, xf + sgn * 0.14, ym - 1.15, ym + 1.15, 0.3, 3.2, void_mat)


def build(m, lod):
    # Authentic Lviv Rynok palette (lviv_rynok/ref_00.jpg, ref_05.jpg, ref_07.jpg):
    # Town Hall: warm Viennese Classicist cream-ochre stucco + dark charcoal-slate tin roofs;
    # Burgher houses: varied muted Galician stucco (warm ochre, cream, dusty rose-taupe,
    # muted sage-grey, pale slate-blue, weathered dark stone for the Black House),
    # varied dark tin & weathered terracotta-brown tile roofs, dark red-brick chimneys.
    plinth = material("Lviv stone base", (0.20, 0.19, 0.17), 0.94)
    th_wall = material("Town Hall Viennese cream stucco", (0.395, 0.352, 0.268), 0.86)
    th_rustic = material("Town Hall rusticated base", (0.300, 0.268, 0.214), 0.90)
    th_trim = material("Town Hall pale limestone trim", (0.428, 0.405, 0.360), 0.82)
    th_roof = material("Town Hall dark slate-zinc roof", (0.10, 0.11, 0.13), 0.72, 0.18)
    brick = material("Galician weathered chimney brick", (0.20, 0.08, 0.045), 0.93)
    gold = material("Clock dial gilded trim", (0.428, 0.330, 0.105), 0.34, 0.72)
    iron = material("Tower gallery ironwork", (0.08, 0.09, 0.10), 0.58, 0.45)
    void = material("Window and clock face void", (0.04, 0.04, 0.044), 0.70, double_sided=True)
    court = material("Town Hall courtyard cobble", (0.22, 0.20, 0.18), 0.95)

    # Burgher house varied stucco & roof palettes (linear RGB tuned for midday Godot PBR sun)
    h_walls = [
        material("Kamienica warm ochre", (0.36, 0.28, 0.16), 0.88),
        material("Kamienica weathered taupe", (0.29, 0.24, 0.21), 0.89),
        material("Kamienica muted olive-ochre", (0.27, 0.26, 0.19), 0.89),
        material("Kamienica sage-celadon", (0.23, 0.30, 0.26), 0.88),
        material("Kamienica warm cream", (0.42, 0.39, 0.32), 0.86),
        material("Kamienica pale grey-blue", (0.27, 0.30, 0.33), 0.88),
        material("Black House dark stone", (0.11, 0.105, 0.10), 0.92),
    ]
    h_roofs = [
        material("Galician weathered tin roof", (0.14, 0.15, 0.16), 0.68, 0.20),
        material("Galician dark charcoal roof", (0.09, 0.10, 0.11), 0.74, 0.16),
        material("Galician weathered clay tile", (0.24, 0.10, 0.055), 0.88),
        material("Galician dark rust tin roof", (0.17, 0.085, 0.055), 0.76, 0.14),
    ]

    # ------------------------------------------------------------------
    # 1. CENTRAL LVIV TOWN HALL (RATUSHA) — FOUR-WING COURTYARD QUADRANGLE
    #    Matches relation/3578153: x = -41.0..+41.0, y = -28.4..+33.8
    #    with central south entrance risalit protruding to y = -33.8
    # ------------------------------------------------------------------
    z_eave = 16.5
    z_ridge = 21.8

    # Courtyard ground slab inside the quadrangle (no floating/gap)
    _box(m, -25.0, 25.0, -14.0, 19.0, BASE, 0.15, court)

    # Four separate perimeter wings enclosing the open inner courtyard (ref_05.jpg!):
    # North wing (+Y): x=-41..+41, y=+18.5..+33.8
    # South wing (-Y): x=-41..+41, y=-28.4..-13.0
    # West wing (-X):  x=-41..-24.5, y=-28.4..+33.8
    # East wing (+X):  x=+24.5..+41.0, y=-28.4..+33.8
    wings = [
        (-41.0,  41.0,  18.5,  33.8, True),   # North wing
        (-41.0,  41.0, -28.4, -13.0, True),   # South wing
        (-41.0, -24.5, -28.4,  33.8, False),  # West wing
        ( 24.5,  41.0, -28.4,  33.8, False),  # East wing
    ]
    for wx0, wx1, wy0, wy1, along_x in wings:
        _box(m, wx0, wx1, wy0, wy1, BASE, 4.2, th_rustic)
        _box(m, wx0, wx1, wy0, wy1, 4.2, z_eave, th_wall)
        _box(m, wx0 - 0.3, wx1 + 0.3, wy0 - 0.3, wy1 + 0.3, 4.0, 4.5, th_trim)
        _box(m, wx0 - 0.4, wx1 + 0.4, wy0 - 0.4, wy1 + 0.4, z_eave - 0.7, z_eave + 0.25, th_trim)
        _gable_roof(m, wx0 - 0.35, wx1 + 0.35, wy0 - 0.35, wy1 + 0.35,
                    z_eave + 0.20, z_ridge, th_roof, th_wall, ridge_along_x=along_x, hip=7.5)
        if lod < 2:
            # rusticated ground-floor courses, proud of the plinth
            n_course = 4 if lod == 0 else 2
            for k in range(n_course):
                zz = 0.85 + k * (3.0 / n_course)
                _box(m, wx0 - 0.10, wx1 + 0.10, wy0 - 0.10, wy1 + 0.10,
                     zz, zz + 0.16, th_trim)
        if lod == 0:
            # dormer vents on the outer roofs
            if along_x:
                yc = wy1 if abs(wy1) > abs(wy0) else wy0
                sgn = 1.0 if yc > 0 else -1.0
                for t in (-0.26, 0.26):
                    x = 0.5 * (wx0 + wx1) + t * (wx1 - wx0)
                    _box(m, x - 0.72, x + 0.72, yc - sgn * 0.80, yc + sgn * 0.55,
                         z_eave + 0.10, z_eave + 1.55, th_wall)
                    m.block(x, yc - sgn * 0.125, z_eave + 1.55, 1.84, 1.65,
                            .40, th_roof, top=(0.30, 0.22))
                    _box(m, x - 0.36, x + 0.36, yc - sgn * 0.74, yc - sgn * 0.64,
                         z_eave + 0.45, z_eave + 1.20, void)
            else:
                xc = wx1 if abs(wx1) > abs(wx0) else wx0
                sgn = 1.0 if xc > 0 else -1.0
                for t in (-0.26, 0.26):
                    y = 0.5 * (wy0 + wy1) + t * (wy1 - wy0)
                    _box(m, xc - sgn * 0.80, xc + sgn * 0.55, y - 0.72, y + 0.72,
                         z_eave + 0.10, z_eave + 1.55, th_wall)
                    m.block(xc - sgn * 0.125, y, z_eave + 1.55, 1.65, 1.84,
                            .40, th_roof, top=(0.30, 0.22))
                    _box(m, xc - sgn * 0.74, xc - sgn * 0.64, y - 0.36, y + 0.36,
                         z_eave + 0.45, z_eave + 1.20, void)

    # Projecting central south main entrance pavilion (matches OSM ring x=-13.3..+13.2, y=-33.8..-28.4)
    _box(m, -13.3, 13.2, -33.8, -28.0, BASE, 4.2, th_rustic)
    _box(m, -13.3, 13.2, -33.8, -28.0, 4.2, z_eave + 0.8, th_wall)
    _box(m, -13.6, 13.5, -34.1, -27.8, z_eave + 0.2, z_eave + 1.1, th_trim)
    _gable_roof(m, -13.5, 13.4, -34.0, -27.8, z_eave + 1.05, z_ridge + 0.4, th_roof, th_wall, ridge_along_x=True, hip=3.0)

    # Town Hall red-brick roof chimneys (clearly prominent in ref_05.jpg!)
    if lod < 2:
        for chx, chy in [(-32, 26), (-12, 26), (12, 26), (32, 26),
                         (-32, -21), (12, -21), (32, -21),
                         (-33, 6), (-33, -10), (33, 6), (33, -10)]:
            _box(m, chx - 0.85, chx + 0.85, chy - 0.55, chy + 0.55, z_ridge - 1.5, z_ridge + 1.6, brick)

    # Town Hall Classicist window grids on all 4 outer facades (LOD0/1)
    if lod < 2:
        step = 4.6 if lod == 0 else 7.2
        for sgn, yf in ((1.0, 33.8), (-1.0, -28.4)):
            xs_w = []
            x = -37.0
            while x <= 37.0:
                if not (sgn < 0 and -13.5 <= x <= 13.5):
                    xs_w.append(x)
                x += step
            for wx in xs_w:
                for zw, zh in ((5.4, 2.8), (9.4, 2.2), (12.8, 1.9)):
                    _framed_window(m, wx, yf, 1.44, zh, zw, "y", sgn,
                                   th_trim, void, lod,
                                   hood=(lod == 0 and zw < 6.0))
        # Main entrance pavilion facade (-Y = -33.8)
        for wx in (-9.6, -5.8, -2.0, 2.0, 5.8, 9.6):
            for zw, zh in ((5.4, 3.0), (9.6, 2.3), (13.0, 1.9)):
                _framed_window(m, wx, -33.8, 1.56, zh, zw, "y", -1.0,
                               th_trim, void, lod,
                               hood=(lod == 0 and zw < 6.0))
        _box(m, -2.2, 2.2, -33.98, -33.6, 0.2, 4.1, void)
        for sgn, xf in ((1.0, 41.0), (-1.0, -41.0)):
            y = -24.0
            while y <= 29.0:
                for zw, zh in ((5.4, 2.8), (9.4, 2.2), (12.8, 1.9)):
                    _framed_window(m, xf, y, 1.44, zh, zw, "x", sgn,
                                   th_trim, void, lod,
                                   hood=(lod == 0 and zw < 6.0))
                y += step

    # ------------------------------------------------------------------
    # 2. THE 65 M LVIV TOWN HALL CLOCK TOWER (1835 / 1851)
    #    Exact position from way/683613329: local (-17.35, -0.86)
    # ------------------------------------------------------------------
    tx, ty = -17.35, -0.86
    # Lower sturdy square tower shaft rising out of the west/courtyard wing (z = BASE..42.2 m)
    _box(m, tx - 6.1, tx + 6.1, ty - 5.7, ty + 5.7, BASE, 42.2, th_wall)
    # Horizontal stone cornice belts on shaft (0.28 m overhang, welded)
    _box(m, tx - 6.38, tx + 6.38, ty - 5.98, ty + 5.98, 29.5, 30.3, th_trim)
    _box(m, tx - 6.38, tx + 6.38, ty - 5.98, ty + 5.98, 37.5, 38.2, th_trim)
    # Tall shaft windows in recessed classical surrounds (LOD0/1)
    if lod < 2:
        for zw in (24.5, 32.2):
            for sgn in (-1.0, 1.0):
                _framed_window(m, tx, ty + sgn * 5.7, 2.2, 3.4, zw, "y", sgn,
                               th_trim, void, lod, hood=(lod == 0))
                _framed_window(m, tx + sgn * 6.1, ty, 2.2, 3.4, zw, "x", sgn,
                               th_trim, void, lod, hood=(lod == 0))

    # Projecting corbelled observation balcony gallery (z = 42.2..44.4 m; ref_07.jpg!)
    _box(m, tx - 6.8, tx + 6.8, ty - 6.4, ty + 6.4, 41.6, 42.4, th_trim)
    _box(m, tx - 7.3, tx + 7.3, ty - 6.9, ty + 6.9, 42.4, 43.3, th_trim)
    # Cantilevered stone balustrade: posts, die piers and a moulded top rail
    if lod < 2:
        n_post = 10 if lod == 0 else 6
        for sgn in (-1.0, 1.0):
            for k in range(n_post + 1):
                t = k / n_post
                x = tx - 6.95 + 13.9 * t
                _box(m, x - .13, x + .13, ty + sgn * 6.62 - .13,
                     ty + sgn * 6.62 + .13, 43.3, 44.15, th_trim)
                y = ty - 6.5 + 13.0 * t
                _box(m, tx + sgn * 6.72 - .13, tx + sgn * 6.72 + .13,
                     y - .13, y + .13, 43.3, 44.15, th_trim)
            _box(m, tx - 7.05, tx + 7.05, ty + sgn * 6.70 - .16,
                 ty + sgn * 6.70 + .16, 44.15, 44.42, th_trim)
            _box(m, tx + sgn * 6.80 - .16, tx + sgn * 6.80 + .16,
                 ty - 6.6, ty + 6.6, 44.15, 44.42, th_trim)
        # slim inner iron handrail
        m.beam((tx - 6.7, ty - 6.45, 43.95), (tx + 6.7, ty - 6.45, 43.95),
               .07, iron)
        m.beam((tx - 6.7, ty + 6.45, 43.95), (tx + 6.7, ty + 6.45, 43.95),
               .07, iron)
        m.beam((tx - 6.7, ty - 6.45, 43.95), (tx - 6.7, ty + 6.45, 43.95),
               .07, iron)
        m.beam((tx + 6.7, ty - 6.45, 43.95), (tx + 6.7, ty + 6.45, 43.95),
               .07, iron)

    # Set-back square clock stage (z = 43.3..57.6 m, 9.2 x 9.0 m)
    _box(m, tx - 4.6, tx + 4.6, ty - 4.5, ty + 4.5, 43.3, 57.6, th_wall)
    # Corner pilasters on clock stage
    if lod < 2:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                _box(m, tx + sx * 4.5 - 0.55, tx + sx * 4.5 + 0.55,
                     ty + sy * 4.4 - 0.55, ty + sy * 4.4 + 0.55, 43.3, 57.5, th_trim)

    # Four large circular clock dials at z = 52.8 m (r = 1.65 m; ref_07.jpg!)
    _clock_disc(m, tx, ty + 4.5, 52.8, 0.0,  1.0, 1.65, void, gold)
    _clock_disc(m, tx, ty - 4.5, 52.8, 0.0, -1.0, 1.65, void, gold)
    _clock_disc(m, tx + 4.6, ty, 52.8,  1.0, 0.0, 1.65, void, gold)
    _clock_disc(m, tx - 4.6, ty, 52.8, -1.0, 0.0, 1.65, void, gold)

    # Bold projecting upper tower cornice and top viewing platform
    _box(m, tx - 5.2, tx + 5.2, ty - 5.1, ty + 5.1, 57.3, 58.3, th_trim)
    _box(m, tx - 5.6, tx + 5.6, ty - 5.5, ty + 5.5, 58.3, 58.9, th_trim)
    if lod < 2:
        # open top-platform balustrade
        for sgn in (-1.0, 1.0):
            for k in range(9 if lod == 0 else 5):
                t = k / (8 if lod == 0 else 4)
                x = tx - 5.1 + 10.2 * t
                _box(m, x - .13, x + .13, ty + sgn * 5.24 - .13,
                     ty + sgn * 5.24 + .13, 58.9, 59.75, th_trim)
                y = ty - 5.0 + 10.0 * t
                _box(m, tx + sgn * 5.28 - .13, tx + sgn * 5.28 + .13,
                     y - .13, y + .13, 58.9, 59.75, th_trim)
            _box(m, tx - 5.25, tx + 5.25, ty + sgn * 5.30 - .15,
                 ty + sgn * 5.30 + .15, 59.75, 60.0, th_trim)
            _box(m, tx + sgn * 5.34 - .18, tx + sgn * 5.34 + .18,
                 ty - 5.05, ty + 5.05, 59.75, 60.0, th_trim)
    # Octagonal lantern drum (59.1..61.0 m) with arched vent openings
    def oct_ring(cx, cy, z, r):
        return [(cx + r * math.cos(math.pi / 8 + math.tau * i / 8),
                 cy + r * math.sin(math.pi / 8 + math.tau * i / 8), z)
                for i in range(8)]
    m.prism(oct_ring(tx, ty, 59.1, 3.35), oct_ring(tx, ty, 61.0, 3.15), th_wall)
    if lod < 2:
        for i in range(8):
            ang = math.pi / 8 + math.tau * i / 8
            u, v = math.cos(ang), math.sin(ang)
            f = face(tx + 3.16 * u, ty + 3.16 * v, 0, u, v)
            m.add([f(-.70, 59.6, .05), f(.70, 59.6, .05),
                   f(.70, 60.5, .05), f(0.0, 60.85, .05),
                   f(-.70, 60.5, .05)], [(0, 1, 2, 3, 4)], void)
            m.beam(f(-.70, 60.5, .10), f(0.0, 60.85, .10), .10, th_trim)
    _box(m, tx - 3.35, tx + 3.35, ty - 3.35, ty + 3.35, 61.0, 61.28, th_trim)
    # Ribbed patinated-copper cupola (61.28..63.0 m)
    cup = material("Tower cupola patinated copper", (0.205, 0.360, 0.300),
                   0.62, 0.18)
    _dome(m, tx, ty, 61.28, 3.20, 1.72, cup,
          segs=(16, 12, 8)[lod], rings=4)
    if lod < 2:
        for i in range(8):
            ang = math.tau * i / 8 + math.pi / 8
            pts = []
            for k in range(4):
                phi = (math.pi * .5) * k / 3
                rr = 3.20 * math.cos(phi)
                zz = 61.30 + 1.70 * math.sin(phi)
                pts.append((tx + rr * math.cos(ang), ty + rr * math.sin(ang),
                            zz + .04))
            for a, b in zip(pts, pts[1:]):
                m.beam(a, b, .09, gold)
    # Lantern, ribs and the slender spire to the exact 65.0 m apex
    _box(m, tx - 1.15, tx + 1.15, ty - 1.15, ty + 1.15, 62.98, 63.18, th_trim)
    if lod < 2:
        for i in range(8):
            ang = math.tau * i / 8 + math.pi / 8
            m.block(tx + .92 * math.cos(ang), ty + .92 * math.sin(ang),
                    63.18, .18, .18, .76, th_trim)
    else:
        # solid lantern shaft so the upper stage stays one welded component
        _box(m, tx - .78, tx + .78, ty - .78, ty + .78, 63.18, 63.94, th_trim)
    _box(m, tx - 1.02, tx + 1.02, ty - 1.02, ty + 1.02, 63.94, 64.12, th_trim)
    m.prism([(tx - .92, ty - .92, 64.10), (tx + .92, ty - .92, 64.10),
             (tx + .92, ty + .92, 64.10), (tx - .92, ty + .92, 64.10)],
            [(tx - .05, ty - .05, 65.0), (tx + .05, ty - .05, 65.0),
             (tx + .05, ty + .05, 65.0), (tx - .05, ty + .05, 65.0)], cup)
    m.beam((tx, ty, 64.98), (tx, ty, 65.0), .10, gold, sides=6)

    # ------------------------------------------------------------------
    # 3. FOUR PERIMETER ROWS OF RYNOK SQUARE BURGHER HOUSES (KAMIENICE)
    #    Each row built from the exact pinned OSM frontage intervals as
    #    separate narrow townhouse blocks with their own pitched roofs!
    # ------------------------------------------------------------------
    # South row (-Y, facing +Y into square at y = -60.3): 11 individual houses
    south_row = [
        (-63.7, -53.0, -86.0, -60.4, 15.2, 3.8, 0, 2, False),
        (-53.0, -44.6, -83.0, -60.4, 14.4, 3.5, 4, 0, True),
        (-44.6, -34.3, -85.0, -60.4, 15.8, 4.0, 1, 1, False),
        (-34.3, -23.8, -87.0, -60.3, 14.8, 3.6, 2, 2, False),
        (-23.8,  -6.7, -86.0, -60.3, 16.4, 4.2, 4, 0, True),
        ( -6.7,   3.3, -76.0, -60.2, 13.8, 3.4, 3, 3, False),
        (  3.3,  11.8, -86.0, -60.2, 15.0, 3.8, 5, 0, False),
        ( 11.8,  20.4, -85.5, -60.1, 14.2, 3.6, 0, 2, True),
        ( 20.4,  30.0, -85.5, -60.1, 15.6, 4.0, 1, 1, False),
        ( 30.0,  42.0, -88.0, -60.1, 15.0, 3.8, 4, 0, False),
        ( 42.0,  57.0, -88.0, -60.0, 15.4, 3.8, 3, 1, False),
        ( 57.0,  69.6, -88.0, -59.8, 16.0, 4.0, 2, 2, True),
    ]
    for x0, x1, y0, y1, eh, rh, wi, ri, att in south_row:
        _burgher_house(m, x0, x1, y0, y1, eh, rh, True,
                       h_walls[wi], h_roofs[ri], th_trim, void, brick, lod,
                       attic=att, square_side="+y")

    # North row (+Y, facing -Y into square at y = +72.8): 13 individual houses
    north_row = [
        (-62.3, -52.2, 73.9,  93.7, 15.2, 3.8, 5, 0, False),
        (-52.2, -43.5, 73.8,  98.0, 14.6, 3.6, 0, 2, False),
        (-43.5, -33.4, 73.6, 102.0, 15.8, 4.0, 4, 1, True),
        (-33.4, -23.2, 73.5, 102.0, 14.8, 3.6, 1, 0, False),
        (-23.2, -13.0, 73.3, 102.0, 15.6, 3.8, 3, 2, False),
        (-13.0,  -4.6, 73.1,  98.0, 13.4, 3.4, 2, 3, False),
        ( -4.6,   4.5, 73.0, 102.0, 13.8, 3.6, 0, 0, True),
        (  4.5,  14.5, 72.8,  97.0, 14.0, 3.5, 4, 2, False),
        ( 14.5,  22.5, 72.7,  98.5, 15.4, 3.8, 1, 1, False),
        ( 22.5,  33.1, 72.5, 102.0, 13.8, 3.6, 5, 0, False),
        ( 33.1,  43.6, 72.3, 102.0, 15.6, 4.0, 0, 2, True),
        ( 43.6,  53.5, 72.2, 102.0, 13.6, 3.4, 3, 3, False),
        ( 53.5,  72.4, 71.8, 100.0, 16.0, 4.0, 4, 0, True),
    ]
    for x0, x1, y0, y1, eh, rh, wi, ri, att in north_row:
        _burgher_house(m, x0, x1, y0, y1, eh, rh, True,
                       h_walls[wi], h_roofs[ri], th_trim, void, brick, lod,
                       attic=att, square_side="-y")

    # West row (-X, facing +X into square at x = -71.3): 10 individual houses
    west_row = [
        (-98.0, -71.4, -47.7, -38.3, 13.8, 3.5, 0, 2, True),   # Scholz-Wolfowicz
        (-98.0, -71.4, -38.3, -28.4, 15.4, 3.8, 4, 0, False),
        (-98.0, -71.3, -28.4, -18.4, 14.6, 3.6, 1, 1, False),
        (-98.0, -71.3, -18.4,  -9.1, 15.2, 3.8, 2, 2, False),
        (-93.8, -71.3,  -9.1,  -1.0, 14.4, 3.6, 5, 0, False),
        (-98.0, -71.3,  -1.0,   9.7, 13.6, 3.4, 3, 3, True),   # Hepner
        (-98.0, -71.3,   9.7,  29.1, 16.0, 4.0, 4, 0, True),   # Korytowski
        (-86.0, -71.3,  29.1,  36.4, 14.8, 3.6, 0, 2, False),
        (-98.0, -71.3,  36.4,  45.4, 15.4, 3.8, 1, 1, False),
        (-92.0, -71.2,  45.4,  63.0, 17.6, 4.2, 5, 0, True),   # Zipper corner house
    ]
    for x0, x1, y0, y1, eh, rh, wi, ri, att in west_row:
        _burgher_house(m, x0, x1, y0, y1, eh, rh, False,
                       h_walls[wi], h_roofs[ri], th_trim, void, brick, lod,
                       attic=att, square_side="+x")

    # East row (+X, facing -X into square at x = +81.6): 9 iconic houses incl. Black House & Korniakt!
    east_row = [
        (80.9, 108.0, -52.3, -31.1, 14.4, 3.6, 4, 0, True),   # Bandinelli / Lubomirski Palace
        (81.2, 106.8, -31.1, -15.0, 15.6, 3.8, 0, 2, True),   # Latin Archbishops' Palace
        (81.4, 108.0, -15.0,  -4.5, 15.2, 3.8, 1, 0, False),
        (81.6, 108.0,  -4.5,   5.1, 16.2, 3.8, 6, 1, True),   # BLACK HOUSE (Chorna Kamianytsia!)
        (81.7, 108.0,   5.1,  22.0, 16.4, 3.6, 4, 0, True),   # KORNIAKT PALACE (wide Renaissance front)
        (82.0, 108.0,  22.0,  32.9, 14.8, 3.6, 3, 2, False),
        (82.1, 108.0,  32.9,  43.5, 15.4, 3.8, 2, 1, False),
        (82.3, 108.0,  43.5,  52.0, 14.6, 3.6, 0, 2, False),
        (82.4, 108.0,  52.0,  62.5, 15.8, 3.8, 5, 0, True),
    ]
    for x0, x1, y0, y1, eh, rh, wi, ri, att in east_row:
        _burgher_house(m, x0, x1, y0, y1, eh, rh, False,
                       h_walls[wi], h_roofs[ri], th_trim, void, brick, lod,
                       attic=att, square_side="-x")


if __name__ == "__main__":
    export("lviv-rynok-town-hall", SIZE, build, grade=(0.0, -33.5))
