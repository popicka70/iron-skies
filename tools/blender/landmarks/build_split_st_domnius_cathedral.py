"""Cathedral of Saint Domnius (Diocletian's Mausoleum & Bell Tower), Split — mid-1944 state (spec 0010, yugoslavia-nw-1944).

305 AD octagonal Roman Imperial Mausoleum of Emperor Diocletian (converted to
a Christian cathedral in the 7th century), surrounded by a 24-column Corinthian
peristyle on a raised limestone podium and crowned by a low terracotta-tiled
octagonal roof, joined on the east by the 17th-century choir and on the west by
the iconic 57 m Romanesque-Gothic Bell Tower of St Domnius (13th-16th c.,
reconstructed 1890-1908 with open double-arched loggia galleries and an octagonal
belfry + stone pyramidal spire).

Mid-1944 state: standing intact at the heart of Diocletian's Palace (plain
weathered Dalmatian limestone exterior, no occupation flags or banners).

Wave 33A model-only polish (no placement changes): the octagonal podium gains
stepped Roman stylobate courses; the peristyle carries 24 fluted Corinthian
columns with bases, volute capitals, dentilled architrave/frieze and a projecting
cornice; the cella drum gets eight deeply recessed arched niches framed in stone;
the terracotta roof is laid in five tiled courses with hip ridges; the bell tower
is articulated as six open-arch Romanesque-Gothic stages with paired colonnettes
and lancets, balustraded setbacks, an octagonal belfry and a ribbed pyramidal
spire with ball/cross apex; the east choir gains stepped buttresses, traceried
pointed windows and a coursed tiled roof. The podium skirt reaches -8.0 m.

OSM anchor: way/272588434 in croatia-261204.osm.pbf (762.3 m2, oriented envelope
45.632 x 26.404 m, long edge bearing 99.7625 deg; +X ESE toward the 17th-c. east
choir, -X WNW toward the 57 m Bell Tower facing the Peristyle).
Height source: europe-30m-tiles-1944 (centre 13.55 m MSL, ring 12.88..14.29 m,
1.41 m span). Deep -8.0 m limestone footings; Grade at the west bell-tower portal.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (45.632, 26.404)
BASE = -8.0

# Octagonal podium ring (OSM vertices projected to the Mausoleum frame)
OCT_PODIUM = [
    (-11.90, -5.85), (-4.13, -13.20), (5.95, -13.20), (13.85, -4.75),
    (13.85, 4.40), (6.35, 12.95), (-4.22, 13.20), (-11.90, 5.80),
]


def _box(m, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _quad_prism(m, quad, cx, cy, n0, n1, nx, ny, tx, ty, mat):
    """Extrude a (tangent, z) quad from normal offset n0 to n1 on a planar face."""
    lo = [(cx + tx * u + nx * n0, cy + ty * u + ny * n0, z) for u, z in quad]
    hi = [(cx + tx * u + nx * n1, cy + ty * u + ny * n1, z) for u, z in quad]
    m.add([*lo, *hi], [tuple(reversed(range(4))), tuple(range(4, 8)),
                       *((i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4))], mat)


def _arch_opening(m, cx: float, cy: float, z0: float, w: float, h: float,
                  nx: float, ny: float, mat_void, lod: int, *, off=0.08):
    tx, ty = -ny, nx
    hw = w * 0.5
    r = hw
    spring = z0 + max(0.2, h - r)
    n = (8, 5, 3)[lod]
    pts = [
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring),
    ]
    for i in range(1, n):
        a = i * math.pi / n
        pts.append((cx + tx * r * math.cos(a) + nx * off,
                    cy + ty * r * math.cos(a) + ny * off,
                    spring + r * math.sin(a)))
    pts.append((cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring))
    m.add(pts, [tuple(range(len(pts)))], mat_void)


def _arch_frame(m, cx, cy, z0, w, h, nx, ny, mat, lod, *, off=0.16, t=0.32):
    """Projecting stone surround around a Roman arch, all faces orientation-correct."""
    tx, ty = -ny, nx
    hw = w * 0.5
    r = hw
    spring = z0 + max(0.2, h - r)
    # jambs and sill
    for u0, u1 in ((-hw - t, -hw), (hw, hw + t)):
        _quad_prism(m, [(u0, z0), (u1, z0), (u1, spring), (u0, spring)],
                    cx, cy, off, off + t * 0.55, nx, ny, tx, ty, mat)
    _quad_prism(m, [(-hw - t, z0 - t), (hw + t, z0 - t),
                    (hw + t, z0), (-hw - t, z0)],
                cx, cy, off, off + t * 0.55, nx, ny, tx, ty, mat)
    # archivolt segments
    n = (6, 4, 2)[lod]
    for i in range(n):
        a0 = math.pi * i / n
        a1 = math.pi * (i + 1) / n
        quad = [
            (r * math.cos(a0), spring + r * math.sin(a0)),
            ((r + t) * math.cos(a0), spring + (r + t) * math.sin(a0)),
            ((r + t) * math.cos(a1), spring + (r + t) * math.sin(a1)),
            (r * math.cos(a1), spring + r * math.sin(a1)),
        ]
        _quad_prism(m, quad, cx, cy, off, off + t * 0.55, nx, ny, tx, ty, mat)
    # keystone
    if lod == 0:
        _quad_prism(m, [(-0.24, spring + r - 0.10), (0.24, spring + r - 0.10),
                        (0.30, spring + r + t * 0.9), (-0.30, spring + r + t * 0.9)],
                    cx, cy, off, off + t * 0.75, nx, ny, tx, ty, mat)


def _pointed_opening(m, cx, cy, z0, w, h, nx, ny, mat_void, lod, *, off=0.06):
    """Pointed Gothic lancet recess (equilateral arch) on a planar face."""
    tx, ty = -ny, nx
    hw = w * 0.5
    r = 2.0 * hw
    spring = z0 + max(0.2, h - 0.62 * w)
    n = (7, 4, 3)[lod]
    pts = [(cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring)]
    for i in range(1, n):
        a = (math.pi / 3.0) * i / n
        pts.append((cx + (tx * (-hw + r * math.cos(a))) + nx * off,
                    cy + (ty * (-hw + r * math.cos(a))) + ny * off,
                    spring + r * math.sin(a)))
    for i in range(n - 1, -1, -1):
        a = (math.pi / 3.0) * i / n
        pts.append((cx + (tx * (hw - r * math.cos(a))) + nx * off,
                    cy + (ty * (hw - r * math.cos(a))) + ny * off,
                    spring + r * math.sin(a)))
    pts.append((cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring))
    m.add(pts, [tuple(range(len(pts)))], mat_void)


def _pointed_frame(m, cx, cy, z0, w, h, nx, ny, mat, lod, *, off=0.12, t=0.26):
    tx, ty = -ny, nx
    hw = w * 0.5
    r = 2.0 * hw
    spring = z0 + max(0.2, h - 0.62 * w)
    for u0, u1 in ((-hw - t, -hw), (hw, hw + t)):
        _quad_prism(m, [(u0, z0 - t), (u1, z0 - t), (u1, spring), (u0, spring)],
                    cx, cy, off, off + t * 0.5, nx, ny, tx, ty, mat)
    n = (7, 4, 3)[lod]
    for side in (-1, 1):
        for i in range(n):
            a0 = (math.pi / 3.0) * i / n
            a1 = (math.pi / 3.0) * (i + 1) / n
            if side < 0:
                p0 = (-hw + r * math.cos(a0), spring + r * math.sin(a0))
                p1 = (-hw + r * math.cos(a1), spring + r * math.sin(a1))
            else:
                p0 = (hw - r * math.cos(a0), spring + r * math.sin(a0))
                p1 = (hw - r * math.cos(a1), spring + r * math.sin(a1))
            quad = [(p0[0], p0[1]),
                    ((p0[0] * (1 + t / max(hw, 1e-3))), p0[1] + t * 0.5),
                    ((p1[0] * (1 + t / max(hw, 1e-3))), p1[1] + t * 0.5),
                    (p1[0], p1[1])]
            _quad_prism(m, quad, cx, cy, off, off + t * 0.5, nx, ny, tx, ty, mat)
    # central mullion + tracery transom (LOD0/1)
    if lod < 2:
        _quad_prism(m, [(-0.10, z0), (0.10, z0), (0.10, spring + 0.55), (-0.10, spring + 0.55)],
                    cx, cy, off, off + t * 0.5, nx, ny, tx, ty, mat)
        _quad_prism(m, [(-hw * 0.7, spring + 0.25), (hw * 0.7, spring + 0.25),
                        (hw * 0.7, spring + 0.38), (-hw * 0.7, spring + 0.38)],
                    cx, cy, off, off + t * 0.5, nx, ny, tx, ty, mat)
        # cusped oculus in the head
        n_o = 8
        oy = spring + 0.78
        pts = [(tx * 0.30 * math.cos(math.tau * i / n_o) + nx * (off + 0.05),
                ty * 0.30 * math.cos(math.tau * i / n_o) + ny * (off + 0.05),
                oy + 0.30 * math.sin(math.tau * i / n_o)) for i in range(n_o)]
        m.add([(cx + a, cy + b, c) for a, b, c in pts], [tuple(range(n_o))], mat)


def _fluted_column(m, px, py, z0, z1, r, stone, trim, lod, *, flutes=0, sides=8):
    """Corinthian column: moulded base, fluted tapering shaft, volute capital."""
    # Attic base
    section(m, px, py, [(z0, 1.34 * r), (z0 + 0.26 * r, 1.46 * r),
                        (z0 + 0.44 * r, 1.28 * r), (z0 + 0.60 * r, 1.04 * r)],
            trim, max(6, sides - 2))
    # Shaft
    section(m, px, py, [(z0 + 0.60 * r, 0.98 * r), (z0 + 1.10 * r, 0.90 * r),
                        (z1 - 0.85 * r, 0.76 * r), (z1 - 0.32 * r, 0.88 * r)],
            stone, sides)
    if lod == 0 and flutes:
        # shallow flute ribs around the shaft
        for k in range(flutes):
            a = math.tau * k / flutes
            ca, sa = math.cos(a), math.sin(a)
            m.beam((px + 0.91 * r * ca, py + 0.91 * r * sa, z0 + 1.15 * r),
                   (px + 0.79 * r * ca, py + 0.79 * r * sa, z1 - 0.90 * r),
                   0.09 * r, stone, depth=0.10 * r, sides=4)
    # Corinthian capital: bell, volutes and abacus
    section(m, px, py, [(z1 - 0.34 * r, 0.90 * r), (z1 - 0.16 * r, 1.18 * r),
                        (z1, 1.12 * r)], trim, max(6, sides - 2))
    m.block(px, py, z1, 2.32 * r, 2.32 * r, 0.24 * r, trim)
    if lod == 0 and flutes:
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(px + sx * 1.02 * r, py + sy * 1.02 * r,
                        z1 - 0.10 * r, 0.36 * r, 0.36 * r, 0.36 * r, trim)


def _colonnettes(m, px, py, z0, z1, r, stone, trim, lod):
    """Slender paired gallery colonnette: square shaft, base and capital."""
    m.block(px, py, z0, 2.1 * r, 2.1 * r, 0.30 * r, trim)
    m.block(px, py, z0 + 0.28 * r, 1.85 * r, 1.85 * r, z1 - z0 - 0.75 * r, stone)
    m.block(px, py, z1 - 0.45 * r, 2.35 * r, 2.35 * r, 0.45 * r, trim)


def _oct_ring(m, pts, z0, z1, scale, mat, cx=0.95, cy=0.0):
    ring = [(cx + (x - cx) * scale, cy + (y - cy) * scale) for x, y in pts]
    m.prism([(x, y, z0) for x, y in ring], [(x, y, z1) for x, y in ring], mat)


def _tiled_oct_roof(m, cx, cy, z0, z1, r0, roof, trim, lod, *, courses=5, sides=8):
    n = (courses, max(2, courses - 2), 2)[lod]
    for k in range(n):
        t0, t1 = k / n, (k + 1) / n
        ra = max(0.30, r0 * (1.0 - 0.82 * t0))
        rb = max(0.22, r0 * (1.0 - 0.82 * t1))
        za = z0 + (z1 - z0) * t0
        zb = z0 + (z1 - z0) * t1
        section(m, cx, cy, [(za, ra * 1.035), (za + 0.16, ra * 1.045), (zb, rb)],
                roof, sides, math.pi / 8)
        # eaves lip of each tile course
        section(m, cx, cy, [(za - 0.05, ra * 1.10), (za + 0.16, ra * 1.10),
                            (za + 0.26, ra * 1.035)], trim, sides, math.pi / 8)
    # hip ridges running to the apex
    for k in range(sides):
        a = math.pi / 8 + math.tau * k / sides
        m.beam((cx + r0 * 0.97 * math.cos(a), cy + r0 * 0.97 * math.sin(a), z0 + 0.10),
               (cx + 0.30 * math.cos(a), cy + 0.30 * math.sin(a), z1),
               0.20, trim, depth=0.24, sides=5)


def _balustrade(m, a, b, z, h, mat, lod, *, spacing=1.15):
    ax, ay = a
    bx, by = b
    length = math.hypot(bx - ax, by - ay)
    n = max(2, int(length / spacing))
    tx, ty = (bx - ax) / length, (by - ay) / length
    nx, ny = -ty, tx
    # top and bottom rails
    m.beam((ax, ay, z + h - 0.16), (bx, by, z + h - 0.16), 0.22, mat, depth=0.30)
    m.beam((ax, ay, z + 0.10), (bx, by, z + 0.10), 0.18, mat, depth=0.26)
    if lod < 2:
        for i in range(n):
            t = (i + 0.5) / n
            px = ax + (bx - ax) * t
            py = ay + (by - ay) * t
            m.block(px, py, z + 0.14, 0.20, 0.20, h - 0.34, mat)


def _build_bell_tower(m, mats, lod: int):
    """57.0 m Romanesque-Gothic Bell Tower of St Domnius (x = -22.8..-11.9, y = -5.85..+5.80)."""
    cx, cy = -17.35, -0.05
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    void = mats["void"]
    gold = mats["gold"]

    # 1. Ground vaulted Romanesque portico stage
    _box(m, -22.80, -11.90, -5.85, 5.75, BASE, 1.2, plinth)
    _box(m, -22.80, -11.90, -5.85, 5.75, 1.2, 11.5, stone)
    _box(m, -23.00, -11.70, -6.05, 5.95, 11.2, 12.1, trim)
    # plinth and string courses (flush, no footprint growth)
    for z0, z1 in ((0.0, 0.5), (5.5, 6.0), (10.9, 11.2)):
        _box(m, -22.82, -11.88, -5.87, 5.77, z0, z1, trim)
    if lod < 2:
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            px = cx + nx * (5.45 if nx else 0.0)
            py = cy + ny * (5.80 if ny else 0.0)
            _arch_opening(m, px, py, 1.5, 4.2, 7.6, nx, ny, void, lod)
            _arch_frame(m, px, py, 1.5, 4.2, 7.6, nx, ny, trim, lod, off=0.10, t=0.30)
            # paired corner colonnettes flanking the portal
            tx, ty = -ny, nx
            for s in (-1, 1):
                px2 = px + tx * s * 2.65 + nx * 0.30
                py2 = py + ty * s * 2.65 + ny * 0.30
                _fluted_column(m, px2, py2, 1.2, 10.9, 0.30, stone, trim, lod,
                               flutes=4 if lod == 0 else 0, sides=6)

    # 2. Six open-arch Romanesque-Gothic loggia stages (12.1 .. 44.6 m)
    stages = [
        (12.1, 17.5, 5.05),
        (17.5, 22.9, 4.90),
        (22.9, 28.3, 4.75),
        (28.3, 33.7, 4.60),
        (33.7, 39.1, 4.45),
        (39.1, 44.6, 4.30),
    ]
    for si, (z0, z1, hw) in enumerate(stages):
        if lod == 2:
            _box(m, cx - hw, cx + hw, cy - hw, cy + hw, z0, z1, stone)
            _box(m, cx - hw - 0.30, cx + hw + 0.30, cy - hw - 0.30, cy + hw + 0.30,
                 z1 - 0.60, z1 + 0.10, trim)
            continue
        # recessed shadowed gallery core
        _box(m, cx - hw * 0.74, cx + hw * 0.74, cy - hw * 0.74, cy + hw * 0.74,
             z0, z1, void)
        pw = 1.10 - si * 0.03
        for sx in (-1, 1):
            for sy in (-1, 1):
                _box(m, cx + sx * (hw - pw * 0.5) - pw * 0.5,
                     cx + sx * (hw - pw * 0.5) + pw * 0.5,
                     cy + sy * (hw - pw * 0.5) - pw * 0.5,
                     cy + sy * (hw - pw * 0.5) + pw * 0.5,
                     z0, z1, stone)
        # each face gets paired lancets between slender colonnettes
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            tx, ty = -ny, nx
            px = cx + nx * (hw - 0.10)
            py = cy + ny * (hw - 0.10)
            for s in (-1, 1):
                o = 1.65
                ox = px + tx * s * o
                oy = py + ty * s * o
                _arch_opening(m, ox, oy, z0 + 0.55, 1.72, z1 - z0 - 1.35,
                              nx, ny, void, lod, off=0.10)
                _arch_frame(m, ox, oy, z0 + 0.55, 1.72, z1 - z0 - 1.35,
                            nx, ny, trim, lod, off=0.14, t=0.18)
            # central and corner colonnettes
            for s in (-1, 1):
                ox = px + tx * s * 2.55
                oy = py + ty * s * 2.55
                _colonnettes(m, ox, oy, z0 + 0.20, z1 - 0.50, 0.32, stone, trim, lod)
        # spandrel band, corbelled cornice and balustraded setback
        _box(m, cx - hw, cx + hw, cy - hw, cy + hw, z1 - 1.15, z1 - 0.55, stone)
        _box(m, cx - hw - 0.34, cx + hw + 0.34, cy - hw - 0.34, cy + hw + 0.34,
             z1 - 0.55, z1 + 0.18, trim)
        if lod == 0:
            _balustrade(m, (cx - hw - 0.20, cy - hw - 0.20), (cx + hw + 0.20, cy - hw - 0.20),
                        z1 + 0.18, 0.78, trim, lod)
            _balustrade(m, (cx - hw - 0.20, cy + hw + 0.20), (cx + hw + 0.20, cy + hw + 0.20),
                        z1 + 0.18, 0.78, trim, lod)
            _balustrade(m, (cx - hw - 0.20, cy - hw - 0.20), (cx - hw - 0.20, cy + hw + 0.20),
                        z1 + 0.18, 0.78, trim, lod)
            _balustrade(m, (cx + hw + 0.20, cy - hw - 0.20), (cx + hw + 0.20, cy + hw + 0.20),
                        z1 + 0.18, 0.78, trim, lod)
        if lod == 0:
            for sx in (-1, 1):
                for sy in (-1, 1):
                    section(m, cx + sx * (hw + 0.10), cy + sy * (hw + 0.10),
                            [(z1 + 0.10, 0.30), (z1 + 0.95, 0.22), (z1 + 1.55, 0.05)],
                            trim, 4, math.pi / 4)

    # 3. Octagonal upper belfry lantern stage (44.6 .. 50.0 m)
    section(m, cx, cy, [(44.6, 3.78), (49.35, 3.60), (50.0, 4.00)], stone, 8, math.pi / 8)
    _balustrade(m, (cx - 4.05, cy - 4.05), (cx + 4.05, cy - 4.05), 49.55, 0.55, trim, lod, spacing=0.72) if lod == 0 else None
    if lod < 2:
        for k in range(8):
            a = k * math.tau / 8
            ca, sa = math.cos(a), math.sin(a)
            _arch_opening(m, cx + 3.42 * ca, cy + 3.42 * sa, 45.2, 1.55, 4.2,
                          ca, sa, void, lod, off=0.08)
            _arch_frame(m, cx + 3.42 * ca, cy + 3.42 * sa, 45.2, 1.55, 4.2,
                        ca, sa, trim, lod, off=0.10, t=0.22)
            # paired corner colonnettes
            tx, ty = -sa, ca
            for s in (-1, 1):
                _colonnettes(m, cx + 3.68 * ca + tx * s * 0.82,
                             cy + 3.68 * sa + ty * s * 0.82,
                             44.7, 49.25, 0.26, stone, trim, lod)

    # 4. Steep octagonal Dalmatian limestone pyramidal spire, ribs, ball & cross
    section(m, cx, cy, [(50.0, 3.78), (55.2, 0.42), (55.9, 0.16)], trim, 8, math.pi / 8)
    for k in range(8):
        a = math.pi / 8 + math.tau * k / 8
        m.beam((cx + 3.75 * math.cos(a), cy + 3.75 * math.sin(a), 50.1),
               (cx + 0.18 * math.cos(a), cy + 0.18 * math.sin(a), 55.9),
               0.16, trim, depth=0.18, sides=4)
    # ball finial and cross
    section(m, cx, cy, [(55.55, 0.46), (55.92, 0.50), (56.20, 0.16)], gold, 10, math.pi / 10)
    m.beam((cx, cy, 56.10), (cx, cy, 57.0), 0.14, gold, sides=4)
    m.beam((cx - 0.52, cy, 56.55), (cx + 0.52, cy, 56.55), 0.12, gold, sides=4)


def _build_mausoleum_and_choir(m, mats, lod: int):
    """305 AD Octagonal Mausoleum of Diocletian + Corinthian Peristyle + 17th-c. East Choir."""
    cx, cy = 0.95, 0.0
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    col_mat = mats["col"]
    void = mats["void"]

    # 1. Raised octagonal Roman podium with stepped stylobate courses (BASE .. 3.2 m)
    _oct_ring(m, OCT_PODIUM, BASE, -6.2, 1.0, plinth, cx, cy)
    _oct_ring(m, OCT_PODIUM, -6.2, -5.8, 1.020, trim, cx, cy)
    _oct_ring(m, OCT_PODIUM, -5.8, -4.4, 1.0, plinth, cx, cy)
    _oct_ring(m, OCT_PODIUM, -4.4, -4.0, 1.020, trim, cx, cy)
    _oct_ring(m, OCT_PODIUM, -4.0, 1.0, 1.0, plinth, cx, cy)
    _oct_ring(m, OCT_PODIUM, 1.0, 1.45, 1.012, trim, cx, cy)
    _oct_ring(m, OCT_PODIUM, 1.45, 2.55, 1.0, plinth, cx, cy)
    _oct_ring(m, OCT_PODIUM, 2.55, 2.95, 1.010, trim, cx, cy)
    _oct_ring(m, OCT_PODIUM, 2.95, 3.2, 1.0, plinth, cx, cy)
    # peristyle stylobate (raised two-step ring inside the podium)
    _oct_ring(m, OCT_PODIUM, 3.2, 3.75, 0.905, trim, cx, cy)
    _oct_ring(m, OCT_PODIUM, 3.75, 4.15, 0.885, plinth, cx, cy)

    # 2. Inner octagonal Roman mausoleum cella drum (radius 9.8 m, z = 3.2..21.2 m)
    section(m, cx, cy, [(3.2, 9.85), (4.0, 9.95), (20.6, 9.65), (21.2, 10.25)],
            stone, 8, math.pi / 8)
    # corner pilaster strips
    for k in range(8):
        a = math.pi / 8 + math.tau * k / 8
        px, py = cx + 9.95 * math.cos(a), cy + 9.95 * math.sin(a)
        section(m, px, py, [(3.9, 0.46), (20.6, 0.40)], trim, 4, a)
    # eight deeply recessed Roman arched wall niches
    if lod < 2:
        ap = 9.82 * math.cos(math.pi / 8)
        for k in range(8):
            a = math.tau * k / 8
            nx, ny = math.cos(a), math.sin(a)
            px, py = cx + nx * (ap + 0.02), cy + ny * (ap + 0.02)
            _arch_opening(m, px, py, 5.2, 2.55, 6.6, nx, ny, void, lod, off=0.06)
            _arch_frame(m, px, py, 5.2, 2.55, 6.6, nx, ny, trim, lod, off=0.08, t=0.26)
            # upper blind oculus
            _arch_opening(m, px, py, 14.6, 1.05, 1.55, nx, ny, void, lod, off=0.06)

    # 3. Surrounding 24-column Corinthian peristyle and entablature
    if lod < 2:
        n_oct = 8
        inner = [(cx + (x - cx) * 0.885, cy + (y - cy) * 0.885) for x, y in OCT_PODIUM]
        for k in range(n_oct):
            p0 = inner[k]
            p1 = inner[(k + 1) % n_oct]
            # architrave, frieze and dentilled cornice ring
            m.beam((p0[0], p0[1], 11.45), (p1[0], p1[1], 11.45), 1.10, trim, depth=1.35, sides=4)
            m.beam((p0[0], p0[1], 11.95), (p1[0], p1[1], 11.95), 0.72, stone, depth=1.05, sides=4)
            m.beam((p0[0], p0[1], 12.45), (p1[0], p1[1], 12.45), 1.42, trim, depth=1.62, sides=4)
            if lod == 0:
                for j in range(7):
                    t = (j + 0.5) / 7
                    qx = p0[0] + (p1[0] - p0[0]) * t
                    qy = p0[1] + (p1[1] - p0[1]) * t
                    m.block(qx, qy, 12.12, 0.30, 0.30, 0.34, trim)
            # 3 fluted Corinthian columns per octagon edge (24 total)
            n_cols = 3
            for j in range(n_cols):
                t = (j + 0.5) / n_cols
                px = p0[0] + (p1[0] - p0[0]) * t
                py = p0[1] + (p1[1] - p0[1]) * t
                _fluted_column(m, px, py, 4.15, 11.45, 0.40, col_mat, trim, lod,
                               flutes=4 if lod == 0 else 0, sides=6)
    else:
        # far LOD: solid peristyle ring with a shadow band
        inner = [(cx + (x - cx) * 0.885, cy + (y - cy) * 0.885) for x, y in OCT_PODIUM]
        m.prism([(x, y, 3.75) for x, y in inner], [(x, y, 12.45) for x, y in inner], stone)

    # 4. Low Roman octagonal terracotta-tiled roof, five courses (z = 21.2..26.2)
    _tiled_oct_roof(m, cx, cy, 21.2, 26.2, 10.45, roof, trim, lod)

    # 5. 17th-century Rectangular East Choir Annex (x = 13.5..22.8, y = -4.75..+4.45)
    _box(m, 13.0, 22.80, -4.75, 4.45, BASE, 1.5, plinth)
    _box(m, 13.0, 22.80, -4.75, 4.45, 1.5, 13.8, stone)
    # plinth, mid string course and corbelled eaves
    for z0, z1, x0, x1, y0, y1 in (
            (0.0, 0.5, 13.02, 22.82, -4.77, 4.47),
            (5.4, 5.9, 13.02, 22.82, -4.77, 4.47),
            (13.1, 13.5, 12.85, 22.95, -4.90, 4.60)):
        _box(m, x0, x1, y0, y1, z0, z1, trim)
    # stepped buttresses with weatherings on both flanks
    if lod < 2:
        for bx in (14.4, 17.5, 20.6):
            for sy in (-1, 1):
                y0, y1 = (4.45, 5.15) if sy > 0 else (-5.15, -4.75)
                _box(m, bx - 0.55, bx + 0.55, y0, y1, BASE, 8.4, stone)
                _box(m, bx - 0.68, bx + 0.68, y0 - 0.10 * sy, y1, 8.4, 9.4, trim)
                _box(m, bx - 0.72, bx + 0.72, y0 - 0.10 * sy, y1, 9.4, 10.5, stone,
                     )
                # sloped weathering cap
                section(m, bx, (y0 + y1) * 0.5,
                        [(10.5, 0.72), (11.4, 0.36), (11.75, 0.10)], trim, 4, math.pi / 4)
    # traceried pointed windows on both flanks
    if lod < 2:
        for wx in (15.6, 18.9, 21.2):
            for sy in (-1, 1):
                py = 4.45 if sy > 0 else -4.75
                _pointed_opening(m, wx, py, 6.4, 1.65, 4.6, 0, sy, void, lod, off=0.05)
                _pointed_frame(m, wx, py, 6.4, 1.65, 4.6, 0, sy, trim, lod, off=0.08, t=0.20)
        # small round oculus above each side portal
        for wx in (16.4, 20.4):
            _arch_opening(m, wx, 4.45, 11.6, 0.9, 1.3, 0, 1, void, lod, off=0.05)
            _arch_opening(m, wx, -4.75, 11.6, 0.9, 1.3, 0, -1, void, lod, off=0.05)
    # coursed pitched terracotta roof, ridge tiles and eaves fascia
    ym = -0.15
    verts = [
        (12.9, -4.95, 13.8), (12.9, 4.65, 13.8), (12.9, ym, 17.6),
        (23.1, -4.95, 13.8), (23.1, 4.65, 13.8), (23.1, ym, 17.6),
    ]
    s = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(s, [(0, 2, 1), (3, 4, 5), (1, 4, 3, 0)], stone)
    m.add_faces(s, [(0, 3, 5, 2), (2, 5, 4, 1)], roof)
    # tile courses following both roof slopes
    n_c = (4, 3, 2)[lod]
    for side in (-1, 1):
        y_eave = -4.95 if side < 0 else 4.65
        for k in range(n_c):
            t0, t1 = k / n_c, (k + 1) / n_c
            y0 = y_eave + (ym - y_eave) * t0
            y1 = y_eave + (ym - y_eave) * t1
            z0 = 13.8 + (17.6 - 13.8) * t0
            z1 = 13.8 + (17.6 - 13.8) * t1
            m.prism([(12.92, y0, z0 + 0.02), (23.08, y0, z0 + 0.02),
                     (23.08, y0 + 0.10 * side, z0 + 0.02), (12.92, y0 + 0.10 * side, z0 + 0.02)],
                    [(12.92, y1, z1 + 0.02), (23.08, y1, z1 + 0.02),
                     (23.08, y1, z1 + 0.02), (12.92, y1, z1 + 0.02)], roof)
    # ridge tiles
    m.beam((12.9, ym, 17.62), (23.1, ym, 17.62), 0.30, trim, depth=0.36, sides=6)
    # eaves fascia
    m.beam((12.9, -4.98, 13.72), (23.1, -4.98, 13.72), 0.28, trim, depth=0.30)
    m.beam((12.9, 4.68, 13.72), (23.1, 4.68, 13.72), 0.28, trim, depth=0.30)


def build(m, lod: int):
    mats = {
        # Weathered Dalmatian Brač limestone (calibrated against Adriatic noon glare)
        "stone": material("SplitLimestone", (0.37, 0.335, 0.275), 0.86),
        "trim": material("SplitLimestoneTrim", (0.43, 0.395, 0.33), 0.84),
        "plinth": material("SplitRomanPodium", (0.25, 0.23, 0.19), 0.92),
        # Egyptian granite/porphyry columns of Diocletian's peristyle
        "col": material("SplitPeristyleGranite", (0.38, 0.33, 0.29), 0.72),
        # Adriatic terracotta roof tiles
        "roof": material("SplitTerracotta", (0.46, 0.22, 0.12), 0.80),
        "void": material("SplitShadowVoid", (0.035, 0.035, 0.045), 0.86, double_sided=True),
        "gold": material("SplitGiltCross", (0.66, 0.52, 0.18), 0.32, metallic=0.80),
    }
    _build_bell_tower(m, mats, lod)
    _build_mausoleum_and_choir(m, mats, lod)


if __name__ == "__main__":
    export("split-st-domnius-cathedral", SIZE, build, grade=(-22.5, 0.0))
