"""Build the Douglas A-20G-20-DO Havoc (tier B attack bomber).

Run:

    blender --background --threads 6 --python tools/blender/build_a20g.py

Outputs:

    game/assets/aircraft/a20g/model/a20g_lod0.glb
    art/aircraft/a20g/a20g.blend

The side elevation is the USAAF AN 01-40AL-2 (1943) general arrangement of
the A-20G-1; the plan is the public-domain FM 30-30 (April 1943) A-20A/Boston
card, cropped to the plan. The target is the A-20G-20-DO: six fixed .50 nose
guns, Martin 250CE dorsal turret, ventral tunnel gun, the 6 in wider upper
fuselage and the taller fin. The documented deltas are built from the
published arrangement, not traced from a non-free drawing. Paint is data in
`art/aircraft/a20g/scheme.json` (A-20G-35-DO 43-9701, 5H-H, 668th BS/416th BG,
9th AF, summer 1944, OD 41 over NG 43 with June 1944 invasion stripes).

Shape check: `tools/blueprint_score.py --aircraft a20g`. For fast iteration,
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
from aircraft_blueprint import Planform, egg_section, span_stations  # noqa: E402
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

SPAN = 18.694
SPAN_HALF = SPAN / 2.0
LENGTH = 14.630

# Tier B has no cockpit camera: the origin is the real CoG. The drawing's
# M.A.C. is 100.23 in (2.546 m); the AN plan's wing leading edge is at s 4.70 m
# at the root, so 25 % MAC is s = 4.70 + 0.25 * 2.546 = 5.36 m. The main wheels
# at the drawing's s 5.70 are 0.34 m behind the origin and the nose leg at
# s 1.74 is 3.62 m ahead, a stable tricycle stance.
COG_S = 5.36
SPINNER_TIP_Y = COG_S
THRUST_Z = 0.0

# Vertical CoG frame. The sim body frame is +X forward, +Y right, +Z down, with
# the origin at the CoG (GearLeg.cs). `engines[].positionM.z = -0.835` therefore
# places the thrust line 0.835 m above the CoG. The visual thrust axis (the
# spinner/prop-hub centre, NACELLE_Z below) sits at +0.6246 m in the pre-shift
# build frame, so the origin that is the CoG is 0.835 - 0.6246 = 0.2104 m above
# the current origin. Shift the whole model up by that amount at the end of the
# build so the rendered airframe rotates about the sim CoG; engine z stays
# -0.835. (The brief's 0.835 is the thrust-line height above the CoG, not the
# mesh shift: the visual origin was 0.625 m below the thrust line, not on it.)
COG_Z_SHIFT = 0.835 - 0.6246


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a side-view height (the anchors below are already metric)."""
    return rel


# Stations (metres aft of the nose tip). The A-20G-1 drawing is 47 ft 4 in
# (568 in); the A-20G-20 is 47 ft 11 7/8 in (575.875 in). The 0.200 m longer
# six-gun nose is represented by the nose station and the published length,
# not by scaling the whole drawing.
NOSE_GLASS_S = 0.0
WINDSCREEN_S = (2.55, 3.15)
CANOPY_REAR_S = 4.55
DORSAL_TURRET_S = 4.90
VENTRAL_GUN_S = 6.10
FIN_LE_S = 11.00
RUDDER_HINGE_S = 13.45
FUSELAGE_END_S = 14.63

# Side outline anchors from the AN 01-40AL-2 p4 side elevation, measured in the
# drawing frame and shifted so the thrust line is z 0 (the mask's vertical
# centre is 1.27 m below the thrust line). The drawing's fuselage is centred on
# the thrust line: roof +0.85, belly -0.97, fin top +3.53. Windows remove the
# solid nose tip, the canopy/cabin, the wing/shoulder fairing and the fin,
# where the silhouette is not the fuselage.

from aircraft_blueprint import Curve  # noqa: E402

FUSELAGE_TOP = Curve(
    samples=[],
    windows=[(_y(2.40), _y(9.00)), (_y(11.00), _y(FUSELAGE_END_S + 0.4))],
    anchors=[(_y(0.0), _z(0.00)), (_y(0.5), _z(0.29)), (_y(1.0), _z(0.45)),
             (_y(1.5), _z(0.55)), (_y(2.0), _z(0.61)), (_y(2.40), _z(0.68)),
             (_y(4.55), _z(0.82)), (_y(7.20), _z(0.90)), (_y(9.00), _z(0.95)),
             (_y(9.50), _z(0.81)), (_y(10.0), _z(0.81)), (_y(10.5), _z(0.84)),
             (_y(11.0), _z(0.98)), (_y(12.0), _z(1.00)), (_y(13.0), _z(0.98)),
             (_y(14.0), _z(0.86)), (_y(FUSELAGE_END_S), _z(0.62))],
    )
FUSELAGE_BOTTOM = Curve(
    samples=[],
    windows=[],
    anchors=[(_y(0.0), _z(0.00)), (_y(0.5), _z(-0.64)), (_y(1.0), _z(-0.80)),
             (_y(1.5), _z(-0.89)), (_y(2.0), _z(-0.93)), (_y(2.5), _z(-0.97)),
             (_y(3.5), _z(-0.99)), (_y(5.0), _z(-0.97)), (_y(7.0), _z(-0.97)),
             (_y(8.5), _z(-0.93)), (_y(9.5), _z(-0.84)), (_y(10.5), _z(-0.69)),
             (_y(11.5), _z(-0.48)), (_y(12.5), _z(-0.33)), (_y(13.5), _z(-0.09)),
             (_y(14.0), _z(0.11)), (_y(14.5), _z(0.41)),
             (_y(FUSELAGE_END_S), _z(0.55))],
    )
# Plan half width: 49 in (1.245 m) on the A-20G-1; the A-20G-20's upper
# fuselage is 6 in wider for the Martin turret, 55 in (1.397 m) across the
# cockpit/turret bay. The AN plan gives the nose taper and the rear-fuselage
# lines; the curve keeps the published 1.40 m over the turret bay.
FUSELAGE_HALF_WIDTH = Curve(
    samples=[],
    windows=[(_y(4.00), _y(8.50)), (_y(11.50), _y(14.50))],
    anchors=[(_y(0.0), 0.03), (_y(0.5), 0.41), (_y(1.0), 0.51),
             (_y(1.5), 0.57), (_y(2.0), 0.60), (_y(2.5), 0.62),
             (_y(3.0), 0.64), (_y(3.5), 0.65), (_y(4.0), 0.700),
             (_y(7.50), 0.700), (_y(8.5), 0.660), (_y(9.5), 0.650),
             (_y(10.50), 0.620), (_y(11.50), 0.580), (_y(12.5), 0.500),
             (_y(13.5), 0.400), (_y(14.0), 0.300), (_y(14.50), 0.150),
             (_y(FUSELAGE_END_S), 0.050)],
    )
CANOPY_TOP = Curve([
    (_y(2.55), _z(0.88)), (_y(2.75), _z(0.99)), (_y(3.05), _z(1.03)),
    (_y(3.55), _z(1.04)), (_y(3.95), _z(1.03)), (_y(4.25), _z(0.96)),
    (_y(4.55), _z(0.78)), (_y(4.80), _z(0.45))])

FUSELAGE_SEGMENTS = 28

# Wing: leading/trailing edges from the AN 01-40AL-2 plan (straight LE at
# s 4.70, tapered TE), scaled to the published 61 ft 4 in span and 464.8 ft2
# area. Root chord 3.35 m, tip chord 0.95 m at 9.0 m, rounded to the 9.347 m
# tip. The shoulder-wing root mid-line is 0.90 m above the thrust line.
WING_ROOT_X = 0.10
WING_STATIONS_S = [
    (0.10, 4.70, 8.05),
    (1.20, 4.70, 7.95),
    (2.00, 4.70, 7.80),
    (2.565, 4.70, 7.64),
    (3.20, 4.70, 7.50),
    (4.00, 4.70, 7.23),
    (5.00, 4.70, 6.99),
    (6.00, 4.69, 6.70),
    (7.00, 4.69, 6.44),
    (8.00, 4.69, 6.19),
    (9.00, 4.72, 5.88),
    (9.347, 4.75, 5.75),
]
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S],
                 WING_ROOT_X, SPAN_HALF)
WING_ROOT_Z = 0.62
WING_BREAK_X = 2.565
WING_DIHEDRAL = math.radians(4.117)
WING_ROOT_THICKNESS = 0.13
WING_TIP_THICKNESS = 0.10
WING_CAMBER = 0.02

# Tailplane: 21 ft 2 in span, 80.75 in root chord, 10 deg dihedral, mounted at
# the fin root 0.95 m above the thrust line. The AN plan reads root chord
# s 12.03-14.02 and a rounded tip.
TAIL_ROOT_X = 0.65
_TAIL_STATIONS_S = [
    (0.65, 12.03, 14.03),
    (1.20, 12.10, 14.03),
    (1.80, 12.30, 14.02),
    (2.40, 12.55, 13.78),
    (2.90, 12.80, 13.55),
    (3.226, 12.95, 13.42),
]
TAIL = Planform([(x, _y(le), _y(te)) for x, le, te in _TAIL_STATIONS_S],
                 TAIL_ROOT_X, max(x for x, _, _ in _TAIL_STATIONS_S))
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z = 0.95
TAIL_DIHEDRAL = math.radians(10.0)
TAIL_THICKNESS = 0.10

NACELLE_X = 2.565
# Underslung nacelles: the cowl axis sits 0.40 m below the wing mid-line at
# the nacelle station, so the side silhouette tops out at the drawing's +1.06.
NACELLE_Z = WING_ROOT_Z + math.tan(WING_DIHEDRAL) * NACELLE_X - 0.18
NACELLE_FRONT_S = 4.05
NACELLE_REAR_S = 9.15
NACELLE_RADIUS = 0.58
SPINNER_TIP_S = 3.25
PROP_S = 3.55
PROP_RADIUS = 3.51 / 2.0

# Tricycle gear: the AN side elevation draws the main wheels at s 5.70 and
# the nose leg at s 1.74. All three contacts are on the ground line 2.24 m
# below the prop hubs.
MAIN_WHEEL_S = 5.70
MAIN_WHEEL_RADIUS = 0.559
NOSE_WHEEL_S = 1.74
NOSE_WHEEL_RADIUS = 0.330
GROUND_Z = -2.24
MAIN_LEG_X = NACELLE_X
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
    """Tall rounded fin with a separate rudder on the aft edge.

    The AN 01-40AL-2 side elevation gives the fin top 3.53 m above the thrust
    line, the leading edge from s 11.0 at the root to 12.15 at the cap and the
    rudder trailing edge from 14.55 to 13.60. The published 17 ft 7 in height
    (5.36 m) is 4 % shorter than the drawing's fin-to-ground span, so the
    drawing's uniform scale is used and the difference is recorded as a scan
    scale note, not built into the shape. The fin is a thin airfoil (0.11 m
    root, 0.06 m tip), not a wedge.
    """
    outline = [
        (0.90, 11.00, 14.55),
        (1.20, 11.35, 14.48),
        (1.60, 11.65, 14.35),
        (2.00, 11.85, 14.22),
        (2.40, 12.00, 14.08),
        (2.80, 12.05, 13.86),
        (3.20, 12.12, 13.66),
        (3.50, 12.18, 13.60),
    ]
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

    levels = [0.90 + (3.50 - 0.90) * math.sin(0.5 * math.pi * i / 12.0)
              for i in range(13)]
    levels[-1] = 3.50
    fin_rings = []
    for i, z in enumerate(levels):
        le_s, te_s = at(z)
        chord = max(te_s - le_s, 0.08)
        thickness = 0.08 + (0.06 - 0.08) * (i / 12.0)
        xs = [0.5 * (1.0 - math.cos(math.pi * k / 12.0)) for k in range(13)]
        fin_rings.append(
            [(naca_offset(0.0, 0.4, thickness, xc)[1] * chord, _y(le_s + xc * chord), z)
             for xc in xs]
            + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord, _y(le_s + xc * chord), z)
               for xc in reversed(xs[1:])])
    loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    # Rudder: the aft 0.55-1.0 m of the fin below the cap, split at s 13.20.
    hinge_s = 13.45
    hinge_z = 1.90
    rudder_levels = [0.90 + (3.00 - 0.90) * i / 8.0 for i in range(9)]
    rudder_rings = []
    for z in rudder_levels:
        le_s, te_s = at(z)
        chord = max(te_s - le_s, 0.08)
        hinge = min(max(hinge_s, le_s + 0.10), te_s - 0.06)
        xs = [1.0 - (1.0 - (hinge - le_s) / chord) * i / 8.0 for i in range(9)]
        thickness = 0.07
        pts = ([(naca_offset(0.0, 0.4, thickness, xc)[1] * chord + 0.006,
                 _y(le_s + xc * chord), z) for xc in xs]
               + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord - 0.006,
                   _y(le_s + xc * chord), z) for xc in reversed(xs)])
        rudder_rings.append([(p[0], p[1] - _y(hinge_s), p[2] - hinge_z) for p in pts])
    rudder = loft("Rudder", rudder_rings, exterior, mat, cap_start=True, cap_end=True,
                  split_angle_deg=32.0)
    rudder.location = (0.0, _y(hinge_s), hinge_z)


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
    """Nacelle axis on the wing panel; the A-20G nacelle does not rise aft."""
    return NACELLE_Z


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
            (NACELLE_FRONT_S, 0.70), (4.70, 0.72), (5.20, 0.72),
            (6.00, 0.72), (6.80, 0.66), (7.60, 0.55), (8.40, 0.42),
            (9.00, 0.22), (NACELLE_REAR_S, 0.03),
        ]
        rings = [nacelle_ring(x, st, r, nacelle_centre_z(st), flatten=0.94)
                 for st, r in profile]
        loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
             cap_start=False, cap_end=True, split_angle_deg=36.0)

        lip = [nacelle_ring(x, NACELLE_FRONT_S - 0.02, 0.70, NACELLE_Z, flatten=0.90),
               nacelle_ring(x, NACELLE_FRONT_S + 0.03, 0.66, NACELLE_Z, flatten=0.94),
               nacelle_ring(x, NACELLE_FRONT_S + 0.07, 0.58, NACELLE_Z, flatten=0.96)]
        loft(f"CowlLip{suffix}", lip, exterior, mats["airframe"],
             cap_start=False, cap_end=False, split_angle_deg=50.0)
        annulus(f"CowlCore{suffix}", (x, _y(NACELLE_FRONT_S + 0.065), NACELLE_Z),
                0.34, 0.62, 24, exterior, mats["dark"])

        # R-2600 exhaust: six stubs low on the outboard nacelle side.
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

        # Spinner and three-blade Hamilton Standard propeller, 3.51 m
        # diameter. The AN plan's nacelle front is a rounded 0.7 m spinner/cowl
        # from s 3.25 to the cowl mouth at 4.05, so the spinner is a long cone,
        # not the short bullet the old card-based pass used.
        rings = []
        for st, radius in ((SPINNER_TIP_S, 0.02), (3.35, 0.12), (3.50, 0.28),
                           (3.65, 0.42), (3.80, 0.54), (3.95, 0.64),
                           (NACELLE_FRONT_S, 0.70)):
            rings.append(nacelle_ring(x, st, radius, NACELLE_Z, count=22))
        loft(f"Spinner{suffix}", rings, exterior, mats["spinner"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)

        prop = empty(f"Propeller{suffix}", (x, _y(PROP_S), NACELLE_Z), exterior)
        all_verts, all_faces = [], []
        for blade in range(3):
            angle = 2.0 * math.pi * blade / 3.0 + math.radians(20.0)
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
        top = (x, wy + 0.50, NACELLE_Z - 0.42)
        pivot = empty(f"GearMain{suffix}", (x, wy + 0.50, NACELLE_Z - 0.42), exterior)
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
    ntop = (0.0, ny + 0.45, -1.52)
    nose = empty("GearTail", (0.0, ny + 0.45, -1.52), exterior)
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
    """A-20G solid nose and framed cockpit greenhouse.

    The A-20G-20 has no bombardier glazing; the forward fuselage is solid
    metal with six .50 blast tubes (built by build_guns). The cockpit is a
    stepped windscreen and a low canopy from s 2.55 to 4.55.
    """
    s_low, s_high = WINDSCREEN_S
    y_low, y_high = _y(s_low), _y(s_high)
    width_low, top_low, _, _ = fuselage_station_at(y_low)
    width_high, top_high, _, _ = fuselage_station_at(y_high)
    low_w = min(0.55, width_low * 0.78)
    high_w = min(0.50, width_high * 0.70)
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

    # Canopy glazing over the cockpit, following CANOPY_TOP.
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
    for st in (s_high + 0.22, 3.55, 3.95, 4.35, CANOPY_REAR_S - 0.08):
        y = _y(st)
        width, top, _, _ = fuselage_station_at(y)
        ctop = CANOPY_TOP(y)
        pts = [(width * 0.80 * math.cos(math.pi * i / 10), y,
                top + (ctop - top) * math.sin(math.pi * i / 10)) for i in range(11)]
        tube_from_points(f"CanopyBow{st:.2f}", pts, 0.015, exterior, frame, resolution=0)
    for side in (-1.0, 1.0):
        pts = []
        for st in sts:
            y = _y(st)
            width, top, _, _ = fuselage_station_at(y)
            pts.append((side * width * 0.78, y, top + 0.04))
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", pts, 0.014,
                         exterior, frame, resolution=0)
    # Cockpit side windows in the canopy sides.
    for side in (-1.0, 1.0):
        for st in (3.35, 3.75, 4.15):
            y = _y(st)
            width, top, _, _ = fuselage_station_at(y)
            x = fuselage_side_x(y, top - 0.22, side, offset=0.006)
            box(f"CockpitWindow{side:+.0f}{st:.2f}", (x, y, top - 0.22),
                (0.012, 0.24, 0.18), exterior, dark)
    # Solid nose access panels: two flush dark rectangles, not stacked boxes.
    for side in (-1.0, 1.0):
        y = _y(1.35)
        width, top, bottom, mid = fuselage_station_at(y)
        x = fuselage_side_x(y, mid + 0.10, side, offset=0.004)
        box(f"NosePanel{side:+.0f}", (x, y, mid + 0.10), (0.006, 0.55, 0.30),
            exterior, dark)


def build_turrets(exterior, mats):
    dark, frame = mats["dark"], mats["frame"]
    # Martin 250CE dorsal turret: a low power dome on the fuselage centreline
    # behind the cockpit (A-20G-20 onward; earlier blocks had a hand-held gun).
    y = _y(DORSAL_TURRET_S)
    width, top, _, _ = fuselage_station_at(y)
    rings = []
    for i in range(8):
        phi = 0.5 * math.pi * i / 7.0
        r = 0.58 * math.cos(phi)
        rings.append([(r * math.cos(2 * math.pi * k / 22), y + 0.58 * math.sin(phi),
                       top - 0.02 + 0.34 * math.sin(phi)) for k in range(22)])
    loft("DorsalTurret", rings, exterior, mats["airframe"], cap_start=True,
         cap_end=True, split_angle_deg=50.0)
    # Turret ring and two .50 barrels, pointing forward and slightly up.
    annulus("TurretRing", (0.0, y, top - 0.03), 0.54, 0.62, 24, exterior, frame)
    for side in (-1.0, 1.0):
        cylinder_between(f"DorsalGun{side:+.0f}",
                         (side * 0.10, y + 0.20, top + 0.28),
                         (side * 0.12, y - 0.72, top + 0.22), 0.024, exterior, dark,
                         vertices=8)
    # Ventral tunnel gun: a small blister and a rearward .50 under the fuselage.
    vy = _y(VENTRAL_GUN_S)
    width, top, bottom, mid = fuselage_station_at(vy)
    box("VentralBlister", (0.0, vy, bottom + 0.10), (0.34, 0.70, 0.26),
        exterior, mats["airframe"])
    cylinder_between("VentralGun", (0.0, vy - 0.20, bottom + 0.08),
                     (0.0, vy - 0.95, bottom + 0.02), 0.024, exterior, dark,
                     vertices=8)


def build_guns(exterior, mats):
    """Six fixed .50 M2 guns in the solid nose, pilot-fired (column 6)."""
    dark = mats["dark"]
    # The nose cross-section at s 0.35 is about 0.55 m wide and 0.55 m deep;
    # the six blast tubes sit in two rows of three around the nose centre.
    for side in (-1.0, 1.0):
        for k, (yy, zz) in enumerate(((0.10, -0.50), (0.24, -0.56), (0.38, -0.62))):
            start = (side * yy, _y(0.55), zz)
            end = (side * yy, _y(0.10), zz - 0.01)
            cylinder_between(f"NoseGun{side:+.0f}{k}", start, end, 0.022,
                             exterior, dark, vertices=8)
    # Small blast-tube fairings on the nose skin.
    for side in (-1.0, 1.0):
        for k, yy in enumerate((0.10, 0.24, 0.38)):
            cylinder_between(f"GunFairing{side:+.0f}{k}",
                             (side * yy, _y(0.62), -0.55),
                             (side * yy, _y(0.38), -0.56), 0.038,
                             exterior, mats["metal"], vertices=8)


def build_details(exterior, mats):
    dark, metal = mats["dark"], mats["metal"]
    # Antenna mast and wire anchor behind the turret.
    my = _y(6.20)
    cylinder_between("AntennaMast", (0.0, my, FUSELAGE_TOP(my) - 0.02),
                     (0.0, my - 0.10, FUSELAGE_TOP(my) + 0.52), 0.014, exterior, dark,
                     vertices=8)
    # Pitot on the port wing leading edge.
    px = -8.6
    _, _, le, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("Pitot", (px, le - 0.05, pz), (px, le + 0.60, pz), 0.014,
                     exterior, metal, vertices=8)
    # DF loop on the cabin roof behind the turret.
    dy = _y(5.85)
    cylinder_between("DfLoopPost", (0.0, dy, FUSELAGE_TOP(dy)),
                     (0.0, dy, FUSELAGE_TOP(dy) + 0.10), 0.012, exterior, dark,
                     vertices=6)
    cylinder("DfLoop", (0.0, dy, FUSELAGE_TOP(dy) + 0.15), 0.11, 0.026, exterior, dark,
             axis=(0.0, 1.0, 0.0), vertices=16)
    # Tail navigation light.
    cylinder("TailLight", (0.0, _y(FUSELAGE_END_S) - 0.02, 0.60), 0.035, 0.05,
             exterior, mats["glass"], axis=(0.0, 1.0, 0.0), vertices=10)


def build_panel_lines(exterior, mats):
    line = mats["panel_line"]
    for st in (1.2, 2.2, 3.2, 4.2, 5.2, 6.4, 7.6, 8.8, 10.0, 11.2, 12.4, 13.6, 14.4):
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


def shift_to_cog():
    """Move the finished visual model so its origin is the sim CoG.

    The paint bake and the per-part bounds are computed in the drawing frame;
    this is a pure world +Z translation of every root object, so a child of a
    moving empty (propeller blades, gear parts) follows exactly once.
    """
    for obj in bpy.data.objects:
        if obj.parent is None:
            obj.location.z += COG_Z_SHIFT
    bpy.context.view_layer.update()


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "a20g", "model")
    source_dir = os.path.join(root, "art", "aircraft", "a20g")
    os.makedirs(model_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    paint_path = os.path.join(texture_dir, "a20g_paint_albedo.png")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))

    if not os.path.exists(paint_path):
        placeholder = bpy.data.images.new("a20g_paint_placeholder", 8, 8)
        placeholder.pixels = [0.55, 0.56, 0.58, 1.0] * 64
        placeholder.filepath_raw = paint_path
        placeholder.file_format = "PNG"
        placeholder.save()

    mats = {
        "airframe": image_material(
            "airframe", paint_path,
            os.path.join(texture_dir, "a20g_camo_normal.png"),
            roughness=0.62, metallic=0.03, uv_scale=1.0,
            orm_path=os.path.join(texture_dir, "a20g_camo_orm.png")),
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

    if os.environ.get("A20G_BOUNDS"):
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
                  f"z {lo[2]+COG_Z_SHIFT:.3f}..{hi[2]+COG_Z_SHIFT:.3f} "
                  f"({hi[2]-lo[2]:.3f})")

    if os.environ.get("A20G_ALL_BOUNDS"):
        import mathutils
        for obj in collection_objects(exterior):
            if obj.type != "MESH":
                continue
            pts = [obj.matrix_world @ mathutils.Vector(c) for c in obj.bound_box]
            lo = [min(p[i] for p in pts) for i in range(3)]
            hi = [max(p[i] for p in pts) for i in range(3)]
            if lo[1] < -9.6 or hi[1] > 5.2:
                print(f"FAR {obj.name}: x {lo[0]:.2f}..{hi[0]:.2f} y {lo[1]:.2f}..{hi[1]:.2f} z {lo[2]:.2f}..{hi[2]:.2f}")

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
                          os.path.join(texture_dir, "a20g_camo_normal.png"),
                          size=4096, cage_extrusion=0.015, max_ray_distance=0.03)
        ao_path = os.path.join(texture_dir, "a20g_camo_ao.png")
        bake_atlas_ao(painted, ao_path)
        attach_occlusion(mats["airframe"], ao_path)
        bake_paint(painted, "a20g", paint_path, size=4096)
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

    # Move the finished visual frame onto the sim CoG (pure +Z translation).
    shift_to_cog()

    scene = bpy.context.scene
    scene["aircraft_id"] = "a20g"
    scene["display_name"] = "Douglas A-20G-20-DO Havoc"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    scene["model_variant"] = "A-20G-20-DO, two R-2600-23, tricycle gear, Martin 250CE turret, ventral gun"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "a20g.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = os.path.join(model_dir, "a20g_lod0.glb")
    export_glb(glb_path, collection_objects(exterior))
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
