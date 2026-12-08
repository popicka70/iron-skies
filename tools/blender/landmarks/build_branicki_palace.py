"""Author Branicki Palace, Bialystok (intact mid-June 1944 Baroque state)."""

from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import concave_cap
from landmark_mesh import Mesh, export, material

BASE = -12.0  # Courtyard retaining terrace across 8.0 m garden-to-forecourt slope.

# Pinned OSM outer footprint way/242871669 in model frame (-X garden, +X forecourt).
RING = [
    (11.89, 43.95), (29.49, 43.91), (29.54, 44.30), (51.30, 44.22),
    (51.32, 56.67), (29.56, 56.75), (29.56, 57.20), (-2.52, 57.22),
    (-2.62, 50.00), (-32.62, 50.10), (-32.62, 46.99), (-44.04, 47.01),
    (-44.04, 33.01), (-50.27, 33.03), (-50.28, 16.44), (-46.64, 16.42),
    (-46.64, 8.64), (-51.31, 8.66), (-51.32, -4.31), (-46.64, -4.32),
    (-46.65, -11.58), (-50.28, -11.57), (-50.28, -28.17), (-44.05, -28.18),
    (-44.06, -42.15), (-37.83, -42.17), (-37.43, -56.89), (-1.74, -57.22),
    (-1.82, -54.10), (29.42, -54.40), (29.52, -53.92), (51.32, -54.27),
    (51.04, -41.68), (29.55, -40.84), (29.54, -40.51), (-2.70, -40.62),
    (-2.75, -40.89), (-24.02, -40.86), (-24.02, -0.31), (-20.18, -0.29),
    (-20.18, 4.88), (-24.02, 4.89), (-24.07, 44.25), (-2.56, 43.97),
]


def _hip_box(m: Mesh, cx: float, cy: float, z0: float, sx: float, sy: float,
             h: float, mat, *, inset: float = 0.35) -> None:
    """Hipped or mansard roof prism centred at (cx, cy)."""
    lo = [(cx - sx * 0.5, cy - sy * 0.5, z0),
          (cx + sx * 0.5, cy - sy * 0.5, z0),
          (cx + sx * 0.5, cy + sy * 0.5, z0),
          (cx - sx * 0.5, cy + sy * 0.5, z0)]
    tx = max(0.2, sx - min(sx, sy) * inset * 2.0)
    ty = max(0.2, sy - min(sx, sy) * inset * 2.0)
    hi = [(cx - tx * 0.5, cy - ty * 0.5, z0 + h),
          (cx + tx * 0.5, cy - ty * 0.5, z0 + h),
          (cx + tx * 0.5, cy + ty * 0.5, z0 + h),
          (cx - tx * 0.5, cy + ty * 0.5, z0 + h)]
    m.prism(lo, hi, mat)


def _baroque_dome(m: Mesh, cx: float, cy: float, z0: float, sx: float, sy: float,
                  mat, trim, lod: int) -> None:
    """Two-stage bulbous Baroque corner pavilion cupola."""
    n = 12 if lod == 0 else 8
    stages = [
        (0.0, 0.50, 0.50, 0.44, 0.44, 1.8),
        (1.8, 0.44, 0.44, 0.49, 0.49, 1.6),
        (3.4, 0.49, 0.49, 0.24, 0.24, 2.2),
        (5.6, 0.24, 0.24, 0.08, 0.08, 1.8),
    ]
    for dz, r0x, r0y, r1x, r1y, dh in stages:
        lo = [(cx + sx * r0x * math.cos(2 * math.pi * i / n),
               cy + sy * r0y * math.sin(2 * math.pi * i / n), z0 + dz) for i in range(n)]
        hi = [(cx + sx * r1x * math.cos(2 * math.pi * i / n),
               cy + sy * r1y * math.sin(2 * math.pi * i / n), z0 + dz + dh) for i in range(n)]
        m.prism(lo, hi, mat)
    if lod == 0:
        m.block(cx, cy, z0 + 7.4, 0.9, 0.9, 1.2, trim, top=(0.1, 0.1))


def _facade_grid(m: Mesh, x0: float, x1: float, y_face: float, normal_y: float,
                 z_floors: tuple[float, ...], mat_win, mat_trim, lod: int,
                 step: float = 4.2) -> None:
    """Regular Baroque window & pilaster rhythm along a Y-facing facade."""
    if lod > 1:
        return
    span = abs(x1 - x0)
    n = max(1, int(span // step))
    for i in range(n):
        wx = min(x0, x1) + (i + 0.5) * (span / n)
        for zf in z_floors:
            m.block(wx, y_face + normal_y * 0.08, zf, 1.45, 0.16, 2.1, mat_win)
        if lod == 0 and i > 0:
            px = min(x0, x1) + i * (span / n)
            m.block(px, y_face + normal_y * 0.06, 0.2, 0.42, 0.14, z_floors[-1] + 2.8, mat_trim)


def _x_facade_grid(m: Mesh, y0: float, y1: float, x_face: float, normal_x: float,
                   z_floors: tuple[float, ...], mat_win, mat_trim, lod: int,
                   step: float = 4.0) -> None:
    """Regular Baroque window & pilaster rhythm along an X-facing facade."""
    if lod > 1:
        return
    span = abs(y1 - y0)
    n = max(1, int(span // step))
    for i in range(n):
        wy = min(y0, y1) + (i + 0.5) * (span / n)
        for zf in z_floors:
            m.block(x_face + normal_x * 0.08, wy, zf, 0.16, 1.45, 2.1, mat_win)
        if lod == 0 and i > 0:
            py = min(y0, y1) + i * (span / n)
            m.block(x_face + normal_x * 0.06, py, 0.2, 0.14, 0.42, z_floors[-1] + 2.8, mat_trim)


def build(m: Mesh, lod: int) -> None:
    cream = material("Branicki Cream Stucco", (.65, .60, .44), .90)
    trim = material("Baroque White Trim", (.69, .67, .60), .88)
    zinc = material("Standing-Seam Zinc", (.32, .35, .40), .62, metallic=0.25)
    copper = material("Patina Copper Dome", (.22, .42, .32), .58, metallic=0.20)
    tile = material("Wing Clay Tile", (.52, .23, .12), .86)
    dark = material("Palace Casements", (.09, .10, .12), .35)
    terrace = material("Garden Retaining Terrace", (.39, .37, .33), .95)
    gravel = material("Courtyard Gravel", (.48, .44, .36), .96)
    lawn = material("Parterre Grass", (.19, .27, .14), .95)
    basin = material("Reflecting Basin", (.18, .26, .29), .25)

    # 1. Ground-hugging plinth & stepped retaining terrace (inner upper deck + lower forecourt apron).
    concave_cap.prism_ring(m, RING, BASE, 0.05, terrace)
    m.block(5.5, 1.5, BASE, 58.0, 82.0, -BASE - 0.12, terrace)
    m.block(5.5, 1.5, -0.12, 57.6, 81.6, 0.16, gravel)
    # Lower forecourt apron (x = +34..+51) stepping 2.8 m down toward the Grand Gate slope.
    m.block(42.5, 1.5, BASE, 17.0, 82.0, -BASE - 2.9, terrace)
    m.block(42.5, 1.5, -2.9, 16.6, 81.6, 0.16, gravel)
    if lod < 2:
        for by in (-19.0, 22.0):
            m.block(16.0, by, 0.04, 22.0, 13.5, 0.08, lawn)
            m.block(16.0, by, 0.12, 16.5, 9.0, 0.04, basin)

    # 2. Central Corps de Logis (x = -46.6..-24.0, y = -13.0..+17.5, y_mid = +2.25).
    m.block(-35.3, 2.25, 0.0, 22.6, 30.5, 14.2, cream)
    # Central projecting risalits (garden -X and forecourt portico +X).
    m.block(-48.9, 2.2, 0.0, 4.8, 12.8, 14.6, cream)
    m.block(-22.1, 2.3, 0.0, 3.9, 5.2, 14.4, cream)
    # White horizontal belt courses & balustrade parapet.
    m.block(-35.3, 2.25, 5.0, 23.0, 30.9, 0.45, trim)
    m.block(-35.3, 2.25, 13.8, 23.2, 31.1, 0.75, trim)
    # Standing-seam zinc pitched/hipped roof + central pediment gables.
    _hip_box(m, -35.3, 2.25, 14.5, 22.8, 30.8, 4.8, zinc, inset=0.25)
    for px, nx in ((-49.0, -1.0), (-22.0, 1.0)):
        m.block(px, 2.25, 14.6, 2.6, 11.4, 2.8, trim, top=(2.0, 0.8))
    _x_facade_grid(m, -11.5, 16.0, -46.6, -1.0, (1.4, 6.4, 10.4), dark, trim, lod)
    _x_facade_grid(m, -11.5, 16.0, -24.0, 1.0, (1.4, 6.4, 10.4), dark, trim, lod)

    # 3. Twin bulbous-domed Baroque corner pavilions (N: y=+17.5..+33.0, S: y=-28.2..-12.5).
    for py, p_len in ((-20.3, 15.6), (25.2, 15.6)):
        m.block(-37.1, py, 0.0, 26.2, p_len, 14.8, cream)
        m.block(-37.1, py, 14.8, 26.6, p_len + 0.4, 1.1, trim)
        _baroque_dome(m, -36.5, py, 15.9, 14.5, 13.5, copper, trim, lod)
        _x_facade_grid(m, py - p_len * 0.44, py + p_len * 0.44, -50.2, -1.0,
                       (1.4, 6.4, 10.4), dark, trim, lod, step=3.8)
        _x_facade_grid(m, py - p_len * 0.44, py + p_len * 0.44, -24.0, 1.0,
                       (1.4, 6.4, 10.4), dark, trim, lod, step=3.8)

    # 4. Colonnaded connecting galleries + rear wing ranges + chapel dome pavilion.
    # North gallery (x = -44.0..-2.6, y = +33.0..+49.5) and South gallery (y = -44.0..-28.2).
    m.block(-34.0, 40.0, 0.0, 20.0, 16.5, 8.6, cream)
    _hip_box(m, -34.0, 40.0, 8.6, 20.4, 16.9, 2.4, zinc, inset=0.22)
    m.block(-34.0, -35.2, 0.0, 20.0, 15.6, 8.6, cream)
    _hip_box(m, -34.0, -35.2, 8.6, 20.4, 16.0, 2.4, zinc, inset=0.22)
    # South-west chapel pavilion with zinc cupola (`branicki_model.jpg` right side).
    m.block(-30.5, -49.5, 0.0, 13.8, 14.2, 9.6, cream)
    m.block(-30.5, -49.5, 9.6, 14.1, 14.5, 0.7, trim)
    _baroque_dome(m, -30.5, -49.5, 10.3, 10.0, 10.0, zinc, trim, lod)

    # Courtyard colonnade galleries bridging main block to forecourt wings (x = -24.0..-2.6).
    for sy, ny_face in ((-46.5, 1.0), (50.0, -1.0)):
        cy = sy
        m.block(-13.3, cy, 0.0, 21.6, 11.4, 8.2, cream)
        m.block(-13.3, cy, 8.2, 22.0, 11.8, 0.5, trim)
        _hip_box(m, -13.3, cy, 8.7, 21.8, 11.6, 2.2, zinc, inset=0.25)
        _facade_grid(m, -23.5, -3.0, cy + ny_face * 5.7, ny_face, (1.4, 5.2), dark, trim, lod)

    # 5. Forecourt U-wings: clay-tile mansard main section (x=-2.6..+29.5) + flat balustrade end pavilions (+29.5..+51.3).
    for side, yc in ((-1, -47.5), (1, 50.5)):
        court_ny = -float(side)
        # Mansard section.
        m.block(13.45, yc, 0.0, 32.1, 13.0, 9.2, cream)
        m.block(13.45, yc, 9.0, 32.5, 13.4, 0.45, trim)
        _hip_box(m, 13.45, yc, 9.45, 32.3, 13.2, 4.6, tile, inset=0.28)
        if lod == 0:
            for dx in (2.5, 10.0, 17.5, 24.5):
                for sy_dir in (-1.0, 1.0):
                    m.block(dx, yc + sy_dir * 4.4, 10.2, 2.2, 1.8, 2.3, cream)
                    m.block(dx, yc + sy_dir * 5.3, 10.5, 1.1, 0.25, 1.4, dark)
        _facade_grid(m, -1.8, 28.8, yc + court_ny * 6.5, court_ny, (1.3, 5.3), dark, trim, lod)
        _facade_grid(m, -1.8, 28.8, yc - court_ny * 6.5, -court_ny, (1.3, 5.3), dark, trim, lod)

        # Flat-roofed end pavilions nearest the Grand Gate (x = +29.5..+51.3).
        m.block(40.4, yc, 0.0, 21.8, 12.6, 9.8, cream)
        m.block(40.4, yc, 9.8, 22.1, 12.9, 0.9, trim)
        m.block(40.4, yc, 10.7, 20.6, 11.4, 0.25, zinc)
        _facade_grid(m, 30.2, 50.6, yc + court_ny * 6.3, court_ny, (1.4, 5.6), dark, trim, lod)
        _x_facade_grid(m, yc - 5.5, yc + 5.5, 51.3, 1.0, (1.4, 5.6), dark, trim, lod)


if __name__ == "__main__":
    export("branicki-palace", (102.635, 114.438), build)
