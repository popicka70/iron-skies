"""Build the North American B-25J-25-NC Mitchell / RAF Mitchell Mk III (4K PBR showcase exterior, Protected ADR-0015).

Shape sources: `art/aircraft/b25j/profiles.json`, traced from the CC0 Wikimedia Commons
B-25J three-view (MLWatts, 2012) committed in `docs/art/reference/b25j/`, cross-checked
against public-domain USAAF AN 01-60GE-1 (25 December 1944).
Airframe identity: RAF Mitchell Mk III (North American B-25J-25-NC), serial HD358,
codes NO-J, No. 320 (Netherlands) Squadron RAF, 2nd TAF, B.58 Melsbroek, Belgium,
February 1945. 100% original geometry & procedural 4K PBR textures via `build_b25j_skin.py`.

CRITICAL HERO-COCKPIT COMPATIBILITY CONTRACT:
    `b25j_cockpit.glb` is geometry-fitted to `ExteriorStatic` (`canopy_objects`,
    `hull_objects`, `intrusion_objects`), and `AircraftVisual.cs` cuts away the
    stepped cockpit greenhouse (`glass`, `frame`, `dark`, `airframe` above
    `B25jCockpitSillY`) directly on `ExteriorStatic` when switching to cockpit view.
    Therefore `ExteriorStatic` preserves the exact 28-segment fuselage rings in the
    cockpit zone (`Y in [2.128..3.513]`, 8 exact arch stations), the exact `Windscreen`,
    `CanopyGlass`, and cockpit frames (`frame`). Exterior-only flight-deck interior &
    seated crew are placed under `CanopyFrameLegacy`, which `AircraftVisual.cs`
    automatically hides whenever the 3D hero cockpit is active.

Blender frame: +Y nose, +Z up, +X starboard, metres, origin at sim CoG.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b25j.py

Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b25j.py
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
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from aircraft_blueprint import Blueprint, Curve, Planform, egg_section, span_stations  # noqa: E402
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
    tube_from_points,
)
from aircraft_paint import atlas_unwrap, bake_atlas_ao, textured_objects  # noqa: E402
from exterior_hide_cap import hang_parts  # noqa: E402

# ---------------------------------------------------------------------------
# Dimensions (metres, Blender frame: +Y nose, +Z up, origin at the sim CoG)
# ---------------------------------------------------------------------------

ID = "b25j"
SPAN = 20.60
SPAN_HALF = SPAN / 2.0
LENGTH = 16.13

COG_S = 5.71
SPINNER_TIP_Y = COG_S
THRUST_Z = 0.0
BP = Blueprint("b25j", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)
SIDE_DZ = BP.dz


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a side-view profile height (relative to the view centre)."""
    return rel + SIDE_DZ


# Stations (metres aft of the reference datum s=0 at Y=+5.71; extended glass nose starts at s=-0.25 / Y=+5.96)
NOSE_TIP_S = -0.25
NOSE_GLASS_S = 2.00
WINDSCREEN_S = (2.10, 2.55)
CANOPY_REAR_S = 3.70
DORSAL_TURRET_S = 4.75
ASTRODOME_S = 6.05
WAIST_GUN_PORT_S = 8.20
WAIST_GUN_STBD_S = 8.60
FIN_LE_S = 13.73
RUDDER_HINGE_S = 15.28
TAIL_TURRET_S = 15.56
FUSELAGE_END_S = 15.90

# Exact fuselage curves: 1.49 m max width, extended B-25J glass nose (+0.25 m forward to Y=+5.96 m),
# locked cockpit zone s in [2.00..3.70] (preserving b25j_cockpit.glb fit 100%), and full-height
# rear fuselage spine carrying the raised Bell M-7 upper tail gunner's compartment!
FUSELAGE_TOP = BP.top_curve(
    windows=[
        (_y(-0.30), _y(3.75)),
        (_y(4.25), _y(5.25)),
        (_y(5.85), _y(6.30)),
        (_y(8.80), _y(FUSELAGE_END_S + 0.4)),
    ],
    anchors=[
        (_y(-0.25), _z(-0.56)), (_y(-0.20), _z(-0.32)),
        (_y(-0.08), _z(-0.14)), (_y(0.15), _z(-0.035)),
        (_y(0.48), _z(0.055)), (_y(0.88), _z(0.205)),
        (_y(1.30), _z(0.255)), (_y(1.65), _z(0.282)),
        (_y(2.00), _z(0.245)),
        (_y(2.20), _z(0.265)), (_y(2.50), _z(0.655)),
        (_y(3.00), _z(0.655)), (_y(3.65), _z(0.655)),
        (_y(4.00), _z(0.655)),
        (_y(4.25), _z(0.655)), (_y(5.25), _z(0.665)),
        (_y(5.55), _z(0.585)), (_y(5.85), _z(0.565)),
        (_y(6.30), _z(0.535)), (_y(8.0), _z(0.625)),
        (_y(9.20), _z(0.575)), (_y(10.00), _z(0.535)), (_y(11.20), _z(0.455)),
        (_y(12.60), _z(0.345)), (_y(13.50), _z(0.270)),
        (_y(14.20), _z(0.240)),
        (_y(14.90), _z(0.210)), (_y(15.52), _z(0.175)),
        (_y(15.72), _z(0.115)), (_y(15.84), _z(0.015)),
        (_y(FUSELAGE_END_S), _z(-0.090)),
    ],
    radius=2,
)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[
        (_y(-0.30), _y(2.65)),
        (_y(2.65), _y(3.70)),
        (_y(3.70), _y(13.00)),
        (_y(13.00), _y(FUSELAGE_END_S + 0.4)),
    ],
    anchors=[
        (_y(-0.25), _z(-0.58)), (_y(-0.20), _z(-0.95)),
        (_y(-0.06), _z(-1.26)), (_y(0.15), _z(-1.38)),
        (_y(0.55), _z(-1.43)), (_y(1.25), _z(-1.49)),
        (_y(2.00), _z(-1.55)), (_y(2.65), _z(-1.59)),
        (_y(3.70), _z(-1.62)), (_y(6.0), _z(-1.625)),
        (_y(8.2), _z(-1.59)), (_y(10.0), _z(-1.485)),
        (_y(11.5), _z(-1.33)), (_y(12.8), _z(-1.14)),
        (_y(13.80), _z(-0.96)), (_y(14.40), _z(-0.84)),
        (_y(15.20), _z(-0.64)), (_y(15.56), _z(-0.54)),
        (_y(15.78), _z(-0.42)), (_y(FUSELAGE_END_S), _z(-0.26)),
    ],
    radius=2,
)
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(-0.30), _y(8.80)), (_y(12.80), _y(FUSELAGE_END_S + 0.2))],
    anchors=[
        (_y(-0.25), 0.06), (_y(-0.18), 0.32), (_y(0.05), 0.50),
        (_y(0.50), 0.59), (_y(1.10), 0.655), (_y(1.60), 0.695),
        (_y(2.00), 0.715), (_y(3.00), 0.735),
        (_y(4.00), 0.745), (_y(4.20), 0.745), (_y(8.80), 0.735),
        (_y(9.50), 0.765), (_y(10.50), 0.725), (_y(11.50), 0.655),
        (_y(12.50), 0.575), (_y(13.00), 0.53), (_y(14.20), 0.45),
        (_y(15.05), 0.39), (_y(15.56), 0.345), (_y(15.74), 0.27),
        (_y(15.84), 0.17), (_y(FUSELAGE_END_S), 0.05),
    ],
    radius=2,
)
CANOPY_TOP = Curve([
    (_y(2.10), _z(0.265)), (_y(2.45), _z(0.670)), (_y(2.85), _z(0.675)),
    (_y(3.30), _z(0.675)), (_y(3.65), _z(0.665)), (_y(3.85), _z(0.655)),
])

# Must stay 28 to match exact ExteriorStatic fuselage ring meridians in b25j_cockpit.glb & AircraftVisual.cs!
FUSELAGE_SEGMENTS = 28

# Exact factory North American B-25J trapezoidal gull-wing planform (610 sq ft = 56.7 m2,
# root chord 12 ft 10-5/8 in = 3.91 m, straight LE & TE with TE extended +0.20 m aft vs
# compressed card, and C1 cosine-clustered elliptical wingtip from X = 9.50..10.30 m).
WING_ROOT_X = 0.00


def _build_wing_stations_s() -> list[tuple[float, float, float]]:
    # Straight inboard/outboard trapezoid x in [0.00..9.50]:
    #   le(x) = 4.703 + 0.0715 * x  (4.703 -> 5.382)
    #   te(x) = 8.545 - 0.1400 * x  (8.545 -> 7.215)
    # Gross chord: 3.842 m at centerline, 1.833 m at x = 9.50 m -> gross area 56.7 m2 (exact published 610 sq ft!).
    pts: list[tuple[float, float, float]] = [
        (x, 4.703 + 0.0715 * x, 8.545 - 0.1400 * x)
        for x in (0.00, 0.85, 1.50, 2.00, 2.85, 3.70, 4.50, 5.50, 6.50, 7.50, 8.50, 9.50)
    ]
    # Smooth C1 elliptical wingtip x in (9.50..10.30]:
    x0, x_tip = 9.50, SPAN_HALF
    le0 = 4.703 + 0.0715 * x0
    te0 = 8.545 - 0.1400 * x0
    mid0 = 0.5 * (le0 + te0)
    half0 = 0.5 * (te0 - le0)
    mid_tip = mid0 - 0.05  # subtle B-25J tip sweep
    n_tip = 12
    for i in range(1, n_tip + 1):
        theta = 0.5 * math.pi * (i / n_tip)
        s_th = math.sin(theta)
        c_th = math.cos(theta)
        x = x0 + (x_tip - x0) * s_th
        mid = mid0 + (mid_tip - mid0) * (1.0 - c_th)
        half = max(0.015, half0 * c_th)
        pts.append((x, mid - half, mid + half))
    return pts


WING_STATIONS_S = _build_wing_stations_s()
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S], WING_ROOT_X, SPAN_HALF)
WING_ROOT_Z = -0.10
WING_BREAK_X = 2.85
WING_DIHEDRAL = math.radians(4.5)
WING_ROOT_THICKNESS = 0.15
WING_TIP_THICKNESS = 0.10
WING_CAMBER = 0.02

# Cleanly smoothed horizontal tailplane meeting twin oval endplate fins at |X| = 3.30 m
TAIL_ROOT_X = 0.40
TAIL_SPAN_HALF = 3.40
_TAIL_STATIONS_S = [
    (0.40, 13.345, 15.550),
    (0.60, 13.388, 15.550),
    (1.00, 13.470, 15.550),
    (1.50, 13.587, 15.550),
    (2.00, 13.702, 15.550),
    (2.50, 13.820, 15.550),
    (2.90, 13.910, 15.535),
    (3.20, 13.970, 15.510),
    (3.30, 13.990, 15.280),
    (3.40, 14.010, 15.240),
]
TAIL = Planform([(x, _y(le), _y(te)) for x, le, te in _TAIL_STATIONS_S], TAIL_ROOT_X, TAIL_SPAN_HALF)
TAIL_Z = 0.81
TAIL_DIHEDRAL = 0.0
TAIL_THICKNESS = 0.09

# Twin 14-cylinder Wright R-2600-29 Twin Cyclone radials & Hamilton Standard 3-blade props
NACELLE_X = 2.85
NACELLE_Z = 0.12
NACELLE_FRONT_S = 3.73
NACELLE_REAR_S = 9.19
NACELLE_RADIUS = 0.675
SPINNER_TIP_S = 3.55
PROP_S = 3.72
PROP_RADIUS = 3.84 / 2.0  # 1.92 m (12 ft 7 in Hamilton Standard Hydromatic)

# Tricycle undercarriage (exact ground contact Z = -2.21 m)
MAIN_WHEEL_S = 6.22
MAIN_WHEEL_RADIUS = 0.60
NOSE_WHEEL_S = 1.48
NOSE_WHEEL_RADIUS = 0.36
GROUND_Z = -2.21
MAIN_LEG_X = NACELLE_X
MAIN_AXLE_Z = GROUND_Z + MAIN_WHEEL_RADIUS  # -1.610 m
NOSE_AXLE_Z = GROUND_Z + NOSE_WHEEL_RADIUS  # -1.850 m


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


def _create_ext_turret(
    station_id: str,
    pivot_bl: tuple[float, float, float],
    rest_az_deg: float,
    rest_el_deg: float,
    collection,
    parent: bpy.types.Object | None = None,
):
    """Create canonical Spec 0095 exterior nodes:
    ExteriorHideCap_<id> -> ExteriorTurretYaw_<id> -> ExteriorTurretPitch_<id>.
    """
    cap = empty(f"ExteriorHideCap_{station_id}", pivot_bl, collection)
    if parent is not None:
        parent_keep(cap, parent)
    yaw = empty(f"ExteriorTurretYaw_{station_id}", (0.0, 0.0, 0.0), collection)
    yaw.rotation_euler = (0.0, 0.0, -math.radians(rest_az_deg))
    yaw.parent = cap
    pitch = empty(f"ExteriorTurretPitch_{station_id}", (0.0, 0.0, 0.0), collection)
    pitch.rotation_euler = (math.radians(rest_el_deg), 0.0, 0.0)
    pitch.parent = yaw
    bpy.context.view_layer.update()
    return cap, yaw, pitch


def _attach_grouped_local(
    prefix: str,
    parts: list[bpy.types.Object],
    parent: bpy.types.Object,
    collection,
) -> list[bpy.types.Object]:
    """Join parts by single material and bake them into `parent`'s local frame."""
    by_mat: dict[str, list[bpy.types.Object]] = {}
    for obj in parts:
        if obj.type != "MESH":
            continue
        mname = obj.material_slots[0].material.name if obj.material_slots and obj.material_slots[0].material else "mat"
        by_mat.setdefault(mname, []).append(obj)
    bpy.context.view_layer.update()
    inv = parent.matrix_world.inverted()
    created: list[bpy.types.Object] = []
    for mname, group in by_mat.items():
        obj = maybe_join(f"{prefix}_{mname}", group, collection)
        obj.data.transform(inv @ obj.matrix_world)
        obj.matrix_world = parent.matrix_world.copy()
        obj.parent = parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.location = (0.0, 0.0, 0.0)
        obj.rotation_euler = (0.0, 0.0, 0.0)
        obj.scale = (1.0, 1.0, 1.0)
        created.append(obj)
    return created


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
        2 = Engine Nacelles, Cowlings & Scoops
        3 = Tailplane
        4 = Twin Vertical Fins
        5 = Control Surfaces (Flaps, Ailerons, Elevators, Twin Rudders)
        6 = Wing-Root Fairings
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


def ellipse_y(x: float, yy: float, zc: float, rx: float, rz: float, n: int = 24):
    return [
        (x + rx * math.cos(a), yy, zc + rz * math.sin(a))
        for a in (math.tau * i / n for i in range(n))
    ]


def contoured_tyre(
    name: str,
    center,
    radius: float,
    width: float,
    collection,
    mat,
    radial_seg: int = 28,
    diamond_tread: bool = True,
):
    """Heavy contoured aircraft tyre loft with exact outer radius for ground contact."""
    cx, cy, cz = center
    hw = width * 0.5
    r_rim = radius * 0.44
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


def stations(s0: float, s1: float, step: float) -> list[float]:
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


def fuselage_station_at(y: float):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.52 * (top - bottom)
    return width, top, bottom, mid


def section_ring(y: float, scale: float = 1.0, count: int = FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(
        y,
        width * scale,
        mid + (top - mid) * scale,
        mid - (mid - bottom) * scale,
        count=count,
        breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
        n_upper=2.35,
        n_lower=2.25,
    )


def upper_surface_z(y: float, x: float, offset: float = 0.0) -> float:
    width, top, bottom, mid = fuselage_station_at(y)
    c = min(1.0, abs(x) / max(width, 1e-6))
    return mid + (top - mid) * (max(0.0, 1.0 - c ** 2.35) ** (1.0 / 2.35)) + offset


def fuselage_side_x(y: float, z: float, side: float, offset: float = 0.008) -> float:
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = 2.35, max(1e-6, z_top - mid)
    else:
        n, radius = 2.25, max(1e-6, mid - z_bottom)
    t = min(0.99, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t ** n) ** (1.0 / n))
    return side * (x + offset)


def fuselage_surface_point(y: float, angle: float, offset: float = 0.0):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.35 if sn >= 0.0 else 2.25
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = (width + offset) * math.copysign(abs(c) ** power, c)
    z = mid + (radius + offset) * math.copysign(abs(sn) ** power, sn)
    return (x, y, z)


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
        if (Vector(p) - Vector(clean[-1])).length > 0.012:
            clean.append(p)
    if len(clean) >= 3:
        return mesh_object(name, clean, [tuple(range(len(clean)))], collection, mat, smooth=False)
    return None


def curved_patch(name: str, point, exterior, mats, pane: str = "window", div: int = 3, frame_r: float = 0.011):
    verts = [point(i / div, j / div) for i in range(div + 1) for j in range(div + 1)]
    faces = [
        (a, a + 1, a + div + 2, a + div + 1)
        for i in range(div)
        for j in range(div)
        for a in [i * (div + 1) + j]
    ]
    mesh_object(name, verts, faces, exterior, mats[pane], split_angle_deg=45.0)
    if frame_r > 0.0:
        for idx, edge in enumerate((verts[: div + 1], verts[-div - 1 :], verts[:: div + 1], verts[div :: div + 1])):
            clean_tube(f"{name}Frame{idx}", edge, frame_r, exterior, mats["frame_ext"], sides=6)


def build_m2_gun(prefix: str, p0: tuple[float, float, float], p1: tuple[float, float, float], exterior, mats):
    """Detailed .50-cal M2 Browning machine gun (breech, perforated jacket, heavy barrel)."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    vec = v1 - v0
    length = vec.length
    u = vec.normalized()
    p_breech = v0 - u * min(0.14, length * 0.25)
    p_jkt = v0 + u * (length * 0.45)
    cylinder_between(f"{prefix}Breech", tuple(p_breech), tuple(v0 + u * 0.04),
                     0.032, exterior, mats["gun_metal"], vertices=8)
    cylinder_between(f"{prefix}Jacket", tuple(v0), tuple(p_jkt),
                     0.024, exterior, mats["gun_metal"], vertices=8)
    cylinder_between(f"{prefix}Barrel", tuple(p_jkt - u * 0.02), tuple(v1),
                     0.015, exterior, mats["gun_metal"], vertices=8)


# ---------------------------------------------------------------------------
# Fuselage, Hero-Compatible Cockpit Greenhouse & Exterior Flight Deck
# ---------------------------------------------------------------------------


def _open_grid(name: str, grid: list[list[tuple[float, float, float]]], collection, mat,
               smooth: bool = False, split_angle_deg: float = 45.0):
    """Build an open non-wrapping quad sheet from a rows x cols grid of points."""
    nr = len(grid)
    nc = len(grid[0])
    verts = [pt for row in grid for pt in row]
    faces = [
        (r * nc + c, r * nc + c + 1, (r + 1) * nc + c + 1, (r + 1) * nc + c)
        for r in range(nr - 1)
        for c in range(nc - 1)
    ]
    return mesh_object(name, verts, faces, collection, mat, smooth=smooth, split_angle_deg=split_angle_deg)


def build_fuselage_and_cockpit(exterior, mats):
    """Build fuselage (`ExteriorStatic`), true stepped flat-faceted B-25J V-windscreen
    & full-height sliding-window greenhouse, watertight hull seals, clear B-25J bombardier
    nose with Norden M-9 bombsight & .50 gun, and exterior-only flight deck (`CanopyFrameLegacy`).
    """
    # 1. Fuselage airframe (forward of s = 1.999 is the clear Plexiglas bombardier nose;
    #    aft of s = 15.32 is the glazed Bell M-7 tail turret). Include exact cockpit boundary
    #    stations s=2.25 (Y=3.46) and s=3.65 (Y=2.06), then open the cockpit deck cleanly.
    all_sts = stations(0.02, FUSELAGE_END_S, 0.20)
    body_sts = sorted({round(st, 4) for st in all_sts if 1.99 <= st <= TAIL_TURRET_S} | {2.25, 3.65, TAIL_TURRET_S})
    rings = [section_ring(_y(st)) for st in body_sts]
    fuse = loft("Fuselage", rings, exterior, mats["airframe"],
                cap_start=True, cap_end=True, split_angle_deg=32.0)

    bm = bmesh.new()
    bm.from_mesh(fuse.data)
    drop_faces = [
        f for f in bm.faces
        if 2.065 <= f.calc_center_median().y <= 3.455 and f.calc_center_median().z >= 0.990
    ]
    if drop_faces:
        bmesh.ops.delete(bm, geom=drop_faces, context="FACES")
        bm.to_mesh(fuse.data)
    bm.free()
    set_part_tag(fuse, 0)

    # 2. Stepped 5x7 Flat-Faceted B-25J V-Windscreen & Vertical-Mullion Greenhouse
    # Columns j=0..6: stbd sill (0), stbd roof corner (1), stbd V-post (2), center spine (3),
    #                 port V-post (4), port roof corner (5), port sill (6).
    y_aft = _y(3.65)  # 2.060
    x_aft_sill = abs(fuselage_side_x(y_aft, 0.995, 1.0, offset=0.0))
    canopy_grid = [
        # Row 0: Stepped V-windscreen foot above low nose top (j=0/1 & 5/6 aligned cleanly along flat quarter sill)
        [
            (+0.626, 3.060, 0.995), (+0.548, 3.205, 1.005), (+0.395, 3.330, 1.015),
            (0.000, 3.450, 1.040),
            (-0.395, 3.330, 1.015), (-0.548, 3.205, 1.005), (-0.626, 3.060, 0.995),
        ],
        # Row 1: Upright ~32 deg V-windscreen header bow
        [
            (+0.630, 3.040, 0.995), (+0.575, 3.040, 1.385), (+0.365, 3.120, 1.418),
            (0.000, 3.190, 1.440),
            (-0.365, 3.120, 1.418), (-0.575, 3.040, 1.385), (-0.630, 3.040, 0.995),
        ],
        # Row 2: Forward sliding-window vertical mullion (Y = 2.720)
        [
            (+0.635, 2.720, 0.995), (+0.575, 2.720, 1.385), (+0.335, 2.720, 1.425),
            (0.000, 2.720, 1.445),
            (-0.335, 2.720, 1.425), (-0.575, 2.720, 1.385), (-0.635, 2.720, 0.995),
        ],
        # Row 3: Aft sliding-window / skylight rear mullion (Y = 2.380)
        [
            (+0.640, 2.380, 0.995), (+0.575, 2.380, 1.385), (+0.335, 2.380, 1.425),
            (0.000, 2.380, 1.442),
            (-0.335, 2.380, 1.425), (-0.575, 2.380, 1.385), (-0.640, 2.380, 0.995),
        ],
        # Row 4: Aft greenhouse bulkhead bow meeting dorsal fuselage (Y = 2.060)
        [
            (+x_aft_sill, y_aft, 0.995), (+0.560, y_aft, 1.382), (+0.330, y_aft, 1.418),
            (0.000, y_aft, 1.430),
            (-0.330, y_aft, 1.418), (-0.560, y_aft, 1.382), (-x_aft_sill, y_aft, 0.995),
        ],
    ]

    # Glazing panels (`mats["glass"]`):
    # - Windscreen & quarter panes (Row 0..1, all cols)
    # - Full-height port & starboard side windows (Row 1..4, j=0..1 and j=5..6)
    # - Twin overhead skylight panels (Row 1..3, j=1..2, 2..3, 3..4, 4..5; Row 3..4 is solid painted roof)
    glass_parts = []
    glass_parts.append(_open_grid("Windscreen", canopy_grid[0:2], exterior, mats["glass"], smooth=False))
    glass_parts.append(_open_grid("SideGlassR", [r[0:2] for r in canopy_grid[1:5]], exterior, mats["glass"], smooth=False))
    glass_parts.append(_open_grid("SideGlassL", [r[5:7] for r in canopy_grid[1:5]], exterior, mats["glass"], smooth=False))
    glass_parts.append(_open_grid("OverheadSkylights", [r[1:6] for r in canopy_grid[1:4]], exterior, mats["glass"], smooth=False))
    join_meshes("CanopyGlass", glass_parts, exterior)

    # Solid painted canopy roof spine & aft roof deck (`mats["frame"]` -> cut away in cockpit view!)
    _open_grid("CanopyRoofAftDeck", [r[1:6] for r in canopy_grid[3:5]], exterior, mats["frame"], smooth=False)
    spine_grid = []
    for r in range(1, 4):
        p_c = canopy_grid[r][3]
        p_r = canopy_grid[r][2]
        p_l = canopy_grid[r][4]
        spine_grid.append([
            (p_c[0] + 0.055, p_c[1], p_c[2] - 0.002),
            p_c,
            (p_c[0] - 0.055, p_c[1], p_c[2] - 0.002),
        ])
    _open_grid("CanopyRoofSpineDeck", spine_grid, exterior, mats["frame"], smooth=False)

    # Exterior greenhouse structural mullions, header/aft bows, sill tracks & eaves (`mats["frame"]`)
    # RoofCornerR/L (col 1/5) start at r=1 (top of vertical side-window front post) — NO bogus diagonal r=0..1 leg!
    for col, tag in ((0, "SillR"), (1, "RoofCornerR"), (2, "VPostR"), (3, "Spine"),
                     (4, "VPostL"), (5, "RoofCornerL"), (6, "SillL")):
        r_start = 1 if col in (1, 5) else 0
        r_end = 2 if col in (2, 4) else 5
        pts = [canopy_grid[r][col] for r in range(r_start, r_end)]
        if col == 3:
            pts = [
                (p[0], p[1] + 0.014, p[2] + 0.009) if r < 2 else (p[0], p[1], p[2] + 0.006)
                for r, p in enumerate(pts)
            ]
        rad = 0.012 if col == 3 else (0.015 if col in (2, 4) else 0.013)
        tube_from_points(f"CanopyRail{tag}", pts, rad, exterior, mats["frame"], resolution=0)
    for r_idx, r_name in ((0, "WindscreenFoot"), (1, "WindscreenHeader"),
                          (2, "SideMullionFwd"), (3, "SideMullionAft"), (4, "AftCrownBow")):
        pts = canopy_grid[r_idx] if r_idx in (0, 1, 4) else None
        if pts is not None:
            tube_from_points(f"CanopyBow{r_name}", pts, 0.016, exterior, mats["frame"], resolution=0)
        else:
            # Vertical side window mullions + overhead skylight ribs (NO horizontal bar across windows!)
            tube_from_points(f"{r_name}R", canopy_grid[r_idx][0:2], 0.014, exterior, mats["frame"], resolution=0)
            tube_from_points(f"{r_name}Top", canopy_grid[r_idx][1:6], 0.014, exterior, mats["frame"], resolution=0)
            tube_from_points(f"{r_name}L", canopy_grid[r_idx][5:7], 0.014, exterior, mats["frame"], resolution=0)

    # Watertight hull seals in `mats["airframe"]` (tagged 0 for 4K PBR exterior camo bake!)
    # A. Forward nose cowl bridge from s=2.00 (Y=3.71) back onto Row 0 V-windscreen foot
    y_nose = _y(2.00)
    nose_top_row = []
    nose_low_row = []
    xs_nose = (0.640, 0.560, 0.370, 0.0, -0.370, -0.560, -0.640)
    for xn in xs_nose:
        nx = fuselage_side_x(y_nose, 0.72, 1.0 if xn >= 0 else -1.0, offset=0.0) if abs(xn) > 0.60 else xn
        nose_top_row.append((nx, y_nose, min(upper_surface_z(y_nose, nx, 0.002), 1.015)))
    bridge_mid = [
        tuple((Vector(a) + Vector(b)) * 0.5 + Vector((0.0, 0.0, -0.004)))
        for a, b in zip(nose_top_row, canopy_grid[0])
    ]
    bridge_low_r = [(fuselage_side_x(y, 0.70, 1.0, offset=0.002), y, 0.70) for y in (y_nose, 3.38, 3.08)]
    cowl_bridge = _open_grid("CanopyCowlBridge", [nose_top_row, bridge_mid, canopy_grid[0]],
                             exterior, mats["airframe"], smooth=True, split_angle_deg=35.0)
    set_part_tag(cowl_bridge, 0)

    # B. Watertight deep sill skirts closing Row 0..4 outer edges down below fuselage cut line (z=0.65)
    for side, col, sname in ((1.0, 0, "R"), (-1.0, 6, "L")):
        s_top = [canopy_grid[r][col] for r in range(5)]
        s_mid = [(fuselage_side_x(p[1], 0.85, side, offset=0.002), p[1], 0.85) for p in s_top]
        s_bot = [(fuselage_side_x(p[1], 0.65, side, offset=0.000), p[1], 0.65) for p in s_top]
        sill_obj = _open_grid(f"CanopySillDeck{sname}",
                              [s_top, s_mid, s_bot] if side > 0 else [s_bot, s_mid, s_top],
                              exterior, mats["airframe"], smooth=True, split_angle_deg=35.0)
        set_part_tag(sill_obj, 0)

    # C. Watertight aft cabin bulkhead sealing Row 4 canopy contour down to z=0.65 at Y=2.060
    aft_ring_pts = (
        [(fuselage_side_x(y_aft, 0.65, 1.0, offset=0.0), y_aft, 0.65),
         (fuselage_side_x(y_aft, 0.85, 1.0, offset=0.0), y_aft, 0.85)]
        + canopy_grid[4]
        + [(fuselage_side_x(y_aft, 0.85, -1.0, offset=0.0), y_aft, 0.85),
           (fuselage_side_x(y_aft, 0.65, -1.0, offset=0.0), y_aft, 0.65)]
    )
    aft_back = [(p[0] * 0.995, y_aft - 0.045, p[2] - 0.002) for p in aft_ring_pts]
    aft_in = [(p[0] * 0.92, y_aft + 0.010, max(0.65, p[2] - 0.025)) for p in aft_ring_pts]
    aft_seal = loft("AftCabinSealBulkhead", [aft_back, aft_ring_pts, aft_in],
                    exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=35.0)
    set_part_tag(aft_seal, 0)

    # 3. Exterior-Only Flight-Deck Interior & Seated 320 Sqn Pilot / Co-Pilot
    # Placed under `CanopyFrameLegacy` (hidden automatically in hero cockpit view!)
    build_exterior_flight_deck(exterior, mats)

    # 4. Glazed Plexiglas Bombardier Nose + Norden M-9 Bombsight + .50 Nose Gun
    build_bombardier_nose(exterior, mats)


def build_exterior_flight_deck(exterior, mats):
    """Exterior-view flight-deck interior & seated RAF 320 Sqn crew under `CanopyFrameLegacy`.

    `AircraftVisual.cs` sets `_legacyCanopyFrame.Visible = !HasActiveHeroCockpit`,
    so these meshes read clearly through the stepped windscreen & canopy in external/gallery
    views while vanishing 100% in first-person hero cockpit view and never touching `ExteriorStatic`.
    """
    legacy = empty("CanopyFrameLegacy", (0.0, 2.75, 1.00), exterior)
    parts_by_mat: dict[str, list[bpy.types.Object]] = {
        "ExtCockpitInterior": [],
        "ExtCockpitDark": [],
        "ExtCockpitLeather": [],
        "ExtPilotJacket": [],
        "ExtPilotMaeWest": [],
        "ExtPilotSkin": [],
    }

    # Instrument panel, curved glare shield & dual throttle pedestal visible through stepped windscreen
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtGlareShield", (0.0, 3.16, 1.08), (0.86, 0.22, 0.036), exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtInstPanel", (0.0, 3.18, 0.96), (0.90, 0.14, 0.22), exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtPedestal", (0.0, 2.94, 0.88), (0.16, 0.30, 0.22), exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitInterior"].append(
        box("ExtAftBulk", (0.0, 2.09, 1.06), (1.02, 0.06, 0.56), exterior, mats["interior"])
    )

    # Side-by-side Pilot (-0.27 m) & Co-Pilot (+0.27 m) seated cleanly aft of PILOT_EYE.y=2.550
    for sx, role in ((-0.27, "Pilot"), (0.27, "CoPilot")):
        py = 2.36
        sz = 0.78
        parts_by_mat["ExtCockpitInterior"].append(
            box(f"Ext{role}SeatBack", (sx, py - 0.14, sz + 0.24), (0.32, 0.05, 0.40), exterior, mats["interior"])
        )
        parts_by_mat["ExtCockpitDark"].append(
            box(f"Ext{role}Yoke", (sx, py + 0.26, sz + 0.30), (0.24, 0.025, 0.025), exterior, mats["cockpit_dark"])
        )
        parts_by_mat["ExtPilotJacket"].append(
            box(f"Ext{role}Torso", (sx, py, sz + 0.23), (0.25, 0.16, 0.25), exterior, mats["pilot_jacket"])
        )
        parts_by_mat["ExtPilotJacket"].append(
            box(f"Ext{role}Shoulders", (sx, py + 0.01, sz + 0.35), (0.33, 0.14, 0.09), exterior, mats["pilot_jacket"])
        )
        parts_by_mat["ExtPilotMaeWest"].append(
            box(f"Ext{role}MaeWest", (sx, py + 0.03, sz + 0.38), (0.20, 0.15, 0.052), exterior, mats["pilot_mae_west"])
        )
        parts_by_mat["ExtPilotSkin"].append(
            cylinder(f"Ext{role}Neck", (sx, py + 0.02, sz + 0.43), 0.042, 0.052,
                     exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8)
        )
        head_rings = [
            [(sx + rx * math.cos(a), py + 0.03 + ry * math.sin(a), sz + dz)
             for a in (math.tau * i / 12 for i in range(12))]
            for dz, rx, ry in (
                (0.44, 0.060, 0.068),
                (0.49, 0.084, 0.094),
                (0.54, 0.080, 0.088),
                (0.575, 0.040, 0.046),
            )
        ]
        parts_by_mat["ExtCockpitLeather"].append(
            loft(f"Ext{role}Helmet", head_rings, exterior, mats["leather"],
                 cap_start=True, cap_end=True, split_angle_deg=45.0)
        )
        parts_by_mat["ExtCockpitDark"].append(
            box(f"Ext{role}Goggles", (sx, py + 0.118, sz + 0.51), (0.098, 0.024, 0.032), exterior, mats["cockpit_dark"])
        )

    for group_name, parts in parts_by_mat.items():
        if parts:
            parent_keep(maybe_join(group_name, parts, exterior), legacy)


def build_bombardier_nose(exterior, mats):
    """Clear glazed B-25J Plexiglas bombardier nose (s = -0.23..2.00, 2.23 m long, +0.25 m
    extended to true B-25J-25-NC length) with multi-pane framing, flat optical bomb-aiming
    window, ANA 611 Interior Green floor, bombardier kneeling pad, Norden M-9 bombsight &
    articulated flexible .50-cal M2 nose gun.
    """
    cap_bomb = empty("ExteriorHideCap_bombardier", (0.0, 4.95, 0.08), exterior)
    before_bomb = set(collection_objects(exterior))

    # Rear nose compartment bulkhead just forward of watertight Fuselage cap at s = 1.999
    y_aft = _y(1.985)
    _, top_a, bot_a, mid_a = fuselage_station_at(y_aft)
    inset_bulkhead("NoseRearBulkhead", 1.985, bot_a + 0.03, top_a - 0.03, 0.024,
                   exterior, mats["cockpit_dark"])

    # Tapered ANA 611 Interior Green bombardier floor strictly inside curved nose
    floor_rings = []
    for s_f in (0.22, 0.80, 1.40, 1.97):
        yf = _y(s_f)
        wf, _, bot_f, _ = fuselage_station_at(yf)
        zf_top = bot_f + 0.18
        zf_bot = zf_top - 0.036
        hw = max(0.14, wf * 0.62 - 0.05)
        floor_rings.append([(-hw, yf, zf_top), (hw, yf, zf_top), (hw, yf, zf_bot), (-hw, yf, zf_bot)])
    loft("BombardierFloor", floor_rings, exterior, mats["interior"],
         cap_start=True, cap_end=True, split_angle_deg=40.0)

    # Brown leather bombardier kneeling cushion, forward structural ribs & side bomb-release consoles
    box("BombardierPad", (0.0, _y(1.18), bot_a + 0.22), (0.34, 0.44, 0.048),
        exterior, mats["leather"])
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        box(f"NoseConsole{side}", (sign * 0.44, _y(1.38), mid_a - 0.14), (0.10, 0.42, 0.20),
            exterior, mats["cockpit_dark"])
        # Internal green side longeron rail visible through clear nose Plexiglas
        clean_tube(
            f"NoseInnerRail{side}",
            [fuselage_surface_point(_y(st), 0.0 if sign > 0 else math.pi, offset=-0.035)
             for st in (0.20, 0.78, 1.38, 1.95)],
            0.012, exterior, mats["interior"], sides=5,
        )

    # Detailed Norden M-9 bombsight tucked low over optical panel (clear of nose gun sightline!)
    y_norden = _y(0.43)
    _, _, bot_n, mid_n = fuselage_station_at(y_norden)
    n_dz = -0.10
    cylinder("NordenPost", (0.0, y_norden, bot_n + 0.22), 0.022, 0.20,
             exterior, mats["metal_strut"], vertices=8)
    box("NordenStabilizer", (0.0, y_norden + 0.05, mid_n - 0.06 + n_dz), (0.16, 0.18, 0.12),
        exterior, mats["cockpit_dark"])
    box("NordenSightHead", (0.0, y_norden + 0.10, mid_n + 0.04 + n_dz), (0.13, 0.15, 0.11),
        exterior, mats["metal_hub"])
    cylinder("NordenTelescope", (0.0, y_norden + 0.19, mid_n + 0.04 + n_dz), 0.024, 0.12,
             exterior, mats["cockpit_dark"], axis=(0, 1, 0), vertices=10)

    # Clear blown Plexiglas B-25J bombardier nose cone (exact section_ring envelope, extended +0.25 m!)
    nose_sts = [-0.245, -0.20, -0.08, 0.12, 0.40, 0.75, 1.12, 1.55, 1.999]
    nose_rings = [section_ring(_y(st), 1.005, count=28) for st in nose_sts]
    loft("NoseGlazing", nose_rings, exterior, mats["glass_clear"],
         cap_start=True, cap_end=False, split_angle_deg=55.0)

    # Crisp multi-pane B-25J structural glazing collar, intermediate bows & 6 converging ribs
    clean_tube("NoseCollarAft", nose_rings[-1] + nose_rings[-1][:1], 0.016,
               exterior, mats["frame_ext"], sides=6)
    for bi in (2, 5, 7):
        clean_tube(f"NoseBow{bi}", nose_rings[bi] + nose_rings[bi][:1], 0.009,
                   exterior, mats["frame_ext"], sides=6)
    for k in (2, 7, 12, 16, 21, 26):
        pts = [ring[k] for ring in nose_rings[1:]]
        clean_tube(f"NoseRib{k}", pts, 0.0075, exterior, mats["frame_ext"], sides=5)

    # Flat circular optical bomb-aiming window pane low in the B-25J nose
    y_opt = _y(-0.11)
    _, _, _, mid_opt = fuselage_station_at(y_opt)
    opt_pts = [
        (0.125 * math.cos(a), y_opt + 0.015, mid_opt - 0.10 + 0.118 * math.sin(a))
        for a in (math.tau * i / 18 for i in range(18))
    ]
    mesh_object("OpticalPanel", opt_pts, [tuple(range(len(opt_pts)))],
                exterior, mats["glass_clear"], smooth=False)
    clean_tube("OpticalPanelFrame", opt_pts + opt_pts[:1], 0.012, exterior, mats["frame_ext"], sides=6)

    bomb_parts = [o for o in collection_objects(exterior) if o not in before_bomb and o.type == "MESH"]
    _attach_grouped_local("ExtBombardierNose", bomb_parts, cap_bomb, exterior)

    # Articulated flexible .50-cal M2 Browning nose gun (child of ExteriorHideCap_bombardier
    # so both `bombardier` and `nose` first-person views hide the exterior gun cleanly!)
    _cap_nose, _yaw_nose, pitch_nose = _create_ext_turret(
        "nose", (0.0, 5.00, 0.11), rest_az_deg=0.0, rest_el_deg=0.0,
        collection=exterior, parent=cap_bomb,
    )
    before_nose = set(collection_objects(exterior))
    ny = _y(0.57)
    _, _, _, mid_g = fuselage_station_at(ny)
    build_m2_gun("NoseGun", (0.0, ny, mid_g + 0.04), (0.0, _y(-0.26), mid_g + 0.04), exterior, mats)
    cylinder("NoseGunBallMount", (0.0, _y(-0.14), mid_g + 0.04), 0.048, 0.036,
             exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=12)
    nose_gun_parts = [o for o in collection_objects(exterior) if o not in before_nose and o.type == "MESH"]
    _attach_grouped_local("ExtNoseGun", nose_gun_parts, pitch_nose, exterior)


# ---------------------------------------------------------------------------
# Gull Wing, Horizontal Tailplane, Twin Oval Fins & Separated Control Surfaces
# ---------------------------------------------------------------------------


def wing_z(x: float) -> float:
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * min(abs(x), WING_BREAK_X)


def wing_planform(t: float):
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    return x, max(le_y - te_y, 0.008), le_y, wing_z(x)


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t: float, chord_fraction: float, upper: bool):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, _theta = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-0.8) * (abs(t) ** 1.4)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def wing_section_loop(t: float, c0: float, c1: float, n_chord: int = 12):
    """Closed airfoil cross-section between chord fractions [c0, c1] at span fraction t."""
    cs = [c0 + (c1 - c0) * 0.5 * (1.0 - math.cos(math.pi * i / (n_chord - 1))) for i in range(n_chord)]
    upper = [wing_point(t, c, True) for c in cs]
    lower = [wing_point(t, c, False) for c in reversed(cs[1:-1])]
    return upper + lower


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


def tail_point(x: float, chord_fraction: float, upper: bool):
    le_y, te_y = tail_edges(x)
    chord = max(le_y - te_y, 0.004)
    zc = tail_z(x)
    yc, yt, _ = naca_offset(0.0, 0.4, TAIL_THICKNESS, chord_fraction)
    dz = (yc + yt if upper else yc - yt) * chord
    return (x, le_y - chord_fraction * chord, zc + dz)


def tail_section_loop(x: float, c0: float, c1: float, n_chord: int = 10):
    cs = [c0 + (c1 - c0) * 0.5 * (1.0 - math.cos(math.pi * i / (n_chord - 1))) for i in range(n_chord)]
    upper = [tail_point(x, c, True) for c in cs]
    lower = [tail_point(x, c, False) for c in reversed(cs[1:-1])]
    return upper + lower


# Full twin oval endplate B-25J vertical fins extending authentically both ABOVE and BELOW
# the horizontal tailplane (TAIL_Z = 0.81 m): (model z, LE s, TE s)
_FIN_STATIONS = [
    (0.24, 14.08, 14.98),
    (0.34, 13.80, 15.36),
    (0.54, 13.68, 15.42),
    (0.72, 13.66, 15.43),
    (0.88, 13.65, 15.44),
    (1.10, 13.66, 15.44),
    (1.48, 13.73, 15.42),
    (1.83, 13.81, 15.42),
    (2.08, 13.87, 15.42),
    (2.31, 13.92, 15.42),
    (2.48, 13.97, 15.40),
    (2.61, 14.04, 15.36),
    (2.70, 14.12, 15.18),
    (2.79, 14.34, 14.74),
]
_FIN_WIDTHS = [
    (0.24, 0.024), (0.34, 0.048), (0.54, 0.072), (0.72, 0.094),
    (0.88, 0.105), (1.10, 0.102), (1.48, 0.094), (1.83, 0.086),
    (2.08, 0.078), (2.31, 0.068), (2.48, 0.058), (2.61, 0.048),
    (2.70, 0.035), (2.79, 0.020),
]


def fin_thickness(z_val: float) -> float:
    for i in range(len(_FIN_WIDTHS) - 1):
        z0, t0 = _FIN_WIDTHS[i]
        z1, t1 = _FIN_WIDTHS[i + 1]
        if z0 <= z_val <= z1:
            f = (z_val - z0) / (z1 - z0)
            return t0 + (t1 - t0) * f
    return _FIN_WIDTHS[-1][1] if z_val >= _FIN_WIDTHS[-1][0] else _FIN_WIDTHS[0][1]


def fin_le_te_at(z_val: float) -> tuple[float, float]:
    for i in range(len(_FIN_STATIONS) - 1):
        z0 = _FIN_STATIONS[i][0]
        z1 = _FIN_STATIONS[i + 1][0]
        if z0 <= z_val <= z1:
            f = (z_val - z0) / max(z1 - z0, 1e-6)
            le_s = _FIN_STATIONS[i][1] + (_FIN_STATIONS[i + 1][1] - _FIN_STATIONS[i][1]) * f
            te_s = _FIN_STATIONS[i][2] + (_FIN_STATIONS[i + 1][2] - _FIN_STATIONS[i][2]) * f
            return _y(le_s), _y(te_s)
    st = _FIN_STATIONS[-1] if z_val >= _FIN_STATIONS[-1][0] else _FIN_STATIONS[0]
    return _y(st[1]), _y(st[2])


def build_surfaces(exterior, mats):
    """Build B-25J gull wing, horizontal tailplane & twin oval fins cleanly
    separated from control surfaces (`AileronL/R`, `FlapL/R`, `ElevatorL/R`,
    `Rudder` -> `RudderL/R`) with physical hinge gaps, hinge brackets & landing lights.
    """
    mat = mats["airframe"]

    center_ts = [-0.12, -0.06, 0.0, 0.06, 0.12]
    w_ctr = loft("WingCenter", [wing_section_loop(t, 0.0, 1.0, 14) for t in center_ts],
                 exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    set_part_tag(w_ctr, 1)

    for sign, side in ((-1.0, "L"), (1.0, "R")):
        # Fixed wing torsion box (0.12..0.950, chord 0.0..0.738) with exact gull-wing break at WING_BREAK_X
        box_ts = [sign * (0.12 + (0.950 - 0.12) * i / 24.0) for i in range(25)]
        box_ts = sorted(set(box_ts + [sign * (WING_BREAK_X / SPAN_HALF), sign * 0.569, sign * 0.571]),
                        reverse=(sign < 0))
        w_box = loft(f"WingFixed{side}", [wing_section_loop(t, 0.0, 0.738, 18) for t in box_ts],
                     exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_box, 1)

        # Smooth cosine-clustered elliptical wingtip beyond aileron (0.950..1.000, full chord)
        tip_u = [0.5 * (1.0 - math.cos(math.pi * i / 13.0)) for i in range(14)]
        tip_ts = [sign * (0.950 + 0.050 * u) for u in tip_u]
        if sign < 0:
            tip_ts = list(reversed(tip_ts))
        w_tip = loft(f"WingTip{side}", [wing_section_loop(t, 0.0, 1.0, 18) for t in tip_ts],
                     exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_tip, 1)

        # Subtle wing-root fuselage fairing fillets
        fillet_rings = []
        for cf in (0.04, 0.18, 0.38, 0.62, 0.85, 0.98):
            t_in = sign * (0.88 / SPAN_HALF)
            t_out = sign * (1.28 / SPAN_HALF)
            p_u_in = wing_point(t_in, cf, True)
            p_u_out = wing_point(t_out, cf, True)
            p_l_in = wing_point(t_in, cf, False)
            p_l_out = wing_point(t_out, cf, False)
            fillet_rings.append([
                (p_u_in[0], p_u_in[1], p_u_in[2] + 0.065),
                (p_u_out[0], p_u_out[1], p_u_out[2] + 0.008),
                (p_l_out[0], p_l_out[1], p_l_out[2] - 0.008),
                (p_l_in[0], p_l_in[1], p_l_in[2] - 0.055),
            ])
        fillet = loft(f"WingRootFillet{side}", fillet_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(fillet, 6)

        # Cleanly separated Flap (0.121..0.569) & Aileron (0.571..0.949), chord 0.742..1.0
        # Tight 2 cm physical hinge slit eliminates the 25 cm trailing-edge notch between flap and aileron!
        for cname, t0, t1 in ((f"Flap{side}", 0.121, 0.569), (f"Aileron{side}", 0.571, 0.949)):
            st0, st1 = (sign * t1, sign * t0) if sign < 0 else (sign * t0, sign * t1)
            t_mid = 0.5 * (st0 + st1)
            x_mid, chord_mid, le_mid, z_mid = wing_planform(t_mid)
            hinge = (x_mid, le_mid - 0.74 * chord_mid, z_mid)
            c_rings = []
            for i in range(11):
                t = st0 + (st1 - st0) * i / 10.0
                loop = wing_section_loop(t, 0.742, 1.0, 7)
                c_rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in loop])
            ctrl = loft(cname, c_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
            ctrl.location = hinge
            set_part_tag(ctrl, 5)

        # Under-wing aerodynamic flap & aileron hinge brackets
        for t_h in (0.18, 0.36, 0.50, 0.64, 0.78, 0.90):
            p_lo = wing_point(sign * t_h, 0.74, False)
            box(f"WingHinge{side}_{t_h:.2f}", (p_lo[0], p_lo[1], p_lo[2] - 0.022),
                (0.026, 0.15, 0.038), exterior, mats["metal_strut"])

        # Recessed wing leading-edge landing light outboard of nacelle (|X| = 4.65 m)
        t_ll = sign * (4.65 / SPAN_HALF)
        p_hi = wing_point(t_ll, 0.018, True)
        p_lo = wing_point(t_ll, 0.018, False)
        zc_ll = 0.5 * (p_hi[2] + p_lo[2])
        cylinder(f"LandingLightRefl{side}", (p_hi[0], p_hi[1] - 0.034, zc_ll), 0.090, 0.052,
                 exterior, mats["chrome"], axis=(0, 1, 0), vertices=14)
        cylinder(f"LandingLightLens{side}", (p_hi[0], p_hi[1] + 0.002, zc_ll), 0.098, 0.020,
                 exterior, mats["glass_clear"], axis=(0, 1, 0), vertices=14)

        # Horizontal Tailplane (chord 0.0..0.694) & cleanly separated Elevator (0.703..1.0)
        xs_tail = [sign * x for x in span_stations(TAIL_SPAN_HALF, 13, 0.12)]
        if sign < 0:
            xs_tail = list(reversed(xs_tail))
        tp = loft(f"Tailplane{side}", [tail_section_loop(x, 0.0, 0.694, 11) for x in xs_tail],
                  exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(tp, 3)

        # Endplate tip fairing closing tailplane outside elevator (0.94..1.0), ahead of rudder hinge
        xs_ttip = [sign * x for x in (0.94 * TAIL_SPAN_HALF, 0.97 * TAIL_SPAN_HALF, TAIL_SPAN_HALF)]
        if sign < 0:
            xs_ttip = list(reversed(xs_ttip))
        ttip = loft(f"TailTip{side}", [tail_section_loop(x, 0.694, 1.0, 6) for x in xs_ttip],
                    exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(ttip, 3)

        # Elevators start at |X| = 0.42 m to clear the widened Bell M-7 tail gunner compartment!
        x0, x1 = (sign * 0.94 * TAIL_SPAN_HALF, sign * 0.42) if sign < 0 else (sign * 0.42, sign * 0.94 * TAIL_SPAN_HALF)
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        el_hinge = (x_mid, le_mid - 0.70 * (le_mid - te_mid), tail_z(x_mid))
        el_rings = []
        for i in range(10):
            x = x0 + (x1 - x0) * i / 9.0
            loop = tail_section_loop(x, 0.703, 1.0, 7)
            el_rings.append([(p[0] - el_hinge[0], p[1] - el_hinge[1], p[2] - el_hinge[2]) for p in loop])
        el = loft(f"Elevator{side}", el_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        el.location = el_hinge
        set_part_tag(el, 5)

    build_fins(exterior, mats)


def build_fins(exterior, mats):
    """Twin oval endplate B-25J vertical fins (extending both above & below TAIL_Z = 0.81 m)
    & cleanly separated full-height twin rudders (`Rudder` -> `RudderL/R`)."""
    mat = mats["airframe"]
    hinge_y = _y(RUDDER_HINGE_S)
    rudder_root = empty("Rudder", (0.0, hinge_y, 1.50), exterior)

    for sign, suffix in ((-1.0, "L"), (1.0, "R")):
        x = sign * (TAIL_SPAN_HALF - 0.10)  # +/-3.30 m

        # Rounded oval fin lower cap (z <= 0.34, below rudder bottom)
        fin_bot_levels = [z for z, _, _ in _FIN_STATIONS if z <= 0.34]
        fin_bot_rings = []
        for z in fin_bot_levels:
            le_y, te_y = fin_le_te_at(z)
            chord = max(le_y - te_y, 0.08)
            thick_ratio = fin_thickness(z) / chord
            xs = [0.5 * (1.0 - math.cos(math.pi * k / 12.0)) for k in range(13)]
            fin_bot_rings.append(
                [(x + naca_offset(0.0, 0.4, thick_ratio, xc)[1] * chord, le_y - xc * chord, z) for xc in xs]
                + [(x - naca_offset(0.0, 0.4, thick_ratio, xc)[1] * chord, le_y - xc * chord, z) for xc in reversed(xs[1:])]
            )
        fin_bot = loft(f"FinBot{suffix}", fin_bot_rings, exterior, mat,
                       cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(fin_bot, 4)

        # Fixed vertical fin between lower & upper rounded caps (0.34 <= z <= 2.61), stopping at hinge_y + 0.008
        fin_low_levels = [z for z, _, _ in _FIN_STATIONS if 0.34 <= z <= 2.61]
        fin_low_rings = []
        for z in fin_low_levels:
            le_y, te_y = fin_le_te_at(z)
            f_te = max(te_y, hinge_y + 0.008)
            full_chord = max(le_y - te_y, 0.10)
            f_chord = max(0.08, le_y - f_te)
            thick_ratio = fin_thickness(z) / full_chord
            xs = [0.5 * (1.0 - math.cos(math.pi * k / 12.0)) for k in range(13)]
            ring = []
            for xc in xs:
                yp = le_y - xc * f_chord
                xc_full = min(0.95, (le_y - yp) / full_chord)
                hw = naca_offset(0.0, 0.4, thick_ratio, xc_full)[1] * full_chord
                ring.append((x + hw, yp, z))
            for xc in reversed(xs[1:]):
                yp = le_y - xc * f_chord
                xc_full = min(0.95, (le_y - yp) / full_chord)
                hw = naca_offset(0.0, 0.4, thick_ratio, xc_full)[1] * full_chord
                ring.append((x - hw, yp, z))
            fin_low_rings.append(ring)
        fin_low = loft(f"Fin{suffix}", fin_low_rings, exterior, mat,
                       cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(fin_low, 4)

        # Rounded oval fin upper cap (z >= 2.61)
        fin_cap_levels = [z for z, _, _ in _FIN_STATIONS if z >= 2.61]
        fin_cap_rings = []
        for z in fin_cap_levels:
            le_y, te_y = fin_le_te_at(z)
            chord = max(le_y - te_y, 0.08)
            thick_ratio = fin_thickness(z) / chord
            xs = [0.5 * (1.0 - math.cos(math.pi * k / 12.0)) for k in range(13)]
            fin_cap_rings.append(
                [(x + naca_offset(0.0, 0.4, thick_ratio, xc)[1] * chord, le_y - xc * chord, z) for xc in xs]
                + [(x - naca_offset(0.0, 0.4, thick_ratio, xc)[1] * chord, le_y - xc * chord, z) for xc in reversed(xs[1:])]
            )
        fin_cap = loft(f"FinCap{suffix}", fin_cap_rings, exterior, mat,
                       cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(fin_cap, 4)

        # Cleanly separated full-height RudderL/R (0.35..2.61 m, physical 8 mm gap, parented to `Rudder`!)
        pivot = (x, hinge_y, 1.50)
        rudder_levels = [0.35 + (2.61 - 0.35) * i / 14.0 for i in range(15)]
        rudder_rings = []
        for z in rudder_levels:
            le_y, te_y = fin_le_te_at(z)
            r_le = hinge_y - 0.006
            full_chord = max(le_y - te_y, 0.10)
            r_chord = max(0.06, r_le - te_y)
            hf = min(0.88, (le_y - r_le) / full_chord)
            thick_ratio = fin_thickness(z) / full_chord
            hw_max = naca_offset(0.0, 0.4, thick_ratio, hf)[1] * full_chord
            rudder_rings.append([
                (hw_max * math.sin(t), (r_le - r_chord * (1.0 - math.cos(t)) * 0.5) - hinge_y, z - pivot[2])
                for t in (math.tau * k / 16 for k in range(16))
            ])
        rud = loft(f"Rudder{suffix}", rudder_rings, exterior, mat,
                   cap_start=True, cap_end=True, split_angle_deg=32.0)
        rud.location = pivot
        set_part_tag(rud, 5)
        parent_keep(rud, rudder_root)

        # Fin-rudder hinge brackets
        for z_h in (0.68, 1.32, 1.92, 2.38):
            box(f"FinHinge{suffix}_{z_h:.2f}", (x, hinge_y, z_h), (0.088, 0.044, 0.022),
                exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# Twin 14-Cylinder Wright R-2600-29 Twin Cyclones & Hamilton Standard Props
# ---------------------------------------------------------------------------


_NACELLE_PROFILE = [
    # (s, z_center, rx, rz): forward R-2600 NACA cowl (s 3.74..4.95) -> deep wheel-bay body
    # (s 5.25..8.88 enclosing the 1.19 m stowed main wheel cleanly) -> smooth blunt semi-ellipsoidal
    # aft tail cap ending at s = 9.23 (y = -3.52 m, ~1.0 m behind wing TE, NO pointed spike!).
    (NACELLE_FRONT_S + 0.01, NACELLE_Z, 0.675 * 0.96, 0.675 * 0.96 * 0.95),
    (NACELLE_FRONT_S + 0.09, NACELLE_Z, 0.675, 0.675 * 0.95),
    (NACELLE_FRONT_S + 0.38, NACELLE_Z, 0.675, 0.675 * 0.95),
    (NACELLE_FRONT_S + 0.92, NACELLE_Z, 0.675, 0.675 * 0.95),
    (NACELLE_FRONT_S + 1.22, 0.115, 0.662, 0.660),
    (5.25, 0.095, 0.655, 0.695),
    (5.90, 0.035, 0.645, 0.725),
    (6.66, -0.020, 0.620, 0.730),
    (7.56, -0.060, 0.575, 0.710),
    (8.36, -0.090, 0.505, 0.650),
    (8.70, -0.092, 0.460, 0.575),
    (8.88, -0.084, 0.415, 0.495),
    (9.00, -0.068, 0.345, 0.395),
    (9.09, -0.055, 0.255, 0.285),
    (9.14, -0.046, 0.165, 0.180),
    (9.17, -0.042, 0.080, 0.085),
    (NACELLE_REAR_S, -0.040, 0.020, 0.020),
]


def nacelle_centre_z(st: float) -> float:
    for i in range(len(_NACELLE_PROFILE) - 1):
        s0, z0, _, _ = _NACELLE_PROFILE[i]
        s1, z1, _, _ = _NACELLE_PROFILE[i + 1]
        if s0 <= st <= s1:
            f = (st - s0) / max(s1 - s0, 1e-6)
            return z0 + (z1 - z0) * f
    return _NACELLE_PROFILE[-1][1] if st >= _NACELLE_PROFILE[-1][0] else _NACELLE_PROFILE[0][1]


def build_engines(exterior, mats):
    """Twin 14-cylinder Wright R-2600-29 Twin Cyclone radial engines:
    - Sculpted 36-segment circular NACA cowlings & deep blunt-ended B-25J engine nacelles
    - Rolled brushed-aluminum NACA intake lips + deep dark engine baffle plates
    - Exposed double-row 14-cylinder finned radials (7 front + 7 staggered rear),
      machined cooling fins, cast rocker heads, 28 bright chrome pushrod tubes,
      reduction-gear crankcase domes, ignition rings, twin magnetos & collector rings
    - 12 flared cooling cowl-flap louver petals per cowl
    - Dorsal carburetor air intake scoops & ventral oil-cooler radiator ducts + exit doors
    - Individual swept radial ejector exhaust stacks + dark exhaust bores per flank
    - Twin 3-blade Hamilton Standard Hydromatic propellers with conical spinners/hubs,
      machined root cuffs, twisted airfoil blades & crisp yellow warning tips
    """
    for sign, suffix in ((-1.0, "L"), (1.0, "R")):
        x = sign * NACELLE_X
        front = NACELLE_FRONT_S
        r_cowl = NACELLE_RADIUS  # 0.675 m

        # 1. NACA Radial Cowling & Deep Blunt-Ended B-25J Engine Nacelle
        nac_rings = [
            ellipse_y(x, _y(st), zc, rx, rz, n=36)
            for st, zc, rx, rz in _NACELLE_PROFILE
        ]
        nac = loft(f"Nacelle{suffix}", nac_rings, exterior, mats["airframe"],
                   cap_start=False, cap_end=True, split_angle_deg=36.0)
        set_part_tag(nac, 2)

        # Rolled brushed-aluminum NACA intake lip + deep dark baffle backing
        lip_rings = [
            ellipse_y(x, _y(front - 0.02), NACELLE_Z, r_cowl * 0.90, r_cowl * 0.86, 32),
            ellipse_y(x, _y(front + 0.02), NACELLE_Z, r_cowl * 0.965, r_cowl * 0.92, 32),
            ellipse_y(x, _y(front + 0.10), NACELLE_Z, r_cowl * 0.76, r_cowl * 0.73, 32),
            ellipse_y(x, _y(front + 0.22), NACELLE_Z, r_cowl * 0.70, r_cowl * 0.68, 32),
        ]
        loft(f"CowlLip{suffix}", lip_rings, exterior, mats["metal_hub"],
             cap_start=False, cap_end=False, split_angle_deg=48.0)
        cylinder(f"CowlBaffle{suffix}", (x, _y(front + 0.58), NACELLE_Z), r_cowl * 0.69, 0.05,
                 exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=24)

        # 12 tangential flared cooling cowl-flap louver petals around cowl trailing edge
        z_cf = nacelle_centre_z(front + 1.06)
        y_cf0 = _y(front + 0.94)
        y_cf1 = _y(front + 1.18)
        for cf_i in range(12):
            ang = math.tau * cf_i / 12.0 + math.pi / 12.0
            if abs(math.sin(ang) - 1.0) < 0.08 or abs(math.sin(ang) + 1.0) < 0.08:
                continue
            d_ang = math.tau / 12.0 * 0.42
            r_f0 = r_cowl - 0.006
            r_f1 = r_cowl + 0.020
            p_pts = []
            for a_p in (ang - d_ang, ang + d_ang):
                ca, sa = math.cos(a_p), math.sin(a_p)
                p_pts.append((x + r_f0 * ca, y_cf0, z_cf + r_f0 * 0.95 * sa))
            for a_p in (ang + d_ang, ang - d_ang):
                ca, sa = math.cos(a_p), math.sin(a_p)
                p_pts.append((x + r_f1 * ca, y_cf1, z_cf + r_f1 * 0.95 * sa))
            in_pts = []
            for px, py_c, pz in p_pts:
                rx_v = px - x
                rz_v = pz - z_cf
                rl = max(1e-4, math.hypot(rx_v, rz_v))
                in_pts.append((px - 0.012 * rx_v / rl, py_c, pz - 0.012 * rz_v / rl))
            mesh_object(
                f"CowlFlap{suffix}_{cf_i}",
                p_pts + in_pts,
                [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
                exterior,
                mats["cowl_flap"],
                smooth=False,
            )

        # Dorsal carburetor air intake scoop atop B-25J cowling
        carb_rings = [
            ellipse_y(x, _y(front + d), NACELLE_Z + r_cowl * 0.92 + dz, rx, rz, 14)
            for d, rx, rz, dz in (
                (0.12, 0.105, 0.042, 0.012),
                (0.32, 0.118, 0.052, 0.022),
                (0.70, 0.095, 0.040, 0.014),
                (1.06, 0.026, 0.013, 0.002),
            )
        ]
        carb = loft(f"CarbScoop{suffix}", carb_rings, exterior, mats["airframe"],
                    cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(carb, 2)
        box(f"CarbMouth{suffix}", (x, _y(front + 0.115), NACELLE_Z + r_cowl * 0.92 + 0.016),
            (0.150, 0.030, 0.058), exterior, mats["exhaust_bore"])
        box(f"CarbSplitter{suffix}", (x, _y(front + 0.110), NACELLE_Z + r_cowl * 0.92 + 0.016),
            (0.012, 0.036, 0.054), exterior, mats["metal_hub"])

        # Ventral oil-cooler radiator intake scoop & exit door under nacelle
        oil_rings = [
            ellipse_y(x, _y(front + d), nacelle_centre_z(front + d) - r_cowl * 0.85 - dz, rx, rz, 14)
            for d, rx, rz, dz in (
                (0.24, 0.135, 0.044, 0.006),
                (0.48, 0.172, 0.060, 0.015),
                (0.92, 0.178, 0.062, 0.016),
                (1.36, 0.145, 0.050, 0.010),
                (1.74, 0.078, 0.026, 0.004),
            )
        ]
        oil_duct = loft(f"OilCoolerDuct{suffix}", oil_rings, exterior, mats["airframe"],
                        cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(oil_duct, 2)
        box(f"OilCoolerMouth{suffix}", (x, _y(front + 0.235), NACELLE_Z - r_cowl * 0.85 - 0.008),
            (0.195, 0.034, 0.066), exterior, mats["exhaust_bore"])
        box(f"OilCoolerCore{suffix}", (x, _y(front + 0.250), NACELLE_Z - r_cowl * 0.85 - 0.008),
            (0.168, 0.020, 0.052), exterior, mats["metal_strut"])
        box(f"OilCoolerExit{suffix}", (x, _y(front + 1.46), nacelle_centre_z(front + 1.46) - r_cowl * 0.85 - 0.022),
            (0.18, 0.14, 0.016), exterior, mats["metal_strut"])

        # Wright R-2600-29 individual swept radial exhaust stubs & shrouds (both flanks!)
        for k in (-1.0, 1.0):
            sh_s0, sh_s1 = front + 0.48, front + 1.38
            ang_ex = math.radians(-36.0)
            r_ex = r_cowl * 0.96
            sh_mid = 0.5 * (sh_s0 + sh_s1)
            box(
                f"ExhaustShroud{suffix}_{k:+.0f}",
                (x + k * r_ex * math.cos(ang_ex), _y(sh_mid), nacelle_centre_z(sh_mid) + r_ex * 0.95 * math.sin(ang_ex)),
                (0.055, 0.92, 0.10),
                exterior,
                mats["cowl_flap"],
            )
            for i in range(6):
                st = front + 0.52 + 0.155 * i
                base = (
                    x + k * (r_cowl * 0.94) * math.cos(ang_ex),
                    _y(st),
                    nacelle_centre_z(st) + (r_cowl * 0.94) * 0.95 * math.sin(ang_ex),
                )
                tip = (base[0] + k * 0.095, base[1] - 0.13, base[2] - 0.048)
                cylinder_between(f"Exhaust{suffix}_{k:+.0f}_{i}", base, tip, 0.029,
                                 exterior, mats["exhaust"], vertices=8)
                cylinder(f"ExhaustBore{suffix}_{k:+.0f}_{i}", tip, 0.022, 0.012,
                         exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=8)

        # 2. Exposed 14-Cylinder Double-Row Wright R-2600-29 Twin Cyclone!
        y_eng = _y(front + 0.25)
        cylinder(f"CycloneNoseCase{suffix}", (x, y_eng + 0.06, NACELLE_Z), 0.205, 0.18,
                 exterior, mats["engine_grey"], axis=(0, 1, 0), vertices=18)
        cylinder(f"CycloneFlange{suffix}", (x, y_eng + 0.15, NACELLE_Z), 0.135, 0.055,
                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=16)
        cylinder(f"CycloneIgnRing{suffix}", (x, y_eng + 0.03, NACELLE_Z), 0.232, 0.026,
                 exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=18)
        for ms in (-1.0, 1.0):
            box(f"CycloneMagneto{suffix}_{ms:+.0f}", (x + ms * 0.130, y_eng + 0.08, NACELLE_Z + 0.120),
                (0.062, 0.080, 0.068), exterior, mats["cockpit_dark"])

        r_cyl_outer = r_cowl * 0.67
        collector_pts = [
            (
                x + (r_cyl_outer * 0.82) * math.cos(math.tau * i / 18.0),
                y_eng - 0.22,
                NACELLE_Z + (r_cyl_outer * 0.82) * math.sin(math.tau * i / 18.0),
            )
            for i in range(19)
        ]
        clean_tube(f"CycloneCollectorRing{suffix}", collector_pts, 0.028, exterior, mats["hot_steel"], sides=6)

        # Front bank (7 cylinders) + staggered Rear bank (7 cylinders, offset pi/7 = 25.71 deg)
        for row_idx, (y_row, phase, fin_cnt) in enumerate(((y_eng - 0.02, 0.0, 5), (y_eng - 0.16, math.pi / 7.0, 3))):
            for ci in range(7):
                a = math.pi * 0.5 + math.tau * ci / 7.0 + phase
                ca, sa = math.cos(a), math.sin(a)
                tx, tz = -sa, ca
                cylinder_between(
                    f"CycloneCyl{suffix}_r{row_idx}_{ci}",
                    (x + 0.18 * ca, y_row, NACELLE_Z + 0.18 * sa),
                    (x + r_cyl_outer * ca, y_row, NACELLE_Z + r_cyl_outer * sa),
                    0.062, exterior, mats["engine_iron"], vertices=12,
                )
                for fi in range(fin_cnt):
                    rf = 0.225 + fi * 0.046
                    cylinder_between(
                        f"CycloneFin{suffix}_r{row_idx}_{ci}_{fi}",
                        (x + (rf - 0.008) * ca, y_row, NACELLE_Z + (rf - 0.008) * sa),
                        (x + (rf + 0.008) * ca, y_row, NACELLE_Z + (rf + 0.008) * sa),
                        0.078, exterior, mats["engine_iron"], vertices=12,
                    )
                cylinder_between(
                    f"CycloneHead{suffix}_r{row_idx}_{ci}",
                    (x + (r_cyl_outer - 0.030) * ca, y_row, NACELLE_Z + (r_cyl_outer - 0.030) * sa),
                    (x + (r_cyl_outer + 0.044) * ca, y_row, NACELLE_Z + (r_cyl_outer + 0.044) * sa),
                    0.068, exterior, mats["metal_strut"], vertices=10,
                )
                if row_idx == 0:
                    for ps in (-0.025, 0.025):
                        cylinder_between(
                            f"CyclonePushrod{suffix}_{ci}_{ps:+.2f}",
                            (x + 0.175 * ca + tx * ps * 0.72, y_row + 0.052, NACELLE_Z + 0.175 * sa + tz * ps * 0.72),
                            (x + r_cyl_outer * ca + tx * ps, y_row + 0.034, NACELLE_Z + r_cyl_outer * sa + tz * ps),
                            0.0078, exterior, mats["chrome"], vertices=8,
                        )

        # 3. 3-Blade Hamilton Standard Hydromatic Propeller (3.84 m diameter)
        prop_y = _y(PROP_S)
        prop = empty(f"Propeller{suffix}", (x, prop_y, NACELLE_Z), exterior)

        # Sculpted Hamilton Standard conical dome hub & spinner (parented to Propeller so it spins!)
        spinner_rings = [
            ellipse_y(x, _y(st), NACELLE_Z, r, r, 22)
            for st, r in (
                (SPINNER_TIP_S, 0.016),
                (3.60, 0.088),
                (3.66, 0.155),
                (3.71, 0.210),
                (front + 0.04, 0.245),
            )
        ]
        spinner = loft(f"PropellerSpinner{suffix}", spinner_rings, exterior, mats["spinner"],
                       cap_start=True, cap_end=True, split_angle_deg=45.0)
        parent_keep(spinner, prop)
        hub_dome = cylinder(f"PropellerHubDome{suffix}", (x, _y(3.63), NACELLE_Z), 0.095, 0.14,
                            exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=16)
        parent_keep(hub_dome, prop)

        # 3 twisted airfoil Hamilton Standard blades with machined root cuffs & crisp yellow warning tips
        blade_sec = (
            (-0.50, 0.00), (-0.34, 0.42), (-0.08, 0.50), (0.22, 0.40), (0.46, 0.14),
            (0.50, 0.00), (0.44, -0.14), (0.14, -0.34), (-0.18, -0.38), (-0.40, -0.28),
        )
        blade_body_stations = (
            (0.24, 0.140, 44.0, 0.056),
            (0.50, 0.235, 38.0, 0.046),
            (0.88, 0.305, 31.5, 0.036),
            (1.28, 0.292, 25.5, 0.028),
            (1.62, 0.230, 21.0, 0.020),
            (1.77, 0.182, 19.0, 0.016),
        )
        blade_tip_stations = (
            (1.77, 0.182, 19.0, 0.016),
            (1.86, 0.124, 17.5, 0.012),
            (PROP_RADIUS, 0.038, 16.0, 0.009),
        )
        blade_meshes = []
        tip_meshes = []
        cuff_meshes = []
        for bi in range(3):
            theta = bi * math.tau / 3.0 + math.radians(20.0)
            rx, rz = math.cos(theta), math.sin(theta)
            tx, tz = -rz, rx

            def _blade_rings(st_list):
                rings_b = []
                for r, chord, pitch_deg, thick in st_list:
                    a = math.radians(pitch_deg)
                    cx = x + rx * r
                    cz = NACELLE_Z + rz * r
                    cdir = (tx * math.cos(a), math.sin(a), tz * math.cos(a))
                    hdir = (-tx * math.sin(a), math.cos(a), -tz * math.sin(a))
                    rings_b.append([
                        (
                            cx + cdir[0] * chord * sc + hdir[0] * thick * sh,
                            prop_y + cdir[1] * chord * sc + hdir[1] * thick * sh,
                            cz + cdir[2] * chord * sc + hdir[2] * thick * sh,
                        )
                        for sc, sh in blade_sec
                    ])
                return rings_b

            blade_meshes.append(
                loft(f"PropBladeBody{suffix}_{bi}", _blade_rings(blade_body_stations),
                     exterior, mats["prop_blade"], cap_start=True, cap_end=True, split_angle_deg=48.0)
            )
            tip_meshes.append(
                loft(f"PropBladeTip{suffix}_{bi}", _blade_rings(blade_tip_stations),
                     exterior, mats["yellow_tip"], cap_start=True, cap_end=True, split_angle_deg=48.0)
            )
            cuff_meshes.append(
                cylinder_between(
                    f"PropBladeCuff{suffix}_{bi}",
                    (x + rx * 0.18, prop_y, NACELLE_Z + rz * 0.18),
                    (x + rx * 0.34, prop_y, NACELLE_Z + rz * 0.34),
                    0.060, exterior, mats["metal_hub"], vertices=10,
                )
            )

        parent_keep(join_meshes(f"PropellerBlades{suffix}", blade_meshes, exterior), prop)
        parent_keep(join_meshes(f"PropellerBladesTips{suffix}", tip_meshes, exterior), prop)
        parent_keep(join_meshes(f"PropellerBladesCuffs{suffix}", cuff_meshes, exterior), prop)


# ---------------------------------------------------------------------------
# Detailed Tricycle Undercarriage (Main Gear + Steerable Nose Gear)
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    """Articulated North American B-25J tricycle undercarriage at exact GROUND_Z = -2.21 m:
    - Main gear (`GearMainL/R`): twin oleo struts, polished chrome shock pistons,
      retracting A-frame drag struts, torque scissor links, arched mudguards,
      hydraulic brake hoses, heavy bolted hubs & contoured diamond-tread tyres,
      plus open Zinc Chromate nacelle wheel wells & open bay doors.
    - Nose gear (`GearTail`): steerable oleo strut, polished chrome piston,
      shimmy damper, retracting drag brace, scissor links, fork, contoured
      treaded nosewheel & hub, plus recessed nose wheel bay & open doors.
    Preserves ALL existing child contract node names (`GearLegL/R`, `GearAxleL/R`,
    `GearWheelL/R`, `GearHubL/R`, `GearNoseLeg`, `GearNoseAxle`, `GearNoseWheel`,
    `GearNoseHub`).
    """
    for sign, suffix in ((-1.0, "L"), (1.0, "R")):
        x = sign * MAIN_LEG_X
        wy = _y(MAIN_WHEEL_S)
        top_z = NACELLE_Z - 0.32  # -0.20 m
        axle_z = MAIN_AXLE_Z      # -1.61 m
        rad = MAIN_WHEEL_RADIUS   # 0.60 m -> bottom EXACT -2.21 m!
        wid = 0.33
        pivot = empty(f"GearMain{suffix}", (x, wy + 0.45, top_z), exterior)

        # Open recessed Zinc Chromate nacelle wheel bay + twin open doors (parented to GearMain)
        box(f"NacelleWell{suffix}", (x, wy + 0.28, -0.18), (0.50, 0.84, 0.08),
            exterior, mats["wheel_well"])
        box(f"NacelleWellDark{suffix}", (x, wy + 0.28, -0.16), (0.42, 0.72, 0.06),
            exterior, mats["exhaust_bore"])

        leg_parts = []
        mudguard_parts = []
        for ds in (-1.0, 1.0):
            mudguard_parts.append(box(f"GearDoor{suffix}_{ds:+.0f}", (x + ds * 0.34, wy + 0.28, -0.52),
                                      (0.020, 0.84, 0.32), exterior, mats["cowl_flap"]))
        chrome_parts = []
        detail_parts = []

        leg_parts.append(cylinder(f"GearTrunnion{suffix}", (x, wy + 0.45, top_z),
                                  0.052, 0.48, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12))
        leg_parts.append(cylinder(f"GearCrossBrace{suffix}", (x, wy + 0.14, -1.04),
                                  0.034, 0.40, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))

        for delta in (-0.21, 0.21):
            p_top = (x + delta, wy + 0.45, top_z)
            p_mid = (x + delta * 0.96, wy + 0.12, -1.14)
            p_bot = (x + delta * 0.90, wy, axle_z)
            leg_parts.append(cylinder_between(f"GearOleoBarrel{suffix}_{delta:+.2f}", p_top, p_mid,
                                              0.056, exterior, mats["metal_strut"], vertices=14))
            chrome_parts.append(cylinder_between(f"GearOleoPiston{suffix}_{delta:+.2f}", p_mid, p_bot,
                                                 0.040, exterior, mats["chrome"], vertices=12))
            leg_parts.append(cylinder_between(
                f"GearDragStrut{suffix}_{delta:+.2f}",
                (x + delta * 0.85, wy - 0.56, top_z - 0.04),
                (x + delta * 0.96, wy + 0.14, -1.06),
                0.032, exterior, mats["metal_strut"], vertices=10,
            ))

        leg_parts.append(cylinder_between(
            f"GearDiagA{suffix}", (x - 0.20, wy + 0.35, -0.44), (x + 0.19, wy + 0.12, -1.04),
            0.018, exterior, mats["metal_strut"], vertices=8,
        ))
        leg_parts.append(cylinder_between(
            f"GearDiagB{suffix}", (x + 0.20, wy + 0.35, -0.44), (x - 0.19, wy + 0.12, -1.04),
            0.018, exterior, mats["metal_strut"], vertices=8,
        ))
        knee = (x + 0.19, wy - 0.22, -1.38)
        leg_parts.append(cylinder_between(f"GearScissorUp{suffix}", (x + 0.19, wy + 0.10, -1.16), knee,
                                          0.016, exterior, mats["metal_strut"], vertices=8))
        leg_parts.append(cylinder_between(f"GearScissorLo{suffix}", knee, (x + 0.18, wy - 0.02, -1.56),
                                          0.016, exterior, mats["metal_strut"], vertices=8))

        # Arched sheet-metal mudguard over the main tyre crown
        mg_rings = []
        for k in range(7):
            a = math.radians(38.0 + k * 17.0)
            rm = rad + 0.042
            ym = wy + rm * math.cos(a)
            zm = axle_z + rm * math.sin(a)
            mg_rings.append([
                (x - wid * 0.56, ym, zm),
                (x + wid * 0.56, ym, zm),
                (x + wid * 0.56, ym - 0.016 * math.cos(a), zm - 0.016 * math.sin(a)),
                (x - wid * 0.56, ym - 0.016 * math.cos(a), zm - 0.016 * math.sin(a)),
            ])
        mudguard_parts.append(loft(f"GearMudguard{suffix}", mg_rings, exterior, mats["cowl_flap"],
                                   cap_start=True, cap_end=True, split_angle_deg=45.0))
        mudguard = join_meshes(f"GearMudguard{suffix}", mudguard_parts, exterior)

        detail_parts.append(clean_tube(
            f"GearBrakeLine{suffix}",
            [
                (x - sign * 0.22, wy + 0.40, -0.34),
                (x - sign * 0.23, wy + 0.20, -0.88),
                (x - sign * 0.22, wy + 0.06, -1.32),
                (x - sign * 0.18, wy, axle_z),
            ],
            0.011, exterior, mats["dark"], sides=6,
        ))
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                detail_parts.append(cylinder(
                    f"GearBolt{suffix}_{bi}_{fs:+.0f}",
                    (x + fs * wid * 0.49, wy + 0.175 * math.cos(ba), axle_z + 0.175 * math.sin(ba)),
                    0.014, 0.018, exterior, mats["dark"], axis=(1, 0, 0), vertices=6,
                ))

        leg_obj = join_meshes(f"GearLeg{suffix}", leg_parts, exterior)
        axle_obj = cylinder_between(f"GearAxle{suffix}", (x - 0.25, wy, axle_z),
                                    (x + 0.25, wy, axle_z), 0.054, exterior, mats["metal_hub"], vertices=14)
        hub_parts = [
            cylinder(f"GearHubMain{suffix}", (x, wy, axle_z), rad * 0.44, wid * 0.94,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=22),
            cylinder(f"GearHubCap{suffix}", (x, wy, axle_z), rad * 0.20, wid * 1.08,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14),
            cylinder(f"GearScissorPin{suffix}", knee, 0.020, 0.058,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=8),
        ]
        hub_obj = join_meshes(f"GearHub{suffix}", hub_parts, exterior)
        wheel_obj = contoured_tyre(f"GearWheel{suffix}", (x, wy, axle_z), rad, wid,
                                   exterior, mats["tyre"], radial_seg=32, diamond_tread=True)

        parent_keep(leg_obj, pivot)
        parent_keep(axle_obj, pivot)
        parent_keep(hub_obj, pivot)
        parent_keep(wheel_obj, pivot)
        parent_keep(join_meshes(f"GearChrome{suffix}", chrome_parts, exterior), pivot)
        parent_keep(mudguard, pivot)
        parent_keep(join_meshes(f"GearDetail{suffix}", detail_parts, exterior), pivot)

    # --- Steerable Tricycle Nose Gear (`GearTail`) ---
    ny = _y(NOSE_WHEEL_S)  # +4.23 m
    # Upper trunnion tucked cleanly inside nose belly (z_bottom at s=1.48 is -0.81 m)
    ntop = (0.0, ny - 0.10, -0.78)
    nmid = (0.0, ny - 0.02, -1.48)
    nrad = NOSE_WHEEL_RADIUS  # 0.36 m -> bottom EXACT -2.21 m!
    nwid = 0.22
    naxle_z = NOSE_AXLE_Z     # -1.85 m
    nose = empty("GearTail", ntop, exterior)

    box("NoseWheelWell", (0.0, ny - 0.16, -0.76), (0.34, 0.68, 0.07), exterior, mats["wheel_well"])
    box("NoseWheelWellDark", (0.0, ny - 0.16, -0.74), (0.26, 0.58, 0.05), exterior, mats["exhaust_bore"])

    nleg_parts = [
        cylinder_between("NoseOleoUpper", ntop, nmid, 0.062, exterior, mats["metal_strut"], vertices=14),
        cylinder_between("NoseDragBrace", (0.0, ny - 0.58, -0.86), (0.0, ny - 0.04, -1.32),
                         0.032, exterior, mats["metal_strut"], vertices=10),
        box("NoseForkCrown", (0.0, ny + 0.02, -1.66), (0.28, 0.095, 0.046), exterior, mats["metal_strut"]),
        cylinder_between("NoseForkL", (-0.135, ny + 0.02, -1.66), (-0.135, ny, naxle_z),
                         0.025, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("NoseForkR", (0.135, ny + 0.02, -1.66), (0.135, ny, naxle_z),
                         0.025, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("NoseScissorUp", (0.0, ny + 0.04, -1.48), (0.0, ny + 0.18, -1.58),
                         0.014, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("NoseScissorLo", (0.0, ny + 0.18, -1.58), (0.0, ny + 0.04, -1.67),
                         0.014, exterior, mats["metal_strut"], vertices=8),
    ]
    nchrome_parts = [
        cylinder_between("NoseOleoPiston", nmid, (0.0, ny + 0.02, -1.66), 0.042,
                         exterior, mats["chrome"], vertices=12),
        cylinder("NoseShimmyRod", (0.0, ny + 0.08, -1.46), 0.012, 0.19,
                 exterior, mats["chrome"], axis=(1, 0, 0), vertices=8),
    ]
    ndetail_parts = [
        box("NoseShimmyDamper", (0.0, ny + 0.08, -1.46), (0.12, 0.068, 0.060),
            exterior, mats["dark"]),
        clean_tube(
            "NoseHydLine",
            [(0.05, ny - 0.08, -0.88), (0.06, ny - 0.04, -1.24), (0.06, ny + 0.04, -1.46)],
            0.009, exterior, mats["dark"], sides=6,
        ),
    ]
    for bi in range(6):
        ba = math.tau * bi / 6.0
        for fs in (-1.0, 1.0):
            ndetail_parts.append(cylinder(
                f"NoseBolt_{bi}_{fs:+.0f}",
                (fs * nwid * 0.49, ny + 0.105 * math.cos(ba), naxle_z + 0.105 * math.sin(ba)),
                0.011, 0.015, exterior, mats["dark"], axis=(1, 0, 0), vertices=6,
            ))

    nleg_obj = join_meshes("GearNoseLeg", nleg_parts, exterior)
    naxle_obj = cylinder_between("GearNoseAxle", (-0.19, ny, naxle_z),
                                 (0.19, ny, naxle_z), 0.040, exterior, mats["metal_hub"], vertices=12)
    nhub_obj = join_meshes("GearNoseHub", [
        cylinder("GearNoseHubMain", (0.0, ny, naxle_z), nrad * 0.44, nwid * 0.94,
                 exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=20),
        cylinder("GearNoseHubCap", (0.0, ny, naxle_z), nrad * 0.20, nwid * 1.08,
                 exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=12),
    ], exterior)
    nwheel_obj = contoured_tyre("GearNoseWheel", (0.0, ny, naxle_z), nrad, nwid,
                                exterior, mats["tyre"], radial_seg=28, diamond_tread=True)

    ndoor_obj = join_meshes("GearNoseDoors", [
        box("GearNoseDoorL", (-0.21, ny - 0.16, -0.96), (0.018, 0.68, 0.26), exterior, mats["cowl_flap"]),
        box("GearNoseDoorR", (0.21, ny - 0.16, -0.96), (0.018, 0.68, 0.26), exterior, mats["cowl_flap"]),
    ], exterior)
    parent_keep(nleg_obj, nose)
    parent_keep(naxle_obj, nose)
    parent_keep(nhub_obj, nose)
    parent_keep(nwheel_obj, nose)
    parent_keep(ndoor_obj, nose)
    parent_keep(join_meshes("GearNoseChrome", nchrome_parts, exterior), nose)
    parent_keep(join_meshes("GearNoseDetail", ndetail_parts, exterior), nose)


# ---------------------------------------------------------------------------
# Turrets (Bendix Dorsal, Bell M-6/M-7 Tail, Staggered Waist), Package Guns & Details
# ---------------------------------------------------------------------------


def build_turrets_guns_and_details(exterior, mats):
    # --- 1. Forward-Mounted Bendix Dorsal Twin-.50 Turret (s = 4.75, B-25J signature!) ---
    dy = _y(DORSAL_TURRET_S)  # +0.96 m
    _, d_top, _, _ = fuselage_station_at(dy)
    d_base_z = d_top - 0.04
    d_h = 0.49
    # Static fuselage mounting collar stays visible even in first-person dorsal view
    cylinder("DorsalTurretCollar", (0.0, dy, d_base_z + 0.02), 0.57, 0.075,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=26)

    _cap_top, yaw_top, pitch_top = _create_ext_turret(
        "top", (0.0, 1.06, 1.58), rest_az_deg=180.0, rest_el_deg=0.0, collection=exterior,
    )
    before_top_yaw = set(collection_objects(exterior))
    dorsal_rings = [
        [(0.54 * w * math.cos(a), dy + 0.56 * w * math.sin(a), d_base_z + h * d_h)
         for a in (i * math.tau / 26 for i in range(26))]
        for h, w in ((0.00, 1.00), (0.30, 0.98), (0.62, 0.88), (0.86, 0.66), (1.00, 0.24))
    ]
    loft("DorsalTurretGlass", dorsal_rings, exterior, mats["glass_clear"],
         cap_start=False, cap_end=True, split_angle_deg=50.0)
    clean_tube("DorsalTurretSill", dorsal_rings[0] + dorsal_rings[0][:1], 0.017,
               exterior, mats["frame_ext"], sides=6)
    clean_tube("DorsalTurretMidRing", dorsal_rings[2] + dorsal_rings[2][:1], 0.011,
               exterior, mats["frame_ext"], sides=6)
    for idx in (0, 6, 13, 19):
        clean_tube(f"DorsalTurretBow{idx}", [ring[idx] for ring in dorsal_rings], 0.011,
                   exterior, mats["frame_ext"], sides=6)
    box("DorsalTurretCradle", (0.0, dy, d_base_z + 0.09), (0.42, 0.26, 0.14),
        exterior, mats["cockpit_dark"])
    for side in (-1.0, 1.0):
        box(f"DorsalAmmoBox{side:+.0f}", (side * 0.26, dy + 0.02, d_base_z + 0.11),
            (0.11, 0.24, 0.14), exterior, mats["interior"])
    cylinder("DorsalGunnerHelmet", (0.0, dy + 0.08, d_base_z + 0.17), 0.075, 0.105,
             exterior, mats["leather"], axis=(0, 0, 1), vertices=10)
    _attach_grouped_local(
        "ExtTopDome",
        [o for o in collection_objects(exterior) if o not in before_top_yaw and o.type == "MESH"],
        yaw_top, exterior,
    )

    before_top_pitch = set(collection_objects(exterior))
    for side in (-1.0, 1.0):
        build_m2_gun(
            f"DorsalGun{side:+.0f}",
            (side * 0.10, dy - 0.04, d_base_z + 0.19),
            (side * 0.10, dy - 0.86, d_base_z + 0.19),
            exterior, mats,
        )
    _attach_grouped_local(
        "ExtTopGuns",
        [o for o in collection_objects(exterior) if o not in before_top_pitch and o.type == "MESH"],
        pitch_top, exterior,
    )

    # --- 2. Raised Bell M-7 Upper Tail Gunner's Position & Aft Turret (s = 13.58..15.90) ---
    # Streamlined painted dorsal fairing rising from the rear fuselage spine above TAIL_Z=0.88
    # to meet the raised upper glazed greenhouse canopy (matches AN 01-60GE-1 & 3-view!).
    tg_fair_sts = [
        (13.58, 0.05, 0.99, 0.96),
        (13.92, 0.14, 1.07, 0.96),
        (14.32, 0.24, 1.19, 0.94),
        (14.74, 0.32, 1.30, 0.92),
    ]
    tg_fair_rings = []
    for st, hw, z_top, z_bot in tg_fair_sts:
        yy = _y(st)
        zc = 0.5 * (z_top + z_bot)
        hz = 0.5 * (z_top - z_bot)
        ring = []
        for k in range(16):
            ang = math.tau * k / 16.0
            ca, sa = math.cos(ang), math.sin(ang)
            rx = hw if sa >= 0 else hw * 1.04
            ring.append((rx * math.copysign(abs(ca) ** 0.85, ca), yy, zc + hz * math.copysign(abs(sa) ** 0.85, sa)))
        tg_fair_rings.append(ring)
    tg_fair = loft("TailGunnerFairing", tg_fair_rings, exterior, mats["airframe"],
                   cap_start=True, cap_end=True, split_angle_deg=36.0)
    set_part_tag(tg_fair, 0)

    cap_tail, _yaw_tail, pitch_tail = _create_ext_turret(
        "tail", (0.0, -9.88, 0.68), rest_az_deg=180.0, rest_el_deg=0.0, collection=exterior,
    )
    before_tail_cap = set(collection_objects(exterior))
    ty0 = _y(TAIL_TURRET_S + 0.01)
    _, top_t0, bot_t0, mid_t0 = fuselage_station_at(ty0)
    inset_bulkhead("TailTurretBulkhead", TAIL_TURRET_S + 0.01, bot_t0 + 0.03, top_t0 - 0.03, 0.018,
                   exterior, mats["cockpit_dark"])

    # Raised 3-section upper tail gunner's glazed greenhouse canopy (s = 14.74..15.66):
    # rises to z = +1.30 m above TAIL_Z = 0.81 m, then slopes steeply down aft behind the
    # rudder TE (s = 15.44..15.66) to blend cleanly into the rounded Bell M-7 aft dome!
    tg_canopy_grid = [
        # Row 0: Front greenhouse bow meeting painted TailGunnerFairing (s = 14.74)
        [
            (+0.32, _y(14.74), 0.94), (+0.29, _y(14.74), 1.18), (+0.21, _y(14.74), 1.29),
            (0.00, _y(14.74), 1.31),
            (-0.21, _y(14.74), 1.29), (-0.29, _y(14.74), 1.18), (-0.32, _y(14.74), 0.94),
        ],
        # Row 1: Mid greenhouse bow (s = 15.10)
        [
            (+0.31, _y(15.10), 0.93), (+0.28, _y(15.10), 1.17), (+0.20, _y(15.10), 1.285),
            (0.00, _y(15.10), 1.305),
            (-0.20, _y(15.10), 1.285), (-0.28, _y(15.10), 1.17), (-0.31, _y(15.10), 0.93),
        ],
        # Row 2: Rear crown bow just aft of rudder TE (s = 15.44)
        [
            (+0.30, _y(15.44), 0.91), (+0.26, _y(15.44), 1.14), (+0.18, _y(15.44), 1.255),
            (0.00, _y(15.44), 1.275),
            (-0.18, _y(15.44), 1.255), (-0.26, _y(15.44), 1.14), (-0.30, _y(15.44), 0.91),
        ],
        # Row 3: Sloped aft greenhouse window meeting aft turret top (s = 15.66)
        [
            (+0.28, _y(15.66), 0.85), (+0.23, _y(15.66), 0.89), (+0.14, _y(15.66), 0.92),
            (0.00, _y(15.66), 0.93),
            (-0.14, _y(15.66), 0.92), (-0.23, _y(15.66), 0.89), (-0.28, _y(15.66), 0.85),
        ],
    ]
    _open_grid("TailUpperCanopyGlass", tg_canopy_grid, exterior, mats["glass_clear"], smooth=False)
    for r_i in range(len(tg_canopy_grid)):
        clean_tube(f"TailCanopyBow{r_i}", tg_canopy_grid[r_i], 0.012 if r_i in (0, 2, 3) else 0.009,
                   exterior, mats["frame_ext"], sides=6)
    for c_i in (0, 1, 2, 4, 5, 6):
        clean_tube(f"TailCanopyRail{c_i}", [row[c_i] for row in tg_canopy_grid], 0.0095,
                   exterior, mats["frame_ext"], sides=5)

    # Interior crouched tail gunner silhouette & gun cradle visible through the upper tail glazing
    box("TailTurretCradle", (0.0, _y(15.62), 0.68), (0.24, 0.34, 0.22),
        exterior, mats["cockpit_dark"])
    box("TailGunnerShoulders", (0.0, _y(15.14), 0.94), (0.34, 0.20, 0.22),
        exterior, mats["cockpit_dark"])
    cylinder("TailGunnerHelmet", (0.0, _y(15.20), 1.12), 0.082, 0.115,
             exterior, mats["leather"], axis=(0, 0, 1), vertices=12)

    # Blunt rounded Bell M-7 aft turret glazing cone (s = 15.56..15.90)
    tail_sts = [TAIL_TURRET_S, 15.66, 15.76, 15.84, FUSELAGE_END_S]
    tail_rings = [section_ring(_y(st), 1.004, count=24) for st in tail_sts]
    loft("TailTurretGlass", tail_rings, exterior, mats["glass_clear"],
         cap_start=False, cap_end=True, split_angle_deg=50.0)
    clean_tube("TailTurretCollar", tail_rings[0] + tail_rings[0][:1], 0.015,
               exterior, mats["frame_ext"], sides=6)
    clean_tube("TailTurretMidBow", tail_rings[2] + tail_rings[2][:1], 0.009,
               exterior, mats["frame_ext"], sides=6)
    for k in (2, 8, 14, 20):
        clean_tube(f"TailTurretRib{k}", [ring[k] for ring in tail_rings[:-1]], 0.008,
                   exterior, mats["frame_ext"], sides=5)
    _attach_grouped_local(
        "ExtTailCap",
        [o for o in collection_objects(exterior) if o not in before_tail_cap and o.type == "MESH"],
        cap_tail, exterior,
    )

    before_tail_guns = set(collection_objects(exterior))
    for side in (-1.0, 1.0):
        build_m2_gun(
            f"TailGun{side:+.0f}",
            (side * 0.080, _y(15.59), 0.68),
            (side * 0.080, _y(16.23), 0.68),
            exterior, mats,
        )
    _attach_grouped_local(
        "ExtTailGuns",
        [o for o in collection_objects(exterior) if o not in before_tail_guns and o.type == "MESH"],
        pitch_tail, exterior,
    )

    # --- 3. Staggered Waist Gun Windows & Articulated Flexible .50-cal M2 Waist Guns ---
    # Historically staggered aft of the wing trailing edge (port s=8.20, stbd s=8.60)
    # and 100% clear of the NO-J squadron codes (Y = -3.42..-3.88)!
    for sign, side, sid, ws, piv_bl, rest_az in (
        (-1.0, "L", "waist_l", WAIST_GUN_PORT_S, (-0.80, -2.31, 0.39), -120.0),
        (1.0, "R", "waist_r", WAIST_GUN_STBD_S, (0.80, -2.71, 0.39), 120.0),
    ):
        cap_w, _yaw_w, pitch_w = _create_ext_turret(
            sid, piv_bl, rest_az_deg=rest_az, rest_el_deg=0.0, collection=exterior,
        )
        wy = _y(ws)
        _, _, _, mid_w = fuselage_station_at(wy)

        def _waist_pt(u, v, sign=sign, ws=ws, off=0.012):
            s_p = ws - 0.25 + 0.50 * u
            y_p = _y(s_p)
            _, _, _, mw = fuselage_station_at(y_p)
            z_p = mw - 0.04 + 0.32 * v
            return (fuselage_side_x(y_p, z_p, sign, offset=off), y_p, z_p)

        before_w_cap = set(collection_objects(exterior))
        curved_patch(f"WaistWinBack{side}", lambda u, v, f=_waist_pt: f(u, v, off=0.004),
                     exterior, mats, pane="dark_ext", div=2, frame_r=0.0)
        curved_patch(f"WaistWin{side}", lambda u, v, f=_waist_pt: f(u, v, off=0.013),
                     exterior, mats, pane="window", div=2, frame_r=0.010)
        _attach_grouped_local(
            f"ExtWaistWin{side}",
            [o for o in collection_objects(exterior) if o not in before_w_cap and o.type == "MESH"],
            cap_w, exterior,
        )

        before_w_gun = set(collection_objects(exterior))
        az_r = math.radians(rest_az)
        gx = fuselage_side_x(wy, mid_w + 0.12, sign, offset=0.01)
        p0 = (gx - sign * 0.04, wy + 0.04, mid_w + 0.12)
        p1 = (p0[0] + 0.68 * math.sin(az_r), p0[1] + 0.68 * math.cos(az_r), mid_w + 0.12)
        build_m2_gun(f"WaistGun{side}", p0, p1, exterior, mats)
        _attach_grouped_local(
            f"ExtWaistGun{side}",
            [o for o in collection_objects(exterior) if o not in before_w_gun and o.type == "MESH"],
            pitch_w, exterior,
        )

    # --- 4. Four Fixed Side-Fuselage .50-cal Cheek Package Gun Blisters ---
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        for k, zz in enumerate((0.62, 0.24)):
            blister_sts = [(4.02, 0.02, 0.03), (4.18, 0.095, 0.085), (4.45, 0.125, 0.115),
                           (4.70, 0.095, 0.085), (4.86, 0.02, 0.03)]
            b_rings = []
            for st, w, d in blister_sts:
                yy = _y(st)
                xc = fuselage_side_x(yy, zz, sign, offset=0.0)
                b_rings.append([
                    (xc + sign * (0.02 + w * math.cos(math.tau * i / 14)), yy, zz + d * math.sin(math.tau * i / 14))
                    for i in range(14)
                ])
            loft(f"PackageBlister{side}{k}", b_rings, exterior, mats["cowl_flap"],
                 cap_start=True, cap_end=True, split_angle_deg=44.0)
            sy = _y(4.16)
            xb = fuselage_side_x(sy, zz, sign, offset=0.02) + sign * 0.10
            build_m2_gun(
                f"PackageGun{side}{k}",
                (xb, sy, zz),
                (xb + sign * 0.035, _y(3.52), zz - 0.018),
                exterior, mats,
            )
            # Blast tube sleeve around forward barrel exit
            cylinder_between(f"PackageBlastTube{side}{k}", (xb, sy + 0.02, zz),
                             (xb + sign * 0.015, _y(3.88), zz - 0.008), 0.030,
                             exterior, mats["metal_strut"], vertices=10)

    # --- 5. Ventral Crew Escape Hatch Fairing (s = 2.88..3.55, exact side silhouette) ---
    hatch = [(2.88, 0.03, 0.02), (3.00, 0.15, 0.17), (3.20, 0.17, 0.21),
             (3.40, 0.10, 0.12), (3.55, 0.02, 0.02)]
    h_rings = []
    for st, w, d in hatch:
        yy = _y(st)
        bot_h = fuselage_station_at(yy)[2]
        h_rings.append([
            (w * math.cos(math.tau * i / 14), yy, bot_h + 0.01 + d * math.sin(math.tau * i / 14))
            for i in range(14)
        ])
    vh = loft("VentralHatch", h_rings, exterior, mats["airframe"], cap_start=True,
              cap_end=True, split_angle_deg=50.0)
    set_part_tag(vh, 0)

    # --- 6. Astrodome (s = 6.05), DF Loop Fairing (s = 7.20), Radio Mast & Aerial Wires ---
    ay = _y(ASTRODOME_S)
    _, a_top, _, _ = fuselage_station_at(ay)
    a_rings = [
        [(0.19 * math.cos(phi) * math.cos(math.tau * k / 16),
          ay + 0.19 * math.cos(phi) * math.sin(math.tau * k / 16),
          a_top - 0.01 + 0.11 * math.sin(phi))
         for k in range(16)]
        for phi in (0.5 * math.pi * i / 5.0 for i in range(6))
    ]
    loft("AstrodomeGlass", a_rings, exterior, mats["glass_clear"],
         cap_start=False, cap_end=True, split_angle_deg=55.0)
    clean_tube("AstrodomeCollar", a_rings[0] + a_rings[0][:1], 0.013,
               exterior, mats["frame_ext"], sides=6)

    # Dorsal DF loop teardrop housing (s = 7.20)
    df_y = _y(7.20)
    _, df_top, _, _ = fuselage_station_at(df_y)
    cylinder("DfLoopPost", (0.0, df_y, df_top + 0.03), 0.032, 0.085,
             exterior, mats["metal_strut"], vertices=10)
    loft(
        "DfLoopFairing",
        [
            ellipse_y(0.0, _y(sd), df_top + 0.13, rx, rx * 0.65, 16)
            for sd, rx in ((6.98, 0.015), (7.12, 0.098), (7.28, 0.104), (7.46, 0.016))
        ],
        exterior, mats["metal_hub"], cap_start=True, cap_end=True, split_angle_deg=44.0,
    )

    # Radio aerial mast aft of cockpit (s = 3.85), offset starboard (+0.26 m) to clear Bendix dorsal sightline!
    my = _y(3.85)
    mast_x = 0.26
    mast_top = (mast_x, my - 0.10, CANOPY_TOP(my) + 0.34)
    cylinder_between("AntennaMast", (mast_x, my, CANOPY_TOP(my) - 0.04), mast_top,
                     0.014, exterior, mats["dark_ext"], vertices=8)
    for sign, suffix in ((-1.0, "L"), (1.0, "R")):
        fin_anchor = (sign * (TAIL_SPAN_HALF - 0.10), _y(14.38), 2.66)
        clean_tube(
            f"AntennaWire{suffix}",
            [mast_top, (sign * 1.45, _y(8.8), 2.22), fin_anchor],
            0.0042, exterior, mats["dark_ext"], sides=5,
        )

    # Port wing leading-edge pitot tube (chrome probe + strut)
    px = -8.40
    _, _, le_p, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("PitotBase", (px, le_p - 0.04, pz), (px, le_p + 0.12, pz),
                     0.016, exterior, mats["metal_strut"], vertices=8)
    cylinder_between("PitotProbe", (px, le_p + 0.10, pz), (px, le_p + 0.55, pz),
                     0.009, exterior, mats["chrome"], vertices=8)

    # Wingtip navigation lights (port red, starboard green) & white tail nav light
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * (SPAN_HALF - 0.05)
        _, _, tle, tz = wing_planform(tx / SPAN_HALF)
        cylinder(f"NavLight{side}", (tx, tle - 0.08, tz), 0.022, 0.046,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    _, _, _, mid_end = fuselage_station_at(_y(FUSELAGE_END_S))
    tail_nav = cylinder("TailNavLight", (0.0, _y(FUSELAGE_END_S - 0.04), mid_end + 0.16), 0.017, 0.030,
                        exterior, mats["tail_lens"], axis=(0, 1, 0), vertices=8)
    _attach_grouped_local("ExtTailNavLens", [tail_nav], cap_tail, exterior)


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
        print(f"[b25j] baked {out_npy} ({arr.shape})")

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
# Materials & Cockpit-Safe Consolidation
# ---------------------------------------------------------------------------


def create_materials(texture_dir: Path, fast: bool) -> dict[str, bpy.types.Material]:
    paint_path = str(texture_dir / "b25j_paint_albedo.png")
    normal_path = str(texture_dir / "b25j_camo_normal.png")
    orm_path = str(texture_dir / "b25j_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.36, 0.38, 0.39, 1.0]),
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
        material("airframe", (0.36, 0.38, 0.39), roughness=0.65, metallic=0.04)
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
        # Exact material names expected on ExteriorStatic by AircraftVisual.cs & build_b25j_cockpit.py!
        "airframe": skin_mat,
        "glass": material("glass", (0.28, 0.42, 0.46), roughness=0.06, metallic=0.08, alpha=0.28, double_sided=True),
        "frame": material("frame", (0.082, 0.090, 0.074), roughness=0.56, metallic=0.22),
        "dark": material("dark", (0.024, 0.025, 0.026), roughness=0.78, metallic=0.12),
        # Showcase sibling hardware & glazing materials
        "glass_clear": material("optical_glass", (0.36, 0.50, 0.54), roughness=0.05, metallic=0.08, alpha=0.24, double_sided=True),
        "window": material("window", (0.036, 0.056, 0.066), roughness=0.12, metallic=0.14, alpha=0.68, double_sided=True),
        "frame_ext": material("frame_ext", (0.082, 0.090, 0.074), roughness=0.56, metallic=0.24),
        "dark_ext": material("dark_ext", (0.022, 0.023, 0.024), roughness=0.78, metallic=0.14),
        "spinner": material("spinner", (0.055, 0.056, 0.054), roughness=0.44, metallic=0.26),
        "prop_blade": material("prop_blade", (0.022, 0.023, 0.024), roughness=0.40, metallic=0.18),
        "yellow_tip": material("yellow_tip", (0.84, 0.64, 0.10), roughness=0.42, metallic=0.04),
        "cowl_flap": material("cowl_flap", (0.076, 0.084, 0.072), roughness=0.64, metallic=0.24),
        "metal_strut": material("metal_strut", (0.28, 0.30, 0.31), roughness=0.44, metallic=0.66),
        "metal_hub": material("metal_hub", (0.58, 0.60, 0.62), roughness=0.25, metallic=0.86),
        "chrome": material("chrome", (0.84, 0.86, 0.88), roughness=0.10, metallic=0.96),
        "engine_grey": material("engine_grey", (0.24, 0.26, 0.28), roughness=0.52, metallic=0.34),
        "engine_iron": material("engine_iron", (0.066, 0.068, 0.070), roughness=0.55, metallic=0.72),
        "hot_steel": material("hot_steel", (0.14, 0.10, 0.082), roughness=0.48, metallic=0.78),
        "exhaust": material("exhaust", (0.094, 0.065, 0.048), roughness=0.66, metallic=0.48),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.045, 0.048, 0.052), roughness=0.44, metallic=0.82),
        "tyre": material("tyre", (0.026, 0.026, 0.028), roughness=0.88, metallic=0.0),
        "wheel_well": material("wheel_well", (0.19, 0.24, 0.075), roughness=0.68, metallic=0.14, double_sided=True),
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
            "CanopyFrameLegacy", "ExteriorHideCap", "ExteriorTurretYaw", "ExteriorTurretPitch",
        ))
        for part in descendants(obj)
    }

    # 1. ExteriorStatic: MUST start with `Fuselage` (surface 0 = airframe) and contain
    # all static airframe + cockpit greenhouse (`glass`, `frame`, `dark`) meshes!
    ext_static_mats = {mats["airframe"], mats["glass"], mats["frame"], mats["dark"]}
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

    # Route aerial mast & HF wires into ExteriorHardware so thin aerials stay out of side-profile scanning.
    hw_parts = [
        obj for obj in collection_objects(exterior)
        if obj.type == "MESH" and obj not in protected
        and obj.name in ("AntennaMast", "AntennaWireL", "AntennaWireR")
    ]
    if hw_parts:
        ext_hw = join_meshes("ExteriorHardware", hw_parts, exterior) if len(hw_parts) > 1 else hw_parts[0]
        ext_hw.name = "ExteriorHardware"
        protected.add(ext_hw)

    # 2. All remaining external showcase details grouped cleanly per single material
    groups = [
        ("ExteriorGlassClear", mats["glass_clear"]),
        ("ExteriorWindow", mats["window"]),
        ("ExteriorFrame", mats["frame_ext"]),
        ("ExteriorCowlFlap", mats["cowl_flap"]),
        ("ExteriorMetalStrut", mats["metal_strut"]),
        ("ExteriorMetalHub", mats["metal_hub"]),
        ("ExteriorChrome", mats["chrome"]),
        ("ExteriorEngineGrey", mats["engine_grey"]),
        ("ExteriorEngineIron", mats["engine_iron"]),
        ("ExteriorHotSteel", mats["hot_steel"]),
        ("ExteriorExhaust", mats["exhaust"]),
        ("ExteriorExhaustBore", mats["exhaust_bore"]),
        ("ExteriorGunMetal", mats["gun_metal"]),
        ("ExteriorDark", mats["dark_ext"]),
        ("ExteriorWheelWell", mats["wheel_well"]),
        ("ExteriorInterior", mats["interior"]),
        ("ExteriorCockpitDark", mats["cockpit_dark"]),
        ("ExteriorLeather", mats["leather"]),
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
            if any(x0 <= v.co.x <= x1 and y0 <= v.co.y <= y1 and z0 <= v.co.z <= z1 for v in f.verts)
        ]
        if not loc_faces:
            continue
        loc_edges = list({e for f in loc_faces for e in f.edges})
        loc_verts = list({v for f in loc_faces for v in f.verts})
        bmesh.ops.bisect_plane(
            bm, geom=loc_faces + loc_edges + loc_verts, dist=1e-4,
            plane_co=Vector(p_co), plane_no=Vector(p_no),
            use_snap_center=False, clear_outer=False, clear_inner=False,
        )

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
    """Carve exact staggered waist-window openings in `ExteriorStatic` AFTER `atlas_unwrap`
    so 4K UVs stay bit-identical while moving the skin patches into `ExteriorHideCap_waist_l/_r`.
    """
    skin = bpy.data.objects.get("ExteriorStatic")
    if skin is None or skin.type != "MESH":
        return
    specs = (
        (
            "waist_l", "ExtCap_waist_l_skin",
            [((0.0, -2.68, 0.0), (0.0, 1.0, 0.0)), ((0.0, -1.94, 0.0), (0.0, 1.0, 0.0)),
             ((0.0, 0.0, 0.22), (0.0, 0.0, 1.0)), ((0.0, 0.0, 0.78), (0.0, 0.0, 1.0))],
            (-1.05, -0.35, -3.05, -1.55, -0.10, 1.10),
            lambda c: c.x < -0.45 and -2.68 <= c.y <= -1.94 and 0.22 <= c.z <= 0.78,
        ),
        (
            "waist_r", "ExtCap_waist_r_skin",
            [((0.0, -3.08, 0.0), (0.0, 1.0, 0.0)), ((0.0, -2.34, 0.0), (0.0, 1.0, 0.0)),
             ((0.0, 0.0, 0.22), (0.0, 0.0, 1.0)), ((0.0, 0.0, 0.78), (0.0, 0.0, 1.0))],
            (0.35, 1.05, -3.45, -1.95, -0.10, 1.10),
            lambda c: c.x > 0.45 and -3.08 <= c.y <= -2.34 and 0.22 <= c.z <= 0.78,
        ),
    )
    for sid, patch_name, planes, mbox, pred in specs:
        cap = bpy.data.objects.get(f"ExteriorHideCap_{sid}")
        n = _extract_skin_cutout(skin, cap, patch_name, planes, mbox, pred, exterior)
        print(f"[b25j] carved {n} skin faces -> {patch_name} (under ExteriorHideCap_{sid})")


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
    build_surfaces(exterior, mats)
    build_engines(exterior, mats)
    build_gear(exterior, mats)
    build_turrets_guns_and_details(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(5.0), 1.2), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    consolidate(exterior, mats)
    objects = collection_objects(exterior)
    painted = textured_objects(objects, "airframe")

    if not fast:
        # Triangulate only large n-gon end-caps (>4 verts) before atlas_unwrap so
        # smart_project / pack_islands never overlap a giant wing/fuselage cap onto
        # another island, while keeping all cockpit-zone fuselage quads 100% intact!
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

        ao_path = str(textures / "b25j_camo_ao.png")
        reuse_skin = (
            os.getenv("REUSE_EXISTING_SKIN") == "1"
            and all((textures / fn).is_file() for fn in (
                "b25j_paint_albedo.png", "b25j_camo_normal.png", "b25j_camo_orm.png", "b25j_camo_ao.png"
            ))
        )
        if not reuse_skin:
            cache_dir = os.path.expanduser("~/.cache/iron-skies/b25j-exterior-pbr/skin_bake")
            os.makedirs(cache_dir, exist_ok=True)

            bake_atlas_ao(painted, ao_path, size=2048)
            shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
            bake_geometry_buffers(painted, cache_dir, size=4096)

            subprocess.run(
                [
                    "python3",
                    str(Path(__file__).resolve().parent / "build_b25j_skin.py"),
                    cache_dir,
                    str(textures),
                ],
                check=True,
            )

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
        assign_fast_uvs([obj for obj in objects if obj.type == "MESH"])

    carve_station_cutouts(exterior)
    hang_parts(ID)
    objects = collection_objects(exterior)

    for obj in objects:
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["display_name"] = "North American B-25J Mitchell"
    bpy.context.scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    bpy.context.scene["model_variant"] = (
        "B-25J-25-NC / RAF Mitchell Mk III HD358 (NO-J, No. 320 (Dutch) Sqn, 2nd TAF, Feb 1945, Protected ADR-0015)"
    )
    from fix_flap_protrusions import repair_scene as repair_flap_protrusions  # noqa: E402
    repair_flap_protrusions(ID)
    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(source_dir / f"{ID}.blend")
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
