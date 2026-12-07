"""Akershus Fortress (Akershus slott og festning), Oslo (spec 0010 R15, denmark-norway-1944).

Medieval royal stone fortress founded c.1299 by King Haakon V Magnusson on the Akersneset
headland overlooking Oslofjord, transformed into a Renaissance castle by King Christian IV
(1600s) and restored 1899-1940s: irregular courtyard quadrangle of medieval rubble-stone
and red-brick ranges (South Wing / Slottskirken, North Wing, Romerike Wing), steep black-
slate and red-tile roofs, Blataarn (Blue Tower, 38.5 m pale-lead/copper lantern spire),
North Wing / Romerike green-copper spire (37.0 m), Jomfrutaarnet (Virgin's Tower) and
Munketaarnet with red-tile pyramidal roofs, rising over battered grey-stone curtain
ramparts and dark Akersneset granite cliff footings.

Mid-1944 state: intact under German occupation (used as Wehrmacht headquarters and prison).
Plain architectural exterior only (no occupation flags or banners).

OSM anchor: relation/13931023 ('Akershus slott') in the pinned Norway extract
(norway-261204.osm.pbf), 2,194.9 m2 net footprint (2,801.1 m2 outer ring minus inner
courtyard), oriented envelope 118.110 x 54.168 m, +X bearing 330.7298 deg (+X NNW toward
Pipervika, -X SSE along headland, +Y WSW overlooking Oslofjord).

Height source: scandes-south-1944 (50 m Copernicus GLO-30 mountain patch layered over
europe-30m-tiles-1944; centre = 12.96 m MSL, ring = 8.99..17.34 m MSL, fjord shore at 0 m
80 m west). Uses ground_fit = "max_skirt" with flared battered stone ramparts & dark
bedrock cliff footings descending to -20.0 m.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (118.110, 54.168)
BASE = -20.0

# Simplified outer ring of relation/13931023 (Akershus slott) in local metres (CCW)
# Used for the battered stone curtain & bedrock cliff plinth hugging the exact castle edge.
CASTLE_RING = [
    (58.5, 25.5), (49.2, 27.0), (46.0, 18.5), (35.0, 9.0), (8.2, 20.6),
    (8.6, 26.8), (-30.4, 26.0), (-45.5, 8.8), (-58.0, 2.6), (-50.0, -7.6),
    (-39.2, -5.0), (-22.4, -10.3), (-9.4, -24.8), (-2.8, -26.4), (-12.4, -5.0),
    (4.8, -10.4), (25.1, -19.4), (35.5, -23.4), (44.9, 5.9), (52.3, 17.2),
]


def make_materials():
    return {
        # Medieval dark grey-brown Akershus fieldstone rubble masonry (akershus_1/2/3.jpg)
        "stone": material("AkershusRubble", (0.24, 0.22, 0.19), 0.92),
        "stone_warm": material("AkershusUpperStone", (0.31, 0.27, 0.21), 0.88),
        "brick": material("AkershusBrick", (0.23, 0.10, 0.075), 0.90),
        "cliff": material("AkershusCliffRock", (0.12, 0.12, 0.115), 0.96),
        "turf": material("AkershusTurfRim", (0.16, 0.21, 0.10), 0.96),
        "slate": material("AkershusBlackSlate", (0.085, 0.095, 0.11), 0.72),
        "tile": material("AkershusRedTile", (0.17, 0.055, 0.030), 0.82),
        "copper": material("AkershusVerdigris", (0.13, 0.30, 0.24), 0.48, metallic=0.34),
        "lead": material("AkershusLeadSpire", (0.26, 0.29, 0.30), 0.55, metallic=0.30),
        "glass": material("AkershusGlass", (0.04, 0.05, 0.07), 0.30),
    }


def add_rot_wing(m, p0, p1, width, z0, wall_h, roof_h, wall_mat, roof_mat,
                 plinth_mat, glass, lod, *, hip=0.82):
    """Build an oriented castle wing from p0 to p1 with pitched roof and side windows."""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 1.0:
        return
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    hw = width / 2.0

    def ring(z, hw_cur, ext=0.0):
        ax, ay = x0 - ux * ext, y0 - uy * ext
        bx, by = x1 + ux * ext, y1 + uy * ext
        return [
            (ax - nx * hw_cur, ay - ny * hw_cur, z),
            (bx - nx * hw_cur, by - ny * hw_cur, z),
            (bx + nx * hw_cur, by + ny * hw_cur, z),
            (ax + nx * hw_cur, ay + ny * hw_cur, z),
        ]

    # Flared battered stone basement down to BASE
    m.prism(ring(BASE, hw + 1.2, 0.8), ring(z0 + 3.0, hw + 0.35, 0.25), plinth_mat)
    # Main wall
    m.prism(ring(z0 + 3.0, hw, 0.1), ring(z0 + wall_h, hw, 0.1), wall_mat)
    # Pitched roof (slate or red clay tile)
    m.prism(ring(z0 + wall_h, hw + 0.45, 0.25),
            ring(z0 + wall_h + roof_h, 0.55, -L * (1.0 - hip) * 0.5), roof_mat)

    if lod < 2 and L >= 7.0:
        nwin = max(2, int(L / (5.2 if lod == 0 else 8.5)))
        for side in (-1, 1):
            for i in range(nwin):
                t = (i + 0.5) / nwin
                wx = x0 + dx * t + side * nx * (hw + 0.14)
                wy = y0 + dy * t + side * ny * (hw + 0.14)
                for wz0, wh in ((z0 + 5.2, 2.8), (z0 + 9.8, 2.6)):
                    if wz0 + wh < z0 + wall_h - 0.8:
                        pl = [
                            (wx - ux * 0.85 - side * nx * 0.08, wy - uy * 0.85 - side * ny * 0.08, wz0),
                            (wx + ux * 0.85 - side * nx * 0.08, wy + uy * 0.85 - side * ny * 0.08, wz0),
                            (wx + ux * 0.85 + side * nx * 0.12, wy + uy * 0.85 + side * ny * 0.12, wz0),
                            (wx - ux * 0.85 + side * nx * 0.12, wy - uy * 0.85 + side * ny * 0.12, wz0),
                        ]
                        m.prism(pl, [(px, py, wz0 + wh) for px, py, _ in pl], glass)


def add_spired_tower(m, tx, ty, w, z_wall, h_total, shaft_mat, spire_mat, glass, lod, *, lantern=True):
    """Renaissance castle stair tower with lantern & steep spire (Blaataarn / Romerike)."""
    m.block(tx, ty, BASE, w + 1.2, w + 1.2, -BASE + 4.0, shaft_mat, top=(w + 0.3, w + 0.3))
    m.block(tx, ty, 4.0, w, w, z_wall - 4.0, shaft_mat)
    # Flared pyramidal base into octagonal lantern & slender spire
    n_s = (12, 8, 6)[lod]
    if lantern:
        m.block(tx, ty, z_wall, w + 0.6, w + 0.6, 3.6, spire_mat, top=(w * 0.62, w * 0.62))
        z1 = z_wall + 3.6
        section(m, tx, ty, [(z1, w * 0.34), (z1 + 4.4, w * 0.32)], glass, n_s)
        for k in range(6 if lod == 0 else 4):
            a = math.tau * k / (6 if lod == 0 else 4)
            m.beam((tx + w * 0.36 * math.cos(a), ty + w * 0.36 * math.sin(a), z1),
                   (tx + w * 0.34 * math.cos(a), ty + w * 0.34 * math.sin(a), z1 + 4.4),
                   0.38, spire_mat, sides=4)
        z2 = z1 + 4.4
        section(m, tx, ty, [(z2, w * 0.42), (z2 + 1.4, w * 0.36), (h_total - 1.0, 0.16)],
                spire_mat, n_s)
    else:
        m.block(tx, ty, z_wall, w + 0.6, w + 0.6, 3.2, spire_mat, top=(w * 0.50, w * 0.50))
        section(m, tx, ty, [(z_wall + 3.2, w * 0.32), (h_total - 1.0, 0.14)], spire_mat, n_s)
    m.beam((tx, ty, h_total - 1.2), (tx, ty, h_total), 0.14, spire_mat, sides=4)


def add_pyramidal_tower(m, tx, ty, w, z_wall, roof_h, wall_mat, roof_mat, glass, lod):
    """Medieval square stone tower with steep red-tile pyramidal roof (Jomfrutaarnet / Munketaarnet)."""
    m.block(tx, ty, BASE, w + 1.4, w + 1.4, -BASE + 4.0, wall_mat, top=(w + 0.4, w + 0.4))
    m.block(tx, ty, 4.0, w, w, z_wall - 4.0, wall_mat)
    m.block(tx, ty, z_wall, w + 0.8, w + 0.8, roof_h, roof_mat, top=(0.5, 0.5))
    if lod < 2:
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            m.block(tx + dx * (w / 2 + 0.12), ty + dy * (w / 2 + 0.12), z_wall - 4.5,
                    0.24 if dx else 1.2, 0.24 if dy else 1.2, 2.2, glass)


def build(m, lod):
    mats = make_materials()
    stone = mats["stone"]
    swarm = mats["stone_warm"]
    brick = mats["brick"]
    cliff = mats["cliff"]
    turf = mats["turf"]
    slate = mats["slate"]
    tile = mats["tile"]
    copper = mats["copper"]
    lead = mats["lead"]
    glass = mats["glass"]

    # =========================================================================
    # 1. CLEAN BATTERED AKERSNESET ROCK CLIFF & STONE CURTAIN SKIRT (no concave shards)
    # =========================================================================
    for p0, p1 in zip(CASTLE_RING, CASTLE_RING[1:] + CASTLE_RING[:1]):
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        L = math.hypot(dx, dy)
        if L < 1.0:
            continue
        nx, ny = dy / L, -dx / L
        mx, my = (p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5
        if nx * mx + ny * my < 0:
            nx, ny = -nx, -ny
        c_low = [
            (p0[0] - nx * 0.8, p0[1] - ny * 0.8, BASE),
            (p1[0] - nx * 0.8, p1[1] - ny * 0.8, BASE),
            (p1[0] + nx * 1.6, p1[1] + ny * 1.6, BASE),
            (p0[0] + nx * 1.6, p0[1] + ny * 1.6, BASE),
        ]
        c_mid = [
            (p0[0] - nx * 0.6, p0[1] - ny * 0.6, -4.0),
            (p1[0] - nx * 0.6, p1[1] - ny * 0.6, -4.0),
            (p1[0] + nx * 0.9, p1[1] + ny * 0.9, -4.0),
            (p0[0] + nx * 0.9, p0[1] + ny * 0.9, -4.0),
        ]
        c_top = [
            (p0[0] - nx * 0.4, p0[1] - ny * 0.4, 2.0),
            (p1[0] - nx * 0.4, p1[1] - ny * 0.4, 2.0),
            (p1[0] + nx * 0.5, p1[1] + ny * 0.5, 2.0),
            (p0[0] + nx * 0.5, p0[1] + ny * 0.5, 2.0),
        ]
        m.prism(c_low, c_mid, cliff)
        m.prism(c_mid, c_top, stone)

    # Courtyard paved floor slab at z = 0.0 (keeps headland solid beneath courtyard)
    m.block(5.0, 2.0, -4.0, 54.0, 28.0, 4.1, stone)

    # =========================================================================
    # 2. MAIN MEDIEVAL & RENAISSANCE CASTLE RANGES AROUND THE COURTYARD
    # =========================================================================
    # 2a. West / Fjord-Facing South Wing (Sydfloeyen + Castle Church Slottskirken, x=-30..+8, y=+15..+25)
    add_rot_wing(m, (-28.5, 19.2), (8.2, 20.5), 11.8, 0.0, 16.5, 8.2,
                 swarm, slate, stone, glass, lod, hip=0.78)
    # 2b. South-West Entrance & Bastion Wing connecting to Jomfrutaarnet (x=-48..-22, y=+2..+18)
    add_rot_wing(m, (-47.0, 1.5), (-26.0, 16.5), 11.5, 0.0, 13.8, 6.2,
                 stone, tile, stone, glass, lod, hip=0.80)
    # 2c. South-East Curtain / Lower Wall Wing (x=-38..+4, y=-14..-4)
    add_rot_wing(m, (-41.0, -2.5), (-14.0, -9.5), 9.5, 0.0, 11.5, 4.8,
                 brick, tile, stone, glass, lod, hip=0.85)
    # 2d. East / Festningsplassen Wing (x=-10..+36, y=-22..-8)
    add_rot_wing(m, (-8.5, -18.5), (32.5, -16.5), 10.6, 0.0, 14.2, 6.8,
                 brick, tile, stone, glass, lod, hip=0.82)
    # 2e. North Wing (Nordfloeyen — grand medieval/Renaissance royal hall, x=+26..+44, y=-20..+14)
    add_rot_wing(m, (33.0, -19.5), (42.5, 10.5), 12.2, 0.0, 16.2, 7.8,
                 brick, slate, stone, glass, lod, hip=0.82)
    # 2f. North-West Wing (Romeriksfloeyen + bastion return, x=+8..+54, y=+10..+24)
    add_rot_wing(m, (8.0, 18.0), (41.0, 11.0), 11.2, 0.0, 15.0, 6.8,
                 swarm, slate, stone, glass, lod, hip=0.84)
    # Northern bastion spur matching pt[0..4] (x=42..58, y=14..26)
    add_rot_wing(m, (42.0, 13.0), (54.5, 22.8), 11.0, 0.0, 11.8, 4.6,
                 stone, tile, stone, glass, lod, hip=0.80)

    # =========================================================================
    # 3. ICONIC AKERSHUS TOWERS & SPIRES (matching akershus_3.jpg!)
    # =========================================================================
    # 3a. Blaataarn (Blue Tower — 41.5 m pale lead-copper lantern spire on West/NW flank)
    add_spired_tower(m, 6.5, 22.0, 8.6, 21.0, 41.5, swarm, lead, glass, lod, lantern=True)

    # 3b. Romerike / North Wing Spire (37.5 m slender verdigris-green copper spire, akershus_3.jpg right!)
    add_spired_tower(m, 33.0, -14.5, 7.6, 21.0, 37.5, brick, copper, glass, lod, lantern=False)

    # 3c. Jomfrutaarnet (Virgin's Tower — medieval square stone gate tower with red-tile pyramid, far left akershus_3.jpg)
    add_pyramidal_tower(m, -48.5, -1.5, 10.6, 15.8, 6.2, stone, tile, glass, lod)

    # 3d. Knutstaarnet / Munketaarnet (heavy medieval corner bastion towers)
    add_pyramidal_tower(m, -8.0, -21.5, 9.2, 16.2, 5.4, stone, tile, glass, lod)
    add_pyramidal_tower(m, 53.0, 22.0, 9.6, 14.5, 5.2, stone, tile, glass, lod)

    # 3e. Low outer coastal bastion parapet + grassy turf rim snug along fjord slope (+Y)
    m.block(-2.0, 26.2, BASE, 62.0, 5.4, -BASE - 1.0, cliff, top=(58.0, 4.2))
    m.block(-2.0, 26.2, -1.0, 58.0, 4.2, 3.2, stone, top=(56.0, 3.5))
    m.block(-2.0, 26.2, 2.2, 56.0, 3.5, 1.1, turf, top=(54.0, 2.2))


if __name__ == "__main__":
    export("akershus-fortress", SIZE, build)
