"""Build the Messerschmitt Bf 110 G-4/R6 night-fighter blockout.

Tier-B AI aircraft: two DB 605B nacelles, long three-crew greenhouse, twin
fin/rudder endplates on the tailplane tips (the Bf 110's H-tail), flame-damper
exhausts, FuG 220 SN-2 "Hirschgeweih" nose array and the G-4/R6 forward armament.

The twin fins are read from the same 1943 plate: its front view draws two
vertical posts at the tailplane tips (+/-2.33 m) with the tailplane bar running
between their roots, and the side view draws the oval fin. The first pass read
the posts as propeller blades, erased them from the front mask and built one
central fin; the posts are 3-4 px wide and 27 px tall (0.10 x 0.88 m), far too
small for a 3.4 m prop disc, and the plan view's tail strips sit at the same
span station.

The airframe silhouette is lofted from the public-domain 1943 U.S. Navy
three-view (`art/aircraft/bf110-g4/blueprint.json`). Frame: Blender +Y nose,
+Z up, metres, origin at the sim CoG (tier B, no cockpit eye).

Run:

    blender --background --threads 6 --python tools/blender/build_bf110.py

`AIRCRAFT_FAST=1` skips the atlas and the bakes (shape loop). `BF110_BOUNDS=1`
prints the part bounding boxes used in the validation notes.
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

SPAN = 16.27
SPAN_HALF = SPAN / 2.0
LENGTH = 12.07                  # airframe; 13.05 m over the SN-2 array

# Tier B: origin at the real CoG. The wing/thrust line is at z = 0; the mains
# sit 1.75 m below it and the tail wheel 0.50 m below it, giving a 9 deg
# tail-down stance on the gear contacts in aircraft.json.
NOSE_Y = 4.00
NOSE_Z = 0.00
BP = Blueprint("bf110-g4", nose_y=NOSE_Y, thrust_z=NOSE_Z)
SIDE_DZ = BP.dz
print(f"blueprint dz = {SIDE_DZ:+.3f} m")


def _y(s: float) -> float:
    return NOSE_Y - s


def _side(z: float) -> float:
    return z + SIDE_DZ


# Sim gear contacts (aircraft.json): mains (forward 0.65 m, z down 1.75),
# tail (forward -7.20 m, z down 0.50). Visual wheels sit on the same line.
MAIN_WHEEL_S = 3.35
MAIN_WHEEL_R = 0.33
TAIL_WHEEL_S = 11.20
TAIL_WHEEL_R = 0.17


def ground_z(y: float) -> float:
    """Model Z of the wheel bottom at a Blender Y station (linear ground line)."""
    main_y = _y(MAIN_WHEEL_S)
    tail_y = _y(TAIL_WHEEL_S)
    return -1.75 + (y - main_y) * (-0.50 + 1.75) / (tail_y - main_y)


NOSE_END_S = 0.92        # windscreen base / canopy front
CANOPY_END_S = 5.45
FIN_LE_S = 10.35
RUDDER_HINGE_S = 11.68
FUSELAGE_END_S = 12.02
NACELLE_X = 2.42
NACELLE_Z = 0.00
SPINNER_TIP_S = 0.90
PROP_S = 1.42
PROP_RADIUS = 1.70

WING_ROOT_X = 0.55
WING_BREAK_X = 0.55
WING_Z0 = 0.30
WING_DIHEDRAL = math.radians(2.5)
WING_ROOT_THICKNESS = 0.155
WING_TIP_THICKNESS = 0.10

TAIL_ROOT_X = 0.35
TAIL_SPAN_HALF = 2.33
TAIL_Z0 = 0.60                  # tailplane sits on the rear-fuselage top line
TAIL_THICKNESS = 0.09

# Twin fins: the drawing's oval, mounted as endplates at the tailplane tips.
FIN_ROOT_Z = 0.55               # buried in the tailplane section
FIN_MID_X = TAIL_SPAN_HALF - 0.05   # outer face flush with the tailplane tip
FIN_SECTION_RATIO = 0.10
FIN_HINGE_FRACTION = 0.70

FUSELAGE_SEGMENTS = 30

DRAWING_TOP = Curve(BP.side_top_samples())


def stations(s0, s1, step):
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


# ---------------------------------------------------------------------------
# Fuselage
# ---------------------------------------------------------------------------

# The side mask's upper line is the canopy/greenhouse over 0.9-5.5 m and the fin
# over 10.8-12.0 m; the lower line is the nacelle/radiator over 0.9-5.5 m. The
# fuselage spine and belly are bridged under those windows and the canopy and
# nacelles are built as separate shells (playbook lesson 21). Aft of the canopy
# the raw line is the fuselage spine (0.84 m at s 6.0, 0.66 m at s 10.35), so
# the fin window continues that spine instead of following the fin's own LE rise.
FUSELAGE_TOP = Curve(
    BP.side_top_samples(),
    windows=[(_y(NOSE_END_S), _y(CANOPY_END_S)), (_y(FIN_LE_S), _y(FUSELAGE_END_S + 0.1))],
    anchors=[
        (_y(NOSE_END_S), 0.55), (_y(1.5), 0.62), (_y(2.0), 0.70),
        (_y(3.0), 0.78), (_y(4.0), 0.79), (_y(5.0), 0.79),
        (_y(CANOPY_END_S), 0.85),
        (_y(FIN_LE_S), 0.66), (_y(11.0), 0.645), (_y(11.7), 0.63),
        (_y(FUSELAGE_END_S), 0.60),
    ],
)
FUSELAGE_BOTTOM = Curve(
    BP.side_bottom_samples(),
    windows=[(_y(NOSE_END_S), _y(CANOPY_END_S))],
    anchors=[
        (_y(NOSE_END_S), -0.45), (_y(1.5), -0.48), (_y(2.2), -0.50),
        (_y(3.0), -0.47), (_y(4.0), -0.44), (_y(5.0), -0.41),
        (_y(5.6), -0.38),
    ],
)
FUSELAGE_HALF_WIDTH = Curve(
    BP.plan_half_width_samples(),
    windows=[(_y(2.20), _y(6.20)), (_y(10.30), _y(12.1))],
    anchors=[
        (_y(0.0), 0.05), (_y(0.3), 0.20), (_y(0.7), 0.38),
        (_y(1.2), 0.47), (_y(2.0), 0.52), (_y(3.0), 0.53),
        (_y(4.0), 0.52), (_y(5.0), 0.50), (_y(5.8), 0.47),
        (_y(6.2), 0.46),
        (_y(10.3), 0.27), (_y(11.0), 0.20), (_y(11.6), 0.12),
        (_y(FUSELAGE_END_S), 0.03),
    ],
)


def fuselage_station_at(y):
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.08)
    return width, top, bottom, bottom + 0.52 * (top - bottom)


def section_ring(y, scale=1.0, count=FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(y, width * scale, mid + (top - mid) * scale,
                       mid - (mid - bottom) * scale, count=count,
                       breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
                       n_upper=2.30, n_lower=2.45)


def build_fuselage(exterior, mat):
    rings = [section_ring(_y(st)) for st in stations(0.02, FUSELAGE_END_S, 0.16)]
    loft("Fuselage", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)


# ---------------------------------------------------------------------------
# Greenhouse canopy (three crew)
# ---------------------------------------------------------------------------

CANOPY_WIDTH = 0.42


def canopy_top(st):
    # The drawing's own upper line over the cockpit (the greenhouse roof),
    # tapering into the rear fuselage spine at the three-crew fairing.
    top = float(DRAWING_TOP(_y(st)))
    if st > 5.05:
        spine = float(FUSELAGE_TOP(_y(st)))
        f = min(1.0, (st - 5.05) / (CANOPY_END_S - 5.05))
        top = top + (spine - top) * f
    return top


def canopy_base(st):
    return float(FUSELAGE_TOP(_y(st))) - 0.035


def canopy_arch(y, half_width, top, base, count, exponent=2.4):
    power = 2.0 / exponent
    points = []
    for i in range(count + 1):
        theta = math.pi * i / count
        c, sn = math.cos(theta), math.sin(theta)
        points.append((half_width * math.copysign(abs(c) ** power, c), y,
                       base + (top - base) * abs(sn) ** power))
    return points


def build_canopy(exterior, glass, frame):
    sts = stations(NOSE_END_S, CANOPY_END_S, 0.16)
    facets = 10
    rings = []
    for st in sts:
        y = _y(st)
        top = max(canopy_top(st), canopy_base(st) + 0.03)
        f = min(1.0, max(0.0, (st - NOSE_END_S) / 0.55))
        width = CANOPY_WIDTH * (0.80 + 0.20 * f)
        if st > 4.7:
            width *= max(0.25, 1.0 - 0.75 * (st - 4.7) / (CANOPY_END_S - 4.7))
        rings.append(canopy_arch(y, width, top, canopy_base(st), facets))
    per = facets + 1
    verts = [v for ring in rings for v in ring]
    faces = [(i * per + j, i * per + j + 1, (i + 1) * per + j + 1, (i + 1) * per + j)
             for i in range(len(rings) - 1) for j in range(facets)]
    rear = len(verts)
    last = rings[-1]
    verts.append((0.0, last[0][1], sum(p[2] for p in last) / len(last)))
    base_i = (len(rings) - 1) * per
    faces += [(rear, base_i + j, base_i + j + 1) for j in range(facets)]
    mesh_object("Canopy", verts, faces, exterior, glass, smooth=True,
                split_angle_deg=50.0)

    # Bows: the drawing's many-pane greenhouse. Windscreen frame is doubled.
    for st in (0.96, 1.10, 1.32, 1.58, 1.88, 2.22, 2.60, 3.02, 3.50, 3.98, 4.50, 5.02):
        y = _y(st)
        top = canopy_top(st)
        base = canopy_base(st)
        width = CANOPY_WIDTH * (0.80 + 0.20 * min(1.0, (st - NOSE_END_S) / 0.55))
        if st > 4.7:
            width *= max(0.25, 1.0 - 0.75 * (st - 4.7) / (CANOPY_END_S - 4.7))
        tube_from_points(f"CanopyFrame{st:.2f}",
                         canopy_arch(y, width + 0.008, max(top, base + 0.03) + 0.008,
                                     base, 14),
                         0.018, exterior, frame, resolution=0)
    for k in (3, 5, 7):
        pts = []
        for st in sts:
            y = _y(st)
            top = max(canopy_top(st), canopy_base(st) + 0.03)
            base = canopy_base(st)
            width = CANOPY_WIDTH * (0.80 + 0.20 * min(1.0, (st - NOSE_END_S) / 0.55))
            if st > 4.7:
                width *= max(0.25, 1.0 - 0.75 * (st - 4.7) / (CANOPY_END_S - 4.7))
            pts.append(canopy_arch(y, width + 0.008, top + 0.008, base, facets)[k])
        tube_from_points(f"CanopyRail{k}", pts, 0.014, exterior, frame, resolution=0)
    for side in (-1.0, 1.0):
        pts = []
        for st in sts:
            y = _y(st)
            width = CANOPY_WIDTH * (0.80 + 0.20 * min(1.0, (st - NOSE_END_S) / 0.55))
            if st > 4.7:
                width *= max(0.25, 1.0 - 0.75 * (st - 4.7) / (CANOPY_END_S - 4.7))
            pts.append((side * width, y, canopy_base(st)))
        tube_from_points(f"CanopySill{'L' if side < 0 else 'R'}", pts, 0.016,
                         exterior, frame, resolution=0)


# ---------------------------------------------------------------------------
# Wing
# ---------------------------------------------------------------------------


def wing_z(x):
    return WING_Z0 + math.tan(WING_DIHEDRAL) * abs(x)


_WING_STATIONS = BP.planform(y_min=_y(6.10), y_max=_y(2.20), x_min=WING_ROOT_X)
WING = Planform(_WING_STATIONS, WING_ROOT_X, SPAN_HALF)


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
    yc, yt, theta = naca_offset(0.02, 0.35, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.2) * (abs(t) ** 1.5)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 28)]
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.2) * (abs(t) ** 1.5)
        section = []
        for cx, cz in airfoil_loop(0.02, 0.35, wing_thickness(t), count=26):
            dy = -cx * chord
            dz = cz * chord
            section.append((
                x,
                le_y + dy * math.cos(twist) - dz * math.sin(twist),
                z_center + dy * math.sin(twist) + dz * math.cos(twist),
            ))
        rings.append(section)
    loft("Wing", rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)


def build_wing_panel(name, t0, t1, exterior, mat, chord0=0.78, chord1=1.0):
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


# ---------------------------------------------------------------------------
# Nacelles, radiators, exhausts, propellers
# ---------------------------------------------------------------------------

NACELLE_TOP = Curve([(_y(s), z) for s, z in (
    (0.90, 0.40), (1.10, 0.50), (1.60, 0.56), (2.40, 0.58),
    (3.40, 0.56), (4.40, 0.52), (5.20, 0.44), (5.55, 0.36),
)])


def nacelle_bottom(st):
    """Lower cowl/radiator line from the drawing's side silhouette."""
    model = _side(BP.data["side"]["columns"][min(
        len(BP.data["side"]["columns"]) - 1,
        max(0, int(round(st / 0.05))))]["bottom"])
    if st < 1.0:
        return -0.10
    return model


def nacelle_ring(x, st, half_width, z_top, z_bottom, count=28):
    y = _y(st)
    zc = 0.5 * (z_top + z_bottom)
    zr = 0.5 * (z_top - z_bottom)
    return [(x + half_width * math.cos(2.0 * math.pi * i / count), y,
             zc + zr * math.sin(2.0 * math.pi * i / count)) for i in range(count)]


def build_nacelles(exterior, mats):
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X
        sts = stations(1.30, 5.50, 0.16)
        rings = []
        for st in sts:
            top = float(NACELLE_TOP(_y(st)))
            bottom = min(nacelle_bottom(st), top - 0.10)
            # The cowl lip tapers into the spinner over the first 0.45 m; the
            # drawing's plan tip is the spinner, not a full-width blunt ring.
            f = min(1.0, max(0.0, (st - 1.30) / 0.45))
            f = f * f * (3.0 - 2.0 * f)
            width = 0.30 + (0.47 - 0.30) * f
            # Taper the tail of the nacelle into the wing trailing edge.
            g = min(1.0, max(0.0, (st - 4.60) / 0.90))
            width *= 1.0 - 0.82 * g * g
            rings.append(nacelle_ring(x, st, width, top, bottom))
        loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
             cap_start=False, cap_end=True, split_angle_deg=36.0)
        # Dark cowl mouth behind the spinner.
        disc = [(x + 0.29 * math.cos(2.0 * math.pi * i / 24), _y(1.31),
                 0.12 + 0.44 * math.sin(2.0 * math.pi * i / 24))
                for i in range(24)]
        mesh_object(f"CowlMouth{suffix}", disc, [tuple(range(23, -1, -1))],
                    exterior, mats["dark"], smooth=False)

        # Radiator/coolant bath under the cowl: a dark intake mouth and a lip.
        mouth_top = -0.15
        mouth_bottom = nacelle_bottom(1.60)
        ring0 = nacelle_ring(x, 1.48, 0.34, mouth_top, mouth_bottom)
        ring1 = nacelle_ring(x, 1.58, 0.31, mouth_top - 0.02, mouth_bottom + 0.03)
        loft(f"RadiatorLip{suffix}", [ring0, ring1], exterior, mats["airframe"],
             cap_start=False, cap_end=False, split_angle_deg=50.0)
        zc = 0.5 * (mouth_top + mouth_bottom)
        zr = 0.5 * (mouth_top - mouth_bottom - 0.05)
        verts = [(x + 0.26 * math.cos(2.0 * math.pi * i / 24), _y(1.60),
                  zc + (zr / 0.29) * 0.26 * math.sin(2.0 * math.pi * i / 24))
                 for i in range(24)]
        mesh_object(f"RadiatorCore{suffix}", verts,
                    [tuple(range(23, -1, -1))], exterior, mats["dark"],
                    smooth=False)

        # DB 605B exhausts with the G-4 flame-damper shrouds: three stub
        # stacks per side, low on the nacelle.
        for side2 in (-1.0, 1.0):
            for i in range(3):
                st = 1.35 + 0.20 * i
                base = (x + side2 * 0.44, _y(st), -0.18)
                tip = (base[0] + side2 * 0.10, base[1] - 0.05, base[2] - 0.10)
                cylinder_between(f"Exhaust{suffix}{side2:+.0f}{i}", base, tip,
                                 0.040, exterior, mats["dark"], vertices=10)
                cylinder_between(f"FlameDamper{suffix}{side2:+.0f}{i}",
                                 (tip[0] - side2 * 0.09, tip[1] + 0.10, tip[2] + 0.09),
                                 (tip[0] + side2 * 0.02, tip[1] - 0.16, tip[2] - 0.04),
                                 0.052, exterior, mats["dark"], vertices=10)

        # Spinner and three-blade VDM propeller.
        spin_rings = []
        for st, radius in ((SPINNER_TIP_S, 0.015), (0.99, 0.09), (1.10, 0.17),
                           (1.26, 0.235), (1.40, 0.245), (1.44, 0.13)):
            spin_rings.append(nacelle_ring(x, st, radius, NACELLE_Z + radius,
                                           NACELLE_Z - radius, count=24))
        loft(f"Spinner{suffix}", spin_rings, exterior, mats["spinner"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)

        prop = empty(f"Propeller{suffix}", (x, _y(PROP_S), NACELLE_Z), exterior)
        all_verts = []
        all_faces = []
        for blade in range(3):
            angle = 2.0 * math.pi * blade / 3.0
            ca, sa = math.cos(angle), math.sin(angle)
            ring_indices = []
            for r in [0.28, 0.55, 0.90, 1.25, 1.55, 1.70]:
                chord = 0.22 + 0.16 * math.sin(math.pi * min(1.0, (r - 0.28) / 1.42))
                pitch = math.radians(44.0 - 24.0 * (r - 0.28) / 1.42)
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
        blades = mesh_object(f"PropellerBlades{suffix}", all_verts, all_faces,
                             exterior, mats["dark"], smooth=True, split_angle_deg=35.0)
        parent_keep(blades, prop)


# ---------------------------------------------------------------------------
# Tailplane, fin and rudder
# ---------------------------------------------------------------------------

_TAIL_STATIONS = BP.planform(y_min=_y(12.05), y_max=_y(10.25), x_min=TAIL_ROOT_X)
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, TAIL_SPAN_HALF)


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
    half = span_stations(TAIL_SPAN_HALF, 14)
    xs = [-x for x in reversed(half[1:])] + half
    rings = []
    for x in xs:
        le_y, te_y = tail_edges(x)
        chord = max(le_y - te_y, 0.004)
        zc = TAIL_Z0
        rings.append([(x, le_y - cx * chord, zc + cz * chord)
                      for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=20)])
    loft("Tailplane", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x0, x1 = side * 0.16, side * 0.95 * TAIL_SPAN_HALF
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        hinge = (x_mid, le_mid - 0.70 * (le_mid - te_mid), TAIL_Z0)
        rings = []
        for i in range(9):
            x = x0 + (x1 - x0) * i / 8.0
            le_y, te_y = tail_edges(x)
            chord = max(le_y - te_y, 0.004)
            hh = naca_offset(0.0, 0.4, TAIL_THICKNESS, 0.70)[1] * chord
            pts = ((x, le_y - 0.70 * chord, TAIL_Z0 + hh + 0.003),
                   (x, te_y, TAIL_Z0 + 0.002),
                   (x, te_y, TAIL_Z0 - 0.002),
                   (x, le_y - 0.70 * chord, TAIL_Z0 - hh - 0.003))
            rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in pts])
        obj = loft(f"Elevator{suffix}", rings, exterior, mat, cap_start=True,
                   cap_end=True, split_angle_deg=32.0)
        obj.location = hinge

    build_fins(exterior, mat)


def fin_outline():
    """The drawing's fin oval in the side view: (z, le_y, te_y), root -> tip.

    Only rows above the rear-fuselage spine are read (below it the side-view run
    is the tail cone, which would give the fin the fuselage's leading edge). The
    lowest drawn row is the fin's root chord; a synthetic station below it embeds
    the fin in the tailplane section so the junction has no floating gap.
    """
    rows = []
    for row in BP.data["side"]["rows"]:
        z = row["z"] + SIDE_DZ
        if z < 0.63:
            continue
        for s_le, s_te in row["runs"]:
            le, te = BP.y(s_le), BP.y(s_te)
            if le <= _y(10.70) + 0.02 and te >= _y(12.05) - 0.02 and le - te > 0.03:
                rows.append((z, le, te))
                break
    rows.sort()
    le = smooth([(z, a) for z, a, _ in rows], 1)
    te = smooth([(z, b) for z, _, b in rows], 1)
    rows = [(z, le[i][1], te[i][1]) for i, (z, _, _) in enumerate(rows)]
    return [(FIN_ROOT_Z, rows[0][1], rows[0][2])] + rows


def fin_station(outline, z):
    if z <= outline[0][0]:
        return outline[0][1], outline[0][2]
    for (z0, le0, te0), (z1, le1, te1) in zip(outline, outline[1:]):
        if z <= z1:
            f = (z - z0) / max(z1 - z0, 1e-6)
            return le0 + (le1 - le0) * f, te0 + (te1 - te0) * f
    return outline[-1][1], outline[-1][2]


def build_fins(exterior, mat):
    """Two fin/rudder endplates on the tailplane tips (Bf 110 H-tail).

    The oval is the drawing's own side-view outline: root chord s 10.78-11.99 at
    z 0.645, tip s 11.46-11.55 at z 1.525, 0.10 t/c section. The plate's outer
    face is flush with the tailplane tip (x +/-2.33 m); the front view's posts
    are 3-4 px wide (0.10-0.13 m) at the same span station.
    """
    outline = fin_outline()
    top_z = outline[-1][0]
    hinge_z = 0.5 * (FIN_ROOT_Z + top_z)
    hinge = empty("Rudder", (0.0, _y(RUDDER_HINGE_S), hinge_z), exterior)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * FIN_MID_X
        levels = [FIN_ROOT_Z + (top_z - FIN_ROOT_Z)
                  * math.sin(0.5 * math.pi * i / 16.0) for i in range(17)]
        fin_rings, rudder_rings = [], []
        for z in levels:
            le_y, te_y = fin_station(outline, z)
            chord = max(le_y - te_y, 0.02)
            hf = FIN_HINGE_FRACTION

            def point(xc, sign, le=le_y, c=chord, zz=z):
                return (x + sign * naca_offset(0.0, 0.4, FIN_SECTION_RATIO, xc)[1] * c,
                        le - xc * c, zz)

            fin_xs = [hf * 0.5 * (1.0 - math.cos(math.pi * i / 12.0)) for i in range(13)]
            rud_xs = [hf + (1.0 - hf) * i / 8.0 for i in range(9)]
            fin_rings.append([point(xc, 1.0) for xc in fin_xs]
                             + [point(xc, -1.0) for xc in reversed(fin_xs[1:])])
            rudder_rings.append([(p[0], p[1] - _y(RUDDER_HINGE_S), p[2] - hinge_z)
                                 for p in ([point(xc, 1.0) for xc in rud_xs]
                                           + [point(xc, -1.0) for xc in reversed(rud_xs[:-1])])])
        loft(f"Fin{suffix}", fin_rings, exterior, mat, cap_start=True, cap_end=True,
             split_angle_deg=32.0)
        rudder = loft(f"Rudder{suffix}", rudder_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=32.0)
        rudder.location = hinge.location
        parent_keep(rudder, hinge)


# ---------------------------------------------------------------------------
# Gear
# ---------------------------------------------------------------------------


def build_gear(exterior, metal, tyre):
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X
        wy = _y(MAIN_WHEEL_S)
        wz = ground_z(wy) + MAIN_WHEEL_R
        top_z = -0.60
        pivot = empty(f"GearMain{suffix}", (x, _y(3.60), top_z), exterior)
        parts = [
            cylinder_between(f"GearLeg{suffix}", (x, _y(3.60), top_z),
                             (x, wy, wz), 0.072, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (x - 0.16, wy, wz),
                             (x + 0.16, wy, wz), 0.045, exterior, metal, vertices=10),
            cylinder(f"GearWheel{suffix}", (x, wy, wz), MAIN_WHEEL_R, 0.22,
                     exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=28),
            cylinder(f"GearHub{suffix}", (x, wy, wz), 0.15, 0.23,
                     exterior, metal, axis=(1.0, 0.0, 0.0), vertices=18),
        ]
        for part in parts:
            parent_keep(part, pivot)

    ty = _y(TAIL_WHEEL_S)
    tz = ground_z(ty) + TAIL_WHEEL_R
    tail_top = float(FUSELAGE_BOTTOM(ty + 0.25)) + 0.06
    tail_pivot = empty("GearTail", (0.0, ty + 0.25, tail_top), exterior)
    tail_parts = [
        cylinder_between("GearTailLeg", (0.0, ty + 0.25, tail_top),
                         (0.0, ty, tz), 0.045, exterior, metal),
        cylinder("GearTailWheel", (0.0, ty, tz), TAIL_WHEEL_R, 0.10,
                 exterior, tyre, axis=(1.0, 0.0, 0.0), vertices=18),
    ]
    for part in tail_parts:
        parent_keep(part, tail_pivot)


# ---------------------------------------------------------------------------
# Details: radar, guns, antenna, pitot
# ---------------------------------------------------------------------------


RADAR_ROOT_S = 0.18             # nose-cone station of the four mast roots
RADAR_STRUT_FORWARD = 0.20      # short strut from the skin to the nose tip
RADAR_MAST_FORWARD = 0.83       # mast projection ahead of the strut base
RADAR_MAST_RADIAL = 0.42        # 45 deg splay in the front view
RADAR_DIPOLE_LEN = 0.19
RADAR_DIPOLE_SPLAY_DEG = 18.0


def radar_roots():
    """The four mast roots on the nose skin, at 45/135/225/315 deg."""
    y = _y(RADAR_ROOT_S)
    return [fuselage_surface_point(y, math.radians(a), offset=0.999)
            for a in (45.0, 135.0, 225.0, 315.0)]


def build_radar(exterior, mats):
    """FuG 220b SN-2 'Hirschgeweih': four masts in two pairs (upper/lower),
    splayed 45 deg in the front view, on short struts from the nose cone, with
    the dipole forks ahead of the nose tip.

    The array mounts on the nose tip, not at canopy height: the four roots sit
    on the fuselage skin at s 0.18 m, the struts run forward to the nose-tip
    station and the 0.83 m masts carry the dipoles 1.03 m ahead of the nose
    (overall length 13.05 m, published 13.05 m over the array). No FuG 212 C-1
    centre set on 730301 (RAF Museum fit).
    """
    root = empty("Radar", (0.0, NOSE_Y, NOSE_Z), exterior)
    parts = []
    for angle_deg, p0 in zip((45.0, 135.0, 225.0, 315.0), radar_roots()):
        ang = math.radians(angle_deg)
        radial = (math.cos(ang), math.sin(ang))
        base = (p0[0] + 0.02 * radial[0],
                p0[1] + RADAR_STRUT_FORWARD,
                p0[2] + 0.02 * radial[1])
        parts.append(cylinder_between(f"RadarStrut{angle_deg:.0f}", p0, base,
                                      0.018, exterior, mats["metal"], vertices=8))
        tip = (base[0] + RADAR_MAST_RADIAL * radial[0],
               base[1] + RADAR_MAST_FORWARD,
               base[2] + RADAR_MAST_RADIAL * radial[1])
        parts.append(cylinder_between(f"RadarMast{angle_deg:.0f}", base, tip,
                                      0.014, exterior, mats["metal"], vertices=8))
        tangent = (-radial[1], radial[0])
        splayed = math.radians(RADAR_DIPOLE_SPLAY_DEG)
        for sign in (-1.0, 1.0):
            end = (tip[0] + sign * math.sin(splayed) * RADAR_DIPOLE_LEN * tangent[0],
                   tip[1] + math.cos(splayed) * RADAR_DIPOLE_LEN,
                   tip[2] + sign * math.sin(splayed) * RADAR_DIPOLE_LEN * tangent[1])
            parts.append(cylinder_between(f"RadarDipole{angle_deg:.0f}{sign:+.0f}",
                                          tip, end, 0.011, exterior,
                                          mats["metal"], vertices=8))
    for part in parts:
        parent_keep(part, root)


def build_guns(exterior, mats):
    # G-4/R6: 2 x MG 151/20 above, 2 x MK 108 below, fused into the nose.
    # Barrels start inside the fuselage (s 0.85) and reach 0.14 m past the nose
    # tip, so the four muzzles sit in the nose cone's front face; the first pass
    # put them at +/-0.20..0.26 m, outside the 0.09 m nose half-width, and the
    # barrels floated beside the nose (seen in the nose close-up).
    for i, (dx, dz, r) in enumerate(((-0.11, 0.18, 0.030), (0.11, 0.18, 0.030),
                                     (-0.13, -0.02, 0.045), (0.13, -0.02, 0.045))):
        y0 = _y(0.85)
        y1 = _y(-0.14)
        cylinder_between(f"NoseGun{i}", (dx, y0, dz), (dx, y1, dz), r,
                         exterior, mats["dark"], vertices=10)
    # Rear MG 81Z in the gunner's station, firing aft over the canopy.
    for dx in (-0.06, 0.06):
        cylinder_between(f"RearGun{dx:+.2f}", (dx, _y(4.55), 0.84),
                         (dx, _y(5.15), 0.90), 0.018, exterior,
                         mats["dark"], vertices=8)


def build_details(exterior, mats):
    # Whip aerial behind the canopy (the drawing's mast) and the pitot.
    my = _y(4.85)
    cylinder_between("AntennaMast", (0.0, my, float(FUSELAGE_TOP(my)) - 0.03),
                     (0.0, my - 0.12, float(FUSELAGE_TOP(my)) + 0.46),
                     0.012, exterior, mats["dark"], vertices=8)
    px = -6.9
    _, _, le, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("Pitot", (px, le - 0.04, pz), (px, le + 0.62, pz), 0.016,
                     exterior, mats["metal"], vertices=8)


# ---------------------------------------------------------------------------
# Panel lines
# ---------------------------------------------------------------------------


def fuselage_surface_point(y, angle, offset=1.003):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.30 if sn >= 0.0 else 2.45
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(sn) ** power, sn)
    return x, y, z


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for st in (1.30, 1.75, 2.30, 3.10, 4.00, 4.90, 5.80, 6.80, 7.80, 8.80,
               9.80, 10.70, 11.50):
        y = _y(st)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 26.0) for i in range(26)]
        tube_from_points(f"PanelFrame{st:.2f}", points, 0.010, exterior, line, resolution=0)
        rivet_strip(f"RivetsFrame{st:.2f}", points, exterior, line, radius=0.006)
    for angle in (0.0, math.pi * 0.5, math.pi, math.pi * 1.5,
                  math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
        points = [fuselage_surface_point(_y(st), angle)
                  for st in stations(2.00, 11.20, 0.30)]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.009, exterior, line,
                         resolution=0)
        rivet_strip(f"RivetsLongitude{angle:.2f}", points, exterior, line, radius=0.006)
    for t in (-0.9, -0.7, -0.5, -0.3, -0.1, 0.1, 0.3, 0.5, 0.7, 0.9):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingRib{t:+.2f}{upper}", points, exterior, line,
                        radius=0.006)
    for c in (0.25, 0.55, 0.82):
        for upper in (True, False):
            points = [wing_point(-0.94 + 1.88 * i / 16.0, c, upper) for i in range(17)]
            tube_from_points(f"WingSpan{c:.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingSpan{c:.2f}{upper}", points, exterior, line,
                        radius=0.006)


# ---------------------------------------------------------------------------
# Helpers and assembly
# ---------------------------------------------------------------------------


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
    roots = ["PropellerL", "PropellerR", "AileronL", "AileronR", "FlapL", "FlapR",
             "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
             "GearMainL", "GearMainR", "GearTail", "Radar"]
    for name in roots:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            protected.update(id(part) for part in descendants(obj))
    static = [obj for obj in collection_objects(exterior)
              if obj.type == "MESH" and id(obj) not in protected]
    join_meshes("ExteriorStatic", static, exterior)


def report_radar_roots():
    """Distance from each mast root to the built fuselage skin (BVH, mm)."""
    import mathutils
    from mathutils.bvhtree import BVHTree
    obj = bpy.data.objects.get("Fuselage")
    if obj is None:
        return
    bvh = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())
    for angle_deg, p in zip((45.0, 135.0, 225.0, 315.0), radar_roots()):
        loc, normal, index, dist = bvh.find_nearest(mathutils.Vector(p))
        print(f"RADAR root {angle_deg:5.0f} deg ({p[0]:+.3f}, {p[1]:+.3f}, {p[2]:+.3f}) m: "
              f"fuselage skin gap {dist * 1000.0:.2f} mm")


def print_bounds():
    import mathutils
    for name in ("Fuselage", "Canopy", "Wing", "NacelleL", "NacelleR",
                 "Tailplane", "FinL", "FinR", "RudderL", "RudderR",
                 "PropellerL", "PropellerR",
                 "GearMainL", "GearMainR", "GearTail", "Radar"):
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != "MESH":
            continue
        pts = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
        lo = [min(p[i] for p in pts) for i in range(3)]
        hi = [max(p[i] for p in pts) for i in range(3)]
        print(f"BOUNDS {name}: x {lo[0]:.3f}..{hi[0]:.3f} ({hi[0]-lo[0]:.3f}) "
              f"y {lo[1]:.3f}..{hi[1]:.3f} ({hi[1]-lo[1]:.3f}) "
              f"z {lo[2]:.3f}..{hi[2]:.3f} ({hi[2]-lo[2]:.3f})")


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "bf110-g4", "model")
    source_dir = os.path.join(root, "art", "aircraft", "bf110-g4")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "bf110_g4_paint_albedo.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))
    if not os.path.exists(paint_path):
        placeholder = bpy.data.images.new("bf110_g4_paint_placeholder", 8, 8)
        placeholder.pixels = [0.50, 0.54, 0.58, 1.0] * 64
        placeholder.filepath_raw = paint_path
        placeholder.file_format = "PNG"
        placeholder.save()

    mats = {
        "airframe": image_material(
            "airframe", paint_path,
            os.path.join(texture_dir, "bf110_g4_camo_normal.png"),
            roughness=0.62, metallic=0.03, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "bf110_g4_camo_orm.png")),
        "metal": material("metal", (0.42, 0.44, 0.43), 0.34, 0.70),
        "dark": material("dark", (0.032, 0.035, 0.032), 0.85, 0.08),
        "tyre": material("tyre", (0.025, 0.025, 0.025), 0.95, 0.0),
        "glass": material("glass", (0.09, 0.12, 0.13), 0.10, 0.0, alpha=0.38,
                          double_sided=True),
        "panel_line": material("panel_line", (0.030, 0.032, 0.030), 0.82, 0.04),
        "frame": material("frame", (0.055, 0.060, 0.058), 0.58, 0.22),
        "spinner": material("spinner", (0.045, 0.050, 0.045), 0.52, 0.12),
    }

    build_fuselage(exterior, mats["airframe"])
    build_canopy(exterior, mats["glass"], mats["frame"])
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.94, -0.55, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.55, 0.94, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.54, -0.10, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.10, 0.54, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_nacelles(exterior, mats)
    build_gear(exterior, mats["metal"], mats["tyre"])
    build_guns(exterior, mats)
    build_radar(exterior, mats)
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(4.6), 1.0), exterior)

    if os.environ.get("BF110_BOUNDS"):
        print_bounds()
    report_radar_roots()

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
                          os.path.join(texture_dir, "bf110_g4_camo_normal.png"),
                          size=4096, cage_extrusion=0.015, max_ray_distance=0.03)
        ao_path = os.path.join(texture_dir, "bf110_g4_camo_ao.png")
        bake_atlas_ao(painted, ao_path)
        attach_occlusion(mats["airframe"], ao_path)
        bake_paint(painted, "bf110-g4", paint_path, size=4096)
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
    scene["aircraft_id"] = "bf110-g4"
    scene["display_name"] = "Messerschmitt Bf 110 G-4/R6"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    scene["model_variant"] = ("G-4/R6, DB 605B, three-crew greenhouse, twin fins, "
                              "FuG 220b SN-2, no Schrage Musik")

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "bf110-g4.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = os.path.join(model_dir, "bf110-g4_lod0.glb")
    export_glb(glb_path, collection_objects(exterior))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
