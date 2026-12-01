"""Build a first-pass North American P-51D-25 Mustang blockout.

Run:

    blender --background --python tools/blender/build_p51d.py

Outputs:

    game/assets/aircraft/p51d-25/model/p51d-25_lod0.glb
    game/assets/aircraft/p51d-25/model/p51d-25.blend
    docs/media/aircraft/p51d-25-blockout-*.png   (via render_turntable.py)

The model is intentionally a *measured blockout*: correct proportions, control
surface segmentation and node names, with solid materials. The texture/panel-line
pass builds on this scene.
"""

from __future__ import annotations

import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    airfoil_loop,
    attach_occlusion,
    bake_ao,
    bake_detail_normal,
    box,
    collection_objects,
    cylinder,
    cylinder_between,
    descendants,
    export_glb,
    extrude_outline,
    gauge_needle,
    image_material,
    join_meshes,
    link_object,
    loft,
    material,
    mesh_object,
    naca_offset,
    new_collection,
    reset_scene,
    rivet_strip,
    scale_uvs,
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

SPAN = 11.28
SPAN_HALF = SPAN / 2.0
LENGTH = 9.83

# Every outline comes from the public-domain USAF 3-view (art/aircraft/p51d-25/
# blueprint.json). The frame needs only the spinner tip Y and the thrust-line Z:
# the bubble top (+0.91 m above the thrust line in the drawing) then sits 0.19 m
# above the fixed cockpit eye point (0.72 m, Main.cs), and the wheels stay on the
# sim gear contacts (aircraft.json).
SPINNER_TIP_Y = 4.72
THRUST_Z = 0.0
BP = Blueprint("p51d-25", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


# Drawing stations (metres aft of the spinner tip).
SPINNER_BACK_S = 0.55
WINDSCREEN_S = 3.30
HOOD_FRONT_S = 3.80
HOOD_REAR_S = 5.70
SCOOP_INTAKE_S = 3.92
SCOOP_END_S = 6.90
FIN_FILLET_S = 7.55
RUDDER_HINGE_S = 9.20
FUSELAGE_END_S = 9.28

# The bubble's lower rail: level with the nose top at the windscreen, dropping to
# 0.33 m at the hood front and rising to meet the spine at the hood's rear.
SILL = [(WINDSCREEN_S, THRUST_Z + 0.60), (HOOD_FRONT_S, THRUST_Z + 0.33),
        (HOOD_REAR_S, THRUST_Z + 0.62)]

FUSELAGE_TOP = BP.top_curve(windows=[(_y(WINDSCREEN_S - 0.05), _y(HOOD_REAR_S + 0.08)),
                                     (_y(6.58), _y(6.78)),
                                     (_y(FIN_FILLET_S), _y(10.0))],
                            anchors=[(_y(s), z) for s, z in SILL]
                            + [(_y(FUSELAGE_END_S), THRUST_Z + 0.40)], radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(windows=[(_y(SCOOP_INTAKE_S - 0.05), _y(SCOOP_END_S)),
                                           (_y(FUSELAGE_END_S - 0.05), _y(10.0))],
                                  anchors=[(_y(FUSELAGE_END_S), THRUST_Z - 0.20)], radius=2)
FUSELAGE_HALF_WIDTH = BP.half_width_curve(windows=[(_y(1.35), _y(2.15)),
                                                   (_y(2.60), _y(5.70)),
                                                   (_y(7.95), _y(10.0))],
                                          anchors=[(_y(FUSELAGE_END_S), 0.05)]
                                          # Fuselage side lines drawn across the wing
                                          # in the plan view.
                                          + [(_y(sta), hw) for sta, hw in (
                                              (2.44, 0.48), (3.18, 0.487), (3.67, 0.48),
                                              (4.17, 0.47), (4.66, 0.45), (5.15, 0.43),
                                              (5.40, 0.41), (5.65, 0.405))],
                                          radius=2)
# The raw drawing outlines over the bubble and under the belly scoop.
CANOPY_TOP = BP.top_curve(windows=[(_y(6.58), _y(6.78))], radius=1)
SCOOP_BOTTOM = BP.bottom_curve(radius=1)

# Front view: wing root chord line 0.43 m below the thrust line, 5 deg dihedral.
WING_ROOT_Z = THRUST_Z - 0.43
WING_DIHEDRAL = math.radians(5.0)
WING_ROOT_THICKNESS = 0.15   # NAA/NACA 45-100 laminar section, root
WING_TIP_THICKNESS = 0.115
WING_ROOT_CAMBER = 0.015
WING_ROOT_X = 0.62
WING = Planform(BP.planform(y_min=-0.95, y_max=2.2, x_min=WING_ROOT_X), WING_ROOT_X,
                SPAN_HALF)

# Side view: the tailplane lens sits 0.31 m above the thrust line.
TAIL_Z = THRUST_Z + 0.31
TAIL_THICKNESS = 0.09
_TAIL_STATIONS = BP.planform(y_min=-4.6, y_max=-3.1, x_min=0.30)
TAIL = Planform(_TAIL_STATIONS, 0.30, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x

PROP_Y = 4.35
PROP_RADIUS = 1.70

FUSELAGE_RADIAL_SEGMENTS = 32


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------


def fuselage_station_at(y: float):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    # The Merlin cowling is broadest at the cylinder banks, a little above the
    # thrust line; aft of the cockpit the breadth moves to mid-depth.
    blend = min(1.0, max(0.0, (BP.s(y) - 3.0) / 3.0))
    breadth = THRUST_Z + 0.05 + blend * (0.5 * (top + bottom) - THRUST_Z - 0.05)
    breadth = min(max(breadth, bottom + 0.2 * (top - bottom)), bottom + 0.8 * (top - bottom))
    return width, top, bottom, breadth


def upper_exponent(y: float) -> float:
    """Round crown everywhere except the cockpit, where the sides run up to the rail."""
    s = BP.s(y)
    inside = min((s - (WINDSCREEN_S + 0.05)) / 0.25, ((HOOD_REAR_S + 0.10) - s) / 0.70)
    f = max(0.0, min(1.0, inside))
    f = f * f * (3.0 - 2.0 * f)
    return 2.15 + f * (4.5 - 2.15)


def section_ring(y: float, segments: int = FUSELAGE_RADIAL_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(
        y, width, top, bottom, count=segments,
        breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
        n_upper=upper_exponent(y), n_lower=2.35,
    )


def fuselage_ys(y_start: float, y_end: float, step: float = 0.16) -> list[float]:
    count = max(2, int(math.ceil(abs(y_start - y_end) / step)) + 1)
    return [y_start + (y_end - y_start) * i / (count - 1) for i in range(count)]


def build_fuselage(exterior, mat):
    """Split the fuselage so cockpit view can hide only the centre skin."""
    front_y = _y(SPINNER_BACK_S)
    end_y = _y(FUSELAGE_END_S)
    front = loft("FuselageFront", [section_ring(y) for y in fuselage_ys(front_y, 1.50)],
                 exterior, mat, cap_start=True, cap_end=False)
    centre = loft("FuselageCenter", [section_ring(y) for y in fuselage_ys(1.50, -1.20)],
                  exterior, mat, cap_start=False, cap_end=False)
    rear = loft("FuselageRear", [section_ring(y) for y in fuselage_ys(-1.20, end_y)],
                exterior, mat, cap_start=False, cap_end=True)
    return front, centre, rear


def wing_planform(t: float) -> tuple[float, float, float, float]:
    """Return (x, chord, leading-edge y, centre z) for span fraction t in [-1, 1]."""
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    a = abs(t)
    if a > 0.99:
        # The D-model tip is squared off with a small radius: close it over the
        # last 1% of span only.
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.01) ** 0.5
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    chord = max(le_y - te_y, 0.004)
    z = WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_ROOT_X)
    return x, chord, le_y, z


def wing_thickness(t: float) -> float:
    a = min(1.0, abs(t))
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * a


def wing_point(t: float, chord_fraction: float, upper: bool) -> tuple[float, float, float]:
    x, chord, le_y, z_center = wing_planform(t)
    thickness = wing_thickness(t)
    camber = WING_ROOT_CAMBER * (1.0 - 0.6 * abs(t))
    yc, yt, theta = naca_offset(camber, 0.4, thickness, chord_fraction)
    offset = yc + yt if upper else yc - yt
    # Airfoil chord runs backwards in Y; thickness is vertical in Z.
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.5) * (abs(t) ** 1.5)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 20)]
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        thickness = wing_thickness(t)
        twist = math.radians(-1.5) * (abs(t) ** 1.5)
        section = []
        for cx, cz in airfoil_loop(WING_ROOT_CAMBER * (1.0 - 0.6 * abs(t)), 0.4,
                                   thickness, count=26):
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


def build_wing_panel(name, t0, t1, exterior, mat, chord0=0.735, chord1=1.0):
    """Build a trailing-edge control surface with its origin on the hinge line."""
    t_mid = 0.5 * (t0 + t1)
    x_mid, chord_mid, le_mid, z_mid = wing_planform(t_mid)
    hinge_y = le_mid - chord0 * chord_mid
    hinge = (x_mid, hinge_y, z_mid)

    span_stations_ = [t0 + (t1 - t0) * i / 8.0 for i in range(9)]
    rings = []
    for t in span_stations_:
        upper0 = wing_point(t, chord0, upper=True)
        upper1 = wing_point(t, chord1, upper=True)
        lower1 = wing_point(t, chord1, upper=False)
        lower0 = wing_point(t, chord0, upper=False)
        # Small outward offset hides the underlying wing surface at the hinge.
        eps = 0.006
        ring = [
            (upper0[0] - hinge[0], upper0[1] - hinge[1], upper0[2] - hinge[2] + eps),
            (upper1[0] - hinge[0], upper1[1] - hinge[1], upper1[2] - hinge[2] + eps),
            (lower1[0] - hinge[0], lower1[1] - hinge[1], lower1[2] - hinge[2] - eps),
            (lower0[0] - hinge[0], lower0[1] - hinge[1], lower0[2] - hinge[2] - eps),
        ]
        rings.append(ring)

    obj = loft(name, rings, exterior, mat, cap_start=True, cap_end=True,
               split_angle_deg=32.0)
    obj.location = hinge
    return obj


def tail_edges(x: float) -> tuple[float, float]:
    le_y, te_y = TAIL.edges(x)
    a = abs(x) / TAIL_SPAN_HALF
    if a > 0.98:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.02) ** 0.5
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return le_y, te_y


def build_tail(exterior, mat):
    # Tailplane: symmetric section, span along X, squared tips from the drawing.
    half = span_stations(TAIL_SPAN_HALF, 12)
    xs = [-x for x in reversed(half[1:])] + half
    rings = []
    for x in xs:
        le_y, te_y = tail_edges(x)
        chord = max(le_y - te_y, 0.004)
        section = []
        for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=18):
            section.append((x, le_y - cx * chord, TAIL_Z + cz * chord))
        rings.append(section)
    loft("Tailplane", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    # Elevators: trailing 30% of the tailplane.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x0, x1 = side * 0.12, side * 0.96 * TAIL_SPAN_HALF
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        hinge = (x_mid, le_mid - 0.70 * (le_mid - te_mid), TAIL_Z)
        rings = []
        for i in range(9):
            x = x0 + (x1 - x0) * i / 8.0
            le_y, te_y = tail_edges(x)
            chord = max(le_y - te_y, 0.004)
            hinge_half = naca_offset(0.0, 0.4, TAIL_THICKNESS, 0.70)[1] * chord
            upper0 = (x, le_y - 0.70 * chord, TAIL_Z + hinge_half + 0.003)
            upper1 = (x, te_y, TAIL_Z + 0.002)
            lower1 = (x, te_y, TAIL_Z - 0.002)
            lower0 = (x, le_y - 0.70 * chord, TAIL_Z - hinge_half - 0.003)
            rings.append([
                (p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2])
                for p in (upper0, upper1, lower1, lower0)
            ])
        obj = loft(f"Elevator{suffix}", rings, exterior, mat, cap_start=True, cap_end=True,
                   split_angle_deg=32.0)
        obj.location = hinge


def side_trailing_edge(z: float) -> float:
    """Aft-most model Y of the side silhouette at height z (the rudder outline)."""
    best = None
    for row in BP.data["side"]["rows"]:
        rz = row["z"] + BP.dz
        if best is None or abs(rz - z) < abs(best[0] - z):
            best = (rz, max(b for _, b in row["runs"]))
    return BP.y(best[1])


def build_fin(exterior, mat):
    """Fin, dorsal fillet and rudder as one airfoil family sharing the hinge.

    The outline is the drawing's side view above the spine, including the long
    D-model dorsal fillet; below the spine the fin root is buried in the tail
    cone and the rudder runs down to the tail post.
    """
    hinge_y = _y(RUDDER_HINGE_S)
    outline = BP.fin_outline(y_min=_y(10.0), y_max=_y(FIN_FILLET_S - 0.1),
                             z_min=THRUST_Z + 0.55, radius=1)
    root_z = THRUST_Z - 0.20
    top_z = outline[-1][0]
    zs = [z for z, _, _ in outline]
    z_levels = ([root_z + (outline[0][0] - root_z) * i / 4.0 for i in range(4)]
                + [outline[0][0] + (0.80 - outline[0][0]) * i / 5.0 for i in range(5)]
                + [0.80 + (top_z - 0.80) * math.sin(0.5 * math.pi * i / 9.0)
                   for i in range(9)])
    stations = []
    for z in z_levels[:-1]:
        te = side_trailing_edge(z)
        if z < outline[0][0]:
            le = hinge_y + 0.45
        else:
            i = max(0, min(len(zs) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
            f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
            le = outline[i][1] + (outline[i + 1][1] - outline[i][1]) * f
        stations.append((z, le, te))
    # Squared fin top with a small radius around the hinge line.
    stations.append((top_z, hinge_y + 0.12, hinge_y - 0.10))

    hinge_z = 0.5 * (root_z + top_z)
    fin_rings = []
    rudder_rings = []
    for z, le_y, te_y in stations:
        le_y = max(le_y, hinge_y + 0.03)
        te_y = min(te_y, hinge_y - 0.03)
        chord = le_y - te_y
        hinge_fraction = (le_y - hinge_y) / chord
        # 10% section, but the long fillet stays a slim blade.
        thickness = min(0.10, 0.12 / chord)

        def half(x):
            return naca_offset(0.0, 0.4, thickness, x)[1]

        def point(x, sign):
            return (sign * half(x) * chord, le_y - x * chord, z)

        fin_xs = [hinge_fraction * 0.5 * (1.0 - math.cos(math.pi * i / 13.0))
                  for i in range(14)]
        rudder_xs = [hinge_fraction + (1.0 - hinge_fraction) * i / 9.0 for i in range(10)]
        fin_rings.append([point(x, 1.0) for x in fin_xs]
                         + [point(x, -1.0) for x in reversed(fin_xs[1:])])
        rudder_rings.append([
            (p[0], p[1] - hinge_y, p[2] - hinge_z)
            for p in ([point(x, 1.0) for x in rudder_xs]
                      + [point(x, -1.0) for x in reversed(rudder_xs[:-1])])
        ])

    loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)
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


def wing_lower_z(x: float, y: float) -> float:
    t = max(-1.0, min(1.0, x / SPAN_HALF))
    _, chord, le_y, _ = wing_planform(t)
    c = max(0.0, min(1.0, (le_y - y) / max(chord, 1e-6)))
    return wing_point(t, c, upper=False)[2]


MAIN_GEAR_Y = 0.80      # aircraft.json contact x
MAIN_GEAR_X = 1.40      # aircraft.json contact y
MAIN_WHEEL_Z = -1.55 + 0.33
TAIL_GEAR_Y = -4.70
TAIL_WHEEL_Z = -0.45 + 0.15


def build_gear(exterior, metal, tyre):
    # Wheels stay on the sim gear contacts; the legs reach up to the wing's
    # lower skin wherever the drawing puts it.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        top_z = wing_lower_z(side * (MAIN_GEAR_X - 0.08), MAIN_GEAR_Y) + 0.03
        pivot = empty(f"GearMain{suffix}", (side * (MAIN_GEAR_X - 0.08), MAIN_GEAR_Y, top_z),
                      exterior)
        leg = cylinder_between(
            f"GearLeg{suffix}",
            (side * (MAIN_GEAR_X - 0.08), MAIN_GEAR_Y, top_z),
            (side * (MAIN_GEAR_X - 0.02), MAIN_GEAR_Y, MAIN_WHEEL_Z),
            0.050,
            exterior,
            metal,
        )
        wheel = cylinder(
            f"GearWheel{suffix}",
            (side * (MAIN_GEAR_X + 0.02), MAIN_GEAR_Y, MAIN_WHEEL_Z),
            0.33,
            0.20,
            exterior,
            tyre,
            axis=(1.0, 0.0, 0.0),
            vertices=24,
        )
        hub = cylinder(
            f"GearHub{suffix}",
            (side * (MAIN_GEAR_X + 0.02), MAIN_GEAR_Y, MAIN_WHEEL_Z),
            0.11,
            0.21,
            exterior,
            metal,
            axis=(1.0, 0.0, 0.0),
            vertices=16,
        )
        # Leg fairing door, outboard of the leg, from the wing skin to the axle.
        door_h = top_z - MAIN_WHEEL_Z - 0.10
        door = box(
            f"GearDoor{suffix}",
            (side * (MAIN_GEAR_X + 0.03), MAIN_GEAR_Y, top_z - 0.5 * door_h),
            (0.025, 0.40, door_h),
            exterior,
            metal,
        )
        for part in (leg, wheel, hub, door):
            parent_keep(part, pivot)

    tail_top = FUSELAGE_BOTTOM(TAIL_GEAR_Y + 0.12) + 0.04
    tail_pivot = empty("GearTail", (0.0, TAIL_GEAR_Y + 0.12, tail_top), exterior)
    tail_leg = cylinder_between(
        "GearTailLeg",
        (0.0, TAIL_GEAR_Y + 0.12, tail_top),
        (0.0, TAIL_GEAR_Y, TAIL_WHEEL_Z),
        0.040,
        exterior,
        metal,
    )
    tail_wheel = cylinder(
        "GearTailWheel",
        (0.0, TAIL_GEAR_Y, TAIL_WHEEL_Z),
        0.15,
        0.10,
        exterior,
        tyre,
        axis=(1.0, 0.0, 0.0),
        vertices=18,
    )
    for part in (tail_leg, tail_wheel):
        parent_keep(part, tail_pivot)


def build_propeller(exterior, metal, dark):
    # Spinner: the drawing's cone, base matched to the cowl.
    spinner_width = BP.half_width_curve(radius=1)
    rings = []
    for i in range(9):
        f = i / 8.0
        sta = SPINNER_BACK_S * (1.0 - f) ** 1.1 + 0.004
        y = _y(sta)
        radius = max(0.012, spinner_width(y)) if i < 8 else 0.012
        rings.append([
            (radius * math.cos(2.0 * math.pi * k / 32.0), y,
             THRUST_Z + radius * math.sin(2.0 * math.pi * k / 32.0))
            for k in range(32)
        ])
    loft("Spinner", rings, exterior, metal, cap_start=True, cap_end=True,
         split_angle_deg=45.0)

    prop = empty("Propeller", (0.0, PROP_Y, THRUST_Z), exterior)

    # One blade shape, repeated four times around the Y axis.
    all_verts = []
    all_faces = []
    for blade in range(4):
        angle = 0.5 * math.pi * blade
        ca, sa = math.cos(angle), math.sin(angle)
        base = len(all_verts)
        stations = [0.28, 0.55, 0.85, 1.15, 1.40, 1.60, 1.72]
        ring_indices = []
        for r in stations:
            chord = 0.22 + 0.16 * math.sin(math.pi * min(1.0, (r - 0.28) / 1.38))
            pitch = math.radians(48.0 - 28.0 * (r - 0.28) / 1.38)
            section = airfoil_loop(0.04, 0.4, 0.12, count=14)
            start = len(all_verts)
            for cx, cz in section:
                z_local = (cx - 0.35) * chord
                y_local = cz * chord
                y_rot = y_local * math.cos(pitch) - z_local * math.sin(pitch)
                z_rot = y_local * math.sin(pitch) + z_local * math.cos(pitch)
                # Blade extends radially along +X then rotates about Y.
                x = r * ca - z_rot * sa
                z = r * sa + z_rot * ca
                all_verts.append((x, y_rot, z))
            ring_indices.append((start, len(section)))
        # Faces between rings.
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

    # Blade root fairing.
    root = cylinder("PropellerRoot", (0.0, PROP_Y, THRUST_Z), 0.16, 0.22, exterior, dark,
                    axis=(0.0, 1.0, 0.0), vertices=20)
    parent_keep(root, prop)


def canopy_ring(y, width, top, base=0.60, count=21, exponent=2.4):
    """Half-superellipse canopy section: flatter top, more vertical sides."""
    power = 2.0 / exponent
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c = math.cos(theta)
        s = math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        z = base + (top - base) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


def sill_z(y: float) -> float:
    return FUSELAGE_TOP(y)


# Glazing half width measured on the drawing's plan view (outer canopy line),
# by station aft of the spinner tip.
CANOPY_WIDTH = [(3.30, 0.22), (3.45, 0.30), (3.59, 0.34), (3.76, 0.38), (4.08, 0.41),
                (4.41, 0.40), (4.74, 0.38), (5.07, 0.35), (5.23, 0.32), (5.40, 0.29),
                (5.56, 0.25), (5.73, 0.19), (5.89, 0.07), (5.95, 0.03)]
CANOPY_END_S = 5.95


def canopy_profile(y: float) -> tuple[float, float]:
    """(half width, top z) of the glazing at a station, from the drawing."""
    s = BP.s(y)
    width = CANOPY_WIDTH[-1][1]
    for (s0, w0), (s1, w1) in zip(CANOPY_WIDTH, CANOPY_WIDTH[1:]):
        if s0 <= s <= s1:
            width = w0 + (w1 - w0) * (s - s0) / (s1 - s0)
            break
    else:
        if s < CANOPY_WIDTH[0][0]:
            width = CANOPY_WIDTH[0][1]
    return width, max(CANOPY_TOP(y), sill_z(y) + 0.02)


def build_canopy(exterior, glass, frame, airframe):
    # Windscreen and frameless sliding bubble. The glazing runs from the lower
    # rail (sill) to the drawing's top line and closes onto the spine.
    count = 21
    ys = [_y(WINDSCREEN_S + (CANOPY_END_S - WINDSCREEN_S) * i / 17.0) for i in range(18)]
    rings = []
    for y in ys:
        width, top = canopy_profile(y)
        rings.append(canopy_ring(y, width, top, base=sill_z(y) - 0.03, count=count))
    mesh_object(
        "Canopy",
        [v for ring in rings for v in ring],
        [
            (i * count + j, i * count + j + 1,
             (i + 1) * count + j + 1, (i + 1) * count + j)
            for i in range(len(rings) - 1)
            for j in range(count - 1)
        ],
        exterior,
        glass,
        smooth=True,
        split_angle_deg=60.0,
    )

    # Arch frames: the windscreen foot and bow only; the D-model bubble is
    # frameless apart from its lower rail.
    for name, s, radius in (("Foot", WINDSCREEN_S + 0.01, 0.016),
                            ("Bow", HOOD_FRONT_S, 0.018)):
        y = _y(s)
        width, top = canopy_profile(y)
        tube_from_points(f"CanopyFrame{name}",
                         canopy_ring(y, width + 0.004, top + 0.004,
                                     base=sill_z(y) - 0.03, count=15),
                         radius, exterior, frame)

    for side in (-1.0, 1.0):
        points = [(side * canopy_profile(y)[0], y, sill_z(y) - 0.02) for y in ys]
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", points, 0.012,
                         exterior, frame)


def build_cockpit(cockpit, mats):
    interior = mats["interior"]
    dark = mats["dark"]
    metal = mats["metal"]
    leather = mats["leather"]
    face = mats["gauge_face"]
    harness = mats["harness"]

    box("CockpitFloor", (0.0, -0.05, -0.10), (0.68, 1.75, 0.05), cockpit, interior)
    box("CockpitWallL", (-0.35, -0.05, 0.10), (0.04, 1.75, 0.42), cockpit, interior)
    box("CockpitWallR", (0.35, -0.05, 0.10), (0.04, 1.75, 0.42), cockpit, interior)
    box("CockpitRear", (0.0, -0.92, 0.14), (0.60, 0.06, 0.48), cockpit, interior)
    box("CockpitFront", (0.0, 0.86, 0.24), (0.70, 0.06, 0.64), cockpit, interior)

    # Coaming and sill around the opening. The rails sit just inboard of the
    # canopy so an eye at z≈0.72 sees the panel over the coaming.
    box("CoamingFront", (0.0, 0.86, 0.60), (0.66, 0.12, 0.08), cockpit, leather,
        rotation=(math.radians(-8.0), 0.0, 0.0))
    box("CoamingL", (-0.34, -0.05, 0.31), (0.05, 1.85, 0.05), cockpit, leather)
    box("CoamingR", (0.34, -0.05, 0.31), (0.05, 1.85, 0.05), cockpit, leather)
    box("CoamingRear", (0.0, -0.98, 0.40), (0.50, 0.10, 0.06), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"CanopySill{suffix}", (side * 0.34, -0.05, 0.30),
            (0.035, 1.60, 0.025), cockpit, metal)
        for index, y in enumerate((-0.72, -0.36, 0.00, 0.36, 0.68)):
            box(f"SidewallRib{suffix}{index}", (side * 0.325, y, 0.12),
                (0.025, 0.045, 0.34), cockpit, interior)

    # Three-section instrument panel with a glare shield; the centre section
    # carries two rows of four gauges, the angled side sections carry switches.
    panel_tilt = math.radians(-10.0)
    box("InstrumentPanel", (0.0, 0.775, 0.42), (0.50, 0.07, 0.42), cockpit, dark,
        rotation=(panel_tilt, 0.0, 0.0))
    box("PanelFace", (0.0, 0.740, 0.43), (0.46, 0.02, 0.36), cockpit, face,
        rotation=(panel_tilt, 0.0, 0.0))
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        # Kept inside the bubble's lower rail, which drops to 0.33 m here.
        box(f"PanelSide{suffix}", (side * 0.29, 0.79, 0.43),
            (0.14, 0.06, 0.30), cockpit, dark,
            rotation=(panel_tilt, 0.0, side * math.radians(24.0)))
        box(f"SwitchBlock{suffix}", (side * 0.29, 0.755, 0.39),
            (0.10, 0.02, 0.14), cockpit, face,
            rotation=(panel_tilt, 0.0, side * math.radians(24.0)))
        for index in range(3):
            cylinder(f"Switch{suffix}{index}",
                     (side * (0.26 + 0.03 * index), 0.745, 0.41),
                     0.008, 0.035, cockpit, metal, axis=(0.0, 1.0, 0.0),
                     vertices=10)
    box("GlareShield", (0.0, 0.785, 0.645), (0.66, 0.16, 0.035), cockpit, leather,
        rotation=(math.radians(-14.0), 0.0, 0.0))

    for i in range(8):
        x = (-1.5 + (i % 4)) * 0.115
        z = 0.505 - (i // 4) * 0.135
        cylinder(f"Gauge{i}", (x, 0.730, z), 0.052, 0.020, cockpit, metal,
                 axis=(0.0, 1.0, 0.0), vertices=20)
        cylinder(f"GaugeFace{i}", (x, 0.722, z), 0.041, 0.018, cockpit, face,
                 axis=(0.0, 1.0, 0.0), vertices=20)
    cylinder("Compass", (0.0, 0.725, 0.62), 0.030, 0.022, cockpit, dark,
             axis=(0.0, 1.0, 0.0), vertices=16)

    # Telemetry needles; the runtime rotates these nodes every frame.
    needle_names = ("NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
                    "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil")
    for index, name in enumerate(needle_names):
        x = (-1.5 + (index % 4)) * 0.115
        z = 0.505 - (index // 4) * 0.135
        gauge_needle(name, (x, 0.709, z), 0.044, cockpit, mats["needle"])

    # Seat, cushions, armour, headrest pad and harness.
    box("SeatPan", (0.0, -0.32, 0.02), (0.44, 0.42, 0.08), cockpit, leather)
    box("SeatCushion", (0.0, -0.30, 0.075), (0.38, 0.34, 0.045), cockpit, leather)
    box("SeatBack", (0.0, -0.56, 0.30), (0.36, 0.09, 0.52), cockpit, leather)
    box("BackCushion", (0.0, -0.512, 0.32), (0.36, 0.045, 0.40), cockpit, leather)
    box("SeatArmour", (0.0, -0.63, 0.32), (0.36, 0.04, 0.58), cockpit, dark)
    box("Headrest", (0.0, -0.575, 0.625), (0.19, 0.10, 0.13), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"Harness{suffix}", (side * 0.11, -0.49, 0.36),
            (0.050, 0.030, 0.44), cockpit, harness,
            rotation=(math.radians(7.0), 0.0, 0.0))
        box(f"HarnessBuckle{suffix}", (side * 0.11, -0.455, 0.175),
            (0.075, 0.045, 0.055), cockpit, metal)
    box("LapBelt", (0.0, -0.40, 0.105), (0.36, 0.05, 0.045), cockpit, harness)
    box("HarnessAnchor", (0.0, -0.66, 0.58), (0.30, 0.03, 0.035), cockpit, metal)

    # Control column, grip, boot and pedals.
    cylinder_between("ControlColumn", (0.0, 0.42, -0.06), (0.0, 0.37, 0.25),
                     0.026, cockpit, metal)
    box("ControlBoot", (0.0, 0.42, -0.02), (0.11, 0.14, 0.08), cockpit, dark)
    box("ControlGrip", (0.0, 0.365, 0.295), (0.085, 0.11, 0.11), cockpit, dark)
    cylinder("ControlButton", (0.0, 0.345, 0.35), 0.012, 0.02, cockpit, metal,
             axis=(0.0, 0.0, 1.0), vertices=10)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"Pedal{suffix}", (side * 0.17, 0.755, -0.035),
            (0.15, 0.055, 0.19), cockpit, metal,
            rotation=(math.radians(18.0), 0.0, 0.0))

    # Throttle quadrant on the left wall, friction lever and grip.
    box("ThrottleBase", (-0.29, 0.48, 0.18), (0.10, 0.34, 0.07), cockpit, dark)
    cylinder_between("ThrottleLever", (-0.29, 0.50, 0.20),
                     (-0.29, 0.42, 0.34), 0.018, cockpit, metal)
    box("ThrottleGrip", (-0.29, 0.405, 0.365), (0.045, 0.075, 0.045),
        cockpit, dark)
    box("MixtureBase", (-0.29, 0.30, 0.17), (0.07, 0.16, 0.05), cockpit, dark)
    box("MixtureGrip", (-0.29, 0.26, 0.23), (0.045, 0.06, 0.035), cockpit, dark)

    # Reflector gunsight with a sun shade and mounting arm.
    box("GunsightBase", (0.0, 0.72, 0.57), (0.13, 0.14, 0.08), cockpit, dark)
    box("GunsightArm", (0.0, 0.70, 0.61), (0.05, 0.06, 0.08), cockpit, metal)
    box("GunsightGlass", (0.0, 0.68, 0.68), (0.16, 0.012, 0.13), cockpit,
        mats["glass"])
    box("GunsightShade", (0.0, 0.665, 0.72), (0.18, 0.09, 0.025), cockpit, dark)

    # Map pocket on the right wall.
    box("MapPocket", (0.32, -0.42, 0.20), (0.02, 0.26, 0.20), cockpit, interior)


def fuselage_surface_point(y: float, angle: float, offset: float = 1.002):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c = math.cos(angle)
    s = math.sin(angle)
    n = upper_exponent(y) if s >= 0.0 else 2.35
    power = 2.0 / n
    radius = (z_top - mid) if s >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(s) ** power, s)
    return x, y, z


def fuselage_side_x(y: float, z: float, side: float, offset: float = 0.008):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = upper_exponent(y), max(1e-6, z_top - mid)
    else:
        n, radius = 2.35, max(1e-6, mid - z_bottom)
    t = min(1.0, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t**n) ** (1.0 / n))
    return side * (x + offset)


def disc_mesh(name, center, ring_points, collection, mat):
    verts = [center] + list(ring_points)
    n = len(ring_points)
    faces = [(0, i + 1, (i + 1) % n + 1) for i in range(n)]
    return mesh_object(name, verts, faces, collection, mat, smooth=False)


def star_ring(radius: float) -> list[tuple[float, float]]:
    points = []
    for index in range(10):
        angle = -0.5 * math.pi + index * math.pi / 5.0
        r = radius if index % 2 == 0 else radius * 0.40
        points.append((r * math.cos(angle), r * math.sin(angle)))
    return points


def build_star_bar_fuselage(name, center_y, center_z, radius, side, exterior, mats):
    segments = 28
    offset = 0.006
    center = (fuselage_side_x(center_y, center_z, side, offset), center_y, center_z)
    ring = []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        y = center_y + radius * math.cos(a)
        z = center_z + radius * math.sin(a)
        ring.append((fuselage_side_x(y, z, side, offset), y, z))
    disc_mesh(f"{name}_blue", center, ring, exterior, mats["roundel_blue"])

    star_offset = 0.012
    star = star_ring(radius * 0.76)
    verts = [(fuselage_side_x(center_y, center_z, side, star_offset), center_y, center_z)]
    verts += [(fuselage_side_x(center_y + px, center_z + py, side, star_offset),
               center_y + px, center_z + py) for px, py in star]
    faces = [(0, 1 + i, 1 + (i + 1) % 10) for i in range(10)]
    mesh_object(f"{name}_star", verts, faces, exterior, mats["roundel_white"],
                smooth=False)

    bar_h = radius * 0.27
    bar_l = radius * 1.05
    for sign in (-1.0, 1.0):
        y0 = center_y + sign * radius * 0.95
        y1 = y0 + sign * bar_l
        quad = [(y0, center_z - bar_h * 0.5), (y1, center_z - bar_h * 0.5),
                (y1, center_z + bar_h * 0.5), (y0, center_z + bar_h * 0.5)]
        bar = [(fuselage_side_x(y, z, side, star_offset), y, z) for y, z in quad]
        mesh_object(f"{name}_bar{sign:+.0f}", bar, [(0, 1, 2, 3)], exterior,
                    mats["roundel_white"], smooth=False)


def build_star_bar_wing(name, center_x, center_y, radius, upper, exterior, mats):
    segments = 28
    span_half = SPAN_HALF

    def surface_z(x, y):
        t = max(-1.0, min(1.0, x / span_half))
        _, chord, le_y, _ = wing_planform(t)
        c = max(0.0, min(1.0, (le_y - y) / max(chord, 1e-6)))
        return wing_point(t, c, upper)

    def lift(z):
        return z + (0.010 if upper else -0.010)

    offset = 0.014
    p = surface_z(center_x, center_y)
    center = (center_x, center_y, lift(p[2]))
    ring = []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        x = center_x + radius * math.cos(a)
        y = center_y + radius * math.sin(a)
        ring.append((x, y, lift(surface_z(x, y)[2])))
    disc_mesh(f"{name}_blue", center, ring, exterior, mats["roundel_blue"])

    star = star_ring(radius * 0.76)
    star_offset = 0.018
    verts = [(center_x, center_y, lift(surface_z(center_x, center_y)[2]) + (star_offset if upper else -star_offset))]
    for px, py in star:
        x = center_x + px
        y = center_y + py
        verts.append((x, y, lift(surface_z(x, y)[2]) + (star_offset if upper else -star_offset)))
    faces = [(0, 1 + i, 1 + (i + 1) % 10) for i in range(10)]
    mesh_object(f"{name}_star", verts, faces, exterior, mats["roundel_white"],
                smooth=False)

    bar_h = radius * 0.27
    bar_l = radius * 1.05
    for sign in (-1.0, 1.0):
        x0 = center_x + sign * radius * 0.95
        x1 = x0 + sign * bar_l
        quad = [(x0, center_y - bar_h * 0.5), (x1, center_y - bar_h * 0.5),
                (x1, center_y + bar_h * 0.5), (x0, center_y + bar_h * 0.5)]
        bar = [(x, y, lift(surface_z(x, y)[2]) + (star_offset if upper else -star_offset))
               for x, y in quad]
        mesh_object(f"{name}_bar{sign:+.0f}", bar, [(0, 1, 2, 3)], exterior,
                    mats["roundel_white"], smooth=False)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    # Fuselage frame stations.
    for y in (3.60, 3.05, 2.50, 1.95, 1.42, 0.90, 0.30, -0.30, -0.90,
              -1.50, -2.10, -2.70, -3.30, -3.90, -4.35):
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 28.0, 1.004)
                  for i in range(28)]
        tube_from_points(f"PanelFrame{y:.1f}", points, 0.0035, exterior, line, resolution=0)
        rivet_strip(f"RivetsFrame{y:.1f}", points, exterior, line, radius=0.005)

    # Fuselage longitudinal seams.
    y_values = [3.70 - 0.18 * i for i in range(47)]
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5,
                  math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
        points = [fuselage_surface_point(y, angle, 1.004)
                  for y in y_values if y <= _y(SPINNER_BACK_S) - 0.05
                  and y >= _y(FUSELAGE_END_S) + 0.15]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.0030, exterior, line, resolution=0)
        rivet_strip(f"RivetsLongitude{angle:.2f}", points, exterior, line, radius=0.005)

    # Wing ribs (chordwise) and spanwise joints, both surfaces.
    for t in (-0.90, -0.70, -0.50, -0.30, -0.10, 0.10, 0.30, 0.50, 0.70, 0.90):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.0030, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingRib{t:+.2f}{upper}", points, exterior, line, radius=0.005)
    for c in (0.20, 0.50, 0.80):
        for upper in (True, False):
            points = [wing_point(-0.96 + 1.92 * i / 14.0, c, upper) for i in range(15)]
            tube_from_points(f"WingSpan{c:.2f}{upper}", points, 0.0030, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingSpan{c:.2f}{upper}", points, exterior, line, radius=0.005)

    # Tailplane ribs.
    for t in (-0.80, -0.40, 0.40, 0.80):
        for upper in (True, False):
            points = []
            x = TAIL_SPAN_HALF * t
            le_y, te_y = tail_edges(x)
            chord = le_y - te_y
            for i in range(1, 7):
                c = i / 7.0
                dz = naca_offset(0.0, 0.4, TAIL_THICKNESS, c)[1] * chord
                points.append((x, le_y - c * chord, TAIL_Z + (dz if upper else -dz)))
            tube_from_points(f"TailRib{t:+.2f}{upper}", points, 0.0030, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsTailRib{t:+.2f}{upper}", points, exterior, line, radius=0.005)

    # US star-and-bar markings: fuselage sides, upper and lower wings.
    # USAAF practice 1943-45: both fuselage sides behind the scoop exit, upper
    # port wing and lower starboard wing only.
    star_y = _y(7.05)
    width, top, bottom, mid = fuselage_station_at(star_y)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        build_star_bar_fuselage(f"StarBarFuselage{suffix}", star_y, 0.5 * (top + bottom),
                                0.36, side, exterior, mats)
    le, te = WING.edges(3.30)
    build_star_bar_wing("StarBarWingTopL", -3.30, 0.5 * (le + te), 0.46, True, exterior, mats)
    build_star_bar_wing("StarBarWingBottomR", 3.30, 0.5 * (le + te), 0.46, False,
                        exterior, mats)


def build_details(exterior, mats):
    metal = mats["metal"]
    dark = mats["dark"]
    intake = mats["intake"]

    # Exhaust stacks: six fishtail stubs per side on the Merlin nose (drawing:
    # 1.14-2.08 m aft of the spinner tip, just above the thrust line).
    for side in (-1.0, 1.0):
        for i in range(6):
            y = _y(1.22) - i * 0.165
            z = THRUST_Z + 0.09
            base = fuselage_side_x(y, z, side, -0.02)
            cylinder_between(
                f"Exhaust{side:+.0f}_{i}",
                (base, y + 0.06, z),
                (base + side * 0.10, y - 0.10, z - 0.02),
                0.034, exterior, dark, vertices=10,
            )

    # Belly radiator scoop: the drawing's lower outline from the intake lip to
    # where it fairs into the rear fuselage. The intake stands 5 cm proud of the
    # fuselage (boundary-layer gap), then the duct merges with the belly.
    scoop_rings = []
    count = 10
    for i in range(count + 1):
        sta = SCOOP_INTAKE_S + (SCOOP_END_S - SCOOP_INTAKE_S) * (i / count) ** 1.1
        y = _y(sta)
        bottom = SCOOP_BOTTOM(y)
        f = (sta - SCOOP_INTAKE_S) / (SCOOP_END_S - SCOOP_INTAKE_S)
        top = FUSELAGE_BOTTOM(y) + (-0.05 if sta < SCOOP_INTAKE_S + 0.25 else 0.08)
        bottom = min(bottom, top - 0.04)
        hw = 0.24 + 0.20 * math.sin(math.pi * min(1.0, f / 0.75) * 0.5) - 0.30 * max(0.0, f - 0.75) / 0.25
        scoop_rings.append(superellipse(y, max(hw, 0.08), top, bottom, count=24, exponent=2.6))
    loft("RadiatorBath", scoop_rings, exterior, mats["airframe"], cap_start=False,
         cap_end=True, split_angle_deg=40.0)
    intake_y = _y(SCOOP_INTAKE_S) - 0.005
    i_top = FUSELAGE_BOTTOM(intake_y) - 0.07
    i_bottom = SCOOP_BOTTOM(intake_y) + 0.02
    disc_mesh("RadiatorIntake", (0.0, intake_y, 0.5 * (i_top + i_bottom)),
              superellipse(intake_y, 0.21, i_top, i_bottom, count=24, exponent=2.6),
              exterior, intake)
    # Exit door at the rear underside of the scoop, hinged at the top.
    flap_y = _y(6.45)
    box("RadiatorFlap", (0.0, flap_y, SCOOP_BOTTOM(flap_y) + 0.12), (0.36, 0.030, 0.30),
        exterior, metal, rotation=(math.radians(38.0), 0.0, 0.0))

    # Six .50 cal gun ports in the wing leading edges (three per wing), flush.
    for side in (-1.0, 1.0):
        for x in (2.05, 2.25, 2.45):
            t = abs(x) / SPAN_HALF
            _, chord, le_y, z_center = wing_planform(t)
            z = z_center - 0.015
            cylinder_between(
                f"Gun{side:+.0f}_{x:.2f}",
                (side * x, le_y - 0.015, z),
                (side * x, le_y + 0.075, z),
                0.026, exterior, dark, vertices=10,
            )

    # Pitot under the left wing, mounted on a short mast below the wing.
    # Pitot under the starboard wing on a short mast.
    pitot_y = WING.edges(3.60)[0] - 0.55
    pz = wing_lower_z(3.60, pitot_y)
    cylinder_between("PitotMast", (3.60, pitot_y, pz + 0.02), (3.60, pitot_y, pz - 0.14),
                     0.016, exterior, metal, vertices=8)
    cylinder_between("Pitot", (3.60, pitot_y, pz - 0.14), (3.60, pitot_y + 0.70, pz - 0.14),
                     0.014, exterior, metal, vertices=8)
    # Antenna mast behind the canopy (drawing: 6.67 m aft of the spinner tip).
    mast_y = _y(6.67)
    mast_top = max(z for z, le, te in BP.fin_outline(mast_y - 0.1, mast_y + 0.1, 0.0)
                   if te <= mast_y + 0.08 and le >= mast_y - 0.08)
    tapered_tube_p51("AntennaMast", (0.0, mast_y + 0.03, FUSELAGE_TOP(mast_y) - 0.02),
                     (0.0, mast_y - 0.02, mast_top), 0.020, 0.007, exterior, dark)


def tapered_tube_p51(name, p0, p1, r0, r1, collection, mat, segments=8):
    """Tapered tube between two points (loft of rings around the axis)."""
    a = Vector(p0)
    b = Vector(p1)
    axis = b - a
    direction = axis.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(direction.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = direction.cross(ref).normalized()
    v = direction.cross(u).normalized()
    rings = []
    for t, radius in ((0.0, r0), (1.0, r1)):
        centre = a + axis * t
        rings.append([tuple(centre + (u * math.cos(2.0 * math.pi * i / segments)
                                      + v * math.sin(2.0 * math.pi * i / segments)) * radius)
                      for i in range(segments)])
    return loft(name, rings, collection, mat, cap_start=True, cap_end=True,
                split_angle_deg=40.0)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def assign_underside(exterior, underside):
    """Give downward-facing airframe polygons the medium-sea-grey underside."""
    for obj in collection_objects(exterior):
        if obj.type != "MESH":
            continue
        names = [slot.material.name if slot.material else "" for slot in obj.material_slots]
        if "airframe" not in names:
            continue
        if underside.name not in names:
            obj.data.materials.append(underside)
            underside_index = len(obj.data.materials) - 1
        else:
            underside_index = names.index(underside.name)

        matrix = obj.matrix_world
        normal_matrix = matrix.to_3x3()
        for polygon in obj.data.polygons:
            center = matrix @ polygon.center
            normal = (normal_matrix @ polygon.normal).normalized()
            if normal.z < -0.22:
                polygon.material_index = underside_index


def consolidate(exterior, cockpit):
    """Merge static meshes into a few draw calls, keeping animated nodes separate."""
    protected = set()
    roots = [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail", "Canopy",
        "FuselageFront", "FuselageCenter", "FuselageRear",
    ]
    for name in roots:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            protected.update(id(part) for part in descendants(obj))

    static = [
        obj for obj in collection_objects(exterior)
        if obj.type == "MESH" and id(obj) not in protected
    ]
    join_meshes("ExteriorStatic", static, exterior)

    cockpit_root = bpy.data.objects.get("CockpitInterior")
    if cockpit_root is not None:
        cockpit_meshes = [obj for obj in descendants(cockpit_root)
                              if obj.type == "MESH" and not obj.name.startswith("Needle")]
        join_meshes("CockpitStatic", cockpit_meshes, cockpit)
        # Soften the box-built interior; the modifier is applied on GLB export
        # and stays visible in the source scene for review.
        cockpit_static = bpy.data.objects.get("CockpitStatic")
        if cockpit_static is not None:
            bevel = cockpit_static.modifiers.new("CockpitBevel", "BEVEL")
            bevel.width = 0.004
            bevel.segments = 2
            bevel.limit_method = "ANGLE"
            bevel.angle_limit = math.radians(40.0)


METAL_ORM_SCRIPT = """
import sys
import numpy as np
from PIL import Image
albedo = np.asarray(Image.open(sys.argv[1]).convert("RGB"), np.float32)
lum = albedo.mean(axis=2)
sat = albedo.max(axis=2) - albedo.min(axis=2)
# Bare aluminium: bright and unsaturated. Paint (olive-drab anti-glare panel):
# dielectric and rougher. Wartime natural metal is dull, not a mirror: keep the
# metal roughness near 0.54 so correct panel-line normals do not glare.
# Empty atlas texels stay paint.
metal = np.clip((lum - 110.0) / 30.0, 0.0, 1.0) * np.clip((40.0 - sat) / 20.0, 0.0, 1.0)
orm = np.zeros(albedo.shape, np.float32)
orm[..., 0] = 255.0
orm[..., 1] = 255.0 * (0.70 - 0.10 * metal)
orm[..., 2] = 255.0 * 0.80 * metal
Image.fromarray(orm.astype(np.uint8)).save(sys.argv[2], optimize=True)
"""


def write_metal_orm(albedo_path: str, orm_path: str) -> None:
    """Derive roughness/metallic from the baked natural-metal scheme."""
    import subprocess
    subprocess.run(["python3", "-c", METAL_ORM_SCRIPT, albedo_path, orm_path], check=True)


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "p51d-25", "model")
    source_dir = os.path.join(root, "art", "aircraft", "p51d-25")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")

    texture_dir = os.path.join(model_dir, "textures")
    paint_path = os.path.join(texture_dir, "p51d_paint_albedo.png")
    orm_path = os.path.join(texture_dir, "p51d_paint_orm.png")
    for target, seed in ((paint_path, "p51d_camo_albedo.png"), (orm_path, "p51d_camo_orm.png")):
        if not os.path.exists(target):
            # First build: the material needs an image to load before the bake
            # replaces it.
            import shutil
            shutil.copyfile(os.path.join(texture_dir, seed), target)
    mats = {
        "airframe": image_material(
            "airframe",
            paint_path,
            os.path.join(texture_dir, "p51d_camo_normal.png"),
            roughness=0.35,
            metallic=0.85,
            uv_scale=1.0,
            orm_path=orm_path,
        ),
        "airframe_solid": material("airframe_solid", (0.18, 0.20, 0.12), 0.62, 0.05),
        "metal": material("metal", (0.46, 0.48, 0.46), 0.32, 0.75),
        # Polished natural-metal spinner.
        "spinner": material("spinner", (0.62, 0.63, 0.64), 0.28, 0.90),
        "dark": material("dark", (0.055, 0.060, 0.055), 0.78, 0.15),
        "intake": material("intake", (0.020, 0.020, 0.020), 0.95, 0.0,
                           double_sided=True),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "glass": material("glass", (0.28, 0.36, 0.40), 0.05, 0.25, alpha=0.55,
                          double_sided=True),
        "interior": material("interior", (0.16, 0.20, 0.13), 0.80, 0.02),
        "leather": material("leather", (0.20, 0.10, 0.045), 0.88, 0.0),
        "harness": material("harness", (0.25, 0.22, 0.12), 0.92, 0.0),
        "gauge_face": material("gauge_face", (0.055, 0.070, 0.055), 0.55, 0.05),
        "needle": material("needle", (0.82, 0.82, 0.76), 0.45, 0.10),
        "panel_line": material("panel_line", (0.055, 0.060, 0.050), 0.90, 0.02),
        # Insignia Blue (sRGB 36/48/86) and Insignia White, linear.
        "roundel_blue": material("roundel_blue", (0.017, 0.030, 0.093), 0.62, 0.0,
                                 double_sided=True),
        "roundel_white": material("roundel_white", (0.76, 0.76, 0.72), 0.60, 0.0,
                                  double_sided=True),
        "roundel_red": material("roundel_red", (0.34, 0.021, 0.019), 0.62, 0.0,
                                double_sided=True),
        "underside": material("underside", (0.42, 0.44, 0.45), 0.62, 0.03),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.94, -0.56, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.56, 0.94, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.52, -0.10, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.10, 0.52, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_fin(exterior, mats["airframe"])
    build_gear(exterior, mats["metal"], mats["tyre"])
    build_propeller(exterior, mats["spinner"], mats["dark"])
    build_canopy(exterior, mats["glass"], mats["dark"], mats["airframe"])
    build_cockpit(cockpit, mats)
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)

    # Contract nodes used by the runtime.
    cockpit_root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    for obj in collection_objects(cockpit):
        if obj is not cockpit_root:
            parent_keep(obj, cockpit_root)
    empty("DamageSmokeAnchor", (0.0, 2.85, THRUST_Z + 0.12), exterior)

    consolidate(exterior, cockpit)

    # One shared atlas for every textured airframe mesh, then the bakes: panel
    # lines -> normal map, ambient occlusion, and the projected paint scheme.
    detail = split_detail(bpy.data.objects.get("ExteriorStatic"))
    painted = [obj for obj in textured_objects(collection_objects(exterior))
               if obj is not detail]
    atlas_unwrap(painted)
    others = [obj for obj in collection_objects(exterior) + collection_objects(cockpit)
              if obj.type == "MESH" and obj not in painted and obj is not detail]
    uv_unwrap_all(others)
    # The shared bake no longer exposes a ledge at the high-poly base (1 mm
    # sink), so the control surfaces 6 mm off the wing do not bake into the
    # wing normals and the normal map can use the same strength as the others.
    bake_atlas_normal(painted, detail,
                      os.path.join(texture_dir, "p51d_camo_normal.png"), size=4096,
                      blur_px=0.5)
    ao_path = os.path.join(texture_dir, "p51d_camo_ao.png")
    bake_atlas_ao(painted, ao_path)
    attach_occlusion(mats["airframe"], ao_path)
    bake_paint(painted, "p51d-25", paint_path, size=4096)
    weather(paint_path)
    write_metal_orm(paint_path, orm_path)
    # Bare metal mirrors every panel line. The bake is clean (1 mm sink, 4 px
    # margin), but at full strength the correct relief still reads as scratched
    # foil; 0.6 is the maximum that keeps the lines readable on 1944 natural
    # metal without the mirror effect. (The old 0.45 was compensating for the
    # 16 px bake margin bleeding between atlas islands.)
    for node in mats["airframe"].node_tree.nodes:
        if node.type == "NORMAL_MAP":
            node.inputs["Strength"].default_value = 0.6
    for path in (paint_path, orm_path):
        image = bpy.data.images.get(os.path.basename(path))
        if image is not None:
            image.reload()
            image.pack()

    # Metadata for the exporter / reviewer.
    scene = bpy.context.scene
    scene["aircraft_id"] = "p51d-25"
    scene["display_name"] = "North American P-51D-25 Mustang"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "P-51D-25, four-blade prop, bubble canopy, natural metal"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "p51d-25.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, "p51d-25_lod0.glb")
    objects = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, objects)

    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
