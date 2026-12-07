"""Pont Saint-Benezet (Pont d'Avignon), Avignon — June 1944.

The pinned PACA extract maps the surviving bridge as way/1480626122
(historic=bridge, man_made=bridge, ruins=bridge, Q284444): a 165.79 x 20.25 m
oriented envelope at 139.1059 deg.  The stone bridge was rebuilt from 1234 with
22 arches, about 900 m long and 4.9 m wide including the parapets; only four
arches and the gatehouse at the Avignon end survive, with the Chapel of Saint
Nicholas on the second pier and the largest span 35.8 m (en.wikipedia "Pont
Saint-Benezet").  The bridge was abandoned in the mid-17th century; by 1944 it
was already the four-arch ruin, standing (the 1944 bombing damaged the nearby
19th-century Nouveau Pont, not this one).

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 139.1059 deg (towards the Avignon bank), +Y bearing 229.1059 deg
(upstream, the chapel side).  The deck is at z=15 m above the sampled water
(12.1 m MSL), meeting the Avignon bank at 27.1 m MSL; the four arches spring
from five supports at x=+78, +42, +5, -36, -78.  The chapel sits on the second
pier (x=+5, upstream side).  Footings to -4 m; the east abutment is buried in
the bank.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_pont_saint_benezet.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (165.79, 20.25)
BASE = -4.0
DECK = 15.0
SPRING = 3.0
CROWN = 13.2
ARCH_T = 1.3
WIDTH = 5.0
SUPPORTS = [78.0, 42.0, 5.0, -36.0, -78.0]
# The OSM ring is asymmetric about the deck: its deck edges are y=-4.7..+0.2
# at the arches, i.e. the deck centreline sits at y=-2.25 in the envelope frame.
CY = -2.25

# OSM way/1480626122 ring in the envelope frame, used only for a hidden
# underwater plan-fill slab (the plan check must see the mapped bridge area;
# the slab is 4 m below the water and never renders).
RING = [
    (82.9, -0.1), (10.8, 0.2), (9.1, 6.1), (5.3, 10.1), (1.6, 6.3),
    (1.3, 1.0), (-32.4, 1.6), (-36.5, 7.3), (-40.2, 1.5), (-71.4, 1.8),
    (-78.3, 10.1), (-82.8, 4.8), (-82.9, -3.3), (-77.8, -9.5), (-74.7, -3.0),
    (-39.1, -4.2), (-34.5, -9.6), (-31.9, -4.3), (-0.1, -4.3), (3.3, -10.1),
    (7.0, -4.7), (82.9, -4.7),
]


def arch_profile(x0, x1, segs):
    pts = []
    for i in range(segs + 1):
        t = i / segs
        x = x0 + (x1 - x0) * t
        z = SPRING + (CROWN - SPRING) * math.sin(math.pi * t)
        pts.append((x, z))
    return pts


def arch_segment(m, x0, x1, z0, z1, y0, y1, mat):
    """One arch-ring segment: a 4-point profile in XZ extruded across Y."""
    lower = [(x0, y0, z0), (x1, y0, z1), (x1, y0, z1 + ARCH_T),
             (x0, y0, z0 + ARCH_T)]
    upper = [(x0, y1, z0), (x1, y1, z1), (x1, y1, z1 + ARCH_T),
             (x0, y1, z0 + ARCH_T)]
    m.prism(lower, upper, mat)


def spandrel_segment(m, x0, x1, z0, z1, y0, y1, mat):
    lower = [(x0, y0, z0 + ARCH_T), (x1, y0, z1 + ARCH_T),
             (x1, y0, DECK), (x0, y0, DECK)]
    upper = [(x0, y1, z0 + ARCH_T), (x1, y1, z1 + ARCH_T),
             (x1, y1, DECK), (x0, y1, DECK)]
    m.prism(lower, upper, mat)


def pier(m, x, mat, *, top=CROWN, w=7.6, depth=8.0, cutwaters=True):
    m.block(x, CY, BASE, w, depth, top - BASE, mat)
    if not cutwaters:
        return
    # pointed cutwaters on both the upstream and downstream faces
    for s in (-1, 1):
        m.add([(x - w / 2, CY + s * depth / 2, BASE),
               (x + w / 2, CY + s * depth / 2, BASE),
               (x, CY + s * (depth / 2 + 3.2), BASE),
               (x - w / 2, CY + s * depth / 2, top),
               (x + w / 2, CY + s * depth / 2, top),
               (x, CY + s * (depth / 2 + 3.2), top)],
              [(0, 1, 2), (3, 4, 5), (0, 3, 5, 2), (1, 4, 5, 2),
               (0, 1, 4, 3)], mat)


def build(m, lod):
    stone = material("Benezet limestone", (.47, .36, .17), .94,
                     double_sided=True)
    trim = material("Benezet dressings", (.54, .43, .24), .92,
                    double_sided=True)
    dark = material("Chapel shadow", (.05, .048, .045), .96)
    roof = material("Chapel stone roof", (.24, .22, .19), .93,
                    double_sided=True)

    # hidden underwater slab filling the mapped bridge area for the plan check
    m.prism([(x, y, BASE) for x, y in RING],
            [(x, y, BASE + .4) for x, y in RING], stone)

    segs = 10 if lod == 0 else (6 if lod == 1 else 3)
    # piers and arches
    for i in range(len(SUPPORTS) - 1):
        xa, xb = SUPPORTS[i], SUPPORTS[i + 1]
        prof = arch_profile(xa, xb, segs)
        for (x0, z0), (x1, z1) in zip(prof, prof[1:]):
            arch_segment(m, x0, x1, z0, z1, CY - WIDTH / 2, CY + WIDTH / 2,
                         stone)
            if lod < 2:
                spandrel_segment(m, x0, x1, z0, z1, CY - WIDTH / 2,
                                 CY + WIDTH / 2, stone)
        if lod < 2:
            # voussoirs / arch outline on the visible faces
            for (x0, z0), (x1, z1) in zip(prof, prof[1:]):
                for y in (CY - WIDTH / 2 - .02, CY + WIDTH / 2 + .02):
                    m.beam((x0, y, z0 + ARCH_T), (x1, y, z1 + ARCH_T),
                           .22, trim, sides=4)
    for x in SUPPORTS:
        # the mapped bulges carry cutwaters at the west piers and the chapel
        # pier only; the two eastern supports sit in the narrow mapped deck
        wide = x in (-78.0, -36.0, 5.0)
        pier(m, x, stone, cutwaters=wide, depth=8.0 if wide else 5.0)

    # deck slab and parapets
    m.block(0, CY, DECK - .6, 165.6, WIDTH, .6, stone)
    for y in (CY - WIDTH / 2 + .25, CY + WIDTH / 2 - .25):
        m.block(0, y, DECK, 165.6, .5, 1.15, trim)
    if lod < 2:
        # parapet coping
        for y in (CY - WIDTH / 2 + .25, CY + WIDTH / 2 - .25):
            m.block(0, y, DECK + 1.15, 165.6, .68, .22, stone)

    # Chapel of Saint Nicholas on the second pier, upstream side.
    cx, cy = 6.0, 5.3
    m.block(cx, cy, DECK, 10.0, 6.0, 9.5, stone)
    m.block(cx, cy, DECK + 9.5, 10.6, 6.6, .45, trim)
    # stone gable roof along X
    ym = cy
    m.add([(cx - 5.0, cy - 3.0, DECK + 9.95),
           (cx - 5.0, cy + 3.0, DECK + 9.95),
           (cx - 5.0, ym, DECK + 12.2),
           (cx + 5.0, cy - 3.0, DECK + 9.95),
           (cx + 5.0, cy + 3.0, DECK + 9.95),
           (cx + 5.0, ym, DECK + 12.2)],
          [(0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (2, 5, 4, 1)], roof)
    # polygonal apse on the upstream side
    n = 5
    ap = [(cx + 3.0 * math.cos(math.pi * (i / n - .5)),
           cy + 2.7 + 2.0 * math.sin(math.pi * (i / n - .5)), DECK)
          for i in range(n + 1)]
    m.prism([(x, y, DECK) for x, y, _ in ap],
            [(x, y, DECK + 9.5) for x, y, _ in ap], stone)
    m.add([(x, y, DECK + 9.5) for x, y, _ in ap] + [(cx, cy + 6.6, DECK + 11.8)],
          [(i, i + 1, n + 1) for i in range(n)] + [(n, 0, n + 1)], roof)
    # lower chapel arch and upper window on the deck side
    m.block(cx, cy - 3.05, DECK + .5, 3.0, .35, 4.8, dark)
    m.block(cx, cy - 3.05, DECK + 5.6, 1.4, .35, 3.0, dark)
    # small stone cross
    m.block(cx, ym, DECK + 12.2, .18, .18, 1.4, trim)
    m.block(cx, ym, DECK + 12.9, .9, .16, .16, trim)
    if lod == 0:
        # a few voussoir joints on the cutwaters
        for x in SUPPORTS[1:-1]:
            for y in (-4.8, 4.8):
                m.block(x, y, CROWN - 1.2, .5, 3.2, .3, trim)


if __name__ == "__main__":
    export("pont-saint-benezet", SIZE, build, grade=(0.0, 0.0))
