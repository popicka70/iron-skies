"""Nativity Cathedral Belfry (Clopotnița), Chișinău — mid-1944 state (R30c).

The detached bell tower of Melnikov's cathedral, built with it in 1830-1836:
a square gate tower with an arched passage, three tiers and a small dome and
cross, about 20 m high. It stood until the Soviet authorities demolished it
in 1962; the present tower is the 1997 reconstruction (Wikipedia; The
Passenger). In 1944 the original stood, weathered, without the later gilding.

Pinned OSM anchor: way/549387560 in the Moldova extract
(moldova-261204.osm.pbf; historic=bell_tower, height=20 m): 15.252 x 15.114 m
at bearing 20.52 deg; +X NNE. Model height 20.0 m.

Wave 16A model-only polish keeps the exact cross-shaped gate-base footprint,
heading, pivot and 19.896 m apex. It replaces the shallow flat dark belfry
panels with true deep recessed arched openings (hollow stage walls, dark
back planes and projecting stone archivolts), adds stone imposts, engaged
corner pilasters on all three diminishing tiers, moulded cornices, and an
articulated octagonal drum/cupola with patina ribs.

Reference photographs consulted (shape only, none embedded): CC BY 4.0 views
of the rebuilt tower and period postcards (see docs/art/landmark-references.md).
Model and precinct are protected project assets (ADR-0015).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_chisinau_nativity_belfry.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (15.252, 15.114)
BASE = -4.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    za, zb = sorted((z0, z1))
    m.block(0.5 * (xa + xb), 0.5 * (ya + yb), za, xb - xa, yb - ya, zb - za,
            mat)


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


def _dome(m, cx, cy, r, z0, height, segs, rings, mat):
    levels = [(z0 + height * math.sin(0.5 * math.pi * k / rings),
               max(0.05, r * math.cos(0.5 * math.pi * k / rings)))
              for k in range(rings + 1)]
    levels.append((z0 + height, 0.05))
    _lathe(m, cx, cy, levels, segs, mat, smooth=True, bottom=False)
    return levels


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


def _arch_panel(m, axis, sign, face, cu, z0, width, height, mat, *,
                depth=0.0, segs=8):
    n, u, v = _face_basis(axis, sign)
    if axis == "x":
        origin = (face + sign * depth, cu, 0.0)
    else:
        origin = (cu, face + sign * depth, 0.0)
    r = width * 0.5
    h = height - r
    pts = [(-r, z0), (r, z0), (r, z0 + h)]
    for i in range(1, segs):
        a = math.pi * i / segs
        pts.append((r * math.cos(a), z0 + h + r * math.sin(a)))
    pts += [(-r, z0 + h), (-r, z0)]
    _plane(m, origin, u, v, pts, mat)


def _face_box(m, axis, sign, face, inner, u0, u1, z0, z1, mat):
    if axis == "x":
        _box(m, face, inner, u0, u1, z0, z1, mat)
    else:
        _box(m, u0, u1, face, inner, z0, z1, mat)


def _arch_trim(m, axis, sign, face, cu, width, height, z0, trim, impost,
               segs, projection=1.0):
    r = width * 0.5
    h = height - r
    p_jamb = 0.18 * projection
    p_impost = 0.22 * projection
    p_arch = 0.09 * projection
    # Jamb pilasters and stone imposts at the springing.
    for side in (-1.0, 1.0):
        u = cu + side * r
        _face_box(m, axis, sign, face, face + sign * p_jamb, u - 0.13,
                  u + 0.13, z0, z0 + h, trim)
        _face_box(m, axis, sign, face, face + sign * p_impost, u - 0.22,
                  u + 0.22, z0 + h - 0.12, z0 + h + 0.14, impost)
    # Semicircular archivolts following the voussoirs.
    for i in range(segs):
        a0 = math.pi - math.pi * i / segs
        a1 = math.pi - math.pi * (i + 1) / segs
        p0 = (cu + r * math.cos(a0), z0 + h + r * math.sin(a0))
        p1 = (cu + r * math.cos(a1), z0 + h + r * math.sin(a1))
        if axis == "x":
            m.beam((face + sign * p_arch, p0[0], p0[1]),
                   (face + sign * p_arch, p1[0], p1[1]), 0.20, trim,
                   depth=0.16 * projection, sides=4)
        else:
            m.beam((p0[0], face + sign * p_arch, p0[1]),
                   (p1[0], face + sign * p_arch, p1[1]), 0.20, trim,
                   depth=0.16 * projection, sides=4)
    # Keystone and sill course.
    _face_box(m, axis, sign, face, face + sign * p_impost, cu - 0.15,
              cu + 0.15, z0 + h + r - 0.10, z0 + h + r + 0.26, impost)
    _face_box(m, axis, sign, face, face + sign * (0.16 * projection),
              cu - r - 0.18, cu + r + 0.18, z0 - 0.16, z0, trim)


def _deep_arched_stage(m, z0, z1, half, thickness, openings, lod, mats):
    """Hollow square stage: wall pieces around true deep arched openings."""
    stucco = mats["stucco"]
    trim = mats["trim"]
    impost = mats["impost"]
    void = mats["void"]
    segs = 8 if lod == 0 else (6 if lod == 1 else 3)
    faces = (("x", 1), ("x", -1), ("y", 1), ("y", -1))
    for axis, sign in faces:
        face = sign * half
        inner = sign * (half - thickness)
        left = -half
        for cu, width, sill, height in sorted(openings, key=lambda o: o[0]):
            r = width * 0.5
            if cu - r > left:
                _face_box(m, axis, sign, face, inner, left, cu - r, z0, z1,
                          stucco)
            left = cu + r
        if left < half:
            _face_box(m, axis, sign, face, inner, left, half, z0, z1, stucco)
        for cu, width, sill, height in openings:
            r = width * 0.5
            h = height - r
            _face_box(m, axis, sign, face, inner, cu - r, cu + r, z0, sill,
                      stucco)
            # Spandrel above the arch: stepped panels hidden by the archivolt.
            for i in range(segs):
                a0 = math.pi - math.pi * i / segs
                a1 = math.pi - math.pi * (i + 1) / segs
                am = 0.5 * (a0 + a1)
                u0 = cu + r * math.cos(a0)
                u1 = cu + r * math.cos(a1)
                zc = sill + h + r * math.sin(am)
                _face_box(m, axis, sign, face, inner, u0, u1, zc, z1, stucco)
            _arch_panel(m, axis, sign, inner, cu, sill, width, height, void,
                        depth=0.0, segs=segs)
            _arch_trim(m, axis, sign, face, cu, width, height, sill, trim,
                       impost, segs)


def _ribbon(m, pts, width, mat):
    """Thin flat strip hugging a meridian surface, with outward winding."""
    for p0, p1 in zip(pts, pts[1:]):
        mid = (p0[0] + p1[0], p0[1] + p1[1])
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


def _cross(m, x, y, z, height, mat, thick=0.11):
    _box(m, x - thick, x + thick, y - thick * 0.30, y + thick * 0.30,
         z, z + height * 0.64, mat)
    _box(m, x - thick * 3.2, x + thick * 3.2, y - thick * 0.30,
         y + thick * 0.30, z + height * 0.38, z + height * 0.56, mat)


def build(m, lod):
    mats = {
        "stucco": material("Cream stucco", (0.50, 0.46, 0.38), 0.92),
        "stucco_dark": material("Weathered stucco", (0.41, 0.37, 0.30), 0.94),
        "trim": material("White cornice", (0.62, 0.58, 0.50), 0.86),
        "impost": material("Stone impost", (0.55, 0.51, 0.43), 0.88),
        "copper": material("Tarnished dome", (0.17, 0.23, 0.20), 0.74),
        "copper_rib": material("Dome rib patina", (0.11, 0.17, 0.14), 0.68,
                               metallic=0.10),
        "void": material("Open passage", (0.03, 0.03, 0.03), 0.97,
                         double_sided=True),
        "gate": material("Dark timber gate", (0.16, 0.10, 0.06), 0.85),
    }

    # ---- 1. Cross-shaped base with the arched gate passage --------------
    # The surveyed footprint is a 12.2 m core with four 1.5 m projections.
    cross = [(-6.15, -5.95), (-1.73, -5.95), (-1.72, -7.56), (2.12, -7.56),
             (2.11, -6.01), (6.14, -6.0), (6.13, -1.78), (7.63, -1.78),
             (7.61, 2.15), (6.19, 2.15), (6.17, 6.07), (2.03, 6.07),
             (2.02, 7.55), (-1.95, 7.55), (-1.95, 5.96), (-6.08, 5.96),
             (-6.05, 2.14), (-7.63, 2.13), (-7.61, -2.12), (-6.19, -2.12)]
    m.prism([(x, y, BASE) for x, y in cross],
            [(x, y, 7.2) for x, y in cross], mats["stucco"])
    _box(m, -6.4, 6.4, -6.4, 6.4, 6.6, 7.6, mats["trim"])
    # Arched timber gate leaves on the two gate faces.
    if lod <= 1:
        _arch_panel(m, "y", -1, -7.55, 0.18, 0.0, 3.35, 4.9, mats["gate"],
                    depth=0.02, segs=8 if lod == 0 else 5)
        _arch_panel(m, "y", 1, 7.55, 0.03, 0.0, 3.35, 4.9, mats["gate"],
                    depth=0.02, segs=8 if lod == 0 else 5)
        _arch_trim(m, "y", -1, -7.55, 0.18, 3.35, 4.9, 0.0,
                   mats["trim"], mats["impost"], 8 if lod == 0 else 5,
                   projection=0.10)
        _arch_trim(m, "y", 1, 7.55, 0.03, 3.35, 4.9, 0.0,
                   mats["trim"], mats["impost"], 8 if lod == 0 else 5,
                   projection=0.10)
        # Narrow flanking lancets on the gate projection.
        for sy in (-1, 1):
            for sx in (-1.32, 1.55):
                _arch_panel(m, "y", sy, sy * 7.55, sx, 1.3, 0.55, 2.2,
                            mats["void"], depth=0.03, segs=5)

    # ---- 2. Three diminishing tiers, pilasters and moulded cornices -----
    tiers = ((7.6, 10.8, 6.1), (10.8, 13.4, 5.5), (13.4, 15.8, 4.9))
    for index, (z0, z1, half) in enumerate(tiers):
        if index == 1:
            _deep_arched_stage(m, z0, z1, half, 0.55,
                               [(0.0, 2.05, 11.05, 2.15)], lod, mats)
        elif index == 2:
            _deep_arched_stage(m, z0, z1, half, 0.45,
                               [(0.0, 1.25, 13.70, 1.72)], lod, mats)
        else:
            _box(m, -half, half, -half, half, z0, z1, mats["stucco"])
            if lod <= 1:
                for axis, sign in (("x", 1), ("x", -1), ("y", 1),
                                   ("y", -1)):
                    _arch_panel(m, axis, sign, sign * half, 0.0, 8.55, 0.85,
                                1.35, mats["void"], depth=0.03,
                                segs=5 if lod == 0 else 3)
        # Engaged corner pilasters, base blocks and capitals.
        for sx in (-1, 1):
            for sy in (-1, 1):
                _box(m, sx * (half - 0.62) if sx > 0 else -half - 0.12,
                     half + 0.12 if sx > 0 else -(half - 0.62),
                     sy * (half - 0.62) if sy > 0 else -half - 0.12,
                     half + 0.12 if sy > 0 else -(half - 0.62),
                     z0 + 0.10, z1 - 0.32, mats["stucco_dark"])
                _box(m, sx * (half - 0.70) if sx > 0 else -half - 0.16,
                     half + 0.16 if sx > 0 else -(half - 0.70),
                     sy * (half - 0.70) if sy > 0 else -half - 0.16,
                     half + 0.16 if sy > 0 else -(half - 0.70),
                     z0, z0 + 0.24, mats["impost"])
                _box(m, sx * (half - 0.70) if sx > 0 else -half - 0.16,
                     half + 0.16 if sx > 0 else -(half - 0.70),
                     sy * (half - 0.70) if sy > 0 else -half - 0.16,
                     half + 0.16 if sy > 0 else -(half - 0.70),
                     z1 - 0.38, z1 - 0.10, mats["trim"])
        # Stringcourse at the tier base and a two-step cornice at the top.
        _box(m, -half - 0.10, half + 0.10, -half - 0.10, half + 0.10,
             z0, z0 + 0.18, mats["trim"])
        _box(m, -half - 0.18, half + 0.18, -half - 0.18, half + 0.18,
             z1 - 0.34, z1 - 0.10, mats["trim"])
        _box(m, -half - 0.26, half + 0.26, -half - 0.26, half + 0.26,
             z1 - 0.10, z1, mats["impost"])

    # ---- 3. Octagonal drum, patina dome and cross -----------------------
    _lathe(m, 0, 0, [(15.8, 4.0), (16.4, 4.4), (17.0, 4.2)], 8, mats["trim"],
           phase=math.pi / 8)
    if lod <= 1:
        for i in range(8):
            a = math.tau * i / 8 + math.pi / 8
            cx, cy = 3.95 * math.cos(a), 3.95 * math.sin(a)
            _box(m, cx - 0.22, cx + 0.22, cy - 0.22, cy + 0.22, 16.0, 16.85,
                 mats["void"])
        # Moulded collar rings articulate the octagonal drum.
        _lathe(m, 0, 0, [(15.78, 4.02), (15.95, 4.16), (16.08, 4.04)], 8,
               mats["trim"], phase=math.pi / 8)
        _lathe(m, 0, 0, [(16.86, 4.16), (16.98, 4.24), (17.10, 4.16)], 8,
               mats["trim"], phase=math.pi / 8)
    _dome(m, 0, 0, 3.8, 17.02, 1.98, 16 if lod == 0 else 10,
          4 if lod == 0 else 3, mats["copper"])
    if lod <= 1:
        # Eight flat meridian ribs that hug the dome surface.
        for i in range(8):
            a = math.tau * i / 8.0
            pts = []
            for k in range(1, 9):
                ang = 0.5 * math.pi * k / 8
                r = max(0.06, 3.78 * math.cos(ang))
                pts.append((r * math.cos(a), r * math.sin(a),
                            17.04 + 1.94 * math.sin(ang)))
            _ribbon(m, pts, 0.09 if lod == 0 else 0.13,
                    mats["copper_rib"])
    _lathe(m, 0, 0, [(18.90, 0.16), (19.00, 0.28), (19.12, 0.16)],
           12 if lod == 0 else 8, mats["copper_rib"])
    _cross(m, 0, 0, 19.0, 1.4, mats["trim"])


if __name__ == "__main__":
    export("chisinau-nativity-belfry", SIZE, build, grade=(0.0, 0.0))
