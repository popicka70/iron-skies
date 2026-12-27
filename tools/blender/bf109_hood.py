"""Cross-section of the Bf 109 F to K hood and windscreen bow: flat sides, a nearly flat roof and tight corners.

Photos of the G-6R3 section and the NMUSAF G-10 (reference-photos) show the bow as a trapezoid whose outer corners have
a radius of about 1 cm. Every ring has points on both sides of the corner at fixed distances, so that the same index is
the same place on each ring, outside (from the profile) and in the cockpit (from the finished hood glass).
"""

from __future__ import annotations

import math

from mathutils import Vector

BOW_RADIUS = 0.012
ROOF_X = 0.52  # half-width of the roof / half-width at the sill
CROWN = 0.007
CORNER_STEPS = (-0.016, -0.008, -0.004, 0.0, 0.004, 0.008, 0.016)  # along the section, from the corner


def corner_index(count: int) -> int:
    """Index of the starboard corner in a ring of ``count`` points; the port one is ``count - 1 - corner_index``."""
    return round(0.72 * ((count + 1) // 2 - len(CORNER_STEPS))) + len(CORNER_STEPS) // 2


def bow_screws(count: int) -> tuple[int, ...]:
    """Screws of the front bow: on each side three in the post and one in the roof next to the corner, one in the middle."""
    corner = corner_index(count)
    half = (2, 6, corner - 3, corner + 4)
    return (*half, count // 2, *(count - 1 - i for i in reversed(half)))


def _lengths(points) -> list[float]:
    out = [0.0]
    for a, b in zip(points, points[1:]):
        out.append(out[-1] + math.dist(a, b))
    return out


def arc_fractions(points) -> list[float]:
    """Distance along the line of each point / length of the line."""
    lengths = _lengths(points)
    return [d / lengths[-1] for d in lengths]


def _place(half, count: int) -> list[tuple[float, float]]:
    """``count`` points on a starboard half section (sill to centre), fixed ones round its corner."""
    lengths = _lengths(half)
    (ax, az), (bx, bz) = half[0], half[-1]
    corner = lengths[max(range(len(half)), key=lambda i: abs((bx - ax) * (half[i][1] - az) - (bz - az) * (half[i][0] - ax)))]
    first = corner_index(2 * count - 1) - len(CORNER_STEPS) // 2
    last = first + len(CORNER_STEPS) - 1
    start, end = corner + CORNER_STEPS[0], corner + CORNER_STEPS[-1]
    targets = [start * i / first for i in range(first)] + [corner + s for s in CORNER_STEPS]
    targets += [end + (lengths[-1] - end) * i / (count - 1 - last) for i in range(1, count - last)]
    out, j = [], 0
    for target in targets:
        while j < len(half) - 2 and lengths[j + 1] < target:
            j += 1
        t = (target - lengths[j]) / max(lengths[j + 1] - lengths[j], 1e-12)
        out.append(tuple(a + (b - a) * t for a, b in zip(half[j], half[j + 1])))
    return out


def _mirrored(half, y: float) -> list[tuple[float, float, float]]:
    return [(x, y, z) for x, z in half] + [(-x, y, z) for x, z in reversed(half[:-1])]


def hood_ring(y: float, width: float, top: float, base: float, count: int, radius: float = BOW_RADIUS):
    """Section from the starboard sill over the roof to the port sill. ``width``: half-width at the sill."""
    sill, corner, centre = Vector((width, base)), Vector((ROOF_X * width, top - CROWN)), Vector((0.0, top))
    down, across = (sill - corner).normalized(), Vector((-1.0, 0.0))
    angle = down.angle(across)
    cut = radius / math.tan(angle / 2.0)
    middle = corner + (down + across).normalized() * (radius / math.sin(angle / 2.0))
    a, b = corner + down * cut - middle, corner + across * cut - middle
    half = [tuple(sill)]
    for i in range(17):
        t, turn = i / 16.0, a.angle(b)
        half.append(tuple(middle + (a * math.sin((1.0 - t) * turn) + b * math.sin(t * turn)) / math.sin(turn)))
    edge = half[-1]
    for i in range(1, 13):  # level at the corner side of the arc and at the centre
        t = i / 12.0
        half.append((edge[0] * (1.0 - t), edge[1] + (centre.y - edge[1]) * math.sin(0.5 * math.pi * t)))
    return _mirrored(_place(half, (count + 1) // 2), y)


def hood_ring_on(bvh, y: float, count: int, sill_z: float):
    """The same ring, measured on the finished hood glass."""
    origin = Vector((0.0, y, 0.480))
    foot = bvh.find_nearest(Vector((0.365, y, sill_z)))[0]
    half = [(abs(foot.x), foot.z)]
    for i in range(1801):
        angle = -0.10 + (0.5 * math.pi + 0.10) * i / 1800.0
        hit = bvh.ray_cast(origin, Vector((math.cos(angle), 0.0, math.sin(angle))), 1.0)[0]
        if hit is not None and hit.z > half[-1][1] + (1e-4 if len(half) == 1 else -1.0):
            half.append((max(hit.x, 0.0), hit.z))
    half[-1] = (0.0, half[-1][1])
    return _mirrored(_place(half, (count + 1) // 2), y)
