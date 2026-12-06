"""Smolensk Kremlin Fortress Wall (Fyodor Kon, 1595-1602) — mid-1944 state (spec 0010 R32).

Constructed 1595-1602 by master builder Fyodor Kon: originally a 6.5 km circuit
of massive red-brick walls (13-19 m tall, ~5-6 m thick on a white-limestone
ashlar plinth) with 38 towers. About half the circuit (~2.7 km verified
surviving curtains) and 17 of the 38 Kon towers (plus the 18th-c. Dneprovskie
Gate) survive. Smolensk was liberated on 25 September 1943 with ~93 % of its
buildings destroyed, while the massive brick fortifications stood scarred.

1944 roof state decision:
- Pre-1917 public-domain postcards (Dresden Stationery Store series: Fortress
  Wall, Kopytenskaya Tower, Veselukha & Dnieper view) show open crenellated
  brick curtain walls (no timber roof over the walls; modern timber roofs on
  the Dnieper stretch are post-war) and shallow low sheet-iron hipped caps on
  several towers rather than tall reconstructed tents.
- During the 1941-43 German occupation and 1943 liberation battles, many towers
  lost their roofs (explicitly documented for Thunder/Gromovaya, Eagle/Oryol,
  and Veselukha) and stood as hollow roofless brick shells until the post-1946
  restoration workshops rebuilt the wooden tented roofs.
- Therefore, the 1944 model shows: open roofless brick curtain walls with white
  limestone plinths and battlements; hollow roofless brick shells for
  Gromovaya (Thunder), Oryol (Eagle), Veselukha, Zaaltarnaya, Bubleyka,
  Makhovaya, Zimbulka, Dolgochevskaya, Voronina, Pozdnyakova, Krasnaya,
  Volkova and Pyatnitskaya; low weathered iron hipped caps on Kopytenskaya,
  Donets, Nikolskaya and Avraamievskie; and the standing stucco/domed
  Dneprovskie Gate church-gate.

OSM anchor: way/98345083 (Gromovaya / Thunder Tower, 14.95 x 14.93 m, grid
bearing 36.23 deg, H0 = 251.42 m MSL). Following playbook section 7 (Bruges /
Mont-Saint-Michel anchor pattern), the single tower ring anchors the model and
collision box without blocking downtown Smolensk, while the mesh places all 31
verified surviving OSM wall curtains (historic=citywalls intersecting surviving
'Прясла стены' polygons, 2,705 m total) and all 18 standing towers at their
exact local coordinates and GLO-90 ridge elevations (177-256 m MSL).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (14.954, 14.931)
WALL_W = 5.4          # Fyodor Kon wall thickness (~5-6 m)
WALL_H = 14.2         # Brick curtain height above local ground (13-19 m incl. slope)
PLINTH_H = 2.8        # White limestone ashlar base plinth height
FOOTING = 8.0         # Deep below-grade footings for steep Smolensk ravines

# 18 standing towers: (name, x, y, dz_from_H0, w, l, yaw_deg, shape, roof_1944, wall_h)
TOWERS = [
    ('Gromovaya (Thunder)', -0.0, -0.0, -0.0, 15.0, 15.0, 90.0, 'poly16', 'open', 16.5),
    ('Kopytenskaya', -169.8, 238.8, -3.4, 16.1, 16.2, 29.4, 'rect', 'low_hip', 17.5),
    ('Bubleyka', -86.8, 116.0, -1.8, 8.3, 7.3, 34.3, 'rect', 'open', 14.5),
    ('Donets', 104.3, -96.8, 4.4, 8.3, 7.7, 136.0, 'rect', 'low_hip', 15.0),
    ('Makhovaya', 514.2, -418.9, -3.6, 9.9, 9.1, 52.8, 'rect', 'open', 15.0),
    ('Nikolskaya', 974.0, -387.8, 1.0, 16.2, 18.2, 17.7, 'rect', 'low_hip', 17.5),
    ('Zimbulka', 1068.0, -325.8, -1.4, 9.8, 11.5, -151.3, 'rect', 'open', 15.5),
    ('Dolgochevskaya', 1162.5, -278.6, -3.0, 17.8, 18.1, 99.7, 'rect', 'open', 17.0),
    ('Voronina', 1327.8, -242.6, -4.9, 13.5, 13.2, 6.8, 'rect', 'open', 16.5),
    ('Zaaltarnaya', 1514.9, -222.4, -10.1, 19.2, 19.3, 97.5, 'poly16', 'open', 17.5),
    ('Avraamievskie', 1574.3, -51.9, -15.1, 17.9, 19.2, 64.6, 'rect', 'low_hip', 18.0),
    ('Oryol (Eagle)', 1657.5, 99.0, -19.7, 20.1, 20.1, 168.2, 'poly16', 'open', 18.5),
    ('Pozdnyakova', 1666.8, 307.0, -35.2, 15.0, 13.4, 145.6, 'rect', 'open', 16.5),
    ('Veselukha', 1802.7, 472.5, -31.3, 20.1, 20.1, 120.8, 'poly16', 'open', 18.5),
    ('Krasnaya', 1517.8, 757.1, -72.0, 13.1, 12.9, 121.9, 'poly16', 'open', 16.0),
    ('Volkova', 1178.2, 882.1, -69.4, 13.9, 17.5, 160.3, 'rect', 'open', 16.5),
    ('Dneprovskie Gate', 997.5, 932.6, -70.3, 43.4, 20.8, 160.5, 'gate_baroque', 'baroque_dome', 16.0),
    ('Pyatnitskaya', 738.5, 1025.5, -73.7, 15.0, 16.8, -19.5, 'rect', 'open', 16.0),
]

# 31 verified surviving curtain wall polylines: list of (x, y, dz_from_H0) in model metres
CHAINS = [
    [(1650.7, 106.6, -18.6), (1640.7, 118.0, -17.1), (1631.3, 137.0, -17.9), (1622.0, 156.0, -19.6), (1612.6, 175.0, -21.5), (1603.5, 194.0, -23.9), (1614.2, 212.3, -25.6), (1624.9, 230.6, -27.3), (1635.4, 249.0, -29.0), (1644.7, 268.1, -31.1), (1654.1, 287.1, -33.1), (1665.0, 300.2, -34.4)],
    [(1673.7, 310.4, -35.3), (1680.8, 328.7, -37.3), (1693.5, 348.1, -36.6), (1706.1, 367.5, -35.6), (1718.8, 386.8, -34.4), (1731.5, 406.2, -33.0), (1744.2, 425.5, -32.5), (1761.5, 440.9, -31.6), (1778.8, 456.3, -30.9), (1795.1, 465.6, -30.3)],
    [(1799.3, 482.1, -31.1), (1787.0, 493.6, -33.7), (1775.9, 510.5, -37.6), (1764.9, 527.4, -41.9), (1753.9, 544.3, -46.0), (1742.8, 561.2, -49.6)],
    [(29.9, -23.3, 1.8), (44.5, -38.5, 2.3), (59.2, -53.7, 2.9), (73.9, -68.9, 3.5), (88.5, -84.1, 4.0), (101.4, -99.1, 4.4)],
    [(102.4, -100.1, 4.4), (119.3, -112.2, 4.6), (136.4, -127.3, 4.6), (153.5, -142.5, 4.6), (170.6, -157.6, 4.0), (187.7, -172.7, 3.3)],
    [(-6.3, 17.4, -0.4), (-2.6, 7.0, -0.2)],
    [(6.7, -3.3, 0.4), (16.4, -7.9, 1.0)],
    [(-233.0, 382.4, -4.5), (-224.0, 362.5, -5.0), (-214.9, 342.7, -5.4), (-205.9, 322.9, -5.9), (-196.9, 303.0, -6.1), (-187.9, 283.2, -5.0), (-178.5, 263.5, -4.1), (-174.4, 245.5, -3.6)],
    [(-168.3, 230.5, -3.3), (-155.6, 218.3, -3.3), (-144.2, 200.8, -3.3), (-132.7, 183.4, -3.4), (-121.3, 165.9, -3.1), (-109.9, 148.4, -2.8), (-98.4, 131.0, -2.5), (-90.7, 114.3, -2.0)],
    [(-176.4, 638.4, -6.9), (-186.4, 615.0, -5.4), (-196.4, 591.6, -5.7)],
    [(980.0, 948.0, -71.1), (958.7, 955.4, -71.0), (937.4, 962.8, -71.0)],
    [(1188.8, 878.0, -69.3), (1186.0, 883.2, -70.1)],
    [(1172.7, 887.6, -70.1), (1155.4, 889.5, -69.3), (1135.7, 896.4, -69.3), (1116.0, 903.4, -69.4), (1096.3, 910.4, -70.0), (1076.5, 917.4, -70.5), (1056.8, 924.4, -70.9), (1037.1, 931.4, -71.2), (1020.2, 932.4, -70.9)],
    [(233.5, -210.7, 1.8), (249.4, -222.2, 1.5), (265.4, -233.7, 1.4), (281.3, -245.2, 1.2), (297.3, -256.7, 1.1)],
    [(432.9, -360.6, -5.2), (449.0, -372.8, -4.9), (465.1, -385.0, -4.5), (481.2, -397.2, -4.1), (497.4, -409.4, -3.9), (510.1, -422.1, -3.7)],
    [(512.5, -423.9, -3.6), (532.7, -436.0, -3.1), (553.5, -451.9, -2.3)],
    [(904.8, 972.6, -70.8), (884.1, 980.1, -71.5), (863.4, 987.5, -72.3), (842.7, 995.0, -73.0), (822.0, 1002.4, -73.6), (801.3, 1009.8, -74.0), (780.6, 1017.3, -74.3), (760.0, 1024.7, -74.4), (742.4, 1033.6, -74.7)],
    [(738.6, 1035.0, -74.7), (722.4, 1038.6, -74.4)],
    [(1532.5, 747.6, -71.9), (1524.1, 755.5, -72.1)],
    [(1512.2, 760.5, -72.0), (1500.7, 761.1, -71.6)],
    [(-133.5, 694.4, -11.3), (-148.0, 681.0, -10.4), (-162.6, 667.6, -9.4)],
    [(1512.6, -213.2, -10.1), (1520.5, -193.8, -10.3), (1528.4, -174.3, -10.5), (1536.3, -154.8, -10.7), (1544.1, -135.4, -11.4), (1550.8, -115.5, -12.3), (1557.5, -95.6, -13.1), (1564.2, -75.7, -13.9), (1573.3, -61.3, -15.1)],
    [(1580.9, -45.1, -15.7), (1584.7, -28.3, -15.3), (1593.9, -9.6, -15.7), (1603.1, 9.1, -16.0), (1612.3, 27.9, -16.4), (1621.4, 46.6, -16.9), (1630.6, 65.3, -17.4), (1639.8, 84.0, -18.0), (1648.0, 95.2, -18.6)],
    [(1335.0, -247.0, -5.2), (1353.0, -240.7, -5.0), (1375.3, -238.0, -5.2), (1397.6, -235.2, -5.4), (1419.9, -232.4, -5.6), (1442.2, -229.7, -6.5), (1464.5, -226.9, -7.8), (1486.8, -224.2, -9.4), (1505.8, -225.8, -9.9)],
    [(1073.0, -324.7, -1.4), (1093.9, -312.0, -1.7), (1114.9, -299.3, -2.2), (1135.9, -286.6, -3.0), (1153.9, -280.4, -3.0)],
    [(1169.6, -272.8, -2.8), (1182.0, -266.7, -2.7), (1205.2, -262.9, -2.6), (1228.4, -259.2, -2.6), (1251.6, -255.4, -3.1), (1274.7, -251.7, -3.8), (1297.9, -247.9, -4.6), (1321.1, -244.2, -4.9)],
    [(955.9, -394.2, 1.5), (967.7, -394.7, 1.3)],
    [(992.8, -375.6, 0.2), (1011.6, -363.6, -0.6), (1030.3, -351.5, -1.3), (1049.0, -339.4, -1.4), (1066.3, -332.9, -1.4)],
    [(-230.2, 412.8, -3.4), (-231.6, 384.2, -4.4)],
    [(-177.7, 645.1, -7.5), (-176.4, 638.4, -6.9)],
    [(-228.7, 454.4, -4.0), (-229.4, 433.6, -3.3), (-230.2, 412.8, -3.4)],
]


def add_wall_segment(m, p0, p1, lod, brick, brick_dark, plinth_mat, earth_foot, trim, dark):
    """One terrain-following Smolensk Kremlin brick curtain segment between p0 and p1."""
    x0, y0, z0 = p0
    x1, y1, z1 = p1
    dx, dy = x1 - x0, y1 - y0
    seg_len = math.hypot(dx, dy)
    if seg_len < 1.5:
        return
    ux, uy = dx / seg_len, dy / seg_len
    nx, ny = -uy, ux
    hw = WALL_W * 0.5
    ax, ay = x0 - ux * 0.6, y0 - uy * 0.6
    bx, by = x1 + ux * 0.6, y1 + uy * 0.6

    def quad_at(za, zb, half_w):
        return [
            (ax - nx * half_w, ay - ny * half_w, za),
            (bx - nx * half_w, by - ny * half_w, zb),
            (bx + nx * half_w, by + ny * half_w, zb),
            (ax + nx * half_w, ay + ny * half_w, za),
        ]

    if lod == 2:
        # Single lean brick prism per segment at LOD2 (keeps total GLB < 2.2 MB!)
        m.prism(quad_at(z0 - FOOTING, z1 - FOOTING, hw),
                quad_at(z0 + WALL_H, z1 + WALL_H, hw * 0.92), brick)
        return

    # 1. Dark earth-toned below-grade ravine footings + 2.6 m white limestone ashlar plinth
    m.prism(quad_at(z0 - FOOTING, z1 - FOOTING, hw + 0.35),
            quad_at(z0 - 0.1, z1 - 0.1, hw + 0.25), earth_foot)
    m.prism(quad_at(z0 - 0.1, z1 - 0.1, hw + 0.25),
            quad_at(z0 + PLINTH_H, z1 + PLINTH_H, hw + 0.15), plinth_mat)
    # 2. Main red-brown brick curtain shaft (z + PLINTH_H .. z + WALL_H - 1.8)
    z_walk0, z_walk1 = z0 + WALL_H - 1.8, z1 + WALL_H - 1.8
    m.prism(quad_at(z0 + PLINTH_H, z1 + PLINTH_H, hw),
            quad_at(z_walk0, z_walk1, hw * 0.94), brick)

    # 3. Outer & inner brick battlements / parapet framing the open wall-walk
    if lod < 2:
        for side, pw in ((-1, 0.95), (1, 0.95)):
            y_in = side * (hw * 0.94 - pw)
            y_out = side * (hw * 0.94)
            ya, yb = (y_in, y_out) if side > 0 else (y_out, y_in)
            lo = [(ax + nx * ya, ay + ny * ya, z_walk0),
                  (bx + nx * ya, by + ny * ya, z_walk1),
                  (bx + nx * yb, by + ny * yb, z_walk1),
                  (ax + nx * yb, ay + ny * yb, z_walk0)]
            hi = [(p[0], p[1], p[2] + (1.15 if side < 0 else 0.75)) for p in lo]
            m.prism(lo, hi, brick)
        # Individual stepped merlons + dark embrasures at LOD0 (keeps GLB < 2 MB!)
        if lod == 0:
            pitch = 4.6
            n_m = max(1, int(seg_len / pitch))
            for k in range(n_m):
                t = (k + 0.5) / n_m
                mx = x0 + dx * t
                my = y0 + dy * t
                mz = z0 + (z1 - z0) * t + WALL_H - 0.70
                mw = 1.85
                for side in (-1, 1):
                    oy = side * (hw * 0.86)
                    cx_m, cy_m = mx + nx * oy, my + ny * oy
                    lo = [
                        (cx_m - ux * mw / 2 - nx * 0.45, cy_m - uy * mw / 2 - ny * 0.45, mz),
                        (cx_m + ux * mw / 2 - nx * 0.45, cy_m + uy * mw / 2 - ny * 0.45, mz),
                        (cx_m + ux * mw / 2 + nx * 0.45, cy_m + uy * mw / 2 + ny * 0.45, mz),
                        (cx_m - ux * mw / 2 + nx * 0.45, cy_m - uy * mw / 2 + ny * 0.45, mz),
                    ]
                    hi = [(p[0], p[1], p[2] + 1.20) for p in lo]
                    m.prism(lo, hi, brick_dark if k % 3 == 0 else brick)
                if k % 2 == 0:
                    ez = z0 + (z1 - z0) * t + PLINTH_H + 5.2
                    for side in (-1, 1):
                        ex, ey = mx + nx * side * (hw * 0.99), my + ny * side * (hw * 0.99)
                        v = [
                            (ex - ux * 0.55, ey - uy * 0.55, ez),
                            (ex + ux * 0.55, ey + uy * 0.55, ez),
                            (ex + ux * 0.55, ey + uy * 0.55, ez + 2.2),
                            (ex - ux * 0.55, ey - uy * 0.55, ez + 2.2),
                        ]
                        if side < 0:
                            v.reverse()
                        m.add(v, [(0, 1, 2, 3)], dark)
    else:
        m.prism(quad_at(z_walk0, z_walk1, hw * 0.94),
                quad_at(z0 + WALL_H, z1 + WALL_H, hw * 0.92), brick)


def add_poly16_tower(m, x, y, z0, radius, wall_h, lod, brick, brick_dark, plinth_mat, earth_foot, trim, dark):
    """Fyodor Kon 16-sided bastion tower (Thunder/Gromovaya, Eagle/Oryol, Veselukha, etc.)
    in its 1944 roofless open-shell state."""
    sides = (16, 12, 8)[lod]
    # 1. Dark below-grade footing + 2.6 m white limestone ashlar plinth
    section(m, x, y, [(z0 - FOOTING, radius * 1.07), (z0 - 0.1, radius * 1.04)], earth_foot, sides)
    section(m, x, y, [
        (z0 - 0.1, radius * 1.04),
        (z0 + PLINTH_H, radius * 1.02),
        (z0 + PLINTH_H + 0.40, radius * 1.05),
    ], plinth_mat, sides)

    # 2. Main red-brown brick polygonal shaft stopping 2.2 m below wall head so top is genuinely hollow!
    z_machi = z0 + wall_h - 3.2
    z_top = z0 + wall_h
    section(m, x, y, [
        (z0 + PLINTH_H + 0.35, radius),
        (z_machi, radius * 0.96),
        (z_machi + 0.7, radius * 1.04),
        (z_top - 2.2, radius * 1.04),
    ], brick, sides)

    # 3. Hollow open-top crenellated shell rim (dark floor ABOVE brick shaft top, below rim!)
    r_out = radius * 1.04
    r_in = radius * 0.78
    section(m, x, y, [(z_top - 2.2, r_in + 0.1), (z_top - 1.95, r_in + 0.1)], dark, sides)
    for i in range(sides):
        a0 = math.tau * i / sides
        a1 = math.tau * (i + 1) / sides
        lo = [
            (x + r_out * math.cos(a0), y + r_out * math.sin(a0), z_top - 2.2),
            (x + r_out * math.cos(a1), y + r_out * math.sin(a1), z_top - 2.2),
            (x + r_in * math.cos(a1), y + r_in * math.sin(a1), z_top - 2.2),
            (x + r_in * math.cos(a0), y + r_in * math.sin(a0), z_top - 2.2),
        ]
        rise = 2.8 if (lod < 2 and i % 2 == 0) else 1.8
        hi = [(p[0], p[1], p[2] + rise) for p in lo]
        m.prism(lo, hi, brick if i % 2 == 0 else brick_dark)

    if lod < 2:
        section(m, x, y, [
            (z0 + wall_h * 0.52, radius * 1.01),
            (z0 + wall_h * 0.52 + 0.45, radius * 1.01),
        ], trim, sides)
        n_win = 8 if lod == 0 else 4
        for i in range(n_win):
            ang = math.tau * i / n_win
            ca, sa = math.cos(ang), math.sin(ang)
            tx, ty = -sa, ca
            for wz in (z0 + PLINTH_H + 3.0, z0 + PLINTH_H + 7.8):
                px = x + ca * (radius * 1.00)
                py = y + sa * (radius * 1.00)
                v = [
                    (px - tx * 0.65, py - ty * 0.65, wz),
                    (px + tx * 0.65, py + ty * 0.65, wz),
                    (px + tx * 0.65, py + ty * 0.65, wz + 2.1),
                    (px - tx * 0.65, py - ty * 0.65, wz + 2.1),
                ]
                m.add(v, [(0, 1, 2, 3)], dark)


def add_rect_tower(m, x, y, z0, w, l, yaw_deg, wall_h, roof_1944, lod,
                   brick, brick_dark, plinth_mat, earth_foot, trim, roof_iron, dark):
    """Square / rectangular Fyodor Kon tower oriented to its exact OSM footprint."""
    co = math.cos(math.radians(yaw_deg))
    si = math.sin(math.radians(yaw_deg))

    def pt(u, v, z):
        return (x + u * co - v * si, y + u * si + v * co, z)

    def box(hw, hl, za, zb, mat):
        lo = [pt(-hw, -hl, za), pt(hw, -hl, za), pt(hw, hl, za), pt(-hw, hl, za)]
        hi = [pt(-hw, -hl, zb), pt(hw, -hl, zb), pt(hw, hl, zb), pt(-hw, hl, zb)]
        m.prism(lo, hi, mat)

    hw, hl = w * 0.5, l * 0.5
    box(hw + 0.35, hl + 0.35, z0 - FOOTING, z0 - 0.1, earth_foot)
    box(hw + 0.30, hl + 0.30, z0 - 0.1, z0 + PLINTH_H, plinth_mat)
    box(hw + 0.42, hl + 0.42, z0 + PLINTH_H, z0 + PLINTH_H + 0.4, trim)
    z_top = z0 + wall_h
    if lod < 2:
        box(hw + 0.25, hl + 0.25, z0 + wall_h * 0.52, z0 + wall_h * 0.52 + 0.4, trim)

    if roof_1944 == "low_hip":
        box(hw, hl, z0 + PLINTH_H + 0.4, z_top - 2.2, brick)
        box(hw + 0.4, hl + 0.4, z_top - 2.2, z_top, brick)
        base = [pt(-hw - 0.55, -hl - 0.55, z_top), pt(hw + 0.55, -hl - 0.55, z_top),
                pt(hw + 0.55, hl + 0.55, z_top), pt(-hw - 0.55, hl + 0.55, z_top)]
        apex = pt(0.0, 0.0, z_top + min(hw, hl) * 0.58)
        m.add([*base, apex], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], roof_iron)
    else:
        # Roofless 1944 hollow crenellated brick shell (shaft stops 2.2 m below wall head!)
        box(hw, hl, z0 + PLINTH_H + 0.4, z_top - 2.2, brick)
        box(hw - 0.6, hl - 0.6, z_top - 2.2, z_top - 1.95, dark)
        t_p = 1.05
        for su in (-1, 1):
            u0 = su * (hw + 0.35 - t_p * 0.5)
            lo = [pt(u0 - t_p / 2, -hl - 0.35, z_top - 2.2), pt(u0 + t_p / 2, -hl - 0.35, z_top - 2.2),
                  pt(u0 + t_p / 2, hl + 0.35, z_top - 2.2), pt(u0 - t_p / 2, hl + 0.35, z_top - 2.2)]
            m.prism(lo, [(p[0], p[1], z_top + 0.3) for p in lo], brick)
        for sv in (-1, 1):
            v0 = sv * (hl + 0.35 - t_p * 0.5)
            lo = [pt(-hw - 0.35, v0 - t_p / 2, z_top - 2.2), pt(hw + 0.35, v0 - t_p / 2, z_top - 2.2),
                  pt(hw + 0.35, v0 + t_p / 2, z_top - 2.2), pt(-hw - 0.35, v0 + t_p / 2, z_top - 2.2)]
            m.prism(lo, [(p[0], p[1], z_top + 0.3) for p in lo], brick)
        if lod == 0:
            for su in (-1, 0, 1):
                for sv in (-1, 1):
                    lo = [pt(su * hw * 0.75 - 0.7, sv * (hl + 0.1) - 0.45, z_top + 0.3),
                          pt(su * hw * 0.75 + 0.7, sv * (hl + 0.1) - 0.45, z_top + 0.3),
                          pt(su * hw * 0.75 + 0.7, sv * (hl + 0.1) + 0.45, z_top + 0.3),
                          pt(su * hw * 0.75 - 0.7, sv * (hl + 0.1) + 0.45, z_top + 0.3)]
                    m.prism(lo, [(p[0], p[1], z_top + 1.4) for p in lo], brick_dark)

    if lod == 0:
        for wz in (z0 + PLINTH_H + 3.0, z0 + PLINTH_H + 7.5):
            for sv in (-1, 1):
                v = [pt(-0.6, sv * (hl + 0.08), wz), pt(0.6, sv * (hl + 0.08), wz),
                     pt(0.6, sv * (hl + 0.08), wz + 2.0), pt(-0.6, sv * (hl + 0.08), wz + 2.0)]
                if sv < 0:
                    v.reverse()
                m.add(v, [(0, 1, 2, 3)], dark)
            for su in (-1, 1):
                v = [pt(su * (hw + 0.08), -0.6, wz), pt(su * (hw + 0.08), 0.6, wz),
                     pt(su * (hw + 0.08), 0.6, wz + 2.0), pt(su * (hw + 0.08), -0.6, wz + 2.0)]
                if su > 0:
                    v.reverse()
                m.add(v, [(0, 1, 2, 3)], dark)


def add_dneprovskie_gate(m, x, y, z0, w, l, yaw_deg, lod,
                         ochre, trim, green_roof, brick, plinth_mat, earth_foot, dark):
    """18th-c. Dneprovskie Gate church-over-gate on the Dnieper bank (smolensk-cc0/ref_00.jpg)."""
    co = math.cos(math.radians(yaw_deg))
    si = math.sin(math.radians(yaw_deg))

    def pt(u, v, z):
        return (x + u * co - v * si, y + u * si + v * co, z)

    def box(hw, hl, za, zb, mat):
        lo = [pt(-hw, -hl, za), pt(hw, -hl, za), pt(hw, hl, za), pt(-hw, hl, za)]
        hi = [pt(-hw, -hl, zb), pt(hw, -hl, zb), pt(hw, hl, zb), pt(-hw, hl, zb)]
        m.prism(lo, hi, mat)

    hw, hl = min(w, l) * 0.45, max(w, l) * 0.35
    box(hw + 0.35, hl + 0.35, z0 - FOOTING, z0 - 0.1, earth_foot)
    box(hw + 0.3, hl + 0.3, z0 - 0.1, z0 + PLINTH_H, plinth_mat)
    box(hw, hl, z0 + PLINTH_H, z0 + 16.0, ochre)
    box(hw + 0.4, hl + 0.4, z0 + 15.6, z0 + 16.3, trim)
    section(m, x, y, [
        (z0 + 16.3, hw * 0.92),
        (z0 + 18.8, hw * 0.72),
        (z0 + 20.6, hw * 0.34),
    ], green_roof, (12, 8, 6)[lod])
    section(m, x, y, [(z0 + 20.4, 2.5), (z0 + 24.0, 2.5)], ochre, (8, 8, 6)[lod])
    section(m, x, y, [(z0 + 24.0, 2.6), (z0 + 25.8, 1.4), (z0 + 27.2, 0.1)], green_roof, (10, 8, 6)[lod])


def build(mesh, lod):
    # Deep earthy weathered red-brown brick (tuned darker/browner so clear sunlight
    # Deep weathered brown-red brick (calibrated against in-game noon sunlight so
    # sunlit curtains read as rich 16th-c. red-brown brick, never salmon/pink) +
    # toned weathered limestone plinth.
    brick = material("Smolensk weathered brick", (0.17, 0.055, 0.032), 0.94)
    brick_dark = material("Smolensk dark charred brick", (0.10, 0.035, 0.022), 0.96)
    plinth_mat = material("White limestone ashlar plinth", (0.38, 0.36, 0.32), 0.93)
    earth_foot = material("Below-grade ravine footings", (0.20, 0.19, 0.16), 0.98)
    trim = material("Limestone belt trim", (0.44, 0.42, 0.37), 0.90)
    roof_iron = material("Weathered sheet iron roof", (0.16, 0.16, 0.15), 0.74, 0.18)
    ochre = material("Dneprovskie baroque ochre", (0.60, 0.48, 0.22), 0.88)
    green_roof = material("Dneprovskie green dome", (0.15, 0.26, 0.17), 0.68, 0.14)
    dark = material("Embrasure and ruin interior", (0.04, 0.036, 0.034), 0.98, double_sided=True)

    for ch in CHAINS:
        for p0, p1 in zip(ch, ch[1:]):
            add_wall_segment(mesh, p0, p1, lod, brick, brick_dark, plinth_mat, earth_foot, trim, dark)

    for nm, tx, ty, tz, w, l, yaw, shp, r44, wh in TOWERS:
        if shp == "poly16":
            rad = (w + l) * 0.25
            add_poly16_tower(mesh, tx, ty, tz, rad, wh, lod,
                             brick, brick_dark, plinth_mat, earth_foot, trim, dark)
        elif shp == "gate_baroque":
            add_dneprovskie_gate(mesh, tx, ty, tz, w, l, yaw, lod,
                                 ochre, trim, green_roof, brick, plinth_mat, earth_foot, dark)
        else:
            add_rect_tower(mesh, tx, ty, tz, w, l, yaw, wh, r44, lod,
                           brick, brick_dark, plinth_mat, earth_foot, trim, roof_iron, dark)


if __name__ == "__main__":
    export("smolensk-kremlin", SIZE, build, grade=(0.0, 0.0))
