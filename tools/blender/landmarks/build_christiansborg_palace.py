"""Christiansborg Palace (Christiansborg Slot), Copenhagen (spec 0010 R15, denmark-norway-1944).

Third Christiansborg Palace by Thorvald Jorgensen (1907-1928; Neo-Baroque Danish granite
with 106 m central copper spire crowned by three stacked royal crowns; copper roof clad
1937 replacing original tiles), together with the surviving 1738-1745 Rococo Riding Ground
complex (Ridebaneanlaegget: curved pale stucco stable/theatre wings and twin sandstone
Marble Bridge gate pavilions) enclosed in the same OSM building footprint.

Mid-1944 state: completely intact under German occupation; copper roofs re-clad in 1937
are rich oxidized dark bronze-brown copper with patinated green-copper upper crown spire
and gilded rings/crowns. Plain architectural exterior only (no flags or banners).

OSM anchor: way/25992657 in the pinned Denmark extract (denmark-261204.osm.pbf),
19,066.3 m2, oriented envelope 284.625 x 185.009 m, +X bearing 44.4055 deg (+X NE toward
Christiansborg Slotsplads, -X SW toward Marble Bridge / Frederiksholms Kanal, +Y NW toward
Prins Jorgens Gard, -Y SE toward Rigsdagsgarden). Symmetry axis of the palace sits at
y = +6.2 m.

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 2.46 m MSL, 80 m span
0.88..5.60 m MSL). Deep -8.0 m footings; no bright apron or flat podium.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (284.625, 185.009)
BASE = -8.0
SY = 6.2  # Longitudinal symmetry axis of palace and Ridebane


def make_materials():
    return {
        "granite": material("CborgGranite", (0.25, 0.23, 0.20), 0.88),
        "granite_dark": material("CborgFieldstone", (0.16, 0.15, 0.13), 0.92),
        "trim": material("CborgTrim", (0.31, 0.29, 0.25), 0.85),
        "rococo": material("CborgRococoStucco", (0.45, 0.42, 0.36), 0.86),
        "sandstone": material("CborgSandstone", (0.35, 0.32, 0.26), 0.86),
        "copper_brown": material("CborgCopper1937", (0.16, 0.105, 0.085), 0.50, metallic=0.40),
        "copper_green": material("CborgVerdigris", (0.13, 0.28, 0.22), 0.52, metallic=0.34),
        "slate": material("CborgSlateRoof", (0.11, 0.12, 0.13), 0.78),
        "gold": material("CborgGilt", (0.68, 0.50, 0.14), 0.30, metallic=0.84),
        "glass": material("CborgGlass", (0.04, 0.05, 0.07), 0.32),
        "mullion": material("CborgMullion", (0.48, 0.46, 0.42), 0.82),
    }


def add_smooth_section(m, cx, cy, levels, mat, sides=20, phase=0.0):
    """Smooth-shaded rotational loft for copper cupolas and crowns (no hard vertical facets)."""
    verts = []
    for zz, rr in levels:
        for i in range(sides):
            a = phase + math.tau * i / sides
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = [tuple(reversed(range(sides)))]
    top_s = (len(levels) - 1) * sides
    faces.append(tuple(range(top_s, top_s + sides)))
    side_faces = []
    for k in range(len(levels) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            side_faces.append((k * sides + i, k * sides + j,
                               (k + 1) * sides + j, (k + 1) * sides + i))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=False)
    m.add_faces(st, side_faces, mat, smooth=True)


def add_pitched_box(m, cx, cy, z0, sx, sy, wall_h, roof_h, wall_mat, roof_mat,
                    trim_mat, plinth_mat, *, axis="x", hip_ratio=0.72, mansard=False):
    """Rectangular wing with below-grade plinth, main wall, cornice and hipped/mansard roof."""
    m.block(cx, cy, BASE, sx + 0.5, sy + 0.5, -BASE + 4.8, plinth_mat)
    m.block(cx, cy, z0 + 4.8, sx, sy, wall_h - 4.8, wall_mat)
    m.block(cx, cy, z0 + wall_h - 0.5, sx + 0.9, sy + 0.9, 0.9, trim_mat)
    z_r = z0 + wall_h + 0.4
    if mansard:
        curb_h = roof_h * 0.40
        m.block(cx, cy, z_r, sx + 0.4, sy + 0.4, curb_h, roof_mat,
                top=(sx * 0.86, sy * 0.86))
        if axis == "x":
            top_dim = (sx * 0.86 * hip_ratio, max(1.4, sy * 0.14))
        else:
            top_dim = (max(1.4, sx * 0.14), sy * 0.86 * hip_ratio)
        m.block(cx, cy, z_r + curb_h, sx * 0.86, sy * 0.86, roof_h - curb_h, roof_mat,
                top=top_dim)
    else:
        if axis == "x":
            top_dim = (sx * hip_ratio, max(0.8, sy * 0.08))
        else:
            top_dim = (max(0.8, sx * 0.08), sy * hip_ratio)
        m.block(cx, cy, z_r, sx + 0.4, sy + 0.4, roof_h, roof_mat, top=top_dim)


def add_facade_windows(m, x, y, nx, ny, span, count, z_rows, glass, mullion, lod):
    """Add crisp rows of palace windows along a wall face (normal nx, ny)."""
    if lod == 2:
        return
    tx, ty = -ny, nx
    use_count = count if lod == 0 else max(2, count // 2)
    step_u = span / max(1, use_count)
    for z0, h, w in z_rows:
        for i in range(use_count):
            u = -span / 2.0 + (i + 0.5) * step_u
            wx = x + tx * u + nx * 0.14
            wy = y + ty * u + ny * 0.14
            sx = abs(tx) * w + abs(nx) * 0.24
            sy = abs(ty) * w + abs(ny) * 0.24
            m.block(wx, wy, z0, sx, sy, h, glass)
            if lod == 0:
                fx = x + tx * u + nx * 0.20
                fy = y + ty * u + ny * 0.20
                m.block(fx, fy, z0 + h * 0.48, sx * 0.96, sy * 0.96, 0.22, mullion)
                msx = abs(tx) * 0.20 + abs(nx) * 0.24
                msy = abs(ty) * 0.20 + abs(ny) * 0.24
                m.block(fx, fy, z0, msx, msy, h, mullion)


def add_swept_wing(m, pts_w, wall_h, roof_h, wall_mat, roof_mat, plinth_mat,
                   trim_mat, glass, lod):
    """Continuous miter-swept wing ribbon (zero notches along curved Ridebane arcs).

    pts_w: list of (x, y, half_width).
    """
    n = len(pts_w)
    normals = []
    for i in range(n):
        if i == 0:
            dx, dy = pts_w[1][0] - pts_w[0][0], pts_w[1][1] - pts_w[0][1]
        elif i == n - 1:
            dx, dy = pts_w[-1][0] - pts_w[-2][0], pts_w[-1][1] - pts_w[-2][1]
        else:
            dx1, dy1 = pts_w[i][0] - pts_w[i - 1][0], pts_w[i][1] - pts_w[i - 1][1]
            dx2, dy2 = pts_w[i + 1][0] - pts_w[i][0], pts_w[i + 1][1] - pts_w[i][1]
            l1, l2 = math.hypot(dx1, dy1) or 1.0, math.hypot(dx2, dy2) or 1.0
            dx, dy = dx1 / l1 + dx2 / l2, dy1 / l1 + dy2 / l2
        l = math.hypot(dx, dy) or 1.0
        normals.append((-dy / l, dx / l))

    def sweep_layer(z0, z1, hw_scale0, hw_scale1, extra0, extra1, mat):
        for i in range(n - 1):
            x0, y0, w0 = pts_w[i]
            x1, y1, w1 = pts_w[i + 1]
            n0x, n0y = normals[i]
            n1x, n1y = normals[i + 1]
            a0, a1 = w0 * hw_scale0 + extra0, w1 * hw_scale0 + extra0
            b0, b1 = w0 * hw_scale1 + extra1, w1 * hw_scale1 + extra1
            low = [
                (x0 - n0x * a0, y0 - n0y * a0, z0),
                (x1 - n1x * a1, y1 - n1y * a1, z0),
                (x1 + n1x * a1, y1 + n1y * a1, z0),
                (x0 + n0x * a0, y0 + n0y * a0, z0),
            ]
            high = [
                (x0 - n0x * b0, y0 - n0y * b0, z1),
                (x1 - n1x * b1, y1 - n1y * b1, z1),
                (x1 + n1x * b1, y1 + n1y * b1, z1),
                (x0 + n0x * b0, y0 + n0y * b0, z1),
            ]
            m.prism(low, high, mat)

    # Plinth, main stucco walls, cornice, and continuous pitched slate roof
    sweep_layer(BASE, 2.4, 1.0, 1.0, 0.25, 0.25, plinth_mat)
    sweep_layer(2.4, wall_h, 1.0, 1.0, 0.0, 0.0, wall_mat)
    sweep_layer(wall_h - 0.35, wall_h + 0.35, 1.0, 1.0, 0.35, 0.35, trim_mat)
    sweep_layer(wall_h + 0.35, wall_h + 0.35 + roof_h, 1.0, 0.08, 0.25, 0.0, roof_mat)

    # Crisp dark window rows along both sides of the swept wing
    if lod < 2:
        spacing = 5.0 if lod == 0 else 9.0
        for i in range(n - 1):
            x0, y0, w0 = pts_w[i]
            x1, y1, w1 = pts_w[i + 1]
            dx, dy = x1 - x0, y1 - y0
            L = math.hypot(dx, dy)
            if L < 3.5:
                continue
            ux, uy = dx / L, dy / L
            nx, ny = -uy, ux
            cnt = max(1, int(L / spacing))
            for side in (-1, 1):
                for k in range(cnt):
                    t = (k + 0.5) / cnt
                    hw = w0 + (w1 - w0) * t
                    cx = x0 + dx * t + side * nx * (hw + 0.14)
                    cy = y0 + dy * t + side * ny * (hw + 0.14)
                    for wz0, wh in ((3.4, 2.5), (7.2, 2.3)):
                        if wz0 + wh < wall_h - 0.7:
                            # Thin box protruding 0.18 m so it never Z-fights
                            p_low = [
                                (cx - ux * 0.8 - side * nx * 0.10, cy - uy * 0.8 - side * ny * 0.10, wz0),
                                (cx + ux * 0.8 - side * nx * 0.10, cy + uy * 0.8 - side * ny * 0.10, wz0),
                                (cx + ux * 0.8 + side * nx * 0.12, cy + uy * 0.8 + side * ny * 0.12, wz0),
                                (cx - ux * 0.8 + side * nx * 0.12, cy - uy * 0.8 + side * ny * 0.12, wz0),
                            ]
                            p_hi = [(px, py, wz0 + wh) for px, py, _ in p_low]
                            m.prism(p_low, p_hi, glass)


def add_central_tower(m, tx, ty, mats, lod):
    """Thorvald Jorgensen's 106 m central copper spire with three stacked royal crowns."""
    granite = mats["granite"]
    gdark = mats["granite_dark"]
    trim = mats["trim"]
    cb = mats["copper_brown"]
    cg = mats["copper_green"]
    gold = mats["gold"]
    glass = mats["glass"]
    mullion = mats["mullion"]

    # 1. Massive square granite tower base (z = BASE..38.8 m)
    m.block(tx, ty, BASE, 19.6, 19.6, -BASE + 5.2, gdark)
    m.block(tx, ty, 5.2, 18.8, 18.8, 30.8, granite)
    m.block(tx, ty, 36.0, 20.6, 20.6, 1.4, trim)
    m.block(tx, ty, 37.4, 19.8, 19.8, 1.6, granite)
    # Patinated green copper collar skirt at z = 39.0..41.2 m
    m.block(tx, ty, 39.0, 18.4, 18.4, 2.2, cg, top=(15.4, 15.4))
    # Central Ridebane portal and tall upper windows on tower granite base
    if lod < 2:
        m.block(tx - 9.45, ty, 0.5, 0.35, 5.2, 7.6, glass)
        for wz, wh, ww in ((11.5, 4.8, 2.8), (19.0, 3.6, 2.6), (26.0, 3.8, 2.8)):
            m.block(tx - 9.45, ty, wz, 0.30, ww, wh, glass)
            if lod == 0:
                m.block(tx - 9.52, ty, wz + wh * 0.48, 0.24, ww, 0.24, mullion)

    # 2. First copper tower stage: square viewing hall (z = 41.2..58.5 m, viewing deck 44 m)
    m.block(tx, ty, 41.2, 14.8, 14.8, 1.4, cb)
    m.block(tx, ty, 42.6, 13.8, 13.8, 14.8, cb)
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(tx + sx * 6.5, ty + sy * 6.5, 42.6, 2.1, 2.1, 14.8, cb)
    if lod < 2:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ox, oy = tx + dx * 6.95, ty + dy * 6.95
            wsx = 0.35 if dx else 4.2
            wsy = 0.35 if dy else 4.2
            m.block(ox, oy, 45.2, wsx, wsy, 8.6, glass)
    m.block(tx, ty, 57.4, 16.0, 16.0, 1.6, cb, top=(15.2, 15.2))

    # 3. Smooth Baroque copper dome/shoulder (z = 59.0..69.5 m)
    n_s = (20, 14, 8)[lod]
    shoulder_levels = [
        (59.0, 7.5), (61.2, 7.3), (63.5, 6.7), (65.8, 6.0), (67.8, 5.0), (69.5, 4.5),
    ]
    add_smooth_section(m, tx, ty, shoulder_levels, cb, n_s)
    if lod == 0:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            m.block(tx + dx * 6.6, ty + dy * 6.6, 60.5,
                    1.1 if dx else 3.6, 1.1 if dy else 3.6, 4.6, cb)

    # 4. Second copper lantern stage (tall octagonal arcade, z = 69.5..88.8 m)
    add_smooth_section(m, tx, ty, [(69.5, 4.8), (70.5, 4.8)], cb, n_s)
    add_smooth_section(m, tx, ty, [(70.5, 4.2), (80.5, 3.8)], cb, n_s)
    if lod < 2:
        for k in range(8 if lod == 0 else 4):
            a = math.tau * k / (8 if lod == 0 else 4)
            rx, ry = tx + 4.05 * math.cos(a), ty + 4.05 * math.sin(a)
            m.beam((rx, ry, 71.2), (rx, ry, 79.8), 0.72, glass, sides=4)
    add_smooth_section(m, tx, ty, [
        (80.5, 4.5), (81.6, 4.5), (83.0, 3.8), (85.2, 3.3), (87.4, 2.7), (88.8, 2.3),
    ], cb, n_s)

    # 5. Gilded collar ring + THREE STACKED GREEN-COPPER ROYAL CROWNS (z = 88.8..106.0 m!)
    add_smooth_section(m, tx, ty, [(88.8, 2.55), (90.0, 2.55)], gold, n_s)
    add_smooth_section(m, tx, ty, [
        (90.0, 2.25), (91.4, 2.75), (93.2, 2.55), (94.6, 1.50), (95.4, 0.90),
    ], cg, n_s)
    add_smooth_section(m, tx, ty, [(95.4, 1.15), (96.2, 1.15)], gold, n_s)
    add_smooth_section(m, tx, ty, [
        (96.2, 1.05), (97.4, 1.65), (98.8, 1.45), (99.8, 0.65),
    ], cg, n_s)
    add_smooth_section(m, tx, ty, [
        (99.8, 0.70), (100.8, 1.15), (102.0, 0.95), (102.6, 0.40),
    ], cg, n_s)
    m.beam((tx, ty, 102.4), (tx, ty, 106.0), 0.24, cg, sides=6, end_width=0.10)
    m.block(tx + 0.55, ty, 104.6, 1.1, 0.10, 0.75, gold)


def add_marble_bridge_pavilion(m, px, py, mats, lod):
    """Twin 1740s sandstone Rococo Marble Bridge gate pavilions framing the SW entrance."""
    sand = mats["sandstone"]
    trim = mats["trim"]
    gold = mats["gold"]
    glass = mats["glass"]

    m.block(px, py, BASE, 6.4, 10.8, -BASE + 10.8, sand)
    m.block(px, py, 10.6, 6.9, 11.3, 0.9, trim)
    m.block(px, py, 11.5, 5.4, 8.2, 3.6, sand, top=(3.6, 2.6))
    add_smooth_section(m, px, py, [(15.0, 0.75), (15.7, 1.05), (16.4, 0.65), (16.9, 0.20)],
                       gold, (12, 8, 6)[lod])
    if lod < 2:
        m.block(px - 3.15, py, 0.0, 0.35, 3.4, 6.2, glass)
        m.block(px + 3.15, py, 0.0, 0.35, 3.4, 6.2, glass)


def build(m, lod):
    mats = make_materials()
    granite = mats["granite"]
    gdark = mats["granite_dark"]
    trim = mats["trim"]
    rococo = mats["rococo"]
    cb = mats["copper_brown"]
    cg = mats["copper_green"]
    slate = mats["slate"]
    glass = mats["glass"]
    mullion = mats["mullion"]

    # =========================================================================
    # 1. THE 1928 GRANITE NEO-BAROQUE PALACE (x = +17.5 .. +141.5, y = -52.5 .. +64.8)
    # =========================================================================
    # 1a. East/NE Main Central Range facing Christiansborg Slotsplads (x = 112.8..140.2)
    add_pitched_box(m, 126.5, SY, 0.0, 27.4, 116.8, 22.8, 10.2,
                    granite, cb, trim, gdark, axis="y", hip_ratio=0.86, mansard=True)
    for by in (49.8, -37.8):
        add_pitched_box(m, 139.2, by, 0.0, 6.2, 19.6, 23.4, 9.4,
                        granite, cb, trim, gdark, axis="y", hip_ratio=0.68, mansard=True)
    m.block(140.4, SY, BASE, 2.2, 22.0, -BASE + 23.8, granite)
    m.block(140.6, SY, 23.6, 2.6, 22.8, 1.0, trim)
    m.block(140.2, SY, 24.6, 2.2, 19.0, 4.2, granite, top=(1.8, 2.0))

    # 1b. North/NW Main Wing (Prins Jorgens Gard side; slightly overlaps forward pavilion for clean roof)
    add_pitched_box(m, 83.2, 52.7, 0.0, 64.0, 23.4, 22.4, 9.6,
                    granite, cb, trim, gdark, axis="x", hip_ratio=0.92, mansard=True)

    # 1c. South/SE Main Wing (Rigsdagsgarden side)
    add_pitched_box(m, 83.5, -40.5, 0.0, 64.0, 23.8, 22.4, 9.6,
                    granite, cb, trim, gdark, axis="x", hip_ratio=0.92, mansard=True)

    # 1d. Two Massive Projecting Forward Corner Pavilions facing the Ridebane (taller mansard roofs!)
    add_pitched_box(m, 35.1, 49.2, 0.0, 35.4, 30.4, 24.0, 12.2,
                    granite, cb, trim, gdark, axis="x", hip_ratio=0.58, mansard=True)
    # NW inner stepped balustrade wing
    m.block(43.2, 29.8, BASE, 19.2, 9.2, -BASE + 4.8, gdark)
    m.block(43.2, 29.8, 4.8, 19.0, 9.0, 18.2, granite)
    m.block(43.2, 29.8, 22.6, 19.8, 9.8, 1.0, trim)
    m.block(43.2, 29.8, 23.6, 18.8, 8.8, 1.2, granite)

    add_pitched_box(m, 35.4, -37.8, 0.0, 35.4, 29.4, 24.0, 12.2,
                    granite, cb, trim, gdark, axis="x", hip_ratio=0.58, mansard=True)
    # SE inner stepped balustrade wing
    m.block(43.5, -18.5, BASE, 19.2, 10.0, -BASE + 4.8, gdark)
    m.block(43.5, -18.5, 4.8, 19.0, 9.8, 18.2, granite)
    m.block(43.5, -18.5, 22.6, 19.8, 10.6, 1.0, trim)
    m.block(43.5, -18.5, 23.6, 18.8, 9.6, 1.2, granite)

    # Lower recessed tower-court projection (x = 105.4..113.0, y = -2.9..15.7)
    m.block(109.2, SY, BASE, 7.6, 18.6, -BASE + 4.8, gdark)
    m.block(109.2, SY, 4.8, 7.4, 18.4, 18.2, granite)
    m.block(109.2, SY, 22.6, 8.0, 19.2, 1.0, trim)

    # 1e. Iconic 106 m Central Tower
    add_central_tower(m, 117.5, SY, mats, lod)

    # 1f. Connecting side wings / gallery corridors
    add_pitched_box(m, 28.6, -72.4, 0.0, 8.8, 40.0, 13.5, 4.5,
                    rococo, slate, trim, gdark, axis="y", hip_ratio=0.88)
    add_pitched_box(m, 128.1, -72.1, 0.0, 13.3, 40.0, 14.5, 5.0,
                    rococo, slate, trim, gdark, axis="y", hip_ratio=0.88)
    add_pitched_box(m, 32.2, 78.3, 0.0, 16.0, 28.2, 14.5, 5.2,
                    rococo, slate, trim, gdark, axis="y", hip_ratio=0.82)

    # 1g. Complete facade windows on ALL outer AND inner courtyard elevations!
    z_palace = [(6.2, 3.6, 2.0), (11.5, 5.2, 2.2), (18.2, 2.8, 1.9)]
    # Ridebane west fronts of forward pavilions & inner returns
    add_facade_windows(m, 17.4, 49.2, -1, 0, 24.0, 5, z_palace, glass, mullion, lod)
    add_facade_windows(m, 17.8, -37.8, -1, 0, 24.0, 5, z_palace, glass, mullion, lod)
    add_facade_windows(m, 33.7, 29.8, -1, 0, 7.0, 2, z_palace, glass, mullion, lod)
    add_facade_windows(m, 34.0, -18.5, -1, 0, 7.5, 2, z_palace, glass, mullion, lod)
    # Inner courtyard faces of NW/SE returns + NW/SE main wings
    add_facade_windows(m, 43.2, 25.3, 0, -1, 14.0, 3, z_palace, glass, mullion, lod)
    add_facade_windows(m, 43.5, -13.6, 0, 1, 14.0, 3, z_palace, glass, mullion, lod)
    add_facade_windows(m, 83.0, 41.0, 0, -1, 52.0, 10, z_palace, glass, mullion, lod)
    add_facade_windows(m, 83.0, -28.6, 0, 1, 52.0, 10, z_palace, glass, mullion, lod)
    # Inner courtyard face of central range flanking tower
    add_facade_windows(m, 112.8, 28.0, -1, 0, 21.0, 5, z_palace, glass, mullion, lod)
    add_facade_windows(m, 112.8, -15.5, -1, 0, 21.0, 5, z_palace, glass, mullion, lod)
    # Outer Slotsplads east facade & long north/south flanks
    add_facade_windows(m, 140.2, SY, 1, 0, 96.0, 18, z_palace, glass, mullion, lod)
    add_facade_windows(m, 80.0, 64.4, 0, 1, 108.0, 20, z_palace, glass, mullion, lod)
    add_facade_windows(m, 80.0, -52.4, 0, -1, 108.0, 20, z_palace, glass, mullion, lod)

    if lod == 0:
        for py in (49.2, -37.8):
            for u in (-10.0, -5.0, 0.0, 5.0, 10.0):
                m.block(18.5, py + u, 25.0, 1.8, 2.0, 2.8, cg)

    # Equestrian statue of King Christian IX on inner courtyard axis
    if lod < 2:
        m.block(74.0, SY, 0.0, 3.6, 3.6, 3.8, gdark)
        m.block(74.0, SY, 3.8, 1.6, 3.0, 3.6, cg)

    # =========================================================================
    # 2. 1740s ROCOCO RIDING GROUND COMPLEX (Continuous miter-swept wings!)
    # =========================================================================
    nw_ribbon = [
        (24.5, 82.8, 11.8), (-22.0, 81.2, 11.8), (-95.0, 80.0, 11.8),
        (-106.5, 78.2, 9.5), (-116.5, 73.5, 8.5), (-124.2, 65.5, 7.6),
        (-129.0, 55.2, 6.8), (-133.0, 43.0, 6.0), (-137.0, 31.0, 4.6),
        (-139.0, 20.4, 3.2),
    ]
    add_swept_wing(m, nw_ribbon, 12.0, 4.8, rococo, slate, gdark, trim, glass, lod)
    add_marble_bridge_pavilion(m, -139.1, 15.3, mats, lod)

    se_ribbon = [
        (24.0, -70.5, 11.0), (-22.0, -69.2, 11.0), (-95.0, -68.5, 11.0),
        (-106.5, -66.8, 9.0), (-116.5, -61.8, 8.0), (-124.0, -53.8, 7.2),
        (-128.8, -43.5, 6.4), (-133.0, -31.5, 5.6), (-136.8, -19.5, 4.4),
        (-138.8, -9.5, 3.2),
    ]
    add_swept_wing(m, se_ribbon, 12.0, 4.8, rococo, slate, gdark, trim, glass, lod)
    add_marble_bridge_pavilion(m, -138.8, -4.5, mats, lod)


if __name__ == "__main__":
    export("christiansborg-palace", SIZE, build)
