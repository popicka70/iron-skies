"""Standard Petrol Block & Unirea Speranța Refinery, Ploiești (Tidal Wave White III) — mid-1944 state (spec 0212, balkans-romania-1944).

Original Blender colour-only PBR landmark geometry (ADR-0015 protected, zero
embedded textures) seated on a baked Copernicus GLO-90 bilinear relative height
grid (820 x 560 m envelope, +X bearing 18.0 deg).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 4 --python-exit-code 1 \
      --python tools/blender/landmarks/build_unirea_speranta.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export
from refinery_dems import REFINERY_DEMS
from refinery_plants import build_plant

SLUG = 'unirea-speranta'
SIZE = REFINERY_DEMS[SLUG]["size"]


def build(m, lod):
    build_plant(SLUG, m, lod)


if __name__ == "__main__":
    export(SLUG, SIZE, build, grade=(0.0, 0.0))
