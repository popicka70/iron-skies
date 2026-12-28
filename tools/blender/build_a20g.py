"""Build the Douglas A-20G-35-DO Havoc (4K PBR showcase exterior, Protected ADR-0015).

Shape sources: USAAF AN 01-40AL-2 (1943) general arrangement (side elevation p4
Figure 9, plan p5 Figure 10, public domain) in `docs/art/reference/a20g/`, with
documented A-20G-20/35-DO deltas (six-gun solid nose, Martin 250CE dorsal
turret, ventral tunnel gun, 6 in wider upper fuselage and taller fin).
Airframe identity (matching `art/aircraft/a20g/scheme.json`): Douglas A-20G-35-DO
Havoc, serial 43-9701, codes 5H-H, 668th Bomb Squadron / 416th Bomb Group,
9th Air Force, summer 1944 (Olive Drab 41 over Neutral Gray 43 + June 1944
D-Day invasion stripes). 100% original geometry & procedural 4K PBR textures
via `build_a20g_skin.py`.

CRITICAL HERO-COCKPIT COMPATIBILITY CONTRACT:
    `a20g_cockpit.glb` is geometry-fitted to `ExteriorStatic` (`canopy_objects`,
    `hull_objects`, `intrusion_objects`), and `AircraftVisual.cs` cuts away the
    pilot cockpit greenhouse (`glass`, `frame`, and `airframe` crown in
    mesh-local coordinates before the `+0.2104 m` `COG_Z_SHIFT`) directly on
    `ExteriorStatic` when switching to cockpit view. Therefore:
    1. `ExteriorStatic` preserves the EXACT 28-segment fuselage rings
       (`stations(0.02, FUSELAGE_END_S, 0.22)`), the EXACT `Windscreen`,
       `CanopyGlass` (7 rings in `Y = 2.21..1.01`), and canopy frames (`frame`),
       and keeps its root `+COG_Z_SHIFT` translation un-applied (`shift_to_cog()`).
    2. Exterior-only cockpit interior, flush side windows & seated USAAF pilot
       are placed under `CanopyFrameLegacy`, which `AircraftVisual.cs`
       automatically hides whenever the 3D hero cockpit is active.
    3. All 29 existing contract/animated nodes are preserved.

Blender frame: +Y nose, +Z up, +X starboard, metres, origin at sim CoG
(after `shift_to_cog()`).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_a20g.py

Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_a20g.py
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

from aircraft_blueprint import Curve, Planform, egg_section, span_stations  # noqa: E402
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
# Dimensions (metres, Blender frame: +Y nose, +Z up, origin at sim CoG after shift)
# ---------------------------------------------------------------------------

ID = "a20g"
SPAN = 18.694
SPAN_HALF = SPAN / 2.0
LENGTH = 14.630

COG_S = 5.36
SPINNER_TIP_Y = COG_S
THRUST_Z = 0.0

# Exact vertical CoG shift (MUST remain 0.835 - 0.6246 = 0.2104 for a20g_cockpit.glb & AircraftVisual.cs!)
COG_Z_SHIFT = 0.835 - 0.6246


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a side-view height (anchors below are already metric)."""
    return rel


# Stations (metres aft of the nose tip; pilot cockpit aligned to AN 01-40AL-2 Fig. 9)
NOSE_GLASS_S = 0.0
WS_FOOT_S = 2.62
WS_BOW_S = 2.92
WINDSCREEN_S = (WS_FOOT_S, WS_BOW_S)
CANOPY_REAR_S = 4.17
WS_FOOT_Y = SPINNER_TIP_Y - WS_FOOT_S   # 2.740
WS_BOW_Y = SPINNER_TIP_Y - WS_BOW_S     # 2.440
WS_FL = (-0.265, WS_FOOT_Y, 0.955 - COG_Z_SHIFT)
WS_FR = (+0.265, WS_FOOT_Y, 0.955 - COG_Z_SHIFT)
WS_BL = (-0.215, WS_BOW_Y, 1.245 - COG_Z_SHIFT)
WS_BR = (+0.215, WS_BOW_Y, 1.245 - COG_Z_SHIFT)
DORSAL_TURRET_S = 7.65   # Aft fuselage Martin 250CE turret station behind wing trailing edge
VENTRAL_GUN_S = 6.20
FIN_LE_S = 11.15
RUDDER_HINGE_S = 13.12
FUSELAGE_END_S = 14.63

# Fuselage curves matched to AN 01-40AL-2 Fig. 9 (with A-20G-35-DO +0.203 m solid nose & Martin 250CE turret)
FUSELAGE_TOP = Curve(
    samples=[],
    windows=[(_y(2.36), _y(9.00)), (_y(11.00), _y(FUSELAGE_END_S + 0.4))],
    anchors=[
        (_y(0.0), _z(0.00)), (_y(0.26), _z(0.24)), (_y(0.66), _z(0.40)),
        (_y(1.16), _z(0.53)), (_y(1.76), _z(0.62)), (_y(2.36), _z(0.62)),
        (_y(2.62), _z(0.71)), (_y(4.17), _z(0.82)), (_y(5.86), _z(0.82)),
        (_y(6.66), _z(0.78)), (_y(7.20), _z(0.90)), (_y(8.15), _z(0.90)),
        (_y(8.65), _z(0.79)), (_y(9.40), _z(0.79)), (_y(10.20), _z(0.79)),
        (_y(10.80), _z(0.82)), (_y(11.40), _z(0.88)), (_y(12.20), _z(0.90)),
        (_y(13.20), _z(0.88)), (_y(14.00), _z(0.80)), (_y(FUSELAGE_END_S), _z(0.60)),
    ],
)
FUSELAGE_BOTTOM = Curve(
    samples=[],
    windows=[],
    anchors=[
        (_y(0.0), _z(0.00)), (_y(0.26), _z(-0.57)), (_y(0.76), _z(-0.78)),
        (_y(1.36), _z(-0.91)), (_y(2.06), _z(-0.98)), (_y(2.86), _z(-1.03)),
        (_y(4.16), _z(-1.03)), (_y(7.86), _z(-1.03)), (_y(8.86), _z(-1.00)),
        (_y(9.86), _z(-0.87)), (_y(10.86), _z(-0.71)), (_y(11.86), _z(-0.50)),
        (_y(12.86), _z(-0.38)), (_y(13.66), _z(-0.15)), (_y(14.26), _z(0.12)),
        (_y(FUSELAGE_END_S), _z(0.34)),
    ],
)
FUSELAGE_HALF_WIDTH = Curve(
    samples=[],
    windows=[(_y(4.00), _y(8.50)), (_y(11.50), _y(14.50))],
    anchors=[
        (_y(0.0), 0.03), (_y(0.5), 0.41), (_y(1.0), 0.51),
        (_y(1.5), 0.57), (_y(2.0), 0.60), (_y(2.5), 0.62),
        (_y(3.0), 0.64), (_y(3.5), 0.65), (_y(4.0), 0.700),
        (_y(7.50), 0.700), (_y(8.5), 0.660), (_y(9.5), 0.650),
        (_y(10.50), 0.620), (_y(11.50), 0.580), (_y(12.5), 0.500),
        (_y(13.5), 0.400), (_y(14.0), 0.300), (_y(14.50), 0.150),
        (_y(FUSELAGE_END_S), 0.050),
    ],
)
CANOPY_TOP = Curve([
    (_y(2.92), 1.245 - COG_Z_SHIFT), (_y(3.17), 1.275 - COG_Z_SHIFT),
    (_y(3.57), 1.275 - COG_Z_SHIFT), (_y(3.87), 1.270 - COG_Z_SHIFT),
    (_y(4.17), 1.080 - COG_Z_SHIFT), (_y(4.42), _z(0.74)),
])

# Must stay 28 to match exact ExteriorStatic fuselage ring meridians in a20g_cockpit.glb & AircraftVisual.cs!
FUSELAGE_SEGMENTS = 28

# Wing planform (AN 01-40AL-2, 61 ft 4 in span = 18.694 m)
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
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S], WING_ROOT_X, SPAN_HALF)
WING_ROOT_Z = 0.62
WING_BREAK_X = 2.565
WING_DIHEDRAL = math.radians(3.95)
WING_ROOT_THICKNESS = 0.13
WING_TIP_THICKNESS = 0.10
WING_CAMBER = 0.02

# Horizontal tailplane (21 ft 2 in span, 10 deg dihedral)
TAIL_ROOT_X = 0.65
_TAIL_STATIONS_S = [
    (0.65, 12.03, 14.03),
    (1.20, 12.10, 14.03),
    (1.80, 12.30, 14.02),
    (2.40, 12.55, 13.78),
    (2.90, 12.80, 13.55),
    (3.226, 12.95, 13.42),
]
TAIL = Planform(
    [(x, _y(le), _y(te)) for x, le, te in _TAIL_STATIONS_S],
    TAIL_ROOT_X,
    max(x for x, _, _ in _TAIL_STATIONS_S),
)
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z = 0.72
TAIL_DIHEDRAL = math.radians(10.0)
TAIL_THICKNESS = 0.10

# Twin 14-cylinder Wright R-2600-23 Twin Cyclone radials & 3-blade Hamilton Standard Hydromatic props
NACELLE_X = 2.565
NACELLE_Z = 0.6246  # Keep Stage 2 nacelle/prop vertical datum fixed (gear.toml delta = -0.62 m)
NACELLE_FRONT_S = 4.00
NACELLE_REAR_S = 9.14
NACELLE_RADIUS = 0.665
SPINNER_TIP_S = 3.40
PROP_S = 3.64
PROP_RADIUS = 3.51 / 2.0  # 1.755 m (11 ft 6 in Hamilton Standard Hydromatic)

# Tricycle undercarriage (exact ground contact Z = -2.24 m pre-shift -> -2.0296 m post-shift)
MAIN_WHEEL_S = 5.70
MAIN_WHEEL_RADIUS = 0.559
NOSE_WHEEL_S = 1.74
NOSE_WHEEL_RADIUS = 0.330
GROUND_Z = -2.24
MAIN_LEG_X = NACELLE_X
MAIN_AXLE_Z = GROUND_Z + MAIN_WHEEL_RADIUS  # -1.681 m
NOSE_AXLE_Z = GROUND_Z + NOSE_WHEEL_RADIUS  # -1.910 m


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
    radial_seg: int = 30,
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


def fuselage_n_upper(y: float) -> float:
    """Slab-sided upper fuselage shoulder factor along the USAAF cockpit bay (s = 2.22..4.42)."""
    s = SPINNER_TIP_Y - y
    if s <= 1.62 or s >= 5.02:
        return 2.40
    if s < 2.22:
        t = (s - 1.62) / 0.60
        return 2.40 + (5.20 - 2.40) * (3.0 * t * t - 2.0 * t * t * t)
    if s > 4.42:
        t = (5.02 - s) / 0.60
        return 2.40 + (5.20 - 2.40) * (3.0 * t * t - 2.0 * t * t * t)
    return 5.20


def fuselage_n_lower(y: float) -> float:
    """Flat-bottomed Douglas A-20G lower keel across nose-wheel and bomb-bay stations (AN 01-40AL-2 Fig. 8)."""
    s = SPINNER_TIP_Y - y
    if s <= 0.80 or s >= 9.00:
        return 2.30
    if s < 1.60:
        t = (s - 0.80) / 0.80
        return 2.30 + (3.50 - 2.30) * (3.0 * t * t - 2.0 * t * t * t)
    if s > 8.00:
        t = (9.00 - s) / 1.00
        return 2.30 + (3.50 - 2.30) * (3.0 * t * t - 2.0 * t * t * t)
    return 3.50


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
        n_lower=fuselage_n_lower(y),
    )


def fuselage_surface_point(y: float, angle: float, offset: float = 1.0):
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = fuselage_n_upper(y) if sn >= 0.0 else fuselage_n_lower(y)
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = width * offset * math.copysign(abs(c) ** power, c)
    z = mid + radius * offset * math.copysign(abs(sn) ** power, sn)
    return x, y, z


def upper_surface_z(y: float, x: float, offset: float = 0.0) -> float:
    width, top, bottom, mid = fuselage_station_at(y)
    n = fuselage_n_upper(y)
    c = min(1.0, abs(x) / max(width, 1e-6))
    return mid + (top - mid) * (max(0.0, 1.0 - c ** n) ** (1.0 / n)) + offset


def fuselage_side_x(y: float, z: float, side: float, offset: float = 0.008) -> float:
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = fuselage_n_upper(y), max(1e-6, z_top - mid)
    else:
        n, radius = fuselage_n_lower(y), max(1e-6, mid - z_bottom)
    t = min(0.99, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t ** n) ** (1.0 / n))
    return side * (x + offset)


def build_m2_gun(prefix: str, p0: tuple[float, float, float], p1: tuple[float, float, float], exterior, mats):
    """Detailed .50-cal M2 Browning machine gun (breech, perforated cooling jacket, heavy barrel, bore)."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    vec = v1 - v0
    length = vec.length
    u = vec.normalized()
    p_breech = v0 - u * min(0.12, length * 0.22)
    p_jkt = v0 + u * (length * 0.48)
    cylinder_between(
        f"{prefix}Breech", tuple(p_breech), tuple(v0 + u * 0.04),
        0.030, exterior, mats["gun_metal"], vertices=10,
    )
    cylinder_between(
        f"{prefix}Jacket", tuple(v0), tuple(p_jkt),
        0.024, exterior, mats["gun_metal"], vertices=10,
    )
    # Two subtle perforated cooling jacket rings
    for frac in (0.16, 0.34):
        pr = v0 + u * (length * frac)
        cylinder_between(
            f"{prefix}Ring{int(frac * 100)}", tuple(pr - u * 0.012), tuple(pr + u * 0.012),
            0.0265, exterior, mats["metal_strut"], vertices=10,
        )
    cylinder_between(
        f"{prefix}Barrel", tuple(p_jkt - u * 0.02), tuple(v1),
        0.015, exterior, mats["gun_metal"], vertices=10,
    )
    cylinder_between(
        f"{prefix}Bore", tuple(v1 - u * 0.004), tuple(v1 + u * 0.003),
        0.010, exterior, mats["exhaust_bore"], vertices=8,
    )


# ---------------------------------------------------------------------------
# Fuselage, Hero-Compatible Cockpit Greenhouse & Exterior Pilot Cockpit
# ---------------------------------------------------------------------------


def canopy_base_a20(st: float) -> float:
    return float(FUSELAGE_TOP(_y(st))) - 0.040


def canopy_half_width_a20(st: float) -> float:
    y = _y(st)
    z_b = canopy_base_a20(st)
    w = min(0.515, max(0.42, fuselage_side_x(y, z_b, 1.0, offset=-0.012)))
    if st > 3.87:
        w *= max(0.45, 1.0 - 0.55 * (st - 3.87) / (CANOPY_REAR_S - 3.87))
    return w


def canopy_section_a20(st: float):
    """7-point angular flat-sided USAAF A-20G greenhouse ring from +X sill over crown to -X sill."""
    y = _y(st)
    hw = canopy_half_width_a20(st)
    z_b = canopy_base_a20(st)
    z_t = max(float(CANOPY_TOP(y)), z_b + 0.05)
    f_roof = max(0.0, min(1.0, (st - WS_BOW_S) / 0.25))
    s_roof = 3.0 * f_roof * f_roof - 2.0 * f_roof * f_roof * f_roof
    x_top = min(abs(WS_BR[0]), hw * 0.48)
    z_sh = z_t - 0.018 * s_roof
    x_mid = hw + 0.58 * (x_top - hw)
    z_mid = z_b + 0.58 * (z_sh - z_b)
    return [
        (+hw, y, z_b),
        (+x_mid, y, z_mid),
        (+x_top, y, z_sh),
        (0.0, y, z_t),
        (-x_top, y, z_sh),
        (-x_mid, y, z_mid),
        (-hw, y, z_b),
    ]


def build_fuselage_and_cockpit(exterior, mats):
    """Build slab-cockpit Fuselage, NoseCowlFairing, flat-pane Armour Windscreen +
    angular 7-point USAAF Canopy (`ExteriorStatic`), and exterior pilot under `CanopyFrameLegacy`.
    """
    # 1. Fuselage loft (FUSELAGE_SEGMENTS = 28 preserved)
    rings = [section_ring(_y(st)) for st in stations(0.02, FUSELAGE_END_S, 0.22)]
    fuse = loft("Fuselage", rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=32.0)
    set_part_tag(fuse, 0)

    # 1b. Watertight opaque NoseCowlFairing bridging nose top (s = 2.80..3.10) up to windscreen sill
    hw_f = canopy_half_width_a20(WS_FOOT_S)
    zb_f = canopy_base_a20(WS_FOOT_S)
    top_edge_f = [
        (-hw_f, WS_FOOT_Y, zb_f),
        WS_FL,
        (0.0, WS_FOOT_Y, WS_FL[2]),
        WS_FR,
        (+hw_f, WS_FOOT_Y, zb_f),
    ]
    angs_cowl = [
        math.radians(150.0),
        math.radians(122.0),
        math.radians(90.0),
        math.radians(58.0),
        math.radians(30.0),
    ]
    cowl_rings, cowl_bot = [], []
    for st_c in (2.40, 2.48, 2.55, WS_FOOT_S):
        yc = _y(st_c)
        tc = (st_c - 2.40) / (WS_FOOT_S - 2.40)
        sc = 3.0 * tc * tc - 2.0 * tc * tc * tc
        row = []
        for idx_a, ang in enumerate(angs_cowl):
            px, _, pz = fuselage_surface_point(yc, ang, offset=0.985)
            tx, _, tz = top_edge_f[idx_a]
            row.append((px * (1.0 - sc) + tx * sc, yc, min(WS_FL[2], pz * (1.0 - sc) + tz * sc)))
        cowl_rings.append(row)
        px0, _, pz0 = fuselage_surface_point(yc, math.radians(154.0), offset=0.96)
        px1, _, pz1 = fuselage_surface_point(yc, math.radians(26.0), offset=0.96)
        cowl_bot.append((px0, px1, pz0, pz1))
    closed_cowl = [
        [row[4], row[3], row[2], row[1], row[0], (bx0, row[0][1], bz0 - 0.025), (bx1, row[0][1], bz1 - 0.025)]
        for row, (bx0, bx1, bz0, bz1) in zip(cowl_rings, cowl_bot)
    ]
    nose_cowl = loft("NoseCowlFairing", closed_cowl, exterior, mats["airframe"],
                     cap_start=True, cap_end=True, split_angle_deg=36.0)
    set_part_tag(nose_cowl, 0)

    # 2. Stepped Flat Windscreen, Quarter Panes & 7-Point Angular CanopyGreenhouse
    bow_ring = canopy_section_a20(WS_BOW_S)
    p_sill_r_b, p_mid_r_b = bow_ring[0], bow_ring[1]
    p_sill_l_b, p_mid_l_b = bow_ring[6], bow_ring[5]
    p_sill_r_f = (+hw_f, WS_FOOT_Y, zb_f)
    p_sill_l_f = (-hw_f, WS_FOOT_Y, zb_f)

    ws_verts = [
        WS_FR, WS_FL, WS_BL, WS_BR,
        p_sill_r_f, p_mid_r_b, p_sill_r_b,
        p_sill_l_f, p_mid_l_b, p_sill_l_b,
    ]
    ws_faces = [
        (0, 1, 2, 3),
        (4, 0, 5, 6),
        (0, 3, 5),
        (1, 7, 9, 8),
        (1, 8, 2),
    ]
    mesh_object("Windscreen", ws_verts, ws_faces, exterior, mats["glass"], smooth=False, split_angle_deg=20.0)

    for fname, fpts, frad in (
        ("WindscreenSill", [p_sill_l_f, WS_FL, WS_FR, p_sill_r_f], 0.015),
        ("WindscreenPostL", [WS_FL, WS_BL], 0.016),
        ("WindscreenPostR", [WS_FR, WS_BR], 0.016),
        ("WindscreenHeader", [WS_BL, WS_BR], 0.016),
        ("QuarterSillL", [p_sill_l_f, p_sill_l_b], 0.015),
        ("QuarterSillR", [p_sill_r_f, p_sill_r_b], 0.015),
    ):
        tube_from_points(fname, fpts, frad, exterior, mats["frame"], resolution=0)

    # 7-point Angular CanopyGlass over pilot station (7 rings in Y = 2.44 .. 1.19!)
    sts = stations(WS_BOW_S, CANOPY_REAR_S, 0.20)
    c_rings = [canopy_section_a20(st) for st in sts]
    loft("CanopyGlass", c_rings, exterior, mats["glass"], cap_start=False, cap_end=False, split_angle_deg=22.0)
    for st in (WS_BOW_S, 3.24, 3.57, 3.87, CANOPY_REAR_S - 0.05):
        tube_from_points(f"CanopyBow{st:.2f}", canopy_section_a20(st), 0.015, exterior, mats["frame"], resolution=0)
    # Longitudinal roof corner longerons, aft-only center spine (unobstructed forward skylight!), & sills
    for j_idx, rad, rname, ring_slice in (
        (0, 0.015, "CanopyRailR", c_rings),
        (2, 0.015, "CanopyHatchR", c_rings),
        (3, 0.013, "CanopyCenterSpine", c_rings[2:]),
        (4, 0.015, "CanopyHatchL", c_rings),
        (6, 0.015, "CanopyRailL", c_rings),
    ):
        tube_from_points(rname, [ring[j_idx] for ring in ring_slice], rad, exterior, mats["frame"], resolution=0)

    # 3. Exterior-only single-seat pilot cockpit interior & seated USAAF pilot under CanopyFrameLegacy
    build_exterior_pilot_cockpit(exterior, mats)


def build_exterior_pilot_cockpit(exterior, mats):
    """Exterior-view single-seat pilot cockpit & seated USAAF 9th AF pilot under `CanopyFrameLegacy`.

    `AircraftVisual.cs` sets `_legacyCanopyFrame.Visible = !HasActiveHeroCockpit`,
    so these meshes read clearly through the stepped windscreen & canopy in external/gallery
    views while vanishing 100% in hero cockpit view and never touching `ExteriorStatic`.
    """
    legacy = empty("CanopyFrameLegacy", (0.0, 1.98, 0.78), exterior)
    parts_by_mat: dict[str, list[bpy.types.Object]] = {
        "ExtCockpitInterior": [],
        "ExtCockpitDark": [],
        "ExtCockpitLeather": [],
        "ExtPilotJacket": [],
        "ExtPilotMaeWest": [],
        "ExtPilotSkin": [],
        "ExtCockpitGlass": [],
        "ExtCockpitFrame": [],
    }

    # Flush curved cockpit side glazing windows tucked cleanly along upper flanks
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        def _side_win_pt(u, v, sign=sign, off=0.008):
            s_p = 2.84 + 1.08 * u
            y_p = _y(s_p)
            _, top_p, _, _ = fuselage_station_at(y_p)
            z_p = top_p - 0.28 + 0.21 * v
            return (fuselage_side_x(y_p, z_p, sign, offset=off), y_p, z_p)

        verts = [_side_win_pt(i / 3.0, j / 2.0) for i in range(4) for j in range(3)]
        faces = [
            (i * 3 + j, i * 3 + j + 1, (i + 1) * 3 + j + 1, (i + 1) * 3 + j)
            for i in range(3) for j in range(2)
        ]
        parts_by_mat["ExtCockpitGlass"].append(
            mesh_object(f"ExtSideWin{side}", verts, faces, exterior, mats["window"], split_angle_deg=45.0)
        )
        for idx, edge in enumerate((verts[:3], verts[-3:], verts[::3], verts[2::3], verts[3:6], verts[6:9])):
            parts_by_mat["ExtCockpitFrame"].append(
                clean_tube(f"ExtSideWinFrame{side}_{idx}", edge, 0.010, exterior, mats["frame_ext"], sides=6)
            )

    # Instrument panel, glare shield, N-3B reflector gunsight, side consoles & aft armour bulkhead
    # (Drawing frame coordinates: world Z - 0.2104; CanopyGlass spans Y=1.39..2.59, Z=0.78..1.04)
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtGlareShield", (0.0, 2.50, 0.78), (0.68, 0.18, 0.036), exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtInstPanel", (0.0, 2.48, 0.68), (0.72, 0.12, 0.22), exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtGunsightBody", (0.0, 2.42, 0.85), (0.064, 0.09, 0.055), exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtCockpitGlass"].append(
        box("ExtGunsightGlass", (0.0, 2.39, 0.90), (0.064, 0.010, 0.055), exterior, mats["glass_clear"])
    )
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        parts_by_mat["ExtCockpitInterior"].append(
            box(f"ExtSideConsole{side}", (sign * 0.34, 1.96, 0.66), (0.12, 0.84, 0.18), exterior, mats["interior"])
        )
    parts_by_mat["ExtCockpitInterior"].append(
        box("ExtAftBulk", (0.0, 1.50, 0.80), (0.66, 0.055, 0.34), exterior, mats["interior"])
    )
    parts_by_mat["ExtCockpitLeather"].append(
        box("ExtHeadrest", (0.0, 1.62, 0.90), (0.18, 0.065, 0.13), exterior, mats["leather"])
    )

    # Seated single-seat USAAF 9th AF Havoc pilot (centered X=0, Y=1.86, cleanly under CanopyGlass!)
    py = 1.86
    sz = 0.42
    parts_by_mat["ExtCockpitInterior"].append(
        box("ExtPilotSeatBack", (0.0, py - 0.14, sz + 0.24), (0.34, 0.05, 0.40), exterior, mats["interior"])
    )
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtPilotYoke", (0.0, py + 0.26, sz + 0.34), (0.26, 0.025, 0.025), exterior, mats["cockpit_dark"])
    )
    parts_by_mat["ExtPilotJacket"].append(
        box("ExtPilotTorso", (0.0, py, sz + 0.24), (0.26, 0.16, 0.26), exterior, mats["pilot_jacket"])
    )
    parts_by_mat["ExtPilotJacket"].append(
        box("ExtPilotShoulders", (0.0, py + 0.01, sz + 0.36), (0.35, 0.14, 0.095), exterior, mats["pilot_jacket"])
    )
    parts_by_mat["ExtPilotMaeWest"].append(
        box("ExtPilotMaeWest", (0.0, py + 0.03, sz + 0.39), (0.21, 0.15, 0.052), exterior, mats["pilot_mae_west"])
    )
    parts_by_mat["ExtPilotSkin"].append(
        cylinder("ExtPilotNeck", (0.0, py + 0.02, sz + 0.44), 0.042, 0.052,
                 exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8)
    )
    head_rings = [
        [(rx * math.cos(a), py + 0.03 + ry * math.sin(a), sz + dz)
         for a in (math.tau * i / 12 for i in range(12))]
        for dz, rx, ry in (
            (0.45, 0.060, 0.068),
            (0.50, 0.084, 0.094),
            (0.545, 0.078, 0.086),
            (0.578, 0.038, 0.044),
        )
    ]
    parts_by_mat["ExtCockpitLeather"].append(
        loft("ExtPilotHelmet", head_rings, exterior, mats["leather"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)
    )
    parts_by_mat["ExtCockpitDark"].append(
        box("ExtPilotGoggles", (0.0, py + 0.118, sz + 0.515), (0.098, 0.024, 0.032), exterior, mats["cockpit_dark"])
    )

    for group_name, parts in parts_by_mat.items():
        if parts:
            parent_keep(maybe_join(group_name, parts, exterior), legacy)


# ---------------------------------------------------------------------------
# Wing, Horizontal Tailplane, Tall Fin & Cleanly Separated Control Surfaces
# ---------------------------------------------------------------------------


def wing_z(x: float) -> float:
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_BREAK_X)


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
    yc, yt, _theta = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(1.8) * (abs(t) ** 1.4)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def wing_section_loop(t: float, c0: float, c1: float, n_chord: int = 12):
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
    """Build A-20G mid-high wing, dihedral tailplane, tall fin & cleanly separated control surfaces."""
    mat = mats["airframe"]

    center_ts = [-0.11, -0.055, 0.0, 0.055, 0.11]
    w_ctr = loft("WingCenter", [wing_section_loop(t, 0.0, 1.0, 14) for t in center_ts],
                 exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    set_part_tag(w_ctr, 1)

    for sign, side in ((-1.0, "L"), (1.0, "R")):
        # Fixed wing torsion box (0.11..0.952, chord 0.0..0.739) with exact break at WING_BREAK_X
        box_ts = [sign * (0.11 + (0.952 - 0.11) * i / 30.0) for i in range(31)]
        box_ts = sorted(
            set(box_ts + [sign * (WING_BREAK_X / SPAN_HALF), sign * 0.558, sign * 0.582]),
            reverse=(sign < 0),
        )
        w_box = loft(f"WingFixed{side}", [wing_section_loop(t, 0.0, 0.739, 22) for t in box_ts],
                     exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_box, 1)

        # Fixed trailing-edge pier between Flap (0.558) and Aileron (0.582)
        pier_ts = [sign * t for t in ((0.582, 0.570, 0.558) if sign < 0 else (0.558, 0.570, 0.582))]
        w_pier = loft(f"WingMidPier{side}", [wing_section_loop(t, 0.738, 1.0, 8) for t in pier_ts],
                      exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_pier, 1)

        # Rounded wingtip beyond aileron (0.950..1.000, full chord)
        tip_ts = [sign * t for t in (0.950, 0.966, 0.980, 0.991, 0.997, 1.000)]
        w_tip = loft(f"WingTip{side}", [wing_section_loop(t, 0.0, 1.0, 22) for t in tip_ts],
                     exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_tip, 1)

        # Subtle wing-root fuselage fairing fillets
        fillet_rings = []
        for cf in (0.04, 0.18, 0.38, 0.62, 0.85, 0.98):
            t_in = sign * (0.68 / SPAN_HALF)
            t_out = sign * (1.04 / SPAN_HALF)
            p_u_in = wing_point(t_in, cf, True)
            p_u_out = wing_point(t_out, cf, True)
            p_l_in = wing_point(t_in, cf, False)
            p_l_out = wing_point(t_out, cf, False)
            fillet_rings.append([
                (p_u_in[0], p_u_in[1], p_u_in[2] + 0.055),
                (p_u_out[0], p_u_out[1], p_u_out[2] + 0.008),
                (p_l_out[0], p_l_out[1], p_l_out[2] - 0.008),
                (p_l_in[0], p_l_in[1], p_l_in[2] - 0.050),
            ])
        fillet = loft(f"WingRootFillet{side}", fillet_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(fillet, 6)

        # Cleanly separated Flap (0.111..0.557) & Aileron (0.583..0.950), chord 0.741..1.0
        for cname, t0, t1 in ((f"Flap{side}", 0.111, 0.557), (f"Aileron{side}", 0.583, 0.950)):
            st0, st1 = (sign * t1, sign * t0) if sign < 0 else (sign * t0, sign * t1)
            t_mid = 0.5 * (st0 + st1)
            x_mid, chord_mid, le_mid, z_mid = wing_planform(t_mid)
            hinge = (x_mid, le_mid - 0.74 * chord_mid, z_mid)
            c_rings = []
            for i in range(13):
                t = st0 + (st1 - st0) * i / 12.0
                loop = wing_section_loop(t, 0.741, 1.0, 8)
                c_rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in loop])
            ctrl = loft(cname, c_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
            ctrl.location = hinge
            set_part_tag(ctrl, 5)

        # Under-wing flap & aileron hinge fairings
        for t_h in (0.16, 0.34, 0.50, 0.64, 0.78, 0.90):
            p_lo = wing_point(sign * t_h, 0.74, False)
            box(f"WingHinge{side}_{t_h:.2f}", (p_lo[0], p_lo[1], p_lo[2] - 0.020),
                (0.024, 0.14, 0.034), exterior, mats["metal_strut"])

        # Recessed wing leading-edge landing light outboard of nacelle (|X| = 4.10 m)
        t_ll = sign * (4.10 / SPAN_HALF)
        p_hi = wing_point(t_ll, 0.018, True)
        p_lo = wing_point(t_ll, 0.018, False)
        zc_ll = 0.5 * (p_hi[2] + p_lo[2])
        cylinder(f"LandingLightRefl{side}", (p_hi[0], p_hi[1] - 0.032, zc_ll), 0.082, 0.048,
                 exterior, mats["chrome"], axis=(0, 1, 0), vertices=14)
        cylinder(f"LandingLightLens{side}", (p_hi[0], p_hi[1] + 0.002, zc_ll), 0.090, 0.018,
                 exterior, mats["glass_clear"], axis=(0, 1, 0), vertices=14)

        # Horizontal Tailplane (chord 0.0..0.698) & cleanly separated Elevator (0.701..1.0)
        xs_tail = [sign * x for x in span_stations(TAIL_SPAN_HALF, 15, 0.10)]
        if sign < 0:
            xs_tail = list(reversed(xs_tail))
        tp = loft(f"Tailplane{side}", [tail_section_loop(x, 0.0, 0.698, 14) for x in xs_tail],
                  exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(tp, 3)

        xs_ttip = [sign * x for x in (0.94 * TAIL_SPAN_HALF, 0.975 * TAIL_SPAN_HALF, TAIL_SPAN_HALF)]
        if sign < 0:
            xs_ttip = list(reversed(xs_ttip))
        ttip = loft(f"TailTip{side}", [tail_section_loop(x, 0.698, 1.0, 7) for x in xs_ttip],
                    exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(ttip, 3)

        x0, x1 = (
            (sign * 0.94 * TAIL_SPAN_HALF, sign * 0.10)
            if sign < 0
            else (sign * 0.10, sign * 0.94 * TAIL_SPAN_HALF)
        )
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        el_hinge = (x_mid, le_mid - 0.70 * (le_mid - te_mid), tail_z(x_mid))
        el_rings = []
        for i in range(11):
            x = x0 + (x1 - x0) * i / 10.0
            loop = tail_section_loop(x, 0.701, 1.0, 8)
            el_rings.append([(p[0] - el_hinge[0], p[1] - el_hinge[1], p[2] - el_hinge[2]) for p in loop])
        el = loft(f"Elevator{side}", el_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        el.location = el_hinge
        set_part_tag(el, 5)

    build_fin(exterior, mats)


def build_fin(exterior, mats):
    """Tall full-rounded A-20G vertical fin & full-height Rudder sharing one smooth dome curve.

    Matches AN 01-40AL-2 Figure 9 (4.65 m airframe height), Douglas_A-20_Havoc.svg, FM 30-30,
    and A-20G-35-DO photos: swept leading edge, smooth semi-elliptical dome peaking at z=3.590
    (z_post=3.800), and a continuous vertical rudder hinge at s=13.12 running all the way up
    into the dome with zero FinCap overhang or horizontal step (check_fin_tip.py <= 1 mm).
    """
    mat = mats["airframe"]
    outline = [
        (0.84, 11.15, 14.30),
        (1.05, 11.48, 14.24),
        (1.25, 11.60, 14.18),
        (1.55, 11.67, 14.11),
        (2.00, 11.79, 14.02),
        (2.45, 11.91, 13.92),
        (2.85, 12.02, 13.83),
        (3.10, 12.10, 13.77),
        (3.23, 12.15, 13.73),
        (3.35, 12.22, 13.64),
        (3.45, 12.33, 13.53),
        (3.52, 12.46, 13.38),
        (3.565, 12.60, 13.24),
        (3.583, 12.74, 13.132),
        (3.586, 12.78, 13.112),
        (3.590, 12.88, 13.00),
    ]
    zs = [z for z, _, _ in outline]

    def at(z: float) -> tuple[float, float]:
        if z <= zs[0]:
            return outline[0][1], outline[0][2]
        if z >= zs[-1]:
            return outline[-1][1], outline[-1][2]
        i = max(0, min(len(zs) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
        f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
        return (
            outline[i][1] + (outline[i + 1][1] - outline[i][1]) * f,
            outline[i][2] + (outline[i + 1][2] - outline[i][2]) * f,
        )

    def fin_thickness(z: float) -> float:
        t = max(0.0, min(1.0, (z - 0.84) / (3.590 - 0.84)))
        base_t = 0.082 + (0.062 - 0.082) * t
        if z > 3.50:
            u = max(0.0, min(1.0, (z - 3.50) / (3.590 - 3.50)))
            base_t *= max(0.32, math.sqrt(max(0.0, 1.0 - 0.88 * u * u)))
        return base_t

    hinge_s = RUDDER_HINGE_S
    hinge_y = _y(hinge_s)

    # 1. Fixed vertical Fin running all the way up to the rounded dome crown (z = 0.84..3.590),
    # clipped cleanly at s = hinge_s - 0.0025 wherever the rudder sits aft of the hinge.
    fin_levels = [
        0.84, 1.05, 1.25, 1.55, 1.85, 2.15, 2.45, 2.75, 2.98,
        3.10, 3.23, 3.35, 3.45, 3.52, 3.565, 3.583, 3.586, 3.590,
    ]
    fin_rings = []
    for z in fin_levels:
        le_s, te_s = at(z)
        f_te_s = min(te_s, hinge_s - 0.0025)
        full_chord = max(te_s - le_s, 0.08)
        f_chord = max(0.06, f_te_s - le_s)
        thick = fin_thickness(z)
        xs = [0.5 * (1.0 - math.cos(math.pi * k / 12.0)) for k in range(13)]
        ring = []
        for xc in xs:
            sp = le_s + xc * f_chord
            xc_full = min(0.96, (sp - le_s) / full_chord)
            hw = naca_offset(0.0, 0.4, thick, xc_full)[1] * full_chord
            ring.append((hw, _y(sp), z))
        for xc in reversed(xs[1:-1]):
            sp = le_s + xc * f_chord
            xc_full = min(0.96, (sp - le_s) / full_chord)
            hw = naca_offset(0.0, 0.4, thick, xc_full)[1] * full_chord
            ring.append((-hw, _y(sp), z))
        fin_rings.append(ring)
    fin = loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    set_part_tag(fin, 4)

    # 2. Full-height single Rudder matching exact NACA airfoil cross-section & rounded dome curve
    # from z = 0.88 up to z = 3.5845 where te_s(z) meets the vertical hinge line (5 mm gap, 0 step!).
    hinge_z = 2.05
    rudder_levels = [
        0.88, 1.05, 1.25, 1.55, 1.85, 2.15, 2.45, 2.75, 2.98,
        3.10, 3.23, 3.35, 3.45, 3.52, 3.565, 3.580, 3.5845,
    ]
    rudder_rings = []
    for z in rudder_levels:
        le_s, te_s = at(z)
        r_le_s = hinge_s + 0.0025
        full_chord = max(te_s - le_s, 0.08)
        r_chord = max(0.006, te_s - r_le_s)
        thick = fin_thickness(z)
        hf = max(0.05, min(0.92, (r_le_s - le_s) / full_chord))
        hw_h = naca_offset(0.0, 0.4, thick, hf)[1] * full_chord
        nose_len = min(hw_h * 0.85, r_chord * 0.30)
        pts_r = []
        for k in range(4):
            ang = 0.5 * math.pi * k / 3.0
            sp = r_le_s + nose_len * (1.0 - math.cos(ang))
            hw = hw_h * math.sin(ang)
            pts_r.append((hw, _y(sp) - hinge_y, z - hinge_z))
        for k in range(1, 9):
            u = k / 8.0
            sp = r_le_s + nose_len + (r_chord - nose_len) * u
            xc_full = min(1.0, (sp - le_s) / full_chord)
            hw = naca_offset(0.0, 0.4, thick, xc_full)[1] * full_chord
            pts_r.append((hw, _y(sp) - hinge_y, z - hinge_z))
        pts_l = [(-x, y, zp) for x, y, zp in reversed(pts_r[1:-1])]
        rudder_rings.append(pts_r + pts_l)
    rudder = loft("Rudder", rudder_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    rudder.location = (0.0, hinge_y, hinge_z)
    set_part_tag(rudder, 5)

    for z_h in (1.28, 2.05, 2.82):
        box(f"FinHinge_{z_h:.2f}", (0.0, hinge_y, z_h), (0.068, 0.044, 0.022),
            exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# Twin 14-Cylinder Wright R-2600-23 Twin Cyclones & Hamilton Standard Props
# ---------------------------------------------------------------------------


def nacelle_centre_z(st: float) -> float:
    """A-20G nacelle axis sits level on the shoulder wing."""
    return NACELLE_Z


def build_engines(exterior, mats):
    """Twin 14-cylinder Wright R-2600-23 Twin Cyclone radial engines:
    - Sculpted 36-segment open NACA cowlings & streamlined A-20G nacelles
    - Rolled brushed-aluminum NACA intake lips + deep dark engine baffle plates
    - Exposed double-row 14-cylinder finned radials (7 front + 7 staggered rear),
      cooling fins, cast rocker heads, 28 chrome pushrods, cast crankcase domes,
      ignition rings, twin magnetos & hot-steel collector rings
    - 12 tangential flared cooling cowl-flap louver petals per cowl
    - Dorsal carburetor air intake scoops & ventral oil-cooler radiator ducts + exit doors
    - Swept individual radial ejector exhaust stacks + shrouds + dark bores
    - Twin 3-blade Hamilton Standard Hydromatic propellers (3.51 m dia) with conical
      hubs/spinners, machined root cuffs, twisted airfoil blades & crisp yellow tips
    """
    for sign, suffix in ((-1.0, "L"), (1.0, "R")):
        x = sign * NACELLE_X
        front = NACELLE_FRONT_S
        r_cowl = NACELLE_RADIUS  # 0.69 m

        # 1. Open NACA Radial Cowling & Sleek Tapered A-20G Nacelle (with rounded teardrop tail)
        nac_profile = [
            (front + 0.01, r_cowl * 0.96),
            (front + 0.09, r_cowl),
            (front + 0.42, r_cowl * 1.02),
            (front + 0.95, r_cowl * 1.03),
            (front + 1.28, r_cowl * 1.02),
            (6.00, 0.68),
            (6.80, 0.63),
            (7.60, 0.53),
            (8.35, 0.34),
            (8.88, 0.17),
            (9.04, 0.11),
            (NACELLE_REAR_S, 0.035),
        ]
        nac_rings = [
            ellipse_y(x, _y(st), nacelle_centre_z(st), r, r * 0.92, n=48)
            for st, r in nac_profile
        ]
        nac = loft(f"Nacelle{suffix}", nac_rings, exterior, mats["airframe"],
                   cap_start=False, cap_end=True, split_angle_deg=36.0)
        set_part_tag(nac, 2)

        # Rolled brushed-aluminum NACA intake lip + deep dark baffle backing plate
        lip_rings = [
            ellipse_y(x, _y(front - 0.02), NACELLE_Z, r_cowl * 0.90, r_cowl * 0.83, 40),
            ellipse_y(x, _y(front + 0.02), NACELLE_Z, r_cowl * 0.965, r_cowl * 0.89, 40),
            ellipse_y(x, _y(front + 0.10), NACELLE_Z, r_cowl * 0.76, r_cowl * 0.70, 40),
            ellipse_y(x, _y(front + 0.22), NACELLE_Z, r_cowl * 0.70, r_cowl * 0.65, 40),
        ]
        loft(f"CowlLip{suffix}", lip_rings, exterior, mats["metal_hub"],
             cap_start=False, cap_end=False, split_angle_deg=48.0)
        cylinder(f"CowlBaffle{suffix}", (x, _y(front + 0.58), NACELLE_Z), r_cowl * 0.68, 0.05,
                 exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=24)

        # 12 tangential flared cooling cowl-flap louver petals around cowl trailing edge
        z_cf = nacelle_centre_z(front + 1.08)
        y_cf0 = _y(front + 0.96)
        y_cf1 = _y(front + 1.20)
        for cf_i in range(12):
            ang = math.tau * cf_i / 12.0 + math.pi / 12.0
            if abs(math.sin(ang) - 1.0) < 0.08 or abs(math.sin(ang) + 1.0) < 0.08:
                continue
            d_ang = math.tau / 12.0 * 0.42
            r_f0 = r_cowl * 1.01
            r_f1 = r_cowl * 1.045
            p_pts = []
            for a_p in (ang - d_ang, ang + d_ang):
                ca, sa = math.cos(a_p), math.sin(a_p)
                p_pts.append((x + r_f0 * ca, y_cf0, z_cf + r_f0 * 0.94 * sa))
            for a_p in (ang + d_ang, ang - d_ang):
                ca, sa = math.cos(a_p), math.sin(a_p)
                p_pts.append((x + r_f1 * ca, y_cf1, z_cf + r_f1 * 0.94 * sa))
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

        # Dorsal carburetor air intake scoop atop cowling
        carb_rings = [
            ellipse_y(x, _y(front + d), NACELLE_Z + r_cowl * 0.89 + dz, rx, rz, 14)
            for d, rx, rz, dz in (
                (0.14, 0.098, 0.034, 0.006),
                (0.36, 0.110, 0.040, 0.012),
                (0.74, 0.090, 0.032, 0.008),
                (1.08, 0.026, 0.012, 0.002),
            )
        ]
        carb = loft(f"CarbScoop{suffix}", carb_rings, exterior, mats["airframe"],
                    cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(carb, 2)
        box(f"CarbMouth{suffix}", (x, _y(front + 0.135), NACELLE_Z + r_cowl * 0.89 + 0.008),
            (0.140, 0.028, 0.046), exterior, mats["exhaust_bore"])
        box(f"CarbSplitter{suffix}", (x, _y(front + 0.130), NACELLE_Z + r_cowl * 0.89 + 0.008),
            (0.012, 0.034, 0.044), exterior, mats["metal_hub"])

        # Ventral oil-cooler radiator scoop & exit door under nacelle
        oil_rings = [
            ellipse_y(x, _y(front + d), nacelle_centre_z(front + d) - r_cowl * 0.85 - dz, rx, rz, 14)
            for d, rx, rz, dz in (
                (0.24, 0.135, 0.044, 0.006),
                (0.48, 0.172, 0.060, 0.014),
                (0.92, 0.178, 0.062, 0.015),
                (1.36, 0.145, 0.050, 0.010),
                (1.74, 0.078, 0.026, 0.004),
            )
        ]
        oil_duct = loft(f"OilCoolerDuct{suffix}", oil_rings, exterior, mats["airframe"],
                        cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(oil_duct, 2)
        box(f"OilCoolerMouth{suffix}", (x, _y(front + 0.235), NACELLE_Z - r_cowl * 0.85 - 0.008),
            (0.195, 0.034, 0.064), exterior, mats["exhaust_bore"])
        box(f"OilCoolerCore{suffix}", (x, _y(front + 0.250), NACELLE_Z - r_cowl * 0.85 - 0.008),
            (0.168, 0.020, 0.050), exterior, mats["metal_strut"])
        box(f"OilCoolerExit{suffix}", (x, _y(front + 1.46), nacelle_centre_z(front + 1.46) - r_cowl * 0.85 - 0.020),
            (0.18, 0.14, 0.016), exterior, mats["metal_strut"])

        # Wright R-2600-23 swept individual radial ejector exhaust stacks + shrouds + bores (both flanks!)
        for k in (-1.0, 1.0):
            sh_s0, sh_s1 = front + 0.50, front + 1.42
            ang_ex = math.radians(-38.0)
            r_ex = r_cowl * 0.99
            sh_mid = 0.5 * (sh_s0 + sh_s1)
            box(
                f"ExhaustShroud{suffix}_{k:+.0f}",
                (x + k * r_ex * math.cos(ang_ex), _y(sh_mid), nacelle_centre_z(sh_mid) + r_ex * 0.94 * math.sin(ang_ex)),
                (0.055, 0.94, 0.10),
                exterior,
                mats["cowl_flap"],
            )
            for i in range(6):
                st = front + 0.54 + 0.158 * i
                base = (
                    x + k * (r_cowl * 0.97) * math.cos(ang_ex),
                    _y(st),
                    nacelle_centre_z(st) + (r_cowl * 0.97) * 0.94 * math.sin(ang_ex),
                )
                tip = (base[0] + k * 0.095, base[1] - 0.13, base[2] - 0.048)
                cylinder_between(f"Exhaust{suffix}_{k:+.0f}_{i}", base, tip, 0.029,
                                 exterior, mats["exhaust"], vertices=8)
                cylinder(f"ExhaustBore{suffix}_{k:+.0f}_{i}", tip, 0.022, 0.012,
                         exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=8)

        # 2. Exposed 14-Cylinder Double-Row Wright R-2600-23 Twin Cyclone!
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
        for row_idx, (y_row, phase, fin_cnt) in enumerate(((y_eng - 0.02, 0.0, 6), (y_eng - 0.16, math.pi / 7.0, 4))):
            for ci in range(7):
                a = math.pi * 0.5 + math.tau * ci / 7.0 + phase
                ca, sa = math.cos(a), math.sin(a)
                tx, tz = -sa, ca
                cylinder_between(
                    f"CycloneCyl{suffix}_r{row_idx}_{ci}",
                    (x + 0.18 * ca, y_row, NACELLE_Z + 0.18 * sa),
                    (x + r_cyl_outer * ca, y_row, NACELLE_Z + r_cyl_outer * sa),
                    0.060, exterior, mats["engine_iron"], vertices=16,
                )
                for fi in range(fin_cnt):
                    rf = 0.22 + fi * 0.038
                    cylinder_between(
                        f"CycloneFin{suffix}_r{row_idx}_{ci}_{fi}",
                        (x + (rf - 0.007) * ca, y_row, NACELLE_Z + (rf - 0.007) * sa),
                        (x + (rf + 0.007) * ca, y_row, NACELLE_Z + (rf + 0.007) * sa),
                        0.076, exterior, mats["engine_iron"], vertices=16,
                    )
                cylinder_between(
                    f"CycloneHead{suffix}_r{row_idx}_{ci}",
                    (x + (r_cyl_outer - 0.030) * ca, y_row, NACELLE_Z + (r_cyl_outer - 0.030) * sa),
                    (x + (r_cyl_outer + 0.044) * ca, y_row, NACELLE_Z + (r_cyl_outer + 0.044) * sa),
                    0.066, exterior, mats["metal_strut"], vertices=12,
                )
                if row_idx == 0:
                    for ps in (-0.025, 0.025):
                        cylinder_between(
                            f"CyclonePushrod{suffix}_{ci}_{ps:+.2f}",
                            (x + 0.175 * ca + tx * ps * 0.72, y_row + 0.052, NACELLE_Z + 0.175 * sa + tz * ps * 0.72),
                            (x + r_cyl_outer * ca + tx * ps, y_row + 0.034, NACELLE_Z + r_cyl_outer * sa + tz * ps),
                            0.0078, exterior, mats["chrome"], vertices=10,
                        )

        # 3. 3-Blade Hamilton Standard Hydromatic Propeller (3.51 m diameter)
        prop_y = _y(PROP_S)
        prop = empty(f"Propeller{suffix}", (x, prop_y, NACELLE_Z), exterior)

        # Compact Hamilton Standard conical dome hub & spinner (leaves 14-cyl radial cleanly visible!)
        spinner_rings = [
            ellipse_y(x, _y(st), NACELLE_Z, r, r, 24)
            for st, r in (
                (SPINNER_TIP_S, 0.016),
                (3.50, 0.086),
                (3.62, 0.150),
                (3.76, 0.200),
                (front - 0.02, 0.230),
            )
        ]
        spinner = loft(f"PropellerSpinner{suffix}", spinner_rings, exterior, mats["spinner"],
                       cap_start=True, cap_end=True, split_angle_deg=45.0)
        parent_keep(spinner, prop)
        hub_dome = cylinder(f"PropellerHubDome{suffix}", (x, _y(3.52), NACELLE_Z), 0.095, 0.14,
                            exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=18)
        parent_keep(hub_dome, prop)

        blade_sec = (
            (-0.50, 0.00), (-0.34, 0.42), (-0.08, 0.50), (0.22, 0.40), (0.46, 0.14),
            (0.50, 0.00), (0.44, -0.14), (0.14, -0.34), (-0.18, -0.38), (-0.40, -0.28),
        )
        blade_body_stations = (
            (0.22, 0.135, 44.0, 0.052),
            (0.46, 0.225, 38.0, 0.044),
            (0.82, 0.295, 31.5, 0.035),
            (1.18, 0.280, 25.5, 0.027),
            (1.48, 0.220, 21.0, 0.019),
            (1.61, 0.175, 19.0, 0.015),
        )
        blade_tip_stations = (
            (1.61, 0.175, 19.0, 0.015),
            (1.70, 0.118, 17.5, 0.012),
            (PROP_RADIUS, 0.036, 16.0, 0.009),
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
                    (x + rx * 0.16, prop_y, NACELLE_Z + rz * 0.16),
                    (x + rx * 0.32, prop_y, NACELLE_Z + rz * 0.32),
                    0.056, exterior, mats["metal_hub"], vertices=10,
                )
            )

        parent_keep(join_meshes(f"PropellerBlades{suffix}", blade_meshes, exterior), prop)
        parent_keep(join_meshes(f"PropellerBladesTips{suffix}", tip_meshes, exterior), prop)
        parent_keep(join_meshes(f"PropellerBladesCuffs{suffix}", cuff_meshes, exterior), prop)


# ---------------------------------------------------------------------------
# Articulated Tricycle Undercarriage (Main Gear + Steerable Nose Gear)
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    """Articulated Douglas A-20G tricycle undercarriage at exact GROUND_Z = -2.24 m:
    - Main gear (`GearMainL/R`): twin oleo struts, chrome pistons, retracting A-frame
      drag braces, scissor links, arched mudguards, hydraulic brake hoses, bolted hubs,
      contoured diamond-tread tyres, open Zinc Chromate nacelle wheel wells & doors.
    - Steerable nose gear (`GearTail`): anchored cleanly inside recessed nose wheel well
      (z = -0.86 m, fixing legacy floating bug!), oleo strut, chrome piston, shimmy damper,
      retracting drag brace, scissor links, twin fork, bolted hub, contoured nosewheel & doors.
    Preserves ALL existing contract node names (`GearMainL/R`, `GearLegL/R`, `GearAxleL/R`,
    `GearWheelL/R`, `GearHubL/R`, `GearTail`, `GearNoseLeg`, `GearNoseAxle`, `GearNoseWheel`,
    `GearNoseHub`).
    """
    for sign, suffix in ((-1.0, "L"), (1.0, "R")):
        x = sign * MAIN_LEG_X
        wy = _y(MAIN_WHEEL_S)  # -0.34 m
        top_z = NACELLE_Z - 0.42  # +0.205 m (cleanly inside lower nacelle belly)
        axle_z = MAIN_AXLE_Z      # -1.681 m
        rad = MAIN_WHEEL_RADIUS   # 0.559 m -> bottom EXACT -2.240 m!
        wid = 0.33
        pivot = empty(f"GearMain{suffix}", (x, wy + 0.48, top_z), exterior)

        # Open recessed Zinc Chromate nacelle wheel bay
        box(f"NacelleWell{suffix}", (x, wy + 0.24, top_z - 0.10), (0.48, 0.88, 0.08),
            exterior, mats["wheel_well"])
        box(f"NacelleWellDark{suffix}", (x, wy + 0.24, top_z - 0.08), (0.40, 0.76, 0.06),
            exterior, mats["exhaust_bore"])

        leg_parts = []
        mudguard_parts = []
        chrome_parts = []
        detail_parts = []

        for ds in (-1.0, 1.0):
            mudguard_parts.append(
                box(f"GearDoor{suffix}_{ds:+.0f}", (x + ds * 0.33, wy + 0.24, top_z - 0.38),
                    (0.020, 0.88, 0.34), exterior, mats["cowl_flap"])
            )

        leg_parts.append(cylinder(f"GearTrunnion{suffix}", (x, wy + 0.48, top_z),
                                  0.052, 0.46, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12))
        leg_parts.append(cylinder(f"GearCrossBrace{suffix}", (x, wy + 0.16, -1.06),
                                  0.034, 0.40, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))

        for delta in (-0.21, 0.21):
            p_top = (x + delta, wy + 0.48, top_z)
            p_mid = (x + delta * 0.96, wy + 0.14, -1.16)
            p_bot = (x + delta * 0.90, wy, axle_z)
            leg_parts.append(cylinder_between(f"GearOleoBarrel{suffix}_{delta:+.2f}", p_top, p_mid,
                                              0.055, exterior, mats["metal_strut"], vertices=14))
            chrome_parts.append(cylinder_between(f"GearOleoPiston{suffix}_{delta:+.2f}", p_mid, p_bot,
                                                 0.039, exterior, mats["chrome"], vertices=12))
            leg_parts.append(cylinder_between(
                f"GearDragStrut{suffix}_{delta:+.2f}",
                (x + delta * 0.86, wy - 0.56, top_z - 0.06),
                (x + delta * 0.96, wy + 0.14, -1.08),
                0.032, exterior, mats["metal_strut"], vertices=10,
            ))

        leg_parts.append(cylinder_between(
            f"GearDiagA{suffix}", (x - 0.20, wy + 0.36, -0.32), (x + 0.19, wy + 0.14, -1.06),
            0.018, exterior, mats["metal_strut"], vertices=8,
        ))
        leg_parts.append(cylinder_between(
            f"GearDiagB{suffix}", (x + 0.20, wy + 0.36, -0.32), (x - 0.19, wy + 0.14, -1.06),
            0.018, exterior, mats["metal_strut"], vertices=8,
        ))
        knee = (x + 0.19, wy - 0.22, -1.42)
        leg_parts.append(cylinder_between(f"GearScissorUp{suffix}", (x + 0.19, wy + 0.12, -1.18), knee,
                                          0.016, exterior, mats["metal_strut"], vertices=8))
        leg_parts.append(cylinder_between(f"GearScissorLo{suffix}", knee, (x + 0.18, wy - 0.02, -1.62),
                                          0.016, exterior, mats["metal_strut"], vertices=8))

        # Arched mudguard over main tyre crown
        mg_rings = []
        for k in range(7):
            a = math.radians(38.0 + k * 17.0)
            rm = rad + 0.040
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
                (x - sign * 0.22, wy + 0.42, -0.20),
                (x - sign * 0.23, wy + 0.22, -0.84),
                (x - sign * 0.22, wy + 0.08, -1.36),
                (x - sign * 0.18, wy, axle_z),
            ],
            0.011, exterior, mats["dark_ext"], sides=6,
        ))
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                detail_parts.append(cylinder(
                    f"GearBolt{suffix}_{bi}_{fs:+.0f}",
                    (x + fs * wid * 0.49, wy + 0.165 * math.cos(ba), axle_z + 0.165 * math.sin(ba)),
                    0.014, 0.018, exterior, mats["dark_ext"], axis=(1, 0, 0), vertices=6,
                ))

        leg_obj = join_meshes(f"GearLeg{suffix}", leg_parts, exterior)
        axle_obj = cylinder_between(f"GearAxle{suffix}", (x - 0.25, wy, axle_z),
                                    (x + 0.25, wy, axle_z), 0.052, exterior, mats["metal_hub"], vertices=14)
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
                                   exterior, mats["tyre"], radial_seg=36, diamond_tread=True)

        parent_keep(leg_obj, pivot)
        parent_keep(axle_obj, pivot)
        parent_keep(hub_obj, pivot)
        parent_keep(wheel_obj, pivot)
        parent_keep(join_meshes(f"GearChrome{suffix}", chrome_parts, exterior), pivot)
        parent_keep(mudguard, pivot)
        parent_keep(join_meshes(f"GearDetail{suffix}", detail_parts, exterior), pivot)

    # --- Steerable Tricycle Nose Gear (`GearTail`) ---
    # Anchored cleanly inside fuselage nose belly (z_bottom at s=1.74 is -0.91 m!)
    ny = _y(NOSE_WHEEL_S)  # +3.62 m
    ntop = (0.0, ny - 0.06, -0.84)
    nmid = (0.0, ny - 0.01, -1.56)
    nrad = NOSE_WHEEL_RADIUS  # 0.330 m -> bottom EXACT -2.240 m!
    nwid = 0.22
    naxle_z = NOSE_AXLE_Z     # -1.910 m
    nose = empty("GearTail", ntop, exterior)

    box("NoseWheelWell", (0.0, ny - 0.14, -0.88), (0.34, 0.68, 0.07), exterior, mats["wheel_well"])
    box("NoseWheelWellDark", (0.0, ny - 0.14, -0.86), (0.26, 0.58, 0.05), exterior, mats["exhaust_bore"])

    nleg_parts = [
        cylinder_between("NoseOleoUpper", ntop, nmid, 0.062, exterior, mats["metal_strut"], vertices=14),
        cylinder_between("NoseDragBrace", (0.0, ny - 0.56, -0.92), (0.0, ny - 0.03, -1.40),
                         0.032, exterior, mats["metal_strut"], vertices=10),
        box("NoseForkCrown", (0.0, ny + 0.02, -1.72), (0.27, 0.092, 0.044), exterior, mats["metal_strut"]),
        cylinder_between("NoseForkL", (-0.132, ny + 0.02, -1.72), (-0.132, ny, naxle_z),
                         0.024, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("NoseForkR", (0.132, ny + 0.02, -1.72), (0.132, ny, naxle_z),
                         0.024, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("NoseScissorUp", (0.0, ny + 0.04, -1.56), (0.0, ny + 0.18, -1.65),
                         0.014, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("NoseScissorLo", (0.0, ny + 0.18, -1.65), (0.0, ny + 0.04, -1.73),
                         0.014, exterior, mats["metal_strut"], vertices=8),
    ]
    nchrome_parts = [
        cylinder_between("NoseOleoPiston", nmid, (0.0, ny + 0.02, -1.72), 0.042,
                         exterior, mats["chrome"], vertices=12),
        cylinder("NoseShimmyRod", (0.0, ny + 0.08, -1.53), 0.012, 0.19,
                 exterior, mats["chrome"], axis=(1, 0, 0), vertices=8),
    ]
    ndetail_parts = [
        box("NoseShimmyDamper", (0.0, ny + 0.08, -1.53), (0.12, 0.066, 0.058),
            exterior, mats["dark_ext"]),
        clean_tube(
            "NoseHydLine",
            [(0.05, ny - 0.06, -0.94), (0.06, ny - 0.03, -1.30), (0.06, ny + 0.04, -1.53)],
            0.009, exterior, mats["dark_ext"], sides=6,
        ),
    ]
    for bi in range(6):
        ba = math.tau * bi / 6.0
        for fs in (-1.0, 1.0):
            ndetail_parts.append(cylinder(
                f"NoseBolt_{bi}_{fs:+.0f}",
                (fs * nwid * 0.49, ny + 0.098 * math.cos(ba), naxle_z + 0.098 * math.sin(ba)),
                0.011, 0.015, exterior, mats["dark_ext"], axis=(1, 0, 0), vertices=6,
            ))

    nleg_obj = join_meshes("GearNoseLeg", nleg_parts, exterior)
    naxle_obj = cylinder_between("GearNoseAxle", (-0.185, ny, naxle_z),
                                 (0.185, ny, naxle_z), 0.038, exterior, mats["metal_hub"], vertices=12)
    nhub_obj = join_meshes("GearNoseHub", [
        cylinder("GearNoseHubMain", (0.0, ny, naxle_z), nrad * 0.44, nwid * 0.94,
                 exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=20),
        cylinder("GearNoseHubCap", (0.0, ny, naxle_z), nrad * 0.20, nwid * 1.08,
                 exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=12),
    ], exterior)
    nwheel_obj = contoured_tyre("GearNoseWheel", (0.0, ny, naxle_z), nrad, nwid,
                                exterior, mats["tyre"], radial_seg=32, diamond_tread=True)
    ndoor_obj = join_meshes("GearNoseDoors", [
        box("GearNoseDoorL", (-0.20, ny - 0.14, -1.04), (0.018, 0.68, 0.26), exterior, mats["cowl_flap"]),
        box("GearNoseDoorR", (0.20, ny - 0.14, -1.04), (0.018, 0.68, 0.26), exterior, mats["cowl_flap"]),
    ], exterior)

    parent_keep(nleg_obj, nose)
    parent_keep(naxle_obj, nose)
    parent_keep(nhub_obj, nose)
    parent_keep(nwheel_obj, nose)
    parent_keep(ndoor_obj, nose)
    parent_keep(join_meshes("GearNoseChrome", nchrome_parts, exterior), nose)
    parent_keep(join_meshes("GearNoseDetail", ndetail_parts, exterior), nose)


# ---------------------------------------------------------------------------
# Solid 6-Gun Nose, Martin 250CE Dorsal Turret, Ventral Tunnel Gun & Details
# ---------------------------------------------------------------------------


def build_nose_guns_turrets_and_details(exterior, mats):
    """Build the iconic solid 6-gun A-20G nose, Martin 250CE dorsal turret,
    ventral .50 tunnel gun & glazing, DF loop, antenna mast/wires, chrome pitot & nav lights.
    """
    # --- 1. Iconic Solid 6-Gun Attack Nose (6 staggered .50-cal M2 guns in recessed cheek troughs) ---
    # 3 staggered guns per side cleanly tucked in the sculpted solid nose cheeks:
    # (gun_idx, z_pos, s_exit, s_muzzle, s_trough_aft)
    gun_layout = (
        (0, 0.02, 0.72, 0.28, 1.56),   # Upper pair
        (1, -0.18, 0.56, 0.14, 1.44),  # Mid pair (longest reach near nose widest breadth)
        (2, -0.38, 0.46, 0.10, 1.34),  # Lower pair (cleanly above belly line -> 0 chin overhang!)
    )
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        for gi, gz, s_exit, s_muz, s_aft in gun_layout:
            y_exit = _y(s_exit)
            y_muz = _y(s_muz)
            y_aft = _y(s_aft)
            x_exit = fuselage_side_x(y_exit, gz, sign, offset=0.004)
            x_aft = fuselage_side_x(y_aft, gz, sign, offset=0.002)

            # Deeply recessed dark gun blast trough channel + machined aluminum blast fairing collar
            trough_rings = []
            for frac, rad_t in ((0.0, 0.036), (0.30, 0.038), (0.72, 0.030), (1.0, 0.014)):
                yt = y_exit + (y_aft - y_exit) * frac
                xt = fuselage_side_x(yt, gz, sign, offset=0.006 - 0.004 * frac)
                trough_rings.append([
                    (xt + sign * rad_t * 0.55 * math.cos(a), yt, gz + rad_t * math.sin(a))
                    for a in (math.tau * k / 12 for k in range(12))
                ])
            loft(f"NoseGunTrough{side}{gi}", trough_rings, exterior, mats["exhaust_bore"],
                 cap_start=True, cap_end=True, split_angle_deg=48.0)

            # Forward blast-tube stainless steel fairing bezel at exit port
            cylinder_between(
                f"NoseGunFairing{side}{gi}",
                (x_exit - sign * 0.012, y_exit - 0.12, gz),
                (x_exit + sign * 0.004, y_exit + 0.08, gz),
                0.034, exterior, mats["metal_strut"], vertices=12,
            )

            # Perforated .50-cal M2 Browning barrel protruding cleanly from blast fairing
            build_m2_gun(
                f"NoseGun{side}{gi}",
                (x_exit - sign * 0.006, y_exit - 0.06, gz),
                (x_exit + sign * 0.008, y_muz, gz - 0.004),
                exterior, mats,
            )

        # Flush stainless latches along hinged gun-bay access panel edges (Y=3.25..4.55)
        for ly in (3.55, 3.90, 4.25):
            lx = fuselage_side_x(ly, 0.34, sign, offset=0.005)
            box(f"NoseLatch{side}_{ly:.2f}", (lx, ly, 0.34), (0.008, 0.048, 0.018),
                exterior, mats["metal_hub"])

    # Gun-camera lens bezel & optical glass low on nose tip (s = 0.08, Z = -0.06)
    y_cam = _y(0.08)
    cylinder("NoseCameraBezel", (0.0, y_cam, -0.06), 0.056, 0.045,
             exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=14)
    cylinder("NoseCameraLens", (0.0, y_cam + 0.018, -0.06), 0.042, 0.018,
             exterior, mats["glass_clear"], axis=(0, 1, 0), vertices=14)

    # --- 2. Martin 250CE-10 Twin-.50 Dorsal Turret at Aft Fuselage Station ---
    dy = _y(DORSAL_TURRET_S)  # -2.29 m (aft fuselage station right behind wing box)
    _, d_top, _, _ = fuselage_station_at(dy)
    d_base_z = d_top - 0.04  # 0.86 m -> static collar z_post [1.059, 1.131] for exterior_hide_cap.py!
    # Horizontal circular turret base ring & collar stays static on fuselage spine
    cylinder("DorsalTurretCollar", (0.0, dy, d_base_z + 0.025), 0.51, 0.072,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=32)

    # Pre-shift pivot so shift_to_cog() (+COG_Z_SHIFT) seats ExteriorHideCap_dorsal at exact (0, -2.29, +1.25)!
    _cap_dorsal, yaw_dorsal, pitch_dorsal = _create_ext_turret(
        "dorsal", (0.0, -2.29, 1.25 - COG_Z_SHIFT), rest_az_deg=180.0, rest_el_deg=0.0, collection=exterior,
    )
    before_dorsal_yaw = set(collection_objects(exterior))
    # Raised rotating aluminum turret skirt/ring (z_pre = 0.89..0.96) + full hemispherical
    # Martin 250CE-10 Perspex bubble dome (z_pre = 0.955..1.355, z_post = 1.565, rising
    # 0.455 m proud above the turret deck & 0.565 m above the aft spine, matching USAF A-20G-35-DO photos!)
    skirt_rings = [
        [(r * math.cos(a), dy + r * math.sin(a), z_s)
         for a in (i * math.tau / 32 for i in range(32))]
        for z_s, r in ((0.89, 0.505), (0.925, 0.498), (0.960, 0.488))
    ]
    loft("DorsalTurretSkirt", skirt_rings, exterior, mats["frame_ext"],
         cap_start=False, cap_end=False, split_angle_deg=42.0)

    dome_base_z = 0.955
    dome_h = 0.40
    dorsal_rings = [
        [(0.475 * w * math.cos(a), dy + 0.485 * w * math.sin(a), dome_base_z + h * dome_h)
         for a in (i * math.tau / 32 for i in range(32))]
        for h, w in (
            (0.00, 1.000),
            (0.22, 0.976),
            (0.45, 0.893),
            (0.66, 0.751),
            (0.83, 0.558),
            (0.94, 0.341),
            (1.00, 0.120),
        )
    ]
    loft("DorsalTurretGlass", dorsal_rings, exterior, mats["glass_clear"],
         cap_start=False, cap_end=True, split_angle_deg=50.0)
    clean_tube("DorsalTurretSill", dorsal_rings[0] + dorsal_rings[0][:1], 0.016,
               exterior, mats["frame_ext"], sides=6)
    clean_tube("DorsalTurretWaistRing", dorsal_rings[2] + dorsal_rings[2][:1], 0.011,
               exterior, mats["frame_ext"], sides=6)
    clean_tube("DorsalTurretCrownRing", dorsal_rings[5] + dorsal_rings[5][:1], 0.009,
               exterior, mats["frame_ext"], sides=6)
    for idx in (2, 7, 13, 19, 25, 30):
        clean_tube(f"DorsalTurretBow{idx}", [ring[idx] for ring in dorsal_rings], 0.010,
                   exterior, mats["frame_ext"], sides=6)
    box("DorsalTurretCradle", (0.0, dy, dome_base_z + 0.05), (0.38, 0.25, 0.15),
        exterior, mats["cockpit_dark"])
    for side in (-1.0, 1.0):
        box(f"DorsalAmmoBox{side:+.0f}", (side * 0.26, dy + 0.03, dome_base_z + 0.07),
            (0.11, 0.23, 0.16), exterior, mats["interior"])
    box("DorsalArmorBack", (0.0, dy + 0.21, dome_base_z + 0.12), (0.32, 0.04, 0.24),
        exterior, mats["interior"])
    cylinder("DorsalGunnerHelmet", (0.0, dy + 0.09, dome_base_z + 0.21), 0.078, 0.120,
             exterior, mats["leather"], axis=(0, 0, 1), vertices=12)
    _attach_grouped_local(
        "ExtDorsalDome",
        [o for o in collection_objects(exterior) if o not in before_dorsal_yaw and o.type == "MESH"],
        yaw_dorsal, exterior,
    )

    before_dorsal_pitch = set(collection_objects(exterior))
    for side in (-1.0, 1.0):
        build_m2_gun(
            f"DorsalGun{side:+.0f}",
            (side * 0.102, dy - 0.04, dome_base_z + 0.105),
            (side * 0.102, dy - 0.88, dome_base_z + 0.105),
            exterior, mats,
        )
    _attach_grouped_local(
        "ExtDorsalGuns",
        [o for o in collection_objects(exterior) if o not in before_dorsal_pitch and o.type == "MESH"],
        pitch_dorsal, exterior,
    )

    # --- 3. Ventral .50-Cal Tunnel Gun & Glazed Blister ---
    vy = _y(VENTRAL_GUN_S)
    _, _, v_bot, _ = fuselage_station_at(vy)
    v_rings = [
        ellipse_y(0.0, _y(st), v_bot + 0.04 - dz, rx, rz, 16)
        for st, rx, rz, dz in (
            (5.75, 0.06, 0.020, 0.00),
            (5.98, 0.18, 0.046, 0.008),
            (6.35, 0.20, 0.052, 0.012),
            (6.65, 0.15, 0.042, 0.008),
            (6.85, 0.04, 0.016, 0.00),
        )
    ]
    vb = loft("VentralBlister", v_rings, exterior, mats["airframe"],
              cap_start=True, cap_end=True, split_angle_deg=44.0)
    set_part_tag(vb, 0)

    # Pre-shift pivot so shift_to_cog() seats ExteriorHideCap_ventral at exact (0, -0.95, -0.825)!
    cap_vent, _yaw_vent, pitch_vent = _create_ext_turret(
        "ventral", (0.0, -0.95, -0.825 - COG_Z_SHIFT), rest_az_deg=180.0, rest_el_deg=-5.0, collection=exterior,
    )
    before_vent_cap = set(collection_objects(exterior))
    vg_pts = [
        (0.15 * math.cos(a), _y(6.58) - 0.02 * abs(math.sin(a)), v_bot - 0.02 + 0.065 * math.sin(a))
        for a in (math.tau * i / 14 for i in range(14))
    ]
    mesh_object("VentralGunGlass", vg_pts, [tuple(range(len(vg_pts)))],
                exterior, mats["glass_clear"], smooth=False)
    clean_tube("VentralGunFrame", vg_pts + vg_pts[:1], 0.011, exterior, mats["frame_ext"], sides=6)
    _attach_grouped_local(
        "ExtVentralCap",
        [o for o in collection_objects(exterior) if o not in before_vent_cap and o.type == "MESH"],
        cap_vent, exterior,
    )

    before_vent_gun = set(collection_objects(exterior))
    build_m2_gun(
        "VentralGun",
        (0.0, _y(6.35), v_bot - 0.01),
        (0.0, _y(7.20), v_bot - 0.084),
        exterior, mats,
    )
    _attach_grouped_local(
        "ExtVentralGun",
        [o for o in collection_objects(exterior) if o not in before_vent_gun and o.type == "MESH"],
        pitch_vent, exterior,
    )

    # --- 4. DF Loop Teardrop Fairing, Radio Antenna Mast & HF Aerial Wire ---
    df_y = _y(5.85)
    _, df_top, _, _ = fuselage_station_at(df_y)
    cylinder("DfLoopPost", (0.0, df_y, df_top + 0.025), 0.028, 0.075,
             exterior, mats["metal_strut"], vertices=10)
    loft(
        "DfLoopFairing",
        [
            ellipse_y(0.0, _y(sd), df_top + 0.115, rx, rx * 0.65, 16)
            for sd, rx in ((5.64, 0.014), (5.78, 0.092), (5.92, 0.098), (6.10, 0.015))
        ],
        exterior, mats["metal_hub"], cap_start=True, cap_end=True, split_angle_deg=44.0,
    )

    # Radio mast behind canopy (s = 4.75), offset starboard (+0.22 m) to eliminate the 0.31 m
    # dorsal aerial-mast crosshair bisection while keeping side silhouette IoU identical!
    my = _y(4.75)
    mast_x = 0.22
    m_top = upper_surface_z(my, mast_x, 0.0)
    mast_top = (mast_x, my - 0.08, m_top + 0.38)
    cylinder_between("AntennaMast", (mast_x, my, m_top - 0.02), mast_top,
                     0.014, exterior, mats["dark_ext"], vertices=8)
    fin_anchor = (0.0, _y(12.16), 3.20)
    clean_tube(
        "AntennaWireMain",
        [mast_top, (0.18, _y(8.80), 2.45), fin_anchor],
        0.0040, exterior, mats["dark_ext"], sides=5,
    )

    # Port wing leading-edge chrome pitot probe + mounting strut
    px = -8.60
    _, _, le_p, pz = wing_planform(px / SPAN_HALF)
    cylinder_between("PitotBase", (px, le_p - 0.04, pz), (px, le_p + 0.12, pz),
                     0.015, exterior, mats["metal_strut"], vertices=8)
    cylinder_between("PitotProbe", (px, le_p + 0.10, pz), (px, le_p + 0.56, pz),
                     0.0085, exterior, mats["chrome"], vertices=8)

    # Wingtip navigation lights (port red, starboard green) & white tail navigation light
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * (SPAN_HALF - 0.04)
        _, _, tle, tz = wing_planform(tx / SPAN_HALF)
        cylinder(f"NavLight{side}", (tx, tle - 0.08, tz), 0.022, 0.044,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    cylinder("TailLight", (0.0, _y(FUSELAGE_END_S) - 0.01, 0.59), 0.020, 0.036,
             exterior, mats["tail_lens"], axis=(0, 1, 0), vertices=10)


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
        print(f"[a20g] baked {out_npy} ({arr.shape})")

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
# Materials, Cockpit-Safe Consolidation & CoG Shift
# ---------------------------------------------------------------------------


def create_materials(texture_dir: Path, fast: bool) -> dict[str, bpy.types.Material]:
    paint_path = str(texture_dir / "a20g_paint_albedo.png")
    normal_path = str(texture_dir / "a20g_camo_normal.png")
    orm_path = str(texture_dir / "a20g_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.32, 0.31, 0.20, 1.0]),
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
        material("airframe", (0.32, 0.31, 0.20), roughness=0.65, metallic=0.04)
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
        # Exact material names expected on ExteriorStatic by AircraftVisual.cs & build_a20g_cockpit.py!
        "airframe": skin_mat,
        "glass": material("glass", (0.28, 0.42, 0.46), roughness=0.06, metallic=0.08, alpha=0.28, double_sided=True),
        "frame": material("frame", (0.082, 0.085, 0.062), roughness=0.56, metallic=0.22),
        # Showcase sibling hardware & glazing materials
        "glass_clear": material("optical_glass", (0.36, 0.50, 0.54), roughness=0.05, metallic=0.08, alpha=0.24, double_sided=True),
        "window": material("window", (0.036, 0.056, 0.066), roughness=0.12, metallic=0.14, alpha=0.68, double_sided=True),
        "frame_ext": material("frame_ext", (0.082, 0.085, 0.062), roughness=0.56, metallic=0.24),
        "dark_ext": material("dark_ext", (0.022, 0.023, 0.024), roughness=0.78, metallic=0.14),
        "spinner": material("spinner", (0.055, 0.056, 0.054), roughness=0.44, metallic=0.26),
        "prop_blade": material("prop_blade", (0.022, 0.023, 0.024), roughness=0.40, metallic=0.18),
        "yellow_tip": material("yellow_tip", (0.84, 0.64, 0.10), roughness=0.42, metallic=0.04),
        "cowl_flap": material("cowl_flap", (0.076, 0.078, 0.056), roughness=0.64, metallic=0.24),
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

    # 1b. Route standing aerials, mast, DF loop & pitot probe into ExteriorHardware* nodes
    # (1 material per mesh, cleanly excluded from check_side_profile airframe silhouette).
    hw_prefixes = ("AntennaMast", "AntennaWire", "DfLoop", "PitotBase", "PitotProbe")
    hw_groups = [
        ("ExteriorHardwareDark", mats["dark_ext"]),
        ("ExteriorHardwareMetalStrut", mats["metal_strut"]),
        ("ExteriorHardwareMetalHub", mats["metal_hub"]),
        ("ExteriorHardwareChrome", mats["chrome"]),
    ]
    for group_name, mat in hw_groups:
        parts = [
            obj
            for obj in collection_objects(exterior)
            if obj.type == "MESH"
            and obj not in protected
            and obj.name.startswith(hw_prefixes)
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
        protected.add(joined)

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


def shift_to_cog() -> None:
    """Move the finished visual model so its origin is the sim CoG (pure +Z root translation).

    CRITICAL: Keeps `ExteriorStatic.location.z = +COG_Z_SHIFT` (+0.2104 m) un-applied so
    `AircraftVisual.cs` (`SetTwinCockpitSkin` mesh-local cutaway) and `a20g_cockpit.glb`
    continue to align 100% bit-for-bit!
    """
    for obj in bpy.data.objects:
        if obj.parent is None:
            obj.location.z += COG_Z_SHIFT
    bpy.context.view_layer.update()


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
    build_nose_guns_turrets_and_details(exterior, mats)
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

        ao_path = str(textures / "a20g_camo_ao.png")
        reuse_skin = (
            os.getenv("REUSE_EXISTING_SKIN") == "1"
            and all((textures / fn).is_file() for fn in (
                "a20g_paint_albedo.png", "a20g_camo_normal.png", "a20g_camo_orm.png", "a20g_camo_ao.png"
            ))
        )
        if not reuse_skin:
            cache_dir = os.path.expanduser("~/.cache/iron-skies/a20g-exterior-pbr/skin_bake")
            os.makedirs(cache_dir, exist_ok=True)

            bake_atlas_ao(painted, ao_path, size=2048)
            shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
            bake_geometry_buffers(painted, cache_dir, size=4096)

            subprocess.run(
                [
                    "python3",
                    str(Path(__file__).resolve().parent / "build_a20g_skin.py"),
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

    for obj in objects:
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    # Carve exact aft-downward ventral tunnel hatch opening in `ExteriorStatic` AFTER
    # `atlas_unwrap` (and BEFORE `shift_to_cog()`, keeping COG_Z_SHIFT = +0.2104 m exact!)
    # moving the carved belly & VentralBlister faces into `ExteriorHideCap_ventral` so
    # external views stay 100% unchanged while `EyeTrack_ventral`/`EyeAds_ventral` are 100% clear!
    ext_static_obj = bpy.data.objects.get("ExteriorStatic")
    cap_vent_obj = bpy.data.objects.get("ExteriorHideCap_ventral")
    if ext_static_obj is not None and ext_static_obj.type == "MESH":
        from mathutils import Matrix

        x0, x1, y0, y1, z0, z1 = -0.80, 0.80, -2.55, -0.35, -1.35, -0.45
        mw_skin = ext_static_obj.matrix_world.copy()
        bm_v = bmesh.new()
        bm_v.from_mesh(ext_static_obj.data)
        bm_v.faces.ensure_lookup_table()
        for p_co, p_no in (
            ((-0.44, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((0.44, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((0.0, -2.20, 0.0), (0.0, 1.0, 0.0)),
            ((0.0, -0.72, 0.0), (0.0, 1.0, 0.0)),
            ((0.0, 0.0, -0.74), (0.0, 0.0, 1.0)),
        ):
            loc_faces = [
                f for f in bm_v.faces
                if any(x0 <= v.co.x <= x1 and y0 <= v.co.y <= y1 and z0 <= v.co.z <= z1 for v in f.verts)
            ]
            if not loc_faces:
                continue
            loc_edges = list({e for f in loc_faces for e in f.edges})
            loc_verts = list({v for f in loc_faces for v in f.verts})
            bmesh.ops.bisect_plane(
                bm_v, geom=loc_faces + loc_edges + loc_verts, dist=1e-4,
                plane_co=Vector(p_co), plane_no=Vector(p_no),
                use_snap_center=False, clear_outer=False, clear_inner=False,
            )
        bm_v.faces.ensure_lookup_table()
        loc_ngons = [
            f for f in bm_v.faces
            if len(f.verts) > 4
            and any(x0 <= v.co.x <= x1 and y0 <= v.co.y <= y1 and z0 <= v.co.z <= z1 for v in f.verts)
        ]
        if loc_ngons:
            bmesh.ops.triangulate(bm_v, faces=loc_ngons)
        bm_v.faces.ensure_lookup_table()
        vent_faces = [
            f for f in bm_v.faces
            if abs(f.calc_center_median().x) <= 0.44
            and -2.20 <= f.calc_center_median().y <= -0.72
            and f.calc_center_median().z <= -0.74
        ]
        if vent_faces and cap_vent_obj is not None:
            bpy.context.view_layer.update()
            inv_cap = cap_vent_obj.matrix_world.inverted()
            src_uv = bm_v.loops.layers.uv.active
            bm_out = bmesh.new()
            dst_uv = bm_out.loops.layers.uv.new(src_uv.name if src_uv else "UVMap")
            vmap: dict[int, bmesh.types.BMVert] = {}
            for f in vent_faces:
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
            vmesh = bpy.data.meshes.new("ExtCap_ventral_skin")
            bm_out.to_mesh(vmesh)
            bm_out.free()
            for m in ext_static_obj.data.materials:
                vmesh.materials.append(m)
            vmesh.update()
            vobj = bpy.data.objects.new("ExtCap_ventral_skin", vmesh)
            exterior.objects.link(vobj)
            vobj.parent = cap_vent_obj
            vobj.matrix_parent_inverse = Matrix.Identity(4)
            vobj.location = (0.0, 0.0, 0.0)
            bmesh.ops.delete(bm_v, geom=vent_faces, context="FACES")
            bm_v.normal_update()
            bm_v.to_mesh(ext_static_obj.data)
            ext_static_obj.data.update()
            print(f"[a20g] carved {len(vent_faces)} ventral belly/blister faces -> ExtCap_ventral_skin")
        bm_v.free()

    # Move the finished visual frame onto the sim CoG (pure +Z root translation)
    shift_to_cog()
    hang_parts(ID)
    objects = collection_objects(exterior)

    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["display_name"] = "Douglas A-20G-35-DO Havoc"
    bpy.context.scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    bpy.context.scene["model_variant"] = (
        "A-20G-35-DO 43-9701 (5H-H, 668th BS / 416th BG, 9th AF, summer 1944, Protected ADR-0015)"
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
