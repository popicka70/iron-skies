"""Venetian Walls of Bergamo (Mura Venete, Città Alta, 1561-1588) — mid-1944 state (spec 0010 R13).

Constructed 1561-1588 by the Republic of Venice under Sforza Pallavicino and
Bonaiuto Lorini to fortify Bergamo Città Alta on its steep pre-Alpine ridge:
a ~5.5-6.2 km perimeter of battered Lombard grey-brown sandstone/limestone
artillery scarp walls, projecting polygonal bastions (baluardi) with a
continuous stone torus cordon moulding and low stone parapet (no medieval
crenellations), and four monumental Renaissance gates:
  - Porta San Giacomo (1592, pale pink-white Zandobbio marble triumphal-arch
    facade with four paired Doric columns, central triangular pediment, twin
    obelisks, and arched approach viaduct)
  - Porta Sant'Agostino (1574, eastern gatehouse with hipped terracotta roof)
  - Porta Sant'Alessandro (1560s, western gatehouse)
  - Porta San Lorenzo / Porta Garibaldi (1562-1627, northern gate)

1944 state decision:
- Bergamo escaped major strategic Allied bombing during WWII; the 16th-century
  Venetian walls, bastions, Rocca hilltop walls, San Vigilio bastion, and all
  four gates stood intact in mid-1944.

OSM anchor: way/30964149 (Porta San Giacomo, 9.134 x 19.050 m, grid bearing
130.6353 deg, H0 = 338.39 m MSL). Following the Smolensk Kremlin single-gate
anchor pattern (playbook section 7), Porta San Giacomo anchors the landmark and
collision box without blanketing Città Alta, while the mesh traces all 10
verified Città Alta ridge OSM historic=citywalls stretches (5,464 m total:
Venetian circuit + Rocca + San Vigilio bastion; excluding the unrelated 171 m
lower-town Muraine wall fragment) at local Copernicus GLO-30 ridge heights
with deep -22 m battered hillside footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (9.134, 19.050)
SCARP_TOP = 7.4       # Cordon level above local GLO-30 ridge sample
PARAPET_TOP = 8.8     # Low outer stone parapet top (no medieval merlons)
FOOTING = 24.0        # Deep downhill battered skirt for steep Città Alta slopes
INNER_TOP = 4.6       # Inner rampart width (+n uphill side)
OUTER_TOP = 1.6       # Outer cordon offset (-n downhill side)
BATTER = 0.20         # ~11.3 deg Venetian artillery scarp batter

# 4 monumental Venetian gates: (name, x, y, dz_from_H0, w, l, yaw_deg, style)
# In gate-local coordinates: X spans gate width (along wall), +Y faces OUTWARD/DOWNHILL.
GATES = [
    ('Porta San Giacomo', 0.0, 0.0, 0.0, 19.0, 9.1, -90.0, 'san_giacomo'),
    ("Porta Sant'Agostino", 208.6, 759.0, -15.3, 28.0, 22.0, -72.8, 'agostino'),
    ("Porta Sant'Alessandro", -711.8, 70.2, 60.9, 22.0, 18.0, -105.1, 'alessandro'),
    ('Porta San Lorenzo', -474.1, 407.8, 10.1, 10.0, 7.5, -15.2, 'lorenzo'),
]

CHAINS = [
    # chain 0 (59 pts, 1167 m, alps-1944 heights)
    [(-704.7, 56.5, 62.8), (-686.2, 51.1, 65.3), (-667.7, 45.7, 68.3), (-668.4, 40.0, 68.9), (-680.8, 42.0, 67.2), (-688.9, 34.9, 67.1), (-687.9, 15.9, 69.0), (-672.2, -0.3, 71.1), (-656.5, -16.6, 73.1), (-640.8, -32.9, 73.2), (-625.1, -49.2, 72.3), (-609.0, -57.4, 71.6), (-600.7, -53.6, 72.1), (-590.9, -74.5, 66.0), (-581.2, -95.3, 60.4), (-571.5, -116.1, 52.7), (-566.1, -140.2, 44.8), (-560.8, -164.2, 35.7), (-537.0, -155.0, 34.1), (-513.2, -145.7, 33.0), (-489.3, -136.4, 29.2), (-472.6, -125.3, 27.6), (-467.1, -115.5, 29.0), (-470.6, -107.9, 32.1), (-480.3, -103.1, 35.6), (-490.4, -104.5, 37.4), (-490.5, -94.8, 40.1), (-482.2, -89.7, 40.4), (-457.9, -85.4, 36.9), (-433.5, -81.1, 33.3), (-409.1, -76.8, 32.0), (-384.8, -72.5, 31.7), (-360.4, -68.2, 31.4), (-336.1, -63.9, 31.1), (-333.1, -85.0, 22.6), (-309.3, -84.9, 20.9), (-285.6, -84.9, 18.5), (-263.0, -78.9, 18.5), (-240.4, -73.0, 19.7), (-242.8, -48.2, 28.2), (-219.1, -46.5, 26.7), (-195.4, -44.8, 28.5), (-171.8, -43.1, 30.9), (-148.1, -41.4, 31.6), (-124.4, -39.7, 31.4), (-100.7, -38.0, 32.2), (-95.6, -42.4, 31.0), (-96.5, -65.3, 24.9), (-71.1, -70.2, 22.6), (-45.7, -75.2, 18.4), (-20.3, -80.2, 11.9), (5.0, -85.1, 9.3), (30.4, -90.1, 7.3), (28.1, -68.0, 3.1), (25.7, -45.9, -1.0), (23.4, -23.8, -4.4), (11.2, -24.4, 0.1), (4.2, -18.7, 1.9), (4.6, -9.5, 0.0)],
    # chain 1 (2 pts, 9 m, alps-1944 heights)
    [(218.7, 769.5, -17.8), (216.7, 778.1, -18.5)],
    # chain 2 (46 pts, 983 m, alps-1944 heights)
    [(4.6, 9.5, -3.9), (4.2, 37.2, -6.8), (3.8, 64.8, -8.1), (3.3, 92.5, -7.1), (2.9, 120.1, -3.6), (11.2, 122.6, -6.8), (21.4, 115.2, -11.6), (27.9, 117.4, -13.9), (37.4, 142.7, -15.1), (47.0, 168.0, -17.1), (56.5, 193.2, -19.5), (66.1, 218.5, -19.8), (75.6, 243.8, -21.0), (85.2, 269.0, -21.6), (94.7, 294.3, -22.0), (104.3, 319.6, -20.8), (113.8, 344.8, -20.8), (98.0, 354.2, -15.4), (98.2, 360.7, -14.7), (111.2, 383.6, -15.3), (124.1, 406.5, -16.2), (137.1, 429.4, -15.3), (150.1, 452.3, -14.3), (163.0, 475.1, -13.4), (176.0, 498.0, -12.9), (188.9, 520.9, -11.8), (201.9, 543.8, -10.6), (214.8, 566.6, -9.7), (236.4, 553.1, -13.7), (253.1, 569.5, -13.9), (269.8, 586.0, -13.9), (286.5, 602.4, -14.0), (303.2, 618.8, -14.7), (320.0, 635.2, -15.6), (307.2, 652.0, -15.9), (294.5, 668.9, -16.1), (281.8, 685.8, -16.2), (272.9, 689.5, -15.6), (263.8, 685.2, -14.3), (260.5, 676.8, -13.4), (261.3, 669.9, -13.1), (251.3, 667.1, -11.8), (244.8, 688.1, -12.3), (238.4, 709.0, -13.4), (231.9, 730.0, -14.6), (225.5, 751.0, -16.3)],
    # chain 3 (41 pts, 767 m, alps-1944 heights)
    [(-818.8, 272.1, 68.0), (-818.1, 263.3, 67.4), (-830.0, 255.6, 69.6), (-841.9, 247.9, 71.8), (-867.2, 256.2, 76.7), (-892.5, 264.6, 79.9), (-917.9, 272.9, 83.9), (-943.2, 281.3, 85.5), (-940.7, 258.4, 91.8), (-938.2, 235.5, 95.5), (-935.8, 212.6, 99.2), (-931.0, 206.0, 99.3), (-923.1, 207.0, 97.3), (-917.9, 211.7, 95.2), (-911.0, 208.4, 93.1), (-919.7, 188.2, 96.7), (-928.4, 167.9, 99.3), (-937.1, 147.7, 101.9), (-948.2, 152.0, 104.7), (-957.5, 133.7, 107.7), (-966.8, 115.4, 109.7), (-976.0, 97.2, 112.1), (-961.8, 88.3, 107.1), (-947.6, 79.4, 101.8), (-966.0, 76.9, 106.7), (-962.8, 55.6, 100.8), (-959.6, 34.2, 93.9), (-937.2, 40.0, 91.4), (-914.9, 45.9, 87.1), (-892.5, 51.7, 83.3), (-870.2, 57.5, 77.8), (-878.2, 48.0, 79.6), (-876.9, 37.8, 77.9), (-866.7, 33.8, 75.9), (-843.1, 37.0, 70.5), (-819.4, 40.3, 65.6), (-795.8, 43.6, 63.1), (-772.1, 46.8, 62.7), (-767.3, 70.4, 61.6), (-746.1, 66.2, 61.3), (-724.8, 62.0, 61.5)],
    # chain 4 (32 pts, 478 m, alps-1944 heights)
    [(-23.4, 402.1, 43.7), (-27.9, 418.1, 46.0), (-24.2, 437.2, 45.4), (-14.3, 434.6, 41.8), (-13.8, 446.4, 41.4), (-17.0, 447.2, 42.6), (-14.6, 457.3, 41.4), (-27.4, 458.9, 43.7), (-31.4, 456.3, 45.2), (-48.0, 455.4, 48.7), (-66.8, 464.8, 50.8), (-85.7, 474.1, 51.5), (-104.5, 483.4, 49.8), (-123.3, 492.7, 48.5), (-137.5, 489.6, 52.2), (-151.8, 486.6, 54.2), (-169.8, 475.9, 58.9), (-187.9, 465.2, 62.4), (-179.8, 456.1, 65.5), (-174.9, 456.6, 66.4), (-167.4, 443.9, 67.9), (-160.0, 431.1, 68.2), (-155.9, 433.5, 69.0), (-132.9, 419.5, 69.2), (-110.0, 405.5, 65.5), (-99.0, 395.9, 63.7), (-94.4, 400.1, 63.2), (-78.1, 385.3, 58.7), (-61.9, 370.4, 52.8), (-50.3, 383.6, 51.4), (-38.7, 396.9, 48.5), (-28.2, 400.3, 45.2)],
    # chain 5 (45 pts, 908 m, alps-1944 heights)
    [(60.4, 777.5, -0.2), (46.3, 768.4, -1.0), (32.1, 759.3, -2.0), (11.3, 741.9, -2.8), (-9.4, 724.4, -3.4), (-30.2, 707.0, -2.4), (-45.5, 722.6, -5.7), (-35.5, 734.5, -7.3), (-34.3, 739.8, -8.2), (-36.4, 746.6, -9.7), (-43.4, 751.0, -10.9), (-69.7, 750.8, -11.8), (-96.0, 750.5, -12.3), (-122.3, 750.3, -11.6), (-148.6, 750.0, -10.2), (-174.9, 749.8, -9.4), (-176.0, 726.5, -4.2), (-177.1, 703.2, 1.0), (-178.3, 679.9, 5.2), (-179.4, 656.6, 8.8), (-180.5, 633.3, 13.3), (-197.1, 616.1, 15.2), (-213.6, 599.0, 16.4), (-230.2, 581.8, 17.9), (-246.8, 564.6, 19.8), (-263.3, 547.5, 22.0), (-282.5, 540.7, 21.4), (-301.7, 534.0, 20.8), (-320.8, 527.3, 20.6), (-325.7, 536.7, 17.8), (-313.9, 546.2, 16.0), (-316.6, 556.2, 13.1), (-320.6, 558.1, 12.3), (-346.9, 555.4, 11.6), (-373.3, 552.7, 12.2), (-382.1, 532.4, 16.3), (-391.0, 512.2, 17.9), (-399.8, 491.9, 19.3), (-390.4, 474.0, 22.1), (-381.0, 456.1, 24.9), (-399.4, 443.0, 21.2), (-417.8, 429.9, 17.6), (-436.1, 416.9, 16.6), (-454.5, 403.8, 15.4), (-469.2, 409.6, 10.6)],
    # chain 6 (23 pts, 372 m, alps-1944 heights)
    [(218.4, 913.3, -23.6), (216.5, 904.7, -23.1), (225.0, 898.7, -24.3), (222.5, 895.0, -23.8), (202.0, 897.9, -20.6), (181.4, 900.9, -18.6), (160.9, 903.9, -17.8), (162.1, 910.8, -19.1), (169.9, 912.2, -19.5), (174.4, 916.1, -20.2), (175.0, 922.8, -21.0), (152.6, 938.6, -22.1), (130.2, 954.3, -24.0), (116.6, 933.3, -19.8), (103.1, 912.3, -13.7), (89.6, 891.3, -8.5), (76.1, 870.3, -3.9), (62.6, 849.3, -1.8), (49.1, 828.3, -1.9), (49.2, 822.4, -1.7), (53.9, 818.9, -1.4), (57.2, 798.2, -0.3), (60.4, 777.5, -0.2)],
    # chain 7 (15 pts, 267 m, alps-1944 heights)
    [(216.7, 778.1, -18.5), (209.3, 802.7, -18.9), (201.9, 827.2, -18.8), (214.1, 830.7, -20.9), (221.7, 816.2, -21.4), (231.2, 811.1, -22.6), (238.0, 813.1, -23.8), (241.3, 817.9, -24.5), (248.3, 844.3, -26.7), (255.3, 870.8, -28.4), (262.2, 897.3, -30.0), (269.2, 923.7, -31.0), (267.7, 925.6, -30.7), (243.0, 919.4, -26.9), (218.4, 913.3, -23.6)],
    # chain 8 (5 pts, 55 m, alps-1944 heights)
    [(-1310.6, -211.7, 155.0), (-1303.7, -223.4, 151.2), (-1292.5, -233.3, 145.9), (-1281.2, -243.2, 140.9), (-1269.9, -244.1, 136.1)],
    # chain 10 (21 pts, 459 m, alps-1944 heights)
    [(-477.4, 411.8, 8.5), (-493.4, 415.9, 4.8), (-509.5, 419.9, 1.5), (-515.5, 439.3, -1.3), (-521.5, 458.6, -3.4), (-527.4, 478.0, -6.7), (-550.8, 480.9, -0.2), (-574.1, 483.8, 8.0), (-597.4, 486.6, 17.6), (-620.7, 489.5, 24.2), (-634.5, 467.6, 31.5), (-648.3, 445.6, 36.5), (-662.1, 423.7, 38.9), (-675.9, 401.7, 39.2), (-689.6, 379.8, 39.1), (-703.4, 357.8, 39.5), (-721.9, 375.8, 49.1), (-737.6, 359.7, 51.5), (-753.4, 343.5, 54.3), (-769.1, 327.3, 57.3), (-784.9, 311.2, 60.5)],
]


def _rot(gx, gy, yaw_rad, lx, ly):
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    return gx + lx * c - ly * s, gy + lx * s + ly * c


def _gate_box(m, gx, gy, gz, yaw, x0, x1, y0, y1, z0, z1, mat):
    pts = [
        _rot(gx, gy, yaw, x0, y0),
        _rot(gx, gy, yaw, x1, y0),
        _rot(gx, gy, yaw, x1, y1),
        _rot(gx, gy, yaw, x0, y1),
    ]
    lo = [(p[0], p[1], gz + z0) for p in pts]
    hi = [(p[0], p[1], gz + z1) for p in pts]
    m.prism(lo, hi, mat)


def _gate_taper(m, gx, gy, gz, yaw, x0, x1, y0, y1, tx0, tx1, ty0, ty1, z0, z1, mat):
    lo_pts = [
        _rot(gx, gy, yaw, x0, y0),
        _rot(gx, gy, yaw, x1, y0),
        _rot(gx, gy, yaw, x1, y1),
        _rot(gx, gy, yaw, x0, y1),
    ]
    hi_pts = [
        _rot(gx, gy, yaw, tx0, ty0),
        _rot(gx, gy, yaw, tx1, ty0),
        _rot(gx, gy, yaw, tx1, ty1),
        _rot(gx, gy, yaw, tx0, ty1),
    ]
    m.prism([(p[0], p[1], gz + z0) for p in lo_pts],
            [(p[0], p[1], gz + z1) for p in hi_pts], mat)


def add_wall_segment(m, p0, p1, lod, scarp_stone, scarp_dark, cordon_stone, rampart_earth):
    """Terrain-following battered Venetian artillery scarp segment between p0 and p1.

    OSM winding verified against Copernicus GLO-30: left (+n) is uphill/inside
    Città Alta, right (-n) is downhill/outside facing the Lombard plain.
    """
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    dx, dy = x1 - x0, y1 - y0
    seg_len = math.hypot(dx, dy)
    if seg_len < 1.2:
        return
    ux, uy = dx / seg_len, dy / seg_len
    # +n = uphill (inside Città Alta), -n = downhill (outside scarp face)
    nx, ny = -uy, ux
    ext = min(0.95, seg_len * 0.25)
    ax, ay = x0 - ux * ext, y0 - uy * ext
    bx, by = x1 + ux * ext, y1 + uy * ext

    def quad(za, zb, off_out, off_in):
        # off_out is negative (downhill, -n); off_in is positive (uphill, +n)
        return [
            (ax + nx * off_out, ay + ny * off_out, za),
            (bx + nx * off_out, by + ny * off_out, zb),
            (bx + nx * off_in,  by + ny * off_in,  zb),
            (ax + nx * off_in,  ay + ny * off_in,  za),
        ]

    h_scarp = SCARP_TOP + FOOTING
    outer_foot = -(OUTER_TOP + h_scarp * BATTER)

    if lod == 2:
        # Single battered Venetian scarp prism per segment at LOD2
        m.prism(quad(z0 - FOOTING, z1 - FOOTING, outer_foot, INNER_TOP),
                quad(z0 + PARAPET_TOP, z1 + PARAPET_TOP, -OUTER_TOP, INNER_TOP),
                scarp_stone)
        return

    # 1. Deep battered stone scarp (downhill face slopes inward at ~11.3 deg)
    z_mid0, z_mid1 = z0 - 6.0, z1 - 6.0
    outer_mid = -(OUTER_TOP + (SCARP_TOP + 6.0) * BATTER)
    if lod == 0:
        # Lower weathered dark base skirt into hillside + upper ashlar scarp
        m.prism(quad(z0 - FOOTING, z1 - FOOTING, outer_foot, INNER_TOP),
                quad(z_mid0, z_mid1, outer_mid, INNER_TOP), scarp_dark)
        m.prism(quad(z_mid0, z_mid1, outer_mid, INNER_TOP),
                quad(z0 + SCARP_TOP, z1 + SCARP_TOP, -OUTER_TOP, INNER_TOP), scarp_stone)
    else:
        m.prism(quad(z0 - FOOTING, z1 - FOOTING, outer_foot, INNER_TOP),
                quad(z0 + SCARP_TOP, z1 + SCARP_TOP, -OUTER_TOP, INNER_TOP), scarp_stone)

    # 2. Projecting horizontal stone torus cordon along outer crest (LOD0)
    if lod == 0:
        m.prism(quad(z0 + SCARP_TOP - 0.55, z1 + SCARP_TOP - 0.55, -(OUTER_TOP + 0.42), -(OUTER_TOP - 0.35)),
                quad(z0 + SCARP_TOP + 0.15, z1 + SCARP_TOP + 0.15, -(OUTER_TOP + 0.36), -(OUTER_TOP - 0.35)),
                cordon_stone)

    # 3. Low continuous outer stone parapet wall (no medieval merlons)
    m.prism(quad(z0 + SCARP_TOP, z1 + SCARP_TOP, -(OUTER_TOP + 0.08), -(OUTER_TOP - 0.85)),
            quad(z0 + PARAPET_TOP, z1 + PARAPET_TOP, -(OUTER_TOP - 0.02), -(OUTER_TOP - 0.80)),
            cordon_stone if lod == 0 else scarp_stone)

    # 4. Grass/earth rampart walk (terreplein) behind parapet on the uphill side
    if lod == 0:
        m.prism(quad(z0 + SCARP_TOP - 0.25, z1 + SCARP_TOP - 0.25, -(OUTER_TOP - 0.80), INNER_TOP + 0.6),
                quad(z0 + SCARP_TOP + 0.15, z1 + SCARP_TOP + 0.15, -(OUTER_TOP - 0.80), INNER_TOP + 0.1),
                rampart_earth)


def add_bastion_corner(m, px, py, pz, ox, oy, lod, scarp_stone, cordon_stone):
    """Chamfered battered stone bastion shoulder/buttress at sharp outward salient corners."""
    if lod == 2:
        return
    # Octagonal battered bastion drum centred slightly outward along bisector (ox, oy)
    cx, cy = px + ox * 2.2, py + oy * 2.2
    r_top = 4.2
    r_bot = 4.2 + (SCARP_TOP + FOOTING) * BATTER * 0.65
    n = 8 if lod == 0 else 6
    lo = []
    hi = []
    for k in range(n):
        a = 2.0 * math.pi * k / n
        ca, sa = math.cos(a), math.sin(a)
        lo.append((cx + r_bot * ca, cy + r_bot * sa, pz - FOOTING))
        hi.append((cx + r_top * ca, cy + r_top * sa, pz + PARAPET_TOP - 0.15))
    m.prism(lo, hi, scarp_stone)
    if lod == 0:
        # Cordon ring cap
        c_lo = [(cx + (r_top + 0.42) * math.cos(2.0 * math.pi * k / n),
                 cy + (r_top + 0.42) * math.sin(2.0 * math.pi * k / n),
                 pz + SCARP_TOP - 0.45) for k in range(n)]
        c_hi = [(p[0], p[1], pz + SCARP_TOP + 0.18) for p in c_lo]
        m.prism(c_lo, c_hi, cordon_stone)


def add_porta_san_giacomo(m, gx, gy, gz, w, l, yaw_deg, lod,
                          zandobbio, scarp_stone, scarp_dark, cordon_stone, dark_arch):
    """Porta San Giacomo (1592): pale Zandobbio marble triumphal-arch facade,
    4 pairs of Doric columns, central pediment, twin obelisks, and approach viaduct."""
    yaw = math.radians(yaw_deg)
    hw, hl = w * 0.5, l * 0.5  # 9.5 m half-width, 4.55 m half-depth

    # 1. Deep rusticated stone substructure into the steep south slope
    _gate_taper(m, gx, gy, gz, yaw,
                -(hw + 1.2), hw + 1.2, -(hl + 0.6), hl + 2.4,
                -hw, hw, -hl, hl + 0.3, -18.0, 0.4, scarp_dark)

    # 2. Main pale Zandobbio marble triumphal gatehouse body
    _gate_box(m, gx, gy, gz, yaw, -hw, hw, -hl, hl, 0.2, 9.2, zandobbio)
    # Projecting classical entablature & cornice
    _gate_box(m, gx, gy, gz, yaw, -(hw + 0.55), hw + 0.55, -(hl + 0.35), hl + 0.75, 9.0, 10.35, zandobbio)

    # 3. Central attic panel + triangular pediment
    _gate_box(m, gx, gy, gz, yaw, -3.7, 3.7, -hl * 0.75, hl + 0.25, 10.35, 13.85, zandobbio)
    # Triangular pediment (tapered ridge along X)
    _gate_taper(m, gx, gy, gz, yaw,
                -4.3, 4.3, -hl * 0.85, hl + 0.65,
                -0.18, 0.18, -hl * 0.55, hl + 0.35, 13.85, 16.25, zandobbio)

    if lod < 2:
        # Concave side scroll/volute shoulders flanking central attic
        for s in (-1, 1):
            _gate_taper(m, gx, gy, gz, yaw,
                        s * 3.7 if s > 0 else -5.9,
                        s * 5.9 if s > 0 else -3.7,
                        -hl * 0.4, hl + 0.15,
                        s * 3.7 if s > 0 else -4.1,
                        s * 4.1 if s > 0 else -3.7,
                        -hl * 0.3, hl + 0.10, 10.35, 13.2, zandobbio)
        # Twin slender stone obelisks above outer column pairs (characteristic in 1900 photo)
        for sx in (-7.6, 7.6):
            _gate_box(m, gx, gy, gz, yaw, sx - 0.65, sx + 0.65, hl - 0.85, hl + 0.45, 10.35, 11.4, zandobbio)
            _gate_taper(m, gx, gy, gz, yaw,
                        sx - 0.48, sx + 0.48, hl - 0.68, hl + 0.28,
                        sx - 0.11, sx + 0.11, hl - 0.31, hl - 0.09, 11.4, 15.1, zandobbio)
        # Recessed dark central gateway arch + two flanking pedestrian arches on outer (+Y) face
        _gate_box(m, gx, gy, gz, yaw, -2.15, 2.15, hl - 0.9, hl + 0.18, 0.2, 6.2, dark_arch)
        _gate_box(m, gx, gy, gz, yaw, -2.15, 2.15, -(hl + 0.15), -hl + 0.8, 0.2, 5.8, dark_arch)
        for sx in (-5.5, 5.5):
            _gate_box(m, gx, gy, gz, yaw, sx - 0.85, sx + 0.85, hl - 0.5, hl + 0.14, 0.2, 3.8, dark_arch)

    if lod == 0:
        # Four pairs of engaged Doric half-columns across the outer (+Y) marble facade
        for cx in (-8.5, -6.9, -4.05, -2.75, 2.75, 4.05, 6.9, 8.5):
            _gate_box(m, gx, gy, gz, yaw, cx - 0.48, cx + 0.48, hl - 0.1, hl + 0.72, 0.2, 1.35, zandobbio)
            _gate_box(m, gx, gy, gz, yaw, cx - 0.38, cx + 0.38, hl - 0.05, hl + 0.62, 1.35, 8.45, zandobbio)
            _gate_box(m, gx, gy, gz, yaw, cx - 0.50, cx + 0.50, hl - 0.10, hl + 0.74, 8.45, 9.0, zandobbio)
        # Recessed inscription/Lion plaque above central arch & attic coat-of-arms frame
        _gate_box(m, gx, gy, gz, yaw, -2.1, 2.1, hl + 0.02, hl + 0.22, 6.65, 8.55, cordon_stone)
        _gate_box(m, gx, gy, gz, yaw, -2.2, 2.2, hl + 0.18, hl + 0.36, 10.9, 13.3, cordon_stone)
        # Descending arched stone approach viaduct extending outward (+Y) down the slope
        # Slopes gently from z=0.1 at gate threshold down to z=-2.4 at +18m to meet hillside road
        va_lo = [
            _rot(gx, gy, yaw, -3.4, hl + 0.1),
            _rot(gx, gy, yaw,  3.4, hl + 0.1),
            _rot(gx, gy, yaw,  3.4, hl + 18.0),
            _rot(gx, gy, yaw, -3.4, hl + 18.0),
        ]
        va_hi = [
            _rot(gx, gy, yaw, -3.1, hl + 0.1),
            _rot(gx, gy, yaw,  3.1, hl + 0.1),
            _rot(gx, gy, yaw,  3.1, hl + 17.6),
            _rot(gx, gy, yaw, -3.1, hl + 17.6),
        ]
        m.prism(
            [(va_lo[0][0], va_lo[0][1], gz - 14.0), (va_lo[1][0], va_lo[1][1], gz - 14.0),
             (va_lo[2][0], va_lo[2][1], gz - 18.0), (va_lo[3][0], va_lo[3][1], gz - 18.0)],
            [(va_hi[0][0], va_hi[0][1], gz + 0.1),  (va_hi[1][0], va_hi[1][1], gz + 0.1),
             (va_hi[2][0], va_hi[2][1], gz - 2.4),  (va_hi[3][0], va_hi[3][1], gz - 2.4)],
            scarp_stone,
        )
        for sx in (-3.1, 2.48):
            p0 = _rot(gx, gy, yaw, sx, hl + 0.1)
            p1 = _rot(gx, gy, yaw, sx + 0.62, hl + 0.1)
            p2 = _rot(gx, gy, yaw, sx + 0.62, hl + 17.4)
            p3 = _rot(gx, gy, yaw, sx, hl + 17.4)
            m.prism(
                [(p0[0], p0[1], gz + 0.0), (p1[0], p1[1], gz + 0.0),
                 (p2[0], p2[1], gz - 2.5), (p3[0], p3[1], gz - 2.5)],
                [(p0[0], p0[1], gz + 1.05), (p1[0], p1[1], gz + 1.05),
                 (p2[0], p2[1], gz - 1.45), (p3[0], p3[1], gz - 1.45)],
                cordon_stone,
            )


def add_venetian_gate(m, gx, gy, gz, w, l, yaw_deg, style, lod,
                      gate_stone, scarp_dark, cordon_stone, tile_roof, dark_arch):
    """Porta Sant'Agostino, Porta Sant'Alessandro, and Porta San Lorenzo."""
    yaw = math.radians(yaw_deg)
    hw, hl = w * 0.5, l * 0.5
    h_wall = 10.2 if style == "agostino" else (9.6 if style == "alessandro" else 8.8)

    # Deep downhill masonry base skirt
    _gate_taper(m, gx, gy, gz, yaw,
                -(hw + 1.0), hw + 1.0, -(hl + 0.8), hl + 2.2,
                -hw, hw, -hl, hl, -18.0, 0.3, scarp_dark)
    # Main stone gatehouse block
    _gate_box(m, gx, gy, gz, yaw, -hw, hw, -hl, hl, 0.1, h_wall, gate_stone)
    # Stone cornice
    _gate_box(m, gx, gy, gz, yaw, -(hw + 0.45), hw + 0.45, -(hl + 0.45), hl + 0.55,
              h_wall - 0.2, h_wall + 0.65, cordon_stone)
    # Hipped Lombard terracotta guardhouse roof
    roof_h = 3.8 if style != "lorenzo" else 2.2
    _gate_taper(m, gx, gy, gz, yaw,
                -(hw + 0.2), hw + 0.2, -(hl + 0.2), hl + 0.2,
                -hw * 0.55, hw * 0.55, -0.3, 0.3, h_wall + 0.65, h_wall + 0.65 + roof_h, tile_roof)

    if lod < 2:
        # Outer (+Y) and inner (-Y) recessed dark arched portals
        aw = min(2.4, hw * 0.32)
        _gate_box(m, gx, gy, gz, yaw, -aw, aw, hl - 0.8, hl + 0.16, 0.1, 5.8, dark_arch)
        _gate_box(m, gx, gy, gz, yaw, -aw, aw, -(hl + 0.16), -hl + 0.8, 0.1, 5.6, dark_arch)
        # Flanking Renaissance facade pilasters on outer (+Y) face
        if lod == 0:
            n_pil = 4 if style != "lorenzo" else 2
            for k in range(n_pil):
                fx = -hw * 0.82 + (2.0 * hw * 0.82) * k / max(1, n_pil - 1)
                if abs(fx) < aw + 0.4:
                    continue
                _gate_box(m, gx, gy, gz, yaw, fx - 0.42, fx + 0.42, hl - 0.05, hl + 0.50,
                          0.2, h_wall - 0.2, cordon_stone)


def build(m, lod):
    scarp_stone   = material("BergamoScarpStone",   (0.29, 0.27, 0.23), roughness=0.86)
    scarp_dark    = material("BergamoScarpDark",    (0.19, 0.18, 0.15), roughness=0.90)
    cordon_stone  = material("BergamoCordonStone",  (0.42, 0.40, 0.35), roughness=0.80)
    rampart_earth = material("BergamoRampartEarth", (0.20, 0.23, 0.15), roughness=0.92)
    zandobbio     = material("BergamoZandobbio",    (0.50, 0.46, 0.41), roughness=0.74)
    gate_stone    = material("BergamoGateStone",    (0.39, 0.36, 0.31), roughness=0.82)
    tile_roof     = material("BergamoGateRoof",     (0.34, 0.18, 0.12), roughness=0.84)
    dark_arch     = material("BergamoDarkArch",     (0.07, 0.06, 0.06), roughness=0.95)

    # 1. All 10 verified Città Alta ridge wall chains (5,464 m)
    for chain in CHAINS:
        npts = len(chain)
        for i in range(npts - 1):
            add_wall_segment(m, chain[i], chain[i + 1], lod,
                             scarp_stone, scarp_dark, cordon_stone, rampart_earth)
        # Add battered bastion drums at sharp outward salient angles (baluardi)
        for i in range(1, npts - 1):
            p0, p1, p2 = chain[i - 1], chain[i], chain[i + 1]
            dx0, dy0 = p1[0] - p0[0], p1[1] - p0[1]
            dx1, dy1 = p2[0] - p1[0], p2[1] - p1[1]
            l0, l1 = math.hypot(dx0, dy0), math.hypot(dx1, dy1)
            if l0 < 4.0 or l1 < 4.0:
                continue
            u0x, u0y = dx0 / l0, dy0 / l0
            u1x, u1y = dx1 / l1, dy1 / l1
            dot = max(-1.0, min(1.0, u0x * u1x + u0y * u1y))
            cross = u0x * u1y - u0y * u1x
            ang = math.degrees(math.acos(dot))
            # Outward salient when wall bends left (toward +n inside Città Alta) by > 38 deg
            if cross > 0.0 and ang > 38.0:
                # Outward bisector points roughly toward (-u0y + -u1y, u0x + u1x) inverted
                n0x, n0y = u0y, -u0x   # -n (outward) of seg 0
                n1x, n1y = u1y, -u1x   # -n (outward) of seg 1
                bx, by = n0x + n1x, n0y + n1y
                bl = math.hypot(bx, by)
                if bl > 1e-3:
                    add_bastion_corner(m, p1[0], p1[1], p1[2], bx / bl, by / bl,
                                       lod, scarp_stone, cordon_stone)

    # 2. The four monumental Venetian city gates
    for _name, gx, gy, gz, gw, gl, gyaw, style in GATES:
        if style == "san_giacomo":
            add_porta_san_giacomo(m, gx, gy, gz, gw, gl, gyaw, lod,
                                  zandobbio, scarp_stone, scarp_dark, cordon_stone, dark_arch)
        else:
            add_venetian_gate(m, gx, gy, gz, gw, gl, gyaw, style, lod,
                              gate_stone, scarp_dark, cordon_stone, tile_roof, dark_arch)


if __name__ == "__main__":
    export("bergamo-citta-alta-walls", SIZE, build)
