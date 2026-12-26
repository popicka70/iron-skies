"""Yak-1 (1941, high rear deck) canopy shape shared by ``refine_yak1.py`` and ``build_yak1_cockpit.py``.

Framed windscreen, sliding hood with a frame at each end only, and behind it a solid roof with one
D-shaped window per side (spec 0120 Y1-3). Blender frame: +X starboard, +Y nose, +Z up, metres.
Original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math

from mathutils import Vector

CANOPY_WS_FOOT_Y = 0.355
CANOPY_WS_BOW_Y = -0.025
CANOPY_HOOD_REAR_Y = -0.780
CANOPY_REAR_END_Y = -1.280

CANOPY_SILL_Z_FRONT = 0.562
CANOPY_SILL_Z_MID = 0.495
CANOPY_SILL_Z_REAR = 0.505

CANOPY_SILL_HALF_W = 0.348
CANOPY_ARMOUR_BOT_X = 0.165
CANOPY_ARMOUR_TOP_X = 0.132
CANOPY_ARMOUR_BOT_Z = 0.562
CANOPY_ARMOUR_TOP_Z = 0.808
CANOPY_CROWN_Z = 0.822        # drawings 0.76-0.82 over the datum (+-0.03); the pilot eye needs 100 mm below it
CANOPY_REAR_CROWN_Z = 0.785   # the lowered rear deck starts here

# Side window in the solid rear roof, side view: y (nose +), z. Convex, straight front edge.
REAR_WINDOW = (
    (-0.820, .522), (-0.820, .742), (-0.880, .738), (-0.945, .728), (-1.010, .712), (-1.070, .690), (-1.120, .664),
    (-1.158, .635), (-1.180, .605), (-1.187, .577), (-1.178, .552), (-1.155, .533), (-1.120, .524), (-1.080, .522),
)


def canopy_sill_z(y: float) -> float:
    if y >= CANOPY_WS_BOW_Y:
        t = max(0.0, min(1.0, (y - CANOPY_WS_BOW_Y) / (CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y)))
        return CANOPY_SILL_Z_MID + (CANOPY_SILL_Z_FRONT - CANOPY_SILL_Z_MID) * (t ** 1.6)
    if y >= CANOPY_HOOD_REAR_Y:
        return CANOPY_SILL_Z_MID
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    return CANOPY_SILL_Z_MID + (CANOPY_SILL_Z_REAR - CANOPY_SILL_Z_MID) * (t * t)


def canopy_half_width(y: float) -> float:
    if y >= CANOPY_WS_BOW_Y:
        t = max(0.0, min(1.0, (y - CANOPY_WS_BOW_Y) / (CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y)))
        return CANOPY_SILL_HALF_W - 0.048 * (t ** 1.5)
    if y >= CANOPY_HOOD_REAR_Y:
        t = (CANOPY_WS_BOW_Y - y) / (CANOPY_WS_BOW_Y - CANOPY_HOOD_REAR_Y)
        return CANOPY_SILL_HALF_W + 0.006 * math.sin(math.pi * t) - 0.006 * t
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    return 0.342 - 0.036 * (t ** 1.25)


def canopy_crown_z(y: float) -> float:
    if y >= CANOPY_HOOD_REAR_Y:
        t = max(0.0, min(1.0, (CANOPY_WS_BOW_Y - y) / (CANOPY_WS_BOW_Y - CANOPY_HOOD_REAR_Y)))
        return CANOPY_ARMOUR_TOP_Z + (CANOPY_CROWN_Z - CANOPY_ARMOUR_TOP_Z) * math.sin(math.pi / 2 * min(1.0, 2 * t))
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    return CANOPY_CROWN_Z - (CANOPY_CROWN_Z - CANOPY_REAR_CROWN_Z) * t


def canopy_arch_points(y: float, n_pts: int = 19) -> list[Vector]:
    """Port sill (-X) over the crown to the starboard sill (+X): flat cheeks, round shoulders."""
    hw, z0, zt = canopy_half_width(y), canopy_sill_z(y), canopy_crown_z(y)
    h = max(0.05, zt - z0)
    top_ratio = CANOPY_ARMOUR_TOP_X / CANOPY_SILL_HALF_W
    if y < CANOPY_HOOD_REAR_Y:
        t_r = min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y))
        top_ratio *= 1.0 - 0.14 * t_r
    pts: list[Vector] = []
    for i in range(n_pts):
        u = -1.0 + 2.0 * i / (n_pts - 1)
        au = abs(u)
        if au <= 0.40:
            s = u / 0.40
            pts.append(Vector((s * hw * top_ratio, y, zt - 0.015 * s * s * (h / 0.35))))
        else:
            s = (au - 0.40) / 0.60
            x_sh, z_sh = hw * top_ratio, zt - 0.015 * (h / 0.35)
            pts.append(Vector((math.copysign(x_sh + (hw - x_sh) * s ** 0.76, u), y, z_sh - (z_sh - z0) * s ** 1.28)))
    return pts


def quarter_pane(sign: float, th: float, tv: float) -> Vector:
    """Curved side pane of the windscreen: ``th`` foot to hood bow, ``tv`` sill to top."""
    sx = sign * (CANOPY_ARMOUR_BOT_X + (CANOPY_SILL_HALF_W - CANOPY_ARMOUR_BOT_X) * th ** 0.72)
    sy = CANOPY_WS_FOOT_Y + (CANOPY_WS_BOW_Y - CANOPY_WS_FOOT_Y) * th
    sz = CANOPY_ARMOUR_BOT_Z + (CANOPY_SILL_Z_MID - CANOPY_ARMOUR_BOT_Z) * th ** 0.85
    tx = sign * CANOPY_ARMOUR_TOP_X
    return Vector((sx + (tx - sx) * tv ** 1.22 + sign * math.sin(math.pi * tv) * 0.022 * th,
                   sy + (CANOPY_WS_BOW_Y - sy) * tv, sz + (CANOPY_ARMOUR_TOP_Z - sz) * tv))


def rear_surface(y: float, z: float, sign: float) -> Vector:
    """Point of the rear roof at height ``z`` on one side."""
    sec = canopy_arch_points(y, 73)
    half = sec[:37] if sign < 0 else sec[:35:-1]
    for a, b in zip(half, half[1:]):
        if a.z <= z <= b.z:
            return a.lerp(b, (z - a.z) / max(b.z - a.z, 1e-9))
    return half[0].copy()
