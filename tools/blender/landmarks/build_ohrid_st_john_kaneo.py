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


def _arch_voussoirs(m, axis, sign, face, cu, z0, width, height, mat,
                    *, count=7, depth=0.055, size=0.11):
    """Small brick voussoir blocks around a wall arch (axis x or y)."""
    ro = (width + 2 * 0.14) * 0.5
    spring = z0 - 0.14 + (height + 0.14) - ro
    out = face + sign * depth
    for i in range(count):
        a = math.pi * (i + 0.5) / count
        du = ro * math.cos(a)
        dz = spring + ro * math.sin(a)
        if axis == "x":
            _box(m, min(out, out + sign * 0.035), max(out, out + sign * 0.035),
                 cu + du - size * 0.5, cu + du + size * 0.5,
                 dz - size * 0.5, dz + size * 0.5, mat)
        else:
            _box(m, cu + du - size * 0.5, cu + du + size * 0.5,
                 min(out, out + sign * 0.035), max(out, out + sign * 0.035),
                 dz - size * 0.5, dz + size * 0.5, mat)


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


def _gable_y(m, x0, x1, y0, y1, z0, z1, mat):
    """A gable whose ridge runs along +Y (a transept / cross-arm roof)."""
    xm = 0.5 * (x0 + x1)
    lower = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    upper = [(xm - 0.03, y0, z1), (xm + 0.03, y0, z1),
             (xm + 0.03, y1, z1), (xm - 0.03, y1, z1)]
    m.prism(lower, upper, mat)


def _faceted_dome(m, cx, cy, r, z0, z1, segs, mat):
    """A faceted, slightly ogival red-tile dome (8 flat faces on LOD0)."""
    levels = [(z0, r), (z0 + 0.10 * (z1 - z0), r * 1.03),
              (z0 + 0.30 * (z1 - z0), r * 0.90),
              (z0 + 0.58 * (z1 - z0), r * 0.64),
              (z0 + 0.82 * (z1 - z0), r * 0.33),
              (z1, 0.04)]
    _lathe(m, cx, cy, levels, segs, mat, smooth=False)


def _colonnettes(m, cx, cy, radius, z0, z1, count, mat, *, r=0.10, segs=6):
    for i in range(count):
        a = math.tau * (i + 0.5) / count
        px, py = cx + radius * math.cos(a), cy + radius * math.sin(a)
        _cyl(m, px, py, r, z0 - 0.12, z0 + 0.05, segs, mat)
        _cyl(m, px, py, r * 0.78, z0 + 0.05, z1 - 0.16, segs, mat)
        _cyl(m, px, py, r * 0.92, z1 - 0.16, z1, segs, mat)


def build(m, lod):
    stone = material("Banded limestone", (0.425, 0.385, 0.315), 0.88)
    stone_dark = material("Shadowed limestone", (0.345, 0.305, 0.250), 0.91)
    stone_light = material("Pale stone course", (0.425, 0.390, 0.325), 0.85)
    brick = material("Red-brown brick band", (0.29, 0.120, 0.075), 0.86)
    brick_dark = material("Dark brick", (0.21, 0.080, 0.052), 0.88)
    tile = material("Red tile roof", (0.24, 0.075, 0.045), 0.82)
    tile_dark = material("Shaded red tile", (0.185, 0.056, 0.034), 0.84)
    plaster = material("Pale plaster", (0.425, 0.390, 0.335), 0.86)
    void = material("Window void", (0.03, 0.03, 0.029), 0.95)
    recess = material("Blind arcade recess", (0.19, 0.165, 0.135), 0.92)
    door = material("Timber door", (0.20, 0.11, 0.06), 0.80)

    z_base = -3.0
    z_eave = 5.8
    segs_hi = 8  # the drum, dome and apse are truly octagonal / faceted
    mats = {"void": void, "brick": brick, "recess": recess}

    # ---- 1. Nave body, stone plinth and three-sided apse ----
    _box(m, -5.68, 4.6, -4.23, 4.23, z_base, z_eave, stone)
    _poly(m, [(4.6, -2.2), (5.68, -1.4), (5.68, 1.4), (4.6, 2.2)],
          z_base, z_eave, stone)
    _box(m, -5.70, 4.62, -4.25, 4.25, z_base, 0.95, stone_dark)
    # Alternating pale-travertine courses and thin Roman-brick bands. Stone
    # courses stay only 0.01 m proud, brick bands 0.02 m, so the OSM footprint
    # is not widened and no face is exactly coplanar with the wall.
    stone_band = [(4.59, -2.21), (5.69, -1.41), (5.69, 1.41), (4.59, 2.21)]
    brick_band = [(4.58, -2.22), (5.70, -1.42), (5.70, 1.42), (4.58, 2.22)]
    for z, mat in ((1.25, stone_light), (1.55, stone_dark),
                   (1.85, stone_light), (2.30, stone_light),
                   (2.75, stone_dark), (3.20, stone_light),
                   (4.25, stone_light), (4.55, stone_dark),
                   (4.75, stone_light)):
        _box(m, -5.69, 4.61, -4.24, 4.24, z, z + 0.12, mat)
        _poly(m, stone_band, z, z + 0.12, mat)
    for z in (1.05, 2.08, 3.58, 5.05):
        _box(m, -5.70, 4.62, -4.25, 4.25, z, z + 0.20, brick)
        _poly(m, brick_band, z, z + 0.20, brick)
    # Cloisonné vertical brick strips framing the stone blocks.
    if lod < 2:
        for xx in (-5.0, -3.9, -2.8, -1.7, -0.6, 0.5, 1.6, 2.7, 3.8):
            for yy, s in ((-4.245, -1.0), (4.245, 1.0)):
                _box(m, xx - 0.075, xx + 0.075, min(yy, yy + s * 0.035),
                     max(yy, yy + s * 0.035), 1.05, 5.05, brick)
        for yy in (-3.4, -2.2, -1.1, 0.0, 1.1, 2.2, 3.4):
            for xx, s in ((-5.695, -1.0), (-3.605, 1.0)):
                _box(m, min(xx, xx + s * 0.024), max(xx, xx + s * 0.024),
                     yy - 0.075, yy + 0.075, 0.9, 4.55, brick)
    if lod == 0:
        # Individual pale ashlar blocks laid in the brick cloisonné grid.
        cols = [-5.10 + i * 0.52 for i in range(18)]
        rows = (1.28, 1.66, 2.12, 2.52, 2.98, 3.38, 3.82, 4.28)
        for ri, zz in enumerate(rows):
            for xx in cols:
                mat = stone_light if (ri + int(round(xx * 10))) % 2 == 0 else stone
                for yy, s in ((-4.255, -1.0), (4.255, 1.0)):
                    _box(m, xx - 0.19, xx + 0.19,
                         min(yy, yy + s * 0.040), max(yy, yy + s * 0.040),
                         zz - 0.13, zz + 0.13, mat)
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
    for z in (1.5, 2.5, 3.5, 4.2):
        _box(m, -5.70, -3.58, -2.62, 2.62, z, z + 0.10, stone_light)
    if lod <= 1:
        # Door-sized west portal with a small window and stone tympanum.
        _wall_arch(m, "x", -1, -5.68, 0.0, 0.05, 1.05, 2.55, mats,
                   depth=0.010, ring=0.14, segs=6)
        _arch_voussoirs(m, "x", -1, -5.68, 0.0, 0.05, 1.05, 2.55, brick,
                        count=11, depth=0.035, size=0.10)
        _box(m, -5.70, -5.66, -0.62, 0.62, 0.05, 2.35, door)
        _wall_arch(m, "x", -1, -5.68, 0.0, 2.85, 0.58, 0.85, mats,
                   depth=0.010, ring=0.09, segs=5)
        _arch_voussoirs(m, "x", -1, -5.68, 0.0, 2.85, 0.58, 0.85, brick,
                        count=7, depth=0.035, size=0.07)
        _box(m, -5.70, -5.62, -0.10, 0.10, 2.62, 2.78, stone_light)
        # Recessed triple blind arcade on the narthex face.
        for cy in (-1.65, 1.65):
            _wall_arch(m, "x", -1, -5.68, cy, 1.05, 0.62, 2.05,
                       {"void": recess, "brick": brick},
                       depth=0.010, ring=0.10, segs=5)
            _arch_voussoirs(m, "x", -1, -5.68, cy, 1.05, 0.62, 2.05, brick,
                            count=7, depth=0.035, size=0.075)
        _wall_arch(m, "x", -1, -5.68, 0.0, 3.55, 0.44, 0.72,
                   {"void": recess, "brick": brick},
                   depth=0.010, ring=0.07, segs=5)
        _arch_voussoirs(m, "x", -1, -5.68, 0.0, 3.55, 0.44, 0.72, brick,
                        count=5, depth=0.035, size=0.06)
        # Recessed masonry cross in the tympanum above the portal.
        _box(m, -5.71, -5.63, -0.09, 0.09, 4.75, 5.72, void)
        _box(m, -5.71, -5.63, -0.40, 0.40, 5.12, 5.30, void)
        # Narthex gable cornice and raking brick border.
        _box(m, -5.74, -3.55, -2.66, 2.66, 4.55, 4.70, stone_light)
        m.beam((-5.74, -2.62, 4.66), (-5.74, 0.0, 6.12), 0.16, brick, depth=0.10)
        m.beam((-5.74, 2.62, 4.66), (-5.74, 0.0, 6.12), 0.16, brick, depth=0.10)
    # West roof over the narthex and its plaster gable face.
    _gable(m, -5.68, -3.6, -2.6, 2.6, 4.6, 6.05, tile)
    _plane(m, (-5.69, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0),
           [(-2.52, 4.68), (2.52, 4.68), (0.0, 6.02)], plaster)

    # ---- 3. Nave gabled tile roof, raised cross roof and eaves ----
    _gable(m, -3.7, 4.8, -4.02, 4.02, z_eave - 0.05, 7.32, tile)
    _box(m, -5.6, 4.6, -4.20, 4.20, z_eave - 0.10, z_eave + 0.12, tile_dark)
    # Small north/south cross-arm gables emerging from the nave roof.
    if lod < 2:
        for s in (-1.0, 1.0):
            y0, y1 = sorted((s * 2.7, s * 4.18))
            _gable_y(m, -1.7, 1.9, y0, y1, 5.95, 6.95, tile_dark)
            ux = -1.0 if s > 0 else 1.0
            _plane(m, (0.1, s * 4.185, 0.0), (ux, 0.0, 0.0), (0.0, 0.0, 1.0),
                   [(-1.8, 5.98), (1.8, 5.98), (0.0, 6.92)], stone_light)
            m.beam((-1.72, s * 4.20, 5.98), (0.1, s * 4.20, 6.94), 0.10,
                   brick, depth=0.06)
            m.beam((1.92, s * 4.20, 5.98), (0.1, s * 4.20, 6.94), 0.10,
                   brick, depth=0.06)
            if lod <= 1:
                _wall_arch(m, "y", 1 if s > 0 else -1, s * 4.185, 0.1, 6.10,
                           0.34, 0.62, {"void": void, "brick": brick},
                           depth=0.012, ring=0.06, segs=5)
    if lod < 2:
        # Pantile ridges running down the main nave slopes.
        n = 22 if lod == 0 else 10
        for i in range(n):
            xx = -3.55 + 8.3 * (i + 0.5) / n
            for s in (-1.0, 1.0):
                m.beam((xx, s * 4.0, 5.84), (xx, s * 0.03, 7.30), 0.05,
                       tile_dark, depth=0.032, sides=4)
        for i in range(8 if lod == 0 else 4):
            yy = -2.3 + 4.6 * (i + 0.5) / 8
            m.beam((-5.55, yy, 4.72), (-3.72, yy, 6.02), 0.05, tile_dark,
                   depth=0.030, sides=4)
    if lod <= 1:
        # Serrated brick cornice frieze under the eaves.
        for y, sgn in ((4.245, 1), (-4.245, -1)):
            _dentils(m, "y", sgn, y, -5.2, 4.6, z_eave - 0.55, z_eave - 0.15,
                     0.34, brick)
        for x, sgn in ((4.6, 1), (-5.68, -1)):
            _dentils(m, "x", sgn, x, -4.0, 4.0, z_eave - 0.55,
                     z_eave - 0.15, 0.34, brick)

    # ---- 4. Octagonal drum, corner colonnettes, tooth-course frieze, dome ----
    _cyl(m, 0.3, 0.0, 2.42, z_eave, z_eave + 0.55, 8, stone_light)
    _cyl(m, 0.3, 0.0, 2.24, z_eave + 0.55, 7.55, 8, stone)
    if lod <= 1:
        # Blind brick arches on the eight drum faces.
        for i in range(8):
            a = math.tau * (i + 0.5) / 8
            ca, sa = math.cos(a), math.sin(a)
            origin = (0.3, 0.0, 0.0)
            u = (-sa, ca, 0.0)
            v = (0.0, 0.0, 1.0)
            n = (ca, sa, 0.0)
            _arch_panel(m, origin, u, v, n, 6.28, 0.62, 1.05, recess,
                        depth=2.075, segs=5)
            _arch_ring(m, origin, u, v, n, 6.28, 0.62, 1.05, 0.085, brick,
                       depth=2.105, segs=5)
    # Engaged corner colonnettes at the eight octagon corners.
    _colonnettes(m, 0.3, 0.0, 2.245, 6.05, 7.55, 8, stone_light,
                 r=0.085, segs=6)
    # Tooth-course / zig-zag eaves frieze (two offset dentil rings).
    _dentil_ring(m, 0.3, 0.0, 2.30, 7.42, 7.55, 32 if lod == 0 else 16,
                 brick)
    _dentil_ring(m, 0.3, 0.0, 2.36, 7.30, 7.44, 32 if lod == 0 else 16,
                 brick_dark)
    # Corbelled stone eaves cornice.
    _cyl(m, 0.3, 0.0, 2.36, 7.55, 7.70, 8, brick)
    _cyl(m, 0.3, 0.0, 2.30, 7.70, 8.05, 8, brick)
    _cyl(m, 0.3, 0.0, 2.42, 8.05, 8.30, 8, stone_light)
    # Faceted red-tile conical dome, carved stone eaves and cross finial.
    _cyl(m, 0.3, 0.0, 2.28, 8.26, 8.55, 8, stone_light)
    _faceted_dome(m, 0.3, 0.0, 2.16, 8.55, 10.68, 8, tile)
    if lod == 0:
        # Eight tile ribs following the faceted dome profile, plus a collar.
        prof = [(8.55, 2.16), (8.76, 2.225), (9.19, 1.944),
                (9.79, 1.382), (10.30, 0.713), (10.68, 0.06)]
        for i in range(8):
            a = math.tau * i / 8
            _ribbon(m, [(0.3 + (rr + 0.015) * math.cos(a),
                         (rr + 0.015) * math.sin(a), zz + 0.02)
                        for zz, rr in prof], 0.07, brick_dark)
        _cyl(m, 0.3, 0.0, 2.02, 9.15, 9.30, 8, stone_light)
    _cyl(m, 0.3, 0.0, 0.20, 10.68, 10.94, 8, stone_light)
    _cross(m, 0.3, 0.0, 10.94, 0.86, brick_dark, thick=0.10)

    # ---- 5. Recessed triple windows, blind lunettes and apse arcades ----
    if lod <= 1:
        for cy in (-4.23, 4.23):
            sgn = 1 if cy > 0 else -1
            for cx in (-1.75, 0.0, 1.75):
                _wall_arch(m, "y", sgn, cy, cx, 1.55, 0.44, 1.95, mats,
                           depth=0.022, ring=0.075, segs=5)
                _arch_voussoirs(m, "y", sgn, cy, cx, 1.55, 0.44, 1.95, brick,
                                count=5, depth=0.032, size=0.075)
            # Blind brick-arch lunette under the gable.
            _wall_arch(m, "y", sgn, cy, 0.3, 4.10, 1.45, 1.55,
                       {"void": recess, "brick": brick},
                       depth=0.022, ring=0.10, segs=6)
            _arch_voussoirs(m, "y", sgn, cy, 0.3, 4.10, 1.45, 1.55, brick,
                            count=9, depth=0.032, size=0.10)
            # A second small blind arch on each cross arm.
            _wall_arch(m, "y", sgn, cy, -3.4, 3.55, 0.42, 0.95,
                       {"void": recess, "brick": brick},
                       depth=0.022, ring=0.07, segs=5)
            _wall_arch(m, "y", sgn, cy, 3.9, 3.55, 0.42, 0.95,
                       {"void": recess, "brick": brick},
                       depth=0.022, ring=0.07, segs=5)
            for cx2 in (-3.4, 3.9):
                _arch_voussoirs(m, "y", sgn, cy, cx2, 3.55, 0.42, 0.95,
                                brick, count=5, depth=0.032, size=0.065)
        # Three-sided apse lancets with flanking blind arcades.
        _facet_arch(m, (4.6, -2.2), (5.68, -1.4), 2.3, 0.42, 2.55, mats,
                    depth=0.010, segs=5)
        _facet_arch(m, (5.68, -1.4), (5.68, 1.4), 2.0, 0.52, 2.85, mats,
                    depth=0.010, segs=5)
        _facet_arch(m, (5.68, 1.4), (4.6, 2.2), 2.3, 0.42, 2.55, mats,
                    depth=0.010, segs=5)
        for p0, p1 in (((4.6, -2.2), (5.68, -1.4)),
                       ((5.68, -1.4), (5.68, 1.4)),
                       ((5.68, 1.4), (4.6, 2.2))):
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            length = math.hypot(dx, dy)
            ux, uy = dx / length, dy / length
            mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
            n = (uy, -ux, 0.0)
            _arch_panel(m, (mx, my, 0.0), (ux, uy, 0.0), (0.0, 0.0, 1.0), n,
                        0.75, length * 0.62, 1.10, recess, depth=0.012, segs=5)
            _arch_ring(m, (mx, my, 0.0), (ux, uy, 0.0), (0.0, 0.0, 1.0), n,
                       0.75, length * 0.62, 1.10, 0.06, brick,
                       depth=0.040, segs=5)

    # ---- 6. West entrance and ridgeline cresting ----
    if lod <= 1:
        _box(m, -5.69, -5.62, -0.55, 0.55, z_base + 0.75, 1.05, door)
    _box(m, -3.8, 4.8, -0.18, 0.18, 7.28, 7.50, brick_dark)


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
