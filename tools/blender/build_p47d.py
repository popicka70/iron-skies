"""Republic P-47D-25-RE Thunderbolt (4K PBR showcase exterior, Protected ADR-0015).

Shape sources: USAAF AN 01-65BC-2 general-arrangement 3-view (page 3, revised
25 November 1944, public domain) via `art/aircraft/p47d-25/profiles.json`, with
the documented P-47D-25-RE bubble canopy and cut-down rear fuselage (no dorsal
fin fillet). Airframe identity (matching `art/aircraft/p47d-25/scheme.json`):
Republic P-47D-25-RE Thunderbolt, serial 42-26641, codes A8-K, 391st Fighter
Squadron / 366th Fighter Group, 9th Air Force, Normandy, June 1944 (Olive Drab 41
over Neutral Gray 43 + full-wrap June 1944 D-Day invasion stripes). 100% original
geometry & procedural 4K PBR textures via `build_p47d_skin.py`.

CRITICAL HERO-COCKPIT COMPATIBILITY CONTRACT:
    `p47d-25_cockpit.glb` is geometry-fitted to:
      - `canopy_objects = ["Canopy"]`
      - `hull_objects = ["FuselageFront", "FuselageCenter", "FuselageRear", "Canopy"]`
      - `intrusion_objects = ["ExteriorStatic"]`
      - `intrusion_box = { min_m = [-0.38, -0.73, -0.08], max_m = [0.38, 0.88, 0.84] }`
    Therefore:
      1. `Canopy`, `FuselageCenter`, `FuselageRear`, and `FuselageFront` aft of
         the open horse-collar cowling mouth (`s >= 1.00`, `y <= 3.45`) preserve
         the EXACT rings and outer envelope so `p47d-25_cockpit.glb` passes
         `check_cockpit_geometry.py` 6/6 with 0 defects.
      2. ALL exterior-only bubble canopy frames/rails, windscreen arch, rear
         headrest/armour, N-3B gunsight, cockpit tub liner, and seated USAAF 9th AF
         pilot live under `CanopyFrameLegacy`, which `AircraftVisual.cs`
         automatically hides in hero cockpit view (`Visible = !HasActiveHeroCockpit`)
         and which is NEVER joined into `ExteriorStatic`.
      3. ALL 42 contract/animated nodes are preserved.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_p47d.py

Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_p47d.py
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

from aircraft_blueprint import Blueprint, Planform, egg_section, span_stations  # noqa: E402
from aircraft_common import (  # noqa: E402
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
    tube_from_points,
)
from aircraft_paint import atlas_unwrap, bake_atlas_ao, textured_objects  # noqa: E402

# ---------------------------------------------------------------------------
# Dimensions (metres, Blender frame: +Y nose, +Z up, +X starboard, origin CoG)
# ---------------------------------------------------------------------------

ID = "p47d-25"
SPAN = 12.42
SPAN_HALF = SPAN / 2.0
LENGTH = 11.00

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
    """Model Z of a drawing-profile height (shifted by BP.dz)."""
    return z_profile + BP.dz


# Drawing stations (metres aft of the spinner tip).
SPINNER_BACK_S = 0.62
COWL_MOUTH_S = 0.72
PROP_S = 0.36
WINDSCREEN_S = 3.55
CANOPY_REAR_S = 5.55
MAST_S = 6.30
FIN_LE_S = 8.60
RUDDER_HINGE_S = 10.30
FUSELAGE_END_S = 10.95
SILL_Z = _pz(0.38)

# Exact fuselage profile curves (preserved verbatim for hero-cockpit & blueprint IoU!)
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(3.30), _y(FUSELAGE_END_S + 0.30))],
    anchors=[
        (_y(3.15), _pz(0.38)), (_y(3.55), SILL_Z), (_y(4.20), _pz(0.34)),
        (_y(5.55), _pz(0.33)), (_y(6.40), _pz(0.28)), (_y(7.40), _pz(0.19)),
        (_y(8.30), _pz(0.10)), (_y(FIN_LE_S), _pz(0.10)),
        (_y(9.50), _pz(0.08)), (_y(FUSELAGE_END_S), _pz(0.02)),
    ],
    radius=2,
)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(1.2), _y(11.2))],
    anchors=[
        (_y(1.10), _pz(-1.16)), (_y(2.00), _pz(-1.60)), (_y(3.00), _pz(-1.68)),
        (_y(4.00), _pz(-1.72)), (_y(5.00), _pz(-1.71)), (_y(6.00), _pz(-1.63)),
        (_y(7.00), _pz(-1.44)), (_y(8.00), _pz(-1.20)), (_y(9.00), _pz(-1.12)),
        (_y(10.00), _pz(-0.86)), (_y(FUSELAGE_END_S), _pz(-0.60)),
    ],
    radius=2,
)
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(0.0), _y(FUSELAGE_END_S + 0.30))],
    anchors=[
        (_y(0.62), 0.10), (_y(1.00), 0.60), (_y(1.50), 0.63),
        (_y(2.00), 0.65), (_y(3.00), 0.66), (_y(4.00), 0.63),
        (_y(5.00), 0.61), (_y(6.00), 0.58), (_y(7.00), 0.53),
        (_y(8.00), 0.47), (_y(9.00), 0.40), (_y(10.00), 0.27),
        (_y(FUSELAGE_END_S), 0.07),
    ],
    radius=2,
)
CANOPY_TOP_POINTS = [
    (3.55, 0.42), (3.85, 0.81), (4.20, 0.94), (4.55, 0.97),
    (4.95, 0.91), (5.30, 0.71), (5.55, 0.44),
]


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


# Exact 34 segments preserved for hero-cockpit compatibility
FUSELAGE_SEGMENTS = 34

# Low elliptical wing with 6 deg dihedral
WING_ROOT_Z = _z(-0.23)
WING_DIHEDRAL = math.radians(6.0)
WING_ROOT_THICKNESS = 0.15
WING_TIP_THICKNESS = 0.09
WING_CAMBER = 0.02
WING_ROOT_X = 1.00
WING = Planform(
    BP.planform(y_min=_y(5.45), y_max=_y(2.20), x_min=WING_ROOT_X),
    WING_ROOT_X,
    SPAN_HALF,
)

# Elliptical horizontal tailplane
TAIL_Z = -0.45
TAIL_THICKNESS = 0.10
_TAIL_STATIONS = BP.planform(y_min=_y(10.95), y_max=_y(8.65), x_min=0.10)
TAIL = Planform(_TAIL_STATIONS, 0.10, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = 2.44

PROP_Y = _y(PROP_S)
PROP_RADIUS = 1.855  # 3.71 m Curtiss Electric C542S paddle prop

# Exact ground contact coordinates (matching aircraft.json!)
MAIN_GEAR_Y = 0.55
MAIN_GEAR_X = 2.75
MAIN_WHEEL_RADIUS = 0.4278  # +0.0022 diamond tread peak -> bottom EXACT -2.8050 m!
MAIN_GROUND_Z = -2.805
MAIN_WHEEL_Z = MAIN_GROUND_Z + 0.43  # -2.375 m -> tyre bottom EXACT -2.8050 m!
TAIL_GEAR_Y = -5.25
TAIL_WHEEL_RADIUS = 0.1578  # +0.0022 diamond tread peak -> bottom EXACT -1.6000 m!
TAIL_GROUND_Z = -1.600
TAIL_WHEEL_Z = TAIL_GROUND_Z + 0.16  # -1.440 m -> bottom EXACT -1.6000 m!


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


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


def maybe_join(name: str, parts: list[bpy.types.Object], collection) -> bpy.types.Object:
    if len(parts) == 1:
        parts[0].name = name
        return parts[0]
    return join_meshes(name, parts, collection)


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Tag every vertex of *obj* with a semantic part_tag colour for 4K skin synthesis."""
    mesh = obj.data
    attr = mesh.color_attributes.get("part_tag")
    if attr is None:
        attr = mesh.color_attributes.new(name="part_tag", type="BYTE_COLOR", domain="CORNER")
    col = (tag_id / 10.0, 1.0, 0.0, 1.0)
    data = attr.data
    for i in range(len(data)):
        data[i].color = col


def ellipse_y(cx: float, y: float, cz: float, rx: float, rz: float, n: int = 24):
    return [
        (cx + rx * math.cos(math.tau * k / n), y, cz + rz * math.sin(math.tau * k / n))
        for k in range(n)
    ]


def clean_tube(name: str, points, radius: float, collection, mat, sides: int = 8):
    """Build a crisp closed-ring polygonal tube along a 3D polyline."""
    pts = [Vector(p) for p in points]
    rings = []
    for i, p in enumerate(pts):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == len(pts) - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        if t.length < 1e-6:
            t = Vector((0.0, 1.0, 0.0))
        else:
            t.normalize()
        up = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        u = t.cross(up).normalized()
        v = t.cross(u).normalized()
        rings.append([
            tuple(p + (u * math.cos(a) + v * math.sin(a)) * radius)
            for a in (math.tau * k / sides for k in range(sides))
        ])
    return loft(name, rings, collection, mat, cap_start=True, cap_end=True, split_angle_deg=48.0)


def contoured_tyre(
    name: str,
    center: tuple[float, float, float],
    radius: float,
    width: float,
    collection,
    mat,
    radial_seg: int = 36,
    diamond_tread: bool = True,
):
    """Build a rounded balloon-profile WW2 aircraft tyre with optional diamond-tread crown."""
    cx, cy, cz = center
    r_rim = radius * 0.44
    hw = width * 0.50
    profile = [
        (r_rim, -hw * 0.64),
        (radius * 0.58, -hw * 0.90),
        (radius * 0.78, -hw * 1.00),
        (radius * 0.94, -hw * 0.88),
        (radius * 0.996, -hw * 0.44),
        (radius * 1.000, 0.0),
        (radius * 0.996, hw * 0.44),
        (radius * 0.94, hw * 0.88),
        (radius * 0.78, hw * 1.00),
        (radius * 0.58, hw * 0.90),
        (r_rim, hw * 0.64),
    ]
    verts = []
    np_ = len(profile)
    for i in range(radial_seg):
        a = math.tau * i / radial_seg
        ca, sa = math.cos(a), math.sin(a)
        for j, (r_p, x_off) in enumerate(profile):
            r_use = r_p
            if diamond_tread and 4 <= j <= 6:
                phase = 1.0 if ((i + j) % 2 == 0) else -0.4
                r_use += 0.0022 * phase
            verts.append((cx + x_off, cy + r_use * ca, cz + r_use * sa))
    faces = []
    for i in range(radial_seg):
        i2 = (i + 1) % radial_seg
        for j in range(np_ - 1):
            faces.append((i * np_ + j, i2 * np_ + j, i2 * np_ + j + 1, i * np_ + j + 1))
    return mesh_object(name, verts, faces, collection, mat, smooth=True, split_angle_deg=52.0)


def build_m2_gun(name: str, p0, p1, collection, mats):
    """Build a detailed .50-cal M2 Browning barrel with perforated cooling jacket & muzzle bore."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    d = v1 - v0
    L = d.length
    if L < 1e-4:
        return
    u = d / L
    # Heavy barrel core
    cylinder_between(f"{name}Barrel", tuple(v0), tuple(v1), 0.0155, collection, mats["gun_metal"], vertices=10)
    # Perforated cooling jacket collar near wing root exit
    j0 = v0 + u * (L * 0.05)
    j1 = v0 + u * (L * 0.42)
    cylinder_between(f"{name}Jacket", tuple(j0), tuple(j1), 0.0225, collection, mats["gun_metal"], vertices=10)
    for k in range(3):
        rf = 0.12 + k * 0.11
        ra = v0 + u * (L * rf)
        rb = v0 + u * (L * (rf + 0.035))
        cylinder_between(f"{name}Ring{k}", tuple(ra), tuple(rb), 0.0245, collection, mats["metal_strut"], vertices=10)
    # Dark hollow muzzle bore
    cylinder_between(f"{name}Bore", tuple(v1 - u * 0.005), tuple(v1 + u * 0.004), 0.0105,
                     collection, mats["exhaust_bore"], vertices=8)


# ---------------------------------------------------------------------------
# Fuselage (Exact Hero-Cockpit Envelope + Open Horse-Collar Oval Cowling)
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
    blend = min(1.0, max(0.0, (s - 1.8) / 2.8))
    breadth = _z(-0.05) + blend * (0.5 * (top + bottom) - _z(-0.05))
    breadth = min(max(breadth, bottom + 0.22 * (top - bottom)),
                  bottom + 0.78 * (top - bottom))
    return width, top, bottom, breadth


def section_ring(y: float, segments: int = FUSELAGE_SEGMENTS):
    width, top, bottom, mid = fuselage_station_at(y)
    return egg_section(
        y, width, top, bottom, count=segments,
        breadth_frac=(mid - bottom) / max(top - bottom, 1e-6),
        n_upper=upper_exponent(y), n_lower=2.2,
    )


def horse_collar_ring(y: float, width: float, top: float, bottom: float, segments: int = FUSELAGE_SEGMENTS):
    """Iconic P-47D horse-collar oval cowling mouth ring (slightly broader lower chin)."""
    mid = _z(-0.05)
    breadth = min(max(mid, bottom + 0.25 * (top - bottom)), bottom + 0.75 * (top - bottom))
    return egg_section(
        y, width, top, bottom, count=segments,
        breadth_frac=(breadth - bottom) / max(top - bottom, 1e-6),
        n_upper=2.15, n_lower=2.35,
    )


def fuselage_ys(y_start: float, y_end: float, step: float = 0.15) -> list[float]:
    count = max(2, int(math.ceil(abs(y_start - y_end) / step)) + 1)
    return [y_start + (y_end - y_start) * i / (count - 1) for i in range(count)]


def fuselage_side_x(y: float, z: float, side: float, offset: float = 0.008) -> float:
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    if z >= mid:
        n, radius = upper_exponent(y), max(1e-6, z_top - mid)
    else:
        n, radius = 2.2, max(1e-6, mid - z_bottom)
    t = min(1.0, abs((z - mid) / radius))
    x = width * (max(0.0, 1.0 - t**n) ** (1.0 / n))
    return side * (x + offset)


def build_fuselage(exterior, mat):
    """Build FuselageFront (watertight open horse-collar cowling cavity), FuselageCenter & FuselageRear.

    CRITICAL:
      1. FuselageCenter, FuselageRear, and FuselageFront for y <= 3.45 preserve
         the EXACT original rings so `p47d-25_cockpit.glb` fits with 0 defects.
      2. FuselageFront wraps forward to the cowling lip (s=0.72), curves INSIDE
         the open horse-collar cowling mouth back to the engine baffle wall (s=1.30),
         and closes with `cap_start=True`. That makes the entire exterior hull
         100% closed & watertight for `check_cockpit_geometry.py` inside() ray parity
         while keeping the cowling mouth 0.58 m deep and wide open!
    """
    end_y = _y(FUSELAGE_END_S)

    # Inner baffle wall (capped!) -> inner cowling throat -> rolled lip -> outer horse-collar -> exact s=1.00..3.20
    front_rings = [
        horse_collar_ring(_y(1.30), 0.435, -0.230, -1.605),
        horse_collar_ring(_y(1.00), 0.440, -0.220, -1.620),
        horse_collar_ring(_y(0.76), 0.460, -0.190, -1.660),
        horse_collar_ring(_y(0.715), 0.500, -0.145, -1.715),
        horse_collar_ring(_y(0.76), 0.540, -0.110, -1.760),
        horse_collar_ring(_y(0.86), 0.580, -0.072, -1.805),
    ]
    # Exact original rings from y = 3.45 (s=1.00) back to y = 1.25
    for y in fuselage_ys(_y(1.00), 1.25, step=0.14):
        front_rings.append(section_ring(y))
    f_front = loft("FuselageFront", front_rings, exterior, mat,
                   cap_start=True, cap_end=False, split_angle_deg=32.0)
    set_part_tag(f_front, 0)

    # Bit-for-bit identical FuselageCenter & FuselageRear!
    f_center = loft("FuselageCenter", [section_ring(y) for y in fuselage_ys(1.25, -1.30)],
                    exterior, mat, cap_start=False, cap_end=False, split_angle_deg=32.0)
    set_part_tag(f_center, 0)

    f_rear = loft("FuselageRear", [section_ring(y) for y in fuselage_ys(-1.30, end_y)],
                  exterior, mat, cap_start=False, cap_end=True, split_angle_deg=32.0)
    set_part_tag(f_rear, 0)


# ---------------------------------------------------------------------------
# Exposed 18-Cyl Pratt & Whitney R-2800-59 Double Wasp, Horse-Collar Cowling,
# Chin Oil-Cooler/Intercooler Ducts, Cowl Flaps & 4-Blade Curtiss Prop
# ---------------------------------------------------------------------------


def build_cowl_and_r2800(exterior, mats):
    """Horse-collar oval cowling lip, chin intercooler/oil-cooler vanes, exposed
    18-cylinder Pratt & Whitney R-2800-59 Double Wasp radial, flared cooling
    cowl flaps, side intercooler exit doors, auxiliary exhausts & ventral turbo duct.
    """
    # 1. Rolled satin-aluminum horse-collar NACA intake lip bullnose (inner throat dark!)
    lip_rings = [
        horse_collar_ring(_y(0.750), 0.530, -0.118, -1.750, segments=44),
        horse_collar_ring(_y(0.710), 0.504, -0.142, -1.718, segments=44),
        horse_collar_ring(_y(0.725), 0.456, -0.192, -1.660, segments=44),
        horse_collar_ring(_y(0.840), 0.436, -0.220, -1.620, segments=44),
    ]
    loft("CowlHorseCollarLip", lip_rings, exterior, mats["metal_strut"],
         cap_start=False, cap_end=False, split_angle_deg=48.0)

    # Dark matte cowling throat liner + baffle wall behind rear cylinder bank
    throat_rings = [
        horse_collar_ring(_y(0.835), 0.434, -0.222, -1.618, segments=36),
        horse_collar_ring(_y(1.27), 0.430, -0.228, -1.605, segments=36),
    ]
    loft("CowlInnerThroat", throat_rings, exterior, mats["exhaust_bore"],
         cap_start=False, cap_end=False, split_angle_deg=44.0)
    baffle_ring = horse_collar_ring(_y(1.27), 0.432, -0.228, -1.605, segments=32)
    baffle_verts = [(0.0, _y(1.27), -0.92)] + baffle_ring
    baffle_faces = [(0, i + 1, (i + 1) % 32 + 1) for i in range(32)]
    mesh_object("CowlBaffle", baffle_verts, baffle_faces, exterior, mats["exhaust_bore"], smooth=False)

    # 2. Sculpted Chin Oil-Cooler & Intercooler Intake Ducts + Internal Cooling Vanes
    # Horizontal curved splitter shelf separating upper circular R-2800 bay from lower chin cooler bay
    splitter_y0, splitter_y1 = _y(0.73), _y(1.26)
    z_split = -1.235
    box("ChinSplitterDeck", (0.0, 0.5 * (splitter_y0 + splitter_y1), z_split),
        (0.82, abs(splitter_y0 - splitter_y1), 0.026), exterior, mats["metal_hub"])
    # Twin vertical oil-cooler divider cheeks inside the chin duct (center intercooler + 2 side oil coolers)
    for side in (-1.0, 1.0):
        box(f"ChinDivider{side:+.0f}", (side * 0.215, 0.5 * (splitter_y0 + splitter_y1), -1.435),
            (0.022, abs(splitter_y0 - splitter_y1) * 0.92, 0.36), exterior, mats["metal_hub"])
    # Horizontal & vertical internal cooling vanes + aluminum radiator honeycomb core
    for vi, zv in enumerate((-1.31, -1.39, -1.47, -1.55)):
        box(f"ChinHoriVane{vi}", (0.0, _y(0.84), zv), (0.74, 0.16, 0.012), exterior, mats["metal_strut"])
    for xi in (-0.31, -0.105, 0.0, 0.105, 0.31):
        box(f"ChinVertVane{xi:+.2f}", (xi, _y(0.92), -1.43), (0.010, 0.14, 0.34), exterior, mats["metal_strut"])
    box("ChinRadiatorCore", (0.0, _y(1.06), -1.43), (0.76, 0.04, 0.36), exterior, mats["engine_iron"])

    # Sculpted lower chin fairing cheek beneath the horse-collar lip (matches blueprint belly line!)
    chin_rings = []
    for f, half_w, depth in ((0.0, 0.14, 0.02), (0.20, 0.30, 0.16),
                             (0.65, 0.34, 0.20), (1.0, 0.20, 0.06)):
        y = _y(0.76 + 1.52 * f)
        centre_z = FUSELAGE_BOTTOM(y) + 0.02
        chin_rings.append([
            (half_w * math.cos(math.tau * k / 24.0), y, centre_z - depth * math.sin(math.tau * k / 24.0))
            for k in range(24)
        ])
    chin = loft("ChinIntake", chin_rings, exterior, mats["airframe"],
                cap_start=True, cap_end=True, split_angle_deg=40.0)
    set_part_tag(chin, 0)

    # 3. Exposed 18-Cylinder Pratt & Whitney R-2800-59 Double Wasp Staggered Double-Row Radial!
    y_eng = _y(0.95)  # +3.50 m, clearly visible inside the open horse-collar mouth!
    cz_eng = THRUST_Z  # -0.72 m
    # Cast Pratt & Whitney grey conical reduction gear nose case dome + prop shaft flange
    crank_rings = [
        ellipse_y(0.0, y_eng + 0.20, cz_eng, 0.095, 0.095, 22),
        ellipse_y(0.0, y_eng + 0.14, cz_eng, 0.150, 0.150, 22),
        ellipse_y(0.0, y_eng + 0.06, cz_eng, 0.195, 0.195, 22),
        ellipse_y(0.0, y_eng - 0.04, cz_eng, 0.205, 0.205, 22),
    ]
    loft("R2800CrankcaseDome", crank_rings, exterior, mats["engine_grey"],
         cap_start=True, cap_end=True, split_angle_deg=44.0)
    cylinder("R2800PropFlange", (0.0, y_eng + 0.22, cz_eng), 0.115, 0.055,
             exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=18)
    # Tubular ignition harness ring + twin Bendix-Scintilla magnetos on upper flanks
    ign_pts = [
        (0.225 * math.cos(math.tau * i / 24.0), y_eng + 0.05, cz_eng + 0.225 * math.sin(math.tau * i / 24.0))
        for i in range(25)
    ]
    clean_tube("R2800IgnitionRing", ign_pts, 0.014, exterior, mats["metal_strut"], sides=6)
    for ms in (-1.0, 1.0):
        box(f"R2800Magneto{ms:+.0f}", (ms * 0.125, y_eng + 0.09, cz_eng + 0.125),
            (0.058, 0.080, 0.064), exterior, mats["cockpit_dark"])
    # Crankcase nose bolts (12 radial studs around nose flange)
    for bi in range(12):
        ba = math.tau * bi / 12.0
        cylinder(f"R2800Bolt{bi}", (0.175 * math.cos(ba), y_eng + 0.115, cz_eng + 0.175 * math.sin(ba)),
                 0.0085, 0.022, exterior, mats["chrome"], axis=(0, 1, 0), vertices=6)

    # Rear hot-steel exhaust collector ring behind cylinder banks
    r_cyl_outer = 0.455
    coll_pts = [
        (0.38 * math.cos(math.tau * i / 20.0), y_eng - 0.23, cz_eng + 0.38 * math.sin(math.tau * i / 20.0))
        for i in range(21)
    ]
    clean_tube("R2800CollectorRing", coll_pts, 0.026, exterior, mats["hot_steel"], sides=6)

    # 9 Front Cylinders (y_eng - 0.01) + 9 Staggered Rear Cylinders (y_eng - 0.15, offset pi/9 = 20 deg)
    for row_idx, (y_row, phase, fin_cnt) in enumerate(((y_eng - 0.01, 0.0, 6), (y_eng - 0.15, math.pi / 9.0, 4))):
        for ci in range(9):
            a = math.pi * 0.5 + math.tau * ci / 9.0 + phase
            ca, sa = math.cos(a), math.sin(a)
            tx, tz = -sa, ca
            # Finned iron cylinder barrel
            cylinder_between(
                f"R2800Cyl_r{row_idx}_{ci}",
                (0.185 * ca, y_row, cz_eng + 0.185 * sa),
                (r_cyl_outer * ca, y_row, cz_eng + r_cyl_outer * sa),
                0.050, exterior, mats["engine_iron"], vertices=16,
            )
            for fi in range(fin_cnt):
                rf = 0.212 + fi * 0.034
                cylinder_between(
                    f"R2800Fin_r{row_idx}_{ci}_{fi}",
                    ((rf - 0.006) * ca, y_row, cz_eng + (rf - 0.006) * sa),
                    ((rf + 0.006) * ca, y_row, cz_eng + (rf + 0.006) * sa),
                    0.065, exterior, mats["engine_iron"], vertices=16,
                )
            # Cast aluminum rocker head box & valve cover at cylinder tip
            cylinder_between(
                f"R2800Head_r{row_idx}_{ci}",
                ((r_cyl_outer - 0.024) * ca, y_row, cz_eng + (r_cyl_outer - 0.024) * sa),
                ((r_cyl_outer + 0.036) * ca, y_row, cz_eng + (r_cyl_outer + 0.036) * sa),
                0.056, exterior, mats["metal_strut"], vertices=12,
            )
            # Twin chrome pushrod tubes per cylinder (18 front + 18 rear = 36 pushrods!)
            y_pr = y_row + (0.044 if row_idx == 0 else 0.036)
            for ps in (-0.020, 0.020):
                cylinder_between(
                    f"R2800Pushrod_r{row_idx}_{ci}_{ps:+.2f}",
                    (0.178 * ca + tx * ps * 0.70, y_pr + 0.012, cz_eng + 0.178 * sa + tz * ps * 0.70),
                    (r_cyl_outer * ca + tx * ps, y_pr - 0.006, cz_eng + r_cyl_outer * sa + tz * ps),
                    0.0065, exterior, mats["chrome"], vertices=8,
                )
            # Braided ignition lead curving from harness ring to front cylinder spark plug
            if row_idx == 0:
                clean_tube(
                    f"R2800Lead_{ci}",
                    [
                        (0.225 * ca, y_eng + 0.055, cz_eng + 0.225 * sa),
                        (0.320 * ca + tx * 0.014, y_eng + 0.048, cz_eng + 0.320 * sa + tz * 0.014),
                        ((r_cyl_outer - 0.01) * ca + tx * 0.010, y_row + 0.028, cz_eng + (r_cyl_outer - 0.01) * sa + tz * 0.010),
                    ],
                    0.0042, exterior, mats["dark_ext"], sides=6,
                )

    # 4. Flared Cooling Cowl Flaps around cowling trailing edge (s = 1.56..1.84, y = 2.61..2.89)
    y_cf0, y_cf1 = _y(1.56), _y(1.84)
    w0, t0, b0, m0 = fuselage_station_at(y_cf0)
    w1, t1, b1, m1 = fuselage_station_at(y_cf1)
    # Narrow dark recessed cooling exit slot right at the aft edge of the cowl flaps
    slot_ring0 = section_ring(y_cf1 + 0.04, segments=32)
    slot_ring1 = section_ring(y_cf1 - 0.01, segments=32)
    loft("CowlFlapRecess", [slot_ring0, slot_ring1], exterior, mats["exhaust_bore"],
         cap_start=False, cap_end=False, split_angle_deg=40.0)
    n_flaps = 16
    for fi in range(n_flaps):
        ang = math.tau * fi / n_flaps + math.pi / n_flaps
        # Skip the bottom chin intake centerline where the fairing continues smoothly
        if math.sin(ang) < -0.92:
            continue
        d_ang = math.tau / n_flaps * 0.44
        p_pts = []
        for a_p in (ang - d_ang, ang + d_ang):
            ca, sa = math.cos(a_p), math.sin(a_p)
            r0_z = (t0 - m0) if sa >= 0 else (m0 - b0)
            n_exp = 2.15 if sa >= 0 else 2.2
            pw = 2.0 / n_exp
            px = w0 * 1.006 * math.copysign(abs(ca) ** pw, ca)
            pz = m0 + r0_z * 1.006 * math.copysign(abs(sa) ** pw, sa)
            p_pts.append((px, y_cf0, pz))
        for a_p in (ang + d_ang, ang - d_ang):
            ca, sa = math.cos(a_p), math.sin(a_p)
            r1_z = (t1 - m1) if sa >= 0 else (m1 - b1)
            n_exp = 2.15 if sa >= 0 else 2.2
            pw = 2.0 / n_exp
            px = w1 * 1.028 * math.copysign(abs(ca) ** pw, ca)
            pz = m1 + r1_z * 1.028 * math.copysign(abs(sa) ** pw, sa)
            p_pts.append((px, y_cf1, pz))
        in_pts = []
        for px, py_c, pz in p_pts:
            rx_v = px
            rz_v = pz - m0
            rl = max(1e-4, math.hypot(rx_v, rz_v))
            in_pts.append((px - 0.010 * rx_v / rl, py_c, pz - 0.010 * rz_v / rl))
        mesh_object(
            f"CowlFlap_{fi}",
            p_pts + in_pts,
            [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
            exterior,
            mats["cowl_flap"],
            smooth=False,
        )

    # 5. Side Turbosupercharger Intercooler Exit Doors, Recessed Ports & Louvers
    for side in (-1.0, 1.0):
        for index, s in enumerate((2.24, 2.74)):
            y = _y(s)
            zc = _z(-0.04)
            x_skin = fuselage_side_x(y, zc, side, -0.002)
            # Dark recessed intercooler exhaust duct cavity
            box(f"IntercoolerRecess{side:+.0f}{index}", (x_skin, y, zc),
                (0.024, 0.34, 0.30), exterior, mats["exhaust_bore"])
            # 3 slanted aluminum internal cooling vanes inside each exit port
            for vi, dz in enumerate((-0.08, 0.0, 0.08)):
                box(f"IntercoolerVane{side:+.0f}{index}_{vi}", (x_skin + side * 0.008, y, zc + dz),
                    (0.018, 0.30, 0.012), exterior, mats["metal_strut"])
            # Cracked-open hinged intercooler exit door (flared slightly aft!)
            door_x = fuselage_side_x(y, zc, side, 0.020)
            door = box(f"IntercoolerDoor{side:+.0f}{index}", (door_x, y - 0.02, zc),
                       (0.016, 0.34, 0.31), exterior, mats["cowl_flap"],
                       rotation=(0.0, 0.0, -side * math.radians(7.0)))

    # 6. Lower-Cowling Auxiliary Exhaust Outlets (recessed hot-steel shrouds + hollow bores)
    for side in (-1.0, 1.0):
        for i in range(3):
            y = _y(1.22 + i * 0.24)
            z = _z(-0.34)
            base = (fuselage_side_x(y, z, side, -0.016), y, z)
            tip = (base[0] + side * 0.075, y - 0.12, z - 0.045)
            cylinder_between(f"Exhaust{'+' if side > 0 else '-'}_{i}", base, tip,
                             0.036, exterior, mats["exhaust"], vertices=10)
            cylinder(f"ExhaustBore{'+' if side > 0 else '-'}_{i}", tip, 0.028, 0.012,
                     exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=10)

    # 7. Ventral Turbosupercharger Exhaust Duct & Flush Waste-Gate Exhaust Fairing
    turbo_rings = []
    for f, half_w, depth in ((0.0, 0.11, 0.05), (0.12, 0.22, 0.11),
                             (0.75, 0.24, 0.12), (0.94, 0.18, 0.07),
                             (1.0, 0.09, 0.025)):
        y = _y(2.15 + 5.55 * f)
        centre_z = FUSELAGE_BOTTOM(y) + 0.075
        turbo_rings.append([
            (half_w * math.cos(math.tau * k / 18.0), y, centre_z - depth * math.sin(math.tau * k / 18.0))
            for k in range(18)
        ])
    tduct = loft("TurboDuct", turbo_rings, exterior, mats["airframe"],
                 cap_start=True, cap_end=True, split_angle_deg=40.0)
    set_part_tag(tduct, 0)
    # Flush hot-steel turbo waste-gate exhaust bezel & dark turbine discharge bore at s=7.75
    waste_y = _y(7.75)
    waste_z = FUSELAGE_BOTTOM(waste_y) + 0.018
    box("WasteGateShroud", (0.0, waste_y, waste_z), (0.30, 0.24, 0.016), exterior, mats["hot_steel"])
    cylinder("WasteGateBore", (0.0, waste_y - 0.01, waste_z - 0.004), 0.095, 0.018,
             exterior, mats["exhaust_bore"], axis=(0, 0, 1), vertices=16)


def build_propeller(exterior, mats):
    """4-blade Curtiss Electric C542S broad-chord paddle propeller (3.71 m dia)
    with domed Curtiss hub, machined aluminum cuffs & crisp yellow warning tips.
    """
    prop = empty("Propeller", (0.0, PROP_Y, THRUST_Z), exterior)

    # Compact domed Curtiss Electric hub & nose fairing (tip reaches y = 4.445 m for exact 10.95 m length!)
    hub_rings = [
        ellipse_y(0.0, _y(0.010), THRUST_Z, 0.020, 0.020, 24),
        ellipse_y(0.0, _y(0.060), THRUST_Z, 0.078, 0.078, 24),
        ellipse_y(0.0, _y(0.160), THRUST_Z, 0.145, 0.145, 24),
        ellipse_y(0.0, _y(0.290), THRUST_Z, 0.188, 0.188, 24),
        ellipse_y(0.0, _y(0.460), THRUST_Z, 0.200, 0.200, 24),
        ellipse_y(0.0, _y(0.640), THRUST_Z, 0.182, 0.182, 24),
    ]
    hub_dome = loft("PropellerHubDome", hub_rings, exterior, mats["spinner"],
                    cap_start=True, cap_end=True, split_angle_deg=45.0)
    parent_keep(hub_dome, prop)

    # Machined aluminum Curtiss Electric front hub dome cap & pitch-change motor housing
    hub_cap = cylinder("PropellerHubCap", (0.0, _y(0.13), THRUST_Z), 0.108, 0.14,
                       exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=20)
    parent_keep(hub_cap, prop)

    # Contract node `PropellerRoot` preserved inside the hub
    root = cylinder("PropellerRoot", (0.0, PROP_Y, THRUST_Z), 0.175, 0.22, exterior,
                    mats["dark_ext"], axis=(0.0, 1.0, 0.0), vertices=20)
    parent_keep(root, prop)

    # Curtiss Electric C542S asymmetric broad-chord paddle blades (4 blades, 3.71 m dia)
    blade_sec = (
        (-0.50, 0.00), (-0.36, 0.40), (-0.10, 0.50), (0.20, 0.42), (0.44, 0.16),
        (0.50, 0.00), (0.42, -0.14), (0.12, -0.34), (-0.20, -0.38), (-0.42, -0.26),
    )
    blade_body_stations = (
        (0.24, 0.185, 50.0, 0.056),
        (0.48, 0.305, 44.0, 0.048),
        (0.80, 0.395, 37.5, 0.038),
        (1.15, 0.410, 31.0, 0.030),
        (1.48, 0.355, 25.5, 0.022),
        (1.70, 0.270, 22.5, 0.017),
    )
    blade_tip_stations = (
        (1.70, 0.270, 22.5, 0.017),
        (1.79, 0.185, 21.0, 0.013),
        (PROP_RADIUS, 0.065, 19.5, 0.009),
    )
    blade_meshes = []
    tip_meshes = []
    cuff_meshes = []
    for bi in range(4):
        theta = bi * math.tau / 4.0 + math.radians(15.0)
        rx, rz = math.cos(theta), math.sin(theta)
        tx, tz = -rz, rx

        def _blade_rings(st_list):
            rings_b = []
            for r, chord, pitch_deg, thick in st_list:
                a = math.radians(pitch_deg)
                cx = rx * r
                cz = THRUST_Z + rz * r
                cdir = (tx * math.cos(a), math.sin(a), tz * math.cos(a))
                hdir = (-tx * math.sin(a), math.cos(a), -tz * math.sin(a))
                rings_b.append([
                    (
                        cx + cdir[0] * chord * sc + hdir[0] * thick * sh,
                        PROP_Y + cdir[1] * chord * sc + hdir[1] * thick * sh,
                        cz + cdir[2] * chord * sc + hdir[2] * thick * sh,
                    )
                    for sc, sh in blade_sec
                ])
            return rings_b

        blade_meshes.append(
            loft(f"PropBladeBody_{bi}", _blade_rings(blade_body_stations),
                 exterior, mats["prop_blade"], cap_start=True, cap_end=True, split_angle_deg=48.0)
        )
        tip_meshes.append(
            loft(f"PropBladeTip_{bi}", _blade_rings(blade_tip_stations),
                 exterior, mats["yellow_tip"], cap_start=True, cap_end=True, split_angle_deg=48.0)
        )
        # Machined aluminum blade root cuff & pitch-change clamping collar
        cuff_meshes.append(
            cylinder_between(
                f"PropBladeCuff_{bi}",
                (rx * 0.15, PROP_Y, THRUST_Z + rz * 0.15),
                (rx * 0.34, PROP_Y, THRUST_Z + rz * 0.34),
                0.068, exterior, mats["metal_hub"], vertices=12,
            )
        )

    # Names MUST contain "Blades" so render_silhouette.py --hide-blades hides them cleanly!
    parent_keep(join_meshes("PropellerBlades", blade_meshes, exterior), prop)
    parent_keep(join_meshes("PropellerBladesTips", tip_meshes, exterior), prop)
    parent_keep(join_meshes("PropellerBladesCuffs", cuff_meshes, exterior), prop)


# ---------------------------------------------------------------------------
# Elliptical Wing, Horizontal Tailplane, Swept Fin & Separated Control Surfaces
# ---------------------------------------------------------------------------


def wing_planform(t: float):
    """Return (x, chord, leading-edge y, centre z) for span fraction t in [-1, 1]."""
    x = SPAN_HALF * t
    a = abs(t)
    # Silky-smooth elliptical P-47D wingtip rounding beyond t = 0.90 (fixes blueprint sampler kink at x=5.80..6.10!)
    if a > 0.90:
        le0, te0 = WING.edges(math.copysign(0.90 * SPAN_HALF, x))
        mid = 0.5 * (le0 + te0) - 0.04 * ((a - 0.90) / 0.10)
        u = min(1.0, (a - 0.90) / 0.10)
        f = math.sqrt(max(0.0, 1.0 - u * u))
        le_y = mid + (le0 - mid) * max(0.04, f)
        te_y = mid + (te0 - mid) * max(0.04, f)
    else:
        le_y, te_y = WING.edges(x)
    chord = max(le_y - te_y, 0.008)
    z = WING_ROOT_Z + math.tan(WING_DIHEDRAL) * max(0.0, abs(x) - WING_ROOT_X)
    return x, chord, le_y, z


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t: float, chord_fraction: float, upper: bool):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, _theta = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.5) * (abs(t) ** 1.4)
    return (
        x,
        le_y + dy * math.cos(twist) - dz * math.sin(twist),
        z_center + dy * math.sin(twist) + dz * math.cos(twist),
    )


def wing_section_loop(t: float, c0: float, c1: float, n_chord: int = 16):
    cs = [c0 + (c1 - c0) * 0.5 * (1.0 - math.cos(math.pi * i / (n_chord - 1))) for i in range(n_chord)]
    upper = [wing_point(t, c, True) for c in cs]
    lower = [wing_point(t, c, False) for c in reversed(cs[1:-1])]
    return upper + lower


def wing_lower_z(x: float, y: float) -> float:
    t = max(-1.0, min(1.0, x / SPAN_HALF))
    _, chord, le_y, _ = wing_planform(t)
    c = max(0.0, min(1.0, (le_y - y) / max(chord, 1e-6)))
    return wing_point(t, c, upper=False)[2]


def wing_upper_z(x: float, y: float) -> float:
    t = max(-1.0, min(1.0, x / SPAN_HALF))
    _, chord, le_y, _ = wing_planform(t)
    c = max(0.0, min(1.0, (le_y - y) / max(chord, 1e-6)))
    return wing_point(t, c, upper=True)[2]


def tail_edges(x: float):
    le_y, te_y = TAIL.edges(x)
    a = abs(x) / TAIL_SPAN_HALF
    if a > 0.94:
        mid = 0.5 * (le_y + te_y)
        u = min(1.0, (a - 0.94) / 0.06)
        f = math.sqrt(max(0.0, 1.0 - u * u))
        le_y = mid + (le_y - mid) * max(0.05, f)
        te_y = mid + (te_y - mid) * max(0.05, f)
    return le_y, te_y


def tail_point(x: float, chord_fraction: float, upper: bool):
    le_y, te_y = tail_edges(x)
    chord = max(le_y - te_y, 0.006)
    yc, yt, _ = naca_offset(0.0, 0.4, TAIL_THICKNESS, chord_fraction)
    dz = (yc + yt if upper else yc - yt) * chord
    return (x, le_y - chord_fraction * chord, TAIL_Z + dz)


def tail_section_loop(x: float, c0: float, c1: float, n_chord: int = 12):
    cs = [c0 + (c1 - c0) * 0.5 * (1.0 - math.cos(math.pi * i / (n_chord - 1))) for i in range(n_chord)]
    upper = [tail_point(x, c, True) for c in cs]
    lower = [tail_point(x, c, False) for c in reversed(cs[1:-1])]
    return upper + lower


def build_surfaces(exterior, mats):
    """Build elliptical P-47D wings, wing-root fillets, tailplane, fin & cleanly
    separated control surfaces (`FlapL/R`, `AileronL/R`, `ElevatorL/R`, `Rudder`).
    """
    mat = mats["airframe"]

    # Center wing carry-through inside lower fuselage
    center_ts = [-0.085, -0.042, 0.0, 0.042, 0.085]
    w_ctr = loft("WingCenter", [wing_section_loop(t, 0.0, 1.0, 14) for t in center_ts],
                 exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    set_part_tag(w_ctr, 1)

    for sign, side in ((-1.0, "L"), (1.0, "R")):
        # Fixed wing torsion box (0.082..0.945, chord 0.0..0.738)
        box_ts = [sign * (0.082 + (0.945 - 0.082) * i / 34.0) for i in range(35)]
        box_ts = sorted(
            set(box_ts + [sign * (WING_ROOT_X / SPAN_HALF), sign * 0.580, sign * 0.618]),
            reverse=(sign < 0),
        )
        w_box = loft(f"WingFixed{side}", [wing_section_loop(t, 0.0, 0.738, 26) for t in box_ts],
                     exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_box, 1)

        # Fixed trailing-edge pier between Flap (0.580) and Aileron (0.618)
        pier_ts = [sign * t for t in ((0.618, 0.599, 0.580) if sign < 0 else (0.580, 0.599, 0.618))]
        w_pier = loft(f"WingMidPier{side}", [wing_section_loop(t, 0.736, 1.0, 8) for t in pier_ts],
                      exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_pier, 1)

        # Smooth rounded elliptical wingtip beyond aileron (0.942..1.000, full chord)
        tip_vals = (0.942, 0.956, 0.970, 0.982, 0.992, 0.997, 1.000)
        tip_ts = [sign * t for t in (reversed(tip_vals) if sign < 0 else tip_vals)]
        w_tip = loft(f"WingTip{side}", [wing_section_loop(t, 0.0, 1.0, 22) for t in tip_ts],
                     exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(w_tip, 1)

        # Sculpted wing-root fuselage fairing fillets
        fillet_rings = []
        for cf in (0.04, 0.18, 0.38, 0.62, 0.85, 0.98):
            t_in = sign * (0.56 / SPAN_HALF)
            t_out = sign * (0.92 / SPAN_HALF)
            p_u_in = wing_point(t_in, cf, True)
            p_u_out = wing_point(t_out, cf, True)
            p_l_in = wing_point(t_in, cf, False)
            p_l_out = wing_point(t_out, cf, False)
            fillet_rings.append([
                (p_u_in[0], p_u_in[1], p_u_in[2] + 0.055),
                (p_u_out[0], p_u_out[1], p_u_out[2] + 0.008),
                (p_l_out[0], p_l_out[1], p_l_out[2] - 0.008),
                (p_l_in[0], p_l_in[1], p_l_in[2] - 0.045),
            ])
        fillet = loft(f"WingRootFillet{side}", fillet_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(fillet, 7)

        # Cleanly separated Flap (0.084..0.578) & Aileron (0.620..0.942), chord 0.742..1.0
        for cname, t0, t1 in ((f"Flap{side}", 0.084, 0.578), (f"Aileron{side}", 0.620, 0.942)):
            st0, st1 = (sign * t1, sign * t0) if sign < 0 else (sign * t0, sign * t1)
            t_mid = 0.5 * (st0 + st1)
            x_mid, chord_mid, le_mid, z_mid = wing_planform(t_mid)
            hinge = (x_mid, le_mid - 0.74 * chord_mid, z_mid)
            c_rings = []
            for i in range(13):
                t = st0 + (st1 - st0) * i / 12.0
                loop = wing_section_loop(t, 0.742, 1.0, 8)
                c_rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in loop])
            ctrl = loft(cname, c_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
            ctrl.location = hinge
            set_part_tag(ctrl, 5)  # Metal-skinned wing control surfaces

        # Underwing flap & aileron hinge actuator fairings
        for t_h in (0.18, 0.36, 0.52, 0.68, 0.84):
            p_lo = wing_point(sign * t_h, 0.74, False)
            box(f"WingHinge{side}_{t_h:.2f}", (p_lo[0], p_lo[1], p_lo[2] - 0.018),
                (0.022, 0.12, 0.030), exterior, mats["metal_strut"])

        # Horizontal Tailplane (chord 0.0..0.696) & cleanly separated Elevator (0.702..1.0)
        xs_tail = [sign * x for x in span_stations(TAIL_SPAN_HALF, 18, 0.10)]
        if sign < 0:
            xs_tail = list(reversed(xs_tail))
        tp = loft(f"Tailplane{side}", [tail_section_loop(x, 0.0, 0.696, 18) for x in xs_tail],
                  exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(tp, 3)

        xs_ttip = [sign * x for x in (0.94 * TAIL_SPAN_HALF, 0.975 * TAIL_SPAN_HALF, TAIL_SPAN_HALF)]
        if sign < 0:
            xs_ttip = list(reversed(xs_ttip))
        ttip = loft(f"TailTip{side}", [tail_section_loop(x, 0.696, 1.0, 7) for x in xs_ttip],
                    exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(ttip, 3)

        x0, x1 = (
            (sign * 0.94 * TAIL_SPAN_HALF, sign * 0.12)
            if sign < 0
            else (sign * 0.12, sign * 0.94 * TAIL_SPAN_HALF)
        )
        x_mid = 0.5 * (x0 + x1)
        le_mid, te_mid = tail_edges(x_mid)
        el_hinge = (x_mid, le_mid - 0.70 * (le_mid - te_mid), TAIL_Z)
        el_rings = []
        for i in range(11):
            x = x0 + (x1 - x0) * i / 10.0
            loop = tail_section_loop(x, 0.702, 1.0, 8)
            el_rings.append([(p[0] - el_hinge[0], p[1] - el_hinge[1], p[2] - el_hinge[2]) for p in loop])
        el = loft(f"Elevator{side}", el_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
        el.location = el_hinge
        set_part_tag(el, 6)  # Fabric-covered elevator

    build_fin(exterior, mats)


def build_fin(exterior, mats):
    """Swept P-47D-25 vertical fin and cleanly separated fabric Rudder (no dorsal fillet)."""
    mat = mats["airframe"]
    hinge_y = _y(RUDDER_HINGE_S)
    root_z = -0.20
    rows = []
    for row in BP.data["side"]["rows"]:
        z = row["z"] + BP.dz
        best = None
        for s_le, s_te in row["runs"]:
            if s_le > FIN_LE_S - 0.5 and s_te > RUDDER_HINGE_S + 0.05:
                if best is None or (s_te - s_le) > (best[1] - best[0]):
                    best = (s_le, s_te)
        if best is not None:
            rows.append((z, best[0], best[1]))
    rows.sort()
    rows = [r for r in rows if r[0] >= root_z]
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
        return (
            rows[i][1] + (rows[i + 1][1] - rows[i][1]) * f,
            rows[i][2] + (rows[i + 1][2] - rows[i][2]) * f,
        )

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
        thickness = 0.11 if z < 1.2 else 0.11 - 0.04 * (z - 1.2) / max(top_z - 1.2, 1e-6)

        def point(x_c, sign_x):
            return (sign_x * naca_offset(0.0, 0.4, thickness, x_c)[1] * chord, le_y - x_c * chord, z)

        fin_xs = [max(0.0, hinge_fraction - 0.004) * 0.5 * (1.0 - math.cos(math.pi * i / 13.0)) for i in range(14)]
        r_start = min(0.95, hinge_fraction + 0.004)
        rudder_xs = [r_start + (1.0 - r_start) * i / 9.0 for i in range(10)]
        fin_rings.append([point(x_c, 1.0) for x_c in fin_xs]
                         + [point(x_c, -1.0) for x_c in reversed(fin_xs[1:])])
        rudder_rings.append([
            (p[0], p[1] - hinge_y, p[2] - hinge_z)
            for p in ([point(x_c, 1.0) for x_c in rudder_xs]
                      + [point(x_c, -1.0) for x_c in reversed(rudder_xs[:-1])])
        ])

    fin = loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    set_part_tag(fin, 4)
    rudder = loft("Rudder", rudder_rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)
    rudder.location = (0.0, hinge_y, hinge_z)
    set_part_tag(rudder, 6)  # Fabric-covered rudder

    # Rudder hinge brackets
    for z_h in (0.05, 0.65, 1.20):
        box(f"FinHinge_{z_h:.2f}", (0.0, hinge_y, z_h), (0.072, 0.036, 0.020), exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# Articulated Wide-Track Undercarriage (Exact Ground Contact Z = -2.805 m)
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    """Articulated Republic P-47D wide-track undercarriage:
    - Main gear (`GearMainL/R`) hinged cleanly under the wing at |X| = 2.62 m with
      recessed Zinc Chromate wing wheel wells, vertical-canted oleo struts (`GearLegL/R`),
      bright chrome telescoping pistons (`GearOleoL/R`), retracting diagonal side/drag
      braces, torque scissor links, sculpted outer gear-leg fairing doors & inner bay
      doors, brake backing plates & hydraulic lines, bolted aluminum hubs (`GearHubL/R`),
      and contoured diamond-tread tyres (`GearWheelL/R`) at EXACT Z = -2.805 m.
    - Articulated tailwheel (`GearTail`) with recessed bay & clam-shell doors, oleo
      strut (`GearTailLeg`), chrome shock piston, twin fork arms (`GearTailFork+1/-1`),
      and contoured diamond-tread tailwheel (`GearTailWheel`) at EXACT Z = -1.600 m.
    """
    for side, suffix in ((-1.0, "L"), (1.0, "R")):
        x_top = side * 2.58
        x_mid = side * 2.65
        x_wheel = side * MAIN_GEAR_X  # +/- 2.75 m
        y_g = MAIN_GEAR_Y             # +0.55 m
        z_wing = wing_lower_z(x_top, y_g) + 0.03
        z_oleo_top = -1.62
        z_wheel = MAIN_WHEEL_Z        # -2.375 m -> tyre bottom = -2.805 m EXACT!
        rad = MAIN_WHEEL_RADIUS       # 0.43 m
        wid = 0.235

        pivot = empty(f"GearMain{suffix}", (x_top, y_g, z_wing), exterior)

        # Recessed Zinc Chromate wing main wheel well (inboard of strut attachment, flush in wing!)
        z_well = wing_lower_z(side * 1.75, y_g) + 0.045
        box(f"MainWheelWell{suffix}", (side * 1.75, y_g, z_well), (1.45, 0.64, 0.06),
            exterior, mats["wheel_well"])
        box(f"MainWheelWellDark{suffix}", (side * 1.75, y_g, z_well + 0.015), (1.32, 0.54, 0.05),
            exterior, mats["exhaust_bore"])

        # Main outer oleo cylinder + retracting diagonal side-brace + upper/lower scissor links
        knee = (x_mid, y_g - 0.18, -1.96)
        leg_parts = [
            cylinder_between(f"GearStrutUpper{suffix}", (x_top, y_g, z_wing),
                             (x_mid, y_g, z_oleo_top), 0.064, exterior, mats["metal_strut"], vertices=16),
            cylinder(f"GearTrunnion{suffix}", (x_top, y_g, z_wing - 0.03), 0.052, 0.24,
                     exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=12),
            cylinder(f"GearOleoCollar{suffix}", (x_mid, y_g, z_oleo_top + 0.04), 0.076, 0.09,
                     exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=14),
            # Diagonal inboard retracting side-brace running into wing wheel well
            cylinder_between(f"GearSideBrace{suffix}", (side * 1.62, y_g + 0.08, wing_lower_z(side * 1.62, y_g) + 0.01),
                             (x_mid - side * 0.02, y_g, -1.52), 0.030, exterior, mats["metal_strut"], vertices=10),
            # Forward drag strut
            cylinder_between(f"GearDragBrace{suffix}", (x_top - side * 0.06, y_g + 0.44, wing_lower_z(x_top, y_g + 0.44) + 0.01),
                             (x_mid, y_g + 0.02, -1.42), 0.026, exterior, mats["metal_strut"], vertices=10),
            # Articulated torque scissor links
            cylinder_between(f"GearScissorUp{suffix}", (x_mid, y_g - 0.03, z_oleo_top + 0.03), knee,
                             0.016, exterior, mats["metal_strut"], vertices=8),
            cylinder_between(f"GearScissorLo{suffix}", knee, (x_mid + side * 0.02, y_g - 0.03, z_wheel + 0.14),
                             0.016, exterior, mats["metal_strut"], vertices=8),
            # Lower axle fork / yoke knuckle
            cylinder_between(f"GearYoke{suffix}", (x_mid, y_g, z_wheel + 0.14),
                             (x_mid + side * 0.04, y_g, z_wheel), 0.052, exterior, mats["metal_strut"], vertices=12),
        ]
        leg_obj = join_meshes(f"GearLeg{suffix}", leg_parts, exterior)

        # Bright chrome telescoping oleo piston (`GearOleoL/R` contract node!)
        oleo_obj = cylinder_between(
            f"GearOleo{suffix}",
            (x_mid, y_g, z_oleo_top + 0.06),
            (x_mid + side * 0.02, y_g, z_wheel + 0.10),
            0.044, exterior, mats["chrome"], vertices=14,
        )

        # Machined steel wheel axle (`GearAxleL/R` contract node!)
        axle_obj = cylinder_between(
            f"GearAxle{suffix}",
            (x_mid, y_g, z_wheel),
            (x_wheel + side * 0.14, y_g, z_wheel),
            0.040, exterior, mats["metal_hub"], vertices=14,
        )

        # Contoured diamond-tread rubber tyre (`GearWheelL/R` contract node at EXACT Z=-2.805 m!)
        wheel_obj = contoured_tyre(
            f"GearWheel{suffix}", (x_wheel, y_g, z_wheel), rad, wid,
            exterior, mats["tyre"], radial_seg=36, diamond_tread=True,
        )

        # Multi-piece bolted aluminum wheel hub + brake drum (`GearHubL/R` contract node!)
        hub_parts = [
            cylinder(f"GearHubMain{suffix}", (x_wheel, y_g, z_wheel), rad * 0.45, wid * 0.90,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=22),
            cylinder(f"GearHubCap{suffix}", (x_wheel + side * 0.02, y_g, z_wheel), rad * 0.21, wid * 1.04,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14),
            cylinder(f"GearScissorPin{suffix}", knee, 0.018, 0.052,
                     exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=8),
        ]
        hub_obj = join_meshes(f"GearHub{suffix}", hub_parts, exterior)

        # Sculpted outer gear-leg fairing door (follows leg!) + open inner wheel-well cover door
        door_outer = box(
            f"GearDoorOuter{suffix}",
            (x_top + side * 0.11, y_g, 0.5 * (z_wing + z_oleo_top) - 0.10),
            (0.022, 0.34, abs(z_wing - z_oleo_top) + 0.22),
            exterior, mats["cowl_flap"],
            rotation=(0.0, side * math.radians(-3.5), 0.0),
        )
        door_inner = box(
            f"GearDoorInner{suffix}",
            (side * 1.12, y_g, z_well - 0.26),
            (0.020, 0.62, 0.46),
            exterior, mats["cowl_flap"],
            rotation=(0.0, side * math.radians(12.0), 0.0),
        )
        # Mudguard / stone guard behind wheel + hydraulic brake hose + 8 hub rim bolts
        detail_parts = [
            clean_tube(
                f"GearBrakeLine{suffix}",
                [
                    (x_top - side * 0.05, y_g - 0.06, z_wing - 0.08),
                    (x_mid - side * 0.06, y_g - 0.07, -1.35),
                    (x_mid - side * 0.07, y_g - 0.12, -1.85),
                    (x_mid - side * 0.04, y_g - 0.04, z_wheel + 0.04),
                ],
                0.010, exterior, mats["dark_ext"], sides=6,
            ),
            # Arched stone/mud splash guard behind upper tyre
            box(f"GearBrakeDrum{suffix}", (x_wheel - side * (wid * 0.46), y_g, z_wheel),
                (0.036, 0.26, 0.26), exterior, mats["dark_ext"]),
        ]
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                detail_parts.append(cylinder(
                    f"GearBolt{suffix}_{bi}_{fs:+.0f}",
                    (x_wheel + fs * wid * 0.46, y_g + 0.145 * math.cos(ba), z_wheel + 0.145 * math.sin(ba)),
                    0.012, 0.016, exterior, mats["dark_ext"], axis=(1, 0, 0), vertices=6,
                ))
        detail_obj = join_meshes(f"GearDetail{suffix}", detail_parts, exterior)
        doors_obj = join_meshes(f"GearDoors{suffix}", [door_outer, door_inner], exterior)

        for part in (leg_obj, oleo_obj, axle_obj, wheel_obj, hub_obj, detail_obj, doors_obj):
            parent_keep(part, pivot)

    # --- Grounded Articulated Tailwheel (`GearTail`, exact ground Z = -1.600 m) ---
    tail_top = FUSELAGE_BOTTOM(TAIL_GEAR_Y + 0.05) + 0.05
    tail_pivot = empty("GearTail", (0.0, TAIL_GEAR_Y + 0.05, tail_top), exterior)

    # Recessed tailwheel well & open clam-shell doors
    box("TailWheelWell", (0.0, TAIL_GEAR_Y + 0.02, tail_top - 0.01), (0.18, 0.42, 0.05),
        exterior, mats["wheel_well"])
    tail_doors = join_meshes("GearTailDoors", [
        box("GearTailDoorL", (-0.11, TAIL_GEAR_Y + 0.02, tail_top - 0.10), (0.014, 0.40, 0.14),
            exterior, mats["cowl_flap"], rotation=(0.0, math.radians(-10.0), 0.0)),
        box("GearTailDoorR", (0.11, TAIL_GEAR_Y + 0.02, tail_top - 0.10), (0.014, 0.40, 0.14),
            exterior, mats["cowl_flap"], rotation=(0.0, math.radians(10.0), 0.0)),
    ], exterior)

    tail_leg = join_meshes("GearTailLeg", [
        cylinder_between("GearTailOleoUpper", (0.0, TAIL_GEAR_Y + 0.05, tail_top),
                         (0.0, TAIL_GEAR_Y - 0.01, TAIL_WHEEL_Z + 0.24), 0.036,
                         exterior, mats["metal_strut"], vertices=12),
        cylinder_between("GearTailDrag", (0.0, TAIL_GEAR_Y + 0.26, tail_top - 0.02),
                         (0.0, TAIL_GEAR_Y - 0.01, TAIL_WHEEL_Z + 0.22), 0.018,
                         exterior, mats["metal_strut"], vertices=8),
        box("GearTailCrown", (0.0, TAIL_GEAR_Y - 0.02, TAIL_WHEEL_Z + 0.18),
            (0.15, 0.062, 0.030), exterior, mats["metal_strut"]),
    ], exterior)
    tail_chrome = cylinder_between("GearTailPiston", (0.0, TAIL_GEAR_Y - 0.01, TAIL_WHEEL_Z + 0.25),
                                   (0.0, TAIL_GEAR_Y - 0.02, TAIL_WHEEL_Z + 0.18), 0.024,
                                   exterior, mats["chrome"], vertices=10)
    tail_parts = [tail_leg, tail_chrome, tail_doors]
    for side in (-1.0, 1.0):
        tail_parts.append(cylinder_between(
            f"GearTailFork{side:+.0f}",
            (side * 0.068, TAIL_GEAR_Y - 0.02, TAIL_WHEEL_Z + 0.18),
            (side * 0.068, TAIL_GEAR_Y - 0.08, TAIL_WHEEL_Z),
            0.014, exterior, mats["metal_strut"], vertices=10,
        ))
    tail_parts.append(contoured_tyre(
        "GearTailWheel", (0.0, TAIL_GEAR_Y - 0.08, TAIL_WHEEL_Z),
        TAIL_WHEEL_RADIUS, 0.105, exterior, mats["tyre"], radial_seg=24, diamond_tread=True,
    ))
    tail_parts.append(cylinder(
        "GearTailHub", (0.0, TAIL_GEAR_Y - 0.08, TAIL_WHEEL_Z),
        TAIL_WHEEL_RADIUS * 0.45, 0.115, exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14,
    ))
    for part in tail_parts:
        parent_keep(part, tail_pivot)


# ---------------------------------------------------------------------------
# Bubble Canopy (EXACT Hero-Cockpit Glazing Envelope) + Exterior-Only Pilot
# Cockpit & Framing under `CanopyFrameLegacy` (Auto-Hidden in Cockpit View!)
# ---------------------------------------------------------------------------


def canopy_ring(y, width, top, base, count=49, exponent=2.15):
    """D-25 bubble: round sides and a slightly flattened crown (EXACT for cockpit fit!)."""
    power = 2.0 / exponent
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, s = math.cos(theta), math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        z = base + (top - base) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


CANOPY_WIDTH = [
    (3.55, 0.20), (3.70, 0.30), (3.95, 0.36), (4.40, 0.38),
    (4.90, 0.37), (5.25, 0.33), (5.45, 0.25), (5.55, 0.14),
]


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


def build_canopy(exterior, mats):
    """Build exact hero-compatible `Canopy` bubble glass + exterior-only canopy
    framing, headrest/armour, N-3B gunsight, cockpit tub & seated USAAF pilot
    under `CanopyFrameLegacy` (auto-hidden whenever hero cockpit is active!).
    """
    count = 49
    ys = [_y(WINDSCREEN_S + (CANOPY_REAR_S - WINDSCREEN_S) * i / 17.0) for i in range(18)]
    rings = []
    for y in ys:
        width, top = canopy_profile(y)
        rings.append(canopy_ring(y, width, top, base=min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03,
                                 count=count))
    # EXACT `Canopy` mesh preserved verbatim for `p47d-25_cockpit.glb`!
    mesh_object(
        "Canopy",
        [v for ring in rings for v in ring],
        [(i * count + j, i * count + j + 1, (i + 1) * count + j + 1, (i + 1) * count + j)
         for i in range(len(rings) - 1) for j in range(count - 1)],
        exterior, mats["glass"], smooth=True, split_angle_deg=58.0,
    )

    # All exterior canopy frames, windscreen arch, rails, cockpit tub, armour,
    # N-3B gunsight & seated USAAF 9th AF pilot go under `CanopyFrameLegacy`!
    legacy = empty("CanopyFrameLegacy", (0.0, 0.0, 0.0), exterior)
    parts_by_mat: dict[str, list[bpy.types.Object]] = {
        "ExtCanopyFrame": [],
        "ExtCockpitInterior": [],
        "ExtCockpitDark": [],
        "ExtCockpitLeather": [],
        "ExtPilotJacket": [],
        "ExtPilotMaeWest": [],
        "ExtPilotSkin": [],
        "ExtCockpitMetal": [],
        "ExtGunsightGlass": [],
    }

    # 1. External Windscreen Foot, Heavy Armoured Windscreen Arch, Rear Bubble Frame & Rails
    for name, s, radius in (
        ("Foot", WINDSCREEN_S + 0.02, 0.020),
        ("Windscreen", WINDSCREEN_S + 0.32, 0.024),
        ("Rear", CANOPY_REAR_S - 0.02, 0.022),
    ):
        y = _y(s)
        width, top = canopy_profile(y)
        parts_by_mat["ExtCanopyFrame"].append(
            clean_tube(
                f"ExtCanopyArch{name}",
                canopy_ring(y, width + 0.005, top + 0.005,
                            base=min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03, count=33),
                radius, exterior, mats["frame_ext"], sides=8,
            )
        )
    # Angled side windscreen quarter-panel mullions framing the flat bullet-proof pane
    y_w0, y_w1 = _y(WINDSCREEN_S + 0.03), _y(WINDSCREEN_S + 0.32)
    w_w0, t_w0 = canopy_profile(y_w0)
    w_w1, t_w1 = canopy_profile(y_w1)
    for side in (-1.0, 1.0):
        parts_by_mat["ExtCanopyFrame"].append(
            clean_tube(
                f"ExtWindscreenPillar{side:+.0f}",
                [(side * 0.14, y_w0, min(FUSELAGE_TOP(y_w0), SILL_Z) + 0.02),
                 (side * 0.16, y_w1, t_w1 - 0.05)],
                0.015, exterior, mats["frame_ext"], sides=6,
            )
        )
        # Canopy sliding sill rails & rear teardrop fairing rail
        rail_pts = [(side * (canopy_profile(y)[0] + 0.004), y,
                     min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.018) for y in ys]
        parts_by_mat["ExtCanopyFrame"].append(
            clean_tube(f"ExtCanopyRail{side:+.0f}", rail_pts, 0.018, exterior, mats["frame_ext"], sides=6)
        )

    # 2. Exterior-Only Dull Dark Green Cockpit Tub, Coaming, N-3B Gunsight & Rear Armour/Headrest
    parts_by_mat["ExtCockpitInterior"].extend([
        box("ExtTubFloor", (0.0, -0.08, -0.10), (0.64, 1.48, 0.04), exterior, mats["interior"]),
        box("ExtTubWallL", (-0.31, -0.08, 0.04), (0.04, 1.44, 0.28), exterior, mats["interior"]),
        box("ExtTubWallR", (0.31, -0.08, 0.04), (0.04, 1.44, 0.28), exterior, mats["interior"]),
        box("ExtRearDeck", (0.0, -0.78, 0.12), (0.52, 0.42, 0.05), exterior, mats["interior"]),
        box("ExtRadioBox", (0.0, -0.84, 0.24), (0.34, 0.24, 0.18), exterior, mats["cockpit_dark"]),
    ])
    # Curved glare shield coaming, instrument panel & N-3B reflector gunsight
    parts_by_mat["ExtCockpitDark"].extend([
        box("ExtGlareShield", (0.0, 0.64, 0.26), (0.50, 0.30, 0.05), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtInstPanel", (0.0, 0.56, 0.10), (0.48, 0.06, 0.30), exterior, mats["cockpit_dark"]),
        box("ExtN3BBase", (0.0, 0.54, 0.31), (0.11, 0.13, 0.07), exterior, mats["cockpit_dark"]),
        box("ExtN3BShade", (0.0, 0.50, 0.42), (0.14, 0.07, 0.018), exterior, mats["cockpit_dark"]),
        # Sloped rear seat armour plate & pylon behind pilot's shoulders/head
        box("ExtSeatArmour", (0.0, -0.54, 0.20), (0.40, 0.04, 0.48), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-12.0), 0.0, 0.0)),
        box("ExtHeadArmour", (0.0, -0.59, 0.46), (0.28, 0.035, 0.24), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
    ])
    parts_by_mat["ExtCockpitMetal"].append(
        box("ExtN3BMount", (0.0, 0.53, 0.35), (0.036, 0.04, 0.06), exterior, mats["metal_strut"])
    )
    parts_by_mat["ExtGunsightGlass"].append(
        box("ExtN3BGlass", (0.0, 0.52, 0.39), (0.12, 0.008, 0.10), exterior, mats["glass_clear"],
            rotation=(math.radians(-42.0), 0.0, 0.0))
    )
    parts_by_mat["ExtCockpitLeather"].append(
        box("ExtHeadrestPad", (0.0, -0.54, 0.47), (0.16, 0.075, 0.11), exterior, mats["leather"])
    )

    # 3. Seated USAAF 9th AF Fighter Pilot Figure (A-2 jacket, Mae West, helmet, goggles, O2 mask)
    py = -0.26
    sz = 0.02
    parts_by_mat["ExtPilotJacket"].extend([
        box("ExtPilotTorso", (0.0, py - 0.04, sz + 0.19), (0.34, 0.21, 0.32), exterior, mats["pilot_jacket"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
        cylinder_between("ExtPilotArmL", (-0.18, py - 0.03, sz + 0.28), (-0.16, py + 0.18, sz + 0.14),
                         0.052, exterior, mats["pilot_jacket"], vertices=10),
        cylinder_between("ExtPilotArmR", (0.18, py - 0.03, sz + 0.28), (0.10, py + 0.22, sz + 0.14),
                         0.052, exterior, mats["pilot_jacket"], vertices=10),
    ])
    # Yellow B-4 Mae West life preserver collar & chest lobes
    parts_by_mat["ExtPilotMaeWest"].extend([
        box("ExtMaeWestL", (-0.095, py + 0.05, sz + 0.24), (0.11, 0.06, 0.22), exterior, mats["pilot_mae_west"]),
        box("ExtMaeWestR", (0.095, py + 0.05, sz + 0.24), (0.11, 0.06, 0.22), exterior, mats["pilot_mae_west"]),
        cylinder("ExtMaeWestCollar", (0.0, py - 0.02, sz + 0.36), 0.11, 0.05,
                 exterior, mats["pilot_mae_west"], axis=(0, 0, 1), vertices=14),
    ])
    # Neck & face
    parts_by_mat["ExtPilotSkin"].extend([
        cylinder("ExtPilotNeck", (0.0, py - 0.01, sz + 0.39), 0.058, 0.075,
                 exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=12),
        cylinder("ExtPilotFace", (0.0, py + 0.015, sz + 0.475), 0.078, 0.11,
                 exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=14),
    ])
    # Brown leather Type A-11 flight helmet dome
    head_rings = [
        [(rx * math.cos(a), py + 0.005 + ry * math.sin(a), sz + dz)
         for a in (math.tau * i / 14 for i in range(14))]
        for dz, rx, ry in (
            (0.42, 0.062, 0.072),
            (0.475, 0.092, 0.102),
            (0.530, 0.086, 0.094),
            (0.572, 0.044, 0.048),
        )
    ]
    parts_by_mat["ExtCockpitLeather"].append(
        loft("ExtPilotHelmet", head_rings, exterior, mats["leather"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)
    )
    # Dark Polaroid flight goggles & A-14 rubber oxygen mask
    parts_by_mat["ExtCockpitDark"].extend([
        box("ExtPilotGoggles", (0.0, py + 0.102, sz + 0.500), (0.105, 0.024, 0.036), exterior, mats["cockpit_dark"]),
        box("ExtPilotO2Mask", (0.0, py + 0.095, sz + 0.440), (0.072, 0.052, 0.064), exterior, mats["cockpit_dark"]),
    ])

    for group_name, parts in parts_by_mat.items():
        if parts:
            parent_keep(maybe_join(group_name, parts, exterior), legacy)


def build_cockpit(cockpit, mats):
    """Legacy fallback `CockpitInterior` (`CockpitStatic` + 7 `Needle*` contract nodes).
    Automatically hidden in external view and whenever `p47d-25_cockpit.glb` is active.
    """
    interior = mats["interior"]
    dark = mats["dark_ext"]
    metal = mats["metal_strut"]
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

    tilt = math.radians(-8.0)
    box("InstrumentPanel", (0.0, 0.70, 0.42), (0.52, 0.06, 0.40), cockpit, dark,
        rotation=(tilt, 0.0, 0.0))
    box("PanelFace", (0.0, 0.668, 0.42), (0.48, 0.02, 0.34), cockpit, face,
        rotation=(tilt, 0.0, 0.0))
    box("GlareShield", (0.0, 0.72, 0.61), (0.60, 0.14, 0.03), cockpit, leather,
        rotation=(math.radians(-14.0), 0.0, 0.0))

    for i in range(8):
        x = (-1.5 + (i % 4)) * 0.105
        z = 0.505 - (i // 4) * 0.115
        cylinder(f"Gauge{i}", (x, 0.658, z), 0.046, 0.018, cockpit, metal,
                 axis=(0.0, 1.0, 0.0), vertices=14)
        cylinder(f"GaugeFace{i}", (x, 0.650, z), 0.037, 0.016, cockpit, face,
                 axis=(0.0, 1.0, 0.0), vertices=14)

    needle_names = ("NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
                    "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil")
    for index, name in enumerate(needle_names):
        x = (-1.5 + (index % 4)) * 0.105
        z = 0.505 - (index // 4) * 0.115
        gauge_needle(name, (x, 0.637, z), 0.039, cockpit, mats["needle"])

    box("SeatPan", (0.0, -0.30, 0.02), (0.42, 0.38, 0.08), cockpit, leather)
    box("SeatBack", (0.0, -0.52, 0.30), (0.42, 0.09, 0.50), cockpit, leather)
    box("SeatArmour", (0.0, -0.60, 0.32), (0.46, 0.04, 0.56), cockpit, dark)
    box("LapBelt", (0.0, -0.37, 0.10), (0.34, 0.045, 0.04), cockpit, harness)
    cylinder_between("ControlColumn", (0.0, 0.40, -0.05), (0.0, 0.34, 0.24),
                     0.026, cockpit, metal)


# ---------------------------------------------------------------------------
# 8x .50-Cal M2 Browning Wing Guns, Pylon Shackles, Aerials, Pitot & Nav Lights
# ---------------------------------------------------------------------------


def build_weapons_and_details(exterior, mats):
    """Build 8x staggered .50-cal M2 Browning wing barrels & blast tubes,
    underwing pylon shackles, dorsal/ventral aerials, chrome pitot, spine fuel
    caps, landing light & wingtip/tail navigation lights.
    """
    # 1. 8x .50-cal M2 Browning staggered wing barrels with stainless blast tubes & bezels
    gun_xs = (2.55, 2.90, 3.25, 3.60)
    # Slight authentic P-47D outboard stagger in protrusion along elliptical leading edge
    protrusions = (0.32, 0.30, 0.28, 0.26)
    for side in (-1.0, 1.0):
        for index, (gun_x, prot) in enumerate(zip(gun_xs, protrusions)):
            x = side * gun_x
            le_y, _ = WING.edges(x)
            p_hi = wing_point(x / SPAN_HALF, 0.025, True)
            p_lo = wing_point(x / SPAN_HALF, 0.025, False)
            z = 0.5 * (p_hi[2] + p_lo[2]) + 0.008
            # Leading-edge stainless blast-port fairing collar
            cylinder_between(
                f"GunBlastCollar{side:+.0f}_{index}",
                (x, le_y - 0.08, z), (x, le_y + 0.06, z),
                0.028, exterior, mats["metal_hub"], vertices=12,
            )
            # Detailed .50-cal M2 Browning barrel + perforated jacket + muzzle bore
            build_m2_gun(
                f"WingGun{side:+.0f}_{index}",
                (x, le_y - 0.04, z), (x, le_y + prot, z),
                exterior, mats,
            )

        # Flush stainless latches along upper wing gun-bay access door edges (|X| = 2.38..3.78)
        for lx_abs in (2.60, 3.08, 3.56):
            lx = side * lx_abs
            le_l, te_l = WING.edges(lx)
            ly = le_l - 0.56 * (le_l - te_l)
            lz = wing_upper_z(lx, ly) + 0.004
            box(f"GunBayLatch{side:+.0f}_{lx_abs:.2f}", (lx, ly, lz),
                (0.048, 0.018, 0.008), exterior, mats["metal_hub"])

    # 2. Underwing Bomb / Drop-Tank Pylon Shackles (streamlined D-25 shackles at |X| = 1.72 m)
    for side in (-1.0, 1.0):
        px = side * 1.72
        le_p, te_p = WING.edges(px)
        py_mid = le_p - 0.34 * (le_p - te_p)
        z_lo = wing_lower_z(px, py_mid)
        pylon_rings = [
            ellipse_y(px, py_mid + dy, z_lo - dz, rx, rz, 12)
            for dy, rx, rz, dz in (
                (0.32, 0.014, 0.022, 0.03),
                (0.18, 0.042, 0.072, 0.065),
                (-0.18, 0.042, 0.072, 0.065),
                (-0.34, 0.014, 0.022, 0.03),
            )
        ]
        pf = loft(f"PylonFairing{side:+.0f}", pylon_rings, exterior, mats["airframe"],
                  cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(pf, 7)
        # Sway-brace arms & twin bomb shackle lugs under pylon
        for sy in (-0.12, 0.12):
            cylinder(f"PylonLug{side:+.0f}_{sy:+.2f}", (px, py_mid + sy, z_lo - 0.135),
                     0.012, 0.048, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=8)
            for sw in (-1.0, 1.0):
                cylinder_between(
                    f"PylonSway{side:+.0f}_{sy:+.2f}_{sw:+.0f}",
                    (px + sw * 0.035, py_mid + sy, z_lo - 0.08),
                    (px + sw * 0.115, py_mid + sy, z_lo - 0.145),
                    0.009, exterior, mats["metal_strut"], vertices=8,
                )

    # 3. Chrome Pitot Probe under Starboard Outer Wing (X = +4.60 m)
    px = 4.60
    le_p, _ = WING.edges(px)
    pz = wing_lower_z(px, le_p - 0.10)
    cylinder_between("PitotMast", (px, le_p - 0.10, pz + 0.02),
                     (px, le_p - 0.10, pz - 0.16), 0.014, exterior, mats["metal_strut"], vertices=10)
    cylinder_between("PitotBase", (px, le_p - 0.12, pz - 0.16),
                     (px, le_p + 0.08, pz - 0.16), 0.013, exterior, mats["metal_hub"], vertices=10)
    cylinder_between("PitotTip", (px, le_p + 0.06, pz - 0.16),
                     (px, le_p + 0.42, pz - 0.16), 0.008, exterior, mats["chrome"], vertices=10)

    # 4. Port-Wing Retractable Landing Light Lens under Outer Wing (X = -4.25 m)
    lx = -4.25
    le_l, te_l = WING.edges(lx)
    ly_l = le_l - 0.24 * (le_l - te_l)
    lz_l = wing_lower_z(lx, ly_l)
    cylinder("LandingLightBezel", (lx, ly_l, lz_l - 0.006), 0.105, 0.018,
             exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=16)
    cylinder("LandingLightLens", (lx, ly_l, lz_l - 0.012), 0.092, 0.010,
             exterior, mats["glass_clear"], axis=(0, 0, 1), vertices=16)

    # 5. Dorsal VHF Blade Aerial Mast + Aft Whip Aerial + Ventral IFF Whip
    mast_y = _y(MAST_S)
    mast_base_z = FUSELAGE_TOP(mast_y)
    mast_rings = [
        [(0.011 * math.cos(a), mast_y + 0.048 * math.sin(a), mast_base_z - 0.02)
         for a in (math.tau * k / 12 for k in range(12))],
        [(0.009 * math.cos(a), mast_y - 0.015 + 0.040 * math.sin(a), mast_base_z + 0.16)
         for a in (math.tau * k / 12 for k in range(12))],
        [(0.006 * math.cos(a), mast_y - 0.032 + 0.026 * math.sin(a), mast_base_z + 0.34)
         for a in (math.tau * k / 12 for k in range(12))],
    ]
    loft("AntennaMast", mast_rings, exterior, mats["dark_ext"], cap_start=True, cap_end=True, split_angle_deg=44.0)
    cylinder("AntennaMastFoot", (0.0, mast_y, mast_base_z + 0.004), 0.046, 0.016,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=12)
    # Aft dorsal IFF whip aerial behind mast (s = 7.45)
    wy = _y(7.45)
    wz = FUSELAGE_TOP(wy)
    cylinder_between("DorsalWhip", (0.0, wy, wz - 0.01), (0.0, wy - 0.09, wz + 0.24),
                     0.0045, exterior, mats["chrome"], vertices=6)
    # Ventral IFF whip aerial under mid-rear belly (s = 8.40)
    vy = _y(8.40)
    vz = FUSELAGE_BOTTOM(vy)
    cylinder_between("VentralWhip", (0.0, vy, vz + 0.01), (0.0, vy - 0.07, vz - 0.22),
                     0.0045, exterior, mats["chrome"], vertices=6)

    # 6. Flush Machined Spine Fuel Filler Caps (main & aux tanks at s = 6.05, 6.85)
    for s, radius in ((6.05, 0.068), (6.85, 0.052)):
        y = _y(s)
        cylinder(f"FuelCap{s:.2f}", (0.0, y, FUSELAGE_TOP(y) + 0.004), radius, 0.012,
                 exterior, mats["metal_hub"], axis=(0.0, 0.0, 1.0), vertices=16)

    # 7. Wingtip Navigation Lights (port red, starboard green) & White Tail Navigation Light
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * (SPAN_HALF - 0.04)
        _, _, tle, tz = wing_planform(tx / SPAN_HALF)
        cylinder(f"NavLightBezel{side}", (tx - sign * 0.015, tle - 0.08, tz), 0.025, 0.030,
                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=10)
        cylinder(f"NavLight{side}", (tx, tle - 0.07, tz), 0.022, 0.044,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    # Tail rudder trailing-edge white navigation light
    cylinder("TailLight", (0.0, _y(FUSELAGE_END_S) + 0.02, -0.35), 0.018, 0.032,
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
        print(f"[p47d] baked {out_npy} ({arr.shape})")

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
# Materials, Consolidation & Fast UVs
# ---------------------------------------------------------------------------


def create_materials(texture_dir: Path, fast: bool) -> dict[str, bpy.types.Material]:
    paint_path = str(texture_dir / "p47_paint_albedo.png")
    normal_path = str(texture_dir / "p47_camo_normal.png")
    orm_path = str(texture_dir / "p47_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.32, 0.31, 0.20, 1.0]),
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
        "airframe": skin_mat,
        "glass": material("glass", (0.42, 0.54, 0.58), roughness=0.05, metallic=0.08, alpha=0.26, double_sided=True),
        "glass_clear": material("optical_glass", (0.38, 0.52, 0.56), roughness=0.05, metallic=0.08, alpha=0.24, double_sided=True),
        "frame_ext": material("frame_ext", (0.072, 0.074, 0.052), roughness=0.56, metallic=0.24),
        "dark_ext": material("dark_ext", (0.022, 0.023, 0.024), roughness=0.78, metallic=0.14),
        "spinner": material("spinner", (0.078, 0.078, 0.056), roughness=0.46, metallic=0.22),
        "prop_blade": material("prop_blade", (0.022, 0.023, 0.024), roughness=0.40, metallic=0.18),
        "yellow_tip": material("yellow_tip", (0.84, 0.64, 0.10), roughness=0.42, metallic=0.04),
        "cowl_flap": material("cowl_flap", (0.088, 0.084, 0.052), roughness=0.64, metallic=0.08),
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
        "harness": material("harness", (0.24, 0.21, 0.12), roughness=0.92, metallic=0.0),
        "needle": material("needle", (0.84, 0.84, 0.78), roughness=0.45, metallic=0.10),
        "gauge_face": material("gauge_face", (0.045, 0.055, 0.045), roughness=0.55, metallic=0.05),
        "pilot_jacket": material("pilot_jacket", (0.115, 0.058, 0.032), roughness=0.70, metallic=0.0),
        "pilot_mae_west": material("pilot_mae_west", (0.66, 0.48, 0.10), roughness=0.74, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.46, 0.29, 0.20), roughness=0.62, metallic=0.0),
        "port_lens": material("port_lens", (0.48, 0.015, 0.012), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.014, 0.34, 0.10), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.86, 0.85, 0.78), roughness=0.12, metallic=0.10),
    }


def consolidate(exterior, cockpit, mats):
    """Join static `airframe` meshes into `ExteriorStatic` (strictly outside
    `intrusion_box`!), group static hardware meshes per single material, and join
    legacy fallback `CockpitStatic` under `CockpitInterior`.
    """
    protected = set()
    roots = [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder", "GearMainL", "GearMainR",
        "GearTail", "Canopy", "CanopyFrameLegacy",
        "FuselageFront", "FuselageCenter", "FuselageRear",
    ]
    for name in roots:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            protected.update(id(part) for part in descendants(obj))

    # 1. ExteriorStatic: ALL static `airframe` meshes (zero cockpit-box intrusion!)
    static_airframe = [
        obj for obj in collection_objects(exterior)
        if obj.type == "MESH"
        and id(obj) not in protected
        and len(obj.material_slots) == 1
        and obj.material_slots[0].material == mats["airframe"]
    ]
    ext_static = join_meshes("ExteriorStatic", static_airframe, exterior)
    protected.add(id(ext_static))

    # 2. Group remaining static hardware meshes cleanly per single material
    groups = [
        ("ExteriorGlassClear", mats["glass_clear"]),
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
        ("ExteriorCockpitDark", mats["cockpit_dark"]),
        ("ExteriorPortLens", mats["port_lens"]),
        ("ExteriorStarboardLens", mats["starboard_lens"]),
        ("ExteriorTailLens", mats["tail_lens"]),
    ]
    for group_name, mat in groups:
        parts = [
            obj for obj in collection_objects(exterior)
            if obj.type == "MESH"
            and id(obj) not in protected
            and len(obj.material_slots) == 1
            and obj.material_slots[0].material == mat
        ]
        if len(parts) == 1:
            parts[0].name = group_name
        elif len(parts) > 1:
            join_meshes(group_name, parts, exterior)

    # 3. Legacy fallback `CockpitStatic` under `CockpitInterior`
    cockpit_root = bpy.data.objects.get("CockpitInterior")
    if cockpit_root is not None:
        cockpit_meshes = [
            obj for obj in descendants(cockpit_root)
            if obj.type == "MESH" and not obj.name.startswith("Needle")
        ]
        join_meshes("CockpitStatic", cockpit_meshes, cockpit)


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
    texture_dir = model_dir / "textures"
    source_dir = root / "art/aircraft" / ID
    texture_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    fast = os.getenv("AIRCRAFT_FAST") == "1"
    mats = create_materials(texture_dir, fast)

    build_fuselage(exterior, mats["airframe"])
    build_surfaces(exterior, mats)
    build_cowl_and_r2800(exterior, mats)
    build_propeller(exterior, mats)
    build_gear(exterior, mats)
    build_canopy(exterior, mats)
    build_weapons_and_details(exterior, mats)
    build_cockpit(cockpit, mats)

    cockpit_root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    for obj in collection_objects(cockpit):
        if obj is not cockpit_root:
            parent_keep(obj, cockpit_root)
    empty("DamageSmokeAnchor", (0.0, _y(1.35), _z(0.10)), exterior)

    consolidate(exterior, cockpit, mats)
    ext_objects = collection_objects(exterior)
    all_objects = ext_objects + collection_objects(cockpit)
    painted = textured_objects(ext_objects, "airframe")

    if not fast:
        # Triangulate only large n-gon end-caps (>4 verts) before atlas_unwrap
        for obj in painted:
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            ngons = [f for f in bm.faces if len(f.verts) > 4]
            if ngons:
                bmesh.ops.triangulate(bm, faces=ngons)
                bm.to_mesh(obj.data)
            bm.free()

        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in all_objects if obj.type == "MESH" and obj not in painted]
        assign_fast_uvs(others)

        ao_path = str(texture_dir / "p47_camo_ao.png")
        cache_dir = os.path.expanduser("~/.cache/iron-skies/p47d-25-exterior-pbr/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)

        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_p47d_skin.py"),
                cache_dir,
                str(texture_dir),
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
        assign_fast_uvs([obj for obj in all_objects if obj.type == "MESH"])

    for obj in all_objects:
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Republic P-47D-25-RE Thunderbolt"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = (
        "P-47D-25-RE 42-26641 (A8-K, 391st FS / 366th FG, 9th AF, Normandy, June 1944, Protected ADR-0015)"
    )

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(source_dir / f"{ID}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = str(model_dir / f"{ID}_lod0.glb")
    export_glb(glb_path, all_objects)

    total_tris = 0
    for obj in all_objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris:,} tris)")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
