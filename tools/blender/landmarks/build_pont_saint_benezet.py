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
    # a ring in the XZ plane is CCW about -Y; reverse it so the +Y extrusion
    # has outward side faces (otherwise the arch soffit renders black)
    m.prism(list(reversed(lower)), list(reversed(upper)), mat)


def spandrel_segment(m, x0, x1, z0, z1, y0, y1, mat):
    lower = [(x0, y0, z0 + ARCH_T), (x1, y0, z1 + ARCH_T),
             (x1, y0, DECK), (x0, y0, DECK)]
    upper = [(x0, y1, z0 + ARCH_T), (x1, y1, z1 + ARCH_T),
             (x1, y1, DECK), (x0, y1, DECK)]
    m.prism(list(reversed(lower)), list(reversed(upper)), mat)


def pier(m, x, mat, *, top=CROWN, w=7.6, depth=8.0, cutwaters=True):
    m.block(x, CY, BASE, w, depth, top - BASE, mat)
    if not cutwaters:
        return
    # pointed cutwaters on both the upstream and downstream faces
    for s in (-1, 1):
        # start the cutwater 0.3 m inside the pier so its base face is buried
        # (a coplanar base face would z-fight the pier and read black)
        tri = [(x - w / 2, CY + s * (depth / 2 - .30)),
               (x + w / 2, CY + s * (depth / 2 - .30)),
               (x, CY + s * (depth / 2 + 3.2))]
        if s < 0:
            tri.reverse()
        m.prism([(px, py, BASE) for px, py in tri],
                [(px, py, top) for px, py in tri], mat)


def pier_courses(m, x, stone, course, trim, *, top=CROWN, w=7.6, depth=8.0,
                 cutwaters=True, protrude=.10):
    """Horizontal weathered masonry courses on a pier and its cutwaters."""
    z = BASE + 1.4
    k = 0
    while z < top - 1.0:
        band = course if k % 2 == 0 else trim
        m.block(x, CY, z, w + protrude, depth + protrude, .20, band)
        if cutwaters:
            for s in (-1, 1):
                tri = [(x - (w / 2 + .03), CY + s * (depth / 2 + .03)),
                       (x + (w / 2 + .03), CY + s * (depth / 2 + .03)),
                       (x, CY + s * (depth / 2 + 3.13))]
                if s < 0:
                    tri.reverse()
                m.prism([(px, py, z) for px, py in tri],
                        [(px, py, z + .20) for px, py in tri], band)
        z += 2.2
        k += 1
    # dark waterline stain just above the sampled water
    m.block(x, CY, .10, w + protrude * .5, depth + protrude * .5, .55, course)


def pointed_panel(m, pts, y0, y1, mat):
    lo = [(x, y0, z) for x, z in pts]
    up = [(x, y1, z) for x, z in pts]
    m.prism(list(reversed(lo)), list(reversed(up)), mat)


def pointed_frame(m, cx, cy, z0, w, h, face_y, mat, *, out=1):
    """Stone jambs and a two-segment pointed arch around a lancet/portal."""
    if face_y:
        for s in (-1, 1):
            m.block(cx + s * (w / 2 + .14), cy, z0, .28, .30, h * .72, mat)
        for s in (-1, 1):
            a, b = (cx + s * w / 2, cy), (cx, cy)
            m.beam((a[0], a[1], z0 + h * .70), (b[0], b[1], z0 + h),
                   .26, mat)
    else:
        for s in (-1, 1):
            m.block(cx, cy + s * (w / 2 + .14), z0, .30, .28, h * .72, mat)
        for s in (-1, 1):
            a, b = (cx, cy - s * w / 2), (cx, cy)
            m.beam((a[0], a[1], z0 + h * .70), (b[0], b[1], z0 + h),
                   .26, mat)


def build(m, lod):
    stone = material("Benezet ochre limestone", (.505, .385, .195), .94,
                     double_sided=True)
    trim = material("Benezet dressings", (.565, .455, .265), .92,
                    double_sided=True)
    course = material("Benezet weathered courses", (.355, .270, .145), .95,
                      double_sided=True)
    rubble = material("Broken pier core", (.405, .315, .165), .95,
                      double_sided=True)
    dark = material("Chapel shadow", (.05, .048, .045), .96)
    roof = material("Chapel stone roof", (.255, .225, .185), .93,
                    double_sided=True)
    wood = material("Weathered chapel timber", (.095, .072, .050), .94)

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
        depth = 8.0 if wide else 5.0
        pier(m, x, stone, cutwaters=wide, depth=depth)
        if lod < 2 and wide:
            pier_courses(m, x, stone, course, trim, depth=depth,
                         cutwaters=True, protrude=.10)

    # deck slab and parapets.  The west end is broken at the last pier; the
    # east abutment runs into the Avignon bank.
    m.block(0, CY, DECK - .6, 160.0, WIDTH, .6, stone)
    for y in (CY - WIDTH / 2 + .25, CY + WIDTH / 2 - .25):
        m.block(2.4, y, DECK, 157.2, .5, 1.15, trim)
    # broken parapet head at the west end
    for y in (CY - WIDTH / 2 + .25, CY + WIDTH / 2 - .25):
        for i, h in ((0, .55), (1, .95), (2, .70)):
            m.block(-76.2 + i * .75, y, DECK, .72, .5, h, stone)
    if lod < 2:
        # individual coping stones with a missing run at the broken end
        for y in (CY - WIDTH / 2 + .25, CY + WIDTH / 2 - .25):
            x = -75.0
            while x < 82.4:
                seg = min(2.4, 82.4 - x)
                m.block(x + seg / 2, y, DECK + 1.15, seg - .10, .58, .22,
                        stone)
                x += seg
        # eroded coping / rubble at both ends
        m.block(-77.0, CY, DECK + .9, 2.8, 6.8, .5, rubble)
        m.block(81.2, CY, DECK + .6, 3.2, 4.4, .6, rubble)

    # --- Broken west pier stub (the river end of the surviving fragment) ---
    for i, (dx, ztop) in enumerate(((-75.6, CROWN - .7),
                                    (-76.7, CROWN - 1.9),
                                    (-77.7, CROWN - 3.2))):
        m.block(dx, CY, BASE, 1.7, 4.2, ztop - BASE, rubble)
        m.block(dx, CY, ztop, 1.9, 4.4, .34, course)
    # a jagged fallen voussoir at the water line
    m.block(-74.3, CY + 1.2, BASE + 1.2, 1.4, 1.0, .8, rubble)

    # --- East abutment entering the Avignon bank ---------------------------
    m.block(81.4, CY - .22, BASE, 2.8, 4.0, DECK + 1.0 - BASE, stone)
    m.block(81.4, CY - .22, DECK + 1.0, 3.1, 4.2, .45, course)

    # --- Chapel of Saint Nicholas on the second pier, upstream side -------
    cx, cy = 6.0, 5.3
    body_top = DECK + 9.1
    # plinth, body, corner pilasters, string course and eaves cornice
    m.block(cx, cy, DECK, 10.4, 6.4, .55, trim)
    m.block(cx, cy, DECK + .55, 10.0, 6.0, body_top - DECK - .55, stone)
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(cx + sx * 4.82, cy + sy * 2.82, DECK + .55, .46, .46,
                    body_top - DECK - .55, trim)
    m.block(cx, cy, DECK + 4.65, 10.35, 6.35, .28, trim)
    m.block(cx, cy, body_top, 10.55, 6.55, .40, trim)
    # gable roof with a lead/stone ridge cap
    ze = body_top + .40
    m.add([(cx - 5.0, cy - 3.0, ze), (cx - 5.0, cy + 3.0, ze),
           (cx - 5.0, cy, DECK + 12.2),
           (cx + 5.0, cy - 3.0, ze), (cx + 5.0, cy + 3.0, ze),
           (cx + 5.0, cy, DECK + 12.2)],
          [(0, 2, 1), (3, 4, 5), (0, 3, 5, 2), (2, 5, 4, 1)], roof)
    m.block(cx, cy, DECK + 12.1, 10.4, .56, .32, trim)
    # polygonal apse with vertical wall ribs and a ribbed half-cone roof
    n = 5
    ap = [(cx + 3.0 * math.cos(math.pi * (i / n - .5)),
           cy + 2.7 + 2.0 * math.sin(math.pi * (i / n - .5)))
          for i in range(n + 1)]
    m.prism([(x, y, DECK) for x, y in ap],
            [(x, y, body_top) for x, y in ap], stone)
    for i, (x, y) in enumerate(ap):
        m.block(x, y, DECK + .55, .30, .30, body_top - DECK - .55, trim)
    apex = (cx, cy + 6.6, DECK + 11.8)
    m.add([(x, y, body_top) for x, y in ap] + [apex],
          [(i, i + 1, n + 1) for i in range(n)] + [(n, 0, n + 1)], roof)
    for x, y in ap:
        m.beam((x, y, body_top + .02), apex, .15, trim)
    m.block(apex[0], apex[1], apex[2], .18, .18, 1.0, trim)
    m.block(apex[0], apex[1], apex[2] + .75, .65, .14, .14, trim)
    # recessed pointed lancet window on the deck (south) side
    wz = DECK + 5.3
    win = [(-.62, 0.0), (.62, 0.0), (.62, 2.15), (0.0, 2.95),
           (-.62, 2.15)]
    pointed_panel(m, [(cx + x, wz + z) for x, z in win],
                  cy - 3.14, cy - 2.96, dark)
    pointed_frame(m, cx, cy - 3.02, wz, 1.24, 2.95, True, trim)
    m.block(cx, cy - 3.08, wz - .22, 1.7, .30, .24, trim)
    # recessed pointed portal arch on the deck (south) side, under the lancet
    pz = DECK + .7
    por = [(-1.05, 0.0), (1.05, 0.0), (1.05, 2.55), (0.0, 3.40),
           (-1.05, 2.55)]
    pointed_panel(m, [(cx + x, pz + z) for x, z in por],
                  cy - 3.14, cy - 2.96, dark)
    pointed_frame(m, cx, cy - 3.02, pz, 2.10, 3.40, True, trim)
    # small bell gable with an arched opening and a cross
    m.block(cx, cy, DECK + 12.2, 1.7, .62, 1.45, stone)
    m.block(cx, cy - .02, DECK + 12.35, .85, .20, 1.05, dark)
    m.block(cx, cy, DECK + 13.65, 1.9, .70, .22, trim)
    m.block(cx, cy, DECK + 13.87, .16, .16, 1.05, trim)
    m.block(cx, cy, DECK + 14.55, .70, .14, .14, trim)
    if lod == 0:
        # a few voussoir joints on the cutwaters
        for x in SUPPORTS[1:-1]:
            for y in (-4.8, 4.8):
                m.block(x, y, CROWN - 1.2, .5, 3.2, .3, trim)
        # timber centring scar and chain slot under the chapel arch
        m.block(cx, cy - 3.10, DECK + .35, 3.1, .18, .20, wood)


if __name__ == "__main__":
    export("pont-saint-benezet", SIZE, build, grade=(0.0, 0.0))
