"""Annunciation Cathedral, Kharkiv — mid-1944 state (spec 0010 R30b).

Mikhail Lovtsov's Neo-Byzantine cathedral, 1888-1901: 71 m long, 34 m facade,
59 m to the base of the central cross; five domes and a tiered 80 m bell
tower, with the polychrome red-brick and pale-plaster striped facades
(Wikipedia; ukraine-kiev-tour; Structurae). Closed in 1930 and used as a
stable and an oil store; reopened for worship under the German occupation in
1943 and left open after the liberation (Wikipedia; moniacs.kh.ua). It
stands, weathered and without the wartime bells.

Pinned OSM anchor: way/1341861572 in the Ukraine extract
(ukraine-261204.osm.pbf): outer ring 77.73 x 39.10 m (67 m nave plus the
semicircular east apse) at a long-edge bearing of 52.12 deg; +X NE toward
the apse (model_heading_deg 52.1). The belfry is not a separate OSM
footprint; it is authored at the west end inside the surveyed ring, where
the west block stands.

Reference photographs consulted (shape/colour only, none embedded): PD
early-20th-century Kupechesky spusk postcard (brick stripes, green domes,
tower tiers) and PD/CC BY-4.0 exteriors (see docs/art/landmark-references.md).
Model and precinct are protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 52.1):
  +X  NE along the nave toward the east apse
  +Y  NW (90 deg left of +X)
  +Z  up from Grade (flat Kharkiv ground)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_annunciation_cathedral_kharkiv.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (77.734, 39.098)
BASE = -5.0
FLOOR_BANDS = 9          # striped courses up the walls


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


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


def _cross(m, x, y, z, height, mat, thick=0.5):
    _box(m, x - thick, x + thick, y - thick * 0.3, y + thick * 0.3,
         z, z + height * 0.64, mat)
    _box(m, x - thick * 1.5, x + thick * 1.5, y - thick * 0.3,
         y + thick * 0.3, z + height * 0.38, z + height * 0.58, mat)


def _striped_wall(m, x0, x1, y0, y1, z0, z1, brick, plaster, *, split=1.0):
    """Vertical wall as alternating brick and plaster courses."""
    n = FLOOR_BANDS
    step = (z1 - z0) / n
    for i in range(n):
        za, zb = z0 + i * step, z0 + (i + 1) * step
        mat = plaster if i % 2 else brick
        _box(m, x0, x1, y0, y1, za, zb - (0.10 if i % 2 else 0.0), mat)


def _striped_drum(m, cx, cy, r, z0, z1, segs, brick, plaster, *, phase=0.0):
    n = 5
    step = (z1 - z0) / n
    for i in range(n):
        mat = plaster if i % 2 else brick
        _lathe(m, cx, cy, [(z0 + i * step, r), (z0 + (i + 1) * step - 0.08, r)],
               segs, mat, smooth=True, phase=phase)


def _arched_window(m, x, y, z, w, h, normal, void, trim, *, segs=5):
    """Flat arched dark panel on a wall face; normal is (nx, ny) outward."""
    nx, ny = normal
    tx, ty = -ny, nx
    r = w * 0.5
    profile = [(-r, 0.0), (r, 0.0), (r, h - r)]
    profile += [(r * math.cos(math.pi * i / segs), h - r + r * math.sin(math.pi * i / segs))
                for i in range(1, segs + 1)]
    profile += [(-r, h - r)]
    pts = [(x + tx * u + nx * 0.08, y + ty * u + ny * 0.08, z + v)
           for u, v in profile]
    m.add(pts, [tuple(range(len(pts)))], void)
    for a, b in zip(profile, profile[1:] + profile[:1]):
        m.beam((x + tx * a[0] + nx * 0.10, y + ty * a[0] + ny * 0.10, z + a[1]),
               (x + tx * b[0] + nx * 0.10, y + ty * b[0] + ny * 0.10, z + b[1]),
               0.22, trim)


def build(m, lod):
    brick = material("Red-brown brick", (0.30, 0.105, 0.07), 0.92)
    brick_dark = material("Weathered brick", (0.23, 0.085, 0.06), 0.94)
    plaster = material("Pale plaster band", (0.55, 0.51, 0.44), 0.90)
    trim = material("Pale stone trim", (0.60, 0.56, 0.48), 0.86)
    copper = material("Weathered copper dome", (0.11, 0.24, 0.19), 0.70)
    copper_dark = material("Dark copper roof", (0.08, 0.17, 0.14), 0.78)
    gold = material("Muted gold cross", (0.62, 0.44, 0.13), 0.42, 0.6)
    void = material("Window void", (0.028, 0.028, 0.028), 0.96)

    # ---- 1. Nave body: striped brick and plaster courses -----------------
    _box(m, -33, 30, -18, 18, BASE, BASE + 1.2, brick_dark)
    _striped_wall(m, -30, 30, -16.5, 16.5, 0.0, 16.0, brick, plaster)
    # shallow cornice and low dark roof
    _box(m, -30.4, 30.4, -16.9, 16.9, 15.6, 16.4, trim)
    _box(m, -30.0, 30.0, -16.1, 16.1, 16.4, 18.2, copper_dark)
    # ---- 2. East apse -----------------------------------------------------
    apse = [(30.0, -10.0), (33.0, -9.6), (37.0, -6.0), (39.2, 0.0),
            (37.0, 6.0), (33.0, 9.6), (30.0, 10.0)]
    m.prism([(x, y, BASE) for x, y in apse],
            [(x, y, 15.0) for x, y in apse], brick)
    _box(m, 29.8, 39.4, -10.2, 10.2, 14.8, 15.6, trim)
    _dome(m, 36.0, 0.0, 8.4, 15.2, 3.6, 20 if lod == 0 else 12,
          5 if lod == 0 else 3, copper_dark)

    # ---- 3. Crossing and five domes --------------------------------------
    # central drum (12 tall arched windows) and main dome to 56 m, cross 59
    _lathe(m, 0, 0, [(16.0, 8.2), (16.9, 8.8), (17.4, 8.2)], 24 if lod == 0 else 14,
           trim)
    _striped_drum(m, 0, 0, 6.5, 17.4, 41.2, 24 if lod == 0 else 14, brick, plaster)
    _lathe(m, 0, 0, [(41.0, 7.0), (42.0, 7.6), (42.6, 7.0)],
           24 if lod == 0 else 14, trim)
    if lod <= 1:
        for i in range(12 if lod == 0 else 8):
            a = math.tau * i / (12 if lod == 0 else 8)
            cx, cy = 6.55 * math.cos(a), 6.55 * math.sin(a)
            _arched_window(m, cx, cy, 20.0, 1.35, 15.0,
                           (math.cos(a), math.sin(a)), void, trim)
    _dome(m, 0, 0, 7.0, 42.6, 12.6, 28 if lod == 0 else 16,
          10 if lod == 0 else 6, copper)
    _cross(m, 0, 0, 55.2, 3.8, gold, thick=0.36)
    # four corner cupolas on short drums
    for cx, cy in ((-15, 11), (-15, -11), (15, 11), (15, -11)):
        _lathe(m, cx, cy, [(16.0, 2.9), (21.4, 2.9)], 12 if lod == 0 else 8,
               brick)
        _dome(m, cx, cy, 2.9, 21.4, 3.8, 16 if lod == 0 else 10,
              6 if lod == 0 else 4, copper)
        _cross(m, cx, cy, 25.2, 1.8, gold, thick=0.20)

    # ---- 4. West bell tower, 80 m to the cross ---------------------------
    # Three square tiers, an octagonal belfry, a tent spire and the cross.
    tx, ty = -31.0, 0.0
    _striped_wall(m, tx - 7.5, tx + 7.5, ty - 7.5, ty + 7.5, 0.0, 30.0,
                  brick, plaster)
    _box(m, tx - 7.9, tx + 7.9, ty - 7.9, ty + 7.9, 29.6, 30.6, trim)
    _striped_wall(m, tx - 6.6, tx + 6.6, ty - 6.6, ty + 6.6, 30.6, 42.0,
                  brick, plaster)
    _box(m, tx - 7.0, tx + 7.0, ty - 7.0, ty + 7.0, 41.6, 42.6, trim)
    _striped_wall(m, tx - 5.7, tx + 5.7, ty - 5.7, ty + 5.7, 42.6, 52.0,
                  brick, plaster)
    _box(m, tx - 6.1, tx + 6.1, ty - 6.1, ty + 6.1, 51.6, 52.6, trim)
    # octagonal belfry stage with tall arched openings
    _lathe(m, tx, ty, [(52.6, 4.8), (53.4, 5.2), (62.0, 5.0), (62.8, 4.4)],
           16 if lod == 0 else 10, brick, phase=math.pi / 8)
    if lod <= 1:
        for i in range(8 if lod == 0 else 4):
            a = math.tau * i / (8 if lod == 0 else 4) + math.pi / 8
            cx, cy = tx + 5.0 * math.cos(a), ty + 5.0 * math.sin(a)
            _arched_window(m, cx, cy, 54.0, 2.0, 6.8,
                           (math.cos(a), math.sin(a)), void, trim, segs=4)
    _box(m, tx - 5.2, tx + 5.2, ty - 5.2, ty + 5.2, 62.4, 63.2, trim)
    # tent spire (octagonal) to 77 m, cross to 80
    _lathe(m, tx, ty, [(63.2, 4.4), (66.0, 3.9), (70.0, 2.9), (74.0, 1.6),
                       (76.6, 0.5), (77.0, 0.1)],
           8 if lod == 0 else 6, copper_dark, phase=math.pi / 8)
    _cross(m, tx, ty, 77.0, 3.0, gold, thick=0.30)
    # belfry west portal
    _box(m, tx - 7.6, tx - 7.35, ty - 2.4, ty + 2.4, 0.2, 6.0, void)
    _box(m, tx - 7.7, tx - 7.2, ty - 2.7, ty + 2.7, 6.0, 7.2, trim)

    # ---- 5. Wall windows and portals -------------------------------------
    if lod <= 1:
        for x in (-24, -12, 4, 16, 26):
            for sy in (1, -1):
                _arched_window(m, x, 17.0 * sy, 5.0, 2.4, 6.6, (0, sy), void, trim)
        for sy in (1, -1):
            _arched_window(m, 0, 17.0 * sy, 0.4, 4.0, 8.0, (0, sy), void, trim)
        _arched_window(m, 31.0, 0.0, 4.0, 3.2, 6.0, (1, 0), void, trim)
    if lod == 0:
        # brick pilaster strips break the striped face
        for x in (-27, -18, -9, 0, 9, 18, 27):
            for sy in (1, -1):
                _box(m, x - 0.45, x + 0.45, 17.1 * sy if sy > 0 else -17.55,
                     17.55 if sy > 0 else -17.1, 0.0, 15.4, brick)


if __name__ == "__main__":
    export("annunciation-cathedral-kharkiv", SIZE, build, grade=(0.0, 0.0))
