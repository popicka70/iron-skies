"""Build the Boeing B-17G-30-BO Flying Fortress (4K PBR exterior, Protected ADR-0015).

Shape sources: public-domain USAAF B-17F T.O. 01-20EF-2 side/plan general
arrangement for the airframe, with the B-17G Bendix chin turret and Cheyenne
tail turret from the 1949 USAF Standard Aircraft Characteristics sheet.
Airframe identity: Boeing B-17G-30-BO, serial 42-31909 "Nine-O-Nine",
codes OR-R, 323rd BS / 91st BG (Triangle-A), 8th AF, RAF Bassingbourn, June 1944.
100% original geometry & procedural 4K PBR textures via `build_b17g_skin.py`.

Blender frame: +Y nose, +Z up, +X starboard, metres, origin at sim CoG.
Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b17g.py
Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b17g.py
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from aircraft_blueprint import Curve, Planform, span_stations  # noqa: E402
from aircraft_common import (  # noqa: E402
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
from aircraft_paint import atlas_unwrap, bake_atlas_ao, textured_objects  # noqa: E402

# ---------------------------------------------------------------------------
# Dimensions (metres, Blender frame: +Y nose, +Z up, origin at the sim CoG)
# ---------------------------------------------------------------------------

ID = "b17g"
SPAN = 31.62
SPAN_HALF = SPAN / 2.0
LENGTH = 22.78

MAC_LE_S = 5.07
MAC_M = 177.5 * 0.0254
COG_PERCENT_MAC = 0.25
COG_S = MAC_LE_S + COG_PERCENT_MAC * MAC_M  # 6.197125 m
SPINNER_TIP_Y = COG_S
THRUST_Z = 0.0
SIDE_DZ = 0.675


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    return rel + SIDE_DZ


# Stations (metres aft of the nose tip) matching T.O. 01-20EF-2, USAF SAC 1949 & FM 30-30
NOSE_GLASS_S = 1.24
ASTRODOME_S = 1.98
WINDSCREEN_S = (3.06, 3.44)
CANOPY_REAR_S = 4.32
DORSAL_TURRET_S = 5.55
RADIO_HATCH_S = 10.50
BALL_TURRET_S = 11.35
WAIST_PORT_S = 13.75
WAIST_STBD_S = 14.35
FUSELAGE_END_S = 21.82
TAIL_TURRET_END_S = 22.76

# Vertical fin / rudder from the T.O. 01-20EF-2 side elevation (profiles.json):
# outer outline per height plus the drawing's slanted rudder hinge line
# (s = 20.220 + 0.07019*z, top seam z = 3.645, bottom edge z = 0.115).
RUDDER_TOP_Z = 3.645
RUDDER_BOTTOM_Z = 0.115
RUDDER_HINGE_GAP = 0.008
RUDDER_HINGE_SLOPE = 0.07019
RUDDER_HINGE_INTERCEPT = 20.220

# Fuselage envelope curves anchored to locked flight-deck roof (+0.635 m for b17g_cockpit.glb),
# matching USAAF T.O. 01-20EF-2 & USAF SAC 1949 sleek blown-Perspex nose cone, flat -2.00 m mid-belly and straight rear keel.
FUSELAGE_TOP = Curve(
    [],
    windows=[(_y(9.5), _y(18.2))],
    anchors=[
        (_y(0.00), -0.84), (_y(0.10), -0.55), (_y(0.28), -0.40),
        (_y(0.55), -0.255), (_y(0.90), -0.105), (_y(1.35), 0.025),
        (_y(1.90), 0.115), (_y(2.50), 0.175), (_y(2.95), 0.19),
        (_y(3.45), 0.47), (_y(3.95), 0.625), (_y(4.35), 0.635),
        (_y(4.80), 0.635), (_y(5.50), 0.63), (_y(7.00), 0.59),
        (_y(9.00), 0.53), (_y(10.80), 0.44), (_y(12.50), 0.36),
        (_y(15.00), 0.28), (_y(17.50), 0.21), (_y(19.50), 0.16),
        (_y(21.00), 0.13), (_y(21.82), 0.10), (_y(22.55), -0.15),
    ],
)
FUSELAGE_BOTTOM = Curve(
    [],
    windows=[(_y(3.4), _y(10.6)), (_y(20.3), _y(23.05))],
    anchors=[
        (_y(0.00), -0.88), (_y(0.10), -0.96), (_y(0.28), -1.16),
        (_y(0.55), -1.42), (_y(0.90), -1.61), (_y(1.35), -1.76),
        (_y(1.90), -1.89), (_y(2.50), -1.97), (_y(4.00), -2.00),
        (_y(7.00), -2.00), (_y(10.60), -2.00), (_y(13.00), -1.816),
        (_y(15.50), -1.624), (_y(17.70), -1.455), (_y(20.00), -1.278),
        (_y(21.82), -1.138), (_y(22.55), -0.96),
    ],
)
FUSELAGE_HALF_WIDTH = Curve(
    [],
    windows=[(_y(3.2), _y(11.2)), (_y(17.6), _y(22.55))],
    anchors=[
        (_y(0.00), 0.06), (_y(0.15), 0.34), (_y(0.40), 0.56),
        (_y(0.75), 0.74), (_y(1.15), 0.87), (_y(1.60), 0.97),
        (_y(2.10), 1.06), (_y(2.60), 1.11), (_y(3.10), 1.14),
        (_y(4.00), 1.15), (_y(5.00), 1.15), (_y(8.00), 1.15),
        (_y(11.00), 1.14), (_y(12.00), 1.09), (_y(13.00), 1.065),
        (_y(14.00), 1.03), (_y(15.00), 0.98), (_y(16.00), 0.925),
        (_y(17.00), 0.86), (_y(18.50), 0.77), (_y(20.00), 0.67),
        (_y(21.00), 0.60), (_y(21.82), 0.54), (_y(22.55), 0.36),
    ],
)

FUSELAGE_SEGMENTS = 34

# Wing planform (T.O. 01-20EF-2 plan: straight 8 deg 9 min LE sweep, straight TE,
# C1-continuous elliptical tip from x = 14.40..15.81 m; low-wing root at z = -1.29 m, 4.5 deg dihedral)
WING_ROOT_X = 0.0
WING_TIP_START_X = 14.60
_WING_LE_0, _WING_LE_M = 4.710, 0.14321
_WING_TE_0, _WING_TE_M = 10.890, -0.09490


def _wing_edges_s(x: float) -> tuple[float, float]:
    ax = min(abs(x), SPAN_HALF)
    if ax <= WING_TIP_START_X:
        return _WING_LE_0 + _WING_LE_M * ax, _WING_TE_0 + _WING_TE_M * ax
    le0 = _WING_LE_0 + _WING_LE_M * WING_TIP_START_X
    te0 = _WING_TE_0 + _WING_TE_M * WING_TIP_START_X
    hc0 = 0.5 * (te0 - le0)
    mid0 = 0.5 * (le0 + te0)
    span_tip = SPAN_HALF - WING_TIP_START_X
    u = min(1.0, (ax - WING_TIP_START_X) / span_tip)
    mid = mid0 + (8.02 - mid0) * (u ** 1.4)
    slope_a = (0.5 * (_WING_LE_M - _WING_TE_M)) * span_tip / hc0
    hc = max(0.004, hc0 * (1.0 - 0.5 * slope_a * u) * (max(0.0, 1.0 - u * u) ** 0.44))
    return mid - hc, mid + hc


WING_STATIONS_S = (
    [(x, *_wing_edges_s(x)) for x in (0.0, 1.5, 3.22, 6.72, 10.0, 12.5, WING_TIP_START_X)]
    + [
        (x, *_wing_edges_s(x))
        for x in [
            WING_TIP_START_X + (SPAN_HALF - WING_TIP_START_X) * math.sin(0.5 * math.pi * i / 16)
            for i in range(1, 17)
        ]
    ]
)
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S], WING_ROOT_X, SPAN_HALF)
WING_ROOT_Z = -1.29
WING_BREAK_X = 0.0
WING_DIHEDRAL = math.radians(4.5)
WING_ROOT_THICKNESS = 0.175
WING_TIP_THICKNESS = 0.10
WING_CAMBER = 0.02

# Tailplane: 43'-0" span (6.55 m half-span), straight taper + C1 elliptical tip (5.95..6.55 m),
# mounted through upper-mid rear fuselage at z = -0.35 m (below rudder bottom +0.22 m)
TAIL_ROOT_X = 0.25
TAIL_SPAN_HALF = 6.55
TAIL_TIP_START_X = 6.05
_TAIL_LE_0, _TAIL_LE_M = 17.138, 0.24267
_TAIL_TE_0, _TAIL_TE_M = 20.651, -0.07404


def _tail_edges_s(x: float) -> tuple[float, float]:
    ax = min(abs(x), TAIL_SPAN_HALF)
    if ax <= TAIL_TIP_START_X:
        return _TAIL_LE_0 + _TAIL_LE_M * ax, _TAIL_TE_0 + _TAIL_TE_M * ax
    le0 = _TAIL_LE_0 + _TAIL_LE_M * TAIL_TIP_START_X
    te0 = _TAIL_TE_0 + _TAIL_TE_M * TAIL_TIP_START_X
    hc0 = 0.5 * (te0 - le0)
    mid0 = 0.5 * (le0 + te0)
    span_tip = TAIL_SPAN_HALF - TAIL_TIP_START_X
    u = min(1.0, (ax - TAIL_TIP_START_X) / span_tip)
    mid = mid0 + 0.04 * (u ** 1.3)
    slope_a = (0.5 * (_TAIL_LE_M - _TAIL_TE_M)) * span_tip / hc0
    hc = max(0.004, hc0 * (1.0 - 0.5 * slope_a * u) * (max(0.0, 1.0 - u * u) ** 0.44))
    return mid - hc, mid + hc


_TAIL_STATIONS = (
    [(x, _y(le), _y(te)) for x in (TAIL_ROOT_X, 1.0, 2.5, 4.0, 5.2, TAIL_TIP_START_X) for le, te in [_tail_edges_s(x)]]
    + [
        (x, _y(le), _y(te))
        for x in [
            TAIL_TIP_START_X + (TAIL_SPAN_HALF - TAIL_TIP_START_X) * math.sin(0.5 * math.pi * i / 14)
            for i in range(1, 15)
        ]
        for le, te in [_tail_edges_s(x)]
    ]
)
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, TAIL_SPAN_HALF)
TAIL_Z = -0.35
TAIL_DIHEDRAL = math.radians(2.5)
TAIL_THICKNESS = 0.10

# Four Wright R-1820-97 Cyclone nacelles on T.O. 01-20EF-2 axes (+/-3.22, +/-6.72 m),
# aligned vertically to low-wing dihedral (inner z=-1.16 m flush with -2.00 m belly, outer z=-0.89 m)
NACELLE_X = (3.22, 6.72)
NACELLE_Z = (-1.16, -0.89)
NACELLE_FRONT_S = (3.18, 3.75)
NACELLE_REAR_S = (10.50, 10.20)
NACELLE_RADIUS = (0.76, 0.72)
PROP_S = (2.95, 3.52)
PROP_RADIUS = 3.53 / 2.0  # 1.765 m (11 ft 7 in Hamilton Standard Hydromatic)

# Taildragger gear (exact aircraft.json ground contacts; replaced by build_gear.py from gear.toml)
MAIN_WHEEL_S = COG_S - 0.12
MAIN_WHEEL_RADIUS = 0.71
TAIL_WHEEL_S = COG_S + 11.36
TAIL_WHEEL_RADIUS = 0.33
MAIN_CONTACT_Z = -3.130
TAIL_CONTACT_Z = -2.445
MAIN_LEG_X = 3.22
MAIN_AXLE_Z = MAIN_CONTACT_Z + MAIN_WHEEL_RADIUS  # -2.420 m
TAIL_AXLE_Z = TAIL_CONTACT_Z + TAIL_WHEEL_RADIUS  # -2.115 m


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def empty(name: str, location, collection):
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


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Tag all corners with part_tag = (tag_id / 10.0, 1.0, 0.0, 1.0) for 4K skin bake.

    Tag map:
        0 = Fuselage
        1 = Fixed Wing
        2 = Engine Nacelles, Cowlings & Intercooler Scoops
        3 = Tailplane
        4 = Vertical Fin & Dorsal Fillet
        5 = Control Surfaces (Flaps, Ailerons, Elevators, Rudder)
        6 = Bendix Chin Turret / Ventral Fairings
        7 = Aerodynamic Hinge Fairings
    """
    if obj.type != "MESH":
        return
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * len(attr.data))


def clean_tube(name: str, points, radius: float, collection, mat, sides: int = 6):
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


def maybe_join(name: str, parts: list[bpy.types.Object], collection) -> bpy.types.Object:
    if len(parts) == 1:
        parts[0].name = name
        return parts[0]
    return join_meshes(name, parts, collection)


def ellipse_y(x: float, yy: float, zc: float, rx: float, rz: float, n: int = 24):
    return [
        (x + rx * math.cos(a), yy, zc + rz * math.sin(a))
        for a in (math.tau * i / n for i in range(n))
    ]


def superellipse_ring(x: float, yy: float, zc: float, rx: float, rz: float,
                      n_upper: float = 2.2, n_lower: float = 2.4, count: int = 26):
    pts = []
    for i in range(count):
        ang = math.tau * i / count
        ca, sa = math.cos(ang), math.sin(ang)
        exp = n_upper if sa >= 0.0 else n_lower
        p = 2.0 / exp
        px = x + rx * math.copysign(abs(ca) ** p, ca)
        pz = zc + rz * math.copysign(abs(sa) ** p, sa)
        pts.append((px, yy, pz))
    return pts


def contoured_tyre(name: str, center, radius: float, width: float, collection, mat,
                   radial_seg: int = 28, diamond_tread: bool = False):
    """Heavy B-17G aircraft tyre loft (exact outer radius for ground contact)."""
    cx, cy, cz = center
    hw = width * 0.5
    r_rim = radius * 0.48
    r_sh = radius * 0.89
    profile = [
        (-hw * 0.88, r_rim),
        (-hw * 1.00, r_rim + (r_sh - r_rim) * 0.45),
        (-hw * 0.96, r_sh),
        (-hw * 0.72, radius * 0.985),
        (-hw * 0.36, radius),
        (hw * 0.36, radius),
        (hw * 0.72, radius * 0.985),
        (hw * 0.96, r_sh),
        (hw * 1.00, r_rim + (r_sh - r_rim) * 0.45),
        (hw * 0.88, r_rim),
    ]
    verts = []
    faces = []
    np_len = len(profile)
    for i in range(radial_seg):
        ang = math.tau * i / radial_seg
        ca, sa = math.cos(ang), math.sin(ang)
        tread_mod = (1.0 - 0.008 * ((i + 1) % 2)) if diamond_tread else 1.0
        for j, (dx, rr) in enumerate(profile):
            r_use = rr * tread_mod if (diamond_tread and j in (4, 5)) else rr
            verts.append((cx + dx, cy + r_use * ca, cz + r_use * sa))
    for i in range(radial_seg):
        ni = (i + 1) % radial_seg
        for j in range(np_len):
            nj = (j + 1) % np_len
            faces.append((i * np_len + j, ni * np_len + j, ni * np_len + nj, i * np_len + nj))
    return mesh_object(name, verts, faces, collection, mat, smooth=True, split_angle_deg=48.0)


def fuselage_station_at(y: float):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.48 * (top - bottom)
    return width, top, bottom, mid


def fuselage_surface_point(y: float, angle: float, offset: float = 0.0):
    """Point on the B-17G fuselage cross-section with outward normal offset."""
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.4 if sn >= 0.0 else 2.3
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = (width + offset) * math.copysign(abs(c) ** power, c)
    z = mid + (radius + offset) * math.copysign(abs(sn) ** power, sn)
    return (x, y, z)


def section_ring(y: float, offset: float = 0.0, count: int = FUSELAGE_SEGMENTS):
    return [fuselage_surface_point(y, math.tau * i / count, offset=offset) for i in range(count)]


def upper_surface_z(y: float, x: float, offset: float = 0.0) -> float:
    width, top, bottom, mid = fuselage_station_at(y)
    c = min(1.0, abs(x) / max(width, 1e-6))
    return mid + (top - mid) * (max(0.0, 1.0 - c ** 2.4) ** (1.0 / 2.4)) + offset


def fuselage_side_x(y: float, z: float, side: float, offset: float = 0.008) -> float:
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = 2.4, max(1e-6, z_top - mid)
    else:
        n, radius = 2.3, max(1e-6, mid - z_bottom)
    t = min(0.99, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t ** n) ** (1.0 / n))
    return side * (x + offset)


def inset_bulkhead(name: str, s: float, z_lo: float, z_hi: float, inset: float, collection, mat):
    """Closed flat bulkhead strictly inset inside fuselage cross-section at station s."""
    y = _y(s)
    pts = []
    for i in range(28):
        p = fuselage_surface_point(y, i * math.tau / 28, offset=-inset)
        cz = max(z_lo, min(z_hi, p[2]))
        pts.append((p[0], p[1], cz))
    clean = [pts[0]]
    for p in pts[1:]:
        if (Vector(p) - Vector(clean[-1])).length > 0.015:
            clean.append(p)
    if len(clean) >= 3:
        return mesh_object(name, clean, [tuple(range(len(clean)))], collection, mat, smooth=False)
    return None


def patch(name: str, point, exterior, mats, pane: str = "window", div: int = 3, frame_r: float = 0.013):
    verts = [point(i / div, j / div) for i in range(div + 1) for j in range(div + 1)]
    faces = [
        (a, a + 1, a + div + 2, a + div + 1)
        for i in range(div)
        for j in range(div)
        for a in [i * (div + 1) + j]
    ]
    mesh_object(name, verts, faces, exterior, mats[pane], split_angle_deg=45.0)
    if frame_r > 0.0:
        for idx, edge in enumerate((verts[:div + 1], verts[-div - 1:], verts[::div + 1], verts[div::div + 1])):
            clean_tube(f"{name}Frame{idx}", edge, frame_r, exterior, mats["frame"], sides=6)


# ---------------------------------------------------------------------------
# Fuselage, Glazed Bombardier Nose, Flight-Deck Interior & Stepped Greenhouse
# ---------------------------------------------------------------------------


def build_bombardier_nose(exterior, mats):
    """Clear blown Perspex B-17G bombardier nose dome with flat optical bomb-aiming
    window, ANA 611 Interior Green flooring, Norden M-9 bombsight & cheek windows!
    """
    # Interior bombardier compartment (strictly inset inside T.O. 01-20EF-2 B-17G nose envelope!)
    inset_bulkhead("NoseRearBulkhead", 1.75, -1.78, 0.02, 0.065, exterior, mats["cockpit_dark"])
    # Tapered floor slab conforming strictly inside curved lower nose (s = 0.60..1.72 -> ZERO protrusion!)
    floor_rings = []
    for s_f in (0.60, 0.90, 1.25, 1.72):
        yf = _y(s_f)
        wf, _, bot_f, _ = fuselage_station_at(yf)
        zf_top = max(bot_f + 0.22, -1.46)
        zf_bot = zf_top - 0.045
        hw = max(0.22, wf * 0.62 - 0.08)
        floor_rings.append([(-hw, yf, zf_top), (hw, yf, zf_top), (hw, yf, zf_bot), (-hw, yf, zf_bot)])
    loft("BombardierFloor", floor_rings, exterior, mats["interior"],
         cap_start=True, cap_end=True, split_angle_deg=40.0)
    box("BombardierMat", (0.0, _y(1.25), -1.41), (0.42, 0.56, 0.05), exterior, mats["leather"])
    # Norden M-9 bombsight on articulated pedestal right behind optical nose pane
    cylinder("NordenPost", (0.0, _y(0.66), -1.14), 0.024, 0.26, exterior, mats["metal_strut"], vertices=8)
    box("NordenStabilizer", (0.0, _y(0.58), -1.04), (0.18, 0.20, 0.14), exterior, mats["cockpit_dark"])
    box("NordenSightHead", (0.0, _y(0.52), -0.88), (0.14, 0.16, 0.14), exterior, mats["metal_hub"])
    cylinder("NordenTelescope", (0.0, _y(0.42), -0.88), 0.028, 0.12, exterior, mats["cockpit_dark"],
             axis=(0, 1, 0), vertices=10)
    # Bombardier instrument console & bomb-release toggle boxes on port/starboard walls
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        box(f"NoseConsole{side}", (sign * 0.50, _y(1.22), -1.16), (0.14, 0.54, 0.24),
            exterior, mats["cockpit_dark"])

    # Blown Perspex bombardier nose dome (s = 0.002..NOSE_GLASS_S) matching blunt B-17G profile!
    nose_sts = [0.002, 0.03, 0.08, 0.16, 0.28, 0.48, 0.72, 0.98, NOSE_GLASS_S]
    nose_rings = [section_ring(_y(st), offset=0.008, count=28) for st in nose_sts]
    loft("NoseGlazing", nose_rings, exterior, mats["glass"],
         cap_start=True, cap_end=False, split_angle_deg=55.0)

    # Structural circumferential mounting collar & forward glazing frames
    clean_tube("NoseCollarAft", nose_rings[-1] + nose_rings[-1][:1], 0.022, exterior, mats["frame"], sides=6)
    clean_tube("NoseFrameMid", nose_rings[5] + nose_rings[5][:1], 0.011, exterior, mats["frame"], sides=6)
    # Longitudinal nose Perspex stiffener ribs (top/bottom/cheeks)
    for k in (3, 11, 17, 25):
        pts = [ring[k] for ring in nose_rings[1:]]
        clean_tube(f"NoseRib{k}", pts, 0.009, exterior, mats["frame"], sides=5)

    # Iconic B-17G flat circular optical bomb-aiming window pane at the nose apex!
    y_opt = _y(0.045)
    _, _, _, mid_opt = fuselage_station_at(y_opt)
    opt_c = Vector((0.0, y_opt, mid_opt - 0.02))
    opt_pts = [
        (opt_c.x + 0.175 * math.cos(a), opt_c.y + 0.015, opt_c.z + 0.165 * math.sin(a))
        for a in (math.tau * i / 18 for i in range(18))
    ]
    mesh_object("OpticalPanel", opt_pts, [tuple(range(len(opt_pts)))],
                exterior, mats["glass_clear"], smooth=False)
    clean_tube("OpticalPanelFrame", opt_pts + opt_pts[:1], 0.015, exterior, mats["frame"], sides=6)

    # Forward navigator/bombardier recessed side cheek windows + B-17G cheek .50 gun ports (s = 1.48..2.04)
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        def _cheek_pt(u, v, sign=sign, off=0.012):
            s_p = 1.48 + 0.56 * u
            z_p = -1.00 + 0.44 * v
            y_p = _y(s_p)
            return (fuselage_side_x(y_p, z_p, sign, offset=off), y_p, z_p)

        patch(f"CheekWinBack{side}", lambda u, v, f=_cheek_pt: f(u, v, off=0.005),
              exterior, mats, pane="cockpit_dark", div=2, frame_r=0.0)
        patch(f"CheekWin{side}", lambda u, v, f=_cheek_pt: f(u, v, off=0.013),
              exterior, mats, pane="window", div=2, frame_r=0.011)
        # Small cheek .50 cal gun barrel protruding cleanly forward-outboard
        cy_g = _y(1.76)
        cx_g = fuselage_side_x(cy_g, -0.78, sign, offset=0.01)
        cylinder_between(f"CheekGun{side}", (cx_g - sign * 0.06, cy_g, -0.78),
                         (cx_g + sign * 0.18, cy_g + 0.46, -0.80), 0.016,
                         exterior, mats["gun_metal"], vertices=7)


def build_flight_deck_interior(exterior, mats):
    """Sealed ANA 611 Interior Green B-17G flight deck with instrument panel, glare shield,
    central 4-lever Wright Cyclone throttle pedestal, dual control columns + Boeing spectacle
    yokes, armored seats & seated Pilot / Co-Pilot silhouettes! Strictly inset inside fuselage.
    """
    z_floor = -0.36

    # Conformant ANA 611 Interior Green cockpit tub strictly inset 6 cm inside fuselage skin
    tub_s = [2.62, 2.95, 3.35, 3.80, 4.30]
    tub_rings = []
    for s in tub_s:
        y = _y(s)
        ring = []
        for i in range(18):
            ang = math.radians(165.0 + i * 210.0 / 17.0)
            p = fuselage_surface_point(y, ang, offset=-0.065)
            ring.append((p[0], p[1], max(z_floor, min(0.08, p[2]))))
        tub_rings.append(ring)
    loft("FlightDeckTub", tub_rings, exterior, mats["interior"],
         cap_start=True, cap_end=True, split_angle_deg=45.0)

    inset_bulkhead("FlightDeckFwdBulk", 2.94, z_floor, 0.10, 0.065, exterior, mats["cockpit_dark"])
    inset_bulkhead("FlightDeckAftBulk", 4.30, z_floor, 0.44, 0.065, exterior, mats["cockpit_dark"])

    # Main flight instrument panel, glare shield & central 4-engine throttle pedestal (tucked aft of V-windscreen Row 0)
    box("FlightDeckInstrumentPanel", (0.0, _y(3.32), -0.06),
        (1.44, 0.16, 0.34), exterior, mats["cockpit_dark"])
    box("FlightDeckGlareShield", (0.0, _y(3.30), 0.11),
        (1.40, 0.22, 0.036), exterior, mats["cockpit_dark"])
    box("FlightDeckPedestal", (0.0, _y(3.52), -0.14),
        (0.24, 0.38, 0.36), exterior, mats["cockpit_dark"])
    for ti in range(4):
        tx = -0.072 + ti * 0.048
        cylinder_between(f"ThrottleLever{ti}", (tx, _y(3.48), 0.02), (tx, _y(3.40), 0.15),
                         0.008, exterior, mats["metal_hub"], vertices=6)

    # Side-by-side USAAF Pilot (port, -X) & Co-Pilot (starboard, +X) with dual Boeing yokes!
    for sx, role in ((-0.44, "Pilot"), (0.44, "CoPilot")):
        py = _y(3.72)
        seat_z = -0.22
        box(f"{role}SeatPan", (sx, py, seat_z), (0.42, 0.40, 0.06), exterior, mats["interior"])
        box(f"{role}SeatBack", (sx, py - 0.19, seat_z + 0.28), (0.40, 0.06, 0.50), exterior, mats["interior"])

        # Control column & Boeing half-wheel spectacle yoke
        cylinder_between(f"{role}YokeCol", (sx, _y(3.25), seat_z - 0.12), (sx, _y(3.38), seat_z + 0.32),
                         0.022, exterior, mats["cockpit_dark"], vertices=8)
        box(f"{role}YokeBar", (sx, _y(3.38), seat_z + 0.32), (0.30, 0.026, 0.026), exterior, mats["cockpit_dark"])
        for hs in (-1.0, 1.0):
            cylinder(f"{role}YokeGrip_{hs:+.0f}", (sx + hs * 0.14, _y(3.38), seat_z + 0.39),
                     0.015, 0.13, exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=6)

        # Seated USAAF 8th AF crew silhouette (A-2 brown leather jacket, yellow Mae West, Type B helmet)
        box(f"{role}Torso", (sx, py, seat_z + 0.25), (0.29, 0.19, 0.32), exterior, mats["pilot_jacket"])
        box(f"{role}Shoulders", (sx, py + 0.01, seat_z + 0.39), (0.38, 0.17, 0.11), exterior, mats["pilot_jacket"])
        box(f"{role}MaeWest", (sx, py + 0.03, seat_z + 0.42), (0.24, 0.18, 0.065), exterior, mats["pilot_mae_west"])
        cylinder(f"{role}Neck", (sx, py + 0.02, seat_z + 0.48), 0.048, 0.065,
                 exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8)
        head_rings = [
            [(sx + rx * math.cos(a), py + 0.035 + ry * math.sin(a), seat_z + dz)
             for a in (math.tau * i / 12 for i in range(12))]
            for dz, rx, ry in (
                (0.49, 0.066, 0.076), (0.545, 0.092, 0.104),
                (0.595, 0.088, 0.098), (0.630, 0.046, 0.052),
            )
        ]
        loft(f"{role}Helmet", head_rings, exterior, mats["leather"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)
        box(f"{role}Goggles", (sx, py + 0.135, seat_z + 0.565), (0.11, 0.026, 0.038),
            exterior, mats["cockpit_dark"])
        cylinder(f"{role}OxyMask", (sx, py + 0.132, seat_z + 0.520), 0.034, 0.054,
                 exterior, mats["cockpit_dark"], axis=(0, 1, 0), vertices=8)


def build_fuselage_and_canopy(exterior, mats):
    """Boeing B-17G circular-oval fuselage with real cutouts for the blown Perspex
    bombardier nose, stepped multi-pane flight-deck greenhouse & Cheyenne tail turret!
    """
    base_s = {NOSE_GLASS_S + i * (FUSELAGE_END_S - NOSE_GLASS_S) / 76 for i in range(77)}
    extra_s = {
        NOSE_GLASS_S, 1.65, 2.00, 2.38, 2.66, 2.90, 3.06, 3.24, 3.33, 3.44, 3.58,
        3.84, 4.10, 4.32, 4.65, 5.15, 5.55, 6.00, 10.35, 14.05, 14.70, 21.40, FUSELAGE_END_S,
    }
    st_list = sorted(base_s | extra_s)
    rings = [section_ring(_y(s)) for s in st_list]
    fuse = loft("Fuselage", rings, exterior, mats["airframe"],
                cap_start=True, cap_end=True, split_angle_deg=34.0)

    # Cut exact openings in the fuselage skin:
    # 1. Front nose opening (s <= NOSE_GLASS_S + 0.01 -> open to crystal-clear bombardier dome)
    # 2. Rear tail opening (s >= FUSELAGE_END_S - 0.01 -> open to Cheyenne tail turret)
    # 3. Flight-deck opening (s = 2.90..4.32, z >= 0.02 -> sealed back up to V-windscreen & side sills)
    bm = bmesh.new()
    bm.from_mesh(fuse.data)
    bm.faces.ensure_lookup_table()
    to_delete = []
    for f in bm.faces:
        c = f.calc_center_median()
        s_c = SPINNER_TIP_Y - c.y
        if len(f.verts) > 6 and (s_c <= NOSE_GLASS_S + 0.02 or s_c >= FUSELAGE_END_S - 0.02):
            to_delete.append(f)
            continue
        if 2.90 <= s_c <= 4.30 and c.z >= 0.06:
            to_delete.append(f)
            continue
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")

    # Guarantee every fuselage face normal points strictly OUTWARD
    bm.normal_update()
    for f in bm.faces:
        c = f.calc_center_median()
        s_c = max(NOSE_GLASS_S, min(FUSELAGE_END_S, SPINNER_TIP_Y - c.y))
        _, z_top, z_bot, _ = fuselage_station_at(_y(s_c))
        radial = Vector((c.x, 0.0, c.z - 0.5 * (z_top + z_bot)))
        if radial.length > 1e-4 and f.normal.dot(radial) < 0.0:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(fuse.data)
    bm.free()
    set_part_tag(fuse, 0)

    # Watertight NoseSealBulkhead (airframe skin) sealing forward fuselage bay end
    inset_bulkhead("NoseSealBulkhead", 2.92, -0.45, 0.14, 0.015, exterior, mats["airframe"])

    # Clear blown Perspex bombardier nose & Norden bombsight
    build_bombardier_nose(exterior, mats)

    # Sealed ANA 611 Interior Green flight deck & seated Pilot / Co-Pilot
    build_flight_deck_interior(exterior, mats)

    def _open_grid(name: str, grid, mat, smooth: bool = False, split_angle_deg: float = 24.0):
        nr, nc = len(grid), len(grid[0])
        verts = [p for row in grid for p in row]
        faces = [
            (r * nc + j, r * nc + j + 1, (r + 1) * nc + j + 1, (r + 1) * nc + j)
            for r in range(nr - 1)
            for j in range(nc - 1)
        ]
        obj = mesh_object(name, verts, faces, exterior, mat, smooth=smooth, split_angle_deg=split_angle_deg)
        bm_o = bmesh.new()
        bm_o.from_mesh(obj.data)
        for f in bm_o.faces:
            c = f.calc_center_median()
            out = Vector((c.x, 0.0, max(0.05, c.z + 0.10)))
            if f.normal.dot(out) < 0.0:
                f.normal_flip()
        bm_o.normal_update()
        bm_o.to_mesh(obj.data)
        bm_o.free()
        return obj

    # --- Iconic B-17G Stepped Flat-Faceted V-Windscreen, Side Windows & Solid Roof Header ---
    # 5 rows x 7 cols: j=0 port sill, 1 port corner, 2 port mid/eyebrow, 3 center V-post/spine, 4 stbd mid/eyebrow, 5 stbd corner, 6 stbd sill
    canopy_grid = [
        # Row 0: flat V-windscreen foot (y=3.137 center -> y=2.957 corners -> y=2.867 sills)
        [
            (-0.920, 2.867, 0.145),
            (-0.780, 2.957, 0.165),
            (-0.390, 3.047, 0.185),
            (0.000, 3.137, 0.205),
            (0.390, 3.047, 0.185),
            (0.780, 2.957, 0.165),
            (0.920, 2.867, 0.145),
        ],
        # Row 1: flat V-windscreen top header (y=2.757 center -> y=2.617 corners/sills)
        [
            (-0.975, 2.617, 0.145),
            (-0.730, 2.617, 0.460),
            (-0.365, 2.687, 0.4775),
            (0.000, 2.757, 0.495),
            (0.365, 2.687, 0.4775),
            (0.730, 2.617, 0.460),
            (0.975, 2.617, 0.145),
        ],
        # Row 2: eyebrow skylight aft / mid side window (s=3.84 -> y=2.357)
        [
            (-1.015, 2.357, 0.145),
            (-0.745, 2.357, 0.500),
            (-0.260, 2.357, 0.585),
            (0.000, 2.357, 0.595),
            (0.260, 2.357, 0.585),
            (0.745, 2.357, 0.500),
            (1.015, 2.357, 0.145),
        ],
        # Row 3: aft roof / side window (s=4.10 -> y=2.097)
        [
            (-1.025, 2.097, 0.145),
            (-0.760, 2.097, 0.515),
            (-0.260, 2.097, 0.615),
            (0.000, 2.097, 0.625),
            (0.260, 2.097, 0.615),
            (0.760, 2.097, 0.515),
            (1.025, 2.097, 0.145),
        ],
        # Row 4: aft greenhouse arch (s=4.32 -> y=1.877)
        [
            (-1.030, 1.877, 0.145),
            (-0.770, 1.877, 0.520),
            (-0.260, 1.877, 0.625),
            (0.000, 1.877, 0.635),
            (0.260, 1.877, 0.625),
            (0.770, 1.877, 0.520),
            (1.030, 1.877, 0.145),
        ],
    ]
    glass = _open_grid("CanopyGlass", canopy_grid, mats["glass"], smooth=False, split_angle_deg=24.0)
    set_part_tag(glass, 0)

    # Watertight airframe forward nose cowl ramp (s=2.86..Row 0) & side sill cheek decks (s=2.86..Row 4 down to z=-0.30)
    y_nose_lip = _y(2.86)
    nose_lip_row = [
        (fx, y_nose_lip, upper_surface_z(y_nose_lip, fx, offset=-0.012))
        for fx in (-0.935, -0.780, -0.390, 0.000, 0.390, 0.780, 0.935)
    ]
    cowl_bridge = _open_grid("CanopyCowlBridge", [nose_lip_row, canopy_grid[0]], mats["airframe"],
                             smooth=True, split_angle_deg=35.0)
    set_part_tag(cowl_bridge, 0)
    for side, j_sill in ((-1, 0), (1, 6)):
        lip_top_z = upper_surface_z(y_nose_lip, 0.935, offset=-0.012)
        sill_pts = [(side * 0.935, y_nose_lip, lip_top_z)] + [canopy_grid[r][j_sill] for r in range(len(canopy_grid))]
        cheek_rows = []
        for idx_r, (sx, sy, sz) in enumerate(sill_pts):
            # Lower edge anchors deep inside intact Fuselage below all deleted faces
            z_low = -0.34 if idx_r == 0 else -0.30
            x_low = fuselage_side_x(sy, z_low, side, offset=-0.002)
            cheek_rows.append([(x_low, sy, z_low), (sx, sy, sz)])
        sd = _open_grid(f"CanopySillDeck{'R' if side > 0 else 'L'}", cheek_rows, mats["airframe"],
                        smooth=True, split_angle_deg=35.0)
        set_part_tag(sd, 0)

    # Watertight aft step bulkhead capping the full CanopyGlass Row 4 contour down to intact Fuselage
    y_aft = canopy_grid[4][0][1]
    aft_poly = list(canopy_grid[4]) + [
        (fuselage_side_x(y_aft, -0.30, 1.0, offset=-0.002), y_aft, -0.30),
        (fuselage_side_x(y_aft, -0.45, 1.0, offset=-0.002), y_aft, -0.45),
        (fuselage_side_x(y_aft, -0.45, -1.0, offset=-0.002), y_aft, -0.45),
        (fuselage_side_x(y_aft, -0.30, -1.0, offset=-0.002), y_aft, -0.30),
    ]
    aft_bulk = mesh_object("AftCabinSealBulkhead", aft_poly, [tuple(range(len(aft_poly)))],
                           exterior, mats["airframe"], smooth=False)
    bm_a = bmesh.new()
    bm_a.from_mesh(aft_bulk.data)
    for f in bm_a.faces:
        if f.normal.y > 0.0:
            f.normal_flip()
    bm_a.normal_update()
    bm_a.to_mesh(aft_bulk.data)
    bm_a.free()
    set_part_tag(aft_bulk, 0)

    # Solid painted exterior roof header spine & aft roof deck (mats["frame"] -> cut cleanly in cockpit view)
    def _roof_off(p, j_col):
        nx = 0.25 if j_col <= 1 else (-0.25 if j_col >= 5 else 0.0)
        return (p[0] + nx * 0.006, p[1], p[2] + 0.008)

    spine_rows = [[_roof_off(canopy_grid[r][j], j) for j in (2, 3, 4)] for r in (1, 2, 3, 4)]
    _open_grid("CanopyRoofSpineDeck", spine_rows, mats["frame"], smooth=False, split_angle_deg=24.0)
    aft_roof_rows = [[_roof_off(canopy_grid[r][j], j) for j in range(1, 6)] for r in (2, 3, 4)]
    _open_grid("CanopyRoofAftDeck", aft_roof_rows, mats["frame"], smooth=False, split_angle_deg=24.0)

    # Exterior B-17G windscreen/side-window/eyebrow mullions (mats["frame"] -> ExteriorFrame)
    # Row 1 spans only j=1..5 (windscreen top header); side windows run cleanly from the single A-pillar (j=1/5) to Row 2.
    for r_idx, rad in ((0, 0.018), (1, 0.018), (2, 0.015), (4, 0.020)):
        bow_pts = canopy_grid[r_idx][1:6] if r_idx == 1 else canopy_grid[r_idx]
        clean_tube(f"CanopyBow_{r_idx}", bow_pts, rad, exterior, mats["frame"], sides=6)
    for j_idx, rad in ((0, 0.020), (1, 0.018), (3, 0.020), (5, 0.018), (6, 0.020)):
        clean_tube(f"CanopyLong_{j_idx}", [row[j_idx] for row in canopy_grid], rad, exterior, mats["frame"], sides=6)
    for j_idx in (2, 4):
        clean_tube(f"CanopyEyebrow_{j_idx}", [canopy_grid[1][j_idx], canopy_grid[2][j_idx]],
                   0.015, exterior, mats["frame"], sides=6)

    # Flush bomb-bay belly door seam rails (s = 4.6..8.8)
    for angle in (238, 270, 302):
        clean_tube(
            f"BombBayRail_{angle}",
            [fuselage_surface_point(_y(s), math.radians(angle), offset=0.004)
             for s in (4.6, 5.6, 6.7, 7.8, 8.8)],
            0.007, exterior, mats["frame"], sides=5,
        )


# ---------------------------------------------------------------------------
# Wings, Tailplane, Swept Dorsal Fin & Cleanly Separated Control Surfaces
# ---------------------------------------------------------------------------


def wing_z(x: float) -> float:
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_BREAK_X)


def wing_planform(t: float):
    x = SPAN_HALF * t
    le_s, te_s = _wing_edges_s(x)
    le_y, te_y = _y(le_s), _y(te_s)
    return x, max(le_y - te_y, 0.008), le_y, wing_z(x)


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t: float, chord_fraction: float, upper: bool):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, _ = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.0) * (abs(t) ** 1.4)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def wing_panel_loft(name: str, ts: list[float], c0: float, c1: float, exterior, mat, n_chord: int = 13):
    fs = [c0 + (c1 - c0) * (1.0 - math.cos(math.pi * i / n_chord)) / 2.0 for i in range(n_chord + 1)]
    loop = [(f, True) for f in fs]
    if c1 >= 0.999:
        loop[-1] = (1.0 - 1e-5, True)
    loop += [(f, False) for f in reversed(fs) if 0.0 < f < 1.0]
    rings = [[wing_point(t, f, top) for f, top in loop] for t in ts]
    return loft(name, rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)


def tail_z(x: float) -> float:
    return TAIL_Z + abs(x) * math.tan(TAIL_DIHEDRAL)


def tail_edges(x: float):
    le_s, te_s = _tail_edges_s(x)
    return _y(le_s), _y(te_s)


def tail_point(x: float, f: float, upper: bool):
    le_y, te_y = tail_edges(x)
    chord = max(le_y - te_y, 0.004)
    zc = tail_z(x)
    yc, yt, _ = naca_offset(0.0, 0.4, TAIL_THICKNESS, f)
    return (x, le_y - f * chord, zc + (yc + (yt if upper else -yt)) * chord)


def tail_panel_loft(name: str, xs: list[float], c0: float, c1: float, exterior, mat, n_chord: int = 11):
    fs = [c0 + (c1 - c0) * (1.0 - math.cos(math.pi * i / n_chord)) / 2.0 for i in range(n_chord + 1)]
    loop = [(f, True) for f in fs]
    if c1 >= 0.999:
        loop[-1] = (1.0 - 1e-5, True)
    loop += [(f, False) for f in reversed(fs) if 0.0 < f < 1.0]
    rings = [[tail_point(x, f, top) for f, top in loop] for x in xs]
    return loft(name, rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)


# ---------------------------------------------------------------------------
# Fin/rudder outline from the public-domain T.O. 01-20EF-2 side drawing
# ---------------------------------------------------------------------------


def _load_fin_outline() -> list[tuple[float, float, float]]:
    """(z, leading-edge s, trailing-edge s) of the fin/rudder from profiles.json."""
    path = Path(__file__).resolve().parents[2] / "art" / "aircraft" / ID / "profiles.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rows: list[tuple[float, float, float]] = []
    for row in data["side"]["rows"]:
        z = float(row["z"]) + SIDE_DZ
        if z < 0.05 or z > 4.20:
            continue
        runs = [run for run in row["runs"] if run[0] > 10.0 and run[1] >= 15.0]
        if not runs:
            continue
        le_s, te_s = max(runs, key=lambda run: run[1] - run[0])
        if te_s > 22.3 or le_s >= te_s:
            continue
        rows.append((z, float(le_s), float(te_s)))
    rows.sort()
    if len(rows) > 4:
        # 3-row box filter takes the 1 cm scan staircase out without moving the outline.
        zs = [r[0] for r in rows]
        les = [r[1] for r in rows]
        tes = [r[2] for r in rows]
        rows = [
            (
                zs[i],
                sum(les[max(0, i - 1):min(len(rows), i + 2)]) / (min(len(rows), i + 2) - max(0, i - 1)),
                sum(tes[max(0, i - 1):min(len(rows), i + 2)]) / (min(len(rows), i + 2) - max(0, i - 1)),
            )
            for i in range(len(rows))
        ]
    # Smooth C1 dorsal-fin fillet trim (z = 0.70..1.60 m) matching T.O. 01-20EF-2 concave sweep
    rows = [
        (
            z,
            le + (0.38 * (math.sin(math.pi * (z - 0.70) / 0.90) ** 2) if 0.70 < z < 1.60 else 0.0),
            te,
        )
        for z, le, te in rows
    ]
    return rows


_FIN_OUTLINE = _load_fin_outline()
_FIN_TOP_Z = _FIN_OUTLINE[-1][0]

# Maximum fin/rudder airfoil thickness by height (front-view width ~0.36 m; the
# T.O. front elevation is schematic, so the section stays the explicit 0.18-0.36 m
# bound recorded in validation.md and tapers into the rounded cap).
_FIN_WIDTHS = [
    (0.10, 0.20), (0.50, 0.29), (1.05, 0.355), (1.85, 0.36),
    (2.65, 0.35), (3.20, 0.33), (RUDDER_TOP_Z, 0.26), (3.74, 0.20),
    (3.84, 0.14), (3.90, 0.09), (_FIN_TOP_Z, 0.05),
]


def fin_outline_at(z: float) -> tuple[float, float]:
    if z <= _FIN_OUTLINE[0][0]:
        return _FIN_OUTLINE[0][1], _FIN_OUTLINE[0][2]
    if z >= _FIN_OUTLINE[-1][0]:
        return _FIN_OUTLINE[-1][1], _FIN_OUTLINE[-1][2]
    lo, hi = 0, len(_FIN_OUTLINE) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if _FIN_OUTLINE[mid][0] <= z:
            lo = mid
        else:
            hi = mid
    z0, le0, te0 = _FIN_OUTLINE[lo]
    z1, le1, te1 = _FIN_OUTLINE[hi]
    t = (z - z0) / max(z1 - z0, 1e-6)
    return le0 + (le1 - le0) * t, te0 + (te1 - te0) * t


def fin_thick(z: float) -> float:
    for i in range(len(_FIN_WIDTHS) - 1):
        z0, t0 = _FIN_WIDTHS[i]
        z1, t1 = _FIN_WIDTHS[i + 1]
        if z0 <= z <= z1:
            return t0 + (t1 - t0) * (z - z0) / (z1 - z0)
    return _FIN_WIDTHS[-1][1] if z >= _FIN_WIDTHS[-1][0] else _FIN_WIDTHS[0][1]


def rudder_hinge_s(z: float) -> float:
    return RUDDER_HINGE_INTERCEPT + RUDDER_HINGE_SLOPE * z


def _naca_fin_ring(z: float, le_s: float, te_s: float, f0: float, f1: float, panels: int = 10,
                   thickness: float | None = None):
    """Closed cross-section loop for the full fin/rudder airfoil between chord
    fractions f0..f1 (0 = leading edge, 1 = trailing edge)."""
    chord = max(te_s - le_s, 0.02)
    le_y = _y(le_s)
    t_max = fin_thick(z) if thickness is None else thickness
    thick_frac = max(t_max, 0.004) / chord
    fs = [f0 + (f1 - f0) * (1.0 - math.cos(math.pi * i / panels)) / 2.0 for i in range(panels + 1)]
    upper = []
    lower = []
    for xc in fs:
        half = naca_offset(0.0, 0.4, thick_frac, xc)[1] * chord
        y = le_y - xc * chord
        upper.append((half, y, z))
        lower.append((-half, y, z))
    if f0 <= 1e-6:
        # Leading-edge point is shared by both surfaces; keep one copy.
        return upper + list(reversed(lower[1:]))
    return upper + list(reversed(lower))


def _rudder_ring(z: float, le_s: float, te_s: float, panels: int = 8, nose_segments: int = 6):
    """Rudder cross-section: aft part of the fin airfoil with a rounded nose on
    the hinge line (apex on the drawing's slanted hinge station)."""
    chord = max(te_s - le_s, 0.06)
    thick_frac = fin_thick(z) / chord
    s_nose = rudder_hinge_s(z) + 0.5 * RUDDER_HINGE_GAP
    f = max(0.02, min(0.97, (s_nose - le_s) / chord))
    for _ in range(5):
        half = naca_offset(0.0, 0.4, thick_frac, f)[1] * chord
        f = max(0.02, min(0.97, (s_nose + half - le_s) / chord))
    s_center = le_s + f * chord
    half = naca_offset(0.0, 0.4, thick_frac, f)[1] * chord
    fs = [f + (1.0 - f) * (1.0 - math.cos(math.pi * i / panels)) / 2.0 for i in range(panels + 1)]
    upper = []
    lower = []
    for xc in fs:
        yt = naca_offset(0.0, 0.4, thick_frac, xc)[1] * chord
        y = _y(le_s + xc * chord)
        upper.append((yt, y, z))
        lower.append((-yt, y, z))
    nose = []
    for k in range(1, nose_segments):
        phi = math.pi * k / nose_segments
        xlat = -half * math.cos(phi)
        s = s_center - half * math.sin(phi)
        nose.append((xlat, _y(s), z))
    return upper + list(reversed(lower)) + nose


def build_surfaces(exterior, mats):
    mat = mats["airframe"]
    t_break = WING_BREAK_X / SPAN_HALF

    t_tip0 = WING_TIP_START_X / SPAN_HALF
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        # Split wing cleanly into Centre, Inner (flap cut), Outer (aileron cut), and dense C1 Elliptical Tip
        # Physical 6 mm hinge gap -> zero Z-fighting!
        wing_specs = (
            ("WingCentre", 0.0, 0.12, 1.0, None),
            ("WingInner", 0.12, 0.56, 0.74, "Flap"),
            ("WingOuter", 0.56, t_tip0, 0.74, "Aileron"),
            ("WingTip", t_tip0, 1.00, 1.0, None),
        )
        for label, t0, t1, split, moving in wing_specs:
            if label == "WingTip":
                raw_ts = [t0 + (t1 - t0) * math.sin(0.5 * math.pi * i / 16) for i in range(17)]
            else:
                n_st = 14 if (t1 - t0) > 0.30 else 8
                raw_ts = [t0 + (t1 - t0) * i / (n_st - 1) for i in range(n_st)]
            if t0 < t_break < t1:
                raw_ts = sorted(set(raw_ts + [t_break]))
            ts = [sign * t for t in raw_ts]
            fixed = wing_panel_loft(label + side, ts, 0.0, split, exterior, mat, n_chord=13)
            set_part_tag(fixed, 1)

            if moving:
                t_mid = sign * 0.5 * (t0 + t1)
                hinge_hi = wing_point(t_mid, split, True)
                hinge_lo = wing_point(t_mid, split, False)
                hinge_mid = (hinge_hi[0], hinge_hi[1], 0.5 * (hinge_hi[2] + hinge_lo[2]))
                node = empty(moving + side, hinge_mid, exterior)
                ctrl = wing_panel_loft(f"{moving}Surface{side}", ts, split + 0.004, 1.0,
                                       exterior, mat, n_chord=8)
                set_part_tag(ctrl, 5)
                parent_keep(ctrl, node)

        # Iconic B-17G wing leading-edge intercooler & oil-cooler slotted air intakes!
        # Placed cleanly in the leading edge between fuselage/inner, inner/outer & outboard of outer nacelle
        for idx, (x_in0, x_in1) in enumerate(((1.65, 2.38), (4.40, 5.45), (7.65, 8.35))):
            xm = sign * 0.5 * (x_in0 + x_in1)
            w_slot = (x_in1 - x_in0)
            t_m = xm / SPAN_HALF
            p_le = wing_point(t_m, 0.015, True)
            p_lo = wing_point(t_m, 0.015, False)
            zc_s = 0.5 * (p_le[2] + p_lo[2])
            h_slot = max(0.08, (p_le[2] - p_lo[2]) * 0.52)
            # Dark recessed intake throat & metallic horizontal splitter vane
            box(f"WingCoolerMouth{side}{idx}", (xm, p_le[1] - 0.02, zc_s),
                (w_slot, 0.08, h_slot), exterior, mats["exhaust_bore"])
            box(f"WingCoolerLip{side}{idx}", (xm, p_le[1] + 0.01, zc_s),
                (w_slot + 0.03, 0.04, 0.016), exterior, mats["metal_strut"])
            for vx in (-0.28, 0.0, 0.28):
                box(f"WingCoolerVane{side}{idx}_{vx:+.2f}", (xm + vx * w_slot, p_le[1] - 0.005, zc_s),
                    (0.014, 0.06, h_slot * 0.85), exterior, mats["metal_strut"])

        # Tailplane (inboard fixed + separated Elevator + full-chord C1 elliptical TailplaneTip!)
        xs_tail_in = [sign * (0.20 + (TAIL_TIP_START_X - 0.20) * i / 11) for i in range(12)]
        tp = tail_panel_loft("Tailplane" + side, xs_tail_in, 0.0, 0.695, exterior, mat, n_chord=11)
        set_part_tag(tp, 3)

        xs_tail_tip = [
            sign * (TAIL_TIP_START_X + (TAIL_SPAN_HALF - TAIL_TIP_START_X) * math.sin(0.5 * math.pi * i / 14))
            for i in range(15)
        ]
        tp_tip = tail_panel_loft("TailplaneTip" + side, xs_tail_tip, 0.0, 1.0, exterior, mat, n_chord=11)
        set_part_tag(tp_tip, 3)

        x_mid = sign * 0.52 * TAIL_TIP_START_X
        el_hinge = tail_point(x_mid, 0.70, True)
        el_node = empty("Elevator" + side, (el_hinge[0], el_hinge[1], tail_z(x_mid)), exterior)
        xs_el = [sign * (0.52 + (TAIL_TIP_START_X - 0.54) * i / 10) for i in range(11)]
        el = tail_panel_loft(f"ElevatorSurface{side}", xs_el, 0.702, 1.0, exterior, mat, n_chord=7)
        set_part_tag(el, 5)
        parent_keep(el, el_node)

    # --- T.O. 01-20EF-2 Tall S-Curved Dorsal Fin & Shared-Airfoil Rudder ---
    hinge_gap_half = 0.5 * RUDDER_HINGE_GAP
    fin_zs = [
        0.10, 0.20, 0.30, 0.42, 0.56, 0.74, 0.96, 1.24,
        1.56, 1.90, 2.25, 2.60, 2.95, 3.22, 3.44, 3.58,
        RUDDER_TOP_Z - 0.002,
    ]
    fin_rings = []
    for z in fin_zs:
        le_s, te_s = fin_outline_at(z)
        s_split = rudder_hinge_s(z) - hinge_gap_half
        s_split = min(max(s_split, le_s + 0.12), te_s - 0.08)
        f_split = min(max((s_split - le_s) / (te_s - le_s), 0.05), 0.95)
        fin_rings.append(_naca_fin_ring(z, le_s, te_s, 0.0, f_split, panels=10))
    cap_zs = [
        RUDDER_TOP_Z, 3.70, 3.76, 3.81, 3.86, 3.90, _FIN_TOP_Z,
    ]
    for z in cap_zs:
        if z > _FIN_TOP_Z + 1e-4:
            continue
        le_s, te_s = fin_outline_at(z)
        fin_rings.append(_naca_fin_ring(z, le_s, te_s, 0.0, 1.0, panels=10))
    # Smooth elliptical dome cap matching the T.O. 01-20EF-2 apex (+3.980 m).
    top_le, top_te = fin_outline_at(_FIN_TOP_Z)
    cap_center = 0.5 * (top_le + top_te)
    cap_half = 0.5 * (top_te - top_le)
    cap_top_thick = fin_thick(_FIN_TOP_Z)
    dome_h = 0.045
    for u in (0.35, 0.60, 0.78, 0.90, 0.97, 0.999):
        z = _FIN_TOP_Z + dome_h * u
        half = max(cap_half * math.sqrt(max(0.0, 1.0 - u * u)), 0.01)
        t_ring = max(cap_top_thick * (half / max(cap_half, 1e-4)), 0.004)
        fin_rings.append(_naca_fin_ring(
            z, cap_center - half, cap_center + half, 0.0, 1.0, panels=10, thickness=t_ring))
    fin_obj = loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(fin_obj, 4)

    # Rudder: hinged on the slanted drawing line, bottom edge above rear tailcone.
    rudder_top = RUDDER_TOP_Z - 0.006
    rudder_zs = [
        RUDDER_BOTTOM_Z, 0.30, 0.42, 0.56, 0.74, 0.96, 1.24, 1.56,
        1.90, 2.25, 2.60, 2.95, 3.22, 3.42, 3.55, rudder_top,
    ]
    hinge_z = 0.5 * (RUDDER_BOTTOM_Z + rudder_top)
    hinge_y = _y(rudder_hinge_s(hinge_z))
    rudder_node = empty("Rudder", (0.0, hinge_y, hinge_z), exterior)
    rudder_rings = []
    for z in rudder_zs:
        le_s, te_s = fin_outline_at(z)
        rudder_rings.append(_rudder_ring(z, le_s, te_s))
    rudder_mesh = loft("RudderSurface", rudder_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(rudder_mesh, 5)
    parent_keep(rudder_mesh, rudder_node)

    for z_h in (0.90, 1.95, 3.00):
        s_h = rudder_hinge_s(z_h)
        box(f"FinHinge_{z_h:.1f}", (0.0, _y(s_h), z_h), (0.14, 0.06, 0.028), exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# 4x Wright R-1820-97 Cyclone 9-Cyl Radials, GE Turbos & Hamilton Standard Props
# ---------------------------------------------------------------------------


def nacelle_centre_z(st: float, front_s: float, base: float) -> float:
    f = min(1.0, max(0.0, (st - front_s) / (10.4 - front_s)))
    f = f * f * (3.0 - 2.0 * f)
    return base + 0.13 * f


def build_engines(exterior, mats):
    """4x Wright R-1820-97 Cyclone 9-cylinder radial engines:
    - Smooth circular NACA radial cowlings with rolled metallic intake lips
    - Exposed 9-cylinder radial engines: finned barrels, rocker heads, 18 chrome pushrods,
      reduction-gear crankcase nose dome, ignition harness ring & twin magnetos
    - Openable cooling cowl-flap louver rings around cowling trailing edges
    - Under-nacelle General Electric B-22 turbosupercharger housings, collector ducts & wastegates
    - 4x 3-blade Hamilton Standard Hydromatic propellers with brushed hubs, root cuffs & yellow tips
    """
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        for k, (x0, z0, front, rear, radius) in enumerate(zip(
                NACELLE_X, NACELLE_Z, NACELLE_FRONT_S, NACELLE_REAR_S, NACELLE_RADIUS)):
            label = f"{side}{k + 1}"
            x = sign * x0
            is_inner = (k == 0)
            sh = 0.50 if k == 1 else 0.0

            # 1. Circular NACA Radial Cowling & Aft Wing Nacelle Fairing
            nac_profile = [
                (front + 0.02, radius * 0.93),
                (front + 0.14, radius * 0.99),
                (front + 0.36, radius),
                (front + 0.95, radius),
                (front + 1.28, radius - 0.02),
                (front + 1.95, radius - 0.04),
                (6.40 + sh, radius - 0.10),
                (7.30 + sh, radius - 0.20),
                (8.20 + sh, radius - 0.34),
                (9.10 + sh, radius - 0.48),
                (rear - 0.35, 0.16),
                (rear, 0.03),
            ]
            nac_rings = [
                ellipse_y(x, _y(st), nacelle_centre_z(st, front, z0), r, r * 0.96, n=28)
                for st, r in nac_profile
            ]
            nac = loft(f"Nacelle{label}", nac_rings, exterior, mats["airframe"],
                       cap_start=False, cap_end=True, split_angle_deg=36.0)
            set_part_tag(nac, 2)

            # Rolled metallic NACA cowling intake lip + deep dark baffle backing plate
            lip_rings = [
                ellipse_y(x, _y(front - 0.02), z0, radius * 0.89, radius * 0.86, 26),
                ellipse_y(x, _y(front + 0.03), z0, radius * 0.935, radius * 0.90, 26),
                ellipse_y(x, _y(front + 0.09), z0, radius * 0.78, radius * 0.76, 26),
                ellipse_y(x, _y(front + 0.20), z0, radius * 0.73, radius * 0.71, 26),
            ]
            loft(f"CowlLip{label}", lip_rings, exterior, mats["metal_hub"],
                 cap_start=False, cap_end=False, split_angle_deg=48.0)
            cylinder(f"CowlBaffle{label}", (x, _y(front + 0.42), z0), radius * 0.72, 0.05,
                     exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=22)

            # Openable cooling cowl-flap louver ring around trailing edge of cowling (front + 1.10..1.34)
            # Each flap lies tangential around the cylindrical cowling (rotated around Y axis!)
            z_cf = nacelle_centre_z(front + 1.22, front, z0)
            y_cf0 = _y(front + 1.12)
            y_cf1 = _y(front + 1.34)
            for cf_i in range(12):
                ang = math.tau * cf_i / 12.0 + math.pi / 12.0
                if abs(math.sin(ang) - 1.0) < 0.08:
                    continue
                d_ang = math.tau / 12.0 * 0.42
                r_f0 = radius - 0.006
                r_f1 = radius + 0.028  # crisp slightly-opened cooling flare at trailing edge!
                p_pts = []
                for a_p in (ang - d_ang, ang + d_ang):
                    ca, sa = math.cos(a_p), math.sin(a_p)
                    p_pts.append((x + r_f0 * ca, y_cf0, z_cf + r_f0 * 0.96 * sa))
                for a_p in (ang + d_ang, ang - d_ang):
                    ca, sa = math.cos(a_p), math.sin(a_p)
                    p_pts.append((x + r_f1 * ca, y_cf1, z_cf + r_f1 * 0.96 * sa))
                # Thin extruded petal (outer + inner face)
                in_pts = []
                for px, py_c, pz in p_pts:
                    rx_v = px - x
                    rz_v = pz - z_cf
                    rl = max(1e-4, math.hypot(rx_v, rz_v))
                    in_pts.append((px - 0.014 * rx_v / rl, py_c, pz - 0.014 * rz_v / rl))
                mesh_object(
                    f"CowlFlap{label}_{cf_i}",
                    p_pts + in_pts,
                    [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
                    exterior,
                    mats["metal_strut"],
                    smooth=False,
                )

            # Upper-cowling carburetor air intake scoop (flush teardrop on top of radial cowl)
            carb_rings = [
                ellipse_y(x, _y(front + d), z0 + radius * 0.96 + dz, rx, rz, 12)
                for d, rx, rz, dz in (
                    (0.18, 0.085, 0.036, 0.012),
                    (0.34, 0.098, 0.042, 0.018),
                    (0.68, 0.078, 0.032, 0.012),
                    (0.95, 0.025, 0.010, 0.002),
                )
            ]
            carb = loft(f"CarbScoop{label}", carb_rings, exterior, mats["airframe"],
                        cap_start=True, cap_end=True, split_angle_deg=44.0)
            set_part_tag(carb, 2)
            box(f"CarbMouth{label}", (x, _y(front + 0.175), z0 + radius * 0.96 + 0.014),
                (0.12, 0.026, 0.048), exterior, mats["exhaust_bore"])

            # 2. Exposed 9-Cylinder Wright R-1820-97 Cyclone Single-Row Radial Engine!
            y_eng = _y(front + 0.26)
            # Cast-grey Cyclone reduction-gear nose crankcase dome, flange, ignition ring & twin magnetos
            cylinder(f"RadialNoseCase{label}", (x, y_eng + 0.04, z0), 0.22, 0.16,
                     exterior, mats["engine_grey"], axis=(0, 1, 0), vertices=16)
            cylinder(f"RadialNoseFlange{label}", (x, y_eng + 0.12, z0), 0.145, 0.055,
                     exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=14)
            cylinder(f"RadialIgnitionRing{label}", (x, y_eng + 0.01, z0), 0.245, 0.026,
                     exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=16)
            for ms in (-1.0, 1.0):
                box(f"RadialMagneto{label}_{ms:+.0f}", (x + ms * 0.145, y_eng + 0.07, z0 + 0.135),
                    (0.068, 0.088, 0.078), exterior, mats["cockpit_dark"])

            # 9 finned Cyclone radial cylinders with alloy rocker-box heads, cooling fins & 18 chrome pushrods!
            r_cyl_outer = radius * 0.68
            # Exhaust collector ring behind cylinder bank
            collector_pts = [
                (x + (r_cyl_outer * 0.78) * math.cos(math.tau * i / 18.0),
                 y_eng - 0.11,
                 z0 + (r_cyl_outer * 0.78) * math.sin(math.tau * i / 18.0))
                for i in range(19)
            ]
            clean_tube(f"RadialCollectorRing{label}", collector_pts, 0.032, exterior, mats["hot_steel"], sides=6)

            for ci in range(9):
                a = math.pi * 0.5 + math.tau * ci / 9.0
                ca, sa = math.cos(a), math.sin(a)
                tx, tz = -sa, ca
                # Finned dark-iron cylinder barrel
                cylinder_between(
                    f"RadialCyl{label}_{ci}",
                    (x + 0.19 * ca, y_eng - 0.03, z0 + 0.19 * sa),
                    (x + r_cyl_outer * ca, y_eng - 0.03, z0 + r_cyl_outer * sa),
                    0.072, exterior, mats["engine_iron"], vertices=10,
                )
                # Distinct machined radial cooling-fin collars along each cylinder barrel
                for rf in (0.28, 0.36, 0.43):
                    cylinder_between(
                        f"RadialFin{label}_{ci}_{rf:.2f}",
                        (x + (rf - 0.012) * ca, y_eng - 0.03, z0 + (rf - 0.012) * sa),
                        (x + (rf + 0.012) * ca, y_eng - 0.03, z0 + (rf + 0.012) * sa),
                        0.088, exterior, mats["engine_iron"], vertices=10,
                    )
                # Cast aluminum cylinder rocker-box head cap
                cylinder_between(
                    f"RadialHead{label}_{ci}",
                    (x + (r_cyl_outer - 0.04) * ca, y_eng - 0.03, z0 + (r_cyl_outer - 0.04) * sa),
                    (x + (r_cyl_outer + 0.055) * ca, y_eng - 0.03, z0 + (r_cyl_outer + 0.055) * sa),
                    0.080, exterior, mats["metal_strut"], vertices=8,
                )
                # Twin bright steel pushrod tubes flanking front face of each cylinder
                for ps in (-0.030, 0.030):
                    cylinder_between(
                        f"RadialPushrod{label}_{ci}_{ps:+.2f}",
                        (x + 0.18 * ca + tx * ps * 0.72, y_eng + 0.035, z0 + 0.18 * sa + tz * ps * 0.72),
                        (x + r_cyl_outer * ca + tx * ps, y_eng + 0.015, z0 + r_cyl_outer * sa + tz * ps),
                        0.009, exterior, mats["chrome"], vertices=6,
                    )

            # 3. Under-Nacelle General Electric Type B-22 Turbosupercharger & Wastegate Fairing!
            # Tucked cleanly along the lower nacelle belly (s = front + 2.05..3.15; zero silhouette bloat!)
            t_s = front + 2.55 if not is_inner else front + 3.45  # aft of main gear well on inner nacelles!
            t_y = _y(t_s)
            t_z = nacelle_centre_z(t_s, front, z0) - (radius - 0.18 if is_inner else radius - 0.08) * 0.88
            t_side = -sign
            # Stainless collector exhaust pipe feeding the GE turbine volute
            clean_tube(
                f"TurboCollector{label}",
                [
                    (x + t_side * 0.42, _y(front + 1.35), z0 - 0.50),
                    (x + t_side * 0.30, _y(t_s - 0.45), t_z + 0.08),
                    (x + t_side * 0.14, t_y + 0.12, t_z + 0.04),
                ],
                0.052, exterior, mats["hot_steel"], sides=7,
            )
            # Recessed turbine well + cast heat-tinted volute scroll + exposed GE impeller rotor
            cylinder(f"TurboWell{label}", (x, t_y, t_z + 0.025), 0.21, 0.05,
                     exterior, mats["exhaust_bore"], axis=(0, 0, 1), vertices=14)
            cylinder(f"TurboVolute{label}", (x, t_y, t_z - 0.005), 0.175, 0.055,
                     exterior, mats["hot_steel"], axis=(0, 0, 1), vertices=14)
            cylinder(f"TurboRotor{label}", (x, t_y, t_z - 0.032), 0.112, 0.026,
                     exterior, mats["exhaust"], axis=(0, 0, 1), vertices=12)
            # Wastegate exhaust dump nozzle angled aft
            cylinder_between(
                f"TurboWastegate{label}",
                (x - t_side * 0.12, t_y - 0.10, t_z + 0.02),
                (x - t_side * 0.20, t_y - 0.34, t_z - 0.03),
                0.040, exterior, mats["exhaust"], vertices=8,
            )

            # 4. 3-Blade Hamilton Standard Hydromatic Propeller (Brushed Dome Hub + Yellow Tips!)
            prop_y = _y(PROP_S[k])
            prop = empty(f"Propeller{label}", (x, prop_y, z0), exterior)

            # Stepped brushed-aluminum Hydromatic feathering dome (NO "Blades" in name -> stays in silhouette!)
            hub_dome = loft(
                f"PropellerHub{label}",
                [
                    ellipse_y(x, prop_y + d, z0, r, r, 18)
                    for d, r in (
                        (0.095, 0.020), (0.075, 0.068), (0.035, 0.124),
                        (-0.045, 0.142), (-0.120, 0.150), (-0.215, 0.136),
                    )
                ],
                exterior, mats["metal_hub"], cap_start=True, cap_end=True, split_angle_deg=44.0,
            )
            parent_keep(hub_dome, prop)

            # 3 twisted airfoil aluminum blades with root cuffs and crisp 4-inch USAAF yellow tips
            blade_sec = (
                (-0.50, 0.00), (-0.34, 0.42), (-0.08, 0.50), (0.22, 0.40), (0.46, 0.14),
                (0.50, 0.00), (0.44, -0.14), (0.14, -0.34), (-0.18, -0.38), (-0.40, -0.28),
            )
            blade_stations = (
                (0.15, 0.128, 47.0, 0.062),
                (0.35, 0.195, 41.0, 0.050),
                (0.66, 0.258, 34.0, 0.040),
                (1.02, 0.275, 28.0, 0.034),
                (1.38, 0.238, 23.0, 0.026),
                (1.60, 0.175, 19.5, 0.020),
                (1.71, 0.112, 17.5, 0.015),
                (PROP_RADIUS, 0.032, 16.0, 0.010),
            )
            blade_meshes = []
            cuff_meshes = []
            for bi in range(3):
                theta = math.pi * 0.5 + bi * math.tau / 3.0 + math.radians(18.0)
                rx, rz = math.cos(theta), math.sin(theta)
                tx, tz = -rz, rx
                b_rings = []
                for r, chord, pitch_deg, thick in blade_stations:
                    a = math.radians(pitch_deg)
                    cx = x + rx * r
                    cz = z0 + rz * r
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
                blade = loft(
                    f"PropellerBlades{label}_{bi}", b_rings, exterior, mats["prop_blade"],
                    cap_start=True, cap_end=True, split_angle_deg=48.0,
                )
                blade.data.materials.append(mats["yellow_tip"])
                for poly in blade.data.polygons:
                    pc = poly.center
                    if math.hypot(pc.x - x, pc.z - z0) > 1.60:
                        poly.material_index = 1
                blade_meshes.append(blade)

                cuff = cylinder_between(
                    f"PropellerBladesCuff{label}_{bi}",
                    (x + rx * 0.11, prop_y, z0 + rz * 0.11),
                    (x + rx * 0.24, prop_y, z0 + rz * 0.24),
                    0.056, exterior, mats["metal_strut"], vertices=10,
                )
                cuff_meshes.append(cuff)

            parent_keep(join_meshes(f"PropellerBlades{label}", blade_meshes, exterior), prop)
            parent_keep(join_meshes(f"PropellerBladesCuffs{label}", cuff_meshes, exterior), prop)


# ---------------------------------------------------------------------------
# Articulated Boeing Twin-Oleo Main Gear & Castoring Tailwheel (Exact Contacts)
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    # --- 1. Heavy Boeing Twin-Oleo Main Landing Gear (GearMainL, GearMainR) ---
    for side_sign, suffix in ((-1.0, "L"), (1.0, "R")):
        tag = f"Main{suffix}"
        x = side_sign * MAIN_LEG_X
        wy = _y(MAIN_WHEEL_S)
        top_z = -1.42
        radius = MAIN_WHEEL_RADIUS  # 0.71 m -> bottom at EXACT -3.130 m!
        width = 0.38
        axle_z = MAIN_AXLE_Z  # -2.420 m
        node = empty(f"Gear{tag}", (x, wy - 0.18, top_z), exterior)

        # Open Zinc Chromate recessed nacelle wheel bay inside inner nacelle (static!)
        box(f"NacelleWell{tag}", (x, wy - 0.25, top_z + 0.05), (0.88, 1.55, 0.16),
            exterior, mats["wheel_well"])
        box(f"NacelleWellDark{tag}", (x, wy - 0.25, top_z + 0.08), (0.76, 1.42, 0.10),
            exterior, mats["exhaust_bore"])

        strut_parts = []
        chrome_parts = []
        hub_parts = []
        dark_parts = []

        # Upper trunnion cross-beam & mid brace
        strut_parts.append(cylinder(f"GearTrunnion{tag}", (x, wy - 0.18, top_z),
                                    0.068, 0.66, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12))
        strut_parts.append(cylinder(f"GearCrossBeam{tag}", (x, wy - 0.08, -1.92),
                                    0.044, 0.56, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))

        # Twin heavy oleo struts + polished chrome pistons + aft folding retraction drag braces
        for delta in (-0.27, 0.27):
            p_top = (x + delta, wy - 0.18, top_z)
            p_mid = (x + delta * 0.92, wy - 0.06, -2.08)
            p_bot = (x + delta * 0.80, wy, axle_z)
            strut_parts.append(cylinder_between(f"GearOleo{tag}_{delta:+.2f}", p_top, p_mid,
                                                0.076, exterior, mats["metal_strut"], vertices=14))
            hub_parts.append(cylinder(f"GearCollar{tag}_{delta:+.2f}", p_mid, 0.092, 0.085,
                                      exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=12))
            chrome_parts.append(cylinder_between(f"GearPiston{tag}_{delta:+.2f}", p_mid, p_bot,
                                                 0.052, exterior, mats["chrome"], vertices=12))
            strut_parts.append(cylinder_between(
                f"GearRetractStrut{tag}_{delta:+.2f}",
                (x + delta * 0.88, wy - 1.06, top_z + 0.04),
                (x + delta * 0.92, wy - 0.06, -2.02),
                0.040, exterior, mats["metal_strut"], vertices=10,
            ))

        # Diagonal X-bracing between twin oleos + hinged torque scissor links
        strut_parts.append(cylinder_between(
            f"GearDiagA{tag}", (x - 0.25, wy - 0.14, -1.52), (x + 0.24, wy - 0.08, -1.92),
            0.025, exterior, mats["metal_strut"], vertices=8,
        ))
        strut_parts.append(cylinder_between(
            f"GearDiagB{tag}", (x + 0.25, wy - 0.14, -1.52), (x - 0.24, wy - 0.08, -1.92),
            0.025, exterior, mats["metal_strut"], vertices=8,
        ))
        knee = (x + 0.24, wy - 0.24, -2.24)
        strut_parts.append(cylinder_between(f"GearScissorUp{tag}", (x + 0.24, wy - 0.08, -2.10), knee,
                                            0.020, exterior, mats["metal_strut"], vertices=8))
        strut_parts.append(cylinder_between(f"GearScissorLo{tag}", knee, (x + 0.22, wy - 0.04, -2.38),
                                            0.020, exterior, mats["metal_strut"], vertices=8))
        hub_parts.append(cylinder(f"GearScissorPin{tag}", knee, 0.026, 0.075,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=8))

        # Flexible hydraulic brake hose routed cleanly down inboard oleo leg
        dark_parts.append(clean_tube(
            f"GearBrakeLine{tag}",
            [
                (x - side_sign * 0.29, wy - 0.16, -1.50),
                (x - side_sign * 0.30, wy - 0.12, -1.82),
                (x - side_sign * 0.29, wy - 0.10, -2.14),
                (x - side_sign * 0.23, wy - 0.04, axle_z),
            ],
            0.013, exterior, mats["dark"], sides=6,
        ))

        # Axle, cast bolted hub (8 bolts per side) & brake drum
        hub_parts.append(cylinder(f"GearAxle{tag}", (x, wy, axle_z), 0.066, width * 1.44,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14))
        hub_parts.append(cylinder(f"GearHub{tag}", (x, wy, axle_z), radius * 0.48, width * 0.94,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=22))
        strut_parts.append(cylinder(f"GearHubCap{tag}", (x, wy, axle_z), radius * 0.21, width * 1.08,
                                    exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=14))
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                dark_parts.append(cylinder(
                    f"GearBolt{tag}_{bi}_{fs:+.0f}",
                    (x + fs * width * 0.48, wy + 0.23 * math.cos(ba), axle_z + 0.23 * math.sin(ba)),
                    0.019, 0.024, exterior, mats["dark"], axis=(1, 0, 0), vertices=6,
                ))

        # Contoured heavy diamond-tread B-17G main tyre (exact radius 0.71 m -> bottom at -3.750 m!)
        tyre = contoured_tyre(f"GearWheel{suffix}", (x, wy, axle_z), radius, width,
                              exterior, mats["tyre"], radial_seg=28, diamond_tread=True)

        parent_keep(maybe_join(f"GearStruts{tag}", strut_parts, exterior), node)
        parent_keep(maybe_join(f"GearChrome{tag}", chrome_parts, exterior), node)
        parent_keep(maybe_join(f"GearHubs{tag}", hub_parts, exterior), node)
        parent_keep(maybe_join(f"GearDetail{tag}", dark_parts, exterior), node)
        parent_keep(tyre, node)

    # --- 2. Castoring Tailwheel (GearTail, exact contact at -2.445 m!) ---
    ny = _y(TAIL_WHEEL_S)
    t_top = -1.42
    t_rad = TAIL_WHEEL_RADIUS  # 0.33 m
    t_wid = 0.22
    t_axle = TAIL_AXLE_Z  # -2.115 m -> bottom at EXACT -2.445 m!
    tail_node = empty("GearTail", (0.0, ny + 0.10, t_top), exterior)

    t_struts = []
    t_chrome = []
    t_hubs = []

    t_struts.append(cylinder_between("GearTailOleo", (0.0, ny + 0.14, t_top), (0.0, ny + 0.05, -1.78),
                                     0.052, exterior, mats["metal_strut"], vertices=12))
    t_hubs.append(cylinder("GearTailCollar", (0.0, ny + 0.05, -1.78), 0.066, 0.055,
                           exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=10))
    t_chrome.append(cylinder_between("GearTailPiston", (0.0, ny + 0.05, -1.78), (0.0, ny + 0.02, -1.94),
                                     0.038, exterior, mats["chrome"], vertices=10))
    t_struts.append(box("GearTailCrown", (0.0, ny + 0.01, -1.94), (0.28, 0.09, 0.05),
                        exterior, mats["metal_strut"]))
    for fx in (-0.135, 0.135):
        t_struts.append(cylinder_between(f"GearTailFork_{fx:+.2f}", (fx, ny + 0.01, -1.94),
                                         (fx, ny, t_axle), 0.024, exterior, mats["metal_strut"], vertices=8))
    t_struts.append(cylinder_between("GearTailBrace", (0.0, ny + 0.44, t_top + 0.02),
                                     (0.0, ny + 0.08, -1.70), 0.028, exterior, mats["metal_strut"], vertices=8))
    t_hubs.append(cylinder("GearTailAxle", (0.0, ny, t_axle), 0.032, 0.30,
                           exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=10))
    t_hubs.append(cylinder("GearTailHub", (0.0, ny, t_axle), t_rad * 0.50, t_wid * 0.96,
                           exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=16))
    t_struts.append(cylinder("GearTailHubCap", (0.0, ny, t_axle), t_rad * 0.24, t_wid * 1.10,
                             exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))
    t_tyre = contoured_tyre("GearTailWheel", (0.0, ny, t_axle), t_rad, t_wid,
                            exterior, mats["tyre"], radial_seg=24, diamond_tread=True)

    parent_keep(maybe_join("GearStrutsTail", t_struts, exterior), tail_node)
    parent_keep(maybe_join("GearChromeTail", t_chrome, exterior), tail_node)
    parent_keep(maybe_join("GearHubsTail", t_hubs, exterior), tail_node)
    parent_keep(t_tyre, tail_node)


# ---------------------------------------------------------------------------
# Bendix Chin, Sperry Dorsal & Ball, Staggered Waist, Radio & Cheyenne Tail
# ---------------------------------------------------------------------------


def build_twin_m2_guns(prefix: str, xs: tuple[float, ...], p0_yz: tuple[float, float],
                       p1_yz: tuple[float, float], exterior, mats):
    """Detailed .50 cal M2 Browning machine guns with breeches, perforated jackets & heavy barrels."""
    p0_ref = Vector((0.0, p0_yz[0], p0_yz[1]))
    p1_ref = Vector((0.0, p1_yz[0], p1_yz[1]))
    p_dir = p1_ref - p0_ref
    length = p_dir.length
    u_dir = p_dir.normalized()
    for idx, gx in enumerate(xs):
        p0 = Vector((gx, p0_yz[0], p0_yz[1]))
        p_breech = p0 - u_dir * 0.14
        p_jkt = p0 + u_dir * (length * 0.44)
        p1 = p0 + u_dir * length
        cylinder_between(f"{prefix}Breech{idx}", tuple(p_breech), tuple(p0 + u_dir * 0.04),
                         0.036, exterior, mats["gun_metal"], vertices=7)
        cylinder_between(f"{prefix}Jacket{idx}", tuple(p0), tuple(p_jkt),
                         0.026, exterior, mats["gun_metal"], vertices=7)
        cylinder_between(f"{prefix}Barrel{idx}", tuple(p_jkt - u_dir * 0.02), tuple(p1),
                         0.016, exterior, mats["gun_metal"], vertices=7)


def build_turrets_and_details(exterior, mats):
    # --- 1. Bendix Chin Turret under forward nose (s = 0.70..1.90, USAF SAC 1949 B-17G: pod bot -2.23, guns -2.04) ---
    cy = _y(1.24)
    _, _, c_bot, _ = fuselage_station_at(cy)
    c_pod_z = -1.89  # fixed SAC 1949 / gunners.json datum (independent of sleeker raised nose chin)
    chin_rings = [
        superellipse_ring(0.0, _y(st_c), zc_c, rx_c, rz_c, 2.4, 2.8, 22)
        for st_c, zc_c, rx_c, rz_c in (
            (0.70, c_pod_z - 0.02, 0.24, 0.16),
            (0.92, c_pod_z - 0.09, 0.40, 0.23),
            (1.24, c_pod_z - 0.10, 0.44, 0.24),
            (1.56, c_pod_z - 0.07, 0.36, 0.20),
            (1.90, c_pod_z + 0.04, 0.16, 0.09),
        )
    ]
    chin = loft("ChinTurret", chin_rings, exterior, mats["airframe"],
                cap_start=True, cap_end=True, split_angle_deg=48.0)
    set_part_tag(chin, 6)
    # Cast gunmetal collar ring extending cleanly up into the raised nose chin (zero gap), gun slots & twin .50 cal M2s
    collar_top = c_bot + 0.06
    collar_bot = c_pod_z - 0.04
    cylinder("ChinTurretCollar", (0.0, cy, 0.5 * (collar_top + collar_bot)), 0.41, collar_top - collar_bot,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=22)
    for sx in (-0.14, 0.14):
        box(f"ChinGunSlot_{sx:+.2f}", (sx, _y(0.82), c_pod_z - 0.14), (0.080, 0.12, 0.12),
            exterior, mats["exhaust_bore"])
    build_twin_m2_guns("Chin", (-0.14, 0.14), (_y(0.94), c_pod_z - 0.14), (_y(0.14), c_pod_z - 0.16), exterior, mats)

    # --- 2. Sperry Upper Dorsal Turret (blueprint station s = 5.55, top at +1.04 m!) ---
    dy = _y(DORSAL_TURRET_S)
    _, d_top, _, _ = fuselage_station_at(dy)
    d_base_z = d_top - 0.04
    d_h = 0.48
    dorsal_rings = [
        [(0.52 * w * math.cos(a), dy + 0.54 * w * math.sin(a), d_base_z + h * d_h)
         for a in (i * math.tau / 26 for i in range(26))]
        for h, w in ((0.00, 1.00), (0.30, 0.99), (0.64, 0.91), (0.87, 0.70), (1.00, 0.28))
    ]
    loft("DorsalTurret", dorsal_rings, exterior, mats["glass"],
         cap_start=False, cap_end=True, split_angle_deg=50.0)
    clean_tube("DorsalTurretSill", dorsal_rings[0] + dorsal_rings[0][:1], 0.022, exterior, mats["frame"], sides=6)
    clean_tube("DorsalTurretMidRing", dorsal_rings[2] + dorsal_rings[2][:1], 0.013, exterior, mats["frame"], sides=6)
    for idx in (0, 6, 13, 19):
        clean_tube(f"DorsalTurretBow{idx}", [ring[idx] for ring in dorsal_rings], 0.013, exterior, mats["frame"], sides=6)
    cylinder("DorsalTurretCollar", (0.0, dy, d_base_z + 0.03), 0.54, 0.09,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=24)
    box("DorsalTurretCradle", (0.0, dy, d_base_z + 0.16), (0.46, 0.28, 0.22),
        exterior, mats["cockpit_dark"])
    cylinder("DorsalGunnerHead", (0.0, dy + 0.06, d_base_z + 0.32), 0.078, 0.12,
             exterior, mats["leather"], axis=(0, 0, 1), vertices=10)
    build_twin_m2_guns("Dorsal", (-0.15, 0.15), (dy - 0.18, d_base_z + 0.26), (dy - 1.05, d_base_z + 0.24), exterior, mats)

    # --- 3. Sperry A-2 Ventral Ball Turret (s = 11.25, full 44-in r=0.52 m sphere hanging 0.60 m below belly!) ---
    by = _y(BALL_TURRET_S)
    _, _, b_bot, _ = fuselage_station_at(by)
    bz = b_bot - 0.10  # center at -2.05 m -> bottom at -2.57 m (0.62 m clear drop below belly!)
    ball_r = 0.52
    ball_rings = [
        [
            (
                ball_r * math.cos(v) * math.cos(i * math.tau / 24),
                by + ball_r * math.cos(v) * math.sin(i * math.tau / 24),
                bz + ball_r * math.sin(v),
            )
            for i in range(24)
        ]
        for v in [math.pi * (k / 12 - 0.5) * 0.99 for k in range(13)]
    ]
    loft("BallTurret", ball_rings, exterior, mats["metal_hub"], split_angle_deg=44.0)
    for k in (3, 6, 9):
        clean_tube(f"BallTurretFrame{k}", ball_rings[k] + ball_rings[k][:1], 0.015, exterior, mats["frame"], sides=6)
    cylinder("BallTurretCollar", (0.0, by, b_bot + 0.01), 0.56, 0.09,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=24)
    cylinder("BallTurretGlass", (0.0, by - 0.22, bz - 0.36), 0.17, 0.04,
             exterior, mats["glass_clear"], axis=(0, 1, 0), vertices=14)
    for sx in (-1.0, 1.0):
        cylinder(f"BallTurretTrunnion_{sx:+.0f}", (sx * 0.51, by, bz), 0.085, 0.06,
                 exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12)
    build_twin_m2_guns("Ball", (-0.12, 0.12), (by - 0.18, bz - 0.18), (by - 0.98, bz - 0.22), exterior, mats)

    # --- 4. Radio Room Top Glazing & Wind Deflector Hatch (s = 9.95, forward of ball turret!) ---
    ry = _y(RADIO_HATCH_S)
    _, r_top, _, _ = fuselage_station_at(ry)
    r_verts = [
        (-0.30, ry - 0.05, r_top + 0.24),
        (0.30, ry - 0.05, r_top + 0.24),
        (0.28, ry + 0.92, r_top - 0.01),
        (-0.28, ry + 0.92, r_top - 0.01),
        (-0.30, ry - 0.05, r_top - 0.03),
        (0.30, ry - 0.05, r_top - 0.03),
    ]
    mesh_object("RadioRoomGlazing", r_verts, [(0, 1, 2, 3)], exterior, mats["glass"], smooth=False)
    mesh_object("RadioRoomSides", r_verts, [(0, 3, 4), (1, 5, 2), (0, 4, 5, 1)],
                exterior, mats["cockpit_dark"], smooth=False)
    clean_tube("RadioRoomFrame", [r_verts[0], r_verts[1], r_verts[2], r_verts[3], r_verts[0]],
               0.015, exterior, mats["frame"], sides=6)
    cylinder_between("RadioGun", (0.0, ry + 0.12, r_top + 0.14), (0.0, ry - 0.68, r_top + 0.20),
                     0.018, exterior, mats["gun_metal"], vertices=7)

    # --- 5. Staggered Enclosed Waist Gun Windows + .50 cal M2 Brownings (B-17G-30-BO!) ---
    for sign, side, ws in ((-1.0, "L", WAIST_PORT_S), (1.0, "R", WAIST_STBD_S)):
        def _waist_pt(u, v, ws=ws, sign=sign, off=0.012):
            s_p = ws - 0.36 + 0.72 * u
            y_p = _y(s_p)
            _, _, _, mid_w = fuselage_station_at(y_p)
            z_p = mid_w - 0.10 + 0.44 * v
            return (fuselage_side_x(y_p, z_p, sign, offset=off), y_p, z_p)

        patch(f"WaistWinBack{side}", lambda u, v, f=_waist_pt: f(u, v, off=0.005),
              exterior, mats, pane="cockpit_dark", div=2, frame_r=0.0)
        patch(f"WaistWin{side}", lambda u, v, f=_waist_pt: f(u, v, off=0.013),
              exterior, mats, pane="glass", div=2, frame_r=0.015)
        # K-6 gun mount + protruding .50 cal M2 Browning
        wy = _y(ws)
        _, _, _, w_mid = fuselage_station_at(wy)
        wx = fuselage_side_x(wy, w_mid + 0.08, sign, offset=0.01)
        cylinder_between(f"WaistGun{side}", (wx - sign * 0.08, wy + 0.06, w_mid + 0.10),
                         (wx + sign * 0.34, wy - 0.56, w_mid + 0.05), 0.019,
                         exterior, mats["gun_metal"], vertices=8)

    # --- 6. Cheyenne Twin-.50 Tail Turret (s = FUSELAGE_END_S..TAIL_TURRET_END_S, raised inline with tailcone!) ---
    inset_bulkhead("TailTurretBulkhead", FUSELAGE_END_S - 0.08, -1.10, 0.08, 0.045, exterior, mats["cockpit_dark"])
    tail_rings = [
        ellipse_y(0.0, _y(st_t), zc_t, rx_t, rz_t, n=24)
        for st_t, zc_t, rx_t, rz_t in (
            (FUSELAGE_END_S - 0.02, -0.50, 0.50, 0.62),
            (22.05, -0.49, 0.47, 0.60),
            (22.32, -0.49, 0.39, 0.50),
            (22.54, -0.50, 0.25, 0.34),
            (22.68, -0.52, 0.10, 0.16),
        )
    ]
    loft("TailTurret", tail_rings, exterior, mats["glass"],
         cap_start=False, cap_end=True, split_angle_deg=50.0)
    clean_tube("TailTurretCollar", tail_rings[0] + tail_rings[0][:1], 0.020, exterior, mats["frame"], sides=6)
    clean_tube("TailTurretMidHoop", tail_rings[2] + tail_rings[2][:1], 0.014, exterior, mats["frame"], sides=6)
    for idx in (0, 6, 12, 18):
        clean_tube(f"TailTurretBow{idx}", [ring[idx] for ring in tail_rings], 0.013, exterior, mats["frame"], sides=6)
    box("TailTurretCradle", (0.0, _y(22.10), -0.60), (0.36, 0.34, 0.38), exterior, mats["cockpit_dark"])
    cylinder("TailGunnerHead", (0.0, _y(22.04), -0.14), 0.082, 0.15,
             exterior, mats["leather"], axis=(0, 0, 1), vertices=10)
    # Twin .50 cal Cheyenne tail Brownings inline at z = -0.46 m (stay inside TAIL_TURRET_END_S = 22.74!)
    build_twin_m2_guns("Tail", (-0.11, 0.11), (_y(22.15), -0.46), (_y(TAIL_TURRET_END_S), -0.48), exterior, mats)

    # --- 7. Navigator's Blown Perspex Astrodome (forward nose roof ahead of windscreen!) ---
    ay = _y(ASTRODOME_S)
    _, a_top, _, _ = fuselage_station_at(ay)
    astro_rings = [
        [(0.21 * w * math.cos(a), ay + 0.25 * w * math.sin(a), a_top - 0.02 + h * 0.16)
         for a in (i * math.tau / 20 for i in range(20))]
        for h, w in ((0.0, 1.0), (0.35, 0.96), (0.72, 0.80), (1.0, 0.25))
    ]
    loft("Astrodome", astro_rings, exterior, mats["glass"], split_angle_deg=52.0)
    clean_tube("AstrodomeSill", astro_rings[0] + astro_rings[0][:1], 0.015, exterior, mats["frame"], sides=6)
    cylinder("AstrodomeInner", (0.0, ay, a_top), 0.16, 0.03,
             exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=14)

    # --- 8. DF Loop Teardrop Fairing, Dorsal HF Aerial Mast & Tensioned Antenna Wires ---
    df_y = _y(6.95)
    _, df_top, _, _ = fuselage_station_at(df_y)
    cylinder("DFLoopBase", (0.0, df_y, df_top + 0.02), 0.048, 0.09, exterior, mats["metal_strut"], vertices=10)
    loft(
        "DFLoopFairing",
        [
            ellipse_y(0.0, _y(s_d), df_top + 0.10, r, r * 0.56, 14)
            for s_d, r in ((6.70, 0.015), (6.88, 0.125), (7.06, 0.135), (7.28, 0.018))
        ],
        exterior, mats["metal_hub"], split_angle_deg=44.0,
    )

    # Dorsal HF antenna mast behind cockpit, offset starboard (+0.26 m) to clear Sperry dorsal K-4 sight at az=0°!
    my = _y(4.65)
    mast_x = 0.26
    m_w, m_top, _, m_mid = fuselage_station_at(my)
    m_top_x = m_mid + (m_top - m_mid) * (max(0.0, 1.0 - (abs(mast_x) / max(0.05, m_w)) ** 2.1) ** (1.0 / 2.1))
    mast_top = (mast_x, my - 0.06, m_top + 0.42)
    cylinder_between("AntennaMast", (mast_x, my, m_top_x - 0.03), mast_top,
                     0.015, exterior, mats["metal_strut"], vertices=8)
    fin_anchor = (0.0, _y(20.15), 3.72)
    clean_tube("AntennaWireMain", [mast_top, (0.20, _y(12.2), 2.30), fin_anchor],
               0.0045, exterior, mats["dark"], sides=5)
    # Lead-in wire down to radio room roof (offset starboard to clear aft radio gunner sightline)
    _, rad_top, _, _ = fuselage_station_at(_y(9.4))
    clean_tube("AntennaLeadIn", [(0.20, _y(9.3), 1.82), (0.16, _y(9.4), rad_top)],
               0.004, exterior, mats["dark"], sides=5)

    # --- 9. Twin Nose Pitot Tubes & Wingtip / Tail Navigation Lights ---
    py = _y(2.15)
    _, _, _, pmid = fuselage_station_at(py)
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        px = fuselage_side_x(py, pmid - 0.25, sign, offset=0.0)
        cylinder_between(f"PitotStrut{side}", (px, py, pmid - 0.25), (px + sign * 0.16, py, pmid - 0.26),
                         0.010, exterior, mats["metal_hub"], vertices=6)
        cylinder_between(f"PitotTube{side}", (px + sign * 0.16, py + 0.02, pmid - 0.26),
                         (px + sign * 0.16, py + 0.34, pmid - 0.26), 0.008, exterior, mats["chrome"], vertices=6)

    # Wingtip navigation lights & white tail navigation light
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * (SPAN_HALF - 0.10)
        tle_s, _ = _wing_edges_s(tx)
        tz = wing_z(tx)
        cylinder(f"NavLight{side}", (tx, _y(tle_s) - 0.16, tz), 0.020, 0.048,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    cylinder("TailLight", (0.0, _y(22.66), -0.44), 0.018, 0.030,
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
        print(f"[b17g] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        # Offset +20.0 m keeps all coordinates strictly positive across the 31.62 m span!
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
# Materials & Single-Material Consolidation (Preserving LOD1/LOD2 Fidelity!)
# ---------------------------------------------------------------------------


def create_materials(texture_dir: Path, fast: bool) -> dict[str, bpy.types.Material]:
    paint_path = str(texture_dir / "b17g_paint_albedo.png")
    normal_path = str(texture_dir / "b17g_camo_normal.png")
    orm_path = str(texture_dir / "b17g_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.33, 0.32, 0.20, 1.0]),
            (normal_path, [0.5, 0.5, 1.0, 1.0]),
            (orm_path, [1.0, 0.68, 0.04, 1.0]),
        ):
            if not os.path.exists(path):
                img = bpy.data.images.new(os.path.basename(path), 8, 8)
                img.pixels = rgba * 64
                img.filepath_raw = path
                img.file_format = "PNG"
                img.save()

    skin_mat = (
        material("airframe", (0.33, 0.32, 0.20), roughness=0.66, metallic=0.04)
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
                node.inputs["Strength"].default_value = 0.85

    return {
        "airframe": skin_mat,
        "metal_strut": material("metal_strut", (0.28, 0.30, 0.31), roughness=0.46, metallic=0.64),
        "metal_hub": material("metal_hub", (0.56, 0.58, 0.60), roughness=0.28, metallic=0.84, double_sided=True),
        "chrome": material("chrome", (0.84, 0.86, 0.88), roughness=0.10, metallic=0.96),
        "engine_grey": material("engine_grey", (0.24, 0.26, 0.28), roughness=0.52, metallic=0.32),
        "engine_iron": material("engine_iron", (0.068, 0.070, 0.072), roughness=0.56, metallic=0.72),
        "hot_steel": material("hot_steel", (0.14, 0.10, 0.082), roughness=0.48, metallic=0.78),
        "exhaust": material("exhaust", (0.092, 0.064, 0.048), roughness=0.68, metallic=0.46),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.056, 0.060, 0.066), roughness=0.36, metallic=0.84),
        "prop_blade": material("prop_blade", (0.022, 0.023, 0.024), roughness=0.40, metallic=0.18),
        "yellow_tip": material("yellow_tip", (0.82, 0.62, 0.10), roughness=0.44, metallic=0.04),
        "frame": material("frame", (0.095, 0.098, 0.068), roughness=0.58, metallic=0.20),
        "dark": material("dark", (0.024, 0.025, 0.026), roughness=0.76, metallic=0.14),
        "tyre": material("tyre", (0.026, 0.026, 0.028), roughness=0.88, metallic=0.0),
        "wheel_well": material("wheel_well", (0.19, 0.24, 0.075), roughness=0.68, metallic=0.14, double_sided=True),
        "window": material("window", (0.032, 0.054, 0.064), roughness=0.14, metallic=0.14, alpha=0.72, double_sided=True),
        "glass": material("perspex", (0.32, 0.46, 0.50), roughness=0.06, metallic=0.08, alpha=0.26, double_sided=True),
        "glass_clear": material("optical_glass", (0.40, 0.54, 0.58), roughness=0.04, metallic=0.10, alpha=0.20, double_sided=True),
        "interior": material("interior", (0.082, 0.118, 0.056), roughness=0.74, metallic=0.08, double_sided=True),
        "cockpit_dark": material("cockpit_dark", (0.016, 0.017, 0.018), roughness=0.82, metallic=0.06, double_sided=True),
        "leather": material("leather", (0.105, 0.048, 0.025), roughness=0.62, metallic=0.02),
        "pilot_jacket": material("pilot_jacket", (0.115, 0.058, 0.032), roughness=0.70, metallic=0.0),
        "pilot_mae_west": material("pilot_mae_west", (0.66, 0.48, 0.10), roughness=0.74, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.46, 0.29, 0.20), roughness=0.62, metallic=0.0),
        "port_lens": material("port_lens", (0.48, 0.015, 0.012), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.014, 0.34, 0.10), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.86, 0.85, 0.78), roughness=0.12, metallic=0.10),
    }


def _parent_bake_local(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    """Reparent mesh cleanly into `parent` local space with identity TRS (exact rest world pose)."""
    bpy.context.view_layer.update()
    inv = parent.matrix_world.inverted()
    if child.type == "MESH":
        child.data.transform(inv @ child.matrix_world)
        child.data.update()
    child.parent = parent
    child.matrix_parent_inverse.identity()
    child.rotation_mode = "XYZ"
    child.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
    child.location = (0.0, 0.0, 0.0)
    child.rotation_euler = (0.0, 0.0, 0.0)
    child.scale = (1.0, 1.0, 1.0)


def _join_and_attach_by_mat(
    prefix: str,
    objs: list[bpy.types.Object],
    parent: bpy.types.Object,
    exterior,
) -> None:
    by_mat: dict[str, list[bpy.types.Object]] = {}
    for obj in objs:
        if obj is None or obj.type != "MESH" or not obj.material_slots:
            continue
        mname = obj.material_slots[0].material.name if obj.material_slots[0].material else "mat"
        by_mat.setdefault(mname, []).append(obj)
    for mname, group in by_mat.items():
        # Clear any existing parent while preserving world transform before join
        bpy.context.view_layer.update()
        for o in group:
            if o.parent is not None:
                wm = o.matrix_world.copy()
                o.parent = None
                o.matrix_world = wm
        joined = maybe_join(f"{prefix}_{mname}", group, exterior)
        _parent_bake_local(joined, parent)


def attach_exterior_turret_rigs(exterior) -> None:
    """Wrap exterior domes, dummy heads & guns in Spec 0095 `ExteriorHideCap_<id>` and
    articulated `ExteriorTurretYaw_<id>` -> `ExteriorTurretPitch_<id>` nodes while
    preserving exact rest world transforms, silhouette IoU, and untouched `ExteriorSkin`.
    """
    import fnmatch

    claimed: set[str] = set()

    def grab(*patterns: str) -> list[bpy.types.Object]:
        out = []
        for o in list(collection_objects(exterior)):
            if o.type != "MESH" or o.name in claimed or o.name.startswith(("ExtCap_", "ExtYaw_", "ExtPitch_")):
                continue
            if any(fnmatch.fnmatchcase(o.name, p) for p in patterns):
                claimed.add(o.name)
                out.append(o)
        return out

    def make_rig(
        sid: str,
        pivot_bl: tuple[float, float, float],
        rest_az_deg: float,
        rest_el_deg: float,
        cap_objs: list[bpy.types.Object],
        yaw_objs: list[bpy.types.Object],
        pitch_objs: list[bpy.types.Object],
    ) -> None:
        cap = empty(f"ExteriorHideCap_{sid}", pivot_bl, exterior)
        yaw = empty(f"ExteriorTurretYaw_{sid}", (0.0, 0.0, 0.0), exterior)
        yaw.parent = cap
        yaw.rotation_euler = (0.0, 0.0, -math.radians(rest_az_deg))
        pitch = empty(f"ExteriorTurretPitch_{sid}", (0.0, 0.0, 0.0), exterior)
        pitch.parent = yaw
        pitch.rotation_euler = (math.radians(rest_el_deg), 0.0, 0.0)
        bpy.context.view_layer.update()
        _join_and_attach_by_mat(f"ExtCap_{sid}", cap_objs, cap, exterior)
        _join_and_attach_by_mat(f"ExtYaw_{sid}", yaw_objs, yaw, exterior)
        _join_and_attach_by_mat(f"ExtPitch_{sid}", pitch_objs, pitch, exterior)

    # 1. Glazed bombardier nose cap (hidden when player sits inside hero bombardier station)
    bomb_cap = empty("ExteriorHideCap_bombardier", (0.0, 5.55, -0.84), exterior)
    _join_and_attach_by_mat(
        "ExtCap_bombardier",
        grab("NoseRearBulkhead", "BombardierFloor", "BombardierMat", "Norden*", "NoseConsole*",
             "NoseGlazing", "NoseCollarAft", "NoseFrameMid", "NoseRib*", "OpticalPanel*"),
        bomb_cap, exterior,
    )

    # 2. All 9 articulated defensive mounts (aligned with reshaped fuselage & gunners.json pivots)
    make_rig("chin", (0.0, _y(0.98), -2.05), 0.0, -1.4,
             [], grab("ChinTurretCollar", "ChinGunSlot_*"), grab("ChinBreech*", "ChinJacket*", "ChinBarrel*"))
    make_rig("cheek_l", (-1.05, _y(1.76), -0.79), -27.5, -2.2,
             grab("CheekWinBackL", "CheekWinL*"), [], grab("CheekGunL"))
    make_rig("cheek_r", (1.05, _y(1.76), -0.79), 27.5, -2.2,
             grab("CheekWinBackR", "CheekWinR*"), [], grab("CheekGunR"))
    make_rig("top", (0.0, _y(DORSAL_TURRET_S), 0.82), 180.0, -1.3,
             grab("DorsalTurretCollar"),
             grab("DorsalTurret", "DorsalTurretSill", "DorsalTurretMidRing", "DorsalTurretBow*",
                  "DorsalTurretCradle", "DorsalGunnerHead"),
             grab("DorsalBreech*", "DorsalJacket*", "DorsalBarrel*"))
    make_rig("ball", (0.0, _y(BALL_TURRET_S), -2.05), 180.0, -2.9,
             grab("BallTurretCollar"), grab("BallTurretTrunnion_*"),
             grab("BallTurret", "BallTurretFrame*", "BallTurretGlass", "BallBreech*", "BallJacket*", "BallBarrel*"))
    make_rig("radio", (0.0, _y(RADIO_HATCH_S), 0.56), 180.0, 4.3,
             grab("RadioRoomGlazing", "RadioRoomSides", "RadioRoomFrame"), [], grab("RadioGun"))
    make_rig("waist_l", (-1.06, _y(WAIST_PORT_S), -0.66), -145.9, -3.8,
             grab("WaistWinBackL", "WaistWinL*"), [], grab("WaistGunL"))
    make_rig("waist_r", (1.03, _y(WAIST_STBD_S), -0.64), 145.9, -3.8,
             grab("WaistWinBackR", "WaistWinR*"), [], grab("WaistGunR"))
    make_rig("tail", (0.0, _y(22.02), -0.47), 180.0, -1.9,
             grab("TailTurretBulkhead", "TailTurretCollar", "TailLight"),
             grab("TailTurret", "TailTurretMidHoop", "TailTurretBow*", "TailTurretCradle", "TailGunnerHead"),
             grab("TailBreech*", "TailJacket*", "TailBarrel*"))


def _extract_skin_cutout(
    skin_obj: bpy.types.Object,
    hide_cap: bpy.types.Object | None,
    patch_name: str,
    planes: list[tuple[tuple[float, float, float], tuple[float, float, float]]],
    margin_box: tuple[float, float, float, float, float, float],
    select_fn,
    collection,
) -> int:
    """Bisect `skin_obj` locally along `planes` (preserving & interpolating 4K UVs) and
    move faces matching `select_fn(centroid)` into `patch_name` parented under `hide_cap`.
    """
    from mathutils import Matrix

    x0, x1, y0, y1, z0, z1 = margin_box
    mw_skin = skin_obj.matrix_world.copy()
    bm = bmesh.new()
    bm.from_mesh(skin_obj.data)
    bm.faces.ensure_lookup_table()

    for p_co, p_no in planes:
        loc_faces = [
            f for f in bm.faces
            if any(
                x0 <= v.co.x <= x1 and y0 <= v.co.y <= y1 and z0 <= v.co.z <= z1
                for v in f.verts
            )
        ]
        if not loc_faces:
            continue
        loc_edges = list({e for f in loc_faces for e in f.edges})
        loc_verts = list({v for f in loc_faces for v in f.verts})
        bmesh.ops.bisect_plane(
            bm,
            geom=loc_faces + loc_edges + loc_verts,
            dist=1e-4,
            plane_co=Vector(p_co),
            plane_no=Vector(p_no),
            use_snap_center=False,
            clear_outer=False,
            clear_inner=False,
        )

    # Triangulate any newly created n-gons in the local cutout band so glTF shading stays crisp.
    bm.faces.ensure_lookup_table()
    loc_ngons = [
        f for f in bm.faces
        if len(f.verts) > 4
        and any(x0 <= v.co.x <= x1 and y0 <= v.co.y <= y1 and z0 <= v.co.z <= z1 for v in f.verts)
    ]
    if loc_ngons:
        bmesh.ops.triangulate(bm, faces=loc_ngons)

    bm.faces.ensure_lookup_table()
    cut_faces = [f for f in bm.faces if select_fn(f.calc_center_median())]
    if not cut_faces:
        bm.free()
        return 0

    if hide_cap is not None:
        bpy.context.view_layer.update()
        inv_cap = hide_cap.matrix_world.inverted()
        src_uv = bm.loops.layers.uv.active
        bm_out = bmesh.new()
        dst_uv = bm_out.loops.layers.uv.new(src_uv.name if src_uv else "UVMap")
        vmap: dict[int, bmesh.types.BMVert] = {}
        for f in cut_faces:
            nverts = []
            for v in f.verts:
                nv = vmap.get(v.index)
                if nv is None:
                    nv = bm_out.verts.new(inv_cap @ (mw_skin @ v.co))
                    vmap[v.index] = nv
                nverts.append(nv)
            try:
                nf = bm_out.faces.new(nverts)
            except ValueError:
                continue
            nf.smooth = f.smooth
            nf.material_index = f.material_index
            if src_uv is not None:
                for sl, dl in zip(f.loops, nf.loops):
                    dl[dst_uv].uv = sl[src_uv].uv.copy()
        bm_out.normal_update()
        mesh = bpy.data.meshes.new(patch_name)
        bm_out.to_mesh(mesh)
        bm_out.free()
        for m in skin_obj.data.materials:
            mesh.materials.append(m)
        mesh.update()
        patch_obj = bpy.data.objects.new(patch_name, mesh)
        collection.objects.link(patch_obj)
        patch_obj.parent = hide_cap
        patch_obj.matrix_parent_inverse = Matrix.Identity(4)
        patch_obj.location = (0.0, 0.0, 0.0)

    bmesh.ops.delete(bm, geom=cut_faces, context="FACES")
    bm.normal_update()
    bm.to_mesh(skin_obj.data)
    skin_obj.data.update()
    bm.free()
    return len(cut_faces)


def carve_station_cutouts(exterior) -> None:
    """Carve exact waist, cheek, and belly ball-turret openings in `ExteriorSkin` AFTER
    4K UVs are assigned, moving each carved skin patch into its `ExteriorHideCap_<id>` so
    external views keep 0 mm silhouette delta & pixel-identical 4K camo while first-person
    gunners look cleanly through real open fuselage apertures!
    """
    skin = bpy.data.objects.get("ExteriorSkin")
    if skin is None or skin.type != "MESH":
        return

    wy_l = _y(WAIST_PORT_S)
    wy_r = _y(WAIST_STBD_S)
    by_b = _y(BALL_TURRET_S)
    specs = (
        (
            "waist_l", "ExtCap_waist_l_skin",
            [((0.0, wy_l - 0.38, 0.0), (0.0, 1.0, 0.0)), ((0.0, wy_l + 0.38, 0.0), (0.0, 1.0, 0.0)),
             ((0.0, 0.0, -0.86), (0.0, 0.0, 1.0)), ((0.0, 0.0, -0.32), (0.0, 0.0, 1.0))],
            (-1.35, -0.40, wy_l - 0.80, wy_l + 0.80, -1.25, 0.05),
            lambda c, y0=wy_l - 0.38, y1=wy_l + 0.38: c.x < -0.50 and y0 <= c.y <= y1 and -0.86 <= c.z <= -0.32,
        ),
        (
            "waist_r", "ExtCap_waist_r_skin",
            [((0.0, wy_r - 0.38, 0.0), (0.0, 1.0, 0.0)), ((0.0, wy_r + 0.38, 0.0), (0.0, 1.0, 0.0)),
             ((0.0, 0.0, -0.84), (0.0, 0.0, 1.0)), ((0.0, 0.0, -0.30), (0.0, 0.0, 1.0))],
            (0.40, 1.35, wy_r - 0.80, wy_r + 0.80, -1.25, 0.05),
            lambda c, y0=wy_r - 0.38, y1=wy_r + 0.38: c.x > 0.50 and y0 <= c.y <= y1 and -0.84 <= c.z <= -0.30,
        ),
        (
            "cheek_l", "ExtCap_cheek_l_skin",
            [((0.0, _y(2.08), 0.0), (0.0, 1.0, 0.0)), ((0.0, _y(1.44), 0.0), (0.0, 1.0, 0.0)),
             ((0.0, 0.0, -1.04), (0.0, 0.0, 1.0)), ((0.0, 0.0, -0.52), (0.0, 0.0, 1.0))],
            (-1.35, -0.45, _y(2.45), _y(1.05), -1.40, -0.15),
            lambda c: c.x < -0.50 and _y(2.08) <= c.y <= _y(1.44) and -1.04 <= c.z <= -0.52,
        ),
        (
            "cheek_r", "ExtCap_cheek_r_skin",
            [((0.0, _y(2.08), 0.0), (0.0, 1.0, 0.0)), ((0.0, _y(1.44), 0.0), (0.0, 1.0, 0.0)),
             ((0.0, 0.0, -1.04), (0.0, 0.0, 1.0)), ((0.0, 0.0, -0.52), (0.0, 0.0, 1.0))],
            (0.45, 1.35, _y(2.45), _y(1.05), -1.40, -0.15),
            lambda c: c.x > 0.50 and _y(2.08) <= c.y <= _y(1.44) and -1.04 <= c.z <= -0.52,
        ),
        (
            "ball", "ExtCap_ball_skin",
            [((-0.65, 0.0, 0.0), (1.0, 0.0, 0.0)), ((0.65, 0.0, 0.0), (1.0, 0.0, 0.0)),
             ((0.0, by_b - 0.85, 0.0), (0.0, 1.0, 0.0)), ((0.0, by_b + 0.85, 0.0), (0.0, 1.0, 0.0)),
             ((0.0, 0.0, -1.62), (0.0, 0.0, 1.0))],
            (-1.10, 1.10, by_b - 1.30, by_b + 1.30, -2.35, -1.35),
            lambda c, y0=by_b - 0.85, y1=by_b + 0.85: abs(c.x) <= 0.65 and y0 <= c.y <= y1 and c.z <= -1.62,
        ),
    )
    for sid, patch_name, planes, mbox, pred in specs:
        cap = bpy.data.objects.get(f"ExteriorHideCap_{sid}")
        n = _extract_skin_cutout(skin, cap, patch_name, planes, mbox, pred, exterior)
        print(f"[b17g] carved {n} skin faces -> {patch_name} (under ExteriorHideCap_{sid})")


def _blend_skin_loop_count(blend_path: str) -> int | None:
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        tmp = os.path.join(td, "src.blend")
        shutil.copyfile(blend_path, tmp)
        with bpy.data.libraries.load(tmp, link=False) as (data_from, data_to):
            if "ExteriorSkin" in data_from.objects:
                data_to.objects = ["ExteriorSkin"]
        if not data_to.objects or data_to.objects[0] is None:
            return None
        src = data_to.objects[0]
        try:
            return len(src.data.loops) if src.type == "MESH" else None
        finally:
            mesh = src.data
            bpy.data.objects.remove(src, do_unlink=True)
            if mesh is not None and mesh.users == 0:
                bpy.data.meshes.remove(mesh)


def _copy_uvs_from_blend(painted: list[bpy.types.Object], blend_path: str) -> None:
    """Copy shipped 4K `UVMap` loop coordinates verbatim from existing `.blend`."""
    import tempfile
    want = {obj.name: obj for obj in painted}
    with tempfile.TemporaryDirectory() as td:
        tmp = os.path.join(td, "src.blend")
        shutil.copyfile(blend_path, tmp)
        with bpy.data.libraries.load(tmp, link=False) as (data_from, data_to):
            orig_names = [n for n in data_from.objects if n in want]
            data_to.objects = list(orig_names)
        pairs = [(nm, o) for nm, o in zip(orig_names, data_to.objects) if o is not None]
        try:
            copied = 0
            for orig_name, src in pairs:
                dst = want.get(orig_name)
                if dst is None or src.type != "MESH" or not src.data.uv_layers:
                    continue
                if len(src.data.loops) != len(dst.data.loops):
                    raise RuntimeError(
                        f"UV preserve mismatch on {dst.name}: blend loops={len(src.data.loops)} != current={len(dst.data.loops)}"
                    )
                src_uv = src.data.uv_layers[0].data
                dst_layer = dst.data.uv_layers.get("UVMap") or dst.data.uv_layers.new(name="UVMap")
                buf = [0.0] * (len(src.data.loops) * 2)
                src_uv.foreach_get("uv", buf)
                dst_layer.data.foreach_set("uv", buf)
                copied += 1
            if copied != len(want):
                raise RuntimeError(f"Copied UVs for {copied}/{len(want)} painted objects from {blend_path}")
        finally:
            for _, src in pairs:
                mesh = src.data
                bpy.data.objects.remove(src, do_unlink=True)
                if mesh is not None and mesh.users == 0:
                    bpy.data.meshes.remove(mesh)


def consolidate(exterior, mats):
    """Join static non-animated meshes cleanly per material so every mesh keeps 1 material
    slot (preserving exact LOD1/LOD2 material lookup in AircraftVisual.cs!).
    """
    objects = collection_objects(exterior)
    protected = {
        part
        for obj in objects
        if obj.name.startswith((
            "Propeller", "Gear", "FlapL", "FlapR", "Aileron", "Rudder", "Elevator",
            "ExteriorHideCap_", "ExteriorTurretYaw_", "ExteriorTurretPitch_",
        ))
        for part in descendants(obj)
    }

    groups = [
        ("ExteriorSkin", mats["airframe"]),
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
        ("ExteriorExhaust", mats["exhaust"]),
        ("ExteriorExhaustBore", mats["exhaust_bore"]),
        ("ExteriorGunMetal", mats["gun_metal"]),
        ("ExteriorHardware", mats["dark"]),
        ("ExteriorWheelWell", mats["wheel_well"]),
        ("ExteriorInterior", mats["interior"]),
        ("ExteriorCockpitDark", mats["cockpit_dark"]),
        ("ExteriorLeather", mats["leather"]),
        ("ExteriorPilotJacket", mats["pilot_jacket"]),
        ("ExteriorPilotMaeWest", mats["pilot_mae_west"]),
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
        elif len(parts) > 1:
            join_meshes(group_name, parts, exterior)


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

    build_fuselage_and_canopy(exterior, mats)
    build_surfaces(exterior, mats)
    build_engines(exterior, mats)
    build_gear(exterior, mats)
    build_turrets_and_details(exterior, mats)
    attach_exterior_turret_rigs(exterior)
    empty("DamageSmokeAnchor", (0.0, _y(4.8), 0.9), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    consolidate(exterior, mats)
    objects = collection_objects(exterior)
    painted = textured_objects(objects, "airframe")
    preserve_skin = os.getenv("PRESERVE_SKIN") == "1"
    blend_path = str(source_dir / f"{ID}.blend")

    if not fast and preserve_skin and os.path.exists(blend_path):
        skin_obj = bpy.data.objects.get("ExteriorSkin")
        blend_loops = _blend_skin_loop_count(blend_path)
        if skin_obj is not None and blend_loops == len(skin_obj.data.loops):
            _copy_uvs_from_blend(painted, blend_path)
            carve_station_cutouts(exterior)
        else:
            carve_station_cutouts(exterior)
            objects = collection_objects(exterior)
            painted = textured_objects(objects, "airframe")
            _copy_uvs_from_blend(painted, blend_path)
        objects = collection_objects(exterior)
        painted = textured_objects(objects, "airframe")
        others = [obj for obj in objects if obj.type == "MESH" and obj not in painted]
        assign_fast_uvs(others)
        ao_path = str(textures / "b17g_camo_ao.png")
        if os.path.exists(ao_path):
            attach_occlusion(mats["airframe"], ao_path)
        for img in list(bpy.data.images):
            if img.name.endswith(".png"):
                img.name = img.name[:-4]
            if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
                try:
                    img.unpack(method="REMOVE")
                except RuntimeError:
                    pass
                img.reload()
                img.pack()
    elif not fast:
        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in objects if obj.type == "MESH" and obj not in painted]
        assign_fast_uvs(others)

        ao_path = str(textures / "b17g_camo_ao.png")
        cache_dir = os.path.expanduser("~/.cache/iron-skies/b17g-exterior-pbr/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)

        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_b17g_skin.py"),
                cache_dir,
                str(textures),
            ],
            check=True,
        )

        carve_station_cutouts(exterior)
        objects = collection_objects(exterior)
        if os.path.exists(ao_path):
            attach_occlusion(mats["airframe"], ao_path)
        for img in list(bpy.data.images):
            if img.name.endswith(".png"):
                img.name = img.name[:-4]
            if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
                try:
                    img.unpack(method="REMOVE")
                except RuntimeError:
                    pass
                img.reload()
                img.pack()
    else:
        carve_station_cutouts(exterior)
        objects = collection_objects(exterior)
        assign_fast_uvs([obj for obj in objects if obj.type == "MESH"])

    for obj in objects:
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["display_name"] = "Boeing B-17G Flying Fortress"
    bpy.context.scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    bpy.context.scene["model_variant"] = (
        "B-17G-30-BO 42-31909 'Nine-O-Nine' (OR-R, 323rd BS / 91st BG, June 1944, Protected ADR-0015)"
    )
    from fix_flap_protrusions import repair_scene as repair_flap_protrusions  # noqa: E402
    repair_flap_protrusions(ID)
    bpy.context.preferences.filepaths.save_version = 0
    if os.getenv("NO_SAVE_BLEND") != "1":
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        print(f"Wrote {blend_path}")
    glb_path = str(model / f"{ID}_lod0.glb")
    export_glb(glb_path, objects)

    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris:,} tris)")

    if os.getenv("EXPORT_LODS") == "1":
        for level, ratio in ((1, 0.45), (2, 0.16)):
            for obj in objects:
                if obj.type == "MESH":
                    mod = obj.modifiers.get("LodDecimate") or obj.modifiers.new("LodDecimate", "DECIMATE")
                    mod.ratio = ratio
                    mod.use_collapse_triangulate = True
            lod_out = str(model / f"{ID}_lod{level}.glb")
            export_glb(lod_out, [o for o in objects if o.type in ("MESH", "EMPTY")], materials="NONE")
            print(f"Wrote {lod_out} ({ratio:.0%} decimate)")


if __name__ == "__main__":
    main()
