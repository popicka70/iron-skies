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

State modelled: **June 1944, operational**, with six burnt tank shells in the
south farms.  No source gives a June 1944 damage map; the raids of 5 April and
May 1944 damaged the Astra group and the plant was repeatedly repaired, so an
operating plant with local burnt tanks is the defensible default (the brief's
own instruction).

Round 2 (orchestrator review): the site is laid out to read as a bombing target
from 3-4 km.  Six closed earth-bunded tank farms (2.8 m banks, 3.4 m crests)
hold 71 large storage tanks (26-40 m diameter, the normal 1940s Ploiești size)
over dark oil-soaked yards - about 22 % of the mapped site; the process core
stands on a dark soot plate with dense pipe racks, boiler/pump houses and a
spray-cooling pond.  Tanks are near-black oil-stained steel (~0.06 linear),
not pale grey.  The layout remains a documented reconstruction, not a surveyed
1944 works plan.

The site falls ~6 m from north-east to south-west (the game samples 143.8-154.0
m over the ring), while it seats a landmark GLB on one contact point.
`ASTRA_DZ` is therefore a baked bilinear grid of `europe-geodetic-1944/h1200`
(the ~90 m Copernicus GLO-90 density the game's GeodeticTerrain.HeightAt
samples) in the model frame, relative to the model centre (150.0 m, the game's
own base here): every yard, bund, tank, hall, stack and rack is lifted to its
own local ground, so nothing is buried at the high end or floating at the low
end.

The refinery is a dispersed ensemble, so the OSM landuse ring is a site
boundary, not a building outline.  The model therefore carries a
terrain-coloured plan slab buried 20 m below grade over the mapped site (the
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
from refinery import (Terrain, chimney, column_stack, cooling_pond, cylinder,
                      disc, gable, hall, pipe_rack, site_sheet, tank,
                      tank_farm)

SIZE = (1441.932, 942.735)
BASE = -20.0

# Baked terrain from `europe-geodetic-1944/h1200` (the density the game's
# GeodeticTerrain.HeightAt samples: ~90 m Copernicus GLO-90 posts), model
# frame, relative to the model centre (150.0 m).  Bilinear; x from -720 to
# 720 m step 80, y from -480 to 480 m step 80.
ASTRA_XS = [-720, -640, -560, -480, -400, -320, -240, -160, -80, 0, 80, 160,
            240, 320, 400, 480, 560, 640, 720]
ASTRA_YS = [-480, -400, -320, -240, -160, -80, 0, 80, 160, 240, 320, 400, 480]
ASTRA_DZ = [
    [-1.94, -1.99, -1.02, -1.03, -2.52, -2.30, -2.00, -2.47, -1.15, -0.24,
     -1.90, -3.21, -2.97, -2.46, -3.33, -4.18, -4.33, -2.53, -4.73],
    [-1.92, -1.22, -2.00, -2.00, -2.13, -2.15, -2.00, -2.00, -0.11, 2.00,
     0.52, -1.38, -2.06, -2.02, -2.21, -3.06, -4.17, -6.08, -6.22],
    [-1.39, -1.15, -1.75, -1.94, -1.98, -1.99, -1.31, -1.98, -0.81, 1.17,
     0.75, 0.44, -0.65, -1.38, -1.27, -1.94, -3.01, -5.67, -5.03],
    [-0.91, -0.77, -0.94, -0.77, -1.48, -1.38, -0.98, -1.17, -1.00, 0.57,
     1.18, 2.00, -0.30, -0.90, -0.50, -0.83, -2.33, -3.81, -3.60],
    [-0.02, 0.00, -0.23, 0.94, -0.20, -0.03, -0.47, -0.43, -0.68, 0.97, 1.33,
     1.31, 0.02, -0.92, -0.28, -0.87, -2.92, -4.00, -3.63],
    [0.45, 0.00, 0.63, 1.44, 0.13, 0.00, -0.83, -0.06, -0.54, -0.28, -0.56,
     0.00, 0.00, -0.14, -0.81, -1.00, -2.95, -4.05, -4.67],
    [0.88, 0.46, 0.04, 0.76, 1.00, 0.63, 0.14, 0.22, -0.19, -0.01, -0.90,
     0.06, -0.34, -0.58, -0.90, -1.04, -2.58, -3.88, -4.16],
    [1.14, 1.00, 1.35, 1.96, 2.47, 1.28, 0.86, 1.33, 1.50, 0.72, -0.13, 0.71,
     -0.76, -0.64, 0.06, -1.17, -2.53, -3.47, -3.43],
    [1.48, 1.20, 2.14, 2.15, 2.06, 2.00, 1.04, 2.29, 1.98, 1.99, 1.39, 1.14,
     0.34, -0.05, 0.40, -0.80, -1.95, -2.03, -2.70],
    [1.95, 1.98, 2.64, 2.56, 2.00, 2.00, 1.29, 1.89, 2.57, 3.84, 3.08, 1.49,
     0.92, 0.30, -0.28, 0.06, -1.35, -2.00, -2.09],
    [2.00, 2.69, 3.98, 2.93, 2.39, 2.00, 1.63, 1.12, 1.59, 2.23, 3.44, 1.64,
     1.43, 1.00, 0.92, 1.38, -0.31, -1.15, -2.39],
    [2.29, 2.27, 2.38, 2.74, 2.96, 2.53, 1.99, 1.88, 1.05, 1.49, 1.77, 2.02,
     1.79, 1.19, 1.00, 0.27, -0.18, -0.86, -1.43],
    [3.79, 2.76, 2.19, 1.62, 2.53, 2.67, 1.63, 1.24, 0.99, 1.22, 0.03, -0.02,
     1.02, 0.55, 0.06, -0.56, -0.96, -1.07, -0.92],
]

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
    tz = Terrain(ASTRA_XS, ASTRA_YS, ASTRA_DZ)

    # Linear albedos calibrated for the game's noon sun.  The tank shells sit
    # near 0.06 linear (~0.27 sRGB) to read the oil-stained steel of the 1943
    # photographs; everything else is likewise two to three times darker than
    # the near-white round-1 palette.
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
    lo = [(x, y, BASE) for x, y in RING]
    hi = [(x, y, BASE + 6.0) for x, y in RING]
    m.prism(lo, hi, ground)

    # ---- dark works ground over the whole site ----------------------------
    site_sheet(m, RING, tz, soot, lod=lod)

    # ---- internal roads (thin, dark, following the ground) ----------------
    for a, b in (((-440.0, 210.0), (470.0, 210.0)),
                 ((-120.0, -180.0), (560.0, -180.0)),
                 ((-40.0, -420.0), (-20.0, 430.0)),
                 ((330.0, -420.0), (350.0, 420.0)),
                 ((-400.0, -90.0), (480.0, -110.0))):
        m.beam((a[0], a[1], 0.14 + tz(*a)), (b[0], b[1], 0.14 + tz(*b)),
               7.0, road, depth=0.1)

    # ---- process core: three distillation batteries -----------------------
    for bx, by in ((-170.0, -60.0), (10.0, -60.0), (-120.0, 130.0)):
        for i in range(5):
            x = bx + i * 30.0
            z = tz(x, by)
            m.block(x, by, z, 27.0, 16.0, 4.5, steel_dark)
            m.block(x, by, z + 4.5, 24.0, 13.0, 0.5, steel)
            column_stack(m, x - 8.0, by, z + 5.0, 2.5, 26.0, steel,
                         steel_dark, lod)
            column_stack(m, x + 4.0, by, z + 5.0, 1.9, 22.0, tank_oil2,
                         steel_dark, lod)
            if lod == 0:
                m.beam((x - 14.0, by - 5.0, z + 11.0),
                       (x + 12.0, by - 5.0, z + 11.0),
                       3.2, steel, sides=8)
                m.beam((x - 14.0, by + 5.0, z + 8.0),
                       (x + 12.0, by + 5.0, z + 8.0),
                       2.4, steel_dark, sides=8)

    # Pipe racks linking the batteries, cracking unit and tank farms.
    for px0, py0, px1, py1, pz in (
            (-200.0, 62.0, 260.0, 62.0, 5.2),
            (-200.0, 84.0, 260.0, 84.0, 4.6),
            (-230.0, 104.0, 120.0, 104.0, 4.8),
            (-260.0, -120.0, -260.0, 190.0, 5.0),
            (-260.0, -120.0, 300.0, -120.0, 4.2),
            (300.0, -100.0, 300.0, 240.0, 5.0),
            (120.0, 62.0, 120.0, 240.0, 4.6),
            (-40.0, 240.0, 400.0, 240.0, 5.4),
            (60.0, -120.0, 60.0, -220.0, 4.4),
            (300.0, -120.0, 520.0, -120.0, 4.8)):
        pipe_rack(m, px0, py0, px1, py1, pz, steel, steel_dark, lod, tz,
                  pipes=3 if lod < 2 else 2)

    # Cracking unit: tall vessels, a reactor drum and transfer lines.
    for cx, cy, r, h in ((252.0, 4.0, 3.6, 34.0), (282.0, 4.0, 3.2, 29.0),
                         (308.0, 4.0, 2.6, 24.0)):
        z = tz(cx, cy)
        cylinder(m, cx, cy, z, r * 1.25, 3.0, concrete, 12)
        cylinder(m, cx, cy, z + 3.0, r, h, steel, (14, 10, 8)[lod])
        for f in (0.42, 0.68):
            disc(m, cx, cy, z + 3.0 + h * f, r + 0.7, steel_dark, 12)
        if lod == 0:
            m.beam((cx, cy, z + 3.0 + h * 0.55),
                   (cx, cy + 24.0, z + 3.0 + h * 0.55),
                   0.55, steel_dark, sides=6)
            m.beam((cx, cy + 26.0, z + 3.0 + h * 0.55),
                   (cx, cy + 26.0, z + 3.0 + h * 0.2), 0.5, steel_dark,
                   sides=6)
    z = tz(230.0, -32.0)
    cylinder(m, 230.0, -32.0, z, 7.0, 20.0, tank_oil2, (16, 10, 8)[lod])
    disc(m, 230.0, -32.0, z + 20.0, 7.3, steel_dark, 16)
    # Cat cracker tower with a side riser and a second regenerator.
    z = tz(352.0, -12.0)
    cylinder(m, 352.0, -12.0, z, 5.2, 38.0, tank_oil2, (16, 10, 8)[lod])
    cylinder(m, 352.0, -12.0, z, 1.4, 30.0, steel_dark, 8)
    cylinder(m, 372.0, 8.0, tz(372.0, 8.0), 3.2, 26.0, tank_oil,
             (16, 10, 8)[lod])
    gable(m, 352.0, 34.0, tz(352.0, 34.0), 20.0, 28.0, 12.0, 3.0, brick, tar,
          hip=3.0)
    # Older cracking battery in the west core.
    for i, (cx, cy) in enumerate(((-300.0, 120.0), (-300.0, 148.0))):
        z = tz(cx, cy)
        cylinder(m, cx, cy, z, 2.4, 26.0 - i * 3.0, steel, (14, 10, 8)[lod])
        disc(m, cx, cy, z + 26.0 - i * 3.0, 3.0, steel_dark, 10)

    # Gas holder and a gasometer drum beside the core.
    z = tz(150.0, 210.0)
    cylinder(m, 150.0, 210.0, z, 2.2, 12.0, steel_dark, (10, 8, 6)[lod])
    cylinder(m, 150.0, 210.0, z + 12.0, 10.0, 12.0, tank_oil2,
             (16, 10, 8)[lod])
    cylinder(m, 150.0, 210.0, z + 24.0, 3.0, 2.0, steel_dark, (10, 8, 6)[lod])

    # ---- boiler houses, pump houses, chimneys -----------------------------
    for hx, hy, hw, hl, hh, hr, wall, hip in (
            (-18.0, 178.0, 34.0, 56.0, 12.0, 4.5, brick, 4.0),
            (120.0, 170.0, 26.0, 44.0, 10.0, 3.5, brick, 3.0),
            (-140.0, 260.0, 60.0, 34.0, 17.0, 4.0, brick_dark, 4.0),
            (40.0, 300.0, 40.0, 30.0, 12.0, 3.6, brick, 3.6)):
        hall(m, hx, hy, tz(hx, hy), hw, hl, hh, hr, wall, tar, lod, hip=hip)
    # Pump-house row along the main west-east road.
    for i in range(8):
        px = -430.0 + i * 40.0
        z = tz(px, -150.0)
        m.block(px, -150.0, z, 14.0, 10.0, 6.0, brick)
        m.block(px, -150.0, z + 6.0, 14.6, 10.6, 0.3, tar)
    for i, (cx, cy, h) in enumerate(((-46.0, 156.0, 31.0),
                                     (-46.0, 196.0, 35.0),
                                     (-2.0, 216.0, 40.0),
                                     (54.0, 180.0, 33.0),
                                     (96.0, 148.0, 29.0),
                                     (150.0, 196.0, 34.0),
                                     (-140.0, 140.0, 27.0),
                                     (230.0, 230.0, 30.0),
                                     (-330.0, 210.0, 26.0),
                                     (400.0, 180.0, 28.0))):
        chimney(m, cx, cy, tz(cx, cy), 2.2 if i < 5 else 1.9, h, brick,
                brick_dark, lod)

    # Spray-cooling pond on the east side of the core.
    cooling_pond(m, 330.0, 130.0, 110.0, 60.0, tz, water, concrete, soot, lod)

    # ---- warehouses and workshops ------------------------------------------
    for i in range(4):
        hx, hy = 190.0 + i * 52.0, 350.0
        hall(m, hx, hy, tz(hx, hy), 24.0, 50.0, 9.0, 3.2, brick, tar, lod,
             hip=3.0)
    for i in range(2):
        hx, hy = 250.0 + i * 60.0, 410.0
        hall(m, hx, hy, tz(hx, hy), 22.0, 48.0, 8.0, 3.0, brick, tar, lod,
             hip=3.0)
    for i in range(3):
        hx, hy = -300.0 + i * 58.0, -400.0
        hall(m, hx, hy, tz(hx, hy), 24.0, 50.0, 8.0, 3.0, brick, tar, lod,
             hip=3.0)
    hall(m, 520.0, 60.0, tz(520.0, 60.0), 16.0, 60.0, 11.0, 2.6, brick, tar,
         lod, hip=2.6)
    for i in range(3):
        hx, hy = 500.0 + i * 44.0, -40.0
        hall(m, hx, hy, tz(hx, hy), 20.0, 38.0, 8.0, 2.8, brick, tar, lod,
             hip=2.8)

    # ---- tank farms -------------------------------------------------------
    # Six closed bunched farms; 71 tanks of 26-40 m diameter over dark yards.
    tank_farm(m, -400.0, 270.0, 5, 4, 52.0, 56.0, 19.0, 14.0, tank_oil, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False,
              steel2=tank_oil2)
    tank_farm(m, -110.0, 270.0, 4, 3, 56.0, 60.0, 20.0, 14.5, tank_oil, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False)
    tank_farm(m, 185.0, 275.0, 3, 3, 50.0, 54.0, 17.0, 13.0, tank_oil2, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False)
    tank_farm(m, -60.0, -390.0, 4, 3, 50.0, 54.0, 16.0, 12.0, tank_oil, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False,
              burnt=((1, 1), (2, 1)))
    tank_farm(m, 240.0, -390.0, 4, 3, 54.0, 58.0, 18.0, 13.0, tank_oil2,
              lod, tz, dark=steel_dark, concrete=concrete, earth=earth,
              soot=soot, sheet=False, burnt=((0, 2), (3, 0)))
    tank_farm(m, 520.0, -390.0, 2, 3, 50.0, 56.0, 15.0, 11.5, tank_oil, lod,
              tz, dark=steel_dark, concrete=concrete, earth=earth, soot=soot, sheet=False,
              burnt=((1, 1),))

    # Small additive/process tanks near the core (gone at LOD2: sub-pixel).
    for tx, ty, tr in (() if lod == 2 else ((200.0, -90.0, 6.0), (218.0, -90.0, 6.0),
                       (200.0, -72.0, 6.0), (218.0, -72.0, 6.0),
                       (-330.0, -60.0, 8.0), (-330.0, -40.0, 8.0),
                       (-330.0, -20.0, 8.0), (-330.0, 0.0, 8.0),
                       (150.0, -150.0, 7.0), (168.0, -150.0, 7.0),
                       (186.0, -150.0, 7.0), (150.0, -132.0, 7.0),
                       (168.0, -132.0, 7.0), (-250.0, 250.0, 7.5),
                       (-250.0, 268.0, 7.5), (430.0, -60.0, 7.0))):
        tank(m, tx, ty, tz(tx, ty), tr, 8.5, tank_oil, steel_dark, concrete,
             lod)

    # ---- rail loading racks on the west side -----------------------------
    for yy in (-150.0, -100.0, -50.0):
        m.beam((-590.0, yy, 4.2 + tz(-590.0, yy)),
               (350.0, yy, 4.2 + tz(350.0, yy)), 3.0, steel_dark, depth=3.0)
        m.beam((-592.0, yy, 4.4 + tz(-592.0, yy)),
               (352.0, yy, 4.4 + tz(352.0, yy)), 7.0, tar, depth=0.35)
        for k in range(13):
            px = -580.0 + k * 17.0
            m.block(px, yy, tz(px, yy), 0.6, 0.6, 8.0, steel)
    # Tank cars standing on the loading tracks (silhouette only).
    for row, yy in enumerate(() if lod == 2 else (-150.0, -100.0, -50.0)):
        for k in range(6):
            cx = -560.0 + k * 16.0
            cylinder(m, cx, yy, tz(cx, yy) + 1.0, 1.5, 8.0, tank_oil,
                     (10, 8, 6)[lod])
    # Loading gantry and pump house.
    gable(m, -380.0, 30.0, tz(-380.0, 30.0), 16.0, 40.0, 7.0, 2.5, brick,
          tar, hip=2.5)


if __name__ == "__main__":
    export("astra-romana", SIZE, build, grade=(0.0, 0.0))
