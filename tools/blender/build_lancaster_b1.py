"""Build the Avro Lancaster B.I (tier B heavy bomber).

Run:

    blender --background --threads 6 --python tools/blender/build_lancaster_b1.py

Outputs:

    game/assets/aircraft/lancaster-b1/model/lancaster-b1_lod0.glb
    art/aircraft/lancaster-b1/lancaster-b1.blend

Shape sources: the public-domain US War Department FM 30-30 (April 1943) sheet
233 three-view for the airframe masks; the public-domain "The Aeroplane"
cut-away (Ministry of Aircraft Production, c. 1943) for the internal layout and
the 1944 fit. Paint is data in `art/aircraft/lancaster-b1/scheme.json`
(Lancaster B.I R5868 "S-Sugar", PO-S, 467 Sqn RAAF, June 1944, Dark Earth/Dark
Green over Night).

Shape check: `tools/blueprint_score.py --aircraft lancaster-b1`. For fast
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

SPAN = 31.09
SPAN_HALF = SPAN / 2.0
LENGTH = 21.18

# Tier B has no cockpit camera. The FM 30-30 plan gives a root chord of 4.86 m
# and a tip chord of 2.39 m; the mean aerodynamic chord is 3.765 m with its
# leading edge 6.06 m aft of the nose tip. Stated CoG at 30 % MAC (no published
# datum found; the gear/stance/takeoff tests validate the frame):
# s_CoG = 6.06 + 0.30 * 3.765 = 7.19 m.
MAC_LE_S = 6.06
MAC_M = 3.765
COG_PERCENT_MAC = 0.30
COG_S = MAC_LE_S + COG_PERCENT_MAC * MAC_M
SPINNER_TIP_Y = COG_S
THRUST_Z = 0.0
# The mask's side view is measured with its centre line at the drawing z=0;
# +1.15 m puts the engine thrust line on the model z=0.
SIDE_DZ = 1.15


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    return rel + SIDE_DZ


# Stations (metres aft of the nose tip) measured on the FM 30-30 card.
NOSE_TIP_S = 0.0
WINDSCREEN_S = (2.3, 2.9)
CANOPY_REAR_S = 6.0
ASTRODOME_S = 6.3
DORSAL_TURRET_S = 13.5
FIN_LE_S = 17.62
RUDDER_HINGE_S = 18.55
FUSELAGE_END_S = 21.15
TAIL_TURRET_S = 20.75

# Fuselage curves from the side mask (profiles.json, 0.25 m stations). The
# canopy roof, the dorsal turret and the fin are the drawn silhouette; the
# turret and fin are built as their own objects, so those bands are windowed
# with hand anchors taken from the drawing.
FUSELAGE_TOP = Curve(
    [],
    windows=[(_y(12.85), _y(14.35)), (_y(17.55), _y(19.45))],
    anchors=[(_y(0.00), _z(-1.76)), (_y(0.30), _z(-1.30)),
             (_y(0.60), _z(-0.30)), (_y(1.00), _z(-0.03)),
             (_y(1.50), _z(-0.07)), (_y(2.00), _z(0.03)),
             (_y(2.40), _z(0.72)), (_y(2.80), _z(0.90)),
             (_y(3.20), _z(0.87)), (_y(3.60), _z(0.90)),
             (_y(4.00), _z(0.90)), (_y(4.50), _z(0.85)),
             (_y(5.00), _z(0.80)), (_y(5.50), _z(0.76)),
             (_y(6.00), _z(0.36)), (_y(6.50), _z(0.34)),
             (_y(8.00), _z(0.34)), (_y(9.00), _z(0.20)),
             (_y(10.00), _z(0.32)), (_y(11.00), _z(0.34)),
             (_y(12.00), _z(0.34)), (_y(12.80), _z(0.39)),
             (_y(12.90), _z(0.39)), (_y(14.30), _z(0.58)),
             (_y(15.00), _z(0.44)), (_y(16.00), _z(0.24)),
             (_y(17.00), _z(0.20)), (_y(17.55), _z(0.14)),
             (_y(17.60), _z(0.10)), (_y(18.00), _z(0.00)),
             (_y(19.00), _z(-0.04)), (_y(19.45), _z(-0.05)),
             (_y(19.60), _z(-0.06)), (_y(20.00), _z(-0.02)),
             (_y(20.50), _z(0.03)), (_y(20.90), _z(-0.28)),
             (_y(21.00), _z(-1.18)), (_y(FUSELAGE_END_S), _z(-1.30))])
FUSELAGE_BOTTOM = Curve(
    [],
    windows=[],
    anchors=[(_y(0.00), _z(-1.76)), (_y(0.20), _z(-2.42)),
             (_y(0.50), _z(-2.58)), (_y(1.00), _z(-2.60)),
             (_y(4.00), _z(-2.60)), (_y(8.00), _z(-2.60)),
             (_y(12.00), _z(-2.60)), (_y(16.00), _z(-2.55)),
             (_y(17.50), _z(-2.42)), (_y(18.50), _z(-2.28)),
             (_y(19.50), _z(-2.20)), (_y(20.00), _z(-2.16)),
             (_y(20.50), _z(-2.10)), (_y(21.00), _z(-1.92)),
             (_y(FUSELAGE_END_S), _z(-1.84))])
FUSELAGE_HALF_WIDTH = Curve(
    [],
    windows=[(_y(3.0), _y(10.9)), (_y(17.2), _y(19.8))],
    anchors=[(_y(0.00), 0.06), (_y(0.50), 0.57), (_y(1.00), 0.73),
             (_y(1.50), 0.85), (_y(2.00), 0.88), (_y(2.50), 0.90),
             (_y(3.00), 0.90), (_y(10.90), 0.90), (_y(12.00), 0.91),
             (_y(13.00), 0.91), (_y(14.00), 0.88), (_y(15.00), 0.81),
             (_y(16.00), 0.77), (_y(17.00), 0.70), (_y(17.20), 0.69),
             (_y(19.80), 0.53), (_y(20.50), 0.49), (_y(21.00), 0.28),
             (_y(FUSELAGE_END_S), 0.10)])

FUSELAGE_SEGMENTS = 32

# Wing planform straight from the plan mask: LE 5.38 m at the root, swept
# 0.111 m/m; TE 10.24 m, swept forward 0.071 m/m; rounded tip at 15.545 m.
WING_ROOT_X = 0.0
WING_STATIONS_S = [
    (0.00, 5.40, 10.22),
    (1.50, 5.40, 10.22),
    (2.50, 5.40, 10.22),
    (4.20, 5.42, 10.20),
    (5.50, 5.59, 10.09),
    (6.50, 5.71, 10.01),
    (8.50, 6.01, 9.82),
    (9.50, 6.15, 9.73),
    (10.50, 6.33, 9.58),
    (11.50, 6.44, 9.52),
    (12.50, 6.61, 9.45),
    (13.50, 6.74, 9.36),
    (14.60, 6.90, 9.26),
    (15.00, 7.05, 9.10),
    (15.30, 7.30, 8.80),
    (15.50, 7.75, 8.20),
]
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S],
                WING_ROOT_X, SPAN_HALF)
WING_ROOT_Z = -0.10
WING_BREAK_X = 4.2
WING_DIHEDRAL = math.radians(7.0)
WING_INCIDENCE = math.radians(4.0)
WING_ROOT_THICKNESS = 0.18
WING_TIP_THICKNESS = 0.12
WING_CAMBER = 0.02
WING_TIP_ROUND = 0.94

# Tailplane: 33 ft span, 8 ft 6.5 in root chord, straight taper.
TAIL_ROOT_X = 0.35
_TAIL_STATIONS = [
    (0.35, _y(17.30), _y(19.70)),
    (1.50, _y(17.34), _y(19.69)),
    (3.00, _y(17.42), _y(19.55)),
    (4.00, _y(17.48), _y(19.38)),
    (4.60, _y(17.52), _y(19.22)),
    (5.00, _y(17.58), _y(19.05)),
    (5.13, _y(17.66), _y(18.95)),
]
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z = -0.30
TAIL_DIHEDRAL = math.radians(0.0)
TAIL_THICKNESS = 0.10

# Four nacelles on the plan axes: inner pair +/-3.50 m, outer pair +/-7.65 m.
NACELLE_X = (3.50, 7.65)
NACELLE_Z = (-0.35, 0.07)
NACELLE_FRONT_S = (3.35, 4.25)
NACELLE_REAR_S = (9.60, 10.10)
NACELLE_RADIUS = (0.66, 0.63)
SPINNER_TIP_S = (3.05, 3.95)
PROP_S = (3.22, 4.12)
PROP_RADIUS = 3.96 / 2.0

# Taildragger: main wheels under the inboard nacelles at s 6.75, tail wheel
# under the rear fuselage. The contacts give a 4.4 deg three-point stance.
MAIN_WHEEL_S = 6.75
MAIN_WHEEL_RADIUS = 0.72
TAIL_WHEEL_S = 17.75
TAIL_WHEEL_RADIUS = 0.26
MAIN_CONTACT_Z = -2.54
TAIL_CONTACT_Z = -1.70
MAIN_LEG_X = 3.50
MAIN_AXLE_Z = MAIN_CONTACT_Z + MAIN_WHEEL_RADIUS
TAIL_AXLE_Z = TAIL_CONTACT_Z + TAIL_WHEEL_RADIUS


def fuselage_station_at(y):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.46 * (top - bottom)
    return width, top, bottom, mid


def section_ring(y, scale=1.0, count=FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(
        y, width * scale, mid + (top - mid) * scale,
        mid - (mid - bottom) * scale, count=count,
        breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
        n_upper=2.3, n_lower=2.6)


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
    twist = math.radians(-1.2) * (abs(t) ** 1.3)
    # Incidence 4 deg: the leading edge sits above the trailing edge.
    dz_inc = (0.5 - chord_fraction) * chord * math.tan(WING_INCIDENCE)
    return (x,
            le_y + dy * math.cos(twist) - (dz + dz_inc) * math.sin(twist),
            z_center + (dz + dz_inc) * math.cos(twist) + dy * math.sin(twist))


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 30)]
    half = sorted(set(half + [WING_BREAK_X / SPAN_HALF]))
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.2) * (abs(t) ** 1.3)
        section = []
        for cx, cz in airfoil_loop(WING_CAMBER, 0.4, wing_thickness(t), count=24):
            dz = cz * chord + (0.5 - cx) * chord * math.tan(WING_INCIDENCE)
            section.append((x,
                            le_y - cx * chord * math.cos(twist) - dz * math.sin(twist),
                            z_center + dz * math.cos(twist) - cx * chord * math.sin(twist)))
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

    build_fins(exterior, mat)


# Fin outline in the drawing frame: (drawing z, LE s, TE s), read off the side
# mask. The two fins sit at the tailplane tips.
_FIN_STATIONS = [
    (-1.30, 17.74, 19.05),
    (-1.00, 17.70, 19.07),
    (-0.50, 17.64, 19.14),
    (0.00, 17.60, 19.15),
    (0.50, 17.64, 19.14),
    (1.10, 17.70, 19.07),
    (1.55, 17.75, 19.02),
    (2.00, 17.84, 18.91),
    (2.30, 17.94, 18.80),
    (2.48, 18.08, 18.56),
    (2.58, 18.28, 18.46),
]
_FIN_WIDTHS = [
    (-1.30, 0.20), (-1.00, 0.20), (-0.50, 0.20), (0.00, 0.19),
    (0.50, 0.19), (1.10, 0.17), (1.55, 0.15), (2.00, 0.12),
    (2.30, 0.10), (2.48, 0.07), (2.58, 0.03),
]


def fin_thickness(z):
    for i in range(len(_FIN_WIDTHS) - 1):
        z0, t0 = _FIN_WIDTHS[i]
        z1, t1 = _FIN_WIDTHS[i + 1]
        if z0 <= z <= z1:
            f = (z - z0) / (z1 - z0)
            return t0 + (t1 - t0) * f
    return _FIN_WIDTHS[-1][1] if z >= _FIN_WIDTHS[-1][0] else _FIN_WIDTHS[0][1]


def build_fins(exterior, mat):
    hinge_s = RUDDER_HINGE_S
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * (TAIL_SPAN_HALF - 0.10)
        fin_rings = []
        for z_d, le_s, te_s in _FIN_STATIONS:
            z = _z(z_d)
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

        rudder_levels = [_z(-1.20) + (_z(2.50) - _z(-1.20)) * i / 8.0 for i in range(9)]
        pivot = (0.0, _y(hinge_s), _z(1.30))
        rudder_rings = []
        for z in rudder_levels:
            zd = z - SIDE_DZ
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
            pts = ([(x + naca_offset(0.0, 0.4, thickness, xc)[1] * chord + 0.006,
                     le_y - xc * chord, z) for xc in xs]
                   + [(x - naca_offset(0.0, 0.4, thickness, xc)[1] * chord - 0.006,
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


def nacelle_ring(x, st, radius, zc, count=28, flatten=0.94):
    y = _y(st)
    return [(x + radius * math.cos(2.0 * math.pi * i / count), y,
             zc + flatten * radius * math.sin(2.0 * math.pi * i / count))
            for i in range(count)]


def nacelle_centre_z(st, base):
    f = min(1.0, max(0.0, (st - 5.0) / (10.4 - 5.0)))
    f = f * f * (3.0 - 2.0 * f)
    return base + 0.14 * f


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
        for k, (x0, z0, front, rear, radius) in enumerate(zip(
                NACELLE_X, NACELLE_Z, NACELLE_FRONT_S, NACELLE_REAR_S,
                NACELLE_RADIUS)):
            label = f"{suffix}{k + 1}"
            x = side * x0
            profile = [
                (front, radius), (front + 0.35, radius),
                (front + 0.90, radius - 0.01), (5.10, radius - 0.03),
                (5.80, radius - 0.06), (6.60, radius - 0.10),
                (7.40, radius - 0.18), (8.30, radius - 0.28),
                (9.20, 0.12), (rear, 0.03),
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
                    radius - 0.42, radius - 0.16, 24, exterior, mats["dark"])

            # Two rows of six exhaust stubs on the outboard side.
            for kk in (-1.0,):
                for i in range(6):
                    st = front + 0.55 + 0.16 * i
                    angle = math.radians(-38.0)
                    r = radius - 0.04
                    base = (x + kk * r * math.cos(angle), _y(st),
                            nacelle_centre_z(st, z0) + r * math.sin(angle))
                    tip = (base[0] + kk * 0.09, base[1] - 0.12, base[2] - 0.04)
                    cylinder_between(f"Exhaust{label}{i}", base, tip, 0.028,
                                     exterior, mats["dark"], vertices=8)

            # Spinner and three-blade de Havilland propeller, 13 ft 0 in.
            spinner_s = SPINNER_TIP_S[k]
            rings = []
            for st, r in ((spinner_s, 0.02), (spinner_s + 0.07, 0.10),
                          (spinner_s + 0.15, 0.18), (spinner_s + 0.23, 0.25),
                          (spinner_s + 0.31, 0.29), (front, 0.31)):
                rings.append(nacelle_ring(x, st, r, z0, count=22))
            loft(f"Spinner{label}", rings, exterior, mats["spinner"],
                 cap_start=True, cap_end=True, split_angle_deg=45.0)

            prop_s = PROP_S[k]
            prop = empty(f"Propeller{label}", (x, _y(prop_s), z0), exterior)
            all_verts, all_faces = [], []
            for blade in range(3):
                angle = 2.0 * math.pi * blade / 3.0 + math.radians(18.0)
                ca, sa = math.cos(angle), math.sin(angle)
                ring_indices = []
                for r in [0.28, 0.55, 0.90, 1.28, 1.60, 1.92]:
                    chord = 0.30 + 0.22 * math.sin(math.pi * min(1.0, (r - 0.28) / 1.64))
                    pitch = math.radians(44.0 - 28.0 * (r - 0.28) / 1.64)
                    section = airfoil_loop(0.04, 0.4, 0.12, count=10)
                    start = len(all_verts)
                    for cx, cz in section:
                        z_local = (cx - 0.35) * chord
                        y_local = cz * chord
                        y_rot = y_local * math.cos(pitch) - z_local * math.sin(pitch)
                        z_rot = y_local * math.sin(pitch) + z_local * math.cos(pitch)
                        all_verts.append((x + r * ca - z_rot * sa, _y(prop_s) + y_rot,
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
            blades = mesh_object(f"PropellerBlades{label}", all_verts, all_faces,
                                 exterior, mats["dark"], smooth=True,
                                 split_angle_deg=35.0)
            parent_keep(blades, prop)


def build_gear(exterior, metal, tyre):
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * MAIN_LEG_X
        wy = _y(MAIN_WHEEL_S)
        top = (x, wy - 0.55, -0.98)
        pivot = empty(f"GearMain{suffix}", (x, wy - 0.55, -0.98), exterior)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top, (x, wy, MAIN_AXLE_Z),
                             0.090, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (x - 0.30, wy, MAIN_AXLE_Z),
                             (x + 0.30, wy, MAIN_AXLE_Z), 0.055, exterior, metal,
                             vertices=10),
            cylinder(f"GearWheel{suffix}", (x, wy, MAIN_AXLE_Z), MAIN_WHEEL_RADIUS,
                     0.34, exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=28),
            cylinder(f"GearHub{suffix}", (x, wy, MAIN_AXLE_Z), 0.27, 0.35,
                     exterior, metal, axis=(1.0, 0.0, 0.0), vertices=18),
        ]
        for part in parts:
            parent_keep(part, pivot)

    ny = _y(TAIL_WHEEL_S)
    ntop = (0.0, ny - 0.40, -1.28)
    tail = empty("GearTail", (0.0, ny - 0.40, -1.28), exterior)
    parts = [
        cylinder_between("GearTailLeg", ntop, (0.0, ny, TAIL_AXLE_Z), 0.048,
                         exterior, metal),
        cylinder_between("GearTailAxle", (-0.16, ny, TAIL_AXLE_Z),
                         (0.16, ny, TAIL_AXLE_Z), 0.035, exterior, metal, vertices=10),
        cylinder("GearTailWheel", (0.0, ny, TAIL_AXLE_Z), TAIL_WHEEL_RADIUS, 0.20,
                 exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=22),
        cylinder("GearTailHub", (0.0, ny, TAIL_AXLE_Z), 0.15, 0.21,
                 exterior, metal, axis=(1.0, 0.0, 0.0), vertices=16),
    ]
    for part in parts:
        parent_keep(part, tail)


def upper_surface_z(y, x, offset=0.0):
    width, top, bottom, mid = fuselage_station_at(y)
    c = min(1.0, abs(x) / max(width, 1e-6))
    return mid + (top - mid) * (max(0.0, 1.0 - c ** 2.3) ** (1.0 / 2.3)) + offset


def fuselage_side_x(y, z, side, offset=0.008):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = 2.3, max(1e-6, z_top - mid)
    else:
        n, radius = 2.6, max(1e-6, mid - z_bottom)
    t = min(1.0, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t ** n) ** (1.0 / n))
    return side * (x + offset)


def fuselage_surface_point(y, angle, offset=1.003):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.3 if sn >= 0.0 else 2.6
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(sn) ** power, sn)
    return x, y, z


def build_glazing(exterior, glass, frame, dark):
    # Bomb aimer's blister under the nose: a glazed half-ellipsoid, 1.1 m long.
    rings = []
    for i in range(7):
        phi = 0.5 * math.pi * i / 6.0
        st = 0.15 + 1.30 * (i / 6.0)
        y = _y(st)
        width, top, bottom, mid = fuselage_station_at(y)
        r = 0.40 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 18), y,
                       bottom + 0.05 - 0.10 * math.sin(phi)) for k in range(18)])
    loft("BombAimerBlister", rings, exterior, glass, cap_start=True, cap_end=True,
         split_angle_deg=50.0)

    # Stepped windscreen and canopy.
    s_low, s_high = WINDSCREEN_S
    y_low, y_high = _y(s_low), _y(s_high)
    width_low, top_low, _, _ = fuselage_station_at(y_low)
    width_high, top_high, _, _ = fuselage_station_at(y_high)
    low_w = min(0.64, width_low * 0.78)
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
        cylinder_between(f"WindscreenPost{label}", a, b, 0.020, exterior, frame,
                         vertices=6)
    for name, pts in (("WindscreenSill", low), ("WindscreenHeader", high)):
        tube_from_points(name, [(x, y, upper_surface_z(y, x, 0.006)) for x, y in pts],
                         0.016, exterior, frame, resolution=0)
    # Canopy roof over the cockpit, following the fuselage top.
    sts = stations(s_high, CANOPY_REAR_S, 0.22)
    rings = []
    for st in sts:
        y = _y(st)
        width, top, _, _ = fuselage_station_at(y)
        ctop = top + 0.14 * math.sin(math.pi * (st - s_high) / max(CANOPY_REAR_S - s_high, 1e-6))
        rings.append([(width * 0.78 * math.cos(math.pi * i / 10),
                       y, top + (ctop - top) * math.sin(math.pi * i / 10))
                      for i in range(11)])
    loft("CanopyGlass", rings, exterior, glass, cap_start=False, cap_end=False,
         split_angle_deg=55.0)
    for st in (s_high + 0.30, s_high + 0.85, CANOPY_REAR_S - 0.12):
        y = _y(st)
        width, top, _, _ = fuselage_station_at(y)
        ctop = top + 0.14
        pts = [(width * 0.80 * math.cos(math.pi * i / 10), y,
                top + (ctop - top) * math.sin(math.pi * i / 10)) for i in range(11)]
        tube_from_points(f"CanopyBow{st:.2f}", pts, 0.016, exterior, frame, resolution=0)


def build_turrets(exterior, mats):
    dark, frame = mats["dark"], mats["frame"]
    # FN5 nose turret: a shallow dome on the upper nose with two Brownings.
    y = _y(1.30)
    width, top, bottom, mid = fuselage_station_at(y)
    rings = []
    for i in range(6):
        phi = 0.5 * math.pi * i / 5.0
        r = 0.40 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 18), y + 0.42 * math.sin(phi),
                       top - 0.10 + 0.30 * math.sin(phi)) for k in range(18)])
    loft("NoseTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side in (-1.0, 1.0):
        cylinder_between(f"NoseGun{side:+.0f}",
                         (side * 0.08, y - 0.10, top - 0.02),
                         (side * 0.10, y + 0.85, top - 0.10), 0.022, exterior, dark,
                         vertices=8)

    # FN50 mid-upper turret on the centreline.
    y = _y(DORSAL_TURRET_S)
    width, top, _, _ = fuselage_station_at(y)
    rings = []
    for i in range(7):
        phi = 0.5 * math.pi * i / 6.0
        r = 0.58 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 20), y + 0.56 * math.sin(phi),
                       top - 0.04 + 0.95 * math.sin(phi)) for k in range(20)])
    loft("DorsalTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side in (-1.0, 1.0):
        cylinder_between(f"DorsalGun{side:+.0f}",
                         (side * 0.09, y + 0.08, top + 0.48),
                         (side * 0.11, y - 0.80, top + 0.38), 0.024, exterior, dark,
                         vertices=8)

    # FN20 tail turret in the tail cone, four Brownings.
    y = _y(TAIL_TURRET_S)
    width, top, bottom, mid = fuselage_station_at(y)
    zc = 0.5 * (top + bottom) - 0.12
    rings = []
    for st, r in ((TAIL_TURRET_S - 0.42, 0.30), (TAIL_TURRET_S - 0.20, 0.46),
                  (TAIL_TURRET_S, 0.50), (TAIL_TURRET_S + 0.18, 0.46),
                  (TAIL_TURRET_S + 0.34, 0.30)):
        rings.append([(r * math.cos(2 * math.pi * k / 18), _y(st),
                       zc + 0.92 * r * math.sin(2 * math.pi * k / 18)) for k in range(18)])
    loft("TailTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    for side_x in (-0.16, -0.05, 0.05, 0.16):
        cylinder_between(f"TailGun{side_x:+.2f}",
                         (side_x, y - 0.28, zc + 0.02),
                         (side_x * 1.2, y - 0.40, zc - 0.02), 0.021, exterior, dark,
                         vertices=8)


def build_details(exterior, mats):
    dark, metal = mats["dark"], mats["metal"]
    # Astrodome behind the cockpit.
    ay = _y(ASTRODOME_S)
    width, top, _, _ = fuselage_station_at(ay)
    rings = []
    for i in range(5):
        phi = 0.5 * math.pi * i / 4.0
        r = 0.18 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 14), ay + 0.20 * math.sin(phi),
                       top + 0.02 + 0.10 * math.sin(phi)) for k in range(14)])
    loft("Astrodome", rings, exterior, mats["glass"], cap_start=True, cap_end=True,
         split_angle_deg=55.0)
    # Antenna mast and wire anchor.
    my = _y(6.8)
    width, top, _, _ = fuselage_station_at(my)
    cylinder_between("AntennaMast", (0.0, my, top - 0.02),
                     (0.0, my - 0.10, top + 0.38), 0.014, exterior, dark,
                     vertices=8)
    # Pitot on the port side of the nose.
    py = _y(1.9)
    width, top, bottom, mid = fuselage_station_at(py)
    cylinder_between("Pitot", (-width - 0.01, py, mid - 0.18),
                     (-width - 0.30, py, mid - 0.20), 0.013, exterior, metal,
                     vertices=8)
    # Bomb-bay doors: a shallow fairing along the belly.
    for label, st0, st1 in (("Fwd", 4.2, 7.6), ("Aft", 7.6, 11.6)):
        pts = []
        for st in stations(st0, st1, 0.5):
            y = _y(st)
            width, top, bottom, mid = fuselage_station_at(y)
            pts.append([(width * 0.55 * math.cos(math.pi * i / 8), y,
                         bottom - 0.01 + 0.03 * math.sin(math.pi * i / 8))
                        for i in range(9)])
        loft(f"BombBay{label}", pts, exterior, mats["airframe"], cap_start=True,
             cap_end=True, split_angle_deg=45.0)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for st in (2.4, 3.4, 4.4, 5.6, 6.8, 8.0, 9.2, 10.4, 11.6, 12.8, 14.0,
               15.2, 16.4, 17.6, 18.8, 20.0):
        y = _y(st)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 28.0) for i in range(28)]
        tube_from_points(f"PanelFrame{st:.1f}", points, 0.011, exterior, line, resolution=0)
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5,
                  math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
        points = [fuselage_surface_point(_y(st), angle)
                  for st in stations(2.0, FUSELAGE_END_S - 0.1, 0.35)]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.009, exterior, line,
                         resolution=0)
    for t in (-0.95, -0.80, -0.65, -0.50, -0.35, -0.20, 0.20, 0.35, 0.50, 0.65, 0.80, 0.95):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.009, exterior, line,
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
    for name in ("Fuselage", "FinL", "FinR", "RudderL", "RudderR"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            set_side_paint(obj, 1.0)


def consolidate(exterior):
    protected = set()
    roots = ["PropellerL1", "PropellerL2", "PropellerR1", "PropellerR2",
             "AileronL", "AileronR", "FlapL", "FlapR",
             "ElevatorL", "ElevatorR", "RudderL", "RudderR",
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
    model_dir = os.path.join(root, "game", "assets", "aircraft", "lancaster-b1", "model")
    source_dir = os.path.join(root, "art", "aircraft", "lancaster-b1")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "lancaster-b1_paint_albedo.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))

    if not os.path.exists(paint_path):
        placeholder = bpy.data.images.new("lancaster-b1_paint_placeholder", 8, 8)
        placeholder.pixels = [0.16, 0.17, 0.14, 1.0] * 64
        placeholder.filepath_raw = paint_path
        placeholder.file_format = "PNG"
        placeholder.save()

    mats = {
        "airframe": image_material(
            "airframe", paint_path,
            os.path.join(texture_dir, "lancaster-b1_camo_normal.png"),
            roughness=0.64, metallic=0.03, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "lancaster-b1_camo_orm.png")),
        "metal": material("metal", (0.42, 0.44, 0.43), 0.34, 0.70),
        "dark": material("dark", (0.035, 0.038, 0.035), 0.84, 0.08),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "glass": material("glass", (0.035, 0.045, 0.055), 0.55, 0.0, alpha=0.88,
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
    empty("Rudder", (0.0, _y(RUDDER_HINGE_S), _z(1.30)), exterior)
    build_tail(exterior, mats["airframe"])
    build_nacelles(exterior, mats)
    build_gear(exterior, mats["metal"], mats["tyre"])
    build_glazing(exterior, mats["glass"], mats["frame"], mats["dark"])
    build_turrets(exterior, mats)
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(4.8), 1.2), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    if os.environ.get("LANCASTER_BOUNDS"):
        import mathutils
        for name in ("Fuselage", "Wing", "NacelleL1", "NacelleL2", "NacelleR1",
                     "NacelleR2", "Tailplane", "FinL", "FinR", "RudderL", "RudderR",
                     "NoseTurret", "DorsalTurret", "TailTurret", "GearMainL",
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
                          os.path.join(texture_dir, "lancaster-b1_camo_normal.png"),
                          size=2048, cage_extrusion=0.015, max_ray_distance=0.03)
        ao_path = os.path.join(texture_dir, "lancaster-b1_camo_ao.png")
        bake_atlas_ao(painted, ao_path)
        attach_occlusion(mats["airframe"], ao_path)
        bake_paint(painted, "lancaster-b1", paint_path, size=4096)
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
    scene["aircraft_id"] = "lancaster-b1"
    scene["display_name"] = "Avro Lancaster B.I"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    scene["model_variant"] = "Lancaster B.I, four Merlin XX/22/24, FN5/FN50/FN20 turrets"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "lancaster-b1.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = os.path.join(model_dir, "lancaster-b1_lod0.glb")
    export_glb(glb_path, collection_objects(exterior))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
