"""Novgorod Kremlin (Detinets) and its nine surviving towers — January 1944 ruin.

The brick-and-limestone fortress on the Volkhov hill: 1,487 m of walls 8-15 m
high and 3.6-6.5 m thick, 12.1 ha, nine surviving towers of the fifteenth-
century twelve, the tallest (Kukui) 41 m (Novgorod museum; culture.ru;
ru.wikipedia "Новгородский детинец").  Occupied 15/19 August 1941, liberated
20 January 1944.  The 1944 survey records the wall "with a huge hole", the
Spasskaya tower, the belfry and the museum half-ruined; the Kukryniksy saw the
wall breach and the stripped St Sophia dome from across the Volkhov.  The
model therefore shows a breached curtain, Spasskaya and Kukui open-topped, the
other towers standing under weathered caps.  The interior buildings and St
Sophia stay generic; St Sophia is a separate authored entry.

Anchor: way/26333895 (historic=castle, Q1277545), the wall ring; oriented
envelope 588.779 x 286.983 m, long edge bearing 348.9786 deg.  Wall walk
heights are baked from the GLO-90 ground (H0 = 33.253 m MSL); footings reach
below the lowest ring sample.  The hidden yard slab is buried.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from nw_walls import band, cap, crenellate, orient_cw, offset_equal

SIZE = (588.779, 286.983)
BASE = -10.0
WALL_W = 7.0
WALL_H = 11.5
RING = [
    (-248.58, -138.32, -8.08), (-264.31, -129.92, -7.8), (-268.19, -133.86, -8.24), (-279.22, -122.95, -7.77),
    (-275.86, -119.55, -7.36), (-280.54, -113.26, -7.05), (-286.86, -102.43, -6.47), (-291.42, -85.85, -5.91),
    (-292.1, -60.99, -5.36), (-294.39, -60.97, -5.53), (-294.28, -45.45, -5.18), (-291.17, -45.49, -4.96),
    (-287.02, -30.01, -4.21), (-280.34, -9.85, -3.42), (-273.27, 6.63, -3.05), (-266.15, 21.37, -3.01),
    (-268.68, 23.67, -3.24), (-257.99, 35.43, -3.7), (-254.86, 32.58, -3.35), (-211.89, 72.19, -5.14),
    (-214.93, 75.97, -5.65), (-202.56, 85.94, -5.81), (-199.41, 82.03, -5.3), (-146.05, 108.4, -4.66),
    (-148.77, 114.62, -5.22), (-134.21, 120.97, -5.19), (-131.38, 114.49, -4.7), (-100.19, 129.81, -5.05),
    (-93.48, 132.14, -5.04), (-82.76, 133.29, -4.77), (-70.35, 134.01, -4.35), (-43.88, 133.66, -3.66),
    (-43.56, 143.49, -4.81), (-27.68, 142.97, -4.45), (-27.95, 134.62, -3.46), (16.16, 131.48, -2.24),
    (29.21, 128.38, -1.62), (78.91, 117.42, -1.4), (86.97, 115.6, -1.56), (106.96, 109.94, -2.06),
    (230.27, 59.55, -3.37), (230.89, 61.54, -3.52), (235.1, 65.58, -4.01), (240.57, 66.41, -4.4),
    (244.73, 64.32, -4.54), (247.48, 58.66, -4.38), (245.82, 52.76, -3.94), (243.74, 50.75, -3.7),
    (261.06, 43.15, -4.27), (273.43, 30.65, -4.53), (281.44, 19.39, -4.54), (287.01, 5.63, -4.3),
    (292.04, 4.33, -4.19), (294.39, -1.45, -4.11), (293.14, -7.38, -4.37), (292.18, -7.87, -4.32),
    (293.02, -19.28, -4.4), (293.61, -39.43, -4.53), (291.67, -57.2, -4.58), (288.61, -80.55, -4.95),
    (282.67, -95.64, -5.2), (276.69, -105.59, -5.39), (264.06, -117.81, -5.59), (264.81, -119.15, -5.69),
    (267.38, -123.69, -6.03), (253.55, -131.46, -6.11), (251.38, -127.59, -5.79), (177.4, -140.83, -5.72),
    (136.93, -143.49, -5.15), (121.82, -142.77, -5.22), (118.07, -142.59, -5.25), (71.27, -137.6, -5.06),
    (42.14, -132.94, -4.91), (-35.86, -119.45, -5.73), (-78.06, -120.57, -7.75), (-81.17, -121.22, -7.76),
    (-117.61, -128.82, -7.66), (-151.25, -135.37, -7.39), (-181.03, -141.25, -7.31), (-201.79, -143.49, -7.72),
    (-221.89, -142.76, -7.92), (-248.58, -138.32, -8.08),
]

# name, x, y, side, apex above the local wall base, roof ('open', 'tent', 'hip')
TOWERS = [
    ("Spasskaya", -286.39, -53.28, 16.0, 22.0, "open"),
    ("Dvortsovaya", -268.12, -122.75, 16.0, 20.0, "hip"),
    ("Zlatoustovskaya", -35.87, 135.48, 16.0, 18.0, "tent"),
    ("Kukui", -203.88, 74.91, 16.5, 35.0, "open"),
    ("Knyazhaya", -257.60, 24.32, 16.0, 18.0, "tent"),
    ("Pokrovskaya", -139.29, 112.67, 16.0, 18.0, "tent"),
    ("Vladimirskaya", 256.66, -120.81, 16.0, 20.0, "hip"),
    ("Fedorovskaya", 285.89, -2.13, 17.0, 20.0, "tent"),
    ("Mitropolichya", 238.79, 57.85, 17.0, 19.0, "hip"),
]
# Wall-run indices removed for the documented breach (south-west curtain).
BREACH = range(26, 31)


def signed_area(ring):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def crenellate_inner(m, ring, z, mat, *, pitch=2.7, height=1.45, inset=.18,
                     lod=0):
    """Battlements set inside the ring so they add relief, not plan area."""
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        ax, ay = ring[i]
        bx, by = ring[j]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < pitch * 0.8:
            continue
        ux, uy = dx / length, dy / length
        ox, oy = uy, -ux              # inward normal for a CW ring
        zi = z[i] if isinstance(z, (list, tuple)) else z
        zj = z[j] if isinstance(z, (list, tuple)) else z
        count = max(1, round(length / pitch))
        step = length / count
        for k in range(count):
            t = (k + .5) * step
            cx, cy = ax + ux * t, ay + uy * t
            zc = zi + (zj - zi) * t / length
            w = min(2.2, step * .64)
            d = .85 if lod == 0 else 1.1
            o = inset
            lo = [(cx + ux * s * w / 2 + ox * (o + q * d),
                   cy + uy * s * w / 2 + oy * (o + q * d))
                  for s, q in ((-1, 0), (1, 0), (1, 1), (-1, 1))]
            m.prism([(x, y, zc) for x, y in lo],
                    [(x, y, zc + height) for x, y in lo], mat)
            if lod == 0:
                # weathered top cap, slightly battered
                hi = [(cx + ux * s * (w / 2 - .12) + ox * (o + q * (d - .12)),
                       cy + uy * s * (w / 2 - .12) + oy * (o + q * (d - .12)))
                      for s, q in ((-1, 0), (1, 0), (1, 1), (-1, 1))]
                m.prism([(x, y, zc + height) for x, y in lo],
                        [(x, y, zc + height + .20) for x, y in hi], mat)


def build(mesh, lod):
    brick = material("Novgorod weathered red-brown brick", (0.092, 0.036, 0.026), 0.96)
    brick_mid = material("Novgorod brick course", (0.064, 0.026, 0.020), 0.97)
    brick_dark = material("Soot-dark brick and breach", (0.036, 0.016, 0.013), 0.98)
    stone = material("Limestone and rubble base", (0.195, 0.188, 0.172), 0.94)
    trim = material("Stone coping", (0.165, 0.158, 0.146), 0.94)
    roof = material("Weathered tower roofs", (0.040, 0.046, 0.045), 0.84, 0.05,
                    double_sided=True)
    dark = material("Open tower tops and embrasures", (0.016, 0.017, 0.019), 0.99,
                    double_sided=True)
    earth = material("Hidden yard earth", (0.105, 0.09, 0.07), 0.98)
    m = mesh

    raw = [(x, y) for x, y, z in RING]
    rawz = [z for x, y, z in RING]
    if raw[-1] == raw[0]:
        raw, rawz = raw[:-1], rawz[:-1]
    ring = orient_cw(raw)
    dz = rawz if signed_area(raw) < 0 else list(reversed(rawz))
    n = len(ring)
    inner = offset_equal(ring, WALL_W)
    # Level runs of 8-15 m walls (cited) instead of one flat 11.5 m ribbon:
    # the height drifts slowly with a quantised step so the circuit reads as
    # separate curtain runs from the river.
    heights = []
    for i in range(n):
        h = 10.8 + 2.6 * (0.5 + 0.5 * math.sin(i * 0.37 + 0.9))
        heights.append(round(h * 2.0) / 2.0)
    tops = [z + h for z, h in zip(dz, heights)]
    stone_top = [z + 2.4 for z in dz]
    itops = tops

    # Hidden yard slab below the lowest terrain.
    m.add([(x, y, BASE-0.5) for x, y in ring] + [(x, y, BASE) for x, y in ring],
          [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2*n))], earth)

    # Curtain wall with the south-west breach left open: a rubble-stone base
    # under the brick body.
    def wall_quad(a, b, za0, za1, zb0, zb1, mat, flip=False):
        v = [(a[0], a[1], za0), (b[0], b[1], zb0),
             (b[0], b[1], zb1), (a[0], a[1], za1)]
        m.add(v, [(3, 2, 1, 0) if flip else (0, 1, 2, 3)], mat)

    for i in range(n):
        if i in BREACH:
            continue
        j = (i+1) % n
        wall_quad(ring[i], ring[j], BASE, stone_top[i], BASE, stone_top[j],
                  stone, flip=True)
        wall_quad(ring[i], ring[j], stone_top[i], tops[i], stone_top[j],
                  tops[j], brick, flip=True)
        wall_quad(inner[j], inner[i], BASE, stone_top[j], BASE,
                  stone_top[i], stone, flip=False)
        wall_quad(inner[j], inner[i], stone_top[j], tops[j], stone_top[i],
                  tops[i], brick, flip=False)
        # wall walk cap
        m.add([(ring[i][0], ring[i][1], tops[i]), (ring[j][0], ring[j][1], tops[j]),
               (inner[j][0], inner[j][1], itops[j]), (inner[i][0], inner[i][1], itops[i])],
              [(3, 2, 1, 0)], trim)

        dx, dy = ring[j][0] - ring[i][0], ring[j][1] - ring[i][1]
        length = math.hypot(dx, dy)
        ux, uy = (dx / length, dy / length) if length > 1e-6 else (1.0, 0.0)
        ox, oy = uy, -ux          # inward normal

        if lod == 0:
            # brick coursing on both faces: thin dark lines that give the wall
            # a readable scale and break the flat albedo at 300 m
            if length > 6.0:
                for k in range(1, 7):
                    za = stone_top[i] + (tops[i] - stone_top[i]) * k / 7.0
                    zb = stone_top[j] + (tops[j] - stone_top[j]) * k / 7.0
                    # outer face line
                    m.add([(ring[i][0] - ox * .025, ring[i][1] - oy * .025, za),
                           (ring[j][0] - ox * .025, ring[j][1] - oy * .025, zb),
                           (ring[j][0] - ox * .025, ring[j][1] - oy * .025, zb + .10),
                           (ring[i][0] - ox * .025, ring[i][1] - oy * .025, za + .10)],
                          [(3, 2, 1, 0)], brick_mid)
                    # inner face line
                    m.add([(inner[j][0] + ox * .025, inner[j][1] + oy * .025, zb),
                           (inner[i][0] + ox * .025, inner[i][1] + oy * .025, za),
                           (inner[i][0] + ox * .025, inner[i][1] + oy * .025, za + .10),
                           (inner[j][0] + ox * .025, inner[j][1] + oy * .025, zb + .10)],
                          [(0, 1, 2, 3)], brick_mid)
            # shadow line under the parapet (outer face, no plan protrusion)
            m.add([(ring[i][0] - ox * .025, ring[i][1] - oy * .025, tops[i] - .95),
                   (ring[j][0] - ox * .025, ring[j][1] - oy * .025, tops[j] - .95),
                   (ring[j][0] - ox * .025, ring[j][1] - oy * .025, tops[j] - .55),
                   (ring[i][0] - ox * .025, ring[i][1] - oy * .025, tops[i] - .55)],
                  [(3, 2, 1, 0)], brick_dark)
        # white-stone string course over the rubble base
        if lod < 2:
            m.add([(ring[i][0] - ox * .025, ring[i][1] - oy * .025, stone_top[i] - .12),
                   (ring[j][0] - ox * .025, ring[j][1] - oy * .025, stone_top[j] - .12),
                   (ring[j][0] - ox * .025, ring[j][1] - oy * .025, stone_top[j] + .10),
                   (ring[i][0] - ox * .025, ring[i][1] - oy * .025, stone_top[i] + .10)],
                  [(3, 2, 1, 0)], trim)

    if lod < 2:
        crenellate_inner(m, ring, tops, brick_dark, pitch=2.7, height=1.45,
                         inset=.18, lod=lod)

    # Rubble in the breach: broken wall stubs at both ends, a talus of tumbled
    # blocks and a dark scorched base.
    for k in range(9):
        x = (ring[28][0] + ring[29][0]) / 2 + (k - 4) * 3.1
        y = (ring[28][1] + ring[29][1]) / 2 + (k - 4) * 1.2
        m.block(x, y, dz[28] - 3.4 + (k % 3) * .5, 4.6, 3.8,
                2.4 + (k % 4) * .6, brick_dark)
    # ragged stubs: short lengths of the missing curtain at partial height
    for a, b, h in ((26, 7.0, 4.2), (30, 10.0, 5.4)):
        i, j = a, (a + 1) % n
        f = h / math.dist(ring[i], ring[j])
        ax, ay = ring[i]
        bx, by = ring[i][0] + (ring[j][0] - ring[i][0]) * f, ring[i][1] + (ring[j][1] - ring[i][1]) * f
        m.prism([(ax, ay, dz[i] - .5), (bx, by, dz[j] - .5),
                 (bx, by, dz[j] + h), (ax, ay, dz[i] + h)],
                [(ax + .8, ay + .8, dz[i] - .5), (bx + .8, by + .8, dz[j] - .5),
                 (bx + .8, by + .8, dz[j] + h), (ax + .8, ay + .8, dz[i] + h)],
                brick_dark)

    # Nine towers on their pinned OSM centres, with a rubble plinth, string
    # courses and a set-back upper stage so each reads as masonry tiers rather
    # than a plain box.
    for name, tx, ty, side, apex, kind in TOWERS:
        ci = min(range(n), key=lambda k: math.dist(ring[k], (tx, ty)))
        z0 = dz[ci]
        h = side / 2
        ruined = name == "Spasskaya"
        # rubble plinth
        ph = h + .05
        m.prism([(tx-ph, ty-ph, z0-4.5), (tx+ph, ty-ph, z0-4.5),
                 (tx+ph, ty+ph, z0-4.5), (tx-ph, ty+ph, z0-4.5)],
                [(tx-ph, ty-ph, z0+1.3), (tx+ph, ty-ph, z0+1.3),
                 (tx+ph, ty+ph, z0+1.3), (tx-ph, ty+ph, z0+1.3)], brick_dark)
        tiers = ((0.0, .46, 0.0, brick), (.46, .80, -.50, brick_mid))
        if kind != "open":
            tiers += ((.80, 1.0, -1.15, brick),)
        for t0, t1, shrink, mat in tiers:
            q = h + shrink
            zlo, zhi = z0 + apex * t0, z0 + apex * t1
            m.prism([(tx-q, ty-q, zlo), (tx+q, ty-q, zlo),
                     (tx+q, ty+q, zlo), (tx-q, ty+q, zlo)],
                    [(tx-q, ty-q, zhi), (tx+q, ty-q, zhi),
                     (tx+q, ty+q, zhi), (tx-q, ty+q, zhi)], mat)
            # corbelled string course at the tier head
            q2 = q + .50
            m.prism([(tx-q2, ty-q2, zhi - .42), (tx+q2, ty-q2, zhi - .42),
                     (tx+q2, ty+q2, zhi - .42), (tx-q2, ty+q2, zhi - .42)],
                    [(tx-q2, ty-q2, zhi), (tx+q2, ty-q2, zhi),
                     (tx+q2, ty+q2, zhi), (tx-q2, ty+q2, zhi)], trim)
        if kind == "open":
            # A real open top: four parapet walls up to the apex over a dark
            # shaft floor, not a solid block with a painted top.
            q = h - .95
            zlo, zhi = z0 + apex * .78, z0 + apex
            tw = .95
            m.block(tx, ty + q - tw / 2, zlo, 2 * q, tw, zhi - zlo, brick)
            m.block(tx, ty - q + tw / 2, zlo, 2 * q, tw, zhi - zlo, brick)
            m.block(tx - q + tw / 2, ty, zlo, tw, 2 * q - 2 * tw,
                    zhi - zlo, brick)
            m.block(tx + q - tw / 2, ty, zlo, tw, 2 * q - 2 * tw,
                    zhi - zlo, brick)
            m.add([(tx-q+tw, ty-q+tw, zlo + .15),
                   (tx+q-tw, ty-q+tw, zlo + .15),
                   (tx+q-tw, ty+q-tw, zlo + .15),
                   (tx-q+tw, ty+q-tw, zlo + .15)],
                  [(0, 1, 2, 3)], dark)
        # dark window slits / embrasures on every face
        if lod == 0:
            for level, wh in ((.24, 1.5), (.56, 1.9)):
                zz = z0 + apex * level
                qw = h if level < .46 else h - .50
                for s in (-1, 1):
                    for off in (-qw * .42, qw * .42):
                        m.add([(tx-qw-.03, ty+s*off-.45, zz),
                               (tx-qw-.03, ty+s*off+.45, zz),
                               (tx-qw-.03, ty+s*off+.45, zz+wh),
                               (tx-qw-.03, ty+s*off-.45, zz+wh)],
                              [(0, 1, 2, 3) if s > 0 else (3, 2, 1, 0)], dark)
                        m.add([(tx+qw+.03, ty+s*off+.45, zz),
                               (tx+qw+.03, ty+s*off-.45, zz),
                               (tx+qw+.03, ty+s*off-.45, zz+wh),
                               (tx+qw+.03, ty+s*off+.45, zz+wh)],
                              [(0, 1, 2, 3) if s > 0 else (3, 2, 1, 0)], dark)
                        m.add([(tx+s*off+.45, ty-qw-.03, zz),
                               (tx+s*off-.45, ty-qw-.03, zz),
                               (tx+s*off-.45, ty-qw-.03, zz+wh),
                               (tx+s*off+.45, ty-qw-.03, zz+wh)],
                              [(0, 1, 2, 3) if s > 0 else (3, 2, 1, 0)], dark)
                        m.add([(tx+s*off-.45, ty+qw+.03, zz),
                               (tx+s*off+.45, ty+qw+.03, zz),
                               (tx+s*off+.45, ty+qw+.03, zz+wh),
                               (tx+s*off-.45, ty+qw+.03, zz+wh)],
                              [(0, 1, 2, 3) if s > 0 else (3, 2, 1, 0)], dark)
        if name == "Spasskaya":
            # half-ruined: a broken upper stage with a jagged crest and a
            # dark breach through the north-west corner of the tower
            m.add([(tx-h+.55, ty-h+.55, z0+apex-1.1),
                   (tx-h+.55, ty+h-.55, z0+apex-1.1),
                   (tx+h-.55, ty+h-.55, z0+apex-1.5),
                   (tx+h-.55, ty-h+.55, z0+apex-.55)],
                  [(0, 1, 2, 3)], dark)
            m.add([(tx-h-.04, ty-h+.8, z0+apex*.72),
                   (tx-h-.04, ty+h*.15, z0+apex*.72),
                   (tx-h-.04, ty+h*.15, z0+apex*.94),
                   (tx-h-.04, ty-h+.8, z0+apex*.86)],
                  [(0, 1, 2, 3)], brick_dark)
            for k in range(7):
                bx = tx - h + 1.4 + k * (side - 2.8) / 6
                m.block(bx, ty - h + .55, z0 + apex - .2, 1.5, .9,
                        .5 + (k % 3) * .45, brick_dark)
        if kind == "open":
            crenel_count = 5
            for k in range(crenel_count):
                off = -h + 1.2 + k * (side - 2.4) / (crenel_count - 1)
                hh = 1.0 + ((k * 3 + ci) % 3) * .4
                for sx, sy, w, d in ((0, -1, 1.6, .7), (0, 1, 1.6, .7),
                                     (-1, 0, .7, 1.6), (1, 0, .7, 1.6)):
                    if sx:
                        m.block(tx + sx * (h - .35), ty + off, z0 + apex,
                                d, w, hh, brick_dark)
                    else:
                        m.block(tx + off, ty + sy * (h - .35), z0 + apex,
                                w, d, hh, brick_dark)
        elif kind == "tent":
            m.add([(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex),
                   (tx-h, ty+h, z0+apex), (tx, ty, z0+apex+side*0.85)],
                  [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], roof)
        else:
            m.add([(tx-h, ty-h, z0+apex), (tx+h, ty-h, z0+apex), (tx+h, ty+h, z0+apex),
                   (tx-h, ty+h, z0+apex), (tx-h+2.2, ty, z0+apex+side*0.55),
                   (tx+h-2.2, ty, z0+apex+side*0.55)],
                  [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], roof)


if __name__ == "__main__":
    export("novgorod-kremlin", SIZE, build, grade=(0.0, 0.0))
