"""Arenes de Nimes — June 1944 (spec 0010, provence-1944).

The pinned PACA extract maps the amphitheatre as way/157160090
(historic=amphitheatre, leisure=stadium, Q179656): a 134.66 x 103.94 m oriented
envelope at 235.9809 deg (the real ellipse is 133 x 101 m).  The Roman
amphitheatre of Nemausus, built c. 70 AD, has two arcaded storeys, about 60
arches per level, 21 m high and seating 24,000.  It was cleared and restored in
the 19th century and was a bullring in 1944; it is intact.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 235.9809 deg.  The two-tier arcade fills the OSM ellipse, with the
stepped cavea and the arena floor inside.  The 30 m tile set samples 45.6-51.1
m over the footprint (46.3 m at the centre); the model base is at 0 and the
arena floor 3.5 m below, matching the real sunken arena.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_arenes_de_nimes.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export
from roman_arena import arena_materials, build_arena

SIZE = (134.66, 103.94)
A = SIZE[0] / 2
B = SIZE[1] / 2


def build(m, lod):
    wall, trim, cavea, sand = arena_materials(
        "Nimes", (.42, .37, .24), (.50, .44, .29), (.40, .35, .23),
        (.38, .33, .23))
    build_arena(m, lod, a=A, b=B, bays=60 if lod == 0 else (30 if lod == 1 else 12),
                wall_h=21.8, storeys=2, spring=.30, crown=.80,
                wall=wall, trim=trim, cavea_mat=cavea, sand=sand,
                attic=.9, depth=2.5, cavea_inner=(26.0, 23.0),
                cavea_steps=14, ring_n=96)


if __name__ == "__main__":
    export("arenes-de-nimes", SIZE, build, grade=(0.0, 0.0))
