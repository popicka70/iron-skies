"""Peleș Castle, Sinaia — June 1944 (spec 0010, balkans-romania-1944).

The pinned Romania extract maps the castle as way/1454368027 (building=yes,
historic=castle, castle_type=palace, Q917702): 2,780 m2, oriented envelope
113.11 x 60.75 m at 74.8241 deg, with 25 `building:part` outlines inside
(podium 8.2 m, terraces 4-5.5 m, ranges 16-20 m, tower base 21 m).  Johannes
Schultz, Carol Benesch and Karel Liman built the Neo-Renaissance castle
1873-1914 for King Carol I; the main central tower is 66 m high and the floor
plan is 3,200 m2 over 170 rooms (en.wikipedia "Peleș Castle"; the 66 m tower is
also in the R17 region row).  June 1944: standing and intact; the royal family's
departure in 1947, nationalisation and the 1975-90 closure are later and no
source records war damage to the building.

The castle sits on a terraced Carpathian slope: GLO-90 samples 904-955 m around
it (922.6 m at the OSM centre), a 45 m fall from the hill behind (-X) to the
valley in front (+X).  The model therefore carries a deep 23 m terrace/basement
mass so the east retaining wall reaches the valley ground while the west side
is cut into the hill, and the castle floor sits 8 m above the model's grade
datum.  This is the authoring compromise for a 90 m DEM that cannot cut a
terrace: from the valley the castle reads on its retaining terrace; the uphill
side is buried in the hill as the real building is.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 74.8241 deg (downhill, out of the main façade).  The ranges follow
the mapped building:part rectangles, the great tower rises over its 12.6 x 11.8
m base, and the long east terrace (the mapped strip at y -14..-10) runs to the
east balustrade.

Wave 33A model-only polish (no placement changes): the −15 m terrace gains
coursed ashlar retaining bands, the lower storeys get rusticated courses and a
carved arcaded entrance loggia, the upper stucco walls carry dark Fachwerk
half-timbering with diagonal braces, overhanging Swiss-chalet eaves and
stepped/peaked slate dormers, the 66 m Clock Tower is rebuilt as an octagonal
slender shaft with clock dials, a gallery balcony and corner pepper-pot turrets,
the inner courtyard gains an arcaded gallery, and the garden terraces get
turned balustrades and urns.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_peles_castle.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (113.106, 60.75)
BASE = -15.0
FLOOR = 8.0

RING = [
    (-54.4, -30.4), (-44.8, -30.4), (-44.8, -20.1), (-42.2, -20.1),
    (-42.2, -15.3), (-28.9, -15.2), (-23.0, -15.1), (-22.8, -26.0),
    (-24.5, -26.0), (-24.5, -30.4), (-23.8, -30.4), (-22.7, -30.4),
    (-21.4, -30.4), (12.6, -30.4), (15.4, -30.4), (17.9, -30.4),
    (23.2, -30.4), (23.2, -13.6), (56.5, -13.7), (56.6, -9.8),
    (23.3, -9.7), (23.3, 0.6), (22.4, 1.6), (21.0, 1.6), (16.9, 1.6),
    (16.9, 2.6), (16.9, 7.8), (16.9, 8.5), (16.9, 10.5), (16.9, 12.8),
    (17.0, 16.4), (17.0, 21.6), (17.0, 30.3), (-1.5, 30.4),
    (-1.6, 13.1), (-1.6, 8.8), (-5.3, 8.9), (-9.3, 8.9), (-9.3, 5.6),
    (-21.7, 5.7), (-21.7, 1.9), (-28.9, 2.0), (-28.9, -3.0),
    (-39.5, -3.1), (-50.1, -3.2), (-50.0, -15.3), (-54.4, -15.3),
    (-56.5, -15.3), (-56.6, -20.1), (-54.4, -20.1),
]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _quad_prism(m, quad, cx, cy, n0, n1, nx, ny, tx, ty, mat):
    lo = [(cx + tx * u + nx * n0, cy + ty * u + ny * n0, z) for u, z in quad]
    hi = [(cx + tx * u + nx * n1, cy + ty * u + ny * n1, z) for u, z in quad]
    m.add([*lo, *hi], [tuple(reversed(range(4))), tuple(range(4, 8)),
                       *((i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4))], mat)


def _face_box(m, cx, cy, u0, u1, z0, z1, nx, ny, tx, ty, mat, *, n0=0.0, n1=0.28):
    _quad_prism(m, [(u0, z0), (u1, z0), (u1, z1), (u0, z1)],
                cx, cy, n0, n1, nx, ny, tx, ty, mat)


def _arch_opening(m, cx, cy, z0, w, h, nx, ny, mat_void, lod, *, off=0.06):
    tx, ty = -ny, nx
    hw = w * 0.5
    r = hw
    spring = z0 + max(0.2, h - r)
    n = (7, 4, 3)[lod]
    pts = [(cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
           (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring)]
    for i in range(1, n):
        a = i * math.pi / n
        pts.append((cx + tx * r * math.cos(a) + nx * off,
                    cy + ty * r * math.cos(a) + ny * off,
                    spring + r * math.sin(a)))
    pts.append((cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring))
    m.add(pts, [tuple(range(len(pts)))], mat_void)


def _arch_frame(m, cx, cy, z0, w, h, nx, ny, mat, lod, *, off=0.10, t=0.22):
    tx, ty = -ny, nx
    hw = w * 0.5
    r = hw
    spring = z0 + max(0.2, h - r)
    for u0, u1 in ((-hw - t, -hw), (hw, hw + t)):
        _quad_prism(m, [(u0, z0 - t), (u1, z0 - t), (u1, spring), (u0, spring)],
                    cx, cy, off, off + t * 0.55, nx, ny, tx, ty, mat)
    n = (7, 4, 3)[lod]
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


def _half_timber(m, a, b, z0, z1, nx, ny, mat, lod, *, spacing=1.75, diagonal=True):
    """Dark Fachwerk band on a planar wall face (a..b is the tangent run)."""
    ax, ay = a
    bx, by = b
    length = math.hypot(bx - ax, by - ay)
    if length < 0.4:
        return
    tx, ty = (bx - ax) / length, (by - ay) / length
    # horizontal rails
    for z in (z0, z1 - 0.22):
        _face_box(m, ax, ay, 0.0, length, z, z + 0.22, nx, ny, tx, ty, mat,
                  n0=0.0, n1=0.20)
    n = max(2, int(length / spacing) + 1)
    for i in range(n):
        u = length * i / (n - 1)
        _face_box(m, ax, ay, u - 0.09, u + 0.09, z0, z1, nx, ny, tx, ty, mat,
                  n0=0.0, n1=0.18)
    if lod == 0 and diagonal:
        for i in range(0, n - 1, 2):
            u0 = length * i / (n - 1)
            u1 = length * (i + 1) / (n - 1)
            p0 = (ax + tx * (u0 + 0.12) + nx * 0.10, ay + ty * (u0 + 0.12) + ny * 0.10, z0 + 0.26)
            p1 = (ax + tx * (u1 - 0.12) + nx * 0.10, ay + ty * (u1 - 0.12) + ny * 0.10, z1 - 0.46)
            m.beam(p0, p1, 0.13, mat, depth=0.18)


def _arcade(m, a, b, z_floor, z_spring, nx, ny, n, void, trim, stone, lod):
    """Open arcaded loggia: piers, arches, spandrel band and a floor slab."""
    ax, ay = a
    bx, by = b
    length = math.hypot(bx - ax, by - ay)
    tx, ty = (bx - ax) / length, (by - ay) / length
    bay = length / n
    z_arch = z_spring + bay * 0.42
    for i in range(n + 1):
        u = bay * i
        px = ax + tx * u
        py = ay + ty * u
        _face_box(m, px, py, -0.30, 0.30, z_floor, z_arch + 0.12, nx, ny, tx, ty,
                  stone, n0=0.0, n1=0.55)
        m.block(px, py, z_floor, 0.72, 0.72, 0.45, trim)
    for i in range(n):
        u = bay * (i + 0.5)
        px = ax + tx * u + nx * 0.16
        py = ay + ty * u + ny * 0.16
        _arch_opening(m, px, py, z_floor + 0.35, bay * 0.72, z_arch - z_floor - 0.10,
                      nx, ny, void, lod, off=0.0)
        _arch_frame(m, px, py, z_floor + 0.35, bay * 0.72, z_arch - z_floor - 0.10,
                    nx, ny, trim, lod, off=0.02, t=0.18)
    # gallery floor / spandrel band
    _face_box(m, ax, ay, -0.20, length + 0.20, z_arch + 0.12, z_arch + 0.62,
              nx, ny, tx, ty, trim, n0=0.0, n1=0.80)


def _dormer(m, px, py, z, w, d, rise, wall, roof, lod, nx, ny):
    """Stepped/peaked dormer rooted in a steep roof slope.

    w runs along the wall tangent, d is the depth along the outward normal.
    """
    tx, ty = -ny, nx
    _quad_prism(m, [(-w * 0.5, z), (w * 0.5, z),
                    (w * 0.5, z + 1.55), (-w * 0.5, z + 1.55)],
                px, py, -d * 0.62, d * 0.38, nx, ny, tx, ty, wall)
    # stepped cheek walls
    _quad_prism(m, [(-w * 0.5 - 0.18, z + 1.35), (w * 0.5 + 0.18, z + 1.35),
                    (w * 0.5 + 0.18, z + 1.70), (-w * 0.5 - 0.18, z + 1.70)],
                px, py, -d * 0.70, d * 0.46, nx, ny, tx, ty, wall)
    # peaked little slate cap with ridge running along the normal
    zr = z + 1.70
    u0, u1 = -w * 0.5 - 0.24, w * 0.5 + 0.24
    n0, n1 = -d * 0.70, d * 0.46
    verts = [
        (px + tx * u0 + nx * n0, py + ty * u0 + ny * n0, zr),
        (px + tx * u1 + nx * n0, py + ty * u1 + ny * n0, zr),
        (px + tx * u1 + nx * n1, py + ty * u1 + ny * n1, zr),
        (px + tx * u0 + nx * n1, py + ty * u0 + ny * n1, zr),
        (px + nx * n0, py + ny * n0, zr + rise),
        (px + nx * n1, py + ny * n1, zr + rise),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], roof)


def _hip_roof(m, x0, y0, x1, y1, z, rise, mat, *, inset=0.35):
    w, l = x1 - x0, y1 - y0
    if l >= w:
        r0 = (x0 + w / 2, y0 + l * inset, z + rise)
        r1 = (x0 + w / 2, y1 - l * inset, z + rise)
    else:
        r0 = (x0 + w * inset, y0 + l / 2, z + rise)
        r1 = (x1 - w * inset, y0 + l / 2, z + rise)
    base = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    m.add([*base, r0, r1],
          [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5)], mat)


def _eaves(m, x0, y0, x1, y1, z, mat, dark, lod, *, over=0.55):
    """Overhanging Swiss-chalet roof fascia and brackets around a roof base."""
    _box(m, x0 - over, x1 + over, y0 - over, y1 + over, z - 0.26, z, dark)
    if lod == 0:
        for x in (x0, (x0 + x1) * 0.5, x1):
            for sy in (-1, 1):
                m.block(x, (y0 if sy < 0 else y1), z - 0.95, 0.38, 0.38, 0.75, dark)
        for y in (y0, (y0 + y1) * 0.5, y1):
            for sx in (-1, 1):
                m.block((x0 if sx < 0 else x1), y, z - 0.95, 0.38, 0.38, 0.75, dark)


def _block(m, x0, y0, x1, y1, z, h, mat, roof, rise, lod, *, dormers=0,
          dormer_n=(0, 1), half_timber=0.0, eaves=True, dark=None):
    m.block((x0 + x1) / 2, (y0 + y1) / 2, z, x1 - x0, y1 - y0, h, mat)
    # ashlar string courses
    if lod < 2:
        for dz in (1.0, 5.2):
            _box(m, x0 - 0.04, x1 + 0.04, y0 - 0.04, y1 + 0.04,
                 z + dz, z + dz + 0.35, mat)
    _hip_roof(m, x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, z + h, rise, roof)
    if eaves and dark is not None:
        _eaves(m, x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, z + h, roof, dark, lod)
    if half_timber > 0 and lod < 2:
        zb = z + h - half_timber
        # outward faces of the block
        _half_timber(m, (x1, y0 + 0.6), (x1, y1 - 0.6), zb, z + h - 0.25,
                     1, 0, dark, lod)
        _half_timber(m, (x0 + 0.6, y1), (x1 - 0.6, y1), zb, z + h - 0.25,
                     0, 1, dark, lod)
        _half_timber(m, (x0 + 0.6, y0), (x1 - 0.6, y0), zb, z + h - 0.25,
                     0, -1, dark, lod)
        _half_timber(m, (x0, y0 + 0.6), (x0, y1 - 0.6), zb, z + h - 0.25,
                     -1, 0, dark, lod)
    if dormers and lod == 0:
        n = dormers
        for i in range(n):
            t = (i + 0.5) / n
            # alternate slopes: front (+X) and rear (-X); occasional north/south
            if i < dormer_n[0]:
                px = x1 - 0.35
                py = y0 + (y1 - y0) * t
                _dormer(m, px, py, z + h - 0.30, 2.5, 2.0, 1.55,
                        mat, roof, lod, 1, 0)
            elif i < dormer_n[0] + dormer_n[1]:
                px = x0 + (x1 - x0) * t
                py = y1 - 0.35
                _dormer(m, px, py, z + h - 0.30, 2.5, 2.0, 1.55,
                        mat, roof, lod, 0, 1)
            else:
                px = x0 + (x1 - x0) * t
                py = y0 + 0.35
                _dormer(m, px, py, z + h - 0.30, 2.5, 2.0, 1.55,
                        mat, roof, lod, 0, -1)


def _balustrade(m, a, b, z, h, mat, lod, *, spacing=1.05):
    ax, ay = a
    bx, by = b
    length = math.hypot(bx - ax, by - ay)
    n = max(2, int(length / spacing))
    tx, ty = (bx - ax) / length, (by - ay) / length
    m.beam((ax, ay, z + h - 0.16), (bx, by, z + h - 0.16), 0.22, mat, depth=0.30)
    m.beam((ax, ay, z + 0.10), (bx, by, z + 0.10), 0.18, mat, depth=0.26)
    if lod < 2:
        for i in range(n):
            t = (i + 0.5) / n
            m.block(ax + (bx - ax) * t, ay + (by - ay) * t,
                    z + 0.14, 0.20, 0.20, h - 0.34, mat)
    # corner posts and urns
    if lod == 0:
        for px, py in (a, b):
            m.block(px, py, z - 0.10, 0.48, 0.48, h + 0.35, mat)
            m.block(px, py, z + h + 0.25, 0.62, 0.62, 0.22, mat)
            m.block(px, py, z + h + 0.47, 0.36, 0.36, 0.60, mat)


def _clock_tower(m, mats, lod):
    stone = mats["stone"]
    trim = mats["trim"]
    timber = mats["timber"]
    slate = mats["slate"]
    glass = mats["glass"]
    dark = mats["dark"]
    ax, ay = 0.45, -24.7
    z = FLOOR

    # 1. square ashlar base with quoins (8 .. 25 m)
    m.block(ax, ay, z, 12.7, 11.9, 17.0, stone)
    for sx in (-1, 1):
        for sy in (-1, 1):
            for k in range(6):
                m.block(ax + sx * 6.05, ay + sy * 5.65, z + 0.8 + k * 2.7,
                        0.65, 0.65, 1.4, trim)
    # plinth bands
    for dz in (0.0, 8.4, 16.4):
        m.block(ax, ay, z + dz, 13.0, 12.2, 0.55, trim)
    # portal arch on the courtyard side (-Y)
    _arch_opening(m, ax, ay - 5.95, z + 0.4, 4.6, 7.4, 0, -1, dark, lod, off=0.05)
    _arch_frame(m, ax, ay - 5.95, z + 0.4, 4.6, 7.4, 0, -1, trim, lod,
                off=0.08, t=0.30)
    # tall paired windows on the four faces
    if lod == 0:
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for s in (-1, 1):
                tx, ty = -ny, nx
                px = ax + nx * 6.10 + tx * s * 2.0
                py = ay + ny * 5.70 + ty * s * 2.0
                _face_box(m, px, py, -0.55, 0.55, z + 9.0, z + 12.6,
                          nx, ny, tx, ty, glass, n0=0.0, n1=0.10)

    # 2. slender octagonal shaft (25 .. 43 m)
    z0 = z + 17.0
    section(m, ax, ay, [(z0, 5.55), (z0 + 0.8, 5.35), (z0 + 16.8, 5.05),
                        (z0 + 17.8, 5.25)], stone, 8, math.pi / 8)
    for k in range(8):
        a = math.pi / 8 + math.tau * k / 8
        section(m, ax + 5.45 * math.cos(a), ay + 5.45 * math.sin(a),
                [(z0 + 0.9, 0.34), (z0 + 17.0, 0.30)], trim, 4, a)
    # narrow shaft windows
    if lod < 2:
        for k in range(4):
            a = math.tau * k / 4
            nx, ny = math.cos(a), math.sin(a)
            _arch_opening(m, ax + nx * 5.10, ay + ny * 5.10, z0 + 3.2,
                          1.35, 3.4, nx, ny, dark, lod, off=0.04)
            _arch_opening(m, ax + nx * 5.08, ay + ny * 5.08, z0 + 9.0,
                          1.35, 3.4, nx, ny, dark, lod, off=0.04)
            _arch_opening(m, ax + nx * 5.06, ay + ny * 5.06, z0 + 14.4,
                          1.35, 3.0, nx, ny, dark, lod, off=0.04)

    # 3. clock stage, gallery balcony and dials (43 .. 50 m)
    z1 = z + 35.0
    section(m, ax, ay, [(z1, 5.55), (z1 + 0.6, 5.75), (z1 + 5.2, 5.55),
                        (z1 + 5.8, 5.85)], stone, 8, math.pi / 8)
    # gallery balcony
    section(m, ax, ay, [(z1 + 3.8, 6.15), (z1 + 4.05, 6.45), (z1 + 4.45, 6.35)],
            trim, 8, math.pi / 8)
    if lod == 0:
        for k in range(8):
            a = math.pi / 8 + math.tau * k / 8
            _balustrade(m, (ax + 6.25 * math.cos(a), ay + 6.25 * math.sin(a)),
                        (ax + 6.25 * math.cos(a + math.tau / 8),
                         ay + 6.25 * math.sin(a + math.tau / 8)),
                        z1 + 4.05, 0.62, trim, lod, spacing=0.72)
    # four clock dials
    for k in range(4):
        a = math.tau * k / 4 + math.pi / 8
        nx, ny = math.cos(a), math.sin(a)
        tx, ty = -ny, nx
        cx, cy = ax + nx * 5.62, ay + ny * 5.62
        # dark dial disc as a shallow octagonal prism just proud of the wall
        section(m, cx, cy, [(z1 + 1.0, 1.55), (z1 + 1.35, 1.62), (z1 + 2.75, 1.55)],
                dark, 12, a)
        # stone ring
        section(m, cx + nx * 0.02, cy + ny * 0.02, [(z1 + 2.75, 1.72), (z1 + 2.95, 1.62)],
                trim, 12, a)
        # hands
        m.beam((cx, cy, z1 + 1.9), (cx + tx * 0.85 + nx * 0.10, cy + ty * 0.85 + ny * 0.10,
                                    z1 + 1.9), 0.12, trim, depth=0.16)
        m.beam((cx, cy, z1 + 1.9), (cx + nx * 0.10, cy + ny * 0.10, z1 + 2.55),
               0.10, trim, depth=0.16)

    # 4. corner pepper-pot turrets on the gallery (46.8 .. 53.5 m)
    for k in range(4):
        a = math.tau * k / 4 + math.pi / 8
        px, py = ax + 5.35 * math.cos(a), ay + 5.35 * math.sin(a)
        section(m, px, py, [(z1 + 3.7, 1.05), (z1 + 7.2, 0.95)], stone, 8, math.pi / 8)
        section(m, px, py, [(z1 + 7.2, 1.18), (z1 + 7.55, 1.26), (z1 + 8.0, 1.05)],
                trim, 8, math.pi / 8)
        # bulbous pepper-pot cap
        section(m, px, py, [(z1 + 8.0, 1.05), (z1 + 8.45, 0.92), (z1 + 9.0, 0.62),
                            (z1 + 9.55, 0.24), (z1 + 9.9, 0.05)], slate,
                10, math.pi / 10)
        m.beam((px, py, z1 + 9.85), (px, py, z1 + 10.5), 0.10, trim, sides=4)

    # 5. octagonal slate spire with ribs and finial (50 .. 66 m)
    zs = z1 + 5.8
    section(m, ax, ay, [(zs, 5.70), (zs + 0.6, 5.50), (zs + 14.2, 0.55),
                        (zs + 14.8, 0.14)], slate, 8, math.pi / 8)
    for k in range(8):
        a = math.pi / 8 + math.tau * k / 8
        m.beam((ax + 5.55 * math.cos(a), ay + 5.55 * math.sin(a), zs + 0.4),
               (ax + 0.16 * math.cos(a), ay + 0.16 * math.sin(a), zs + 14.8),
               0.16, trim, depth=0.20, sides=4)
    m.beam((ax, ay, zs + 14.7), (ax, ay, 66.0), 0.18, trim, sides=6)
    # finial ball
    section(m, ax, ay, [(zs + 14.9, 0.42), (zs + 15.3, 0.30), (zs + 15.6, 0.06)],
            trim, 8, math.pi / 8)


def build(m, lod):
    stone = material("peles_stone", (0.34, 0.30, 0.235), 0.90)
    trim = material("peles_trim", (0.40, 0.36, 0.275), 0.86)
    timber = material("peles_timber", (0.105, 0.064, 0.042), 0.92)
    slate = material("peles_slate", (0.075, 0.080, 0.095), 0.84)
    glass = material("peles_glass", (0.050, 0.055, 0.065), 0.38, 0.10)
    terrace = material("peles_terrace", (0.235, 0.21, 0.165), 0.95)
    dark = material("peles_dark", (0.070, 0.065, 0.060), 0.95)

    mats = {"stone": stone, "trim": trim, "timber": timber, "slate": slate,
            "glass": glass, "terrace": terrace, "dark": dark}

    # ---- terrace mass: three stepped, coursed retaining tiers ------------
    cx = sum(x for x, _ in RING) / len(RING)
    cy = sum(y for _, y in RING) / len(RING)
    for z0, z1, scale in ((BASE, -6.0, 1.0), (-6.0, 1.0, 1.0),
                          (1.0, FLOOR, 1.0)):
        ring = [(cx + (x - cx) * scale, cy + (y - cy) * scale)
                for x, y in RING]
        m.prism([(x, y, z0) for x, y in ring],
                [(x, y, z1) for x, y in ring], terrace)
    # ashlar course bands and battered buttress ribs on the retaining walls
    if lod < 2:
        for z in (BASE + 2.0, BASE + 4.5, BASE + 7.0, BASE + 9.5):
            ring = [(cx + (x - cx) * 1.004, cy + (y - cy) * 1.004) for x, y in RING]
            m.prism([(x, y, z) for x, y in ring], [(x, y, z + 0.34) for x, y in ring],
                    trim)
        for i in range(0, len(RING), 5):
            x, y = RING[i]
            m.block(cx + (x - cx) * 1.01, cy + (y - cy) * 1.01, BASE,
                    1.1, 1.1, FLOOR - BASE - 1.0, stone, top=(0.55, 0.55))
    # terrace balustrade along the east edge and the east walk
    if lod < 2:
        _balustrade(m, (23.6, -29.0), (23.6, 0.0), FLOOR + 0.25, 1.0, trim, lod)
        _balustrade(m, (24.4, -13.6), (55.6, -13.6), FLOOR + 0.25, 1.0, trim, lod)
        _balustrade(m, (24.4, -9.8), (55.6, -9.8), FLOOR + 0.25, 1.0, trim, lod)
        # terrace floor edging
        m.block(40.0, -11.7, FLOOR + 0.10, 32.0, 3.4, 0.18, trim)
        # garden steps down from the east terrace
        for k in range(5):
            m.block(30.0, -11.7, FLOOR - 0.35 - k * 0.38, 3.4, 3.0, 0.38, trim)

    # ---- castle ranges (mapped building:part rectangles) -----------------
    _block(m, -50.1, -15.3, -22.7, -3.0, FLOOR, 18.0, stone, slate, 7.0, lod,
           dormers=4, dormer_n=(1, 2), half_timber=3.8, dark=timber)
    _block(m, -28.9, -15.2, -1.7, 2.0, FLOOR, 18.0, stone, slate, 7.0, lod,
           dormers=4, dormer_n=(1, 2), half_timber=3.8, dark=timber)
    _block(m, -1.8, -8.6, 17.0, 30.4, FLOOR, 19.0, stone, slate, 7.5, lod,
           dormers=5, dormer_n=(2, 2), half_timber=4.2, dark=timber)
    _block(m, 6.7, -30.4, 23.3, -0.7, FLOOR, 20.0, stone, slate, 8.0, lod,
           dormers=5, dormer_n=(1, 3), half_timber=4.2, dark=timber)
    _block(m, -54.5, -30.4, -44.7, -15.3, FLOOR, 16.0, stone, slate, 6.0, lod,
           dormers=2, dormer_n=(1, 1), half_timber=3.2, dark=timber)
    _block(m, 7.8, 16.4, 17.0, 21.8, FLOOR, 18.0, stone, slate, 6.5, lod,
           dormers=2, dormer_n=(1, 1), half_timber=3.4, dark=timber)
    _block(m, 7.8, 2.6, 16.9, 7.9, FLOOR, 18.0, stone, slate, 6.5, lod,
           dormers=2, dormer_n=(1, 1), half_timber=3.4, dark=timber)

    # ---- east façade: rusticated lower storeys + carved entrance loggia --
    if lod < 2:
        for z in (FLOOR + 0.9, FLOOR + 3.2):
            m.block(23.36, -15.5, z, 0.24, 29.6, 0.30, trim)
        for i in range(9):
            py = -29.0 + i * 3.2
            m.block(23.40, py, FLOOR, 0.30, 1.5, 3.4, trim)
    # arcaded entrance loggia on the east façade (open to the terrace)
    _arcade(m, (23.45, -28.8), (23.45, -2.0), FLOOR, FLOOR + 3.6, 1, 0,
            7, dark, trim, stone, lod)
    # projecting gable bays with half-timbered upper storeys
    if lod == 0:
        for by in (-26.5, -6.0):
            _block(m, 23.3, by - 3.2, 24.15, by + 3.2, FLOOR, 20.0, stone, slate, 4.8,
                   lod, dormers=0, half_timber=3.4, dark=timber, eaves=True)
        # windows in the bays
        for by in (-26.5, -6.0):
            for z0 in (FLOOR + 7.2, FLOOR + 10.6):
                for i in range(2):
                    _face_box(m, 24.18, by - 1.6 + i * 3.2,
                              -0.55, 0.55, z0, z0 + 1.8, 1, 0, 0, 1, glass,
                              n0=0.0, n1=0.10)
        # east façade windows
        for z0 in (FLOOR + 7.0, FLOOR + 10.4, FLOOR + 13.8):
            for i in range(9):
                py = -28.5 + i * 3.35
                if -29.5 < py < -23.5 or -9.0 < py < -3.0:
                    continue
                _face_box(m, 23.42, py, -0.70, 0.70, z0, z0 + 2.2, 1, 0, 0, 1,
                          glass, n0=0.0, n1=0.10)

    # ---- inner courtyard arcaded galleries ---------------------------------
    if lod < 2:
        _arcade(m, (-49.5, -3.15), (-29.4, -3.15), FLOOR, FLOOR + 3.4, 0, 1,
                6, dark, trim, stone, lod)
        _arcade(m, (-28.75, -2.9), (-28.75, 1.8), FLOOR, FLOOR + 3.4, -1, 0,
                3, dark, trim, stone, lod)
        # courtyard windows over the gallery
        for i in range(7):
            px = -48.0 + i * 3.0
            _face_box(m, px, -3.05, -0.55, 0.55, FLOOR + 6.2, FLOOR + 8.2,
                      0, 1, 1, 0, glass, n0=0.0, n1=0.10)

    # ---- great central clock tower ---------------------------------------
    _clock_tower(m, mats, lod)

    # ---- secondary turrets ---------------------------------------------
    if lod == 0:
        # north-east stair turret
        m.block(21.65, -0.05, FLOOR + 20.0, 3.3, 3.3, 4.0, stone)
        m.block(21.65, -0.05, FLOOR + 23.4, 3.5, 3.5, 0.55, trim)
        section(m, 21.65, -0.05, [(FLOOR + 23.95, 2.05), (FLOOR + 27.0, 1.55),
                                  (FLOOR + 31.0, 0.7), (FLOOR + 34.0, 0.06)],
                slate, 8, math.pi / 8)
        # inner courtyard corner turret
        m.block(-3.45, 5.35, FLOOR + 18.0, 3.7, 3.7, 6.0, stone)
        m.block(-3.45, 5.35, FLOOR + 23.4, 3.9, 3.9, 0.55, trim)
        section(m, -3.45, 5.35, [(FLOOR + 23.95, 2.35), (FLOOR + 27.5, 1.7),
                                 (FLOOR + 31.0, 0.75), (FLOOR + 34.0, 0.06)],
                slate, 8, math.pi / 8)
    else:
        m.block(21.65, -0.05, FLOOR + 20.0, 3.3, 3.3, 4.0, stone)
        m.block(-3.45, 5.35, FLOOR + 18.0, 3.7, 3.7, 6.0, stone)

    # chimney stacks
    for cx0, cy0 in ((-40.0, -8.0), (-12.0, -6.0), (12.0, 24.0)):
        m.block(cx0, cy0, FLOOR + 20.0, 1.6, 1.6, 4.0, stone)
        m.block(cx0, cy0, FLOOR + 24.0, 1.9, 1.9, 0.5, trim)


if __name__ == "__main__":
    export("peles-castle", SIZE, build, grade=(0.0, 0.0))
