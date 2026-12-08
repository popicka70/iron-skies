"""Author St John's Archcathedral, Warsaw (mid-June 1944 Idzkowski state)."""

from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import concave_cap
from landmark_mesh import Mesh, export, material

BASE = -10.0  # Deep plinth for max_skirt across 5.9 m Warsaw Old Town slope.
NAVE_Y = -0.5

# Pinned OSM outer footprint way/404052334 in model frame (+X ENE toward apse).
RING = [
    (-21.477, 13.291), (-29.399, 13.390), (-31.737, 15.951), (-33.300, 14.772),
    (-31.598, 12.832), (-31.962, 5.779), (-33.735, 5.855), (-33.750, 3.788),
    (-32.126, 3.660), (-32.269, -4.765), (-33.717, -4.746), (-33.755, -6.839),
    (-32.276, -6.855), (-32.263, -11.440), (-32.738, -13.806), (-32.108, -14.360),
    (-21.452, -14.370), (-21.460, -16.322), (-20.385, -16.349), (-20.374, -14.447),
    (-13.984, -14.514), (-13.900, -16.469), (-13.074, -16.523), (-12.934, -14.474),
    (-6.306, -14.613), (-6.290, -16.601), (-5.104, -16.588), (-5.055, -14.781),
    (1.491, -14.832), (1.482, -16.859), (2.645, -16.903), (2.767, -14.715),
    (7.461, -15.035), (7.446, -18.586), (22.972, -18.076), (23.085, -24.095),
    (25.873, -24.085), (26.201, -17.842), (25.908, -10.318), (27.767, -10.179),
    (27.530, -8.228), (31.573, -5.649), (33.756, -5.504), (32.097, -4.657),
    (32.423, -3.369), (33.633, -2.719), (33.608, -1.765), (32.477, -0.938),
    (32.192, 0.414), (33.756, 1.104), (33.414, 2.123), (31.588, 1.297),
    (28.926, 3.255), (30.325, 3.555), (32.577, 5.613), (33.107, 17.765),
    (30.524, 21.138), (24.779, 21.235), (24.779, 24.095), (18.924, 23.693),
    (18.820, 19.486), (16.329, 19.290), (15.147, 17.210), (10.235, 17.400),
    (10.152, 18.191), (2.977, 18.338), (2.786, 17.236), (-13.137, 17.672),
    (-17.377, 18.572), (-20.569, 17.846), (-20.852, 14.439), (-21.397, 14.429),
]


def _poly(m: Mesh, pts: list[tuple[float, float]], z0: float, z1: float, mat) -> None:
    concave_cap.prism_ring(m, pts, z0, z1, mat)


def _oct_turret(m: Mesh, cx: float, cy: float, r: float, z0: float, z1: float,
                mat, cap_mat, crown_h: float = 1.6, pinnacles: bool = True,
                lod: int = 0, *, ribs: bool = True) -> None:
    n = 8 if lod < 2 else 6
    ring = [(cx + r * math.cos(2 * math.pi * i / n + math.pi / n),
             cy + r * math.sin(2 * math.pi * i / n + math.pi / n)) for i in range(n)]
    # battered base and shaft
    base = [(cx + r * 1.10 * math.cos(2 * math.pi * i / n + math.pi / n),
             cy + r * 1.10 * math.sin(2 * math.pi * i / n + math.pi / n))
            for i in range(n)]
    m.prism([(x, y, z0) for x, y in base], [(x, y, z0 + 0.55) for x, y in base], cap_mat)
    m.prism([(x, y, z0 + 0.55) for x, y in base], [(x, y, z0 + 0.9) for x, y in base], mat)
    m.prism([(x, y, z0 + 0.9) for x, y in ring], [(x, y, z1) for x, y in ring], mat)
    if lod < 2:
        # string courses and vertical shaft ribs
        for zz in (z0 + 0.9, (z0 + z1) * 0.5, z1 - 0.4):
            rr = [(cx + r * 1.04 * math.cos(2 * math.pi * i / n + math.pi / n),
                   cy + r * 1.04 * math.sin(2 * math.pi * i / n + math.pi / n))
                  for i in range(n)]
            m.prism([(x, y, zz) for x, y in rr], [(x, y, zz + 0.22) for x, y in rr],
                    cap_mat)
        if ribs:
            for i in range(n):
                ang = 2 * math.pi * i / n + math.pi / n
                px, py = cx + r * 1.0 * math.cos(ang), cy + r * 1.0 * math.sin(ang)
                m.block(px, py, z0 + 1.0, r * 0.20, r * 0.20, z1 - z0 - 1.6, cap_mat)
        corbel = [(cx + r * 1.16 * math.cos(2 * math.pi * i / n + math.pi / n),
                   cy + r * 1.16 * math.sin(2 * math.pi * i / n + math.pi / n))
                  for i in range(n)]
        m.prism([(x, y, z1 - 0.65) for x, y in corbel],
                [(x, y, z1 + 0.30) for x, y in corbel], cap_mat)
        # deep crenellated parapet: alternating merlons and open embrasures
        for i in range(n):
            ang = 2 * math.pi * i / n + math.pi / n
            px = cx + r * 0.96 * math.cos(ang)
            py = cy + r * 0.96 * math.sin(ang)
            if i % 2 == 0:
                m.block(px, py, z1 + 0.30, r * 0.50, r * 0.50, crown_h, cap_mat)
                if pinnacles and lod == 0:
                    m.block(px, py, z1 + 0.30 + crown_h, r * 0.28, r * 0.28,
                            0.9, cap_mat, top=(0.05, 0.05))
                    for dz, sc in ((0.0, 1.0), (0.55, 0.72)):
                        m.block(px + sc * r * 0.30, py, z1 + 0.45 + crown_h + dz,
                                r * 0.16, r * 0.16, 0.24, cap_mat)
            else:
                # low embrasure sill between the merlons
                m.block(px, py, z1 + 0.30, r * 0.36, r * 0.36, crown_h * 0.42, mat)



def _gable_prism(m: Mesh, x0: float, x1: float, cy: float, half_w: float,
                 ze: float, zr: float, mat, wall_mat=None, *, east_hip: bool = False) -> None:
    if east_hip:
        hx = x1 - half_w * 0.75
        pts = [(x0, cy - half_w, ze), (hx, cy - half_w, ze),
               (x1, cy, ze), (hx, cy + half_w, ze), (x0, cy + half_w, ze)]
        apex = [(x0, cy, zr), (hx, cy, zr)]
        m.add(
            pts + apex,
            [(0, 1, 6, 5), (1, 2, 6), (2, 3, 6), (3, 4, 5, 6), (4, 0, 5)],
            mat,
        )
    else:
        pts = [(x0, cy - half_w, ze), (x1, cy - half_w, ze),
               (x1, cy + half_w, ze), (x0, cy + half_w, ze),
               (x0, cy, zr), (x1, cy, zr)]
        m.add(pts, [(0, 1, 5, 4), (2, 3, 4, 5)], mat)
        if wall_mat is not None:
            m.add(pts, [(3, 0, 4), (1, 2, 5)], wall_mat)


def _add_rose(m: Mesh, cx: float, cy: float, cz: float, radius: float,
              mat_frame, mat_dark, lod: int) -> None:
    n = 16 if lod == 0 else 8
    rim_f = [(cx - 0.14, cy + radius * math.cos(2 * math.pi * i / n),
              cz + radius * math.sin(2 * math.pi * i / n)) for i in range(n)]
    rim_b = [(cx + 0.14, y, z) for _, y, z in rim_f]
    in_f = [(cx - 0.22, cy + (radius - 0.38) * math.cos(2 * math.pi * i / n),
             cz + (radius - 0.38) * math.sin(2 * math.pi * i / n)) for i in range(n)]
    in_b = [(cx + 0.04, y, z) for _, y, z in in_f]
    m.prism(rim_b, rim_f, mat_frame)
    m.prism(in_b, in_f, mat_dark)
    if lod < 2:
        # radial tracery, inner ring and hub of the wheel window
        spokes = 12 if lod == 0 else 8
        for i in range(spokes):
            a = 2 * math.pi * i / spokes
            m.beam((cx - 0.24, cy + 0.24 * math.cos(a), cz + 0.24 * math.sin(a)),
                   (cx - 0.24, cy + (radius - 0.30) * math.cos(a),
                    cz + (radius - 0.30) * math.sin(a)), 0.085, mat_frame, sides=4)
        for rr, wdt in ((0.28, 0.10), (radius * 0.58, 0.08)):
            seg = 12 if lod == 0 else 8
            pts = [(cx - 0.24, cy + rr * math.cos(2 * math.pi * i / seg),
                    cz + rr * math.sin(2 * math.pi * i / seg))
                   for i in range(seg + 1)]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, wdt, mat_frame, sides=4)


def _portal_lancet(m: Mesh, x_face: float, y: float, z0: float, w: float, h: float,
                   mat_frame, mat_dark, lod: int, *, orders: int = 2) -> None:
    """Pointed lancet with nested moulded orders on a west-facing (-X) plane."""
    hw = w * 0.5
    spring = z0 + h - w * 0.62
    m.add([(x_face - 0.01, y - hw, z0), (x_face - 0.01, y + hw, z0),
           (x_face - 0.01, y + hw, spring), (x_face - 0.01, y, z0 + h),
           (x_face - 0.01, y - hw, spring)],
          [(4, 3, 2, 1, 0)], mat_dark)
    for k in range(orders):
        xk = x_face - 0.02 - k * 0.03
        hwk = hw + 0.16 + k * 0.14
        zsk = z0
        top = z0 + h + 0.16 + k * 0.12
        springk = top - (hwk * 1.24)
        m.beam((xk, y - hwk, zsk), (xk, y - hwk, springk), 0.10, mat_frame, sides=4)
        m.beam((xk, y + hwk, zsk), (xk, y + hwk, springk), 0.10, mat_frame, sides=4)
        steps = 4 if lod == 0 else 3
        prev = (xk, y - hwk, springk)
        for i in range(1, steps + 1):
            a = math.pi * i / steps
            p = (xk, y - hwk * math.cos(a),
                 springk + (top - springk) * math.sin(a))
            m.beam(prev, p, 0.10, mat_frame, sides=4)
            prev = p



def _add_west_facade(m: Mesh, lod: int, cream, trim, dark, roof_m) -> None:
    """Adam Idzkowski 1837-1842 English Neo-Gothic west screen facade."""
    fx0, fx1 = -32.2, -29.6
    # Tall central screen recessed slightly behind octagonal buttress turrets & porch.
    m.block(0.5 * (fx0 + fx1), NAVE_Y, 0.0, fx1 - fx0, 11.4, 30.8, cream)
    for w, z0, z1 in ((8.6, 30.8, 32.6), (5.4, 32.6, 34.2), (2.4, 34.2, 35.6)):
        m.block(0.5 * (fx0 + fx1) - 0.05, NAVE_Y, z0, fx1 - fx0 - 0.1, w, z1 - z0, trim)
    if lod == 0:
        m.block(-30.9, NAVE_Y, 35.6, 0.9, 0.9, 1.8, trim)
        m.block(-30.9, NAVE_Y, 37.4, 0.4, 0.4, 1.0, trim, top=(0.08, 0.08))

    # Four slender octagonal Idzkowski front buttress turrets standing proud of screen.
    for ty, r, h, has_pin in ((-4.6, 1.05, 34.4, True), (3.6, 1.05, 34.4, True),
                              (-5.8, 0.88, 31.8, False), (4.8, 0.88, 31.8, False)):
        _oct_turret(m, -32.45, ty, r, 0.0, h, cream, trim,
                    crown_h=1.9, pinnacles=has_pin, lod=lod)

    # Central rose window + tall Neo-Gothic blind lancet mullions cleanly proud of fx0=-32.2.
    _add_rose(m, -32.28, NAVE_Y, 20.6, 2.35, trim, dark, lod)
    if lod < 2:
        for ly in (-2.5, -1.25, 0.0, 1.25, 2.5):
            m.block(-32.26, NAVE_Y + ly, 23.6, 0.28, 0.24, 7.0, trim)
        for ly in (-3.2, -1.5, 0.5, 2.2):
            m.block(-32.28, NAVE_Y + ly, 12.2, 0.16, 1.1, 5.2, dark)

    # Flanking Neo-Gothic aisle fronts + square corner turret lanterns.
    for side, y_in, y_out in ((-1, -5.8, -14.2), (1, 4.8, 13.8)):
        ymid = 0.5 * (y_in + y_out)
        aw = abs(y_out - y_in)
        m.block(-31.1, ymid, 0.0, 2.6, aw, 16.2, cream)
        if lod < 2:
            m.block(-32.45, ymid, 4.8, 0.18, 2.7, 8.6, dark)
            m.block(-32.48, ymid, 16.2, 0.42, aw * 0.72, 2.4, trim)
        ty = y_out - side * 1.4
        m.block(-31.4, ty, 16.2, 2.7, 2.7, 5.4, cream)
        m.block(-31.4, ty, 21.6, 2.95, 2.95, 0.6, trim)
        if lod == 0:
            for dx in (-1.05, 1.05):
                for dy in (-1.05, 1.05):
                    m.block(-31.4 + dx, ty + dy, 22.2, 0.45, 0.45, 1.8, trim, top=(0.08, 0.08))
            m.block(-31.4, ty, 22.2, 1.4, 1.4, 1.6, roof_m, top=(0.2, 0.2))

    # Projecting triple-bay pointed entrance porch proud of screen (within x >= -33.75).
    m.block(-32.85, NAVE_Y, 0.0, 1.6, 9.6, 9.2, cream)
    m.block(-32.95, NAVE_Y, 9.2, 1.7, 9.8, 0.7, trim)
    # Triple-lancet portal with nested moulded orders and a steep centre gable.
    _portal_lancet(m, -33.66, NAVE_Y, 0.0, 1.35, 6.3, trim, dark, lod, orders=2)
    for sy in (-2.35, 2.35):
        _portal_lancet(m, -33.66, NAVE_Y + sy, 0.0, 0.95, 5.1, trim, dark, lod, orders=1)
    _portal_lancet(m, -33.66, NAVE_Y, 0.0, 3.05, 7.4, trim, dark, lod, orders=3)
    if lod == 0:
        m.prism([(-33.74, NAVE_Y - 2.1, 7.7), (-33.74, NAVE_Y + 2.1, 7.7),
                 (-33.74, NAVE_Y, 9.4)],
                [(-33.54, NAVE_Y - 2.1, 7.7), (-33.54, NAVE_Y + 2.1, 7.7),
                 (-33.54, NAVE_Y, 9.4)], trim)
        m.block(-33.74, NAVE_Y, 7.9, 0.16, 1.5, 1.1, dark)
    m.block(-33.42, NAVE_Y, 9.8, 0.7, 3.8, 3.4, trim, top=(0.4, 0.4))
    # Twin tall crocketed porch spirelets flanking central portal.
    for sy in (-2.5, 1.5):
        _oct_turret(m, -33.30, sy, 0.65, 0.0, 12.6, trim, trim,
                    crown_h=0.8, pinnacles=False, lod=lod, ribs=False)
        m.block(-33.30, sy, 13.4, 0.9, 0.9, 5.2, trim, top=(0.06, 0.06))
    if lod < 2:
        for ay in (-9.8, 8.8):
            m.block(-32.95, ay, 0.0, 1.1, 4.4, 5.6, cream)
            m.block(-33.52, ay, 0.0, 0.22, 1.9, 4.3, dark)
            m.block(-33.15, ay, 5.6, 0.6, 2.4, 2.2, trim, top=(0.3, 0.3))


def _roof_seams(m: Mesh, x0: float, x1: float, cy: float, half_w: float,
                ze: float, zr: float, mat, lod: int, *, n: int = 14) -> None:
    """Standing-seam ribs and ridge roll on a steep pitched roof."""
    if lod >= 2:
        return
    count = n if lod == 0 else max(4, n // 2)
    for i in range(count):
        x = x0 + (x1 - x0) * (i + 0.5) / count
        for sign in (-1, 1):
            m.beam((x, cy + sign * (half_w - 0.10), ze + 0.05),
                   (x, cy + sign * 0.08, zr + 0.04),
                   0.075, mat, sides=4)
    m.beam((x0 + 0.15, cy, zr + 0.02), (x1 - 0.15, cy, zr + 0.02),
           0.18, mat, sides=4)


def build(m: Mesh, lod: int) -> None:
    cream = material("Idzkowski Cream Stucco", (.455, .400, .315), .92)
    trim = material("Limestone Trim", (.505, .450, .365), .90)
    brick = material("Warsaw Gothic Brick", (.48, .21, .16), .93)
    roof_cu = material("Weathered Nave Copper", (.27, .37, .32), .68, metallic=0.15)
    roof_tile = material("Chapel Red Tile", (.52, .22, .14), .88)
    dark = material("Lancet Glazing", (.10, .10, .11), .45)

    # 1. Lower aisle & chapel envelope extruded cleanly on pinned way/404052334 ring.
    _poly(m, RING, BASE, 10.0, cream if lod < 2 else brick)

    # 2. Central Gothic hall nave (x = -30.5 .. +12.5, y = -5.8 .. +4.8 -> w = 10.6 m).
    m.block(-9.0, NAVE_Y, 0.0, 43.0, 10.6, 17.2, brick)
    _gable_prism(m, -30.5, 12.5, NAVE_Y, 5.45, 17.2, 28.6, roof_cu, brick)
    _roof_seams(m, -30.4, 12.4, NAVE_Y, 5.45, 17.2, 28.6, roof_cu, lod, n=16)
    # Clean solid east nave separating brick gable peaking 0.8 m above nave ridge.
    m.add(
        [
            (12.2, NAVE_Y - 5.5, 17.2), (12.8, NAVE_Y - 5.5, 17.2),
            (12.8, NAVE_Y + 5.5, 17.2), (12.2, NAVE_Y + 5.5, 17.2),
            (12.2, NAVE_Y, 29.4), (12.8, NAVE_Y, 29.4),
        ],
        [(0, 1, 5, 4), (2, 3, 4, 5), (3, 0, 4), (1, 2, 5)],
        brick,
    )

    # Aisle lean-to roofs (south y = -14.2 .. -5.8, north y = +4.8 .. +13.6).
    for side, y_in, y_out in ((-1, -5.8, -14.2), (1, 4.8, 13.6)):
        x0, x1 = -30.2, 12.5
        pts = [(x0, y_out, 9.9), (x1, y_out, 9.9),
               (x1, y_in, 15.8), (x0, y_in, 15.8)]
        m.add(pts, [(0, 1, 2, 3)] if side == -1 else [(3, 2, 1, 0)], roof_tile)

    # North side chapels / Jesuit-facing aisle annexes roofed cleanly (no flat grey plateau).
    m.block(2.0, 15.6, BASE, 41.0, 4.8, 9.8 - BASE, cream)
    _gable_prism(m, -18.5, 22.5, 15.6, 2.5, 9.8, 12.4, roof_tile, cream)
    # North-east sacristy terrace bridging choir (y=+3.6) to Baryczka range (y=+17.8).
    m.add(
        [(12.5, 17.8, 9.9), (32.5, 17.8, 9.9), (32.5, 3.6, 13.4), (12.5, 3.6, 13.4)],
        [(3, 2, 1, 0)],
        roof_tile,
    )

    # South flank stepped buttresses + Gothic lancets along Dziekania.
    if lod < 2:
        for bx in (-20.9, -13.5, -5.7, 2.1):
            m.block(bx, -15.3, BASE, 1.15, 2.2, 11.4 - BASE, cream)
            m.block(bx, -14.8, 11.4, 0.95, 1.3, 3.2, cream, top=(0.65, 0.45))
        for lx in (-25.5, -17.2, -9.6, -1.8):
            m.block(lx, -14.48, 3.2, 1.7, 0.22, 6.2, dark)

    # 3. Lower polygonal east presbytery/choir & 5-sided Gothic brick apse.
    m.block(19.5, -1.1, 0.0, 14.0, 9.4, 13.6, brick)
    apse_ring = [
        (26.2, -5.8), (30.5, -5.2), (33.4, -2.3),
        (33.4, 0.1), (30.5, 3.0), (26.2, 3.6),
    ]
    _poly(m, apse_ring, BASE, 13.6, brick)
    # White cornice band wrapping presbytery & polygonal apse cleanly above brick walls.
    _poly(m, [(26.1, -5.95), (30.6, -5.35), (33.55, -2.35),
              (33.55, 0.15), (30.6, 3.15), (26.1, 3.75)], 13.2, 13.75, trim)
    m.block(19.3, -1.1, 13.2, 13.8, 9.8, 0.55, trim)
    _gable_prism(m, 12.5, 33.4, -1.1, 4.9, 13.75, 23.2, roof_cu, east_hip=True)
    _roof_seams(m, 12.6, 27.6, -1.1, 4.9, 13.75, 23.2, roof_cu, lod, n=11)

    # Radial east apse buttresses + tall east lancets (Kanonia view).
    if lod < 2:
        for bx, by in ((30.6, -5.4), (33.5, -2.3), (33.5, 0.1), (30.6, 3.2)):
            m.block(bx, by, BASE, 1.1, 1.1, 13.6 - BASE, brick)
        for ax, ay in ((28.5, -5.6), (32.2, -3.7), (33.5, -1.1), (32.2, 1.5), (28.5, 3.4)):
            m.block(ax, ay, 4.5, 0.4, 0.4, 7.2, dark)

    # Copper-green lantern fleche rising above east choir roof (signature Kanonia detail).
    fx, fy = 22.8, -1.1
    m.block(fx, fy, 20.5, 2.6, 2.6, 2.5, roof_cu)
    m.block(fx, fy, 23.0, 2.9, 2.9, 0.35, trim)
    if lod < 2:
        # octagonal louvred lantern drum with corner gablets
        n = 8
        ring = [(fx + 1.05 * math.cos(2 * math.pi * i / n + math.pi / n),
                 fy + 1.05 * math.sin(2 * math.pi * i / n + math.pi / n))
                for i in range(n)]
        m.prism([(x, y, 23.35) for x, y in ring], [(x, y, 27.4) for x, y in ring],
                roof_cu)
        for i in range(n):
            ang = 2 * math.pi * i / n + math.pi / n
            px, py = fx + 1.02 * math.cos(ang), fy + 1.02 * math.sin(ang)
            m.block(px, py, 24.1, 0.42, 0.42, 2.5, dark)
        for i in range(4):
            m.block(fx + 1.0 * math.cos(i * math.pi / 2 + math.pi / 4),
                    fy + 1.0 * math.sin(i * math.pi / 2 + math.pi / 4),
                    23.9, 0.7, 0.7, 0.9, trim)
        # octagonal needle spire with ribs and crockets
        m.prism([(x, y, 27.4) for x, y in ring],
                [(fx + 0.10 * math.cos(2 * math.pi * i / n + math.pi / n),
                  fy + 0.10 * math.sin(2 * math.pi * i / n + math.pi / n), 33.8)
                 for i in range(n)], roof_cu)
        for i in range(n):
            ang = 2 * math.pi * i / n + math.pi / n
            m.beam((fx + 1.0 * math.cos(ang), fy + 1.0 * math.sin(ang), 27.5),
                   (fx + 0.12 * math.cos(ang), fy + 0.12 * math.sin(ang), 33.6),
                   0.10, roof_cu, sides=4)
            if lod == 0:
                for j in range(3):
                    t = (j + 1) / 4
                    z = 27.5 + (33.6 - 27.5) * t
                    r = 1.0 + (0.12 - 1.0) * t
                    m.beam((fx + r * math.cos(ang), fy + r * math.sin(ang), z - 0.1),
                           (fx + (r + 0.24) * math.cos(ang),
                            fy + (r + 0.24) * math.sin(ang), z + 0.22),
                           0.10, trim, sides=4, end_width=0.03)
        m.beam((fx, fy, 33.8), (fx, fy, 35.2), 0.10, trim, sides=6)
        m.beam((fx - 0.45, fy, 34.55), (fx + 0.45, fy, 34.55), 0.08, trim, sides=4)

    # 4. South-east domed Baroque chapel tower & sacristy range (Dziekania corner).
    m.block(16.8, -17.0, BASE, 18.4, 6.2, 10.6 - BASE, cream)
    _gable_prism(m, 7.6, 26.0, -17.0, 3.3, 10.6, 13.8, roof_tile, cream, east_hip=True)
    m.block(23.8, -21.0, BASE, 4.6, 5.8, 13.8 - BASE, cream)
    m.block(23.8, -21.0, 13.8, 4.8, 6.0, 5.2, roof_tile, top=(0.35, 0.35))
    m.block(23.8, -21.0, 19.0, 1.5, 1.5, 2.2, roof_tile, top=(0.1, 0.1))

    # 5. North-east Baryczka Chapel & sacristy wings (Kanonia corner).
    m.block(24.2, 19.8, BASE, 16.5, 7.2, 9.8 - BASE, brick)
    _gable_prism(m, 16.0, 32.8, 19.8, 3.8, 9.8, 13.2, roof_tile, brick, east_hip=True)
    m.block(22.0, 21.4, BASE, 5.8, 5.2, 12.6 - BASE, cream)
    m.block(22.0, 21.4, 12.6, 6.0, 5.4, 3.8, roof_cu, top=(0.5, 0.5))
    if lod < 2:
        m.block(22.0, 21.4, 16.4, 1.4, 1.4, 2.4, roof_cu, top=(0.12, 0.12))

    # 6. Idzkowski 1837-1842 English Neo-Gothic west facade.
    _add_west_facade(m, lod, cream, trim, dark, roof_cu)


if __name__ == "__main__":
    export("st-johns-warsaw", (67.511, 48.191), build)
