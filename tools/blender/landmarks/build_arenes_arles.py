"""Arenes d'Arles — June 1944 (spec 0010, provence-1944).

The pinned PACA extract maps the amphitheatre as relation/3371341
(building=yes, historic=archaeological_site, Q181189): a 138.15 x 109.86 m
oriented envelope at 349.6560 deg (the real ellipse is 136 x 107 m).  The Roman
amphitheatre of Arelate, built c. 90 AD, has two arcaded storeys, about 120
arches (60 per level), 21 m high and seating 20,000.  It was restored in the
19th century and was a bullring in 1944.

State: June-early July 1944, before the 17 July 1944 air raid that damaged the
galleries (the 1944 clearance and 1945 restoration are recorded by the Arles
heritage service); the model is the intact restored amphitheatre.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 349.6560 deg.  The 30 m tile set samples 18.3-28.0 m over the
footprint (18.5 m at the centre), so the model base is at 0 and the arena floor
3.5 m below; the north side is cut into the low hill.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_arenes_arles.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from roman_arena import arena_materials, build_arena

SIZE = (138.15, 109.86)
A = SIZE[0] / 2
B = SIZE[1] / 2


def build(m, lod):
    wall, trim, cavea, sand = arena_materials(
        "Arles", (.46, .37, .19), (.53, .44, .25), (.42, .33, .16),
        (.37, .31, .19))
    build_arena(m, lod, a=A, b=B, bays=60 if lod == 0 else (30 if lod == 1 else 12),
                wall_h=21.8, storeys=2, spring=.30, crown=.80,
                wall=wall, trim=trim, cavea_mat=cavea, sand=sand,
                attic=.9, depth=2.5, cavea_inner=(27.0, 24.0),
                cavea_steps=14, ring_n=96)

    # The medieval Tour de la Trouille on the north rim (the plain square tower
    # that rises above the Roman arcade in every photograph of the arena).
    m.block(62.0, 0.0, 0.0, 11.0, 11.0, 35.0, wall)
    m.block(62.0, 0.0, 35.0, 12.0, 12.0, .8, trim)
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(62.0 + sx * 5.0, sy * 5.0, 35.8, 1.2, 1.2, 1.4, trim)
    if lod < 2:
        for z in (8.0, 18.0, 28.0):
            for sx in (-1, 1):
                m.block(62.0 + sx * 5.55, 0.0, z, .25, 1.2, 3.0,
                        material("Tour window", (.05, .048, .045), .96))


if __name__ == "__main__":
    export("arenes-arles", SIZE, build, grade=(0.0, 0.0))
