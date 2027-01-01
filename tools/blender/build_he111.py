"""Build the Heinkel He 111 H-16 (4K PBR exterior, Protected ADR-0015).

Twin Junkers Jumo 211F-2 medium bomber:
- Iconic stepless multi-framed glazed "Bugkanzel" nose with real fuselage
  cutaways, offset port MG FF / MG 131 spherical Kugellafette nose mount,
  and visible RLM 66 internal flight-deck (floor, pilot/bombardier seats,
  twin control column, overhead Geraetebrett bezel, Lotfe 7 bombsight)
- Twin Junkers Jumo 211F-2 inverted-V12 inline nacelles with under-chin coolant
  radiator baths (rolled lips, honeycomb cores, splitters & exit shutters),
  port supercharger air intakes, and shrouded 12-stack night flame-damping
  exhaust manifolds along both cowling flanks
- Twin 3-blade broad-chord VDM 11-120 propellers with RLM 70 spinners,
  brushed backplates, machined root pitch cuffs & twisted airfoil blades
- Raised dorsal DL 131 sliding-hood MG 131 cupola, ventral Bola MG 81Z gondola
  with fore/aft framed glazing, waist gun windows, articulated twin-oleo main
  undercarriage & tailwheel seated at exact aircraft.json ground contacts
- Cleanly separated elliptical wing/tail control surfaces, DF loop fairing,
  antenna mast & tensioned HF wire, wing pitot & wingtip/tail nav lights

Shape source: US War Department FM 30-30 / Navy BUAER 3 recognition card,
April 1943, p. 124 (public domain).
Airframe identity: Heinkel He 111 H-16, A1+AF, KG 53 "Legion Condor", France,
mid-1944 Night Scheme (RLM 70/71 splinter + RLM 65 Wellenmuster over RLM 22
Schwarz; zero swastikas per repository rule).
100% original geometry & procedural 4K PBR textures via `build_he111_skin.py`.

Blender frame: +Y nose, +Z up, +X starboard, metres, origin at sim CoG.
Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_he111.py
Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_he111.py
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
from skin_closure import close_skin  # noqa: E402
from aircraft_paint import atlas_unwrap, bake_atlas_ao, textured_objects  # noqa: E402

# ---------------------------------------------------------------------------
# Dimensions and frame (metres, Blender +Y nose, +Z up, origin at sim CoG)
# ---------------------------------------------------------------------------

ID = "he111-h16"
SPAN = 22.60
SPAN_HALF = SPAN / 2.0
LENGTH = 16.40

# CoG at 30% MAC (s = 3.56 + 0.30 * 4.15 = 4.805 m).
# Main gear contact: s = 3.90 (y = +0.905 m), x = +/-2.80 m, z = -2.88 m.
# Tail gear contact: s = 14.60 (y = -9.795 m), x = 0.00 m, z = -1.38 m.
MAC_LE_S = 3.56
MAC_M = 4.15
COG_PERCENT_MAC = 0.30
COG_S = MAC_LE_S + COG_PERCENT_MAC * MAC_M  # 4.805 m
NOSE_Y = COG_S


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip (s=0 -> y=+4.805)."""
    return NOSE_Y - s


# Key longitudinal stations (metres aft of nose tip) calibrated to published 16.40 m length
# (nose glass tip s = 0.32 -> tail cone tip s = 16.72 => 16.40 m exact airframe length)
NOSE_DOME_START_S = 0.20
NOSE_GLASS_END_S = 2.04
CANOPY_REAR_S = 4.12
DORSAL_GUN_S = (4.68, 6.28)
GONDOLA_S = (4.65, 9.25)
FIN_LE_S = 13.64
RUDDER_HINGE_S = 15.08
FUSELAGE_END_S = 16.72

# Smooth monotone fuselage curves (Spec 0138: true slim 1.64 m max width ovoid He 111 H hull,
# unchanged cockpit roof s=0.32..4.12 preserving PILOT_EYE & SetHe111Cutaways, tail extended +0.34 m)
FUSELAGE_TOP = Curve(
    [],
    windows=[],
    anchors=[
        (_y(0.32), -0.24),
        (_y(0.42), 0.10),
        (_y(0.65), 0.33),
        (_y(1.00), 0.51),
        (_y(1.50), 0.67),
        (_y(2.00), 0.78),
        (_y(2.60), 0.85),
        (_y(3.30), 0.89),
        (_y(4.20), 0.91),
        (_y(5.50), 0.91),
        (_y(6.50), 0.90),
        (_y(7.50), 0.88),
        (_y(8.50), 0.78),
        (_y(9.50), 0.69),
        (_y(10.50), 0.60),
        (_y(11.50), 0.50),
        (_y(12.50), 0.37),
        (_y(13.50), 0.24),
        (_y(14.50), 0.14),
        (_y(15.50), 0.06),
        (_y(16.25), -0.04),
        (_y(FUSELAGE_END_S), -0.09),
    ],
)

FUSELAGE_BOTTOM = Curve(
    [],
    windows=[],
    anchors=[
        (_y(0.32), -0.34),
        (_y(0.45), -0.48),
        (_y(0.68), -0.64),
        (_y(1.05), -0.83),
        (_y(1.55), -1.02),
        (_y(2.15), -1.10),
        (_y(3.00), -1.16),
        (_y(4.00), -1.26),
        (_y(5.00), -1.24),
        (_y(5.85), -1.08),
        (_y(6.40), -1.07),
        (_y(7.00), -1.10),
        (_y(8.00), -1.09),
        (_y(9.00), -1.07),
        (_y(10.00), -1.04),
        (_y(11.00), -1.02),
        (_y(12.00), -0.96),
        (_y(13.00), -0.86),
        (_y(14.00), -0.72),
        (_y(15.00), -0.56),
        (_y(15.90), -0.38),
        (_y(16.40), -0.26),
        (_y(FUSELAGE_END_S), -0.15),
    ],
)

FUSELAGE_HALF_WIDTH = Curve(
    [],
    windows=[],
    anchors=[
        (_y(0.32), 0.06),
        (_y(0.45), 0.30),
        (_y(0.62), 0.44),
        (_y(0.95), 0.56),
        (_y(1.45), 0.67),
        (_y(2.00), 0.74),
        (_y(2.65), 0.78),
        (_y(3.80), 0.81),
        (_y(5.00), 0.82),
        (_y(6.50), 0.81),
        (_y(8.00), 0.79),
        (_y(9.00), 0.73),
        (_y(10.00), 0.66),
        (_y(11.00), 0.59),
        (_y(12.00), 0.53),
        (_y(13.00), 0.46),
        (_y(14.00), 0.39),
        (_y(15.00), 0.29),
        (_y(15.80), 0.19),
        (_y(16.40), 0.10),
        (_y(FUSELAGE_END_S), 0.03),
    ],
)

FUSELAGE_SEGMENTS = 40

# Analytical straight-tapered He 111 H-16 wing planform (Spec 0138):
# - Horizontal center LE (s=2.97) + authentic forward-swept inner Karman root TE (x=1.25..2.84)
# - Dead-straight swept outer LE (x=2.84..10.35: s=2.97..4.58) and tapered outer TE (s=7.80..7.35)
# - C1 smooth elliptical wingtips (x=10.35..11.30), gross wing area ~87.2 m2 (published 87.6 m2)
WING_BREAK_X = 2.84
WING_TIP_START_X = 10.35


def _he111_wing_edges_s(x_abs: float) -> tuple[float, float]:
    le_b, te_b = 2.97, 7.80
    le_t0, te_t0 = 4.58, 7.35
    m_le = (le_t0 - le_b) / (WING_TIP_START_X - WING_BREAK_X)
    m_te = (te_t0 - te_b) / (WING_TIP_START_X - WING_BREAK_X)
    if x_abs <= WING_BREAK_X:
        le = le_b
        if x_abs <= 1.25:
            te = 7.36
        else:
            u = (x_abs - 1.25) / (WING_BREAK_X - 1.25)
            te = 7.36 + (te_b - 7.36) * (u * u * (3.0 - 2.0 * u))
        return le, te
    if x_abs <= WING_TIP_START_X:
        return le_b + m_le * (x_abs - WING_BREAK_X), te_b + m_te * (x_abs - WING_BREAK_X)
    dx = SPAN_HALF - WING_TIP_START_X
    u = min(1.0, (x_abs - WING_TIP_START_X) / dx)
    mid0 = 0.5 * (le_t0 + te_t0)
    h0 = 0.5 * (te_t0 - le_t0)
    m_mid = 0.5 * (m_le + m_te)
    k = 0.5 * (m_te - m_le) * dx
    h = max(0.02, (h0 + k * u) * math.sqrt(max(0.0, 1.0 - u * u)))
    mid = mid0 + m_mid * dx * (u - 0.25 * u * u)
    return mid - h, mid + h


_WING_XS = (
    [0.00, 0.50, 0.85, 1.25, 1.55, 1.85, 2.20, 2.52, WING_BREAK_X]
    + [WING_BREAK_X + (WING_TIP_START_X - WING_BREAK_X) * i / 16.0 for i in range(1, 17)]
    + [WING_TIP_START_X + (SPAN_HALF - WING_TIP_START_X) * math.sin(0.5 * math.pi * i / 12.0) for i in range(1, 13)]
)
WING_STATIONS_S = [(x, *_he111_wing_edges_s(x)) for x in _WING_XS]
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S], 0.0, SPAN_HALF)
WING_ROOT_Z = -0.71
WING_DIHEDRAL = math.radians(6.0)
WING_INCIDENCE = math.radians(2.0)
WING_ROOT_THICKNESS = 0.175
WING_TIP_THICKNESS = 0.10
WING_CAMBER = 0.02

# Smooth analytical elliptical tailplane seated flush with tail cone tip (s=16.70 <= 16.72 -> 16.40 m exact length)
TAIL_SPAN_HALF = 4.00
TAIL_CENTER_S = 15.32
TAIL_HALF_CHORD_LE = 1.44
TAIL_HALF_CHORD_TE = 1.38


def _he111_tail_edges_s(x_abs: float) -> tuple[float, float]:
    u = min(1.0, x_abs / TAIL_SPAN_HALF)
    s_root = math.sqrt(max(0.0, 1.0 - u * u))
    le = TAIL_CENTER_S - TAIL_HALF_CHORD_LE * s_root
    te = TAIL_CENTER_S + TAIL_HALF_CHORD_TE * s_root
    return le, te


_TAIL_XS = [TAIL_SPAN_HALF * math.sin(0.5 * math.pi * i / 20.0) for i in range(21)]
TAIL_STATIONS_S = [(x, *_he111_tail_edges_s(x)) for x in _TAIL_XS]
TAIL = Planform([(x, _y(le), _y(te)) for x, le, te in TAIL_STATIONS_S], 0.0, TAIL_SPAN_HALF)
TAIL_Z = 0.04
TAIL_DIHEDRAL = math.radians(0.5)
TAIL_THICKNESS = 0.10

# Twin Junkers Jumo 211F-2 inverted-V12 inline nacelles (slimmer cowling, full wheel bay [2.50..3.18] enclosed)
NACELLE_X = 2.84
NACELLE_Z = -0.44
NACELLE_FRONT_S = 1.46
NACELLE_REAR_S = 7.32
NACELLE_RX = 0.56
NACELLE_RZ = 0.55
SPINNER_TIP_S = 0.84
PROP_S = 1.30
PROP_RADIUS = 3.50 / 2.0  # 1.75 m (matches AircraftVisual.cs!)

# Taildragger undercarriage — EXACT aircraft.json contacts!
MAIN_WHEEL_S = 3.90
MAIN_WHEEL_RADIUS = 0.55
MAIN_GEAR_X = 2.80
MAIN_CONTACT_Z = -2.88
TAIL_WHEEL_S = 14.60
TAIL_WHEEL_RADIUS = 0.23
TAIL_CONTACT_Z = -1.38
MAIN_AXLE_Z = MAIN_CONTACT_Z + MAIN_WHEEL_RADIUS  # -2.330 m
TAIL_AXLE_Z = TAIL_CONTACT_Z + TAIL_WHEEL_RADIUS  # -1.150 m


# ---------------------------------------------------------------------------
# Geometry Helpers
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
        0 = Fuselage & Dorsal Hood Fairing
        1 = Fixed Wing (centre, inner, outer, tip)
        2 = Engine Nacelle, Chin Radiator Bath & Wheel Fairing
        3 = Tailplane
        4 = Vertical Fin
        5 = Control Surface (Flap, Aileron, Elevator, Rudder)
        6 = Landing Gear Bay Door
        7 = Bola Gondola & Aerodynamic Fairings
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
                      n_upper: float = 2.2, n_lower: float = 2.4, count: int = 28):
    """Cross-section ring with tunable upper/lower superellipse exponents."""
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


def contoured_tyre(name: str, center, radius: float, width: float, collection, mat, radial_seg: int = 28):
    """Rounded-shoulder Continental/Dunlop bomber tyre loft (exact outer radius for ground contact)."""
    cx, cy, cz = center
    hw = width * 0.5
    r_rim = radius * 0.48
    r_sh = radius * 0.88
    profile = [
        (-hw * 0.88, r_rim),
        (-hw * 1.00, r_rim + (r_sh - r_rim) * 0.45),
        (-hw * 0.96, r_sh),
        (-hw * 0.72, radius * 0.986),
        (-hw * 0.36, radius),
        (hw * 0.36, radius),
        (hw * 0.72, radius * 0.986),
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
        for dx, rr in profile:
            verts.append((cx + dx, cy + rr * ca, cz + rr * sa))
    for i in range(radial_seg):
        ni = (i + 1) % radial_seg
        for j in range(np_len):
            nj = (j + 1) % np_len
            a = i * np_len + j
            b = ni * np_len + j
            c = ni * np_len + nj
            d = i * np_len + nj
            faces.append((a, b, c, d))
    return mesh_object(name, verts, faces, collection, mat, smooth=True, split_angle_deg=48.0)


def stations(s0: float, s1: float, step: float) -> list[float]:
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


def fuselage_station_at(y: float):
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.48 * (top - bottom)
    return width, top, bottom, mid


def fuselage_surface_point(y: float, angle: float, offset: float = 0.0):
    """Point on the smooth ovoid He 111 fuselage cross-section with normal offset."""
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.15 if sn >= 0.0 else 2.25
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = max(0.005, width + offset) * math.copysign(abs(c) ** power, c)
    z = mid + max(0.005, radius + offset) * math.copysign(abs(sn) ** power, sn)
    return (x, y, z)


def section_ring(y: float, offset: float = 0.0, count: int = FUSELAGE_SEGMENTS):
    return [fuselage_surface_point(y, math.tau * i / count, offset=offset) for i in range(count)]


def inset_bulkhead(name: str, s: float, z_lo: float, z_hi: float, inset: float, collection, mat):
    """Closed flat structural bulkhead strictly inset inside the fuselage cross-section."""
    y = _y(s)
    pts = []
    for i in range(32):
        p = fuselage_surface_point(y, i * math.tau / 32, offset=-inset)
        cz = max(z_lo, min(z_hi, p[2]))
        pts.append((p[0], p[1], cz))
    clean = [pts[0]]
    for p in pts[1:]:
        if (Vector(p) - Vector(clean[-1])).length > 0.015:
            clean.append(p)
    if len(clean) >= 3:
        return mesh_object(name, clean, [tuple(range(len(clean)))], collection, mat, smooth=False)
    return None


def patch(name: str, point, exterior, mats, pane: str = "window", div: int = 3, frame_r: float = 0.012):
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
# Fuselage, Glazed Bugkanzel Nose, Flight-Deck Interior, DL 131 & Bola Gondola
# ---------------------------------------------------------------------------


def build_flight_deck_interior(exterior, mats):
    """RLM 66 Schwarzgrau internal flight-deck visible through the clear Bugkanzel
    nose & upper greenhouse glazing:
    - Floor deck, structural sidewall ribs, rear cabin bulkhead
    - Port pilot seat + swing-over twin control column & yoke + rudder pedals
    - Starboard flight-engineer seat & prone bombardier cushion + Lotfe 7 bombsight
    - Iconic overhead Geraetebrett instrument panel suspended from upper nose arch
    - Seated Luftwaffe pilot & bombardier silhouettes (strictly inset, zero poke-through)
    """
    # Conformant RLM 66 lower cabin tub strictly inset 5.5 cm inside fuselage skin
    tub_s = [2.04, 2.45, 2.95, 3.50, 4.10]
    tub_rings = []
    for s in tub_s:
        y = _y(s)
        ring = []
        for i in range(18):
            ang = math.radians(175.0 + i * 190.0 / 17.0)
            p = fuselage_surface_point(y, ang, offset=-0.055)
            ring.append((p[0], p[1], max(-0.88, min(0.26, p[2]))))
        tub_rings.append(ring)
    loft("FlightDeckTub", tub_rings, exterior, mats["interior"],
         cap_start=True, cap_end=True, split_angle_deg=45.0)

    # Aft flight-deck floor deck (s = 1.85..4.10) stays static; forward nose walkway & Lotfe 7
    # sit under ExteriorHideCap_bombardier so Bombardier view has 0% grey-block obstruction!
    deck_rings = []
    for s, hw, z_d in (
        (1.85, 0.58, -0.73),
        (2.08, 0.62, -0.74),
        (3.10, 0.68, -0.74),
        (4.10, 0.68, -0.72),
    ):
        y = _y(s)
        deck_rings.append([
            (-hw, y, z_d),
            (hw, y, z_d),
            (hw, y, z_d - 0.045),
            (-hw, y, z_d - 0.045),
        ])
    loft("FlightDeckFloor", deck_rings, exterior, mats["interior"],
         cap_start=True, cap_end=True, split_angle_deg=45.0)

    bomb_cap = empty("ExteriorHideCap_bombardier", (0.22, _y(1.10), -0.45), exterior)
    fwd_deck_rings = []
    for s, hw, z_d in (
        (0.68, 0.22, -0.50),
        (1.05, 0.38, -0.62),
        (1.55, 0.52, -0.72),
        (1.85, 0.58, -0.73),
    ):
        y = _y(s)
        fwd_deck_rings.append([
            (-hw, y, z_d),
            (hw, y, z_d),
            (hw, y, z_d - 0.045),
            (-hw, y, z_d - 0.045),
        ])
    parent_keep(
        loft("FlightDeckNoseFloor", fwd_deck_rings, exterior, mats["interior"],
             cap_start=True, cap_end=True, split_angle_deg=45.0),
        bomb_cap,
    )

    # Rear flight-deck bulkhead (s = 4.12) & dark cabin backing
    inset_bulkhead("FlightDeckRearBulkhead", 4.14, -0.92, 0.90, 0.055, exterior, mats["cockpit_dark"])
    # Structural internal ring ribs visible inside the nose & flight deck
    for s_rib in (1.20, 2.04, 2.85, 3.55):
        y = _y(s_rib)
        pts = [fuselage_surface_point(y, math.radians(a), offset=-0.032) for a in range(15, 166, 15)]
        clean_tube(f"InteriorRib_{s_rib:.2f}", pts, 0.015, exterior, mats["interior"], sides=6)

    # Iconic He 111 Overhead Geraetebrett instrument panel (suspended below upper nose arch!)
    box("OverheadGeraetebrett", (-0.18, _y(1.88), 0.56), (0.68, 0.14, 0.20), exterior, mats["cockpit_dark"])
    box("GeraetebrettHood", (-0.18, _y(1.83), 0.66), (0.70, 0.20, 0.025), exterior, mats["interior"])
    for gx in (-0.42, -0.30, -0.18, -0.06, 0.06):
        cylinder(f"GaugeBezel_{gx:+.2f}", (gx, _y(1.96), 0.56), 0.042, 0.024,
                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=12)
        cylinder(f"GaugeFace_{gx:+.2f}", (gx, _y(1.97), 0.56), 0.035, 0.012,
                 exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=10)
    # Suspension struts holding overhead Geraetebrett to canopy arch
    for sx in (-0.44, 0.08):
        cylinder_between(f"GeraeteStrut_{sx:+.2f}", (sx, _y(1.88), 0.65), (sx, _y(1.88), 0.78),
                         0.012, exterior, mats["metal_strut"], vertices=6)

    # Side engine control console (port sidewall, twin Jumo 211 throttles & prop levers)
    box("PortEngineConsole", (-0.60, _y(2.38), -0.10), (0.12, 0.64, 0.18), exterior, mats["cockpit_dark"])
    for ti in range(4):
        ty = _y(2.22 + ti * 0.07)
        cylinder_between(f"JumoLever_{ti}", (-0.57, ty, -0.02), (-0.55, ty + 0.05, 0.12),
                         0.008, exterior, mats["metal_hub"], vertices=6)

    # Twin-Column / Swing-Over Pilot Control Column + Yoke & Rudder Pedals (port side, x = -0.34)
    px = -0.34
    cylinder_between("ControlColumnBase", (px, _y(2.14), -0.72), (px, _y(2.22), -0.04),
                     0.024, exterior, mats["cockpit_dark"], vertices=8)
    cylinder_between("ControlColumnArm", (px, _y(2.22), -0.04), (px + 0.18, _y(2.26), 0.02),
                     0.018, exterior, mats["metal_strut"], vertices=8)
    box("ControlYokeCrossbar", (px, _y(2.24), 0.00), (0.30, 0.026, 0.026), exterior, mats["cockpit_dark"])
    for hs in (-1.0, 1.0):
        cylinder(f"ControlYokeGrip_{hs:+.0f}", (px + hs * 0.14, _y(2.24), 0.075),
                 0.016, 0.13, exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=6)
    for rx in (-0.46, -0.22):
        box(f"PilotPedal_{rx:+.2f}", (rx, _y(1.82), -0.56), (0.07, 0.025, 0.14), exterior, mats["metal_strut"])

    # Prone Bombardier Mattress Cushion & Lotfe 7 Bombsight Silhouette (starboard forward nose!)
    # Parented under ExteriorHideCap_bombardier so Bombardier view replaces it cleanly with hero Lotfe 7C.
    for obj_b in (
        box("BombardierCushion", (0.20, _y(1.42), -0.64), (0.36, 0.78, 0.07), exterior, mats["leather"]),
        cylinder("LotfeColumn", (0.22, _y(0.92), -0.44), 0.028, 0.34, exterior, mats["metal_strut"], vertices=10),
        box("LotfeOpticsHead", (0.22, _y(0.90), -0.26), (0.16, 0.20, 0.16), exterior, mats["cockpit_dark"]),
        cylinder("LotfeEyepiece", (0.22, _y(0.98), -0.18), 0.022, 0.12,
                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=8),
        cylinder("LotfeLowerLens", (0.22, _y(0.90), -0.60), 0.045, 0.08,
                 exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=10),
    ):
        parent_keep(obj_b, bomb_cap)

    # Port Pilot Seat (armored backrest) & Starboard Observer/Flight-Engineer Folding Seat
    crew_spec = (
        (-0.29, 2.55, -0.34, "Pilot", True),
        (0.30, 3.04, -0.38, "Observer", False),
    )
    for sx, s_pos, seat_z, role, has_armor in crew_spec:
        py = _y(s_pos)
        crew_parts = [
            box(f"{role}SeatPan", (sx, py, seat_z), (0.40, 0.38, 0.055), exterior, mats["interior"]),
            box(f"{role}SeatBack", (sx, py - 0.18, seat_z + 0.28), (0.38, 0.055, 0.48), exterior, mats["interior"]),
        ]
        if has_armor:
            crew_parts.append(
                box(f"{role}HeadArmor", (sx, py - 0.21, seat_z + 0.56), (0.28, 0.025, 0.22), exterior, mats["metal_strut"])
            )

        # Seated Luftwaffe bomber crew silhouette (RLM blue-grey jacket, yellow Schwimmweste, leather helmet)
        crew_parts.append(box(f"{role}Torso", (sx, py, seat_z + 0.25), (0.28, 0.18, 0.32), exterior, mats["pilot_jacket"]))
        crew_parts.append(box(f"{role}Shoulders", (sx, py + 0.01, seat_z + 0.39), (0.36, 0.17, 0.11), exterior, mats["pilot_jacket"]))
        crew_parts.append(box(f"{role}Schwimmweste", (sx, py + 0.03, seat_z + 0.42), (0.23, 0.18, 0.065), exterior, mats["pilot_mae_west"]))
        crew_parts.append(cylinder(f"{role}Neck", (sx, py + 0.02, seat_z + 0.48), 0.046, 0.065,
                                   exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8))
        head_rings = [
            [(sx + rx * math.cos(a), py + 0.035 + ry * math.sin(a), seat_z + dz)
             for a in (math.tau * i / 12 for i in range(12))]
            for dz, rx, ry in (
                (0.49, 0.065, 0.075),
                (0.545, 0.090, 0.102),
                (0.595, 0.086, 0.096),
                (0.630, 0.045, 0.050),
            )
        ]
        crew_parts.append(loft(f"{role}Helmet", head_rings, exterior, mats["leather"],
                               cap_start=True, cap_end=True, split_angle_deg=45.0))
        crew_parts.append(box(f"{role}Goggles", (sx, py + 0.132, seat_z + 0.565), (0.11, 0.026, 0.036),
                              exterior, mats["cockpit_dark"]))
        if role == "Observer":
            for obj_c in crew_parts:
                parent_keep(obj_c, bomb_cap)

    # Radio / navigator equipment rack aft of starboard seat
    box("RadioRack", (0.44, _y(3.72), -0.04), (0.32, 0.62, 0.44), exterior, mats["cockpit_dark"])


def build_fuselage_and_glazing(exterior, mats):
    """Ovoid Heinkel He 111 H-16 fuselage with REAL cutaways for the iconic stepless
    multi-framed glazed Bugkanzel nose, upper flight-deck greenhouse, dorsal DL 131
    emplacement, and ventral Bola MG 81Z gondola.
    """
    base_s = {NOSE_GLASS_END_S + i * (FUSELAGE_END_S - NOSE_GLASS_END_S) / 72 for i in range(73)}
    extra_s = {
        NOSE_GLASS_END_S, 2.25, 2.55, 2.90, 3.25, 3.60, 3.92, CANOPY_REAR_S,
        4.65, 5.05, 5.50, 6.00, 6.35, 7.48, 7.66, 7.84, 8.02, 8.20, 9.25, 10.30, 13.38, 15.05, 16.00, FUSELAGE_END_S,
    }
    st_list = sorted(base_s | extra_s)

    rings = [section_ring(_y(s)) for s in st_list]
    fuse = loft("Fuselage", rings, exterior, mats["airframe"],
                cap_start=False, cap_end=True, split_angle_deg=34.0)

    # Cut exact openings in the opaque metal fuselage skin so glass panes have ZERO Z-fighting!
    bm = bmesh.new()
    bm.from_mesh(fuse.data)
    bm.faces.ensure_lookup_table()
    to_delete = []
    for f in bm.faces:
        c = f.calc_center_median()
        s_c = NOSE_Y - c.y
        # Upper flight-deck greenhouse opening (s = 2.04..4.08, z >= 0.20)
        if NOSE_GLASS_END_S <= s_c <= 4.08 and c.z >= 0.20:
            to_delete.append(f)
            continue
        # Dorsal B-Stand sliding-hood cutout (strictly inside hood sill z >= 0.84!)
        if 4.92 <= s_c <= 5.90 and c.z >= 0.84:
            to_delete.append(f)
            continue
        # Carved port & starboard D-Stand waist gun windows (s = 7.48..8.20, Spec 0104)
        if 7.48 <= s_c <= 8.20 and abs(c.x) >= 0.36:
            _, _, _, mid_w = fuselage_station_at(c.y)
            if (mid_w + 0.02) <= c.z <= (mid_w + 0.36):
                to_delete.append(f)
                continue
        # Hidden fuselage belly opening into ventral Bola gondola interior (strictly inside Bola hull)
        if 7.80 <= s_c <= 8.80 and abs(c.x) <= 0.35 and c.z <= FUSELAGE_BOTTOM(c.y) + 0.08:
            to_delete.append(f)
            continue
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")

    # Guarantee every fuselage face normal points strictly OUTWARD
    bm.normal_update()
    y_tail_cap = _y(FUSELAGE_END_S)
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(f.normal.y) > 0.90 and c.y <= y_tail_cap + 0.02:
            if f.normal.y > 0.0:
                f.normal_flip()
            continue
        s_c = max(NOSE_GLASS_END_S, min(FUSELAGE_END_S, NOSE_Y - c.y))
        _, z_top, z_bot, _ = fuselage_station_at(_y(s_c))
        radial = Vector((c.x, 0.0, c.z - 0.5 * (z_top + z_bot)))
        if radial.length > 1e-4 and f.normal.dot(radial) < 0.0:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(fuse.data)
    bm.free()
    set_part_tag(fuse, 0)

    # Full RLM 66 internal flight-deck visible through nose & canopy glass
    build_flight_deck_interior(exterior, mats)

    # Watertight CanopySillDeck closing side fuselage edges (z ~ -0.10..0.24) to CanopyGlass sills + aft arch
    sill_tuck = 0.004
    can_sts = [2.04, 2.26, 2.55, 2.86, 3.12, 3.46, 3.80, 4.10]

    def _port_hatch_step(s: float, ang_deg: float) -> float:
        """Authentic raised flat-shouldered port PilotHatchBrow (Hendon 701152 & IL-2 01-forward-panel.jpg).

        Lifts the port roof shoulder (ang = 96..128 deg) smoothly up toward z_top(s) + 0.034 (strictly <=
        existing side-view Z_max) so CanopyBow_1 stays high overhead across the pilot's forward-left view
        and removes the polygonal kink at k=9 without increasing side or plan silhouette extents.
        """
        if not (2.06 <= s <= 3.46) or not (80.0 <= ang_deg <= 158.0):
            return 0.0
        if s < 2.26:
            sw = (s - 2.06) / 0.20
        elif s <= 3.12:
            sw = 1.0
        else:
            sw = max(0.0, (3.46 - s) / 0.34)
        y_s = _y(s)
        _, z_top_s, _, _ = fuselage_station_at(y_s)
        z_cap = z_top_s + 0.034
        z_base = fuselage_surface_point(y_s, math.radians(ang_deg), offset=0.004)[2]
        if ang_deg < 96.0:
            u = (ang_deg - 80.0) / 16.0
            t = u * u * (3.0 - 2.0 * u)
            z_b96 = fuselage_surface_point(y_s, math.radians(96.0), offset=0.004)[2]
            dz_target = max(0.0, z_cap - z_b96) * t
        elif ang_deg <= 128.0:
            u = (ang_deg - 96.0) / 32.0
            z_goal = z_cap - 0.026 * (u ** 2.0)
            dz_target = max(0.0, z_goal - z_base)
        else:
            u = (158.0 - ang_deg) / 30.0
            t = u * u * (3.0 - 2.0 * u)
            z_b128 = fuselage_surface_point(y_s, math.radians(128.0), offset=0.004)[2]
            dz128 = max(0.0, (z_cap - 0.026) - z_b128)
            dz_target = dz128 * t
        return sw * dz_target

    # --- 1. Iconic Stepless Multi-Framed Glazed "Bugkanzel" Nose (s = 0.32..2.06) ---
    nose_sts = [0.32, 0.38, 0.48, 0.65, 0.90, 1.20, 1.50, 1.78, 2.06]
    nose_rings = []
    for s in nose_sts:
        y_s = _y(s)
        ring_pts = []
        for i in range(28):
            ang_rad = math.tau * i / 28
            p = fuselage_surface_point(y_s, ang_rad, offset=0.002)
            dz_step = _port_hatch_step(s, math.degrees(ang_rad))
            ring_pts.append((p[0], p[1], p[2] + dz_step))
        nose_rings.append(ring_pts)
    loft("BugkanzelGlass", nose_rings, exterior, mats["glass"],
         cap_start=True, cap_end=False, split_angle_deg=55.0)

    # Structural circumferential geodesic hoop frames around the Bugkanzel nose (2 hoops ahead of main arch:
    # front gun-ring s=0.48 and mid-nose hoop s=1.20, matching IL-2 & RAF Museum Hendon 701152)
    for s_hoop, r_h in ((0.48, 0.015), (1.20, 0.016)):
        y_h = _y(s_hoop)
        ring = [(p[0], p[1], p[2] + _port_hatch_step(s_hoop, i * 360.0 / 32))
                for i, p in enumerate(section_ring(y_h, offset=0.009, count=32))]
        clean_tube(f"NoseHoop_{s_hoop:.2f}", ring + [ring[0]], r_h, exterior, mats["frame"], sides=8)

    # Longitudinal geodesic ribs sweeping from front gun-ring (s=0.48) cleanly to main arch / cutout,
    # leaving the pilot's direct port forward view (77..154 deg) wide open!
    for k in (0, 3, 6, 12, 16, 20, 24):
        ang_k = k * 360.0 / 28
        rib_sts = nose_sts[2:] + ([2.26] if k in (3, 6, 12) else [])
        pts = [(p[0], p[1], p[2] + _port_hatch_step(s, ang_k))
               for s in rib_sts
               for p in [fuselage_surface_point(_y(s), math.tau * k / 28, offset=0.009)]]
        clean_tube(f"NoseRib_{k:02d}", pts, 0.013, exterior, mats["frame"], sides=8)

    # Machined nose-tip cap ring
    tip_ring = section_ring(_y(0.35), offset=0.006, count=16)
    clean_tube("NoseTipCollar", tip_ring + [tip_ring[0]], 0.014, exterior, mats["frame"], sides=6)

    # Lower-starboard flat optical bomb-aiming window frame (under Lotfe 7 sight)
    opt_c = Vector((0.20, _y(0.92), -0.76))
    opt_n = Vector((0.18, 0.34, -0.92)).normalized()
    opt_u = Vector((1.0, 0.0, 0.0))
    opt_v = opt_n.cross(opt_u).normalized()
    opt_u = opt_v.cross(opt_n).normalized()
    opt_pts = [
        tuple(opt_c + opt_u * (0.18 * math.cos(a)) + opt_v * (0.22 * math.sin(a)))
        for a in (math.tau * i / 16 for i in range(16))
    ]
    opt_pane = mesh_object("BombSightOpticalPane", opt_pts, [tuple(range(len(opt_pts)))],
                           exterior, mats["glass_clear"], smooth=False)
    opt_frame = clean_tube("BombSightOpticalFrame", opt_pts + opt_pts[:1], 0.014, exterior, mats["frame"], sides=6)
    bomb_cap_ref = bpy.data.objects.get("ExteriorHideCap_bombardier")
    if bomb_cap_ref is not None:
        parent_keep(opt_pane, bomb_cap_ref)
        parent_keep(opt_frame, bomb_cap_ref)

    # --- 2. Offset Port MG FF/M Spherical Kugellafette Nose Mount & Articulated Barrel (Spec 0104) ---
    # Sits offset to port (x = -0.22 m) in the forward glazed Bugkanzel dome,
    # articulated via ExteriorTurretYaw_nose -> ExteriorTurretPitch_nose at gunners.json pivot!
    gx, gy, gz = -0.22, _y(0.42), -0.34
    nose_cap = empty("ExteriorHideCap_nose", (gx, gy, gz), exterior)
    ball_rings = [
        [(gx + 0.145 * math.sin(phi) * math.cos(a),
          gy + 0.145 * math.cos(phi),
          gz + 0.145 * math.sin(phi) * math.sin(a))
         for a in (math.tau * k / 18 for k in range(18))]
        for phi in (math.pi * i / 8.0 for i in range(1, 8))
    ]
    parent_keep(
        loft("NoseGunSphere", ball_rings, exterior, mats["metal_strut"],
             cap_start=True, cap_end=True, split_angle_deg=45.0),
        nose_cap,
    )
    collar_pts = [
        (gx + 0.162 * math.cos(a), gy - 0.02, gz + 0.162 * math.sin(a))
        for a in (math.tau * k / 18 for k in range(18))
    ]
    parent_keep(clean_tube("NoseGunMountRing", collar_pts + collar_pts[:1], 0.018, exterior, mats["frame"], sides=6), nose_cap)

    yaw_nose = empty("ExteriorTurretYaw_nose", (-0.22, 4.04, -0.36), exterior)
    pitch_nose = empty("ExteriorTurretPitch_nose", (0.0, 0.0, 0.0), exterior)
    pitch_nose.parent = yaw_nose
    for obj_ng in (
        cylinder_between("NoseGunReceiver", (0.0, -0.02, 0.03), (0.0, 0.34, 0.02),
                         0.042, exterior, mats["gun_metal"], vertices=10),
        cylinder_between("NoseGunJacket", (0.0, 0.30, 0.02), (0.0, 0.58, 0.0),
                         0.028, exterior, mats["gun_metal"], vertices=10),
        cylinder_between("NoseGunBarrel", (0.0, 0.56, 0.0), (0.0, 0.75, -0.02),
                         0.017, exterior, mats["gun_metal"], vertices=10),
        cylinder("NoseGunMuzzle", (0.0, 0.74, -0.02), 0.023, 0.036,
                 exterior, mats["hot_steel"], axis=(0, 1, 0), vertices=10),
    ):
        obj_ng.parent = pitch_nose

    # --- 3. Stepped Port PilotHatchBrow + Flush Flight-Deck Greenhouse Glazing (s = 2.06..4.10) ---
    def canopy_arch_pts(s: float, n_pts: int = 16, offset: float = 0.004):
        y = _y(s)
        pts = []
        for i in range(n_pts + 1):
            ang_deg = 16.0 + i * 148.0 / n_pts
            p = fuselage_surface_point(y, math.radians(ang_deg), offset=offset)
            pts.append((p[0], p[1], p[2] + _port_hatch_step(s, ang_deg)))
        return pts

    can_rings = [canopy_arch_pts(s, n_pts=16, offset=0.004) for s in can_sts]
    loft("CanopyGlass", can_rings, exterior, mats["glass"],
         cap_start=False, cap_end=False, split_angle_deg=36.0, closed=False)

    # Watertight CanopySillDeckL/R closing fuselage cutout lip (z ~ -0.10..0.22) to canopy glass sills
    for side_s, edge_idx in ((1.0, 0), (-1.0, 16)):
        top_edge = [can_rings[i][edge_idx] for i in range(len(can_sts))]
        mid_edge = [fuselage_surface_point(_y(s), math.radians(8.0 if side_s > 0 else 172.0), offset=-0.002) for s in can_sts]
        bot_edge = [fuselage_surface_point(_y(s), math.radians(0.0 if side_s > 0 else 180.0), offset=-0.002) for s in can_sts]
        n_c = len(can_sts)
        s_verts = top_edge + mid_edge + bot_edge
        s_faces = []
        for r_off in (0, n_c):
            for i in range(n_c - 1):
                if side_s > 0:
                    s_faces.append((r_off + i, r_off + i + 1, r_off + n_c + i + 1, r_off + n_c + i))
                else:
                    s_faces.append((r_off + i + 1, r_off + i, r_off + n_c + i, r_off + n_c + i + 1))
        sd = mesh_object(f"CanopySillDeck{'R' if side_s > 0 else 'L'}", s_verts, s_faces, exterior, mats["airframe"], smooth=False)
        bm_sd = bmesh.new()
        bm_sd.from_mesh(sd.data)
        for f in bm_sd.faces:
            if f.normal.x * side_s < 0.0:
                f.normal_flip()
        bm_sd.to_mesh(sd.data)
        bm_sd.free()
        set_part_tag(sd, 0)

    # Aft cabin arch seal at s = 4.10 (Y = 0.705, aft of hero AFT_BULKHEAD_Y = 0.760)
    aft_arch = [(p[0], p[1] + sill_tuck, p[2]) for p in can_rings[-1]]
    y_aft_s = _y(can_sts[-1]) + sill_tuck
    aft_base = [(p[0], y_aft_s, 0.16) for p in aft_arch]
    sa = mesh_object("AftCabinSealBulkhead", aft_arch + aft_base,
                     [(i, i + 1, len(aft_arch) + i + 1, len(aft_arch) + i) for i in range(len(aft_arch) - 1)],
                     exterior, mats["airframe"], smooth=False)
    bm_sa = bmesh.new()
    bm_sa.from_mesh(sa.data)
    for f in bm_sa.faces:
        if f.normal.y > 0.0:
            f.normal_flip()
    bm_sa.to_mesh(sa.data)
    bm_sa.free()
    set_part_tag(sa, 0)

    # Crisp transverse greenhouse canopy bows (main pilot arch s=2.26..aft s=4.10; no doubled s=2.04 bow)
    for s_bow in can_sts[1:]:
        r_b = 0.018 if s_bow in (2.26, 4.10) else 0.014
        clean_tube(f"CanopyBow_{s_bow:.2f}", canopy_arch_pts(s_bow, n_pts=18, offset=0.010),
                   r_b, exterior, mats["frame"], sides=8)
    # Longitudinal canopy sill rails (full length) & overhead roof rails (aft of main arch s=2.26 only;
    # idx=11 sits high overhead at Z>=0.83 / elev>=+20..+46 deg, leaving port side window 100% clear)
    for idx in (0, 16):
        pts = [canopy_arch_pts(s, n_pts=16, offset=0.010)[idx] for s in can_sts]
        clean_tube(f"CanopyLong_{idx:02d}", pts, 0.018, exterior, mats["frame"], sides=8)
    # Inward structural canopy sill longeron flanges (42 mm inward return along side sills s=2.04..4.10)
    # supporting sidewall ring formers cleanly without any open-arch glass sheet across the nose.
    for side_s, edge_idx in ((1.0, 0), (-1.0, 16)):
        outer = [can_rings[i][edge_idx] for i in range(len(can_sts))]
        inner = [(p[0] - side_s * 0.045, p[1], p[2]) for p in outer]
        n_c = len(can_sts)
        fl_verts = outer + inner
        fl_faces = [
            (i, i + 1, n_c + i + 1, n_c + i) if side_s > 0 else (i + 1, i, n_c + i, n_c + i + 1)
            for i in range(n_c - 1)
        ]
        fl = mesh_object(f"CanopySillLongeron{'R' if side_s > 0 else 'L'}",
                         fl_verts, fl_faces, exterior, mats["frame"], smooth=False)
        bm_fl = bmesh.new()
        bm_fl.from_mesh(fl.data)
        for f in bm_fl.faces:
            if f.normal.z < 0.0:
                f.normal_flip()
        bm_fl.to_mesh(fl.data)
        bm_fl.free()
    for idx in (6, 8, 11):
        pts = [canopy_arch_pts(s, n_pts=16, offset=0.010)[idx] for s in can_sts[1:]]
        clean_tube(f"CanopyLong_{idx:02d}", pts, 0.013, exterior, mats["frame"], sides=8)

    # Port raised pilot-hatch windscreen brow highlight strip along s = 2.26 high overhead arch (k=8..12)
    brow_pts = [canopy_arch_pts(2.26, n_pts=16, offset=0.014)[k] for k in range(8, 13)]
    clean_tube("PilotHatchBrow", brow_pts, 0.015, exterior, mats["frame"], sides=8)

    # --- 4. Detailed Dorsal DL 131 Sliding-Hood MG 131 Emplacement (s = 4.65..6.35) ---
    # Matches the exact FM 30-30 dorsal silhouette bump (+1.25 m crest at s = 5.0..5.7)!
    dorsal_profile = [
        (4.56, 0.36, 0.02),
        (4.82, 0.45, 0.22),
        (5.15, 0.47, 0.28),
        (5.60, 0.46, 0.28),
        (5.95, 0.41, 0.18),
        (6.28, 0.30, 0.07),
        (6.48, 0.14, 0.01),
    ]
    # Forward glazed sliding hood (s = 4.62..5.55)
    hood_rings = []
    for st_d, hw_d, h_add in dorsal_profile[:4]:
        y_d = _y(st_d)
        _, z_top, _, _ = fuselage_station_at(y_d)
        z_base = z_top - 0.08
        z_hi = z_top + h_add
        ring = []
        for i in range(13):
            ang = math.pi * i / 12.0
            ring.append((hw_d * math.cos(ang), y_d, z_base + (z_hi - z_base) * (math.sin(ang) ** 0.78)))
        hood_rings.append(ring)
    dorsal_cap = empty("ExteriorHideCap_dorsal", (0.0, -0.68, 1.05), exterior)
    parent_keep(
        loft("DorsalDL131Glass", hood_rings, exterior, mats["glass"],
             cap_start=True, cap_end=False, split_angle_deg=50.0, closed=False),
        dorsal_cap,
    )

    # Aft armored fairing coaming & fairing behind dorsal turret (s = 5.55..6.42)
    aft_rings = []
    for st_d, hw_d, h_add in dorsal_profile[3:]:
        y_d = _y(st_d)
        _, z_top, _, _ = fuselage_station_at(y_d)
        z_base = z_top - 0.10
        z_hi = z_top + h_add
        ring = []
        for i in range(13):
            ang = math.pi * i / 12.0
            ring.append((hw_d * math.cos(ang), y_d, z_base + (z_hi - z_base) * (math.sin(ang) ** 0.85)))
        aft_rings.append(ring)
    dorsal_aft = loft("DorsalDL131Fairing", aft_rings, exterior, mats["airframe"],
                      cap_start=False, cap_end=True, split_angle_deg=45.0, closed=False)
    bm_da = bmesh.new()
    bm_da.from_mesh(dorsal_aft.data)
    bm_da.normal_update()
    for f in bm_da.faces:
        c = f.calc_center_median()
        if abs(f.normal.y) > 0.90:
            if f.normal.y > 0.0:
                f.normal_flip()
            continue
        _, z_top_d, _, _ = fuselage_station_at(c.y)
        radial = Vector((c.x, 0.0, c.z - (z_top_d - 0.10)))
        if radial.length > 1e-4 and f.normal.dot(radial) < 0.0:
            f.normal_flip()
    bm_da.normal_update()
    bm_da.to_mesh(dorsal_aft.data)
    bm_da.free()
    set_part_tag(dorsal_aft, 0)

    # Dorsal hood framing bows, gun ring cradle & articulated MG 131 13 mm barrel aiming aft (Spec 0104)
    for idx_r, ring in enumerate(hood_rings):
        parent_keep(clean_tube(f"DorsalBow_{idx_r}", ring, 0.014, exterior, mats["frame"], sides=6), dorsal_cap)
    for k in (0, 3, 6, 9, 12):
        parent_keep(clean_tube(f"DorsalLong_{k}", [r[k] for r in hood_rings], 0.012, exterior, mats["frame"], sides=6), dorsal_cap)
    d_yc = _y(5.55)
    _, d_top, _, _ = fuselage_station_at(d_yc)
    for obj_dc in (
        cylinder("DorsalGunRing", (0.0, d_yc, d_top - 0.02), 0.36, 0.08,
                 exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=18),
        box("DorsalGunCradle", (0.0, d_yc + 0.04, d_top + 0.06), (0.24, 0.24, 0.18),
            exterior, mats["cockpit_dark"]),
        cylinder("DorsalGunnerHead", (0.0, d_yc + 0.24, d_top + 0.04), 0.085, 0.16,
                 exterior, mats["leather"], axis=(0, 0, 1), vertices=10),
    ):
        parent_keep(obj_dc, dorsal_cap)

    yaw_dorsal = empty("ExteriorTurretYaw_dorsal", (0.0, -0.68, 1.05), exterior)
    yaw_dorsal.rotation_euler = (0.0, 0.0, -math.pi)
    pitch_dorsal = empty("ExteriorTurretPitch_dorsal", (0.0, 0.0, 0.0), exterior)
    pitch_dorsal.parent = yaw_dorsal
    pitch_dorsal.rotation_euler = (math.radians(5.0), 0.0, 0.0)
    for obj_dg in (
        cylinder_between("DorsalMG131Receiver", (0.0, -0.06, 0.06), (0.0, 0.22, 0.06),
                         0.036, exterior, mats["gun_metal"], vertices=10),
        cylinder_between("DorsalMG131Jacket", (0.0, 0.20, 0.06), (0.0, 0.60, 0.06),
                         0.024, exterior, mats["gun_metal"], vertices=8),
        cylinder_between("DorsalMG131Barrel", (0.0, 0.58, 0.06), (0.0, 1.01, 0.06),
                         0.015, exterior, mats["gun_metal"], vertices=8),
        cylinder("DorsalMG131FlashHider", (0.0, 1.01, 0.06), 0.022, 0.04,
                 exterior, mats["hot_steel"], axis=(0, 1, 0), vertices=8),
    ):
        obj_dg.parent = pitch_dorsal

    # --- 5. Iconic Ventral "Bola" (Bodenlafette) MG 81Z Gondola (s = 6.38..8.48 opaque hull + aft glazing) ---
    bola_profile = [
        # (s, half_width, z_bottom)
        (6.38, 0.18, -1.12),
        (6.62, 0.38, -1.32),
        (6.95, 0.45, -1.46),
        (7.40, 0.46, -1.50),
        (7.95, 0.46, -1.50),
        (8.48, 0.42, -1.44),
    ]
    bola_rings = []
    for st_b, hw_b, zb in bola_profile:
        y_b = _y(st_b)
        z_top_b = FUSELAGE_BOTTOM(y_b) + 0.12
        zc_b = 0.5 * (z_top_b + zb)
        rz_b = max(0.05, 0.5 * (z_top_b - zb))
        bola_rings.append(superellipse_ring(0.0, y_b, zc_b, hw_b, rz_b, 2.2, 2.5, 22))
    bola = loft("BolaGondola", bola_rings, exterior, mats["airframe"],
                cap_start=True, cap_end=False, split_angle_deg=38.0)
    set_part_tag(bola, 7)

    # Forward & aft framed Bola glazing panels (dark interior recessed behind clear glass)
    # Forward angled Bola observation pane (s ~ 6.32..6.78)
    f_pts = [
        (-0.24, _y(6.32), -1.18), (0.24, _y(6.32), -1.18),
        (0.32, _y(6.78), -1.32), (-0.32, _y(6.78), -1.32),
    ]
    mesh_object("BolaFwdBack", [(p[0] * 0.94, p[1] - 0.015, p[2] + 0.015) for p in f_pts],
                [(0, 1, 2, 3)], exterior, mats["cockpit_dark"], smooth=False)
    mesh_object("BolaFwdGlass", f_pts, [(0, 1, 2, 3)], exterior, mats["glass"], smooth=False)
    clean_tube("BolaFwdFrame", f_pts + [f_pts[0]], 0.014, exterior, mats["frame"], sides=6)

    # Aft multi-framed Bola gunner glazing hood (s = 8.45..9.12)
    a_rings = []
    for st_b, hw_b, zb in ((8.48, 0.42, -1.34), (8.82, 0.34, -1.22), (9.10, 0.19, -1.02)):
        y_b = _y(st_b)
        z_top_b = FUSELAGE_BOTTOM(y_b) + 0.02
        zc_b = 0.5 * (z_top_b + zb)
        rz_b = max(0.06, 0.5 * (z_top_b - zb))
        ring = []
        for k in range(11):
            ang = math.radians(175.0 + k * 190.0 / 10.0)
            ring.append(((hw_b + 0.012) * math.cos(ang), y_b, zc_b + (rz_b + 0.012) * math.sin(ang)))
        a_rings.append(ring)
    ventral_cap = empty("ExteriorHideCap_ventral", (0.0, -3.99, -1.19), exterior)
    parent_keep(
        loft("BolaAftGlass", a_rings, exterior, mats["glass"],
             cap_start=False, cap_end=True, split_angle_deg=50.0, closed=False),
        ventral_cap,
    )
    for idx_a, r_a in enumerate(a_rings):
        parent_keep(clean_tube(f"BolaAftBow_{idx_a}", r_a, 0.013, exterior, mats["frame"], sides=6), ventral_cap)
    for k in (0, 3, 5, 7, 10):
        parent_keep(clean_tube(f"BolaAftLong_{k}", [r[k] for r in a_rings], 0.011, exterior, mats["frame"], sides=6), ventral_cap)

    # Articulated rear twin MG 81Z 7.92 mm barrels protruding cleanly aft from Bola gondola!
    yaw_vent = empty("ExteriorTurretYaw_ventral", (0.0, -3.99, -1.19), exterior)
    yaw_vent.rotation_euler = (0.0, 0.0, -math.pi)
    pitch_vent = empty("ExteriorTurretPitch_ventral", (0.0, 0.0, 0.0), exterior)
    pitch_vent.parent = yaw_vent
    pitch_vent.rotation_euler = (math.radians(-6.0), 0.0, 0.0)
    for bx in (-0.055, 0.055):
        for obj_vg in (
            cylinder_between(f"BolaMG81ZBreech_{bx:+.2f}", (bx, -0.08, 0.0), (bx, 0.24, 0.0),
                             0.022, exterior, mats["gun_metal"], vertices=8),
            cylinder_between(f"BolaMG81ZBarrel_{bx:+.2f}", (bx, 0.22, 0.0), (bx, 0.95, 0.0),
                             0.012, exterior, mats["gun_metal"], vertices=8),
        ):
            obj_vg.parent = pitch_vent

    # --- 6. Carved Waist Gunner Windows & Articulated MG 81 Waist Barrels (s = 7.48..8.20, Spec 0104) ---
    # Genuine fuselage cutouts replace opaque WaistWinBack stickers; recessed inboard dark baffles under
    # ExteriorHideCap_waist_l/r seal orthographic see-through in exterior views and vanish when occupied!
    for sign, side, sid, az0 in ((-1.0, "L", "waist_l", -90.0), (1.0, "R", "waist_r", 90.0)):
        def _wpt(u, v, sign=sign, off=0.010):
            s_p = 7.48 + 0.72 * u
            y_p = _y(s_p)
            w, z_top, z_bot, mid = fuselage_station_at(y_p)
            z_p = mid + 0.02 + 0.34 * v
            n = 2.15 if z_p >= mid else 2.25
            rad = (z_top - mid) if z_p >= mid else (mid - z_bot)
            t = min(0.95, abs((z_p - mid) / max(rad, 1e-4)))
            x_p = sign * ((w + off) * (max(0.0, 1.0 - t ** n) ** (1.0 / n)))
            return (x_p, y_p, z_p)

        # Open perimeter frame around carved fuselage aperture + hinged forward Perspex slipstream baffle
        edge_pts = (
            [_wpt(u / 4.0, 0.0, off=0.008) for u in range(5)]
            + [_wpt(1.0, v / 3.0, off=0.008) for v in range(1, 4)]
            + [_wpt(1.0 - u / 4.0, 1.0, off=0.008) for u in range(1, 5)]
            + [_wpt(0.0, 1.0 - v / 3.0, off=0.008) for v in range(1, 4)]
        )
        clean_tube(f"WaistWinFrame{side}", edge_pts, 0.012, exterior, mats["frame"], sides=6)
        baffle_pts = [_wpt(0.0, 0.0, off=0.008), _wpt(0.0, 1.0, off=0.008),
                      _wpt(0.05, 1.0, off=0.14), _wpt(0.05, 0.0, off=0.14)]
        mesh_object(f"WaistBaffle{side}", baffle_pts, [(0, 1, 2, 3)], exterior, mats["glass"], smooth=False)

        wy = _y(7.84)
        _, _, _, wmid = fuselage_station_at(wy)
        wcap = empty(f"ExteriorHideCap_{sid}", (sign * 0.44, wy, wmid + 0.19), exterior)
        parent_keep(
            box(f"WaistInteriorCore{side}", (sign * 0.32, wy, wmid + 0.19), (0.04, 0.80, 0.42),
                exterior, mats["cockpit_dark"]),
            wcap,
        )

        # Articulated waist MG 81 barrel matching gunners.json pivot (aligned to slimmer 0.76 m flank)
        yaw_w = empty(f"ExteriorTurretYaw_{sid}", (sign * 0.95, -3.02, -0.03), exterior)
        yaw_w.rotation_euler = (0.0, 0.0, -math.radians(az0))
        pitch_w = empty(f"ExteriorTurretPitch_{sid}", (0.0, 0.0, 0.0), exterior)
        pitch_w.parent = yaw_w
        wg = cylinder_between(f"WaistGun{side}", (0.0, -0.14, 0.0), (0.0, 0.47, 0.0),
                              0.015, exterior, mats["gun_metal"], vertices=8)
        wg.parent = pitch_w


# ---------------------------------------------------------------------------
# Elliptical Wing, Tailplane, Single Vertical Fin & Separated Control Surfaces
# ---------------------------------------------------------------------------


def wing_z(x: float) -> float:
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_BREAK_X)


def wing_planform(t: float):
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    a = abs(t)
    if a > 0.996:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.004)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return x, max(le_y - te_y, 0.004), le_y, wing_z(x)


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t: float, chord_fraction: float, upper: bool):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, _ = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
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


def wing_panel_loft(name: str, ts: list[float], c0: float, c1: float, exterior, mat, n_chord: int = 13):
    fs = [c0 + (c1 - c0) * (1.0 - math.cos(math.pi * i / n_chord)) / 2.0
          for i in range(n_chord + 1)]
    loop = [(f, True) for f in fs]
    if c1 >= 0.999:
        loop[-1] = (1.0 - 1e-5, True)
    loop += [(f, False) for f in reversed(fs) if 0.0 < f < 1.0]
    rings = [[wing_point(t, f, top) for f, top in loop] for t in ts]
    return loft(name, rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)


def tail_z(x: float) -> float:
    return TAIL_Z + abs(x) * math.tan(TAIL_DIHEDRAL)


def tail_edges(x: float):
    le_y, te_y = TAIL.edges(x)
    a = abs(x) / TAIL_SPAN_HALF
    if a > 0.992:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.008)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return le_y, te_y


def tail_point(x: float, f: float, upper: bool):
    le_y, te_y = tail_edges(x)
    chord = max(le_y - te_y, 0.004)
    zc = tail_z(x)
    yc, yt, _ = naca_offset(0.0, 0.4, TAIL_THICKNESS, f)
    return (x, le_y - f * chord, zc + (yc + (yt if upper else -yt)) * chord)


def tail_panel_loft(name: str, xs: list[float], c0: float, c1: float, exterior, mat, n_chord: int = 11):
    fs = [c0 + (c1 - c0) * (1.0 - math.cos(math.pi * i / n_chord)) / 2.0
          for i in range(n_chord + 1)]
    loop = [(f, True) for f in fs]
    if c1 >= 0.999:
        loop[-1] = (1.0 - 1e-5, True)
    loop += [(f, False) for f in reversed(fs) if 0.0 < f < 1.0]
    rings = [[tail_point(x, f, top) for f, top in loop] for x in xs]
    return loft(name, rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)


# Continuous C1 ovoid-elliptical vertical fin + full-height rudder outline (Spec 0140 / FM 30-30 p.124):
# Fin and Rudder share exact crown Z levels up to FIN_TOP_Z = 2.575 m across
# RUDDER_HINGE_S = 15.08 m (check_fin_tip = 0.0 mm across LOD0/1/2).
FIN_BASE_Z = 0.14
FIN_MID_Z = 0.52
FIN_TOP_Z = 2.575
FIN_A_LE = 1.44   # LE at FIN_MID_Z: 15.08 - 1.44 = 13.64 m (y = -8.835 m)
FIN_A_TE = 1.04   # TE at FIN_MID_Z: 15.08 + 1.04 = 16.12 m (y = -11.315 m)


def fin_outline_at(z_m: float) -> tuple[float, float]:
    """Return (le_s, te_s) of the unified elliptical He 111 vertical tail at height z_m."""
    if z_m >= FIN_MID_Z:
        u = min(1.0, (z_m - FIN_MID_Z) / (FIN_TOP_Z - FIN_MID_Z))
        le_s = RUDDER_HINGE_S - FIN_A_LE * (max(0.0, 1.0 - (u ** 1.90)) ** 0.72)
        te_s = RUDDER_HINGE_S + FIN_A_TE * math.sqrt(max(0.0, 1.0 - (u ** 1.58)))
    else:
        u = max(0.0, (FIN_MID_Z - z_m) / (FIN_MID_Z - FIN_BASE_Z))
        # Subtle forward dorsal fillet into fuselage spine; crisp full-chord lower rudder above tail cone
        le_s = (RUDDER_HINGE_S - FIN_A_LE) - 0.08 * (u ** 1.4)
        te_s = (RUDDER_HINGE_S + FIN_A_TE) + 0.02 * u
    return le_s, te_s


_FIN_ZS = (
    [FIN_BASE_Z, 0.22, 0.36, FIN_MID_Z]
    + [FIN_MID_Z + (FIN_TOP_Z - FIN_MID_Z) * math.sin(0.5 * math.pi * i / 16.0) for i in range(1, 17)]
)
FIN_STATIONS = [(z, *fin_outline_at(z)) for z in _FIN_ZS]


def fin_thickness(z_model: float) -> float:
    a = min(1.0, max(0.0, (z_model - FIN_BASE_Z) / (FIN_TOP_Z - FIN_BASE_Z)))
    return 0.18 - 0.135 * (a ** 1.2)


def build_surfaces(exterior, mats):
    mat = mats["airframe"]

    for sign, side in ((-1.0, "L"), (1.0, "R")):
        # Split tapered He 111 H wing cleanly into Centre, Inner (Flap), Outer (Aileron), Tip
        t_break = WING_BREAK_X / SPAN_HALF  # 0.2513
        wing_specs = (
            ("WingCentre", 0.00, 0.10, 1.00, None),
            ("WingInner", 0.10, 0.54, 0.73, "Flap"),
            ("WingOuter", 0.54, 0.907, 0.73, "Aileron"),
            ("WingTip", 0.907, 1.00, 1.00, None),
        )
        for label, t0, t1, split, moving in wing_specs:
            if label == "WingTip":
                raw_ts = [t0 + (t1 - t0) * math.sin(0.5 * math.pi * i / 12.0) for i in range(13)]
            else:
                n_st = 20 if (t1 - t0) > 0.30 else 10
                raw_ts = [t0 + (t1 - t0) * i / (n_st - 1) for i in range(n_st)]
            if t0 < t_break < t1:
                raw_ts = sorted(set(raw_ts + [t_break]))
            ts = [sign * t for t in raw_ts]
            fixed = wing_panel_loft(label + side, ts, 0.0, split, exterior, mat, n_chord=13)
            set_part_tag(fixed, 1)

            if moving:
                t_mid = sign * 0.5 * (t0 + t1)
                h_up = wing_point(t_mid, split, True)
                h_lo = wing_point(t_mid, split, False)
                hinge_mid = (h_up[0], h_up[1], 0.5 * (h_up[2] + h_lo[2]))
                node = empty(moving + side, hinge_mid, exterior)
                ctrl = wing_panel_loft(f"{moving}Surface{side}", ts, split - 0.0005, 1.0,
                                       exterior, mat, n_chord=8)
                set_part_tag(ctrl, 5)
                parent_keep(ctrl, node)

        # Under-wing streamlined flap/aileron hinge fairings (3 per wing)
        for idx, fx in enumerate((4.25, 6.20, 8.20)):
            t_f = sign * (fx / SPAN_HALF)
            _, chord, le_y, _ = wing_planform(t_f)
            p_lo = wing_point(t_f, 0.73, False)
            h_rings = [
                ellipse_y(sign * fx, le_y - (0.73 + df) * chord, p_lo[2] + dz, rw, rh, n=10)
                for df, rw, rh, dz in (
                    (-0.06, 0.012, 0.012, 0.012),
                    (0.00, 0.032, 0.042, -0.022),
                    (0.07, 0.034, 0.045, -0.032),
                    (0.15, 0.024, 0.032, -0.018),
                    (0.21, 0.008, 0.010, -0.004),
                )
            ]
            hf = loft(f"FlapHinge{side}{idx}", h_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=44.0)
            set_part_tag(hf, 7)

        # Smooth elliptical Tailplane (fixed inner + closed full-chord elliptical tip) & Elevator
        x_el_in = 0.14
        x_el_out = 0.94 * TAIL_SPAN_HALF
        xs_tp_in = [sign * (0.04 + (x_el_out - 0.04) * i / 14.0) for i in range(15)]
        tp_in = tail_panel_loft("Tailplane" + side, xs_tp_in, 0.0, 0.65, exterior, mat, n_chord=11)
        set_part_tag(tp_in, 3)

        xs_tp_tip = [sign * (x_el_out + (TAIL_SPAN_HALF - x_el_out) * math.sin(0.5 * math.pi * i / 8.0)) for i in range(9)]
        tp_tip = tail_panel_loft("TailplaneTip" + side, xs_tp_tip, 0.0, 1.0, exterior, mat, n_chord=11)
        set_part_tag(tp_tip, 3)

        x_mid = sign * 0.50 * (x_el_in + x_el_out)
        el_h = tail_point(x_mid, 0.65, True)
        el_node = empty("Elevator" + side, (el_h[0], el_h[1], tail_z(x_mid)), exterior)
        xs_el = [sign * (x_el_in + (x_el_out - 0.006 - x_el_in) * i / 12.0) for i in range(13)]
        el = tail_panel_loft(f"ElevatorSurface{side}", xs_el, 0.652, 1.0, exterior, mat, n_chord=7)
        set_part_tag(el, 5)
        parent_keep(el, el_node)

    # Single Continuous Elliptical Vertical Fin & Full-Height Rudder (0 mm crown cliff!)
    rudder_root = empty("Rudder", (0.0, _y(RUDDER_HINGE_S), 1.35), exterior)

    def fin_ring(z_m: float, le_s: float, te_s: float, moving: bool):
        if moving:
            a_s = RUDDER_HINGE_S + 0.002
            b_s = max(te_s, a_s + 0.008)
        else:
            a_s = min(le_s, RUDDER_HINGE_S - 0.010)
            b_s = RUDDER_HINGE_S - 0.002
        le_y = _y(a_s)
        te_y = _y(b_s)
        chord = max(le_y - te_y, 0.008)
        half_w = 0.5 * fin_thickness(z_m) * (0.86 if moving else 1.0)
        if z_m >= FIN_TOP_Z - 0.01:
            half_w = min(half_w, 0.012)
        return [
            (
                half_w * math.sin(t),
                le_y - chord * (1.0 - math.cos(t)) * 0.5,
                z_m,
            )
            for t in (math.tau * i / 24 for i in range(24))
        ]

    fin_obj = loft("Fin", [fin_ring(*row, False) for row in FIN_STATIONS],
                   exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(fin_obj, 4)

    rud_rows = [row for row in FIN_STATIONS if row[0] >= 0.21]
    rud_obj = loft("RudderSurface", [fin_ring(*row, True) for row in rud_rows],
                   exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(rud_obj, 5)
    parent_keep(rud_obj, rudder_root)

    # Fin-to-rudder hinge brackets
    for z_h in (0.65, 1.45, 2.15):
        box(f"FinHinge_{z_h:.2f}", (0.0, _y(RUDDER_HINGE_S), z_h),
            (0.085, 0.055, 0.024), exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# Twin Junkers Jumo 211F-2 Nacelles, Chin Radiators, Exhausts & VDM Props
# ---------------------------------------------------------------------------


def build_engines(exterior, mats):
    """Twin Junkers Jumo 211F-2 liquid-cooled inverted-V12 inline nacelles:
    - Sleek streamlined cowlings transitioning smoothly into wing & wheel-well fairings
    - Prominent under-chin coolant radiator baths with rolled intake lips, honeycomb
      cores, splitters, vertical support vanes & hinged exit cooling shutters
    - Port supercharger air intake scoops on each cowling
    - Shrouded 6-stack night flame-damping exhaust manifolds on BOTH cowling flanks
    - Twin 3-blade broad-chord VDM 11-120 variable-pitch propellers with RLM 70
      parabolic spinners, brushed backplates & machined root pitch cuffs
    """
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        x = sign * NACELLE_X
        z0 = NACELLE_Z

        # 1. Continuous Jumo 211F-2 inline cowling -> wing-blended wheel-well fairing
        nac_profile = [
            # (s, rx, rz, z_center)
            (NACELLE_FRONT_S - 0.02, 0.36, 0.35, z0),         # Spinner backplate mating ring
            (NACELLE_FRONT_S + 0.14, 0.48, 0.43, z0 - 0.02),
            (NACELLE_FRONT_S + 0.38, 0.54, 0.49, z0 - 0.04),
            (NACELLE_FRONT_S + 0.72, NACELLE_RX, NACELLE_RZ, z0 - 0.06),
            (NACELLE_FRONT_S + 1.38, 0.62, NACELLE_RZ, z0 - 0.09),
            (3.15, 0.66, 0.54, z0 - 0.18),                    # Wing LE & front gear door hinge junction
            (4.15, 0.62, 0.54, z0 - 0.28),                    # Main gear bay belly (z down to -1.26, clears GearFront doors)
            (5.15, 0.50, 0.40, z0 - 0.20),                    # Clears stowed main tyre at y=-0.46, z=-0.32
            (5.95, 0.34, 0.24, z0 - 0.20),
            (6.75, 0.18, 0.16, z0 - 0.22),
            (NACELLE_REAR_S, 0.04, 0.06, z0 - 0.22),          # Clean taper into wing TE
        ]
        nac_rings = [
            superellipse_ring(x, _y(st), zc, rx, rz, n_upper=2.3, n_lower=2.7, count=32)
            for st, rx, rz, zc in nac_profile
        ]
        nac = loft(f"Nacelle{side}", nac_rings, exterior, mats["airframe"],
                   cap_start=True, cap_end=True, split_angle_deg=36.0)
        set_part_tag(nac, 2)

        # 2. Iconic Under-Chin Jumo 211F-2 Coolant Radiator Bath (s = 2.92..3.88)
        rad_s0 = 2.92
        rad_profile = [
            # (s, rx, rz, z_center)
            (rad_s0 + 0.00, 0.32, 0.22, z0 - 0.68),  # Front intake mouth
            (rad_s0 + 0.14, 0.41, 0.30, z0 - 0.74),  # Deep boxy radiator bath (bottom ~ -1.48 m!)
            (rad_s0 + 0.44, 0.42, 0.30, z0 - 0.74),
            (rad_s0 + 0.68, 0.38, 0.24, z0 - 0.67),
            (rad_s0 + 0.86, 0.28, 0.16, z0 - 0.59),  # Exit duct throat
            (rad_s0 + 1.02, 0.14, 0.08, z0 - 0.52),  # Faired smoothly into wheel bay belly
        ]
        rad_rings = [
            superellipse_ring(x, _y(st), zc, rx, rz, n_upper=3.0, n_lower=3.6, count=24)
            for st, rx, rz, zc in rad_profile
        ]
        rad_bath = loft(f"ChinRadiator{side}", rad_rings, exterior, mats["airframe"],
                        cap_start=False, cap_end=True, split_angle_deg=40.0)
        set_part_tag(rad_bath, 2)

        # Rolled metallic radiator intake lip, honeycomb core, horizontal splitter & vertical vanes
        lip_rings = [
            superellipse_ring(x, _y(rad_s0 - 0.018), z0 - 0.66, 0.315, 0.215, 3.0, 3.6, 24),
            superellipse_ring(x, _y(rad_s0 + 0.042), z0 - 0.67, 0.342, 0.238, 3.0, 3.6, 24),
            superellipse_ring(x, _y(rad_s0 + 0.082), z0 - 0.67, 0.272, 0.175, 3.0, 3.6, 24),
        ]
        loft(f"RadiatorLip{side}", lip_rings, exterior, mats["metal_hub"],
             cap_start=False, cap_end=False, split_angle_deg=44.0)
        box(f"RadiatorCore{side}", (x, _y(rad_s0 + 0.12), z0 - 0.67),
            (0.48, 0.06, 0.30), exterior, mats["radiator_core"])
        box(f"RadiatorSplitter{side}", (x, _y(rad_s0 + 0.07), z0 - 0.67),
            (0.48, 0.10, 0.016), exterior, mats["metal_strut"])
        for vx in (-0.14, 0.0, 0.14):
            box(f"RadiatorVane{side}_{vx:+.2f}", (x + vx, _y(rad_s0 + 0.08), z0 - 0.67),
                (0.014, 0.08, 0.24), exterior, mats["metal_strut"])
        # Dark recessed exit bore + hinged exit cooling shutter flap
        box(f"RadiatorExitBore{side}", (x, _y(rad_s0 + 0.80), z0 - 0.62),
            (0.50, 0.14, 0.15), exterior, mats["exhaust_bore"])
        box(f"RadiatorShutter{side}", (x, _y(rad_s0 + 0.86), z0 - 0.73),
            (0.52, 0.22, 0.022), exterior, mats["hot_steel"],
            rotation=(math.radians(-14.0), 0.0, 0.0))

        # 3. Port Supercharger Air Intake Scoop tucked on upper-port shoulder of each Jumo 211F-2 cowling
        sc_x = x - (NACELLE_RX * 0.84)
        sc_z = z0 + 0.24
        sc_rings = [
            ellipse_y(sc_x - 0.02, _y(NACELLE_FRONT_S + 0.36), sc_z, 0.062, 0.056, 14),
            ellipse_y(sc_x - 0.03, _y(NACELLE_FRONT_S + 0.56), sc_z, 0.072, 0.064, 14),
            ellipse_y(sc_x - 0.01, _y(NACELLE_FRONT_S + 1.05), sc_z - 0.02, 0.060, 0.054, 14),
            ellipse_y(sc_x + 0.03, _y(NACELLE_FRONT_S + 1.38), sc_z - 0.04, 0.028, 0.030, 14),
        ]
        sc_obj = loft(f"SuperchargerIntake{side}", sc_rings, exterior, mats["airframe"],
                      cap_start=False, cap_end=True, split_angle_deg=44.0)
        set_part_tag(sc_obj, 2)
        clean_tube(f"SuperchargerLip{side}", sc_rings[0] + sc_rings[0][:1],
                   0.010, exterior, mats["metal_hub"], sides=6)
        cylinder(f"SuperchargerBore{side}", (sc_x - 0.03, _y(NACELLE_FRONT_S + 0.39), sc_z),
                 0.052, 0.036, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=12)

        # 4. Shrouded 6-Stack Night Flame-Damping Exhaust Manifolds on BOTH Flanks!
        for f_side, f_tag in ((-1.0, "Port"), (1.0, "Stbd")):
            ex_z = z0 - 0.12
            ex_x = x + f_side * (NACELLE_RX * 0.92)
            # Sheet-metal night flame-damper glare shroud
            shroud_rings = [
                superellipse_ring(ex_x + f_side * 0.024, _y(NACELLE_FRONT_S + 0.34), ex_z, 0.028, 0.042, 2.5, 2.5, 10),
                superellipse_ring(ex_x + f_side * 0.056, _y(NACELLE_FRONT_S + 0.46), ex_z, 0.048, 0.060, 2.8, 2.8, 10),
                superellipse_ring(ex_x + f_side * 0.058, _y(NACELLE_FRONT_S + 1.50), ex_z, 0.050, 0.062, 2.8, 2.8, 10),
                superellipse_ring(ex_x + f_side * 0.026, _y(NACELLE_FRONT_S + 1.62), ex_z, 0.030, 0.040, 2.5, 2.5, 10),
            ]
            loft(f"ExhaustShroud{side}{f_tag}", shroud_rings, exterior, mats["exhaust"],
                 cap_start=True, cap_end=True, split_angle_deg=44.0)
            box(f"ExhaustPlate{side}{f_tag}", (ex_x + f_side * 0.012, _y(NACELLE_FRONT_S + 0.98), ex_z),
                (0.018, 1.24, 0.125), exterior, mats["hot_steel"])
            for si in range(6):
                st_e = NACELLE_FRONT_S + 0.48 + si * 0.195
                p0 = (ex_x + f_side * 0.022, _y(st_e), ex_z - 0.016)
                p1 = (ex_x + f_side * 0.088, _y(st_e + 0.085), ex_z - 0.048)
                cylinder_between(f"ExhaustStub{side}{f_tag}_{si}", p0, p1, 0.022,
                                 exterior, mats["exhaust"], vertices=7)
                cylinder(f"ExhaustBore{side}{f_tag}_{si}", p1, 0.015, 0.014,
                         exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=6)

        # 5. Twin 3-Blade Broad-Chord VDM 11-120 Variable-Pitch Propellers (PropellerL/R)
        prop = empty(f"Propeller{side}", (x, _y(PROP_S), z0), exterior)

        # Long parabolic RLM 70 spinner (NO "Blades" in name -> visible in silhouette!)
        spin_rings = [
            ellipse_y(x, _y(st_sp), z0, r_sp, r_sp, 24)
            for st_sp, r_sp in (
                (SPINNER_TIP_S, 0.025),
                (SPINNER_TIP_S + 0.07, 0.140),
                (SPINNER_TIP_S + 0.16, 0.240),
                (SPINNER_TIP_S + 0.28, 0.315),
                (SPINNER_TIP_S + 0.40, 0.358),
                (NACELLE_FRONT_S - 0.025, 0.376),
            )
        ]
        spinner = loft(f"Spinner{side}", spin_rings, exterior, mats["spinner"],
                       cap_start=True, cap_end=True, split_angle_deg=45.0)
        parent_keep(spinner, prop)

        # Brushed aluminum spinner backplate ring
        backplate = cylinder(f"SpinnerBackplate{side}", (x, _y(NACELLE_FRONT_S - 0.022), z0),
                             0.380, 0.022, exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=24)
        parent_keep(backplate, prop)

        # 3 broad-chord VDM 11-120 paddle blades + machined root pitch cuffs
        blade_sec = (
            (-0.50, 0.00), (-0.34, 0.42), (-0.08, 0.50), (0.22, 0.40), (0.46, 0.14),
            (0.50, 0.00), (0.44, -0.14), (0.14, -0.34), (-0.18, -0.38), (-0.40, -0.28),
        )
        blade_stations = (
            (0.24, 0.150, 46.0, 0.062),
            (0.46, 0.255, 39.0, 0.050),
            (0.78, 0.335, 32.0, 0.040),
            (1.14, 0.345, 25.5, 0.032),
            (1.44, 0.295, 21.0, 0.024),
            (1.62, 0.215, 18.5, 0.018),
            (1.71, 0.125, 17.0, 0.014),
            (PROP_RADIUS, 0.050, 16.0, 0.009),
        )
        blade_meshes = []
        cuff_meshes = []
        for j in range(3):
            theta = math.pi * 0.5 + j * math.tau / 3.0 + math.radians(18.0)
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
                        _y(PROP_S) + cdir[1] * chord * sc + hdir[1] * thick * sh,
                        cz + cdir[2] * chord * sc + hdir[2] * thick * sh,
                    )
                    for sc, sh in blade_sec
                ])
            blade = loft(
                f"PropellerBlades{side}_{j}", b_rings, exterior, mats["prop_blade"],
                cap_start=True, cap_end=True, split_angle_deg=48.0,
            )
            blade_meshes.append(blade)
            cuff = cylinder_between(
                f"PropellerBladesCuff{side}_{j}",
                (x + rx * 0.20, _y(PROP_S), z0 + rz * 0.20),
                (x + rx * 0.34, _y(PROP_S), z0 + rz * 0.34),
                0.062, exterior, mats["metal_strut"], vertices=10,
            )
            cuff_meshes.append(cuff)

        parent_keep(join_meshes(f"PropellerBlades{side}", blade_meshes, exterior), prop)
        parent_keep(join_meshes(f"PropellerBladesCuffs{side}", cuff_meshes, exterior), prop)


# ---------------------------------------------------------------------------
# Articulated Twin-Oleo Main Undercarriage & Tailwheel (Exact Ground Contacts)
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    """Articulated He 111 H-16 main undercarriage (GearMainL/R, exact bottom -2.880 m)
    and tailwheel (GearTail, exact bottom -1.380 m).
    """
    for side_sign, suffix in ((-1.0, "L"), (1.0, "R")):
        tag = f"Main{suffix}"
        x = side_sign * MAIN_GEAR_X
        wy = _y(MAIN_WHEEL_S)
        top_z = -1.04
        radius = MAIN_WHEEL_RADIUS  # 0.55 m -> bottom at EXACT -2.880 m!
        width = 0.34
        axle_z = MAIN_AXLE_Z  # -2.330 m
        node = empty(f"Gear{tag}", (x, wy + 0.16, top_z), exterior)

        # Dark recessed wheel-well cavity liner inside nacelle belly (static, tucked inside nacelle)
        box(f"NacelleWell{tag}", (x, wy - 0.55, top_z + 0.08), (0.78, 1.75, 0.14),
            exterior, mats["exhaust_bore"])

        strut_parts = []
        chrome_parts = []
        hub_parts = []
        dark_parts = []

        # Upper trunnion cross-beam & mid cross-brace
        strut_parts.append(cylinder(f"GearTrunnion{tag}", (x, wy + 0.12, top_z),
                                    0.062, 0.58, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12))
        strut_parts.append(cylinder(f"GearCrossBeam{tag}", (x, wy + 0.04, -1.66),
                                    0.038, 0.48, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))

        # Twin oleo struts + collars + chrome pistons + aft folding retraction drag struts
        for delta in (-0.23, 0.23):
            p_top = (x + delta, wy + 0.12, top_z)
            p_mid = (x + delta * 0.92, wy + 0.04, -1.82)
            p_bot = (x + delta * 0.86, wy, axle_z)
            strut_parts.append(cylinder_between(f"GearOleo{tag}_{delta:+.2f}", p_top, p_mid,
                                                0.066, exterior, mats["metal_strut"], vertices=14))
            hub_parts.append(cylinder(f"GearCollar{tag}_{delta:+.2f}", p_mid, 0.080, 0.075,
                                      exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=12))
            chrome_parts.append(cylinder_between(f"GearPiston{tag}_{delta:+.2f}", p_mid, p_bot,
                                                 0.046, exterior, mats["chrome"], vertices=12))
            # Aft folding retraction drag brace
            strut_parts.append(cylinder_between(
                f"GearRetractStrut{tag}_{delta:+.2f}",
                (x + delta * 0.88, wy - 0.92, top_z + 0.04),
                (x + delta * 0.92, wy + 0.04, -1.72),
                0.034, exterior, mats["metal_strut"], vertices=10,
            ))

        # Diagonal X-bracing between twin oleos + hinged torque scissor links
        strut_parts.append(cylinder_between(
            f"GearDiagA{tag}", (x - 0.21, wy + 0.09, -1.20), (x + 0.20, wy + 0.05, -1.68),
            0.022, exterior, mats["metal_strut"], vertices=8,
        ))
        strut_parts.append(cylinder_between(
            f"GearDiagB{tag}", (x + 0.21, wy + 0.09, -1.20), (x - 0.20, wy + 0.05, -1.68),
            0.022, exterior, mats["metal_strut"], vertices=8,
        ))
        knee = (x + 0.20, wy - 0.24, -2.06)
        strut_parts.append(cylinder_between(f"GearScissorUp{tag}", (x + 0.20, wy + 0.03, -1.84), knee,
                                            0.018, exterior, mats["metal_strut"], vertices=8))
        strut_parts.append(cylinder_between(f"GearScissorLo{tag}", knee, (x + 0.19, wy - 0.02, -2.28),
                                            0.018, exterior, mats["metal_strut"], vertices=8))
        hub_parts.append(cylinder(f"GearScissorPin{tag}", knee, 0.024, 0.068,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=8))

        # Curved sheet-metal mudguard fairing over the upper-aft main tyre arc!
        mg_rings = []
        for a_deg in range(40, 155, 18):
            a = math.radians(a_deg)
            r_mg = radius + 0.048
            cy = wy + r_mg * math.cos(a)
            cz = axle_z + r_mg * math.sin(a)
            mg_rings.append([
                (x - 0.17, cy, cz),
                (x + 0.17, cy, cz),
                (x + 0.17, cy - 0.014 * math.cos(a), cz - 0.014 * math.sin(a)),
                (x - 0.17, cy - 0.014 * math.cos(a), cz - 0.014 * math.sin(a)),
            ])
        strut_parts.append(loft(f"GearMudguard{tag}", mg_rings, exterior, mats["metal_strut"],
                                cap_start=True, cap_end=True, split_angle_deg=45.0))

        # Flexible hydraulic brake line routed down inboard oleo leg
        dark_parts.append(clean_tube(
            f"GearBrakeLine{tag}",
            [
                (x - side_sign * 0.25, wy + 0.09, -1.16),
                (x - side_sign * 0.26, wy + 0.06, -1.60),
                (x - side_sign * 0.25, wy + 0.04, -1.98),
                (x - side_sign * 0.20, wy + 0.00, axle_z),
            ],
            0.011, exterior, mats["dark"], sides=6,
        ))

        # Axle, cast bolted hub (8 bolts per side), hubcap & brake drum
        hub_parts.append(cylinder(f"GearAxle{tag}", (x, wy, axle_z), 0.056, width * 1.48,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14))
        hub_parts.append(cylinder(f"GearHub{tag}", (x, wy, axle_z), radius * 0.48, width * 0.94,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=22))
        strut_parts.append(cylinder(f"GearHubCap{tag}", (x, wy, axle_z), radius * 0.22, width * 1.08,
                                    exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=14))
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                dark_parts.append(cylinder(
                    f"GearBolt{tag}_{bi}_{fs:+.0f}",
                    (x + fs * width * 0.48, wy + 0.18 * math.cos(ba), axle_z + 0.18 * math.sin(ba)),
                    0.016, 0.022, exterior, mats["dark"], axis=(1, 0, 0), vertices=6,
                ))

        # Contoured Continental bomber tyre (EXACT radius 0.550 m -> bottom at -2.880 m!)
        tyre = contoured_tyre(f"GearWheel{suffix}", (x, wy, axle_z), radius, width,
                              exterior, mats["tyre"], radial_seg=32)

        # Twin open hinged nacelle wheel-well bay doors (RLM 22 outside, RLM 02 inside!)
        door_meshes = []
        for ds, dlbl in ((-1.0, "In"), (1.0, "Out")):
            door = box(
                f"GearBayDoor{tag}{dlbl}",
                (x + ds * 0.42, wy - 0.46, top_z - 0.18),
                (0.024, 1.64, 0.36),
                exterior,
                mats["airframe"],
                rotation=(0.0, ds * math.radians(-8.0), 0.0),
            )
            set_part_tag(door, 6)
            door_meshes.append(door)

        parent_keep(maybe_join(f"GearStruts{tag}", strut_parts, exterior), node)
        parent_keep(maybe_join(f"GearChrome{tag}", chrome_parts, exterior), node)
        parent_keep(maybe_join(f"GearHubs{tag}", hub_parts, exterior), node)
        parent_keep(maybe_join(f"GearDetail{tag}", dark_parts, exterior), node)
        parent_keep(tyre, node)
        parent_keep(maybe_join(f"GearDoors{tag}", door_meshes, exterior), node)

    # --- Tailwheel (GearTail, EXACT contact at -1.380 m!) ---
    ty = _y(TAIL_WHEEL_S)
    t_top = -0.52
    t_rad = TAIL_WHEEL_RADIUS  # 0.23 m
    t_wid = 0.18
    t_axle = TAIL_AXLE_Z  # -1.150 m -> bottom at EXACT -1.380 m!
    tail_node = empty("GearTail", (0.0, ty + 0.10, t_top), exterior)

    t_struts = []
    t_chrome = []
    t_hubs = []

    t_struts.append(cylinder_between("GearTailOleo", (0.0, ty + 0.14, t_top), (0.0, ty + 0.06, -0.88),
                                     0.044, exterior, mats["metal_strut"], vertices=12))
    t_hubs.append(cylinder("GearTailCollar", (0.0, ty + 0.06, -0.88), 0.056, 0.050,
                           exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=10))
    t_chrome.append(cylinder_between("GearTailPiston", (0.0, ty + 0.06, -0.88), (0.0, ty + 0.02, -1.00),
                                     0.032, exterior, mats["chrome"], vertices=10))
    t_struts.append(box("GearTailCrown", (0.0, ty + 0.01, -1.00), (0.24, 0.075, 0.045),
                        exterior, mats["metal_strut"]))
    for fx in (-0.115, 0.115):
        t_struts.append(cylinder_between(f"GearTailFork_{fx:+.2f}", (fx, ty + 0.01, -1.00),
                                         (fx, ty, t_axle), 0.020, exterior, mats["metal_strut"], vertices=8))
    t_struts.append(cylinder_between("GearTailBrace", (0.0, ty + 0.42, t_top + 0.04),
                                     (0.0, ty + 0.08, -0.84), 0.024, exterior, mats["metal_strut"], vertices=8))
    t_hubs.append(cylinder("GearTailAxle", (0.0, ty, t_axle), 0.026, 0.25,
                           exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=10))
    t_hubs.append(cylinder("GearTailHub", (0.0, ty, t_axle), t_rad * 0.52, t_wid * 0.96,
                           exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=16))
    t_struts.append(cylinder("GearTailHubCap", (0.0, ty, t_axle), t_rad * 0.24, t_wid * 1.10,
                             exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))
    t_tyre = contoured_tyre("GearTailWheel", (0.0, ty, t_axle), t_rad, t_wid,
                            exterior, mats["tyre"], radial_seg=24)

    parent_keep(maybe_join("GearStrutsTail", t_struts, exterior), tail_node)
    parent_keep(maybe_join("GearChromeTail", t_chrome, exterior), tail_node)
    parent_keep(maybe_join("GearHubsTail", t_hubs, exterior), tail_node)
    parent_keep(t_tyre, tail_node)


# ---------------------------------------------------------------------------
# Exterior Details: DF Loop Fairing, Antenna Mast, HF Wires, Pitot & Nav Lights
# ---------------------------------------------------------------------------


def build_details(exterior, mats):
    # 1. Dorsal PeilG V / PR 16 DF Loop Fairing (sleek teardrop blister at s = 6.95)
    df_y = _y(6.95)
    _, df_top, _, _ = fuselage_station_at(df_y)
    cylinder("DFLoopPedestal", (0.0, df_y, df_top + 0.005), 0.036, 0.05,
             exterior, mats["metal_strut"], vertices=10)
    loft(
        "DFLoopFairing",
        [
            ellipse_y(0.0, _y(s_d), df_top + 0.065, r, r * 0.48, 14)
            for s_d, r in ((6.70, 0.012), (6.86, 0.105), (7.04, 0.110), (7.26, 0.014))
        ],
        exterior, mats["metal_hub"], split_angle_deg=44.0,
    )

    # Streamlined ventral semi-retractable tailwheel housing blister (s = 14.12..14.66)
    tw_rings = [
        superellipse_ring(0.0, _y(st_w), zc_w, rx_w, rz_w, 2.2, 2.4, 14)
        for st_w, rx_w, rz_w, zc_w in (
            (14.10, 0.04, 0.05, -0.66),
            (14.28, 0.10, 0.14, -0.72),
            (14.48, 0.10, 0.14, -0.70),
            (14.66, 0.04, 0.05, -0.58),
        )
    ]
    tw_blister = loft("TailwheelFairing", tw_rings, exterior, mats["airframe"],
                      cap_start=True, cap_end=True, split_angle_deg=40.0)
    set_part_tag(tw_blister, 7)

    # 2. Dorsal HF Antenna Mast (s = 8.05 -> y = -3.245 m, matching FM 30-30 p. 124!)
    my = _y(8.05)
    _, m_top, _, _ = fuselage_station_at(my)
    mast_top = (0.0, my - 0.03, m_top + 0.84)
    mast_obj = cylinder_between("AntennaMast", (0.0, my, m_top - 0.02), mast_top,
                                0.020, exterior, mats["metal_strut"], vertices=8)
    mast_obj["he111_hardware_strut"] = 1
    # Tensioned HF antenna wire from mast top cleanly to vertical fin upper leading edge (routed to ExteriorHardware)
    fin_wire_pt = (0.0, _y(14.35), 2.12)
    wire_main = clean_tube("AntennaWireMain", [mast_top, (0.0, _y(11.2), 1.90), fin_wire_pt],
                           0.0045, exterior, mats["dark"], sides=5)
    wire_main["he111_hardware"] = 1
    # Lead-in insulator drop wire to fuselage radio bay
    wire_lead = clean_tube("AntennaWireLeadIn", [(0.0, _y(9.4), 1.78), (0.0, _y(9.55), 0.72)],
                           0.0040, exterior, mats["dark"], sides=5)
    wire_lead["he111_hardware"] = 1

    # 3. Port Wing Leading-Edge Pitot Probe (x = -7.42 m, matching FM 30-30 plan spike!)
    px = -7.42
    _, _, le_p, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("PitotBase", (px, le_p - 0.04, pz - 0.02), (px, le_p + 0.42, pz - 0.02),
                     0.013, exterior, mats["metal_hub"], vertices=8)
    cylinder_between("PitotTip", (px, le_p + 0.40, pz - 0.02), (px, le_p + 0.72, pz - 0.02),
                     0.008, exterior, mats["chrome"], vertices=8)
    # Forward nose pitot / temperature probe on port lower nose
    cylinder_between("NoseProbe", (-0.42, _y(0.75), -0.34), (-0.48, _y(0.45), -0.34),
                     0.008, exterior, mats["chrome"], vertices=6)

    # 4. Wingtip Navigation Lights (port red, starboard green) & Tail White Position Light
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * (SPAN_HALF - 0.14)
        tle, _ = WING.edges(tx)
        tz = wing_z(tx)
        cylinder(f"NavLight{side}", (tx, tle - 0.14, tz), 0.022, 0.050,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    cylinder("TailLight", (0.0, _y(16.12), 0.44), 0.020, 0.036,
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
        print(f"[he111-h16] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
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
    paint_path = str(texture_dir / "he111-h16_paint_albedo.png")
    normal_path = str(texture_dir / "he111-h16_camo_normal.png")
    orm_path = str(texture_dir / "he111-h16_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.16, 0.18, 0.14, 1.0]),
            (normal_path, [0.5, 0.5, 1.0, 1.0]),
            (orm_path, [1.0, 0.72, 0.04, 1.0]),
        ):
            if not os.path.exists(path):
                img = bpy.data.images.new(os.path.basename(path), 8, 8)
                img.pixels = rgba * 64
                img.filepath_raw = path
                img.file_format = "PNG"
                img.save()

    skin_mat = (
        material("airframe", (0.18, 0.20, 0.15), roughness=0.68, metallic=0.05)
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
        "metal_strut": material("metal_strut", (0.24, 0.25, 0.22), roughness=0.46, metallic=0.55),  # RLM 02/steel
        "metal_hub": material("metal_hub", (0.48, 0.50, 0.52), roughness=0.32, metallic=0.80),
        "chrome": material("chrome", (0.82, 0.84, 0.86), roughness=0.11, metallic=0.96),
        "hot_steel": material("hot_steel", (0.115, 0.082, 0.068), roughness=0.48, metallic=0.76),
        "exhaust": material("exhaust", (0.085, 0.060, 0.048), roughness=0.66, metallic=0.46),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "radiator_core": material("radiator_core", (0.038, 0.040, 0.036), roughness=0.68, metallic=0.44),
        "gun_metal": material("gun_metal", (0.058, 0.062, 0.068), roughness=0.36, metallic=0.84),
        "spinner": material("spinner", (0.038, 0.044, 0.036), roughness=0.46, metallic=0.14),       # RLM 70
        "prop_blade": material("prop_blade", (0.032, 0.038, 0.030), roughness=0.42, metallic=0.14), # RLM 70
        "frame": material("frame", (0.048, 0.054, 0.046), roughness=0.56, metallic=0.22),           # RLM 70/66 frames
        "dark": material("dark", (0.022, 0.023, 0.025), roughness=0.74, metallic=0.16),
        "tyre": material("tyre", (0.026, 0.026, 0.028), roughness=0.88, metallic=0.0),
        "window": material("window", (0.028, 0.048, 0.058), roughness=0.16, metallic=0.14, alpha=0.76, double_sided=True),
        "glass": material("perspex", (0.28, 0.42, 0.46), roughness=0.05, metallic=0.08, alpha=0.26, double_sided=True),
        "glass_clear": material("optical_glass", (0.36, 0.50, 0.54), roughness=0.04, metallic=0.10, alpha=0.20, double_sided=True),
        "interior": material("interior", (0.058, 0.062, 0.066), roughness=0.76, metallic=0.08, double_sided=True),  # RLM 66
        "cockpit_dark": material("cockpit_dark", (0.018, 0.019, 0.021), roughness=0.82, metallic=0.06, double_sided=True),
        "leather": material("leather", (0.095, 0.044, 0.024), roughness=0.64, metallic=0.02),
        "pilot_jacket": material("pilot_jacket", (0.055, 0.064, 0.082), roughness=0.74, metallic=0.0),  # Luftwaffe blue-grey
        "pilot_mae_west": material("pilot_mae_west", (0.62, 0.46, 0.11), roughness=0.76, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.44, 0.28, 0.20), roughness=0.62, metallic=0.0),
        "port_lens": material("port_lens", (0.45, 0.015, 0.012), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.014, 0.32, 0.10), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.86, 0.85, 0.78), roughness=0.12, metallic=0.10),
    }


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
            "ExteriorTurretYaw", "ExteriorTurretPitch", "ExteriorHideCap",
        ))
        for part in descendants(obj)
    }

    # Route aerial wires & dorsal mast into Hardware groups (excluded from main silhouette, 1 material slot each)
    for hw_name, prop_key in (("ExteriorHardware", "he111_hardware"), ("ExteriorHardwareStrut", "he111_hardware_strut")):
        hw_parts = [obj for obj in collection_objects(exterior) if obj.type == "MESH" and obj not in protected and obj.get(prop_key) == 1]
        if hw_parts:
            hw_joined = hw_parts[0] if len(hw_parts) == 1 else join_meshes(hw_name, hw_parts, exterior)
            hw_joined.name = hw_name
            protected.add(hw_joined)
            bpy.ops.object.select_all(action="DESELECT")
            hw_joined.select_set(True)
            bpy.context.view_layer.objects.active = hw_joined
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    groups = [
        ("ExteriorSkin", mats["airframe"]),
        ("ExteriorGlass", mats["glass"]),
        ("ExteriorOpticalGlass", mats["glass_clear"]),
        ("ExteriorWindow", mats["window"]),
        ("ExteriorFrame", mats["frame"]),
        ("ExteriorMetalStrut", mats["metal_strut"]),
        ("ExteriorMetalHub", mats["metal_hub"]),
        ("ExteriorChrome", mats["chrome"]),
        ("ExteriorHotSteel", mats["hot_steel"]),
        ("ExteriorExhaust", mats["exhaust"]),
        ("ExteriorExhaustBore", mats["exhaust_bore"]),
        ("ExteriorRadiator", mats["radiator_core"]),
        ("ExteriorGunMetal", mats["gun_metal"]),
        ("ExteriorDark", mats["dark"]),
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


def print_bounds(exterior):
    bpy.context.view_layer.update()
    for obj in collection_objects(exterior):
        if obj.type != "MESH" or not obj.name.startswith((
            "Fuselage", "Wing", "Tailplane", "Fin", "Rudder", "Nacelle", "ChinRadiator",
            "Bugkanzel", "Bola", "Dorsal", "GearWheel", "GearTailWheel",
        )):
            continue
        coords = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        print(f"BOUNDS {obj.name} XYZ: " + " / ".join(
            f"{min(p[i] for p in coords):.3f}..{max(p[i] for p in coords):.3f}"
            for i in range(3)
        ))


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

    build_fuselage_and_glazing(exterior, mats)
    build_surfaces(exterior, mats)
    build_engines(exterior, mats)
    build_gear(exterior, mats)
    build_details(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(3.4), 1.1), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    if os.getenv("HE111_BOUNDS") == "1":
        print_bounds(exterior)

    consolidate(exterior, mats)
    objects = collection_objects(exterior)
    painted = textured_objects(objects, "airframe")

    if not fast:
        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in objects if obj.type == "MESH" and obj not in painted]
        assign_fast_uvs(others)

        ao_path = str(textures / "he111-h16_camo_ao.png")
        reuse_skin = (
            os.getenv("REUSE_EXISTING_SKIN") == "1"
            and all((textures / fn).is_file() for fn in (
                "he111-h16_paint_albedo.png", "he111-h16_camo_normal.png", "he111-h16_camo_orm.png", "he111-h16_camo_ao.png"
            ))
        )
        if not reuse_skin:
            cache_dir = os.path.expanduser("~/.cache/iron-skies/he111-h16-exterior-pbr/skin_bake")
            os.makedirs(cache_dir, exist_ok=True)

            bake_atlas_ao(painted, ao_path, size=2048)
            shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
            bake_geometry_buffers(painted, cache_dir, size=4096)

            subprocess.run(
                [
                    "python3",
                    str(Path(__file__).resolve().parent / "build_he111_skin.py"),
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
    bpy.context.scene["display_name"] = "Heinkel He 111 H-16"
    bpy.context.scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    bpy.context.scene["model_variant"] = (
        "He 111 H-16 A1+AF (KG 53 'Legion Condor', mid-1944 Night Scheme, Protected ADR-0015)"
    )
    from fix_flap_protrusions import repair_scene as repair_flap_protrusions  # noqa: E402
    repair_flap_protrusions(ID)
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
