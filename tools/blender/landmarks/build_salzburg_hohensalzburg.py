"""Festung Hohensalzburg (Hohensalzburg Fortress), Salzburg — mid-1944 state (spec 0010 R10, germany-south-austria-1944).

Prince-Archbishops' hilltop fortress crowning the Festungsberg crag 122 m above
Salzburg (begun 1077, expanded 1495-1519 under Leonhard von Keutschach and
16th-17th c. artillery bastions). Published dimensions: ~250 m long x ~150 m
wide across the full bastion circuit, with the unmistakable pale limewashed
Hoher Stock citadel, Reckturm, Trompeterturm (green copper lantern), square
curtain towers (Hasenturm, Krautturm, Schmiedturm), Zeughaus and lower dark-
stone outer bastions (Kuenburgbastei, Feuerbastei, Buergermeisterturm).

Mid-1944 state:
- Standing completely intact in mid-1944 (Salzburg's first major bombing raid
  was 16 October 1944, and the fortress itself escaped structural bomb damage
  throughout the war). Plain architectural exterior only; no flags.

OSM anchor: way/58379993 in austria-261201.osm.pbf (22,308.9 m2, oriented
envelope 272.278 x 126.808 m, +X bearing 51.9189 deg NE along the Festungsberg
ridge toward the Nonnberg/Feuerbastei approach, -X SW toward the Kuenburgbastei
and Moenchsberg cliff).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_origin 543.97 m
MSL, true summit peak at local (-45, +10) = 550.3 m MSL, ridge drop 66 m down
to 474.2 m on the NE approach spur). Seated via Grade at (-45.0, 10.0) with the
fortress stepped naturally across three real bastion terraces (Upper Hoher Stock
0 m, Mid Ward -16 m, West Bastion -22 m, East Lower Bastion -40 m) and deep
grey limestone retaining walls descending to BASE = -76.0 m so nothing floats
or buries on the steep crag without needing a dark vertical max_skirt curtain.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (272.278, 126.808)
BASE = -76.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _poly_terrace(m, pts_xy, z_top, mat_wall, mat_top=None, *, z_bot=BASE):
    """Battered limestone bastion plateau descending to z_bot with flat top."""
    if mat_top is None or mat_top is mat_wall:
        m.prism([(x, y, z_bot) for x, y in pts_xy], [(x, y, z_top) for x, y in pts_xy], mat_wall)
    else:
        m.prism([(x, y, z_bot) for x, y in pts_xy], [(x, y, z_top - 0.35) for x, y in pts_xy], mat_wall)
        m.prism([(x, y, z_top - 0.35) for x, y in pts_xy], [(x, y, z_top) for x, y in pts_xy], mat_top)


def _gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable, *, hip=0.0):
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


def _gable_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable, *, hip=0.0):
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


def _window_strip_y(m, x0, x1, y_wall, ny, z_list, spacing, mat_void, lod):
    if lod == 2:
        return
    n = max(2, int((x1 - x0) / spacing))
    off = 0.08 * ny
    for z0 in z_list:
        for k in range(n):
            cx = x0 + (x1 - x0) * ((k + 0.5) / n)
            m.add([
                (cx - 0.85, y_wall + off, z0), (cx + 0.85, y_wall + off, z0),
                (cx + 0.85, y_wall + off, z0 + 2.1), (cx - 0.85, y_wall + off, z0 + 2.1),
            ], [(0, 1, 2, 3) if ny < 0 else (1, 0, 3, 2)], mat_void)


def _window_strip_x(m, y0, y1, x_wall, nx, z_list, spacing, mat_void, lod):
    if lod == 2:
        return
    n = max(2, int((y1 - y0) / spacing))
    off = 0.08 * nx
    for z0 in z_list:
        for k in range(n):
            cy = y0 + (y1 - y0) * ((k + 0.5) / n)
            m.add([
                (x_wall + off, cy - 0.85, z0), (x_wall + off, cy + 0.85, z0),
                (x_wall + off, cy + 0.85, z0 + 2.1), (x_wall + off, cy - 0.85, z0 + 2.1),
            ], [(0, 1, 2, 3) if nx > 0 else (1, 0, 3, 2)], mat_void)


def _curtain_ring(m, pts_xy, z_top, thickness, mat_wall):
    for (x0, y0), (x1, y1) in zip(pts_xy, pts_xy[1:]):
        dx, dy = x1 - x0, y1 - y0
        seg = math.hypot(dx, dy)
        if seg < 0.5:
            continue
        ux, uy = dx / seg, dy / seg
        nx, ny = -uy * thickness * 0.5, ux * thickness * 0.5
        lo = [(x0 - nx, y0 - ny, z_top - 8.0), (x1 - nx, y1 - ny, z_top - 8.0),
              (x1 + nx, y1 + ny, z_top - 8.0), (x0 + nx, y0 + ny, z_top - 8.0)]
        hi = [(x0 - nx, y0 - ny, z_top), (x1 - nx, y1 - ny, z_top),
              (x1 + nx, y1 + ny, z_top), (x0 + nx, y0 + ny, z_top)]
        m.prism(lo, hi, mat_wall)


# --- Outer-curtain relief (round 13) --------------------------------------
# The lower SW limestone curtain was one smooth battered prism.  These
# helpers break it up with real architectural members while keeping the
# mapped terrace footprint, the grade point and the ridge height.


def _poly_sign(pts_xy):
    area = sum(pts_xy[i][0] * pts_xy[(i + 1) % len(pts_xy)][1] -
               pts_xy[(i + 1) % len(pts_xy)][0] * pts_xy[i][1]
               for i in range(len(pts_xy)))
    return 1.0 if area > 0 else -1.0


def _edges(pts_xy):
    sgn = _poly_sign(pts_xy)
    n = len(pts_xy)
    for i in range(n):
        (x0, y0), (x1, y1) = pts_xy[i], pts_xy[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if ln < 0.5:
            continue
        ux, uy = dx / ln, dy / ln
        ox, oy = sgn * uy, -sgn * ux
        yield x0, y0, x1, y1, ux, uy, ox, oy, ln


def _foot(m, cx, cy, ux, uy, ox, oy, half_along, d_in, d_out, z0, z1, mat):
    a = (cx - ux * half_along, cy - uy * half_along)
    b = (cx + ux * half_along, cy + uy * half_along)
    lo = [(a[0] + ox * d_in, a[1] + oy * d_in, z0),
          (b[0] + ox * d_in, b[1] + oy * d_in, z0),
          (b[0] + ox * d_out, b[1] + oy * d_out, z0),
          (a[0] + ox * d_out, a[1] + oy * d_out, z0)]
    hi = [(x, y, z1) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def _band(m, pts_xy, z0, z1, depth, mat):
    for x0, y0, x1, y1, ux, uy, ox, oy, ln in _edges(pts_xy):
        ring = [(x0, y0, z0), (x1, y1, z0),
                (x1 + ox * depth, y1 + oy * depth, z0),
                (x0 + ox * depth, y0 + oy * depth, z0)]
        ring2 = [(x, y, z1) for x, y, _ in ring]
        m.prism(ring, ring2, mat)


def _panel(m, cx, cy, ux, uy, ox, oy, z, w, h, mat, *, off=0.03):
    a = (cx - ux * w * .5 + ox * off, cy - uy * w * .5 + oy * off)
    b = (cx + ux * w * .5 + ox * off, cy + uy * w * .5 + oy * off)
    m.add([(b[0], b[1], z), (a[0], a[1], z),
           (a[0], a[1], z + h), (b[0], b[1], z + h)],
          [(0, 1, 2, 3)], mat)


def _cone(m, cx, cy, z, r, h, mat, sides=8):
    ring = [(cx + r * math.cos(math.tau * i / sides),
             cy + r * math.sin(math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, z) for x, y in ring] + [(cx, cy, z + h)],
          [(i, (i + 1) % sides, sides) for i in range(sides)]
          + [tuple(reversed(range(sides)))], mat)


def _rock_apron(m, pts_xy, lod, mats):
    """Continuous battered bedrock slope at the west foot of the curtain."""
    if lod == 2:
        return
    bands = ((-32.0, 5.4, -12.0, 1.6, mats["rock_dark"]),
             (-12.0, 1.6, -4.6, 0.25, mats["rock"]))
    for x0, y0, x1, y1, ux, uy, ox, oy, ln in _edges(pts_xy):
        if ox > -0.35:
            continue
        my = 0.5 * (y0 + y1)
        if my < -12.0 or my > 31.0:
            continue
        for zl, dl, zh, dh, mat in bands:
            lo = [(x0, y0, zl), (x1, y1, zl),
                  (x1 + ox * dl, y1 + oy * dl, zl),
                  (x0 + ox * dl, y0 + oy * dl, zl)]
            hi = [(x0, y0, zh), (x1, y1, zh),
                  (x1 + ox * dh, y1 + oy * dh, zh),
                  (x0 + ox * dh, y0 + oy * dh, zh)]
            m.prism(lo, hi, mat)
        # two thin stratum ledges, flush with the slope, not shelves
        for zz, dep in ((-16.0, 2.3),):
            lo = [(x0, y0, zz), (x1, y1, zz),
                  (x1 + ox * dep, y1 + oy * dep, zz),
                  (x0 + ox * dep, y0 + oy * dep, zz)]
            hi = [(x, y, zz + 0.18) for x, y, _ in lo]
            m.prism(lo, hi, mats["rock"])


def _curtain_detail(m, pts_xy, z_top, *, lod, stone, stone_dark, rock,
                    rock_dark, void, dress, slate, bartizans=(),
                    bedrock=False, counterforts=True):
    """Counterforts, cordons, embrasures, crenellated walk and bartizans."""
    # Stepped limestone bedrock courses at the foot of the wall.  These are
    # measured DOWN from this bastion's own terrace top, never in absolute Z:
    # the west, mid-east and far-east bastions sit at -4.5 / -16 / -40 m, so
    # the old absolute -15..-3.5 m courses floated 25-36 m in mid-air above the
    # two lower bastions.  Every course now stays below z_top - 2.0 m on the
    # actual skirt and the deepest one never reaches the bedrock base (BASE).
    if bedrock and lod < 2:
        for dz, dep, mat in ((-4.0, 0.65, rock), (-7.6, 0.95, rock_dark),
                             (-11.2, 1.25, rock), (-14.8, 1.55, rock_dark)):
            zz = z_top + dz
            _band(m, pts_xy, zz, zz + 1.6, dep, mat)
    # battered counterforts at regular centres
    if counterforts and lod < 2:
        spacing = 8.0 if lod == 0 else 13.0
        for x0, y0, x1, y1, ux, uy, ox, oy, ln in _edges(pts_xy):
            n = max(1, int(ln / spacing))
            for k in range(n):
                t = (k + 0.5) / n
                cx, cy = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                _foot(m, cx, cy, ux, uy, ox, oy, 0.85, -0.02, 1.62,
                      z_top - 14.0, z_top - 10.0, stone_dark)
                _foot(m, cx, cy, ux, uy, ox, oy, 0.82, -0.02, 1.38,
                      z_top - 10.0, z_top - 0.4, stone_dark)
    # cordon roll-mouldings
    if lod < 2:
        for k, dz in enumerate((2.2, 6.8, 11.4)):
            if lod == 1 and k != 0:
                continue
            _band(m, pts_xy, z_top - dz - 0.22, z_top - dz + 0.22, 1.12, dress)
    # crenellated parapet walk along the outer edge
    if lod < 2:
        _band(m, pts_xy, z_top, z_top + 0.42, 0.92, stone)
        step = 2.4 if lod == 0 else 3.6
        for x0, y0, x1, y1, ux, uy, ox, oy, ln in _edges(pts_xy):
            n = max(1, int(ln / step))
            for k in range(n):
                t = (k + 0.5) / n
                cx, cy = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                _foot(m, cx, cy, ux, uy, ox, oy, 0.55, 0.02, 0.92,
                      z_top + 0.42, z_top + 1.15, stone)
    # recessed cannon / musket embrasures on two levels
    if lod < 2:
        for x0, y0, x1, y1, ux, uy, ox, oy, ln in _edges(pts_xy):
            n = max(1, int(ln / 6.0))
            for k in range(n):
                t = (k + 0.5) / n
                cx, cy = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                for zz in (z_top - 7.5, z_top - 3.4):
                    _panel(m, cx, cy, ux, uy, ox, oy, zz, 0.75, 0.95, void, off=0.95)
                    _foot(m, cx, cy, ux, uy, ox, oy, 0.48, 0.0, 1.0,
                          zz - 0.12, zz, dress)
                    _foot(m, cx, cy, ux, uy, ox, oy, 0.48, 0.0, 1.0,
                          zz + 0.95, zz + 1.07, dress)
    # cantilevered watch-turrets (bartizans) on selected outer corners
    if lod == 0:
        for (bx, by) in bartizans:
            n = 10
            section(m, bx, by, [(z_top - 4.6, 0.45), (z_top - 3.1, 1.00),
                                (z_top + 1.9, 0.95), (z_top + 2.4, 0.88)],
                    stone, n)
            section(m, bx, by, [(z_top - 3.2, 1.08), (z_top - 2.9, 1.08)],
                    dress, n)
            _cone(m, bx, by, z_top + 2.4, 0.90, 1.9, slate, n)
            for a in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5):
                px = bx + 1.06 * math.cos(a)
                py = by + 1.06 * math.sin(a)
                _panel(m, px, py, -math.sin(a), math.cos(a),
                       math.cos(a), math.sin(a), z_top + 0.2, 0.42, 0.8, void)


def build(m, lod):
    # Calibrated Hohensalzburg palette (ref_3.jpg):
    # Iconic weathered off-white limewash on Hoher Stock & upper towers (never glaring pure white!),
    # contrasting against darker grey-brown weathered Alpine stone on lower bastions & Zeughaus,
    # and dark grey-charcoal Alpine shingle/slate roofs!
    mats = {
        "whitewash": material("HohensalzburgLimewash", (0.39, 0.37, 0.34), 0.91),
        "white_shadow": material("HohensalzburgPlasterDark", (0.31, 0.30, 0.27), 0.93),
        "bastion": material("HohensalzburgGreyStone", (0.21, 0.20, 0.18), 0.94),
        "bastion_dark": material("HohensalzburgCliffWall", (0.16, 0.15, 0.14), 0.96),
        "dress": material("HohensalzburgDressedStone", (0.30, 0.285, 0.25), 0.90),
        "rock": material("HohensalzburgBedrockCourse", (0.235, 0.215, 0.175), 0.97),
        "rock_dark": material("HohensalzburgShadowedBedrock", (0.17, 0.155, 0.125), 0.98),
        "slate": material("HohensalzburgShingleRoof", (0.075, 0.075, 0.085), 0.86),
        "tile": material("HohensalzburgAccentTile", (0.30, 0.08, 0.025), 0.86),
        "copper": material("HohensalzburgCopperCupola", (0.12, 0.29, 0.22), 0.50, metallic=0.38),
        "court": material("HohensalzburgCobble", (0.23, 0.22, 0.19), 0.95),
        "void": material("HohensalzburgWindow", (0.04, 0.04, 0.05), 0.85),
    }
    white = mats["whitewash"]
    w_dark = mats["white_shadow"]
    stone = mats["bastion"]
    s_dark = mats["bastion_dark"]
    slate = mats["slate"]
    void = mats["void"]

    # --- 1. Stepped Festungsberg Bastion Terraces tracing way/58379993 ---
    # A. West Outer Bastion (Kuenburgbastei / Katze, x = -126..-64, terrace z = -4.5 m to clear Festungsberg summit ridge!)
    west_bastion = [
        (-127.0, 58.0), (-125.0, 28.0), (-121.0, -9.0), (-123.5, -18.5),
        (-109.0, -26.5), (-88.0, -37.0), (-90.5, -49.0), (-78.0, -59.5),
        (-62.0, -50.0), (-62.0, 56.0), (-92.0, 55.5),
    ]
    _poly_terrace(m, west_bastion, -4.5, s_dark, mats["court"])
    _curtain_ring(m, west_bastion + [west_bastion[0]], 1.0, 1.8, stone)
    _curtain_detail(m, west_bastion, -4.5, lod=lod, stone=stone,
                    stone_dark=s_dark, rock=mats["rock"],
                    rock_dark=mats["rock_dark"], void=void,
                    dress=mats["dress"], slate=slate,
                    bartizans=((-125.0, 28.0), (-123.5, -18.5),
                               (-90.5, -49.0)), bedrock=True)
    _rock_apron(m, west_bastion, lod, mats)

    # B. Central Summit Plateau (Hoher Stock & Inner Ward, x = -68..+24, terrace z = -4.0 m)
    summit_plateau = [
        (-68.0, 54.0), (-68.0, -50.0), (-46.5, -52.5), (-18.5, -62.5),
        (16.0, -43.5), (25.5, -40.0), (26.0, 32.0), (16.5, 44.0),
        (4.5, 24.0), (-16.5, 32.0), (-26.5, 32.5), (-53.5, 43.5),
    ]
    _poly_terrace(m, summit_plateau, -4.0, stone, mats["court"])
    _curtain_ring(m, summit_plateau + [summit_plateau[0]], 1.5, 2.6, stone)

    # C. Mid-East Bastion & Outer Courtyard (Schlangenrondell / Hasengraben, x = +22..+78, z = -16.0 m)
    mid_east = [
        (20.0, -43.0), (64.0, -37.5), (78.0, -33.0), (80.0, 38.0),
        (26.0, 44.0), (18.0, 34.0),
    ]
    _poly_terrace(m, mid_east, -16.0, s_dark, mats["court"])
    _curtain_ring(m, mid_east + [mid_east[0]], -11.5, 1.8, stone)
    _curtain_detail(m, mid_east, -16.0, lod=lod, stone=stone,
                    stone_dark=s_dark, rock=mats["rock"],
                    rock_dark=mats["rock_dark"], void=void,
                    dress=mats["dress"], slate=slate, bedrock=True)

    # D. Far-East Lower Approach Bastion (Feuerbastei / Nonnberg Spur, x = +75..+135, z = -40.0 m)
    far_east = [
        (74.0, -33.5), (93.0, -39.5), (120.5, -44.8), (123.5, -19.5),
        (135.5, 2.5), (127.5, 35.0), (135.0, 39.5), (121.0, 62.5),
        (98.0, 41.0), (74.0, 40.0),
    ]
    _poly_terrace(m, far_east, -40.0, s_dark, mats["court"])
    _curtain_ring(m, far_east + [far_east[0]], -35.5, 1.8, stone)
    _curtain_detail(m, far_east, -40.0, lod=lod, stone=stone,
                    stone_dark=s_dark, rock=mats["rock"],
                    rock_dark=mats["rock_dark"], void=void,
                    dress=mats["dress"], slate=slate, bedrock=True)

    # --- 2. Iconic Pale Limewashed Upper Citadel: Hoher Stock (z = -4 .. +35 m — ref_3.jpg!) ---
    # Raised inner fortress rock/masonry podium (x = -58..+8, y = -28..+24, top z = +2.0 m)
    _box(m, -58.0, 8.0, -28.0, 24.0, -14.0, 2.0, stone)
    # High pale limewashed inner fortress curtain walls enclosing Hoher Stock (z = +2..+18 m)
    _box(m, -56.0, -10.0, -24.0, 20.0, 2.0, 17.5, white)
    # Recessed inner courtyard inside Hoher Stock framed by 4 distinct pitched-roof palace wings!
    # Main North/East Prince-Archbishops' Hall Wing (x = -52..-12, y = +6..+20, walls to 26 m, slate roof to 32 m)
    _box(m, -52.0, -12.0, 6.0, 20.5, 17.0, 26.5, white)
    _gable_x(m, -52.5, -11.5, 5.6, 20.9, 26.5, 32.5, slate, white, hip=3.0)
    _window_strip_y(m, -50.0, -14.0, 20.5, 1, [12.0, 17.5, 22.0], 5.0, void, lod)
    # South Palace Wing (x = -50..-14, y = -24..-10, walls to 24.5 m, roof to 30.2 m)
    _box(m, -50.0, -14.0, -24.0, -10.0, 17.0, 24.8, white)
    _gable_x(m, -50.5, -13.5, -24.4, -9.6, 24.8, 30.4, slate, white, hip=3.0)
    _window_strip_y(m, -48.0, -16.0, -24.0, -1, [11.5, 16.5, 20.8], 5.0, void, lod)
    # West Cross Wing (x = -56..-40, y = -18..+14)
    _box(m, -56.0, -40.0, -18.0, 14.0, 17.0, 24.5, white)
    _gable_y(m, -56.4, -39.6, -18.4, 14.4, 24.5, 30.0, slate, white)
    _window_strip_x(m, -16.0, 12.0, -56.0, -1, [11.5, 16.5, 20.8], 5.2, void, lod)
    # East St. George's Chapel & Hall Wing (x = -22..+6, y = -16..+14)
    _box(m, -22.0, 6.0, -16.0, 14.0, 2.0, 22.5, white)
    _gable_x(m, -22.4, 6.4, -16.4, 14.4, 22.5, 28.5, slate, white, hip=3.5)
    _window_strip_x(m, -14.0, 12.0, 6.0, 1, [10.0, 15.5], 5.0, void, lod)

    # --- 3. Signature Hohensalzburg Skyline Towers (ref_3.jpg!) ---
    # A. Trompeterturm / Round North-West Corner Tower with green copper Baroque onion cupola (left skyline in ref_3.jpg!)
    n_c = (18, 12, 8)[lod]
    section(m, -56.5, 20.5, [(-10.0, 5.4), (27.5, 5.2)], white, n_c)
    section(m, -56.5, 20.5, [(27.3, 5.65), (28.8, 5.65)], w_dark, n_c)
    section(m, -56.5, 20.5, [(28.6, 5.2), (30.5, 2.8), (32.2, 1.8), (34.2, 2.2), (36.8, 0.25)], mats["copper"], n_c)

    # B. Reckturm (Tall massive square watchtower flanking Hoher Stock on NW, z = +34.5 m — ref_3.jpg!)
    _box(m, -55.0, -43.5, 1.5, 13.5, 2.0, 33.8, white)
    _box(m, -55.4, -43.1, 1.1, 13.9, 32.8, 34.5, w_dark)
    _window_strip_x(m, 3.0, 12.0, -55.0, -1, [20.0, 26.5], 4.2, void, lod)

    # C. Krautturm / Hasenturm / Schmiedturm — prominent square whitewashed wall towers (ref_3.jpg!)
    for tx, ty, tw, tz in (
        (-48.0, -25.5, 10.5, 29.5),   # South-west square bastion tower
        (-22.0, -26.5, 9.8, 28.0),    # South-central wall tower (Krautturm)
        (4.5, -21.5, 10.2, 27.5),     # South-east corner tower (Hasenturm)
        (-10.0, 21.0, 9.4, 27.0),     # North curtain tower
    ):
        _box(m, tx - tw * 0.5, tx + tw * 0.5, ty - tw * 0.5, ty + tw * 0.5, -6.0, tz, white)
        _box(m, tx - tw * 0.5 - 0.35, tx + tw * 0.5 + 0.35,
             ty - tw * 0.5 - 0.35, ty + tw * 0.5 + 0.35, tz - 0.9, tz + 0.3, w_dark)

    # --- 4. Foreground Dark-Stone Zeughaus (Arsenal) & Outer Ward Wings (ref_3.jpg foreground!) ---
    # Zeughaus / Armory along west-south inner bastion (x = -76..-32, y = -42..-28, dark grey stone + slate roof)
    _box(m, -74.0, -32.0, -44.0, -31.0, -16.0, 6.2, stone)
    _gable_x(m, -74.4, -31.6, -44.4, -30.6, 6.2, 11.2, slate, stone, hip=2.0)
    _window_strip_y(m, -71.0, -35.0, -44.0, -1, [-1.0, 2.8], 4.8, void, lod)

    # Mid-East Ward Barracks / Salzstadel & Gatehouse Range (x = +24..+68, y = -26..+20, on -16 m terrace)
    _box(m, 26.0, 66.0, -24.0, -10.0, -22.0, -4.5, white)
    _gable_x(m, 25.6, 66.4, -24.4, -9.6, -4.5, 1.5, mats["tile"], white, hip=2.5)
    _box(m, 28.0, 64.0, 12.0, 26.0, -22.0, -5.5, stone)
    _gable_x(m, 27.6, 64.4, 11.6, 26.4, -5.5, 0.2, slate, stone, hip=2.0)
    # Massive semicircular Buergermeisterturm / Schlangenrondell artillery bastion (x = +72, y = +2)
    section(m, 72.0, 2.0, [(-46.0, 12.5), (-4.0, 12.0)], stone, n_c)
    section(m, 72.0, 2.0, [(-4.2, 12.4), (3.5, 0.5)], slate, n_c)

    # West Bastion Guardhouse & Battery Range (x = -112..-78, y = -8..+32, on -4.5 m terrace)
    _box(m, -112.0, -82.0, -6.0, 14.0, -14.0, 5.5, stone)
    _gable_x(m, -112.4, -81.6, -6.4, 14.4, 5.5, 11.0, slate, stone, hip=2.0)

    # Far-East Lower Gatehouse & Approach Bastion Casemates (x = +88..+122, on -40 m terrace)
    _box(m, 88.0, 118.0, -18.0, 4.0, -52.0, -31.5, stone)
    _gable_x(m, 87.6, 118.4, -18.4, 4.4, -31.5, -26.2, slate, stone, hip=2.0)
    # Small whitewashed Nonnberg watch-turret on the lower approach bastion (ref_3.jpg far right!)
    _box(m, 118.0, 127.0, 22.0, 31.0, -52.0, -28.0, white)
    _gable_x(m, 117.6, 127.4, 21.6, 31.4, -28.0, -23.5, slate, white, hip=4.0)


export("salzburg-hohensalzburg", SIZE, build, grade=(-45.0, 10.0))
