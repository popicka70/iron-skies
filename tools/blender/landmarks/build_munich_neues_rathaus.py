"""Neues Rathaus (New Town Hall), Munich — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Neo-Gothic municipal palace on the north side of Marienplatz by Georg von
Hauberrisser (built 1867-1909). Published dimensions: ~100 m Marienplatz south
facade, ~9,159 m2 footprint enclosing six courtyards (including the Prunkhof),
85 m central Rathausturm (Glockenspiel clock tower) topped by the gilded
Muenchner Kindl.

Mid-1944 state:
- Standing structurally intact following the 24/25 April 1944 RAF night raid on
  Munich's Altstadt (the heavier damage to the rear Landschaftstrasse wing and
  roof sections occurred later in Dec 1944 / Jan 1945; the 85 m Glockenspiel
  tower survived the war intact). A weathered dark emergency roof repair patch
  sits on the north-east Landschaftstrasse wing. Plain architectural exterior
  only; no flags or banners.

OSM anchor: relation/147095 in bayern-261201.osm.pbf (9,532.9 m2 outer ring,
oriented envelope 113.947 x 91.821 m, +X bearing 97.1363 deg ESE along
Marienplatz, -Y south Marienplatz facade with the Rathausturm projecting at
x = -22.5, y = -45.5).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_origin 529.34 m
MSL, footprint span 8.52 m from 522.53 to 531.05 m). Deep -12.0 m limestone
footings prevent any floating on the Marienplatz-to-Marienhof slope.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle
from landmark_mesh import export, material
from masonry import section

SIZE = (113.947, 91.821)
BASE = -12.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _gable_roof_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable, *, hip=0.0):
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0 + hip, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (x1 - hip, ym, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    end_mat = mat_roof if hip > 0.5 else mat_gable
    m.add_faces(st, [(0, 2, 1), (3, 4, 5)], end_mat)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1), (1, 4, 3, 0)], mat_roof)


def _gable_roof_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable, *, hip=0.0):
    xm = 0.5 * (x0 + x1)
    verts = [
        (x0, y0, z_eave), (x1, y0, z_eave), (xm, y0 + hip, z_ridge),
        (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1 - hip, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    end_mat = mat_roof if hip > 0.5 else mat_gable
    m.add_faces(st, [(0, 1, 2), (3, 5, 4)], end_mat)
    m.add_faces(st, [(0, 2, 5, 3), (2, 1, 4, 5), (1, 0, 3, 4)], mat_roof)


def _pinnacle(m, cx, cy, z0, r, h, mat, lod):
    section(m, cx, cy, [
        (z0, r), (z0 + h * 0.42, r * 0.85), (z0 + h, 0.06),
    ], mat, (6, 4, 4)[lod], math.pi / 4.0)


def _clock_dial(m, cx, cy, cz, r, nx, ny, mat_dial, mat_dark, lod):
    tx, ty = -ny, nx
    n = (14, 8, 6)[lod]
    pts = [(cx + nx * 0.12 + tx * r * math.cos(math.tau * i / n),
            cy + ny * 0.12 + ty * r * math.cos(math.tau * i / n),
            cz + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], mat_dial)
    if lod < 2:
        r2 = r * 0.65
        pts2 = [(cx + nx * 0.18 + tx * r2 * math.cos(math.tau * i / n),
                 cy + ny * 0.18 + ty * r2 * math.cos(math.tau * i / n),
                 cz + r2 * math.sin(math.tau * i / n)) for i in range(n)]
        m.add(pts2, [tuple(range(n))], mat_dark)


def _light(m, f, u, z, w, h, glass, trim, *, lights=2, pointed=True):
    """One flat framed Neo-Gothic light: trim backing, dark pane, mullion."""
    r = w * 0.5
    if pointed:
        spring = z + h - min(r * 0.85, h * 0.28)
        outer = [(-r - .16, z - .14), (r + .16, z - .14), (r + .16, spring),
                 (0, z + h + .10), (-r - .16, spring)]
        inner = [(-r, z), (r, z), (r, spring), (0, z + h), (-r, spring)]
    else:
        spring = z + h
        outer = [(-r - .16, z - .14), (r + .16, z - .14), (r + .16, spring + .10),
                 (-r - .16, spring + .10)]
        inner = [(-r, z), (r, z), (r, spring), (-r, spring)]
    m.add([f(u + x, zz, .035) for x, zz in outer],
          [tuple(range(len(outer)))], trim)
    m.add([f(u + x, zz, .070) for x, zz in inner],
          [tuple(range(len(inner)))], glass)
    m.add([f(u - .05, z + .02, .095), f(u + .05, z + .02, .095),
           f(u + .05, spring - .04, .095), f(u - .05, spring - .04, .095)],
          [(0, 1, 2, 3)], trim)
    if lights > 1:
        tz = z + h * .55
        m.add([f(u - r + .05, tz - .05, .095), f(u + r - .05, tz - .05, .095),
               f(u + r - .05, tz + .05, .095), f(u - r + .05, tz + .05, .095)],
              [(0, 1, 2, 3)], trim)


def _window_band_y(m, x0, x1, y_wall, ny, z_tiers, spacing, w, h, mat_void, lod,
                   trim=None, lights=2, hood=False, ornate=False):
    """Rhythmic Neo-Gothic window bays along an X-running facade.

    LOD0 draws recessed lights; ``ornate`` uses the full carved lancet for the
    principal facades, the rest use a cheap flat framed reveal. LOD1 keeps the
    flat dark reveal and LOD2 omits the band.
    """
    if lod == 2:
        return
    count = max(2, int((x1 - x0) / spacing))
    off = 0.06 * ny
    for z0 in z_tiers:
        for k in range(count):
            cx = x0 + (x1 - x0) * ((k + 0.5) / count)
            hw = w * 0.5
            if lod == 1:
                pts = [
                    (cx - hw, y_wall + off, z0), (cx + hw, y_wall + off, z0),
                    (cx + hw, y_wall + off, z0 + h), (cx - hw, y_wall + off, z0 + h),
                ]
                m.add(pts, [(0, 1, 2, 3) if ny < 0 else (1, 0, 3, 2)], mat_void)
                continue
            f = face(cx, y_wall, 0, 0, ny)
            if ornate:
                g = lambda v, t, p: f(v, z0 + t, p)
                lancet(m, g, w, h, mat_void, trim or mat_void, lod,
                       lights=lights if w >= 1.6 else 1)
                m.beam(g(-w * 0.70, -.18, .10), g(w * 0.70, -.18, .10), .26,
                       trim, depth=.26)
                if hood:
                    apex = z0 + h + w * 0.30
                    m.beam(f(-w * 0.66, z0 + h - .10, .20), f(0, apex, .24),
                           .14, trim)
                    m.beam(f(0, apex, .24), f(w * 0.66, z0 + h - .10, .20),
                           .14, trim)
            else:
                _light(m, f, 0.0, z0, w, h, mat_void, trim or mat_void,
                       lights=lights if w >= 1.6 else 1)
                if hood:
                    apex = z0 + h + w * 0.30
                    m.add([f(-w * .70, z0 + h - .05, .06), f(0, apex, .06),
                           f(w * .70, z0 + h - .05, .06)],
                          [(0, 1, 2)], trim or mat_void)


def _window_band_x(m, y0, y1, x_wall, nx, z_tiers, spacing, w, h, mat_void, lod,
                   trim=None, lights=2, hood=False, ornate=False):
    if lod == 2:
        return
    count = max(2, int((y1 - y0) / spacing))
    off = 0.06 * nx
    for z0 in z_tiers:
        for k in range(count):
            cy = y0 + (y1 - y0) * ((k + 0.5) / count)
            hw = w * 0.5
            if lod == 1:
                pts = [
                    (x_wall + off, cy - hw, z0), (x_wall + off, cy + hw, z0),
                    (x_wall + off, cy + hw, z0 + h), (x_wall + off, cy - hw, z0 + h),
                ]
                m.add(pts, [(0, 1, 2, 3) if nx > 0 else (1, 0, 3, 2)], mat_void)
                continue
            f = face(x_wall, cy, 0, nx, 0)
            if ornate:
                g = lambda v, t, p: f(v, z0 + t, p)
                lancet(m, g, w, h, mat_void, trim or mat_void, lod,
                       lights=lights if w >= 1.6 else 1)
                m.beam(g(-w * 0.70, -.18, .10), g(w * 0.70, -.18, .10), .26,
                       trim, depth=.26)
                if hood:
                    apex = z0 + h + w * 0.30
                    m.beam(f(-w * 0.66, z0 + h - .10, .20), f(0, apex, .24),
                           .14, trim)
                    m.beam(f(0, apex, .24), f(w * 0.66, z0 + h - .10, .20),
                           .14, trim)
            else:
                _light(m, f, 0.0, z0, w, h, mat_void, trim or mat_void,
                       lights=lights if w >= 1.6 else 1)
                if hood:
                    apex = z0 + h + w * 0.30
                    m.add([f(-w * .70, z0 + h - .05, .06), f(0, apex, .06),
                           f(w * .70, z0 + h - .05, .06)],
                          [(0, 1, 2)], trim or mat_void)



def _pilasters_y(m, x0, x1, y_wall, ny, z0, z1, spacing, mat, lod, width=.52,
                 depth=.18):
    if lod == 2:
        return
    count = max(2, int((x1 - x0) / spacing))
    for k in range(count + 1):
        cx = x0 + (x1 - x0) * k / count
        m.block(cx, y_wall + ny * depth * 0.5, z0, width, depth, z1 - z0, mat)


def _pilasters_x(m, y0, y1, x_wall, nx, z0, z1, spacing, mat, lod, width=.52,
                 depth=.18):
    if lod == 2:
        return
    count = max(2, int((y1 - y0) / spacing))
    for k in range(count + 1):
        cy = y0 + (y1 - y0) * k / count
        m.block(x_wall + nx * depth * 0.5, cy, z0, depth, width, z1 - z0, mat)


def _course_y(m, x0, x1, y_wall, ny, z, mat, depth=.22, h=.42):
    m.block(0.5 * (x0 + x1), y_wall + ny * depth * 0.5, z, x1 - x0, depth, h,
            mat)


def _course_x(m, y0, y1, x_wall, nx, z, mat, depth=.22, h=.42):
    m.block(x_wall + nx * depth * 0.5, 0.5 * (y0 + y1), z, depth, y1 - y0, h,
            mat)


def _dormer(m, cx, cy, z_base, w, d, mat_body, mat_roof, mat_void):
    """A small gabled slate dormer with a dark window on its -Y face."""
    m.block(cx, cy, z_base, w, d, 1.7, mat_body)
    _gable_roof_y(m, cx - w / 2 - .18, cx + w / 2 + .18, cy - d / 2 - .16,
                  cy + d / 2 + .16, z_base + 1.7, z_base + 3.5, mat_roof,
                  mat_body)
    yf = cy - d / 2 - .17
    m.add([(cx - w * .28, yf, z_base + .35), (cx + w * .28, yf, z_base + .35),
           (cx + w * .28, yf, z_base + 1.35), (cx - w * .28, yf, z_base + 1.35)],
          [(1, 0, 3, 2)], mat_void)


def _chimney(m, cx, cy, z, mat_body, mat_cap):
    m.block(cx, cy, z, .95, .90, 2.6, mat_body)
    m.block(cx, cy, z + 2.6, 1.18, 1.12, .24, mat_cap)



def _build_rathausturm(m, cx, cy, mats, lod):
    """Iconic 85 m Neo-Gothic Glockenspiel Clock Tower (ref_1.jpg)."""
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    copper = mats["copper"]
    gold = mats["gold"]
    void = mats["void"]

    hw = 6.2
    # Deep footing & main square Neo-Gothic tower shaft (z = BASE .. 54.0 m)
    _box(m, cx - hw - 0.3, cx + hw + 0.3, cy - hw - 0.3, cy + hw + 0.3, BASE, 3.0, dark_st)
    _box(m, cx - hw, cx + hw, cy - hw, cy + hw, 3.0, 54.0, stone)
    # Recessed grand pointed entry portal & lower windows on south Marienplatz tower base
    _window_band_y(m, cx - 3.2, cx + 3.2, cy - hw, -1, [0.4], 6.4, 3.8, 7.6, void, lod, trim, ornate=True)
    _window_band_y(m, cx - 4.0, cx + 4.0, cy - hw, -1, [11.5, 16.5], 2.6, 1.4, 3.2, void, lod, trim, ornate=True)

    # Projecting twin semi-octagonal front corner turret piers matching OSM pts 7..23 (y = -45.5)
    for sx in (-1, 1):
        section(m, cx + sx * 6.1, cy - 5.2, [(BASE, 1.35), (42.0, 1.25), (46.5, 0.12)], trim, (8, 6, 4)[lod])

    # Projecting Glockenspiel oriel bay on south Marienplatz face (z = 22.0 .. 37.5 m) + verdigris gable hood
    _box(m, cx - 3.6, cx + 3.6, cy - hw - 1.50, cy - hw + 0.4, 22.0, 35.5, trim)
    _box(m, cx - 2.6, cx + 2.6, cy - hw - 1.60, cy - hw - 1.30, 24.5, 33.8, void)
    _gable_roof_y(m, cx - 3.8, cx + 3.8, cy - hw - 1.80, cy - hw + 0.5, 35.4, 41.2, copper, trim)
    # Two-tier overhanging loggia balconies at the foot and head of the oriel.
    for bz in (21.4, 35.0):
        _box(m, cx - 3.55, cx + 3.55, cy - hw - 1.72, cy - hw + 0.05, bz,
             bz + .55, trim)
        _box(m, cx - 3.55, cx + 3.55, cy - hw - 1.72, cy - hw - 1.54, bz + .55,
             bz + 1.28, trim)
        if lod == 0:
            for bx in (-3.0, -1.5, 0.0, 1.5, 3.0):
                m.block(cx + bx, cy - hw - 1.63, bz + .55, .20, .20, .75, trim)
            _box(m, cx - 3.55, cx + 3.55, cy - hw - 1.76, cy - hw - 1.58,
                 bz + 1.24, bz + 1.40, trim)
        if lod < 2:
            for bx in (-2.9, 0.0, 2.9):
                m.beam((cx + bx, cy - hw - 1.66, bz + .1),
                       (cx + bx, cy - hw + .02, bz - 1.35), .26, trim)


    # Ornate projecting stone gallery cornices (z = 38.0, 53.5 m)
    _box(m, cx - hw - 0.65, cx + hw + 0.65, cy - hw - 0.65, cy + hw + 0.65, 37.6, 39.0, trim)
    _box(m, cx - hw - 0.85, cx + hw + 0.85, cy - hw - 0.85, cy + hw + 0.85, 53.2, 55.2, trim)

    # Four circular clock dials at z = 48.0 m + tall paired belfry lancets below (z = 40..46 m)
    for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        _clock_dial(m, cx + nx * hw, cy + ny * hw, 48.6, 2.05, nx, ny, mats["clock"], void, lod)
        if lod < 2:
            tx, ty = -ny, nx
            for du in (-2.0, 2.0):
                wx, wy = cx + nx * (hw + 0.08) + tx * du, cy + ny * (hw + 0.08) + ty * du
                pts = [
                    (wx - tx * 0.9, wy - ty * 0.9, 40.0), (wx + tx * 0.9, wy + ty * 0.9, 40.0),
                    (wx + tx * 0.9, wy + ty * 0.9, 45.6), (wx - tx * 0.9, wy - ty * 0.9, 45.6),
                ]
                m.add(pts, [(0, 1, 2, 3)], void)

    # Four octagonal corner turrets flanking the upper octagon (z = 54.0 .. 67.5 m)
    for sx in (-1, 1):
        for sy in (-1, 1):
            tx, ty = cx + sx * 5.2, cy + sy * 5.2
            section(m, tx, ty, [(54.0, 1.30), (60.5, 1.12), (63.8, 0.92),
                               (64.6, 0.72)], trim, (8, 6, 4)[lod], math.pi / 8.0)
            section(m, tx, ty, [(64.4, 0.80), (67.5, 0.06)], trim,
                    (8, 6, 4)[lod], math.pi / 8.0)
            if lod == 0:
                for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                    m.add([(tx + nx * 1.06 - ny * .22, ty + ny * 1.06 + nx * .22, 57.0),
                           (tx + nx * 1.06 + ny * .22, ty + ny * 1.06 - nx * .22, 57.0),
                           (tx + nx * 1.06 + ny * .22, ty + ny * 1.06 - nx * .22, 60.5),
                           (tx + nx * 1.06 - ny * .22, ty + ny * 1.06 + nx * .22, 60.5)],
                          [(0, 1, 2, 3)], void)


    # Octagonal upper Neo-Gothic belfry lantern stage (z = 54.5 .. 68.5 m)
    section(m, cx, cy, [(54.5, 4.45), (67.8, 4.15)], stone, 8, math.pi / 8.0)
    section(m, cx, cy, [(67.4, 4.55), (68.6, 4.55)], trim, 8, math.pi / 8.0)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa * 0.72, ca * 0.72
            wx, wy = cx + 4.18 * ca, cy + 4.18 * sa
            m.add([
                (wx - tx, wy - ty, 56.5), (wx + tx, wy + ty, 56.5),
                (wx + tx, wy + ty, 65.5), (wx - tx, wy - ty, 65.5),
            ], [(0, 1, 2, 3)], void)

    # Steep Neo-Gothic pinnacled stone spire (z = 68.4 .. 81.8 m) + gilded Muenchner Kindl to 85.0 m
    section(m, cx, cy, [
        (68.4, 3.85), (73.5, 2.35), (78.5, 1.15), (81.8, 0.30),
    ], trim, 8, math.pi / 8.0)
    if lod == 0:
        for k in range(4):
            a = k * math.pi * 0.5
            _pinnacle(m, cx + 3.4 * math.cos(a), cy + 3.4 * math.sin(a), 68.4, 0.75, 6.2, trim, lod)
    # Gilded finial & Muenchner Kindl silhouette (z = 81.6 .. 85.0 m)
    section(m, cx, cy, [
        (81.6, 0.24), (82.8, 0.45), (84.2, 0.32), (85.0, 0.08),
    ], gold, (8, 6, 4)[lod])


def build(m, lod):
    # Calibrated weathered warm grey-tan Bavarian Muschelkalk/limestone (ref_1.jpg:
    # distinctly warm grey-ochre, NEVER glaring white at noon!)
    mats = {
        "stone": material("RathausLimestone", (0.31, 0.28, 0.23), 0.90),
        "stone_dark": material("RathausBaseStone", (0.22, 0.20, 0.17), 0.93),
        "trim": material("RathausCarvedTrim", (0.38, 0.35, 0.29), 0.88),
        "slate": material("RathausDarkSlate", (0.14, 0.15, 0.17), 0.84),
        "slate_alt": material("RathausWeatheredSlate", (0.19, 0.17, 0.16), 0.88),
        "patch": material("RathausPatch1944", (0.11, 0.10, 0.09), 0.94),
        "copper": material("RathausCopperGreen", (0.12, 0.28, 0.21), 0.52, metallic=0.35),
        "clock": material("RathausClockDial", (0.64, 0.61, 0.54), 0.76),
        "gold": material("RathausGiltKindl", (0.76, 0.58, 0.18), 0.28, metallic=0.86),
        "court": material("RathausPrunkhofCobble", (0.18, 0.17, 0.15), 0.96),
        "void": material("RathausWindowVoid", (0.04, 0.04, 0.05), 0.85),
    }
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    slate = mats["slate"]
    void = mats["void"]

    # --- 1. Enclosed Interior Courtyard Cobble Base (sunk inside the 4 wings, no exterior apron) ---
    _box(m, -48.0, 44.0, -38.0, 40.0, BASE, 0.0, mats["court"])

    # --- 2. Four Main Neo-Gothic Perimeter Wings + Interior Cross-Wings (Separate Pitched Roofs!) ---
    # South Marienplatz Grand Wing (x = -52.5..+48.0, y = -43.3..-27.5, eave 22.8 m, ridge 31.2 m)
    _box(m, -52.5, 48.0, -43.3, -27.5, BASE, 3.0, dark_st)
    _box(m, -52.5, 48.0, -43.3, -27.5, 3.0, 22.8, stone)
    _box(m, -52.8, 48.3, -43.7, -27.2, 22.4, 23.4, trim)
    _gable_roof_x(m, -52.6, 48.1, -43.5, -27.3, 22.8, 31.4, slate, stone, hip=3.0)
    # Ground-floor pointed arcade recesses + 3 storeys of Gothic windows along Marienplatz
    _window_band_y(m, -50.0, -29.5, -43.3, -1, [1.0], 4.8, 2.8, 5.2, void, lod, trim, ornate=True)
    _window_band_y(m, -50.0, -29.5, -43.3, -1, [8.6, 13.8, 18.2], 4.4, 1.8, 3.2, void, lod, trim, hood=True, ornate=True)
    _window_band_y(m, -15.0, 46.5, -43.3, -1, [1.0], 4.8, 2.8, 5.2, void, lod, trim, ornate=True)
    _window_band_y(m, -15.0, 46.5, -43.3, -1, [8.6, 13.8, 18.2], 4.4, 1.8, 3.2, void, lod, trim, hood=True, ornate=True)
    # Projecting bay buttresses and moulded floor courses articulate the long front.
    _pilasters_y(m, -50.5, 46.8, -43.3, -1, 3.0, 22.6, 4.4, trim, lod,
                 width=.46, depth=.20)
    _pilasters_y(m, -50.5, 47.0, -43.3, -1, 0.0, 7.4, 4.8, stone, lod,
                 width=.64, depth=.30)
    for cz in (3.2, 7.5, 13.2, 18.9):
        _course_y(m, -50.5, 47.0, -43.3, -1, cz, trim, depth=.20, h=.34)
    # Inner (courtyard) face of the south wing: two tiers of simpler reveals.
    _window_band_y(m, -50.0, 46.0, -27.5, 1, [8.6, 14.0], 4.8, 1.7, 3.0, void, lod, trim)

    # North Landschaftstrasse Wing (x = -56.8..+56.5, y = +30.5..+45.9, eave 22.0 m, ridge 30.2 m)
    _box(m, -56.8, 56.5, 30.5, 45.9, BASE, 22.0, stone)
    _box(m, -57.0, 56.7, 30.2, 46.1, 21.6, 22.5, trim)
    _gable_roof_x(m, -56.9, 56.6, 30.3, 46.0, 22.0, 30.2, slate, stone, hip=3.0)
    _window_band_y(m, -54.0, 54.0, 45.9, 1, [6.5, 11.8, 16.8], 4.8, 1.8, 3.2, void, lod, trim, hood=True)
    for cz in (3.2, 7.4, 13.0, 18.6):
        _course_y(m, -54.0, 54.0, 45.9, 1, cz, trim, depth=.16, h=.32)
    _window_band_y(m, -54.0, 54.0, 30.5, -1, [8.6, 14.0], 4.8, 1.7, 3.0, void, lod, trim)
    # Subtle mid-1944 wartime repair patch on NE Landschaftstrasse roof slope (post-Apr 1944 raid)
    if lod < 2:
        m.add([
            (22.0, 38.8, 29.8), (42.0, 38.8, 29.8),
            (42.0, 44.6, 23.8), (22.0, 44.6, 23.8),
        ], [(0, 1, 2, 3)], mats["patch"])

    # West Weinstrasse Wing (following slight OSM taper: x = -56.9..-40.0 north, -53.2..-38.5 south)
    _box(m, -56.6, -40.5, -10.0, 31.0, BASE, 22.2, stone)
    _gable_roof_y(m, -56.8, -40.3, -10.0, 31.2, 22.2, 30.4, slate, stone)
    _box(m, -53.8, -39.0, -30.0, -9.5, BASE, 22.2, stone)
    _gable_roof_y(m, -54.0, -38.8, -30.2, -9.5, 22.2, 30.4, slate, stone)
    _window_band_x(m, -8.0, 30.0, -56.6, -1, [6.5, 11.8, 16.8], 5.2, 1.8, 3.2, void, lod, trim, hood=True)
    _window_band_x(m, -28.0, -10.0, -53.8, -1, [8.6, 14.0, 18.2], 4.8, 1.7, 3.0, void, lod, trim)
    _pilasters_x(m, -8.0, 30.0, -56.6, -1, 3.0, 22.0, 5.0, trim, lod,
                 width=.46, depth=.18)
    _pilasters_x(m, -28.0, -10.0, -53.8, -1, 3.0, 22.0, 5.0, trim, lod,
                 width=.46, depth=.18)
    for cz in (3.2, 7.4, 13.0, 18.6):
        _course_x(m, -8.0, 30.0, -56.6, -1, cz, trim, depth=.18, h=.32)
        _course_x(m, -28.0, -10.0, -53.8, -1, cz, trim, depth=.18, h=.32)
    _window_band_x(m, -8.0, 30.0, -40.5, 1, [8.6, 14.0], 4.8, 1.7, 3.0, void, lod, trim)
    _window_band_x(m, -28.0, -10.0, -39.0, 1, [8.6, 14.0], 4.8, 1.7, 3.0, void, lod, trim)

    # East Dienerstrasse Wing (stepped matching OSM pts 30..40: x = +35..+48.5 south, +39..+54.8 north)
    _box(m, 34.5, 48.2, -28.0, 2.0, BASE, 22.2, stone)
    _gable_roof_y(m, 34.3, 48.4, -28.0, 2.2, 22.2, 30.4, slate, stone)
    _box(m, 37.5, 53.8, 1.5, 31.0, BASE, 22.2, stone)
    _gable_roof_y(m, 37.3, 54.0, 1.5, 31.2, 22.2, 30.4, slate, stone)
    _window_band_x(m, -26.0, 1.0, 48.2, 1, [6.5, 11.8, 16.8], 5.0, 1.8, 3.2, void, lod, trim, hood=True)
    _window_band_x(m, 3.0, 30.0, 53.8, 1, [6.5, 11.8, 16.8], 5.0, 1.8, 3.2, void, lod, trim, hood=True)
    _pilasters_x(m, -26.0, 1.0, 48.2, 1, 3.0, 22.0, 5.0, trim, lod,
                 width=.46, depth=.18)
    _pilasters_x(m, 3.0, 30.0, 53.8, 1, 3.0, 22.0, 5.0, trim, lod,
                 width=.46, depth=.18)
    for cz in (3.2, 7.4, 13.0, 18.6):
        _course_x(m, -26.0, 1.0, 48.2, 1, cz, trim, depth=.18, h=.32)
        _course_x(m, 3.0, 30.0, 53.8, 1, cz, trim, depth=.18, h=.32)
    _window_band_x(m, -26.0, 1.0, 34.5, -1, [8.6, 14.0], 4.8, 1.7, 3.0, void, lod, trim)
    _window_band_x(m, 3.0, 30.0, 37.5, -1, [8.6, 14.0], 4.8, 1.7, 3.0, void, lod, trim)

    # Interior Courtyard Cross-Wings (dividing the 6 courtyards — each with its own steep pitched roof!)
    # Central N-S cross-wing (separating West Prunkhof from East courtyards)
    _box(m, -10.5, 2.5, -28.0, 31.0, BASE, 21.2, stone)
    _gable_roof_y(m, -10.7, 2.7, -28.2, 31.2, 21.2, 28.8, mats["slate_alt"], stone)
    _window_band_x(m, -26.0, 29.0, -10.5, -1, [8.0, 13.6], 4.6, 1.6, 2.8, void, lod, trim)
    _window_band_x(m, -26.0, 29.0, 2.5, 1, [8.0, 13.6], 4.6, 1.6, 2.8, void, lod, trim)
    # East-West middle divider cross-wing
    _box(m, -41.0, 38.0, -2.5, 9.5, BASE, 20.6, stone)
    _gable_roof_x(m, -41.2, 38.2, -2.7, 9.7, 20.6, 28.0, mats["slate_alt"], stone)
    _window_band_y(m, -39.0, 36.0, -2.5, -1, [8.0, 13.2], 4.8, 1.6, 2.8, void, lod, trim)
    _window_band_y(m, -39.0, 36.0, 9.5, 1, [8.0, 13.2], 4.8, 1.6, 2.8, void, lod, trim)

    # --- 3. Iconic 85 m Glockenspiel Tower (Rathausturm at x = -22.5, y = -39.5) ---
    _build_rathausturm(m, -22.5, -39.5, mats, lod)

    # --- 4. East Central Marienplatz Grand Neo-Gothic Gable & Twin Needle Turrets (ref_1.jpg!) ---
    # Grand triangular Neo-Gothic stepped gable bay at x = +12.5..+31.5, y = -43.3
    gx0, gx1 = 12.5, 31.5
    gxm = 0.5 * (gx0 + gx1)
    _box(m, gx0, gx1, -44.2, -42.5, BASE, 23.2, trim)
    # Rich Neo-Gothic arcade + 3 tiers of tall traceried windows + upper gable blind tracery (ref_1.jpg)
    _window_band_y(m, gx0 + 1.2, gx1 - 1.2, -44.2, -1, [0.8], 4.2, 2.8, 5.6, void, lod, trim, ornate=True)
    _window_band_y(m, gx0 + 1.2, gx1 - 1.2, -44.2, -1, [8.5, 14.5], 4.2, 2.5, 4.4, void, lod, trim, ornate=True)
    _window_band_y(m, gx0 + 3.5, gx1 - 3.5, -44.2, -1, [20.5], 4.0, 2.2, 4.2, void, lod, trim, ornate=True)
    _window_band_y(m, gx0 + 6.0, gx1 - 6.0, -44.2, -1, [26.2], 3.5, 1.8, 3.8, void, lod, trim, ornate=True)
    # Horizontal Neo-Gothic balustrade & cornice bands across the grand bay
    for bz in (7.4, 13.6, 19.6, 22.8):
        _box(m, gx0 - 0.25, gx1 + 0.25, -44.65, -43.8, bz, bz + 0.65, stone)
    # Steep triangular gable wall rising to z = 38.5 m with crowning central spirelet
    g_pts = [
        (gx0, -44.2, 23.0), (gx1, -44.2, 23.0), (gxm, -44.2, 38.5),
        (gx0, -42.0, 23.0), (gx1, -42.0, 23.0), (gxm, -42.0, 38.5),
    ]
    m.add(g_pts, [(0, 1, 2), (4, 3, 5), (0, 2, 5, 3), (1, 4, 5, 2)], trim)
    _gable_roof_y(m, gx0, gx1, -43.5, -32.0, 23.0, 34.5, slate, trim)
    # Pinnacles stepping up the central gable (ref_1.jpg)
    if lod < 2:
        for dx, pz, ph in ((-6.0, 28.5, 6.2), (-2.5, 33.8, 7.5), (0.0, 38.2, 6.8), (2.5, 33.8, 7.5), (6.0, 28.5, 6.2)):
            _pinnacle(m, gxm + dx, -43.6, pz, 0.55, ph, trim, lod)

    # Twin slender dark-slate/copper needle turrets flanking the grand gable (ref_1.jpg: ~48.5 m!)
    for tx in (gx0 - 0.5, gx1 + 0.5):
        section(m, tx, -43.5, [(0.0, 2.2), (28.5, 2.0)], trim, (8, 6, 4)[lod])
        section(m, tx, -43.5, [(28.5, 2.25), (36.5, 1.25), (48.5, 0.08)], slate, (8, 6, 4)[lod])

    # --- 5. Wurmeck Corner Turret (SW corner x = -52.5, y = -41.5) & NE Corner Turret ---
    section(m, -52.4, -41.5, [(BASE, 3.0), (26.5, 2.7)], trim, (12, 8, 6)[lod])
    section(m, -52.4, -41.5, [(26.4, 3.05), (33.0, 1.55), (42.5, 0.08)], mats["copper"], (12, 8, 6)[lod])
    # Secondary corner turrets on NE and NW corners
    for cx, cy in ((54.2, 43.8), (-54.8, 43.8)):
        section(m, cx, cy, [(BASE, 2.4), (24.5, 2.2)], trim, (8, 6, 4)[lod])
        section(m, cx, cy, [(24.4, 2.5), (35.5, 0.08)], slate, (8, 6, 4)[lod])

    # Decorative roofline gables/dormers along Marienplatz (LOD0)
    if lod == 0:
        for dx in (-44.0, -36.0, -6.0, 3.0, 40.0):
            _pinnacle(m, dx, -43.4, 23.0, 0.85, 6.5, trim, lod)

    # Steep slate dormers on the Marienplatz roof slope, plus chimneys and
    # stepped Flemish parapet shoulders along the main ranges.
    if lod < 2:
        for dx in (-45.0, -34.0, 4.0, 40.0):
            _dormer(m, dx, -40.5, 25.0, 2.3, 1.8, stone, slate, void)
        if lod == 0:
            _dormer(m, 22.0, -40.4, 25.2, 2.1, 1.7, stone, slate, void)
        for cx, cy, cz in ((-40.0, 38.2, 29.6), (-10.0, 38.2, 29.6),
                           (25.0, 38.2, 29.6), (-46.0, -35.4, 30.8),
                           (34.0, -35.4, 30.8)):
            _chimney(m, cx, cy, cz, stone, trim)
        # Stepped Flemish shoulders framing the Marienplatz roofline.
        for px in (-49.0, -13.5, 45.0):
            for k in range(3):
                _box(m, px - 1.15 + k * .30, px + 1.15 - k * .30, -43.55,
                     -43.20, 23.4, 24.3 + k * .75, trim)
            _pinnacle(m, px, -43.4, 25.7, 0.55, 3.4, trim, lod)



export("munich-neues-rathaus", SIZE, build, grade=(0.0, -35.0))
