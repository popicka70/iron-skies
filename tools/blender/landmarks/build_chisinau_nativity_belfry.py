"""Nativity Cathedral Belfry (Clopotnița), Chișinău — mid-1944 state (R30c).

The detached bell tower of Melnikov's cathedral, built with it in 1830-1836:
a square gate tower with an arched passage, three tiers and a small dome and
cross, about 20 m high. It stood until the Soviet authorities demolished it
in 1962; the present tower is the 1997 reconstruction (Wikipedia; The
Passenger). In 1944 the original stood, weathered, without the later gilding.

Pinned OSM anchor: way/549387560 in the Moldova extract
(moldova-261204.osm.pbf; historic=bell_tower, height=20 m): 15.252 x 15.114 m
at bearing 20.52 deg; +X NNE. Model height 20.0 m.

Reference photographs consulted (shape only, none embedded): CC BY 4.0 views
of the rebuilt tower and period postcards (see docs/art/landmark-references.md).
Model and precinct are protected project assets (ADR-0015).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_chisinau_nativity_belfry.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (15.252, 15.114)
BASE = -4.0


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


def _cross(m, x, y, z, height, mat, thick=0.22):
    _box(m, x - thick, x + thick, y - thick * 0.3, y + thick * 0.3,
         z, z + height * 0.64, mat)
    _box(m, x - thick * 1.6, x + thick * 1.6, y - thick * 0.3,
         y + thick * 0.3, z + height * 0.38, z + height * 0.58, mat)


def _arched_window(m, x, y, z, w, h, normal, void, trim, *, segs=4):
    nx, ny = normal
    tx, ty = -ny, nx
    r = w * 0.5
    profile = [(-r, 0.0), (r, 0.0), (r, h - r)]
    profile += [(r * math.cos(math.pi * i / segs), h - r + r * math.sin(math.pi * i / segs))
                for i in range(1, segs + 1)]
    profile += [(-r, h - r)]
    pts = [(x + tx * u + nx * 0.07, y + ty * u + ny * 0.07, z + v)
           for u, v in profile]
    m.add(pts, [tuple(range(len(pts)))], void)
    for a, b in zip(profile, profile[1:] + profile[:1]):
        m.beam((x + tx * a[0] + nx * 0.09, y + ty * a[0] + ny * 0.09, z + a[1]),
               (x + tx * b[0] + nx * 0.09, y + ty * b[0] + ny * 0.09, z + b[1]),
               0.18, trim)


def build(m, lod):
    stucco = material("Cream stucco", (0.50, 0.46, 0.38), 0.92)
    stucco_dark = material("Weathered stucco", (0.41, 0.37, 0.30), 0.94)
    trim = material("White cornice", (0.62, 0.58, 0.50), 0.86)
    copper = material("Tarnished dome", (0.17, 0.23, 0.20), 0.74)
    void = material("Open passage", (0.03, 0.03, 0.03), 0.97)
    gate = material("Dark timber gate", (0.16, 0.10, 0.06), 0.85)

    # ---- 1. Cross-shaped base with the arched gate passage --------------
    # The surveyed footprint is a 12.2 m core with four 1.5 m projections.
    cross = [(-6.15, -5.95), (-1.73, -5.95), (-1.72, -7.56), (2.12, -7.56),
             (2.11, -6.01), (6.14, -6.0), (6.13, -1.78), (7.63, -1.78),
             (7.61, 2.15), (6.19, 2.15), (6.17, 6.07), (2.03, 6.07),
             (2.02, 7.55), (-1.95, 7.55), (-1.95, 5.96), (-6.08, 5.96),
             (-6.05, 2.14), (-7.63, 2.13), (-7.61, -2.12), (-6.19, -2.12)]
    m.prism([(x, y, BASE) for x, y in cross],
            [(x, y, 7.2) for x, y in cross], stucco)
    _box(m, -6.4, 6.4, -6.4, 6.4, 6.6, 7.6, trim)
    if lod <= 1:
        _box(m, -2.2, 2.2, -6.1, 6.1, 0.0, 5.4, void)
        _box(m, -2.4, 2.4, -6.15, -5.75, 0.0, 5.4, gate)
        _box(m, -2.4, 2.4, 5.75, 6.15, 0.0, 5.4, gate)
    # ---- 2. Three diminishing square tiers ------------------------------
    for z0, z1, half in ((7.6, 10.8, 6.1), (10.8, 13.4, 5.5), (13.4, 15.8, 4.9)):
        _box(m, -half, half, -half, half, z0, z1, stucco)
        _box(m, -half - 0.35, half + 0.35, -half - 0.35, half + 0.35,
             z1 - 0.7, z1, trim)
    # belfry openings
    if lod <= 1:
        for a in range(4):
            nx, ny = ((1, 0) if a == 0 else (-1, 0) if a == 1
                      else (0, 1) if a == 2 else (0, -1))
            _arched_window(m, nx * 5.62, ny * 5.62, 11.0, 2.0, 2.2,
                           (nx, ny), void, trim)
    # ---- 3. Octagonal drum, dome and cross ------------------------------
    _lathe(m, 0, 0, [(15.8, 4.0), (16.4, 4.4), (17.0, 3.9)], 8, trim,
           phase=math.pi / 8)
    _dome(m, 0, 0, 3.8, 17.0, 2.0, 16 if lod == 0 else 10,
          4 if lod == 0 else 3, copper)
    _cross(m, 0, 0, 19.0, 1.4, trim)


if __name__ == "__main__":
    export("chisinau-nativity-belfry", SIZE, build, grade=(0.0, 0.0))
