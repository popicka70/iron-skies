"""Former Royal Palace, Sofia — mid-1944 state (spec 0010, R28).

The Prince's (later Tsar's) Palace: Viktor Rumpelmayer rebuilt the old konak
1880-1882 (opened 26 December 1882) and Friedrich Grünanger added the
three-storey north-east wing 1894-1896; 5,742.3 m2, 80 rooms, Second Empire
style with mansard roofs (National Gallery; Wikipedia "Royal Palace (Sofia)";
Sofia History Museum). The pinned OSM way/157740218 is the whole palace
compound: an oriented envelope of 107.60 x 52.65 m at a long-edge bearing of
109.44 deg, with the courtyard notch between the wings.

Mid-1944: the palace was the royal residence; after 9 September 1944 it became
the Council of Ministers (Wikipedia; National Gallery). The model is the
standing palace in its pre-war form, plain architectural exterior, no royal
monograms, flags or regime insignia.

Colour references (PD, shape/colour only): "Sofia Royal Palace Birdview 1920s"
and "Sofia Royal Palace - Entrance.jpg" (Wikimedia Commons, public domain).
Model and precinct are protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 109.44):
  +X  bears 109.4 deg (ESE, along the long south range)
  +Y  bears 19.4 deg (NNE, toward the north-east wing)
  +Z  up from Grade (flat Sofia ground)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_sofia_royal_palace.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (107.60, 52.65)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def _window_row(m, x0, x1, y, z0, z1, n, sgn, void, trim):
    for i in range(n):
        cx = x0 + (x1 - x0) * (i + 0.5) / n
        hw = (x1 - x0) / n * 0.27
        ya, yb = sorted((y - 0.10 * sgn, y + 0.18 * sgn))
        _box(m, cx - hw, cx + hw, ya, yb, z0, z1, void)
        ya, yb = sorted((y - 0.10 * sgn, y + 0.22 * sgn))
        _box(m, cx - hw * 1.25, cx + hw * 1.25, ya, yb, z1, z1 + 0.5, trim)


def build(m, lod):
    # Cream/pale Second Empire stucco, pale stone trim, dark slate mansards.
    # Linear RGB calibrated for the noon game sun: the first R28 pass at 0.46
    # read near-white (227 sRGB); this lands the lit wall near 200.
    wall = material("Cream palace stucco", (0.305, 0.272, 0.202), 0.86)
    wall_dark = material("Weathered stucco", (0.255, 0.228, 0.173), 0.90)
    trim = material("Pale stone trim", (0.390, 0.358, 0.290), 0.80)
    roof = material("Dark slate mansard", (0.120, 0.130, 0.140), 0.72)
    roof_dark = material("Dark metal roof", (0.095, 0.105, 0.105), 0.70, 0.15)
    void = material("Window void", (0.055, 0.055, 0.055), 0.95)
    door = material("Bronze door", (0.22, 0.11, 0.06), 0.70, 0.15)

    z_base = -3.0
    z1, z2, z3 = 4.6, 9.6, 14.8     # storey lines
    z_eave = 15.0
    # ---- 1. Massing (OBB-frame boxes following the mapped compound) ----
    # South range along the square
    _box(m, -53.8, 37.5, -23.2, -2.9, z_base, z_eave, wall)
    # West upper band (closes the west end)
    _box(m, -53.8, -22.4, -2.9, 4.0, z_base, z_eave, wall)
    # Central range
    _box(m, -2.45, 20.5, -2.9, 3.17, z_base, z_eave + 0.8, wall)
    # East range
    _box(m, 20.5, 37.5, -2.9, 9.55, z_base, z_eave + 0.8, wall)
    # North-east (Grünanger) wing
    _box(m, 17.45, 53.8, 9.55, 26.3, z_base, 18.0, wall)
    # The small west return seen in the ring
    _box(m, 17.45, 20.5, 3.17, 9.55, z_base, z_eave + 0.8, wall)

    # ---- 2. String courses, quoins and cornices ----
    for x0, x1, y0, y1, h in [
            (-53.8, 37.5, -23.2, -2.9, z_eave),
            (-53.8, -22.4, -2.9, 4.0, z_eave),
            (-2.45, 20.5, -2.9, 3.17, z_eave + 0.8),
            (20.5, 37.5, -2.9, 9.55, z_eave + 0.8),
            (17.45, 53.8, 9.55, 26.3, 18.0)]:
        _box(m, x0 - 0.25, x1 + 0.25, y0 - 0.25, y1 + 0.25, h - 0.9, h + 0.2,
             trim)
    for z in (z1, z2):
        _box(m, -53.9, 37.6, -23.3, -22.9, z, z + 0.35, trim)

    # ---- 3. Windows on the main south and courtyard faces ----
    if lod <= 1:
        n = 20 if lod == 0 else 9
        _window_row(m, -50.0, 35.0, -23.2, 2.2, z1 - 0.9, n, -1, void, trim)
        _window_row(m, -50.0, 35.0, -23.2, z1 + 1.4, z2 - 0.9, n, -1, void, trim)
        _window_row(m, -50.0, 35.0, -23.2, z2 + 1.4, z3 - 0.9, n, -1, void, trim)
        # courtyard faces
        _window_row(m, -48.0, -25.0, 4.0, z1 + 1.4, z2 - 0.9,
                    6 if lod == 0 else 3, 1, void, trim)
        _window_row(m, 0.0, 18.0, 3.17, z1 + 1.4, z2 - 0.9,
                    5 if lod == 0 else 3, 1, void, trim)
        # north-east wing faces
        nw = 9 if lod == 0 else 4
        _window_row(m, 20.0, 51.0, 26.3, 6.0, 10.4, nw, 1, void, trim)
        _window_row(m, 20.0, 51.0, 26.3, 11.6, 16.0, nw, 1, void, trim)
        for cy in ((12.0, 17.0, 22.0) if lod == 0 else (17.0,)):
            _box(m, 53.8, 54.0, cy - 1.0, cy + 1.0, 6.0, 10.4, void)
            _box(m, 53.8, 54.0, cy - 1.0, cy + 1.0, 11.6, 16.0, void)

        # dormer windows on the south mansard (near LOD only)
        if lod == 0:
            for cx in range(-48, 36, 8):
                _box(m, cx - 1.0, cx + 1.0, -23.6, -22.4, z_eave + 1.0,
                     z_eave + 2.6, void)
                _box(m, cx - 1.3, cx + 1.3, -23.7, -22.3, z_eave + 2.6,
                     z_eave + 3.0, trim)

    # ---- 4. Central entrance pavilion and balcony (south face) ----
    _box(m, 2.0, 16.0, -24.0, -23.0, z_base, z_eave + 1.6, wall)
    _box(m, 4.5, 13.5, -24.4, -23.9, z1 + 1.0, z1 + 1.8, trim)   # balcony
    _box(m, 7.5, 10.5, -24.2, -23.8, z_base + 1.0, z1 - 0.5, door)
    _box(m, 1.6, 16.4, -24.2, -23.0, z_eave + 0.9, z_eave + 2.3, trim)

    # ---- 5. Roofs: separate hipped mansards per wing ----
    _box(m, -53.6, 37.3, -23.0, -3.2, z_eave, z_eave + 4.2, roof,
         top=(58.0, 6.0))
    _box(m, -53.6, -22.6, -3.0, 3.8, z_eave, z_eave + 3.6, roof,
         top=(20.0, 4.0))
    _box(m, -2.6, 20.3, -3.0, 3.0, z_eave + 0.8, z_eave + 4.0, roof_dark,
         top=(14.0, 3.0))
    _box(m, 20.3, 37.3, -3.0, 9.4, z_eave + 0.8, z_eave + 4.2, roof_dark,
         top=(10.0, 6.0))
    _box(m, 17.6, 53.6, 9.7, 26.1, 18.0, 23.6, roof,
         top=(24.0, 8.0))
    # NE pavilion cap
    _box(m, 38.0, 53.0, 10.0, 25.8, 18.0, 24.8, roof,
         top=(9.0, 8.0))


if __name__ == "__main__":
    export("sofia-royal-palace", SIZE, build, grade=(0.0, 0.0))
