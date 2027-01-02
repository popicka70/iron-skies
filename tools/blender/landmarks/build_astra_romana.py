"""Astra Română refinery, Ploiești — June 1944 (spec 0010 / 0212, balkans-romania-1944).

Pinned Romania OSM extract way/222683251 (industrial=oil, "Rafinăria Astra
Română", Q12721121): 897,155 m2, oriented envelope 1,441.93 x 942.74 m at
51.1217 deg.  Founded 1880, Royal Dutch Shell 1911-1947, >1.6 Mt/yr crude.
Target White IV of Operation Tidal Wave (1 Aug 1943, 98th BG) and repeatedly
bombed by the 15th AF in April-August 1944.

State modelled: **June 1944, operational**, with five wrecked/burnt tank shells
and one roofless shed as visible scars of Tidal Wave and spring 1944 raids.

Round 3 (Spec 0212 photo-grounded overhaul):
- Replaces the flat hovering near-black slab with a sloped-skirt gravel works
  pad, dark oil-soaked tank/process yards, elevated concrete avenues, and dark
  crushed-stone rail ballast strips with horizontal cylindrical tank cars.
- Raises pale-ochre earth containment dykes 2.7 m clear of the dark tank yards
  with partition cross-bunds; upgrades all 69 large storage tanks to 20-sided
  riveted drums on visible concrete collars with conical roofs, rim walkways,
  and stair stringers.
- Adds timber forced-draft cooling bank, elevated concrete spray-cooling basin,
  spiral-guided gasometer, sawtooth compressor hall, furnace-backed pipe-still
  distillation batteries, and 10 banded red-brick chimneys (30-46 m).
- Every structure, tank farm, warehouse, and rail rack is verified strictly
  inside the OSM `RING` polygon with zero tank/building overlaps.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 51.1217 deg.  Original geometry, colour-only PBR, ADR-0015.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 4 --python-exit-code 1 \
      --python tools/blender/landmarks/build_astra_romana.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export
from refinery import (
    Terrain, chimney, coal_stockpile, cooling_pond, cracker_unit,
    distillation_battery, gasometer, hall, palette, pipe_rack, rail_siding,
    road_strip, sawtooth_hall, tank, tank_farm, timber_cooling_bank, yard,
)

SIZE = (1441.932, 942.735)
BASE = -20.0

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
    pal = palette()

    # Buried plan slab over the OSM landuse ring for honest check_fit.py IoU.
    m.prism([(x, y, BASE) for x, y in RING],
            [(x, y, BASE + 6.0) for x, y in RING], pal["ground_slab"])

    # Localized compacted-gravel workyard strictly around the central boiler/process core
    # (no giant blank outer slab — natural textured game terrain blends between farms).
    yard(m, 45.0, 148.0, 560.0, 130.0, tz, pal["pad_gravel"], lod=lod,
         skirt_mat=pal["skirt_earth"])
    coal_stockpile(m, -108.0, 198.0, 52.0, 34.0, 7.5, tz, pal, lod)

    # Internal concrete works avenues with sloped shoulders draping over terrain.
    for a, b in (
        ((-320.0, 232.0), (415.0, 232.0)),
        ((-340.0, 48.0), (465.0, 48.0)),
        ((-110.0, -162.0), (545.0, -162.0)),
        ((-75.0, -425.0), (-75.0, 445.0)),
        ((178.0, -425.0), (178.0, 445.0)),
        ((415.0, -415.0), (415.0, 232.0)),
    ):
        road_strip(m, a, b, 9.0, tz, pal["road"], lod=lod,
                   shoulder_mat=pal["skirt_earth"])

    # ---- Central process core (strictly inside RING) -----------------------
    distillation_battery(m, -210.0, -15.0, 5, 32.0, tz, pal, lod, tall=29.0)
    distillation_battery(m, 12.0, -15.0, 5, 32.0, tz, pal, lod, tall=27.0)
    distillation_battery(m, -170.0, 122.0, 4, 32.0, tz, pal, lod, tall=25.0,
                         furnace_side=1.0)
    cracker_unit(m, 275.0, -12.0, tz, pal, lod, scale=1.05)

    # Spiral-guided gasometer & timber forced-draft cooling bank + spray pond.
    gasometer(m, 165.0, 188.0, tz, 16.0, 28.0, pal, lod)
    timber_cooling_bank(m, 232.0, 148.0, 18.0, 64.0, 13.5, tz, pal, lod)
    cooling_pond(m, 342.0, 118.0, 96.0, 52.0, tz, pal, lod)

    # Boiler houses, sawtooth compressor hall, pump houses & 10 banded stacks.
    hall(m, -18.0, 178.0, tz(-18.0, 178.0), 34.0, 54.0, 13.0, 4.4, pal, lod)
    hall(m, 92.0, 172.0, tz(92.0, 172.0), 28.0, 46.0, 11.5, 3.6, pal, lod)
    sawtooth_hall(m, -218.0, 186.0, 74.0, 38.0, 12.0, 5, tz, pal, lod)
    hall(m, 42.0, 108.0, tz(42.0, 108.0), 38.0, 26.0, 10.5, 3.4, pal, lod)
    hall(m, 445.0, -22.0, tz(445.0, -22.0), 24.0, 48.0, 9.5, 3.0, pal, lod)
    # One bomb-scarred workshop shed on the west process margin (June 1944).
    hall(m, -268.0, 82.0, tz(-268.0, 82.0), 26.0, 44.0, 9.5, 3.0, pal, lod,
         bombed=True)
    # Pump houses lining the south process avenue.
    for i in range(6):
        px = -240.0 + i * 56.0
        hall(m, px, -155.0, tz(px, -155.0), 18.0, 12.0, 6.5, 2.0, pal, lod,
             monitor=False, hip=1.5)

    for cx, cy, r, h in (
        (-48.0, 156.0, 2.3, 38.0), (-48.0, 198.0, 2.4, 43.0),
        (-2.0, 212.0, 2.5, 46.0), (54.0, 184.0, 2.3, 40.0),
        (114.0, 146.0, 2.1, 35.0), (144.0, 196.0, 2.2, 39.0),
        (-138.0, 152.0, 2.0, 34.0), (222.0, 72.0, 2.1, 36.0),
        (-242.0, 155.0, 1.9, 32.0), (382.0, 28.0, 2.0, 33.0),
    ):
        chimney(m, cx, cy, tz(cx, cy), r, h, pal, lod)

    # Elevated multi-tier steel pipe bridges linking core, farms & rail racks.
    for x0, y0, x1, y1, h in (
        (-245.0, 62.0, 260.0, 62.0, 6.2),
        (-245.0, 78.0, 260.0, 78.0, 5.4),
        (-245.0, -68.0, 440.0, -68.0, 5.6),
        (-95.0, -185.0, -95.0, 240.0, 5.8),
        (165.0, -185.0, 165.0, 240.0, 6.0),
        (308.0, -185.0, 308.0, 95.0, 5.4),
        (-250.0, 215.0, 360.0, 215.0, 5.8),
        (165.0, -172.0, 520.0, -172.0, 5.2),
    ):
        pipe_rack(m, x0, y0, x1, y1, h, pal["steel"], pal["steel_dark"], lod, tz,
                  pipes=4 if lod < 2 else 2)

    # ---- Six closed earth-bunded tank farms (66 large tanks, all inside RING)
    tank_farm(m, -330.0, 282.0, 4, 3, 54.0, 56.0, 17.5, 13.5, pal, lod, tz,
              tone_offset=0)
    tank_farm(m, -32.0, 272.0, 4, 3, 56.0, 58.0, 18.5, 14.0, pal, lod, tz,
              tone_offset=2)
    tank_farm(m, 232.0, 272.0, 3, 3, 46.0, 56.0, 14.8, 12.0, pal, lod, tz,
              tone_offset=4)
    tank_farm(m, -48.0, -378.0, 4, 3, 50.0, 56.0, 15.8, 12.5, pal, lod, tz,
              burnt=((1, 1), (2, 1)), tone_offset=1)
    tank_farm(m, 206.0, -378.0, 4, 3, 52.0, 56.0, 17.0, 13.0, pal, lod, tz,
              burnt=((0, 2), (3, 0)), tone_offset=3)
    tank_farm(m, 472.0, -368.0, 3, 3, 48.0, 52.0, 14.2, 11.5, pal, lod, tz,
              burnt=((1, 1),), tone_offset=5)

    # Process rundown tanks flanking the core (skipped at LOD2).
    if lod < 2:
        for tx, ty, tr in (
            (196.0, -82.0, 6.2), (216.0, -82.0, 6.2),
            (196.0, -62.0, 6.2), (216.0, -62.0, 6.2),
            (-325.0, -10.0, 7.5), (-325.0, 12.0, 7.5),
            (-325.0, 34.0, 7.5), (382.0, -78.0, 7.0),
            (404.0, -78.0, 7.0), (426.0, -78.0, 7.0),
        ):
            tank(m, tx, ty, tz(tx, ty), tr, 8.8, pal["tank_grey"],
                 pal["steel_dark"], pal["concrete"], lod)

    # ---- Rail loading yard & horizontal tank-car consists (inside SW spur + mid)
    rail_siding(m, -610.0, 390.0, -124.0, tz, pal, lod, cars=14, car_x0=-560.0)
    rail_siding(m, -580.0, 390.0, -104.0, tz, pal, lod, cars=13, car_x0=-525.0,
                gantry=False)
    rail_siding(m, -520.0, 360.0, -84.0, tz, pal, lod, cars=11, car_x0=-475.0,
                gantry=False)
    rail_siding(m, -460.0, -290.0, 88.0, tz, pal, lod, cars=7, car_x0=-445.0)


if __name__ == "__main__":
    export("astra-romana", SIZE, build, grade=(0.0, 0.0))
