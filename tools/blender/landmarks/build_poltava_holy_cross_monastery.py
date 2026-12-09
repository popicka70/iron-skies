"""Holy Cross Exaltation Monastery, Poltava — mid-1944 state (spec 0010 R20b followup, ukraine-west-1944).

Ukrainian Baroque monastic complex on Monastery Hill above the Vorskla valley:
  1. Exaltation of the Holy Cross Cathedral (1689–1709, OSM way/338170933):
     the only surviving seven-domed church on Left-Bank Ukraine, cruciform
     three-aisled plan (34.5 x 22.2 m, central dome apex 28.0 m) with five
     cruciform drums/pear cupolas plus two western facade towers.
  2. Standalone 1786 Bell Tower (OSM way/338170934, height 47.0 m): four-tier
     late-Baroque gate belfry inspired by the Great Lavra Bell Tower, rising
     65 m north-west of the cathedral along the hill crest.
  3. Trinity Refectory Church (1750, OSM way/338170936): single-domed Baroque
     church 61 m south-east of the cathedral.

Mid-1944 state: reopened as a women's monastery in 1942–43 and survived the
September 1943 fighting intact externally (iconostasis lost in 1933). Pre-1990s
weathered green-painted sheet-metal roofs and cupolas (not post-Soviet bright
gilding, per 1900 PD photographs) with small gilded orbs/crosses.

Round 40 (wave 40A, model-only polish): Ukrainian Baroque pilasters, stepped
plinths and stringcourses; broken/scrolled Cossack-Baroque pediments; deeply
recessed drum windows behind carved architraves; pear/onion sheet-metal domes
with standing ribs and multi-tier gilded finials; the Bell Tower's paired
Corinthian/Tuscan pilasters, arched belfry openings with a recessed bronze bell
and timber louvres; and individual battered ridge plinths under every drum.
The overall massing, plan frame, base (-4.0 m) and 47.41 m cross apex are kept.

Anchor: way/338170933 (size_m = 34.567 x 22.180 m, heading 37.8224 deg,
H_c = 140.28 m MSL). Per-building GLO-90 dz offsets keep the Cathedral (0.0 m),
Bell Tower (+0.16 m) and Trinity Church (-1.15 m) flush on Monastery Hill.
Consulted references (strictly PD, none embedded):
  - PD: Полтава Вид на Хрестовоздвиженський монастир, 1900.jpg
  - PD: Полтава. Хрестовоздвиженський монастир, 1900.jpg
  - PD: Poltava monastery.JPG
Protected project asset (ADR-0015).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (34.567, 22.180)
BASE = -4.0


def _lathe(m, cx, cy, levels, segs, mat, *, smooth=False, phase=math.pi / 8):
    rings = [[(cx + r * math.cos(phase + math.tau * i / segs),
               cy + r * math.sin(phase + math.tau * i / segs), z)
              for i in range(segs)] for z, r in levels]
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=smooth)


def _hip_box(m, cx, cy, z0, sx, sy, h, mat, *, tx=None, ty=None):
    lo = [(cx - sx * 0.5, cy - sy * 0.5, z0),
          (cx + sx * 0.5, cy - sy * 0.5, z0),
          (cx + sx * 0.5, cy + sy * 0.5, z0),
          (cx - sx * 0.5, cy + sy * 0.5, z0)]
    tx = sx * 0.35 if tx is None else tx
    ty = sy * 0.35 if ty is None else ty
    hi = [(cx - tx * 0.5, cy - ty * 0.5, z0 + h),
          (cx + tx * 0.5, cy - ty * 0.5, z0 + h),
          (cx + tx * 0.5, cy + ty * 0.5, z0 + h),
          (cx - tx * 0.5, cy + ty * 0.5, z0 + h)]
    m.prism(lo, hi, mat)


def _face(x, y, nx, ny):
    """Local (u along the face, p outward, v up) frame."""
    return lambda u, v, p: (x - ny * u + nx * p, y + nx * u + ny * p, v)


def _window(m, x, y, nx, ny, z, w, h, dark, trim, soot, lod, *, arched=True,
            mullion=False):
    """Recessed window: dark panel set back behind a proud carved surround."""
    f = _face(x, y, nx, ny)
    hw = w * 0.5
    if arched:
        r = hw
        spring = z + h - r
        n = 3 if lod < 2 else 2
        arc = [(hw * math.cos(math.pi * i / n), spring + r * math.sin(math.pi * i / n))
               for i in range(n + 1)]
        outline = [(-hw, z), (hw, z)] + arc
        top = spring
    else:
        outline = [(-hw, z), (hw, z), (hw, z + h), (-hw, z + h)]
        top = z + h
    # Dark void (0.32 m proud of the wall) reads as a deep recess behind the frame.
    m.add([f(u, zz, 0.32) for u, zz in outline], [tuple(range(len(outline)))], dark)
    if lod >= 2:
        return
    # Sill and jambs, 0.46 m proud.
    m.beam(f(-hw - 0.32, z, 0.22), f(hw + 0.32, z, 0.22), 0.50, trim)
    m.beam(f(-hw - 0.30, z, 0.22), f(-hw - 0.30, top, 0.22), 0.50, trim)
    m.beam(f(hw + 0.30, z, 0.22), f(hw + 0.30, top, 0.22), 0.50, trim)
    if arched:
        for a, b in zip(arc, arc[1:]):
            m.beam(f(a[0], a[1], 0.22), f(b[0], b[1], 0.22), 0.50, trim)
    else:
        m.beam(f(-hw - 0.32, top, 0.22), f(hw + 0.32, top, 0.22), 0.50, trim)
    if lod == 0 and mullion and h > 2.4:
        m.beam(f(0.0, z, 0.40), f(0.0, top - 0.1, 0.40), 0.16, trim)
        m.beam(f(-hw, z + h * 0.52, 0.40), f(hw, z + h * 0.52, 0.40), 0.15, trim)


def _dome_ribs(m, cx, cy, levels, mat, lod, *, count=8, width=0.10):
    """Standing seams on the painted sheet-metal cupola (never past the apex)."""
    if lod >= 2:
        return
    n = count if lod == 0 else max(4, count // 2)
    for k in range(n):
        a = math.tau * k / n
        ca, sa = math.cos(a), math.sin(a)
        pts = [(cx + r * 0.995 * ca, cy + r * 0.995 * sa, z) for z, r in levels]
        for p, q in zip(pts, pts[1:]):
            m.beam(p, q, width, mat, sides=4)


def _baroque_dome(m, cx, cy, z0, r_drum, h_drum, h_dome, wall, trim, roof,
                  gold, dark, lod):
    """Octagonal Baroque drum, cornice, pear-shaped cupola, lantern and cross."""
    d_segs = 8
    c_segs = 12 if lod == 0 else (8 if lod == 1 else 6)
    # Individual battered ridge plinth carrying the drum.
    _lathe(m, cx, cy, [(z0 - 0.55, r_drum + 0.52), (z0 - 0.25, r_drum + 0.38),
                       (z0, r_drum + 0.16)], d_segs, trim)
    _lathe(m, cx, cy, [(z0, r_drum), (z0 + h_drum, r_drum)], d_segs, wall)
    # Drum pilaster strips and upper cornice.
    if lod == 0:
        for i in range(8):
            a = math.tau * (i + 0.5) / 8
            px = cx + (r_drum + 0.14) * math.cos(a)
            py = cy + (r_drum + 0.14) * math.sin(a)
            m.beam((px, py, z0 + 0.25), (px, py, z0 + h_drum - 0.15),
                   0.24, trim, sides=4, depth=0.30)
    _lathe(m, cx, cy, [(z0 + h_drum, r_drum + 0.22),
                       (z0 + h_drum + 0.35, r_drum + 0.22)], d_segs, trim)
    # Deeply recessed drum windows: dark panel behind a proud architrave.
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8
            nx, ny = math.cos(a), math.sin(a)
            wx = cx + (r_drum + 0.01) * nx
            wy = cy + (r_drum + 0.01) * ny
            _window(m, wx, wy, nx, ny, z0 + h_drum * 0.30,
                    min(0.72, r_drum * 0.30), h_drum * 0.46,
                    dark, trim, dark, lod)

    zd = z0 + h_drum + 0.35
    levels = [
        (zd, r_drum * 0.96),
        (zd + h_dome * 0.26, r_drum * 1.12),
        (zd + h_dome * 0.58, r_drum * 0.84),
        (zd + h_dome * 0.86, r_drum * 0.36),
        (zd + h_dome, r_drum * 0.16),
    ]
    _lathe(m, cx, cy, levels, c_segs, roof, smooth=(lod < 2), phase=0.0)
    _dome_ribs(m, cx, cy, levels[:-1], trim, lod, count=10, width=0.09)

    zl = zd + h_dome
    h_lan = max(1.0, h_dome * 0.34)
    _lathe(m, cx, cy, [(zl, r_drum * 0.22), (zl + h_lan, r_drum * 0.22)],
           6 if lod < 2 else 4, trim, phase=0.0)
    if lod == 0:
        for i in range(6):
            a = math.tau * i / 6
            px = cx + r_drum * 0.22 * math.cos(a)
            py = cy + r_drum * 0.22 * math.sin(a)
            m.beam((px, py, zl + 0.1), (px, py, zl + h_lan - 0.1),
                   0.09, roof, sides=4)
    _lathe(m, cx, cy, [
        (zl + h_lan, r_drum * 0.25),
        (zl + h_lan + 0.5, r_drum * 0.28),
        (zl + h_lan + 1.1, 0.06),
    ], 6 if lod < 2 else 4, roof, phase=0.0)
    if lod < 2:
        zf = zl + h_lan + 1.1
        # Two-tier gilded finial: orb, collar, shaft and cross.
        m.block(cx, cy, zf, 0.38, 0.38, 0.42, gold, top=(0.24, 0.24))
        m.block(cx, cy, zf + 0.42, 0.20, 0.20, 0.12, gold)
        m.block(cx, cy, zf + 0.54, 0.12, 0.12, 1.23, gold)
        m.block(cx, cy, zf + 1.25, 0.12, 0.72, 0.12, gold)
        if lod == 0:
            m.block(cx, cy, zf + 1.08, 0.16, 0.16, 0.10, gold)


def _cathedral(m, wall, trim, roof, gold, dark, lod):
    """Seven-domed Exaltation Cathedral on way/338170933 (-17.28..+17.28, -11.09..+11.09)."""
    dz = 0.0
    # Stepped stone plinth and main body.
    m.block(-1.8, 0.0, BASE, 32.4, 23.4, 0.4 - BASE, trim)
    m.block(-1.8, 0.0, 0.4, 32.0, 23.0, 1.3 - 0.4, trim)
    m.block(-1.8, 0.0, 1.3, 31.2, 22.2, 14.4 - 1.3, wall)
    # Slightly projecting N/S/W Baroque transept/portal bays
    m.block(-1.5, 0.0, 1.3, 13.0, 22.8, 14.8 - 1.3, wall)
    m.block(-16.9, 0.0, 1.3, 1.8, 12.2, 14.8 - 1.3, wall)
    # Three-sided eastern apse (x = +13.6..+17.28)
    apse = [
        (13.2, -5.8), (17.2, -2.0), (17.2, 2.9), (13.2, 5.9),
    ]
    m.prism([(x, y, BASE) for x, y in apse], [(x, y, 12.2) for x, y in apse], wall)
    m.prism([(x, y, 12.2) for x, y in apse],
            [(14.4, -2.5, 14.2), (15.5, -1.0, 14.2), (15.5, 1.4, 14.2), (14.4, 2.5, 14.2)],
            roof)

    # Belt courses / cornices, now three stepped stringcourse bands.
    m.block(-1.8, 0.0, 1.3, 31.8, 22.8, 0.38, trim)
    m.block(-1.8, 0.0, 6.5, 31.8, 22.8, 0.42, trim)
    m.block(-1.8, 0.0, 10.4, 31.7, 22.7, 0.36, trim)
    m.block(-1.8, 0.0, 14.2, 31.9, 22.9, 0.55, trim)

    # Paired corner/field pilasters on the N/S and W faces, each on its own
    # face plane (the projecting transept bays stand 0.3 m proud).
    if lod < 2:
        for wx, wy in ((-16.5, 11.34), (-9.2, 11.34), (-4.2, 11.64),
                       (1.0, 11.64), (8.2, 11.34), (12.6, 11.34)):
            for sy in (-1, 1):
                m.block(wx, sy * wy, 1.7, 0.66, 0.90, 12.3, trim,
                        top=(0.52, 0.76))
                m.block(wx, sy * wy, 1.3, 0.78, 1.00, 0.42, trim)
                m.block(wx, sy * wy, 13.6, 0.80, 1.02, 0.42, trim)
        for wy, wx in ((-10.3, -17.64), (-3.1, -18.04),
                       (3.1, -18.04), (10.3, -17.64)):
            m.block(wx, wy, 1.7, 0.90, 0.66, 12.3, trim,
                    top=(0.76, 0.52))
            m.block(wx, wy, 1.3, 1.00, 0.78, 0.42, trim)
            m.block(wx, wy, 13.6, 1.02, 0.80, 0.42, trim)

    # Pitched green roofs + scrolled Cossack-Baroque pediment gables.
    _hip_box(m, -1.8, 0.0, 14.6, 31.0, 22.0, 2.6, roof, tx=20.0, ty=8.0)
    _hip_box(m, -1.5, 0.0, 14.8, 12.8, 22.6, 2.8, roof, tx=4.5, ty=14.0)
    _baroque_gable(m, -17.35, 0.0, 14.6, 1.55, 11.4, 0.0, 2.35, wall, trim, roof, lod)
    for sy in (-11.15, 11.15):
        _baroque_gable(m, -1.5, sy, 14.6, 11.4, 1.05, 1.0, 2.35, wall, trim, roof, lod)

    # Tall arched Baroque windows with reveals and mullions (LOD 0/1).
    if lod < 2:
        for wx, wy in ((-12.5, 11.10), (-6.5, 11.40), (-1.5, 11.40),
                       (3.5, 11.40), (9.5, 11.10)):
            for sy in (-1, 1):
                _window(m, wx, sy * wy, 0.0, float(sy), 2.2, 1.25, 2.9,
                        dark, trim, dark, lod, mullion=True)
                _window(m, wx, sy * wy, 0.0, float(sy), 7.8, 1.25, 4.4,
                        dark, trim, dark, lod, mullion=True)
        for wy, wx in ((-9.5, -17.40), (-6.3, -17.40),
                       (-2.2, -17.80), (2.2, -17.80),
                       (6.3, -17.40), (9.5, -17.40)):
            _window(m, wx, wy, -1.0, 0.0, 7.6, 1.2, 4.4,
                    dark, trim, dark, lod, mullion=True)
        _window(m, -17.80, 0.0, -1.0, 0.0, 1.6, 2.4, 3.4,
                dark, trim, dark, lod)

    # Seven domes: central (28.0 m), 4 cruciform arms (25.0 m), 2 west towers (23.5 m)
    _baroque_dome(m, -1.5, 0.0, 16.5 + dz, 3.1, 5.2, 3.6, wall, trim, roof, gold, dark, lod)
    for dx, dy in ((-1.5, 7.4), (-1.5, -7.4), (-10.2, 0.0), (7.6, 0.0)):
        _baroque_dome(m, dx, dy, 15.6 + dz, 2.05, 4.3, 2.8, wall, trim, roof, gold, dark, lod)
    for wy in (-7.4, 7.4):
        _baroque_dome(m, -13.6, wy, 15.0 + dz, 1.65, 3.8, 2.5, wall, trim, roof, gold, dark, lod)


def _baroque_gable(m, x, y, z0, sx, sy, face_x, height, wall, trim, roof, lod):
    """Broken/scrolled Cossack-Baroque pediment built from stepped masses."""
    if face_x:
        # West-facing gable (sx is depth, sy is width).
        m.block(x, y, z0, sx, sy + 0.5, 0.55, trim)
        m.block(x, y, z0 + 0.55, sx, sy * 0.52, height * 0.62, wall,
                top=(sx * 0.72, sy * 0.30))
        for sy_ in (-1, 1):
            m.block(x, y + sy_ * sy * 0.31, z0 + 0.55, sx * 0.82,
                    sy * 0.20, height * 0.30, trim, top=(sx * 0.62, sy * 0.14))
            m.beam((x, y + sy_ * sy * 0.30, z0 + 0.62),
                   (x, y + sy_ * sy * 0.40, z0 + 0.98), 0.22, trim)
        m.block(x - 0.02, y, z0 + 1.25, sx * 0.55, sy * 0.34, 0.48, trim,
                top=(sx * 0.40, sy * 0.20))
        if lod == 0:
            m.block(x - 0.12, y, z0 + 1.72, sx * 0.62, sy * 0.14, 0.30, wall)
    else:
        # North/South-facing gable (sx is width, sy is depth).
        m.block(x, y, z0, sx + 0.5, sy, 0.55, trim)
        m.block(x, y, z0 + 0.55, sx * 0.52, sy, height * 0.62, wall,
                top=(sx * 0.30, sy * 0.72))
        for sx_ in (-1, 1):
            m.block(x + sx_ * sx * 0.31, y, z0 + 0.55, sx * 0.20,
                    sy * 0.82, height * 0.30, trim, top=(sx * 0.14, sy * 0.62))
            m.beam((x + sx_ * sx * 0.30, y, z0 + 0.62),
                   (x + sx_ * sx * 0.40, y, z0 + 0.98), 0.22, trim)
        m.block(x, y - 0.02, z0 + 1.25, sx * 0.34, sy * 0.55, 0.48, trim,
                top=(sx * 0.20, sy * 0.40))
        if lod == 0:
            m.block(x, y - 0.12, z0 + 1.72, sx * 0.14, sy * 0.62, 0.30, wall)


def _bell_tower(m, wall, trim, roof, gold, dark, lod):
    """Four-tier 1786 Bell Tower on way/338170934 at (1.15, 64.88), dz=+0.16, 47.0 m."""
    cx, cy = 1.15, 64.88
    dz = 0.16
    # Tier 1: 15.2 x 15.2 m gatehouse tower to z = 11.2 m (arched gateway passage)
    m.block(cx, cy, BASE, 15.8, 15.8, 0.6 + dz - BASE, trim)
    m.block(cx, cy, 0.6 + dz, 15.2, 15.2, 11.2 - 0.6, wall)
    m.block(cx, cy, 11.0 + dz, 15.8, 15.8, 0.65, trim)
    # Gateway portal arches on +Y/-Y and +X/-X
    m.block(cx, cy + 7.62, dz, 3.6, 0.35, 6.2, dark)
    m.block(cx, cy - 7.62, dz, 3.6, 0.35, 6.2, dark)
    m.block(cx + 7.62, cy, dz, 0.35, 3.6, 6.2, dark)
    m.block(cx - 7.62, cy, dz, 0.35, 3.6, 6.2, dark)
    if lod < 2:
        for sy in (-1, 1):
            _arch_ring(m, cx, cy + sy * 7.60, 0.0, float(sy), 4.4, 1.8, 0.55,
                       trim, lod, width=3.6)
        for sx in (-1, 1):
            _arch_ring(m, cx + sx * 7.60, cy, float(sx), 0.0, 4.4, 1.8, 0.55,
                       trim, lod, width=3.6)
    # Tier 2: 11.6 x 11.6 m stage (11.65..22.8 m) with paired corner pilasters
    m.block(cx, cy, 11.65 + dz, 11.6, 11.6, 11.15, wall)
    m.block(cx, cy, 22.6 + dz, 12.2, 12.2, 0.65, trim)
    if lod < 2:
        for sx in (-5.82, 5.82):
            for dy in (-4.0, 4.0):
                m.block(cx + sx, cy + dy, 12.3 + dz, 0.62, 0.95, 10.1, trim,
                        top=(0.50, 0.78))
            _window(m, cx + sx, cy, math.copysign(1.0, sx), 0.0,
                    14.5 + dz, 2.8, 5.2, dark, trim, dark, lod)
        for sy in (-5.82, 5.82):
            for dx in (-4.0, 4.0):
                m.block(cx + dx, cy + sy, 12.3 + dz, 0.95, 0.62, 10.1, trim,
                        top=(0.78, 0.50))
            _window(m, cx, cy + sy, 0.0, math.copysign(1.0, sy),
                    14.5 + dz, 2.8, 5.2, dark, trim, dark, lod)

    # Tier 3: 8.8 x 8.8 m belfry stage (23.25..32.6 m)
    m.block(cx, cy, 23.25 + dz, 8.8, 8.8, 9.35, wall)
    m.block(cx, cy, 32.4 + dz, 9.4, 9.4, 0.6, trim)
    if lod < 2:
        for sx in (-4.42, 4.42):
            _belfry_bay(m, cx + sx, cy, math.copysign(1.0, sx), 0.0, 25.0 + dz,
                        2.6, 5.4, dark, trim, roof, gold, lod)
        for sy in (-4.42, 4.42):
            _belfry_bay(m, cx, cy + sy, 0.0, math.copysign(1.0, sy), 25.0 + dz,
                        2.6, 5.4, dark, trim, roof, gold, lod)
        # Paired corner pilasters on the belfry stage.
        if lod == 0:
            for dx in (-3.85, 3.85):
                for dy in (-3.85, 3.85):
                    m.block(cx + dx, cy + dy, 23.4 + dz, 0.55, 0.55, 8.5, trim)

    # Tier 4: octagonal lantern drum + pear dome + lantern + spire/cross to 47.0 m
    _baroque_dome(m, cx, cy, 33.0 + dz, 3.3, 5.4, 4.2, wall, trim, roof, gold, dark, lod)


def _arch_ring(m, x, y, nx, ny, spring, radius, depth, mat, lod, *, width=1.0):
    """Flat voussoir ring around a gate arch in the face plane."""
    n = 5 if lod == 0 else 3
    f = _face(x, y, nx, ny)
    for i in range(n):
        a0 = math.pi * i / n
        a1 = math.pi * (i + 1) / n
        p0 = (radius * math.cos(a0), spring + radius * math.sin(a0))
        p1 = (radius * math.cos(a1), spring + radius * math.sin(a1))
        m.beam(f(p0[0], p0[1], depth), f(p1[0], p1[1], depth), 0.34, mat)
    m.beam(f(-radius - 0.2, spring, depth), f(-radius - 0.2, spring - 2.4, depth),
           0.34, mat)
    m.beam(f(radius + 0.2, spring, depth), f(radius + 0.2, spring - 2.4, depth),
           0.34, mat)


def _belfry_bay(m, x, y, nx, ny, z, w, h, dark, trim, roof, gold, lod):
    """Recessed arched belfry opening, bronze bell and timber louvres."""
    f = _face(x, y, nx, ny)
    hw = w * 0.5
    # Dark chamber panel set 0.32 m proud, behind the surround.
    m.add([f(-hw, z, 0.32), f(hw, z, 0.32),
           f(hw, z + h, 0.32), f(-hw, z + h, 0.32)],
          [(0, 1, 2, 3)], dark)
    # Proud surround: jambs, sill and arch.
    m.beam(f(-hw - 0.30, z, 0.22), f(-hw - 0.30, z + h - hw, 0.22), 0.50, trim)
    m.beam(f(hw + 0.30, z, 0.22), f(hw + 0.30, z + h - hw, 0.22), 0.50, trim)
    m.beam(f(-hw - 0.30, z, 0.22), f(hw + 0.30, z, 0.22), 0.50, trim)
    n = 5 if lod == 0 else 3
    arc = [(hw * math.cos(math.pi * i / n), z + h - hw + hw * math.sin(math.pi * i / n))
           for i in range(n + 1)]
    for a, b in zip(arc, arc[1:]):
        m.beam(f(a[0], a[1], 0.22), f(b[0], b[1], 0.22), 0.50, trim)
    # Bronze bell silhouette (recessed behind the louvres).
    m.beam(f(0.0, z + 0.9, 0.34), f(0.0, z + 0.55, 0.34), 0.30, gold, sides=4)
    m.beam(f(0.0, z + 0.55, 0.34), f(0.0, z + 0.45, 0.34), 0.44, gold, sides=4,
           end_width=0.62)
    # Horizontal timber louvre slats across the opening.
    for i in range(4):
        zz = z + 0.55 + i * (h - 1.1) / 3.0
        m.beam(f(-hw + 0.10, zz, 0.40), f(hw - 0.10, zz, 0.40), 0.09, roof)


def _trinity_church(m, wall, trim, roof, gold, dark, lod):
    """Baroque Trinity Refectory Church on way/338170936 at (-4.18, -60.51), dz=-1.15."""
    cx, cy = -5.2, -60.5
    dz = -1.15
    m.block(cx, cy, BASE, 35.0, 16.4, 0.5 - BASE, trim)
    m.block(cx, cy, 0.5, 34.8, 16.2, 0.85 - 0.5, trim)
    m.block(cx, cy, 2.0 + dz, 34.4, 15.6, 9.6 - 2.0, wall)
    # Three-sided eastern apse
    apse = [
        (11.8, -64.5), (15.3, -62.5), (15.3, -58.5), (11.8, -56.5),
    ]
    m.prism([(x, y, BASE) for x, y in apse], [(x, y, 8.8 + dz) for x, y in apse], wall)
    m.prism([(x, y, 8.8 + dz) for x, y in apse],
            [(12.5, -62.0, 10.6 + dz), (13.8, -61.0, 10.6 + dz),
             (13.8, -60.0, 10.6 + dz), (12.5, -59.0, 10.6 + dz)], roof)
    m.block(cx, cy, 2.0 + dz, 34.8, 16.0, 0.42, trim)
    m.block(cx, cy, 9.4 + dz, 34.8, 16.0, 0.45, trim)
    _hip_box(m, cx, cy, 9.8 + dz, 34.2, 15.4, 3.0, roof, tx=25.0, ty=4.0)
    if lod < 2:
        for wx in (-21.0, -14.0, -8.0, -2.0, 4.0, 9.0):
            for sy in (-1, 1):
                m.block(wx, cy + sy * 7.95, 2.4 + dz, 0.60, 0.86, 6.7, trim)
        for wx in (-17.0, -11.0, -5.0, 1.0, 7.0):
            for wy in (cy - 7.82, cy + 7.82):
                _window(m, wx, wy, 0.0, math.copysign(1.0, wy - cy),
                        3.2 + dz, 1.1, 3.0, dark, trim, dark, lod)
        _baroque_gable(m, 12.0, cy, 9.4 + dz, 1.4, 15.4, 1.0, 2.4,
                       wall, trim, roof, lod)
    _baroque_dome(m, 3.5, cy, 12.2 + dz, 2.0, 3.8, 2.8, wall, trim, roof, gold, dark, lod)


def build(m, lod):
    wall = material("Whitewashed Baroque Stucco", (0.50, 0.475, 0.42), 0.92)
    trim = material("Limestone Pilaster Trim", (0.62, 0.585, 0.51), 0.90)
    roof = material("Weathered Green Sheet-Metal", (0.115, 0.215, 0.145), 0.58,
                    metallic=0.20)
    gold = material("Gilded Finials", (0.78, 0.60, 0.18), 0.28, metallic=0.88)
    dark = material("Recessed Windows & Arches", (0.035, 0.04, 0.045), 0.72)

    _cathedral(m, wall, trim, roof, gold, dark, lod)
    _bell_tower(m, wall, trim, roof, gold, dark, lod)
    _trinity_church(m, wall, trim, roof, gold, dark, lod)


if __name__ == "__main__":
    export("poltava-holy-cross-monastery", SIZE, build, grade=(0.0, 0.0))
