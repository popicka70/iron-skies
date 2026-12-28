"""Build the Martin B-26B-55-MA Marauder (4K PBR showcase exterior, Protected ADR-0015).

Shape sources: `art/aircraft/b26b/profiles.json`, traced from two public-domain US
drawings: the AN 01-35E-2 (1945) general arrangement for the side elevation and the
War Department FM 30-30 (April 1943) B-26B/C recognition card for the plan and front.
Airframe identity: Martin B-26B-55-MA Marauder, serial 42-96142 "Dee-Feater",
codes X2-A, 596th Bomb Squadron / 397th Bomb Group, 9th Air Force, June 1944
(D-Day Invasion Stripes). 100% original geometry & procedural 4K PBR textures via
`build_b26b_skin.py`.

CRITICAL HERO-COCKPIT COMPATIBILITY CONTRACT:
    `b26b_cockpit.glb` is geometry-fitted to `ExteriorStatic` (`canopy_objects`,
    `hull_objects`, `intrusion_objects`), and `AircraftVisual.cs` cuts away the
    bulbous cockpit greenhouse (`glass`, `frame`, `dark`, `airframe` above
    `B26bCockpitSillY`) directly on `ExteriorStatic` when switching to cockpit view.
    Therefore `ExteriorStatic` preserves the exact 28-segment fuselage rings in the
    cockpit zone (`Y in [1.40, 2.56]`), the exact 5-ring `CanopyGlass` dome
    (`Y = 2.15..1.35`, 11 points/ring), `Windscreen`, cockpit frames (`frame`), and
    `CockpitWindow*` (`dark`). Exterior-only flight-deck interior & seated crew are
    placed under `CanopyFrameLegacy`, which `AircraftVisual.cs` automatically hides
    whenever the 3D hero cockpit is active.

Blender frame: +Y nose, +Z up, +X starboard, metres, origin at sim CoG.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b26b.py

Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_b26b.py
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
from exterior_hide_cap import hang_parts  # noqa: E402

# ---------------------------------------------------------------------------
# Dimensions (metres, Blender frame: +Y nose, +Z up, origin at the sim CoG)
# ---------------------------------------------------------------------------

ID = "b26b"
SPAN = 21.641
SPAN_HALF = SPAN / 2.0
LENGTH = 17.726

SPINNER_TIP_Y = 6.70
THRUST_Z = 0.0
BP = Blueprint("b26b", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)
SIDE_DZ = BP.dz


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a side-view profile height (relative to the view centre)."""
    return rel + SIDE_DZ


# Stations (metres aft of the nose tip) from the AN 01-35E-2 side elevation.
NOSE_GLASS_S = 0.90
WINDSCREEN_S = (2.36, 2.78)
CANOPY_REAR_S = 3.95
ASTRODOME_S = 8.55
DORSAL_TURRET_S = 12.05
WAIST_GUN_S = 12.75
FIN_LE_S = 13.88
RUDDER_HINGE_S = 15.44
TAIL_TURRET_S = 17.24
FUSELAGE_END_S = 17.73

# Smooth cigar fuselage curves from USAAF AN 01-35E-2 p. 7 (1945) general arrangement:
# flush flight-deck canopy ahead of propellers (s = 2.30..3.95, y = +4.40..+2.75, roof z = 0.96..1.03),
# full deep circular belly (z = -1.29 m mid-ship, -0.84 m chin at s = 0.90), and smooth aft tail cone
# into the Bell M-6 tail turret.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(0.0), _y(FUSELAGE_END_S + 0.4))],
    anchors=[
        (_y(0.0), 0.02), (_y(0.5), 0.29), (_y(1.0), 0.43),
        (_y(1.5), 0.51), (_y(2.0), 0.56), (_y(2.35), 0.59),
        (_y(2.75), 0.91), (_y(3.20), 0.96), (_y(3.60), 1.00),
        (_y(4.20), 1.03), (_y(5.00), 1.06), (_y(6.20), 1.08),
        (_y(8.00), 1.06), (_y(10.00), 1.01), (_y(11.50), 0.96),
        (_y(13.00), 0.91), (_y(14.00), 0.88),
        (_y(15.0), 0.85), (_y(16.0), 0.82), (_y(16.70), 0.78),
        (_y(17.00), 0.74), (_y(17.24), 0.67), (_y(17.42), 0.52),
        (_y(17.60), 0.35), (_y(FUSELAGE_END_S), 0.19),
    ],
    radius=2,
)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(0.0), _y(FUSELAGE_END_S + 0.4))],
    anchors=[
        (_y(0.0), -0.30), (_y(0.35), -0.64), (_y(0.90), -0.84),
        (_y(1.50), -0.99), (_y(2.20), -1.10), (_y(2.80), -1.17),
        (_y(3.60), -1.23), (_y(4.50), -1.26), (_y(6.30), -1.29),
        (_y(8.50), -1.24), (_y(10.20), -1.16), (_y(11.70), -1.07),
        (_y(13.20), -0.92), (_y(14.70), -0.72), (_y(16.20), -0.49),
        (_y(17.0), -0.36), (_y(17.24), -0.31),
        (_y(17.45), -0.22), (_y(17.60), -0.10), (_y(FUSELAGE_END_S), 0.02),
    ],
    radius=2,
)
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(0.0), _y(FUSELAGE_END_S + 0.4))],
    anchors=[
        (_y(0.0), 0.08), (_y(0.5), 0.53), (_y(1.0), 0.73), (_y(1.5), 0.83),
        (_y(2.0), 0.91), (_y(2.5), 0.98), (_y(3.0), 1.03), (_y(3.5), 1.06),
        (_y(4.0), 1.08), (_y(4.60), 1.08), (_y(10.60), 1.09),
        (_y(11.20), 1.07), (_y(12.0), 1.03), (_y(13.0), 0.96),
        (_y(14.0), 0.85), (_y(15.0), 0.65), (_y(16.0), 0.46),
        (_y(17.0), 0.34), (_y(17.24), 0.29), (_y(17.45), 0.23),
        (_y(17.62), 0.15), (_y(FUSELAGE_END_S), 0.05),
    ],
    radius=2,
)
CANOPY_TOP = Curve([
    (_y(2.36), 0.585), (_y(2.78), 0.960), (_y(3.23), 0.985),
    (_y(3.53), 1.015), (_y(3.95), 1.025), (_y(4.10), 1.030),
])

# Must stay 28 to match exact ExteriorStatic fuselage ring meridians in b26b_cockpit.glb & AircraftVisual.cs!
FUSELAGE_SEGMENTS = 28

# Wing planform: true straight tapered Martin B-26B LE & TE + smooth C1 elliptical tip
# (AN 01-35E-2 71 ft span, 658 ft^2 gross area, zero spanwise edge ripple).
WING_ROOT_X = 0.10
WING_TIP_START_X = 10.05


def _straight_wing_stations() -> list[tuple[float, float, float]]:
    pts: list[tuple[float, float, float]] = []
    for x in (0.10, 1.20, 2.40, 3.34, 4.50, 6.00, 7.50, 9.00, WING_TIP_START_X):
        pts.append((x, 5.595 + 0.1395 * x, 9.780 - 0.1115 * x))
    le0 = 5.595 + 0.1395 * WING_TIP_START_X
    te0 = 9.780 - 0.1115 * WING_TIP_START_X
    mid0 = 0.5 * (le0 + te0)
    half0 = 0.5 * (te0 - le0)
    # Keep tip midline sweeping gently aft along the wing mean line so the LE never bulges forward!
    mid1 = mid0 + 0.08
    for u in (0.25, 0.48, 0.68, 0.83, 0.93, 0.985, 1.0):
        x = WING_TIP_START_X + (SPAN_HALF - WING_TIP_START_X) * u
        mid = mid0 + (mid1 - mid0) * u
        hc = half0 * math.sqrt(max(0.0, 1.0 - u * u))
        pts.append((x, mid - hc, mid + hc))
    return pts


WING_STATIONS_S = _straight_wing_stations()
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S], WING_ROOT_X, SPAN_HALF)
WING_ROOT_Z = 0.45  # True shoulder-wing placement per AN 01-35E-2
WING_BREAK_X = 3.55
WING_DIHEDRAL = math.radians(2.6)
WING_ROOT_THICKNESS = 0.14
WING_TIP_THICKNESS = 0.10
WING_CAMBER = 0.02

# Horizontal tailplane (straight taper + smooth rounded tip)
TAIL_ROOT_X = 0.68
_TAIL_STATIONS = [
    (0.68, _y(14.62), _y(16.62)),
    (1.50, _y(14.76), _y(16.54)),
    (2.40, _y(14.92), _y(16.45)),
    (3.30, _y(15.08), _y(16.36)),
    (3.63, _y(15.16), _y(16.28)),
    (3.84, _y(15.30), _y(16.12)),
    (3.98, _y(15.48), _y(15.92)),
    (4.04, _y(15.65), _y(15.75)),
]
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z = 0.72
TAIL_DIHEDRAL = math.radians(8.0)
TAIL_THICKNESS = 0.09

# Twin Pratt & Whitney R-2800-43 Double Wasp nacelles & Curtiss Electric 4-blade props
# Exact AN 01-35E-2 positions (131.5 in = 3.34 m track, thrust z = +0.13 m, prop y = +2.92 m).
NACELLE_X = 3.34
NACELLE_Z = 0.13
NACELLE_FRONT_S = 4.10
NACELLE_REAR_S = 10.55
NACELLE_RADIUS = 0.78
SPINNER_TIP_S = 3.70
PROP_S = 3.78
PROP_RADIUS = 4.11 / 2.0  # 2.055 m (13 ft 6 in Curtiss Electric)

# Tricycle undercarriage (base placeholder; replaced by real Spec 0136 gear in build_gear.py)
MAIN_WHEEL_S = 7.76
MAIN_WHEEL_RADIUS = 0.635
NOSE_WHEEL_S = 1.60
NOSE_WHEEL_RADIUS = 0.42
GROUND_Z = -2.30
MAIN_LEG_X = 3.34
MAIN_AXLE_Z = GROUND_Z + MAIN_WHEEL_RADIUS
NOSE_AXLE_Z = GROUND_Z + NOSE_WHEEL_RADIUS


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
        obj.parent = parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_basis = Matrix.Identity(4)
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
        4 = Vertical Fin
        5 = Control Surfaces (Flaps, Ailerons, Elevators, Rudder)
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
    mid = bottom + 0.48 * (top - bottom)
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
        n_upper=2.4,
        n_lower=2.3,
    )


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


def fuselage_surface_point(y: float, angle: float, offset: float = 0.0):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.4 if sn >= 0.0 else 2.3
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


def build_fuselage_and_cockpit(exterior, mats):
    """Build authentic 2.01 m diameter B-26B fuselage (`ExteriorStatic` with physical
    flight-deck cutout & zippered `CanopySillDeck`), continuous watertight wrap-around
    `CanopyGlass` (`ExteriorGlass`), external mullions (`ExteriorCockpitFrame`),
    clear bombardier nose with Norden M-9 & .50 gun, and exterior `CanopyFrameLegacy`.
    """
    all_sts = stations(0.02, FUSELAGE_END_S, 0.22)
    extra_sts = (2.05, 2.15, 2.30, 2.48, 2.66, 2.82, 3.05, 3.35, 3.65, 3.95, 4.05, 16.80, 17.02, 17.14, TAIL_TURRET_S)
    body_sts = sorted(
        {st for st in all_sts if 0.89 <= st <= TAIL_TURRET_S and min(abs(st - e) for e in extra_sts) >= 0.05}
        | set(extra_sts)
    )
    rings = [section_ring(_y(st)) for st in body_sts]
    fuse = loft("Fuselage", rings, exterior, mats["airframe"],
                cap_start=True, cap_end=False, split_angle_deg=32.0)

    # Carve physical flight-deck greenhouse opening ahead of props (`s in [2.30, 3.95]`, `z >= 0.54`)
    bm = bmesh.new()
    bm.from_mesh(fuse.data)
    to_delete = [
        f for f in bm.faces
        if 2.30 <= (SPINNER_TIP_Y - f.calc_center_median().y) <= 3.95
        and f.calc_center_median().z >= 0.540
    ]
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")

    cutout_edges = [
        e for e in bm.edges
        if len(e.link_faces) == 1
        and 2.20 <= SPINNER_TIP_Y - 0.5 * (e.verts[0].co.y + e.verts[1].co.y) <= 4.05
        and 0.5 * (e.verts[0].co.z + e.verts[1].co.z) >= 0.30
    ]
    cutout_adj: dict[int, list[bmesh.types.BMVert]] = {}
    for e in cutout_edges:
        v0, v1 = e.verts[0], e.verts[1]
        cutout_adj.setdefault(v0.index, []).append(v1)
        cutout_adj.setdefault(v1.index, []).append(v0)
    if len(cutout_edges) < 16 or any(len(nbrs) != 2 for nbrs in cutout_adj.values()):
        raise RuntimeError(f"Expected single closed B-26B cutout boundary loop, got {len(cutout_edges)} edges")
    bm_vert_by_idx = {v.index: v for e in cutout_edges for v in e.verts}
    start_idx = next(iter(cutout_adj))
    fuse_cutout_loop: list[tuple[float, float, float]] = []
    prev_idx, cur_idx = -1, start_idx
    for _ in range(len(cutout_adj)):
        fuse_cutout_loop.append(tuple(bm_vert_by_idx[cur_idx].co))
        n0, n1 = cutout_adj[cur_idx]
        nxt_idx = n1.index if n0.index == prev_idx else n0.index
        prev_idx, cur_idx = cur_idx, nxt_idx
    if cur_idx != start_idx or len(fuse_cutout_loop) != len(cutout_adj):
        raise RuntimeError("B-26B flight-deck cutout boundary loop disconnected")

    bm.to_mesh(fuse.data)
    bm.free()
    set_part_tag(fuse, 0)

    # Watertight forward/aft cabin bulkheads strictly outside hero intrusion_box
    _, top_n, bot_n, _ = fuselage_station_at(_y(2.05))
    nose_seal = inset_bulkhead("NoseSealBulkhead", 2.05, bot_n + 0.01, top_n - 0.005, 0.002, exterior, mats["airframe"])
    if nose_seal is not None:
        set_part_tag(nose_seal, 0)
    _, top_a, bot_a, _ = fuselage_station_at(_y(4.05))
    aft_seal = inset_bulkhead("AftCabinSealBulkhead", 4.05, bot_a + 0.01, top_a - 0.005, 0.002, exterior, mats["airframe"])
    if aft_seal is not None:
        set_part_tag(aft_seal, 0)

    # Continuous, welded, flush wrap-around Martin B-26B greenhouse (`CanopyGlass`, zero centerline gap)
    # Positioned ahead of the propellers (y = 2.75..4.34, flush cigar roof z = 0.96..1.025) per AN 01-35E-2.
    n_half = 12

    def _smooth_arch(x_end: float, y_end: float, y_mid: float,
                     z_end: float, z_mid: float, py: float, pz: float):
        pts = []
        for k in range(-n_half, n_half + 1):
            u = math.sin((math.pi * 0.5) * (k / n_half))
            au = abs(u)
            pts.append((
                u * x_end,
                y_mid - (y_mid - y_end) * (au ** py),
                z_mid - (z_mid - z_end) * (au ** pz),
            ))
        return pts

    ws_foot = _smooth_arch(0.815, 4.020, 4.340, 0.545, 0.585, py=2.8, pz=2.8)
    ws_top = _smooth_arch(0.740, 3.760, 3.920, 0.840, 0.960, py=2.8, pz=3.8)
    sill_376_l = (-0.825, 3.760, 0.545)
    sill_376_r = (0.825, 3.760, 0.545)
    c_rings = [
        [sill_376_l] + ws_top + [sill_376_r],
        [(-0.845, 3.470, 0.545)] + _smooth_arch(0.750, 3.470, 3.470, 0.855, 0.985, py=2.8, pz=3.8) + [(0.845, 3.470, 0.545)],
        [(-0.860, 3.170, 0.545)] + _smooth_arch(0.750, 3.170, 3.170, 0.865, 1.015, py=2.8, pz=3.8) + [(0.860, 3.170, 0.545)],
        [(-0.875, 2.750, 0.545)] + _smooth_arch(0.740, 2.750, 2.750, 0.870, 1.025, py=2.8, pz=3.8) + [(0.875, 2.750, 0.545)],
    ]
    cg_verts: list[tuple[float, float, float]] = []
    cg_faces: list[tuple[int, ...]] = []

    def _add_cg_poly(pts):
        base = len(cg_verts)
        cg_verts.extend(pts)
        cg_faces.append(tuple(range(base, base + len(pts))))

    for k in range(len(ws_foot) - 1):
        _add_cg_poly((ws_foot[k], ws_foot[k + 1], ws_top[k + 1], ws_top[k]))
    _add_cg_poly((sill_376_l, ws_foot[0], ws_top[0]))
    _add_cg_poly((ws_foot[-1], sill_376_r, ws_top[-1]))
    for r_idx in range(len(c_rings) - 1):
        r0, r1 = c_rings[r_idx], c_rings[r_idx + 1]
        for j in range(len(r0) - 1):
            _add_cg_poly((r0[j + 1], r0[j], r1[j], r1[j + 1]))

    canopy_glass = mesh_object("CanopyGlass", cg_verts, cg_faces, exterior, mats["glass"],
                               smooth=True, split_angle_deg=42.0)
    bm_g = bmesh.new()
    bm_g.from_mesh(canopy_glass.data)
    bmesh.ops.remove_doubles(bm_g, verts=bm_g.verts, dist=0.001)
    bmesh.ops.recalc_face_normals(bm_g, faces=bm_g.faces)
    bm_g.to_mesh(canopy_glass.data)
    bm_g.free()

    # Zippered watertight CanopySillDeck closing every Fuselage cutout edge to CanopyGlass perimeter
    sill_tuck = 0.004
    glass_loop = (
        [(p[0], p[1], p[2] + sill_tuck) for p in [c_rings[-1][0], c_rings[-2][0], c_rings[-3][0], c_rings[0][0]]]
        + [(p[0], p[1], p[2] + sill_tuck) for p in ws_foot]
        + [(p[0], p[1], p[2] + sill_tuck) for p in [c_rings[0][-1], c_rings[1][-1], c_rings[2][-1], c_rings[3][-1]]]
        + [(p[0], p[1], p[2] - sill_tuck) for p in reversed(c_rings[-1][1:-1])]
    )
    g_vecs = [Vector(p) for p in glass_loop]
    ng = len(g_vecs)
    g_cum = [0.0]
    for gi in range(ng):
        g_cum.append(g_cum[-1] + (g_vecs[(gi + 1) % ng] - g_vecs[gi]).length)
    g_len = g_cum[-1]

    def _proj_glass(pt_t: tuple[float, float, float]) -> tuple[tuple[float, float, float], float]:
        pv = Vector(pt_t)
        bd2, bq, bu = float("inf"), g_vecs[0], 0.0
        for gi in range(ng):
            a, b = g_vecs[gi], g_vecs[(gi + 1) % ng]
            ab = b - a
            ab2 = ab.length_squared
            t = 0.0 if ab2 < 1e-12 else max(0.0, min(1.0, (pv - a).dot(ab) / ab2))
            q = a + ab * t
            d2 = (pv - q).length_squared
            if d2 < bd2:
                bd2, bq, bu = d2, q, g_cum[gi] + t * (g_cum[gi + 1] - g_cum[gi])
        return tuple(bq), bu % g_len

    proj = [_proj_glass(p) for p in fuse_cutout_loop]
    def _cdelta(u0: float, u1: float) -> float:
        d = (u1 - u0) % g_len
        return d - g_len if d > 0.5 * g_len else d

    if sum(_cdelta(proj[i][1], proj[(i + 1) % len(proj)][1]) for i in range(len(proj))) < 0.0:
        fuse_cutout_loop.reverse()
        proj.reverse()

    nf = len(fuse_cutout_loop)
    u_unwrap = [proj[0][1]]
    for i in range(1, nf):
        du = (proj[i][1] - u_unwrap[-1]) % g_len
        if du > 0.5 * g_len:
            du = 0.0
        u_unwrap.append(u_unwrap[-1] + du)
    for i in range(nf):
        if u_unwrap[i] > u_unwrap[0] + g_len:
            u_unwrap[i] = u_unwrap[0] + g_len

    def _eval_glass_u(u_val: float) -> tuple[float, float, float]:
        uw = u_val % g_len
        for gi in range(ng):
            if g_cum[gi] <= uw <= g_cum[gi + 1] + 1e-9:
                t = max(0.0, min(1.0, (uw - g_cum[gi]) / max(1e-9, g_cum[gi + 1] - g_cum[gi])))
                return tuple(g_vecs[gi] + (g_vecs[(gi + 1) % ng] - g_vecs[gi]) * t)
        return glass_loop[0]

    q_pts = [_eval_glass_u(u) for u in u_unwrap]
    sd_verts = list(fuse_cutout_loop) + q_pts + glass_loop
    q_base = len(fuse_cutout_loop)
    g_base = q_base + len(q_pts)
    sd_faces: list[tuple[int, ...]] = []
    for i in range(nf):
        nxt = (i + 1) % nf
        u0 = u_unwrap[i]
        u1 = u_unwrap[nxt] if nxt > 0 else u_unwrap[0] + g_len
        chain = [q_base + i]
        for turn_off in (0.0, g_len, 2.0 * g_len):
            for gi in range(ng):
                gu = g_cum[gi] + turn_off
                if u0 + 1e-5 < gu < u1 - 1e-5:
                    chain.append(g_base + gi)
        chain.append(q_base + nxt)
        filtered = [chain[0]]
        for idx_c in chain[1:]:
            if (Vector(sd_verts[idx_c]) - Vector(sd_verts[filtered[-1]])).length > 1e-5:
                filtered.append(idx_c)
        if len(filtered) == 1:
            sd_faces.append((i, nxt, filtered[0]))
        elif len(filtered) == 2:
            sd_faces.append((i, nxt, filtered[1], filtered[0]))
        else:
            sd_faces.append((i, nxt, filtered[-1]))
            for k in range(len(filtered) - 1, 0, -1):
                sd_faces.append((i, filtered[k], filtered[k - 1]))

    sill_deck = mesh_object("CanopySillDeck", sd_verts, sd_faces, exterior, mats["airframe"], smooth=False)
    bm_sd = bmesh.new()
    bm_sd.from_mesh(sill_deck.data)
    bm_sd.normal_update()
    cockpit_ctr = Vector((0.0, 3.47, 0.15))
    for f in bm_sd.faces:
        out_vec = f.calc_center_median() - cockpit_ctr
        if out_vec.length > 1e-4 and f.normal.dot(out_vec) < 0.0:
            f.normal_flip()
    bm_sd.normal_update()
    bm_sd.to_mesh(sill_deck.data)
    bm_sd.free()
    set_part_tag(sill_deck, 0)

    # Exterior cockpit framing (`ExteriorCockpitFrame`, mats["frame"])
    # Real B-26B wraparound Plexiglas is unbroken from Centre post to outboard Corner A-pillars
    # (no SideL/R posts, no forward mid-bow CanopyBow1 at Y=2.050).
    clean_tube("WindscreenSill", [r[0] for r in reversed(c_rings[1:])] + ws_foot + [r[-1] for r in c_rings[1:]],
               0.015, exterior, mats["frame"], sides=6)
    clean_tube("WindscreenHeader", ws_top, 0.016, exterior, mats["frame"], sides=6)
    for label, idx in (("Centre", n_half), ("CornerL", 0), ("CornerR", 2 * n_half)):
        clean_tube(f"WindscreenPost{label}", [ws_foot[idx], ws_top[idx]], 0.015, exterior, mats["frame"], sides=6)
    for ri, r in enumerate(c_rings[2:], start=2):
        clean_tube(f"CanopyBow{ri}", r, 0.015, exterior, mats["frame"], sides=6)
    for ci, idx in enumerate((1, n_half + 1, 2 * n_half + 1)):
        clean_tube(f"CanopySpine{ci}", [r[idx] for r in c_rings], 0.014, exterior, mats["frame"], sides=6)

    # 3. Exterior-Only Flight-Deck Interior & Seated 9th AF Pilot / Co-Pilot
    build_exterior_flight_deck(exterior, mats)

    # 4. Glazed Plexiglas Bombardier Nose + Norden M-9 Bombsight + .50 Nose Gun
    build_bombardier_nose(exterior, mats)


def build_exterior_flight_deck(exterior, mats):
    """Exterior-view flight-deck interior & seated USAAF 9th AF crew under `CanopyFrameLegacy`.

    `AircraftVisual.cs` sets `_legacyCanopyFrame.Visible = !HasActiveHeroCockpit`,
    so these meshes read clearly through the canopy in external/gallery views while
    vanishing 100% in first-person hero cockpit view and never touching `ExteriorStatic`.
    """
    legacy = empty("CanopyFrameLegacy", (0.0, 3.22, 0.60), exterior)
    parts_by_mat: dict[str, list[bpy.types.Object]] = {
        "ExtCockpitInterior": [],
        "ExtCockpitDark": [],
        "ExtCockpitLeather": [],
        "ExtPilotJacket": [],
        "ExtPilotMaeWest": [],
        "ExtPilotSkin": [],
    }

    # Instrument panel, glare shield & dual throttle pedestal visible through windscreen
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtGlareShield", (-0.12, 3.80, 0.695), (0.86, 0.22, 0.040), exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtInstPanel", (-0.12, 3.82, 0.575), (0.90, 0.12, 0.22), exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtPedestal", (0.0, 3.50, 0.375), (0.18, 0.30, 0.56), exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitInterior"].append(
        box("ExtAftBulk", (0.0, 2.80, 0.575), (1.02, 0.05, 0.42), exterior, mats["interior"])
    )

    # Side-by-side Pilot (-0.27 m) & Co-Pilot (+0.27 m) tucked aft at py = 3.02 cleanly inside CanopyGlass
    for sx, role in ((-0.27, "Pilot"), (0.27, "CoPilot")):
        py = 3.02
        sz = 0.255
        parts_by_mat["ExtCockpitInterior"].append(
            box(f"Ext{role}SeatBack", (sx, py - 0.14, sz + 0.24), (0.34, 0.05, 0.42), exterior, mats["interior"])
        )
        # Control column & Martin open-top yoke
        parts_by_mat["ExtCockpitDark"].append(
            box(f"Ext{role}Yoke", (sx, py + 0.26, sz + 0.32), (0.24, 0.025, 0.025), exterior, mats["cockpit_dark"])
        )
        # Seated USAAF 9th AF crew (A-2 jacket, yellow Mae West, Type B helmet & goggles)
        parts_by_mat["ExtPilotJacket"].append(
            box(f"Ext{role}Torso", (sx, py, sz + 0.24), (0.26, 0.17, 0.26), exterior, mats["pilot_jacket"])
        )
        parts_by_mat["ExtPilotJacket"].append(
            box(f"Ext{role}Shoulders", (sx, py + 0.01, sz + 0.36), (0.34, 0.15, 0.09), exterior, mats["pilot_jacket"])
        )
        parts_by_mat["ExtPilotMaeWest"].append(
            box(f"Ext{role}MaeWest", (sx, py + 0.03, sz + 0.39), (0.21, 0.16, 0.055), exterior, mats["pilot_mae_west"])
        )
        parts_by_mat["ExtPilotSkin"].append(
            cylinder(f"Ext{role}Neck", (sx, py + 0.02, sz + 0.44), 0.044, 0.055,
                     exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8)
        )
        head_rings = [
            [(sx + rx * math.cos(a), py + 0.03 + ry * math.sin(a), sz + dz)
             for a in (math.tau * i / 12 for i in range(12))]
            for dz, rx, ry in (
                (0.45, 0.062, 0.070),
                (0.50, 0.086, 0.096),
                (0.55, 0.082, 0.090),
                (0.585, 0.042, 0.048),
            )
        ]
        parts_by_mat["ExtCockpitLeather"].append(
            loft(f"Ext{role}Helmet", head_rings, exterior, mats["leather"],
                 cap_start=True, cap_end=True, split_angle_deg=45.0)
        )
        parts_by_mat["ExtCockpitDark"].append(
            box(f"Ext{role}Goggles", (sx, py + 0.122, sz + 0.52), (0.10, 0.024, 0.034), exterior, mats["cockpit_dark"])
        )

    for group_name, parts in parts_by_mat.items():
        if parts:
            parent_keep(maybe_join(group_name, parts, exterior), legacy)


def build_bombardier_nose(exterior, mats):
    """Clear glazed Plexiglas bombardier nose (s = 0.02..0.90) with multi-pane
    framing, flat optical bomb-aiming window, ANA 611 Interior Green floor,
    bombardier kneeling pad, lowered Norden M-9 bombsight & articulated flexible .50-cal M2 nose gun.
    """
    cap_bomb = empty("ExteriorHideCap_bombardier", (0.0, 6.15, 0.06), exterior)
    before_bomb = set(collection_objects(exterior))

    # Open-center nose crawlway collar ring at s = 0.885 (never seals off flexible nose-gunner view!)
    y_aft = _y(0.885)
    _, top_a, bot_a, mid_a = fuselage_station_at(y_aft)
    aft_ring_pts = [fuselage_surface_point(y_aft, i * math.tau / 28, offset=-0.025) for i in range(28)]
    clean_tube("NoseRearBulkheadRing", aft_ring_pts + aft_ring_pts[:1], 0.028, exterior, mats["cockpit_dark"], sides=6)

    # Tapered ANA 611 Interior Green bombardier floor strictly inside curved nose
    floor_rings = []
    for s_f in (0.30, 0.55, 0.88):
        yf = _y(s_f)
        wf, _, bot_f, mid_f = fuselage_station_at(yf)
        zf_top = bot_f + 0.16
        zf_bot = zf_top - 0.035
        hw = max(0.14, wf * 0.58 - 0.05)
        floor_rings.append([(-hw, yf, zf_top), (hw, yf, zf_top), (hw, yf, zf_bot), (-hw, yf, zf_bot)])
    loft("BombardierFloor", floor_rings, exterior, mats["interior"],
         cap_start=True, cap_end=True, split_angle_deg=40.0)
    # Brown leather bombardier kneeling cushion & side bomb-release boxes
    box("BombardierPad", (0.0, _y(0.68), bot_a + 0.21), (0.34, 0.36, 0.045),
        exterior, mats["leather"])
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        box(f"NoseConsole{side}", (sign * 0.42, _y(0.72), mid_a - 0.14), (0.10, 0.30, 0.18),
            exterior, mats["cockpit_dark"])

    # Norden M-9 bombsight tucked low over optical panel (clears nose gunner sightline!)
    y_norden = _y(0.38)
    _, _, bot_n, mid_n = fuselage_station_at(y_norden)
    n_dz = -0.14
    cylinder("NordenPost", (0.0, y_norden, bot_n + 0.18), 0.018, 0.14,
             exterior, mats["metal_strut"], vertices=8)
    box("NordenStabilizer", (0.0, y_norden + 0.04, mid_n - 0.04 + n_dz), (0.14, 0.15, 0.10),
        exterior, mats["cockpit_dark"])
    box("NordenSightHead", (0.0, y_norden + 0.08, mid_n + 0.04 + n_dz), (0.11, 0.12, 0.09),
        exterior, mats["metal_hub"])
    cylinder("NordenTelescope", (0.0, y_norden + 0.15, mid_n + 0.04 + n_dz), 0.022, 0.09,
             exterior, mats["cockpit_dark"], axis=(0, 1, 0), vertices=10)

    # Clear blown Plexiglas bombardier nose cone (exact section_ring envelope!)
    nose_sts = [0.02, 0.08, 0.18, 0.32, 0.48, 0.68, 0.894]
    nose_rings = [section_ring(_y(st), 1.005, count=28) for st in nose_sts]
    loft("NoseGlazing", nose_rings, exterior, mats["glass_clear"],
         cap_start=True, cap_end=False, split_angle_deg=55.0)

    # Crisp multi-pane structural glazing collar, mid bow & 4 converging ribs
    clean_tube("NoseCollarAft", nose_rings[-1] + nose_rings[-1][:1], 0.016,
               exterior, mats["frame_ext"], sides=6)
    clean_tube("NoseBowMid", nose_rings[4] + nose_rings[4][:1], 0.0085,
               exterior, mats["frame_ext"], sides=6)
    for k in (3, 11, 17, 25):
        pts = [ring[k] for ring in nose_rings[1:]]
        clean_tube(f"NoseRib{k}", pts, 0.0075, exterior, mats["frame_ext"], sides=5)

    # Flat circular optical bomb-aiming window pane at the nose tip
    y_opt = _y(0.055)
    _, _, _, mid_opt = fuselage_station_at(y_opt)
    opt_pts = [
        (0.115 * math.cos(a), y_opt + 0.012, mid_opt + 0.02 + 0.110 * math.sin(a))
        for a in (math.tau * i / 18 for i in range(18))
    ]
    mesh_object("OpticalPanel", opt_pts, [tuple(range(len(opt_pts)))],
                exterior, mats["glass_clear"], smooth=False)
    clean_tube("OpticalPanelFrame", opt_pts + opt_pts[:1], 0.012, exterior, mats["frame_ext"], sides=6)

    bomb_parts = [o for o in collection_objects(exterior) if o not in before_bomb and o.type == "MESH"]
    _attach_grouped_local("ExtBombardierNose", bomb_parts, cap_bomb, exterior)

    # Articulated flexible .50-cal M2 nose gun (child of ExteriorHideCap_bombardier)
    _cap_nose, _yaw_nose, pitch_nose = _create_ext_turret(
        "nose", (0.0, 5.94, -0.11), rest_az_deg=0.0, rest_el_deg=0.0,
        collection=exterior, parent=cap_bomb,
    )
    before_nose = set(collection_objects(exterior))
    ny = _y(0.62)
    _, _, _, mid_g = fuselage_station_at(ny)
    build_m2_gun("NoseGun", (0.0, ny, mid_g - 0.09), (0.0, _y(0.02), mid_g - 0.09), exterior, mats)
    cylinder("NoseGunBallMount", (0.0, _y(0.10), mid_g - 0.09), 0.048, 0.036,
             exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=12)
    nose_gun_parts = [o for o in collection_objects(exterior) if o not in before_nose and o.type == "MESH"]
    _attach_grouped_local("ExtNoseGun", nose_gun_parts, pitch_nose, exterior)


# ---------------------------------------------------------------------------
# Wings, Tailplane, Fin & Cleanly Separated Control Surfaces (Zero Z-Fighting)
# ---------------------------------------------------------------------------


def wing_z(x: float) -> float:
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_BREAK_X)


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
    twist = math.radians(-1.2) * (abs(t) ** 1.4)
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


def build_surfaces(exterior, mats):
    """Build fixed wing, tailplane & vertical fin cleanly separated from control surfaces
    (AileronL/R, FlapL/R, ElevatorL/R, Rudder) with physical 6-8 mm hinge gaps,
    under-wing hinge brackets, and leading-edge landing lights.
    """
    mat = mats["airframe"]

    # Center wing carry-through & full-chord wing-root zone (out to |x| = 1.36 m, matching root fillet)
    # Fixed wing main box stops at chord 0.736 across flap/aileron span [t_root..0.950] -> zero overlap!
    t_root_end = 1.36 / SPAN_HALF
    center_ts = [-t_root_end, -0.06, 0.0, 0.06, t_root_end]
    w_ctr = loft("WingCenter", [wing_section_loop(t, 0.0, 1.0, 14) for t in center_ts],
                 exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    set_part_tag(w_ctr, 1)

    t_nac_in = 2.74 / SPAN_HALF   # inboard nacelle flank at flap hinge
    t_nac_out = 3.94 / SPAN_HALF  # outboard nacelle flank at flap hinge
    t_flap_in = 1.375 / SPAN_HALF
    t_flap_out = 0.579
    t_ail_in = 0.581
    t_ail_out = 0.949

    for sign, side in ((-1.0, "L"), (1.0, "R")):
        # Fixed leading-edge + torsion-box wing (t_root_end .. 0.950, chord 0.0 .. 0.736)
        box_ts = [sign * (t_root_end + (0.950 - t_root_end) * i / 36.0) for i in range(37)]
        box_ts = sorted(
            set(box_ts + [sign * t_nac_in, sign * (NACELLE_X / SPAN_HALF), sign * (WING_BREAK_X / SPAN_HALF),
                          sign * t_nac_out, sign * t_flap_out, sign * t_ail_in]),
            reverse=(sign < 0),
        )
        w_box = loft(f"WingFixed{side}", [wing_section_loop(t, 0.0, 0.736, 13) for t in box_ts],
                     exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_box, 1)

        # Continuous fixed wing trailing-edge bridge across the nacelle flanks (zero TE notch at nacelles!)
        # Build_gear.py's main-well `clear` pass cleanly trims the inner nacelle bay over the stowed wheel.
        nac_te_ts = [sign * (t_nac_in + (t_nac_out - t_nac_in) * i / 8.0) for i in range(9)]
        if sign < 0:
            nac_te_ts = list(reversed(nac_te_ts))
        w_nac_te = loft(f"WingNacelleTE{side}", [wing_section_loop(t, 0.730, 1.0, 8) for t in nac_te_ts],
                        exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_nac_te, 1)

        # Smooth rounded elliptical wingtip beyond aileron (0.950 .. 1.000, full chord)
        tip_ts = [sign * t for t in (0.950, 0.962, 0.974, 0.984, 0.992, 0.997, 1.000)]
        if sign < 0:
            tip_ts = list(reversed(tip_ts))
        w_tip = loft(f"WingTip{side}", [wing_section_loop(t, 0.0, 1.0, 18) for t in tip_ts],
                     exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_tip, 1)

        # Smooth sculpted shoulder-wing root fillet hugging the true circular fuselage hull (out to |x|=1.36)
        fillet_rings = []
        t_out = sign * t_root_end
        for cf in (0.02, 0.08, 0.18, 0.32, 0.50, 0.68, 0.84, 0.94, 0.99):
            p_u_out = wing_point(t_out, cf, True)
            p_l_out = wing_point(t_out, cf, False)
            y_u, y_l = p_u_out[1], p_l_out[1]
            # Taper fillet flare gently to zero at leading & trailing edges
            flare = math.sin(math.pi * max(0.0, min(1.0, cf))) ** 0.7
            zu_in = p_u_out[2] + 0.095 * flare
            zl_in = p_l_out[2] - 0.085 * flare
            xu_in = fuselage_side_x(y_u, zu_in, sign, offset=-0.028)
            xl_in = fuselage_side_x(y_l, zl_in, sign, offset=-0.028)
            # Smooth concave 3-step upper and lower root transition
            xu_m1 = xu_in + 0.35 * (p_u_out[0] - xu_in)
            zu_m1 = p_u_out[2] + 0.036 * flare
            xu_m2 = xu_in + 0.70 * (p_u_out[0] - xu_in)
            zu_m2 = p_u_out[2] + 0.010 * flare
            xl_m1 = xl_in + 0.35 * (p_l_out[0] - xl_in)
            zl_m1 = p_l_out[2] - 0.032 * flare
            xl_m2 = xl_in + 0.70 * (p_l_out[0] - xl_in)
            zl_m2 = p_l_out[2] - 0.008 * flare
            ring = [
                (xu_in, y_u, zu_in),
                (xu_m1, y_u, zu_m1),
                (xu_m2, y_u, zu_m2),
                (p_u_out[0], y_u, p_u_out[2] + 0.002),
                (p_l_out[0], y_l, p_l_out[2] - 0.002),
                (xl_m2, y_l, zl_m2),
                (xl_m1, y_l, zl_m1),
                (xl_in, y_l, zl_in),
            ]
            if sign < 0:
                ring = list(reversed(ring))
            fillet_rings.append(ring)
        fillet = loft(f"WingRootFillet{side}", fillet_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(fillet, 6)

        # Two-segment slotted Flap (inboard & outboard of nacelle, joined cleanly into FlapL/R at hinge pivot!)
        flap_mid_t = sign * 0.5 * (t_flap_in + t_flap_out)
        x_fmid, chord_fmid, le_fmid, z_fmid = wing_planform(flap_mid_t)
        flap_hinge = (x_fmid, le_fmid - 0.74 * chord_fmid, z_fmid)
        flap_segs = []
        for seg_idx, (ta, tb) in enumerate(((t_flap_in, t_nac_in - 0.0012), (t_nac_out + 0.0012, t_flap_out))):
            st0, st1 = (sign * tb, sign * ta) if sign < 0 else (sign * ta, sign * tb)
            seg_rings = []
            for i in range(9):
                t = st0 + (st1 - st0) * i / 8.0
                # Build in world coords first; shift into hinge-local space ONCE after join_meshes!
                seg_rings.append(wing_section_loop(t, 0.740, 1.0, 7))
            seg_obj = loft(f"Flap{side}_seg{seg_idx}", seg_rings, exterior, mat,
                           cap_start=True, cap_end=True, split_angle_deg=32.0)
            flap_segs.append(seg_obj)
        flap_ctrl = join_meshes(f"Flap{side}", flap_segs, exterior)
        flap_ctrl.data.transform(Matrix.Translation((-flap_hinge[0], -flap_hinge[1], -flap_hinge[2])))
        flap_ctrl.location = flap_hinge
        set_part_tag(flap_ctrl, 5)

        # Cleanly separated Aileron (0.581..0.949, chord 0.740..1.0, crisp 2 cm slit from Flap & 1 cm from Tip)
        st0, st1 = (sign * t_ail_out, sign * t_ail_in) if sign < 0 else (sign * t_ail_in, sign * t_ail_out)
        t_mid = 0.5 * (st0 + st1)
        x_mid, chord_mid, le_mid, z_mid = wing_planform(t_mid)
        hinge = (x_mid, le_mid - 0.74 * chord_mid, z_mid)
        c_rings = []
        for i in range(11):
            t = st0 + (st1 - st0) * i / 10.0
            loop = wing_section_loop(t, 0.740, 1.0, 7)
            c_rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in loop])
        ctrl = loft(f"Aileron{side}", c_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        ctrl.location = hinge
        set_part_tag(ctrl, 5)

        # Under-wing aerodynamic flap & aileron hinge brackets (strictly clear of nacelle!)
        for t_h in (0.16, 0.22, 0.39, 0.52, 0.64, 0.78, 0.90):
            p_lo = wing_point(sign * t_h, 0.74, False)
            box(f"WingHinge{side}_{t_h:.2f}", (p_lo[0], p_lo[1], p_lo[2] - 0.022),
                (0.028, 0.16, 0.040), exterior, mats["metal_strut"])

        # Wing leading-edge recessed landing light outboard of nacelle (|X| = 5.45 m)
        t_ll = sign * (5.45 / SPAN_HALF)
        p_hi = wing_point(t_ll, 0.018, True)
        p_lo = wing_point(t_ll, 0.018, False)
        zc_ll = 0.5 * (p_hi[2] + p_lo[2])
        cylinder(f"LandingLightRefl{side}", (p_hi[0], p_hi[1] - 0.036, zc_ll), 0.095, 0.055,
                 exterior, mats["chrome"], axis=(0, 1, 0), vertices=14)
        cylinder(f"LandingLightLens{side}", (p_hi[0], p_hi[1] + 0.002, zc_ll), 0.102, 0.022,
                 exterior, mats["glass_clear"], axis=(0, 1, 0), vertices=14)

        # Horizontal Tailplane (chord 0.0..0.694) & cleanly separated Elevator (0.703..1.0)
        xs_tail = [sign * x for x in span_stations(TAIL_SPAN_HALF, 13, 0.15)]
        if sign < 0:
            xs_tail = list(reversed(xs_tail))
        tp = loft(f"Tailplane{side}", [tail_section_loop(x, 0.0, 0.694, 11) for x in xs_tail],
                  exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(tp, 3)

        # Tip cap closing aft 30% of tailplane tip outside elevator
        xs_ttip = [sign * x for x in (0.945 * TAIL_SPAN_HALF, 0.975 * TAIL_SPAN_HALF, TAIL_SPAN_HALF)]
        if sign < 0:
            xs_ttip = list(reversed(xs_ttip))
        ttip = loft(f"TailTip{side}", [tail_section_loop(x, 0.694, 1.0, 6) for x in xs_ttip],
                    exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(ttip, 3)

        x0, x1 = (sign * 0.945 * TAIL_SPAN_HALF, sign * 0.22) if sign < 0 else (sign * 0.22, sign * 0.945 * TAIL_SPAN_HALF)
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

    build_fin(exterior, mats)


def fin_outline_at(z: float) -> tuple[float, float]:
    """Continuous C1 Martin B-26B vertical fin & rudder outline `(le_y, te_y)` from AN 01-35E-2.

    Straight tapered lower LE/TE tangent-matched to smooth crown curves meeting at the shared
    apex `(s_c = RUDDER_HINGE_S = 15.44, top_z = 3.685)` with zero flat chop and zero hinge step.
    """
    s_c = RUDDER_HINGE_S
    top_z = 3.685

    # Leading edge: C1 tangent-matched superellipse (p = 1.6, zc = 2.94, a = 1.04, slope = 0.25)
    zc_l, a_l, m_l, p_l = 2.94, 1.04, 0.25, 1.6
    b_l = top_z - zc_l
    u0_l = 0.155830  # exact root of (a_l/b_l)*u^(p-1)/(1-u^p)^(1-1/p) == m_l
    z_tan_le = zc_l + b_l * u0_l

    # Trailing edge: C1 tangent-matched ellipse (p = 2.0, zc = 2.58, a = 1.02, slope = 0.34)
    zc_t, a_t, m_t = 2.58, 1.02, 0.34
    b_t = top_z - zc_t
    r_t = m_t * b_t / a_t
    u0_t = r_t / math.sqrt(1.0 + r_t * r_t)
    z_tan_te = zc_t + b_t * u0_t

    def _s_le(zz: float) -> float:
        if zz >= top_z:
            return s_c
        if zz >= z_tan_le:
            u = min(1.0, max(0.0, (zz - zc_l) / b_l))
            return s_c - a_l * (max(0.0, 1.0 - (u ** p_l)) ** (1.0 / p_l))
        s0 = s_c - a_l * ((1.0 - (u0_l ** p_l)) ** (1.0 / p_l))
        return s0 - m_l * (z_tan_le - zz)

    def _s_te(zz: float) -> float:
        if zz >= top_z:
            return s_c
        if zz >= z_tan_te:
            u = min(1.0, max(0.0, (zz - zc_t) / b_t))
            return s_c + a_t * math.sqrt(max(0.0, 1.0 - u * u))
        s0 = s_c + a_t * math.sqrt(1.0 - u0_t * u0_t)
        return s0 + m_t * (z_tan_te - zz)

    return _y(_s_le(z)), _y(_s_te(z))


def build_fin(exterior, mats):
    """Tall rounded Martin B-26B vertical fin & full-height rudder following ONE continuous oval crown."""
    mat = mats["airframe"]
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = 0.84
    top_z = 3.685

    # Shared z-levels with dense cosine clustering across the rounded crown (z = 2.95..3.705)
    # so both Fin and Rudder trace the EXACT same convex arch all the way to the apex!
    lower_zs = [root_z + (2.95 - root_z) * i / 9.0 for i in range(9)]
    crown_zs = [2.95 + (top_z - 2.95) * math.sin(0.5 * math.pi * i / 12.0) for i in range(13)]
    crown_zs[-1] = top_z
    shared_zs = lower_zs + crown_zs

    # 1. Fixed vertical Fin: extends cleanly into fuselage spine (z=0.52..root_z, strictly ahead of hinge_y!)
    # and climbs continuously along the smooth rounded crown all the way to top_z = 3.705.
    fin_levels = [0.52, 0.68] + shared_zs
    fin_rings = []
    for z in fin_levels:
        if z < root_z:
            frac = (root_z - z) / (root_z - 0.52)
            le_root, te_root = fin_outline_at(root_z)
            le_y = le_root + 0.28 * frac  # subtle Marauder dorsal root fillet tucked inside fuselage
            te_y = te_root
        else:
            le_y, te_y = fin_outline_at(z)
        f_te = hinge_y + 0.0025
        full_chord = max(le_y - te_y, 0.02)
        f_chord = max(0.008, le_y - f_te)
        # Taper thickness smoothly to a rounded top edge at the apex
        tip_taper = min(1.0, math.sqrt(max(0.0, (top_z - z) / 0.22)))
        thick_frac = 0.105 * (0.18 + 0.82 * tip_taper)
        xs = [0.5 * (1.0 - math.cos(math.pi * k / 12.0)) for k in range(13)]
        ring = []
        for xc in xs:
            yp = le_y - xc * f_chord
            xc_full = min(0.95, max(0.0, (le_y - yp) / full_chord))
            hw = max(0.0015, naca_offset(0.0, 0.4, thick_frac, xc_full)[1] * full_chord)
            ring.append((hw, yp, z))
        for xc in reversed(xs[1:]):
            yp = le_y - xc * f_chord
            xc_full = min(0.95, max(0.0, (le_y - yp) / full_chord))
            hw = max(0.0015, naca_offset(0.0, 0.4, thick_frac, xc_full)[1] * full_chord)
            ring.append((-hw, yp, z))
        fin_rings.append(ring)
    fin_obj = loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    set_part_tag(fin_obj, 4)

    # 2. Full-height Rudder: shares the exact same crown z-levels up to top_z = 3.705 (ZERO step/notch!)
    # and sweeps smoothly down to z = root_z = 0.84 flush atop the extended dorsal tail cone!
    hinge_z = 0.5 * (root_z + top_z)
    rudder_rings = []
    for z in shared_zs:
        le_y, te_y = fin_outline_at(z)
        r_le = hinge_y - 0.0025
        full_chord = max(le_y - te_y, 0.02)
        r_chord = max(0.008, r_le - te_y)
        tip_taper = min(1.0, math.sqrt(max(0.0, (top_z - z) / 0.22)))
        thick_frac = 0.105 * (0.18 + 0.82 * tip_taper)
        xs = [0.5 * (1.0 - math.cos(math.pi * k / 12.0)) for k in range(13)]
        # Rounded rudder nose at r_le tapering smoothly along the exact NACA 0010 aft profile to te_y
        ring = []
        for xc in xs:
            yp = r_le - xc * r_chord
            xc_full = min(0.995, max(0.05, (le_y - yp) / full_chord))
            # Smoothly round the rudder leading nose (xc < 0.08) so rotation never shows a flat wall
            nose_round = math.sqrt(min(1.0, xc / 0.07)) if xc < 0.07 else 1.0
            hw = max(0.0015, naca_offset(0.0, 0.4, thick_frac, xc_full)[1] * full_chord * nose_round)
            ring.append((hw, yp - hinge_y, z - hinge_z))
        for xc in reversed(xs[1:]):
            yp = r_le - xc * r_chord
            xc_full = min(0.995, max(0.05, (le_y - yp) / full_chord))
            nose_round = math.sqrt(min(1.0, xc / 0.07)) if xc < 0.07 else 1.0
            hw = max(0.0015, naca_offset(0.0, 0.4, thick_frac, xc_full)[1] * full_chord * nose_round)
            ring.append((-hw, yp - hinge_y, z - hinge_z))
        rudder_rings.append(ring)
    rudder = loft("Rudder", rudder_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    rudder.location = (0.0, hinge_y, hinge_z)
    set_part_tag(rudder, 5)

    for z_h in (1.35, 2.15, 2.95):
        box(f"FinHinge_{z_h:.2f}", (0.0, hinge_y, z_h), (0.068, 0.036, 0.022),
            exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# Twin 18-Cylinder Pratt & Whitney R-2800-43 Double Wasps & Curtiss Props
# ---------------------------------------------------------------------------


# Exact reshaped Marauder nacelle cross-sections `(s, cz, rx, rz)` matching AN 01-35E-2
# and the Spec 0136 main undercarriage bay envelope (`gear.toml` `[main]`).
_NAC_PROFILE = [
    (NACELLE_FRONT_S + 0.01, NACELLE_Z, 0.78 * 0.96, 0.78 * 0.96 * 0.94),
    (NACELLE_FRONT_S + 0.10, NACELLE_Z, 0.78,        0.78 * 0.94),
    (NACELLE_FRONT_S + 0.42, NACELLE_Z, 0.78,        0.78 * 0.94),
    (NACELLE_FRONT_S + 1.00, NACELLE_Z, 0.78,        0.78 * 0.94),
    (NACELLE_FRONT_S + 1.32, 0.12,      0.76,        0.755),
    (5.68,                   0.10,      0.74,        0.78),   # y = +1.02
    (6.48,                   0.05,      0.70,        0.85),   # y = +0.22
    (7.28,                   0.02,      0.67,        0.79),   # y = -0.58
    (8.08,                   0.00,      0.60,        0.71),   # y = -1.38
    (8.88,                   0.00,      0.46,        0.52),   # y = -2.18
    (9.68,                   0.02,      0.29,        0.315),  # y = -2.98
    (10.08,                  0.02,      0.17,        0.17),   # y = -3.38
    (NACELLE_REAR_S,         0.045,     0.03,        0.03),   # y = -3.85
]


def nacelle_section(st: float) -> tuple[float, float, float]:
    """Interpolated `(cz, rx, rz)` of the true Marauder nacelle at station `st`."""
    if st <= _NAC_PROFILE[0][0]:
        return _NAC_PROFILE[0][1:]
    if st >= _NAC_PROFILE[-1][0]:
        return _NAC_PROFILE[-1][1:]
    for i in range(len(_NAC_PROFILE) - 1):
        s0, cz0, rx0, rz0 = _NAC_PROFILE[i]
        s1, cz1, rx1, rz1 = _NAC_PROFILE[i + 1]
        if s0 <= st <= s1:
            f = (st - s0) / max(s1 - s0, 1e-6)
            return (
                cz0 + (cz1 - cz0) * f,
                rx0 + (rx1 - rx0) * f,
                rz0 + (rz1 - rz0) * f,
            )
    return _NAC_PROFILE[-1][1:]


def nacelle_centre_z(st: float) -> float:
    return nacelle_section(st)[0]


def build_engines(exterior, mats):
    """Twin 18-cylinder Pratt & Whitney R-2800-43 Double Wasp radial engines:
    - Sculpted 36-segment circular NACA cowlings & long tapered Marauder nacelles
    - Rolled brushed-aluminum NACA intake lips + deep dark engine baffle backing
    - Exposed double-row 18-cylinder finned radials (9 front + 9 staggered rear),
      machined cooling fins, cast rocker heads, 36 bright chrome pushrod tubes,
      reduction-gear crankcase domes, ignition rings, twin magnetos & collector rings
    - 14 flared cooling cowl-flap louver petals fitted flush to the true nacelle profile
    - Dorsal carburetor air intake scoops & ventral oil-cooler radiator ducts + exit doors
    - Twin 6-stub heat-tinted ejector exhaust stacks + dark exhaust bores per nacelle
    - Twin 4-blade Curtiss Electric constant-speed propellers with sculpted conical
      spinners, machined root cuffs, twisted airfoil blades & crisp yellow warning tips
    """
    for sign, suffix in ((-1.0, "L"), (1.0, "R")):
        x = sign * NACELLE_X
        front = NACELLE_FRONT_S
        r_cowl = NACELLE_RADIUS  # 0.78 m

        # 1. NACA Radial Cowling & Long Tapered Marauder Nacelle Fairing
        nac_rings = [
            ellipse_y(x, _y(st), cz, rx, rz, n=36)
            for st, cz, rx, rz in _NAC_PROFILE
        ]
        nac = loft(f"Nacelle{suffix}", nac_rings, exterior, mats["airframe"],
                   cap_start=False, cap_end=True, split_angle_deg=36.0)
        set_part_tag(nac, 2)

        # Rolled brushed-aluminum NACA intake lip + deep dark baffle plate
        lip_rings = [
            ellipse_y(x, _y(front + 0.02), NACELLE_Z, r_cowl * 0.965, r_cowl * 0.91, 32),
            ellipse_y(x, _y(front - 0.02), NACELLE_Z, r_cowl * 0.90, r_cowl * 0.85, 32),
            ellipse_y(x, _y(front + 0.04), NACELLE_Z, r_cowl * 0.76, r_cowl * 0.72, 32),
            ellipse_y(x, _y(front + 0.24), NACELLE_Z, r_cowl * 0.70, r_cowl * 0.67, 32),
        ]
        cowl_lip = loft(f"CowlLip{suffix}", lip_rings, exterior, mats["metal_hub"],
                        cap_start=False, cap_end=False, split_angle_deg=48.0)
        bm_lip = bmesh.new()
        bm_lip.from_mesh(cowl_lip.data)
        bm_lip.normal_update()
        front_y = _y(front + 0.02)
        front_ny = sum(f.normal.y for f in bm_lip.faces if f.calc_center_median().y > front_y)
        if front_ny < 0.0:
            for f in bm_lip.faces:
                f.normal_flip()
        bm_lip.normal_update()
        bm_lip.to_mesh(cowl_lip.data)
        bm_lip.free()
        cylinder(f"CowlBaffle{suffix}", (x, _y(front + 0.62), NACELLE_Z), r_cowl * 0.69, 0.05,
                 exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=24)

        # 14 tangential flared cooling cowl-flap louver petals sitting cleanly proud of the 36-gon nacelle!
        s_cf0 = front + 0.98
        s_cf1 = front + 1.24
        cz0, rx0, rz0 = nacelle_section(s_cf0)
        cz1, rx1, rz1 = nacelle_section(s_cf1)
        y_cf0 = _y(s_cf0)
        y_cf1 = _y(s_cf1)
        for cf_i in range(14):
            ang = math.tau * cf_i / 14.0 + math.pi / 14.0
            if abs(math.sin(ang) - 1.0) < 0.07 or abs(math.sin(ang) + 1.0) < 0.07:
                continue
            d_ang = math.tau / 14.0 * 0.42
            p_pts = []
            for a_p in (ang - d_ang, ang + d_ang):
                ca, sa = math.cos(a_p), math.sin(a_p)
                p_pts.append((x + (rx0 + 0.016) * ca, y_cf0, cz0 + (rz0 + 0.016) * sa))
            for a_p in (ang + d_ang, ang - d_ang):
                ca, sa = math.cos(a_p), math.sin(a_p)
                p_pts.append((x + (rx1 + 0.036) * ca, y_cf1, cz1 + (rz1 + 0.036) * sa))
            in_pts = []
            for idx_p, (px, py_c, pz) in enumerate(p_pts):
                cz_r = cz0 if idx_p < 2 else cz1
                rx_v = px - x
                rz_v = pz - cz_r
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

        # Dorsal carburetor air intake scoop atop cowling (sleek Marauder dorsal scoop)
        carb_rings = [
            ellipse_y(x, _y(front + d), nacelle_section(front + d)[0] + nacelle_section(front + d)[2] * 0.97 + dz, rx, rz, 14)
            for d, rx, rz, dz in (
                (0.14, 0.115, 0.045, 0.014),
                (0.36, 0.130, 0.056, 0.024),
                (0.78, 0.105, 0.044, 0.016),
                (1.18, 0.028, 0.014, 0.002),
            )
        ]
        carb = loft(f"CarbScoop{suffix}", carb_rings, exterior, mats["airframe"],
                    cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(carb, 2)
        c_cz, _, c_rz = nacelle_section(front + 0.135)
        box(f"CarbMouth{suffix}", (x, _y(front + 0.135), c_cz + c_rz * 0.97 + 0.018),
            (0.165, 0.032, 0.064), exterior, mats["exhaust_bore"])
        box(f"CarbSplitter{suffix}", (x, _y(front + 0.130), c_cz + c_rz * 0.97 + 0.018),
            (0.013, 0.040, 0.060), exterior, mats["metal_hub"])

        # Ventral oil-cooler radiator intake duct & hinged exit door (strictly ahead of main gear well y > -0.16!)
        oil_rings = [
            ellipse_y(x, _y(front + d), nacelle_section(front + d)[0] - nacelle_section(front + d)[2] * 0.92 - dz, rx, rz, 16)
            for d, rx, rz, dz in (
                (0.28, 0.15, 0.048, 0.006),
                (0.55, 0.19, 0.066, 0.016),
                (1.05, 0.20, 0.068, 0.018),
                (1.55, 0.16, 0.056, 0.012),
                (1.98, 0.09, 0.030, 0.004),
            )
        ]
        oil_duct = loft(f"OilCoolerDuct{suffix}", oil_rings, exterior, mats["airframe"],
                        cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(oil_duct, 2)
        o_cz, _, o_rz = nacelle_section(front + 0.275)
        box(f"OilCoolerMouth{suffix}", (x, _y(front + 0.275), o_cz - o_rz * 0.92 - 0.008),
            (0.22, 0.036, 0.072), exterior, mats["exhaust_bore"])
        box(f"OilCoolerCore{suffix}", (x, _y(front + 0.290), o_cz - o_rz * 0.92 - 0.008),
            (0.19, 0.022, 0.058), exterior, mats["metal_strut"])
        oe_cz, _, oe_rz = nacelle_section(front + 1.66)
        box(f"OilCoolerExit{suffix}", (x, _y(front + 1.66), oe_cz - oe_rz * 0.92 - 0.022),
            (0.20, 0.15, 0.018), exterior, mats["metal_strut"])

        # R-2800-43 heat-tinted ejector exhaust shrouds & swept stacks (both flanks, fitted to true nacelle!)
        for k in (-1.0, 1.0):
            sh_s0, sh_s1 = front + 0.62, front + 1.56
            ang_ex = math.radians(-38.0)
            sh_mid = 0.5 * (sh_s0 + sh_s1)
            sh_cz, sh_rx, sh_rz = nacelle_section(sh_mid)
            box(
                f"ExhaustShroud{suffix}_{k:+.0f}",
                (x + k * (sh_rx * 0.98) * math.cos(ang_ex), _y(sh_mid), sh_cz + (sh_rz * 0.98) * math.sin(ang_ex)),
                (0.06, 0.96, 0.11),
                exterior,
                mats["cowl_flap"],
            )
            for i in range(6):
                st = front + 0.66 + 0.16 * i
                ex_cz, ex_rx, ex_rz = nacelle_section(st)
                base = (
                    x + k * (ex_rx * 0.96) * math.cos(ang_ex),
                    _y(st),
                    ex_cz + (ex_rz * 0.96) * math.sin(ang_ex),
                )
                tip = (base[0] + k * 0.105, base[1] - 0.14, base[2] - 0.055)
                cylinder_between(f"Exhaust{suffix}_{k:+.0f}_{i}", base, tip, 0.032,
                                 exterior, mats["exhaust"], vertices=8)
                cylinder(f"ExhaustBore{suffix}_{k:+.0f}_{i}", tip, 0.025, 0.014,
                         exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=8)

        # 2. Exposed 18-Cylinder Double-Row Pratt & Whitney R-2800-43 Double Wasp!
        y_eng = _y(front + 0.28)
        # Cast-grey Pratt & Whitney reduction-gear dome crankcase, prop flange, ignition ring & magnetos
        cylinder(f"DoubleWaspNoseCase{suffix}", (x, y_eng + 0.06, NACELLE_Z), 0.225, 0.20,
                 exterior, mats["engine_grey"], axis=(0, 1, 0), vertices=18)
        cylinder(f"DoubleWaspFlange{suffix}", (x, y_eng + 0.16, NACELLE_Z), 0.15, 0.06,
                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=16)
        cylinder(f"DoubleWaspIgnRing{suffix}", (x, y_eng + 0.03, NACELLE_Z), 0.255, 0.028,
                 exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=18)
        for ms in (-1.0, 1.0):
            box(f"DoubleWaspMagneto{suffix}_{ms:+.0f}", (x + ms * 0.145, y_eng + 0.09, NACELLE_Z + 0.135),
                (0.068, 0.088, 0.076), exterior, mats["cockpit_dark"])

        r_cyl_outer = r_cowl * 0.67
        collector_pts = [
            (
                x + (r_cyl_outer * 0.82) * math.cos(math.tau * i / 20.0),
                y_eng - 0.24,
                NACELLE_Z + (r_cyl_outer * 0.82) * math.sin(math.tau * i / 20.0),
            )
            for i in range(21)
        ]
        clean_tube(f"DoubleWaspCollectorRing{suffix}", collector_pts, 0.032, exterior, mats["hot_steel"], sides=6)

        # Front bank (9 cylinders) + staggered Rear bank (9 cylinders, offset 20 deg)
        for row_idx, (y_row, phase, fin_cnt) in enumerate(((y_eng - 0.02, 0.0, 5), (y_eng - 0.18, math.pi / 9.0, 3))):
            for ci in range(9):
                a = math.pi * 0.5 + math.tau * ci / 9.0 + phase
                ca, sa = math.cos(a), math.sin(a)
                tx, tz = -sa, ca
                cylinder_between(
                    f"DoubleWaspCyl{suffix}_r{row_idx}_{ci}",
                    (x + 0.20 * ca, y_row, NACELLE_Z + 0.20 * sa),
                    (x + r_cyl_outer * ca, y_row, NACELLE_Z + r_cyl_outer * sa),
                    0.064, exterior, mats["engine_iron"], vertices=12,
                )
                for fi in range(fin_cnt):
                    rf = 0.25 + fi * 0.054
                    cylinder_between(
                        f"DoubleWaspFin{suffix}_r{row_idx}_{ci}_{fi}",
                        (x + (rf - 0.009) * ca, y_row, NACELLE_Z + (rf - 0.009) * sa),
                        (x + (rf + 0.009) * ca, y_row, NACELLE_Z + (rf + 0.009) * sa),
                        0.080, exterior, mats["engine_iron"], vertices=12,
                    )
                cylinder_between(
                    f"DoubleWaspHead{suffix}_r{row_idx}_{ci}",
                    (x + (r_cyl_outer - 0.032) * ca, y_row, NACELLE_Z + (r_cyl_outer - 0.032) * sa),
                    (x + (r_cyl_outer + 0.048) * ca, y_row, NACELLE_Z + (r_cyl_outer + 0.048) * sa),
                    0.070, exterior, mats["metal_strut"], vertices=10,
                )
                if row_idx == 0:
                    for ps in (-0.026, 0.026):
                        cylinder_between(
                            f"DoubleWaspPushrod{suffix}_{ci}_{ps:+.2f}",
                            (x + 0.19 * ca + tx * ps * 0.72, y_row + 0.056, NACELLE_Z + 0.19 * sa + tz * ps * 0.72),
                            (x + r_cyl_outer * ca + tx * ps, y_row + 0.036, NACELLE_Z + r_cyl_outer * sa + tz * ps),
                            0.0082, exterior, mats["chrome"], vertices=8,
                        )

        # 3. 4-Blade Curtiss Electric Constant-Speed Propeller (4.11 m diameter)
        prop_y = _y(PROP_S)
        prop = empty(f"Propeller{suffix}", (x, prop_y, NACELLE_Z), exterior)

        # Sculpted conical Curtiss Electric spinner (parented to Propeller so it spins!)
        spinner_rings = [
            ellipse_y(x, _y(st), NACELLE_Z, r, r, 24)
            for st, r in (
                (SPINNER_TIP_S, 0.018),
                (SPINNER_TIP_S + 0.06, 0.092),
                (SPINNER_TIP_S + 0.14, 0.175),
                (SPINNER_TIP_S + 0.24, 0.245),
                (SPINNER_TIP_S + 0.34, 0.295),
                (front + 0.02, 0.315),
            )
        ]
        spinner = loft(f"PropellerSpinner{suffix}", spinner_rings, exterior, mats["spinner"],
                       cap_start=True, cap_end=True, split_angle_deg=45.0)
        parent_keep(spinner, prop)

        # 4 twisted airfoil Curtiss Electric blades with separate cuffs & crisp yellow tips
        # (Named PropellerBlades* so render_silhouette.py --hide-blades hides them cleanly!)
        blade_sec = (
            (-0.50, 0.00), (-0.34, 0.42), (-0.08, 0.50), (0.22, 0.40), (0.46, 0.14),
            (0.50, 0.00), (0.44, -0.14), (0.14, -0.34), (-0.18, -0.38), (-0.40, -0.28),
        )
        blade_body_stations = (
            (0.28, 0.145, 44.0, 0.058),
            (0.55, 0.225, 38.0, 0.046),
            (0.95, 0.285, 31.5, 0.036),
            (1.38, 0.272, 25.5, 0.028),
            (1.74, 0.215, 21.0, 0.020),
            (1.90, 0.168, 19.0, 0.016),
        )
        blade_tip_stations = (
            (1.90, 0.168, 19.0, 0.016),
            (1.99, 0.115, 17.5, 0.012),
            (PROP_RADIUS, 0.036, 16.0, 0.009),
        )
        blade_meshes = []
        tip_meshes = []
        cuff_meshes = []
        for bi in range(4):
            theta = bi * math.tau / 4.0 + math.radians(22.0)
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
                    (x + rx * 0.22, prop_y, NACELLE_Z + rz * 0.22),
                    (x + rx * 0.36, prop_y, NACELLE_Z + rz * 0.36),
                    0.062, exterior, mats["metal_strut"], vertices=10,
                )
            )

        parent_keep(join_meshes(f"PropellerBlades{suffix}", blade_meshes, exterior), prop)
        parent_keep(join_meshes(f"PropellerBladesTips{suffix}", tip_meshes, exterior), prop)
        parent_keep(join_meshes(f"PropellerBladesCuffs{suffix}", cuff_meshes, exterior), prop)


# ---------------------------------------------------------------------------
# Detailed Tricycle Undercarriage (Main Gear + Steerable Nose Gear)
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    """Articulated Martin B-26B tricycle undercarriage at exact GROUND_Z = -2.84 m:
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
        top_z = NACELLE_Z - 0.35  # -0.85 m
        axle_z = MAIN_AXLE_Z      # -2.18 m
        rad = MAIN_WHEEL_RADIUS   # 0.66 m -> bottom EXACT -2.84 m!
        wid = 0.36
        pivot = empty(f"GearMain{suffix}", (x, wy + 0.55, top_z), exterior)

        # Placeholder recessed nacelle wheel well (parented to GearMain so build_gear.py replaces it cleanly!)
        well_obj = box(f"NacelleWell{suffix}", (x, wy + 0.35, -0.11), (0.56, 0.92, 0.08),
                       exterior, mats["wheel_well"])
        well_dark = box(f"NacelleWellDark{suffix}", (x, wy + 0.35, -0.09), (0.46, 0.80, 0.06),
                        exterior, mats["exhaust_bore"])
        parent_keep(well_obj, pivot)
        parent_keep(well_dark, pivot)

        leg_parts = []
        mudguard_parts = []
        for ds in (-1.0, 1.0):
            mudguard_parts.append(box(f"GearDoor{suffix}_{ds:+.0f}", (x + ds * 0.38, wy + 0.35, -1.10),
                                      (0.022, 0.92, 0.34), exterior, mats["cowl_flap"]))
        chrome_parts = []
        detail_parts = []

        # Upper trunnion beam & mid-strut cross-brace
        leg_parts.append(cylinder(f"GearTrunnion{suffix}", (x, wy + 0.55, top_z),
                                  0.056, 0.54, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12))
        leg_parts.append(cylinder(f"GearCrossBrace{suffix}", (x, wy + 0.18, -1.62),
                                  0.036, 0.44, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))

        # Twin parallel main oleo struts + polished chrome pistons + retracting A-frame drag struts
        for delta in (-0.24, 0.24):
            p_top = (x + delta, wy + 0.55, top_z)
            p_mid = (x + delta * 0.96, wy + 0.14, -1.72)
            p_bot = (x + delta * 0.90, wy, axle_z)
            leg_parts.append(cylinder_between(f"GearOleoBarrel{suffix}_{delta:+.2f}", p_top, p_mid,
                                              0.062, exterior, mats["metal_strut"], vertices=14))
            chrome_parts.append(cylinder_between(f"GearOleoPiston{suffix}_{delta:+.2f}", p_mid, p_bot,
                                                 0.044, exterior, mats["chrome"], vertices=12))
            leg_parts.append(cylinder_between(
                f"GearDragStrut{suffix}_{delta:+.2f}",
                (x + delta * 0.85, wy - 0.62, top_z - 0.04),
                (x + delta * 0.96, wy + 0.16, -1.64),
                0.034, exterior, mats["metal_strut"], vertices=10,
            ))

        # Diagonal X-brace & articulated torque scissor links
        leg_parts.append(cylinder_between(
            f"GearDiagA{suffix}", (x - 0.23, wy + 0.42, -1.06), (x + 0.22, wy + 0.16, -1.62),
            0.020, exterior, mats["metal_strut"], vertices=8,
        ))
        leg_parts.append(cylinder_between(
            f"GearDiagB{suffix}", (x + 0.23, wy + 0.42, -1.06), (x - 0.22, wy + 0.16, -1.62),
            0.020, exterior, mats["metal_strut"], vertices=8,
        ))
        knee = (x + 0.22, wy - 0.26, -1.96)
        leg_parts.append(cylinder_between(f"GearScissorUp{suffix}", (x + 0.22, wy + 0.12, -1.75), knee,
                                          0.018, exterior, mats["metal_strut"], vertices=8))
        leg_parts.append(cylinder_between(f"GearScissorLo{suffix}", knee, (x + 0.21, wy - 0.02, -2.14),
                                          0.018, exterior, mats["metal_strut"], vertices=8))

        # Arched sheet-metal mudguard over the main tyre crown
        mg_rings = []
        for k in range(7):
            a = math.radians(38.0 + k * 17.0)  # arched over aft-upper crown of tyre
            rm = rad + 0.045
            ym = wy + rm * math.cos(a)
            zm = axle_z + rm * math.sin(a)
            mg_rings.append([
                (x - wid * 0.56, ym, zm),
                (x + wid * 0.56, ym, zm),
                (x + wid * 0.56, ym - 0.018 * math.cos(a), zm - 0.018 * math.sin(a)),
                (x - wid * 0.56, ym - 0.018 * math.cos(a), zm - 0.018 * math.sin(a)),
            ])
        mudguard_parts.append(loft(f"GearMudguard{suffix}", mg_rings, exterior, mats["cowl_flap"],
                                   cap_start=True, cap_end=True, split_angle_deg=45.0))
        mudguard = join_meshes(f"GearMudguard{suffix}", mudguard_parts, exterior)

        # Flexible hydraulic brake line & 8 cast-hub lug bolts per side
        detail_parts.append(clean_tube(
            f"GearBrakeLine{suffix}",
            [
                (x - sign * 0.25, wy + 0.48, -0.96),
                (x - sign * 0.26, wy + 0.24, -1.48),
                (x - sign * 0.25, wy + 0.06, -1.90),
                (x - sign * 0.20, wy, axle_z),
            ],
            0.012, exterior, mats["dark"], sides=6,
        ))
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                detail_parts.append(cylinder(
                    f"GearBolt{suffix}_{bi}_{fs:+.0f}",
                    (x + fs * wid * 0.49, wy + 0.195 * math.cos(ba), axle_z + 0.195 * math.sin(ba)),
                    0.015, 0.020, exterior, mats["dark"], axis=(1, 0, 0), vertices=6,
                ))

        # Exact contract child names: GearLegL/R, GearAxleL/R, GearHubL/R, GearWheelL/R
        leg_obj = join_meshes(f"GearLeg{suffix}", leg_parts, exterior)
        axle_obj = cylinder_between(f"GearAxle{suffix}", (x - 0.28, wy, axle_z),
                                    (x + 0.28, wy, axle_z), 0.058, exterior, mats["metal_hub"], vertices=14)
        hub_parts = [
            cylinder(f"GearHubMain{suffix}", (x, wy, axle_z), rad * 0.44, wid * 0.94,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=22),
            cylinder(f"GearHubCap{suffix}", (x, wy, axle_z), rad * 0.20, wid * 1.08,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14),
            cylinder(f"GearScissorPin{suffix}", knee, 0.022, 0.064,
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
    ny = _y(NOSE_WHEEL_S)
    ntop = (0.0, ny + 0.55, -0.85)
    nmid = (0.0, ny + 0.12, -1.94)
    nrad = NOSE_WHEEL_RADIUS  # 0.46 m -> bottom EXACT -2.84 m!
    nwid = 0.25
    naxle_z = NOSE_AXLE_Z     # -2.38 m
    nose = empty("GearTail", ntop, exterior)

    # Placeholder nose wheel bay (parented to GearTail so build_gear.py replaces it cleanly!)
    nwell = box("NoseWheelWell", (0.0, ny + 0.08, -0.62), (0.36, 0.72, 0.08), exterior, mats["wheel_well"])
    nwell_d = box("NoseWheelWellDark", (0.0, ny + 0.08, -0.60), (0.28, 0.62, 0.06), exterior, mats["exhaust_bore"])
    parent_keep(nwell, nose)
    parent_keep(nwell_d, nose)

    nleg_parts = [
        cylinder_between("NoseOleoUpper", ntop, nmid, 0.072, exterior, mats["metal_strut"], vertices=14),
        cylinder_between("NoseDragBrace", (0.0, ny - 0.34, -0.92), (0.0, ny + 0.24, -1.62),
                         0.036, exterior, mats["metal_strut"], vertices=10),
        box("NoseForkCrown", (0.0, ny + 0.06, -2.14), (0.32, 0.11, 0.052), exterior, mats["metal_strut"]),
        cylinder_between("NoseForkL", (-0.155, ny + 0.06, -2.14), (-0.155, ny, naxle_z),
                         0.028, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("NoseForkR", (0.155, ny + 0.06, -2.14), (0.155, ny, naxle_z),
                         0.028, exterior, mats["metal_strut"], vertices=10),
        # Articulated nose torque scissor links
        cylinder_between("NoseScissorUp", (0.0, ny + 0.16, -1.94), (0.0, ny + 0.32, -2.06),
                         0.016, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("NoseScissorLo", (0.0, ny + 0.32, -2.06), (0.0, ny + 0.08, -2.16),
                         0.016, exterior, mats["metal_strut"], vertices=8),
    ]
    nchrome_parts = [
        cylinder_between("NoseOleoPiston", nmid, (0.0, ny + 0.06, -2.14), 0.048,
                         exterior, mats["chrome"], vertices=12),
        cylinder("NoseShimmyRod", (0.0, ny + 0.22, -1.92), 0.014, 0.22,
                 exterior, mats["chrome"], axis=(1, 0, 0), vertices=8),
    ]
    ndetail_parts = [
        # Hydraulic steering shimmy damper housing + flexible steering lines
        box("NoseShimmyDamper", (0.0, ny + 0.22, -1.92), (0.14, 0.075, 0.068),
            exterior, mats["dark"]),
        clean_tube(
            "NoseHydLine",
            [(0.06, ny + 0.48, -0.96), (0.07, ny + 0.26, -1.52), (0.07, ny + 0.20, -1.92)],
            0.010, exterior, mats["dark"], sides=6,
        ),
    ]
    for bi in range(6):
        ba = math.tau * bi / 6.0
        for fs in (-1.0, 1.0):
            ndetail_parts.append(cylinder(
                f"NoseBolt_{bi}_{fs:+.0f}",
                (fs * nwid * 0.49, ny + 0.135 * math.cos(ba), naxle_z + 0.135 * math.sin(ba)),
                0.012, 0.016, exterior, mats["dark"], axis=(1, 0, 0), vertices=6,
            ))

    nleg_obj = join_meshes("GearNoseLeg", nleg_parts, exterior)
    naxle_obj = cylinder_between("GearNoseAxle", (-0.22, ny, naxle_z),
                                 (0.22, ny, naxle_z), 0.046, exterior, mats["metal_hub"], vertices=12)
    nhub_obj = join_meshes("GearNoseHub", [
        cylinder("GearNoseHubMain", (0.0, ny, naxle_z), nrad * 0.44, nwid * 0.94,
                 exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=20),
        cylinder("GearNoseHubCap", (0.0, ny, naxle_z), nrad * 0.20, nwid * 1.08,
                 exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=12),
    ], exterior)
    nwheel_obj = contoured_tyre("GearNoseWheel", (0.0, ny, naxle_z), nrad, nwid,
                                exterior, mats["tyre"], radial_seg=28, diamond_tread=True)

    ndoor_obj = join_meshes("GearNoseDoors", [
        box("GearNoseDoorL", (-0.24, ny + 0.08, -1.04), (0.020, 0.78, 0.30), exterior, mats["cowl_flap"]),
        box("GearNoseDoorR", (0.24, ny + 0.08, -1.04), (0.020, 0.78, 0.30), exterior, mats["cowl_flap"]),
    ], exterior)
    parent_keep(nleg_obj, nose)
    parent_keep(naxle_obj, nose)
    parent_keep(nhub_obj, nose)
    parent_keep(nwheel_obj, nose)
    parent_keep(ndoor_obj, nose)
    parent_keep(join_meshes("GearNoseChrome", nchrome_parts, exterior), nose)
    parent_keep(join_meshes("GearNoseDetail", ndetail_parts, exterior), nose)


# ---------------------------------------------------------------------------
# Turrets (Martin 250CE Dorsal, Bell M-6 Tail, Waist Windows), Package Guns & Details
# ---------------------------------------------------------------------------


def build_turrets_guns_and_details(exterior, mats):
    # --- 1. Martin 250CE Twin-.50 Dorsal Turret (s = 12.05, matching AN 01-35E-2 aft turret dome!) ---
    dy = _y(DORSAL_TURRET_S)
    _, d_top, _, _ = fuselage_station_at(dy)
    # Keep DorsalTurretCollar lids inside exterior_hide_cap.py's [0.90..1.00] TopCollarLids band
    d_base_z = max(0.925, min(d_top - 0.05, 0.935))
    d_h = 0.34
    # Static fuselage mounting collar stays visible even in first-person dorsal view
    cylinder("DorsalTurretCollar", (0.0, dy, d_base_z + 0.02), 0.58, 0.075,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=26)

    _cap_top, yaw_top, pitch_top = _create_ext_turret(
        "top", (0.0, -5.26, 1.10), rest_az_deg=180.0, rest_el_deg=0.0, collection=exterior,
    )
    before_top_yaw = set(collection_objects(exterior))
    dorsal_rings = [
        [(0.55 * w * math.cos(a), dy + 0.57 * w * math.sin(a), d_base_z + h * d_h)
         for a in (i * math.tau / 26 for i in range(26))]
        for h, w in ((0.00, 1.00), (0.30, 0.98), (0.62, 0.88), (0.86, 0.66), (1.00, 0.24))
    ]
    loft("DorsalTurretGlass", dorsal_rings, exterior, mats["glass_clear"],
         cap_start=False, cap_end=True, split_angle_deg=50.0)
    clean_tube("DorsalTurretSill", dorsal_rings[0] + dorsal_rings[0][:1], 0.018,
               exterior, mats["frame_ext"], sides=6)
    clean_tube("DorsalTurretMidRing", dorsal_rings[2] + dorsal_rings[2][:1], 0.012,
               exterior, mats["frame_ext"], sides=6)
    for idx in (0, 6, 13, 19):
        clean_tube(f"DorsalTurretBow{idx}", [ring[idx] for ring in dorsal_rings], 0.012,
                   exterior, mats["frame_ext"], sides=6)
    box("DorsalTurretCradle", (0.0, dy, d_base_z + 0.09), (0.44, 0.26, 0.14),
        exterior, mats["cockpit_dark"])
    for side in (-1.0, 1.0):
        box(f"DorsalAmmoBox{side:+.0f}", (side * 0.28, dy + 0.02, d_base_z + 0.11),
            (0.11, 0.24, 0.14), exterior, mats["interior"])
    cylinder("DorsalGunnerHelmet", (0.0, dy + 0.08, d_base_z + 0.17), 0.078, 0.11,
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
            (side * 0.11, dy - 0.05, d_base_z + 0.17),
            (side * 0.11, dy - 0.96, d_base_z + 0.17),
            exterior, mats,
        )
    _attach_grouped_local(
        "ExtTopGuns",
        [o for o in collection_objects(exterior) if o not in before_top_pitch and o.type == "MESH"],
        pitch_top, exterior,
    )

    # --- 2. Powered Bell M-6 Twin-.50 Tail Gunner Turret (s = 17.24..17.73, flush with tail cone!) ---
    cap_tail, _yaw_tail, pitch_tail = _create_ext_turret(
        "tail", (0.0, -10.60, 0.18), rest_az_deg=180.0, rest_el_deg=0.0, collection=exterior,
    )
    before_tail_cap = set(collection_objects(exterior))
    ty0 = _y(TAIL_TURRET_S + 0.005)
    _, top_t0, bot_t0, mid_t0 = fuselage_station_at(ty0)
    inset_bulkhead("TailTurretBulkhead", TAIL_TURRET_S + 0.005, bot_t0 + 0.02, top_t0 - 0.02, 0.015,
                   exterior, mats["cockpit_dark"])
    # Flush-contoured Bell M-6 Plexiglas tail cone glazing (exact section_ring envelope, zero fishbowl!)
    tail_sts = [TAIL_TURRET_S, 17.36, 17.50, 17.62, 17.70, FUSELAGE_END_S]
    tail_rings = [section_ring(_y(st), 1.003, count=24) for st in tail_sts]
    loft("TailTurretGlass", tail_rings, exterior, mats["glass_clear"],
         cap_start=False, cap_end=True, split_angle_deg=50.0)
    clean_tube("TailTurretCollar", tail_rings[0] + tail_rings[0][:1], 0.015,
               exterior, mats["frame_ext"], sides=6)
    clean_tube("TailTurretMidBow", tail_rings[2] + tail_rings[2][:1], 0.010,
               exterior, mats["frame_ext"], sides=6)
    clean_tube("TailTurretRearRing", tail_rings[4] + tail_rings[4][:1], 0.009,
               exterior, mats["frame_ext"], sides=6)
    for k in (2, 8, 14, 20):
        clean_tube(f"TailTurretRib{k}", [ring[k] for ring in tail_rings[:-1]], 0.008,
                   exterior, mats["frame_ext"], sides=5)
    box("TailTurretCradle", (0.0, _y(17.42), 0.16), (0.24, 0.34, 0.22),
        exterior, mats["cockpit_dark"])
    _attach_grouped_local(
        "ExtTailCap",
        [o for o in collection_objects(exterior) if o not in before_tail_cap and o.type == "MESH"],
        cap_tail, exterior,
    )

    before_tail_guns = set(collection_objects(exterior))
    for side in (-1.0, 1.0):
        build_m2_gun(
            f"TailGun{side:+.0f}",
            (side * 0.090, -10.42, 0.18),
            (side * 0.090, -11.06, 0.18),
            exterior, mats,
        )
    _attach_grouped_local(
        "ExtTailGuns",
        [o for o in collection_objects(exterior) if o not in before_tail_guns and o.type == "MESH"],
        pitch_tail, exterior,
    )

    # --- 3. Recessed Waist Gun Windows & Articulated Flexible .50-cal M2 Waist Guns (s = 12.75) ---
    wy = _y(WAIST_GUN_S)
    _, _, _, mid_w = fuselage_station_at(wy)
    for sign, side, sid, piv_bl, rest_az in (
        (-1.0, "L", "waist_l", (-1.08, -5.87, 0.18), -120.0),
        (1.0, "R", "waist_r", (1.08, -5.87, 0.18), 120.0),
    ):
        cap_w, _yaw_w, pitch_w = _create_ext_turret(
            sid, piv_bl, rest_az_deg=rest_az, rest_el_deg=0.0, collection=exterior,
        )

        def _waist_pt(u, v, sign=sign, off=0.012):
            s_p = WAIST_GUN_S - 0.30 + 0.60 * u
            y_p = _y(s_p)
            _, _, _, mw = fuselage_station_at(y_p)
            z_p = mw + 0.02 + 0.38 * v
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
        gx = fuselage_side_x(wy, mid_w + 0.20, sign, offset=0.01)
        p0 = (gx - sign * 0.04, wy + 0.04, mid_w + 0.20)
        p1 = (p0[0] + 0.72 * math.sin(az_r), p0[1] + 0.72 * math.cos(az_r), mid_w + 0.20)
        build_m2_gun(f"WaistGun{side}", p0, p1, exterior, mats)
        _attach_grouped_local(
            f"ExtWaistGun{side}",
            [o for o in collection_objects(exterior) if o not in before_w_gun and o.type == "MESH"],
            pitch_w, exterior,
        )

    # --- 4. Four Fixed Forward Fuselage Package .50-cal M2 Guns (B-26B-55-MA signature!) ---
    # Exact AN 01-35E-2 low fuselage cheek mounts matching aircraft.json muzzles:
    # upper (x=±1.098, y=3.08, z=-0.451), lower (x=±0.845, y=3.08, z=-0.811).
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        for k, (gx_abs, s_base, zz, mz_z) in enumerate((
            (1.049, 4.65, -0.440, -0.451),
            (0.795, 5.01, -0.799, -0.811),
        )):
            sy = _y(s_base)
            gx = sign * gx_abs
            blister_rings = [
                ellipse_y(gx, _y(s_base + ds), zz, rx, rz, 12)
                for ds, rx, rz in ((-0.38, 0.016, 0.018), (-0.18, 0.072, 0.068),
                                   (0.18, 0.072, 0.068), (0.48, 0.018, 0.020))
            ]
            loft(f"PackageFairing{side}{k}", blister_rings, exterior, mats["cowl_flap"],
                 cap_start=True, cap_end=True, split_angle_deg=44.0)
            build_m2_gun(
                f"PackageGun{side}{k}",
                (gx + sign * 0.035, sy + 0.12, zz),
                (gx + sign * 0.049, 3.08, mz_z),
                exterior, mats,
            )

    # --- 5. Astrodome (s = 8.55, compact navigation dome behind flight deck) ---
    ay = _y(ASTRODOME_S)
    _, a_top, _, _ = fuselage_station_at(ay)
    a_rings = [
        [(0.19 * math.cos(phi) * math.cos(2 * math.pi * k / 16),
          ay + 0.19 * math.cos(phi) * math.sin(2 * math.pi * k / 16),
          a_top - 0.01 + 0.11 * math.sin(phi))
         for k in range(16)]
        for phi in (0.5 * math.pi * i / 5.0 for i in range(6))
    ]
    loft("AstrodomeGlass", a_rings, exterior, mats["glass_clear"],
         cap_start=False, cap_end=True, split_angle_deg=55.0)
    clean_tube("AstrodomeCollar", a_rings[0] + a_rings[0][:1], 0.014,
               exterior, mats["frame_ext"], sides=6)

    # --- 6. Dorsal DF Loop Fairing, Radio Aerial Mast & HF Wire, Pitot & Nav Lights ---
    df_y = _y(7.10)
    _, df_top, _, _ = fuselage_station_at(df_y)
    cylinder("DfLoopPost", (0.0, df_y, df_top + 0.03), 0.036, 0.09,
             exterior, mats["metal_strut"], vertices=10)
    loft(
        "DfLoopFairing",
        [
            ellipse_y(0.0, _y(sd), df_top + 0.14, rx, rx * 0.64, 16)
            for sd, rx in ((6.86, 0.015), (7.02, 0.105), (7.20, 0.112), (7.40, 0.016))
        ],
        exterior, mats["metal_hub"], cap_start=True, cap_end=True, split_angle_deg=44.0,
    )

    # Radio aerial mast offset starboard (+0.26 m) to clear Martin 250CE dorsal crosshair sightline!
    my = _y(6.25)
    mast_x = 0.26
    m_top = upper_surface_z(my, mast_x, 0.0)
    mast_top = (mast_x, my - 0.10, m_top + 0.44)
    cylinder_between("AntennaMast", (mast_x, my, m_top - 0.02), mast_top,
                     0.015, exterior, mats["dark_ext"], vertices=8)
    fin_le_wire, _ = fin_outline_at(3.25)
    fin_wire_anchor = (0.0, fin_le_wire, 3.25)
    clean_tube("AntennaWireMain", [mast_top, (0.20, _y(11.0), 2.52), fin_wire_anchor],
               0.0045, exterior, mats["dark_ext"], sides=5)
    clean_tube("AntennaLeadIn", [(0.24, _y(7.2), 1.92), (0.24, _y(7.25), upper_surface_z(_y(7.25), 0.24, 0.01))],
               0.004, exterior, mats["dark_ext"], sides=5)

    # Port wing leading-edge pitot tube (chrome probe + strut)
    px = -8.60
    _, _, le_p, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("PitotBase", (px, le_p - 0.05, pz), (px, le_p + 0.12, pz),
                     0.018, exterior, mats["metal_strut"], vertices=8)
    cylinder_between("PitotProbe", (px, le_p + 0.10, pz), (px, le_p + 0.62, pz),
                     0.010, exterior, mats["chrome"], vertices=8)

    # Wingtip navigation lights (port red, starboard green) & white tail nav light
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * (SPAN_HALF - 0.06)
        _, _, tle, tz = wing_planform(tx / SPAN_HALF)
        cylinder(f"NavLight{side}", (tx, tle - 0.08, tz), 0.022, 0.048,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    _, _, _, mid_end = fuselage_station_at(_y(FUSELAGE_END_S))
    tail_nav = cylinder("TailNavLight", (0.0, _y(FUSELAGE_END_S - 0.04), mid_end + 0.14), 0.018, 0.032,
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
        print(f"[b26b] baked {out_npy} ({arr.shape})")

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
    paint_path = str(texture_dir / "b26b_paint_albedo.png")
    normal_path = str(texture_dir / "b26b_camo_normal.png")
    orm_path = str(texture_dir / "b26b_camo_orm.png")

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
        material("airframe", (0.33, 0.32, 0.20), roughness=0.65, metallic=0.04)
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
        # Exact material names expected on ExteriorStatic by AircraftVisual.cs & build_b26b_cockpit.py!
        "airframe": skin_mat,
        "glass": material("glass", (0.28, 0.42, 0.46), roughness=0.06, metallic=0.08, alpha=0.28, double_sided=True),
        "frame": material("frame", (0.095, 0.098, 0.068), roughness=0.56, metallic=0.22),
        "dark": material("dark", (0.024, 0.025, 0.026), roughness=0.78, metallic=0.12),
        # Showcase sibling hardware & glazing materials
        "glass_clear": material("optical_glass", (0.36, 0.50, 0.54), roughness=0.05, metallic=0.08, alpha=0.24, double_sided=True),
        "window": material("window", (0.036, 0.056, 0.066), roughness=0.12, metallic=0.14, alpha=0.68, double_sided=True),
        "frame_ext": material("frame_ext", (0.092, 0.096, 0.068), roughness=0.56, metallic=0.24),
        "dark_ext": material("dark_ext", (0.022, 0.023, 0.024), roughness=0.78, metallic=0.14),
        "spinner": material("spinner", (0.055, 0.056, 0.052), roughness=0.44, metallic=0.24),
        "prop_blade": material("prop_blade", (0.022, 0.023, 0.024), roughness=0.40, metallic=0.18),
        "yellow_tip": material("yellow_tip", (0.84, 0.64, 0.10), roughness=0.42, metallic=0.04),
        "cowl_flap": material("cowl_flap", (0.072, 0.078, 0.056), roughness=0.64, metallic=0.24),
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

    # 1. ExteriorStatic: pure airframe (surface 0 = airframe) with true physical greenhouse cutout
    static_parts = [
        obj
        for obj in collection_objects(exterior)
        if obj.type == "MESH"
        and obj not in protected
        and len(obj.material_slots) == 1
        and obj.material_slots[0].material == mats["airframe"]
    ]
    # Put Fuselage first so surface 0 is guaranteed to be `airframe`!
    static_parts.sort(key=lambda o: (0 if o.name == "Fuselage" else 1, o.name))
    ext_static = join_meshes("ExteriorStatic", static_parts, exterior)
    protected.add(ext_static)

    # 1b. Route thin aerial wires & mast into ExteriorHardware (excluded from side-profile hull)
    hw_parts = [
        obj
        for obj in collection_objects(exterior)
        if obj.type == "MESH"
        and obj not in protected
        and obj.name in ("AntennaMast", "AntennaWireMain", "AntennaLeadIn")
    ]
    if hw_parts:
        hw_obj = maybe_join("ExteriorHardware", hw_parts, exterior)
        bpy.ops.object.select_all(action="DESELECT")
        hw_obj.select_set(True)
        bpy.context.view_layer.objects.active = hw_obj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        protected.add(hw_obj)

    # 2. All remaining external showcase details grouped cleanly per single material
    groups = [
        ("ExteriorGlass", mats["glass"]),
        ("ExteriorCockpitFrame", mats["frame"]),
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
    move faces matching `select_fn(face)` into `patch_name` parented under `hide_cap`.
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
    bm.normal_update()
    cut_faces = [f for f in bm.faces if select_fn(f)]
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
    """Carve exact waist-window openings and forward nose cap in `ExteriorStatic` AFTER
    `atlas_unwrap` so 4K UVs stay bit-identical while moving skin patches into `ExteriorHideCap_*`.
    """
    skin = bpy.data.objects.get("ExteriorStatic")
    if skin is None or skin.type != "MESH":
        return
    specs = (
        (
            "waist_l", "ExtCap_waist_l_skin",
            [((0.0, -6.22, 0.0), (0.0, 1.0, 0.0)), ((0.0, -5.52, 0.0), (0.0, 1.0, 0.0)),
             ((0.0, 0.0, 0.02), (0.0, 0.0, 1.0)), ((0.0, 0.0, 0.60), (0.0, 0.0, 1.0))],
            (-1.35, -0.40, -6.60, -5.15, -0.30, 0.90),
            lambda f: f.calc_center_median().x < -0.50 and -6.22 <= f.calc_center_median().y <= -5.52 and 0.02 <= f.calc_center_median().z <= 0.60,
        ),
        (
            "waist_r", "ExtCap_waist_r_skin",
            [((0.0, -6.22, 0.0), (0.0, 1.0, 0.0)), ((0.0, -5.52, 0.0), (0.0, 1.0, 0.0)),
             ((0.0, 0.0, 0.02), (0.0, 0.0, 1.0)), ((0.0, 0.0, 0.60), (0.0, 0.0, 1.0))],
            (0.40, 1.35, -6.60, -5.15, -0.30, 0.90),
            lambda f: f.calc_center_median().x > 0.50 and -6.22 <= f.calc_center_median().y <= -5.52 and 0.02 <= f.calc_center_median().z <= 0.60,
        ),
        (
            "nose", "ExtCap_nose_skin",
            [],
            (-0.85, 0.85, 5.75, 5.88, -0.80, 0.80),
            lambda f: abs(f.calc_center_median().x) <= 0.75 and 5.78 <= f.calc_center_median().y <= 5.84 and abs(f.normal.y) > 0.80,
        ),
    )
    for sid, patch_name, planes, mbox, pred in specs:
        cap = bpy.data.objects.get(f"ExteriorHideCap_{sid}")
        n = _extract_skin_cutout(skin, cap, patch_name, planes, mbox, pred, exterior)
        print(f"[b26b] carved {n} skin faces -> {patch_name} (under ExteriorHideCap_{sid})")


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
    empty("DamageSmokeAnchor", (0.0, _y(5.4), 0.9), exterior)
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

        ao_path = str(textures / "b26b_camo_ao.png")
        reuse_skin = (
            os.getenv("REUSE_EXISTING_SKIN") == "1"
            and all((textures / fn).is_file() for fn in (
                "b26b_paint_albedo.png", "b26b_camo_normal.png", "b26b_camo_orm.png", "b26b_camo_ao.png"
            ))
        )
        if not reuse_skin:
            cache_dir = os.path.expanduser("~/.cache/iron-skies/b26b-exterior-pbr/skin_bake")
            os.makedirs(cache_dir, exist_ok=True)

            bake_atlas_ao(painted, ao_path, size=2048)
            shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
            bake_geometry_buffers(painted, cache_dir, size=4096)

            subprocess.run(
                [
                    "python3",
                    str(Path(__file__).resolve().parent / "build_b26b_skin.py"),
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
    bpy.context.scene["display_name"] = "Martin B-26B Marauder"
    bpy.context.scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    bpy.context.scene["model_variant"] = (
        "B-26B-55-MA 42-96142 'Dee-Feater' (X2-A, 596th BS / 397th BG, June 1944, Protected ADR-0015)"
    )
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
