"""Shared industrial-plant primitives for the Ploiești refinery landmarks.

Geometry only: cylinders, storage tanks, dykes, halls, chimneys, distillation
columns, pipe racks and rail racks.  All measurements in metres, Z up, ground
at 0.  Used by build_astra_romana.py and build_concordia_vega.py.
"""
from __future__ import annotations

import math


def cylinder(m, x, y, z, r, h, mat, sides, *, r_top=None):
    n = sides
    lo = [(x + r * math.cos(math.tau * i / n),
           y + r * math.sin(math.tau * i / n), z) for i in range(n)]
    rt = r if r_top is None else r_top
    hi = [(x + rt * math.cos(math.tau * i / n),
           y + rt * math.sin(math.tau * i / n), z + h) for i in range(n)]
    m.prism(lo, hi, mat)


def disc(m, x, y, z, r, mat, sides=16):
    cylinder(m, x, y, z, r, 0.12, mat, sides)


def tank(m, x, y, z, r, h, steel, dark, concrete, lod, *, burnt=False):
    """Cylindrical storage tank with a rim and a flat floating roof."""
    n = (10, 9, 8)[lod]
    cylinder(m, x, y, z, r + 0.35, 0.7, concrete, n)
    if burnt:
        shell = h * 0.62
        cylinder(m, x, y, z + 0.7, r, shell, dark, n)
        if lod == 0:
            for k in range(3):
                a = math.tau * k / 3.0 + 0.5
                px, py = x + r * 0.7 * math.cos(a), y + r * 0.7 * math.sin(a)
                m.beam((px, py, z + shell + 0.7),
                       (x + r * 0.15 * math.cos(a), y + r * 0.15 * math.sin(a),
                        z + shell - 2.2), 0.55, dark, depth=0.25, sides=4)
        return
    cylinder(m, x, y, z + 0.7, r, h - 0.7, steel, n)
    disc(m, x, y, z + h, r * 0.97, dark, n)


def dyke(m, x0, y0, x1, y1, mat, *, h=1.2, w=2.4, gap=8.0):
    """Rectangular earth containment bank with an entrance gap on the east side."""
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    lx, ly = x1 - x0, y1 - y0
    m.block(cx, y0 + w / 2, 0.0, lx, w, h, mat)
    m.block(cx, y1 - w / 2, 0.0, lx, w, h, mat)
    m.block(x0 + w / 2, cy, 0.0, w, ly, h, mat)
    seg = (ly - gap) / 2
    m.block(x1 - w / 2, y0 + w + seg / 2, 0.0, w, seg, h, mat)
    m.block(x1 - w / 2, y1 - w - seg / 2, 0.0, w, seg, h, mat)


def gable(m, x, y, z, w, l, h, rise, wall, roof, *, hip=0.0):
    """Gabled or hipped shed; ridge runs along +Y (length l)."""
    m.block(x, y, z, w, l, h, wall)
    if hip > 0.0:
        ra = (x, y - l / 2 + hip, z + h + rise)
        rb = (x, y + l / 2 - hip, z + h + rise)
    else:
        ra = (x, y - l / 2, z + h + rise)
        rb = (x, y + l / 2, z + h + rise)
    base = [(x - w / 2, y - l / 2, z + h), (x + w / 2, y - l / 2, z + h),
            (x + w / 2, y + l / 2, z + h), (x - w / 2, y + l / 2, z + h)]
    m.add([*base, ra, rb],
          [(0, 4, 5, 3), (1, 2, 5, 4), (0, 1, 4), (2, 3, 5)], roof)


def hall(m, x, y, z, w, l, h, rise, wall, roof, lod, *, hip=0.0):
    gable(m, x, y, z, w, l, h, rise, wall, roof, hip=hip)
    if lod == 0:
        n = 3
        for i in range(n):
            yy = y - l / 2 + (i + 0.5) * l / n
            m.block(x + w / 2 + 0.05, yy, z + 1.0, 0.15, l / n * 0.45, h * 0.52,
                    roof)


def chimney(m, x, y, z, r, h, brick, dark, lod):
    n = (10, 9, 8)[lod]
    cylinder(m, x, y, z, r * 1.3, h, brick, n, r_top=r * 0.85)
    if lod == 0:
        cylinder(m, x, y, z + h * 0.78, r * 1.02, h * 0.07, dark, n)
        cylinder(m, x, y, z + h, r * 0.98, 0.8, dark, n)


def column_stack(m, x, y, z, r, h, steel, dark, lod):
    n = (12, 8, 6)[lod]
    cylinder(m, x, y, z, r, h, steel, n)
    for f in (0.45, 0.8):
        disc(m, x, y, z + h * f, r + 0.55, dark, 8)
    cylinder(m, x, y, z + h, r * 1.4, 0.5, dark, n)
    if lod == 0:
        cylinder(m, x + r + 0.5, y, z, 0.22, h * 0.92, dark, 6)


def pipe_rack(m, x0, y0, x1, y1, z, steel, dark, lod):
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    n = max(1, int(length // 14))
    for i in range(n + 1):
        t = i / n
        px, py = x0 + dx * t, y0 + dy * t
        m.block(px, py, z - 4.0, 0.6, 0.6, 4.0, steel)
    for oy in (-0.9, 0.0, 0.9):
        ox = -dy / length * oy
        oy2 = dx / length * oy
        m.beam((x0 + ox, y0 + oy2, z), (x1 + ox, y1 + oy2, z), 0.32, dark,
               sides=6)
    if lod == 0:
        m.beam((x0, y0, z - 0.5), (x1, y1, z - 0.5), 0.22, steel, sides=4)
