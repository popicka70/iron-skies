"""Messerschmitt Bf 109 K-4 (Erla canopy, MG 131 Beulen), lofted from a 3-view.

Run:

    blender --background --python tools/blender/build_bf109.py

Outputs:

    game/assets/aircraft/bf109-k4/model/bf109-k4_lod0.glb
    art/aircraft/bf109-k4/bf109-k4.blend

The outlines come from `art/aircraft/bf109-k4/profiles.json`, digitised from the
B. Huber K-4 3-view by
`tools/blueprint_clean.py` + `tools/blueprint_extract.py`; the paint comes from
`art/aircraft/bf109-k4/scheme.json`. Check the shape with
`tools/blueprint_score.py --aircraft bf109-k4`. For shape iteration,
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

SPAN = 9.92
SPAN_HALF = SPAN / 2.0
LENGTH = 9.02

# The drawing fixes the outlines; the frame needs the spinner tip Y and the
# thrust-line Z. With these the Erla hood top sits 0.19 m above the fixed cockpit
# eye point (0, +0.05, 0.72; Main.cs), the drawing's tail wheel lands on the sim
# contact at y = -4.4 and its main-wheel bottom is within 0.1 m of the contact
# height (aircraft.json). The drawing puts the main wheels 0.6 m further forward
# than the sim contacts; the visual wheels stay on the contacts.
SPINNER_TIP_Y = 3.55
THRUST_Z = 0.22
BP = Blueprint("bf109-k4", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a height measured from the thrust line in the drawing."""
    return THRUST_Z + rel


# Drawing stations (metres aft of the spinner tip).
SPINNER_BACK_S = 0.55
PROP_S = 0.35
WINDSCREEN_S = 2.80
CANOPY_REAR_S = 4.02
MAST_S = 5.02
FIN_LE_S = 7.50
RUDDER_HINGE_S = 8.30
FUSELAGE_END_S = 8.42
# Cockpit sill: the hood's side frames sit 0.41 m above the thrust line, below
# the cowl top line; the hood stands 0.44 m above it.
SILL_Z = _z(0.265)

FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(2.72), _y(4.10)), (_y(FIN_LE_S - 0.05), _y(9.2))],
    anchors=[(_y(2.70), _z(0.09)), (_y(2.80), _z(0.25)), (_y(3.05), SILL_Z),
             (_y(4.00), SILL_Z), (_y(4.25), _z(0.32)), (_y(4.45), _z(0.31)),
             (_y(5.50), _z(0.26)), (_y(6.50), _z(0.20)), (_y(7.20), _z(0.16)),
             (_y(FIN_LE_S), _z(0.20)), (_y(FUSELAGE_END_S), _z(0.30))],
    radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(2.00), _y(4.55)), (_y(8.20), _y(9.2))],
    anchors=[(_y(FUSELAGE_END_S), _z(-0.30))], radius=2)
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(1.80), _y(4.60)), (_y(7.40), _y(9.2))],
    anchors=[(_y(3.30), 0.40), (_y(4.20), 0.42), (_y(FUSELAGE_END_S), 0.05)], radius=2)
CANOPY_TOP = BP.top_curve(windows=[(_y(4.00), _y(4.30))], radius=1)

FUSELAGE_SEGMENTS = 28

WING_ROOT_Z = _z(-0.22)
WING_DIHEDRAL = math.radians(6.5)
WING_ROOT_THICKNESS = 0.14
WING_TIP_THICKNESS = 0.11
WING_CAMBER = 0.02
WING_ROOT_X = 0.45
WING = Planform(BP.planform(y_min=-0.75, y_max=1.75, x_min=WING_ROOT_X), WING_ROOT_X,
                SPAN_HALF)

TAIL_Z = _z(0.716)
TAIL_THICKNESS = 0.085
_TAIL_STATIONS = BP.planform(y_min=_y(8.70), y_max=_y(7.50), x_min=0.22)
TAIL = Planform(_TAIL_STATIONS, 0.22, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x

PROP_Y = _y(PROP_S)
PROP_RADIUS = 1.50


# ---------------------------------------------------------------------------
# Fuselage
# ---------------------------------------------------------------------------


def upper_exponent(y: float) -> float:
    """Round crown, except under the hood where the sides run up to a flat sill."""
    s = BP.s(y)
    inside = min(s - (WINDSCREEN_S + 0.08), (CANOPY_REAR_S - 0.08) - s)
    f = max(0.0, min(1.0, inside / 0.20))
    return 2.1 + f * (4.5 - 2.1)


def fuselage_station_at(y: float):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    # The DB 605 cowl is broadest at the cylinder banks just above the thrust
    # line; aft of the cockpit the breadth settles to mid-depth.
    blend = min(1.0, max(0.0, (BP.s(y) - 2.5) / 2.5))
    breadth = _z(0.05) + blend * (0.5 * (top + bottom) - _z(0.05))
    breadth = min(max(breadth, bottom + 0.2 * (top - bottom)), bottom + 0.8 * (top - bottom))
    return width, top, bottom, breadth


def section_ring(y: float, segments: int = FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(y, width, top, bottom, count=segments,
                       breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
                       n_upper=upper_exponent(y), n_lower=2.25)


def fuselage_ys(y_start: float, y_end: float, step: float = 0.16) -> list[float]:
    count = max(2, int(math.ceil(abs(y_start - y_end) / step)) + 1)
    return [y_start + (y_end - y_start) * i / (count - 1) for i in range(count)]


def build_fuselage(exterior, mat):
    front_y = _y(SPINNER_BACK_S)
    end_y = _y(FUSELAGE_END_S)
    loft("FuselageFront", [section_ring(y) for y in fuselage_ys(front_y, 1.20)],
         exterior, mat, cap_start=True, cap_end=False, split_angle_deg=32.0)
    loft("FuselageCenter", [section_ring(y) for y in fuselage_ys(1.20, -0.70)],
         exterior, mat, cap_start=False, cap_end=False, split_angle_deg=32.0)
    loft("FuselageRear", [section_ring(y) for y in fuselage_ys(-0.70, end_y)],
         exterior, mat, cap_start=False, cap_end=True, split_angle_deg=32.0)


def fuselage_surface_point(y, angle, offset=1.003):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, s = math.cos(angle), math.sin(angle)
    n = upper_exponent(y) if s >= 0.0 else 2.25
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
        n, radius = 2.25, max(1e-6, mid - z_bottom)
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
    if a > 0.985:
        # Close the rounded G-series tip onto its mid-chord point.
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.015)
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
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 20)]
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
    # Strut-braced tailplane high on the fin, rounded tips from the drawing.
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

    # Struts from the lower tail cone to the tailplane underside.
    strut_y = _y(7.95)
    for side in (-1.0, 1.0):
        root = (fuselage_side_x(strut_y, FUSELAGE_BOTTOM(strut_y) + 0.10, side, 0.0),
                strut_y, FUSELAGE_BOTTOM(strut_y) + 0.10)
        cylinder_between(f"TailStrut{side:+.0f}", root,
                         (side * 0.62, strut_y - 0.10, TAIL_Z - 0.03),
                         0.022, exterior, mat, vertices=10)


def build_fin(exterior, mat):
    """Fin and rudder as one airfoil sharing the hinge line.

    Each height takes the drawing's lengthwise run through the tail: its trailing
    end is the rudder outline; where the run is the tail cone the fin leading
    edge is buried in the fuselage.
    """
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = FUSELAGE_BOTTOM(hinge_y) + 0.14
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
        le = _y(s_le) if s_le > FIN_LE_S - 0.2 else hinge_y + 0.45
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
        thickness = 0.12 if z < 1.0 else 0.12 - 0.05 * (z - 1.0) / max(top_z - 1.0, 1e-6)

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


def empty(name, location, collection):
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


def build_gear(exterior, metal, tyre, dark):
    # Narrow-track legs hinged under the wing root, splayed outward; wheels on
    # the sim contacts (aircraft.json: 0.9 fwd, +-1.2, 1.5 down).
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        top = (side * 0.55, 1.30, wing_lower_z(side * 0.55, 1.30) + 0.03)
        pivot = empty(f"GearMain{suffix}", top, exterior)
        wheel_c = (side * 1.22, 1.00, -1.16)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top,
                             (side * 1.05, 1.03, -0.80), 0.050, exterior, metal),
            cylinder_between(f"GearOleo{suffix}", (side * 1.03, 1.03, -0.76),
                             (side * 1.15, 1.00, -1.12), 0.034, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (side * 1.09, 1.00, -1.16),
                             (side * 1.32, 1.00, -1.16), 0.030, exterior, metal),
            cylinder(f"GearWheel{suffix}", wheel_c, 0.34, 0.18, exterior, tyre,
                     axis=(1.0, 0.0, 0.0), vertices=26),
            cylinder(f"GearHub{suffix}", (side * 1.225, 1.00, -1.16), 0.175, 0.186,
                     exterior, metal, axis=(1.0, 0.0, 0.0), vertices=20),
            # K-4: large main wheel with a full fairing/door over the leg.
            box(f"GearDoor{suffix}", (side * 0.84, 1.06, -0.62), (0.025, 0.24, 0.48),
                exterior, metal, rotation=(0.0, -side * 0.55, 0.0)),
            box(f"GearDoorFairing{suffix}", (side * 0.90, 1.12, -0.42), (0.045, 0.30, 0.22),
                exterior, metal, rotation=(0.0, -side * 0.55, 0.0)),
        ]
        for part in parts:
            parent_keep(part, pivot)

    # K-4: retractable, longer tail wheel. The contact is at z = -0.35 in
    # aircraft.json; the drawn level-attitude wheel sits a little lower.
    tail_y = -4.00
    tail_top = FUSELAGE_BOTTOM(tail_y + 0.05) + 0.05
    tail_pivot = empty("GearTail", (0.0, tail_y + 0.05, tail_top), exterior)
    tail_parts = [cylinder_between("GearTailLeg", (0.0, tail_y + 0.05, tail_top),
                                   (0.0, tail_y - 0.04, -0.22), 0.030, exterior, metal)]
    for side in (-1.0, 1.0):
        tail_parts.append(cylinder_between(
            f"GearTailFork{side:+.0f}", (side * 0.05, tail_y - 0.01, -0.14),
            (side * 0.05, tail_y - 0.06, -0.22), 0.011, exterior, metal, vertices=10))
    tail_parts.append(cylinder("GearTailWheel", (0.0, tail_y - 0.06, -0.21), 0.12, 0.07,
                               exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=18))
    for part in tail_parts:
        parent_keep(part, tail_pivot)


def build_propeller(exterior, metal, dark):
    spinner_width = BP.half_width_curve(radius=1)
    rings = []
    for i in range(9):
        f = i / 8.0
        sta = SPINNER_BACK_S * (1.0 - f) ** 1.1 + 0.004
        y = _y(sta)
        radius = max(0.006, spinner_width(y)) if i < 8 else 0.006
        rings.append([(radius * math.cos(2.0 * math.pi * k / 28.0), y,
                       THRUST_Z + radius * math.sin(2.0 * math.pi * k / 28.0))
                      for k in range(28)])
    loft("Spinner", rings, exterior, metal, cap_start=True, cap_end=True,
         split_angle_deg=45.0)

    prop = empty("Propeller", (0.0, PROP_Y, THRUST_Z), exterior)
    all_verts = []
    all_faces = []
    for blade in range(3):
        angle = 2.0 * math.pi * blade / 3.0
        ca, sa = math.cos(angle), math.sin(angle)
        # VDM 9-12087: broad paddle blade, tapering only near the tip.
        stations = [0.24, 0.45, 0.75, 1.05, 1.28, 1.42, 1.50]
        chords = [0.22, 0.30, 0.33, 0.32, 0.28, 0.21, 0.10]
        ring_indices = []
        for r, chord in zip(stations, chords):
            pitch = math.radians(46.0 - 26.0 * (r - 0.24) / 1.26)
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
    root = cylinder("PropellerRoot", (0.0, PROP_Y, THRUST_Z), 0.15, 0.18, exterior, dark,
                    axis=(0.0, 1.0, 0.0), vertices=20)
    parent_keep(root, prop)
    # MK 108 Motorkanone muzzle, flush with the spinner tip (the drawing's
    # small nose cap). It does not extend the 9.02 m envelope.
    muzzle = cylinder("Mk108Muzzle", (0.0, _y(0.0) - 0.035, THRUST_Z), 0.042, 0.10,
                      exterior, metal, axis=(0.0, 1.0, 0.0), vertices=16)
    parent_keep(muzzle, prop)


def _resample_polyline(points, count):
    """Resample an open (x, z) polyline to *count* points by arc length."""
    lengths = [0.0]
    for a, b in zip(points, points[1:]):
        lengths.append(lengths[-1] + math.dist(a, b))
    total = lengths[-1]
    out = []
    j = 0
    for i in range(count):
        target = total * i / (count - 1)
        while j + 1 < len(lengths) - 1 and lengths[j + 1] < target:
            j += 1
        span = lengths[j + 1] - lengths[j]
        t = 0.0 if span < 1e-9 else (target - lengths[j]) / span
        out.append(tuple(a + (b - a) * t for a, b in zip(points[j], points[j + 1])))
    return out


def _canopy_half(width, top, base):
    """Starboard half of the Erla section, sill to roof centre, as (x, z)."""
    height = max(top - base, 1e-4)
    roof_x = 0.70 * width
    crown = min(0.018, 0.06 * height)
    corner = min(0.035, 0.10 * height, 0.16 * width)
    edge_z = top - crown
    # Flat side panel from the sill up to the rounded roof corner.
    corner_start = (roof_x + (width - roof_x) * corner / height, edge_z - corner)
    corner_end = (roof_x - 0.55 * corner, edge_z)
    points = [(width, base), corner_start]
    for t in (0.5, 1.0):
        x = ((1 - t) ** 2 * corner_start[0] + 2 * (1 - t) * t * roof_x
             + t * t * corner_end[0])
        z = ((1 - t) ** 2 * corner_start[1] + 2 * (1 - t) * t * edge_z
             + t * t * corner_end[1])
        points.append((x, z))
    # Gently crowned roof panel.
    for t in (0.34, 0.67, 1.0):
        x = (1 - t) ** 2 * corner_end[0] + 2 * (1 - t) * t * 0.45 * corner_end[0]
        z = ((1 - t) ** 2 * corner_end[1] + 2 * (1 - t) * t * top
             + t * t * top)
        points.append((x, z))
    return points


def canopy_ring(y, width, top, base, count=19, exponent=3.0):
    """Erla-Haube section: flat side panels, a crowned roof and small corners.

    `exponent` is kept for the old call signature; the Erla hood is a panelled
    shell, not the earlier superellipse dome. Every caller passes an odd
    `count`, so the roof centre is a sampled point and the ring stays symmetric.
    """
    half = _canopy_half(width, top, base)
    n = (count + 1) // 2
    starboard = _resample_polyline(half, n)
    port = [(-x, z) for x, z in reversed(starboard[:-1])]
    return [(x, y, z) for x, z in starboard + port]


def canopy_profile(y):
    s = BP.s(y)
    top = max(CANOPY_TOP(y), FUSELAGE_TOP(y) + 0.02)
    # Windscreen narrows to its armoured front panel; hood near the full width.
    f = max(0.0, min(1.0, (s - WINDSCREEN_S) / 0.35))
    width = 0.24 + 0.12 * math.sin(0.5 * math.pi * f)
    rear = max(0.0, (s - (CANOPY_REAR_S - 0.30)) / 0.30)
    width -= 0.10 * min(1.0, rear)
    return width, top


def canopy_ring_z(y, x, count=41):
    """Z of the exterior canopy ring at a given x (a glazing/frame edge)."""
    width, top = canopy_profile(y)
    base = min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03
    return min(canopy_ring(y, width, top, base, count=count),
               key=lambda p: abs(p[0] - x))[2]


def build_canopy(exterior, glass, frame, airframe):
    count = 19
    ys = [_y(WINDSCREEN_S + (CANOPY_REAR_S - WINDSCREEN_S) * i / 13.0) for i in range(14)]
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
        exterior, glass, smooth=True, split_angle_deg=28.0,
    )
    # Erla hood: the heavy armoured-windscreen frame (foot and top bow), the
    # sliding hood's rear bow and the lower sill rails. The hood between the
    # bows is a clear panelled shell with no intermediate hoops; the earlier
    # five-bar birdcage was the G-6 hood, not this fit.
    for name, s, radius in (("Foot", WINDSCREEN_S + 0.02, 0.020),
                            ("Windscreen", WINDSCREEN_S + 0.32, 0.024),
                            ("Rear", CANOPY_REAR_S - 0.01, 0.020)):
        y = _y(s)
        width, top = canopy_profile(y)
        tube_from_points(f"CanopyFrame{name}",
                         canopy_ring(y, width + 0.004, top + 0.004,
                                     base=min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03, count=13),
                         radius, exterior, frame)
    for side in (-1.0, 1.0):
        points = [(side * canopy_profile(y)[0], y, min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.02)
                  for y in ys]
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", points, 0.017,
                         exterior, frame)
    join_meshes("CanopyFrameLegacy", [obj for obj in exterior.objects
                                    if obj.name.startswith(("CanopyFrame", "CanopyRail"))], exterior)

    # K-4 armoured windscreen: a sloped front pane from the windscreen foot to
    # the hood front bow. The exterior loft's first ring is vertical, which
    # leaves the drawing's raked windscreen as a triangular gap in side view.
    # The pane matches the cockpit ArmourPane width (0.28 m) and its lower edge
    # sits on the coaming, not on the high side panel.
    y0, y1 = _y(WINDSCREEN_S), _y(WINDSCREEN_S + 0.24)
    z0 = min(FUSELAGE_TOP(y0), SILL_Z + 0.02) + 0.02
    z1 = canopy_ring_z(y1, 0.116) - 0.002
    w0, w1 = 0.142, 0.116
    mesh_object("WindscreenArmour",
                [(-w0, y0, z0), (w0, y0, z0), (w1, y1, z1), (-w1, y1, z1)],
                [(0, 1, 2), (0, 2, 3)], exterior, glass, smooth=False, split_angle_deg=60.0)
    # Metal rear fairing behind the sliding hood. It starts at the hood's rear
    # bow at full canopy height and slopes to the spine; the earlier low headrest
    # hump left the drawing's rear canopy slope empty (a red triangle at s 4.1).
    rings = []
    for s, half_w, top in ((CANOPY_REAR_S, 0.20, canopy_profile(_y(CANOPY_REAR_S))[1]),
                           (CANOPY_REAR_S + 0.075, 0.185, 0.86),
                           (CANOPY_REAR_S + 0.15, 0.15, 0.76),
                           (CANOPY_REAR_S + 0.225, 0.11, 0.66),
                           (CANOPY_REAR_S + 0.30, 0.05, FUSELAGE_TOP(_y(CANOPY_REAR_S + 0.30)) + 0.02)):
        y = _y(s)
        rings.append(superellipse(y, half_w, top, FUSELAGE_TOP(y) - 0.03,
                                  count=12, exponent=2.2))
    loft("RearFairing", rings, exterior, frame, cap_start=True, cap_end=True,
         split_angle_deg=40.0)


def build_cockpit(cockpit, mats):
    interior = mats["interior"]
    dark = mats["dark"]
    metal = mats["metal"]
    leather = mats["leather"]
    face = mats["gauge_face"]
    harness = mats["harness"]

    box("CockpitFloor", (0.0, -0.05, -0.08), (0.76, 1.55, 0.05), cockpit, interior)
    box("CockpitWallL", (-0.29, -0.05, 0.19), (0.05, 1.55, 0.52), cockpit, interior)
    box("CockpitWallR", (0.29, -0.05, 0.19), (0.05, 1.55, 0.52), cockpit, interior)
    box("CockpitRear", (0.0, -0.80, 0.19), (0.58, 0.06, 0.52), cockpit, interior)
    box("CockpitFront", (0.0, 0.76, 0.22), (0.66, 0.06, 0.60), cockpit, interior)

    # Coaming, sill rails and sidewall ribs.
    box("CoamingFront", (0.0, 0.74, 0.58), (0.56, 0.10, 0.07), cockpit, leather,
        rotation=(math.radians(-8.0), 0.0, 0.0))
    box("CoamingL", (-0.30, -0.05, SILL_Z - 0.03), (0.06, 1.50, 0.05), cockpit, leather)
    box("CoamingR", (0.30, -0.05, SILL_Z - 0.03), (0.06, 1.50, 0.05), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"CanopySill{suffix}", (side * 0.30, -0.05, SILL_Z - 0.015),
            (0.03, 1.40, 0.022), cockpit, metal)
        for index, y in enumerate((-0.62, -0.30, 0.02, 0.34, 0.62)):
            box(f"SidewallRib{suffix}{index}", (side * 0.27, y, 0.22),
                (0.022, 0.04, 0.38), cockpit, interior)

    # Three-section panel with two rows of four gauges, switches and compass.
    tilt = math.radians(-8.0)
    box("InstrumentPanel", (0.0, 0.67, 0.43), (0.48, 0.06, 0.40), cockpit, dark,
        rotation=(tilt, 0.0, 0.0))
    box("PanelFace", (0.0, 0.638, 0.43), (0.44, 0.02, 0.34), cockpit, face,
        rotation=(tilt, 0.0, 0.0))
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"PanelSide{suffix}", (side * 0.30, 0.68, 0.43),
            (0.20, 0.05, 0.32), cockpit, dark,
            rotation=(tilt, 0.0, side * math.radians(24.0)))
        box(f"SwitchBlock{suffix}", (side * 0.30, 0.651, 0.40),
            (0.13, 0.02, 0.14), cockpit, face,
            rotation=(tilt, 0.0, side * math.radians(24.0)))
        for index in range(3):
            cylinder(f"Switch{suffix}{index}",
                     (side * (0.26 + 0.04 * index), 0.642, 0.415),
                     0.007, 0.03, cockpit, metal, axis=(0.0, 1.0, 0.0),
                     vertices=10)
    box("GlareShield", (0.0, 0.69, 0.62), (0.56, 0.14, 0.03), cockpit, leather,
        rotation=(math.radians(-14.0), 0.0, 0.0))

    for i in range(8):
        x = (-1.5 + (i % 4)) * 0.095
        z = 0.515 - (i // 4) * 0.115
        cylinder(f"Gauge{i}", (x, 0.628, z), 0.044, 0.018, cockpit, metal,
                 axis=(0.0, 1.0, 0.0), vertices=18)
        cylinder(f"GaugeFace{i}", (x, 0.620, z), 0.035, 0.016, cockpit, face,
                 axis=(0.0, 1.0, 0.0), vertices=18)
    cylinder("Compass", (0.0, 0.624, 0.60), 0.025, 0.02, cockpit, dark,
             axis=(0.0, 1.0, 0.0), vertices=14)

    needle_names = ("NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
                    "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil")
    for index, name in enumerate(needle_names):
        x = (-1.5 + (index % 4)) * 0.095
        z = 0.515 - (index // 4) * 0.115
        gauge_needle(name, (x, 0.607, z), 0.037, cockpit, mats["needle"])

    # Seat, cushions, armour, headrest and harness.
    box("SeatPan", (0.0, -0.28, 0.02), (0.40, 0.38, 0.08), cockpit, leather)
    box("SeatCushion", (0.0, -0.26, 0.07), (0.34, 0.30, 0.04), cockpit, leather)
    box("SeatBack", (0.0, -0.50, 0.30), (0.40, 0.09, 0.50), cockpit, leather)
    box("BackCushion", (0.0, -0.455, 0.32), (0.32, 0.04, 0.38), cockpit, leather)
    box("SeatArmour", (0.0, -0.57, 0.32), (0.44, 0.04, 0.56), cockpit, dark)
    box("Headrest", (0.0, -0.515, 0.60), (0.17, 0.09, 0.12), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"Harness{suffix}", (side * 0.10, -0.44, 0.35),
            (0.045, 0.028, 0.40), cockpit, harness,
            rotation=(math.radians(7.0), 0.0, 0.0))
        box(f"HarnessBuckle{suffix}", (side * 0.10, -0.405, 0.17),
            (0.065, 0.04, 0.05), cockpit, metal)
    box("LapBelt", (0.0, -0.35, 0.10), (0.32, 0.045, 0.04), cockpit, harness)

    # Control column, grip, boot and pedals.
    cylinder_between("ControlColumn", (0.0, 0.38, -0.05), (0.0, 0.33, 0.25),
                     0.025, cockpit, metal)
    box("ControlBoot", (0.0, 0.38, -0.01), (0.10, 0.12, 0.07), cockpit, dark)
    box("ControlGrip", (0.0, 0.325, 0.295), (0.075, 0.10, 0.10), cockpit, dark)
    cylinder("ControlButton", (0.0, 0.31, 0.345), 0.011, 0.018, cockpit, metal,
             axis=(0.0, 0.0, 1.0), vertices=10)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"Pedal{suffix}", (side * 0.15, 0.68, -0.035),
            (0.14, 0.05, 0.18), cockpit, metal,
            rotation=(math.radians(18.0), 0.0, 0.0))

    # Throttle and mixture on the left wall.
    box("ThrottleBase", (-0.31, 0.42, 0.18), (0.09, 0.30, 0.07), cockpit, dark)
    cylinder_between("ThrottleLever", (-0.31, 0.44, 0.20), (-0.31, 0.36, 0.34),
                     0.018, cockpit, metal)
    box("ThrottleGrip", (-0.31, 0.345, 0.365), (0.04, 0.07, 0.04), cockpit, dark)
    box("MixtureBase", (-0.32, 0.28, 0.17), (0.06, 0.14, 0.05), cockpit, dark)
    box("MixtureGrip", (-0.32, 0.24, 0.23), (0.04, 0.055, 0.03), cockpit, dark)

    # Revi gunsight with a sun shade.
    box("ReviBase", (0.0, 0.57, 0.57), (0.11, 0.12, 0.08), cockpit, dark)
    box("ReviArm", (0.0, 0.56, 0.615), (0.045, 0.05, 0.07), cockpit, metal)
    box("ReviGlass", (0.0, 0.55, 0.67), (0.14, 0.01, 0.12), cockpit,
        mats["glass"])
    box("ReviShade", (0.0, 0.535, 0.705), (0.16, 0.08, 0.022), cockpit, dark)

    box("MapPocket", (0.355, -0.36, 0.22), (0.018, 0.22, 0.18), cockpit, interior)



# ---------------------------------------------------------------------------
# Details
# ---------------------------------------------------------------------------


def build_details(exterior, mats):
    metal = mats["metal"]
    dark = mats["dark"]
    airframe = mats["airframe"]

    # K-4: the MG 131 breeches are enclosed by the wider, smooth K-series cowl;
    # there are no G-6 Beulen. The two troughs are suggested as shallow fairings.
    for side in (-1.0, 1.0):
        rings = []
        for f, half_w, rise in ((0.0, 0.04, 0.004), (0.20, 0.075, 0.020),
                                (0.55, 0.080, 0.026), (0.85, 0.06, 0.014), (1.0, 0.03, 0.003)):
            y = _y(2.00 + 0.85 * f)
            top = FUSELAGE_TOP(y)
            ring = superellipse(y, half_w, top + rise - 0.02, top - 0.10, count=12,
                                exponent=2.4)
            rings.append([(x + side * 0.17, yy, zz) for x, yy, zz in ring])
        loft(f"CowlTrough{side:+.0f}", rings, exterior, airframe,
             cap_start=True, cap_end=True, split_angle_deg=40.0)

    # Six ejector exhaust stubs per side, angled out, down and aft.
    for side in (-1.0, 1.0):
        for i in range(6):
            y = _y(0.86 + i * 0.17)
            z = _z(-0.17)
            base = (fuselage_side_x(y, z, side, -0.02), y, z)
            cylinder_between(f"Exhaust{side:+.0f}_{i}", base,
                             (base[0] + side * 0.05, y - 0.10, z - 0.07),
                             0.032, exterior, dark, vertices=10)

    # Supercharger intake scoop on the port side of the cowl.
    rings = []
    for f, radius in ((0.0, 0.095), (0.15, 0.105), (0.55, 0.095), (1.0, 0.03)):
        y = _y(1.82 + 0.52 * f)
        cx = fuselage_side_x(y, _z(0.08), -1.0, 0.0) - 0.07 + 0.05 * f
        rings.append([(cx + radius * math.cos(2 * math.pi * k / 16), y,
                       _z(0.08) + radius * math.sin(2 * math.pi * k / 16)) for k in range(16)])
    loft("SuperchargerIntake", rings, exterior, airframe, cap_start=False, cap_end=True,
         split_angle_deg=40.0)
    y0 = _y(1.82) + 0.003
    cx0 = fuselage_side_x(_y(1.82), _z(0.08), -1.0, 0.0) - 0.07
    mesh_object("SuperchargerMouth",
                [(cx0, y0, _z(0.08))] + [(cx0 + 0.085 * math.cos(2 * math.pi * k / 16), y0,
                                          _z(0.08) + 0.085 * math.sin(2 * math.pi * k / 16))
                                         for k in range(16)],
                [(0, k + 1, (k + 1) % 16 + 1) for k in range(16)], exterior, dark, smooth=False)

    # Oil cooler bath under the nose (the coolant radiators sit under the wings).
    rings = []
    for f, half_w, depth in ((0.0, 0.14, 0.04), (0.15, 0.20, 0.12), (0.45, 0.21, 0.155),
                             (0.80, 0.18, 0.12), (1.0, 0.10, 0.04)):
        y = _y(1.30 + 0.70 * f)
        skin = FUSELAGE_BOTTOM(y) + 0.06
        rings.append(superellipse(y, half_w, skin, _z(-0.46) - depth, count=16, exponent=2.6))
    loft("OilCooler", rings, exterior, airframe, cap_start=True, cap_end=True,
         split_angle_deg=40.0)
    box("OilCoolerIntake", (0.0, _y(1.30) - 0.06, _z(-0.52)), (0.28, 0.03, 0.08),
        exterior, dark, rotation=(math.radians(-20.0), 0.0, 0.0))

    # Underwing coolant radiators, one per wing just outboard of the root.
    for side in (-1.0, 1.0):
        cx = side * 0.90
        rings = []
        for f, depth, half_w in ((0.0, 0.02, 0.26), (0.12, 0.05, 0.30), (0.45, 0.06, 0.31),
                                 (0.80, 0.04, 0.29), (1.0, 0.02, 0.25)):
            y = _y(2.98 + 0.92 * f)
            skin = wing_lower_z(cx, y) + 0.03
            rings.append(superellipse(y, half_w, skin, skin - 0.03 - depth, count=16,
                                      exponent=3.0))
            rings[-1] = [(x + cx, yy, zz) for x, yy, zz in rings[-1]]
        loft(f"Radiator{side:+.0f}", rings, exterior, airframe, cap_start=True, cap_end=True,
             split_angle_deg=40.0)
        y = _y(2.98) + 0.004
        skin = wing_lower_z(cx, y) + 0.03
        box(f"RadiatorIntake{side:+.0f}", (cx, y, skin - 0.06), (0.50, 0.01, 0.05),
            exterior, dark)

    # Upper-wing bulges and fairings over the K-4's larger main wheels
    # (660 x 160 mm, versus the G-6's 660 x 150 mm) and the wider well.
    for side in (-1.0, 1.0):
        cx = side * 1.24
        rings = []
        for f, half_w, rise in ((0.0, 0.07, 0.006), (0.22, 0.16, 0.048), (0.52, 0.19, 0.062),
                                (0.82, 0.15, 0.042), (1.0, 0.06, 0.006)):
            y = _y(1.98 + 0.60 * f)
            skin = wing_upper_z(cx, y)
            ring = superellipse(y, half_w, skin + rise, skin - 0.035, count=12, exponent=2.1)
            rings.append([(x + cx, yy, zz) for x, yy, zz in ring])
        loft(f"WheelBulge{side:+.0f}", rings, exterior, airframe,
             cap_start=True, cap_end=True, split_angle_deg=40.0)
        # Rectangular upper-wing fairing around the bulge.
        for f0, f1, hw in ((0.18, 0.62, 0.23), (0.30, 0.52, 0.26)):
            box(f"WheelFairing{side:+.0f}{f0:.1f}", (cx, _y(1.98 + 0.60 * 0.5 * (f0 + f1)),
                                                      wing_upper_z(cx, _y(1.98 + 0.60 * 0.5 * (f0 + f1))) + 0.012),
                (hw, 0.60 * 0.5 * (f1 - f0), 0.012), exterior, airframe)

    # MG 131 barrels in the cowl troughs.
    for side in (-1.0, 1.0):
        y0, y1 = _y(0.80), _y(0.60)
        z = FUSELAGE_TOP(y0) - 0.06
        cylinder_between(f"Mg131{side:+.0f}", (side * 0.11, y0, z), (side * 0.11, y1, z),
                         0.018, exterior, metal, vertices=10)

    # Pitot under the port wing, pointing forward from the leading edge.
    px = -4.40
    le_y, _ = WING.edges(px)
    pz = wing_lower_z(px, le_y - 0.1) - 0.05
    cylinder_between("Pitot", (px, le_y - 0.15, pz), (px, le_y + 0.38, pz),
                     0.014, exterior, metal, vertices=8)

    # Vertical aerial mast on the spine behind the hood (drawing height).
    mast_y = _y(MAST_S)
    mast_top = max(z for z, le, te in BP.fin_outline(mast_y - 0.1, mast_y + 0.1, 0.0)
                   if te <= mast_y + 0.08 and le >= mast_y - 0.08)
    cylinder_between("AntennaMast", (0.0, mast_y, FUSELAGE_TOP(mast_y) - 0.02),
                     (0.0, mast_y - 0.01, mast_top), 0.014, exterior, dark, vertices=8)

    # Leading-edge slats, suggested with a thin line.
    for side in (-1.0, 1.0):
        points = [wing_point(side * (0.55 + 0.38 * i / 7.0), 0.015, True) for i in range(8)]
        tube_from_points(f"Slat{side:+.0f}", points, 0.010, exterior, dark, resolution=0)

    # K-4: relocated radio hatch (frames 4-5, higher on the starboard side),
    # FuG 25a/ADF loop fairing on the rear spine and the MW 50 filler cap.
    hatch_y = _y(4.75)
    box("RadioHatch", (0.34, hatch_y, _z(0.30)), (0.012, 0.36, 0.22), exterior, dark,
        rotation=(0.0, math.radians(4.0), 0.0))
    loop_y = _y(6.10)
    loop = []
    for i in range(20):
        a = 2.0 * math.pi * i / 20.0
        loop.append((0.095 * math.cos(a), loop_y, _z(0.36) + 0.075 * math.sin(a)))
    tube_from_points("DfLoop", loop + [loop[0]], 0.009, exterior, dark, resolution=0)
    cylinder("Mw50Filler", (0.0, _y(4.45), FUSELAGE_TOP(_y(4.45)) + 0.005), 0.055, 0.02,
             exterior, metal, axis=(0.0, 0.0, 1.0), vertices=14)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    # The fuselage panel lines are deliberately omitted (the brief's "or none"):
    # the frame/waterline tubes and the atlas bake produced a false diagonal X
    # across the rear fuselage that does not match any Bf 109 seam. The drawing's
    # frame spacing is recorded in the reference notes; the wing and tail
    # surface detail below is kept.

    for t in (-0.90, -0.70, -0.50, -0.30, -0.12, 0.12, 0.30, 0.50, 0.70, 0.90):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.010, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingRib{t:+.2f}{upper}", points, exterior, line)
    for c in (0.22, 0.52, 0.80):
        for upper in (True, False):
            for side in (-1.0, 1.0):
                # Stop the span line at the wing root: the old full-span line ran
                # through the fuselage and the port and starboard dihedral
                # slopes baked onto the fuselage side as a false diagonal X.
                root_t = (WING_ROOT_X + 0.05) / SPAN_HALF
                points = [wing_point(side * (root_t + (0.94 - root_t) * i / 6.0),
                                     c, upper) for i in range(7)]
                tube_from_points(f"WingSpan{c:.2f}{upper}{side:+.0f}", points, 0.010,
                                 exterior, line, resolution=0)
                rivet_strip(f"RivetsWingSpan{c:.2f}{upper}{side:+.0f}", points,
                            exterior, line)


def consolidate(exterior, cockpit):
    protected = set()
    roots = ["Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
             "ElevatorL", "ElevatorR", "Rudder", "GearMainL", "GearMainR",
             "GearTail", "Canopy", "CanopyFrameLegacy", "FuselageFront", "FuselageCenter", "FuselageRear"]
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
    model_dir = os.path.join(root, "game", "assets", "aircraft", "bf109-k4", "model")
    source_dir = os.path.join(root, "art", "aircraft", "bf109-k4")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")

    texture_dir = os.path.join(model_dir, "textures")
    paint_path = os.path.join(texture_dir, "bf109_paint_albedo.png")
    if not os.path.exists(paint_path):
        # First build: the material needs an image to load before the bake
        # replaces it.
        import shutil
        shutil.copyfile(os.path.join(texture_dir, "bf109_camo_albedo.png"), paint_path)
    mats = {
        "airframe": image_material(
            "airframe",
            paint_path,
            os.path.join(texture_dir, "bf109_camo_normal.png"),
            roughness=0.58, metallic=0.05, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "bf109_camo_orm.png"),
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
        # RLM 70 Schwarzgrün spinner (sRGB 40/48/40).
        "spinner": material("spinner", (0.021, 0.029, 0.021), 0.55, 0.05),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.94, -0.56, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.56, 0.94, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.50, -0.10, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.10, 0.50, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_fin(exterior, mats["airframe"])
    build_gear(exterior, mats["metal"], mats["tyre"], mats["dark"])
    build_propeller(exterior, mats["spinner"], mats["dark"])
    build_canopy(exterior, mats["glass"], mats["dark"], mats["airframe"])
    build_cockpit(cockpit, mats)
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)

    cockpit_root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    for obj in collection_objects(cockpit):
        if obj is not cockpit_root:
            parent_keep(obj, cockpit_root)
    empty("DamageSmokeAnchor", (0.0, _y(1.6), _z(0.05)), exterior)

    consolidate(exterior, cockpit)

    # One shared atlas for every textured airframe mesh, then the bakes: panel
    # lines -> normal map, ambient occlusion, and the projected paint scheme
    # (camouflage and the Balkenkreuz markings, art/aircraft/bf109-k4/scheme.json).
    if os.environ.get("AIRCRAFT_FAST"):
        # Shape iteration only (blueprint_score): skip the atlas and the bakes.
        glb_path = os.path.join(model_dir, "bf109-k4_lod0.glb")
        export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
        print(f"Wrote {glb_path} (fast, unbaked)")
        return

    detail = split_detail(bpy.data.objects.get("ExteriorStatic"))
    painted = [obj for obj in textured_objects(collection_objects(exterior))
               if obj is not detail]
    atlas_unwrap(painted)
    others = [obj for obj in collection_objects(exterior) + collection_objects(cockpit)
              if obj.type == "MESH" and obj not in painted and obj is not detail]
    uv_unwrap_all(others)
    # A short cage: the wing-root rib tubes sit within the default 5 cm ray of
    # the fuselage side and baked as a false diagonal X across the rear
    # fuselage. The aircraft's own panel tubes stand ~1.2 cm proud, so 2 cm /
    # 3 cm still catches them.
    bake_atlas_normal(painted, detail, os.path.join(texture_dir, "bf109_camo_normal.png"),
                      size=4096, cage_extrusion=0.02, max_ray_distance=0.03)
    ao_path = os.path.join(texture_dir, "bf109_camo_ao.png")
    bake_atlas_ao(painted, ao_path)
    attach_occlusion(mats["airframe"], ao_path)
    bake_paint(painted, "bf109-k4", paint_path, size=4096)
    weather(paint_path)
    albedo = bpy.data.images.get(os.path.basename(paint_path))
    if albedo is not None:
        albedo.reload()
        albedo.pack()

    # The fuselage's smart-project normal-map islands carry a false diagonal X
    # (a tangent/seam artefact that survived removing every fuselage panel line).
    # The fuselage now has no baked panel lines, so give the three fuselage lofts
    # a normal-map-free copy of the airframe material: paint, AO and ORM remain,
    # the X does not. The wing/tail keep the normal-mapped material.
    flat = mats["airframe"].copy()
    flat.name = "airframe_flat"
    for node in flat.node_tree.nodes:
        if node.type == "NORMAL_MAP":
            for link in list(node.outputs["Normal"].links):
                flat.node_tree.links.remove(link)
    for name in ("FuselageFront", "FuselageCenter", "FuselageRear"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            obj.data.materials[0] = flat

    scene = bpy.context.scene
    scene["aircraft_id"] = "bf109-k4"
    scene["display_name"] = "Messerschmitt Bf 109 K-4"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = ("G-6, Erla canopy, MG 131 Beulen, wheel bulges, underwing "
                              "radiators, oil cooler, 3-blade VDM prop")

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "bf109-k4.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, "bf109-k4_lod0.glb")
    export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
