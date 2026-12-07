"""Reichstagsgebaeude (Reichstag Building), Berlin (spec 0010 R09, germany-north-1944).

Paul Wallot, 1884-1894 (Neo-Renaissance Silesian sandstone, 137 x 97 m main
footprint, four ~45 m corner towers, and central rectangular-plan iron-and-glass
cupola originally ~74.7 m to the lantern finial).

Mid-1944 state: disused and damaged since the 27 February 1933 fire that burnt
out the plenary chamber and stripped the glazing from Wallot's central dome. By
summer 1944 the dome stood as an exposed dark wrought-iron ribbed skeleton with
open lantern frame over the blackened hall, many windows were bricked up or
darkened for air-raid/fortress conversion, and Wallot's four original corner
towers still stood at full height (before the April-May 1945 artillery assault
and post-war demolition of the dome in 1954). Plain architectural exterior only
— no flags, banners, inscriptions, or regime decorations.

OSM anchor: relation/2201742 in the pinned Berlin extract (berlin-261201.osm.pbf),
12,579.1 m2 footprint, oriented envelope 139.430 x 105.712 m with long edge
bearing 347.2080 deg (+X NNW along the long front, +Y WSW out the monumental
West portico toward Platz der Republik, -Y ENE out the East portico).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H0 = 40.07 m MSL,
local urban DSM span 11.46 m). Deep -12.0 m stone footings with no flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, pediment, section

SIZE = (139.430, 105.712)
BASE = -12.0


def make_materials():
    return {
        "stone": material("ReichstagSandstone", (0.46, 0.43, 0.37), 0.88),
        "stone_dark": material("ReichstagWeathered", (0.37, 0.34, 0.29), 0.90),
        "trim": material("ReichstagTrim", (0.52, 0.48, 0.41), 0.86),
        "plinth": material("ReichstagPlinth", (0.28, 0.27, 0.24), 0.94),
        "roof": material("SlateRoof", (0.20, 0.21, 0.23), 0.78),
        "copper": material("PatinaCopper", (0.20, 0.30, 0.25), 0.62, metallic=0.25),
        "iron": material("BurntDomeIron", (0.14, 0.13, 0.12), 0.52, metallic=0.65),
        "soot": material("FireScorchedHall", (0.11, 0.10, 0.10), 0.95),
        "brick_infill": material("WartimeBrickInfill", (0.40, 0.34, 0.28), 0.92),
        "dark": material("WindowVoid", (0.09, 0.09, 0.10), 0.80),
        "bronze": material("StatuaryBronze", (0.18, 0.22, 0.19), 0.50, metallic=0.45),
    }


def add_pitched_wing_roof(m, x0, x1, y0, y1, z0, peak, mat, *, along_x=True, hip=3.0):
    """Pitched hipped roof over a wing rectangle [x0,x1] x [y0,y1]."""
    xm, ym = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    base = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    if along_x:
        ra = (x0 + hip, ym, peak)
        rb = (x1 - hip, ym, peak)
        m.add([*base, ra, rb], [
            (0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4),
        ], mat)
    else:
        ra = (xm, y0 + hip, peak)
        rb = (xm, y1 - hip, peak)
        m.add([*base, ra, rb], [
            (0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5),
        ], mat)


def add_corner_tower(m, sx, sy, mats, lod):
    """Wallot's 1894 monumental corner tower (full pre-1945 height ~44.5 m)."""
    cx = sx * 57.6
    cy = sy * 36.8
    w = 18.8  # along x: 48.2 .. 67.0
    d = 18.6  # along y: 27.5 .. 46.1

    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    dark = mats["dark"]
    infill = mats["brick_infill"]

    # Deep rusticated plinth footing
    m.block(cx, cy, BASE, w + 0.8, d + 0.8, -BASE + 4.8, plinth)
    # Main tower shaft matching facade cornice (z = 4.8 .. 24.5)
    m.block(cx, cy, 4.8, w, d, 19.7, stone)
    # Heavy projecting entablature cornice at z = 24.5 .. 26.2
    m.block(cx, cy, 24.5, w + 1.5, d + 1.5, 1.7, trim)

    # Upper Renaissance tower pavilion (z = 26.2 .. 36.8)
    m.block(cx, cy, 26.2, w - 1.8, d - 1.8, 10.6, stone)
    # Recessed twin arched loggia openings on all 4 faces of upper tower stage
    if lod < 2:
        for side_y in (-1, 1):
            fy = cy + side_y * ((d - 1.8) / 2.0 + 0.08)
            for dx in (-3.6, 0.0, 3.6):
                m.block(cx + dx, fy, 28.0, 2.2, 0.24, 6.2, dark)
        for side_x in (-1, 1):
            fx = cx + side_x * ((w - 1.8) / 2.0 + 0.08)
            for dy in (-3.6, 0.0, 3.6):
                m.block(fx, cy + dy, 28.0, 0.24, 2.2, 6.2, dark)
        # Paired engaged pilasters framing the outer tower corners
        for px in (-1, 1):
            for py in (-1, 1):
                m.block(cx + px * (w / 2.0 - 1.1), cy + py * (d / 2.0 - 1.1),
                        26.2, 1.4, 1.4, 10.6, dark_st)

    # Upper cornice + crowning balustrade (z = 36.8 .. 39.8)
    m.block(cx, cy, 36.8, w - 0.4, d - 0.4, 1.2, trim)
    # Hollow parapet balustrade around the tower deck
    pw, pd = w - 1.2, d - 1.2
    m.block(cx, cy - pd / 2 + 0.4, 38.0, pw, 0.8, 1.7, trim)
    m.block(cx, cy + pd / 2 - 0.4, 38.0, pw, 0.8, 1.7, trim)
    m.block(cx - pw / 2 + 0.4, cy, 38.0, 0.8, pd - 1.6, 1.7, trim)
    m.block(cx + pw / 2 - 0.4, cy, 38.0, 0.8, pd - 1.6, 1.7, trim)
    # Low hipped roof cap inside the balustrade (wartime AA platform deck)
    m.block(cx, cy, 38.0, pw - 1.8, pd - 1.8, 1.6, roof, top=(pw - 6.0, pd - 6.0))

    # Four corner stone obelisk/urn finials (rising to ~44.6 m, signature Wallot profile!)
    for px in (-1, 1):
        for py in (-1, 1):
            fx = cx + px * (pw / 2.0 - 0.5)
            fy = cy + py * (pd / 2.0 - 0.5)
            m.block(fx, fy, 39.6, 1.5, 1.5, 1.8, trim)
            m.block(fx, fy, 41.4, 1.1, 1.1, 3.2, dark_st, top=(0.22, 0.22))

    # Giant arched window on the outer tower face (z = 8 .. 21, wartime bricked-up lower)
    outer_y = cy + sy * (d / 2.0 + 0.08)
    m.block(cx, outer_y, 8.2, 5.2, 0.25, 11.5, dark)
    m.block(cx, outer_y + sy * 0.04, 8.2, 4.4, 0.22, 5.8, infill)
    outer_x = cx + sx * (w / 2.0 + 0.08)
    m.block(outer_x, cy, 8.2, 0.25, 5.2, 11.5, dark)
    m.block(outer_x + sx * 0.04, cy, 8.2, 0.22, 4.4, 5.8, infill)


def add_wallot_burnt_dome(m, mats, lod):
    """Wallot's 1894 square-base four-sided curved iron dome in 1944 burnt-out state.

    Glass burnt out in the Feb 1933 fire: exposed dark wrought-iron curved cloister-
    vault ribs, horizontal purlin rings, open square iron lantern skeleton (apex ~69 m),
    standing on a heavy stone drum/attic with 4 ornate corner stone turrets (~47 m)
    over the darkened burnt-out Plenary Hall.
    """
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    iron = mats["iron"]
    soot = mats["soot"]
    bronze = mats["bronze"]

    # Central masonry dome base / drum over the Plenary Hall (39 x 31 m, z = 24 .. 34.5)
    dx_half, dy_half = 19.2, 15.2
    wall_t = 3.2
    # Hollow perimeter masonry walls of the dome attic (leaves central burnt plenary hall open)
    m.block(0.0, -dy_half + wall_t / 2, 23.5, dx_half * 2, wall_t, 11.0, stone)
    m.block(0.0, +dy_half - wall_t / 2, 23.5, dx_half * 2, wall_t, 11.0, stone)
    m.block(-dx_half + wall_t / 2, 0.0, 23.5, wall_t, (dy_half - wall_t) * 2, 11.0, stone)
    m.block(+dx_half - wall_t / 2, 0.0, 23.5, wall_t, (dy_half - wall_t) * 2, 11.0, stone)
    # Darkened burnt plenary chamber floor visible through the open iron dome skeleton
    m.block(0.0, 0.0, 12.0, (dx_half - wall_t) * 2, (dy_half - wall_t) * 2, 12.0, soot)
    # Moulded cornice around dome drum top (z = 34.5)
    m.block(0.0, -dy_half + wall_t / 2, 34.2, dx_half * 2 + 1.0, wall_t + 0.8, 1.0, trim)
    m.block(0.0, +dy_half - wall_t / 2, 34.2, dx_half * 2 + 1.0, wall_t + 0.8, 1.0, trim)
    m.block(-dx_half + wall_t / 2, 0.0, 34.2, wall_t + 0.8, (dy_half - wall_t) * 2, 1.0, trim)
    m.block(+dx_half - wall_t / 2, 0.0, 34.2, wall_t + 0.8, (dy_half - wall_t) * 2, 1.0, trim)

    # Four ornate stone corner turrets anchoring the dome base (z = 34.5 .. 46.8, visible in BU8573!)
    for sx in (-1, 1):
        for sy in (-1, 1):
            tx = sx * (dx_half - 1.2)
            ty = sy * (dy_half - 1.2)
            m.block(tx, ty, 34.5, 4.4, 4.4, 5.2, stone)
            m.block(tx, ty, 39.7, 4.9, 4.9, 0.7, trim)
            m.block(tx, ty, 40.4, 3.4, 3.4, 2.8, dark_st, top=(1.6, 1.6))
            m.block(tx, ty, 43.2, 1.4, 1.4, 3.4, bronze, top=(0.25, 0.25))

    # --- Open four-sided curved iron-ribbed cloister-vault skeleton (z = 35.0 .. 58.0) ---
    # Rectangular plan tapering along a graceful barrel/cloister curve to lantern base (7.5 x 6.0 m)
    z_base = 35.0
    z_crown = 57.8
    rx0, ry0 = 17.6, 13.8
    rx1, ry1 = 4.6, 3.8

    n_rings = (9, 6, 4)[lod]

    def dome_ring_scale(t):
        # Smooth convex curve: cos(t * pi/2)^0.78 from 1.0 at t=0 to 0.0 at t=1
        c = math.cos(t * math.pi * 0.48)
        s = math.sin(t * math.pi * 0.48)
        rx = rx1 + (rx0 - rx1) * (c ** 0.85)
        ry = ry1 + (ry0 - ry1) * (c ** 0.85)
        z = z_base + (z_crown - z_base) * (s ** 0.92)
        return rx, ry, z

    ring_levels = [dome_ring_scale(k / n_rings) for k in range(n_rings + 1)]

    # 1. Four heavy diagonal corner iron arch girders
    for sx in (-1, 1):
        for sy in (-1, 1):
            pts = [(sx * rx, sy * ry, z) for rx, ry, z in ring_levels]
            for a, b in zip(pts, pts[1:]):
                m.beam(a, b, 0.72, iron, depth=0.72, sides=4)

    # 2. Intermediate curved iron ribs on all four vault faces
    ribs_x = (-0.68, -0.34, 0.0, 0.34, 0.68) if lod < 2 else (-0.5, 0.0, 0.5)
    ribs_y = (-0.60, -0.20, 0.20, 0.60) if lod < 2 else (-0.4, 0.4)
    rib_w = 0.42 if lod == 0 else 0.50
    for fx in ribs_x:
        for sy in (-1, 1):
            pts = [(fx * rx, sy * ry, z) for rx, ry, z in ring_levels]
            for a, b in zip(pts, pts[1:]):
                m.beam(a, b, rib_w, iron, depth=0.45, sides=4)
    for fy in ribs_y:
        for sx in (-1, 1):
            pts = [(sx * rx, fy * ry, z) for rx, ry, z in ring_levels]
            for a, b in zip(pts, pts[1:]):
                m.beam(a, b, rib_w, iron, depth=0.45, sides=4)

    # 3. Horizontal iron purlin rings binding the skeleton (gives iconic lattice look!)
    for idx, (rx, ry, z) in enumerate(ring_levels):
        if lod == 2 and idx % 2 == 1:
            continue
        pw = 0.52 if idx in (0, len(ring_levels) - 1) else 0.32
        corners = [(-rx, -ry, z), (rx, -ry, z), (rx, ry, z), (-rx, ry, z)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            m.beam(a, b, pw, iron, depth=0.36, sides=4)

    # 4. Open rectangular iron lantern skeleton atop the dome (z = 57.8 .. 69.5 m)
    # In 1944 the upper crown/lantern was a burnt skeletal frame (see BU8573)
    lx, ly = rx1 + 0.3, ry1 + 0.3
    z_l1 = 63.8
    z_l2 = 68.8
    # Corner + midpoint vertical iron stanchions
    stanchions = [(-lx, -ly), (lx, -ly), (lx, ly), (-lx, ly)]
    if lod == 0:
        stanchions += [(0.0, -ly), (0.0, ly), (-lx, 0.0), (lx, 0.0)]
    for px, py in stanchions:
        m.beam((px, py, z_crown), (px, py, z_l1), 0.38, iron, sides=4)
    # Lantern upper ring frame
    top_c = [(-lx, -ly, z_l1), (lx, -ly, z_l1), (lx, ly, z_l1), (-lx, ly, z_l1)]
    for a, b in zip(top_c, top_c[1:] + top_c[:1]):
        m.beam(a, b, 0.44, iron, sides=4)
    # Tapered pyramidal iron lantern ribs to broken crown apex (~69.5 m)
    apex_pts = [(-1.3, -1.1, z_l2), (1.3, -1.1, z_l2), (1.3, 1.1, z_l2), (-1.3, 1.1, z_l2)]
    for a, b in zip(top_c, apex_pts):
        m.beam(a, b, 0.36, iron, sides=4)
    for a, b in zip(apex_pts, apex_pts[1:] + apex_pts[:1]):
        m.beam(a, b, 0.34, iron, sides=4)
    # Short vertical iron finial spindle (total apex ~70.5 m)
    m.beam((0.0, 0.0, z_l2 - 0.3), (0.0, 0.0, 70.6), 0.24, iron, sides=6)


def add_facade_bays(m, y_face, normal_y, mats, lod):
    """Engaged Corinthian colonnade and two-tier windows on the West (+Y) or East (-Y) wings."""
    stone = mats["stone"]
    trim = mats["trim"]
    dark = mats["dark"]
    infill = mats["brick_infill"]

    # Five bays on the north wing (x in [21, 47]) and south wing (x in [-47, -21])
    for sgn_x in (-1, 1):
        xs = [sgn_x * (21.5 + i * 5.2) for i in range(6)]
        # Engaged half-columns between the bays (z = 5.0 .. 22.8)
        if lod < 2:
            for cx in xs:
                column(m, cx, y_face + normal_y * 0.45, 5.0, 17.8, 0.72, stone, trim, lod, ornate=False)
        # Window bays between columns (two tiers: arched lower + rectangular upper, partly bricked up)
        for i in range(5):
            bx = (xs[i] + xs[i + 1]) / 2.0
            # Lower grand arched window (bricked up with small wartime slit opening)
            m.block(bx, y_face + normal_y * 0.08, 6.2, 2.8, 0.24, 7.6, dark)
            m.block(bx, y_face + normal_y * 0.12, 6.2, 2.3, 0.22, 5.6, infill)
            # Upper mezzanine window (partly bricked up with twin small slots)
            m.block(bx, y_face + normal_y * 0.08, 15.6, 2.7, 0.24, 5.2, dark)
            if lod == 0 and (i % 2 == 0):
                m.block(bx, y_face + normal_y * 0.12, 15.6, 2.2, 0.20, 4.4, infill)
                m.block(bx - 0.45, y_face + normal_y * 0.16, 16.4, 0.55, 0.16, 1.3, dark)
                m.block(bx + 0.45, y_face + normal_y * 0.16, 16.4, 0.55, 0.16, 1.3, dark)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    dark_st = mats["stone_dark"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    copper = mats["copper"]
    dark = mats["dark"]
    bronze = mats["bronze"]

    # --- 1. Four perimeter wing blocks + central Plenary Hall block (leaving 2 open courtyards!) ---
    # Footprint spans x in [-67.0, +67.0], y in [-44.9, +44.9]
    # Courtyards at x in [18, 47] and [-47, -18], y in [-26, +26]

    # Deep rusticated base plinth under the entire perimeter and central spine
    wings = [
        # (x0, x1, y0, y1, along_x)
        (-66.8, +66.8, +26.2, +44.8, True),   # West wing (+Y)
        (-66.8, +66.8, -44.8, -26.2, True),   # East wing (-Y)
        (+47.5, +66.8, -26.5, +26.5, False),  # North wing (+X)
        (-66.8, -47.5, -26.5, +26.5, False),  # South wing (-X)
        (-20.0, +20.0, -26.5, +26.5, False),  # Central Plenary Hall core
    ]
    for x0, x1, y0, y1, along_x in wings:
        xm, ym = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        w, d = x1 - x0, y1 - y0
        # Buried footing + rusticated ground floor (z = BASE .. 4.8)
        m.block(xm, ym, BASE, w + 0.4, d + 0.4, -BASE + 4.8, plinth)
        # Main Neo-Renaissance facade storey (z = 4.8 .. 24.0)
        m.block(xm, ym, 4.8, w, d, 19.2, stone)
        # Main cornice + parapet (z = 24.0 .. 26.0)
        m.block(xm, ym, 24.0, w + 1.0, d + 1.0, 1.3, trim)
        m.block(xm, ym, 25.3, w + 0.3, d + 0.3, 1.0, dark_st)

    # Separate pitched slate roofs on each outer wing (leaving courtyards and central dome open!)
    add_pitched_wing_roof(m, -48.5, -19.0, +27.0, +44.0, 25.8, 30.8, roof, along_x=True, hip=2.5)
    add_pitched_wing_roof(m, +19.0, +48.5, +27.0, +44.0, 25.8, 30.8, roof, along_x=True, hip=2.5)
    add_pitched_wing_roof(m, -48.5, -19.0, -44.0, -27.0, 25.8, 30.8, roof, along_x=True, hip=2.5)
    add_pitched_wing_roof(m, +19.0, +48.5, -44.0, -27.0, 25.8, 30.8, roof, along_x=True, hip=2.5)
    add_pitched_wing_roof(m, +48.2, +66.0, -27.5, +27.5, 25.8, 31.2, roof, along_x=False, hip=3.0)
    add_pitched_wing_roof(m, -66.0, -48.2, -27.5, +27.5, 25.8, 31.2, roof, along_x=False, hip=3.0)

    # Darkened courtyard floor slabs at z = 0.2 (so open courts look grounded)
    for sx in (-1, 1):
        m.block(sx * 33.8, 0.0, BASE, 28.5, 53.0, -BASE + 0.3, plinth)

    # --- 2. Monumental West Portico (+Y, facing Platz der Republik, y = 44.5 .. 52.8) ---
    # Grand stepped podium & base
    m.block(0.0, 48.6, BASE, 38.6, 8.5, -BASE + 4.6, plinth)
    # Recessed portico back wall with 3 grand entrance portals
    m.block(0.0, 45.2, 4.6, 35.0, 1.8, 19.6, dark_st)
    for px in (-6.5, 0.0, 6.5):
        m.block(px, 46.2, 5.2, 3.6, 0.3, 11.5, dark)
    # Solid flanking wing piers of the portico
    for sx in (-1, 1):
        m.block(sx * 16.5, 48.8, 4.6, 4.8, 7.6, 19.4, stone)
    # Six monumental Corinthian portico columns (x = -12.5 .. +12.5, y = 51.6)
    for i in range(6):
        cx = -12.5 + i * 5.0
        column(m, cx, 51.5, 4.6, 19.2, 0.92, stone, trim, lod, ornate=(lod == 0))
    # Portico entablature (plain frieze — no inscription/symbols)
    m.block(0.0, 48.8, 23.8, 39.2, 8.6, 2.3, trim)
    # Monumental West triangular pediment (z = 26.1 .. 33.8)
    def west_ped(u, z, p=0.0):
        return (u, 52.5 + p, z)
    pediment(m, west_ped, 19.8, 26.1, 7.4, stone, trim, depth=1.0)
    # Pitched copper roof behind the West pediment
    add_pitched_wing_roof(m, -19.2, +19.2, +26.5, +52.2, 26.0, 33.4, copper, along_x=False, hip=1.0)
    # Schematic Germania/allegorical bronze pedestal crest behind West pediment
    m.block(0.0, 49.0, 33.2, 5.6, 3.4, 2.0, trim)
    m.block(0.0, 49.0, 35.2, 3.2, 2.2, 4.0, bronze, top=(1.6, 1.1))

    # --- 3. East Portico (-Y, y = -52.8 .. -44.5) ---
    m.block(0.0, -48.6, BASE, 32.0, 8.5, -BASE + 4.6, plinth)
    # Recessed back wall behind the 6 free-standing columns + flanking piers
    m.block(0.0, -46.0, 4.6, 29.0, 3.0, 19.4, dark_st)
    for px in (-6.0, 0.0, 6.0):
        m.block(px, -47.6, 5.2, 3.4, 0.3, 11.5, dark)
    for sx in (-1, 1):
        m.block(sx * 14.2, -48.6, 4.6, 4.0, 7.6, 19.4, stone)
    for i in range(6):
        cx = -10.0 + i * 4.0
        column(m, cx, -51.6, 4.6, 19.2, 0.80, stone, trim, lod, ornate=False)
    m.block(0.0, -48.6, 23.8, 32.8, 8.8, 2.2, trim)
    add_pitched_wing_roof(m, -16.0, +16.0, -52.2, -26.5, 25.8, 31.8, copper, along_x=False, hip=2.5)

    # --- 4. North and South central facade pavilions (+X / -X) ---
    for sx in (-1, 1):
        px = sx * 66.8
        m.block(px + sx * 0.9, 0.0, BASE, 2.8, 28.0, -BASE + 25.2, stone)
        m.block(px + sx * 1.1, 0.0, 24.5, 3.6, 29.2, 1.8, trim)
        # Central attic over north/south projections
        m.block(px + sx * 0.4, 0.0, 26.3, 3.8, 22.0, 3.4, dark_st)
        # Engaged colonnade + 5 tall arched windows across the projecting pavilion
        if lod < 2:
            for i in range(6):
                cy = -11.5 + i * 4.6
                column(m, px + sx * 2.35, cy, 5.0, 18.0, 0.65, stone, trim, lod, ornate=False)
            for i in range(5):
                by = -9.2 + i * 4.6
                m.block(px + sx * 2.32, by, 7.2, 0.28, 2.6, 12.2, dark)
            # Flanking wing bays between pavilion and corner towers
            for by in (-21.0, -16.5, 16.5, 21.0):
                m.block(px + sx * 0.2, by, 7.5, 0.3, 2.8, 11.5, dark)
    # Dark slate roof decks flanking the central dome base (leaving plenary hall open inside dome!)
    for sy in (-1, 1):
        m.block(0.0, sy * 20.8, 25.9, 39.2, 11.4, 0.6, roof)

    # --- 5. Engaged colonnades and wartime-bricked windows on West and East facades ---
    add_facade_bays(m, +44.8, +1.0, mats, lod)
    add_facade_bays(m, -44.8, -1.0, mats, lod)

    # --- 6. Four monumental Wallot corner towers (~44.6 m) ---
    for sx in (-1, 1):
        for sy in (-1, 1):
            add_corner_tower(m, sx, sy, mats, lod)

    # --- 7. Burnt-out 1933-fire Wallot central iron dome skeleton (~70.6 m apex) ---
    add_wallot_burnt_dome(m, mats, lod)


if __name__ == "__main__":
    export("reichstag", SIZE, build)
