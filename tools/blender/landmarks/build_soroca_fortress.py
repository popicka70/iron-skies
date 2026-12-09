"""Soroca Fortress (Cetatea Soroca) — mid-1944 roofless state (spec 0010 R20b/R30c followup, ukraine-west-1944).

1543–46 Dniester stone fortress built under Moldavian prince Petru Rareș on the
site of Stephen the Great's 1499 timber-and-earth fort: a symmetrical circular
limestone curtain wall (~39 m diameter, ~3.2 m thick, 21 m high) with four
cylindrical corner bastion towers and one rectangular eastern gatehouse tower
facing the Dniester.

Mid-1944 state: historically open and roofless (the 1958–69 Soviet conservation
and the 2013–15 EU-funded "Medieval Gems" conical wooden shingle roofs post-date
1944; OSM relation/12593748 records building:roof=none). Model depicts the
weathered warm honey-buff Dniester limestone curtain wall, open-topped crenellated
towers with recessed wall-walk floors, three tiers of embrasures/arrow slits,
interior casemate timber/stone gallery ledges, and the eastern arched gatehouse
with entry steps descending toward the river.

Round 40 (wave 40A, model-only polish): warm honey-buff ashlar coursing and
colour relief, pierced machicolation corbels, deep splayed arrow embrasures,
three interior timber-gallery tiers with beam corbels and parapet wall-walk
ledges, the arched gatehouse portal with studded oak double doors, a courtyard
stone well head with cobblestone relief and stepped Dniester entry stairs.
NO conical shingle roofs are added: the 1944 fortress stays open and roofless.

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


def _skip_tower(px, py, pad=0.4):
    return any(math.hypot(px - tx, py - ty) < tr + pad
               for tx, ty, tr, _, _ in ROUND_TOWERS)


def _gate_zone(px, py, pad=0.0):
    return (GATE_CX - GATE_SX * 0.5 - pad < px < GATE_CX + GATE_SX * 0.5 + pad
            and abs(py - GATE_CY) < GATE_SY * 0.55 + pad)


def _embrasure(m, px, py, angle, z, stone, void, lod):
    """Deep splayed arrow embrasure on the curved curtain face."""
    nx, ny = math.cos(angle), math.sin(angle)
    tx, ty = -ny, nx
    # Dark narrow opening, 0.26 m proud so it never lies coplanar with the wall.
    m.beam((px + nx * 0.14 - tx * 0.16, py + ny * 0.14 - ty * 0.16, z),
           (px + nx * 0.14 + tx * 0.16, py + ny * 0.14 + ty * 0.16, z),
           0.30, void, depth=0.14)
    if lod >= 2:
        return
    # Splays: cheek wedges and a dressed sill/lintel.
    for s in (-1, 1):
        m.beam((px + nx * 0.30 + tx * s * 0.26, py + ny * 0.30 + ty * s * 0.26, z - 1.05),
               (px + nx * 0.05 + tx * s * 0.10, py + ny * 0.05 + ty * s * 0.10, z + 1.05),
               0.13, stone, depth=0.30)
    m.block(px + nx * 0.30, py + ny * 0.30, z - 1.28, 0.34, 0.34, 0.24, stone)
    if lod == 0:
        m.beam((px + nx * 0.30 - tx * 0.28, py + ny * 0.30 - ty * 0.28, z + 1.12),
               (px + nx * 0.30 + tx * 0.28, py + ny * 0.30 + ty * 0.28, z + 1.12),
               0.24, stone)


def _ashlar_courses(m, segs, stone_light, stone_dark, lod):
    """Proud ashlar course bands reading as warm limestone coursing at range."""
    if lod >= 2:
        return
    step = 1.9 if lod == 0 else 3.8
    z = 2.9
    i = 0
    while z < WALL_TOP - 0.6:
        band = stone_light if i % 2 == 0 else stone_dark
        _ring_band(m, 0.0, 0.0, WALL_R_OUT + 0.27, WALL_R_OUT - 0.05,
                   z, z + 0.15, segs, band)
        z += step
        i += 1


def _curtain_and_galleries(m, stone, stone_light, stone_dark, timber, void, lod):
    segs = 36 if lod == 0 else (24 if lod == 1 else 16)
    # Battered base plinth + main circular curtain wall
    _ring_band(m, 0.0, 0.0, WALL_R_OUT + 0.15, WALL_R_IN, BASE, 2.2, segs, stone_dark)
    _ring_band(m, 0.0, 0.0, WALL_R_OUT, WALL_R_IN, 2.2, WALL_TOP, segs, stone)
    if lod < 2:
        _ring_band(m, 0.0, 0.0, WALL_R_OUT + 0.22, WALL_R_IN,
                   2.2, 2.55, segs, stone_dark)
        _ashlar_courses(m, segs, stone_light, stone_dark, lod)

    # Crenellated outer parapet + merlons
    _ring_band(m, 0.0, 0.0, WALL_R_OUT + 0.15, WALL_R_OUT - 0.85,
               WALL_TOP, WALL_TOP + 0.55, segs, stone_dark)
    # Recessed wall-walk ledge behind the parapet.
    if lod < 2:
        _ring_band(m, 0.0, 0.0, WALL_R_OUT - 0.80, WALL_R_OUT - 2.05,
                   WALL_TOP + 0.02, WALL_TOP + 0.10, segs, timber)
    if lod < 2:
        merlon_n = 28 if lod == 0 else 14
        for i in range(merlon_n):
            a = math.tau * i / merlon_n
            mx = (WALL_R_OUT - 0.35) * math.cos(a)
            my = (WALL_R_OUT - 0.35) * math.sin(a)
            # Skip merlons buried inside the 5 tower centres
            if _skip_tower(mx, my):
                continue
            if _gate_zone(mx, my):
                continue
            m.beam((mx - 0.55 * math.sin(a), my + 0.55 * math.cos(a), PARAPET_TOP - 0.45),
                   (mx + 0.55 * math.sin(a), my - 0.55 * math.cos(a), PARAPET_TOP - 0.45),
                   0.85, stone, depth=1.05)
        # Pierced machicolation corbels under the parapet.
        corbel_n = 36 if lod == 0 else 18
        for i in range(corbel_n):
            a = math.tau * (i + 0.5) / corbel_n
            mx = (WALL_R_OUT - 0.02) * math.cos(a)
            my = (WALL_R_OUT - 0.02) * math.sin(a)
            if _skip_tower(mx, my) or _gate_zone(mx, my):
                continue
            m.beam((mx - 0.26 * math.sin(a), my + 0.26 * math.cos(a), PARAPET_TOP - 1.15),
                   (mx + 0.26 * math.sin(a), my - 0.26 * math.cos(a), PARAPET_TOP - 1.15),
                   0.52, stone_dark, depth=0.55)
            if lod == 0:
                m.beam((mx - 0.14 * math.sin(a), my + 0.14 * math.cos(a), PARAPET_TOP - 0.62),
                       (mx + 0.14 * math.sin(a), my - 0.14 * math.cos(a), PARAPET_TOP - 0.62),
                       0.28, void, depth=0.30)

    # Interior wooden/stone gallery ledges facing the courtyard (3 historical tiers).
    if lod == 0:
        for gz in (6.5, 11.5, 16.5):
            _ring_band(m, 0.0, 0.0, WALL_R_IN + 0.10, WALL_R_IN - 1.35,
                       gz - 0.38, gz, 24, timber)
            # Beam corbels under the gallery and joist holes in the inner face.
            for i in range(24):
                a = math.tau * i / 24
                cx = (WALL_R_IN - 0.06) * math.cos(a)
                cy = (WALL_R_IN - 0.06) * math.sin(a)
                m.beam((cx, cy, gz - 0.38),
                       (cx + 1.05 * math.cos(a), cy + 1.05 * math.sin(a), gz - 0.95),
                       0.17, timber, depth=0.22)
                if i % 2 == 0:
                    m.block(cx, cy, gz - 1.85, 0.26, 0.26, 0.34, void)
        # Three tiers of deep splayed arrow embrasures on the outer curtain.
        for tier_z in (4.8, 10.2, 15.6):
            for i in range(24):
                a = math.tau * (i + 0.5) / 24
                px = (WALL_R_OUT + 0.02) * math.cos(a)
                py = (WALL_R_OUT + 0.02) * math.sin(a)
                if _skip_tower(px, py, 0.5) or _gate_zone(px, py, 0.6):
                    continue
                if abs(math.degrees(a)) < 13:
                    continue
                _embrasure(m, px, py, a, tier_z, stone_dark, void, lod)
    elif lod == 1:
        for tier_z in (7.5, 14.0):
            for i in range(16):
                a = math.tau * (i + 0.5) / 16
                px = (WALL_R_OUT + 0.02) * math.cos(a)
                py = (WALL_R_OUT + 0.02) * math.sin(a)
                if _skip_tower(px, py, 0.5) or _gate_zone(px, py, 0.6):
                    continue
                _embrasure(m, px, py, a, tier_z, stone_dark, void, lod)


def _round_tower(m, cx, cy, r, z_top, z_parapet, stone, stone_light, stone_dark,
                 timber, void, lod):
    segs = 18 if lod == 0 else (12 if lod == 1 else 8)
    # Battered lower stone drum + shaft + slight corbel ring
    _lathe(m, cx, cy, [
        (BASE, r + 0.18),
        (2.4, r + 0.04),
        (z_top - 1.1, r),
        (z_top - 0.7, r + 0.25),
        (z_top, r + 0.25),
    ], segs, stone, smooth=(lod < 2))
    if lod < 2:
        # Ashlar course bands and corbel ring on the bastion drum.
        z = 2.9
        i = 0
        while z < z_top - 1.6:
            rr = r + (r + 0.05 - r) * ((z - BASE) / (z_top - BASE))
            _lathe(m, cx, cy, [(z + 0.04, rr + 0.28), (z + 0.19, rr + 0.28)],
                   segs, stone_light if i % 2 == 0 else stone_dark, smooth=False)
            z += 1.9 if lod == 0 else 3.8
            i += 1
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
        # Corbelled machicolation blocks and inner gallery ledge.
        for i in range(merlons):
            a = math.tau * (i + 0.5) / merlons
            mx = cx + (r + 0.04) * math.cos(a)
            my = cy + (r + 0.04) * math.sin(a)
            m.block(mx, my, z_top - 0.55, 0.42, 0.42, 0.62, stone_dark)
        _ring_band(m, cx, cy, r - 0.70, r - 1.45, z_top + 0.10, z_top + 0.18,
                   max(8, segs // 2), timber)
    # Dark open interior deck (visible from above so towers read as hollow/roofless)
    _lathe(m, cx, cy, [(z_top - 0.28, r - 0.70), (z_top + 0.06, r - 0.70)],
           max(8, segs // 2), void, cap=True)
    if lod == 0:
        # Putlog / beam-socket holes on the outer drum face.
        for i in range(8):
            a = math.tau * i / 8
            bx = cx + (r + 0.10) * math.cos(a)
            by = cy + (r + 0.10) * math.sin(a)
            m.block(bx, by, z_top - 2.6, 0.22, 0.22, 0.35, void)
    # Embrasures / loopholes on 3 levels
    if lod == 0:
        for ez in (6.8, 12.2, 17.6):
            for i in range(8):
                a = math.tau * i / 8
                ex = cx + (r + 0.02) * math.cos(a)
                ey = cy + (r + 0.02) * math.sin(a)
                if math.hypot(ex, ey) < WALL_R_IN:
                    continue
                _embrasure(m, ex, ey, a, ez, stone_dark, void, lod)


def _gatehouse_tower(m, stone, stone_light, stone_dark, timber, void, lod):
    # Battered base plinth + main square/rectangular tower body
    m.block(GATE_CX, GATE_CY, BASE, GATE_SX + 0.7, GATE_SY + 0.7, 2.24 - BASE, stone_dark)
    m.block(GATE_CX, GATE_CY, 2.24, GATE_SX, GATE_SY, GATE_TOP - 0.02 - 2.24, stone)
    if lod < 2:
        # Dressed quoins on the gatehouse corners and string courses.
        for sx in (-1, 1):
            for sy in (-1, 1):
                for k in range(6 if lod == 0 else 3):
                    z = 2.6 + k * (GATE_TOP - 4.0) / (5 if lod == 0 else 2)
                    m.block(GATE_CX + sx * (GATE_SX * 0.5 - 0.16),
                            GATE_CY + sy * (GATE_SY * 0.5 - 0.16), z,
                            0.55, 0.55, 1.45, stone_light)
        for z in (6.2, 11.0, 15.8, 20.4):
            m.block(GATE_CX, GATE_CY, z, GATE_SX + 0.56, GATE_SY + 0.56, 0.18,
                    stone_dark)
        # Ashlar course bands on the two long river faces.
        for z in (3.4, 5.4, 9.0, 13.0, 17.0):
            m.block(GATE_CX, GATE_CY, z, GATE_SX + 0.56, GATE_SY + 0.56, 0.13,
                    stone_light)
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
        # Machicolation corbels beneath the hollow crown.
        for sy in (-3.9, -1.95, 0.0, 1.95, 3.9):
            m.block(GATE_CX + hx + 0.10, GATE_CY + sy, GATE_TOP - 1.05,
                    0.55, 0.48, 0.62, stone_dark)
            m.block(GATE_CX - hx - 0.10, GATE_CY + sy, GATE_TOP - 1.05,
                    0.55, 0.48, 0.62, stone_dark)
    # Dark interior floor of open gatehouse top
    m.block(GATE_CX, GATE_CY, GATE_TOP - 0.05, GATE_SX - 1.6, GATE_SY - 1.6, 0.15, void)

    # Arched east gate portal + studded oak double doors + stepped river stairs.
    portal_x = GATE_CX + GATE_SX * 0.5      # east wall face plane (x = 23.625)
    # Recessed dark portal plane, 0.20-0.40 m proud of the wall face.
    m.block(portal_x + 0.14, GATE_CY, -0.5, 0.38, 2.9, 4.3, void)
    # Studded oak double doors (two leaves), proud of the dark recess.
    m.block(portal_x + 0.48, GATE_CY - 0.64, -0.3, 0.18, 1.20, 3.45, timber)
    m.block(portal_x + 0.48, GATE_CY + 0.64, -0.3, 0.18, 1.20, 3.45, timber)
    if lod < 2:
        # Voussoir arch ring, jambs and threshold, standing 0.62 m proud.
        f = [(portal_x + 0.62, GATE_CY + y, z) for y, z in
             ((-1.55, -0.4), (-1.55, 1.6), (-1.15, 2.9), (-0.55, 3.65),
              (0.0, 3.9), (0.55, 3.65), (1.15, 2.9), (1.55, 1.6),
              (1.55, -0.4))]
        for a, b in zip(f, f[1:]):
            m.beam(a, b, 0.36, stone_light)
        m.beam((portal_x + 0.62, GATE_CY - 1.55, -0.4),
               (portal_x + 0.62, GATE_CY - 1.55, 1.6), 0.36, stone_light)
        m.beam((portal_x + 0.62, GATE_CY + 1.55, -0.4),
               (portal_x + 0.62, GATE_CY + 1.55, 1.6), 0.36, stone_light)
        m.block(portal_x + 0.30, GATE_CY, -0.65, 0.60, 3.4, 0.28, stone_dark)
        if lod == 0:
            # Iron stud rows and centre stile.
            for sy in (-0.64, 0.64):
                for zz in (0.3, 0.95, 1.6, 2.25, 2.85):
                    m.block(portal_x + 0.60, GATE_CY + sy, zz, 0.10, 1.05, 0.10, stone_dark)
            m.block(portal_x + 0.60, GATE_CY, -0.3, 0.10, 0.14, 3.45, stone_dark)
    # Courtyard-side gate arch.
    m.block(GATE_CX - GATE_SX * 0.5 - 0.22, GATE_CY, -0.5, 0.40, 2.8, 4.2, void)
    if lod < 2:
        m.block(GATE_CX - GATE_SX * 0.5 - 0.44, GATE_CY, 4.2, 0.45, 1.2, 0.8, stone_light)
        m.block(GATE_CX - GATE_SX * 0.5 - 0.44, GATE_CY - 1.55, -0.4, 0.45, 0.4, 4.2, stone_light)
        m.block(GATE_CX - GATE_SX * 0.5 - 0.44, GATE_CY + 1.55, -0.4, 0.45, 0.4, 4.2, stone_light)
    # Stepped stone approach ramp descending on east side (-2.5 m down toward Dniester bank)
    for s in range(6):
        sx = portal_x + 0.8 + s * 0.85
        sz = -0.35 - s * 0.42
        m.block(sx, GATE_CY, BASE, 1.05, 3.4, sz - BASE, stone_dark)
        if lod < 2 and s in (0, 2, 4):
            # Cheek walls framing the stair.
            for sy in (-1, 1):
                m.block(sx, GATE_CY + sy * 2.0, BASE, 1.15, 0.35,
                        (sz + 0.55) - BASE, stone)
    if lod < 2:
        # Cobbled approach apron at the foot of the stair.
        for ix in range(4 if lod == 0 else 2):
            for iy in range(5 if lod == 0 else 3):
                m.block(portal_x + 5.6 + ix * 0.55, GATE_CY - 1.1 + iy * 0.55,
                        BASE, 0.50, 0.50, 5.02, stone_light)

    # Second-tier chapel arched window & top-tier machicolation/embrasure slits
    if lod < 2:
        m.block(portal_x + 0.14, GATE_CY, 7.5, 0.40, 1.4, 2.4, void)
        # Arched head over the chapel window.
        for s in (-1, 1):
            m.block(portal_x + 0.34, GATE_CY + s * 0.82, 7.5, 0.42, 0.34, 2.4, stone_light)
        m.block(portal_x + 0.34, GATE_CY, 9.7, 0.42, 2.0, 0.34, stone_light)
        for wy in (-2.4, 0.0, 2.4):
            m.block(portal_x + 0.14, GATE_CY + wy, 17.8, 0.40, 0.75, 1.8, void)
            m.block(portal_x + 0.34, GATE_CY + wy, 17.65, 0.42, 0.95, 0.20, stone_light)
            m.block(portal_x + 0.34, GATE_CY + wy, 19.55, 0.42, 0.95, 0.20, stone_light)


def _courtyard(m, stone, stone_light, stone_dark, timber, void, lod):
    """Stone well head, cobblestone relief and yard furniture inside the curtain."""
    # Courtyard cobblestones: low, ground-attached setts laid in rings.
    if lod == 0:
        for ring, count in ((5.6, 16), (7.1, 20), (8.6, 24), (10.1, 28)):
            for i in range(count):
                a = math.tau * (i + 0.5) / count
                px = ring * math.cos(a)
                py = ring * math.sin(a)
                if math.hypot(px - (-7.8), py - 6.4) < 3.2:
                    continue
                m.block(px, py, -0.28, 0.62, 0.62, 0.36,
                        stone_light if (i + ring) % 3 else stone_dark)
    # Well head: kerb ring, two posts, crossbar, windlass and a dark shaft.
    wx, wy = -1.0, 0.0
    _lathe(m, wx, wy, [(-0.6, 1.28), (0.35, 1.28), (0.55, 1.10)], 10,
           stone_dark if lod >= 2 else stone)
    _lathe(m, wx, wy, [(0.45, 0.92), (0.58, 0.92)], 10, void)
    if lod < 2:
        for sy in (-1, 1):
            m.block(wx, wy + sy * 1.05, 0.35, 0.34, 0.34, 1.95, timber)
        m.beam((wx, wy - 1.05, 2.25), (wx, wy + 1.05, 2.25), 0.22, timber)
        m.beam((wx, wy, 2.18), (wx + 0.9, wy, 2.18), 0.10, timber)
        m.block(wx + 0.9, wy, 1.55, 0.32, 0.32, 0.55, timber)
        if lod == 0:
            for sx in (-1, 1):
                for sy in (-1, 1):
                    m.block(wx + sx * 1.15, wy + sy * 1.15, -0.15, 0.42, 0.42, 0.72,
                            stone_light)
    # A few fallen ashlar blocks / benches in the yard.
    if lod < 2:
        for px, py, wx_, wy_, h in ((-7.8, 6.4, 2.2, 0.7, 0.55),
                                    (7.2, -5.4, 1.8, 0.8, 0.50),
                                    (-8.6, -6.8, 1.4, 0.9, 0.45)):
            m.block(px, py, -0.2, wx_, wy_, h + 0.2, stone,
                    top=(wx_ * 0.9, wy_ * 0.9))


def build(m, lod):
    stone = material("Dniester Honey Limestone", (0.310, 0.252, 0.172), 0.94)
    stone_light = material("Dressed Ashlar Coursing", (0.372, 0.305, 0.210), 0.92)
    stone_dark = material("Weathered Limestone Base", (0.205, 0.165, 0.115), 0.96)
    timber = material("Casemate Timber", (0.190, 0.128, 0.078), 0.88)
    void = material("Shadowed Void", (0.030, 0.028, 0.024), 0.96)

    _curtain_and_galleries(m, stone, stone_light, stone_dark, timber, void, lod)
    for cx, cy, r, zt, zp in ROUND_TOWERS:
        _round_tower(m, cx, cy, r, zt, zp, stone, stone_light, stone_dark,
                     timber, void, lod)
    _gatehouse_tower(m, stone, stone_light, stone_dark, timber, void, lod)
    _courtyard(m, stone, stone_light, stone_dark, timber, void, lod)


if __name__ == "__main__":
    export("soroca-fortress", SIZE, build, grade=(0.0, 0.0))
