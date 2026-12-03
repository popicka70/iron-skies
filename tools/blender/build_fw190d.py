"""Focke-Wulf Fw 190 D-9 (Jumo 213 A-1, annular radiator, long spinner).

Run:

    blender --background --threads 6 --python tools/blender/build_fw190d.py

Outputs:

    game/assets/aircraft/fw190-d9/model/fw190-d9_lod0.glb
    art/aircraft/fw190-d9/fw190-d9.blend

The side outlines come from `art/aircraft/fw190-d9/profiles.json`, digitised from
the CC BY-SA 3.0 B. Huber Fw 190 D-9 three-view (recorded licence exception, see
`docs/art/aircraft-references.md`); the plan comes from the public-domain FM 30-30
F.W. 190 A-3 card, because that sheet's plan draws the horizontal tailplane the
Huber plan omits (playbook lesson 20, per-view sources). The D-9 is not a
stretched A-8: Jumo 213 A-1 inverted V-12 in an annular-radiator cowling, the
nose ~0.65 m longer ahead of the wing, an aft fuselage plug, the Ta 152-type
enlarged fin/rudder, the late blown Erla hood, a 3.5 m VS 111 propeller and no
BMW 801 cooling fan. Paint is data in `art/aircraft/fw190-d9/scheme.json`. Check
the shape with `tools/blueprint_score.py --aircraft fw190-d9`. For shape
iteration, `AIRCRAFT_FAST=1` skips the atlas and the bakes.
"""

from __future__ import annotations

import math
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    airfoil_loop,
    attach_occlusion,
    box,
    collection_objects,
    cylinder,
    cylinder_between,
    descendants,
    export_glb,
    gauge_needle,
    image_material,
    join_meshes,
    loft,
    material,
    mesh_object,
    naca_offset,
    new_collection,
    reset_scene,
    rivet_strip,
    superellipse,
    tube_from_points,
    uv_unwrap_all,
)
from aircraft_blueprint import Blueprint, Planform, egg_section, span_stations  # noqa: E402
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    bake_atlas_normal,
    bake_paint,
    split_detail,
    textured_objects,
    weather,
)

# ---------------------------------------------------------------------------
# Dimensions (metres, Blender frame: +Y nose, +Z up, origin at CoG)
# ---------------------------------------------------------------------------

SPAN = 10.50
SPAN_HALF = SPAN / 2.0
LENGTH = 10.20

# The drawing fixes the outlines; the frame needs the spinner tip Y and the
# thrust-line Z. With these the fixed cockpit eye (0, -0.05, +0.72; Main.cs) sits
# under the Erla hood 0.48 m behind the windscreen base, the canopy top is
# 0.20 m above the eye, and the wheels sit on the sim gear contacts. The origin
# is the cockpit eye (tier A), 4.35 m aft of the spinner tip and ~0.9 m aft of
# the real CoG (25 % MAC, wing LE s 2.60, MAC 1.74) - the same tier-A
# compromise as the A-8 (lesson 6/18), documented in validation.md.
SPINNER_TIP_Y = 4.35
THRUST_Z = 0.0
BP = Blueprint("fw190-d9", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a height measured from the thrust line in the drawing."""
    return THRUST_Z + rel


# Drawing stations (metres aft of the spinner tip), measured on the side mask
# (423 px/m on the source drawing, 100 px/m in the mask).
SPINNER_BACK_S = 0.34
PROP_S = 0.30
WINDSCREEN_S = 3.72
CANOPY_REAR_S = 4.92
MAST_S = 5.86
FIN_LE_S = 8.55
RUDDER_HINGE_S = 9.45
FUSELAGE_END_S = 10.16
# The canopy lower rail runs just above the cockpit sill (the drawn spine top).
SILL_Z = _z(0.70)

# The drawing's canopy is replaced by the spine (cockpit opening) between the
# windscreen and the aft fairing; the hood is built separately on CANOPY_TOP.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(3.55), _y(4.98)), (_y(FIN_LE_S - 0.05), _y(10.4))],
    anchors=[(_y(3.50), _z(0.72)), (_y(3.72), SILL_Z), (_y(4.60), SILL_Z),
             (_y(4.98), _z(0.84)), (_y(5.30), _z(0.79)), (_y(6.00), _z(0.66)),
             (_y(6.60), _z(0.55)), (_y(7.20), _z(0.44)), (_y(7.80), _z(0.43)),
             (_y(FIN_LE_S), _z(0.57)), (_y(FUSELAGE_END_S), _z(0.34))],
    radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(8.30), _y(10.4))],
    anchors=[(_y(0.34), _z(-0.37)), (_y(0.80), _z(-0.54)), (_y(1.30), _z(-0.58)),
             (_y(1.95), _z(-0.64)), (_y(2.20), _z(-0.75)), (_y(2.70), _z(-0.78)),
             (_y(3.20), _z(-0.66)), (_y(3.60), _z(-0.66)), (_y(4.20), _z(-0.63)),
             (_y(4.85), _z(-0.58)), (_y(5.60), _z(-0.51)),
             (_y(6.40), _z(-0.48)), (_y(7.20), _z(-0.42)), (_y(8.00), _z(-0.33)),
             (_y(8.60), _z(-0.27)), (_y(9.20), _z(-0.20)), (_y(FUSELAGE_END_S), _z(-0.04))],
    radius=2)
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(1.95), _y(5.20)), (_y(8.85), _y(10.4))],
    anchors=[(_y(0.36), 0.42), (_y(0.80), 0.47), (_y(1.30), 0.49), (_y(1.90), 0.50),
             (_y(5.25), 0.41), (_y(6.00), 0.405), (_y(7.00), 0.345), (_y(8.00), 0.285),
             (_y(8.80), 0.21), (_y(9.40), 0.15), (_y(FUSELAGE_END_S), 0.05)],
    radius=2)
CANOPY_TOP = BP.top_curve(radius=1)

FUSELAGE_SEGMENTS = 30

# Low wing with 5 degrees dihedral (published; wing unchanged from the A-8).
WING_ROOT_Z = _z(-0.545)
WING_DIHEDRAL = math.radians(5.0)
WING_ROOT_THICKNESS = 0.155
WING_TIP_THICKNESS = 0.11
WING_CAMBER = 0.02
WING_ROOT_X = 0.50
WING = Planform(BP.planform(y_min=_y(4.95), y_max=_y(2.50), x_min=WING_ROOT_X),
                WING_ROOT_X, SPAN_HALF)

# Tailplane: low on the fin, rectangular planform with rounded tips (unchanged
# from the A-8; stations from the A-3 card plan at 9.10-10.12 m aft of the nose).
TAIL_Z = _z(0.30)
TAIL_THICKNESS = 0.09
_TAIL_STATIONS = BP.planform(y_min=_y(10.12), y_max=_y(9.06), x_min=0.08)
TAIL = Planform(_TAIL_STATIONS, 0.08, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x

PROP_Y = _y(PROP_S)
PROP_RADIUS = 1.75

# Main gear: same wide-track A-8 arrangement, drawn 2.17 m below the thrust line
# (wheel bottom to thrust line measured on the side view: 920 px at 423 px/m).
MAIN_GEAR_Y = 4.35 - 3.55
MAIN_GEAR_X = 1.65
MAIN_WHEEL_Z = -2.17 + 0.32
TAIL_GEAR_Y = 4.35 - 9.02
TAIL_WHEEL_Z = -1.02 + 0.15


# ---------------------------------------------------------------------------
# Fuselage
# ---------------------------------------------------------------------------


def upper_exponent(y: float) -> float:
    """Round cowl crown, flat sill under the canopy."""
    s = BP.s(y)
    inside = min(s - (WINDSCREEN_S + 0.08), (CANOPY_REAR_S - 0.08) - s)
    f = max(0.0, min(1.0, inside / 0.20))
    return 2.15 + f * (4.6 - 2.15)


def fuselage_station_at(y: float):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    # The BMW 801 cowl is a broad round barrel; the rear fuselage settles to
    # mid-depth. Blend from the cowl to the tail over the wing.
    blend = min(1.0, max(0.0, (BP.s(y) - 1.5) / 2.5))
    breadth = _z(0.02) + blend * (0.5 * (top + bottom) - _z(0.02))
    breadth = min(max(breadth, bottom + 0.2 * (top - bottom)), bottom + 0.8 * (top - bottom))
    return width, top, bottom, breadth


def section_ring(y: float, segments: int = FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(y, width, top, bottom, count=segments,
                       breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
                       n_upper=upper_exponent(y), n_lower=2.2)


def fuselage_ys(y_start: float, y_end: float, step: float = 0.15) -> list[float]:
    count = max(2, int(math.ceil(abs(y_start - y_end) / step)) + 1)
    return [y_start + (y_end - y_start) * i / (count - 1) for i in range(count)]


def build_fuselage(exterior, mat):
    front_y = _y(SPINNER_BACK_S)
    end_y = _y(FUSELAGE_END_S)
    loft("FuselageFront", [section_ring(y) for y in fuselage_ys(front_y, 1.30)],
         exterior, mat, cap_start=True, cap_end=False, split_angle_deg=32.0)
    loft("FuselageCenter", [section_ring(y) for y in fuselage_ys(1.30, -0.75)],
         exterior, mat, cap_start=False, cap_end=False, split_angle_deg=32.0)
    loft("FuselageRear", [section_ring(y) for y in fuselage_ys(-0.75, end_y)],
         exterior, mat, cap_start=False, cap_end=True, split_angle_deg=32.0)


def fuselage_surface_point(y, angle, offset=1.003):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, s = math.cos(angle), math.sin(angle)
    n = upper_exponent(y) if s >= 0.0 else 2.2
    power = 2.0 / n
    radius = (z_top - mid) if s >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(s) ** power, s)
    return x, y, z


def fuselage_side_x(y, z, side, offset=0.008):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = upper_exponent(y), max(1e-6, z_top - mid)
    else:
        n, radius = 2.2, max(1e-6, mid - z_bottom)
    t = min(1.0, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t**n) ** (1.0 / n))
    return side * (x + offset)


# ---------------------------------------------------------------------------
# Wing and tail
# ---------------------------------------------------------------------------


def wing_planform(t):
    """Return (x, chord, leading-edge y, centre z) for span fraction t in [-1, 1]."""
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    a = abs(t)
    if a > 0.98:
        # Round the tip over the last 2 % with a circular cap instead of a sharp
        # mid-chord point (the drawing's tips are rounded, not pointed).
        mid = 0.5 * (le_y + te_y)
        f = math.sqrt(max(0.0, 1.0 - ((a - 0.98) / 0.02) ** 2))
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    chord = max(le_y - te_y, 0.004)
    z = WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_ROOT_X)
    return x, chord, le_y, z


def wing_thickness(t):
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t, chord_fraction, upper):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, theta = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.5) * (abs(t) ** 1.4)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def wing_lower_z(x, y):
    t = max(-1.0, min(1.0, x / SPAN_HALF))
    _, chord, le_y, _ = wing_planform(t)
    c = max(0.0, min(1.0, (le_y - y) / max(chord, 1e-6)))
    return wing_point(t, c, upper=False)[2]


def wing_upper_z(x, y):
    t = max(-1.0, min(1.0, x / SPAN_HALF))
    _, chord, le_y, _ = wing_planform(t)
    c = max(0.0, min(1.0, (le_y - y) / max(chord, 1e-6)))
    return wing_point(t, c, upper=True)[2]


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 22)]
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.5) * (abs(t) ** 1.4)
        section = []
        for cx, cz in airfoil_loop(WING_CAMBER, 0.4, wing_thickness(t), count=22):
            dy = -cx * chord
            dz = cz * chord
            section.append((
                x,
                le_y + dy * math.cos(twist) - dz * math.sin(twist),
                z_center + dy * math.sin(twist) + dz * math.cos(twist),
            ))
        rings.append(section)
    loft("Wing", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)


def build_wing_panel(name, t0, t1, exterior, mat, chord0=0.74, chord1=1.0):
    t_mid = 0.5 * (t0 + t1)
    x_mid, chord_mid, le_mid, z_mid = wing_planform(t_mid)
    hinge = (x_mid, le_mid - chord0 * chord_mid, z_mid)
    rings = []
    for i in range(9):
        t = t0 + (t1 - t0) * i / 8.0
        upper0 = wing_point(t, chord0, True)
        upper1 = wing_point(t, chord1, True)
        lower1 = wing_point(t, chord1, False)
        lower0 = wing_point(t, chord0, False)
        eps = 0.006
        rings.append([
            (upper0[0] - hinge[0], upper0[1] - hinge[1], upper0[2] - hinge[2] + eps),
            (upper1[0] - hinge[0], upper1[1] - hinge[1], upper1[2] - hinge[2] + eps),
            (lower1[0] - hinge[0], lower1[1] - hinge[1], lower1[2] - hinge[2] - eps),
            (lower0[0] - hinge[0], lower0[1] - hinge[1], lower0[2] - hinge[2] - eps),
        ])
    obj = loft(name, rings, exterior, mat, cap_start=True, cap_end=True,
               split_angle_deg=32.0)
    obj.location = hinge


def tail_edges(x):
    le_y, te_y = TAIL.edges(x)
    a = abs(x) / TAIL_SPAN_HALF
    if a > 0.97:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.03)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return le_y, te_y


def build_tail(exterior, mat):
    half = span_stations(TAIL_SPAN_HALF, 12)
    xs = [-x for x in reversed(half[1:])] + half
    rings = []
    for x in xs:
        le_y, te_y = tail_edges(x)
        chord = max(le_y - te_y, 0.004)
        rings.append([(x, le_y - cx * chord, TAIL_Z + cz * chord)
                      for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=16)])
    loft("Tailplane", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x0, x1 = side * 0.10, side * 0.95 * TAIL_SPAN_HALF
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        hinge = (x_mid, le_mid - 0.70 * (le_mid - te_mid), TAIL_Z)
        rings = []
        for i in range(9):
            x = x0 + (x1 - x0) * i / 8.0
            le_y, te_y = tail_edges(x)
            chord = max(le_y - te_y, 0.004)
            hinge_half = naca_offset(0.0, 0.4, TAIL_THICKNESS, 0.70)[1] * chord
            pts = ((x, le_y - 0.70 * chord, TAIL_Z + hinge_half + 0.003),
                   (x, te_y, TAIL_Z + 0.002), (x, te_y, TAIL_Z - 0.002),
                   (x, le_y - 0.70 * chord, TAIL_Z - hinge_half - 0.003))
            rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in pts])
        obj = loft(f"Elevator{suffix}", rings, exterior, mat, cap_start=True, cap_end=True,
                   split_angle_deg=32.0)
        obj.location = hinge


def build_fin(exterior, mat):
    """Short, tall fin and rudder sharing the hinge line."""
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = FUSELAGE_BOTTOM(hinge_y) + 0.03
    rows = []
    for row in BP.data["side"]["rows"]:
        z = row["z"] + BP.dz
        for s_le, s_te in row["runs"]:
            if s_te > FIN_LE_S + 0.50 and s_le > FIN_LE_S - 0.40:
                rows.append((z, s_le, s_te))
                break
    rows.sort()
    rows = [r for r in rows if r[0] >= root_z]
    top_z = rows[-1][0]
    spine = FUSELAGE_TOP(_y(FIN_LE_S + 0.2))
    zs = [r[0] for r in rows]

    def at(z):
        i = max(0, min(len(rows) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
        f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
        s_le = rows[i][1] + (rows[i + 1][1] - rows[i][1]) * f
        s_te = rows[i][2] + (rows[i + 1][2] - rows[i][2]) * f
        return s_le, s_te

    stations = []
    for i in range(17):
        z = root_z + (top_z - root_z) * math.sin(0.5 * math.pi * i / 17.0)
        s_le, s_te = at(z)
        le = _y(s_le) if (z > spine - 0.02 and s_le > FIN_LE_S - 0.2) else hinge_y + 0.42
        stations.append((z, le, _y(s_te)))
    stations.append((top_z, hinge_y + 0.03, hinge_y - 0.03))

    hinge_z = 0.5 * (root_z + top_z)
    fin_rings = []
    rudder_rings = []
    for z, le_y, te_y in stations:
        le_y = max(le_y, hinge_y + 0.03)
        te_y = min(te_y, hinge_y - 0.03)
        chord = le_y - te_y
        hinge_fraction = (le_y - hinge_y) / chord
        thickness = 0.10 if z < 1.0 else 0.10 - 0.04 * (z - 1.0) / max(top_z - 1.0, 1e-6)

        def point(x, sign):
            return (sign * naca_offset(0.0, 0.4, thickness, x)[1] * chord, le_y - x * chord, z)

        fin_xs = [hinge_fraction * 0.5 * (1.0 - math.cos(math.pi * i / 13.0)) for i in range(14)]
        rudder_xs = [hinge_fraction + (1.0 - hinge_fraction) * i / 9.0 for i in range(10)]
        fin_rings.append([point(x, 1.0) for x in fin_xs]
                         + [point(x, -1.0) for x in reversed(fin_xs[1:])])
        rudder_rings.append([
            (p[0], p[1] - hinge_y, p[2] - hinge_z)
            for p in ([point(x, 1.0) for x in rudder_xs]
                      + [point(x, -1.0) for x in reversed(rudder_xs[:-1])])
        ])

    loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    rudder = loft("Rudder", rudder_rings, exterior, mat, cap_start=True, cap_end=True,
                  split_angle_deg=32.0)
    rudder.location = (0.0, hinge_y, hinge_z)


def empty(name: str, location, collection):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.18
    obj.location = location
    return obj


def parent_keep(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


# ---------------------------------------------------------------------------
# Gear, propeller, canopy
# ---------------------------------------------------------------------------


def build_gear(exterior, metal, tyre, dark, airframe):
    # Wide-track gear hinged under the wing root and splayed outboard. The D-9
    # leg is longer than the A-8's: the wheel bottom sits 2.17 m below the
    # thrust line on the side view, because the 3.5 m VS 111 otherwise has no
    # ground clearance (measured clearance 0.42 m at the level attitude).
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        top = (side * 0.72, MAIN_GEAR_Y, wing_lower_z(side * 0.72, MAIN_GEAR_Y) + 0.03)
        pivot = empty(f"GearMain{suffix}", top, exterior)
        wheel_c = (side * MAIN_GEAR_X, MAIN_GEAR_Y, MAIN_WHEEL_Z)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top,
                             (side * 1.42, MAIN_GEAR_Y, -1.30), 0.052, exterior, metal),
            cylinder_between(f"GearOleo{suffix}", (side * 1.40, MAIN_GEAR_Y, -1.24),
                             (side * 1.70, MAIN_GEAR_Y, -1.64), 0.036, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (side * 1.56, MAIN_GEAR_Y, MAIN_WHEEL_Z),
                             (side * 1.80, MAIN_GEAR_Y, MAIN_WHEEL_Z), 0.030,
                             exterior, metal),
            cylinder(f"GearWheel{suffix}", wheel_c, 0.32, 0.21, exterior, tyre,
                     axis=(1.0, 0.0, 0.0), vertices=26),
            cylinder(f"GearHub{suffix}", (side * MAIN_GEAR_X, MAIN_GEAR_Y, MAIN_WHEEL_Z),
                     0.15, 0.216, exterior, metal, axis=(1.0, 0.0, 0.0), vertices=20),
            # Inboard gear door, raked behind the leg like the A-8's.
            box(f"GearDoor{suffix}", (side * 1.14, MAIN_GEAR_Y, -1.05),
                (0.022, 0.30, 0.62), exterior, airframe,
                rotation=(0.0, -side * 0.62, 0.0)),
        ]
        for part in parts:
            parent_keep(part, pivot)

    tail_top = FUSELAGE_BOTTOM(TAIL_GEAR_Y + 0.05) + 0.05
    tail_pivot = empty("GearTail", (0.0, TAIL_GEAR_Y + 0.05, tail_top), exterior)
    tail_parts = [cylinder_between("GearTailLeg", (0.0, TAIL_GEAR_Y + 0.05, tail_top),
                                   (0.0, TAIL_GEAR_Y - 0.04, TAIL_WHEEL_Z + 0.10),
                                   0.034, exterior, metal)]
    for side in (-1.0, 1.0):
        tail_parts.append(cylinder_between(
            f"GearTailFork{side:+.0f}", (side * 0.06, TAIL_GEAR_Y - 0.01, TAIL_WHEEL_Z + 0.18),
            (side * 0.06, TAIL_GEAR_Y - 0.07, TAIL_WHEEL_Z + 0.10), 0.013,
            exterior, metal, vertices=10))
    tail_parts.append(cylinder("GearTailWheel", (0.0, TAIL_GEAR_Y - 0.07, TAIL_WHEEL_Z),
                               0.15, 0.09, exterior, tyre, axis=(1.0, 0.0, 0.0),
                               vertices=18))
    for part in tail_parts:
        parent_keep(part, tail_pivot)


# Pointed long spinner measured on the side view: 0.59 m across at the base
# (s 0.34), tip radius 0.02.
SPINNER_PROFILE = [(0.004, 0.020), (0.060, 0.115), (0.120, 0.175), (0.190, 0.225),
                   (0.260, 0.268), (0.340, 0.292)]


def spinner_radius(s: float) -> float:
    for (s0, r0), (s1, r1) in zip(SPINNER_PROFILE, SPINNER_PROFILE[1:]):
        if s0 <= s <= s1:
            return r0 + (r1 - r0) * (s - s0) / (s1 - s0)
    return SPINNER_PROFILE[-1][1]


def build_propeller(exterior, metal, dark):
    rings = []
    for i in range(9):
        f = i / 8.0
        sta = SPINNER_BACK_S * (1.0 - f) ** 1.1 + 0.004
        y = _y(sta)
        radius = max(0.008, spinner_radius(sta)) if i < 8 else 0.008
        rings.append([(radius * math.cos(2.0 * math.pi * k / 30.0), y,
                       THRUST_Z + radius * math.sin(2.0 * math.pi * k / 30.0))
                      for k in range(30)])
    loft("Spinner", rings, exterior, metal, cap_start=True, cap_end=True,
         split_angle_deg=45.0)

    prop = empty("Propeller", (0.0, PROP_Y, THRUST_Z), exterior)
    all_verts = []
    all_faces = []
    # VDM 9-12159 / VS 111 three-blade propeller, 3.5 m diameter.
    for blade in range(3):
        angle = 2.0 * math.pi * blade / 3.0
        ca, sa = math.cos(angle), math.sin(angle)
        stations = [0.30, 0.55, 0.85, 1.15, 1.42, 1.62, 1.75]
        chords = [0.26, 0.36, 0.40, 0.39, 0.33, 0.23, 0.10]
        ring_indices = []
        for r, chord in zip(stations, chords):
            pitch = math.radians(50.0 - 26.0 * (r - 0.30) / 1.45)
            section = airfoil_loop(0.04, 0.4, 0.12, count=14)
            start = len(all_verts)
            for cx, cz in section:
                z_local = (cx - 0.35) * chord
                y_local = cz * chord
                y_rot = y_local * math.cos(pitch) - z_local * math.sin(pitch)
                z_rot = y_local * math.sin(pitch) + z_local * math.cos(pitch)
                all_verts.append((r * ca - z_rot * sa, y_rot, r * sa + z_rot * ca))
            ring_indices.append((start, len(section)))
        for i in range(len(ring_indices) - 1):
            s0, n = ring_indices[i]
            s1, _ = ring_indices[i + 1]
            for j in range(n):
                j2 = (j + 1) % n
                all_faces.append((s0 + j, s0 + j2, s1 + j2, s1 + j))
        s0, n = ring_indices[0]
        all_faces.append(tuple(range(s0 + n - 1, s0 - 1, -1)))
        s1, n = ring_indices[-1]
        all_faces.append(tuple(range(s1, s1 + n)))

    blades = mesh_object("PropellerBlades", all_verts, all_faces, exterior, dark,
                         smooth=True, split_angle_deg=35.0)
    blades.location = (0.0, PROP_Y, THRUST_Z)
    parent_keep(blades, prop)
    root = cylinder("PropellerRoot", (0.0, PROP_Y, THRUST_Z), 0.16, 0.20, exterior, dark,
                    axis=(0.0, 1.0, 0.0), vertices=20)
    parent_keep(root, prop)


def canopy_ring(y, width, top, base, count=21, exponent=2.7):
    """A-8 bubble: round sides and a slightly flattened crown."""
    power = 2.0 / exponent
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, s = math.cos(theta), math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        z = base + (top - base) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


# Glazing half-width measured off the plan view and the cockpit opening.
CANOPY_WIDTH = [(3.72, 0.17), (3.84, 0.24), (4.00, 0.285), (4.20, 0.30),
                (4.45, 0.30), (4.65, 0.285), (4.80, 0.25), (4.92, 0.15)]


def canopy_profile(y):
    s = BP.s(y)
    width = CANOPY_WIDTH[-1][1]
    for (s0, w0), (s1, w1) in zip(CANOPY_WIDTH, CANOPY_WIDTH[1:]):
        if s0 <= s <= s1:
            width = w0 + (w1 - w0) * (s - s0) / (s1 - s0)
            break
    else:
        if s < CANOPY_WIDTH[0][0]:
            width = CANOPY_WIDTH[0][1]
    top = max(CANOPY_TOP(y), FUSELAGE_TOP(y) + 0.04)
    return width, top


def build_canopy(exterior, glass, frame, airframe):
    count = 21
    ys = [_y(WINDSCREEN_S + (CANOPY_REAR_S - WINDSCREEN_S) * i / 15.0) for i in range(16)]
    rings = []
    for y in ys:
        width, top = canopy_profile(y)
        rings.append(canopy_ring(y, width, top, base=min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03,
                                 count=count))
    mesh_object(
        "Canopy",
        [v for ring in rings for v in ring],
        [(i * count + j, i * count + j + 1, (i + 1) * count + j + 1, (i + 1) * count + j)
         for i in range(len(rings) - 1) for j in range(count - 1)],
        exterior, glass, smooth=True, split_angle_deg=58.0,
    )
    # Windscreen foot, windscreen bow, rear armour-glass frame and the sill rails.
    for name, s, radius in (("Foot", WINDSCREEN_S + 0.02, 0.020),
                            ("Windscreen", WINDSCREEN_S + 0.26, 0.022),
                            ("Rear", CANOPY_REAR_S - 0.02, 0.022)):
        y = _y(s)
        width, top = canopy_profile(y)
        tube_from_points(f"CanopyFrame{name}",
                         canopy_ring(y, width + 0.004, top + 0.004,
                                     base=min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03,
                                     count=15),
                         radius, exterior, frame)
    for side in (-1.0, 1.0):
        points = [(side * canopy_profile(y)[0], y,
                   min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.02) for y in ys]
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", points, 0.015,
                         exterior, frame)


def build_cockpit(cockpit, mats):
    interior = mats["interior"]
    dark = mats["dark"]
    metal = mats["metal"]
    leather = mats["leather"]
    face = mats["gauge_face"]
    harness = mats["harness"]

    box("CockpitFloor", (0.0, -0.05, -0.09), (0.72, 1.55, 0.05), cockpit, interior)
    box("CockpitWallL", (-0.30, -0.05, 0.19), (0.05, 1.55, 0.50), cockpit, interior)
    box("CockpitWallR", (0.30, -0.05, 0.19), (0.05, 1.55, 0.50), cockpit, interior)
    box("CockpitRear", (0.0, -0.80, 0.19), (0.56, 0.06, 0.50), cockpit, interior)
    box("CockpitFront", (0.0, 0.78, 0.22), (0.64, 0.06, 0.62), cockpit, interior)

    box("CoamingFront", (0.0, 0.76, 0.58), (0.58, 0.10, 0.07), cockpit, leather,
        rotation=(math.radians(-8.0), 0.0, 0.0))
    box("CoamingL", (-0.31, -0.05, SILL_Z - 0.03), (0.06, 1.50, 0.05), cockpit, leather)
    box("CoamingR", (0.31, -0.05, SILL_Z - 0.03), (0.06, 1.50, 0.05), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"CanopySill{suffix}", (side * 0.31, -0.05, SILL_Z - 0.015),
            (0.03, 1.40, 0.022), cockpit, metal)
        for index, y in enumerate((-0.62, -0.30, 0.02, 0.34, 0.62)):
            box(f"SidewallRib{suffix}{index}", (side * 0.28, y, 0.22),
                (0.022, 0.04, 0.36), cockpit, interior)

    # Three-section panel, two rows of four German gauges and a compass.
    tilt = math.radians(-8.0)
    box("InstrumentPanel", (0.0, 0.69, 0.43), (0.50, 0.06, 0.40), cockpit, dark,
        rotation=(tilt, 0.0, 0.0))
    box("PanelFace", (0.0, 0.658, 0.43), (0.46, 0.02, 0.34), cockpit, face,
        rotation=(tilt, 0.0, 0.0))
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"PanelSide{suffix}", (side * 0.31, 0.70, 0.43),
            (0.20, 0.05, 0.32), cockpit, dark,
            rotation=(tilt, 0.0, side * math.radians(24.0)))
        box(f"SwitchBlock{suffix}", (side * 0.31, 0.671, 0.40),
            (0.13, 0.02, 0.14), cockpit, face,
            rotation=(tilt, 0.0, side * math.radians(24.0)))
        for index in range(3):
            cylinder(f"Switch{suffix}{index}",
                     (side * (0.27 + 0.04 * index), 0.662, 0.415),
                     0.007, 0.03, cockpit, metal, axis=(0.0, 1.0, 0.0), vertices=10)
    box("GlareShield", (0.0, 0.71, 0.62), (0.58, 0.14, 0.03), cockpit, leather,
        rotation=(math.radians(-14.0), 0.0, 0.0))

    for i in range(8):
        x = (-1.5 + (i % 4)) * 0.100
        z = 0.515 - (i // 4) * 0.115
        cylinder(f"Gauge{i}", (x, 0.648, z), 0.045, 0.018, cockpit, metal,
                 axis=(0.0, 1.0, 0.0), vertices=18)
        cylinder(f"GaugeFace{i}", (x, 0.640, z), 0.036, 0.016, cockpit, face,
                 axis=(0.0, 1.0, 0.0), vertices=18)
    cylinder("Compass", (0.0, 0.644, 0.60), 0.025, 0.02, cockpit, dark,
             axis=(0.0, 1.0, 0.0), vertices=14)

    needle_names = ("NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
                    "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil")
    for index, name in enumerate(needle_names):
        x = (-1.5 + (index % 4)) * 0.100
        z = 0.515 - (index // 4) * 0.115
        gauge_needle(name, (x, 0.627, z), 0.038, cockpit, mats["needle"])

    # Seat, cushions, rear and head armour, harness.
    box("SeatPan", (0.0, -0.28, 0.02), (0.40, 0.38, 0.08), cockpit, leather)
    box("SeatCushion", (0.0, -0.26, 0.07), (0.34, 0.30, 0.04), cockpit, leather)
    box("SeatBack", (0.0, -0.50, 0.30), (0.40, 0.09, 0.50), cockpit, leather)
    box("BackCushion", (0.0, -0.455, 0.32), (0.32, 0.04, 0.38), cockpit, leather)
    box("SeatArmour", (0.0, -0.58, 0.32), (0.44, 0.04, 0.56), cockpit, dark)
    box("HeadArmour", (0.0, -0.60, 0.64), (0.34, 0.035, 0.24), cockpit, dark)
    box("Headrest", (0.0, -0.535, 0.60), (0.17, 0.09, 0.12), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"Harness{suffix}", (side * 0.10, -0.44, 0.35),
            (0.045, 0.028, 0.40), cockpit, harness,
            rotation=(math.radians(7.0), 0.0, 0.0))
        box(f"HarnessBuckle{suffix}", (side * 0.10, -0.405, 0.17),
            (0.065, 0.04, 0.05), cockpit, metal)
    box("LapBelt", (0.0, -0.35, 0.10), (0.32, 0.045, 0.04), cockpit, harness)

    # Control column, spade grip and pedals.
    cylinder_between("ControlColumn", (0.0, 0.38, -0.05), (0.0, 0.33, 0.25),
                     0.025, cockpit, metal)
    box("ControlBoot", (0.0, 0.38, -0.01), (0.10, 0.12, 0.07), cockpit, dark)
    box("ControlGrip", (0.0, 0.325, 0.295), (0.10, 0.10, 0.10), cockpit, dark)
    cylinder("ControlButton", (0.0, 0.31, 0.345), 0.011, 0.018, cockpit, metal,
             axis=(0.0, 0.0, 1.0), vertices=10)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"Pedal{suffix}", (side * 0.15, 0.70, -0.035), (0.14, 0.05, 0.18),
            cockpit, metal, rotation=(math.radians(18.0), 0.0, 0.0))

    # Throttle and mixture on the left wall.
    box("ThrottleBase", (-0.32, 0.42, 0.18), (0.09, 0.30, 0.07), cockpit, dark)
    cylinder_between("ThrottleLever", (-0.32, 0.44, 0.20), (-0.32, 0.36, 0.34),
                     0.018, cockpit, metal)
    box("ThrottleGrip", (-0.32, 0.345, 0.365), (0.04, 0.07, 0.04), cockpit, dark)
    box("MixtureBase", (-0.33, 0.28, 0.17), (0.06, 0.14, 0.05), cockpit, dark)
    box("MixtureGrip", (-0.33, 0.24, 0.23), (0.04, 0.055, 0.03), cockpit, dark)

    # Revi 16 B reflector sight with a sun shade.
    box("Revi16BBase", (0.0, 0.58, 0.57), (0.12, 0.12, 0.08), cockpit, dark)
    box("Revi16BArm", (0.0, 0.57, 0.615), (0.045, 0.05, 0.07), cockpit, metal)
    box("Revi16BGlass", (0.0, 0.56, 0.67), (0.15, 0.01, 0.12), cockpit,
        mats["glass"])
    box("Revi16BShade", (0.0, 0.545, 0.705), (0.17, 0.08, 0.022), cockpit, dark)

    box("MapPocket", (0.36, -0.36, 0.22), (0.018, 0.22, 0.18), cockpit, interior)


# ---------------------------------------------------------------------------
# Details
# ---------------------------------------------------------------------------


def disc_mesh(name, center, ring_points, collection, mat):
    verts = [center] + list(ring_points)
    n = len(ring_points)
    faces = [(0, i + 1, (i + 1) % n + 1) for i in range(n)]
    return mesh_object(name, verts, faces, collection, mat, smooth=False)


def build_cowl(exterior, mats):
    """Jumo 213 A-1 annular radiator: an open duct ringed around the spinner.

    No BMW 801 cooling fan. The cowl's front lip stands at s 0.34; the
    radiator matrix sits as an annulus at s 0.55 with 18 radial fins, and the
    spinner (built by build_propeller) passes through its centre.
    """
    dark = mats["dark"]
    metal = mats["metal"]
    airframe = mats["airframe"]

    matrix_y = _y(0.55)
    disc_mesh("RadiatorRecess", (0.0, matrix_y + 0.16, THRUST_Z),
              [(0.47 * math.cos(2.0 * math.pi * i / 36.0), matrix_y + 0.16,
                THRUST_Z + 0.47 * math.sin(2.0 * math.pi * i / 36.0)) for i in range(36)],
              exterior, dark)
    # Annular matrix face between the spinner shroud and the duct wall.
    inner, outer = 0.20, 0.46
    verts = []
    for radius in (inner, outer):
        for i in range(40):
            angle = 2.0 * math.pi * i / 40.0
            verts.append((radius * math.cos(angle), matrix_y,
                          THRUST_Z + radius * math.sin(angle)))
    faces = []
    for i in range(40):
        j = (i + 1) % 40
        faces.append((i, j, 40 + j, 40 + i))
    mesh_object("RadiatorMatrix", verts, faces, exterior, dark, smooth=False)
    for i in range(18):
        angle = 2.0 * math.pi * i / 18.0
        box(f"RadiatorFin{i}", (0.33 * math.cos(angle), matrix_y - 0.01,
                                THRUST_Z + 0.33 * math.sin(angle)),
            (0.26, 0.012, 0.022), exterior, metal,
            rotation=(0.0, angle + math.pi / 2.0, 0.0))

    # Cowl front lip: the duct's outer wall, standing proud of the barrel.
    lip_rings = []
    for f, radius in ((0.0, 0.470), (0.5, 0.500), (1.0, 0.505)):
        y = _y(0.30 + 0.16 * f)
        lip_rings.append([(radius * math.cos(2.0 * math.pi * k / 32.0), y,
                           THRUST_Z + radius * math.sin(2.0 * math.pi * k / 32.0))
                          for k in range(32)])
    loft("CowlLip", lip_rings, exterior, airframe, cap_start=True, cap_end=False,
         split_angle_deg=40.0)
    # Inner shroud around the spinner, closing the duct's inner wall.
    shroud = []
    for f, radius in ((0.0, 0.185), (1.0, 0.205)):
        y = _y(0.30 + 0.26 * f)
        shroud.append([(radius * math.cos(2.0 * math.pi * k / 30.0), y,
                        THRUST_Z + radius * math.sin(2.0 * math.pi * k / 30.0))
                       for k in range(30)])
    loft("SpinnerShroud", shroud, exterior, metal, cap_start=False, cap_end=False,
         split_angle_deg=40.0)


def build_details(exterior, mats):
    metal = mats["metal"]
    dark = mats["dark"]
    airframe = mats["airframe"]

    # Six exhaust stacks per side along the lower cowl (Jumo 213 A-1: one stub
    # per cylinder), angled out, down and aft.
    for side in (-1.0, 1.0):
        for i in range(6):
            y = _y(1.30 + i * 0.135)
            z = _z(-0.26)
            base = (fuselage_side_x(y, z, side, -0.02), y, z)
            cylinder_between(f"Exhaust{'+' if side > 0 else '-'}_{i}", base,
                             (base[0] + side * 0.06, y - 0.11, z - 0.05),
                             0.036, exterior, dark, vertices=12)

    # MG 131 troughs on the upper cowl (the two synchronised cowl guns).
    for side in (-1.0, 1.0):
        y0, y1 = _y(0.92), _y(1.66)
        z = FUSELAGE_TOP(y0) - 0.030
        cylinder_between(f"CowlGunTrough{side:+.0f}", (side * 0.17, y0, z),
                         (side * 0.17, y1, FUSELAGE_TOP(y1) - 0.022),
                         0.043, exterior, dark, vertices=12)
        # Barrel muzzle poking out of the cowl face.
        cylinder_between(f"CowlGunBarrel{side:+.0f}", (side * 0.17, _y(0.42), _z(0.12)),
                         (side * 0.17, _y(0.34), _z(0.12)), 0.014, exterior, metal,
                         vertices=10)

    # Supercharger intake on the starboard side of the cowl.
    rings = []
    for f, half_w, depth in ((0.0, 0.08, 0.05), (0.25, 0.12, 0.13), (0.70, 0.11, 0.12),
                             (1.0, 0.04, 0.03)):
        y = _y(1.15 + 0.55 * f)
        cx = fuselage_side_x(y, _z(-0.10), 1.0, 0.0) - 0.02
        rings.append([(cx + half_w * math.cos(2 * math.pi * k / 18), y,
                       _z(-0.10) + depth * math.sin(2 * math.pi * k / 18))
                      for k in range(18)])
    loft("SuperchargerIntake", rings, exterior, airframe, cap_start=False, cap_end=True,
         split_angle_deg=40.0)

    # Wing-root MG 151/20 fairings, upper surface (the D-9's inboard cannon).
    for side in (-1.0, 1.0):
        cx = side * 1.08
        rings = []
        for f, half_w, rise in ((0.0, 0.05, 0.004), (0.25, 0.13, 0.035),
                                (0.55, 0.15, 0.045), (0.85, 0.10, 0.028),
                                (1.0, 0.04, 0.004)):
            y = _y(2.55 + 0.72 * f)
            skin = wing_upper_z(cx, y)
            ring = superellipse(y, half_w, skin + rise, skin - 0.03, count=14,
                                exponent=2.1)
            rings.append([(x + cx, yy, zz) for x, yy, zz in ring])
        loft(f"CannonFairing{side:+.0f}", rings, exterior, airframe,
             cap_start=True, cap_end=True, split_angle_deg=40.0)
        # 20 mm muzzle ahead of the wing leading edge (the drawn barrel stub).
        le_y = WING.edges(cx)[0]
        cylinder_between(f"CannonBarrel{side:+.0f}",
                         (side * cx, le_y + 0.10, wing_lower_z(cx, le_y - 0.05) + 0.10),
                         (side * cx, le_y - 0.12, wing_lower_z(cx, le_y - 0.05) + 0.11),
                         0.020, exterior, dark, vertices=10)

    # Pitot under the port wing.
    px = -4.20
    le_y, _ = WING.edges(px)
    pz = wing_lower_z(px, le_y - 0.10) - 0.05
    cylinder_between("PitotMast", (px, le_y - 0.10, pz + 0.02),
                     (px, le_y - 0.10, pz - 0.12), 0.015, exterior, metal, vertices=8)
    cylinder_between("Pitot", (px, le_y - 0.10, pz - 0.12),
                     (px, le_y + 0.42, pz - 0.12), 0.013, exterior, metal, vertices=8)

    # Antenna mast behind the canopy.
    mast_y = _y(MAST_S)
    mast_top = FUSELAGE_TOP(mast_y) + 0.30
    cylinder_between("AntennaMast", (0.0, mast_y, FUSELAGE_TOP(mast_y) - 0.02),
                     (0.0, mast_y - 0.02, mast_top), 0.015, exterior, dark, vertices=8)

    # Fuel filler caps on the spine.
    for s, radius in ((5.55, 0.07), (6.25, 0.05)):
        y = _y(s)
        cylinder(f"FuelCap{s:.2f}", (0.0, y, FUSELAGE_TOP(y) + 0.004), radius, 0.012,
                 exterior, metal, axis=(0.0, 1.0, 0.0), vertices=16)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for s in (0.80, 1.05, 1.30, 1.55, 1.85, 2.20, 2.60, 3.00, 3.40, 3.80, 4.20,
              4.60, 5.00, 5.40, 5.80, 6.20, 6.60, 7.00, 7.40, 7.80, 8.20):
        y = _y(s)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 26.0) for i in range(26)]
        tube_from_points(f"PanelFrame{s:.2f}", points, 0.010, exterior, line, resolution=0)
        rivet_strip(f"RivetsFrame{s:.2f}", points, exterior, line)

    y_values = [_y(SPINNER_BACK_S + 0.10 + 0.18 * i) for i in range(45)
                if SPINNER_BACK_S + 0.10 + 0.18 * i < FUSELAGE_END_S - 0.1]
    for angle in (0.0, math.pi, math.pi * 1.5, math.pi * 0.25, math.pi * 1.75):
        points = [fuselage_surface_point(y, angle) for y in y_values]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.009, exterior, line,
                         resolution=0)
        rivet_strip(f"RivetsLongitude{angle:.2f}", points, exterior, line)

    for t in (-0.92, -0.72, -0.52, -0.32, -0.12, 0.12, 0.32, 0.52, 0.72, 0.92):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingRib{t:+.2f}{upper}", points, exterior, line)
    for c in (0.22, 0.52, 0.80):
        for upper in (True, False):
            points = [wing_point(-0.94 + 1.88 * i / 14.0, c, upper) for i in range(15)]
            tube_from_points(f"WingSpan{c:.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingSpan{c:.2f}{upper}", points, exterior, line)

    for t in (-0.75, -0.35, 0.35, 0.75):
        for upper in (True, False):
            points = []
            x = TAIL_SPAN_HALF * t
            le_y, te_y = tail_edges(x)
            chord = le_y - te_y
            for i in range(1, 7):
                c = i / 7.0
                dz = naca_offset(0.0, 0.4, TAIL_THICKNESS, c)[1] * chord
                points.append((x, le_y - c * chord, TAIL_Z + (dz if upper else -dz)))
            tube_from_points(f"TailRib{t:+.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)


def consolidate(exterior, cockpit):
    protected = set()
    roots = ["Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
             "ElevatorL", "ElevatorR", "Rudder", "GearMainL", "GearMainR",
             "GearTail", "Canopy", "FuselageFront", "FuselageCenter", "FuselageRear"]
    for name in roots:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            protected.update(id(part) for part in descendants(obj))
    static = [obj for obj in collection_objects(exterior)
              if obj.type == "MESH" and id(obj) not in protected]
    join_meshes("ExteriorStatic", static, exterior)

    cockpit_root = bpy.data.objects.get("CockpitInterior")
    if cockpit_root is not None:
        cockpit_meshes = [obj for obj in descendants(cockpit_root)
                          if obj.type == "MESH" and not obj.name.startswith("Needle")]
        join_meshes("CockpitStatic", cockpit_meshes, cockpit)
        cockpit_static = bpy.data.objects.get("CockpitStatic")
        if cockpit_static is not None:
            bevel = cockpit_static.modifiers.new("CockpitBevel", "BEVEL")
            bevel.width = 0.004
            bevel.segments = 2
            bevel.limit_method = "ANGLE"
            bevel.angle_limit = math.radians(40.0)


def grid_unwrap(objects, columns: int = 4) -> None:
    """Unwrap each painted mesh into its own atlas cell (playbook lessons 43/47).

    The shared multi-object `bpy.ops.uv.pack_islands` in Blender 4.5.17 packs a
    many-island mesh into a narrow strip; the 4K albedo then bakes mostly black
    (measured on the first D-9 build: 0.092 non-black fraction). A deterministic
    per-object grid gives every mesh a full cell; the bake projects by world
    position, so the layout only costs resolution.
    """
    meshes = [obj for obj in objects if obj.type == "MESH"]
    if not meshes:
        return
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.hide_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.0,
                                 area_weight=0.0, correct_aspect=True,
                                 scale_to_bounds=False)
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.select_all(action="DESELECT")
    rows = max(1, int(math.ceil(len(meshes) / float(columns))))
    margin = 0.004
    for index, obj in enumerate(meshes):
        col, row = index % columns, index // columns
        sx = 1.0 / columns
        sy = 1.0 / rows
        ox = col * sx + margin
        oy = (rows - 1 - row) * sy + margin
        uv = obj.data.uv_layers[0].data
        for item in uv:
            item.uv[0] = ox + item.uv[0] * (sx - 2.0 * margin)
            item.uv[1] = oy + item.uv[1] * (sy - 2.0 * margin)


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "fw190-d9", "model")
    source_dir = os.path.join(root, "art", "aircraft", "fw190-d9")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")

    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "fw190d_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "fw190d_camo_normal.png")
    orm_path = os.path.join(texture_dir, "fw190d_camo_orm.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))
    if not fast and not os.path.exists(paint_path):
        # First build: the material needs an image to load before the bake
        # replaces it. Generate the scheme masters and use the side master.
        import subprocess
        subprocess.run(["python3", os.path.join(root, "tools", "textures",
                                                 "gen_paint_scheme.py"),
                        "--aircraft", "fw190-d9",
                        "--out", os.path.join(root, "build", "paint", "fw190-d9")],
                       check=True)
        import shutil
        shutil.copyfile(os.path.join(root, "build", "paint", "fw190-d9",
                                     "side_starboard.png"), paint_path)
    if not fast and not os.path.exists(normal_path):
        image = bpy.data.images.new("fw190d_camo_normal", 4, 4, alpha=False)
        image.generated_color = (0.5, 0.5, 1.0, 1.0)
        image.filepath_raw = normal_path
        image.file_format = "PNG"
        image.save()
    if fast:
        airframe_mat = material("airframe", (0.42, 0.45, 0.38), 0.70, 0.03)
    else:
        airframe_mat = image_material(
            "airframe",
            paint_path,
            normal_path,
            roughness=0.62, metallic=0.04, uv_scale=1.0,
            orm_path=orm_path if os.path.exists(orm_path) else None,
        )
    mats = {
        "airframe": airframe_mat,
        "metal": material("metal", (0.44, 0.46, 0.45), 0.32, 0.72),
        "dark": material("dark", (0.040, 0.045, 0.040), 0.82, 0.10),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "glass": material("glass", (0.55, 0.64, 0.66), 0.06, 0.0, alpha=0.30,
                          double_sided=True),
        "interior": material("interior", (0.085, 0.095, 0.085), 0.85, 0.02),
        "leather": material("leather", (0.10, 0.07, 0.045), 0.90, 0.0),
        "harness": material("harness", (0.22, 0.19, 0.11), 0.92, 0.0),
        "needle": material("needle", (0.82, 0.82, 0.76), 0.45, 0.10),
        "gauge_face": material("gauge_face", (0.045, 0.055, 0.045), 0.55, 0.05),
        "panel_line": material("panel_line", (0.035, 0.040, 0.035), 0.90, 0.02),
        # RLM 70 Schwarzgrün spinner.
        "spinner": material("spinner", (0.021, 0.029, 0.021), 0.55, 0.05),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.94, -0.56, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.56, 0.94, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.52, -0.10, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.10, 0.52, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_fin(exterior, mats["airframe"])
    build_gear(exterior, mats["metal"], mats["tyre"], mats["dark"], mats["airframe"])
    build_propeller(exterior, mats["spinner"], mats["dark"])
    build_canopy(exterior, mats["glass"], mats["dark"], mats["airframe"])
    build_cockpit(cockpit, mats)
    build_cowl(exterior, mats)
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)

    cockpit_root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    for obj in collection_objects(cockpit):
        if obj is not cockpit_root:
            parent_keep(obj, cockpit_root)
    empty("DamageSmokeAnchor", (0.0, _y(1.35), _z(0.10)), exterior)

    consolidate(exterior, cockpit)

    if os.environ.get("AIRCRAFT_FAST"):
        # Shape iteration only (blueprint_score): skip the atlas and the bakes.
        glb_path = os.path.join(model_dir, "fw190-d9_lod0.glb")
        export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
        print(f"Wrote {glb_path} (fast, unbaked)")
        return

    # One shared atlas for every textured airframe mesh, then the bakes: panel
    # lines -> normal map, ambient occlusion, and the projected paint scheme
    # (RLM 74/75/76 and the Balkenkreuz, art/aircraft/fw190-d9/scheme.json).
    detail = split_detail(bpy.data.objects.get("ExteriorStatic"))
    painted = [obj for obj in textured_objects(collection_objects(exterior))
               if obj is not detail]
    grid_unwrap(painted)
    others = [obj for obj in collection_objects(exterior) + collection_objects(cockpit)
              if obj.type == "MESH" and obj not in painted and obj is not detail]
    uv_unwrap_all(others)
    bake_atlas_normal(painted, detail, os.path.join(texture_dir, "fw190d_camo_normal.png"),
                      size=4096)
    ao_path = os.path.join(texture_dir, "fw190d_camo_ao.png")
    bake_atlas_ao(painted, ao_path)
    attach_occlusion(mats["airframe"], ao_path)
    bake_paint(painted, "fw190-d9", paint_path, size=4096)
    weather(paint_path)
    albedo = bpy.data.images.get(os.path.basename(paint_path))
    if albedo is not None:
        albedo.reload()
        albedo.pack()

    scene = bpy.context.scene
    scene["aircraft_id"] = "fw190-d9"
    scene["display_name"] = "Focke-Wulf Fw 190 D-9"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = ("D-9, Jumo 213 A-1 with annular radiator and long "
                              "pointed spinner, 3.5 m VS 111 propeller, Ta 152-type "
                              "enlarged fin/rudder, late blown Erla hood, 2 x MG 131 "
                              "cowl + 2 x MG 151/20 wing-root, Revi 16 B sight")

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "fw190-d9.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, "fw190-d9_lod0.glb")
    export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
