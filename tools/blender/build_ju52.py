"""Build the Junkers Ju 52/3m g4e/g7e (spec 0011 W2-12, tier B transport).

Three BMW 132 radials (one on the nose, two in wing nacelles), corrugated
duralumin skin, Junkers "double wing" full-span flaps/ailerons hanging below
the trailing edge, fixed unspatted main gear and a tailwheel.

Shape source: Office of Naval Intelligence (US Navy) 1943 three-view,
public domain (PD-USGov-Military), committed with a sibling `.LICENSE`; the
outlines are `art/aircraft/ju52-3m/profiles.json`, traced by
`tools/blueprint_clean.py` + `tools/blueprint_extract.py`. Paint is data in
`art/aircraft/ju52-3m/scheme.json`.

Run:

    blender --background --threads 6 --python tools/blender/build_ju52.py

Fast shape pass (no atlas or bakes):

    AIRCRAFT_FAST=1 blender --background --threads 6 --python tools/blender/build_ju52.py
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
    image_material,
    join_meshes,
    loft,
    material,
    mesh_object,
    naca_offset,
    new_collection,
    reset_scene,
    tube_from_points,
    uv_unwrap_all,
)
from aircraft_blueprint import Blueprint, Curve, Planform, span_stations  # noqa: E402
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
# Dimensions and frame (metres; Blender +Y nose, +Z up, origin at the sim CoG)
# ---------------------------------------------------------------------------

SPAN = 29.25
SPAN_HALF = SPAN / 2.0
LENGTH = 18.90

# Tier B: no cockpit camera, so the origin is the real CoG. The drawn planform
# gives MAC 3.916 m with its leading edge at s 4.023 m, so 25 % MAC is
# s = 5.002 m; the main-wheel axle is at s 4.45 m (0.55 m ahead) and the
# tailwheel at s 17.7 m, a stable taildragger. The origin is placed 0.45 m
# below the centre-engine thrust line (the wing/fuselage mass centre), so the
# spinner axis is model z +0.45 m and the main-wheel contact z -2.505 m.
COG_S = 5.00
NOSE_Y = COG_S
THRUST_Z = 0.30
BP = Blueprint("ju52-3m", nose_y=NOSE_Y, thrust_z=THRUST_Z)
SIDE_DZ = BP.dz


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return NOSE_Y - s


def _z(rel: float) -> float:
    """Model Z of a drawing profile height (relative to the view centre)."""
    return rel + SIDE_DZ


# Stations from the side/plan masks (metres aft of the nose tip).
DORSAL_GUN_S = 6.10
FIN_LE_S = 15.55
RUDDER_HINGE_S = 17.45
FUSELAGE_END_S = 18.88
TAIL_POINT_Z = 0.18

# Stepped cockpit: the drawn side mask's top edge between s 1.9 and 3.4 is the
# canopy roof/windscreen line, not a smooth fairing on the cabin roof. The
# canopy is a separate, narrower shell on the lowered body shoulder, with a
# tall three-pane windscreen over the centre engine and a framed greenhouse.
CANOPY_TOP = Curve([], anchors=[
    (_y(1.92), _z(0.795)), (_y(2.05), _z(0.95)), (_y(2.20), _z(1.105)),
    (_y(2.40), _z(1.205)), (_y(2.65), _z(1.285)), (_y(2.90), _z(1.345)),
    (_y(3.10), _z(1.385)), (_y(3.25), _z(1.415)), (_y(3.42), _z(1.42))])
CANOPY_HALF = Curve([], anchors=[
    (_y(1.92), 0.42), (_y(2.10), 0.51), (_y(2.40), 0.59),
    (_y(2.80), 0.64), (_y(3.15), 0.64), (_y(3.42), 0.55)])

# The whole fuselage outside the drawing's own outline is windowed and lofted
# through hand anchors read off the side/plan masks at 0.5-1.0 m: the raw
# mask carries the antenna masts, the fixed gear, the wing-root fairing and
# the fin, which are separate parts. Published cabin section 1.65 m wide x
# 1.90 m high inside (ju52archiv / HAW Hamburg D-AQUI data); the drawn external
# skin is 1.80-1.86 m wide, so the half-width is capped at 0.90 m (1.80 m).
# The body top is the *cabin roof*: ahead of the cockpit it follows the nose
# deck and under the canopy it is deliberately lower than the drawn top; the
# separate stepped canopy shell (`CANOPY_*` below) fills the drawn outline.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(-0.10), _y(FUSELAGE_END_S + 0.2))],
    anchors=[(_y(0.00), _z(0.02)), (_y(0.50), _z(0.36)),
             (_y(1.00), _z(0.645)), (_y(1.50), _z(0.78)),
             (_y(1.92), _z(0.66)), (_y(2.20), _z(0.70)),
             (_y(2.55), _z(0.78)), (_y(2.90), _z(0.92)),
             (_y(3.20), _z(1.16)), (_y(3.45), _z(1.38)),
             (_y(3.70), _z(1.43)), (_y(4.00), _z(1.445)),
             (_y(5.00), _z(1.425)), (_y(6.00), _z(1.415)),
             (_y(7.00), _z(1.375)), (_y(8.00), _z(1.335)),
             (_y(9.00), _z(1.285)), (_y(10.00), _z(1.235)),
             (_y(11.00), _z(1.20)), (_y(12.00), _z(1.135)),
             (_y(13.00), _z(1.095)), (_y(14.00), _z(1.055)),
             (_y(15.00), _z(1.015)), (_y(15.55), _z(0.86)),
             (_y(16.50), _z(0.60)), (_y(17.50), _z(0.42)),
             (_y(18.30), _z(0.30)), (_y(FUSELAGE_END_S), TAIL_POINT_Z)],
    radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(-0.10), _y(FUSELAGE_END_S + 0.2))],
    anchors=[(_y(0.00), _z(-0.02)), (_y(0.50), _z(-0.36)),
             (_y(1.00), _z(-0.605)), (_y(1.50), _z(-0.78)),
             (_y(2.00), _z(-0.92)), (_y(2.60), _z(-1.08)),
             (_y(3.20), _z(-1.20)), (_y(4.00), _z(-1.27)),
             (_y(5.00), _z(-1.30)), (_y(6.00), _z(-1.315)),
             (_y(7.00), _z(-1.30)), (_y(8.00), _z(-1.245)),
             (_y(9.00), _z(-1.13)), (_y(10.00), _z(-1.015)),
             (_y(11.00), _z(-0.89)), (_y(12.00), _z(-0.765)),
             (_y(13.00), _z(-0.635)), (_y(14.00), _z(-0.505)),
             (_y(15.00), _z(-0.365)), (_y(16.00), _z(-0.225)),
             (_y(17.00), _z(-0.115)), (_y(17.70), _z(-0.06)),
             (_y(18.30), _z(0.05)), (_y(FUSELAGE_END_S), TAIL_POINT_Z)],
    radius=2)
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(-0.10), _y(FUSELAGE_END_S + 0.2))],
    anchors=[(_y(0.00), 0.04), (_y(0.50), 0.30), (_y(1.00), 0.55),
             (_y(1.50), 0.72), (_y(2.00), 0.82), (_y(2.50), 0.87),
             (_y(3.00), 0.90), (_y(4.00), 0.90), (_y(5.00), 0.90),
             (_y(6.00), 0.90), (_y(7.00), 0.90), (_y(8.00), 0.89),
             (_y(9.00), 0.87), (_y(10.00), 0.85), (_y(11.00), 0.82),
             (_y(12.00), 0.78), (_y(13.00), 0.72), (_y(14.00), 0.65),
             (_y(15.00), 0.56), (_y(16.00), 0.45), (_y(17.00), 0.33),
             (_y(18.00), 0.17), (_y(FUSELAGE_END_S), 0.04)],
    radius=2)

# Corner radii of the nearly rectangular fuselage section (metres). The Ju 52
# fuselage is a rectangular box with strongly rounded corners (ju52archiv:
# "rechteckigem Querschnitt, Ecken stark gerundet"); the cabin is 1.65 m wide
# and 1.90 m high inside, the external skin 1.80 m wide. The box corners are
# kept small enough to read as a slab side in the 3/4 view, with a slightly
# domed roof (r_top > r_bottom, front view).
CORNER_RADIUS_TOP = 0.22
CORNER_RADIUS_BOTTOM = 0.15

# Wing: drawn planform between s 3.17-8.95 at the root and s 5.39-7.02 at the
# tip. The nacelle fronts merge with the wing run in the plan at x 3.2-4.8 m,
# so that band is interpolated between the clean stations (playbook lesson 19).
WING_ROOT_X = 1.70
WING_TIP_X = 14.35
_WING_RAW = BP.planform(y_min=_y(9.6), y_max=_y(2.7), x_min=WING_ROOT_X)
WING_STATIONS = []
for _x, _le, _te in _WING_RAW:
    if 3.25 <= _x <= 4.75:
        continue
    if _x > WING_TIP_X:
        continue
    WING_STATIONS.append((_x, _le, _te))
for _xa in (3.5, 4.0, 4.5):
    _lo = max((r for r in WING_STATIONS if r[0] < _xa), key=lambda r: r[0])
    _hi = min((r for r in WING_STATIONS if r[0] > _xa), key=lambda r: r[0])
    _f = (_xa - _lo[0]) / (_hi[0] - _lo[0])
    WING_STATIONS.append((_xa, _lo[1] + (_hi[1] - _lo[1]) * _f,
                          _lo[2] + (_hi[2] - _lo[2]) * _f))
WING_STATIONS.sort()
WING = Planform(WING_STATIONS, WING_ROOT_X, WING_TIP_X)
WING_ROOT_Z = -0.42
WING_BREAK_X = 2.4
WING_DIHEDRAL = math.radians(5.0)
WING_INCIDENCE = math.radians(1.5)
WING_ROOT_THICKNESS = 0.19     # t/c 19 % at the root (brief: 18-20 %)
WING_TIP_THICKNESS = 0.12      # t/c 12 % at the tip

# Tailplane: the plan's rounded 8.8 m span, root chord s 16.6-18.6; the fin is
# the thin centre strip. Model z from the side tailplane edge at ~0.70 m.
TAIL_STATIONS = [
    (0.00, _y(16.60), _y(18.60)), (0.60, _y(16.62), _y(18.62)),
    (1.20, _y(16.66), _y(18.62)), (1.80, _y(16.72), _y(18.58)),
    (2.40, _y(16.82), _y(18.52)), (3.00, _y(16.96), _y(18.44)),
    (3.50, _y(17.12), _y(18.32)), (3.95, _y(17.34), _y(18.16)),
    (4.25, _y(17.58), _y(17.96)),
]
TAIL = Planform(TAIL_STATIONS, 0.0, 4.35)
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z = 0.70
TAIL_DIHEDRAL = math.radians(0.0)
TAIL_THICKNESS = 0.10

# Engines: one BMW 132 on the nose (axis z +0.45) and two in wing nacelles at
# the plan's +/-3.95 m axes, 0.55 m below the thrust line. NACA cowlings on all
# three (the g4e/g7e instalment; the early g3e had Townend rings). Two-blade
# 2.90 m fixed-pitch props (the recovered-blade stamp reads "JU M (2,9)";
# fliegerweb/ju52archiv). Cowl front at the drawn s 0.90 (the side mask's thin
# s 0.0-0.9 band is the spinner/shaft, not the cowl face); wing cowl fronts at
# the drawn s 2.10.
NACELLE_X = 3.95
NACELLE_Z = -0.66
NACELLE_FRONT_S = 2.10
NACELLE_REAR_S = 5.30
NACELLE_RADIUS = 0.65
SPINNER_TIP_S = 1.85
PROP_S = 1.95
PROP_RADIUS = 2.90 / 2.0

CENTRE_COWL_FRONT_S = 0.90
CENTRE_COWL_REAR_S = 2.05
CENTRE_COWL_RADIUS = 0.64
CENTRE_SPINNER_TIP_S = 0.00
CENTRE_PROP_S = 0.42

# Fixed unspatted gear: published track 4.00 m and wheelbase 13.45 m.
# The main wheel is at s 4.45 m and the tailwheel at s 17.70 m. Their bottom
# heights are set by the matching flight-model contacts.
MAIN_GEAR_X = 2.00
MAIN_WHEEL_S = 4.45
MAIN_WHEEL_RADIUS = 0.38
MAIN_CONTACT_Z = -2.655
TAIL_WHEEL_S = 17.70
TAIL_WHEEL_RADIUS = 0.19
TAIL_CONTACT_Z = -0.125
MAIN_AXLE_Z = MAIN_CONTACT_Z + MAIN_WHEEL_RADIUS
TAIL_AXLE_Z = TAIL_CONTACT_Z + TAIL_WHEEL_RADIUS


def fuselage_station_at(y):
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.44 * (top - bottom)
    return width, top, bottom, mid


def section_radii(width, top, bottom):
    """Top/bottom corner radii for a station, clamped on the nose/tail cone."""
    height = max(top - bottom, 1e-6)
    r_top = min(CORNER_RADIUS_TOP, 0.40 * height, 0.45 * width)
    r_bottom = min(CORNER_RADIUS_BOTTOM, 0.40 * height, 0.45 * width)
    return max(r_top, 1e-4), max(r_bottom, 1e-4)


def flute(phase):
    return 0.0025 * (1.0 - math.cos(2.0 * math.pi * phase))


def box_section(y, half_width, z_top, z_bottom):
    """Nearly rectangular fuselage ring with small rounded corners.

    The perimeter is walked counter-clockwise in the (x, z) plane from the
    starboard side, matching :func:`aircraft_blueprint.egg_section`'s winding:
    right side bottom->top, top-right corner, roof right->left, top-left
    corner, left side top->bottom, bottom-left corner, floor left->right,
    bottom-right corner. Every station keeps the same vertex count so the loft
    can join them.
    """
    w = max(half_width, 1e-4)
    t, b = z_top, z_bottom
    r_top, r_bot = section_radii(w, t, b)
    n_side, n_corner = 2, 4

    def line(x0, z0, x1, z1, n):
        return [(x0 + (x1 - x0) * i / (n - 1), z0 + (z1 - z0) * i / (n - 1))
                for i in range(n)]

    def arc(cx, cz, r, a0, a1, n):
        return [(cx + r * math.cos(a0 + (a1 - a0) * i / (n - 1)),
                 cz + r * math.sin(a0 + (a1 - a0) * i / (n - 1)))
                for i in range(n)]

    quarter = 0.5 * math.pi
    pts = []
    pts += line(w, b + r_bot, w, t - r_top, n_side)                 # right side
    pts += arc(w - r_top, t - r_top, r_top, 0.0, quarter, n_corner)  # TR
    # 32 longitudinal flutes across the 1.36 m flat cabin roof. Fade the
    # displacement at the canopy and tail rather than leaving exposed ends.
    roof_flutes = 32
    nose_dist = COG_S - y
    relief = max(0.0, min(1.0, (nose_dist - 3.45) / 0.65, (15.8 - nose_dist) / 1.4))
    for i in range(3 * roof_flutes + 1):
        x = (w - r_top) * (1.0 - 2.0 * i / (3 * roof_flutes))
        pts.append((x, t + relief * flute(i / 3.0)))
    pts += arc(-(w - r_top), t - r_top, r_top, quarter, 2 * quarter, n_corner)
    pts += line(-w, t - r_top, -w, b + r_bot, n_side)                # left side
    pts += arc(-(w - r_bot), b + r_bot, r_bot, 2 * quarter, 3 * quarter, n_corner)
    pts += line(-(w - r_bot), b, w - r_bot, b, n_side)               # floor
    pts += arc(w - r_bot, b + r_bot, r_bot, 3 * quarter, 4 * quarter, n_corner)

    closed = []
    for point in pts:
        if not closed or (abs(point[0] - closed[-1][0]) > 1e-7
                          or abs(point[1] - closed[-1][1]) > 1e-7):
            closed.append(point)
    if len(closed) > 1 and (abs(closed[0][0] - closed[-1][0]) < 1e-7
                            and abs(closed[0][1] - closed[-1][1]) < 1e-7):
        closed.pop()
    return [(x, y, z) for x, z in closed]


def section_profile(y):
    """Half-width, top, bottom and corner radii at a station (for the report)."""
    width, top, bottom, _ = fuselage_station_at(y)
    r_top, r_bot = section_radii(width, top, bottom)
    return width, top, bottom, r_top, r_bot


def stations(s0, s1, step):
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


def build_fuselage(exterior, mat):
    longitudinal = stations(0.02, 3.7, 0.30)[:-1] + stations(3.7, FUSELAGE_END_S, 0.50)
    rings = [box_section(y, *section_profile(y)[:3]) for y in map(_y, longitudinal)]
    loft("Fuselage", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)


def wing_z(x):
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_BREAK_X)


def wing_planform(t):
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    a = abs(t)
    if a > 0.985:
        # Square-ish tip with a ~0.2 m rounded corner: keep the drawn chord to
        # 1.5 % of the half span from the tip, then close it on a quarter
        # circle. A linear collapse (the first pass) drew a pointed tip.
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, min(1.0, (a - 0.985) / 0.015))
        scale = math.sqrt(max(0.0, 1.0 - f * f))
        le_y = mid + (le_y - mid) * scale
        te_y = mid + (te_y - mid) * scale
    return x, max(le_y - te_y, 0.004), le_y, wing_z(x)


def wing_thickness(t):
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t, chord_fraction, upper):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, _ = naca_offset(0.02, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.0) * (abs(t) ** 1.4)
    dz_inc = (0.5 - chord_fraction) * chord * math.tan(WING_INCIDENCE)
    return (x,
            le_y + dy * math.cos(twist) - (dz + dz_inc) * math.sin(twist),
            z_center + (dz + dz_inc) * math.cos(twist) + dy * math.sin(twist))


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 18)]
    half = sorted(set(half + [WING_BREAK_X / SPAN_HALF, 0.985, 0.994]))
    span = [-t for t in reversed(half[1:])] + half
    baseline = [0.5 * (1.0 - math.cos(math.pi * i / 25)) for i in range(26)]
    # Extra upper-skin samples at ~40 mm pitch measured on the root chord.
    start, pitch, ribs = 0.17, 0.008, 44
    ribbed = sorted(set(baseline + [start + pitch * i / 3 for i in range(3 * ribs + 1)]))
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.0) * (abs(t) ** 1.4)
        section = []
        relief = max(0.0, min(1.0, (abs(x) - 0.9) / 0.7, (0.985 - abs(t)) / 0.04))
        for upper, fraction in ([(True, f) for f in ribbed]
                                + [(False, f) for f in reversed(baseline[1:-1])]):
            yc, yt, theta = naca_offset(0.02, 0.4, wing_thickness(t), fraction)
            sign = 1 if upper else -1
            cx = fraction - sign * yt * math.sin(theta)
            cz = yc + sign * yt * math.cos(theta)
            dz = cz * chord + (0.5 - cx) * chord * math.tan(WING_INCIDENCE)
            if upper and start < fraction < start + pitch * ribs:
                dz += relief * flute((fraction - start) / pitch)
            section.append((x,
                            le_y - cx * chord * math.cos(twist) - dz * math.sin(twist),
                            z_center + dz * math.cos(twist) - cx * chord * math.sin(twist)))
        rings.append(section)
    loft("Wing", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)


def build_double_wing(name, t0, t1, exterior, mat, chord0=0.66, chord1=1.02,
                      drop=0.10):
    """A Junkers double-wing surface hanging below the trailing edge.

    The real auxiliary wing/aileron is a separate aerofoil below the main
    trailing edge, not a thin plate: the drawn side view shows it as a distinct
    surface 0.10-0.15 m below the wing. A 0.06 m thick section with the hinge
    dropped 0.10 m reads in the side and 3/4 views.
    """
    t_mid = 0.5 * (t0 + t1)
    x_mid, chord_mid, le_mid, z_mid = wing_planform(t_mid)
    hinge = (x_mid, le_mid - chord0 * chord_mid, z_mid - drop)
    rings = []
    for i in range(13):
        t = t0 + (t1 - t0) * i / 12.0
        upper0 = wing_point(t, chord0, True)
        upper1 = wing_point(t, chord1, True)
        lower1 = wing_point(t, chord1, False)
        lower0 = wing_point(t, chord0, False)
        eps = 0.030
        rings.append([
            (upper0[0] - hinge[0], upper0[1] - hinge[1], upper0[2] - hinge[2] - drop + eps),
            (upper1[0] - hinge[0], upper1[1] - hinge[1], upper1[2] - hinge[2] - drop + eps),
            (lower1[0] - hinge[0], lower1[1] - hinge[1], lower1[2] - hinge[2] - drop - eps),
            (lower0[0] - hinge[0], lower0[1] - hinge[1], lower0[2] - hinge[2] - drop - eps),
        ])
    obj = loft(name, rings, exterior, mat, cap_start=True, cap_end=True,
               split_angle_deg=32.0)
    obj.location = hinge


def tail_z(x):
    return TAIL_Z + abs(x) * math.tan(TAIL_DIHEDRAL)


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
    half = span_stations(TAIL_SPAN_HALF, 17)
    xs = [-x for x in reversed(half[1:])] + half
    rings = []
    for x in xs:
        le_y, te_y = tail_edges(x)
        chord = max(le_y - te_y, 0.004)
        zc = tail_z(x)
        rings.append([(x, le_y - cx * chord, zc + cz * chord)
                      for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=16)])
    loft("Tailplane", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x0, x1 = side * 0.16, side * 0.95 * TAIL_SPAN_HALF
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        hinge = (x_mid, le_mid - 0.68 * (le_mid - te_mid), tail_z(x_mid))
        rings = []
        for i in range(9):
            x = x0 + (x1 - x0) * i / 8.0
            le_y, te_y = tail_edges(x)
            chord = max(le_y - te_y, 0.004)
            zc = tail_z(x)
            hh = naca_offset(0.0, 0.4, TAIL_THICKNESS, 0.68)[1] * chord
            pts = ((x, le_y - 0.68 * chord, zc + hh + 0.003),
                   (x, te_y, zc + 0.002), (x, te_y, zc - 0.002),
                   (x, le_y - 0.68 * chord, zc - hh - 0.003))
            rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in pts])
        obj = loft(f"Elevator{suffix}", rings, exterior, mat, cap_start=True,
                   cap_end=True, split_angle_deg=32.0)
        obj.location = hinge

    build_fin(exterior, mat)


def build_fin(exterior, mat):
    """Rounded fin and rudder from the side-view outline."""
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = 0.60
    outline = BP.fin_outline(y_min=_y(19.4), y_max=_y(15.2),
                             z_min=root_z, radius=1)
    if not outline:
        raise SystemExit("ju52 fin outline empty")
    zs = [z for z, _, _ in outline]
    top_z = zs[-1]

    def at(z):
        if z <= zs[0]:
            return outline[0][1], outline[0][2]
        if z >= zs[-1]:
            return outline[-1][1], outline[-1][2]
        i = max(0, min(len(zs) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
        f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
        return (outline[i][1] + (outline[i + 1][1] - outline[i][1]) * f,
                outline[i][2] + (outline[i + 1][2] - outline[i][2]) * f)

    levels = [root_z + (top_z - root_z) * i / 18.0 for i in range(19)]
    hinge_z = 0.5 * (root_z + top_z)
    fin_rings, rudder_rings = [], []
    for z in levels:
        le_y, te_y = at(z)
        if z <= root_z + 0.05:
            le_y, te_y = _y(FIN_LE_S), _y(18.55)
        chord = max(le_y - te_y, 0.05)
        hinge = min(max(hinge_y, te_y + 0.05), le_y - 0.10)
        hf = (le_y - hinge) / chord
        thickness = 0.17 - 0.10 * (z - root_z) / max(top_z - root_z, 1e-6)

        def point(xc, sign):
            return (sign * naca_offset(0.0, 0.4, thickness / chord, xc)[1] * chord,
                    le_y - xc * chord, z)

        fin_xs = [hf * 0.5 * (1.0 - math.cos(math.pi * i / 13.0)) for i in range(14)]
        rud_xs = [hf + (1.0 - hf) * i / 8.0 for i in range(9)]
        fin_rings.append([point(xc, 1.0) for xc in fin_xs]
                         + [point(xc, -1.0) for xc in reversed(fin_xs[1:])])
        rudder_rings.append([(p[0], p[1] - hinge_y, p[2] - hinge_z)
                             for p in ([point(xc, 1.0) for xc in rud_xs]
                                       + [point(xc, -1.0) for xc in reversed(rud_xs[:-1])])])
    loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)
    rudder = loft("Rudder", rudder_rings, exterior, mat, cap_start=True,
                  cap_end=True, split_angle_deg=32.0)
    # A 12 mm hinge gap keeps the rudder a distinct, angular surface instead of
    # a smooth continuation of the fin (the drawing shows the hinge line).
    rudder.location = (0.0, hinge_y - 0.012, hinge_z)


def empty(name, location, collection):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.22
    obj.location = location
    return obj


def parent_keep(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def nacelle_ring(x, st, radius, zc, count=28, flatten=0.95):
    y = _y(st)
    return [(x + radius * math.cos(2.0 * math.pi * i / count), y,
             zc + flatten * radius * math.sin(2.0 * math.pi * i / count))
            for i in range(count)]


def annulus(name, center, r_inner, r_outer, segments, collection, mat):
    x_c, y, z_c = center
    verts = []
    for i in range(segments):
        angle = 2.0 * math.pi * i / segments
        c, s = math.cos(angle), math.sin(angle)
        verts.append((x_c + r_inner * c, y, z_c + r_inner * s))
        verts.append((x_c + r_outer * c, y, z_c + r_outer * s))
    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        faces.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
    return mesh_object(name, verts, faces, collection, mat, smooth=False)


def nacelle_centre_z(st):
    f = min(1.0, max(0.0, (st - NACELLE_FRONT_S) / (NACELLE_REAR_S - NACELLE_FRONT_S)))
    return NACELLE_Z + 0.10 * f


def build_propeller(name, x, z, prop_s, tip_s, radius, exterior, mats, spin=True,
                    spinner_len=0.46):
    # Two-blade fixed-pitch prop.
    prop = empty(name, (x, _y(prop_s), z), exterior)
    all_verts, all_faces = [], []
    for blade in range(2):
        angle = math.pi * blade + math.radians(8.0)
        ca, sa = math.cos(angle), math.sin(angle)
        ring_indices = []
        for r in [0.22, 0.45, 0.75, 1.05, 1.30, radius]:
            chord = 0.30 + 0.16 * math.sin(math.pi * min(1.0, (r - 0.22) / (radius - 0.22)))
            pitch = math.radians(44.0 - 26.0 * (r - 0.22) / (radius - 0.22))
            section = airfoil_loop(0.05, 0.4, 0.13, count=10)
            start = len(all_verts)
            for cx, cz in section:
                z_local = (cx - 0.35) * chord
                y_local = cz * chord
                y_rot = y_local * math.cos(pitch) - z_local * math.sin(pitch)
                z_rot = y_local * math.sin(pitch) + z_local * math.cos(pitch)
                all_verts.append((x + r * ca - z_rot * sa, _y(prop_s) + y_rot,
                                  z + r * sa + z_rot * ca))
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
    blades = mesh_object(f"{name}Blades", all_verts, all_faces, exterior,
                         mats["dark"], smooth=True, split_angle_deg=35.0)
    parent_keep(blades, prop)
    if spin:
        rings = []
        for f, rr in ((0.00, 0.02), (0.22, 0.12), (0.48, 0.22),
                      (0.74, 0.30), (1.00, 0.33)):
            rings.append(nacelle_ring(x, tip_s + f * spinner_len, rr, z, count=20))
        loft(f"{name}Spinner", rings, exterior, mats["spinner"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)


def build_engines(exterior, mats):
    # Centre engine: NACA cowl with a blunt lip at the drawn s 0.90. The spinner
    # (0.55 m) and a short shaft cover the drawn s 0.0-0.9 thin band.
    x = 0.0
    profile = [
        (CENTRE_COWL_FRONT_S, 0.62), (CENTRE_COWL_FRONT_S + 0.08, 0.64),
        (1.15, 0.635), (1.40, 0.61), (1.65, 0.57), (1.90, 0.50),
        (CENTRE_COWL_REAR_S, 0.42),
    ]
    rings = [nacelle_ring(x, st, r, THRUST_Z, flatten=1.0) for st, r in profile]
    loft("CentreCowl", rings, exterior, mats["airframe"], cap_start=False,
         cap_end=True, split_angle_deg=36.0)
    annulus("CentreCowlLip", (x, _y(CENTRE_COWL_FRONT_S), THRUST_Z),
            0.44, 0.62, 32, exterior, mats["dark"])
    cylinder("CentreCowlMouth", (x, _y(CENTRE_COWL_FRONT_S + 0.03), THRUST_Z),
             0.44, 0.10, exterior, mats["dark"], axis=(0.0, 1.0, 0.0),
             vertices=24)
    cylinder_between("CentreSpinnerShaft",
                     (x, _y(0.55), THRUST_Z), (x, _y(0.92), THRUST_Z),
                     0.075, exterior, mats["spinner"], vertices=12)
    for k in (-1.0, 1.0):
        for i in range(6):
            st = 1.05 + 0.15 * i
            angle = math.radians(-36.0)
            r = 0.62
            base = (x + k * r * math.cos(angle), _y(st),
                    THRUST_Z + r * math.sin(angle))
            tip = (base[0] + k * 0.10, base[1] - 0.12, base[2] - 0.04)
            cylinder_between(f"CentreExhaust{k:+.0f}{i}", base, tip, 0.030,
                             exterior, mats["dark"], vertices=8)
    build_propeller("Propeller", x, THRUST_Z, CENTRE_PROP_S, CENTRE_SPINNER_TIP_S,
                    PROP_RADIUS, exterior, mats, spinner_len=0.55)

    # Wing engines: blunt NACA cowls with a lip, a dark mouth and the spinner
    # protruding; the nacelle then fairs into the wing trailing edge.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        xx = side * NACELLE_X
        zc = NACELLE_Z
        profile = [
            (NACELLE_FRONT_S, 0.62), (NACELLE_FRONT_S + 0.10, 0.65),
            (2.45, 0.64), (2.85, 0.60), (3.30, 0.54), (3.80, 0.44),
            (4.30, 0.32), (4.80, 0.18), (NACELLE_REAR_S, 0.06),
        ]
        rings = [nacelle_ring(xx, st, r, nacelle_centre_z(st)) for st, r in profile]
        loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
             cap_start=False, cap_end=True, split_angle_deg=36.0)
        annulus(f"NacelleLip{suffix}", (xx, _y(NACELLE_FRONT_S), zc),
                0.44, 0.62, 28, exterior, mats["dark"])
        cylinder(f"NacelleMouth{suffix}",
                 (xx, _y(NACELLE_FRONT_S + 0.03), zc), 0.44, 0.10,
                 exterior, mats["dark"], axis=(0.0, 1.0, 0.0), vertices=20)
        for k in (-1.0, 1.0):
            for i in range(6):
                st = NACELLE_FRONT_S + 0.45 + 0.17 * i
                angle = math.radians(-38.0)
                r = 0.60
                base = (xx + k * r * math.cos(angle), _y(st),
                        nacelle_centre_z(st) + r * math.sin(angle))
                tip = (base[0] + k * 0.09, base[1] - 0.12, base[2] - 0.04)
                cylinder_between(f"Exhaust{suffix}{k:+.0f}{i}", base, tip, 0.028,
                                 exterior, mats["dark"], vertices=8)
        build_propeller(f"Propeller{suffix}", xx, zc, PROP_S, SPINNER_TIP_S,
                        PROP_RADIUS, exterior, mats)


def gear_leg_fairing(suffix, x, wy, exterior, mat):
    """Streamlined leg/fork fairing between the main wheel and the wing root.

    The ONI side view closes the fork/leg triangle, so the flood-filled mask is
    solid there; two bare struts would leave the triangle as a background hole.
    This is the drawn leg/trouser fairing (the wheel itself stays exposed), a
    rounded loft rather than a flat plate.
    """
    stations = [
        (3.85, -0.98, 0.06, 0.06),
        (4.10, -1.48, 0.47, 0.11),
        (4.45, -1.50, 0.55, 0.13),
        (4.85, -1.50, 0.55, 0.11),
        (5.55, -1.00, 0.08, 0.05),
    ]
    rings = []
    for st, zc, h, w in stations:
        y = _y(st)
        rings.append([
            (x + w * math.cos(2.0 * math.pi * i / 12.0), y,
             zc + h * math.sin(2.0 * math.pi * i / 12.0)) for i in range(12)
        ])
    return loft(f"GearFairing{suffix}", rings, exterior, mat, cap_start=True,
                cap_end=True, split_angle_deg=40.0)


def build_gear(exterior, metal, tyre, mat):
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * MAIN_GEAR_X
        wy = _y(MAIN_WHEEL_S)
        top = (x, wy + 0.55, -0.95)
        pivot = empty(f"GearMain{suffix}", top, exterior)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top, (x, wy, MAIN_AXLE_Z),
                             0.090, exterior, metal),
            cylinder_between(f"GearFork{suffix}", (x - 0.30, wy - 0.02, MAIN_AXLE_Z),
                             (x + 0.30, wy - 0.02, MAIN_AXLE_Z), 0.055, exterior,
                             metal, vertices=10),
            cylinder(f"GearWheel{suffix}", (x, wy, MAIN_AXLE_Z), MAIN_WHEEL_RADIUS,
                     0.38, exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=30),
            cylinder(f"GearHub{suffix}", (x, wy, MAIN_AXLE_Z), 0.28, 0.40,
                     exterior, metal, axis=(1.0, 0.0, 0.0), vertices=18),
        ]
        fairing = gear_leg_fairing(suffix, x, wy, exterior, mat)
        for part in parts:
            parent_keep(part, pivot)
        if fairing is not None:
            parent_keep(fairing, pivot)

    ty = _y(TAIL_WHEEL_S)
    ttop = (0.0, ty + 0.30, 0.40)
    tail = empty("GearTail", ttop, exterior)
    parts = [
        cylinder_between("GearTailLeg", ttop, (0.0, ty, TAIL_AXLE_Z), 0.040,
                         exterior, metal),
        cylinder_between("GearTailAxle", (-0.12, ty, TAIL_AXLE_Z),
                         (0.12, ty, TAIL_AXLE_Z), 0.028, exterior, metal,
                         vertices=10),
        cylinder("GearTailWheel", (0.0, ty, TAIL_AXLE_Z), TAIL_WHEEL_RADIUS, 0.16,
                 exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=20),
        cylinder("GearTailHub", (0.0, ty, TAIL_AXLE_Z), 0.12, 0.17,
                 exterior, metal, axis=(1.0, 0.0, 0.0), vertices=14),
    ]
    for part in parts:
        parent_keep(part, tail)


def build_canopy(exterior, mats):
    """Stepped Ju 52 cockpit: three flat windscreen panes over the nose engine.

    The drawing's side top edge from s 1.92 to 3.42 is the greenhouse, not a
    fairing on the cabin roof. The first pass lofted a rounded box and read as
    a teardrop blister in the close-up. This version is explicitly faceted: a
    raked three-pane windscreen, flat side windows divided by a bow, and a flat
    metal roof slab. The body shoulder is lowered under it so the windscreen
    and side glass are tall.
    """
    glass, frame, airframe, dark = (
        mats["glass"], mats["frame"], mats["airframe"], mats["dark"])
    front_s, side_s, roof_s = 2.15, 2.22, 2.40
    y_front, y_side, y_roof = _y(front_s), _y(side_s), _y(roof_s)
    z_b = FUSELAGE_TOP(y_side) + 0.010
    z_t = CANOPY_TOP(y_roof) + 0.004
    w = CANOPY_HALF(y_roof) - 0.020
    stagger = side_s - front_s
    lower = [(-w, y_side, z_b), (-0.18, y_front, z_b),
             (0.18, y_front, z_b), (w, y_side, z_b)]
    upper = [(-w, y_roof, z_t), (-0.18, y_roof + stagger, z_t),
             (0.18, y_roof + stagger, z_t), (w, y_roof, z_t)]

    def pane(name, corners):
        mesh_object(name, corners, [(0, 1, 2, 3)], exterior, glass,
                    smooth=False, split_angle_deg=60.0)

    def quad(name, bl, br, tr, tl):
        pane(name, [bl, br, tr, tl])

    for i, suffix in enumerate(("L", "C", "R")):
        quad(f"Windscreen{suffix}", lower[i + 1], lower[i], upper[i], upper[i + 1])
    mesh_object("CanopyForehead", upper, [(3, 2, 1, 0)], exterior, airframe,
                smooth=False)

    # Flat side windows, split by a bow at s 2.85.
    for side in (-1.0, 1.0):
        for s0, s1, suffix in ((roof_s, 2.85, "F"), (2.85, 3.40, "A")):
            y0, y1 = _y(s0), _y(s1)
            x0 = side * (CANOPY_HALF(y0) - 0.006)
            x1 = side * (CANOPY_HALF(y1) - 0.006)
            end = 0 if side < 0 else 3
            bl = lower[end] if suffix == "F" else (x0, y0, FUSELAGE_TOP(y0) + 0.012)
            tl = upper[end] if suffix == "F" else (x0, y0, CANOPY_TOP(y0) - 0.012)
            quad(f"SideGlass{side:+.0f}{suffix}",
                 bl,
                 (x1, y1, FUSELAGE_TOP(y1) + 0.012),
                 (x1, y1, CANOPY_TOP(y1) - 0.012),
                 tl)

    # Flat metal roof slab from the windscreen header to the rear bow.
    roof = []
    for st in stations(roof_s, 3.40, 0.10):
        y = _y(st)
        ww = max(0.05, CANOPY_HALF(y) - 0.020)
        top = CANOPY_TOP(y) + 0.004
        roof.append([(-ww, y, top - 0.040), (ww, y, top - 0.040),
                     (ww, y, top), (-ww, y, top)])
    loft("CanopyRoof", roof, exterior, airframe, cap_start=True, cap_end=True,
         split_angle_deg=40.0)

    # Rear bulkhead closes the greenhouse against the cabin roof.
    y_r = _y(3.40)
    w_r = CANOPY_HALF(y_r) - 0.020
    z_r = CANOPY_TOP(y_r)
    quad("CanopyRearBulkhead",
         (-w_r, y_r, FUSELAGE_TOP(y_r)), (w_r, y_r, FUSELAGE_TOP(y_r)),
         (w_r, y_r, z_r), (-w_r, y_r, z_r))

    # Greenhouse frames: sill, header, A-pillars, centre posts, roof rails and
    # the side-window bow. Radius 15-18 mm reads at gallery distance.
    tube_from_points("WindscreenHeader", upper, 0.022, exterior, frame, resolution=0)
    tube_from_points("WindscreenSill", lower, 0.020, exterior, frame, resolution=0)
    for i, (bottom, top) in enumerate(zip(lower, upper)):
        tube_from_points(f"WindscreenPost{i}", [bottom, top], 0.020, exterior,
                         frame, resolution=0)
    for sign, end in ((-1.0, 0), (1.0, 3)):
        rail = [(sign * (CANOPY_HALF(_y(st)) - 0.016), _y(st),
                 CANOPY_TOP(_y(st)) - 0.012)
                for st in stations(roof_s, 3.40, 0.25)[1:]]
        tube_from_points(f"CanopyRail{sign:+.0f}", [upper[end], *rail], 0.020, exterior,
                         frame, resolution=0)
        sill = [(sign * (CANOPY_HALF(_y(st)) - 0.010), _y(st),
                 FUSELAGE_TOP(_y(st)) + 0.006)
                for st in (2.85, 3.40)]
        tube_from_points(f"CanopySill{sign:+.0f}", [lower[end], *sill], 0.018, exterior,
                         frame, resolution=0)
        # Side-window bow at s 2.85.
        y_bow = _y(2.85)
        tube_from_points(f"CanopySideBow{sign:+.0f}",
                         [(sign * (CANOPY_HALF(y_bow) - 0.008), y_bow,
                           FUSELAGE_TOP(y_bow) + 0.012),
                          (sign * (CANOPY_HALF(y_bow) - 0.008), y_bow,
                           CANOPY_TOP(y_bow) - 0.012)],
                         0.018, exterior, frame, resolution=0)
    tube_from_points("CanopyRearBow",
                     [(-w_r, y_r, z_r - 0.020), (w_r, y_r, z_r - 0.020)],
                     0.020, exterior, frame, resolution=0)

    # Dark cockpit interior and a simple instrument-panel block behind the glass.
    box("CockpitInterior", (0.0, _y(2.78), 1.02), (0.92, 0.72, 0.44),
        exterior, dark)
    box("InstrumentPanel", (0.0, _y(2.39), 1.02), (0.86, 0.08, 0.28),
        exterior, dark)


def build_glazing(exterior, mats):
    glass, frame, dark = mats["glass"], mats["frame"], mats["dark"]

    build_canopy(exterior, mats)

    # Cabin window row as flush dark panes on the flat cabin side.
    for side in (-1.0, 1.0):
        for st in (3.70, 4.60, 5.50, 6.40, 7.30, 8.20, 9.10):
            y = _y(st)
            x = fuselage_side_x(y, -0.25, side, offset=0.006)
            box(f"CabinWindow{side:+.0f}{st:.1f}",
                (x, y, -0.25), (0.012, 0.26, 0.28), exterior, dark)
    # Large port cargo door and the small forward door.
    for side, name, s0, s1, z0, z1 in (
            (-1.0, "CargoDoor", 9.90, 11.20, -0.45, 0.55),
            (-1.0, "PassengerDoor", 5.55, 6.25, -0.60, 0.40)):
        y = _y(0.5 * (s0 + s1))
        x = side * (fuselage_station_at(y)[0] + 0.010)
        box(name, (x, y, 0.5 * (z0 + z1)), (0.012, s1 - s0, z1 - z0),
            exterior, mats["airframe"])
        for dz in (z0, z1):
            box(f"{name}Frame{'L' if dz == z0 else 'U'}", (x + side * 0.004, y, dz),
                (0.010, s1 - s0 + 0.018, 0.018), exterior, frame)
        for dy in (y - 0.5 * (s1 - s0), y + 0.5 * (s1 - s0)):
            box(f"{name}FrameV{dy:.1f}", (x + side * 0.004, dy, 0.5 * (z0 + z1)),
                (0.010, 0.018, z1 - z0 + 0.018), exterior, frame)

    # Dorsal MG 15 position: low armoured fairing with a rear-firing barrel.
    y = _y(DORSAL_GUN_S)
    width, top, bottom, mid = fuselage_station_at(y)
    rings = []
    for i in range(6):
        phi = 0.5 * math.pi * i / 5.0
        r = 0.34 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 16), y + 0.26 * math.sin(phi),
                       top - 0.02 + 0.10 * math.sin(phi)) for k in range(16)])
    loft("DorsalGunDome", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    cylinder_between("DorsalGunBarrel", (0.0, y - 0.02, top + 0.12),
                     (0.0, y - 0.72, top + 0.04), 0.028, exterior, dark,
                     vertices=8)


def fuselage_side_x(y, z, side, offset=0.006):
    width, z_top, z_bottom, _ = fuselage_station_at(y)
    r_top, r_bot = section_radii(width, z_top, z_bottom)
    if z >= z_top - r_top:
        dz = min(r_top, max(0.0, z - (z_top - r_top)))
        x = (width - r_top) + math.sqrt(max(0.0, r_top * r_top - dz * dz))
    elif z <= z_bottom + r_bot:
        dz = min(r_bot, max(0.0, (z_bottom + r_bot) - z))
        x = (width - r_bot) + math.sqrt(max(0.0, r_bot * r_bot - dz * dz))
    else:
        x = width
    return side * (x + offset)


def build_corrugation(exterior, mats):
    """Bake the 40 mm flutes on the fuselage sides; upper relief is in the lofts."""
    line = mats["panel_line"]
    pitch = 0.040

    def emit(name, points):
        if len(points) >= 2:
            tube_from_points(name, points, 0.0040, exterior, line, resolution=0)

    # Fuselage side band: longitudinal 40 mm corrugations, clipped to the flat
    # side between the corner radii at every station.
    side_sts = stations(2.0, 15.2, 0.35)
    z = -0.92
    ridge = 0
    while z <= 1.46:
        run = []
        for st in side_sts:
            y = _y(st)
            w, top, bottom, _ = fuselage_station_at(y)
            r_top, r_bot = section_radii(w, top, bottom)
            if bottom + r_bot + 0.006 <= z <= top - r_top - 0.006:
                run.append((fuselage_side_x(y, z, 1.0, offset=0.0085), y, z))
            else:
                emit(f"CorrugationR{ridge:03d}", run)
                run = []
        emit(f"CorrugationR{ridge:03d}", run)
        z += pitch
        ridge += 1
    # Mirror the starboard ridges to port by rebuilding the same runs with side -1.
    z = -0.92
    ridge = 0
    while z <= 1.46:
        run = []
        for st in side_sts:
            y = _y(st)
            w, top, bottom, _ = fuselage_station_at(y)
            r_top, r_bot = section_radii(w, top, bottom)
            if bottom + r_bot + 0.006 <= z <= top - r_top - 0.006:
                run.append((fuselage_side_x(y, z, -1.0, offset=0.0085), y, z))
            else:
                emit(f"CorrugationL{ridge:03d}", run)
                run = []
        emit(f"CorrugationL{ridge:03d}", run)
        z += pitch
        ridge += 1


def build_details(exterior, mats):
    dark, metal = mats["dark"], mats["metal"]
    # Antenna mast on the cabin roof and the dorsal wire anchor.
    for label, st in (("AntennaMastA", 5.00), ("AntennaMastB", 7.20)):
        my = _y(st)
        width, top, bottom, mid = fuselage_station_at(my)
        cylinder_between(label, (0.0, my, top - 0.02),
                         (0.0, my - 0.12, top + 0.50), 0.014, exterior, dark,
                         vertices=8)
    # Pitot on the port wing leading edge.
    px = -9.6
    _, _, le, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("Pitot", (px, le - 0.04, pz),
                     (px, le + 0.55, pz), 0.016, exterior, metal, vertices=8)
    # Main gear fairing/leg covers (the fixed gear's streamlined shoulder).
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"GearFairing{suffix}", (side * MAIN_GEAR_X, _y(MAIN_WHEEL_S + 0.25), -1.35),
            (0.34, 0.90, 0.07), exterior, mats["airframe"]).rotation_euler = (
                0.0, math.radians(side * -6.0), 0.0)


def tag_side_paint(objects):
    for obj in objects:
        if obj.type != "MESH":
            continue
        attr = obj.data.color_attributes.new(name="paint_side", type="FLOAT_COLOR",
                                             domain="CORNER")
        value = float(obj.name in ("Fuselage", "Fin", "Rudder", "CargoDoor", "PassengerDoor"))
        for item in attr.data:
            item.color = (value, value, value, 1.0)


def consolidate(exterior):
    protected = set()
    roots = ["Propeller", "PropellerL", "PropellerR", "AileronL", "AileronR",
             "FlapL", "FlapR", "ElevatorL", "ElevatorR", "Rudder",
             "GearMainL", "GearMainR", "GearTail"]
    for name in roots:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            protected.update(id(part) for part in descendants(obj))
    static = [obj for obj in collection_objects(exterior)
              if obj.type == "MESH" and id(obj) not in protected]
    join_meshes("ExteriorStatic", static, exterior)


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "ju52-3m", "model")
    source_dir = os.path.join(root, "art", "aircraft", "ju52-3m")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "ju52-3m_paint_albedo.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))

    if not os.path.exists(paint_path):
        placeholder = bpy.data.images.new("ju52-3m_paint_placeholder", 8, 8)
        placeholder.pixels = [0.20, 0.22, 0.18, 1.0] * 64
        placeholder.filepath_raw = paint_path
        placeholder.file_format = "PNG"
        placeholder.save()

    mats = {
        "airframe": image_material(
            "airframe", paint_path,
            os.path.join(texture_dir, "ju52-3m_camo_normal.png"),
            roughness=0.62, metallic=0.04, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "ju52-3m_camo_orm.png")),
        "metal": material("metal", (0.42, 0.44, 0.43), 0.34, 0.70),
        "dark": material("dark", (0.035, 0.040, 0.035), 0.84, 0.08),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "glass": material("glass", (0.14, 0.17, 0.18), 0.12, 0.0, alpha=0.42,
                          double_sided=True),
        "panel_line": material("panel_line", (0.030, 0.035, 0.030), 0.90, 0.02),
        "frame": material("frame", (0.10, 0.105, 0.095), 0.55, 0.15),
        "spinner": material("spinner", (0.08, 0.08, 0.07), 0.45, 0.20),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_double_wing("AileronL", -0.95, -0.45, exterior, mats["airframe"])
    build_double_wing("AileronR", 0.45, 0.95, exterior, mats["airframe"])
    build_double_wing("FlapL", -0.45, -0.06, exterior, mats["airframe"])
    build_double_wing("FlapR", 0.06, 0.45, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_engines(exterior, mats)
    build_gear(exterior, mats["metal"], mats["tyre"], mats["airframe"])
    build_glazing(exterior, mats)
    build_details(exterior, mats)
    build_corrugation(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(6.2), 1.2), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    if os.environ.get("JU52_BOUNDS"):
        import mathutils
        bpy.context.view_layer.update()
        print("SECTION TABLE (external skin, model metres)")
        for st in (2.0, 4.0, 6.0, 10.0, 14.0):
            half, top, bottom, r_top, r_bot = section_profile(_y(st))
            print(f"  s {st:5.1f} m  width {2*half:5.3f}  height {top-bottom:5.3f}"
                  f"  top {top:6.3f}  bottom {bottom:6.3f}"
                  f"  r_top {r_top:5.3f}  r_bottom {r_bot:5.3f}")
        root_chord = WING.chord(0.0)
        tip_chord = WING.chord(WING_TIP_X)
        print(f"WING root chord {root_chord:.3f} m  t/c {WING_ROOT_THICKNESS*100:.1f} %"
              f"  thickness {WING_ROOT_THICKNESS*root_chord:.3f} m")
        print(f"WING tip  chord {tip_chord:.3f} m  t/c {WING_TIP_THICKNESS*100:.1f} %"
              f"  thickness {WING_TIP_THICKNESS*tip_chord:.3f} m")
        for name in ("Fuselage", "WindscreenC", "WindscreenL", "WindscreenR",
                     "CanopyRoof", "Wing", "NacelleL",
                     "NacelleR", "CentreCowl", "Tailplane", "Fin", "Rudder",
                     "GearMainL", "GearMainR", "GearTail"):
            obj = bpy.data.objects[name]
            pts = [part.matrix_world @ mathutils.Vector(c)
                   for part in descendants(obj) if part.type == "MESH"
                   for c in part.bound_box]
            lo = [min(p[i] for p in pts) for i in range(3)]
            hi = [max(p[i] for p in pts) for i in range(3)]
            print(f"BOUNDS {name}: x {lo[0]:.3f}..{hi[0]:.3f} ({hi[0]-lo[0]:.3f}) "
                  f"y {lo[1]:.3f}..{hi[1]:.3f} ({hi[1]-lo[1]:.3f}) "
                  f"z {lo[2]:.3f}..{hi[2]:.3f} ({hi[2]-lo[2]:.3f})")

    tag_side_paint(collection_objects(exterior))
    consolidate(exterior)

    if not fast:
        detail = split_detail(bpy.data.objects.get("ExteriorStatic"))
        painted = [obj for obj in textured_objects(collection_objects(exterior))
                   if obj is not detail]
        atlas_unwrap(painted)
        others = [obj for obj in collection_objects(exterior)
                  if obj.type == "MESH" and obj not in painted and obj is not detail]
        uv_unwrap_all(others)
        bake_atlas_normal(painted, detail,
                          os.path.join(texture_dir, "ju52-3m_camo_normal.png"),
                          size=8192, cage_extrusion=0.015, max_ray_distance=0.03,
                          blur_px=1.0, downscale_to=4096)
        ao_path = os.path.join(texture_dir, "ju52-3m_camo_ao.png")
        bake_atlas_ao(painted, ao_path)
        attach_occlusion(mats["airframe"], ao_path)
        bake_paint(painted, "ju52-3m", paint_path, size=4096,
                   side_fluting=(0.040, 0.12))
        weather(paint_path)
        albedo = bpy.data.images.get(os.path.basename(paint_path))
        if albedo is not None:
            albedo.reload()
            albedo.pack()

    for obj in collection_objects(exterior):
        if obj.type == "MESH":
            attr = obj.data.color_attributes.get("paint_side")
            if attr is not None:
                obj.data.color_attributes.remove(attr)

    scene = bpy.context.scene
    scene["aircraft_id"] = "ju52-3m"
    scene["display_name"] = "Junkers Ju 52/3m"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    scene["model_variant"] = "Ju 52/3mg4e/g7e, three BMW 132, corrugated skin, fixed gear"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "ju52-3m.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = os.path.join(model_dir, "ju52-3m_lod0.glb")
    export_glb(glb_path, collection_objects(exterior))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
