"""Cesky Krumlov castle: the tower and the courtyard ranges on the castle hill.

The footprint is the pinned OSM castle-hill ring way/797155316 (pinned PBF
czech-republic-261201): a 420.5 x 171.0 m meander whose long edge bears
239.8 deg; coordinates are the game/check_fit frame (the model_rings.json
dump is left-handed, so y is flipped and the ring re-wound clockwise).  The
ring is the whole castle hill - lower castle, upper castle, theatre and the
baroque gardens - so the model extrudes it as a rock podium raised 16 m
above the pinned grade (the game pins model z=0 to the terrain at the ring
centroid and the 250 m DEM rises ~13 m across the hill) and
carries on it only what the brief asks to model faithfully: the castle
tower (way/39231600, Zamecka ver, building=tower, renaissance, cylinder,
height=54.5, roof:colour #6EBE9F, roof:shape=onion) and the lower-castle
courtyard ranges surveyed by the Czech heritage institute (cuzk:kn ways
39231549 Dolni hrad, 39231543 Nove purkrabstvi, 760005062 Archiv,
39231526 the baroque theatre, 39231539 Maselnice, 39233160 Konirny,
39231598 Stare purkrabstvi and the small court ranges 39231540/44/45/55/
61/66), each lofted from its pinned footprint to its tagged storey count.
The far western ranges (the former brewery and its neighbours inside the
ring), the southern garden sheds and the moat bridges are simplified to
bare podium terraces and are not modelled, as the brief allows; the 1884
"Grundriss der Burg Krumau" plan (public domain) and the river photographs
(licences in docs/assets-and-licensing.md) fix the massing: the court
ranges closing a square courtyard around the Dolni hrad, the long stable
range at the north-west, the theatre block at the east and the tower on
its spur above the Vltava with its rose sgraffito shaft, white renaissance
loggia and green copper onion dome.  en.wikipedia dates the first castle
to 1253 (Vitkovci), the Renaissance makeover to the Rosenbergs, the
burgrave's house to 1578, the Cloak Bridge to 1764 and the baroque theatre
to 1767; the 1944 silhouette is therefore Renaissance-Baroque, not Gothic.
Roofs are fold-free hips collapsed from convex splits of each footprint
(the OSM gabled tags would add end walls; the hip reads the same at range).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import dedupe, offset_ring, simplify, smooth_loop
from build_pernstejn_castle import ridge_roof
from czech_masonry import CzechMasonry
from landmark_mesh import export, material

SIZE = ([420.6, 171.0])
BASE = -22
# The game pins model z=0 to the terrain at the ring centroid, and the 250 m
# DEM rises ~13 m across the castle hill (490.8-505.3 m over the footprint),
# so the courtyard sits on a podium raised LIFT above the pinned grade and the
# ranges and tower stand on the podium, not in the slope.
LIFT = 16

# Pinned OSM castle-hill ring way/797155316, game-frame metres (0.1 m), CW.
RING = [[174.8, -1.3], [173.4, 4.7], [171.7, 4.3], [170.7, 8.9], [175.2, 9.9], [175.5, 8.8], [184.4, 10.9], [184.0, 14.1], [192.7, 15.8], [193.6, 12.8], [198.6, 13.8], [200.8, 8.2], [201.2, 7.2], [195.8, 3.0], [196.6, -0.5], [197.7, -5.0], [204.0, -32.1], [204.4, -33.7], [204.8, -35.3], [206.5, -43.0], [207.7, -48.7], [208.6, -48.5], [210.3, -56.0], [201.6, -57.9], [200.3, -58.2], [197.4, -59.0], [195.7, -52.7], [189.8, -54.2], [187.4, -54.8], [187.0, -50.4], [186.2, -50.0], [185.5, -46.8], [182.3, -47.4], [175.9, -48.9], [164.0, -50.5], [163.9, -51.7], [156.5, -52.5], [153.0, -52.3], [149.7, -51.6], [147.0, -50.7], [139.3, -47.8], [139.8, -43.7], [136.8, -41.0], [131.9, -40.6], [128.9, -40.2], [127.5, -40.1], [127.5, -41.9], [125.0, -41.9], [124.8, -41.1], [122.8, -41.0], [122.8, -39.5], [121.0, -39.3], [117.4, -38.9], [115.5, -38.7], [107.0, -37.9], [96.5, -36.5], [97.5, -44.5], [80.9, -50.7], [60.3, -55.6], [59.8, -53.0], [59.0, -53.2], [57.2, -48.1], [55.7, -48.4], [55.4, -50.1], [53.6, -49.6], [14.8, -53.4], [13.5, -53.5], [13.4, -52.3], [13.2, -50.5], [11.2, -50.4], [11.2, -48.9], [-7.0, -50.9], [-7.1, -52.8], [-11.4, -52.7], [-11.3, -50.6], [-13.0, -50.5], [-14.4, -50.4], [-15.7, -53.4], [-17.4, -58.0], [-26.6, -71.7], [-29.4, -76.0], [-35.5, -85.5], [-51.7, -82.4], [-52.9, -82.2], [-53.9, -82.0], [-55.0, -81.8], [-60.3, -80.8], [-66.7, -79.6], [-76.1, -77.8], [-96.2, -74.1], [-108.5, -71.8], [-124.7, -68.4], [-126.8, -79.4], [-145.7, -75.5], [-151.1, -74.4], [-151.6, -77.1], [-172.9, -72.3], [-172.2, -70.2], [-173.6, -69.7], [-174.3, -71.9], [-174.9, -73.4], [-178.5, -83.6], [-179.2, -85.5], [-191.9, -81.0], [-186.2, -65.1], [-187.4, -64.6], [-188.6, -64.1], [-189.5, -63.1], [-188.1, -61.8], [-186.3, -60.2], [-184.9, -59.1], [-188.2, -54.6], [-186.2, -53.5], [-187.0, -52.0], [-187.9, -50.3], [-190.9, -44.4], [-193.8, -38.4], [-195.8, -34.3], [-199.1, -25.6], [-200.2, -22.3], [-201.6, -18.5], [-202.5, -15.0], [-203.2, -12.4], [-205.1, -4.3], [-206.5, 1.3], [-206.8, 5.8], [-207.4, 14.1], [-207.2, 17.7], [-207.4, 21.5], [-207.3, 24.3], [-209.9, 23.8], [-210.0, 24.6], [-210.1, 25.2], [-210.2, 25.8], [-210.3, 26.9], [-208.7, 27.1], [-207.2, 27.3], [-206.8, 35.8], [-207.6, 35.9], [-206.5, 42.8], [-201.7, 48.4], [-201.2, 50.6], [-200.9, 52.7], [-200.6, 54.8], [-200.4, 57.5], [-195.7, 66.2], [-191.5, 68.2], [-194.0, 72.2], [-192.9, 73.7], [-189.5, 77.5], [-189.7, 77.8], [-187.8, 78.9], [-184.5, 80.4], [-184.4, 80.6], [-178.4, 81.3], [-170.1, 82.2], [-158.8, 83.4], [-148.9, 84.5], [-146.7, 84.8], [-143.2, 85.1], [-138.7, 85.5], [-138.2, 80.3], [-138.1, 77.7], [-137.2, 77.8], [-137.1, 74.8], [-136.6, 73.7], [-136.3, 73.4], [-134.7, 73.2], [-133.8, 73.4], [-133.4, 76.0], [-130.6, 81.7], [-130.0, 81.4], [-126.7, 81.3], [-122.7, 80.7], [-118.9, 80.2], [-120.1, 75.3], [-113.0, 73.3], [-110.5, 73.8], [-109.6, 73.6], [-109.4, 74.2], [-108.3, 74.0], [-108.5, 73.3], [-107.9, 73.1], [-108.5, 71.8], [-96.2, 65.6], [-93.8, 64.4], [-93.6, 65.3], [-92.1, 67.9], [-89.9, 70.6], [-84.1, 71.7], [-70.1, 71.6], [-64.2, 70.9], [-64.6, 59.7], [-65.0, 50.6], [-65.4, 38.8], [-60.5, 33.8], [-59.3, 35.3], [-57.4, 33.5], [-52.4, 39.2], [-12.5, 3.9], [-20.5, -5.2], [-20.3, -5.5], [-22.2, -9.2], [-26.8, -17.3], [-22.5, -18.6], [-21.3, -15.9], [-17.8, -17.4], [-18.5, -19.9], [-12.2, -22.6], [-10.5, -17.9], [2.9, -23.0], [4.4, -23.6], [4.8, -22.0], [17.4, -22.7], [18.0, -20.4], [20.4, -19.7], [21.9, -20.1], [39.8, -17.0], [54.1, -16.2], [54.2, -14.5], [57.6, -14.0], [58.0, -15.2], [70.1, -12.6], [91.6, -10.6], [95.9, -31.3], [107.7, -32.6], [111.6, -33.0], [113.7, -33.3], [118.0, -33.7], [120.5, -34.0], [122.9, -34.3], [122.7, -32.8], [127.9, -31.9], [128.1, -27.5], [169.9, -3.4]]

# Pinned cuzk:kn footprints: (walls, convex roof parts, eaves m).
TOWER_RING = [[-85.5, 54.4], [-86.6, 55.0], [-87.6, 55.7], [-88.4, 56.6], [-89.0, 57.6], [-89.4, 58.8], [-89.5, 60.0], [-89.4, 61.2], [-89.1, 62.3], [-88.6, 63.4], [-87.8, 64.3], [-86.9, 65.1], [-85.8, 65.6], [-84.7, 66.0], [-83.5, 66.1], [-82.3, 66.0], [-81.1, 65.6], [-80.1, 65.0], [-79.1, 64.2], [-78.4, 63.3], [-77.9, 62.2], [-77.6, 61.0], [-77.5, 59.9], [-77.6, 58.8], [-78.1, 57.4], [-78.9, 56.2], [-79.8, 55.3], [-80.8, 54.7], [-82.0, 54.3], [-83.2, 54.1], [-84.4, 54.2], [-85.5, 54.4]]
RANGES = [
    ([[-60.2, 30.1], [-59.6, 29.6], [-59.2, 29.2], [-27.5, 0.8], [-20.5, -5.2], [-12.5, 3.9], [-52.4, 39.2], [-57.4, 33.5], [-60.2, 30.1]], [[[[-57.4, 33.5], [-52.4, 39.2], [-12.5, 3.9], [-17.7, -2.0], [-57.7, 33.1]], 3.4],[[[-20.5, -5.2], [-27.5, 0.8], [-59.2, 29.2], [-60.2, 30.1], [-57.4, 33.5], [-12.5, 3.9]], 3.4]], 13.6),  # Dolni hrad (4 storeys)
    ([[-43.4, -40.0], [-69.6, -24.2], [-71.4, -23.1], [-73.2, -22.1], [-78.0, -19.2], [-90.2, -11.7], [-84.2, -1.0], [-43.7, -25.2], [-37.5, -28.8], [-37.2, -29.9], [-40.3, -35.1], [-41.1, -36.2], [-41.6, -37.1], [-43.4, -40.0]], [[[[-37.9, -31.1], [-86.5, -5.0], [-84.2, -1.0], [-37.5, -28.8], [-37.2, -29.9]], 2.72],[[[-39.7, -34.1], [-88.7, -9.0], [-86.5, -5.0], [-37.9, -31.1]], 2.72],[[[-43.4, -40.0], [-73.2, -22.1], [-78.0, -19.2], [-90.2, -11.7], [-84.2, -1.0], [-37.2, -29.9], [-40.3, -35.1]], 2.72]], 6.8),  # Nove purkrabstvi (2)
    ([[-90.2, -11.7], [-104.7, -3.2], [-103.5, -1.3], [-91.9, 16.9], [-91.0, 15.9], [-91.5, 15.2], [-83.5, 10.1], [-83.1, 10.7], [-81.8, 10.5], [-87.9, 1.2], [-84.2, -1.0], [-90.2, -11.7]], [[[[-99.1, -6.5], [-104.7, -3.2], [-103.5, -1.3], [-91.9, 16.9], [-85.2, 11.2]], 2.72],[[[-90.2, -11.7], [-99.1, -6.5], [-85.2, 11.2], [-81.8, 10.5], [-84.2, -1.0]], 2.72]], 6.8),  # Archiv (2)
    ([[187.4, -47.6], [186.3, -47.3], [186.2, -46.6], [185.5, -46.8], [182.3, -47.4], [175.9, -48.9], [164.0, -50.5], [163.9, -51.7], [156.5, -52.5], [153.0, -52.3], [149.7, -51.6], [147.0, -50.7], [139.3, -47.8], [139.8, -43.7], [139.9, -41.9], [140.3, -38.7], [140.5, -35.9], [140.6, -34.6], [153.7, -32.8], [154.8, -32.7], [155.8, -32.4], [177.9, -29.1], [181.8, -28.5], [177.4, -9.8], [180.5, -9.1], [197.7, -5.0], [204.0, -32.1], [204.4, -33.7], [204.8, -35.3], [206.5, -43.0], [187.4, -47.6]], [[[[140.1, -40.4], [140.6, -34.6], [177.4, -9.8], [197.7, -5.0], [197.9, -6.0]], 3.4],[[[139.6, -45.0], [139.9, -41.9], [140.6, -34.6], [197.7, -5.0], [198.9, -10.1], [180.1, -21.2]], 3.4],[[[139.3, -47.5], [139.8, -43.7], [177.4, -9.8], [198.9, -10.1], [199.4, -12.4], [180.6, -23.4], [168.3, -30.5]], 3.4],[[[145.8, -50.2], [139.3, -47.8], [139.8, -43.7], [177.4, -9.8], [199.4, -12.4], [202.4, -25.3]], 3.4],[[[145.0, -50.0], [139.3, -47.8], [202.4, -25.3], [204.1, -32.5]], 3.4],[[[149.7, -51.6], [147.0, -50.7], [139.3, -47.8], [202.4, -25.3], [204.8, -35.3], [205.1, -36.5]], 3.4],[[[153.3, -52.3], [153.0, -52.3], [149.7, -51.6], [149.7, -51.6], [204.8, -35.3], [205.9, -40.3]], 3.4],[[[156.5, -52.5], [153.0, -52.3], [205.9, -40.3], [206.5, -43.0], [187.4, -47.6], [163.9, -51.7]], 3.4]], 10.2),  # Baroque theatre (3)
    ([[-25.7, -32.7], [-28.7, -21.8], [-30.8, -21.9], [-34.0, -22.2], [-39.6, -22.6], [-37.5, -28.8], [-37.2, -29.9], [-34.7, -37.8], [-34.0, -39.6], [-33.6, -41.0], [-31.7, -46.8], [-22.2, -49.9], [-25.7, -32.7]], [[[[-30.8, -21.9], [-28.7, -21.8], [-25.7, -32.7], [-22.2, -49.9], [-26.6, -48.5], [-33.4, -22.1]], 2.72],[[[-22.2, -49.9], [-31.7, -46.8], [-34.7, -37.8], [-39.6, -22.6], [-30.8, -21.9]], 2.72]], 6.8),  # Maselnice (2)
    ([[-138.1, 77.7], [-137.2, 77.8], [-137.1, 74.8], [-136.6, 73.7], [-136.3, 73.4], [-136.4, 73.1], [-136.4, 72.9], [-139.6, 72.8], [-158.3, 70.9], [-163.5, 70.4], [-184.8, 68.0], [-185.2, 69.6], [-187.8, 78.9], [-184.5, 80.4], [-184.4, 80.6], [-178.4, 81.3], [-170.1, 82.2], [-158.8, 83.4], [-148.9, 84.5], [-146.7, 84.8], [-143.2, 85.1], [-138.7, 85.5], [-138.2, 80.3], [-138.1, 77.7]], [[[[-187.4, 77.3], [-187.8, 78.9], [-184.4, 80.6], [-178.4, 81.3], [-146.7, 84.8], [-138.7, 85.5], [-138.2, 80.3], [-138.1, 78.9]], 1.8],[[[-186.3, 73.7], [-187.8, 78.9], [-138.2, 80.3], [-137.2, 77.8], [-137.1, 76.0]], 1.8],[[[-184.8, 68.0], [-186.3, 73.7], [-137.2, 77.8], [-136.3, 73.4], [-136.4, 72.9]], 1.8]], 4.5),  # Konirny stables (1)
    ([[-124.3, 65.3], [-125.1, 54.2], [-136.0, 55.1], [-135.3, 62.0], [-134.8, 62.0], [-133.5, 70.5], [-133.3, 72.2], [-134.8, 72.6], [-134.7, 72.9], [-134.7, 73.2], [-133.8, 73.4], [-133.4, 76.0], [-130.6, 81.7], [-130.0, 81.4], [-126.7, 81.3], [-122.7, 80.7], [-118.9, 80.2], [-120.1, 75.3], [-113.0, 73.3], [-110.5, 73.8], [-109.6, 73.6], [-109.4, 74.2], [-108.3, 74.0], [-108.5, 73.3], [-107.9, 73.1], [-108.5, 71.8], [-109.0, 70.9], [-109.4, 70.0], [-115.5, 63.3], [-115.8, 63.6], [-116.3, 63.7], [-124.3, 65.3]], [[[[-133.6, 69.8], [-134.8, 72.6], [-134.7, 73.2], [-133.4, 76.0], [-130.6, 81.7], [-126.7, 81.3], [-118.9, 80.2], [-108.3, 74.0], [-108.0, 73.1]], 2.72],[[[-135.7, 58.3], [-135.3, 62.0], [-133.5, 70.5], [-108.5, 73.3], [-107.9, 73.1], [-108.5, 71.8], [-108.7, 71.4]], 2.72],[[[-125.1, 54.2], [-136.0, 55.1], [-135.7, 58.3], [-108.7, 71.4], [-109.4, 70.0], [-115.5, 63.3]], 2.72]], 6.8),  # Stare purkrabstvi (2)
    ([[-39.6, -22.6], [-43.7, -25.2], [-37.5, -28.8], [-39.6, -22.6]], [[[[-39.6, -22.6], [-43.7, -25.2], [-37.5, -28.8]], 2.4]], 6.0),  # court range
    ([[-71.4, -23.1], [-74.3, -27.6], [-76.0, -26.5], [-73.2, -22.1], [-71.4, -23.1]], [[[[-71.4, -23.1], [-74.3, -27.6], [-76.0, -26.5], [-73.2, -22.1]], 2.07]], 6.0),  # court range
    ([[-78.0, -19.2], [-79.0, -20.8], [-84.7, -17.4], [-86.7, -16.2], [-91.5, -13.5], [-90.2, -11.7], [-78.0, -19.2]], [[[[-79.0, -20.8], [-91.5, -13.5], [-90.2, -11.7], [-78.0, -19.2]], 2.4]], 6.0),  # court range
    ([[-93.8, -27.9], [-90.6, -22.5], [-94.1, -19.7], [-97.7, -25.0], [-93.8, -27.9]], [[[[-93.8, -27.9], [-90.6, -22.5], [-94.1, -19.7], [-97.7, -25.0]], 2.4]], 6.0),  # court range
    ([[-90.8, -29.9], [-85.9, -32.3], [-85.7, -32.0], [-82.7, -28.0], [-87.2, -25.2], [-90.8, -29.9]], [[[[-85.9, -32.3], [-90.8, -29.9], [-87.2, -25.2], [-82.7, -28.0]], 2.4]], 6.0),  # court range
    ([[-66.7, -79.6], [-76.1, -77.8], [-74.1, -66.3], [-73.7, -66.5], [-64.7, -68.1], [-66.7, -79.6]], [[[[-66.7, -79.6], [-76.1, -77.8], [-74.1, -66.3], [-64.7, -68.1]], 2.4]], 6.0),  # court range
]


def tower(m, a, lod, ring, h, z0=0.0):
    """The castle tower: polygonal shaft, renaissance loggia, copper dome.

    z0 lifts the whole tower onto the podium top (courtyard grade)."""
    sides = (12, 8, 6)[lod]
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    r = max(math.hypot(x - cx, y - cy) for x, y in ring)
    shaft_top = z0 + .40 * h
    loggia_top = shaft_top + .10 * h
    dome_top = z0 + .90 * h
    a.round_stage(cx, cy, [(z0, r * 1.06), (shaft_top, r)], a.rose, sides)
    # renaissance loggia: white colonnade band with a balustrade
    a.round_stage(cx, cy, [(shaft_top, r * 1.12), (shaft_top + .8, r * 1.12)],
                  a.trim, sides)
    a.round_stage(cx, cy, [(shaft_top + .8, r * .92), (loggia_top, r * .92)],
                  a.trim, sides)
    a.round_stage(cx, cy, [(loggia_top, r * 1.08), (loggia_top + .8, r * 1.08)],
                  a.trim, sides)
    if lod < 2:
        for i in range(sides):
            ang = math.tau * i / sides + math.pi / sides
            m.block(cx + r * .92 * math.cos(ang), cy + r * .92 * math.sin(ang),
                    shaft_top + .8, .5, .5, .10 * h - .8, a.rose)
    # green copper onion dome with lantern (OSM roof:shape=onion)
    a.round_stage(cx, cy, [(loggia_top + .8, r * .80),
                           (loggia_top + .8 + .06 * h, r * .95)],
                  a.copper, sides)
    a.round_stage(cx, cy, [(loggia_top + .8 + .06 * h, r * .95),
                           (loggia_top + .8 + .16 * h, r * .62)],
                  a.copper, sides)
    a.round_stage(cx, cy, [(loggia_top + .8 + .16 * h, r * .55),
                           (dome_top, r * .30)], a.copper, sides)
    if lod < 2:
        a.round_stage(cx, cy, [(dome_top, r * .26), (z0 + h, .06)],
                      a.copper, sides)


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.78, .73, .64), trim=(.86, .83, .76),
                     roof=(.55, .20, .10))
    tile = material("Krumlov tile", (.55, .20, .10), .9, double_sided=True)
    a.copper = material("Krumlov copper", (.33, .58, .48), .7,
                        double_sided=True)
    a.rose = material("Krumlov rose sgraffito", (.78, .60, .55), .92,
                      double_sided=True)
    rock = material("Krumlov hill rock", (.36, .33, .29), .95,
                    double_sided=True)
    grey = material("Krumlov grey facade", (.64, .63, .62), .93,
                    double_sided=True)
    ochre = material("Krumlov ochre facade", (.78, .70, .55), .93,
                     double_sided=True)
    stone = material("Krumlov stone facade", (.78, .73, .64), .93,
                     double_sided=True)
    court = material("Krumlov court paving", (.46, .42, .36), .95)

    base_ring = dedupe(RING)
    ring = (base_ring, simplify(base_ring, 1.5), simplify(base_ring, 4.0))[lod]

    # ---- castle-hill podium: the ring extruded LIFT above the pinned grade ----
    foot = offset_ring(smooth_loop(base_ring, iters=6), 1.0)
    m.prism([(x, y, BASE) for x, y in reversed(foot)],
            [(x, y, LIFT) for x, y in reversed(foot)], rock)
    inner = smooth_loop(offset_ring(ring, -2.5))
    m.prism([(x, y, LIFT - .5) for x, y in inner],
            [(x, y, LIFT + .15) for x, y in inner], court)

    # ---- courtyard ranges from their pinned footprints --------------------
    facades = (ochre, grey, stone, a.trim)
    for i, (walls, roofs, eaves) in enumerate(RANGES):
        poly = walls if walls[0] != walls[-1] else walls[:-1]
        ar = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2)
                 in zip(poly, poly[1:] + poly[:1])) / 2
        if ar > 0:
            poly = list(reversed(poly))     # helpers expect CW
        m.prism([(x, y, LIFT - 1.0) for x, y in poly],
                [(x, y, LIFT + eaves) for x, y in poly], facades[i % 4])
        for roof, rise in roofs:
            ridge_roof(m, roof, LIFT + eaves, rise, tile)
        if lod < 2:
            m.prism([(x, y, LIFT + eaves - .5) for x, y in offset_ring(poly, .2)],
                    [(x, y, LIFT + eaves + .05) for x, y in offset_ring(poly, .2)],
                    a.trim)

    # ---- the castle tower on its spur above the Vltava --------------------
    tower(m, a, lod, TOWER_RING, 54.5, LIFT)


if __name__ == "__main__":
    export("krumlov-castle", SIZE, build)
