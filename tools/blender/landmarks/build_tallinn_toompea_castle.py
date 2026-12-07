"""Toompea Castle with Tall Hermann tower — Tallinn, Estonia (spec 0010 R20a, baltics-1944).

Medieval Livonian Order hillfort on the limestone escarpment of Toompea Hill,
combined with the 1767–1773 pink-plastered Baroque Governor's Palace on the
eastern Lossi plats front and the 1920–1922 Expressionist Riigikogu (Estonian
Parliament) wings in the inner convent courtyard.

Towers:
- Tall Hermann (Pikk Hermann, SW corner): 45.6 m cylindrical limestone tower
  reaching ~95 m MSL, crowned by its projecting corbelled machicolation arcade
  and flat viewing parapet.
- Landskrone (NE corner): 28 m round limestone tower with flat crenellated top.
- Pilsticker (NW corner): slender corbelled cylindrical watchtower (~32 m above
  the western cliff foot).

Mid-1944 state: standing intact (the 9 March 1944 Soviet air raid heavily
damaged lower-town districts and St Nicholas Church, while Toompea Castle and
its three medieval towers survived standing). Plain architectural exterior only:
no flags, banners, or occupation insignia on Tall Hermann or the Baroque facade.

OSM anchor: relation/3502552 (Toompea loss, historic=castle) in the pinned
Estonia extract (estonia-261204.osm.pbf); area 10,384.3 m2, oriented envelope
144.049 x 87.278 m, long-edge bearing 329.0669 deg (+X NNW, +Y WSW cliff edge,
-Y ENE Lossi plats).

Height source: europe-30m-tiles-1944 (tile 52,8; sampled by GeodeticTerrain
inset in --globe mode). Terrain drops 22.7 m from east (51.83 m MSL at Lossi
plats) to west (29.12 m MSL below the escarpment). Placed with
ground_fit = "max_skirt" (grade Z=0 at 51.83 m MSL) and -24 m limestone cliff
footings + terraced courtyard decks.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (144.049, 87.278)
BASE = -24.0   # Deep limestone cliff footings below the 29.1 m MSL Toompark slope

# Simplified outer perimeter of relation/3502552 in model-local metres
# (+X = NNW, -X = SSE, +Y = WSW cliff, -Y = ENE Lossi plats).
OUTER_RING = [
    (-31.49, -40.48), (-65.17, -40.66), (-66.37, -31.76), (-65.73, -25.73),
    (-67.13, +11.80), (-68.14, +21.62), (-67.65, +28.75), (-72.03, +33.64),
    (-71.42, +36.83), (-68.84, +39.21), (-64.02, +39.06), (-43.75, +40.94),
    (-37.75, +41.05), (-37.58, +37.62), (-16.16, +38.96), (-16.20, +40.48),
    (-7.21, +41.47), (-0.79, +41.35), (+20.87, +37.09), (+22.19, +43.64),
    (+29.40, +42.16), (+28.16, +34.54), (+39.80, +30.88), (+49.71, +27.27),
    (+55.40, +25.08), (+71.08, +18.20), (+72.02, +16.03), (+71.27, +13.78),
    (+70.36, +13.11), (+66.61, -17.47), (+64.95, -33.60), (+68.53, -37.52),
    (+68.14, -40.71), (+63.80, -43.64), (+59.91, -42.15), (+58.43, -39.03),
    (+31.75, -39.41), (+19.23, -40.20), (-15.60, -40.40), (-15.64, -43.41),
    (-31.42, -43.64),
]

# Western medieval escarpment curtain segments (x0, y0, x1, y1, wall_top_z)
WEST_WALL_SEGS = [
    (-62.5, +37.5, -43.7, +39.8, 12.2),
    (-43.7, +39.8, -37.6, +39.8, 12.2),
    (-37.6, +38.2, -16.2, +39.3, 12.6),
    (-16.2, +39.8, -7.2, +40.6, 13.4),
    (-7.2, +40.6, -0.8, +40.5, 14.2),
    (-0.8, +40.5, +21.0, +36.4, 15.2),
    (+21.0, +36.4, +28.2, +34.0, 15.6),
    (+28.2, +34.0, +39.8, +30.2, 15.8),
    (+39.8, +30.2, +55.2, +24.3, 15.2),
    (+55.2, +24.3, +69.5, +17.5, 14.8),
]


def make_materials():
    return {
        # Weathered Estonian Ordovician limestone (warm ochre-buff calibrated in linear RGB for noon sun)
        "limestone": material("ToompeaLimestone", (0.24, 0.205, 0.155), 0.94),
        "limestone_dark": material("ToompeaLimestoneDark", (0.145, 0.125, 0.095), 0.96),
        "limestone_trim": material("ToompeaLimestoneTrim", (0.295, 0.255, 0.195), 0.91),
        # Baroque Governor's Palace (muted dusty terracotta-rose plaster, calibrated in linear RGB)
        "baroque_pink": material("ToompeaBaroquePlaster", (0.31, 0.125, 0.095), 0.90),
        "baroque_trim": material("ToompeaBaroqueTrim", (0.40, 0.37, 0.315), 0.88),
        # South courtyard wing (warm muted ochre-cream plaster)
        "ochre_wing": material("ToompeaOchreWing", (0.36, 0.27, 0.14), 0.90),
        # 1922 Expressionist Riigikogu inner wing (cool blue-grey plaster)
        "riigikogu": material("ToompeaRiigikoguGrey", (0.16, 0.17, 0.185), 0.91),
        # Steep Estonian red clay-tile roofs (deep terracotta linear RGB)
        "tile": material("ToompeaClayTile", (0.23, 0.050, 0.020), 0.84),
        "slate": material("ToompeaDarkRoof", (0.085, 0.090, 0.098), 0.85),
        # Courtyard cobbled/gravel terrace
        "yard": material("ToompeaCourtyard", (0.14, 0.135, 0.115), 0.96),
        # Window recesses
        "dark": material("ToompeaWindow", (0.035, 0.038, 0.045), 0.80),
        "chimney": material("ToompeaChimney", (0.38, 0.36, 0.32), 0.91),
    }


def add_wall_segment(m, x0, y0, x1, y1, z0, z1, thick, mat, *, cap_mat=None, crenels=False, lod=0):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.1:
        return
    ux, uy = dx / L, dy / L
    # Outward normal (for CW/CCW we offset symmetrically by thick/2)
    nx, ny = -uy * (thick / 2.0), ux * (thick / 2.0)
    lo = [(x0 - nx, y0 - ny, z0), (x1 - nx, y1 - ny, z0),
          (x1 + nx, y1 + ny, z0), (x0 + nx, y0 + ny, z0)]
    hi = [(x0 - nx, y0 - ny, z1), (x1 - nx, y1 - ny, z1),
          (x1 + nx, y1 + ny, z1), (x0 + nx, y0 + ny, z1)]
    m.prism(lo, hi, mat)
    if cap_mat is not None:
        m.prism(hi, [(p[0], p[1], z1 + 0.35) for p in hi], cap_mat)
    if crenels and lod < 2:
        pitch = 3.6 if lod == 0 else 6.0
        n_c = max(1, int(L / pitch))
        for k in range(n_c):
            t0 = (k + 0.18) / n_c
            t1 = (k + 0.72) / n_c
            ax, ay = x0 + dx * t0, y0 + dy * t0
            bx, by = x0 + dx * t1, y0 + dy * t1
            # Outer half of wall thickness carries merlon
            m_lo = [(ax + nx * 0.2, ay + ny * 0.2, z1),
                    (bx + nx * 0.2, by + ny * 0.2, z1),
                    (bx + nx, by + ny, z1),
                    (ax + nx, ay + ny, z1)]
            m_hi = [(p[0], p[1], z1 + 1.15) for p in m_lo]
            m.prism(m_lo, m_hi, mat)


def add_pitched_wing(m, cx, cy, z0, z_eave, z_ridge, length_x, width_y,
                     wall_mat, roof_mat, trim_mat, *, axis="x", hip_inset=4.5,
                     angle_deg=0.0):
    """Build a wing block with cornice and hipped/gabled pitched roof."""
    ca = math.cos(math.radians(angle_deg))
    sa = math.sin(math.radians(angle_deg))

    def rot(lx, ly, z):
        return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, z)

    hx, hy = length_x / 2.0, width_y / 2.0
    lo = [rot(-hx, -hy, z0), rot(hx, -hy, z0), rot(hx, hy, z0), rot(-hx, hy, z0)]
    hi = [rot(-hx, -hy, z_eave), rot(hx, -hy, z_eave), rot(hx, hy, z_eave), rot(-hx, hy, z_eave)]
    m.prism(lo, hi, wall_mat)

    # Cornice band
    ehx, ehy = hx + 0.35, hy + 0.35
    c_lo = [rot(-ehx, -ehy, z_eave - 0.3), rot(ehx, -ehy, z_eave - 0.3),
            rot(ehx, ehy, z_eave - 0.3), rot(-ehx, ehy, z_eave - 0.3)]
    c_hi = [rot(-ehx, -ehy, z_eave + 0.25), rot(ehx, -ehy, z_eave + 0.25),
            rot(ehx, ehy, z_eave + 0.25), rot(-ehx, ehy, z_eave + 0.25)]
    m.prism(c_lo, c_hi, trim_mat)

    # Hipped roof
    if axis == "x":
        rx = max(0.3, hx - hip_inset)
        ry = 0.22
    else:
        rx = 0.22
        ry = max(0.3, hy - hip_inset)
    r_lo = [rot(-ehx - 0.15, -ehy - 0.15, z_eave + 0.2),
            rot(ehx + 0.15, -ehy - 0.15, z_eave + 0.2),
            rot(ehx + 0.15, ehy + 0.15, z_eave + 0.2),
            rot(-ehx - 0.15, ehy + 0.15, z_eave + 0.2)]
    r_hi = [rot(-rx, -ry, z_ridge), rot(rx, -ry, z_ridge),
            rot(rx, ry, z_ridge), rot(-rx, ry, z_ridge)]
    m.prism(r_lo, r_hi, roof_mat)


def add_cylinder_smooth(m, cx, cy, levels, mat, sides):
    verts = []
    for zz, rr in levels:
        for i in range(sides):
            a = math.tau * i / sides
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = [tuple(reversed(range(sides)))]
    for k in range(len(levels) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j,
                          (k + 1) * sides + j, (k + 1) * sides + i))
    top_s = (len(levels) - 1) * sides
    faces.append(tuple(range(top_s, top_s + sides)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)


def add_tall_hermann(m, mats, lod):
    """Pikk Hermann (Tall Hermann) at SW corner (-66.50, +34.17), apex 43.5 m above grade (~95 m MSL)."""
    cx, cy = -66.50, +34.17
    r = 5.42
    segs = (28, 18, 10)[lod]
    lim = mats["limestone"]
    lim_d = mats["limestone_dark"]
    trim = mats["limestone_trim"]
    dark = mats["dark"]

    # Battered limestone base plinth dropping to cliff foot (-24..+3.5 m)
    add_cylinder_smooth(m, cx, cy, [
        (BASE, r + 1.05), (-6.0, r + 0.65), (0.5, r + 0.25), (3.5, r),
    ], lim_d, segs)

    # Tall cylindrical medieval limestone shaft (3.5 .. 38.6 m)
    add_cylinder_smooth(m, cx, cy, [
        (3.5, r), (20.0, r - 0.12), (38.6, r - 0.25),
    ], lim, segs)

    # Iconic corbelled machicolation arcade collar (38.6 .. 40.9 m)
    add_cylinder_smooth(m, cx, cy, [
        (38.6, r - 0.25), (39.5, r + 0.18), (40.7, r + 0.50),
        (43.2, r + 0.50), (43.6, r + 0.60),
    ], trim, segs)

    # Recessed viewing platform top (flat, plain — no flag!)
    section(m, cx, cy, [(42.6, r - 0.35), (42.8, r - 0.35)], lim_d, segs)

    # Machicolation corbel brackets & dark shadow arches around the collar
    if lod < 2:
        n_arch = 24 if lod == 0 else 12
        for k in range(n_arch):
            a = math.tau * k / n_arch
            ca, sa = math.cos(a), math.sin(a)
            # Projecting limestone corbel
            px, py = cx + (r + 0.22) * ca, cy + (r + 0.22) * sa
            m.beam((px, py, 38.2), (cx + (r + 0.48) * ca, cy + (r + 0.48) * sa, 40.5),
                   0.42 if lod == 0 else 0.58, trim, depth=0.45, sides=4)
            # Dark shadow recess between corbels
            if lod == 0:
                a2 = a + math.pi / n_arch
                ca2, sa2 = math.cos(a2), math.sin(a2)
                rx, ry = cx + (r + 0.10) * ca2, cy + (r + 0.10) * sa2
                m.beam((rx, ry, 39.2), (rx, ry, 40.4), 0.55, dark, depth=0.25, sides=4)
        # Small embrasures on upper parapet and narrow vertical slit windows on shaft
        for k in range(8):
            a = math.tau * k / 8
            ca, sa = math.cos(a), math.sin(a)
            ex, ey = cx + (r + 0.52) * ca, cy + (r + 0.52) * sa
            m.beam((ex, ey, 41.8), (ex, ey, 42.65), 0.60, dark, depth=0.20, sides=4)
        for z_slit, ang_deg in [(12.0, 145), (20.0, 110), (28.0, 160), (34.5, 130),
                                (16.0, 220), (26.0, 250), (35.0, 210)]:
            a = math.radians(ang_deg)
            sx, sy = cx + (r - 0.05) * math.cos(a), cy + (r - 0.05) * math.sin(a)
            m.beam((sx, sy, z_slit), (sx, sy, z_slit + 1.55), 0.52, dark, depth=0.25, sides=4)


def add_landskrone(m, mats, lod):
    """Landskrone tower at NE corner (+63.51, -38.52), height 28 m from 49.1 m ground."""
    cx, cy = +63.51, -38.52
    r = 5.05
    segs = (24, 14, 8)[lod]
    lim = mats["limestone"]
    lim_d = mats["limestone_dark"]
    trim = mats["limestone_trim"]
    dark = mats["dark"]

    add_cylinder_smooth(m, cx, cy, [
        (-8.0, r + 0.35), (0.0, r + 0.15), (24.5, r - 0.10), (25.5, r + 0.05),
    ], lim, segs)
    # Recessed flat roof cap
    section(m, cx, cy, [(24.6, r - 0.55), (24.8, r - 0.55)], lim_d, segs)
    # Six wide stepped crenellations around the crown (matches June 2010 photo!)
    n_mer = 6 if lod < 2 else 0
    for k in range(n_mer):
        a0 = math.tau * k / n_mer
        for s in (-0.18, 0.0, 0.18):
            a = a0 + s
            px, py = cx + (r - 0.25) * math.cos(a), cy + (r - 0.25) * math.sin(a)
            m.beam((px, py, 25.3), (px, py, 26.8), 1.45, trim, depth=0.75, sides=4)
    if lod < 2:
        for z_s, deg in [(9.0, -45), (15.0, 20), (19.0, -90), (21.5, 45)]:
            a = math.radians(deg)
            sx, sy = cx + r * math.cos(a), cy + r * math.sin(a)
            m.beam((sx, sy, z_s), (sx, sy, z_s + 1.4), 0.50, dark, depth=0.22, sides=4)


def add_pilsticker(m, mats, lod):
    """Pilsticker slender NW corner bartizan tower (+69.09, +15.77)."""
    cx, cy = +69.09, +15.77
    r = 2.90
    segs = (20, 12, 8)[lod]
    lim = mats["limestone"]
    lim_d = mats["limestone_dark"]
    trim = mats["limestone_trim"]
    dark = mats["dark"]

    # Lower cliff buttress shaft (-24..+12 m) -> corbel flare -> watchtower drum (+12..+26.5 m)
    add_cylinder_smooth(m, cx, cy, [
        (BASE, r + 0.35), (10.5, r - 0.25), (12.0, r + 0.25),
        (24.5, r + 0.15), (25.2, r + 0.42), (26.5, r + 0.42),
    ], lim, segs)
    section(m, cx, cy, [(25.6, r - 0.2), (25.8, r - 0.2)], lim_d, segs)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            px, py = cx + (r + 0.25) * math.cos(a), cy + (r + 0.25) * math.sin(a)
            m.beam((px, py, 26.5), (px, py, 27.3), 0.95, trim, depth=0.55, sides=4)
        for z_s, deg in [(16.0, 70), (21.0, 110), (19.0, 30)]:
            a = math.radians(deg)
            sx, sy = cx + (r + 0.18) * math.cos(a), cy + (r + 0.18) * math.sin(a)
            m.beam((sx, sy, z_s), (sx, sy, z_s + 1.2), 0.42, dark, depth=0.20, sides=4)


def build(m, lod):
    mats = make_materials()
    lim = mats["limestone"]
    lim_d = mats["limestone_dark"]
    lim_t = mats["limestone_trim"]
    pink = mats["baroque_pink"]
    b_trim = mats["baroque_trim"]
    ochre = mats["ochre_wing"]
    riig = mats["riigikogu"]
    tile = mats["tile"]
    slate = mats["slate"]
    yard = mats["yard"]
    dark = mats["dark"]
    chim = mats["chimney"]

    # --- 1. Terraced Castle Courtyard Base & Escarpment Retaining Skirt ---
    # Exact OSM outer perimeter extruded from BASE (-24 m) to courtyard grade (-0.25 m)
    # Orient CCW so outward normals face away from the castle (prevents backface culling).
    area2 = sum(OUTER_RING[i][0] * OUTER_RING[(i + 1) % len(OUTER_RING)][1]
                - OUTER_RING[(i + 1) % len(OUTER_RING)][0] * OUTER_RING[i][1]
                for i in range(len(OUTER_RING)))
    ring_ccw = OUTER_RING if area2 > 0 else list(reversed(OUTER_RING))
    n_out = len(ring_ccw)
    bot_v = [(x, y, BASE) for x, y in ring_ccw]
    top_v = [(x, y, -0.25) for x, y in ring_ccw]
    skirt_faces = [(i, (i + 1) % n_out, n_out + (i + 1) % n_out, n_out + i) for i in range(n_out)]
    m.add([*bot_v, *top_v], skirt_faces, lim_d)

    # Terraced courtyard paving slabs (level at z = -0.20 m inside the castle bounds)
    m.block(-28.5, +6.0, -2.5, 44.0, 64.0, 2.35, yard)
    m.block(+30.0, -5.0, -2.5, 58.0, 44.0, 2.35, yard)
    # Lower cliff terrace retaining bench along the west cliff face (visible in Jan 2010 photo)
    for x0, y0, x1, y1, _ in WEST_WALL_SEGS:
        add_wall_segment(m, x0, y0 + 2.0, x1, y1 + 2.0, BASE, -4.5, 3.2, lim_d, cap_mat=lim_t)

    # --- 2. East Baroque Governor's Palace (Lossi plats front, 1767-1773) ---
    # Main east Baroque range: x = -65.5 .. +23.5, y = -40.5 .. -25.2
    add_pitched_wing(m, -21.0, -32.85, -4.0, 13.8, 19.8, 89.0, 15.3,
                     pink, tile, b_trim, axis="x", hip_inset=5.5)
    # Projecting central Baroque risalit (x = -31.5 .. -15.6, y = -43.5 .. -39.5)
    m.block(-23.55, -41.6, -4.0, 15.9, 3.8, 18.2, pink)
    m.block(-23.55, -41.7, 13.7, 16.4, 4.1, 0.7, b_trim)
    # Central Baroque triangular/scroll pediment gable facing Lossi plats (-Y)
    m.block(-23.55, -43.0, 14.4, 13.2, 1.4, 3.6, pink, top=(3.2, 1.2))
    m.block(-23.55, -43.1, 14.3, 13.8, 1.6, 0.45, b_trim)
    # White Baroque pilasters and 3-storey window rhythm on east facade (y = -40.5 / -43.5)
    if lod < 2:
        step = 3.8 if lod == 0 else 7.6
        x_cur = -62.0
        while x_cur <= +21.0:
            y_f = -43.62 if -31.0 <= x_cur <= -16.0 else -40.58
            for z_w, h_w in [(1.6, 2.3), (5.5, 2.6), (9.8, 2.5)]:
                m.block(x_cur, y_f, z_w, 1.35, 0.22, h_w, dark)
                if lod == 0:
                    m.block(x_cur, y_f - 0.05, z_w + h_w + 0.1, 1.65, 0.25, 0.22, b_trim)
            if lod == 0 and (-31.0 <= x_cur <= -16.0 or int(round(x_cur)) % 8 == 0):
                m.block(x_cur + 1.9, y_f - 0.04, 0.2, 0.42, 0.24, 13.4, b_trim)
            x_cur += step
        # Courtyard-side windows on Baroque palace (y = -25.1)
        for i in range(18 if lod == 0 else 9):
            xw = -58.0 + i * (76.0 / (18 if lod == 0 else 9))
            for z_w in (2.0, 6.0, 10.0):
                m.block(xw, -25.1, z_w, 1.3, 0.22, 2.3, dark)
        # Central carriage archway under risalit
        m.block(-23.55, -43.65, -0.2, 3.8, 0.35, 4.4, dark)

    # North-east extension along east front connecting Baroque palace to Landskrone
    add_pitched_wing(m, +41.0, -32.2, -6.0, 12.6, 17.6, 36.0, 14.5,
                     lim, tile, lim_t, axis="x", hip_inset=4.0)
    if lod < 2:
        for xw in (+26.5, +31.5, +36.5, +41.5, +46.5, +51.5, +55.5):
            for z_w in (2.2, 6.2, 9.8):
                m.block(xw, -39.52, z_w, 1.35, 0.22, 2.1, dark)
                m.block(xw, -24.88, z_w, 1.35, 0.22, 2.1, dark)

    # --- 3. South Ochre Courtyard Wing (connecting Baroque palace to Tall Hermann) ---
    # x = -66.2 .. -49.3, y = -25.5 .. +34.5
    add_pitched_wing(m, -57.75, +4.5, -10.0, 12.8, 17.5, 16.9, 60.0,
                     ochre, slate, b_trim, axis="y", hip_inset=4.2)
    if lod < 2:
        # Courtyard-facing rows of windows (+X face at x = -49.25)
        n_sw = 12 if lod == 0 else 6
        for i in range(n_sw):
            yw = -21.0 + i * (50.0 / n_sw)
            for z_w in (1.8, 5.6, 9.4):
                m.block(-49.22, yw, z_w, 0.22, 1.35, 2.2, dark)
                m.block(-66.28, yw, z_w, 0.22, 1.35, 2.2, dark)

    # --- 4. 1922 Expressionist Riigikogu (Parliament) Wings around Inner Courtyard ---
    # Central transverse Riigikogu wing (x = -8.1 .. +6.0, y = -25.5 .. +36.5)
    add_pitched_wing(m, -1.05, +5.5, -8.0, 13.8, 21.0, 14.1, 62.0,
                     riig, tile, lim_t, axis="y", hip_inset=5.0)
    # West Riigikogu / Convent wing behind the western medieval wall
    # (x = +6.0 .. +55.5, y = +12.0 .. +26.5)
    add_pitched_wing(m, +30.75, +19.25, -14.0, 13.8, 20.6, 49.5, 14.5,
                     riig, tile, lim_t, axis="x", hip_inset=5.0)
    # Inner narrow dividing range between courtyards 0 and 1
    add_pitched_wing(m, +14.0, +29.0, -14.0, 13.2, 18.8, 24.0, 11.0,
                     riig, tile, lim_t, axis="x", hip_inset=3.5)

    # Distinctive Expressionist eyebrow/arched roof dormers & white chimneys on Riigikogu
    if lod < 2:
        for yw in (-18.0, -10.0, -2.0, +6.0, +14.0, +22.0):
            # Dormers on south courtyard side (-X slope of transverse wing)
            m.block(-6.2, yw, 14.5, 2.6, 3.0, 2.3, riig, top=(1.6, 2.0))
            m.block(-7.55, yw, 15.0, 0.22, 1.8, 1.3, dark)
            # Windows on courtyard facades
            for z_w in (2.2, 6.5, 10.5):
                m.block(-8.15, yw, z_w, 0.22, 1.8, 2.4, dark)
                m.block(+6.05, yw, z_w, 0.22, 1.8, 2.4, dark)
        for xw in (+14.0, +23.0, +32.0, +41.0, +49.0):
            m.block(xw, +13.6, 14.5, 3.0, 2.6, 2.3, riig, top=(2.0, 1.6))
            m.block(xw, +12.25, 15.0, 1.8, 0.22, 1.3, dark)
            for z_w in (2.2, 6.5, 10.5):
                m.block(xw, +11.95, z_w, 1.8, 0.22, 2.4, dark)

    # --- 5. North Medieval Convent Wall & Wing (between Landskrone and Pilsticker) ---
    # Runs along x = +55.5 .. +67.5, y = -34.0 .. +15.0 (slightly angled per OSM)
    add_pitched_wing(m, +61.5, -9.5, -18.0, 14.4, 20.4, 12.2, 48.0,
                     lim, tile, lim_t, axis="y", hip_inset=4.0, angle_deg=-5.0)
    if lod < 2:
        for yw in (-26.0, -18.0, -10.0, -2.0, +6.0):
            for z_w in (3.0, 7.5, 11.2):
                m.block(+67.6, yw, z_w, 0.25, 1.3, 1.9, dark)
                m.block(+55.3, yw, z_w, 0.25, 1.4, 2.1, dark)

    # --- 6. Tall Western Medieval Limestone Curtain Wall & Cliff Bastion Block ---
    for idx, (x0, y0, x1, y1, z_top) in enumerate(WEST_WALL_SEGS):
        add_wall_segment(m, x0, y0, x1, y1, BASE, z_top, 3.4, lim,
                         cap_mat=lim_t, crenels=(idx < 8), lod=lod)

    # Projecting medieval stone block mid-west wall (x = +20.9..+29.4, y = +34.5..+43.6)
    # Prominent in Jan 2010 photo with hipped roof and triple upper windows
    add_pitched_wing(m, +25.0, +38.5, BASE, 10.8, 14.5, 8.2, 9.6,
                     lim_d, tile, lim_t, axis="x", hip_inset=2.2, angle_deg=-13.0)
    if lod < 2:
        for dx in (-2.0, 0.0, +2.0):
            m.block(+25.0 + dx, +43.35, 8.2, 1.0, 0.25, 1.5, dark)
        # Tall Gothic pointed window on west curtain wall right south of the block
        m.block(+11.0, +39.0, 5.0, 2.2, 0.45, 5.2, lim_t)
        m.block(+11.0, +39.15, 5.3, 1.5, 0.35, 4.5, dark)
        for xw, yw in [(-52.0, +39.4), (-28.0, +38.8), (-10.0, +40.7), (+36.0, +31.8), (+48.0, +27.3)]:
            m.block(xw, yw + 1.5, 5.5, 1.2, 0.45, 2.0, dark)
            m.block(xw, yw + 1.5, 9.2, 1.2, 0.45, 1.8, dark)

    # Tall white stucco chimneys (distinctive in the June 2010 aerial photo!)
    if lod < 2:
        for cx_c, cy_c, z_c in [
            (-52.0, -33.0, 18.0), (-34.0, -33.0, 18.5), (-8.0, -33.0, 18.5), (+14.0, -33.0, 18.0),
            (-57.5, -6.0, 16.5), (-57.5, +16.0, 16.5),
            (-1.0, -10.0, 19.5), (-1.0, +18.0, 19.5),
            (+22.0, +19.0, 19.2), (+44.0, +19.0, 19.2),
            (+61.5, -20.0, 19.0), (+61.5, +2.0, 19.0),
        ]:
            m.block(cx_c, cy_c, z_c, 1.5, 2.4, 3.6, chim)
            m.block(cx_c, cy_c, z_c + 3.6, 1.75, 2.65, 0.35, lim_d)

    # --- 7. The Three Medieval Corner Towers ---
    add_tall_hermann(m, mats, lod)
    add_landskrone(m, mats, lod)
    add_pilsticker(m, mats, lod)


if __name__ == "__main__":
    export("tallinn-toompea-castle", SIZE, build)
