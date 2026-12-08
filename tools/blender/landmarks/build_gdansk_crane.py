"""Gdansk Crane (Brama Zuraw / Krantor), Motlawa waterfront
(spec 0010 R16b, poland-west-1944).

1442-1444 medieval Brick Gothic water gate and largest port crane in medieval
Europe on the western bank of the Motlawa River: two massive D-shaped/rounded
red-brick defensive gate towers (15.5 m shafts, steep conical terracotta tile
roofs to 23.5 m) flanking a towering blackened tarred-oak timber hoisting
structure cantilevered out over the river in two stepped overhangs (total
height ~30.0 m to ridge, 31.6 m to crane finial).

Mid-1944 state: standing intact (the wooden hoisting structure burned in March
1945 during the siege of Danzig and was reconstructed post-war).

Wave 28A model-only polish: moulded stone/brick watergate arch with recessed
double oak leaves and brick voussoirs, deep arched tower window reveals with
pale splayed surrounds, brick string courses and corbelled machicolation
friezes, articulated tarred-oak boarding joints, projecting struts and knee
braces, hoist gable louvers, hatch doors and hanging iron pulley chain tackle,
clay-pantile ridge tiles and roof dormers. Envelope, pivot, heading, apex and
-6.0 m quay footings unchanged.

OSM anchor: way/96702317 ('Brama Zuraw') in pinned pomorskie-261201.osm.pbf;
oriented envelope 14.923 x 29.854 m, +X bearing 93.544 deg (East directly over
the Motlawa waterfront).

Height source: europe-30m-tiles-1944 (30 m Copernicus GLO-30; 2.72 m MSL,
range 1.91..5.13 m). -6.0 m brick/stone quay footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (14.923, 29.854)
BASE = -6.0


def make_materials():
    return {
        "brick": material("ZurawBrick", (0.18, 0.060, 0.038), 0.92),
        "brick_dk": material("ZurawBrickDark", (0.12, 0.042, 0.028), 0.94),
        "brick_lt": material("ZurawBrickWarm", (0.215, 0.078, 0.050), 0.90),
        "tile": material("ZurawClayTile", (0.22, 0.065, 0.030), 0.84),
        "tile_dk": material("ZurawClayTileDark", (0.155, 0.046, 0.023), 0.88),
        # Iconic dark tarred-oak crane housing (reads rich dark charcoal-brown, not black void)
        "timber": material("ZurawTarredTimber", (0.048, 0.036, 0.026), 0.90),
        "timber_lt": material("ZurawTimberTrim", (0.085, 0.062, 0.042), 0.88),
        "timber_dk": material("ZurawTimberJoint", (0.028, 0.021, 0.016), 0.92),
        "oak": material("ZurawOakGateLeaf", (0.115, 0.080, 0.050), 0.86),
        "stone": material("ZurawQuayStone", (0.23, 0.215, 0.195), 0.93),
        "stone_lt": material("ZurawDressedStone", (0.33, 0.31, 0.275), 0.90),
        "iron": material("ZurawIronVane", (0.07, 0.08, 0.09), 0.55, metallic=0.65),
        "dark": material("ZurawOpening", (0.020, 0.022, 0.026), 0.80),
    }


# ---------------------------------------------------------------- helpers

def d_ring(cx, cy, r, x_back, n_arc, grow=0.0, back=0.0):
    """D-shaped ring: flat landward face at x_back + semicircle on +X."""
    ring = [(x_back - 0.30 * grow - back, cy - r - grow)]
    for k in range(n_arc + 1):
        a = -math.pi / 2.0 + math.pi * k / n_arc
        ring.append((cx + (r + grow) * math.cos(a),
                     cy + (r + grow) * math.sin(a)))
    ring.append((x_back - 0.30 * grow - back, cy + r + grow))
    return ring


def ring3(ring, z):
    return [(x, y, z) for x, y in ring]


def local_box(m, ox, oy, ux, uy, vx, vy, a0, a1, b0, b1, z0, z1, mat):
    """Axis-aligned-in-plane box: u is the tangent, v the outward normal."""
    corners = ((a0, b0), (a1, b0), (a1, b1), (a0, b1))
    low = [(ox + ux * a + vx * b, oy + uy * a + vy * b, z0) for a, b in corners]
    high = [(ox + ux * a + vx * b, oy + uy * a + vy * b, z1) for a, b in corners]
    m.prism(low, high, mat)


def add_reveal(m, ox, oy, nx, ny, z0, w, h, mat_back, mat_frame, mat_recess,
               lod, *, arched=True, glazing=0.03, frame=0.34):
    """Deep arched/segmental window reveal: proud pale surround + dark glazing.

    The wall prism is never cut; the 0.30-0.34 m proud dressing reads as a deep
    splayed reveal because the dark glazing sits just proud of the brick face.
    """
    tx, ty = -ny, nx
    # dark glazing plane, just outside the brick so it is never buried
    local_box(m, ox, oy, tx, ty, nx, ny, -w / 2.0, w / 2.0,
              glazing, glazing + 0.02, z0, z0 + h, mat_back)
    # sill
    local_box(m, ox, oy, tx, ty, nx, ny, -w / 2.0 - 0.20, w / 2.0 + 0.20,
              -0.02, frame, z0 - 0.22, z0, mat_frame)
    # jambs
    local_box(m, ox, oy, tx, ty, nx, ny, -w / 2.0 - 0.20, -w / 2.0,
              -0.02, frame, z0, z0 + h, mat_frame)
    local_box(m, ox, oy, tx, ty, nx, ny, w / 2.0, w / 2.0 + 0.20,
              -0.02, frame, z0, z0 + h, mat_frame)
    if arched:
        rise = 0.42 if lod == 0 else 0.30
        seg = (7, 5, 3)[lod]
        for i in range(seg):
            a0 = -w / 2.0 + w * i / seg
            a1 = -w / 2.0 + w * (i + 1) / seg
            mid = 0.5 * (a0 + a1)
            t = min(1.0, abs(mid) / (0.5 * w))
            ztop = z0 + h + rise * math.sqrt(max(0.0, 1.0 - t * t))
            local_box(m, ox, oy, tx, ty, nx, ny, a0, a1, -0.02, frame,
                      z0 + h - 0.04, ztop + 0.14, mat_frame)
    else:
        local_box(m, ox, oy, tx, ty, nx, ny, -w / 2.0 - 0.20, w / 2.0 + 0.20,
                  -0.02, frame, z0 + h - 0.05, z0 + h + 0.24, mat_frame)
    if lod == 0:
        # reveal cheeks: thin recessed shadow strips inside the head and jambs
        local_box(m, ox, oy, tx, ty, nx, ny, -w / 2.0 + 0.04, -w / 2.0 + 0.14,
                  -0.02, glazing + 0.01, z0 + 0.05, z0 + h - 0.05, mat_recess)


def add_d_tower(m, cx, cy, r_front, x_back, z_eave, z_tip, mats, lod):
    """D-shaped defensive brick tower with brick detail and arched reveals."""
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    brick_lt = mats["brick_lt"]
    tile = mats["tile"]
    stone = mats["stone"]
    dark = mats["dark"]
    n_arc = (16, 10, 6)[lod]
    ring = d_ring(cx, cy, r_front, x_back, n_arc)

    # Quay plinth: stone courses under the brick shaft
    m.prism(ring3(d_ring(cx, cy, r_front, x_back, n_arc, grow=0.02), BASE),
            ring3(d_ring(cx, cy, r_front, x_back, n_arc, grow=0.02), -3.2), stone)
    m.prism(ring3(d_ring(cx, cy, r_front, x_back, n_arc, grow=0.05), -3.2),
            ring3(d_ring(cx, cy, r_front, x_back, n_arc, grow=0.05), -2.8), brick_dk)
    m.prism(ring3(ring, -2.8), ring3(ring, 0.35), brick)
    m.prism(ring3(d_ring(cx, cy, r_front, x_back, n_arc, grow=0.03), 0.35),
            ring3(d_ring(cx, cy, r_front, x_back, n_arc, grow=0.03), 0.75), brick_dk)
    # Main brick shaft
    m.prism(ring3(ring, 0.75), ring3(ring, z_eave - 1.5), brick)

    # Brick string courses (three weathering bands) on the curved riverfront
    for zb in (4.4, 8.9, 12.9):
        g0 = d_ring(cx, cy, r_front, x_back, n_arc, grow=-0.10)
        g1 = d_ring(cx, cy, r_front, x_back, n_arc, grow=0.055)
        m.prism(ring3(g0, zb), ring3(g1, zb + 0.14), brick_lt)
        m.prism(ring3(g1, zb + 0.14), ring3(g1, zb + 0.28), brick_dk)

    # Corbelled machicolation / eaves frieze under the conical roof
    corb = d_ring(cx, cy, r_front, x_back, n_arc, grow=0.10)
    corb2 = d_ring(cx, cy, r_front, x_back, n_arc, grow=0.18)
    m.prism(ring3(corb, z_eave - 1.45), ring3(corb, z_eave - 0.95), brick_dk)
    m.prism(ring3(corb, z_eave - 0.95), ring3(corb2, z_eave - 0.95), brick_dk)
    m.prism(ring3(corb2, z_eave - 0.95), ring3(corb2, z_eave - 0.30), brick_dk)
    if lod < 2:
        n_corb = (18, 11)[lod]
        for k in range(n_corb):
            a = -math.pi / 2.0 + math.pi * (k + 0.5) / n_corb
            px = cx + (r_front + 0.16) * math.cos(a)
            py = cy + (r_front + 0.16) * math.sin(a)
            m.block(px, py, z_eave - 1.55, 0.42, 0.42, 0.62, brick_lt)

    # Steep conical/hipped terracotta clay-tile roof
    r_base = d_ring(cx, cy, r_front, x_back, n_arc, grow=0.18)
    r_top = d_ring(cx, cy, r_front * 0.10, x_back + 1.5, n_arc, grow=0.0)
    m.prism(ring3(r_base, z_eave - 0.25), ring3(r_top, z_tip), tile)
    # Clay ridge/verge caps and a small iron finial on the cone apex
    m.prism(ring3(d_ring(cx, cy, r_front, x_back, n_arc, grow=0.24), z_eave - 0.30),
            ring3(d_ring(cx, cy, r_front, x_back, n_arc, grow=0.22), z_eave + 0.05),
            mats["tile_dk"])
    if lod < 2:
        m.beam((cx + 1.4, cy, z_tip + 0.05), (cx + 1.4, cy, z_tip + 0.55), 0.10,
               mats["iron"], sides=4, end_width=0.03)
        # small tiled dormer on the river-facing cone slope
        zc = 18.4
        r_surf = (r_front + 0.18) - ((r_front + 0.18) - r_front * 0.10) * \
            (zc - (z_eave - 0.25)) / (z_tip - (z_eave - 0.25))
        dcx = cx + r_surf - 0.55
        m.block(dcx, cy, zc, 1.45, 1.55, 1.30, mats["timber_lt"])
        m.block(dcx + 0.74, cy, zc + 0.22, 0.16, 0.80, 0.80, mats["dark"])
        m.block(dcx + 0.18, cy, zc + 1.30, 1.95, 1.95, 0.30, mats["tile_dk"],
                top=(0.65, 1.95))

    # Deep recessed defensive window reveals with pale splayed surrounds
    if lod < 2:
        levels = (4.2, 8.3, 12.2)
        for z_w in levels:
            for ang in (-0.72, 0.0, 0.72):
                px = cx + (r_front) * math.cos(ang)
                py = cy + (r_front) * math.sin(ang)
                add_reveal(m, px, py, math.cos(ang), math.sin(ang),
                           z_w, 0.86, 1.55, dark, mats["stone_lt"], brick_dk, lod)
    # A pair of tall arched windows on the landward flat face
    if lod == 0:
        for sy in (-2.2, 2.2):
            add_reveal(m, x_back - 0.02, cy + sy, -1.0, 0.0,
                       7.4, 0.82, 2.0, dark, mats["stone_lt"], brick_dk, lod)


def add_watergate(m, mats, lod):
    """Moulded stone/brick watergate arch on the Motlawa (+X) face."""
    stone = mats["stone"]
    stone_lt = mats["stone_lt"]
    brick = mats["brick"]
    brick_dk = mats["brick_dk"]
    brick_lt = mats["brick_lt"]
    timber = mats["oak"]
    timber_dk = mats["timber_dk"]
    iron = mats["iron"]
    dark = mats["dark"]

    xf = 6.92          # projecting arch surround
    xb = 6.82          # dark gate-recess plane, just proud of the brick face
    cy = 0.0
    w = 4.8
    spring = 2.35
    rise = 2.05

    # Stone plinth courses and a moulded band under the gate
    m.block(-2.2, 0.0, BASE, 10.9, 9.3, -BASE + 0.25, stone)
    m.block(-2.2, 0.0, 0.25, 11.0, 9.4, 0.30, stone_lt)
    m.block(-2.2, 0.0, 0.55, 10.7, 9.1, 0.55, stone)
    # damp waterline course and quay coursing
    if lod < 2:
        m.block(-2.2, 0.0, BASE + 1.2, 10.95, 9.35, 1.05, mats["brick_dk"])
        for zc in (-4.2, -3.2, -2.2):
            m.block(-2.2, 0.0, zc, 10.98, 9.38, 0.22, mats["stone_lt"])

    # Brick piers with alternating pale stone quoins
    for sy in (-3.5, 3.5):
        m.block(-3.2, sy, 1.1, 8.6, 1.8, 14.1, brick_dk)
        if lod < 2:
            for i in range(7):
                zq = 1.4 + i * 1.85
                m.block(-3.2, sy - (0.92 if sy < 0 else -0.92), zq,
                        8.7, 0.22, 0.85, stone_lt if i % 2 == 0 else brick_lt)

    # Arch reveal: dark arch-shaped back plane
    if lod < 2:
        seg = (18, 10)[lod]
        pts = [(xb, cy - w / 2.0, 0.10), (xb, cy + w / 2.0, 0.10)]
        for i in range(seg + 1):
            a = math.pi * i / seg
            pts.append((xb, cy + (w / 2.0) * math.cos(a),
                        spring + rise * math.sin(a)))
        pts.append((xb, cy - w / 2.0, spring))
        m.add(pts, [tuple(range(len(pts)))], dark)

    # Brick voussoir ring, stepped along the semicircular arch
    seg = (13, 8, 5)[lod]
    for i in range(seg):
        a0 = math.pi - math.pi * i / seg
        a1 = math.pi - math.pi * (i + 1) / seg
        p0 = (xf, cy + (w / 2.0 + 0.10) * math.cos(a0),
              spring + (rise + 0.10) * math.sin(a0))
        p1 = (xf, cy + (w / 2.0 + 0.10) * math.cos(a1),
              spring + (rise + 0.10) * math.sin(a1))
        m.beam(p0, p1, 0.34, brick_lt if i % 2 == 0 else brick, sides=4, depth=0.58)
    # Dressed stone imposts at the springing
    for sy in (-w / 2.0 - 0.28, w / 2.0 + 0.28):
        m.block(xf - 0.22, sy, spring - 0.28, 0.55, 0.55, 0.34, stone_lt)
    # Keystone
    m.block(xf - 0.20, cy, spring + rise - 0.18, 0.46, 0.52, 0.62, stone_lt)

    # Recessed double oak gate leaves with vertical boards and iron straps
    if lod < 2:
        for side in (-1, 1):
            y0 = 0.06 * side
            y1 = side * (w / 2.0 - 0.08)
            ya, yb = sorted((y0, y1))
            m.block(xb + 0.03, 0.5 * (ya + yb), 0.08,
                    (yb - ya), 0.14, 2.28, timber)
            if lod == 0:
                # vertical board joints
                n_b = max(2, int((yb - ya) / 0.52))
                for k in range(1, n_b):
                    yj = ya + (yb - ya) * k / n_b
                    m.block(xb + 0.045, yj, 0.10, 0.05, 0.10, 2.22, timber_dk)
                # three wrought-iron hinge straps + ring handle
                for zs in (0.55, 1.30, 2.05):
                    m.block(xb + 0.06, 0.5 * (ya + yb), zs,
                            (yb - ya) * 0.86, 0.17, 0.10, iron)
                hy = y1 - side * 0.38
                m.block(xb + 0.08, hy, 1.45, 0.10, 0.10, 0.34, iron)
    # Iron portcullis bars across the arched tympanum
    if lod == 0:
        for k in range(-3, 4):
            yb = k * 0.62
            m.block(xb + 0.05, yb, spring, 0.07, 0.07, rise * 0.72, iron)

    # West (street) side: moulded stone doorway with timber leaf
    if lod < 2:
        xw = -7.48
        m.block(xw - 0.04, 0.0, 0.05, 0.30, 3.9, 4.4, stone_lt)
        m.block(xw - 0.16, 0.0, 4.35, 0.36, 3.5, 0.55, stone)
        m.block(xw + 0.02, 0.0, 0.05, 0.16, 2.9, 3.9, dark)
        m.block(xw - 0.10, 0.0, 0.05, 0.18, 2.6, 3.7, timber)
        if lod == 0:
            for sy in (-1.15, 1.15):
                m.block(xw - 0.12, sy, 0.10, 0.22, 0.28, 3.55, stone_lt)


def add_crane_housing(m, mats, lod):
    """Dark tarred-oak hoisting housing, joints, struts, louvers and tackle."""
    timber = mats["timber"]
    timber_lt = mats["timber_lt"]
    timber_dk = mats["timber_dk"]
    tile = mats["tile"]
    tile_dk = mats["tile_dk"]
    iron = mats["iron"]
    dark = mats["dark"]

    # Lower masonry water-gate house (the timber porch sits above it)
    m.block(4.0, 0.0, BASE, 5.8, 8.1, -BASE, mats["stone"])
    m.block(4.0, 0.0, 0.0, 5.6, 8.0, 4.8, mats["brick_dk"])
    m.block(4.02, 0.0, 0.55, 5.6, 8.05, 0.30, mats["brick_lt"])
    for sy in (-3.6, 3.6):
        m.block(6.4, sy, BASE, 0.85, 0.85, -BASE + 6.0, timber_lt)
    m.block(4.5, 0.0, 4.6, 6.4, 8.6, 4.6, tile, top=(1.8, 8.2))
    # canopy fascia board and ridge cap
    m.block(7.45, 0.0, 8.95, 0.30, 8.3, 0.34, tile_dk)
    m.block(4.4, 0.0, 4.55, 6.5, 8.7, 0.22, timber_lt)

    # Main towering blackened-oak central crane body (z = 6.0 .. 24.8 m)
    m.block(-2.4, 0.0, 14.8, 9.8, 8.4, 10.0, timber)
    m.block(4.2, 0.0, 6.0, 5.6, 8.2, 18.8, timber)
    m.block(6.8, 0.0, 20.5, 3.4, 7.6, 4.9, timber, top=(4.2, 7.8))

    # Projecting corner posts and plate beams frame the boarded body
    for px, py in ((7.0, -4.05), (7.0, 4.05), (2.55, -4.05), (2.55, 4.05),
                   (-7.25, -4.15), (-7.25, 4.15)):
        m.block(px, py, 6.0 if px > 0 else 14.8, 0.34, 0.34,
                18.8 if px > 0 else 10.0, timber_lt)
    for z_b in (6.15, 24.75):
        m.block(-2.3, 0.0, z_b, 9.9, 8.5, 0.30, timber_lt)

    # Articulated horizontal boarding joints (raised battens) on each face
    if lod < 2:
        z0, z1 = (6.4, 24.6)
        n_b = (19, 10)[lod]
        for i in range(n_b):
            zb = z0 + (z1 - z0) * (i + 0.5) / n_b
            m.block(2.62, 0.0, zb, 0.12, 8.20, 0.13, timber_lt)   # east of rear body
        n_o = (12, 7)[lod]
        for i in range(n_o):
            zb = 6.4 + 18.2 * (i + 0.5) / n_o
            m.block(7.02, 0.0, zb, 0.12, 8.10, 0.13, timber_lt)   # first overhang face
        for i in range(n_o):
            zb = 20.8 + 3.7 * (i + 0.5) / n_o
            m.block(8.47, 0.0, zb, 0.12, 7.55, 0.13, timber_lt)   # upper head face

    # Diagonal knee braces under the lower overhang
    if lod < 2:
        for sy in (-3.6, -1.6, 1.6, 3.6):
            m.beam((1.8, sy, 3.2), (6.5, sy, 6.2), 0.42, timber_lt, sides=4)
        for sy in (-3.6, 3.6):
            m.beam((2.3, sy, 12.2), (7.0, sy, 18.6), 0.40, timber_lt, sides=4)
        # projecting cantilever joist ends
        for sy in (-3.2, -1.1, 1.1, 3.2):
            m.block(7.35, sy, 20.35, 1.30, 0.30, 0.28, timber_lt)
            m.block(7.10, sy, 17.9, 1.05, 0.28, 0.26, timber_lt)

    # Hoist-bay shadow slots
    m.block(7.05, 0.0, 7.2, 0.35, 3.0, 13.0, dark)
    m.block(8.55, 0.0, 21.0, 0.40, 2.8, 3.6, dark)

    # Hoist gable louvers under the upper crane head
    if lod < 2:
        m.block(8.50, 0.0, 20.55, 0.18, 4.4, 0.30, timber_lt)
        m.block(8.50, 0.0, 24.55, 0.18, 4.4, 0.30, timber_lt)
        for sy in (-2.1, 2.1):
            m.block(8.50, sy, 20.7, 0.18, 0.22, 3.9, timber_lt)
        n_lv = (8, 5)[lod]
        for i in range(n_lv):
            zl = 21.0 + 3.2 * i / n_lv
            m.block(8.52, 0.0, zl, 0.20, 3.9, 0.16, timber_lt)

    # Boarded hatch doors on the first overhang face
    if lod < 2:
        for side in (-1, 1):
            yc = side * 1.55
            m.block(7.06, yc, 8.05, 0.14, 2.5, 4.9, dark)
            m.block(7.10, yc, 8.10, 0.10, 2.3, 4.7, timber)
            if lod == 0:
                for k in range(1, 4):
                    m.block(7.12, yc - 1.15 + 0.575 * k, 8.15, 0.05, 0.07, 4.55, timber_dk)
                for zs in (8.55, 10.1, 11.65):
                    m.block(7.13, yc, zs, 0.06, 2.15, 0.10, iron)

    # Hanging wrought-iron pulley / chain tackle under both overhangs
    if lod < 2:
        for x_h, z_top, drop in ((7.55, 4.55, 1.7), (8.32, 20.35, 2.1)):
            # timber gallows bracket embedded in the underside
            m.block(x_h - 0.10, 0.0, z_top - 0.22, 0.60, 0.34, 0.24, timber_lt)
            m.block(x_h, 0.0, z_top - 0.55, 0.16, 0.16, 0.34, iron)
            n_link = (7, 4)[lod]
            for i in range(n_link):
                zl = z_top - 0.55 - 0.18 * i
                m.block(x_h, 0.0, zl, 0.09, 0.09, 0.16, iron)
            z_p = z_top - 0.55 - 0.18 * n_link - 0.28
            # pulley sheave
            section(m, x_h, 0.0, [(z_p, 0.02), (z_p + 0.10, 0.42),
                                  (z_p + 0.46, 0.42), (z_p + 0.56, 0.02)],
                    iron, 8)
            # hook shank below
            m.block(x_h, 0.0, z_p - 0.34, 0.12, 0.12, 0.36, iron)
            if lod == 0:
                m.beam((x_h, -0.16, z_p - 0.34), (x_h, 0.16, z_p - 0.34),
                       0.12, iron, sides=4)


def add_roof(m, mats, lod):
    tile = mats["tile"]
    tile_dk = mats["tile_dk"]
    timber_lt = mats["timber_lt"]
    dark = mats["dark"]

    # Steep Red Clay-Tile Saddle Roof crowning the Crane (z = 24.8 .. 30.2 m)
    m.block(0.8, 0.0, 24.8, 16.8, 8.8, 5.4, tile, top=(13.6, 0.35))
    # ridge tiles along the apex
    m.block(0.8, 0.0, 30.12, 13.7, 0.52, 0.30, tile_dk)
    for i in range(9):
        m.block(-6.0 + i * 1.58, 0.0, 30.36, 0.34, 0.60, 0.16, tile)
    # gable verge boards
    m.block(0.8, -4.34, 24.85, 16.7, 0.22, 0.42, timber_lt, top=(13.4, 0.22))
    m.block(0.8, 4.34, 24.85, 16.7, 0.22, 0.42, timber_lt, top=(13.4, 0.22))

    # Gabled dormers on both roof slopes
    if lod < 2:
        for yc, sgn in ((-2.45, -1.0), (2.45, 1.0)):
            zb = 26.55
            m.block(2.0, yc, zb, 1.7, 1.55, 1.65, timber_lt)
            m.block(2.0, yc + sgn * 0.82, zb + 0.45, 1.15, 0.45, 0.95, dark)
            m.block(2.0, yc + sgn * 0.55, zb + 1.55, 1.95, 1.95, 0.30,
                    tile_dk, top=(0.9, 1.95))
            if lod == 0:
                m.block(2.0, yc + sgn * 0.98, zb - 0.05, 1.9, 0.22, 0.22, tile_dk)

    # Iron crane weathervane at the riverfront roof apex (30.2 .. 32.0 m)
    m.beam((7.2, 0.0, 29.8), (7.2, 0.0, 32.0), 0.14, mats["iron"], sides=4,
           end_width=0.05)
    m.block(7.2, 0.0, 31.05, 0.75, 0.10, 0.16, mats["iron"])
    m.block(7.2, -0.28, 31.35, 0.10, 0.62, 0.16, mats["iron"])


def build(m, lod):
    mats = make_materials()
    add_d_tower(m, -1.6, -9.6, 5.25, -7.42, 15.2, 23.4, mats, lod)
    add_d_tower(m, -2.1, 9.5, 5.20, -7.42, 15.2, 23.4, mats, lod)
    add_watergate(m, mats, lod)
    add_crane_housing(m, mats, lod)
    add_roof(m, mats, lod)


if __name__ == "__main__":
    export("gdansk-crane", SIZE, build, grade=(0.0, 0.0))
