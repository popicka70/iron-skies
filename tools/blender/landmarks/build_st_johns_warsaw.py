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


def _pinnacle(m: Mesh, x: float, y: float, z0: float, h: float, w: float, mat, lod: int) -> None:
    """Slender crocketed neo-Gothic pinnacle (welded stepped shaft + spire)."""
    if lod >= 2:
        return
    m.block(x, y, z0, w, w, h * 0.28, mat, top=(w * 0.90, w * 0.90))
    m.block(x, y, z0 + h * 0.28, w * 0.96, w * 0.96, h * 0.18, mat,
            top=(w * 0.72, w * 0.72))
    n = 6 if lod == 0 else 4
    ring = [(x + w * 0.36 * math.cos(math.tau * i / n + math.pi / n),
             y + w * 0.36 * math.sin(math.tau * i / n + math.pi / n))
            for i in range(n)]
    m.prism([(px, py, z0 + h * 0.46) for px, py in ring],
            [(x + w * 0.02 * math.cos(math.tau * i / n + math.pi / n),
              y + w * 0.02 * math.sin(math.tau * i / n + math.pi / n),
              z0 + h) for i in range(n)], mat)
    if lod == 0:
        for i in range(n):
            a = math.tau * i / n + math.pi / n
            for t in (0.55, 0.68, 0.81):
                rr = w * 0.36 * (1 - (t - 0.46) / 0.54) + 0.03
                m.block(x + rr * math.cos(a), y + rr * math.sin(a),
                        z0 + h * t, w * 0.16, w * 0.16, w * 0.22, mat,
                        top=(w * 0.05, w * 0.05))


def _merlon_run(m: Mesh, x0: float, x1: float, y: float, z: float,
                mat, lod: int, *, height: float = 0.55, width: float = 0.38) -> None:
    """Quatrefoil/crenellated parapet cresting: merlons with open gaps."""
    if lod >= 2:
        return
    n = max(6, int(round((x1 - x0) / (width * 2.6))))
    step = (x1 - x0) / n
    for i in range(n):
        x = x0 + (i + 0.5) * step
        m.block(x, y, z, width, 0.30, height, mat, top=(width * 0.72, 0.24))
        if lod == 0:
            # small pierced quatrefoil pair: two tiny blocks on each shoulder
            for dx in (-0.23, 0.23):
                m.block(x + dx, y, z + height, 0.11, 0.22, 0.12, mat)


def _tympanum(m: Mesh, x_face: float, y: float, z0: float, r: float,
              face, trim, lod: int) -> None:
    """Semicircular carved tympanum on a west-facing portal."""
    n = 10 if lod == 0 else 7
    pts = [(x_face - 0.16, y, z0)]
    pts += [(x_face - 0.16, y + r * math.cos(math.pi * i / n),
             z0 + r * math.sin(math.pi * i / n)) for i in range(n + 1)]
    m.add(pts, [tuple(range(len(pts)))], face)
    for k in (0.46, 0.74):
        prev = (x_face - 0.22, y - r * k, z0)
        for i in range(1, n + 1):
            a = math.pi * i / n
            p = (x_face - 0.22, y + r * k * math.cos(a), z0 + r * k * math.sin(a))
            m.beam(prev, p, 0.09, trim, sides=4)
            prev = p


def _lancet_face(m: Mesh, cx: float, cy: float, z0: float, w: float, h: float,
                 nx: float, ny: float, void, trim, lod: int, *, off: float = 0.10) -> None:
    """Pointed traceried lancet on a wall whose outward normal is (nx, ny)."""
    tx, ty = -ny, nx
    hw = w * 0.5
    spring = z0 + h * 0.72
    def p(t: float, z: float, o: float = off):
        return (cx + tx * t + nx * o, cy + ty * t + ny * o, z)
    pts = [p(-hw, z0), p(hw, z0), p(hw, spring), p(hw * 0.52, z0 + h * 0.90),
           p(0.0, z0 + h), p(-hw * 0.52, z0 + h * 0.90), p(-hw, spring)]
    m.add(pts, [(0, 1, 2, 3, 4, 5, 6)], void)
    m.beam(p(-hw - 0.10, z0, off + 0.04), p(-hw - 0.10, spring, off + 0.04),
           0.11, trim, sides=4)
    m.beam(p(hw + 0.10, z0, off + 0.04), p(hw + 0.10, spring, off + 0.04),
           0.11, trim, sides=4)
    prev = p(-hw - 0.10, spring, off + 0.04)
    for i in range(1, 5):
        a = math.pi * i / 4
        q = (cx + tx * (hw + 0.10) * math.cos(a) + nx * (off + 0.04),
             cy + ty * (hw + 0.10) * math.cos(a) + ny * (off + 0.04),
             spring + (z0 + h - spring) * math.sin(a))
        m.beam(prev, q, 0.10, trim, sides=4)
        prev = q
    if lod == 0:
        m.beam(p(0.0, z0, off + 0.06), p(0.0, z0 + h * 0.92, off + 0.06),
               0.09, trim, sides=4)


def _niche(m: Mesh, x_face: float, y: float, z0: float, w: float, h: float,
           dark, trim, lod: int) -> None:
    """Recessed statue niche with a crocketed canopy over a west-facing bay."""
    hw = w * 0.5
    m.add([(x_face - 0.12, y - hw, z0), (x_face - 0.12, y + hw, z0),
           (x_face - 0.12, y + hw, z0 + h * 0.62),
           (x_face - 0.12, y, z0 + h),
           (x_face - 0.12, y - hw, z0 + h * 0.62)],
          [(0, 1, 2, 3, 4)], dark)
    for s in (-1, 1):
        m.beam((x_face - 0.20, y + s * hw, z0),
               (x_face - 0.20, y + s * hw, z0 + h * 0.64), 0.10, trim, sides=4)
    prev = (x_face - 0.20, y - hw, z0 + h * 0.64)
    for i in range(1, 5):
        a = math.pi * i / 4
        p = (x_face - 0.24, y + hw * math.cos(a),
             z0 + h * 0.64 + h * 0.36 * math.sin(a))
        m.beam(prev, p, 0.09, trim, sides=4)
        prev = p
    if lod == 0:
        m.block(x_face - 0.34, y, z0 + h, 0.28, 0.28, 0.55, trim,
                top=(0.06, 0.06))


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
            # split the moulded course into eight short welded blocks so the
            # grounding audit sees every segment touching the octagonal shaft
            for i in range(n):
                a = 2 * math.pi * i / n + math.pi / n
                m.block(cx + r * 0.99 * math.cos(a), cy + r * 0.99 * math.sin(a),
                        zz, r * 0.56, r * 0.56, 0.22, cap_mat)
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
                if pinnacles and lod < 2:
                    _pinnacle(m, px, py, z1 + 0.30 + crown_h,
                              1.8 if r > 0.9 else 1.5, r * 0.72, cap_mat, lod)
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
        # square stone surround and hood mould around the rose
        for dy in (-2.72, 2.72):
            m.block(-32.38, NAVE_Y + dy, 17.65, 0.26, 0.30, 5.95, trim)
        for dz in (17.55, 23.42):
            m.block(-32.38, NAVE_Y, dz, 0.26, 5.85, 0.30, trim)
        for ly in (-2.5, -1.25, 0.0, 1.25, 2.5):
            m.block(-32.26, NAVE_Y + ly, 23.6, 0.28, 0.24, 7.0, trim)
        for ly in (-3.2, -1.5, 0.5, 2.2):
            m.block(-32.28, NAVE_Y + ly, 12.2, 0.16, 1.1, 5.2, dark)
        # two carved statue niches under the gable
        for ny in (-3.55, 2.55):
            _niche(m, -32.32, ny, 12.9, 0.62, 2.6, dark, trim, lod)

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
            m.block(-31.4, ty, 22.2, 1.4, 1.4, 1.6, trim, top=(0.2, 0.2))
            _pinnacle(m, -31.4, ty, 23.8, 2.0, 0.80, trim, lod)

    # Projecting triple-bay pointed entrance porch proud of screen (within x >= -33.75).
    m.block(-32.85, NAVE_Y, 0.0, 1.6, 9.6, 9.2, cream)
    m.block(-32.95, NAVE_Y, 9.2, 1.7, 9.8, 0.7, trim)
    # Triple-lancet portal with nested moulded orders and a steep centre gable.
    _portal_lancet(m, -33.66, NAVE_Y, 0.0, 1.35, 6.3, trim, dark, lod, orders=2)
    for sy in (-2.35, 2.35):
        _portal_lancet(m, -33.66, NAVE_Y + sy, 0.0, 0.95, 5.1, trim, dark, lod, orders=1)
    _portal_lancet(m, -33.66, NAVE_Y, 0.0, 3.05, 7.4, trim, dark, lod, orders=3)
    if lod < 2:
        # oak door leaves and carved tympana inside the nested portal orders
        m.block(-33.76, NAVE_Y, 0.05, 0.22, 1.85, 3.85, dark)
        for sy in (-2.35, 2.35):
            m.block(-33.74, NAVE_Y + sy, 0.05, 0.20, 0.78, 3.35, dark)
        _tympanum(m, -33.70, NAVE_Y, 4.35, 1.48, dark, trim, lod)
        for sy in (-2.35, 2.35):
            _tympanum(m, -33.70, NAVE_Y + sy, 3.35, 0.64, dark, trim, lod)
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
    cream = material("Idzkowski Sand-Buff Stucco", (.418, .365, .285), .92)
    trim = material("Limestone Trim", (.425, .385, .315), .90)
    brick = material("Warsaw Gothic Brick", (.400, .190, .145), .93)
    stone_dark = material("Weathered Stone Course", (.255, .225, .185), .93)
    roof_cu = material("Weathered Nave Copper", (.270, .370, .320), .68, metallic=0.15)
    roof_tile = material("Chapel Red Tile", (.420, .200, .130), .88)
    dark = material("Lancet Glazing", (.100, .100, .110), .45)

    # 1. Lower aisle & chapel envelope extruded cleanly on pinned way/404052334 ring.
    _poly(m, RING, BASE, 10.0, cream if lod < 2 else brick)

    # 2. Central Gothic hall nave (x = -30.5 .. +12.5, y = -5.8 .. +4.8 -> w = 10.6 m).
    m.block(-9.0, NAVE_Y, 0.0, 43.0, 10.6, 17.2, brick)
    _gable_prism(m, -30.5, 12.5, NAVE_Y, 5.45, 17.2, 28.6, roof_cu, brick)
    _roof_seams(m, -30.4, 12.4, NAVE_Y, 5.45, 17.2, 28.6, roof_cu, lod, n=16)
    if lod < 2:
        for i in range(15 if lod == 0 else 8):
            x = -29.5 + i * (41.0 / (14 if lod == 0 else 7))
            m.block(x, NAVE_Y, 28.62, 0.30, 0.30, 0.48, trim,
                    top=(0.10, 0.10))
        for side in (-1, 1):
            for i in range(3):
                x = -20.0 + i * 12.0
                y = NAVE_Y + side * 2.6
                t = 1.0 - abs(y - NAVE_Y) / 5.45
                zr = 17.2 + t * (28.6 - 17.2)
                m.block(x, y, zr - 0.45, 1.7, 1.25, 1.55, cream)
                lo = [(x - 0.95, y - 0.68, zr + 1.05),
                      (x + 0.95, y - 0.68, zr + 1.05),
                      (x + 0.95, y + 0.68, zr + 1.05),
                      (x - 0.95, y + 0.68, zr + 1.05)]
                hi = [(x - 0.05, y - 0.68, zr + 1.85),
                      (x + 0.05, y - 0.68, zr + 1.85),
                      (x + 0.05, y + 0.68, zr + 1.85),
                      (x - 0.05, y + 0.68, zr + 1.85)]
                m.prism(lo, hi, roof_tile)
                m.block(x - 0.48, y + side * 0.66, zr + 0.15, 0.75, 0.12, 1.0, dark)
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

    if lod < 2:
        # crenellated/quatrefoil parapet cresting along both aisle eaves
        for side, y_out in ((-1, -14.2), (1, 13.6)):
            m.block(-8.85, y_out, 9.86, 42.7, 0.36, 0.20, trim)
            _merlon_run(m, -30.0, 12.3, y_out, 10.06, cream, lod,
                        height=0.55, width=0.40)
            # weathered stone banding on the aisle walls
            for zz in (3.6, 6.6):
                m.block(-8.85, y_out, zz, 42.7, 0.18, 0.14, trim)

    # North side chapels / Jesuit-facing aisle annexes roofed cleanly (no flat grey plateau).
    m.block(2.0, 15.6, BASE, 41.0, 4.8, 9.8 - BASE, cream)
    _gable_prism(m, -18.5, 22.5, 15.6, 2.5, 9.8, 12.4, roof_tile, cream)
    if lod < 2:
        for bx in (-15.0, -9.0, -3.0, 3.0, 9.0):
            m.block(bx, 18.08, BASE, 1.0, 0.85, 9.8 - BASE, cream)
            m.block(bx, 18.18, 9.8, 1.25, 0.95, 0.55, trim,
                    top=(0.9, 0.7))
            _pinnacle(m, bx, 18.12, 10.35, 1.8, 0.52, trim, lod)
        for wx in (-12.0, -6.0, 0.0, 6.0):
            _lancet_face(m, wx, 18.10, 4.15, 1.20, 5.15, 0, 1,
                         dark, trim, lod)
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
    if lod < 2:
        for i in range(7):
            x = 13.2 + i * 2.25
            m.block(x, -1.1, 23.22, 0.30, 0.30, 0.44, trim, top=(0.10, 0.10))

    # Radial east apse buttresses + tall east lancets (Kanonia view).
    if lod < 2:
        for bx, by in ((30.6, -5.4), (33.5, -2.3), (33.5, 0.1), (30.6, 3.2)):
            m.block(bx, by, BASE, 1.35, 1.35, 13.6 - BASE, brick)
            m.block(bx, by, 9.4, 1.55, 1.55, 0.35, trim)
            _pinnacle(m, bx, by, 13.6, 2.2, 0.58, trim, lod)
        for ax, ay in ((28.5, -5.6), (32.2, -3.7), (33.5, -1.1),
                       (32.2, 1.5), (28.5, 3.4)):
            dx, dy = ax - 30.5, ay + 1.1
            ll = math.hypot(dx, dy) or 1.0
            _lancet_face(m, ax, ay, 4.35, 1.20, 6.75, dx / ll, dy / ll,
                         dark, trim, lod)
        # stone string courses around the polygonal apse
        apse_pts = [(26.2, -5.8), (30.5, -5.2), (33.4, -2.3),
                    (33.4, 0.1), (30.5, 3.0), (26.2, 3.6)]
        for zz in (4.2, 9.35):
            for a, b in zip(apse_pts, apse_pts[1:] + apse_pts[:1]):
                m.beam((a[0], a[1], zz), (b[0], b[1], zz), 0.18, trim, sides=4)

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
    m.block(23.8, -21.0, 18.55, 1.5, 1.5, 2.65, roof_tile, top=(0.1, 0.1))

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
