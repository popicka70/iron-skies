"""Cesky Krumlov castle: roofed ranges, the tower and the Cloak Bridge on the
castle ridge, seated on the sampled ground.

The footprint is the pinned OSM castle-hill ring way/797155316 (pinned PBF
czech-republic-261201): a 420.5 x 171.0 m meander whose long edge bears
239.8 deg; coordinates are the game/check_fit frame.  The game pins model
z=0 to the terrain at the ring centroid, and the ring is not flat: the
250/30 m DEM sampled with tools/mapgen HeightSource over the ring runs from
-12.7 m (the gorge north of the ridge) to +32.2 m (the theatre spur), with
the built ridge at +10..+14 m through the middle.  Round 1 therefore raised
the whole ring onto a flat 16 m podium, which left a 16 m grey skirt standing
above the ground on the low side (the reviewer's complaint).  Round 2 drops
the podium: the hill is a ground-following rock terrace whose cap sits 1 m
BELOW the sampled ground — the game terrain hides the cap and the hill keeps
its grass, and only the cliff skirt down the ring edge shows, as rock
outcrop where the hill falls away — and every range and the tower seat on
the DEM under their own footprint with footings 10 m below grade.  The
courtyards stay open at grade.

What the checked photographs and the 1884 "Grundriss der Burg Krumau" plan
(public domain) fix: the long pale four-to-five-storey ranges with red-tile
hips closing the courtyards along the ridge (eaves raised to 12-19 m, the
round-1 OSM storey tags under-read the castle), the baroque theatre block at
the east spur, the stable range at the north-west, and the castle tower
(way/39231600, Zamecka ver, renaissance, height=54.5) on its spur above the
Vltava with its pastel rendered shaft, white renaissance loggia and green
copper dome.  The Cloak Bridge (Plastovy most, 1714-1764, the highest stone
bridge in Bohemia) is the multi-level arched gallery mass spanning the gorge
notch north of the ridge between the fourth and fifth courts; it is built
here as three pier-and-deck tiers under a roofed gallery, simplified as the
brief allows.  en.wikipedia dates the first castle to 1253 (Vitkovci), the
Rosenberg Renaissance makeover and the 1578 burgrave's house, so the 1944
silhouette is Renaissance-Baroque, not Gothic.  Roofs are fold-free hips
collapsed from convex splits of each footprint (the OSM gabled tags would add
end walls; the hip reads the same at range).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import dedupe, offset_ring, simplify, smooth_loop
from build_pernstejn_castle import ridge_roof
from czech_masonry import CzechMasonry
from gothic import face
from landmark_mesh import export, material

SIZE = ([420.6, 171.0])
BASE = -22

# Sampled ground under the ring, metres relative to the placement pin (the
# game pins model z=0 to the terrain at the ring centroid).  Bilinear over
# this 15x7 grid sampled from the installed height tiles with
# tools/mapgen HeightSource("czechia-1944") (scratch r2); clamped at the edges.
KRU_GRID_X = [-210, -180, -150, -120, -90, -60, -30, 0, 30, 60, 90, 120, 150, 180, 210]
KRU_GRID_Y = [-90, -60, -30, 0, 30, 60, 90]
KRU_GRID = [
    [-1.72, -3.31, -2.61, -0.87, 0.49, 0.78, 1.36, 1.26, 0.3, -0.98, -3.3, 0.94, 10.32, 20.41, 29.57],
    [0.91, 0.47, 0.84, 2.86, 4.87, 7.16, 8.85, 5.35, 1.18, -2.77, -3.3, 3.64, 17.22, 25.3, 31.34],
    [3.75, 4.35, 5.96, 7.67, 10.23, 12.98, 12.92, 6.47, 0.27, -4.22, -3.6, 3.93, 17.38, 28.98, 32.2],
    [5.36, 6.86, 10.04, 13.36, 14.43, 14.27, 7.89, 0.0, -5.88, -8.26, -9.1, -4.73, 7.22, 21.47, 31.36],
    [5.23, 6.94, 10.34, 13.99, 13.46, 9.64, 0.04, -8.85, -11.26, -12.71, -12.07, -11.25, -4.91, 7.86, 26.5],
    [4.38, 5.09, 6.68, 9.04, 7.49, 2.56, -5.76, -11.62, -10.64, -9.05, -9.47, -9.19, -10.88, -3.29, 13.11],
    [2.34, 1.83, 2.4, 2.09, -0.94, -5.57, -8.87, -8.07, -5.77, -5.1, -5.6, -6.23, -8.43, -9.68, -2.7],
]


def terr(x, y):
    """Sampled ground height in model space, clamped to the grid edge."""
    xs, ys = KRU_GRID_X, KRU_GRID_Y
    fx = min(max((x - xs[0]) / (xs[1] - xs[0]), 0.0), len(xs) - 1.001)
    fy = min(max((y - ys[0]) / (ys[1] - ys[0]), 0.0), len(ys) - 1.001)
    i, j = int(fx), int(fy)
    ux, uy = fx - i, fy - j
    a = KRU_GRID[j][i]
    b = KRU_GRID[j][i + 1]
    c = KRU_GRID[j + 1][i]
    d = KRU_GRID[j + 1][i + 1]
    return (a * (1 - ux) + b * ux) * (1 - uy) + (c * (1 - ux) + d * ux) * uy


# Pinned OSM castle-hill ring way/797155316, game-frame metres (0.1 m), CW.
RING = [[174.8, -1.3], [173.4, 4.7], [171.7, 4.3], [170.7, 8.9], [175.2, 9.9], [175.5, 8.8], [184.4, 10.9], [184.0, 14.1], [192.7, 15.8], [193.6, 12.8], [198.6, 13.8], [200.8, 8.2], [201.2, 7.2], [195.8, 3.0], [196.6, -0.5], [197.7, -5.0], [204.0, -32.1], [204.4, -33.7], [204.8, -35.3], [206.5, -43.0], [207.7, -48.7], [208.6, -48.5], [210.3, -56.0], [201.6, -57.9], [200.3, -58.2], [197.4, -59.0], [195.7, -52.7], [189.8, -54.2], [187.4, -54.8], [187.0, -50.4], [186.2, -50.0], [185.5, -46.8], [182.3, -47.4], [175.9, -48.9], [164.0, -50.5], [163.9, -51.7], [156.5, -52.5], [153.0, -52.3], [149.7, -51.6], [147.0, -50.7], [139.3, -47.8], [139.8, -43.7], [136.8, -41.0], [131.9, -40.6], [128.9, -40.2], [127.5, -40.1], [127.5, -41.9], [125.0, -41.9], [124.8, -41.1], [122.8, -41.0], [122.8, -39.5], [121.0, -39.3], [117.4, -38.9], [115.5, -38.7], [107.0, -37.9], [96.5, -36.5], [97.5, -44.5], [80.9, -50.7], [60.3, -55.6], [59.8, -53.0], [59.0, -53.2], [57.2, -48.1], [55.7, -48.4], [55.4, -50.1], [53.6, -49.6], [14.8, -53.4], [13.5, -53.5], [13.4, -52.3], [13.2, -50.5], [11.2, -50.4], [11.2, -48.9], [-7.0, -50.9], [-7.1, -52.8], [-11.4, -52.7], [-11.3, -50.6], [-13.0, -50.5], [-14.4, -50.4], [-15.7, -53.4], [-17.4, -58.0], [-26.6, -71.7], [-29.4, -76.0], [-35.5, -85.5], [-51.7, -82.4], [-52.9, -82.2], [-53.9, -82.0], [-55.0, -81.8], [-60.3, -80.8], [-66.7, -79.6], [-76.1, -77.8], [-96.2, -74.1], [-108.5, -71.8], [-124.7, -68.4], [-126.8, -79.4], [-145.7, -75.5], [-151.1, -74.4], [-151.6, -77.1], [-172.9, -72.3], [-172.2, -70.2], [-173.6, -69.7], [-174.3, -71.9], [-174.9, -73.4], [-178.5, -83.6], [-179.2, -85.5], [-191.9, -81.0], [-186.2, -65.1], [-187.4, -64.6], [-188.6, -64.1], [-189.5, -63.1], [-188.1, -61.8], [-186.3, -60.2], [-184.9, -59.1], [-188.2, -54.6], [-186.2, -53.5], [-187.0, -52.0], [-187.9, -50.3], [-190.9, -44.4], [-193.8, -38.4], [-195.8, -34.3], [-199.1, -25.6], [-200.2, -22.3], [-201.6, -18.5], [-202.5, -15.0], [-203.2, -12.4], [-205.1, -4.3], [-206.5, 1.3], [-206.8, 5.8], [-207.4, 14.1], [-207.2, 17.7], [-207.4, 21.5], [-207.3, 24.3], [-209.9, 23.8], [-210.0, 24.6], [-210.1, 25.2], [-210.2, 25.8], [-210.3, 26.9], [-208.7, 27.1], [-207.2, 27.3], [-206.8, 35.8], [-207.6, 35.9], [-206.5, 42.8], [-201.7, 48.4], [-201.2, 50.6], [-200.9, 52.7], [-200.6, 54.8], [-200.4, 57.5], [-195.7, 66.2], [-191.5, 68.2], [-194.0, 72.2], [-192.9, 73.7], [-189.5, 77.5], [-189.7, 77.8], [-187.8, 78.9], [-184.5, 80.4], [-184.4, 80.6], [-178.4, 81.3], [-170.1, 82.2], [-158.8, 83.4], [-148.9, 84.5], [-146.7, 84.8], [-143.2, 85.1], [-138.7, 85.5], [-138.2, 80.3], [-138.1, 77.7], [-137.2, 77.8], [-137.1, 74.8], [-136.6, 73.7], [-136.3, 73.4], [-134.7, 73.2], [-133.8, 73.4], [-133.4, 76.0], [-130.6, 81.7], [-130.0, 81.4], [-126.7, 81.3], [-122.7, 80.7], [-118.9, 80.2], [-120.1, 75.3], [-113.0, 73.3], [-110.5, 73.8], [-109.6, 73.6], [-109.4, 74.2], [-108.3, 74.0], [-108.5, 73.3], [-107.9, 73.1], [-108.5, 71.8], [-96.2, 65.6], [-93.8, 64.4], [-93.6, 65.3], [-92.1, 67.9], [-89.9, 70.6], [-84.1, 71.7], [-70.1, 71.6], [-64.2, 70.9], [-64.6, 59.7], [-65.0, 50.6], [-65.4, 38.8], [-60.5, 33.8], [-59.3, 35.3], [-57.4, 33.5], [-52.4, 39.2], [-12.5, 3.9], [-20.5, -5.2], [-20.3, -5.5], [-22.2, -9.2], [-26.8, -17.3], [-22.5, -18.6], [-21.3, -15.9], [-17.8, -17.4], [-18.5, -19.9], [-12.2, -22.6], [-10.5, -17.9], [2.9, -23.0], [4.4, -23.6], [4.8, -22.0], [17.4, -22.7], [18.0, -20.4], [20.4, -19.7], [21.9, -20.1], [39.8, -17.0], [54.1, -16.2], [54.2, -14.5], [57.6, -14.0], [58.0, -15.2], [70.1, -12.6], [91.6, -10.6], [95.9, -31.3], [107.7, -32.6], [111.6, -33.0], [113.7, -33.3], [118.0, -33.7], [120.5, -34.0], [122.9, -34.3], [122.7, -32.8], [127.9, -31.9], [128.1, -27.5], [169.9, -3.4]]

# Pinned cuzk:kn footprints: (walls, convex roof parts, eaves m).
TOWER_RING = [[-85.5, 54.4], [-86.6, 55.0], [-87.6, 55.7], [-88.4, 56.6], [-89.0, 57.6], [-89.4, 58.8], [-89.5, 60.0], [-89.4, 61.2], [-89.1, 62.3], [-88.6, 63.4], [-87.8, 64.3], [-86.9, 65.1], [-85.8, 65.6], [-84.7, 66.0], [-83.5, 66.1], [-82.3, 66.0], [-81.1, 65.6], [-80.1, 65.0], [-79.1, 64.2], [-78.4, 63.3], [-77.9, 62.2], [-77.6, 61.0], [-77.5, 59.9], [-77.6, 58.8], [-78.1, 57.4], [-78.9, 56.2], [-79.8, 55.3], [-80.8, 54.7], [-82.0, 54.3], [-83.2, 54.1], [-84.4, 54.2], [-85.5, 54.4]]
RANGES = [
    ([[-60.2, 30.1], [-59.6, 29.6], [-59.2, 29.2], [-27.5, 0.8], [-20.5, -5.2], [-12.5, 3.9], [-52.4, 39.2], [-57.4, 33.5], [-60.2, 30.1]], [[[[-57.4, 33.5], [-52.4, 39.2], [-12.5, 3.9], [-17.7, -2.0], [-57.7, 33.1]], 3.4],[[[-20.5, -5.2], [-27.5, 0.8], [-59.2, 29.2], [-60.2, 30.1], [-57.4, 33.5], [-12.5, 3.9]], 3.4]], 18.0),  # Dolni hrad (5 storeys)
    ([[-43.4, -40.0], [-69.6, -24.2], [-71.4, -23.1], [-73.2, -22.1], [-78.0, -19.2], [-90.2, -11.7], [-84.2, -1.0], [-43.7, -25.2], [-37.5, -28.8], [-37.2, -29.9], [-40.3, -35.1], [-41.1, -36.2], [-41.6, -37.1], [-43.4, -40.0]], [[[[-37.9, -31.1], [-86.5, -5.0], [-84.2, -1.0], [-37.5, -28.8], [-37.2, -29.9]], 2.72],[[[-39.7, -34.1], [-88.7, -9.0], [-86.5, -5.0], [-37.9, -31.1]], 2.72],[[[-43.4, -40.0], [-73.2, -22.1], [-78.0, -19.2], [-90.2, -11.7], [-84.2, -1.0], [-37.2, -29.9], [-40.3, -35.1]], 2.72]], 17.0),  # Nove purkrabstvi (4-5)
    ([[-90.2, -11.7], [-104.7, -3.2], [-103.5, -1.3], [-91.9, 16.9], [-91.0, 15.9], [-91.5, 15.2], [-83.5, 10.1], [-83.1, 10.7], [-81.8, 10.5], [-87.9, 1.2], [-84.2, -1.0], [-90.2, -11.7]], [[[[-99.1, -6.5], [-104.7, -3.2], [-103.5, -1.3], [-91.9, 16.9], [-85.2, 11.2]], 2.72],[[[-90.2, -11.7], [-99.1, -6.5], [-85.2, 11.2], [-81.8, 10.5], [-84.2, -1.0]], 2.72]], 16.0),  # Archiv (4)
    ([[187.4, -47.6], [186.3, -47.3], [186.2, -46.6], [185.5, -46.8], [182.3, -47.4], [175.9, -48.9], [164.0, -50.5], [163.9, -51.7], [156.5, -52.5], [153.0, -52.3], [149.7, -51.6], [147.0, -50.7], [139.3, -47.8], [139.8, -43.7], [139.9, -41.9], [140.3, -38.7], [140.5, -35.9], [140.6, -34.6], [153.7, -32.8], [154.8, -32.7], [155.8, -32.4], [177.9, -29.1], [181.8, -28.5], [177.4, -9.8], [180.5, -9.1], [197.7, -5.0], [204.0, -32.1], [204.4, -33.7], [204.8, -35.3], [206.5, -43.0], [187.4, -47.6]], [[[[140.1, -40.4], [140.6, -34.6], [177.4, -9.8], [197.7, -5.0], [197.9, -6.0]], 3.4],[[[139.6, -45.0], [139.9, -41.9], [140.6, -34.6], [197.7, -5.0], [198.9, -10.1], [180.1, -21.2]], 3.4],[[[139.3, -47.5], [139.8, -43.7], [177.4, -9.8], [198.9, -10.1], [199.4, -12.4], [180.6, -23.4], [168.3, -30.5]], 3.4],[[[145.8, -50.2], [139.3, -47.8], [139.8, -43.7], [177.4, -9.8], [199.4, -12.4], [202.4, -25.3]], 3.4],[[[145.0, -50.0], [139.3, -47.8], [202.4, -25.3], [204.1, -32.5]], 3.4],[[[149.7, -51.6], [147.0, -50.7], [139.3, -47.8], [202.4, -25.3], [204.8, -35.3], [205.1, -36.5]], 3.4],[[[153.3, -52.3], [153.0, -52.3], [149.7, -51.6], [149.7, -51.6], [204.8, -35.3], [205.9, -40.3]], 3.4],[[[156.5, -52.5], [153.0, -52.3], [205.9, -40.3], [206.5, -43.0], [187.4, -47.6], [163.9, -51.7]], 3.4]], 19.0),  # Baroque theatre (5)
    ([[-25.7, -32.7], [-28.7, -21.8], [-30.8, -21.9], [-34.0, -22.2], [-39.6, -22.6], [-37.5, -28.8], [-37.2, -29.9], [-34.7, -37.8], [-34.0, -39.6], [-33.6, -41.0], [-31.7, -46.8], [-22.2, -49.9], [-25.7, -32.7]], [[[[-30.8, -21.9], [-28.7, -21.8], [-25.7, -32.7], [-22.2, -49.9], [-26.6, -48.5], [-33.4, -22.1]], 2.72],[[[-22.2, -49.9], [-31.7, -46.8], [-34.7, -37.8], [-39.6, -22.6], [-30.8, -21.9]], 2.72]], 16.0),  # Maselnice (4)
    ([[-138.1, 77.7], [-137.2, 77.8], [-137.1, 74.8], [-136.6, 73.7], [-136.3, 73.4], [-136.4, 73.1], [-136.4, 72.9], [-139.6, 72.8], [-158.3, 70.9], [-163.5, 70.4], [-184.8, 68.0], [-185.2, 69.6], [-187.8, 78.9], [-184.5, 80.4], [-184.4, 80.6], [-178.4, 81.3], [-170.1, 82.2], [-158.8, 83.4], [-148.9, 84.5], [-146.7, 84.8], [-143.2, 85.1], [-138.7, 85.5], [-138.2, 80.3], [-138.1, 77.7]], [[[[-187.4, 77.3], [-187.8, 78.9], [-184.4, 80.6], [-178.4, 81.3], [-146.7, 84.8], [-138.7, 85.5], [-138.2, 80.3], [-138.1, 78.9]], 1.8],[[[-186.3, 73.7], [-187.8, 78.9], [-138.2, 80.3], [-137.2, 77.8], [-137.1, 76.0]], 1.8],[[[-184.8, 68.0], [-186.3, 73.7], [-137.2, 77.8], [-136.3, 73.4], [-136.4, 72.9]], 1.8]], 13.0),  # Konirny stables (3-4)
    ([[-124.3, 65.3], [-125.1, 54.2], [-136.0, 55.1], [-135.3, 62.0], [-134.8, 62.0], [-133.5, 70.5], [-133.3, 72.2], [-134.8, 72.6], [-134.7, 72.9], [-134.7, 73.2], [-133.8, 73.4], [-133.4, 76.0], [-130.6, 81.7], [-130.0, 81.4], [-126.7, 81.3], [-122.7, 80.7], [-118.9, 80.2], [-120.1, 75.3], [-113.0, 73.3], [-110.5, 73.8], [-109.6, 73.6], [-109.4, 74.2], [-108.3, 74.0], [-108.5, 73.3], [-107.9, 73.1], [-108.5, 71.8], [-109.0, 70.9], [-109.4, 70.0], [-115.5, 63.3], [-115.8, 63.6], [-116.3, 63.7], [-124.3, 65.3]], [[[[-133.6, 69.8], [-134.8, 72.6], [-134.7, 73.2], [-133.4, 76.0], [-130.6, 81.7], [-126.7, 81.3], [-118.9, 80.2], [-108.3, 74.0], [-108.0, 73.1]], 2.72],[[[-135.7, 58.3], [-135.3, 62.0], [-133.5, 70.5], [-108.5, 73.3], [-107.9, 73.1], [-108.5, 71.8], [-108.7, 71.4]], 2.72],[[[-125.1, 54.2], [-136.0, 55.1], [-135.7, 58.3], [-108.7, 71.4], [-109.4, 70.0], [-115.5, 63.3]], 2.72]], 17.0),  # Stare purkrabstvi (4-5)
    ([[-39.6, -22.6], [-43.7, -25.2], [-37.5, -28.8], [-39.6, -22.6]], [[[[-39.6, -22.6], [-43.7, -25.2], [-37.5, -28.8]], 2.4]], 14.0),  # court range
    ([[-71.4, -23.1], [-74.3, -27.6], [-76.0, -26.5], [-73.2, -22.1], [-71.4, -23.1]], [[[[-71.4, -23.1], [-74.3, -27.6], [-76.0, -26.5], [-73.2, -22.1]], 2.07]], 13.0),  # court range
    ([[-78.0, -19.2], [-79.0, -20.8], [-84.7, -17.4], [-86.7, -16.2], [-91.5, -13.5], [-90.2, -11.7], [-78.0, -19.2]], [[[[-79.0, -20.8], [-91.5, -13.5], [-90.2, -11.7], [-78.0, -19.2]], 2.4]], 14.0),  # court range
    ([[-93.8, -27.9], [-90.6, -22.5], [-94.1, -19.7], [-97.7, -25.0], [-93.8, -27.9]], [[[[-93.8, -27.9], [-90.6, -22.5], [-94.1, -19.7], [-97.7, -25.0]], 2.4]], 13.0),  # court range
    ([[-90.8, -29.9], [-85.9, -32.3], [-85.7, -32.0], [-82.7, -28.0], [-87.2, -25.2], [-90.8, -29.9]], [[[[-85.9, -32.3], [-90.8, -29.9], [-87.2, -25.2], [-82.7, -28.0]], 2.4]], 13.0),  # court range
    ([[-66.7, -79.6], [-76.1, -77.8], [-74.1, -66.3], [-73.7, -66.5], [-64.7, -68.1], [-66.7, -79.6]], [[[[-66.7, -79.6], [-76.1, -77.8], [-74.1, -66.3], [-64.7, -68.1]], 2.4]], 12.0),  # court range
    ([[-2, -32], [58, -32], [58, -20], [-2, -20]], [[[[-2, -32], [58, -32], [58, -20], [-2, -20]], 5.0]], 16.0),  # mid spine range (4-5)
    ([[62, -30], [92, -30], [92, -20], [62, -20]], [[[[62, -30], [92, -30], [92, -20], [62, -20]], 4.5]], 14.0),  # east approach range (4)
]

# Cloak Bridge (Plastovy most): the arched gallery mass across the gorge notch
# north of the ridge between the fourth and fifth courts (1884 plan, public
# domain); centre and axis in model frame, simplified to pier tiers + gallery.
BRIDGE = (110.0, -34.0, 18.0, 7.0)  # cx, cy, length (along y), width


def inside_ring(x, y, ring):
    """Ray-cast point-in-polygon for the terrace clip."""
    hit = False
    m = len(ring)
    for i in range(m):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % m]
        if (y0 > y) != (y1 > y):
            xin = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
            if x < xin:
                hit = not hit
    return hit


def terrace(m, lod, ring, rock):
    """Ground-following rock terrace over the whole castle hill.  The cap sits
    1 m BELOW the sampled ground so the game terrain hides it and the castle
    hill keeps its grass; only the cliff skirt down the ring edge shows, as
    rock outcrop where the hill falls away (round 1's flat 16 m podium and
    round 2a's visible rock cap both read as a slab).  Courtyards stay at
    grade.  The grid step shrinks with the LOD."""
    step = (3.0, 8.0, 16.0)[lod]
    # the 0.1 m-precision ring is jagged; clipping against the smoothed loop
    # keeps the grid band loss at the terrace edge near the mean offset
    clip = offset_ring(smooth_loop(ring, iters=(2, 1, 1)[lod]), 1.5)
    gx = [round(-210.0 + step * i, 3) for i in range(int(420.0 / step) + 1)]
    gy = [round(-90.0 + step * i, 3) for i in range(int(180.0 / step) + 1)]
    v, f = [], []
    idx = {}
    for i, x in enumerate(gx):
        for j, y in enumerate(gy):
            if all(inside_ring(x + dx, y + dy, clip)
                   for dx, dy in ((0, 0), (step, 0), (step, step), (0, step))):
                idx[(i, j)] = len(v)
                v.append((x, y, terr(x + step / 2, y + step / 2) - 1.0))
    for (i, j), b in idx.items():
        if (i + 1, j) in idx and (i, j + 1) in idx and (i + 1, j + 1) in idx:
            f.append((b, idx[(i + 1, j)], idx[(i + 1, j + 1)], idx[(i, j + 1)]))
    # cliff skirt down the ring edge, following the sampled ground
    n = len(ring)
    for i in range(n):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % n]
        b = len(v)
        v += [(x0, y0, terr(x0, y0) - 1.0), (x1, y1, terr(x1, y1) - 1.0),
              (x1, y1, terr(x1, y1) - 12.0), (x0, y0, terr(x0, y0) - 12.0)]
        f.append((b, b + 1, b + 2, b + 3))
    m.add(v, f, rock)


def round_panel(m, cx, cy, rad, z0, z1, ang, w, h, nx, ny, mat, *, depth=.05):
    """A flat panel set on a cylindrical drum face (recessed dark opening)."""
    f = face(cx + rad * nx, cy + rad * ny, 0, nx, ny)
    m.add([f(-w / 2, z0, depth), f(w / 2, z0, depth),
           f(w / 2, z0 + h, depth), f(-w / 2, z0 + h, depth)],
          [(0, 1, 2, 3)], mat)


def framed_recess(m, f, u, z, w, h, trim, void, *, depth=.16, lod=0):
    """Recessed window with a proud stone surround on a range facade."""
    m.add([f(u - w / 2, z, .045), f(u + w / 2, z, .045),
           f(u + w / 2, z + h, .045), f(u - w / 2, z + h, .045)],
          [(0, 1, 2, 3)], void)
    if lod >= 2:
        return
    jw = .16
    hw, hh = w / 2, h
    # flat surround ring (4 quads) proud of the wall
    outer = [(-hw - jw, -.10), (hw + jw, -.10), (hw + jw, hh + .16),
             (-hw - jw, hh + .16)]
    inner = [(-hw, -.02), (hw, -.02), (hw, hh + .02), (-hw, hh + .02)]
    for k in range(4):
        j = (k + 1) % 4
        m.add([f(u + outer[k][0], z + outer[k][1], depth),
               f(u + outer[j][0], z + outer[j][1], depth),
               f(u + inner[j][0], z + inner[j][1], depth),
               f(u + inner[k][0], z + inner[k][1], depth)],
              [(0, 1, 2, 3)], trim)
    # reveal returns from the proud ring down to the dark pane
    for k in range(4):
        j = (k + 1) % 4
        m.add([f(u + inner[k][0], z + inner[k][1], depth),
               f(u + inner[j][0], z + inner[j][1], depth),
               f(u + inner[j][0], z + inner[j][1], .045),
               f(u + inner[k][0], z + inner[k][1], .045)],
              [(0, 1, 2, 3)], trim)


def range_facades(m, a, lod, poly, g, eave, cx, cy):
    """Recessed window bays on the long courtyard/outer faces of one range."""
    if lod >= 2:
        return
    n = len(poly)
    edges = []
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        length = math.hypot(bx - ax, by - ay)
        if length >= 7.0:
            edges.append((length, i))
    edges.sort(reverse=True)
    keep = {i for _, i in edges[:2]}
    for i in keep:
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        nx, ny = dy / length, -dx / length
        mx, my = (ax + bx) / 2, (ay + by) / 2
        if (mx - cx) * nx + (my - cy) * ny < 0:
            nx, ny = -nx, -ny
        f = face(mx, my, 0, nx, ny)
        bays = max(1, round(length / (5.5 if lod == 0 else 10.0)))
        for k in range(bays):
            u = (length - 1.6) * ((k + .5) / bays - .5)
            for floor in range(2):
                zz = g + 3.1 + floor * 4.2
                if zz + 2.2 > eave - .5:
                    continue
                framed_recess(m, f, u, zz, 1.25 if lod == 0 else 1.05, 2.25,
                              a.trim, a.dark, depth=.16, lod=lod)


def oriented_block(m, cx, cy, ux, uy, z0, z1, length, width, mat):
    nx, ny = -uy, ux
    pts = [(cx + ux * length * dl + nx * width * dw,
            cy + uy * length * dl + ny * width * dw, z0)
           for dl, dw in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
    m.prism(pts, [(x, y, z1) for x, y, _ in pts], mat)


def range_dormers(m, a, lod, poly, g, eave, cx, cy):
    """Gabled roof dormers seated on the two longest actual roof edges."""
    if lod >= 2:
        return
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    dx, dy = max(xs) - min(xs), max(ys) - min(ys)
    if max(dx, dy) < 24.0:
        return
    edges = []
    for i in range(len(poly)):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % len(poly)]
        length = math.hypot(bx - ax, by - ay)
        if length >= 10.0:
            edges.append((length, i))
    edges.sort(reverse=True)
    for _, i in edges[:2]:
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % len(poly)]
        length = math.hypot(bx - ax, by - ay)
        nx, ny = (by - ay) / length, -(bx - ax) / length
        mx, my = (ax + bx) / 2, (ay + by) / 2
        if (mx - cx) * nx + (my - cy) * ny < 0:
            nx, ny = -nx, -ny
        # seat the dormer just inside the eave, on the actual roof edge
        x = mx - nx * .55
        y = my - ny * .55
        z = eave - 1.20
        # thin blade crossing the wall/roof plane on both sides, so the
        # dormer is welded even where the edge normal is ambiguous
        oriented_block(m, x, y, nx, ny, z - 2.0, z + .40, 3.0, .50, a.pastel)
        m.block(x, y, z, 1.35, 1.35, 1.55, a.pastel)
        m.block(x, y, z + 1.55, 1.55, 1.55, .45, a.trim)
        # little pitched cap and a triangular Renaissance dormer gable
        m.block(x, y, z + 2.0, 1.45, 1.45, .55, a.roof,
                top=(.45, .45))
        f = face(x + nx * .68, y + ny * .68, 0, nx, ny)
        m.add([f(-.40, z + .42, .04), f(.40, z + .42, .04),
               f(.40, z + 1.30, .04), f(-.40, z + 1.30, .04)],
              [(0, 1, 2, 3)], a.dark)
        m.add([f(-.78, z + 1.95, .16), f(.78, z + 1.95, .16),
               f(0.0, z + 2.62, .16)], [(0, 1, 2)], a.trim)


def tower(m, a, lod, ring, h, z0=0.0):
    """The painted Renaissance Castle Tower (*Zamecka vez*): rusticated base,
    banded polychrome drum, open arcaded gallery, green copper lantern."""
    sides = (16, 12, 8)[lod]
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    r = max(math.hypot(x - cx, y - cy) for x, y in ring)
    shaft_top = z0 + .40 * h
    loggia_top = shaft_top + .105 * h
    dome_top = z0 + .89 * h
    # hidden structural core ties the gallery, dome and lantern to the shaft
    a.round_stage(cx, cy, [(shaft_top - 1.2, r * .82), (dome_top + .4, r * .82)],
                  a.stone, sides)

    # tiered dark rock spur / bastion plinth under the tower
    for k, (rad, zt) in enumerate(((r * 1.62, z0 - 2.4),
                                   (r * 1.40, z0 + .25),
                                   (r * 1.22, z0 + 1.10))):
        a.round_stage(cx, cy, [(z0 - 7.0, rad), (zt, rad * .97)],
                      a.rock_dk if k % 2 == 0 else a.rock, sides)
        a.round_stage(cx, cy, [(zt, rad * .94), (zt + .22, rad * .99)],
                      a.rock, sides)
    # rusticated base drum with three battered stone courses
    for k in range(3):
        zz0 = z0 + 1.10 + k * 1.35
        a.round_stage(cx, cy, [(zz0, r * (1.14 - k * .03)),
                               (zz0 + 1.35, r * (1.11 - k * .03))],
                      a.stone if k % 2 else a.trim, sides)
    # banded polychrome Renaissance drum (painted plaster bands)
    band_cols = (a.pastel, a.white, a.ochre, a.pastel, a.white, a.stone)
    n_band = 6
    for k in range(n_band):
        zz0 = z0 + 5.15 + (shaft_top - z0 - 5.15) * k / n_band
        zz1 = z0 + 5.15 + (shaft_top - z0 - 5.15) * (k + 1) / n_band
        a.round_stage(cx, cy, [(zz0, r), (zz1, r * .995)],
                      band_cols[k % len(band_cols)], sides)
        if k < n_band - 1:
            a.round_stage(cx, cy, [(zz1 - .12, r * 1.02), (zz1 + .08, r * 1.02)],
                          a.trim, sides)
    if lod < 2:
        # painted window panels in two tiers on the drum
        for tier, zz in enumerate((z0 + 10.5, z0 + 16.0)):
            for i in range(8):
                ang = math.pi / 8 + math.tau * i / 8
                nx, ny = math.cos(ang), math.sin(ang)
                round_panel(m, cx, cy, r + .015, zz, zz + 2.35, ang,
                            .92, 2.35, nx, ny, a.dark, depth=.03)
                for s in (-1, 1):
                    f = face(cx + (r + .02) * nx, cy + (r + .02) * ny, 0,
                             nx, ny)
                    # white painted surround strips
                    m.add([f(s * .58, zz, .02), f(s * .46, zz, .02),
                           f(s * .46, zz + 2.35, .02), f(s * .58, zz + 2.35, .02)],
                          [(0, 1, 2, 3)], a.trim)
    # ---- open arcaded gallery walkway -------------------------------------
    a.round_stage(cx, cy, [(shaft_top - .55, r * 1.24), (shaft_top + .10, r * 1.24)],
                  a.trim, sides)
    a.round_stage(cx, cy, [(shaft_top + .10, r * .98),
                           (loggia_top - .35, r * .98)], a.dark, sides)
    if lod < 2:
        n_col = (16, 10)[lod]
        for i in range(n_col):
            ang = math.tau * i / n_col
            x = cx + r * 1.17 * math.cos(ang)
            y = cy + r * 1.17 * math.sin(ang)
            m.block(x, y, shaft_top + .10, .32, .32, .42, a.trim)
            m.block(x, y, shaft_top + .52, .24, .24, loggia_top - shaft_top - 1.0,
                    a.trim)
            m.block(x, y, loggia_top - .48, .36, .36, .18, a.trim)
    a.round_stage(cx, cy, [(loggia_top - .35, r * 1.20),
                           (loggia_top + .12, r * 1.20)], a.trim, sides)
    if lod == 0:
        # balustrade rail over the gallery parapet
        a.round_stage(cx, cy, [(loggia_top + .12, r * 1.12),
                               (loggia_top + .34, r * 1.12)], a.trim, sides)
        for i in range(12):
            ang = math.tau * i / 12
            m.block(cx + r * 1.10 * math.cos(ang), cy + r * 1.10 * math.sin(ang),
                    loggia_top + .12, .18, .18, .55, a.trim)

    # ---- green copper onion dome, lantern and spire -----------------------
    zz = loggia_top + .55
    a.round_stage(cx, cy, [(zz, r * .82), (zz + .05 * h, r * .98)],
                  a.copper, sides)
    a.round_stage(cx, cy, [(zz + .05 * h, r * .98),
                           (zz + .15 * h, r * .64)], a.copper, sides)
    a.round_stage(cx, cy, [(zz + .15 * h, r * .56), (zz + .18 * h, r * .60)],
                  a.trim, sides)
    a.round_stage(cx, cy, [(zz + .18 * h, r * .56), (zz + .26 * h, r * .34)],
                  a.copper, sides)
    a.round_stage(cx, cy, [(zz + .26 * h, r * .26), (dome_top, r * .17)],
                  a.copper, sides)
    # lantern stage with open arches and the slender spire to the OSM apex
    a.round_stage(cx, cy, [(dome_top, r * .30), (dome_top + .55, r * .30)],
                  a.trim, sides)
    if lod < 2:
        for i in range(8):
            ang = math.tau * i / 8 + math.pi / 8
            m.block(cx + r * .24 * math.cos(ang), cy + r * .24 * math.sin(ang),
                    dome_top + .10, .18, .18, .85, a.trim)
    a.round_stage(cx, cy, [(dome_top + .55, r * .24), (dome_top + 1.6, r * .16)],
                  a.copper, sides)
    a.round_stage(cx, cy, [(dome_top + 1.6, r * .16), (z0 + h, .05)],
                  a.copper, sides)
    if lod < 2:
        a.cross(cx, cy, z0 + h - .35, .9)


def arch_span(m, x, cy, zspring, half, thick, depth, mat, *, segs=6,
              normal=1):
    """A semicircular arch ring spanning north-south at x, extruded in x."""
    for j in range(segs):
        a0 = math.pi * j / segs
        a1 = math.pi * (j + 1) / segs

        def p(rr, aa, nn):
            return (x + normal * nn, cy + rr * math.cos(aa),
                    zspring + rr * math.sin(aa))
        lo = [p(half, a0, 0.0), p(half, a1, 0.0),
              p(half + thick, a1, 0.0), p(half + thick, a0, 0.0)]
        hi = [(xx + normal * depth, yy, zz) for xx, yy, zz in lo]
        m.prism(lo, hi, mat)


def cloak_bridge(m, lod, stone, wood, tile):
    """The Plastovy most: three pier-and-arch tiers under a roofed gallery,
    spanning the gorge notch; simplified arched mass (the brief allows it)."""
    cx, cy, ln, wd = BRIDGE
    g = terr(cx, cy)
    tiers = 3
    for t in range(tiers):
        z = g + 1.5 + t * 4.2
        h = 4.2
        # piers across the span
        n = (5, 4, 3)[lod]
        for k in range(n + 1):
            y = cy - ln / 2 + ln * k / n
            m.block(cx, y, g - 6.0, wd * .8, 1.6, (z + h) - (g - 6.0), stone)
        if lod < 2:
            # semicircular arched openings between the piers
            for k in range(n):
                ya = cy - ln / 2 + ln * k / n
                yb = cy - ln / 2 + ln * (k + 1) / n
                half = (yb - ya) * .5 - .30
                if half <= 0:
                    continue
                arch_span(m, cx - wd * .40, (ya + yb) / 2, z + .15, half,
                          .30, wd * .35, stone, segs=5)
                arch_span(m, cx + wd * .40, (ya + yb) / 2, z + .15, half,
                          .30, wd * .35, stone, segs=5)
        # deck slab over the piers
        m.block(cx, cy, z + h, wd, ln, .7, stone)
    # roofed gallery on top, on an open colonnade
    zg = g + 1.5 + tiers * 4.2 + .7
    m.block(cx, cy, zg, wd * .55, ln * .90, 3.2, wood)
    if lod < 2:
        n_col = (10, 6)[lod]
        for k in range(n_col + 1):
            y = cy - ln * .44 + ln * .88 * k / n_col
            for s in (-1, 1):
                m.block(cx + s * wd * .36, y, zg, .36, .36, 3.2, wood)
                m.block(cx + s * wd * .36, y, zg + .10, .42, .42, .22, stone)
        # gallery rail
        for s in (-1, 1):
            m.beam((cx + s * wd * .36, cy - ln * .44, zg + 1.15),
                   (cx + s * wd * .36, cy + ln * .44, zg + 1.15),
                   .14, wood, depth=.20)
    m.block(cx, cy, zg + 3.2, wd, ln, .5, wood)
    ridge_roof(m, [(cx - wd / 2, cy - ln / 2), (cx + wd / 2, cy - ln / 2),
                   (cx + wd / 2, cy + ln / 2), (cx - wd / 2, cy + ln / 2)],
               zg + 3.7, 2.6, tile)


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.402, .386, .350), trim=(.430, .414, .392),
                     roof=(.400, .175, .100))
    tile = material("Krumlov tile", (.400, .175, .100), .9, double_sided=True)
    a.copper = material("Krumlov copper", (.195, .365, .305), .7,
                        double_sided=True)
    a.pastel = material("Krumlov pastel render", (.425, .392, .352), .92,
                        double_sided=True)
    a.rock = material("Krumlov hill rock", (.195, .176, .150), .95,
                      double_sided=True)
    a.rock_dk = material("Krumlov spur rock", (.138, .122, .108), .95,
                         double_sided=True)
    a.grey = material("Krumlov grey facade", (.398, .390, .378), .93,
                      double_sided=True)
    a.ochre = material("Krumlov ochre facade", (.420, .388, .328), .93,
                       double_sided=True)
    a.stone = material("Krumlov stone facade", (.402, .386, .350), .93,
                       double_sided=True)
    a.white = material("Krumlov white facade", (.430, .412, .385), .93,
                       double_sided=True)
    rock = a.rock
    grey, ochre, stone, white = a.grey, a.ochre, a.stone, a.white
    wood = material("Krumlov bridge timber", (.300, .220, .140), .9)

    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, 1.5), simplify(base_ring, 4.0))[lod]

    # ---- ground-following rock terrace (no podium, courtyards at grade) ----
    terrace(m, lod, ring, rock)

    # ---- roofed ranges seated on the sampled ground ------------------------
    facades = (ochre, white, stone, grey)
    for i, (walls, roofs, eaves) in enumerate(RANGES):
        poly = walls if walls[0] != walls[-1] else walls[:-1]
        ar = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2)
                 in zip(poly, poly[1:] + poly[:1])) / 2
        if ar > 0:
            poly = list(reversed(poly))     # helpers expect CW
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        g = terr(cx, cy)
        m.prism([(x, y, g - 10.0) for x, y in poly],
                [(x, y, g + eaves) for x, y in poly], facades[i % 4])
        for roof, rise in roofs:
            ridge_roof(m, roof, g + eaves, rise * 1.5, tile)
        if lod < 2:
            m.prism([(x, y, g + eaves - .5) for x, y in offset_ring(poly, .2)],
                    [(x, y, g + eaves + .05) for x, y in offset_ring(poly, .2)],
                    a.trim)
        # recessed courtyard/outer window bays and roof dormers
        range_facades(m, a, lod, poly, g, g + eaves, cx, cy)
        range_dormers(m, a, lod, poly, g, g + eaves, cx, cy)

    # ---- the castle tower on its spur above the Vltava --------------------
    tcx = sum(p[0] for p in TOWER_RING) / len(TOWER_RING)
    tcy = sum(p[1] for p in TOWER_RING) / len(TOWER_RING)
    tower(m, a, lod, TOWER_RING, 54.5, terr(tcx, tcy))

    # ---- the Cloak Bridge across the gorge notch --------------------------
    cloak_bridge(m, lod, stone, wood, tile)


if __name__ == "__main__":
    export("krumlov-castle", SIZE, build)
