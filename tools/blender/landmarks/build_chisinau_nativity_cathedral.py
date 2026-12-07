"""Nativity Cathedral, Chișinău — mid-1944 state (spec 0010 R30c, moldova-1944).

Abram Melnikov's Neoclassical Cathedral of Christ's Nativity, 1830-1836:
a Greek cross of four six-column Doric porticoes round a domed core. The
cathedral was bombed in the Second World War, its detached bell tower stood
until 1962, and the present zinc dome and cross date from the 1997
restoration (Wikipedia; The Passenger; evendo).

Pinned OSM anchor: way/25764333 in the Moldova extract
(moldova-261204.osm.pbf): the Greek-cross ring 41.173 x 41.176 m, arm width
10 m, long-edge bearing 19.96 deg; +X WSW toward the belfry and the main
west front (model_heading_deg 200). The cathedral was closed and turned into
an exhibition hall in 1940; in 1944 it stood damaged, with the 19th-century
dome (not the 1997 zinc one), patched roofs and empty glazing. No insignia.

Reference photographs consulted (shape only, none embedded): CC BY 4.0
2012-2017 AIRM and street views of the cathedral and the reconstructed
belfry; the 1941 damage and the 1997 dome are text facts. Model and precinct
are protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 200):
  +X  WSW toward the west portico and the belfry
  +Y  SSW (90 deg left of +X)
  +Z  up from Grade (flat Chișinău centre)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_chisinau_nativity_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (41.173, 41.176)
BASE = -4.0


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


def _column(m, x, y, z, h, r, stone, lod):
    segs = 10 if lod == 0 else 6
    _lathe(m, x, y, [(z, r * 1.18), (z + 0.35, r * 1.12), (z + h - 0.45, r * 0.9),
                     (z + h - 0.1, r * 1.02)], segs, stone)
    _box(m, x - r * 1.35, x + r * 1.35, y - r * 1.35, y + r * 1.35, z + h - 0.4,
         z + h, stone)


def _portico(m, axis, sign, stone, trim, lod):
    """One six-column Doric portico: axis 'x' or 'y', sign which side."""
    # stylobate and steps
    if axis == "x":
        x0, x1 = (10.0, 20.4) if sign > 0 else (-20.4, -10.0)
        y0, y1 = -10.0, 10.0
    else:
        x0, x1 = -10.0, 10.0
        y0, y1 = (10.0, 20.4) if sign > 0 else (-20.4, -10.0)
    _box(m, x0, x1, y0, y1, BASE, 1.0, stone)
    _box(m, x0 + 0.4, x1 - 0.4, y0 + 0.4, y1 - 0.4, 1.0, 1.8, trim)
    # six columns across the front
    for i in range(6):
        t = (i + 0.5) / 6.0
        if axis == "x":
            cx = x0 + (x1 - x0) * (0.9 if sign > 0 else 0.1)
            cy = y0 + (y1 - y0) * t
        else:
            cx = x0 + (x1 - x0) * t
            cy = y0 + (y1 - y0) * (0.9 if sign > 0 else 0.1)
        _column(m, cx, cy, 1.8, 7.8, 0.62, stone, lod)
    # entablature and pediment
    z = 9.6
    _box(m, x0 + 0.3, x1 - 0.3, y0 + 0.3, y1 - 0.3, z, z + 1.5, trim)
    if axis == "x":
        p0, p1 = (x1 - 0.3, x0 + 0.3) if sign > 0 else (x0 + 0.3, x1 - 0.3)
        m.prism([(p0, y0 + 0.3, z + 1.5), (p0, y1 - 0.3, z + 1.5),
                 (p0, (y0 + y1) / 2, z + 4.6)],
                [(p1, y0 + 0.3, z + 1.5), (p1, y1 - 0.3, z + 1.5),
                 (p1, (y0 + y1) / 2, z + 4.6)], trim)
    else:
        p0, p1 = (y1 - 0.3, y0 + 0.3) if sign > 0 else (y0 + 0.3, y1 - 0.3)
        m.prism([(x0 + 0.3, p0, z + 1.5), (x1 - 0.3, p0, z + 1.5),
                 ((x0 + x1) / 2, p0, z + 4.6)],
                [(x0 + 0.3, p1, z + 1.5), (x1 - 0.3, p1, z + 1.5),
                 ((x0 + x1) / 2, p1, z + 4.6)], trim)


def build(m, lod):
    stucco = material("Cream stucco", (0.50, 0.46, 0.38), 0.92)
    stucco_dark = material("Weathered stucco", (0.40, 0.36, 0.29), 0.94)
    stone = material("Pale Doric stone", (0.58, 0.54, 0.46), 0.88)
    trim = material("White cornice", (0.63, 0.59, 0.51), 0.84)
    roof = material("Dark patched roof", (0.15, 0.15, 0.14), 0.95)
    copper = material("Tarnished dome", (0.18, 0.24, 0.21), 0.74)
    void = material("Window void", (0.03, 0.03, 0.03), 0.96)
    door = material("Dark timber door", (0.17, 0.11, 0.07), 0.80)

    # ---- 1. Cross core and four porticoes -------------------------------
    _box(m, -10.0, 10.0, -10.0, 10.0, BASE, 12.0, stucco)
    _box(m, -10.3, 10.3, -10.3, 10.3, 11.4, 12.2, trim)
    # lower cross arms
    _box(m, -10.0, 10.0, -10.0, -4.6, 0.0, 10.4, stucco_dark)
    _box(m, -10.0, 10.0, 4.6, 10.0, 0.0, 10.4, stucco_dark)
    for axis in ("x", "y"):
        for sign in (1, -1):
            _portico(m, axis, sign, stone, trim, lod)
    # ---- 2. Drum and original (pre-1997) dome ---------------------------
    _lathe(m, 0, 0, [(12.2, 5.6), (13.0, 6.1), (13.8, 5.6)], 20 if lod == 0 else 12,
           trim)
    _lathe(m, 0, 0, [(13.8, 5.2), (21.0, 5.2)], 20 if lod == 0 else 12, stucco)
    if lod <= 1:
        for i in range(8 if lod == 0 else 4):
            a = math.tau * i / (8 if lod == 0 else 4)
            cx, cy = 5.2 * math.cos(a), 5.2 * math.sin(a)
            _box(m, cx - 0.7, cx + 0.7, cy - 0.7, cy + 0.7, 15.0, 19.6, void)
    _lathe(m, 0, 0, [(20.8, 5.6), (21.6, 6.0), (22.2, 5.4)],
           20 if lod == 0 else 12, trim)
    _dome(m, 0, 0, 5.5, 22.2, 5.4, 24 if lod == 0 else 14,
          8 if lod == 0 else 5, copper)
    _box(m, -0.35, 0.35, -0.35, 0.35, 27.4, 29.2, trim)
    # ---- 3. Roofs and 1941 damage --------------------------------------
    _box(m, -10.2, 10.2, -10.2, -4.4, 10.4, 11.4, roof)
    _box(m, -10.2, 10.2, 4.4, 10.2, 10.4, 11.4, roof)
    if lod == 0:
        # patched, uneven roof over the north arm and a scorched attic band
        _box(m, 1.0, 9.8, 4.6, 9.8, 11.4, 11.9, stucco_dark)
        _box(m, -9.8, -2.0, -9.6, -4.8, 11.4, 11.8, stucco_dark)
    # ---- 4. Doorways, windows and steps --------------------------------
    for i in range(6):
        t = (i + 0.5) / 6.0
        y = -5.2 + 10.4 * t
        _box(m, 10.2, 10.5, y - 0.5, y + 0.5, 2.4, 6.2, void)
        _box(m, -10.5, -10.2, y - 0.5, y + 0.5, 2.4, 6.2, void)
        x = -5.2 + 10.4 * t
        _box(m, x - 0.5, x + 0.5, 10.2, 10.5, 2.4, 6.2, void)
        _box(m, x - 0.5, x + 0.5, -10.5, -10.2, 2.4, 6.2, void)
    _box(m, 10.3, 10.7, -1.4, 1.4, 1.2, 4.4, door)
    _box(m, 9.4, 11.2, -2.2, 2.2, BASE, 1.2, stone)
    _box(m, -11.2, -9.4, -2.2, 2.2, BASE, 1.2, stone)
    # side windows in the cross arms
    if lod <= 1:
        for z in (3.2, 7.0):
            for sy in (1, -1):
                _box(m, -7.5, -5.5, 10.05 * sy, 10.35 * sy, z, z + 2.2, void)
                _box(m, 5.5, 7.5, 10.05 * sy, 10.35 * sy, z, z + 2.2, void)


if __name__ == "__main__":
    export("chisinau-nativity-cathedral", SIZE, build, grade=(0.0, 0.0))
