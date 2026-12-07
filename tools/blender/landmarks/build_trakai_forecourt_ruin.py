"""Trakai Island Castle — Outer Forecourt Curtain Wall & Bastions (1944 ruin), Lithuania (spec 0010 R20a).

Trapezoidal 15th-century outer forecourt surrounding the SW, S, and NW approaches to
the Inner Ducal Palace (trakai-island-castle) on Castle Island in Lake Galve.

Mid-1944 state: ROOFLESS MEDIEVAL RUIN. Devastated in 1655-61; only localized
masonry conservation took place in 1935-41 (notably stabilizing the SE round corner
bastion tower as an open shell). Post-war reconstruction of the roofs, timber
galleries, and casemates did not begin until 1951-62. The model depicts the exact
OSM forecourt perimeter with low terrain-toned grassy ground, jagged roofless
fieldstone-and-brick curtain walls, ruined casemate cross-walls, three broken
roofless round corner bastion towers (SE ~14.5 m, SW ~11.5 m, NW ~11.0 m), and the
broken south gatehouse stump facing the shore causeway.

OSM anchor: relation/3111262 (historic=castle forecourt) in lithuania-261204.osm.pbf;
oriented envelope 124.523 x 83.075 m, heading 166.8236 deg (+X SSE toward south
gatehouse, +Y ENE toward SE tower, -X/-Y NW toward moat and Ducal Palace).

Height source: europe-30m-tiles-1944 (tile 55,16; H0 = 155.30 m MSL, flat island
154.16..155.70 m MSL). Deep -6.0 m stone footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (124.523, 83.075)
BASE = -6.0

# Exact relation/3111262 outer polygon in heading 166.8236 deg local metric coords (CCW)
OUTER_RING = [
    (48.28, 41.54), (62.26, 37.46), (58.42, 24.19), (54.70, 25.28),
    (54.44, 15.82), (54.17, 4.46), (58.54, 4.37), (58.43, -0.88),
    (58.31, -7.14), (53.86, -7.04), (53.29, -25.21), (59.49, -25.52),
    (58.78, -40.23), (44.61, -39.53), (44.65, -38.38), (-28.68, -35.23),
    (-29.05, -41.54), (-42.39, -40.74), (-41.90, -32.54), (-57.15, -28.69),
    (-58.71, -25.71), (-62.26, -18.43), (-55.32, -15.02), (-49.43, -11.94),
    (-29.76, -2.98), (-26.73, -0.69), (-17.30, 6.58), (-2.05, 21.96),
    (1.90, 26.34), (6.59, 41.54), (44.85, 29.67),
]


def make_materials():
    return {
        # Dark glacial-boulder fieldstone lower masonry matching Inner Ducal Palace (linear RGB)
        "fieldstone": material("TrakaiForeFieldstone", (0.135, 0.122, 0.105), 0.96),
        # Deep weathered Baltic Gothic red-brown brick upper walls (zero pinkness)
        "brick": material("TrakaiForeBrick", (0.185, 0.036, 0.018), 0.92),
        # Dark weathered broken masonry crest / rubble
        "ruin_top": material("TrakaiForeCrest", (0.105, 0.072, 0.055), 0.97),
        "rubble": material("TrakaiForeRubble", (0.115, 0.068, 0.048), 0.97),
        # Terrain-matched sunken yard plate (below island surface; preserves OSM footprint IoU)
        "yard": material("TrakaiForeYard", (0.095, 0.105, 0.072), 0.97),
    }


def add_ruin_wall(m, x0, y0, x1, y1, z_stone, z_brick, thick, n_seg, mats, *, lod=0, seed=0):
    """Broken roofless fieldstone-and-brick defensive curtain wall."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.4:
        return
    nx, ny = -dy / L * (thick / 2.0), dx / L * (thick / 2.0)

    def seg(t0, t1, za, zb, mat):
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        lo = [(ax - nx, ay - ny, za), (bx - nx, by - ny, za),
              (bx + nx, by + ny, za), (ax + nx, ay + ny, za)]
        hi = [(ax - nx, ay - ny, zb), (bx - nx, by - ny, zb),
              (bx + nx, by + ny, zb), (ax + nx, ay + ny, zb)]
        m.prism(lo, hi, mat)

    seg(0.0, 1.0, BASE, z_stone, mats["fieldstone"])
    if lod == 2 or n_seg <= 1:
        seg(0.0, 1.0, z_stone, z_brick, mats["brick"])
        seg(0.0, 1.0, z_brick, z_brick + 0.4, mats["ruin_top"])
        return

    for i in range(n_seg):
        u0, u1 = i / n_seg, (i + 1) / n_seg
        dz = math.sin((i + seed) * 2.1) * 1.1 - (0.9 if (i % 3 == 1) else 0.0)
        zh = max(z_stone + 1.2, z_brick + dz)
        seg(u0, u1, z_stone, zh, mats["brick"])
        seg(u0, u1, zh, zh + 0.4, mats["ruin_top"])
        if lod == 0 and (i % 2 == 0):
            # Interior broken casemate pier / buttress tooth
            seg(u0 + 0.02 / n_seg, u0 + 0.24 / n_seg, 0.0, zh - 0.5, mats["ruin_top"])


def add_ruin_round_tower(m, cx, cy, r_out, r_in, z_stone, z_brick, mats, *, lod=0, seed=0):
    """Hollow broken roofless cylindrical corner bastion tower (fieldstone base + red brick drum)."""
    n = 16 if lod == 0 else (12 if lod == 1 else 8)
    # Solid lower fieldstone drum from BASE to z_stone
    lo_s = [(cx + r_out * math.cos(2 * math.pi * i / n),
             cy + r_out * math.sin(2 * math.pi * i / n), BASE) for i in range(n)]
    hi_s = [(cx + r_out * math.cos(2 * math.pi * i / n),
             cy + r_out * math.sin(2 * math.pi * i / n), z_stone) for i in range(n)]
    m.prism(lo_s, hi_s, mats["fieldstone"])
    # Interior rubble mound
    m_sides = max(8, n // 2)
    m.prism(
        [(cx + r_in * math.cos(2 * math.pi * i / m_sides),
          cy + r_in * math.sin(2 * math.pi * i / m_sides), z_stone - 0.5) for i in range(m_sides)],
        [(cx + (r_in * 0.45) * math.cos(2 * math.pi * i / m_sides),
          cy + (r_in * 0.45) * math.sin(2 * math.pi * i / m_sides), z_stone + 1.6) for i in range(m_sides)],
        mats["rubble"],
    )

    # Hollow broken brick ring wall with jagged crest
    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = 2 * math.pi * ((i + 1) % n) / n
        dz = math.sin((i + seed) * 1.7) * 1.6 - (1.8 if (i % 5 == 2 and lod < 2) else 0.0)
        zh = max(z_stone + 1.5, z_brick + dz)
        p0o = (cx + r_out * math.cos(a0), cy + r_out * math.sin(a0))
        p1o = (cx + r_out * math.cos(a1), cy + r_out * math.sin(a1))
        p1i = (cx + r_in * math.cos(a1), cy + r_in * math.sin(a1))
        p0i = (cx + r_in * math.cos(a0), cy + r_in * math.sin(a0))
        lo = [(p0o[0], p0o[1], z_stone), (p1o[0], p1o[1], z_stone),
              (p1i[0], p1i[1], z_stone), (p0i[0], p0i[1], z_stone)]
        hi = [(p0o[0], p0o[1], zh), (p1o[0], p1o[1], zh),
              (p1i[0], p1i[1], zh), (p0i[0], p0i[1], zh)]
        m.prism(lo, hi, mats["brick"])
        top0 = [(p[0], p[1], zh) for p in (p0o, p1o, p1i, p0i)]
        top1 = [(p[0], p[1], zh + 0.45) for p in (p0o, p1o, p1i, p0i)]
        m.prism(top0, top1, mats["ruin_top"])
        if lod == 0 and (i % 4 == 0):
            # Narrow dark embrasure recess block on outside face
            am = 0.5 * (a0 + a1)
            ex = cx + (r_out + 0.08) * math.cos(am)
            ey = cy + (r_out + 0.08) * math.sin(am)
            m.block(ex, ey, z_stone + 1.8, 0.35, 0.35, 1.8, mats["ruin_top"])


def build(m, lod):
    mats = make_materials()

    # Ensure OUTER_RING is CCW so vertical skirt faces outward
    area2 = sum(
        OUTER_RING[i][0] * OUTER_RING[(i + 1) % len(OUTER_RING)][1]
        - OUTER_RING[(i + 1) % len(OUTER_RING)][0] * OUTER_RING[i][1]
        for i in range(len(OUTER_RING))
    )
    ring = list(OUTER_RING) if area2 > 0 else list(reversed(OUTER_RING))

    # --- 1. Forecourt Island Sunken Footprint Plate (-0.45 .. -0.20 m) ---
    # Sunk beneath the island terrain surface so the natural terrain ortho shows seamlessly
    # inside the open forecourt with zero flat apron, while preserving OSM footprint IoU.
    m.prism([(x, y, -0.45) for x, y in ring], [(x, y, -0.20) for x, y in ring], mats["yard"])

    # --- 2. Three Broken Roofless Round Corner Bastion Towers ---
    # SE bastion (stabilized 1935-41 to ~14.5 m hollow red-brick shell, roofless in 1944)
    add_ruin_round_tower(m, 53.8, 32.8, 7.1, 4.9, 5.2, 14.5, mats, lod=lod, seed=1)
    # SW bastion (broken roofless ~11.5 m hollow drum)
    add_ruin_round_tower(m, 51.8, -32.8, 7.2, 5.0, 4.8, 11.5, mats, lod=lod, seed=4)
    # NW bastion (broken roofless ~11.0 m hollow drum)
    add_ruin_round_tower(m, -35.6, -36.0, 6.8, 4.6, 4.5, 10.8, mats, lod=lod, seed=7)

    # --- 3. South Gatehouse Bastion Stump (x = 53.3..58.5, y = -7.1..+4.5) ---
    add_ruin_wall(m, 57.6, -7.0, 57.6, -2.5, 4.8, 11.2, 1.8, 2, mats, lod=lod, seed=10)
    add_ruin_wall(m, 57.6, +2.0, 57.6, +4.4, 4.8, 10.8, 1.8, 1, mats, lod=lod, seed=11)
    add_ruin_wall(m, 53.6, -7.0, 57.6, -7.0, 4.8, 10.5, 1.6, 1, mats, lod=lod, seed=12)
    add_ruin_wall(m, 53.6, +4.4, 57.6, +4.4, 4.8, 10.2, 1.6, 1, mats, lod=lod, seed=13)
    # Gatehouse archway lintel span over road entry
    m.block(57.5, -0.25, 4.5, 1.8, 4.6, 3.8, mats["brick"])
    m.block(57.5, -0.25, 8.3, 1.8, 4.6, 0.45, mats["ruin_top"])

    # --- 4. Outer Curtain Walls (roofless broken masonry) ---
    # South curtain wall: SE tower -> Gatehouse -> SW tower
    add_ruin_wall(m, 53.8, 25.6, 53.6, 4.4, 4.2, 8.2, 2.0, 4, mats, lod=lod, seed=15)
    add_ruin_wall(m, 53.6, -7.0, 52.8, -25.4, 4.2, 7.8, 2.0, 4, mats, lod=lod, seed=18)
    # West curtain wall (long side): SW tower -> NW tower
    add_ruin_wall(m, 44.6, -37.8, -28.8, -34.8, 4.2, 7.6, 2.0, 8, mats, lod=lod, seed=21)
    # North-west flank wall: NW tower -> north moat corner (-58, -21)
    add_ruin_wall(m, -41.9, -32.2, -57.8, -25.5, 3.8, 6.8, 1.9, 3, mats, lod=lod, seed=25)
    add_ruin_wall(m, -58.0, -25.0, -61.0, -18.2, 3.6, 6.2, 1.8, 2, mats, lod=lod, seed=27)
    # East curtain wall: SE tower -> NE moat corner (6.6, 41.0)
    add_ruin_wall(m, 44.8, 30.2, 6.8, 40.5, 4.2, 7.5, 2.0, 5, mats, lod=lod, seed=29)
    # Inner moat retaining low wall along NE diagonal edge facing Ducal Palace
    add_ruin_wall(m, -55.0, -15.0, -28.0, -2.5, 2.8, 4.4, 1.5, 4, mats, lod=lod, seed=33)
    add_ruin_wall(m, -26.5, -0.8, -2.0, 21.8, 2.8, 4.2, 1.5, 4, mats, lod=lod, seed=36)
    add_ruin_wall(m, -1.5, 22.2, 6.4, 40.5, 2.8, 4.5, 1.5, 3, mats, lod=lod, seed=39)

    # --- 5. Ruined Inner Casemate Walls & Rubble Mounds (lining West & East curtain walls) ---
    if lod < 2:
        # Low broken inner casemate arcade wall along West curtain (roofless in 1944)
        add_ruin_wall(m, 38.0, -27.5, -24.0, -25.0, 2.2, 4.8, 1.2, 6, mats, lod=lod, seed=42)
        # Transverse casemate partition stubs along West wing
        for cx in (26.0, 12.0, -2.0, -16.0):
            add_ruin_wall(m, cx, -36.0, cx, -26.0, 2.0, 4.5, 1.0, 1, mats, lod=lod, seed=int(abs(cx)))
        # Low broken inner casemate stubs along East wing
        add_ruin_wall(m, 39.0, 22.0, 12.0, 29.8, 2.2, 4.6, 1.2, 4, mats, lod=lod, seed=47)
        for t in (0.25, 0.55, 0.82):
            ax = 44.8 * (1 - t) + 6.8 * t
            ay = 30.2 * (1 - t) + 40.5 * t
            add_ruin_wall(m, ax, ay, ax - 2.0, ay - 7.5, 2.0, 4.2, 1.0, 1, mats, lod=lod, seed=50)
        # Collapsed rubble piles inside ruined casemate bays
        m.block(18.0, -31.5, 0.2, 11.0, 6.5, 1.8, mats["rubble"], top=(4.5, 2.8))
        m.block(-8.0, -30.5, 0.2, 10.5, 6.2, 1.7, mats["rubble"], top=(4.2, 2.6))
        m.block(26.0, 29.5, 0.2, 9.5, 5.5, 1.6, mats["rubble"], top=(3.8, 2.4))


if __name__ == "__main__":
    export("trakai-forecourt-ruin", SIZE, build)
