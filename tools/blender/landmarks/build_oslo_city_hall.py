"""Oslo City Hall (Oslo raadhus), Oslo (spec 0010 R15, denmark-norway-1944).

Arnstein Arneberg & Magnus Poulsson (1931-1950; foundation laid 1931, structural concrete
shell and twin towers topped out November 1936, exterior dark red oversized 'munkesten'
brickwork largely clad before construction halted during the 1940-45 German occupation;
officially inaugurated 15 May 1950).

Mid-1944 state: massive twin-towered dark red-brown brick exterior shell standing on
Pipervika — East Tower 66.0 m, West Tower 63.0 m, South Harbourfront Hall (Raadhushallen)
over grey-granite ground colonnade, and North Courtyard granite-colonnaded galleries —
WITHOUT the post-1945 / 1950 exterior ornaments (no 1950 astronomical clock on the west
tower, no 1950 Nic Schioell bronze St Hallvard relief on the south facade, no courtyard
fountain, no flags).

OSM anchor: way/24900009 ('Oslo raadhus') in the pinned Norway extract
(norway-261204.osm.pbf), 4,499.6 m2, oriented envelope 82.904 x 63.573 m, +X bearing
12.9967 deg (+X NNE North Courtyard / Fridtjof Nansens plass, -X SSW Pipervika harbour,
+Y WNW West Tower 63 m, -Y ESE East Tower 66 m).

Height source: scandes-south-1944 (50 m Copernicus GLO-30 mountain patch; centre = 13.49 m
MSL, ring = 6.32..19.73 m MSL — 13.55 m lower than europe-30m-tiles-1944!). Uses
ground_fit = "max_skirt" with flared dark Norwegian granite foundation plinths to -20.0 m.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (82.904, 63.573)
BASE = -20.0


def make_materials():
    return {
        # Hand-molded oversized dark red-brown Norwegian 'munkesten' brick (oslo_rh_1/2/3.jpg; noon-calibrated)
        "brick": material("OsloRhMunkesten", (0.125, 0.045, 0.030), 0.91),
        "brick_dark": material("OsloRhBrickDark", (0.09, 0.033, 0.022), 0.93),
        # Pale Norwegian grey granite colonnade piers, plinth & central north entrance slot
        "granite": material("OsloRhGranite", (0.30, 0.31, 0.32), 0.85),
        "granite_dark": material("OsloRhFoundation", (0.16, 0.17, 0.18), 0.92),
        "roof": material("OsloRhDarkRoof", (0.10, 0.11, 0.12), 0.80),
        "copper": material("OsloRhCopperTrim", (0.13, 0.26, 0.20), 0.50, metallic=0.32),
        "glass": material("OsloRhGlass", (0.04, 0.05, 0.07), 0.28),
        "frame": material("OsloRhFrame", (0.44, 0.44, 0.43), 0.78),
    }


def add_tower_windows(m, cx, cy, sx, sy, z_start, z_end, mats, lod):
    """Regular modernist grid of square recessed windows on the twin brick towers."""
    if lod == 2:
        return
    glass = mats["glass"]
    frame = mats["frame"]
    n_floors = 11 if lod == 0 else 6
    dz = (z_end - z_start) / n_floors
    # Long east/west-facing sides (+-Y) and narrow north/south-facing ends (+-X)
    nx_cols = 7 if lod == 0 else 4
    ny_cols = 3 if lod == 0 else 2
    for fl in range(n_floors):
        wz = z_start + fl * dz + 0.6
        wh = min(2.1, dz * 0.56)
        # +-Y faces (along sx)
        for sgn in (-1, 1):
            for c in range(nx_cols):
                wx = cx - sx * 0.42 + (c + 0.5) * (sx * 0.84 / nx_cols)
                wy = cy + sgn * (sy / 2.0 + 0.10)
                m.block(wx, wy, wz, 1.75, 0.24, wh, glass)
                if lod == 0:
                    m.block(wx, wy + sgn * 0.05, wz - 0.16, 1.85, 0.20, 0.18, frame)
        # +-X faces (along sy, sparser on top where vertical slit sits)
        for sgn in (-1, 1):
            for c in range(ny_cols):
                wy = cy - sy * 0.36 + (c + 0.5) * (sy * 0.72 / ny_cols)
                wx = cx + sgn * (sx / 2.0 + 0.10)
                m.block(wx, wy, wz, 0.24, 1.65, wh, glass)


def add_tower(m, cx, cy, sx, sy, height, mats, lod):
    """One of the iconic rectangular dark-brick Oslo City Hall towers (66 m East, 63 m West)."""
    brick = mats["brick"]
    bdark = mats["brick_dark"]
    granite = mats["granite"]
    gdark = mats["granite_dark"]
    roof = mats["roof"]
    glass = mats["glass"]

    # Flared dark granite foundation down to BASE
    m.block(cx, cy, BASE, sx + 1.2, sy + 1.2, -BASE - 5.0, gdark, top=(sx + 0.5, sy + 0.5))
    # Main monumental rectangular dark-brick shaft (starts at -5.0 m so Pipervika south side has no grey slab)
    m.block(cx, cy, -5.0, sx, sy, height + 3.8, brick)
    # Recessed top belfry / observation loggia band just below parapet (oslo_rh_2.jpg!)
    m.block(cx, cy, height - 1.2, sx + 0.3, sy + 0.3, 1.0, bdark)
    m.block(cx, cy, height - 0.2, sx - 0.8, sy - 0.8, 0.2, roof)
    # Signature vertical pale-granite sculptural vertical rib/slit on the north (+X) & south (-X) top centre
    m.block(cx + sx / 2.0 + 0.08, cy, height - 14.0, 0.65, 2.2, 13.0, granite)
    m.block(cx - sx / 2.0 - 0.08, cy, height - 14.0, 0.65, 2.2, 13.0, granite)
    if lod < 2:
        # Top belfry slit openings flanking the vertical rib (visible in oslo_rh_2.jpg!)
        for dy in (-4.4, 4.4):
            m.block(cx + sx / 2.0 + 0.12, cy + dy, height - 6.8, 0.30, 1.8, 4.5, glass)
            m.block(cx - sx / 2.0 - 0.12, cy + dy, height - 6.8, 0.30, 1.8, 4.5, glass)
    add_tower_windows(m, cx, cy, sx, sy, 14.0, height - 8.5, mats, lod)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    bdark = mats["brick_dark"]
    granite = mats["granite"]
    gdark = mats["granite_dark"]
    roof = mats["roof"]
    glass = mats["glass"]

    # =========================================================================
    # 1. SOUTH HARBOURFRONT HALL (Raadhushallen: x = -41.4..-11.0, y = -30.6..+30.6)
    #    Centre-grounded at 13.49 m MSL: south Pipervika plaza sits at z = -6.0 m (~7.5 m MSL),
    #    so the granite colonnade sits directly on the harbourfront steps with zero exposed podium!
    # =========================================================================
    # Low dark-granite harbour steps & buried foundation down to BASE = -20.0 m
    m.block(-26.2, 0.0, BASE, 31.8, 62.6, -BASE - 5.4, gdark, top=(31.2, 62.0))
    # Pale grey-granite harbourfront ground-floor colonnade (z = -5.4..+1.6 m, oslo_rh_1.jpg!)
    m.block(-25.2, 0.0, -5.4, 28.5, 59.6, 7.0, glass)
    # Perimeter grey granite piers along south (-X) and east/west (+-Y) ground colonnade
    n_p = 12 if lod == 0 else 6
    for i in range(n_p):
        py = -29.2 + i * (58.4 / max(1, n_p - 1))
        m.block(-40.8, py, -5.4, 1.4, 1.4, 7.0, granite)
    for sx_p in (-34.5, -28.0, -21.5, -15.0):
        m.block(sx_p, -30.0, -5.4, 1.4, 1.4, 7.0, granite)
        m.block(sx_p, 30.0, -5.4, 1.4, 1.4, 7.0, granite)
    # Bold projecting pale grey-granite entablature slab (z = +1.2..+3.2 m, oslo_rh_1.jpg!)
    m.block(-26.2, 0.0, 1.2, 31.0, 61.8, 2.0, granite)
    # Upper dark-brick banquet hall block (z = +3.2..+16.6 m)
    m.block(-26.2, 0.0, 3.2, 30.4, 61.2, 13.4, brick)
    # Gently pitched/hipped dark roof deck over Raadhushallen (z = +16.6..+19.0 m)
    m.block(-26.2, 0.0, 16.6, 29.8, 60.4, 2.4, roof, top=(24.0, 54.0))

    # Deep recessed banquet gallery loggia window row on South (-X) and +-Y facades (oslo_rh_1.jpg!)
    if lod < 2:
        n_w = 13 if lod == 0 else 7
        for i in range(n_w):
            wy = -27.5 + (i + 0.5) * (55.0 / n_w)
            m.block(-41.5, wy, 4.6, 0.40, 2.3, 4.4, glass)
            if lod == 0:
                # Brick piers framing the deep gallery openings
                m.block(-41.5, wy - 2.1, 4.4, 0.65, 0.75, 4.8, bdark)
        for sgn in (-1, 1):
            for wx in (-37.0, -31.5, -26.0, -20.5, -15.0):
                m.block(wx, sgn * 30.7, 4.6, 2.4, 0.35, 4.4, glass)

    # =========================================================================
    # 2. CENTRAL BLOCK BETWEEN THE TWO TOWERS (x = -11.5..+20.9, y = -15.8..+15.8, h = 23.5 m)
    # =========================================================================
    m.block(4.7, 0.0, BASE, 33.0, 32.4, -BASE - 4.0, gdark, top=(32.6, 32.0))
    m.block(4.7, 0.0, -4.0, 32.4, 31.6, 27.5, brick)
    m.block(4.7, 0.0, 23.5, 31.8, 30.8, 1.6, roof, top=(28.0, 26.0))
    # Signature vertical pale grey-granite central North Entrance slot & glass stairwell (oslo_rh_3.jpg!)
    m.block(20.9, 0.0, 2.0, 1.6, 8.6, 22.5, granite)
    m.block(21.5, 0.0, 2.5, 0.6, 5.4, 5.2, bdark)
    if lod < 2:
        m.block(21.6, 0.0, 9.0, 0.5, 5.6, 12.2, glass)
    # Note: 1950 astronomical clock & 1950 bronze St Hallvard relief intentionally omitted (mid-1944 state!)

    # =========================================================================
    # 3. TWIN MONUMENTAL BRICK TOWERS: EAST TOWER 66.0 m (-Y) & WEST TOWER 63.0 m (+Y)
    #    Heights measured from the south Pipervika plaza (-6.0 m -> peaks at +60.0 m / +57.0 m)
    # =========================================================================
    add_tower(m, 4.85, -23.8, 32.1, 16.0, 60.0, mats, lod)
    add_tower(m, 4.85, 23.8, 32.1, 16.0, 57.0, mats, lod)

    # =========================================================================
    # 4. NORTH COURTYARD GRANITE-COLONNADED GALLERIES (x = +20.9..+41.45, y = +-15.8..+-31.8)
    #    Raised to z = +3.5 m so the north Borggaarden colonnade sits flush on the uphill slope!
    # =========================================================================
    for sgn in (-1, 1):
        cy_g = sgn * 23.8
        m.block(31.2, cy_g, BASE, 21.2, 16.8, -BASE + 3.5, gdark, top=(20.8, 16.4))
        m.block(31.2, cy_g + sgn * 2.2, 3.5, 20.5, 11.4, 5.6, brick)
        for px in (23.2, 27.2, 31.2, 35.2, 39.2):
            m.block(px, sgn * 16.5, 3.5, 1.3, 1.3, 5.6, granite)
        m.block(31.2, cy_g, 9.1, 20.6, 16.0, 3.8, brick)
        m.block(31.2, cy_g, 12.9, 20.0, 15.2, 0.6, roof)


if __name__ == "__main__":
    export("oslo-city-hall", SIZE, build)
