"""Republic P-47D-25-RE Thunderbolt (R-2800-59, bubble canopy, wide-track gear).

Run:

    blender --background --threads 6 --python tools/blender/build_p47d.py

Outputs:

    game/assets/aircraft/p47d-25/model/p47d-25_lod0.glb
    art/aircraft/p47d-25/p47d-25.blend

The outlines come from `art/aircraft/p47d-25/profiles.json`, traced from the
public-domain USAAF AN 01-65BC-2 general-arrangement 3-view (page 3, revised
25 November 1944) by `tools/blueprint_clean.py` + `tools/blueprint_extract.py`.
The sheet is the P-47B/C/D razorback arrangement; the D-25 delta is the bubble
canopy and cut-down rear fuselage, built here from the D-25 arrangement, while
the wing, tailplane, fin (no dorsal fillet on the D-25), cowl, gear and the
11.00 m length are unchanged. Paint is data in `art/aircraft/p47d-25/scheme.json`.
Check the shape with `tools/blueprint_score.py --aircraft p47d-25`. For shape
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
    box,
    collection_objects,
    cylinder,
    cylinder_between,
    descendants,
    export_glb,
    gauge_needle,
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
# Dimensions (metres, Blender frame: +Y nose, +Z up, origin at CoG)
# ---------------------------------------------------------------------------

SPAN = 12.42
SPAN_HALF = SPAN / 2.0
LENGTH = 11.00

# The drawing fixes the outlines; the frame needs the spinner tip Y and the
# thrust-line Z. The eye is fixed at (0, -0.05, 0.72) in Main.cs: the D-25
# canopy top is 1.69 m above the thrust line in the drawing, so the thrust line
# sits 0.72 m below the origin and the canopy top 0.25 m above the eye.
SPINNER_TIP_Y = 4.45
THRUST_Z = -0.72
BP = Blueprint("p47d-25", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a height measured from the thrust line in the drawing."""
    return THRUST_Z + rel


def _pz(z_profile: float) -> float:
    """Model Z of a drawing-profile height (relative to the view centre).

    `Blueprint` shifts the sampled curves by `BP.dz`; hand-written anchors in
    this file are given in the same profile frame and need the same shift.
    """
    return z_profile + BP.dz


# Drawing stations (metres aft of the spinner tip).
SPINNER_BACK_S = 0.62
PROP_S = 0.38
WINDSCREEN_S = 3.55
CANOPY_REAR_S = 5.55
MAST_S = 6.30
FIN_LE_S = 8.60
RUDDER_HINGE_S = 10.30
FUSELAGE_END_S = 10.95
SILL_Z = _pz(0.38)

# The drawing's canopy silhouette is replaced by the cut-down D-25 deck and the
# bubble; the wing/tailplane/fin outlines stay as drawn.
FUSELAGE_TOP = BP.top_curve(
    # The window runs to the tail end: aft of the fin leading edge the side
    # mask's top is the fin, not the fuselage.
    windows=[(_y(3.30), _y(FUSELAGE_END_S + 0.30))],
    anchors=[(_y(3.15), _pz(0.38)), (_y(3.55), SILL_Z), (_y(4.20), _pz(0.34)),
             (_y(5.55), _pz(0.33)), (_y(6.40), _pz(0.28)), (_y(7.40), _pz(0.19)),
             (_y(8.30), _pz(0.10)), (_y(FIN_LE_S), _pz(0.10)),
             (_y(9.50), _pz(0.08)), (_y(FUSELAGE_END_S), _pz(0.02))],
    radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(
    # Anchored over the whole length: the raw side-mask belly picks up the
    # drawing's ground line and leader ink around s = 8 m as hanging lobes.
    windows=[(_y(1.2), _y(11.2))],
    anchors=[(_y(1.10), _pz(-1.16)), (_y(2.00), _pz(-1.60)), (_y(3.00), _pz(-1.68)),
             (_y(4.00), _pz(-1.72)), (_y(5.00), _pz(-1.71)), (_y(6.00), _pz(-1.63)),
             (_y(7.00), _pz(-1.44)), (_y(8.00), _pz(-1.20)), (_y(9.00), _pz(-1.12)),
             (_y(10.00), _pz(-0.86)), (_y(FUSELAGE_END_S), _pz(-0.60))],
    radius=2)
# The top-view half-width is the wing span at the wing and the tailplane span
# at the tail, so the whole fuselage width comes from the anchors.
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(0.0), _y(FUSELAGE_END_S + 0.30))],
    anchors=[(_y(0.62), 0.10), (_y(1.00), 0.60), (_y(1.50), 0.63),
             (_y(2.00), 0.65), (_y(3.00), 0.66), (_y(4.00), 0.63),
             (_y(5.00), 0.61), (_y(6.00), 0.58), (_y(7.00), 0.53),
             (_y(8.00), 0.47), (_y(9.00), 0.40), (_y(10.00), 0.27),
             (_y(FUSELAGE_END_S), 0.07)],
    radius=2)
CANOPY_TOP_POINTS = [(3.55, 0.42), (3.85, 0.78), (4.20, 0.98), (4.55, 1.03),
                     (4.95, 0.97), (5.30, 0.74), (5.55, 0.44)]


def canopy_top(y: float) -> float:
    s = BP.s(y)
    points = CANOPY_TOP_POINTS
    if s <= points[0][0]:
        return _pz(points[0][1])
    if s >= points[-1][0]:
        return _pz(points[-1][1])
    for (s0, z0), (s1, z1) in zip(points, points[1:]):
        if s0 <= s <= s1:
            return _pz(z0 + (z1 - z0) * (s - s0) / (s1 - s0))
    raise AssertionError("unreachable")

FUSELAGE_SEGMENTS = 34

# Low wing with 6 degrees dihedral (published; the card's front view is drawn
# with the opposite slope, so the front IoU is reported, not used to bend it).
# The planform is the drawing's ellipse; start the sampled stations outboard of
# the fuselage (x = 1.0 m) where the wing LE/TE are clean, then let Planform
# carry that root chord to the centre line (9 ft 2 in = 2.79 m).
WING_ROOT_Z = _z(-0.23)
WING_DIHEDRAL = math.radians(6.0)
WING_ROOT_THICKNESS = 0.15
WING_TIP_THICKNESS = 0.09
WING_CAMBER = 0.02
WING_ROOT_X = 1.00
WING = Planform(BP.planform(y_min=_y(5.45), y_max=_y(2.20), x_min=WING_ROOT_X),
                WING_ROOT_X, SPAN_HALF)

# Tailplane: drawing's elliptical planform, thin (10% chord).
TAIL_Z = -0.45
TAIL_THICKNESS = 0.10
_TAIL_STATIONS = BP.planform(y_min=_y(10.95), y_max=_y(8.65), x_min=0.10)
TAIL = Planform(_TAIL_STATIONS, 0.10, max(x for x, _, _ in _TAIL_STATIONS))
# The drawing's tailplane half-span is 16 ft 0 3/32 in = 4.88 m; the spanwise
# sampler also catches the 9 ft 2 in chord leader outboard of the tip, so cap it.
TAIL_SPAN_HALF = 2.44

PROP_Y = _y(PROP_S)
PROP_RADIUS = 1.855

# Main gear contacts (aircraft.json: x forward +1.45, y +-2.75, z down 2.805).
MAIN_GEAR_Y = 0.55
MAIN_GEAR_X = 2.75
MAIN_WHEEL_Z = -2.805 + 0.43
TAIL_GEAR_Y = -5.25
TAIL_WHEEL_Z = -1.60 + 0.16


# ---------------------------------------------------------------------------
# Fuselage
# ---------------------------------------------------------------------------


def upper_exponent(y: float) -> float:
    """Round cowl crown, flatter deck behind the cockpit."""
    s = BP.s(y)
    if s < 2.6:
        return 2.15
    inside = min(s - 5.55, (8.80 - s))
    f = max(0.0, min(1.0, inside / 0.8))
    return 2.6 + f * (3.4 - 2.6)


def fuselage_station_at(y: float):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    s = BP.s(y)
    # The R-2800 cowl is a deep oval; the rear fuselage settles to mid-depth.
    blend = min(1.0, max(0.0, (s - 1.8) / 2.8))
    breadth = _z(-0.05) + blend * (0.5 * (top + bottom) - _z(-0.05))
    breadth = min(max(breadth, bottom + 0.22 * (top - bottom)),
                  bottom + 0.78 * (top - bottom))
    return width, top, bottom, breadth


def section_ring(y: float, segments: int = FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(y, width, top, bottom, count=segments,
                       breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
                       n_upper=upper_exponent(y), n_lower=2.2)


def fuselage_ys(y_start: float, y_end: float, step: float = 0.15) -> list[float]:
    count = max(2, int(math.ceil(abs(y_start - y_end) / step)) + 1)
    return [y_start + (y_end - y_start) * i / (count - 1) for i in range(count)]


def build_fuselage(exterior, mat):
    front_y = _y(SPINNER_BACK_S)
    end_y = _y(FUSELAGE_END_S)
    loft("FuselageFront", [section_ring(y) for y in fuselage_ys(front_y, 1.25)],
         exterior, mat, cap_start=True, cap_end=False, split_angle_deg=32.0)
    loft("FuselageCenter", [section_ring(y) for y in fuselage_ys(1.25, -1.30)],
         exterior, mat, cap_start=False, cap_end=False, split_angle_deg=32.0)
    loft("FuselageRear", [section_ring(y) for y in fuselage_ys(-1.30, end_y)],
         exterior, mat, cap_start=False, cap_end=True, split_angle_deg=32.0)


def fuselage_surface_point(y, angle, offset=1.003):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, s = math.cos(angle), math.sin(angle)
    n = upper_exponent(y) if s >= 0.0 else 2.2
    power = 2.0 / n
    radius = (z_top - mid) if s >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(s) ** power, s)
    return x, y, z


def fuselage_side_x(y, z, side, offset=0.008):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = upper_exponent(y), max(1e-6, z_top - mid)
    else:
        n, radius = 2.2, max(1e-6, mid - z_bottom)
    t = min(1.0, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t**n) ** (1.0 / n))
    return side * (x + offset)


# ---------------------------------------------------------------------------
# Wing and tail
# ---------------------------------------------------------------------------


def wing_planform(t):
    """Return (x, chord, leading-edge y, centre z) for span fraction t in [-1, 1]."""
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    a = abs(t)
    if a > 0.97:
        mid = 0.5 * (le_y + te_y)
        f = math.sqrt(max(0.0, 1.0 - ((a - 0.97) / 0.03) ** 2))
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    chord = max(le_y - te_y, 0.004)
    z = WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_ROOT_X)
    return x, chord, le_y, z


def wing_thickness(t):
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t, chord_fraction, upper):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, theta = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.5) * (abs(t) ** 1.4)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def wing_lower_z(x, y):
    t = max(-1.0, min(1.0, x / SPAN_HALF))
    _, chord, le_y, _ = wing_planform(t)
    c = max(0.0, min(1.0, (le_y - y) / max(chord, 1e-6)))
    return wing_point(t, c, upper=False)[2]


def wing_upper_z(x, y):
    t = max(-1.0, min(1.0, x / SPAN_HALF))
    _, chord, le_y, _ = wing_planform(t)
    c = max(0.0, min(1.0, (le_y - y) / max(chord, 1e-6)))
    return wing_point(t, c, upper=True)[2]


def build_wing(exterior, mat):
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 24)]
    span = [-t for t in reversed(half[1:])] + half
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.5) * (abs(t) ** 1.4)
        section = []
        for cx, cz in airfoil_loop(WING_CAMBER, 0.4, wing_thickness(t), count=22):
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
        eps = 0.006
        rings.append([
            (upper0[0] - hinge[0], upper0[1] - hinge[1], upper0[2] - hinge[2] + eps),
            (upper1[0] - hinge[0], upper1[1] - hinge[1], upper1[2] - hinge[2] + eps),
            (lower1[0] - hinge[0], lower1[1] - hinge[1], lower1[2] - hinge[2] - eps),
            (lower0[0] - hinge[0], lower0[1] - hinge[1], lower0[2] - hinge[2] - eps),
        ])
    obj = loft(name, rings, exterior, mat, cap_start=True, cap_end=True,
               split_angle_deg=32.0)
    obj.location = hinge


def tail_edges(x):
    le_y, te_y = TAIL.edges(x)
    a = abs(x) / TAIL_SPAN_HALF
    if a > 0.96:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.04)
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
        rings.append([(x, le_y - cx * chord, TAIL_Z + cz * chord)
                      for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=16)])
    loft("Tailplane", rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x0, x1 = side * 0.12, side * 0.95 * TAIL_SPAN_HALF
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
        obj = loft(f"Elevator{suffix}", rings, exterior, mat, cap_start=True, cap_end=True,
                   split_angle_deg=32.0)
        obj.location = hinge


def build_fin(exterior, mat):
    """Swept fin and rudder sharing the drawing's hinge line; no D-25 fillet."""
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = -0.20
    rows = []
    for row in BP.data["side"]["rows"]:
        z = row["z"] + BP.dz
        best = None
        for s_le, s_te in row["runs"]:
            # The fin/rudder is the widest run whose leading edge is in the fin
            # station range. Without the s_le test the centre-line fuselage run
            # (s_le ~0.6, s_te ~10.8) wins and the fin is lofted from the nose.
            if s_le > FIN_LE_S - 0.5 and s_te > RUDDER_HINGE_S + 0.05:
                if best is None or (s_te - s_le) > (best[1] - best[0]):
                    best = (s_le, s_te)
        if best is not None:
            rows.append((z, best[0], best[1]))
    rows.sort()
    rows = [r for r in rows if r[0] >= root_z]
    # The fin is swept with a rounded top: its leading edge only moves aft with
    # height. Stray ink in the top rows otherwise pulls the LE forward into a horn.
    monotonic = []
    for z, s_le, s_te in rows:
        if monotonic:
            s_le = max(s_le, monotonic[-1][1])
            s_te = min(s_te, monotonic[-1][2]) if z > rows[-1][0] - 0.35 else s_te
        monotonic.append((z, s_le, max(s_te, s_le + 0.02)))
    rows = monotonic
    top_z = rows[-1][0]
    zs = [r[0] for r in rows]

    def at(z):
        if z <= zs[0]:
            return rows[0][1], rows[0][2]
        if z >= zs[-1]:
            return rows[-1][1], rows[-1][2]
        i = max(0, min(len(rows) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
        f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
        s_le = rows[i][1] + (rows[i + 1][1] - rows[i][1]) * f
        s_te = rows[i][2] + (rows[i + 1][2] - rows[i][2]) * f
        return s_le, s_te

    stations = []
    for i in range(18):
        z = root_z + (top_z - root_z) * math.sin(0.5 * math.pi * i / 18.0)
        s_le, s_te = at(z)
        stations.append((z, _y(s_le), _y(s_te)))
    stations.append((top_z, hinge_y + 0.005, hinge_y - 0.005))

    hinge_z = 0.5 * (root_z + top_z)
    fin_rings = []
    rudder_rings = []
    for z, le_y, te_y in stations:
        le_y = max(le_y, hinge_y + 0.005)
        te_y = min(te_y, hinge_y - 0.005)
        chord = le_y - te_y
        hinge_fraction = (le_y - hinge_y) / chord
        thickness = 0.11 if z < 2.0 else 0.11 - 0.05 * (z - 2.0) / max(top_z - 2.0, 1e-6)

        def point(x, sign):
            return (sign * naca_offset(0.0, 0.4, thickness, x)[1] * chord, le_y - x * chord, z)

        fin_xs = [hinge_fraction * 0.5 * (1.0 - math.cos(math.pi * i / 13.0)) for i in range(14)]
        rudder_xs = [hinge_fraction + (1.0 - hinge_fraction) * i / 9.0 for i in range(10)]
        fin_rings.append([point(x, 1.0) for x in fin_xs]
                         + [point(x, -1.0) for x in reversed(fin_xs[1:])])
        rudder_rings.append([
            (p[0], p[1] - hinge_y, p[2] - hinge_z)
            for p in ([point(x, 1.0) for x in rudder_xs]
                      + [point(x, -1.0) for x in reversed(rudder_xs[:-1])])
        ])

    loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    rudder = loft("Rudder", rudder_rings, exterior, mat, cap_start=True, cap_end=True,
                  split_angle_deg=32.0)
    rudder.location = (0.0, hinge_y, hinge_z)


def empty(name: str, location, collection):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.18
    obj.location = location
    return obj


def parent_keep(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


# ---------------------------------------------------------------------------
# Gear, propeller, canopy
# ---------------------------------------------------------------------------


def build_gear(exterior, metal, tyre, dark, airframe):
    # Wide-track gear, hinged under the wing root, retracting inboard. The model
    # shows the down position; the wheels sit on the aircraft.json contacts.
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        top = (side * 0.90, MAIN_GEAR_Y, wing_lower_z(side * 0.90, MAIN_GEAR_Y) + 0.03)
        pivot = empty(f"GearMain{suffix}", top, exterior)
        wheel_c = (side * MAIN_GEAR_X, MAIN_GEAR_Y, MAIN_WHEEL_Z)
        parts = [
            cylinder_between(f"GearLeg{suffix}", top,
                             (side * 2.30, MAIN_GEAR_Y, -1.30), 0.060, exterior, metal),
            cylinder_between(f"GearOleo{suffix}", (side * 2.28, MAIN_GEAR_Y, -1.26),
                             (side * 2.58, MAIN_GEAR_Y, -2.06), 0.042, exterior, metal),
            cylinder_between(f"GearAxle{suffix}", (side * 2.50, MAIN_GEAR_Y, MAIN_WHEEL_Z),
                             (side * 2.88, MAIN_GEAR_Y, MAIN_WHEEL_Z), 0.034,
                             exterior, metal),
            cylinder(f"GearWheel{suffix}", wheel_c, 0.43, 0.24, exterior, tyre,
                     axis=(1.0, 0.0, 0.0), vertices=28),
            cylinder(f"GearHub{suffix}", (side * MAIN_GEAR_X, MAIN_GEAR_Y, MAIN_WHEEL_Z),
                     0.20, 0.25, exterior, metal, axis=(1.0, 0.0, 0.0), vertices=20),
        ]
        for part in parts:
            parent_keep(part, pivot)

    tail_top = FUSELAGE_BOTTOM(TAIL_GEAR_Y + 0.05) + 0.05
    tail_pivot = empty("GearTail", (0.0, TAIL_GEAR_Y + 0.05, tail_top), exterior)
    tail_parts = [cylinder_between("GearTailLeg", (0.0, TAIL_GEAR_Y + 0.05, tail_top),
                                   (0.0, TAIL_GEAR_Y - 0.04, TAIL_WHEEL_Z + 0.11),
                                   0.040, exterior, metal)]
    for side in (-1.0, 1.0):
        tail_parts.append(cylinder_between(
            f"GearTailFork{side:+.0f}", (side * 0.07, TAIL_GEAR_Y - 0.01, TAIL_WHEEL_Z + 0.20),
            (side * 0.07, TAIL_GEAR_Y - 0.08, TAIL_WHEEL_Z + 0.11), 0.014,
            exterior, metal, vertices=10))
    tail_parts.append(cylinder("GearTailWheel", (0.0, TAIL_GEAR_Y - 0.08, TAIL_WHEEL_Z),
                               0.16, 0.10, exterior, tyre, axis=(1.0, 0.0, 0.0),
                               vertices=18))
    for part in tail_parts:
        parent_keep(part, tail_pivot)


def build_propeller(exterior, metal, dark):
    rings = []
    for i in range(9):
        f = i / 8.0
        sta = SPINNER_BACK_S * (1.0 - f) ** 1.25 + 0.004
        y = _y(sta)
        # The top-view half-width at the nose includes the propeller-disc
        # ellipse, so it cannot drive the spinner; use a 0.60 m-diameter ogive.
        radius = 0.30 * (1.0 - f) ** 0.7 + 0.008
        rings.append([(radius * math.cos(2.0 * math.pi * k / 30.0), y,
                       THRUST_Z + radius * math.sin(2.0 * math.pi * k / 30.0))
                      for k in range(30)])
    loft("Spinner", rings, exterior, metal, cap_start=True, cap_end=True,
         split_angle_deg=45.0)

    prop = empty("Propeller", (0.0, PROP_Y, THRUST_Z), exterior)
    all_verts = []
    all_faces = []
    # Curtiss Electric C542S paddle propeller, four blades, 3.71 m diameter.
    for blade in range(4):
        angle = 2.0 * math.pi * blade / 4.0
        ca, sa = math.cos(angle), math.sin(angle)
        stations = [0.30, 0.55, 0.85, 1.15, 1.45, 1.68, 1.855]
        chords = [0.26, 0.38, 0.44, 0.43, 0.36, 0.26, 0.13]
        ring_indices = []
        for r, chord in zip(stations, chords):
            pitch = math.radians(50.0 - 26.0 * (r - 0.30) / 1.555)
            section = airfoil_loop(0.04, 0.4, 0.13, count=14)
            start = len(all_verts)
            for cx, cz in section:
                z_local = (cx - 0.35) * chord
                y_local = cz * chord
                y_rot = y_local * math.cos(pitch) - z_local * math.sin(pitch)
                z_rot = y_local * math.sin(pitch) + z_local * math.cos(pitch)
                all_verts.append((r * ca - z_rot * sa, y_rot, r * sa + z_rot * ca))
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

    blades = mesh_object("PropellerBlades", all_verts, all_faces, exterior, dark,
                         smooth=True, split_angle_deg=35.0)
    blades.location = (0.0, PROP_Y, THRUST_Z)
    parent_keep(blades, prop)
    root = cylinder("PropellerRoot", (0.0, PROP_Y, THRUST_Z), 0.18, 0.22, exterior, dark,
                    axis=(0.0, 1.0, 0.0), vertices=20)
    parent_keep(root, prop)


def canopy_ring(y, width, top, base, count=23, exponent=2.15):
    """D-25 bubble: round sides and a slightly flattened crown."""
    power = 2.0 / exponent
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, s = math.cos(theta), math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        z = base + (top - base) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


# Glazing half-width measured off the plan view and the cockpit opening.
CANOPY_WIDTH = [(3.55, 0.20), (3.70, 0.30), (3.95, 0.36), (4.40, 0.38),
                (4.90, 0.37), (5.25, 0.33), (5.45, 0.25), (5.55, 0.14)]


def canopy_profile(y):
    s = BP.s(y)
    width = CANOPY_WIDTH[-1][1]
    for (s0, w0), (s1, w1) in zip(CANOPY_WIDTH, CANOPY_WIDTH[1:]):
        if s0 <= s <= s1:
            width = w0 + (w1 - w0) * (s - s0) / (s1 - s0)
            break
    else:
        if s < CANOPY_WIDTH[0][0]:
            width = CANOPY_WIDTH[0][1]
    top = max(canopy_top(y), FUSELAGE_TOP(y) + 0.04)
    return width, top


def build_canopy(exterior, glass, frame, airframe):
    count = 23
    ys = [_y(WINDSCREEN_S + (CANOPY_REAR_S - WINDSCREEN_S) * i / 17.0) for i in range(18)]
    rings = []
    for y in ys:
        width, top = canopy_profile(y)
        rings.append(canopy_ring(y, width, top, base=min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03,
                                 count=count))
    mesh_object(
        "Canopy",
        [v for ring in rings for v in ring],
        [(i * count + j, i * count + j + 1, (i + 1) * count + j + 1, (i + 1) * count + j)
         for i in range(len(rings) - 1) for j in range(count - 1)],
        exterior, glass, smooth=True, split_angle_deg=58.0,
    )
    # Windscreen foot, windscreen bow and the rear fairing frame.
    for name, s, radius in (("Foot", WINDSCREEN_S + 0.02, 0.022),
                            ("Windscreen", WINDSCREEN_S + 0.30, 0.024),
                            ("Rear", CANOPY_REAR_S - 0.02, 0.024)):
        y = _y(s)
        width, top = canopy_profile(y)
        tube_from_points(f"CanopyFrame{name}",
                         canopy_ring(y, width + 0.004, top + 0.004,
                                     base=min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03,
                                     count=17),
                         radius, exterior, frame)
    for side in (-1.0, 1.0):
        points = [(side * canopy_profile(y)[0], y,
                   min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.02) for y in ys]
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", points, 0.016,
                         exterior, frame)


def build_cockpit(cockpit, mats):
    interior = mats["interior"]
    dark = mats["dark"]
    metal = mats["metal"]
    leather = mats["leather"]
    face = mats["gauge_face"]
    harness = mats["harness"]

    box("CockpitFloor", (0.0, -0.05, -0.09), (0.74, 1.55, 0.05), cockpit, interior)
    box("CockpitWallL", (-0.31, -0.05, 0.19), (0.05, 1.55, 0.50), cockpit, interior)
    box("CockpitWallR", (0.31, -0.05, 0.19), (0.05, 1.55, 0.50), cockpit, interior)
    box("CockpitRear", (0.0, -0.82, 0.19), (0.58, 0.06, 0.52), cockpit, interior)
    box("CockpitFront", (0.0, 0.80, 0.22), (0.66, 0.06, 0.62), cockpit, interior)

    box("CoamingFront", (0.0, 0.78, 0.57), (0.60, 0.10, 0.07), cockpit, leather,
        rotation=(math.radians(-8.0), 0.0, 0.0))
    box("CoamingL", (-0.32, -0.05, SILL_Z - 0.03), (0.06, 1.52, 0.05), cockpit, leather)
    box("CoamingR", (0.32, -0.05, SILL_Z - 0.03), (0.06, 1.52, 0.05), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"CanopySill{suffix}", (side * 0.32, -0.05, SILL_Z - 0.015),
            (0.03, 1.42, 0.022), cockpit, metal)
        for index, y in enumerate((-0.64, -0.32, 0.00, 0.32, 0.64)):
            box(f"SidewallRib{suffix}{index}", (side * 0.29, y, 0.22),
                (0.022, 0.04, 0.36), cockpit, interior)

    # Three-section US panel: flight instruments left, engine right, compass.
    tilt = math.radians(-8.0)
    box("InstrumentPanel", (0.0, 0.70, 0.42), (0.52, 0.06, 0.40), cockpit, dark,
        rotation=(tilt, 0.0, 0.0))
    box("PanelFace", (0.0, 0.668, 0.42), (0.48, 0.02, 0.34), cockpit, face,
        rotation=(tilt, 0.0, 0.0))
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"PanelSide{suffix}", (side * 0.32, 0.71, 0.42),
            (0.20, 0.05, 0.32), cockpit, dark,
            rotation=(tilt, 0.0, side * math.radians(24.0)))
        box(f"SwitchBlock{suffix}", (side * 0.32, 0.681, 0.39),
            (0.13, 0.02, 0.14), cockpit, face,
            rotation=(tilt, 0.0, side * math.radians(24.0)))
        for index in range(3):
            cylinder(f"Switch{suffix}{index}",
                     (side * (0.28 + 0.04 * index), 0.672, 0.405),
                     0.007, 0.03, cockpit, metal, axis=(0.0, 1.0, 0.0), vertices=10)
    box("GlareShield", (0.0, 0.72, 0.61), (0.60, 0.14, 0.03), cockpit, leather,
        rotation=(math.radians(-14.0), 0.0, 0.0))

    for i in range(8):
        x = (-1.5 + (i % 4)) * 0.105
        z = 0.505 - (i // 4) * 0.115
        cylinder(f"Gauge{i}", (x, 0.658, z), 0.046, 0.018, cockpit, metal,
                 axis=(0.0, 1.0, 0.0), vertices=18)
        cylinder(f"GaugeFace{i}", (x, 0.650, z), 0.037, 0.016, cockpit, face,
                 axis=(0.0, 1.0, 0.0), vertices=18)
    cylinder("Compass", (0.0, 0.654, 0.59), 0.026, 0.02, cockpit, dark,
             axis=(0.0, 1.0, 0.0), vertices=14)

    needle_names = ("NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
                    "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil")
    for index, name in enumerate(needle_names):
        x = (-1.5 + (index % 4)) * 0.105
        z = 0.505 - (index // 4) * 0.115
        gauge_needle(name, (x, 0.637, z), 0.039, cockpit, mats["needle"])

    # Seat, cushions, rear armour, headrest, harness.
    box("SeatPan", (0.0, -0.30, 0.02), (0.42, 0.38, 0.08), cockpit, leather)
    box("SeatCushion", (0.0, -0.28, 0.07), (0.36, 0.30, 0.04), cockpit, leather)
    box("SeatBack", (0.0, -0.52, 0.30), (0.42, 0.09, 0.50), cockpit, leather)
    box("BackCushion", (0.0, -0.475, 0.32), (0.34, 0.04, 0.38), cockpit, leather)
    box("SeatArmour", (0.0, -0.60, 0.32), (0.46, 0.04, 0.56), cockpit, dark)
    box("HeadArmour", (0.0, -0.62, 0.64), (0.36, 0.035, 0.24), cockpit, dark)
    box("Headrest", (0.0, -0.555, 0.60), (0.18, 0.09, 0.12), cockpit, leather)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"Harness{suffix}", (side * 0.11, -0.46, 0.35),
            (0.045, 0.028, 0.40), cockpit, harness,
            rotation=(math.radians(7.0), 0.0, 0.0))
        box(f"HarnessBuckle{suffix}", (side * 0.11, -0.425, 0.17),
            (0.065, 0.04, 0.05), cockpit, metal)
    box("LapBelt", (0.0, -0.37, 0.10), (0.34, 0.045, 0.04), cockpit, harness)

    # Control column, grip and pedals.
    cylinder_between("ControlColumn", (0.0, 0.40, -0.05), (0.0, 0.34, 0.24),
                     0.026, cockpit, metal)
    box("ControlBoot", (0.0, 0.40, -0.01), (0.10, 0.12, 0.07), cockpit, dark)
    box("ControlGrip", (0.0, 0.335, 0.285), (0.10, 0.10, 0.10), cockpit, dark)
    cylinder("ControlButton", (0.0, 0.32, 0.335), 0.011, 0.018, cockpit, metal,
             axis=(0.0, 0.0, 1.0), vertices=10)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        box(f"Pedal{suffix}", (side * 0.16, 0.72, -0.035), (0.14, 0.05, 0.18),
            cockpit, metal, rotation=(math.radians(18.0), 0.0, 0.0))

    # Throttle, propeller and mixture on the left wall.
    box("ThrottleBase", (-0.33, 0.44, 0.18), (0.09, 0.32, 0.07), cockpit, dark)
    cylinder_between("ThrottleLever", (-0.33, 0.46, 0.20), (-0.33, 0.38, 0.34),
                     0.018, cockpit, metal)
    box("ThrottleGrip", (-0.33, 0.365, 0.365), (0.04, 0.07, 0.04), cockpit, dark)
    box("PropBase", (-0.34, 0.30, 0.17), (0.06, 0.14, 0.05), cockpit, dark)
    box("PropGrip", (-0.34, 0.26, 0.23), (0.04, 0.055, 0.03), cockpit, dark)
    box("MixtureBase", (-0.33, 0.16, 0.16), (0.06, 0.14, 0.05), cockpit, dark)
    box("MixtureGrip", (-0.33, 0.12, 0.22), (0.04, 0.055, 0.03), cockpit, dark)

    # N-3B reflector sight with its oval reflector and sun shade.
    box("N3BBase", (0.0, 0.60, 0.56), (0.13, 0.13, 0.08), cockpit, dark)
    box("N3BArm", (0.0, 0.59, 0.605), (0.045, 0.05, 0.07), cockpit, metal)
    box("N3BGlass", (0.0, 0.58, 0.66), (0.16, 0.010, 0.13), cockpit, mats["glass"])
    box("N3BShade", (0.0, 0.565, 0.695), (0.18, 0.08, 0.022), cockpit, dark)

    box("MapPocket", (0.37, -0.38, 0.22), (0.018, 0.22, 0.18), cockpit, interior)


# ---------------------------------------------------------------------------
# Details
# ---------------------------------------------------------------------------


def disc_mesh(name, center, ring_points, collection, mat):
    verts = [center] + list(ring_points)
    n = len(ring_points)
    faces = [(0, i + 1, (i + 1) % n + 1) for i in range(n)]
    return mesh_object(name, verts, faces, collection, mat, smooth=False)


def build_cowl(exterior, mats):
    """R-2800 cowl mouth, chin intake and the intercooler exit doors."""
    dark = mats["dark"]
    metal = mats["metal"]
    airframe = mats["airframe"]

    mouth_y = _y(0.66)
    width, top, bottom, mid = fuselage_station_at(mouth_y)
    height_half = 0.5 * (top - bottom)
    # Dark recess behind the lip.
    disc_mesh("CowlRecess", (0.0, mouth_y + 0.12, mid),
              [(0.62 * width * math.cos(2.0 * math.pi * i / 40.0), mouth_y + 0.12,
                mid + 0.62 * height_half * math.sin(2.0 * math.pi * i / 40.0))
               for i in range(40)], exterior, dark)
    # Annular oil-cooler ring around the spinner.
    ring_in, ring_out = 0.28, 0.62
    verts = []
    for radius in (ring_in, ring_out):
        for i in range(44):
            angle = 2.0 * math.pi * i / 44.0
            verts.append((radius * width * math.cos(angle), mouth_y + 0.07,
                          mid + radius * height_half * math.sin(angle)))
    faces = []
    for i in range(44):
        j = (i + 1) % 44
        faces.append((i, j, 44 + j, 44 + i))
    mesh_object("OilCoolerRing", verts, faces, exterior, metal, smooth=False)
    cylinder("CoolingFanHub", (0.0, mouth_y - 0.02, THRUST_Z), 0.17, 0.10, exterior,
             metal, axis=(0.0, 1.0, 0.0), vertices=20)

    # Chin intake: the big intercooler/oil-cooler air scoop under the cowl.
    rings = []
    for f, half_w, depth in ((0.0, 0.10, 0.02), (0.20, 0.30, 0.16),
                             (0.65, 0.34, 0.20), (1.0, 0.20, 0.06)):
        y = _y(0.72 + 1.55 * f)
        centre_z = FUSELAGE_BOTTOM(y) + 0.02
        rings.append([(half_w * math.cos(2.0 * math.pi * k / 20.0), y,
                       centre_z - depth * math.sin(2.0 * math.pi * k / 20.0))
                      for k in range(20)])
    loft("ChinIntake", rings, exterior, airframe, cap_start=False, cap_end=True,
         split_angle_deg=40.0)

    # Intercooler exit doors on the rear fuselage sides.
    for side in (-1.0, 1.0):
        for index, s in enumerate((2.25, 2.75)):
            y = _y(s)
            x = fuselage_side_x(y, _z(-0.02), side, 0.012)
            box(f"IntercoolerDoor{side:+.0f}{index}", (x, y, _z(-0.02)),
                (0.02, 0.34, 0.30), exterior, airframe)


def build_details(exterior, mats):
    metal = mats["metal"]
    dark = mats["dark"]
    airframe = mats["airframe"]

    # Three exhaust stacks per side on the R-2800, angled out, down and aft.
    for side in (-1.0, 1.0):
        for i in range(3):
            y = _y(1.10 + i * 0.30)
            z = _z(-0.28)
            base = (fuselage_side_x(y, z, side, -0.02), y, z)
            cylinder_between(f"Exhaust{'+' if side > 0 else '-'}_{i}", base,
                             (base[0] + side * 0.09, y - 0.14, z - 0.07),
                             0.050, exterior, dark, vertices=12)

    # Turbo-supercharger exhaust duct under the belly, waste gate at the rear.
    rings = []
    for f, half_w, depth in ((0.0, 0.10, 0.05), (0.12, 0.22, 0.12),
                             (0.75, 0.24, 0.13), (0.94, 0.18, 0.08),
                             (1.0, 0.09, 0.03)):
        y = _y(2.10 + 5.60 * f)
        centre_z = FUSELAGE_BOTTOM(y) + 0.08
        rings.append([(half_w * math.cos(2.0 * math.pi * k / 16.0), y,
                       centre_z - depth * math.sin(2.0 * math.pi * k / 16.0))
                      for k in range(16)])
    loft("TurboDuct", rings, exterior, airframe, cap_start=False, cap_end=True,
         split_angle_deg=40.0)
    # The waste gate is flush with the belly on the D-25; a separate box read as
    # a slab under the tail in the side view and is not on the drawing.
    waste_y = _y(7.75)
    box("WasteGatePanel", (0.0, waste_y, FUSELAGE_BOTTOM(waste_y) + 0.02),
        (0.30, 0.22, 0.01), exterior, dark)

    # Wing-gun muzzles: four .50 cal per wing, leading edge.
    for side in (-1.0, 1.0):
        for index, gun_x in enumerate((2.55, 2.90, 3.25, 3.60)):
            x = side * gun_x
            le_y, _ = WING.edges(x)
            z = wing_point(gun_x / SPAN_HALF, 0.02, True)[2] - 0.03
            cylinder_between(f"GunBarrel{side:+.0f}{index}", (x, le_y - 0.02, z),
                             (x, le_y + 0.20, z), 0.018, exterior, dark,
                             vertices=10)

    # Pitot under the starboard wing.
    px = 4.60
    le_y, _ = WING.edges(px)
    pz = wing_lower_z(px, le_y - 0.10) - 0.05
    cylinder_between("PitotMast", (px, le_y - 0.10, pz + 0.02),
                     (px, le_y - 0.10, pz - 0.13), 0.016, exterior, metal, vertices=8)
    cylinder_between("Pitot", (px, le_y - 0.10, pz - 0.13),
                     (px, le_y + 0.40, pz - 0.13), 0.014, exterior, metal, vertices=8)

    # Antenna mast behind the canopy.
    mast_y = _y(MAST_S)
    mast_top = FUSELAGE_TOP(mast_y) + 0.30
    cylinder_between("AntennaMast", (0.0, mast_y, FUSELAGE_TOP(mast_y) - 0.02),
                     (0.0, mast_y - 0.02, mast_top), 0.016, exterior, dark, vertices=8)

    # Fuel filler caps on the spine.
    for s, radius in ((6.05, 0.07), (6.85, 0.05)):
        y = _y(s)
        cylinder(f"FuelCap{s:.2f}", (0.0, y, FUSELAGE_TOP(y) + 0.004), radius, 0.012,
                 exterior, metal, axis=(0.0, 1.0, 0.0), vertices=16)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for s in (0.85, 1.10, 1.35, 1.60, 1.90, 2.20, 2.55, 2.90, 3.25, 3.65, 4.05,
              4.45, 4.85, 5.25, 5.65, 6.05, 6.45, 6.85, 7.25, 7.65, 8.05,
              8.45, 8.85, 9.25, 9.65, 10.05):
        y = _y(s)
        points = [fuselage_surface_point(y, 2.0 * math.pi * i / 28.0) for i in range(28)]
        tube_from_points(f"PanelFrame{s:.2f}", points, 0.010, exterior, line, resolution=0)
        rivet_strip(f"RivetsFrame{s:.2f}", points, exterior, line)

    y_values = [_y(SPINNER_BACK_S + 0.10 + 0.20 * i) for i in range(50)
                if SPINNER_BACK_S + 0.10 + 0.20 * i < FUSELAGE_END_S - 0.1]
    for angle in (0.0, math.pi, math.pi * 1.5, math.pi * 0.25, math.pi * 1.75):
        points = [fuselage_surface_point(y, angle) for y in y_values]
        tube_from_points(f"PanelLongitude{angle:.2f}", points, 0.009, exterior, line,
                         resolution=0)
        rivet_strip(f"RivetsLongitude{angle:.2f}", points, exterior, line)

    for t in (-0.94, -0.78, -0.62, -0.46, -0.30, -0.14, 0.14, 0.30, 0.46, 0.62, 0.78, 0.94):
        for upper in (True, False):
            points = [wing_point(t, c / 10.0, upper) for c in range(1, 10)]
            tube_from_points(f"WingRib{t:+.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingRib{t:+.2f}{upper}", points, exterior, line)
    for c in (0.20, 0.50, 0.78):
        for upper in (True, False):
            points = [wing_point(-0.95 + 1.90 * i / 16.0, c, upper) for i in range(17)]
            tube_from_points(f"WingSpan{c:.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)
            rivet_strip(f"RivetsWingSpan{c:.2f}{upper}", points, exterior, line)

    for t in (-0.80, -0.40, 0.40, 0.80):
        for upper in (True, False):
            points = []
            x = TAIL_SPAN_HALF * t
            le_y, te_y = tail_edges(x)
            chord = le_y - te_y
            for i in range(1, 7):
                c = i / 7.0
                dz = naca_offset(0.0, 0.4, TAIL_THICKNESS, c)[1] * chord
                points.append((x, le_y - c * chord, TAIL_Z + (dz if upper else -dz)))
            tube_from_points(f"TailRib{t:+.2f}{upper}", points, 0.009, exterior, line,
                             resolution=0)


def consolidate(exterior, cockpit):
    protected = set()
    roots = ["Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
             "ElevatorL", "ElevatorR", "Rudder", "GearMainL", "GearMainR",
             "GearTail", "Canopy", "FuselageFront", "FuselageCenter", "FuselageRear"]
    for name in roots:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            protected.update(id(part) for part in descendants(obj))
    static = [obj for obj in collection_objects(exterior)
              if obj.type == "MESH" and id(obj) not in protected]
    join_meshes("ExteriorStatic", static, exterior)

    cockpit_root = bpy.data.objects.get("CockpitInterior")
    if cockpit_root is not None:
        cockpit_meshes = [obj for obj in descendants(cockpit_root)
                          if obj.type == "MESH" and not obj.name.startswith("Needle")]
        join_meshes("CockpitStatic", cockpit_meshes, cockpit)
        cockpit_static = bpy.data.objects.get("CockpitStatic")
        if cockpit_static is not None:
            bevel = cockpit_static.modifiers.new("CockpitBevel", "BEVEL")
            bevel.width = 0.004
            bevel.segments = 2
            bevel.limit_method = "ANGLE"
            bevel.angle_limit = math.radians(40.0)


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "p47d-25", "model")
    source_dir = os.path.join(root, "art", "aircraft", "p47d-25")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")

    texture_dir = os.path.join(model_dir, "textures")
    paint_path = os.path.join(texture_dir, "p47_paint_albedo.png")
    if not os.path.exists(paint_path):
        # First build: the material needs an image to load before the bake
        # replaces it.
        import shutil
        shutil.copyfile(os.path.join(texture_dir, "p47_camo_albedo.png"), paint_path)
    mats = {
        "airframe": image_material(
            "airframe",
            paint_path,
            os.path.join(texture_dir, "p47_camo_normal.png"),
            roughness=0.62, metallic=0.04, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "p47_camo_orm.png"),
        ),
        "metal": material("metal", (0.46, 0.47, 0.46), 0.34, 0.70),
        "dark": material("dark", (0.035, 0.038, 0.035), 0.82, 0.10),
        "tyre": material("tyre", (0.022, 0.022, 0.022), 0.95, 0.0),
        "glass": material("glass", (0.55, 0.64, 0.66), 0.06, 0.0, alpha=0.30,
                          double_sided=True),
        "interior": material("interior", (0.10, 0.11, 0.09), 0.85, 0.02),
        "leather": material("leather", (0.11, 0.08, 0.05), 0.90, 0.0),
        "harness": material("harness", (0.24, 0.21, 0.12), 0.92, 0.0),
        "needle": material("needle", (0.84, 0.84, 0.78), 0.45, 0.10),
        "gauge_face": material("gauge_face", (0.045, 0.055, 0.045), 0.55, 0.05),
        "panel_line": material("panel_line", (0.030, 0.033, 0.030), 0.90, 0.02),
        # Curtiss spinner: usually the airframe colour, sometimes black.
        "spinner": material("spinner", (0.10, 0.10, 0.07), 0.58, 0.05),
    }

    build_fuselage(exterior, mats["airframe"])
    build_wing(exterior, mats["airframe"])
    build_wing_panel("AileronL", -0.96, -0.62, exterior, mats["airframe"])
    build_wing_panel("AileronR", 0.62, 0.96, exterior, mats["airframe"])
    build_wing_panel("FlapL", -0.58, -0.08, exterior, mats["airframe"])
    build_wing_panel("FlapR", 0.08, 0.58, exterior, mats["airframe"])
    build_tail(exterior, mats["airframe"])
    build_fin(exterior, mats["airframe"])
    build_gear(exterior, mats["metal"], mats["tyre"], mats["dark"], mats["airframe"])
    build_propeller(exterior, mats["spinner"], mats["dark"])
    build_canopy(exterior, mats["glass"], mats["dark"], mats["airframe"])
    build_cockpit(cockpit, mats)
    build_cowl(exterior, mats)
    build_details(exterior, mats)
    build_panel_lines(exterior, mats)

    cockpit_root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    for obj in collection_objects(cockpit):
        if obj is not cockpit_root:
            parent_keep(obj, cockpit_root)
    empty("DamageSmokeAnchor", (0.0, _y(1.35), _z(0.10)), exterior)

    consolidate(exterior, cockpit)

    if os.environ.get("AIRCRAFT_FAST"):
        # Shape iteration only (blueprint_score): skip the atlas and the bakes.
        glb_path = os.path.join(model_dir, "p47d-25_lod0.glb")
        export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
        print(f"Wrote {glb_path} (fast, unbaked)")
        return

    detail = split_detail(bpy.data.objects.get("ExteriorStatic"))
    painted = [obj for obj in textured_objects(collection_objects(exterior))
               if obj is not detail]
    atlas_unwrap(painted)
    others = [obj for obj in collection_objects(exterior) + collection_objects(cockpit)
              if obj.type == "MESH" and obj not in painted and obj is not detail]
    uv_unwrap_all(others)
    bake_atlas_normal(painted, detail, os.path.join(texture_dir, "p47_camo_normal.png"),
                      size=4096)
    ao_path = os.path.join(texture_dir, "p47_camo_ao.png")
    bake_atlas_ao(painted, ao_path)
    attach_occlusion(mats["airframe"], ao_path)
    bake_paint(painted, "p47d-25", paint_path, size=4096)
    weather(paint_path)
    albedo = bpy.data.images.get(os.path.basename(paint_path))
    if albedo is not None:
        albedo.reload()
        albedo.pack()

    scene = bpy.context.scene
    scene["aircraft_id"] = "p47d-25"
    scene["display_name"] = "Republic P-47D-25-RE Thunderbolt"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = ("P-47D-25-RE, R-2800-59 with turbo-supercharger, "
                              "bubble canopy and cut-down rear fuselage, no dorsal "
                              "fillet, Curtiss Electric 3.71 m four-blade propeller, "
                              "wide-track gear")

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "p47d-25.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, "p47d-25_lod0.glb")
    export_glb(glb_path, collection_objects(exterior) + collection_objects(cockpit))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
