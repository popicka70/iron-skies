"""Concordia Vega refinery, Ploiești — June 1944 (spec 0010, balkans-romania-1944).

The pinned Romania extract maps the successor works as way/560990911
(industrial=refinery, landuse=industrial, name "Rafinăria Rompetrol Vega
Ploiești"): 737,475 m2, oriented envelope 1,237.82 x 920.37 m at 328.8876 deg.
The site is the former **Concordia Vega** refinery: the Concordia company
absorbed Vega and Creditul Petrolifer in 1922, the merged works passed to
Petrofina and is today Rompetrol Vega (en.wikipedia "Vega Refinery";
financialintelligence.ro).  It was target **White II of Operation Tidal Wave**
(1 August 1943, the second most important target, attacked by the 93rd Bomb
Group; American Air Museum / IWM mission archive) and lost 40-60 % of its plant
in that raid (Rompetrol press release, 120 years, 2009).

State modelled: **June 1944, operational**, with two burnt tank shells and one
roofless shed as the visible residue of the 1943 raid and the April-May 1944
oil-campaign raids.  No source gives a June 1944 damage map; the plant was
rebuilt and operating, so this is the defensible default (the brief's own
instruction).

The modern Rompetrol works are mapped in detail (335 generic building records
inside the ring), so `replace_generic = true` removes them and the authored
1944 ensemble replaces them.  The landuse ring is a site boundary, not a
building outline: a terrain-coloured slab buried 5 m below grade makes the
check_fit plan comparison honest (it never renders).  The GLO-90 height source
samples 170.3-171.3 m over the site (170.9 m at the centre); no visible podium.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 328.8876 deg.  No textures; colour-only PBR.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_concordia_vega.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from refinery import (chimney, column_stack, cylinder, disc, dyke, gable, hall,
                      pipe_rack, tank)

SIZE = (1237.815, 920.372)
BASE = -5.0

# OSM way/560990911 in the envelope frame (plan slab only).
RING = [
    (618.9, 114.9), (570.4, 245.1), (555.0, 310.9), (555.4, 333.6),
    (547.2, 372.5), (544.3, 395.8), (542.4, 424.9), (539.7, 460.2),
    (-609.0, 460.2), (-617.1, 452.4), (-617.2, 449.9), (-618.6, 410.8),
    (-618.9, 401.8), (-611.0, 401.6), (-611.7, 381.9), (-611.9, 371.0),
    (-611.9, 352.8), (-584.1, 352.7), (-541.3, 352.5), (-541.6, 266.3),
    (-542.8, 220.0), (-545.4, 75.6), (-545.2, 72.8), (-543.9, 70.1),
    (-323.7, -236.0), (-287.1, -286.9), (-266.0, -310.6), (-158.2, -460.2),
    (329.1, -253.6), (274.6, -158.8), (210.1, -25.0), (379.3, 40.1),
    (457.6, 64.6),
]


def build(m, lod):
    brick = material("brick", (0.13, 0.06, 0.045), 0.92)
    brick_dark = material("brick_dark", (0.15, 0.075, 0.06), 0.95)
    steel = material("steel", (0.19, 0.20, 0.21), 0.62, 0.25)
    steel_dark = material("steel_dark", (0.08, 0.085, 0.09), 0.72, 0.2)
    tank_grey = material("tank_grey", (0.13, 0.14, 0.135), 0.74, 0.1)
    tank_pale = material("tank_pale", (0.18, 0.19, 0.175), 0.72, 0.1)
    tank_green = material("tank_green", (0.08, 0.11, 0.09), 0.8, 0.05)
    concrete = material("concrete", (0.22, 0.215, 0.20), 0.95)
    earth = material("earth", (0.17, 0.145, 0.11), 1.0)
    tar = material("tar_roof", (0.075, 0.075, 0.08), 0.9)
    burnt = material("burnt", (0.045, 0.04, 0.036), 1.0)
    ground = material("site_ground", (0.26, 0.25, 0.20), 1.0)
    road = material("site_road", (0.17, 0.16, 0.14), 1.0)

    # Hidden plan slab over the mapped landuse ring (5 m below grade).
    m.prism([(x, y, BASE) for x, y in RING], [(x, y, -1.2) for x, y in RING],
            ground)

    # Internal roads.
    for a, b in (((-540.0, -110.0), (520.0, -60.0)),
                 ((-420.0, 160.0), (260.0, 130.0)),
                 ((-260.0, -380.0), (-230.0, 420.0))):
        m.beam((a[0], a[1], 0.06), (b[0], b[1], 0.06), 6.5, road, depth=0.12)

    # ---- process core: two distillation batteries -------------------------
    for bx, by in ((-360.0, -40.0), (-190.0, -40.0)):
        for i in range(4):
            x = bx + i * 28.0
            m.block(x, by, 0.0, 25.0, 15.0, 4.5, steel_dark)
            m.block(x, by, 4.5, 22.0, 12.0, 0.5, steel)
            column_stack(m, x - 7.0, by, 5.5, 2.3, 25.0, steel,
                         steel_dark, lod)
            column_stack(m, x + 4.0, by, 5.5, 1.7, 21.0, tank_grey,
                         steel_dark, lod)
            if lod == 0:
                m.beam((x - 12.0, by - 4.5, 10.5), (x + 11.0, by - 4.5, 10.5),
                       2.8, steel, sides=8)
    pipe_rack(m, -420.0, 40.0, -40.0, 40.0, 5.0, steel, steel_dark, lod)
    pipe_rack(m, -420.0, 60.0, -40.0, 60.0, 4.5, steel, steel_dark, lod)

    # Cracking unit and cat cracker.
    for cx, cy, r, h in ((-60.0, 10.0, 3.4, 31.0), (-32.0, 10.0, 2.9, 26.0)):
        cylinder(m, cx, cy, 0.0, r * 1.25, 2.5, concrete, 10)
        cylinder(m, cx, cy, 2.5, r, h, steel, (14, 10, 8)[lod])
        for f in (0.45, 0.78):
            disc(m, cx, cy, 2.5 + h * f, r + 0.6, steel_dark, 8)
        if lod == 0:
            m.beam((cx, cy, 2.5 + h * 0.6), (cx, cy + 20.0, 2.5 + h * 0.6),
                   0.5, steel_dark, sides=6)
    cylinder(m, 30.0, -14.0, 0.0, 4.8, 35.0, tank_pale, (16, 10, 8)[lod])
    cylinder(m, 30.0, -14.0, 0.0, 1.3, 27.0, steel_dark, 8)
    cylinder(m, 58.0, 6.0, 0.0, 3.0, 24.0, tank_grey, (14, 10, 8)[lod])

    # ---- boiler house, chimneys, workshops -------------------------------
    hall(m, -280.0, 170.0, 0.0, 34.0, 50.0, 12.0, 4.2, brick, tar, lod,
         hip=4.0)
    hall(m, -150.0, 140.0, 0.0, 26.0, 40.0, 10.0, 3.4, brick, tar, lod,
         hip=3.0)
    hall(m, 100.0, -180.0, 0.0, 30.0, 46.0, 10.0, 3.6, brick, tar, lod,
         hip=3.6)
    for i in range(3):
        hall(m, 180.0 + i * 48.0, -150.0, 0.0, 20.0, 38.0, 8.0, 2.8,
             brick, tar, lod, hip=2.8)
    for i, (cx, cy, h) in enumerate(((-310.0, 150.0, 30.0),
                                     (-310.0, 186.0, 34.0),
                                     (-252.0, 196.0, 37.0),
                                     (-170.0, 168.0, 29.0),
                                     (-96.0, 146.0, 31.0))):
        chimney(m, cx, cy, 0.0, 2.0 if i < 3 else 1.7, h, brick, brick_dark,
                lod)

    # Warehouses along the east and north edges.
    for i in range(4):
        hall(m, 140.0 + i * 54.0, 330.0, 0.0, 24.0, 48.0, 8.5, 3.0,
             brick, tar, lod, hip=3.0)
    for i in range(3):
        hall(m, 300.0 + i * 50.0, 120.0, 0.0, 22.0, 44.0, 8.0, 3.0,
             brick, tar, lod, hip=3.0)
    for i in range(4):
        hall(m, -500.0 + i * 52.0, 260.0, 0.0, 22.0, 46.0, 8.0, 3.0,
             brick, tar, lod, hip=3.0)
    for i in range(3):
        hall(m, 320.0, 40.0 + i * 46.0, 0.0, 20.0, 38.0, 8.5, 2.8,
             brick, tar, lod, hip=2.8)
    # Roofless shed (a Tidal Wave scar).
    m.block(-420.0, 220.0, 0.0, 40.0, 20.0, 7.0, brick_dark)
    if lod == 0:
        for k in range(5):
            m.beam((-438.0 + k * 9.0, 210.0, 7.0), (-438.0 + k * 9.0, 230.0, 7.0),
                   0.3, steel_dark, sides=4)

    # ---- tank farms ------------------------------------------------------
    def farm(x0, y0, nx, ny, dx, dy, r, h, mat, burnt_cells=()):
        dyke(m, x0 - 28.0, y0 - 28.0, x0 + (nx - 1) * dx + 28.0,
             y0 + (ny - 1) * dy + 28.0, earth)
        for i in range(nx):
            for j in range(ny):
                is_burnt = (i, j) in burnt_cells
                tank(m, x0 + i * dx, y0 + j * dy, 0.0, r, h,
                     mat, burnt if is_burnt else steel_dark, concrete, lod,
                     burnt=is_burnt)

    # North-east tank farm (4 x 3 large tanks).
    farm(-60.0, 250.0, 4, 3, 66.0, 72.0, 19.0, 14.0, tank_grey)
    # South tank farm (4 x 3 medium tanks; two burnt).
    farm(-250.0, -300.0, 4, 3, 58.0, 62.0, 12.0, 10.0, tank_green,
         burnt_cells=((1, 1), (2, 1)))
    # Central tank farm (3 x 3) between the core and the north farm.
    farm(120.0, 60.0, 3, 3, 54.0, 56.0, 14.0, 11.0, tank_grey)
    # East tank cluster (3 x 2).
    farm(100.0, -120.0, 3, 2, 62.0, 68.0, 15.0, 11.5, tank_pale)
    for tx, ty, tr in ((-430.0, 40.0, 7.0), (-430.0, 60.0, 7.0),
                       (-430.0, 80.0, 7.0)):
        tank(m, tx, ty, 0.0, tr, 8.0, tank_grey, steel_dark, concrete, lod)

    # ---- rail loading racks on the west side -----------------------------
    for yy in (100.0, 140.0):
        m.block(-450.0, yy, 0.0, 160.0, 3.0, 4.2, steel_dark)
        m.block(-450.0, yy, 4.2, 164.0, 7.0, 0.35, tar)
        for k in range(8):
            m.block(-515.0 + k * 18.0, yy, 0.0, 0.6, 0.6, 8.0, steel)
    for row, yy in enumerate((100.0, 140.0)):
        for k in range(4):
            cylinder(m, -505.0 + k * 19.0, yy, 1.0, 1.4, 8.0, tank_grey,
                     (10, 8, 6)[lod])
    gable(m, -430.0, -150.0, 0.0, 15.0, 34.0, 7.0, 2.5, brick, tar, hip=2.5)


if __name__ == "__main__":
    export("concordia-vega", SIZE, build, grade=(0.0, 0.0))
