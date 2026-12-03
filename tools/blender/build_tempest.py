"""Hawker Tempest V (Series 2, 1944, Napier Sabre IIA/IIB).

Run:

    blender --background --threads 6 --python tools/blender/build_tempest.py

Outputs:

    game/assets/aircraft/tempest-v/model/tempest-v_lod0.glb
    art/aircraft/tempest-v/tempest-v.blend

The outlines come from `art/aircraft/tempest-v/profiles.json`, traced from the
public-domain FM 30-30 / BUAER 3 Supplement Two (August 1944) recognition card,
sheet 201, by `tools/blueprint_clean.py` + `tools/blueprint_extract.py`. The
card is the production Tempest V (short Hispano Mk V barrels, bubble canopy,
chin radiator, enlarged fin/tailplane); no variant band is used. Paint is data
in `art/aircraft/tempest-v/scheme.json`.

Check the shape with `tools/blueprint_score.py --aircraft tempest-v`. For shape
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
    bake_atlas_ao,
    bake_atlas_normal,
    bake_paint,
    split_detail,
    textured_objects,
    weather,
)

# ---------------------------------------------------------------------------
# Dimensions (metres, Blender frame: +Y nose, +Z up, origin at the sim CoG/eye)
# ---------------------------------------------------------------------------

SPAN = 12.50
SPAN_HALF = SPAN / 2.0
LENGTH = 10.26

# The fixed cockpit eye is (0, -0.05, +0.72). The drawing's canopy peak is
# 0.985 m above the spinner centre (profile z 0.70 + BP.dz 0.285), so the
# thrust line sits at the origin height and the bubble top is 0.265 m above
# the eye. The tier-A origin is the cockpit eye; the real CoG is about 0.7 m
# ahead of it and is recorded in validation.md.
SPINNER_TIP_Y = 4.60
THRUST_Z = 0.00
BP = Blueprint("tempest-v", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a height measured from the thrust line in the drawing."""
    return THRUST_Z + rel


def _pz(z_profile: float) -> float:
    """Model Z of a drawing-profile height (relative to the view centre)."""
    return z_profile + BP.dz


# Drawing stations (metres aft of the spinner tip).
SPINNER_BACK_S = 0.62
PROP_S = 0.40
WINDSCREEN_S = 3.82
CANOPY_REAR_S = 5.65
MAST_S = 6.35
FIN_LE_S = 7.66
RUDDER_HINGE_S = 9.85
FUSELAGE_END_S = 10.26
SILL_Z = _pz(0.42)

# The side mask's top is the fuselage spine between the canopy and the fin;
# the canopy is windowed (it bulges from s 3.82 to 5.65) and the fin from
# s 7.7 aft. Anchors follow the drawn spine every 0.5-0.7 m.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(3.75), _y(CANOPY_REAR_S + 0.05)),
             (_y(6.15), _y(6.55)),  # thin antenna mast: modelled separately
             (_y(FIN_LE_S - 0.10), _y(FUSELAGE_END_S + 0.30))],
    anchors=[(_y(0.62), _pz(0.06)), (_y(0.90), _pz(0.20)), (_y(1.20), _pz(0.27)),
             (_y(1.70), _pz(0.30)), (_y(2.30), _pz(0.33)), (_y(3.00), _pz(0.36)),
             (_y(3.60), _pz(0.39)), (_y(3.74), _pz(0.41)),
             (_y(5.70), _pz(0.30)), (_y(6.00), _pz(0.26)), (_y(6.15), _pz(0.24)),
             (_y(6.55), _pz(0.22)),
             (_y(7.00), _pz(0.20)), (_y(7.60), _pz(0.17)),
             (_y(8.00), _pz(0.15)), (_y(9.00), _pz(0.10)), (_y(FUSELAGE_END_S), _pz(0.02))],
    radius=2)
# The side mask's belly is the chin-radiator fairing between s = 0.55 and
# 5.5; the fairing is a separate object, so the fuselage bottom is anchored
# above it. Aft of the fairing the mask is the fuselage itself.
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(0.55), _y(5.50))],
    anchors=[(_y(0.62), _pz(-0.62)), (_y(0.90), _pz(-0.78)), (_y(1.20), _pz(-0.88)),
             (_y(1.70), _pz(-0.92)), (_y(2.30), _pz(-0.95)), (_y(3.00), _pz(-0.96)),
             (_y(3.70), _pz(-0.98)), (_y(4.40), _pz(-0.98)), (_y(5.00), _pz(-0.99)),
             (_y(5.40), _pz(-1.00)), (_y(5.50), _pz(-1.00)),
             (_y(6.00), _pz(-0.98)), (_y(6.50), _pz(-0.92)),
             (_y(7.00), _pz(-0.87)), (_y(7.50), _pz(-0.80)),
             (_y(8.00), _pz(-0.74)), (_y(8.50), _pz(-0.68)),
             (_y(9.00), _pz(-0.67)), (_y(9.50), _pz(-0.69)),
             (_y(10.00), _pz(-0.60)), (_y(FUSELAGE_END_S), _pz(-0.55))],
    radius=2)
# The top-view half-width is the wing span at the wing and the tailplane span
# at the tail, so the whole fuselage width comes from anchored stations. The
# drawn fuselage is 1.1-1.2 m wide at the cockpit and 0.6 m at the tail.
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(1.90), _y(5.15)), (_y(8.20), _y(9.80))],
    anchors=[(_y(0.62), 0.20), (_y(1.00), 0.50), (_y(1.50), 0.57),
             (_y(1.90), 0.55), (_y(5.20), 0.55), (_y(5.50), 0.45),
             (_y(6.00), 0.43), (_y(6.50), 0.41), (_y(7.00), 0.38),
             (_y(7.50), 0.34), (_y(8.00), 0.29), (_y(8.20), 0.28),
             (_y(9.80), 0.14), (_y(10.10), 0.08), (_y(FUSELAGE_END_S), 0.04)],
    radius=2)
CANOPY_TOP_POINTS = [(3.82, 0.44), (4.00, 0.58), (4.20, 0.66), (4.40, 0.70),
                     (4.60, 0.68), (4.80, 0.66), (5.00, 0.62), (5.20, 0.53),
                     (5.40, 0.42), (5.65, 0.30)]
CANOPY_WIDTH_POINTS = [(3.82, 0.18), (4.00, 0.30), (4.20, 0.38), (4.40, 0.42),
                       (4.60, 0.42), (4.80, 0.40), (5.00, 0.36), (5.20, 0.30),
                       (5.40, 0.23), (5.65, 0.14)]

FUSELAGE_SEGMENTS = 32

# Thin H.14/14/37.5 laminar wing (14.5 % root, 10 % tip, max thickness at 37.5 %
# chord), near-elliptical planform; 6 degrees dihedral outboard of the flat
# centre section, the wide-track gear in the root.
WING_ROOT_Z = _z(-0.22)
WING_KNEE_X = 2.00
WING_INNER_ANHEDRAL = math.radians(0.0)
WING_DIHEDRAL = math.radians(6.0)
WING_ROOT_THICKNESS = 0.145
WING_TIP_THICKNESS = 0.100
WING_CAMBER = 0.015
WING_ROOT_X = 0.90
_WING_STATIONS = BP.planform(y_min=_y(4.95), y_max=_y(2.00), x_min=WING_ROOT_X, radius=2)
WING = Planform(_WING_STATIONS, WING_ROOT_X, SPAN_HALF)

# Tailplane: the larger Tempest horizontal tail; span and chord from the plan.
TAIL_Z = _pz(0.10)
TAIL_THICKNESS = 0.10
TAIL_SPAN_HALF = 2.06
_TAIL_STATIONS = BP.planform(y_min=_y(9.85), y_max=_y(8.15), x_min=0.20, radius=2)
TAIL = Planform(_TAIL_STATIONS, 0.20, TAIL_SPAN_HALF)

PROP_Y = _y(PROP_S)
PROP_RADIUS = 2.135

# Main gear contacts (aircraft.json: x +0.65 eye-frame, y +-2.44, z down 2.55).
# Track 4.88 m (16 ft), 30 x 9 in wheels (0.76 m), Dowty levered legs.
MAIN_GEAR_Y = 0.65
MAIN_GEAR_X = 2.44
MAIN_WHEEL_RADIUS = 0.38
MAIN_WHEEL_Z = -2.55 + MAIN_WHEEL_RADIUS
TAIL_GEAR_Y = -4.05
TAIL_WHEEL_Z = -1.52 + 0.16


# ---------------------------------------------------------------------------
# Fuselage
# ---------------------------------------------------------------------------


def upper_exponent(y: float) -> float:
    """Rounded Sabre cowl crown, flatter deck behind the cockpit."""
    s = BP.s(y)
    if s < 2.4:
        return 2.4
    inside = min(s - 5.90, (8.10 - s))
    f = max(0.0, min(1.0, inside / 0.9))
    return 2.7 + f * (3.2 - 2.7)


def fuselage_station_at(y: float):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    s = BP.s(y)
    blend = min(1.0, max(0.0, (s - 1.6) / 3.0))
    breadth = _z(-0.28) + blend * (0.5 * (top + bottom) - _z(-0.28))
    breadth = min(max(breadth, bottom + 0.20 * (top - bottom)),
                  bottom + 0.80 * (top - bottom))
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
    loft("FuselageFront", [section_ring(y) for y in fuselage_ys(front_y, 1.25)],
         exterior, mat, cap_start=True, cap_end=False, split_angle_deg=32.0)
    loft("FuselageCenter", [section_ring(y) for y in fuselage_ys(1.25, -1.30)],
         exterior, mat, cap_start=False, cap_end=False, split_angle_deg=32.0)
    loft("FuselageRear", [section_ring(y) for y in fuselage_ys(-1.30, end_y)],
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
    if a > 0.97:
        mid = 0.5 * (le_y + te_y)
        f = math.sqrt(max(0.0, 1.0 - ((a - 0.97) / 0.03) ** 2))
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    chord = max(le_y - te_y, 0.004)
    ax = abs(x)
    if ax <= WING_KNEE_X:
        z = WING_ROOT_Z - math.tan(WING_INNER_ANHEDRAL) * ax
    else:
        z = (WING_ROOT_Z - math.tan(WING_INNER_ANHEDRAL) * WING_KNEE_X
             + math.tan(WING_DIHEDRAL) * (ax - WING_KNEE_X))
    return x, chord, le_y, z


def wing_thickness(t):
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t, chord_fraction, upper):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, theta = naca_offset(WING_CAMBER, 0.375, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.0) * (abs(t) ** 1.4)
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
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 24)]
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.0) * (abs(t) ** 1.4)
        section = []
        for cx, cz in airfoil_loop(WING_CAMBER, 0.375, wing_thickness(t), count=20):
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
    if a > 0.96:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.04)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return le_y, te_y


def build_tail(exterior, mat):
    half = span_stations(TAIL_SPAN_HALF, 15)
    xs = [-x for x in reversed(half[1:])] + half
    rings = []
    for x in xs:
        le_y, te_y = tail_edges(x)
        chord = max(le_y - te_y, 0.004)
        rings.append([(x, le_y - cx * chord, TAIL_Z + cz * chord)
                      for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=14)])
    loft("Tailplane", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x0, x1 = side * 0.12, side * 0.95 * TAIL_SPAN_HALF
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
    """Swept fin and rudder sharing the drawing's hinge line."""
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = _pz(0.15)
    rows = []
    for row in BP.data["side"]["rows"]:
        z = row["z"] + BP.dz
        # The drawing splits the fin from the rudder at the hinge and the
        # rudder from its trim tab; take the outer envelope of the fin/rudder
        # runs in the fin station range, so the white hinge gaps do not shrink
        # the fin to the rudder strip.
        candidates = [(s_le, s_te) for s_le, s_te in row["runs"]
                      if s_le > FIN_LE_S - 0.45 and s_te > FIN_LE_S + 0.80]
        if candidates:
            rows.append((z, min(c[0] for c in candidates), max(c[1] for c in candidates)))
    rows.sort()
    rows = [r for r in rows if r[0] >= root_z + 0.06]
    monotonic = []
    for z, s_le, s_te in rows:
        if monotonic:
            s_le = max(s_le, monotonic[-1][1])
            s_te = min(s_te, monotonic[-1][2])
        monotonic.append((z, s_le, max(s_te, s_le + 0.02)))
    rows = monotonic
    top_z = rows[-1][0]
    zs = [r[0] for r in rows]

    def at(z):
        if z <= zs[0]:
            return rows[0][1], rows[0][2]
        if z >= zs[-1]:
            return rows[-1][1], rows[-1][2]
        i = max(0, min(len(rows) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
        f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
        s_le = rows[i][1] + (rows[i + 1][1] - rows[i][1]) * f
        s_te = rows[i][2] + (rows[i + 1][2] - rows[i][2]) * f
        return s_le, s_te

    # The lowest station is the fin root on the rear fuselage: pin it to the
    # drawing's root chord so the fin blends into the fuselage instead of
    # starting as a narrow strip above it.
    stations = []
    for i in range(19):
        z = root_z + (top_z - root_z) * math.sin(0.5 * math.pi * i / 19.0)
        s_le, s_te = at(max(z, zs[0]))
        if i == 0:
            s_le, s_te = FIN_LE_S, FUSELAGE_END_S
        stations.append((z, _y(s_le), _y(s_te)))
    stations.append((top_z, hinge_y + 0.005, hinge_y - 0.005))

    hinge_z = 0.5 * (root_z + top_z)
    fin_rings = []
    rudder_rings = []
    for z, le_y, te_y in stations:
        le_y = max(le_y, hinge_y + 0.005)
        te_y = min(te_y, hinge_y - 0.005)
        chord = le_y - te_y
        hinge_fraction = (le_y - hinge_y) / chord
        thickness = 0.11 if z < 1.1 else 0.11 - 0.05 * (z - 1.1) / max(top_z - 1.1, 1e-6)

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
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        top = (side * 1.90, MAIN_GEAR_Y, wing_lower_z(side * 1.90, MAIN_GEAR_Y) + 0.02)
        pivot = empty(f"GearMain{suffix}", top, exterior)
        wheel_c = (side * MAIN_GEAR_X, MAIN_GEAR_Y, MAIN_WHEEL_Z)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top,
                             (side * 2.20, MAIN_GEAR_Y, -1.10), 0.066, exterior, metal),
            cylinder_between(f"GearOleo{suffix}", (side * 2.18, MAIN_GEAR_Y, -1.05),
                             (side * 2.42, MAIN_GEAR_Y, -1.98), 0.046, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (side * 2.34, MAIN_GEAR_Y, MAIN_WHEEL_Z),
                             (side * 2.54, MAIN_GEAR_Y, MAIN_WHEEL_Z), 0.036,
                             exterior, metal),
            cylinder(f"GearWheel{suffix}", wheel_c, MAIN_WHEEL_RADIUS, 0.23, exterior, tyre,
                     axis=(1.0, 0.0, 0.0), vertices=28),
            cylinder(f"GearHub{suffix}", (side * MAIN_GEAR_X, MAIN_GEAR_Y, MAIN_WHEEL_Z),
                     0.18, 0.24, exterior, metal, axis=(1.0, 0.0, 0.0), vertices=20),
        ]
        for part in parts:
            parent_keep(part, pivot)

    tail_top = FUSELAGE_BOTTOM(TAIL_GEAR_Y + 0.05) + 0.05
    tail_pivot = empty("GearTail", (0.0, TAIL_GEAR_Y + 0.05, tail_top), exterior)
    tail_parts = [cylinder_between("GearTailLeg", (0.0, TAIL_GEAR_Y + 0.05, tail_top),
                                   (0.0, TAIL_GEAR_Y - 0.04, TAIL_WHEEL_Z + 0.11),
                                   0.040, exterior, metal)]
    for side in (-1.0, 1.0):
        tail_parts.append(cylinder_between(
            f"GearTailFork{side:+.0f}", (side * 0.06, TAIL_GEAR_Y - 0.01, TAIL_WHEEL_Z + 0.20),
            (side * 0.06, TAIL_GEAR_Y - 0.08, TAIL_WHEEL_Z + 0.11), 0.014,
            exterior, metal, vertices=10))
    tail_parts.append(cylinder("GearTailWheel", (0.0, TAIL_GEAR_Y - 0.08, TAIL_WHEEL_Z),
                               0.16, 0.10, exterior, tyre, axis=(1.0, 0.0, 0.0),
                               vertices=18))
    for part in tail_parts:
        parent_keep(part, tail_pivot)


def build_propeller(exterior, metal, dark):
    # de Havilland four-blade, 4.27 m diameter, pointed spinner.
    rings = []
    for i in range(10):
        f = i / 9.0
        sta = SPINNER_BACK_S * (1.0 - f) ** 1.15 + 0.004
        y = _y(sta)
        radius = 0.285 * (1.0 - f) ** 0.62 + 0.010
        rings.append([(radius * math.cos(2.0 * math.pi * k / 30.0), y,
                       THRUST_Z + radius * math.sin(2.0 * math.pi * k / 30.0))
                      for k in range(30)])
    loft("Spinner", rings, exterior, metal, cap_start=True, cap_end=True,
         split_angle_deg=45.0)

    prop = empty("Propeller", (0.0, PROP_Y, THRUST_Z), exterior)
    all_verts = []
    all_faces = []
    for blade in range(4):
        angle = 2.0 * math.pi * blade / 4.0 + math.radians(45.0)
        ca, sa = math.cos(angle), math.sin(angle)
        stations = [0.28, 0.55, 0.85, 1.15, 1.45, 1.75, 2.135]
        chords = [0.24, 0.36, 0.42, 0.41, 0.34, 0.25, 0.12]
        ring_indices = []
        for r, chord in zip(stations, chords):
            pitch = math.radians(48.0 - 25.0 * (r - 0.28) / 1.855)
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
    root = cylinder("PropellerRoot", (0.0, PROP_Y, THRUST_Z), 0.17, 0.22, exterior, dark,
                    axis=(0.0, 1.0, 0.0), vertices=20)
    parent_keep(root, prop)


def _interp(points, s):
    if s <= points[0][0]:
        return points[0][1]
    if s >= points[-1][0]:
        return points[-1][1]
    for (s0, v0), (s1, v1) in zip(points, points[1:]):
        if s0 <= s <= s1:
            return v0 + (v1 - v0) * (s - s0) / (s1 - s0)
    raise AssertionError("unreachable")


def canopy_ring(y, width, top, base, count=25, exponent=2.1):
    power = 2.0 / exponent
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, s = math.cos(theta), math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        z = base + (top - base) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


def canopy_profile(y):
    s = BP.s(y)
    width = _interp(CANOPY_WIDTH_POINTS, s)
    top = _pz(_interp(CANOPY_TOP_POINTS, s))
    top = max(top, FUSELAGE_TOP(y) + 0.04)
    return width, top


def build_canopy(exterior, glass, frame, airframe):
    count = 25
    ys = [_y(WINDSCREEN_S + (CANOPY_REAR_S - WINDSCREEN_S) * i / 19.0) for i in range(20)]
    rings = []
    for y in ys:
        width, top = canopy_profile(y)
        base = min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03
        rings.append(canopy_ring(y, width, top, base, count=count))
    mesh_object(
        "Canopy",
        [v for ring in rings for v in ring],
        [(i * count + j, i * count + j + 1, (i + 1) * count + j + 1, (i + 1) * count + j)
         for i in range(len(rings) - 1) for j in range(count - 1)],
        exterior, glass, smooth=True, split_angle_deg=58.0,
    )
    for name, s, radius in (("Foot", WINDSCREEN_S + 0.02, 0.022),
                            ("Windscreen", WINDSCREEN_S + 0.28, 0.024),
                            ("Rear", CANOPY_REAR_S - 0.02, 0.024)):
        y = _y(s)
        width, top = canopy_profile(y)
        base = min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03
        tube_from_points(f"CanopyFrame{name}",
                         canopy_ring(y, width + 0.004, top + 0.004, base=base, count=19),
                         radius, exterior, frame)
    for side in (-1.0, 1.0):
        points = [(side * canopy_profile(y)[0], y,
                   min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.02) for y in ys]
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", points, 0.016,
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

    box("CockpitFloor", (0.0, -0.05, -0.09), (0.74, 1.55, 0.05), cockpit, interior)
    box("CockpitWallL", (-0.31, -0.05, 0.19), (0.05, 1.55, 0.50), cockpit, interior)
    box("CockpitWallR", (0.31, -0.05, 0.19), (0.05, 1.55, 0.50), cockpit, interior)
    box("CockpitRear", (0.0, -0.82, 0.19), (0.58, 0.06, 0.52), cockpit, interior)
    box("CockpitFront", (0.0, 0.80, 0.22), (0.66, 0.06, 0.62), cockpit, interior)

    box("CoamingFront", (0.0, 0.78, 0.57), (0.60, 0.10, 0.07), cockpit, leather,
        rotation=(math.radians(-8.0), 0.0, 0.0))
    box("CoamingL", (-0.32, -0.05, SILL_Z - 0.03), (0.06, 1.52, 0.05), cockpit, leather)
    box("CoamingR", (0.32, -0.05, SILL_Z - 0.03), (0.06, 1.52, 0.05), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"CanopySill{suffix}", (side * 0.32, -0.05, SILL_Z - 0.015),
            (0.03, 1.42, 0.022), cockpit, metal)
        for index, y in enumerate((-0.64, -0.32, 0.00, 0.32, 0.64)):
            box(f"SidewallRib{suffix}{index}", (side * 0.29, y, 0.22),
                (0.022, 0.04, 0.36), cockpit, interior)

    # British fighter panel: blind-flying panel left, engine gauges right.
    tilt = math.radians(-8.0)
    box("InstrumentPanel", (0.0, 0.70, 0.42), (0.52, 0.06, 0.40), cockpit, dark,
        rotation=(tilt, 0.0, 0.0))
    box("PanelFace", (0.0, 0.668, 0.42), (0.48, 0.02, 0.34), cockpit, face,
        rotation=(tilt, 0.0, 0.0))
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"PanelSide{suffix}", (side * 0.32, 0.71, 0.42),
            (0.20, 0.05, 0.32), cockpit, dark,
            rotation=(tilt, 0.0, side * math.radians(24.0)))
        box(f"SwitchBlock{suffix}", (side * 0.32, 0.681, 0.39),
            (0.13, 0.02, 0.14), cockpit, face,
            rotation=(tilt, 0.0, side * math.radians(24.0)))
        for index in range(3):
            cylinder(f"Switch{suffix}{index}",
                     (side * (0.28 + 0.04 * index), 0.672, 0.405),
                     0.007, 0.03, cockpit, metal, axis=(0.0, 1.0, 0.0), vertices=10)
    box("GlareShield", (0.0, 0.72, 0.61), (0.60, 0.14, 0.03), cockpit, leather,
        rotation=(math.radians(-14.0), 0.0, 0.0))

    for i in range(8):
        x = (-1.5 + (i % 4)) * 0.105
        z = 0.505 - (i // 4) * 0.115
        cylinder(f"Gauge{i}", (x, 0.658, z), 0.046, 0.018, cockpit, metal,
                 axis=(0.0, 1.0, 0.0), vertices=18)
        cylinder(f"GaugeFace{i}", (x, 0.650, z), 0.037, 0.016, cockpit, face,
                 axis=(0.0, 1.0, 0.0), vertices=18)
    cylinder("Compass", (0.0, 0.654, 0.59), 0.026, 0.02, cockpit, dark,
             axis=(0.0, 1.0, 0.0), vertices=14)

    needle_names = ("NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
                    "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil")
    for index, name in enumerate(needle_names):
        x = (-1.5 + (index % 4)) * 0.105
        z = 0.505 - (index // 4) * 0.115
        gauge_needle(name, (x, 0.637, z), 0.039, cockpit, mats["needle"])

    # Seat, cushions, armour, Sutton harness.
    box("SeatPan", (0.0, -0.30, 0.02), (0.42, 0.38, 0.08), cockpit, leather)
    box("SeatCushion", (0.0, -0.28, 0.07), (0.36, 0.30, 0.04), cockpit, leather)
    box("SeatBack", (0.0, -0.52, 0.30), (0.42, 0.09, 0.50), cockpit, leather)
    box("BackCushion", (0.0, -0.475, 0.32), (0.34, 0.04, 0.38), cockpit, leather)
    box("SeatArmour", (0.0, -0.60, 0.32), (0.46, 0.04, 0.56), cockpit, dark)
    box("HeadArmour", (0.0, -0.62, 0.64), (0.36, 0.035, 0.24), cockpit, dark)
    box("Headrest", (0.0, -0.555, 0.60), (0.18, 0.09, 0.12), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"Harness{suffix}", (side * 0.11, -0.46, 0.35),
            (0.045, 0.028, 0.40), cockpit, harness,
            rotation=(math.radians(7.0), 0.0, 0.0))
        box(f"HarnessBuckle{suffix}", (side * 0.11, -0.425, 0.17),
            (0.065, 0.04, 0.05), cockpit, metal)
    box("LapBelt", (0.0, -0.37, 0.10), (0.34, 0.045, 0.04), cockpit, harness)

    cylinder_between("ControlColumn", (0.0, 0.40, -0.05), (0.0, 0.34, 0.24),
                     0.026, cockpit, metal)
    box("ControlBoot", (0.0, 0.40, -0.01), (0.10, 0.12, 0.07), cockpit, dark)
    box("ControlGrip", (0.0, 0.335, 0.285), (0.10, 0.10, 0.10), cockpit, dark)
    cylinder("ControlButton", (0.0, 0.32, 0.335), 0.011, 0.018, cockpit, metal,
             axis=(0.0, 0.0, 1.0), vertices=10)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"Pedal{suffix}", (side * 0.16, 0.72, -0.035), (0.14, 0.05, 0.18),
            cockpit, metal, rotation=(math.radians(18.0), 0.0, 0.0))

    box("ThrottleBase", (-0.33, 0.44, 0.18), (0.09, 0.32, 0.07), cockpit, dark)
    cylinder_between("ThrottleLever", (-0.33, 0.46, 0.20), (-0.33, 0.38, 0.34),
                     0.018, cockpit, metal)
    box("ThrottleGrip", (-0.33, 0.365, 0.365), (0.04, 0.07, 0.04), cockpit, dark)
    box("PropBase", (-0.34, 0.30, 0.17), (0.06, 0.14, 0.05), cockpit, dark)
    box("PropGrip", (-0.34, 0.26, 0.23), (0.04, 0.055, 0.03), cockpit, dark)
    box("MixtureBase", (-0.33, 0.16, 0.16), (0.06, 0.14, 0.05), cockpit, dark)
    box("MixtureGrip", (-0.33, 0.12, 0.22), (0.04, 0.055, 0.03), cockpit, dark)

    # RAF Type G reflector sight.
    box("TypeGBase", (0.0, 0.60, 0.56), (0.13, 0.13, 0.08), cockpit, dark)
    box("TypeGArm", (0.0, 0.59, 0.605), (0.045, 0.05, 0.07), cockpit, metal)
    box("TypeGGlass", (0.0, 0.58, 0.66), (0.16, 0.010, 0.13), cockpit, mats["glass"])
    box("TypeGShade", (0.0, 0.565, 0.695), (0.18, 0.08, 0.022), cockpit, dark)

    box("MapPocket", (0.37, -0.38, 0.22), (0.018, 0.22, 0.18), cockpit, interior)


# ---------------------------------------------------------------------------
# Details
# ---------------------------------------------------------------------------


def disc_mesh(name, center, ring_points, collection, mat):
    verts = [center] + list(ring_points)
    n = len(ring_points)
    faces = [(0, i + 1, (i + 1) % n + 1) for i in range(n)]
    return mesh_object(name, verts, faces, collection, mat, smooth=False)


def build_cowl(exterior, mats):
    """Sabre cowl, chin radiator and the radiator matrix/exit."""
    dark = mats["dark"]
    metal = mats["metal"]
    airframe = mats["airframe"]

    mouth_y = _y(0.66)
    width, top, bottom, mid = fuselage_station_at(mouth_y)
    height_half = 0.5 * (top - bottom)
    disc_mesh("CowlRecess", (0.0, mouth_y + 0.10, mid),
              [(0.58 * width * math.cos(2.0 * math.pi * i / 36.0), mouth_y + 0.10,
                mid + 0.58 * height_half * math.sin(2.0 * math.pi * i / 36.0))
               for i in range(36)], exterior, dark)
    ring_in, ring_out = 0.26, 0.52
    verts = []
    for radius in (ring_in, ring_out):
        for i in range(40):
            angle = 2.0 * math.pi * i / 40.0
            verts.append((radius * width * math.cos(angle), mouth_y + 0.06,
                          mid + radius * height_half * math.sin(angle)))
    faces = []
    for i in range(40):
        j = (i + 1) % 40
        faces.append((i, j, 40 + j, 40 + i))
    mesh_object("CowlLip", verts, faces, exterior, metal, smooth=False)

    # Chin radiator: a deep oval intake under the nose feeding the fairing that
    # runs aft under the centre fuselage (the card's "DEEP SCOOP"). Heights are
    # drawing-profile metres shifted by BP.dz like every other anchor.
    rings = []
    for s_sta, half_w, top_z, bottom_z in (
            (0.66, 0.16, -0.30, -0.62), (0.90, 0.30, -0.28, -1.00),
            (1.20, 0.36, -0.26, -1.30), (1.55, 0.38, -0.30, -1.43),
            (2.00, 0.40, -0.34, -1.43), (2.50, 0.40, -0.38, -1.22),
            (3.00, 0.39, -0.42, -1.12), (3.60, 0.38, -0.46, -1.08),
            (4.20, 0.36, -0.50, -1.05), (4.80, 0.32, -0.58, -1.02),
            (5.20, 0.26, -0.70, -1.00), (5.50, 0.14, -0.85, -0.99)):
        y = _y(s_sta)
        centre_z = 0.5 * (_pz(top_z) + _pz(bottom_z))
        radius_z = 0.5 * (_pz(bottom_z) - _pz(top_z))
        rings.append([(half_w * math.cos(2.0 * math.pi * k / 22.0), y,
                       centre_z - radius_z * math.sin(2.0 * math.pi * k / 22.0))
                      for k in range(22)])
    loft("ChinRadiator", rings, exterior, airframe, cap_start=True, cap_end=True,
         split_angle_deg=40.0)
    # Dark intake mouth and the radiator matrix behind it.
    mouth_y = _y(0.74)
    disc_mesh("RadiatorMouth", (0.0, mouth_y + 0.02, _pz(-0.92)),
              [(0.31 * math.cos(2.0 * math.pi * i / 28.0), mouth_y + 0.02,
                _pz(-0.92) + 0.31 * math.sin(2.0 * math.pi * i / 28.0)) for i in range(28)],
              exterior, dark)
    for i in range(7):
        box(f"RadiatorFin{i}", (0.0, _y(1.05 + 0.16 * i), _pz(-1.12)),
            (0.50, 0.02, 0.20), exterior, metal)
    # Radiator exit flap under the rear of the fairing.
    box("RadiatorExit", (0.0, _y(5.20), _pz(-1.00)), (0.42, 0.18, 0.02), exterior, dark,
        rotation=(math.radians(12.0), 0.0, 0.0))


def build_details(exterior, mats):
    metal = mats["metal"]
    dark = mats["dark"]
    airframe = mats["airframe"]

    # Six Sabre exhaust stubs per side (three per bank pair), raked out and aft.
    for side in (-1.0, 1.0):
        for i in range(6):
            y = _y(0.95 + i * 0.19)
            z = _z(-0.10)
            base = (fuselage_side_x(y, z, side, -0.02), y, z)
            cylinder_between(f"Exhaust{'+' if side > 0 else '-'}_{i}", base,
                             (base[0] + side * 0.075, y - 0.11, z - 0.05),
                             0.042, exterior, dark, vertices=12)

    # Four short-barrel 20 mm Hispano Mk V cannon (two per wing), muzzles almost
    # flush with the leading edge. The plan draws the barrels at x +-2.60 and
    # +-2.90 m, projecting only about 0.10 m ahead of the LE.
    for side in (-1.0, 1.0):
        for index, gun_x in enumerate((2.60, 2.90)):
            x = side * gun_x
            le_y, _ = WING.edges(x)
            z = wing_point(gun_x / SPAN_HALF, 0.03, True)[2] - 0.02
            cylinder(f"GunFairing{side:+.0f}{index}", (x, le_y + 0.02, z),
                     0.060, 0.16, exterior, airframe, axis=(0.0, 1.0, 0.0), vertices=14)
            cylinder_between(f"GunBarrel{side:+.0f}{index}", (x, le_y - 0.08, z),
                             (x, le_y + 0.10, z), 0.021, exterior, metal,
                             vertices=10)

    # Pitot under the starboard wing.
    px = 4.60
    le_y, _ = WING.edges(px)
    pz = wing_lower_z(px, le_y - 0.10) - 0.05
    cylinder_between("PitotMast", (px, le_y - 0.10, pz + 0.02),
                     (px, le_y - 0.10, pz - 0.13), 0.016, exterior, metal, vertices=8)
    cylinder_between("Pitot", (px, le_y - 0.10, pz - 0.13),
                     (px, le_y + 0.40, pz - 0.13), 0.014, exterior, metal, vertices=8)

    # Antenna mast and the late bayonet IFF aerial under the centre section.
    mast_y = _y(MAST_S)
    mast_top = _pz(0.83)
    cylinder_between("AntennaMast", (0.0, mast_y, FUSELAGE_TOP(mast_y) - 0.02),
                     (0.0, mast_y - 0.02, mast_top), 0.016, exterior, dark, vertices=8)
    # The side card draws a thin vent/pitot under the centre section at s 4.6.
    cylinder_between("IFFBayonet", (0.0, _y(4.60), _pz(-1.35)),
                     (0.0, _y(4.60), _pz(-1.48)), 0.012, exterior, dark, vertices=8)

    # Fuel filler caps on the spine and the port wing.
    for s, radius in ((6.05, 0.07), (6.85, 0.05)):
        y = _y(s)
        cylinder(f"FuelCap{s:.2f}", (0.0, y, FUSELAGE_TOP(y) + 0.004), radius, 0.012,
                 exterior, metal, axis=(0.0, 1.0, 0.0), vertices=16)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for s in (0.85, 1.10, 1.35, 1.60, 1.90, 2.20, 2.55, 2.90, 3.25, 3.65, 4.05,
              4.45, 4.85, 5.25, 5.65, 6.05, 6.45, 6.85, 7.25, 7.65, 8.05,
              8.45, 8.85, 9.25, 9.55):
        y = _y(s)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 28.0) for i in range(28)]
        tube_from_points(f"PanelFrame{s:.2f}", points, 0.010, exterior, line, resolution=0)
        rivet_strip(f"RivetsFrame{s:.2f}", points, exterior, line)

    y_values = [_y(SPINNER_BACK_S + 0.10 + 0.20 * i) for i in range(48)
                if SPINNER_BACK_S + 0.10 + 0.20 * i < FUSELAGE_END_S - 0.1]
    for angle in (0.0, math.pi, math.pi * 1.5, math.pi * 0.25, math.pi * 1.75):
        points = [fuselage_surface_point(y, angle) for y in y_values]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.009, exterior, line,
                         resolution=0)
        rivet_strip(f"RivetsLongitude{angle:.2f}", points, exterior, line)

    for t in (-0.94, -0.78, -0.62, -0.46, -0.30, -0.14, 0.14, 0.30, 0.46, 0.62, 0.78, 0.94):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingRib{t:+.2f}{upper}", points, exterior, line)
    for c in (0.20, 0.50, 0.78):
        for upper in (True, False):
            points = [wing_point(-0.95 + 1.90 * i / 16.0, c, upper) for i in range(17)]
            tube_from_points(f"WingSpan{c:.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingSpan{c:.2f}{upper}", points, exterior, line)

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


def grid_unwrap(objects, columns: int = 4) -> None:
    """Unwrap each painted mesh into its own atlas cell.

    The shared multi-object `bpy.ops.uv.pack_islands` in this Blender build
    packed the Tempest's islands into an 18 %-wide strip, leaving the 4K
    atlas mostly black. A deterministic object grid gives every mesh a full
    cell instead; the bake projects by world position, so the layout is only
    a resolution choice.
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
    """Keep side codes/stripes on the fuselage and fin, not the tailplane.

    The side projection is two-dimensional in (y, z); without the tag the
    rear-fuselage invasion stripes and serial also land on the tailplane and
    wing-root faces at the same (y, z) (playbook lesson 27)."""
    for obj in objects:
        set_side_paint(obj, 0.0)
    for name in ("FuselageFront", "FuselageCenter", "FuselageRear", "Fin", "Rudder"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            set_side_paint(obj, 1.0)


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
    model_dir = os.path.join(root, "game", "assets", "aircraft", "tempest-v", "model")
    source_dir = os.path.join(root, "art", "aircraft", "tempest-v")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")

    texture_dir = os.path.join(model_dir, "textures")
    paint_path = os.path.join(texture_dir, "tempest_v_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "tempest_v_camo_normal.png")
    orm_path = os.path.join(texture_dir, "tempest_v_camo_orm.png")
    os.makedirs(texture_dir, exist_ok=True)
    fast = bool(os.environ.get("AIRCRAFT_FAST"))
    if not fast and not os.path.exists(paint_path):
        # First build: the material needs an image to load before the bake
        # replaces it. Generate the scheme masters and use the side master.
        import subprocess
        subprocess.run(["python3", os.path.join(root, "tools", "textures",
                                                 "gen_paint_scheme.py"),
                        "--aircraft", "tempest-v",
                        "--out", os.path.join(root, "build", "paint", "tempest-v")],
                       check=True)
        import shutil
        shutil.copyfile(os.path.join(root, "build", "paint", "tempest-v",
                                     "side_starboard.png"), paint_path)
    if not fast and not os.path.exists(normal_path):
        # A flat normal map until the first bake writes the real one.
        image = bpy.data.images.new("tempest_v_camo_normal", 4, 4, alpha=False)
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
        "dark": material("dark", (0.035, 0.038, 0.035), 0.82, 0.10),
        "tyre": material("tyre", (0.022, 0.022, 0.022), 0.95, 0.0),
        "glass": material("glass", (0.55, 0.64, 0.66), 0.06, 0.0, alpha=0.30,
                          double_sided=True),
        "interior": material("interior", (0.10, 0.11, 0.09), 0.85, 0.02),
        "leather": material("leather", (0.11, 0.08, 0.05), 0.90, 0.0),
        "harness": material("harness", (0.24, 0.21, 0.12), 0.92, 0.0),
        "needle": material("needle", (0.84, 0.84, 0.78), 0.45, 0.10),
        "gauge_face": material("gauge_face", (0.045, 0.055, 0.045), 0.55, 0.05),
        "panel_line": material("panel_line", (0.030, 0.033, 0.030), 0.90, 0.02),
        "spinner": material("spinner", (0.74, 0.78, 0.65), 0.55, 0.05),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.96, -0.62, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.62, 0.96, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.58, -0.08, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.08, 0.58, exterior, mats["airframe"])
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

    tag_side_paint(collection_objects(exterior))
    consolidate(exterior, cockpit)

    if os.environ.get("AIRCRAFT_FAST"):
        glb_path = os.path.join(model_dir, "tempest-v_lod0.glb")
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
    ao_path = os.path.join(texture_dir, "tempest_v_camo_ao.png")
    bake_atlas_ao(painted, ao_path)
    attach_occlusion(mats["airframe"], ao_path)
    bake_paint(painted, "tempest-v", paint_path, size=4096)
    weather(paint_path)
    albedo = bpy.data.images.get(os.path.basename(paint_path))
    if albedo is not None:
        albedo.reload()
        albedo.pack()

    scene = bpy.context.scene
    scene["aircraft_id"] = "tempest-v"
    scene["display_name"] = "Hawker Tempest V"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = ("Tempest V Series 2, 1944: Napier Sabre "
                              "IIA/IIB, thin H.14/14/37.5 laminar wing, bubble canopy, "
                              "four-blade de Havilland 4.27 m propeller, dorsal fillet, "
                              "four short-barrel 20 mm Hispano Mk V cannon")

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "tempest-v.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, "tempest-v_lod0.glb")
    export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
