"""Nativity Cathedral, Chișinău — mid-1944 state (spec 0010 R30c, moldova-1944).

Abram Melnikov's Neoclassical Cathedral of Christ's Nativity, 1830-1836:
a Greek cross of four six-column Doric porticoes round a domed core. The
cathedral was bombed in the Second World War, its detached bell tower stood
until 1962, and the present zinc dome and cross date from the 1997
restoration (Wikipedia; The Passenger; evendo).

Pinned OSM anchor: way/25764333 in the Moldova extract
(moldova-261204.osm.pbf): the Greek-cross ring 41.173 x 41.176 m, arm width
10 m, long-edge bearing 19.96 deg; +X WSW toward the belfry and the main
west front (model_heading_deg 200). The cathedral was closed and turned into
an exhibition hall in 1940; in 1944 it stood damaged, with the 19th-century
dome (not the 1997 zinc one), patched roofs and empty glazing. No insignia.

Wave 16A model-only polish keeps the exact `size_m` frame, heading, pivot,
Greek-cross plan and 29.2 m apex. It replaces the smooth-cylinder portico
columns with stepped plinths, tapered fluted/faceted Doric shafts, necking
rings, echinus and abacus capitals; adds a layered architrave/frieze/pediment
cornice; recesses the nave windows behind arched stone surrounds; and gives
the patinaed copper dome crisp meridian ribs and a cupola cross.

Round 15 (model-only polish, wave 25A): the drum's eight simplified dark
rectangle openings are replaced with real recessed arched two-light
clerestory windows -- sills, mullions, transoms, jamb pilasters, inner arch
rings, projecting archivolts and keystones -- between engaged pilasters; the
four Doric porticoes gain a dentil course, a triglyph/metope frieze, corner
antae and volute capitals; the drum and cornice rings are refined.  The
29.2 m apex, footprint, heading and pivot are unchanged.

Reference photographs consulted (shape only, none embedded): CC BY 4.0
2012-2017 AIRM and street views of the cathedral and the reconstructed
belfry; the 1941 damage and the 1997 dome are text facts. Model and precinct
are protected project assets (ADR-0015).

Coordinate frame (model_heading_deg = 200):
  +X  WSW toward the west portico and the belfry
  +Y  SSW (90 deg left of +X)
  +Z  up from Grade (flat Chișinău centre)

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_chisinau_nativity_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (41.173, 41.176)
BASE = -4.0


def _box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    za, zb = sorted((z0, z1))
    m.block(0.5 * (xa + xb), 0.5 * (ya + yb), za, xb - xa, yb - ya, zb - za,
            mat, top=top)


def _lathe(m, cx, cy, levels, segs, mat, *, smooth=True, phase=0.0,
           bottom=True):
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
    if bottom:
        faces.append(tuple(reversed(range(segs))))
    top = (len(rings) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=smooth)


def _dome_levels(z0, height, r, rings):
    return [(z0 + height * math.sin(0.5 * math.pi * k / rings),
             max(0.05, r * math.cos(0.5 * math.pi * k / rings)))
            for k in range(rings + 1)]


def _dome(m, cx, cy, r, z0, height, segs, rings, mat):
    levels = _dome_levels(z0, height, r, rings)
    levels.append((z0 + height, 0.05))
    _lathe(m, cx, cy, levels, segs, mat, smooth=True, bottom=False)


def _face_basis(axis, sign):
    """Return (normal, tangent_u, tangent_v) with u x v == normal."""
    if axis == "x":
        n = (sign, 0.0, 0.0)
        u = (0.0, sign, 0.0)
        v = (0.0, 0.0, 1.0)
    else:
        n = (0.0, sign, 0.0)
        u = (-sign, 0.0, 0.0)
        v = (0.0, 0.0, 1.0)
    return n, u, v


def _plane(m, origin, u, v, points, mat):
    """Add one outward-facing polygon in the (u, v) plane at `origin`."""
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
         u[0] * v[1] - u[1] * v[0])
    verts = [(origin[0] + a * u[0] + b * v[0],
              origin[1] + a * u[1] + b * v[1],
              origin[2] + a * u[2] + b * v[2]) for a, b in points]
    # First three non-collinear points must wind to the supplied normal.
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
                depth=0.02, segs=8):
    """Dark arched panel (rectangular jambs + semicircular head)."""
    n, u, v = _face_basis(axis, sign)
    if axis == "x":
        origin = (face + sign * depth, cu, 0.0)
    else:
        origin = (cu, face + sign * depth, 0.0)
    r = width * 0.5
    h = height - r
    pts = [(-r, 0.0), (r, 0.0), (r, h)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((r * math.cos(a), h + r * math.sin(a)))
    pts += [(-r, h), (-r, 0.0)]
    # The panel lies at z0 + v: shift the 2D points by z0.
    pts = [(a, z0 + b) for a, b in pts]
    _plane(m, origin, u, v, pts, mat)
    return pts


def _arched_window(m, axis, sign, face, cu, z0, width, height, stone, void,
                   lod, *, depth=0.02, segs=8):
    """Recessed arched window: dark panel, jambs, arch ring, sill."""
    _arch_panel(m, axis, sign, face, cu, z0, width, height, void,
                depth=depth, segs=segs)
    n, u, v = _face_basis(axis, sign)
    r = width * 0.5
    if lod == 2:
        if axis == "x":
            _box(m, face + sign * 0.01, face + sign * 0.10,
                 cu - r - 0.12, cu + r + 0.12, z0 - 0.14, z0, stone)
        else:
            _box(m, cu - r - 0.12, cu + r + 0.12,
                 face + sign * 0.01, face + sign * 0.10,
                 z0 - 0.14, z0, stone)
        return
    h = height - r
    # Jambs and sill project from the wall face and frame the opening.
    for side in (-1.0, 1.0):
        if axis == "x":
            _box(m, face + sign * 0.01, face + sign * 0.12,
                 cu + side * r - 0.13, cu + side * r + 0.13,
                 z0, z0 + h + 0.12, stone)
        else:
            _box(m, cu + side * r - 0.13, cu + side * r + 0.13,
                 face + sign * 0.01, face + sign * 0.12,
                 z0, z0 + h + 0.12, stone)
    if axis == "x":
        _box(m, face + sign * 0.01, face + sign * 0.16,
             cu - r - 0.16, cu + r + 0.16, z0 - 0.16, z0, stone)
    else:
        _box(m, cu - r - 0.16, cu + r + 0.16,
             face + sign * 0.01, face + sign * 0.16,
             z0 - 0.16, z0, stone)
    if lod == 1:
        return
    # Semicircular arch ring.
    for i in range(segs):
        a0 = math.pi * i / segs
        a1 = math.pi * (i + 1) / segs
        p0 = (cu + r * math.cos(a0), z0 + h + r * math.sin(a0))
        p1 = (cu + r * math.cos(a1), z0 + h + r * math.sin(a1))
        if axis == "x":
            m.beam((face + sign * 0.07, p0[0], p0[1]),
                   (face + sign * 0.07, p1[0], p1[1]), 0.16, stone,
                   depth=0.12, sides=4)
        else:
            m.beam((p0[0], face + sign * 0.07, p0[1]),
                   (p1[0], face + sign * 0.07, p1[1]), 0.16, stone,
                   depth=0.12, sides=4)
    # Keystone.
    if axis == "x":
        _box(m, face + sign * 0.03, face + sign * 0.15, cu - 0.14, cu + 0.14,
             z0 + h + r - 0.08, z0 + h + r + 0.24, stone)
    else:
        _box(m, cu - 0.14, cu + 0.14, face + sign * 0.03, face + sign * 0.15,
             z0 + h + r - 0.08, z0 + h + r + 0.24, stone)


def _drum_arch_window(m, a, z0, height, width, stone, stone_light, void,
                      lod, *, radius=5.22):
    """A recessed arched drum window with jamb pilasters, sill and archivolt."""
    nx, ny = math.cos(a), math.sin(a)
    ux, uy = -ny, nx
    rw = width * 0.5
    spring = z0 + height - rw
    segs = 8 if lod == 0 else 5

    def origin(d):
        return (radius * nx + nx * d, radius * ny + ny * d, 0.0)

    pts = [(-rw, z0), (rw, z0), (rw, spring)]
    pts += [(rw * math.cos(math.pi * i / segs),
             spring + rw * math.sin(math.pi * i / segs))
            for i in range(1, segs + 1)]
    pts += [(-rw, spring), (-rw, z0)]
    _plane(m, origin(.04), (ux, uy, 0.0), (0, 0, 1), pts, void)
    # recessed mullion and transom dividing the two lights
    m.beam((radius * nx + nx * .10, radius * ny + ny * .10, z0),
           (radius * nx + nx * .10, radius * ny + ny * .10, spring + rw),
           .12, stone_light)
    m.beam((radius * nx - ux * rw + nx * .10,
            radius * ny - uy * rw + ny * .10, z0 + height * .58),
           (radius * nx + ux * rw + nx * .10,
            radius * ny + uy * rw + ny * .10, z0 + height * .58),
           .11, stone_light)
    # sill
    m.beam((radius * nx - ux * (rw + .24) + nx * .14,
            radius * ny - uy * (rw + .24) + ny * .14, z0 - .12),
           (radius * nx + ux * (rw + .24) + nx * .14,
            radius * ny + uy * (rw + .24) + ny * .14, z0 - .12),
           .20, stone_light, depth=.22)
    # jamb pilasters and the inner arch ring
    for side in (-1, 1):
        u = side * (rw + .10)
        m.beam((radius * nx + ux * u + nx * .12,
                radius * ny + uy * u + ny * .12, z0),
               (radius * nx + ux * u + nx * .12,
                radius * ny + uy * u + ny * .12, spring),
               .20, stone_light)
    arc = []
    for i in range(segs + 1):
        t = math.pi * i / segs
        u = rw * math.cos(t)
        arc.append((radius * nx + ux * u + nx * .13,
                    radius * ny + uy * u + ny * .13,
                    spring + rw * math.sin(t)))
    for p0, p1 in zip(arc, arc[1:]):
        m.beam(p0, p1, .20, stone_light)
    # second, projecting archivolt order
    if lod < 2:
        arc = []
        for i in range(segs + 1):
            t = math.pi * i / segs
            u = (rw + .26) * math.cos(t)
            arc.append((radius * nx + ux * u + nx * .22,
                        radius * ny + uy * u + ny * .22,
                        spring + (rw + .26) * math.sin(t)))
        for p0, p1 in zip(arc, arc[1:]):
            m.beam(p0, p1, .16, stone)
        # keystone
        _box(m, radius * nx + ux * (-.16) + nx * .12,
             radius * nx + ux * .16 + nx * .12,
             radius * ny + uy * (-.16) + ny * .12,
             radius * ny + uy * .16 + ny * .12,
             spring + rw - .08, spring + rw + .30, stone)


def _drum_pilaster(m, a, z0, z1, stone, trim, lod, *, radius=5.24):
    nx, ny = math.cos(a), math.sin(a)
    ux, uy = -ny, nx
    w = .34
    for u in (-w / 2, w / 2):
        m.beam((radius * nx + ux * u + nx * .06,
                radius * ny + uy * u + ny * .06, z0),
               (radius * nx + ux * u + nx * .06,
                radius * ny + uy * u + ny * .06, z1),
               .12, stone)
    m.beam((radius * nx - ux * w / 2 + nx * .10,
            radius * ny - uy * w / 2 + ny * .10, z1 - .30),
           (radius * nx + ux * w / 2 + nx * .10,
            radius * ny + uy * w / 2 + ny * .10, z1 - .30),
           .16, trim, depth=.18)
    m.beam((radius * nx - ux * w / 2 + nx * .08,
            radius * ny - uy * w / 2 + ny * .08, z0),
           (radius * nx + ux * w / 2 + nx * .08,
            radius * ny + uy * w / 2 + ny * .08, z0),
           .14, trim, depth=.16)


def _fluted_shaft(m, cx, cy, z0, z1, r, segs, mat, lod):
    """Tapered Doric shaft with alternating facet radii (flutes)."""
    profile = [(0.0, 1.02), (0.22, 0.99), (0.52, 0.94), (0.78, 0.89),
               (1.0, 0.84)]
    rings = []
    for t, scale in profile:
        z = z0 + (z1 - z0) * t
        ring = []
        for i in range(segs):
            a = math.tau * i / segs
            rr = r * scale * (1.0 if i % 2 == 0 else 0.91)
            ring.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
        rings.append(ring)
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
    m.add_faces(start, faces, mat, smooth=False)


def _column(m, x, y, z, h, r, stone, stone_light, lod):
    """Stepped plinth, fluted shaft, necking ring, echinus and abacus."""
    if lod == 2:
        s = r * 1.38
        _box(m, x - s, x + s, y - s, y + s, z, z + 0.24, stone_light)
        _lathe(m, x, y, [(z + 0.24, r * 1.08), (z + h - 0.34, r * 0.88),
                         (z + h - 0.16, r * 1.12)], 6, stone)
        s = r * 1.24
        _box(m, x - s, x + s, y - s, y + s, z + h - 0.18, z + h,
             stone_light)
        return
    step = 0.12
    scales = (1.70, 1.55, 1.40) if lod == 0 else (1.64, 1.44)
    for i, scale in enumerate(scales):
        s = r * scale
        _box(m, x - s, x + s, y - s, y + s, z + i * step,
             z + (i + 1) * step, stone_light)
    z_base = z + len(scales) * step
    segs = 16 if lod == 0 else 8
    _lathe(m, x, y, [(z_base, r * 1.14), (z_base + 0.10, r * 1.20),
                     (z_base + 0.20, r * 1.12)], segs, stone_light)
    shaft_bot = z_base + 0.20
    shaft_top = z + h - 0.60
    _fluted_shaft(m, x, y, shaft_bot, shaft_top, r, segs, stone, lod)
    # Necking astragal, echinus and square abacus.
    _lathe(m, x, y, [(shaft_top, r * 0.86), (shaft_top + 0.08, r * 0.94),
                     (shaft_top + 0.16, r * 0.86)], segs, stone_light)
    ech0 = z + h - 0.44
    _lathe(m, x, y, [(ech0, r * 0.86), (ech0 + 0.10, r * 1.02),
                     (ech0 + 0.20, r * 1.16)], segs, stone_light)
    s = r * 1.28
    _box(m, x - s, x + s, y - s, y + s, z + h - 0.20, z + h, stone_light)
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                vx, vy = x + sx * r * .92, y + sy * r * .92
                _box(m, vx - .14, vx + .14, vy - .14, vy + .14,
                     z + h - .55, z + h - .28, stone_light)
        if lod == 0:
            _lathe(m, x, y, [(z + h - .66, r * .84), (z + h - .58, r * .92),
                             (z + h - .50, r * .84)], 12, stone_light)


def _portico(m, axis, sign, stone, stone_light, trim, trim_dark, void, lod):
    """One six-column Doric portico: axis 'x' or 'y', sign which side."""
    # Stepped stylobate: the lowest step keeps the full surveyed extents.
    if axis == "x":
        x0, x1 = (10.0, 20.4) if sign > 0 else (-20.4, -10.0)
        y0, y1 = -10.0, 10.0
    else:
        x0, x1 = -10.0, 10.0
        y0, y1 = (10.0, 20.4) if sign > 0 else (-20.4, -10.0)
    _box(m, x0, x1, y0, y1, BASE, 0.42, stone)
    _box(m, x0 + 0.30, x1 - 0.30, y0 + 0.30, y1 - 0.30, 0.42, 1.10, stone)
    _box(m, x0 + 0.62, x1 - 0.62, y0 + 0.62, y1 - 0.62, 1.10, 1.80,
         stone_light)

    # Six columns across the front.
    columns = []
    for i in range(6):
        t = (i + 0.5) / 6.0
        if axis == "x":
            cx = x0 + (x1 - x0) * (0.9 if sign > 0 else 0.1)
            cy = y0 + (y1 - y0) * t
        else:
            cx = x0 + (x1 - x0) * t
            cy = y0 + (y1 - y0) * (0.9 if sign > 0 else 0.1)
        columns.append((cx, cy, t))
        _column(m, cx, cy, 1.8, 7.8, 0.62, stone, stone_light, lod)

    # Three-fascia architrave, frieze with triglyphs, projecting cornice.
    z = 9.6
    inset = 0.30
    _box(m, x0 + inset, x1 - inset, y0 + inset, y1 - inset, z, z + 0.22, trim)
    _box(m, x0 + inset - 0.06, x1 - inset + 0.06,
         y0 + inset - 0.06, y1 - inset + 0.06, z + 0.22, z + 0.44, trim)
    _box(m, x0 + inset - 0.12, x1 - inset + 0.12,
         y0 + inset - 0.12, y1 - inset + 0.12, z + 0.44, z + 0.66, trim)
    # Recessed frieze and front-face triglyphs/metopes.
    fz0, fz1 = z + 0.66, z + 1.34
    _box(m, x0 + inset + 0.02, x1 - inset - 0.02,
         y0 + inset + 0.02, y1 - inset - 0.02, fz0, fz1, trim_dark)
    if lod == 0:
        for cx, cy, t in columns:
            if axis == "x":
                fx = x1 - 0.06 if sign > 0 else x0 + 0.06
                _box(m, fx - 0.07, fx + 0.07, cy - 0.20, cy + 0.20,
                     fz0 + 0.05, fz1 - 0.05, stone_light)
            else:
                fy = y1 - 0.06 if sign > 0 else y0 + 0.06
                _box(m, cx - 0.20, cx + 0.20, fy - 0.07, fy + 0.07,
                     fz0 + 0.05, fz1 - 0.05, stone_light)
    # Projecting cornice with a thin corona/fillet.
    _box(m, x0 + inset - 0.20, x1 - inset + 0.20,
         y0 + inset - 0.20, y1 - inset + 0.20, fz1, fz1 + 0.34, trim)
    _box(m, x0 + inset - 0.12, x1 - inset + 0.12,
         y0 + inset - 0.12, y1 - inset + 0.12, fz1 + 0.34, fz1 + 0.48,
         stone_light)
    # Doric dentil course under the cornice and triglyph/metope frieze.
    if lod < 2:
        n_dent = 24 if lod == 0 else 12
        for i in range(n_dent):
            t = (i + .5) / n_dent
            if axis == "x":
                fy = y0 + inset + (y1 - y0 - 2 * inset) * t
                fx = (x1 - inset + .10) if sign > 0 else (x0 + inset - .10)
                _box(m, fx - .11, fx + .11, fy - .09, fy + .09,
                     fz1 - .30, fz1 - .06, stone_light)
            else:
                fx = x0 + inset + (x1 - x0 - 2 * inset) * t
                fy = (y1 - inset + .10) if sign > 0 else (y0 + inset - .10)
                _box(m, fx - .09, fx + .09, fy - .11, fy + .11,
                     fz1 - .30, fz1 - .06, stone_light)
        for i in range(11):
            t = i / 10.0
            if axis == "x":
                fy = y0 + inset + (y1 - y0 - 2 * inset) * t
                fx = (x1 - inset + .04) if sign > 0 else (x0 + inset - .04)
                _box(m, fx - .06, fx + .06, fy - .17, fy + .17,
                     fz0 + .05, fz1 - .04, stone_light)
            else:
                fx = x0 + inset + (x1 - x0 - 2 * inset) * t
                fy = (y1 - inset + .04) if sign > 0 else (y0 + inset - .04)
                _box(m, fx - .17, fx + .17, fy - .06, fy + .06,
                     fz0 + .05, fz1 - .04, stone_light)
        # corner antae / pilasters carrying the entablature ends
        for t in (.10, .90):
            if axis == "x":
                px = (x1 - .45) if sign > 0 else (x0 + .45)
                py = y0 + (y1 - y0) * t
            else:
                py = (y1 - .45) if sign > 0 else (y0 + .45)
                px = x0 + (x1 - x0) * t
            _box(m, px - .32, px + .32, py - .32, py + .32, 1.8, 9.25,
                 stone)
            _box(m, px - .40, px + .40, py - .40, py + .40, 1.8, 2.12,
                 stone_light)
            _box(m, px - .40, px + .40, py - .40, py + .40, 8.85, 9.60,
                 stone_light)
            if lod == 0:
                for gx in (-.20, 0.0, .20):
                    if axis == "x":
                        _box(m, px + gx - .04, px + gx + .04,
                             py - .42, py + .42, 2.3, 8.6, trim)
                    else:
                        _box(m, px - .42, px + .42, py + gx - .04,
                             py + gx + .04, 2.3, 8.6, trim)
    ped_z = fz1 + 0.48

    # Pediment wedge with a raised raking cornice and recessed tympanum.
    if axis == "x":
        p0, p1 = (x1 - inset, x0 + inset) if sign > 0 else (x0 + inset,
                                                             x1 - inset)
        m.prism([(p0, y0 + inset, ped_z), (p0, y1 - inset, ped_z),
                 (p0, (y0 + y1) / 2, ped_z + 3.3)],
                [(p1, y0 + inset, ped_z), (p1, y1 - inset, ped_z),
                 (p1, (y0 + y1) / 2, ped_z + 3.3)], trim)
        if lod == 0:
            fr = p0 + (0.10 if sign > 0 else -0.10)
            for a, b in (((y0 + inset, ped_z), ((y0 + y1) / 2, ped_z + 3.3)),
                         (((y0 + y1) / 2, ped_z + 3.3), (y1 - inset, ped_z))):
                m.beam((fr, a[0], a[1]), (fr, b[0], b[1]), 0.26, stone_light,
                       depth=0.20, sides=4)
            m.beam((fr, y0 + inset, ped_z), (fr, y1 - inset, ped_z), 0.26,
                   stone_light, depth=0.20, sides=4)
            # Tympanum plaques.
            _box(m, fr - 0.06, fr + 0.06, -1.2, 1.2, ped_z + 0.55,
                 ped_z + 2.35, stone_light)
    else:
        p0, p1 = (y1 - inset, y0 + inset) if sign > 0 else (y0 + inset,
                                                             y1 - inset)
        m.prism([(x0 + inset, p0, ped_z), (x1 - inset, p0, ped_z),
                 ((x0 + x1) / 2, p0, ped_z + 3.3)],
                [(x0 + inset, p1, ped_z), (x1 - inset, p1, ped_z),
                 ((x0 + x1) / 2, p1, ped_z + 3.3)], trim)
        if lod == 0:
            fr = p0 + (0.10 if sign > 0 else -0.10)
            for a, b in (((x0 + inset, ped_z), ((x0 + x1) / 2, ped_z + 3.3)),
                         (((x0 + x1) / 2, ped_z + 3.3), (x1 - inset, ped_z))):
                m.beam((a[0], fr, a[1]), (b[0], fr, b[1]), 0.26, stone_light,
                       depth=0.20, sides=4)
            m.beam((x0 + inset, fr, ped_z), (x1 - inset, fr, ped_z), 0.26,
                   stone_light, depth=0.20, sides=4)
            _box(m, -1.2, 1.2, fr - 0.06, fr + 0.06, ped_z + 0.55,
                 ped_z + 2.35, stone_light)


def build(m, lod):
    stucco = material("Cream stucco", (0.50, 0.46, 0.38), 0.92)
    stucco_dark = material("Weathered stucco", (0.40, 0.36, 0.29), 0.94)
    stone = material("Pale Doric stone", (0.56, 0.52, 0.44), 0.88)
    stone_light = material("Doric highlight", (0.62, 0.58, 0.49), 0.86)
    trim = material("White cornice", (0.63, 0.59, 0.51), 0.84)
    trim_dark = material("Frieze shadow", (0.44, 0.40, 0.33), 0.92)
    roof = material("Dark patched roof", (0.15, 0.15, 0.14), 0.95)
    copper = material("Tarnished dome", (0.18, 0.24, 0.21), 0.74)
    copper_rib = material("Dome rib patina", (0.12, 0.18, 0.15), 0.68,
                          metallic=0.10)
    void = material("Window void", (0.03, 0.03, 0.03), 0.96, double_sided=True)
    door = material("Dark timber door", (0.17, 0.11, 0.07), 0.80)

    # ---- 1. Cross core and four porticoes -------------------------------
    _box(m, -10.0, 10.0, -10.0, 10.0, BASE, 12.0, stucco)
    _box(m, -10.3, 10.3, -10.3, 10.3, 11.4, 12.2, trim)
    # lower cross arms
    _box(m, -10.0, 10.0, -10.0, -4.6, 0.0, 10.4, stucco_dark)
    _box(m, -10.0, 10.0, 4.6, 10.0, 0.0, 10.4, stucco_dark)
    for axis in ("x", "y"):
        for sign in (1, -1):
            _portico(m, axis, sign, stone, stone_light, trim, trim_dark, void,
                     lod)
    # ---- 2. Drum and original (pre-1997) dome ---------------------------
    _lathe(m, 0, 0, [(12.2, 5.6), (13.0, 6.1), (13.8, 5.6)],
           24 if lod == 0 else 16, trim)
    _lathe(m, 0, 0, [(13.8, 5.2), (21.0, 5.2)], 24 if lod == 0 else 16,
           stucco)
    if lod <= 1:
        n_win = 8 if lod == 0 else 4
        for i in range(n_win):
            a = math.pi / 24 + math.tau * i / n_win
            _drum_arch_window(m, a, 14.55, 5.25, 1.55, stone, stone_light,
                              void, lod)
            if lod == 0:
                _drum_pilaster(m, a + math.pi / n_win, 14.2, 20.3, stone,
                               trim, lod)
        _lathe(m, 0, 0, [(21.0, 5.24), (21.35, 5.30), (21.55, 5.24)],
               24 if lod == 0 else 16, trim)
    _lathe(m, 0, 0, [(20.8, 5.6), (21.6, 6.0), (22.2, 5.4)],
           24 if lod == 0 else 16, trim)
    _dome(m, 0, 0, 5.5, 22.2, 5.4, 24 if lod == 0 else 14,
          8 if lod == 0 else 5, copper)
    if lod <= 1:
        # Eight crisp meridian ribs over the patinaed copper dome.
        levels = _dome_levels(22.2, 5.4, 5.56, 8 if lod == 0 else 4)
        for i in range(8):
            a = math.tau * i / 8.0
            pts = [(levels[k][1] * math.cos(a), levels[k][1] * math.sin(a),
                    22.2 + (levels[k][0] - 22.2)) for k in range(len(levels))]
            pts.append((0.10 * math.cos(a), 0.10 * math.sin(a), 27.6))
            for p0, p1 in zip(pts, pts[1:]):
                m.beam(p0, p1, 0.20 if lod == 0 else 0.26, copper_rib,
                       depth=0.12, sides=4)
        # Base collar ring.
        _lathe(m, 0, 0, [(22.05, 5.58), (22.25, 5.66), (22.45, 5.58)],
               24 if lod == 0 else 12, copper_rib)
    # Cupola orb and cross (apex stays at 29.2 m).
    _lathe(m, 0, 0, [(27.30, 0.20), (27.42, 0.36), (27.60, 0.20)],
           12 if lod == 0 else 8, copper_rib)
    _box(m, -0.10, 0.10, -0.10, 0.10, 27.55, 29.20, copper_rib)
    _box(m, -0.55, 0.55, -0.10, 0.10, 28.10, 28.30, copper_rib)
    # ---- 3. Roofs and 1941 damage --------------------------------------
    _box(m, -10.2, 10.2, -10.2, -4.4, 10.4, 11.4, roof)
    _box(m, -10.2, 10.2, 4.4, 10.2, 10.4, 11.4, roof)
    if lod == 0:
        # patched, uneven roof over the north arm and a scorched attic band
        _box(m, 1.0, 9.8, 4.6, 9.8, 11.4, 11.9, stucco_dark)
        _box(m, -9.8, -2.0, -9.6, -4.8, 11.4, 11.8, stucco_dark)
    # ---- 4. Arched nave windows and doorways ---------------------------
    for i in range(6):
        t = (i + 0.5) / 6.0
        y = -5.2 + 10.4 * t
        _arched_window(m, "x", 1, 10.0, y, 2.3, 1.25, 4.2, stone_light, void,
                       lod)
        _arched_window(m, "x", -1, -10.0, y, 2.3, 1.25, 4.2, stone_light,
                       void, lod)
        x = -5.2 + 10.4 * t
        _arched_window(m, "y", 1, 10.0, x, 2.3, 1.25, 4.2, stone_light, void,
                       lod)
        _arched_window(m, "y", -1, -10.0, x, 2.3, 1.25, 4.2, stone_light,
                       void, lod)
    # West door: arched timber leaf inside a projecting archivolt.
    _arched_window(m, "x", 1, 10.0, 0.0, 1.1, 2.5, 4.0, stone_light, door,
                   lod)
    _box(m, 10.1, 10.95, -2.2, 2.2, BASE, 0.55, stone_light)
    _box(m, 10.1, 10.95, -2.2, 2.2, 0.55, 1.10, stone)
    _box(m, -11.2, -9.4, -2.2, 2.2, BASE, 1.2, stone)
    # side windows in the cross arms
    if lod <= 1:
        for z in (3.0, 6.8):
            for sy in (1, -1):
                _arched_window(m, "y", sy, 10.0, -6.5, z, 1.15, 2.4,
                               stone_light, void, lod)
                _arched_window(m, "y", sy, 10.0, 6.5, z, 1.15, 2.4,
                               stone_light, void, lod)


if __name__ == "__main__":
    export("chisinau-nativity-cathedral", SIZE, build, grade=(0.0, 0.0))
