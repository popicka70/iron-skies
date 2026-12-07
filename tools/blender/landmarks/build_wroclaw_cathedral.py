"""Cathedral of St John the Baptist (Archikatedra sw. Jana Chrzciciela /
Breslauer Dom), Ostrów Tumski, Wroclaw (Breslau) (spec 0010 R16b,
poland-west-1944).

13th-14th c. monumental Brick Gothic cathedral on Ostrów Tumski (Cathedral
Island) in Wroclaw, with twin 98 m neo-Gothic western spires, twin 42.7 m blunt
eastern choir towers, and flanking Baroque domed chapels:
  - Twin 98 m West Towers (NW & SW) with heavy stepped corner buttresses,
    brick shafts (59 m), octagonal stone/brick upper belfry stages with corner
    pinnacles (71.5 m), and soaring verdigris-copper octagonal spires rising to
    98.0 m.
    Mid-1944 spire state: the tall neo-Gothic west spires were completed in
    1912 (north, Hugo Hartung) and 1926 (south, simplified by Joseph Ebers),
    standing intact at ~98 m in mid-1944 (before burning in April 1945 during
    the siege of Festung Breslau; restored to the pre-war 98 m conical/octagonal
    profile in 1991).
  - High Brick Gothic nave and choir (68.7 x 13.6 m, 24.1 m clerestory walls)
    with steep patinated verdigris-copper gabled roof (35.2 m), flanked by side
    aisles (18.2 m lean-to copper roofs) and rhythmic flying buttress piers.
  - Twin 42.7 m square Brick Gothic East Choir Towers flanking the east choir
    gable, capped by steep hipped green-copper roofs.
  - Flanking Baroque domed chapels at the east end (clearly shown in 1908 SE
    photo): SE St Elizabeth's Chapel (1680-1700, ribbed copper dome + lantern)
    and NE Elector's Chapel (Kurfurstenkapelle, Fischer von Erlach 1716-24,
    ribbed oval copper dome + lantern), plus the Gothic East Marian Chapel
    apse, South terracotta-roofed sacristy wing, and NW domed rotunda chapel.

Mid-1944 state: standing intact prior to the April 1945 siege destruction.
Plain architectural exterior only.

OSM anchor: way/483710219 in pinned dolnoslaskie-261201.osm.pbf; oriented
envelope 100.280 x 47.500 m, +X bearing 59.7374 deg (ENE toward east choir;
-X WSW twin 98 m west towers).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; 123.87 m MSL,
urban DSM span 122.19..126.98 m). -10.0 m brick footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (100.280, 47.500)
BASE = -10.0


def make_materials():
    return {
        # Rich Silesian Brick Gothic red brick (linear RGB avoids pink in Godot sun)
        "brick": material("WroclawDomBrick", (0.22, 0.078, 0.050), 0.91),
        "brick_dk": material("WroclawDomBrickDark", (0.145, 0.052, 0.034), 0.93),
        # Warm weathered sandstone trim, portals & Baroque chapel pilasters
        "stone": material("WroclawDomSandstone", (0.44, 0.39, 0.32), 0.88),
        "stucco": material("WroclawDomChapelStucco", (0.46, 0.37, 0.25), 0.88),
        # Verdigris green-copper roofs, twin 98 m spires & Baroque chapel domes
        "copper": material("WroclawDomCopper", (0.095, 0.28, 0.21), 0.48, metallic=0.36),
        "copper_dk": material("WroclawDomCopperDark", (0.070, 0.21, 0.16), 0.52, metallic=0.34),
        # Red clay tile on south sacristy wing (OSM way/417296460)
        "tile": material("WroclawDomSacristyTile", (0.31, 0.10, 0.050), 0.85),
        "gold": material("WroclawDomCrossGold", (0.76, 0.57, 0.15), 0.26, metallic=0.85),
        "dark": material("WroclawDomWindow", (0.025, 0.028, 0.036), 0.72),
    }


def add_gable_prism_x(m, x0, x1, cy, z0, w, rise, mat):
    hw = w / 2.0
    m.prism([(x0, cy - hw, z0), (x0, cy + hw, z0), (x0, cy, z0 + rise)],
            [(x1, cy - hw, z0), (x1, cy + hw, z0), (x1, cy, z0 + rise)], mat)


def add_lean_to_x(m, x0, x1, y_low, y_high, z_low, z_high, mat):
    """Pitched lean-to aisle roof sloping from (y_low, z_low) up to (y_high, z_high)."""
    # Preserve outward CCW winding regardless of whether y_low < y_high (south) or y_low > y_high (north)
    if y_low < y_high:
        pts0 = [(x0, y_low, z_low), (x0, y_high, z_low), (x0, y_high, z_high)]
        pts1 = [(x1, y_low, z_low), (x1, y_high, z_low), (x1, y_high, z_high)]
    else:
        pts0 = [(x0, y_high, z_low), (x0, y_low, z_low), (x0, y_high, z_high)]
        pts1 = [(x1, y_high, z_low), (x1, y_low, z_low), (x1, y_high, z_high)]
    m.prism(pts0, pts1, mat)


def add_west_tower(m, cx, cy, w, d, brick, brick_dk, stone, copper, gold, dark, lod, north=True):
    """98 m Brick Gothic west tower with heavy stepped corner buttresses & copper spire."""
    # Main square brick shaft rising in subtly stepped Gothic stages (BASE..59.5 m)
    m.block(cx, cy, BASE, w, d, -BASE + 36.0, brick)
    m.block(cx, cy, 36.0, w - 0.5, d - 0.5, 23.5, brick)
    # Stone horizontal stringcourses & top cornice
    for zs in (16.0, 29.0, 44.0, 58.8):
        m.block(cx, cy, zs, w + 0.35, d + 0.35, 0.75, stone)
    # Heavy projecting stepped Gothic corner buttresses (matching exact OSM cross-plan!)
    hw, hd = w * 0.5, d * 0.5
    for sx in (-1, 1):
        for sy in (-1, 1):
            # X-projecting buttress (west/east)
            m.block(cx + sx * (hw + 1.25), cy + sy * (hd - 1.3), BASE, 2.5, 2.4, -BASE + 36.0, brick_dk)
            m.block(cx + sx * (hw + 0.85), cy + sy * (hd - 1.3), 36.0, 1.7, 2.1, 22.5, brick_dk)
            # Y-projecting buttress (north/south outer side)
            if (north and sy > 0) or ((not north) and sy < 0):
                m.block(cx + sx * (hw - 1.3), cy + sy * (hd + 1.25), BASE, 2.4, 2.5, -BASE + 36.0, brick_dk)
                m.block(cx + sx * (hw - 1.3), cy + sy * (hd + 0.85), 36.0, 2.1, 1.7, 22.5, brick_dk)
    # Tall pointed Gothic lancet belfry windows on exposed faces
    if lod < 2:
        for z_w, h_w in ((18.5, 8.0), (32.0, 9.5), (46.5, 10.5)):
            m.block(cx - hw - 0.12, cy, z_w, 0.30, 2.5, h_w, dark)
            side_y = cy + (hd + 0.12 if north else -hd - 0.12)
            m.block(cx, side_y, z_w, 2.5, 0.30, h_w, dark)
            m.block(cx + hw + 0.12, cy, z_w, 0.30, 2.2, h_w, dark)
    # Upper transitional belfry stage: red brick shaft with sandstone cornice & 4 corner pinnacles (59.5..71.5 m)
    m.block(cx, cy, 59.5, w - 1.5, d - 1.5, 11.8, brick)
    m.block(cx, cy, 70.8, w - 1.0, d - 1.0, 1.0, stone)
    if lod < 2:
        # Sandstone Gothic gables / trim around the belfry collar
        if north:
            m.block(cx, cy, 65.0, w - 1.1, d - 1.1, 0.55, stone)
        for sx in (-1, 1):
            for sy in (-1, 1):
                px = cx + sx * (hw - 0.7)
                py = cy + sy * (hd - 0.7)
                m.block(px, py, 58.8, 1.75, 1.75, 13.5, brick_dk)
                m.block(px, py, 71.0, 1.9, 1.9, 1.3, stone)
                m.block(px, py, 72.3, 1.85, 1.85, 5.5, copper, top=(0.15, 0.15))
        # Belfry louvres
        for dx, dy, bw, bd in ((-w*0.43, 0, 0.28, 2.2), (w*0.43, 0, 0.28, 2.2),
                               (0, -d*0.43, 2.2, 0.28), (0, d*0.43, 2.2, 0.28)):
            m.block(cx + dx, cy + dy, 61.8, bw, bd, 7.2, dark)
    # Soaring verdigris-copper octagonal spire (71.5..95.5 m) + gilded cross finial to 98.0 m
    n_s = (12, 8, 6)[lod]
    r_base = min(w, d) * 0.44
    section(m, cx, cy, [
        (71.3, r_base),
        (74.5, r_base * 0.78),
        (82.0, r_base * 0.46),
        (90.0, r_base * 0.19),
        (95.2, 0.18),
    ], copper, n_s)
    m.beam((cx, cy, 95.0), (cx, cy, 98.0), 0.18, gold, sides=4, end_width=0.05)
    m.beam((cx, cy - 0.85, 97.1), (cx, cy + 0.85, 97.1), 0.14, gold, sides=4)


def add_baroque_chapel(m, cx, cy, w, d, z_wall, z_drum, z_dome, z_lantern,
                       stucco, stone, copper, gold, dark, lod):
    """Baroque domed east chapel (St Elizabeth's / Elector's Chapel, breslau_dom_prewar_se.jpg)."""
    m.block(cx, cy, BASE, w, d, -BASE + z_wall, stucco)
    m.block(cx, cy, z_wall - 0.8, w + 0.6, d + 0.6, 0.9, stone)
    # Low hipped transition roof under drum
    m.block(cx, cy, z_wall, w + 0.3, d + 0.3, 2.2, copper, top=(w * 0.72, d * 0.72))
    n_d = (14, 10, 6)[lod]
    r_drum = min(w, d) * 0.36
    # Drum with cornice
    section(m, cx, cy, [(z_wall + 1.5, r_drum), (z_drum, r_drum * 0.98)], stucco, n_d)
    section(m, cx, cy, [(z_drum - 0.4, r_drum * 1.07), (z_drum + 0.3, r_drum * 1.07)], stone, n_d)
    # Smooth Baroque ribbed green-copper dome
    h_dome = z_dome - z_drum
    section(m, cx, cy, [
        (z_drum + 0.2, r_drum * 1.02),
        (z_drum + h_dome * 0.30, r_drum * 0.95),
        (z_drum + h_dome * 0.62, r_drum * 0.72),
        (z_drum + h_dome * 0.86, r_drum * 0.38),
        (z_dome, r_drum * 0.24),
    ], copper, n_d)
    # Graceful Baroque lantern cupola + finial
    r_lan = r_drum * 0.24
    section(m, cx, cy, [(z_dome - 0.2, r_lan), (z_lantern - 2.6, r_lan * 0.95)], stone, 8)
    section(m, cx, cy, [(z_lantern - 2.6, r_lan * 1.15), (z_lantern - 0.8, 0.14)], copper, 8)
    m.beam((cx, cy, z_lantern - 0.9), (cx, cy, z_lantern), 0.10, gold, sides=4, end_width=0.04)
    if lod < 2:
        # Baroque sandstone pilasters & tall arched windows on exposed chapel flanks
        for s in (-0.38, -0.14, 0.14, 0.38):
            m.block(cx + w * 0.5 + 0.15, cy + s * d, 0.0, 0.35, 0.9, z_wall - 0.5, stone)
            sy_face = cy + (d * 0.5 + 0.15 if cy > 0 else -d * 0.5 - 0.15)
            m.block(cx + s * w, sy_face, 0.0, 0.9, 0.35, z_wall - 0.5, stone)
        m.block(cx + w * 0.5 + 0.14, cy, 4.2, 0.30, 3.4, 6.8, dark)
        m.block(cx, cy + (d * 0.5 + 0.14 if cy > 0 else -d * 0.5 - 0.14), 4.2, 3.4, 0.30, 6.8, dark)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    stone = mats["stone"]
    stucco = mats["stucco"]
    copper = mats["copper"]
    copper_dk = mats["copper_dk"]
    tile = mats["tile"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Main High Gothic Nave & Choir (way/387895577: x=-43.6..+25.1, y=-6.6..+7.0) ---
    eave_nave = 24.1
    rise_nave = 11.1  # ridge 35.2 m
    m.block(-9.25, 0.2, BASE, 68.7, 13.6, -BASE + eave_nave, brick)
    add_gable_prism_x(m, -43.6, 25.1, 0.2, eave_nave, 14.0, rise_nave, copper)
    # East choir brick gable (visible between the two east towers in breslau_dom_prewar_se.jpg!)
    m.prism([(24.4, -6.7, eave_nave), (24.4, 7.1, eave_nave), (24.4, 0.2, 35.8)],
            [(25.5, -6.7, eave_nave), (25.5, 7.1, eave_nave), (25.5, 0.2, 35.8)], brick)
    if lod < 2:
        # Giant Gothic east choir window & west facade window + gable + portal porch
        m.block(25.35, 0.2, 13.5, 0.35, 5.2, 11.5, dark)
        m.block(-45.3, 0.2, BASE, 3.6, 8.6, -BASE + 24.5, brick)
        m.prism([(-45.7, -4.1, 24.2), (-45.7, 4.5, 24.2), (-45.7, 0.2, 34.5)],
                [(-44.6, -4.1, 24.2), (-44.6, 4.5, 24.2), (-44.6, 0.2, 34.5)], brick)
        # Gothic west entrance porch (projecting to x=-47.2) with sandstone tracery gable
        m.block(-46.2, 0.2, BASE, 2.8, 7.6, -BASE + 9.5, stone)
        m.block(-47.4, 0.2, 0.0, 0.6, 4.2, 6.2, dark)
        m.block(-45.4, 0.2, 11.5, 0.35, 3.2, 8.5, dark)
        # Clerestory lancet windows along nave north & south flanks
        for wx in (-32, -25, -18, -11, -4, 3, 10, 17):
            m.block(wx, -6.72, 15.2, 1.8, 0.28, 6.8, dark)
            m.block(wx, 7.12, 15.2, 1.8, 0.28, 6.8, dark)

    # --- 2. Twin 98 m West Towers (mid-1944 Hartung 1912 / Ebers 1926 spires) ---
    # NW Tower: x=-46.4..-36.5, y=+4.6..+14.5
    add_west_tower(m, -41.45, 9.55, 9.9, 9.9, brick, brick_dk, stone, copper, gold, dark, lod, north=True)
    # SW Tower: x=-47.5..-37.9, y=-12.3..-3.3
    add_west_tower(m, -42.70, -7.80, 9.6, 9.0, brick, brick_dk, stone, copper, gold, dark, lod, north=False)

    # --- 3. Twin 42.7 m Blunt East Choir Towers (way/417305924 & way/417305947) ---
    for tx, ty, w, d in ((28.25, -9.15, 8.1, 8.7), (28.65, 8.80, 8.1, 8.8)):
        m.block(tx, ty, BASE, w, d, -BASE + 34.3, brick)
        m.block(tx, ty, 33.8, w + 0.4, d + 0.4, 0.65, stone)
        # Steep hipped copper roof (34.3..42.7 m, matching breslau_dom_prewar_se.jpg!)
        m.block(tx, ty, 34.3, w + 0.35, d + 0.35, 8.4, copper_dk, top=(0.55, 3.4))
        if lod < 2:
            m.block(tx + w * 0.5 + 0.1, ty, 20.0, 0.28, 2.0, 8.5, dark)

    # --- 4. Side Aisles & Flying Buttress Bays ---
    # South aisle (x=-37.9..+24.8, y=-16.0..-6.4)
    m.block(-6.55, -11.2, BASE, 62.7, 9.6, -BASE + 12.2, brick)
    add_lean_to_x(m, -37.9, 24.8, -16.1, -6.3, 12.2, 18.2, copper)
    # North aisle (x=-36.7..+25.6, y=+6.7..+17.0)
    m.block(-5.55, 11.85, BASE, 62.3, 10.3, -BASE + 12.2, brick)
    add_lean_to_x(m, -36.7, 25.6, 17.1, 6.6, 12.2, 18.2, copper)
    if lod < 2:
        # Projecting brick aisle buttresses along both flanks
        for bx in (-32.5, -27.8, -21.0, -14.5, -8.5, -2.5, 3.5, 9.5, 15.5, 21.0):
            m.block(bx, -16.2, BASE, 1.5, 1.4, -BASE + 12.8, brick_dk)
            m.block(bx, 17.1, BASE, 1.5, 1.4, -BASE + 12.8, brick_dk)

    # --- 5. South Sacristy / Chapter Wing (way/417296460: x=+9.6..+24.7, y=-23.5..-10.5) ---
    m.block(17.15, -17.0, BASE, 15.1, 13.0, -BASE + 19.8, brick)
    add_gable_prism_x(m, 9.6, 24.7, -17.0, 19.8, 13.2, 7.6, tile)

    # --- 6. Baroque East Chapels (prominently shown in breslau_dom_prewar_se.jpg!) ---
    # SE St Elizabeth's Chapel (x=+24.5..+44.2, y=-23.2..-7.5)
    add_baroque_chapel(m, 34.2, -15.4, 19.4, 15.4, 14.5, 19.8, 25.2, 30.2,
                       stucco, stone, copper, gold, dark, lod)
    # NE Elector's Chapel / Kurfurstenkapelle (x=+25.1..+43.2, y=+5.2..+23.4)
    add_baroque_chapel(m, 34.2, 14.3, 18.0, 18.0, 15.5, 20.8, 26.8, 32.2,
                       stucco, stone, copper, gold, dark, lod)

    # --- 7. East Axial Marian Chapel & Polygonal Apse (x=+24.8..+49.5, y=-5.4..+4.9) ---
    m.block(32.8, -0.25, BASE, 16.0, 10.3, -BASE + 12.8, brick)
    m.block(32.8, -0.25, 12.8, 16.2, 10.5, 7.2, copper, top=(5.5, 1.2))
    # Easternmost polygonal Lady Chapel apse (x=+40.5..+49.4, y=-3.8..+3.7)
    m.block(44.8, -0.05, BASE, 8.8, 7.5, -BASE + 11.4, brick)
    m.block(44.8, -0.05, 11.4, 9.0, 7.7, 6.4, copper, top=(2.8, 0.5))
    if lod < 2:
        for bx, by in ((49.3, -0.3), (48.7, -3.9), (48.7, 3.6)):
            m.block(bx, by, BASE, 1.4, 1.4, -BASE + 11.8, brick_dk)

    # --- 8. NW Domed Rotunda Chapel (way/485624070: x=-34.1..-24.9, y=+13.5..+22.6) ---
    n_c = (12, 8, 6)[lod]
    section(m, -29.5, 18.0, [(BASE, 4.8), (8.8, 4.7)], brick, n_c)
    section(m, -29.5, 18.0, [(8.7, 4.9), (10.5, 4.3), (12.2, 2.8), (13.3, 1.2)], copper, n_c)
    section(m, -29.5, 18.0, [(13.1, 1.4), (15.2, 1.35)], stone, 8)
    section(m, -29.5, 18.0, [(15.2, 1.5), (16.8, 0.15)], copper, 8)


if __name__ == "__main__":
    export("wroclaw-cathedral", SIZE, build)
