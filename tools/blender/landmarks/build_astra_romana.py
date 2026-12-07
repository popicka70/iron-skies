"""Astra Română refinery, Ploiești — June 1944 (spec 0010, balkans-romania-1944).

The pinned Romania extract maps the historic refinery site as way/222683251
(industrial=oil, landuse=industrial, name "Rafinăria Astra Română", Q12721121):
897,155 m2, oriented envelope 1,441.93 x 942.74 m at 51.1217 deg.  Astra Română
was founded in 1880, belonged to Royal Dutch Shell from 1911 to 1947 and
processed over 1.6 million tonnes of crude a year by the late 1930s
(ro.wikipedia "Astra Română").  It was target White IV of Operation Tidal Wave
(1 August 1943): 47 B-24s of the 98th Bomb Group, the mission's most important
target group with "10 key installations" (American Air Museum / IWM mission
archive).  The 5 August 1943 damage report counted nine storage tanks and at
least nine process tanks destroyed (American Air Museum).  The plant was
repaired within weeks and the 15th Air Force bombed it again through the April-
August 1944 oil campaign; the 17 August 1944 mission still lists it as a target
(Oil campaign chronology of World War II).

State modelled: **June 1944, operational**, with two burnt tank shells in the
south tank farm.  No source gives a June 1944 damage map; the raids of 5 April
and May 1944 damaged the Astra group and the plant was repeatedly repaired, so
an operating plant with local burnt tanks is the defensible default (the brief's
own instruction).

The refinery is a dispersed ensemble, so the OSM landuse ring is a site
boundary, not a building outline.  The model therefore carries a terrain-
coloured plan slab buried 5 m below grade over the mapped site (the
Carcassonne/Pont du Gard precedent): it is invisible in game and lets
check_fit.py measure the site plan honestly.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 51.1217 deg (the long site axis).  No textures; colour-only PBR.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_astra_romana.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from refinery import (chimney, column_stack, cylinder, disc, dyke, gable, hall,
                      pipe_rack, tank)

SIZE = (1441.932, 942.735)
BASE = -5.0

# OSM way/222683251 in the envelope frame (plan slab and fence line only).
RING = [
    (-118.4, -469.6), (-115.2, -471.4), (-100.6, -469.7), (-100.5, -466.1),
    (30.7, -460.3), (40.4, -455.3), (42.7, -458.0), (61.6, -446.6),
    (76.6, -445.8), (100.3, -456.0), (372.9, -442.5), (687.8, -428.4),
    (691.4, -426.4), (696.7, -407.7), (721.0, -271.3), (715.6, -262.8),
    (708.5, -260.7), (658.6, -273.0), (650.0, -267.8), (645.8, -254.1),
    (630.7, -184.6), (608.4, -128.3), (575.2, -54.5), (552.0, -9.6),
    (528.5, 32.1), (509.4, 70.1), (494.5, 101.7), (481.9, 137.3),
    (471.4, 176.1), (463.1, 221.1), (452.3, 264.1), (437.0, 308.8),
    (414.2, 353.4), (348.6, 471.4), (-215.6, 469.9), (-300.1, 470.1),
    (-395.2, 471.4), (-395.4, 463.1), (-479.3, 458.9), (-509.6, 455.0),
    (-512.3, 440.6), (-495.0, 433.3), (-468.4, 417.2), (-489.5, 392.8),
    (-473.6, 380.3), (-482.1, 368.7), (-436.9, 330.8), (-452.6, 308.4),
    (-366.8, 242.7), (-353.7, 232.6), (-365.2, 224.8), (-352.3, 205.7),
    (-358.5, 200.2), (-290.7, 94.0), (-317.9, 56.8), (-324.8, 47.4),
    (-472.3, 150.0), (-481.9, 156.7), (-508.7, 122.6), (-507.3, 121.9),
    (-514.5, 111.6), (-519.0, 114.2), (-518.9, 119.0), (-590.3, 170.9),
    (-638.2, 190.1), (-655.0, 201.8), (-667.0, 151.7), (-654.5, 144.1),
    (-572.8, 82.5), (-483.5, 12.6), (-576.2, -70.8), (-643.9, -128.6),
    (-721.0, -181.0), (-709.9, -352.6), (-605.0, -294.7), (-581.6, -280.1),
    (-468.5, -200.2), (-362.3, -114.9), (-354.2, -108.6), (-300.1, -174.9),
    (-229.9, -265.9), (-189.6, -327.2), (-156.7, -383.0), (-145.7, -405.5),
    (-133.3, -433.5), (-120.1, -466.0),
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
    lo = [(x, y, BASE) for x, y in RING]
    hi = [(x, y, -1.2) for x, y in RING]
    m.prism(lo, hi, ground)

    # ---- internal roads (thin, at grade; no bright apron) -----------------
    for a, b in (((-640.0, -170.0), (620.0, -140.0)),
                 ((-470.0, 190.0), (300.0, 170.0)),
                 ((-60.0, -400.0), (-40.0, 430.0)),
                 ((300.0, -250.0), (330.0, 400.0))):
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        m.beam((a[0], a[1], 0.06), (b[0], b[1], 0.06), 7.0, road,
               depth=0.12)

    # ---- process core: distillation batteries -----------------------------
    for bx, by in ((-150.0, -38.0), (30.0, -38.0)):
        for i in range(5):
            x = bx + i * 30.0
            m.block(x, by, 0.0, 27.0, 16.0, 4.5, steel_dark)
            m.block(x, by, 4.5, 24.0, 13.0, 0.5, steel)
            column_stack(m, x - 8.0, by, 5.5, 2.5, 26.0, steel,
                         steel_dark, lod)
            column_stack(m, x + 4.0, by, 5.5, 1.9, 22.0, tank_grey,
                         steel_dark, lod)
            if lod == 0:
                m.beam((x - 14.0, by - 5.0, 11.0), (x + 12.0, by - 5.0, 11.0),
                       3.2, steel, sides=8)
                m.beam((x - 14.0, by + 5.0, 8.0), (x + 12.0, by + 5.0, 8.0),
                       2.4, steel_dark, sides=8)
    # Pipe racks linking the batteries to the cracking unit and tank farms.
    pipe_rack(m, -190.0, 60.0, 210.0, 60.0, 5.2, steel, steel_dark, lod)
    pipe_rack(m, -190.0, 82.0, 210.0, 82.0, 4.6, steel, steel_dark, lod)
    pipe_rack(m, -250.0, -110.0, -250.0, 250.0, 5.0, steel, steel_dark, lod)
    pipe_rack(m, 250.0, -90.0, 250.0, 230.0, 5.0, steel, steel_dark, lod)

    # Cracking unit: tall vessels, a reactor drum and a bridge.
    for cx, cy, r, h in ((252.0, 4.0, 3.6, 34.0), (282.0, 4.0, 3.2, 29.0),
                         (308.0, 4.0, 2.6, 24.0)):
        cylinder(m, cx, cy, 0.0, r * 1.25, 3.0, concrete, 12)
        cylinder(m, cx, cy, 3.0, r, h, steel, (14, 10, 8)[lod])
        for f in (0.42, 0.68):
            disc(m, cx, cy, 3.0 + h * f, r + 0.7, steel_dark, 12)
        if lod == 0:
            m.beam((cx, cy, 3.0 + h * 0.55), (cx, cy + 24.0, 3.0 + h * 0.55),
                   0.55, steel_dark, sides=6)
            m.beam((cx, cy + 26.0, 3.0 + h * 0.55),
                   (cx, cy + 26.0, 3.0 + h * 0.2), 0.5, steel_dark, sides=6)
    cylinder(m, 230.0, -32.0, 0.0, 7.0, 20.0, tank_grey, (16, 10, 8)[lod])
    disc(m, 230.0, -32.0, 20.0, 7.3, steel_dark, 16)
    # Cat cracker tower with a side riser and a second regenerator.
    cylinder(m, 352.0, -12.0, 0.0, 5.2, 38.0, tank_pale, (16, 10, 8)[lod])
    cylinder(m, 352.0, -12.0, 0.0, 1.4, 30.0, steel_dark, 8)
    cylinder(m, 372.0, 8.0, 0.0, 3.2, 26.0, tank_grey, (16, 10, 8)[lod])
    gable(m, 352.0, 30.0, 0.0, 20.0, 28.0, 12.0, 3.0, brick, tar, hip=3.0)
    # A second, older cracking battery in the west core.
    for i, (cx, cy) in enumerate(((-300.0, 60.0), (-300.0, 90.0))):
        cylinder(m, cx, cy, 0.0, 2.4, 26.0 - i * 3.0, steel, (14, 10, 8)[lod])
        disc(m, cx, cy, 26.0 - i * 3.0, 3.0, steel_dark, 10)

    # Third distillation battery and two gas holders.
    for i in range(5):
        x = -110.0 + i * 30.0
        m.block(x, 110.0, 0.0, 27.0, 16.0, 4.5, steel_dark)
        m.block(x, 110.0, 4.5, 24.0, 13.0, 0.5, steel)
        column_stack(m, x - 8.0, 110.0, 5.5, 2.4, 27.0, steel,
                     steel_dark, lod)
        column_stack(m, x + 4.0, 110.0, 5.5, 1.8, 23.0, tank_grey,
                     steel_dark, lod)
        if lod == 0:
            m.beam((x - 14.0, 105.0, 11.0), (x + 12.0, 105.0, 11.0),
                   3.0, steel, sides=8)
    for gx in (150.0,):
        cylinder(m, gx, 250.0, 0.0, 2.2, 12.0, steel_dark, (10, 8, 6)[lod])
        cylinder(m, gx, 250.0, 12.0, 10.0, 12.0, tank_grey, (16, 10, 8)[lod])
        cylinder(m, gx, 250.0, 24.0, 3.0, 2.0, steel_dark, (10, 8, 6)[lod])

    # ---- boiler houses, chimneys, workshops -------------------------------
    hall(m, -18.0, 158.0, 0.0, 34.0, 56.0, 12.0, 4.5, brick, tar, lod,
         hip=4.0)
    hall(m, 120.0, 150.0, 0.0, 26.0, 44.0, 10.0, 3.5, brick, tar, lod,
         hip=3.0)
    hall(m, -120.0, 250.0, 0.0, 60.0, 34.0, 17.0, 4.0, brick, tar, lod,
         hip=4.0)
    # Pump-house row along the main west-east road.
    for i in range(6):
        m.block(-520.0 + i * 44.0, -150.0, 0.0, 12.0, 8.0, 5.5, brick)
        m.block(-520.0 + i * 44.0, -150.0, 5.5, 12.6, 8.6, 0.3, tar)
    for i, (cx, cy, h) in enumerate(((-46.0, 136.0, 31.0),
                                     (-46.0, 176.0, 35.0),
                                     (-2.0, 196.0, 40.0),
                                     (54.0, 160.0, 33.0),
                                     (96.0, 128.0, 29.0),
                                     (150.0, 176.0, 34.0),
                                     (-120.0, 120.0, 27.0),
                                     (210.0, 210.0, 30.0))):
        chimney(m, cx, cy, 0.0, 2.2 if i < 5 else 1.9, h, brick, brick_dark,
                lod)

    # ---- warehouses along the north-east edge -----------------------------
    for i in range(4):
        hall(m, 190.0 + i * 52.0, 330.0, 0.0, 24.0, 50.0, 9.0, 3.2,
             brick, tar, lod, hip=3.0)
    for i in range(2):
        hall(m, 250.0 + i * 60.0, 400.0, 0.0, 22.0, 48.0, 8.0, 3.0,
             brick, tar, lod, hip=3.0)
    for i in range(3):
        hall(m, -280.0 + i * 58.0, -350.0, 0.0, 24.0, 50.0, 8.0, 3.0,
             brick, tar, lod, hip=3.0)
    # Office/administration block and workshop row on the east side.
    hall(m, 510.0, 60.0, 0.0, 16.0, 60.0, 11.0, 2.6, brick, tar, lod,
         hip=2.6)
    for i in range(3):
        hall(m, 500.0 + i * 44.0, -40.0, 0.0, 20.0, 38.0, 8.0, 2.8,
             brick, tar, lod, hip=2.8)

    # ---- tank farms ------------------------------------------------------
    def farm(x0, y0, nx, ny, dx, dy, r, h, mat, burnt_cells=()):
        dyke(m, x0 - 30.0, y0 - 30.0, x0 + (nx - 1) * dx + 30.0,
             y0 + (ny - 1) * dy + 30.0, earth)
        for i in range(nx):
            for j in range(ny):
                is_burnt = (i, j) in burnt_cells
                tank(m, x0 + i * dx, y0 + j * dy, 0.0, r, h,
                     mat, burnt if is_burnt else steel_dark, concrete, lod,
                     burnt=is_burnt)

    # North crude farm (5 x 4 large tanks).
    farm(-390.0, 250.0, 5, 4, 52.0, 58.0, 17.0, 13.5, tank_grey)
    # South farm (5 x 4 medium tanks; two burnt after the 1944 raids).
    farm(-400.0, -400.0, 4, 4, 60.0, 60.0, 13.0, 10.5, tank_green,
         burnt_cells=((2, 2), (3, 2)))
    # East farm (4 x 4 very large crude tanks).
    farm(380.0, -260.0, 4, 3, 68.0, 74.0, 22.0, 15.0, tank_pale)
    # South-east farm (4 x 3).
    farm(180.0, -400.0, 3, 3, 60.0, 62.0, 15.0, 11.5, tank_grey)
    # Small additive/process tanks near the core.
    for tx, ty, tr in ((200.0, -66.0, 6.0), (218.0, -66.0, 6.0),
                       (200.0, -48.0, 6.0), (218.0, -48.0, 6.0),
                       (-330.0, -60.0, 8.0), (-330.0, -40.0, 8.0),
                       (-330.0, -20.0, 8.0), (-330.0, 0.0, 8.0)):
        tank(m, tx, ty, 0.0, tr, 8.0, tank_grey, steel_dark, concrete, lod)

    # Small process-tank cluster beside the core.
    for tx, ty in ((150.0, -150.0), (168.0, -150.0), (186.0, -150.0),
                   (150.0, -132.0), (168.0, -132.0)):
        tank(m, tx, ty, 0.0, 7.0, 8.5, tank_grey, steel_dark, concrete, lod)

    # ---- rail loading racks on the west side -----------------------------
    for yy in (-150.0, -100.0, -50.0):
        m.block(-470.0, yy, 0.0, 240.0, 3.0, 4.2, steel_dark)
        m.block(-470.0, yy, 4.2, 244.0, 7.0, 0.35, tar)
        for k in range(13):
            m.block(-580.0 + k * 17.0, yy, 0.0, 0.6, 0.6, 8.0, steel)
    # Tank cars standing on the loading tracks (silhouette only).
    for row, yy in enumerate((-150.0, -100.0, -50.0)):
        for k in range(4):
            if lod == 2 and k % 2:
                continue
            cx = -560.0 + k * 19.0
            cylinder(m, cx, yy, 1.0, 1.5, 8.0, tank_grey, (10, 8, 6)[lod])
    # Loading gantry and pump house.
    gable(m, -380.0, 30.0, 0.0, 16.0, 40.0, 7.0, 2.5, brick, tar, hip=2.5)


if __name__ == "__main__":
    export("astra-romana", SIZE, build, grade=(0.0, 0.0))
