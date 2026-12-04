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
WINDSCREEN_S = (1.55, 2.55)
CANOPY_REAR_S = 3.30
DORSAL_GUN_S = 6.10
FIN_LE_S = 15.55
RUDDER_HINGE_S = 17.45
FUSELAGE_END_S = 18.88
TAIL_POINT_Z = 0.18

# The whole fuselage outside the drawing's own outline is windowed and lofted
# through hand anchors read off the side/plan masks at 0.5-1.0 m: the raw
# mask carries the antenna masts, the fixed gear, the wing-root fairing and
# the fin, which are separate parts. Published fuselage section 2.80 m high x
# 1.70 m wide (cabin); the drawn external skin is 1.80-1.86 m wide, so the
# half-width is capped at 0.90 m (1.80 m) and the drawing's 0.93 m is recorded.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(-0.10), _y(FUSELAGE_END_S + 0.2))],
    anchors=[(_y(0.00), _z(0.02)), (_y(0.50), _z(0.36)),
             (_y(1.00), _z(0.645)), (_y(1.50), _z(0.78)),
             (_y(2.00), _z(0.865)), (_y(2.55), _z(1.10)),
             (_y(3.00), _z(1.365)), (_y(3.50), _z(1.43)),
             (_y(4.00), _z(1.445)), (_y(5.00), _z(1.425)),
             (_y(6.00), _z(1.415)), (_y(7.00), _z(1.375)),
             (_y(8.00), _z(1.335)), (_y(9.00), _z(1.285)),
             (_y(10.00), _z(1.235)), (_y(11.00), _z(1.20)),
             (_y(12.00), _z(1.135)), (_y(13.00), _z(1.095)),
             (_y(14.00), _z(1.055)), (_y(15.00), _z(1.015)),
             (_y(15.55), _z(0.86)), (_y(16.50), _z(0.60)),
             (_y(17.50), _z(0.42)), (_y(18.30), _z(0.30)),
             (_y(FUSELAGE_END_S), TAIL_POINT_Z)],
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

FUSELAGE_SEGMENTS = 36

# Wing: drawn planform between s 3.17-8.95 at the root and s 5.39-7.02 at the
# tip. The nacelle fronts merge with the wing run in the plan at x 3.2-4.8 m,
# so that band is interpolated between the clean stations (playbook lesson 19).
WING_ROOT_X = 1.70
WING_TIP_X = 14.35
_WING_RAW = BP.planform(y_min=_y(9.6), y_max=_y(2.7), x_min=WING_ROOT_X)
_WING_NAMES = None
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
WING_ROOT_THICKNESS = 0.16
WING_TIP_THICKNESS = 0.11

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
# the plan's +/-3.95 m axes, 0.55 m below the thrust line. Two-blade 2.90 m
# fixed-pitch props (period 2.90 m, 2-blade). Cowl front s 1.95 m.
NACELLE_X = 3.95
NACELLE_Z = -0.66
NACELLE_FRONT_S = 2.10
NACELLE_REAR_S = 5.30
NACELLE_RADIUS = 0.58
SPINNER_TIP_S = 1.85
PROP_S = 1.95
PROP_RADIUS = 2.90 / 2.0

CENTRE_COWL_FRONT_S = 0.02
CENTRE_COWL_REAR_S = 1.85
CENTRE_COWL_RADIUS = 0.64
CENTRE_SPINNER_TIP_S = 0.00
CENTRE_PROP_S = 0.02

# Fixed unspatted gear: published main-gear track 4.00 m, wheelbase 13.45 m,
# 1100 x 375 mm tyres. The drawn main wheel centre is s 4.45 m with its bottom
# at z -2.955 (drawing) = -2.505 model, so the contact is 2.505 m below the
# origin. The tailwheel is at s 17.70, bottom z -0.415 drawing = +0.035 model.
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


def section_ring(y, scale=1.0, count=FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(
        y, width * scale, mid + (top - mid) * scale,
        mid - (mid - bottom) * scale, count=count,
        breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
        n_upper=2.6, n_lower=2.9)


def stations(s0, s1, step):
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


def build_fuselage(exterior, mat):
    rings = [section_ring(_y(st)) for st in stations(0.02, FUSELAGE_END_S, 0.20)]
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
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 36)]
    half = sorted(set(half + [WING_BREAK_X / SPAN_HALF]))
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.0) * (abs(t) ** 1.4)
        section = []
        for cx, cz in airfoil_loop(0.02, 0.4, wing_thickness(t), count=26):
            dz = cz * chord + (0.5 - cx) * chord * math.tan(WING_INCIDENCE)
            section.append((x,
                            le_y - cx * chord * math.cos(twist) - dz * math.sin(twist),
                            z_center + dz * math.cos(twist) - cx * chord * math.sin(twist)))
        rings.append(section)
    loft("Wing", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)


def build_double_wing(name, t0, t1, exterior, mat, chord0=0.70, chord1=1.0,
                      drop=0.045):
    """A Junkers double-wing surface below the trailing edge."""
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
        eps = 0.010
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
                             z_min=root_z, radius=2)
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


def build_propeller(name, x, z, prop_s, tip_s, radius, exterior, mats, spin=True):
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
        for st, rr in ((tip_s, 0.02), (tip_s + 0.10, 0.12), (tip_s + 0.22, 0.22),
                       (tip_s + 0.34, 0.30), (tip_s + 0.46, 0.33)):
            rings.append(nacelle_ring(x, st, rr, z, count=20))
        loft(f"{name}Spinner", rings, exterior, mats["spinner"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)


def build_engines(exterior, mats):
    # Centre engine cowl and prop.
    x = 0.0
    profile = [
        (CENTRE_COWL_FRONT_S, 0.08), (0.20, 0.24), (0.45, 0.36),
        (0.70, 0.50), (0.95, 0.60), (1.20, 0.64), (1.50, 0.62),
        (CENTRE_COWL_REAR_S, 0.48),
    ]
    rings = [nacelle_ring(x, st, r, THRUST_Z, flatten=0.98) for st, r in profile]
    loft("CentreCowl", rings, exterior, mats["airframe"], cap_start=False,
         cap_end=True, split_angle_deg=36.0)
    for k in (-1.0, 1.0):
        for i in range(6):
            st = 0.55 + 0.18 * i
            angle = math.radians(-36.0)
            r = 0.62
            base = (x + k * r * math.cos(angle), _y(st),
                    THRUST_Z + r * math.sin(angle))
            tip = (base[0] + k * 0.10, base[1] - 0.12, base[2] - 0.04)
            cylinder_between(f"CentreExhaust{k:+.0f}{i}", base, tip, 0.030,
                             exterior, mats["dark"], vertices=8)
    build_propeller("Propeller", x, THRUST_Z, CENTRE_PROP_S, CENTRE_SPINNER_TIP_S,
                    PROP_RADIUS, exterior, mats)

    # Wing engines.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        xx = side * NACELLE_X
        zc = NACELLE_Z
        profile = [
            (NACELLE_FRONT_S, 0.14), (NACELLE_FRONT_S + 0.15, 0.32),
            (NACELLE_FRONT_S + 0.35, 0.46), (NACELLE_FRONT_S + 0.55, 0.53),
            (3.10, 0.56), (3.45, 0.54), (3.80, 0.47), (4.20, 0.35),
            (4.70, 0.19), (NACELLE_REAR_S, 0.07),
        ]
        rings = [nacelle_ring(xx, st, r, nacelle_centre_z(st)) for st, r in profile]
        loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
             cap_start=False, cap_end=True, split_angle_deg=36.0)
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


def arch_points(y, width, top, base, count, exponent=2.3):
    power = 2.0 / exponent
    pts = []
    for i in range(count + 1):
        theta = math.pi * i / count
        c, sn = math.cos(theta), math.sin(theta)
        pts.append((width * math.copysign(abs(c) ** power, c), y,
                    base + (top - base) * abs(sn) ** power))
    return pts


def upper_surface_z(y, x, offset=0.0):
    width, top, bottom, mid = fuselage_station_at(y)
    c = min(1.0, abs(x) / max(width, 1e-6))
    return mid + (top - mid) * (max(0.0, 1.0 - c ** 2.6) ** (1.0 / 2.6)) + offset


def build_glazing(exterior, mats):
    glass, frame, dark = mats["glass"], mats["frame"], mats["dark"]

    # Cockpit glazing on the raised forward fuselage: flush panes following the
    # side-mask top from the windscreen (s 1.55) to the canopy rear (s 3.30).
    sts = stations(WINDSCREEN_S[0], WINDSCREEN_S[1], 0.20)
    rings = []
    for st in sts:
        y = _y(st)
        width, top, bottom, mid = fuselage_station_at(y)
        z0 = upper_surface_z(y, 0.0)
        # A shallow canopy arch just proud of the roof.
        rings.append(arch_points(y, width * 0.70, z0 + 0.035, z0 - 0.04, 10))
    per = len(rings[0])
    verts = [v for ring in rings for v in ring]
    faces = [(i * per + j, i * per + j + 1, (i + 1) * per + j + 1, (i + 1) * per + j)
             for i in range(len(rings) - 1) for j in range(per - 1)]
    mesh_object("CanopyGlass", verts, faces, exterior, glass, smooth=True,
                split_angle_deg=50.0)
    for st in (WINDSCREEN_S[0] + 0.05, 2.05, 2.55, CANOPY_REAR_S - 0.05):
        y = _y(st)
        width, top, bottom, mid = fuselage_station_at(y)
        z0 = upper_surface_z(y, 0.0)
        tube_from_points(f"CanopyBow{st:.2f}",
                         arch_points(y, width * 0.72, z0 + 0.040, z0 - 0.045, 12),
                         0.015, exterior, frame, resolution=0)

    # Cockpit side windows and the cabin window row as flush dark panes.
    for side in (-1.0, 1.0):
        for st in (1.85, 2.25, 2.65):
            y = _y(st)
            width, top, bottom, mid = fuselage_station_at(y)
            z = top - 0.28
            x = fuselage_side_x(y, z, side, offset=0.006)
            box(f"CockpitWindow{side:+.0f}{st:.2f}",
                (x, y, z), (0.012, 0.24, 0.27), exterior, dark)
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
            exterior, mats["door"])
        for dz in (z0, z1):
            box(f"{name}Frame{'L' if dz == z0 else 'U'}", (x + side * 0.004, y, dz),
                (0.010, s1 - s0 + 0.05, 0.045), exterior, frame)
        for dy in (y - 0.5 * (s1 - s0) - 0.025, y + 0.5 * (s1 - s0) + 0.025):
            box(f"{name}FrameV{dy:.1f}", (x + side * 0.004, dy, 0.5 * (z0 + z1)),
                (0.010, 0.045, z1 - z0 + 0.05), exterior, frame)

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
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = 2.6, max(1e-6, z_top - mid)
    else:
        n, radius = 2.9, max(1e-6, mid - z_bottom)
    t = min(1.0, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t**n) ** (1.0 / n))
    return side * (x + offset)


def fuselage_surface_point(y, angle, offset=1.003):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.6 if sn >= 0.0 else 2.9
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(sn) ** power, sn)
    return x, y, z


def build_corrugation(exterior, mats):
    """Corrugated duralumin skin: 40 mm pitch ridges on the large panels.

    The true pitch is 30-50 mm (period stock; the `~40 mm` figure is the
    mid-range), far below the mesh resolution around the whole section, so the
    ridges are carried as thin `panel_line` detail geometry on the large flat
    fuselage side band and the wing upper/lower panels and baked into the
    normal map. The visible silhouette is unaffected.
    """
    line = mats["panel_line"]
    pitch = 0.040
    # Fuselage side band: horizontal 40 mm corrugations from z -0.82 to +0.62,
    # s 2.0 to 15.2, on both sides. Each ridge is a thin tube along the length.
    z0, z1 = -0.82, 0.62
    n = int((z1 - z0) / pitch)
    for side in (-1.0, 1.0):
        for i in range(n + 1):
            z = z0 + i * pitch
            pts = [(fuselage_side_x(_y(st), z, side, offset=0.004),
                    _y(st), z) for st in stations(2.0, 15.2, 0.35)]
            tube_from_points(f"Corrugation{side:+.0f}{i:03d}", pts, 0.0012,
                             exterior, line, resolution=0)
    # Wing panels: chordwise corrugations at ~40-55 mm pitch, spanwise ridges.
    for upper in (True, False):
        for i in range(90):
            c = 0.03 + i * 0.0105
            if c > 0.96:
                break
            pts = [wing_point(-0.97 + 1.94 * k / 28.0, c, upper) for k in range(29)]
            tube_from_points(f"WingCorrugation{upper}{i:02d}", pts, 0.0012,
                             exterior, line, resolution=0)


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
        value = 1.0 if obj.name in ("Fuselage", "Fin", "Rudder") else 0.0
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
        "glass": material("glass", (0.10, 0.13, 0.14), 0.14, 0.0, alpha=0.45,
                          double_sided=True),
        "panel_line": material("panel_line", (0.030, 0.035, 0.030), 0.90, 0.02),
        "frame": material("frame", (0.06, 0.065, 0.060), 0.55, 0.15),
        "door": material("door", (0.18, 0.20, 0.16), 0.62, 0.03),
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
        for name in ("Fuselage", "Wing", "NacelleL", "NacelleR", "CentreCowl",
                     "Tailplane", "Fin", "Rudder", "GearMainL", "GearMainR"):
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
                          os.path.join(texture_dir, "ju52-3m_camo_normal.png"),
                          size=4096, cage_extrusion=0.015, max_ray_distance=0.03)
        ao_path = os.path.join(texture_dir, "ju52-3m_camo_ao.png")
        bake_atlas_ao(painted, ao_path)
        attach_occlusion(mats["airframe"], ao_path)
        bake_paint(painted, "ju52-3m", paint_path, size=4096)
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
