"""Wawel Royal Castle, Krakow (spec 0010 R16b, poland-west-1944).

Renaissance royal residence rebuilt 1504-1536 under King Sigismund I the Old
(Francesco Fiorentino, Bartolomeo Berrecci, Benedykt of Sandomierz) around the
three-tier arcaded courtyard (Dziedziniec Arkadowy), with Gothic/Baroque corner
towers (Kurza Stopka, Danish Tower, Sigismund III Tower, Sobieski Tower,
Jordanka Tower) and the 15th-century red-brick Baszta Senatorska (39 m).

Mid-1944 state: standing intact (seat of the German General Government; plain
architectural exterior only, no occupation flags, banners or insignia).

OSM anchor: relation/2270819 ('Zamek Krolewski na Wawelu') in pinned
malopolskie-261201.osm.pbf; oriented envelope 135.255 x 135.932 m, +X bearing
73.9514 deg (ENE), +Y bearing 343.95 deg (NNW). Includes abutting Baszta
Senatorska (way/85151348, suppressed via precincts.tres).

Height source: flat europe-1944 uses carpathians-west-1944 (50 m Copernicus
GLO-30 mountain patch; centre 225.05 m, range 212.92..232.33 m MSL, 19.42 m
hill relief). Uses ground_fit = "max_skirt" with -26.0 m battered brick/stone
hill retaining walls so all wings sit level on the Wawel crest without burial
or downhill floating.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (135.255, 135.932)
BASE = -26.0

# Simplified exterior contour of relation/2270819 in local metres (CCW) for
# the battered Wawel hill retaining-wall skirt and courtyard datum.
OUTER_RING = [
    (-67.4, -3.8), (-61.1, -16.4), (-41.0, -6.3), (-21.2, -43.5),
    (-39.9, -56.0), (-32.0, -67.9), (-10.5, -53.4), (5.8, -44.1),
    (17.8, -40.2), (17.2, -36.5), (39.0, -28.1), (39.5, -32.6),
    (58.4, -31.0), (56.2, -13.7), (62.3, -6.2), (57.3, -3.0),
    (51.4, 30.8), (67.1, 34.1), (60.1, 50.7), (67.4, 64.0),
    (55.4, 67.9), (47.0, 65.7), (46.9, 60.0), (-33.3, 60.4),
    (-35.7, 67.9), (-44.1, 65.0), (-42.7, 58.9), (-35.2, 57.7),
    (-31.5, 21.6), (-51.3, 17.5), (-47.7, 6.8),
]


def make_materials():
    return {
        "stucco": material("WawelBuffStucco", (0.415, 0.335, 0.232), 0.90),
        "stucco_alt": material("WawelWarmCream", (0.425, 0.360, 0.268), 0.90),
        "stone": material("WawelLimestone", (0.36, 0.34, 0.29), 0.92),
        "stone_dark": material("WawelWeatheredStone", (0.24, 0.22, 0.19), 0.94),
        "brick": material("WawelRedBrick", (0.17, 0.056, 0.036), 0.92),
        "tile": material("WawelClayTile", (0.22, 0.065, 0.032), 0.85),
        "slate": material("WawelDarkSlate", (0.11, 0.12, 0.13), 0.78),
        "copper": material("WawelPatinaCopper", (0.09, 0.26, 0.20), 0.50, metallic=0.35),
        "gold": material("WawelFinialGold", (0.72, 0.54, 0.16), 0.30, metallic=0.82),
        "paving": material("WawelCourtyardStone", (0.26, 0.23, 0.19), 0.94),
        "dark": material("WawelShadowWindow", (0.03, 0.035, 0.045), 0.78),
        "wood": material("WawelTimberGallery", (0.16, 0.10, 0.06), 0.94),
        "wood_dark": material("WawelWeatheredTimber", (0.09, 0.055, 0.035), 0.96),
    }


def add_rot_box(m, cx, cy, z0, length, width, h, yaw_rad, mat, *, top_scale=(1.0, 1.0)):
    ca, sa = math.cos(yaw_rad), math.sin(yaw_rad)
    hl, hw = length / 2.0, width / 2.0
    tl, tw = hl * top_scale[0], hw * top_scale[1]
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    low = [(cx + ca * dx * hl - sa * dy * hw, cy + sa * dx * hl + ca * dy * hw, z0)
           for dx, dy in corners]
    high = [(cx + ca * dx * tl - sa * dy * tw, cy + sa * dx * tl + ca * dy * tw, z0 + h)
            for dx, dy in corners]
    m.prism(low, high, mat)


def add_gable_roof(m, cx, cy, z0, length, width, rise, yaw_rad, mat, *, hip_frac=0.82):
    """Pitched hipped/gabled roof oriented along yaw_rad (length along local X)."""
    add_rot_box(m, cx, cy, z0, length, width, rise, yaw_rad, mat,
                top_scale=(hip_frac, 0.03))


def add_baroque_dome(m, cx, cy, z0, r, h, mat, gold_mat, lod):
    """Smooth verdigris-copper Baroque bell/ogee tower helmet (zero faceting)."""
    n_s = (16, 12, 8)[lod]
    pts = [
        (0.00, 1.00), (0.14, 1.04), (0.28, 0.88), (0.42, 0.62),
        (0.55, 0.68), (0.68, 0.48), (0.80, 0.28), (0.92, 0.14), (1.00, 0.04),
    ]
    levels = [(z0 + t * h, r * rr) for t, rr in pts]
    verts = []
    for zz, rr in levels:
        for i in range(n_s):
            a = math.tau * i / n_s
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(levels) - 1):
        for i in range(n_s):
            j = (i + 1) % n_s
            faces.append((k * n_s + i, k * n_s + j,
                          (k + 1) * n_s + j, (k + 1) * n_s + i))
    top_s = (len(levels) - 1) * n_s
    faces.append(tuple(range(top_s, top_s + n_s)))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)
    m.beam((cx, cy, z0 + h - 0.1), (cx, cy, z0 + h + 2.4), 0.16, gold_mat, sides=6, end_width=0.05)


def add_window_grid(m, x0, y0, x1, y1, nx_out, ny_out, z_levels, count, w, h, dark, lod,
                    stone=None):
    if lod >= 2:
        return
    dx, dy = x1 - x0, y1 - y0
    seg_len = math.hypot(dx, dy)
    if seg_len < 1e-3:
        return
    yaw = math.atan2(dy, dx)
    for i in range(count):
        f = (i + 0.5) / count
        px = x0 + dx * f + nx_out * 0.16
        py = y0 + dy * f + ny_out * 0.16
        for z in z_levels:
            add_rot_box(m, px, py, z, w, 0.28, h, yaw, dark)
            if stone is not None and lod == 0:
                # Stone surround: jambs, sill and mullion.
                for s in (-1, 1):
                    add_rot_box(m, px + (dx / seg_len) * s * (w * 0.5 + 0.13),
                                py + (dy / seg_len) * s * (w * 0.5 + 0.13),
                                z - 0.18, 0.28, 0.38, h + 0.42, yaw, stone)
                add_rot_box(m, px, py, z - 0.42, w + 0.62, 0.44, 0.30, yaw, stone)
                if w > 1.5:
                    add_rot_box(m, px, py, z, 0.13, 0.36, h - 0.08, yaw, stone)


def add_courtyard_arcade(m, x0, y0, x1, y1, nx_in, ny_in, bays, stone, dark, lod):
    """Three-tier Renaissance Italianate arcaded gallery facing Dziedziniec Arkadowy."""
    dx, dy = x1 - x0, y1 - y0
    seg_len = math.hypot(dx, dy)
    tx, ty = dx / seg_len, dy / seg_len
    # Recessed gallery shadow backing (3 storeys: 0..4.5, 4.8..9.6, 10.0..16.2)
    # Use thin solid boxes so they are never backface-culled from any courtyard angle.
    yaw = math.atan2(dy, dx)
    for z0, z1 in ((0.4, 4.4), (5.2, 9.4), (10.4, 15.8)):
        cx = (x0 + x1) / 2.0 + nx_in * 0.22
        cy = (y0 + y1) / 2.0 + ny_in * 0.22
        add_rot_box(m, cx, cy, z0, seg_len, 0.28, z1 - z0, yaw, dark)
    # Stone balustrades / string courses between arcade tiers
    for zc, hh in ((4.4, 0.85), (9.4, 0.95), (15.8, 0.80)):
        cx = (x0 + x1) / 2.0 + nx_in * 0.45
        cy = (y0 + y1) / 2.0 + ny_in * 0.45
        add_rot_box(m, cx, cy, zc, seg_len, 0.65, hh, math.atan2(dy, dx), stone)
    # Slender stone arcade columns on all 3 tiers
    if lod < 2:
        step = 1 if lod == 0 else 2
        for i in range(0, bays + 1, step):
            f = i / bays
            px = x0 + dx * f + nx_in * 0.55
            py = y0 + dy * f + ny_in * 0.55
            m.beam((px, py, 0.0), (px, py, 4.5), 0.46, stone, sides=6)
            m.beam((px, py, 5.2), (px, py, 9.5), 0.42, stone, sides=6)
            m.beam((px, py, 10.3), (px, py, 16.0), 0.34, stone, sides=6)
            if lod == 0:
                for zc, hh, ww in ((0.35, 0.30, 0.70), (3.95, 0.35, 0.66),
                                   (5.15, 0.28, 0.66), (9.05, 0.35, 0.62),
                                   (10.25, 0.26, 0.58), (15.55, 0.35, 0.54)):
                    add_rot_box(m, px, py, zc, ww, ww, hh, yaw, stone)
        # Round arch heads springing between the columns (Tuscan, Ionic, Corinthian).
        for tier, (z_s, rad_scale) in enumerate(((3.9, 1.0), (8.95, 1.0), (15.3, 0.9))):
            for i in range(bays):
                f0 = i / bays
                f1 = (i + 1) / bays
                ax = x0 + dx * f0 + nx_in * 0.55
                ay = y0 + dy * f0 + ny_in * 0.55
                bx = x0 + dx * f1 + nx_in * 0.55
                by = y0 + dy * f1 + ny_in * 0.55
                mx, my = 0.5 * (ax + bx), 0.5 * (ay + by)
                r = 0.5 * math.hypot(bx - ax, by - ay) * rad_scale
                prev = (ax, ay, z_s)
                for k in range(1, 4):
                    a = math.pi * k / 3
                    nx2, ny2 = mx + (ax - mx) * math.cos(a), my + (ay - my) * math.cos(a)
                    pt = (nx2, ny2, z_s + r * math.sin(a))
                    m.beam(prev, pt, 0.30 if tier else 0.34, stone, depth=0.42, sides=4)
                    prev = pt
        # Attic balustrade above the top arcade.
        if lod == 0:
            n_bal = max(6, int(seg_len / 1.0))
            for i in range(n_bal):
                f = (i + 0.5) / n_bal
                px = x0 + dx * f + nx_in * 0.62
                py = y0 + dy * f + ny_in * 0.62
                add_rot_box(m, px, py, 16.6, 0.26, 0.26, 0.85, yaw, stone)
            cx = (x0 + x1) / 2.0 + nx_in * 0.62
            cy = (y0 + y1) / 2.0 + ny_in * 0.62
            add_rot_box(m, cx, cy, 17.4, seg_len, 0.34, 0.28, yaw, stone)


def add_chimney_row(m, x0, y0, x1, y1, z0, z1, count, stone, lod):
    if lod >= 2:
        return
    for i in range(count):
        f = (i + 0.5) / count
        cx = x0 + (x1 - x0) * f
        cy = y0 + (y1 - y0) * f
        m.block(cx, cy, z0, 1.35, 1.35, z1 - z0, stone)
        m.block(cx, cy, z1, 1.75, 1.75, 0.45, stone)


def build(m, lod):
    mats = make_materials()
    stucco = mats["stucco"]
    cream = mats["stucco_alt"]
    stone = mats["stone"]
    stone_dk = mats["stone_dark"]
    brick = mats["brick"]
    tile = mats["tile"]
    slate = mats["slate"]
    copper = mats["copper"]
    gold = mats["gold"]
    paving = mats["paving"]
    dark = mats["dark"]
    wood = mats["wood"]
    wood_dark = mats["wood_dark"]

    # --- 1. Hill Retaining-Wall Skirt & Paved Courtyard Datum ---
    # Extrude the exterior ring slightly flared outward (1.018 at grade -> 1.038 at BASE)
    # so battered limestone/brick hill retaining walls completely enclose BuildLandmarkSkirt
    # without any dark earth curtain poking through on the downhill south flank.
    n_r = len(OUTER_RING)
    bot_v = [(x * 1.038, y * 1.038, BASE) for x, y in OUTER_RING]
    mid_v = [(x * 1.022, y * 1.022, -3.5) for x, y in OUTER_RING]
    top_v = [(x * 1.018, y * 1.018, 0.12) for x, y in OUTER_RING]
    m.add(bot_v + mid_v, [
        (i, (i + 1) % n_r, n_r + (i + 1) % n_r, n_r + i) for i in range(n_r)
    ] + [tuple(reversed(range(n_r)))], brick)
    m.add(mid_v + top_v, [
        (i, (i + 1) % n_r, n_r + (i + 1) % n_r, n_r + i) for i in range(n_r)
    ], stone)
    if lod < 2:
        # Weathered battering buttresses and a stone cordon along the hill ramparts.
        for k in range(0, n_r, 3):
            bx, by = OUTER_RING[k]
            m.block(bx * 1.03, by * 1.03, BASE, 3.2, 3.2, -BASE + 1.1, brick,
                    top=(2.3, 2.3))
            m.block(bx * 1.03, by * 1.03, 0.85, 2.4, 2.4, 0.55, stone_dk)
        cord = [(x * 1.026, y * 1.026) for x, y in OUTER_RING]
        m.prism([(x, y, -3.7) for x, y in cord], [(x, y, -3.0) for x, y in cord], stone)
    # Courtyard stone paving slab covering Dziedziniec Arkadowy (-22..+39, -33..+45)
    m.block(9.5, 6.5, -1.2, 66.0, 82.0, 1.30, paving)

    # --- 2. North Renaissance Palace Wing (x=-34..+53, y=+44..+61) ---
    # 3-storey royal wing, eaves 17.0 m, steep terracotta hipped roof to 26.2 m
    m.block(9.5, 52.5, -3.5, 86.0, 16.5, 20.5, stucco)
    m.block(9.5, 52.5, 16.7, 87.2, 17.5, 0.8, stone)
    add_gable_roof(m, 9.5, 52.5, 17.5, 87.6, 17.8, 8.7, 0.0, tile, hip_frac=0.84)
    add_window_grid(m, -30.0, 60.8, 46.0, 60.8, 0.0, 1.0, (3.2, 8.2, 13.0), 15, 1.8, 2.6, dark, lod, stone)
    add_courtyard_arcade(m, -21.0, 44.3, 33.0, 44.3, 0.0, -1.0, 12, stone, dark, lod)
    add_chimney_row(m, -22.0, 52.5, 42.0, 52.5, 24.5, 28.4, 6, stone, lod)

    # --- 3. East Royal Apartments Wing (x=+36..+56, y=-31..+45, slight angle) ---
    eyaw = math.atan2(44.0 - (-29.5), 42.5 - 48.0)  # ~94.3 deg (almost +Y)
    add_rot_box(m, 45.2, 8.5, -3.5, 76.0, 17.5, 21.0, eyaw, stucco)
    add_rot_box(m, 45.2, 8.5, 17.2, 77.2, 18.4, 0.8, eyaw, stone)
    add_gable_roof(m, 45.2, 8.5, 18.0, 77.6, 18.6, 8.8, eyaw, tile, hip_frac=0.86)
    add_window_grid(m, 56.5, -24.0, 51.8, 36.0, 1.0, 0.0, (3.4, 8.4, 13.2), 13, 1.8, 2.7, dark, lod, stone)
    add_courtyard_arcade(m, 38.6, -22.5, 32.8, 42.5, -1.0, 0.0, 14, stone, dark, lod)
    add_chimney_row(m, 47.0, -18.0, 43.2, 34.0, 25.0, 29.0, 5, stone, lod)

    # --- 4. West Renaissance Wing (x=-34..-18, y=+12..+60) ---
    wyaw = math.atan2(58.0 - 12.0, -28.0 - (-24.5))
    add_rot_box(m, -26.4, 36.0, -3.5, 48.5, 15.0, 19.5, wyaw, cream)
    add_rot_box(m, -26.4, 36.0, 15.7, 49.4, 15.8, 0.75, wyaw, stone)
    add_gable_roof(m, -26.4, 36.0, 16.4, 49.8, 16.2, 7.8, wyaw, tile, hip_frac=0.82)
    add_window_grid(m, -31.8, 22.0, -34.8, 55.0, -1.0, 0.0, (3.0, 7.6, 12.2), 8, 1.7, 2.4, dark, lod, stone)
    add_courtyard_arcade(m, -19.6, 17.5, -21.8, 44.5, 1.0, 0.0, 7, stone, dark, lod)
    add_chimney_row(m, -25.2, 22.0, -27.4, 50.0, 22.8, 26.2, 3, stone, lod)

    # --- 5. SW Outer Entrance & Administrative Wings (x=-67..-16, y=-44..+20) ---
    # Angled SW range facing the outer Wawel courtyard (foreground of wawel_vistula.jpg)
    sw_yaw = math.atan2(-2.0 - (-41.5), -34.0 - (-14.0))
    add_rot_box(m, -23.5, -17.5, -3.5, 58.0, 16.5, 16.5, sw_yaw, cream)
    add_rot_box(m, -23.5, -17.5, 12.7, 59.0, 17.2, 0.7, sw_yaw, stone)
    add_gable_roof(m, -23.5, -17.5, 13.4, 59.2, 17.4, 6.8, sw_yaw, tile, hip_frac=0.80)
    # West projecting pavilion toward Wawel Cathedral (x=-66..-32, y=-15..+18)
    wp_yaw = math.atan2(16.0 - (-10.0), -36.0 - (-63.0))
    add_rot_box(m, -48.0, 4.0, -3.5, 36.0, 17.5, 15.8, wp_yaw, cream)
    add_gable_roof(m, -48.0, 4.0, 12.3, 36.8, 18.2, 6.4, wp_yaw, tile, hip_frac=0.78)
    add_window_grid(m, -54.89, -14.79, -28.97, 10.19, 0.694, -0.720, (2.8, 7.2, 10.6), 6, 1.6, 2.2, dark, lod, stone)
    add_window_grid(m, -29.25, 12.10, -3.03, -39.64, 0.892, 0.452, (3.0, 7.6, 12.0), 7, 1.6, 2.3, dark, lod, stone)

    # --- 6. South Courtyard Screen Wall & SE Lower Range (x=-38..+54, y=-66..-26) ---
    # Iconic Renaissance arched screen wall closing the south side of Dziedziniec Arkadowy
    sc_yaw = math.atan2(-28.0 - (-35.5), 42.0 - 4.0)
    add_rot_box(m, 23.0, -31.8, -3.5, 42.0, 6.2, 12.8, sc_yaw, stucco)
    add_gable_roof(m, 23.0, -31.8, 9.3, 42.4, 6.8, 2.6, sc_yaw, tile, hip_frac=0.92)
    # SE lower wing abutting Baszta Senatorska (x=-36..+15, y=-66..-35)
    se_yaw = math.atan2(-39.5 - (-60.5), 11.0 - (-31.0))
    add_rot_box(m, -11.5, -49.5, -3.5, 50.0, 16.5, 15.2, se_yaw, cream)
    add_gable_roof(m, -11.5, -49.5, 11.7, 50.8, 17.2, 6.5, se_yaw, tile, hip_frac=0.82)
    add_window_grid(m, -31.0, -64.0, 4.0, -45.5, 0.4, -0.9, (3.0, 7.4, 11.8), 7, 1.5, 2.2, dark, lod, stone)

    # --- 7. Iconic Corner Towers & Pavilions ---
    # 7a. Wieza Jana III Sobieskiego (NW corner, x=-38.4, y=+62.4)
    m.block(-38.4, 62.4, BASE, 11.6, 11.6, -BASE + 24.5, stucco)
    m.block(-38.4, 62.4, 24.2, 12.4, 12.4, 0.9, stone)
    add_baroque_dome(m, -38.4, 62.4, 25.1, 4.6, 8.8, copper, gold, lod)

    # 7b. Wieza Zygmunta III Wazy (NE corner, x=+52.2, y=+62.8)
    m.block(52.2, 62.8, BASE, 11.4, 11.0, -BASE + 26.0, stucco)
    m.block(52.2, 62.8, 25.7, 12.2, 11.8, 0.9, stone)
    add_baroque_dome(m, 52.2, 62.8, 26.6, 4.6, 9.6, copper, gold, lod)

    # 7c. Kurza Stopka ("Hen's Foot", Gothic limestone pavilion at NE, x=+60.0, y=+56.0)
    m.block(59.8, 56.2, BASE, 13.8, 14.8, -BASE + 17.8, stone)
    # Heavy Gothic buttress piers on the cliff face (visible in wawel_stradomska.jpg)
    for dy in (-4.5, 0.0, 4.5):
        m.block(67.0, 56.2 + dy, BASE, 2.8, 2.2, -BASE + 14.0, stone_dk, top=(1.6, 2.0))
    # Arcaded belvedere loggia on the south face and a merloned attic parapet.
    if lod < 2:
        add_rot_box(m, 59.8, 48.75, 12.6, 11.4, 0.55, 5.4, 0.0, dark)
        for k in range(4):
            px = 55.2 + k * 3.0
            add_rot_box(m, px, 48.55, 12.4, 0.42, 0.55, 5.8, 0.0, stone)
            if k < 3:
                add_rot_box(m, px + 1.5, 48.5, 16.4, 3.0, 0.5, 1.5, 0.0, stone)
        for k in range(5):
            add_rot_box(m, 53.6 + k * 3.1, 48.6, 18.0, 1.1, 0.6, 1.2, 0.0, stone)
    add_gable_roof(m, 59.8, 56.2, 18.9, 14.6, 15.4, 6.4, 0.0, slate, hip_frac=0.35)

    # 7d. Wieza Dunska (Danish Tower, projecting east pavilion, x=+59.5, y=+39.0)
    m.block(59.5, 39.0, BASE, 14.8, 13.8, -BASE + 19.5, stucco)
    m.block(59.5, 39.0, 19.3, 15.4, 14.4, 0.8, stone)
    add_gable_roof(m, 59.5, 39.0, 20.1, 15.6, 14.6, 6.2, 0.0, slate, hip_frac=0.32)

    # 7e. Wieza Jordanka (SE-East corner tower with prominent verdigris Baroque cupola)
    m.block(56.0, -8.0, BASE, 12.2, 12.4, -BASE + 23.0, stucco)
    m.block(56.0, -8.0, 22.8, 13.0, 13.2, 0.9, stone)
    add_baroque_dome(m, 56.0, -8.0, 23.7, 4.8, 9.2, copper, gold, lod)

    # 7f. Baszta Senatorska (Senators' Tower, huge 39 m red-brick defensive tower
    # abutting the SE corner at x=+15.6, y=-49.5 — unmistakable in all Wawel views!)
    sx, sy = 15.6, -49.5
    # Square-chamfered / massive brick shaft (r ~ 7.8 m) rising from hill base to 31.5 m
    n_sen = (16, 12, 8)[lod]
    section(m, sx, sy, [
        (BASE, 8.6), (-4.0, 8.2), (1.0, 7.8), (27.5, 7.5),
    ], brick, n_sen, math.pi / n_sen)
    if lod < 2:
        # Weathered stone string bands round the shaft.
        for zz in (2.0, 12.0, 21.5):
            section(m, sx, sy, [(zz, 7.72), (zz + 0.45, 7.72)], stone_dk, n_sen, math.pi / n_sen)
        # Timber machicolated hoarding under the crown with vertical plank joints.
        section(m, sx, sy, [(26.6, 7.5), (26.9, 8.35), (28.4, 8.35)], wood, n_sen, math.pi / n_sen)
        if lod == 0:
            for k in range(n_sen):
                a = math.pi / n_sen + math.tau * k / n_sen
                m.beam((sx + 8.4 * math.cos(a), sy + 8.4 * math.sin(a), 26.9),
                       (sx + 8.4 * math.cos(a), sy + 8.4 * math.sin(a), 28.3),
                       0.18, wood_dark, sides=4)
    # Projecting brick machicolation / timber-gallery crown (z = 27.5 .. 31.8)
    section(m, sx, sy, [(27.5, 7.5), (28.6, 8.15), (31.8, 8.15)], brick, n_sen, math.pi / n_sen)
    section(m, sx, sy, [(31.5, 8.30), (32.1, 8.30)], stone_dk, n_sen, math.pi / n_sen)
    # Steep red-tile conical/pyramidal cap (z = 32.1 .. 39.2 m)
    section(m, sx, sy, [(32.1, 8.45), (35.5, 4.6), (39.2, 0.25)], tile, n_sen, math.pi / n_sen)
    m.beam((sx, sy, 39.0), (sx, sy, 41.2), 0.14, gold, sides=4, end_width=0.05)
    # Small white-framed defensive windows on Senatorska shaft
    if lod < 2:
        for z_w in (8.4, 10.0, 15.5, 21.0, 25.5):
            for k in range(6):
                a = math.tau * k / 6 + 0.3
                px, py = sx + 7.72 * math.cos(a), sy + 7.72 * math.sin(a)
                tx, ty = -math.sin(a) * 0.65, math.cos(a) * 0.65
                m.add([
                    (px - tx, py - ty, z_w), (px + tx, py + ty, z_w),
                    (px + tx, py + ty, z_w + 1.5), (px - tx, py - ty, z_w + 1.5),
                ], [(0, 1, 2, 3)], dark)


if __name__ == "__main__":
    export("wawel-castle", SIZE, build, grade=(0.0, 0.0))
