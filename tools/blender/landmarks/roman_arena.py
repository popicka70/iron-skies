"""Shared Roman amphitheatre builder for the Provence landmarks.

A two-tier elliptical arcade (piers + segmental arch bands + spandrels), a
stepped cavea and the arena floor.  Used by the Arenes de Nimes and the Arles
amphitheatre, which have the same construction but different radii, bay counts
and colours.  The plan exactly fills the OSM outer ellipse.
"""
from __future__ import annotations

import math

from landmark_mesh import material


def ellipse_point(a, b, theta):
    return (a * math.cos(theta), b * math.sin(theta))


def local_axes(a, b, theta):
    tx, ty = -a * math.sin(theta), b * math.cos(theta)
    vx, vy = a * math.cos(theta), b * math.sin(theta)
    lt, lv = math.hypot(tx, ty), math.hypot(vx, vy)
    return (tx / lt, ty / lt), (vx / lv, vy / lv)


def arch_profile(w, z_spring, z_crown, segs):
    pts = []
    for i in range(segs + 1):
        t = i / segs
        u = -w / 2 + w * t
        z = z_spring + (z_crown - z_spring) * math.sin(math.pi * t)
        pts.append((u, z))
    return pts


def bay_piece(m, a, b, theta_c, uvec, vvec, profile, depth, mat):
    """Extrude a (u,z) profile across the wall thickness at one bay."""
    base = ellipse_point(a, b, theta_c)
    lower = [(base[0] + u * uvec[0], base[1] + u * uvec[1], z)
             for u, z in profile]
    upper = [(base[0] + u * uvec[0] - depth * vvec[0],
              base[1] + u * uvec[1] - depth * vvec[1], z)
             for u, z in profile]
    m.prism(lower, upper, mat)


def pier(m, a, b, theta, width, depth, z0, z1, mat):
    uvec, vvec = local_axes(a, b, theta)
    base = ellipse_point(a, b, theta)
    cx = base[0] - depth / 2 * vvec[0]
    cy = base[1] - depth / 2 * vvec[1]
    corners = []
    for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        corners.append((cx + su * width / 2 * uvec[0] + sv * depth / 2 * vvec[0],
                        cy + su * width / 2 * uvec[1] + sv * depth / 2 * vvec[1]))
    m.prism([(x, y, z0) for x, y in corners],
            [(x, y, z1) for x, y in corners], mat)


def ring_band(m, a_out, b_out, a_in, b_in, z0, z1, n, mat):
    outer = [(a_out * math.cos(math.tau * i / n),
              b_out * math.sin(math.tau * i / n)) for i in range(n)]
    inner = [(a_in * math.cos(math.tau * i / n),
              b_in * math.sin(math.tau * i / n)) for i in range(n)]
    for i in range(n):
        j = (i + 1) % n
        v = [(outer[i][0], outer[i][1], z0), (outer[j][0], outer[j][1], z0),
             (inner[j][0], inner[j][1], z0), (inner[i][0], inner[i][1], z0),
             (outer[i][0], outer[i][1], z1), (outer[j][0], outer[j][1], z1),
             (inner[j][0], inner[j][1], z1), (inner[i][0], inner[i][1], z1)]
        f = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
             (4, 5, 6, 7)]
        m.add(v, f, mat)


def flat_ring(m, ring_a, ring_b, z, n, mat):
    """A flat annular terrace between ellipse ring_a and ring_b at z."""
    (ao, bo, _), (ai, bi, _) = ring_a, ring_b
    for i in range(n):
        j = (i + 1) % n
        v = [(ao * math.cos(math.tau * i / n), bo * math.sin(math.tau * i / n), z),
             (ao * math.cos(math.tau * j / n), bo * math.sin(math.tau * j / n), z),
             (ai * math.cos(math.tau * j / n), bi * math.sin(math.tau * j / n), z),
             (ai * math.cos(math.tau * i / n), bi * math.sin(math.tau * i / n), z)]
        m.add(v, [(0, 1, 2, 3)], mat)


def riser_ring(m, ring, z_bottom, z_top, n, mat):
    (a, b, _) = ring
    for i in range(n):
        j = (i + 1) % n
        v = [(a * math.cos(math.tau * i / n), b * math.sin(math.tau * i / n), z_bottom),
             (a * math.cos(math.tau * j / n), b * math.sin(math.tau * j / n), z_bottom),
             (a * math.cos(math.tau * j / n), b * math.sin(math.tau * j / n), z_top),
             (a * math.cos(math.tau * i / n), b * math.sin(math.tau * i / n), z_top)]
        m.add(v, [(0, 1, 2, 3)], mat)


def dome_floor(m, a, b, z0, z1, n, mat):
    pts = [(a * math.cos(math.tau * i / n), b * math.sin(math.tau * i / n))
           for i in range(n)]
    m.prism([(x, y, z0) for x, y in pts],
            [(x, y, z1) for x, y in pts], mat)


def build_arena(m, lod, *, a, b, bays, wall_h, storeys, spring, crown,
                wall, trim, cavea_mat, sand, attic=0.9, depth=2.5,
                cavea_inner=(26.0, 23.0), cavea_steps=14, ring_n=96):
    """Build one amphitheatre in the model frame (metres, ground at 0)."""
    # Outer arcade: piers, arches and spandrels for each storey.
    n = bays
    storey_h = wall_h / storeys
    for s in range(storeys):
        z0 = s * storey_h
        z1 = (s + 1) * storey_h
        zs = z0 + spring * storey_h
        zc = z0 + crown * storey_h
        for i in range(n):
            th0 = math.tau * i / n
            th1 = math.tau * (i + 1) / n
            pier(m, a, b, th0, 1.8, depth, 0.0, wall_h, wall)
            # opening chord
            dth = (th1 - th0)
            gap = 0.9 / max(a, b)            # half pier angular width
            p0 = ellipse_point(a, b, th0 + gap)
            p1 = ellipse_point(a, b, th1 - gap)
            w = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            thc = (th0 + th1) / 2
            uvec, vvec = local_axes(a, b, thc)
            segs = 6 if lod == 0 else (3 if lod == 1 else 2)
            prof = arch_profile(w, zs, zc, segs)
            bay_piece(m, a, b, thc, uvec, vvec, prof, depth, wall)
            # spandrel above the arch to the storey top
            sp = [(prof[0][0], prof[0][1] + 0.9),
                  (prof[-1][0], prof[-1][1] + 0.9),
                  (prof[-1][0], z1), (prof[0][0], z1)]
            bay_piece(m, a, b, thc, uvec, vvec, sp, depth, wall)
            # arch springer/keystone trim on the outer face
            if lod == 0:
                for u, z in (prof[0], prof[-1]):
                    m.block(p0[0] + u * uvec[0], p0[1] + u * uvec[1],
                            z, .55, .55, .8, trim)
    # continuous attic and cornice
    ring_band(m, a + .15, b + .15, a - depth, b - depth,
              wall_h, wall_h + attic, ring_n, wall)
    ring_band(m, a + .35, b + .35, a - depth - .2, b - depth - .2,
              wall_h - .45, wall_h, ring_n, trim)

    # Cavea: stepped elliptical terraces from the inner wall down to the arena.
    outer_step = (a - depth, b - depth)
    inner_step = (a - cavea_inner[0], b - cavea_inner[1])
    z_top, z_bottom = wall_h * .82, -3.5
    n_ring = ring_n if lod == 0 else ring_n // 2
    steps = cavea_steps if lod == 0 else max(6, cavea_steps // 2)
    rings = []
    for k in range(steps):
        t = k / (steps - 1)
        aa = outer_step[0] + (inner_step[0] - outer_step[0]) * t
        bb = outer_step[1] + (inner_step[1] - outer_step[1]) * t
        z = z_top + (z_bottom - z_top) * t
        rings.append((aa, bb, z))
    for k in range(steps - 1):
        flat_ring(m, rings[k], rings[k + 1], rings[k][2], n_ring, cavea_mat)
        riser_ring(m, rings[k + 1], rings[k + 1][2], rings[k][2], n_ring,
                   cavea_mat)
    # arena floor
    dome_floor(m, inner_step[0], inner_step[1], -3.8, -3.3, n_ring, sand)


def arena_materials(name, wall_rgb, trim_rgb, cavea_rgb, sand_rgb):
    wall = material(f"{name} limestone", wall_rgb, .93)
    trim = material(f"{name} dressings", trim_rgb, .91)
    cavea = material(f"{name} cavea", cavea_rgb, .95)
    sand = material(f"{name} arena sand", sand_rgb, .97)
    return wall, trim, cavea, sand
