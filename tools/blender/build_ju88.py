"""Build a first-pass Junkers Ju 88 A-4 blockout.

AI-only bomber: twin Jumo 211 nacelles, glazed greenhouse nose, broad wing,
ventral Bola gondola and dive brakes.

Run:

    blender --background --python tools/blender/build_ju88.py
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
from aircraft_blueprint import (  # noqa: E402
    Blueprint, Curve, Planform, egg_section, smooth, span_stations,
)
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    bake_atlas_normal,
    bake_paint,
    split_detail,
    textured_objects,
    weather,
)

SPAN = 20.10
SPAN_HALF = SPAN / 2.0
LENGTH = 14.36

# Frame: the public-domain NAN 1943 plate fixes every outline. The model needs the
# Y of the glazed nose tip and its Z. NOSE_Y puts the real CoG (~28 % MAC) at the
# origin; NOSE_Z puts the nacelle axes 2.5 m above the main-wheel ground line, as
# on the real aircraft, with the tail wheel tucked under the rear fuselage. The
# drawing's front view (canopy top / gondola bottom) ties its Z to the side view.
NOSE_Y = 4.00
NOSE_Z = 0.82
BP = Blueprint("ju88-a4", nose_y=NOSE_Y, thrust_z=NOSE_Z)
SIDE_DZ = BP.dz            # side-view drawing Z -> model Z
FRONT_DZ = SIDE_DZ + 2.28  # front-view drawing Z -> model Z (canopy top / gondola match)


def _y(s: float) -> float:
    return NOSE_Y - s


def _side(z: float) -> float:
    return z + SIDE_DZ


# Sim gear contacts (aircraft.json): mains (y 1.17, z -1.65), tail (y -5.72,
# z -0.495). Visual wheels sit on the same ground line at their real stations.
def ground_z(y: float) -> float:
    return -1.65 + (y - 1.17) * (-0.495 + 1.65) / (-5.72 - 1.17)


NOSE_GLASS_S = 0.78      # glazed "beetle eye" nose ends here
GREENHOUSE_END_S = 4.30
GONDOLA_S = (0.80, 5.30)
FIN_LE_S = 11.85
RUDDER_HINGE_S = 13.64
FUSELAGE_END_S = 13.72

FUSELAGE_TOP = Curve(
    [(_y(s), _side(z)) for s, z in (
        (0.0, -0.60), (0.30, -0.30), (0.60, -0.12), (1.0, -0.02), (1.6, 0.04),
        (2.6, 0.08), (3.6, 0.10))]
    + [(y, z) for y, z in BP.side_top_samples() if 4.3 <= BP.s(y) <= FIN_LE_S]
    + [(_y(FUSELAGE_END_S), _side(-0.02))])
FUSELAGE_BOTTOM = Curve(
    [(_y(s), _side(z)) for s, z in (
        (0.0, -0.63), (0.30, -0.90), (0.60, -1.04), (1.0, -1.14), (1.6, -1.20),
        (3.0, -1.23), (5.0, -1.25))]
    + [(y, z) for y, z in BP.side_bottom_samples() if 5.6 <= BP.s(y) <= 13.2]
    + [(_y(FUSELAGE_END_S), _side(-0.62))])
FUSELAGE_HALF_WIDTH = Curve(
    [(_y(s), w) for s, w in (
        (0.0, 0.03), (0.30, 0.36), (0.60, 0.52), (0.90, 0.60))]
    + [(y, w) for y, w in BP.plan_half_width_samples() if 1.2 <= BP.s(y) <= 2.7
       or 6.6 <= BP.s(y) <= 11.2]
    + [(_y(s), w) for s, w in ((12.0, 0.36), (13.0, 0.24), (FUSELAGE_END_S, 0.05))])
CANOPY_TOP = Curve([(_y(s), _side(z)) for s, z in (
    (0.0, -0.60), (0.30, -0.24), (0.60, 0.06), (0.90, 0.27), (1.20, 0.47),
    (1.50, 0.63), (1.80, 0.72), (2.10, 0.70), (2.40, 0.64), (2.70, 0.54),
    (3.00, 0.42), (3.30, 0.30), (3.80, 0.20), (GREENHOUSE_END_S, 0.11))])

# Wing: flat centre section between the nacelles, 5.4 deg dihedral outboard
# (front view: chord line level to x = 3.6, then +0.47 m by x = 9). Height: the
# side view never shows the wing above the spine, so the root upper skin sits
# just under it (the front-view estimate, 0.16 m higher, poked through).
WING_CHORD_Z = -2.335 + FRONT_DZ - 0.16
WING_BREAK_X = 3.6
WING_DIHEDRAL = math.radians(5.4)
WING_ROOT_THICKNESS = 0.15
WING_TIP_THICKNESS = 0.10
WING_ROOT_X = 0.75
WING = Planform([st for st in BP.planform(y_min=_y(6.8), y_max=_y(2.6), x_min=WING_ROOT_X)
                 if BP.s(st[1]) >= 2.75 and not 1.9 <= st[0] <= 3.6],
                WING_ROOT_X, SPAN_HALF)

TAIL_ROOT_X = 0.42
_TAIL_STATIONS = BP.planform(y_min=_y(13.3), y_max=_y(11.1), x_min=TAIL_ROOT_X)
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z0 = _side(-0.10)
TAIL_DIHEDRAL = math.radians(3.0)
TAIL_THICKNESS = 0.09

NACELLE_X = 2.72
NACELLE_Z = -2.86 + FRONT_DZ
# Front view: 1.28 m deep vs 1.40 m wide in plan -> slightly flattened cowling.
NACELLE_FLATTEN = 0.91
SPINNER_TIP_S = 0.50
RADIATOR_S = 1.02
PROP_S = 0.86
PROP_RADIUS = 1.68

FUSELAGE_SEGMENTS = 28


def fuselage_station_at(y):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    return width, top, bottom, bottom + 0.52 * (top - bottom)


def section_ring(y, scale=1.0, count=FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(y, width * scale, mid + (top - mid) * scale,
                       mid - (mid - bottom) * scale, count=count,
                       breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
                       n_upper=2.2, n_lower=2.3)


def stations(s0, s1, step):
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


def build_fuselage(exterior, mat):
    rings = [section_ring(_y(st)) for st in stations(NOSE_GLASS_S - 0.04, FUSELAGE_END_S, 0.24)]
    loft("Fuselage", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)


def wing_z(x):
    return WING_CHORD_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_BREAK_X)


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
    yc, yt, theta = naca_offset(0.02, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.0) * (abs(t) ** 1.5)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 24)]
    # Add the dihedral break so the centre section stays flat.
    half = sorted(set(half + [WING_BREAK_X / SPAN_HALF]))
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.0) * (abs(t) ** 1.5)
        section = []
        for cx, cz in airfoil_loop(0.02, 0.4, wing_thickness(t), count=24):
            dy = -cx * chord
            dz = cz * chord
            section.append((
                x,
                le_y + dy * math.cos(twist) - dz * math.sin(twist),
                z_center + dy * math.sin(twist) + dz * math.cos(twist),
            ))
        rings.append(section)
    loft("Wing", rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)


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


def annulus(name, center, r_inner, r_outer, segments, collection, mat):
    """Flat annulus (ring face) in the XY-> Y-normal plane at y = center[1]."""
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


def nacelle_ring(x, st, radius, zc, count=28, flatten=1.0):
    y = _y(st)
    return [(x + radius * math.cos(2.0 * math.pi * i / count), y,
             zc + flatten * radius * math.sin(2.0 * math.pi * i / count)) for i in range(count)]


def nacelle_centre_z(st):
    # Underslung Jumo nacelles: the axis rises into the wing towards the TE.
    f = min(1.0, max(0.0, (st - 3.3) / 3.3))
    f = f * f * (3.0 - 2.0 * f)
    return NACELLE_Z + 0.75 * (WING_CHORD_Z - NACELLE_Z) * f


NACELLE_PROFILE = [
    # (s aft of nose, radius) from the plan view (half width 0.70 at the cowl)
    (RADIATOR_S - 0.02, 0.58), (1.15, 0.66), (1.60, 0.70), (2.50, 0.71),
    (3.30, 0.68), (4.20, 0.58), (5.00, 0.45), (5.80, 0.29), (6.60, 0.06),
]


def build_nacelles(exterior, mats):
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X
        rings = [nacelle_ring(x, st, r, nacelle_centre_z(st), flatten=NACELLE_FLATTEN)
                 for st, r in NACELLE_PROFILE]
        loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
             cap_start=False, cap_end=True, split_angle_deg=36.0)
        # Annular radiator: rounded cowl lip, recessed dark core, radial struts.
        lip = [nacelle_ring(x, RADIATOR_S - 0.02, 0.58, NACELLE_Z, flatten=NACELLE_FLATTEN),
               nacelle_ring(x, RADIATOR_S - 0.05, 0.55, NACELLE_Z, flatten=0.94),
               nacelle_ring(x, RADIATOR_S - 0.04, 0.50, NACELLE_Z, flatten=0.97),
               nacelle_ring(x, RADIATOR_S + 0.06, 0.48, NACELLE_Z)]
        loft(f"RadiatorLip{suffix}", lip, exterior, mats["airframe"],
             cap_start=False, cap_end=False, split_angle_deg=50.0)
        annulus(f"RadiatorCore{suffix}", (x, _y(RADIATOR_S + 0.06), NACELLE_Z), 0.32, 0.48,
                28, exterior, mats["dark"])
        for i in range(8):
            angle = 2.0 * math.pi * i / 8.0 + math.pi / 8.0
            c, sn = math.cos(angle), math.sin(angle)
            cylinder_between(
                f"RadiatorStrut{suffix}{i}",
                (x + 0.33 * c, _y(RADIATOR_S + 0.03), NACELLE_Z + 0.33 * sn),
                (x + 0.49 * c, _y(RADIATOR_S + 0.03), NACELLE_Z + 0.49 * sn),
                0.014, exterior, mats["metal"], vertices=6,
            )
        # Jumo 211 (inverted V12): exhaust stubs low on both nacelle sides.
        for side2 in (-1.0, 1.0):
            for i in range(6):
                st = 1.45 + 0.17 * i
                angle = math.radians(-35.0)
                r = 0.70
                base = (x + side2 * r * math.cos(angle), _y(st), NACELLE_Z + r * math.sin(angle))
                tip = (base[0] + side2 * 0.10, base[1] - 0.14, base[2] - 0.05)
                cylinder_between(f"Exhaust{suffix}{side2:+.0f}{i}", base, tip,
                                 0.032, exterior, mats["dark"], vertices=8)
        # Spinner: larger cone filling the annular cowl.
        rings = []
        for st, radius in ((RADIATOR_S + 0.02, 0.33), (0.90, 0.31), (0.78, 0.26),
                           (0.66, 0.18), (0.56, 0.09), (SPINNER_TIP_S, 0.01)):
            rings.append(nacelle_ring(x, st, radius, NACELLE_Z, count=24))
        loft(f"Spinner{suffix}", rings, exterior, mats["spinner"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)

        prop = empty(f"Propeller{suffix}", (x, _y(PROP_S), NACELLE_Z), exterior)
        all_verts = []
        all_faces = []
        for blade in range(3):
            angle = 2.0 * math.pi * blade / 3.0
            ca, sa = math.cos(angle), math.sin(angle)
            ring_indices = []
            for r in [0.30, 0.55, 0.90, 1.25, 1.50, 1.65]:
                chord = 0.24 + 0.17 * math.sin(math.pi * min(1.0, (r - 0.30) / 1.35))
                pitch = math.radians(44.0 - 24.0 * (r - 0.30) / 1.35)
                section = airfoil_loop(0.04, 0.4, 0.12, count=12)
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


def tail_z(x):
    return TAIL_Z0 + abs(x) * math.tan(TAIL_DIHEDRAL)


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
    # Tailplane: rounded tips from the drawing, slight dihedral.
    half = span_stations(TAIL_SPAN_HALF, 12)
    xs = [-x for x in reversed(half[1:])] + half
    rings = []
    for x in xs:
        le_y, te_y = tail_edges(x)
        chord = max(le_y - te_y, 0.004)
        zc = tail_z(x)
        rings.append([(x, le_y - cx * chord, zc + cz * chord)
                      for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=18)])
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
            pts = ((x, le_y - 0.70 * chord, zc + hh + 0.003), (x, te_y, zc + 0.002),
                   (x, te_y, zc - 0.002), (x, le_y - 0.70 * chord, zc - hh - 0.003))
            rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in pts])
        obj = loft(f"Elevator{suffix}", rings, exterior, mat, cap_start=True, cap_end=True,
                   split_angle_deg=32.0)
        obj.location = hinge

    build_fin(exterior, mat)


def build_fin(exterior, mat):
    """Fin and rudder as one airfoil from the drawing, sharing the hinge points."""
    hinge_y = _y(RUDDER_HINGE_S)
    # The rudder runs down to the bottom of the tail post; below the spine only
    # its trailing edge (from the drawing's rows) is outside the skin.
    root_z = FUSELAGE_BOTTOM(hinge_y) + 0.06
    spine_z = FUSELAGE_TOP(_y(12.6)) - 0.10
    outline = BP.fin_outline(y_min=_y(14.5), y_max=_y(FIN_LE_S - 0.2), z_min=spine_z + 0.05,
                             radius=2)

    def tail_te(z):
        best = None
        for row in BP.data["side"]["rows"]:
            zz = row["z"] + BP.dz
            for s_le, s_te in row["runs"]:
                if s_le <= RUDDER_HINGE_S <= s_te and (best is None or abs(zz - z) < best[0]):
                    best = (abs(zz - z), _y(s_te))
        return best[1] if best else hinge_y - 0.3
    top_z = outline[-1][0]
    zs = [z for z, _, _ in outline]
    levels = [root_z + (top_z - root_z) * math.sin(0.5 * math.pi * i / 14.0) for i in range(15)]
    sts = []
    for z in levels[:-1]:
        if z <= zs[0]:
            le, te = hinge_y + 0.45, min(tail_te(z), hinge_y - 0.06)
        else:
            i = max(0, min(len(zs) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
            f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
            le = outline[i][1] + (outline[i + 1][1] - outline[i][1]) * f
            te = outline[i][2] + (outline[i + 1][2] - outline[i][2]) * f
        sts.append((z, le, te))
    sts.append((top_z, hinge_y + 0.04, hinge_y - 0.04))

    hinge_z = 0.5 * (root_z + top_z)
    fin_rings, rudder_rings = [], []
    for z, le_y, te_y in sts:
        le_y = max(le_y, hinge_y + 0.04)
        te_y = min(te_y, hinge_y - 0.04)
        chord = le_y - te_y
        hf = (le_y - hinge_y) / chord
        thickness = 0.10

        def point(xc, sign):
            return (sign * naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le_y - xc * chord, z)

        fin_xs = [hf * 0.5 * (1.0 - math.cos(math.pi * i / 13.0)) for i in range(14)]
        rud_xs = [hf + (1.0 - hf) * i / 9.0 for i in range(10)]
        fin_rings.append([point(xc, 1.0) for xc in fin_xs]
                         + [point(xc, -1.0) for xc in reversed(fin_xs[1:])])
        rudder_rings.append([(p[0], p[1] - hinge_y, p[2] - hinge_z)
                             for p in ([point(xc, 1.0) for xc in rud_xs]
                                       + [point(xc, -1.0) for xc in reversed(rud_xs[:-1])])])
    loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    rudder = loft("Rudder", rudder_rings, exterior, mat, cap_start=True, cap_end=True,
                  split_angle_deg=32.0)
    rudder.location = (0.0, hinge_y, hinge_z)


def empty(name, location, collection):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.25
    obj.location = location
    return obj


def parent_keep(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


MAIN_WHEEL_S = 3.35
MAIN_WHEEL_R = 0.55
TAIL_WHEEL_S = 12.05
TAIL_WHEEL_R = 0.22


def build_gear(exterior, metal, tyre):
    # Main gear retracts aft into the nacelles; extended, the wheel sits just
    # behind the cowl under the wing leading edge. Wheels rest on the sim's
    # ground line (see ground_z) at their real stations.
    wy = _y(MAIN_WHEEL_S)
    wz = ground_z(wy) + MAIN_WHEEL_R
    top_z = NACELLE_Z - 0.55
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X
        pivot = empty(f"GearMain{suffix}", (x, _y(3.75), top_z), exterior)
        parts = []
        for k in (-1.0, 1.0):
            # Twin oleo legs straddling the wheel.
            parts.append(cylinder_between(
                f"GearLeg{suffix}{k:+.0f}", (x + k * 0.24, _y(3.75), top_z),
                (x + k * 0.24, wy, wz), 0.065, exterior, metal))
        parts.append(cylinder_between(f"GearAxle{suffix}", (x - 0.26, wy, wz),
                                      (x + 0.26, wy, wz), 0.05, exterior, metal, vertices=10))
        parts.append(cylinder(f"GearWheel{suffix}", (x, wy, wz), MAIN_WHEEL_R, 0.30,
                              exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=28))
        parts.append(cylinder(f"GearHub{suffix}", (x, wy, wz), 0.24, 0.31,
                              exterior, metal, axis=(1.0, 0.0, 0.0), vertices=18))
        for part in parts:
            parent_keep(part, pivot)

    ty = _y(TAIL_WHEEL_S)
    tz = ground_z(ty) + TAIL_WHEEL_R
    tail_top = FUSELAGE_BOTTOM(ty + 0.25) + 0.05
    tail_pivot = empty("GearTail", (0.0, ty + 0.25, tail_top), exterior)
    tail_parts = [cylinder_between("GearTailLeg", (0.0, ty + 0.25, tail_top),
                                   (0.0, ty, tz), 0.05, exterior, metal)]
    tail_parts.append(cylinder("GearTailWheel", (0.0, ty, tz), TAIL_WHEEL_R, 0.13,
                               exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=18))
    for part in tail_parts:
        parent_keep(part, tail_pivot)


def arch_points(y, width, top, base, count, exponent=2.3):
    """Half superellipse from the starboard sill over the crown to the port sill."""
    power = 2.0 / exponent
    pts = []
    for i in range(count + 1):
        theta = math.pi * i / count
        c, sn = math.cos(theta), math.sin(theta)
        pts.append((width * math.copysign(abs(c) ** power, c), y,
                    base + (top - base) * abs(sn) ** power))
    return pts


def greenhouse_profile(st):
    y = _y(st)
    width, top, bottom, mid = fuselage_station_at(y)
    taper = 1.0 if st < 3.2 else max(0.35, 1.0 - 0.6 * (st - 3.2) / (GREENHOUSE_END_S - 3.2))
    return y, 0.93 * width * taper, CANOPY_TOP(y), top - 0.03


def build_greenhouse(exterior, glass, frame):
    # Glazed "beetle eye" nose: the front of the fuselage section itself.
    nose_sts = stations(0.02, NOSE_GLASS_S, 0.13)
    loft("NoseGlazing", [section_ring(_y(st), 1.004, count=20) for st in nose_sts],
         exterior, glass, cap_start=True, cap_end=False, split_angle_deg=60.0)
    for st in nose_sts[2::2]:
        ring = section_ring(_y(st), 1.012, count=20)
        tube_from_points(f"NoseFrame{st:.2f}", ring + [ring[0]], 0.016, exterior, frame,
                         resolution=0)
    for k in (2, 5, 8, 12, 15, 18):
        pts = [section_ring(_y(st), 1.012, count=20)[k] for st in nose_sts]
        tube_from_points(f"NoseRib{k}", pts, 0.014, exterior, frame, resolution=0)

    # Stepped cockpit greenhouse following the drawing's top line.
    sts = stations(0.50, GREENHOUSE_END_S, 0.22)
    facets = 12
    rings = []
    for st in sts:
        y, width, top, base = greenhouse_profile(st)
        rings.append(arch_points(y, width, max(top, base + 0.04), base, facets))
    per = facets + 1
    verts = [v for ring in rings for v in ring]
    faces = [(i * per + j, i * per + j + 1, (i + 1) * per + j + 1, (i + 1) * per + j)
             for i in range(len(rings) - 1) for j in range(facets)]
    rear = len(verts)
    last = rings[-1]
    verts.append((0.0, last[0][1], sum(p[2] for p in last) / len(last)))
    base_i = (len(rings) - 1) * per
    faces += [(rear, base_i + j, base_i + j + 1) for j in range(facets)]
    mesh_object("GreenhouseGlass", verts, faces, exterior, glass, smooth=True,
                split_angle_deg=50.0)
    # Frame bows (closer at the windscreen step) and three longitudinal rails.
    for st in (0.62, 0.95, 1.30, 1.62, 1.95, 2.35, 2.80, 3.30, 3.85):
        y, width, top, base = greenhouse_profile(st)
        tube_from_points(f"GreenhouseFrame{st:.2f}",
                         arch_points(y, width + 0.008, max(top, base + 0.04) + 0.008, base, 14),
                         0.020, exterior, frame, resolution=0)
    for k in (3, 6, 9):
        pts = []
        for st in sts:
            y, width, top, base = greenhouse_profile(st)
            p = arch_points(y, width + 0.008, max(top, base + 0.04) + 0.008, base, facets)[k]
            pts.append(p)
        tube_from_points(f"GreenhouseRail{k}", pts, 0.016, exterior, frame, resolution=0)
    for side in (-1.0, 1.0):
        pts = []
        for st in sts:
            y, width, top, base = greenhouse_profile(st)
            pts.append((side * width, y, base))
        tube_from_points(f"GreenhouseSill{'L' if side < 0 else 'R'}", pts, 0.020,
                         exterior, frame, resolution=0)


def build_gondola(exterior, mats):
    # Bola: ventral gondola under the cockpit, bottom line from the drawing,
    # glazed bomb-aimer front blending into the nose, gun position at the rear.
    bottom = Curve(smooth([(y, z) for y, z in BP.side_bottom_samples()
                           if GONDOLA_S[0] <= BP.s(y) <= GONDOLA_S[1]], 3))
    rings = []
    for st in stations(GONDOLA_S[0], GONDOLA_S[1], 0.30):
        y = _y(st)
        f = (st - GONDOLA_S[0]) / (GONDOLA_S[1] - GONDOLA_S[0])
        width = 0.46 * math.sin(math.pi * min(1.0, 0.15 + 0.85 * f)) ** 0.5 + 0.04
        top = FUSELAGE_BOTTOM(y) + 0.25
        low = min(bottom(y), FUSELAGE_BOTTOM(y) - 0.04)
        rings.append(superellipse(y, width, top, low, count=18, exponent=2.4))
    loft("BolaGondola", rings, exterior, mats["airframe"], cap_start=True, cap_end=True,
         split_angle_deg=36.0)
    # Glazed bomb-aimer window on the gondola's sloping front.
    gy = _y(GONDOLA_S[0] + 0.32)
    glass = box("BolaGlass", (0.0, gy + 0.02, bottom(gy) + 0.16), (0.40, 0.03, 0.26),
                exterior, mats["glass"])
    glass.rotation_euler = (math.radians(35.0), 0.0, 0.0)
    # Rear ventral MG 81 position.
    ry = _y(GONDOLA_S[1] - 0.25)
    box("BolaGunTrough", (0.0, ry + 0.25, bottom(ry) + 0.06), (0.20, 0.50, 0.08),
        exterior, mats["dark"])
    cylinder_between("BolaGunBarrel", (0.0, ry, bottom(ry) + 0.05),
                     (0.0, ry - 0.55, bottom(ry) - 0.05), 0.026,
                     exterior, mats["dark"], vertices=8)


def build_details(exterior, mats):
    dark = mats["dark"]
    metal = mats["metal"]
    # Dive brakes: flush slatted pads under the outer wings, just outboard of
    # the nacelles (A-4), instead of the former hanging slabs.
    for side in (-1.0, 1.0):
        x = side * 4.4
        t = x / SPAN_HALF
        _, chord, le_y, _ = wing_planform(t)
        p = wing_point(t, 0.22, False)
        box(f"DiveBrake{side:+.0f}", (x, p[1], p[2] - 0.02), (1.20, 0.10, 0.035), exterior, dark)
    # Antenna mast on the rear of the canopy (drawing's spike at s 3.6).
    my = _y(3.62)
    cylinder_between("AntennaMast", (0.0, my, CANOPY_TOP(my) - 0.05),
                     (0.0, my - 0.10, CANOPY_TOP(my) + 0.40), 0.016, exterior, dark, vertices=8)
    # Pitot on the port wing leading edge, near the tip (drawing's spike).
    px = -8.6
    _, _, le, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("Pitot", (px, le - 0.05, pz), (px, le + 0.70, pz), 0.018,
                     exterior, metal, vertices=8)


def fuselage_surface_point(y, angle, offset=1.003):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.2 if sn >= 0.0 else 2.3
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(sn) ** power, sn)
    return x, y, z


def fuselage_side_x(y, z, side, offset=0.01):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    n, radius = (2.2, z_top - mid) if z >= mid else (2.3, mid - z_bottom)
    t = min(1.0, abs((z - mid) / max(radius, 1e-6)))
    x = width * (max(0.0, 1.0 - t**n) ** (1.0 / n))
    return side * (x + offset)


def build_cross_fuselage(name, y, z, side, exterior, mats):
    x = fuselage_side_x(y, z, side)
    xb = x + side * 0.005
    return [
        box(f"{name}_white_h", (x, y, z), (0.014, 0.78, 0.20), exterior, mats["cross_white"]),
        box(f"{name}_white_v", (x, y, z), (0.014, 0.20, 0.78), exterior, mats["cross_white"]),
        box(f"{name}_black_h", (xb, y, z), (0.014, 0.58, 0.11), exterior, mats["cross_black"]),
        box(f"{name}_black_v", (xb, y, z), (0.014, 0.11, 0.58), exterior, mats["cross_black"]),
    ]


def build_cross_wing(name, center_x, center_y, upper, exterior, mats):
    t = center_x / SPAN_HALF
    _, chord, le_y, _ = wing_planform(t)
    c = max(0.0, min(1.0, (le_y - center_y) / max(chord, 1e-6)))
    z = wing_point(t, c, upper)[2] + (0.014 if upper else -0.014)
    zb = z + (0.005 if upper else -0.005)
    # Tilt with the outer-panel dihedral so the plates sit on the skin.
    roll = (0.0, -math.copysign(WING_DIHEDRAL, center_x) if abs(center_x) > WING_BREAK_X else 0.0, 0.0)
    boxes = [
        box(f"{name}_white_h", (center_x, center_y, z), (0.95, 0.20, 0.012),
            exterior, mats["cross_white"]),
        box(f"{name}_white_v", (center_x, center_y, z), (0.20, 0.95, 0.012),
            exterior, mats["cross_white"]),
        box(f"{name}_black_h", (center_x, center_y, zb), (0.68, 0.11, 0.012),
            exterior, mats["cross_black"]),
        box(f"{name}_black_v", (center_x, center_y, zb), (0.11, 0.68, 0.012),
            exterior, mats["cross_black"]),
    ]
    for b in boxes:
        b.rotation_euler = roll
    return boxes


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for st in (1.10, 1.70, 2.40, 3.20, 4.20, 5.30, 6.40, 7.50, 8.60, 9.70, 10.80,
               11.80, 12.80):
        y = _y(st)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 24.0) for i in range(24)]
        tube_from_points(f"PanelFrame{y:.1f}", points, 0.014, exterior, line, resolution=0)
        rivet_strip(f"RivetsFrame{y:.1f}", points, exterior, line, radius=0.008)

    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5,
                  math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
        points = [fuselage_surface_point(_y(st), angle)
                  for st in stations(4.40, FUSELAGE_END_S - 0.15, 0.30)]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.012, exterior, line,
                         resolution=0)
        rivet_strip(f"RivetsLongitude{angle:.2f}", points, exterior, line, radius=0.008)

    for t in (-0.9, -0.7, -0.5, -0.3, -0.1, 0.1, 0.3, 0.5, 0.7, 0.9):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.012, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingRib{t:+.2f}{upper}", points, exterior, line, radius=0.008)
    for c in (0.20, 0.50, 0.80):
        for upper in (True, False):
            points = [wing_point(-0.95 + 1.90 * i / 14.0, c, upper) for i in range(15)]
            tube_from_points(f"WingSpan{c:.2f}{upper}", points, 0.012, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingSpan{c:.2f}{upper}", points, exterior, line, radius=0.008)



def build_markings(exterior, mats):
    """Balkenkreuz decals; built after the bakes so they do not bake as raised plates."""
    made = []
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        cy = _y(9.4)
        _, ctop, cbottom, _ = fuselage_station_at(cy)
        made += build_cross_fuselage(f"BalkenkreuzFuselage{suffix}", cy, 0.5 * (ctop + cbottom),
                             side, exterior, mats)
        le, te = WING.edges(6.6)
        made += build_cross_wing(f"BalkenkreuzWingTop{suffix}", side * 6.6, 0.5 * (le + te), True,
                         exterior, mats)
        made += build_cross_wing(f"BalkenkreuzWingBottom{suffix}", side * 6.6, 0.5 * (le + te), False,
                         exterior, mats)
    return made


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
    model_dir = os.path.join(root, "game", "assets", "aircraft", "ju88-a4", "model")
    source_dir = os.path.join(root, "art", "aircraft", "ju88-a4")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")

    texture_dir = os.path.join(model_dir, "textures")
    paint_path = os.path.join(texture_dir, "ju88_paint_albedo.png")
    if not os.path.exists(paint_path):
        # First build: the material needs an image to load before the bake
        # replaces it.
        import shutil
        shutil.copyfile(os.path.join(texture_dir, "ju88_camo_albedo.png"), paint_path)
    mats = {
        "airframe": image_material(
            "airframe", paint_path,
            os.path.join(texture_dir, "ju88_camo_normal.png"),
            roughness=0.60, metallic=0.04, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "ju88_camo_orm.png"),
        ),
        "metal": material("metal", (0.42, 0.44, 0.43), 0.34, 0.70),
        "dark": material("dark", (0.035, 0.040, 0.035), 0.84, 0.08),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "glass": material("glass", (0.10, 0.13, 0.14), 0.12, 0.0, alpha=0.42,
                          double_sided=True),
        "panel_line": material("panel_line", (0.030, 0.035, 0.030), 0.90, 0.02),
        # sRGB 226/226/220 and near-black, in linear.
        "cross_white": material("cross_white", (0.76, 0.76, 0.72), 0.62, 0.0,
                                double_sided=True),
        "cross_black": material("cross_black", (0.012, 0.012, 0.012), 0.70, 0.0,
                                double_sided=True),
        # RLM 70 Schwarzgrün spinners (sRGB 55/64/52).
        "spinner": material("spinner", (0.038, 0.052, 0.034), 0.55, 0.06),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.94, -0.56, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.56, 0.94, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.55, -0.10, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.10, 0.55, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_nacelles(exterior, mats)
    build_gear(exterior, mats["metal"], mats["tyre"])
    build_greenhouse(exterior, mats["glass"], mats["dark"])
    build_gondola(exterior, mats)
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(3.4), 0.9), exterior)

    consolidate(exterior)

    # One shared atlas for every textured airframe mesh, then the bakes: panel
    # lines -> normal map, ambient occlusion, and the projected paint scheme.
    detail = split_detail(bpy.data.objects.get("ExteriorStatic"))
    painted = [obj for obj in textured_objects(collection_objects(exterior))
               if obj is not detail]
    atlas_unwrap(painted)
    others = [obj for obj in collection_objects(exterior)
              if obj.type == "MESH" and obj not in painted and obj is not detail]
    uv_unwrap_all(others)
    bake_atlas_normal(painted, detail, os.path.join(texture_dir, "ju88_camo_normal.png"),
                      size=4096)
    ao_path = os.path.join(texture_dir, "ju88_camo_ao.png")
    bake_atlas_ao(painted, ao_path)
    attach_occlusion(mats["airframe"], ao_path)
    bake_paint(painted, "ju88-a4", paint_path, size=4096)
    weather(paint_path)
    albedo = bpy.data.images.get(os.path.basename(paint_path))
    if albedo is not None:
        albedo.reload()
        albedo.pack()

    # Decals after the bakes, joined into the static mesh (one draw call).
    markings = build_markings(exterior, mats)
    static = bpy.data.objects.get("ExteriorStatic")
    join_meshes("ExteriorStatic", [static] + markings, exterior)

    scene = bpy.context.scene
    scene["aircraft_id"] = "ju88-a4"
    scene["display_name"] = "Junkers Ju 88 A-4"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "A-4, Jumo 211, greenhouse nose, Bola gondola"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "ju88-a4.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = os.path.join(model_dir, "ju88-a4_lod0.glb")
    export_glb(glb_path, collection_objects(exterior))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
