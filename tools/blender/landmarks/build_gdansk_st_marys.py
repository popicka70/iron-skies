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

OSM anchor: way/46426385 in pinned pomorskie-261201.osm.pbf; oriented envelope
109.076 x 67.577 m, +X bearing 83.4277 deg (East toward choir; -X West tower).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; 2.29 m MSL,
urban DSM span 3.29..10.71 m). -12.0 m brick footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (109.076, 67.577)
BASE = -12.0


def make_materials():
    return {
        # Deep Baltic Hanseatic red brick (low G/B linear -> rich dark red, never pink)
        "brick": material("GdanskMaryBrick", (0.21, 0.072, 0.048), 0.92),
        "brick_dk": material("GdanskMaryBrickDark", (0.14, 0.048, 0.032), 0.94),
        "stone": material("GdanskMaryNichePlaster", (0.42, 0.40, 0.36), 0.90),
        "tile": material("GdanskMaryClayTile", (0.31, 0.095, 0.048), 0.84),
        "copper": material("GdanskMaryPatinaCopper", (0.09, 0.27, 0.20), 0.48, metallic=0.38),
        "gold": material("GdanskMaryFinialGold", (0.74, 0.56, 0.16), 0.28, metallic=0.82),
        "dark": material("GdanskMaryWindow", (0.025, 0.028, 0.036), 0.74),
    }


def add_gable_prism_x(m, x0, x1, cy, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)],
            [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)], mat)


def add_gable_prism_y(m, cx, y0, y1, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(cx - hw, y0, z0), (cx + hw, y0, z0), (cx, y0, z0 + rise)],
            [(cx - hw, y1, z0), (cx + hw, y1, z0), (cx, y1, z0 + rise)], mat)


def add_stepped_gable(m, cx, cy, z0, span, thick, rise, along_x, brick, brick_dk, lod):
    """Ornate Brick Gothic stepped gable with tall vertical pinnacles (stmarys_drone.jpg)."""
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
        for s in (-0.42, -0.22, 0.0, 0.22, 0.42):
            h_p = rise * (1.02 - abs(s) * 1.45)
            px = cx + (s * span if along_x else 0.0)
            py = cy + (0.0 if along_x else s * span)
            m.block(px, py, z0 + h_p, 0.72, 0.72, 3.0, brick_dk, top=(0.25, 0.25))


def add_copper_turret(m, cx, cy, z_eave, z_spire, brick_dk, copper, gold, lod):
    """Iconic slender octagonal brick-base & needle-like verdigris-copper corner turret spire."""
    n_s = (10, 8, 6)[lod]
    # Slender octagonal brick turret shaft rising above the eave cornice (z_eave..z_eave+10 m)
    z_base = z_eave - 2.0
    z_top_b = z_eave + 9.5
    section(m, cx, cy, [(BASE, 2.3), (z_base, 2.2), (z_top_b, 2.0)], brick_dk, n_s)
    # Tall needle-like green-copper octagonal spire (z_top_b .. z_spire)
    section(m, cx, cy, [(z_top_b, 2.25), (z_top_b + 3.0, 1.75), (z_spire - 2.0, 0.16)], copper, n_s)
    m.beam((cx, cy, z_spire - 2.1), (cx, cy, z_spire), 0.12, gold, sides=4, end_width=0.04)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    stone = mats["stone"]
    tile = mats["tile"]
    copper = mats["copper"]
    gold = mats["gold"]
    dark = mats["dark"]

    eave = 29.0
    rise = 15.5  # ridge at 44.5 m (matches OSM way/423613034 h=45!)

    # --- 1. Monumental Hall Nave (x=-40.2..+2.5, y=-21.2..+20.2) ---
    m.block(-18.8, -0.5, BASE, 42.8, 41.4, -BASE + eave, brick)
    # Three parallel pitched red-tile roofs over central nave & flanking aisles
    add_gable_prism_x(m, -40.2, 53.8, 0.0, eave, 16.5, rise, tile)           # Central nave + choir ridge
    add_gable_prism_x(m, -39.8, 3.0, -14.2, eave - 0.5, 13.5, 11.0, tile)    # South nave aisle
    add_gable_prism_x(m, -39.8, 3.0, 13.8, eave - 0.5, 13.0, 11.0, tile)     # North nave aisle
    # West aisle brick gables flanking the massive west tower
    add_stepped_gable(m, -39.6, -14.2, eave - 0.5, 13.2, 1.2, 12.2, False, brick, brick_dk, lod)
    add_stepped_gable(m, -39.6, 13.8, eave - 0.5, 12.8, 1.2, 12.2, False, brick, brick_dk, lod)

    # --- 2. Colossal Triple-Aisle Hall Transept (x=+2.0..+38.8, y=-33.6..+33.6) ---
    m.block(20.4, 0.0, BASE, 36.8, 67.2, -BASE + eave, brick)
    # Three parallel transverse red-tile pitched roofs across the huge transept (stmarys_drone.jpg!)
    add_gable_prism_y(m, 20.4, -33.6, 33.6, eave, 16.5, rise, tile)          # Central transept ridge
    add_gable_prism_y(m, 7.5, -33.4, 33.4, eave - 0.5, 10.6, 9.5, tile)      # West transept aisle
    add_gable_prism_y(m, 33.2, -33.4, 26.5, eave - 0.5, 10.8, 9.5, tile)     # East transept aisle
    # Stepped Gothic brick gables on South (-Y=-33.5) and North (+Y=+33.5) transept fronts!
    for sy in (-1, 1):
        add_stepped_gable(m, 20.4, sy * 33.3, eave, 16.4, 1.4, rise + 1.8, True, brick, brick_dk, lod)
        add_stepped_gable(m, 7.5, sy * 33.0, eave - 0.5, 10.6, 1.2, 10.5, True, brick, brick_dk, lod)
        if sy < 0:
            add_stepped_gable(m, 33.2, -33.0, eave - 0.5, 10.6, 1.2, 10.5, True, brick, brick_dk, lod)

    # --- 3. Flat-Ended Hall Choir (x=+38.5..+54.2, y=-17.2..+17.8) ---
    m.block(46.2, 0.3, BASE, 15.8, 35.0, -BASE + eave, brick)
    # Flanking choir aisle roofs (central choir ridge already extended to x=+53.8)
    add_gable_prism_x(m, 38.0, 53.8, -11.6, eave - 0.5, 11.2, 10.0, tile)
    add_gable_prism_x(m, 38.0, 53.8, 12.2, eave - 0.5, 11.2, 10.0, tile)
    # Iconic triple stepped Gothic gables on the flat East Choir front (foreground of stmarys_drone.jpg!)
    add_stepped_gable(m, 53.8, 0.0, eave, 16.2, 1.4, rise + 2.0, False, brick, brick_dk, lod)
    add_stepped_gable(m, 53.8, -11.6, eave - 0.5, 11.2, 1.2, 11.0, False, brick, brick_dk, lod)
    add_stepped_gable(m, 53.8, 12.2, eave - 0.5, 11.2, 1.2, 11.0, False, brick, brick_dk, lod)

    # Tall soaring Gothic brick buttresses & lancet windows around the hall church
    if lod < 2:
        # East choir front huge triple lancet windows (stmarys_drone.jpg!)
        for wy, ww, wh in ((-11.5, 4.6, 20.0), (0.0, 6.2, 22.5), (11.5, 4.6, 20.0)):
            m.block(54.35, wy, 4.5, 0.35, ww, wh, dark)
        # Nave south & north flank buttresses & windows
        for bx in (-33.0, -25.0, -17.0, -9.0, -1.0):
            for sy in (-1, 1):
                yw = -21.2 if sy < 0 else 20.2
                m.block(bx, yw + sy * 0.6, BASE, 1.5, 1.8, -BASE + eave, brick_dk)
                if bx < -2.0:
                    m.block(bx + 4.0, yw + sy * 0.12, 5.5, 3.0, 0.3, 19.5, dark)
        # Transept south & north big lancet windows
        for sy in (-1, 1):
            for wx, ww in ((7.5, 3.8), (20.4, 5.4), (33.0, 3.8)):
                if sy > 0 and wx > 30:
                    continue
                m.block(wx, sy * 33.75, 5.0, ww, 0.35, 20.5, dark)

    # --- 4. FOREST OF SEVEN NEEDLE-LIKE GREEN-COPPER CORNER TURRET SPIRES + CROSSING FLECHE ---
    # Exact corner positions visible in stmarys_drone.jpg!
    for tx, ty, z_tip in [
        (53.8, -17.2, 59.5),   # SE choir corner turret
        (53.8, 17.6, 59.5),    # NE choir corner turret
        (38.6, -33.4, 60.5),   # SE transept corner turret
        (2.4, -33.4, 60.5),    # SW transept corner turret
        (2.4, 33.4, 60.5),     # NW transept corner turret
        (30.0, 32.8, 59.5),    # NE transept corner turret
        (-39.8, -21.2, 56.5),  # SW nave corner turret
    ]:
        add_copper_turret(m, tx, ty, eave, z_tip, brick_dk, copper, gold, lod)

    # Central slender crossing fleche (z = 43.0 .. 66.5 m)
    section(m, 20.4, 0.0, [(42.0, 2.1), (49.5, 1.8), (64.5, 0.14)], copper, (10, 8, 6)[lod])
    m.beam((20.4, 0.0, 64.3), (20.4, 0.0, 66.8), 0.12, gold, sides=4, end_width=0.04)

    # --- 5. COLOSSAL BLUNT WEST BELL TOWER (x=-50.4..-32.2, y=-9.7..+9.3, apex ~81 m!) ---
    tx, ty = -41.3, -0.2
    # Main monumental brick shaft (18.2 x 18.8 m, rising to z = 67.5 m)
    m.block(tx, ty, BASE, 18.2, 18.8, -BASE + 67.5, brick)
    # Massive stepped corner buttresses wrapping all 4 corners (matching OSM ways 423854748..763!)
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.block(tx + sx * 9.8, ty + sy * 7.2, BASE, 3.2, 3.2, -BASE + 51.0, brick_dk, top=(2.2, 2.2))
            m.block(tx + sx * 7.2, ty + sy * 10.0, BASE, 3.2, 3.2, -BASE + 51.0, brick_dk, top=(2.2, 2.2))
            # Upper corner buttress pilasters up to 67.5 m
            m.block(tx + sx * 8.9, ty + sy * 9.2, 50.0, 2.0, 2.0, 18.5, brick_dk)
    # Horizontal stone string-course bands dividing the tower stages
    for z_b in (32.0, 48.0, 66.5):
        m.block(tx, ty, z_b, 19.2, 19.8, 1.0, stone)
    # Iconic white-plastered Gothic pointed blind-arch panels on upper tower stages (stmarys_drone.jpg!)
    if lod < 2:
        for z0, h_n in ((34.5, 11.5), (50.5, 13.5)):
            for u in (-4.8, 0.0, 4.8):
                for dx, dy, wx, wy in (
                    (u, -9.48, 2.4, 0.22), (u, 9.48, 2.4, 0.22),
                    (-9.18, u, 0.22, 2.4), (9.18, u, 0.22, 2.4),
                ):
                    m.block(tx + dx, ty + dy, z0, wx, wy, h_n, stone)
                    m.block(tx + dx * 1.012, ty + dy * 1.012, z0 + 1.2,
                            wx * (0.58 if wx > 0.5 else 1.0),
                            wy * (0.58 if wy > 0.5 else 1.0), h_n - 2.4, dark)

    # Unmistakable twin-gabled red-tile saddle roof inside the brick gallery parapet (67.5 .. 80.5 m!)
    # Matches OSM ways 423613040 & 423613049 (h = 82 m twin ridges!)
    m.block(tx, ty, 67.5, 19.0, 19.6, 2.2, brick_dk)  # top brick parapet gallery
    add_gable_prism_x(m, tx - 8.4, tx + 8.4, ty - 4.3, 68.8, 8.4, 11.6, tile)
    add_gable_prism_x(m, tx - 8.4, tx + 8.4, ty + 4.3, 68.8, 8.4, 11.6, tile)
    # Twin brick gable walls closing the east & west faces of the saddle roof
    for sx in (-1, 1):
        for sy in (-4.3, 4.3):
            m.block(tx + sx * 8.4, ty + sy, 68.8, 0.9, 8.2, 11.8, brick, top=(0.9, 0.6))
    # Small central rooftop observation turret between the twin gables (apex 82.0 m)
    section(m, tx, ty, [(74.0, 1.4), (78.5, 1.1), (82.0, 0.14)], copper, (8, 6, 4)[lod])


if __name__ == "__main__":
    export("gdansk-st-marys", SIZE, build, grade=(0.0, 0.0))
