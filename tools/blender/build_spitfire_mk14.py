"""Supermarine Spitfire F Mk XIVe (Griffon 65, 1944-45).

Run:

    blender --background --threads 6 --python tools/blender/build_spitfire_mk14.py

Outputs:

    game/assets/aircraft/spitfire-mk14/model/spitfire-mk14_lod0.glb
    art/aircraft/spitfire-mk14/spitfire-mk14.blend

The outlines come from `art/aircraft/spitfire-mk14/profiles.json`, traced from the
public-domain FM 30-30 / BUAER 3 Supplement Two (August 1944) recognition card,
sheet 199, by `tools/blueprint_clean.py` + `tools/blueprint_extract.py`. The card
draws the early F Mk XIV with the Griffon nose, five-blade Rotol propeller, enlarged
fin/rudder and symmetric enlarged radiators; the model is the XIVe (cut-down rear
fuselage, clear-view hood, E wing) built on that silhouette. Paint is data in
`art/aircraft/spitfire-mk14/scheme.json`.

Check the shape with `tools/blueprint_score.py --aircraft spitfire-mk14`. For shape
iteration, `AIRCRAFT_FAST=1` skips the atlas and the bakes.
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

SPAN = 11.23
SPAN_HALF = SPAN / 2.0
LENGTH = 9.96

# The fixed cockpit eye is (0, -0.05, +0.72) m (Main.cs). The XIVe cut-down
# spine puts the canopy sill at z 0.665 and the hood top at z 0.995, i.e. the
# eye sits 0.055 m above the sill and 0.275 m below the hood. The thrust line is
# at z 0.15. The propeller clears the uncompressed main-wheel datum by 0.06 m
# with the fuselage level; pitching back onto the tailwheel raises the disc.
SPINNER_TIP_Y = 4.86
THRUST_Z = 0.15
BP = Blueprint("spitfire-mk14", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


# Drawing stations (metres aft of the spinner tip).
SPINNER_BACK_S = 0.95
WINDSCREEN_S = 3.85
HOOD_FRONT_S = 4.20
HOOD_REAR_S = 5.35
REAR_PANEL_END_S = 5.55
FAIRING_END_S = 5.70
# Canopy sill: the drawing's spine/canopy junction (side z +0.20).
SILL_Z = THRUST_Z + 0.515
FIN_LE_S = 8.05
RUDDER_HINGE_S = 9.25
FUSELAGE_END_S = 9.94

# The side mask's top between the windscreen and the fin is the canopy/spine,
# not the fuselage skin; the fin and the canopy are lofted separately. Anchors
# follow the drawn cowl (0.9-3.5 m) and the cut-down spine (5.5-8.0 m).
FUSELAGE_TOP = BP.top_curve(windows=[(_y(WINDSCREEN_S - 0.05), _y(FAIRING_END_S)),
                                     (_y(FIN_LE_S - 0.05), _y(9.9))],
                            anchors=[(_y(0.95), THRUST_Z + 0.345),
                                     (_y(1.20), THRUST_Z + 0.405),
                                     (_y(1.60), THRUST_Z + 0.455),
                                     (_y(2.00), THRUST_Z + 0.485),
                                     (_y(2.50), THRUST_Z + 0.505),
                                     (_y(3.00), THRUST_Z + 0.515),
                                     (_y(3.50), THRUST_Z + 0.515),
                                     (_y(5.50), THRUST_Z + 0.535),
                                     (_y(5.70), THRUST_Z + 0.535),
                                     (_y(6.00), THRUST_Z + 0.535),
                                     (_y(6.50), THRUST_Z + 0.505),
                                     (_y(7.00), THRUST_Z + 0.485),
                                     (_y(7.50), THRUST_Z + 0.455),
                                     (_y(8.00), THRUST_Z + 0.445),
                                     (_y(9.00), THRUST_Z + 0.385),
                                     (_y(9.60), THRUST_Z + 0.300),
                                     (_y(FUSELAGE_END_S), THRUST_Z + 0.200)],
                            radius=2)
# The side mask's belly under the wing is the wing lower surface, the drawn
# extended main gear and the radiator baths; the fuselage belly is anchored
# above them. Aft of the radiator the mask is the fuselage itself.
FUSELAGE_BOTTOM = BP.bottom_curve(windows=[(_y(2.30), _y(3.25)),
                                           (_y(3.25), _y(6.70))],
                                  anchors=[(_y(0.95), THRUST_Z - 0.355),
                                           (_y(1.20), THRUST_Z - 0.485),
                                           (_y(1.60), THRUST_Z - 0.605),
                                           (_y(2.00), THRUST_Z - 0.665),
                                           (_y(2.70), THRUST_Z - 0.670),
                                           (_y(3.00), THRUST_Z - 0.655),
                                           (_y(3.25), THRUST_Z - 0.605),
                                           (_y(4.00), THRUST_Z - 0.585),
                                           (_y(5.00), THRUST_Z - 0.570),
                                           (_y(6.00), THRUST_Z - 0.555),
                                           (_y(6.60), THRUST_Z - 0.540),
                                           (_y(6.70), THRUST_Z - 0.535),
                                           (_y(7.00), THRUST_Z - 0.530),
                                           (_y(7.50), THRUST_Z - 0.465),
                                           (_y(8.00), THRUST_Z - 0.395),
                                           (_y(8.50), THRUST_Z - 0.325),
                                           (_y(9.00), THRUST_Z - 0.245),
                                           (_y(9.50), THRUST_Z - 0.165),
                                           (_y(FUSELAGE_END_S), THRUST_Z + 0.245)],
                                  radius=2)
# The top-view half-width is the wing span at the wing and the tailplane span
# at the tail, so the whole fuselage width comes from anchored stations. The
# drawn cowl is 1.01 m wide at the Griffon blisters (s 1.2) and the cockpit
# 0.94 m; the rear fuselage tapers to 0.17 m half-width at the tailplane root.
FUSELAGE_HALF_WIDTH = BP.half_width_curve(windows=[(_y(2.50), _y(5.40)),
                                                   (_y(8.35), _y(9.80))],
                                          anchors=[(_y(0.95), 0.335),
                                                   (_y(1.20), 0.505),
                                                   (_y(1.60), 0.430),
                                                   (_y(2.00), 0.470),
                                                   (_y(2.50), 0.470),
                                                   (_y(5.45), 0.455),
                                                   (_y(5.70), 0.400),
                                                   (_y(6.00), 0.345),
                                                   (_y(6.50), 0.330),
                                                   (_y(7.00), 0.300),
                                                   (_y(7.50), 0.260),
                                                   (_y(8.00), 0.205),
                                                   (_y(8.30), 0.180),
                                                   (_y(9.80), 0.100),
                                                   (_y(FUSELAGE_END_S), 0.030)],
                                          radius=2)

# The drawing's canopy/hood top line (side z +0.53 peak). The hood is a
# clear-view bubble on the cut-down spine, not the Mk IX's Malcolm hood.
CANOPY_TOP = BP.top_curve(windows=[(_y(WINDSCREEN_S - 0.05), _y(HOOD_FRONT_S - 0.02)),
                                   (_y(FAIRING_END_S), _y(9.9))],
                          anchors=[(_y(HOOD_FRONT_S), THRUST_Z + 0.515),
                                   (_y(4.40), THRUST_Z + 0.535),
                                   (_y(HOOD_REAR_S), THRUST_Z + 0.440),
                                   (_y(HOOD_REAR_S + 0.05), THRUST_Z + 0.430)],
                          radius=1)
FAIRING_TOP = BP.top_curve(windows=[(_y(5.15), _y(5.30))], radius=1)

WING_ROOT_Z = -0.28
WING_DIHEDRAL = math.radians(6.0)
WING_ROOT_THICKNESS = 0.132   # NACA 2213 at the root
WING_TIP_THICKNESS = 0.094    # NACA 2209.4 at the tip
WING_ROOT_CAMBER = 0.02
WING_ROOT_X = 0.55
WING = Planform(BP.planform(y_min=_y(5.45), y_max=_y(2.50), x_min=WING_ROOT_X), WING_ROOT_X,
                SPAN_HALF)

TAIL_Z = THRUST_Z + 0.520
TAIL_THICKNESS = 0.08
TAIL = Planform(BP.planform(y_min=_y(9.85), y_max=_y(8.45), x_min=0.30), 0.30,
                max(x for x, _, _ in BP.planform(y_min=_y(9.85), y_max=_y(8.45), x_min=0.30)))
TAIL_SPAN_HALF = TAIL.tip_x

PROP_Y = 4.35
PROP_RADIUS = 1.59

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


def section_ring(y: float, segments: int = FUSELAGE_RADIAL_SEGMENTS, scale: float = 1.0):
    width, top, bottom, breadth = fuselage_station_at(y)
    mid = breadth
    return egg_section(
        y, width * scale, mid + (top - mid) * scale, mid - (mid - bottom) * scale,
        count=segments, breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
        n_upper=upper_exponent(y), n_lower=2.35,
    )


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
    if a > 0.985:
        # Close the elliptical tip onto its mid-chord point.
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.015)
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
    outline = BP.fin_outline(y_min=_y(9.92), y_max=_y(FIN_LE_S - 0.10),
                             z_min=FUSELAGE_TOP(_y(8.35)) - 0.05, radius=2)
    root_z = FUSELAGE_BOTTOM(hinge_y) + 0.04
    top_z = outline[-1][0]
    stations = []
    z_levels = [root_z + (top_z - root_z) * math.sin(0.5 * math.pi * i / 16.0)
                for i in range(17)]
    zs = [z for z, _, _ in outline]
    for z in z_levels[:-1]:
        if z < outline[0][0]:
            # Below the spine: only the rudder's trailing edge is outside the skin.
            te = BP.y(min(LENGTH, BP.s(outline[0][2]) - 0.25 * (outline[0][0] - z)))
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
        thickness = 0.10 - 0.045 * max(0.0, min(1.0, (z - 0.35) / max(top_z - 0.35, 1e-6)))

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
        # The Mk IX has no door plate running down the main leg. Keep the upper
        # arm slim, with a separate polished oleo and a two-link torque scissor.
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
        scissor_a = (side * 0.92, 0.97, -0.78)
        scissor_b = (side * 0.955, 1.015, -0.94)
        scissor_c = (side * 0.965, 1.02, -1.08)
        parts.append(cylinder_between(f"GearScissorUpper{suffix}", scissor_a, scissor_b,
                                      0.011, exterior, metal, vertices=10))
        parts.append(cylinder_between(f"GearScissorLower{suffix}", scissor_b, scissor_c,
                                      0.011, exterior, metal, vertices=10))
        parts.append(tube_from_points(
            f"GearBrakeLine{suffix}",
            [(side * 0.875, 0.82, top_z - 0.04), (side * 0.91, 0.89, -0.77),
             (side * 0.94, 0.94, -1.01), (side * 0.96, 0.96, -1.15)],
            0.006, exterior, dark, resolution=0))

        wheel_center = (side * 0.95, 0.98, -1.17)
        parts.append(cylinder(
            f"GearWheel{suffix}", wheel_center, 0.33, 0.20, exterior, tyre,
            axis=(1.0, 0.0, 0.0), vertices=24))
        parts.append(cylinder(
            f"GearHub{suffix}", wheel_center, 0.19, 0.206, exterior, metal,
            axis=(1.0, 0.0, 0.0), vertices=24))
        parts.append(cylinder(
            f"GearHubCentre{suffix}", wheel_center, 0.072, 0.220, exterior, dark,
            axis=(1.0, 0.0, 0.0), vertices=16))
        for index in range(5):
            angle = 2.0 * math.pi * index / 5.0
            bolt_center = (side * 1.061, 0.98 + 0.125 * math.cos(angle),
                           -1.17 + 0.125 * math.sin(angle))
            parts.append(cylinder(
                f"GearHubBolt{suffix}{index}", bolt_center, 0.012, 0.014,
                exterior, dark, axis=(1.0, 0.0, 0.0), vertices=8))
        for part in parts:
            parent_keep(part, pivot)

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

    # One blade shape, repeated five times around the Y axis (Rotol 10 ft 5 in).
    all_verts = []
    all_faces = []
    for blade in range(5):
        angle = 2.0 * math.pi * blade / 5.0
        ca, sa = math.cos(angle), math.sin(angle)
        base = len(all_verts)
        stations = [0.26, 0.48, 0.78, 1.06, 1.30, 1.48, 1.59]
        tip_chords = [0.21, 0.28, 0.34, 0.34, 0.29, 0.21, 0.08]
        ring_indices = []
        for r, chord in zip(stations, tip_chords):
            pitch = math.radians(48.0 - 28.0 * (r - 0.26) / 1.33)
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


def canopy_profile(y: float) -> tuple[float, float]:
    """(half width, top z) of the XIVe clear-view hood at a station.

    The drawing's side view shows a low domed canopy on a cut-down spine (not
    the framed high-back hood of the card's photograph); the windscreen is a
    short V panel from s 3.85 to the bow at 4.20, then the bubble runs aft to the
    rear hoop at 5.35 and the fuselage spine continues behind it.
    """
    s = BP.s(y)
    top = CANOPY_TOP(y)
    if s < HOOD_FRONT_S:
        f = max(0.0, min(1.0, (s - WINDSCREEN_S) / (HOOD_FRONT_S - WINDSCREEN_S)))
        width = 0.22 + 0.14 * f
    else:
        f = max(0.0, min(1.0, (s - HOOD_FRONT_S) / (HOOD_REAR_S - HOOD_FRONT_S)))
        width = 0.36 + 0.055 * math.sin(math.pi * min(1.0, f)) - 0.13 * max(0.0, f - 0.72) / 0.28
    return width, top


def build_canopy(exterior, glass, frame, airframe):
    # XIVe clear-view hood: a framed V windscreen and a full bubble on the
    # cut-down spine, ending at the rear hoop. There is no Malcolm-hood sliding
    # section and no separate solid headrest fairing: aft of the hoop the
    # fuselage top itself is the spine (it is 14 cm above the sill).
    count = 21
    ys = [_y(WINDSCREEN_S + (HOOD_REAR_S - WINDSCREEN_S) * i / 16.0) for i in range(17)]
    rings = []
    for y in ys:
        width, top = canopy_profile(y)
        rings.append(canopy_ring(y, width, top, base=SILL_Z - 0.02, count=count))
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

    # Windscreen foot, windscreen/hood bow and the rear hoop; the bubble has no
    # longitudinal top spine frame.
    for name, s, radius in (("Foot", WINDSCREEN_S + 0.01, 0.018),
                            ("Bow", HOOD_FRONT_S, 0.021),
                            ("Rear", HOOD_REAR_S, 0.018)):
        y = _y(s)
        width, top = canopy_profile(y)
        tube_from_points(f"CanopyFrame{name}",
                         canopy_ring(y, width + 0.004, top + 0.004,
                                     base=SILL_Z - 0.02, count=15),
                         radius, exterior, frame)

    for side in (-1.0, 1.0):
        points = [(side * canopy_profile(y)[0], y, SILL_Z - 0.01) for y in ys]
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", points, 0.014,
                         exterior, frame)
    join_meshes("CanopyFrameLegacy", [obj for obj in exterior.objects
                if obj.name.startswith(("CanopyFrame", "CanopyRail"))], exterior)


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


def build_roundel_fuselage(name, center_y, center_z, radius, side, exterior, mats):
    segments = 28
    # Type C1 (1942-45): yellow 36 in, blue 32 in, white 16 in, red 12 in.
    for suffix, r, mat_name, offset in (
        ("yellow", radius, "roundel_yellow", 0.004),
        ("blue", radius * 0.889, "roundel_blue", 0.007),
        ("white", radius * 0.444, "roundel_white", 0.010),
        ("red", radius * 0.333, "roundel_red", 0.013),
    ):
        center = (fuselage_side_x(center_y, center_z, side, offset), center_y, center_z)
        ring = []
        for i in range(segments):
            a = 2.0 * math.pi * i / segments
            y = center_y + r * math.cos(a)
            z = center_z + r * math.sin(a)
            ring.append((fuselage_side_x(y, z, side, offset), y, z))
        disc_mesh(f"{name}_{suffix}", center, ring, exterior, mats[mat_name])


def build_roundel_wing(name, center_x, center_y, radius, upper, exterior, mats):
    segments = 28
    span_half = SPAN_HALF
    sign = 1.0 if center_x >= 0 else -1.0

    def surface_z(x, y):
        t = max(-1.0, min(1.0, x / span_half))
        _, chord, le_y, _ = wing_planform(t)
        c = max(0.0, min(1.0, (le_y - y) / max(chord, 1e-6)))
        return wing_point(t, c, upper)

    # Upper wing: Type B (blue, red 2/5). Lower wing: Type C (blue, white 1/2, red 2/5).
    rings = (
        (("blue", radius, "roundel_blue", 0.010), ("red", radius * 0.40, "roundel_red", 0.014))
        if upper else
        (("blue", radius, "roundel_blue", 0.010), ("white", radius * 0.50, "roundel_white", 0.014),
         ("red", radius * 0.40, "roundel_red", 0.018))
    )
    for suffix, r, mat_name, offset in rings:
        cx = center_x + sign * 0.0
        p = surface_z(cx, center_y)
        center = (cx, center_y, p[2] + (-offset if not upper else offset))
        ring = []
        for i in range(segments):
            a = 2.0 * math.pi * i / segments
            x = center_x + r * math.cos(a)
            y = center_y + r * math.sin(a)
            q = surface_z(x, y)
            ring.append((x, y, q[2] + (-offset if not upper else offset)))
        disc_mesh(f"{name}_{suffix}", center, ring, exterior, mats[mat_name])


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    # Fuselage frame stations.
    for y in (3.60, 3.05, 2.50, 1.95, 1.42, 0.90, 0.30, -0.30, -0.90,
              -1.50, -2.10, -2.70, -3.30, -3.90, -4.40):
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 28.0, 1.004)
                  for i in range(28)]
        tube_from_points(f"PanelFrame{y:.1f}", points, 0.012, exterior, line, resolution=0)
        rivet_strip(f"RivetsFrame{y:.1f}", points, exterior, line)

    # Fuselage longitudinal seams.
    y_values = [3.70 - 0.18 * i for i in range(47)]
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5,
                  math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
        points = [fuselage_surface_point(y, angle, 1.004)
                  for y in y_values if y <= _y(SPINNER_BACK_S) - 0.05
                  and y >= _y(FUSELAGE_END_S) + 0.15]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.010, exterior, line, resolution=0)
        rivet_strip(f"RivetsLongitude{angle:.2f}", points, exterior, line)

    # Wing ribs (chordwise) and spanwise joints, both surfaces.
    for t in (-0.90, -0.70, -0.50, -0.30, -0.10, 0.10, 0.30, 0.50, 0.70, 0.90):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.010, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingRib{t:+.2f}{upper}", points, exterior, line)
    for c in (0.20, 0.50, 0.80):
        for upper in (True, False):
            points = [wing_point(-0.96 + 1.92 * i / 14.0, c, upper) for i in range(15)]
            tube_from_points(f"WingSpan{c:.2f}{upper}", points, 0.010, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingSpan{c:.2f}{upper}", points, exterior, line)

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
            tube_from_points(f"TailRib{t:+.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsTailRib{t:+.2f}{upper}", points, exterior, line)

    # National markings, codes, serial and stripes are painted from the scheme
    # data (art/aircraft/spitfire-mk14/scheme.json), not built as 3-D discs.


def build_details(exterior, mats):
    metal = mats["metal"]
    dark = mats["dark"]
    dark_ds = mats["dark_ds"]

    # Exhaust ejector stubs: six per side, angled outward and slightly aft,
    # with the rolled outer flare of the ejectors (photo reference: PH-OUQ_03/14).
    for side in (-1.0, 1.0):
        for i in range(6):
            y = _y(1.30) - i * 0.148
            z = THRUST_Z + 0.07
            base = (fuselage_side_x(y, z, side, -0.02), y, z)
            # Outward ~25 deg, slightly down and aft, with enough projection
            # for all six ejectors to read separately in profile.
            dx, dy, dz = side * 0.070, -0.145, -0.018
            tip = (base[0] + dx, base[1] + dy, base[2] + dz)
            tapered_tube(f"Exhaust{side:+.0f}_{i}", base, tip, 0.028, 0.043,
                         exterior, dark, segments=12)

    # Griffon cylinder-bank blisters: two longitudinal bulges along the upper
    # cowl sides, the XIV nose's most recognisable feature beside the spinner.
    for side in (-1.0, 1.0):
        for bank, zoff, r0, r1 in ((0, 0.30, 0.085, 0.055), (1, 0.20, 0.070, 0.045)):
            y0 = _y(0.92)
            y1 = _y(2.20)
            tapered_tube(
                f"CowlBlister{side:+.0f}{bank}",
                (side * (0.40 if bank == 0 else 0.43), y0, THRUST_Z + zoff),
                (side * (0.44 if bank == 0 else 0.45), y1, THRUST_Z + zoff - 0.05),
                r0, r1, exterior, mats["airframe"], segments=14,
            )

    # Radiator baths: the XIV carries two enlarged symmetric baths under the
    # wings. Their plan outlines run s 3.9-5.2 (|x| 0.7-1.6) on the card; the
    # side elevation shows the deeper bath standing 0.30 m below the lower skin.
    bath_x = 1.15
    profile = [
        # (fraction of bath length, depth below the skin, half width, corner)
        (0.00, 0.080, 0.235, 0.040),
        (0.12, 0.180, 0.300, 0.070),
        (0.35, 0.235, 0.315, 0.075),
        (0.62, 0.220, 0.305, 0.070),
        (0.85, 0.145, 0.265, 0.050),
        (1.00, 0.050, 0.200, 0.025),
    ]
    intake_y = _y(3.88)
    outlet_y = _y(5.22)
    for side, name in ((1.0, "RadiatorBath"), (-1.0, "OilCooler")):
        cx = side * bath_x
        rings = []
        for f, depth, hw, corner in profile:
            y = intake_y + (outlet_y - intake_y) * f
            skin = wing_lower_z(cx, y) + 0.03
            rings.append(rounded_rect_ring(y, cx, skin - 0.5 * depth, hw, 0.5 * depth + 0.015,
                                           corner=min(corner, 0.5 * depth)))
        loft(name, rings, exterior, mats["airframe"], cap_start=True, cap_end=True,
             split_angle_deg=30.0)
        mouth_y = intake_y + 0.006
        skin = wing_lower_z(cx, mouth_y) + 0.03
        disc_mesh(f"{name}Intake", (cx, mouth_y, skin - 0.035),
                  rounded_rect_ring(mouth_y, cx, skin - 0.035, 0.19, 0.030, 0.025, count=4),
                  exterior, dark_ds)
        exit_y = outlet_y - 0.006
        skin = wing_lower_z(cx, exit_y) + 0.03
        disc_mesh(f"{name}Outlet", (cx, exit_y, skin - 0.022),
                  rounded_rect_ring(exit_y, cx, skin - 0.022, 0.16, 0.018, 0.015, count=4),
                  exterior, dark_ds)

    # Carburettor/oil-cooler ("chin") intake under the Griffon nose, the deeper
    # XIV scoop drawn from s 2.25 to 3.25 in the side elevation.
    chin_front = _y(2.25)
    chin_back = _y(3.25)
    chin_rings = [
        arc_ring(chin_back, 0.0, FUSELAGE_BOTTOM(chin_back) + 0.08, 0.08, 0.05,
                 180, 360, count=14),
        arc_ring(chin_back - 0.18, 0.0, FUSELAGE_BOTTOM(chin_back - 0.18) + 0.09,
                 0.15, 0.11, 180, 360, count=14),
        arc_ring(chin_front + 0.38, 0.0, FUSELAGE_BOTTOM(chin_front + 0.38) + 0.10,
                 0.21, 0.17, 180, 360, count=14),
        arc_ring(chin_front, 0.0, FUSELAGE_BOTTOM(chin_front) + 0.10, 0.22, 0.20,
                 180, 360, count=14),
    ]
    loft("ChinIntake", chin_rings, exterior, mats["airframe"],
         cap_start=True, cap_end=False, split_angle_deg=30.0)
    chin_z = FUSELAGE_BOTTOM(chin_front) + 0.10
    disc_mesh("ChinIntakeMouth", (0.0, chin_front - 0.005, chin_z),
              arc_ring(chin_front - 0.005, 0.0, chin_z, 0.19, 0.18, 180, 360, count=16),
              exterior, dark_ds)

    # E-wing guns: 20 mm Hispano in the outer bay at |x| 2.30 m (barrel drawn
    # 0.30 m ahead of the leading edge on the plan) and .50 M2 in the inner bay
    # at |x| 1.15 m as a flush port.
    for side in (-1.0, 1.0):
        for x, is_cannon in ((2.30, True), (1.15, False)):
            t = x / SPAN_HALF
            _, _, le_y, zc = wing_planform(side * t)
            if is_cannon:
                tapered_tube(
                    f"GunCannon{side:+.0f}",
                    (side * x, le_y + 0.30, zc),
                    (side * x, le_y - 0.040, zc),
                    0.031, 0.031, exterior, mats["metal"], segments=12,
                )
                disc_mesh(f"GunCannonMuzzle{side:+.0f}", (side * x, le_y + 0.302, zc),
                          [(side * x + 0.031 * math.cos(a), le_y + 0.303,
                             zc + 0.031 * math.sin(a)) for a in
                           (2 * math.pi * i / 12 for i in range(12))],
                          exterior, dark_ds)
            else:
                disc_mesh(f"GunPort{side:+.0f}_{x:.2f}", (side * x, le_y + 0.002, zc),
                          [(side * x + 0.024 * math.cos(a), le_y + 0.004,
                             zc + 0.024 * math.sin(a)) for a in
                           (2 * math.pi * i / 10 for i in range(10))],
                          exterior, dark_ds)

    # Pitot head on the port wing leading edge, roughly 30 % semi-span.
    t_pitot = 1.70 / SPAN_HALF
    _, _, le_y, pz = wing_planform(-t_pitot)
    tapered_tube("PitotMast", (-1.70, le_y + 0.01, pz - 0.03), (-1.70, le_y + 0.34, pz - 0.04),
                 0.024, 0.020, exterior, mats["metal"], segments=10)
    tapered_tube("Pitot", (-1.70, le_y + 0.30, pz - 0.04), (-1.70, le_y + 0.78, pz - 0.06),
                 0.013, 0.010, exterior, mats["metal"], segments=8)

    # Whip aerial on the cut-down spine behind the hood (the XIV's VHF aerial).
    mast_y = _y(6.30)
    mast_base = FUSELAGE_TOP(mast_y) - 0.015
    tapered_tube("AntennaMast", (0.0, mast_y + 0.10, mast_base),
                 (0.0, mast_y - 0.04, mast_base + 0.34), 0.018, 0.004,
                 exterior, dark, segments=8)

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


def grid_unwrap(objects, columns: int = 4) -> None:
    """Unwrap each painted mesh into its own atlas cell (lesson 43)."""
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
        # smart_project can pack a many-island mesh into a thin strip (lesson
        # 43); normalise each object's UV bounds to 0..1 so its grid cell is
        # actually covered. The bake projects by world position, so the cell
        # layout only costs resolution.
        uv = obj.data.uv_layers[0].data
        us = [item.uv[0] for item in uv]
        vs = [item.uv[1] for item in uv]
        du = max(us) - min(us)
        dv = max(vs) - min(vs)
        u0, v0 = min(us), min(vs)
        for item in uv:
            item.uv[0] = (item.uv[0] - u0) / du if du > 1e-9 else 0.5
            item.uv[1] = (item.uv[1] - v0) / dv if dv > 1e-9 else 0.5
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


def set_side_paint(obj, value):
    """Tag a mesh for the side-view paint projection (1 = fuselage/fin only)."""
    if obj.type != "MESH":
        return
    attr = obj.data.color_attributes.get("paint_side")
    if attr is None:
        attr = obj.data.color_attributes.new(
            name="paint_side", type="FLOAT_COLOR", domain="CORNER")
    colour = (float(value), float(value), float(value), 1.0)
    for item in attr.data:
        item.color = colour


def tag_side_paint(objects):
    """Keep side codes/stripes on the fuselage and fin, not the tailplane (lesson 27)."""
    for obj in objects:
        set_side_paint(obj, 0.0)
    for name in ("FuselageFront", "FuselageCenter", "FuselageRear", "Fin", "Rudder"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            set_side_paint(obj, 1.0)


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
    model_dir = os.path.join(root, "game", "assets", "aircraft", "spitfire-mk14", "model")
    source_dir = os.path.join(root, "art", "aircraft", "spitfire-mk14")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")

    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "spitfire_mk14_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "spitfire_mk14_camo_normal.png")
    orm_path = os.path.join(texture_dir, "spitfire_mk14_camo_orm.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))
    if not fast and not os.path.exists(paint_path):
        import subprocess
        subprocess.run(["python3", os.path.join(root, "tools", "textures",
                                                 "gen_paint_scheme.py"),
                        "--aircraft", "spitfire-mk14",
                        "--out", os.path.join(root, "build", "paint", "spitfire-mk14")],
                       check=True)
        import shutil
        shutil.copyfile(os.path.join(root, "build", "paint", "spitfire-mk14",
                                     "side_starboard.png"), paint_path)
    if not fast and not os.path.exists(normal_path):
        image = bpy.data.images.new("spitfire_mk14_camo_normal", 4, 4, alpha=False)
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
        "metal": material("metal", (0.46, 0.47, 0.46), 0.34, 0.70),
        # Sky spinner (sRGB 188/196/166).
        "spinner": material("spinner", (0.50, 0.55, 0.38), 0.50, 0.05),
        "dark": material("dark", (0.035, 0.038, 0.035), 0.82, 0.10),
        "dark_ds": material("dark_ds", (0.035, 0.038, 0.035), 0.82, 0.10,
                            double_sided=True),
        "tyre": material("tyre", (0.022, 0.022, 0.022), 0.95, 0.0),
        "glass": material("glass", (0.55, 0.64, 0.66), 0.06, 0.0, alpha=0.30,
                          double_sided=True),
        "interior": material("interior", (0.10, 0.11, 0.09), 0.85, 0.02),
        "leather": material("leather", (0.11, 0.08, 0.05), 0.90, 0.0),
        "harness": material("harness", (0.24, 0.21, 0.12), 0.92, 0.0),
        "needle": material("needle", (0.84, 0.84, 0.78), 0.45, 0.10),
        "gauge_face": material("gauge_face", (0.045, 0.055, 0.045), 0.55, 0.05),
        "panel_line": material("panel_line", (0.030, 0.033, 0.030), 0.90, 0.02),
        "roundel_blue": material("roundel_blue", (0.023, 0.034, 0.138), 0.62, 0.0,
                                 double_sided=True),
        "roundel_white": material("roundel_white", (0.76, 0.76, 0.72), 0.60, 0.0,
                                  double_sided=True),
        "roundel_red": material("roundel_red", (0.34, 0.021, 0.019), 0.62, 0.0,
                                double_sided=True),
        "roundel_yellow": material("roundel_yellow", (0.73, 0.40, 0.02), 0.62, 0.0,
                                   double_sided=True),
        "underside": material("underside", (0.50, 0.53, 0.54), 0.62, 0.03),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.94, -0.62, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.62, 0.94, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.58, -0.10, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.10, 0.58, exterior, mats["airframe"])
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
    empty("DamageSmokeAnchor", (0.0, _y(1.55), THRUST_Z + 0.10), exterior)

    tag_side_paint(collection_objects(exterior))
    consolidate(exterior, cockpit)

    if fast:
        glb_path = os.path.join(model_dir, "spitfire-mk14_lod0.glb")
        export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
        print(f"Wrote {glb_path} (fast, unbaked)")
        return

    detail = split_detail(bpy.data.objects.get("ExteriorStatic"))
    painted = [obj for obj in textured_objects(collection_objects(exterior))
               if obj is not detail]
    grid_unwrap(painted)
    others = [obj for obj in collection_objects(exterior) + collection_objects(cockpit)
              if obj.type == "MESH" and obj not in painted and obj is not detail]
    uv_unwrap_all(others)
    bake_atlas_normal(painted, detail, normal_path, size=4096)
    ao_path = os.path.join(texture_dir, "spitfire_mk14_camo_ao.png")
    bake_atlas_ao(painted, ao_path)
    attach_occlusion(mats["airframe"], ao_path)
    bake_paint(painted, "spitfire-mk14", paint_path, size=4096)
    weather(paint_path)
    albedo = bpy.data.images.get(os.path.basename(paint_path))
    if albedo is not None:
        albedo.reload()
        albedo.pack()

    scene = bpy.context.scene
    scene["aircraft_id"] = "spitfire-mk14"
    scene["display_name"] = "Supermarine Spitfire F Mk XIVe"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = ("Spitfire F Mk XIVe, 1944-45: Griffon 65 with "
                              "cylinder-bank cowl blisters, five-blade Rotol 3.18 m "
                              "propeller, enlarged broad fin/rudder, enlarged "
                              "symmetric wing radiators, cut-down rear fuselage and "
                              "clear-view hood, E wing (2 x 20 mm Hispano outer, "
                              "2 x .50 M2 inner)")

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "spitfire-mk14.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, "spitfire-mk14_lod0.glb")
    export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
