"""Build the Messerschmitt Bf 110 G-4/R6 night fighter (4K PBR showcase exterior, Protected ADR-0015).

Shape source: public-domain 1943 U.S. Navy Naval Aviation News three-view
(`art/aircraft/bf110-g4/blueprint.json`, `profiles.json`).
Airframe identity (matching `art/aircraft/bf110-g4/scheme.json`):
    Messerschmitt Bf 110 G-4/R6, W.Nr. 730301, coded D5+RL, 1./NJG 3,
    Grove (Karup), Denmark, May 1945 (overall RLM 76 Lichtblau with soft sprayed
    RLM 74/75 upper night-fighter mottle, non-mirrored D5+RL fuselage codes,
    730301 on outer twin fins, no tail swastika). 100% original geometry &
    procedural 4K PBR textures via `build_bf110_g4_skin.py`.

CRITICAL HERO-COCKPIT COMPATIBILITY CONTRACT:
    `bf110-g4_cockpit.glb` is geometry-fitted to `ExteriorStatic` (`canopy_objects`,
    `hull_objects`, `intrusion_objects`), and `AircraftVisual.cs` cuts away the
    cockpit greenhouse (`glass`, `frame`, and `airframe` crown/wing carry-through
    in mesh-local coordinates) directly on `ExteriorStatic` in cockpit view.
    Therefore:
    1. `ExteriorStatic` preserves the EXACT 30-segment fuselage rings
       (`stations(0.02, FUSELAGE_END_S, 0.16)`), the EXACT `Canopy` (`glass`)
       envelope & coordinates, and canopy framing (`frame`).
    2. Exterior-only cockpit interior (RLM 66 deck liner, instrument coaming,
       Revi 16B sight, radar/radio racks, seated Luftwaffe pilot & bordfunker
       figures) is placed under `CanopyFrameLegacy`, which `AircraftVisual.cs`
       automatically hides whenever the 3D hero cockpit is active.
    3. All 45 existing contract/animated nodes (`AileronL/R`, `FlapL/R`,
       `ElevatorL/R`, `Rudder`, `RudderL/R`, `PropellerL/R`, `PropellerBladesL/R`,
       `GearMainL/R`, `GearLegL/R`, `GearAxleL/R`, `GearWheelL/R`, `GearHubL/R`,
       `GearTail`, `GearTailLeg`, `GearTailWheel`, `Radar`, `RadarDipole*`,
       `RadarMast*`, `RadarStrut*`, `ExteriorStatic`, `DamageSmokeAnchor`)
       are preserved with exact names and hierarchy.

Blender frame: +Y nose, +Z up, +X starboard, metres, origin at sim CoG.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_bf110.py

Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_bf110.py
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

from aircraft_blueprint import (  # noqa: E402
    Blueprint,
    Curve,
    Planform,
    egg_section,
    smooth,
    span_stations,
)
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
)
from aircraft_paint import atlas_unwrap, bake_atlas_ao, textured_objects  # noqa: E402


# ---------------------------------------------------------------------------
# Dimensions & Blueprint Curves (EXACT match to hero cockpit & profiles.json)
# ---------------------------------------------------------------------------

ID = "bf110-g4"
SPAN = 16.27
SPAN_HALF = SPAN / 2.0
LENGTH = 12.07  # airframe; 13.05 m over the FuG 220b SN-2 array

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
# tail (forward -7.20 m, z down 0.50). Visual wheels sit on the exact line.
MAIN_WHEEL_S = 3.35
MAIN_WHEEL_R = 0.33
TAIL_WHEEL_S = 11.20
TAIL_WHEEL_R = 0.17


def ground_z(y: float) -> float:
    """Model Z of the wheel bottom at a Blender Y station (linear ground line)."""
    main_y = _y(MAIN_WHEEL_S)
    tail_y = _y(TAIL_WHEEL_S)
    return -1.75 + (y - main_y) * (-0.50 + 1.75) / (tail_y - main_y)


NOSE_END_S = 2.02        # windscreen base / canopy front
WS_FOOT_S = 2.02
WS_BOW_S = 2.40
WS_FOOT_Y = NOSE_Y - WS_FOOT_S   # 1.980
WS_BOW_Y = NOSE_Y - WS_BOW_S     # 1.600
WS_FL = (-0.235, WS_FOOT_Y, 0.745)
WS_FR = (+0.235, WS_FOOT_Y, 0.745)
WS_BL = (-0.190, WS_BOW_Y, 1.020)
WS_BR = (+0.190, WS_BOW_Y, 1.020)
CANOPY_END_S = 5.45
FIN_LE_S = 10.35
RUDDER_HINGE_S = 11.71
FUSELAGE_END_S = 12.02
NACELLE_X = 2.42
NACELLE_Z = 0.00
SPINNER_TIP_S = 0.90
PROP_S = 1.42
PROP_RADIUS = 1.70

WING_ROOT_X = 0.55
WING_Z0 = 0.30
WING_DIHEDRAL = math.radians(2.5)
WING_ROOT_THICKNESS = 0.155
WING_TIP_THICKNESS = 0.10

TAIL_ROOT_X = 0.35
TAIL_SPAN_HALF = 2.33
TAIL_Z0 = 0.60
TAIL_THICKNESS = 0.09

FIN_ROOT_Z = 0.55
FIN_MID_X = TAIL_SPAN_HALF - 0.05
FIN_SECTION_RATIO = 0.10
FIN_HINGE_FRACTION = 0.70

# MUST remain 30 to preserve bit-for-bit ExteriorStatic ring meridians for bf110-g4_cockpit.glb!
FUSELAGE_SEGMENTS = 30
CANOPY_WIDTH = 0.42

DRAWING_TOP = Curve(BP.side_top_samples())

FUSELAGE_TOP = Curve(
    BP.side_top_samples(),
    windows=[(_y(0.05), _y(CANOPY_END_S)), (_y(6.00), _y(FUSELAGE_END_S + 0.1))],
    anchors=[
        (_y(0.05), 0.240), (_y(0.25), 0.375), (_y(0.50), 0.475), (_y(0.80), 0.555),
        (_y(1.20), 0.630), (_y(1.60), 0.672), (_y(2.00), 0.768),
        (_y(3.0), 0.78), (_y(4.0), 0.79), (_y(5.0), 0.79),
        (_y(CANOPY_END_S), 0.832),
        (_y(6.00), 0.818), (_y(6.50), 0.800), (_y(7.00), 0.782), (_y(8.00), 0.770),
        (_y(9.00), 0.754), (_y(9.50), 0.744), (_y(10.00), 0.732), (_y(10.50), 0.722),
        (_y(11.00), 0.700), (_y(11.70), 0.675), (_y(FUSELAGE_END_S), 0.640),
    ],
)
FUSELAGE_BOTTOM = Curve(
    BP.side_bottom_samples(),
    windows=[(_y(0.92), _y(5.60)), (_y(6.00), _y(FUSELAGE_END_S + 0.1))],
    anchors=[
        (_y(0.92), -0.45), (_y(1.5), -0.48), (_y(2.2), -0.50),
        (_y(3.0), -0.47), (_y(4.0), -0.44), (_y(5.0), -0.415),
        (_y(5.45), -0.412), (_y(5.6), -0.395),
        (_y(6.00), -0.355), (_y(6.50), -0.320), (_y(7.00), -0.295), (_y(7.50), -0.245),
        (_y(8.00), -0.220), (_y(8.50), -0.185), (_y(9.00), -0.130), (_y(9.50), -0.072),
        (_y(10.00), -0.015), (_y(10.50), 0.012), (_y(11.00), 0.082), (_y(11.55), 0.160),
        (_y(11.80), 0.170), (_y(FUSELAGE_END_S), 0.260),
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


# ---------------------------------------------------------------------------
# Shared Geometry Helpers
# ---------------------------------------------------------------------------


def stations(s0: float, s1: float, step: float) -> list[float]:
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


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


def maybe_join(name: str, parts: list[bpy.types.Object], collection) -> bpy.types.Object:
    if len(parts) == 1:
        parts[0].name = name
        return parts[0]
    return join_meshes(name, parts, collection)


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Tag all corners with part_tag = (tag_id / 10.0, 1.0, 0.0, 1.0) for 4K skin bake.

    Tag map:
        0 = Fuselage
        1 = Fixed Wing
        2 = Engine Nacelles, Chin Oil Coolers, Supercharger Scoops & Underwing Radiators
        3 = Horizontal Tailplane
        4 = Twin Vertical Fins
        5 = Control Surfaces (Ailerons, Flaps, Elevators, Twin Rudders)
        6 = Gear Bay Doors & Wing-Root Fairings
    """
    if obj.type != "MESH":
        return
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * len(attr.data))


def clean_tube(name: str, points, radius: float, collection, mat, sides: int = 8):
    """Lightweight smooth multi-segment circular tube along a 3D polyline."""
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


def superellipse_ring(
    x: float,
    yy: float,
    zc: float,
    rx: float,
    rz: float,
    n_upper: float = 2.4,
    n_lower: float = 2.6,
    count: int = 24,
):
    pts = []
    for i in range(count):
        ang = math.tau * i / count
        c, sn = math.cos(ang), math.sin(ang)
        n = n_upper if sn >= 0.0 else n_lower
        p = 2.0 / n
        pts.append((
            x + rx * math.copysign(abs(c) ** p, c),
            yy,
            zc + rz * math.copysign(abs(sn) ** p, sn),
        ))
    return pts


def contoured_tyre(
    name: str,
    center,
    radius: float,
    width: float,
    collection,
    mat,
    radial_seg: int = 32,
    diamond_tread: bool = True,
):
    """Contoured aircraft tyre loft with exact outer radius for ground contact."""
    cx, cy, cz = center
    hw = width * 0.5
    r_rim = radius * 0.45
    r_sh = radius * 0.88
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
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.08)
    return width, top, bottom, bottom + 0.52 * (top - bottom)


def fuselage_n_upper(y: float) -> float:
    """Slab-sided upper fuselage shoulder factor along the cockpit tub (s = 1.60..5.20)."""
    s = NOSE_Y - y
    if s <= 1.25 or s >= 5.75:
        return 2.30
    if s < 1.95:
        t = (s - 1.25) / 0.70
        return 2.30 + (4.80 - 2.30) * (3.0 * t * t - 2.0 * t * t * t)
    if s > 4.95:
        t = (5.75 - s) / 0.80
        return 2.30 + (4.80 - 2.30) * (3.0 * t * t - 2.0 * t * t * t)
    return 4.80


def section_ring(y: float, scale: float = 1.0, count: int = FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(
        y,
        width * scale,
        mid + (top - mid) * scale,
        mid - (mid - bottom) * scale,
        count=count,
        breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
        n_upper=fuselage_n_upper(y),
        n_lower=2.45,
    )


def fuselage_surface_point(y: float, angle: float, offset: float = 1.003):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = fuselage_n_upper(y) if sn >= 0.0 else 2.45
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(sn) ** power, sn)
    return x, y, z


def fuselage_side_x(y: float, z: float, side: float, offset: float = 0.005) -> float:
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = fuselage_n_upper(y), max(1e-6, z_top - mid)
    else:
        n, radius = 2.45, max(1e-6, mid - z_bottom)
    t = min(0.99, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t ** n) ** (1.0 / n))
    return side * (x + offset)


# ---------------------------------------------------------------------------
# Fuselage, Hero-Compatible Greenhouse Canopy & Exterior-Only Crew Interior
# ---------------------------------------------------------------------------


def canopy_top(st: float) -> float:
    if st <= WS_BOW_S:
        f = max(0.0, min(1.0, (st - WS_FOOT_S) / max(WS_BOW_S - WS_FOOT_S, 1e-6)))
        return WS_FR[2] + (WS_BR[2] - WS_FR[2]) * f
    top = float(DRAWING_TOP(_y(st)))
    if st < 2.95:
        f = (st - WS_BOW_S) / (2.95 - WS_BOW_S)
        s_t = 3.0 * f * f - 2.0 * f * f * f
        top = WS_BR[2] + (max(1.045, float(DRAWING_TOP(_y(2.95)))) - WS_BR[2]) * s_t
    elif st <= 3.65:
        top = max(top, 1.045)
    if st > 5.05:
        spine = float(FUSELAGE_TOP(_y(st)))
        f = min(1.0, (st - 5.05) / (CANOPY_END_S - 5.05))
        top = top + (spine - top) * f
    return top


def canopy_base(st: float) -> float:
    return float(FUSELAGE_TOP(_y(st))) - 0.048


def canopy_half_width(st: float) -> float:
    y = _y(st)
    z_b = canopy_base(st)
    width = min(CANOPY_WIDTH, max(0.34, fuselage_side_x(y, z_b, 1.0, offset=-0.010)))
    if st < WS_BOW_S:
        w_f = min(CANOPY_WIDTH, max(0.34, fuselage_side_x(WS_FOOT_Y, canopy_base(WS_FOOT_S), 1.0, offset=-0.010)))
        w_b = min(CANOPY_WIDTH, max(0.34, fuselage_side_x(WS_BOW_Y, canopy_base(WS_BOW_S), 1.0, offset=-0.010)))
        f = max(0.0, min(1.0, (st - WS_FOOT_S) / (WS_BOW_S - WS_FOOT_S)))
        width = w_f + (w_b - w_f) * f
    if st > 4.7:
        width *= max(0.25, 1.0 - 0.75 * (st - 4.7) / (CANOPY_END_S - 4.7))
    return width


def canopy_section(st: float):
    """7-point angular faceted Bf 110 greenhouse ring from +X sill over crown to -X sill."""
    y = _y(st)
    hw = canopy_half_width(st)
    z_b = canopy_base(st)
    z_t = max(canopy_top(st), z_b + 0.045)
    f_roof = max(0.0, min(1.0, (st - WS_BOW_S) / 0.35))
    s_roof = 3.0 * f_roof * f_roof - 2.0 * f_roof * f_roof * f_roof
    x_top = min(abs(WS_BR[0]), hw * 0.505)
    z_sh = z_t - 0.020 * s_roof
    x_mid = hw + 0.56 * (x_top - hw)
    z_mid = z_b + 0.56 * (z_sh - z_b)
    return [
        (+hw, y, z_b),
        (+x_mid, y, z_mid),
        (+x_top, y, z_sh),
        (0.0, y, z_t),
        (-x_top, y, z_sh),
        (-x_mid, y, z_mid),
        (-hw, y, z_b),
    ]


def build_fuselage_and_canopy(exterior, mats):
    """Build Fuselage, NoseCowlFairing, flat-pane Armour Windscreen + angular greenhouse Canopy
    (`ExteriorStatic`), plus exterior-only cockpit crew under `CanopyFrameLegacy`.
    """
    # 1. Slab-cockpit Fuselage loft (FUSELAGE_SEGMENTS = 30 preserved)
    rings = [section_ring(_y(st)) for st in stations(0.02, FUSELAGE_END_S, 0.16)]
    fuse = loft("Fuselage", rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=32.0)
    set_part_tag(fuse, 0)

    # 1b. Smooth opaque NoseCowlFairing bridging nose top (s = 1.70..2.02) up to windscreen sill
    # Strictly clamped <= WS_FL[2] (0.745 m) so zero opaque nose geometry blocks 0° / -2° view!
    hw_f = canopy_half_width(WS_FOOT_S)
    zb_f = canopy_base(WS_FOOT_S)
    top_edge_f = [
        (-hw_f, WS_FOOT_Y, zb_f),
        WS_FL,
        (0.0, WS_FOOT_Y, WS_FL[2]),
        WS_FR,
        (+hw_f, WS_FOOT_Y, zb_f),
    ]
    cowl_rings = []
    angs_cowl = [
        math.radians(150.0),
        math.radians(122.0),
        math.radians(90.0),
        math.radians(58.0),
        math.radians(30.0),
    ]
    for st_c in (1.70, 1.80, 1.90, 1.96, WS_FOOT_S):
        yc = _y(st_c)
        tc = (st_c - 1.70) / (WS_FOOT_S - 1.70)
        sc = 3.0 * tc * tc - 2.0 * tc * tc * tc
        row = []
        for idx_a, ang in enumerate(angs_cowl):
            px, _, pz = fuselage_surface_point(yc, ang, offset=0.985)
            tx, _, tz = top_edge_f[idx_a]
            px_out = px * (1.0 - sc) + tx * sc
            pz_out = min(WS_FL[2], pz * (1.0 - sc) + tz * sc)
            row.append((px_out, yc, pz_out))
        cowl_rings.append(row)
    cowl_bot = []
    for st_c in (1.70, 1.80, 1.90, 1.96, WS_FOOT_S):
        yc = _y(st_c)
        px0, _, pz0 = fuselage_surface_point(yc, math.radians(154.0), offset=0.96)
        px1, _, pz1 = fuselage_surface_point(yc, math.radians(26.0), offset=0.96)
        cowl_bot.append((px0, px1, pz0, pz1))
    closed_cowl = []
    for row, (bx0, bx1, bz0, bz1) in zip(cowl_rings, cowl_bot):
        closed_cowl.append([row[4], row[3], row[2], row[1], row[0], (bx0, row[0][1], bz0 - 0.025), (bx1, row[0][1], bz1 - 0.025)])
    nose_cowl = loft("NoseCowlFairing", closed_cowl, exterior, mats["airframe"],
                     cap_start=True, cap_end=True, split_angle_deg=36.0)
    set_part_tag(nose_cowl, 0)

    # 2. Flat Bulletproof Windscreen, Quarter Panes & Angular Greenhouse Canopy
    bow_ring = canopy_section(WS_BOW_S)  # [+hw_b, +mid, +WS_BR, crown, -WS_BL, -mid, -hw_b]
    p_sill_r_b, p_mid_r_b = bow_ring[0], bow_ring[1]
    p_sill_l_b, p_mid_l_b = bow_ring[6], bow_ring[5]
    p_sill_r_f = (+hw_f, WS_FOOT_Y, zb_f)
    p_sill_l_f = (-hw_f, WS_FOOT_Y, zb_f)

    ws_verts = [
        WS_FR, WS_FL, WS_BL, WS_BR,                                   # 0..3 center flat windscreen
        p_sill_r_f, p_mid_r_b, p_sill_r_b,                            # 4..6 stbd quarter
        p_sill_l_f, p_mid_l_b, p_sill_l_b,                            # 7..9 port quarter
    ]
    ws_faces = [
        (0, 1, 2, 3),            # flat center armoured windscreen (100% planar!)
        (4, 0, 5, 6),            # stbd lower quarter pane
        (0, 3, 5),               # stbd upper quarter pane (planar triangle)
        (1, 7, 9, 8),            # port lower quarter pane
        (1, 8, 2),               # port upper quarter pane (planar triangle)
    ]
    mesh_object("CanopyWindscreen", ws_verts, ws_faces, exterior, mats["glass"], smooth=False, split_angle_deg=20.0)

    # 2b. Main Angular Greenhouse Canopy aft of WS_BOW_S (s = 2.40 .. 5.45)
    sts = stations(WS_BOW_S, CANOPY_END_S, 0.16)
    c_rings = [canopy_section(st) for st in sts]
    per = 7
    verts = [v for ring in c_rings for v in ring]
    faces = [
        (i * per + j, i * per + j + 1, (i + 1) * per + j + 1, (i + 1) * per + j)
        for i in range(len(c_rings) - 1)
        for j in range(per - 1)
    ]
    rear = len(verts)
    last = c_rings[-1]
    verts.append((0.0, last[0][1], sum(p[2] for p in last) / len(last)))
    base_i = (len(c_rings) - 1) * per
    faces += [(rear, base_i + j, base_i + j + 1) for j in range(per - 1)]
    mesh_object("Canopy", verts, faces, exterior, mats["glass"], smooth=False, split_angle_deg=22.0)

    # 2c. Windscreen & Greenhouse Structural Framing (strictly clear of 0°/-2° centerline!)
    ws_frame_loops = [
        ("WindscreenFrameBot", [p_sill_l_f, WS_FL, WS_FR, p_sill_r_f], 0.014),
        ("WindscreenFrameSideL", [WS_FL, WS_BL], 0.015),
        ("WindscreenFrameSideR", [WS_FR, WS_BR], 0.015),
        ("WindscreenFrameTop", [WS_BL, WS_BR], 0.016),
        ("QuarterSillL", [p_sill_l_f, p_sill_l_b], 0.015),
        ("QuarterSillR", [p_sill_r_f, p_sill_r_b], 0.015),
    ]
    for fname, fpts, frad in ws_frame_loops:
        tube_from_points(fname, fpts, frad, exterior, mats["frame"], resolution=0)

    for st in (WS_BOW_S, 2.84, 3.16, 3.58, 4.02, 4.52, 5.02):
        ring_f = canopy_section(st)
        out_ring = []
        for x, y, z in ring_f:
            sx = math.copysign(0.004, x) if abs(x) > 0.02 else 0.0
            sz = 0.005 if z > canopy_base(st) + 0.03 else 0.0
            out_ring.append((x + sx, y, z + sz))
        tube_from_points(f"CanopyFrame{st:.2f}", out_ring, 0.016, exterior, mats["frame"], resolution=0)

    for j_idx, rad in ((2, 0.015), (4, 0.015)):
        pts = [ring[j_idx] for ring in c_rings]
        tube_from_points(f"CanopyRail{j_idx}", pts, rad, exterior, mats["frame"], resolution=0)

    for side, j_idx in ((-1.0, 6), (1.0, 0)):
        pts = [ring[j_idx] for ring in c_rings]
        tube_from_points(
            f"CanopySill{'L' if side < 0 else 'R'}", pts, 0.015, exterior, mats["frame"], resolution=0
        )

    # 3. Exterior-only cockpit interior, pilot & bordfunker figures under CanopyFrameLegacy!
    build_exterior_crew_cockpit(exterior, mats)


def build_exterior_crew_cockpit(exterior, mats):
    """Exterior-view RLM 66 cockpit liner, instruments, radar/radio racks, seated
    pilot & bordfunker/rear gunner figures under `CanopyFrameLegacy`.

    `AircraftVisual.cs` automatically sets `_legacyCanopyFrame.Visible = !HasActiveHeroCockpit`,
    so these meshes render crisply through the greenhouse in gallery & chase views
    while vanishing 100% in hero cockpit view (and never touching `ExteriorStatic`).
    """
    legacy = empty("CanopyFrameLegacy", (0.0, 0.85, 0.82), exterior)
    parts_by_mat: dict[str, list[bpy.types.Object]] = {
        "ExtCockpitRlm66": [],
        "ExtCockpitDark": [],
        "ExtCockpitLeather": [],
        "ExtCrewJacket": [],
        "ExtCrewVest": [],
        "ExtCrewSkin": [],
        "ExtCockpitGlass": [],
        "ExtCockpitMetal": [],
    }

    # Dark RLM 66 interior deck/liner hugging just above the closed exterior fuselage crown
    # clamped strictly below canopy_top(st) - 0.035 so it NEVER pokes through the glazing!
    # Split at s = 4.10 (y = -0.10): forward half stays under CanopyFrameLegacy, aft half goes
    # under top-level ExteriorHideCap_rear so rear gunner view has zero duplicate liner clutter.
    def _build_deck_liner(name: str, s0: float, s1: float):
        d_rings = []
        for st in stations(s0, s1, 0.24):
            y = _y(st)
            hw = canopy_half_width(st) * 0.80
            z_roof_lim = canopy_top(st) - 0.035
            z_crown = min(float(FUSELAGE_TOP(y)) + 0.006, z_roof_lim)
            z_sill = min(canopy_base(st) + 0.010, z_crown - 0.005)
            d_rings.append([
                (-hw, y, z_sill),
                (-hw * 0.55, y, z_crown),
                (0.0, y, min(z_crown + 0.003, z_roof_lim)),
                (hw * 0.55, y, z_crown),
                (hw, y, z_sill),
                (hw * 0.88, y, z_sill - 0.020),
                (-hw * 0.88, y, z_sill - 0.020),
            ])
        return loft(name, d_rings, exterior, mats["cockpit_dark"],
                    cap_start=True, cap_end=True, split_angle_deg=45.0)

    parts_by_mat["ExtCockpitDark"].append(_build_deck_liner("ExtCockpitFloorLiner", WS_FOOT_S + 0.08, 4.10))

    # Mid-cabin FuG 220b SN-2 Lichtenstein radar scope console, forward dummy pilot & rollover bulkhead
    # Nested under ExteriorHideCap_radar_op inside CanopyFrameLegacy so it hides cleanly in BOTH
    # Pilot hero cockpit (via CanopyFrameLegacy) and Bordfunker radar_op view (clear forward sightline)!
    radar_cap = empty("ExteriorHideCap_radar_op", (0.0, _y(3.60), 0.90), exterior)
    parent_keep(radar_cap, legacy)

    # Forward angled pilot Geraetebrett instrument panel coaming + Revi 16B reflector sight
    # Placed cleanly aft of the sloped windscreen bow (s = 2.34, where canopy_top >= 1.07 m!)
    s_pan = 2.46
    y_pan = _y(s_pan)
    z_pan_base = float(FUSELAGE_TOP(y_pan)) + 0.015
    z_pan_roof = canopy_top(s_pan) - 0.085
    z_coam = min(z_pan_base + 0.075, z_pan_roof - 0.045)
    z_revi = min(z_coam + 0.062, canopy_top(s_pan) - 0.095)
    for obj_fwd in (
        box("ExtPilotCoaming", (0.0, y_pan, z_coam), (0.44, 0.14, 0.085), exterior, mats["cockpit_dark"]),
        box("ExtPilotPanel", (0.0, y_pan - 0.05, z_coam - 0.025), (0.42, 0.06, 0.095), exterior, mats["interior"]),
        box("ExtReviBody", (0.0, y_pan - 0.02, z_revi), (0.052, 0.072, 0.042), exterior, mats["cockpit_dark"]),
        box("ExtReviGlass", (0.0, y_pan - 0.04, z_revi + 0.036), (0.050, 0.010, 0.042),
            exterior, mats["glass_clear"], rotation=(math.radians(-38.0), 0.0, 0.0)),
        box("ExtMidBulkhead", (0.0, _y(3.18), 0.88), (0.54, 0.040, 0.21), exterior, mats["interior"]),
        box("ExtPilotHeadrest", (0.0, _y(3.08), 0.96), (0.14, 0.055, 0.10), exterior, mats["leather"]),
    ):
        parent_keep(obj_fwd, radar_cap)

    # Side consoles remain under CanopyFrameLegacy (flanking outside radar_op sightline)
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        parts_by_mat["ExtCockpitRlm66"].append(
            box(f"ExtSideConsole{sfx}", (sign * 0.28, _y(3.15), 0.80), (0.075, 1.18, 0.085), exterior, mats["interior"])
        )

    for obj_rc in (
        box("ExtRadarConsole", (0.0, _y(3.50), 0.89), (0.42, 0.24, 0.18), exterior, mats["cockpit_dark"]),
        cylinder("ExtRadarScope-0.10", (-0.10, _y(3.62), 0.92), 0.040, 0.036,
                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=10),
        cylinder("ExtRadarScope+0.10", (0.10, _y(3.62), 0.92), 0.040, 0.036,
                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=10),
    ):
        parent_keep(obj_rc, radar_cap)

    # Top-level ExteriorHideCap_rear (NOT under CanopyFrameLegacy!) so Pilot Hero Cockpit keeps the
    # aft greenhouse canopy intact when looking back, while Rear Gunner view hides BOTH the exterior
    # aft canopy hatch (ExtRearCanopyGlass/Frame split post-unwrap) AND exterior rear ammo/gunner meshes!
    rear_cap = empty("ExteriorHideCap_rear", (0.0, _y(4.30), 0.88), exterior)
    parent_keep(_build_deck_liner("ExtRearFloorLiner", 4.10, 5.26), rear_cap)
    parent_keep(
        box("ExtRearGunCradle", (0.0, _y(4.46), 0.86), (0.20, 0.16, 0.12), exterior, mats["cockpit_dark"]),
        rear_cap,
    )
    for dx in (-0.16, 0.16):
        parent_keep(
            box(f"ExtRearAmmoBox{dx:+.2f}", (dx, _y(4.36), 0.83), (0.085, 0.24, 0.15),
                exterior, mats["interior"]),
            rear_cap,
        )
        parent_keep(
            cylinder_between(f"ExtRearFeedChute{dx:+.2f}", (dx, _y(4.42), 0.88), (dx * 0.45, _y(4.50), 0.90),
                             0.015, exterior, mats["metal_strut"], vertices=8),
            rear_cap,
        )

    # Helper to build a seated Luftwaffe night-fighter crewman (cleanly below canopy roof!)
    def add_crewman(role: str, s_pos: float, face_sign: float, target_parent=None):
        cy = _y(s_pos)
        z_roof = canopy_top(s_pos)
        z_floor = float(FUSELAGE_TOP(cy)) + 0.015
        head_top = z_roof - 0.055
        head_c = head_top - 0.072
        shoulder_z = head_c - 0.115
        torso_z = max(z_floor + 0.055, shoulder_z - 0.055)
        torso_h = max(0.08, (shoulder_z - z_floor) * 0.95)

        h_rings = [
            [(rx * math.cos(a), cy + face_sign * 0.025 + ry * math.sin(a), head_c + dz)
             for a in (math.tau * i / 12 for i in range(12))]
            for dz, rx, ry in (
                (-0.060, 0.058, 0.068),
                (-0.010, 0.082, 0.094),
                (0.035, 0.078, 0.088),
                (0.068, 0.040, 0.045),
            )
        ]
        objs = [
            ("ExtCrewJacket", box(f"Ext{role}Torso", (0.0, cy, torso_z), (0.26, 0.16, torso_h), exterior, mats["pilot_jacket"])),
            ("ExtCrewJacket", box(f"Ext{role}Shoulders", (0.0, cy + face_sign * 0.01, shoulder_z), (0.36, 0.15, 0.085),
                                  exterior, mats["pilot_jacket"])),
            ("ExtCrewVest", box(f"Ext{role}Schwimmweste", (0.0, cy + face_sign * 0.03, shoulder_z + 0.030), (0.21, 0.15, 0.048),
                                exterior, mats["pilot_mae_west"])),
            ("ExtCrewSkin", cylinder(f"Ext{role}Neck", (0.0, cy + face_sign * 0.02, head_c - 0.062), 0.040, 0.050,
                                     exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8)),
            ("ExtCockpitLeather", loft(f"Ext{role}Helmet", h_rings, exterior, mats["leather"],
                                       cap_start=True, cap_end=True, split_angle_deg=45.0)),
            ("ExtCockpitDark", box(f"Ext{role}Goggles", (0.0, cy + face_sign * 0.115, head_c + 0.008), (0.098, 0.024, 0.032),
                                   exterior, mats["cockpit_dark"])),
        ]
        if target_parent is not None:
            for _grp, o in objs:
                parent_keep(o, target_parent)
        else:
            for grp, o in objs:
                parts_by_mat[grp].append(o)

    # Authentic 3-man Bf 110 G-4/R6 night-fighter crew (ADR-0057 / Spec 0106):
    # 1. Pilot (forward seat facing nose +Y at s = 2.75; under radar_cap inside CanopyFrameLegacy so
    #    exterior/rear views show pilot while radar_op & Pilot hero cockpit stay 100% clear)
    add_crewman("Pilot", s_pos=2.75, face_sign=1.0, target_parent=radar_cap)
    # 2. Middle Bordfunker / Radar Operator (facing forward +Y at FuG 220b SN-2 scopes, s = 3.74)
    add_crewman("Bordfunker", s_pos=3.74, face_sign=1.0, target_parent=radar_cap)
    # 3. Rear Bordschuetze / Gunner (facing aft -Y at GSL-K 81Z MG 81Z, s = 4.18)
    add_crewman("Gunner", s_pos=4.18, face_sign=-1.0, target_parent=rear_cap)

    for grp_name, objs in parts_by_mat.items():
        if objs:
            parent_keep(maybe_join(grp_name, objs, exterior), legacy)


# ---------------------------------------------------------------------------
# Wing, Flaps, Ailerons, Horizontal Tailplane & Twin H-Tail Fins/Rudders
# ---------------------------------------------------------------------------


def wing_z(x: float) -> float:
    return WING_Z0 + math.tan(WING_DIHEDRAL) * abs(x)


_WING_STATIONS = BP.planform(y_min=_y(6.10), y_max=_y(2.20), x_min=WING_ROOT_X)
WING = Planform(_WING_STATIONS, WING_ROOT_X, SPAN_HALF)


def wing_planform(t: float):
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    a = abs(t)
    if a > 0.985:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.015)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return x, max(le_y - te_y, 0.004), le_y, wing_z(x)


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t: float, chord_fraction: float, upper: bool):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, _ = naca_offset(0.02, 0.35, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.2) * (abs(t) ** 1.5)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def wing_airfoil_section(t: float, c0: float, c1: float, n_chord: int = 12):
    """Closed smooth airfoil section loop between chord fractions [c0, c1]."""
    if c0 <= 0.001 and c1 >= 0.999:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.2) * (abs(t) ** 1.5)
        pts = []
        for cx, cz in airfoil_loop(0.02, 0.35, wing_thickness(t), count=30):
            dy = -cx * chord
            dz = cz * chord
            pts.append((
                x,
                le_y + dy * math.cos(twist) - dz * math.sin(twist),
                z_center + dy * math.sin(twist) + dz * math.cos(twist),
            ))
        return pts

    # Cosine-clustered upper & lower curves between c0 and c1
    cs = [c0 + (c1 - c0) * 0.5 * (1.0 - math.cos(math.pi * i / n_chord)) for i in range(n_chord + 1)]
    upper = [wing_point(t, c, True) for c in cs]
    lower = [wing_point(t, c, False) for c in reversed(cs[1:-1] if c1 >= 0.999 else cs)]
    return upper + lower


def build_wing_and_controls(exterior, mats):
    """Build smooth full-span wing cleanly separated from Flaps & Ailerons (zero Z-fighting!)."""
    mat = mats["airframe"]
    # Build continuous center carry-through + main wing box (0..0.775 chord in control zones,
    # full 0..1.0 chord at root & wingtip), so Flaps & Ailerons sit cleanly in their cutouts!
    # Span intervals (t = x / SPAN_HALF):
    #   [-0.10, +0.10]: center carry-through (full chord 0..1.0)
    #   [±0.10, ±0.54]: flap zone (fixed wing 0..0.775, FlapL/R 0.78..1.0)
    #   [±0.55, ±0.94]: aileron zone (fixed wing 0..0.775, AileronL/R 0.78..1.0)
    #   [±0.94, ±1.00]: wingtip (full chord 0..1.0)
    def build_wing_span_seg(name: str, ts: list[float], c0_fn, c1_fn, tag_id: int):
        rings = [
            wing_airfoil_section(
                t,
                c0_fn(t) if callable(c0_fn) else c0_fn,
                c1_fn(t) if callable(c1_fn) else c1_fn,
                n_chord=12,
            )
            for t in ts
        ]
        obj = loft(name, rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
        set_part_tag(obj, tag_id)
        return obj

    # Straight rear-spar hinge lines for Flap (|t| in [0.101, 0.544]) and Aileron ([0.546, 0.939])
    # connecting the clean root/tip spar endpoints so the DB 605 nacelle nose in the 3-view planform
    # does not bow FlapL/R leading edges by 414 mm (drops hinge_bow_mm -> ~0 mm, keeping silhouette & axes intact!).
    def _straight_hinge_c(t: float, ta: float, tb: float, c_ref: float = 0.780) -> float:
        at = abs(t)
        f = max(0.0, min(1.0, (at - ta) / max(tb - ta, 1e-6)))
        y0 = wing_point(ta, c_ref, True)[1]
        y1 = wing_point(tb, c_ref, True)[1]
        y_h = y0 + (y1 - y0) * f
        _, chord, le_y, _ = wing_planform(t)
        return max(0.18, min(0.92, (le_y - y_h) / max(chord, 0.02)))

    def _wing_box_c1(t: float) -> float:
        at = abs(t)
        if at <= 0.545:
            return _straight_hinge_c(t, 0.101, 0.544, 0.780) - 0.003
        return _straight_hinge_c(t, 0.546, 0.939, 0.780) - 0.003

    # Center carry-through (exact seams at |x| = 0.480 m so hero wingCut never leaks inside consoles!)
    t_edge = 0.480 / SPAN_HALF
    t_center = [-0.102, -0.080, -t_edge, -0.032, 0.0, 0.032, t_edge, 0.080, 0.102]
    build_wing_span_seg("WingCenter", t_center, 0.0, 1.0, 1)

    for sign, side in ((-1.0, "L"), (1.0, "R")):
        # Main wing box forward of straight control-surface hinge lines (t = 0.099 .. 0.941)
        t_box = [sign * (0.099 + (0.941 - 0.099) * i / 28.0) for i in range(29)]
        if sign < 0:
            t_box = list(reversed(t_box))
        build_wing_span_seg(f"WingBox{side}", t_box, 0.0, _wing_box_c1, 1)

        # Smooth rounded wingtip beyond aileron (t = 0.940 .. 1.000)
        t_tip = [sign * (0.940 + (1.000 - 0.940) * (i / 6.0) ** 0.85) for i in range(7)]
        if sign < 0:
            t_tip = list(reversed(t_tip))
        build_wing_span_seg(f"WingTip{side}", t_tip, 0.0, 1.0, 1)

        # Cleanly separated Flap & Aileron along razor-straight hinge lines (zero hinge bow!)
        for ctrl_name, ta, tb in ((f"Flap{side}", 0.101, 0.544), (f"Aileron{side}", 0.546, 0.939)):
            t0, t1 = (sign * tb, sign * ta) if sign < 0 else (sign * ta, sign * tb)
            t_mid = 0.5 * (t0 + t1)
            c_mid = _straight_hinge_c(t_mid, ta, tb, 0.780)
            h_up = wing_point(t_mid, c_mid, True)
            h_lo = wing_point(t_mid, c_mid, False)
            hinge = (h_up[0], h_up[1], 0.5 * (h_up[2] + h_lo[2]))
            ts_c = [t0 + (t1 - t0) * i / 12.0 for i in range(13)]
            rings = []
            for t in ts_c:
                c_h = _straight_hinge_c(t, ta, tb, 0.780)
                sec = wing_airfoil_section(t, c_h, 1.0, n_chord=7)
                rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in sec])
            obj = loft(ctrl_name, rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
            obj.location = hinge
            set_part_tag(obj, 5)

        # Under-wing streamlined Messerschmitt flap/aileron mass-balance & hinge fairings (3 per wing)
        for idx, fx in enumerate((3.85, 5.25, 6.65)):
            t_f = sign * (fx / SPAN_HALF)
            _, chord, le_y, _ = wing_planform(t_f)
            p_lo = wing_point(t_f, 0.76, False)
            h_rings = [
                ellipse_y(sign * fx, le_y - (0.76 + df) * chord, p_lo[2] + dz, rw, rh, n=10)
                for df, rw, rh, dz in (
                    (-0.05, 0.010, 0.010, 0.010),
                    (0.00, 0.024, 0.032, -0.018),
                    (0.06, 0.026, 0.034, -0.024),
                    (0.14, 0.018, 0.022, -0.014),
                    (0.19, 0.006, 0.008, -0.004),
                )
            ]
            hf = loft(f"FlapHinge{side}{idx}", h_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=44.0)
            set_part_tag(hf, 1)

        # Subtle wing-root fillet fairings (tucked cleanly behind wing LE s = 2.52..5.65)
        # Kept strictly below Z = 0.62 and outside |X| >= 0.49 so hero cockpit wingCut is untouched!
        fr_rings = []
        for s_f, w_f, h_f, z_f in (
            (2.54, 0.025, 0.030, 0.30),
            (3.00, 0.085, 0.085, 0.31),
            (3.85, 0.105, 0.095, 0.30),
            (4.85, 0.085, 0.075, 0.28),
            (5.62, 0.025, 0.025, 0.27),
        ):
            yf = _y(s_f)
            fx_root = fuselage_side_x(yf, z_f, sign, offset=-0.020)
            fr_rings.append(ellipse_y(fx_root + sign * w_f * 0.42, yf, z_f, w_f, h_f, n=12))
        fillet = loft(f"WingRootFillet{side}", fr_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=42.0)
        set_part_tag(fillet, 6)


_TAIL_STATIONS = BP.planform(y_min=_y(12.05), y_max=_y(10.25), x_min=TAIL_ROOT_X)
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, TAIL_SPAN_HALF)


def tail_edges(x: float):
    le_y, te_y = TAIL.edges(x)
    a = abs(x) / TAIL_SPAN_HALF
    if a > 0.97:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.03)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return le_y, te_y


def tail_section(x: float, c0: float, c1: float, n_chord: int = 10):
    le_y, te_y = tail_edges(x)
    chord = max(le_y - te_y, 0.004)
    if c0 <= 0.001 and c1 >= 0.999:
        return [
            (x, le_y - cx * chord, TAIL_Z0 + cz * chord)
            for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=24)
        ]
    cs = [c0 + (c1 - c0) * 0.5 * (1.0 - math.cos(math.pi * i / n_chord)) for i in range(n_chord + 1)]
    upper = [(x, le_y - c * chord, TAIL_Z0 + naca_offset(0.0, 0.4, TAIL_THICKNESS, c)[1] * chord) for c in cs]
    lower = [
        (x, le_y - c * chord, TAIL_Z0 - naca_offset(0.0, 0.4, TAIL_THICKNESS, c)[1] * chord)
        for c in reversed(cs[1:-1] if c1 >= 0.999 else cs)
    ]
    return upper + lower


def fin_outline():
    """Twin endplate vertical fin & rudder outline from FM 30-30 (Apr 1943) / Bf 110 G-4.
    Returns sorted (z, le_y, te_y) with le_y > te_y strictly everywhere (positive chord & thickness).
    """
    return [
        (FIN_ROOT_Z, -6.760, -7.940),
        (0.650, -6.800, -7.975),
        (0.780, -6.845, -8.010),
        (0.895, -6.882, -8.032),
        (1.045, -6.940, -8.052),
        (1.195, -7.018, -8.014),
        (1.345, -7.116, -7.936),
        (1.460, -7.215, -7.860),
        (1.525, -7.305, -7.795),
        (1.565, -7.405, -7.705),
        (1.586, -7.515, -7.600),
    ]


def fin_station(outline, z: float):
    if z <= outline[0][0]:
        return outline[0][1], outline[0][2]
    for (z0, le0, te0), (z1, le1, te1) in zip(outline, outline[1:]):
        if z <= z1:
            f = (z - z0) / max(z1 - z0, 1e-6)
            return le0 + (le1 - le0) * f, te0 + (te1 - te0) * f
    return outline[-1][1], outline[-1][2]


def build_tail(exterior, mats):
    mat = mats["airframe"]
    # Straight elevator hinge line between root (|x|=0.16) and tip (|x|=0.96*TAIL_SPAN_HALF)
    # so horizontal tailplane LE curvature does not bow ElevatorL/R by 90 mm (drops hinge_bow_mm -> ~0 mm).
    ex_a, ex_b = 0.16, 0.96 * TAIL_SPAN_HALF
    le_ea, te_ea = tail_edges(ex_a)
    le_eb, te_eb = tail_edges(ex_b)
    y_eh_a = le_ea - 0.702 * (le_ea - te_ea)
    y_eh_b = le_eb - 0.702 * (le_eb - te_eb)

    def _elev_hinge_c(x: float) -> float:
        ax = abs(x)
        f = max(0.0, min(1.0, (ax - ex_a) / max(ex_b - ex_a, 1e-6)))
        y_h = y_eh_a + (y_eh_b - y_eh_a) * f
        le, te = tail_edges(x)
        return max(0.25, min(0.90, (le - y_h) / max(le - te, 0.02)))

    # Fixed tailplane (forward of straight elevator hinge line)
    half = span_stations(TAIL_SPAN_HALF, 18)
    xs = [-x for x in reversed(half[1:])] + half
    tp_rings = [tail_section(x, 0.0, max(0.20, _elev_hinge_c(x) - 0.007), n_chord=10) for x in xs]
    tp = loft("Tailplane", tp_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(tp, 3)

    # Center fuselage tailplane fairing behind elevator split
    xs_c = [-0.15 + 0.30 * i / 4.0 for i in range(5)]
    tp_c = loft("TailplaneCenter", [tail_section(x, max(0.20, _elev_hinge_c(x) - 0.012), 1.0, n_chord=6) for x in xs_c],
                exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(tp_c, 3)

    # Cleanly separated Elevators along straight hinge axis (contract names `ElevatorL`, `ElevatorR`)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x0, x1 = (side * ex_b, side * ex_a) if side < 0 else (side * ex_a, side * ex_b)
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        hinge = (x_mid, le_mid - _elev_hinge_c(x_mid) * (le_mid - te_mid), TAIL_Z0)
        e_rings = []
        for i in range(11):
            x = x0 + (x1 - x0) * i / 10.0
            sec = tail_section(x, _elev_hinge_c(x), 1.0, n_chord=7)
            e_rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in sec])
        obj = loft(f"Elevator{suffix}", e_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
        obj.location = hinge
        set_part_tag(obj, 5)

        # Tailplane-to-elevator hinge horns
        for hx in (0.70, 1.55):
            le_h, te_h = tail_edges(hx)
            hy = le_h - 0.70 * (le_h - te_h)
            box(f"ElevHinge{suffix}_{hx:.2f}", (side * hx, hy, TAIL_Z0 - 0.045),
                (0.022, 0.09, 0.05), exterior, mats["metal_strut"])

    # Twin oval fin/rudder endplates on tailplane tips (Bf 110 H-tail)
    outline = fin_outline()
    top_z = outline[-1][0]
    hinge_z = 0.5 * (FIN_ROOT_Z + top_z)
    hinge = empty("Rudder", (0.0, _y(RUDDER_HINGE_S), hinge_z), exterior)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * FIN_MID_X
        levels = [FIN_ROOT_Z + (top_z - FIN_ROOT_Z) * math.sin(0.5 * math.pi * i / 18.0) for i in range(19)]
        fin_rings, rudder_rings = [], []
        for z in levels:
            le_y, te_y = fin_station(outline, z)
            chord = max(le_y - te_y, 0.02)
            hf = FIN_HINGE_FRACTION

            def point(xc, sign_p, le=le_y, c=chord, zz=z):
                return (
                    x + sign_p * naca_offset(0.0, 0.4, FIN_SECTION_RATIO, xc)[1] * c,
                    le - xc * c,
                    zz,
                )

            fin_xs = [(hf - 0.004) * 0.5 * (1.0 - math.cos(math.pi * i / 14.0)) for i in range(15)]
            rud_xs = [hf + 0.004 + (1.0 - hf - 0.004) * i / 9.0 for i in range(10)]
            fin_rings.append(
                [point(xc, 1.0) for xc in fin_xs] + [point(xc, -1.0) for xc in reversed(fin_xs[1:])]
            )
            rudder_rings.append([
                (p[0], p[1] - _y(RUDDER_HINGE_S), p[2] - hinge_z)
                for p in ([point(xc, 1.0) for xc in rud_xs] + [point(xc, -1.0) for xc in reversed(rud_xs[:-1])])
            ])
        fin_obj = loft(f"Fin{suffix}", fin_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
        set_part_tag(fin_obj, 4)
        rudder = loft(f"Rudder{suffix}", rudder_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
        rudder.location = hinge.location
        set_part_tag(rudder, 5)
        parent_keep(rudder, hinge)

        # Rudder hinge brackets & trim tab actuator horn
        for z_h in (0.78, 1.18):
            le_h, te_h = fin_station(outline, z_h)
            yh = le_h - FIN_HINGE_FRACTION * (le_h - te_h)
            box(f"FinHinge{suffix}_{z_h:.2f}", (x, yh, z_h), (0.075, 0.042, 0.022), exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# Twin Daimler-Benz DB 605B-1 Nacelles, Chin Oil Coolers, Supercharger Elbows,
# NJG Exhaust Flame-Damper Shrouds, Underwing Radiators & Spiral VDM Props
# ---------------------------------------------------------------------------

NACELLE_TOP = Curve([
    (_y(s), z) for s, z in (
        (0.90, 0.40), (1.10, 0.50), (1.60, 0.56), (2.40, 0.58),
        (3.40, 0.56), (4.40, 0.52), (5.20, 0.44), (5.55, 0.36),
    )
])


def nacelle_bottom(st: float) -> float:
    model = _side(
        BP.data["side"]["columns"][min(
            len(BP.data["side"]["columns"]) - 1,
            max(0, int(round(st / 0.05))),
        )]["bottom"]
    )
    if st < 1.0:
        return -0.10
    return model


def nacelle_ring(x: float, st: float, half_width: float, z_top: float, z_bottom: float, count: int = 40):
    y = _y(st)
    zc = 0.5 * (z_top + z_bottom)
    zr = 0.5 * (z_top - z_bottom)
    return superellipse_ring(x, y, zc, half_width, zr, n_upper=2.25, n_lower=2.55, count=count)


def build_nacelles_and_props(exterior, mats):
    """Build twin DB 605B-1 inverted-V12 nacelles, chin oil-cooler scoops,
    starboard supercharger ram-air elbow scoops, NJG night-fighter Flammendämpfer
    exhaust shrouds with slotted louver bores, underwing coolant radiator baths
    with exit flaps, and broad-blade VDM propellers with spiral-painted spinners.
    """
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X

        # 1. Sculpted DB 605B-1 inverted-V12 cowling & streamlined tapered nacelle tailcone
        # Closed streamlined front nose cone cleanly mating the spinner backplate at st = 1.30..1.42!
        sts = [1.30, 1.36, 1.44] + stations(1.54, 5.46, 0.14) + [5.54, 5.62]
        rings = [
            ellipse_y(x, _y(1.29), NACELLE_Z, 0.242, 0.242, 40),
        ]
        for st in sts:
            top = float(NACELLE_TOP(_y(st)))
            bottom = min(nacelle_bottom(st), top - 0.10)
            f = min(1.0, max(0.0, (st - 1.30) / 0.24))
            f = f * f * (3.0 - 2.0 * f)
            top_blend = 0.28 + (top - 0.28) * f
            bot_blend = -0.26 + (bottom - (-0.26)) * f
            fw = min(1.0, max(0.0, (st - 1.30) / 0.36))
            fw = fw * fw * (3.0 - 2.0 * fw)
            width = 0.29 + (0.47 - 0.29) * fw
            # Taper BOTH width and vertical height smoothly into a streamlined aft cone (no blunt flat endcap!)
            g = min(1.0, max(0.0, (st - 4.72) / 0.90))
            g_smooth = g * g * (3.0 - 2.0 * g)
            width *= 1.0 - 0.94 * (g ** 1.55)
            if g > 0.0:
                z_cone = -0.28
                bot_blend = bot_blend + (z_cone - 0.024 - bot_blend) * (g_smooth ** 1.25)
                top_blend = top_blend + (z_cone + 0.024 - top_blend) * (g_smooth ** 1.15)
            rings.append(nacelle_ring(x, st, max(0.016, width), top_blend, min(bot_blend, top_blend - 0.032), count=40))
        nac = loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
                   cap_start=True, cap_end=True, split_angle_deg=180.0)
        nac.modifiers.clear()

        # Capture exact curved nacelle lower surface BVH BEFORE boolean cutting so wheel-well
        # liner, rim collar, and hinged doors sit flush along the curved belly (0.00 m^2 culled!)
        from mathutils.bvhtree import BVHTree
        nac.data.calc_loop_triangles()
        _nv = [nac.matrix_world @ v.co for v in nac.data.vertices]
        _nt = [tuple(t.vertices) for t in nac.data.loop_triangles]
        bvh_nac = BVHTree.FromPolygons(_nv, _nt, all_triangles=True)

        def _nac_belly_z(qx: float, qy: float) -> float:
            hit, _, _, _ = bvh_nac.ray_cast(Vector((qx, qy, -2.0)), Vector((0.0, 0.0, 1.0)), 3.0)
            return hit.z if hit is not None else nacelle_bottom(NOSE_Y - qy)

        # Carve recessed ventral main-wheel bay cutout directly out of Nacelle bottom
        wy_bay = _y(MAIN_WHEEL_S)
        y_bay_fwd = wy_bay + 0.24   # +0.89 m (st = 3.11, well aft of chin exit)
        y_bay_aft = wy_bay - 0.96   # -0.31 m (st = 4.31, cleanly ahead of aft taper)
        bay_hw = 0.255
        bay_r = 0.055

        # Sample flush closed clamshell nacelle doors + authentic slightly protruding stowed main tyre
        # (`GearStowedL/R`) directly onto the unbroken nacelle belly BVH BEFORE boolean cutting!
        st_xs = [x - 0.275, x - 0.210, x - 0.120, x - 0.004, x, x + 0.004, x + 0.120, x + 0.210, x + 0.275]
        st_ys = [y_bay_aft - 0.015 + (y_bay_fwd + 0.015 - (y_bay_aft - 0.015)) * r / 8.0 for r in range(9)]
        n_sx, n_sy = len(st_xs), len(st_ys)
        st_outer, st_inner = [], []
        for py in st_ys:
            for ci, px in enumerate(st_xs):
                zb = _nac_belly_z(px, py)
                groove = 0.0025 if ci == 4 else 0.0
                st_outer.append((px, py, zb - 0.003 + groove))
                st_inner.append((px, py, zb + 0.015))
        st_off = n_sx * n_sy
        st_faces = []
        for r in range(n_sy - 1):
            for ci in range(n_sx - 1):
                a = r * n_sx + ci
                b = a + 1
                d = (r + 1) * n_sx + ci
                e = d + 1
                st_faces.append((a, d, e, b))
                st_faces.append((st_off + a, st_off + b, st_off + e, st_off + d))
        for ci in range(n_sx - 1):
            st_faces.append((ci, ci + 1, st_off + ci + 1, st_off + ci))
            r0 = (n_sy - 1) * n_sx
            st_faces.append((r0 + ci + 1, r0 + ci, st_off + r0 + ci, st_off + r0 + ci + 1))
        for r in range(n_sy - 1):
            a = r * n_sx
            b = (r + 1) * n_sx
            st_faces.append((b, a, st_off + a, st_off + b))
            a2 = r * n_sx + (n_sx - 1)
            b2 = (r + 1) * n_sx + (n_sx - 1)
            st_faces.append((a2, b2, st_off + b2, st_off + a2))
        stowed_cov = mesh_object(
            f"GearStowedCover{suffix}", st_outer + st_inner, st_faces, exterior, mats["airframe"], smooth=True,
        )
        bm_sc = bmesh.new()
        bm_sc.from_mesh(stowed_cov.data)
        bmesh.ops.recalc_face_normals(bm_sc, faces=bm_sc.faces)
        if bm_sc.calc_volume(signed=True) < 0.0:
            bmesh.ops.reverse_faces(bm_sc, faces=bm_sc.faces)
        bm_sc.to_mesh(stowed_cov.data)
        bm_sc.free()
        stowed_cov.data.update()
        es_sc = stowed_cov.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es_sc.use_edge_angle = True
        es_sc.split_angle = math.radians(36.0)
        es_sc.use_edge_sharp = False
        bpy.ops.object.select_all(action="DESELECT")
        stowed_cov.select_set(True)
        bpy.context.view_layer.objects.active = stowed_cov
        bpy.ops.object.modifier_apply(modifier=es_sc.name)
        set_part_tag(stowed_cov, 2)

        # Historically authentic Bf 110 semi-exposed stowed main tyre protruding ~8 cm below aft bay doors
        tyre_y = wy_bay - 0.46
        z_belly_tyre = _nac_belly_z(x, tyre_y)
        stowed_tyre = contoured_tyre(
            f"GearStowedTyre{suffix}", (x, tyre_y, z_belly_tyre + 0.240), 0.320, 0.205,
            exterior, mats["tyre"], radial_seg=28, diamond_tread=False,
        )
        stowed_piv = empty(f"GearStowed{suffix}", (x, wy_bay, -0.58), exterior)
        parent_keep(stowed_cov, stowed_piv)
        parent_keep(stowed_tyre, stowed_piv)
        # Smooth rounded-rectangle 2D perimeter (CCW) for crisp ventral bay opening
        bay_loop: list[tuple[float, float]] = []
        corners_bay = [
            (x + bay_hw - bay_r, y_bay_aft + bay_r, -math.pi * 0.5, 0.0),
            (x + bay_hw - bay_r, y_bay_fwd - bay_r, 0.0, math.pi * 0.5),
            (x - bay_hw + bay_r, y_bay_fwd - bay_r, math.pi * 0.5, math.pi),
            (x - bay_hw + bay_r, y_bay_aft + bay_r, math.pi, math.pi * 1.5),
        ]
        for ccx, ccy, a0, a1 in corners_bay:
            for ki in range(4):
                ak = a0 + (a1 - a0) * (ki / 3.0)
                bay_loop.append((ccx + bay_r * math.cos(ak), ccy + bay_r * math.sin(ak)))
        n_bl = len(bay_loop)
        c_verts = [(px, py, -1.20) for px, py in bay_loop] + [(px, py, -0.48) for px, py in bay_loop]
        c_faces = [
            (i, (i + 1) % n_bl, n_bl + ((i + 1) % n_bl), n_bl + i)
            for i in range(n_bl)
        ] + [tuple(reversed(range(n_bl))), tuple(range(n_bl, 2 * n_bl))]
        cut_mat = bpy.data.materials.new(f"__NacBayCut_{suffix}")
        nac.data.materials.append(cut_mat)
        cut_idx = list(nac.data.materials).index(cut_mat)
        cutter = mesh_object(f"NacBayCutter_{suffix}", c_verts, c_faces, exterior, cut_mat, smooth=False)
        bpy.ops.object.select_all(action="DESELECT")
        nac.select_set(True)
        bpy.context.view_layer.objects.active = nac
        bm_mod = nac.modifiers.new("CutWheelBay", "BOOLEAN")
        bm_mod.operation = "DIFFERENCE"
        bm_mod.solver = "EXACT"
        bm_mod.object = cutter
        bpy.ops.object.modifier_apply(modifier=bm_mod.name)
        bpy.data.objects.remove(cutter, do_unlink=True)

        bm_n = bmesh.new()
        bm_n.from_mesh(nac.data)
        drop_f = [f for f in bm_n.faces if f.material_index == cut_idx]
        if drop_f:
            bmesh.ops.delete(bm_n, geom=drop_f, context="FACES")
        bmesh.ops.remove_doubles(bm_n, verts=bm_n.verts, dist=0.0002)
        bmesh.ops.recalc_face_normals(bm_n, faces=bm_n.faces)
        # Verify upper nacelle skin points +Z outward
        top_nz = [f.normal.z for f in bm_n.faces if f.calc_center_median().z > 0.25]
        if top_nz and sum(top_nz) < 0.0:
            bmesh.ops.reverse_faces(bm_n, faces=bm_n.faces)
        bm_n.to_mesh(nac.data)
        bm_n.free()
        nac.data.materials.pop(index=cut_idx)
        bpy.data.materials.remove(cut_mat)
        nac.data.update()
        es_n = nac.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es_n.use_edge_angle = True
        es_n.split_angle = math.radians(36.0)
        es_n.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es_n.name)
        set_part_tag(nac, 2)

        # Build recessed inward-facing dark wheel-well liner & flush rim collar following exact
        # curved nacelle lower skin _nac_belly_z(px, py) (zero protruding wall or backface cull!)
        l_verts, l_faces = [], []
        rim_v, rim_f = [], []
        z_roof = -0.44
        for i, (px, py) in enumerate(bay_loop):
            z_skin_p = _nac_belly_z(px, py)
            z_bot_p = z_skin_p + 0.004
            l_verts.append((px, py, z_bot_p))
            l_verts.append((px, py, z_roof))
            p_prev = bay_loop[(i - 1) % n_bl]
            p_next = bay_loop[(i + 1) % n_bl]
            tx_e, ty_e = p_next[0] - p_prev[0], p_next[1] - p_prev[1]
            tlen = max(1e-6, math.hypot(tx_e, ty_e))
            nx_e, ny_e = ty_e / tlen, -tx_e / tlen
            px_o, py_o = px + nx_e * 0.020, py + ny_e * 0.020
            z_skin_o = _nac_belly_z(px_o, py_o)
            rim_v.append((px, py, z_skin_p - 0.001))
            rim_v.append((px_o, py_o, z_skin_o - 0.001))
        for i in range(n_bl):
            ni = (i + 1) % n_bl
            l_faces.append((2 * i, 2 * i + 1, 2 * ni + 1, 2 * ni))
            rim_f.append((2 * i, 2 * ni, 2 * ni + 1, 2 * i + 1))
        # Closed bay roof (downward-facing into wheel well)
        roof_base = len(l_verts)
        l_verts.append((x, 0.5 * (y_bay_fwd + y_bay_aft), z_roof))
        for i in range(n_bl):
            ni = (i + 1) % n_bl
            l_faces.append((roof_base, 2 * ni + 1, 2 * i + 1))
        well_obj = mesh_object(f"NacelleWheelWell{suffix}", l_verts, l_faces, exterior, mats["exhaust_bore"], smooth=False)
        bm_wl = bmesh.new()
        bm_wl.from_mesh(well_obj.data)
        # Ensure concave wheel-bay roof faces DOWNWARD (-Z) and walls face INWARD toward bay center!
        bay_mid = Vector((x, 0.5 * (y_bay_fwd + y_bay_aft), -0.65))
        for f in bm_wl.faces:
            fc = f.calc_center_median()
            if abs(f.normal.z) > 0.5:
                if f.normal.z > 0.0:
                    f.normal_flip()
            else:
                to_in = Vector((bay_mid.x - fc.x, bay_mid.y - fc.y, 0.0))
                if f.normal.dot(to_in) < 0.0:
                    f.normal_flip()
        bm_wl.to_mesh(well_obj.data)
        bm_wl.free()
        well_obj.data.update()

        rim_obj = mesh_object(f"NacelleWheelWellRim{suffix}", rim_v, rim_f, exterior, mats["metal_strut"], smooth=False)
        bm_rm = bmesh.new()
        bm_rm.from_mesh(rim_obj.data)
        for f in bm_rm.faces:
            if f.normal.z > 0.0:
                f.normal_flip()
        bm_rm.to_mesh(rim_obj.data)
        bm_rm.free()
        rim_obj.data.update()
        for ry_r in (wy_bay + 0.04, wy_bay - 0.34, wy_bay - 0.72):
            box(f"NacelleBayRib{suffix}_{ry_r:+.2f}", (x, ry_r, z_roof - 0.018),
                (bay_hw * 1.88, 0.018, 0.032), exterior, mats["metal_strut"])

        # Subtle dark spinner-cowl clearance gap collar directly behind the brushed backplate
        cylinder(f"CowlSpinnerGap{suffix}", (x, _y(1.298), NACELLE_Z),
                 0.238, 0.014, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=32)

        # 2. Sculpted Nose Chin Oil-Cooler Intake Scoop under each DB 605B-1 cowl
        mouth_top = -0.18
        mouth_bot = nacelle_bottom(1.58)
        zc_ch = 0.5 * (mouth_top + mouth_bot)
        zr_ch = max(0.08, 0.5 * (mouth_top - mouth_bot))
        chin_rings = [
            superellipse_ring(x, _y(1.44), zc_ch + 0.01, 0.29, zr_ch * 0.90, 2.8, 3.4, 24),
            superellipse_ring(x, _y(1.56), zc_ch, 0.34, zr_ch * 1.00, 2.8, 3.4, 24),
            superellipse_ring(x, _y(1.98), zc_ch + 0.01, 0.34, zr_ch * 0.98, 2.8, 3.4, 24),
            superellipse_ring(x, _y(2.38), zc_ch + 0.04, 0.27, zr_ch * 0.72, 2.8, 3.2, 24),
            superellipse_ring(x, _y(2.68), zc_ch + 0.08, 0.14, zr_ch * 0.35, 2.6, 2.8, 24),
        ]
        chin_obj = loft(f"ChinScoop{suffix}", chin_rings, exterior, mats["airframe"],
                        cap_start=False, cap_end=True, split_angle_deg=42.0)
        set_part_tag(chin_obj, 2)
        # Rolled brushed-metal chin intake lip, honeycomb oil-cooler core, splitter & vanes
        lip_rings = [
            superellipse_ring(x, _y(1.425), zc_ch + 0.01, 0.282, zr_ch * 0.87, 2.8, 3.4, 24),
            superellipse_ring(x, _y(1.465), zc_ch + 0.01, 0.304, zr_ch * 0.93, 2.8, 3.4, 24),
            superellipse_ring(x, _y(1.510), zc_ch + 0.01, 0.252, zr_ch * 0.75, 2.8, 3.4, 24),
        ]
        loft(f"ChinLip{suffix}", lip_rings, exterior, mats["metal_hub"],
             cap_start=False, cap_end=False, split_angle_deg=44.0)
        box(f"ChinCore{suffix}", (x, _y(1.54), zc_ch + 0.01),
            (0.42, 0.055, zr_ch * 1.35), exterior, mats["radiator_core"])
        box(f"ChinSplitter{suffix}", (x, _y(1.48), zc_ch + 0.01),
            (0.44, 0.095, 0.014), exterior, mats["metal_strut"])
        for vx in (-0.12, 0.0, 0.12):
            box(f"ChinVane{suffix}_{vx:+.2f}", (x + vx, _y(1.49), zc_ch + 0.01),
                (0.012, 0.075, zr_ch * 1.25), exterior, mats["metal_strut"])
        # Chin exit flap & dark exhaust duct under cowl
        box(f"ChinExitBore{suffix}", (x, _y(2.38), zc_ch - zr_ch * 0.35),
            (0.36, 0.14, 0.09), exterior, mats["exhaust_bore"])
        box(f"ChinExitFlap{suffix}", (x, _y(2.44), zc_ch - zr_ch * 0.55),
            (0.38, 0.18, 0.018), exterior, mats["hot_steel"],
            rotation=(math.radians(-14.0), 0.0, 0.0))

        # 3. Starboard Supercharger Ram-Air Elbow Scoop on EACH DB 605B-1 Cowling
        # Sits cleanly along upper-starboard cheek of each nacelle (+X side of nacelle)
        sc_x = x + 0.46
        sc_z = 0.16
        sc_rings = [
            ellipse_y(sc_x + 0.032, _y(1.76), sc_z, 0.056, 0.054, 14),
            ellipse_y(sc_x + 0.056, _y(1.94), sc_z, 0.068, 0.064, 14),
            ellipse_y(sc_x + 0.050, _y(2.28), sc_z - 0.01, 0.062, 0.058, 14),
            ellipse_y(sc_x + 0.025, _y(2.60), sc_z - 0.025, 0.046, 0.044, 14),
            ellipse_y(sc_x - 0.020, _y(2.84), sc_z - 0.035, 0.024, 0.024, 14),
        ]
        sc_obj = loft(f"SuperchargerScoop{suffix}", sc_rings, exterior, mats["airframe"],
                      cap_start=False, cap_end=True, split_angle_deg=44.0)
        set_part_tag(sc_obj, 2)
        clean_tube(f"SuperchargerLip{suffix}", sc_rings[0] + sc_rings[0][:1],
                   0.010, exterior, mats["metal_hub"], sides=6)
        cylinder(f"SuperchargerBore{suffix}", (sc_x + 0.032, _y(1.79), sc_z),
                 0.048, 0.034, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=12)

        # 4. Iconic NJG Night-Fighter Exhaust Flame-Damper Shrouds (Flammendämpfer)
        # Elongated sculpted glare-shield shrouds on BOTH flanks of each DB 605B-1 nacelle
        # with forward cooling air intake lip, mounting brackets, and 6 slotted louver bores!
        for f_side, f_tag in ((-1.0, "Port"), (1.0, "Stbd")):
            ex_z = -0.14
            ex_x = x + f_side * 0.455
            # Backing heat-shield plate flush against nacelle side
            box(f"FlamePlate{suffix}{f_tag}", (ex_x - f_side * 0.008, _y(2.12), ex_z),
                (0.016, 1.06, 0.13), exterior, mats["hot_steel"])
            # Sculpted sheet-metal Flammendämpfer shroud tube (flared intake front, tapered slotted tail)
            shroud_rings = [
                superellipse_ring(ex_x + f_side * 0.036, _y(1.52), ex_z, 0.034, 0.048, 2.6, 2.6, 18),
                superellipse_ring(ex_x + f_side * 0.068, _y(1.64), ex_z, 0.054, 0.066, 2.8, 2.8, 18),
                superellipse_ring(ex_x + f_side * 0.072, _y(2.44), ex_z, 0.056, 0.068, 2.8, 2.8, 18),
                superellipse_ring(ex_x + f_side * 0.058, _y(2.68), ex_z - 0.010, 0.044, 0.054, 2.6, 2.6, 18),
                superellipse_ring(ex_x + f_side * 0.032, _y(2.82), ex_z - 0.016, 0.026, 0.034, 2.4, 2.4, 18),
            ]
            loft(f"FlameDamperShroud{suffix}{f_tag}", shroud_rings, exterior, mats["exhaust"],
                 cap_start=False, cap_end=False, split_angle_deg=44.0)
            # Forward ram-cooling intake rim & rear dark exhaust exit bore
            clean_tube(f"FlameDamperFrontRim{suffix}{f_tag}", shroud_rings[0] + shroud_rings[0][:1],
                       0.008, exterior, mats["hot_steel"], sides=6)
            cylinder(f"FlameDamperRearBore{suffix}{f_tag}", (ex_x + f_side * 0.032, _y(2.81), ex_z - 0.016),
                     0.024, 0.024, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=10)
            # 6 individual DB 605 ejector stubs + slotted louver exhaust bores tucked along the shroud
            for si in range(6):
                st_e = 1.66 + si * 0.165
                p0 = (ex_x + f_side * 0.005, _y(st_e), ex_z - 0.008)
                p1 = (ex_x + f_side * 0.095, _y(st_e + 0.075), ex_z - 0.034)
                cylinder_between(f"ExhaustStub{suffix}{f_tag}_{si}", p0, p1, 0.018,
                                 exterior, mats["exhaust"], vertices=8)
                cylinder(f"ExhaustLouverBore{suffix}{f_tag}_{si}", p1, 0.014, 0.016,
                         exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=6)
            # 3 machined mounting straps/brackets clamping shroud to cowling
            for st_b in (1.72, 2.12, 2.52):
                box(f"FlameBracket{suffix}{f_tag}_{st_b:.2f}",
                    (ex_x + f_side * 0.032, _y(st_b), ex_z + 0.056),
                    (0.068, 0.026, 0.016), exterior, mats["metal_strut"])

        # 5. Iconic Bf 110 Underwing Coolant Radiator Baths (outboard of nacelles, |X| = 3.72 m)
        # Positioned strictly ahead of the 0.78c flap hinge line so the exit flap clears deployed FlapL/R.
        rx_u = side * 3.72
        t_rad = rx_u / SPAN_HALF
        _, r_chord, r_le, _ = wing_planform(t_rad)
        p_wlo = wing_point(t_rad, 0.45, False)
        r_y0 = r_le - 0.22 * r_chord
        r_y1 = r_le - 0.68 * r_chord
        r_ztop = p_wlo[2] + 0.02
        urad_rings = [
            superellipse_ring(rx_u, r_y0, r_ztop - 0.11, 0.26, 0.115, 3.0, 3.4, 20),
            superellipse_ring(rx_u, r_y0 - 0.14, r_ztop - 0.135, 0.30, 0.140, 3.0, 3.6, 20),
            superellipse_ring(rx_u, r_y1 + 0.24, r_ztop - 0.130, 0.30, 0.135, 3.0, 3.6, 20),
            superellipse_ring(rx_u, r_y1, r_ztop - 0.085, 0.24, 0.085, 3.0, 3.2, 20),
        ]
        urad_obj = loft(f"UnderwingRad{suffix}", urad_rings, exterior, mats["airframe"],
                        cap_start=False, cap_end=False, split_angle_deg=42.0)
        set_part_tag(urad_obj, 2)
        clean_tube(f"UnderwingRadLip{suffix}", urad_rings[0] + urad_rings[0][:1],
                   0.011, exterior, mats["metal_hub"], sides=6)
        box(f"UnderwingRadCore{suffix}", (rx_u, r_y0 - 0.08, r_ztop - 0.115),
            (0.42, 0.05, 0.17), exterior, mats["radiator_core"])
        box(f"UnderwingRadVane{suffix}", (rx_u, r_y0 - 0.05, r_ztop - 0.115),
            (0.014, 0.08, 0.16), exterior, mats["metal_strut"])
        # Adjustable rear exit cooling flap + dark exit cavity + actuator rod
        box(f"UnderwingRadExit{suffix}", (rx_u, r_y1 + 0.03, r_ztop - 0.085),
            (0.40, 0.10, 0.11), exterior, mats["exhaust_bore"])
        box(f"UnderwingRadFlap{suffix}", (rx_u, r_y1 - 0.06, r_ztop - 0.135),
            (0.44, 0.20, 0.018), exterior, mats["hot_steel"],
            rotation=(math.radians(-16.0), 0.0, 0.0))
        cylinder_between(
            f"UnderwingRadAct{suffix}",
            (rx_u, r_y1 + 0.02, r_ztop - 0.04),
            (rx_u, r_y1 - 0.08, r_ztop - 0.14),
            0.009, exterior, mats["chrome"], vertices=6,
        )

        # 6. Broad-Blade VDM Propellers (`PropellerL/R`) with Spiral-Painted Spinners & Root Cuffs
        prop = empty(f"Propeller{suffix}", (x, _y(PROP_S), NACELLE_Z), exterior)

        spin_profile = (
            (SPINNER_TIP_S, 0.014),
            (0.96, 0.072),
            (1.04, 0.135),
            (1.14, 0.192),
            (1.26, 0.236),
            (1.36, 0.252),
            (1.42, 0.256),
            (1.45, 0.145),
        )
        spin_rings = [
            ellipse_y(x, _y(st_s), NACELLE_Z, rad_s, rad_s, 32)
            for st_s, rad_s in spin_profile
        ]
        spinner = loft(f"Spinner{suffix}", spin_rings, exterior, mats["spinner"],
                       cap_start=True, cap_end=True, split_angle_deg=45.0)
        parent_keep(spinner, prop)

        # Brushed aluminum spinner backplate ring
        backplate = cylinder(f"SpinnerBackplate{suffix}", (x, _y(1.425), NACELLE_Z),
                             0.260, 0.018, exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=32)
        parent_keep(backplate, prop)

        # Iconic Luftwaffe White Spiral Ribbon painted flush around the dark parabolic spinner!
        def _spin_radius(st_q: float) -> float:
            for (s0, r0), (s1, r1) in zip(spin_profile, spin_profile[1:]):
                if st_q <= s1:
                    f_q = max(0.0, min(1.0, (st_q - s0) / max(1e-6, s1 - s0)))
                    return r0 + (r1 - r0) * f_q
            return spin_profile[-1][1]

        sp_verts = []
        sp_faces = []
        n_sp = 64
        st_start, st_end = 0.925, 1.405
        turns = 1.35
        for i in range(n_sp + 1):
            u = i / n_sp
            st_c = st_start + (st_end - st_start) * u
            ang_c = side * (u * turns * math.tau)
            half_ang = 0.26 + 0.30 * u  # bold iconic Luftwaffe NJG white spiral band
            r_c = _spin_radius(st_c) + 0.0030
            for d_ang in (-half_ang, half_ang):
                a_p = ang_c + d_ang
                sp_verts.append((x + r_c * math.cos(a_p), _y(st_c), NACELLE_Z + r_c * math.sin(a_p)))
        for i in range(n_sp):
            b0 = i * 2
            sp_faces.append((b0, b0 + 1, b0 + 3, b0 + 2))
        spiral = mesh_object(f"SpinnerSpiral{suffix}", sp_verts, sp_faces,
                             exterior, mats["spinner_spiral"], smooth=True, split_angle_deg=55.0)
        parent_keep(spiral, prop)

        # 3 broad-chord VDM paddle blades + machined root pitch cuffs
        # Keep "Blades" in names so blueprint_score.py `--hide-blades` hides them cleanly!
        blade_sec = (
            (-0.50, 0.00), (-0.42, 0.28), (-0.28, 0.44), (-0.08, 0.50), (0.14, 0.44),
            (0.34, 0.30), (0.46, 0.14), (0.50, 0.00), (0.44, -0.14), (0.28, -0.28),
            (0.08, -0.36), (-0.16, -0.38), (-0.34, -0.32), (-0.44, -0.18),
        )
        blade_stations = (
            (0.22, 0.135, 46.0, 0.056),
            (0.36, 0.205, 42.0, 0.050),
            (0.54, 0.275, 36.5, 0.042),
            (0.76, 0.320, 31.5, 0.035),
            (1.02, 0.332, 26.5, 0.029),
            (1.26, 0.305, 22.8, 0.024),
            (1.46, 0.250, 20.0, 0.019),
            (1.60, 0.175, 18.2, 0.015),
            (1.67, 0.105, 17.2, 0.012),
            (PROP_RADIUS, 0.045, 16.5, 0.009),
        )
        blade_meshes = []
        cuff_meshes = []
        for j in range(3):
            theta = math.pi * 0.5 + j * math.tau / 3.0 + math.radians(16.0)
            rx, rz = math.cos(theta), math.sin(theta)
            tx, tz = -rz, rx
            b_rings = []
            for r, chord, pitch_deg, thick in blade_stations:
                a = math.radians(pitch_deg)
                cx = x + rx * r
                cz = NACELLE_Z + rz * r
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
            blade_meshes.append(
                loft(f"PropellerBlades{suffix}_{j}", b_rings, exterior, mats["prop_blade"],
                     cap_start=True, cap_end=True, split_angle_deg=48.0)
            )
            cuff_meshes.append(
                cylinder_between(
                    f"PropellerBladesCuff{suffix}_{j}",
                    (x + rx * 0.17, _y(PROP_S), NACELLE_Z + rz * 0.17),
                    (x + rx * 0.31, _y(PROP_S), NACELLE_Z + rz * 0.31),
                    0.056, exterior, mats["metal_strut"], vertices=12,
                )
            )
        parent_keep(join_meshes(f"PropellerBlades{suffix}", blade_meshes, exterior), prop)
        parent_keep(join_meshes(f"PropellerBladesCuffs{suffix}", cuff_meshes, exterior), prop)


# ---------------------------------------------------------------------------
# Articulated Taildragger Undercarriage (Exact Ground Contacts & Node Names)
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    """Articulated Bf 110 G-4 main undercarriage (`GearMainL/R`, exact contact -1.75 m)
    and tailwheel (`GearTail`, exact contact -0.50 m), preserving ALL contract nodes.
    """
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X
        wy = _y(MAIN_WHEEL_S)
        wz = ground_z(wy) + MAIN_WHEEL_R  # -1.75 + 0.33 = -1.420 m
        top_z = -0.56
        width = 0.23
        pivot = empty(f"GearMain{suffix}", (x, _y(3.60), top_z), exterior)

        # Wheel-well liner is built flush into the carved ventral nacelle bay in build_nacelles_and_props
        leg_parts = []
        chrome_parts = []
        axle_parts = []
        hub_parts = []
        detail_parts = []

        # Upper trunnion cross-beam & mid brace
        leg_parts.append(cylinder(f"GearTrunnion{suffix}", (x, _y(3.60), top_z),
                                  0.048, 0.42, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12))
        # Twin articulated oleo legs + machined collars + gleaming chrome pistons + aft drag braces
        for delta in (-0.165, 0.165):
            p_top = (x + delta, _y(3.60), top_z)
            p_mid = (x + delta * 0.94, wy + 0.08, -1.04)
            p_bot = (x + delta * 0.88, wy, wz)
            leg_parts.append(cylinder_between(f"GearOleo{suffix}_{delta:+.2f}", p_top, p_mid,
                                              0.052, exterior, mats["metal_strut"], vertices=14))
            hub_parts.append(cylinder(f"GearCollar{suffix}_{delta:+.2f}", p_mid, 0.064, 0.060,
                                      exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=12))
            chrome_parts.append(cylinder_between(f"GearPiston{suffix}_{delta:+.2f}", p_mid, p_bot,
                                                 0.036, exterior, mats["chrome"], vertices=12))
            # Aft folding retraction drag brace
            leg_parts.append(cylinder_between(
                f"GearDragBrace{suffix}_{delta:+.2f}",
                (x + delta * 0.90, wy - 0.72, top_z + 0.02),
                (x + delta * 0.94, wy + 0.08, -0.96),
                0.026, exterior, mats["metal_strut"], vertices=10,
            ))

        # Diagonal X-brace between twin oleos + torque scissor links
        leg_parts.append(cylinder_between(
            f"GearCrossA{suffix}", (x - 0.15, _y(3.54), -0.68), (x + 0.15, wy + 0.08, -0.98),
            0.018, exterior, mats["metal_strut"], vertices=8,
        ))
        leg_parts.append(cylinder_between(
            f"GearCrossB{suffix}", (x + 0.15, _y(3.54), -0.68), (x - 0.15, wy + 0.08, -0.98),
            0.018, exterior, mats["metal_strut"], vertices=8,
        ))
        knee = (x + 0.15, wy - 0.18, -1.22)
        leg_parts.append(cylinder_between(f"GearScissorUp{suffix}", (x + 0.15, wy + 0.06, -1.06), knee,
                                          0.015, exterior, mats["metal_strut"], vertices=8))
        leg_parts.append(cylinder_between(f"GearScissorLo{suffix}", knee, (x + 0.14, wy - 0.01, -1.39),
                                          0.015, exterior, mats["metal_strut"], vertices=8))
        hub_parts.append(cylinder(f"GearScissorPin{suffix}", knee, 0.020, 0.052,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=8))

        # Curved sheet-metal mudguard fairing over the upper-aft main tyre arc
        mg_rings = []
        for a_deg in range(42, 154, 18):
            a = math.radians(a_deg)
            r_mg = MAIN_WHEEL_R + 0.036
            cy_m = wy + r_mg * math.cos(a)
            cz_m = wz + r_mg * math.sin(a)
            mg_rings.append([
                (x - 0.125, cy_m, cz_m),
                (x + 0.125, cy_m, cz_m),
                (x + 0.125, cy_m - 0.011 * math.cos(a), cz_m - 0.011 * math.sin(a)),
                (x - 0.125, cy_m - 0.011 * math.cos(a), cz_m - 0.011 * math.sin(a)),
            ])
        leg_parts.append(loft(f"GearMudguard{suffix}", mg_rings, exterior, mats["metal_strut"],
                              cap_start=True, cap_end=True, split_angle_deg=45.0))

        # Flexible hydraulic brake line routed along inboard oleo
        detail_parts.append(clean_tube(
            f"GearBrakeLine{suffix}",
            [
                (x - side * 0.18, _y(3.56), -0.66),
                (x - side * 0.19, wy + 0.10, -0.96),
                (x - side * 0.18, wy + 0.04, -1.20),
                (x - side * 0.14, wy, wz),
            ],
            0.009, exterior, mats["dark_ext"], sides=6,
        ))

        # Axle (`GearAxleL/R`), cast bolted wheel hub (`GearHubL/R`) & brake drum
        axle_parts.append(cylinder(f"GearAxleCore{suffix}", (x, wy, wz), 0.042, width * 1.48,
                                   exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14))
        hub_parts.append(cylinder(f"GearHubCore{suffix}", (x, wy, wz), MAIN_WHEEL_R * 0.48, width * 0.96,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=22))
        leg_parts.append(cylinder(f"GearHubCap{suffix}", (x, wy, wz), MAIN_WHEEL_R * 0.22, width * 1.10,
                                  exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=14))
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                detail_parts.append(cylinder(
                    f"GearBolt{suffix}_{bi}_{fs:+.0f}",
                    (x + fs * width * 0.48, wy + 0.115 * math.cos(ba), wz + 0.115 * math.sin(ba)),
                    0.012, 0.018, exterior, mats["dark_ext"], axis=(1, 0, 0), vertices=6,
                ))

        # Contoured diamond-tread Continental tyre (`GearWheelL/R`, EXACT radius 0.33 m!)
        wheel = contoured_tyre(f"GearWheel{suffix}", (x, wy, wz), MAIN_WHEEL_R, width,
                               exterior, mats["tyre"], radial_seg=36, diamond_tread=True)

        # Twin curved nacelle-contoured clamshell main-gear bay doors hinged FLUSH along
        # the carved ventral nacelle cutout edges (hanging visibly open flanking the struts!)
        door_meshes = []
        y_d_fwd = wy + 0.23
        y_d_aft = wy - 0.95
        door_st = [
            (0.00, 0.18, 0.010),
            (0.08, 0.25, 0.013),
            (0.24, 0.28, 0.014),
            (0.76, 0.27, 0.014),
            (0.92, 0.22, 0.012),
            (1.00, 0.15, 0.009),
        ]
        n_arc_d = 6
        for ds, dlbl in ((-1.0, "In"), (1.0, "Out")):
            d_rings = []
            for frac, depth, thick in door_st:
                yd = y_d_fwd + (y_d_aft - y_d_fwd) * frac
                st_d = NOSE_Y - yd
                hx = x + ds * 0.258
                # Account for superellipse belly upward curvature (~0.06 m higher at |dx|=0.258 than keel)
                hz = nacelle_bottom(st_d) + 0.062
                ring = []
                # Outer convex belly-contoured face (hinge top -> lower lip)
                for j in range(n_arc_d):
                    u = j / (n_arc_d - 1)
                    camber = 0.022 * math.sin(math.pi * u)
                    px = hx + ds * (0.042 * u + camber + thick * 0.5)
                    pz = hz - depth * u
                    ring.append((px, yd, pz))
                # Inner concave face (lower lip -> hinge top)
                for j in range(n_arc_d - 1, -1, -1):
                    u = j / (n_arc_d - 1)
                    camber = 0.022 * math.sin(math.pi * u)
                    px = hx + ds * (0.042 * u + camber - thick * 0.5)
                    pz = hz - depth * u
                    ring.append((px, yd, pz))
                d_rings.append(ring)
            door = loft(
                f"GearBayDoor{suffix}{dlbl}",
                d_rings,
                exterior,
                mats["airframe"],
                cap_start=True,
                cap_end=True,
                split_angle_deg=42.0,
            )
            set_part_tag(door, 6)
            door_meshes.append(door)
            # Subtle hinge brackets anchoring door top edge to nacelle bay rim
            for hf in (0.18, 0.52, 0.84):
                yd_h = y_d_fwd + (y_d_aft - y_d_fwd) * hf
                hz_h = nacelle_bottom(NOSE_Y - yd_h) + 0.012
                detail_parts.append(cylinder(
                    f"GearDoorHinge{suffix}{dlbl}_{hf:.2f}",
                    (x + ds * 0.268, yd_h, hz_h),
                    0.012, 0.055, exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=8,
                ))

        parent_keep(maybe_join(f"GearLeg{suffix}", leg_parts, exterior), pivot)
        parent_keep(maybe_join(f"GearAxle{suffix}", axle_parts, exterior), pivot)
        parent_keep(maybe_join(f"GearHub{suffix}", hub_parts, exterior), pivot)
        parent_keep(maybe_join(f"GearChrome{suffix}", chrome_parts, exterior), pivot)
        parent_keep(maybe_join(f"GearDetail{suffix}", detail_parts, exterior), pivot)
        parent_keep(wheel, pivot)
        parent_keep(maybe_join(f"GearDoors{suffix}", door_meshes, exterior), pivot)

    # --- Tailwheel (`GearTail`, `GearTailLeg`, `GearTailWheel`, EXACT bottom -0.50 m!) ---
    ty = _y(TAIL_WHEEL_S)
    tz = ground_z(ty) + TAIL_WHEEL_R  # -0.50 + 0.17 = -0.330 m
    tail_top = float(FUSELAGE_BOTTOM(ty + 0.25)) + 0.06
    tail_pivot = empty("GearTail", (0.0, ty + 0.25, tail_top), exterior)

    t_leg = []
    t_chrome = []
    t_hub = []
    z_mid = 0.5 * (tail_top + tz) + 0.04
    t_leg.append(cylinder_between("GearTailOleo", (0.0, ty + 0.25, tail_top), (0.0, ty + 0.08, z_mid),
                                  0.036, exterior, mats["metal_strut"], vertices=12))
    t_hub.append(cylinder("GearTailCollar", (0.0, ty + 0.08, z_mid), 0.046, 0.042,
                          exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=10))
    t_chrome.append(cylinder_between("GearTailPiston", (0.0, ty + 0.08, z_mid), (0.0, ty + 0.03, tz + 0.14),
                                     0.025, exterior, mats["chrome"], vertices=10))
    t_leg.append(box("GearTailCrown", (0.0, ty + 0.02, tz + 0.14), (0.16, 0.058, 0.036),
                     exterior, mats["metal_strut"]))
    for fx in (-0.075, 0.075):
        t_leg.append(cylinder_between(f"GearTailFork_{fx:+.2f}", (fx, ty + 0.02, tz + 0.14),
                                      (fx, ty, tz), 0.016, exterior, mats["metal_strut"], vertices=8))
    t_leg.append(cylinder_between("GearTailBrace", (0.0, ty + 0.48, tail_top + 0.02),
                                  (0.0, ty + 0.10, z_mid + 0.02), 0.020, exterior, mats["metal_strut"], vertices=8))
    t_hub.append(cylinder("GearTailAxle", (0.0, ty, tz), 0.020, 0.17,
                          exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=10))
    t_hub.append(cylinder("GearTailHubCore", (0.0, ty, tz), TAIL_WHEEL_R * 0.50, 0.105,
                          exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=16))
    t_wheel = contoured_tyre("GearTailWheel", (0.0, ty, tz), TAIL_WHEEL_R, 0.10,
                             exterior, mats["tyre"], radial_seg=24, diamond_tread=False)

    parent_keep(maybe_join("GearTailLeg", t_leg, exterior), tail_pivot)
    parent_keep(maybe_join("GearTailChrome", t_chrome, exterior), tail_pivot)
    parent_keep(maybe_join("GearTailHub", t_hub, exterior), tail_pivot)
    parent_keep(t_wheel, tail_pivot)


# ---------------------------------------------------------------------------
# FuG 220b Lichtenstein SN-2 Radar Array ("Hirschgeweih"), Armament & Details
# ---------------------------------------------------------------------------

RADAR_ROOT_S = 0.18
RADAR_STRUT_FORWARD = 0.20
RADAR_MAST_FORWARD = 0.83
RADAR_MAST_RADIAL = 0.42
RADAR_DIPOLE_LEN = 0.19
RADAR_DIPOLE_SPLAY_DEG = 18.0


def radar_roots():
    y = _y(RADAR_ROOT_S)
    return [fuselage_surface_point(y, math.radians(a), offset=0.999) for a in (45.0, 135.0, 225.0, 315.0)]


def build_radar(exterior, mats):
    """Precision FuG 220b Lichtenstein SN-2 radar array with aerodynamic fairing boots,
    diagonal bracing stays, ceramic stand-off insulators, junction clamps & cross-dipoles,
    preserving ALL 17 exact `Radar*` contract nodes.
    """
    root = empty("Radar", (0.0, NOSE_Y, NOSE_Z), exterior)
    insulator_parts = []
    clamp_parts = []

    for angle_deg, p0 in zip((45.0, 135.0, 225.0, 315.0), radar_roots()):
        ang = math.radians(angle_deg)
        radial = (math.cos(ang), math.sin(ang))
        tangent = (-radial[1], radial[0])
        base = (
            p0[0] + 0.02 * radial[0],
            p0[1] + RADAR_STRUT_FORWARD,
            p0[2] + 0.02 * radial[1],
        )
        tip = (
            base[0] + RADAR_MAST_RADIAL * radial[0],
            base[1] + RADAR_MAST_FORWARD,
            base[2] + RADAR_MAST_RADIAL * radial[1],
        )

        # 1. `RadarStrut{deg}`: root aerodynamic fairing boot + tubular base strut
        strut_parts = []
        v_p0 = Vector(p0)
        v_base = Vector(base)
        v_dir = (v_base - v_p0).normalized()
        # Sculpted aerodynamic fairing boot anchored cleanly into the nose cone skin
        boot_pts = [
            tuple(v_p0 - v_dir * 0.045),
            tuple(v_p0 + v_dir * 0.015),
            tuple(v_p0 + v_dir * 0.075),
        ]
        # Build tapered conical boot rings
        ref = Vector((0.0, 0.0, 1.0)) if abs(v_dir.z) < 0.85 else Vector((1.0, 0.0, 0.0))
        bn = v_dir.cross(ref).normalized()
        bb = v_dir.cross(bn).normalized()
        boot_rings = []
        for bp, br in zip(boot_pts, (0.036, 0.032, 0.020)):
            vp = Vector(bp)
            boot_rings.append([
                tuple(vp + (bn * math.cos(a) + bb * math.sin(a)) * br)
                for a in (math.tau * k / 12 for k in range(12))
            ])
        strut_parts.append(
            loft(f"RadarBoot{angle_deg:.0f}", boot_rings, exterior, mats["metal_strut"],
                 cap_start=True, cap_end=True, split_angle_deg=45.0)
        )
        strut_parts.append(
            cylinder_between(f"RadarStrutTube{angle_deg:.0f}", p0, base,
                             0.017, exterior, mats["metal_strut"], vertices=16)
        )
        parent_keep(join_meshes(f"RadarStrut{angle_deg:.0f}", strut_parts, exterior), root)

        # 2. `RadarMast{deg}`: precision tapered main tubular mast + diagonal bracing stay
        mast_parts = []
        v_tip = Vector(tip)
        m_dir = (v_tip - v_base).normalized()
        m_mid = v_base + (v_tip - v_base) * 0.48
        # Lower & upper tapered mast sections
        mast_parts.append(
            cylinder_between(f"RadarMastLo{angle_deg:.0f}", base, tuple(m_mid),
                             0.014, exterior, mats["metal_strut"], vertices=16)
        )
        mast_parts.append(
            cylinder_between(f"RadarMastHi{angle_deg:.0f}", tuple(m_mid), tip,
                             0.011, exterior, mats["metal_strut"], vertices=16)
        )
        # Diagonal bracing stay from nose skin back-station to mid-mast collar!
        p_stay_root = fuselage_surface_point(_y(RADAR_ROOT_S + 0.24), ang, offset=0.992)
        p_stay_mid = tuple(v_base + (v_tip - v_base) * 0.34)
        mast_parts.append(
            cylinder_between(f"RadarStay{angle_deg:.0f}", p_stay_root, p_stay_mid,
                             0.0075, exterior, mats["metal_strut"], vertices=8)
        )
        # Crossbar reflector element mid-way back on the SN-2 mast (authentic FuG 220b dipole-reflector pair)
        p_refl = v_base + (v_tip - v_base) * 0.68
        refl_half = 0.145
        p_r0 = tuple(p_refl - Vector((tangent[0], 0.0, tangent[1])) * refl_half)
        p_r1 = tuple(p_refl + Vector((tangent[0], 0.0, tangent[1])) * refl_half)
        mast_parts.append(
            cylinder_between(f"RadarReflector{angle_deg:.0f}", p_r0, p_r1,
                             0.0065, exterior, mats["metal_hub"], vertices=8)
        )
        parent_keep(join_meshes(f"RadarMast{angle_deg:.0f}", mast_parts, exterior), root)

        # Junction clamps & cream ceramic stand-off insulators at base, stay, reflector & tip
        clamp_parts.append(
            cylinder_between(
                f"RadarClampBase{angle_deg:.0f}",
                tuple(v_base - m_dir * 0.022), tuple(v_base + m_dir * 0.024),
                0.022, exterior, mats["metal_hub"], vertices=10,
            )
        )
        clamp_parts.append(
            cylinder_between(
                f"RadarClampStay{angle_deg:.0f}",
                tuple(Vector(p_stay_mid) - m_dir * 0.018), tuple(Vector(p_stay_mid) + m_dir * 0.018),
                0.018, exterior, mats["metal_hub"], vertices=10,
            )
        )
        insulator_parts.append(
            cylinder_between(
                f"RadarInsRefl{angle_deg:.0f}",
                tuple(p_refl - m_dir * 0.016), tuple(p_refl + m_dir * 0.016),
                0.016, exterior, mats["ceramic"], vertices=10,
            )
        )
        insulator_parts.append(
            cylinder_between(
                f"RadarInsTip{angle_deg:.0f}",
                tuple(v_tip - m_dir * 0.018), tuple(v_tip + m_dir * 0.018),
                0.017, exterior, mats["ceramic"], vertices=10,
            )
        )

        # 3. `RadarDipole{deg}{+1,-1}`: precision twin splayed front dipole forks
        splayed = math.radians(RADAR_DIPOLE_SPLAY_DEG)
        for sign in (-1.0, 1.0):
            end = (
                tip[0] + sign * math.sin(splayed) * RADAR_DIPOLE_LEN * tangent[0],
                tip[1] + math.cos(splayed) * RADAR_DIPOLE_LEN,
                tip[2] + sign * math.sin(splayed) * RADAR_DIPOLE_LEN * tangent[1],
            )
            dip_parts = [
                cylinder_between(
                    f"RadarDipTube{angle_deg:.0f}{sign:+.0f}",
                    tip, end, 0.0085, exterior, mats["metal_hub"], vertices=10,
                )
            ]
            # Small dipole tip end-cap ball/collar
            d_u = (Vector(end) - Vector(tip)).normalized()
            dip_parts.append(
                cylinder_between(
                    f"RadarDipCap{angle_deg:.0f}{sign:+.0f}",
                    tuple(Vector(end) - d_u * 0.012), tuple(Vector(end) + d_u * 0.004),
                    0.011, exterior, mats["metal_hub"], vertices=8,
                )
            )
            parent_keep(join_meshes(f"RadarDipole{angle_deg:.0f}{sign:+.0f}", dip_parts, exterior), root)

    parent_keep(maybe_join("RadarInsulators", insulator_parts, exterior), root)
    parent_keep(maybe_join("RadarClamps", clamp_parts, exterior), root)


def build_armament(exterior, mats):
    """Bf 110 G-4/R6 forward nose battery (2x 30 mm MK 108 upper + 2x 20 mm MG 151/20 lower)
    with recessed dark blast troughs, machined muzzle fairings, protruding barrels & gun-bay latches,
    plus detailed rear gunner twin MG 81Z mount.
    """
    # --- 1. Forward Nose Battery: 2x 30 mm MK 108 (upper) + 2x 20 mm MG 151/20 (lower) ---
    nose_guns = (
        # (dx, dz, y_trough_aft, y_exit, y_muzzle, barrel_r, fairing_r, label)
        (-0.11, 0.18, _y(0.75), _y(0.16), _y(-0.04), 0.024, 0.036, "MK108_L"),
        (0.11, 0.18, _y(0.75), _y(0.16), _y(-0.04), 0.024, 0.036, "MK108_R"),
        (-0.13, -0.02, _y(0.82), _y(0.10), _y(-0.14), 0.020, 0.034, "MG151_L"),
        (0.13, -0.02, _y(0.82), _y(0.10), _y(-0.14), 0.020, 0.034, "MG151_R"),
    )
    for dx, dz, y_aft, y_exit, y_muz, r_bar, r_fair, label in nose_guns:
        # Dark recessed blast trough channel tucked along nose cone skin
        t_rings = []
        for frac, rt in ((0.0, r_fair * 1.12), (0.35, r_fair * 1.05), (0.75, r_fair * 0.78), (1.0, r_fair * 0.35)):
            yt = y_exit + (y_aft - y_exit) * frac
            t_rings.append(ellipse_y(dx, yt, dz, rt, rt * 0.90, n=12))
        loft(f"NoseTrough_{label}", t_rings, exterior, mats["exhaust_bore"],
             cap_start=True, cap_end=True, split_angle_deg=48.0)

        # Machined stainless steel blast fairing collar at exit port
        cylinder_between(
            f"NoseFairing_{label}",
            (dx, y_exit - 0.08, dz), (dx, y_exit + 0.08, dz),
            r_fair, exterior, mats["metal_strut"], vertices=12,
        )
        # Heavy blued-steel cannon barrel + muzzle sleeve + dark recessed bore
        cylinder_between(
            f"NoseBarrel_{label}",
            (dx, y_exit - 0.04, dz), (dx, y_muz, dz),
            r_bar, exterior, mats["gun_metal"], vertices=12,
        )
        cylinder_between(
            f"NoseMuzzleSleeve_{label}",
            (dx, y_muz - 0.045, dz), (dx, y_muz - 0.002, dz),
            r_bar * 1.24, exterior, mats["hot_steel"], vertices=12,
        )
        cylinder(
            f"NoseBore_{label}",
            (dx, y_muz + 0.002, dz),
            r_bar * 0.68, 0.010, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=10,
        )

    # Flush metallic gun-bay latches along both hinged nose-bay doors
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        for ly in (3.08, 3.36, 3.62):
            lx = fuselage_side_x(ly, 0.32, sign, offset=0.004)
            box(f"NoseBayLatch{sfx}_{ly:.2f}", (lx, ly, 0.32), (0.008, 0.044, 0.016),
                exterior, mats["metal_hub"])

    # --- 2. Articulated Rear Gunner Twin MG 81Z (GSL-K 81Z) Mount & Barrels (Spec 0106) ---
    # Pivot at exact gunners.json location (0.0, -0.56, 0.90), facing aft (180 deg, +5 deg el)
    yaw_rear = empty("ExteriorTurretYaw_rear", (0.0, -0.56, 0.90), exterior)
    yaw_rear.rotation_euler = (0.0, 0.0, -math.pi)
    pitch_rear = empty("ExteriorTurretPitch_rear", (0.0, 0.0, 0.0), exterior)
    pitch_rear.parent = yaw_rear
    pitch_rear.rotation_euler = (math.radians(5.0), 0.0, 0.0)
    rear_yoke = box("RearMG81ZYoke", (0.0, 0.0, 0.0), (0.16, 0.14, 0.08), exterior, mats["gun_metal"])
    rear_yoke.parent = pitch_rear
    for dx, sfx in ((-0.055, "L"), (0.055, "R")):
        for obj_rg in (
            cylinder_between(f"RearMG81ZRec{sfx}", (dx, -0.10, 0.0), (dx, 0.16, 0.0),
                             0.022, exterior, mats["gun_metal"], vertices=10),
            cylinder_between(f"RearMG81ZJkt{sfx}", (dx, 0.14, 0.0), (dx, 0.42, 0.0),
                             0.017, exterior, mats["gun_metal"], vertices=10),
            cylinder_between(f"RearMG81ZBar{sfx}", (dx, 0.40, 0.0), (dx, 0.62, 0.0),
                             0.011, exterior, mats["gun_metal"], vertices=10),
            cylinder_between(f"RearMG81ZFlash{sfx}", (dx, 0.60, 0.0), (dx, 0.66, 0.0),
                             0.016, exterior, mats["hot_steel"], vertices=10),
            cylinder(f"RearMG81ZBore{sfx}", (dx, 0.664, 0.0),
                     0.010, 0.008, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=8),
        ):
            obj_rg.parent = pitch_rear


def build_details(exterior, mats):
    """Dorsal antenna mast, PeilG VI DF loop, taut HF aerial wire, chrome pitot,
    wingtip navigation lights, tail light & port leading-edge landing light.
    """
    # 1. Streamlined Dorsal Radio Mast behind canopy (offset +0.12 m starboard clear of MG 81Z dead-6 sightline)
    my = _y(4.85)
    m_top_z = float(FUSELAGE_TOP(my))
    mx = 0.12
    mast_top = (mx, my - 0.11, m_top_z + 0.45)
    cylinder_between("AntennaMast", (mx, my, m_top_z - 0.02), mast_top,
                     0.013, exterior, mats["dark_ext"], vertices=8)
    cylinder("AntennaMastBase", (mx, my, m_top_z + 0.01), 0.028, 0.036,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=10)
    # Taut HF aerial wire running from mast tip to starboard fin tip (authentic Bf 110 G-4 rig)
    fin_tip_r = (FIN_MID_X - 0.02, _y(11.45), 1.50)
    clean_tube(
        "AntennaWireMain",
        [mast_top, (FIN_MID_X * 0.48, _y(8.10), 1.32), fin_tip_r],
        0.0035, exterior, mats["dark_ext"], sides=5,
    )

    # 2. Classic Luftwaffe PeilG Circular DF Loop Antenna on aft fuselage spine (s = 6.20)
    df_y = _y(6.20)
    df_z = float(FUSELAGE_TOP(df_y))
    cylinder("DfLoopPost", (0.0, df_y, df_z + 0.025), 0.022, 0.065,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=10)
    df_ring = [
        (0.115 * math.cos(a), df_y, df_z + 0.155 + 0.115 * math.sin(a))
        for a in (math.tau * i / 18 for i in range(19))
    ]
    clean_tube("DfLoopRing", df_ring, 0.011, exterior, mats["metal_hub"], sides=8)

    # 3. Port Wing Chrome Pitot Tube + Mounting Fairing
    px = -6.90
    _, _, le_p, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("PitotBase", (px, le_p - 0.05, pz), (px, le_p + 0.14, pz),
                     0.014, exterior, mats["metal_strut"], vertices=10)
    cylinder_between("PitotProbe", (px, le_p + 0.12, pz), (px, le_p + 0.62, pz),
                     0.008, exterior, mats["chrome"], vertices=10)

    # 4. Wingtip Navigation Lights (port red, starboard green) + White Tail Light
    for sign, sfx, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * (SPAN_HALF - 0.04)
        _, _, tle, tz = wing_planform(tx / SPAN_HALF)
        cylinder(f"NavLightBezel{sfx}", (tx, tle - 0.08, tz), 0.024, 0.036,
                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=10)
        cylinder(f"NavLightLens{sfx}", (tx, tle - 0.065, tz), 0.019, 0.032,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    cylinder("TailLightLens", (0.0, _y(FUSELAGE_END_S) - 0.008, 0.56), 0.018, 0.032,
             exterior, mats["tail_lens"], axis=(0, 1, 0), vertices=10)

    # 5. Port Wing Leading-Edge Landing Light Housing (tucked flush into wing LE at X = -4.35 m)
    lx_l = -4.35
    _, _, le_l, lz_l = wing_planform(lx_l / SPAN_HALF)
    cylinder("LandingLightHousing", (lx_l, le_l - 0.065, lz_l - 0.008), 0.052, 0.045,
             exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=14)
    cylinder("LandingLightLens", (lx_l, le_l - 0.036, lz_l - 0.008), 0.046, 0.014,
             exterior, mats["tail_lens"], axis=(0, 1, 0), vertices=14)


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
        print(f"[bf110] baked {out_npy} ({arr.shape})")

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
# Materials, Cockpit-Safe Consolidation & Diagnostics
# ---------------------------------------------------------------------------


def create_materials(texture_dir: Path, fast: bool) -> dict[str, bpy.types.Material]:
    paint_path = str(texture_dir / "bf110_g4_paint_albedo.png")
    normal_path = str(texture_dir / "bf110_g4_camo_normal.png")
    orm_path = str(texture_dir / "bf110_g4_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.57, 0.63, 0.68, 1.0]),
            (normal_path, [0.5, 0.5, 1.0, 1.0]),
            (orm_path, [1.0, 0.62, 0.04, 1.0]),
        ):
            if not os.path.exists(path):
                img = bpy.data.images.new(os.path.basename(path), 8, 8)
                img.pixels = rgba * 64
                img.filepath_raw = path
                img.file_format = "PNG"
                img.save()

    skin_mat = (
        material("airframe", (0.57, 0.63, 0.68), roughness=0.60, metallic=0.04)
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
        # EXACT material names expected on ExteriorStatic by AircraftVisual.cs & bf110-g4_cockpit.glb!
        "airframe": skin_mat,
        "glass": material("glass", (0.24, 0.34, 0.38), roughness=0.06, metallic=0.08, alpha=0.30, double_sided=True),
        "frame": material("frame", (0.14, 0.16, 0.18), roughness=0.56, metallic=0.22),
        # Showcase hardware, armament, propeller, crew & lighting materials
        "glass_clear": material("optical_glass", (0.36, 0.50, 0.54), roughness=0.05, metallic=0.08, alpha=0.24, double_sided=True),
        "dark_ext": material("dark_ext", (0.022, 0.023, 0.025), roughness=0.78, metallic=0.14),
        "spinner": material("spinner", (0.036, 0.042, 0.036), roughness=0.44, metallic=0.20),
        "spinner_spiral": material("spinner_spiral", (0.86, 0.86, 0.82), roughness=0.52, metallic=0.04),
        "prop_blade": material("prop_blade", (0.024, 0.028, 0.024), roughness=0.40, metallic=0.18),
        "metal_strut": material("metal_strut", (0.28, 0.30, 0.32), roughness=0.42, metallic=0.68),
        "metal_hub": material("metal_hub", (0.58, 0.60, 0.63), roughness=0.25, metallic=0.86),
        "chrome": material("chrome", (0.84, 0.86, 0.88), roughness=0.10, metallic=0.96),
        "ceramic": material("ceramic", (0.82, 0.79, 0.72), roughness=0.28, metallic=0.02),
        "radiator_core": material("radiator_core", (0.048, 0.052, 0.054), roughness=0.72, metallic=0.58),
        "hot_steel": material("hot_steel", (0.11, 0.088, 0.076), roughness=0.46, metallic=0.80),
        "exhaust": material("exhaust", (0.052, 0.040, 0.034), roughness=0.58, metallic=0.58),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.042, 0.045, 0.050), roughness=0.42, metallic=0.82),
        "tyre": material("tyre", (0.025, 0.025, 0.027), roughness=0.88, metallic=0.0),
        "interior": material("interior", (0.080, 0.088, 0.098), roughness=0.72, metallic=0.12, double_sided=True),
        "cockpit_dark": material("cockpit_dark", (0.018, 0.020, 0.022), roughness=0.82, metallic=0.06, double_sided=True),
        "leather": material("leather", (0.105, 0.048, 0.026), roughness=0.62, metallic=0.02),
        "pilot_jacket": material("pilot_jacket", (0.072, 0.084, 0.104), roughness=0.72, metallic=0.0),
        "pilot_mae_west": material("pilot_mae_west", (0.72, 0.54, 0.08), roughness=0.74, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.46, 0.29, 0.20), roughness=0.62, metallic=0.0),
        "port_lens": material("port_lens", (0.50, 0.015, 0.012), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.014, 0.36, 0.10), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.88, 0.87, 0.80), roughness=0.12, metallic=0.10),
    }


def consolidate(exterior, mats):
    """Join `ExteriorStatic` (airframe + exact cockpit greenhouse) and group all other
    static detail meshes cleanly by single material (preserving LOD1/LOD2 fidelity!).
    """
    objects = collection_objects(exterior)
    protected = {
        part
        for obj in objects
        if obj.name.startswith((
            "Propeller", "Gear", "FlapL", "FlapR", "Aileron", "Rudder", "Elevator",
            "Radar", "CanopyFrameLegacy", "ExteriorTurretYaw", "ExteriorTurretPitch", "ExteriorHideCap",
        ))
        for part in descendants(obj)
    }

    # 1. ExteriorStatic: MUST start with `Fuselage` (surface 0 = airframe) and contain
    # all static airframe + cockpit greenhouse (`glass`, `frame`) meshes!
    ext_static_mats = {mats["airframe"], mats["glass"], mats["frame"]}
    static_parts = [
        obj
        for obj in collection_objects(exterior)
        if obj.type == "MESH"
        and obj not in protected
        and len(obj.material_slots) == 1
        and obj.material_slots[0].material in ext_static_mats
    ]
    static_parts.sort(key=lambda o: (0 if o.name == "Fuselage" else 1, o.name))
    ext_static = join_meshes("ExteriorStatic", static_parts, exterior)
    protected.add(ext_static)

    # 1b. Route aerial mast, HF wire, PeilG DF loop & wing pitot into ExteriorHardware
    # so side-profile outline checks measure the clean airframe spine while [[part]] checks the mast.
    hw_names = {
        "AntennaMast", "AntennaMastBase", "AntennaWireMain",
        "DfLoopPost", "DfLoopRing", "PitotBase", "PitotProbe",
    }
    hw_parts = [
        obj
        for obj in collection_objects(exterior)
        if obj.type == "MESH" and obj not in protected and obj.name in hw_names
    ]
    if hw_parts:
        hw_mesh = join_meshes("ExteriorHardware", hw_parts, exterior)
        protected.add(hw_mesh)

    # 2. All remaining external showcase details grouped cleanly per single material
    groups = [
        ("ExteriorMetalStrut", mats["metal_strut"]),
        ("ExteriorMetalHub", mats["metal_hub"]),
        ("ExteriorChrome", mats["chrome"]),
        ("ExteriorRadiatorCore", mats["radiator_core"]),
        ("ExteriorHotSteel", mats["hot_steel"]),
        ("ExteriorExhaust", mats["exhaust"]),
        ("ExteriorExhaustBore", mats["exhaust_bore"]),
        ("ExteriorGunMetal", mats["gun_metal"]),
        ("ExteriorDark", mats["dark_ext"]),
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


def report_radar_roots():
    import mathutils
    from mathutils.bvhtree import BVHTree

    obj = bpy.data.objects.get("Fuselage")
    if obj is None:
        return
    bvh = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())
    for angle_deg, p in zip((45.0, 135.0, 225.0, 315.0), radar_roots()):
        _, _, _, dist = bvh.find_nearest(mathutils.Vector(p))
        print(
            f"RADAR root {angle_deg:5.0f} deg ({p[0]:+.3f}, {p[1]:+.3f}, {p[2]:+.3f}) m: "
            f"fuselage skin gap {dist * 1000.0:.2f} mm"
        )


def main():
    root = Path(__file__).resolve().parents[2]
    model_dir = root / "game/assets/aircraft" / ID / "model"
    textures = model_dir / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    source_dir = root / "art/aircraft" / ID
    source_dir.mkdir(parents=True, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))
    mats = create_materials(textures, fast)

    build_fuselage_and_canopy(exterior, mats)
    build_wing_and_controls(exterior, mats)
    build_tail(exterior, mats)
    build_nacelles_and_props(exterior, mats)
    build_gear(exterior, mats)
    build_armament(exterior, mats)
    build_radar(exterior, mats)
    build_details(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(4.6), 1.0), exterior)

    report_radar_roots()
    consolidate(exterior, mats)

    objects = collection_objects(exterior)
    painted = textured_objects(objects, "airframe")

    if not fast:
        # Triangulate only large n-gon end-caps (>4 verts) before atlas_unwrap so
        # smart_project / pack_islands never overlap caps onto other islands,
        # while keeping all cockpit-zone fuselage quads 100% intact!
        for obj in painted:
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            ngons = [f for f in bm.faces if len(f.verts) > 4]
            if ngons:
                bmesh.ops.triangulate(bm, faces=ngons)
                bm.to_mesh(obj.data)
            bm.free()

        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in objects if obj.type == "MESH" and obj not in painted]
        assign_fast_uvs(others)

        ao_path = str(textures / "bf110_g4_camo_ao.png")
        reuse_skin = (
            os.getenv("REUSE_EXISTING_SKIN") == "1"
            and all((textures / fn).is_file() for fn in (
                "bf110_g4_paint_albedo.png", "bf110_g4_camo_normal.png", "bf110_g4_camo_orm.png", "bf110_g4_camo_ao.png"
            ))
        )
        if not reuse_skin:
            cache_dir = os.path.expanduser("~/.cache/iron-skies/bf110-g4-exterior-pbr/skin_bake")
            os.makedirs(cache_dir, exist_ok=True)

            bake_atlas_ao(painted, ao_path, size=2048)
            shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
            bake_geometry_buffers(painted, cache_dir, size=4096)

            subprocess.run(
                [
                    "python3",
                    str(Path(__file__).resolve().parent / "build_bf110_g4_skin.py"),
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

    # Split aft rear-gunner canopy glass & framing (y <= -0.05, aft of CanopyFrame4.02) AND the
    # rear gunner cockpit crown (airframe top deck inside BayInterior_rear_GSLK81Z, y in [-0.62, +0.18])
    # out of ExteriorStatic AFTER atlas_unwrap so 4K airframe UVs stay 100% bit-identical while
    # ExteriorHideCap_rear cleanly opens the aft Heckstand hatch across el = 0..+80 deg!
    ext_static_obj = bpy.data.objects.get("ExteriorStatic")
    rear_cap_ref = bpy.data.objects.get("ExteriorHideCap_rear")
    if ext_static_obj is not None and rear_cap_ref is not None:
        mat_slots = ext_static_obj.data.materials
        split_specs = (
            ("ExtRearCanopyGlass", "glass", lambda f: f.calc_center_median().y <= -0.05),
            ("ExtRearCanopyFrame", "frame", lambda f: f.calc_center_median().y <= -0.05),
            (
                "ExtRearCockpitCrown",
                "airframe",
                lambda f: (
                    -0.62 <= f.calc_center_median().y <= 0.18
                    and abs(f.calc_center_median().x) <= 0.36
                    and f.calc_center_median().z >= 0.70
                    and f.normal.z > 0.45
                ),
            ),
        )
        for split_name, mat_name, face_pred in split_specs:
            slot_idxs = {i for i, m in enumerate(mat_slots) if m and m.name == mat_name}
            if not slot_idxs:
                continue
            dup = ext_static_obj.copy()
            dup.data = ext_static_obj.data.copy()
            dup.name = split_name
            dup.data.name = split_name
            exterior.objects.link(dup)

            bm_keep = bmesh.new()
            bm_keep.from_mesh(dup.data)
            bm_keep.normal_update()
            drop_dup = [
                f for f in bm_keep.faces
                if f.material_index not in slot_idxs or not face_pred(f)
            ]
            if drop_dup:
                bmesh.ops.delete(bm_keep, geom=drop_dup, context="FACES")
            if len(bm_keep.faces) == 0:
                bm_keep.free()
                bpy.data.objects.remove(dup, do_unlink=True)
                continue
            for f in bm_keep.faces:
                f.material_index = 0
            bm_keep.to_mesh(dup.data)
            bm_keep.free()
            dup.data.materials.clear()
            dup.data.materials.append(mats[mat_name])
            dup.data.update()
            parent_keep(dup, rear_cap_ref)

            bm_src = bmesh.new()
            bm_src.from_mesh(ext_static_obj.data)
            bm_src.normal_update()
            drop_src = [
                f for f in bm_src.faces
                if f.material_index in slot_idxs and face_pred(f)
            ]
            if drop_src:
                bmesh.ops.delete(bm_src, geom=drop_src, context="FACES")
                bm_src.to_mesh(ext_static_obj.data)
                ext_static_obj.data.update()
            bm_src.free()

    objects = collection_objects(exterior)

    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Messerschmitt Bf 110 G-4/R6"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    scene["model_variant"] = (
        "Bf 110 G-4/R6 W.Nr. 730301 (D5+RL, 1./NJG 3, Grove/Karup, May 1945, Protected ADR-0015)"
    )

    from fix_flap_protrusions import repair_scene as repair_flap_protrusions  # noqa: E402
    repair_flap_protrusions(ID)
    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(source_dir / f"{ID}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = str(model_dir / f"{ID}_lod0.glb")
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
