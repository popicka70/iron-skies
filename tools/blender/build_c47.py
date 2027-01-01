"""Build the Douglas C-47A Skytrain (4K PBR showcase exterior, Protected ADR-0015).

Shape sources: `art/aircraft/c47/profiles.json`, traced from the public-domain
NASA Dryden C-47/R4D general arrangement (NASA Photo ID EG-0016-01).
Airframe identity: Douglas C-47A-15-DK Skytrain, serial 42-92847 "That's All,
Brother", codes 3X-W, 87th Troop Carrier Squadron / 438th Troop Carrier Group,
IX Troop Carrier Command, RAF Greenham Common, 6 June 1944 (D-Day Invasion Stripes).
100% original geometry & procedural 4K PBR textures via `build_c47_skin.py`.

Blender frame: +Y nose, +Z up, +X starboard, metres, origin at sim CoG.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_c47.py

Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_c47.py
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

from aircraft_blueprint import Blueprint, Planform, egg_section, span_stations  # noqa: E402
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

ID = "c47"
SPAN = 29.11
SPAN_HALF = SPAN / 2.0
LENGTH = 19.43

# Nose tip at Y = +7.00 puts the main gear (s = 5.00 -> Y = +2.00) ahead of
# CoG and the tailwheel (s = 16.45 -> Y = -9.45) behind it, matching aircraft.json.
SPINNER_TIP_Y = 7.00
THRUST_Z = 0.0
BP = Blueprint("c47", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)
SIDE_DZ = BP.dz


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a drawing profile height (relative to the view centre)."""
    return rel + SIDE_DZ


# Drawing stations (metres aft of the nose tip) on the de-rotated level view.
WINDSCREEN_S = (1.35, 2.25)
CANOPY_REAR_S = 3.10
ASTRODOME_S = 4.10
FIN_LE_S = 15.46
RUDDER_HINGE_S = 18.615
FUSELAGE_END_S = 19.41
TAIL_POINT_Z = 0.22
CARGO_DOOR_S = (11.30, 12.80)

# Level-frame heights (metres, model Z).
WING_ROOT_Z = -0.55
NACELLE_Z = -1.04
TAIL_Z = 0.72

# Fuselage envelope curves refined directly against profiles.json & NASA EG-0016-01;
# nose cowl (s <= 1.42) decouples cleanly below the stepped V-pane windshield (Z <= 1.035 m)
# so ExteriorSkin never intrudes into the stepped windscreen footprint.
FUSELAGE_TOP = BP.top_curve(
    windows=[(_y(1.25), _y(4.05)), (_y(FIN_LE_S - 0.20), _y(FUSELAGE_END_S + 0.40))],
    anchors=[
        (_y(0.0), 0.00),
        (_y(1.20), 0.91),
        (_y(1.42), 1.030),
        (_y(1.82), 1.460),
        (_y(2.45), 1.535),
        (_y(2.95), 1.595),
        (_y(4.05), 1.590),
        (_y(FIN_LE_S), 1.50),
        (_y(17.0), 0.90),
        (_y(18.6), 0.46),
        (_y(FUSELAGE_END_S), TAIL_POINT_Z),
    ],
    radius=2,
)

# Smooth belly curve matching profiles.json with C2 continuity (zero chin kink!)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows=[(_y(0.0), _y(13.00)), (_y(15.70), _y(17.30))],
    anchors=[
        (_y(0.00), 0.00),
        (_y(0.06), -0.17),
        (_y(0.20), -0.35),
        (_y(0.50), -0.54),
        (_y(1.00), -0.73),
        (_y(1.60), -0.89),
        (_y(2.20), -1.01),
        (_y(2.80), -1.10),
        (_y(4.00), -1.18),
        (_y(6.50), -1.28),
        (_y(8.50), -1.32),
        (_y(10.50), -1.24),
        (_y(12.60), -1.04),
        (_y(14.00), -0.86),
        (_y(15.70), -0.59),
        (_y(17.30), -0.27),
        (_y(18.60), 0.02),
        (_y(FUSELAGE_END_S), TAIL_POINT_Z),
    ],
    radius=2,
)

# Smooth rounded Douglas DC-3/C-47 oval nose transitioning cleanly into the
# 1.245 m half-width cabin (shielded across s=0..12.60 from the forward-shifted
# nacelles and wing root so the fuselage/cockpit envelope stays exact).
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows=[(_y(0.0), _y(12.60)), (_y(16.30), _y(19.50))],
    anchors=[
        (_y(0.00), 0.015),
        (_y(0.04), 0.105),
        (_y(0.12), 0.21),
        (_y(0.25), 0.30),
        (_y(0.50), 0.50),
        (_y(0.90), 0.68),
        (_y(1.40), 0.85),
        (_y(1.90), 0.99),
        (_y(2.50), 1.09),
        (_y(3.00), 1.15),
        (_y(3.50), 1.20),
        (_y(4.00), 1.23),
        (_y(4.50), 1.24),
        (_y(5.00), 1.245),
        (_y(5.50), 1.248),
        (_y(12.60), 1.25),
        (_y(13.00), 1.225),
        (_y(14.00), 1.12),
        (_y(15.00), 1.02),
        (_y(16.00), 0.915),
        (_y(16.30), 0.87),
        (_y(18.00), 0.54),
        (_y(19.00), 0.24),
        (_y(FUSELAGE_END_S), 0.025),
    ],
    radius=2,
)

FUSELAGE_SEGMENTS = 44

# Wing planform from NASA EG-0016-01 (nose-aligned top view: center LE s=4.87, TE s=9.15)
WING_BREAK_X = 3.80
WING_DIHEDRAL = math.radians(5.5)
WING_ROOT_THICKNESS = 0.15
WING_TIP_THICKNESS = 0.10
WING_CAMBER = 0.02
WING_ROOT_X = 3.80
_WING_STATIONS = [
    (round(x, 3), le, te)
    for x, le, te in BP.planform(y_min=_y(10.50), y_max=_y(4.50), x_min=WING_ROOT_X)
]
WING = Planform(_WING_STATIONS, WING_ROOT_X, SPAN_HALF)

# Horizontal tailplane
TAIL_ROOT_X = 0.42
_TAIL_STATIONS = [
    (0.42, _y(16.40), _y(19.20)),
    (1.50, _y(16.70), _y(19.18)),
    (2.50, _y(17.10), _y(19.18)),
    (3.50, _y(17.50), _y(19.13)),
    (4.00, _y(17.80), _y(19.00)),
    (4.30, _y(18.30), _y(18.60)),
]
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_THICKNESS = 0.10

# Pratt & Whitney R-1830-92 Twin Wasp nacelles & Hamilton Standard Hydromatic props
# Measured directly on NASA EG-0016-01 side & plan (prop plane s=2.86, cowl lip s=3.00).
NACELLE_X = 2.82
NACELLE_FRONT_S = 3.00
NACELLE_REAR_S = 6.85
NACELLE_RADIUS = 0.74
PROP_S = 2.86
PROP_RADIUS = 3.505 / 2.0  # 1.7525 m (11 ft 6 in Hamilton Standard Hydromatic)

# Undercarriage (NASA EG-0016-01 wheelbase 11.16 m on aircraft.json 10.3 deg ground line)
MAIN_WHEEL_RADIUS = 0.57
MAIN_WHEEL_S = 5.89
TAIL_WHEEL_S = 17.05
TAIL_WHEEL_RADIUS = 0.28
MAIN_CONTACT_Z = -3.182
TAIL_CONTACT_Z = -1.144
MAIN_AXLE_Z = MAIN_CONTACT_Z + MAIN_WHEEL_RADIUS  # -2.612 m
TAIL_AXLE_Z = TAIL_CONTACT_Z + TAIL_WHEEL_RADIUS  # -0.864 m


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
        2 = Engine Nacelles, Cowlings & Scoops
        3 = Tailplane
        4 = Vertical Fin
        5 = Control Surfaces (Flaps, Ailerons, Elevators, Rudder)
        6 = Wing-Root Fairing & Ventral Fairings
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


def contoured_tyre(name: str, center, radius: float, width: float, collection, mat,
                   radial_seg: int = 28, diamond_tread: bool = False):
    """Heavy Douglas C-47 aircraft tyre loft (exact outer radius for ground contact)."""
    cx, cy, cz = center
    hw = width * 0.5
    r_rim = radius * 0.46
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
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.46 * (top - bottom)
    return width, top, bottom, mid


def fuselage_surface_point(y: float, angle: float, offset: float = 0.0):
    """Point on the C-47 fuselage egg cross-section with outward normal offset."""
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    c, sn = math.cos(angle), math.sin(angle)
    n = 2.35 if sn >= 0.0 else 2.25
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


def curved_patch(name: str, point, exterior, mats, pane: str = "window", div: int = 3, frame_r: float = 0.012):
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
# Fuselage, Real Flight-Deck Cutout, Stepped V-Pane Windshield & Cabin Windows
# ---------------------------------------------------------------------------


def build_flight_deck_interior(exterior, mats):
    """Sealed ANA 611 Interior Green C-47A flight deck visible through the stepped
    Douglas V-pane windshield & side sliding windows: glare shield, instrument panel,
    6-lever Twin Wasp center throttle pedestal, dual control yokes & seated Pilot /
    Co-Pilot silhouettes! Strictly inset inside fuselage envelope.
    """
    z_floor = 0.48

    # Conformant ANA 611 Interior Green cockpit tub strictly inset 6 cm inside skin
    tub_s = [1.45, 1.85, 2.25, 2.65, 3.05]
    tub_rings = []
    for s in tub_s:
        y = _y(s)
        ring = []
        for i in range(18):
            ang = math.radians(170.0 + i * 200.0 / 17.0)
            p = fuselage_surface_point(y, ang, offset=-0.065)
            ring.append((p[0], p[1], max(z_floor, min(1.06, p[2]))))
        tub_rings.append(ring)
    loft("FlightDeckTub", tub_rings, exterior, mats["interior"],
         cap_start=True, cap_end=True, split_angle_deg=45.0)

    inset_bulkhead("FlightDeckFwdBulk", 1.44, z_floor, 0.98, 0.065, exterior, mats["cockpit_dark"])
    inset_bulkhead("FlightDeckAftBulk", 3.08, z_floor, 1.50, 0.065, exterior, mats["cockpit_dark"])

    # Main flight instrument panel, sloped anti-glare shield & central pedestal
    box("FlightDeckInstrumentPanel", (0.0, _y(1.86), 0.78),
        (1.18, 0.14, 0.34), exterior, mats["cockpit_dark"])
    box("FlightDeckGlareShield", (0.0, _y(1.78), 0.95),
        (1.14, 0.28, 0.036), exterior, mats["cockpit_dark"])
    # Subtle metallic dial bezel clusters on instrument panel
    for dx in (-0.34, -0.18, 0.0, 0.18, 0.34):
        cylinder(f"InstrBezel_{dx:+.2f}", (dx, _y(1.93), 0.84), 0.038, 0.018,
                 exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=10)
    # Central Twin Wasp throttle / prop / mixture pedestal (6 levers!)
    box("FlightDeckPedestal", (0.0, _y(2.08), 0.70),
        (0.22, 0.36, 0.34), exterior, mats["cockpit_dark"])
    for ti in range(6):
        tx = -0.075 + ti * 0.030
        cylinder_between(f"ThrottleLever{ti}", (tx, _y(2.04), 0.85), (tx, _y(1.96), 0.99),
                         0.0065, exterior, mats["metal_hub"], vertices=6)

    # Side-by-side USAAF Pilot (port, -X) & Co-Pilot (starboard, +X) with dual yokes!
    # Seated at py = _y(2.74) = 4.26, seat_z = 0.54 (max helmet Z = 1.17 < 1.220) so chase
    # silhouettes stay visible in external views without blocking the eye-Y roof ray.
    for sx, role in ((-0.37, "Pilot"), (0.37, "CoPilot")):
        py = _y(2.74)
        seat_z = 0.54
        box(f"{role}SeatPan", (sx, py, seat_z), (0.38, 0.38, 0.06), exterior, mats["interior"])
        box(f"{role}SeatBack", (sx, py - 0.17, seat_z + 0.28), (0.36, 0.055, 0.48), exterior, mats["interior"])

        # Douglas control column & twin-grip spectacle yoke
        cylinder_between(f"{role}YokeCol", (sx, _y(2.10), seat_z - 0.10), (sx, _y(2.24), seat_z + 0.32),
                         0.020, exterior, mats["cockpit_dark"], vertices=8)
        box(f"{role}YokeBar", (sx, _y(2.24), seat_z + 0.32), (0.28, 0.024, 0.024), exterior, mats["cockpit_dark"])
        for hs in (-1.0, 1.0):
            cylinder(f"{role}YokeGrip_{hs:+.0f}", (sx + hs * 0.13, _y(2.24), seat_z + 0.385),
                     0.014, 0.125, exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=6)

        # Seated USAAF Troop Carrier crew silhouette (A-2 jacket, Mae West, Type B helmet)
        box(f"{role}Torso", (sx, py, seat_z + 0.25), (0.27, 0.18, 0.31), exterior, mats["pilot_jacket"])
        box(f"{role}Shoulders", (sx, py + 0.01, seat_z + 0.39), (0.35, 0.16, 0.10), exterior, mats["pilot_jacket"])
        box(f"{role}MaeWest", (sx, py + 0.03, seat_z + 0.42), (0.22, 0.17, 0.06), exterior, mats["pilot_mae_west"])
        cylinder(f"{role}Neck", (sx, py + 0.02, seat_z + 0.48), 0.046, 0.060,
                 exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8)
        head_rings = [
            [(sx + rx * math.cos(a), py + 0.035 + ry * math.sin(a), seat_z + dz)
             for a in (math.tau * i / 12 for i in range(12))]
            for dz, rx, ry in (
                (0.49, 0.062, 0.072),
                (0.545, 0.088, 0.100),
                (0.595, 0.084, 0.094),
                (0.630, 0.044, 0.050),
            )
        ]
        loft(f"{role}Helmet", head_rings, exterior, mats["leather"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)
        box(f"{role}Goggles", (sx, py + 0.128, seat_z + 0.562), (0.105, 0.024, 0.036),
            exterior, mats["cockpit_dark"])


def build_fuselage_and_cockpit(exterior, mats):
    """Douglas C-47A monocoque fuselage with real flight-deck opening, stepped
    V-pane windshield, recessed cabin windows, port double cargo door & astrodome.
    """
    base_s = {0.02 + i * (FUSELAGE_END_S - 0.02) / 84 for i in range(85)}
    extra_s = {
        0.004, 0.015, 0.04, 0.09, 0.16, 0.30, 0.50, 0.90, 1.20, 1.40, 1.42, 1.62, 1.82, 2.24, 2.54, 2.82, 2.98,
        3.50, 3.88, 4.10, 4.32, 5.00, 6.00, 11.30, 12.80, 15.46, 17.50, 18.80, FUSELAGE_END_S,
    }
    st_list = sorted(base_s | extra_s)
    rings = [section_ring(_y(s)) for s in st_list]
    fuse = loft("Fuselage", rings, exterior, mats["airframe"],
                cap_start=True, cap_end=True, split_angle_deg=34.0)

    # Real fuselage cutout strictly inside the stepped V-pane windshield & side window perimeter
    # (1.42 <= s_c <= 2.98, c.z >= 0.92), plus the dorsal astrodome hatch strictly inside
    # AstrodomeSill (plugged cleanly by ExteriorHideCap_navigator_astrodome in external views!).
    astro_y = _y(ASTRODOME_S)
    bm = bmesh.new()
    bm.from_mesh(fuse.data)
    bm.faces.ensure_lookup_table()
    to_delete = [
        f for f in bm.faces
        if (
            1.42 <= (SPINNER_TIP_Y - f.calc_center_median().y) <= 2.98
            and f.calc_center_median().z >= 0.92
        ) or (
            f.calc_center_median().z >= 1.50
            and ((f.calc_center_median().x / 0.222) ** 2 + ((f.calc_center_median().y - astro_y) / 0.242) ** 2) < 1.0
        )
    ]
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")

    # Guarantee every fuselage face normal points strictly OUTWARD
    bm.normal_update()
    y_nose_cap = _y(0.004)
    y_tail_cap = _y(FUSELAGE_END_S)
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(f.normal.y) > 0.90 and c.y >= y_nose_cap - 0.01:
            if f.normal.y < 0.0:
                f.normal_flip()
            continue
        if abs(f.normal.y) > 0.90 and c.y <= y_tail_cap + 0.01:
            if f.normal.y > 0.0:
                f.normal_flip()
            continue
        s_c = max(0.004, min(FUSELAGE_END_S, SPINNER_TIP_Y - c.y))
        _, z_top, z_bot, _ = fuselage_station_at(_y(s_c))
        radial = Vector((c.x, 0.0, c.z - 0.5 * (z_top + z_bot)))
        if radial.length > 1e-4 and f.normal.dot(radial) < 0.0:
            f.normal_flip()
    bm.normal_update()

    # Extract closed flight-deck cutout boundary loop BEFORE freeing bm
    bm.edges.ensure_lookup_table()
    cutout_edges = [
        e for e in bm.edges
        if len(e.link_faces) == 1
        and 3.80 <= 0.5 * (e.verts[0].co.y + e.verts[1].co.y) <= 5.65
        and 0.5 * (e.verts[0].co.z + e.verts[1].co.z) >= 0.85
    ]
    cutout_adj: dict[int, list] = {}
    for e in cutout_edges:
        v0, v1 = e.verts[0], e.verts[1]
        cutout_adj.setdefault(v0.index, []).append(v1)
        cutout_adj.setdefault(v1.index, []).append(v0)
    if len(cutout_edges) < 16 or any(len(nbrs) != 2 for nbrs in cutout_adj.values()):
        raise RuntimeError(f"Expected single closed C-47 cutout boundary loop, got {len(cutout_edges)} edges")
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
        raise RuntimeError("C-47 flight-deck cutout boundary loop disconnected")

    bm.to_mesh(fuse.data)
    bm.free()
    set_part_tag(fuse, 0)

    # Watertight forward/aft cabin bulkheads strictly outside hero intrusion_box
    _, top_n, bot_n, _ = fuselage_station_at(_y(1.40))
    nose_seal = inset_bulkhead("NoseSealBulkhead", 1.40, bot_n + 0.01, min(1.015, top_n - 0.005), 0.002, exterior, mats["airframe"])
    if nose_seal is not None:
        set_part_tag(nose_seal, 0)
    _, top_a, bot_a, _ = fuselage_station_at(_y(3.00))
    aft_seal = inset_bulkhead("AftCabinSealBulkhead", 3.00, bot_a + 0.01, top_a - 0.005, 0.002, exterior, mats["airframe"])
    if aft_seal is not None:
        set_part_tag(aft_seal, 0)

    # Sealed ANA 611 Interior Green flight deck & seated crew inside cutout
    build_flight_deck_interior(exterior, mats)

    # --- Iconic Stepped Flat-Faceted Douglas C-47A V-Pane Windshield & Side Windows ---
    def _solve_coplanar_y(p0, p1, p2, x_val: float, z_val: float) -> tuple[float, float, float]:
        n = (Vector(p1) - Vector(p0)).cross(Vector(p2) - Vector(p0))
        d_rhs = Vector(p0).dot(n)
        y_val = (d_rhs - n.x * x_val - n.z * z_val) / max(1e-6, abs(n.y)) * (1.0 if n.y >= 0.0 else -1.0)
        if abs(n.y) > 1e-6:
            y_val = (d_rhs - n.x * x_val - n.z * z_val) / n.y
        return (x_val, y_val, z_val)

    p_cf = (0.000, 5.560, 1.050)
    p_ct = (0.000, 5.200, 1.455)
    p_af_r = (0.610, 5.360, 1.005)
    p_at_r = _solve_coplanar_y(p_cf, p_ct, p_af_r, 0.530, 1.410)
    p_qf_r = (0.760, 4.960, 0.955)
    p_qt_r = _solve_coplanar_y(p_af_r, p_at_r, p_qf_r, 0.610, 1.385)
    p_mf_r = (0.840, 4.460, 0.955)
    p_mt_r = (0.625, 4.460, 1.390)
    p_rf_r = (0.900, 4.040, 0.955)
    p_rt_r = (0.645, 4.040, 1.395)

    def _mir(p):
        return (-p[0], p[1], p[2])

    p_af_l, p_at_l = _mir(p_af_r), _mir(p_at_r)
    p_qf_l, p_qt_l = _mir(p_qf_r), _mir(p_qt_r)
    p_mf_l, p_mt_l = _mir(p_mf_r), _mir(p_mt_r)
    p_rf_l, p_rt_l = _mir(p_rf_r), _mir(p_rt_r)

    glass_verts: list[tuple[float, float, float]] = []
    glass_faces: list[tuple[int, ...]] = []

    def _add_gquad(p0, p1, p2, p3):
        base = len(glass_verts)
        glass_verts.extend([p0, p1, p2, p3])
        glass_faces.append((base, base + 1, base + 2, base + 3))

    # Port & starboard planar V-panes + clear-vision corner panes + 2-bay sliding side windows
    _add_gquad(p_af_l, p_cf, p_ct, p_at_l)
    _add_gquad(p_cf, p_af_r, p_at_r, p_ct)
    _add_gquad(p_qf_l, p_af_l, p_at_l, p_qt_l)
    _add_gquad(p_af_r, p_qf_r, p_qt_r, p_at_r)
    _add_gquad(p_mf_l, p_qf_l, p_qt_l, p_mt_l)
    _add_gquad(p_qf_r, p_mf_r, p_mt_r, p_qt_r)
    _add_gquad(p_rf_l, p_mf_l, p_mt_l, p_rt_l)
    _add_gquad(p_mf_r, p_rf_r, p_rt_r, p_mt_r)

    glass_obj = mesh_object("WindscreenGlass", glass_verts, glass_faces, exterior, mats["glass"],
                            smooth=True, split_angle_deg=42.0)
    bm_g = bmesh.new()
    bm_g.from_mesh(glass_obj.data)
    bmesh.ops.remove_doubles(bm_g, verts=bm_g.verts, dist=0.001)
    bmesh.ops.recalc_face_normals(bm_g, faces=bm_g.faces)
    bm_g.to_mesh(glass_obj.data)
    bm_g.free()

    # Solid painted flight-deck roof cap spanning cleanly from header bow to aft station
    c_mid_1 = (0.000, 4.880, 1.500)
    c_mid_2 = (0.000, 4.460, 1.545)
    c_mid_3 = (0.000, 4.040, 1.582)
    roof_rows = [
        [p_qt_l, p_at_l, p_ct, p_at_r, p_qt_r],
        [p_qt_l, (-0.310, 4.870, 1.465), c_mid_1, (0.310, 4.870, 1.465), p_qt_r],
        [p_mt_l, (-0.330, 4.460, 1.505), c_mid_2, (0.330, 4.460, 1.505), p_mt_r],
        [p_rt_l, (-0.340, 4.040, 1.530), c_mid_3, (0.340, 4.040, 1.530), p_rt_r],
    ]
    roof_verts: list[tuple[float, float, float]] = []
    roof_faces: list[tuple[int, ...]] = []
    for i in range(len(roof_rows) - 1):
        r0, r1 = roof_rows[i], roof_rows[i + 1]
        for j in range(len(r0) - 1):
            base = len(roof_verts)
            roof_verts.extend([r0[j + 1], r0[j], r1[j], r1[j + 1]])
            roof_faces.append((base, base + 1, base + 2, base + 3))
    roof_obj = mesh_object("CockpitRoofCap", roof_verts, roof_faces, exterior, mats["airframe"],
                           smooth=True, split_angle_deg=36.0)
    bm_r = bmesh.new()
    bm_r.from_mesh(roof_obj.data)
    bmesh.ops.remove_doubles(bm_r, verts=bm_r.verts, dist=0.001)
    bmesh.ops.recalc_face_normals(bm_r, faces=bm_r.faces)
    bm_r.to_mesh(roof_obj.data)
    bm_r.free()
    set_part_tag(roof_obj, 0)

    # Watertight zippered CanopySillDeck closing every Fuselage cutout edge to the cockpit greenhouse
    sill_tuck = 0.004
    glass_loop = (
        [(p[0], p[1], p[2] + sill_tuck) for p in (p_rf_l, p_mf_l, p_qf_l, p_af_l, p_cf, p_af_r, p_qf_r, p_mf_r, p_rf_r)]
        + [(p[0], p[1] + sill_tuck, p[2]) for p in (p_rt_r, (0.340, 4.040, 1.530), c_mid_3, (-0.340, 4.040, 1.530), p_rt_l)]
    )
    g_vecs = [Vector(p) for p in glass_loop]
    ng = len(g_vecs)
    g_cum = [0.0]
    for gi in range(ng):
        g_cum.append(g_cum[-1] + (g_vecs[(gi + 1) % ng] - g_vecs[gi]).length)
    g_len = g_cum[-1]

    def _proj_glass(pt_t):
        pv = Vector(pt_t)
        bd2, bu = float("inf"), 0.0
        for gi in range(ng):
            a, b = g_vecs[gi], g_vecs[(gi + 1) % ng]
            ab = b - a
            ab2 = ab.length_squared
            t = 0.0 if ab2 < 1e-12 else max(0.0, min(1.0, (pv - a).dot(ab) / ab2))
            q = a + ab * t
            d2 = (pv - q).length_squared
            if d2 < bd2:
                bd2, bu = d2, g_cum[gi] + t * (g_cum[gi + 1] - g_cum[gi])
        return bu % g_len

    proj = [_proj_glass(p) for p in fuse_cutout_loop]
    def _cdelta(u0: float, u1: float) -> float:
        d = (u1 - u0) % g_len
        return d - g_len if d > 0.5 * g_len else d

    if sum(_cdelta(proj[i], proj[(i + 1) % len(proj)]) for i in range(len(proj))) < 0.0:
        fuse_cutout_loop.reverse()
        proj.reverse()

    nf = len(fuse_cutout_loop)
    u_unwrap = [proj[0]]
    for i in range(1, nf):
        du = (proj[i] - u_unwrap[-1]) % g_len
        if du > 0.5 * g_len:
            du = 0.0
        u_unwrap.append(u_unwrap[-1] + du)
    for i in range(nf):
        if u_unwrap[i] > u_unwrap[0] + g_len:
            u_unwrap[i] = u_unwrap[0] + g_len

    def _eval_glass_u(u_val: float):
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
    bmesh.ops.recalc_face_normals(bm_sd, faces=bm_sd.faces)
    bm_sd.to_mesh(sill_deck.data)
    bm_sd.free()
    set_part_tag(sill_deck, 0)

    # Straight structural Douglas windshield sill, V-center mullion, corner posts & side frames
    clean_tube("WindscreenBow_sill", [p_rf_l, p_mf_l, p_qf_l, p_af_l, p_cf, p_af_r, p_qf_r, p_mf_r, p_rf_r],
               0.018, exterior, mats["frame"], sides=6)
    clean_tube("WindscreenBow_header", [p_rt_l, p_mt_l, p_qt_l, p_at_l, p_ct, p_at_r, p_qt_r, p_mt_r, p_rt_r],
               0.018, exterior, mats["frame"], sides=6)
    clean_tube("WindscreenPost_center", [p_cf, p_ct], 0.020, exterior, mats["frame"], sides=6)
    for lbl, pa, pb, r_p in (
        ("L_a", p_af_l, p_at_l, 0.018), ("R_a", p_af_r, p_at_r, 0.018),
        ("L_q", p_qf_l, p_qt_l, 0.016), ("R_q", p_qf_r, p_qt_r, 0.016),
        ("L_m", p_mf_l, p_mt_l, 0.014), ("R_m", p_mf_r, p_mt_r, 0.014),
        ("L_r", p_rf_l, p_rt_l, 0.018), ("R_r", p_rf_r, p_rt_r, 0.018),
    ):
        clean_tube(f"WindscreenPost_{lbl}", [pa, pb], r_p, exterior, mats["frame"], sides=6)

    # Dual windshield wiper arms parked cleanly low along the LOWER V-coaming sill (matching real C-47)
    for sign in (-1.0, 1.0):
        p_pivot = (sign * 0.22, 5.505, 1.055)
        p_blade = (sign * 0.48, 5.420, 1.045)
        cylinder_between(f"WiperArm_{sign:+.0f}", p_pivot, p_blade, 0.0055,
                         exterior, mats["dark"], vertices=6)

    # --- 7 Recessed Translucent Cabin Windows per Flank (Cleanly clear of 3X & Star!) ---
    # Centered at Z = +0.58 (Z in [0.43..0.73]), s = 4.45..10.45 (Y in [+2.55..-3.45]):
    #   - Clear of 3X (Y = 2.85..4.05, Z = -0.14..+0.38)
    #   - Clear above Star-and-Bar (Y = -4.25..-2.75, Z = -0.59..+0.29)
    #   - Clear forward of Port Cargo Door (s = 11.30..12.80)
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        for idx, st_w in enumerate((4.45, 5.45, 6.45, 7.45, 8.45, 9.45, 10.45)):
            def _win_pt(u, v, st_w=st_w, sign=sign, off=0.010):
                s_p = st_w - 0.165 + 0.330 * u
                z_p = 0.435 + 0.290 * v
                y_p = _y(s_p)
                return (fuselage_side_x(y_p, z_p, sign, offset=off), y_p, z_p)

            curved_patch(f"CabinWinBack{side}{idx}", lambda u, v, f=_win_pt: f(u, v, off=0.003),
                         exterior, mats, pane="cockpit_dark", div=2, frame_r=0.0)
            curved_patch(f"CabinWinGlass{side}{idx}", lambda u, v, f=_win_pt: f(u, v, off=0.010),
                         exterior, mats, pane="window", div=2, frame_r=0.011)

    # --- Port Double Paratroop/Cargo Door Seam, Hinges & Grab Handle (s = 11.30..12.80) ---
    s_d0, s_d1 = CARGO_DOOR_S
    s_dm = 0.5 * (s_d0 + s_d1)
    z_d0, z_d1 = -0.78, 0.86
    # Outer door frame beading conforming to port fuselage skin
    door_top = [(fuselage_side_x(_y(s), z_d1, -1.0, 0.008), _y(s), z_d1) for s in (s_d0, s_dm, s_d1)]
    door_bot = [(fuselage_side_x(_y(s), z_d0, -1.0, 0.008), _y(s), z_d0) for s in (s_d0, s_dm, s_d1)]
    door_fwd = [(fuselage_side_x(_y(s_d0), z, -1.0, 0.008), _y(s_d0), z) for z in (-0.78, -0.25, 0.30, 0.86)]
    door_aft = [(fuselage_side_x(_y(s_d1), z, -1.0, 0.008), _y(s_d1), z) for z in (-0.78, -0.25, 0.30, 0.86)]
    door_mid = [(fuselage_side_x(_y(s_dm), z, -1.0, 0.009), _y(s_dm), z) for z in (-0.78, -0.25, 0.30, 0.86)]
    for lbl, pts in (("Top", door_top), ("Bot", door_bot), ("Fwd", door_fwd), ("Aft", door_aft), ("Split", door_mid)):
        clean_tube(f"CargoDoorSeam{lbl}", pts, 0.009, exterior, mats["frame"], sides=5)
    # Exterior hinges on fore and aft door jambs
    for s_h, tag_h in ((s_d0, "Fwd"), (s_d1, "Aft")):
        for zh in (-0.52, 0.05, 0.62):
            xh = fuselage_side_x(_y(s_h), zh, -1.0, 0.016)
            box(f"CargoDoorHinge{tag_h}_{zh:+.2f}", (xh, _y(s_h), zh),
                (0.022, 0.075, 0.036), exterior, mats["metal_strut"])
    # Recessed paratroop door handle & latch plate near center split
    x_hdl = fuselage_side_x(_y(s_dm - 0.14), 0.02, -1.0, 0.012)
    box("CargoDoorHandleRecess", (x_hdl, _y(s_dm - 0.14), 0.02),
        (0.014, 0.11, 0.14), exterior, mats["cockpit_dark"])
    cylinder_between("CargoDoorHandleBar",
                     (x_hdl - 0.014, _y(s_dm - 0.18), 0.02),
                     (x_hdl - 0.014, _y(s_dm - 0.10), 0.02),
                     0.010, exterior, mats["metal_hub"], vertices=6)

    # --- Navigator's Dorsal Blown Perspex Astrodome (s = 4.10, Spec 0108 ExteriorHideCap) ---
    ay = _y(ASTRODOME_S)
    _, a_top, _, _ = fuselage_station_at(ay)
    astro_cap = empty("ExteriorHideCap_navigator_astrodome", (0.0, 0.0, 0.0), exterior)
    astro_rings = [
        [(0.23 * w * math.cos(a), ay + 0.25 * w * math.sin(a), a_top - 0.02 + h * 0.17)
         for a in (i * math.tau / 20 for i in range(20))]
        for h, w in ((0.0, 1.0), (0.35, 0.96), (0.72, 0.78), (1.0, 0.22))
    ]
    astro_dome = loft("Astrodome", astro_rings, exterior, mats["glass"],
                      cap_start=False, cap_end=True, split_angle_deg=52.0)
    astro_sill = clean_tube("AstrodomeSill", astro_rings[0] + astro_rings[0][:1], 0.016, exterior, mats["frame"], sides=6)
    well_rings = [
        [(0.228 * math.cos(a), ay + 0.248 * math.sin(a), z_w)
         for a in (i * math.tau / 20 for i in range(20))]
        for z_w in (a_top - 0.032, a_top + 0.002)
    ]
    astro_well = loft("AstrodomeWell", well_rings, exterior, mats["cockpit_dark"],
                      cap_start=True, cap_end=True, split_angle_deg=45.0)
    for part in (astro_dome, astro_sill, astro_well):
        parent_keep(part, astro_cap)


# ---------------------------------------------------------------------------
# Wings, Deep Root Fillet, Tailplane, Fin & Cleanly Separated Control Surfaces
# ---------------------------------------------------------------------------


def wing_planform(t: float):
    x = SPAN_HALF * t
    le_y, te_y = WING.edges(x)
    a = abs(t)
    if a > 0.985:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.015)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    ax = abs(x)
    if ax <= WING_BREAK_X:
        z = WING_ROOT_Z
    else:
        z = WING_ROOT_Z + math.tan(WING_DIHEDRAL) * (ax - WING_BREAK_X)
    return x, max(le_y - te_y, 0.004), le_y, z


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, abs(t))


def wing_point(t: float, chord_fraction: float, upper: bool):
    x, chord, le_y, z_center = wing_planform(t)
    yc, yt, _ = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.2) * (abs(t) ** 1.4)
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


def tail_edges(x: float):
    le_y, te_y = TAIL.edges(x)
    a = abs(x) / TAIL_SPAN_HALF
    if a > 0.97:
        mid = 0.5 * (le_y + te_y)
        f = max(0.0, (1.0 - a) / 0.03)
        le_y = mid + (le_y - mid) * f
        te_y = mid + (te_y - mid) * f
    return le_y, te_y


def tail_point(x: float, f: float, upper: bool):
    le_y, te_y = tail_edges(x)
    chord = max(le_y - te_y, 0.004)
    yc, yt, _ = naca_offset(0.0, 0.4, TAIL_THICKNESS, f)
    return (x, le_y - f * chord, TAIL_Z + (yc + (yt if upper else -yt)) * chord)


def tail_panel_loft(name: str, xs: list[float], c0: float, c1: float, exterior, mat, n_chord: int = 11):
    fs = [c0 + (c1 - c0) * (1.0 - math.cos(math.pi * i / n_chord)) / 2.0 for i in range(n_chord + 1)]
    loop = [(f, True) for f in fs]
    if c1 >= 0.999:
        loop[-1] = (1.0 - 1e-5, True)
    loop += [(f, False) for f in reversed(fs) if 0.0 < f < 1.0]
    rings = [[tail_point(x, f, top) for f, top in loop] for x in xs]
    return loft(name, rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=34.0)


def build_wing_root_fairing(exterior, mat):
    """Deep sculpted Douglas C-47 wing-root fillet bridging fuselage belly and wing."""
    xs = [-4.60, -3.60, -2.50, -1.50, -1.14, -1.12, -0.70, 0.0, 0.70, 1.12, 1.14, 1.50, 2.50, 3.60, 4.60]
    rings = []
    for x in xs:
        ax = abs(x)
        le_y, te_y = WING.edges(ax)
        # Keep iconic DC-3 teardrop fairing inboard of |x| <= 1.12; outboard of |x| >= 1.13
        # stop strictly ahead of the 0.755c flap hinge so the fairing never protrudes through FlapL/R.
        if ax <= 1.125:
            te_ext = te_y - 0.65 * max(0.0, 1.0 - ax / 2.2) ** 1.4
        else:
            te_ext = le_y - 0.73 * (le_y - te_y)
        chord = max(le_y - te_ext, 0.2)
        zc = wing_planform(x / SPAN_HALF)[3]
        depth = 0.77 * max(0.0, 1.0 - ax / 4.85) ** 0.55
        ring = []
        for i in range(10):
            c = i / 9.0
            top_bulge = 0.22 * math.sin(math.pi * c) * max(0.0, 1.0 - ax / 2.4)
            ring.append((x, le_y - c * chord, zc + 0.05 + top_bulge))
        for i in range(10):
            c = 1.0 - i / 9.0
            ring.append((x, le_y - c * chord, zc - depth * math.sin(math.pi * c) - 0.03))
        rings.append(ring)
    obj = loft("WingRootFairing", rings, exterior, mat, cap_start=True, cap_end=True,
               split_angle_deg=42.0)
    set_part_tag(obj, 6)


def build_surfaces(exterior, mats):
    mat = mats["airframe"]
    t_break = WING_BREAK_X / SPAN_HALF

    build_wing_root_fairing(exterior, mat)

    for sign, side in ((-1.0, "L"), (1.0, "R")):
        # Split wing cleanly into Centre, Inner (flap cut), Outer (aileron cut), Tip
        # Physical 6 mm hinge gap -> zero Z-fighting!
        wing_specs = (
            ("WingCentre", 0.0, 0.08, 1.0, None),
            ("WingInner", 0.08, 0.54, 0.755, "Flap"),
            ("WingOuter", 0.54, 0.95, 0.755, "Aileron"),
            ("WingTip", 0.95, 1.00, 1.0, None),
        )
        for label, t0, t1, split, moving in wing_specs:
            n_st = 16 if (t1 - t0) > 0.30 else 9
            raw_ts = [t0 + (t1 - t0) * i / (n_st - 1) for i in range(n_st)]
            if t0 < t_break < t1:
                raw_ts = sorted(set(raw_ts + [t_break]))
            ts = [sign * t for t in raw_ts]
            fixed = wing_panel_loft(label + side, ts, 0.0, split, exterior, mat, n_chord=16)
            set_part_tag(fixed, 1)

            if moving:
                t_mid = sign * 0.5 * (t0 + t1)
                hinge_hi = wing_point(t_mid, split, True)
                hinge_lo = wing_point(t_mid, split, False)
                hinge_mid = (hinge_hi[0], hinge_hi[1], 0.5 * (hinge_hi[2] + hinge_lo[2]))
                node = empty(moving + side, hinge_mid, exterior)
                ctrl = wing_panel_loft(f"{moving}Surface{side}", ts, split + 0.005, 1.0,
                                       exterior, mat, n_chord=10)
                set_part_tag(ctrl, 5)
                parent_keep(ctrl, node)

        # Small aerodynamic under-wing aileron & flap hinge brackets
        for t_h in (0.16, 0.32, 0.48, 0.62, 0.76, 0.90):
            p_lo = wing_point(sign * t_h, 0.75, False)
            box(f"WingHingeBracket{side}_{t_h:.2f}", (p_lo[0], p_lo[1], p_lo[2] - 0.024),
                (0.032, 0.18, 0.044), exterior, mats["metal_strut"])

        # Wing leading-edge recessed landing lights (iconic DC-3/C-47 feature outboard of nacelles!)
        t_ll = sign * (5.25 / SPAN_HALF)
        p_hi = wing_point(t_ll, 0.018, True)
        p_lo = wing_point(t_ll, 0.018, False)
        zc_ll = 0.5 * (p_hi[2] + p_lo[2])
        cylinder(f"LandingLightBack{side}", (p_hi[0], p_hi[1] - 0.04, zc_ll), 0.105, 0.06,
                 exterior, mats["chrome"], axis=(0, 1, 0), vertices=14)
        cylinder(f"LandingLightLens{side}", (p_hi[0], p_hi[1] + 0.002, zc_ll), 0.112, 0.024,
                 exterior, mats["glass_clear"], axis=(0, 1, 0), vertices=14)

        # Horizontal Tailplane & cleanly separated Elevator (physical 6 mm hinge gap!)
        xs_tail = [sign * x for x in span_stations(TAIL_SPAN_HALF, 14, 0.10)]
        tp = tail_panel_loft("Tailplane" + side, xs_tail, 0.0, 0.695, exterior, mat, n_chord=11)
        set_part_tag(tp, 3)

        x_mid = sign * 0.52 * TAIL_SPAN_HALF
        el_hinge = tail_point(x_mid, 0.70, True)
        el_node = empty("Elevator" + side, (el_hinge[0], el_hinge[1], TAIL_Z), exterior)
        xs_el = [sign * x for x in span_stations(0.96 * TAIL_SPAN_HALF, 10, 0.24)]
        el = tail_panel_loft(f"ElevatorSurface{side}", xs_el, 0.703, 1.0, exterior, mat, n_chord=7)
        set_part_tag(el, 5)
        parent_keep(el, el_node)

    build_fin(exterior, mats)


def build_fin(exterior, mats):
    """Large rounded Douglas C-47 vertical fin & cleanly separated rudder sharing one smooth C1 arch."""
    mat = mats["airframe"]
    hinge_y = _y(RUDDER_HINGE_S)  # -11.500 m
    root_z = 0.25
    outline = BP.fin_outline(y_min=_y(19.8), y_max=_y(FIN_LE_S - 0.1),
                             z_min=root_z, radius=2)
    if not outline:
        raise SystemExit("c47 fin outline empty")
    zs = [z for z, _, _ in outline]

    def at(z):
        # Shift profiles.json fin outline -0.115 m aft to match leveled NASA EG-0016-01
        # (fin LE -8.81..-9.75, rudder TE -12.22..-12.05, crown top -10.50..-12.00).
        shift_y = -0.115
        if z <= zs[0]:
            return outline[0][1] + shift_y, outline[0][2] + shift_y
        if z >= zs[-1]:
            return outline[-1][1] + shift_y, outline[-1][2] + shift_y
        i = max(0, min(len(zs) - 2, next((k for k, v in enumerate(zs) if v >= z), 1) - 1))
        f = (z - zs[i]) / max(zs[i + 1] - zs[i], 1e-6)
        le_raw = outline[i][1] + (outline[i + 1][1] - outline[i][1]) * f + shift_y
        te_raw = outline[i][2] + (outline[i + 1][2] - outline[i][2]) * f + shift_y
        return le_raw, te_raw

    top_z = zs[-1]
    # Find exact height where the NASA crown outline crosses the rudder hinge (hinge_y = -11.500).
    # Above z_hinge_top, the arch lies purely forward of the hinge on the fixed Fin; at and below
    # z_hinge_top, Fin ends at hinge_y + 0.003 and RudderSurface begins at hinge_y - 0.003 (6 mm
    # hinge gap, zero daylight slot, zero tip step).
    z_hinge_top = top_z - 0.095
    for idx in range(len(outline) - 1, 0, -1):
        z1, _, te1 = outline[idx]
        z0, _, te0 = outline[idx - 1]
        if te0 <= hinge_y <= te1 or te1 <= hinge_y <= te0:
            frac = (hinge_y - te0) / max(abs(te1 - te0), 1e-6) * (1.0 if te1 >= te0 else -1.0)
            z_hinge_top = z0 + (z1 - z0) * max(0.0, min(1.0, frac))
            break

    f_te_hinge = hinge_y + 0.003
    r_le_hinge = hinge_y - 0.003

    # Dense stations across lower fin, smooth crown arch across z_hinge_top, and rounded peak
    fin_zs = sorted(set(
        [root_z + (z_hinge_top - root_z) * math.sin(0.5 * math.pi * i / 14.0) for i in range(15)]
        + [z_hinge_top + (top_z - z_hinge_top) * k / 6.0 for k in range(1, 7)]
    ))
    fin_rings = []
    for z in fin_zs:
        le_y, te_y = at(z)
        if z < 1.56:
            # Blend smoothly into fuselage dorsal fillet below outline start
            t_lo = max(0.0, (1.56 - z) / (1.56 - root_z))
            le_y = le_y + (_y(FIN_LE_S) - le_y) * t_lo
            te_y = min(te_y, _y(19.29))
        # Above z_hinge_top the crown curves forward ahead of the hinge; at/below it ends at f_te_hinge
        f_te = max(f_te_hinge, te_y) if z > z_hinge_top + 1e-4 else f_te_hinge
        if z >= top_z - 1e-4:
            mid_y = 0.5 * (le_y + f_te)
            le_y, f_te = mid_y + 0.08, mid_y - 0.08
        f_chord = max(0.06, le_y - f_te)
        full_chord = max(f_chord, le_y - min(te_y, f_te))
        # Taper thickness smoothly over the rounded fin crown (z > z_hinge_top - 0.12)
        crown_f = max(0.0, min(1.0, (top_z - z) / 0.14))
        thickness = 0.115 * (0.28 + 0.72 * math.sqrt(crown_f))
        xs = [0.5 * (1.0 - math.cos(math.pi * i / 12.0)) for i in range(13)]
        ring = []
        for xc in xs:
            y_p = le_y - xc * f_chord
            xc_full = min(0.95, (le_y - y_p) / max(full_chord, 0.1))
            hw = naca_offset(0.0, 0.4, thickness, xc_full)[1] * full_chord
            ring.append((hw, y_p, z))
        for xc in reversed(xs[1:]):
            y_p = le_y - xc * f_chord
            xc_full = min(0.95, (le_y - y_p) / max(full_chord, 0.1))
            hw = naca_offset(0.0, 0.4, thickness, xc_full)[1] * full_chord
            ring.append((-hw, y_p, z))
        fin_rings.append(ring)

    fin_obj = loft("Fin", fin_rings, exterior, mat, cap_start=True, cap_end=True,
                   split_angle_deg=34.0)
    set_part_tag(fin_obj, 4)

    # Cleanly separated Rudder (6 mm physical hinge gap -> zero daylight slot, zero Z-fighting!)
    # Shares the exact smooth convex NASA arch up to z_hinge_top so Fin & Rudder meet seamlessly.
    hinge_z = 0.5 * (root_z + z_hinge_top)
    rudder_node = empty("Rudder", (0.0, hinge_y, hinge_z), exterior)
    rud_zs = sorted(set(
        [root_z + (z_hinge_top - root_z) * math.sin(0.5 * math.pi * i / 14.0) for i in range(14)]
        + [z_hinge_top - 0.14, z_hinge_top - 0.09, z_hinge_top - 0.05, z_hinge_top - 0.025,
           z_hinge_top - 0.010, z_hinge_top - 0.002]
    ))
    rudder_rings = []
    for z in rud_zs:
        le_y, te_y = at(z)
        if z < 1.56:
            # Follow true NASA aft-leaning lower rudder TE down to tailplane/tailcone
            t_lo = max(0.0, (1.56 - z) / (1.56 - root_z))
            te_y = min(te_y, _y(19.25 + 0.14 * t_lo))
        r_le = r_le_hinge
        r_te = min(te_y, r_le - 0.015)
        r_chord = max(0.015, r_le - r_te)
        full_chord = max(0.25, le_y - r_te)
        hf = min(0.85, max(0.10, (le_y - r_le) / full_chord))
        crown_f = max(0.0, min(1.0, (top_z - z) / 0.14))
        t_r = 0.115 * (0.28 + 0.72 * math.sqrt(crown_f))
        hw_max = min(r_chord * 0.45, naca_offset(0.0, 0.4, t_r, hf)[1] * full_chord)
        hw_max = max(0.006, hw_max)
        rudder_rings.append([
            (hw_max * math.sin(t), r_le - r_chord * (1.0 - math.cos(t)) * 0.5, z)
            for t in (math.tau * k / 18 for k in range(18))
        ])
    rudder_mesh = loft("RudderSurface", rudder_rings, exterior, mat,
                       cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(rudder_mesh, 5)
    parent_keep(rudder_mesh, rudder_node)

    for z_h in (1.05, 2.15, 3.15):
        box(f"FinHinge_{z_h:.1f}", (0.0, hinge_y, z_h), (0.12, 0.055, 0.026),
            exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# Twin 14-Cylinder Pratt & Whitney R-1830-92 Twin Wasps & Hamilton Standard Props
# ---------------------------------------------------------------------------


def nacelle_centre_z(st: float) -> float:
    # Stay level through the engine cowl and main wheel bay (s=3.00..5.25), then rise
    # gently into the aft under-wing teardrop fairing (s=5.25..6.85) matching NASA EG-0016-01.
    if st <= NACELLE_FRONT_S + 2.25:
        return NACELLE_Z
    f = min(1.0, max(0.0, (st - (NACELLE_FRONT_S + 2.25)) / (NACELLE_REAR_S - (NACELLE_FRONT_S + 2.25))))
    f = f * f * (3.0 - 2.0 * f)
    return NACELLE_Z + 0.36 * f


def build_engines(exterior, mats):
    """Twin 14-cylinder Pratt & Whitney R-1830-92 Twin Wasp radial engines:
    - Smooth circular NACA radial cowlings with rolled brushed-aluminum intake lips
    - Double-row staggered 14-cylinder finned radials (7 front + 7 rear), rocker heads,
      chrome pushrod tubes, cast reduction-gear domes, ignition rings & magnetos
    - Tangential flared cooling cowl-flap rings (12 louver petals per cowl)
    - Dorsal carburetor air intake scoops & ventral oil-cooler radiator ducts + exit flaps
    - Heavy heat-tinted stainless collector exhaust stacks on lower-outboard nacelle flanks
    - Open recessed Zinc Chromate main wheel wells on lower nacelle bellies
    - Twin 3-blade Hamilton Standard Hydromatic propellers with brushed dome hubs,
      machined root cuffs, twisted airfoil blades & crisp 4-inch USAAF yellow tips
    """
    for sign, suffix in ((-1.0, "L"), (1.0, "R")):
        x = sign * NACELLE_X
        front = NACELLE_FRONT_S
        r_cowl = NACELLE_RADIUS  # 0.74 m

        # 1. Circular NACA Radial Cowling & Aft Wing Nacelle Fairing
        # Dense stations across engine cowl (s=3.00..4.25), semi-retracted wheel bay
        # (s=4.25..5.65), and aft under-wing fairing (s=5.65..6.85).
        nac_profile = [
            (front + 0.02, r_cowl * 0.90),
            (front + 0.14, r_cowl * 0.98),
            (front + 0.36, r_cowl),
            (front + 0.95, r_cowl),
            (front + 1.24, r_cowl - 0.012),
            (front + 1.55, r_cowl - 0.015),
            (front + 1.90, r_cowl - 0.020),
            (front + 2.25, r_cowl - 0.030),
            (front + 2.55, r_cowl - 0.065),
            (front + 2.85, r_cowl - 0.135),
            (front + 3.15, r_cowl - 0.240),
            (front + 3.45, r_cowl - 0.380),
            (NACELLE_REAR_S, 0.12),
        ]
        nac_rings = [
            ellipse_y(x, _y(st), nacelle_centre_z(st), r, r * 0.95, n=36)
            for st, r in nac_profile
        ]
        nac = loft(f"Nacelle{suffix}", nac_rings, exterior, mats["airframe"],
                   cap_start=False, cap_end=True, split_angle_deg=36.0)
        set_part_tag(nac, 2)

        # Rolled brushed-aluminum NACA cowling intake lip + deep dark baffle backing plate
        lip_rings = [
            ellipse_y(x, _y(front + 0.03), NACELLE_Z, r_cowl * 0.905, r_cowl * 0.87, 32),
            ellipse_y(x, _y(front - 0.02), NACELLE_Z, r_cowl * 0.85, r_cowl * 0.82, 32),
            ellipse_y(x, _y(front + 0.04), NACELLE_Z, r_cowl * 0.74, r_cowl * 0.72, 32),
            ellipse_y(x, _y(front + 0.22), NACELLE_Z, r_cowl * 0.69, r_cowl * 0.67, 32),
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
        cylinder(f"CowlBaffle{suffix}", (x, _y(front + 0.56), NACELLE_Z), r_cowl * 0.68, 0.05,
                 exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=24)

        # Tangential flared cooling cowl-flap louver ring (12 petals around cowl trailing edge)
        z_cf = nacelle_centre_z(front + 1.12)
        y_cf0 = _y(front + 1.00)
        y_cf1 = _y(front + 1.24)
        for cf_i in range(12):
            ang = math.tau * cf_i / 12.0 + math.pi / 12.0
            # Leave clean clearance for top carburetor scoop and bottom oil cooler duct
            if abs(math.sin(ang) - 1.0) < 0.08 or abs(math.sin(ang) + 1.0) < 0.08:
                continue
            d_ang = math.tau / 12.0 * 0.42
            r_f0 = r_cowl - 0.006
            r_f1 = r_cowl + 0.018  # subtle realistic cooling cowl-flap flare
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

        # Dorsal carburetor air intake scoop (iconic C-47 top-of-cowling teardrop scoop!)
        carb_rings = [
            ellipse_y(x, _y(front + d), NACELLE_Z + r_cowl * 0.95 + dz, rx, rz, 14)
            for d, rx, rz, dz in (
                (0.14, 0.115, 0.055, 0.025),
                (0.32, 0.132, 0.068, 0.038),
                (0.72, 0.108, 0.054, 0.026),
                (1.12, 0.032, 0.016, 0.004),
            )
        ]
        carb = loft(f"CarbScoop{suffix}", carb_rings, exterior, mats["airframe"],
                    cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(carb, 2)
        box(f"CarbMouth{suffix}", (x, _y(front + 0.135), NACELLE_Z + r_cowl * 0.95 + 0.028),
            (0.16, 0.032, 0.075), exterior, mats["exhaust_bore"])
        box(f"CarbSplitter{suffix}", (x, _y(front + 0.130), NACELLE_Z + r_cowl * 0.95 + 0.028),
            (0.012, 0.040, 0.072), exterior, mats["metal_hub"])

        # Ventral oil-cooler radiator duct & adjustable exit door (iconic under-nacelle scoop!)
        # Sits cleanly ahead of the semi-retracted main wheel bay (s=3.20..4.48 -> Y=+3.80..+2.52).
        oil_rings = [
            ellipse_y(x, _y(front + d), nacelle_centre_z(front + d) - r_cowl * 0.94 - dz, rx, rz, 16)
            for d, rx, rz, dz in (
                (0.20, 0.16, 0.065, 0.02),
                (0.40, 0.21, 0.095, 0.05),
                (0.82, 0.22, 0.100, 0.06),
                (1.18, 0.18, 0.085, 0.04),
                (1.48, 0.11, 0.050, 0.01),
            )
        ]
        oil_duct = loft(f"OilCoolerDuct{suffix}", oil_rings, exterior, mats["airframe"],
                        cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(oil_duct, 2)
        box(f"OilCoolerMouth{suffix}", (x, _y(front + 0.195), NACELLE_Z - r_cowl * 0.94 - 0.02),
            (0.24, 0.038, 0.10), exterior, mats["exhaust_bore"])
        box(f"OilCoolerCore{suffix}", (x, _y(front + 0.21), NACELLE_Z - r_cowl * 0.94 - 0.02),
            (0.21, 0.022, 0.080), exterior, mats["metal_strut"])
        # Oil cooler hinged exit flap at rear of duct
        box(f"OilCoolerExit{suffix}", (x, _y(front + 1.28), nacelle_centre_z(front + 1.28) - r_cowl * 0.94 - 0.06),
            (0.22, 0.16, 0.018), exterior, mats["metal_strut"])

        # Heavy heat-tinted stainless Twin Wasp exhaust collector outlet stack (outboard lower flank)
        ex_s0 = front + 1.05
        ex_z0 = nacelle_centre_z(ex_s0) - 0.34
        clean_tube(
            f"ExhaustCollector{suffix}",
            [
                (x + sign * 0.62, _y(ex_s0 - 0.08), ex_z0 + 0.06),
                (x + sign * 0.74, _y(ex_s0 + 0.16), ex_z0 - 0.02),
                (x + sign * 0.77, _y(ex_s0 + 0.56), ex_z0 - 0.08),
            ],
            0.056, exterior, mats["exhaust"], sides=10,
        )
        cylinder(f"ExhaustBore{suffix}", (x + sign * 0.77, _y(ex_s0 + 0.57), ex_z0 - 0.08),
                 0.046, 0.02, exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=10)

        # 2. Exposed 14-Cylinder Double-Row Pratt & Whitney R-1830-92 Twin Wasp Radial Engine!
        y_eng = _y(front + 0.25)
        # Cast-grey Pratt & Whitney reduction-gear dome crankcase, prop flange, ignition ring & magnetos
        cylinder(f"TwinWaspNoseCase{suffix}", (x, y_eng + 0.05, NACELLE_Z), 0.21, 0.18,
                 exterior, mats["engine_grey"], axis=(0, 1, 0), vertices=18)
        cylinder(f"TwinWaspFlange{suffix}", (x, y_eng + 0.14, NACELLE_Z), 0.14, 0.055,
                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=16)
        cylinder(f"TwinWaspIgnRing{suffix}", (x, y_eng + 0.02, NACELLE_Z), 0.235, 0.026,
                 exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=18)
        for ms in (-1.0, 1.0):
            box(f"TwinWaspMagneto{suffix}_{ms:+.0f}", (x + ms * 0.135, y_eng + 0.08, NACELLE_Z + 0.125),
                (0.064, 0.082, 0.072), exterior, mats["cockpit_dark"])

        r_cyl_outer = r_cowl * 0.66
        # Exhaust collector ring behind cylinder banks
        collector_pts = [
            (x + (r_cyl_outer * 0.80) * math.cos(math.tau * i / 18.0),
             y_eng - 0.22,
             NACELLE_Z + (r_cyl_outer * 0.80) * math.sin(math.tau * i / 18.0))
            for i in range(19)
        ]
        clean_tube(f"TwinWaspCollectorRing{suffix}", collector_pts, 0.030, exterior, mats["hot_steel"], sides=6)

        # Front bank (7 cylinders) + staggered Rear bank (7 cylinders, offset half a step!)
        for row_idx, (y_row, phase, fin_cnt) in enumerate(((y_eng - 0.02, 0.0, 4), (y_eng - 0.16, math.pi / 7.0, 3))):
            for ci in range(7):
                a = math.pi * 0.5 + math.tau * ci / 7.0 + phase
                ca, sa = math.cos(a), math.sin(a)
                tx, tz = -sa, ca
                # Finned dark-iron cylinder barrel
                cylinder_between(
                    f"TwinWaspCyl{suffix}_r{row_idx}_{ci}",
                    (x + 0.18 * ca, y_row, NACELLE_Z + 0.18 * sa),
                    (x + r_cyl_outer * ca, y_row, NACELLE_Z + r_cyl_outer * sa),
                    0.068, exterior, mats["engine_iron"], vertices=12,
                )
                # Distinct machined radial cooling-fin collars
                for fi in range(fin_cnt):
                    rf = 0.24 + fi * 0.062
                    cylinder_between(
                        f"TwinWaspFin{suffix}_r{row_idx}_{ci}_{fi}",
                        (x + (rf - 0.010) * ca, y_row, NACELLE_Z + (rf - 0.010) * sa),
                        (x + (rf + 0.010) * ca, y_row, NACELLE_Z + (rf + 0.010) * sa),
                        0.084, exterior, mats["engine_iron"], vertices=12,
                    )
                # Cast aluminum cylinder rocker-box head cap
                cylinder_between(
                    f"TwinWaspHead{suffix}_r{row_idx}_{ci}",
                    (x + (r_cyl_outer - 0.035) * ca, y_row, NACELLE_Z + (r_cyl_outer - 0.035) * sa),
                    (x + (r_cyl_outer + 0.052) * ca, y_row, NACELLE_Z + (r_cyl_outer + 0.052) * sa),
                    0.074, exterior, mats["metal_strut"], vertices=8,
                )
                # Twin bright chrome pushrod tubes on front row (visible from front 3/4!)
                if row_idx == 0:
                    for ps in (-0.028, 0.028):
                        cylinder_between(
                            f"TwinWaspPushrod{suffix}_{ci}_{ps:+.2f}",
                            (x + 0.17 * ca + tx * ps * 0.72, y_row + 0.055, NACELLE_Z + 0.17 * sa + tz * ps * 0.72),
                            (x + r_cyl_outer * ca + tx * ps, y_row + 0.035, NACELLE_Z + r_cyl_outer * sa + tz * ps),
                            0.0085, exterior, mats["chrome"], vertices=6,
                        )

        # 3. 3-Blade Hamilton Standard Hydromatic Propeller (Brushed Dome Hub + Yellow Tips!)
        prop_y = _y(PROP_S)
        prop = empty(f"Propeller{suffix}", (x, prop_y, NACELLE_Z), exterior)

        # Stepped brushed-aluminum Hydromatic feathering dome (NO "Blades" in name -> stays in silhouette!)
        # Reaches forward to s = 3.59 matching the NASA drawing's 3.58 m!
        hub_dome = loft(
            f"PropellerHub{suffix}",
            [
                ellipse_y(x, prop_y + d, NACELLE_Z, r, r, 20)
                for d, r in (
                    (0.360, 0.018),
                    (0.320, 0.068),
                    (0.240, 0.118),
                    (0.110, 0.146),
                    (-0.045, 0.156),
                    (-0.145, 0.140),
                )
            ],
            exterior, mats["metal_hub"], cap_start=True, cap_end=True, split_angle_deg=44.0,
        )
        parent_keep(hub_dome, prop)

        # 3 twisted airfoil aluminum blades with machined root cuffs & crisp 4-inch USAAF yellow tips
        blade_sec = (
            (-0.50, 0.00), (-0.34, 0.42), (-0.08, 0.50), (0.22, 0.40), (0.46, 0.14),
            (0.50, 0.00), (0.44, -0.14), (0.14, -0.34), (-0.18, -0.38), (-0.40, -0.28),
        )
        blade_stations = (
            (0.15, 0.125, 46.0, 0.060),
            (0.35, 0.192, 40.0, 0.048),
            (0.66, 0.255, 33.5, 0.038),
            (1.02, 0.272, 27.5, 0.032),
            (1.38, 0.236, 22.5, 0.025),
            (1.59, 0.175, 19.0, 0.019),
            (1.70, 0.112, 17.0, 0.014),
            (PROP_RADIUS, 0.032, 15.5, 0.010),
        )
        blade_meshes = []
        cuff_meshes = []
        for bi in range(3):
            theta = math.pi * 0.5 + bi * math.tau / 3.0 + math.radians(22.0)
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
                        prop_y + cdir[1] * chord * sc + hdir[1] * thick * sh,
                        cz + cdir[2] * chord * sc + hdir[2] * thick * sh,
                    )
                    for sc, sh in blade_sec
                ])
            blade = loft(
                f"PropellerBlades{suffix}_{bi}", b_rings, exterior, mats["prop_blade"],
                cap_start=True, cap_end=True, split_angle_deg=48.0,
            )
            blade.data.materials.append(mats["yellow_tip"])
            for poly in blade.data.polygons:
                pc = poly.center
                if math.hypot(pc.x - x, pc.z - NACELLE_Z) > 1.59:
                    poly.material_index = 1
            blade_meshes.append(blade)

            cuff = cylinder_between(
                f"PropellerBladesCuff{suffix}_{bi}",
                (x + rx * 0.12, prop_y, NACELLE_Z + rz * 0.12),
                (x + rx * 0.25, prop_y, NACELLE_Z + rz * 0.25),
                0.056, exterior, mats["metal_strut"], vertices=10,
            )
            cuff_meshes.append(cuff)

        parent_keep(join_meshes(f"PropellerBlades{suffix}", blade_meshes, exterior), prop)
        parent_keep(join_meshes(f"PropellerBladesCuffs{suffix}", cuff_meshes, exterior), prop)


# ---------------------------------------------------------------------------
# Semi-Retractable Douglas Main Undercarriage & Castoring Tailwheel
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    """Iconic semi-retractable Douglas C-47 main undercarriage (GearMainL/R)
    with twin oleo pistons, A-frame drag struts, scissor links & contoured tyres
    at exact ground contact (-2.900 m), plus fixed castoring tailwheel (-0.960 m).
    """
    for side_sign, suffix in ((-1.0, "L"), (1.0, "R")):
        tag = f"Main{suffix}"
        x = side_sign * NACELLE_X
        wy = _y(MAIN_WHEEL_S)  # +2.000 m
        top_z = NACELLE_Z - 0.50  # -1.400 m (inside open nacelle wheel bay!)
        radius = MAIN_WHEEL_RADIUS  # 0.52 m -> bottom at EXACT -2.900 m!
        width = 0.34
        axle_z = MAIN_AXLE_Z  # -2.380 m
        node = empty(f"Gear{tag}", (x, wy + 0.18, top_z), exterior)

        # Open recessed Zinc Chromate nacelle wheel bay (static inside nacelle belly)
        box(f"NacelleWell{tag}", (x, wy - 0.15, top_z + 0.08), (0.86, 1.38, 0.16),
            exterior, mats["wheel_well"])
        box(f"NacelleWellDark{tag}", (x, wy - 0.15, top_z + 0.12), (0.72, 1.24, 0.10),
            exterior, mats["exhaust_bore"])

        strut_parts = []
        chrome_parts = []
        hub_parts = []
        dark_parts = []

        # Upper trunnion cross-beam & mid-strut cross-brace
        strut_parts.append(cylinder(f"GearTrunnion{tag}", (x, wy + 0.18, top_z),
                                    0.056, 0.58, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12))
        strut_parts.append(cylinder(f"GearCrossBeam{tag}", (x, wy + 0.06, -1.86),
                                    0.036, 0.48, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))

        # Twin parallel Douglas shock-absorbing oleo struts + polished chrome pistons + A-frame drag struts
        for delta in (-0.23, 0.23):
            p_top = (x + delta, wy + 0.18, top_z)
            p_mid = (x + delta * 0.94, wy + 0.05, -2.00)
            p_bot = (x + delta * 0.84, wy, axle_z)
            strut_parts.append(cylinder_between(f"GearOleo{tag}_{delta:+.2f}", p_top, p_mid,
                                                0.062, exterior, mats["metal_strut"], vertices=14))
            hub_parts.append(cylinder(f"GearCollar{tag}_{delta:+.2f}", p_mid, 0.076, 0.070,
                                      exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=12))
            chrome_parts.append(cylinder_between(f"GearPiston{tag}_{delta:+.2f}", p_mid, p_bot,
                                                 0.044, exterior, mats["chrome"], vertices=12))
            # Aft A-frame retraction drag struts & hydraulic actuator
            strut_parts.append(cylinder_between(
                f"GearDragStrut{tag}_{delta:+.2f}",
                (x + delta * 0.85, wy - 0.78, top_z + 0.10),
                (x + delta * 0.94, wy + 0.05, -1.92),
                0.036, exterior, mats["metal_strut"], vertices=10,
            ))

        # Diagonal X-brace between twin oleos & hinged torque scissor links
        strut_parts.append(cylinder_between(
            f"GearDiagA{tag}", (x - 0.22, wy + 0.14, -1.48), (x + 0.21, wy + 0.06, -1.86),
            0.022, exterior, mats["metal_strut"], vertices=8,
        ))
        strut_parts.append(cylinder_between(
            f"GearDiagB{tag}", (x + 0.22, wy + 0.14, -1.48), (x - 0.21, wy + 0.06, -1.86),
            0.022, exterior, mats["metal_strut"], vertices=8,
        ))
        knee = (x + 0.21, wy - 0.22, -2.18)
        strut_parts.append(cylinder_between(f"GearScissorUp{tag}", (x + 0.21, wy + 0.04, -2.02), knee,
                                            0.018, exterior, mats["metal_strut"], vertices=8))
        strut_parts.append(cylinder_between(f"GearScissorLo{tag}", knee, (x + 0.19, wy - 0.02, -2.34),
                                            0.018, exterior, mats["metal_strut"], vertices=8))
        hub_parts.append(cylinder(f"GearScissorPin{tag}", knee, 0.022, 0.062,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=8))

        # Flexible black hydraulic brake line routed along inboard oleo leg
        dark_parts.append(clean_tube(
            f"GearBrakeLine{tag}",
            [
                (x - side_sign * 0.24, wy + 0.16, -1.46),
                (x - side_sign * 0.25, wy + 0.08, -1.82),
                (x - side_sign * 0.24, wy + 0.02, -2.14),
                (x - side_sign * 0.19, wy, axle_z),
            ],
            0.012, exterior, mats["dark"], sides=6,
        ))

        # Axle, cast bolted hub (8 bolts per side) & brake drum
        hub_parts.append(cylinder(f"GearAxle{tag}", (x, wy, axle_z), 0.056, width * 1.44,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14))
        hub_parts.append(cylinder(f"GearHub{tag}", (x, wy, axle_z), radius * 0.46, width * 0.94,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=22))
        strut_parts.append(cylinder(f"GearHubCap{tag}", (x, wy, axle_z), radius * 0.20, width * 1.08,
                                    exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=14))
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                dark_parts.append(cylinder(
                    f"GearBolt{tag}_{bi}_{fs:+.0f}",
                    (x + fs * width * 0.48, wy + 0.165 * math.cos(ba), axle_z + 0.165 * math.sin(ba)),
                    0.015, 0.020, exterior, mats["dark"], axis=(1, 0, 0), vertices=6,
                ))

        # Heavy contoured diamond-tread C-47 main tyre (radius 0.52 m -> bottom EXACT -2.900 m!)
        tyre = contoured_tyre(f"GearWheel{suffix}", (x, wy, axle_z), radius, width,
                              exterior, mats["tyre"], radial_seg=28, diamond_tread=True)

        for grp_obj in (
            maybe_join(f"GearStruts{tag}", strut_parts, exterior),
            maybe_join(f"GearChrome{tag}", chrome_parts, exterior),
            maybe_join(f"GearHubs{tag}", hub_parts, exterior),
            maybe_join(f"GearDetail{tag}", dark_parts, exterior),
        ):
            bpy.ops.object.select_all(action="DESELECT")
            grp_obj.select_set(True)
            bpy.context.view_layer.objects.active = grp_obj
            bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            parent_keep(grp_obj, node)
        parent_keep(tyre, node)

    # --- Fixed Castoring Tailwheel (Populated under GearTail / GearTailWheel) ---
    # Real C-47 tailwheel is fixed (non-retractable); runtime respects retractable=false
    # while populating GearTail/GearTailWheel enables WheelContactShadows, WheelGroundFx,
    # rolling spin, and DamageFracture.
    ty = _y(TAIL_WHEEL_S)  # -9.450 m
    t_top = -0.34
    t_rad = TAIL_WHEEL_RADIUS  # 0.30 m -> bottom EXACT -0.960 m!
    t_wid = 0.17
    t_axle = TAIL_AXLE_Z  # -0.660 m
    tail_node = empty("GearTail", (0.0, ty, t_axle), exterior)

    t_strut_parts = [
        cylinder_between("TailOleoStrut", (0.0, ty + 0.12, t_top), (0.0, ty + 0.04, -0.48),
                         0.044, exterior, mats["metal_strut"], vertices=12),
        box("TailForkCrown", (0.0, ty + 0.01, -0.56), (0.23, 0.08, 0.044),
            exterior, mats["metal_strut"]),
        cylinder_between("TailDragBrace", (0.0, ty + 0.42, t_top + 0.04),
                         (0.0, ty + 0.06, -0.44), 0.024, exterior, mats["metal_strut"], vertices=8),
        cylinder("TailWheelHubCap", (0.0, ty, t_axle), t_rad * 0.22, t_wid * 1.10,
                 exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10),
    ]
    for fx in (-0.11, 0.11):
        t_strut_parts.append(cylinder_between(
            f"TailForkArm_{fx:+.2f}", (fx, ty + 0.01, -0.56),
            (fx, ty, t_axle), 0.020, exterior, mats["metal_strut"], vertices=8,
        ))
    t_hub_parts = [
        cylinder("TailOleoCollar", (0.0, ty + 0.04, -0.48), 0.056, 0.045,
                 exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=10),
        cylinder("TailWheelAxle", (0.0, ty, t_axle), 0.026, 0.25,
                 exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=10),
        cylinder("TailWheelHub", (0.0, ty, t_axle), t_rad * 0.46, t_wid * 0.96,
                 exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=16),
    ]
    t_chrome = cylinder_between("GearTailChrome", (0.0, ty + 0.04, -0.48), (0.0, ty + 0.01, -0.56),
                                0.032, exterior, mats["chrome"], vertices=10)

    for grp_obj in (
        maybe_join("GearTailStruts", t_strut_parts, exterior),
        maybe_join("GearTailHubs", t_hub_parts, exterior),
        t_chrome,
    ):
        bpy.ops.object.select_all(action="DESELECT")
        grp_obj.select_set(True)
        bpy.context.view_layer.objects.active = grp_obj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        parent_keep(grp_obj, tail_node)

    # Re-pivot GearTailWheel directly at the axle (0, ty, t_axle) so local center is (0, 0, 0)
    tail_tyre = contoured_tyre("GearTailWheel", (0.0, ty, t_axle), t_rad, t_wid,
                               exterior, mats["tyre"], radial_seg=24, diamond_tread=True)
    tail_pivot = Vector((0.0, ty, t_axle))
    for v in tail_tyre.data.vertices:
        v.co -= tail_pivot
    tail_tyre.data.update()
    tail_tyre.location = tail_pivot
    parent_keep(tail_tyre, tail_node)


# ---------------------------------------------------------------------------
# Exterior Aerials, DF/ADF Fairings, Nose Pitots & Navigation Lights
# ---------------------------------------------------------------------------


def build_details(exterior, mats):
    # 1. Dorsal HF antenna mast behind astrodome + twin tensioned HF wire aerials to fin tip
    my = _y(4.75)
    _, m_top, _, _ = fuselage_station_at(my)
    mast_top = (0.0, my - 0.08, m_top + 0.52)
    cylinder_between("AntennaMast", (0.0, my, m_top - 0.02), mast_top,
                     0.014, exterior, mats["metal_strut"], vertices=8)
    fin_anchor = (0.0, _y(18.12), 3.68)
    clean_tube("AntennaWireMain", [mast_top, (0.0, _y(11.4), 2.55), fin_anchor],
               0.0045, exterior, mats["dark"], sides=5)
    # Lead-in wire to radio operator station
    clean_tube("AntennaLeadIn", [(0.0, _y(5.8), 2.08), (0.0, _y(5.85), m_top + 0.01)],
               0.004, exterior, mats["dark"], sides=5)

    # 2. Dorsal DF (Direction Finder) loop streamlined teardrop fairing (s = 6.35)
    df_y = _y(6.35)
    _, df_top, _, _ = fuselage_station_at(df_y)
    cylinder("DFLoopPost", (0.0, df_y, df_top + 0.03), 0.044, 0.08, exterior, mats["metal_strut"], vertices=10)
    loft(
        "DFLoopFairing",
        [
            ellipse_y(0.0, _y(s_d), df_top + 0.13, r, r * 0.62, 16)
            for s_d, r in ((6.08, 0.016), (6.26, 0.115), (6.46, 0.125), (6.68, 0.018))
        ],
        exterior, mats["metal_hub"], split_angle_deg=44.0,
    )

    # 3. Secondary dorsal VHF whip aerial blade (s = 9.40)
    wy = _y(9.40)
    _, w_top, _, _ = fuselage_station_at(wy)
    cylinder_between("VhfWhipAerial", (0.0, wy, w_top - 0.01), (0.0, wy - 0.06, w_top + 0.34),
                     0.008, exterior, mats["dark"], vertices=6)

    # 4. Iconic ventral ADF "football" teardrop fairing under forward fuselage belly (s = 3.25)
    ay = _y(3.25)
    _, _, a_bot, _ = fuselage_station_at(ay)
    cylinder("AdfPost", (0.0, ay, a_bot - 0.03), 0.040, 0.09, exterior, mats["metal_strut"], vertices=10)
    adf = loft(
        "AdfFootballFairing",
        [
            ellipse_y(0.0, _y(s_a), a_bot - 0.14, r, r * 0.68, 16)
            for s_a, r in ((2.90, 0.016), (3.12, 0.130), (3.38, 0.135), (3.68, 0.018))
        ],
        exterior, mats["airframe"], split_angle_deg=44.0,
    )
    set_part_tag(adf, 6)

    # 5. Twin forward-nose pitot tubes mounted symmetrically under the Douglas nose cheeks
    py = _y(1.60)
    _, _, p_bot, _ = fuselage_station_at(py)
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        px = sign * 0.24
        pz = p_bot + 0.04
        cylinder_between(f"PitotStrut{side}", (px, py, pz + 0.04), (px + sign * 0.05, py, pz - 0.12),
                         0.009, exterior, mats["metal_hub"], vertices=6)
        cylinder_between(f"PitotTube{side}", (px + sign * 0.05, py - 0.04, pz - 0.12),
                         (px + sign * 0.05, py + 0.36, pz - 0.12), 0.0075, exterior, mats["chrome"], vertices=6)

    # 6. Wingtip navigation lights (port red, starboard green) & white tail cone nav light
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * (SPAN_HALF - 0.08)
        _, _, tle, tz = wing_planform(tx / SPAN_HALF)
        cylinder(f"NavLight{side}", (tx, tle - 0.14, tz), 0.022, 0.052,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    cylinder("TailNavLight", (0.0, _y(FUSELAGE_END_S - 0.02), TAIL_POINT_Z), 0.020, 0.036,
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
        print(f"[c47] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        # Offset +20.0 m keeps all coordinates strictly positive across the 29.11 m span!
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
    paint_path = str(texture_dir / "c47_paint_albedo.png")
    normal_path = str(texture_dir / "c47_camo_normal.png")
    orm_path = str(texture_dir / "c47_camo_orm.png")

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
        "metal_hub": material("metal_hub", (0.58, 0.60, 0.62), roughness=0.26, metallic=0.86),
        "chrome": material("chrome", (0.84, 0.86, 0.88), roughness=0.10, metallic=0.96),
        "engine_grey": material("engine_grey", (0.24, 0.26, 0.28), roughness=0.52, metallic=0.32),
        "engine_iron": material("engine_iron", (0.068, 0.070, 0.072), roughness=0.56, metallic=0.72),
        "hot_steel": material("hot_steel", (0.14, 0.10, 0.082), roughness=0.48, metallic=0.78),
        "exhaust": material("exhaust", (0.092, 0.064, 0.048), roughness=0.68, metallic=0.46),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "prop_blade": material("prop_blade", (0.022, 0.023, 0.024), roughness=0.40, metallic=0.18),
        "yellow_tip": material("yellow_tip", (0.82, 0.62, 0.10), roughness=0.44, metallic=0.04),
        "frame": material("frame", (0.095, 0.098, 0.068), roughness=0.58, metallic=0.20),
        "cowl_flap": material("cowl_flap", (0.072, 0.078, 0.056), roughness=0.66, metallic=0.24),
        "dark": material("dark", (0.024, 0.025, 0.026), roughness=0.76, metallic=0.14),
        "tyre": material("tyre", (0.026, 0.026, 0.028), roughness=0.88, metallic=0.0),
        "wheel_well": material("wheel_well", (0.19, 0.24, 0.075), roughness=0.68, metallic=0.14, double_sided=True),
        "window": material("window", (0.032, 0.054, 0.064), roughness=0.14, metallic=0.14, alpha=0.72, double_sided=True),
        "glass": material("perspex", (0.32, 0.46, 0.50), roughness=0.06, metallic=0.08, alpha=0.26, double_sided=True),
        "glass_clear": material("optical_glass", (0.40, 0.54, 0.58), roughness=0.04, metallic=0.10, alpha=0.22, double_sided=True),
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
    """Join static non-animated meshes cleanly per material so every mesh keeps 1 material
    slot (preserving exact LOD1/LOD2 material lookup in AircraftVisual.cs!).
    """
    objects = collection_objects(exterior)
    protected = {
        part
        for obj in objects
        if obj.name.startswith(("Propeller", "Gear", "FlapL", "FlapR", "Aileron", "Rudder", "Elevator", "ExteriorHideCap_"))
        for part in descendants(obj)
    }

    groups = [
        ("ExteriorSkin", mats["airframe"]),
        ("ExteriorGlass", mats["glass"]),
        ("ExteriorOpticalGlass", mats["glass_clear"]),
        ("ExteriorWindow", mats["window"]),
        ("ExteriorFrame", mats["frame"]),
        ("ExteriorCowlFlap", mats["cowl_flap"]),
        ("ExteriorMetalStrut", mats["metal_strut"]),
        ("ExteriorMetalHub", mats["metal_hub"]),
        ("ExteriorChrome", mats["chrome"]),
        ("ExteriorEngineGrey", mats["engine_grey"]),
        ("ExteriorEngineIron", mats["engine_iron"]),
        ("ExteriorHotSteel", mats["hot_steel"]),
        ("ExteriorExhaust", mats["exhaust"]),
        ("ExteriorExhaustBore", mats["exhaust_bore"]),
        ("ExteriorDark", mats["dark"]),
        ("ExteriorTyre", mats["tyre"]),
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
    # Route standing aerials, masts, DF loop & pitot tubes into ExteriorHardware* nodes
    # (1 material per mesh, cleanly excluded from check_side_profile airframe silhouette).
    hw_prefixes = ("AntennaMast", "AntennaWire", "AntennaLeadIn", "DFLoop", "VhfWhipAerial", "PitotStrut", "PitotTube")
    hw_groups = [
        ("ExteriorHardwareDark", mats["dark"]),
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
        bpy.ops.object.select_all(action="DESELECT")
        joined.select_set(True)
        bpy.context.view_layer.objects.active = joined
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        protected.add(joined)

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
    build_surfaces(exterior, mats)
    build_engines(exterior, mats)
    build_gear(exterior, mats)
    build_details(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, _y(5.2), 0.8), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    consolidate(exterior, mats)
    objects = collection_objects(exterior)
    painted = textured_objects(objects, "airframe")

    if not fast:
        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in objects if obj.type == "MESH" and obj not in painted]
        assign_fast_uvs(others)

        ao_path = str(textures / "c47_camo_ao.png")
        cache_dir = os.path.expanduser("~/.cache/iron-skies/c47-exterior-pbr/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)

        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_c47_skin.py"),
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
    bpy.context.scene["display_name"] = "Douglas C-47A Skytrain"
    bpy.context.scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    bpy.context.scene["model_variant"] = (
        "C-47A-15-DK 42-92847 'That's All, Brother' (3X-W, 87th TCS / 438th TCG, June 1944, Protected ADR-0015)"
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
