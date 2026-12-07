"""Concordia Vega refinery, Ploiești — June 1944 (spec 0010, balkans-romania-1944).

The pinned Romania extract maps the successor works as way/560990911
(industrial=refinery, landuse=industrial, name "Rafinăria Rompetrol Vega
Ploiești"): 737,475 m2, oriented envelope 1,237.82 x 920.37 m at 328.8876 deg.
The site is the former **Concordia Vega** refinery: the Concordia company
absorbed Vega and Creditul Petrolifer in 1922, the merged works passed to
Petrofina and is today Rompetrol Vega (en.wikipedia "Vega Refinery";
financialintelligence.ru).  It was target **White II of Operation Tidal Wave**
(1 August 1943, the second most important target, attacked by the 93rd Bomb
Group; American Air Museum / IWM mission archive) and lost 40-60 % of its plant
in that raid (Rompetrol press release, 120 years, 2009).

State modelled: **June 1944, operational**, with five burnt tank shells and one
roofless shed as the visible residue of the 1943 raid and the April-May 1944
oil-campaign raids.  No source gives a June 1944 damage map; the plant was
rebuilt and operating, so this is the defensible default (the brief's own
instruction).

Round 2 (orchestrator review): the site now reads as a bombing target from
3-4 km.  Seven closed earth-bunded tank farms (2.8 m banks) hold 67 large
storage tanks (26-40 m diameter, the normal 1940s Ploiești size) over dark
oil-soaked yards; the process core stands on a dark soot plate with dense pipe
racks, boiler houses and a spray-cooling pond.  Tank shells are near-black
oil-stained steel (~0.06 linear), not pale grey.  The layout remains a
documented reconstruction, not a surveyed 1944 works plan.

The site falls ~7 m across the ring, while the game seats a landmark GLB on
one contact point.  `VEGA_DZ` is therefore a baked bilinear grid of
`europe-geodetic-1944/h1200` (the ~90 m Copernicus GLO-90 density the game's
GeodeticTerrain.HeightAt samples) in the model frame relative to the model
centre (170.3 m, the game's own base here), and every yard, bund, tank, hall
and rack is lifted to its own local ground.

The modern Rompetrol works are mapped in detail (335 generic building records
inside the ring), so `replace_generic = true` removes them and the authored
1944 ensemble replaces them.  The landuse ring is a site boundary, not a
building outline: a terrain-coloured slab buried 20 m below grade makes the
check_fit plan comparison honest (it never renders).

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
from refinery import (Terrain, chimney, column_stack, cooling_pond, cylinder,
                      disc, gable, hall, pipe_rack, site_sheet, tank,
                      tank_farm)

SIZE = (1237.815, 920.372)
BASE = -20.0

# Baked terrain from `europe-geodetic-1944/h1200` (the density the game's
# GeodeticTerrain.HeightAt samples: ~90 m Copernicus GLO-90 posts), model
# frame, relative to the model centre (170.3 m).  Bilinear; x from -720 to
# 720 m step 80, y from -480 to 480 m step 80.
VEGA_XS = [-720, -640, -560, -480, -400, -320, -240, -160, -80, 0, 80, 160,
           240, 320, 400, 480, 560, 640, 720]
VEGA_YS = [-480, -400, -320, -240, -160, -80, 0, 80, 160, 240, 320, 400, 480]
VEGA_DZ = [
    [-7.26, -6.82, -6.51, -6.17, -5.35, -5.11, -4.31, -3.19, -2.45, -3.23,
     -2.50, -2.08, -1.56, -1.30, -1.30, -1.17, -0.79, -0.66, -0.34],
    [-6.53, -6.30, -6.13, -5.31, -5.15, -4.31, -3.32, -2.49, -2.30, -2.16,
     -1.96, -1.58, -1.45, -2.20, -1.47, -0.69, -0.51, -0.55, -0.30],
    [-5.76, -5.77, -6.22, -5.41, -4.62, -3.59, -2.33, -1.41, -1.44, -1.47,
     -1.08, -0.65, -0.53, -1.13, -1.07, -0.40, 0.32, 0.45, -0.17],
    [-3.53, -3.85, -5.08, -4.99, -4.33, -2.78, -0.75, -1.24, -2.48, -1.43,
     0.02, 0.70, 2.50, 0.39, -0.30, -0.15, -0.04, -0.24, 0.47],
    [-2.18, -1.34, -2.80, -3.53, -2.88, -0.28, 3.47, -0.29, -0.77, 0.34,
     1.27, 0.70, 0.60, -0.02, -0.50, -0.84, -0.30, 0.50, 0.85],
    [-1.44, -1.97, -2.10, -2.54, -1.63, 1.43, 0.81, -0.14, -0.08, 0.62, 0.00,
     -0.30, -0.30, -0.10, -0.12, -1.23, -0.43, 0.49, 1.37],
    [-1.52, -1.04, -1.76, -1.89, -0.57, -0.29, 0.34, -0.54, -0.83, -0.01,
     0.60, 0.25, 0.03, -0.15, -0.20, -1.22, -0.50, 0.59, 1.36],
    [-3.30, -2.71, -2.08, -1.45, -1.24, 0.42, 0.43, 0.44, 1.46, 1.51, 1.60,
     1.41, 1.19, 1.46, 0.58, 0.64, 0.00, -0.08, 0.38],
    [-3.21, -2.58, -2.04, -1.25, -0.51, 0.75, 1.00, 0.88, 1.01, 0.70, 0.70,
     0.70, 0.90, 1.03, -0.15, -0.17, -0.13, 0.27, 0.49],
    [-2.61, -1.46, -2.28, -2.30, -1.24, 0.11, 0.70, 0.61, -0.19, 0.46, 0.70,
     0.70, 0.70, 0.70, 1.33, 0.67, 0.36, 0.70, 0.70],
    [-2.36, -1.14, -1.36, -1.33, -0.51, -0.13, 0.12, 0.69, 0.61, 0.58, 0.70,
     0.70, 0.70, 0.74, 0.95, 1.14, 1.10, -0.10, 0.50],
    [-4.67, -3.00, -2.54, -1.74, -1.10, -0.57, -0.29, -0.30, -0.30, -0.04,
     0.25, 0.70, 0.70, 1.23, 1.49, 1.70, 1.68, 1.62, 1.75],
    [-6.95, -6.38, -4.76, -3.81, -2.75, -0.98, -0.39, -0.61, -0.64, -0.30,
     -0.27, -0.23, 0.33, 0.55, 1.01, 1.70, 1.70, 2.41, 2.19],
]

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
    tz = Terrain(VEGA_XS, VEGA_YS, VEGA_DZ)

    # Linear albedos calibrated for the game's noon sun (round 2); the tank
    # shells sit near 0.06 linear so the in-game capture reads the dark
    # oil-stained steel of the period photographs.
    brick = material("brick", (0.085, 0.038, 0.028), 0.92)
    brick_dark = material("brick_dark", (0.05, 0.025, 0.018), 0.95)
    steel = material("steel", (0.075, 0.078, 0.082), 0.62, 0.25)
    steel_dark = material("steel_dark", (0.038, 0.040, 0.043), 0.72, 0.2)
    tank_oil = material("tank_oil", (0.052, 0.054, 0.053), 0.74, 0.15)
    tank_oil2 = material("tank_oil2", (0.075, 0.070, 0.062), 0.72, 0.15)
    concrete = material("concrete", (0.105, 0.100, 0.092), 0.95)
    earth = material("dyke_earth", (0.075, 0.065, 0.050), 1.0)
    soot = material("soot_yard", (0.034, 0.032, 0.029), 1.0)
    tar = material("tar_roof", (0.030, 0.030, 0.031), 0.9)
    burnt = material("burnt", (0.018, 0.016, 0.014), 1.0)
    ground = material("site_ground", (0.14, 0.135, 0.110), 1.0)
    road = material("site_road", (0.075, 0.072, 0.064), 1.0)
    water = material("cooling_water", (0.020, 0.034, 0.040), 0.45, 0.0)

    # Hidden plan slab over the mapped landuse ring (20 m below grade).
    m.prism([(x, y, BASE) for x, y in RING],
            [(x, y, BASE + 6.0) for x, y in RING], ground)

    # ---- dark works ground over the whole site ----------------------------
    site_sheet(m, RING, tz, soot, lod=lod)

    # ---- internal roads (thin, dark, following the ground) ----------------
    for a, b in (((-520.0, 220.0), (520.0, 220.0)),
                 ((-420.0, -120.0), (330.0, -120.0)),
                 ((-120.0, -300.0), (-60.0, 430.0)),
                 ((250.0, -260.0), (300.0, 440.0))):
        m.beam((a[0], a[1], 0.14 + tz(*a)), (b[0], b[1], 0.14 + tz(*b)),
               6.5, road, depth=0.1)

    # ---- process core: two distillation batteries -------------------------
    for bx, by in ((-140.0, -40.0), (20.0, -40.0)):
        for i in range(4):
            x = bx + i * 28.0
            z = tz(x, by)
            m.block(x, by, z, 25.0, 15.0, 4.5, steel_dark)
            m.block(x, by, z + 4.5, 22.0, 12.0, 0.5, steel)
            column_stack(m, x - 7.0, by, z + 5.0, 2.3, 25.0, steel,
                         steel_dark, lod)
            column_stack(m, x + 4.0, by, z + 5.0, 1.7, 21.0, tank_oil2,
                         steel_dark, lod)
            if lod == 0:
                m.beam((x - 12.0, by - 4.5, z + 10.5),
                       (x + 11.0, by - 4.5, z + 10.5),
                       2.8, steel, sides=8)
    for px0, py0, px1, py1, pz in (
            (-180.0, 40.0, 220.0, 40.0, 5.0),
            (-180.0, 62.0, 220.0, 62.0, 4.5),
            (-200.0, -100.0, -200.0, 200.0, 5.0),
            (220.0, -100.0, 220.0, 240.0, 5.0),
            (0.0, 62.0, 0.0, 250.0, 4.8),
            (0.0, -100.0, 0.0, -180.0, 4.5),
            (-200.0, -100.0, 220.0, -100.0, 4.2),
            (220.0, -100.0, 340.0, -100.0, 4.6)):
        pipe_rack(m, px0, py0, px1, py1, pz, steel, steel_dark, lod, tz,
                  pipes=3 if lod < 2 else 2)

    # Cracking unit and cat cracker.
    for cx, cy, r, h in ((-60.0, 10.0, 3.4, 31.0), (-32.0, 10.0, 2.9, 26.0)):
        z = tz(cx, cy)
        cylinder(m, cx, cy, z, r * 1.25, 2.5, concrete, 10)
        cylinder(m, cx, cy, z + 2.5, r, h, steel, (14, 10, 8)[lod])
        for f in (0.45, 0.78):
            disc(m, cx, cy, z + 2.5 + h * f, r + 0.6, steel_dark, 8)
        if lod == 0:
            m.beam((cx, cy, z + 2.5 + h * 0.6),
                   (cx, cy + 20.0, z + 2.5 + h * 0.6),
                   0.5, steel_dark, sides=6)
    z = tz(120.0, -14.0)
    cylinder(m, 120.0, -14.0, z, 4.8, 35.0, tank_oil2, (16, 10, 8)[lod])
    cylinder(m, 120.0, -14.0, z, 1.3, 27.0, steel_dark, 8)
    cylinder(m, 150.0, 6.0, tz(150.0, 6.0), 3.0, 24.0, tank_oil,
             (14, 10, 8)[lod])
    # Older cracking battery on the west side of the core.
    for i, (cx, cy) in enumerate(((-230.0, 120.0), (-230.0, 148.0))):
        z = tz(cx, cy)
        cylinder(m, cx, cy, z, 2.4, 26.0 - i * 3.0, steel, (14, 10, 8)[lod])
        disc(m, cx, cy, z + 26.0 - i * 3.0, 3.0, steel_dark, 10)
    # Gas holder beside the core.
    z = tz(230.0, 160.0)
    cylinder(m, 230.0, 160.0, z, 2.0, 11.0, steel_dark, (10, 8, 6)[lod])
    cylinder(m, 230.0, 160.0, z + 11.0, 9.0, 11.0, tank_oil2,
             (16, 10, 8)[lod])
    cylinder(m, 230.0, 160.0, z + 22.0, 2.6, 2.0, steel_dark, (10, 8, 6)[lod])

    # ---- boiler house, chimneys, workshops -------------------------------
    for hx, hy, hw, hl, hh, hr, wall, hip in (
            (-280.0, 190.0, 34.0, 50.0, 12.0, 4.2, brick, 4.0),
            (-150.0, 160.0, 26.0, 40.0, 10.0, 3.4, brick, 3.0),
            (100.0, -160.0, 30.0, 46.0, 10.0, 3.6, brick, 3.6),
            (20.0, 200.0, 40.0, 30.0, 12.0, 3.6, brick_dark, 3.6)):
        hall(m, hx, hy, tz(hx, hy), hw, hl, hh, hr, wall, tar, lod, hip=hip)
    for i in range(3):
        hx, hy = 180.0 + i * 48.0, -150.0
        hall(m, hx, hy, tz(hx, hy), 20.0, 38.0, 8.0, 2.8, brick, tar, lod,
             hip=2.8)
    for i, (cx, cy, h) in enumerate(((-310.0, 160.0, 30.0),
                                     (-310.0, 196.0, 34.0),
                                     (-252.0, 206.0, 37.0),
                                     (-170.0, 178.0, 29.0),
                                     (-96.0, 156.0, 31.0),
                                     (60.0, 190.0, 28.0),
                                     (300.0, 150.0, 27.0))):
        chimney(m, cx, cy, tz(cx, cy), 2.0 if i < 5 else 1.8, h, brick,
                brick_dark, lod)

    # Spray-cooling pond on the north-east side.
    cooling_pond(m, 420.0, 180.0, 100.0, 56.0, tz, water, concrete, soot, lod)

    # Warehouses along the north and east edges.
    for i in range(4):
        hx, hy = 140.0 + i * 54.0, 400.0
        hall(m, hx, hy, tz(hx, hy), 24.0, 48.0, 8.5, 3.0, brick, tar, lod,
             hip=3.0)
    for i in range(3):
        hx, hy = 420.0, 120.0 - i * 50.0
        hall(m, hx, hy, tz(hx, hy), 22.0, 44.0, 8.0, 3.0, brick, tar, lod,
             hip=3.0)
    for i in range(4):
        hx, hy = -470.0 + i * 52.0, 260.0
        hall(m, hx, hy, tz(hx, hy), 22.0, 46.0, 8.0, 3.0, brick, tar, lod,
             hip=3.0)
    for i in range(3):
        hx, hy = 320.0, 40.0 + i * 46.0
        hall(m, hx, hy, tz(hx, hy), 20.0, 38.0, 8.5, 2.8, brick, tar, lod,
             hip=2.8)
    # Roofless shed (a Tidal Wave scar).
    z = tz(-430.0, 230.0)
    m.block(-430.0, 230.0, z, 40.0, 20.0, 7.0, brick_dark)
    if lod == 0:
        for k in range(5):
            m.beam((-448.0 + k * 9.0, 220.0, z + 7.0),
                   (-448.0 + k * 9.0, 240.0, z + 7.0),
                   0.3, steel_dark, sides=4)

    # ---- tank farms -------------------------------------------------------
    # Seven closed bunched farms; 67 tanks of 26-40 m diameter over dark yards.
    tank_farm(m, -400.0, 300.0, 4, 3, 56.0, 60.0, 19.0, 14.0, tank_oil, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False,
              steel2=tank_oil2)
    tank_farm(m, -40.0, 300.0, 4, 3, 56.0, 60.0, 19.0, 14.5, tank_oil2, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False)
    tank_farm(m, 330.0, 300.0, 3, 3, 52.0, 56.0, 17.0, 13.0, tank_oil, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False)
    tank_farm(m, 350.0, 60.0, 3, 3, 54.0, 58.0, 18.0, 13.0, tank_oil2, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False)
    tank_farm(m, -200.0, -240.0, 4, 3, 52.0, 56.0, 17.0, 12.5, tank_oil, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False,
              burnt=((1, 1), (2, 1)))
    tank_farm(m, 120.0, -240.0, 3, 3, 52.0, 56.0, 16.0, 12.0, tank_oil2, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False,
              burnt=((0, 2), (2, 0)))
    tank_farm(m, -150.0, -390.0, 2, 2, 52.0, 56.0, 13.0, 10.0, tank_oil, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False,
              burnt=((0, 0),))

    for tx, ty, tr in ((-430.0, 40.0, 7.0), (-430.0, 60.0, 7.0),
                       (-430.0, 80.0, 7.0), (470.0, -20.0, 7.0),
                       (470.0, -40.0, 7.0), (-300.0, -60.0, 6.0)):
        tank(m, tx, ty, tz(tx, ty), tr, 8.0, tank_oil, steel_dark, concrete,
             lod)

    # ---- rail loading racks on the west side -----------------------------
    for yy in (100.0, 140.0):
        m.beam((-530.0, yy, 4.2 + tz(-530.0, yy)),
               (230.0, yy, 4.2 + tz(230.0, yy)), 3.0, steel_dark, depth=3.0)
        m.beam((-532.0, yy, 4.4 + tz(-532.0, yy)),
               (232.0, yy, 4.4 + tz(232.0, yy)), 7.0, tar, depth=0.35)
        for k in range(8):
            px = -515.0 + k * 18.0
            m.block(px, yy, tz(px, yy), 0.6, 0.6, 8.0, steel)
    for row, yy in enumerate((100.0, 140.0)):
        for k in range(6):
            cx = -505.0 + k * 17.0
            cylinder(m, cx, yy, tz(cx, yy) + 1.0, 1.4, 8.0, tank_oil,
                     (10, 8, 6)[lod])
    gable(m, -430.0, -170.0, tz(-430.0, -170.0), 15.0, 34.0, 7.0, 2.5,
          brick, tar, hip=2.5)


if __name__ == "__main__":
    export("concordia-vega", SIZE, build, grade=(0.0, 0.0))
