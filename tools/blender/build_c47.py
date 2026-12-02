"""Build the Douglas C-47A Skytrain (tier B transport).

Run:

    blender --background --threads 6 --python tools/blender/build_c47.py

Outputs:

    game/assets/aircraft/c47/model/c47_lod0.glb
    art/aircraft/c47/c47.blend

The outlines come from `art/aircraft/c47/profiles.json`, traced from the
public-domain NASA Dryden C-47/R4D general arrangement (NASA Photo ID
EG-0016-01) by `tools/blueprint_clean.py` + `tools/blueprint_extract.py`.
The target is the C-47A-DL/-DK: the same external airframe as the C-47, with the
24 V electrical system. The drawing omits the astrodome; it is added from the
C-47 arrangement. Paint is data in `art/aircraft/c47/scheme.json`.

Shape check: `tools/blueprint_score.py --aircraft c47`. For fast iteration,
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
# Dimensions (metres, Blender frame: +Y nose, +Z up, origin at the sim CoG/eye)
# ---------------------------------------------------------------------------

SPAN = 29.11
SPAN_HALF = SPAN / 2.0
LENGTH = 19.43

# The fixed cockpit eye is (0, -0.05, +0.72). The drawing's cockpit roof is
# 2.42 m above the nose-tip centre, so with the nose tip at the thrust-line
# datum the roof sits 1.18 m above the fuselage datum and 0.45 m above the eye.
SPINNER_TIP_Y = 2.20
THRUST_Z = 0.0
BP = Blueprint("c47", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)
SIDE_DZ = BP.dz


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a drawing profile height (relative to the view centre)."""
    return rel + SIDE_DZ


# Drawing stations (metres aft of the nose tip).
WINDSCREEN_S = (1.10, 1.78)
CANOPY_REAR_S = 3.05
ASTRODOME_S = 3.55
FIN_LE_S = 15.20
RUDDER_HINGE_S = 18.15
# The drawing's rear fuselage ends in the tail cone at s = 19.30 (the rudder
# trailing edge continues to 19.43). The old 19.43 end left a blunt flat face
# 0.5 m above the drawn tail point.
FUSELAGE_END_S = 19.30
TAIL_POINT_Z = _z(-1.79)
CARGO_DOOR_S = (10.55, 12.15)

# The side mask's top is the cabin roof from the windscreen to the fin; the only
# non-fuselage ink above it is the propeller blade at s = 3.45-4.05, which is
# windowed. The fin itself is windowed from its leading edge aft. The bottom
# mask is the nacelle, main wheel and wing-root fairing between s = 3.0 and
# 10.5, plus the tailwheel; the belly is anchored there as well.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(3.45), _y(4.05)), (_y(FIN_LE_S - 0.20), _y(FUSELAGE_END_S + 0.30))],
    anchors=[(_y(0.0), _z(1.27)), (_y(0.5), _z(1.73)), (_y(1.0), _z(1.84)), (_y(1.5), _z(1.85)),
             (_y(2.0), _z(1.85)), (_y(2.5), _z(1.85)), (_y(3.0), _z(1.83)), (_y(3.45), _z(2.33)),
             (_y(4.05), _z(2.23)), (_y(4.5), _z(2.17)), (_y(5.0), _z(2.08)), (_y(5.5), _z(1.98)),
             (_y(6.0), _z(1.89)), (_y(6.5), _z(1.80)), (_y(7.0), _z(1.70)), (_y(7.5), _z(1.61)),
             (_y(8.0), _z(1.52)), (_y(8.5), _z(1.43)), (_y(9.0), _z(1.34)), (_y(9.5), _z(1.25)),
             (_y(10.0), _z(1.16)), (_y(10.5), _z(1.08)), (_y(11.0), _z(1.00)), (_y(11.5), _z(0.93)),
             (_y(12.0), _z(0.86)), (_y(12.5), _z(0.79)), (_y(13.0), _z(0.72)), (_y(13.5), _z(0.65)),
             (_y(14.0), _z(0.58)), (_y(14.5), _z(0.51)), (_y(15.0), _z(0.44)), (_y(15.5), _z(0.39)),
             (_y(16.0), _z(0.35)), (_y(16.5), _z(0.32)), (_y(17.0), _z(0.29)), (_y(17.5), _z(0.26)),
             (_y(18.0), _z(0.23)), (_y(18.5), _z(0.20)), (_y(19.0), _z(0.17)),
             (_y(FUSELAGE_END_S), _z(0.14))],
    radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(3.0), _y(10.5)), (_y(15.8), _y(17.2))],
    anchors=[(_y(0.0), _z(1.22)), (_y(0.5), _z(0.62)), (_y(1.0), _z(0.36)), (_y(1.5), _z(0.10)),
             (_y(2.0), _z(0.00)), (_y(2.5), _z(-0.15)), (_y(3.0), _z(-0.45)), (_y(3.5), _z(-0.70)),
             (_y(4.0), _z(-0.90)), (_y(4.5), _z(-1.05)), (_y(5.0), _z(-1.15)), (_y(5.5), _z(-1.20)),
             (_y(6.0), _z(-1.25)), (_y(6.5), _z(-1.30)),              (_y(7.0), _z(-1.45)), (_y(7.5), _z(-1.45)), (_y(8.0), _z(-1.45)),
             (_y(8.5), _z(-1.49)), (_y(9.0), _z(-1.55)), (_y(9.5), _z(-1.62)),
             (_y(10.0), _z(-1.67)), (_y(10.5), _z(-1.71)), (_y(11.0), _z(-1.76)),
             (_y(11.5), _z(-1.80)), (_y(12.0), _z(-1.83)), (_y(12.5), _z(-1.85)),
             (_y(13.0), _z(-1.88)), (_y(13.5), _z(-1.89)), (_y(14.0), _z(-1.90)),
             (_y(14.5), _z(-1.92)), (_y(15.0), _z(-1.92)), (_y(15.5), _z(-1.92)),
             (_y(16.0), _z(-1.90)), (_y(16.5), _z(-1.88)), (_y(17.0), _z(-1.85)),
             (_y(17.2), _z(-1.84)), (_y(17.5), _z(-1.82)), (_y(18.0), _z(-1.79)),
             (_y(18.5), _z(-1.79)), (_y(19.0), _z(-1.79)),
             (_y(FUSELAGE_END_S), _z(-1.79))],

    radius=2)
# The wing-root fillet is the top-view width from s = 5.6 to the wing trailing
# edge at s = 12.6; windowing it out and anchoring to the fuselage line ahead
# and behind gives a 2.46 m fuselage, not the 2.80 m of the first pass.
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(5.60), _y(12.60)), (_y(16.30), _y(19.45))],
    anchors=[(_y(0.0), 0.08), (_y(0.5), 0.42), (_y(1.0), 0.72), (_y(1.5), 0.95),
             (_y(2.0), 1.12), (_y(2.5), 1.24), (_y(3.0), 1.31), (_y(3.5), 1.35),
             (_y(4.0), 1.38), (_y(4.5), 1.40), (_y(5.0), 1.40), (_y(5.6), 1.235),
             (_y(12.6), 1.240), (_y(13.0), 1.21), (_y(13.5), 1.17),
             (_y(14.0), 1.12), (_y(14.5), 1.07), (_y(15.0), 1.02), (_y(15.5), 0.96),
             (_y(16.0), 0.90), (_y(16.3), 0.86), (_y(16.5), 0.80), (_y(17.0), 0.66),
             (_y(17.5), 0.50), (_y(18.0), 0.36), (_y(18.5), 0.24), (_y(19.0), 0.14),
             (_y(FUSELAGE_END_S), 0.02)],
    radius=2)

FUSELAGE_SEGMENTS = 28

# Wing: traced from the NASA plan between the wing leading and trailing edges
# (s = 5.77-10.34 m at the fuselage side). The inner station is extended to the
# centreline, which gives the 14 ft 2 in centre-section chord and the published
# 91.7 m2 gross area including the fuselage carry-through. The nacelles are
# separate lofts and fill the leading-edge break at x = 2.1-3.6 m.
WING_BREAK_X = 3.80
WING_DIHEDRAL = math.radians(5.5)
WING_ROOT_THICKNESS = 0.15
WING_TIP_THICKNESS = 0.10
WING_CAMBER = 0.02
WING_ROOT_X = 3.80
_WING_STATIONS = [
    (round(x, 3), le, te)
    for x, le, te in BP.planform(y_min=_y(11.60), y_max=_y(5.00), x_min=WING_ROOT_X)
]
WING = Planform(_WING_STATIONS, WING_ROOT_X, SPAN_HALF)

TAIL_ROOT_X = 0.42
_TAIL_STATIONS = [
    (0.42, _y(16.40), _y(19.20)),
    (1.50, _y(16.70), _y(19.18)),
    (2.50, _y(17.10), _y(19.18)),
    (3.50, _y(17.50), _y(19.13)),
    (4.00, _y(17.80), _y(19.00)),
    (4.30, _y(18.30), _y(18.60)),
]
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z = _z(1.15)
TAIL_THICKNESS = 0.10

# Nacelle: the C-47 systems manual gives an 18 ft 6 in (5.64 m) main-gear
# spread, so the engine axes are 2.82 m from the centreline, matching the plan
# view's nacelle centres at +/-2.87 m. The first pass used +/-4.35 m, which put
# the nacelles outboard of the drawing and their cowls ahead of the local wing
# leading edge. The cowl front is s = 4.05 (the drawing's spinner tip is 3.58).
NACELLE_X = 2.82
NACELLE_Z = _z(-0.90)
NACELLE_FRONT_S = 4.05
NACELLE_REAR_S = 6.60
NACELLE_RADIUS = 0.74
SPINNER_TIP_S = 3.58
PROP_S = 3.95
PROP_RADIUS = 3.505 / 2.0
MAIN_WHEEL_RADIUS = 0.52
MAIN_WHEEL_S = 5.00
STATIC_WHEEL_Z = _z(-1.91) + MAIN_WHEEL_RADIUS
TAIL_WHEEL_S = 16.45
TAIL_WHEEL_RADIUS = 0.32
TAIL_WHEEL_Z = _z(-2.50) + TAIL_WHEEL_RADIUS

# Sim gear contacts (aircraft.json): the main contacts sit on the drawing's
# nacelle axes (2.82 m each side of the centreline); the tailwheel is aft.
# The visual wheels sit on the same ground line: z = -4.02 m below the eye.
GROUND_Z = _z(-2.50)
MAIN_GEAR_X = NACELLE_X
MAIN_GEAR_Y = 0.75
TAIL_GEAR_Y = -8.60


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
        n_upper=2.35, n_lower=2.25)


def stations(s0, s1, step):
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


def build_fuselage(exterior, mat):
    rings = [section_ring(_y(st)) for st in stations(0.02, FUSELAGE_END_S, 0.22)]
    loft("Fuselage", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)


def wing_planform(t):
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    a = abs(t)
    if a > 0.985:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.015)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    ax = abs(x)
    if ax <= WING_BREAK_X:
        z = _z(-0.30) - 0.0 * ax
    else:
        z = _z(-0.30) + math.tan(WING_DIHEDRAL) * (ax - WING_BREAK_X)
    return x, max(le_y - te_y, 0.004), le_y, z


def wing_thickness(t):
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t, chord_fraction, upper):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, theta = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.2) * (abs(t) ** 1.4)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 22)]
    half = sorted(set(half + [WING_BREAK_X / SPAN_HALF]))
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.2) * (abs(t) ** 1.4)
        section = []
        for cx, cz in airfoil_loop(WING_CAMBER, 0.4, wing_thickness(t), count=20):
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


def build_wing_panel(name, t0, t1, exterior, mat, chord0=0.76, chord1=1.0):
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


def build_wing_root_fairing(exterior, mat):
    """The deep C-47 wing-root fillet between the fuselage and the wing."""
    xs = [0.55, 1.10, 1.80, 2.60, 3.40, 4.20, 4.85]
    rings = []
    for x in xs:
        le_y, te_y = WING.edges(x)
        chord = max(le_y - te_y, 0.1)
        zc = wing_planform(x / SPAN_HALF)[3]
        depth = 1.18 * max(0.0, 1.0 - x / 5.05) ** 0.55
        ring = []
        for i in range(9):
            c = i / 8.0
            ring.append((x, le_y - c * chord, zc + 0.035))
        for i in range(9):
            c = 1.0 - i / 8.0
            ring.append((x, le_y - c * chord,
                         zc - depth * math.sin(math.pi * c) - 0.02))
        rings.append(ring)
    loft("WingRootFairing", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=40.0)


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
        rings.append([(x, le_y - cx * chord, TAIL_Z + cz * chord)
                      for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=14)])
    loft("Tailplane", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)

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
            hinge_half = naca_offset(0.0, 0.4, TAIL_THICKNESS, 0.70)[1] * chord
            pts = ((x, le_y - 0.70 * chord, TAIL_Z + hinge_half + 0.003),
                   (x, te_y, TAIL_Z + 0.002), (x, te_y, TAIL_Z - 0.002),
                   (x, le_y - 0.70 * chord, TAIL_Z - hinge_half - 0.003))
            rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in pts])
        obj = loft(f"Elevator{suffix}", rings, exterior, mat, cap_start=True,
                   cap_end=True, split_angle_deg=32.0)
        obj.location = hinge

    build_fin(exterior, mat)


def build_fin(exterior, mat):
    """Large rounded fin and rudder from the side-view outline."""
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = _z(0.10)
    outline = BP.fin_outline(y_min=_y(19.8), y_max=_y(FIN_LE_S - 0.1),
                             z_min=root_z, radius=2)
    if not outline:
        raise SystemExit("c47 fin outline empty")
    zs = [z for z, _, _ in outline]

    def at(z):
        if z <= zs[0]:
            return outline[0][1], outline[0][2]
        if z >= zs[-1]:
            return outline[-1][1], outline[-1][2]
        i = max(0, min(len(zs) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
        f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
        return (outline[i][1] + (outline[i + 1][1] - outline[i][1]) * f,
                outline[i][2] + (outline[i + 1][2] - outline[i][2]) * f)

    top_z = zs[-1]
    fin_stations = []
    for i in range(15):
        z = root_z + (top_z - root_z) * math.sin(0.5 * math.pi * i / 14.0)
        le_y, te_y = at(z)
        if i == 0:
            le_y, te_y = _y(FIN_LE_S), _y(18.60)
        fin_stations.append((z, le_y, te_y))
    fin_stations.append((top_z, hinge_y + 0.04, hinge_y - 0.04))

    hinge_z = 0.5 * (root_z + top_z)
    fin_rings, rudder_rings = [], []
    for z, le_y, te_y in fin_stations:
        le_y = max(le_y, hinge_y + 0.04)
        te_y = min(te_y, hinge_y - 0.04)
        chord = le_y - te_y
        hf = (le_y - hinge_y) / chord
        thickness = 0.12

        def point(xc, sign):
            return (sign * naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                    le_y - xc * chord, z)

        fin_xs = [hf * 0.5 * (1.0 - math.cos(math.pi * i / 12.0)) for i in range(13)]
        rud_xs = [hf + (1.0 - hf) * i / 8.0 for i in range(9)]
        fin_rings.append([point(xc, 1.0) for xc in fin_xs]
                         + [point(xc, -1.0) for xc in reversed(fin_xs[1:])])
        rudder_rings.append([(p[0], p[1] - hinge_y, p[2] - hinge_z)
                             for p in ([point(xc, 1.0) for xc in rud_xs]
                                       + [point(xc, -1.0) for xc in reversed(rud_xs[:-1])])])
    loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)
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


def nacelle_ring(x, st, radius, zc, count=24, flatten=1.0):
    y = _y(st)
    return [(x + radius * math.cos(2.0 * math.pi * i / count), y,
             zc + flatten * radius * math.sin(2.0 * math.pi * i / count))
            for i in range(count)]


def nacelle_centre_z(st):
    # The nacelle axis rises slightly into the wing at the trailing edge.
    f = min(1.0, max(0.0, (st - NACELLE_FRONT_S) / (NACELLE_REAR_S - NACELLE_FRONT_S)))
    f = f * f * (3.0 - 2.0 * f)
    return NACELLE_Z + 0.35 * f


def build_nacelles(exterior, mats):
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X
        profile = [
            (NACELLE_FRONT_S, 0.55), (4.25, 0.72), (4.70, 0.75),
            (5.30, 0.75), (5.90, 0.68), (6.30, 0.48), (NACELLE_REAR_S, 0.18),
        ]
        rings = [nacelle_ring(x, st, r, nacelle_centre_z(st), flatten=0.92)
                 for st, r in profile]
        loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
             cap_start=False, cap_end=True, split_angle_deg=36.0)

        # Cowl lip: dark recessed annular intake around the spinner.
        lip = [nacelle_ring(x, NACELLE_FRONT_S - 0.02, 0.55, NACELLE_Z, flatten=0.92),
               nacelle_ring(x, NACELLE_FRONT_S + 0.03, 0.50, NACELLE_Z, flatten=0.95),
               nacelle_ring(x, NACELLE_FRONT_S + 0.06, 0.44, NACELLE_Z, flatten=0.98)]
        loft(f"CowlLip{suffix}", lip, exterior, mats["airframe"],
             cap_start=False, cap_end=False, split_angle_deg=50.0)
        annulus(f"CowlCore{suffix}", (x, _y(NACELLE_FRONT_S + 0.055), NACELLE_Z),
                0.30, 0.44, 24, exterior, mats["dark"])

        # R-1830 exhausts: six short stubs low on the outboard nacelle side.
        for k in (-1.0, 1.0):
            for i in range(6):
                st = NACELLE_FRONT_S + 0.55 + 0.17 * i
                angle = math.radians(-38.0)
                r = 0.72
                base = (x + k * r * math.cos(angle), _y(st),
                        nacelle_centre_z(st) + r * math.sin(angle))
                tip = (base[0] + k * 0.10, base[1] - 0.12, base[2] - 0.04)
                cylinder_between(f"Exhaust{suffix}{k:+.0f}{i}", base, tip, 0.030,
                                 exterior, mats["dark"], vertices=8)

        # Spinner and three-blade Hamilton Standard propeller. The spinner is a
        # short nose fairing ahead of the cowl lip (tip at the drawing's 3.58 m).
        rings = []
        for st, radius in ((SPINNER_TIP_S, 0.02), (3.66, 0.10), (3.78, 0.20),
                           (3.92, 0.27), (4.04, 0.30)):
            rings.append(nacelle_ring(x, st, radius, NACELLE_Z, count=20))
        loft(f"Spinner{suffix}", rings, exterior, mats["spinner"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)

        prop = empty(f"Propeller{suffix}", (x, _y(PROP_S), NACELLE_Z), exterior)
        all_verts, all_faces = [], []
        for blade in range(3):
            angle = 2.0 * math.pi * blade / 3.0 + math.radians(30.0)
            ca, sa = math.cos(angle), math.sin(angle)
            ring_indices = []
            for r in [0.26, 0.50, 0.85, 1.20, 1.48, 1.72]:
                chord = 0.22 + 0.17 * math.sin(math.pi * min(1.0, (r - 0.26) / 1.46))
                pitch = math.radians(42.0 - 22.0 * (r - 0.26) / 1.46)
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


def build_gear(exterior, metal, tyre):
    # The main gear retracts aft into the nacelles. The static, partly exposed
    # wheel is part of the nacelle silhouette (the drawing shows it); the
    # extended leg reaches the sim ground line.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X
        retract_z = STATIC_WHEEL_Z
        wheel = cylinder(f"RetractedWheel{suffix}", (x, _y(MAIN_WHEEL_S), retract_z),
                         MAIN_WHEEL_RADIUS, 0.30, exterior, tyre,
                         axis=(1.0, 0.0, 0.0), vertices=24)
        hub = cylinder(f"RetractedHub{suffix}", (x, _y(MAIN_WHEEL_S), retract_z),
                       0.24, 0.31, exterior, metal, axis=(1.0, 0.0, 0.0), vertices=16)

        pivot = empty(f"GearMain{suffix}", (x, _y(MAIN_WHEEL_S - 1.0), NACELLE_Z - 0.55),
                      exterior)
        ground_z = GROUND_Z + MAIN_WHEEL_RADIUS
        parts = [
            cylinder_between(f"GearLeg{suffix}", (x, _y(MAIN_WHEEL_S - 1.0), NACELLE_Z - 0.55),
                             (x, _y(MAIN_WHEEL_S), ground_z), 0.070, exterior, metal),
            cylinder(f"GearWheel{suffix}", (x, _y(MAIN_WHEEL_S), ground_z),
                     MAIN_WHEEL_RADIUS, 0.30, exterior, tyre, axis=(1.0, 0.0, 0.0),
                     vertices=24),
            cylinder(f"GearHub{suffix}", (x, _y(MAIN_WHEEL_S), ground_z),
                     0.24, 0.31, exterior, metal, axis=(1.0, 0.0, 0.0), vertices=16),
        ]
        for part in parts:
            parent_keep(part, pivot)
        # The retracted wheel is static airframe, not part of the animated leg.
        for part in (wheel, hub):
            part.parent = None

    # Fixed tailwheel: the wheel is static; the GearTail empty exists for the
    # contract and the tailwheel animation.
    ty = _y(TAIL_WHEEL_S)
    tz = GROUND_Z + TAIL_WHEEL_RADIUS
    tail = cylinder("TailWheelStatic", (0.0, ty, tz), TAIL_WHEEL_RADIUS, 0.16,
                    exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=18)
    tail_hub = cylinder("TailHubStatic", (0.0, ty, tz), 0.13, 0.17, exterior, metal,
                        axis=(1.0, 0.0, 0.0), vertices=14)
    gear_tail = empty("GearTail", (0.0, ty, tz), exterior)
    for part in (tail, tail_hub):
        part.parent = None
    gear_tail.location = (0.0, ty, tz)


def arch_points(y, width, top, base, count, exponent=2.2):
    power = 2.0 / exponent
    pts = []
    for i in range(count + 1):
        theta = math.pi * i / count
        c, sn = math.cos(theta), math.sin(theta)
        pts.append((width * math.copysign(abs(c) ** power, c), y,
                    base + (top - base) * abs(sn) ** power))
    return pts


def upper_surface_z(y, x, offset=0.0):
    """Z of the fuselage upper superellipse at model X, plus a small offset."""
    width, top, bottom, mid = fuselage_station_at(y)
    c = min(1.0, abs(x) / max(width, 1e-6))
    return mid + (top - mid) * (max(0.0, 1.0 - c ** 2.35) ** (1.0 / 2.35)) + offset


def build_cockpit(exterior, glass, frame, dark):
    # C-47 stepped windscreen: two flat panes raked back from the nose top to
    # the roof step, flush with the fuselage upper surface. The fuselage top
    # curve itself is the cabin roof, so nothing stands above it.
    s_low, s_high = WINDSCREEN_S
    y_low, y_high = _y(s_low), _y(s_high)
    width_low, top_low, _, _ = fuselage_station_at(y_low)
    width_high, top_high, _, _ = fuselage_station_at(y_high)
    low_w = min(0.66, width_low * 0.82)
    high_w = min(0.58, width_high * 0.68)
    low = [(-low_w, y_low), (0.0, y_low), (low_w, y_low)]
    high = [(-high_w, y_high), (0.0, y_high), (high_w, y_high)]
    verts = [(x, y, upper_surface_z(y, x, 0.010)) for x, y in low + high]
    faces = [(0, 1, 4, 3), (1, 2, 5, 4)]
    mesh_object("Windscreen", verts, faces, exterior, glass, smooth=False,
                split_angle_deg=50.0)
    # Centre post and side posts.
    for label, idx in (("Centre", 1), ("SideL", 0), ("SideR", 2)):
        a = (verts[idx][0], verts[idx][1], verts[idx][2] - 0.004)
        b = (verts[idx + 3][0], verts[idx + 3][1], verts[idx + 3][2] - 0.004)
        cylinder_between(f"WindscreenPost{label}", a, b, 0.022, exterior, frame,
                         vertices=6)
    # Lower sill across the nose and the roof-step bow.
    for name, pts in (("WindscreenSill", low), ("WindscreenHeader", high)):
        tube_from_points(name, [(x, y, upper_surface_z(y, x, 0.006)) for x, y in pts],
                         0.018, exterior, frame, resolution=0)
    # Cockpit side windows: flat panes in the fuselage side just below the
    # top line (the drawing's three small square windows on the nose).
    for side in (-1.0, 1.0):
        for st in (0.72, 1.12, 1.52):
            y = _y(st)
            width, top, bottom, mid = fuselage_station_at(y)
            z = top - 0.21
            x = fuselage_side_x(y, z, side, offset=0.005)
            box(f"CockpitWindow{side:+.0f}{st:.2f}",
                (x, y, z), (0.012, 0.26, 0.20), exterior, dark)
    # Astrodome on the cabin roof behind the cockpit.
    y = _y(ASTRODOME_S)
    width, top, bottom, mid = fuselage_station_at(y)
    rings = []
    for i in range(5):
        phi = 0.5 * math.pi * i / 4.0
        r = 0.28 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 16),
                       y + 0.24 * (r / 0.28) * math.sin(2 * math.pi * k / 16),
                       top + 0.02 + 0.16 * math.sin(phi)) for k in range(16)])
    loft("Astrodome", rings, exterior, glass, cap_start=True, cap_end=True,
         split_angle_deg=55.0)
    # Side cabin windows as flush dark panes (the drawing's square windows).
    for side in (-1.0, 1.0):
        for st in (4.55, 5.55, 6.55, 7.55, 8.55, 9.55, 10.55):
            y = _y(st)
            x = fuselage_side_x(y, _z(0.30), side, offset=0.006)
            box(f"CabinWindow{side:+.0f}{st:.1f}",
                (x, y, _z(0.30)), (0.012, 0.26, 0.28), exterior, dark)


def build_cargo_door(exterior, mats):
    # Large port cargo door aft of the wing, plus the small forward passenger
    # door. They are shallow panels with a frame so the paint scheme can read
    # the C-47 door layout.
    for side, name, s0, s1, z0, z1 in (
            (-1.0, "CargoDoor", CARGO_DOOR_S[0], CARGO_DOOR_S[1], -0.80, 0.95),
            (-1.0, "PassengerDoor", 4.55, 5.35, -0.55, 0.80)):
        y = _y(0.5 * (s0 + s1))
        width, top, bottom, mid = fuselage_station_at(y)
        x = side * (width + 0.010)
        box(name, (x, y, 0.5 * (z0 + z1)),
            (0.012, s1 - s0, z1 - z0), exterior, mats["door"])
        # Frame strips around the opening.
        for dz in (z0, z1):
            box(f"{name}Frame{'L' if dz == z0 else 'U'}", (x + side * 0.004, y, dz),
                (0.010, s1 - s0 + 0.04, 0.04), exterior, mats["frame"])
        for dy in (y - 0.5 * (s1 - s0) - 0.02, y + 0.5 * (s1 - s0) + 0.02):
            box(f"{name}FrameV{dy:.1f}", (x + side * 0.004, dy, 0.5 * (z0 + z1)),
                (0.010, 0.04, z1 - z0 + 0.04), exterior, mats["frame"])


def fuselage_side_x(y, z, side, offset=0.008):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = 2.35, max(1e-6, z_top - mid)
    else:
        n, radius = 2.25, max(1e-6, mid - z_bottom)
    t = min(1.0, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t**n) ** (1.0 / n))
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


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for st in (1.0, 1.9, 2.9, 3.9, 5.0, 6.2, 7.4, 8.6, 9.8, 11.0, 12.2, 13.4,
               14.6, 15.8, 17.0, 18.2):
        y = _y(st)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 24.0) for i in range(24)]
        tube_from_points(f"PanelFrame{st:.1f}", points, 0.012, exterior, line, resolution=0)
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5,
                  math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
        points = [fuselage_surface_point(_y(st), angle)
                  for st in stations(1.2, FUSELAGE_END_S - 0.1, 0.35)]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.010, exterior, line,
                         resolution=0)
    for t in (-0.95, -0.80, -0.65, -0.50, -0.35, -0.20, 0.20, 0.35, 0.50, 0.65,
              0.80, 0.95):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.010, exterior, line,
                             resolution=0)
    for c in (0.25, 0.55, 0.85):
        for upper in (True, False):
            points = [wing_point(-0.95 + 1.90 * i / 14.0, c, upper) for i in range(15)]
            tube_from_points(f"WingSpan{c:.2f}{upper}", points, 0.010, exterior, line,
                             resolution=0)


def build_details(exterior, mats):
    dark = mats["dark"]
    metal = mats["metal"]
    # Antenna mast behind the cockpit and the dorsal wire anchor.
    my = _y(4.10)
    width, top, bottom, mid = fuselage_station_at(my)
    cylinder_between("AntennaMast", (0.0, my, top - 0.05),
                     (0.0, my - 0.15, top + 0.55), 0.016, exterior, dark, vertices=8)
    # Pitot on the port wing leading edge.
    px = -10.8
    t = px / SPAN_HALF
    _, chord, le, pz = wing_planform(t)
    cylinder_between("Pitot", (px, le - 0.05, pz),
                     (px, le + 0.62, pz), 0.016, exterior, metal, vertices=8)
    # Small DF loop on the cabin roof.
    y = _y(6.30)
    width, top, bottom, mid = fuselage_station_at(y)
    cylinder_between("DfLoopPost", (0.0, y, top), (0.0, y, top + 0.12),
                     0.014, exterior, dark, vertices=6)
    cylinder("DfLoop", (0.0, y, top + 0.16), 0.13, 0.03, exterior, dark,
             axis=(0.0, 1.0, 0.0), vertices=16)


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
    model_dir = os.path.join(root, "game", "assets", "aircraft", "c47", "model")
    source_dir = os.path.join(root, "art", "aircraft", "c47")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "c47_paint_albedo.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))

    if not os.path.exists(paint_path):
        placeholder = bpy.data.images.new("c47_paint_placeholder", 8, 8)
        placeholder.pixels = [0.25, 0.26, 0.20, 1.0] * 64
        placeholder.filepath_raw = paint_path
        placeholder.file_format = "PNG"
        placeholder.save()

    mats = {
        "airframe": image_material(
            "airframe", paint_path,
            os.path.join(texture_dir, "c47_camo_normal.png"),
            roughness=0.60, metallic=0.04, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "c47_camo_orm.png")),
        "metal": material("metal", (0.42, 0.44, 0.43), 0.34, 0.70),
        "dark": material("dark", (0.035, 0.040, 0.035), 0.84, 0.08),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "glass": material("glass", (0.10, 0.13, 0.14), 0.12, 0.0, alpha=0.42,
                          double_sided=True),
        "panel_line": material("panel_line", (0.030, 0.035, 0.030), 0.90, 0.02),
        "frame": material("frame", (0.06, 0.065, 0.060), 0.55, 0.15),
        "door": material("door", (0.20, 0.21, 0.16), 0.62, 0.03),
        "spinner": material("spinner", (0.08, 0.08, 0.07), 0.45, 0.20),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_wing_root_fairing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.95, -0.56, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.56, 0.95, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.54, -0.08, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.08, 0.54, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_nacelles(exterior, mats)
    build_gear(exterior, mats["metal"], mats["tyre"])
    build_cockpit(exterior, mats["glass"], mats["frame"], mats["dark"])
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(5.2), 0.8), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    if os.environ.get("C47_BOUNDS"):
        import mathutils
        for name in ("Fuselage", "Wing", "WingRootFairing", "NacelleL", "NacelleR",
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
                          os.path.join(texture_dir, "c47_camo_normal.png"), size=4096)
        ao_path = os.path.join(texture_dir, "c47_camo_ao.png")
        bake_atlas_ao(painted, ao_path)
        attach_occlusion(mats["airframe"], ao_path)
        bake_paint(painted, "c47", paint_path, size=4096)
        weather(paint_path)
        albedo = bpy.data.images.get(os.path.basename(paint_path))
        if albedo is not None:
            albedo.reload()
            albedo.pack()

    scene = bpy.context.scene
    scene["aircraft_id"] = "c47"
    scene["display_name"] = "Douglas C-47A Skytrain"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG/eye"
    scene["model_variant"] = "C-47A-DL/-DK, two R-1830-92, cargo door, astrodome"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "c47.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = os.path.join(model_dir, "c47_lod0.glb")
    export_glb(glb_path, collection_objects(exterior))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
