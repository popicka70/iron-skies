"""Author Warsaw Barbican & 1937-38 Old Town Defensive Walls (mid-June 1944 state)."""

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


def _wall_strip(m: Mesh, spine: list[tuple[float, float]], half_w: float,
                z0: float, z1: float, mat, *, merlons: bool = False,
                merlon_h: float = 1.1, lod: int = 0) -> None:
    """Extrude a thick masonry wall along a 2D polyline with optional battlements."""
    for (x0, y0), (x1, y1) in zip(spine, spine[1:]):
        dx, dy = x1 - x0, y1 - y0
        seg_len = math.hypot(dx, dy)
        if seg_len < 0.05:
            continue
        nx, ny = -dy / seg_len * half_w, dx / seg_len * half_w
        lo = [(x0 - nx, y0 - ny, z0), (x1 - nx, y1 - ny, z0),
              (x1 + nx, y1 + ny, z0), (x0 + nx, y0 + ny, z0)]
        hi = [(p[0], p[1], z1) for p in lo]
        m.prism(lo, hi, mat)
        if merlons and lod < 2:
            n_m = max(1, int(seg_len // 2.8))
            ux, uy = dx / seg_len, dy / seg_len
            px, py = -uy, ux
            for i in range(n_m):
                t = (i + 0.5) / n_m
                mx, my = x0 + dx * t, y0 + dy * t
                ox = mx + px * (half_w * 0.65)
                oy = my + py * (half_w * 0.65)
                mw = 1.15
                mt = half_w * 0.55
                b = [(ox - ux * mw * 0.5 - px * mt, oy - uy * mw * 0.5 - py * mt, z1),
                     (ox + ux * mw * 0.5 - px * mt, oy + uy * mw * 0.5 - py * mt, z1),
                     (ox + ux * mw * 0.5 + px * mt, oy + uy * mw * 0.5 + py * mt, z1),
                     (ox - ux * mw * 0.5 + px * mt, oy - uy * mw * 0.5 + py * mt, z1)]
                m.prism(b, [(p[0], p[1], z1 + merlon_h) for p in b], mat)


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


def _build_barbican_core(m: Mesh, lod: int, brick, brick_dark, cobble, dark) -> None:
    """Barbican 4-arch moat bridge & 1937-38 Zachwatowicz partial drum."""
    # Semicircular moat court paving flush with grade (no giant rectangular skirt slab).
    _arc_ring(0.0, 4.0, 0.05, 9.5, -0.18, math.pi + 0.18, 12 if lod < 2 else 8,
              BASE, 0.25, m, cobble)
    m.block(0.5, -5.8, BASE, 6.8, 15.2, 0.15 - BASE, cobble)

    # 4-arch pointed brick bridge (x centred at +0.5, y = -13.6 .. +1.2).
    bx = 0.5
    m.block(bx, -6.2, 3.6, 6.2, 14.8, 0.9, brick)
    m.block(bx, -6.2, 4.45, 4.8, 14.8, 0.15, cobble)
    for sx in (bx - 2.75, bx + 2.75):
        m.block(sx, -6.2, 4.5, 0.6, 14.8, 1.0, brick)
    # Four brick piers descending to BASE + dark recessed arch vaults between them.
    for py in (-12.6, -8.8, -5.0, -1.2):
        m.block(bx, py, BASE, 6.3, 1.45, 3.65 - BASE, brick_dark)
    if lod < 2:
        for ay in (-10.7, -6.9, -3.1):
            m.block(bx, ay, 0.1, 5.7, 2.35, 3.3, dark)

    # Semicircular Barbican drum (centre (0.0, 4.0), r_out=9.6, r_in=6.4).
    steps = 20 if lod == 0 else (14 if lod == 1 else 10)
    _arc_ring(0.0, 4.0, 6.2, 9.65, -0.20, math.pi + 0.20, steps, BASE, 4.4, m, brick)

    # 1937-38 Zachwatowicz western arc & flank restoration (theta 0.52*pi .. pi+0.18):
    # rises to crenellated wallhead z = 7.6 m + western gatehouse pier; eastern arc stays lower (pre-1952).
    w_steps = 10 if lod < 2 else 6
    _arc_ring(0.0, 4.0, 6.5, 9.4, 0.52 * math.pi, math.pi + 0.18, w_steps, 4.4, 7.6, m, brick)
    if lod < 2:
        for i in range(w_steps):
            ang = 0.55 * math.pi + (0.60 * math.pi) * ((i + 0.5) / w_steps)
            _arc_ring(0.0, 4.0, 8.3, 9.45, ang - 0.04, ang + 0.04, 1, 7.6, 8.9, m, brick)
    # Western gatehouse bastion flanking the bridge head (joins western outer wall).
    m.block(-4.8, 1.8, BASE, 4.2, 4.2, 10.2 - BASE, brick)
    m.block(-4.8, 1.8, 10.2, 4.5, 4.5, 0.55, brick_dark)
    if lod < 2:
        for dx in (-1.6, 0.0, 1.6):
            for dy in (-1.6, 1.6):
                m.block(-4.8 + dx, 1.8 + dy, 10.75, 0.85, 0.85, 1.0, brick)
        m.block(-4.8, 3.92, 6.2, 0.8, 0.3, 1.8, dark)

    # Eastern stepped-down partial wall stub (pre-1952 Podwale tenement overlap edge).
    _arc_ring(0.0, 4.0, 6.7, 9.4, -0.18, 0.28 * math.pi, 4, 4.4, 5.8, m, brick_dark)


def _build_powder_tower(m: Mesh, lod: int, brick, brick_dark, roof_tile, dark) -> None:
    """Baszta Prochowa (way/1564552440) restored 1937-38 by Jan Zachwatowicz."""
    concave_cap.prism_ring(m, POWDER_TOWER, BASE, 13.4, brick)
    cx, cy = -40.5, -10.6
    cornice = [(cx + (x - cx) * 1.05, cy + (y - cy) * 1.05) for x, y in POWDER_TOWER]
    concave_cap.prism_ring(m, cornice, 12.9, 13.6, brick_dark)
    # Polygonal conical cap seated directly on POWDER_TOWER footprint shifted cleanly inward.
    cone_lo = [(x, y, 13.6) for x, y in POWDER_TOWER]
    cone_hi = [(cx + (x - cx) * 0.03, cy + (y - cy) * 0.03, 20.4) for x, y in POWDER_TOWER]
    m.prism(cone_lo, cone_hi, roof_tile)
    if lod < 2:
        for ax, ay in ((-40.5, -7.05), (-43.8, -8.3), (-37.1, -8.7)):
            m.block(ax, ay, 5.2, 0.45, 0.45, 1.6, dark)
            m.block(ax, ay, 9.6, 0.45, 0.45, 1.6, dark)


def build(m: Mesh, lod: int) -> None:
    brick = material("Warsaw Medieval Brick", (.47, .21, .15), .93)
    brick_dark = material("Weathered Moat Brick", (.34, .16, .12), .95)
    roof_tile = material("Powder Tower Tile", (.54, .23, .14), .88)
    cobble = material("Moat Cobble Paving", (.39, .37, .33), .95)
    dark = material("Embrasure Shadow", (.09, .08, .08), .95)

    # 1. Barbican 4-arch bridge + 1937-38 partial drum.
    _build_barbican_core(m, lod, brick, brick_dark, cobble, dark)

    # 2. Western outer Old Town wall (way/135770018) joining Barbican bridge neck & Baszta Prochowa.
    outer_w = [
        (-52.0, -10.5), (-44.9, -11.9), (-36.5, -13.1),
        (-25.0, -15.0), (-14.0, -17.0), (-4.5, -18.8), (-3.8, -12.7), (-2.4, -12.7),
    ]
    _wall_strip(m, outer_w, 1.15, BASE, 7.6, brick, merlons=True, lod=lod)
    _build_powder_tower(m, lod, brick, brick_dark, roof_tile, dark)

    # 3. Western inner Old Town curtain wall (way/38091396, Miedzymurze) + gate pier.
    inner_w = [
        (-52.0, -23.8), (-43.1, -26.7), (-27.0, -29.9),
        (-12.8, -32.8), (-5.1, -35.0), (-3.8, -24.5),
    ]
    _wall_strip(m, inner_w, 0.95, BASE, 5.2, brick, merlons=(lod == 0), merlon_h=0.9, lod=lod)
    # Inner Nowomiejska gate bastion pier closing the Miedzymurze turn cleanly.
    m.block(-4.0, -24.6, BASE, 3.2, 3.2, 7.2 - BASE, brick_dark)

    # 4. Truncated eastern wall stub emerging east of Barbican bridge (pre-1952 clearance).
    east_stub = [(3.4, -13.4), (6.5, -13.6), (6.5, -21.2), (14.5, -21.6), (22.0, -22.2)]
    _wall_strip(m, east_stub, 1.05, BASE, 4.4, brick_dark, merlons=False, lod=lod)


if __name__ == "__main__":
    export("warsaw-barbican", (20.291, 27.409), build)
