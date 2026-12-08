"""Church of St John at Kaneo, Ohrid — mid-1944 state (spec 0010, R28).

The 13th-century Byzantine church on the cliff above Lake Ohrid: about 11.4 m
long and 7.7-8.5 m wide, a cross-in-square plan on a rectangular base, a single
octagonal dome, a three-sided east apse and stepped red-tile roofs; the walls
are banded stone and brick (Wikipedia; northmacedonia-timeless.com; the Ohrid
UNESCO volume). The pinned OSM way/233274330 measures 11.36 x 8.45 m. The
church stood intact in 1944; the surrounding cliff and town are generic.

Colour references (PD and CC BY 2.0, shape/colour only): "BASA-1932K-1-440-8-
Saint John at Kaneo.jpg" (1930s, public domain), "Jovan Kaneo 1920.jpg" (public
domain) and "Ohrid, North Macedonia Church September 2022 - Saint John the
Theologian.jpg" (CC BY 2.0). Model and precinct are protected project assets
(ADR-0015).

Coordinate frame (model_heading_deg = 74.8289):
  +X  bears 74.8 deg (ENE, toward the apse)
  +Y  bears 344.8 deg (slightly west of north)
  +Z  up from Grade (the rock terrace above the lake)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_ohrid_st_john_kaneo.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (11.36, 8.45)


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0,
            mat, top=top)


def _poly(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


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
        levels.append((z0 + height * math.sin(phi), max(0.04, r * math.cos(phi))))
    levels.append((z0 + height, 0.04))
    _lathe(m, cx, cy, levels, segs, mat)


def _cross(m, x, y, z, height, mat, thick=0.16):
    _box(m, x - thick * 0.9, x + thick * 0.9, y - thick * 0.9,
         y + thick * 0.9, z - 0.15, z + 0.18, mat)
    _box(m, x - thick * 0.40, x + thick * 0.40, y - thick * 0.40,
         y + thick * 0.40, z + 0.10, z + height * 0.66, mat)
    _box(m, x - thick * 1.55, x + thick * 1.55, y - thick * 0.30,
         y + thick * 0.30, z + height * 0.42, z + height * 0.55, mat)


def _face_basis(axis, sign):
    if axis == "x":
        return ((sign, 0.0, 0.0), (0.0, sign, 0.0), (0.0, 0.0, 1.0))
    return ((0.0, sign, 0.0), (-sign, 0.0, 0.0), (0.0, 0.0, 1.0))


def _plane(m, origin, u, v, points, mat):
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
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


def _arch_points(z0, width, height, segs):
    r = width * 0.5
    h = height - r
    pts = [(-r, z0), (r, z0), (r, z0 + h)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((r * math.cos(a), z0 + h + r * math.sin(a)))
    pts += [(-r, z0 + h), (-r, z0)]
    return pts


def _arch_panel(m, origin, u, v, n, z0, width, height, mat, *,
                depth=0.02, segs=7):
    _plane(m, (origin[0] + n[0] * depth, origin[1] + n[1] * depth,
               origin[2] + n[2] * depth), u, v,
           _arch_points(z0, width, height, segs), mat)


def _arch_ring(m, origin, u, v, n, z0, width, height, thickness, mat, *,
               depth=0.035, segs=7):
    """Flat annular arch frame: outer and inner outlines joined by quads."""
    outer = _arch_points(z0 - thickness, width + 2 * thickness,
                         height + thickness, segs)
    inner = _arch_points(z0, width, height, segs)
    ox = origin[0] + n[0] * depth
    oy = origin[1] + n[1] * depth
    oz = origin[2] + n[2] * depth
    start = len(m.verts)
    verts = []
    for a, b in outer:
        verts.append((ox + a * u[0] + b * v[0], oy + a * u[1] + b * v[1],
                      oz + a * u[2] + b * v[2]))
    for a, b in inner:
        verts.append((ox + a * u[0] + b * v[0], oy + a * u[1] + b * v[1],
                      oz + a * u[2] + b * v[2]))
    count = len(outer)
    m.verts.extend(verts)
    slot = m.materials.setdefault(mat, len(m.materials))
    for i in range(count):
        j = (i + 1) % count
        quad = (i, j, count + j, count + i)
        p0, p1, p2 = verts[quad[0]], verts[quad[1]], verts[quad[2]]
        cx = ((p1[1] - p0[1]) * (p2[2] - p0[2]) -
              (p1[2] - p0[2]) * (p2[1] - p0[1]))
        cy = ((p1[2] - p0[2]) * (p2[0] - p0[0]) -
              (p1[0] - p0[0]) * (p2[2] - p0[2]))
        cz = ((p1[0] - p0[0]) * (p2[1] - p0[1]) -
              (p1[1] - p0[1]) * (p2[0] - p0[0]))
        if cx * n[0] + cy * n[1] + cz * n[2] < 0:
            quad = (j, i, count + i, count + j)
        m.faces.append(tuple(start + k for k in quad))
        m.slots.append(slot)


def _wall_arch(m, axis, sign, face, cu, z0, width, height, mats, *,
               depth=0.02, ring=0.14, segs=6):
    n, u, v = _face_basis(axis, sign)
    origin = ((face, cu, 0.0) if axis == "x" else (cu, face, 0.0))
    _arch_panel(m, origin, u, v, n, z0, width, height, mats["void"],
                depth=depth, segs=segs)
    _arch_ring(m, origin, u, v, n, z0, width, height, ring, mats["brick"],
               depth=depth + 0.025, segs=segs)


def _facet_arch(m, p0, p1, z0, width, height, mats, *, depth=0.02, segs=6):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    nx, ny = uy, -ux
    mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
    origin = (mx, my, 0.0)
    u = (ux, uy, 0.0)
    v = (0.0, 0.0, 1.0)
    n = (nx, ny, 0.0)
    _arch_panel(m, origin, u, v, n, z0, width, height, mats["void"],
                depth=depth, segs=segs)
    _arch_ring(m, origin, u, v, n, z0, width, height, 0.12, mats["brick"],
               depth=depth + 0.025, segs=segs)


def _dentils(m, axis, sign, face, u0, u1, z0, z1, spacing, mat, *,
             depth=0.006):
    count = max(2, int((u1 - u0) / spacing))
    for i in range(count):
        cu = u0 + (u1 - u0) * (i + 0.5) / count
        if axis == "x":
            _box(m, min(face, face + sign * depth),
                 max(face, face + sign * depth), cu - 0.09, cu + 0.09,
                 z0, z1, mat)
        else:
            _box(m, cu - 0.09, cu + 0.09, min(face, face + sign * depth),
                 max(face, face + sign * depth), z0, z1, mat)


def _dentil_ring(m, cx, cy, radius, z0, z1, count, mat, *, depth=0.07):
    for i in range(count):
        a = math.tau * i / count
        x = cx + radius * math.cos(a)
        y = cy + radius * math.sin(a)
        _box(m, x - 0.09, x + 0.09, y - 0.09, y + 0.09, z0, z1, mat)


def _gable(m, x0, x1, y0, y1, z0, z1, mat):
    ym = 0.5 * (y0 + y1)
    lower = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    upper = [(x0, ym - 0.03, z1), (x1, ym - 0.03, z1),
             (x1, ym + 0.03, z1), (x0, ym + 0.03, z1)]
    m.prism(lower, upper, mat)


def build(m, lod):
    stone = material("Banded limestone", (0.45, 0.40, 0.33), 0.88)
    stone_dark = material("Shadowed limestone", (0.36, 0.32, 0.265), 0.91)
    stone_light = material("Pale stone course", (0.52, 0.47, 0.39), 0.85)
    brick = material("Red-brown brick band", (0.29, 0.120, 0.075), 0.86)
    brick_dark = material("Dark brick", (0.21, 0.080, 0.052), 0.88)
    tile = material("Red tile roof", (0.24, 0.075, 0.045), 0.82)
    plaster = material("Pale plaster", (0.52, 0.48, 0.42), 0.86)
    void = material("Window void", (0.03, 0.03, 0.029), 0.95)
    recess = material("Blind arcade recess", (0.19, 0.165, 0.135), 0.92)
    door = material("Timber door", (0.20, 0.11, 0.06), 0.80)

    z_base = -3.0
    z_eave = 5.8
    segs_hi = 16 if lod == 0 else (12 if lod == 1 else 8)
    mats = {"void": void, "brick": brick, "recess": recess}

    # ---- 1. Nave body, stone plinth and three-sided apse ----
    _box(m, -5.68, 4.6, -4.23, 4.23, z_base, z_eave, stone)
    _poly(m, [(4.6, -2.2), (5.68, -1.4), (5.68, 1.4), (4.6, 2.2)],
          z_base, z_eave, stone)
    _box(m, -5.70, 4.62, -4.25, 4.25, z_base, 0.95, stone_dark)
    # Alternating stone courses, then the three brick bands. The stone
    # courses stay only 0.01 m proud so the OSM footprint is not widened.
    stone_band = [(x, y) for x, y in
                  [(4.59, -2.21), (5.69, -1.41), (5.69, 1.41), (4.59, 2.21)]]
    brick_band = [(4.58, -2.22), (5.70, -1.42), (5.70, 1.42), (4.58, 2.22)]
    for z, mat in ((1.25, stone_light), (1.85, stone_dark),
                   (2.75, stone_light), (4.25, stone_dark),
                   (4.75, stone_light)):
        _box(m, -5.69, 4.61, -4.24, 4.24, z, z + 0.12, mat)
        _poly(m, stone_band, z, z + 0.12, mat)
    for z in (2.08, 3.58, 5.05):
        _box(m, -5.70, 4.62, -4.25, 4.25, z, z + 0.20, brick)
        _poly(m, brick_band, z, z + 0.20, brick)
    _poly(m, [(4.58, -2.22), (5.70, -1.42), (5.70, 1.42), (4.58, 2.22)],
          z_eave - 0.4, z_eave, plaster)
    # Low masonry shoulders flanking the apse: the mapped rectangle is the
    # building outline, while the three-sided apse proper rises above them.
    for sy in (-1.0, 1.0):
        y0, y1 = sorted((2.2 * sy, 4.23 * sy))
        _box(m, 4.60, 5.68, y0, y1, z_base, 1.90, stone_dark)
        _box(m, 4.58, 5.70, y0 - 0.03, y1 + 0.03, 1.90, 2.08, stone_light)

    # ---- 2. West narthex with a gabled, cross-marked entrance facade ----
    _box(m, -5.68, -3.6, -2.6, 2.6, z_base, 4.6, plaster)
    _box(m, -5.68, -3.6, -2.6, 2.6, z_base, 0.9, stone_dark)
    for z in (1.5, 2.5, 3.5):
        _box(m, -5.70, -3.58, -2.62, 2.62, z, z + 0.10, stone_light)
    if lod <= 1:
        # Door-sized west portal with a small window and stone tympanum.
        _wall_arch(m, "x", -1, -5.68, 0.0, 0.05, 1.05, 2.55, mats,
                   depth=0.006, ring=0.14, segs=6)
        _box(m, -5.70, -5.66, -0.62, 0.62, 0.05, 2.35, door)
        _wall_arch(m, "x", -1, -5.68, 0.0, 2.85, 0.58, 0.85, mats,
                   depth=0.006, ring=0.09, segs=5)
        _box(m, -5.70, -5.62, -0.10, 0.10, 2.62, 2.78, stone_light)
        for cy in (-1.65, 1.65):
            _wall_arch(m, "x", -1, -5.68, cy, 1.35, 0.50, 1.55,
                       {"void": recess, "brick": brick},
                       depth=0.006, ring=0.09, segs=5)
        # Recessed masonry cross in the tympanum above the portal.
        _box(m, -5.71, -5.63, -0.09, 0.09, 4.75, 5.72, void)
        _box(m, -5.71, -5.63, -0.40, 0.40, 5.12, 5.30, void)
        # Narthex gable cornice.
        _box(m, -5.74, -3.55, -2.66, 2.66, 4.55, 4.70, stone_light)
    # West roof over the narthex and its plaster gable face.
    _gable(m, -5.68, -3.6, -2.6, 2.6, 4.6, 6.05, tile)
    _plane(m, (-5.69, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0),
           [(-2.52, 4.68), (2.52, 4.68), (0.0, 6.02)], plaster)

    # ---- 3. Nave gabled tile roof and eaves ----
    _box(m, -3.7, 4.8, -4.0, 4.0, z_eave, 7.35, tile, top=(9.0, 0.12))
    _box(m, -5.6, 4.6, -4.20, 4.20, z_eave - 0.10, z_eave + 0.12, tile)
    if lod <= 1:
        # Serrated brick cornice frieze under the eaves.
        for y, sgn in ((4.25, 1), (-4.25, -1)):
            _dentils(m, "y", sgn, y, -5.2, 4.6, z_eave - 0.55, z_eave - 0.15,
                     0.42, brick)
        for x, sgn in ((4.6, 1), (-5.68, -1)):
            _dentils(m, "x", sgn, x, -4.0, 4.0, z_eave - 0.55,
                     z_eave - 0.15, 0.42, brick)

    # ---- 4. Octagonal drum, serrated frieze and tiled dome ----
    _cyl(m, 0.3, 0.0, 2.42, z_eave, z_eave + 0.55, segs_hi, stone_light)
    _cyl(m, 0.3, 0.0, 2.24, z_eave + 0.55, 7.78, segs_hi, stone)
    if lod <= 1:
        for i in range(8):
            a = math.tau * (i + 0.5) / 8
            ca, sa = math.cos(a), math.sin(a)
            origin = (0.3, 0.0, 0.0)
            u = (-sa, ca, 0.0)
            v = (0.0, 0.0, 1.0)
            n = (ca, sa, 0.0)
            _arch_panel(m, origin, u, v, n, 6.25, 0.80, 1.25, void,
                        depth=2.25, segs=5)
            _arch_ring(m, origin, u, v, n, 6.25, 0.80, 1.25, 0.10, brick,
                       depth=2.28, segs=5)
    _dentil_ring(m, 0.3, 0.0, 2.30, 7.52, 7.78, 24 if lod == 0 else 16,
                 brick)
    _cyl(m, 0.3, 0.0, 2.34, 7.78, 8.30, segs_hi, brick)
    _cyl(m, 0.3, 0.0, 2.16, 8.30, 8.55, segs_hi, stone_light)
    _dome(m, 0.3, 0.0, 2.08, 8.55, 2.15, segs_hi, 6 if lod == 0 else 4, tile)
    # Eight brick ribs over the dome and a stone finial with a cross.
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            _ribbon(m, [(0.3 + 2.12 * math.cos(a) * math.cos(phi),
                         2.12 * math.sin(a) * math.cos(phi),
                         8.55 + 2.15 * math.sin(phi))
                        for phi in (0.0, 0.5, 0.95, 1.25)], 0.08, brick)
    _cyl(m, 0.3, 0.0, 0.22, 10.66, 10.95, 8, stone_light)
    _cross(m, 0.3, 0.0, 10.95, 0.9, brick_dark, thick=0.11)

    # ---- 5. Nave windows, apse lancets and portal reveals ----
    if lod <= 1:
        for cy in (-4.23, 4.23):
            sgn = 1 if cy > 0 else -1
            for cx in (-2.1, 2.1):
                _wall_arch(m, "y", sgn, cy, cx, 1.55, 0.90, 2.55, mats,
                           depth=0.025, ring=0.12, segs=6)
        # Three-sided apse lancets.
        _facet_arch(m, (4.6, -2.2), (5.68, -1.4), 2.3, 0.52, 2.45, mats,
                    depth=0.008, segs=5)
        _facet_arch(m, (5.68, -1.4), (5.68, 1.4), 2.1, 0.62, 2.75, mats,
                    depth=0.008, segs=5)
        _facet_arch(m, (5.68, 1.4), (4.6, 2.2), 2.3, 0.52, 2.45, mats,
                    depth=0.008, segs=5)

    # ---- 6. West entrance and ridge detail ----
    if lod <= 1:
        _box(m, -5.69, -5.62, -0.55, 0.55, z_base + 0.75, 1.05, door)
    _box(m, -3.8, 4.8, -0.18, 0.18, 7.25, 7.60, brick_dark)


def _ribbon(m, pts, width, mat):
    for p0, p1 in zip(pts, pts[1:]):
        mid = (0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1]))
        length = math.hypot(*mid)
        if length < 1e-9:
            continue
        tx, ty = -mid[1] / length, mid[0] / length
        w = width * 0.5
        verts = [(p0[0] - tx * w, p0[1] - ty * w, p0[2]),
                 (p0[0] + tx * w, p0[1] + ty * w, p0[2]),
                 (p1[0] + tx * w, p1[1] + ty * w, p1[2]),
                 (p1[0] - tx * w, p1[1] - ty * w, p1[2])]
        m.add(verts, [(0, 1, 2, 3)], mat)


if __name__ == "__main__":
    export("ohrid-st-john-kaneo", SIZE, build, grade=(0.0, 0.0))
