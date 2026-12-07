"""St Nedelya Church, Sofia — mid-1944 state (spec 0010, R28).

Byzantine Revival metropolitan cathedral rebuilt 1927-1933 by Ivan Vasilyov and
Dimitar Tsolov after the 16 April 1925 bomb attack. Published naos 30 m long,
15.5 m wide, 31 m to the dome apex (Wikipedia; sofia.bg; Structurae). The pinned
OSM way/162789700 encloses the whole church including the ambulatory and the
projecting east apse: an oriented envelope of 48.16 x 27.42 m at a long-edge
bearing of 77.77 deg. The model follows that mapped building footprint.

Mid-1944: rebuilt church standing; the January-April 1944 raids broke the roof
and the outer entrance-vestibule roof (ancient-history-sites; bg.wikipedia). No
regime insignia.

Colour references (CC BY 2.0, shape/colour only): "Cathedral Church Sveta
Nedelya (23997070048).jpg" (Wikimedia Commons). Model and precinct are
protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 77.7673):
  +X  bears 77.8 deg (ENE, toward the east apse)
  +Y  bears 347.8 deg (slightly west of north)
  +Z  up from Grade (flat Sofia ground)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_st_nedelya_sofia.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (48.16, 27.42)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def _cyl(m, cx, cy, r, z0, z1, segs, mat):
    lo = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _lathe(m, cx, cy, levels, segs, mat):
    rings = [[(cx + r * math.cos(math.tau * i / segs),
               cy + r * math.sin(math.tau * i / segs), z)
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
    m.add_faces(start, faces, mat, smooth=True)


def _dome(m, cx, cy, r, z0, height, segs, rings, mat):
    levels = []
    for k in range(rings + 1):
        phi = 0.5 * math.pi * k / rings
        levels.append((z0 + height * math.sin(phi), max(0.05, r * math.cos(phi))))
    levels.append((z0 + height, 0.05))
    _lathe(m, cx, cy, levels, segs, mat)


def _cross(m, x, y, z, height, mat, thick=0.35):
    _box(m, x - thick, x + thick, y - thick * 0.3, y + thick * 0.3,
         z, z + height * 0.62, mat)
    _box(m, x - thick * 1.5, x + thick * 1.5, y - thick * 0.3,
         y + thick * 0.3, z + height * 0.38, z + height * 0.58, mat)


def build(m, lod):
    # Warm grey North-Macedonian travertine, pale bands, dark roof, copper domes.
    stone = material("Warm grey travertine", (0.36, 0.33, 0.28), 0.86)
    stone_dark = material("Weathered travertine", (0.29, 0.27, 0.23), 0.90)
    trim = material("Pale stone band", (0.49, 0.46, 0.40), 0.82)
    copper = material("Weathered copper dome", (0.13, 0.30, 0.23), 0.70)
    roof = material("Dark lead roof", (0.16, 0.17, 0.16), 0.80)
    void = material("Window void", (0.05, 0.05, 0.048), 0.95)
    door = material("Bronze door", (0.22, 0.10, 0.06), 0.70, 0.15)

    z_eave = 14.5
    z_base = -3.0
    segs_hi = 24 if lod == 0 else (14 if lod == 1 else 8)

    # ---- 1. Body and east apse ----
    _box(m, -24.0, 15.6, -13.6, 13.6, z_base, z_eave, stone)
    apse = [(15.6, -10.0), (18.5, -9.0), (21.5, -6.0), (23.4, -2.5),
            (24.0, 0.0), (23.4, 2.5), (21.5, 6.0), (18.5, 9.0), (15.6, 10.0)]
    m.prism([(x, y, z_base) for x, y in apse],
            [(x, y, z_eave) for x, y in apse], stone)
    # Plinth and cornice bands
    _box(m, -24.2, 15.8, -13.8, 13.8, z_base, 1.6, stone_dark)
    _box(m, -24.3, 15.9, -13.9, 13.9, z_eave - 0.9, z_eave + 0.3, trim)
    _box(m, -24.2, 15.8, -13.8, 13.8, 8.2, 8.9, trim)

    # ---- 2. Arched windows and wall articulation ----
    if lod <= 1:
        for y, sgn in ((13.62, 1), (-13.62, -1)):
            for cx in (-20.0, -16.0, -12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0):
                _box(m, cx - 1.05, cx + 1.05, y - 0.10 * sgn, y + 0.18 * sgn,
                     5.0, 10.5, void)
                _box(m, cx - 1.30, cx + 1.30, y - 0.10 * sgn, y + 0.22 * sgn,
                     10.5, 11.3, trim)
        # apse windows
        for k in (-5.5, 0.0, 5.5):
            _box(m, 20.5, 21.6, k - 1.0, k + 1.0, 5.5, 10.5, void)
        # west gable and triple portal
        for k in (-3.4, 0.0, 3.4):
            _box(m, -24.0, -23.4, k - 1.2, k + 1.2, z_base + 1.0, 7.5, void)
            _box(m, -24.2, -23.2, k - 1.5, k + 1.5, 7.5, 9.0, trim)

    # ---- 3. Central dome (31 m) ----
    dx, dy = -1.0, 0.0
    _cyl(m, dx, dy, 7.6, z_eave, z_eave + 1.0, segs_hi, trim)
    _cyl(m, dx, dy, 6.7, z_eave + 1.0, 22.6, segs_hi, stone)
    if lod <= 1:
        n = 10
        for i in range(n):
            a = math.tau * i / n
            ca, sa = math.cos(a), math.sin(a)
            wx, wy = dx + 6.72 * ca, dy + 6.72 * sa
            tx, ty = -sa, ca
            hw = 1.05
            m.add([(wx - tx * hw, wy - ty * hw, z_eave + 2.4),
                   (wx + tx * hw, wy + ty * hw, z_eave + 2.4),
                   (wx + tx * hw, wy + ty * hw, 21.2),
                   (wx - tx * hw, wy - ty * hw, 21.2)],
                  [(0, 1, 2, 3)], void)
    _cyl(m, dx, dy, 7.1, 22.6, 23.4, segs_hi, trim)
    _dome(m, dx, dy, 6.8, 23.4, 7.6, segs_hi, 9 if lod == 0 else 5, copper)
    _cross(m, dx, dy, 31.0, 1.4, copper, thick=0.30)

    # ---- 4. Roofs ----
    _box(m, -23.5, 15.0, -13.0, 13.0, z_eave, z_eave + 2.4, roof,
         top=(20.0, 4.0))
    _dome(m, 15.8, 0.0, 9.4, z_eave - 0.3, 5.4, segs_hi,
          6 if lod == 0 else 4, copper)

    # ---- 5. West bell tower with small dome ----
    tx, ty = -20.0, 0.0
    _box(m, tx - 4.0, tx + 4.0, ty - 4.0, ty + 4.0, z_base, 21.5, stone)
    _box(m, tx - 4.2, tx + 4.2, ty - 4.2, ty + 4.2, 20.7, 21.6, trim)
    if lod <= 1:
        for face in range(4):
            for k in (-1.8, 1.8):
                if face < 2:
                    y = ty + (4.02 if face == 0 else -4.02)
                    _box(m, tx + k - 1.1, tx + k + 1.1, y - 0.2, y + 0.2,
                         15.8, 20.0, void)
                else:
                    x = tx + (4.02 if face == 2 else -4.02)
                    _box(m, x - 0.2, x + 0.2, ty + k - 1.1, ty + k + 1.1,
                         15.8, 20.0, void)
    _cyl(m, tx, ty, 3.6, 21.6, 22.4, 8, trim)
    _dome(m, tx, ty, 3.5, 22.4, 5.6, 12 if lod == 0 else 8,
          6 if lod == 0 else 4, copper)
    _cross(m, tx, ty, 28.0, 0.9, copper, thick=0.22)


if __name__ == "__main__":
    export("st-nedelya-sofia", SIZE, build, grade=(0.0, 0.0))
