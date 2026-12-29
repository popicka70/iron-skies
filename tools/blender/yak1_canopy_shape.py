"""Yak-1 (1941-42 early razorback, Series 1-69) canopy shape shared by exterior and cockpit builders.

Authentic early Yak-1 greenhouse: smooth rounded-arch main windscreen bow, flat raked 64 mm
armoured front pane with a smoothly curved arch top, curved panoramic upper brow pane joined
by twin upper-corner struts, curved side quarter panes, sliding hood with front/mid/rear arches,
and solid razorback rear roof with clean trapezoidal-D side windows.
Blender frame: +X starboard, +Y nose, +Z up, metres.
Original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math

from mathutils import Vector

CANOPY_WS_FOOT_Y = 0.355
CANOPY_WS_ARMOUR_TOP_Y = 0.030
CANOPY_WS_BOW_Y = -0.025
CANOPY_HOOD_MID_Y = -0.315
CANOPY_HOOD_REAR_Y = -0.780
CANOPY_REAR_END_Y = -1.280

CANOPY_SILL_Z_FRONT = 0.562
CANOPY_SILL_Z_MID = 0.495
CANOPY_SILL_Z_REAR = 0.505

CANOPY_SILL_HALF_W = 0.348
CANOPY_ARMOUR_BOT_X = 0.162
CANOPY_ARMOUR_TOP_X = 0.126
CANOPY_ARMOUR_BOT_Z = 0.562
CANOPY_ARMOUR_TOP_Z = 0.788
CANOPY_ARMOUR_ARCH_DROP = 0.020
CANOPY_BOW_CROWN_Z = 0.814
CANOPY_CROWN_Z = 0.822        # side_profile.toml 0.805 +- 0.03; 102 mm headroom over eye z=0.720 (> 100 mm gate)
CANOPY_REAR_CROWN_Z = 0.785   # smooth transition into high early Yak-1 razorback spine

# Bow parameter u in [-1, 1] where the two upper-corner windscreen struts meet the main bow.
CANOPY_BROW_BOW_U = 0.38

# Clean trapezoidal-D side window in the solid rear razorback roof (side view: y, z).
# Includes intermediate front-vertical & bottom points so exterior RearCanopyGlass and cockpit
# HoodPane/Rear roof side hug the curved razorback arch with 0.0 mm gap (0.00 deg2 see-through).
REAR_WINDOW = (
    (-0.815, 0.518), (-0.815, 0.574), (-0.815, 0.630), (-0.815, 0.686), (-0.815, 0.742),
    (-0.895, 0.740), (-0.975, 0.728), (-1.055, 0.706), (-1.125, 0.676),
    (-1.182, 0.640), (-1.218, 0.602), (-1.228, 0.568), (-1.214, 0.538),
    (-1.180, 0.522), (-1.115, 0.518), (-1.015, 0.518), (-0.915, 0.518),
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
        return CANOPY_SILL_HALF_W + 0.005 * math.sin(math.pi * t) - 0.006 * t
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    return 0.342 - 0.036 * (t ** 1.25)


def canopy_crown_z(y: float) -> float:
    if y >= CANOPY_HOOD_REAR_Y:
        t = max(0.0, min(1.0, (CANOPY_WS_BOW_Y - y) / (CANOPY_WS_BOW_Y - CANOPY_HOOD_REAR_Y)))
        return CANOPY_BOW_CROWN_Z + (CANOPY_CROWN_Z - CANOPY_BOW_CROWN_Z) * math.sin(math.pi * 0.5 * min(1.0, 2.0 * t))
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    return CANOPY_CROWN_Z - (CANOPY_CROWN_Z - CANOPY_REAR_CROWN_Z) * t


def canopy_arch_point(y: float, u: float) -> Vector:
    """Single point on the smooth Yak-1 rounded-crown horseshoe arch for u in [-1, 1]."""
    hw, z0, zt = canopy_half_width(y), canopy_sill_z(y), canopy_crown_z(y)
    h = max(0.05, zt - z0)
    if y < CANOPY_HOOD_REAR_Y:
        t_r = min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y))
        x_exp = 0.86 + 0.05 * t_r
        z_exp = 0.76 + 0.06 * t_r
    else:
        x_exp, z_exp = 0.86, 0.76
    th = max(-1.0, min(1.0, u)) * (math.pi * 0.5)
    st, ct = math.sin(th), max(0.0, math.cos(th))
    x = math.copysign(hw * (abs(st) ** x_exp), th)
    z = z0 + h * (ct ** z_exp)
    return Vector((x, y, z))


def canopy_arch_points(y: float, n_pts: int = 25) -> list[Vector]:
    """Port sill (-X) over smooth rounded arch crown to starboard sill (+X)."""
    return [canopy_arch_point(y, -1.0 + 2.0 * i / (n_pts - 1)) for i in range(n_pts)]


def armour_plane_y(z: float) -> float:
    """Exact Y on the flat raked 64 mm armoured windscreen plane for height Z."""
    t = (z - CANOPY_ARMOUR_BOT_Z) / (CANOPY_ARMOUR_TOP_Z - CANOPY_ARMOUR_BOT_Z)
    return CANOPY_WS_FOOT_Y + (CANOPY_WS_ARMOUR_TOP_Y - CANOPY_WS_FOOT_Y) * t


def armour_arch_top_point(u: float) -> Vector:
    """Point along the curved top arch of the flat armoured windscreen, u in [-1, 1] (port->stbd)."""
    u = max(-1.0, min(1.0, u))
    x = u * CANOPY_ARMOUR_TOP_X
    z = CANOPY_ARMOUR_TOP_Z - CANOPY_ARMOUR_ARCH_DROP * (u * u)
    return Vector((x, armour_plane_y(z), z))


def armour_arch_outline(n_arch: int = 17) -> list[Vector]:
    """Planar polygon outline of the arched flat armoured windscreen (CCW looking from front)."""
    bl = Vector((-CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    br = Vector((+CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    arch = [armour_arch_top_point(1.0 - 2.0 * i / (n_arch - 1)) for i in range(n_arch)]
    return [bl, br, *arch]


def brow_pane(u: float, tv: float) -> Vector:
    """Curved panoramic upper brow pane from armoured windscreen arch (tv=0) to main bow (tv=1)."""
    p0 = armour_arch_top_point(u)
    p1 = canopy_arch_point(CANOPY_WS_BOW_Y, u * CANOPY_BROW_BOW_U)
    # Subtle upward crown curve matching the smooth longitudinal canopy blend
    p = p0.lerp(p1, tv)
    p.z += 0.004 * math.sin(math.pi * tv) * (1.0 - 0.5 * u * u)
    return p


def quarter_pane(sign: float, th: float, tv: float) -> Vector:
    """Curved side pane of the windscreen: ``th`` armour-post (0) to main bow (1), ``tv`` sill (0) to top (1)."""
    # Bottom sill curve from armour foot corner to main bow sill
    sill_p0 = Vector((sign * CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    sill_p1 = canopy_arch_point(CANOPY_WS_BOW_Y, sign)
    sx = sign * (CANOPY_ARMOUR_BOT_X + (CANOPY_SILL_HALF_W - CANOPY_ARMOUR_BOT_X) * (th ** 0.72))
    sy = sill_p0.y + (sill_p1.y - sill_p0.y) * th
    sz = sill_p0.z + (sill_p1.z - sill_p0.z) * (th ** 0.85)
    sill_pt = Vector((sx, sy, sz))

    # Top strut curve from armour upper corner back to main bow shoulder (brow_pane edge)
    top_pt = brow_pane(sign, th)

    # Front edge (th=0) lies strictly along the straight armoured windscreen side post;
    # rear edge (th=1) lies strictly along canopy_arch_point(CANOPY_WS_BOW_Y, u).
    front_pt = sill_p0.lerp(armour_arch_top_point(sign), tv)
    rear_u = sign * (1.0 - (1.0 - CANOPY_BROW_BOW_U) * tv)
    rear_pt = canopy_arch_point(CANOPY_WS_BOW_Y, rear_u)

    # Coons-style smooth transfinite interpolation across all 4 boundary curves
    lin = sill_pt.lerp(top_pt, tv)
    edge_blend = front_pt.lerp(rear_pt, th)
    corners = sill_p0.lerp(armour_arch_top_point(sign), tv).lerp(
        sill_p1.lerp(canopy_arch_point(CANOPY_WS_BOW_Y, sign * CANOPY_BROW_BOW_U), tv), th
    )
    return lin + edge_blend - corners


def rear_surface(y: float, z: float, sign: float) -> Vector:
    """Point of the rear roof at height ``z`` on one side."""
    sec = canopy_arch_points(y, 73)
    half = sec[:37] if sign < 0 else sec[:35:-1]
    for a, b in zip(half, half[1:]):
        if a.z <= z <= b.z:
            return a.lerp(b, (z - a.z) / max(b.z - a.z, 1e-9))
    return half[0].copy()
