"""Author Branicki Palace, Bialystok (intact mid-June 1944 Baroque state).

Round 43D model-only polish (wave 43D): the unchanged 102.635 x 114.438 m frame,
30.7675 deg heading, -12 m masonry retaining terrace, U-shaped cour d'honneur and
max_skirt ground fit are preserved. Inside them the palace gains Rococo/Baroque
detail: rusticated plinths, corps-de-logis pilasters and pedimented window
surrounds, an Ionic garden portico and a forecourt portico with sculpted
tympana, twin green-copper bulbous corner cupolas with ribbed bells, lanterns
and gilded finials, mansard side wings with stone dormers, arcaded court
galleries, a balustraded terrace with steps, and the Grand Entrance Gate
(Brama Wielka) pavilion with rusticated pilasters, a scrolled broken pediment,
clock face and urns. Off-white/cream stucco is calibrated to <= 0.43 linear RGB
so the noon sun does not blow it out.
"""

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


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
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


def _tri_pediment(m: Mesh, cx: float, cy: float, half: float, z0: float,
                  h: float, depth: float, wall, trim):
    """Triangular gable pediment facing +-X, with a raking cornice band."""
    x0, x1 = cx - depth * 0.5, cx + depth * 0.5
    lo = [(x0, cy - half, z0), (x0, cy + half, z0), (x0, cy, z0 + h)]
    hi = [(x1, cy - half, z0), (x1, cy + half, z0), (x1, cy, z0 + h)]
    m.prism(lo, hi, wall)
    lo_c = [(x0 - 0.12, cy - half - 0.22, z0), (x0 - 0.12, cy + half + 0.22, z0),
            (x0 - 0.12, cy, z0 + h + 0.24)]
    hi_c = [(x1 + 0.12, cy - half - 0.22, z0), (x1 + 0.12, cy + half + 0.22, z0),
            (x1 + 0.12, cy, z0 + h + 0.24)]
    m.prism(lo_c, hi_c, trim)


def _window(m: Mesh, x: float, y: float, z0: float, w: float, h: float,
            nx: float, ny: float, dark, trim, lod: int, *, pediment: int = 0):
    """Recessed casement with a moulded surround and optional pediment."""
    tx, ty = -ny, nx                      # along the facade
    px, py = x + nx * 0.06, y + ny * 0.06
    def pt(u, v, z):
        return (px + tx * u + nx * v, py + ty * u + ny * v, z)
    if lod >= 1:
        m.prism([pt(-w * 0.5, 0.0, z0), pt(w * 0.5, 0.0, z0),
                 pt(w * 0.5, 0.0, z0 + h), pt(-w * 0.5, 0.0, z0 + h)],
                [pt(-w * 0.5, 0.10, z0), pt(w * 0.5, 0.10, z0),
                 pt(w * 0.5, 0.10, z0 + h), pt(-w * 0.5, 0.10, z0 + h)], dark)
        if lod == 1:
            m.prism([pt(-w * 0.5 - 0.34, 0.0, z0 - 0.28), pt(w * 0.5 + 0.34, 0.0, z0 - 0.28),
                     pt(w * 0.5 + 0.34, 0.0, z0 - 0.08), pt(-w * 0.5 - 0.34, 0.0, z0 - 0.08)],
                    [pt(-w * 0.5 - 0.34, 0.28, z0 - 0.28), pt(w * 0.5 + 0.34, 0.28, z0 - 0.28),
                     pt(w * 0.5 + 0.34, 0.28, z0 - 0.08), pt(-w * 0.5 - 0.34, 0.28, z0 - 0.08)],
                    trim)
            m.prism([pt(-w * 0.5 - 0.34, 0.0, z0 + h + 0.04), pt(w * 0.5 + 0.34, 0.0, z0 + h + 0.04),
                     pt(w * 0.5 + 0.34, 0.0, z0 + h + 0.30), pt(-w * 0.5 - 0.34, 0.0, z0 + h + 0.30)],
                    [pt(-w * 0.5 - 0.34, 0.28, z0 + h + 0.04), pt(w * 0.5 + 0.34, 0.28, z0 + h + 0.04),
                     pt(w * 0.5 + 0.34, 0.28, z0 + h + 0.30), pt(-w * 0.5 - 0.34, 0.28, z0 + h + 0.30)],
                    trim)
        return
    lo = [pt(-w * 0.5, 0.0, z0), pt(w * 0.5, 0.0, z0),
          pt(w * 0.5, 0.0, z0 + h), pt(-w * 0.5, 0.0, z0 + h)]
    hi = [pt(-w * 0.5, -0.22, z0), pt(w * 0.5, -0.22, z0),
          pt(w * 0.5, -0.22, z0 + h), pt(-w * 0.5, -0.22, z0 + h)]
    m.prism(lo, hi, dark)
    # jambs and lintel
    for s in (-1.0, 1.0):
        m.prism([pt(s * (w * 0.5 + 0.02), 0.09, z0 - 0.12),
                 pt(s * (w * 0.5 + 0.40), 0.09, z0 - 0.12),
                 pt(s * (w * 0.5 + 0.40), 0.09, z0 + h + 0.15),
                 pt(s * (w * 0.5 + 0.02), 0.09, z0 + h + 0.15)],
                [pt(s * (w * 0.5 + 0.02), 0.28, z0 - 0.12),
                 pt(s * (w * 0.5 + 0.40), 0.28, z0 - 0.12),
                 pt(s * (w * 0.5 + 0.40), 0.28, z0 + h + 0.15),
                 pt(s * (w * 0.5 + 0.02), 0.28, z0 + h + 0.15)], trim)
    m.prism([pt(-w * 0.5 - 0.40, 0.09, z0 + h + 0.15),
             pt(w * 0.5 + 0.40, 0.09, z0 + h + 0.15),
             pt(w * 0.5 + 0.40, 0.09, z0 + h + 0.42),
             pt(-w * 0.5 - 0.40, 0.09, z0 + h + 0.42)],
            [pt(-w * 0.5 - 0.40, 0.30, z0 + h + 0.15),
             pt(w * 0.5 + 0.40, 0.30, z0 + h + 0.15),
             pt(w * 0.5 + 0.40, 0.30, z0 + h + 0.42),
             pt(-w * 0.5 - 0.40, 0.30, z0 + h + 0.42)], trim)
    # sill
    m.prism([pt(-w * 0.5 - 0.24, 0.09, z0 - 0.26),
             pt(w * 0.5 + 0.24, 0.09, z0 - 0.26),
             pt(w * 0.5 + 0.24, 0.09, z0 - 0.10),
             pt(-w * 0.5 - 0.24, 0.09, z0 - 0.10)],
            [pt(-w * 0.5 - 0.24, 0.34, z0 - 0.26),
             pt(w * 0.5 + 0.24, 0.34, z0 - 0.26),
             pt(w * 0.5 + 0.24, 0.34, z0 - 0.10),
             pt(-w * 0.5 - 0.24, 0.34, z0 - 0.10)], trim)
    if pediment:
        zc = z0 + h + 0.42
        m.prism([pt(-w * 0.5 - 0.44, 0.09, zc), pt(w * 0.5 + 0.44, 0.09, zc),
                 pt(w * 0.5 + 0.44, 0.09, zc + 0.18), pt(-w * 0.5 - 0.44, 0.09, zc + 0.18)],
                [pt(-w * 0.5 - 0.44, 0.34, zc), pt(w * 0.5 + 0.44, 0.34, zc),
                 pt(w * 0.5 + 0.44, 0.34, zc + 0.18), pt(-w * 0.5 - 0.44, 0.34, zc + 0.18)],
                trim)
        if pediment == 1:
            m.prism([pt(-w * 0.5 - 0.44, 0.09, zc + 0.18), pt(w * 0.5 + 0.44, 0.09, zc + 0.18),
                     pt(0.0, 0.09, zc + 0.70)],
                    [pt(-w * 0.5 - 0.44, 0.34, zc + 0.18), pt(w * 0.5 + 0.44, 0.34, zc + 0.18),
                     pt(0.0, 0.34, zc + 0.70)], trim)
        else:
            m.prism([pt(-w * 0.5 - 0.44, 0.09, zc + 0.18), pt(w * 0.5 + 0.44, 0.09, zc + 0.18),
                     pt(w * 0.5 + 0.44, 0.09, zc + 0.62), pt(-w * 0.5 - 0.44, 0.09, zc + 0.62)],
                    [pt(-w * 0.5 - 0.60, 0.30, zc + 0.18), pt(w * 0.5 + 0.60, 0.30, zc + 0.18),
                     pt(w * 0.5 + 0.60, 0.30, zc + 0.62), pt(-w * 0.5 - 0.60, 0.30, zc + 0.62)],
                    trim)


def _pilaster(m: Mesh, x: float, y: float, z0: float, z1: float, w: float,
              nx: float, ny: float, mat, cap_mat):
    tx, ty = -ny, nx
    d = 0.22
    def pt(u, v, z):
        return (x + tx * u + nx * v, y + ty * u + ny * v, z)
    m.prism([pt(-w * 0.5, 0.0, z0), pt(w * 0.5, 0.0, z0),
             pt(w * 0.5, 0.0, z1), pt(-w * 0.5, 0.0, z1)],
            [pt(-w * 0.5, d, z0), pt(w * 0.5, d, z0),
             pt(w * 0.5, d, z1), pt(-w * 0.5, d, z1)], mat)
    # capital and base
    m.prism([pt(-w * 0.5 - 0.12, 0.0, z1 - 0.36), pt(w * 0.5 + 0.12, 0.0, z1 - 0.36),
             pt(w * 0.5 + 0.12, 0.0, z1), pt(-w * 0.5 - 0.12, 0.0, z1)],
            [pt(-w * 0.5 - 0.12, d + 0.12, z1 - 0.36), pt(w * 0.5 + 0.12, d + 0.12, z1 - 0.36),
             pt(w * 0.5 + 0.12, d + 0.12, z1), pt(-w * 0.5 - 0.12, d + 0.12, z1)], cap_mat)
    m.prism([pt(-w * 0.5 - 0.10, 0.0, z0), pt(w * 0.5 + 0.10, 0.0, z0),
             pt(w * 0.5 + 0.10, 0.0, z0 + 0.34), pt(-w * 0.5 - 0.10, 0.0, z0 + 0.34)],
            [pt(-w * 0.5 - 0.10, d + 0.10, z0), pt(w * 0.5 + 0.10, d + 0.10, z0),
             pt(w * 0.5 + 0.10, d + 0.10, z0 + 0.34), pt(-w * 0.5 - 0.10, d + 0.10, z0 + 0.34)],
            cap_mat)


def _column(m: Mesh, x: float, y: float, z0: float, z1: float, r: float,
            wall, trim, n: int = 10):
    def ring(z, rr, rr2=None):
        rr2 = rr if rr2 is None else rr2
        return [(x + rr * math.cos(2 * math.pi * i / n),
                 y + rr2 * math.sin(2 * math.pi * i / n), z) for i in range(n)]
    m.prism(ring(z0, r * 1.25), ring(z0 + 0.28, r * 1.08), trim)     # plinth
    m.prism(ring(z0 + 0.28, r * 1.08), ring(z0 + 0.55, r * 0.92), trim)  # torus base
    m.prism(ring(z0 + 0.55, r * 0.92), ring(z1 - 0.55, r * 0.82), wall)   # shaft
    m.prism(ring(z1 - 0.55, r * 0.82), ring(z1 - 0.30, r * 1.05), trim)  # echinus
    m.block(x, y, z1 - 0.30, r * 2.3, r * 2.3, 0.30, trim)              # abacus


def _balustrade(m: Mesh, x0: float, y0: float, x1: float, y1: float, z: float,
                mat, lod: int, *, pier: float = 3.0):
    """Rails with vase balusters between piers, along a straight run."""
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    tx, ty = dx / ln, dy / ln
    yaw = math.degrees(math.atan2(dy, dx))
    # rails
    m.beam((x0, y0, z + 0.10), (x1, y1, z + 0.10), 0.20, mat, depth=0.18, sides=4)
    m.beam((x0, y0, z + 0.95), (x1, y1, z + 0.95), 0.24, mat, depth=0.22, sides=4)
    if lod == 2:
        return
    step = 1.15 if lod == 0 else 2.00
    n = max(1, int(ln / step))
    for i in range(n + 1):
        t = i / n
        px, py = x0 + dx * t, y0 + dy * t
        m.block(px, py, z + 0.20, 0.18, 0.18, 0.72, mat)
        if lod == 0:
            m.block(px, py, z + 0.30, 0.28, 0.28, 0.20, mat)
    # piers
    np_ = max(1, int(ln / pier))
    for i in range(np_ + 1):
        t = i / np_
        px, py = x0 + dx * t, y0 + dy * t
        m.block(px, py, z, 0.42, 0.42, 1.12, mat)
        if lod == 0:
            m.block(px, py, z + 1.12, 0.54, 0.54, 0.16, mat)


def _cupola(m: Mesh, cx: float, cy: float, z0: float, rx: float, ry: float,
            copper, trim, gold, dark, lod: int, *, apex: float):
    """Bulbous Baroque cupola: drum, ribbed bell, lantern, orb and finial."""
    n = 12 if lod == 0 else 8
    H = apex - z0
    # (fraction start, r start, r end, fraction height) of the copper bell.
    stages = [
        (0.000, 0.58, 0.60, 0.100),
        (0.100, 0.60, 0.74, 0.200),
        (0.300, 0.74, 0.58, 0.200),
        (0.500, 0.58, 0.24, 0.195),
        (0.695, 0.24, 0.11, 0.075),
    ]
    for f0, r0, r1, fh in stages:
        lo = [(cx + rx * r0 * math.cos(2 * math.pi * i / n),
               cy + ry * r0 * math.sin(2 * math.pi * i / n), z0 + H * f0) for i in range(n)]
        hi = [(cx + rx * r1 * math.cos(2 * math.pi * i / n),
               cy + ry * r1 * math.sin(2 * math.pi * i / n), z0 + H * (f0 + fh)) for i in range(n)]
        m.prism(lo, hi, copper)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8 + math.pi / 8
            m.beam((cx + rx * 0.66 * math.cos(a), cy + ry * 0.66 * math.sin(a), z0 + H * 0.16),
                   (cx + rx * 0.14 * math.cos(a), cy + ry * 0.14 * math.sin(a), z0 + H * 0.75),
                   0.12, trim, depth=0.10, sides=4)
    # octagonal lantern stage
    lz = z0 + H * 0.765
    lr = 1.55
    m.prism([(cx + lr * math.cos(math.tau * i / 8), cy + lr * math.sin(math.tau * i / 8), lz)
              for i in range(8)],
            [(cx + lr * math.cos(math.tau * i / 8), cy + lr * math.sin(math.tau * i / 8), lz + 0.24)
             for i in range(8)], trim)
    m.prism([(cx + (lr - 0.10) * math.cos(math.tau * i / 8),
              cy + (lr - 0.10) * math.sin(math.tau * i / 8), lz + 0.24)
              for i in range(8)],
            [(cx + (lr - 0.10) * math.cos(math.tau * i / 8),
              cy + (lr - 0.10) * math.sin(math.tau * i / 8), lz + H * 0.09)
             for i in range(8)], copper)
    for i in range(8):
        a = math.tau * i / 8 + math.pi / 8
        m.block(cx + (lr - 0.12) * math.cos(a), cy + (lr - 0.12) * math.sin(a),
                lz + 0.34, 0.16, 0.16, H * 0.06, dark)
    m.prism([(cx + (lr + 0.16) * math.cos(math.tau * i / 8),
              cy + (lr + 0.16) * math.sin(math.tau * i / 8), lz + H * 0.09)
              for i in range(8)],
            [(cx + 0.86 * math.cos(math.tau * i / 8),
              cy + 0.86 * math.sin(math.tau * i / 8), lz + H * 0.13)
             for i in range(8)], trim)
    m.prism([(cx + 0.86 * math.cos(math.tau * i / 8), cy + 0.86 * math.sin(math.tau * i / 8),
              lz + H * 0.13) for i in range(8)],
            [(cx + 0.16 * math.cos(math.tau * i / 8), cy + 0.16 * math.sin(math.tau * i / 8),
              z0 + H * 0.95) for i in range(8)], copper)
    # orb and gilded finial
    z_orb = z0 + H * 0.95
    m.block(cx, cy, z_orb, 0.50, 0.50, 0.26, gold)
    m.block(cx, cy, z_orb + 0.26, 0.32, 0.32, 0.12, gold)
    m.beam((cx, cy, z_orb + 0.36), (cx, cy, apex), 0.09, gold, depth=0.09, sides=6)


def _dormer(m: Mesh, x: float, y: float, z: float, nx: float, ny: float,
            wall, trim, dark, lod: int):
    tx, ty = -ny, nx
    def pt(u, v, zz):
        return (x + tx * u + nx * v, y + ty * u + ny * v, zz)
    m.prism([pt(-0.95, 0.0, z), pt(0.95, 0.0, z), pt(0.95, 0.0, z + 1.55),
             pt(-0.95, 0.0, z + 1.55)],
            [pt(-0.80, 1.05, z), pt(0.80, 1.05, z), pt(0.80, 1.05, z + 1.55),
             pt(-0.80, 1.05, z + 1.55)], wall)
    # little gable
    m.prism([pt(-0.95, 0.0, z + 1.55), pt(0.95, 0.0, z + 1.55), pt(0.0, 0.0, z + 2.15)],
            [pt(-0.95, 1.05, z + 1.55), pt(0.95, 1.05, z + 1.55), pt(0.0, 1.05, z + 2.15)], trim)
    if lod == 0:
        m.prism([pt(-0.52, -0.02, z + 0.35), pt(0.52, -0.02, z + 0.35),
                 pt(0.52, -0.02, z + 1.30), pt(-0.52, -0.02, z + 1.30)],
                [pt(-0.52, 0.22, z + 0.35), pt(0.52, 0.22, z + 0.35),
                 pt(0.52, 0.22, z + 1.30), pt(-0.52, 0.22, z + 1.30)], dark)


# --------------------------------------------------------------------------- #
# build
# --------------------------------------------------------------------------- #
def build(m: Mesh, lod: int) -> None:
    cream = material("Branicki Cream Stucco", (.40, .365, .28), .90)
    cream_dark = material("Branicki Ochre Stucco", (.355, .315, .235), .91)
    trim = material("Baroque White Trim", (.445, .43, .395), .88)
    stone = material("Rusticated Stone Plinth", (.335, .315, .285), .93)
    zinc = material("Standing-Seam Zinc", (.295, .325, .365), .60, metallic=0.25)
    copper = material("Patina Copper Dome", (.105, .245, .185), .62, metallic=0.16)
    gold = material("Gilded Finial", (.42, .33, .13), .40, metallic=0.65)
    tile = material("Wing Clay Tile", (.415, .185, .100), .87)
    dark = material("Palace Casements", (.07, .08, .10), .32, double_sided=True)
    terrace = material("Garden Retaining Terrace", (.335, .315, .285), .95)
    gravel = material("Courtyard Gravel", (.42, .385, .315), .96)
    lawn = material("Parterre Grass", (.16, .23, .115), .95)
    basin = material("Reflecting Basin", (.155, .23, .255), .22)

    # 1. Ground-hugging plinth and stepped retaining terrace.
    concave_cap.prism_ring(m, RING, BASE, 0.05, terrace)
    m.block(5.5, 1.5, BASE, 58.0, 82.0, -BASE - 0.12, terrace)
    m.block(5.5, 1.5, -0.12, 57.6, 81.6, 0.16, gravel)
    # Lower forecourt apron stepping 2.8 m down toward the Grand Gate slope.
    m.block(42.5, 1.5, BASE, 17.0, 82.0, -BASE - 2.9, terrace)
    m.block(42.5, 1.5, -2.9, 16.6, 81.6, 0.16, gravel)
    # Retaining-wall courses and coping on the two terrace edges.
    m.block(-23.3, 1.5, -3.1, 1.2, 81.6, 3.1, stone)
    m.block(-23.3, 1.5, -0.16, 1.5, 81.9, 0.30, trim)
    m.block(34.0, 1.5, -3.0, 1.0, 81.6, 2.9, stone)
    m.block(34.0, 1.5, -0.30, 1.3, 81.9, 0.22, trim)
    # Steps from the upper court down to the lower forecourt apron.
    for k in range(7):
        m.block(36.0 + k * 0.85, 1.5, -2.9 + k * 0.41, 0.85, 81.0, 0.45, terrace)
    if lod < 2:
        for by in (-19.0, 22.0):
            m.block(16.0, by, 0.10, 22.0, 13.5, 0.12, lawn)
            m.block(16.0, by, 0.20, 16.5, 9.0, 0.04, basin)
            m.block(16.0, by, 0.24, 18.0, 10.2, 0.05, trim)
        # Parterre gravel borders.
        m.block(16.0, 1.5, 0.10, 22.0, 6.0, 0.12, gravel)

    # 2. Central Corps de Logis (x -46.6..-24.0, y -13.0..+17.5).
    m.block(-35.3, 2.25, 0.0, 22.6, 30.5, 14.2, cream)
    m.block(-35.3, 2.25, 0.0, 23.0, 30.9, 1.5, stone)          # plinth
    m.block(-35.3, 2.25, 5.0, 23.1, 31.0, 0.42, trim)          # belt course
    m.block(-35.3, 2.25, 12.9, 23.3, 31.2, 0.55, trim)         # main cornice
    m.block(-35.3, 2.25, 13.45, 23.6, 31.5, 0.45, trim)
    _hip_box(m, -35.3, 2.25, 13.9, 22.8, 30.8, 4.4, zinc, inset=0.25)
    # central pediment on the court face
    _tri_pediment(m, -24.0, 2.25, 8.2, 13.86, 2.6, 1.2, cream, trim)
    # balustrade over the court-facing cornice
    _balustrade(m, -46.0, -12.2, -24.4, -12.2, 13.9, trim, lod)
    _balustrade(m, -46.0, 16.7, -24.4, 16.7, 13.9, trim, lod)

    # Corps facades: pilasters, window rows and pedimented surrounds.
    for face_x, nx in ((-46.6, -1.0), (-24.0, 1.0)):
        for k in range(6):
            py = -11.0 + k * 5.0
            _pilaster(m, face_x, py, 1.5, 13.2, 0.55, nx, 0.0, trim, trim)
        for k in range(5):
            py = -8.6 + k * 5.0
            _window(m, face_x, py, 2.1, 1.5, 2.4, nx, 0.0, dark, trim, lod,
                    pediment=1 if k % 2 == 0 else 2)
            _window(m, face_x, py, 6.4, 1.4, 2.0, nx, 0.0, dark, trim, lod)
            _window(m, face_x, py, 10.1, 1.3, 1.7, nx, 0.0, dark, trim, lod)

    # 3. Garden portico (hexastyle Ionic) on the -X risalit.
    m.block(-49.0, 2.25, 0.0, 5.4, 14.6, 1.5, stone)
    m.block(-49.0, 2.25, 1.5, 5.6, 15.0, 0.35, trim)
    for k in range(6):
        py = 2.25 - 5.6 + k * 2.24
        _column(m, -50.6, py, 1.85, 10.4, 0.46, cream, trim, 10 if lod == 0 else 6)
    m.block(-49.0, 2.25, 10.4, 5.6, 13.2, 0.7, trim)          # entablature
    m.block(-49.0, 2.25, 11.1, 5.9, 13.6, 0.5, cream)
    _tri_pediment(m, -49.0, 2.25, 6.8, 11.6, 2.4, 1.2, cream, trim)
    if lod == 0:
        # sculpted trophy group in the tympanum
        m.block(-48.9, 2.25, 11.9, 1.4, 3.6, 1.1, trim, top=(0.7, 1.4))
        m.block(-48.9, 2.25, 13.0, 0.8, 2.0, 0.7, trim, top=(0.2, 0.5))
    # portico door
    _window(m, -46.5, 2.25, 2.0, 3.0, 5.0, -1.0, 0.0, dark, trim, lod)

    # 4. Forecourt portico (tetrastyle) and entrance.
    m.block(-22.1, 2.3, 0.0, 4.4, 8.0, 1.4, stone)
    for k in range(4):
        py = 2.3 - 3.3 + k * 2.2
        _column(m, -20.6, py, 1.65, 9.4, 0.42, cream, trim, 10 if lod == 0 else 6)
    m.block(-22.1, 2.3, 9.4, 4.6, 8.4, 0.55, trim)
    _tri_pediment(m, -22.1, 2.3, 4.0, 9.93, 1.9, 1.1, cream, trim)
    _window(m, -24.0, 2.3, 1.8, 3.0, 4.6, 1.0, 0.0, dark, trim, lod)
    # forecourt door surround
    m.block(-23.4, 2.3, 0.0, 1.0, 5.0, 6.2, stone)

    # 5. Twin bulbous-domed Baroque corner pavilions.
    for py, p_len in ((-20.3, 15.6), (25.2, 15.6)):
        m.block(-37.1, py, 0.0, 26.2, p_len, 12.2, cream_dark)
        m.block(-37.1, py, 0.0, 26.6, p_len + 0.4, 1.5, stone)
        m.block(-37.1, py, 10.2, 26.6, p_len + 0.4, 0.5, trim)
        m.block(-37.1, py, 11.5, 26.8, p_len + 0.6, 0.75, trim)
        m.block(-37.1, py, 12.2, 27.2, p_len + 1.0, 1.0, cream_dark)
        # corner quoins
        for qx in (-49.9, -24.3):
            m.block(qx, py, 1.4, 1.3, p_len * 0.30, 10.2, stone)
        # pilasters and windows on the garden and court faces
        for face_x, nx in ((-50.2, -1.0), (-24.0, 1.0)):
            for k in (-0.35, -0.12, 0.12, 0.35):
                _pilaster(m, face_x, py + p_len * k, 1.5, 10.1, 0.55, nx, 0.0, trim, trim)
            for k in (-0.31, 0.0, 0.31):
                _window(m, face_x, py + p_len * k, 1.9, 1.5, 2.3, nx, 0.0, dark, trim,
                        lod, pediment=1)
                _window(m, face_x, py + p_len * k, 5.4, 1.4, 2.0, nx, 0.0, dark, trim,
                        lod, pediment=2)
                _window(m, face_x, py + p_len * k, 8.5, 1.3, 1.5, nx, 0.0, dark, trim, lod)
        _cupola(m, -36.6, py, 13.2, 14.6, 13.6, copper, trim, gold, dark, lod, apex=24.5)

    # 6. Connecting galleries + chapel pavilion.
    m.block(-34.0, 40.0, 0.0, 20.0, 16.5, 8.6, cream)
    m.block(-34.0, 40.0, 0.0, 20.4, 16.9, 1.3, stone)
    m.block(-34.0, 40.0, 8.1, 20.4, 16.9, 0.5, trim)
    _hip_box(m, -34.0, 40.0, 8.6, 20.4, 16.9, 2.4, zinc, inset=0.22)
    m.block(-34.0, -35.2, 0.0, 20.0, 15.6, 8.6, cream)
    m.block(-34.0, -35.2, 0.0, 20.4, 16.0, 1.3, stone)
    m.block(-34.0, -35.2, 8.1, 20.4, 16.0, 0.5, trim)
    _hip_box(m, -34.0, -35.2, 8.6, 20.4, 16.0, 2.4, zinc, inset=0.22)
    # South-west chapel pavilion with its zinc cupola.
    m.block(-30.5, -49.5, 0.0, 13.8, 14.2, 9.6, cream)
    m.block(-30.5, -49.5, 0.0, 14.2, 14.6, 1.3, stone)
    m.block(-30.5, -49.5, 9.35, 14.1, 14.5, 0.7, trim)
    for face_x, nx in ((-37.4, -1.0), (-23.6, 1.0)):
        for k in range(3):
            _window(m, face_x, -49.5 - 4.2 + k * 4.2, 2.0, 1.5, 2.4, nx, 0.0, dark, trim,
                    lod, pediment=1)
            _window(m, face_x, -49.5 - 4.2 + k * 4.2, 5.8, 1.4, 2.0, nx, 0.0, dark, trim, lod)
    _cupola(m, -30.5, -49.5, 10.1, 9.6, 9.6, zinc, trim, gold, dark, lod, apex=20.2)

    # 7. Courtyard colonnade galleries bridging the corps to the forecourt wings.
    for sy, court_dir in ((-46.5, 1.0), (50.0, -1.0)):
        cy = sy
        m.block(-13.3, cy, 0.0, 21.6, 11.4, 8.2, cream)
        m.block(-13.3, cy, 0.0, 22.0, 11.8, 1.2, stone)
        m.block(-13.3, cy, 7.75, 22.0, 11.8, 0.45, trim)
        _hip_box(m, -13.3, cy, 8.2, 21.8, 11.6, 2.2, zinc, inset=0.25)
        # Arcaded court front: piers and round-headed dark bays.
        face_y = cy + court_dir * 5.7
        ny = court_dir
        for k in range(4):
            px = -22.6 + k * 6.2
            _pilaster(m, px, face_y, 1.2, 7.6, 0.85, 0.0, ny, trim, trim)
        for k in range(3):
            px = -19.5 + k * 6.2
            _window(m, px, face_y, 1.5, 3.6, 4.6, 0.0, ny, dark, trim, lod)
            if lod == 0:
                m.block(px, face_y + ny * 0.18, 6.1, 4.2, 0.26, 0.35, trim)
        _balustrade(m, -23.6, face_y + ny * 0.2, -3.4, face_y + ny * 0.2, 8.2,
                    trim, lod, pier=6.0)

    # 8. Forecourt U-wings: clay-tile mansards + flat balustrade end pavilions.
    for side, yc in ((-1, -47.5), (1, 50.5)):
        court_ny = -float(side)
        # Mansard section.
        m.block(13.45, yc, 0.0, 32.1, 13.0, 9.2, cream)
        m.block(13.45, yc, 0.0, 32.5, 13.4, 1.3, stone)
        m.block(13.45, yc, 8.65, 32.5, 13.4, 0.45, trim)
        _hip_box(m, 13.45, yc, 9.1, 32.3, 13.2, 4.6, tile, inset=0.28)
        _balustrade(m, -1.8, yc + court_ny * 6.1, 28.8, yc + court_ny * 6.1, 9.55,
                    trim, lod, pier=6.0)
        # Window rows on the court face.
        face_y = yc + court_ny * 6.5
        for k in range(6):
            px = -0.4 + k * 5.4
            _pilaster(m, px, face_y, 1.3, 8.5, 0.5, 0.0, court_ny, trim, trim)
        for k in range(5):
            px = 2.2 + k * 5.4
            _window(m, px, face_y, 1.8, 1.4, 2.3, 0.0, court_ny, dark, trim, lod,
                    pediment=2 if k % 2 else 1)
            _window(m, px, face_y, 5.6, 1.3, 1.9, 0.0, court_ny, dark, trim, lod)
        # stone dormers in the mansard
        if lod < 2:
            for k in range(5):
                px = 2.2 + k * 5.4
                _dormer(m, px, yc + court_ny * 4.4, 9.9, 0.0, court_ny,
                        cream, trim, dark, lod)
        # outer face windows
        out_y = yc - court_ny * 6.5
        for k in range(4):
            px = 2.2 + k * 6.2
            _window(m, px, out_y, 2.0, 1.3, 2.1, 0.0, -court_ny, dark, trim, lod)

        # Flat-roofed end pavilions nearest the Grand Gate (x 29.5..51.3).
        m.block(40.4, yc, 0.0, 21.8, 12.6, 9.8, cream)
        m.block(40.4, yc, 0.0, 22.2, 13.0, 1.4, stone)
        m.block(40.4, yc, 9.3, 22.2, 13.0, 0.6, trim)
        m.block(40.4, yc, 9.9, 20.6, 11.4, 0.30, zinc)
        _balustrade(m, 30.0, yc + court_ny * 6.1, 50.8, yc + court_ny * 6.1, 10.2,
                    trim, lod, pier=5.0)
        for k in range(4):
            px = 31.2 + k * 5.6
            _pilaster(m, px, yc + court_ny * 6.3, 1.4, 9.4, 0.55, 0.0, court_ny, trim, trim)
            _window(m, px, yc + court_ny * 6.3, 2.2, 1.4, 2.2, 0.0, court_ny,
                    dark, trim, lod, pediment=2)
            _window(m, px, yc + court_ny * 6.3, 6.0, 1.3, 1.9, 0.0, court_ny, dark, trim, lod)
        # east (gate-facing) end of each pavilion
        for k in range(3):
            _window(m, 51.3, yc - 3.6 + k * 3.6, 2.2, 1.3, 2.1, 1.0, 0.0, dark, trim, lod)

    # 9. Grand Entrance Gate (Brama Wielka) on the axis at the lower forecourt.
    gx, gy, gz = 49.1, 1.5, -2.8
    m.block(gx, gy, gz - 2.0, 4.6, 13.0, 14.4, cream)
    m.block(gx, gy, gz - 2.0, 5.0, 13.6, 3.6, stone)
    # rusticated pilasters on the approach (+X) face
    for s in (-1.0, 1.0):
        py = gy + s * 4.6
        m.block(gx + 2.45, py, gz + 1.6, 0.6, 1.5, 10.2, stone)
        m.block(gx + 2.45, py, gz + 1.6, 0.75, 1.1, 2.4, stone)
        _column(m, gx + 2.7, py, gz + 3.6, gz + 10.6, 0.40, cream, trim,
                8 if lod == 0 else 6)
    # arched passage (dark recess) and door
    _window(m, 51.3, gy, gz + 0.2, 5.2, 7.2, 1.0, 0.0, dark, trim, lod)
    m.block(gx + 2.4, gy, gz + 7.3, 0.6, 6.0, 1.0, trim)
    # clock stage
    m.block(gx, gy, gz + 10.6, 5.2, 10.0, 1.4, cream)
    m.block(gx + 2.55, gy, gz + 11.0, 0.5, 3.2, 0.05, dark)  # clock face
    if lod == 0:
        m.block(gx + 2.62, gy, gz + 11.35, 0.18, 0.25, 0.32, gold)  # clock hands
    m.block(gx, gy, gz + 12.0, 5.6, 10.4, 0.7, trim)
    # scrolled broken pediment
    for s in (-1.0, 1.0):
        m.block(gx, gy + s * 3.9, gz + 12.55, 3.0, 2.6, 1.5, trim, top=(1.2, 1.0))
    m.block(gx, gy, gz + 12.55, 3.2, 3.2, 1.7, trim, top=(0.6, 0.6))
    # urns on the pediment
    if lod < 2:
        for s in (-1.0, 1.0):
            m.block(gx, gy + s * 3.9, gz + 13.9, 0.5, 0.5, 0.55, trim, top=(0.28, 0.28))
            m.block(gx, gy + s * 3.9, gz + 14.45, 0.34, 0.34, 0.28, gold)
    # griffin silhouettes flanking the arch (simplified stone supporters)
    if lod == 0:
        for s in (-1.0, 1.0):
            m.block(gx + 2.2, gy + s * 4.0, gz + 6.4, 0.5, 0.9, 1.8, trim, top=(0.3, 0.4))
            m.block(gx + 2.2, gy + s * 4.0, gz + 8.2, 0.6, 0.7, 0.7, trim)

    # 10. Terrace steps down to the garden on the corps axis.
    if lod < 2:
        for k in range(5):
            m.block(-51.8 - k * 0.9, 2.25, k * 0.30, 0.9, 8.4, 0.32, terrace)
        _balustrade(m, -51.8, -2.2, -51.8, 6.8, 1.5, trim, lod, pier=4.0)


if __name__ == "__main__":
    export("branicki-palace", (102.635, 114.438), build)
