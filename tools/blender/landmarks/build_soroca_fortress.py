"""Soroca Fortress (Cetatea Soroca) — mid-1944 roofless state (spec 0010 R20b/R30c followup, ukraine-west-1944).

1543–46 Dniester stone fortress built under Moldavian prince Petru Rareș on the
site of Stephen the Great's 1499 timber-and-earth fort: a symmetrical circular
limestone curtain wall (~39 m diameter, ~3.2 m thick, 21 m high) with four
cylindrical corner bastion towers and one rectangular eastern gatehouse tower
facing the Dniester.

Mid-1944 state: historically open and roofless (the 1958–69 Soviet conservation
and the 2013–15 EU-funded "Medieval Gems" conical wooden shingle roofs post-date
1944; OSM relation/12593748 records building:roof=none). Model depicts the
weathered pale-buff Dniester limestone curtain wall, open-topped crenellated
towers with recessed wall-walk floors, three tiers of embrasures/arrow slits,
interior casemate timber/stone gallery ledges, and the eastern arched gatehouse
with entry steps descending toward the river.

Anchor: relation/12593748 (size_m = 47.402 x 52.321 m, heading 98.9998 deg,
H_c = 54.52 m MSL; ring GLO-90 relief 52.08..56.82 m MSL, -5.5 m stone footings).
Consulted references (strictly PD/CC0/CC BY, none embedded):
  - CC0: Soroca Fortress - 42928890910.jpg, 42928894930.jpg
  - CC BY 2.0: Soroca fortress 3 (2103623426).jpg (pre-2015 masonry detail)
  - PD: 1000 cupon. Moldova, 1993 b.jpg (pre-2015 open round towers)
Protected project asset (ADR-0015).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (47.402, 52.321)
BASE = -5.5

# Circular curtain wall around (0, 0): outer radius 19.45 m, inner courtyard radius 16.45 m.
WALL_R_OUT = 19.45
WALL_R_IN = 16.45
WALL_TOP = 19.6
PARAPET_TOP = 21.1

# Four cylindrical corner towers fitted to the pinned relation/12593748 outer lobes.
ROUND_TOWERS = [
    (-18.81, -13.28, 4.78, 21.4, 22.8),  # SW
    (6.66, -21.51, 4.78, 21.4, 22.8),    # SE
    (6.81, 21.79, 4.78, 21.4, 22.8),     # NE
    (-18.95, 13.24, 4.78, 21.4, 22.8),   # NW
]

# Rectangular eastern gatehouse bastion facing the Dniester River.
GATE_CX = 20.90
GATE_CY = -0.45
GATE_SX = 5.45
GATE_SY = 8.95
GATE_TOP = 22.6
GATE_PARAPET = 24.1


def _ring_band(m, cx, cy, r_out, r_in, z0, z1, segs, mat, *,
               ang0=0.0, ang1=math.tau, closed=True):
    """Extrude an annular wall arc (or full ring) between r_in and r_out."""
    n = segs if closed else segs + 1
    verts = []
    faces = []
    for k, z in enumerate((z0, z1)):
        for i in range(n):
            t = ang0 + (ang1 - ang0) * (i / segs)
            ct, st = math.cos(t), math.sin(t)
            verts.append((cx + r_out * ct, cy + r_out * st, z))
            verts.append((cx + r_in * ct, cy + r_in * st, z))
    stride = 2 * n
    steps = segs if closed else segs
    for i in range(steps):
        j = (i + 1) % n if closed else (i + 1)
        o0, i0 = 2 * i, 2 * i + 1
        o1, i1 = 2 * j, 2 * j + 1
        # Outer wall face (outward normal), inner face, top, bottom
        faces.append((o0, o1, stride + o1, stride + o0))
        faces.append((i1, i0, stride + i0, stride + i1))
        faces.append((stride + o0, stride + o1, stride + i1, stride + i0))
        faces.append((o1, o0, i0, i1))
    if not closed:
        # End caps
        faces.append((1, 0, stride, stride + 1))
        e_o, e_i = 2 * (n - 1), 2 * (n - 1) + 1
        faces.append((e_o, e_i, stride + e_i, stride + e_o))
    m.add(verts, faces, mat)


def _lathe(m, cx, cy, levels, segs, mat, *, smooth=False, cap=True):
    rings = [[(cx + r * math.cos(math.tau * i / segs),
               cy + r * math.sin(math.tau * i / segs), z)
              for i in range(segs)] for z, r in levels]
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    if cap:
        faces.append(tuple(reversed(range(segs))))
        top = (len(rings) - 1) * segs
        faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=smooth)


def _curtain_and_galleries(m, stone, stone_dark, timber, lod):
    segs = 36 if lod == 0 else (24 if lod == 1 else 16)
    # Battered base plinth + main circular curtain wall
    _ring_band(m, 0.0, 0.0, WALL_R_OUT + 0.15, WALL_R_IN, BASE, 2.2, segs, stone_dark)
    _ring_band(m, 0.0, 0.0, WALL_R_OUT, WALL_R_IN, 2.2, WALL_TOP, segs, stone)

    # Crenellated outer parapet + merlons
    _ring_band(m, 0.0, 0.0, WALL_R_OUT + 0.15, WALL_R_OUT - 0.85,
               WALL_TOP, WALL_TOP + 0.55, segs, stone_dark)
    if lod < 2:
        merlon_n = 28 if lod == 0 else 14
        for i in range(merlon_n):
            a = math.tau * i / merlon_n
            mx = (WALL_R_OUT - 0.35) * math.cos(a)
            my = (WALL_R_OUT - 0.35) * math.sin(a)
            # Skip merlons buried inside the 5 tower centres
            if any(math.hypot(mx - tx, my - ty) < tr + 0.4 for tx, ty, tr, _, _ in ROUND_TOWERS):
                continue
            if GATE_CX - GATE_SX * 0.5 < mx < GATE_CX + GATE_SX * 0.5 and abs(my - GATE_CY) < GATE_SY * 0.55:
                continue
            m.beam((mx - 0.55 * math.sin(a), my + 0.55 * math.cos(a), PARAPET_TOP - 0.45),
                   (mx + 0.55 * math.sin(a), my - 0.55 * math.cos(a), PARAPET_TOP - 0.45),
                   0.85, stone, depth=1.05)

    # Interior wooden/stone gallery ledges facing the courtyard (3 tiers in historical layout)
    if lod == 0:
        for gz in (6.5, 11.5, 16.5):
            _ring_band(m, 0.0, 0.0, WALL_R_IN + 0.1, WALL_R_IN - 1.3,
                       gz - 0.35, gz, 24, timber)
        # Exterior loophole / embrasure recesses on 2 tiers
        for tier_z in (9.0, 14.5):
            for i in range(20):
                a = math.tau * (i + 0.5) / 20
                px = (WALL_R_OUT + 0.02) * math.cos(a)
                py = (WALL_R_OUT + 0.02) * math.sin(a)
                if any(math.hypot(px - tx, py - ty) < tr + 0.5 for tx, ty, tr, _, _ in ROUND_TOWERS):
                    continue
                if abs(math.degrees(a)) < 18:
                    continue
                m.block(px, py, tier_z, 0.45, 0.45, 1.35, stone_dark)


def _round_tower(m, cx, cy, r, z_top, z_parapet, stone, stone_dark, void, lod):
    segs = 18 if lod == 0 else (12 if lod == 1 else 8)
    # Battered lower stone drum + shaft + slight corbel ring
    _lathe(m, cx, cy, [
        (BASE, r + 0.18),
        (2.4, r + 0.04),
        (z_top - 1.1, r),
        (z_top - 0.7, r + 0.25),
        (z_top, r + 0.25),
    ], segs, stone, smooth=(lod < 2))
    # Open-topped hollow crenellated parapet (1944 roofless state; no 2015 cone roof)
    _ring_band(m, cx, cy, r + 0.32, r - 0.75, z_top, z_parapet - 0.6, segs, stone_dark)
    if lod < 2:
        merlons = 10 if lod == 0 else 6
        for i in range(merlons):
            a = math.tau * i / merlons
            mx = cx + (r - 0.2) * math.cos(a)
            my = cy + (r - 0.2) * math.sin(a)
            m.beam((mx - 0.5 * math.sin(a), my + 0.5 * math.cos(a), z_parapet - 0.25),
                   (mx + 0.5 * math.sin(a), my - 0.5 * math.cos(a), z_parapet - 0.25),
                   0.75, stone, depth=0.9)
    # Dark open interior deck (visible from above so towers read as hollow/roofless)
    _lathe(m, cx, cy, [(z_top - 0.25, r - 0.72), (z_top + 0.05, r - 0.72)],
           max(8, segs // 2), void, cap=True)
    # Embrasures / loopholes on 3 levels
    if lod == 0:
        for ez in (6.8, 12.2, 17.6):
            for i in range(8):
                a = math.tau * i / 8
                ex = cx + (r + 0.02) * math.cos(a)
                ey = cy + (r + 0.02) * math.sin(a)
                if math.hypot(ex, ey) < WALL_R_IN:
                    continue
                m.block(ex, ey, ez, 0.45, 0.45, 1.3, void)


def _gatehouse_tower(m, stone, stone_dark, timber, void, lod):
    # Battered base plinth + main square/rectangular tower body
    m.block(GATE_CX, GATE_CY, BASE, GATE_SX + 0.7, GATE_SY + 0.7, 2.2 - BASE, stone_dark)
    m.block(GATE_CX, GATE_CY, 2.2, GATE_SX, GATE_SY, GATE_TOP - 2.2, stone)
    # Corbelled parapet ledge + hollow open parapet (roofless 1944 state)
    m.block(GATE_CX, GATE_CY, GATE_TOP - 0.8, GATE_SX + 0.5, GATE_SY + 0.5, 0.8, stone_dark)
    hx, hy = GATE_SX * 0.5, GATE_SY * 0.5
    wall_t = 0.85
    for dx, dy, wx, wy in (
        (0, hy - wall_t * 0.5, GATE_SX + 0.4, wall_t),
        (0, -hy + wall_t * 0.5, GATE_SX + 0.4, wall_t),
        (hx - wall_t * 0.5, 0, wall_t, GATE_SY + 0.4),
        (-hx + wall_t * 0.5, 0, wall_t, GATE_SY + 0.4),
    ):
        m.block(GATE_CX + dx, GATE_CY + dy, GATE_TOP, wx, wy, 1.1, stone)
    if lod < 2:
        for sy in (-3.6, -1.8, 0.0, 1.8, 3.6):
            m.block(GATE_CX + hx - 0.25, GATE_CY + sy, GATE_TOP + 1.1, 0.75, 0.9, 0.75, stone)
            m.block(GATE_CX - hx + 0.25, GATE_CY + sy, GATE_TOP + 1.1, 0.75, 0.9, 0.75, stone)
    # Dark interior floor of open gatehouse top
    m.block(GATE_CX, GATE_CY, GATE_TOP - 0.05, GATE_SX - 1.6, GATE_SY - 1.6, 0.15, void)

    # Arched east gate portal + recessed oak doors + stone entry steps descending toward river
    portal_x = GATE_CX + GATE_SX * 0.5 + 0.05
    m.block(portal_x, GATE_CY, -0.5, 0.4, 2.8, 4.2, void)
    m.block(portal_x - 0.1, GATE_CY, -0.5, 0.25, 2.4, 3.6, timber)
    # Courtyard-side gate arch
    m.block(GATE_CX - GATE_SX * 0.5 - 0.05, GATE_CY, -0.5, 0.35, 2.8, 4.2, void)
    # Stepped stone approach ramp descending on east side (-2.5 m down toward Dniester bank)
    for s in range(4):
        sx = portal_x + 0.7 + s * 0.9
        sz = -0.6 - s * 0.45
        m.block(sx, GATE_CY, BASE, 1.0, 3.4, sz - BASE, stone_dark)

    # Second-tier chapel arched window & top-tier machicolation/embrasure slits
    if lod < 2:
        m.block(portal_x, GATE_CY, 7.5, 0.3, 1.3, 2.4, void)
        for wy in (-2.4, 0.0, 2.4):
            m.block(portal_x, GATE_CY + wy, 17.8, 0.3, 0.75, 1.8, void)


def build(m, lod):
    stone = material("Dniester Limestone", (0.26, 0.23, 0.18), 0.94)
    stone_dark = material("Weathered Limestone Base", (0.17, 0.15, 0.12), 0.96)
    timber = material("Casemate Timber", (0.19, 0.13, 0.08), 0.88)
    void = material("Shadowed Void", (0.035, 0.033, 0.030), 0.96)

    _curtain_and_galleries(m, stone, stone_dark, timber, lod)
    for cx, cy, r, zt, zp in ROUND_TOWERS:
        _round_tower(m, cx, cy, r, zt, zp, stone, stone_dark, void, lod)
    _gatehouse_tower(m, stone, stone_dark, timber, void, lod)

    # Central stone fortress well in courtyard (historical feature)
    if lod == 0:
        _lathe(m, -1.0, 0.0, [(-1.0, 1.2), (1.1, 1.2)], 8, stone_dark)
        _lathe(m, -1.0, 0.0, [(1.0, 0.85), (1.15, 0.85)], 8, void)


if __name__ == "__main__":
    export("soroca-fortress", SIZE, build, grade=(0.0, 0.0))
