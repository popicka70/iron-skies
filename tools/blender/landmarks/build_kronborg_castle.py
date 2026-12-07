"""Kronborg Castle (Kronborg Slot), Helsingoer (spec 0010 R15, denmark-norway-1944).

King Frederick II's Northern European Renaissance fortress-palace (Hans Hendrik van
Paesschen & Anthonis van Obbergen, 1574-1585; restored after the 1629 fire under
Christian IV): four quadrangular Gotland-sandstone wings enclosing the central courtyard,
steep dark patinated-copper roofs with stepped Dutch-Renaissance sandstone dormers, the
massive flat-topped SW Cannon Tower (Kanontaarnet), NW octagonal spire tower, SE Baroque
corner tower, NE Lighthouse Tower (Fyrtaarnet), and the towering 62.0 m Trumpeter's Tower
(Trompetertaarnet) on the courtyard side of the South wing, surrounded by battered
red-brick and grass-topped star artillery bastions on the Oeresund headland.

Mid-1944 state: intact under German occupation. Plain exterior only (no flags/banners).

OSM anchor: relation/1588209 in the pinned Denmark extract (denmark-261204.osm.pbf),
3,836.6 m2 net castle quadrangle (6,723.3 m2 outer ring minus 2,886.7 m2 open central
courtyard), oriented envelope 82.742 x 81.286 m, +X bearing 351.9957 deg (+X NNW North
wing, -X SSE South wing, +Y WSW West wing, -Y ENE East wing facing the Oeresund).

Height source: europe-30m-tiles-1944 (Copernicus DEM GLO-30; H_centre = 16.92 m MSL over
the castle, dropping to 3..7 m MSL on the surrounding headland). Uses ground_fit = "max_skirt"
with deep -18.0 m battered red-brick star bastions descending cleanly into the headland.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (82.742, 81.286)
BASE = -18.0


def make_materials():
    return {
        "sandstone": material("KronborgSandstone", (0.37, 0.34, 0.27), 0.88),
        "sandstone_dark": material("KronborgPlinth", (0.24, 0.22, 0.17), 0.92),
        "trim": material("KronborgTrim", (0.44, 0.41, 0.34), 0.85),
        # Dark patinated charcoal-green copper roofs of main castle wings (kronborg_1.jpg)
        "roof": material("KronborgDarkCopper", (0.11, 0.135, 0.125), 0.62, metallic=0.25),
        # Brighter verdigris-green Baroque copper spires
        "spire": material("KronborgVerdigris", (0.13, 0.31, 0.24), 0.48, metallic=0.36),
        "bronze": material("KronborgBronze", (0.18, 0.13, 0.10), 0.50, metallic=0.40),
        "brick": material("KronborgBastionBrick", (0.145, 0.052, 0.032), 0.92),
        "turf": material("KronborgRampartTurf", (0.09, 0.14, 0.058), 0.96),
        "gold": material("KronborgGold", (0.70, 0.52, 0.15), 0.28, metallic=0.85),
        "glass": material("KronborgGlass", (0.04, 0.05, 0.07), 0.30),
    }


def add_smooth_rot(m, cx, cy, levels, mat, sides=16, phase=0.0):
    verts = []
    for zz, rr in levels:
        for i in range(sides):
            a = phase + math.tau * i / sides
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    caps = [tuple(reversed(range(sides))),
            tuple(range((len(levels) - 1) * sides, len(levels) * sides))]
    wall = []
    for k in range(len(levels) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            wall.append((k * sides + i, k * sides + j,
                         (k + 1) * sides + j, (k + 1) * sides + i))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, caps, mat, smooth=False)
    m.add_faces(st, wall, mat, smooth=True)


def add_wing(m, cx, cy, sx, sy, wall_h, roof_h, mats, *, axis="y", hip=0.88):
    m.block(cx, cy, BASE, sx + 0.6, sy + 0.6, -BASE + 2.5, mats["sandstone_dark"])
    m.block(cx, cy, 2.5, sx, sy, wall_h - 2.5, mats["sandstone"])
    m.block(cx, cy, wall_h - 0.5, sx + 0.8, sy + 0.8, 0.85, mats["trim"])
    zr = wall_h + 0.35
    top = (sx * hip, max(0.7, sy * 0.08)) if axis == "x" else (max(0.7, sx * 0.08), sy * hip)
    m.block(cx, cy, zr, sx + 0.4, sy + 0.4, roof_h, mats["roof"], top=top)


def add_dormer(m, x, y, nx, ny, z_eave, mats, lod):
    """Stepped Dutch-Renaissance sandstone roof dormer (kronborg_1.jpg & kronborg_extra_2.jpg)."""
    if lod == 2:
        return
    sand = mats["sandstone"]
    trim = mats["trim"]
    roof = mats["roof"]
    glass = mats["glass"]
    sx_f = 1.6 if nx else 5.2
    sy_f = 1.6 if ny else 5.2
    m.block(x + nx * 0.4, y + ny * 0.4, z_eave, sx_f, sy_f, 4.4, sand)
    # Stepped gable crest
    m.block(x + nx * 0.4, y + ny * 0.4, z_eave + 4.4,
            sx_f if nx else 3.4, sy_f if ny else 3.4, 2.0, trim)
    m.block(x + nx * 0.4, y + ny * 0.4, z_eave + 6.4,
            sx_f if nx else 1.8, sy_f if ny else 1.8, 1.4, trim)
    # Pitched dormer back roof tying into main roof slope
    bx, by = x - nx * 2.2, y - ny * 2.2
    m.block(bx, by, z_eave, 5.0 if nx else 4.8, 5.0 if ny else 4.8, 5.4, roof,
            top=(5.0 if nx else 0.5, 5.0 if ny else 0.5))
    if lod == 0:
        m.block(x + nx * 1.25, y + ny * 1.25, z_eave + 1.0,
                0.22 if nx else 2.2, 0.22 if ny else 2.2, 2.6, glass)


def add_windows(m, x, y, nx, ny, span, count, z_rows, glass, lod):
    if lod == 2:
        return
    tx, ty = -ny, nx
    use = count if lod == 0 else max(2, count // 2)
    step = span / max(1, use)
    for z0, h, w in z_rows:
        for i in range(use):
            u = -span / 2.0 + (i + 0.5) * step
            wx = x + tx * u + nx * 0.14
            wy = y + ty * u + ny * 0.14
            sx = abs(tx) * w + abs(nx) * 0.24
            sy = abs(ty) * w + abs(ny) * 0.24
            m.block(wx, wy, z0, sx, sy, h, glass)


def add_trumpeters_tower(m, tx, ty, mats, lod):
    """62.0 m Trumpeter's Tower (Trompetertaarnet) on the courtyard side of the South wing."""
    sand = mats["sandstone"]
    sdark = mats["sandstone_dark"]
    trim = mats["trim"]
    spire = mats["spire"]
    gold = mats["gold"]
    glass = mats["glass"]
    n_s = (16, 12, 8)[lod]

    # Square-to-octagonal sandstone shaft (z = BASE..31.8 m)
    m.block(tx, ty, BASE, 9.2, 9.2, -BASE + 18.0, sdark)
    add_smooth_rot(m, tx, ty, [(18.0, 4.7), (31.2, 4.4)], sand, 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(31.2, 5.1), (32.4, 5.1)], trim, 8, math.pi / 8)
    if lod < 2:
        for k in range(4):
            a = k * math.pi / 2.0
            m.block(tx + 4.55 * math.cos(a), ty + 4.55 * math.sin(a), 24.5,
                    0.28 if abs(math.cos(a)) > 0.5 else 1.5,
                    0.28 if abs(math.sin(a)) > 0.5 else 1.5, 4.2, glass)

    # Lower Baroque bulbous green-copper dome (z = 32.4..39.2 m)
    add_smooth_rot(m, tx, ty, [
        (32.4, 4.5), (34.2, 4.8), (36.5, 4.1), (38.2, 3.0), (39.2, 2.5),
    ], spire, n_s)
    # Gilded crown collar + first open octagonal lantern (z = 39.2..47.0 m)
    add_smooth_rot(m, tx, ty, [(39.2, 2.9), (40.0, 2.9)], gold, n_s)
    add_smooth_rot(m, tx, ty, [(40.0, 1.9), (46.2, 1.8)], glass, n_s)
    for k in range(8 if lod == 0 else 4):
        a = math.tau * k / (8 if lod == 0 else 4)
        m.beam((tx + 2.45 * math.cos(a), ty + 2.45 * math.sin(a), 40.0),
               (tx + 2.35 * math.cos(a), ty + 2.35 * math.sin(a), 46.2), 0.34, spire, sides=4)
    add_smooth_rot(m, tx, ty, [(46.2, 2.8), (47.0, 2.8)], spire, n_s)

    # Second Baroque copper bulb + upper lantern + needle spire to exact 62.0 m!
    add_smooth_rot(m, tx, ty, [
        (47.0, 2.6), (48.4, 2.7), (50.0, 1.9), (51.2, 1.3),
    ], spire, n_s)
    add_smooth_rot(m, tx, ty, [(51.2, 1.35), (54.4, 1.15)], spire, n_s)
    add_smooth_rot(m, tx, ty, [(54.4, 1.5), (56.2, 0.9), (59.6, 0.18)], spire, n_s)
    add_smooth_rot(m, tx, ty, [(59.5, 0.42), (60.2, 0.42)], gold, 8)
    m.beam((tx, ty, 60.0), (tx, ty, 62.0), 0.16, gold, sides=6, end_width=0.06)


def add_nw_spire_tower(m, tx, ty, mats, lod):
    """49.0 m NW Octagonal Sandstone & Green-Copper Spire Tower (kronborg_1.jpg left)."""
    sand = mats["sandstone"]
    trim = mats["trim"]
    spire = mats["spire"]
    gold = mats["gold"]
    glass = mats["glass"]
    n_s = (16, 12, 8)[lod]

    add_smooth_rot(m, tx, ty, [(BASE, 6.2), (4.0, 6.2)], mats["sandstone_dark"], 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(4.0, 5.8), (27.5, 5.5)], sand, 8, math.pi / 8)
    # Stone string courses & projecting Renaissance balustrade gallery (z = 27.5..31.8 m)
    add_smooth_rot(m, tx, ty, [(15.5, 6.0), (16.2, 6.0)], trim, 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(27.5, 6.3), (28.6, 6.3), (28.6, 5.6), (31.8, 5.4)], trim, 8, math.pi / 8)
    if lod < 2:
        for k in range(8 if lod == 0 else 4):
            a = math.tau * k / (8 if lod == 0 else 4)
            for wz in (18.5, 23.0):
                m.block(tx + 5.7 * math.cos(a), ty + 5.7 * math.sin(a), wz,
                        0.28 if abs(math.cos(a)) > 0.5 else 1.4,
                        0.28 if abs(math.sin(a)) > 0.5 else 1.4, 2.8, glass)
    # Bulbous green-copper dome + golden finial spheres + lantern & spire (31.8..49.0 m)
    add_smooth_rot(m, tx, ty, [
        (31.8, 5.2), (33.5, 5.0), (35.5, 3.8), (37.2, 2.6),
    ], spire, n_s)
    add_smooth_rot(m, tx, ty, [(37.2, 2.9), (38.0, 2.9)], gold, n_s)
    add_smooth_rot(m, tx, ty, [(38.0, 2.1), (42.8, 1.9)], spire, n_s)
    add_smooth_rot(m, tx, ty, [(42.8, 2.3), (44.8, 1.1), (47.4, 0.2)], spire, n_s)
    m.beam((tx, ty, 47.2), (tx, ty, 49.0), 0.16, gold, sides=6, end_width=0.06)


def add_east_corner_tower(m, tx, ty, h_total, cap_mat, mats, lod):
    """SE Baroque bronze-capped tower (39.5 m) and NE Lighthouse Tower (42.0 m)."""
    sand = mats["sandstone"]
    trim = mats["trim"]
    gold = mats["gold"]
    n_s = (12, 8, 6)[lod]

    add_smooth_rot(m, tx, ty, [(BASE, 5.0), (4.0, 5.0)], mats["sandstone_dark"], 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(4.0, 4.6), (27.5, 4.3)], sand, 8, math.pi / 8)
    add_smooth_rot(m, tx, ty, [(27.5, 5.0), (28.8, 5.0)], trim, 8, math.pi / 8)
    # Upper lantern & Baroque dome/spire
    add_smooth_rot(m, tx, ty, [(28.8, 3.2), (33.5, 2.9)], trim, n_s)
    add_smooth_rot(m, tx, ty, [
        (33.5, 3.3), (35.0, 2.8), (h_total - 2.0, 0.35),
    ], cap_mat, n_s)
    m.beam((tx, ty, h_total - 2.2), (tx, ty, h_total), 0.16, gold, sides=6, end_width=0.06)


def add_star_bastions(m, mats, lod):
    """Battered red-brick & earthen turf star-fortress bastions wrapping Kronborg on the Oeresund.

    Sits cleanly below the 16.92 m MSL castle courtyard datum (z = -2.2..-18.0 m) so the
    inner castle sits unburied while the bastions descend deep into the 3..7 m headland.
    """
    brick = mats["brick"]
    turf = mats["turf"]

    # Inner brick/turf curtain terrace around the castle (x = -54..+54, y = -53..+53)
    # Four battered brick curtain faces & green turf rampart parapets outside the castle walls
    z_bot = BASE
    z_wall = -2.4
    z_turf = -0.3
    # Build 4 curtain segments + 4 sharp projecting corner artillery bastions!
    # Outer bastion polygon (16 vertices: 4 indented curtain mid-faces + 4 projecting angular bastion points)
    # Keeps castle interior open while flaring cleanly outside +-41 m to hide max_skirt
    bastion_ring = [
        # NE Bastion (Flag Bastion overlooking Oeresund)
        (46.0, -52.0), (65.0, -48.0), (74.0, -68.0), (50.0, -65.0),
        # SE Bastion
        (-46.0, -52.0), (-50.0, -65.0), (-74.0, -68.0), (-65.0, -48.0),
        # SW Bastion
        (-52.0, 46.0), (-68.0, 50.0), (-72.0, 72.0), (-48.0, 64.0),
        # NW Bastion
        (46.0, 52.0), (48.0, 64.0), (72.0, 72.0), (68.0, 50.0),
    ]
    # Build as clean convex sub-blocks: main square terrace + 4 projecting triangular/trapezoidal bastions
    # 1. Main battered brick scarp base (-54..+54 x -53..+53)
    m.block(0.0, 0.0, z_bot, 114.0, 112.0, z_wall - z_bot, brick, top=(108.0, 106.0))
    # Sloped green turf rampart rim along all 4 sides around the castle (keeps courtyard at z=0 open!)
    for sx, sy, wx, wy in (
        (0.0, -47.0, 108.0, 12.0), (0.0, 47.0, 108.0, 12.0),
        (-47.5, 0.0, 13.0, 82.0), (47.5, 0.0, 13.0, 82.0),
    ):
        m.block(sx, sy, z_wall, wx, wy, z_turf - z_wall, turf, top=(wx * 0.92, wy * 0.80))

    # 2. Four sharp projecting angular artillery bastions at the 4 corners (Flag Bastion NE, Queen's SE, King's SW, Princess's NW)
    for sx in (-1, 1):
        for sy in (-1, 1):
            # Bastion pentagon in local XY (CCW order)
            pts = [
                (sx * 40.0, sy * 40.0),
                (sx * 64.0, sy * 38.0),
                (sx * 74.0, sy * 72.0),
                (sx * 38.0, sy * 64.0),
            ]
            if sx * sy < 0:
                pts.reverse()
            # Flare outward 3 m at BASE for classic battered brick artillery scarp!
            cx_b = sum(p[0] for p in pts) / 4.0
            cy_b = sum(p[1] for p in pts) / 4.0
            low = [(p[0] + (p[0] - cx_b) * 0.14, p[1] + (p[1] - cy_b) * 0.14, z_bot) for p in pts]
            mid = [(p[0], p[1], z_wall) for p in pts]
            top = [(cx_b + (p[0] - cx_b) * 0.78, cy_b + (p[1] - cy_b) * 0.78, z_turf) for p in pts]
            m.prism(low, mid, brick)
            m.prism(mid, top, turf)


def build(m, lod):
    mats = make_materials()
    sand = mats["sandstone"]
    sdark = mats["sandstone_dark"]
    trim = mats["trim"]
    glass = mats["glass"]

    # =========================================================================
    # 1. FOUR QUADRANGULAR RENAISSANCE SANDSTONE WINGS (relation/1588209)
    # =========================================================================
    # South Wing (-X: x = -41.35..-22.47, y = -40.64..+40.64, ballroom & chapel)
    add_wing(m, -31.9, 0.0, 18.9, 81.3, 17.5, 9.3, mats, axis="y", hip=0.90)
    # West Wing (+Y: x = -41.37..+41.35, y = +24.12..+40.64, royal apartments)
    add_wing(m, 0.0, 32.4, 82.7, 16.5, 17.5, 9.3, mats, axis="x", hip=0.90)
    # North Wing (+X: x = +29.65..+41.37, y = -40.64..+40.64)
    add_wing(m, 35.5, 0.0, 11.7, 81.3, 17.0, 8.5, mats, axis="y", hip=0.90)
    # East Wing (-Y, facing Oeresund: x = -41.34..+41.37, y = -40.64..-33.03)
    add_wing(m, 0.0, -36.8, 82.7, 7.6, 14.5, 5.8, mats, axis="x", hip=0.92)

    # Ornate Dutch-Renaissance stepped sandstone dormers along the main roof faces!
    for dy in (-22.0, -2.0, 16.0):
        add_dormer(m, -41.2, dy, -1, 0, 17.6, mats, lod)
    for dx in (-16.0, 2.0, 18.0):
        add_dormer(m, dx, 40.5, 0, 1, 17.6, mats, lod)
    for dy in (-18.0, 4.0, 20.0):
        add_dormer(m, 41.2, dy, 1, 0, 17.1, mats, lod)
    add_dormer(m, 0.0, -40.5, 0, -1, 14.6, mats, lod)

    # Facade windows (outer + inner courtyard)
    z_out = [(5.2, 3.2, 1.8), (11.2, 3.6, 1.9)]
    add_windows(m, -41.35, -3.0, -1, 0, 56.0, 11, z_out, glass, lod)
    add_windows(m, 0.0, 40.64, 0, 1, 56.0, 11, z_out, glass, lod)
    add_windows(m, 41.37, 0.0, 1, 0, 58.0, 11, z_out, glass, lod)
    add_windows(m, 0.0, -40.64, 0, -1, 58.0, 11, [(5.0, 2.8, 1.6), (9.8, 2.8, 1.6)], glass, lod)
    # Inner courtyard faces
    add_windows(m, -22.47, -4.5, 1, 0, 44.0, 8, z_out, glass, lod)
    add_windows(m, 3.5, 24.12, 0, -1, 44.0, 8, z_out, glass, lod)
    add_windows(m, 29.65, -4.5, -1, 0, 44.0, 8, z_out, glass, lod)
    add_windows(m, 3.5, -33.03, 0, 1, 44.0, 8, [(5.0, 2.8, 1.6), (9.8, 2.8, 1.6)], glass, lod)

    # =========================================================================
    # 2. ALL SIX SIGNATURE TOWERS & SPIRES
    # =========================================================================
    # 2a. SW Corner: Massive flat-topped Square Cannon Tower (Kanontaarnet, 27.6 m — cleanly clears adjacent 26.8 m wing ridges!)
    m.block(-34.2, 33.4, BASE, 15.8, 15.8, -BASE + 4.0, sdark)
    m.block(-34.2, 33.4, 4.0, 15.4, 15.4, 22.4, sand)
    m.block(-34.2, 33.4, 26.4, 16.4, 16.4, 1.2, trim)
    # Recessed weathered stone courtyard paving inside the quadrangle (hides brick bastion slab below)
    m.block(3.5, -4.5, -2.6, 54.0, 58.0, 2.75, sdark)

    # 2b. NW Corner: Tall Octagonal Spire Tower (49.0 m)
    add_nw_spire_tower(m, 35.8, 35.0, mats, lod)

    # 2c. SE Corner: Octagonal Sandstone & Bronze Baroque Tower (39.5 m)
    add_east_corner_tower(m, -36.5, -36.5, 39.5, mats["bronze"], mats, lod)

    # 2d. NE Corner: Octagonal Lighthouse / Queen's Tower (Fyrtaarnet, 42.0 m)
    add_east_corner_tower(m, 36.8, -36.5, 42.0, mats["spire"], mats, lod)

    # 2e. South Courtyard: 62.0 m Trumpeter's Tower (Trompetertaarnet — OSM bump 1!)
    add_trumpeters_tower(m, -20.2, -1.5, mats, lod)

    # 2f. North Courtyard: Slender Stair Turret (34.5 m — OSM bump 2!)
    add_smooth_rot(m, 27.6, -19.5, [(BASE, 3.2), (24.5, 3.0)], sand, (10, 8, 6)[lod])
    add_smooth_rot(m, 27.6, -19.5, [(24.5, 3.4), (27.2, 2.8), (33.5, 0.25)], mats["spire"], (10, 8, 6)[lod])
    m.beam((27.6, -19.5, 33.4), (27.6, -19.5, 34.8), 0.14, mats["gold"], sides=4)

    # =========================================================================
    # 3. BATTERED RED-BRICK & TURF STAR-FORTRESS BASTIONS ON THE OERESUND
    # =========================================================================
    add_star_bastions(m, mats, lod)


if __name__ == "__main__":
    export("kronborg-castle", SIZE, build)
