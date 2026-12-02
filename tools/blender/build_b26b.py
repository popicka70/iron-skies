"""Build the Martin B-26B-55-MA Marauder (tier B medium bomber).

Run:

    blender --background --threads 6 --python tools/blender/build_b26b.py

Outputs:

    game/assets/aircraft/b26b/model/b26b_lod0.glb
    art/aircraft/b26b/b26b.blend

Outlines come from `art/aircraft/b26b/profiles.json`, traced from two
public-domain US drawings: the AN 01-35E-2 (1945) general arrangement for the
side elevation and the War Department FM 30-30 (April 1943) B-26B/C card for
the plan and front. Paint is data in `art/aircraft/b26b/scheme.json`
(B-26B-55-MA 42-96142 "Dee-Feater", X2-A, 596th BS/397th BG, 9th AF, June
1944, natural metal with full invasion stripes).

Shape check: `tools/blueprint_score.py --aircraft b26b`. For fast iteration,
`AIRCRAFT_FAST=1` skips the atlas and the bakes.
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
    rivet_strip,
    superellipse,
    tube_from_points,
    uv_unwrap_all,
)
from aircraft_blueprint import Blueprint, Curve, Planform, egg_section, span_stations  # noqa: E402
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
# Dimensions (metres, Blender frame: +Y nose, +Z up, origin at the sim CoG)
# ---------------------------------------------------------------------------

SPAN = 21.641
SPAN_HALF = SPAN / 2.0
LENGTH = 17.726

# Tier B has no cockpit camera: put the origin at the real CoG, as the C-47 and
# Ju 88 do. The wing's printed root chord is 166.749 in (4.235 m) from s = 5.40
# to 9.64; 25 % MAC of the tapered wing falls at s ~ 6.7, which is the origin.
# The main wheels (s = 7.15) are then 0.45 m behind it and the nose wheel
# (s = 1.85) 4.85 m ahead, so the tricycle stance is stable.
SPINNER_TIP_Y = 6.70
THRUST_Z = 0.0
BP = Blueprint("b26b", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)
SIDE_DZ = BP.dz


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a side-view profile height (relative to the view centre)."""
    return rel + SIDE_DZ


# Stations (metres aft of the nose tip) from the AN 01-35E-2 side elevation.
# The bombardier glazing is a short cone: the drawing's aft frame line sits
# 34.5 in (0.876 m) behind the nose tip, so the nose is solid painted metal
# from s 0.90 back to the windscreen. The earlier 3.10 m figure glazed the
# whole forward fuselage and read as a dark ribbed tube.
NOSE_GLASS_S = 0.90
WINDSCREEN_S = (3.85, 4.55)
CANOPY_REAR_S = 5.35
DORSAL_TURRET_S = 8.55
ASTRODOME_S = 12.00
WAIST_GUN_S = 11.55
FIN_LE_S = 13.95
RUDDER_HINGE_S = 16.55
FUSELAGE_END_S = 17.72

# Side-view outline windows: the mask is a propeller blade, a nacelle/wheel,
# the astrodome or the fin at these stations, never the fuselage. The nose
# (s 0-4.2 top, 0-3.4 bottom, 0-4.6 half width) is windowed too: the traced
# profile there jumps up to 0.25 m between 5 cm samples (glazing frames, the
# THRUST/FUSELAGE callouts) and lofted into a washboard, so the nose follows
# the drawing's anchors measured every 0.5-1.0 m instead.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(0.0), _y(4.2)), (_y(5.15), _y(5.85)), (_y(11.55), _y(12.45)),
             (_y(13.80), _y(FUSELAGE_END_S + 0.4))],
    anchors=[(_y(0.0), _z(-1.08)), (_y(0.5), _z(-0.88)), (_y(1.0), _z(-0.76)),
             (_y(1.5), _z(-0.67)), (_y(2.0), _z(-0.61)), (_y(2.5), _z(-0.43)),
             (_y(3.0), _z(-0.24)), (_y(3.6), _z(-0.17)), (_y(4.2), _z(-0.15)),
             (_y(5.0), _z(-0.12)), (_y(6.0), _z(-0.10)), (_y(8.0), _z(-0.12)),
             (_y(10.0), _z(-0.17)), (_y(11.0), _z(-0.21)), (_y(11.55), _z(-0.23)),
             (_y(12.45), _z(-0.25)), (_y(13.0), _z(-0.28)), (_y(13.80), _z(-0.33)),
             (_y(15.0), _z(-0.42)), (_y(16.0), _z(-0.56)),
             (_y(17.0), _z(-0.78)), (_y(FUSELAGE_END_S), _z(-1.05))],
    radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(0.0), _y(10.20)), (_y(13.90), _y(FUSELAGE_END_S + 0.4))],
    anchors=[(_y(0.0), _z(-1.39)), (_y(0.6), _z(-1.62)), (_y(1.2), _z(-1.90)),
             (_y(2.0), _z(-2.25)), (_y(3.0), _z(-2.37)), (_y(3.40), _z(-2.39)),
             (_y(10.20), _z(-2.36)), (_y(11.0), _z(-2.30)), (_y(12.0), _z(-2.23)),
             (_y(13.0), _z(-2.13)), (_y(13.90), _z(-2.04)), (_y(15.0), _z(-1.86)),
             (_y(16.0), _z(-1.71)), (_y(17.0), _z(-1.57)),
             (_y(FUSELAGE_END_S), _z(-1.43))],
    radius=2)
# Plan half width: the centre run grows from the 0.08 m nose tip to the 1.28 m
# cabin. The wing (s 4.6-10.6) and tailplane (14.2-17.7) windows end past the
# planform edge and carry an anchor, so the pchip cannot overshoot to the span.
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(0.0), _y(10.60)), (_y(14.20), _y(FUSELAGE_END_S))],
    anchors=[(_y(0.0), 0.08), (_y(0.5), 0.56), (_y(1.0), 0.76), (_y(1.5), 0.86),
             (_y(2.0), 0.94), (_y(2.5), 1.02), (_y(3.0), 1.06), (_y(3.5), 1.12),
             (_y(4.0), 1.19), (_y(4.60), 1.22), (_y(10.60), 1.22),
             (_y(11.0), 1.17), (_y(12.0), 1.07), (_y(13.0), 0.98),
             (_y(14.0), 0.86), (_y(14.20), 0.84), (_y(15.0), 0.63),
             (_y(16.0), 0.44), (_y(17.0), 0.24), (_y(FUSELAGE_END_S), 0.03)],
    radius=2)
# Canopy: the AN sheet's side elevation has a flush stepped windscreen and a
# low canopy, roof at _z(-0.10) = 1.135 m above the thrust line.
CANOPY_TOP = Curve([
    (_y(3.85), _z(-0.14)), (_y(4.10), _z(-0.02)), (_y(4.45), _z(0.06)),
    (_y(4.80), _z(0.09)), (_y(5.10), _z(0.08)), (_y(5.35), _z(0.03)),
    (_y(5.55), _z(-0.04))])

FUSELAGE_SEGMENTS = 28

# Wing: leading/trailing edges read off the AN plan's planform outside the
# nacelles, with the centreline station from the printed 166.749 in root chord
# (s 5.40-9.64). The drawn line at s 5.77 inboard is the root fillet edge, not
# the leading edge, so the centreline anchor is the chord datum. The nacelle
# fairing is a separate loft on the 3.34 m engine axes (131.5 in, front view).
WING_ROOT_X = 0.10
WING_STATIONS_S = [
    (0.10, 5.44, 9.68),
    (1.50, 5.81, 9.65),
    (2.42, 5.91, 9.53),
    (3.02, 6.01, 9.45),
    (3.62, 6.12, 9.37),
    (4.24, 6.20, 9.29),
    (4.83, 6.26, 9.24),
    (5.42, 6.33, 9.18),
    (6.01, 6.44, 9.10),
    (6.92, 6.55, 9.00),
    (7.82, 6.69, 8.91),
    (8.71, 6.81, 8.81),
    (9.62, 6.92, 8.72),
    (10.21, 7.00, 8.56),
    (10.52, 7.24, 8.37),
    (10.73, 7.41, 7.90),
    (10.82, 7.59, 7.76),
]
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S],
                WING_ROOT_X, SPAN_HALF)
WING_ROOT_Z = -0.20
WING_BREAK_X = 3.55
WING_DIHEDRAL = math.radians(2.6)
WING_ROOT_THICKNESS = 0.14
WING_TIP_THICKNESS = 0.10
WING_CAMBER = 0.02

TAIL_ROOT_X = 0.71
_TAIL_STATIONS = [
    (0.71, _y(14.63), _y(16.62)),
    (1.28, _y(14.72), _y(16.54)),
    (1.89, _y(14.82), _y(16.50)),
    (2.44, _y(14.93), _y(16.44)),
    (3.04, _y(15.04), _y(16.41)),
    (3.63, _y(15.19), _y(16.32)),
    (3.98, _y(15.48), _y(15.95)),
    (4.04, _y(15.60), _y(15.82)),
]
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z = 0.42
TAIL_DIHEDRAL = math.radians(3.0)
TAIL_THICKNESS = 0.09

NACELLE_X = 3.55
NACELLE_Z = -0.50
NACELLE_FRONT_S = 4.42
NACELLE_REAR_S = 10.75
NACELLE_RADIUS = 0.78
SPINNER_TIP_S = 4.04
PROP_S = 4.05
PROP_RADIUS = 4.11 / 2.0

MAIN_WHEEL_S = 7.15
MAIN_WHEEL_RADIUS = 0.66
NOSE_WHEEL_S = 1.85
NOSE_WHEEL_RADIUS = 0.46
# The drawing prints 258.134 in (6.557 m) from the ground line to the fin top;
# the fin top is 3.715 m above the thrust line, so the wheels touch at z =
# -2.84 and the aircraft sits level on its tricycle gear.
GROUND_Z = -2.84
MAIN_LEG_X = 3.55
MAIN_AXLE_Z = GROUND_Z + MAIN_WHEEL_RADIUS
NOSE_AXLE_Z = GROUND_Z + NOSE_WHEEL_RADIUS


def fuselage_station_at(y):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.48 * (top - bottom)
    return width, top, bottom, mid


def section_ring(y, scale=1.0, count=FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(
        y, width * scale, mid + (top - mid) * scale,
        mid - (mid - bottom) * scale, count=count,
        breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
        n_upper=2.4, n_lower=2.3)


def stations(s0, s1, step):
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


def build_fuselage(exterior, mat):
    rings = [section_ring(_y(st)) for st in stations(0.02, FUSELAGE_END_S, 0.22)]
    loft("Fuselage", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)


def wing_z(x):
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_BREAK_X)


def wing_planform(t):
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    a = abs(t)
    if a > 0.985:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.015)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return x, max(le_y - te_y, 0.004), le_y, wing_z(x)


def wing_thickness(t):
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t, chord_fraction, upper):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, _theta = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.2) * (abs(t) ** 1.4)
    return (x,
            le_y + dy * math.cos(twist) - dz * math.sin(twist),
            z_center + dy * math.sin(twist) + dz * math.cos(twist))


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 24)]
    half = sorted(set(half + [WING_BREAK_X / SPAN_HALF]))
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.2) * (abs(t) ** 1.4)
        section = []
        for cx, cz in airfoil_loop(WING_CAMBER, 0.4, wing_thickness(t), count=22):
            dy = -cx * chord
            dz = cz * chord
            section.append((x,
                            le_y + dy * math.cos(twist) - dz * math.sin(twist),
                            z_center + dy * math.sin(twist) + dz * math.cos(twist)))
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
        eps = 0.007
        rings.append([
            (upper0[0] - hinge[0], upper0[1] - hinge[1], upper0[2] - hinge[2] + eps),
            (upper1[0] - hinge[0], upper1[1] - hinge[1], upper1[2] - hinge[2] + eps),
            (lower1[0] - hinge[0], lower1[1] - hinge[1], lower1[2] - hinge[2] - eps),
            (lower0[0] - hinge[0], lower0[1] - hinge[1], lower0[2] - hinge[2] - eps),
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
    half = span_stations(TAIL_SPAN_HALF, 13)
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
        x0, x1 = side * 0.10, side * 0.95 * TAIL_SPAN_HALF
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        hinge = (x_mid, le_mid - 0.70 * (le_mid - te_mid), tail_z(x_mid))
        rings = []
        for i in range(9):
            x = x0 + (x1 - x0) * i / 8.0
            le_y, te_y = tail_edges(x)
            chord = max(le_y - te_y, 0.004)
            zc = tail_z(x)
            hh = naca_offset(0.0, 0.4, TAIL_THICKNESS, 0.70)[1] * chord
            pts = ((x, le_y - 0.70 * chord, zc + hh + 0.003),
                   (x, te_y, zc + 0.002), (x, te_y, zc - 0.002),
                   (x, le_y - 0.70 * chord, zc - hh - 0.003))
            rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in pts])
        obj = loft(f"Elevator{suffix}", rings, exterior, mat, cap_start=True,
                   cap_end=True, split_angle_deg=32.0)
        obj.location = hinge

    build_fin(exterior, mat)


def build_fin(exterior, mat):
    """Tall rounded fin from the side outline, with a rudder on the aft edge.

    The drawing's fin/rudder outline is used whole (LE to TE): the fin cap is
    rounded forward, so clamping the trailing edge to a hinge line would build
    a 2.5 m top chord where the drawing has 0.4 m. The rudder is a separate
    thin surface over the aft edge below the cap, so the Rudder contract node
    still animates the real control surface.
    """
    hinge_y = _y(16.40)
    root_z = 0.95
    outline = BP.fin_outline(y_min=_y(17.9), y_max=_y(FIN_LE_S - 0.15),
                             z_min=root_z, radius=2)
    if not outline:
        raise SystemExit("b26b fin outline empty")
    zs = [z for z, _, _ in outline]
    top_z = 3.72

    def at(z):
        if z <= zs[0]:
            return outline[0][1], outline[0][2]
        if z >= zs[-1]:
            return outline[-1][1], outline[-1][2]
        i = max(0, min(len(zs) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
        f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
        return (outline[i][1] + (outline[i + 1][1] - outline[i][1]) * f,
                outline[i][2] + (outline[i + 1][2] - outline[i][2]) * f)

    levels = [root_z + (top_z - root_z) * math.sin(0.5 * math.pi * i / 14.0)
              for i in range(15)]
    levels[-1] = top_z
    fin_stations = []
    for i, z in enumerate(levels):
        le_y, te_y = at(z)
        if i == 0:
            le_y, te_y = _y(FIN_LE_S), _y(16.95)
        fin_stations.append((z, le_y, te_y))

    fin_rings = []
    for z, le_y, te_y in fin_stations:
        chord = max(le_y - te_y, 0.08)
        thickness = 0.10
        xs = [0.5 * (1.0 - math.cos(math.pi * i / 12.0)) for i in range(13)]
        fin_rings.append(
            [(naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le_y - xc * chord, z)
             for xc in xs]
            + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le_y - xc * chord, z)
               for xc in reversed(xs[1:])])
    loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    # Rudder: the aft 0.55-1.1 m of the fin below the cap, split at s = 16.30.
    rudder_levels = [root_z + (2.95 - root_z) * i / 8.0 for i in range(9)]
    hinge_z = 0.5 * (root_z + 2.95)
    rudder_rings = []
    for z in rudder_levels:
        le_y, te_y = at(z)
        hinge = min(max(hinge_y, te_y + 0.06), le_y - 0.10)
        chord = max(le_y - te_y, 0.08)
        thickness = 0.10
        xs = [1.0 - (1.0 - (hinge - te_y) / chord) * i / 8.0 for i in range(9)]
        pts = ([(naca_offset(0.0, 0.4, thickness, xc)[1] * chord + 0.006,
                 le_y - xc * chord, z) for xc in xs]
               + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord - 0.006,
                   le_y - xc * chord, z) for xc in reversed(xs)])
        rudder_rings.append([(p[0], p[1] - hinge_y, p[2] - hinge_z) for p in pts])
    rudder = loft("Rudder", rudder_rings, exterior, mat, cap_start=True, cap_end=True,
                  split_angle_deg=32.0)
    rudder.location = (0.0, hinge_y, hinge_z)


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


def nacelle_ring(x, st, radius, zc, count=28, flatten=0.94):
    y = _y(st)
    return [(x + radius * math.cos(2.0 * math.pi * i / count), y,
             zc + flatten * radius * math.sin(2.0 * math.pi * i / count))
            for i in range(count)]


def nacelle_centre_z(st):
    f = min(1.0, max(0.0, (st - NACELLE_FRONT_S) / (NACELLE_REAR_S - NACELLE_FRONT_S)))
    f = f * f * (3.0 - 2.0 * f)
    return NACELLE_Z + 0.36 * f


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


def build_nacelles(exterior, mats):
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X
        profile = [
            (NACELLE_FRONT_S, 0.78), (4.70, 0.78), (5.20, 0.76),
            (6.00, 0.74), (6.80, 0.66), (7.60, 0.55), (8.40, 0.44),
            (9.20, 0.33), (10.00, 0.20), (10.40, 0.10), (NACELLE_REAR_S, 0.03),
        ]
        rings = [nacelle_ring(x, st, r, nacelle_centre_z(st), flatten=0.94)
                 for st, r in profile]
        loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
             cap_start=False, cap_end=True, split_angle_deg=36.0)

        lip = [nacelle_ring(x, NACELLE_FRONT_S - 0.02, 0.78, NACELLE_Z, flatten=0.90),
               nacelle_ring(x, NACELLE_FRONT_S + 0.03, 0.72, NACELLE_Z, flatten=0.94),
               nacelle_ring(x, NACELLE_FRONT_S + 0.07, 0.62, NACELLE_Z, flatten=0.96)]
        loft(f"CowlLip{suffix}", lip, exterior, mats["airframe"],
             cap_start=False, cap_end=False, split_angle_deg=50.0)
        annulus(f"CowlCore{suffix}", (x, _y(NACELLE_FRONT_S + 0.065), NACELLE_Z),
                0.34, 0.62, 24, exterior, mats["dark"])

        # R-2800 exhaust: six stubs low on the outboard nacelle side.
        for k in (-1.0, 1.0):
            for i in range(6):
                st = NACELLE_FRONT_S + 0.55 + 0.18 * i
                angle = math.radians(-40.0)
                r = 0.74
                base = (x + k * r * math.cos(angle), _y(st),
                        nacelle_centre_z(st) + r * math.sin(angle))
                tip = (base[0] + k * 0.10, base[1] - 0.13, base[2] - 0.05)
                cylinder_between(f"Exhaust{suffix}{k:+.0f}{i}", base, tip, 0.030,
                                 exterior, mats["dark"], vertices=8)

        # Spinner and four-blade Curtiss Electric propeller, 4.11 m diameter.
        rings = []
        # Curtiss Electric spinner/nose cap: a short bullet ahead of the cowl.
        # The plan crops draw the cowl front flat and the propeller across it;
        # a long cone would add area the drawings do not have.
        for st, radius in ((SPINNER_TIP_S, 0.02), (4.12, 0.10), (4.20, 0.18),
                           (4.28, 0.25), (4.36, 0.29), (NACELLE_FRONT_S, 0.32)):
            rings.append(nacelle_ring(x, st, radius, NACELLE_Z, count=22))
        loft(f"Spinner{suffix}", rings, exterior, mats["spinner"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)

        prop = empty(f"Propeller{suffix}", (x, _y(PROP_S), NACELLE_Z), exterior)
        all_verts, all_faces = [], []
        for blade in range(4):
            angle = 2.0 * math.pi * blade / 4.0 + math.radians(20.0)
            ca, sa = math.cos(angle), math.sin(angle)
            ring_indices = []
            for r in [0.30, 0.58, 0.95, 1.35, 1.72, 1.98, 2.055]:
                chord = 0.26 + 0.18 * math.sin(math.pi * min(1.0, (r - 0.30) / 1.75))
                pitch = math.radians(44.0 - 24.0 * (r - 0.30) / 1.75)
                section = airfoil_loop(0.04, 0.4, 0.12, count=10)
                start = len(all_verts)
                for cx, cz in section:
                    z_local = (cx - 0.35) * chord
                    y_local = cz * chord
                    y_rot = y_local * math.cos(pitch) - z_local * math.sin(pitch)
                    z_rot = y_local * math.sin(pitch) + z_local * math.cos(pitch)
                    all_verts.append((x + r * ca - z_rot * sa, _y(PROP_S) + y_rot,
                                      NACELLE_Z + r * sa + z_rot * ca))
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
        blades = mesh_object(f"PropellerBlades{suffix}", all_verts, all_faces, exterior,
                             mats["dark"], smooth=True, split_angle_deg=35.0)
        parent_keep(blades, prop)


def build_gear(exterior, metal, tyre):
    # Main gear retracts aft into the nacelles; the extended leg runs from the
    # nacelle bottom to the wheel. Contacts sit on the sim ground line.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * MAIN_LEG_X
        wy = _y(MAIN_WHEEL_S)
        top = (x, wy + 0.55, NACELLE_Z - 0.35)
        pivot = empty(f"GearMain{suffix}", (x, wy + 0.55, NACELLE_Z - 0.35), exterior)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top, (x, wy, MAIN_AXLE_Z),
                             0.085, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (x - 0.28, wy, MAIN_AXLE_Z),
                             (x + 0.28, wy, MAIN_AXLE_Z), 0.055, exterior, metal,
                             vertices=10),
            cylinder(f"GearWheel{suffix}", (x, wy, MAIN_AXLE_Z), MAIN_WHEEL_RADIUS,
                     0.34, exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=26),
            cylinder(f"GearHub{suffix}", (x, wy, MAIN_AXLE_Z), 0.27, 0.35,
                     exterior, metal, axis=(1.0, 0.0, 0.0), vertices=18),
        ]
        for part in parts:
            parent_keep(part, pivot)

    # Tricycle nose gear, contract node GearTail (the third leg).
    ny = _y(NOSE_WHEEL_S)
    ntop = (0.0, ny + 0.55, -0.85)
    nose = empty("GearTail", (0.0, ny + 0.55, -0.85), exterior)
    parts = [
        cylinder_between("GearNoseLeg", ntop, (0.0, ny, NOSE_AXLE_Z), 0.070,
                         exterior, metal),
        cylinder_between("GearNoseAxle", (-0.22, ny, NOSE_AXLE_Z),
                         (0.22, ny, NOSE_AXLE_Z), 0.045, exterior, metal, vertices=10),
        cylinder("GearNoseWheel", (0.0, ny, NOSE_AXLE_Z), NOSE_WHEEL_RADIUS, 0.24,
                 exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=22),
        cylinder("GearNoseHub", (0.0, ny, NOSE_AXLE_Z), 0.18, 0.25,
                 exterior, metal, axis=(1.0, 0.0, 0.0), vertices=16),
    ]
    for part in parts:
        parent_keep(part, nose)


def upper_surface_z(y, x, offset=0.0):
    width, top, bottom, mid = fuselage_station_at(y)
    c = min(1.0, abs(x) / max(width, 1e-6))
    return mid + (top - mid) * (max(0.0, 1.0 - c ** 2.4) ** (1.0 / 2.4)) + offset


def fuselage_side_x(y, z, side, offset=0.008):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = 2.4, max(1e-6, z_top - mid)
    else:
        n, radius = 2.3, max(1e-6, mid - z_bottom)
    t = min(1.0, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t ** n) ** (1.0 / n))
    return side * (x + offset)


def fuselage_surface_point(y, angle, offset=1.003):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.4 if sn >= 0.0 else 2.3
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(sn) ** power, sn)
    return x, y, z


def build_glazing(exterior, glass, frame, dark):
    # Bombardier nose: a short Plexiglas cone at the tip, 0.88 m long on the
    # AN 01-35E-2 side elevation. A dark inner shell just outside the skin and
    # the glass 10 mm outside it keep the cone reading as a glazed cavity; the
    # frames are thin bars lying on the glass, not tubes standing 12 mm proud.
    nose_sts = stations(0.02, NOSE_GLASS_S, 0.06)
    loft("NoseGlazingInner", [section_ring(_y(st), 1.006, count=22) for st in nose_sts],
         exterior, dark, cap_start=True, cap_end=False, split_angle_deg=55.0)
    loft("NoseGlazing", [section_ring(_y(st), 1.016, count=22) for st in nose_sts],
         exterior, glass, cap_start=True, cap_end=False, split_angle_deg=55.0)
    # Aft glazing frame and one mid bow, flush on the glass.
    for st, radius in ((NOSE_GLASS_S, 0.008), (0.46, 0.005)):
        ring = section_ring(_y(st), 1.017, count=22)
        tube_from_points(f"NoseFrame{st:.2f}", ring + [ring[0]], radius, exterior, frame,
                         resolution=0)
    # Four longitudinal glazing bars frame the side panes; they converge at the
    # tip and sit only 6 mm above the glass.
    for k in (2, 8, 14, 20):
        pts = [section_ring(_y(st), 1.018, count=22)[k] for st in nose_sts]
        tube_from_points(f"NoseBar{k}", pts, 0.005, exterior, frame, resolution=0)
    # Flat optical panel at the tip: a shallow glass disc in a thin frame ring.
    y_panel = _y(0.06)
    width, top, bottom, mid = fuselage_station_at(y_panel)
    cylinder("OpticalPanel", (0.0, y_panel, mid), 0.105, 0.008, exterior, glass,
             axis=(0.0, 1.0, 0.0), vertices=24)
    annulus("OpticalPanelFrame", (0.0, y_panel, mid), 0.100, 0.114, 24, exterior, frame)

    # Stepped windscreen and canopy: flat panes from the nose top to the roof.
    s_low, s_high = WINDSCREEN_S
    y_low, y_high = _y(s_low), _y(s_high)
    width_low, top_low, _, _ = fuselage_station_at(y_low)
    width_high, top_high, _, _ = fuselage_station_at(y_high)
    low_w = min(0.62, width_low * 0.82)
    high_w = min(0.56, width_high * 0.70)
    low = [(-low_w, y_low), (0.0, y_low), (low_w, y_low)]
    high = [(-high_w, y_high), (0.0, y_high), (high_w, y_high)]
    verts = [(x, y, upper_surface_z(y, x, 0.012)) for x, y in low + high]
    faces = [(0, 1, 4, 3), (1, 2, 5, 4)]
    mesh_object("Windscreen", verts, faces, exterior, glass, smooth=False,
                split_angle_deg=50.0)
    for label, idx in (("Centre", 1), ("SideL", 0), ("SideR", 2)):
        a = (verts[idx][0], verts[idx][1], verts[idx][2] - 0.004)
        b = (verts[idx + 3][0], verts[idx + 3][1], verts[idx + 3][2] - 0.004)
        cylinder_between(f"WindscreenPost{label}", a, b, 0.022, exterior, frame,
                         vertices=6)
    for name, pts in (("WindscreenSill", low), ("WindscreenHeader", high)):
        tube_from_points(name, [(x, y, upper_surface_z(y, x, 0.006)) for x, y in pts],
                         0.018, exterior, frame, resolution=0)
    # Canopy glazing over the cockpit, following CANOPY_TOP.
    sts = stations(s_high, CANOPY_REAR_S, 0.22)
    rings = []
    for st in sts:
        y = _y(st)
        width, top, _, _ = fuselage_station_at(y)
        ctop = CANOPY_TOP(y)
        rings.append([(width * 0.80 * math.cos(math.pi * i / 10),
                       y, top + (ctop - top) * math.sin(math.pi * i / 10))
                      for i in range(11)])
    loft("CanopyGlass", rings, exterior, glass, cap_start=False, cap_end=False,
         split_angle_deg=55.0)
    for st in (s_high + 0.25, s_high + 0.75, CANOPY_REAR_S - 0.10):
        y = _y(st)
        width, top, _, _ = fuselage_station_at(y)
        ctop = CANOPY_TOP(y)
        pts = [(width * 0.82 * math.cos(math.pi * i / 10), y,
                top + (ctop - top) * math.sin(math.pi * i / 10)) for i in range(11)]
        tube_from_points(f"CanopyBow{st:.2f}", pts, 0.018, exterior, frame, resolution=0)
    for side in (-1.0, 1.0):
        pts = []
        for st in sts:
            y = _y(st)
            width, top, _, _ = fuselage_station_at(y)
            pts.append((side * width * 0.80, y, top + 0.05))
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", pts, 0.016,
                         exterior, frame, resolution=0)
    # Small cockpit side windows.
    for side in (-1.0, 1.0):
        for st in (4.45, 4.90, 5.35):
            y = _y(st)
            width, top, _, _ = fuselage_station_at(y)
            x = fuselage_side_x(y, top - 0.26, side, offset=0.006)
            box(f"CockpitWindow{side:+.0f}{st:.2f}", (x, y, top - 0.26),
                (0.012, 0.26, 0.20), exterior, dark)


def build_turrets(exterior, mats):
    dark, frame = mats["dark"], mats["frame"]
    # Martin 250CE dorsal turret on the centreline.
    y = _y(DORSAL_TURRET_S)
    width, top, _, _ = fuselage_station_at(y)
    rings = []
    for i in range(7):
        phi = 0.5 * math.pi * i / 6.0
        r = 0.62 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 20), y + 0.62 * math.sin(phi),
                       top - 0.04 + 0.18 * math.sin(phi)) for k in range(20)])
    loft("DorsalTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side in (-1.0, 1.0):
        cylinder_between(f"DorsalGun{side:+.0f}",
                         (side * 0.10, y + 0.10, top + 0.24),
                         (side * 0.12, y - 0.75, top + 0.18), 0.026, exterior, dark,
                         vertices=8)
    # Tail turret: Bell M-6 power-boost turret at the aft fuselage.
    ty = _y(16.85)
    width, top, bottom, mid = fuselage_station_at(ty)
    rings = []
    for i in range(6):
        phi = 0.5 * math.pi * i / 5.0
        r = 0.52 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 18), ty - 0.50 * math.sin(phi),
                       mid + 0.10 + 0.42 * math.sin(phi)) for k in range(18)])
    loft("TailTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side in (-1.0, 1.0):
        cylinder_between(f"TailGun{side:+.0f}",
                         (side * 0.08, ty - 0.30, mid + 0.18),
                         (side * 0.10, ty - 0.85, mid + 0.12), 0.024, exterior, dark,
                         vertices=8)
    # Waist guns: one blister and barrel each side.
    wy = _y(WAIST_GUN_S)
    width, top, bottom, mid = fuselage_station_at(wy)
    for side in (-1.0, 1.0):
        x = fuselage_side_x(wy, mid + 0.20, side, offset=0.01)
        box(f"WaistBlister{side:+.0f}", (x, wy, mid + 0.20), (0.20, 0.55, 0.34),
            exterior, mats["airframe"])
        cylinder_between(f"WaistGun{side:+.0f}", (x + side * 0.14, wy, mid + 0.20),
                         (x + side * 0.34, wy - 0.62, mid + 0.16), 0.022,
                         exterior, dark, vertices=8)


def build_guns(exterior, mats):
    dark = mats["dark"]
    # Fixed package guns: two .50 on each forward fuselage side, pilot-fired.
    for side in (-1.0, 1.0):
        for k, zz in enumerate((0.55, 0.18)):
            sy = _y(5.55 + 0.38 * k)
            x = fuselage_side_x(sy, zz, side, offset=0.08)
            cylinder_between(f"PackageGun{side:+.0f}{k}", (x, sy, zz),
                             (x + side * 0.10, _y(4.65), zz - 0.02), 0.025,
                             exterior, dark, vertices=8)
    # Flexible .50 in the glazed nose, fired by the bombardier. The mount sits
    # in the short cone (base at s 0.55) and the barrel exits the tip below the
    # optical panel.
    ny = _y(0.55)
    width, top, bottom, mid = fuselage_station_at(ny)
    cylinder_between("NoseGun", (0.0, ny, mid - 0.05), (0.0, _y(0.02), mid - 0.06),
                     0.028, exterior, dark, vertices=8)


def build_details(exterior, mats):
    dark, metal = mats["dark"], mats["metal"]
    # No separate anti-glare panel: on an Olive Drab airframe the nose top is
    # the same matt OD 41. (Flat boxes stacked down the curved nose read as a
    # dark washboard in every front view.)
    # Astrodome behind the cockpit.
    ay = _y(12.15)
    width, top, _, _ = fuselage_station_at(ay)
    rings = []
    for i in range(5):
        phi = 0.5 * math.pi * i / 4.0
        r = 0.20 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 14), ay + 0.22 * math.sin(phi),
                       top + 0.02 + 0.12 * math.sin(phi)) for k in range(14)])
    loft("Astrodome", rings, exterior, mats["glass"], cap_start=True, cap_end=True,
         split_angle_deg=55.0)
    # Antenna mast and wire anchor.
    my = _y(6.25)
    cylinder_between("AntennaMast", (0.0, my, CANOPY_TOP(my) - 0.02),
                     (0.0, my - 0.12, CANOPY_TOP(my) + 0.42), 0.016, exterior, dark,
                     vertices=8)
    # Pitot on the port wing leading edge.
    px = -8.6
    _, _, le, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("Pitot", (px, le - 0.05, pz), (px, le + 0.62, pz), 0.016,
                     exterior, metal, vertices=8)
    # DF loop on the cabin roof.
    dy = _y(7.10)
    width, top, _, _ = fuselage_station_at(dy)
    cylinder_between("DfLoopPost", (0.0, dy, top), (0.0, dy, top + 0.12), 0.014,
                     exterior, dark, vertices=6)
    cylinder("DfLoop", (0.0, dy, top + 0.16), 0.12, 0.03, exterior, dark,
             axis=(0.0, 1.0, 0.0), vertices=16)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for st in (1.2, 2.2, 3.2, 4.2, 5.2, 6.4, 7.6, 8.8, 10.0, 11.2, 12.4, 13.6, 14.8, 16.0):
        y = _y(st)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 24.0) for i in range(24)]
        tube_from_points(f"PanelFrame{st:.1f}", points, 0.012, exterior, line, resolution=0)
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5,
                  math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
        points = [fuselage_surface_point(_y(st), angle)
                  for st in stations(1.2, FUSELAGE_END_S - 0.1, 0.35)]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.010, exterior, line,
                         resolution=0)
    for t in (-0.95, -0.80, -0.65, -0.50, -0.35, -0.20, 0.20, 0.35, 0.50, 0.65, 0.80, 0.95):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.010, exterior, line,
                             resolution=0)
    for c in (0.25, 0.55, 0.85):
        for upper in (True, False):
            points = [wing_point(-0.95 + 1.90 * i / 14.0, c, upper) for i in range(15)]
            tube_from_points(f"WingSpan{c:.2f}{upper}", points, 0.010, exterior, line,
                             resolution=0)


def set_side_paint(obj, value):
    """Tag a mesh for the side-view paint projection (1 = fuselage/fin only).

    The side projection is 2-D in (y, z), so a star, bar or code also lands on
    any wing-root or nacelle face at the same (y, z). A per-mesh attribute lets
    the bake keep side markings on the fuselage and fin while the wing roots
    take the plan-view base colour.
    """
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
    for obj in objects:
        set_side_paint(obj, 0.0)
    for name in ("Fuselage", "Fin", "Rudder"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            set_side_paint(obj, 1.0)


def consolidate(exterior):
    protected = set()
    roots = ["PropellerL", "PropellerR", "AileronL", "AileronR", "FlapL", "FlapR",
             "ElevatorL", "ElevatorR", "Rudder", "GearMainL", "GearMainR", "GearTail"]
    for name in roots:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            protected.update(id(part) for part in descendants(obj))
    static = [obj for obj in collection_objects(exterior)
              if obj.type == "MESH" and id(obj) not in protected]
    join_meshes("ExteriorStatic", static, exterior)


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "b26b", "model")
    source_dir = os.path.join(root, "art", "aircraft", "b26b")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "b26b_paint_albedo.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))

    if not os.path.exists(paint_path):
        placeholder = bpy.data.images.new("b26b_paint_placeholder", 8, 8)
        placeholder.pixels = [0.55, 0.56, 0.58, 1.0] * 64
        placeholder.filepath_raw = paint_path
        placeholder.file_format = "PNG"
        placeholder.save()

    mats = {
        "airframe": image_material(
            "airframe", paint_path,
            os.path.join(texture_dir, "b26b_camo_normal.png"),
            roughness=0.62, metallic=0.03, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "b26b_camo_orm.png")),
        "metal": material("metal", (0.42, 0.44, 0.43), 0.34, 0.70),
        "dark": material("dark", (0.035, 0.038, 0.035), 0.84, 0.08),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "glass": material("glass", (0.10, 0.13, 0.14), 0.12, 0.0, alpha=0.42,
                          double_sided=True),
        "panel_line": material("panel_line", (0.035, 0.035, 0.030), 0.72, 0.05),
        "frame": material("frame", (0.08, 0.085, 0.080), 0.55, 0.20),
        "spinner": material("spinner", (0.060, 0.060, 0.055), 0.50, 0.15),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.95, -0.58, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.58, 0.95, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.56, -0.12, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.12, 0.56, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_nacelles(exterior, mats)
    build_gear(exterior, mats["metal"], mats["tyre"])
    build_glazing(exterior, mats["glass"], mats["frame"], mats["dark"])
    build_turrets(exterior, mats)
    build_guns(exterior, mats)
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(5.4), 0.9), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    if os.environ.get("B26B_BOUNDS"):
        import mathutils
        for name in ("Fuselage", "Wing", "NacelleL", "NacelleR", "Tailplane", "Fin",
                     "Rudder", "DorsalTurret", "TailTurret", "GearMainL", "GearMainR"):
            obj = bpy.data.objects.get(name)
            if obj is None or obj.type != "MESH":
                continue
            pts = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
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
        # The nacelle tops sit close to the wing root; the default 3 cm cage
        # caught neighbouring surfaces and baked a saturated sideways normal
        # along the nacelle seam (a bright silver streak in the side views).
        # The panel-line tubes stand 10-12 mm proud, so a 15 mm cage still
        # bakes them while staying clear of the wing.
        bake_atlas_normal(painted, detail,
                          os.path.join(texture_dir, "b26b_camo_normal.png"),
                          size=4096, cage_extrusion=0.015, max_ray_distance=0.03)
        ao_path = os.path.join(texture_dir, "b26b_camo_ao.png")
        bake_atlas_ao(painted, ao_path)
        attach_occlusion(mats["airframe"], ao_path)
        bake_paint(painted, "b26b", paint_path, size=4096)
        weather(paint_path)
        albedo = bpy.data.images.get(os.path.basename(paint_path))
        if albedo is not None:
            albedo.reload()
            albedo.pack()

    # The mask is bake-time only; drop it before the GLB export.
    for obj in collection_objects(exterior):
        if obj.type == "MESH":
            attr = obj.data.color_attributes.get("paint_side")
            if attr is not None:
                obj.data.color_attributes.remove(attr)

    scene = bpy.context.scene
    scene["aircraft_id"] = "b26b"
    scene["display_name"] = "Martin B-26B Marauder"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    scene["model_variant"] = "B-26B-55-MA, two R-2800-43, tricycle gear, dorsal and tail turrets"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "b26b.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = os.path.join(model_dir, "b26b_lod0.glb")
    export_glb(glb_path, collection_objects(exterior))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
