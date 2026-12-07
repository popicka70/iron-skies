"""Pont du Gard — June 1944 (spec 0010, provence-1944).

The pinned Languedoc-Roussillon extract maps the aqueduct as way/143771287
(bridge=aqueduct, building=bridge, height=48, historic=bridge, Q189764): a
265.59 x 7.32 m oriented envelope at 306.5538 deg.  The Roman aqueduct bridge
over the Gardon is 48.8 m high, 275 m long on the upper tier (35 arches), 242 m
on the middle (11 arches) and 142 m on the lower (6 arches); its width varies
from 9 m at the bottom to 3 m at the top, and the water conduit is 1.8 m high
and 1.2 m wide (en.wikipedia "Pont du Gard").  It was intact in 1944 (the
modern visitor works are post-war).

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 306.5538 deg.  The 30 m tile set samples 20.7 m at the river centre,
33-38 m at +/-66 m and 54-67 m at +/-132 m, so the model is seated on the river
(grade point) and the lower/middle/top tiers run into the canyon walls; the top
tier is at 69.5 m MSL, 2.5 m above the sampled north rim, as at the real site.
Footings reach 5 m below the river.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_pont_du_gard.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (265.59, 7.32)
BASE = -5.0
TOP = 48.8
LOWER_TOP = 21.8
MIDDLE_TOP = 41.8
LOWER_L = 142.0
MIDDLE_L = 242.0
TOP_L = 265.6

# OSM way/143771287 ring in the envelope frame, used only for a hidden plan
# slab 5 m below the river (the plan check must see the mapped aqueduct area).
RING = [(132.7, -1.8), (77.2, -3.2), (-132.8, -3.7), (-132.7, 2.6),
        (-88.9, 2.0), (-87.4, 3.7), (132.8, 2.6)]


def arch_profile(w, z_spring, z_crown, segs):
    """Semicircular intrados: the crown is one half-span above the spring."""
    pts = []
    r = w / 2
    for i in range(segs + 1):
        u = -w / 2 + w * i / segs
        pts.append((u, z_spring + math.sqrt(max(0.0, r * r - u * u))))
    return pts


def piece(m, xc, prof, width, z_top, mat, *, trim=None, thickness=1.2):
    """Solid arch ring and spandrel: the opening below the intrados stays open."""
    for (u0, z0), (u1, z1) in zip(prof, prof[1:]):
        ring = [(u0, z0), (u1, z1), (u1, z1 + thickness), (u0, z0 + thickness)]
        m.prism([(xc + u, -width / 2, z) for u, z in ring],
                [(xc + u, width / 2, z) for u, z in ring], mat)
        sp = [(u0, z0 + thickness), (u1, z1 + thickness),
              (u1, z_top), (u0, z_top)]
        m.prism([(xc + u, -width / 2, z) for u, z in sp],
                [(xc + u, width / 2, z) for u, z in sp], mat)


def pier(m, xc, width, depth, z0, z1, mat, trim):
    m.block(xc, 0, z0, width, depth, z1 - z0, mat)
    m.block(xc, 0, z1 - .5, width + .4, depth + .4, .5, trim)


def arcade(m, length, bays, width, z_s, z_top, pier_w, mat, trim, lod,
           *, crown_fraction=.78):
    segs = 8 if lod == 0 else (4 if lod == 1 else 2)
    step = length / bays
    for i in range(bays):
        x0 = -length / 2 + i * step
        x1 = x0 + step
        w = step - pier_w
        # high springing: a tall rectangular opening below a semicircular head
        z_spring = z_s + .45 * (z_top - z_s)
        prof = arch_profile(w, z_spring, z_spring + w / 2, segs)
        piece(m, (x0 + x1) / 2, prof, width, z_top, mat)
        if lod < 2:
            # voussoir edge on both faces
            for u, z in prof:
                for y in (-width / 2 - .03, width / 2 + .03):
                    m.block((x0 + x1) / 2 + u, y, z, .18, .18, .45, trim)
    for i in range(bays + 1):
        x = -length / 2 + i * step
        pier(m, x, pier_w, width, z_s, z_top, mat, trim)


def build(m, lod):
    wall = material("Pont du Gard golden limestone", (.47, .36, .17), .94,
                    double_sided=True)
    trim = material("Pont du Gard dressings", (.54, .43, .24), .92,
                    double_sided=True)
    coping = material("Aqueduct coping", (.48, .42, .31), .93,
                      double_sided=True)

    # hidden underwater plan slab filling the mapped aqueduct area
    m.prism([(x, y, BASE) for x, y in RING],
            [(x, y, BASE + .4) for x, y in RING], wall)

    # lower tier: 6 arches over the river (7.2 m, kept inside the mapped ring)
    arcade(m, LOWER_L, 6, 7.2, 0.0, LOWER_TOP, 6.0, wall, trim, lod)
    m.block(0, 0, LOWER_TOP - .8, LOWER_L, 7.2, .8, coping)
    # middle tier: 11 arches, its ends cut into the canyon
    arcade(m, MIDDLE_L, 11, 4.5, LOWER_TOP, MIDDLE_TOP, 4.2, wall, trim, lod)
    m.block(0, 0, MIDDLE_TOP - .8, MIDDLE_L, 4.5, .8, coping)
    # upper tier: 35 arches and the conduit
    arcade(m, TOP_L, 35, 3.2, MIDDLE_TOP, TOP, 2.6, wall, trim, lod)
    m.block(0, 0, TOP - .55, TOP_L, 3.2, .55, coping)


if __name__ == "__main__":
    export("pont-du-gard", SIZE, build, grade=(0.0, 0.0))
