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

Round 38 (wave 38A, model-only polish): deeply battered coastal granite bastions and
embrasured sea-wall ramparts descending smoothly into the -20 m headland strata;
grey-brown medieval fieldstone and dark weathered red-brick wings with stepped stone
quoins, recessed mullioned casements, twin Dutch-Renaissance crow-stepped gables on the
South and Romerike wings, steep weathered tile/slate roofs with dormers, Blataarnet and
Romerikstarnet slender leaded spires, and solid inner-bailey connecting walls. Footprint,
origin, heading and the 41.5 m apex are unchanged.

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
CASTLE_RING = [
    (58.5, 25.5), (49.2, 27.0), (46.0, 18.5), (35.0, 9.0), (8.2, 20.6),
    (8.6, 26.8), (-30.4, 26.0), (-45.5, 8.8), (-58.0, 2.6), (-50.0, -7.6),
    (-39.2, -5.0), (-22.4, -10.3), (-9.4, -24.8), (-2.8, -26.4), (-12.4, -5.0),
    (4.8, -10.4), (25.1, -19.4), (35.5, -23.4), (44.9, 5.9), (52.3, 17.2),
]


def make_materials():
    return {
        # Medieval dark grey-brown Akershus fieldstone rubble masonry
        "stone": material("AkershusRubble", (0.205, 0.185, 0.162), 0.92),
        "stone_warm": material("AkershusUpperStone", (0.265, 0.230, 0.182), 0.88),
        "stone_pale": material("AkershusDressedQuoin", (0.335, 0.300, 0.245), 0.87),
        "brick": material("AkershusBrick", (0.215, 0.090, 0.065), 0.90),
        "cliff": material("AkershusCliffRock", (0.115, 0.115, 0.110), 0.96),
        "cliff_pale": material("AkershusGraniteBand", (0.175, 0.168, 0.155), 0.95),
        "turf": material("AkershusTurfRim", (0.150, 0.200, 0.095), 0.96),
        "slate": material("AkershusBlackSlate", (0.080, 0.090, 0.105), 0.72),
        "tile": material("AkershusRedTile", (0.165, 0.052, 0.028), 0.82),
        "tile_dark": material("AkershusWeatheredTile", (0.115, 0.038, 0.024), 0.86),
        "copper": material("AkershusVerdigris", (0.125, 0.295, 0.235), 0.48, metallic=0.34),
        "lead": material("AkershusLeadSpire", (0.250, 0.285, 0.300), 0.55, metallic=0.30),
        "timber": material("AkershusDarkTimber", (0.055, 0.042, 0.030), 0.96),
        "glass": material("AkershusGlass", (0.030, 0.038, 0.055), 0.30),
    }


def _frame(p0, p1):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L < 1e-5:
        return 1.0, 0.0, 1.0, 0.0, 0.0
    ux, uy = dx / L, dy / L
    return L, ux, uy, -uy, ux


def _window(m, x, y, ux, uy, nx, ny, z0, w, h, mats, *, mullion=True):
    """Recessed mullioned casement with a pale dressed surround."""
    px, py = x + nx * 0.06, y + ny * 0.06
    m.prism(
        [(px - ux * (w * 0.5 + 0.24) + nx * 0.06, py - uy * (w * 0.5 + 0.24) + ny * 0.06, z0 - 0.20),
         (px + ux * (w * 0.5 + 0.24) + nx * 0.06, py + uy * (w * 0.5 + 0.24) + ny * 0.06, z0 - 0.20),
         (px + ux * (w * 0.5 + 0.24) + nx * 0.20, py + uy * (w * 0.5 + 0.24) + ny * 0.20, z0 - 0.20),
         (px - ux * (w * 0.5 + 0.24) + nx * 0.20, py - uy * (w * 0.5 + 0.24) + ny * 0.20, z0 - 0.20)],
        [(px - ux * (w * 0.5 + 0.24) + nx * 0.06, py - uy * (w * 0.5 + 0.24) + ny * 0.06, z0 + h + 0.22),
         (px + ux * (w * 0.5 + 0.24) + nx * 0.06, py + uy * (w * 0.5 + 0.24) + ny * 0.06, z0 + h + 0.22),
         (px + ux * (w * 0.5 + 0.24) + nx * 0.20, py + uy * (w * 0.5 + 0.24) + ny * 0.20, z0 + h + 0.22),
         (px - ux * (w * 0.5 + 0.24) + nx * 0.20, py - uy * (w * 0.5 + 0.24) + ny * 0.20, z0 + h + 0.22)],
        mats["stone_pale"])
    m.prism(
        [(px - ux * w * 0.5 + nx * 0.16, py - uy * w * 0.5 + ny * 0.16, z0),
         (px + ux * w * 0.5 + nx * 0.16, py + uy * w * 0.5 + ny * 0.16, z0),
         (px + ux * w * 0.5 + nx * 0.22, py + uy * w * 0.5 + ny * 0.22, z0),
         (px - ux * w * 0.5 + nx * 0.22, py - uy * w * 0.5 + ny * 0.22, z0)],
        [(px - ux * w * 0.5 + nx * 0.16, py - uy * w * 0.5 + ny * 0.16, z0 + h),
         (px + ux * w * 0.5 + nx * 0.16, py + uy * w * 0.5 + ny * 0.16, z0 + h),
         (px + ux * w * 0.5 + nx * 0.22, py + uy * w * 0.5 + ny * 0.22, z0 + h),
         (px - ux * w * 0.5 + nx * 0.22, py - uy * w * 0.5 + ny * 0.22, z0 + h)],
        mats["glass"])
    if mullion:
        m.prism(
            [(px - ux * 0.09 + nx * 0.24, py - uy * 0.09 + ny * 0.24, z0),
             (px + ux * 0.09 + nx * 0.24, py + uy * 0.09 + ny * 0.24, z0),
             (px + ux * 0.09 + nx * 0.28, py + uy * 0.09 + ny * 0.28, z0),
             (px - ux * 0.09 + nx * 0.28, py - uy * 0.09 + ny * 0.28, z0)],
            [(px - ux * 0.09 + nx * 0.24, py - uy * 0.09 + ny * 0.24, z0 + h),
             (px + ux * 0.09 + nx * 0.24, py + uy * 0.09 + ny * 0.24, z0 + h),
             (px + ux * 0.09 + nx * 0.28, py + uy * 0.09 + ny * 0.28, z0 + h),
             (px - ux * 0.09 + nx * 0.28, py - uy * 0.09 + ny * 0.28, z0 + h)],
            mats["stone_pale"])


def _quoins(m, x, y, ux, uy, nx, ny, z0, z1, thick, inward=1):
    """Alternating dressed stone quoins at a wing corner."""
    n = max(2, int((z1 - z0) / 0.95))
    for k in range(n):
        ln = 1.15 if k % 2 == 0 else 0.80
        zz0 = z0 + (z1 - z0) * k / n
        zz1 = min(z1, z0 + (z1 - z0) * (k + 1) / n) - 0.04
        cx0 = x + ux * inward * ln * 0.5 + nx * (thick * 0.5 - 0.10)
        cy0 = y + uy * inward * ln * 0.5 + ny * (thick * 0.5 - 0.10)
        m.prism(
            [(cx0 - nx * 0.30, cy0 - ny * 0.30, zz0),
             (cx0 + ux * inward * ln - nx * 0.30, cy0 + uy * inward * ln - ny * 0.30, zz0),
             (cx0 + ux * inward * ln + nx * 0.12, cy0 + uy * inward * ln + ny * 0.12, zz0),
             (cx0 + nx * 0.12, cy0 + ny * 0.12, zz0)],
            [(cx0 - nx * 0.30, cy0 - ny * 0.30, zz1),
             (cx0 + ux * inward * ln - nx * 0.30, cy0 + uy * inward * ln - ny * 0.30, zz1),
             (cx0 + ux * inward * ln + nx * 0.12, cy0 + uy * inward * ln + ny * 0.12, zz1),
             (cx0 + nx * 0.12, cy0 + ny * 0.12, zz1)],
            mats_glob["stone_pale"] if k % 2 == 0 else mats_glob["stone_warm"])


def _crow_gable(m, x, y, ux, uy, nx, ny, hw, z_eave, z_ridge, mat, mats):
    """Dutch-Renaissance crow-stepped gable at a wing end."""
    steps = 5
    dz = (z_ridge - z_eave) / steps
    for k in range(steps):
        w = hw * (1.0 - k / steps) * 2.0
        z0 = z_eave + k * dz
        m.prism(
            [(x - nx * w * 0.5 - ux * 0.45, y - ny * w * 0.5 - uy * 0.45, z0),
             (x - nx * w * 0.5 + ux * 0.45, y - ny * w * 0.5 + uy * 0.45, z0),
             (x + nx * w * 0.5 + ux * 0.45, y + ny * w * 0.5 + uy * 0.45, z0),
             (x + nx * w * 0.5 - ux * 0.45, y + ny * w * 0.5 - uy * 0.45, z0)],
            [(x - nx * w * 0.5 - ux * 0.40, y - ny * w * 0.5 - uy * 0.40, z0 + dz + 0.10),
             (x - nx * w * 0.5 + ux * 0.40, y - ny * w * 0.5 + uy * 0.40, z0 + dz + 0.10),
             (x + nx * w * 0.5 + ux * 0.40, y + ny * w * 0.5 + uy * 0.40, z0 + dz + 0.10),
             (x + nx * w * 0.5 - ux * 0.40, y + ny * w * 0.5 - uy * 0.40, z0 + dz + 0.10)],
            mat)
        # pale coping stone on each step
        m.prism(
            [(x - nx * (w * 0.5 + 0.04) - ux * 0.47, y - ny * (w * 0.5 + 0.10) - uy * 0.52, z0 + dz),
             (x - nx * (w * 0.5 + 0.04) + ux * 0.47, y - ny * (w * 0.5 + 0.10) + uy * 0.52, z0 + dz),
             (x + nx * (w * 0.5 + 0.04) + ux * 0.47, y + ny * (w * 0.5 + 0.10) + uy * 0.52, z0 + dz),
             (x + nx * (w * 0.5 + 0.04) - ux * 0.47, y + ny * (w * 0.5 + 0.10) - uy * 0.52, z0 + dz)],
            [(x - nx * (w * 0.5 + 0.04) - ux * 0.47, y - ny * (w * 0.5 + 0.10) - uy * 0.52, z0 + dz + 0.12),
             (x - nx * (w * 0.5 + 0.04) + ux * 0.47, y - ny * (w * 0.5 + 0.10) + uy * 0.52, z0 + dz + 0.12),
             (x + nx * (w * 0.5 + 0.04) + ux * 0.47, y + ny * (w * 0.5 + 0.10) + uy * 0.52, z0 + dz + 0.12),
             (x + nx * (w * 0.5 + 0.04) - ux * 0.47, y + ny * (w * 0.5 + 0.10) - uy * 0.52, z0 + dz + 0.12)],
            mats["stone_pale"])


def add_rot_wing(m, p0, p1, width, z0, wall_h, roof_h, wall_mat, roof_mat,
                 plinth_mat, glass, lod, *, hip=0.82, crow=False, dormers=0,
                 quoins=True, mullions=True):
    """Build an oriented castle wing with pitched roof, windows and ornament."""
    x0, y0 = p0
    x1, y1 = p1
    L, ux, uy, nx, ny = _frame(p0, p1)
    if L < 1.0:
        return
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

    # flared battered stone basement down to BASE
    m.prism(ring(BASE, hw + 1.2, 0.8), ring(z0 + 3.0, hw + 0.35, 0.25), plinth_mat)
    m.prism(ring(z0 + 3.0, hw, 0.1), ring(z0 + wall_h, hw, 0.1), wall_mat)
    # coursed sill / string course at the wall head
    if lod < 2:
        m.prism(ring(z0 + wall_h - 0.35, hw + 0.20, 0.20),
                ring(z0 + wall_h - 0.10, hw + 0.20, 0.20), plinth_mat)
    # pitched roof (slate or red clay tile)
    m.prism(ring(z0 + wall_h, hw + 0.45, 0.25),
            ring(z0 + wall_h + roof_h, 0.55, -L * (1.0 - hip) * 0.5), roof_mat)
    if lod < 2:
        # ridge cap
        m.prism(ring(z0 + wall_h + roof_h - 0.08, 0.68, -L * (1.0 - hip) * 0.5 + 0.25),
                ring(z0 + wall_h + roof_h + 0.18, 0.68, -L * (1.0 - hip) * 0.5 + 0.25),
                roof_mat)

    if crow and lod < 2:
        _crow_gable(m, x0, y0, ux, uy, nx, ny, hw, z0 + wall_h,
                    z0 + wall_h + roof_h * 0.92, wall_mat, mats_glob)
        _crow_gable(m, x1, y1, -ux, -uy, nx, ny, hw, z0 + wall_h,
                    z0 + wall_h + roof_h * 0.92, wall_mat, mats_glob)

    if lod < 2 and L >= 7.0:
        nwin = max(2, int(L / (5.4 if lod == 0 else 8.5)))
        for side in (-1, 1):
            for i in range(nwin):
                t = (i + 0.5) / nwin
                wx = x0 + ux * L * t + side * nx * (hw + 0.02)
                wy = y0 + uy * L * t + side * ny * (hw + 0.02)
                for wz0, wh in ((z0 + 5.0, 2.8), (z0 + 9.6, 2.6)):
                    if wz0 + wh < z0 + wall_h - 0.8:
                        _window(m, wx, wy, ux, uy, nx * side, ny * side, wz0,
                                1.35 if lod == 0 else 1.2, wh, mats_glob, mullion=mullions)

    if lod == 0 and dormers:
        for i in range(dormers):
            t = (i + 0.5) / dormers
            for side in (-1, 1):
                cx = x0 + ux * L * t + side * nx * (hw * 0.55)
                cy = y0 + uy * L * t + side * ny * (hw * 0.55)
                dz = z0 + wall_h + roof_h * 0.30
                m.prism(
                    [(cx - ux * 1.0 - nx * side * 0.6, cy - uy * 1.0 - ny * side * 0.6, dz),
                     (cx + ux * 1.0 - nx * side * 0.6, cy + uy * 1.0 - ny * side * 0.6, dz),
                     (cx + ux * 1.0 + nx * side * 0.8, cy + uy * 1.0 + ny * side * 0.8, dz),
                     (cx - ux * 1.0 + nx * side * 0.8, cy - uy * 1.0 + ny * side * 0.8, dz)],
                    [(cx - ux * 0.85 - nx * side * 0.6, cy - uy * 0.85 - ny * side * 0.6, dz + 1.7),
                     (cx + ux * 0.85 - nx * side * 0.6, cy + uy * 0.85 - ny * side * 0.6, dz + 1.7),
                     (cx + ux * 0.85 + nx * side * 0.7, cy + uy * 0.85 + ny * side * 0.7, dz + 1.7),
                     (cx - ux * 0.85 + nx * side * 0.7, cy - uy * 0.85 + ny * side * 0.7, dz + 1.7)],
                    wall_mat)
                # small hipped cap
                m.prism(
                    [(cx - ux * 1.0 - nx * side * 0.7, cy - uy * 1.0 - ny * side * 0.7, dz + 1.7),
                     (cx + ux * 1.0 - nx * side * 0.7, cy + uy * 1.0 - ny * side * 0.7, dz + 1.7),
                     (cx + ux * 1.0 + nx * side * 0.9, cy + uy * 1.0 + ny * side * 0.9, dz + 1.7),
                     (cx - ux * 1.0 + nx * side * 0.9, cy - uy * 1.0 + ny * side * 0.9, dz + 1.7)],
                    [(cx - ux * 0.45, cy - uy * 0.45, dz + 2.5),
                     (cx + ux * 0.45, cy + uy * 0.45, dz + 2.5),
                     (cx + ux * 0.45, cy + uy * 0.45, dz + 2.5),
                     (cx - ux * 0.45, cy - uy * 0.45, dz + 2.5)],
                    roof_mat)

    if lod < 2 and quoins:
        for (qx, qy), inward in ((p0, 1), (p1, -1)):
            for side in (-1, 1):
                _quoins(m, qx, qy, ux, uy, nx * side, ny * side,
                        z0 + 3.0, z0 + wall_h, width, inward)


mats_glob = {}


def add_spired_tower(m, tx, ty, w, z_wall, h_total, shaft_mat, spire_mat, glass, lod,
                     *, lantern=True):
    """Renaissance castle tower with lantern and slender leaded/copper spire."""
    m.block(tx, ty, BASE, w + 1.2, w + 1.2, -BASE + 4.0, shaft_mat, top=(w + 0.3, w + 0.3))
    m.block(tx, ty, 4.0, w, w, z_wall - 4.0, shaft_mat)
    if lod < 2:
        for zz in (6.0, 10.0, 14.0, 18.0):
            m.block(tx, ty, zz, w + 0.35, w + 0.35, 0.30, mats_glob["stone_pale"],
                    top=(w + 0.25, w + 0.25))
        for k in range(4):
            ox = (1 if k % 2 == 0 else -1) * (w * 0.5 - 0.1)
            oy = (1 if k < 2 else -1) * (w * 0.5 - 0.1)
            m.block(tx + ox, ty + oy, 4.0, 0.75, 0.75, z_wall - 4.2, mats_glob["stone_pale"])
        for zz in (z_wall - 4.6, z_wall - 2.4):
            for side in (-1, 1):
                for u in (-w * 0.25, w * 0.25):
                    _window(m, tx + u, ty + side * w * 0.5, 1.0, 0.0, 0.0, side,
                            zz, 1.0, 1.8, mats_glob)
    if lantern:
        m.block(tx, ty, z_wall, w + 0.6, w + 0.6, 3.6, spire_mat, top=(w * 0.62, w * 0.62))
        z1 = z_wall + 3.6
        section(m, tx, ty, [(z1, w * 0.34), (z1 + 4.4, w * 0.32)], glass, 8, math.pi / 8.0)
        if lod < 2:
            for k in range(8):
                a = math.tau * k / 8
                ca, sa = math.cos(a), math.sin(a)
                m.beam((tx + w * 0.36 * ca, ty + w * 0.36 * sa, z1),
                       (tx + w * 0.34 * ca, ty + w * 0.34 * sa, z1 + 4.4),
                       0.34, spire_mat, sides=4)
        z2 = z1 + 4.4
        section(m, tx, ty, [(z2, w * 0.48), (z2 + 0.5, w * 0.42), (z2 + 1.0, w * 0.38),
                            (h_total - 1.0, 0.16)], spire_mat, 8, math.pi / 8.0)
    else:
        m.block(tx, ty, z_wall, w + 0.6, w + 0.6, 3.2, spire_mat, top=(w * 0.50, w * 0.50))
        section(m, tx, ty, [(z_wall + 3.2, w * 0.34), (z_wall + 9.0, w * 0.22),
                            (h_total - 1.0, 0.14)], spire_mat, 8, math.pi / 8.0)
    if lod == 0:
        # arris ribs on the spire
        z0 = z2 if lantern else z_wall + 3.2
        r0 = w * 0.46 if lantern else w * 0.32
        for k in range(8):
            a = math.tau * k / 8
            ca, sa = math.cos(a), math.sin(a)
            m.beam((tx + r0 * ca, ty + r0 * sa, z0),
                   (tx + 0.15 * ca, ty + 0.15 * sa, h_total - 1.2), 0.13,
                   spire_mat, sides=4)
    m.beam((tx, ty, h_total - 1.2), (tx, ty, h_total), 0.14, spire_mat, sides=4)


def add_pyramidal_tower(m, tx, ty, w, z_wall, roof_h, wall_mat, roof_mat, glass, lod):
    """Medieval square stone tower with steep red-tile pyramidal roof."""
    m.block(tx, ty, BASE, w + 1.4, w + 1.4, -BASE + 4.0, wall_mat, top=(w + 0.4, w + 0.4))
    m.block(tx, ty, 4.0, w, w, z_wall - 4.0, wall_mat)
    if lod < 2:
        for zz in (5.0, 9.0, 13.0):
            m.block(tx, ty, zz, w + 0.4, w + 0.4, 0.28, mats_glob["stone_pale"],
                    top=(w + 0.28, w + 0.28))
        for k in range(4):
            ox = (1 if k % 2 == 0 else -1) * (w * 0.5 - 0.05)
            oy = (1 if k < 2 else -1) * (w * 0.5 - 0.05)
            m.block(tx + ox, ty + oy, 4.0, 0.7, 0.7, z_wall - 4.2, mats_glob["stone_pale"])
        for side in (-1, 1):
            for u in (-w * 0.25, w * 0.25):
                _window(m, tx + u, ty + side * w * 0.5, 1.0, 0.0, 0.0, side,
                        z_wall - 6.0, 0.8, 1.7, mats_glob)
    m.block(tx, ty, z_wall, w + 0.8, w + 0.8, roof_h, roof_mat, top=(0.5, 0.5))
    if lod == 0:
        for k in range(4):
            a = math.tau * k / 4 + math.pi / 4
            m.beam((tx + (w * 0.55) * math.cos(a), ty + (w * 0.55) * math.sin(a), z_wall + 0.2),
                   (tx, ty, z_wall + roof_h - 0.2), 0.14, roof_mat, sides=4)


def build(m, lod):
    global mats_glob
    mats = make_materials()
    mats_glob = mats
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
    # 1. Battered Akersneset granite cliff and stone curtain skirt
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

        # battered offsets of the two skirt stages (negative = into the rock)
        def inner_off(z):
            if z <= -4.0:
                return -0.8 + 0.2 * (z - BASE) / (-4.0 - BASE)
            return -0.6 + 0.2 * (z + 4.0) / 6.0

        def outer_off(z):
            if z <= -4.0:
                return 1.6 - 0.7 * (z - BASE) / (-4.0 - BASE)
            return 0.9 - 0.4 * (z + 4.0) / 6.0

        # lod0 bastion buttresses: buried 0.35 m in the rock, 0.55 m proud of
        # its face so no buttress plane can ever graze the bastion surface
        buttresses = []
        if lod == 0 and L >= 12.0:
            bw0 = min(1.9, 0.30 * L - 0.25)
            bw1 = min(1.25, bw0 * 0.68)
            for u in (0.3, 0.7):
                buttresses.append((u, bw0, bw1))

        # strata bands stop short of each buttress (clean step, no coplanar)
        # and 0.25 m short of the segment ends so no band end face shares a
        # vertical plane with the curtain prism end faces at a corner
        edge = 0.25 / L
        spans = [(edge, 1.0 - edge)]
        if buttresses:
            spans = []
            cursor = edge
            for u, bw0, _bw1 in buttresses:
                t0 = max(edge, u - (bw0 + 0.30) / L)
                t1 = min(1.0 - edge, u + (bw0 + 0.30) / L)
                if t0 > cursor + 0.05:
                    spans.append((cursor, t0))
                cursor = max(cursor, t1)
            if cursor < 1.0 - edge - 0.05:
                spans.append((cursor, 1.0 - edge))

        if lod < 2:
            # weathered granite strata bands and a low embrasured sea-wall parapet
            band_zs = (-15.0, -11.0, -7.0, -3.0) if lod == 0 else (-17.0, -9.0)
            band_h = 0.55 if lod == 0 else 0.45
            for zz in band_zs:
                mid = zz + band_h * 0.5
                bi = inner_off(mid) + 0.25      # buried inside the skirt
                bo = outer_off(mid) + 0.32      # >= 0.30 m proud of its face
                for ta, tb in spans:
                    ax, ay = p0[0] + dx * ta, p0[1] + dy * ta
                    bx2, by2 = p0[0] + dx * tb, p0[1] + dy * tb
                    band0 = [
                        (ax + nx * bi, ay + ny * bi, zz),
                        (bx2 + nx * bi, by2 + ny * bi, zz),
                        (bx2 + nx * bo, by2 + ny * bo, zz),
                        (ax + nx * bo, ay + ny * bo, zz),
                    ]
                    band1 = [(x, y, zz + band_h) for x, y, _ in band0]
                    m.prism(band0, band1,
                            mats["cliff_pale"] if (zz // 4) % 2 else cliff)
            if lod == 0:
                # sea-wall gun embrasures along the fjord (+Y) face
                for k in range(1, 4):
                    t = k / 4.0
                    px, py = p0[0] + dx * t + nx * 0.55, p0[1] + dy * t + ny * 0.55
                    _window(m, px, py, dx / L, dy / L, nx, ny, 0.1, 0.7, 1.5, mats,
                            mullion=False)
                # battered bastion buttresses projecting from the cliff face
                for u, bw0, bw1 in buttresses:
                    bx, by = p0[0] + dx * u, p0[1] + dy * u

                    def bring(z, w):
                        bi = inner_off(z) + 0.35
                        bo = outer_off(z) + 0.55
                        return [
                            (bx - dx / L * w + nx * bi, by - dy / L * w + ny * bi, z),
                            (bx + dx / L * w + nx * bi, by + dy / L * w + ny * bi, z),
                            (bx + dx / L * w + nx * bo, by + dy / L * w + ny * bo, z),
                            (bx - dx / L * w + nx * bo, by - dy / L * w + ny * bo, z),
                        ]

                    m.prism(bring(-14.0, bw0), bring(0.8, bw1), mats["cliff"])

    # courtyard paved floor slab at z = 0.0 (keeps headland solid beneath courtyard)
    m.block(5.0, 2.0, -4.0, 54.0, 28.0, 4.1, stone)

    # =========================================================================
    # 2. Main medieval and Renaissance castle ranges around the courtyard
    # =========================================================================
    add_rot_wing(m, (-28.5, 19.2), (8.2, 20.5), 11.8, 0.0, 16.5, 8.2,
                 swarm, slate, stone, glass, lod, hip=0.78, crow=True, dormers=3)
    add_rot_wing(m, (-47.0, 1.5), (-26.0, 16.5), 11.5, 0.0, 13.8, 6.2,
                 stone, tile, stone, glass, lod, hip=0.80, dormers=2)
    add_rot_wing(m, (-41.0, -2.5), (-14.0, -9.5), 9.5, 0.0, 11.5, 4.8,
                 brick, tile, stone, glass, lod, hip=0.85, dormers=2)
    add_rot_wing(m, (-8.5, -18.5), (32.5, -16.5), 10.6, 0.0, 14.2, 6.8,
                 brick, tile, stone, glass, lod, hip=0.82, dormers=3)
    add_rot_wing(m, (33.0, -19.5), (42.5, 10.5), 12.2, 0.0, 16.2, 7.8,
                 brick, slate, stone, glass, lod, hip=0.82, dormers=3)
    add_rot_wing(m, (8.0, 18.0), (41.0, 11.0), 11.2, 0.0, 15.0, 6.8,
                 swarm, slate, stone, glass, lod, hip=0.84, crow=True, dormers=3)
    add_rot_wing(m, (42.0, 13.0), (54.5, 22.8), 11.0, 0.0, 11.8, 4.6,
                 stone, tile, stone, glass, lod, hip=0.80, dormers=1)

    # =========================================================================
    # 3. Iconic Akershus towers and spires
    # =========================================================================
    add_spired_tower(m, 6.5, 22.0, 8.6, 21.0, 41.5, swarm, lead, glass, lod, lantern=True)
    add_spired_tower(m, 33.0, -14.5, 7.6, 21.0, 37.5, brick, copper, glass, lod, lantern=False)
    add_pyramidal_tower(m, -48.5, -1.5, 10.6, 15.8, 6.2, stone, tile, glass, lod)
    add_pyramidal_tower(m, -8.0, -21.5, 9.2, 16.2, 5.4, stone, tile, glass, lod)
    add_pyramidal_tower(m, 53.0, 22.0, 9.6, 14.5, 5.2, stone, tile, glass, lod)

    # low outer coastal bastion parapet + grassy turf rim along the fjord slope (+Y)
    m.block(-2.0, 26.2, BASE, 62.0, 5.4, -BASE - 1.0, cliff, top=(58.0, 4.2))
    m.block(-2.0, 26.2, -1.0, 58.0, 4.2, 3.2, stone, top=(56.0, 3.5))
    m.block(-2.0, 26.2, 2.2, 56.0, 3.5, 1.1, turf, top=(54.0, 2.2))
    if lod == 0:
        for i in range(8):
            px = -30.0 + i * 8.0
            m.block(px, 24.6, 2.4, 2.3, 1.4, 1.0, stone, top=(1.6, 1.0))
            _window(m, px, 26.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.9, 1.4, mats, mullion=False)

    # =========================================================================
    # 4. Solid inner-bailey connecting walls and gate arch
    # =========================================================================
    if lod < 2:
        walls = [
            ((-31.5, 17.0), (-28.0, 18.5), 2.6, 4.3),
            ((-25.0, 17.0), (-20.0, 17.7), 2.4, 3.6),
            ((10.0, 19.0), (14.0, 18.0), 2.4, 3.4),
            ((36.0, 12.0), (39.0, 11.0), 2.2, 3.0),
            ((-11.0, -12.0), (-7.5, -13.0), 2.4, 3.4),
            ((24.0, -12.0), (28.0, -12.5), 2.4, 3.2),
        ]
        for p0, p1, th, h in walls:
            L, ux, uy, nx, ny = _frame(p0, p1)
            m.prism(
                [(p0[0] - nx * th * 0.5, p0[1] - ny * th * 0.5, 0.0),
                 (p1[0] - nx * th * 0.5, p1[1] - ny * th * 0.5, 0.0),
                 (p1[0] + nx * th * 0.5, p1[1] + ny * th * 0.5, 0.0),
                 (p0[0] + nx * th * 0.5, p0[1] + ny * th * 0.5, 0.0)],
                [(p0[0] - nx * th * 0.5, p0[1] - ny * th * 0.5, h),
                 (p1[0] - nx * th * 0.5, p1[1] - ny * th * 0.5, h),
                 (p1[0] + nx * th * 0.5, p1[1] + ny * th * 0.5, h),
                 (p0[0] + nx * th * 0.5, p0[1] + ny * th * 0.5, h)],
                stone)
            if lod == 0:
                for k in range(max(1, int(L / 2.2))):
                    t = (k + 0.5) / max(1, int(L / 2.2))
                    px, py = p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t
                    m.block(px, py, h, 1.1, th + 0.4, 0.75, stone)
        # arched inner gate in the south-west connecting wall
        if lod == 0:
            gx, gy = -47.5, 8.0
            m.prism(
                [(-50.0, 5.0, 0.0), (-45.0, 5.0, 0.0), (-45.0, 11.0, 0.0), (-50.0, 11.0, 0.0)],
                [(-50.0, 5.0, 6.0), (-45.0, 5.0, 6.0), (-45.0, 11.0, 6.0), (-50.0, 11.0, 6.0)],
                stone)
            m.block(gx, gy, 0.0, 2.0, 1.2, 3.8, mats["glass"])


if __name__ == "__main__":
    export("akershus-fortress", SIZE, build)
