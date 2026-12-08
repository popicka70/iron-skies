"""Dormition (Assumption) Cathedral and Alexander Bell Tower, Kharkiv — mid-1944.

The present cathedral was built 1771-1777 in the late baroque style (attributed
to A. Yevlashev and D. Ukhtomsky), a square cross-in-square church of 27.5 x
25 m with five domes, on the site of the 17th-century cathedral (ru.wikipedia;
uk.wikipedia). The Alexander Bell Tower in the same yard was built 1821-1844 to
Yevgeny Vasilyev's and Andrey Ton's design: 89.5 m to the cross, 68 m of
masonry, 3.5 million bricks, walls over 6 m thick at the base.

Mid-1944 state: the cathedral was closed in 1924, used as the city radio
station from 1924 to 1941, and in 1929 all five domes were demolished, the
bells removed and the interior split by a new floor; the facade decoration was
damaged (ru.wikipedia). The building survived the war while the surrounding
blocks were destroyed. The five copper domes date to the 1970s-80s
restoration, not 1944, so the model shows the stripped two-storey body with a
low roof. The bell tower stood through the war (its dome was regilded only in
1959; a 1975 tornado later bent the spire). No bells and no gilding in 1944.

The 1944 body is not a plain box: it keeps the stripped Classical/Baroque
articulation — a pedimented west portico of pilasters, a granite plinth,
string courses, arched window reveals and standing-seam roofs — while the five
domes stay absent. The Alexander tower keeps its correct hemispherical
Empire dome over a drum (in 1944 tarnished bronze, not the 1959 gilding).

Pinned OSM anchor: way/181581985 in the Ukraine extract
(ukraine-261204.osm.pbf): outer ring 59.249 x 34.475 m at a long-edge bearing
of 55.32 deg, enclosing the cathedral, the connecting range and the tower
base; +X NE, +Y NW. Model at 89.5 m total.

Reference photographs consulted (shape only, none embedded): PD c.1900 views
`Uspenskiy Cathedral in Kharkov circa 1900.jpg` and `Uspensky sobor s
Moskovskoy.jpg` (full five-dome state, bell tower), plus CC BY 4.0 modern
exteriors for the surviving massing. Model and precinct are protected project
assets (ADR-0015).

Coordinate frame (model_heading_deg = 55.32):
  +X  NE along the axis, toward the cathedral's east end
  +Y  NW
  +Z  up from Grade (University Hill, gently sloped)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_dormition_cathedral_kharkiv.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (59.249, 34.475)
BASE = -5.0


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def _lathe(m, cx, cy, levels, segs, mat, *, smooth=True, phase=0.0):
    rings = [[(cx + r * math.cos(phase + math.tau * i / segs),
               cy + r * math.sin(phase + math.tau * i / segs), z)
              for i in range(segs)] for z, r in levels]
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=smooth)


def _dome(m, cx, cy, r, z0, height, segs, rings, mat):
    levels = [(z0 + height * math.sin(0.5 * math.pi * k / rings),
               max(0.05, r * math.cos(0.5 * math.pi * k / rings)))
              for k in range(rings + 1)]
    levels.append((z0 + height, 0.05))
    _lathe(m, cx, cy, levels, segs, mat, smooth=True)


def _cross(m, x, y, z, height, mat, thick=0.4):
    _box(m, x - thick, x + thick, y - thick * 0.3, y + thick * 0.3,
         z, z + height * 0.64, mat)
    _box(m, x - thick * 1.5, x + thick * 1.5, y - thick * 0.3,
         y + thick * 0.3, z + height * 0.38, z + height * 0.58, mat)


def _pediment(m, xf, xb, y0, y1, z0, apex, mat, tympanum, lod):
    """Triangular pediment on a west-facing portico, with a recessed tympanum."""
    ym = 0.5 * (y0 + y1)
    f = [(xf, y0, z0), (xf, y1, z0), (xf, ym, apex)]
    b = [(xb, y0, z0), (xb, y1, z0), (xb, ym, apex)]
    m.add(f + b, [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3),
                  (1, 2, 5, 4), (0, 3, 5, 2)], mat)
    if lod == 0:
        inset = 0.85
        ty0, ty1 = y0 + inset, y1 - inset
        typ = apex - inset * 1.4
        x = xf - 0.03
        m.add([(x, ty0, z0 + 0.55), (x, ty1, z0 + 0.55), (x, ym - inset * 0.2, typ),
               (x, ym + inset * 0.2, typ)][:3],
              [(0, 2, 1)], tympanum)


def _arched_window(m, x, y, z, w, h, normal, void, trim, *, segs=5, depth=0.22):
    nx, ny = normal
    tx, ty = -ny, nx
    r = w * 0.5
    profile = [(-r, 0.0), (r, 0.0), (r, h - r)]
    profile += [(r * math.cos(math.pi * i / segs),
                 h - r + r * math.sin(math.pi * i / segs))
                for i in range(1, segs + 1)]
    profile += [(-r, h - r)]
    # dark glazing panel set just proud of the wall, behind a deep reveal frame
    pts = [(x + tx * u + nx * 0.03, y + ty * u + ny * 0.03, z + v)
           for u, v in profile]
    m.add(pts, [tuple(range(len(pts)))], void)
    # projecting architrave around the opening
    for a, b in zip(profile, profile[1:] + profile[:1]):
        m.beam((x + tx * a[0] + nx * depth, y + ty * a[0] + ny * depth, z + a[1]),
               (x + tx * b[0] + nx * depth, y + ty * b[0] + ny * depth, z + b[1]),
               0.22, trim)
    # sill and deep jamb reveals
    m.block(x + nx * (depth * 0.5), y + ny * (depth * 0.5), z - 0.28,
            w + 0.7, depth, 0.28, trim)
    for s in (-1.0, 1.0):
        m.block(x + tx * s * (r + 0.28) + nx * (depth * 0.5),
                y + ty * s * (r + 0.28) + ny * (depth * 0.5),
                z + 0.3, 0.28, depth, h - r - 0.3, trim)


def _roof_seams(m, x0, x1, y0, y1, z_eave, z_ridge, ridge_half, mat, step=3.2):
    """Standing seams down the long roof slopes as thin raised ribs."""
    x = x0 + step * 0.6
    while x < x1 - 0.4:
        for sy in (-1.0, 1.0):
            ye = y1 if sy > 0 else y0
            yr = sy * ridge_half
            m.beam((x, ye, z_eave + 0.05), (x, yr, z_ridge + 0.05),
                   0.18, mat, depth=0.12)
        x += step


def build(m, lod):
    plaster = material("Weathered ochre plaster", (0.425, 0.355, 0.255), 0.92)
    plaster_dark = material("Dirty plaster", (0.335, 0.275, 0.195), 0.94)
    trim = material("Pale stone trim", (0.565, 0.520, 0.430), 0.86)
    granite = material("Granite plinth", (0.275, 0.265, 0.245), 0.91)
    roof = material("Weathered roof metal", (0.145, 0.165, 0.150), 0.86)
    seam = material("Standing seam", (0.205, 0.225, 0.210), 0.80)
    copper = material("Tarnished bronze dome", (0.355, 0.255, 0.115), 0.50,
                      metallic=0.35)
    copper_dark = material("Dome rib", (0.245, 0.170, 0.075), 0.55, metallic=0.25)
    void = material("Window void", (0.024, 0.024, 0.026), 0.96)
    gold = material("Muted gold cross", (0.50, 0.365, 0.115), 0.45, 0.5)

    # ---- 1. Connecting two-storey range ---------------------------------
    _box(m, -18.0, -1.0, -13.5, 13.5, BASE, 2.6, granite)
    _box(m, -18.0, -1.0, -13.0, 13.0, 2.6, 11.0, plaster)
    _box(m, -18.3, -0.7, -13.3, 13.3, 10.4, 11.2, trim)
    _box(m, -18.2, -0.8, -13.2, 13.2, 11.2, 13.0, roof)
    if lod <= 1:
        for x in (-14.0, -9.0, -4.0):
            for sy in (1, -1):
                _arched_window(m, x, 13.0 * sy, 2.2, 2.0, 5.2, (0, sy), void, trim)

    # two low yard ranges flanking the bell tower (the consistory wings)
    for sy in (1, -1):
        y0, y1 = (7.0, 16.0) if sy > 0 else (-16.0, -7.0)
        _box(m, -30.0, -18.0, y0, y1, BASE, 2.6, granite)
        _box(m, -30.0, -18.0, y0 + 0.4 * sy if sy > 0 else y0,
             y1 if sy > 0 else y1 + 0.4 * sy, 2.6, 9.0, plaster)
        _box(m, -30.3, -17.7, y0 - 0.2, y1 + 0.2, 8.6, 9.4, trim)
        _box(m, -30.0, -18.0, y0, y1, 9.4, 11.0, roof, top=(10.5, 7.6))

    # ---- 2. Cathedral body (five domes demolished in 1929) --------------
    _box(m, -1.0, 28.0, -16.6, 16.6, BASE, 2.8, granite)
    _box(m, -1.0, 28.0, -16.0, 16.0, 2.8, 16.2, plaster)
    # shallow apse block at the east end
    _box(m, 28.0, 31.2, -7.0, 7.0, 2.8, 14.0, plaster)
    # two facade rows of arched windows
    if lod <= 1:
        for x in (2.0, 8.0, 14.0, 20.0, 26.0):
            for sy in (1, -1):
                _arched_window(m, x, 16.0 * sy, 2.0, 2.3, 5.6, (0, sy), void, trim)
                _arched_window(m, x, 16.0 * sy, 9.4, 2.1, 4.4, (0, sy), void, trim)
        for sy in (1, -1):
            _arched_window(m, 13.5, 16.0 * sy, 0.9, 3.4, 6.4, (0, sy), void, trim)
    # pilasters, string courses and cornices
    if lod == 0:
        for x in (1.5, 7.0, 12.5, 18.0, 23.5, 27.5):
            for sy in (1, -1):
                _box(m, x - 0.6, x + 0.6, 16.0 if sy > 0 else -16.6,
                     16.6 if sy > 0 else -16.0, 2.8, 15.6, trim)
    for z in (5.6, 10.6):
        _box(m, -1.4, 28.4, -16.4, 16.4, z, z + 0.55, trim)
    _box(m, -1.4, 28.4, -16.4, 16.4, 15.5, 16.6, trim)
    _box(m, -1.4, 31.6, -7.4, 7.4, 13.4, 14.2, trim)
    # low roof closed over the stripped drums, with standing seams
    _box(m, -1.0, 28.0, -16.0, 16.0, 16.6, 19.6, roof, top=(23.0, 8.0))
    _roof_seams(m, -1.0, 28.0, -16.0, 16.0, 16.6, 19.6, 4.0, seam)
    _box(m, 27.8, 31.4, -7.2, 7.2, 14.2, 16.4, roof)
    # the 1929 roof covers the crossing: no drum or cupolas until the 1970s
    _box(m, 10.0, 17.0, -3.5, 3.5, 19.6, 20.4, trim)

    # ---- 2b. Pedimented west portico (stripped Classical front) ---------
    _box(m, -4.4, -1.0, -11.2, 11.2, 2.6, 3.4, granite)
    _box(m, -4.2, -1.0, -11.5, 11.5, 13.8, 15.4, trim)
    if lod == 0:
        for py in (-9.2, -3.2, 3.2, 9.2):
            _box(m, -3.9, -2.9, py - 0.55, py + 0.55, 3.4, 13.8, trim)
            _box(m, -4.0, -2.8, py - 0.7, py + 0.7, 3.4, 4.1, trim)
            _box(m, -4.0, -2.8, py - 0.7, py + 0.7, 12.9, 13.8, trim)
        _pediment(m, -4.4, -1.0, -11.5, 11.5, 15.4, 18.6, trim, void, lod)
        # recessed portal in the portico centre
        _box(m, -1.04, -0.90, -2.0, 2.0, 3.4, 8.4, void)
        _box(m, -1.12, -0.82, -2.4, 2.4, 8.4, 9.2, trim)
    elif lod == 1:
        _box(m, -4.0, -1.0, -11.0, 11.0, 15.4, 18.4, trim)

    # ---- 3. Alexander Bell Tower, 89.5 m -------------------------------
    tx, ty = -24.0, 0.0
    # base with a passage, then three diminishing square stages
    _box(m, tx - 6.0, tx + 6.0, ty - 6.0, ty + 6.0, BASE, 2.6, granite)
    for (z0, z1, half) in ((2.6, 14.0, 5.8), (14.0, 30.0, 5.2),
                           (30.0, 46.0, 4.6)):
        _box(m, tx - half, tx + half, ty - half, ty + half, z0, z1, plaster)
        _box(m, tx - half - 0.35, tx + half + 0.35, ty - half - 0.35,
             ty + half + 0.35, z1 - 0.9, z1, trim)
        if lod == 0:
            for sx in (-1.0, 1.0):
                for sy in (-1.0, 1.0):
                    _box(m, tx + sx * half - 0.35, tx + sx * half + 0.35,
                         ty + sy * half - 0.35, ty + sy * half + 0.35,
                         z0, z1 - 0.9, trim)
    # octagonal belfry stage with eight tall arched openings
    _lathe(m, tx, ty, [(46.0, 4.4), (46.8, 4.8), (57.4, 4.7), (58.2, 4.2)],
           8 if lod == 0 else 8, plaster, smooth=False, phase=math.pi / 8)
    _box(m, tx - 4.9, tx + 4.9, ty - 4.9, ty + 4.9, 57.8, 58.8, trim)
    if lod <= 1:
        for a in range(8 if lod == 0 else 4):
            ang = math.tau * a / (8 if lod == 0 else 4) + math.pi / 8
            nx, ny = math.cos(ang), math.sin(ang)
            cx, cy = tx + nx * 4.6, ty + ny * 4.6
            _arched_window(m, cx, cy, 47.4, 2.0, 8.4, (nx, ny), void, trim,
                           depth=0.18)
    # round drum carrying the Empire dome
    _box(m, tx - 3.9, tx + 3.9, ty - 3.9, ty + 3.9, 58.8, 59.8, trim)
    if lod <= 1:
        # tall colonnaded drum (the Empire dome sits on this, not a spire)
        _lathe(m, tx, ty, [(59.8, 4.15), (60.6, 4.45), (72.9, 4.45),
                           (73.7, 4.15)], 16 if lod == 0 else 12, plaster)
        for a in range(8 if lod == 0 else 4):
            ang = math.tau * a / (8 if lod == 0 else 4) + math.pi / 8
            nx, ny = math.cos(ang), math.sin(ang)
            _box(m, tx + nx * 4.36 - 0.62, tx + nx * 4.36 + 0.62,
                 ty + ny * 4.36 - 0.62, ty + ny * 4.36 + 0.62,
                 61.6, 71.6, void)
        for a in range(16 if lod == 0 else 8):
            ang = math.tau * a / (16 if lod == 0 else 8) + math.pi / 16
            nx, ny = math.cos(ang), math.sin(ang)
            _box(m, tx + nx * 4.40 - 0.16, tx + nx * 4.40 + 0.16,
                 ty + ny * 4.40 - 0.16, ty + ny * 4.40 + 0.16,
                 61.0, 72.0, trim)
        _box(m, tx - 4.7, tx + 4.7, ty - 4.7, ty + 4.7, 72.9, 73.8, trim)
    else:
        _lathe(m, tx, ty, [(59.8, 4.3), (73.7, 4.3)], 8, plaster)
    # hemispherical gilded (tarnished in 1944) Empire dome, not a spire
    _dome(m, tx, ty, 5.1, 73.8, 5.1, 20 if lod == 0 else 12,
          5 if lod == 0 else 3, copper)
    if lod == 0:
        # sixteen meridian ribs down the dome
        for a in range(16):
            ang = math.tau * a / 16 + math.pi / 32
            cx, cy = math.cos(ang), math.sin(ang)
            prev = (tx + cx * 5.02, ty + cy * 5.02, 73.9)
            for k in range(1, 6):
                t = k / 5.0
                z = 73.8 + 5.1 * math.sin(0.5 * math.pi * t)
                r = 5.02 * math.cos(0.5 * math.pi * t) + 0.02
                nxt = (tx + cx * r, ty + cy * r, z)
                m.beam(prev, nxt, 0.18, copper_dark, depth=0.08)
                prev = nxt
    # lantern and cross to 89.5 m
    _box(m, tx - 1.7, tx + 1.7, ty - 1.7, ty + 1.7, 78.7, 79.2, trim)
    _lathe(m, tx, ty, [(79.2, 1.25), (79.7, 1.45), (81.6, 1.45),
                       (82.0, 1.15)], 12 if lod == 0 else 8, plaster)
    _dome(m, tx, ty, 1.55, 82.0, 1.7, 12 if lod == 0 else 8, 2,
          copper)
    _cross(m, tx, ty, 83.7, 9.06, gold, thick=0.26)
    # west portal of the tower
    _box(m, tx - 6.1, tx - 5.85, ty - 2.2, ty + 2.2, 2.4, 7.6, void)
    _box(m, tx - 6.2, tx - 5.7, ty - 2.5, ty + 2.5, 7.6, 8.7, trim)
    # 1944: no bells, so the belfry openings stay dark and empty

    # ---- 4. Ground details ---------------------------------------------
    if lod == 0:
        _box(m, -0.6, 1.2, -2.2, 2.2, 0.0, 5.4, void)
        _box(m, -0.9, 1.5, -2.5, 2.5, 5.4, 6.4, trim)


if __name__ == "__main__":
    export("dormition-cathedral-kharkiv", SIZE, build, grade=(0.0, 0.0))
