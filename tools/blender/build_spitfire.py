"""Build the Spitfire LF Mk IXc exterior from the CC0 outline and paint data.

Run:

    blender --background --python tools/blender/build_spitfire.py

Outputs:

    game/assets/aircraft/spitfire-mk9/model/spitfire-mk9_lod0.glb
    art/aircraft/spitfire-mk9/spitfire-mk9.blend
"""

from __future__ import annotations

import math
import os
import subprocess
import sys
import tempfile

import bpy
from mathutils import Vector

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
    superellipse,
    tube_from_points,
    uv_unwrap_all,
)
from aircraft_blueprint import Blueprint, Planform, span_stations  # noqa: E402
from build_spitfire_skin import sample_layout  # noqa: E402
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

SPAN = 11.23
SPAN_HALF = SPAN / 2.0
LENGTH = 9.47

# The drawing fixes every outline; the model frame needs only the spinner tip Y and
# the thrust-line Z. The thrust line sits 0.25 m above the CoG so the hood top is
# 0.18 m above the fixed cockpit eye point (0.72 m, Main.cs) and the wheels meet
# the sim gear contacts (aircraft.json).
SPINNER_TIP_Y = 4.37
THRUST_Z = 0.25
BP = Blueprint("spitfire-mk9", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


# Drawing stations (metres aft of the spinner tip) where the side/plan silhouette
# belongs to something other than the fuselage skin.
SPINNER_BACK_S = 0.62
WINDSCREEN_S = 3.62
HOOD_FRONT_S = 4.08
HOOD_REAR_S = 4.68
REAR_PANEL_END_S = 5.05
FAIRING_END_S = 5.40
# Cockpit sill: 0.14 m below the nose top line in the drawing; the hood stands
# 0.43 m above it.
SILL_Z = THRUST_Z + 0.24
FIN_LE_S = 8.02
RUDDER_HINGE_S = 8.92
FUSELAGE_END_S = 9.02

FUSELAGE_TOP = BP.top_curve(windows=[(_y(3.50), _y(FAIRING_END_S)),
                                     (_y(FIN_LE_S), _y(9.5))],
                            anchors=[(_y(WINDSCREEN_S), THRUST_Z + 0.38),
                                     (_y(HOOD_FRONT_S - 0.10), SILL_Z),
                                     (_y(REAR_PANEL_END_S), SILL_Z),
                                     (_y(FUSELAGE_END_S), 0.55)], radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(windows=[(_y(2.22), _y(4.35)),
                                           (_y(8.95), _y(9.5))],
                                  anchors=[(_y(FUSELAGE_END_S), -0.12)], radius=2)
FUSELAGE_HALF_WIDTH = BP.half_width_curve(windows=[(_y(1.22), _y(4.95)),
                                                   (_y(FIN_LE_S - 0.05), _y(9.5))],
                                          anchors=[(_y(FUSELAGE_END_S), 0.045)],
                                          radius=2)

# The drawing's top line over the glazing and the solid rear fairing.
CANOPY_TOP = BP.top_curve(radius=1)
FAIRING_TOP = BP.top_curve(windows=[(_y(5.15), _y(5.30))], radius=1)

WING_ROOT_Z = -0.46
WING_DIHEDRAL = math.radians(6.0)
WING_ROOT_THICKNESS = 0.132   # NACA 2213 at the root
WING_TIP_THICKNESS = 0.094    # NACA 2209.4 at the tip
WING_ROOT_CAMBER = 0.02
WING_ROOT_X = 0.62
WING = Planform(BP.planform(y_min=-0.7, y_max=2.6, x_min=WING_ROOT_X), WING_ROOT_X,
                SPAN_HALF)

TAIL_Z = THRUST_Z + 0.065
TAIL_THICKNESS = 0.08
TAIL = Planform(BP.planform(y_min=-5.0, y_max=-3.45, x_min=0.30), 0.30,
                max(x for x, _, _ in BP.planform(y_min=-5.0, y_max=-3.45, x_min=0.30)))
TAIL_SPAN_HALF = TAIL.tip_x

PROP_Y = 4.00
PROP_RADIUS = 1.64

FUSELAGE_RADIAL_SEGMENTS = 32


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------


def tapered_tube(name, p0, p1, r0, r1, collection, mat, segments=12):
    """Tapered tube from p0 to p1 (loft of two circles)."""
    a = Vector(p0)
    b = Vector(p1)
    axis = (b - a)
    length = axis.length
    direction = axis / length
    # Build a local frame perpendicular to the axis.
    ref = Vector((0.0, 0.0, 1.0)) if abs(direction.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = direction.cross(ref).normalized()
    v = direction.cross(u).normalized()
    rings = []
    for t, radius in ((0.0, r0), (0.55, (r0 + r1) * 0.5), (1.0, r1)):
        center = a + axis * t
        ring = [
            tuple(center + (u * math.cos(2.0 * math.pi * i / segments)
                            + v * math.sin(2.0 * math.pi * i / segments)) * radius)
            for i in range(segments)
        ]
        rings.append(ring)
    return loft(name, rings, collection, mat, cap_start=True, cap_end=True,
                split_angle_deg=40.0)


def rounded_rect_ring(y, cx, cz, half_w, half_h, corner, count=6):
    """Rounded-rectangle ring in the XZ plane at station *y* (for baths/scoops)."""
    hw = half_w - corner
    hh = half_h - corner
    corners = [
        (cx + hw, cz + hh, 0.0),
        (cx - hw, cz + hh, 0.5 * math.pi),
        (cx - hw, cz - hh, math.pi),
        (cx + hw, cz - hh, 1.5 * math.pi),
    ]
    ring = []
    per = max(2, count // 4 + 1)
    for cx0, cz0, start in corners:
        for i in range(per):
            a = start + (0.5 * math.pi) * i / (per - 1)
            ring.append((cx0 + corner * math.cos(a), y, cz0 + corner * math.sin(a)))
    return ring


def arc_ring(y, cx, cz, radius_x, radius_z, start_deg, end_deg, count=18, flatten_top=True):
    """Elliptical arc in the XZ plane at station *y* (for the chin intake)."""
    ring = []
    for i in range(count):
        a = math.radians(start_deg + (end_deg - start_deg) * i / (count - 1))
        ring.append((cx + radius_x * math.cos(a), y, cz + radius_z * math.sin(a)))
    return ring


def fuselage_station_at(y: float):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    # The Merlin cowling is broadest at the cylinder banks, near the thrust
    # line; aft of the cockpit the breadth moves to mid-depth.
    blend = min(1.0, max(0.0, (BP.s(y) - 3.0) / 3.0))
    breadth = THRUST_Z + 0.05 + blend * (0.5 * (top + bottom) - THRUST_Z - 0.05)
    breadth = min(max(breadth, bottom + 0.2 * (top - bottom)), bottom + 0.8 * (top - bottom))
    return width, top, bottom, breadth


def section_ring(y: float, segments: int = FUSELAGE_RADIAL_SEGMENTS):
    return [fuselage_surface_point(y,i*math.tau/segments,1.) for i in range(segments)]


def upper_exponent(y: float) -> float:
    """Round crown everywhere except the cockpit, where the sides run up to a sill."""
    s = BP.s(y)
    inside = min(s - (WINDSCREEN_S + 0.05), (REAR_PANEL_END_S + 0.10) - s)
    f = max(0.0, min(1.0, inside / 0.25))
    return 2.15 + f * (4.5 - 2.15)


def fuselage_ys(y_start: float, y_end: float, step: float = 0.16) -> list[float]:
    count = max(2, int(math.ceil(abs(y_start - y_end) / step)) + 1)
    return [y_start + (y_end - y_start) * i / (count - 1) for i in range(count)]


def build_fuselage(exterior, mat):
    """Split the fuselage so cockpit view can hide only the centre skin."""
    front_y = _y(SPINNER_BACK_S)
    end_y = _y(FUSELAGE_END_S)
    front = loft("FuselageFront", [section_ring(y,48) for y in fuselage_ys(front_y, 1.50,.095)],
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
    if abs(x) > WING.xs[-1]:
        # Close the elliptical tip onto its mid-chord point.
        mid = 0.5 * (le_y + te_y)
        f = math.sqrt(max(0.0,(SPAN_HALF-abs(x))/(SPAN_HALF-WING.xs[-1])))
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
    twist = math.radians(-2.0) * (abs(t) ** 1.5)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 22)]
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        thickness = wing_thickness(t)
        twist = math.radians(-2.0) * (abs(t) ** 1.5)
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

    span_stations = [t0 + (t1 - t0) * i / 8.0 for i in range(9)]
    rings = []
    for t in span_stations:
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
    if abs(x) < .31:
        # The elevators have a diagonal rudder clearance notch. The plan's
        # innermost run includes the rudder itself; do not loft it as elevator.
        te_y = _y(8.76 + abs(x)*(.47/.31))
    a = abs(x) / TAIL_SPAN_HALF
    if a > 0.97:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.03)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return le_y, te_y


def build_tail(exterior, mat):
    # Tailplane: symmetric section, span along X, elliptical outline from the drawing.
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
        x0, x1 = side * 0.10, side * 0.95 * TAIL_SPAN_HALF
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        hinge = (x_mid, le_mid - 0.70 * (le_mid - te_mid), TAIL_Z)
        rings = []
        for i in range(9):
            x = x0 + (x1 - x0) * i / 8.0
            le_y, te_y = tail_edges(x)
            chord = max(le_y - te_y, 0.004)
            # Take the upper and lower surfaces at 70% and 100% chord.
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


def build_fin(exterior, mat):
    """Build the fin and rudder from shared sections of one airfoil.

    The outline is the drawing's side view above the tail cone; below the spine
    the fin root is buried in the fuselage and the rudder runs down to the tail
    post. Both rings contain exactly the same two points at the hinge, so the
    control-surface seam shows without an air gap.
    """
    hinge_y = _y(RUDDER_HINGE_S)
    outline = BP.fin_outline(y_min=_y(9.6), y_max=_y(FIN_LE_S - 0.1),
                             z_min=FUSELAGE_TOP(_y(8.6)) - 0.05, radius=2)
    root_z = FUSELAGE_BOTTOM(hinge_y) + 0.04
    top_z = outline[-1][0]
    stations = []
    z_levels = [root_z + (top_z - root_z) * math.sin(0.5 * math.pi * i / 16.0)
                for i in range(17)]
    zs = [z for z, _, _ in outline]
    aft = sorted((row["z"]+BP.dz, BP.y(max(te for _,te in row["runs"])))
                 for row in BP.data["side"]["rows"] if row["runs"])
    for z in z_levels[:-1]:
        if z < outline[0][0]:
            # Below the spine: only the rudder's trailing edge is outside the skin.
            k = next(k for k in range(1,len(aft)) if aft[k][0] >= z)
            (z0,te0),(z1,te1) = aft[k-1:k+1]
            te = te0 + (te1-te0)*(z-z0)/(z1-z0)
            le = hinge_y + 0.45
        else:
            i = max(0, min(len(zs) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
            f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
            le = outline[i][1] + (outline[i + 1][1] - outline[i][1]) * f
            te = outline[i][2] + (outline[i + 1][2] - outline[i][2]) * f
        stations.append((z, le, te))
    # Close the rounded top onto a short chord around the hinge line.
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


def build_gear(exterior, metal, tyre, dark):
    # Wheels stay on the sim gear contacts (aircraft.json); the legs reach up to
    # the wing's lower skin wherever the drawing puts it.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        top_z = wing_lower_z(side * 0.85, 0.85) + 0.03
        pivot = empty(f"GearMain{suffix}", (side * 0.85, 0.85, top_z), exterior)
        # PH-OUQ_15: the narrow, cranked spat covers the outer leg but leaves
        # the hub exposed. Keep the existing tyre contact and animation pivot.
        parts = [cylinder_between(
            f"GearLeg{suffix}",
            (side * 0.85, 0.85, top_z),
            (side * 0.91, 0.93, -0.88),
            0.040,
            exterior,
            metal,
        )]
        parts.append(cylinder_between(
            f"GearOleo{suffix}",
            (side * 0.91, 0.93, -0.84),
            (side * 0.95, 0.98, -1.17),
            0.026,
            exterior,
            metal,
        ))
        parts.append(cylinder_between(
            f"GearAxle{suffix}",
            (side * 0.84, 0.98, -1.17),
            (side * 1.06, 0.98, -1.17),
            0.030,
            exterior,
            metal,
        ))
        scissor_a = (side * 0.90, 0.955, -0.64)
        scissor_b = (side * 0.91, 1.065, -0.75)
        scissor_c = (side * 0.927, 0.975, -0.88)
        parts.append(cylinder_between(f"GearScissorUpper{suffix}", scissor_a, scissor_b,
                                      0.018, exterior, metal, vertices=12))
        parts.append(cylinder_between(f"GearScissorLower{suffix}", scissor_b, scissor_c,
                                      0.018, exterior, metal, vertices=12))
        parts.append(cylinder("OleoKnuckle"+suffix, scissor_b, .026, .057, exterior,
                              metal, axis=(1,0,0), vertices=16))
        parts.append(cylinder_between("OleoGland"+suffix, (side*.908,.929,-.83),
                                      (side*.913,.934,-.87), .049, exterior, dark))
        parts.append(tube_from_points(
            f"GearBrakeLine{suffix}",
            [(side*.809,.82,top_z-.04),(side*.837,.87,-.66),(side*.843,.865,-.81),
             (side*.817,.885,-.9),(side*.811,.939,-1.02),(side*.829,.98,-1.15)],
            .009, exterior, dark, resolution=1))

        wheel_center = (side * 0.95, 0.98, -1.17)
        tyre_rings = []
        for dx, r in ((-.098,.174),(-.104,.219),(-.099,.267),(-.080,.306),
                      (-.050,.325),(-.023,.330),(.023,.330),(.050,.325),
                      (.080,.306),(.099,.267),(.104,.219),(.098,.174)):
            tyre_rings.append([(wheel_center[0] + dx, .98 + r*math.cos(a*math.tau/80),
                                -1.17 + r*math.sin(a*math.tau/80)) for a in range(80)])
        parts.append(loft(f"GearWheel{suffix}", tyre_rings, exterior, tyre))
        rows = []
        for x,y,z,w in ((.88,.85,top_z,.12),(.91,.89,-.62,.13),
                        (.97,.94,-.85,.13),(1.065,.97,-.93,.155),
                        (1.078,.98,-1.03,.115)):
            rows.append([(side*(x-.008), y-w, z),(side*x, y-w,z),
                         (side*(x+.022),y,z),(side*x,y+w,z),(side*(x-.008),y+w,z)])
        parts.append(loft(f"LegCover{suffix}",rows,exterior,bpy.data.materials["underside"]))
        parts.append(cylinder(
            f"GearHub{suffix}", wheel_center, 0.19, 0.206, exterior, metal,
            axis=(1.0, 0.0, 0.0), vertices=64))
        # Inboard brake drum, the face seen from below the opposite wing.
        for dx, rad, depth, finish in ((-.108,.145,.016,dark),(-.12,.112,.018,metal),
                                       (-.135,.069,.018,dark),(-.147,.045,.02,metal)):
            parts.append(cylinder("BrakeDrum"+suffix,(side*(.95+dx),.98,-1.17),
                                  rad,depth,exterior,finish,axis=(1,0,0),vertices=40))
        parts.append(cylinder(
            f"GearHubCentre{suffix}", wheel_center, 0.072, 0.220, exterior, dark,
            axis=(1.0, 0.0, 0.0), vertices=16))
        for index in range(5):
            angle = 2.0 * math.pi * index / 5.0
            bolt_center = (side * 1.055, 0.98 + 0.125 * math.cos(angle),
                           -1.17 + 0.125 * math.sin(angle))
            parts.append(cylinder(
                f"GearHubRecess{suffix}{index}", bolt_center, 0.041, 0.005,
                exterior, dark, axis=(1.0, 0.0, 0.0), vertices=16))
            bolt = (side*1.064,.98+.081*math.cos(angle),-1.17+.081*math.sin(angle))
            parts.append(cylinder(f"GearHubBolt{suffix}{index}",bolt,.011,.014,exterior,
                                  metal,axis=(1.,0.,0.),vertices=6))
            parts.append(cylinder("DrumNut"+suffix,(side*.818,.98+.09*math.cos(angle),
                                  -1.17+.09*math.sin(angle)),.014,.016,exterior,
                                  dark,axis=(1,0,0),vertices=6))
        parts.append(cylinder(f"GearDustCap{suffix}",(side*1.069,.98,-1.17),.053,.023,
                              exterior,metal,axis=(1.,0.,0.),vertices=24))
        parent_keep(join_meshes(f"GearAssembly{suffix}", parts, exterior), pivot)

    tail_top = FUSELAGE_BOTTOM(-4.70) + 0.04
    tail_pivot = empty("GearTail", (0.0, -4.70, tail_top), exterior)
    tail_parts = [cylinder_between(
        "GearTailLeg", (0.0, -4.70, tail_top), (0.0, -4.86, -0.22),
        0.032, exterior, metal)]
    for side in (-1.0, 1.0):
        tail_parts.append(cylinder_between(
            f"GearTailFork{side:+.0f}", (side * 0.065, -4.86, -0.23),
            (side * 0.065, -4.90, -0.29), 0.014, exterior, metal, vertices=10))
    tail_parts.append(cylinder_between(
        "GearTailAxle", (-0.09, -4.90, -0.26), (0.09, -4.90, -0.26),
        0.022, exterior, metal, vertices=12))
    tail_parts.append(cylinder(
        "GearTailWheel", (0.0, -4.90, -0.26), 0.15, 0.10, exterior, tyre,
        axis=(1.0, 0.0, 0.0), vertices=18))
    for part in tail_parts:
        parent_keep(part, tail_pivot)


def build_propeller(exterior, metal, dark):
    # Spinner: the drawing's pointed Rotol cone, base matched to the cowl.
    spinner_width = BP.half_width_curve(radius=1)
    rings = []
    for i in range(9):
        f = i / 8.0
        sta = SPINNER_BACK_S * (1.0 - f) ** 1.15 + 0.004
        y = _y(sta)
        radius = max(0.006, spinner_width(y)) if i < 8 else 0.006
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
        stations = [0.28, 0.50, 0.80, 1.10, 1.35, 1.55, 1.63, 1.66]
        tip_chords = [0.22, 0.29, 0.36, 0.36, 0.31, 0.22, 0.115, 0.025]
        ring_indices = []
        for r, chord in zip(stations, tip_chords):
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
    blades.data.materials.append(bpy.data.materials["tip_yellow"])
    for face in blades.data.polygons:
        if math.hypot(face.center.x, face.center.z) > 1.55:
            face.material_index = 1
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


def canopy_profile(y: float) -> tuple[float, float]:
    """(half width, top z) of the glazing at a station, from the drawing's top line."""
    s = BP.s(y)
    top = CANOPY_TOP(y)
    # Windscreen narrows to its flat front panel; the blown Malcolm hood bulges
    # to nearly the full cockpit width and tucks in at the rear bow.
    if s < HOOD_FRONT_S:
        f = (s - WINDSCREEN_S) / (HOOD_FRONT_S - WINDSCREEN_S)
        width = 0.24 + 0.15 * math.sin(0.5 * math.pi * max(0.0, min(1.0, f)))
    else:
        f = (s - HOOD_FRONT_S) / (HOOD_REAR_S - HOOD_FRONT_S)
        width = 0.39 + 0.035 * math.sin(math.pi * min(1.0, f)) - 0.05 * max(0.0, f - 0.8) / 0.2
    return width, top


def build_canopy(exterior, glass, frame, airframe):
    # Malcolm hood: a framed windscreen and a short blown sliding section. The
    # glass ends at the rear bow; the spine aft of it is solid with the small
    # rear-view panels, not a teardrop extension of the glazing.
    bow, rear = _y(HOOD_FRONT_S), _y(HOOD_REAR_S)
    ys = [rear + (bow - rear) * i / 13 for i in range(14)]
    rings = [canopy_ring(y, *canopy_profile(y), base=.484, count=33, exponent=2.15)
             for y in ys]

    def skin(name, rows):
        n = len(rows[0])
        return mesh_object(name, [v for row in rows for v in row],
                           [(i*n+j, i*n+j+1, (i+1)*n+j+1, (i+1)*n+j)
                            for i in range(len(rows)-1) for j in range(n-1)],
                           exterior, glass, smooth=True)

    panes = [skin("SlidingHood", rings)]
    corners = [Vector(p) for p in ((-.157,.735,.609), (.157,.735,.609),
                                   (.113,bow+.031,.873), (-.113,bow+.031,.873))]
    panes.append(mesh_object("FlatArmour", corners, [(0,1,2,3)], exterior, glass))
    tube_from_points("CanopyFrameArmour", corners + corners[:1], .011, exterior, frame)
    for label, section in (("Rear", rings[0]), ("Bow", rings[-1])):
        tube_from_points("CanopyFrame" + label, section, .011, exterior, frame)

    crowns = []
    for sign, side in ((1,"R"), (-1,"L")):
        foot, top = (corners[1], corners[2]) if sign > 0 else (corners[0], corners[3])
        # Match the accepted cockpit's quarter-to-bow intersection before
        # reducing its tessellation for the exterior.
        dense = canopy_ring(bow, *canopy_profile(bow), base=.484, count=97, exponent=2.15)
        half = dense[:49] if sign > 0 else dense[::-1][:49]
        end = min(range(len(half)), key=lambda j: abs(half[j][0] - top.x))
        idx = list(range(0, end, 3)) + [end]
        rows = []
        for i in range(9):
            t = i / 8
            rows.append([foot.lerp(top,j/end).lerp(Vector(half[j]),t)
                         + Vector((sign*.039*math.sin(math.pi*t)*math.sin(math.pi*j/end),0,0))
                         for j in idx])
        panes.append(skin("Quarter"+side, rows))
        crowns.append(rows[-1][-1])
        tube_from_points("CanopyFrameSill"+side, [r[0] for r in rows], .010, exterior, frame)
        tube_from_points("CanopyFrameShoulder"+side, [r[-1] for r in rows], .009, exterior, frame)
        tube_from_points("CanopyRail"+side, [r[0 if sign > 0 else -1] for r in rings],
                         .010, exterior, frame)
    crown = [p for p in rings[-1] if abs(p[0]) < crowns[0].x]
    panes.append(mesh_object("CrownPane", [corners[3],corners[2],crowns[0],*crown,crowns[1]],
                             [tuple(range(4+len(crown)))], exterior, glass))
    join_meshes("Canopy", panes, exterior)
    cylinder_between("CanopyFrameMirrorStem",(0,bow+.02,.878),(0,bow+.038,.938),
                     .008,exterior,frame)
    box("CanopyFrameMirror", (0,bow+.027,.943), (.13,.032,.056), exterior, frame)
    box("CanopyFrameMirrorFace", (0,bow+.009,.943), (.116,.004,.044), exterior,
        bpy.data.materials["metal"])
    # From outside the real cockpit is in deep shade. The runtime hides the
    # cockpit tub, so cover the closed fuselage loft under the transparent hood.
    deck = []
    for y in ys:
        width = canopy_profile(y)[0] - .015
        deck.append([(width*j/6,y,FUSELAGE_TOP(y)+.004-.011*(j/6)**2)
                     for j in range(-6,7)])
    mesh_object("CanopyFrameCoaming",[p for row in deck for p in row],
                [(13*i+j,13*i+j+1,13*i+14+j,13*i+13+j)
                 for i in range(len(deck)-1) for j in range(12)],exterior,frame)
    pad = box("CanopyFrameHeadPad",(0,rear+.047,.657),(.200,.060,.175),
              exterior,bpy.data.materials["leather"])
    bevel = pad.modifiers.new("Pad edge","BEVEL")
    bevel.width,bevel.segments = .024,3
    bpy.context.view_layer.objects.active = pad
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    join_meshes("CanopyFrameLegacy", [obj for obj in exterior.objects
                if obj.name.startswith(("CanopyFrame", "CanopyRail"))], exterior)

    # Solid headrest fairing: follows the drawing's top line from the rear bow
    # down to the spine, overlapping the bow so no gap shows.
    fairing = []
    for i in range(9):
        s = HOOD_REAR_S - 0.03 + (FAIRING_END_S - HOOD_REAR_S + 0.03) * i / 8.0
        y = _y(s)
        top = max(FAIRING_TOP(y), FUSELAGE_TOP(y) + 0.01)
        f = i / 8.0
        width = 0.36 - 0.20 * f ** 1.3
        bottom = min(FUSELAGE_TOP(y), SILL_Z) - 0.12
        fairing.append(superellipse(y, width, top, bottom, count=18, exponent=2.2))
    loft("HeadrestFairing", fairing, exterior, airframe,
         cap_start=True, cap_end=True, split_angle_deg=40.0)
    # Glazed inspection/vision panels on each side behind the sliding hood.
    # Follow the same sampled fairing, not a flat floating rectangle.
    for side in (-1,1):
        rows = []
        for i in range(1,6):
            ring = fairing[i]
            pts = sorted((p for p in ring if side*p[0] > 0),key=lambda p:p[2])
            rows.append([(x+side*.004,y,z) for x,y,z in pts[4:7]])
        skin("AftLight",rows)
        edge = [r[0] for r in rows] + list(rows[-1][1:]) + [r[-1] for r in rows[-2::-1]]
        tube_from_points("AftLightBead",edge+list(reversed(rows[0][:-1])),.006,exterior,frame)


def build_cockpit(cockpit, mats):
    interior = mats["interior"]
    dark = mats["dark"]
    metal = mats["metal"]
    leather = mats["leather"]
    face = mats["gauge_face"]
    harness = mats["harness"]

    box("CockpitFloor", (0.0, -0.05, -0.10), (0.86, 1.75, 0.05), cockpit, interior)
    box("CockpitWallL", (-0.42, -0.05, 0.20), (0.05, 1.75, 0.56), cockpit, interior)
    box("CockpitWallR", (0.42, -0.05, 0.20), (0.05, 1.75, 0.56), cockpit, interior)
    box("CockpitRear", (0.0, -0.92, 0.24), (0.90, 0.06, 0.64), cockpit, interior)
    box("CockpitFront", (0.0, 0.86, 0.24), (0.90, 0.06, 0.64), cockpit, interior)

    # Coaming and sill around the opening. The rails sit just inboard of the
    # canopy so an eye at z≈0.72 sees the panel over the coaming.
    box("CoamingFront", (0.0, 0.86, 0.60), (0.70, 0.12, 0.08), cockpit, leather,
        rotation=(math.radians(-8.0), 0.0, 0.0))
    box("CoamingL", (-0.40, -0.05, SILL_Z - 0.02), (0.06, 1.85, 0.05), cockpit, leather)
    box("CoamingR", (0.40, -0.05, SILL_Z - 0.02), (0.06, 1.85, 0.05), cockpit, leather)
    box("CoamingRear", (0.0, -0.98, SILL_Z - 0.02), (0.80, 0.10, 0.06), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"CanopySill{suffix}", (side * 0.39, -0.05, SILL_Z - 0.01),
            (0.035, 1.60, 0.025), cockpit, metal)
        for index, y in enumerate((-0.72, -0.36, 0.00, 0.36, 0.68)):
            box(f"SidewallRib{suffix}{index}", (side * 0.40, y, 0.22),
                (0.025, 0.045, 0.40), cockpit, interior)

    # Three-section instrument panel with a glare shield; the centre section
    # carries two rows of four gauges, the angled side sections carry switches.
    panel_tilt = math.radians(-10.0)
    box("InstrumentPanel", (0.0, 0.775, 0.42), (0.50, 0.07, 0.42), cockpit, dark,
        rotation=(panel_tilt, 0.0, 0.0))
    box("PanelFace", (0.0, 0.740, 0.43), (0.46, 0.02, 0.36), cockpit, face,
        rotation=(panel_tilt, 0.0, 0.0))
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"PanelSide{suffix}", (side * 0.36, 0.79, 0.43),
            (0.24, 0.06, 0.34), cockpit, dark,
            rotation=(panel_tilt, 0.0, side * math.radians(24.0)))
        box(f"SwitchBlock{suffix}", (side * 0.36, 0.755, 0.39),
            (0.16, 0.02, 0.16), cockpit, face,
            rotation=(panel_tilt, 0.0, side * math.radians(24.0)))
        for index in range(3):
            cylinder(f"Switch{suffix}{index}",
                     (side * (0.31 + 0.05 * index), 0.745, 0.41),
                     0.008, 0.035, cockpit, metal, axis=(0.0, 1.0, 0.0),
                     vertices=10)
    box("GlareShield", (0.0, 0.785, 0.645), (0.98, 0.16, 0.035), cockpit, leather,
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
    box("SeatBack", (0.0, -0.56, 0.30), (0.44, 0.09, 0.52), cockpit, leather)
    box("BackCushion", (0.0, -0.512, 0.32), (0.36, 0.045, 0.40), cockpit, leather)
    box("SeatArmour", (0.0, -0.63, 0.32), (0.48, 0.04, 0.58), cockpit, dark)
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
    box("ThrottleBase", (-0.355, 0.48, 0.18), (0.10, 0.34, 0.07), cockpit, dark)
    cylinder_between("ThrottleLever", (-0.355, 0.50, 0.20),
                     (-0.355, 0.42, 0.34), 0.018, cockpit, metal)
    box("ThrottleGrip", (-0.355, 0.405, 0.365), (0.045, 0.075, 0.045),
        cockpit, dark)
    box("MixtureBase", (-0.36, 0.30, 0.17), (0.07, 0.16, 0.05), cockpit, dark)
    box("MixtureGrip", (-0.36, 0.26, 0.23), (0.045, 0.06, 0.035), cockpit, dark)

    # Reflector gunsight with a sun shade and mounting arm.
    box("GunsightBase", (0.0, 0.72, 0.57), (0.13, 0.14, 0.08), cockpit, dark)
    box("GunsightArm", (0.0, 0.70, 0.61), (0.05, 0.06, 0.08), cockpit, metal)
    box("GunsightGlass", (0.0, 0.68, 0.68), (0.16, 0.012, 0.13), cockpit,
        mats["glass"])
    box("GunsightShade", (0.0, 0.665, 0.72), (0.18, 0.09, 0.025), cockpit, dark)

    # Map pocket on the right wall.
    box("MapPocket", (0.405, -0.42, 0.22), (0.02, 0.26, 0.20), cockpit, interior)


def fuselage_surface_point(y: float, angle: float, offset: float = 1.002):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c = math.cos(angle)
    s = math.sin(angle)
    n = upper_exponent(y) if s >= 0.0 else 2.35
    power = 2.0 / n
    radius = (z_top - mid) if s >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(s) ** power, s)
    if .82 < BP.s(y) < 2.36 and s > 0:
        # Form both cylinder-bank shoulders in the skin itself. The centre
        # line, widest point and the section at the spinner stay on the drawing.
        shoulder = math.exp(-((s-.62)/.20)**2)
        swell = .018*shoulder*math.sin(math.pi*(BP.s(y)-.82)/1.54)**.8
        x += swell*c
        z += swell*s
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


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    # Major skin breaks on Marek Cel's CC0 Mk Vb drawing (see blueprint.json):
    # firewall, tank cover, hood sill, radio bay and rear transport joint.
    for y in (3.68, 1.56, .65, -.31, -1.84, -2.65, -3.51):
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 28.0, 1.004)
                  for i in range(28)]
        points.append(points[0])
        tube_from_points(f"PanelFrame{y:.1f}", points, 0.0035, exterior, line, resolution=0)
        rivet_strip(f"RivetsFrame{y:.1f}", points, exterior, line, radius=.005)

    # Fuselage longitudinal seams.
    y_values = [3.70 - 0.18 * i for i in range(47)]
    for angle in (0.0, math.pi, math.pi * 1.5):
        points = [fuselage_surface_point(y, angle, 1.004)
                  for y in y_values if y <= _y(SPINNER_BACK_S) - 0.05
                  and y >= _y(FUSELAGE_END_S) + 0.15]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.003, exterior, line, resolution=0)
        rivet_strip(f"RivetsLongitude{angle:.2f}", points, exterior, line, radius=.005)

    # Wing ribs (chordwise) and spanwise joints, both surfaces.
    for t in (-.87,-.77,-.65,-.52,-.36,-.19,.19,.36,.52,.65,.77,.87):
        for upper in (True, False):
            points = [wing_point(t, .21 + .068*j, upper) for j in range(9)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.0025, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingRib{t:+.2f}{upper}", points, exterior, line,
                        spacing=.065, radius=.002)
    for c in (0.20, 0.50, 0.80):
        for upper in (True, False):
            for side in (-1, 1):
                points = [wing_point(side*(.105+.855*i/16), c, upper) for i in range(17)]
                tube_from_points(f"WingSpan{side}{c:.2f}{upper}", points, .003,
                                 exterior, line, resolution=0)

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
            tube_from_points(f"TailRib{t:+.2f}{upper}", points, 0.003, exterior, line,
                             resolution=0)
    for s in (-1, 1):
        for i in range(1,9):
            x = s*TAIL_SPAN_HALF*i/10
            le, te = tail_edges(x)
            for face in (-1, 1):
                rows = []
                for c in (.715,.76,.82,.89,.95,.985):
                    z = TAIL_Z + face*((le-te)*naca_offset(0.,.4,TAIL_THICKNESS,c)[1]+.006)
                    rows.append([(x+w, le-c*(le-te),z+face*h)
                                 for w,h in ((-.014,0),(0,.002),(.014,0))])
                loft("ElevatorRibTape", rows, exterior, line, cap_start=False, cap_end=False)

    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        # Detachable cowl panels have widely spaced quick-release fasteners;
        # wing inspection covers have inset edges, not proud fuselage rivets.
        for angle in (.54,-.58):
            ys = [3.69 - i*.094 for i in range(24)]
            pts = [fuselage_surface_point(y, angle if side > 0 else math.pi-angle)
                   for y in ys]
            tube_from_points("CowlSplit"+suffix, pts, .004, exterior, line, resolution=0)
            for x,y,z in pts[1:-1:2]:
                axis = Vector((side,0,math.sin(angle))).normalized()
                p = Vector((x,y,z))
                cylinder_between("CowlCatch",p-axis*.002,p+axis*.002,.012,
                                 exterior,line,vertices=12)
        if side < 0:
            pts = []
            path = [(-1.46,.06),(-1.09,.06),(-1.09,.40),(-1.46,.40),(-1.46,.06)]
            for a,b in zip(path,path[1:]):
                for j in range(8):
                    y,z = (v+(w-v)*j/8 for v,w in zip(a,b))
                    pts.append((fuselage_side_x(y,z,side,.001),y,z))
            tube_from_points("RadioHatch",pts+pts[:1],.004,exterior,line,resolution=0)
        for x0,x1,c0,c1 in ((.89,1.31,.27,.68),(1.39,1.66,.35,.60),
                             (1.75,2.0,.32,.61),(2.3,2.62,.26,.45)):
            path = [(x0,c0),(x1,c0),(x1,c1),(x0,c1),(x0,c0)]
            pts = []
            for a,b in zip(path,path[1:]):
                for j in range(5):
                    x = a[0]+(b[0]-a[0])*j/5
                    c = a[1]+(b[1]-a[1])*j/5
                    pts.append(wing_point(side*x/SPAN_HALF,c,True))
            tube_from_points("InspectionCover",pts+pts[:1],.004,exterior,line,resolution=0)


def build_details(exterior, mats):
    metal = mats["metal"]
    dark = mats["dark"]
    dark_ds = mats["dark_ds"]

    # Exhaust ejector stubs: six per side, angled outward and slightly aft,
    # with the rolled outer flare of the ejectors (photo reference: PH-OUQ_03/14).
    for side in (-1.0, 1.0):
        z = THRUST_Z + .07
        rows = []
        for i in range(17):
            y = _y(1.25) - .99*i/16
            height = .052*min(1,(i+.16)/1.45,(16.16-i)/1.45)
            rows.append([(fuselage_side_x(y,z+h,side,.003),y,z+h) for h in (-height,height)])
        mesh_object("ExhaustRecess",[p for row in rows for p in row],
                    [(2*i,2*i+1,2*i+3,2*i+2) for i in range(16)],exterior,dark_ds)
        for i in range(6):
            y = _y(1.30) - i * 0.148
            z = THRUST_Z + 0.07
            base = (fuselage_side_x(y, z, side, -0.02), y, z)
            # Outward ~25 deg, slightly down and aft, with enough projection
            # for all six ejectors to read separately in profile.
            rings = []
            # Cast ejector, pinched at the flange and hollow at the rolled lip.
            for dx,dy,dz,w,h in ((0,0,0,.043,.039),(.040,-.016,0,.052,.045),
                                  (.060,-.052,.004,.049,.039),(.079,-.106,0,.056,.034),
                                  (.082,-.112,0,.057,.036),(.082,-.112,0,.050,.029),
                                  (.053,-.073,.002,.042,.024)):
                rings.append([(base[0]+side*(dx+w*math.cos(a*math.tau/16)),
                               y+dy+.91*w*math.cos(a*math.tau/16),
                               z+dz+h*math.sin(a*math.tau/16)) for a in range(16)])
            stack = loft(f"Exhaust{side:+.0f}_{i}", rings, exterior, mats["hot_steel"])
            stack.data.materials.append(dark)
            for face in stack.data.polygons:
                if face.index >= 5*16:
                    face.material_index = 1

    # Radiator baths: the LF Mk IX carries two equal baths (radiator + intercooler
    # to starboard, radiator + oil cooler to port), unlike the Mk V's single
    # radiator. Wedge lofts hang off the wing's lower skin from just aft of the
    # leading edge, matching the drawing's side silhouette.
    bath_x = 1.42
    profile = [
        # (fraction of bath length, depth below the skin, half width, corner)
        (0.00, 0.215, 0.265, 0.043),
        (0.12, 0.245, 0.300, 0.075),
        (0.35, 0.385, 0.320, 0.065),
        (0.62, 0.356, 0.305, 0.060),
        (0.85, 0.245, 0.282, 0.050),
        (1.00, 0.190, 0.256, 0.035),
    ]
    intake_y = WING.edges(bath_x)[0] - 0.85
    outlet_y = intake_y - 1.32
    for side, name in ((1.0, "RadiatorBath"), (-1.0, "OilCooler")):
        cx = side * bath_x
        rings = []
        for f, depth, hw, corner in profile:
            y = intake_y + (outlet_y - intake_y) * f
            skin = wing_lower_z(cx, y) + 0.03
            rings.append(rounded_rect_ring(y, cx, skin - 0.5 * depth, hw, 0.5 * depth + 0.015,
                                           corner=min(corner, 0.5 * depth)))
        loft(name, rings, exterior, mats["airframe"], cap_start=False, cap_end=False,
             split_angle_deg=30.0)
        for index, direction in ((0,-1),(-1,1)):
            edge = rings[index]
            y = edge[0][1]
            cz = sum(p[2] for p in edge)/len(edge)
            throat = [(cx+.95*(x-cx),y,cz+.90*(z-cz)) for x,_,z in edge]
            core = [(x,y+direction*.125,z) for x,_,z in throat]
            loft(name+"Lip",[edge,throat],exterior,mats["underside"],False,False)
            loft(name+"Duct",[throat,core],exterior,dark_ds,False,True)
            for j in range(-10,11):
                box(name+"Matrix",(cx+j*.022,core[0][1]-direction*.006,cz),
                    (.004,.009,.138),exterior,mats["fin_metal"])
            for j in range(-2,3):
                box(name+"Crossbar",(cx,core[0][1]-direction*.012,cz+j*.030),
                    (.452,.006,.0035),exterior,mats["fin_metal"])

    # Carburettor ("chin") intake under the nose — the Merlin two-stage
    # two-speed supercharger signature on the LF Mk IX. Half-round scoop with
    # a dark forward-facing mouth.
    chin_y = _y(1.02)
    chin_z = FUSELAGE_BOTTOM(chin_y)
    chin_rings = [
        arc_ring(chin_y - 1.10, 0.0, FUSELAGE_BOTTOM(chin_y - 1.10) + 0.10, 0.11, 0.08,
                 180, 360, count=14),
        arc_ring(chin_y - 0.40, 0.0, FUSELAGE_BOTTOM(chin_y - 0.40) + 0.10, 0.15, 0.13,
                 180, 360, count=14),
        arc_ring(chin_y, 0.0, chin_z + 0.11, 0.15, 0.14, 180, 360, count=14),
    ]
    loft("ChinIntake", chin_rings, exterior, mats["airframe"],
         cap_start=True, cap_end=False, split_angle_deg=30.0)
    disc_mesh("ChinIntakeMouth", (0.0, chin_y - 0.005, chin_z + 0.11),
              arc_ring(chin_y - 0.005, 0.0, chin_z + 0.11, 0.13, 0.12, 180, 360, count=16),
              exterior, dark_ds)

    # Wing guns: LF Mk IX fit — one 20 mm Hispano cannon stub inboard of the
    # .303 Brownings (two per wing). Cannon protrudes; .303s are flush ports.
    for side in (-1.0, 1.0):
        # Broad universal upper cover: fair into the local curved skin.
        rows = []
        for i in range(17):
            u = i/16
            envelope = max(.012, math.sin(math.pi*u)**.67)
            row = []
            for j in range(13):
                a = math.pi*j/12
                x = side*(2.08+.128*envelope*math.cos(a))
                px,py,pz = wing_point(x/SPAN_HALF,.29+.39*u,True)
                row.append((px,py,pz-.004+.074*envelope*math.sin(a)))
            rows.append(row)
        mesh_object("WingCover", [p for row in rows for p in row],
                    [(13*i+j,13*i+j+1,13*i+14+j,13*i+13+j)
                     for i in range(16) for j in range(12)], exterior,mats["airframe"])
        for x, is_cannon in ((1.02, True), (1.47, False), (1.86, False)):
            t = x / SPAN_HALF
            _, _, le_y, zc = wing_planform(side * t)
            if is_cannon:
                tapered_tube(
                    f"GunCannon{side:+.0f}",
                    (side * x, le_y + 0.45, zc),
                    (side * x, le_y - 0.035, zc),
                    0.030, 0.030, exterior, mats["metal"], segments=12,
                )
                disc_mesh(f"GunCannonMuzzle{side:+.0f}", (side * x, le_y + 0.452, zc),
                          [(side * x + 0.030 * math.cos(a), le_y + 0.453,
                             zc + 0.030 * math.sin(a)) for a in
                           (2 * math.pi * i / 12 for i in range(12))],
                          exterior, dark_ds)
            else:
                disc_mesh(f"GunPort{side:+.0f}_{x:.2f}", (side * x, le_y + 0.002, zc),
                          [(side * x + 0.021 * math.cos(a), le_y + 0.004,
                             zc + 0.021 * math.sin(a)) for a in
                           (2 * math.pi * i / 10 for i in range(10))],
                          exterior, dark_ds)

    x,y,z = wing_point(-.60,.32,False)
    tapered_tube("PitotMast", (x,y,z+.012),(x,y+.016,z-.16),
                 .026,.017,exterior,metal,segments=12)
    tapered_tube("Pitot", (x,y-.012,z-.155),(x,y+.27,z-.155),
                 .018,.010,exterior,metal,segments=12)

    # Antenna mast: raking back from the spine behind the canopy, with a small
    # blade aerial ahead of it (PH-OUQ_11/12/18).
    mast_y = _y(5.22)
    mast_top = max(z for z, le, te in BP.fin_outline(mast_y - 0.1, mast_y + 0.1, 0.0)
                   if te <= mast_y + 0.08 and le >= mast_y - 0.08)
    tapered_tube("AntennaMast", (0.0, mast_y + 0.06, FAIRING_TOP(mast_y) - 0.02),
                 (0.0, mast_y - 0.02, mast_top), 0.022, 0.006, exterior, dark, segments=8)
    ix,iy,iz = wing_point(.53,.67,False)
    tapered_tube("IFFMkIII", (ix,iy,iz+.012),(ix,iy-.038,iz-.24),
                 .010,.005,exterior,metal,segments=8)

    for sign,colour in ((-1,"red"),(1,"green")):
        x,y,z = wing_point(sign*.984,.39,True)
        light = cylinder("NavLamp", (x,y,z), .038,.018,exterior,mats[colour],vertices=16)
        light.scale.y = 1.65
        # Curved wing-root fillet, tapered into the aft fuselage in plan.
        strips = []
        for i in range(29):
            u = i/28
            station = min(.995, .045+1.12*u)
            _,y,skin = wing_point(sign*.145,station,True)
            y -= max(0,u-.85)*2.1
            width = (.16+.14*u)*math.sin(math.pi*u)**.45+.012
            z = skin+.15*math.sin(math.pi*u)**.5
            edge = abs(fuselage_side_x(y,z,sign,0))
            strips.append([(sign*(edge-.012+width*j/6), y,
                            skin+(z-skin)*(1-j/6)**2-.002) for j in range(7)])
        mesh_object("RootFillet", [p for row in strips for p in row],
                    [(7*i+j,7*i+j+1,7*i+8+j,7*i+7+j)
                     for i in range(28) for j in range(6)],exterior,mats["airframe"])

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
        "GearMainL", "GearMainR", "GearTail", "Canopy", "CanopyFrameLegacy",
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


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "spitfire-mk9", "model")
    source_dir = os.path.join(root, "art", "aircraft", "spitfire-mk9")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")

    texture_dir = os.path.join(model_dir, "textures")
    paint_path = os.path.join(texture_dir, "spitfire_paint_albedo.png")
    if not os.path.exists(paint_path):
        # First build: the material needs an image to load before the bake
        # replaces it.
        import shutil
        shutil.copyfile(os.path.join(texture_dir, "spitfire_camo_albedo.png"), paint_path)
    mats = {
        "airframe": image_material(
            "airframe",
            paint_path,
            os.path.join(texture_dir, "spitfire_camo_normal.png"),
            roughness=0.58,
            metallic=0.05,
            uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "spitfire_camo_orm.png"),
        ),
        "airframe_solid": material("airframe_solid", (0.19, 0.25, 0.16), 0.62, 0.05),
        "metal": material("metal", (0.46, 0.48, 0.46), 0.32, 0.75),
        # Sky spinner (sRGB 188/196/166).
        "spinner": material("spinner", (0.50, 0.55, 0.38), 0.50, 0.05),
        "dark": material("dark", (0.055, 0.060, 0.055), 0.78, 0.15),
        "dark_ds": material("dark_ds", (0.055, 0.060, 0.055), 0.78, 0.15,
                            double_sided=True),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "hot_steel": material("hot_steel", (.104,.068,.054), .71, .58),
        "fin_metal": material("fin_metal", (.16,.14,.12), .69, .58),
        "tip_yellow": material("tip_yellow", (.75,.47,.026), .59),
        "red": material("port_lens", (.38,.013,.008), .20, .23),
        "green": material("starboard_lens", (.012,.24,.082), .20, .23),
        "glass": material("glass", (0.30, 0.43, 0.46), 0.13, 0.0, alpha=0.13,
                          double_sided=True),
        "interior": material("interior", (0.16, 0.20, 0.13), 0.80, 0.02),
        "leather": material("leather", (0.20, 0.10, 0.045), 0.88, 0.0),
        "harness": material("harness", (0.25, 0.22, 0.12), 0.92, 0.0),
        "gauge_face": material("gauge_face", (0.055, 0.070, 0.055), 0.55, 0.05),
        "needle": material("needle", (0.82, 0.82, 0.76), 0.45, 0.10),
        "panel_line": material("panel_line", (0.055, 0.060, 0.050), 0.90, 0.02),
        "underside": material("underside", (0.50, 0.53, 0.54), 0.62, 0.03),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.94, -0.56, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.56, 0.94, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.52, -0.10, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.10, 0.52, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_fin(exterior, mats["airframe"])
    build_gear(exterior, mats["metal"], mats["tyre"], mats["dark"])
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
    empty("DamageSmokeAnchor", (0.0, 2.55, THRUST_Z + 0.05), exterior)

    for obj in textured_objects(collection_objects(exterior)):
        tag = obj.data.color_attributes.new(name="paint_side", type="FLOAT_COLOR", domain="CORNER")
        value = float(obj.name.startswith(("Fuselage","Fin","Rudder")))
        for item in tag.data:
            item.color = (value,value,value,1)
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
    # Never sample the *previous* atlas on the high mesh. After a UV repack it
    # projects another part's relief (or black island margins) into the new bake.
    tree = mats["airframe"].node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    normal = bsdf.inputs["Normal"].links[0].from_node
    coords = tree.nodes.new("ShaderNodeNewGeometry")
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4.0
    noise.inputs["Detail"].default_value = .5
    tree.links.new(coords.outputs["Position"],noise.inputs["Vector"])
    ripple = tree.nodes.new("ShaderNodeBump")
    ripple.inputs["Distance"].default_value = .0013
    tree.links.new(noise.outputs["Fac"],ripple.inputs["Height"])
    tree.links.new(ripple.outputs["Normal"],bsdf.inputs["Normal"])
    bake_atlas_normal(painted, detail, os.path.join(texture_dir, "spitfire_camo_normal.png"),
                      size=4096, cage_extrusion=.010, max_ray_distance=.019, blur_px=.55)
    for node in (coords,noise,ripple):
        tree.nodes.remove(node)
    tree.links.new(normal.outputs["Normal"],bsdf.inputs["Normal"])
    normal.inputs["Strength"].default_value = .85
    ao_path = os.path.join(texture_dir, "spitfire_camo_ao.png")
    bake_atlas_ao(painted, ao_path)
    albedo_path = os.path.join(texture_dir, "spitfire_paint_albedo.png")
    bake_paint(painted, "spitfire-mk9", albedo_path, size=4096)
    for obj in painted:
        attr = obj.data.color_attributes.get("paint_side")
        if attr:
            obj.data.color_attributes.remove(attr)
    weather(albedo_path)
    cache_dir = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
                             "iron-skies", "spitfire-astra")
    os.makedirs(cache_dir, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=cache_dir, suffix=".npy") as samples:
        sample_layout(painted, wing_point, fuselage_surface_point, SPAN_HALF, samples.name)
        subprocess.run(["python3", os.path.join(os.path.dirname(__file__), "build_spitfire_skin.py"),
                        texture_dir, samples.name], check=True)
    relief = normal.inputs["Color"].links[0].from_node.image
    relief.unpack(method="REMOVE")
    relief.reload()
    relief.pack()
    attach_occlusion(mats["airframe"], ao_path)
    albedo = bpy.data.images.get(os.path.basename(albedo_path))
    if albedo is not None:
        albedo.unpack(method="REMOVE")
        albedo.reload()
        albedo.pack()

    # Metadata for the exporter / reviewer.
    scene = bpy.context.scene
    scene["aircraft_id"] = "spitfire-mk9"
    scene["display_name"] = "Supermarine Spitfire LF Mk IX"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "LF IX, four-blade Rotol prop, Malcolm hood"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "spitfire-mk9.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, "spitfire-mk9_lod0.glb")
    objects = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, objects)

    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
