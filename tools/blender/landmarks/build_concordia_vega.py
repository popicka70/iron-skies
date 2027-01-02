"""Concordia Vega refinery, Ploiești — June 1944 (spec 0010 / 0212, balkans-romania-1944).

Pinned Romania OSM extract way/560990911 ("Rafinăria Rompetrol Vega Ploiești"):
737,475 m2, oriented envelope 1,237.82 x 920.37 m at 328.8876 deg.  Target
White II of Operation Tidal Wave (1 Aug 1943, 93rd BG) and repeatedly bombed by
the 15th AF through spring-summer 1944.

State modelled: **June 1944, operational**, with five wrecked/burnt tank shells
and one roofless bombed shed preserving visible Tidal Wave / spring 1944 scars.

Round 3 (Spec 0212 photo-grounded overhaul):
- Replaces the flat hovering near-black slab with a sloped-skirt gravel works
  pad, dark oil-soaked yards, elevated concrete avenues, and horizontal rail
  tank-car sidings.
- Eliminates all Round-2 ring overflows and tank/warehouse overlaps: all 77
  conical-roofed 20-sided storage tanks across 6 earth-bunded farms, process
  batteries, cracking towers, cooling pond, timber cooling bank, gasometer,
  sawtooth compressor house, and 7 banded brick stacks sit strictly inside RING.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 328.8876 deg.  Original geometry, colour-only PBR, ADR-0015.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 4 --python-exit-code 1 \
      --python tools/blender/landmarks/build_concordia_vega.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export
from refinery import (
    Terrain, bitumen_lagoon, chimney, coal_stockpile, cooling_pond,
    cracker_unit, distillation_battery, gasometer, hall, palette, pipe_rack,
    rail_siding, road_strip, sawtooth_hall, tank, tank_farm,
    timber_cooling_bank, yard,
)

SIZE = (1237.815, 920.372)
BASE = -20.0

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
    pal = palette()

    # Buried plan slab for honest check_fit.py IoU.
    m.prism([(x, y, BASE) for x, y in RING],
            [(x, y, BASE + 6.0) for x, y in RING], pal["ground_slab"])

    # Localized compacted-gravel workyard strictly around the boiler/process halls
    # (real textured terrain shows naturally between the bunded tank farms).
    yard(m, -90.0, 178.0, 480.0, 118.0, tz, pal["pad_gravel"], lod=lod,
         skirt_mat=pal["skirt_earth"])
    coal_stockpile(m, -198.0, 198.0, 46.0, 30.0, 7.0, tz, pal, lod)

    # Internal concrete works avenues with sloped shoulders draping over terrain.
    for a, b in (
        ((-505.0, 245.0), (520.0, 245.0)),
        ((-395.0, -76.0), (205.0, -76.0)),
        ((-235.0, -295.0), (-235.0, 442.0)),
        ((150.0, -245.0), (150.0, 442.0)),
    ):
        road_strip(m, a, b, 8.5, tz, pal["road"], lod=lod,
                   shoulder_mat=pal["skirt_earth"])

    # ---- Process core (strictly inside RING) -------------------------------
    distillation_battery(m, -195.0, -8.0, 4, 30.0, tz, pal, lod, tall=27.0)
    distillation_battery(m, -20.0, -8.0, 4, 30.0, tz, pal, lod, tall=25.0)
    cracker_unit(m, 128.0, 48.0, tz, pal, lod, scale=0.92)

    gasometer(m, 208.0, 178.0, tz, 14.5, 25.0, pal, lod)
    timber_cooling_bank(m, -335.0, 175.0, 17.0, 56.0, 12.5, tz, pal, lod)
    cooling_pond(m, -412.0, 62.0, 84.0, 48.0, tz, pal, lod)

    # Boiler houses, compressor hall, bombed Tidal Wave shed & 7 banded stacks.
    hall(m, -262.0, 188.0, tz(-262.0, 188.0), 32.0, 48.0, 12.0, 4.0, pal, lod)
    hall(m, -135.0, 182.0, tz(-135.0, 182.0), 28.0, 42.0, 10.5, 3.4, pal, lod)
    sawtooth_hall(m, 22.0, 188.0, 68.0, 34.0, 11.5, 5, tz, pal, lod)
    # Roofless bomb-gutted warehouse shed (Tidal Wave / spring 1944 scar).
    hall(m, -445.0, 196.0, tz(-445.0, 196.0), 42.0, 24.0, 9.0, 2.8, pal, lod,
         bombed=True)
    # South service workshops tucked cleanly beside the south avenue.
    for i in range(3):
        px = -315.0 + i * 48.0
        hall(m, px, -55.0, tz(px, -55.0), 22.0, 34.0, 8.5, 2.8, pal, lod)

    for cx, cy, r, h in (
        (-295.0, 162.0, 2.2, 34.0), (-295.0, 198.0, 2.3, 38.0),
        (-236.0, 212.0, 2.4, 41.0), (-168.0, 188.0, 2.1, 33.0),
        (-92.0, 166.0, 2.2, 36.0), (78.0, 196.0, 2.0, 32.0),
        (175.0, 112.0, 1.9, 30.0),
    ):
        chimney(m, cx, cy, tz(cx, cy), r, h, pal, lod)

    # Elevated pipe bridges connecting core, farms & rail loading tracks.
    for x0, y0, x1, y1, h in (
        (-255.0, 58.0, 245.0, 58.0, 5.8),
        (-255.0, 74.0, 245.0, 74.0, 5.0),
        (-255.0, -64.0, 195.0, -64.0, 5.2),
        (-210.0, -110.0, -210.0, 260.0, 5.4),
        (140.0, -110.0, 140.0, 260.0, 5.6),
        (-260.0, 232.0, 420.0, 232.0, 5.4),
    ):
        pipe_rack(m, x0, y0, x1, y1, h, pal["steel"], pal["steel_dark"], lod, tz,
                  pipes=4 if lod < 2 else 2)

    # ---- Six earth-bunded tank farms (77 tanks, disruptive wartime camo) ----
    tank_farm(m, -470.0, 290.0, 5, 3, 50.0, 56.0, 16.5, 13.0, pal, lod, tz,
              tone_offset=0, camo=True)
    tank_farm(m, -158.0, 290.0, 5, 3, 54.0, 56.0, 17.5, 13.5, pal, lod, tz,
              tone_offset=2, camo=True)
    tank_farm(m, 185.0, 290.0, 5, 3, 54.0, 56.0, 17.0, 13.0, pal, lod, tz,
              tone_offset=4, camo=True)
    # Four dark bitumen lagoons marking Concordia Vega's north flank (photo-verified).
    for k in range(4):
        bitumen_lagoon(m, -420.0 + k * 72.0, 428.0, 54.0, 24.0, tz, pal, lod)
    tank_farm(m, 295.0, 145.0, 4, 2, 48.0, 50.0, 14.5, 12.0, pal, lod, tz,
              tone_offset=1)
    tank_farm(m, -218.0, -225.0, 4, 3, 46.0, 52.0, 14.0, 12.0, pal, lod, tz,
              burnt=((1, 1), (2, 1)), tone_offset=3)
    tank_farm(m, 18.0, -225.0, 4, 3, 46.0, 52.0, 14.0, 12.0, pal, lod, tz,
              burnt=((0, 2), (2, 0)), tone_offset=5)
    # South tip small crude farm (3 tanks, 1 burnt)
    tank_farm(m, -148.0, -322.0, 3, 1, 46.0, 46.0, 13.0, 10.5, pal, lod, tz,
              burnt=((1, 0),), tone_offset=0, partitions=False)

    if lod < 2:
        for tx, ty, tr in (
            (-365.0, -10.0, 6.5), (-365.0, 10.0, 6.5), (-340.0, -10.0, 6.5),
            (215.0, 88.0, 6.5), (235.0, 88.0, 6.5),
        ):
            tank(m, tx, ty, tz(tx, ty), tr, 8.2, pal["tank_grey"],
                 pal["steel_dark"], pal["concrete"], lod)

    # ---- Parallel rail loading sidings with horizontal tank-car consists ----
    rail_siding(m, -480.0, 240.0, 112.0, tz, pal, lod, cars=9, car_x0=-455.0)
    rail_siding(m, -480.0, 240.0, 132.0, tz, pal, lod, cars=8, car_x0=-430.0,
                gantry=False)


if __name__ == "__main__":
    export("concordia-vega", SIZE, build, grade=(0.0, 0.0))
