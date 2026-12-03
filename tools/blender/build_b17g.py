"""Build the Boeing B-17G-30-BO Flying Fortress (tier B heavy bomber).

Run:

    blender --background --threads 6 --python tools/blender/build_b17g.py

Outputs:

    game/assets/aircraft/b17g/model/b17g_lod0.glb
    art/aircraft/b17g/b17g.blend

Shape sources: the public-domain B-17F T.O. 01-20EF-2 side/plan general
arrangement for the airframe, with the B-17G Bendix chin turret from the 1949
USAF Standard Aircraft Characteristics sheet. Paint is data in
`art/aircraft/b17g/scheme.json` (B-17G-30-BO 42-31909 "Nine-O-Nine", OR-R,
323rd BS/91st BG, June 1944, Olive Drab 41 / Neutral Gray 43).

Shape check: `tools/blueprint_score.py --aircraft b17g`. For fast iteration,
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
    superellipse,
    tube_from_points,
    uv_unwrap_all,
)
from aircraft_blueprint import Curve, Planform, egg_section, span_stations  # noqa: E402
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

SPAN = 31.62
SPAN_HALF = SPAN / 2.0
LENGTH = 22.78

# Tier B has no cockpit camera. T.O. 01-20EF-2 locates the 177.5 in (4.5085 m)
# MAC leading edge at s ~= 5.07 m. Assuming the normal CoG is at 25 % MAC:
# s_CoG = 5.07 + 0.25 * 4.5085 = 6.20 m. Put the origin there, rather than at
# the rejected-pass 10.50 m station.
MAC_LE_S = 5.07
MAC_M = 177.5 * 0.0254
COG_PERCENT_MAC = 0.25
COG_S = MAC_LE_S + COG_PERCENT_MAC * MAC_M
SPINNER_TIP_Y = COG_S
THRUST_Z = 0.0
SIDE_DZ = 0.72


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    return rel + SIDE_DZ


# Stations (metres aft of the nose tip) measured on the T.O. 01-20EF-2
# general arrangement. The drawing's own datum is 0.72 m above the model z=0
# used by the previous pass; SIDE_DZ carries that shift, so the anchors below
# are the raw profile heights (see art/aircraft/b17g/profiles.json).
NOSE_GLASS_S = 1.90
WINDSCREEN_S = (1.90, 2.65)
CANOPY_REAR_S = 3.40
DORSAL_TURRET_S = 7.10
BALL_TURRET_S = 10.40
RADIO_HATCH_S = 13.00
WAIST_GUN_S = 14.50
FIN_LE_S = 18.00
RUDDER_HINGE_S = 21.00
FUSELAGE_END_S = 22.55

# Fuselage curves from the side mask (profiles.json, 0.5 m stations), windowed
# over the wing-root/nacelle bay (s 3.4-10.6) and the fin/dorsal fillet
# (s 17.4+). The skin top is the thick drawing line, not the dorsal-fillet
# silhouette edge; the fillet is built with the fin.
FUSELAGE_TOP = Curve([], windows=[(_y(9.5), _y(18.2))],
                     anchors=[(_y(0.0), _z(-1.80)), (_y(0.5), _z(-1.40)),
                              (_y(1.0), _z(-1.14)), (_y(1.5), _z(-0.98)),
                              (_y(2.0), _z(-0.89)), (_y(2.5), _z(-0.83)),
                              (_y(3.0), _z(-0.57)), (_y(3.5), _z(-0.28)),
                              (_y(4.0), _z(-0.09)), (_y(4.5), _z(-0.06)),
                              (_y(5.0), _z(-0.05)), (_y(6.0), _z(-0.22)),
                              (_y(7.0), _z(-0.36)), (_y(8.0), _z(-0.37)),
                              (_y(9.0), _z(-0.43)),                               (_y(10.0), _z(-0.50)),
                              (_y(11.0), _z(-0.55)), (_y(12.0), _z(-0.55)),
                              (_y(13.0), _z(-0.52)), (_y(14.0), _z(-0.48)),
                              (_y(15.0), _z(-0.42)), (_y(16.0), _z(-0.40)),
                              (_y(17.0), _z(-0.42)), (_y(18.0), _z(-0.48)),
                              (_y(19.0), _z(-0.52)), (_y(20.0), _z(-0.58)),
                              (_y(21.0), _z(-0.65)), (_y(22.0), _z(-0.75)),
                              (_y(FUSELAGE_END_S), _z(-0.90))])
FUSELAGE_BOTTOM = Curve([], windows=[(_y(3.4), _y(10.8)), (_y(9.6), _y(11.4)),
                                     (_y(20.3), _y(FUSELAGE_END_S + 0.5))],
                        anchors=[(_y(0.0), _z(-1.85)), (_y(0.5), _z(-2.09)),
                                 (_y(1.0), _z(-2.52)), (_y(1.5), _z(-2.69)),
                                 (_y(2.0), _z(-2.72)), (_y(2.5), _z(-2.87)),
                                 (_y(3.0), _z(-2.92)), (_y(3.5), _z(-2.95)),
                                 (_y(4.0), _z(-2.97)), (_y(5.0), _z(-2.96)),
                                 (_y(6.0), _z(-2.95)), (_y(7.0), _z(-2.94)),
                                 (_y(9.0), _z(-2.98)), (_y(10.0), _z(-2.98)),
                                 (_y(11.0), _z(-2.87)), (_y(12.0), _z(-2.96)),
                                 (_y(13.0), _z(-2.86)), (_y(14.0), _z(-2.78)),
                                 (_y(15.0), _z(-2.80)), (_y(16.0), _z(-2.73)),
                                 (_y(17.0), _z(-2.51)), (_y(18.0), _z(-2.40)),
                                 (_y(19.0), _z(-2.33)), (_y(20.0), _z(-2.24)),
                                 (_y(21.0), _z(-2.14)), (_y(22.0), _z(-2.04)),
                                 (_y(FUSELAGE_END_S), _z(-1.94))])
FUSELAGE_HALF_WIDTH = Curve([], windows=[(_y(3.2), _y(11.2)), (_y(17.6), _y(FUSELAGE_END_S))],
                            anchors=[(_y(0.0), 0.04), (_y(0.5), 0.78),
                                     (_y(1.0), 0.94), (_y(1.5), 1.03),
                                     (_y(2.0), 1.09), (_y(2.5), 1.13),
                                     (_y(3.0), 1.14), (_y(4.0), 1.15),
                                     (_y(5.0), 1.15), (_y(8.0), 1.15),
                                     (_y(11.0), 1.14), (_y(12.0), 1.085),
                                     (_y(13.0), 1.065), (_y(14.0), 1.025),
                                     (_y(15.0), 0.975), (_y(16.0), 0.92),
                                     (_y(17.0), 0.86), (_y(17.6), 0.80),
                                     (_y(19.0), 0.66), (_y(20.0), 0.55),
                                     (_y(21.0), 0.44), (_y(22.0), 0.32),
                                     (_y(FUSELAGE_END_S), 0.18)])

FUSELAGE_SEGMENTS = 32

# Wing planform from the plan mask (profiles.json): straight taper with the
# printed 8 deg 9 min leading-edge sweepback, the trailing edge swept forward
# 5 deg, and the last metre rounded into the tip. Stations are (span x,
# leading edge s, trailing edge s), s aft of the nose tip.
WING_ROOT_X = 0.0
WING_STATIONS_S = [
    (0.00, 4.55, 10.62),
    (1.50, 4.55, 10.58),
    (2.00, 4.62, 10.56),
    (4.00, 4.88, 10.36),
    (5.00, 5.01, 10.26),
    (8.00, 5.40, 9.97),
    (9.00, 5.54, 9.87),
    (10.00, 5.67, 9.77),
    (11.00, 5.80, 9.68),
    (12.00, 5.94, 9.58),
    (13.00, 6.06, 9.49),
    (14.00, 6.20, 9.40),
    (14.50, 6.26, 9.34),
    (15.00, 6.64, 9.06),
    (15.50, 6.96, 8.61),
    (15.81, 7.46, 8.05),
]
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S],
                WING_ROOT_X, SPAN_HALF)
WING_ROOT_Z = -0.60
WING_BREAK_X = 3.2
WING_DIHEDRAL = math.radians(4.5)
WING_ROOT_THICKNESS = 0.13
WING_TIP_THICKNESS = 0.09
WING_CAMBER = 0.02
WING_TIP_ROUND = 0.94

# Tailplane: 43'-0" span, root chord 3.3 m, straight taper to the rounded tip.
TAIL_ROOT_X = 0.35
_TAIL_STATIONS = [
    (0.35, _y(17.40), _y(20.70)),
    (1.00, _y(17.40), _y(20.69)),
    (2.00, _y(17.65), _y(20.62)),
    (3.00, _y(17.90), _y(20.54)),
    (4.00, _y(18.15), _y(20.46)),
    (5.00, _y(18.39), _y(20.39)),
    (6.00, _y(18.65), _y(20.29)),
    (6.55, _y(18.88), _y(19.98)),
]
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z = 0.75
TAIL_DIHEDRAL = math.radians(2.5)
TAIL_THICKNESS = 0.09

# Four nacelles on the printed axes: inner pair 21'-1.52" (6.44 m) and the
# outers 11'-5.82" (3.50 m) further out, i.e. +/-3.22 and +/-6.72 m.
NACELLE_X = (3.22, 6.72)
NACELLE_Z = (-0.52, -0.44)
NACELLE_FRONT_S = 3.55
NACELLE_REAR_S = (10.05, 9.90)
NACELLE_RADIUS = (0.76, 0.72)
SPINNER_TIP_S = 3.15
PROP_S = 3.32
PROP_RADIUS = 3.53 / 2.0

# Taildragger: the main wheels follow the T.O. station (~6.3 m) below the
# inboard nacelles, and the tail wheel is below the tail cone. A 0.10 m
# longitudinal margin puts the mains just ahead of the assumed CoG. Over the
# 14.90 m wheelbase, 1.70 m of wheel-bottom height gives the published 6.5 deg
# three-point ground line before spring deflection.
MAIN_WHEEL_S = COG_S - 0.10
MAIN_WHEEL_RADIUS = 0.71
TAIL_WHEEL_S = 21.00
TAIL_WHEEL_RADIUS = 0.33
MAIN_CONTACT_Z = -3.75
TAIL_CONTACT_Z = -2.05
MAIN_LEG_X = 3.22
MAIN_AXLE_Z = MAIN_CONTACT_Z + MAIN_WHEEL_RADIUS
TAIL_AXLE_Z = TAIL_CONTACT_Z + TAIL_WHEEL_RADIUS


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
    twist = math.radians(-1.0) * (abs(t) ** 1.4)
    return (x,
            le_y + dy * math.cos(twist) - dz * math.sin(twist),
            z_center + dy * math.sin(twist) + dz * math.cos(twist))


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 28)]
    half = sorted(set(half + [WING_BREAK_X / SPAN_HALF]))
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.0) * (abs(t) ** 1.4)
        section = []
        for cx, cz in airfoil_loop(WING_CAMBER, 0.4, wing_thickness(t), count=24):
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
    """Thin fin plus the long, narrow dorsal fillet from the side drawing."""
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = 0.20
    # (z, LE s, TE s) from the corrected mask. The low leading-edge samples
    # stay against the fuselage spine, then make the drawing's concave S-curve
    # into the rounded cap; the old stations followed the erased diagonal
    # dimension leader and made the whole fillet a straight ramp.
    stations_z = [
        (0.10, 12.00, 22.10),
        (0.18, 13.00, 22.02),
        (0.30, 14.00, 21.94),
        (0.42, 15.00, 21.86),
        (0.58, 16.00, 21.76),
        (0.90, 17.00, 21.62),
        (1.68, 18.00, 21.48),
        (2.48, 19.00, 21.34),
        (3.20, 19.75, 21.18),
        (3.62, 20.15, 20.98),
        (3.74, 20.42, 20.74),
    ]
    fin_widths = [
        (0.10, 0.18), (0.42, 0.28), (0.90, 0.35), (1.68, 0.36),
        (2.48, 0.36), (3.20, 0.32), (3.62, 0.20), (3.74, 0.06),
    ]

    def fin_thickness(z):
        for i in range(len(fin_widths) - 1):
            z0, t0 = fin_widths[i]
            z1, t1 = fin_widths[i + 1]
            if z0 <= z <= z1:
                f = (z - z0) / (z1 - z0)
                return t0 + (t1 - t0) * f
        return fin_widths[-1][1] if z >= fin_widths[-1][0] else fin_widths[0][1]

    fin_rings = []
    for z, le_s, te_s in stations_z:
        le_y, te_y = _y(le_s), _y(te_s)
        chord = max(le_y - te_y, 0.08)
        thickness = fin_thickness(z) / chord
        xs = [0.5 * (1.0 - math.cos(math.pi * i / 12.0)) for i in range(13)]
        fin_rings.append(
            [(naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le_y - xc * chord, z)
             for xc in xs]
            + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le_y - xc * chord, z)
               for xc in reversed(xs[1:])])
    loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    rudder_levels = [root_z + (3.60 - root_z) * i / 8.0 for i in range(9)]
    hinge_z = 0.5 * (root_z + 3.60)
    rudder_rings = []
    for z in rudder_levels:
        pts_z = [p[0] for p in stations_z]
        i = max(0, min(len(pts_z) - 2, next((k for k, v in enumerate(pts_z) if v >= z), 1) - 1))
        f = (z - pts_z[i]) / max(pts_z[i + 1] - pts_z[i], 1e-6)
        le_s = stations_z[i][1] + (stations_z[i + 1][1] - stations_z[i][1]) * f
        te_s = stations_z[i][2] + (stations_z[i + 1][2] - stations_z[i][2]) * f
        le_y, te_y = _y(le_s), _y(te_s)
        chord = max(le_y - te_y, 0.08)
        hinge = min(max(hinge_y, te_y + 0.06), le_y - 0.10)
        thickness = fin_thickness(z) / chord
        xs = [1.0 - (1.0 - (hinge - te_y) / chord) * i2 / 8.0 for i2 in range(9)]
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


def nacelle_centre_z(st, base):
    f = min(1.0, max(0.0, (st - NACELLE_FRONT_S) / (10.4 - NACELLE_FRONT_S)))
    f = f * f * (3.0 - 2.0 * f)
    return base + 0.20 * f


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
        for k, (x0, z0, rear, radius) in enumerate(zip(NACELLE_X, NACELLE_Z,
                                                       NACELLE_REAR_S, NACELLE_RADIUS)):
            label = f"{suffix}{k + 1}"
            x = side * x0
            # The plan's outer nacelles sit ~0.5 m further aft than the inner
            # pair (the drawing's swept wing axes, not a single propeller plane).
            sh = 0.50 if k == 1 else 0.0
            front = NACELLE_FRONT_S + sh
            profile = [
                (front, radius), (4.45 + sh, radius), (4.90 + sh, radius - 0.02),
                (5.60 + sh, radius - 0.04), (6.40 + sh, radius - 0.10),
                (7.20 + sh, radius - 0.20), (8.00 + sh, radius - 0.32),
                (8.80 + sh, radius - 0.46), (9.60 + sh, radius - 0.58),
                (10.00 + sh, 0.12), (rear + sh, 0.03),
            ]
            rings = [nacelle_ring(x, st, r, nacelle_centre_z(st, z0), flatten=0.94)
                     for st, r in profile]
            loft(f"Nacelle{label}", rings, exterior, mats["airframe"],
                 cap_start=False, cap_end=True, split_angle_deg=36.0)

            lip = [nacelle_ring(x, front - 0.02, radius, z0, flatten=0.90),
                   nacelle_ring(x, front + 0.03, radius - 0.06, z0, flatten=0.94),
                   nacelle_ring(x, front + 0.07, radius - 0.16, z0, flatten=0.96)]
            loft(f"CowlLip{label}", lip, exterior, mats["airframe"],
                 cap_start=False, cap_end=False, split_angle_deg=50.0)
            annulus(f"CowlCore{label}", (x, _y(front + 0.065), z0),
                    radius - 0.44, radius - 0.16, 24, exterior, mats["dark"])

            # Exhaust stubs low on the outboard side.
            for kk in (-1.0, 1.0):
                for i in range(6):
                    st = front + 0.55 + 0.18 * i
                    angle = math.radians(-40.0)
                    r = radius - 0.04
                    base = (x + kk * r * math.cos(angle), _y(st),
                            nacelle_centre_z(st, z0) + r * math.sin(angle))
                    tip = (base[0] + kk * 0.10, base[1] - 0.13, base[2] - 0.05)
                    cylinder_between(f"Exhaust{label}{kk:+.0f}{i}", base, tip, 0.030,
                                     exterior, mats["dark"], vertices=8)

            # Spinner and three-blade Hamilton Standard propeller, 3.53 m.
            rings = []
            for st, r in ((SPINNER_TIP_S + sh, 0.02), (3.62 + sh, 0.10), (3.70 + sh, 0.18),
                          (3.78 + sh, 0.25), (3.86 + sh, 0.29), (front, 0.32)):
                rings.append(nacelle_ring(x, st, r, z0, count=22))
            loft(f"Spinner{label}", rings, exterior, mats["spinner"],
                 cap_start=True, cap_end=True, split_angle_deg=45.0)

            prop = empty(f"Propeller{label}", (x, _y(PROP_S + sh), z0), exterior)
            all_verts, all_faces = [], []
            for blade in range(3):
                angle = 2.0 * math.pi * blade / 3.0 + math.radians(20.0)
                ca, sa = math.cos(angle), math.sin(angle)
                ring_indices = []
                for r in [0.30, 0.58, 0.95, 1.35, 1.62, 1.76]:
                    chord = 0.28 + 0.20 * math.sin(math.pi * min(1.0, (r - 0.30) / 1.46))
                    pitch = math.radians(45.0 - 26.0 * (r - 0.30) / 1.46)
                    section = airfoil_loop(0.04, 0.4, 0.12, count=10)
                    start = len(all_verts)
                    for cx, cz in section:
                        z_local = (cx - 0.35) * chord
                        y_local = cz * chord
                        y_rot = y_local * math.cos(pitch) - z_local * math.sin(pitch)
                        z_rot = y_local * math.sin(pitch) + z_local * math.cos(pitch)
                        all_verts.append((x + r * ca - z_rot * sa, _y(PROP_S + sh) + y_rot,
                                          z0 + r * sa + z_rot * ca))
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
            blades = mesh_object(f"PropellerBlades{label}", all_verts, all_faces, exterior,
                                 mats["dark"], smooth=True, split_angle_deg=35.0)
            parent_keep(blades, prop)


def build_gear(exterior, metal, tyre):
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * MAIN_LEG_X
        wy = _y(MAIN_WHEEL_S)
        top = (x, wy - 0.70, -1.05)
        pivot = empty(f"GearMain{suffix}", (x, wy - 0.70, -1.05), exterior)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top, (x, wy, MAIN_AXLE_Z),
                             0.095, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (x - 0.30, wy, MAIN_AXLE_Z),
                             (x + 0.30, wy, MAIN_AXLE_Z), 0.060, exterior, metal,
                             vertices=10),
            cylinder(f"GearWheel{suffix}", (x, wy, MAIN_AXLE_Z), MAIN_WHEEL_RADIUS,
                     0.36, exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=28),
            cylinder(f"GearHub{suffix}", (x, wy, MAIN_AXLE_Z), 0.29, 0.37,
                     exterior, metal, axis=(1.0, 0.0, 0.0), vertices=18),
        ]
        for part in parts:
            parent_keep(part, pivot)

    ny = _y(TAIL_WHEEL_S)
    ntop = (0.0, ny - 0.55, -1.32)
    tail = empty("GearTail", (0.0, ny - 0.55, -1.32), exterior)
    parts = [
        cylinder_between("GearTailLeg", ntop, (0.0, ny, TAIL_AXLE_Z), 0.060,
                         exterior, metal),
        cylinder_between("GearTailAxle", (-0.18, ny, TAIL_AXLE_Z),
                         (0.18, ny, TAIL_AXLE_Z), 0.040, exterior, metal, vertices=10),
        cylinder("GearTailWheel", (0.0, ny, TAIL_AXLE_Z), TAIL_WHEEL_RADIUS, 0.22,
                 exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=22),
        cylinder("GearTailHub", (0.0, ny, TAIL_AXLE_Z), 0.17, 0.23,
                 exterior, metal, axis=(1.0, 0.0, 0.0), vertices=16),
    ]
    for part in parts:
        parent_keep(part, tail)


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
    # Bombardier nose: a framed Plexiglas cone at the tip, 1.10 m on the
    # drawing; solid painted metal aft to the stepped windscreen.
    nose_sts = stations(0.02, NOSE_GLASS_S, 0.06)
    loft("NoseGlazingInner", [section_ring(_y(st), 1.006, count=24) for st in nose_sts],
         exterior, dark, cap_start=True, cap_end=False, split_angle_deg=55.0)
    loft("NoseGlazing", [section_ring(_y(st), 1.016, count=24) for st in nose_sts],
         exterior, glass, cap_start=True, cap_end=False, split_angle_deg=55.0)
    for st, radius in ((NOSE_GLASS_S, 0.008), (0.62, 0.005)):
        ring = section_ring(_y(st), 1.017, count=24)
        tube_from_points(f"NoseFrame{st:.2f}", ring + [ring[0]], radius, exterior, frame,
                         resolution=0)
    for k in (2, 8, 16, 22):
        pts = [section_ring(_y(st), 1.018, count=24)[k] for st in nose_sts]
        tube_from_points(f"NoseBar{k}", pts, 0.005, exterior, frame, resolution=0)
    y_panel = _y(0.08)
    width, top, bottom, mid = fuselage_station_at(y_panel)
    cylinder("OpticalPanel", (0.0, y_panel, mid), 0.105, 0.008, exterior, glass,
             axis=(0.0, 1.0, 0.0), vertices=24)
    annulus("OpticalPanelFrame", (0.0, y_panel, mid), 0.100, 0.114, 24, exterior, frame)

    # Stepped windscreen and canopy.
    s_low, s_high = WINDSCREEN_S
    y_low, y_high = _y(s_low), _y(s_high)
    width_low, top_low, _, _ = fuselage_station_at(y_low)
    width_high, top_high, _, _ = fuselage_station_at(y_high)
    low_w = min(0.66, width_low * 0.82)
    high_w = min(0.58, width_high * 0.70)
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
    # Canopy roof over the cockpit, following the fuselage top.
    sts = stations(s_high, CANOPY_REAR_S, 0.22)
    rings = []
    for st in sts:
        y = _y(st)
        width, top, _, _ = fuselage_station_at(y)
        ctop = top + 0.02 * math.sin(math.pi * (st - s_high) / max(CANOPY_REAR_S - s_high, 1e-6))
        rings.append([(width * 0.80 * math.cos(math.pi * i / 10),
                       y, top + (ctop - top) * math.sin(math.pi * i / 10))
                      for i in range(11)])
    loft("CanopyGlass", rings, exterior, glass, cap_start=False, cap_end=False,
         split_angle_deg=55.0)
    for st in (s_high + 0.25, s_high + 0.75, CANOPY_REAR_S - 0.10):
        y = _y(st)
        width, top, _, _ = fuselage_station_at(y)
        ctop = top + 0.02
        pts = [(width * 0.82 * math.cos(math.pi * i / 10), y,
                top + (ctop - top) * math.sin(math.pi * i / 10)) for i in range(11)]
        tube_from_points(f"CanopyBow{st:.2f}", pts, 0.018, exterior, frame, resolution=0)


def build_turrets(exterior, mats):
    dark, frame = mats["dark"], mats["frame"]
    # Bendix chin turret below the nose.
    y = _y(1.90)
    width, top, bottom, mid = fuselage_station_at(y)
    rings = []
    for i in range(7):
        phi = 0.5 * math.pi * i / 6.0
        r = 0.48 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 20), y + 0.46 * math.sin(phi),
                       bottom - 0.02 - 0.20 * math.sin(phi)) for k in range(20)])
    loft("ChinTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side in (-1.0, 1.0):
        cylinder_between(f"ChinGun{side:+.0f}",
                         (side * 0.10, y - 0.05, bottom - 0.16),
                         (side * 0.12, y - 0.75, bottom - 0.22), 0.026, exterior, dark,
                         vertices=8)

    # Sperry dorsal turret on the centreline.
    y = _y(DORSAL_TURRET_S)
    width, top, _, _ = fuselage_station_at(y)
    rings = []
    for i in range(7):
        phi = 0.5 * math.pi * i / 6.0
        r = 0.58 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 20), y + 0.58 * math.sin(phi),
                       top - 0.03 + 0.38 * math.sin(phi)) for k in range(20)])
    loft("DorsalTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side in (-1.0, 1.0):
        cylinder_between(f"DorsalGun{side:+.0f}",
                         (side * 0.10, y + 0.10, top + 0.28),
                         (side * 0.12, y - 0.75, top + 0.20), 0.026, exterior, dark,
                         vertices=8)

    # Sperry ball turret under the belly.
    y = _y(BALL_TURRET_S)
    width, top, bottom, mid = fuselage_station_at(y)
    rings = []
    for i in range(7):
        phi = 0.5 * math.pi * i / 6.0
        r = 0.50 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 18), y + 0.50 * math.sin(phi),
                       bottom - 0.02 - 0.14 * math.sin(phi)) for k in range(18)])
    loft("BallTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side in (-1.0, 1.0):
        cylinder_between(f"BallGun{side:+.0f}",
                         (side * 0.06, y - 0.05, bottom - 0.08),
                         (side * 0.08, y - 0.65, bottom - 0.12), 0.022, exterior, dark,
                         vertices=8)

    # Waist guns: one enclosed window and barrel each side.
    wy = _y(WAIST_GUN_S)
    width, top, bottom, mid = fuselage_station_at(wy)
    for side in (-1.0, 1.0):
        x = fuselage_side_x(wy, mid + 0.10, side, offset=0.01)
        cylinder(f"WaistWindow{side:+.0f}", (x, wy, mid + 0.10), 0.24, 0.02,
                 exterior, mats["glass"], axis=(1.0, 0.0, 0.0), vertices=18)
        cylinder_between(f"WaistGun{side:+.0f}", (x + side * 0.06, wy, mid + 0.10),
                         (x + side * 0.28, wy - 0.55, mid + 0.06), 0.022,
                         exterior, dark, vertices=8)

    # Radio-room hatch gun on the cabin roof.
    ry = _y(RADIO_HATCH_S)
    width, top, _, _ = fuselage_station_at(ry)
    cylinder("RadioHatch", (0.0, ry, top + 0.02), 0.20, 0.03, exterior, mats["glass"],
             axis=(0.0, 1.0, 0.0), vertices=16)
    cylinder_between("RadioGun", (0.0, ry, top + 0.06), (0.0, ry - 0.50, top + 0.12),
                     0.022, exterior, dark, vertices=8)

    # Tail turret ("stinger") in the tail cone.
    ty = _y(21.90)
    width, top, bottom, mid = fuselage_station_at(ty)
    rings = []
    for i in range(6):
        phi = 0.5 * math.pi * i / 5.0
        r = 0.40 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 18), ty - 0.42 * math.sin(phi),
                       mid + 0.12 + 0.34 * math.sin(phi)) for k in range(18)])
    loft("TailTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side in (-1.0, 1.0):
        cylinder_between(f"TailGun{side:+.0f}",
                         (side * 0.06, ty - 0.25, mid + 0.08),
                         (side * 0.08, ty - 0.80, mid + 0.04), 0.024, exterior, dark,
                         vertices=8)


def build_details(exterior, mats):
    dark, metal = mats["dark"], mats["metal"]
    # Astrodome behind the cockpit.
    ay = _y(4.30)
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
    my = _y(3.40)
    width, top, _, _ = fuselage_station_at(my)
    cylinder_between("AntennaMast", (0.0, my, top - 0.02),
                     (0.0, my - 0.12, top + 0.42), 0.016, exterior, dark,
                     vertices=8)
    # Pitot on the port wing leading edge.
    px = -10.0
    _, _, le, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("Pitot", (px, le - 0.05, pz), (px, le + 0.62, pz), 0.016,
                     exterior, metal, vertices=8)
    # DF loop on the cabin roof.
    dy = _y(5.20)
    width, top, _, _ = fuselage_station_at(dy)
    cylinder_between("DfLoopPost", (0.0, dy, top), (0.0, dy, top + 0.12), 0.014,
                     exterior, dark, vertices=6)
    cylinder("DfLoop", (0.0, dy, top + 0.16), 0.12, 0.03, exterior, dark,
             axis=(0.0, 1.0, 0.0), vertices=16)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for st in (1.6, 2.6, 3.6, 4.6, 5.6, 6.8, 8.0, 9.2, 10.4, 11.6, 12.8, 14.0,
               15.2, 16.4, 17.6, 18.8, 20.0):
        y = _y(st)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 28.0) for i in range(28)]
        tube_from_points(f"PanelFrame{st:.1f}", points, 0.012, exterior, line, resolution=0)
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5,
                  math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
        points = [fuselage_surface_point(_y(st), angle)
                  for st in stations(1.4, FUSELAGE_END_S - 0.1, 0.35)]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.010, exterior, line,
                         resolution=0)
    for t in (-0.95, -0.80, -0.65, -0.50, -0.35, -0.20, 0.20, 0.35, 0.50, 0.65, 0.80, 0.95):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.010, exterior, line,
                             resolution=0)


def set_side_paint(obj, value):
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
    roots = ["PropellerL1", "PropellerL2", "PropellerR1", "PropellerR2",
             "AileronL", "AileronR", "FlapL", "FlapR",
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
    model_dir = os.path.join(root, "game", "assets", "aircraft", "b17g", "model")
    source_dir = os.path.join(root, "art", "aircraft", "b17g")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "b17g_paint_albedo.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))

    if not os.path.exists(paint_path):
        placeholder = bpy.data.images.new("b17g_paint_placeholder", 8, 8)
        placeholder.pixels = [0.55, 0.56, 0.58, 1.0] * 64
        placeholder.filepath_raw = paint_path
        placeholder.file_format = "PNG"
        placeholder.save()

    mats = {
        "airframe": image_material(
            "airframe", paint_path,
            os.path.join(texture_dir, "b17g_camo_normal.png"),
            roughness=0.62, metallic=0.03, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "b17g_camo_orm.png")),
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
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(4.8), 0.9), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    if os.environ.get("B17G_BOUNDS"):
        import mathutils
        for name in ("Fuselage", "Wing", "NacelleL1", "NacelleL2", "NacelleR1",
                     "NacelleR2", "Tailplane", "Fin", "Rudder", "ChinTurret",
                     "DorsalTurret", "BallTurret", "TailTurret", "GearMainL",
                     "GearMainR", "GearTail"):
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
                          os.path.join(texture_dir, "b17g_camo_normal.png"),
                          size=4096, cage_extrusion=0.015, max_ray_distance=0.03)
        ao_path = os.path.join(texture_dir, "b17g_camo_ao.png")
        bake_atlas_ao(painted, ao_path)
        attach_occlusion(mats["airframe"], ao_path)
        bake_paint(painted, "b17g", paint_path, size=4096)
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
    scene["aircraft_id"] = "b17g"
    scene["display_name"] = "Boeing B-17G Flying Fortress"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    scene["model_variant"] = "B-17G-30-BO, four R-1820-97, Bendix chin turret, standard tail turret"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "b17g.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = os.path.join(model_dir, "b17g_lod0.glb")
    export_glb(glb_path, collection_objects(exterior))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
