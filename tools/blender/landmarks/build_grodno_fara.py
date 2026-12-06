"""Grodno Fara Vitauta — Church of the Blessed Virgin Mary (spec 0010 R30).

1944 state: standing, roofed. The church (founded by Vytautas before 1389,
rebuilt in stone 1494/1587, last rebuilt 1923-35 in Neo-Gothic form after
Oskar Sonnowski's project) stood until it was blown up on the night of
28-29 November 1961, so the 1944 state is the 1937 photograph's state: a
whitewashed Neo-Gothic hall church — 8 m square west tower with an octagonal
spire, steep multi-gabled nave roof with a crossing gable and ridge cross,
lancet windows between pilaster buttresses, five-facet east apse.

No OSM trace (demolished 1961, nothing in the pinned extract), so the toml
entry is manual: position from the Wikipedia coordinates 53 deg 40 min 43 s N,
23 deg 49 min 43 s E; plan and heights are reasoned estimates stated in the
toml comment and checked against the public-domain photographs (H. Poddebki
1937, 1891 postcard, H. Tyskievic 1795 engraving — all Commons PD, per-file
list in docs/art/landmark-references.md R30). The CC BY-SA 4.0 Commons file
"Fara vitauta.jpg" was consulted and excluded by licence.

Frame: the model is authored in the placement frame of the manual toml
rectangle (heading 21 deg, 36 x 18 m); +X along the church axis with the
tower at the -X (south-west) end and the apse at +X, origin at the rectangle
centre. The ground-coloured apron is the paved market-square plot the church
stood on, at grade, so the terrain hides the seam and the plan silhouette
fills the rectangle.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (36.0, 18.0)
BASE = -3.0

# Church plan (model frame): tower west, nave, five-facet apse east.
TOW_X0, TOW_X1 = -18.0, -10.0
TOW_Y = 4.0
NAV_X0, NAV_X1 = -10.0, 12.0
NAV_Y = 8.0
APSE = [(12.0, -8.0), (16.0, -6.0), (18.0, 0.0), (16.0, 6.0), (12.0, 8.0)]

EAVES = 11.0          # nave wall top
RIDGE = 18.5          # nave roof ridge
CROSS_GABLE_X = 2.0   # crossing gable position
CROSS_GABLE_RIDGE = 19.5
APSE_TOP = 16.0
TOW_TOP = 20.0        # tower shaft top (cornice)
BELFRY_TOP = 26.5
SPIRE_TOP = 32.6
APEX = 34.0           # cross apex = height_m


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def prism_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Gabled roof prism, ridge along X at mid-y."""
    my = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, my, z_ridge),
           (x0, my, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4)], mat)


def gable_wall(m, x, y0, y1, z0, z_ridge, mat):
    """Triangular gable end wall in a YZ plane at x."""
    my = (y0 + y1) / 2
    m.add([(x, y0, z0), (x, y1, z0), (x, my, z_ridge)], [(0, 1, 2)], mat)


def dark_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.12):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def build(mesh, lod):
    plaster = material("Fara plaster", (.86, .84, .78), .9)
    roof = material("Fara roof", (.30, .32, .33), .85)
    stone = material("Fara plinth", (.55, .53, .50), .95)
    void = material("Window void", (.06, .06, .06), .98, double_sided=True)
    pave = material("Market square", (.62, .60, .55), .97)
    m = mesh

    # paved square plot at grade (the church stood on it)
    hx, hy = SIZE[0] / 2, SIZE[1] / 2
    m.add([(-hx, -hy, .25), (hx, -hy, .25), (hx, hy, .25), (-hx, hy, .25)],
          [(0, 1, 2, 3)], pave)

    # tower: shaft, belfry, octagonal spire, cross
    box(m, TOW_X0, -TOW_Y, TOW_X1, TOW_Y, BASE, TOW_TOP, plaster)
    box(m, TOW_X0 - .3, -TOW_Y - .3, TOW_X1 + .3, TOW_Y + .3,
        TOW_TOP - .6, TOW_TOP, stone)
    box(m, TOW_X0 + .5, -TOW_Y + .5, TOW_X1 - .5, TOW_Y - .5,
        TOW_TOP, BELFRY_TOP, plaster)
    box(m, TOW_X0 + .2, -TOW_Y + .2, TOW_X1 - .2, TOW_Y - .2,
        BELFRY_TOP - .5, BELFRY_TOP, stone)
    tcx, tcy = (TOW_X0 + TOW_X1) / 2, 0.0
    if lod == 0:
        # belfry lancet louvres, four faces
        for cx, cy, ux, uy, nx, ny in (
                (tcx, TOW_Y - .5, 1, 0, 0, 1), (tcx, -(TOW_Y - .5), 1, 0, 0, -1),
                (TOW_X0 + .5, tcy, 0, 1, -1, 0), (TOW_X1 - .5, tcy, 0, 1, 1, 0)):
            dark_panel(m, cx, cy, ux, uy, nx, ny, TOW_TOP + 1.2, 2.2, 3.6,
                       void)
    # octagonal spire
    ring = [(tcx + math.cos(math.tau * i / 8) * 3.4,
             tcy + math.sin(math.tau * i / 8) * 3.4) for i in range(8)]
    m.add([(p[0], p[1], BELFRY_TOP) for p in ring]
          + [(tcx, tcy, SPIRE_TOP)],
          [(i, (i + 1) % 8, 8) for i in range(8)], roof)
    # finial cross
    box(m, tcx - .12, tcy - .12, tcx + .12, tcy + .12,
        SPIRE_TOP, APEX, stone)
    box(m, tcx - .8, tcy - .12, tcx + .8, tcy + .12,
        SPIRE_TOP + 1.0, SPIRE_TOP + 1.24, stone)

    # nave walls + plinth
    box(m, NAV_X0, -NAV_Y, NAV_X1, NAV_Y, BASE, EAVES, plaster)
    box(m, NAV_X0 - .25, -NAV_Y - .25, NAV_X1 + .25, NAV_Y + .25,
        0.0, 1.1, stone)
    # apse walls (five-facet polygon) + plinth
    m.add([(p[0], p[1], BASE) for p in APSE]
          + [(p[0], p[1], EAVES) for p in APSE],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)],
          plaster)
    m.add([(p[0] * 1.03, p[1] * 1.03, 0.0) for p in APSE]
          + [(p[0] * 1.03, p[1] * 1.03, 1.1) for p in APSE],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)],
          stone)
    # apse cone roof
    m.add([(p[0], p[1], EAVES) for p in APSE]
          + [(13.0, 0.0, APSE_TOP)],
          [(i, (i + 1) % 5, 5) for i in range(5)], roof)

    if lod < 2:
        # pilaster buttresses on the nave flanks
        for bx in (-8.0, -2.0, 4.0, 10.0):
            for s in (-1, 1):
                y0 = NAV_Y - .4 if s > 0 else -NAV_Y
                box(m, bx - .6, y0, bx + .6, y0 + .4, 0.0, EAVES - .3,
                    plaster)
    if lod == 0:
        # nave roof: steep gable with crossing gable and ridge cross
        prism_y(m, NAV_X0, NAV_X1, -NAV_Y - .5, NAV_Y + .5,
                EAVES - .2, RIDGE, roof)
        gable_wall(m, NAV_X0, -NAV_Y, NAV_Y, EAVES, RIDGE, plaster)
        gable_wall(m, NAV_X1, -NAV_Y, NAV_Y, EAVES, RIDGE, plaster)
        # crossing gable (ridge along Y) with the ridge cross
        box(m, CROSS_GABLE_X - 4.0, -NAV_Y - .3, CROSS_GABLE_X + 4.0,
            NAV_Y + .3, EAVES - .4, EAVES + 2.6, plaster)
        m.add([(CROSS_GABLE_X - 4.2, -NAV_Y - .6, EAVES + 2.4),
               (CROSS_GABLE_X + 4.2, -NAV_Y - .6, EAVES + 2.4),
               (CROSS_GABLE_X + 4.2, NAV_Y + .6, EAVES + 2.4),
               (CROSS_GABLE_X - 4.2, NAV_Y + .6, EAVES + 2.4),
               (CROSS_GABLE_X, -NAV_Y - .6, CROSS_GABLE_RIDGE),
               (CROSS_GABLE_X, NAV_Y + .6, CROSS_GABLE_RIDGE)],
              [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], roof)
        box(m, CROSS_GABLE_X - .1, -.1, CROSS_GABLE_X + .1, .1,
            CROSS_GABLE_RIDGE, CROSS_GABLE_RIDGE + 1.4, stone)
        # lancet windows: one tall row per bay, both flanks and the apse
        for wx in (-5.0, 1.0, 7.0):
            for s in (-1, 1):
                dark_panel(m, wx, s * NAV_Y, 1, 0, 0, s, 4.0, 1.6, 5.0, void)
        for i in range(5):
            a, b = APSE[i], APSE[(i + 1) % 5]
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            ux, uy = b[0] - a[0], b[1] - a[1]
            l = math.hypot(ux, uy) or 1.0
            dark_panel(m, mx, my, ux / l, uy / l, uy / l, -ux / l,
                       3.5, 1.4, 6.0, void)


if __name__ == "__main__":
    export("grodno-fara-vitauta", SIZE, build)