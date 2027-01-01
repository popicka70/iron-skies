"""Build the Junkers Ju 88 A-4 Schnellbomber (4K PBR showcase exterior, Protected ADR-0015).

Shape source: public-domain 1943 U.S. Navy Naval Aviation News three-view
(`art/aircraft/ju88-a4/blueprint.json`, `profiles.json`).
Airframe identity (matching `art/aircraft/ju88-a4/scheme.json`):
    Junkers Ju 88 A-4 Schnellbomber, I./KG 54 "Totenkopf", 1. Staffel, coded B3+AH,
    Western Front / Normandy, June 1944 (RLM 70 Schwarzgrün / RLM 71 Dunkelgrün
    sharp-edged splinter upper surfaces over RLM 65 Hellblau undersides & lower
    fuselage flanks, non-mirrored B3+AH fuselage codes, Balkenkreuz, subtle upper-fin
    Werknummer 140528, zero tail swastika). 100% original geometry & procedural
    4K PBR textures via `build_ju88_skin.py`.

CRITICAL HERO-COCKPIT COMPATIBILITY CONTRACT:
    `ju88-a4_cockpit.glb` is geometry-fitted to `ExteriorStatic` (`canopy_objects`,
    `hull_objects`, `intrusion_objects`), and `AircraftVisual.cs` cuts away the
    Kanzel greenhouse (`glass`, `dark`, and `airframe` crown/forward nose cap at
    Blender Y = 3.26) directly on `ExteriorStatic` in hero cockpit view.
    Therefore:
    1. `ExteriorStatic` preserves the EXACT 28-segment fuselage rings
       (`stations(NOSE_GLASS_S - 0.04, FUSELAGE_END_S, 0.24)`), the EXACT
       `NoseGlazing`/`GreenhouseGlass` (`glass`) envelope & coordinates, and the
       EXACT Kanzel framing (`dark`).
    2. Exterior-only cockpit interior (RLM 66 deck liner, Gerätebrett coaming,
       Stuvi 5B sight, Lotfe 7D bombsight, control yoke, radio rack, seated
       Luftwaffe pilot, bombardier & dorsal gunner figures) is placed under
       `CanopyFrameLegacy`, which `AircraftVisual.cs` automatically hides in
       hero cockpit view.
    3. All 28 existing contract/animated nodes (`AileronL/R`, `FlapL/R`,
       `ElevatorL/R`, `Rudder`, `PropellerL/R`, `PropellerBladesL/R`,
       `GearMainL/R`, `GearLegL+1/-1`, `GearLegR+1/-1`, `GearAxleL/R`,
       `GearWheelL/R`, `GearHubL/R`, `GearTail`, `GearTailLeg`, `GearTailWheel`,
       `ExteriorStatic`, `DamageSmokeAnchor`) are preserved with exact names.

Blender frame: +Y nose, +Z up, +X starboard, metres, origin at sim CoG.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_ju88.py

Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_ju88.py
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
from exterior_hide_cap import hang_parts  # noqa: E402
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
    superellipse,
    tube_from_points,
)
from aircraft_paint import atlas_unwrap, bake_atlas_ao, textured_objects  # noqa: E402


# ---------------------------------------------------------------------------
# Dimensions & Blueprint Curves (EXACT match to hero cockpit & profiles.json)
# ---------------------------------------------------------------------------

ID = "ju88-a4"
SPAN = 20.10
SPAN_HALF = SPAN / 2.0
LENGTH = 14.36

NOSE_Y = 4.00
NOSE_Z = 0.82
BP = Blueprint("ju88-a4", nose_y=NOSE_Y, thrust_z=NOSE_Z)
SIDE_DZ = BP.dz            # side-view drawing Z -> model Z
FRONT_DZ = SIDE_DZ + 2.28  # front-view drawing Z -> model Z


def _y(s: float) -> float:
    return NOSE_Y - s


def _side(z: float) -> float:
    return z + SIDE_DZ


# Sim gear contacts (aircraft.json): mains (y 1.17, z -1.65), tail (y -5.72, z -0.495).
# Visual wheels sit on the exact ground line at their real stations (Z = -1.5628 m at mains).
def ground_z(y: float) -> float:
    return -1.65 + (y - 1.17) * (-0.495 + 1.65) / (-5.72 - 1.17)


NOSE_GLASS_S = 0.78      # glazed "beetle eye" nose ends here
GREENHOUSE_END_S = 3.92
GONDOLA_S = (0.80, 5.30)
FIN_LE_S = 11.74
RUDDER_HINGE_S = 13.64
FUSELAGE_END_S = 13.72

# Smooth Junkers dorsal spine (removes the NAN card's wing-overlap hump at s = 4.3..6.5)
FUSELAGE_TOP = Curve(
    [(_y(s), _side(z)) for s, z in (
        (0.0, -0.60), (0.30, -0.30), (0.60, -0.12), (1.0, -0.02), (1.6, 0.04),
        (2.6, 0.08), (3.6, 0.10), (4.5, 0.105), (6.0, 0.100), (8.0, 0.090),
        (10.0, 0.000), (11.85, -0.110), (FUSELAGE_END_S, -0.060))])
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
# Lowered Steilkanzel & aft Doppellinsendach envelope (peak 1.990 m, -125 mm vs old, matches independent SVG)
CANOPY_TOP = Curve([(_y(s), _side(z)) for s, z in (
    (0.0, -0.60), (0.30, -0.26), (0.60, 0.00), (0.90, 0.17), (1.20, 0.34),
    (1.50, 0.500), (1.80, 0.555), (2.10, 0.545), (2.40, 0.500), (2.84, 0.405),
    (3.15, 0.340), (3.45, 0.275), (3.70, 0.190), (GREENHOUSE_END_S, 0.105))])

# Wing: straight-tapered Ju 88 A-4 planform (54.7 m² gross, ripple <= 2 cm) with smooth C¹ rounded A-4 tips.
WING_CHORD_Z = -2.335 + FRONT_DZ - 0.165
WING_BREAK_X = 3.60
WING_DIHEDRAL = math.radians(2.2)
WING_ROOT_THICKNESS = 0.15
WING_TIP_THICKNESS = 0.10
WING_ROOT_X = 0.75
WING_TIP_START_X = 9.55

TAIL_ROOT_X = 0.42
TAIL_TIP_START_X = 3.40
TAIL_SPAN_HALF = 3.72
TAIL_Z0 = _side(-0.30)
TAIL_DIHEDRAL = math.radians(0.4)
TAIL_THICKNESS = 0.09

NACELLE_X = 2.72
NACELLE_Z = -2.86 + FRONT_DZ
NACELLE_FLATTEN = 0.91
SPINNER_TIP_S = 0.44
RADIATOR_S = 1.02
PROP_S = 0.86
PROP_RADIUS = 1.68

# MUST remain 28 to preserve bit-for-bit ExteriorStatic ring meridians for ju88-a4_cockpit.glb!
FUSELAGE_SEGMENTS = 28

MAIN_WHEEL_S = 3.35
MAIN_WHEEL_R = 0.55
TAIL_WHEEL_S = 12.05
TAIL_WHEEL_R = 0.22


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
    obj.empty_display_size = 0.25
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
        0 = Fuselage & Bola Gondola
        1 = Fixed Wing
        2 = Jumo 211J Nacelles, Annular Cowl Lips, Supercharger Scoops & Oil Coolers
        3 = Horizontal Tailplane
        4 = Vertical Fin
        5 = Control Surfaces (Ailerons, Flaps, Elevators, Rudder)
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
    for i, p in enumerate(pts):
        if i == 0:
            tangent = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            tangent = (pts[-1] - pts[-2]).normalized()
        else:
            t0 = (pts[i] - pts[i - 1]).normalized()
            t1 = (pts[i + 1] - pts[i]).normalized()
            tangent = (t0 + t1)
            tangent = tangent.normalized() if tangent.length > 1e-6 else t1
        ref = Vector((0.0, 0.0, 1.0)) if abs(tangent.z) < 0.85 else Vector((1.0, 0.0, 0.0))
        u = tangent.cross(ref).normalized()
        v = tangent.cross(u).normalized()
        ring = []
        for k in range(sides):
            a = math.tau * k / sides
            ring.append(tuple(p + (u * math.cos(a) + v * math.sin(a)) * radius))
        rings.append(ring)
    return loft(name, rings, collection, mat, cap_start=True, cap_end=True, split_angle_deg=55.0)


def ellipse_y(x_c: float, y: float, z_c: float, rx: float, rz: float, n: int = 24):
    return [
        (x_c + rx * math.cos(math.tau * i / n), y, z_c + rz * math.sin(math.tau * i / n))
        for i in range(n)
    ]


def superellipse_ring(
    x_c: float, y: float, z_c: float, rx: float, rz: float,
    n_upper: float = 2.4, n_lower: float = 2.4, count: int = 24
):
    pts = []
    for i in range(count):
        a = math.tau * i / count
        c, sn = math.cos(a), math.sin(a)
        n = n_upper if sn >= 0.0 else n_lower
        p = 2.0 / n
        pts.append((
            x_c + rx * math.copysign(abs(c) ** p, c),
            y,
            z_c + rz * math.copysign(abs(sn) ** p, sn),
        ))
    return pts


def contoured_tyre(
    name: str,
    center: tuple[float, float, float],
    outer_r: float,
    width: float,
    collection,
    mat,
    radial_seg: int = 36,
    diamond_tread: bool = True,
):
    """Contoured torus-profile Luftwaffe tyre with subtle diamond tread relief.
    Maximum radius is STRICTLY outer_r so ground contact Z is exact!
    """
    cx, cy, cz = center
    rim_r = outer_r * 0.45
    hw = width * 0.5
    profile = [
        (0.45, -0.78),
        (0.56, -0.94),
        (0.72, -1.00),
        (0.86, -0.92),
        (0.95, -0.74),
        (0.992, -0.44),
        (1.000, -0.18),
        (1.000, 0.18),
        (0.992, 0.44),
        (0.95, 0.74),
        (0.86, 0.92),
        (0.72, 1.00),
        (0.56, 0.94),
        (0.45, 0.78),
    ]
    n_p = len(profile)
    verts = []
    for i in range(radial_seg):
        theta = math.tau * i / radial_seg
        ct, st = math.cos(theta), math.sin(theta)
        for j, (rf, wf) in enumerate(profile):
            r = outer_r * rf
            if diamond_tread and rf >= 0.985:
                # Subtle diamond groove indentation (never exceeds outer_r!)
                groove = 0.0045 * (0.5 - 0.5 * math.cos(theta * 18.0 + (j % 2) * math.pi))
                r -= groove
            verts.append((cx + wf * hw, cy + r * ct, cz + r * st))
    faces = []
    for i in range(radial_seg):
        i2 = (i + 1) % radial_seg
        for j in range(n_p):
            j2 = (j + 1) % n_p
            faces.append((i * n_p + j, i2 * n_p + j, i2 * n_p + j2, i * n_p + j2))
    return mesh_object(name, verts, faces, collection, mat, smooth=True, split_angle_deg=48.0)


def annulus(name, center, r_inner, r_outer, segments, collection, mat):
    """Flat annulus (ring face) in the Y-normal plane at y = center[1]."""
    x_c, y, z_c = center
    verts = []
    for i in range(segments):
        angle = math.tau * i / segments
        c, s = math.cos(angle), math.sin(angle)
        verts.append((x_c + r_inner * c, y, z_c + r_inner * s))
        verts.append((x_c + r_outer * c, y, z_c + r_outer * s))
    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        faces.append((2 * i, 2 * j, 2 * j + 1, 2 * i + 1))
    return mesh_object(name, verts, faces, collection, mat, smooth=False)


# ---------------------------------------------------------------------------
# Fuselage, Hero-Compatible Kanzel Greenhouse, Bola Gondola & Exterior Crew
# ---------------------------------------------------------------------------


def fuselage_station_at(y: float):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, float(FUSELAGE_HALF_WIDTH(y)))
    top = float(FUSELAGE_TOP(y))
    bottom = min(float(FUSELAGE_BOTTOM(y)), top - 0.05)
    return width, top, bottom, bottom + 0.52 * (top - bottom)


def section_ring(y: float, scale: float = 1.0, count: int = FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(
        y, width * scale, mid + (top - mid) * scale,
        mid - (mid - bottom) * scale, count=count,
        breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
        n_upper=2.2, n_lower=2.3,
    )


def fuselage_side_x(y: float, z: float, side: float, offset: float = 0.0) -> float:
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    n, radius = (2.2, z_top - mid) if z >= mid else (2.3, mid - z_bottom)
    t = min(1.0, abs((z - mid) / max(radius, 1e-6)))
    x = width * (max(0.0, 1.0 - t ** n) ** (1.0 / n))
    return side * (x + offset)


def arch_points(y: float, width: float, top: float, base: float, count: int, exponent: float = 2.3):
    """Half superellipse from the starboard sill over the crown to the port sill."""
    power = 2.0 / exponent
    pts = []
    for i in range(count + 1):
        theta = math.pi * i / count
        c, sn = math.cos(theta), math.sin(theta)
        pts.append((
            width * math.copysign(abs(c) ** power, c),
            y,
            base + (top - base) * abs(sn) ** power,
        ))
    return pts


def greenhouse_profile(st: float):
    y = _y(st)
    width, top, bottom, mid = fuselage_station_at(y)
    taper = 1.0 if st < 3.2 else max(0.35, 1.0 - 0.6 * (st - 3.2) / (GREENHOUSE_END_S - 3.2))
    return y, 0.93 * width * taper, float(CANOPY_TOP(y)), top - 0.03


def build_fuselage_and_kanzel(exterior, mats):
    """Build EXACT hero-compatible Fuselage + Kanzel Greenhouse (`ExteriorStatic`),
    ventral Bola gondola, nose & dorsal defensive MG 81 mounts, and exterior-only
    RLM 66 cockpit interior + 3 Luftwaffe crew figures under `CanopyFrameLegacy`.
    """
    # 1. Physically cut-open Fuselage loft (starts open at NOSE_GLASS_S = 0.78 so nose dome
    # joins seamlessly; s = 2.84 = Y = 1.16 is an exact ring station).
    fwd_sts = [NOSE_GLASS_S + i * (2.84 - NOSE_GLASS_S) / 10.0 for i in range(11)]
    aft_sts = stations(2.84, FUSELAGE_END_S, 0.24)[1:]
    fuse_sts = fwd_sts + aft_sts
    rings = [section_ring(_y(st)) for st in fuse_sts]
    fuse = loft("Fuselage", rings, exterior, mats["airframe"], cap_start=False, cap_end=True,
                split_angle_deg=32.0)

    # Carve open the Kanzel crew bay cleanly (0.78 <= s <= 2.84, c.z >= 1.30) and guarantee outward normals
    bm_f = bmesh.new()
    bm_f.from_mesh(fuse.data)
    bm_f.faces.ensure_lookup_table()
    to_cut = [
        f for f in bm_f.faces
        if NOSE_GLASS_S - 0.01 <= (NOSE_Y - f.calc_center_median().y) <= 2.84 + 0.01
        and f.calc_center_median().z >= 1.30
    ]
    if to_cut:
        bmesh.ops.delete(bm_f, geom=to_cut, context="FACES")
    bm_f.normal_update()
    for f in bm_f.faces:
        c = f.calc_center_median()
        _, z_top, z_bot, _ = fuselage_station_at(c.y)
        radial = Vector((c.x, 0.0, c.z - 0.5 * (z_top + z_bot)))
        if radial.length > 1e-4 and f.normal.dot(radial) < 0.0:
            f.normal_flip()
    bm_f.normal_update()
    bm_f.to_mesh(fuse.data)
    bm_f.free()
    set_part_tag(fuse, 0)

    # Watertight aft cabin bulkhead sealing dorsal bay strictly aft of hero AFT_BULKHEAD_Y (1.185)
    y_aft_seal = _y(2.86)
    _, top_as, bot_as, _ = fuselage_station_at(y_aft_seal)
    aft_ring_seal = [p for p in section_ring(y_aft_seal, scale=0.996, count=24) if p[2] <= 1.38 or abs(p[0]) <= 0.56]
    aft_seal = mesh_object("AftCabinSealBulkhead", aft_ring_seal, [tuple(range(len(aft_ring_seal)))],
                           exterior, mats["airframe"], smooth=False)
    set_part_tag(aft_seal, 0)

    # 2. Faceted Beetle-Eye Nose Glazing + Flat-Faceted Steilkanzel Greenhouse (`ExteriorGlass` + `ExteriorFrame`)
    def _solve_coplanar_y(p0, p1, p2, x_val: float, z_val: float) -> tuple[float, float, float]:
        n = (Vector(p1) - Vector(p0)).cross(Vector(p2) - Vector(p0))
        d_rhs = Vector(p0).dot(n)
        y_val = (d_rhs - n.x * x_val - n.z * z_val) / n.y if abs(n.y) > 1e-6 else p1[1]
        return (x_val, y_val, z_val)

    def _mir(p):
        return (-p[0], p[1], p[2])

    # Key flat-faceted Steilkanzel corners (Spec 0138 lowered roof: -125 mm vs old, dead-on independent SVG)
    p_cf = (0.000, 2.860, 1.640)
    p_ct = (0.000, 2.520, 1.935)
    p_af_r = (0.470, 2.790, 1.600)
    p_at_r = _solve_coplanar_y(p_cf, p_ct, p_af_r, 0.405, 1.895)
    p_qf_r = (0.585, 2.480, 1.445)
    p_qt_r = _solve_coplanar_y(p_af_r, p_at_r, p_qf_r, 0.440, 1.880)
    p_mf_r = (0.615, 2.020, 1.445)
    p_mt_r = (0.445, 2.020, 1.895)
    p_rf_r = (0.585, 1.160, 1.460)
    p_rt_r = (0.410, 1.160, 1.785)
    p_pk_c = (0.000, 2.020, 1.990)
    p_aft_c = (0.000, 1.160, 1.840)

    p_af_l, p_at_l = _mir(p_af_r), _mir(p_at_r)
    p_qf_l, p_qt_l = _mir(p_qf_r), _mir(p_qt_r)
    p_mf_l, p_mt_l = _mir(p_mf_r), _mir(p_mt_r)
    p_rf_l, p_rt_l = _mir(p_rf_r), _mir(p_rt_r)

    # Nose dome ring (s = 0.02..0.78): bottom/sides match Fuselage s = 0.78 vertex-for-vertex, upper crown rises cleanly to meet nose brow
    def _nose_ring(st: float, scale: float = 1.002):
        r28 = section_ring(_y(st), scale, count=28)
        if st > 0.35:
            lift = (st - 0.35) / (NOSE_GLASS_S - 0.35)
            out = []
            for k, (vx, vy, vz) in enumerate(r28):
                # Lift upper dorsal arc k=2..12 smoothly toward lowered brow (~1.51 m at Y=3.22)
                if 2 <= k <= 12:
                    ang_k = math.sin(math.pi * (k - 2) / 10.0)
                    vz = vz + 0.140 * lift * (ang_k ** 1.3)
                out.append((vx, vy, vz))
            return out
        return r28

    nose_sts = stations(0.02, NOSE_GLASS_S, 0.15)
    nose_dome = loft("NoseGlazing", [_nose_ring(st) for st in nose_sts],
                     exterior, mats["glass"], cap_start=True, cap_end=False, split_angle_deg=24.0)
    nose_end = _nose_ring(NOSE_GLASS_S)
    for st in nose_sts[1::2]:
        nr = _nose_ring(st, scale=1.010)
        obj_nf = tube_from_points(f"NoseFrame{st:.2f}", nr + [nr[0]], 0.014, exterior, mats["dark"], resolution=0)
        obj_nf["ju88_hero_frame"] = 1
    for k in (0, 2, 5, 7, 9, 12, 14, 17, 21, 25):
        pts = [_nose_ring(st, scale=1.010)[k] for st in nose_sts]
        obj_nr = tube_from_points(f"NoseRib{k}", pts, 0.012, exterior, mats["dark"], resolution=0)
        obj_nr["ju88_hero_frame"] = 1

    # Bridge faceted glazing smoothly from upper NoseGlazing arc (k=2..12 at Y=3.22) up to windscreen brow (p_qf .. p_cf .. p_qf)
    brow_ring = [nose_end[2], p_qf_r, p_af_r, (0.24, 2.825, 1.615), p_cf, (-0.24, 2.825, 1.615), p_af_l, p_qf_l, nose_end[12]]
    nose_arc = [nose_end[k] for k in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12)]
    nb_verts = list(nose_arc) + list(brow_ring)
    nb_faces = [
        (0, 1, 12, 11), (1, 2, 12), (2, 3, 13, 12), (3, 4, 14, 13),
        (4, 5, 15, 14), (5, 6, 16, 15), (6, 7, 17, 16), (7, 8, 17),
        (8, 9, 18, 17), (9, 10, 19, 18),
    ]
    mesh_object("NoseToBrowGlass", nb_verts, nb_faces, exterior, mats["glass"], smooth=False)

    # Flat-Faceted Steilkanzel Windscreen & 2-Bay Kanzel Greenhouse (s = 1.16..2.86 -> Y = 1.16..2.86)
    kz_verts: list[tuple[float, float, float]] = []
    kz_faces: list[tuple[int, ...]] = []

    def _add_kquad(p0, p1, p2, p3):
        base = len(kz_verts)
        kz_verts.extend([p0, p1, p2, p3])
        kz_faces.append((base, base + 1, base + 2, base + 3))

    # Port & starboard flat windscreen panes + corner panes + 2 side bays + faceted V-roof panes
    _add_kquad(p_af_l, p_cf, p_ct, p_at_l)
    _add_kquad(p_cf, p_af_r, p_at_r, p_ct)
    _add_kquad(p_qf_l, p_af_l, p_at_l, p_qt_l)
    _add_kquad(p_af_r, p_qf_r, p_qt_r, p_at_r)
    _add_kquad(p_mf_l, p_qf_l, p_qt_l, p_mt_l)
    _add_kquad(p_qf_r, p_mf_r, p_mt_r, p_qt_r)
    _add_kquad(p_rf_l, p_mf_l, p_mt_l, p_rt_l)
    _add_kquad(p_mf_r, p_rf_r, p_rt_r, p_mt_r)
    # Overhead faceted Kanzel roof panes
    _add_kquad(p_at_l, p_ct, p_pk_c, p_mt_l)
    kz_faces.append((len(kz_verts), len(kz_verts) + 1, len(kz_verts) + 2))
    kz_verts.extend([p_qt_l, p_at_l, p_mt_l])
    _add_kquad(p_ct, p_at_r, p_mt_r, p_pk_c)
    kz_faces.append((len(kz_verts), len(kz_verts) + 1, len(kz_verts) + 2))
    kz_verts.extend([p_at_r, p_qt_r, p_mt_r])
    _add_kquad(p_mt_l, p_pk_c, p_aft_c, p_rt_l)
    _add_kquad(p_pk_c, p_mt_r, p_rt_r, p_aft_c)

    kglass = mesh_object("GreenhouseGlass", kz_verts, kz_faces, exterior, mats["glass"],
                         smooth=False, split_angle_deg=25.0)
    bm_kg = bmesh.new()
    bm_kg.from_mesh(kglass.data)
    bmesh.ops.remove_doubles(bm_kg, verts=bm_kg.verts, dist=0.001)
    bmesh.ops.recalc_face_normals(bm_kg, faces=bm_kg.faces)
    bm_kg.to_mesh(kglass.data)
    bm_kg.free()

    # Watertight CanopySillDeck closing side fuselage edges (z ~ 1.00..1.30) to glass sills + aft roof arch (tucked +Y)
    sill_tuck = 0.004
    for side_s, rf_p, mf_p, qf_p, ns_p in (
        (-1.0, p_rf_l, p_mf_l, p_qf_l, nose_end[12]),
        (1.0, p_rf_r, p_mf_r, p_qf_r, nose_end[2]),
    ):
        ys_sill = [1.16, 1.59, 2.02, 2.48, 0.5 * (2.48 + ns_p[1]), ns_p[1]]
        out_ring = [
            rf_p,
            ((rf_p[0] + mf_p[0]) * 0.5, 1.59, 1.452),
            mf_p,
            qf_p,
            ((qf_p[0] + ns_p[0]) * 0.5, (qf_p[1] + ns_p[1]) * 0.5, (qf_p[2] + ns_p[2]) * 0.5),
            ns_p,
        ]
        mid_ring = [(fuselage_side_x(yy, 1.22, side_s, -0.002), yy, 1.22) for yy in ys_sill[:-1]] + [
            (fuselage_side_x(ns_p[1], 1.10, side_s, -0.002), ns_p[1], 1.10)
        ]
        bot_ring = [(fuselage_side_x(yy, 1.00, side_s, -0.002), yy, 1.00) for yy in ys_sill]
        n_seg = len(ys_sill)
        s_verts = out_ring + mid_ring + bot_ring
        s_faces = []
        for row_off in (0, n_seg):
            for i in range(n_seg - 1):
                if side_s > 0:
                    s_faces.append((row_off + i, row_off + i + 1, row_off + n_seg + i + 1, row_off + n_seg + i))
                else:
                    s_faces.append((row_off + i + 1, row_off + i, row_off + n_seg + i, row_off + n_seg + i + 1))
        sd = mesh_object(f"CanopySillDeck{'R' if side_s > 0 else 'L'}", s_verts, s_faces, exterior, mats["airframe"], smooth=False)
        bm_sd = bmesh.new()
        bm_sd.from_mesh(sd.data)
        for f in bm_sd.faces:
            if f.normal.x * side_s < 0.0:
                f.normal_flip()
        bm_sd.to_mesh(sd.data)
        bm_sd.free()
        set_part_tag(sd, 0)
    aft_top_k = [(p[0], 1.16 + sill_tuck, p[2]) for p in (p_rf_l, p_rt_l, p_aft_c, p_rt_r, p_rf_r)]
    aft_bot_f = [
        (fuselage_side_x(1.16, 1.10, -1.0, -0.002), 1.16 + sill_tuck, 1.10),
        (-0.30, 1.16 + sill_tuck, 1.10),
        (0.00, 1.16 + sill_tuck, 1.10),
        (0.30, 1.16 + sill_tuck, 1.10),
        (fuselage_side_x(1.16, 1.10, 1.0, -0.002), 1.16 + sill_tuck, 1.10),
    ]
    sd_aft = mesh_object("CanopySillDeckAft", aft_top_k + aft_bot_f,
                         [(0, 1, 6, 5), (1, 2, 7, 6), (2, 3, 8, 7), (3, 4, 9, 8)],
                         exterior, mats["airframe"], smooth=False)
    bm_sa = bmesh.new()
    bm_sa.from_mesh(sd_aft.data)
    for f in bm_sa.faces:
        if f.normal.y > 0.0:
            f.normal_flip()
    bm_sa.to_mesh(sd_aft.data)
    bm_sa.free()
    set_part_tag(sd_aft, 0)

    # Crisp exterior Steilkanzel framing bars (separated cleanly into ExteriorFrame)
    ext_frame_bars = [
        ("WindscreenArchFwd", [p_rf_l, p_mf_l, p_qf_l, p_af_l, p_cf, p_af_r, p_qf_r, p_mf_r, p_rf_r], 0.017),
        ("WindscreenHeaderBow", [p_qt_l, p_at_l, p_ct, p_at_r, p_qt_r], 0.020),
        ("WindscreenCenterSpine", [p_cf, p_ct, p_pk_c, p_aft_c], 0.022),
        ("KanzelMidBow", [p_mf_l, p_mt_l, p_pk_c, p_mt_r, p_mf_r], 0.019),
        ("KanzelAftBow", [p_rf_l, p_rt_l, p_aft_c, p_rt_r, p_rf_r], 0.020),
        ("WindscreenPostCornerL", [p_af_l, p_at_l], 0.018),
        ("WindscreenPostCornerR", [p_af_r, p_at_r], 0.018),
        ("WindscreenPostQL", [p_qf_l, p_qt_l], 0.016),
        ("WindscreenPostQR", [p_qf_r, p_qt_r], 0.016),
        ("KanzelSideRailL", [p_qt_l, p_mt_l, p_rt_l], 0.017),
        ("KanzelSideRailR", [p_qt_r, p_mt_r, p_rt_r], 0.017),
        ("NoseToBrowBarL", [nose_end[12], p_qf_l], 0.015),
        ("NoseToBrowBarR", [nose_end[2], p_qf_r], 0.015),
        ("NoseToBrowBarCL", [nose_end[9], p_af_l], 0.015),
        ("NoseToBrowBarCR", [nose_end[5], p_af_r], 0.015),
        ("NoseToBrowBarMid", [nose_end[7], p_cf], 0.016),
    ]
    for fname, fpts, frad in ext_frame_bars:
        obj_fb = clean_tube(fname, fpts, frad, exterior, mats["dark"], sides=6)
        obj_fb["ju88_hero_frame"] = 1

    for obj_hg in (nose_dome, bpy.data.objects["NoseToBrowGlass"], kglass):
        obj_hg["ju88_hero_glass"] = 1

    # Aft Dorsal Gunner Greenhouse (s = 2.84..GREENHOUSE_END_S -> Y = -0.30..1.16) stays visible in cockpit view!
    aft_sts_g = stations(2.84, GREENHOUSE_END_S, 0.24)
    facets = 12
    ag_rings = []
    for st in aft_sts_g:
        y, width, top, base = greenhouse_profile(st)
        ag_rings.append(arch_points(y, width, max(top, base + 0.04), base, facets))
    per = facets + 1
    ag_verts = [v for ring in ag_rings for v in ring]
    ag_faces = [
        (i * per + j, i * per + j + 1, (i + 1) * per + j + 1, (i + 1) * per + j)
        for i in range(len(ag_rings) - 1) for j in range(facets)
    ]
    rear = len(ag_verts)
    last = ag_rings[-1]
    ag_verts.append((0.0, last[0][1], sum(p[2] for p in last) / len(last)))
    base_i = (len(ag_rings) - 1) * per
    ag_faces += [(rear, base_i + j, base_i + j + 1) for j in range(facets)]
    mesh_object("AftKanzelGlass", ag_verts, ag_faces, exterior, mats["glass"], smooth=True, split_angle_deg=50.0)
    for st in (3.02, 3.84):
        y, width, top, base = greenhouse_profile(st)
        tube_from_points(f"AftKanzelFrame{st:.2f}", arch_points(y, width + 0.008, max(top, base + 0.04) + 0.008, base, 14),
                         0.018, exterior, mats["dark"], resolution=0)
    for k in (3, 9):
        tube_from_points(f"AftKanzelRail{k}",
                         [arch_points(greenhouse_profile(st)[0], greenhouse_profile(st)[1] + 0.008,
                                      max(greenhouse_profile(st)[2], greenhouse_profile(st)[3] + 0.04) + 0.008,
                                      greenhouse_profile(st)[3], facets)[k] for st in aft_sts_g],
                         0.015, exterior, mats["dark"], resolution=0)
    for side in (-1.0, 1.0):
        tube_from_points(f"AftKanzelSill{'L' if side < 0 else 'R'}",
                         [(side * greenhouse_profile(st)[1], greenhouse_profile(st)[0], greenhouse_profile(st)[3]) for st in aft_sts_g],
                         0.018, exterior, mats["dark"], resolution=0)

    # 3. Forward Beetle-Eye Nose MG 81J Ball Gimbal & Articulated Barrel (Spec 0105)
    nose_cap = empty("ExteriorHideCap_nose", (0.16, _y(0.22), 0.90), exterior)
    parent_keep(
        cylinder("NoseMgSocket", (0.16, _y(0.22), 0.90), 0.068, 0.046,
                 exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=16),
        nose_cap,
    )
    yaw_nose = empty("ExteriorTurretYaw_nose", (0.16, _y(0.22), 0.90), exterior)
    pitch_nose = empty("ExteriorTurretPitch_nose", (0.0, 0.0, 0.0), exterior)
    pitch_nose.parent = yaw_nose
    for obj_ng in (
        cylinder_between("NoseMgJacket", (0.0, -0.06, 0.0), (0.0, 0.12, 0.0), 0.022,
                         exterior, mats["gun_metal"], vertices=12),
        cylinder_between("NoseMgBarrel", (0.0, 0.12, 0.0), (0.0, 0.23, 0.0), 0.013,
                         exterior, mats["gun_metal"], vertices=10),
        cylinder_between("NoseMgFlash", (0.0, 0.20, 0.0), (0.0, 0.24, 0.0), 0.019,
                         exterior, mats["gun_metal"], vertices=10),
    ):
        obj_ng.parent = pitch_nose

    # 4. Rear Dorsal Doppellinsendach Side-by-Side B1 (dorsal_l) & B2 (dorsal_r) Linsenlafetten (Spec 0105)
    # Replaces single centered twin with two independent side-by-side single 7.92 mm MG 81J mounts at x = +-0.24 m!
    for sid, gx, az0 in (("dorsal_l", -0.24, 215.0), ("dorsal_r", 0.24, 145.0)):
        d_cap = empty(f"ExteriorHideCap_{sid}", (gx, 0.51, 1.64), exterior)
        parent_keep(
            cylinder(f"DorsalLinsenCollar_{sid}", (gx, 0.51, 1.64), 0.088, 0.062,
                     exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=14),
            d_cap,
        )
        yaw_d = empty(f"ExteriorTurretYaw_{sid}", (gx, 0.51, 1.64), exterior)
        yaw_d.rotation_euler = (0.0, 0.0, -math.radians(az0))
        pitch_d = empty(f"ExteriorTurretPitch_{sid}", (0.0, 0.0, 0.0), exterior)
        pitch_d.parent = yaw_d
        pitch_d.rotation_euler = (math.radians(10.0), 0.0, 0.0)
        for obj_dg in (
            cylinder_between(f"DorsalMgJacket_{sid}", (0.0, -0.06, 0.0), (0.0, 0.36, 0.0),
                             0.021, exterior, mats["gun_metal"], vertices=10),
            cylinder_between(f"DorsalMgBarrel_{sid}", (0.0, 0.36, 0.0), (0.0, 0.72, 0.0),
                             0.012, exterior, mats["gun_metal"], vertices=8),
            cylinder_between(f"DorsalMgFlash_{sid}", (0.0, 0.68, 0.0), (0.0, 0.78, 0.0),
                             0.018, exterior, mats["gun_metal"], vertices=8),
        ):
            obj_dg.parent = pitch_d

    # 5. Ventral Bola Gondola (sculpted fuselage-blended fairing, multi-pane front glazing,
    #    Lotfe flat optical pane, side windows & rear twin MG 81Z defensive station)
    build_gondola(exterior, mats)

    # 6. Exterior-only RLM 66 Kanzel cockpit interior + 3 Luftwaffe crewmen under CanopyFrameLegacy
    build_exterior_crew_cockpit(exterior, mats)


def build_gondola(exterior, mats):
    bottom = Curve(smooth([(y, z) for y, z in BP.side_bottom_samples()
                           if GONDOLA_S[0] <= BP.s(y) <= GONDOLA_S[1]], 3))

    def _bola_section(st: float) -> tuple[float, float, float, float]:
        y = _y(st)
        f = (st - GONDOLA_S[0]) / (GONDOLA_S[1] - GONDOLA_S[0])
        width = 0.46 * math.sin(math.pi * min(1.0, 0.15 + 0.85 * f)) ** 0.5 + 0.04
        top = float(FUSELAGE_BOTTOM(y)) + 0.25
        low = min(float(bottom(y)), float(FUSELAGE_BOTTOM(y)) - 0.04)
        return y, width, top, low

    # 1. Opaque painted Bola gondola hull starts AFT of the forward glazed nose (s = 1.18)
    #    and stops cleanly at the aft BolaGlassAft gunner aperture (s = 5.02, cap_end=False)
    #    so neither BolaGlassFwd nor the rear ventral Bola gunner sightline is buried!
    s_glass_end = GONDOLA_S[0] + 0.38  # s = 1.18
    g_rings = []
    for st in stations(s_glass_end, GONDOLA_S[1] - 0.28, 0.22):
        y, width, top, low = _bola_section(st)
        g_rings.append(superellipse(y, width, top, low, count=24, exponent=2.4))
    bola = loft("BolaGondola", g_rings, exterior, mats["airframe"], cap_start=False, cap_end=False,
                split_angle_deg=36.0)
    set_part_tag(bola, 0)

    # 2. Recessed dark interior bulkhead & floor behind forward Bola glazing (solid closed
    #    boxes so front-facing +Y bulkhead and floor are 100% visible through BolaGlassFwd
    #    under CullMode.Back; parented under ExteriorHideCap_nose so A-Stand nose view is 100% clear!)
    y_bulk, w_bulk, top_bulk, low_bulk = _bola_section(s_glass_end + 0.24)
    y_rim, w_rim, top_rim, low_rim = _bola_section(s_glass_end)
    bh_h = max(0.20, (top_bulk - low_bulk) * 0.90)
    nose_cap_ref = bpy.data.objects.get("ExteriorHideCap_nose")
    bola_fwd_inner = [
        box("BolaFwdBulkhead", (0.0, y_bulk, low_bulk + bh_h * 0.5 + 0.02),
            (w_bulk * 1.72, 0.045, bh_h), exterior, mats["exhaust_bore"]),
        box("BolaFwdFloor", (0.0, 0.5 * (y_rim + y_bulk) + 0.06, low_rim + 0.055),
            (w_rim * 1.48, 0.44, 0.032), exterior, mats["dark_ext"]),
    ]
    for side_b in (-1.0, 1.0):
        bola_fwd_inner.append(
            box(f"BolaFwdInnerWall{side_b:+.0f}",
                (side_b * (w_rim * 0.86), 0.5 * (y_rim + y_bulk), low_rim + bh_h * 0.5 + 0.02),
                (0.025, 0.34, bh_h * 0.88), exterior, mats["exhaust_bore"])
        )
    if nose_cap_ref is not None:
        for obj_bi in bola_fwd_inner:
            parent_keep(obj_bi, nose_cap_ref)

    # 3. Flush contoured multi-pane forward Bola glazing cone (s = 0.80..1.18, mats["glass"] -> ExteriorAftGlass)
    glass_sts = [GONDOLA_S[0], GONDOLA_S[0] + 0.08, GONDOLA_S[0] + 0.20, s_glass_end]
    fg_rings = []
    for idx_g, st_g in enumerate(glass_sts):
        y_g, w_g, top_g, low_g = _bola_section(st_g)
        if idx_g == 0:
            # Smoothly tapered glazed nose face meeting Kanzel lower chin cleanly
            w_g *= 0.48
            mid_z = 0.5 * (top_g + low_g) + 0.04
            top_g = mid_z + 0.09
            low_g = mid_z - 0.09
        elif idx_g == 1:
            w_g *= 0.78
            low_g += 0.035
        fg_rings.append(superellipse(y_g, w_g, top_g, low_g, count=24, exponent=2.4))
    loft("BolaGlassFwd", fg_rings, exterior, mats["glass"], cap_start=True, cap_end=False,
         split_angle_deg=26.0)

    # Crisp framing collar at opaque-to-glass junction, nose bevel ring & 5 radial mullions
    # Parent forward Bola ribs under ExteriorHideCap_nose so they hide cleanly when occupying A-Stand nose
    nose_cap_ref = bpy.data.objects.get("ExteriorHideCap_nose")
    fwd_bola_frames = [
        clean_tube("BolaFwdRimFrame", fg_rings[-1] + fg_rings[-1][:1], 0.014, exterior, mats["metal_strut"], sides=8),
        clean_tube("BolaFwdNoseFrame", fg_rings[1] + fg_rings[1][:1], 0.011, exterior, mats["metal_strut"], sides=8),
        clean_tube("BolaFwdTipFrame", fg_rings[0] + fg_rings[0][:1], 0.010, exterior, mats["metal_strut"], sides=8),
    ]
    for k_rib in (0, 3, 6, 9, 12, 15, 18, 21):
        rib_pts = [ring[k_rib] for ring in fg_rings]
        fwd_bola_frames.append(clean_tube(f"BolaFwdRib_{k_rib}", rib_pts, 0.010, exterior, mats["metal_strut"], sides=6))
    if nose_cap_ref is not None:
        for obj_bf in fwd_bola_frames:
            parent_keep(obj_bf, nose_cap_ref)

    # Clean standard bomber Bola glazing (unmapped anti-shipping BolaFwdGun removed per ADR-0056 / Spec 0105)

    # 4. Flush lateral Bola observation side windows contoured cleanly to actual Bola width
    st_side = 2.55
    wy_b, w_side, _, low_side = _bola_section(st_side)
    wz_b = low_side + 0.19
    for side in (-1.0, 1.0):
        # Dark recessed interior backing + flush slim glass pane + slender frame strips
        box(f"BolaSideBack{side:+.0f}", (side * (w_side - 0.008), wy_b, wz_b), (0.012, 0.56, 0.135),
            exterior, mats["exhaust_bore"])
        box(f"BolaSidePane{side:+.0f}", (side * (w_side + 0.001), wy_b, wz_b), (0.008, 0.56, 0.135),
            exterior, mats["glass"])
        box(f"BolaSideFrameTop{side:+.0f}", (side * (w_side + 0.004), wy_b, wz_b + 0.070), (0.010, 0.59, 0.014),
            exterior, mats["metal_strut"])
        box(f"BolaSideFrameBot{side:+.0f}", (side * (w_side + 0.004), wy_b, wz_b - 0.070), (0.010, 0.59, 0.014),
            exterior, mats["metal_strut"])
        for oy in (-0.285, 0.0, 0.285):
            box(f"BolaSidePost{side:+.0f}_{oy:+.2f}", (side * (w_side + 0.004), wy_b + oy, wz_b),
                (0.010, 0.014, 0.152), exterior, mats["metal_strut"])

    # 5. Rear ventral Bola glazed gunner station & articulated twin MG 81Z defensive barrels (Spec 0105)
    ry = _y(GONDOLA_S[1] - 0.26)
    rz = float(bottom(ry)) + 0.09
    vent_cap = empty("ExteriorHideCap_ventral", (0.0, -0.99, 0.16), exterior)
    glass_aft = box("BolaGlassAft", (0.0, ry - 0.02, rz + 0.06), (0.34, 0.022, 0.22),
                    exterior, mats["glass"])
    glass_aft.rotation_euler = (math.radians(-26.0), 0.0, 0.0)
    for obj_vc in (
        box("BolaGunTrough", (0.0, ry + 0.24, rz - 0.02), (0.28, 0.56, 0.12), exterior, mats["exhaust_bore"]),
        glass_aft,
        cylinder("BolaGunCradle", (0.0, ry - 0.05, rz - 0.02), 0.048, 0.16,
                 exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10),
    ):
        parent_keep(obj_vc, vent_cap)

    yaw_vent = empty("ExteriorTurretYaw_ventral", (0.0, -0.99, 0.16), exterior)
    yaw_vent.rotation_euler = (0.0, 0.0, -math.pi)
    pitch_vent = empty("ExteriorTurretPitch_ventral", (0.0, 0.0, 0.0), exterior)
    pitch_vent.parent = yaw_vent
    pitch_vent.rotation_euler = (math.radians(-8.0), 0.0, 0.0)
    for gx in (-0.045, 0.045):
        for obj_vg in (
            cylinder_between(f"BolaMgJacket{gx:+.2f}", (gx, -0.05, 0.0), (gx, 0.28, 0.0),
                             0.019, exterior, mats["gun_metal"], vertices=10),
            cylinder_between(f"BolaMgBarrel{gx:+.2f}", (gx, 0.28, 0.0), (gx, 0.65, 0.0),
                             0.011, exterior, mats["gun_metal"], vertices=8),
            cylinder_between(f"BolaMgFlash{gx:+.2f}", (gx, 0.61, 0.0), (gx, 0.73, 0.0),
                             0.016, exterior, mats["gun_metal"], vertices=8),
        ):
            obj_vg.parent = pitch_vent


def build_exterior_crew_cockpit(exterior, mats):
    """Exterior-view RLM 66 Kanzel cockpit liner, Gerätebrett coaming, Stuvi 5B sight,
    Lotfe 7D bombsight, Junkers control yoke, radio rack & 3 Luftwaffe bomber crewmen
    (pilot, bombardier & aft dorsal gunner) under `CanopyFrameLegacy`.

    `AircraftVisual.cs` automatically sets `_legacyCanopyFrame.Visible = !HasActiveHeroCockpit`,
    so these meshes render crisply through the Kanzel greenhouse in gallery & chase views
    while vanishing 100% in hero cockpit view (and never touching `ExteriorStatic`).
    """
    legacy = empty("CanopyFrameLegacy", (0.0, 1.95, 1.55), exterior)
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

    # 1. Dark RLM 66 cabin liner hugging cleanly above closed fuselage crown (strictly inside Kanzel!)
    deck_sts = stations(0.84, 3.72, 0.24)
    deck_rings = []
    for st in deck_sts:
        y, hw, top, base = greenhouse_profile(st)
        hw_in = hw * 0.84
        z_roof_lim = top - 0.06
        z_crown = min(float(FUSELAGE_TOP(y)) + 0.008, z_roof_lim)
        z_sill = min(base + 0.012, z_crown - 0.008)
        deck_rings.append([
            (-hw_in, y, z_sill),
            (-hw_in * 0.58, y, z_crown),
            (0.0, y, min(z_crown + 0.004, z_roof_lim)),
            (hw_in * 0.58, y, z_crown),
            (hw_in, y, z_sill),
            (hw_in * 0.88, y, z_sill - 0.025),
            (-hw_in * 0.88, y, z_sill - 0.025),
        ])
    parts_by_mat["ExtCockpitDark"].append(
        loft("ExtCockpitFloorLiner", deck_rings, exterior, mats["cockpit_dark"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)
    )

    # 2. Nose beetle-eye bombardier floor, cushion & Lotfe 7C optical bombsight (s = 0.25..0.78)
    # Nested under ExteriorHideCap_bombardier inside CanopyFrameLegacy so it hides cleanly in BOTH
    # Pilot hero cockpit view AND Bombardier view (eliminating the 60% black slab)!
    bomb_cap = empty("ExteriorHideCap_bombardier", (0.02, _y(0.45), 0.90), exterior)
    parent_keep(bomb_cap, legacy)
    for obj_nb in (
        box("ExtNoseDeck", (0.0, _y(0.48), 0.72), (0.64, 0.46, 0.05), exterior, mats["interior"]),
        box("ExtNoseCushion", (0.0, _y(0.55), 0.78), (0.44, 0.34, 0.07), exterior, mats["leather"]),
        box("ExtLotfeBody", (0.02, _y(0.36), 0.94), (0.14, 0.18, 0.22), exterior, mats["cockpit_dark"]),
        cylinder("ExtLotfeTube", (0.02, _y(0.34), 1.07), 0.036, 0.14,
                 exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=10),
    ):
        parent_keep(obj_nb, bomb_cap)

    # 3. Asymmetric Ju 88 Pilot Instrument Coaming, Gerätebrett, Stuvi 5B Sight & Control Yoke
    # Pilot station sits port (X = -0.215, panel at Y = 2.60 -> s = 1.40)
    s_pan = 1.40
    y_pan = _y(s_pan)
    z_pan_base = float(FUSELAGE_TOP(y_pan)) - 0.04
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtPilotCoaming", (-0.18, y_pan, z_pan_base + 0.12), (0.50, 0.18, 0.10),
            exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitRlm66"].append(
        box("ExtPilotPanel", (-0.18, y_pan - 0.06, z_pan_base + 0.07), (0.48, 0.07, 0.15),
            exterior, mats["interior"])
    )
    # Stuvi 5B / Revi C/12D reflector sight mounted on port windscreen coaming
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtStuviBody", (-0.215, y_pan - 0.02, z_pan_base + 0.20), (0.056, 0.082, 0.048),
            exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitGlass"].append(
        box("ExtStuviGlass", (-0.215, y_pan - 0.04, z_pan_base + 0.245), (0.052, 0.010, 0.046),
            exterior, mats["glass_clear"], rotation=(math.radians(-38.0), 0.0, 0.0))
    )
    # Junkers open-top twin-horn control yoke in front of pilot
    parts_by_mat["ExtCockpitMetal"].append(
        cylinder_between("ExtYokeCol", (-0.215, y_pan - 0.24, z_pan_base),
                         (-0.215, y_pan - 0.28, z_pan_base + 0.16), 0.018,
                         exterior, mats["metal_strut"], vertices=8)
    )
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtYokeBar", (-0.215, y_pan - 0.28, z_pan_base + 0.16), (0.24, 0.024, 0.026),
            exterior, mats["cockpit_dark"])
    )
    for hx in (-0.33, -0.10):
        parts_by_mat["ExtCockpitDark"].append(
            box(f"ExtYokeHorn{hx:+.2f}", (hx, y_pan - 0.28, z_pan_base + 0.205), (0.022, 0.026, 0.095),
                exterior, mats["cockpit_dark"])
        )

    # Port throttle quadrant, side consoles, pilot armoured seat back & rear radio rack
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        parts_by_mat["ExtCockpitRlm66"].append(
            box(f"ExtSideConsole{sfx}", (sign * 0.44, _y(2.15), 1.48), (0.09, 1.35, 0.11),
                exterior, mats["interior"])
        )
    parts_by_mat["ExtCockpitRlm66"].append(
        box("ExtPilotSeatBack", (-0.215, _y(2.26), 1.60), (0.34, 0.045, 0.28), exterior, mats["interior"])
    )
    parts_by_mat["ExtCockpitLeather"].append(
        box("ExtPilotHeadrest", (-0.215, _y(2.22), 1.74), (0.16, 0.06, 0.095), exterior, mats["leather"])
    )
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtFuG10Rack", (0.28, _y(2.45), 1.56), (0.26, 0.38, 0.22), exterior, mats["cockpit_dark"])
    )
    # Rear dorsal B1/B2 belt-fed MG 81J rectangular ammo boxes inside aft Kanzel bay
    # Parent under ExteriorHideCap_dorsal_l/r so they render externally but hide cleanly when manning B1/B2!
    for sid_a, dx in (("dorsal_l", -0.20), ("dorsal_r", 0.20)):
        ammo_obj = box(f"ExtDorsalAmmoBox{dx:+.2f}", (dx, _y(3.32), 1.48), (0.09, 0.20, 0.09),
                       exterior, mats["interior"])
        cap_ref = bpy.data.objects.get(f"ExteriorHideCap_{sid_a}")
        if cap_ref is not None:
            parent_keep(ammo_obj, cap_ref)
        else:
            parts_by_mat["ExtCockpitRlm66"].append(ammo_obj)

    # 4. Seated Luftwaffe Bomber Crew Figures (strictly below CANOPY_TOP(y) - 0.065!)
    def add_crewman(role: str, cx: float, s_pos: float, face_sign: float, head_drop: float = 0.08):
        cy = _y(s_pos)
        z_roof = float(CANOPY_TOP(cy))
        z_floor = float(FUSELAGE_TOP(cy)) + 0.02
        head_top = z_roof - head_drop
        head_c = head_top - 0.072
        shoulder_z = head_c - 0.118
        torso_z = max(z_floor + 0.06, 0.5 * (z_floor + shoulder_z))
        torso_h = max(0.09, shoulder_z - z_floor)

        parts_by_mat["ExtCrewJacket"].append(
            box(f"Ext{role}Torso", (cx, cy, torso_z), (0.27, 0.17, torso_h), exterior, mats["pilot_jacket"])
        )
        parts_by_mat["ExtCrewJacket"].append(
            box(f"Ext{role}Shoulders", (cx, cy + face_sign * 0.01, shoulder_z), (0.37, 0.16, 0.09),
                exterior, mats["pilot_jacket"])
        )
        parts_by_mat["ExtCrewVest"].append(
            box(f"Ext{role}Schwimmweste", (cx, cy + face_sign * 0.03, shoulder_z + 0.032), (0.22, 0.16, 0.052),
                exterior, mats["pilot_mae_west"])
        )
        parts_by_mat["ExtCrewSkin"].append(
            cylinder(f"Ext{role}Neck", (cx, cy + face_sign * 0.02, head_c - 0.062), 0.042, 0.052,
                     exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8)
        )
        # Sculpted leather Luftwaffe flying helmet (LKpW 101)
        h_rings = [
            [(cx + rx * math.cos(a), cy + face_sign * 0.025 + ry * math.sin(a), head_c + dz)
             for a in (math.tau * i / 12 for i in range(12))]
            for dz, rx, ry in (
                (-0.060, 0.060, 0.070),
                (-0.010, 0.084, 0.096),
                (0.036, 0.080, 0.090),
                (0.068, 0.042, 0.046),
            )
        ]
        parts_by_mat["ExtCockpitLeather"].append(
            loft(f"Ext{role}Helmet", h_rings, exterior, mats["leather"],
                 cap_start=True, cap_end=True, split_angle_deg=45.0)
        )
        parts_by_mat["ExtCockpitDark"].append(
            box(f"Ext{role}Goggles", (cx, cy + face_sign * 0.115, head_c + 0.008), (0.100, 0.024, 0.034),
                exterior, mats["cockpit_dark"])
        )

    # Port Pilot (X = -0.220, s = 2.02, facing forward +Y, strictly below Steilkanzel roof)
    add_crewman("Pilot", cx=-0.220, s_pos=2.02, face_sign=1.0, head_drop=0.18)
    # Starboard Bombardier / Observer (X = +0.235, s = 1.72, seated slightly lower, facing forward +Y)
    add_crewman("Bombardier", cx=0.235, s_pos=1.72, face_sign=1.0, head_drop=0.22)
    # Aft Bordfunker / Dorsal Gunner (X = 0.0, s = 2.95, facing aft -Y behind twin MG 81Z)
    add_crewman("Gunner", cx=0.0, s_pos=2.95, face_sign=-1.0, head_drop=0.09)

    for grp_name, objs in parts_by_mat.items():
        if objs:
            parent_keep(maybe_join(grp_name, objs, exterior), legacy)


# ---------------------------------------------------------------------------
# Wing, Cleanly Separated Flaps/Ailerons, Tailplane, Fin & Rudder
# ---------------------------------------------------------------------------


def wing_z(x: float) -> float:
    return WING_CHORD_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_BREAK_X)


def wing_le_te_at(abs_x: float) -> tuple[float, float]:
    """Analytic straight-tapered Ju 88 A-4 wing planform with C¹ rounded A-4 wingtips."""
    ax = max(0.0, min(SPAN_HALF, abs_x))
    s_le_r, s_te_r = 2.740, 6.270
    s_le_b, s_te_b = 2.900, 6.180
    s_le_t, s_te_t = 3.960, 5.420
    if ax <= WING_ROOT_X:
        s_le, s_te = s_le_r, s_te_r
    elif ax <= WING_BREAK_X:
        f = (ax - WING_ROOT_X) / (WING_BREAK_X - WING_ROOT_X)
        s_le = s_le_r + (s_le_b - s_le_r) * f
        s_te = s_te_r + (s_te_b - s_te_r) * f
    elif ax <= WING_TIP_START_X:
        f = (ax - WING_BREAK_X) / (WING_TIP_START_X - WING_BREAK_X)
        s_le = s_le_b + (s_le_t - s_le_b) * f
        s_te = s_te_b + (s_te_t - s_te_b) * f
    else:
        dx_tip = SPAN_HALF - WING_TIP_START_X
        u = min(1.0, (ax - WING_TIP_START_X) / dx_tip)
        ds_le = (s_le_t - s_le_b) / (WING_TIP_START_X - WING_BREAK_X)
        ds_te = (s_te_t - s_te_b) / (WING_TIP_START_X - WING_BREAK_X)
        s_mid0 = 0.5 * (s_le_t + s_te_t)
        hc0 = 0.5 * (s_te_t - s_le_t)
        dmid_du = 0.5 * (ds_le + ds_te) * dx_tip
        dhc_du = 0.5 * (ds_te - ds_le) * dx_tip  # negative
        # Shifted ellipse u_e = (u + u0)/(1 + u0) matching exact C¹ tangent dhc/du at u = 0
        k_slope = -dhc_du / max(hc0, 1e-6)
        u0 = k_slope / (1.0 + k_slope)
        hc_max = hc0 / math.sqrt(max(1e-6, 1.0 - (u0 / (1.0 + u0)) ** 2))
        ue = (u + u0) / (1.0 + u0)
        hc = hc_max * math.sqrt(max(0.0, 1.0 - ue * ue))
        s_mid = s_mid0 + dmid_du * u - 0.130 * (u * u)
        s_le = s_mid - hc
        s_te = s_mid + hc
    return _y(s_le), _y(s_te)


def wing_planform(t: float):
    x = SPAN_HALF * t
    le_y, te_y = wing_le_te_at(abs(x))
    return x, max(le_y - te_y, 0.004), le_y, wing_z(x)


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t: float, chord_fraction: float, upper: bool):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, _ = naca_offset(0.02, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.0) * (abs(t) ** 1.5)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def wing_airfoil_section(t: float, c0: float, c1: float, n_chord: int = 16):
    """Closed smooth airfoil section loop between chord fractions [c0, c1]."""
    if c0 <= 0.001 and c1 >= 0.999:
        x, chord, le_y, z_center = wing_planform(t)
        twist = math.radians(-1.0) * (abs(t) ** 1.5)
        pts = []
        for cx, cz in airfoil_loop(0.02, 0.4, wing_thickness(t), count=34):
            dy = -cx * chord
            dz = cz * chord
            pts.append((
                x,
                le_y + dy * math.cos(twist) - dz * math.sin(twist),
                z_center + dy * math.sin(twist) + dz * math.cos(twist),
            ))
        return pts

    if c0 > 0.001 and c1 >= 0.999:
        # Half-cosine clustering at the hinge (c0) keeps healthy trailing-edge triangles at c1 = 1.0
        cs = [c0 + (c1 - c0) * (1.0 - math.cos(0.5 * math.pi * i / n_chord)) for i in range(n_chord + 1)]
    else:
        cs = [c0 + (c1 - c0) * 0.5 * (1.0 - math.cos(math.pi * i / n_chord)) for i in range(n_chord + 1)]
    upper = [wing_point(t, c, True) for c in cs]
    lower = [wing_point(t, c, False) for c in reversed(cs[1:-1] if c1 >= 0.999 else cs)]
    return upper + lower


def build_wing_and_controls(exterior, mats):
    """Build smooth full-span wing cleanly separated from Flaps & Ailerons (zero Z-fighting!)."""
    mat = mats["airframe"]

    def build_wing_seg(name: str, ts: list[float], c0: float, c1: float, tag_id: int):
        rings = [wing_airfoil_section(t, c0, c1, n_chord=16) for t in ts]
        obj = loft(name, rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
        set_part_tag(obj, tag_id)
        return obj

    # Center carry-through inside fuselage (t in [-0.102, +0.102], full chord)
    t_center = [-0.102 + 0.204 * i / 8.0 for i in range(9)]
    build_wing_seg("WingCenter", t_center, 0.0, 1.0, 1)

    t_break = WING_BREAK_X / SPAN_HALF
    t_tip_start = WING_TIP_START_X / SPAN_HALF
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        # Main wing box forward of control surfaces (t = 0.099 .. t_tip_start+0.001, exact dihedral break included!)
        t_box_end = t_tip_start + 0.001
        t_pos = sorted(set(
            [0.099 + (t_box_end - 0.099) * i / 30.0 for i in range(31)] + [t_break]
        ))
        ts_box = [sign * v for v in (reversed(t_pos) if sign < 0 else t_pos)]
        build_wing_seg(f"WingBox{side}", ts_box, 0.0, 0.761, 1)

        # Smooth C¹ rounded A-4 wingtip beyond aileron (t = t_tip_start .. 1.000, 14 cosine stations)
        t_tip_pos = [
            t_tip_start + (1.0 - t_tip_start) * (1.0 - math.cos(0.5 * math.pi * i / 13.0))
            for i in range(14)
        ]
        ts_tip = [sign * v for v in (reversed(t_tip_pos) if sign < 0 else t_tip_pos)]
        build_wing_seg(f"WingTip{side}", ts_tip, 0.0, 1.0, 1)

        # Cleanly separated FlapL/R (t in [0.10, 0.554], chord 0.760..1.0) & AileronL/R ([0.556, t_tip_start])
        for ctrl_name, t0_p, t1_p in ((f"Flap{side}", 0.100, 0.554), (f"Aileron{side}", 0.556, t_tip_start)):
            t0, t1 = (sign * t1_p, sign * t0_p) if sign < 0 else (sign * t0_p, sign * t1_p)
            t_mid = 0.5 * (t0 + t1)
            x_mid, chord_mid, le_mid, z_mid = wing_planform(t_mid)
            hinge = (x_mid, le_mid - 0.760 * chord_mid, z_mid)
            c_rings = []
            for i in range(23):
                t = t0 + (t1 - t0) * i / 22.0
                sec = wing_airfoil_section(t, 0.760, 1.0, n_chord=8)
                c_rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in sec])
            obj = loft(ctrl_name, c_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
            obj.location = hinge
            set_part_tag(obj, 5)

        # Underwing Junkers flap & aileron mass-balance / actuator hinge brackets
        for tx_h in (1.65, 3.75, 4.95, 6.25, 7.65, 8.90):
            t_h = sign * tx_h / SPAN_HALF
            p_lo = wing_point(t_h, 0.75, False)
            box(f"WingHinge{side}_{tx_h:.2f}", (p_lo[0], p_lo[1] - 0.02, p_lo[2] - 0.045),
                (0.024, 0.14, 0.085), exterior, mats["metal_strut"])

        # Sculpted wing-root fuselage fairing fillets (tag=1 wing camo, tucked cleanly inside s_te_r=6.27)
        fr_rings = []
        for s_f, w_f, h_f, z_f in (
            (2.85, 0.14, 0.18, WING_CHORD_Z + 0.02),
            (3.40, 0.22, 0.28, WING_CHORD_Z + 0.04),
            (4.35, 0.24, 0.26, WING_CHORD_Z + 0.02),
            (5.45, 0.19, 0.18, WING_CHORD_Z - 0.01),
            (6.20, 0.09, 0.07, WING_CHORD_Z - 0.02),
        ):
            yf = _y(s_f)
            fx_root = fuselage_side_x(yf, z_f, sign, offset=-0.03)
            fr_rings.append(ellipse_y(fx_root + sign * w_f * 0.42, yf, z_f, w_f, h_f, n=12))
        fillet = loft(f"WingRootFillet{side}", fr_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=42.0)
        set_part_tag(fillet, 1)


def tail_z(x: float) -> float:
    return TAIL_Z0 + abs(x) * math.tan(TAIL_DIHEDRAL)


def tail_edges(x: float):
    """Analytic straight-tapered Ju 88 A-4 horizontal stabilizer with smooth C¹ rounded tips."""
    ax = max(0.0, min(TAIL_SPAN_HALF, abs(x)))
    s_le0, s_te0 = 11.080, 13.060
    s_le1, s_te1 = 11.740, 12.780
    if ax <= TAIL_TIP_START_X:
        f = ax / TAIL_TIP_START_X
        s_le = s_le0 + (s_le1 - s_le0) * f
        s_te = s_te0 + (s_te1 - s_te0) * f
    else:
        dx_tip = TAIL_SPAN_HALF - TAIL_TIP_START_X
        u = min(1.0, (ax - TAIL_TIP_START_X) / dx_tip)
        ds_le = (s_le1 - s_le0) / TAIL_TIP_START_X
        ds_te = (s_te1 - s_te0) / TAIL_TIP_START_X
        s_mid0 = 0.5 * (s_le1 + s_te1)
        hc0 = 0.5 * (s_te1 - s_le1)
        dmid_du = 0.5 * (ds_le + ds_te) * dx_tip
        dhc_du = 0.5 * (ds_te - ds_le) * dx_tip
        k_slope = -dhc_du / max(hc0, 1e-6)
        u0 = k_slope / (1.0 + k_slope)
        hc_max = hc0 / math.sqrt(max(1e-6, 1.0 - (u0 / (1.0 + u0)) ** 2))
        ue = (u + u0) / (1.0 + u0)
        hc = hc_max * math.sqrt(max(0.0, 1.0 - ue * ue))
        s_mid = s_mid0 + dmid_du * u - 0.055 * (u * u)
        s_le = s_mid - hc
        s_te = s_mid + hc
    return _y(s_le), _y(s_te)


def tail_section(x: float, c0: float, c1: float, n_chord: int = 10):
    le_y, te_y = tail_edges(x)
    chord = max(le_y - te_y, 0.004)
    zc = tail_z(x)
    if c0 <= 0.001 and c1 >= 0.999:
        return [
            (x, le_y - cx * chord, zc + cz * chord)
            for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=22)
        ]
    cs = [c0 + (c1 - c0) * 0.5 * (1.0 - math.cos(math.pi * i / n_chord)) for i in range(n_chord + 1)]
    upper = [(x, le_y - c * chord, zc + naca_offset(0.0, 0.4, TAIL_THICKNESS, c)[1] * chord) for c in cs]
    lower = [
        (x, le_y - c * chord, zc - naca_offset(0.0, 0.4, TAIL_THICKNESS, c)[1] * chord)
        for c in reversed(cs[1:-1] if c1 >= 0.999 else cs)
    ]
    return upper + lower


def build_tail(exterior, mats):
    mat = mats["airframe"]
    # Fixed tailplane forward of elevator hinge (|x| <= TAIL_TIP_START_X, aligned cleanly with Elevator & Tip)
    half = span_stations(TAIL_TIP_START_X, 18)
    xs = [-x for x in reversed(half[1:])] + half
    tp = loft("Tailplane", [tail_section(x, 0.0, 0.701, n_chord=13) for x in xs],
              exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(tp, 3)

    # Center tailplane fairing behind elevator split
    xs_c = [-0.14 + 0.28 * i / 4.0 for i in range(5)]
    tp_c = loft("TailplaneCenter", [tail_section(x, 0.698, 1.0, n_chord=6) for x in xs_c],
                exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(tp_c, 3)

    # Cleanly separated Elevators (`ElevatorL`, `ElevatorR`) + smooth full-chord C¹ rounded TailplaneTipL/R
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x0, x1 = (side * TAIL_TIP_START_X, side * 0.13) if side < 0 else (side * 0.13, side * TAIL_TIP_START_X)
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        hinge = (x_mid, le_mid - 0.700 * (le_mid - te_mid), tail_z(x_mid))
        e_rings = []
        for i in range(15):
            x = x0 + (x1 - x0) * i / 14.0
            sec = tail_section(x, 0.700, 1.0, n_chord=9)
            e_rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in sec])
        obj = loft(f"Elevator{suffix}", e_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
        obj.location = hinge
        set_part_tag(obj, 5)

        tip_xs_pos = [
            (TAIL_TIP_START_X - 0.005) + (TAIL_SPAN_HALF - (TAIL_TIP_START_X - 0.005)) * (1.0 - math.cos(0.5 * math.pi * i / 11.0))
            for i in range(12)
        ]
        tip_xs = [side * vx for vx in (reversed(tip_xs_pos) if side < 0 else tip_xs_pos)]
        tip_obj = loft(f"TailplaneTip{suffix}", [tail_section(x, 0.0, 1.0, n_chord=12) for x in tip_xs],
                       exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
        set_part_tag(tip_obj, 3)

        for hx in (1.05, 2.35):
            le_h, te_h = tail_edges(hx)
            hy = le_h - 0.70 * (le_h - te_h)
            box(f"ElevHinge{suffix}_{hx:.2f}", (side * hx, hy, tail_z(hx) - 0.048),
                (0.022, 0.10, 0.055), exterior, mats["metal_strut"])

    build_fin(exterior, mats)


def build_fin(exterior, mats):
    """Analytic C¹-continuous rounded Ju 88 A-4 fin & rudder (Spec 0140: FM 30-30 p.122 & NAN 1943)."""
    mat = mats["airframe"]
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = float(FUSELAGE_BOTTOM(hinge_y)) - 0.16
    z_spine = 1.240
    # Smooth forward-peaked rounded Ju 88 crown centered at s_c = 13.30, top_z = 3.140 m
    # (matches both FM 30-30 p.122 & NAN 1943 within <= 2.5 cm, zero hinge cliff).
    s_c, top_z = 13.300, 3.140
    z_cf, a_fwd = 2.520, 0.540
    b_fwd = top_z - z_cf
    z_ca, a_aft, p_aft = 1.520, 1.040, 1.92
    b_aft = top_z - z_ca
    def _z_aft_at_s(s_val: float) -> float:
        u_v = max(0.0, min(1.0, (s_val - s_c) / a_aft))
        return z_ca + b_aft * (max(0.0, 1.0 - u_v * u_v) ** (1.0 / p_aft))

    gap = 0.0005  # crisp 1 mm hinge seam (<= 1.0 mm check_fin_tip.py on sloped crown)
    z_fin_hinge = _z_aft_at_s(RUDDER_HINGE_S - gap)
    z_rud_top = _z_aft_at_s(RUDDER_HINGE_S + gap)

    # Exact tangent join from straight swept fin LE (FIN_LE_S = 11.74, z_spine = 1.240) to forward arch
    u0 = (FIN_LE_S - s_c) / a_fwd
    v0 = (z_spine - z_cf) / b_fwd
    r2 = u0 * u0 + v0 * v0
    sr = math.sqrt(max(0.0, r2 - 1.0))
    u_t = (u0 + v0 * sr) / r2
    v_t = (v0 - u0 * sr) / r2
    s_tan = s_c + a_fwd * u_t
    z_tan = z_cf + b_fwd * v_t

    # Aft rudder trailing edge profile below z_ca = 1.520 (smooth curved TE & rounded lower tailpost)
    aft_te_curve = Curve([
        (root_z, 13.86),
        (root_z + 0.10, 14.14),
        (root_z + 0.24, 14.31),
        (1.16, 14.34),
        (z_ca, s_c + a_aft),
    ])

    def fin_le_te_s(z: float) -> tuple[float, float]:
        if z >= top_z - 1e-5:
            return s_c - 0.004, s_c + 0.004
        if z >= z_tan:
            v = min(1.0, max(0.0, (z - z_cf) / b_fwd))
            u = math.sqrt(max(0.0, 1.0 - v * v))
            s_le = s_c - a_fwd * u
        elif z >= z_spine:
            f = (z - z_spine) / (z_tan - z_spine)
            s_le = FIN_LE_S + (s_tan - FIN_LE_S) * f
        else:
            s_le = RUDDER_HINGE_S - 0.55

        if z >= z_ca:
            v = min(1.0, max(0.0, (z - z_ca) / b_aft))
            u = math.sqrt(max(0.0, 1.0 - (v ** p_aft)))
            s_te = s_c + a_aft * u
        else:
            s_te = float(aft_te_curve(z))
        return s_le, s_te

    # Cosine-clustered vertical stations aligned to exact analytical curve at fin TE & rudder LE
    levels_fin_lower = [
        root_z + (z_fin_hinge - root_z) * math.sin(0.5 * math.pi * i / 23.0)
        for i in range(24)
    ]
    levels_rud = [
        root_z + (z_rud_top - root_z) * math.sin(0.5 * math.pi * i / 23.0)
        for i in range(24)
    ]
    levels_crown = [
        z_fin_hinge + (top_z - z_fin_hinge) * math.sin(0.5 * math.pi * i / 8.0)
        for i in range(1, 9)
    ]
    hinge_z = 0.5 * (root_z + z_rud_top)
    fin_rings, rudder_rings = [], []

    def _thickness_at(z: float) -> float:
        cap_t = max(0.0, (z - z_cf) / b_fwd)
        thick_scale = math.sqrt(max(0.02, 1.0 - cap_t * cap_t)) if z > z_cf else 1.0
        return 0.10 * (0.25 + 0.75 * thick_scale)

    for z in levels_fin_lower:
        s_le, s_te = fin_le_te_s(z)
        le_y, te_y = _y(s_le), _y(s_te)
        le_y = max(le_y, hinge_y + gap + 0.004)
        te_y = min(te_y, hinge_y + gap - 0.002)
        chord = le_y - te_y
        thickness = _thickness_at(z)

        def point_f(xc, sign_p, le=le_y, c=chord, zz=z, th=thickness):
            return (sign_p * naca_offset(0.0, 0.4, th, xc)[1] * c, le - xc * c, zz)

        hf_fin = max(0.02, min(0.995, (le_y - (hinge_y + gap)) / chord))
        fin_xs = [hf_fin * 0.5 * (1.0 - math.cos(math.pi * i / 14.0)) for i in range(15)]
        fin_rings.append(
            [point_f(xc, 1.0) for xc in fin_xs] + [point_f(xc, -1.0) for xc in reversed(fin_xs[1:])]
        )

    for z in levels_rud:
        s_le, s_te = fin_le_te_s(z)
        le_y, te_y = _y(s_le), _y(s_te)
        le_y = max(le_y, hinge_y + gap + 0.004)
        te_y = min(te_y, hinge_y - gap - 0.0008)
        chord = le_y - te_y
        thickness = _thickness_at(z)

        def point_r(xc, sign_p, le=le_y, c=chord, zz=z, th=thickness):
            return (sign_p * naca_offset(0.0, 0.4, th, xc)[1] * c, le - xc * c, zz)

        hf_rud = max(0.02, min(0.995, (le_y - (hinge_y - gap)) / chord))
        rud_xs = [hf_rud + (1.0 - hf_rud) * i / 9.0 for i in range(10)]
        rudder_rings.append([
            (p[0], p[1] - hinge_y, p[2] - hinge_z)
            for p in ([point_r(xc, 1.0) for xc in rud_xs] + [point_r(xc, -1.0) for xc in reversed(rud_xs[:-1])])
        ])

    # Continue Fin seamlessly over the top arch (z_fin_hinge < z <= top_z) with identical 29-vertex ring topology
    for z in levels_crown:
        s_le, s_te = fin_le_te_s(z)
        le_y = _y(s_le)
        te_y = max(_y(s_te), hinge_y + gap)
        if le_y <= te_y + 0.004:
            mid_y = 0.5 * (le_y + te_y)
            le_y, te_y = mid_y + 0.003, mid_y - 0.003
        chord = le_y - te_y
        thickness = _thickness_at(z)
        fin_xs = [0.5 * (1.0 - math.cos(math.pi * i / 14.0)) for i in range(15)]
        fin_rings.append(
            [(naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le_y - xc * chord, z) for xc in fin_xs]
            + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le_y - xc * chord, z) for xc in reversed(fin_xs[1:])]
        )

    fin_obj = loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(fin_obj, 4)
    rudder = loft("Rudder", rudder_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)
    rudder.location = (0.0, hinge_y, hinge_z)
    set_part_tag(rudder, 5)

    # Rudder hinge brackets
    for z_h in (1.55, 2.35):
        box(f"FinHinge_{z_h:.2f}", (0.0, hinge_y, z_h), (0.095, 0.046, 0.024),
            exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# Twin Junkers Jumo 211J-1 Annular-Radiator Nacelles & Broad-Blade VDM Props
# ---------------------------------------------------------------------------


def nacelle_ring(x: float, st: float, radius: float, zc: float, count: int = 40, flatten: float = 1.0):
    y = _y(st)
    return [
        (x + radius * math.cos(math.tau * i / count), y, zc + flatten * radius * math.sin(math.tau * i / count))
        for i in range(count)
    ]


def nacelle_centre_z(st: float) -> float:
    # Preserve exact baseline nacelle centerline through s <= 4.95 so gear.toml wheel wells &
    # curved rear doors keep exact clearance, then tuck the blunt tail dome smoothly into the wing TE.
    f = min(1.0, max(0.0, (st - 3.3) / 3.3))
    f = f * f * (3.0 - 2.0 * f)
    z = NACELLE_Z + 0.75 * (WING_CHORD_Z - NACELLE_Z) * f
    if st > 4.95:
        u = min(1.0, (st - 4.95) / 1.19)
        z += 0.035 * u * u
    return z


# Jumo 211J-1 nacelle: identical through s = 4.95 (covers full gear.toml wheel well y = +1.36..-0.70),
# then closes cleanly in a blunt cosine-clustered teardrop dome flush at the wing TE (s = 6.14, zero spike!).
NACELLE_PROFILE = [
    (RADIATOR_S - 0.02, 0.58),
    (1.12, 0.65),
    (1.32, 0.685),
    (1.60, 0.70),
    (2.05, 0.71),
    (2.55, 0.71),
    (3.10, 0.69),
    (3.65, 0.64),
    (4.25, 0.57),
    (4.95, 0.46),
    (5.28, 0.40),
    (5.56, 0.33),
    (5.80, 0.25),
    (5.96, 0.18),
    (6.07, 0.11),
    (6.14, 0.03),
]


def build_nacelles_and_props(exterior, mats):
    """Build twin Junkers Jumo 211J-1 annular-radiator nacelles with sculpted nose
    cooling gill rings, recessed circular radiator cores & radial vanes, starboard
    supercharger ram-air elbow scoops, swept individual exhaust stacks/dampers with
    hollow bores, ventral oil-cooler outlets, and broad-blade VDM propellers with
    spinners, backplates & machined root cuffs.
    """
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X

        # 1. Sculpted 48-segment Jumo 211J-1 cowling & aft wing-blended nacelle tail
        rings = [
            nacelle_ring(x, st, r, nacelle_centre_z(st), count=48, flatten=NACELLE_FLATTEN)
            for st, r in NACELLE_PROFILE
        ]
        nac = loft(f"Nacelle{suffix}", rings, exterior, mats["airframe"],
                   cap_start=False, cap_end=True, split_angle_deg=36.0)
        set_part_tag(nac, 2)

        # 2. Annular Radiator Nose: rolled brushed-metal cowl lip, deep recessed honeycomb
        #    core, inner oil-cooler ring baffle & 16 radial radiator support vanes
        lip_rings = [
            nacelle_ring(x, RADIATOR_S - 0.02, 0.580, NACELLE_Z, count=48, flatten=NACELLE_FLATTEN),
            nacelle_ring(x, RADIATOR_S - 0.055, 0.548, NACELLE_Z, count=48, flatten=0.935),
            nacelle_ring(x, RADIATOR_S - 0.050, 0.502, NACELLE_Z, count=48, flatten=0.965),
            nacelle_ring(x, RADIATOR_S + 0.085, 0.478, NACELLE_Z, count=48, flatten=0.990),
        ]
        lip = loft(f"RadiatorLip{suffix}", lip_rings, exterior, mats["airframe"],
                   cap_start=False, cap_end=False, split_angle_deg=50.0)
        set_part_tag(lip, 2)

        # Brushed aluminum leading intake highlight ring
        clean_tube(
            f"RadiatorIntakeRing{suffix}",
            nacelle_ring(x, RADIATOR_S - 0.054, 0.532, NACELLE_Z, count=44, flatten=0.95)
            + [nacelle_ring(x, RADIATOR_S - 0.054, 0.532, NACELLE_Z, count=44, flatten=0.95)[0]],
            0.014, exterior, mats["metal_hub"], sides=8,
        )
        # Recessed dark circular honeycomb radiator core + inner & mid circular baffle rings
        annulus(f"RadiatorCore{suffix}", (x, _y(RADIATOR_S + 0.075), NACELLE_Z),
                0.315, 0.482, 44, exterior, mats["radiator_core"])
        clean_tube(
            f"RadiatorMidBaffle{suffix}",
            nacelle_ring(x, RADIATOR_S + 0.036, 0.415, NACELLE_Z, count=36, flatten=0.98)
            + [nacelle_ring(x, RADIATOR_S + 0.036, 0.415, NACELLE_Z, count=36, flatten=0.98)[0]],
            0.009, exterior, mats["metal_strut"], sides=6,
        )
        cylinder(f"RadiatorInnerHub{suffix}", (x, _y(RADIATOR_S + 0.055), NACELLE_Z),
                 0.325, 0.065, exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=32)
        for i in range(16):
            ang = math.tau * i / 16.0 + math.pi / 16.0
            c, sn = math.cos(ang), math.sin(ang)
            cylinder_between(
                f"RadiatorVane{suffix}{i}",
                (x + 0.325 * c, _y(RADIATOR_S + 0.032), NACELLE_Z + 0.325 * sn),
                (x + 0.495 * c, _y(RADIATOR_S + 0.032), NACELLE_Z + 0.485 * sn),
                0.010, exterior, mats["metal_strut"], vertices=6,
            )

        # 3. Iconic Ju 88 Jumo 211 Annular Nose Cooling Gill Flaps (20 flared radial gills!)
        # Encircling the cowling just behind the annular radiator (s = 1.38..1.60)
        n_gills = 20
        for gi in range(n_gills):
            ang = math.tau * gi / n_gills + math.pi / n_gills
            c, sn = math.cos(ang), math.sin(ang)
            r_g = 0.696
            rx_g = r_g * c
            rz_g = r_g * NACELLE_FLATTEN * sn
            # Tangential flap leaf hinged forward and flared slightly outward aft
            tx, tz = -sn, c * NACELLE_FLATTEN
            tlen = math.hypot(tx, tz)
            tx, tz = tx / tlen, tz / tlen
            nx_g, nz_g = c, sn / NACELLE_FLATTEN
            nlen = math.hypot(nx_g, nz_g)
            nx_g, nz_g = nx_g / nlen, nz_g / nlen
            w_half = 0.088
            y_f = _y(1.34)
            y_a = _y(1.56)
            flare = 0.026
            thick = 0.010
            gv = [
                (x + rx_g - tx * w_half, y_f, NACELLE_Z + rz_g - tz * w_half),
                (x + rx_g + tx * w_half, y_f, NACELLE_Z + rz_g + tz * w_half),
                (x + rx_g + tx * w_half + nx_g * flare, y_a, NACELLE_Z + rz_g + tz * w_half + nz_g * flare),
                (x + rx_g - tx * w_half + nx_g * flare, y_a, NACELLE_Z + rz_g - tz * w_half + nz_g * flare),
                (x + rx_g - tx * w_half - nx_g * thick, y_f, NACELLE_Z + rz_g - tz * w_half - nz_g * thick),
                (x + rx_g + tx * w_half - nx_g * thick, y_f, NACELLE_Z + rz_g + tz * w_half - nz_g * thick),
                (x + rx_g + tx * w_half + nx_g * (flare - thick), y_a, NACELLE_Z + rz_g + tz * w_half + nz_g * (flare - thick)),
                (x + rx_g - tx * w_half + nx_g * (flare - thick), y_a, NACELLE_Z + rz_g - tz * w_half + nz_g * (flare - thick)),
            ]
            gf = [
                (0, 1, 2, 3), (7, 6, 5, 4),
                (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0),
            ]
            gill = mesh_object(f"CowlGill{suffix}_{gi:02d}", gv, gf, exterior, mats["airframe"], smooth=False)
            set_part_tag(gill, 2)
        # Dark recessed gill cooling exit gap band right behind the gills
        cylinder(f"CowlGillGap{suffix}", (x, _y(1.54), NACELLE_Z), 0.678, 0.085,
                 exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=32)

        # 4. Starboard Supercharger Ram-Air Elbow Scoop on EACH Jumo 211J-1 Nacelle (+X cheek!)
        sc_x = x + 0.66
        sc_z = NACELLE_Z + 0.14
        sc_rings = [
            ellipse_y(sc_x + 0.024, _y(1.66), sc_z, 0.064, 0.062, 16),
            ellipse_y(sc_x + 0.050, _y(1.88), sc_z, 0.076, 0.072, 16),
            ellipse_y(sc_x + 0.046, _y(2.30), sc_z - 0.015, 0.070, 0.066, 16),
            ellipse_y(sc_x + 0.020, _y(2.70), sc_z - 0.035, 0.050, 0.048, 16),
            ellipse_y(sc_x - 0.025, _y(3.00), sc_z - 0.050, 0.024, 0.024, 16),
        ]
        sc_obj = loft(f"SuperchargerScoop{suffix}", sc_rings, exterior, mats["airframe"],
                      cap_start=False, cap_end=True, split_angle_deg=44.0)
        set_part_tag(sc_obj, 2)
        clean_tube(f"SuperchargerLip{suffix}", sc_rings[0] + sc_rings[0][:1],
                   0.010, exterior, mats["metal_hub"], sides=6)
        cylinder(f"SuperchargerBore{suffix}", (sc_x + 0.024, _y(1.70), sc_z),
                 0.054, 0.042, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=12)

        # 5. Swept Individual Jumo 211J Exhaust Stacks, Heat Shields, Flame Dampers & Hollow Bores
        for f_side, f_tag in ((-1.0, "In"), (1.0, "Out")):
            ang_ex = math.radians(-30.0)
            ex_x = x + f_side * 0.685 * math.cos(ang_ex)
            ex_z = NACELLE_Z + 0.685 * NACELLE_FLATTEN * math.sin(ang_ex)
            # Heat-shield backing plate flush against lower-flank cowling
            plate = box(f"ExhaustPlate{suffix}{f_tag}", (ex_x - f_side * 0.012, _y(2.14), ex_z),
                        (0.018, 1.12, 0.14), exterior, mats["hot_steel"])
            plate.rotation_euler = (0.0, f_side * math.radians(-28.0), 0.0)
            # Slim flame-damper glare shroud hood above the ejector stacks
            hood = box(f"ExhaustHood{suffix}{f_tag}", (ex_x + f_side * 0.058, _y(2.18), ex_z + 0.058),
                       (0.092, 1.08, 0.020), exterior, mats["exhaust"])
            hood.rotation_euler = (0.0, f_side * math.radians(-18.0), 0.0)
            # 6 swept-aft individual ejector stacks with dark hollow bores
            for i in range(6):
                st_e = 1.66 + 0.175 * i
                p0 = (ex_x - f_side * 0.01, _y(st_e), ex_z)
                p1 = (ex_x + f_side * 0.115, _y(st_e + 0.145), ex_z - 0.048)
                cylinder_between(f"ExhaustStack{suffix}{f_tag}{i}", p0, p1, 0.030,
                                 exterior, mats["exhaust"], vertices=10)
                cylinder_between(
                    f"ExhaustBore{suffix}{f_tag}{i}",
                    (p1[0] - f_side * 0.010, p1[1] + 0.012, p1[2] + 0.004),
                    (p1[0] + f_side * 0.006, p1[1] - 0.008, p1[2] - 0.003),
                    0.022, exterior, mats["exhaust_bore"], vertices=8,
                )

        # 6. Underwing / Ventral Nacelle Oil-Cooler Exit Duct & Adjustable Flap
        oc_y = _y(2.45)
        oc_z = NACELLE_Z - 0.625
        box(f"OilCoolerExitBore{suffix}", (x, oc_y, oc_z + 0.025), (0.36, 0.22, 0.09),
            exterior, mats["exhaust_bore"])
        box(f"OilCoolerFlap{suffix}", (x, oc_y - 0.08, oc_z - 0.025), (0.38, 0.26, 0.018),
            exterior, mats["hot_steel"], rotation=(math.radians(-14.0), 0.0, 0.0))
        cylinder_between(
            f"OilCoolerAct{suffix}", (x, oc_y + 0.02, oc_z + 0.03), (x, oc_y - 0.09, oc_z - 0.03),
            0.010, exterior, mats["chrome"], vertices=6,
        )

        # 7. Broad-Blade 3-Blade VDM Propellers (`PropellerL/R`) with Spinners, Backplates & Root Cuffs
        prop = empty(f"Propeller{suffix}", (x, _y(PROP_S), NACELLE_Z), exterior)

        spin_profile = (
            (SPINNER_TIP_S, 0.014),
            (0.50, 0.082),
            (0.58, 0.152),
            (0.68, 0.218),
            (0.80, 0.276),
            (0.92, 0.314),
            (RADIATOR_S + 0.01, 0.328),
            (RADIATOR_S + 0.04, 0.220),
        )
        spin_rings = [
            ellipse_y(x, _y(st_s), NACELLE_Z, rad_s, rad_s, 36)
            for st_s, rad_s in spin_profile
        ]
        spinner = loft(f"Spinner{suffix}", spin_rings, exterior, mats["spinner"],
                       cap_start=True, cap_end=True, split_angle_deg=45.0)
        parent_keep(spinner, prop)

        # Subtle white KG 54 1. Staffel spinner nose cap band (s = 0.44..0.58)
        cap_rings = [
            ellipse_y(x, _y(st_s), NACELLE_Z, rad_s + 0.0025, rad_s + 0.0025, 32)
            for st_s, rad_s in ((SPINNER_TIP_S - 0.002, 0.015), (0.50, 0.082), (0.58, 0.152))
        ]
        spin_cap = loft(f"SpinnerCap{suffix}", cap_rings, exterior, mats["spinner_white"],
                        cap_start=True, cap_end=False, split_angle_deg=45.0)
        parent_keep(spin_cap, prop)

        # Brushed aluminum spinner backplate ring
        backplate = cylinder(f"SpinnerBackplate{suffix}", (x, _y(RADIATOR_S + 0.015), NACELLE_Z),
                             0.332, 0.020, exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=32)
        parent_keep(backplate, prop)

        # 3 broad-chord VDM paddle blades (`PropellerBladesL/R`) + machined pitch root cuffs
        # Keep "Blades" in names so blueprint_score.py `--hide-blades` hides them cleanly!
        blade_sec = (
            (-0.50, 0.00), (-0.42, 0.28), (-0.28, 0.44), (-0.08, 0.50), (0.14, 0.44),
            (0.34, 0.30), (0.46, 0.14), (0.50, 0.00), (0.44, -0.14), (0.28, -0.28),
            (0.08, -0.36), (-0.16, -0.38), (-0.34, -0.32), (-0.44, -0.18),
        )
        blade_stations = (
            (0.28, 0.155, 45.0, 0.060),
            (0.45, 0.245, 40.5, 0.052),
            (0.68, 0.335, 34.5, 0.044),
            (0.95, 0.388, 28.5, 0.036),
            (1.22, 0.392, 23.5, 0.028),
            (1.44, 0.340, 20.0, 0.022),
            (1.58, 0.235, 18.0, 0.016),
            (1.65, 0.130, 17.0, 0.012),
            (PROP_RADIUS, 0.052, 16.5, 0.009),
        )
        blade_meshes = []
        cuff_meshes = []
        for j in range(3):
            theta = math.pi * 0.5 + j * math.tau / 3.0 + math.radians(15.0)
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
                    (x + rx * 0.24, _y(PROP_S), NACELLE_Z + rz * 0.24),
                    (x + rx * 0.39, _y(PROP_S), NACELLE_Z + rz * 0.39),
                    0.064, exterior, mats["metal_strut"], vertices=12,
                )
            )
        parent_keep(join_meshes(f"PropellerBlades{suffix}", blade_meshes, exterior), prop)
        parent_keep(join_meshes(f"PropellerBladesCuffs{suffix}", cuff_meshes, exterior), prop)


# ---------------------------------------------------------------------------
# Articulated Rotating-Oleo Undercarriage (Exact Ground Contacts & 28 Nodes)
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    """Articulated Ju 88 A-4 main undercarriage (`GearMainL/R`, exact contact Z = -1.650 m)
    and tailwheel (`GearTail`, exact contact Z = -0.495 m matching aircraft.json without
    changing aircraft.json or FleetExteriorKinematicsModel wheel local spin centers!),
    preserving ALL exact contract nodes (`GearLegL+1/-1`, `GearLegR+1/-1`, `GearAxleL/R`,
    `GearWheelL/R`, `GearHubL/R`, `GearTailLeg`, `GearTailWheel`).
    """
    wy = _y(MAIN_WHEEL_S)
    wz_legacy = ground_z(wy) + MAIN_WHEEL_R  # -1.0128 m (ProfileJu88.mainWheelLeft local Y)
    wz = -1.650 + MAIN_WHEEL_R               # -1.1000 m -> exact unloaded bottom Z = -1.650 m
    top_z = NACELLE_Z - 0.55
    width = 0.30

    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x = side * NACELLE_X
        pivot = empty(f"GearMain{suffix}", (x, _y(3.75), top_z), exterior)

        # Dark recessed nacelle wheel-well cavity liner (static inside nacelle belly)
        box(f"NacelleWheelWell{suffix}", (x, wy - 0.65, top_z + 0.08), (0.68, 1.65, 0.14),
            exterior, mats["exhaust_bore"])

        chrome_parts = []
        hub_parts = []
        detail_parts = []
        brace_parts = []

        # Twin articulated oleo legs keeping EXACT names `GearLegL-1`, `GearLegL+1`, `GearLegR-1`, `GearLegR+1`!
        for k in (-1.0, 1.0):
            leg_parts = []
            p_top = (x + k * 0.24, _y(3.75), top_z)
            p_mid = (x + k * 0.24, wy + 0.14, -0.48)
            p_bot = (x + k * 0.24, wy, wz)
            # Upper cast oleo barrel cylinder
            leg_parts.append(cylinder_between(
                f"GearOleoUpper{suffix}{k:+.0f}", p_top, p_mid, 0.068,
                exterior, mats["metal_strut"], vertices=14,
            ))
            # Lower axle fork sleeve around wheel spindle
            leg_parts.append(cylinder(
                f"GearSpindleBoss{suffix}{k:+.0f}", p_bot, 0.072, 0.075,
                exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12,
            ))
            # Diagonal aft folding retraction drag brace
            leg_parts.append(cylinder_between(
                f"GearDragBrace{suffix}{k:+.0f}",
                (x + k * 0.22, wy - 0.85, top_z + 0.04),
                (x + k * 0.24, wy + 0.12, -0.38),
                0.032, exterior, mats["metal_strut"], vertices=10,
            ))
            if k < 0:
                # Upper trunnion beam & diagonal cross-brace joined onto -1 leg
                leg_parts.append(cylinder(
                    f"GearTrunnion{suffix}", (x, _y(3.75), top_z), 0.056, 0.56,
                    exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12,
                ))
                leg_parts.append(cylinder_between(
                    f"GearCrossA{suffix}", (x - 0.23, _y(3.64), -0.05), (x + 0.23, wy + 0.14, -0.42),
                    0.022, exterior, mats["metal_strut"], vertices=8,
                ))
                leg_parts.append(cylinder_between(
                    f"GearCrossB{suffix}", (x + 0.23, _y(3.64), -0.05), (x - 0.23, wy + 0.14, -0.42),
                    0.022, exterior, mats["metal_strut"], vertices=8,
                ))
            else:
                # Articulated torque scissor links + curved sheet-metal mudguard joined onto +1 leg
                knee = (x + 0.24, wy - 0.22, -0.79)
                leg_parts.append(cylinder_between(
                    f"GearScissorUp{suffix}", (x + 0.24, wy + 0.10, -0.50), knee,
                    0.018, exterior, mats["metal_strut"], vertices=8,
                ))
                leg_parts.append(cylinder_between(
                    f"GearScissorLo{suffix}", knee, (x + 0.24, wy - 0.02, wz + 0.05),
                    0.018, exterior, mats["metal_strut"], vertices=8,
                ))
                hub_parts.append(cylinder(
                    f"GearScissorPin{suffix}", knee, 0.024, 0.068,
                    exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=8,
                ))
                mg_rings = []
                for a_deg in range(44, 152, 18):
                    a = math.radians(a_deg)
                    r_mg = MAIN_WHEEL_R + 0.044
                    cy_m = wy + r_mg * math.cos(a)
                    cz_m = wz + r_mg * math.sin(a)
                    mg_rings.append([
                        (x - 0.165, cy_m, cz_m),
                        (x + 0.165, cy_m, cz_m),
                        (x + 0.165, cy_m - 0.012 * math.cos(a), cz_m - 0.012 * math.sin(a)),
                        (x - 0.165, cy_m - 0.012 * math.cos(a), cz_m - 0.012 * math.sin(a)),
                    ])
                leg_parts.append(loft(
                    f"GearMudguard{suffix}", mg_rings, exterior, mats["metal_strut"],
                    cap_start=True, cap_end=True, split_angle_deg=45.0,
                ))
            parent_keep(maybe_join(f"GearLeg{suffix}{k:+.0f}", leg_parts, exterior), pivot)

            # Machined collar & gleaming chrome lower oleo piston
            hub_parts.append(cylinder(
                f"GearCollar{suffix}{k:+.0f}", p_mid, 0.080, 0.074,
                exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=14,
            ))
            chrome_parts.append(cylinder_between(
                f"GearPiston{suffix}{k:+.0f}", p_mid, p_bot, 0.048,
                exterior, mats["chrome"], vertices=14,
            ))

        # Flexible hydraulic brake line routed cleanly along inboard leg
        detail_parts.append(clean_tube(
            f"GearBrakeLine{suffix}",
            [
                (x - side * 0.26, _y(3.68), -0.02),
                (x - side * 0.27, wy + 0.16, -0.46),
                (x - side * 0.26, wy + 0.08, -0.79),
                (x - side * 0.21, wy, wz),
            ],
            0.011, exterior, mats["dark_ext"], sides=6,
        ))

        # Axle (`GearAxleL/R`), cast bolted hub (`GearHubL/R`) & brake drum
        axle = cylinder_between(f"GearAxle{suffix}", (x - 0.28, wy, wz), (x + 0.28, wy, wz),
                                0.052, exterior, mats["metal_hub"], vertices=14)
        hub_parts.append(cylinder(f"GearHubCore{suffix}", (x, wy, wz), 0.255, width * 0.96,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=24))
        brace_parts.append(cylinder(f"GearHubCap{suffix}", (x, wy, wz), 0.115, width * 1.12,
                                    exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=14))
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                detail_parts.append(cylinder(
                    f"GearBolt{suffix}_{bi}_{fs:+.0f}",
                    (x + fs * width * 0.49, wy + 0.175 * math.cos(ba), wz + 0.175 * math.sin(ba)),
                    0.015, 0.020, exterior, mats["dark_ext"], axis=(1, 0, 0), vertices=6,
                ))

        # Contoured diamond-tread Luftwaffe main tyre (`GearWheelL/R`, EXACT radius 0.55 m!)
        # Keep local mesh center at wz_legacy for ProfileJu88.mainWheelLeft spin parity while
        # shifting node location in world Z so tyre bottom touches exact -1.650 m!
        wheel = contoured_tyre(f"GearWheel{suffix}", (x, wy, wz_legacy), MAIN_WHEEL_R, width,
                               exterior, mats["tyre"], radial_seg=48, diamond_tread=True)
        wheel.location = Vector((0.0, 0.0, wz - wz_legacy))

        # Twin curved, nacelle-contoured tapered main-gear bay doors (no sharp boxy corners!)
        door_meshes = []
        y_d_fwd = wy + 0.12
        y_d_aft = wy - 1.24
        door_st = [
            (0.00, 0.16, 0.010),
            (0.08, 0.25, 0.014),
            (0.22, 0.30, 0.016),
            (0.55, 0.30, 0.016),
            (0.82, 0.27, 0.015),
            (0.94, 0.20, 0.013),
            (1.00, 0.13, 0.009),
        ]
        n_arc_d = 6
        for ds, dlbl in ((-1.0, "In"), (1.0, "Out")):
            hinge_x = x + ds * 0.32
            hinge_z = top_z + 0.02
            d_rings = []
            for frac, depth, thick in door_st:
                yd = y_d_fwd + (y_d_aft - y_d_fwd) * frac
                # Nacelle narrows slightly aft -> hinge curves subtly inward toward rear
                hx = hinge_x - ds * 0.045 * (frac ** 1.6)
                hz = hinge_z + 0.055 * (frac ** 1.4)
                ring = []
                # Curved clamshell arc hanging open ~12 deg outboard/inboard with subtle belly camber
                # Outer face (top hinge -> lower lip)
                for j in range(n_arc_d):
                    u = j / (n_arc_d - 1)
                    camber = 0.028 * math.sin(math.pi * u)
                    px = hx + ds * (0.055 * u + camber + thick * 0.5)
                    pz = hz - depth * u
                    ring.append((px, yd, pz))
                # Inner face (lower lip -> top hinge)
                for j in range(n_arc_d - 1, -1, -1):
                    u = j / (n_arc_d - 1)
                    camber = 0.028 * math.sin(math.pi * u)
                    px = hx + ds * (0.055 * u + camber - thick * 0.5)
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

            # Subtle inner structural stiffener ribs tucked on inside face of each curved door
            for r_frac in (0.28, 0.54, 0.78):
                ry_d = y_d_fwd + (y_d_aft - y_d_fwd) * r_frac
                hx = hinge_x - ds * 0.045 * (r_frac ** 1.6)
                hz = hinge_z + 0.055 * (r_frac ** 1.4)
                detail_parts.append(cylinder_between(
                    f"GearDoorRib{suffix}{dlbl}_{r_frac:.2f}",
                    (hx + ds * 0.008, ry_d, hz - 0.03),
                    (hx + ds * 0.052, ry_d, hz - 0.25),
                    0.008, exterior, mats["metal_strut"], vertices=6,
                ))

        parent_keep(axle, pivot)
        parent_keep(maybe_join(f"GearHub{suffix}", hub_parts, exterior), pivot)
        parent_keep(maybe_join(f"GearChrome{suffix}", chrome_parts, exterior), pivot)
        parent_keep(maybe_join(f"GearDetail{suffix}", detail_parts, exterior), pivot)
        parent_keep(maybe_join(f"GearHubCapGrp{suffix}", brace_parts, exterior), pivot)
        parent_keep(wheel, pivot)
        parent_keep(maybe_join(f"GearDoors{suffix}", door_meshes, exterior), pivot)

    # --- Articulated Tailwheel (`GearTail`, `GearTailLeg`, `GearTailWheel`, EXACT bottom -0.495 m!) ---
    ty = _y(TAIL_WHEEL_S)
    tz_legacy = ground_z(ty) + TAIL_WHEEL_R  # +0.1156 m (ProfileJu88.thirdWheel local Y)
    tz = -0.495 + TAIL_WHEEL_R               # -0.2750 m -> exact unloaded bottom Z = -0.495 m
    tail_top = float(FUSELAGE_BOTTOM(ty + 0.25)) + 0.08
    tail_pivot = empty("GearTail", (0.0, ty + 0.25, tail_top), exterior)

    t_leg = []
    t_chrome = []
    t_hub = []
    z_mid = tail_top - 0.30
    t_leg.append(cylinder_between("GearTailOleo", (0.0, ty + 0.25, tail_top), (0.0, ty + 0.08, z_mid),
                                  0.044, exterior, mats["metal_strut"], vertices=12))
    t_hub.append(cylinder("GearTailCollar", (0.0, ty + 0.08, z_mid), 0.054, 0.048,
                          exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=10))
    t_chrome.append(cylinder_between("GearTailPiston", (0.0, ty + 0.08, z_mid), (0.0, ty + 0.03, tz + 0.16),
                                     0.030, exterior, mats["chrome"], vertices=10))
    t_leg.append(box("GearTailCrown", (0.0, ty + 0.02, tz + 0.16), (0.19, 0.068, 0.040),
                     exterior, mats["metal_strut"]))
    for fx in (-0.09, 0.09):
        t_leg.append(cylinder_between(f"GearTailFork_{fx:+.2f}", (fx, ty + 0.02, tz + 0.16),
                                      (fx, ty, tz), 0.018, exterior, mats["metal_strut"], vertices=8))
    t_leg.append(cylinder_between("GearTailBrace", (0.0, ty + 0.56, tail_top + 0.05),
                                  (0.0, ty + 0.10, z_mid + 0.03), 0.022, exterior, mats["metal_strut"], vertices=8))
    t_hub.append(cylinder("GearTailAxle", (0.0, ty, tz), 0.024, 0.21,
                          exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=10))
    t_hub.append(cylinder("GearTailHubCore", (0.0, ty, tz), TAIL_WHEEL_R * 0.48, 0.138,
                          exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=18))
    # Keep local mesh center at tz_legacy for ProfileJu88.thirdWheel spin parity while shifting
    # node location in world Z so unloaded tailwheel bottom touches exact -0.495 m!
    t_wheel = contoured_tyre("GearTailWheel", (0.0, ty, tz_legacy), TAIL_WHEEL_R, 0.13,
                             exterior, mats["tyre"], radial_seg=36, diamond_tread=False)
    t_wheel.location = Vector((0.0, 0.0, tz - tz_legacy))

    parent_keep(maybe_join("GearTailLeg", t_leg, exterior), tail_pivot)
    parent_keep(maybe_join("GearTailChrome", t_chrome, exterior), tail_pivot)
    parent_keep(maybe_join("GearTailHub", t_hub, exterior), tail_pivot)
    parent_keep(t_wheel, tail_pivot)


# ---------------------------------------------------------------------------
# Underwing Trellis Dive Brakes, External ETC 500 Bomb Racks & Airframe Details
# ---------------------------------------------------------------------------


def build_details(exterior, mats):
    """Build iconic Ju 88 A-4 underwing trellis dive brakes, 4x external ETC 500
    underwing bomb racks, dorsal radio mast, PeilG IV DF loop, HF aerial wire,
    ventral whip antenna, chrome pitot boom, and wingtip/tail navigation lights.
    """
    # 1. Iconic Junkers Slatted Trellis Dive Brakes (under outer wings outboard of nacelles)
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x0 = side * 3.88
        x1 = side * 5.22
        t0, t1 = x0 / SPAN_HALF, x1 / SPAN_HALF
        p0 = wing_point(t0, 0.20, False)
        p1 = wing_point(t1, 0.20, False)
        roll_w = -math.copysign(WING_DIHEDRAL, side)

        # Tubular main torsion shaft mounted on 4 streamlined brackets under lower wing skin
        sh0 = (p0[0], p0[1], p0[2] - 0.085)
        sh1 = (p1[0], p1[1], p1[2] - 0.085)
        cylinder_between(f"DiveBrakeShaft{suffix}", sh0, sh1, 0.022, exterior, mats["metal_strut"], vertices=10)
        for f_st in (0.05, 0.35, 0.65, 0.95):
            px = p0[0] + (p1[0] - p0[0]) * f_st
            py = p0[1] + (p1[1] - p0[1]) * f_st
            pz = p0[2] + (p1[2] - p0[2]) * f_st
            cylinder_between(
                f"DiveBrakeBracket{suffix}_{f_st:.2f}",
                (px, py + 0.02, pz + 0.02), (px, py, pz - 0.085),
                0.016, exterior, mats["metal_strut"], vertices=8,
            )
            # Cross-rib connecting the 5 parallel trellis slats
            rib = box(f"DiveBrakeRib{suffix}_{f_st:.2f}", (px, py - 0.08, pz - 0.095),
                      (0.020, 0.34, 0.024), exterior, mats["metal_strut"])
            rib.rotation_euler = (0.0, roll_w, 0.0)

        # 5 parallel Venetian-blind trellis slats (stowed flush under the leading-edge spar!)
        span_len = abs(x1 - x0)
        xm = 0.5 * (p0[0] + p1[0])
        ym = 0.5 * (p0[1] + p1[1])
        zm = 0.5 * (p0[2] + p1[2])
        for si, dy_s in enumerate((0.08, 0.00, -0.08, -0.16, -0.24)):
            slat = box(f"DiveBrakeSlat{suffix}_{si}", (xm, ym + dy_s, zm - 0.102),
                       (span_len, 0.036, 0.018), exterior, mats["dark_ext"])
            slat.rotation_euler = (0.0, roll_w, 0.0)

    # 2. 4x External ETC 500 / PVC 1006 Underwing Bomb Racks (2 inboard of each nacelle!)
    # Streamlined aerodynamic pylon fairing + sway braces + shackle hooks beneath flat center section
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        for ri, rx_abs in enumerate((1.38, 1.94)):
            rx = side * rx_abs
            t_r = rx / SPAN_HALF
            p_f = wing_point(t_r, 0.18, False)
            p_a = wing_point(t_r, 0.54, False)
            ym_r = 0.5 * (p_f[1] + p_a[1])
            zm_r = min(p_f[2], p_a[2])
            # Streamlined pylon body
            rack_rings = [
                ellipse_y(rx, p_f[1] + 0.04, zm_r - 0.04, 0.018, 0.036, 12),
                ellipse_y(rx, p_f[1] - 0.14, zm_r - 0.09, 0.068, 0.095, 12),
                ellipse_y(rx, p_a[1] + 0.18, zm_r - 0.09, 0.064, 0.092, 12),
                ellipse_y(rx, p_a[1] - 0.06, zm_r - 0.04, 0.018, 0.034, 12),
            ]
            loft(f"EtcRackBody{suffix}{ri}", rack_rings, exterior, mats["metal_strut"],
                 cap_start=True, cap_end=True, split_angle_deg=44.0)
            # Sway-brace arms & central bomb shackle hook
            for by in (ym_r + 0.26, ym_r - 0.24):
                for bs in (-1.0, 1.0):
                    cylinder_between(
                        f"EtcSway{suffix}{ri}_{by:+.2f}_{bs:+.0f}",
                        (rx, by, zm_r - 0.14), (rx + bs * 0.11, by, zm_r - 0.195),
                        0.011, exterior, mats["metal_hub"], vertices=6,
                    )
            box(f"EtcShackle{suffix}{ri}", (rx, ym_r, zm_r - 0.195), (0.042, 0.18, 0.036),
                exterior, mats["dark_ext"])

    # 3. Dorsal Radio Mast (seated flush on lowered KanzelAftBow s = 2.84 behind pilot cockpit!),
    #    low-profile PeilG IV DF Loop, HF Aerial Wire & Ventral FuG 10 Whip Mast
    my = _y(2.84)
    mz0 = 1.830
    mz1 = mz0 + 0.48
    # Slim dark matte airfoil-section dorsal mast (never floats ahead of canopy)
    mast_rings = [
        [(0.010 * math.cos(a), my + 0.028 * math.sin(a), mz0) for a in (math.tau * i / 12 for i in range(12))],
        [(0.008 * math.cos(a), my - 0.006 + 0.022 * math.sin(a), mz0 + 0.24) for a in (math.tau * i / 12 for i in range(12))],
        [(0.005 * math.cos(a), my - 0.012 + 0.012 * math.sin(a), mz1) for a in (math.tau * i / 12 for i in range(12))],
    ]
    mast_obj = loft("DorsalRadioMast", mast_rings, exterior, mats["dark_ext"], cap_start=True, cap_end=True)
    mast_obj["ju88_hardware_mast"] = 1

    # Low-profile PeilG IV Direction-Finder loop ring inside flush dorsal spine blister (s = 5.45)
    df_y = _y(5.45)
    df_z = float(FUSELAGE_TOP(df_y)) + 0.015
    df_pts = [
        (0.0, df_y + 0.110 * math.cos(a), df_z + 0.065 * math.sin(a))
        for a in (math.tau * i / 24 for i in range(25))
    ]
    clean_tube("PeilGDfLoop", df_pts, 0.012, exterior, mats["metal_hub"], sides=8)
    cylinder("PeilGDfBase", (0.0, df_y, df_z - 0.035), 0.068, 0.045,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=14)
    # Sleek low-profile PeilG IV Perspex teardrop dome over DF loop
    dome_rings = [
        arch_points(df_y + dy_d, rx_d, df_z + rz_d, df_z - 0.035, 12)
        for dy_d, rx_d, rz_d in (
            (0.22, 0.02, -0.01),
            (0.14, 0.088, 0.072),
            (0.02, 0.105, 0.090),
            (-0.14, 0.088, 0.072),
            (-0.26, 0.042, 0.028),
            (-0.34, 0.012, -0.01),
        )
    ]
    loft("PeilGDfDome", dome_rings, exterior, mats["glass"], cap_start=True, cap_end=True, split_angle_deg=50.0)

    # Fine taut HF aerial wire from dorsal mast tip to vertical fin leading-edge insulator (ExteriorHardware)
    p_fin_ant = (0.0, _y(12.82), 2.82)
    p_mast_tip = (0.0, my - 0.016, mz1 - 0.02)
    wire_main = cylinder_between("HfAerialWire", p_mast_tip, p_fin_ant, 0.0045, exterior, mats["dark_ext"], vertices=6)
    wire_main["ju88_hardware"] = 1
    # Exact lead-in feeder wire interpolated directly onto the main HF wire!
    t_w = 0.27
    p_mid_wire = (
        p_mast_tip[0] + (p_fin_ant[0] - p_mast_tip[0]) * t_w,
        p_mast_tip[1] + (p_fin_ant[1] - p_mast_tip[1]) * t_w,
        p_mast_tip[2] + (p_fin_ant[2] - p_mast_tip[2]) * t_w,
    )
    wire_feed = cylinder_between("HfFeederWire", p_mid_wire, (0.0, p_mid_wire[1], float(FUSELAGE_TOP(p_mid_wire[1]))),
                                 0.0038, exterior, mats["dark_ext"], vertices=6)
    wire_feed["ju88_hardware"] = 1

    # Ventral FuG 10 trailing-wire / whip mast under mid-fuselage (s = 6.75, exact drawing belly + tip!)
    vy = _y(6.75)
    whip_obj = cylinder_between("VentralWhipMast", (0.0, vy, 0.20), (0.0, vy - 0.02, -0.24),
                                0.014, exterior, mats["metal_strut"], vertices=8)
    whip_obj["ju88_hardware_strut"] = 1

    # 4. Chrome Pitot Boom on Port Outer Wing Leading Edge
    px = -8.60
    _, _, le_p, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("PitotBase", (px, le_p - 0.06, pz - 0.02), (px, le_p + 0.16, pz - 0.02),
                     0.015, exterior, mats["metal_strut"], vertices=10)
    cylinder_between("PitotTube", (px, le_p + 0.16, pz - 0.02), (px, le_p + 0.72, pz - 0.02),
                     0.008, exterior, mats["chrome"], vertices=10)

    # 5. Wingtip Navigation Lights (Port Red, Starboard Green) & Tail White Navigation Light
    for side, lens_mat, lbl in ((-1.0, mats["port_lens"], "Port"), (1.0, mats["starboard_lens"], "Stbd")):
        tx_n = side * (SPAN_HALF - 0.04)
        _, _, le_n, zn = wing_planform(tx_n / SPAN_HALF)
        cylinder(f"NavBezel{lbl}", (tx_n, le_n - 0.10, zn), 0.032, 0.070,
                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=10)
        box(f"NavLens{lbl}", (tx_n + side * 0.014, le_n - 0.08, zn), (0.034, 0.095, 0.046),
            exterior, lens_mat)
    # Tail white navigation light on aft rudder tip
    box("NavLensTail", (0.0, _y(14.34), 1.48), (0.036, 0.052, 0.048), exterior, mats["tail_lens"])


# ---------------------------------------------------------------------------
# 4K World-Space Geometry Buffers Bake for build_ju88_skin.py
# ---------------------------------------------------------------------------


def bake_geometry_buffers(painted: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world position (`pos.npy`), world normal (`nrm.npy`) &
    `part_tag` (`tag.npy`) across all painted airframe meshes via Cycles EMIT.
    """
    import numpy as np

    os.makedirs(out_dir, exist_ok=True)
    copies = []
    for obj in painted:
        copy = obj.copy()
        copy.data = obj.data.copy()
        bpy.context.scene.collection.objects.link(copy)

        # Keep ONLY faces assigned to the `airframe` material so glass/dark faces
        # on ExteriorStatic never overwrite airframe UV islands!
        airframe_slots = {
            i for i, slot in enumerate(copy.material_slots)
            if slot.material and slot.material.name == "airframe"
        }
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
        print(f"[ju88] baked {out_npy} ({arr.shape})")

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
# Materials, Cockpit-Safe Consolidation & Main Entrypoint
# ---------------------------------------------------------------------------


def create_materials(texture_dir: Path, fast: bool) -> dict[str, bpy.types.Material]:
    paint_path = str(texture_dir / "ju88_paint_albedo.png")
    normal_path = str(texture_dir / "ju88_camo_normal.png")
    orm_path = str(texture_dir / "ju88_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.28, 0.32, 0.24, 1.0]),
            (normal_path, [0.5, 0.5, 1.0, 1.0]),
            (orm_path, [1.0, 0.66, 0.04, 1.0]),
        ):
            if not os.path.exists(path):
                img = bpy.data.images.new(os.path.basename(path), 8, 8)
                img.pixels = rgba * 64
                img.filepath_raw = path
                img.file_format = "PNG"
                img.save()

    skin_mat = (
        material("airframe", (0.28, 0.32, 0.24), roughness=0.66, metallic=0.04)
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
        # EXACT material names expected on ExteriorStatic by AircraftVisual.cs & ju88-a4_cockpit.glb!
        # (`dark` is used exclusively for Kanzel greenhouse framing so AircraftVisual.cs cuts it cleanly!)
        "airframe": skin_mat,
        "glass": material("glass", (0.22, 0.32, 0.36), roughness=0.06, metallic=0.08, alpha=0.30, double_sided=True),
        "dark": material("dark", (0.044, 0.052, 0.044), roughness=0.56, metallic=0.20),
        # Showcase hardware, engines, armament, propellers, gear, crew & lighting materials
        "glass_clear": material("optical_glass", (0.36, 0.50, 0.54), roughness=0.05, metallic=0.08, alpha=0.24, double_sided=True),
        "dark_ext": material("dark_ext", (0.022, 0.024, 0.024), roughness=0.78, metallic=0.14),
        "spinner": material("spinner", (0.036, 0.046, 0.032), roughness=0.46, metallic=0.18),
        "spinner_white": material("spinner_white", (0.84, 0.84, 0.78), roughness=0.54, metallic=0.04),
        "prop_blade": material("prop_blade", (0.024, 0.030, 0.024), roughness=0.42, metallic=0.18),
        "metal_strut": material("metal_strut", (0.28, 0.30, 0.32), roughness=0.42, metallic=0.68),
        "metal_hub": material("metal_hub", (0.58, 0.60, 0.63), roughness=0.25, metallic=0.86),
        "chrome": material("chrome", (0.84, 0.86, 0.88), roughness=0.10, metallic=0.96),
        "radiator_core": material("radiator_core", (0.046, 0.050, 0.052), roughness=0.72, metallic=0.58),
        "hot_steel": material("hot_steel", (0.11, 0.088, 0.074), roughness=0.46, metallic=0.80),
        "exhaust": material("exhaust", (0.050, 0.038, 0.032), roughness=0.58, metallic=0.58),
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
    """Join `ExteriorSkin` (airframe), separated hero `ExteriorGlass`/`ExteriorFrame`,
    and permanent `ExteriorAftGlass`/`ExteriorAftFrame`, plus single-material hardware groups.
    """
    objects = collection_objects(exterior)
    protected = {
        part
        for obj in objects
        if obj.name.startswith((
            "Propeller", "Gear", "FlapL", "FlapR", "Aileron", "Rudder", "Elevator",
            "CanopyFrameLegacy", "ExteriorTurretYaw", "ExteriorTurretPitch", "ExteriorHideCap",
        ))
        for part in descendants(obj)
    }

    def _collect_join(name: str, pred, sort_fuselage: bool = False):
        parts = [
            obj for obj in collection_objects(exterior)
            if obj.type == "MESH" and obj not in protected and pred(obj)
        ]
        if not parts:
            return
        if sort_fuselage:
            parts.sort(key=lambda o: (0 if o.name == "Fuselage" else 1, o.name))
        joined = parts[0] if len(parts) == 1 else join_meshes(name, parts, exterior)
        joined.name = name
        protected.add(joined)
        bpy.ops.object.select_all(action="DESELECT")
        joined.select_set(True)
        bpy.context.view_layer.objects.active = joined
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    _collect_join("ExteriorSkin", lambda o: len(o.material_slots) == 1 and o.material_slots[0].material == mats["airframe"], sort_fuselage=True)
    _collect_join("ExteriorGlass", lambda o: o.get("ju88_hero_glass") == 1)
    _collect_join("ExteriorFrame", lambda o: o.get("ju88_hero_frame") == 1)
    _collect_join("ExteriorAftGlass", lambda o: len(o.material_slots) == 1 and o.material_slots[0].material == mats["glass"])
    _collect_join("ExteriorAftFrame", lambda o: len(o.material_slots) == 1 and o.material_slots[0].material == mats["dark"])
    _collect_join("ExteriorHardware", lambda o: o.get("ju88_hardware") == 1)
    _collect_join("ExteriorHardwareMast", lambda o: o.get("ju88_hardware_mast") == 1)
    _collect_join("ExteriorHardwareStrut", lambda o: o.get("ju88_hardware_strut") == 1)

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
        joined = None
        if len(parts) == 1:
            parts[0].name = group_name
            joined = parts[0]
        elif len(parts) > 1:
            joined = join_meshes(group_name, parts, exterior)
        if joined is not None:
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
    model_dir = root / "game/assets/aircraft" / ID / "model"
    textures = model_dir / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    source_dir = root / "art/aircraft" / ID
    source_dir.mkdir(parents=True, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    fast = bool(os.environ.get("AIRCRAFT_FAST"))
    mats = create_materials(textures, fast)

    build_fuselage_and_kanzel(exterior, mats)
    build_wing_and_controls(exterior, mats)
    build_tail(exterior, mats)
    build_nacelles_and_props(exterior, mats)
    build_gear(exterior, mats)
    build_details(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(3.4), 0.9), exterior)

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

        ao_path = str(textures / "ju88_camo_ao.png")
        reuse_skin = (
            os.getenv("REUSE_EXISTING_SKIN") == "1"
            and all((textures / fn).is_file() for fn in (
                "ju88_paint_albedo.png", "ju88_camo_normal.png", "ju88_camo_orm.png", "ju88_camo_ao.png"
            ))
        )
        if not reuse_skin:
            cache_dir = os.path.expanduser("~/.cache/iron-skies/ju88-a4-exterior-pbr/skin_bake")
            os.makedirs(cache_dir, exist_ok=True)

            bake_atlas_ao(painted, ao_path, size=2048)
            shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
            bake_geometry_buffers(painted, cache_dir, size=4096)

            subprocess.run(
                [
                    "python3",
                    str(Path(__file__).resolve().parent / "build_ju88_skin.py"),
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

    # Split ONLY the aft Bola ventral gondola shell strictly BELOW the sealed fuselage belly
    # (y in [-1.06, -0.05], z <= 0.172, |x| <= 0.36) AFTER atlas_unwrap so 4K UVs stay 100%
    # bit-identical and the real fuselage belly skin at z = +0.185 stays 100% watertight overhead
    # while ExteriorHideCap_ventral cleanly exposes the interior Bola bathtub & twin MG 81Z!
    ext_skin_obj = bpy.data.objects.get("ExteriorSkin")
    vent_cap_ref = bpy.data.objects.get("ExteriorHideCap_ventral")
    if ext_skin_obj is not None and vent_cap_ref is not None:
        def _is_bola_ventral_face(c: Vector) -> bool:
            return (-1.06 <= c.y <= -0.05) and (c.z <= 0.172) and (abs(c.x) <= 0.36)

        dup = ext_skin_obj.copy()
        dup.data = ext_skin_obj.data.copy()
        dup.name = "ExtBolaVentralShell"
        dup.data.name = "ExtBolaVentralShell"
        exterior.objects.link(dup)

        bm_keep = bmesh.new()
        bm_keep.from_mesh(dup.data)
        drop_dup = [f for f in bm_keep.faces if not _is_bola_ventral_face(f.calc_center_median())]
        if drop_dup:
            bmesh.ops.delete(bm_keep, geom=drop_dup, context="FACES")
        if len(bm_keep.faces) > 0:
            bm_keep.to_mesh(dup.data)
            bm_keep.free()
            dup.data.update()
            parent_keep(dup, vent_cap_ref)

            bm_src = bmesh.new()
            bm_src.from_mesh(ext_skin_obj.data)
            drop_src = [f for f in bm_src.faces if _is_bola_ventral_face(f.calc_center_median())]
            if drop_src:
                bmesh.ops.delete(bm_src, geom=drop_src, context="FACES")
                bm_src.to_mesh(ext_skin_obj.data)
                ext_skin_obj.data.update()
            bm_src.free()
        else:
            bm_keep.free()
            bpy.data.objects.remove(dup, do_unlink=True)

    hang_parts(ID)
    objects = collection_objects(exterior)

    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Junkers Ju 88 A-4"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = (
        "Ju 88 A-4 Schnellbomber (I./KG 54 B3+AH, June 1944, Jumo 211J-1, Kanzel, Bola, Protected ADR-0015)"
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
