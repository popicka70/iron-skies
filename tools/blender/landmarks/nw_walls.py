"""Generic wall-band, offset and roof helpers for the north-west landmarks.

Plain mesh utilities (MIT, like masonry.py): they build geometry only; each
landmark builder owns its plan, heights and materials.
"""

import math


def signed_area(ring):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def orient_cw(ring):
    ring = list(ring)
    return ring if signed_area(ring) < 0 else list(reversed(ring))


def resample(ring, n):
    """Resample a closed ring to n points by arc length."""
    ring = list(ring)
    if ring[0] == ring[-1]:
        ring = ring[:-1]
    lengths = [math.dist(ring[i], ring[(i+1) % len(ring)]) for i in range(len(ring))]
    total = sum(lengths)
    out = []
    target = 0.0
    seg = 0
    acc = 0.0
    for k in range(n):
        want = total * k / n
        while seg < len(ring) - 1 and acc + lengths[seg] < want:
            acc += lengths[seg]
            seg += 1
        t = 0.0 if lengths[seg] == 0 else (want - acc) / lengths[seg]
        a, b = ring[seg], ring[(seg+1) % len(ring)]
        out.append((a[0] + (b[0]-a[0])*t, a[1] + (b[1]-a[1])*t))
    return out


def offset_equal(ring, d, n=None):
    """Miter-offset a clockwise ring inward by d metres (same vertex count)."""
    ring = orient_cw(ring)
    n = len(ring)
    d = -abs(d)
    out = []
    for i in range(n):
        ax, ay = ring[i - 1]
        px, py = ring[i]
        bx, by = ring[(i + 1) % n]
        e1x, e1y = px - ax, py - ay
        e2x, e2y = bx - px, by - py
        l1, l2 = math.hypot(e1x, e1y), math.hypot(e2x, e2y)
        if l1 < 1e-6 or l2 < 1e-6:
            out.append((px, py))
            continue
        n1x, n1y = -e1y / l1, e1x / l1
        n2x, n2y = -e2y / l2, e2x / l2
        den = max(.35, 1 + n1x * n2x + n1y * n2y)
        out.append((px + d * (n1x + n2x) / den, py + d * (n1y + n2y) / den))
    return out


def band(m, outer, inner, z0, z1, mat):
    """Closed band between two equal-count loops; z0/z1 may be scalars or lists."""
    n = len(outer)
    def z(v, i):
        return v[i] if isinstance(v, (list, tuple)) else v
    v, f = [], []
    for loop, flip in ((outer, False), (inner, True)):
        for i in range(n):
            j = (i+1) % n
            p, q = loop[i], loop[j]
            zp0, zq0 = z(z0, i), z(z0, j)
            zp1, zq1 = z(z1, i), z(z1, j)
            base = len(v)
            if flip:
                v.extend([(q[0], q[1], zq0), (p[0], p[1], zp0),
                          (p[0], p[1], zp1), (q[0], q[1], zq1)])
            else:
                v.extend([(p[0], p[1], zp0), (q[0], q[1], zq0),
                          (q[0], q[1], zq1), (p[0], p[1], zp1)])
            f.append((base, base+1, base+2, base+3))
    m.add(v, f, mat)


def cap(m, outer, inner, z, mat, *, upward=True):
    n = len(outer)
    def zz(v, i):
        return v[i] if isinstance(v, (list, tuple)) else v
    v, f = [], []
    for i in range(n):
        j = (i+1) % n
        base = len(v)
        ring = [(outer[i][0], outer[i][1], zz(z, i)), (outer[j][0], outer[j][1], zz(z, j)),
                (inner[j][0], inner[j][1], zz(z, j)), (inner[i][0], inner[i][1], zz(z, i))]
        v.extend(ring)
        f.append((base, base+1, base+2, base+3) if upward else (base+3, base+2, base+1, base))
    m.add(v, f, mat)


def roof_pair(m, eave_outer, ridge, eave_inner, eave, rise, mat):
    """Two pitched slopes over a band (outer eave -> ridge -> inner eave)."""
    n = len(eave_outer)
    v, f = [], []
    for i in range(n):
        j = (i+1) % n
        o0, o1 = eave_outer[i], eave_outer[j]
        r0, r1 = ridge[i], ridge[j]
        q0, q1 = eave_inner[i], eave_inner[j]
        for a, b, c, dd in (((o0, eave), (o1, eave), (r1, eave+rise), (r0, eave+rise)),
                            ((r0, eave+rise), (r1, eave+rise), (q1, eave), (q0, eave))):
            base = len(v)
            v.extend([(a[0][0], a[0][1], a[1]), (b[0][0], b[0][1], b[1]),
                      (c[0][0], c[0][1], c[1]), (dd[0][0], dd[0][1], dd[1])])
            f.append((base, base+1, base+2, base+3))
    m.add(v, f, mat)


def crenellate(m, ring, z, mat, *, pitch=3.0, height=1.3, base_ring=None):
    for i in range(len(ring)):
        j = (i+1) % len(ring)
        ax, ay = ring[i]
        bx, by = ring[j]
        dx, dy = bx-ax, by-ay
        length = math.hypot(dx, dy)
        if length < pitch*0.8:
            continue
        ux, uy = dx/length, dy/length
        nx, ny = -uy, ux
        count = max(1, round(length/pitch))
        step = length/count
        for k in range(count):
            t = (k+.5)*step
            cx, cy = ax+ux*t, ay+uy*t
            w = min(2.0, step*.52)
            zi = z[i] if isinstance(z, (list, tuple)) else z
            lo = [(cx+ux*s*w/2+nx*e*.35, cy+uy*s*w/2+ny*e*.35, zi)
                  for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            m.prism(lo, [(x, y, zi+height) for x, y, _ in lo], mat)


def square_tower(m, x, y, z0, z1, side, mat, *, roof=0.0, roof_mat=None, phase=0.0):
    h = side/2
    lo = [(x-h, y-h, z0), (x+h, y-h, z0), (x+h, y+h, z0), (x-h, y+h, z0)]
    hi = [(x-h, y-h, z1), (x+h, y-h, z1), (x+h, y+h, z1), (x-h, y+h, z1)]
    m.prism(lo, hi, mat)
    if roof > 0:
        rm = roof_mat or mat
        m.add([*hi, (x, y, z1+roof)], [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], rm)
