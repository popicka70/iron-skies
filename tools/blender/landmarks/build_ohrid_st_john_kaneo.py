"""Church of St John at Kaneo, Ohrid — mid-1944 state (spec 0010, R28).

The 13th-century Byzantine church on the cliff above Lake Ohrid: about 11.4 m
long and 7.7-8.5 m wide, a cross-in-square plan on a rectangular base, a single
octagonal dome, a three-sided east apse and stepped red-tile roofs; the walls
are banded stone and brick (Wikipedia; northmacedonia-timeless.com; the Ohrid
UNESCO volume). The pinned OSM way/233274330 measures 11.36 x 8.45 m. The
church stood intact in 1944; the surrounding cliff and town are generic.

Colour references (PD and CC BY 2.0, shape/colour only): "BASA-1932K-1-440-8-
Saint John at Kaneo.jpg" (1930s, public domain), "Jovan Kaneo 1920.jpg" (public
domain) and "Ohrid, North Macedonia Church September 2022 - Saint John the
Theologian.jpg" (CC BY 2.0). Model and precinct are protected project assets
(ADR-0015).

Coordinate frame (model_heading_deg = 74.8289):
  +X  bears 74.8 deg (ENE, toward the apse)
  +Y  bears 344.8 deg (slightly west of north)
  +Z  up from Grade (the rock terrace above the lake)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_ohrid_st_john_kaneo.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (11.36, 8.45)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def _poly(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _cyl(m, cx, cy, r, z0, z1, segs, mat):
    lo = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _dome(m, cx, cy, r, z0, height, segs, rings, mat):
    levels = []
    for k in range(rings + 1):
        phi = 0.5 * math.pi * k / rings
        levels.append((z0 + height * math.sin(phi), max(0.04, r * math.cos(phi))))
    levels.append((z0 + height, 0.04))
    rings_v = [[(cx + r2 * math.cos(math.tau * i / segs),
                 cy + r2 * math.sin(math.tau * i / segs), z)
                for i in range(segs)] for z, r2 in levels]
    start = len(m.verts)
    for ring in rings_v:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings_v) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings_v) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=True)


def build(m, lod):
    stone = material("Banded limestone", (0.55, 0.51, 0.44), 0.88)
    brick = material("Red-brown brick band", (0.30, 0.13, 0.085), 0.86)
    tile = material("Red tile roof", (0.28, 0.10, 0.06), 0.82)
    plaster = material("Pale plaster", (0.64, 0.61, 0.55), 0.86)
    void = material("Window void", (0.05, 0.05, 0.048), 0.95)
    door = material("Timber door", (0.20, 0.11, 0.06), 0.80)

    z_base = -3.0
    z_eave = 5.8
    # Nave body (apse end inset at +X)
    _box(m, -5.68, 4.6, -4.23, 4.23, z_base, z_eave, stone)
    # Three-sided apse
    _poly(m, [(4.6, -2.2), (5.68, -1.4), (5.68, 1.4), (4.6, 2.2)],
          z_base, z_eave, stone)
    # Brick courses at three levels
    for z in (2.1, 3.6, 5.0):
        _box(m, -5.70, 4.62, -4.25, 4.25, z, z + 0.30, brick)
    _poly(m, [(4.58, -2.22), (5.70, -1.42), (5.70, 1.42), (4.58, 2.22)],
          z_eave - 0.4, z_eave, plaster)

    # West narthex / parakklesion
    _box(m, -5.68, -3.6, -2.6, 2.6, z_base, 4.6, plaster)
    _dome(m, -4.6, 0.0, 1.35, 4.6, 1.8, 10 if lod == 0 else 6,
          4 if lod == 0 else 3, tile)

    # Gabled red-tile roof along the nave
    _box(m, -3.7, 4.8, -4.0, 4.0, z_eave, 7.4, tile, top=(9.0, 0.1))
    # Octagonal drum and dome
    _cyl(m, 0.3, 0.0, 2.25, z_eave, 7.9, 12 if lod == 0 else 8, stone)
    if lod <= 1:
        for i in range(8):
            a = math.tau * (i + 0.5) / 8
            wx, wy = 0.3 + 2.27 * math.cos(a), 2.27 * math.sin(a)
            _box(m, wx - 0.42, wx + 0.42, wy - 0.42, wy + 0.42, 6.4, 7.5, void)
    _cyl(m, 0.3, 0.0, 2.1, 7.9, 8.4, 12 if lod == 0 else 8, brick)
    _dome(m, 0.3, 0.0, 2.05, 8.4, 2.2, 12 if lod == 0 else 8,
          5 if lod == 0 else 4, tile)
    _box(m, 0.05, 0.55, -0.25, 0.25, 10.5, 11.3, tile)
    _box(m, -0.1, 0.7, -0.1, 0.1, 10.85, 11.05, tile)

    # Windows and west door
    if lod <= 1:
        for cx in (-2.0, 2.0):
            _box(m, cx - 0.45, cx + 0.45, -4.25, -3.95, 1.6, 4.2, void)
            _box(m, cx - 0.45, cx + 0.45, 3.95, 4.25, 1.6, 4.2, void)
        _box(m, -5.68, -5.40, -0.8, 0.8, z_base + 1.0, 3.8, door)


if __name__ == "__main__":
    export("ohrid-st-john-kaneo", SIZE, build, grade=(0.0, 0.0))
