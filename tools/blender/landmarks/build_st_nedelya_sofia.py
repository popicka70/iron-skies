"""St Nedelya Church, Sofia — mid-1944 state (spec 0010, R28).

Byzantine Revival metropolitan cathedral rebuilt 1927-1933 by Ivan Vasilyov and
Dimitar Tsolov after the 16 April 1925 bomb attack. Published naos 30 m long,
15.5 m wide, 31 m to the dome apex (Wikipedia; sofia.bg; Structurae). The pinned
OSM way/162789700 encloses the whole church including the ambulatory and the
projecting east apse: an oriented envelope of 48.16 x 27.42 m at a long-edge
bearing of 77.77 deg. The model follows that mapped building footprint.

Mid-1944: rebuilt church standing; the January-April 1944 raids broke the roof
and the outer entrance-vestibule roof (ancient-history-sites; bg.wikipedia). No
regime insignia.

Colour references (CC BY 2.0, shape/colour only): "Cathedral Church Sveta
Nedelya (23997070048).jpg" (Wikimedia Commons). Model and precinct are
protected project assets (ADR-0015).

Wave 17A model-only polish keeps the exact `size_m` frame, heading, pivot and
31.868 m central-dome/ cross apex. It replaces the chalk-white wall with warm
grey-beige banded travertine/sandstone courses, shrinks the central drum and
dome so they sit cleanly on the naos, adds the four copper quarter-domes that
cluster round the drum and the row of seven green domelets over the west
portico, and builds a real recessed west portico with columns, entablature,
raking pediment, tympanum and oculus. Windows gain recessed reveals and arched
stone frames. No footprint, placement or silhouette datum changes.

Coordinate frame (model_heading_deg = 77.7673):
  +X  bears 77.8 deg (ENE, toward the east apse)
  +Y  bears 347.8 deg (slightly west of north)
  +Z  up from Grade (flat Sofia ground)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_st_nedelya_sofia.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (48.16, 27.42)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    za, zb = sorted((z0, z1))
    m.block(0.5 * (xa + xb), 0.5 * (ya + yb), za, xb - xa, yb - ya,
            zb - za, mat, top=top)


def _cyl(m, cx, cy, r, z0, z1, segs, mat):
    lo = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + r * math.cos(math.tau * i / segs),
           cy + r * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _lathe(m, cx, cy, levels, segs, mat, *, smooth=True):
    rings = [[(cx + r * math.cos(math.tau * i / segs),
               cy + r * math.sin(math.tau * i / segs), z)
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
    levels = []
    for k in range(rings + 1):
        phi = 0.5 * math.pi * k / rings
        levels.append((z0 + height * math.sin(phi), max(0.05, r * math.cos(phi))))
    levels.append((z0 + height, 0.05))
    _lathe(m, cx, cy, levels, segs, mat)


def _dome_xy(m, cx, cy, rx, ry, z0, height, segs, rings, mat):
    """Elliptical dome (used for the wide, shallow east-apse conch)."""
    levels = []
    for k in range(rings + 1):
        phi = 0.5 * math.pi * k / rings
        levels.append((z0 + height * math.sin(phi),
                       max(0.05, rx * math.cos(phi)),
                       max(0.05, ry * math.cos(phi))))
    levels.append((z0 + height, 0.05, 0.05))
    rings_v = [[(cx + rxo * math.cos(math.tau * i / segs),
                 cy + ryo * math.sin(math.tau * i / segs), z)
                for i in range(segs)] for z, rxo, ryo in levels]
    start = len(m.verts)
    for ring in rings_v:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings_v) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings_v) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=True)


def _cross(m, x, y, z, height, mat, thick=0.35, slant=False):
    _box(m, x - thick, x + thick, y - thick * 0.3, y + thick * 0.3,
         z, z + height * 0.62, mat)
    _box(m, x - thick * 1.5, x + thick * 1.5, y - thick * 0.3,
         y + thick * 0.3, z + height * 0.38, z + height * 0.58, mat)
    if slant:
        m.beam((x - thick * 1.1, y, z + height * 0.24),
               (x + thick * 1.1, y, z + height * 0.17),
               thick * 0.40, mat, sides=4)


def _face_basis(axis, sign):
    if axis == "x":
        return ((sign, 0.0, 0.0), (0.0, sign, 0.0), (0.0, 0.0, 1.0))
    return ((0.0, sign, 0.0), (-sign, 0.0, 0.0), (0.0, 0.0, 1.0))


def _plane(m, origin, u, v, points, mat):
    n = (u[1] * v[2] - u[2] * v[1],
         u[2] * v[0] - u[0] * v[2],
         u[0] * v[1] - u[1] * v[0])
    verts = [(origin[0] + a * u[0] + b * v[0],
              origin[1] + a * u[1] + b * v[1],
              origin[2] + a * u[2] + b * v[2]) for a, b in points]
    for i in range(len(verts) - 2):
        p0, p1, p2 = verts[i], verts[i + 1], verts[i + 2]
        cx = ((p1[1] - p0[1]) * (p2[2] - p0[2]) -
              (p1[2] - p0[2]) * (p2[1] - p0[1]))
        cy = ((p1[2] - p0[2]) * (p2[0] - p0[0]) -
              (p1[0] - p0[0]) * (p2[2] - p0[2]))
        cz = ((p1[0] - p0[0]) * (p2[1] - p0[1]) -
              (p1[1] - p0[1]) * (p2[0] - p0[0]))
        if cx * n[0] + cy * n[1] + cz * n[2] > 1e-12:
            break
    else:
        raise ValueError("inward winding on a wall plane")
    m.add(verts, [tuple(range(len(verts)))], mat)


def _arch_panel(m, axis, sign, face, cu, z0, width, height, mat, *,
                depth=0.03, segs=5):
    n, u, v = _face_basis(axis, sign)
    origin = (face + sign * depth, cu, 0.0) if axis == "x" else (cu, face + sign * depth, 0.0)
    r = width * 0.5
    h = max(0.1, height - r)
    pts = [(-r, 0.0), (r, 0.0), (r, h)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((r * math.cos(a), h + r * math.sin(a)))
    pts += [(-r, h), (-r, 0.0)]
    pts = [(a, z0 + b) for a, b in pts]
    _plane(m, origin, u, v, pts, mat)


def _arch_trim(m, axis, sign, face, cu, z0, width, height, mat, *, segs=5):
    n, u, v = _face_basis(axis, sign)
    r = width * 0.5
    h = max(0.1, height - r)
    def box(a0, a1, b0, b1):
        if axis == "x":
            _box(m, face, face + sign * 0.14, cu + a0, cu + a1,
                 z0 + b0, z0 + b1, mat)
        else:
            _box(m, cu + a0, cu + a1, face, face + sign * 0.14,
                 z0 + b0, z0 + b1, mat)
    for side in (-1.0, 1.0):
        box(side * r - 0.14, side * r + 0.14, 0.0, h + 0.10)
    box(-r - 0.16, r + 0.16, -0.16, 0.0)
    for i in range(segs):
        a0 = math.pi * i / segs
        a1 = math.pi * (i + 1) / segs
        p0 = (cu + r * math.cos(a0), z0 + h + r * math.sin(a0))
        p1 = (cu + r * math.cos(a1), z0 + h + r * math.sin(a1))
        if axis == "x":
            m.beam((face + sign * 0.06, p0[0], p0[1]),
                   (face + sign * 0.06, p1[0], p1[1]), 0.16, mat,
                   depth=0.10, sides=4)
        else:
            m.beam((p0[0], face + sign * 0.06, p0[1]),
                   (p1[0], face + sign * 0.06, p1[1]), 0.16, mat,
                   depth=0.10, sides=4)


def _edge_window(m, p0, p1, z0, width, height, mat_void, mat_trim, lod,
                 segs=5):
    """Arched recessed reveal on one edge of a polygonal apse."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    tx, ty = dx / length, dy / length
    nx, ny = ty, -tx
    cx, cy = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
    r = width * 0.5
    h = max(0.1, height - r)
    pts = [(-r, 0.0), (r, 0.0), (r, h)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((r * math.cos(a), h + r * math.sin(a)))
    pts += [(-r, h), (-r, 0.0)]
    _plane(m, (cx + nx * 0.04, cy + ny * 0.04, 0.0),
           (tx, ty, 0.0), (0.0, 0.0, 1.0),
           [(a, z0 + b) for a, b in pts], mat_void)
    if lod == 2:
        return
    for side in (-1.0, 1.0):
        ox, oy = cx + tx * side * r + nx * 0.09, cy + ty * side * r + ny * 0.09
        m.beam((ox, oy, z0), (ox, oy, z0 + h + 0.08), 0.14, mat_trim,
               depth=0.10, sides=4)
    m.beam((cx - tx * r + nx * 0.09, cy - ty * r + ny * 0.09, z0 - 0.10),
           (cx + tx * r + nx * 0.09, cy + ty * r + ny * 0.09, z0 - 0.10),
           0.16, mat_trim, depth=0.10, sides=4)


def _curved_drum_window(m, cx, cy, r, a, z0, z1, hw, void, trim, lod):
    ca, sa = math.cos(a), math.sin(a)
    tx, ty = -sa, ca
    spring = z1 - 1.3
    pts = [
        (cx + r * ca - tx * hw, cy + r * sa - ty * hw, z0),
        (cx + r * ca + tx * hw, cy + r * sa + ty * hw, z0),
        (cx + r * ca + tx * hw, cy + r * sa + ty * hw, spring),
        (cx + r * ca + tx * hw * 0.55, cy + r * sa + ty * hw * 0.55, z1 - 0.5),
        (cx + r * ca, cy + r * sa, z1),
        (cx + r * ca - tx * hw * 0.55, cy + r * sa - ty * hw * 0.55, z1 - 0.5),
        (cx + r * ca - tx * hw, cy + r * sa - ty * hw, spring),
    ]
    m.add(pts, [tuple(range(7))], void)
    if lod == 0:
        for s in (-1.0, 1.0):
            _box(m, cx + r * ca + tx * (s * hw + s * 0.16) - 0.10,
                 cx + r * ca + tx * (s * hw + s * 0.16) + 0.10,
                 cy + r * sa + ty * (s * hw + s * 0.16) - 0.10,
                 cy + r * sa + ty * (s * hw + s * 0.16) + 0.10,
                 z0 - 0.1, spring + 0.1, trim)


def _column(m, cx, cy, z0, z1, r, stone, trim, lod):
    if lod == 2:
        _box(m, cx - r * 1.35, cx + r * 1.35, cy - r * 1.35,
             cy + r * 1.35, z0, z1, stone)
        return
    segs = 12 if lod == 0 else 8
    _box(m, cx - r * 1.42, cx + r * 1.42, cy - r * 1.42, cy + r * 1.42,
         z0, z0 + .20, trim)
    _lathe(m, cx, cy, [(z0 + .20, r * 1.24), (z0 + .34, r * 1.08),
                       (z0 + .50, r * .98), (z1 - .60, r * .84),
                       (z1 - .38, r * .94), (z1 - .22, r * 1.20),
                       (z1, r * 1.24)], segs, stone)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            _box(m, cx + math.cos(a) * r * .90 - .035,
                 cx + math.cos(a) * r * .90 + .035,
                 cy + math.sin(a) * r * .90 - .035,
                 cy + math.sin(a) * r * .90 + .035,
                 z0 + .58, z1 - .66, trim)
        for sy in (-1, 1):
            _box(m, cx - r * .55, cx + r * .55,
                 cy + sy * r * .86 - r * .22,
                 cy + sy * r * .86 + r * .22,
                 z1 - .55, z1 - .18, stone)
    _box(m, cx - r * 1.30, cx + r * 1.30, cy - r * 1.30, cy + r * 1.30,
         z1 - .18, z1, trim)


def _band_poly(m, pts, z0, z1, mat, offset=0.02):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    rmax = max(math.hypot(p[0] - cx, p[1] - cy) for p in pts)
    scale = 1.0 + offset / rmax
    out = [(cx + (p[0] - cx) * scale, cy + (p[1] - cy) * scale)
           for p in pts]
    m.prism([(x, y, z0) for x, y in out],
            [(x, y, z1) for x, y in out], mat)


def build(m, lod):
    # Warm grey-beige travertine and sandstone, pale bands, green copper.
    stone = material("Warm grey travertine", (0.40, 0.36, 0.30), 0.86)
    stone_dark = material("Weathered travertine", (0.33, 0.30, 0.25), 0.90)
    band = material("Travertine course band", (0.45, 0.40, 0.33), 0.88)
    brick_band = material("Travertine brick course", (0.30, 0.155, 0.105), 0.90)
    trim = material("Pale stone band", (0.52, 0.47, 0.39), 0.82)
    copper = material("Weathered copper dome", (0.13, 0.30, 0.23), 0.70)
    copper_dark = material("Dark copper roof", (0.10, 0.22, 0.18), 0.76)
    roof = material("Dark lead roof", (0.16, 0.17, 0.16), 0.80)
    void = material("Window void", (0.04, 0.04, 0.038), 0.95)
    door = material("Bronze door", (0.22, 0.10, 0.06), 0.70, 0.15)

    z_eave = 14.5
    z_base = -3.0
    segs_hi = 24 if lod == 0 else (14 if lod == 1 else 8)

    # ---- 1. Body and east apse (west face set back behind the new portico) ----
    _box(m, -23.2, 15.6, -13.6, 13.6, z_base, z_eave, stone)
    apse = [(15.6, -10.0), (18.5, -9.0), (21.5, -6.0), (23.4, -2.5),
            (24.0, 0.0), (23.4, 2.5), (21.5, 6.0), (18.5, 9.0), (15.6, 10.0)]
    m.prism([(x, y, z_base) for x, y in apse],
            [(x, y, z_eave) for x, y in apse], stone)
    # Plinth and cornice bands.
    _box(m, -23.2, 15.8, -13.8, 13.8, z_base, 1.6, stone_dark)
    _box(m, -24.2, -23.2, -13.8, 13.8, z_base, 1.6, stone_dark)
    _box(m, -24.3, 15.9, -13.9, 13.9, z_eave - 0.9, z_eave + 0.3, trim)
    _box(m, -23.2, 15.8, -13.8, 13.8, 8.2, 8.9, trim)

    # ---- 2. Warm banded courses and bay pilasters ----
    z_bands = (2.2, 3.8, 5.4, 7.0, 9.6, 11.2, 12.8)
    for i, z in enumerate(z_bands):
        mat = brick_band if i % 2 else band
        # project the course 0.07 m proud of the wall: real horizontal relief
        _box(m, -23.24, 15.64, -13.675, 13.675, z, z + 0.20, mat)
        _box(m, -23.27, -23.19, -13.675, 13.675, z, z + 0.20, mat)
        _band_poly(m, apse, z, z + 0.20, mat, offset=0.05)
    if lod <= 1:
        for x in (-18.0, -14.0, -10.0, -6.0, -2.0, 2.0, 6.0, 10.0, 14.0):
            for y, sgn in ((13.6, 1), (-13.6, -1)):
                _box(m, x - 0.16, x + 0.16, y - 0.03 * sgn, y + 0.14 * sgn,
                     1.6, z_eave - 0.9, stone_dark)
                # moulded pilaster base and capital on the same footprint
                _box(m, x - 0.16, x + 0.16, y - 0.03 * sgn, y + 0.14 * sgn,
                     1.45, 1.72, trim)
                _box(m, x - 0.16, x + 0.16, y - 0.03 * sgn, y + 0.14 * sgn,
                     z_eave - 1.28, z_eave - 1.02, trim)

    # ---- 3. Arched windows with recessed reveals ----
    if lod <= 1:
        for y, sgn in ((13.62, 1), (-13.62, -1)):
            for cx in (-20.0, -16.0, -12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0):
                _arch_panel(m, "y", sgn, y, cx, 4.8, 2.1, 5.7, void,
                            depth=0.035)
                _arch_trim(m, "y", sgn, y, cx, 4.8, 2.1, 5.7, trim)
        # West portals behind the portico columns.
        for k in (-4.2, 0.0, 4.2):
            _arch_panel(m, "x", -1, -23.2, k, 1.0, 2.0, 5.2, void,
                        depth=0.035)
            _arch_trim(m, "x", -1, -23.2, k, 1.0, 2.0, 5.2, trim)
            if lod == 0:
                # outer order: a second, deeper archivolt and a keystone
                _arch_trim(m, "x", -1, -23.26, k, 1.0, 2.0, 5.2,
                           stone_dark)
                _box(m, -23.45, -23.26, k - .22, k + .22,
                     6.05, 6.55, trim)
                _box(m, -23.44, -23.27, k - .18, k + .18,
                     1.0, 1.28, trim)
    if lod == 0:
        for i in range(25):
            yy = -12.6 + i * (25.2 / 24.0)
            _box(m, -24.02, -23.78, yy - .20, yy + .20,
                 7.28, 7.56, trim)

    # ---- 4. West portico: columns, entablature, pediment and tympanum ----
    _box(m, -24.0, -23.2, -13.6, 13.6, 1.6, 2.1, trim)
    _box(m, -24.0, -23.0, -13.4, 13.4, 7.6, 9.2, trim)
    _box(m, -24.1, -22.9, -13.45, 13.45, 9.2, 9.55, stone_dark)
    for y in (-11.4, -8.1, -4.8, -1.5, 1.5, 4.8, 8.1, 11.4):
        _column(m, -23.55, y, 2.1, 7.6, 0.44, stone, trim, lod)
    if lod <= 1:
        # Raking pediment beams and the recessed tympanum plane.
        for sy in (-1.0, 1.0):
            m.beam((-23.8, sy * 11.0, 9.55), (-23.8, 0.0, 13.45),
                   0.62, trim, depth=0.72, sides=4)
        m.beam((-23.8, -11.0, 9.55), (-23.8, 11.0, 9.55),
               0.55, trim, depth=0.60, sides=4)
        _plane(m, (-23.7, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0),
               [(10.6, 9.8), (0.0, 13.2), (-10.6, 9.8)], stone_dark)
        # Oculus in the tympanum.
        ring = [(1.15 * math.cos(math.tau * i / 12),
                 11.35 + 1.15 * math.sin(math.tau * i / 12))
                for i in range(12)]
        _plane(m, (-23.69, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0),
               ring, trim)
        _plane(m, (-23.66, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0),
               [(0.78 * math.cos(math.tau * i / 12),
                 11.35 + 0.78 * math.sin(math.tau * i / 12))
                for i in range(12)], void)
        _cross(m, -23.75, 0.0, 13.45, 1.05, trim, thick=0.16, slant=False)
    # Row of seven green domelets over the portico roof.
    if lod <= 1:
        for y in (-9.0, -6.0, -3.0, 0.0, 3.0, 6.0, 9.0):
            _dome(m, -23.2, y, 1.10, 9.55, 1.28,
                  10 if lod == 0 else 6, 4 if lod == 0 else 3, copper)

    # ---- 5. Central dome (31.868 m with cross) ----
    dx, dy = -1.0, 0.0
    _cyl(m, dx, dy, 7.0, z_eave, z_eave + 0.9, segs_hi, trim)
    _cyl(m, dx, dy, 6.2, z_eave + 0.9, 22.4, segs_hi, stone)
    if lod <= 1:
        n = 12 if lod == 0 else 10
        for i in range(n):
            a = math.tau * i / n
            _curved_drum_window(m, dx, dy, 6.22, a, 16.2, 21.8, 0.78,
                                void, trim, lod)
            if lod == 0:
                for da in (-0.15, 0.15):
                    aa = a + da
                    _cyl(m, dx + 6.40 * math.cos(aa),
                         dy + 6.40 * math.sin(aa), 0.19,
                         z_eave + 1.0, 21.7, 6, trim)
                    # colonnette base and capital
                    _cyl(m, dx + 6.40 * math.cos(aa),
                         dy + 6.40 * math.sin(aa), 0.27,
                         z_eave + .92, z_eave + 1.12, 6, trim)
                    _cyl(m, dx + 6.40 * math.cos(aa),
                         dy + 6.40 * math.sin(aa), 0.27,
                         21.55, 21.78, 6, trim)
    if lod == 0:
        # deep dentil course under the drum cornice
        for i in range(36):
            a = math.tau * i / 36
            _box(m, dx + 6.62 * math.cos(a) - .12,
                 dx + 6.62 * math.cos(a) + .12,
                 dy + 6.62 * math.sin(a) - .12,
                 dy + 6.62 * math.sin(a) + .12, 22.10, 22.38, trim)
    _cyl(m, dx, dy, 6.7, 22.4, 23.2, segs_hi, trim)
    _dome(m, dx, dy, 6.3, 23.2, 7.8, segs_hi, 9 if lod == 0 else 5, copper)
    _cross(m, dx, dy, 31.0, 1.4, copper, thick=0.30, slant=lod == 0)

    # Four copper quarter-domes clustered round the central drum.
    lobe_segs = 14 if lod == 0 else (10 if lod == 1 else 8)
    for lx, ly in ((dx + 5.2, 0.0), (dx - 5.2, 0.0),
                   (dx, 5.2), (dx, -5.2)):
        _dome(m, lx, ly, 4.6, 14.7, 4.1, lobe_segs,
              4 if lod == 0 else 3, copper)

    # ---- 6. Roofs ----
    _box(m, -23.5, 15.0, -13.0, 13.0, z_eave, z_eave + 2.4, roof,
         top=(20.0, 4.0))
    # Wide, shallow elliptical conch over the three-sided east apse.
    _dome_xy(m, 15.8, 0.0, 8.15, 10.0, z_eave - 0.3, 5.4, segs_hi,
             6 if lod == 0 else 4, copper)

    # ---- 7. West bell tower with an open belfry and ribbed dome ----
    tx, ty = -20.0, 0.0
    _box(m, tx - 4.0, tx + 4.0, ty - 4.0, ty + 4.0, z_base, 21.5, stone)
    _box(m, tx - 4.2, tx + 4.2, ty - 4.2, ty + 4.2, 14.0, 14.9, trim)
    _box(m, tx - 4.2, tx + 4.2, ty - 4.2, ty + 4.2, 20.7, 21.6, trim)
    if lod <= 1:
        for face in range(4):
            for k in (-1.9, 1.9):
                if face < 2:
                    y = ty + (4.02 if face == 0 else -4.02)
                    _arch_panel(m, "y", 1 if face == 0 else -1, y,
                                tx + k, 15.4, 1.25, 4.0, void)
                    _arch_trim(m, "y", 1 if face == 0 else -1, y,
                               tx + k, 15.4, 1.25, 4.0, trim)
                else:
                    x = tx + (4.02 if face == 2 else -4.02)
                    _arch_panel(m, "x", 1 if face == 2 else -1, x,
                                ty + k, 15.4, 1.25, 4.0, void)
                    _arch_trim(m, "x", 1 if face == 2 else -1, x,
                               ty + k, 15.4, 1.25, 4.0, trim)
    _cyl(m, tx, ty, 3.6, 21.6, 22.4, 8, trim)
    _dome(m, tx, ty, 3.5, 22.4, 5.6, 12 if lod == 0 else 8,
          6 if lod == 0 else 4, copper)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            p0 = (tx + 3.52 * math.cos(a), ty + 3.52 * math.sin(a), 22.5)
            p1 = (tx + 0.22 * math.cos(a), ty + 0.22 * math.sin(a), 27.9)
            m.beam(p0, p1, 0.10, copper_dark, depth=0.06, sides=4)
    _cross(m, tx, ty, 28.0, 0.9, copper, thick=0.22)


if __name__ == "__main__":
    export("st-nedelya-sofia", SIZE, build, grade=(0.0, 0.0))
