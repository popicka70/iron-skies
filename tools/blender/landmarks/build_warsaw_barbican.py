"""Author Warsaw Barbican & 1937-38 Old Town Defensive Walls (mid-June 1944 state).

Wave 18A model-only polish: real pointed 4-arch bridge rings/piers/vault ribs,
corbelled machicolation and crenellated parapet embrasures on the western
Zachwatowicz arc and gatehouse, weathered brick course bands with stone coping
on the walls, and detailed Baszta Prochowa masonry/fenestration.  Footprint,
heading, pivot, wall spines and the pre-1952 partial state are unchanged.
"""

from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import concave_cap
from landmark_mesh import Mesh, export, material

BASE = -5.0

# Baszta Prochowa (Powder Tower, way/1564552440) in Barbican model frame.
POWDER_TOWER = [
    (-44.709, -10.342), (-44.993, -12.262), (-36.606, -13.936), (-36.236, -10.865),
    (-36.493, -9.762), (-36.995, -8.831), (-37.810, -7.950), (-38.800, -7.340),
    (-40.300, -6.990), (-41.580, -7.110), (-42.850, -7.660), (-43.710, -8.390),
    (-44.410, -9.430),
]


def _quad(m: Mesh, pts, mat, outward) -> None:
    u = (pts[1][0] - pts[0][0], pts[1][1] - pts[0][1], pts[1][2] - pts[0][2])
    v = (pts[2][0] - pts[0][0], pts[2][1] - pts[0][1], pts[2][2] - pts[0][2])
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
         u[0] * v[1] - u[1] * v[0])
    face = (0, 1, 2, 3) if (n[0] * outward[0] + n[1] * outward[1] +
                            n[2] * outward[2]) > 0 else (3, 2, 1, 0)
    m.add(list(pts), [face], mat)


def _pointed_profile(half_span: float, spring: float, crown: float, steps: int = 5):
    """2D (y,z) pointed-arch profile from left springing to right springing."""
    pts = []
    for i in range(steps + 1):
        t = i / steps
        pts.append((-half_span * (1.0 - t),
                    spring + (crown - spring) * (1.0 - (1.0 - t) ** 2)))
    for i in range(steps - 1, -1, -1):
        t = i / steps
        pts.append((half_span * (1.0 - t),
                    spring + (crown - spring) * (1.0 - (1.0 - t) ** 2)))
    return pts


def _wall_strip(m: Mesh, spine: list[tuple[float, float]], half_w: float,
                z0: float, z1: float, mat, stone, *, merlons: bool = False,
                merlon_h: float = 1.1, lod: int = 0, courses: int = 2,
                slits: bool = True, dark=None) -> None:
    """Extrude a thick wall along a 2D polyline with coping, courses and battlements."""
    for (x0, y0), (x1, y1) in zip(spine, spine[1:]):
        dx, dy = x1 - x0, y1 - y0
        seg_len = math.hypot(dx, dy)
        if seg_len < 0.05:
            continue
        nx, ny = -dy / seg_len * half_w, dx / seg_len * half_w
        ux, uy = dx / seg_len, dy / seg_len
        # wall body stops just under the coping
        zc = z1 - 0.26
        lo = [(x0 - nx, y0 - ny, z0), (x1 - nx, y1 - ny, z0),
              (x1 + nx, y1 + ny, z0), (x0 + nx, y0 + ny, z0)]
        m.prism(lo, [(p[0], p[1], zc) for p in lo], mat)
        # stone coping (small overhang on the outer face)
        co = half_w + 0.035
        nxo, nyo = -dy / seg_len * co, dx / seg_len * co
        cpol = [(x0 - nxo, y0 - nyo, zc), (x1 - nxo, y1 - nyo, zc),
                (x1 + nxo, y1 + nyo, zc), (x0 + nxo, y0 + nyo, zc)]
        m.prism(cpol, [(p[0], p[1], z1) for p in cpol], stone)
        if courses and lod < 2:
            for k in range(courses):
                zz = z0 + (zc - z0) * (k + 1) / (courses + 1)
                w = half_w + 0.035
                px, py = -dy / seg_len * w, dx / seg_len * w
                b = [(x0 - px, y0 - py, zz), (x1 - px, y1 - py, zz),
                     (x1 + px, y1 + py, zz), (x0 + px, y0 + py, zz)]
                m.prism(b, [(p[0], p[1], zz + 0.10) for p in b], stone)
        if slits and dark is not None and lod < 2:
            n_s = max(1, int(seg_len // 4.5))
            for i in range(n_s):
                t = (i + 0.5) / n_s
                sx, sy = x0 + dx * t, y0 + dy * t
                ox = sx + (-uy) * (half_w - 0.03)
                oy = sy + ux * (half_w - 0.03)
                m.block(ox, oy, z0 + 2.6, 0.14, 0.16, 0.9, dark)
        if merlons and lod < 2:
            n_m = max(1, int(seg_len // 2.4))
            px, py = -uy, ux
            for i in range(n_m):
                t = (i + 0.5) / n_m
                mx, my = x0 + dx * t, y0 + dy * t
                ox = mx + px * (half_w * 0.55)
                oy = my + py * (half_w * 0.55)
                mw = 1.05
                mt = half_w * 0.52
                b = [(ox - ux * mw * 0.5 - px * mt, oy - uy * mw * 0.5 - py * mt, z1),
                     (ox + ux * mw * 0.5 - px * mt, oy + uy * mw * 0.5 - py * mt, z1),
                     (ox + ux * mw * 0.5 + px * mt, oy + uy * mw * 0.5 + py * mt, z1),
                     (ox - ux * mw * 0.5 + px * mt, oy - uy * mw * 0.5 + py * mt, z1)]
                m.prism(b, [(p[0], p[1], z1 + merlon_h) for p in b], mat)
                # low embrasure sill between merlons
                if i < n_m - 1:
                    tx = x0 + dx * (i + 1) / n_m
                    ty = y0 + dy * (i + 1) / n_m
                    m.block(tx, ty, z1, 0.55, mt * 1.4, merlon_h * 0.34, stone)


def _arc_ring(cx: float, cy: float, r_in: float, r_out: float,
              a0: float, a1: float, steps: int, z0: float, z1: float,
              m: Mesh, mat) -> None:
    """Extrude a thick curved masonry arc between angles a0 and a1."""
    for i in range(steps):
        t0 = a0 + (a1 - a0) * (i / steps)
        t1 = a0 + (a1 - a0) * ((i + 1) / steps)
        c0, s0 = math.cos(t0), math.sin(t0)
        c1, s1 = math.cos(t1), math.sin(t1)
        lo = [(cx + r_in * c0, cy + r_in * s0, z0),
              (cx + r_out * c0, cy + r_out * s0, z0),
              (cx + r_out * c1, cy + r_out * s1, z0),
              (cx + r_in * c1, cy + r_in * s1, z0)]
        hi = [(p[0], p[1], z1) for p in lo]
        m.prism(lo, hi, mat)


def _arch_face(m: Mesh, x_face: float, yc: float, half_span: float,
               spring: float, crown: float, stone, dark, lod: int,
               *, outward: float) -> None:
    """Pointed arch opening, voussoir ring and keystone on one bridge face."""
    prof = _pointed_profile(half_span, spring, crown, 5)
    pts = [(x_face + outward * 0.02, yc + y, z) for y, z in prof]
    # dark recessed opening (single-layer panel behind the ring)
    panel = [(x_face - outward * 0.16, yc + y, z) for y, z in prof]
    panel = [(p[0], p[1], max(p[2], 0.05)) for p in panel]
    m.add(panel, [tuple(range(len(panel))) if outward < 0
                  else tuple(reversed(range(len(panel))))], dark)
    # voussoirs along the pointed arch
    prev = (x_face + outward * 0.10, yc + prof[0][0], prof[0][1])
    for y, z in prof[1:]:
        nxt = (x_face + outward * 0.10, yc + y, z)
        m.beam(prev, nxt, 0.22 if lod == 0 else 0.28, stone, sides=4)
        prev = nxt
    # jamb responds and keystone
    for sy in (-1.0, 1.0):
        m.beam((x_face + outward * 0.10, yc + sy * (half_span + 0.16), 0.1),
               (x_face + outward * 0.10, yc + sy * (half_span + 0.16), spring),
               0.30, stone, sides=4)
    m.block(x_face + outward * 0.12, yc, crown - 0.35, 0.30, 0.55, 0.55, stone)


def _build_bridge(m: Mesh, lod: int, brick, brick_dark, stone, cobble, dark) -> None:
    """Four pointed arch spans on five piers with cutwaters and vault ribs."""
    bx = 0.5
    pier_y = (-13.35, -9.55, -5.75, -1.95, 1.85)
    deck_z, spring, crown = 3.75, 2.45, 3.62
    # deck and parapets
    m.block(bx, -5.75, deck_z, 6.5, 15.9, 0.55, brick)
    m.block(bx, -5.75, deck_z + 0.55, 5.0, 15.9, 0.16, cobble)
    for sx in (bx - 2.95, bx + 2.95):
        m.block(sx, -5.75, deck_z + 0.55, 0.55, 15.9, 1.05, brick)
        m.block(sx, -5.75, deck_z + 1.60, 0.68, 15.9, 0.22, stone)
    # piers with cutwaters and stone caps
    for py in pier_y:
        m.block(bx, py, BASE, 6.3, 0.95, spring - BASE, brick_dark)
        m.block(bx, py, spring, 6.5, 1.15, 0.42, stone)
        if lod < 2:
            for sx in (-1.0, 1.0):
                cut = [(bx + sx * 3.12, py - 0.47, BASE),
                       (bx + sx * 3.75, py, BASE),
                       (bx + sx * 3.12, py + 0.47, BASE)]
                m.prism(cut, [(x, y, spring - 0.25) for x, y, _ in cut], brick_dark)
                ccx = sum(p[0] for p in cut) / 3.0
                ccy = sum(p[1] for p in cut) / 3.0
                cap = [(ccx + (x - ccx) * 0.82, ccy + (y - ccy) * 0.82,
                        spring - 0.25) for x, y, _ in cut]
                m.prism(cap, [(x, y, spring + 0.20) for x, y, _ in cap], stone)
    # four pointed openings: dark faces, voussoir rings, vault ribs
    for i in range(4):
        yc = 0.5 * (pier_y[i] + pier_y[i + 1])
        hs = 0.5 * (pier_y[i + 1] - pier_y[i]) - 0.50
        for outward in (-1.0, 1.0):
            _arch_face(m, bx + outward * 3.22, yc, hs, spring, crown,
                       stone, dark, lod, outward=outward)
        if lod < 2:
            prof = _pointed_profile(hs, spring, crown, 4)
            for rx in (bx - 1.05, bx + 1.05):
                prev = (rx, yc + prof[0][0], prof[0][1])
                for y, z in prof[1:]:
                    nxt = (rx, yc + y, z)
                    m.beam(prev, nxt, 0.14, stone, sides=4)
                    prev = nxt
            # cross rib at the crown
            m.beam((bx - 3.1, yc, crown - 0.06), (bx + 3.1, yc, crown - 0.06),
                   0.16, stone, sides=4)


def _build_barbican_core(m: Mesh, lod: int, brick, brick_dark, stone, cobble,
                         dark) -> None:
    """Barbican drum, four-arch bridge and 1937-38 Zachwatowicz partial drum."""
    # Semicircular moat court paving flush with grade.
    _arc_ring(0.0, 4.0, 0.05, 9.5, -0.18, math.pi + 0.18, 14 if lod < 2 else 8,
              BASE, 0.25, m, cobble)
    m.block(0.5, -5.8, BASE, 6.8, 15.2, 0.15 - BASE, cobble)
    _build_bridge(m, lod, brick, brick_dark, stone, cobble, dark)

    # Semicircular Barbican drum (centre (0.0, 4.0), r_out=9.6, r_in=6.4).
    steps = 22 if lod == 0 else (14 if lod == 1 else 10)
    _arc_ring(0.0, 4.0, 6.2, 9.65, -0.20, math.pi + 0.20, steps, BASE, 4.4, m, brick)
    if lod < 2:
        # weathered brick courses and a stone plinth ring on the drum
        _arc_ring(0.0, 4.0, 6.18, 9.75, -0.20, math.pi + 0.20, steps, BASE, 0.55, m, stone)
        for zz in (2.4, 3.7):
            _arc_ring(0.0, 4.0, 6.15, 9.72, -0.20, math.pi + 0.20, steps, zz, zz + 0.10,
                      m, stone)
        # arrow slits on the drum
        for k in range(9):
            ang = 0.06 * math.pi + (0.88 * math.pi) * k / 8
            px = 9.55 * math.cos(ang)
            py = 4.0 + 9.55 * math.sin(ang)
            m.block(px, py, 1.6, 0.22, 0.22, 1.2, dark)

    # 1937-38 Zachwatowicz western arc & flank restoration (theta 0.52*pi .. pi+0.18):
    w_steps = 12 if lod == 0 else (9 if lod == 1 else 6)
    _arc_ring(0.0, 4.0, 6.5, 9.4, 0.52 * math.pi, math.pi + 0.18, w_steps,
              4.4, 7.35, m, brick)
    if lod < 2:
        # corbelled machicolation floor and parapet with embrasures
        _arc_ring(0.0, 4.0, 8.55, 9.92, 0.52 * math.pi, math.pi + 0.18, w_steps,
                  7.35, 7.85, m, brick)
        for i in range(w_steps):
            ang = 0.55 * math.pi + (0.60 * math.pi) * ((i + 0.5) / w_steps)
            for rr, hh in ((9.12, 0.55), (9.62, 0.45)):
                m.block(rr * math.cos(ang), 4.0 + rr * math.sin(ang),
                        6.85, 0.36, 0.36, hh, brick_dark)
            # machicolation opening between the corbels
            m.block(9.28 * math.cos(ang + 0.05), 4.0 + 9.28 * math.sin(ang + 0.05),
                    7.05, 0.30, 0.30, 0.55, dark)
        # merlons with deep embrasures on the parapet
        n_m = w_steps * 2
        for i in range(n_m):
            ang = 0.54 * math.pi + (0.61 * math.pi) * ((i + 0.5) / n_m)
            if i % 2 == 0:
                px, py = 9.55 * math.cos(ang), 4.0 + 9.55 * math.sin(ang)
                m.block(px, py, 7.85, 0.62, 0.62, 1.15, brick)
            else:
                px, py = 9.55 * math.cos(ang), 4.0 + 9.55 * math.sin(ang)
                m.block(px, py, 7.85, 0.45, 0.45, 0.35, stone)
        _arc_ring(0.0, 4.0, 8.60, 9.90, 0.52 * math.pi, math.pi + 0.18, w_steps,
                  7.85, 8.02, m, stone)

    # Western gatehouse bastion flanking the bridge head (joins western outer wall).
    m.block(-4.8, 1.8, BASE, 4.2, 4.2, 9.0 - BASE, brick)
    m.block(-4.8, 1.8, 9.0, 4.6, 4.6, 0.35, brick_dark)
    if lod < 2:
        # corbel table, machicolation and crenellated parapet
        for dx in (-1.7, -0.55, 0.55, 1.7):
            for dy in (-1.7, 1.7):
                m.block(-4.8 + dx, 1.8 + dy, 8.35, 0.42, 0.42, 0.65, brick_dark)
                m.block(-4.8 + dy, 1.8 + dx, 8.35, 0.42, 0.42, 0.65, brick_dark)
        m.block(-4.8, 1.8, 9.0, 4.75, 4.75, 0.95, brick)
        m.block(-4.8, 1.8, 9.95, 4.95, 4.95, 0.22, stone)
        for dx in (-1.75, -0.6, 0.6, 1.75):
            m.block(-4.8 + dx, 4.15, 9.55, 0.45, 0.28, 0.40, dark)
            m.block(-4.8 + dx, -0.55, 9.55, 0.45, 0.28, 0.40, dark)
        for dx in (-1.55, -0.35, 0.85):
            m.block(-4.8 + dx, 4.15, 10.17, 1.0, 0.55, 1.05, brick)
            m.block(-4.8 + dx, -0.55, 10.17, 1.0, 0.55, 1.05, brick)
        # pointed gate arches on the south and west faces
        for xx, yy, nx, ny in ((-4.8, 4.17, 0.0, 1.0), (-6.92, 1.8, -1.0, 0.0)):
            ux, uy = -ny, nx
            prof = _pointed_profile(0.95, 1.3, 3.1, 4)
            pts = [(xx + nx * 0.02 + ux * y, yy + ny * 0.02 + uy * y, z)
                   for y, z in prof]
            m.add(pts, [tuple(range(len(pts))) if nx + ny > 0
                        else tuple(reversed(range(len(pts))))], dark)
            for a, b in zip(prof, prof[1:]):
                m.beam((xx + nx * 0.10 + ux * a[0], yy + ny * 0.10 + uy * a[0], a[1]),
                       (xx + nx * 0.10 + ux * b[0], yy + ny * 0.10 + uy * b[0], b[1]),
                       0.22, stone, sides=4)

    # Eastern stepped-down partial wall stub (pre-1952 Podwale tenement overlap edge).
    _arc_ring(0.0, 4.0, 6.7, 9.4, -0.18, 0.28 * math.pi, 5, 4.4, 5.8, m, brick_dark)
    if lod < 2:
        _arc_ring(0.0, 4.0, 6.65, 9.45, -0.18, 0.28 * math.pi, 5, 5.8, 6.05, m, stone)


def _build_powder_tower(m: Mesh, lod: int, brick, brick_dark, stone, roof_tile,
                        dark) -> None:
    """Baszta Prochowa (way/1564552440) restored 1937-38 by Jan Zachwatowicz."""
    concave_cap.prism_ring(m, POWDER_TOWER, BASE, 13.4, brick)
    cx, cy = -40.5, -10.6
    if lod < 2:
        # battered stone plinth and horizontal course bands
        plinth = [(cx + (x - cx) * 1.035, cy + (y - cy) * 1.035) for x, y in POWDER_TOWER]
        concave_cap.prism_ring(m, plinth, BASE, 1.25, stone)
        for zz in (3.6, 6.9, 10.1, 12.6):
            ring = [(cx + (x - cx) * 1.02, cy + (y - cy) * 1.02) for x, y in POWDER_TOWER]
            concave_cap.prism_ring(m, ring, zz, zz + 0.11, brick_dark)
        # two rows of pointed windows with stone surrounds
        for ax, ay in ((-40.5, -7.05), (-43.8, -8.3), (-37.1, -8.7)):
            for z0, h in ((4.4, 2.6), (8.8, 2.6)):
                prof = _pointed_profile(0.36, z0 + 0.8, z0 + h, 3)
                pts = [(ax + y * 0.9, ay + 0.12, z) for y, z in prof]
                m.add(pts, [tuple(reversed(range(len(pts))))], dark)
                for a, b in zip(prof, prof[1:]):
                    m.beam((ax + a[0] * 0.9, ay + 0.14, a[1]),
                           (ax + b[0] * 0.9, ay + 0.14, b[1]), 0.13, stone, sides=4)
                m.block(ax, ay + 0.14, z0 - 0.15, 1.05, 0.16, 0.18, stone)
    cornice = [(cx + (x - cx) * 1.05, cy + (y - cy) * 1.05) for x, y in POWDER_TOWER]
    concave_cap.prism_ring(m, cornice, 12.9, 13.6, brick_dark)
    # Polygonal conical cap seated directly on POWDER_TOWER footprint shifted cleanly inward.
    cone_lo = [(x, y, 13.6) for x, y in POWDER_TOWER]
    cone_hi = [(cx + (x - cx) * 0.03, cy + (y - cy) * 0.03, 20.4) for x, y in POWDER_TOWER]
    m.prism(cone_lo, cone_hi, roof_tile)
    if lod == 0:
        # brick corbel table under the cap
        for i in range(len(POWDER_TOWER)):
            x0, y0 = POWDER_TOWER[i]
            x1, y1 = POWDER_TOWER[(i + 1) % len(POWDER_TOWER)]
            m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), 13.1, 0.34, 0.34, 0.45, brick_dark)


def build(m: Mesh, lod: int) -> None:
    brick = material("Warsaw Medieval Brick", (.47, .21, .15), .93)
    brick_dark = material("Weathered Moat Brick", (.34, .16, .12), .95)
    stone = material("Moat Stone Coping", (.55, .50, .43), .92)
    roof_tile = material("Powder Tower Tile", (.54, .23, .14), .88)
    cobble = material("Moat Cobble Paving", (.39, .37, .33), .95)
    dark = material("Embrasure Shadow", (.09, .08, .08), .95)

    # 1. Barbican 4-arch bridge + 1937-38 partial drum.
    _build_barbican_core(m, lod, brick, brick_dark, stone, cobble, dark)

    # 2. Western outer Old Town wall (way/135770018) joining Barbican bridge neck & Baszta Prochowa.
    outer_w = [
        (-52.0, -10.5), (-44.9, -11.9), (-36.5, -13.1),
        (-25.0, -15.0), (-14.0, -17.0), (-4.5, -18.8), (-3.8, -12.7), (-2.4, -12.7),
    ]
    _wall_strip(m, outer_w, 1.15, BASE, 7.6, brick, stone, merlons=True, lod=lod,
                dark=dark)
    _build_powder_tower(m, lod, brick, brick_dark, stone, roof_tile, dark)

    # 3. Western inner Old Town curtain wall (way/38091396, Miedzymurze) + gate pier.
    inner_w = [
        (-52.0, -23.8), (-43.1, -26.7), (-27.0, -29.9),
        (-12.8, -32.8), (-5.1, -35.0), (-3.8, -24.5),
    ]
    _wall_strip(m, inner_w, 0.95, BASE, 5.2, brick, stone,
                merlons=(lod == 0), merlon_h=0.9, lod=lod, dark=dark)
    # Inner Nowomiejska gate bastion pier closing the Miedzymurze turn cleanly.
    m.block(-4.0, -24.6, BASE, 3.2, 3.2, 6.4 - BASE, brick)
    if lod < 2:
        m.block(-4.0, -24.6, 6.4, 3.4, 3.4, 0.25, stone)
        m.block(-4.0, -24.6, 6.65, 2.9, 2.9, 0.8, brick)

    # 4. Truncated eastern wall stub emerging east of Barbican bridge (pre-1952 clearance).
    east_stub = [(3.4, -13.4), (6.5, -13.6), (6.5, -21.2), (14.5, -21.6), (22.0, -22.2)]
    _wall_strip(m, east_stub, 1.05, BASE, 4.4, brick_dark, stone, merlons=False,
                lod=lod, courses=1, slits=False)
    # clean brick cap and end pier on the truncated stub
    if lod < 2:
        m.block(6.5, -17.4, 4.4, 2.35, 7.8, 0.30, brick)
        m.block(21.7, -22.2, 4.4, 1.2, 1.2, 0.65, brick_dark)


if __name__ == "__main__":
    export("warsaw-barbican", (20.291, 27.409), build)
