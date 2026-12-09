"""Malbork Castle (Ordensburg Marienburg), Pomerania (spec 0010 R16b, poland-west-1944).

13th-15th century Teutonic Order Brick Gothic fortress on the eastern bank of
the Nogat River — the largest brick castle in Europe:
  - High Castle (Zamek Wysoki, 1276-1344): four-storey square monastic convent
    quadrangle around the cloister courtyard, Church of the Blessed Virgin Mary
    with ornate stepped Gothic gables, massive square crenellated Main Keep
    Tower (~54 m above castle terrace), and the freestanding Gdanisko (Dansker)
    defensive tower linked by a tall arched brick bridge toward the Nogat.
  - Grand Master's Palace (Palac Wielkich Mistrzow, 1330-1399): towering Brick
    Gothic riverfront palace with slender vertical buttress piers, recessed
    Summer/Winter Refectory windows, machicolated corner turret and huge steep
    hipped terracotta roof.
  - Middle Castle (Zamek Sredni): vast U-shaped Brick Gothic ranges (Grand
    Refectory west wing, Infirmary east wing, north gatehouse range) enclosing
    the wide Middle Castle courtyard.
  - Outer Defensive Brick Curtain Walls & Bastions along the Nogat waterfront
    and east moat, including the iconic paired conical-roofed Bridge Gate
    Towers (Baszty Mostowe), timber-roofed hurdycje galleries, and corner
    flanking towers.

Mid-1944 state: fully intact following Conrad Steinbrecht's 1882-1944
restoration (over 50% was later destroyed in the Jan-Mar 1945 siege). Plain
architectural exterior only — no occupation flags, banners or insignia.

Round 43 (wave 43B, model-only polish) rebuilds the fortress inside the
unchanged 281.846 x 176.131 m envelope, 22.693 deg heading, -24.0 m footings and
51.9 m keep apex: High Castle and Middle Castle cloister arcades (kruzganki),
pointed-arch lancet bays, stepped gables with pinnacles, battered
machicolation corbel friezes, recessed arrow slits, the 5-arch Gdanisko bridge,
a machicolated Main Keep gallery with corner turret spires, and stone-tracery
Refectory bays on the Grand Master's Palace, in kiln-varied Baltic crimson
brick and aged dark clay roofs.

OSM anchor: relation/6436433 ('Zamek w Malborku') in pinned
pomorskie-261201.osm.pbf; oriented envelope 281.846 x 176.131 m, +X bearing
22.693 deg (NNE along the Nogat riverfront), +Y bearing 292.69 deg (WNW toward
the Nogat).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; High Castle
terrace ~25.4 m MSL, Middle Castle ~22.2 m, Nogat bank 10.0..14.3 m). Grade
datum set at the High Castle courtyard (-32, -28) with the Nogat outer ramparts
and Bridge Towers stepped down -9 m onto the lower riverbank terrace and
-24.0 m deep brick footings throughout to eliminate floating on the river bluff.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material
from masonry import section

SIZE = (281.846, 176.131)
BASE = -24.0

# Simplified exterior perimeter of relation/6436433 in local metres (CCW)
OUTER_RING = [
    (-129.6, 61.1), (-135.5, 52.4), (-140.9, 36.1), (-138.9, 12.4),
    (-116.5, 10.6), (-95.2, 16.0), (-89.1, -14.2), (-75.0, -81.7),
    (-69.5, -85.5), (-16.3, -88.0), (44.7, -85.9), (140.5, -75.0),
    (139.0, -27.0), (140.5, 22.0), (124.5, 24.0), (123.5, 45.0),
    (118.4, 67.3), (109.4, 76.1), (87.0, 80.3), (-11.0, 80.3),
    (-16.2, 87.4), (-21.0, 80.5), (-30.5, 80.0), (-36.1, 87.4),
    (-40.2, 79.2), (-107.4, 69.9),
]


def make_materials():
    return {
        # Authentic deep Baltic Teutonic red brick (calibrated on Godot midday capture!)
        "brick": material("MalborkBrick", (0.145, 0.046, 0.030), 0.92),
        "brick_dk": material("MalborkBrickDark", (0.095, 0.030, 0.020), 0.94),
        "brick_lt": material("MalborkBrickWarm", (0.18, 0.060, 0.038), 0.90),
        "brick_wm": material("MalborkBrickKiln", (0.205, 0.072, 0.044), 0.89),
        "tile": material("MalborkClayTile", (0.20, 0.058, 0.028), 0.85),
        "tile_dk": material("MalborkClayRidge", (0.135, 0.040, 0.020), 0.86),
        "timber": material("MalborkTimberWall", (0.09, 0.065, 0.045), 0.92),
        "stone": material("MalborkStoneTrim", (0.34, 0.32, 0.28), 0.91),
        "stone_dk": material("MalborkStoneDark", (0.245, 0.230, 0.205), 0.92),
        "copper": material("MalborkPatinaCopper", (0.09, 0.25, 0.19), 0.50, metallic=0.35),
        "earth": material("MalborkCourtGround", (0.16, 0.145, 0.115), 0.96),
        "dark": material("MalborkWindow", (0.028, 0.030, 0.036), 0.78),
    }


def add_gable_roof(m, cx, cy, z0, length, width, rise, along_x, mat, *, hip_frac=0.92):
    if along_x:
        m.block(cx, cy, z0, length, width, rise, mat, top=(length * hip_frac, 0.35))
    else:
        m.block(cx, cy, z0, width, length, rise, mat, top=(0.35, length * hip_frac))


def lancet(m, f, w, h, glass, stone, lod, *, lights=2):
    """Economical pointed lancet: one dark recess plus a five-part stone frame."""
    r = w / 2.0
    spring = max(h * 0.4, h - w * 0.5)
    profile = [(-r, 0.0), (r, 0.0), (r, spring), (0.0, h), (-r, spring)]
    m.add([f(u, z, 0.05) for u, z in profile], [(0, 1, 2, 3, 4)], glass)
    m.beam(f(-r, 0, 0.12), f(-r, spring, 0.12), 0.16, stone, sides=4)
    m.beam(f(r, 0, 0.12), f(r, spring, 0.12), 0.16, stone, sides=4)
    m.beam(f(-r, spring, 0.12), f(0, h, 0.12), 0.16, stone, sides=4)
    m.beam(f(r, spring, 0.12), f(0, h, 0.12), 0.16, stone, sides=4)
    m.beam(f(-r, -0.05, 0.12), f(r, -0.05, 0.12), 0.18, stone, sides=4)
    if lod == 0 and lights > 1:
        for i in range(1, lights):
            u = w * (i / lights - 0.5)
            m.beam(f(u, 0.1, 0.14), f(u, h * 0.80, 0.14), 0.09, stone, sides=4)


def add_gothic_gable_wall(m, cx, cy, z0, span, thick, rise, along_x, mat, trim, lod):
    """Brick Gothic stepped gable with vertical blind-tracery pinnacles."""
    tiers = [(1.0, 0.0, 0.36), (0.72, 0.36, 0.68), (0.42, 0.68, 0.92), (0.18, 0.92, 1.0)]
    for frac, t0, t1 in tiers:
        zb = z0 + t0 * rise
        hh = (t1 - t0) * rise
        w = span * frac
        if along_x:
            m.block(cx, cy, zb, w, thick, hh, mat)
        else:
            m.block(cx, cy, zb, thick, w, hh, mat)
    if lod == 0:
        for s in (-0.42, -0.22, 0.0, 0.22, 0.42):
            h_pin = rise * (1.0 - abs(s) * 1.3)
            px = cx + (s * span if along_x else 0.0)
            py = cy + (0.0 if along_x else s * span)
            m.block(px, py, z0 + h_pin, 0.75, 0.75, 2.2, trim)


def add_lancet_row(m, x0, y0, x1, y1, nx, ny, z, count, w, h, stone, dark, lod,
                   *, lights=2):
    """Row of traceried pointed lancets on a straight wall face with normal (nx,ny)."""
    if lod >= 2:
        return
    dx, dy = x1 - x0, y1 - y0
    for i in range(count):
        f = (i + 0.5) / count
        px = x0 + dx * f + nx * 0.06
        py = y0 + dy * f + ny * 0.06
        lancet(m, face(px, py, z, nx, ny), w, h, dark, stone, lod, lights=lights)


def add_arrow_slits(m, x0, y0, x1, y1, nx, ny, z, count, stone, dark, lod):
    if lod >= 2:
        return
    dx, dy = x1 - x0, y1 - y0
    for i in range(count):
        f = (i + 0.5) / count
        px = x0 + dx * f + nx * 0.05
        py = y0 + dy * f + ny * 0.05
        if abs(nx) > 0.5:
            m.block(px, py, z, 0.26, 0.34, 2.4, dark)
            m.block(px - nx * 0.06, py, z - 0.15, 0.12, 0.62, 2.7, stone)
        else:
            m.block(px, py, z, 0.34, 0.26, 2.4, dark)
            m.block(px, py - ny * 0.06, z - 0.15, 0.62, 0.12, 2.7, stone)


def add_corbel_frieze(m, x0, y0, x1, y1, nx, ny, z, brick, lod, *, count=10):
    """Battered machicolation corbel frieze projecting from a wall face."""
    if lod >= 2:
        return
    dx, dy = x1 - x0, y1 - y0
    for i in range(count):
        f = (i + 0.5) / count
        px = x0 + dx * f + nx * 0.30
        py = y0 + dy * f + ny * 0.30
        m.block(px, py, z, 0.78 if abs(nx) > 0.5 else 0.55,
                0.55 if abs(nx) > 0.5 else 0.78, 0.65, brick, top=(0.55, 0.42))
    # continuous overhanging parapet band
    mx, my = (x0 + x1) / 2 + nx * 0.42, (y0 + y1) / 2 + ny * 0.42
    ln = math.hypot(dx, dy)
    m.block(mx, my, z + 0.65, ln if abs(nx) > 0.5 else 0.45,
            0.45 if abs(nx) > 0.5 else ln, 0.55, brick)


def add_arcade_x(m, y, x0, x1, z0, n_bays, brick, stone, dark, lod, *, side=-1):
    """Blind cloister arcade running along X at a fixed Y (pointed arches)."""
    bay = (x1 - x0) / n_bays
    m.block((x0 + x1) / 2, y, z0, (x1 - x0), 0.22, 3.5, dark)
    for i in range(n_bays + 1):
        x = x0 + i * bay
        m.block(x, y + side * 0.30, z0, 0.55, 0.55, 2.7, stone)
        m.block(x, y + side * 0.30, z0 + 2.55, 0.70, 0.70, 0.28, stone)
    if lod < 2:
        for i in range(n_bays):
            xa, xb = x0 + i * bay, x0 + (i + 1) * bay
            xm = (xa + xb) / 2
            n = (4, 3, 2)[lod]
            outline = [(xa + 0.2, z0 + 2.7)]
            outline += [(xa + 0.2 + (bay - 0.4) * t / (2 * n),
                         z0 + 2.7 + 1.0 * math.sin(math.pi * t / (2 * n)))
                        for t in range(n + 1)]
            outline += [(xb - 0.2 - (bay - 0.4) * t / (2 * n),
                         z0 + 2.7 + 1.0 * math.sin(math.pi * t / (2 * n)))
                        for t in range(n, -1, -1)]
            outline += [(xb - 0.2, z0 + 2.7)]
            pts = [(u, y + side * 0.42, zz) for u, zz in outline]
            for a, b in zip(pts, pts[1:] + pts[:1]):
                m.beam(a, b, 0.24, brick, sides=4)
            if lod == 0:
                m.block(xm, y + side * 0.34, z0 + 3.7, 0.34, 0.34, 0.55, stone)
    # Lean-to cloister roof sloping down away from the wall
    m.prism([(x0, y + side * 1.1, z0 + 4.2), (x0, y + side * 0.5, z0 + 4.2),
             (x0, y + side * 0.5, z0 + 5.1)],
            [(x1, y + side * 1.1, z0 + 4.2), (x1, y + side * 0.5, z0 + 4.2),
             (x1, y + side * 0.5, z0 + 5.1)], tile_dark())


def add_arcade_y(m, x, y0, y1, z0, n_bays, brick, stone, dark, lod, *, side=1):
    """Blind cloister arcade running along Y at a fixed X (pointed arches)."""
    bay = (y1 - y0) / n_bays
    m.block(x, (y0 + y1) / 2, z0, 0.22, (y1 - y0), 3.5, dark)
    for i in range(n_bays + 1):
        y = y0 + i * bay
        m.block(x + side * 0.30, y, z0, 0.55, 0.55, 2.7, stone)
        m.block(x + side * 0.30, y, z0 + 2.55, 0.70, 0.70, 0.28, stone)
    if lod < 2:
        for i in range(n_bays):
            ya, yb = y0 + i * bay, y0 + (i + 1) * bay
            ym = (ya + yb) / 2
            n = (4, 3, 2)[lod]
            outline = [(ya + 0.2, z0 + 2.7)]
            outline += [(ya + 0.2 + (bay - 0.4) * t / (2 * n),
                         z0 + 2.7 + 1.0 * math.sin(math.pi * t / (2 * n)))
                        for t in range(n + 1)]
            outline += [(yb - 0.2 - (bay - 0.4) * t / (2 * n),
                         z0 + 2.7 + 1.0 * math.sin(math.pi * t / (2 * n)))
                        for t in range(n, -1, -1)]
            outline += [(yb - 0.2, z0 + 2.7)]
            pts = [(x + side * 0.42, u, zz) for u, zz in outline]
            for a, b in zip(pts, pts[1:] + pts[:1]):
                m.beam(a, b, 0.24, brick, sides=4)
            if lod == 0:
                m.block(x + side * 0.34, ym, z0 + 3.7, 0.34, 0.34, 0.55, stone)
    m.prism([(x + side * 1.1, y0, z0 + 4.2), (x + side * 0.5, y0, z0 + 4.2),
             (x + side * 0.5, y0, z0 + 5.1)],
            [(x + side * 1.1, y1, z0 + 4.2), (x + side * 0.5, y1, z0 + 4.2),
             (x + side * 0.5, y1, z0 + 5.1)], tile_dark())


def tile_dark():
    # Small indirection so the arcade helpers need no material parameter.
    return _TILE_DARK


_TILE_DARK = None


def add_stepped_pinnacles(m, cx, cy, z0, span, rise, brick, stone, lod, *, along_x=True):
    """Crocketed pinnacles on an existing stepped gable."""
    if lod >= 2:
        return
    for s in (-0.36, 0.36):
        px = cx + (s * span if along_x else 0.0)
        py = cy + (0.0 if along_x else s * span)
        m.block(px, py, z0 + rise * 0.36, 0.85, 0.85, 2.0, brick)
        m.block(px, py, z0 + rise * 0.36 + 1.9, 1.0, 1.0, 0.4, stone)
    m.block(cx, cy, z0 + rise, 0.9, 0.9, 2.3, brick)
    m.block(cx, cy, z0 + rise + 2.2, 1.05, 1.05, 0.4, stone)


def add_bridge_arch(m, cx, cy, ang, side, w, z0, h, stone, dark, lod):
    """Pointed masonry arch recess on one side of the Gdanisko bridge."""
    ca, sa = math.cos(ang), math.sin(ang)
    nx, ny = -sa, ca
    ox, oy = cx + nx * side, cy + ny * side

    def p(u, z):
        return (ox + ca * u, oy + sa * u, z)

    n = (4, 3, 2)[lod]
    r = w / 2.0
    outline = [p(-r, z0), p(-r, z0 + h * 0.55)]
    outline += [p(-r * math.cos(math.pi * t / (2 * n)),
                  z0 + h * 0.55 + h * 0.45 * math.sin(math.pi * t / (2 * n)))
                for t in range(n + 1)]
    outline += [p(r * math.cos(math.pi * t / (2 * n)),
                  z0 + h * 0.55 + h * 0.45 * math.sin(math.pi * t / (2 * n)))
                for t in range(n, -1, -1)]
    outline += [p(r, z0)]
    m.add(outline, [tuple(range(len(outline)))], dark)
    edge = [p(-r, z0), p(r, z0), p(r, z0 + h * 0.55)]
    edge += [p(r * math.cos(math.pi * t / (2 * n)),
               z0 + h * 0.55 + h * 0.45 * math.sin(math.pi * t / (2 * n)))
             for t in range(1, n + 1)]
    edge += [p(-r * math.cos(math.pi * t / (2 * n)),
               z0 + h * 0.55 + h * 0.45 * math.sin(math.pi * t / (2 * n)))
             for t in range(1, n + 1)]
    for a, b in zip(edge, edge[1:]):
        m.beam(a, b, 0.22, stone, sides=4)


def build(m, lod):
    global _TILE_DARK
    mats = make_materials()
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    brick_lt = mats["brick_lt"]
    brick_wm = mats["brick_wm"]
    tile = mats["tile"]
    tile_dk = mats["tile_dk"]
    _TILE_DARK = tile_dk
    timber = mats["timber"]
    stone = mats["stone"]
    stone_dk = mats["stone_dk"]
    copper = mats["copper"]
    earth = mats["earth"]
    dark = mats["dark"]

    # --- 1. Outer Defensive Brick Curtain Wall Circuit & Terraced Castle Grounds ---
    # Curtain wall crest steps smoothly from lower Nogat bank (z=-1.5) to upper east moat (z=+3.5)
    n_r = len(OUTER_RING)
    wall_t = 2.6
    # Hidden earth ground plate at BASE+1 to keep relation/6436433 plan fit solid without bright aprons
    m.add([(x, y, BASE) for x, y in OUTER_RING] + [(x, y, BASE + 1.0) for x, y in OUTER_RING],
          [tuple(reversed(range(n_r))), tuple(range(n_r, 2 * n_r))], earth)
    # Build brick outer curtain wall segments with roofed wall-walk (hurdycje)
    for i in range(n_r):
        x0, y0 = OUTER_RING[i]
        x1, y1 = OUTER_RING[(i + 1) % n_r]
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg < 1.0:
            continue
        mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        # Riverfront (+Y > 40) sits on lower Nogat terrace; east moat (-Y) sits higher
        z_top = -0.5 if my > 45.0 else (2.5 if my > -15.0 else 4.0)
        yaw = math.atan2(y1 - y0, x1 - x0)
        ca, sa = math.cos(yaw), math.sin(yaw)
        hl, hw = seg / 2.0 + 0.3, wall_t / 2.0
        corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        low = [(mx + ca * u * hl - sa * v * hw, my + sa * u * hl + ca * v * hw, BASE) for u, v in corners]
        high = [(mx + ca * u * hl - sa * v * hw, my + sa * u * hl + ca * v * hw, z_top) for u, v in corners]
        m.prism(low, high, brick)
        # Red-tile wall-walk coping roof along curtain walls
        top_r = [(mx + ca * u * hl - sa * v * 0.25, my + sa * u * hl + ca * v * 0.25, z_top + 1.8) for u, v in corners]
        m.prism(high, top_r, tile)
        if lod < 2 and seg > 8.0:
            # Small crenellation merlons along the outer wall-walk
            n_m = max(1, int(seg / 8.0))
            for k in range(n_m):
                f = (k + 0.5) / n_m
                px, py = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
                m.block(px + sa * wall_t * 0.5, py - ca * wall_t * 0.5,
                        z_top, 1.1, 0.8, 1.4, brick)

    # Muted courtyard ground slabs inside High Castle & Middle Castle (no terrain poke-through)
    m.block(-32.0, -28.0, -3.0, 56.0, 56.0, 3.0, earth)   # High Castle courtyard (z = 0.0)
    m.block(84.0, -28.0, -5.0, 82.0, 74.0, 2.5, earth)   # Middle Castle courtyard (z = -2.5)

    # --- 2. HIGH CASTLE (Zamek Wysoki, x=-68..+2, y=-62..+6) ---
    # 4-wing brick monastic convent enclosing inner courtyard (-50..-14, -44..-12)
    hc_eave = 19.5
    hc_rise = 12.5
    # West wing (facing Nogat, x=-68..-10, y=-12..+6)
    m.block(-34.0, -3.0, BASE, 68.0, 16.5, -BASE + hc_eave, brick)
    add_gable_roof(m, -34.0, -3.0, hc_eave, 68.4, 17.0, hc_rise, True, tile, hip_frac=0.96)
    add_lancet_row(m, -63.0, 5.3, -4.0, 5.3, 0.0, 1.0, 5.5, 8, 1.9, 4.0,
                   stone, dark, lod)
    add_lancet_row(m, -63.0, 5.3, -4.0, 5.3, 0.0, 1.0, 12.0, 8, 1.9, 4.0,
                   stone, dark, lod)
    add_arrow_slits(m, -63.0, 5.3, -4.0, 5.3, 0.0, 1.0, 16.4, 8, stone, dark, lod)
    # South wing (x=-68..-50, y=-62..+5)
    m.block(-59.0, -29.0, BASE, 17.5, 65.0, -BASE + hc_eave, brick)
    add_gable_roof(m, -59.0, -29.0, hc_eave, 65.4, 18.0, hc_rise, False, tile, hip_frac=0.96)
    add_lancet_row(m, -67.7, -56.0, -67.7, -8.0, -1.0, 0.0, 5.5, 6, 1.9, 4.0,
                   stone, dark, lod)
    add_lancet_row(m, -67.7, -56.0, -67.7, -8.0, -1.0, 0.0, 12.0, 6, 1.9, 4.0,
                   stone, dark, lod)
    add_gothic_gable_wall(m, -59.0, -61.5, hc_eave, 17.8, 1.3, hc_rise + 1.8, True, brick_lt, brick_dk, lod)
    add_gothic_gable_wall(m, -59.0, 5.2, hc_eave, 17.8, 1.3, hc_rise + 1.8, True, brick_lt, brick_dk, lod)
    add_stepped_pinnacles(m, -59.0, -61.5, hc_eave, 17.8, hc_rise + 1.8, brick_dk, stone, lod)
    # East wing (x=-66..+2, y=-62..-44)
    m.block(-32.0, -53.0, BASE, 66.0, 17.5, -BASE + hc_eave, brick)
    add_gable_roof(m, -32.0, -53.0, hc_eave, 66.4, 18.0, hc_rise, True, tile, hip_frac=0.96)
    add_lancet_row(m, -62.0, -61.6, -2.0, -61.6, 0.0, -1.0, 5.5, 8, 1.9, 4.0,
                   stone, dark, lod)
    add_lancet_row(m, -62.0, -61.6, -2.0, -61.6, 0.0, -1.0, 12.0, 8, 1.9, 4.0,
                   stone, dark, lod)
    # North wing (connecting toward Middle Castle, x=-16..+2, y=-62..+5)
    m.block(-7.0, -29.0, BASE, 17.5, 65.0, -BASE + hc_eave, brick)
    add_gable_roof(m, -7.0, -29.0, hc_eave, 65.4, 18.0, hc_rise, False, tile, hip_frac=0.96)
    add_lancet_row(m, 1.9, -56.0, 1.9, -8.0, 1.0, 0.0, 5.5, 6, 1.9, 4.0,
                   stone, dark, lod)
    add_lancet_row(m, 1.9, -56.0, 1.9, -8.0, 1.0, 0.0, 12.0, 6, 1.9, 4.0,
                   stone, dark, lod)
    add_gothic_gable_wall(m, -7.0, 5.2, hc_eave, 17.8, 1.3, hc_rise + 1.8, True, brick_lt, brick_dk, lod)
    add_stepped_pinnacles(m, -7.0, 5.2, hc_eave, 17.8, hc_rise + 1.8, brick_dk, stone, lod)

    # 2a. Cloister arcades (kruzganki) around the High Castle courtyard
    if lod < 2:
        add_arcade_x(m, -11.0, -49.0, -17.0, 0.0, 5, brick, stone, dark, lod, side=-1)
        add_arcade_x(m, -44.0, -49.0, -17.0, 0.0, 5, brick, stone, dark, lod, side=1)
        add_arcade_y(m, -50.0, -43.0, -12.0, 0.0, 5, brick, stone, dark, lod, side=1)
        add_arcade_y(m, -16.0, -43.0, -12.0, 0.0, 5, brick, stone, dark, lod, side=-1)

    # 2b. Church of the Blessed Virgin Mary (projecting NE choir, x=-10..+24, y=-76..-48)
    m.block(6.0, -61.0, BASE, 32.0, 19.0, -BASE + 22.0, brick_lt)
    add_gable_roof(m, 6.0, -61.0, 22.0, 32.4, 19.6, 13.0, True, tile, hip_frac=0.94)
    section(m, 22.0, -61.0, [(BASE, 9.4), (22.0, 9.4)], brick_lt, 6)
    section(m, 22.0, -61.0, [(22.0, 9.6), (34.8, 0.25)], tile, 6)
    add_gothic_gable_wall(m, -9.8, -61.0, 22.0, 19.4, 1.3, 14.2, False, brick_lt, brick_dk, lod)
    add_stepped_pinnacles(m, -9.8, -61.0, 22.0, 19.4, 14.2, brick_dk, stone, lod, along_x=False)
    add_lancet_row(m, -6.0, -70.6, 18.0, -70.6, 0.0, -1.0, 6.0, 5, 2.3, 11.0,
                   stone, dark, lod, lights=2)
    add_lancet_row(m, -6.0, -51.4, 18.0, -51.4, 0.0, 1.0, 6.0, 5, 2.3, 8.0,
                   stone, dark, lod, lights=2)
    if lod < 2:
        # Great traceried east choir window on the polygonal apse
        lancet(m, face(31.4, -61.0, 6.0, 1, 0), 5.4, 12.0, dark, stone, lod, lights=3)
        # Brick kiln-varied banding across the church flanks
        for zs in (5.0, 13.0, 20.0):
            m.block(6.0, -61.0, zs, 32.05, 19.05, 0.55, brick_wm)

    # 2c. High Castle Main Keep Tower (Wieza Glowna, x=-13, y=-51, rising to 52 m!)
    # Massive crenellated brick watchtower dominating Malbork's skyline (malbork_flickr1.jpg!)
    kx, ky = -13.5, -51.5
    m.block(kx, ky, BASE, 12.8, 12.8, -BASE + 40.5, brick)
    m.block(kx, ky, 40.2, 13.6, 13.6, 1.2, brick_dk)
    # Battered machicolation corbel frieze under the watch stage
    if lod < 2:
        for side in (-1, 1):
            add_corbel_frieze(m, kx + side * 6.4, ky - 6.4, kx + side * 6.4, ky + 6.4,
                              side, 0.0, 39.9, brick_dk, lod, count=7)
            add_corbel_frieze(m, kx - 6.4, ky + side * 6.4, kx + 6.4, ky + side * 6.4,
                              0.0, side, 39.9, brick_dk, lod, count=7)
    # Upper crenellated watch stage (41.4 .. 49.5 m)
    m.block(kx, ky, 41.4, 10.6, 10.6, 8.2, brick_lt)
    m.block(kx, ky, 49.4, 11.4, 11.4, 0.9, brick_dk)
    if lod < 2:
        # Tall arched watch openings and arrow slits on the upper stage
        for dx, dy, nx, ny in ((0, 5.35, 0, 1), (0, -5.35, 0, -1),
                               (5.35, 0, 1, 0), (-5.35, 0, -1, 0)):
            m.block(kx + dx, ky + dy, 43.0, 1.5 if nx else 0.3, 0.3 if nx else 1.5,
                    4.4, dark)
            m.block(kx + dx + nx * 0.1, ky + dy + ny * 0.1, 42.8,
                    1.9 if nx else 0.16, 0.16 if nx else 1.9, 0.4, stone)
    # Corner merlons & crenellations atop the Main Tower (49.5..51.8 m)
    if lod < 2:
        for dx in (-4.8, 0.0, 4.8):
            for dy in (-4.8, 4.8):
                m.block(kx + dx, ky + dy, 50.3, 1.6, 1.1, 1.6, brick)
        for dy in (-1.8, 1.8):
            for dx in (-4.8, 4.8):
                m.block(kx + dx, ky + dy, 50.3, 1.1, 1.6, 1.6, brick)
        for u in (-2.4, 2.4):
            for dx, dy, wx, wy in ((u, -5.4, 1.4, 0.3), (u, 5.4, 1.4, 0.3),
                                   (-5.4, u, 0.3, 1.4), (5.4, u, 0.3, 1.4)):
                m.block(kx + dx, ky + dy, 43.2, wx, wy, 3.6, dark)
        # Four corner turret spires climbing the watch stage
        n_t = (8, 6, 5)[lod]
        for sx in (-1, 1):
            for sy in (-1, 1):
                tx, ty = kx + sx * 4.6, ky + sy * 4.6
                section(m, tx, ty, [(41.4, 1.15), (45.5, 1.05)], brick, n_t)
                section(m, tx, ty, [(45.3, 1.3), (47.0, 1.05), (50.6, 0.12)], tile, n_t)

    # 2d. Gdanisko / Dansker Tower (x=-92, y=+23.5, massive freestanding brick tower!)
    # Connected to High Castle by the tall arched defensive gallery bridge (x=-85..-58, y=+6..+18)
    dx_t, dy_t = -92.0, 23.5
    m.block(dx_t, dy_t, BASE, 14.5, 15.0, -BASE + 16.5, brick_dk)
    if lod < 2:
        for side in (-1, 1):
            add_corbel_frieze(m, dx_t + side * 7.25, dy_t - 7.5, dx_t + side * 7.25,
                              dy_t + 7.5, side, 0.0, 16.0, brick, lod, count=6)
            add_corbel_frieze(m, dx_t - 7.25, dy_t + side * 7.5, dx_t + 7.25,
                              dy_t + side * 7.5, 0.0, side, 16.0, brick, lod, count=6)
        add_arrow_slits(m, dx_t - 5.0, dy_t + 7.6, dx_t + 5.0, dy_t + 7.6,
                        0.0, 1.0, 8.0, 4, stone, dark, lod)
    m.block(dx_t, dy_t, 16.2, 15.6, 16.0, 3.8, brick)  # overhanging machicolated top storey
    m.block(dx_t, dy_t, 20.0, 16.0, 16.4, 12.2, tile, top=(4.5, 0.4))
    add_lancet_row(m, dx_t - 6.0, dy_t + 8.1, dx_t + 6.0, dy_t + 8.1, 0.0, 1.0,
                   17.0, 4, 1.3, 2.0, stone, dark, lod, lights=1)
    # Tall brick arched gallery bridge linking Gdanisko to High Castle
    byaw = math.atan2(6.0 - 20.0, -56.0 - (-85.0))
    ca, sa = math.cos(byaw), math.sin(byaw)
    bmx, bmy = -71.0, 13.0
    blen, bw = 34.0, 5.2
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    # Bridge gallery upper deck (z = 11..16.5 m) + steep tile roof (16.5..21.5 m)
    low = [(bmx + ca * u * blen / 2 - sa * v * bw / 2, bmy + sa * u * blen / 2 + ca * v * bw / 2, 11.0) for u, v in corners]
    high = [(bmx + ca * u * blen / 2 - sa * v * bw / 2, bmy + sa * u * blen / 2 + ca * v * bw / 2, 16.5) for u, v in corners]
    top_b = [(bmx + ca * u * blen / 2 - sa * v * 0.2, bmy + sa * u * blen / 2 + ca * v * 0.2, 21.5) for u, v in corners]
    m.prism(low, high, brick)
    m.prism(high, top_b, tile)
    # Four heavy brick bridge piers descending to BASE
    for f in (-0.36, -0.12, 0.12, 0.36):
        px, py = bmx + ca * f * blen, bmy + sa * f * blen
        m.block(px, py, BASE, 3.8, 4.6, -BASE + 12.0, brick_dk)
    # Five pointed arch recesses on each face of the bridge (5-arch silhouette)
    if lod < 2:
        for side in (-1, 1):
            for f in (-0.40, -0.20, 0.0, 0.20, 0.40):
                px = bmx + ca * f * blen
                py = bmy + sa * f * blen
                add_bridge_arch(m, px, py, byaw, side * (bw / 2 + 0.03),
                                3.2, 11.2, 4.8, stone, dark, lod)

    # --- 3. GRAND MASTER'S PALACE (Palac Wielkich Mistrzow, x=+27..+53, y=-2..+52) ---
    # Jewel of secular Brick Gothic overlooking the Nogat (left of malbork_flickr1.jpg!)
    gx, gy = 40.0, 26.0
    m.block(gx, gy, BASE, 25.5, 50.0, -BASE + 21.0, brick_lt)
    # Tall slender Gothic facade buttress piers along the Nogat riverfront (+Y = +51 m)
    if lod < 2:
        for bx in (29.5, 34.0, 38.5, 43.0, 47.5, 51.5):
            m.block(bx, 51.4, BASE, 1.35, 1.9, -BASE + 21.2, brick)
        # Tall stone-tracery Refectory bays between the piers
        for bx in (31.75, 36.25, 40.75, 45.25, 49.5):
            lancet(m, face(bx, 51.12, 5.8, 0, 1), 2.5, 11.0, dark, stone, lod, lights=3)
    # Overhanging machicolated wall-walk cornice & huge steep hipped terracotta roof (to 35 m!)
    if lod < 2:
        add_corbel_frieze(m, 27.8, 51.4, 52.0, 51.4, 0.0, 1.0, 20.4, brick_dk, lod, count=12)
    m.block(gx, gy, 20.6, 26.8, 51.4, 1.2, brick_dk)
    add_gable_roof(m, gx, gy, 21.8, 52.0, 27.2, 13.5, False, tile, hip_frac=0.52)
    # Slender corner watch turret on the Palace riverfront (visible in malbork_nogat.jpg!)
    section(m, 27.5, 50.5, [(BASE, 3.6), (22.5, 3.6), (24.5, 4.1)], brick, (12, 8, 6)[lod])
    section(m, 27.5, 50.5, [(24.5, 4.2), (33.0, 0.15)], tile, (12, 8, 6)[lod])
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8
            m.block(27.5 + 3.55 * math.cos(a), 50.5 + 3.55 * math.sin(a), 6.0,
                    0.4, 0.4, 3.6, dark)
        add_corbel_frieze(m, 24.0, 50.5, 31.0, 50.5, 0.0, 1.0, 21.8, brick_dk, lod, count=5)

    # --- 4. MIDDLE CASTLE (Zamek Sredni, x=+38..+130, y=-80..+24) ---
    mc_eave = 15.5
    mc_rise = 10.5
    # West Wing — Grand Refectory (x=+52..+130, y=+1..+24)
    m.block(91.0, 12.5, BASE, 78.0, 21.5, -BASE + mc_eave + 1.5, brick)
    add_gable_roof(m, 91.0, 12.5, mc_eave + 1.5, 78.6, 22.0, mc_rise + 1.0, True, tile, hip_frac=0.95)
    add_gothic_gable_wall(m, 130.0, 12.5, mc_eave + 1.5, 21.8, 1.3, mc_rise + 2.2, False, brick_lt, brick_dk, lod)
    add_stepped_pinnacles(m, 130.0, 12.5, mc_eave + 1.5, 21.8, mc_rise + 2.2, brick_dk, stone, lod, along_x=False)
    add_lancet_row(m, 58.0, 23.4, 124.0, 23.4, 0.0, 1.0, 4.5, 8, 2.0, 4.2,
                   stone, dark, lod)
    add_lancet_row(m, 58.0, 23.4, 124.0, 23.4, 0.0, 1.0, 10.2, 8, 2.0, 4.2,
                   stone, dark, lod)
    # East Wing — Infirmary & Guest Quarters (x=+38..+130, y=-80..-60)
    m.block(84.0, -70.0, BASE, 91.0, 18.5, -BASE + mc_eave, brick)
    add_gable_roof(m, 84.0, -70.0, mc_eave, 91.4, 19.0, mc_rise, True, tile, hip_frac=0.95)
    add_gothic_gable_wall(m, 129.5, -70.0, mc_eave, 18.8, 1.2, mc_rise + 1.8, False, brick_lt, brick_dk, lod)
    add_gothic_gable_wall(m, 38.5, -70.0, mc_eave, 18.8, 1.2, mc_rise + 1.8, False, brick_lt, brick_dk, lod)
    add_stepped_pinnacles(m, 129.5, -70.0, mc_eave, 18.8, mc_rise + 1.8, brick_dk, stone, lod, along_x=False)
    add_stepped_pinnacles(m, 38.5, -70.0, mc_eave, 18.8, mc_rise + 1.8, brick_dk, stone, lod, along_x=False)
    add_lancet_row(m, 42.0, -79.2, 126.0, -79.2, 0.0, -1.0, 4.5, 8, 2.0, 4.2,
                   stone, dark, lod)
    add_lancet_row(m, 42.0, -79.2, 126.0, -79.2, 0.0, -1.0, 10.2, 8, 2.0, 4.2,
                   stone, dark, lod)
    # North Closing Wing / Gatehouse Range (x=+114..+130, y=-62..+5)
    m.block(122.0, -28.0, BASE, 16.0, 68.0, -BASE + 13.5, brick)
    add_gable_roof(m, 122.0, -28.0, 13.5, 68.4, 16.4, 8.5, False, tile, hip_frac=0.92)
    # Middle Castle courtyard cloister arcade
    if lod < 2:
        add_arcade_x(m, 1.0, 54.0, 112.0, -2.5, 6, brick, stone, dark, lod, side=-1)
        add_arcade_x(m, -60.0, 54.0, 112.0, -2.5, 6, brick, stone, dark, lod, side=1)
        add_arcade_y(m, 113.5, -59.0, -0.5, -2.5, 5, brick, stone, dark, lod, side=-1)

    # --- 5. ICONIC PERIMETER TOWERS ON THE NOGAT & MOAT ---
    # 5a. Twin Bridge Gate Towers (Baszty Mostowe, x=-35 & -16, y=+83 — dead center in malbork_nogat.jpg!)
    n_t = (16, 12, 8)[lod]
    for bx in (-35.5, -16.0):
        section(m, bx, 83.2, [(BASE, 5.4), (-10.0, 5.2), (1.8, 5.0)], brick, n_t)
        section(m, bx, 83.2, [(1.6, 5.3), (2.3, 5.3)], brick_dk, n_t)
        # Tall steep conical terracotta roofs (z = 2.3 .. 14.8 m, 24 m above Nogat riverbank!)
        section(m, bx, 83.2, [(2.3, 5.5), (14.8, 0.15)], tile, n_t)
        if lod < 2:
            # Machicolated corbel ring and arrow slits under the roof
            for k in range(10):
                a = math.tau * k / 10
                m.block(bx + 5.05 * math.cos(a), 83.2 + 5.05 * math.sin(a), 1.4,
                        0.6, 0.6, 0.7, brick_dk, top=(0.4, 0.4))
            for k in range(4):
                a = math.tau * k / 4 + math.pi / 4
                m.block(bx + 5.0 * math.cos(a), 83.2 + 5.0 * math.sin(a), -4.0,
                        0.4, 0.4, 2.0, dark)
    # Connecting brick gatehouse arch between the twin Bridge Towers
    m.block(-25.8, 81.5, BASE, 10.5, 6.5, -BASE + 3.2, brick_dk)
    m.block(-25.8, 81.5, 3.2, 11.0, 7.0, 3.2, tile, top=(10.5, 0.3))
    if lod < 2:
        # Pointed portcullis arch on the outward (Nogat) face
        lancet(m, face(-25.8, 84.72, -0.5, 0, 1), 4.2, 5.0, dark, stone, lod, lights=2)
        m.block(-25.8, 84.78, -0.8, 4.8, 0.4, 0.5, stone_dk)
        for u in (-1.2, -0.4, 0.4, 1.2):
            m.beam((-25.8 + u, 84.85, 0.2), (-25.8 + u, 84.85, 4.2), 0.12,
                   stone_dk, sides=4)

    # 5b. Perimeter Corner Bastion Towers (Sperlinek, Dietricha, Klesza, NE bastion)
    for tx, ty, r_t, z_eave, z_tip, is_round in [
        (-122.0, 5.5, 5.0, 8.5, 17.5, False),    # Baszta Sperlinek (SW)
        (-70.0, -77.0, 4.4, 11.0, 19.5, False),  # Baszta Dietricha (SE)
        (22.5, -72.0, 5.5, 13.5, 22.5, False),   # Wieza Klesza (East)
        (114.5, 67.5, 5.2, 5.5, 15.5, True),     # NW Nogat bastion tower
        (138.5, 21.0, 4.5, 9.5, 17.0, True),     # North moat flank tower
        (138.5, -73.5, 4.5, 11.0, 18.5, False),  # NE corner tower
    ]:
        if is_round:
            section(m, tx, ty, [(BASE, r_t), (z_eave, r_t)], brick, n_t)
            section(m, tx, ty, [(z_eave, r_t * 1.08), (z_tip, 0.15)], tile, n_t)
            if lod < 2:
                for k in range(6):
                    a = math.tau * k / 6
                    m.block(tx + r_t * 0.98 * math.cos(a), ty + r_t * 0.98 * math.sin(a),
                            z_eave - 4.0, 0.35, 0.35, 1.8, dark)
        else:
            m.block(tx, ty, BASE, r_t * 1.85, r_t * 1.85, -BASE + z_eave, brick)
            m.block(tx, ty, z_eave, r_t * 2.0, r_t * 2.0, z_tip - z_eave, tile, top=(0.25, 0.25))
            if lod < 2:
                add_arrow_slits(m, tx - r_t * 0.7, ty - r_t * 0.93, tx + r_t * 0.7,
                                ty - r_t * 0.93, 0.0, -1.0, z_eave - 6.0, 2,
                                stone, dark, lod)
                add_arrow_slits(m, tx - r_t * 0.7, ty + r_t * 0.93, tx + r_t * 0.7,
                                ty + r_t * 0.93, 0.0, 1.0, z_eave - 6.0, 2,
                                stone, dark, lod)


if __name__ == "__main__":
    export("malbork-castle", SIZE, build, grade=(-32.0, -28.0))
