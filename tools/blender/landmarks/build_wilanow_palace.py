"""Wilanow Palace, Warsaw — intact June 1944 Sobieski Baroque state (spec 0010 R23).

The plan is the pinned OSM ring way/8106732 ("Palac w Wilanowie") transcribed into
the oriented-envelope model frame (heading 337.6 deg): a thin horseshoe palace body
along the south band, two wing ranges opening towards +Y (the garden court), plus the
stepped forecourt protrusion at -Y. Model axes: +X towards the east wing.

Round 43D model-only polish (wave 43D): the unchanged 109.343 x 98.465 m frame, -
6.0 m footing, 18 m ridge and 31.4 m tower apex are preserved. The warm golden-ochre
stucco (<= 0.43 linear RGB) gains Corinthian pilasters, pedimented window surrounds,
a dentilled cornice and attic balustrade with carved urn/statue silhouettes, an
arched belvedere portico with a sculpted tympanum, twin Baroque helmeted corner
towers carrying gilded sun emblems and finials, arched side-gallery arcades, quoins,
dormers and deep clay-tile hip roofs.

Facts (docs/art/landmark-references.md): built 1677-85 for Jan Sobieski and given its
Baroque dress in the 18th century; Wilanow was spared in 1944, so the standing
appearance is the 1944 exterior.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import hip_ring, prism_ring, shrink
from czech_masonry import CzechMasonry
from gothic import face
from landmark_mesh import export, material

SIZE = (109.4, 98.4)
BASE = -6
EAVE = 13.0
RIDGE = 16.6

# Pinned OSM ring way/8106732, model-frame metres.
RING = [
    (-29.1, 2.0), (-28.7, 2.0), (-28.7, 2.2), (-28.2, 2.2), (-28.2, 4.1),
    (-27.9, 4.1), (-27.9, 9.5), (-28.2, 9.5), (-28.2, 11.5), (-28.7, 11.5),
    (-28.7, 11.8), (-29.3, 11.7), (-29.3, 14.8), (-28.7, 14.8),
    (-28.7, 17.9), (-29.3, 17.9), (-29.3, 20.9), (-28.6, 20.9),
    (-28.6, 24.0), (-29.3, 24.0), (-29.3, 27.0), (-28.6, 27.0),
    (-28.6, 30.0), (-30.6, 30.0), (-32.1, 30.0), (-35.3, 30.0),
    (-36.5, 30.0), (-36.5, 42.6), (-35.9, 42.6), (-35.9, 49.2),
    (-54.7, 49.2), (-54.7, 32.3), (-46.3, 32.3), (-46.3, 29.2),
    (-41.3, 29.2), (-41.2, 15.7), (-41.6, 15.7), (-41.6, 15.3),
    (-41.6, 14.6), (-41.2, 14.6), (-41.2, 12.4), (-41.5, 12.4),
    (-41.5, 11.3), (-41.2, 11.3), (-41.2, 9.2), (-41.5, 9.2),
    (-41.5, 8.1), (-41.2, 8.0), (-41.2, 5.9), (-41.5, 5.9),
    (-41.5, 4.8), (-41.2, 4.8), (-41.2, 2.6), (-41.6, 2.6),
    (-41.6, 1.5), (-41.2, 1.5), (-41.2, -0.6), (-41.6, -0.6),
    (-41.6, -1.3), (-41.6, -1.8), (-41.3, -1.8), (-41.3, -15.1),
    (-41.6, -15.1), (-41.6, -16.7), (-41.6, -17.4), (-41.3, -17.4),
    (-41.3, -21.6), (-41.6, -21.6), (-41.6, -23.8), (-41.3, -23.8),
    (-41.3, -28.0), (-41.6, -28.0), (-41.6, -29.2), (-40.4, -29.2),
    (-40.4, -28.8), (-37.3, -28.8), (-37.3, -29.1), (-34.3, -29.1),
    (-34.3, -28.7), (-31.2, -28.7), (-31.2, -29.0), (-28.3, -29.0),
    (-28.3, -28.6), (-25.2, -28.6), (-25.2, -28.9), (-16.1, -28.9),
    (-16.1, -28.6), (-13.0, -28.5), (-13.0, -28.8), (-12.5, -28.8),
    (-12.5, -29.2), (-12.1, -29.2), (-12.1, -33.0), (-7.3, -33.0),
    (-7.3, -38.9), (-12.2, -38.9), (-12.2, -49.1), (-6.6, -49.1),
    (-6.6, -44.3), (18.2, -44.3), (18.2, -49.2), (23.8, -49.2),
    (23.8, -39.0), (19.1, -39.0), (19.1, -33.2), (23.9, -33.2),
    (23.9, -29.3), (24.2, -29.3), (24.2, -29.1), (24.8, -29.1),
    (24.8, -28.6), (27.8, -28.6), (27.8, -29.2), (36.9, -29.2),
    (36.9, -28.9), (40.0, -28.9), (40.0, -29.4), (43.0, -29.4),
    (43.0, -29.0), (46.1, -29.0), (46.1, -29.5), (49.1, -29.5),
    (49.1, -28.3), (49.0, -28.3), (49.0, -24.4), (49.3, -24.4),
    (49.3, -23.3), (48.7, -23.3), (48.7, -22.8), (48.5, -22.8),
    (48.5, -16.7), (48.8, -16.7), (48.8, -16.2), (54.7, -16.2),
    (54.7, -7.0), (53.8, -7.0), (53.8, 20.0), (54.6, 20.0),
    (54.6, 29.2), (49.3, 29.2), (48.4, 29.2), (48.4, 29.6),
    (40.8, 29.6), (40.8, 26.5), (41.2, 26.5), (41.2, 23.5),
    (40.8, 23.5), (40.8, 20.4), (41.2, 20.4), (41.2, 17.4),
    (40.8, 17.4), (40.8, 14.3), (41.3, 14.3), (41.3, 11.3),
    (40.8, 11.3), (40.8, 11.0), (40.4, 11.0), (40.4, 8.7),
    (40.1, 8.7), (40.1, 4.1), (40.4, 4.1), (40.4, 1.8),
    (40.9, 1.8), (40.9, 1.5), (41.3, 1.5), (41.3, -1.2),
    (40.9, -1.2), (40.9, -4.6), (41.3, -4.6), (41.3, -7.6),
    (40.9, -7.6), (40.9, -10.7), (41.3, -10.7), (41.3, -13.8),
    (40.9, -13.8), (40.9, -16.8), (41.3, -16.8), (41.3, -22.8),
    (41.0, -22.8), (41.0, -23.1), (40.6, -23.1), (40.6, -23.5),
    (37.3, -23.6), (37.3, -23.1), (37.1, -23.1), (37.1, -22.6),
    (28.0, -22.6), (28.0, -22.9), (27.7, -22.9), (27.7, -23.1),
    (24.7, -23.1), (24.7, -22.8), (23.1, -22.8), (23.1, -23.1),
    (19.5, -23.2), (19.5, -22.7), (18.2, -22.7), (18.3, -23.1),
    (14.7, -23.1), (14.7, -22.7), (13.5, -22.7), (13.5, -23.9),
    (13.8, -23.9), (13.8, -27.2), (13.5, -27.2), (13.5, -27.6),
    (13.1, -27.6), (13.1, -27.8), (10.9, -27.8), (10.9, -27.2),
    (9.8, -27.2), (9.8, -27.8), (7.9, -27.8), (7.9, -27.2),
    (6.8, -27.2), (6.8, -27.8), (5.8, -27.8), (5.0, -27.8),
    (5.0, -27.2), (3.8, -27.2), (3.8, -27.8), (2.0, -27.8),
    (2.0, -27.2), (0.9, -27.2), (0.9, -27.7), (-1.2, -27.7),
    (-1.2, -27.5), (-1.7, -27.5), (-1.7, -27.0), (-2.1, -27.0),
    (-2.1, -23.8), (-1.6, -23.8), (-1.6, -22.5), (-2.8, -22.5),
    (-2.8, -23.0), (-6.4, -23.0), (-6.4, -22.5), (-7.6, -22.5),
    (-7.6, -22.9), (-11.0, -22.9), (-11.0, -22.5), (-12.6, -22.5),
    (-12.6, -23.0), (-15.6, -23.0), (-15.6, -22.6), (-16.0, -22.6),
    (-16.0, -22.3), (-25.0, -22.3), (-25.0, -22.7), (-25.3, -22.7),
    (-25.3, -23.1), (-28.3, -23.1), (-28.3, -22.8), (-28.7, -22.8),
    (-28.7, -22.4),
]
# The stepped forecourt protrusion (-Y) is a lower service range; the main
# horseshoe keeps the straight band edge between its two feet.
_I0 = next(i for i, (x, y) in enumerate(RING) if y < -29.5)
_I1 = next(i for i, (x, y) in enumerate(RING) if abs(x - 19.1) < .01 and y < -33)
MAIN = RING[:_I0] + RING[_I1 + 1:]
PROTR = [(-12.1, -29.2), (-12.1, -33.0), (-7.3, -33.0), (-7.3, -38.9),
         (-12.2, -38.9), (-12.2, -49.1), (-6.6, -49.1), (-6.6, -44.3),
         (18.2, -44.3), (18.2, -49.2), (23.8, -49.2), (23.8, -39.0),
         (19.1, -39.0), (19.1, -33.2), (23.9, -33.2), (23.9, -29.3)]
TOWERS = ((-48.5, 39.5), (47.8, 22.5))


def _simplify(ring, min_step):
    out = [ring[0]]
    for p in ring[1:]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) >= min_step:
            out.append(p)
    if math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < min_step and len(out) > 3:
        out.pop()
    return out


def _inset_ring(ring, d):
    """Offset a simple polygon inward by d metres with clamped miter joins."""
    n = len(ring)
    area2 = sum(ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1]
                for i in range(n))
    sign = 1.0 if area2 > 0 else -1.0
    out = []
    for i in range(n):
        x0, y0 = ring[i - 1]
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        ax, ay = x1 - x0, y1 - y0
        bx, by = x2 - x1, y2 - y1
        la = math.hypot(ax, ay) or 1.0
        lb = math.hypot(bx, by) or 1.0
        n0 = (-ay / la * sign, ax / la * sign)
        n1 = (-by / lb * sign, bx / lb * sign)
        # offset lines: (p0, dir a) and (p1, dir b); intersect
        q0 = (x0 + n0[0] * d, y0 + n0[1] * d)
        q1 = (x1 + n1[0] * d, y1 + n1[1] * d)
        den = ax * by - ay * bx
        if abs(den) > 1e-6:
            t = ((q1[0] - q0[0]) * by - (q1[1] - q0[1]) * bx) / den
            mx, my = q0[0] + ax * t, q0[1] + ay * t
            ml = math.hypot(mx - x1, my - y1)
            if ml > 2.0 * d:
                mx, my = x1 + (mx - x1) / ml * 2.0 * d, y1 + (my - y1) / ml * 2.0 * d
        else:
            mx, my = x1 + n0[0] * d, y1 + n0[1] * d
        out.append((mx, my))
    return out


# --------------------------------------------------------------------------- #
# detail helpers
# --------------------------------------------------------------------------- #
def _win(m, f, u, z, w, h, a, lod, *, pediment=0):
    """Casement with a moulded surround and an optional pediment."""
    lo, hi = -1.2, 0.14
    m.prism([f(u - w * 0.5, z, lo), f(u + w * 0.5, z, lo),
             f(u + w * 0.5, z + h, lo), f(u - w * 0.5, z + h, lo)],
            [f(u - w * 0.5, z, hi), f(u + w * 0.5, z, hi),
             f(u + w * 0.5, z + h, hi), f(u - w * 0.5, z + h, hi)], a.glass)
    if lod == 2:
        return
    # sill and lintel
    for zz0, zz1 in ((z - 0.28, z - 0.06), (z + h + 0.04, z + h + 0.30)):
        m.prism([f(u - w * 0.5 - 0.28, zz0, lo), f(u + w * 0.5 + 0.28, zz0, lo),
                 f(u + w * 0.5 + 0.28, zz1, lo), f(u - w * 0.5 - 0.28, zz1, lo)],
                [f(u - w * 0.5 - 0.28, zz0, 0.24), f(u + w * 0.5 + 0.28, zz0, 0.24),
                 f(u + w * 0.5 + 0.28, zz1, 0.24), f(u - w * 0.5 - 0.28, zz1, 0.24)],
                a.trim)
    if pediment and lod < 2:
        p = 0.12
        if pediment == 1:
            pts = [(u - w * 0.62, z + h + 0.34), (u + w * 0.62, z + h + 0.34),
                   (u, z + h + 1.0)]
        else:
            pts = [(u - w * 0.62, z + h + 0.34), (u + w * 0.62, z + h + 0.34),
                   (u + w * 0.62, z + h + 0.62), (u, z + h + 1.02),
                   (u - w * 0.62, z + h + 0.62)]
        m.prism([f(x, y, -1.2) for x, y in pts], [f(x, y, p + 0.16) for x, y in pts],
                a.trim)
        m.beam(f(u - w * 0.64, z + h + 0.28, p + 0.10),
               f(u + w * 0.64, z + h + 0.28, p + 0.10), 0.18, a.trim, depth=0.16)


def _pilaster(m, f, u, z0, z1, a, *, w=0.62, depth=0.24):
    m.prism([f(u - w * 0.5, z0, -1.2), f(u + w * 0.5, z0, -1.2),
             f(u + w * 0.5, z1, -1.2), f(u - w * 0.5, z1, -1.2)],
            [f(u - w * 0.5, z0, depth), f(u + w * 0.5, z0, depth),
             f(u + w * 0.5, z1, depth), f(u - w * 0.5, z1, depth)], a.trim)
    m.prism([f(u - w * 0.7, z1 - 0.38, -1.2), f(u + w * 0.7, z1 - 0.38, -1.2),
             f(u + w * 0.7, z1, -1.2), f(u - w * 0.7, z1, -1.2)],
            [f(u - w * 0.7, z1 - 0.38, depth + 0.14), f(u + w * 0.7, z1 - 0.38, depth + 0.14),
             f(u + w * 0.7, z1, depth + 0.14), f(u - w * 0.7, z1, depth + 0.14)], a.trim)
    m.prism([f(u - w * 0.66, z0, -1.2), f(u + w * 0.66, z0, -1.2),
             f(u + w * 0.66, z0 + 0.34, -1.2), f(u - w * 0.66, z0 + 0.34, -1.2)],
            [f(u - w * 0.66, z0, depth + 0.12), f(u + w * 0.66, z0, depth + 0.12),
             f(u + w * 0.66, z0 + 0.34, depth + 0.12), f(u - w * 0.66, z0 + 0.34, depth + 0.12)],
            a.trim)


def _urn(m, x, y, z, a, lod, *, scale=1.0):
    s = scale
    m.block(x, y, z, 0.46 * s, 0.46 * s, 0.25 * s, a.trim)
    m.block(x, y, z + 0.25 * s, 0.62 * s, 0.62 * s, 0.18 * s, a.trim)
    m.block(x, y, z + 0.43 * s, 0.40 * s, 0.40 * s, 0.52 * s, a.trim,
            top=(0.28 * s, 0.28 * s))
    m.block(x, y, z + 0.95 * s, 0.30 * s, 0.30 * s, 0.20 * s, a.trim)
    if lod == 0:
        m.block(x, y, z + 1.15 * s, 0.14 * s, 0.14 * s, 0.32 * s, a.pale)


def _statue(m, x, y, z, a, lod, idx=0):
    """Simplified carved figure on a balustrade pier."""
    if lod > 1:
        return
    m.block(x, y, z, 0.64, 0.64, 0.24, a.trim)
    m.block(x, y, z + 0.24, 0.40, 0.34, 1.05, a.pale, top=(0.30, 0.24))
    m.block(x, y, z + 1.29, 0.28, 0.26, 0.32, a.pale)
    if lod == 0:
        m.block(x, y, z + 1.61, 0.20, 0.20, 0.22, a.pale)
        side = 0.24 if idx % 2 else -0.24
        m.block(x + side, y, z + 0.95, 0.18, 0.18, 0.62, a.pale)


def _balustrade(m, x0, y0, x1, y1, z, a, lod, *, urns=0):
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    m.beam((x0, y0, z + 0.10), (x1, y1, z + 0.10), 0.20, a.trim, depth=0.16, sides=4)
    m.beam((x0, y0, z + 0.86), (x1, y1, z + 0.86), 0.24, a.trim, depth=0.20, sides=4)
    if lod == 2:
        return
    step = 1.25 if lod == 0 else 2.0
    n = max(1, int(ln / step))
    for i in range(n + 1):
        t = i / n
        px, py = x0 + dx * t, y0 + dy * t
        m.block(px, py, z + 0.18, 0.16, 0.16, 0.68, a.trim)
        if lod == 0:
            m.block(px, py, z + 0.26, 0.25, 0.25, 0.17, a.trim)
    np_ = max(1, int(ln / 4.2))
    for i in range(np_ + 1):
        t = i / np_
        px, py = x0 + dx * t, y0 + dy * t
        m.block(px, py, z, 0.42, 0.42, 1.02, a.trim)
        if lod == 0:
            m.block(px, py, z + 1.02, 0.56, 0.56, 0.14, a.trim)
    if urns:
        for i in range(urns):
            t = (i + 0.5) / urns
            _urn(m, x0 + dx * t, y0 + dy * t, z + 1.14, a, lod, scale=0.9)


def _helmet(m, x, y, z, a, lod, *, apex):
    """Baroque helmet crown: bell curve, ribs, gilded sun bosses and finial."""
    n = (16, 12, 8)[lod]
    profile = [(0.0, 4.55), (1.00, 4.90), (2.40, 4.60), (3.70, 3.55),
               (4.70, 1.95), (5.50, 0.55), (5.70, 0.20)]
    for (dz, r0), (dz2, r1) in zip(profile, profile[1:]):
        m.prism([(x + r0 * math.cos(math.tau * i / n), y + r0 * math.sin(math.tau * i / n), z + dz)
                 for i in range(n)],
                [(x + r1 * math.cos(math.tau * i / n), y + r1 * math.sin(math.tau * i / n), z + dz2)
                 for i in range(n)], a.copper)
    if lod == 0:
        for i in range(12):
            ang = math.tau * i / 12
            m.beam((x + 4.82 * math.cos(ang), y + 4.82 * math.sin(ang), z + 1.0),
                   (x + 0.35 * math.cos(ang), y + 0.35 * math.sin(ang), z + 6.2),
                   0.09, a.trim, depth=0.07, sides=4)
    # gilded sun bosses on four faces of the crown
    for i in range(4):
        ang = math.tau * i / 4 + math.pi / 4
        bx = x + 3.35 * math.cos(ang)
        by = y + 3.35 * math.sin(ang)
        m.block(bx, by, z + 2.75, 0.90, 0.90, 0.90, a.gold, top=(0.55, 0.55))
    z_top = z + 5.72
    m.block(x, y, z_top, 0.72, 0.72, 0.36, a.gold)
    m.block(x, y, z_top + 0.36, 0.46, 0.46, 0.16, a.gold)
    m.beam((x, y, z_top + 0.48), (x, y, apex), 0.10, a.gold, depth=0.10, sides=6)


def _tower(m, a, lod, x, y):
    stone = a.trim
    # shaft with plinth, quoins, two window rows and cornices
    m.block(x, y, BASE, 9.4, 9.4, 1.6, a.stone)
    m.block(x, y, BASE + 1.6, 9.0, 9.0, 18.4 - BASE - 1.6, a.wall)
    m.block(x, y, 17.9, 9.3, 9.3, 0.75, stone)
    m.block(x, y, 18.4, 8.2, 8.2, 5.6, a.wall)
    m.block(x, y, 23.55, 8.5, 8.5, 0.7, stone)
    m.block(x, y, 24.15, 7.4, 7.4, 0.9, a.wall)
    # quoins
    if lod < 2:
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            m.block(x + i * 4.35, y + j * 4.35, BASE + 1.6, 1.1, 1.1,
                    18.4 - BASE - 1.6, stone, top=(0.8, 0.8))
    # windows
    for i, j in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        f = face(x + i * 4.5, y + j * 4.5, 0, i or 0, j or 0)
        for u in (-1.2, 1.5):
            _win(m, f, u, 4.0, 1.5, 2.4, a, lod, pediment=2)
            _win(m, f, u, 8.6, 1.4, 2.1, a, lod)
        f = face(x + i * 4.15, y + j * 4.15, 0, i or 0, j or 0)
        _win(m, f, 0.0, 19.4, 1.8, 2.6, a, lod, pediment=1)
    # cornice dentils
    if lod == 0:
        for i in range(16):
            ang = math.tau * i / 16
            m.block(x + 4.72 * math.cos(ang), y + 4.72 * math.sin(ang), 17.55,
                    0.5, 0.5, 0.32, stone)
    # helmet crown + sun emblems + finial
    _helmet(m, x, y, 25.0, a, lod, apex=31.4)
    if lod == 0:
        # corner finials at the helmet springing
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            m.block(x + i * 4.0, y + j * 4.0, 25.0, 0.7, 0.7, 1.1, a.trim,
                    top=(0.3, 0.3))
            m.block(x + i * 4.0, y + j * 4.0, 26.1, 0.34, 0.34, 0.42, a.gold)


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.40, .33, .205), trim=(.445, .425, .375),
                     roof=(.30, .155, .095))
    a.stone = material("Golden stone plinth", (.335, .275, .165), .93)
    a.pale = material("Pale carved statuary", (.42, .40, .35), .88)
    a.gold = material("Gilded sun emblem", (.43, .34, .135), .38, metallic=0.60)

    # ---- main horseshoe: plinth, prism, dentilled cornice, hip cap ---------
    prism_ring(m, MAIN, BASE, 1.9, a.stone)
    prism_ring(m, MAIN, 1.9, EAVE, a.wall)
    n = len(MAIN)
    prism_ring(m, _inset_ring(MAIN, -0.24), 12.35, 13.0, a.trim)
    roof_ring = _simplify(MAIN, 1.6)
    hip_ring(m, roof_ring, _inset_ring(roof_ring, 2.0), EAVE, RIDGE, a.roof)
    # ridge cresting and tile rolls
    if lod == 0:
        ridge = _inset_ring(roof_ring, 2.0)
        rn = len(ridge)
        for i in range(0, rn, 2):
            x0, y0 = ridge[i]
            x1, y1 = ridge[(i + 1) % rn]
            if math.hypot(x1 - x0, y1 - y0) > 8.0:
                m.beam((x0, y0, RIDGE + 0.12), (x1, y1, RIDGE + 0.12),
                       0.28, a.trim, depth=0.26, sides=4)

    # ---- forecourt protrusion: lower range with its own hip ----------------
    prism_ring(m, PROTR, BASE, 1.4, a.stone)
    prism_ring(m, PROTR, 1.4, 7.5, a.wall)
    protr_ring = _simplify(PROTR, 1.6)
    hip_ring(m, protr_ring, _inset_ring(protr_ring, 1.6), 7.5, 9.6, a.roof)
    if lod < 2:
        cf = face(0, -49.12, 0, 0, -1)
        for x in (-10.0, -8.0, 20.0, 22.0):
            _win(m, cf, x, 2.2, 1.4, 1.9, a, lod)
            _win(m, cf, x, 5.0, 1.3, 1.6, a, lod)
        rf = face(0, -44.32, 0, 0, -1)
        for x in range(-4, 17, 5):
            _win(m, rf, x, 1.6, 1.4, 1.7, a, lod)
            _win(m, rf, x, 4.2, 1.3, 1.5, a, lod)

    # ---- central risalit with belvedere portico and sculpted tympanum ------
    m.block(0, -18.2, BASE, 18.0, 8.6, 19.5 - BASE, a.wall)
    m.block(0, -18.2, BASE, 18.4, 9.0, 1.9 - BASE, a.stone)
    m.block(0, -18.2, 12.35, 18.6, 9.2, 0.65, a.trim)
    m.block(0, -18.2, 18.9, 18.3, 8.8, 0.6, a.trim)
    # belvedere arched opening and flanking columns on the court face
    gf = face(0, -13.90, 0, 0, 1)
    a.arch(gf, 0.0, 2.0, 4.6, 7.6)
    if lod == 0:
        for u in (-3.6, 3.6):
            _pilaster(m, gf, u, 1.9, 12.2, a, w=0.7, depth=0.28)
        # sculpted tympanum: relief blocks and a central cartouche
        m.block(0.0, -13.6, 20.2, 3.4, 1.0, 1.0, a.pale, top=(2.0, 0.6))
        m.block(0.0, -13.6, 21.2, 1.6, 0.8, 0.7, a.pale, top=(0.7, 0.4))
        for u in (-5.0, 5.0):
            m.block(u, -13.65, 20.3, 1.4, 0.6, 0.8, a.pale, top=(0.6, 0.4))
    # triangular pediment over the risalit
    if lod < 2:
        tri = [(-8.0, 19.5), (8.0, 19.5), (0.0, 23.0)]
        front = [(x, -13.96, z) for x, z in tri]
        back = [(x, -16.6, z) for x, z in tri]
        m.add(front + back, [(0, 1, 2), (5, 4, 3), (0, 3, 4, 1),
                             (1, 4, 5, 2), (2, 5, 3, 0)], a.wall)
        for sx in (-7.6, 7.6):
            m.beam((sx, -13.9, 19.5), (sx * 0.1, -13.9, 23.0), 0.5, a.trim)
        # acroterion urns on the pediment apex and raking corners
        _urn(m, 0.0, -14.4, 22.35, a, lod, scale=0.9)
        for sx in (-7.4, 7.4):
            _urn(m, sx, -14.4, 19.55, a, lod, scale=0.8)
    if lod < 2:
        # risalit window rows
        for u in (-6.0, -2.0, 2.0, 6.0):
            _win(m, gf, u, 4.0, 1.4, 2.2, a, lod, pediment=1)
            _win(m, gf, u, 8.2, 1.3, 2.0, a, lod)
            _win(m, gf, u, 11.8, 1.2, 1.6, a, lod)
        # small balcony in front of the belvedere arch
        m.block(0, -13.55, 2.3, 6.0, 1.2, 0.35, a.trim)
        _balustrade(m, -2.8, -13.2, 2.8, -13.2, 2.65, a, lod)

    # ---- windows, pilasters and arcades on the court and outer faces -------
    if lod < 2:
        step = 4.0 if lod == 0 else 8.0
        arch = ((-1.0, 0), (1.0, 0), (1.0, 2.4), (0.0, 3.2), (-1.0, 2.4))
        bf = face(0, -22.42, 0, 0, 1)      # court face of the palace body
        for x in list(range(-26, -3, 4)) + list(range(15, 37, 4)):
            _pilaster(m, bf, -x + 2.0, 1.9, 12.1, a, w=0.55)
            _win(m, bf, -x, 4.0, 1.4, 2.2, a, lod, pediment=1 if (x // 4) % 2 else 2)
            _win(m, bf, -x, 8.0, 1.3, 2.0, a, lod)
            if lod == 0:
                m.prism([bf(-x + dx, .6 + dz, -1.2) for dx, dz in arch],
                        [bf(-x + dx, .6 + dz, .06) for dx, dz in arch], a.glass)
        wf = face(-28.70, 0, 0, 1, 0)      # court face of the west wing
        for y in range(-20, 29, 4):
            _pilaster(m, wf, y + 2.0, 1.9, 12.1, a, w=0.55)
            _win(m, wf, y, 4.0, 1.4, 2.2, a, lod, pediment=2)
            _win(m, wf, y, 8.0, 1.3, 2.0, a, lod)
            if lod == 0:
                m.prism([wf(y + dx, .6 + dz, -1.2) for dx, dz in arch],
                        [wf(y + dx, .6 + dz, .06) for dx, dz in arch], a.glass)
        ef = face(40.82, 0, 0, -1, 0)      # court face of the east wing
        for y in range(-20, 26, 4):
            _pilaster(m, ef, -y + 2.0, 1.9, 12.1, a, w=0.55)
            _win(m, ef, -y, 4.0, 1.4, 2.2, a, lod, pediment=2)
            _win(m, ef, -y, 8.0, 1.3, 2.0, a, lod)
            if lod == 0:
                m.prism([ef(-y + dx, .6 + dz, -1.2) for dx, dz in arch],
                        [ef(-y + dx, .6 + dz, .06) for dx, dz in arch], a.glass)
        # outer faces: plainer rhythm
        of = face(-41.30, 0, 0, -1, 0)
        for y in range(-26, 28, 4):
            _win(m, of, -y, 4.0, 1.4, 2.1, a, lod)
            _win(m, of, -y, 8.0, 1.3, 1.9, a, lod)
        for y in range(-6, 20, 4):
            xf = face(53.80, 0, 0, 1, 0)
            _win(m, xf, y, 4.0, 1.4, 2.1, a, lod)
            _win(m, xf, y, 8.0, 1.3, 1.9, a, lod)
        for y in range(20, 28, 4):
            xf = face(54.60, 0, 0, 1, 0)
            _win(m, xf, y, 4.0, 1.4, 2.1, a, lod)
            _win(m, xf, y, 8.0, 1.3, 1.9, a, lod)

    # ---- attic balustrades with carved urns along the court roofline -------
    if lod < 2:
        _balustrade(m, -27.0, -22.05, 36.0, -22.6, EAVE, a, lod, urns=0)
        _balustrade(m, -28.8, -21.0, -28.8, 29.0, EAVE, a, lod, urns=0)
        _balustrade(m, 40.8, -21.0, 40.8, 26.0, EAVE, a, lod, urns=0)
        for k, sx in enumerate(range(-24, 38, 9)):
            _urn(m, min(sx, 35.5), -22.05, 13.15, a, lod, scale=0.9)
        for k, sy in enumerate(range(-16, 28, 9)):
            _urn(m, -28.7, sy, 13.15, a, lod, scale=0.9)
            _urn(m, 40.7, sy, 13.15, a, lod, scale=0.9)
        # statues on the main corner piers
        for k, (sx, sy) in enumerate(((-28.7, -22.5), (40.7, -22.5),
                                      (-28.7, 28.8), (40.7, 25.8))):
            _statue(m, sx, sy, 13.15, a, lod, k)

    # ---- dormers and terrace steps of the deep tile roofs ------------------
    if lod == 0:
        for x in (-20.0, -8.0, 4.0, 16.0, 28.0, 36.0):
            m.block(x, -24.6, 14.0, 2.6, 2.0, 2.0, a.trim, top=(1.6, 1.2))
            m.block(x, -24.7, 14.5, 1.1, 0.2, 1.1, a.glass)
        for (x, y) in ((-9.5, -49.0), (21.0, -49.0), (7.0, -44.3)):
            m.block(x, y, 7.7, 2.2, 1.6, 1.5, a.trim, top=(1.3, 0.9))

    # ---- twin Baroque helmeted corner towers -------------------------------
    if lod < 2:
        for tx, ty in TOWERS:
            _tower(m, a, lod, tx, ty)
    else:
        for tx, ty in TOWERS:
            m.block(tx, ty, BASE, 9.0, 9.0, 24.15 - BASE, a.wall)
            _helmet(m, tx, ty, 25.0, a, lod, apex=31.4)


if __name__ == "__main__":
    export("wilanow-palace", SIZE, build, grade=(0, -30))
