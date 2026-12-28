"""Build the showcase 4K PBR Junkers Ju 52/3m g4e/g7e (Protected ADR-0015).

G6+HU, 10./TG 4 (Transportgeschwader 4), WNr 5074, Western Front, June 1944.
Three exposed 9-cylinder BMW 132A-3 radial engines (center nose + two wing
nacelles) with sculpted NACA cowlings, rolled intake lips, pushrods, collector
exhausts & ventral oil-cooler scoops; 4K PBR Junkers corrugated Duralumin
(`Wellblech`) relief via `tools/blender/build_ju52_skin.py`; Junkers
Doppelfluegel full-span trailing-edge flaps & ailerons on structural actuator
brackets; real stepped flight-deck windshield cutout revealing a sealed
RLM 02/66 interior with dual control columns, throttle pedestal & seated
Pilot/Co-Pilot silhouettes; recessed tinted cabin windows; starboard cargo
door seam & handle recess; open dorsal B-Stand MG 15 gunner ring; twin
under-tailplane bracing struts; DF loop, radio aerials, wing pitot & nav
lights; and fixed unspatted main & tail undercarriage at exact ground contact.

Shape source: Office of Naval Intelligence (US Navy) 1943 three-view,
public domain (PD-USGov-Military), committed with a sibling `.LICENSE`; the
outlines are `art/aircraft/ju52-3m/profiles.json`, traced by
`tools/blueprint_clean.py` + `tools/blueprint_extract.py`. Paint & markings
align with `art/aircraft/ju52-3m/scheme.json` (zero swastikas, no yellow
theatre band).

Run:

    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
        --python tools/blender/build_ju52.py

Fast shape pass (no atlas or 4K skin bake):

    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background \
        --threads 6 --python tools/blender/build_ju52.py
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_blueprint import Blueprint, Curve, Planform, span_stations  # noqa: E402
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
)
from skin_closure import close_skin  # noqa: E402
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)

# ---------------------------------------------------------------------------
# Dimensions and frame (metres; Blender +Y nose, +Z up, origin at the sim CoG)
# ---------------------------------------------------------------------------

ID = "ju52-3m"
SPAN = 29.25
SPAN_HALF = SPAN / 2.0
LENGTH = 18.90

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
DORSAL_GUN_S = 6.10
FIN_LE_S = 15.55
RUDDER_HINGE_S = 17.45
FUSELAGE_END_S = 17.95
TAIL_POINT_Z = 0.65

# Stepped cockpit greenhouse envelope matching ONI side & plan silhouettes.
CANOPY_TOP = Curve([], anchors=[
    (_y(1.92), _z(0.795)), (_y(2.05), _z(0.95)), (_y(2.20), _z(1.105)),
    (_y(2.40), _z(1.205)), (_y(2.65), _z(1.285)), (_y(2.90), _z(1.345)),
    (_y(3.10), _z(1.385)), (_y(3.25), _z(1.415)), (_y(3.42), _z(1.42))])
CANOPY_HALF = Curve([], anchors=[
    (_y(1.92), 0.46), (_y(2.10), 0.56), (_y(2.40), 0.64),
    (_y(2.80), 0.70), (_y(3.15), 0.72), (_y(3.42), 0.68)])

# Rectangular-box fuselage with strongly rounded corners (published 1.80 m wide).
# Lowered shoulder under s = 1.92..3.45 creates the iconic stepped Ju 52 flight deck.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(-0.10), _y(FUSELAGE_END_S + 0.2))],
    anchors=[(_y(0.00), _z(0.02)), (_y(0.50), _z(0.36)),
             (_y(1.00), _z(0.65)), (_y(1.50), _z(0.65)),
             (_y(1.92), _z(0.66)), (_y(2.20), _z(0.70)),
             (_y(2.55), _z(0.78)), (_y(2.90), _z(0.92)),
             (_y(3.20), _z(1.16)), (_y(3.45), _z(1.38)),
             (_y(3.70), _z(1.43)), (_y(4.00), _z(1.445)),
             (_y(5.00), _z(1.425)), (_y(6.00), _z(1.415)),
             (_y(7.00), _z(1.375)), (_y(8.00), _z(1.335)),
             (_y(9.00), _z(1.285)), (_y(10.00), _z(1.235)),
             (_y(11.00), _z(1.20)), (_y(12.00), _z(1.135)),
             (_y(13.00), _z(1.095)), (_y(14.00), _z(1.055)),
             (_y(15.00), _z(1.015)), (_y(15.55), _z(0.86)),
             (_y(16.50), _z(0.62)), (_y(17.45), _z(0.46)),
             (_y(FUSELAGE_END_S), TAIL_POINT_Z)],
    radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(-0.10), _y(FUSELAGE_END_S + 0.2))],
    anchors=[(_y(0.00), _z(-0.02)), (_y(0.50), _z(-0.36)),
             (_y(1.00), _z(-0.65)), (_y(1.40), _z(-0.815)),
             (_y(2.00), _z(-0.92)), (_y(2.60), _z(-1.08)),
             (_y(3.20), _z(-1.20)), (_y(4.00), _z(-1.27)),
             (_y(5.00), _z(-1.30)), (_y(6.00), _z(-1.315)),
             (_y(7.00), _z(-1.30)), (_y(8.00), _z(-1.245)),
             (_y(9.00), _z(-1.13)), (_y(10.00), _z(-1.015)),
             (_y(11.00), _z(-0.89)), (_y(12.00), _z(-0.765)),
             (_y(13.00), _z(-0.635)), (_y(14.00), _z(-0.505)),
             (_y(15.00), _z(-0.365)), (_y(16.00), _z(-0.225)),
             (_y(17.00), _z(-0.115)), (_y(17.42), _z(-0.07)),
             (_y(17.75), _z(0.18)), (_y(FUSELAGE_END_S), TAIL_POINT_Z)],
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
             (_y(17.55), 0.21), (_y(FUSELAGE_END_S), 0.04)],
    radius=2)

CORNER_RADIUS_TOP = 0.22
CORNER_RADIUS_BOTTOM = 0.15

# Wing planform from ONI 1943 drawing (band x=3.25..4.75 interpolated across nacelles).
WING_ROOT_X = 1.70
WING_TIP_X = 14.35
_WING_RAW = BP.planform(y_min=_y(9.6), y_max=_y(2.7), x_min=WING_ROOT_X)
WING_STATIONS = []
for _x, _le, _te in _WING_RAW:
    if 3.25 <= _x <= 4.75 or _x > WING_TIP_X:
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
WING_BREAK_X = 2.40
WING_DIHEDRAL = math.radians(5.0)
WING_INCIDENCE = math.radians(1.5)
WING_ROOT_THICKNESS = 0.19
WING_TIP_THICKNESS = 0.12

# Horizontal tailplane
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

# Three 9-cylinder BMW 132A-3 radial engines with 2.90 m Junkers 2-blade metal propellers
NACELLE_X = 3.95
NACELLE_Z = -0.30
NACELLE_FRONT_S = 2.10
NACELLE_REAR_S = 5.30
NACELLE_RADIUS = 0.65
SPINNER_TIP_S = 1.85
PROP_S = 1.98
PROP_RADIUS = 2.90 / 2.0

CENTRE_COWL_FRONT_S = 0.36
CENTRE_COWL_REAR_S = 1.55
CENTRE_COWL_RADIUS = 0.70
CENTRE_SPINNER_TIP_S = 0.00
CENTRE_PROP_S = 0.18

# Fixed unspatted undercarriage (exact flight-model ground contacts)
MAIN_GEAR_X = 2.00
MAIN_WHEEL_S = 4.45
MAIN_WHEEL_RADIUS = 0.38
MAIN_CONTACT_Z = -2.655
TAIL_WHEEL_S = 17.70
TAIL_WHEEL_RADIUS = 0.19
TAIL_CONTACT_Z = -0.125
MAIN_AXLE_Z = MAIN_CONTACT_Z + MAIN_WHEEL_RADIUS
TAIL_AXLE_Z = TAIL_CONTACT_Z + TAIL_WHEEL_RADIUS


# ---------------------------------------------------------------------------
# Geometry Helpers
# ---------------------------------------------------------------------------


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Store integer airframe part tag (0..6) in corner colour attribute for 4K skin synthesis.

    0 = fuselage & canopy roof
    1 = wing
    2 = engine cowlings & nacelles
    3 = tailplane
    4 = vertical fin
    5 = control surfaces (Doppelfluegel flaps/ailerons, elevators, rudder)
    6 = gear fairings & misc airframe fairings
    """
    if obj.type != "MESH":
        return
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * len(attr.data))


def empty(name: str, location, collection) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.22
    obj.location = location
    return obj


def parent_keep(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def maybe_join(name: str, parts: list[bpy.types.Object], collection) -> bpy.types.Object:
    if len(parts) == 1:
        parts[0].name = name
        return parts[0]
    return join_meshes(name, parts, collection)


def clean_tube(name: str, points, radius: float, collection, mat, sides: int = 6) -> bpy.types.Object:
    """Lightweight smooth multi-segment circular tube along polyline."""
    pts = [Vector(p) for p in points]
    if len(pts) < 2:
        raise ValueError(f"{name}: need >= 2 points")
    rings = []
    prev_n = None
    for idx, p in enumerate(pts):
        if idx == 0:
            t = (pts[1] - pts[0]).normalized()
        elif idx == len(pts) - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[idx + 1] - pts[idx - 1]).normalized()
        if t.length < 1e-6:
            t = Vector((0.0, 1.0, 0.0))
        if prev_n is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.85 else Vector((1.0, 0.0, 0.0))
            n = t.cross(ref).normalized()
        else:
            n = prev_n - t * prev_n.dot(t)
            if n.length < 1e-6:
                ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.85 else Vector((1.0, 0.0, 0.0))
                n = t.cross(ref).normalized()
            else:
                n.normalize()
        prev_n = n
        b = t.cross(n).normalized()
        ring = []
        for k in range(sides):
            ang = math.tau * k / sides
            off = (n * math.cos(ang) + b * math.sin(ang)) * radius
            ring.append(tuple(p + off))
        rings.append(ring)
    return loft(name, rings, collection, mat, cap_start=True, cap_end=True, split_angle_deg=50.0)


def ellipse_y(x: float, yy: float, zc: float, rx: float, rz: float, n: int = 24):
    return [
        (x + rx * math.cos(a), yy, zc + rz * math.sin(a))
        for a in (math.tau * i / n for i in range(n))
    ]


def contoured_tyre(name: str, center, radius: float, width: float, collection, mat,
                   radial_seg: int = 28, tread: bool = True) -> bpy.types.Object:
    """Contoured heavy Ju 52 transport tyre loft (exact outer radius for ground contact)."""
    cx, cy, cz = center
    hw = width * 0.5
    r_rim = radius * 0.48
    r_sh = radius * 0.88
    profile = [
        (-hw * 0.88, r_rim),
        (-hw * 1.00, r_rim + (r_sh - r_rim) * 0.45),
        (-hw * 0.95, r_sh),
        (-hw * 0.70, radius * 0.985),
        (-hw * 0.34, radius),
        (hw * 0.34, radius),
        (hw * 0.70, radius * 0.985),
        (hw * 0.95, r_sh),
        (hw * 1.00, r_rim + (r_sh - r_rim) * 0.45),
        (hw * 0.88, r_rim),
    ]
    verts, faces = [], []
    np_len = len(profile)
    for i in range(radial_seg):
        ang = math.tau * i / radial_seg
        ca, sa = math.cos(ang), math.sin(ang)
        t_mod = (1.0 - 0.008 * ((i + 1) % 2)) if tread else 1.0
        for j, (dx, rr) in enumerate(profile):
            r_use = rr * t_mod if (tread and j in (4, 5)) else rr
            verts.append((cx + dx, cy + r_use * ca, cz + r_use * sa))
    for i in range(radial_seg):
        ni = (i + 1) % radial_seg
        for j in range(np_len):
            nj = (j + 1) % np_len
            faces.append((i * np_len + j, ni * np_len + j, ni * np_len + nj, i * np_len + nj))
    return mesh_object(name, verts, faces, collection, mat, smooth=True, split_angle_deg=48.0)


def stations(s0: float, s1: float, step: float) -> list[float]:
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


def fuselage_station_at(y: float):
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.44 * (top - bottom)
    return width, top, bottom, mid


def section_radii(width: float, top: float, bottom: float):
    height = max(top - bottom, 1e-6)
    r_top = min(CORNER_RADIUS_TOP, 0.40 * height, 0.45 * width)
    r_bottom = min(CORNER_RADIUS_BOTTOM, 0.40 * height, 0.45 * width)
    return max(r_top, 1e-4), max(r_bottom, 1e-4)


def box_section(y: float, half_width: float, z_top: float, z_bottom: float, inset: float = 0.0):
    """Clean rounded-rectangle Ju 52 fuselage ring (36 verts per ring; corrugation via 4K normal)."""
    w = max(half_width - inset, 1e-3)
    t = z_top - inset
    b = z_bottom + inset
    if t <= b + 0.02:
        mid = 0.5 * (t + b)
        t, b = mid + 0.01, mid - 0.01
    r_top, r_bot = section_radii(w, t, b)

    def line(x0, z0, x1, z1, n):
        return [(x0 + (x1 - x0) * i / (n - 1), z0 + (z1 - z0) * i / (n - 1)) for i in range(n)]

    def arc(cx, cz, r, a0, a1, n):
        return [(cx + r * math.cos(a0 + (a1 - a0) * i / (n - 1)),
                 cz + r * math.sin(a0 + (a1 - a0) * i / (n - 1))) for i in range(n)]

    q = 0.5 * math.pi
    pts = []
    pts += line(w, b + r_bot, w, t - r_top, 8)                      # starboard flank
    pts += arc(w - r_top, t - r_top, r_top, 0.0, q, 7)[1:]          # top-right corner
    pts += line(w - r_top, t, -(w - r_top), t, 8)[1:]               # flat roof
    pts += arc(-(w - r_top), t - r_top, r_top, q, 2 * q, 7)[1:]     # top-left corner
    pts += line(-w, t - r_top, -w, b + r_bot, 8)[1:]                # port flank
    pts += arc(-(w - r_bot), b + r_bot, r_bot, 2 * q, 3 * q, 5)[1:] # bottom-left corner
    pts += line(-(w - r_bot), b, w - r_bot, b, 6)[1:]               # flat belly
    pts += arc(w - r_bot, b + r_bot, r_bot, 3 * q, 4 * q, 5)[1:-1]  # bottom-right corner
    return [(x, y, z) for x, z in pts]


def fuselage_side_x(y: float, z: float, side: float, offset: float = 0.006) -> float:
    width, z_top, z_bottom, _ = fuselage_station_at(y)
    r_top, r_bot = section_radii(width, z_top, z_bottom)
    if z >= z_top - r_top:
        dz = min(r_top, max(0.0, z - (z_top - r_top)))
        x = (width - r_top) + math.sqrt(max(0.0, r_top * r_top - dz * dz))
    elif z <= z_bottom + r_bot:
        dz = min(r_bot, max(0.0, (z_bottom + r_bot) - z))
        x = (width - r_bot) + math.sqrt(max(0.0, r_bot * r_bot - dz * dz))
    else:
        x = width
    return side * (x + offset)


# ---------------------------------------------------------------------------
# Fuselage, Real Flight-Deck Cutout, RLM 02/66 Interior & Stepped Windshield
# ---------------------------------------------------------------------------


def build_flight_deck_interior(exterior, mats):
    """Sealed RLM 02/66 Ju 52 flight-deck interior strictly inset inside fuselage & canopy BVH.

    Visible through the clear 3-pane stepped windshield & sliding side windows:
    glare shield, instrument panel with dial bezels, central 3-engine throttle
    pedestal (6 levers), dual control columns with Junkers horn yokes, armored
    seats, and seated Luftwaffe Pilot & Co-Pilot silhouettes.
    """
    z_floor = 0.56

    # Sealed RLM 02/66 cockpit tub strictly inset inside fuselage shoulder & canopy walls
    tub_specs = [
        (2.08, 0.44, 0.90),
        (2.38, 0.54, 0.96),
        (2.75, 0.60, 1.06),
        (3.15, 0.62, 1.18),
        (3.40, 0.56, 1.28),
    ]
    tub_rings = []
    for st, hw, z_hi in tub_specs:
        y = _y(st)
        tub_rings.append([
            (-hw, y, z_hi),
            (-hw, y, z_floor),
            (hw, y, z_floor),
            (hw, y, z_hi),
        ])
    # Build open-top U-channel floor + side walls + forward/aft bulkheads
    verts, faces = [], []
    for r in tub_rings:
        verts.extend(r)
    for i in range(len(tub_rings) - 1):
        b0, b1 = i * 4, (i + 1) * 4
        for k in range(3):
            faces.append((b0 + k, b0 + k + 1, b1 + k + 1, b1 + k))
    # Forward & aft closing bulkheads
    faces.append((0, 1, 2, 3))
    last = (len(tub_rings) - 1) * 4
    faces.append((last + 3, last + 2, last + 1, last))
    mesh_object("FlightDeckTub", verts, faces, exterior, mats["interior_rlm02"],
                smooth=False)

    # Rear cabin bulkhead wall behind pilot/co-pilot seats (RLM 66 dark grey)
    y_aft = _y(3.38)
    box("FlightDeckAftBulkhead", (0.0, y_aft, 1.14), (1.10, 0.05, 1.08),
        exterior, mats["interior_rlm66"])
    # Forward firewall bulkhead under instrument panel
    box("FlightDeckFwdBulkhead", (0.0, _y(2.08), 0.78), (0.86, 0.05, 0.42),
        exterior, mats["interior_rlm66"])

    # Main flight instrument panel (RLM 66) & matte anti-glare coaming shield
    box("FlightDeckInstrumentPanel", (0.0, _y(2.32), 0.94), (0.94, 0.12, 0.34),
        exterior, mats["cockpit_dark"])
    box("FlightDeckGlareShield", (0.0, _y(2.26), 1.11), (0.90, 0.24, 0.032),
        exterior, mats["cockpit_dark"])
    # Machined instrument dial bezels (flight instruments + 3-engine cluster)
    for dx in (-0.34, -0.22, -0.10, 0.02, 0.14, 0.26, 0.36):
        cylinder(f"InstrBezel_{dx:+.2f}", (dx, _y(2.39), 0.99), 0.034, 0.016,
                 exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=10)
    for dx in (-0.28, -0.14, 0.0, 0.14, 0.28):
        cylinder(f"InstrBezelLo_{dx:+.2f}", (dx, _y(2.39), 0.89), 0.030, 0.016,
                 exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=10)

    # Central 3-engine BMW 132 throttle / mixture / pitch pedestal (6 levers!)
    box("FlightDeckPedestal", (0.0, _y(2.54), 0.80), (0.20, 0.34, 0.36),
        exterior, mats["cockpit_dark"])
    for ti in range(6):
        tx = -0.068 + ti * 0.027
        cylinder_between(f"ThrottleLever{ti}", (tx, _y(2.50), 0.97), (tx, _y(2.43), 1.10),
                         0.006, exterior, mats["metal_hub"], vertices=6)
        cylinder(f"ThrottleKnob{ti}", (tx, _y(2.43), 1.105), 0.011, 0.016,
                 exterior, mats["cockpit_dark"], axis=(1, 0, 0), vertices=6)

    # Side-by-side Luftwaffe Pilot (port, -X) & Co-Pilot (starboard, +X)
    for sx, role in ((-0.31, "Pilot"), (0.31, "CoPilot")):
        py = _y(2.94)
        seat_z = 0.76
        box(f"{role}SeatPan", (sx, py, seat_z), (0.34, 0.34, 0.055),
            exterior, mats["interior_rlm02"])
        box(f"{role}SeatBack", (sx, py - 0.15, seat_z + 0.26), (0.32, 0.048, 0.46),
            exterior, mats["interior_rlm02"])

        # Dual Junkers control column & curved horn control wheel
        cylinder_between(f"{role}ControlCol", (sx, _y(2.56), seat_z - 0.14), (sx, _y(2.68), seat_z + 0.28),
                         0.018, exterior, mats["cockpit_dark"], vertices=8)
        box(f"{role}YokeBar", (sx, _y(2.68), seat_z + 0.28), (0.24, 0.022, 0.022),
            exterior, mats["cockpit_dark"])
        for hs in (-1.0, 1.0):
            cylinder(f"{role}YokeGrip_{hs:+.0f}", (sx + hs * 0.115, _y(2.68), seat_z + 0.345),
                     0.013, 0.115, exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=6)

        # Seated Luftwaffe transport crew silhouette (blue-grey flight jacket, yellow life vest, LKpW helmet)
        box(f"{role}Torso", (sx, py, seat_z + 0.24), (0.25, 0.17, 0.29),
            exterior, mats["pilot_jacket"])
        box(f"{role}Shoulders", (sx, py + 0.01, seat_z + 0.37), (0.32, 0.15, 0.095),
            exterior, mats["pilot_jacket"])
        box(f"{role}LifeVest", (sx, py + 0.025, seat_z + 0.40), (0.21, 0.16, 0.055),
            exterior, mats["pilot_life_vest"])
        cylinder(f"{role}Neck", (sx, py + 0.015, seat_z + 0.46), 0.042, 0.055,
                 exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8)
        head_rings = [
            [(sx + rx * math.cos(a), py + 0.030 + ry * math.sin(a), seat_z + dz)
             for a in (math.tau * i / 12 for i in range(12))]
            for dz, rx, ry in (
                (0.47, 0.058, 0.068),
                (0.525, 0.082, 0.094),
                (0.575, 0.078, 0.088),
                (0.608, 0.042, 0.048),
            )
        ]
        loft(f"{role}Helmet", head_rings, exterior, mats["leather"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)
        box(f"{role}Goggles", (sx, py + 0.118, seat_z + 0.542), (0.098, 0.022, 0.032),
            exterior, mats["cockpit_dark"])


def build_fuselage_and_cockpit(exterior, mats):
    """Junkers Ju 52/3m rectangular box fuselage (starting at engine firewall s=1.60),
    real flight-deck cutout, faceted angular stepped windshield, sealed RLM 02/66
    flight deck, 6 recessed tinted cabin windows per flank, starboard cargo door,
    and open dorsal B-Stand MG 15 gunner ring.
    """
    # Start fuselage cleanly at s = 1.12 (behind the exposed center BMW 132A-3 cowling!)
    # so the round nose NACA cowling & 9-cylinder radial engine stand out authentically!
    longitudinal = sorted(set(
        stations(1.12, 3.80, 0.22)
        + [1.40, 3.85, 4.00, 4.20, 4.40, 4.55]
        + stations(3.80, 15.60, 0.40)
        + stations(15.60, FUSELAGE_END_S, 0.24)
    ))
    rings = []
    for st in longitudinal:
        y = _y(st)
        w, top, bot, _ = fuselage_station_at(y)
        # Smooth transition collar at firewall s = 1.12..1.42 to mate cleanly inside CentreCowl
        if st < 1.42:
            f_fw = max(0.0, min(1.0, (st - 1.12) / 0.30))
            w = 0.61 + (w - 0.61) * f_fw
            top = (THRUST_Z + 0.64) + (top - (THRUST_Z + 0.64)) * f_fw
            bot = (THRUST_Z - 0.65) + (bot - (THRUST_Z - 0.65)) * f_fw
        rings.append(box_section(y, w, top, bot))

    fuse = loft("Fuselage", rings, exterior, mats["airframe"],
                cap_start=True, cap_end=True, split_angle_deg=32.0)

    # Real carved flight-deck cutout + recessed ventral Goerz Gv 219d sighting hatch (Spec 0107)!
    bm = bmesh.new()
    bm.from_mesh(fuse.data)
    bm.faces.ensure_lookup_table()
    to_delete = []
    for f in bm.faces:
        c = f.calc_center_median()
        s_c = NOSE_Y - c.y
        if 2.18 <= s_c <= 3.38 and c.z >= FUSELAGE_TOP(c.y) - 0.14 and abs(c.x) <= CANOPY_HALF(c.y) - 0.04:
            to_delete.append(f)
            continue
        # Recessed ventral belly floor sighting cutout aligned with bombing.json opticalFlatBody [0.80, 0.0, 0.95] (s=4.20)
        if 3.95 <= s_c <= 4.50 and abs(c.x) <= 0.28 and c.z <= FUSELAGE_BOTTOM(c.y) + 0.08:
            to_delete.append(f)
            continue
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")

    # Guarantee every fuselage face normal points strictly outward
    bm.normal_update()
    for f in bm.faces:
        c = f.calc_center_median()
        s_c = max(1.12, min(FUSELAGE_END_S, NOSE_Y - c.y))
        _, z_top, z_bot, _ = fuselage_station_at(_y(s_c))
        radial = Vector((c.x, 0.0, c.z - 0.5 * (z_top + z_bot)))
        if radial.length > 1e-4 and f.normal.dot(radial) < 0.0:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(fuse.data)
    bm.free()
    set_part_tag(fuse, 0)

    # Sealed RLM 02/66 flight-deck interior & seated Pilot/Co-Pilot inside cutout
    build_flight_deck_interior(exterior, mats)

    # Stepped cockpit greenhouse envelope: nearly-horizontal raised side-window sill (1.155 -> 1.207 m)
    # sealed to the nose/shoulder curve by watertight airframe cheek fairings, plus 4 glazed overhead
    # skylight panes (s = 2.42..3.10) ahead of the aft solid roof cap (s = 3.10..3.44).
    front_s, side_s, roof_s = 2.12, 2.22, 2.42
    y_front, y_side, y_roof = _y(front_s), _y(side_s), _y(roof_s)
    z_b_fwd = FUSELAGE_TOP(y_front) + 0.008
    z_b_side = 1.155
    z_t = CANOPY_TOP(y_roof) + 0.006
    w_low = CANOPY_HALF(y_side) - 0.010
    w_top = CANOPY_HALF(y_roof) - 0.022
    stagger = side_s - front_s

    y_low_m = y_front - 0.015
    z_low_m = z_b_fwd + 0.025
    y_up_m = y_roof + stagger - 0.014
    y_up_c = y_roof + stagger + 0.012

    # Authentic faceted 4-pane center-post V-windscreen (matching IL-2 & D-AQUI photos:
    # two wide gentle-V front panes [-0.46, 0] & [0, +0.46] + angled outer corner panes)
    lower = [
        (-w_low, y_side, z_b_side),
        (-0.46, y_low_m, z_low_m),
        (0.0, y_front, z_b_fwd),
        (0.46, y_low_m, z_low_m),
        (w_low, y_side, z_b_side),
    ]
    upper = [
        (-w_top, y_roof, z_t),
        (-0.44, y_up_m, z_t),
        (0.0, y_up_c, z_t),
        (0.44, y_up_m, z_t),
        (w_top, y_roof, z_t),
    ]

    def make_poly(name: str, verts, faces, mat_key: str = "glass"):
        obj = mesh_object(name, verts, faces, exterior, mats[mat_key],
                          smooth=False, split_angle_deg=60.0)
        # Ensure normal points outward from cockpit center (0, _y(2.85), 1.05)
        bm_p = bmesh.new()
        bm_p.from_mesh(obj.data)
        bm_p.normal_update()
        ctr = Vector((0.0, _y(2.85), 1.05))
        for f in bm_p.faces:
            if f.normal.dot(f.calc_center_median() - ctr) < 0.0:
                f.normal_flip()
        bm_p.normal_update()
        bm_p.to_mesh(obj.data)
        bm_p.free()
        return obj

    def make_pane(name: str, corners, mat_key: str = "glass"):
        return make_poly(name, corners, [(0, 1, 2, 3)], mat_key)

    # Authentic 4 crystal-clear optical windshield panes meeting RoofGlassLF/RF cleanly along V-header
    for i, suffix in enumerate(("L", "CL", "CR", "R")):
        make_pane(f"Windscreen{suffix}", [lower[i + 1], lower[i], upper[i], upper[i + 1]], "glass_clear")

    # Watertight airframe cheek skirts sealing raised front-corner & side-window sill down onto fuselage shoulder
    for side, tag in ((-1.0, "L"), (1.0, "R")):
        y_mid_c = _y(2.88)
        zm_b_c = FUSELAGE_TOP(y_mid_c) + 0.008
        y_hm = 0.5 * (y_side + y_mid_c)
        w_f1 = max(w_low + 0.02, fuselage_station_at(y_side)[0])
        w_hm = max(CANOPY_HALF(y_hm) + 0.02, fuselage_station_at(y_hm)[0])
        w_m = max(CANOPY_HALF(y_mid_c) + 0.02, fuselage_station_at(y_mid_c)[0])
        cheek_specs = [
            (side * 0.002, y_front, z_b_fwd, side * 0.002, y_front, FUSELAGE_TOP(y_front) - 0.05),
            (side * 0.46, y_low_m, z_low_m, side * 0.46, y_low_m, FUSELAGE_TOP(y_low_m) - 0.05),
            (side * w_low, y_side, z_b_side, side * w_f1, y_side, FUSELAGE_TOP(y_side) - 0.05),
            (side * (CANOPY_HALF(y_hm) - 0.009), y_hm, 0.5 * (z_b_side + zm_b_c),
             side * w_hm, y_hm, FUSELAGE_TOP(y_hm) - 0.05),
            (side * (CANOPY_HALF(y_mid_c) - 0.008), y_mid_c, zm_b_c,
             side * w_m, y_mid_c, FUSELAGE_TOP(y_mid_c) - 0.05),
        ]
        cheek_rings = []
        for xt, yt, zt_c, xb, yb, zb_c in cheek_specs:
            # Thin watertight outer cheek wall (stays strictly outside the interior cockpit liner)
            ring = [
                (xt - side * 0.006, yt, zt_c - 0.008),
                (xt, yt, zt_c),
                (xb, yb, zb_c),
                (xb - side * 0.008, yb, zb_c),
            ]
            cheek_rings.append(ring if side > 0 else list(reversed(ring)))
        cheek_obj = loft(f"CanopySillCheek{tag}", cheek_rings, exterior, mats["airframe"],
                         cap_start=True, cap_end=True, split_angle_deg=35.0)
        set_part_tag(cheek_obj, 0)

    # Sliding side windows (forward & aft panes per flank, divided by vertical bow at s=2.88)
    y_mid = _y(2.88)
    y_aft = _y(3.42)
    zm_b = FUSELAGE_TOP(y_mid) + 0.008
    zm_t = CANOPY_TOP(y_mid) - 0.008
    za_b = FUSELAGE_TOP(y_aft) + 0.008
    za_t = CANOPY_TOP(y_aft) - 0.008
    for side in (-1.0, 1.0):
        end = 0 if side < 0 else 4
        xm_b = side * (CANOPY_HALF(y_mid) - 0.008)
        xm_t = side * (CANOPY_HALF(y_mid) - 0.018)
        xa_b = side * (CANOPY_HALF(y_aft) - 0.008)
        xa_t = side * (CANOPY_HALF(y_aft) - 0.018)

        make_pane(f"SideGlass{side:+.0f}F",
                  [lower[end], (xm_b, y_mid, zm_b), (xm_t, y_mid, zm_t), upper[end]], "glass")
        make_pane(f"SideGlass{side:+.0f}A",
                  [(xm_b, y_mid, zm_b), (xa_b, y_aft, za_b), (xa_t, y_aft, za_t), (xm_t, y_mid, zm_t)], "glass")

    # Glazed overhead greenhouse skylights (s = 2.42..3.10) meeting the faceted V-windscreen header seamlessly
    sky_aft_s = 3.10
    y_sky_aft = _y(sky_aft_s)
    z_sky_aft = CANOPY_TOP(y_sky_aft) - 0.008
    for side, tag in ((-1.0, "L"), (1.0, "R")):
        end, mid_u = (0, 1) if side < 0 else (4, 3)
        xo_m = side * (CANOPY_HALF(y_mid) - 0.018)
        xo_a = side * (CANOPY_HALF(y_sky_aft) - 0.018)
        lf_v = [upper[end], upper[mid_u], upper[2], (0.0, y_mid, zm_t), (xo_m, y_mid, zm_t)]
        lf_f = [(0, 1, 2, 3, 4)] if side < 0 else [(4, 3, 2, 1, 0)]
        la_c = [(xo_m, y_mid, zm_t), (0.0, y_mid, zm_t), (0.0, y_sky_aft, z_sky_aft), (xo_a, y_sky_aft, z_sky_aft)]
        make_poly(f"RoofGlass{tag}F", lf_v, lf_f, "glass")
        make_pane(f"RoofGlass{tag}A", la_c if side < 0 else list(reversed(la_c)), "glass")

    # Solid rear canopy roof fairing from aft skylight bow (s=3.10) back into cabin spine (s=3.44)
    roof_rings = []
    for st in stations(sky_aft_s, 3.44, 0.11):
        y = _y(st)
        ww = max(0.06, CANOPY_HALF(y) - 0.018)
        top = CANOPY_TOP(y) + 0.006
        roof_rings.append([(-ww, y, top - 0.042), (ww, y, top - 0.042),
                           (ww, y, top), (-ww, y, top)])
    roof_obj = loft("CanopyRoof", roof_rings, exterior, mats["airframe"],
                    cap_start=True, cap_end=True, split_angle_deg=40.0)
    set_part_tag(roof_obj, 0)

    # Rear aerodynamic fairing collar closing the stepped canopy watertight into cabin roof
    y_r = _y(3.42)
    w_r = CANOPY_HALF(y_r) - 0.016
    z_r = CANOPY_TOP(y_r)
    rear_cap = make_pane(
        "CanopyRearFairing",
        [(-w_r, y_r, FUSELAGE_TOP(y_r) - 0.14), (w_r, y_r, FUSELAGE_TOP(y_r) - 0.14),
         (w_r, y_r, z_r), (-w_r, y_r, z_r)],
        "airframe",
    )
    set_part_tag(rear_cap, 0)

    # Crisp structural greenhouse frames (sill, header, A-pillars, centre post, side rails, skylight bows)
    clean_tube("WindscreenHeader", upper, 0.020, exterior, mats["frame"], sides=6)
    clean_tube("WindscreenSill", lower, 0.020, exterior, mats["frame"], sides=6)
    for i, (bot_p, top_p) in enumerate(zip(lower, upper)):
        if i == 2:
            # Keep exterior center V-post proud outward (+Y) cleanly along the glass ridge
            bot_p = (bot_p[0], bot_p[1] + 0.006, bot_p[2])
            top_p = (top_p[0], top_p[1] + 0.006, top_p[2])
        clean_tube(f"WindscreenPost{i}", [bot_p, top_p], 0.019, exterior, mats["frame"], sides=6)
    clean_tube("CanopyRoofSpine",
               [upper[2], (0.0, y_mid, zm_t), (0.0, y_sky_aft, z_sky_aft)],
               0.018, exterior, mats["frame"], sides=6)
    clean_tube("CanopyRoofMidBow",
               [(-(CANOPY_HALF(y_mid) - 0.018), y_mid, zm_t), (0.0, y_mid, zm_t),
                (CANOPY_HALF(y_mid) - 0.018, y_mid, zm_t)],
               0.017, exterior, mats["frame"], sides=6)
    clean_tube("CanopyRoofAftBow",
               [(-(CANOPY_HALF(y_sky_aft) - 0.018), y_sky_aft, z_sky_aft),
                (0.0, y_sky_aft, z_sky_aft),
                (CANOPY_HALF(y_sky_aft) - 0.018, y_sky_aft, z_sky_aft)],
               0.018, exterior, mats["frame"], sides=6)
    for sign, end in ((-1.0, 0), (1.0, 4)):
        rail = [(sign * (CANOPY_HALF(_y(st)) - 0.016), _y(st), CANOPY_TOP(_y(st)) - 0.006)
                for st in (2.88, sky_aft_s, 3.42)]
        clean_tube(f"CanopyRail{sign:+.0f}", [upper[end], *rail], 0.019, exterior, mats["frame"], sides=6)
        sill = [(sign * (CANOPY_HALF(_y(st)) - 0.008), _y(st), FUSELAGE_TOP(_y(st)) + 0.008)
                for st in (2.88, 3.42)]
        clean_tube(f"CanopySill{sign:+.0f}", [lower[end], *sill], 0.018, exterior, mats["frame"], sides=6)
        clean_tube(f"CanopySideBow{sign:+.0f}",
                   [(sign * (CANOPY_HALF(y_mid) - 0.008), y_mid, zm_b),
                    (sign * (CANOPY_HALF(y_mid) - 0.018), y_mid, zm_t)],
                   0.016, exterior, mats["frame"], sides=6)
    clean_tube("CanopyRearBow",
               [(-w_r, y_r, z_r - 0.016), (w_r, y_r, z_r - 0.016)],
               0.018, exterior, mats["frame"], sides=6)

    # Dual windshield wiper arms parked neatly along top windscreen header (matching interior wiper bosses X=±0.143)
    for sx_s in (-1.0, 1.0):
        x0, x1 = sx_s * 0.143, sx_s * 0.340
        y0 = y_up_c + (y_up_m - y_up_c) * (abs(x0) / 0.44) + 0.012
        y1 = y_up_c + (y_up_m - y_up_c) * (abs(x1) / 0.44) + 0.015
        cylinder_between(
            f"WiperArm_{sx_s:+.0f}",
            (x0, y0, z_t - 0.014),
            (x1, y1, z_t - 0.026),
            0.0055, exterior, mats["dark"], vertices=6,
        )

    # --- 6 Recessed Tinted Cabin Windows per Flank (Cleanly clear of wing, G6+HU & Balkenkreuz!) ---
    # Placed along upper flat cabin wall at Z = +1.00 m (Z = +0.85..+1.15 m),
    # s = 3.90..8.15 (Y = +1.10..-3.15 m): cleanly above wing root & 27 cm above G6+HU!
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        for idx, st_w in enumerate((3.90, 4.75, 5.60, 6.45, 7.30, 8.15)):
            yw = _y(st_w)
            zw = 1.00
            hw_y, hh_z = 0.18, 0.15
            x_back = fuselage_side_x(yw, zw, sign, offset=0.003)
            x_glass = fuselage_side_x(yw, zw, sign, offset=0.010)
            x_frm = fuselage_side_x(yw, zw, sign, offset=0.013)
            # Dark cabin recess backing + tinted translucent glass pane
            box(f"CabinWinBack{side}{idx}", (x_back, yw, zw), (0.004, 2 * hw_y, 2 * hh_z),
                exterior, mats["cockpit_dark"])
            box(f"CabinWinGlass{side}{idx}", (x_glass, yw, zw), (0.004, 2 * hw_y - 0.012, 2 * hh_z - 0.012),
                exterior, mats["window"])
            # Moulded rectangular perimeter frame beading
            pts_f = [
                (x_frm, yw - hw_y, zw - hh_z),
                (x_frm, yw + hw_y, zw - hh_z),
                (x_frm, yw + hw_y, zw + hh_z),
                (x_frm, yw - hw_y, zw + hh_z),
                (x_frm, yw - hw_y, zw - hh_z),
            ]
            clean_tube(f"CabinWinFrame{side}{idx}", pts_f, 0.011, exterior, mats["frame"], sides=5)

    # --- Starboard Paratroop/Cargo Double Door Seam, Hinges & Handle Recess (Y = -5.85..-4.85) ---
    # Cleanly between Balkenkreuz (-4.67) and G6 (-6.12)! Plus port crew/paratroop entry door!
    for sign, lbl, y0, y1, z0, z1, has_split in (
        (1.0, "StbdCargoDoor", -5.85, -4.85, -0.58, 0.92, True),
        (-1.0, "PortCrewDoor", -5.75, -4.85, -0.55, 0.85, False),
    ):
        ym = 0.5 * (y0 + y1)
        x_d = lambda yy, zz, off=0.009: fuselage_side_x(yy, zz, sign, offset=off)
        clean_tube(f"{lbl}Top", [(x_d(y0, z1), y0, z1), (x_d(y1, z1), y1, z1)], 0.009, exterior, mats["frame"], sides=5)
        clean_tube(f"{lbl}Bot", [(x_d(y0, z0), y0, z0), (x_d(y1, z0), y1, z0)], 0.009, exterior, mats["frame"], sides=5)
        clean_tube(f"{lbl}Fwd", [(x_d(y1, z0), y1, z0), (x_d(y1, z1), y1, z1)], 0.009, exterior, mats["frame"], sides=5)
        clean_tube(f"{lbl}Aft", [(x_d(y0, z0), y0, z0), (x_d(y0, z1), y0, z1)], 0.009, exterior, mats["frame"], sides=5)
        if has_split:
            clean_tube(f"{lbl}Split", [(x_d(ym, z0), ym, z0), (x_d(ym, z1), ym, z1)], 0.009, exterior, mats["frame"], sides=5)
        for zh in (z0 + 0.25, 0.5 * (z0 + z1), z1 - 0.25):
            box(f"{lbl}Hinge_{zh:+.2f}", (x_d(y0, zh, 0.015), y0, zh),
                (0.020, 0.068, 0.032), exterior, mats["metal_strut"])
        # Recessed handle & brushed metal latch bar
        yh = ym + 0.14 if has_split else y1 - 0.16
        zh = 0.12
        xh = x_d(yh, zh, 0.011)
        box(f"{lbl}HandleRecess", (xh, yh, zh), (0.014, 0.11, 0.14), exterior, mats["cockpit_dark"])
        cylinder_between(f"{lbl}HandleBar", (xh + sign * 0.013, yh - 0.04, zh),
                         (xh + sign * 0.013, yh + 0.04, zh), 0.009, exterior, mats["metal_hub"], vertices=6)

    # Recessed ventral Goerz Gv 219d floor sighting hatch frame + hideable dark interior cap (Spec 0107)
    # Strictly recessed upward inside flat belly contour so ONI 1943 side/top IoU stays unchanged!
    y_h0, y_h1 = _y(4.50), _y(3.95)
    z_hb = float(FUSELAGE_BOTTOM(_y(4.20))) + 0.015
    clean_tube(
        "VentralHatchFrame",
        [(-0.26, y_h0, z_hb), (0.26, y_h0, z_hb), (0.26, y_h1, z_hb), (-0.26, y_h1, z_hb), (-0.26, y_h0, z_hb)],
        0.014, exterior, mats["frame"], sides=6,
    )
    bomb_cap = empty("ExteriorHideCap_bombardier", (0.0, _y(4.20), z_hb + 0.10), exterior)
    parent_keep(
        box("VentralHatchInteriorCap", (0.0, _y(4.22), z_hb + 0.11), (0.58, 0.62, 0.03),
            exterior, mats["cockpit_dark"]),
        bomb_cap,
    )

    # --- Open Dorsal B-Stand MG 15 Gunner Ring, Perspex Windscreen & Articulated MG 15 (s = 6.10, Spec 0107) ---
    yg = _y(DORSAL_GUN_S)
    _, top_g, _, _ = fuselage_station_at(yg)
    dorsal_cap = empty("ExteriorHideCap_dorsal", (0.0, -1.38, 1.92), exterior)
    ring_pts = [(0.36 * math.cos(math.tau * i / 20), yg + 0.36 * math.sin(math.tau * i / 20), top_g + 0.025)
                for i in range(21)]
    rail_pts = [(0.35 * math.cos(math.tau * i / 20), yg + 0.35 * math.sin(math.tau * i / 20), top_g + 0.075)
                for i in range(21)]
    ws_verts, ws_faces = [], []
    n_ws = 10
    for i in range(n_ws + 1):
        ang = math.radians(25.0 + 130.0 * i / n_ws)
        ca, sa = math.cos(ang), math.sin(ang)
        ws_verts.append((0.36 * ca, yg + 0.36 * sa, top_g + 0.03))
        ws_verts.append((0.30 * ca, yg + 0.24 * sa, top_g + 0.25))
    for i in range(n_ws):
        ws_faces.append((2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1))

    dorsal_ring_objs = [
        cylinder("BStandWell", (0.0, yg, top_g - 0.02), 0.34, 0.06,
                 exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=20),
        clean_tube("BStandCoaming", ring_pts, 0.032, exterior, mats["frame"], sides=6),
        clean_tube("BStandTraverseRail", rail_pts, 0.014, exterior, mats["metal_hub"], sides=6),
        mesh_object("BStandWindscreen", ws_verts, ws_faces, exterior, mats["glass_clear"],
                    smooth=True, split_angle_deg=50.0),
        clean_tube("BStandWsFrameTop", [ws_verts[2 * i + 1] for i in range(n_ws + 1)],
                   0.012, exterior, mats["frame"], sides=5),
        cylinder_between("Mg15Pintle", (0.0, yg - 0.28, top_g + 0.06), (0.0, yg - 0.28, top_g + 0.22),
                         0.016, exterior, mats["metal_strut"], vertices=10),
    ]
    for ws_end in (0, n_ws):
        dorsal_ring_objs.append(
            clean_tube(f"BStandWsSide{ws_end}", [ws_verts[2 * ws_end], ws_verts[2 * ws_end + 1]],
                       0.012, exterior, mats["frame"], sides=5)
        )
    for obj_dr in dorsal_ring_objs:
        parent_keep(obj_dr, dorsal_cap)

    # Articulated MG 15 on gun_metal material at exact gunners.json pivot (0.0, -1.38, 1.92), facing aft!
    yaw_dorsal = empty("ExteriorTurretYaw_dorsal", (0.0, -1.38, 1.92), exterior)
    yaw_dorsal.rotation_euler = (0.0, 0.0, -math.pi)
    pitch_dorsal = empty("ExteriorTurretPitch_dorsal", (0.0, 0.0, 0.0), exterior)
    pitch_dorsal.parent = yaw_dorsal
    pitch_dorsal.rotation_euler = (math.radians(8.0), 0.0, 0.0)
    sight_pts = [
        (0.036 * math.cos(math.tau * i / 12), 0.28, 0.055 + 0.036 * math.sin(math.tau * i / 12))
        for i in range(13)
    ]
    mg15_objs = [
        cylinder_between("Mg15Cradle-0.05", (0.0, 0.0, -0.07), (-0.045, 0.0, 0.0),
                         0.010, exterior, mats["metal_strut"], vertices=6),
        cylinder_between("Mg15Cradle+0.05", (0.0, 0.0, -0.07), (0.045, 0.0, 0.0),
                         0.010, exterior, mats["metal_strut"], vertices=6),
        box("Mg15Receiver", (0.0, 0.02, 0.0), (0.068, 0.34, 0.082), exterior, mats["gun_metal"]),
        cylinder_between("Mg15Jacket", (0.0, 0.16, 0.005), (0.0, 0.68, 0.005),
                         0.022, exterior, mats["gun_metal"], vertices=12),
        cylinder_between("Mg15Muzzle", (0.0, 0.68, 0.005), (0.0, 0.79, 0.005),
                         0.014, exterior, mats["gun_metal"], vertices=10),
        clean_tube("Mg15AaSightRing", sight_pts, 0.004, exterior, mats["gun_metal"], sides=5),
        cylinder("Mg15Drum_-0.06", (-0.062, -0.01, 0.06), 0.068, 0.048,
                 exterior, mats["gun_metal"], axis=(0, 1, 0), vertices=14),
        cylinder("Mg15Drum_+0.06", (0.062, -0.01, 0.06), 0.068, 0.048,
                 exterior, mats["gun_metal"], axis=(0, 1, 0), vertices=14),
        cylinder_between("Mg15Butt", (0.0, -0.14, -0.01), (0.0, -0.32, -0.04),
                         0.020, exterior, mats["leather"], vertices=8),
    ]
    for obj_mg in mg15_objs:
        obj_mg.parent = pitch_dorsal


# ---------------------------------------------------------------------------
# Wings, Junkers Doppelfluegel (FlapL/R, AileronL/R), Tailplane, Fin & Struts
# ---------------------------------------------------------------------------


def wing_z(x: float) -> float:
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_BREAK_X)


def wing_planform(t: float):
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    a = abs(t)
    if a > 0.985:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, min(1.0, (a - 0.985) / 0.015))
        scale = math.sqrt(max(0.0, 1.0 - f * f))
        le_y = mid + (le_y - mid) * scale
        te_y = mid + (te_y - mid) * scale
    return x, max(le_y - te_y, 0.004), le_y, wing_z(x)


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t: float, chord_fraction: float, upper: bool):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, _ = naca_offset(0.02, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.0) * (abs(t) ** 1.4)
    dz_inc = (0.5 - chord_fraction) * chord * math.tan(WING_INCIDENCE)
    return (
        x,
        le_y + dy * math.cos(twist) - (dz + dz_inc) * math.sin(twist),
        z_center + (dz + dz_inc) * math.cos(twist) + dy * math.sin(twist),
    )


def build_wing_and_doppelfluegel(exterior, mats):
    """Smooth high-resolution Junkers cantilever wing (4K chordwise Wellblech via normal)
    plus cleanly suspended Junkers Doppelfluegel flaps/ailerons on structural actuator brackets.
    """
    half = [x / SPAN_HALF for x in span_stations(SPAN_HALF, 26)]
    half = sorted(set(half + [0.30 / SPAN_HALF, 0.90 / SPAN_HALF, WING_BREAK_X / SPAN_HALF,
                              NACELLE_X / SPAN_HALF, 0.985, 0.994]))
    span = [-t for t in reversed(half[1:])] + half
    profile_cs = [0.5 * (1.0 - math.cos(math.pi * i / 23)) for i in range(24)]
    rings = []
    for t in span:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.0) * (abs(t) ** 1.4)
        section = []
        for upper, fraction in ([(True, f) for f in profile_cs]
                                + [(False, f) for f in reversed(profile_cs[1:-1])]):
            yc, yt, theta = naca_offset(0.02, 0.4, wing_thickness(t), fraction)
            sign = 1 if upper else -1
            cx = fraction - sign * yt * math.sin(theta)
            cz = yc + sign * yt * math.cos(theta)
            dz = cz * chord + (0.5 - cx) * chord * math.tan(WING_INCIDENCE)
            section.append((
                x,
                le_y - cx * chord * math.cos(twist) - dz * math.sin(twist),
                z_center + dz * math.cos(twist) - cx * chord * math.sin(twist),
            ))
        rings.append(section)
    wing_obj = loft("Wing", rings, exterior, mats["airframe"], cap_start=True, cap_end=True,
                    split_angle_deg=32.0)
    # Carve hidden internal wing-box faces strictly inside the recessed ventral Goerz Gv 219d hatch (|x| <= 0.30 m,
    # completely inside the 1.80 m wide fuselage box -> 0.000 mm exterior change, 100% open bombardier view!)
    bm_w = bmesh.new()
    bm_w.from_mesh(wing_obj.data)
    w_del = [
        f for f in bm_w.faces
        if 3.90 <= (NOSE_Y - f.calc_center_median().y) <= 4.55 and abs(f.calc_center_median().x) <= 0.30
    ]
    if w_del:
        bmesh.ops.delete(bm_w, geom=w_del, context="FACES")
        bm_w.to_mesh(wing_obj.data)
    bm_w.free()
    set_part_tag(wing_obj, 1)

    # Iconic Junkers Doppelfluegel full-span auxiliary wing (FlapL/R, AileronL/R)
    # Clean separate airfoil cleanly dropped below/behind the wing trailing edge (zero Z-fighting!)
    # suspended on visible streamlined structural hinge-actuator brackets!
    df_profile = airfoil_loop(0.03, 0.35, 0.14, count=10)
    for name, t0, t1, n_brk in (
        ("AileronL", -0.955, -0.465, 4),
        ("AileronR", 0.465, 0.955, 4),
        ("FlapL", -0.455, -0.070, 4),
        ("FlapR", 0.070, 0.455, 4),
    ):
        t_mid = 0.5 * (t0 + t1)
        x_mid, chord_mid, le_mid, z_mid = wing_planform(t_mid)
        drop = 0.125
        c_start = 0.72
        c_end = 1.03
        hinge = (x_mid, le_mid - c_start * chord_mid, z_mid - drop)

        df_rings = []
        for i in range(13):
            t = t0 + (t1 - t0) * i / 12.0
            p_le = wing_point(t, c_start, False)
            p_te = wing_point(t, c_end, False)
            # Cleanly suspended below lower trailing edge so there is a crisp visible slot!
            df_chord = max(0.32, p_le[1] - p_te[1])
            z_le = p_le[2] - 0.085
            z_te = p_te[2] - 0.095
            y_le = p_le[1]
            ring = []
            for cx, cz in df_profile:
                py = y_le - cx * df_chord
                pz = z_le + (z_te - z_le) * cx + cz * df_chord * 0.95
                ring.append((p_le[0] - hinge[0], py - hinge[1], pz - hinge[2]))
            df_rings.append(ring)

        obj = loft(name, df_rings, exterior, mats["airframe"], cap_start=True, cap_end=True,
                   split_angle_deg=34.0)
        obj.location = hinge
        set_part_tag(obj, 5)

        # Visible structural Junkers Doppelfluegel hinge-actuator brackets (static on wing TE)
        # Named with "Doppelfluegel*" prefix so consolidate() merges them cleanly into ExteriorMetalStrut/Hub!
        for bi in range(n_brk):
            tb = t0 + (t1 - t0) * (0.12 + 0.76 * bi / max(1, n_brk - 1))
            w_attach_fwd = wing_point(tb, c_start - 0.05, False)
            w_attach_aft = wing_point(tb, c_start + 0.08, False)
            df_pivot = (w_attach_fwd[0], w_attach_fwd[1] - 0.12, w_attach_fwd[2] - 0.095)
            cylinder_between(
                f"DoppelfluegelBracketFwd_{name}_{bi}",
                (w_attach_fwd[0], w_attach_fwd[1], w_attach_fwd[2] + 0.02),
                df_pivot, 0.018, exterior, mats["metal_strut"], vertices=8,
            )
            cylinder_between(
                f"DoppelfluegelBracketAft_{name}_{bi}",
                (w_attach_aft[0], w_attach_aft[1], w_attach_aft[2] + 0.02),
                df_pivot, 0.016, exterior, mats["metal_strut"], vertices=8,
            )
            cylinder(f"DoppelfluegelHingePin_{name}_{bi}", df_pivot, 0.022, 0.06,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=8)


def tail_z(x: float) -> float:
    return TAIL_Z + abs(x) * math.tan(TAIL_DIHEDRAL)


def tail_edges(x: float):
    le_y, te_y = TAIL.edges(x)
    a = abs(x) / TAIL_SPAN_HALF
    if a > 0.97:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.03)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return le_y, te_y


def build_tail(exterior, mats):
    """Horizontal tailplane (split cleanly at elevator hinge), horn-balanced elevators,
    angular vertical fin & horn-balanced rudder, and iconic twin under-tailplane struts.
    """
    half = span_stations(TAIL_SPAN_HALF, 18)
    xs = [-x for x in reversed(half[1:])] + half
    stab_prof = airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=16)

    # Fixed horizontal stabilizer stops cleanly ahead of elevator hinge (66% chord)
    stab_rings = []
    for x in xs:
        le_y, te_y = tail_edges(x)
        chord = max(le_y - te_y, 0.004)
        zc = tail_z(x)
        # Keep full chord at center root (|x| <= 0.16) & rounded tips (|x| >= 0.95*span)
        c_cut = 1.0 if (abs(x) < 0.15 or abs(x) > 0.94 * TAIL_SPAN_HALF) else 0.65
        ring = []
        for cx, cz in stab_prof:
            cx_c = min(cx, c_cut)
            ring.append((x, le_y - cx_c * chord, zc + cz * chord))
        stab_rings.append(ring)
    stab = loft("Tailplane", stab_rings, exterior, mats["airframe"],
                cap_start=True, cap_end=True, split_angle_deg=32.0)
    set_part_tag(stab, 3)

    # Cleanly separated ElevatorL & ElevatorR with crisp 15 mm hinge gap (zero Z-fighting!)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x0, x1 = side * 0.17, side * 0.935 * TAIL_SPAN_HALF
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        hinge = (x_mid, le_mid - 0.67 * (le_mid - te_mid), tail_z(x_mid))
        e_rings = []
        for i in range(11):
            x = x0 + (x1 - x0) * i / 10.0
            le_y, te_y = tail_edges(x)
            chord = max(le_y - te_y, 0.004)
            zc = tail_z(x)
            hh = naca_offset(0.0, 0.4, TAIL_THICKNESS, 0.67)[1] * chord
            pts = (
                (x, le_y - 0.665 * chord, zc + hh * 0.95),
                (x, le_y - 0.78 * chord, zc + hh * 0.72),
                (x, te_y, zc + 0.006),
                (x, te_y, zc - 0.006),
                (x, le_y - 0.78 * chord, zc - hh * 0.72),
                (x, le_y - 0.665 * chord, zc - hh * 0.95),
            )
            e_rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in pts])
        elev = loft(f"Elevator{suffix}", e_rings, exterior, mats["airframe"],
                    cap_start=True, cap_end=True, split_angle_deg=34.0)
        elev.location = hinge
        set_part_tag(elev, 5)

        # Iconic twin diagonal streamlined under-tailplane bracing struts per side!
        for s_strut, x_top, lbl in ((16.85, 2.15, "Fwd"), (17.75, 2.15, "Aft")):
            y_fus = _y(s_strut)
            w_f, _, bot_f, _ = fuselage_station_at(y_fus)
            p_root = (side * max(0.18, w_f - 0.06), y_fus, bot_f + 0.14)
            le_t, te_t = tail_edges(side * x_top)
            y_top = le_t - (0.28 if lbl == "Fwd" else 0.62) * (le_t - te_t)
            p_top = (side * x_top, y_top, tail_z(side * x_top) - 0.04)
            cylinder_between(f"TailStrut{suffix}{lbl}", p_root, p_top,
                             0.022, exterior, mats["metal_strut"], vertices=8)

    build_fin(exterior, mats)


def build_fin(exterior, mats):
    """Tall angular Junkers vertical fin & cleanly separated horn-balanced Rudder."""
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = 0.60
    outline = BP.fin_outline(y_min=_y(19.4), y_max=_y(15.2), z_min=root_z, radius=1)
    if not outline:
        raise SystemExit("ju52 fin outline empty")
    zs = [z for z, _, _ in outline]
    top_z = zs[-1]

    def at(z: float):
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

    fin_obj = loft("Fin", fin_rings, exterior, mats["airframe"], cap_start=True, cap_end=True,
                   split_angle_deg=32.0)
    set_part_tag(fin_obj, 4)
    rudder = loft("Rudder", rudder_rings, exterior, mats["airframe"], cap_start=True,
                  cap_end=True, split_angle_deg=32.0)
    rudder.location = (0.0, hinge_y - 0.015, hinge_z)
    set_part_tag(rudder, 5)


# ---------------------------------------------------------------------------
# 3x Detailed 9-Cylinder BMW 132A-3 Radial Engines & 2.90 m Metal Propellers
# ---------------------------------------------------------------------------


def build_bmw132_radial(prefix: str, x: float, y_cowl_front: float, zc: float, r_cowl: float,
                        exterior, mats) -> None:
    """Exposed 9-cylinder BMW 132A-3 single-row radial engine inside sculpted NACA cowl:
    rolled intake lip, cast-grey reduction-gear dome, ignition ring, 9 finned iron
    cylinders with cooling-fin collars & rocker caps, 18 bright chrome pushrods,
    and rear circumferential heat-tinted exhaust collector ring.
    """
    # 1. Rolled spun-aluminum NACA cowling intake lip + inner baffle throat
    lip_rings = [
        ellipse_y(x, y_cowl_front + dy, zc, r, r, 32)
        for dy, r in (
            (-0.08, r_cowl * 0.72),
            (-0.02, r_cowl * 0.74),
            (0.032, r_cowl * 0.80),
            (0.045, r_cowl * 0.88),
            (0.022, r_cowl * 0.96),
            (-0.02, r_cowl * 0.995),
        )
    ]
    loft(f"{prefix}CowlLip", lip_rings, exterior, mats["metal_hub"],
         cap_start=False, cap_end=False, split_angle_deg=44.0)

    # Dark baffle firewall backing behind cylinders so cowl interior never looks hollow
    cylinder(f"{prefix}Firewall", (x, y_cowl_front - 0.56, zc), r_cowl * 0.88, 0.06,
             exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=22)

    # 2. Cast-grey BMW 132A-3 reduction-gear dome crankcase, prop flange, bolts & ignition ring
    y_eng = y_cowl_front - 0.24
    crank_rings = [
        ellipse_y(x, y_eng + dy, zc, r, r, 22)
        for dy, r in (
            (0.22, 0.095),
            (0.18, 0.145),
            (0.10, 0.195),
            (-0.02, 0.215),
            (-0.18, 0.210),
        )
    ]
    loft(f"{prefix}Crankcase", crank_rings, exterior, mats["engine_grey"],
         cap_start=True, cap_end=True, split_angle_deg=45.0)
    cylinder(f"{prefix}IgnRing", (x, y_eng + 0.04, zc), 0.228, 0.024,
             exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=20)
    for bi in range(9):
        ba = math.tau * bi / 9.0
        cylinder(f"{prefix}CaseBolt_{bi}",
                 (x + 0.155 * math.cos(ba), y_eng + 0.155, zc + 0.155 * math.sin(ba)),
                 0.011, 0.022, exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=6)

    # 3. Circumferential heat-tinted exhaust collector ring behind cylinder bank
    r_cyl_outer = r_cowl * 0.72
    coll_pts = [
        (x + (r_cyl_outer * 0.82) * math.cos(math.tau * i / 20.0),
         y_eng - 0.18,
         zc + (r_cyl_outer * 0.82) * math.sin(math.tau * i / 20.0))
        for i in range(21)
    ]
    clean_tube(f"{prefix}CollectorRing", coll_pts, 0.032, exterior, mats["hot_steel"], sides=8)

    # 4. 9 Finned Radial Cylinders + 5 Fin Collars + Twin Rocker Boxes + 18 Chrome Pushrods + Ignition Leads!
    for ci in range(9):
        a = math.pi * 0.5 + math.tau * ci / 9.0
        ca, sa = math.cos(a), math.sin(a)
        tx, tz = -sa, ca
        # Dark-iron cylinder barrel
        cylinder_between(
            f"{prefix}Cyl_{ci}",
            (x + 0.17 * ca, y_eng - 0.02, zc + 0.17 * sa),
            (x + r_cyl_outer * ca, y_eng - 0.02, zc + r_cyl_outer * sa),
            0.056, exterior, mats["engine_iron"], vertices=14,
        )
        # 5 machined radial cooling-fin collars per cylinder
        for fi in range(5):
            rf = 0.22 + fi * 0.048
            cylinder_between(
                f"{prefix}Fin_{ci}_{fi}",
                (x + (rf - 0.008) * ca, y_eng - 0.02, zc + (rf - 0.008) * sa),
                (x + (rf + 0.008) * ca, y_eng - 0.02, zc + (rf + 0.008) * sa),
                0.073, exterior, mats["engine_iron"], vertices=14,
            )
        # Cast-aluminum twin valve rocker-box caps on cylinder head
        for rs in (-0.028, 0.028):
            cylinder_between(
                f"{prefix}Rocker_{ci}_{rs:+.2f}",
                (x + (r_cyl_outer - 0.025) * ca + tx * rs, y_eng - 0.01, zc + (r_cyl_outer - 0.025) * sa + tz * rs),
                (x + (r_cyl_outer + 0.052) * ca + tx * rs, y_eng - 0.01, zc + (r_cyl_outer + 0.052) * sa + tz * rs),
                0.036, exterior, mats["metal_strut"], vertices=8,
            )
        # Twin bright chrome pushrod tubes on the forward face of every cylinder!
        for ps in (-0.025, 0.025):
            cylinder_between(
                f"{prefix}Pushrod_{ci}_{ps:+.2f}",
                (x + 0.16 * ca + tx * ps * 0.72, y_eng + 0.055, zc + 0.16 * sa + tz * ps * 0.72),
                (x + r_cyl_outer * ca + tx * ps, y_eng + 0.030, zc + r_cyl_outer * sa + tz * ps),
                0.0078, exterior, mats["chrome"], vertices=8,
            )
        # Spark-plug ignition lead wire from ignition ring to cylinder head
        cylinder_between(
            f"{prefix}IgnLead_{ci}",
            (x + 0.22 * ca + tx * 0.035, y_eng + 0.042, zc + 0.22 * sa + tz * 0.035),
            (x + (r_cyl_outer - 0.02) * ca + tx * 0.042, y_eng + 0.015, zc + (r_cyl_outer - 0.02) * sa + tz * 0.042),
            0.0045, exterior, mats["dark"], vertices=6,
        )
        # Inter-cylinder cooling baffle plate
        a_mid = a + math.pi / 9.0
        cm, sm = math.cos(a_mid), math.sin(a_mid)
        box(f"{prefix}Baffle_{ci}",
            (x + 0.34 * cm, y_eng - 0.06, zc + 0.34 * sm),
            (0.016, 0.14, 0.14), exterior, mats["dark"],
            rotation=(0.0, -a_mid + math.pi * 0.5, 0.0))


def build_propeller(name: str, x: float, z: float, prop_s: float, tip_s: float, radius: float,
                    exterior, mats, spinner_len: float = 0.44, shaft_to_s: float | None = None):
    """2-blade fixed-pitch Junkers 2.90 m metal propeller with machined hub clamps,
    twisted airfoil blades, stencil tip bands, and small conical spinner cap.
    Preserves exact contract node names: Propeller/PropellerBlades, PropellerL/PropellerLBlades,
    PropellerR/PropellerRBlades.
    """
    prop_y = _y(prop_s)
    prop = empty(name, (x, prop_y, z), exterior)

    # Small conical spinner hub + machined prop shaft + root clamp collars (NO "Blades" in name!)
    spin_rings = [
        ellipse_y(x, _y(tip_s + f * spinner_len), z, rr, rr, 22)
        for f, rr in ((0.00, 0.016), (0.20, 0.088), (0.48, 0.148), (0.78, 0.180), (1.00, 0.186))
    ]
    hub_parts = [
        loft(f"{name}SpinnerCone", spin_rings, exterior, mats["metal_hub"],
             cap_start=True, cap_end=True, split_angle_deg=44.0)
    ]
    if shaft_to_s is not None:
        hub_parts.append(cylinder_between(
            f"{name}Shaft",
            (x, _y(tip_s + spinner_len * 0.85), z),
            (x, _y(shaft_to_s), z),
            0.072, exterior, mats["metal_hub"], vertices=14,
        ))

    # 2 twisted airfoil metal blades with machined root clamps & crisp Luftwaffe tip stencil bands
    blade_sec = (
        (-0.50, 0.00), (-0.34, 0.42), (-0.08, 0.50), (0.22, 0.40), (0.46, 0.14),
        (0.50, 0.00), (0.44, -0.14), (0.14, -0.34), (-0.18, -0.38), (-0.40, -0.28),
    )
    blade_stations = (
        (0.16, 0.120, 44.0, 0.052),
        (0.36, 0.185, 37.5, 0.042),
        (0.68, 0.245, 30.0, 0.032),
        (1.02, 0.252, 23.5, 0.025),
        (1.26, 0.205, 19.0, 0.019),
        (1.36, 0.150, 16.8, 0.014),
        (radius, 0.042, 15.0, 0.010),
    )
    blade_meshes = []
    for bi in range(2):
        theta = bi * math.pi + math.radians(14.0)
        rx, rz = math.cos(theta), math.sin(theta)
        tx, tz = -rz, rx
        b_rings = []
        for r, chord, pitch_deg, thick in blade_stations:
            a = math.radians(pitch_deg)
            cx = x + rx * r
            cz = z + rz * r
            cdir = (tx * math.cos(a), math.sin(a), tz * math.cos(a))
            hdir = (-tx * math.sin(a), math.cos(a), -tz * math.sin(a))
            b_rings.append([
                (
                    cx + cdir[0] * chord * sc + hdir[0] * thick * sh,
                    prop_y + cdir[1] * chord * sc + hdir[1] * thick * sh,
                    cz + cdir[2] * chord * sc + hdir[2] * thick * sh,
                )
                for sc, sh in blade_sec
            ])
        blade = loft(f"{name}Blade_{bi}", b_rings, exterior, mats["prop_blade"],
                     cap_start=True, cap_end=True, split_angle_deg=48.0)
        blade.data.materials.append(mats["yellow_tip"])
        for poly in blade.data.polygons:
            pc = poly.center
            if math.hypot(pc.x - x, pc.z - z) > 1.34:
                poly.material_index = 1
        blade_meshes.append(blade)

        # Machined hub root clamp collar
        hub_parts.append(cylinder_between(
            f"{name}Clamp_{bi}",
            (x + rx * 0.11, prop_y, z + rz * 0.11),
            (x + rx * 0.23, prop_y, z + rz * 0.23),
            0.056, exterior, mats["metal_hub"], vertices=12,
        ))

    spinner_obj = maybe_join(f"{name}Spinner", hub_parts, exterior)
    parent_keep(spinner_obj, prop)
    blades = join_meshes(f"{name}Blades", blade_meshes, exterior)
    parent_keep(blades, prop)


def nacelle_centre_z(st: float) -> float:
    f = min(1.0, max(0.0, (st - NACELLE_FRONT_S) / (NACELLE_REAR_S - NACELLE_FRONT_S)))
    return NACELLE_Z + 0.10 * f


def build_engines(exterior, mats):
    """Three sculpted BMW 132A-3 NACA cowlings, exposed 9-cylinder radials,
    collector exhaust stacks, ventral oil-cooler scoops & 3x 2-blade propellers.
    """
    # --- 1. Centre Nose BMW 132A-3 Engine ---
    x = 0.0
    yc_front = _y(CENTRE_COWL_FRONT_S)
    # Sculpted round NACA cowl transitioning cleanly into forward fuselage firewall at s = 1.15..1.55
    c_profile = [
        (CENTRE_COWL_FRONT_S, 0.665, 0.665),
        (CENTRE_COWL_FRONT_S + 0.12, 0.710, 0.710),
        (0.62, 0.715, 0.715),
        (0.90, 0.665, 0.665),
        (1.20, 0.648, 0.648),
        (CENTRE_COWL_REAR_S, 0.635, 0.635),
    ]
    c_rings = [ellipse_y(x, _y(st), THRUST_Z, rx, rz, 28) for st, rx, rz in c_profile]
    c_cowl = loft("CentreCowl", c_rings, exterior, mats["airframe"],
                  cap_start=False, cap_end=True, split_angle_deg=36.0)
    set_part_tag(c_cowl, 2)

    build_bmw132_radial("Centre", x, yc_front, THRUST_Z, CENTRE_COWL_RADIUS, exterior, mats)

    # Ventral oil-cooler intake scoop under center nose firewall (sleek, aligned with ONI keel)
    co_rings = [
        ellipse_y(x, _y(st), THRUST_Z - 0.66 - dz, rx, rz, 14)
        for st, rx, rz, dz in (
            (1.18, 0.11, 0.048, 0.045),
            (1.42, 0.14, 0.060, 0.095),
            (1.74, 0.13, 0.055, 0.135),
            (2.04, 0.07, 0.032, 0.115),
        )
    ]
    co_scoop = loft("CentreOilScoop", co_rings, exterior, mats["airframe"],
                    cap_start=True, cap_end=True, split_angle_deg=44.0)
    set_part_tag(co_scoop, 2)
    box("CentreOilMouth", (x, _y(1.175), THRUST_Z - 0.705), (0.16, 0.030, 0.072),
        exterior, mats["exhaust_bore"])

    # Twin swept-back heat-tinted exhaust collector pipes exiting lower-left & lower-right cheeks
    for k in (-1.0, 1.0):
        clean_tube(
            f"CentreExhaustPipe{k:+.0f}",
            [
                (k * 0.48, _y(0.96), THRUST_Z - 0.34),
                (k * 0.66, _y(1.18), THRUST_Z - 0.40),
                (k * 0.72, _y(1.68), THRUST_Z - 0.46),
            ],
            0.044, exterior, mats["exhaust"], sides=10,
        )
        cylinder(f"CentreExhaustBore{k:+.0f}", (k * 0.72, _y(1.69), THRUST_Z - 0.46),
                 0.036, 0.02, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=10)

    build_propeller("Propeller", x, THRUST_Z, CENTRE_PROP_S, CENTRE_SPINNER_TIP_S,
                    PROP_RADIUS, exterior, mats, spinner_len=0.24, shaft_to_s=CENTRE_COWL_FRONT_S + 0.16)

    # --- 2. Port & Starboard Wing BMW 132A-3 Nacelles (|X| = 3.95 m) ---
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        xx = side * NACELLE_X
        zc = NACELLE_Z
        yw_front = _y(NACELLE_FRONT_S)

        # Smooth forward NACA cowling + gently splayed aft wing-transition nacelle fairing
        w_profile = [
            (NACELLE_FRONT_S, 0.625, 0.00),
            (NACELLE_FRONT_S + 0.10, 0.655, 0.00),
            (2.45, 0.650, 0.00),
            (2.85, 0.615, side * 0.02),
            (3.30, 0.555, side * 0.04),
            (3.80, 0.455, side * 0.05),
            (4.30, 0.335, side * 0.04),
            (4.80, 0.195, side * 0.02),
            (NACELLE_REAR_S, 0.065, 0.00),
        ]
        w_rings = [
            ellipse_y(xx + dx, _y(st), nacelle_centre_z(st), r, r * 0.96, 28)
            for st, r, dx in w_profile
        ]
        nac = loft(f"Nacelle{suffix}", w_rings, exterior, mats["airframe"],
                   cap_start=False, cap_end=True, split_angle_deg=36.0)
        set_part_tag(nac, 2)

        build_bmw132_radial(f"Nacelle{suffix}", xx, yw_front, zc, NACELLE_RADIUS, exterior, mats)

        # Ventral oil-cooler intake scoop under wing nacelle (sleek profile matching ONI)
        wo_rings = [
            ellipse_y(xx, _y(NACELLE_FRONT_S + d), nacelle_centre_z(NACELLE_FRONT_S + d) - 0.60 - dz, rx, rz, 14)
            for d, rx, rz, dz in (
                (0.24, 0.12, 0.048, 0.025),
                (0.50, 0.14, 0.060, 0.042),
                (0.95, 0.13, 0.056, 0.038),
                (1.38, 0.07, 0.032, 0.015),
            )
        ]
        wo_scoop = loft(f"OilScoop{suffix}", wo_rings, exterior, mats["airframe"],
                        cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(wo_scoop, 2)
        box(f"OilMouth{suffix}", (xx, _y(NACELLE_FRONT_S + 0.235), zc - 0.625),
            (0.17, 0.030, 0.072), exterior, mats["exhaust_bore"])

        # Twin trailing exhaust collector pipes on inboard & outboard lower flanks of each wing nacelle
        for k in (-1.0, 1.0):
            ex_s = NACELLE_FRONT_S + 0.72
            clean_tube(
                f"ExhaustPipe{suffix}{k:+.0f}",
                [
                    (xx + k * 0.48, _y(ex_s), nacelle_centre_z(ex_s) - 0.34),
                    (xx + k * 0.66, _y(ex_s + 0.22), nacelle_centre_z(ex_s + 0.22) - 0.39),
                    (xx + k * 0.70, _y(ex_s + 0.74), nacelle_centre_z(ex_s + 0.74) - 0.44),
                ],
                0.042, exterior, mats["exhaust"], sides=10,
            )
            cylinder(f"ExhaustBore{suffix}{k:+.0f}",
                     (xx + k * 0.70, _y(ex_s + 0.75), nacelle_centre_z(ex_s + 0.75) - 0.44),
                     0.034, 0.02, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=10)

        build_propeller(f"Propeller{suffix}", xx, zc, PROP_S, SPINNER_TIP_S,
                        PROP_RADIUS, exterior, mats, spinner_len=0.38, shaft_to_s=NACELLE_FRONT_S + 0.14)


# ---------------------------------------------------------------------------
# Fixed Unspatted Undercarriage (Exact 33-Node Contract & Ground Contacts)
# ---------------------------------------------------------------------------


def gear_leg_fairing(suffix: str, x: float, exterior, mat) -> bpy.types.Object:
    """Streamlined upper leg/collar trouser fairing between main wheel & wing root.

    Preserves the ONI 1943 side-view fork/leg silhouette fill while sculpted cleanly
    in 3D as a rounded streamlined collar above the exposed heavy transport tyre.
    """
    specs = [
        (3.85, -0.98, 0.06, 0.06),
        (4.10, -1.48, 0.47, 0.10),
        (4.45, -1.50, 0.55, 0.12),
        (4.85, -1.50, 0.55, 0.10),
        (5.55, -1.00, 0.08, 0.05),
    ]
    rings = [
        [(x + w * math.cos(math.tau * i / 16.0), _y(st), zc + h * math.sin(math.tau * i / 16.0))
         for i in range(16)]
        for st, zc, h, w in specs
    ]
    obj = loft(f"GearFairing{suffix}", rings, exterior, mat, cap_start=True,
               cap_end=True, split_angle_deg=40.0)
    set_part_tag(obj, 6)
    return obj


def build_gear(exterior, mats):
    """Fixed unspatted Ju 52/3m main gear & castoring tailwheel preserving all contract nodes:
    GearMainL/R -> GearLegL/R, GearForkL/R, GearFairingL/R, GearWheelL/R, GearHubL/R;
    GearTail -> GearTailLeg, GearTailAxle, GearTailWheel, GearTailHub.
    """
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * MAIN_GEAR_X
        wy = _y(MAIN_WHEEL_S)
        top = (x, wy + 0.55, -0.95)
        pivot = empty(f"GearMain{suffix}", top, exterior)

        # Telescopic oleo leg + V-strut diagonal braces + aft drag strut + torque scissor -> joined as GearLegL/R
        p_mid = (x, wy + 0.16, -1.82)
        knee = (x, wy - 0.12, -2.02)
        leg_parts = [
            cylinder_between(f"MainOleoUpper{suffix}", top, p_mid, 0.088, exterior, mats["metal_strut"], vertices=16),
            # Inboard V-strut to fuselage lower longeron
            cylinder_between(f"MainVStrutIn{suffix}", (side * 0.88, wy + 0.28, -0.92), (x, wy, MAIN_AXLE_Z + 0.14),
                             0.044, exterior, mats["metal_strut"], vertices=12),
            # Aft diagonal drag brace to wing rear spar
            cylinder_between(f"MainDragBrace{suffix}", (side * 0.92, wy - 0.95, -0.90), (x, wy, MAIN_AXLE_Z + 0.14),
                             0.040, exterior, mats["metal_strut"], vertices=12),
            # Hinged torque scissor links behind oleo
            cylinder_between(f"MainScissorUp{suffix}", (x, wy + 0.14, -1.85), knee,
                             0.018, exterior, mats["metal_strut"], vertices=8),
            cylinder_between(f"MainScissorLo{suffix}", knee, (x, wy + 0.02, MAIN_AXLE_Z + 0.12),
                             0.018, exterior, mats["metal_strut"], vertices=8),
        ]
        leg = maybe_join(f"GearLeg{suffix}", leg_parts, exterior)

        # Polished chrome lower oleo piston + collar
        piston = cylinder_between(f"GearPiston{suffix}", p_mid, (x, wy, MAIN_AXLE_Z + 0.08),
                                  0.058, exterior, mats["chrome"], vertices=12)

        # Heavy cast fork + axle -> joined as GearForkL/R
        fork_parts = [
            cylinder_between(f"MainAxleBar{suffix}", (x - 0.30, wy, MAIN_AXLE_Z),
                             (x + 0.30, wy, MAIN_AXLE_Z), 0.056, exterior, mats["metal_strut"], vertices=12),
            cylinder_between(f"MainForkL{suffix}", (x - 0.24, wy + 0.06, -1.94),
                             (x - 0.24, wy, MAIN_AXLE_Z), 0.036, exterior, mats["metal_strut"], vertices=10),
            cylinder_between(f"MainForkR{suffix}", (x + 0.24, wy + 0.06, -1.94),
                             (x + 0.24, wy, MAIN_AXLE_Z), 0.036, exterior, mats["metal_strut"], vertices=10),
        ]
        fork = maybe_join(f"GearFork{suffix}", fork_parts, exterior)

        # Heavy contoured grooved transport tyre (radius 0.38 m -> bottom EXACT -2.655 m!)
        wheel = contoured_tyre(f"GearWheel{suffix}", (x, wy, MAIN_AXLE_Z), MAIN_WHEEL_RADIUS,
                               0.38, exterior, mats["tyre"], radial_seg=28, tread=True)

        # Bolted wheel hub + outer rim collar + 8 cast hub bolts per face -> joined as GearHubL/R
        hub_parts = [
            cylinder(f"MainHubCore{suffix}", (x, wy, MAIN_AXLE_Z), 0.24, 0.37,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=24),
            cylinder(f"MainHubCap{suffix}", (x, wy, MAIN_AXLE_Z), 0.11, 0.41,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=16),
            cylinder(f"MainOleoCollar{suffix}", p_mid, 0.102, 0.068,
                     exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=14),
        ]
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                hub_parts.append(cylinder(
                    f"MainHubBolt{suffix}_{bi}_{fs:+.0f}",
                    (x + fs * 0.19, wy + 0.155 * math.cos(ba), MAIN_AXLE_Z + 0.155 * math.sin(ba)),
                    0.013, 0.018, exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=6,
                ))
        hub = maybe_join(f"GearHub{suffix}", hub_parts, exterior)

        fairing = gear_leg_fairing(suffix, x, exterior, mats["airframe"])

        for part in (leg, piston, fork, wheel, hub, fairing):
            parent_keep(part, pivot)

    # --- Fixed Castoring Tailwheel (GearTail -> GearTailLeg, GearTailAxle, GearTailWheel, GearTailHub) ---
    ty = _y(TAIL_WHEEL_S)
    ttop = (0.0, ty + 0.30, 0.40)
    tail = empty("GearTail", ttop, exterior)

    t_leg_parts = [
        cylinder_between("TailOleoMain", ttop, (0.0, ty + 0.03, TAIL_AXLE_Z + 0.10),
                         0.042, exterior, mats["metal_strut"], vertices=12),
        cylinder_between("TailDragStrut", (0.0, ty + 0.52, 0.42), (0.0, ty + 0.06, TAIL_AXLE_Z + 0.16),
                         0.024, exterior, mats["metal_strut"], vertices=8),
    ]
    t_leg = maybe_join("GearTailLeg", t_leg_parts, exterior)

    t_axle_parts = [
        cylinder_between("TailAxleCore", (-0.12, ty, TAIL_AXLE_Z), (0.12, ty, TAIL_AXLE_Z),
                         0.028, exterior, mats["metal_strut"], vertices=10),
        box("TailForkCrown", (0.0, ty + 0.02, TAIL_AXLE_Z + 0.11), (0.22, 0.07, 0.036),
            exterior, mats["metal_strut"]),
        cylinder_between("TailForkL", (-0.10, ty + 0.02, TAIL_AXLE_Z + 0.11), (-0.10, ty, TAIL_AXLE_Z),
                         0.018, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("TailForkR", (0.10, ty + 0.02, TAIL_AXLE_Z + 0.11), (0.10, ty, TAIL_AXLE_Z),
                         0.018, exterior, mats["metal_strut"], vertices=8),
    ]
    t_axle = maybe_join("GearTailAxle", t_axle_parts, exterior)
    t_wheel = contoured_tyre("GearTailWheel", (0.0, ty, TAIL_AXLE_Z), TAIL_WHEEL_RADIUS,
                             0.16, exterior, mats["tyre"], radial_seg=22, tread=True)
    t_hub = cylinder("GearTailHub", (0.0, ty, TAIL_AXLE_Z), 0.105, 0.17,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14)

    for part in (t_leg, t_axle, t_wheel, t_hub):
        parent_keep(part, tail)


# ---------------------------------------------------------------------------
# Exterior Aerials, Dorsal DF Loop, Pitot Mast & Wingtip/Tail Nav Lights
# ---------------------------------------------------------------------------


def build_details(exterior, mats):
    # 1. Dorsal circular DF (Direction Finder) loop antenna ahead of B-Stand (s = 4.65)
    df_y = _y(4.65)
    _, df_top, _, _ = fuselage_station_at(df_y)
    cylinder("DfLoopPost", (0.0, df_y, df_top + 0.05), 0.024, 0.11,
             exterior, mats["metal_strut"], vertices=10)
    df_pts = [
        (0.145 * math.cos(math.tau * i / 18), df_y, df_top + 0.24 + 0.145 * math.sin(math.tau * i / 18))
        for i in range(19)
    ]
    clean_tube("DfLoopRing", df_pts, 0.014, exterior, mats["metal_hub"], sides=6)

    # 2. Dorsal radio mast behind B-Stand (s = 7.80) + tensioned HF aerial wire to fin tip
    my = _y(7.80)
    _, m_top, _, _ = fuselage_station_at(my)
    mast_top = (0.0, my - 0.10, m_top + 0.56)
    cylinder_between("RadioMast", (0.0, my, m_top - 0.02), mast_top,
                     0.015, exterior, mats["metal_strut"], vertices=8)
    fin_anchor = (0.0, _y(17.10), 3.12)
    clean_tube("AerialWireMain", [mast_top, (0.0, _y(12.4), 2.58), fin_anchor],
               0.0045, exterior, mats["dark"], sides=5)
    # Forward aerial wire routed starboard (+0.26 m) clear of open B-Stand dorsal gun ring & sightline
    cockpit_anchor = (0.26, _y(3.35), CANOPY_TOP(_y(3.35)) + 0.02)
    clean_tube("AerialWireFwd", [cockpit_anchor, (0.26, _y(5.50), 2.02), mast_top],
               0.0042, exterior, mats["dark"], sides=5)
    clean_tube("AerialLeadIn", [(0.0, _y(8.50), 2.30), (0.0, _y(8.55), m_top)],
               0.0040, exterior, mats["dark"], sides=5)

    # 3. Port outer-wing leading-edge pitot mast + chrome pitot probe
    px = -9.60
    _, _, le_p, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("PitotPylon", (px, le_p - 0.02, pz), (px, le_p + 0.08, pz - 0.06),
                     0.012, exterior, mats["metal_strut"], vertices=6)
    cylinder_between("PitotProbe", (px, le_p - 0.02, pz - 0.06), (px, le_p + 0.56, pz - 0.06),
                     0.010, exterior, mats["chrome"], vertices=8)

    # 4. Wingtip navigation lights (port red, starboard green) & white tail cone nav light
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * (SPAN_HALF - 0.08)
        _, _, tle, tz = wing_planform(tx / SPAN_HALF)
        cylinder(f"NavLightHousing{side}", (tx, tle - 0.16, tz), 0.030, 0.075,
                 exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=10)
        cylinder(f"NavLight{side}", (tx, tle - 0.11, tz), 0.024, 0.048,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    cylinder("TailNavLight", (0.0, _y(FUSELAGE_END_S - 0.02), TAIL_POINT_Z), 0.022, 0.036,
             exterior, mats["tail_lens"], axis=(0, 1, 0), vertices=8)


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baking (Position, Normal, PartTag) via Cycles EMIT
# ---------------------------------------------------------------------------


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position (+20 m offset), Normal, and PartTag via Cycles EMIT."""
    import numpy as np

    collection = objects[0].users_collection[0]
    copies = []
    for obj in objects:
        airframe_slots = {i for i, m in enumerate(obj.data.materials) if m and m.name == "airframe"}
        if not airframe_slots:
            continue
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.parent = None
        copy.matrix_world = obj.matrix_world.copy()
        copy.hide_render = False
        collection.objects.link(copy)

        bm = bmesh.new()
        bm.from_mesh(copy.data)
        drop = [f for f in bm.faces if f.material_index not in airframe_slots]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(copy.data)
        bm.free()

        if not copy.data.color_attributes.get("part_tag"):
            set_part_tag(copy, 1)
        copies.append(copy)

    bpy.ops.object.select_all(action="DESELECT")
    for c in copies:
        c.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    proxy = bpy.context.view_layer.objects.active
    proxy.name = "SkinBakeProxy"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 14
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.use_clear = True

    hidden_state = [(o, o.hide_render) for o in bpy.data.objects if o is not proxy]
    for o, _ in hidden_state:
        o.hide_render = True
    proxy.hide_render = False

    def run_emit_bake(mat_name: str, setup_fn, out_npy: str, channels: int = 3):
        mat = bpy.data.materials.new(mat_name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        out_node = nodes.new("ShaderNodeOutputMaterial")
        emit = nodes.new("ShaderNodeEmission")
        links.new(emit.outputs["Emission"], out_node.inputs["Surface"])
        setup_fn(nodes, links, emit)

        img = bpy.data.images.new(f"Bake_{mat_name}", width=size, height=size,
                                  alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        tex_node = nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nodes.active = tex_node

        proxy.data.materials.clear()
        proxy.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        proxy.select_set(True)
        bpy.context.view_layer.objects.active = proxy
        bpy.ops.object.bake(type="EMIT")

        buf = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        arr = buf.reshape((size, size, 4))[::-1, :, :channels].copy()
        np.save(out_npy, arr)
        bpy.data.images.remove(img)
        bpy.data.materials.remove(mat)
        print(f"[ju52] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        # +20.0 m offset keeps all coordinates strictly positive across 29.25 m span
        add.inputs[1].default_value = (20.0, 20.0, 20.0)
        links.new(geom.outputs["Position"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_nrm(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "SCALE"
        scale.inputs["Scale"].default_value = 0.5
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (0.5, 0.5, 0.5)
        links.new(geom.outputs["Normal"], scale.inputs[0])
        links.new(scale.outputs["Vector"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_tag(nodes, links, emit):
        attr = nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "part_tag"
        links.new(attr.outputs["Color"], emit.inputs["Color"])

    run_emit_bake("BakePos", setup_pos, os.path.join(out_dir, "pos.npy"), channels=3)
    run_emit_bake("BakeNrm", setup_nrm, os.path.join(out_dir, "nrm.npy"), channels=3)
    run_emit_bake("BakeTag", setup_tag, os.path.join(out_dir, "tag.npy"), channels=2)

    for o, prev in hidden_state:
        o.hide_render = prev
    bpy.data.objects.remove(proxy, do_unlink=True)
    scene.render.engine = prev_engine


# ---------------------------------------------------------------------------
# Materials & Single-Material Consolidation (Preserving ExteriorStatic + 33 Nodes)
# ---------------------------------------------------------------------------


def create_materials(texture_dir: Path, fast: bool) -> dict[str, bpy.types.Material]:
    paint_path = str(texture_dir / "ju52-3m_paint_albedo.png")
    normal_path = str(texture_dir / "ju52-3m_camo_normal.png")
    orm_path = str(texture_dir / "ju52-3m_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.22, 0.25, 0.19, 1.0]),
            (normal_path, [0.5, 0.5, 1.0, 1.0]),
            (orm_path, [1.0, 0.65, 0.06, 1.0]),
        ):
            if not os.path.exists(path):
                img = bpy.data.images.new(os.path.basename(path), 8, 8)
                img.pixels = rgba * 64
                img.filepath_raw = path
                img.file_format = "PNG"
                img.save()

    skin_mat = (
        material("airframe", (0.22, 0.25, 0.19), roughness=0.65, metallic=0.06)
        if fast
        else image_material(
            "airframe",
            paint_path,
            normal_path,
            roughness=1.0,
            metallic=1.0,
            uv_scale=1.0,
            orm_path=orm_path,
        )
    )
    if not fast:
        for node in skin_mat.node_tree.nodes:
            if node.type == "NORMAL_MAP":
                node.inputs["Strength"].default_value = 0.92

    return {
        "airframe": skin_mat,
        "metal_strut": material("metal_strut", (0.28, 0.30, 0.31), roughness=0.46, metallic=0.64),
        "metal_hub": material("metal_hub", (0.58, 0.60, 0.62), roughness=0.26, metallic=0.86),
        "chrome": material("chrome", (0.84, 0.86, 0.88), roughness=0.10, metallic=0.96),
        "engine_grey": material("engine_grey", (0.24, 0.26, 0.28), roughness=0.52, metallic=0.34),
        "engine_iron": material("engine_iron", (0.068, 0.070, 0.072), roughness=0.56, metallic=0.72),
        "hot_steel": material("hot_steel", (0.14, 0.10, 0.082), roughness=0.48, metallic=0.78),
        "gun_metal": material("gun_metal", (0.058, 0.062, 0.068), roughness=0.36, metallic=0.84),
        "exhaust": material("exhaust", (0.092, 0.064, 0.048), roughness=0.68, metallic=0.46),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "prop_blade": material("prop_blade", (0.026, 0.032, 0.025), roughness=0.40, metallic=0.22),
        "yellow_tip": material("yellow_tip", (0.80, 0.62, 0.12), roughness=0.46, metallic=0.05),
        "frame": material("frame", (0.078, 0.088, 0.072), roughness=0.58, metallic=0.20),
        "dark": material("dark", (0.024, 0.025, 0.026), roughness=0.78, metallic=0.14),
        "tyre": material("tyre", (0.026, 0.026, 0.028), roughness=0.88, metallic=0.0),
        "window": material("window", (0.032, 0.052, 0.064), roughness=0.14, metallic=0.14, alpha=0.72, double_sided=True),
        "glass": material("perspex", (0.30, 0.44, 0.48), roughness=0.06, metallic=0.08, alpha=0.25, double_sided=True),
        "glass_clear": material("optical_glass", (0.38, 0.52, 0.56), roughness=0.04, metallic=0.10, alpha=0.20, double_sided=True),
        "interior_rlm02": material("interior_rlm02", (0.22, 0.24, 0.19), roughness=0.74, metallic=0.08, double_sided=True),
        "interior_rlm66": material("interior_rlm66", (0.075, 0.082, 0.086), roughness=0.76, metallic=0.08, double_sided=True),
        "cockpit_dark": material("cockpit_dark", (0.016, 0.017, 0.018), roughness=0.82, metallic=0.06, double_sided=True),
        "leather": material("leather", (0.105, 0.048, 0.025), roughness=0.62, metallic=0.02),
        "pilot_jacket": material("pilot_jacket", (0.085, 0.105, 0.132), roughness=0.70, metallic=0.0),
        "pilot_life_vest": material("pilot_life_vest", (0.68, 0.50, 0.09), roughness=0.74, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.46, 0.29, 0.20), roughness=0.62, metallic=0.0),
        "port_lens": material("port_lens", (0.48, 0.015, 0.012), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.014, 0.34, 0.10), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.86, 0.85, 0.78), roughness=0.12, metallic=0.10),
    }


def consolidate(exterior, mats):
    """Join static non-animated meshes per material (1 material slot per mesh for LOD1/LOD2).
    Names the primary airframe static mesh `ExteriorStatic` to preserve the exact 33-node contract!
    """
    objects = collection_objects(exterior)
    protected = {
        part
        for obj in objects
        if obj.name.startswith((
            "Propeller", "Gear", "FlapL", "FlapR", "Aileron", "Rudder", "Elevator",
            "ExteriorTurretYaw", "ExteriorTurretPitch", "ExteriorHideCap",
        ))
        for part in descendants(obj)
    }

    # Route aerial wires, radio mast & DF loop to ExteriorHardware* (1 material slot each)
    # so profile checks sample the structural airframe, not thin wires/antennas.
    hardware_groups = [
        ("ExteriorHardware", {"AerialWireMain", "AerialWireFwd", "AerialLeadIn"}),
        ("ExteriorHardwareStrut", {"RadioMast", "DfLoopPost"}),
        ("ExteriorHardwareHub", {"DfLoopRing"}),
    ]
    for hw_name, names in hardware_groups:
        hw_parts = [
            obj for obj in collection_objects(exterior)
            if obj.type == "MESH" and obj not in protected and obj.name in names
        ]
        if len(hw_parts) == 1:
            hw_parts[0].name = hw_name
            hw_joined = hw_parts[0]
        elif len(hw_parts) > 1:
            hw_joined = join_meshes(hw_name, hw_parts, exterior)
        else:
            continue
        bpy.ops.object.select_all(action="DESELECT")
        hw_joined.select_set(True)
        bpy.context.view_layer.objects.active = hw_joined
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        protected.add(hw_joined)

    groups = [
        ("ExteriorStatic", mats["airframe"]),
        ("ExteriorGlass", mats["glass"]),
        ("ExteriorOpticalGlass", mats["glass_clear"]),
        ("ExteriorWindow", mats["window"]),
        ("ExteriorFrame", mats["frame"]),
        ("ExteriorMetalStrut", mats["metal_strut"]),
        ("ExteriorMetalHub", mats["metal_hub"]),
        ("ExteriorChrome", mats["chrome"]),
        ("ExteriorEngineGrey", mats["engine_grey"]),
        ("ExteriorEngineIron", mats["engine_iron"]),
        ("ExteriorHotSteel", mats["hot_steel"]),
        ("ExteriorGunMetal", mats["gun_metal"]),
        ("ExteriorExhaust", mats["exhaust"]),
        ("ExteriorExhaustBore", mats["exhaust_bore"]),
        ("ExteriorDark", mats["dark"]),
        ("ExteriorInteriorRlm02", mats["interior_rlm02"]),
        ("ExteriorInteriorRlm66", mats["interior_rlm66"]),
        ("ExteriorCockpitDark", mats["cockpit_dark"]),
        ("ExteriorLeather", mats["leather"]),
        ("ExteriorPilotJacket", mats["pilot_jacket"]),
        ("ExteriorPilotLifeVest", mats["pilot_life_vest"]),
        ("ExteriorPilotSkin", mats["pilot_skin"]),
        ("ExteriorPortLens", mats["port_lens"]),
        ("ExteriorStarboardLens", mats["starboard_lens"]),
        ("ExteriorTailLens", mats["tail_lens"]),
    ]
    for group_name, mat in groups:
        parts = [
            obj
            for obj in collection_objects(exterior)
            if obj.type == "MESH"
            and obj not in protected
            and len(obj.material_slots) == 1
            and obj.material_slots[0].material == mat
        ]
        if len(parts) == 1:
            parts[0].name = group_name
            joined = parts[0]
        elif len(parts) > 1:
            joined = join_meshes(group_name, parts, exterior)
        else:
            continue
        bpy.ops.object.select_all(action="DESELECT")
        joined.select_set(True)
        bpy.context.view_layer.objects.active = joined
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def assign_fast_uvs(objects) -> None:
    """Instant box-projected UVs for untextured solid-colour hardware meshes."""
    for obj in objects:
        if obj.type != "MESH" or not obj.data.polygons:
            continue
        if not obj.data.uv_layers:
            obj.data.uv_layers.new(name="UVMap")
        uv_layer = obj.data.uv_layers.active.data
        verts = obj.data.vertices
        loops = obj.data.loops
        for poly in obj.data.polygons:
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                v = verts[loops[li].vertex_index].co
                if az >= ax and az >= ay:
                    uv_layer[li].uv = (v.x * 0.1 + 0.5, v.y * 0.1 + 0.5)
                elif ax >= ay:
                    uv_layer[li].uv = (v.y * 0.1 + 0.5, v.z * 0.1 + 0.5)
                else:
                    uv_layer[li].uv = (v.x * 0.1 + 0.5, v.z * 0.1 + 0.5)


def main():
    root = Path(__file__).resolve().parents[2]
    model = root / "game/assets/aircraft" / ID / "model"
    textures = model / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    source_dir = root / "art/aircraft" / ID
    source_dir.mkdir(parents=True, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    fast = os.getenv("AIRCRAFT_FAST") == "1"
    mats = create_materials(textures, fast)

    build_fuselage_and_cockpit(exterior, mats)
    build_wing_and_doppelfluegel(exterior, mats)
    build_tail(exterior, mats)
    build_engines(exterior, mats)
    build_gear(exterior, mats)
    build_details(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(6.2), 1.2), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    consolidate(exterior, mats)
    objects = collection_objects(exterior)
    painted = textured_objects(objects, "airframe")

    if not fast:
        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in objects if obj.type == "MESH" and obj not in painted]
        assign_fast_uvs(others)

        ao_path = str(textures / "ju52-3m_camo_ao.png")
        cache_dir = os.path.expanduser("~/.cache/iron-skies/ju52-3m-exterior-pbr/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)

        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_ju52_skin.py"),
                cache_dir,
                str(textures),
            ],
            check=True,
        )

        if os.path.exists(ao_path):
            attach_occlusion(mats["airframe"], ao_path)
        for img in list(bpy.data.images):
            if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
                try:
                    img.unpack(method="REMOVE")
                except RuntimeError:
                    pass
                img.reload()
                img.pack()
    else:
        assign_fast_uvs([obj for obj in objects if obj.type == "MESH"])

    for obj in objects:
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["display_name"] = "Junkers Ju 52/3m"
    bpy.context.scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    bpy.context.scene["model_variant"] = (
        "Ju 52/3m g4e/g7e G6+HU (10./TG 4, WNr 5074, Western Front June 1944, Protected ADR-0015)"
    )
    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(source_dir / f"{ID}.blend")
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = str(model / f"{ID}_lod0.glb")
    export_glb(glb_path, objects)

    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris:,} tris)")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
