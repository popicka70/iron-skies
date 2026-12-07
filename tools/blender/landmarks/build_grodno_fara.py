"""Grodno Fara Vitauta — Church of the Blessed Virgin Mary (spec 0010 R30).

1944 state: standing, roofed. The church (founded by Vytautas before 1389,
rebuilt in stone 1494/1587, last rebuilt 1923-35 in Neo-Gothic form after
Oskar Sosnowski's project) stood until it was blown up on the night of
28-29 November 1961, so the 1944 state is the 1937 photograph's state: a
whitewashed Neo-Gothic hall church — ONE tall west tower with a pointed
spire, steep slate-roofed nave with a crossing gable and ridge cross, lancet
windows between pilaster buttresses, polygonal east apse.

Round 2 (orchestrator review of round 1): round 1 modelled the church at a
36 x 18 m house scale with an 8 m tower and a 34 m apex. The cited sources
give a much larger building and tower: the 1803 plan (harodnia.com) and the
Patlis/radzima.org description put the length at 58.6-59.6 m and Asnareuski
c. 1800 at ~58 x 24 m, i.e. ~58.6 x 23 m; Asnareuski also records the tower
above 40 m (without its later dome) in the early 19th century, and the PD
1937 photograph's proportions (tower clearly twice the nave ridge) match a
~40 m apex against a ~20 m ridge. Round 2 therefore rebuilds at 58.6 x 23 m
with the tower apex at 40 m. The brief's "twin front towers" remain
unsupported by any open-licence source (the 1937 PD photo, the 1891 PD
postcard and ru-wiki all show one west tower), so one tower is modelled and
the discrepancy is flagged in the report.

No OSM trace (demolished 1961, nothing in the pinned extract), so the toml
entry is manual: position from the Wikipedia coordinates 53 deg 40 min 43 s N,
23 deg 49 min 43 s E; plan and heights from the cited dimensions above and
checked against the public-domain photographs (H. Poddebki 1937, 1891
postcard, H. Tyskievic 1795 engraving — all Commons PD, per-file list in
docs/art/landmark-references.md R30). The CC BY-SA 4.0 Commons file
"Fara vitauta.jpg" was consulted and excluded by licence; the Orthodox-
church photographs mislabelled as Fara in the review scratch set (St Sophia
/ "Russische Militair Kirche") and the 1961-memorial photo were excluded as
not this building.

Frame: the model is authored in the placement frame of the manual toml
rectangle (heading 21 deg, 58.6 x 23 m); +X along the church axis with the
tower at the -X (south-west) end and the apse at +X, origin at the rectangle
centre. The ground-coloured apron is the paved market-square plot the church
stood on, sunk below the sampled grade so it fills the plan but never reads
as a slab from the air.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (58.6, 23.0)     # cited length x width (58.6 m: 1803 plan / Patlis)
BASE = -3.0

# Church plan (model frame): tower SW, hall nave, polygonal apse E.
TOW_X0, TOW_X1 = -29.3, -20.3      # 9 x 9 m square tower
TOW_Y = 4.5
NAV_X0, NAV_X1 = -20.3, 21.8       # hall range, 23 m wide
NAV_Y = 11.5
APSE = [(21.8, -7.5), (26.0, -5.0), (28.0, 0.0),
        (26.0, 5.0), (21.8, 7.5)]  # five-facet apse, 6.2 m deep
APSE_APEX = (24.5, 0.0)

EAVES = 12.0          # hall wall top
RIDGE = 20.0          # steep slate nave roof ridge
CROSS_GABLE_X = 6.0   # crossing gable position
CROSS_GABLE_RIDGE = 21.5
APSE_TOP = 17.0
TOW_TOP = 24.0        # tower shaft top (cornice)
BELFRY_TOP = 32.0     # belfry stage top
SPIRE_TOP = 39.0      # spire cone base->apex start
APEX = 40.0           # finial cross apex = height_m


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
    roof = material("Fara roof", (.26, .28, .30), .85)
    stone = material("Fara plinth", (.55, .53, .50), .95)
    void = material("Window void", (.06, .06, .06), .98, double_sided=True)
    pave = material("Market square", (.62, .60, .55), .97)
    m = mesh

    # paved square plot sunk below the sampled grade (round 2)
    hx, hy = SIZE[0] / 2, SIZE[1] / 2
    m.add([(-hx, -hy, -.4), (hx, -hy, -.4), (hx, hy, -.4), (-hx, hy, -.4)],
          [(0, 1, 2, 3)], pave)

    # tower: square shaft, belfry stage, tall octagonal spire, cross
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
            dark_panel(m, cx, cy, ux, uy, nx, ny, TOW_TOP + 1.5, 2.4, 5.0,
                       void)
        # shaft lancets on the two long faces
        for s in (-1, 1):
            for wx in (tcx - 2.0, tcx + 2.0):
                dark_panel(m, wx, s * TOW_Y, 1, 0, 0, s, 4.0, 1.4, 4.0, void)
    # tall octagonal spire
    ring = [(tcx + math.cos(math.tau * i / 8) * 4.2,
              tcy + math.sin(math.tau * i / 8) * 4.2) for i in range(8)]
    m.add([(p[0], p[1], BELFRY_TOP) for p in ring]
          + [(tcx, tcy, SPIRE_TOP)],
          [(i, (i + 1) % 8, 8) for i in range(8)], roof)
    # finial cross
    box(m, tcx - .14, tcy - .14, tcx + .14, tcy + .14,
        SPIRE_TOP, APEX, stone)
    box(m, tcx - .9, tcy - .14, tcx + .9, tcy + .14,
        SPIRE_TOP + 1.2, SPIRE_TOP + 1.48, stone)

    # hall nave walls + plinth
    box(m, NAV_X0, -NAV_Y, NAV_X1, NAV_Y, BASE, EAVES, plaster)
    box(m, NAV_X0 - .25, -NAV_Y - .25, NAV_X1 + .25, NAV_Y + .25,
        0.0, 1.1, stone)
    # apse walls (five-facet polygon) + plinth
    m.add([(p[0], p[1], BASE) for p in APSE]
          + [(p[0], p[1], EAVES) for p in APSE],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)],
          plaster)
    m.add([(APSE_APEX[0] + (p[0] - APSE_APEX[0]) * 1.06,
            APSE_APEX[1] + (p[1] - APSE_APEX[1]) * 1.06, 0.0) for p in APSE]
          + [(APSE_APEX[0] + (p[0] - APSE_APEX[0]) * 1.06,
              APSE_APEX[1] + (p[1] - APSE_APEX[1]) * 1.06, 1.1)
             for p in APSE],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)],
          stone)
    # apse cone roof
    m.add([(p[0], p[1], EAVES) for p in APSE]
          + [(APSE_APEX[0], APSE_APEX[1], APSE_TOP)],
          [(i, (i + 1) % 5, 5) for i in range(5)], roof)

    if lod < 2:
        # pilaster buttresses on the nave flanks, bay pitch ~5.4 m
        for bx in (-16.0, -10.6, -5.2, 0.2, 5.6, 11.0, 16.4, 21.0):
            for s in (-1, 1):
                y0 = NAV_Y - .5 if s > 0 else -NAV_Y
                box(m, bx - .7, y0, bx + .7, y0 + .5, 0.0, EAVES - .3,
                    plaster)
    if lod == 0:
        # nave roof: steep gable with crossing gable and ridge cross
        prism_y(m, NAV_X0, NAV_X1, -NAV_Y - .5, NAV_Y + .5,
                EAVES - .2, RIDGE, roof)
        gable_wall(m, NAV_X0, -NAV_Y, NAV_Y, EAVES, RIDGE, plaster)
        gable_wall(m, NAV_X1, -NAV_Y, NAV_Y, EAVES, RIDGE, plaster)
        # crossing gable (ridge along Y) with the ridge cross
        box(m, CROSS_GABLE_X - 4.5, -NAV_Y - .3, CROSS_GABLE_X + 4.5,
            NAV_Y + .3, EAVES - .4, EAVES + 2.8, plaster)
        m.add([(CROSS_GABLE_X - 4.7, -NAV_Y - .6, EAVES + 2.6),
               (CROSS_GABLE_X + 4.7, -NAV_Y - .6, EAVES + 2.6),
               (CROSS_GABLE_X + 4.7, NAV_Y + .6, EAVES + 2.6),
               (CROSS_GABLE_X - 4.7, NAV_Y + .6, EAVES + 2.6),
               (CROSS_GABLE_X, -NAV_Y - .6, CROSS_GABLE_RIDGE),
               (CROSS_GABLE_X, NAV_Y + .6, CROSS_GABLE_RIDGE)],
              [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], roof)
        box(m, CROSS_GABLE_X - .1, -.1, CROSS_GABLE_X + .1, .1,
            CROSS_GABLE_RIDGE, CROSS_GABLE_RIDGE + 1.5, stone)
        # lancet windows between the pilasters: tall main row + upper row
        for wx in (-13.3, -7.9, -2.5, 2.9, 8.3, 13.7, 18.7):
            for s in (-1, 1):
                dark_panel(m, wx, s * NAV_Y, 1, 0, 0, s, 3.0, 1.7, 6.5, void)
                dark_panel(m, wx, s * NAV_Y, 1, 0, 0, s, 9.6, 1.5, 2.0, void)
        for i in range(5):
            a, b = APSE[i], APSE[(i + 1) % 5]
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            ux, uy = b[0] - a[0], b[1] - a[1]
            l = math.hypot(ux, uy) or 1.0
            dark_panel(m, mx, my, ux / l, uy / l, uy / l, -ux / l,
                       3.5, 1.5, 6.0, void)


if __name__ == "__main__":
    export("grodno-fara-vitauta", SIZE, build)