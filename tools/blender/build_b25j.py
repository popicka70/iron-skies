"""Build the North American B-25J-25-NC Mitchell (tier B medium bomber).

Run:

    blender --background --threads 6 --python tools/blender/build_b25j.py

Outputs:

    game/assets/aircraft/b25j/model/b25j_lod0.glb
    art/aircraft/b25j/b25j.blend

Outlines come from `art/aircraft/b25j/profiles.json`, traced from the CC0
Wikimedia Commons B-25J three-view (MLWatts, 2012) committed in
`docs/art/reference/b25j/`. The variant fit is cross-checked against the
public-domain USAAF AN 01-60GE-1 (25 December 1944) B-25J pilot's flight
operating instructions. Paint is data in `art/aircraft/b25j/scheme.json`
(RAF Mitchell III, No. 320 (Dutch) Squadron, 2nd TAF, late 1944-45).

Shape check: `tools/blueprint_score.py --aircraft b25j`. For fast iteration,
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

SPAN = 20.60
SPAN_HALF = SPAN / 2.0
LENGTH = 16.13

# Tier B has no cockpit camera: the origin is the real CoG. The drawn plan has
# a 3.77 m root chord and a 1.48 m tip chord (linear LE/TE fits): MAC 2.79 m
# with its leading edge 5.01 m aft of the nose tip. Origin at a stated 25 % MAC:
# s_CoG = 5.01 + 0.25 * 2.79 = 5.71 m. The main wheels (s 6.22) are then 0.51 m
# behind it and the nose wheel (s 1.48) 4.23 m ahead: a stable tricycle.
COG_S = 5.71
SPINNER_TIP_Y = COG_S
THRUST_Z = 0.0
BP = Blueprint("b25j", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)
SIDE_DZ = BP.dz


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a side-view profile height (relative to the view centre)."""
    return rel + SIDE_DZ


# Stations (metres aft of the nose tip) from the drawing.
NOSE_GLASS_S = 2.10
WINDSCREEN_S = (2.10, 2.55)
CANOPY_REAR_S = 3.70
DORSAL_TURRET_S = 4.75
ASTRODOME_S = 6.05
WAIST_GUN_S = 9.35
FIN_LE_S = 13.45
RUDDER_HINGE_S = 15.00
FUSELAGE_END_S = 16.05
TAIL_TURRET_S = 15.45

# Side-view outline windows: the mask is glazing frames, the canopy, the
# dorsal turret, the astrodome or the fin at these stations, never the roof.
# The nose (s 0-0.25) is converged to the tip: the drawing crop starts at the
# glazing tip and its first column is a 0.58 m cut face, not a point.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(0.0), _y(3.75)), (_y(4.25), _y(5.25)),
             (_y(5.85), _y(6.30)), (_y(13.15), _y(FUSELAGE_END_S + 0.4))],
    anchors=[(_y(0.0), _z(-0.77)), (_y(0.12), _z(-0.35)),
             (_y(0.25), _z(-0.195)), (_y(0.50), _z(-0.055)),
             (_y(0.75), _z(0.035)), (_y(1.00), _z(0.115)),
             (_y(1.50), _z(0.205)), (_y(2.00), _z(0.245)),
             (_y(2.20), _z(0.32)), (_y(2.60), _z(0.55)),
             (_y(3.00), _z(0.595)), (_y(3.50), _z(0.595)),
             (_y(3.75), _z(0.595)), (_y(4.00), _z(0.595)),
             (_y(4.25), _z(0.595)), (_y(5.25), _z(0.665)),
             (_y(5.55), _z(0.585)), (_y(5.85), _z(0.565)),
             (_y(6.30), _z(0.535)), (_y(8.0), _z(0.535)),
             (_y(10.0), _z(0.445)), (_y(12.0), _z(0.305)),
             (_y(13.15), _z(0.235)), (_y(14.0), _z(0.05)),
             (_y(15.0), _z(-0.15)), (_y(FUSELAGE_END_S), _z(-0.32))],
    radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(
    # The whole glazing band (s 0.25-2.1) is windowed, not just the tip: the
    # drawing's lower edge there is the nose-gear door, and at s 1.70 the mask
    # has a detached door run 0.12 m below the fuselage.  Leaving those samples
    # in made the pchip step 0.17 m at s 2.0 and produced the lumpy glazing
    # sill; the anchors at 0.12/0.50/1.00/2.00/2.65 give the smooth nose
    # (B-26B washboard lesson).
    windows=[(_y(0.0), _y(2.65)), (_y(2.65), _y(3.70)),
             (_y(15.30), _y(FUSELAGE_END_S + 0.4))],
    anchors=[(_y(0.0), _z(-0.77)), (_y(0.12), _z(-1.12)),
             (_y(0.50), _z(-1.45)), (_y(1.00), _z(-1.54)),
             (_y(2.00), _z(-1.62)), (_y(2.65), _z(-1.66)),
             (_y(3.70), _z(-1.70)), (_y(6.0), _z(-1.71)),
             (_y(10.0), _z(-1.56)), (_y(12.0), _z(-1.31)),
             (_y(13.0), _z(-1.15)), (_y(15.30), _z(-0.64)),
             (_y(FUSELAGE_END_S), _z(-0.20))],
    radius=2)
# Plan half width: the centre run grows from the 0.03 m tip to the 0.96 m
# bomb-bay fuselage. The wing (s 4.2-8.8) and tailplane (13.0-15.6) windows end
# past the planform edges and carry boundary anchors, so the pchip cannot
# overshoot to the span (lesson 21).
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(4.20), _y(8.80)), (_y(13.00), _y(15.60))],
    anchors=[(_y(0.0), 0.03), (_y(0.5), 0.50), (_y(1.0), 0.60),
             (_y(1.5), 0.67), (_y(2.0), 0.775), (_y(3.0), 0.82),
             (_y(4.0), 0.955), (_y(4.20), 0.94), (_y(8.80), 0.75),
             (_y(9.50), 0.785), (_y(10.5), 0.725), (_y(11.5), 0.655),
             (_y(12.5), 0.575), (_y(13.0), 0.53), (_y(15.60), 0.15),
             (_y(FUSELAGE_END_S), 0.04)],
    radius=2)
# Canopy: the pilot's raised greenhouse, roof at _z(0.78) = 1.55 m above the
# thrust line, from the windscreen base to the fuselage roof aft.
CANOPY_TOP = Curve([
    (_y(2.10), _z(0.30)), (_y(2.30), _z(0.46)), (_y(2.55), _z(0.60)),
    (_y(2.85), _z(0.70)), (_y(3.15), _z(0.76)), (_y(3.45), _z(0.78)),
    (_y(3.70), _z(0.68)), (_y(3.90), _z(0.58))])

FUSELAGE_SEGMENTS = 28

# Wing: leading/trailing edges from the drawn plan (the fitted root chord is
# 3.77 m, tip 1.48 m; the planform is the drawing's own runs). Gull wing:
# inboard panel at 4.5 deg to the nacelle axis, outboard panel flat (the B-25
# signature shape).
WING_STATIONS = BP.planform(_y(8.90), _y(4.40), x_min=0.10)
WING = Planform([(x, le, te) for x, le, te in WING_STATIONS], 0.10, SPAN_HALF)
WING_ROOT_Z = -0.10
WING_BREAK_X = 2.85
WING_DIHEDRAL = math.radians(4.5)
WING_ROOT_THICKNESS = 0.15
WING_TIP_THICKNESS = 0.10
WING_CAMBER = 0.02

TAIL_SPAN_HALF = 3.40
_TAIL_STATIONS = BP.planform(_y(15.60), _y(13.00), x_min=0.60)
TAIL = Planform([(x, le, te) for x, le, te in _TAIL_STATIONS], 0.60, TAIL_SPAN_HALF)
TAIL_Z = 1.10
TAIL_DIHEDRAL = 0.0
TAIL_THICKNESS = 0.09

# Two Wright R-2600-92 Cyclone radials on the drawn nacelle axes.
NACELLE_X = 2.85
NACELLE_Z = 0.12
NACELLE_FRONT_S = 3.73
NACELLE_REAR_S = 8.08
NACELLE_RADIUS = 0.675
SPINNER_TIP_S = 3.60
PROP_S = 3.72
PROP_RADIUS = 3.84 / 2.0
PROP_BLADES = 3

# Tricycle gear. Stations from the drawing's detached wheel circles; the
# ground line is the published 4.98 m height below the fin top, which agrees
# with the circles to 2 cm after the side view's vertical correction.
MAIN_WHEEL_S = 6.22
MAIN_WHEEL_RADIUS = 0.60
NOSE_WHEEL_S = 1.48
NOSE_WHEEL_RADIUS = 0.36
GROUND_Z = -2.21
MAIN_LEG_X = NACELLE_X
MAIN_AXLE_Z = GROUND_Z + MAIN_WHEEL_RADIUS
NOSE_AXLE_Z = GROUND_Z + NOSE_WHEEL_RADIUS


def fuselage_station_at(y):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.52 * (top - bottom)
    return width, top, bottom, mid


def section_ring(y, scale=1.0, count=FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(
        y, width * scale, mid + (top - mid) * scale,
        mid - (mid - bottom) * scale, count=count,
        breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
        n_upper=2.35, n_lower=2.25)


def stations(s0, s1, step):
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


def build_fuselage(exterior, mat):
    rings = [section_ring(_y(st)) for st in stations(0.02, FUSELAGE_END_S, 0.20)]
    loft("Fuselage", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)


def wing_z(x):
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * min(abs(x), WING_BREAK_X)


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
    twist = math.radians(-0.8) * (abs(t) ** 1.4)
    return (x,
            le_y + dy * math.cos(twist) - dz * math.sin(twist),
            z_center + dy * math.sin(twist) + dz * math.cos(twist))


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 26)]
    half = sorted(set(half + [WING_BREAK_X / SPAN_HALF]))
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-0.8) * (abs(t) ** 1.4)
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
    half = span_stations(TAIL_SPAN_HALF, 15)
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
        x0, x1 = side * 0.12, side * 0.95 * TAIL_SPAN_HALF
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

    build_fins(exterior, mat)


# Fin outline read off the side mask: (drawing z, LE s, TE s). The two fins sit
# at the tailplane tips and are thin airfoil surfaces, not wedges.
_FIN_STATIONS = [
    (1.10, 13.43, 15.23),
    (1.24, 13.45, 15.19),
    (1.48, 13.51, 15.13),
    (1.83, 13.59, 15.13),
    (2.08, 13.65, 15.13),
    (2.31, 13.70, 15.13),
    (2.44, 13.74, 15.08),
    (2.55, 13.77, 14.96),
    (2.67, 13.86, 14.76),
    (2.79, 14.06, 14.39),
]
_FIN_WIDTHS = [
    (1.10, 0.105), (1.24, 0.100), (1.48, 0.094), (1.83, 0.086),
    (2.08, 0.078), (2.31, 0.068), (2.44, 0.058), (2.55, 0.048),
    (2.67, 0.035), (2.79, 0.020),
]


def fin_thickness(z_rel):
    for i in range(len(_FIN_WIDTHS) - 1):
        z0, t0 = _FIN_WIDTHS[i]
        z1, t1 = _FIN_WIDTHS[i + 1]
        if z0 <= z_rel <= z1:
            f = (z_rel - z0) / (z1 - z0)
            return t0 + (t1 - t0) * f
    return _FIN_WIDTHS[-1][1] if z_rel >= _FIN_WIDTHS[-1][0] else _FIN_WIDTHS[0][1]


def build_fins(exterior, mat):
    hinge_s = RUDDER_HINGE_S
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * (TAIL_SPAN_HALF - 0.10)
        fin_rings = []
        for z_d, le_s, te_s in _FIN_STATIONS:
            z = z_d  # fin_outline already returns model z (includes dz)
            le_y, te_y = _y(le_s), _y(te_s)
            chord = max(le_y - te_y, 0.08)
            thickness = fin_thickness(z_d) / chord
            xs = [0.5 * (1.0 - math.cos(math.pi * i / 12.0)) for i in range(13)]
            fin_rings.append(
                [(x + naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                  le_y - xc * chord, z) for xc in xs]
                + [(x - naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                    le_y - xc * chord, z) for xc in reversed(xs[1:])])
        loft(f"Fin{suffix}", fin_rings, exterior, mat, cap_start=True,
             cap_end=True, split_angle_deg=32.0)

        rudder_levels = [1.16 + (2.72 - 1.16) * i / 8.0 for i in range(9)]
        pivot = (0.0, _y(hinge_s), 1.95)
        rudder_rings = []
        for z in rudder_levels:
            zd = z
            le_s = te_s = None
            for i in range(len(_FIN_STATIONS) - 1):
                z0 = _FIN_STATIONS[i][0]
                z1 = _FIN_STATIONS[i + 1][0]
                if z0 <= zd <= z1:
                    f = (zd - z0) / max(z1 - z0, 1e-6)
                    le_s = _FIN_STATIONS[i][1] + (_FIN_STATIONS[i + 1][1] - _FIN_STATIONS[i][1]) * f
                    te_s = _FIN_STATIONS[i][2] + (_FIN_STATIONS[i + 1][2] - _FIN_STATIONS[i][2]) * f
                    break
            if le_s is None:
                le_s, te_s = _FIN_STATIONS[-1][1], _FIN_STATIONS[-1][2]
            le_y, te_y = _y(le_s), _y(te_s)
            chord = max(le_y - te_y, 0.08)
            hinge = min(max(_y(hinge_s), te_y + 0.05), le_y - 0.10)
            thickness = fin_thickness(zd) / chord
            xs = [1.0 - (1.0 - (hinge - te_y) / chord) * i2 / 8.0 for i2 in range(9)]
            pts = ([(x + naca_offset(0.0, 0.4, thickness, xc)[1] * chord + 0.005,
                     le_y - xc * chord, z) for xc in xs]
                   + [(x - naca_offset(0.0, 0.4, thickness, xc)[1] * chord - 0.005,
                       le_y - xc * chord, z) for xc in reversed(xs)])
            rudder_rings.append([(p[0] - pivot[0], p[1] - pivot[1], p[2] - pivot[2])
                                 for p in pts])
        obj = loft(f"Rudder{suffix}", rudder_rings, exterior, mat, cap_start=True,
                   cap_end=True, split_angle_deg=32.0)
        obj.location = pivot
        parent_keep(obj, bpy.data.objects.get("Rudder"))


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


def nacelle_centre_z(st):
    f = min(1.0, max(0.0, (st - NACELLE_FRONT_S) / (NACELLE_REAR_S - NACELLE_FRONT_S)))
    f = f * f * (3.0 - 2.0 * f)
    return NACELLE_Z + 0.30 * f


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
            (NACELLE_FRONT_S, 0.675), (4.10, 0.675), (4.60, 0.66),
            (5.20, 0.64), (5.90, 0.57), (6.60, 0.47), (7.20, 0.37),
            (7.70, 0.25), (NACELLE_REAR_S, 0.03),
        ]
        rings = [nacelle_ring(x, st, r, nacelle_centre_z(st), flatten=0.95)
                 for st, r in profile]
        loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
             cap_start=False, cap_end=True, split_angle_deg=36.0)

        lip = [nacelle_ring(x, NACELLE_FRONT_S - 0.02, 0.675, NACELLE_Z, flatten=0.91),
               nacelle_ring(x, NACELLE_FRONT_S + 0.03, 0.62, NACELLE_Z, flatten=0.95),
               nacelle_ring(x, NACELLE_FRONT_S + 0.07, 0.54, NACELLE_Z, flatten=0.96)]
        loft(f"CowlLip{suffix}", lip, exterior, mats["airframe"],
             cap_start=False, cap_end=False, split_angle_deg=50.0)
        annulus(f"CowlCore{suffix}", (x, _y(NACELLE_FRONT_S + 0.065), NACELLE_Z),
                0.30, 0.54, 24, exterior, mats["dark"])

        # R-2600 exhaust: six stubs low on the outboard cowl side.
        for k in (-1.0, 1.0):
            for i in range(6):
                st = NACELLE_FRONT_S + 0.50 + 0.16 * i
                angle = math.radians(-42.0)
                r = 0.64
                base = (x + k * r * math.cos(angle), _y(st),
                        nacelle_centre_z(st) + r * math.sin(angle))
                tip = (base[0] + k * 0.09, base[1] - 0.12, base[2] - 0.04)
                cylinder_between(f"Exhaust{suffix}{k:+.0f}{i}", base, tip, 0.028,
                                 exterior, mats["dark"], vertices=8)

        # Spinner and three-blade Hamilton Standard propeller, 3.84 m diameter.
        rings = []
        for st, radius in ((SPINNER_TIP_S, 0.02), (3.63, 0.10), (3.67, 0.18),
                           (3.70, 0.25), (NACELLE_FRONT_S, 0.30)):
            rings.append(nacelle_ring(x, st, radius, NACELLE_Z, count=22))
        loft(f"Spinner{suffix}", rings, exterior, mats["spinner"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)

        prop = empty(f"Propeller{suffix}", (x, _y(PROP_S), NACELLE_Z), exterior)
        all_verts, all_faces = [], []
        for blade in range(PROP_BLADES):
            angle = 2.0 * math.pi * blade / PROP_BLADES + math.radians(20.0)
            ca, sa = math.cos(angle), math.sin(angle)
            ring_indices = []
            for r in [0.28, 0.55, 0.90, 1.28, 1.62, 1.86, 1.925]:
                chord = 0.24 + 0.17 * math.sin(math.pi * min(1.0, (r - 0.28) / 1.645))
                pitch = math.radians(45.0 - 25.0 * (r - 0.28) / 1.645)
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
        top = (x, wy + 0.45, NACELLE_Z - 0.45)
        pivot = empty(f"GearMain{suffix}", top, exterior)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top, (x, wy, MAIN_AXLE_Z),
                             0.080, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (x - 0.26, wy, MAIN_AXLE_Z),
                             (x + 0.26, wy, MAIN_AXLE_Z), 0.052, exterior, metal,
                             vertices=10),
            cylinder(f"GearWheel{suffix}", (x, wy, MAIN_AXLE_Z), MAIN_WHEEL_RADIUS,
                     0.32, exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=26),
            cylinder(f"GearHub{suffix}", (x, wy, MAIN_AXLE_Z), 0.25, 0.33,
                     exterior, metal, axis=(1.0, 0.0, 0.0), vertices=18),
        ]
        for part in parts:
            parent_keep(part, pivot)

    # Tricycle nose gear, contract node GearTail (the third leg).
    ny = _y(NOSE_WHEEL_S)
    ntop = (0.0, ny + 0.55, -1.05)
    nose = empty("GearTail", ntop, exterior)
    parts = [
        cylinder_between("GearNoseLeg", ntop, (0.0, ny, NOSE_AXLE_Z), 0.065,
                         exterior, metal),
        cylinder_between("GearNoseAxle", (-0.20, ny, NOSE_AXLE_Z),
                         (0.20, ny, NOSE_AXLE_Z), 0.042, exterior, metal, vertices=10),
        cylinder("GearNoseWheel", (0.0, ny, NOSE_AXLE_Z), NOSE_WHEEL_RADIUS, 0.22,
                 exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=22),
        cylinder("GearNoseHub", (0.0, ny, NOSE_AXLE_Z), 0.17, 0.23,
                 exterior, metal, axis=(1.0, 0.0, 0.0), vertices=16),
    ]
    for part in parts:
        parent_keep(part, nose)


def upper_surface_z(y, x, offset=0.0):
    width, top, bottom, mid = fuselage_station_at(y)
    c = min(1.0, abs(x) / max(width, 1e-6))
    return mid + (top - mid) * (max(0.0, 1.0 - c ** 2.35) ** (1.0 / 2.35)) + offset


def fuselage_side_x(y, z, side, offset=0.008):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = 2.35, max(1e-6, z_top - mid)
    else:
        n, radius = 2.25, max(1e-6, mid - z_bottom)
    t = min(1.0, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t ** n) ** (1.0 / n))
    return side * (x + offset)


def fuselage_surface_point(y, angle, offset=1.003):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.35 if sn >= 0.0 else 2.25
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(sn) ** power, sn)
    return x, y, z


def build_glazing(exterior, glass, frame, dark):
    # Bombardier greenhouse: the whole nose forward of the windscreen is
    # glazed, framed by thin bows and longerons on the glass (not tubes 12 mm
    # proud). A dark inner shell keeps the cavity reading as glazing.
    nose_sts = stations(0.06, NOSE_GLASS_S, 0.10)
    loft("NoseGlazingInner", [section_ring(_y(st), 0.995, count=22) for st in nose_sts],
         exterior, dark, cap_start=True, cap_end=False, split_angle_deg=55.0)
    loft("NoseGlazing", [section_ring(_y(st), 1.008, count=22) for st in nose_sts],
         exterior, glass, cap_start=True, cap_end=False, split_angle_deg=55.0)
    for st in (0.10, 0.75, 1.40, NOSE_GLASS_S):
        ring = section_ring(_y(st), 1.010, count=22)
        tube_from_points(f"NoseFrame{st:.2f}", ring + [ring[0]], 0.010, exterior, frame,
                         resolution=0)
    for k in (1, 5, 10, 15, 20):
        pts = [section_ring(_y(st), 1.011, count=22)[k] for st in nose_sts]
        tube_from_points(f"NoseBar{k}", pts, 0.007, exterior, frame, resolution=0)
    # Flat bombardier's optical panel low in the nose.
    y_panel = _y(0.28)
    width, top, bottom, mid = fuselage_station_at(y_panel)
    cylinder("OpticalPanel", (0.0, y_panel, mid - 0.16), 0.12, 0.008, exterior, glass,
             axis=(0.0, 1.0, 0.0), vertices=24)
    annulus("OpticalPanelFrame", (0.0, y_panel, mid - 0.16), 0.115, 0.132, 24, exterior, frame)

    # Stepped windscreen from the glazing top to the canopy roof.
    s_low, s_high = WINDSCREEN_S
    y_low, y_high = _y(s_low), _y(s_high)
    width_low, top_low, _, _ = fuselage_station_at(y_low)
    width_high, top_high, _, _ = fuselage_station_at(y_high)
    low_w = min(0.60, width_low * 0.80)
    high_w = min(0.54, width_high * 0.66)
    low = [(-low_w, y_low), (0.0, y_low), (low_w, y_low)]
    high = [(-high_w, y_high), (0.0, y_high), (high_w, y_high)]
    verts = [(x, y, upper_surface_z(y, x, 0.012)) for x, y in low + high]
    faces = [(0, 1, 4, 3), (1, 2, 5, 4)]
    mesh_object("Windscreen", verts, faces, exterior, glass, smooth=False,
                split_angle_deg=50.0)
    for label, idx in (("Centre", 1), ("SideL", 0), ("SideR", 2)):
        a = (verts[idx][0], verts[idx][1], verts[idx][2] - 0.004)
        b = (verts[idx + 3][0], verts[idx + 3][1], verts[idx + 3][2] - 0.004)
        cylinder_between(f"WindscreenPost{label}", a, b, 0.020, exterior, frame,
                         vertices=6)
    for name, pts in (("WindscreenSill", low), ("WindscreenHeader", high)):
        tube_from_points(name, [(x, y, upper_surface_z(y, x, 0.006)) for x, y in pts],
                         0.016, exterior, frame, resolution=0)

    # Pilot's canopy over the cockpit, following CANOPY_TOP.
    sts = stations(s_high, CANOPY_REAR_S, 0.20)
    rings = []
    for st in sts:
        y = _y(st)
        width, top, _, _ = fuselage_station_at(y)
        ctop = CANOPY_TOP(y)
        rings.append([(width * 0.78 * math.cos(math.pi * i / 10),
                       y, top + (ctop - top) * math.sin(math.pi * i / 10))
                      for i in range(11)])
    loft("CanopyGlass", rings, exterior, glass, cap_start=False, cap_end=False,
         split_angle_deg=55.0)
    for st in (s_high + 0.25, s_high + 0.75, CANOPY_REAR_S - 0.10):
        y = _y(st)
        width, top, _, _ = fuselage_station_at(y)
        ctop = CANOPY_TOP(y)
        pts = [(width * 0.80 * math.cos(math.pi * i / 10), y,
                top + (ctop - top) * math.sin(math.pi * i / 10)) for i in range(11)]
        tube_from_points(f"CanopyBow{st:.2f}", pts, 0.016, exterior, frame, resolution=0)
    for side in (-1.0, 1.0):
        pts = []
        for st in sts:
            y = _y(st)
            width, top, _, _ = fuselage_station_at(y)
            pts.append((side * width * 0.78, y, top + 0.05))
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", pts, 0.014,
                         exterior, frame, resolution=0)
    # Cockpit side windows in the raised canopy.
    for side in (-1.0, 1.0):
        for st in (2.75, 3.15, 3.50):
            y = _y(st)
            width, top, _, _ = fuselage_station_at(y)
            x = fuselage_side_x(y, top + 0.24, side, offset=0.006)
            box(f"CockpitWindow{side:+.0f}{st:.2f}", (x, y, top + 0.24),
                (0.012, 0.24, 0.18), exterior, dark)


def build_turrets(exterior, mats):
    dark, frame = mats["dark"], mats["frame"]
    # Bendix dorsal turret (low dome) forward of the wing on the centreline.
    y = _y(DORSAL_TURRET_S)
    width, top, _, _ = fuselage_station_at(y)
    rings = []
    for i in range(6):
        phi = 0.5 * math.pi * i / 5.0
        r = 0.60 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 18), y + 0.60 * math.sin(phi),
                       top - 0.03 + 0.40 * math.sin(phi)) for k in range(18)])
    loft("DorsalTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side in (-1.0, 1.0):
        cylinder_between(f"DorsalGun{side:+.0f}",
                         (side * 0.09, y + 0.12, top + 0.26),
                         (side * 0.11, y - 0.62, top + 0.20), 0.024, exterior, dark,
                         vertices=8)
    # Bell M-7 tail turret at the aft fuselage.
    ty = _y(TAIL_TURRET_S)
    width, top, bottom, mid = fuselage_station_at(ty)
    rings = []
    for i in range(6):
        phi = 0.5 * math.pi * i / 5.0
        r = 0.50 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 18), ty - 0.46 * math.sin(phi),
                       mid + 0.05 + 0.40 * math.sin(phi)) for k in range(18)])
    loft("TailTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side in (-1.0, 1.0):
        cylinder_between(f"TailGun{side:+.0f}",
                         (side * 0.08, ty - 0.28, mid + 0.14),
                         (side * 0.10, ty - 0.62, mid + 0.08), 0.022, exterior, dark,
                         vertices=8)
    # Waist windows and guns aft of the bomb bay.
    wy = _y(WAIST_GUN_S)
    width, top, bottom, mid = fuselage_station_at(wy)
    for side in (-1.0, 1.0):
        x = fuselage_side_x(wy, mid + 0.10, side, offset=0.005)
        box(f"WaistWindow{side:+.0f}", (x, wy, mid + 0.10), (0.010, 0.52, 0.30),
            exterior, dark)
        cylinder_between(f"WaistGun{side:+.0f}", (x + side * 0.02, wy, mid + 0.08),
                         (x + side * 0.14, wy - 0.55, mid + 0.04), 0.020,
                         exterior, dark, vertices=8)


def build_guns(exterior, mats):
    dark = mats["dark"]
    # Four fixed .50 package guns in conformal blisters, two per side, pilot
    # fired (the B-25J fit; turrets and flexible guns wait for S2). The
    # blister is a short streamlined pod lofted on the fuselage side, not a
    # flat box stacked on the curved skin.
    for side in (-1.0, 1.0):
        for k, zz in enumerate((0.62, 0.24)):
            sts = [(4.02, 0.02, 0.03), (4.18, 0.09, 0.08), (4.45, 0.12, 0.11),
                   (4.70, 0.09, 0.08), (4.86, 0.02, 0.03)]
            rings = []
            for st, w, d in sts:
                y = _y(st)
                xc = fuselage_side_x(y, zz, side, offset=0.0)
                rings.append([(xc + side * (0.02 + w * math.cos(2 * math.pi * i / 14)), y,
                               zz + d * math.sin(2 * math.pi * i / 14)) for i in range(14)])
            loft(f"PackageBlister{side:+.0f}{k}", rings, exterior, mats["airframe"],
                 cap_start=True, cap_end=True, split_angle_deg=50.0)
            sy = _y(4.18)
            xb = fuselage_side_x(sy, zz, side, offset=0.02) + side * 0.10
            cylinder_between(f"PackageGun{side:+.0f}{k}", (xb, sy, zz),
                             (xb + side * 0.04, _y(3.55), zz - 0.02), 0.024,
                             exterior, dark, vertices=8)
    # One fixed .50 in the nose, pilot fired (barrel kept inside the drawn
    # nose envelope; lesson 34).
    ny = _y(0.55)
    width, top, bottom, mid = fuselage_station_at(ny)
    cylinder_between("NoseGunFixed", (0.0, ny, mid - 0.02), (0.0, _y(0.06), mid - 0.03),
                     0.026, exterior, dark, vertices=8)


def build_details(exterior, mats):
    dark, metal = mats["dark"], mats["metal"]
    # Ventral escape hatch / step under the cockpit, the teardrop the side
    # drawing hangs below the belly at s 2.9-3.55.
    hatch = [(2.88, 0.03, 0.02), (3.00, 0.15, 0.17), (3.20, 0.17, 0.21),
             (3.40, 0.10, 0.12), (3.55, 0.02, 0.02)]
    rings = []
    for st, w, d in hatch:
        y = _y(st)
        bottom = fuselage_station_at(y)[2]
        rings.append([(w * math.cos(2 * math.pi * i / 14), y,
                       bottom + 0.01 + d * math.sin(2 * math.pi * i / 14))
                      for i in range(14)])
    loft("VentralHatch", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    # Astrodome behind the dorsal turret.
    ay = _y(ASTRODOME_S)
    width, top, _, _ = fuselage_station_at(ay)
    rings = []
    for i in range(5):
        phi = 0.5 * math.pi * i / 4.0
        r = 0.19 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 14), ay + 0.20 * math.sin(phi),
                       top + 0.02 + 0.12 * math.sin(phi)) for k in range(14)])
    loft("Astrodome", rings, exterior, mats["glass"], cap_start=True, cap_end=True,
         split_angle_deg=55.0)
    # Antenna mast and wire anchor on the cabin roof.
    my = _y(3.85)
    cylinder_between("AntennaMast", (0.0, my, CANOPY_TOP(my) - 0.02),
                     (0.0, my - 0.10, CANOPY_TOP(my) + 0.38), 0.014, exterior, dark,
                     vertices=8)
    # Pitot on the port wing leading edge.
    px = -8.4
    _, _, le, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("Pitot", (px, le - 0.04, pz), (px, le + 0.55, pz), 0.014,
                     exterior, metal, vertices=8)
    # DF loop on the cabin roof.
    dy = _y(7.20)
    width, top, _, _ = fuselage_station_at(dy)
    cylinder_between("DfLoopPost", (0.0, dy, top), (0.0, dy, top + 0.10), 0.012,
                     exterior, dark, vertices=6)
    cylinder("DfLoop", (0.0, dy, top + 0.14), 0.11, 0.028, exterior, dark,
             axis=(0.0, 1.0, 0.0), vertices=16)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for st in (1.0, 1.8, 2.6, 3.5, 4.5, 5.6, 6.8, 8.0, 9.2, 10.4, 11.6, 12.8, 14.0, 15.2):
        y = _y(st)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 24.0) for i in range(24)]
        tube_from_points(f"PanelFrame{st:.1f}", points, 0.010, exterior, line, resolution=0)
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5,
                  math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
        points = [fuselage_surface_point(_y(st), angle)
                  for st in stations(1.0, FUSELAGE_END_S - 0.1, 0.40)]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.008, exterior, line,
                         resolution=0)
    for t in (-0.95, -0.80, -0.55, -0.30, 0.30, 0.55, 0.80, 0.95):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.008, exterior, line,
                             resolution=0)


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
    for obj in objects:
        set_side_paint(obj, 0.0)
    for name in ("Fuselage", "FinL", "FinR", "RudderL", "RudderR"):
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
    model_dir = os.path.join(root, "game", "assets", "aircraft", "b25j", "model")
    source_dir = os.path.join(root, "art", "aircraft", "b25j")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "b25j_paint_albedo.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))

    if not os.path.exists(paint_path):
        placeholder = bpy.data.images.new("b25j_paint_placeholder", 8, 8)
        placeholder.pixels = [0.42, 0.45, 0.40, 1.0] * 64
        placeholder.filepath_raw = paint_path
        placeholder.file_format = "PNG"
        placeholder.save()

    mats = {
        "airframe": image_material(
            "airframe", paint_path,
            os.path.join(texture_dir, "b25j_camo_normal.png"),
            roughness=0.62, metallic=0.03, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "b25j_camo_orm.png")),
        "metal": material("metal", (0.42, 0.44, 0.43), 0.34, 0.70),
        "dark": material("dark", (0.035, 0.038, 0.035), 0.84, 0.08),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "glass": material("glass", (0.10, 0.13, 0.14), 0.12, 0.0, alpha=0.42,
                          double_sided=True),
        "panel_line": material("panel_line", (0.035, 0.035, 0.030), 0.72, 0.05),
        "frame": material("frame", (0.08, 0.085, 0.080), 0.55, 0.20),
        "spinner": material("spinner", (0.060, 0.060, 0.055), 0.50, 0.15),
    }

    empty("Rudder", (0.0, _y(RUDDER_HINGE_S), _z(1.95)), exterior)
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
    empty("DamageSmokeAnchor", (0.0, _y(5.0), 1.2), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    if os.environ.get("B25J_BOUNDS"):
        import mathutils
        for name in ("Fuselage", "Wing", "NacelleL", "NacelleR", "Tailplane",
                     "FinL", "FinR", "RudderL", "RudderR", "DorsalTurret",
                     "TailTurret", "GearMainL", "GearMainR", "GearTail"):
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
        bake_atlas_normal(painted, detail,
                          os.path.join(texture_dir, "b25j_camo_normal.png"),
                          size=4096, cage_extrusion=0.015, max_ray_distance=0.03)
        ao_path = os.path.join(texture_dir, "b25j_camo_ao.png")
        bake_atlas_ao(painted, ao_path)
        attach_occlusion(mats["airframe"], ao_path)
        bake_paint(painted, "b25j", paint_path, size=4096)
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
    scene["aircraft_id"] = "b25j"
    scene["display_name"] = "North American B-25J Mitchell"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    scene["model_variant"] = "B-25J-25-NC, two R-2600-92, gull wing, tricycle gear"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "b25j.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = os.path.join(model_dir, "b25j_lod0.glb")
    export_glb(glb_path, collection_objects(exterior))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
