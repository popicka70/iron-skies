"""Wroclaw Old Town Hall (Ratusz we Wroclawiu / Breslauer Rathaus)
(spec 0010 R16b, poland-west-1944).

13th-16th c. Late Gothic / Renaissance civic masterpiece on the Rynek of
Wroclaw (Breslau):
  - Main Central Hall (49 x 16 m) with steep red clay-tile gabled roof (28.5 m),
    crowned at the east end (+X) by the iconic richly ornamented Late Gothic
    golden-ochre plastered tracery gable with stepped pinnacles and the 1580
    astronomical clock.
  - Parallel South Burghers' Wing (49 x 10 m, 21.5 m ridge) articulated by three
    ornate projecting bay-window turrets with steep patinated green-copper
    pyramidal spires (the large SE corner oriel turret rises to 32.5 m) and
    stepped ochre dormer gables along the south eave.
  - North Aldermen's Wing (18 x 8 m, 21.5 m gabled roof + east stepped gable)
    and NW rear masonry range enclosing the compact courtyard.
  - 66 m Clock Tower at the NW corner (8.0 x 8.2 m): massive red-brick shaft
    with four corner bartizan turrets, octagonal Renaissance clock stage, and
    multi-tier patinated green-copper Baroque cupola + open lantern helmet.

Mid-1944 state: intact (unlike most of Breslau, the Town Hall survived the 1945
siege with relatively light damage; intact in mid-1944). Plain architectural
exterior only (no occupation flags, banners or insignia).

Round 43 (wave 43A, model-only polish) rebuilds the town hall inside the
unchanged 53.274 x 36.005 m envelope, 97.8342 deg heading, -10.0 m brick
footings and 66.0 m apex: the 1580 east gable gains carved stone volute
pinnacles, a black-and-gold astronomical sun/moon clock dial and terracotta
reliefs; the three south oriels gain traceried sandstone aprons, mullioned
cross-windows and ribbed copper spirelets; the south facade gains carved
sandstone dormers and a deep red-brick arcaded gallery; and the NW tower gains
four corner bartizans, black-and-gold clock dials, an open Renaissance
balustrade gallery and a ribbed verdigris-copper onion spire and finial.

OSM anchor: way/859819576 in pinned dolnoslaskie-261201.osm.pbf; oriented
envelope 53.280 x 36.000 m, +X bearing 97.8342 deg (East toward the iconic
astronomical-clock east gable; -Y South facing the Rynek).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; 126.89 m MSL,
urban DSM span 125.35..127.43 m). -10.0 m brick footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (53.280, 36.000)
BASE = -10.0


def make_materials():
    return {
        # Rich Silesian red brick (calibrated on Godot midday capture)
        "brick": material("WroclawRatuszBrick", (0.178, 0.060, 0.039), 0.90),
        "brick_lt": material("WroclawRatuszBrickWarm", (0.208, 0.078, 0.048), 0.89),
        "brick_dk": material("WroclawRatuszBrickDark", (0.118, 0.041, 0.027), 0.92),
        # Warm golden-ochre Renaissance/Gothic gable plaster & carved sandstone trim
        "ochre": material("WroclawRatuszOchreGable", (0.438, 0.318, 0.178), 0.88),
        "ochre_lt": material("WroclawRatuszOchreLight", (0.492, 0.372, 0.218), 0.86),
        "stone": material("WroclawRatuszSandstone", (0.420, 0.368, 0.298), 0.88),
        "stone_dk": material("WroclawRatuszSandstoneDark", (0.318, 0.276, 0.222), 0.90),
        # Deep Silesian red clay-tile roofs
        "tile": material("WroclawRatuszClayTile", (0.228, 0.070, 0.032), 0.84),
        "tile_dk": material("WroclawRatuszClayRidge", (0.155, 0.046, 0.022), 0.86),
        # Patinated green-copper tower helmet and bay-window spires
        "copper": material("WroclawRatuszCopper", (0.098, 0.286, 0.208), 0.46, metallic=0.38),
        "gold": material("WroclawRatuszClockGold", (0.760, 0.560, 0.140), 0.25, metallic=0.86),
        "dark": material("WroclawRatuszWindow", (0.024, 0.027, 0.034), 0.72),
        "void": material("WroclawRatuszArcadeVoid", (0.034, 0.030, 0.028), 0.88),
    }


def cyl_x(m, cx, cy, cz, r, length, mat, sides=12):
    """Horizontal thin cylinder with its axis along X (east/west dial, ring)."""
    verts = []
    for sx in (-0.5, 0.5):
        for i in range(sides):
            a = math.tau * i / sides
            verts.append((cx + sx * length, cy + r * math.cos(a), cz + r * math.sin(a)))
    faces = []
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((i, j, sides + j, sides + i))
    faces.append(tuple(reversed(range(sides))))
    faces.append(tuple(sides + i for i in range(sides)))
    m.add(verts, faces, mat)


def cyl_y(m, cx, cy, cz, r, length, mat, sides=12):
    """Horizontal thin cylinder with its axis along Y (north/south dial, ring)."""
    verts = []
    for sy in (-0.5, 0.5):
        for i in range(sides):
            a = math.tau * i / sides
            verts.append((cx + r * math.cos(a), cy + sy * length, cz + r * math.sin(a)))
    faces = []
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((i, j, sides + j, sides + i))
    faces.append(tuple(reversed(range(sides))))
    faces.append(tuple(sides + i for i in range(sides)))
    m.add(verts, faces, mat)


def add_gable_prism_x(m, x0, x1, cy, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)],
            [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)], mat)


def add_gable_prism_y(m, cx, y0, y1, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(cx - hw, y0, z0), (cx + hw, y0, z0), (cx, y0, z0 + rise)],
            [(cx - hw, y1, z0), (cx + hw, y1, z0), (cx, y1, z0 + rise)], mat)


def add_scroll(m, gx, cy, z, face_x, stone, lod):
    """Carved S-volute on the gable cheek (in the Y-Z plane)."""
    m.block(gx, cy, z, 0.42, 0.46, 0.55, stone)
    if lod < 2:
        # two curling stone arms
        m.beam((gx, cy, z + 0.52), (gx, cy + 0.34, z + 0.86), 0.18, stone, sides=5)
        m.beam((gx, cy + 0.34, z + 0.86), (gx, cy + 0.12, z + 1.05), 0.14, stone, sides=5)
        m.beam((gx, cy, z + 0.52), (gx, cy - 0.30, z + 0.80), 0.16, stone, sides=5)
        m.beam((gx, cy - 0.30, z + 0.80), (gx, cy - 0.10, z + 0.98), 0.12, stone, sides=5)
    # slender stone finial
    section(m, gx, cy, [(z + 1.02, 0.20), (z + 1.36, 0.12), (z + 1.55, 0.035)],
            stone, (6, 5, 4)[lod], math.pi / 6)


def add_ornate_gable_x(m, gx, cy, z0, span, rise, thick, face_mat, trim_mat, dark,
                       stone, lod, has_clock=False, gold=None):
    """Late Gothic Silesian stepped, voluted and pinnacled gable perpendicular to X."""
    tiers = [(1.0, 0.0, 0.32), (0.76, 0.32, 0.62), (0.48, 0.62, 0.86), (0.20, 0.86, 1.0)]
    for frac, t0, t1 in tiers:
        zb = z0 + t0 * rise
        hh = (t1 - t0) * rise
        m.block(gx, cy, zb, thick, span * frac, hh, face_mat)
    # terracotta / carved relief band across the gable base
    if lod < 2:
        for i in range(7):
            u = (i + 0.5) / 7 - 0.5
            m.block(gx + thick * 0.55, cy + u * span * 0.86, z0 + 0.45,
                    0.14, span * 0.86 / 7 * 0.62, 0.70, face_mat if i % 2 else trim_mat)
    # Vertical brick/stone tracery ribs & tall spire pinnacles
    if lod < 2:
        for s in (-0.44, -0.30, -0.15, 0.0, 0.15, 0.30, 0.44):
            h_p = rise * max(0.28, 1.04 - abs(s) * 1.48)
            py = cy + s * span
            m.block(gx + 0.18, py, z0, 0.48, 0.55, h_p + 1.8, trim_mat, top=(0.24, 0.24))
            section(m, gx + 0.18, py, [(z0 + h_p + 1.8, 0.19), (z0 + h_p + 2.35, 0.10),
                                       (z0 + h_p + 2.75, 0.03)], stone, (6, 5, 4)[lod], math.pi / 6)
    # carved stone volutes on the lower tier cheeks
    for s in (-1, 1):
        if lod < 2:
            add_scroll(m, gx + 0.10, cy + s * span * 0.42, z0 + rise * 0.18, 0.0, stone, lod)
        if lod == 0:
            add_scroll(m, gx + 0.10, cy + s * span * 0.26, z0 + rise * 0.48, 0.0, stone, lod)
    if has_clock and gold is not None:
        # Famous 1580 astronomical clock: black face, gilded ring, sun & moon discs, hands
        cz = z0 + rise * 0.30
        fx = gx + thick * 0.5
        cyl_x(m, fx + 0.10, cy, cz, 1.62, 0.10, gold, 16)
        cyl_x(m, fx + 0.16, cy, cz, 1.46, 0.10, dark, 16)
        # outer zodiac ring ticks
        for i in range(12):
            a = math.tau * i / 12
            m.block(fx + 0.20, cy + 1.30 * math.cos(a), cz + 1.30 * math.sin(a),
                    0.05, 0.10, 0.10, gold)
        # sun disc (upper) and moon crescent (lower)
        cyl_x(m, fx + 0.22, cy + 0.35, cz + 0.55, 0.34, 0.08, gold, 12)
        cyl_x(m, fx + 0.22, cy - 0.38, cz - 0.52, 0.26, 0.08, stone, 12)
        cyl_x(m, fx + 0.26, cy - 0.24, cz - 0.42, 0.20, 0.06, dark, 10)
        # hands
        m.beam((fx + 0.28, cy, cz), (fx + 0.28, cy + 0.10, cz + 1.05), 0.06, gold, sides=4)
        m.beam((fx + 0.28, cy, cz), (fx + 0.28, cy + 0.72, cz - 0.10), 0.05, gold, sides=4)
        # moulded clock frame
        for sy in (-1, 1):
            m.block(fx + 0.06, cy + sy * 1.72, cz - 1.85, 0.16, 0.24, 3.7, stone)
        m.block(fx + 0.06, cy, cz + 1.78, 0.16, 3.55, 0.24, stone)
        m.block(fx + 0.06, cy, cz - 1.78, 0.16, 3.55, 0.24, stone)


def add_cross_window(m, axis, u, face, sign, z0, w, h, stone, dark, lod):
    """Recessed late-Gothic/Renaissance cross-window with mullion and transom."""
    if axis == 0:
        m.block(u, face + sign * 0.03, z0, w + 0.50, 0.12, h + 0.44, stone)
        m.block(u, face + sign * 0.10, z0 + 0.15, w, 0.10, h + 0.12, dark)
        m.beam((u, face + sign * 0.17, z0 + 0.2), (u, face + sign * 0.17, z0 + h + 0.15),
               0.14, stone, sides=4)
        if lod < 2:
            m.beam((u - w / 2, face + sign * 0.17, z0 + h * 0.55),
                   (u + w / 2, face + sign * 0.17, z0 + h * 0.55), 0.12, stone, sides=4)
    else:
        m.block(face + sign * 0.03, u, z0, 0.12, w + 0.50, h + 0.44, stone)
        m.block(face + sign * 0.10, u, z0 + 0.15, 0.10, w, h + 0.12, dark)
        m.beam((face + sign * 0.17, u, z0 + 0.2), (face + sign * 0.17, u, z0 + h + 0.15),
               0.14, stone, sides=4)
        if lod < 2:
            m.beam((face + sign * 0.17, u - w / 2, z0 + h * 0.55),
                   (face + sign * 0.17, u + w / 2, z0 + h * 0.55), 0.12, stone, sides=4)


def add_arcade_bay(m, u, face, sign, z0, w, h, stone, dark, lod):
    """Deep red-brick ground-floor arcade bay with a dark recess and stone archivolt."""
    m.block(u, face + sign * 0.05, z0, w, 0.14, h + 0.35, dark)
    if lod < 2:
        # stepped pointed archivolt of three stone orders
        for k in range(3):
            span = w * (1.0 - k * 0.16)
            m.block(u, face + sign * (0.12 + k * 0.03), z0 + h - 0.25 + k * 0.12,
                    span, 0.10, 0.34, stone)
            m.block(u - span * 0.5 + 0.16, face + sign * (0.12 + k * 0.03), z0,
                    0.30, 0.10, h - 0.2, stone)
            m.block(u + span * 0.5 - 0.16, face + sign * (0.12 + k * 0.03), z0,
                    0.30, 0.10, h - 0.2, stone)
        # small carved impost blocks
        for s in (-1, 1):
            m.block(u + s * (w * 0.42), face + sign * 0.16, z0 + h - 0.5,
                    0.42, 0.18, 0.32, stone)
    else:
        m.block(u, face + sign * 0.12, z0, w * 0.9, 0.10, h, stone)


def add_bay_turret(m, x0, x1, y0, y1, z_wall, z_spire, brick, brick_dk, stone, stone_dk,
                   copper, gold, dark, lod, ornate_se=False):
    """Projecting Gothic bay-window oriel with traceried apron and copper spirelet."""
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)
    w = x1 - x0
    d = y1 - y0
    m.block(cx, cy, BASE, w, d, -BASE + z_wall, brick)
    # Carved sandstone apron / traceried sill band under the oriel windows
    m.block(cx, cy, z_wall - 1.35, w + 0.50, d + 0.50, 1.40, stone)
    if lod < 2:
        for i in range(4):
            u = (i + 0.5) / 4 - 0.5
            m.block(cx + u * w * 0.78, y0 - 0.10, z_wall - 1.10,
                    w * 0.78 / 4 * 0.55, 0.16, 0.80, stone_dk)
            m.block(cx + u * w * 0.78, y1 + 0.10, z_wall - 1.10,
                    w * 0.78 / 4 * 0.55, 0.16, 0.80, stone_dk)
    m.block(cx, cy, 4.5, w + 0.30, d + 0.30, 0.55, stone)
    m.block(cx, cy, 9.2, w + 0.30, d + 0.30, 0.55, stone)
    # Recessed mullioned cross-windows on the south face and returns
    if lod < 2:
        add_cross_window(m, 0, cx, y0 - 0.05, -1, 5.3, w * 0.58, 3.0, stone, dark, lod)
        add_cross_window(m, 0, cx, y0 - 0.05, -1, 10.0, w * 0.58, 2.9, stone, dark, lod)
        add_cross_window(m, 1, cy, x0 - 0.05, -1, 5.4, d * 0.55, 2.8, stone, dark, lod)
    # Steep green-copper pyramidal/hipped spire
    spire_h = z_spire - z_wall
    if ornate_se:
        m.block(cx, cy, z_wall, w + 0.25, d + 0.25, spire_h * 0.48, copper,
                top=(w * 0.32, d * 0.32))
        n_s = (12, 9, 6)[lod]
        r_mid = min(w, d) * 0.24
        section(m, cx, cy, [
            (z_wall + spire_h * 0.44, r_mid * 1.1),
            (z_wall + spire_h * 0.62, r_mid * 0.85),
            (z_wall + spire_h * 0.68, r_mid * 1.05),
            (z_spire - 1.8, 0.14),
        ], copper, n_s)
        if lod < 2:
            for i in range(8):
                a = math.tau * i / 8
                m.beam((cx + r_mid * math.cos(a), cy + r_mid * math.sin(a), z_wall + spire_h * 0.46),
                       (cx + 0.16 * math.cos(a), cy + 0.16 * math.sin(a), z_spire - 1.9),
                       0.08, copper, sides=4)
        m.beam((cx, cy, z_spire - 1.9), (cx, cy, z_spire), 0.12, gold, sides=4, end_width=0.04)
        if lod < 2:
            # corner sandstone pinnacles at the base of the spire
            for sx in (-1, 1):
                for sy in (-1, 1):
                    m.block(cx + sx * w * 0.44, cy + sy * d * 0.44, z_wall,
                            0.65, 0.65, 3.2, stone, top=(0.15, 0.15))
    else:
        m.block(cx, cy, z_wall, w + 0.25, d + 0.25, spire_h - 1.0, copper, top=(0.25, 0.25))
        if lod < 2:
            for i in range(4):
                a = math.tau * i / 4 + math.pi / 4
                m.beam((cx + min(w, d) * 0.42 * math.cos(a), cy + min(w, d) * 0.42 * math.sin(a), z_wall),
                       (cx + 0.12 * math.cos(a), cy + 0.12 * math.sin(a), z_spire - 1.1),
                       0.07, copper, sides=4)
        m.beam((cx, cy, z_spire - 1.1), (cx, cy, z_spire), 0.10, gold, sides=4, end_width=0.04)


def add_dormer(m, dx, z_eave, stone, stone_dk, tile, dark, lod):
    """Carved sandstone dormer with a small pointed gable on the south roof slope."""
    m.block(dx, -15.0, z_eave - 0.2, 5.0, 0.95, 3.4, stone)
    m.block(dx, -15.45, z_eave + 0.35, 2.4, 0.30, 1.9, dark)
    if lod < 2:
        for sy in (-1, 1):
            m.block(dx + sy * 1.35, -15.42, z_eave + 0.2, 0.35, 0.42, 2.4, stone_dk)
        m.block(dx, -15.40, z_eave + 2.55, 3.2, 0.32, 0.32, stone)
    m.prism([(dx - 2.5, -15.5, z_eave + 3.2), (dx + 2.5, -15.5, z_eave + 3.2),
             (dx, -15.5, z_eave + 5.4)],
            [(dx - 2.5, -14.9, z_eave + 3.2), (dx + 2.5, -14.9, z_eave + 3.2),
             (dx, -14.9, z_eave + 5.4)], stone)
    # small carved finial
    section(m, dx, -15.2, [(z_eave + 5.3, 0.24), (z_eave + 6.0, 0.10),
                           (z_eave + 6.5, 0.03)], stone_dk, (6, 5, 4)[lod], math.pi / 6)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_lt = mats["brick_lt"]
    brick_dk = mats["brick_dk"]
    ochre = mats["ochre"]
    ochre_lt = mats["ochre_lt"]
    stone = mats["stone"]
    stone_dk = mats["stone_dk"]
    tile = mats["tile"]
    tile_dk = mats["tile_dk"]
    copper = mats["copper"]
    gold = mats["gold"]
    dark = mats["dark"]
    void = mats["void"]

    # --- 1. Main Central Hall (x=-26.0..+23.1, y=-6.2..+9.8, ridge 28.5 m) ---
    eave_main = 14.8
    rise_main = 13.7  # ridge 28.5 m
    m.block(-1.45, 1.8, BASE, 49.1, 16.0, -BASE + eave_main, brick)
    # brick pilaster strips and stone stringcourses
    if lod < 2:
        for bx in range(-24, 23, 4):
            for sy in (-1, 1):
                m.block(bx, 1.8 + sy * 8.05, 3.0, 0.45, 0.10, eave_main - 3.0, brick_lt)
    m.block(-1.45, 1.8, 0.0, 49.4, 16.3, 1.4, stone)
    m.block(-1.45, 1.8, eave_main - 0.5, 49.5, 16.4, 0.65, stone)
    # Steep red clay-tile roof
    add_gable_prism_x(m, -25.8, 22.9, 1.8, eave_main, 16.4, rise_main, tile)
    m.block(-1.45, 1.8, eave_main + rise_main - 0.45, 48.4, 0.8, 0.45, tile_dk)
    # Iconic ornate golden-ochre Late Gothic East Gable + astronomical clock (x=+22.9)
    add_ornate_gable_x(m, 22.9, 1.8, eave_main - 0.2, 16.0, rise_main + 1.4, 1.1,
                       ochre, brick, dark, stone, lod, has_clock=True, gold=gold)
    # East wall Gothic cross-windows & warm ochre sandstone portal frame
    if lod < 2:
        m.block(23.15, 1.8, 0.0, 0.45, 15.6, 1.4, stone)
        m.block(23.15, 1.8, 7.6, 0.45, 15.6, 0.55, ochre)
        for wy in (-4.0, -1.3, 1.8, 4.9, 7.6):
            add_cross_window(m, 1, wy + 1.8, 23.2, 1, 2.6, 1.35, 4.1, stone, dark, lod)
            add_cross_window(m, 1, wy + 1.8, 23.2, 1, 8.2, 1.35, 4.5, stone, dark, lod)
    # West stepped brick gable (x=-25.8)
    add_ornate_gable_x(m, -25.8, 1.8, eave_main - 0.2, 16.0, rise_main + 0.6, 1.0,
                       brick, brick_dk, dark, stone, lod, has_clock=False)
    # Slender central ridge fleche (green copper)
    n_f = (10, 7, 6)[lod]
    section(m, 5.0, 1.8, [(27.5, 0.95), (31.5, 0.85), (32.5, 1.05), (37.2, 0.10)], copper, n_f)
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8
            m.beam((5.0 + 0.92 * math.cos(a), 1.8 + 0.92 * math.sin(a), 27.7),
                   (5.0 + 0.12 * math.cos(a), 1.8 + 0.12 * math.sin(a), 37.0),
                   0.07, copper, sides=4)
    m.beam((5.0, 1.8, 37.0), (5.0, 1.8, 38.5), 0.09, gold, sides=4, end_width=0.03)

    # --- 2. South Wing (x=-26.0..+23.0, y=-15.5..-5.4, ridge 21.5 m) ---
    eave_s = 12.8
    rise_s = 8.7  # ridge 21.5 m
    m.block(-1.5, -10.45, BASE, 49.0, 10.1, -BASE + eave_s, brick)
    m.block(-1.5, -10.45, 0.0, 49.3, 10.4, 1.3, stone)
    m.block(-1.5, -10.45, eave_s - 0.5, 49.3, 10.4, 0.6, stone)
    add_gable_prism_x(m, -25.8, 22.8, -10.45, eave_s, 10.4, rise_s, tile)
    m.block(-1.5, -10.45, eave_s + rise_s - 0.4, 48.4, 0.8, 0.45, tile_dk)
    # Ornate east gable of south wing (continuation of the iconic east facade!)
    add_ornate_gable_x(m, 22.8, -10.45, eave_s - 0.2, 10.0, rise_s + 1.0, 0.95,
                       ochre, brick, dark, stone, lod, has_clock=False)
    add_ornate_gable_x(m, -25.8, -10.45, eave_s - 0.2, 10.0, rise_s + 0.5, 0.90,
                       brick, brick_dk, dark, stone, lod, has_clock=False)
    # South facade: deep red-brick arcaded gallery bays and upper cross-windows
    if lod < 2:
        for wx in (-17.0, -13.2, -9.4, -6.0, 2.6, 6.0, 9.4, 12.8):
            add_arcade_bay(m, wx, -15.55, -1, 1.4, 3.5, 4.2, stone, void, lod)
        for wx in (-15.5, -11.8, -8.2, 4.5, 8.5, 12.8):
            add_cross_window(m, 0, wx, -15.55, -1, 7.6, 1.7, 3.6, stone, dark, lod)
    for dx in (-11.8, 8.5):
        add_dormer(m, dx, eave_s, stone, stone_dk, tile, dark, lod)

    # Three projecting Gothic bay-window turrets along the South facade
    add_bay_turret(m, 16.8, 26.4, -17.3, -12.5, 14.5, 32.5,
                   brick, brick_dk, stone, stone_dk, copper, gold, dark, lod, ornate_se=True)
    m.block(24.75, -11.5, BASE, 3.7, 2.4, -BASE + 12.5, brick)
    m.block(24.75, -11.5, 12.5, 3.9, 2.6, 4.8, copper, top=(0.5, 0.5))
    add_bay_turret(m, -4.9, 1.2, -17.8, -15.0, 14.0, 25.5,
                   brick, brick_dk, stone, stone_dk, copper, gold, dark, lod)
    add_bay_turret(m, -26.4, -18.5, -18.0, -14.8, 13.8, 25.0,
                   brick, brick_dk, stone, stone_dk, copper, gold, dark, lod)

    # --- 3. North Wing (way/369084430: x=+4.8..+23.2, y=+9.5..+17.3, ridge 21.5 m) ---
    eave_n = 12.8
    rise_n = 8.7
    m.block(14.0, 13.4, BASE, 18.4, 7.8, -BASE + eave_n, brick)
    m.block(14.0, 13.4, 0.0, 18.7, 8.1, 1.3, stone)
    add_gable_prism_x(m, 4.8, 23.0, 13.4, eave_n, 8.2, rise_n, tile)
    add_ornate_gable_x(m, 23.0, 13.4, eave_n - 0.2, 7.8, rise_n + 0.9, 0.9,
                       ochre, brick, dark, stone, lod, has_clock=False)

    # --- 4. NW Rear Range ---
    m.block(-7.15, 13.25, BASE, 24.1, 8.5, -BASE + 14.2, brick)
    m.block(-7.15, 13.25, 0.0, 24.4, 8.8, 1.3, stone)
    add_gable_prism_x(m, -19.2, 4.9, 13.25, 14.2, 8.8, 6.4, tile)
    m.block(-22.3, 10.1, BASE, 6.2, 3.6, -BASE + 15.0, brick)
    m.block(-22.3, 10.1, 15.0, 6.4, 3.8, 3.2, tile, top=(2.4, 0.4))
    if lod < 2:
        for wx in (-15.0, -10.5, -6.0, -1.5, 9.0, 14.0, 18.8):
            add_cross_window(m, 0, wx, 17.45, 1, 3.2, 1.5, 3.2, stone, dark, lod)
            add_cross_window(m, 0, wx, 17.45, 1, 8.2, 1.5, 3.2, stone, dark, lod)

    # --- 5. Iconic 66 m Clock Tower (x=-25.4..-17.4, y=+0.9..+9.1) ---
    tx, ty = -21.4, 5.0
    m.block(tx, ty, BASE, 8.2, 8.2, -BASE + 33.5, brick)
    # stone quoin bands
    m.block(tx, ty, 24.5, 8.6, 8.6, 0.8, stone)
    m.block(tx, ty, 33.2, 9.0, 9.0, 1.1, stone)
    if lod < 2:
        # tall vertical recessed Gothic lancets on the tower shaft
        for s in (-1.6, 1.6):
            for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                if nx == 0:
                    add_cross_window(m, 0, tx + s, ty + ny * 4.15, ny, 15.5, 1.0, 15.5,
                                     stone, dark, lod)
                else:
                    add_cross_window(m, 1, ty + s, tx + nx * 4.15, nx, 15.5, 1.0, 15.5,
                                     stone, dark, lod)
        # four slender corner bartizan turrets with copper cone caps
        for sx in (-1, 1):
            for sy in (-1, 1):
                bx = tx + sx * 4.05
                by = ty + sy * 4.05
                section(m, bx, by, [(30.8, 0.95), (31.6, 1.10), (37.0, 1.05)],
                        brick_dk, (10, 7, 6)[lod])
                section(m, bx, by, [(37.0, 1.22), (37.6, 1.12), (39.6, 0.12)],
                        copper, (10, 7, 6)[lod])
                m.beam((bx, by, 39.5), (bx, by, 40.2), 0.10, gold, sides=4, end_width=0.03)
                if lod == 0:
                    for i in range(8):
                        a = math.tau * i / 8
                        m.block(bx + 1.04 * math.cos(a), by + 1.04 * math.sin(a), 32.2,
                                0.26, 0.26, 3.6, stone_dk)

    # Octagonal Renaissance clock stage (33.8..42.8 m)
    n_t = (12, 9, 6)[lod]
    section(m, tx, ty, [(33.8, 4.2), (42.5, 4.0)], ochre, n_t, math.pi / n_t)
    if lod < 2:
        # corner pilasters on the octagon
        for i in range(8):
            a = math.tau * i / 8 + math.pi / 8
            m.beam((tx + 4.02 * math.cos(a), ty + 4.02 * math.sin(a), 34.1),
                   (tx + 4.02 * math.cos(a), ty + 4.02 * math.sin(a), 42.2),
                   0.34, stone, sides=4)
    section(m, tx, ty, [(42.3, 4.45), (43.1, 4.45)], stone, n_t, math.pi / n_t)
    # Four black-and-gold clock dials on the octagonal stage (z = 38.2 m)
    if lod < 2:
        for dx, dy, axis in ((0, -3.85, 1), (0, 3.85, 1), (-3.85, 0, 0), (3.85, 0, 0)):
            r = 1.18
            if axis == 0:
                cyl_x(m, tx + dx, ty + dy, 38.2, r + 0.14, 0.12, gold, 16)
                cyl_x(m, tx + dx, ty + dy, 38.2, r, 0.16, dark, 16)
                m.beam((tx + dx + (0.10 if dx > 0 else -0.10), ty + dy, 38.2),
                       (tx + dx + (0.10 if dx > 0 else -0.10), ty + dy, 38.2 + r * 1.7),
                       0.06, gold, sides=4)
                m.beam((tx + dx + (0.10 if dx > 0 else -0.10), ty + dy, 38.2),
                       (tx + dx + (0.10 if dx > 0 else -0.10), ty + dy + r * 1.2, 38.2 - r * 0.3),
                       0.05, gold, sides=4)
            else:
                cyl_y(m, tx + dx, ty + dy, 38.2, r + 0.14, 0.12, gold, 16)
                cyl_y(m, tx + dx, ty + dy, 38.2, r, 0.16, dark, 16)
                m.beam((tx + dx, ty + dy + (0.10 if dy > 0 else -0.10), 38.2),
                       (tx + dx, ty + dy + (0.10 if dy > 0 else -0.10), 38.2 + r * 1.7),
                       0.06, gold, sides=4)
                m.beam((tx + dx, ty + dy + (0.10 if dy > 0 else -0.10), 38.2),
                       (tx + dx + r * 1.2, ty + dy + (0.10 if dy > 0 else -0.10), 38.2 - r * 0.3),
                       0.05, gold, sides=4)
    # Open Renaissance balustrade gallery around the octagon (42.3..43.6 m)
    if lod < 2:
        for i in range(16):
            a = math.tau * i / 16
            bx = tx + 4.55 * math.cos(a)
            by = ty + 4.55 * math.sin(a)
            section(m, bx, by, [(42.9, 0.18), (43.36, 0.14)], stone, (6, 5, 4)[lod])
        section(m, tx, ty, [(43.30, 4.72), (43.52, 4.72)], stone, n_t, math.pi / n_t)

    # Iconic multi-tier patinated green-copper Baroque/Renaissance helmet (43.0..66.0 m)
    section(m, tx, ty, [
        (43.0, 4.25), (44.6, 4.35), (46.8, 3.60), (49.0, 2.15), (50.2, 2.35),
    ], copper, n_t, math.pi / n_t)
    # 2. Open colonnaded octagonal lantern (50.2..55.4 m)
    section(m, tx, ty, [(50.2, 1.85), (55.2, 1.80)], dark, n_t, math.pi / n_t)
    if lod < 2:
        for i in range(8):
            ang = i * math.tau / 8.0 + math.pi / 8
            m.beam((tx + math.cos(ang) * 2.15, ty + math.sin(ang) * 2.15, 50.2),
                   (tx + math.cos(ang) * 2.15, ty + math.sin(ang) * 2.15, 55.3),
                   0.30, stone, sides=4)
    # 3. Upper onion cupola + slender needle spire (55.2..64.0 m)
    profile = [
        (55.2, 2.45), (56.6, 2.55), (58.4, 1.85), (59.8, 0.90),
        (61.0, 0.95), (64.0, 0.16),
    ]
    section(m, tx, ty, profile, copper, n_t, math.pi / n_t)
    if lod < 2:
        # ribbed verdigris-copper helmet
        for i in range(8):
            a = math.tau * i / 8 + math.pi / 8
            for (z0, r0), (z1, r1) in zip(profile, profile[1:]):
                m.beam((tx + r0 * math.cos(a), ty + r0 * math.sin(a), z0),
                       (tx + r1 * math.cos(a), ty + r1 * math.sin(a), z1),
                       0.075, copper, sides=4)
    # Gilded orb & finial spire to exactly 66.0 m
    m.beam((tx, ty, 63.8), (tx, ty, 66.0), 0.14, gold, sides=4, end_width=0.04)
    section(m, tx, ty, [(64.3, 0.36), (64.7, 0.52), (65.1, 0.36)], gold, 8, math.pi / 8)


if __name__ == "__main__":
    export("wroclaw-town-hall", SIZE, build)
