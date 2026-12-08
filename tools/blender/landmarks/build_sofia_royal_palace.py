"""Former Royal Palace, Sofia — mid-1944 state (spec 0010, R28).

The Prince's (later Tsar's) Palace: Viktor Rumpelmayer rebuilt the old konak
1880-1882 (opened 26 December 1882) and Friedrich Grünanger added the
three-storey north-east wing 1894-1896; 5,742.3 m2, 80 rooms, Second Empire
style with mansard roofs (National Gallery; Wikipedia "Royal Palace (Sofia)";
Sofia History Museum). The pinned OSM way/157740218 is the whole palace
compound: an oriented envelope of 107.60 x 52.65 m at a long-edge bearing of
109.44 deg, with the courtyard notch between the wings.

Mid-1944: the palace was the royal residence; after 9 September 1944 it became
the Council of Ministers (Wikipedia; National Gallery). The model is the
standing palace in its pre-war form, plain architectural exterior, no royal
monograms, flags or regime insignia.

Colour references (PD, shape/colour only): "Sofia Royal Palace Birdview 1920s"
and "Sofia Royal Palace - Entrance.jpg" (Wikimedia Commons, public domain).
Model and precinct are protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 109.44):
  +X  bears 109.4 deg (ESE, along the long south range)
  +Y  bears 19.4 deg (NNE, toward the north-east wing)
  +Z  up from Grade (flat Sofia ground)

Wave 29A (model-only): a solid -8.0 m foundation plinth/terrace now seats every
range (the previous model started at -3.0 m), and the Neo-Baroque exterior gains
channelled ground-floor rustication, a carriageway arch, a projecting Corinthian
portico with a dentilled sculpted pediment, framed piano-nobile windows with
alternating pediments and apron balustrades, an attic frieze, dentilled cornice,
stone balustrades, mansard dormers and chimneys, zinc standing seams and a
central mansard dome.  The height envelope (<= 25 m), footprint, heading and
pivot are unchanged and there are still no monograms or flags.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_sofia_royal_palace.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column

SIZE = (107.60, 52.647)
BASE = -8.0
HY = SIZE[1] * 0.5


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


# ---------------- facade helpers ----------------

def _ccw(ring):
    area = 0.0
    for (u0, z0), (u1, z1) in zip(ring, ring[1:] + ring[:1]):
        area += u0 * z1 - u1 * z0
    return ring if area > 0.0 else list(reversed(ring))


def _frame(cx, cy, nx, ny):
    tx, ty = -ny, nx

    def f(u, z, d=0.0):
        return (cx + tx * u + nx * d, cy + ty * u + ny * d, z)

    return f


def _extrude(m, frame, ring, d0, d1, mat):
    ring = _ccw(list(ring))
    m.prism([frame(u, z, d0) for u, z in ring],
            [frame(u, z, d1) for u, z in ring], mat)


def _arch_outline(u0, z0, w, h, segs):
    half = w * 0.5
    spring = z0 + h - half
    pts = [(u0 - half, z0), (u0 - half, spring)]
    for i in range(1, segs):
        a = math.pi - math.pi * i / segs
        pts.append((u0 + half * math.cos(a), spring + half * math.sin(a)))
    pts += [(u0 + half, spring), (u0 + half, z0)]
    return pts


def _pediment(m, frame, z0, half, rise, mat, trim, *, segmental=False, depth=0.30):
    if segmental:
        pts = [(-half, 0.0), (-half * 0.66, rise * 0.55), (-half * 0.33, rise * 0.92),
               (0.0, rise), (half * 0.33, rise * 0.92), (half * 0.66, rise * 0.55),
               (half, 0.0)]
    else:
        pts = [(-half, 0.0), (0.0, rise), (half, 0.0)]
    _extrude(m, frame, [(u, z0 + z) for u, z in pts], 0.0, depth, mat)
    # recessed tympanum
    inner = [(u * 0.84, z * 0.86) for u, z in pts]
    _extrude(m, frame, [(u, z0 + z) for u, z in inner], depth - 0.06, depth + 0.01,
             trim)
    # raking cornice
    for a, b in zip(pts, pts[1:]):
        m.beam(frame(a[0], z0 + a[1], depth + 0.05),
               frame(b[0], z0 + b[1], depth + 0.05), 0.20, trim, sides=4)


def _window(m, cx, cy, z0, w, h, nx, ny, void, wall, trim, lod, *,
            arch=True, pediment=0, apron=False, louvres=0):
    frame = _frame(cx, cy, nx, ny)
    half = w * 0.5
    if arch:
        outline = _arch_outline(0.0, z0, w, h, 6 if lod == 0 else 4)
        spring = z0 + h - half
    else:
        outline = [(-half, z0), (half, z0), (half, z0 + h), (-half, z0 + h)]
        spring = z0 + h
    m.add([frame(u, z, 0.03) for u, z in outline], [tuple(range(len(outline)))], void)
    if lod > 1:
        return
    if arch:
        _extrude(m, frame, _arch_outline(0.0, z0, w, h, 6) +
                 list(reversed(_arch_outline(0.0, z0, w - 0.30, h - 0.15, 6))),
                 0.02, 0.06, trim)
    # jambs, sill and lintel/cornice
    for s in (-1, 1):
        uu = s * (half + 0.09)
        _extrude(m, frame, [(uu - 0.10, z0), (uu + 0.10, z0),
                            (uu + 0.10, spring), (uu - 0.10, spring)], 0.02, 0.07, trim)
    _extrude(m, frame, [(-half - 0.15, z0 - 0.20), (half + 0.15, z0 - 0.20),
                        (half + 0.15, z0), (-half - 0.15, z0)], 0.02, 0.09, trim)
    if not arch:
        _extrude(m, frame, [(-half - 0.15, spring), (half + 0.15, spring),
                            (half + 0.15, spring + 0.30), (-half - 0.15, spring + 0.30)],
                 0.02, 0.07, trim)
    if louvres:
        for i in range(louvres):
            zz = z0 + 0.5 + (spring - z0 - 0.8) * i / max(1, louvres - 1)
            _extrude(m, frame, [(-half * 0.72, zz), (half * 0.72, zz),
                                (half * 0.72, zz + 0.09), (-half * 0.72, zz + 0.09)],
                     0.03, 0.08, trim)
    if apron and lod == 0:
        zb = z0 - 0.95
        _extrude(m, frame, [(-half * 0.86, zb), (half * 0.86, zb),
                            (half * 0.86, zb + 0.14), (-half * 0.86, zb + 0.14)],
                 0.02, 0.07, trim)
        _extrude(m, frame, [(-half * 0.86, zb + 0.58), (half * 0.86, zb + 0.58),
                            (half * 0.86, zb + 0.72), (-half * 0.86, zb + 0.72)],
                 0.02, 0.07, trim)
        for i in range(4):
            uu = -half * 0.66 + half * 1.32 * i / 3.0
            m.block(frame(uu, zb + 0.36, 0.05)[0], frame(uu, zb + 0.36, 0.05)[1],
                    zb + 0.14, 0.10, 0.10, 0.44, trim)
    if pediment and lod == 0:
        _pediment(m, frame, z0 + h + 0.28, half + 0.32, 0.78, wall, trim,
                  segmental=(pediment == 2), depth=0.10)


def _window_row(m, x0, x1, y, n, z0, h, nx, ny, void, wall, trim, lod, *,
                arch=True, pediment=0, apron=False, w=None):
    for i in range(n):
        cx = x0 + (x1 - x0) * (i + 0.5) / n
        ww = w or (x1 - x0) / n * 0.46
        ped = pediment
        if pediment == 1:  # alternate triangular / segmental
            ped = 1 if i % 2 == 0 else 2
        _window(m, cx, y, z0, ww, h, nx, ny, void, wall, trim, lod,
                arch=arch, pediment=ped, apron=apron)


def _balustrade(m, x0, x1, y, z0, stone, lod, *, height=1.0, posts=None):
    n = posts or max(3, int((x1 - x0) / 2.1))
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        m.block(x, y, z0, 0.15, 0.15, height, stone)
    m.block(0.5 * (x0 + x1), y, z0 + height - 0.12, x1 - x0 + 0.15, 0.20, 0.18, stone)
    m.block(0.5 * (x0 + x1), y, z0 + 0.10, x1 - x0 + 0.15, 0.20, 0.16, stone)


def _dentils(m, x0, x1, y, z0, depth, stone, lod, *, step=0.72):
    if lod > 1:
        return
    n = max(1, int((x1 - x0) / step))
    for i in range(n):
        x = x0 + (x1 - x0) * (i + 0.5) / n
        m.block(x, y, z0, step * 0.45, depth, 0.24, stone)


def _rustication(m, x0, x1, y, z0, z1, stone, stone_dark, lod, *, step=2.6):
    z = z0
    while z < z1 - 0.05:
        _box(m, x0, x1, y, y - 0.025, z, min(z + 0.14, z1), stone)
        z += 0.62
    if lod == 0:
        x = x0 + step * 0.5
        while x < x1 - 0.2:
            _box(m, x - 0.04, x + 0.04, y - 0.025, y - 0.005, z0, z1, stone_dark)
            x += step


def _chimney(m, x, y, z, brick, stone):
    _box(m, x - 0.55, x + 0.55, y - 0.38, y + 0.38, z, z + 2.6, brick)
    _box(m, x - 0.68, x + 0.68, y - 0.50, y + 0.50, z + 2.6, z + 2.9, stone)
    _box(m, x - 0.28, x - 0.10, y - 0.20, y + 0.20, z + 2.9, z + 3.25, brick)


def _dormer(m, x, y, z0, roof_mat, wall, void, trim, lod, *, round_top, depth=0.9):
    _box(m, x - 0.85, x + 0.85, y - depth, y + 0.15, z0, z0 + 1.55, wall)
    if lod < 2:
        if round_top:
            fr = _frame(x, y - depth, 0, -1)
            c = [(0.52 * math.cos(math.tau * i / 12),
                  z0 + 0.82 + 0.52 * math.sin(math.tau * i / 12)) for i in range(12)]
            m.add([fr(u, zz, 0.045) for u, zz in c], [tuple(range(12))], void)
            _circle_ring(m, fr, 0.0, z0 + 0.82, 0.52, 0.14, trim, 12, 0.10)
        else:
            _window(m, x, y - depth, z0 + 0.25, 0.90, 1.05, 0, -1, void, wall, trim,
                    lod, arch=False)
        # little gable over the dormer
        g = [(x - 0.95, y - depth - 0.10, z0 + 1.55), (x + 0.95, y - depth - 0.10, z0 + 1.55),
             (x, y - depth - 0.10, z0 + 2.30)]
        m.prism([(a, b, c) for a, b, c in g],
                [(a, b - 0.35, c) for a, b, c in g], roof_mat)


def _circle_ring(m, frame, u0, z0, r, band, mat, segs, d):
    pts_out = [(u0 + (r + band) * math.cos(math.tau * i / segs),
                z0 + (r + band) * math.sin(math.tau * i / segs)) for i in range(segs)]
    pts_in = [(u0 + r * math.cos(math.tau * i / segs),
               z0 + r * math.sin(math.tau * i / segs)) for i in range(segs)]
    _extrude(m, frame, pts_out + list(reversed(pts_in)), d, d + 0.12, mat)


def build(m, lod):
    # Cream/pale Second Empire stucco, pale stone trim, dark slate mansards.
    wall = material("Cream palace stucco", (0.305, 0.272, 0.202), 0.86)
    wall_dark = material("Weathered stucco", (0.255, 0.228, 0.173), 0.90)
    trim = material("Pale stone trim", (0.390, 0.358, 0.290), 0.80)
    rust = material("Rusticated ground-floor stone", (0.275, 0.250, 0.195), 0.88)
    roof = material("Dark slate mansard", (0.120, 0.130, 0.140), 0.72)
    roof_dark = material("Dark metal roof", (0.095, 0.105, 0.105), 0.70, 0.15)
    seam = material("Zinc standing seams", (0.200, 0.210, 0.220), 0.55, 0.35)
    brick = material("Brick chimney", (0.240, 0.105, 0.075), 0.90)
    void = material("Window void", (0.040, 0.042, 0.045), 0.95, double_sided=True)
    door = material("Bronze door", (0.22, 0.11, 0.06), 0.70, 0.15, double_sided=True)
    plinth = material("Foundation stone", (0.185, 0.170, 0.145), 0.94)

    z1, z2, z3 = 4.6, 9.6, 14.8     # storey lines
    z_eave = 15.0

    # ---- 1. Solid foundation plinth and courtyard terrace (-8.0 m) ----
    _box(m, -53.8, 37.3, -23.2, -2.9, BASE, 0.60, plinth)
    _box(m, -53.8, -22.4, -2.9, 4.0, BASE, 0.60, plinth)
    _box(m, -2.47, 20.4, -2.9, 3.16, BASE, 0.60, plinth)
    _box(m, 20.4, 37.3, -2.9, 9.53, BASE, 0.60, plinth)
    _box(m, 17.4, 53.8, 9.53, 26.32, BASE, 0.60, plinth)
    _box(m, 17.4, 20.4, 3.16, 9.53, BASE, 0.60, plinth)
    # projecting entrance-bay footing (the ring's south portico bump)
    _box(m, 1.80, 9.04, -26.32, -23.2, BASE, 0.62, plinth)

    # ---- 2. Massing (OBB-frame boxes following the mapped compound) ----
    _box(m, -53.8, 37.3, -23.2, -2.9, 0.60, z_eave, wall)
    _box(m, -53.8, -22.4, -2.9, 4.0, 0.60, z_eave, wall)
    _box(m, -2.47, 20.4, -2.9, 3.16, 0.60, z_eave + 0.8, wall)
    _box(m, 20.4, 37.3, -2.9, 9.53, 0.60, z_eave + 0.8, wall)
    _box(m, 17.4, 53.8, 9.53, 26.32, 0.60, 18.0, wall)
    _box(m, 17.4, 20.4, 3.16, 9.53, 0.60, z_eave + 0.8, wall)

    # ---- 3. String courses, quoins and cornices ----
    for x0, x1, y0, y1, h in [
            (-53.8, 37.3, -23.2, -2.9, z_eave),
            (-53.8, -22.4, -2.9, 4.0, z_eave),
            (-2.47, 20.4, -2.9, 3.16, z_eave + 0.8),
            (20.4, 37.3, -2.9, 9.53, z_eave + 0.8),
            (17.4, 53.8, 9.53, 26.32, 18.0)]:
        _box(m, x0 - 0.10, x1 + 0.10, y0 - 0.10, y1 + 0.10, h - 0.75, h + 0.18, trim)
    if lod < 2:
        # dentilled cornice on the long south front and the NE wing
        _dentils(m, -53.6, 37.1, -23.14, z_eave - 0.92, 0.10, trim, lod)
        _dentils(m, 17.6, 53.6, 9.58, 17.12, 0.10, trim, lod)
        # corner quoins
        for x0, x1, y0, y1 in ((-53.8, -53.2, -23.2, -2.9), (36.8, 37.3, -23.2, -2.9),
                               (17.4, 18.0, 9.53, 26.32), (53.2, 53.8, 9.53, 26.32)):
            z = 0.8
            k = 0
            while z < 14.6:
                if k % 2 == 0:
                    _box(m, x0, x1, y0, y1, z, z + 0.9, trim)
                z += 0.9
                k += 1

    # ---- 4. Channelled ground-floor rustication ----
    if lod < 2:
        _rustication(m, -52.6, 36.1, -23.19, 0.70, 4.45, rust, wall_dark, lod)
        _rustication(m, 18.0, 53.1, 9.54, 0.70, 4.45, rust, wall_dark, lod)

    # ---- 5. Windows: ground, piano nobile, second floor ----
    if lod < 2:
        # south front, left and right of the projecting portico bay
        _window_row(m, -51.5, 0.0, -23.2, 12, 1.05, 3.15, 0, -1, void, wall, trim, lod,
                    arch=True)
        _window_row(m, 9.4, 36.1, -23.2, 6, 1.05, 3.15, 0, -1, void, wall, trim, lod)
        _window_row(m, -51.5, 0.0, -23.2, 12, 5.45, 3.55, 0, -1, void, wall, trim, lod,
                    arch=True, pediment=1, apron=True)
        _window_row(m, 9.4, 36.1, -23.2, 6, 5.45, 3.55, 0, -1, void, wall, trim, lod,
                    arch=True, pediment=1, apron=True)
        _window_row(m, -51.5, 0.0, -23.2, 12, 10.45, 3.15, 0, -1, void, wall, trim, lod,
                    arch=False)
        _window_row(m, 9.4, 36.1, -23.2, 6, 10.45, 3.15, 0, -1, void, wall, trim, lod,
                    arch=False)
        # pavilion upper windows above the portico
        for cx in (3.2, 5.42, 7.6):
            _window(m, cx, -24.0, 5.6, 1.30, 3.45, 0, -1, void, wall, trim, lod,
                    arch=True, pediment=1, apron=True)
            _window(m, cx, -24.0, 10.5, 1.30, 3.05, 0, -1, void, wall, trim, lod,
                    arch=False)
        # courtyard faces
        _window_row(m, -48.0, -25.0, -2.9, 6, 5.45, 3.55, 0, 1, void, wall, trim, lod,
                    arch=True, pediment=1, apron=True)
        _window_row(m, 0.0, 18.0, -2.9, 5, 5.45, 3.55, 0, 1, void, wall, trim, lod,
                    arch=True, pediment=1, apron=True)
        _window_row(m, -48.0, -25.0, -2.9, 6, 10.45, 3.15, 0, 1, void, wall, trim, lod,
                    arch=False)
        _window_row(m, 0.0, 18.0, -2.9, 5, 10.45, 3.15, 0, 1, void, wall, trim, lod,
                    arch=False)
        # north-east wing, courtyard (south) and outer (north) faces
        _window_row(m, 20.0, 51.0, 9.55, 9, 6.0, 3.6, 0, -1, void, wall, trim, lod,
                    arch=True, pediment=1, apron=True)
        _window_row(m, 20.0, 51.0, 9.55, 9, 11.55, 3.6, 0, -1, void, wall, trim, lod,
                    arch=True, pediment=1)

    # ---- 6. Attic frieze and stone balustrades ----
    if lod < 2:
        for cx in range(-52, 37, 3):
            _box(m, cx - 0.9, cx + 0.9, -23.19, -23.14, 13.75, 14.35, wall_dark)
            _box(m, cx - 1.0, cx + 1.0, -23.20, -23.14, 13.68, 13.78, trim)
        _balustrade(m, -53.7, 37.2, -23.10, z_eave + 0.18, trim, lod, height=1.05,
                    posts=40)
        _balustrade(m, 17.5, 53.7, 9.62, 18.20, trim, lod, height=1.0, posts=16)
        _balustrade(m, 1.9, 8.94, -23.10, z_eave + 1.55, trim, lod, height=0.95,
                    posts=5)

    # ---- 7. Projecting Corinthian portico ----
    # stylobate steps and platform
    _box(m, 1.80, 9.04, -26.30, -26.00, 0.0, 0.22, trim)
    _box(m, 1.80, 9.04, -26.00, -25.70, 0.0, 0.44, trim)
    _box(m, 1.80, 9.04, -25.70, -23.20, 0.0, 0.62, trim)
    for cx in (2.7, 4.5, 6.3, 8.1):
        column(m, cx, -25.55, 0.62, 6.35, 0.36, trim, trim, lod)
    # entablature
    _box(m, 1.90, 8.94, -26.20, -24.0, 7.00, 7.45, trim)
    _box(m, 1.90, 8.94, -26.20, -24.0, 7.45, 7.85, wall)
    _box(m, 1.85, 8.99, -26.24, -23.95, 7.85, 8.30, trim)
    _dentils(m, 2.0, 8.84, -26.24, 7.66, 0.26, trim, lod)
    # triangular pediment with a recessed tympanum and sculpted trophy
    fr = _frame(5.42, -26.20, 0, 1)
    _extrude(m, fr, [(-3.52, 8.30), (0.0, 11.30), (3.52, 8.30)], 0.0, 1.55, trim)
    _extrude(m, fr, [(-3.20, 8.55), (0.0, 10.95), (3.20, 8.55)], -0.03, 0.0, wall_dark)
    for a, b in (((-3.52, 8.30), (0.0, 11.30)), ((0.0, 11.30), (3.52, 8.30))):
        m.beam(fr(a[0], a[1], -0.10), fr(b[0], b[1], -0.10), 0.24, trim, sides=4)
    m.beam(fr(-3.60, 8.30, -0.10), fr(3.60, 8.30, -0.10), 0.28, trim, sides=4)
    if lod == 0:
        # abstract carved trophy/cartouche in the tympanum (no royal cipher)
        m.block(5.42, -26.17, 9.25, 1.3, 0.26, 1.20, trim)
        m.block(5.42, -26.20, 9.55, 0.80, 0.28, 0.50, trim, top=(0.40, 0.18))
        m.beam((4.92, -26.22, 8.75), (5.92, -26.22, 8.75), 0.16, trim, sides=4)

    # ---- 8. Carriageway entrance recess in the pavilion ----
    _box(m, 1.80, 3.32, -24.00, -23.00, 0.60, z_eave + 1.6, wall)
    _box(m, 7.52, 9.04, -24.00, -23.00, 0.60, z_eave + 1.6, wall)
    _box(m, 3.32, 7.52, -24.00, -23.00, 5.95, z_eave + 1.6, wall)
    _box(m, 3.32, 7.52, -23.50, -23.00, 0.60, 5.95, trim)
    if lod < 2:
        frc = _frame(5.42, -24.00, 0, -1)
        outer = _arch_outline(0.0, 0.60, 5.0, 5.30, 10)
        inner = _arch_outline(0.0, 0.60, 4.2, 4.90, 10)
        _extrude(m, frc, outer + list(reversed(inner)), 0.0, 0.18, trim)
        door_pts = _arch_outline(0.0, 0.60, 4.2, 4.90, 10)
        m.add([frc(u, z, -0.48) for u, z in door_pts],
              [tuple(range(len(door_pts)))], door)
        if lod == 0:
            # rusticated voussoirs
            for i in range(9):
                a = math.pi * (i + 0.5) / 9
                uu, zz = 2.35 * math.cos(a), 3.4 + 2.35 * math.sin(a)
                m.block(frc(uu, zz, 0.20)[0], frc(uu, zz, 0.20)[1], zz - 0.28,
                        0.52, 0.18, 0.55, trim)
            _rustication(m, 1.85, 3.28, -24.02, 0.70, 5.3, rust, wall_dark, lod, step=1.2)
            _rustication(m, 7.56, 9.00, -24.02, 0.70, 5.3, rust, wall_dark, lod, step=1.2)

    # ---- 9. Roofs: separate hipped mansards per wing, with dormers/chimneys ----
    _box(m, -53.6, 37.3, -23.0, -3.2, z_eave, z_eave + 4.2, roof, top=(58.0, 6.0))
    _box(m, -53.6, -22.6, -3.0, 3.8, z_eave, z_eave + 3.6, roof, top=(20.0, 4.0))
    _box(m, -2.6, 20.3, -3.0, 3.0, z_eave + 0.8, z_eave + 4.0, roof_dark, top=(14.0, 3.0))
    _box(m, 20.3, 37.3, -3.0, 9.4, z_eave + 0.8, z_eave + 4.2, roof_dark, top=(10.0, 6.0))
    _box(m, 17.6, 53.6, 9.7, 26.1, 18.0, 23.6, roof, top=(24.0, 8.0))
    _box(m, 38.0, 53.0, 10.0, 25.8, 18.0, 24.8, roof, top=(9.0, 8.0))
    if lod < 2:
        # zinc standing seams down the south mansard and NE wing
        for x in range(-51, 37, 4):
            m.beam((x, -23.05, 15.12), (x, -16.2, 19.12), 0.08, seam, sides=4)
        for x in range(19, 53, 4):
            m.beam((x, 9.75, 18.12), (x, 13.85, 23.55), 0.08, seam, sides=4)
    if lod == 0:
        # mansard dormers: alternating bull's-eye and pedimental
        for i, x in enumerate(range(-48, 36, 10)):
            _dormer(m, x, -21.45, 15.40, roof, wall, void, trim, lod,
                    round_top=(i % 2 == 0), depth=0.75)
        for i, x in enumerate(range(22, 52, 8)):
            _dormer(m, x, 11.40, 19.05, roof, wall, void, trim, lod,
                    round_top=(i % 2 == 0), depth=0.80)
        # brick chimneys on the roof tops
        for x in (-30.0, -8.0, 14.0):
            _chimney(m, x, -13.0, 19.2, brick, trim)
        # central mansard dome over the portico bay, on a masonry pedestal
        _box(m, 2.0, 9.0, -21.4, -12.6, 15.20, 17.0, wall_dark)
        _box(m, 2.0, 9.0, -21.4, -12.6, 17.0, 19.6, wall)
        _box(m, 2.2, 8.8, -21.2, -12.8, 19.6, 19.9, trim)
        _box(m, 2.8, 8.2, -20.4, -13.6, 19.9, 23.4, roof, top=(3.2, 3.2))
        m.block(5.42, -17.0, 23.4, 2.2, 2.2, 0.35, trim)
        m.block(5.42, -17.0, 23.75, 1.25, 1.25, 0.95, roof_dark)
        m.block(5.42, -17.0, 24.70, 0.35, 0.35, 0.25, seam)


if __name__ == "__main__":
    export("sofia-royal-palace", SIZE, build, grade=(0.0, 0.0))
