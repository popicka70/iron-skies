"""Focke-Wulf Fw 190 A-8 (BMW 801 D-2, bubble canopy, wide-track gear).

Run:

    blender --background --threads 6 --python tools/blender/build_fw190.py

Outputs:

    game/assets/aircraft/fw190-a8/model/fw190-a8_lod0.glb
    art/aircraft/fw190-a8/fw190-a8.blend

The outlines come from `art/aircraft/fw190-a8/profiles.json`, digitised from the
public-domain US War Department FM 30-30 recognition card (April 1943, F.W.190A-3)
by `tools/blueprint_clean.py` + `tools/blueprint_extract.py`. The A-5 onward added
0.15 m to the forward fuselage, so the profiles are stretched ahead of the wing to
the A-8's 9.00 m. Paint is data in `art/aircraft/fw190-a8/scheme.json`. Check the
shape with `tools/blueprint_score.py --aircraft fw190-a8`. For shape iteration,
`AIRCRAFT_FAST=1` skips the atlas and the bakes (seconds instead of minutes).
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

SPAN = 10.51
SPAN_HALF = SPAN / 2.0
LENGTH = 9.00

# The drawing fixes the outlines; the frame needs the spinner tip Y and the
# thrust-line Z. With these the bubble canopy top sits ~0.25 m above the fixed
# cockpit eye point (0, +0.05, 0.72; Main.cs), the eye is at the canopy centre,
# and the wheels stay on the sim gear contacts (aircraft.json).
SPINNER_TIP_Y = 3.85
THRUST_Z = 0.0
BP = Blueprint("fw190-a8", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a height measured from the thrust line in the drawing."""
    return THRUST_Z + rel


# Drawing stations (metres aft of the spinner tip).
SPINNER_BACK_S = 0.55
PROP_S = 0.42
WINDSCREEN_S = 3.10
CANOPY_REAR_S = 4.50
MAST_S = 4.95
FIN_LE_S = 6.95
RUDDER_HINGE_S = 8.55
FUSELAGE_END_S = 8.62
# The canopy lower rail runs just above the cockpit sill.
SILL_Z = _z(0.62)

# The drawing's canopy silhouette is replaced by the spine (cockpit opening)
# between the windscreen and the rear fairing; the bubble is built separately.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(2.90), _y(4.60)), (_y(FIN_LE_S - 0.05), _y(9.2))],
    anchors=[(_y(2.85), _z(0.70)), (_y(3.05), SILL_Z), (_y(4.42), SILL_Z),
             (_y(4.62), _z(0.70)), (_y(5.40), _z(0.66)), (_y(6.50), _z(0.56)),
             (_y(FUSELAGE_END_S), _z(0.34))],
    radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(1.45), _y(4.55)), (_y(6.85), _y(9.2))],
    anchors=[(_y(1.35), _z(-0.60)), (_y(2.00), _z(-0.56)), (_y(3.00), _z(-0.53)),
             (_y(4.00), _z(-0.49)), (_y(5.00), _z(-0.42)), (_y(6.00), _z(-0.345)),
             (_y(6.85), _z(-0.26)), (_y(FUSELAGE_END_S), _z(0.10))],
    radius=2)
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(1.55), _y(4.45)), (_y(7.05), _y(8.55))],
    anchors=[(_y(1.50), 0.68), (_y(2.00), 0.64), (_y(3.00), 0.52),
             (_y(4.00), 0.44), (_y(4.50), 0.40), (_y(5.00), 0.377),
             (_y(6.00), 0.298), (_y(7.00), 0.20), (_y(FUSELAGE_END_S), 0.05)],
    radius=2)
CANOPY_TOP = BP.top_curve(windows=[(_y(4.40), _y(4.62))], radius=1)

FUSELAGE_SEGMENTS = 30

# Low wing with 5 degrees dihedral (published; the recognition-card front view is
# drawn almost flat, so the front IoU is reported, not used to bend the model).
WING_ROOT_Z = _z(-0.42)
WING_DIHEDRAL = math.radians(5.0)
WING_ROOT_THICKNESS = 0.15
WING_TIP_THICKNESS = 0.11
WING_CAMBER = 0.02
WING_ROOT_X = 0.55
WING = Planform(BP.planform(y_min=_y(4.25), y_max=_y(1.50), x_min=WING_ROOT_X),
                WING_ROOT_X, SPAN_HALF)

# Tailplane: low on the fin, rectangular planform with rounded tips.
TAIL_Z = _z(0.38)
TAIL_THICKNESS = 0.09
_TAIL_STATIONS = BP.planform(y_min=_y(8.75), y_max=_y(7.10), x_min=0.08)
TAIL = Planform(_TAIL_STATIONS, 0.08, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x

PROP_Y = _y(PROP_S)
PROP_RADIUS = 1.65

# Main gear contacts (aircraft.json: x forward +0.55, y +-1.75, z down 1.55).
MAIN_GEAR_Y = 0.55
MAIN_GEAR_X = 1.75
MAIN_WHEEL_Z = -1.55 + 0.36
TAIL_GEAR_Y = -4.55
TAIL_WHEEL_Z = -0.45 + 0.15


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
            if s_te > RUDDER_HINGE_S + 0.05:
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
    # Wide-track gear, hinged under the wing root, splayed outboard. The A-8
    # retracts inboard; the model shows the down position.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        top = (side * 0.72, MAIN_GEAR_Y, wing_lower_z(side * 0.72, MAIN_GEAR_Y) + 0.03)
        pivot = empty(f"GearMain{suffix}", top, exterior)
        wheel_c = (side * MAIN_GEAR_X, MAIN_GEAR_Y, MAIN_WHEEL_Z)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top,
                             (side * 1.42, MAIN_GEAR_Y, -0.78), 0.052, exterior, metal),
            cylinder_between(f"GearOleo{suffix}", (side * 1.40, MAIN_GEAR_Y, -0.73),
                             (side * 1.70, MAIN_GEAR_Y, -1.13), 0.036, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (side * 1.64, MAIN_GEAR_Y, MAIN_WHEEL_Z),
                             (side * 1.88, MAIN_GEAR_Y, MAIN_WHEEL_Z), 0.030,
                             exterior, metal),
            cylinder(f"GearWheel{suffix}", wheel_c, 0.36, 0.20, exterior, tyre,
                     axis=(1.0, 0.0, 0.0), vertices=26),
            cylinder(f"GearHub{suffix}", (side * MAIN_GEAR_X, MAIN_GEAR_Y, MAIN_WHEEL_Z),
                     0.17, 0.206, exterior, metal, axis=(1.0, 0.0, 0.0), vertices=20),
            # Inboard gear door, raked behind the leg and painted like the
            # underside (a bare-metal slab caught the sky and read as a blue flag).
            box(f"GearDoor{suffix}", (side * 1.16, MAIN_GEAR_Y, -0.60),
                (0.022, 0.30, 0.55), exterior, airframe,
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


def build_propeller(exterior, metal, dark):
    spinner_width = BP.half_width_curve(radius=1)
    rings = []
    for i in range(9):
        f = i / 8.0
        sta = SPINNER_BACK_S * (1.0 - f) ** 1.1 + 0.004
        y = _y(sta)
        radius = max(0.008, spinner_width(y)) if i < 8 else 0.008
        rings.append([(radius * math.cos(2.0 * math.pi * k / 30.0), y,
                       THRUST_Z + radius * math.sin(2.0 * math.pi * k / 30.0))
                      for k in range(30)])
    loft("Spinner", rings, exterior, metal, cap_start=True, cap_end=True,
         split_angle_deg=45.0)

    prop = empty("Propeller", (0.0, PROP_Y, THRUST_Z), exterior)
    all_verts = []
    all_faces = []
    # VDM 9-12078 three-blade paddle propeller.
    for blade in range(3):
        angle = 2.0 * math.pi * blade / 3.0
        ca, sa = math.cos(angle), math.sin(angle)
        stations = [0.26, 0.48, 0.78, 1.08, 1.32, 1.52, 1.65]
        chords = [0.24, 0.34, 0.38, 0.37, 0.32, 0.23, 0.11]
        ring_indices = []
        for r, chord in zip(stations, chords):
            pitch = math.radians(48.0 - 26.0 * (r - 0.26) / 1.39)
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
CANOPY_WIDTH = [(3.10, 0.17), (3.24, 0.25), (3.40, 0.30), (3.70, 0.335),
                (4.00, 0.34), (4.20, 0.325), (4.35, 0.29), (4.45, 0.22),
                (4.55, 0.10)]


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
    """BMW 801 cowl mouth: cooling fan, annular oil cooler and front lip."""
    dark = mats["dark"]
    metal = mats["metal"]
    airframe = mats["airframe"]

    fan_y = _y(0.78)
    # Dark recess behind the fan.
    disc_mesh("CowlRecess", (0.0, fan_y + 0.10, THRUST_Z),
              [(0.50 * math.cos(2.0 * math.pi * i / 36.0), fan_y + 0.10,
                THRUST_Z + 0.50 * math.sin(2.0 * math.pi * i / 36.0)) for i in range(36)],
              exterior, dark)
    # Annular oil cooler ring around the fan hub.
    ring_in, ring_out = 0.24, 0.51
    verts = []
    for radius in (ring_in, ring_out):
        for i in range(40):
            angle = 2.0 * math.pi * i / 40.0
            verts.append((radius * math.cos(angle), fan_y + 0.06,
                          THRUST_Z + radius * math.sin(angle)))
    faces = []
    for i in range(40):
        j = (i + 1) % 40
        faces.append((i, j, 40 + j, 40 + i))
    mesh_object("OilCoolerRing", verts, faces, exterior, metal, smooth=False)
    # Twelve fan blades (six full-width boxes seen through the mouth).
    for i in range(6):
        angle = math.pi * i / 6.0
        box(f"CoolingFanBlade{i}", (0.0, fan_y, THRUST_Z), (0.94, 0.018, 0.075),
            exterior, dark, rotation=(0.0, angle, 0.0))
    cylinder("CoolingFanHub", (0.0, fan_y - 0.02, THRUST_Z), 0.16, 0.10, exterior,
             metal, axis=(0.0, 1.0, 0.0), vertices=20)

    # Cowl front lip: a short ring standing proud of the expanding nose.
    lip_rings = []
    for f, radius in ((0.0, 0.535), (0.5, 0.585), (1.0, 0.605)):
        y = _y(0.56 + 0.20 * f)
        lip_rings.append([(radius * math.cos(2.0 * math.pi * k / 32.0), y,
                           THRUST_Z + radius * math.sin(2.0 * math.pi * k / 32.0))
                          for k in range(32)])
    loft("CowlLip", lip_rings, exterior, airframe, cap_start=True, cap_end=False,
         split_angle_deg=40.0)


def build_details(exterior, mats):
    metal = mats["metal"]
    dark = mats["dark"]
    airframe = mats["airframe"]

    # Three exhaust stacks per side on the BMW 801, angled out, down and aft.
    for side in (-1.0, 1.0):
        for i in range(3):
            y = _y(1.08 + i * 0.26)
            z = _z(-0.08)
            base = (fuselage_side_x(y, z, side, -0.02), y, z)
            cylinder_between(f"Exhaust{'+' if side > 0 else '-'}_{i}", base,
                             (base[0] + side * 0.07, y - 0.13, z - 0.06),
                             0.040, exterior, dark, vertices=12)

    # MG 131 troughs on the upper cowl (the two synchronised cowl guns).
    for side in (-1.0, 1.0):
        y0, y1 = _y(0.88), _y(1.58)
        z = FUSELAGE_TOP(y0) + 0.01
        cylinder_between(f"CowlGunTrough{side:+.0f}", (side * 0.19, y0, z),
                         (side * 0.19, y1, FUSELAGE_TOP(y1) + 0.02),
                         0.045, exterior, dark, vertices=12)

    # Supercharger intake on the starboard side of the cowl.
    rings = []
    for f, half_w, depth in ((0.0, 0.08, 0.05), (0.25, 0.12, 0.13), (0.70, 0.11, 0.12),
                             (1.0, 0.04, 0.03)):
        y = _y(1.24 + 0.55 * f)
        cx = fuselage_side_x(y, _z(-0.02), 1.0, 0.0) - 0.02
        rings.append([(cx + half_w * math.cos(2 * math.pi * k / 18), y,
                       _z(-0.02) + depth * math.sin(2 * math.pi * k / 18))
                      for k in range(18)])
    loft("SuperchargerIntake", rings, exterior, airframe, cap_start=False, cap_end=True,
         split_angle_deg=40.0)

    # Wing-root MG 151/20 fairings, upper surface.
    for side in (-1.0, 1.0):
        cx = side * 1.18
        rings = []
        for f, half_w, rise in ((0.0, 0.05, 0.004), (0.25, 0.13, 0.035),
                                (0.55, 0.15, 0.045), (0.85, 0.10, 0.028),
                                (1.0, 0.04, 0.004)):
            y = _y(2.10 + 0.75 * f)
            skin = wing_upper_z(cx, y)
            ring = superellipse(y, half_w, skin + rise, skin - 0.03, count=14,
                                exponent=2.1)
            rings.append([(x + cx, yy, zz) for x, yy, zz in ring])
        loft(f"CannonFairing{side:+.0f}", rings, exterior, airframe,
             cap_start=True, cap_end=True, split_angle_deg=40.0)

    # ETC 501 centreline bomb rack under the belly (A-8 standard).
    rack_y = _y(3.55)
    belly = FUSELAGE_BOTTOM(rack_y)
    box("Ect501Pylon", (0.0, rack_y, belly - 0.11), (0.14, 0.72, 0.20),
        exterior, dark, rotation=(math.radians(-4.0), 0.0, 0.0))
    for side in (-1.0, 1.0):
        box(f"Ect501Crutch{side:+.0f}", (side * 0.26, rack_y, belly - 0.20),
            (0.42, 0.055, 0.055), exterior, metal)
    box("Ect501SwayBrace", (0.0, rack_y - 0.22, belly - 0.20), (0.10, 0.10, 0.10),
        exterior, metal)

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

    # Fuel filler cap and a couple of access hatches on the spine.
    for s, radius in ((5.20, 0.07), (5.90, 0.05)):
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


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "fw190-a8", "model")
    source_dir = os.path.join(root, "art", "aircraft", "fw190-a8")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")

    texture_dir = os.path.join(model_dir, "textures")
    paint_path = os.path.join(texture_dir, "fw190_paint_albedo.png")
    if not os.path.exists(paint_path):
        # First build: the material needs an image to load before the bake
        # replaces it.
        import shutil
        shutil.copyfile(os.path.join(texture_dir, "fw190_camo_albedo.png"), paint_path)
    mats = {
        "airframe": image_material(
            "airframe",
            paint_path,
            os.path.join(texture_dir, "fw190_camo_normal.png"),
            roughness=0.58, metallic=0.05, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "fw190_camo_orm.png"),
        ),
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
        glb_path = os.path.join(model_dir, "fw190-a8_lod0.glb")
        export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
        print(f"Wrote {glb_path} (fast, unbaked)")
        return

    # One shared atlas for every textured airframe mesh, then the bakes: panel
    # lines -> normal map, ambient occlusion, and the projected paint scheme
    # (RLM 74/75/76 and the Balkenkreuz, art/aircraft/fw190-a8/scheme.json).
    detail = split_detail(bpy.data.objects.get("ExteriorStatic"))
    painted = [obj for obj in textured_objects(collection_objects(exterior))
               if obj is not detail]
    atlas_unwrap(painted)
    others = [obj for obj in collection_objects(exterior) + collection_objects(cockpit)
              if obj.type == "MESH" and obj not in painted and obj is not detail]
    uv_unwrap_all(others)
    bake_atlas_normal(painted, detail, os.path.join(texture_dir, "fw190_camo_normal.png"),
                      size=4096)
    ao_path = os.path.join(texture_dir, "fw190_camo_ao.png")
    bake_atlas_ao(painted, ao_path)
    attach_occlusion(mats["airframe"], ao_path)
    bake_paint(painted, "fw190-a8", paint_path, size=4096)
    weather(paint_path)
    albedo = bpy.data.images.get(os.path.basename(paint_path))
    if albedo is not None:
        albedo.reload()
        albedo.pack()

    scene = bpy.context.scene
    scene["aircraft_id"] = "fw190-a8"
    scene["display_name"] = "Focke-Wulf Fw 190 A-8"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = ("A-8, BMW 801 D-2 radial with cooling fan and annular oil "
                              "cooler, bubble canopy with head armour, wide-track gear, "
                              "ETC 501 centreline rack, Revi 16 B sight")

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "fw190-a8.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, "fw190-a8_lod0.glb")
    export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
