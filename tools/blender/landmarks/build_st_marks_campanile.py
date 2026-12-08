"""St Mark's Campanile (Campanile di San Marco), Venice — mid-1944 state (spec 0010, italy-north-1944).

98.6 m freestanding brick bell tower on Piazza San Marco; collapsed 14 July
1902 and rebuilt 'com'era, dov'era' (as it was, where it was) in 1903-12, with
Sansovino's marble Loggetta restored at its east base. Standing intact in 1944.

Massing from CC BY 4.0 reference photo (St-Marks-Campanile-Venice-2009.jpg):
- Fluted warm terracotta-brown Venetian brick shaft (z = 0..47.2 m) with
  recessed pilaster strips (lesene), climbing marble-framed ramp windows and a
  semicircular blind-arch corbel frieze at the shaft head.
- Sansovino's white/red marble Loggetta on the east (+X) base, held inside the
  mapped envelope: three-bay triumphal arcade, columns, niches and Attic
  balustrade.
- Istrian marble open five-bay belfry loggia (z = 47.2..63.8 m) with
  Corinthian-proportion shafts, moulded sills/balustrade and recessed bronze
  bells inside a dark bell chamber.
- Brick attic stage (z = 63.8..73.0 m) with marble cornice and Lion of St Mark
  / Venetia relief panels.
- Verdigris-copper pyramidal spire with corner arris ribs, brass ball and the
  4.2 m golden Archangel Gabriel weathervane to the unchanged 98.6 m apex.

OSM anchor: way/252637693 in nord-est-261203.osm.pbf (163.8 m2, oriented
envelope 12.618 x 13.634 m, heading 59.16 deg; +X ENE toward St Mark's Basilica).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_st_marks_campanile.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material
from masonry import section

SIZE = (12.618, 13.634)
BASE = -8.0
HW = 6.08
HW_TOP = 5.72
# The mapped ring is a 12.6 x 13.6 m rectangle with a small north protrusion.
# The hidden footing fills the main body so the plan check measures the real
# footprint, while every visible stage stays inside it.
PLINTH_X = 6.26
PLINTH_Y0 = -6.76
PLINTH_Y1 = 6.10


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _column(m, cx, cy, z0, z1, r, shaft, trim, base_mat, lod, ornate=True):
    _box(m, cx - r * 1.4, cx + r * 1.4, cy - r * 1.4, cy + r * 1.4, z0,
         z0 + .55, base_mat)
    section(m, cx, cy, [(z0 + .50, r * 1.16), (z0 + .82, r),
                        (z1 - .62, r * .82), (z1 - .18, r * 1.10),
                        (z1, r * 1.22)], shaft, (10, 8, 6)[lod], math.pi / 8)
    _box(m, cx - r * 1.6, cx + r * 1.6, cy - r * 1.6, cy + r * 1.6, z1,
         z1 + .55, trim)
    if ornate and lod == 0:
        for a in (0, math.pi):
            m.beam((cx + r * 1.5 * math.cos(a), cy + r * 1.5 * math.sin(a), z1),
                   (cx + r * 1.9 * math.cos(a), cy + r * 1.9 * math.sin(a), z1 + .35),
                   .12, trim, sides=5)


def _bell(m, cx, cy, z0, z1, r, bronze, timber):
    """A recessed bronze bell hanging from a dark timber yoke."""
    m.beam((cx, cy - r * 1.25, z1 + .55), (cx, cy + r * 1.25, z1 + .55),
           .22, timber, depth=.22)
    section(m, cx, cy, [(z1 + .55, r * .18), (z1, r * .30),
                        (z1 - .25, r * .55), (z0 + .85, r * .92),
                        (z0 + .30, r * 1.02), (z0, r * .86)], bronze,
            (12, 8, 6)[1])
    m.beam((cx, cy, z0 + .15), (cx, cy, z0 - .35), .10, bronze, sides=6)


def _relief_lion(m, f, u, z, w, h, mat):
    """Low-relief winged Lion of St Mark on a face-local panel."""
    m.add([f(u - w * .5, z, .05), f(u + w * .5, z, .05),
           f(u + w * .5, z + h, .05), f(u - w * .5, z + h, .05)],
          [(0, 1, 2, 3)], mat)
    body = [(u - w * .30, z + h * .34), (u + w * .20, z + h * .40),
            (u + w * .24, z + h * .58), (u - w * .26, z + h * .52)]
    m.add([f(x, y, .16) for x, y in body], [(0, 1, 2, 3)], mat)
    # winged forequarters and raised head
    m.add([f(u - w * .12, z + h * .52, .20), f(u + w * .10, z + h * .58, .20),
           f(u + w * .06, z + h * .82, .20), f(u - w * .16, z + h * .74, .20)],
          [(0, 1, 2, 3)], mat)
    for dx, dz, ww, hh in ((-.34, .46, .26, .34), (.28, .50, .22, .28)):
        m.add([f(u + dx, z + h * dz, .22), f(u + dx + ww, z + h * dz, .22),
               f(u + dx + ww, z + h * (dz + hh), .22),
               f(u + dx, z + h * (dz + hh), .22)], [(0, 1, 2, 3)], mat)


def _relief_figure(m, f, u, z, w, h, mat):
    """A low-relief standing allegorical figure (Venetia)."""
    m.add([f(u - w * .5, z, .05), f(u + w * .5, z, .05),
           f(u + w * .5, z + h, .05), f(u - w * .5, z + h, .05)],
          [(0, 1, 2, 3)], mat)
    m.beam(f(u, z + h * .10, .16), f(u, z + h * .80, .16), w * .30, mat,
           sides=6, end_width=w * .20)
    m.add([f(u - w * .20, z + h * .78, .20), f(u + w * .20, z + h * .78, .20),
           f(u + w * .16, z + h * .98, .20), f(u - w * .16, z + h * .98, .20)],
          [(0, 1, 2, 3)], mat)
    for s in (-1, 1):
        m.beam(f(u + s * w * .14, z + h * .68, .18),
               f(u + s * w * .34, z + h * .34, .18), w * .08, mat, sides=5)


def build(mesh, lod):
    # Calibrated deep warm Venetian terracotta-brick (avoids salmon/pink lift in Godot sun!)
    brick = material("Venetian campanile brick", (.23, .085, .042), .92)
    brick_rib = material("Campanile brick lesene", (.185, .068, .034), .95)
    brick_dim = material("Campanile recessed brick", (.155, .058, .030), .95)
    marble = material("Istrian marble belfry", (.68, .65, .59), .80)
    marble_warm = material("Istrian marble warm face", (.62, .53, .46), .84)
    marble_base = material("Istrian stone plinth", (.48, .46, .41), .88)
    spire_copper = material("Campanile verdigris copper spire", (.20, .34, .25), .68, .18)
    dark = material("Belfry chamber shadow", (.040, .038, .036), .96)
    bronze = material("Belfry bronze bells", (.24, .14, .055), .48, .62)
    timber = material("Bell chamber timber", (.16, .12, .09), .92)
    brass = material("Gilded brass ball", (.70, .55, .20), .38, .72)
    gold = material("Archangel Gabriel gilded statue", (.76, .58, .18), .36, .78)
    footing = material("Below-grade footings", (.20, .19, .16), .98)
    glass = material("Ramp window shadow", (.055, .048, .040), .96,
                     double_sided=True)
    m = mesh

    # 1. Hidden stepped footing fills the mapped main body; visible Istrian
    # stone plinth above grade.
    _box(m, -PLINTH_X, PLINTH_X, PLINTH_Y0, PLINTH_Y1, BASE, 0.0, footing)
    _box(m, -6.18, 6.18, -6.62, 6.06, 0.0, 1.5, marble_base)
    _box(m, -6.10, 6.10, -6.55, 6.02, 1.5, 3.0, marble_base)

    # 2. Tapered fluted Venetian brick shaft (z = 3.0..47.2 m, 12.2 -> 11.4 m)
    mesh.block(0.0, 0.0, 3.0, HW * 2, HW * 2, 44.2, brick,
               top=(HW_TOP * 2, HW_TOP * 2))

    # Recessed brick pilaster strips (lesene) and dark flutes on all four faces.
    if lod < 2:
        for sgn in (-1, 1):
            for u in (-3.55, -1.80, 0.0, 1.80, 3.55):
                mesh.beam((sgn * (HW + .02), u, 3.4),
                          (sgn * (HW_TOP + .02), u, 47.0),
                          .46, brick_rib, depth=.20)
                mesh.beam((u, sgn * (HW + .02), 3.4),
                          (u, sgn * (HW_TOP + .02), 47.0),
                          .46, brick_rib, depth=.20)
        if lod == 0:
            for sgn in (-1, 1):
                for u in (-4.35, -2.70, -0.90, 0.90, 2.70, 4.35):
                    mesh.beam((sgn * (HW + .03), u, 4.2),
                              (sgn * (HW_TOP + .03), u, 46.6),
                              .13, brick_dim, depth=.05)
                    mesh.beam((u, sgn * (HW + .03), 4.2),
                              (u, sgn * (HW_TOP + .03), 46.6),
                              .13, brick_dim, depth=.05)
        if lod == 0:
            # Semi-circular blind-arch corbel frieze at the shaft head.
            for sgn in (-1, 1):
                for k in range(5):
                    u = -4.2 + 2.1 * k
                    _blind_arch(m, u, sgn * (HW - .05), 45.4, 1.55, 1.55,
                                brick_dim, marble, sgn, axis=(1, 0))
                    _blind_arch(m, sgn * (HW - .05), u, 45.4, 1.55, 1.55,
                                brick_dim, marble, sgn, axis=(0, 1))

    # Small pale Istrian-framed ramp windows climbing the shaft.
    if lod < 2:
        for wz in (12.0, 20.0, 28.0, 36.0, 43.0):
            t = (wz - 3.0) / 44.2
            hw_z = HW + (HW_TOP - HW) * t
            for along in (-2.35, 2.35):
                for sgn in (-1, 1):
                    _ramp_window(m, along, sgn * hw_z, wz, marble, glass, sgn)
                    _ramp_window(m, along, sgn * hw_z, wz, marble, glass,
                                 axis="y", sign=sgn)

    # 3. Sansovino's marble Loggetta on the east (+X) base, folded into the
    # mapped envelope: three-bay triumphal arcade, columns and Attic balustrade.
    lx0, lx1 = 5.55, 6.25
    _box(m, lx0, lx1, -5.55, 5.55, 0.0, 1.0, marble_base)
    if lod < 2:
        for y in (-3.55, -1.20, 1.20, 3.55):
            _column(m, 6.05, y, 1.0, 6.55, .15, marble_warm, marble, marble_base,
                    lod)
        for y in (-2.375, 0.0, 2.375):
            _arcade_bay(m, 6.20, y, 1.0, 4.55, 0.98, dark, marble, lod)
            if lod == 0:
                # small niche with a statue in the spandrel above each arch
                m.add([(6.215, y - .24, 5.45), (6.215, y + .24, 5.45),
                       (6.215, y + .24, 6.18), (6.215, y - .24, 6.18)],
                      [(0, 1, 2, 3)], dark)
                m.beam((6.23, y, 5.55), (6.23, y, 6.05), .14, marble_warm,
                       sides=5, end_width=.08)
        _box(m, lx0, lx1 + .02, -5.60, 5.60, 6.55, 7.25, marble)
        _box(m, lx0, lx1 + .02, -5.60, 5.60, 7.25, 7.55, marble_warm)
        if lod == 0:
            for y in (-5.3, -3.2, -1.1, 1.1, 3.2, 5.3):
                _box(m, 6.18, 6.27, y - .18, y + .18, 7.55, 8.55, marble)
            _box(m, 6.16, 6.28, -5.55, 5.55, 8.45, 8.75, marble)
        _box(m, lx0, lx1, -5.55, 5.55, 8.75, 10.1, marble_base)

    # 4. Istrian marble cornice and open five-bay belfry loggia (z = 47.2..63.8 m)
    _box(m, -6.05, 6.05, -6.05, 6.05, 47.2, 51.0, marble)
    _box(m, -4.70, 4.70, -4.70, 4.70, 51.0, 61.3, dark)
    # Four corner piers.
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box(m, sx * 5.00 - .98, sx * 5.00 + .98,
                 sy * 5.00 - .98, sy * 5.00 + .98, 51.0, 61.4, marble)
    # Four intermediate Corinthian-proportion shafts per face (five bays).
    if lod < 2:
        for u in (-2.85, -0.95, 0.95, 2.85):
            for sgn in (-1, 1):
                _column(m, u, sgn * 5.02, 51.0, 60.55, .26, marble_warm, marble,
                        marble_base, lod, ornate=False)
                _column(m, sgn * 5.02, u, 51.0, 60.55, .26, marble_warm, marble,
                        marble_base, lod, ornate=False)
    # Five recessed bronze bells inside the dark chamber, hung from a timber
    # frame tied back to the chamber walls.
    if lod < 2:
        for a, b in (((-4.6, 0, 59.15), (4.6, 0, 59.15)),
                     ((0, -4.6, 59.15), (0, 4.6, 59.15))):
            m.beam(a, b, .24, timber, depth=.24)
        for bx, by, rr in ((0.0, 0.0, .82), (-2.35, 0.0, .72), (2.35, 0.0, .72),
                           (0.0, -2.35, .72), (0.0, 2.35, .72)):
            _bell(m, bx, by, 52.0, 58.5, rr, bronze, timber)
    # Heavy projecting belfry balustrade and entablature cornice.
    _box(m, -6.05, 6.05, -6.05, 6.05, 60.45, 61.6, marble)
    if lod == 0:
        for sgn in (-1, 1):
            for k in range(1, 8):
                u = -5.2 + 10.4 * k / 8
                _box(m, u - .16, u + .16, sgn * 5.93 - .20, sgn * 5.93 + .20,
                     61.6, 62.35, marble)
                _box(m, sgn * 5.93 - .20, sgn * 5.93 + .20, u - .16, u + .16,
                     61.6, 62.35, marble)
    _box(m, -5.85, 5.85, -5.85, 5.85, 62.35, 63.8, marble)

    # 5. Brick Attic Stage with Marble Relief Panels (z = 63.8..73.0 m)
    _box(m, -5.25, 5.25, -5.25, 5.25, 63.8, 71.8, brick)
    _box(m, -5.75, 5.75, -5.75, 5.75, 71.6, 73.0, marble)
    if lod < 2:
        for sgn in (-1, 1):
            _relief_lion(m, face(0, sgn * 5.28, 0, 0, sgn), 0, 65.6, 3.3, 3.9,
                         marble)
            _relief_figure(m, face(sgn * 5.28, 0, 0, sgn, 0), 0, 65.6, 3.0, 3.9,
                           marble_warm)
            # marble frame around each panel
            for f, u in ((face(0, sgn * 5.30, 0, 0, sgn), 0),
                         (face(sgn * 5.30, 0, 0, sgn, 0), 0)):
                _box(m, -2.05, 2.05, sgn * 5.30 - .10, sgn * 5.30 + .10, 65.2,
                     65.55, marble)
                _box(m, -2.05, 2.05, sgn * 5.30 - .10, sgn * 5.30 + .10, 69.8,
                     70.15, marble)

    # 6. Verdigris-copper pyramidal spire with corner arris ribs.
    _box(m, -5.55, 5.55, -5.55, 5.55, 73.0, 73.55, marble)
    sp_lo = [(-5.45, -5.45, 73.5), (5.45, -5.45, 73.5), (5.45, 5.45, 73.5), (-5.45, 5.45, 73.5)]
    sp_hi = [(-0.55, -0.55, 94.4), (0.55, -0.55, 94.4), (0.55, 0.55, 94.4), (-0.55, 0.55, 94.4)]
    mesh.prism(sp_lo, sp_hi, spire_copper)
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                mesh.beam((sx * 5.45, sy * 5.45, 73.4), (sx * 0.55, sy * 0.55, 94.4),
                          .36, marble, sides=4)
        for frac in (.30, .58, .82):
            z = 73.5 + (94.4 - 73.5) * frac
            half = 5.45 + (0.55 - 5.45) * frac
            for k in range(4):
                a0 = k * math.pi / 2
                a1 = a0 + math.pi / 2
                mesh.beam((half * math.cos(a0), half * math.sin(a0), z),
                          (half * math.cos(a1), half * math.sin(a1), z),
                          .16, marble, sides=4)

    # 7. Brass ball and gilded Archangel Gabriel weathervane (to 98.6 m).
    section(m, 0, 0, [(94.35, .22), (94.55, .42), (94.95, .42), (95.15, .22)],
            brass, (10, 8, 6)[lod])
    _box(m, -.55, .55, -.55, .55, 95.0, 95.35, marble)
    if lod < 2:
        m.beam((0.0, 0.0, 95.3), (0.0, 0.0, 97.6), .55, gold, sides=8,
               end_width=.30)
        # spread wings and raised sword arm
        m.beam((0.0, -1.55, 96.35), (0.0, 1.55, 97.15), .34, gold, sides=4,
               end_width=.12)
        m.beam((-0.45, 0.0, 96.9), (0.90, 0.0, 97.55), .16, gold, sides=4,
               end_width=.06)
        m.beam((0.0, 0.0, 97.6), (0.0, 0.0, 98.6), .20, gold, sides=6,
               end_width=.05)
    else:
        m.beam((0.0, 0.0, 95.3), (0.0, 0.0, 98.6), .30, gold, sides=6,
               end_width=.05)


def _blind_arch(m, u, v, z, w, h, glass, trim, sign, axis=(1, 0)):
    """A shallow semicircular blind arch applied to a shaft face."""
    r = w * 0.5
    n = 8
    if axis == (1, 0):
        pts = [(-r, 0), (r, 0)] + [(r * math.cos(math.pi * i / n),
                                    r * math.sin(math.pi * i / n))
                                   for i in range(1, n + 1)]
        f = face(u, v, 0, 0, sign)
    else:
        pts = [(-r, 0), (r, 0)] + [(r * math.cos(math.pi * i / n),
                                    r * math.sin(math.pi * i / n))
                                   for i in range(1, n + 1)]
        f = face(v, u, 0, sign, 0)
    m.add([f(uu, z + hh, .04) for uu, hh in pts],
          [tuple(range(len(pts)))], glass)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        m.beam(f(a[0], z + a[1], .10), f(b[0], z + b[1], .10), .10, trim)


def _ramp_window(m, u, v, z, marble, glass, sign, axis="x"):
    if axis == "x":
        _box(m, u - .65, u + .65, v - .14, v + .14, z, z + 1.9, marble)
        _box(m, u - .44, u + .44, v + sign * .02 - .14, v + sign * .02 + .14,
             z + .22, z + 1.68, glass)
    else:
        _box(m, v - .14, v + .14, u - .65, u + .65, z, z + 1.9, marble)
        _box(m, v + sign * .02 - .14, v + sign * .02 + .14, u - .44, u + .44,
             z + .22, z + 1.68, glass)


def _arcade_bay(m, x, cy, z0, spring, r, glass, trim, lod):
    """Three-bay Loggetta arcade opening with a semicircular head."""
    n = (10, 6, 4)[lod]
    pts = [(-r, z0), (r, z0), (r, spring)]
    pts += [(r * math.cos(math.pi * i / n), spring + r * math.sin(math.pi * i / n))
            for i in range(1, n + 1)]
    pts += [(-r, spring)]
    m.add([(x, cy + uu, zz) for uu, zz in pts],
          [tuple(range(len(pts)))], glass)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        m.beam((x, cy + a[0], a[1]), (x, cy + b[0], b[1]), .10, trim)


if __name__ == "__main__":
    export("st-marks-campanile", SIZE, build, grade=(0.0, 0.0))
