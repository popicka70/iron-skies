"""Build the Heinkel He 111 H-16 (spec 0011 W2-11, tier B).

Twin Jumo 211F-2 bomber: glazed "Bugkanzel" nose with the offset MG FF, stepped
cockpit, dorsal MG 131 position, ventral Bola gondola with MG 81Z, elliptical
wing and tailplane, single thin fin, retractable main gear under the inboard
nacelles.

Shape source: US War Department FM 30-30 / Navy BUREAU 3 recognition card,
April 1943, p. 124 (public domain; the H-6/K airframe shares the H-16 glazing
and wing). Paint is data in `art/aircraft/he111-h16/scheme.json`.

Run:

    blender --background --threads 6 --python tools/blender/build_he111.py

For a fast shape pass (no atlas or bakes):

    AIRCRAFT_FAST=1 blender --background --threads 6 --python tools/blender/build_he111.py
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
# Dimensions and frame
# ---------------------------------------------------------------------------

SPAN = 22.60
SPAN_HALF = SPAN / 2.0
LENGTH = 16.40

# The recognition card's planform gives MAC 4.15 m with its leading edge 3.56 m
# aft of the nose tip (integrated over the half-wing, doubled). Tier B has no
# cockpit camera, so the origin is the real CoG at a stated 30 % MAC:
# s_CoG = 3.56 + 0.30 * 4.15 = 4.80 m. Main gear s 3.90 (0.90 m ahead), tail
# wheel s 14.60 (9.80 m behind), so the taildragger stance is stable.
MAC_LE_S = 3.56
MAC_M = 4.15
COG_PERCENT_MAC = 0.30
COG_S = MAC_LE_S + COG_PERCENT_MAC * MAC_M
NOSE_Y = COG_S
# BP.dz shifts the side-view profile z onto model z. The side view's fuselage
# centre line is 0.715 m above the view centre, so put the nose tip at -0.315
# and the fuselage datum at z = 0.
NOSE_Z = -0.315
BP = Blueprint("he111-h16", nose_y=NOSE_Y, thrust_z=NOSE_Z)
SIDE_DZ = BP.dz


def _y(s: float) -> float:
    return NOSE_Y - s


def _z(rel: float) -> float:
    return rel + SIDE_DZ


# Stations (metres aft of the nose tip) from the side/plan masks.
NOSE_GLASS_S = 2.05
WINDSCREEN_S = (2.05, 2.80)
CANOPY_REAR_S = 4.20
DORSAL_GUN_S = (5.05, 6.35)
GONDOLA_S = (3.05, 7.20)
FIN_LE_S = 13.45
RUDDER_HINGE_S = 15.10
FUSELAGE_END_S = 16.38

# Fuselage curves. The low-resolution card's traced profile is noisy (the rear
# belly jumps 0.3-0.5 m between neighbouring 0.1 m samples and the current
# anchors zigzagged -1.42/-1.60/-1.41/-1.43), so the whole fuselage outside the
# nose glazing (s 2.05 -> tail) is windowed and lofted through hand anchors taken
# every 0.5-1.0 m from the card AND the published 2.20 m maximum width / cabin
# depth. The nose glazing (s 0-2.05) keeps the raw mask. Anchors are monotone
# (pchip) so there is no overshoot between them; the nose -> cabin -> tail
# transitions are checked for jumps. The canopy, dorsal gun, gondola, wing-root
# fairing and fin are separate objects and are not part of these curves.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(2.05), _y(FUSELAGE_END_S + 0.4))],
    anchors=[(_y(2.05), _z(0.22)), (_y(2.60), _z(0.27)),
             (_y(3.20), _z(0.33)), (_y(3.80), _z(0.39)),
             (_y(4.20), _z(0.42)), (_y(4.75), _z(0.44)),
             (_y(5.50), _z(0.42)), (_y(6.55), _z(0.36)),
             (_y(7.20), _z(0.30)), (_y(8.00), _z(0.23)),
             (_y(8.85), _z(0.17)), (_y(9.50), _z(0.10)),
             (_y(10.50), _z(0.01)), (_y(11.50), _z(-0.09)),
             (_y(12.50), _z(-0.21)), (_y(13.20), _z(-0.31)),
             (_y(14.20), _z(-0.44)), (_y(15.20), _z(-0.58)),
             (_y(16.00), _z(-0.69)), (_y(FUSELAGE_END_S), _z(-0.72))])
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(2.05), _y(FUSELAGE_END_S + 0.4))],
    anchors=[(_y(2.05), _z(-1.66)), (_y(3.00), _z(-1.65)),
             (_y(4.00), _z(-1.62)), (_y(5.00), _z(-1.60)),
             (_y(6.00), _z(-1.62)), (_y(7.00), _z(-1.68)),
             (_y(8.00), _z(-1.76)), (_y(8.85), _z(-1.80)),
             (_y(9.50), _z(-1.78)), (_y(10.50), _z(-1.68)),
             (_y(11.50), _z(-1.58)), (_y(12.50), _z(-1.49)),
             (_y(13.20), _z(-1.43)), (_y(14.20), _z(-1.30)),
             (_y(15.20), _z(-1.05)), (_y(16.00), _z(-0.78)),
             (_y(FUSELAGE_END_S), _z(-0.70))])
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(2.05), _y(FUSELAGE_END_S + 0.4))],
    anchors=[(_y(2.05), 0.87), (_y(2.60), 0.92),
             (_y(3.20), 0.97), (_y(4.00), 1.03),
             (_y(5.00), 1.08), (_y(6.00), 1.10),
             (_y(7.00), 1.10), (_y(8.00), 1.06),
             (_y(8.85), 1.00), (_y(9.50), 0.82),
             (_y(10.50), 0.76), (_y(11.50), 0.70),
             (_y(12.50), 0.63), (_y(13.20), 0.55),
             (_y(14.20), 0.43), (_y(15.20), 0.29),
             (_y(16.00), 0.14), (_y(FUSELAGE_END_S), 0.05)])

FUSELAGE_SEGMENTS = 30

# Wing planform from the card's plan (x, LE s, TE s). The exposed planform area
# is 87.2 m2, matching the published 87.6 m2 gross area; the centre section
# inside the fuselage is included by extending the root to the centre line.
WING_STATIONS_S = [
    (0.00, 3.05, 8.05), (0.50, 3.05, 8.03), (1.00, 3.05, 8.00),
    (1.50, 3.06, 7.98), (2.00, 3.08, 7.96), (2.50, 3.10, 7.94),
    (3.00, 3.14, 7.93), (3.50, 3.19, 7.92), (4.00, 3.28, 7.90),
    (4.50, 3.38, 7.86), (5.00, 3.49, 7.82), (5.50, 3.60, 7.78),
    (6.00, 3.71, 7.73), (6.50, 3.83, 7.67), (7.00, 3.95, 7.60),
    (7.50, 4.07, 7.54), (8.00, 4.20, 7.48), (8.50, 4.32, 7.42),
    (9.00, 4.45, 7.36), (9.50, 4.58, 7.28), (10.00, 4.74, 7.18),
    (10.50, 4.95, 7.05), (11.00, 5.31, 6.94), (11.30, 5.72, 6.50),
]
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S],
                0.0, SPAN_HALF)
WING_ROOT_Z = -1.00
WING_BREAK_X = 2.80
WING_DIHEDRAL = math.radians(6.0)
WING_INCIDENCE = math.radians(2.0)
WING_ROOT_THICKNESS = 0.16
WING_TIP_THICKNESS = 0.10

# Tailplane: elliptical, 8.1 m span, 2.67 m root chord.
TAIL_STATIONS_S = [
    (0.00, 13.58, 16.25), (0.50, 13.61, 16.26), (1.00, 13.66, 16.25),
    (1.50, 13.69, 16.17), (2.00, 13.75, 16.13), (2.50, 13.83, 16.02),
    (3.00, 13.96, 15.91), (3.50, 14.15, 15.72), (4.00, 14.65, 15.19),
]
TAIL = Planform([(x, _y(le), _y(te)) for x, le, te in TAIL_STATIONS_S],
                0.0, 4.05)
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z = 0.02
TAIL_DIHEDRAL = math.radians(0.5)
TAIL_THICKNESS = 0.10

# Nacelles on the plan axes: the drawing's cowls are x 2.4-3.6 m, so the
# engine axis is +/-3.00 m. The nacelle axis sits 1.25 m below the fuselage
# datum; the front is 1.15 m aft of the nose tip, the wing LE at x 3 is 3.14 m.
NACELLE_X = 3.00
NACELLE_Z = -0.65
NACELLE_FRONT_S = 1.40
NACELLE_REAR_S = 3.20
NACELLE_RADIUS = 0.60
SPINNER_TIP_S = 1.20
PROP_S = 1.28
PROP_RADIUS = 3.50 / 2.0

# Taildragger gear. The stance is fixed by the published 4.00 m three-point
# height: the fin top is 2.72 m above the datum, so the ground under the fin is
# at -1.38 m; over the 10.7 m wheelbase that is 8.0 deg nose-up. Main contact
# z -2.88 m, tail contact z -1.38 m. (See validation.md for the citation.)
MAIN_WHEEL_S = 3.90
MAIN_WHEEL_RADIUS = 0.55
MAIN_GEAR_X = 2.80
MAIN_CONTACT_Z = -2.88
TAIL_WHEEL_S = 14.60
TAIL_WHEEL_RADIUS = 0.23
TAIL_CONTACT_Z = -1.38
MAIN_AXLE_Z = MAIN_CONTACT_Z + MAIN_WHEEL_RADIUS
TAIL_AXLE_Z = TAIL_CONTACT_Z + TAIL_WHEEL_RADIUS


def fuselage_station_at(y):
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.46 * (top - bottom)
    return width, top, bottom, mid


def section_ring(y, scale=1.0, count=FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(y, width * scale, mid + (top - mid) * scale,
                       mid - (mid - bottom) * scale, count=count,
                       breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
                       n_upper=2.2, n_lower=2.4)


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
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 34)]
    half = sorted(set(half + [WING_BREAK_X / SPAN_HALF]))
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.0) * (abs(t) ** 1.4)
        section = []
        for cx, cz in airfoil_loop(0.02, 0.4, wing_thickness(t), count=24):
            dz = cz * chord + (0.5 - cx) * chord * math.tan(WING_INCIDENCE)
            section.append((x,
                            le_y - cx * chord * math.cos(twist) - dz * math.sin(twist),
                            z_center + dz * math.cos(twist) - cx * chord * math.sin(twist)))
        rings.append(section)
    loft("Wing", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)


def build_wing_panel(name, t0, t1, exterior, mat, chord0=0.72, chord1=1.0):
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


# Fin outline (drawing z relative to the side view, LE s, TE s). The rows in
# profiles.json carry the fin from z 1.5 up; the root is bridged to the spine.
FIN_STATIONS = [
    (0.30, 13.40, 16.40), (0.60, 13.42, 16.30), (0.90, 13.46, 16.12),
    (1.20, 13.52, 15.98), (1.50, 13.60, 15.85), (1.80, 13.74, 15.68),
    (2.10, 13.94, 15.50), (2.35, 14.17, 15.36), (2.55, 14.44, 15.20),
    (2.66, 14.66, 15.03), (2.72, 14.75, 14.83),
]


def fin_thickness(z_model):
    # 0.16 m full thickness at the root, 0.05 at the tip.
    a = min(1.0, max(0.0, (z_model - 0.30) / (2.72 - 0.30)))
    return 0.16 - 0.11 * a


def fin_edges(z_model):
    for i in range(len(FIN_STATIONS) - 1):
        z0, le0, te0 = FIN_STATIONS[i]
        z1, le1, te1 = FIN_STATIONS[i + 1]
        if z0 <= z_model <= z1:
            f = (z_model - z0) / max(z1 - z0, 1e-6)
            return le0 + (le1 - le0) * f, te0 + (te1 - te0) * f
    if z_model < FIN_STATIONS[0][0]:
        return FIN_STATIONS[0][1], FIN_STATIONS[0][2]
    return FIN_STATIONS[-1][1], FIN_STATIONS[-1][2]


def build_fin(exterior, mat):
    root_z = 0.30
    top_z = 2.72
    levels = [root_z + (top_z - root_z) * i / 16.0 for i in range(17)]
    fin_rings = []
    rudder_rings = []
    hinge_z = 1.45
    hinge_y = _y(RUDDER_HINGE_S)
    for z in levels:
        le_s, te_s = fin_edges(z)
        le_y, te_y = _y(le_s), _y(te_s)
        chord = max(le_y - te_y, 0.04)
        thickness = fin_thickness(z) / chord
        xs = [0.5 * (1.0 - math.cos(math.pi * i / 14.0)) for i in range(15)]
        fin_rings.append(
            [(naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
              le_y - xc * chord, z) for xc in xs]
            + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                le_y - xc * chord, z) for xc in reversed(xs[1:])])
        # Rudder aft of the hinge, as a thin slab following the fin TE.
        hinge = min(max(hinge_y, te_y + 0.04), le_y - 0.08)
        hf = (le_y - hinge) / chord
        xs_r = [hf + (1.0 - hf) * i / 6.0 for i in range(7)]
        rudder_rings.append(
            [(naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
              le_y - xc * chord - hinge_y, z - hinge_z) for xc in xs_r]
            + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                le_y - xc * chord - hinge_y, z - hinge_z)
               for xc in reversed(xs_r[:-1])])
    loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)
    obj = loft("Rudder", rudder_rings, exterior, mat, cap_start=True,
               cap_end=True, split_angle_deg=32.0)
    obj.location = (0.0, hinge_y, hinge_z)
    for ring in rudder_rings:
        pass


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


def build_nacelles(exterior, mats):
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X
        profile = [
            (NACELLE_FRONT_S, NACELLE_RADIUS), (1.40, NACELLE_RADIUS),
            (1.90, NACELLE_RADIUS - 0.01), (2.40, NACELLE_RADIUS - 0.04),
            (2.90, NACELLE_RADIUS - 0.12), (NACELLE_REAR_S, 0.10),
        ]
        rings = [nacelle_ring(x, st, r, nacelle_centre_z(st)) for st, r in profile]
        loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
             cap_start=False, cap_end=True, split_angle_deg=36.0)

        # Annular radiator: rounded cowl lip, recessed dark core.
        lip = [nacelle_ring(x, NACELLE_FRONT_S - 0.02, NACELLE_RADIUS, NACELLE_Z, flatten=0.90),
               nacelle_ring(x, NACELLE_FRONT_S + 0.03, NACELLE_RADIUS - 0.05, NACELLE_Z, flatten=0.94),
               nacelle_ring(x, NACELLE_FRONT_S + 0.08, NACELLE_RADIUS - 0.15, NACELLE_Z, flatten=0.96)]
        loft(f"CowlLip{suffix}", lip, exterior, mats["airframe"],
             cap_start=False, cap_end=False, split_angle_deg=50.0)
        annulus(f"CowlCore{suffix}", (x, _y(NACELLE_FRONT_S + 0.075), NACELLE_Z),
                NACELLE_RADIUS - 0.40, NACELLE_RADIUS - 0.15, 24,
                exterior, mats["dark"])

        # Jumo 211 exhaust stubs low on the outboard side.
        for kk in (-1.0,):
            for i in range(6):
                st = NACELLE_FRONT_S + 0.45 + 0.16 * i
                angle = math.radians(-38.0)
                r = NACELLE_RADIUS - 0.04
                base = (x + kk * r * math.cos(angle), _y(st),
                        nacelle_centre_z(st) + r * math.sin(angle))
                tip = (base[0] + kk * 0.09, base[1] - 0.12, base[2] - 0.04)
                cylinder_between(f"Exhaust{suffix}{i}", base, tip, 0.028,
                                 exterior, mats["dark"], vertices=8)

        # Spinner and three-blade VDM propeller, 3.50 m.
        rings = []
        for st, r in ((SPINNER_TIP_S, 0.02), (SPINNER_TIP_S + 0.07, 0.10),
                      (SPINNER_TIP_S + 0.15, 0.18), (SPINNER_TIP_S + 0.23, 0.25),
                      (SPINNER_TIP_S + 0.31, 0.29), (NACELLE_FRONT_S, 0.31)):
            rings.append(nacelle_ring(x, st, r, NACELLE_Z, count=22))
        loft(f"Spinner{suffix}", rings, exterior, mats["spinner"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)

        prop = empty(f"Propeller{suffix}", (x, _y(PROP_S), NACELLE_Z), exterior)
        all_verts, all_faces = [], []
        for blade in range(3):
            angle = 2.0 * math.pi * blade / 3.0 + math.radians(18.0)
            ca, sa = math.cos(angle), math.sin(angle)
            ring_indices = []
            for r in [0.28, 0.55, 0.90, 1.28, 1.60, 1.72]:
                chord = 0.28 + 0.20 * math.sin(math.pi * min(1.0, (r - 0.28) / 1.44))
                pitch = math.radians(44.0 - 28.0 * (r - 0.28) / 1.44)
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
        blades = mesh_object(f"PropellerBlades{suffix}", all_verts, all_faces,
                             exterior, mats["dark"], smooth=True,
                             split_angle_deg=35.0)
        parent_keep(blades, prop)


# ---------------------------------------------------------------------------
# Glazing, gondola, dorsal position, gear, details
# ---------------------------------------------------------------------------


def arch_points(y, width, top, base, count, exponent=2.3):
    power = 2.0 / exponent
    pts = []
    for i in range(count + 1):
        theta = math.pi * i / count
        c, sn = math.cos(theta), math.sin(theta)
        pts.append((width * math.copysign(abs(c) ** power, c), y,
                    base + (top - base) * abs(sn) ** power))
    return pts


def build_glazing(exterior, mats):
    glass, frame = mats["glass"], mats["frame"]

    # Bugkanzel: the whole forward fuselage is glazed. Build a glass shell just
    # outside the fuselage section and add the main frames.
    nose_sts = stations(0.03, NOSE_GLASS_S, 0.16)
    loft("NoseGlazing", [section_ring(_y(st), 1.006, count=22) for st in nose_sts],
         exterior, glass, cap_start=True, cap_end=False, split_angle_deg=60.0)
    for st in nose_sts[2::2]:
        ring = section_ring(_y(st), 1.014, count=22)
        tube_from_points(f"NoseFrame{st:.2f}", ring + [ring[0]], 0.016,
                         exterior, frame, resolution=0)
    for k in (2, 5, 8, 11, 14, 17, 20):
        pts = [section_ring(_y(st), 1.014, count=22)[k] for st in nose_sts]
        tube_from_points(f"NoseRib{k}", pts, 0.014, exterior, frame, resolution=0)

    # Stepped cockpit canopy over s 2.05-4.20, following the fuselage top.
    sts = stations(2.05, CANOPY_REAR_S, 0.18)
    facets = 10
    rings = []
    for st in sts:
        y = _y(st)
        width, top, bottom, mid = fuselage_station_at(y)
        ctop = top + 0.03 * math.sin(math.pi * (st - 2.05) / (CANOPY_REAR_S - 2.05))
        rings.append(arch_points(y, width * 0.78, ctop, top - 0.02, facets))
    per = facets + 1
    verts = [v for ring in rings for v in ring]
    faces = [(i * per + j, i * per + j + 1, (i + 1) * per + j + 1, (i + 1) * per + j)
             for i in range(len(rings) - 1) for j in range(facets)]
    rear = len(verts)
    last = rings[-1]
    verts.append((0.0, last[0][1], sum(p[2] for p in last) / len(last)))
    base_i = (len(rings) - 1) * per
    faces += [(rear, base_i + j, base_i + j + 1) for j in range(facets)]
    mesh_object("CanopyGlass", verts, faces, exterior, glass, smooth=True,
                split_angle_deg=50.0)
    for st in (2.10, 2.45, 2.85, 3.30, 3.75, 4.12):
        y = _y(st)
        width, top, bottom, mid = fuselage_station_at(y)
        ctop = top + 0.03 * math.sin(math.pi * (st - 2.05) / (CANOPY_REAR_S - 2.05))
        tube_from_points(f"CanopyBow{st:.2f}",
                         arch_points(y, width * 0.80, ctop + 0.008, top - 0.02, 12),
                         0.016, exterior, frame, resolution=0)

    # Dorsal MG 131 position: a low armored dome with a rear-firing barrel.
    y = _y(5.70)
    width, top, bottom, mid = fuselage_station_at(y)
    rings = []
    for i in range(6):
        phi = 0.5 * math.pi * i / 5.0
        r = 0.34 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 16), y + 0.30 * math.sin(phi),
                       top - 0.02 + 0.12 * math.sin(phi)) for k in range(16)])
    loft("DorsalGunDome", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    cylinder_between("DorsalGunBarrel", (0.0, y - 0.02, top + 0.14),
                     (0.0, y - 0.78, top + 0.08), 0.030, exterior, mats["dark"],
                     vertices=8)

    # Bola gondola: a narrow glazed nacelle under the belly, with the rear
    # MG 81Z position. The belly line follows the side mask's lower bulge.
    grings = []
    for st in stations(GONDOLA_S[0], GONDOLA_S[1], 0.24):
        y = _y(st)
        f = (st - GONDOLA_S[0]) / (GONDOLA_S[1] - GONDOLA_S[0])
        width = 0.46 * math.sin(math.pi * min(1.0, 0.12 + 0.88 * f)) ** 0.45 + 0.05
        top = FUSELAGE_BOTTOM(y) + 0.16
        low = min(top - 0.10, _z(-2.00 + 0.50 * f))
        grings.append(superellipse_ring(y, width, top, low, 18, 2.3))
    loft("BolaGondola", grings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=36.0)
    # Glazed front and rear gun window.
    gy = _y(GONDOLA_S[0] + 0.38)
    box("BolaGlass", (0.0, gy + 0.02, _z(-1.50)), (0.42, 0.03, 0.24),
        exterior, glass).rotation_euler = (math.radians(38.0), 0.0, 0.0)
    ry = _y(GONDOLA_S[1] - 0.30)
    cylinder_between("BolaGunBarrel", (0.0, ry, _z(-1.55)),
                     (0.0, ry - 0.62, _z(-1.62)), 0.022, exterior, mats["dark"],
                     vertices=8)

    # Offset nose MG FF/M barrel (starboard of the centre line).
    cylinder_between("NoseGunBarrel", (0.22, _y(0.55), _z(-0.38)),
                     (0.22, _y(0.02), _z(-0.42)), 0.035, exterior, mats["dark"],
                     vertices=10)

    # Waist MG 81Z barrels in the side windows.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        wy = _y(9.80)
        width, top, bottom, mid = fuselage_station_at(wy)
        cylinder_between(f"WaistGun{suffix}", (side * width, wy, mid + 0.10),
                         (side * (width + 0.55), wy - 0.55, mid + 0.04), 0.020,
                         exterior, mats["dark"], vertices=8)


def superellipse_ring(y, half_width, z_top, z_bottom, count, exponent):
    z_mid = 0.5 * (z_top + z_bottom)
    up = z_top - z_mid
    lo = z_mid - z_bottom
    p = 2.0 / exponent
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        c, s = math.cos(a), math.sin(a)
        pts.append((half_width * math.copysign(abs(c) ** p, c), y,
                    z_mid + (up if s >= 0 else lo) * math.copysign(abs(s) ** p, s)))
    return pts


def build_wing_root_fairings(exterior, mat):
    """Streamlined wheel/wing-root fairing under each inboard nacelle."""
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * 2.85
        rings = []
        for st, width, top, low in (
                (3.20, 0.18, -0.95, -1.30), (3.55, 0.42, -0.72, -1.22),
                (4.20, 0.62, -0.55, -1.18), (5.00, 0.66, -0.52, -1.12),
                (6.00, 0.60, -0.58, -1.10), (6.90, 0.44, -0.70, -1.10),
                (7.70, 0.26, -0.86, -1.05), (8.30, 0.10, -0.98, -1.00)):
            rings.append(superellipse_ring(_y(st), width, top, low, 18, 2.2))
        obj = loft(f"WingRootFairing{suffix}", rings, exterior, mat,
                   cap_start=True, cap_end=True, split_angle_deg=40.0)
        obj.location.x = x


def build_gear(exterior, metal, tyre):
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * MAIN_GEAR_X
        wy = _y(MAIN_WHEEL_S)
        top = (x, wy + 0.35, -1.05)
        pivot = empty(f"GearMain{suffix}", top, exterior)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top, (x, wy, MAIN_AXLE_Z),
                             0.085, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (x - 0.28, wy, MAIN_AXLE_Z),
                             (x + 0.28, wy, MAIN_AXLE_Z), 0.050, exterior, metal,
                             vertices=10),
            cylinder(f"GearWheel{suffix}", (x, wy, MAIN_AXLE_Z), MAIN_WHEEL_RADIUS,
                     0.34, exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=28),
            cylinder(f"GearHub{suffix}", (x, wy, MAIN_AXLE_Z), 0.26, 0.35,
                     exterior, metal, axis=(1.0, 0.0, 0.0), vertices=18),
        ]
        for part in parts:
            parent_keep(part, pivot)

    ty = _y(TAIL_WHEEL_S)
    ttop = (0.0, ty + 0.35, -0.62)
    tail = empty("GearTail", ttop, exterior)
    parts = [
        cylinder_between("GearTailLeg", ttop, (0.0, ty, TAIL_AXLE_Z), 0.045,
                         exterior, metal),
        cylinder_between("GearTailAxle", (-0.14, ty, TAIL_AXLE_Z),
                         (0.14, ty, TAIL_AXLE_Z), 0.032, exterior, metal,
                         vertices=10),
        cylinder("GearTailWheel", (0.0, ty, TAIL_AXLE_Z), TAIL_WHEEL_RADIUS, 0.18,
                 exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=22),
        cylinder("GearTailHub", (0.0, ty, TAIL_AXLE_Z), 0.14, 0.19,
                 exterior, metal, axis=(1.0, 0.0, 0.0), vertices=16),
    ]
    for part in parts:
        parent_keep(part, tail)


def build_details(exterior, mats):
    dark, metal = mats["dark"], mats["metal"]
    # Antenna mast on the rear canopy.
    my = _y(8.40)
    width, top, bottom, mid = fuselage_station_at(my)
    cylinder_between("AntennaMast", (0.0, my, top - 0.02),
                     (0.0, my - 0.08, top + 0.85), 0.014, exterior, dark,
                     vertices=8)
    # Pitot on the port wing leading edge.
    px = -8.2
    _, _, le, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("Pitot", (px, le - 0.04, pz),
                     (px, le + 0.55, pz), 0.016, exterior, metal, vertices=8)
    # Main gear doors/fairings under the wing roots.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"GearDoor{suffix}", (side * MAIN_GEAR_X, _y(4.6), -1.30),
            (0.55, 1.05, 0.05), exterior, mats["airframe"]).rotation_euler = (
                0.0, math.radians(side * -8.0), 0.0)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for st in (1.2, 2.2, 3.2, 4.4, 5.6, 6.8, 8.0, 9.2, 10.4, 11.6, 12.8, 14.0,
               15.2):
        y = _y(st)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 28.0) for i in range(28)]
        tube_from_points(f"PanelFrame{st:.1f}", points, 0.010, exterior, line,
                         resolution=0)
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5,
                  math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
        points = [fuselage_surface_point(_y(st), angle)
                  for st in stations(2.0, FUSELAGE_END_S - 0.1, 0.35)]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.008, exterior,
                         line, resolution=0)
    for t in (-0.95, -0.80, -0.65, -0.50, -0.35, -0.20, 0.20, 0.35, 0.50, 0.65,
              0.80, 0.95):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.008, exterior,
                             line, resolution=0)


def fuselage_surface_point(y, angle):
    width, top, bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.2 if sn >= 0.0 else 2.4
    p = 2.0 / n
    radius = (top - mid) if sn >= 0.0 else (mid - bottom)
    x = width * math.copysign(abs(c) ** p, c)
    z = mid + radius * math.copysign(abs(sn) ** p, sn)
    return x, y, z


def tag_side_paint(objects):
    for obj in objects:
        if obj.type != "MESH":
            continue
        attr = obj.data.color_attributes.new(name="paint_side", type="FLOAT_COLOR",
                                             domain="CORNER")
        value = 1.0 if obj.name in ("Fuselage", "Fin", "Rudder") else 0.0
        for item in attr.data:
            item.color = (value, value, value, 1.0)


def consolidate(exterior):
    protected = set()
    roots = ["PropellerL", "PropellerR", "AileronL", "AileronR", "FlapL", "FlapR",
             "ElevatorL", "ElevatorR", "Rudder", "GearMainL", "GearMainR",
             "GearTail"]
    for name in roots:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            protected.update(id(part) for part in descendants(obj))
    static = [obj for obj in collection_objects(exterior)
              if obj.type == "MESH" and id(obj) not in protected]
    join_meshes("ExteriorStatic", static, exterior)


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "he111-h16", "model")
    source_dir = os.path.join(root, "art", "aircraft", "he111-h16")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "he111-h16_paint_albedo.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))

    if not os.path.exists(paint_path):
        placeholder = bpy.data.images.new("he111-h16_paint_placeholder", 8, 8)
        placeholder.pixels = [0.16, 0.17, 0.14, 1.0] * 64
        placeholder.filepath_raw = paint_path
        placeholder.file_format = "PNG"
        placeholder.save()

    mats = {
        "airframe": image_material(
            "airframe", paint_path,
            os.path.join(texture_dir, "he111-h16_camo_normal.png"),
            roughness=0.64, metallic=0.03, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "he111-h16_camo_orm.png")),
        "metal": material("metal", (0.42, 0.44, 0.43), 0.34, 0.70),
        "dark": material("dark", (0.035, 0.038, 0.035), 0.84, 0.08),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "glass": material("glass", (0.045, 0.060, 0.070), 0.42, 0.0, alpha=0.80,
                          double_sided=True),
        "panel_line": material("panel_line", (0.035, 0.035, 0.030), 0.72, 0.05),
        "frame": material("frame", (0.08, 0.085, 0.080), 0.55, 0.20),
        "spinner": material("spinner", (0.055, 0.060, 0.050), 0.50, 0.15),
    }

    build_fuselage(exterior, mats["airframe"])
    if os.environ.get("HE111_DEBUG"):
        o = bpy.data.objects["Fuselage"]
        vs = [v.co for v in o.data.vertices]
        print("FUS MAXZ", max(v.z for v in vs), "AT", max(vs, key=lambda v: v.z).y)
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.95, -0.58, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.58, 0.95, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.55, -0.10, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.10, 0.55, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_nacelles(exterior, mats)
    build_wing_root_fairings(exterior, mats["airframe"])
    build_gear(exterior, mats["metal"], mats["tyre"])
    build_glazing(exterior, mats)
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(3.4), 1.1), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    if os.environ.get("HE111_BOUNDS"):
        import mathutils
        for name in ("Fuselage", "Wing", "NacelleL", "NacelleR", "Tailplane",
                     "Fin", "Rudder", "BolaGondola", "DorsalGunDome",
                     "GearMainL", "GearMainR", "GearTail"):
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
                          os.path.join(texture_dir, "he111-h16_camo_normal.png"),
                          size=2048, cage_extrusion=0.015, max_ray_distance=0.03)
        ao_path = os.path.join(texture_dir, "he111-h16_camo_ao.png")
        bake_atlas_ao(painted, ao_path)
        attach_occlusion(mats["airframe"], ao_path)
        bake_paint(painted, "he111-h16", paint_path, size=4096)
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
    scene["aircraft_id"] = "he111-h16"
    scene["display_name"] = "Heinkel He 111 H-16"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    scene["model_variant"] = "He 111 H-16, two Jumo 211F-2, Bugkanzel, Bola gondola"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "he111-h16.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = os.path.join(model_dir, "he111-h16_lod0.glb")
    export_glb(glb_path, collection_objects(exterior))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
