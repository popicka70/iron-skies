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


def _baroque_dome(m, cx, cy, z0, r_drum, h_drum, h_dome, wall, trim, roof,
                  gold, dark, lod):
    """Octagonal Baroque drum, cornice, pear-shaped cupola, lantern and cross."""
    d_segs = 8
    c_segs = 12 if lod == 0 else (8 if lod == 1 else 6)
    _lathe(m, cx, cy, [(z0, r_drum), (z0 + h_drum, r_drum)], d_segs, wall)
    _lathe(m, cx, cy, [(z0 + h_drum, r_drum + 0.22),
                       (z0 + h_drum + 0.35, r_drum + 0.22)], d_segs, trim)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            wx = cx + r_drum * 0.94 * math.cos(a)
            wy = cy + r_drum * 0.94 * math.sin(a)
            m.block(wx, wy, z0 + h_drum * 0.28, 0.55, 0.55, h_drum * 0.5, dark)

    zd = z0 + h_drum + 0.35
    _lathe(m, cx, cy, [
        (zd, r_drum * 0.96),
        (zd + h_dome * 0.26, r_drum * 1.12),
        (zd + h_dome * 0.58, r_drum * 0.84),
        (zd + h_dome * 0.86, r_drum * 0.36),
        (zd + h_dome, r_drum * 0.16),
    ], c_segs, roof, smooth=(lod < 2), phase=0.0)

    zl = zd + h_dome
    h_lan = max(1.0, h_dome * 0.34)
    _lathe(m, cx, cy, [(zl, r_drum * 0.22), (zl + h_lan, r_drum * 0.22)],
           6 if lod < 2 else 4, trim, phase=0.0)
    _lathe(m, cx, cy, [
        (zl + h_lan, r_drum * 0.25),
        (zl + h_lan + 0.5, r_drum * 0.28),
        (zl + h_lan + 1.1, 0.06),
    ], 6 if lod < 2 else 4, roof, phase=0.0)
    if lod < 2:
        zf = zl + h_lan + 1.1
        m.block(cx, cy, zf, 0.38, 0.38, 0.42, gold)
        m.block(cx, cy, zf + 0.42, 0.12, 0.12, 1.35, gold)
        m.block(cx, cy, zf + 1.25, 0.12, 0.72, 0.12, gold)


def _cathedral(m, wall, trim, roof, gold, dark, lod):
    """Seven-domed Exaltation Cathedral on way/338170933 (-17.28..+17.28, -11.09..+11.09)."""
    dz = 0.0
    # Lower stone plinth and main body
    m.block(-1.8, 0.0, BASE, 31.2, 22.2, 14.4 - BASE, wall)
    # Slightly projecting N/S/W Baroque transept/portal bays
    m.block(-1.5, 0.0, BASE, 13.0, 22.8, 14.8 - BASE, wall)
    m.block(-16.9, 0.0, BASE, 1.8, 12.2, 14.8 - BASE, wall)
    # Three-sided eastern apse (x = +13.6..+17.28)
    apse = [
        (13.2, -5.8), (17.2, -2.0), (17.2, 2.9), (13.2, 5.9),
    ]
    m.prism([(x, y, BASE) for x, y in apse], [(x, y, 12.2) for x, y in apse], wall)
    m.prism([(x, y, 12.2) for x, y in apse],
            [(14.4, -2.5, 14.2), (15.5, -1.0, 14.2), (15.5, 1.4, 14.2), (14.4, 2.5, 14.2)],
            roof)

    # Belt course and upper cornice
    m.block(-1.8, 0.0, 6.5, 31.6, 22.6, 0.4, trim)
    m.block(-1.8, 0.0, 14.2, 31.8, 22.8, 0.55, trim)

    # Pitched green roofs + Baroque pediment gables
    _hip_box(m, -1.8, 0.0, 14.6, 31.0, 22.0, 2.6, roof, tx=20.0, ty=8.0)
    _hip_box(m, -1.5, 0.0, 14.8, 12.8, 22.6, 2.8, roof, tx=4.5, ty=14.0)
    # Triangular gables on W, N, S faces
    m.block(-17.3, 0.0, 14.6, 1.4, 11.4, 2.6, wall, top=(1.2, 1.2))
    for sy in (-11.1, 11.1):
        m.block(-1.5, sy, 14.6, 11.4, 1.0, 2.6, wall, top=(1.2, 0.9))

    # Tall arched Baroque windows and corner pilasters (LOD 0/1)
    if lod < 2:
        for wx in (-12.5, -6.5, -1.5, 3.5, 9.5):
            for wy in (-11.15, 11.15):
                m.block(wx, wy, 2.2, 1.25, 0.25, 2.8, dark)
                m.block(wx, wy, 7.8, 1.25, 0.25, 4.2, dark)
        for wy in (-6.2, -2.2, 2.2, 6.2):
            m.block(-17.45, wy, 7.6, 0.25, 1.2, 4.2, dark)
        m.block(-17.6, 0.0, 0.0, 0.5, 2.6, 4.2, dark)

    # Seven domes: central (28.0 m), 4 cruciform arms (25.0 m), 2 west towers (23.5 m)
    _baroque_dome(m, -1.5, 0.0, 16.5 + dz, 3.1, 5.2, 3.6, wall, trim, roof, gold, dark, lod)
    for dx, dy in ((-1.5, 7.4), (-1.5, -7.4), (-10.2, 0.0), (7.6, 0.0)):
        _baroque_dome(m, dx, dy, 15.6 + dz, 2.05, 4.3, 2.8, wall, trim, roof, gold, dark, lod)
    for wy in (-7.4, 7.4):
        _baroque_dome(m, -13.6, wy, 15.0 + dz, 1.65, 3.8, 2.5, wall, trim, roof, gold, dark, lod)


def _bell_tower(m, wall, trim, roof, gold, dark, lod):
    """Four-tier 1786 Bell Tower on way/338170934 at (1.15, 64.88), dz=+0.16, 47.0 m."""
    cx, cy = 1.15, 64.88
    dz = 0.16
    # Tier 1: 15.2 x 15.2 m gatehouse plinth to z = 11.2 m (with arched gateway passage)
    m.block(cx, cy, BASE, 15.2, 15.2, 11.2 + dz - BASE, wall)
    m.block(cx, cy, 11.0 + dz, 15.8, 15.8, 0.65, trim)
    # Gateway portal arches on +Y/-Y and +X/-X
    m.block(cx, cy + 7.62, dz, 3.6, 0.35, 6.2, dark)
    m.block(cx, cy - 7.62, dz, 3.6, 0.35, 6.2, dark)
    m.block(cx + 7.62, cy, dz, 0.35, 3.6, 6.2, dark)
    m.block(cx - 7.62, cy, dz, 0.35, 3.6, 6.2, dark)

    # Tier 2: 11.6 x 11.6 m stage (11.65..22.8 m) with corner pilasters
    m.block(cx, cy, 11.65 + dz, 11.6, 11.6, 11.15, wall)
    m.block(cx, cy, 22.6 + dz, 12.2, 12.2, 0.65, trim)
    if lod < 2:
        for sx in (-5.82, 5.82):
            m.block(cx + sx, cy, 14.5 + dz, 0.3, 2.8, 5.2, dark)
        for sy in (-5.82, 5.82):
            m.block(cx, cy + sy, 14.5 + dz, 2.8, 0.3, 5.2, dark)
        if lod == 0:
            for dx in (-4.8, 4.8):
                for dy in (-4.8, 4.8):
                    m.block(cx + dx, cy + dy, 11.65 + dz, 2.3, 2.3, 11.0, trim)

    # Tier 3: 8.8 x 8.8 m belfry stage (23.25..32.6 m)
    m.block(cx, cy, 23.25 + dz, 8.8, 8.8, 9.35, wall)
    m.block(cx, cy, 32.4 + dz, 9.4, 9.4, 0.6, trim)
    if lod < 2:
        for sx in (-4.42, 4.42):
            m.block(cx + sx, cy, 25.0 + dz, 0.3, 2.6, 5.4, dark)
        for sy in (-4.42, 4.42):
            m.block(cx, cy + sy, 25.0 + dz, 2.6, 0.3, 5.4, dark)

    # Tier 4: octagonal lantern drum + pear dome + lantern + spire/cross to 47.0 m
    _baroque_dome(m, cx, cy, 33.0 + dz, 3.3, 5.4, 4.2, wall, trim, roof, gold, dark, lod)


def _trinity_church(m, wall, trim, roof, gold, dark, lod):
    """Baroque Trinity Refectory Church on way/338170936 at (-4.18, -60.51), dz=-1.15."""
    cx, cy = -5.2, -60.5
    dz = -1.15
    m.block(cx, cy, BASE, 34.4, 15.6, 9.6 + dz - BASE, wall)
    # Three-sided eastern apse
    apse = [
        (11.8, -64.5), (15.3, -62.5), (15.3, -58.5), (11.8, -56.5),
    ]
    m.prism([(x, y, BASE) for x, y in apse], [(x, y, 8.8 + dz) for x, y in apse], wall)
    m.prism([(x, y, 8.8 + dz) for x, y in apse],
            [(12.5, -62.0, 10.6 + dz), (13.8, -61.0, 10.6 + dz),
             (13.8, -60.0, 10.6 + dz), (12.5, -59.0, 10.6 + dz)], roof)
    m.block(cx, cy, 9.4 + dz, 34.8, 16.0, 0.45, trim)
    _hip_box(m, cx, cy, 9.8 + dz, 34.2, 15.4, 3.0, roof, tx=25.0, ty=4.0)
    if lod < 2:
        for wx in (-17.0, -11.0, -5.0, 1.0, 7.0):
            for wy in (cy - 7.82, cy + 7.82):
                m.block(wx, wy, 3.2 + dz, 1.1, 0.25, 3.0, dark)
    _baroque_dome(m, 3.5, cy, 12.2 + dz, 2.0, 3.8, 2.8, wall, trim, roof, gold, dark, lod)


def build(m, lod):
    wall = material("Baroque Whitewash Stucco", (0.44, 0.42, 0.38), 0.90)
    trim = material("Limestone Pilaster Trim", (0.56, 0.54, 0.49), 0.88)
    roof = material("Painted Green Sheet-Metal", (0.13, 0.25, 0.17), 0.56, metallic=0.18)
    gold = material("Gilded Finials", (0.76, 0.57, 0.16), 0.28, metallic=0.88)
    dark = material("Recessed Windows & Arches", (0.04, 0.045, 0.05), 0.72)

    _cathedral(m, wall, trim, roof, gold, dark, lod)
    _bell_tower(m, wall, trim, roof, gold, dark, lod)
    _trinity_church(m, wall, trim, roof, gold, dark, lod)


if __name__ == "__main__":
    export("poltava-holy-cross-monastery", SIZE, build, grade=(0.0, 0.0))
