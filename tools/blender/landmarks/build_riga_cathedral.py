"""Riga Cathedral (Rigas Doms) — Riga, Latvia (spec 0010 R20a, baltics-1944).

Largest medieval church in the Baltic states (founded 1211): Romanesque east
choir and transept, 14th-15th century Baltic Brick Gothic three-aisled
basilica with dark nave roof and red clay-tile side aisles, and the massive
red-brick west tower crowned by the 1776 Baroque dark-copper double cupola,
open colonnaded belfry lantern, clock dials, and gilded rooster weathervane
reaching 90.0 m.

Mid-1944 state: standing intact (survived both the 1941 and 1944 Riga battles
structurally unscathed, becoming the dominant surviving spire on Riga's skyline
after St Peter's spire burnt in June 1941).

Wave 28A model-only polish: deep recessed whitewashed/plastered pointed blind
niches and traceried gable arcades on the west front, south porch and transept
gables (high contrast against the crimson-brown brick); multi-bay two-stage
buttresses with pinnacles, flyers and tall traceried pointed windows along the
nave, choir and aisles; a green-copper Baroque gallery balustrade with
pilasters, recessed arched louvres, crisp clock dials with gilt hands, ribbed
double cupola, open lantern columns and gilded weathercock to the unchanged
90.0 m apex; and a cloister-like blind arcade along the south flank. Envelope,
pivot, heading, apex and -7.0 m footings unchanged.

OSM anchor: way/45105364 (Rigas Doms) in latvia-261204.osm.pbf; oriented
envelope 90.388 x 46.203 m, long-edge bearing 77.8252 deg (+X ENE toward the
east choir apse, -X WSW toward the west tower).

Height source: europe-30m-tiles-1944 (tile 53,12; H0 = 10.87 m MSL, ring
range 8.15..14.67 m MSL). Deep -7.0 m footings, grounded at west entrance
(-44.0, -1.2).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (90.388, 46.203)
BASE = -7.0
CY = -1.2  # Nave and west tower centerline inside way/45105364


def make_materials():
    return {
        # Deep Baltic crimson-brown red brick (linear RGB calibrated from in-game noon capture)
        "brick": material("RigaDomBrick", (0.195, 0.038, 0.019), 0.91),
        "brick_dark": material("RigaDomBrickDark", (0.125, 0.028, 0.015), 0.94),
        "brick_lt": material("RigaDomBrickWarm", (0.235, 0.052, 0.028), 0.90),
        # Muted pale lime-plaster blind Gothic niches & window dressings
        "plaster": material("RigaDomNichePlaster", (0.38, 0.345, 0.285), 0.90),
        "plaster_lt": material("RigaDomNichePlasterLight", (0.46, 0.425, 0.36), 0.88),
        "plinth": material("RigaDomPlinth", (0.115, 0.10, 0.085), 0.95),
        # Dark oxidized copper / charcoal slate (central nave roof & Baroque cupolas)
        "copper_dark": material("RigaDomDarkCopper", (0.085, 0.090, 0.088), 0.56, metallic=0.40),
        "copper_rib": material("RigaDomCopperRib", (0.125, 0.130, 0.124), 0.52, metallic=0.44),
        # Verdigris green patinated copper (gallery cornice & lantern collar)
        "copper_green": material("RigaDomGreenCopper", (0.095, 0.235, 0.185), 0.54, metallic=0.35),
        # Red clay-tile side aisle roofs (per Brotze/historic views)
        "tile": material("RigaDomClayTile", (0.24, 0.052, 0.020), 0.84),
        "tile_dk": material("RigaDomClayTileDark", (0.165, 0.038, 0.016), 0.87),
        "gold": material("RigaDomGold", (0.66, 0.50, 0.17), 0.30, metallic=0.82),
        "dark": material("RigaDomWindow", (0.032, 0.035, 0.042), 0.80),
    }


def local_box(m, ox, oy, ux, uy, vx, vy, a0, a1, b0, b1, z0, z1, mat):
    corners = ((a0, b0), (a1, b0), (a1, b1), (a0, b1))
    low = [(ox + ux * a + vx * b, oy + uy * a + vy * b, z0) for a, b in corners]
    high = [(ox + ux * a + vx * b, oy + uy * a + vy * b, z1) for a, b in corners]
    m.prism(low, high, mat)


def add_revolved_smooth(m, cx, cy, profile, mat, sides, *, phase=0.0):
    """Smooth-shaded revolved cupola/dome with separate flat caps so rims never smear."""
    verts = []
    for zz, rr in profile:
        for i in range(sides):
            a = phase + math.tau * i / sides
            verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), zz))
    faces = []
    for k in range(len(profile) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j,
                          (k + 1) * sides + j, (k + 1) * sides + i))
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, faces, mat, smooth=True)
    for idx, rev in ((0, True), (-1, False)):
        zz, rr = profile[idx]
        if rr > 0.04:
            cap = [(cx + rr * math.cos(phase + math.tau * i / sides),
                    cy + rr * math.sin(phase + math.tau * i / sides), zz) for i in range(sides)]
            m.add(cap, [tuple(reversed(range(sides))) if rev else tuple(range(sides))], mat)


def add_pitched_roof(m, cx, cy, z0, z1, lx, ly, mat, *, axis="x", hip_inset=0.0, ridge_mat=None):
    hx, hy = lx / 2.0, ly / 2.0
    lo = [(cx - hx, cy - hy, z0), (cx + hx, cy - hy, z0),
          (cx + hx, cy + hy, z0), (cx - hx, cy + hy, z0)]
    if axis == "x":
        rx = max(0.2, hx - hip_inset)
        hi = [(cx - rx, cy - 0.16, z1), (cx + rx, cy - 0.16, z1),
              (cx + rx, cy + 0.16, z1), (cx - rx, cy + 0.16, z1)]
    else:
        ry = max(0.2, hy - hip_inset)
        hi = [(cx - 0.16, cy - ry, z1), (cx + 0.16, cy - ry, z1),
              (cx + 0.16, cy + ry, z1), (cx - 0.16, cy + ry, z1)]
    m.prism(lo, hi, mat)
    if ridge_mat is not None:
        if axis == "x":
            m.block(cx, cy, z1 - 0.05, 2 * (hx - hip_inset), 0.55, 0.24, ridge_mat)
        else:
            m.block(cx, cy, z1 - 0.05, 0.55, 2 * (hy - hip_inset), 0.24, ridge_mat)


def add_pointed_window(m, cx, cy, z0, w, h, nx, ny, mat, trim_mat=None, *, lod=0,
                       tracery=False):
    """Pointed window with a projecting plaster surround and optional tracery."""
    tx, ty = -ny, nx
    hw = w / 2.0
    spring = z0 + h * 0.68
    pts = [
        (cx - tx * hw, cy - ty * hw, z0),
        (cx + tx * hw, cy + ty * hw, z0),
        (cx + tx * hw, cy + ty * hw, spring),
        (cx + tx * hw * 0.55, cy + ty * hw * 0.55, z0 + h * 0.88),
        (cx, cy, z0 + h),
        (cx - tx * hw * 0.55, cy - ty * hw * 0.55, z0 + h * 0.88),
        (cx - tx * hw, cy - ty * hw, spring),
    ]
    ox, oy = nx * 0.10, ny * 0.10
    m.add([(x + ox, y + oy, z) for x, y, z in pts], [tuple(range(len(pts)))], mat)
    if trim_mat is not None:
        ox2, oy2 = nx * 0.04, ny * 0.04
        hw2 = hw + 0.26
        pts2 = [
            (cx - tx * hw2, cy - ty * hw2, z0 - 0.18),
            (cx + tx * hw2, cy + ty * hw2, z0 - 0.18),
            (cx + tx * hw2, cy + ty * hw2, spring),
            (cx, cy, z0 + h + 0.40),
            (cx - tx * hw2, cy - ty * hw2, spring),
        ]
        m.add([(x + ox2, y + oy2, z) for x, y, z in pts2], [tuple(range(len(pts2)))], trim_mat)
        # moulded sill
        m.beam((cx - tx * hw2, cy - ty * hw2, z0 - 0.18),
               (cx + tx * hw2, cy + ty * hw2, z0 - 0.18), 0.28, trim_mat,
               sides=4, depth=0.22)
    if tracery and lod == 0:
        # central mullion + transom, set just proud of the glazing
        m.beam((cx, cy, z0 + 0.1), (cx, cy, z0 + h * 0.96), 0.16, trim_mat or mat,
               sides=4, depth=0.12)
        m.beam((cx - tx * hw * 0.9, cy - ty * hw * 0.9, z0 + h * 0.46),
               (cx + tx * hw * 0.9, cy + ty * hw * 0.9, z0 + h * 0.46), 0.13,
               trim_mat or mat, sides=4, depth=0.12)


def add_niche(m, ox, oy, nx, ny, z0, w, h, plaster, plaster_lt, brick_dk, lod):
    """Deep-looking whitewashed pointed blind niche with a dark shadow edge."""
    tx, ty = -ny, nx
    hw = w / 2.0
    spring = z0 + h * 0.68
    # brick shadow margin, then the plaster panel, then a thin dark seam
    for layer, (mat, off, grow) in enumerate((
            (brick_dk, 0.02, 0.30),
            (plaster, 0.08, 0.0))):
        hwr = hw + grow
        pts = [
            (ox - tx * hwr, oy - ty * hwr, z0 - grow * 0.6),
            (ox + tx * hwr, oy + ty * hwr, z0 - grow * 0.6),
            (ox + tx * hwr, oy + ty * hwr, spring),
            (ox + tx * hwr * 0.55, oy + ty * hwr * 0.55, z0 + h * 0.88 + grow * 0.3),
            (ox, oy, z0 + h + grow * 0.4),
            (ox - tx * hwr, oy - ty * hwr, z0 + h * 0.88 + grow * 0.3),
            (ox - tx * hwr, oy - ty * hwr, spring),
        ]
        m.add([(x + nx * off, y + ny * off, z) for x, y, z in pts],
              [tuple(range(len(pts)))], mat)
    # pale inner highlight strip and dark reveal seam
    m.beam((ox - tx * (hw - 0.06), oy - ty * (hw - 0.06), z0 + 0.1),
           (ox - tx * (hw - 0.06), oy - ty * (hw - 0.06), spring),
           0.08, plaster_lt, sides=4, depth=0.06)
    m.beam((ox - tx * hw, oy - ty * hw, z0), (ox - tx * hw, oy - ty * hw, spring),
           0.06, brick_dk, sides=4, depth=0.06)


def add_clock_dial(m, cx, cy, z, r, nx, ny, dark_mat, gold_mat, stone_mat, lod):
    tx, ty = -ny, nx
    n = 16 if lod == 0 else 10
    # stone surround ring
    for i in range(n):
        a0 = math.tau * i / n
        a1 = math.tau * (i + 1) / n
        m.beam((cx + nx * 0.04 + tx * (r + 0.18) * math.cos(a0),
                cy + ny * 0.04 + ty * (r + 0.18) * math.cos(a0),
                z + (r + 0.18) * math.sin(a0)),
               (cx + nx * 0.04 + tx * (r + 0.18) * math.cos(a1),
                cy + ny * 0.04 + ty * (r + 0.18) * math.cos(a1),
                z + (r + 0.18) * math.sin(a1)), 0.14, stone_mat, sides=4)
    pts = [(cx + nx * 0.10 + tx * r * math.cos(math.tau * i / n),
            cy + ny * 0.10 + ty * r * math.cos(math.tau * i / n),
            z + r * math.sin(math.tau * i / n)) for i in range(n)]
    m.add(pts, [tuple(range(n))], dark_mat)
    # gilt hour ticks and hands
    for i in range(12):
        a = math.tau * i / 12
        p0 = (cx + nx * 0.16 + tx * (r * 0.82) * math.cos(a),
              cy + ny * 0.16 + ty * (r * 0.82) * math.cos(a),
              z + (r * 0.82) * math.sin(a))
        p1 = (cx + nx * 0.16 + tx * (r * 0.96) * math.cos(a),
              cy + ny * 0.16 + ty * (r * 0.96) * math.cos(a),
              z + (r * 0.96) * math.sin(a))
        m.beam(p0, p1, 0.10, gold_mat, sides=4)
    c0 = (cx + nx * 0.18, cy + ny * 0.18, z)
    m.beam(c0, (c0[0], c0[1], z + r * 0.70), 0.13, gold_mat, sides=4)
    m.beam(c0, (c0[0] + tx * r * 0.55, c0[1] + ty * r * 0.55, z + r * 0.22),
           0.13, gold_mat, sides=4)


def add_buttress(m, x, y, nx, ny, z0, z1, w, proj, brick, trim, lod, *, flyer=None):
    """Two-stage battered wall buttress with an offset course and a small cap."""
    tx, ty = -ny, nx
    # lower battered stage
    local_box(m, x, y, tx, ty, nx, ny, -w / 2, w / 2, -0.10, proj, z0, z1 * 0.55, brick)
    local_box(m, x, y, tx, ty, nx, ny, -w / 2 + 0.12, w / 2 - 0.12, -0.10, proj * 0.78,
              z1 * 0.55, z1, brick)
    # weathering offset and cap
    local_box(m, x, y, tx, ty, nx, ny, -w / 2 - 0.08, w / 2 + 0.08, -0.12, proj * 0.86,
              z1 * 0.55 - 0.16, z1 * 0.55 + 0.10, trim)
    local_box(m, x, y, tx, ty, nx, ny, -w / 2 - 0.06, w / 2 + 0.06, -0.12, proj * 0.62,
              z1, z1 + 0.42, trim)
    if lod == 0:
        # small pinnacle
        local_box(m, x, y, tx, ty, nx, ny, -0.28, 0.28, -0.10, proj * 0.55,
                  z1 + 0.42, z1 + 1.35, trim)
    if flyer is not None and lod < 2:
        # a single slender flyer arch to the clerestory
        z_fly, x_to, y_to = flyer
        m.beam((x + nx * (proj * 0.4), y + ny * (proj * 0.4), z1 + 0.3),
               (x_to, y_to, z_fly), 0.34, brick, sides=4, depth=0.42)


def add_balustrade(m, cx, cy, ux, uy, half, z, mat, lod, *, posts=9):
    vx, vy = -uy, ux
    local_box(m, cx, cy, ux, uy, vx, vy, -half, half, -0.20, 0.20, z, z + 0.22, mat)
    for i in range(posts):
        a = -half + 2 * half * i / (posts - 1)
        local_box(m, cx, cy, ux, uy, vx, vy, a - 0.10, a + 0.10, -0.13, 0.13,
                  z + 0.22, z + 0.98, mat)
    local_box(m, cx, cy, ux, uy, vx, vy, -half, half, -0.16, 0.16, z + 0.98, z + 1.20, mat)
    if lod == 0:
        local_box(m, cx, cy, ux, uy, vx, vy, -half, half, -0.19, 0.19, z + 1.20, z + 1.34, mat)


def add_ribbed_cupola(m, cx, cy, profile, sides, mat, rib_mat, lod, *, ribs=8):
    add_revolved_smooth(m, cx, cy, profile, mat, sides)
    n_rib = ribs if lod == 0 else ribs // 2 if lod == 1 else 0
    for j in range(n_rib):
        a = math.tau * j / n_rib
        path = [(cx + (rr + 0.03) * math.cos(a), cy + (rr + 0.03) * math.sin(a), zz)
                for zz, rr in profile if rr > 0.06]
        for p, q in zip(path, path[1:]):
            m.beam(p, q, 0.12, rib_mat, sides=4, depth=0.10)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_d = mats["brick_dark"]
    brick_lt = mats["brick_lt"]
    plaster = mats["plaster"]
    plaster_lt = mats["plaster_lt"]
    plinth = mats["plinth"]
    cu_dark = mats["copper_dark"]
    cu_rib = mats["copper_rib"]
    cu_green = mats["copper_green"]
    tile = mats["tile"]
    tile_dk = mats["tile_dk"]
    gold = mats["gold"]
    dark = mats["dark"]

    # --- 1. Massive Square Red-Brick West Tower (x = -45.0..-29.8, y = -9.0..+6.6) ---
    tx, ty = -37.4, CY
    tw, tl = 15.2, 15.6
    m.block(tx, ty, BASE, tw + 0.6, tl + 0.6, -BASE + 2.8, plinth)
    m.block(tx, ty, 2.8, tw, tl, 42.8, brick)
    # moulded brick stringcourses and green-copper gallery balustrade
    m.block(tx, ty, 26.5, tw + 0.5, tl + 0.5, 0.7, plaster)
    m.block(tx, ty, 36.5, tw + 0.5, tl + 0.5, 0.7, plaster)
    m.block(tx, ty, 45.4, tw + 1.0, tl + 1.0, 0.9, brick_d)
    if lod < 2:
        # corner pilasters
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(tx + sx * (tw / 2 - 0.35), ty + sy * (tl / 2 - 0.35),
                        2.8, 0.75, 0.75, 42.9, brick_lt)
    # Green-patinated copper balustrade gallery on the tower cornice
    m.block(tx, ty, 45.95, tw + 1.2, tl + 1.2, 0.35, cu_green)
    add_balustrade(m, tx, ty, 1, 0, tw / 2 + 0.25, 46.3, cu_green, lod, posts=11)
    add_balustrade(m, tx, ty, 0, 1, tl / 2 + 0.25, 46.3, cu_green, lod, posts=11)
    # Deep whitewashed blind niches & belfry lancets on all four faces
    if lod < 2:
        for z_n, hh in ((27.6, 7.6), (37.4, 6.8)):
            for off in (-4.0, 0.0, 4.0):
                add_niche(m, tx - tw / 2, ty + off, -1, 0, z_n, 2.2, hh,
                          plaster, plaster_lt, brick_d, lod)
                add_niche(m, tx + tw / 2, ty + off, 1, 0, z_n, 2.2, hh,
                          plaster, plaster_lt, brick_d, lod)
                add_niche(m, tx + off, ty - tl / 2, 0, -1, z_n, 2.2, hh,
                          plaster, plaster_lt, brick_d, lod)
                add_niche(m, tx + off, ty + tl / 2, 0, 1, z_n, 2.2, hh,
                          plaster, plaster_lt, brick_d, lod)
        # West portal with pointed tracery and a traceried arcade above
        add_pointed_window(m, tx - tw / 2, ty, 0.5, 4.4, 10.5, -1, 0, dark, plaster, lod=lod)
        add_pointed_window(m, tx - tw / 2, ty, 12.6, 3.2, 8.4, -1, 0, dark, plaster, lod=lod, tracery=True)
        for k in range(5):
            add_niche(m, tx - tw / 2, ty - 5.0 + k * 2.5, -1, 0, 21.8, 1.8, 4.2,
                      plaster, plaster_lt, brick_d, lod)
        # Belfry louvres in the top stage (recessed arched heads)
        for off in (-3.6, 0.0, 3.6):
            for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ox = tx + (tw / 2 if nx > 0 else -tw / 2 if nx < 0 else 0) + (off if ny else 0)
                oy = ty + (tl / 2 if ny > 0 else -tl / 2 if ny < 0 else 0) + (off if nx else 0)
                local_box(m, ox, oy, -ny, nx, nx, ny, -0.9, 0.9, 0.0, 0.06,
                          39.2, 43.2, dark)
                for i in range(6):
                    zz = 39.5 + i * 0.60
                    local_box(m, ox, oy, -ny, nx, nx, ny, -0.86, 0.86, 0.06, 0.18,
                              zz, zz + 0.16, plaster)
                for i in range(5):
                    a0 = math.pi - math.pi * i / 5
                    a1 = math.pi - math.pi * (i + 1) / 5
                    local_box(m, ox, oy, -ny, nx, nx, ny,
                              0.9 * math.cos(a0) if abs(math.cos(a0)) < 0.999 else 0.0, 0.9 * math.cos(a1),
                              0.0, 0.22,
                              43.2 + 0.5 * math.sin(a0), 43.5 + 0.5 * math.sin(a0), plaster)

    # --- 2. 1776 Baroque Copper Tower Crown (z = 47.4..90.0 m) ---
    segs = (24, 16, 10)[lod]
    lower_cup = [
        (47.4, 7.20), (49.2, 7.45), (51.5, 7.35), (54.2, 6.80),
        (56.8, 5.75), (59.2, 4.35), (61.0, 3.25), (61.8, 3.10),
    ]
    add_ribbed_cupola(m, tx, ty, lower_cup, segs, cu_dark, cu_rib, lod, ribs=8)
    # Four black-and-gold clock dials with stone surrounds
    if lod < 2:
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            add_clock_dial(m, tx + nx * 6.95, ty + ny * 6.95, 53.2, 2.05, nx, ny,
                           dark, gold, plaster, lod)
    # Verdigris-green cornice collar + open octagonal colonnaded belfry lantern
    add_revolved_smooth(m, tx, ty, [(61.6, 3.55), (62.8, 3.55)], cu_green, 8, phase=math.pi / 8)
    add_revolved_smooth(m, tx, ty, [(62.8, 1.85), (69.8, 1.85)], dark, 8, phase=math.pi / 8)
    for k in range(8):
        a = math.tau * k / 8.0 + math.pi / 8.0
        px, py = tx + 3.05 * math.cos(a), ty + 3.05 * math.sin(a)
        m.beam((px, py, 62.6), (px, py, 70.0), 0.56, cu_dark, sides=6)
        if lod == 0:
            # capital and base rings on each lantern column
            m.block(px, py, 62.6, 0.80, 0.80, 0.30, cu_green)
            m.block(px, py, 69.6, 0.80, 0.80, 0.30, cu_green)
    add_revolved_smooth(m, tx, ty, [(69.8, 3.60), (70.8, 3.60)], cu_dark, 8, phase=math.pi / 8)
    # Upper Baroque ogee/pear-shaped dark-copper dome
    upper_cup = [
        (70.8, 3.45), (72.2, 3.65), (74.2, 3.55), (76.2, 2.90),
        (78.0, 1.95), (79.8, 1.15), (81.4, 0.72), (82.4, 0.92),
        (83.6, 0.45), (87.4, 0.12),
    ]
    add_ribbed_cupola(m, tx, ty, upper_cup, segs, cu_dark, cu_rib, lod, ribs=8)
    # Gilded orb & weathercock finial reaching 90.0 m
    add_revolved_smooth(m, tx, ty, [
        (87.2, 0.20), (87.8, 0.52), (88.4, 0.20), (89.9, 0.08),
    ], gold, (8, 6, 4)[lod])
    # stylised gilt rooster weathervane (body, tail and mast)
    m.block(tx, ty, 89.35, 1.30, 0.16, 0.55, gold)
    if lod == 0:
        m.block(tx + 0.20, ty, 89.55, 0.42, 0.30, 0.22, gold)
        m.block(tx + 0.64, ty, 89.42, 0.30, 0.10, 0.34, gold)

    # South-west corner vestibule wing flanking the tower
    m.block(-37.2, -14.45, BASE, 15.5, 10.9, -BASE + 16.5, brick)
    add_pitched_roof(m, -37.2, -14.45, 16.5, 22.8, 15.8, 11.2, tile, axis="x",
                     hip_inset=2.0, ridge_mat=tile_dk)
    if lod < 2:
        add_pointed_window(m, -37.2, -19.9, 3.0, 2.6, 9.2, 0, -1, dark, plaster, lod=lod, tracery=True)
        add_pointed_window(m, -44.9, -14.45, 3.0, 2.6, 9.2, -1, 0, dark, plaster, lod=lod, tracery=True)
        # projecting gabled south porch with a pointed portal and plaster niches
        m.block(-27.0, -22.68, 0.0, 6.2, 0.62, 6.4, brick_lt)
        m.block(-27.0, -22.68, 6.4, 6.6, 0.70, 0.45, brick_d)
        add_pointed_window(m, -27.0, -23.00, 0.15, 3.2, 4.9, 0, -1, dark, plaster,
                           lod=lod, tracery=True)
        if lod < 2:
            for k in (-1, 1):
                add_niche(m, -27.0 + k * 2.1, -22.98, 0, -1, 5.1, 1.3, 3.0,
                          plaster, plaster_lt, brick_d, lod)

    # --- 3. High Central Brick Gothic Basilica Nave ---
    m.block(-1.25, CY, BASE, 57.5, 16.8, -BASE + 24.4, brick)
    m.block(-1.25, CY, 24.1, 58.0, 17.3, 0.65, plaster)
    add_pitched_roof(m, -1.25, CY, 24.7, 35.2, 58.2, 17.6, cu_dark, axis="x",
                     hip_inset=1.2, ridge_mat=cu_rib)
    if lod < 2:
        # tall traceried clerestory windows both sides
        for xw in (-22.0, -14.0, -6.0, 2.0, 10.0, 18.0):
            add_pointed_window(m, xw, CY + 8.4, 15.6, 2.6, 8.4, 0, 1, dark, plaster,
                               lod=lod, tracery=True)
            add_pointed_window(m, xw, CY - 8.4, 15.6, 2.6, 8.4, 0, -1, dark, plaster,
                               lod=lod, tracery=True)

    # --- 4. Wide South and North Side Aisles & Chapels ---
    m.block(-1.6, -16.2, BASE, 56.8, 13.2, -BASE + 16.2, brick)
    m.block(-1.6, -16.2, 16.0, 57.2, 13.6, 0.5, plaster)
    add_pitched_roof(m, -1.6, -16.2, 16.4, 22.8, 57.4, 13.8, tile, axis="x",
                     hip_inset=2.5, ridge_mat=tile_dk)
    m.block(-1.75, +14.0, BASE, 57.5, 13.6, -BASE + 16.2, brick)
    m.block(-1.75, +14.0, 16.0, 57.9, 14.0, 0.5, plaster)
    add_pitched_roof(m, -1.75, +14.0, 16.4, 22.8, 58.0, 14.2, tile, axis="x",
                     hip_inset=3.0, ridge_mat=tile_dk)

    # Tall pointed windows, two-stage buttresses and flyers along both aisles
    for xb in (-26.5, -18.5, -10.5, -2.5, +5.5, +13.5, +21.5):
        add_buttress(m, xb, -22.60, 0, -1, BASE, 17.4, 1.35, 0.50, brick_d, plaster, lod,
                     flyer=(18.6, xb, -9.6) if lod == 0 else None)
        add_buttress(m, xb, +20.85, 0, 1, BASE, 17.4, 1.35, 0.95, brick_d, plaster, lod,
                     flyer=(18.6, xb, +7.2) if lod == 0 else None)
    if lod < 2:
        for xw in (-22.5, -14.5, -6.5, +1.5, +9.5, +17.5):
            add_pointed_window(m, xw, -22.55, 3.2, 2.8, 11.2, 0, -1, dark, plaster,
                               lod=lod, tracery=True)
            add_pointed_window(m, xw, +20.78, 3.2, 2.8, 11.2, 0, 1, dark, plaster,
                               lod=lod, tracery=True)
        # cloister-like blind arcade along the south flank
        for i in range(10):
            px = -28.0 + i * 5.2
            _round_blind_arch(m, px, -22.78, 0, -1, 0.8, 3.4, 4.0, plaster, brick_d, lod)

    # --- 5. Romanesque/Gothic Transept Gables ---
    m.block(+20.75, CY, BASE, 13.5, 42.8, -BASE + 22.6, brick)
    add_pitched_roof(m, +20.75, CY, 22.6, 33.2, 13.8, 43.2, cu_dark, axis="y",
                     hip_inset=0.8, ridge_mat=cu_rib)
    for sy in (-1, 1):
        gy = CY + sy * 21.0
        m.block(+20.75, gy, 22.5, 12.6, 1.1, 10.6, brick, top=(2.4, 1.0))
        if lod < 2:
            # plaster traceried arcades and a central oculus on each gable
            for k in range(5):
                add_niche(m, +15.6 + k * 2.55, gy + sy * 0.6, 0, float(sy), 25.6, 1.7, 5.4,
                          plaster, plaster_lt, brick_d, lod)
            local_box(m, +20.75, gy + sy * 0.62, 1, 0, 0, float(sy), -1.15, 1.15,
                      0.0, 0.10, 30.0, 31.9, plaster)

    # --- 6. East Romanesque Choir & Semicircular Apse ---
    m.block(+34.2, -1.5, BASE, 14.4, 18.8, -BASE + 21.8, brick)
    m.block(+34.2, -1.5, 21.5, 14.8, 19.2, 0.55, plaster)
    add_pitched_roof(m, +34.2, -1.5, 22.0, 31.4, 14.8, 19.4, cu_dark, axis="x",
                     hip_inset=2.2, ridge_mat=cu_rib)
    ap_segs = (16, 10, 6)[lod]
    add_revolved_smooth(m, +39.0, -1.2, [(BASE, 6.2), (18.5, 6.0)], brick, ap_segs)
    add_revolved_smooth(m, +39.0, -1.2, [(18.5, 6.3), (19.1, 6.3)], plaster, ap_segs)
    add_revolved_smooth(m, +39.0, -1.2, [(19.1, 6.25), (25.2, 0.25)], cu_dark, ap_segs)
    if lod < 2:
        for ang in (-0.85, -0.30, +0.30, +0.85):
            ax, ay = 39.0 + 5.94 * math.cos(ang), -1.2 + 5.94 * math.sin(ang)
            add_pointed_window(m, ax, ay, 6.5, 1.6, 8.0, math.cos(ang), math.sin(ang),
                               dark, plaster, lod=lod, tracery=True)
        # choir buttresses
        for xb in (30.0, 34.0, 38.0):
            add_buttress(m, xb, -10.65, 0, -1, BASE, 20.0, 1.2, 0.35, brick_d, plaster, lod)
            add_buttress(m, xb, +7.65, 0, 1, BASE, 20.0, 1.2, 0.35, brick_d, plaster, lod)


def _round_blind_arch(m, cx, cy, nx, ny, z0, w, h, plaster, brick_d, lod):
    tx, ty = -ny, nx
    hw = w / 2.0
    spring = z0 + h - hw
    pts = [(cx - tx * hw, cy - ty * hw, z0), (cx + tx * hw, cy + ty * hw, z0),
           (cx + tx * hw, cy + ty * hw, spring)]
    for i in range(1, 7):
        a = math.pi * i / 6
        pts.append((cx + tx * hw * math.cos(a), cy + ty * hw * math.cos(a),
                    spring + hw * math.sin(a)))
    pts.append((cx - tx * hw, cy - ty * hw, spring))
    ox, oy = nx * 0.05, ny * 0.05
    m.add([(x + ox, y + oy, z) for x, y, z in pts], [tuple(range(len(pts)))], plaster)
    # brick jambs / imposts
    for sgn in (-1, 1):
        m.beam((cx + tx * sgn * hw, cy + ty * sgn * hw, z0),
               (cx + tx * sgn * hw, cy + ty * sgn * hw, spring), 0.16, brick_d,
               sides=4, depth=0.14)


if __name__ == "__main__":
    export("riga-cathedral", SIZE, build, grade=(-44.0, CY))
