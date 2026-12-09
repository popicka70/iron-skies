"""St Mary's Church (Bazylika Mariacka / Marienkirche), Gdansk (Danzig)
(spec 0010 R16b, poland-west-1944).

1343-1502 monumental Brick Gothic hall church ('Crown of Gdansk'), one of the
largest brick churches in the world (105.5 m long, 66 m across the transept):
  - Colossal blunt rectangular West Bell Tower (18 x 19 m shaft with heavy
    stepped corner buttresses and white-plastered Gothic blind-arch niches,
    crowned by its unmistakable twin-gabled red-tile saddle roof inside a brick
    gallery parapet, apex 78-82 m).
  - Three-aisle Brick Gothic hall nave, wide triple-aisle transept and flat-
    ended hall choir (uniform ~29 m brick eave walls with soaring lancet
    windows), capped by steep red clay-tile pitched roofs (44.5 m) and 14
    ornate stepped Gothic brick perimeter gables.
  - Iconic forest of seven tall needle-like patinated green-copper octagonal
    corner turret spires (~56-62 m) plus the slender central crossing fleche
    (~66 m).

Mid-1944 state: standing intact (in March 1945 the timber roofs burned and many
vaults collapsed; rebuilt post-war). Plain architectural exterior only.

Round 43 (wave 43A, model-only polish) rebuilds the church inside the unchanged
109.076 x 67.577 m envelope, 83.4277 deg heading, -12.0 m brick footings and
82.0 m apex: authentic two-stage Brick Gothic buttresses with stone weatherings,
deeply recessed whitewashed pointed blind niches and belfry louvres, multi-light
traceried lancet windows (mullions + quatrefoils), stepped eastern-gable
pinnacles, warm kiln-varied Baltic brick and deepened red clay-tile roofs.

OSM anchor: way/46426385 in pinned pomorskie-261201.osm.pbf; oriented envelope
109.076 x 67.577 m, +X bearing 83.4277 deg (East toward choir; -X West tower).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; 2.29 m MSL,
urban DSM span 3.29..10.71 m). -12.0 m brick footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet
from landmark_mesh import export, material
from masonry import section

SIZE = (109.076, 67.577)
BASE = -12.0


def make_materials():
    return {
        # Warm, kiln-varied Baltic Hanseatic red brick (calibrated on Godot midday)
        "brick": material("GdanskMaryBrick", (0.172, 0.058, 0.037), 0.92),
        "brick_lt": material("GdanskMaryBrickWarm", (0.205, 0.075, 0.045), 0.91),
        "brick_dk": material("GdanskMaryBrickDark", (0.112, 0.036, 0.024), 0.94),
        "stone": material("GdanskMaryNichePlaster", (0.405, 0.385, 0.345), 0.90),
        "stone_dk": material("GdanskMaryStoneTrim", (0.300, 0.288, 0.262), 0.91),
        "tile": material("GdanskMaryClayTile", (0.245, 0.082, 0.034), 0.84),
        "tile_dk": material("GdanskMaryClayRidge", (0.165, 0.052, 0.024), 0.86),
        "copper": material("GdanskMaryPatinaCopper", (0.090, 0.270, 0.200), 0.48, metallic=0.38),
        "gold": material("GdanskMaryFinialGold", (0.740, 0.560, 0.160), 0.28, metallic=0.82),
        "dark": material("GdanskMaryWindow", (0.024, 0.027, 0.034), 0.74),
        "glass": material("GdanskMaryGlass", (0.055, 0.062, 0.078), 0.62),
    }


def add_gable_prism_x(m, x0, x1, cy, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)],
            [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)], mat)


def add_gable_prism_y(m, cx, y0, y1, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(cx - hw, y0, z0), (cx + hw, y0, z0), (cx, y0, z0 + rise)],
            [(cx - hw, y1, z0), (cx + hw, y1, z0), (cx, y1, z0 + rise)], mat)


def add_pinnacle(m, x, y, z0, w, h, brick, stone, lod):
    """Slender stepped Gothic brick pinnacle with a stone weathering and finial."""
    m.block(x, y, z0, w, w, h * 0.42, brick, top=(w * 0.78, w * 0.78))
    m.block(x, y, z0 + h * 0.42, w * 0.70, w * 0.70, h * 0.10, stone)
    section(m, x, y, [(z0 + h * 0.52, w * 0.44), (z0 + h * 0.78, w * 0.30),
                      (z0 + h * 0.94, w * 0.10), (z0 + h, 0.035)],
            brick, (6, 5, 4)[lod], math.pi / 4)
    if lod == 0:
        m.beam((x, y, z0 + h * 0.98), (x, y, z0 + h * 1.06), 0.055, stone, sides=4, end_width=0.02)


def add_stepped_gable(m, cx, cy, z0, span, thick, rise, along_x, brick, brick_dk,
                      stone, lod):
    """Ornate Brick Gothic stepped gable with tall vertical stone-capped pinnacles."""
    tiers = [(1.0, 0.0, 0.35), (0.70, 0.35, 0.68), (0.38, 0.68, 0.92), (0.16, 0.92, 1.0)]
    for frac, t0, t1 in tiers:
        zb = z0 + t0 * rise
        hh = (t1 - t0) * rise
        w = span * frac
        if along_x:
            m.block(cx, cy, zb, w, thick, hh, brick)
        else:
            m.block(cx, cy, zb, thick, w, hh, brick)
    if lod < 2:
        # side pinnacles sit on the first step edge; the central one closes the apex
        for s in (-0.35, 0.35):
            px = cx + (s * span if along_x else 0.0)
            py = cy + (0.0 if along_x else s * span)
            add_pinnacle(m, px, py, z0 + rise * 0.35 - 0.30, 0.80, 2.9,
                         brick_dk, stone, lod)
        add_pinnacle(m, cx, cy, z0 + rise - 0.40, 0.90, 3.2, brick_dk, stone, lod)


def add_copper_turret(m, cx, cy, z_eave, z_spire, brick_dk, copper, stone, gold, lod):
    """Slender octagonal brick-base & ribbed needle verdigris-copper corner turret."""
    n_s = (12, 9, 6)[lod]
    z_base = z_eave - 2.0
    z_top_b = z_eave + 9.5
    # octagonal louvred brick belfry base
    section(m, cx, cy, [(BASE, 2.35), (z_base, 2.25), (z_top_b, 2.05)], brick_dk, n_s)
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8
            m.block(cx + 2.06 * math.cos(a), cy + 2.06 * math.sin(a), z_eave + 2.0,
                    0.62, 0.28, 3.6, stone)
    # copper skirt + tall needle spire with eight ribbed edges
    section(m, cx, cy, [(z_top_b, 2.32), (z_top_b + 1.7, 1.92), (z_spire - 2.0, 0.16)],
            copper, n_s)
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8
            m.beam((cx + 1.95 * math.cos(a), cy + 1.95 * math.sin(a), z_top_b + 1.4),
                   (cx + 0.30 * math.cos(a), cy + 0.30 * math.sin(a), z_spire - 2.2),
                   0.11, copper, sides=4)
    m.beam((cx, cy, z_spire - 2.1), (cx, cy, z_spire), 0.12, gold, sides=4, end_width=0.04)


def add_buttress(m, cx, cy, w, d, z0, z_top, axis, sign, brick, brick_dk, stone, lod):
    """Two-stage Gothic buttress: lower full projection, upper set-back pier, stone caps."""
    if axis == 0:      # projects along +/-Y from a wall face
        m.block(cx, cy + sign * d * 0.5, z0, w, d, z_top - z0, brick_dk)
        m.block(cx, cy + sign * d * 0.62, z_top - 2.4, w * 0.82, d * 0.55,
                2.4, stone, top=(w * 0.58, d * 0.30))
        if lod < 2:
            m.block(cx, cy + sign * d * 0.55, z0 + (z_top - z0) * 0.55,
                    w * 0.86, d * 0.42, 0.5, stone)
    else:
        m.block(cx + sign * d * 0.5, cy, z0, d, w, z_top - z0, brick_dk)
        m.block(cx + sign * d * 0.62, cy, z_top - 2.4, d * 0.55, w * 0.82,
                2.4, stone, top=(d * 0.30, w * 0.58))
        if lod < 2:
            m.block(cx + sign * d * 0.55, cy, z0 + (z_top - z0) * 0.55,
                    d * 0.42, w * 0.86, 0.5, stone)


def add_blind_niche(m, f, w, h, plaster, trim, dark, lod):
    """Whitewashed recessed pointed-arch niche with a moulded surround."""
    lancet(m, f, w, h, plaster, trim, lod, lights=1)
    if lod < 2:
        # shallow shadow at the springing and a small dark head void
        m.add([f(-w * 0.20, h * 0.80, 0.07), f(w * 0.20, h * 0.80, 0.07),
               f(0.0, h * 0.93, 0.07)], [(0, 1, 2)], dark)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_lt = mats["brick_lt"]
    brick_dk = mats["brick_dk"]
    stone = mats["stone"]
    stone_dk = mats["stone_dk"]
    tile = mats["tile"]
    tile_dk = mats["tile_dk"]
    copper = mats["copper"]
    gold = mats["gold"]
    dark = mats["dark"]
    glass = mats["glass"]

    eave = 29.0
    rise = 15.5  # ridge at 44.5 m (matches OSM way/423613034 h=45!)

    # --- 1. Monumental Hall Nave (x=-40.2..+2.5, y=-21.2..+20.2) ---
    m.block(-18.8, -0.5, BASE, 42.8, 41.4, -BASE + eave, brick)
    # Brick pilaster strips reading as kiln-varied coursing on the long walls
    if lod < 2:
        for bx in range(-38, 3, 6):
            for sy in (-1, 1):
                m.block(bx, -0.5 + sy * 20.55, 3.0, 0.55, 0.10, eave - 3.5, brick_lt)
    # Three parallel pitched red-tile roofs over central nave & flanking aisles
    add_gable_prism_x(m, -40.2, 53.8, 0.0, eave, 16.5, rise, tile)
    add_gable_prism_x(m, -39.8, 3.0, -14.2, eave - 0.5, 13.5, 11.0, tile)
    add_gable_prism_x(m, -39.8, 3.0, 13.8, eave - 0.5, 13.0, 11.0, tile)
    # ridge caps
    m.block(6.8, 0.0, eave + rise - 0.45, 94.0, 0.9, 0.5, tile_dk)
    for cy in (-14.2, 13.8):
        m.block(-18.4, cy, eave + 10.55, 42.8, 0.8, 0.45, tile_dk)
    # West aisle brick gables flanking the massive west tower
    add_stepped_gable(m, -39.6, -14.2, eave - 0.5, 13.2, 1.2, 12.2, False,
                      brick, brick_dk, stone, lod)
    add_stepped_gable(m, -39.6, 13.8, eave - 0.5, 12.8, 1.2, 12.2, False,
                      brick, brick_dk, stone, lod)

    # --- 2. Colossal Triple-Aisle Hall Transept (x=+2.0..+38.8, y=-33.6..+33.6) ---
    m.block(20.4, 0.0, BASE, 36.8, 67.2, -BASE + eave, brick)
    if lod < 2:
        for by in range(-30, 31, 6):
            for sx in (-1, 1):
                m.block(20.4 + sx * 18.45, by, 3.0, 0.10, 0.55, eave - 3.5, brick_lt)
    # Three parallel transverse red-tile pitched roofs across the huge transept
    add_gable_prism_y(m, 20.4, -33.6, 33.6, eave, 16.5, rise, tile)
    add_gable_prism_y(m, 7.5, -33.4, 33.4, eave - 0.5, 10.6, 9.5, tile)
    add_gable_prism_y(m, 33.2, -33.4, 26.5, eave - 0.5, 10.8, 9.5, tile)
    m.block(20.4, 0.0, eave + rise - 0.45, 0.9, 67.0, 0.5, tile_dk)
    # Stepped Gothic brick gables on South (-Y=-33.5) and North (+Y=+33.5) fronts
    for sy in (-1, 1):
        add_stepped_gable(m, 20.4, sy * 33.3, eave, 16.4, 1.4, rise + 1.8, True,
                          brick, brick_dk, stone, lod)
        add_stepped_gable(m, 7.5, sy * 33.0, eave - 0.5, 10.6, 1.2, 10.5, True,
                          brick, brick_dk, stone, lod)
        if sy < 0:
            add_stepped_gable(m, 33.2, -33.0, eave - 0.5, 10.6, 1.2, 10.5, True,
                              brick, brick_dk, stone, lod)

    # --- 3. Flat-Ended Hall Choir (x=+38.5..+54.2, y=-17.2..+17.8) ---
    m.block(46.2, 0.3, BASE, 15.8, 35.0, -BASE + eave, brick)
    add_gable_prism_x(m, 38.0, 53.8, -11.6, eave - 0.5, 11.2, 10.0, tile)
    add_gable_prism_x(m, 38.0, 53.8, 12.2, eave - 0.5, 11.2, 10.0, tile)
    # Iconic triple stepped Gothic gables on the flat East Choir front
    add_stepped_gable(m, 53.8, 0.0, eave, 16.2, 1.4, rise + 2.0, False,
                      brick, brick_dk, stone, lod)
    add_stepped_gable(m, 53.8, -11.6, eave - 0.5, 11.2, 1.2, 11.0, False,
                      brick, brick_dk, stone, lod)
    add_stepped_gable(m, 53.8, 12.2, eave - 0.5, 11.2, 1.2, 11.0, False,
                      brick, brick_dk, stone, lod)

    # --- 4. Authentic two-stage buttresses around the whole hall church ---
    if lod < 2:
        # nave south & north flanks
        for bx in (-33.0, -25.0, -17.0, -9.0, -1.0):
            for sy in (-1, 1):
                yw = -21.2 if sy < 0 else 20.2
                add_buttress(m, bx, yw, 1.5, 1.8, BASE, eave + 0.4, 0, sy,
                             brick, brick_dk, stone, lod)
        # transept front buttresses (inside the OSM envelope: 0.5 m projection)
        for sy in (-1, 1):
            for bx in (3.2, 20.4, 37.4):
                add_buttress(m, bx, sy * 33.6, 1.4, 0.30, BASE, eave + 0.4, 0, sy,
                             brick, brick_dk, stone, lod)
        # choir flanks and east front
        for bx in (40.0, 47.0, 54.0):
            for sy in (-1, 1):
                yw = -17.2 if sy < 0 else 17.8
                add_buttress(m, bx, yw, 1.3, 1.2, BASE, eave + 0.4, 0, sy,
                             brick, brick_dk, stone, lod)
        for cy in (-17.2, -5.8, 5.8, 17.8):
            add_buttress(m, 54.1, cy, 1.3, 0.55, BASE, eave + 0.4, 1, 1,
                         brick, brick_dk, stone, lod)

    # --- 5. Multi-light traceried lancet windows ---
    if lod < 2:
        # East choir front: three great lancets (the iconic east window group)
        for wy, ww, wh, lights in ((-11.4, 4.2, 19.0, 3), (0.0, 5.6, 22.0, 4),
                                   (11.4, 4.2, 19.0, 3)):
            f = face(54.12, wy + 0.0, 4.2, 1, 0)
            lancet(m, f, ww, wh, glass, stone_dk, lod, lights=lights)
            # stone sill
            m.block(54.30, wy, 4.2, 0.45, ww + 0.7, 0.45, stone)
        # Nave south & north aisle lancets between the buttresses
        for bx in (-29.0, -21.0, -13.0, -5.0):
            for sy in (-1, 1):
                f = face(bx, -21.25 if sy < 0 else 20.25, 4.5, 0, sy)
                lancet(m, f, 3.4 if lod == 0 else 3.0, 18.0, glass, stone_dk, lod, lights=3)
        # Transept south & north fronts: three tall lancets each
        for sy in (-1, 1):
            for wx, ww in ((7.5, 3.6), (20.4, 5.0), (33.0, 3.6)):
                if sy > 0 and wx > 30:
                    continue
                f = face(wx, sy * 33.68, 4.5, 0, sy)
                lancet(m, f, ww, 20.5, glass, stone_dk, lod, lights=3)
        # Choir flanks
        for bx in (43.4, 50.4):
            for sy in (-1, 1):
                f = face(bx, -17.28 if sy < 0 else 17.88, 4.5, 0, sy)
                lancet(m, f, 3.2, 16.5, glass, stone_dk, lod, lights=3)

    # --- 6. Forest of seven needle-like green-copper corner turret spires ---
    for tx, ty, z_tip in [
        (53.8, -17.2, 59.5),   # SE choir corner turret
        (53.8, 17.6, 59.5),    # NE choir corner turret
        (38.6, -33.4, 60.5),   # SE transept corner turret
        (2.4, -33.4, 60.5),    # SW transept corner turret
        (2.4, 33.4, 60.5),     # NW transept corner turret
        (30.0, 32.8, 59.5),    # NE transept corner turret
        (-39.8, -21.2, 56.5),  # SW nave corner turret
    ]:
        add_copper_turret(m, tx, ty, eave, z_tip, brick_dk, copper, stone, gold, lod)

    # Central slender crossing fleche (z = 42.0 .. 66.8 m)
    section(m, 20.4, 0.0, [(42.0, 2.1), (49.5, 1.8), (64.5, 0.14)],
            copper, (12, 8, 6)[lod])
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8
            m.beam((20.4 + 1.85 * math.cos(a), 1.85 * math.sin(a), 42.2),
                   (20.4 + 0.22 * math.cos(a), 0.22 * math.sin(a), 64.2),
                   0.10, copper, sides=4)
    m.beam((20.4, 0.0, 64.3), (20.4, 0.0, 66.8), 0.12, gold, sides=4, end_width=0.04)

    # --- 7. COLOSSAL BLUNT WEST BELL TOWER (x=-50.4..-32.2, y=-9.6..+9.2, apex 82 m) ---
    tx, ty = -41.3, -0.2
    # Main monumental brick shaft (18.2 x 18.8 m, rising to z = 67.5 m)
    m.block(tx, ty, BASE, 18.2, 18.8, -BASE + 67.5, brick)
    if lod < 2:
        for z_b in range(4, 66, 4):
            for sx in (-1, 1):
                m.block(tx + sx * 9.12, ty, z_b, 0.10, 18.0, 2.0, brick_lt)
    # Massive stepped corner buttresses wrapping all 4 corners
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(tx + sx * 9.8, ty + sy * 7.2, BASE, 3.2, 3.2, -BASE + 51.0,
                    brick_dk, top=(2.2, 2.2))
            m.block(tx + sx * 7.2, ty + sy * 10.0, BASE, 3.2, 3.2, -BASE + 51.0,
                    brick_dk, top=(2.2, 2.2))
            m.block(tx + sx * 8.9, ty + sy * 9.2, 50.0, 2.0, 2.0, 18.5, brick_dk)
            add_pinnacle(m, tx + sx * 9.0, ty + sy * 9.6, 63.0, 1.1, 4.2,
                         brick_dk, stone, lod)
    # Horizontal stone string-course bands dividing the tower stages
    for z_b in (32.0, 48.0, 66.5):
        m.block(tx, ty, z_b, 19.2, 19.8, 1.0, stone)
    # White-plastered pointed blind niches on the upper tower stages
    if lod < 2:
        for z0, h_n in ((34.5, 11.5), (47.0, 10.5)):
            for u in (-5.4, 0.0, 5.4):
                for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                    if nx == 0:
                        f = face(tx + u, ty + ny * 9.45, z0, nx, ny)
                    else:
                        f = face(tx + nx * 9.15, ty - u, z0, nx, ny)
                    add_blind_niche(m, f, 2.2, h_n, stone, stone_dk, dark, lod)
        # belfry louvres in the top stage
        for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            for u in (-3.0, 3.0):
                if nx == 0:
                    f = face(tx + u, ty + ny * 9.45, 58.6, nx, ny)
                else:
                    f = face(tx + nx * 9.15, ty - u, 58.6, nx, ny)
                lancet(m, f, 2.0, 6.0, dark, stone_dk, lod, lights=2)
                for i in range(5):
                    m.beam(f(-1.0, 1.0 + i * 1.0, 0.10), f(1.0, 1.0 + i * 1.0, 0.10),
                           0.10, stone_dk, sides=4)
    # Unmistakable twin-gabled red-tile saddle roof inside a brick gallery parapet
    m.block(tx, ty, 67.5, 19.0, 19.6, 2.2, brick_dk)  # brick gallery parapet
    add_gable_prism_x(m, tx - 8.4, tx + 8.4, ty - 4.3, 68.8, 8.4, 11.6, tile)
    add_gable_prism_x(m, tx - 8.4, tx + 8.4, ty + 4.3, 68.8, 8.4, 11.6, tile)
    for sx in (-1, 1):
        for sy in (-4.3, 4.3):
            m.block(tx + sx * 8.4, ty + sy, 68.8, 0.9, 8.2, 11.8, brick)
            add_pinnacle(m, tx + sx * 8.4, ty + sy, 80.2, 0.7, 1.2, brick, stone, lod)
    # Small central rooftop observation turret between the twin gables (apex 82.0 m)
    section(m, tx, ty, [(74.0, 1.4), (78.5, 1.1), (82.0, 0.14)],
            copper, (10, 7, 4)[lod])
    m.beam((tx, ty, 78.4), (tx, ty, 82.0), 0.10, gold, sides=4, end_width=0.03)


if __name__ == "__main__":
    export("gdansk-st-marys", SIZE, build, grade=(0.0, 0.0))
