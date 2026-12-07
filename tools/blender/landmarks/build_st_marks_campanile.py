"""St Mark's Campanile (Campanile di San Marco), Venice — mid-1944 state (spec 0010, italy-north-1944).

98.6 m freestanding brick bell tower on Piazza San Marco; collapsed 14 July
1902 and rebuilt 'com'era, dov'era' (as it was, where it was) in 1903-12, with
Sansovino's marble Loggetta restored at its east base. Standing intact in 1944.

Massing from CC BY 4.0 reference photo (St-Marks-Campanile-Venice-2009.jpg):
- Fluted Venetian brick shaft (z = 0..49.5 m, ~12 x 12 m tapering subtly) with
  vertical pilaster ribs (lesene) and pale Istrian marble ramp windows.
- Sansovino's marble Loggetta attached on the east (+X) base (z = 0..10.5 m).
- Istrian marble open 3-arch-per-face belfry loggia (z = 49.5..63.0 m).
- Brick attic stage (z = 63.0..72.2 m) with marble cornice & Lion reliefs.
- Verdigris-copper & lead pyramidal spire with crisp marble corner ribs
  (z = 72.2..94.4 m) topped by the 4.2 m golden Archangel Gabriel (98.6 m).

OSM anchor: way/252637693 in nord-est-261203.osm.pbf (163.8 m2, oriented
envelope 12.618 x 13.634 m, heading 59.16 deg; +X ENE toward St Mark's Basilica).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_st_marks_campanile.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (12.618, 13.634)
BASE = -8.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def build(mesh, lod):
    # Calibrated deep warm Venetian terracotta-brick (avoids salmon/pink lift in Godot sun!)
    brick = material("Venetian campanile brick", (0.23, 0.085, 0.042), 0.92)
    brick_rib = material("Campanile brick lesene", (0.19, 0.070, 0.035), 0.94)
    marble = material("Istrian marble belfry", (0.68, 0.65, 0.59), 0.80)
    marble_base = material("Istrian stone plinth", (0.48, 0.46, 0.41), 0.88)
    spire_copper = material("Campanile verdigris copper spire", (0.20, 0.34, 0.25), 0.68, 0.18)
    dark = material("Belfry chamber shadow", (0.04, 0.038, 0.036), 0.96)
    gold = material("Archangel Gabriel gilded statue", (0.76, 0.58, 0.18), 0.36, 0.78)
    footing = material("Below-grade footings", (0.20, 0.19, 0.16), 0.98)

    # 1. Below-grade footings + Istrian stone plinth (z = BASE..3.0 m)
    hw0 = 6.15
    _box(mesh, -hw0 - 0.15, hw0 + 0.15, -hw0 - 0.15, hw0 + 0.15, BASE, 0.0, footing)
    _box(mesh, -hw0 - 0.2, hw0 + 0.2, -hw0 - 0.2, hw0 + 0.2, 0.0, 3.0, marble_base)

    # 2. Tapered fluted Venetian brick shaft (z = 3.0..49.5 m, tapering 12.3 -> 11.5 m)
    hw_top = 5.75
    mesh.block(0.0, 0.0, 3.0, hw0 * 2, hw0 * 2, 46.5, brick, top=(hw_top * 2, hw_top * 2))

    # Vertical brick pilaster ribs (lesene) & pale marble ramp windows (st_marks_9.jpg!)
    if lod < 2:
        for sgn in (-1, 1):
            for u in (-3.6, -1.2, 1.2, 3.6):
                # X faces & Y faces
                mesh.beam((sgn * 6.0, u, 3.2), (sgn * 5.65, u, 47.2), 0.42, brick_rib, depth=0.35)
                mesh.beam((u, sgn * 6.0, 3.2), (u, sgn * 5.65, 47.2), 0.42, brick_rib, depth=0.35)
        if lod == 0:
            # Small pale Istrian-framed ramp windows climbing the shaft (st_marks_9.jpg)
            for wz in (14.0, 22.0, 30.0, 38.0, 44.0):
                t = (wz - 3.0) / 46.5
                hw_z = hw0 + (hw_top - hw0) * t
                for sgn in (-1, 1):
                    _box(mesh, -2.6, -1.4, sgn * hw_z - 0.16, sgn * hw_z + 0.16, wz, wz + 2.0, marble)
                    _box(mesh, -2.35, -1.65, sgn * (hw_z + 0.04) - 0.16, sgn * (hw_z + 0.04) + 0.16, wz + 0.25, wz + 1.75, dark)
                    _box(mesh, sgn * hw_z - 0.16, sgn * hw_z + 0.16, 1.4, 2.6, wz + 3.0, wz + 5.0, marble)
                    _box(mesh, sgn * (hw_z + 0.04) - 0.16, sgn * (hw_z + 0.04) + 0.16, 1.65, 2.35, wz + 3.25, wz + 4.75, dark)

    # 3. Sansovino's marble Loggetta on east (+X, facing St Mark's Basilica) base (z = 0..10.5 m)
    _box(mesh, 6.0, 7.6, -5.6, 5.6, BASE, 0.0, footing)
    _box(mesh, 5.9, 7.5, -5.4, 5.4, 0.0, 7.2, marble)
    _box(mesh, 5.9, 7.6, -5.5, 5.5, 7.2, 10.2, marble_base)
    if lod < 2:
        for ly in (-3.2, 0.0, 3.2):
            _box(mesh, 7.35, 7.62, ly - 1.1, ly + 1.1, 1.0, 6.0, dark)

    # 4. Istrian Marble Cornice & Open 3-Arch Belfry Loggia (z = 47.2..63.2 m, st_marks_9.jpg!)
    _box(mesh, -6.15, 6.15, -6.15, 6.15, 47.2, 51.0, marble)
    # Recessed dark bell chamber core
    _box(mesh, -4.6, 4.6, -4.6, 4.6, 51.0, 61.2, dark)
    # 4 massive corner marble piers + 2 slender intermediate marble columns per face (3 arches/face!)
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box(mesh, sx * 5.15 - 1.05, sx * 5.15 + 1.05,
                 sy * 5.15 - 1.05, sy * 5.15 + 1.05, 51.0, 61.4, marble)
    if lod < 2:
        for u in (-1.75, 1.75):
            for sgn in (-1, 1):
                _box(mesh, u - 0.42, u + 0.42, sgn * 5.45 - 0.42, sgn * 5.45 + 0.42, 51.0, 60.4, marble)
                _box(mesh, sgn * 5.45 - 0.42, sgn * 5.45 + 0.42, u - 0.42, u + 0.42, 51.0, 60.4, marble)
    # Heavy projecting belfry balustrade & entablature cornice (z = 60.4..63.8 m)
    _box(mesh, -6.4, 6.4, -6.4, 6.4, 60.4, 62.6, marble)
    _box(mesh, -6.0, 6.0, -6.0, 6.0, 62.6, 64.0, marble)

    # 5. Brick Attic Stage with Marble Relief Panels (z = 64.0..72.6 m, st_marks_9.jpg)
    _box(mesh, -5.25, 5.25, -5.25, 5.25, 64.0, 71.8, brick)
    _box(mesh, -5.75, 5.75, -5.75, 5.75, 71.6, 73.0, marble)
    if lod < 2:
        # Pale Istrian marble winged Lion of St Mark & Justice reliefs on the 4 attic faces
        for sgn in (-1, 1):
            _box(mesh, -2.8, 2.8, sgn * 5.28 - 0.16, sgn * 5.28 + 0.16, 65.8, 69.8, marble)
            _box(mesh, sgn * 5.28 - 0.16, sgn * 5.28 + 0.16, -2.8, 2.8, 65.8, 69.8, marble)

    # 6. Verdigris-Copper Pyramidal Spire with Marble Corner Ribs (z = 73.0..94.4 m)
    sp_lo = [(-5.45, -5.45, 73.0), (5.45, -5.45, 73.0), (5.45, 5.45, 73.0), (-5.45, 5.45, 73.0)]
    sp_hi = [(-0.55, -0.55, 94.4), (0.55, -0.55, 94.4), (0.55, 0.55, 94.4), (-0.55, 0.55, 94.4)]
    mesh.prism(sp_lo, sp_hi, spire_copper)
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                mesh.beam((sx * 5.45, sy * 5.45, 73.0), (sx * 0.55, sy * 0.55, 94.4), 0.36, marble, sides=4)

    # 7. Gilded Archangel Gabriel Weathervane Statue (z = 94.4..98.6 m, st_marks_9.jpg)
    _box(mesh, -0.75, 0.75, -0.75, 0.75, 94.2, 95.1, marble)
    mesh.beam((0.0, 0.0, 95.1), (0.0, 0.0, 98.6), 0.65, gold, sides=6, end_width=0.22)
    if lod < 2:
        # Spread wings of Archangel Gabriel
        mesh.beam((0.0, -1.5, 96.4), (0.0, 1.5, 97.4), 0.30, gold, sides=4)


if __name__ == "__main__":
    export("st-marks-campanile", SIZE, build, grade=(0.0, 0.0))
