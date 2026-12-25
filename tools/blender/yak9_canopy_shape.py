"""Yak-9D rear glazing shape shared by ``refine_yak9.py`` and ``build_yak9_cockpit.py``.

One clear piece from the sliding hood to the rear deck with a U-shaped aft end, no middle arch and no
stringers (spec 0119 Y9-2). Blender frame: +X starboard, +Y nose, +Z up, metres. Original Iron Skies
artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math

from mathutils import Vector

# Foot of the glass, port half mirrored: y, half-width, z. The last point is the end of the U.
REAR_FOOT = (
    (-0.678, .328, .521), (-0.800, .328, .521), (-0.900, .326, .522), (-1.000, .320, .524),
    (-1.080, .310, .528), (-1.150, .294, .533), (-1.210, .271, .542), (-1.255, .241, .553),
    (-1.290, .203, .566), (-1.313, .158, .581), (-1.327, .108, .595), (-1.334, .055, .606), (-1.336, .0, .610),
)
REAR_CROWN_FRONT_Z = 0.846
# 64 mm armoured glass behind the headrest: it leans forward from the deck to the hood rear frame.
REAR_ARMOUR_BOTTOM = (-0.893, .543, .160)  # y, z, half-width of the glass
REAR_ARMOUR_TOP = (-0.782, .800, .112)


def _at(y: float) -> tuple[float, float]:
    pts = REAR_FOOT
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    for a, b in zip(pts, pts[1:]):
        if a[0] >= y >= b[0]:
            t = (a[0] - y) / (a[0] - b[0])
            return a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t
    return pts[-1][1], pts[-1][2]


def rear_crown_z(y: float) -> float:
    t = max(0.0, min(1.0, (REAR_FOOT[0][0] - y) / (REAR_FOOT[0][0] - REAR_FOOT[-1][0])))
    return REAR_CROWN_FRONT_Z - (REAR_CROWN_FRONT_Z - REAR_FOOT[-1][2]) * t ** 1.5


def rear_section(y: float, n: int = 19) -> list[Vector]:
    """Port foot over the crown to the starboard foot; the hood section narrowing into the U."""
    hw, z0 = _at(y)
    zt = rear_crown_z(y)
    h = max(0.0, zt - z0)
    top = 0.393
    pts = []
    for i in range(n):
        u = -1.0 + 2.0 * i / (n - 1)
        if abs(u) <= 0.40:
            s = u / 0.40
            pts.append(Vector((s * hw * top, y, zt - 0.041 * h * s * s)))
        else:
            s = (abs(u) - 0.40) / 0.60
            x = hw * (top + (1.0 - top) * s ** 0.72)
            z = zt - 0.041 * h - (h - 0.041 * h) * s ** 1.35
            pts.append(Vector((math.copysign(x, u), y, z)))
    return pts


def rear_rings(n: int = 19) -> list[list[Vector]]:
    ys = [p[0] for p in REAR_FOOT[:-1]]
    ys.insert(1, -0.735)
    return [rear_section(y, n) for y in ys]


def rear_foot_curve() -> list[Vector]:
    """Glass foot from the port front corner round the U to the starboard front corner."""
    port = [Vector((-w, y, z)) for y, w, z in REAR_FOOT]
    return port + [Vector((-p.x, p.y, p.z)) for p in reversed(port[:-1])]


def rear_armour_corners() -> list[Vector]:
    """Front face of the armoured glass: bottom port, bottom starboard, top starboard, top port."""
    (yb, zb, wb), (yt, zt, wt) = REAR_ARMOUR_BOTTOM, REAR_ARMOUR_TOP
    return [Vector((-wb, yb, zb)), Vector((wb, yb, zb)), Vector((wt, yt, zt)), Vector((-wt, yt, zt))]
