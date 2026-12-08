"""Monreale Cathedral (Duomo di Santa Maria Nuova), Sicily — mid-1944 state (spec 0010).

1174-1182 Arab-Norman-Byzantine royal abbey cathedral founded by King William II of
Sicily perched on Monte Caputo (~310 m MSL) above Palermo and the Conca d'Oro:
- Unmistakable asymmetrical twin-tower west facade:
  * North (+Y) stocky Norman tower crowned by a four-arch crenellated open
    bell-cot (campanile a vela) with hanging bronze bells.
  * South (-Y) taller two-stage open-arched Norman bell tower with corner
    pinnacles and flat top (original stone spire destroyed by lightning in 1807).
  * Central 1770 pale-stone triple-arched classical West Portico with balustrade,
    below the warm honey-ochre Norman blind-arcaded triangular gable.
- Long Renaissance arcaded North Portico (1547-69, Gagini) along the north flank.
- High terracotta-roofed basilica nave (~25 m) and taller broad eastern Norman
  sanctuary/transept block (~30.5 m; no crossing dome).
- Iconic Arab-Norman triple semicircular east apses decorated with three tiers of
  dark volcanic lava-stone and honey-limestone interlacing pointed blind arches
  and circular medallions.
- Mid-1944 state: stood intact through 1943 Operation Husky.

Wave 28A model-only polish: true interlaced pointed blind arcading and
polychrome lava/limestone inlay across the apses and the west/nave gables, a
deeper three-arch West Portico with columns, bases, archivolts and balustrade,
an open four-arch crenellated north bell-cot on a battered plinth, a battered
and quoined 1807-stump south tower with lancets and corner pinnacles, stepped
clerestory windows and buttresses, and terracotta ridge/tile courses. Envelope,
pivot, heading, apex and grade unchanged; the foundation skirt is -10 m.

OSM anchor: way/82665029 ('Duomo di Monreale') in isole-261204.osm.pbf (4,058.7 m2,
oriented envelope 98.384 x 46.664 m, long edge bearing 61.5641 deg: -X WSW main facade
facing Piazza Guglielmo II, +X ENE triple east apses, +Y NNW Piazza Vittorio Emanuele
with North Portico, -Y SSE Benedictine Cloister).
Height source: europe-30m-tiles-1944 (303.63..309.71 m MSL, 6.08 m hilltop slope;
Grade marker at H_max (9.52, 21.43) with -10 m footings — no black max_skirt).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_monreale_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import pediment, section

SIZE = (98.384, 46.664)
BASE = -10.0  # covers the 6.08 m Monte Caputo slope (303.63..309.71 m MSL) with margin


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _local_box(m, ox, oy, ux, uy, vx, vy, a0, a1, b0, b1, z0, z1, mat):
    corners = ((a0, b0), (a1, b0), (a1, b1), (a0, b1))
    low = [(ox + ux * a + vx * b, oy + uy * a + vy * b, z0) for a, b in corners]
    high = [(ox + ux * a + vx * b, oy + uy * a + vy * b, z1) for a, b in corners]
    m.prism(low, high, mat)


def _gable_roof_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable):
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 2, 1), (3, 4, 5), (1, 4, 3, 0)], mat_gable)
    m.add_faces(start, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)


def _gable_roof_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable):
    xm = 0.5 * (x0 + x1)
    verts = [
        (x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
        (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 1, 2), (3, 5, 4), (1, 0, 3, 4)], mat_gable)
    m.add_faces(start, [(0, 2, 5, 3), (2, 1, 4, 5)], mat_roof)


def _ridge_cap_x(m, x0, x1, y, z, mat):
    _box(m, x0, x1, y - 0.30, y + 0.30, z, z + 0.22, mat)
    # tile course ends
    n = max(2, int((x1 - x0) / 2.6))
    for i in range(n):
        xx = x0 + (x1 - x0) * (i + 0.5) / n
        _box(m, xx - 0.40, xx + 0.40, y - 0.36, y + 0.36, z + 0.2, z + 0.34, mat)


def _lancet(m, ox, oy, nx, ny, z0, w, h, mat_dark, mat_frame, mat_recess, lod, *,
            pointed=True, reveal=0.22):
    """Recessed pointed/round window with a moulded stone surround."""
    tx, ty = -ny, nx
    # dark glazing plane just proud of the wall
    _local_box(m, ox, oy, tx, ty, nx, ny, -w / 2, w / 2, 0.02, 0.05, z0, z0 + h, mat_dark)
    # sill and jambs
    _local_box(m, ox, oy, tx, ty, nx, ny, -w / 2 - 0.20, w / 2 + 0.20, -0.02, reveal,
               z0 - 0.20, z0, mat_frame)
    _local_box(m, ox, oy, tx, ty, nx, ny, -w / 2 - 0.20, -w / 2, -0.02, reveal, z0, z0 + h, mat_frame)
    _local_box(m, ox, oy, tx, ty, nx, ny, w / 2, w / 2 + 0.20, -0.02, reveal, z0, z0 + h, mat_frame)
    if pointed:
        seg = (6, 4, 3)[lod]
        for i in range(seg):
            a0 = -w / 2 + w * i / seg
            a1 = -w / 2 + w * (i + 1) / seg
            mid = 0.5 * (a0 + a1)
            t = abs(mid) / (0.5 * w)
            ztop = z0 + h + 0.62 * (1.0 - t)
            _local_box(m, ox, oy, tx, ty, nx, ny, a0, a1, -0.02, reveal, z0 + h - 0.04,
                       ztop + 0.12, mat_frame)
    else:
        seg = (6, 4, 3)[lod]
        for i in range(seg):
            a0 = -w / 2 + w * i / seg
            a1 = -w / 2 + w * (i + 1) / seg
            mid = 0.5 * (a0 + a1)
            t = abs(mid) / (0.5 * w)
            ztop = z0 + h + 0.30 * math.sqrt(max(0.0, 1 - t * t))
            _local_box(m, ox, oy, tx, ty, nx, ny, a0, a1, -0.02, reveal, z0 + h - 0.04,
                       ztop + 0.10, mat_frame)
    if lod == 0:
        # inner reveal cheeks and a mullion light
        for sgn in (-1, 1):
            a = sgn * (w / 2 - 0.10)
            _local_box(m, ox, oy, tx, ty, nx, ny, a - 0.07, a + 0.07, 0.03, 0.07,
                       z0 + 0.06, z0 + h - 0.06, mat_recess)


def _blind_arcade_x(m, x_face, sign, y0, y1, z0, z1, bays, mat_a, mat_b, mat_dark, lod,
                    *, rise=0.55, panel=True):
    """Interlaced pointed blind arcading on a flat wall facing +X (sign=1) or -X (-1)."""
    span = (y1 - y0) / bays
    nx = float(sign)
    for k in range(bays + 1):
        yy = y0 + span * k
        _box(m, x_face + sign * 0.06 - 0.11, x_face + sign * 0.06 + 0.11,
             yy - 0.13, yy + 0.13, z0, z1, mat_a if k % 2 else mat_b)
        _box(m, x_face + sign * 0.12 - 0.16, x_face + sign * 0.12 + 0.16,
             yy - 0.20, yy + 0.20, z0 - 0.18, z0, mat_a if k % 2 else mat_b)
    for k in range(bays):
        yy = y0 + span * (k + 0.5)
        if panel and lod < 2:
            _box(m, x_face + sign * 0.03 - 0.02, x_face + sign * 0.03 + 0.02,
                 yy - span / 2 + 0.24, yy + span / 2 - 0.24, z0 + 0.22, z1 - 0.10, mat_dark)
        # pointed arch head: two sloping bars
        ya, yb = y0 + span * k + 0.22, y0 + span * (k + 1) - 0.22
        m.beam((x_face + sign * 0.10, ya, z1), (x_face + sign * 0.10, yy, z1 + rise),
               0.18, mat_a if k % 2 else mat_b, sides=4, depth=0.26)
        m.beam((x_face + sign * 0.10, yy, z1 + rise), (x_face + sign * 0.10, yb, z1),
               0.18, mat_b if k % 2 else mat_a, sides=4, depth=0.26)


def _apse_arcade(m, cx, cy, r, z0, z1, a_lo, a_hi, bays, mat_a, mat_b, mat_dark, lod,
                 *, rise=0.55):
    """Interlaced pointed blind arcading wrapped round a semicircular apse."""
    da = (a_hi - a_lo) / bays
    for k in range(bays + 1):
        a = a_lo + da * k
        px, py = cx + (r + 0.05) * math.cos(a), cy + (r + 0.05) * math.sin(a)
        m.beam((px, py, z0), (px, py, z1), 0.14, mat_a if k % 2 else mat_b,
               sides=4, depth=0.24)
    for k in range(bays):
        a0 = a_lo + da * k + 0.025
        a1 = a_lo + da * (k + 1) - 0.025
        am = 0.5 * (a0 + a1)
        if lod < 2:
            # dark blind niche, split into three radial strips following the curve
            for j in range(3):
                aa = a0 + (a1 - a0) * (j + 0.5) / 3
                t = abs((aa - am) / max(1e-6, 0.5 * (a1 - a0)))
                ztop = z1 + rise * (1.0 - t) - 0.05
                px, py = cx + r * math.cos(aa), cy + r * math.sin(aa)
                ux, uy = -math.sin(aa), math.cos(aa)
                vx, vy = math.cos(aa), math.sin(aa)
                _local_box(m, px, py, ux, uy, vx, vy,
                           -(a1 - a0) * r / 6, (a1 - a0) * r / 6, 0.015, 0.035,
                           z0 + 0.18, ztop, mat_dark)
        # pointed arch head
        ya, yb = a0, a1
        pa = (cx + (r + 0.10) * math.cos(ya), cy + (r + 0.10) * math.sin(ya), z1)
        pm = (cx + (r + 0.10) * math.cos(am), cy + (r + 0.10) * math.sin(am), z1 + rise)
        pb = (cx + (r + 0.10) * math.cos(yb), cy + (r + 0.10) * math.sin(yb), z1)
        m.beam(pa, pm, 0.16, mat_a if k % 2 else mat_b, sides=4, depth=0.24)
        m.beam(pm, pb, 0.16, mat_b if k % 2 else mat_a, sides=4, depth=0.24)


def _column(m, cx, cy, z0, h, r, shaft, trim, lod):
    _local_box(m, cx, cy, 1, 0, 0, 1, -r * 1.35, r * 1.35, -r * 1.35, r * 1.35,
               z0, z0 + 0.45, trim)
    n = (12, 8, 5)[lod]
    section(m, cx, cy, [(z0 + 0.45, r * 1.08), (z0 + 0.85, r),
                        (z0 + h - 0.75, r * 0.92), (z0 + h - 0.45, r * 1.06),
                        (z0 + h - 0.10, r * 1.30)], shaft, n)
    _local_box(m, cx, cy, 1, 0, 0, 1, -r * 1.42, r * 1.42, -r * 1.42, r * 1.42,
               z0 + h - 0.10, z0 + h + 0.30, trim)


def _build_west_facade(m, lod, stone, stone_dark, trim, pale_marble, lava, bronze, void):
    xf = -49.10
    xb = -35.80

    # 1. North (+Y, left) Stocky Norman Tower with battered plinth and open bell-cot
    _box(m, xf - 0.05, xb + 0.05, 8.7, 22.5, BASE, 2.2, stone_dark)
    _box(m, xf, xb, 8.8, 22.4, 2.2, 24.5, stone)
    _box(m, xf - 0.35, xb + 0.35, 8.5, 22.7, 13.8, 14.5, trim)
    if lod < 2:
        # corner quoins on the shaft
        for yy in (8.9, 22.3):
            for i in range(10):
                zq = 2.4 + i * 2.15
                _box(m, xf - 0.06, xf + 0.32, yy - 0.30, yy + 0.30,
                     zq, zq + 1.05, trim if i % 2 else stone_dark)
        # deep blind arcade band under the bell-cot
        _blind_arcade_x(m, xf, -1, 9.2, 22.0, 15.4, 21.6, 5, trim, lava, void, lod, rise=0.65)
        # lancet on the west face
        _lancet(m, xf - 0.02, 15.5, -1.0, 0.0, 7.0, 0.9, 4.2, void, trim, lava, lod)
    # 4-arch open crenellated bell-cot (campanile a vela) crowning the north tower
    _box(m, xf, xf + 2.8, 9.2, 22.0, 24.5, 29.2, stone)
    _box(m, xf - 0.20, xf + 3.10, 9.0, 22.4, 28.9, 29.5, trim)
    if lod < 2:
        # five piers framing four open arches on the west face
        piers = [9.6 + i * 2.95 for i in range(5)]
        for i, py in enumerate(piers):
            _box(m, xf - 0.20, xf + 0.55, py - 0.30, py + 0.30, 25.0, 29.1, stone)
            _box(m, xf - 0.26, xf + 0.60, py - 0.40, py + 0.40, 28.65, 29.05, trim)
        for i in range(4):
            y0, y1 = piers[i] + 0.30, piers[i + 1] - 0.30
            ym = 0.5 * (y0 + y1)
            _box(m, xf - 0.14, xf + 0.20, y0, y1, 24.9, 28.7, void)
            # arched head voussoirs
            for k in range(4):
                a0 = math.pi - math.pi * k / 4
                a1 = math.pi - math.pi * (k + 1) / 4
                _local_box(m, xf + 0.05, ym, 0, 1, 1, 0,
                           (y1 - y0) / 2 * math.cos(a0), (y1 - y0) / 2 * math.cos(a1),
                           -0.16, 0.18,
                           26.6 + 0.55 * math.sin(a0), 26.6 + 0.62 * math.sin(a0), trim)
            if lod == 0:
                section(m, xf + 0.42, ym, [(25.4, 0.42), (26.5, 0.26)], bronze, 6)
    # crenellated parapet + taller corner turret
    _box(m, xf - 0.10, xf + 3.0, 20.0, 22.2, 29.0, 32.8, trim)
    if lod < 2:
        for i in range(8):
            my = 9.6 + i * 1.65
            _box(m, xf + 0.0, xf + 0.85, my - 0.38, my + 0.38, 29.2, 30.55, trim)
            _box(m, xf + 1.05, xf + 2.60, my - 0.34, my + 0.34, 29.2, 30.35, trim)
    # single narrow tall lancet on the lower shaft
    if lod < 2:
        _lancet(m, xf - 0.02, 15.5, -1.0, 0.0, 15.6, 0.85, 4.6, void, trim, lava, lod)

    # 2. South (-Y, right) Taller Truncated Norman Bell Tower with battered stages
    _box(m, xf - 0.05, xb + 0.05, -21.9, -8.7, BASE, 2.4, stone_dark)
    _box(m, xf, xb, -21.8, -8.8, 2.4, 23.5, stone)
    _box(m, xf - 0.30, xb + 0.30, -22.1, -8.5, 23.1, 23.9, trim)
    if lod < 2:
        # battered plinth course + quoins
        _box(m, xf - 0.20, xb + 0.20, -22.0, -8.6, 2.4, 4.4, stone_dark)
        for xx in (xf + 0.2, xb - 0.2):
            for i in range(9):
                zq = 4.8 + i * 2.05
                _box(m, xx - 0.32, xx + 0.32, -21.75 if xx < xb else -8.7,
                     -21.2 if xx < xb else -9.2, zq, zq + 1.0,
                     trim if i % 2 else stone_dark)
        for yy in (-21.8, -8.8):
            for i in range(9):
                zq = 4.8 + i * 2.05
                _box(m, xf - 0.05, xf + 0.35, yy - 0.32, yy + 0.32,
                     zq, zq + 1.0, trim if i % 2 else stone_dark)
        # two tiers of lancets on the west face
        for zw in (7.0, 15.6):
            for yy in (-18.0, -12.6):
                _lancet(m, xf - 0.02, yy, -1.0, 0.0, zw, 0.8, 3.9, void, trim, lava, lod)
    # Upper stepped-in two-tier belfry shaft (the 1807 lightning stump)
    sx0, sx1, sy0, sy1 = -47.8, -37.4, -20.5, -10.1
    _box(m, sx0, sx1, sy0, sy1, 23.9, 39.2, stone)
    _box(m, sx0 - 0.30, sx1 + 0.30, sy0 - 0.30, sy1 + 0.30, 31.2, 31.9, trim)
    _box(m, sx0 - 0.50, sx1 + 0.50, sy0 - 0.50, sy1 + 0.50, 38.8, 39.7, trim)
    if lod < 2:
        # stepped batter stages on the upper shaft
        _box(m, sx0 - 0.20, sx1 + 0.20, sy0 - 0.20, sy1 + 0.20, 23.9, 25.4, stone_dark)
        _box(m, sx0 - 0.35, sx1 + 0.35, sy0 - 0.35, sy1 + 0.35, 26.2, 27.2, trim)
        scx, scy = 0.5 * (sx0 + sx1), 0.5 * (sy0 + sy1)
        # lower open pointed arches (four faces) and upper twin-lancet stage
        for yz in (-1, 1):
            _box(m, sx0 + 0.6, sx1 - 0.6, scy + yz * 0.0 - 1.6, scy + yz * 0.0 + 1.6,
                 25.2, 30.2, void)
            _box(m, sx0 - 0.05, sx0 + 0.32, scy - 1.7, scy + 1.7, 25.2, 30.2, lava)
            _box(m, sx1 - 0.32, sx1 + 0.05, scy - 1.7, scy + 1.7, 25.2, 30.2, lava)
        for z0, z1, hw in ((25.2, 30.2, 1.75), (32.6, 37.4, 2.05)):
            # west and east faces
            _local_box(m, xf + 0.02, scy, 0, 1, 1, 0, -hw, hw, 0.0, 0.06, z0, z1, void)
            _local_box(m, sx1 + 0.02, scy, 0, 1, 1, 0, -hw, hw, 0.0, 0.06, z0, z1, void)
            # north and south faces
            _local_box(m, scx, sy0 - 0.02, 1, 0, 0, 1, -hw, hw, 0.0, 0.06, z0, z1, void)
            _local_box(m, scx, sy1 + 0.02, 1, 0, 0, 1, -hw, hw, 0.0, 0.06, z0, z1, void)
        # stepped corner pinnacles around the flat 1807 top
        for px in (sx0 + 0.9, sx1 - 0.9):
            for py in (sy0 + 0.9, sy1 - 0.9):
                _box(m, px - 0.85, px + 0.85, py - 0.85, py + 0.85, 39.4, 40.6, trim)
                _box(m, px - 0.55, px + 0.55, py - 0.55, py + 0.55, 40.6, 41.8, trim)
                _box(m, px - 0.30, px + 0.30, py - 0.30, py + 0.30, 41.8, 42.4, trim)

    # 3. Central facade bay + 1770 triple-arch classical West Portico
    _box(m, -41.5, xb, -8.8, 8.8, BASE, 22.5, stone)
    # blind-arcaded upper gable (west face)
    if lod < 2:
        _box(m, -41.9, -41.5, -8.4, 8.4, 14.8, 15.3, trim)
        _blind_arcade_x(m, -41.5, -1, -7.6, 7.6, 15.3, 20.9, 6, trim, lava, void, lod, rise=0.55)
        _lancet(m, -41.52, 0.0, -1.0, 0.0, 15.6, 0.95, 5.2, void, trim, lava, lod)
    f_w = lambda u, v, p: (-41.5 - p, u, v)
    pediment(m, f_w, 8.8, 22.5, 4.9, stone, trim, depth=0.55)
    if lod < 2:
        # polychrome lava geometric frieze across the gable
        for i in range(9):
            _box(m, -41.66, -41.34, -8.4 + i * 1.85, -8.4 + i * 1.85 + 0.75,
                 21.2, 21.9, lava if i % 2 == 0 else trim)

    # Deep three-arch portico in pale limestone/marble
    _box(m, xf - 0.20, -41.5, -9.0, 9.0, BASE, 0.6, stone_dark)
    _box(m, xf - 0.40, -41.4, -9.15, 9.15, 0.6, 1.05, pale_marble)   # stylobate
    _box(m, xf - 0.40, -41.4, -9.0, 9.0, 10.9, 12.2, pale_marble)    # entablature
    _box(m, xf - 0.30, -41.5, -8.9, 8.9, 12.2, 13.2, trim)            # cornice
    # balustraded parapet
    if lod < 2:
        _box(m, xf - 0.30, -41.5, -9.0, 9.0, 13.2, 13.55, pale_marble)
        n_bal = 15
        for i in range(n_bal):
            by = -8.5 + 17.0 * i / (n_bal - 1)
            _box(m, xf - 0.10, xf + 0.10, by - 0.13, by + 0.13, 13.55, 14.0, pale_marble)
        _box(m, xf - 0.14, xf + 0.14, -9.0, 9.0, 14.0, 14.32, trim)
    # four columns framing the three open round arches
    col_y = (-8.0, -2.9, 2.9, 8.0)
    for cy in col_y:
        _column(m, xf + 0.55, cy, 1.05, 8.1, 0.48, pale_marble, trim, lod)
    if lod < 2:
        # solid architrave band carrying the entablature over the arches
        _box(m, xf - 0.10, xf + 0.45, -8.9, 8.9, 9.45, 10.9, pale_marble)
        # three semicircular arches with archivolt voussoirs
        for i in range(3):
            y0, y1 = col_y[i], col_y[i + 1]
            ym = 0.5 * (y0 + y1)
            span = y1 - y0 - 0.9
            _box(m, xf - 0.10, -41.8, y0 + 0.45, y1 - 0.45, 1.05, 6.9, void)
            for k in range(7):
                a0 = math.pi - math.pi * k / 7
                a1 = math.pi - math.pi * (k + 1) / 7
                _local_box(m, xf + 0.40, ym, 0, 1, 1, 0,
                           (span / 2) * math.cos(a0), (span / 2) * math.cos(a1),
                           -0.22, 0.30,
                           6.9 + (span / 2) * math.sin(a0), 6.9 + (span / 2 + 0.16) * math.sin(a0),
                           trim if k % 2 == 0 else pale_marble)
            _local_box(m, xf + 0.40, ym, 0, 1, 1, 0, -0.30, 0.30, 0.0, 0.40,
                       6.9 + span / 2 - 0.18, 6.9 + span / 2 + 0.52, trim)
        # bronze door in the recessed facade
        _box(m, -41.75, -41.45, -2.4, 2.4, 0.6, 5.6, void)
        _box(m, -41.60, -41.48, -2.2, 2.2, 0.6, 5.3, bronze)
        _box(m, -41.46, -41.40, -2.6, 2.6, 5.3, 5.9, trim)
        for i in range(6):
            _box(m, -41.62, -41.58, -2.1 + i * 0.84, -2.1 + i * 0.84 + 0.08,
                 0.7, 5.2, pale_marble)


def _build_nave_sanctuary_and_apses(m, lod, stone, stone_dark, trim, pale_marble, lava,
                                    roof_tile, roof_dark, void):
    # 1. Central basilica nave
    _box(m, -36.0, 8.5, -9.2, 9.2, BASE, 0.0, stone_dark)
    _box(m, -36.0, 8.5, -9.2, 9.2, 0.0, 21.8, stone)
    _gable_roof_x(m, -36.0, 8.6, -9.3, 9.3, 21.6, 25.6, roof_tile, stone)
    _ridge_cap_x(m, -35.4, 8.0, 0.0, 25.5, roof_dark)
    if lod < 2:
        # clerestory buttresses and stepped stone-framed windows
        for i in range(7):
            wx = -31.0 + i * 6.0
            for sgn in (-1, 1):
                _box(m, wx - 0.9, wx + 0.9, sgn * 9.1, sgn * 9.4, 15.2, 19.6, void)
                _lancet(m, wx, sgn * 9.25, 0.0, float(sgn), 15.2, 1.5, 3.9,
                        void, trim, lava, lod)
        for i in range(8):
            bx = -34.0 + i * 6.0
            for sgn in (-1, 1):
                _box(m, bx - 0.45, bx + 0.45, sgn * 9.2, sgn * 9.75, 13.0, 21.4, trim)
                _box(m, bx - 0.55, bx + 0.55, sgn * 9.2, sgn * 9.85, 21.4, 21.9, trim)

    # 2. Lower side aisles with tiled roofs and wall buttresses
    for y0, y1 in ((-21.2, -9.2), (9.2, 18.4)):
        _box(m, -36.0, 8.5, y0, y1, BASE, 12.6, stone)
        _box(m, -36.0, 8.5, y0, y1, 12.6, 13.6, roof_tile)
        if lod < 2:
            for i in range(8):
                bx = -33.5 + i * 6.2
                ys = y0 + 0.30 if y0 < 0 else y1 + 0.05
                _box(m, bx - 0.55, bx + 0.55, ys - 0.30, ys + 0.30, 0.0, 12.8, trim)
                _box(m, bx - 0.70, bx + 0.70, ys - 0.30, ys + 0.30, 12.8, 13.4, trim)
            # aisle windows
            for i in range(6):
                wx = -30.0 + i * 6.4
                yy = y0 + 3.0 if y0 < 0 else y1 - 3.0
                _lancet(m, wx, yy, 0.0, -1.0 if y0 < 0 else 1.0, 4.6, 1.2, 4.4,
                        void, trim, lava, lod)

    # 3. Gagini Renaissance North Portico
    _box(m, -35.8, 9.5, 18.4, 22.8, BASE, 0.0, stone_dark)
    _box(m, -35.8, 9.5, 18.4, 22.8, 7.6, 8.8, pale_marble)
    _box(m, -35.8, 9.5, 18.4, 22.8, 8.8, 9.8, roof_tile)
    if lod < 2:
        _box(m, -35.4, 9.0, 18.4, 21.6, 0.0, 7.6, void)
        for i in range(11):
            px = -34.5 + i * 4.3
            _box(m, px - 0.45, px + 0.45, 21.8, 22.8, 0.0, 7.8, pale_marble)
            _box(m, px - 0.58, px + 0.58, 21.8, 22.79, 7.6, 8.1, trim)
        # round arches between the portico piers
        for i in range(10):
            y0 = -34.95 + i * 4.3
            y1 = y0 + 3.4
            ym = 0.5 * (y0 + y1)
            half = 1.6
            for k in range(5):
                a0 = math.pi - math.pi * k / 5
                a1 = math.pi - math.pi * (k + 1) / 5
                x0 = ym + half * math.cos(a0)
                x1 = ym + half * math.cos(a1)
                z0 = 5.8 + half * math.sin(a0)
                z1 = 5.8 + (half + 0.15) * math.sin(a0)
                _local_box(m, 0.0, 21.4, 1, 0, 0, 1, min(x0, x1), max(x0, x1),
                           0.0, 0.28, z0, z1, trim)
        _box(m, -35.6, 9.2, 21.6, 22.4, 8.1, 8.7, trim)

    # 4. Towering eastern Norman transept and royal sanctuary block
    _box(m, 8.5, 40.0, -14.5, 14.5, BASE, 0.0, stone_dark)
    _box(m, 8.5, 40.0, -14.5, 14.5, 0.0, 26.8, stone)
    _gable_roof_x(m, 8.5, 40.1, -14.6, 14.6, 26.6, 30.8, roof_tile, stone)
    _ridge_cap_x(m, 9.2, 39.4, 0.0, 30.7, roof_dark)
    _box(m, 8.5, 39.8, -23.1, -14.5, BASE, 24.2, stone)
    _box(m, 8.5, 36.8, 14.5, 22.1, BASE, 24.2, stone)
    _gable_roof_y(m, 8.5, 36.8, -23.1, 22.1, 24.0, 27.6, roof_tile, stone)
    if lod < 2:
        # polychrome inlay bands and blind arcading on the sanctuary flanks
        for i in range(7):
            bx = 10.0 + i * 4.2
            for yy, sgn in ((-14.7, -1.0), (14.7, 1.0)):
                _lancet(m, bx, yy, 0.0, sgn, 17.0, 1.2, 5.2, void, trim, lava, lod)
        for zb in (8.0, 15.0, 22.0):
            _box(m, 8.5, 40.0, -23.09, -23.00, zb, zb + 0.9, lava)
            _box(m, 8.5, 36.8, 21.96, 22.08, zb, zb + 0.9, lava)
        # small bell-cupola over the sanctuary roof edge
        section(m, 39.2, 2.5, [(26.8, 1.45), (31.5, 1.30), (33.0, 0.15)], trim, 8)
        section(m, 39.2, 2.5, [(28.0, 1.35), (30.4, 1.35)], void, 8)

    # 5. Triple semicircular Arab-Norman east apses
    c_sides = (20, 12, 8)[lod]
    section(m, 40.4, 2.8, [(BASE, 8.8), (0.0, 8.8), (26.2, 8.8), (27.0, 9.1)], stone, c_sides)
    section(m, 40.4, 2.8, [(27.0, 8.9), (29.4, 0.5)], roof_tile, c_sides)
    if lod < 2:
        # three tiers of interlaced pointed blind arcading + lava frieze rings
        for zb, zt in ((5.6, 9.6), (11.2, 15.6), (17.2, 21.0)):
            _apse_arcade(m, 40.4, 2.8, 8.84, zb, zt, -1.28, 1.28, 7,
                         trim, lava, void, lod, rise=0.62)
        for zb in (5.0, 10.8, 16.8, 22.4):
            section(m, 40.4, 2.8, [(zb, 8.95), (zb + 0.55, 8.95)], lava, c_sides)
            section(m, 40.4, 2.8, [(zb + 0.55, 8.92), (zb + 0.95, 8.92)], trim, c_sides)
    for ay in (-8.2, 13.2):
        s_sides = (14, 10, 6)[lod]
        section(m, 39.2, ay, [(BASE, 5.2), (0.0, 5.2), (19.6, 5.2), (20.2, 5.45)], stone, s_sides)
        section(m, 39.2, ay, [(20.2, 5.3), (22.0, 0.35)], roof_tile, s_sides)
        if lod < 2:
            for zb, zt in ((5.2, 9.0), (10.6, 14.2)):
                _apse_arcade(m, 39.2, ay, 5.05, zb, zt, -1.25, 1.25, 4,
                             trim, lava, void, lod, rise=0.5)
            for zb in (4.6, 9.6, 14.8):
                section(m, 39.2, ay, [(zb, 5.24), (zb + 0.5, 5.24)], lava, s_sides)


def build(mesh, lod):
    # Warm golden-ochre Sicilian limestone calibrated in linear RGB for noon sun + dark lava inlay + terracotta tiles
    stone = material("Monreale honey-ochre limestone", (0.42, 0.29, 0.14), 0.89)
    stone_dark = material("Weathered plinth limestone", (0.27, 0.19, 0.09), 0.93)
    trim = material("Carved Norman cornice stone", (0.50, 0.36, 0.19), 0.85)
    pale_marble = material("Classical portico limestone", (0.50, 0.44, 0.34), 0.84)
    lava = material("Arab-Norman lava-stone inlay", (0.13, 0.105, 0.078), 0.93)
    roof_tile = material("Sicilian terracotta roof", (0.31, 0.12, 0.05), 0.86)
    roof_dark = material("Terracotta ridge tile", (0.235, 0.086, 0.038), 0.88)
    bronze = material("Hanging bronze bells", (0.15, 0.18, 0.14), 0.58, 0.40)
    void = material("Unlit arch and lancet recess", (0.035, 0.032, 0.028), 0.96, double_sided=True)

    _build_west_facade(mesh, lod, stone, stone_dark, trim, pale_marble, lava, bronze, void)
    _build_nave_sanctuary_and_apses(mesh, lod, stone, stone_dark, trim, pale_marble, lava,
                                    roof_tile, roof_dark, void)


if __name__ == "__main__":
    export("monreale-cathedral", SIZE, build, grade=(9.52, 21.43))
