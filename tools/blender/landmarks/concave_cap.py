"""Concave-ring prism with correctly triangulated caps.

Mesh.prism caps an n-gon with a single face, which the glTF exporter
triangulates as a fan; that is wrong for the concave footprint rings the
landmark builders trace (U-shaped wards, fan stairs).  ``prism_ring`` keeps
the prism side quads and caps both ends with ear clipping instead.
"""

import math


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _point_in_tri(p, a, b, c):
    d1 = _cross(a, b, p)
    d2 = _cross(b, c, p)
    d3 = _cross(c, a, p)
    return (d1 >= 0 and d2 >= 0 and d3 >= 0) or \
           (d1 <= 0 and d2 <= 0 and d3 <= 0)


def ear_clip(ring):
    """Indices of triangles covering the simple polygon ``ring``."""
    n = len(ring)
    area = sum(ring[i][0] * ring[(i + 1) % n][1] -
               ring[(i + 1) % n][0] * ring[i][1] for i in range(n))
    rem = list(range(n)) if area > 0 else list(reversed(range(n)))
    tris = []
    for _ in range(n * n):
        if len(rem) == 3:
            tris.append(tuple(rem))
            break
        for k in range(len(rem)):
            a, b, c = rem[k - 1], rem[k], rem[(k + 1) % len(rem)]
            if _cross(ring[a], ring[b], ring[c]) <= 0:
                continue
            if any(_point_in_tri(ring[p], ring[a], ring[b], ring[c])
                   for p in rem if p not in (a, b, c)):
                continue
            tris.append((a, b, c))
            rem.pop(k)
            break
    return tris


def hip_ring(m, lo, hi, z0, z1, mat):
    """Sloped hip cap: quads from ring ``lo`` at ``z0`` to ring ``hi`` at
    ``z1``, closed on top with an ear-clipped cap."""
    n = len(lo)
    v = [(x, y, z0) for x, y in lo] + [(x, y, z1) for x, y in hi]
    f = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    for a, b, c in ear_clip(hi):
        f.append((a + n, b + n, c + n))
    m.add(v, f, mat)


def shrink(ring, f):
    """Scale a ring towards its centroid (cheap uniform inset)."""
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    return [(cx + (x - cx) * f, cy + (y - cy) * f) for x, y in ring]


def prism_ring(m, ring, z0, z1, mat):
    n = len(ring)
    v = [(x, y, z0) for x, y in ring] + [(x, y, z1) for x, y in ring]
    f = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    for a, b, c in ear_clip(ring):
        f.append((c, b, a))        # bottom cap
        f.append((a + n, b + n, c + n))  # top cap
    m.add(v, f, mat)
