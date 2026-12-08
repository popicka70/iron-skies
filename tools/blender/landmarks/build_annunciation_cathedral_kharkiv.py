"""Annunciation Cathedral, Kharkiv — mid-1944 state (spec 0010 R30b).

Mikhail Lovtsov's Neo-Byzantine cathedral, 1888-1901: 71 m long, 34 m facade,
59 m to the base of the central cross; five domes and a tiered 80 m bell
tower, with the polychrome red-brick and pale-plaster striped facades
(Wikipedia; ukraine-kiev-tour; Structurae). Closed in 1930 and used as a
stable and an oil store; reopened for worship under the German occupation in
1943 and left open after the liberation (Wikipedia; moniacs.kh.ua). It
stands, weathered and without the wartime bells.

Pinned OSM anchor: way/1341861572 in the Ukraine extract
(ukraine-261204.osm.pbf): outer ring 77.73 x 39.10 m (67 m nave plus the
semicircular east apse) at a long-edge bearing of 52.12 deg; +X NE toward
the apse (model_heading_deg 52.1). The belfry is not a separate OSM
footprint; it is authored at the west end inside the surveyed ring, where
the west block stands.

Round 12 (model-only polish, wave 22A): the 80 m belfry is opened into a true
two-tier arcade — eight deep radial piers around a dark shadow cavity with a
projecting mid string course, arched heads and a top cornice, and no bell —
so the emptied 1944 chamber reads at 240 m. The brick/plaster courses are
relief-banded (recessed plaster, projecting brick), the apse and transepts
gain traceried rose windows, the portals gain carved archivolts and stone
tympanums, and the nave roof, apse and dome carry standing seams, meridian
ribs and weathered 1944 patch strips. The footprint, heading, pivot, 71 m
plan, five domes and 80 m belfry are unchanged.

Reference photographs consulted (shape/colour only, none embedded): PD
early-20th-century Kupechesky spusk postcard (brick stripes, green domes,
tower tiers) and PD/CC BY-4.0 exteriors (see docs/art/landmark-references.md).
Model and precinct are protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 52.1):
  +X  NE along the nave toward the east apse
  +Y  NW (90 deg left of +X)
  +Z  up from Grade (flat Kharkiv ground)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_annunciation_cathedral_kharkiv.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (77.734, 39.098)
BASE = -5.0
FLOOR_BANDS = 9          # striped courses up the walls


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _lathe(m, cx, cy, levels, segs, mat, *, smooth=True, phase=0.0):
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
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=smooth)


def _dome(m, cx, cy, r, z0, height, segs, rings, mat):
    levels = [(z0 + height * math.sin(0.5 * math.pi * k / rings),
               max(0.05, r * math.cos(0.5 * math.pi * k / rings)))
              for k in range(rings + 1)]
    levels.append((z0 + height, 0.05))
    _lathe(m, cx, cy, levels, segs, mat, smooth=True)


def _cross(m, x, y, z, height, mat, thick=0.5):
    _box(m, x - thick, x + thick, y - thick * 0.3, y + thick * 0.3,
         z, z + height * 0.64, mat)
    _box(m, x - thick * 1.5, x + thick * 1.5, y - thick * 0.3,
         y + thick * 0.3, z + height * 0.38, z + height * 0.58, mat)


def _striped_wall(m, x0, x1, y0, y1, z0, z1, brick, plaster, *,
                  relief: float = 0.0):
    """Vertical wall as alternating brick and plaster courses."""
    n = FLOOR_BANDS
    step = (z1 - z0) / n
    for i in range(n):
        za, zb = z0 + i * step, z0 + (i + 1) * step
        if i % 2:
            r = relief
            _box(m, x0 + r, x1 - r, y0 + r, y1 - r, za, zb - 0.10, plaster)
        else:
            _box(m, x0, x1, y0, y1, za, zb, brick)


def _striped_drum(m, cx, cy, r, z0, z1, segs, brick, plaster, *,
                  phase=0.0, relief: float = 0.0):
    n = 5
    step = (z1 - z0) / n
    for i in range(n):
        if i % 2:
            _lathe(m, cx, cy, [(z0 + i * step, r - relief),
                               (z0 + (i + 1) * step - 0.08, r - relief)],
                   segs, plaster, smooth=True, phase=phase)
        else:
            _lathe(m, cx, cy, [(z0 + i * step, r), (z0 + (i + 1) * step, r)],
                   segs, brick, smooth=True, phase=phase)


def _face_box(m, cx, cy, ang, u, z0, z1, width, depth, mat, *, r: float):
    """A radial box on a circular face: outer face at radius r."""
    nx, ny = math.cos(ang), math.sin(ang)
    tx, ty = -ny, nx
    quad = [(cx + nx * (r - depth) + tx * (u - width * 0.5),
             cy + ny * (r - depth) + ty * (u - width * 0.5)),
            (cx + nx * r + tx * (u - width * 0.5),
             cy + ny * r + ty * (u - width * 0.5)),
            (cx + nx * r + tx * (u + width * 0.5),
             cy + ny * r + ty * (u + width * 0.5)),
            (cx + nx * (r - depth) + tx * (u + width * 0.5),
             cy + ny * (r - depth) + ty * (u + width * 0.5))]
    m.prism([(x, y, z0) for x, y in quad], [(x, y, z1) for x, y in quad], mat)


def _open_belfry(m, cx, cy, segs, brick, trim, void, *, z0=52.6, z1=62.9):
    """Two-tier open belfry: eight deep piers around a dark, empty bell chamber."""
    inner = 3.95
    outer = 5.05
    _lathe(m, cx, cy, [(z0, inner), (z1, inner)], segs, void, smooth=False,
           phase=math.pi / 8)
    for k in range(8):
        a = math.pi / 8 + k * math.tau / 8
        _face_box(m, cx, cy, a, 0.0, z0, z1, 0.98, outer - inner + 0.10, brick,
                  r=outer)
        # Arched head over each opening, in two tiers.
        om = a + math.tau / 16
        for z_spring in (56.15, 61.55):
            for s in (-2, -1, 0, 1, 2):
                u = 0.62 * s
                lift = 0.50 * math.sqrt(max(0.0, 1.0 - (u / 1.32) ** 2))
                _face_box(m, cx, cy, om, u, z_spring + lift - 0.14,
                          z_spring + lift + 0.14, 0.40, 0.60, trim, r=outer)
    # Projecting mid string course and top cornice (ring of eight segments).
    for k in range(8):
        a = math.pi / 8 + k * math.tau / 8 + math.tau / 16
        _face_box(m, cx, cy, a, 0.0, 57.10, 57.75, 3.66, 0.42, trim, r=outer)
        _face_box(m, cx, cy, a, 0.0, 62.90, 63.45, 3.72, 0.46, trim, r=outer)
        _face_box(m, cx, cy, a, 0.0, 52.60, 53.05, 3.60, 0.38, trim, r=outer)


def _arched_window(m, x, y, z, w, h, normal, void, trim, *, segs=5):
    """Flat arched dark panel on a wall face; normal is (nx, ny) outward."""
    nx, ny = normal
    tx, ty = -ny, nx
    r = w * 0.5
    profile = [(-r, 0.0), (r, 0.0), (r, h - r)]
    profile += [(r * math.cos(math.pi * i / segs), h - r + r * math.sin(math.pi * i / segs))
                for i in range(1, segs + 1)]
    profile += [(-r, h - r)]
    pts = [(x + tx * u + nx * 0.08, y + ty * u + ny * 0.08, z + v)
           for u, v in profile]
    m.add(pts, [tuple(range(len(pts)))], void)
    for a, b in zip(profile, profile[1:] + profile[:1]):
        m.beam((x + tx * a[0] + nx * 0.10, y + ty * a[0] + ny * 0.10, z + a[1]),
               (x + tx * b[0] + nx * 0.10, y + ty * b[0] + ny * 0.10, z + b[1]),
               0.22, trim)


def _panel(m, x, y, nx, ny, u0, u1, z0, z1, mat, *,
           thick: float = 0.06):
    tx, ty = -ny, nx

    def p(u, off):
        return (x + tx * u + nx * off, y + ty * u + ny * off)

    quad = [p(u0, 0.0), p(u1, 0.0), p(u1, -thick), p(u0, -thick)]
    area = sum(quad[i][0] * quad[(i + 1) % 4][1] -
               quad[(i + 1) % 4][0] * quad[i][1] for i in range(4))
    if area < 0:
        quad.reverse()
    m.prism([(px, py, z0) for px, py in quad],
            [(px, py, z1) for px, py in quad], mat)


def _portal(m, x, y, z, w, h, normal, void, trim, stone):
    """Carved portal: dark arched opening, nested archivolts and a tympanum."""
    nx, ny = normal
    tx, ty = -ny, nx
    r = w * 0.5
    # Recessed door panel plus the round-headed tympanum field.
    m.add([(x - tx * r + nx * 0.04, y - ty * r + ny * 0.04, z),
           (x + tx * r + nx * 0.04, y + ty * r + ny * 0.04, z),
           (x + tx * r + nx * 0.04, y + ty * r + ny * 0.04, z + h),
           (x - tx * r + nx * 0.04, y - ty * r + ny * 0.04, z + h)],
          [(0, 1, 2, 3)], void)
    # Tympanum: a stone half-disc over the lintel with a small carved cross.
    zt = z + h * 0.62
    profile = [(r * math.cos(math.pi * i / 8), zt + r * math.sin(math.pi * i / 8))
               for i in range(9)]
    m.add([(x + tx * u + nx * 0.09, y + ty * u + ny * 0.09, zz)
           for u, zz in profile], [tuple(range(len(profile)))], stone)
    _panel(m, x + nx * 0.10, y + ny * 0.10, nx, ny, -0.10, 0.10,
           zt + r * 0.25, zt + r * 0.75, trim)
    _panel(m, x + nx * 0.10, y + ny * 0.10, nx, ny, -0.24, 0.24,
           zt + r * 0.44, zt + r * 0.56, trim)
    # Two nested archivolts following the arch outline.
    for order, off in ((1.0, 0.10), (1.32, 0.09)):
        ring = [(r * order * math.cos(math.pi * i / 8),
                 h - r + r * order * math.sin(math.pi * i / 8)) for i in range(9)]
        for a, b in zip(ring, ring[1:]):
            m.beam((x + tx * a[0] + nx * off, y + ty * a[0] + ny * off, z + a[1]),
                   (x + tx * b[0] + nx * off, y + ty * b[0] + ny * off, z + b[1]),
                   0.20, trim)
        m.beam((x - tx * r * order + nx * off, y - ty * r * order + ny * off, z),
               (x - tx * r * order + nx * off, y - ty * r * order + ny * off, z + h - r),
               0.18, trim)
        m.beam((x + tx * r * order + nx * off, y + ty * r * order + ny * off, z),
               (x + tx * r * order + nx * off, y + ty * r * order + ny * off, z + h - r),
               0.18, trim)


def _rose(m, x, y, z, radius, normal, void, trim, *, segs=16, spokes=8):
    """Traceried rose window recessed into a wall face."""
    nx, ny = normal
    tx, ty = -ny, nx
    ring = [(x + tx * radius * math.cos(math.tau * i / segs) + nx * 0.03,
             y + ty * radius * math.cos(math.tau * i / segs) + ny * 0.03,
             z + radius * math.sin(math.tau * i / segs)) for i in range(segs)]
    back = [(px - nx * 0.08, py - ny * 0.08, pz) for px, py, pz in ring]
    m.prism(back, ring, void)
    for i in range(segs):
        a, b = ring[i], ring[(i + 1) % segs]
        m.beam((a[0] + nx * 0.04, a[1] + ny * 0.04, a[2]),
               (b[0] + nx * 0.04, b[1] + ny * 0.04, b[2]), 0.16, trim)
    for i in range(spokes):
        ang = math.tau * i / spokes
        u = radius * 0.92 * math.cos(ang)
        v = radius * 0.92 * math.sin(ang)
        m.beam((x + tx * u + nx * 0.05, y + ty * u + ny * 0.05, z + radius * 0.0),
               (x + tx * u + nx * 0.05, y + ty * u + ny * 0.05, z + v),
               0.10, trim)


def _roof_seams(m, x0, x1, y0, y1, z, roof, *, count=9, along="x"):
    """Standing seams and weathered patch strips on a low roof deck."""
    if along == "x":
        for i in range(count):
            y = y0 + (y1 - y0) * (i + 0.5) / count
            _box(m, x0 + 0.6, x1 - 0.6, y - 0.05, y + 0.05, z, z + 0.05, roof)
    else:
        for i in range(count):
            x = x0 + (x1 - x0) * (i + 0.5) / count
            _box(m, x - 0.05, x + 0.05, y0 + 0.6, y1 - 0.6, z, z + 0.05, roof)


def _dome_ribs(m, cx, cy, r, z0, height, mat, *, count=12, phase=0.0):
    """Meridian ribs following a hemispherical dome profile."""
    for i in range(count):
        a = phase + math.tau * i / count
        pts = []
        for k in range(7):
            t = 0.5 * math.pi * k / 6
            pts.append((cx + (r + 0.04) * math.cos(a) * math.cos(t),
                        cy + (r + 0.04) * math.sin(a) * math.cos(t),
                        z0 + height * math.sin(t)))
        for a0, b0 in zip(pts, pts[1:]):
            m.beam(a0, b0, 0.16, mat, depth=0.12)


def build(m, lod):
    brick = material("Red-brown brick", (0.30, 0.105, 0.07), 0.92)
    brick_dark = material("Weathered brick", (0.23, 0.085, 0.06), 0.94)
    plaster = material("Pale plaster band", (0.55, 0.51, 0.44), 0.90)
    trim = material("Pale stone trim", (0.60, 0.56, 0.48), 0.86)
    stone_relief = material("Carved tympanum stone", (0.52, 0.48, 0.41), 0.88)
    copper = material("Weathered copper dome", (0.11, 0.24, 0.19), 0.70)
    copper_dark = material("Dark copper roof", (0.08, 0.17, 0.14), 0.78)
    patina = material("Faded copper patina", (0.15, 0.30, 0.24), 0.74)
    gold = material("Muted gold cross", (0.62, 0.44, 0.13), 0.42, 0.6)
    void = material("Window void", (0.028, 0.028, 0.028), 0.96)
    relief = 0.10 if lod == 0 else 0.0

    # ---- 1. Nave body: striped brick and plaster courses -----------------
    _box(m, -33, 30, -18, 18, BASE, BASE + 1.2, brick_dark)
    _striped_wall(m, -30, 30, -16.5, 16.5, 0.0, 16.0, brick, plaster, relief=relief)
    # shallow cornice and low dark roof
    _box(m, -30.4, 30.4, -16.9, 16.9, 15.6, 16.4, trim)
    _box(m, -30.0, 30.0, -16.1, 16.1, 16.4, 18.2, copper_dark)
    if lod == 0:
        _roof_seams(m, -30, 30, -16.1, 16.1, 18.2, patina, count=11)
        _box(m, -14.0, -6.0, -16.2, -11.0, 18.2, 18.24, patina)
        _box(m, 8.0, 18.0, 6.0, 12.0, 18.2, 18.24, patina)

    # ---- 2. East apse -----------------------------------------------------
    apse = [(30.0, -10.0), (33.0, -9.6), (37.0, -6.0), (39.2, 0.0),
            (37.0, 6.0), (33.0, 9.6), (30.0, 10.0)]
    m.prism([(x, y, BASE) for x, y in apse],
            [(x, y, 15.0) for x, y in apse], brick)
    _box(m, 29.8, 39.4, -10.2, 10.2, 14.8, 15.6, trim)
    _dome(m, 36.0, 0.0, 8.4, 15.2, 3.6, 20 if lod == 0 else 12,
          5 if lod == 0 else 3, copper_dark)
    if lod == 0:
        _dome_ribs(m, 36.0, 0.0, 8.2, 15.2, 3.55, copper_dark, count=9,
                   phase=math.pi / 9)
        _rose(m, 39.24, 0.0, 8.6, 2.15, (1.0, 0.0), void, trim, segs=14)

    # ---- 3. Crossing and five domes --------------------------------------
    # central drum (12 tall arched windows) and main dome to 56 m, cross 59
    _lathe(m, 0, 0, [(16.0, 8.2), (16.9, 8.8), (17.4, 8.2)], 24 if lod == 0 else 14,
           trim)
    _striped_drum(m, 0, 0, 6.5, 17.4, 41.2, 24 if lod == 0 else 14, brick, plaster,
                  relief=0.08 if lod == 0 else 0.0)
    _lathe(m, 0, 0, [(41.0, 7.0), (42.0, 7.6), (42.6, 7.0)],
           24 if lod == 0 else 14, trim)
    if lod <= 1:
        for i in range(12 if lod == 0 else 8):
            a = math.tau * i / (12 if lod == 0 else 8)
            cx, cy = 6.55 * math.cos(a), 6.55 * math.sin(a)
            _arched_window(m, cx, cy, 20.0, 1.35, 15.0,
                           (math.cos(a), math.sin(a)), void, trim)
    _dome(m, 0, 0, 7.0, 42.6, 12.6, 28 if lod == 0 else 16,
          10 if lod == 0 else 6, copper)
    if lod == 0:
        _dome_ribs(m, 0, 0, 7.0, 42.6, 12.55, copper_dark, count=12)
        _lathe(m, 0, 0, [(49.2, 3.1), (51.4, 2.7), (53.6, 1.9)], 16, patina,
               smooth=True)
    _cross(m, 0, 0, 55.2, 3.8, gold, thick=0.36)
    # four corner cupolas on short drums
    for cx, cy in ((-15, 11), (-15, -11), (15, 11), (15, -11)):
        _lathe(m, cx, cy, [(16.0, 2.9), (21.4, 2.9)], 12 if lod == 0 else 8,
               brick)
        _dome(m, cx, cy, 2.9, 21.4, 3.8, 16 if lod == 0 else 10,
              6 if lod == 0 else 4, copper)
        if lod == 0:
            _dome_ribs(m, cx, cy, 2.9, 21.4, 3.75, copper_dark, count=6)
        _cross(m, cx, cy, 25.2, 1.8, gold, thick=0.20)

    # ---- 4. West bell tower, 80 m to the cross ---------------------------
    # Three square tiers, an open two-tier belfry, a tent spire and the cross.
    tx, ty = -31.0, 0.0
    _striped_wall(m, tx - 7.5, tx + 7.5, ty - 7.5, ty + 7.5, 0.0, 30.0,
                  brick, plaster, relief=relief)
    _box(m, tx - 7.9, tx + 7.9, ty - 7.9, ty + 7.9, 29.6, 30.6, trim)
    _striped_wall(m, tx - 6.6, tx + 6.6, ty - 6.6, ty + 6.6, 30.6, 42.0,
                  brick, plaster, relief=relief * 0.8)
    _box(m, tx - 7.0, tx + 7.0, ty - 7.0, ty + 7.0, 41.6, 42.6, trim)
    _striped_wall(m, tx - 5.7, tx + 5.7, ty - 5.7, ty + 5.7, 42.6, 52.0,
                  brick, plaster, relief=relief * 0.6)
    _box(m, tx - 6.1, tx + 6.1, ty - 6.1, ty + 6.1, 51.6, 52.6, trim)
    # open two-tier belfry stage with deep arched openings and an empty chamber
    _open_belfry(m, tx, ty, 16 if lod == 0 else 10, brick, trim, void)
    # tent spire (octagonal) to 77 m, cross to 80
    _lathe(m, tx, ty, [(63.45, 4.4), (66.0, 3.9), (70.0, 2.9), (74.0, 1.6),
                       (76.6, 0.5), (77.0, 0.1)],
           8 if lod == 0 else 6, copper_dark, phase=math.pi / 8)
    if lod == 0:
        for k in range(8):
            a = math.pi / 8 + k * math.tau / 8
            m.beam((tx + 4.35 * math.cos(a), ty + 4.35 * math.sin(a), 63.5),
                   (tx + 0.25 * math.cos(a), ty + 0.25 * math.sin(a), 76.9),
                   0.13, copper_dark, depth=0.10)
    _cross(m, tx, ty, 77.0, 3.0, gold, thick=0.30)
    # belfry west portal with a carved tympanum
    _portal(m, tx - 7.62, ty, 0.2, 4.8, 7.2, (-1.0, 0.0), void, trim,
            stone_relief)
    if lod == 0:
        _rose(m, tx - 7.55, ty, 16.0, 2.0, (-1.0, 0.0), void, trim, segs=14)

    # ---- 5. Wall windows and portals -------------------------------------
    if lod <= 1:
        for x in (-24, -12, 4, 16, 26):
            for sy in (1, -1):
                _arched_window(m, x, 17.0 * sy, 5.0, 2.4, 6.6, (0, sy), void, trim)
        for sy in (1, -1):
            _portal(m, 0, 17.02 * sy, 0.4, 4.6, 8.4, (0, sy), void, trim,
                    stone_relief)
            _rose(m, -7.0, 17.02 * sy, 9.2, 1.75, (0, sy), void, trim, segs=14)
        _arched_window(m, 31.0, 0.0, 4.0, 3.2, 6.0, (1, 0), void, trim)
    if lod == 0:
        # brick pilaster strips break the striped face
        for x in (-27, -18, -9, 0, 9, 18, 27):
            for sy in (1, -1):
                _box(m, x - 0.45, x + 0.45, 17.1 * sy if sy > 0 else -17.55,
                     17.55 if sy > 0 else -17.1, 0.0, 15.4, brick)


if __name__ == "__main__":
    export("annunciation-cathedral-kharkiv", SIZE, build, grade=(0.0, 0.0))
