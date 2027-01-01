"""Build the Handley Page Halifax B Mk III (4K PBR exterior, Protected ADR-0015).

Shape source: Air Ministry AP 1480A, Section D, A.L. 111, Issue 2 (March 1944, public domain).
Airframe identity: Halifax B Mk III, serial LV907, codes NP-F,
No. 158 Squadron (No. 4 Group), RAF Bomber Command, RAF Lissett, mid-1944.
100% original geometry & procedural 4K PBR textures via `build_halifax_b3_skin.py`.

Blender frame: +Y nose, +Z up, +X starboard, metres, origin at sim CoG.
Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_halifax_b3.py
Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_halifax_b3.py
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

from aircraft_blueprint import Blueprint, Planform, span_stations
from aircraft_common import (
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
from aircraft_paint import atlas_unwrap, bake_atlas_ao, textured_objects

ID = "halifax-b3"
SPAN, LENGTH = 31.75, 21.82
# Normal CoG is an estimate: about 24% MAC (planform MAC LE s ~= 7.26 m).
COG_S = 8.20
BP = Blueprint(ID, nose_y=COG_S, thrust_z=-0.27)
y = BP.y


def z(raw: float) -> float:
    return raw + BP.dz


def windows(*pairs):
    return [(y(a), y(b)) for a, b in pairs]


def anchors(points, convert=lambda value: value):
    return [(y(station), convert(value)) for station, value in points]


# The centreline width is obscured by the nacelles, wing and tailplane.
# In elevation the astrodome, dorsal turret and endplate fins are separate.
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows((0, 0.8), (4.04, 11.68), (18.05, 20.76)),
    anchors([
        (0, 0.025), (0.2, 0.265), (0.45, 0.405), (0.8, 0.51),
        (4.04, 0.81), (6.7, 0.82), (11.68, 0.81),
        (18.05, 0.70), (18.8, 0.65), (19.8, 0.58), (20.76, 0.50),
    ]),
    radius=3,
)
FUSELAGE_TOP = BP.top_curve(
    windows((0, 0.8), (2.80, 3.12), (3.48, 4.44), (4.65, 5.29), (6.4, 7.25), (10.94, 12.24), (18.10, 20.80)),
    anchors([
        (0, -0.945), (0.15, -0.60), (0.4, -0.39), (0.8, -0.20),
        (2.80, 0.255), (3.12, 0.340), (3.48, 0.685), (4.44, 0.680),
        (4.65, 0.660), (5.29, 0.665), (6.4, 0.67), (7.25, 0.67),
        (10.94, 0.665), (12.24, 0.655), (18.10, 0.61),
        (19.2, 0.57), (20.0, 0.47), (20.80, 0.36),
    ], z),
    radius=2,
)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows((0, 0.8), (1.10, 2.34), (4.2, 12.25), (18.10, 20.80)),
    anchors([
        (0, -0.985), (0.15, -1.34), (0.4, -1.565), (0.8, -1.83),
        (1.10, -1.96), (1.55, -2.045), (2.22, -2.135), (2.35, -2.285),
        (4.2, -2.33), (4.6, -2.215), (6.5, -2.225), (8.0, -2.22),
        (9.5, -2.18), (11, -2.10), (12.25, -2.025),
        (18.10, -1.28), (19.2, -1.15), (20.0, -1.02), (20.80, -0.87),
    ], z),
    radius=2,
)

# Plan stations read at the drawn edges and interpolated across nacelle roots.
WING_STATIONS = [
    (0.01, 6.70, 11.53), (3.80, 6.70, 11.53), (4.75, 6.79, 11.49),
    (6.6, 7.13, 11.32), (7.72, 7.33, 11.23), (9.2, 7.58, 11.11),
    (10.1, 7.74, 11.01), (12, 8.07, 10.83), (14, 8.40, 10.64),
    (14.9, 8.55, 10.51), (15.24, 8.65, 10.36), (15.49, 8.80, 10.18),
    (15.67, 8.99, 10.02), (15.79, 9.16, 9.80), (15.875, 9.48, 9.53),
]
TAIL_STATIONS = [
    (0.01, 17.97, 20.62), (1.0, 18.11, 20.63), (2.5, 18.34, 20.64),
    (4.3, 18.62, 20.63), (4.57, 18.63, 20.57), (4.61, 18.78, 20.48),
]
WING = Planform([(x, y(a), y(b)) for x, a, b in WING_STATIONS], 0.01, SPAN / 2)
TAIL = Planform([(x, y(a), y(b)) for x, a, b in TAIL_STATIONS], 0.01, 4.61)
FIN_X = 4.51
# In the overlapping fuselage band, read the fin edges on the actual drawing (AP 1480A A.L. 111).
FIN_STATIONS = [
    (-1.19, 18.71, 19.35), (-1.17, 18.56, 19.86), (-1.08, 18.47, 20.14),
    (-0.82, 18.43, 20.30), (-0.55, 18.42, 20.43), (-0.05, 18.42, 20.46),
    (0.55, 18.42, 20.46), (1.1, 18.43, 20.44), (1.75, 18.42, 20.42),
    (2.02, 18.43, 20.26), (2.14, 18.50, 20.17), (2.24, 18.62, 19.80),
    (2.32, 18.74, 19.38), (2.365, 18.88, 19.16),
]
ENGINE_X = (3.78, 7.72)
ENGINE_S = (4.39, 5.32)
ENGINE_Z = (-0.41, -0.23)
PROP_RADIUS = 1.98
MAIN_S, MAIN_Z = 7.40, -3.49
TAIL_S, TAIL_CONTACT_Z = 19.86, -1.78


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def empty(name: str, position, collection):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.location = position
    return obj


def parent_at(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Tag all corners with part_tag = (tag_id / 10.0, 1.0, 0.0, 1.0) for 4K skin bake.

    Tag map:
        0 = Fuselage
        1 = Fixed Wing (centre, inner, outer, tip)
        2 = Engine Nacelle & Oil Cooler Scoop
        3 = Tailplane
        4 = Vertical Fin
        5 = Control Surface (Flap, Aileron, Elevator, Rudder)
        6 = Landing Gear Bay Door
        7 = Flap Hinge Fairings / Aerodynamic Fairings
    """
    if obj.type != "MESH":
        return
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * len(attr.data))


def clean_tube(name: str, points, radius: float, collection, mat, sides: int = 6):
    """Lightweight smooth multi-segment circular tube along polyline (no Blender curve bloat)."""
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


def contoured_tyre(name: str, center, radius: float, width: float, collection, mat, radial_seg: int = 28):
    """Rounded-shoulder Dunlop aircraft tyre loft (exact outer radius for ground contact)."""
    cx, cy, cz = center
    hw = width * 0.5
    r_rim = radius * 0.50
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


def skin(s: float):
    return FUSELAGE_HALF_WIDTH(y(s)), FUSELAGE_TOP(y(s)), FUSELAGE_BOTTOM(y(s))


def exponent(s: float) -> float:
    return 2.0 + 2.2 * min(
        1.0,
        max(0.0, (s - 0.55) / 2.1),
        max(0.0, (21.45 - s) / 4.0),
    )


def section(s: float, angle: float, offset: float = 0.0):
    half, top, bottom = skin(s)
    c, t = math.cos(angle), math.sin(angle)
    p = 2.0 / exponent(s)
    return (
        (half + offset) * math.copysign(abs(c) ** p, c),
        y(s),
        (top + bottom) / 2.0 + ((top - bottom) / 2.0 + offset) * math.copysign(abs(t) ** p, t),
    )


def ellipse(x: float, s: float, h: float, rx: float, rz: float, n: int = 28):
    return [
        (x + rx * math.cos(a), y(s), h + rz * math.sin(a))
        for a in (math.tau * i / n for i in range(n))
    ]


def ellipse_y(x: float, yy: float, h: float, rx: float, rz: float, n: int = 24):
    return [
        (x + rx * math.cos(a), yy, h + rz * math.sin(a))
        for a in (math.tau * i / n for i in range(n))
    ]


def asymmetric_nacelle_ring(
    x: float,
    s: float,
    z_top: float,
    z_bot: float,
    rx: float,
    z_mid: float,
    n_upper: float = 2.0,
    n_lower: float = 2.8,
    n: int = 28,
):
    """Asymmetric vertical superellipse ring for deep-bellied Halifax inner nacelles."""
    yy = y(s)
    rz_up = max(0.01, z_top - z_mid)
    rz_lo = max(0.01, z_mid - z_bot)
    pts = []
    for k in range(n):
        ang = math.tau * k / n
        ca, sa = math.cos(ang), math.sin(ang)
        if sa >= 0.0:
            p = 2.0 / n_upper
            pz = z_mid + rz_up * (abs(sa) ** p)
        else:
            p = 2.0 / n_lower
            pz = z_mid - rz_lo * (abs(sa) ** p)
        px = x + math.copysign(rx * (abs(ca) ** p), ca)
        pts.append((px, yy, pz))
    return pts


def patch(name: str, point, exterior, mats, pane: str = "window", div: int = 4, frame_r: float = 0.013):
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


def inset_bulkhead(name: str, s: float, z_lo: float, z_hi: float, inset: float, collection, mat):
    """Build a closed flat bulkhead strictly inside the fuselage cross-section at station s."""
    pts = []
    for i in range(32):
        p = section(s, i * math.tau / 32, offset=-inset)
        cz = max(z_lo, min(z_hi, p[2]))
        pts.append((p[0], p[1], cz))
    clean = [pts[0]]
    for p in pts[1:]:
        if (Vector(p) - Vector(clean[-1])).length > 0.015:
            clean.append(p)
    if len(clean) >= 3:
        return mesh_object(name, clean, [tuple(range(len(clean)))], collection, mat, smooth=False)
    return None


# ---------------------------------------------------------------------------
# Fuselage, Flight Deck Interior & Pilots, Frameless Perspex Nose & H2S Radome
# ---------------------------------------------------------------------------


def build_flight_deck_interior(exterior, mats):
    """Sealed dark RAF flight-deck interior + control column + seated pilot & flight engineer
    strictly inset inside the fuselage contour (zero external protrusion!).
    """
    z_floor = 0.48
    z_ceil = 1.25

    # Conformant inner cockpit tub strictly inset 5 cm inside fuselage skin
    shell_stations = [3.08, 3.30, 3.55, 3.85, 4.18, 4.50, 4.65]
    shell_rings = []
    for s in shell_stations:
        ring = []
        for i in range(20):
            ang = math.radians(155.0 + i * 230.0 / 19.0)
            p = section(s, ang, offset=-0.055)
            ring.append((p[0], p[1], max(z_floor, min(0.76, p[2]))))
        shell_rings.append(ring)
    loft("FlightDeckTub", shell_rings, exterior, mats["interior"],
         cap_start=True, cap_end=True, split_angle_deg=45.0)

    inset_bulkhead("FlightDeckFwdBulk", 3.08, z_floor, 0.90, 0.055, exterior, mats["cockpit_dark"])
    inset_bulkhead("FlightDeckAftBulk", 4.65, z_floor, z_ceil, 0.055, exterior, mats["cockpit_dark"])

    # Matte-black instrument panel, glare shield & throttle pedestal behind windscreen sill
    box("FlightDeckInstrumentPanel", (0.0, y(3.52), 0.78),
        (1.06, 0.14, 0.24), exterior, mats["cockpit_dark"])
    box("FlightDeckGlareShield", (0.0, y(3.48), 0.89),
        (1.02, 0.22, 0.032), exterior, mats["cockpit_dark"])
    box("FlightDeckPedestal", (0.0, y(3.64), 0.68),
        (0.18, 0.28, 0.26), exterior, mats["cockpit_dark"])
    # 4 Bristol Hercules throttle levers on central quadrant
    for ti in range(4):
        tx = -0.055 + ti * 0.036
        cylinder_between(f"ThrottleLever{ti}", (tx, y(3.62), 0.80), (tx, y(3.56), 0.92),
                         0.007, exterior, mats["metal_hub"], vertices=6)

    # Port Pilot (left) + Starboard Flight Engineer (slightly aft)
    crew_spec = (
        (-0.30, 3.88, "Pilot", True),
        (0.30, 4.16, "Engineer", False),
    )
    for sx, s_pos, role, has_yoke in crew_spec:
        py = y(s_pos)
        box(f"{role}SeatPan", (sx, py, 0.56), (0.36, 0.34, 0.055), exterior, mats["interior"])
        box(f"{role}SeatBack", (sx, py - 0.17, 0.82), (0.34, 0.055, 0.42), exterior, mats["interior"])

        if has_yoke:
            cylinder_between(f"{role}YokeCol", (sx, y(3.62), 0.52), (sx, y(3.67), 0.82),
                             0.020, exterior, mats["cockpit_dark"], vertices=8)
            box(f"{role}YokeBar", (sx, y(3.67), 0.82), (0.24, 0.024, 0.024), exterior, mats["cockpit_dark"])
            for hs in (-1.0, 1.0):
                cylinder(f"{role}YokeGrip_{hs:+.0f}", (sx + hs * 0.11, y(3.67), 0.88),
                         0.013, 0.10, exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=6)

        # Seated RAF Bomber Command crew silhouette (Irvin jacket, yellow Mae West, Type C helmet)
        box(f"{role}Torso", (sx, py, 0.78), (0.25, 0.16, 0.28), exterior, mats["pilot_jacket"])
        box(f"{role}Shoulders", (sx, py + 0.01, 0.90), (0.33, 0.15, 0.095), exterior, mats["pilot_jacket"])
        box(f"{role}MaeWest", (sx, py + 0.03, 0.93), (0.21, 0.16, 0.058), exterior, mats["pilot_mae_west"])
        cylinder(f"{role}Neck", (sx, py + 0.02, 0.985), 0.044, 0.055,
                 exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8)
        head_rings = [
            [(sx + rx * math.cos(a), py + 0.035 + ry * math.sin(a), hz)
             for a in (math.tau * i / 12 for i in range(12))]
            for hz, rx, ry in (
                (0.99, 0.060, 0.070), (1.035, 0.084, 0.096),
                (1.080, 0.080, 0.092), (1.110, 0.042, 0.048),
            )
        ]
        loft(f"{role}Helmet", head_rings, exterior, mats["leather"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)
        box(f"{role}Goggles", (sx, py + 0.125, 1.055), (0.10, 0.024, 0.034),
            exterior, mats["cockpit_dark"])
        cylinder(f"{role}OxyMask", (sx, py + 0.122, 1.015), 0.030, 0.048,
                 exterior, mats["cockpit_dark"], axis=(0, 1, 0), vertices=8)


def build_nose_blister(exterior, mats):
    """Detailed Halifax B Mk III blown frameless-style Perspex nose blister with
    bomb-aimer compartment, flat lower optical aiming panel & single .303 Vickers K gun.
    """
    # 1. Dark bomb-aimer nose compartment strictly inside fuselage ahead of s=1.05
    inset_bulkhead("NoseRearBulkhead", 1.02, -1.06, 0.44, 0.050, exterior, mats["cockpit_dark"])
    box("BombAimerFloor", (0.0, y(0.68), -0.82), (0.64, 0.68, 0.045), exterior, mats["interior"])
    box("BombAimerCushion", (0.0, y(0.72), -0.76), (0.36, 0.50, 0.07), exterior, mats["leather"])
    # Mk XIV bombsight head & gimbal bracket behind the flat optical window
    cylinder("BombsightPost", (0.0, y(0.42), -0.66), 0.022, 0.24, exterior, mats["metal_strut"], vertices=8)
    box("BombsightHead", (0.0, y(0.38), -0.52), (0.14, 0.14, 0.12), exterior, mats["cockpit_dark"])

    # 2. Clean machined mounting collar ring joining Perspex nose blister to fuselage at s=0.66
    ring_collar = [section(0.665, i * math.tau / 36, offset=0.012) for i in range(36)]
    clean_tube("PerspexNoseCollar", ring_collar + ring_collar[:1], 0.018, exterior, mats["frame"], sides=6)

    # 3. Blown frameless-style clear Perspex nose blister (exact blueprint silhouette s=0.002..0.67!)
    nose_s = (0.004, 0.035, 0.090, 0.175, 0.290, 0.420, 0.550, 0.668)
    nose_rings = [[section(s, i * math.tau / 32, offset=0.014) for i in range(32)] for s in nose_s]
    loft("PerspexNoseBlister", nose_rings, exterior, mats["glass"],
         cap_start=True, cap_end=False, split_angle_deg=55.0)

    # Subtle slim longitudinal moulding seams (authentic blown Halifax Mk III nose — NOT a heavy cage!)
    for a_deg in (0, 180):
        pts = [section(s, math.radians(a_deg), offset=0.015) for s in (0.14, 0.28, 0.42, 0.55, 0.665)]
        clean_tube(f"PerspexNoseSeam_{a_deg}", pts, 0.009, exterior, mats["frame"], sides=5)

    # 4. Flat lower optical bomb-aiming window pane recessed flush onto the lower nose chin
    ba_pts = [
        section(0.24, math.radians(244), offset=0.016),
        section(0.24, math.radians(296), offset=0.016),
        section(0.62, math.radians(302), offset=0.016),
        section(0.62, math.radians(238), offset=0.016),
    ]
    mesh_object("BombAimerOpticalPane", ba_pts, [(0, 1, 2, 3)], exterior, mats["glass_clear"], smooth=False)
    clean_tube("BombAimerOpticalFrame", ba_pts + ba_pts[:1], 0.014, exterior, mats["frame"], sides=6)

    # 5. Single .303 Vickers K machine gun in the nose Perspex ball-mount!
    # Gun pivot matches gunners.json [7.71, 0, 0.31] -> Blender (0, 7.71, -0.31) => s = 0.49
    # Keep muzzle cleanly inside s >= 0.00 so total model length stays exact 21.82 m!
    g_y0 = y(0.56)
    g_y1 = y(0.015)
    g_z0 = -0.22
    g_z1 = -0.27
    # Perspex ball-socket bezel collar at nose face (s ~ 0.14)
    cylinder("NoseGunBallSocket", (0.0, y(0.11), -0.255), 0.085, 0.045,
             exterior, mats["frame"], axis=(0, 1, 0), vertices=14)
    # Vickers K cylindrical receiver + iconic flat circular top pan magazine!
    cylinder_between("NoseGunReceiver", (0.0, g_y0, g_z0), (0.0, y(0.28), -0.245),
                     0.032, exterior, mats["gun_metal"], vertices=10)
    cylinder("NoseGunPanMag", (0.0, y(0.42), g_z0 + 0.068), 0.125, 0.042,
             exterior, mats["gun_metal"], axis=(0, 0, 1), vertices=16)
    cylinder("NoseGunPanHub", (0.0, y(0.42), g_z0 + 0.092), 0.036, 0.016,
             exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=10)
    # Cooling jacket + barrel + conical flash suppressor
    cylinder_between("NoseGunJacket", (0.0, y(0.30), -0.245), (0.0, y(0.10), -0.262),
                     0.022, exterior, mats["gun_metal"], vertices=8)
    cylinder_between("NoseGunBarrel", (0.0, y(0.12), -0.260), (0.0, g_y1, g_z1),
                     0.013, exterior, mats["gun_metal"], vertices=8)


def build_body(exterior, mats):
    """Slab-sided Halifax B Mk III fuselage with real flight-deck & tail-turret cutouts,
    translucent greenhouse canopy, seated RAF crew, frameless Perspex nose, and H2S Mk III radome.
    """
    base_s = {0.66 + i * (20.82 - 0.66) / 76 for i in range(77)}
    extra_s = {
        0.66, 0.85, 1.06, 2.20, 2.36,
        3.08, 3.10, 3.12, 3.38, 3.48, 3.80, 4.12, 4.42, 4.44, 4.52,
        12.60, 13.60, 14.65,
        20.55, 20.68, 20.82,
    }
    stations = sorted(base_s | extra_s)

    n_ring = 38
    rings = [[section(s, i * math.tau / n_ring) for i in range(n_ring)] for s in stations]
    # Loft CLOSED first so recalc_face_normals orients every face strictly OUTWARD!
    fuse = loft("Fuselage", rings, exterior, mats["airframe"],
                cap_start=True, cap_end=True, split_angle_deg=38.0)

    # Cut exact openings for Perspex nose, tail turret, and flight-deck greenhouse
    bm = bmesh.new()
    bm.from_mesh(fuse.data)
    bm.faces.ensure_lookup_table()
    to_delete = []
    for f in bm.faces:
        c = f.calc_center_median()
        s_c = COG_S - c.y
        # 0. Delete flat front cap (s <= 0.665) & flat rear cap (s >= 20.815)
        if len(f.verts) > 6 and (s_c <= 0.67 or s_c >= 20.81):
            to_delete.append(f)
            continue
        # 1. Stepped multi-pane flight-deck greenhouse cutout (s = 3.12..4.42, z >= 0.825)
        if 3.12 <= s_c <= 4.42 and c.z >= 0.825:
            to_delete.append(f)
            continue
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")
    # Mathematically guarantee every single fuselage face normal points strictly OUTWARD!
    bm.normal_update()
    for f in bm.faces:
        c = f.calc_center_median()
        s_c = max(0.66, min(20.82, COG_S - c.y))
        _, top_z, bot_z = skin(s_c)
        radial = Vector((c.x, 0.0, c.z - 0.5 * (top_z + bot_z)))
        if radial.length > 1e-4 and f.normal.dot(radial) < 0.0:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(fuse.data)
    bm.free()
    set_part_tag(fuse, 0)

    # Watertight nose bulkhead behind Perspex nose blister & rear tail turret bulkhead
    ns_bulk = inset_bulkhead("NoseSealBulkhead", 1.06, -1.25, 0.56, 0.002, exterior, mats["airframe"])
    if ns_bulk is not None:
        set_part_tag(ns_bulk, 0)
    inset_bulkhead("TailTurretBulkhead", 20.52, -0.18, 1.00, 0.055, exterior, mats["cockpit_dark"])

    # Flight-deck interior compartment + seated RAF crew
    build_flight_deck_interior(exterior, mats)

    # Blown Perspex nose blister + bomb-aimer interior + optical panel + Vickers K nose gun
    build_nose_blister(exterior, mats)

    # --- Watertight CanopySillDeck & 7-Point Flat-Faceted Halifax Greenhouse ---
    def _x_at_z(s: float, z_target: float) -> float:
        half, top, bottom = skin(s)
        mid = 0.5 * (top + bottom)
        if z_target >= top:
            return 0.0
        if z_target <= mid:
            return half
        e = exponent(s)
        frac = max(0.0, min(1.0, (z_target - mid) / max(1e-4, top - mid)))
        sn = frac ** (e * 0.5)
        c_val = math.sqrt(max(0.0, 1.0 - sn * sn))
        return half * (c_val ** (2.0 / e))

    def _canopy_ring_7(s: float, offset: float = 0.010) -> list[tuple[float, float, float]]:
        yy = y(s)
        w, _, _ = skin(s)
        sill_z = 0.825
        t_r = max(0.0, min(1.0, (s - 3.48) / (4.44 - 3.48)))
        roof_z = 1.330 * (1.0 - t_r) + 1.342 * t_r
        sh_z = 1.260
        w_sill = w * 0.96 + offset
        w_sh = w_sill * 0.82
        w_roof = w_sill * 0.54
        return [
            (-w_sill, yy, sill_z),
            (-w_sh, yy, sh_z),
            (-w_roof, yy, roof_z - 0.012),
            (0.0, yy, roof_z),
            (w_roof, yy, roof_z - 0.012),
            (w_sh, yy, sh_z),
            (w_sill, yy, sill_z),
        ]

    # Seal cockpit side sills (s = 3.08..4.52), front nose-deck bevel corners, and aft step cleanly outside intrusion_box
    sill_verts: list[tuple[float, float, float]] = []
    sill_faces: list[tuple[int, ...]] = []
    sill_sts = [3.38, 3.48, 3.80, 4.12, 4.44, 4.52]
    for side in (-1.0, 1.0):
        base = len(sill_verts)
        for s in sill_sts:
            yy = y(s)
            w_s, _, _ = skin(s)
            w_sill = w_s * 0.96 + 0.010
            x_bot = _x_at_z(s, 0.660) - 0.002
            x_out = w_sill - 0.002
            x_in = max(0.65, w_sill - 0.032)
            sill_verts.extend([
                (side * x_bot, yy, 0.660),
                (side * x_out, yy, 0.832),
                (side * x_in, yy, 0.832),
                (side * x_in, yy, 0.740),
            ])
        for i in range(len(sill_sts) - 1):
            r0 = base + i * 4
            r1 = base + (i + 1) * 4
            for k in range(3):
                if side > 0:
                    sill_faces.append((r0 + k, r0 + k + 1, r1 + k + 1, r1 + k))
                else:
                    sill_faces.append((r0 + k, r1 + k, r1 + k + 1, r0 + k + 1))

        # Front beveled nose-deck corner wedges (s = 3.08..3.38): tucked inside Fuselage at s = 3.08
        y308, y314, y338 = y(3.08), y(3.14), y(3.38)
        x_t308 = _x_at_z(3.08, 0.900) - 0.006
        x_b308 = _x_at_z(3.08, 0.660) - 0.006
        x_b338 = _x_at_z(3.38, 0.660) - 0.002
        w338, _, _ = skin(3.38)
        x_out338 = w338 * 0.96 + 0.008
        c0 = len(sill_verts)
        sill_verts.extend([
            (side * 0.440, y308, 0.965),      # 0 inner fwd
            (side * x_t308, y308, 0.900),     # 1 outer top fwd
            (side * x_b308, y308, 0.660),     # 2 outer bot fwd
            (side * 0.460, y314, 0.965),      # 3 bevel inner corner
            (side * 0.650, y338, 0.832),      # 4 inner aft sill
            (side * x_out338, y338, 0.832),   # 5 outer top aft
            (side * x_b338, y338, 0.660),     # 6 outer bot aft
            (side * 0.650, y338, 0.740),      # 7 inner aft drop
            (side * 0.630, y308, 0.842),      # 8 inner fwd drop (> 0.830 max_z of intrusion_box)
        ])
        corner_fs = [
            (0, 1, 5, 3),
            (3, 5, 4),
            (1, 2, 6, 5),
            (0, 3, 4, 8),
            (3, 4, 7),
            (4, 7, 8),
            (0, 8, 2, 1),
        ]
        for f_idx in corner_fs:
            sill_faces.append(tuple(c0 + idx for idx in (f_idx if side > 0 else tuple(reversed(f_idx)))))

    # Aft dorsal collar closing s = 4.42..4.52
    r_aft0 = _canopy_ring_7(4.42, offset=0.008)
    y452 = y(4.52)
    _, zt452, _ = skin(4.52)
    r_aft1 = [
        (-_x_at_z(4.52, 0.825), y452, 0.825),
        (-_x_at_z(4.52, 1.260), y452, 1.260),
        (-0.34, y452, zt452 - 0.012),
        (0.0, y452, zt452),
        (0.34, y452, zt452 - 0.012),
        (_x_at_z(4.52, 1.260), y452, 1.260),
        (_x_at_z(4.52, 0.825), y452, 0.825),
    ]
    a0 = len(sill_verts)
    sill_verts.extend(r_aft0 + r_aft1)
    a1 = a0 + 7
    for k in range(6):
        sill_faces.append((a0 + k, a0 + k + 1, a1 + k + 1, a1 + k))

    sill_obj = mesh_object("CanopySillDeck", sill_verts, sill_faces, exterior, mats["airframe"],
                           smooth=False, split_angle_deg=35.0)
    set_part_tag(sill_obj, 0)

    # Single watertight 7-point flat-faceted flight-deck CanopyGlass manifold (zero 89..91 deg center gap!)
    ws_foot = [
        (-0.755, y(3.38), 0.825),    # 0 port outer cheek foot
        (-0.460, y(3.14), 0.965),    # 1 port windscreen foot
        (0.000, y(3.10), 1.035),     # 2 centerline peaked gable foot
        (0.460, y(3.14), 0.965),     # 3 stbd windscreen foot
        (0.755, y(3.38), 0.825),     # 4 stbd outer cheek foot
    ]
    canopy_sts = [3.48, 3.80, 4.12, 4.44]
    aft_rings = [_canopy_ring_7(s, offset=0.010) for s in canopy_sts]
    cg_verts: list[tuple[float, float, float]] = list(ws_foot)
    aft_idx0 = len(cg_verts)
    for r in aft_rings:
        cg_verts.extend(r)
    h0, h1, h2, h3, h4, h5, h6 = [aft_idx0 + k for k in range(7)]
    cg_faces: list[tuple[int, ...]] = [
        (0, h1, h0),
        (0, 1, h2, h1),
        (1, 2, h3, h2),
        (2, 3, h4, h3),
        (3, 4, h5, h4),
        (4, h6, h5),
    ]
    for ri in range(len(aft_rings) - 1):
        b0 = aft_idx0 + ri * 7
        b1 = aft_idx0 + (ri + 1) * 7
        for j in range(6):
            cg_faces.append((b0 + j, b0 + j + 1, b1 + j + 1, b1 + j))
    last0 = aft_idx0 + (len(aft_rings) - 1) * 7
    cg_faces.append(tuple(last0 + k for k in range(7)))
    # Side & front sill 2 cm drop skirts nesting cleanly inside CanopySillDeck
    drop_l0 = len(cg_verts)
    cg_verts.extend([(aft_rings[ri][0][0], aft_rings[ri][0][1], 0.805) for ri in range(len(aft_rings))])
    drop_r0 = len(cg_verts)
    cg_verts.extend([(aft_rings[ri][6][0], aft_rings[ri][6][1], 0.805) for ri in range(len(aft_rings))])
    for ri in range(len(aft_rings) - 1):
        b0 = aft_idx0 + ri * 7
        b1 = aft_idx0 + (ri + 1) * 7
        cg_faces.append((b0, b1, drop_l0 + ri + 1, drop_l0 + ri))
        cg_faces.append((b0 + 6, drop_r0 + ri, drop_r0 + ri + 1, b1 + 6))
    b0_sill = len(cg_verts)
    cg_verts.extend([(vx, vy, vz - 0.025) for vx, vy, vz in ws_foot])
    for k in range(4):
        cg_faces.append((k, k + 1, b0_sill + k + 1, b0_sill + k))

    mesh_object("CanopyGlass", cg_verts, cg_faces, exterior, mats["glass"],
                smooth=False, split_angle_deg=25.0)

    # Straight structural ExteriorFrame mullions & overhead skylight bars (including central EMERGENCY spine)
    frame_rings = [_canopy_ring_7(s, offset=0.014) for s in canopy_sts]
    eh = frame_rings[0]
    ef = [(p[0], p[1], p[2] + 0.004) for p in ws_foot]
    clean_tube("WindscreenFootSill", ef, 0.017, exterior, mats["frame"], sides=6)
    clean_tube("WindscreenHeaderBow", eh, 0.019, exterior, mats["frame"], sides=6)
    for pf, ph, tag, fr in (
        (ef[1], eh[2], "MullionPLTop", 0.014),
        (ef[2], eh[3], "MullionCenter", 0.015),
        (ef[3], eh[4], "MullionPRTop", 0.014),
    ):
        clean_tube(f"Windscreen{tag}", [pf, ph], fr, exterior, mats["frame"], sides=6)
    for bi, s_bow in enumerate(canopy_sts[1:], start=1):
        clean_tube(f"CanopyBow_{s_bow:.2f}", frame_rings[bi], 0.019 if s_bow == 4.44 else 0.014,
                   exterior, mats["frame"], sides=6)
    for idx_j, r_long in ((0, 0.019), (1, 0.014), (2, 0.014), (3, 0.016), (4, 0.014), (5, 0.014), (6, 0.019)):
        clean_tube(f"CanopyLong_{idx_j}", [r[idx_j] for r in frame_rings], r_long, exterior, mats["frame"], sides=6)
    # Lowered port Direct-Vision (DV) clear-vision sliding bar at t=0.36 (matching Halifax BAPC544 replica)
    t_dv = 0.36
    dv_z0 = frame_rings[0][0][2] * (1.0 - t_dv) + frame_rings[0][1][2] * t_dv
    dv_z1 = frame_rings[1][0][2] * (1.0 - t_dv) + frame_rings[1][1][2] * t_dv
    dv_x0 = frame_rings[0][0][0] * (1.0 - t_dv) + frame_rings[0][1][0] * t_dv
    dv_x1 = frame_rings[1][0][0] * (1.0 - t_dv) + frame_rings[1][1][0] * t_dv
    clean_tube("CanopyPortDVBar", [(dv_x0, y(3.48), dv_z0), (dv_x1, y(3.80), dv_z1)], 0.012, exterior, mats["frame"], sides=6)

    # Navigator, nose-quarter & rear fuselage side windows (dark recessed backing + reflective glass)
    for sign, side in ((-1, "L"), (1, "R")):
        for label, s0, s1, a0, a1 in (
            ("NoseQuarter", 2.04, 2.42, -35, -24),
            ("Navigator", 2.48, 2.96, -37, -23),
            ("Waist1", 14.96, 15.20, 6, 16),
            ("Waist2", 16.50, 16.74, 6, 16),
        ):
            def _win_pt(u, v, s0=s0, s1=s1, a0=a0, a1=a1, sign=sign, off=0.014):
                ang = (a0 + (a1 - a0) * v) if sign > 0 else 180.0 - (a0 + (a1 - a0) * v)
                return section(s0 + (s1 - s0) * u, math.radians(ang), off)

            patch(label + "Back" + side,
                  lambda u, v, f=_win_pt: f(u, v, off=0.008),
                  exterior, mats, pane="cockpit_dark", div=2, frame_r=0.0)
            patch(label + side,
                  lambda u, v, f=_win_pt: f(u, v, off=0.015),
                  exterior, mats, pane="window", div=3, frame_r=0.011)

    # Flush belly bomb-bay door seam rails (4.7..11.8)
    for angle in (225, 270, 315):
        clean_tube(
            f"BombBaySeam_{angle}",
            [section(s, math.radians(angle), 0.005) for s in (4.7, 5.6, 6.8, 8.0, 9.2, 10.5, 11.8)],
            0.008,
            exterior,
            mats["frame"],
            sides=5,
        )

    # Ventral H2S Mk III ground-mapping radar blister radome (under aft-mid belly behind bomb bay)
    # Sleek dielectric blister conforming to belly slope at s=12.75..14.65 (projects ~0.28 m below belly)
    h2s_profile = (
        (12.78, 0.14, 0.03),
        (13.00, 0.34, 0.16),
        (13.30, 0.44, 0.25),
        (13.65, 0.46, 0.28),
        (14.00, 0.43, 0.26),
        (14.32, 0.32, 0.17),
        (14.56, 0.14, 0.05),
        (14.66, 0.03, 0.01),
    )
    h2s_rings = []
    for s_h, rx_h, depth_h in h2s_profile:
        _, _, z_bot = skin(s_h)
        # Upper half of ring tucked cleanly into belly, lower half curves down to z_bot - depth_h
        ring = []
        for i in range(20):
            ang = math.tau * i / 20.0
            ca, sa = math.cos(ang), math.sin(ang)
            zz = (z_bot + 0.06) if sa >= 0.0 else (z_bot + 0.04 + depth_h * sa)
            ring.append((rx_h * ca, y(s_h), zz))
        h2s_rings.append(ring)
    loft("H2SRadome", h2s_rings, exterior, mats["radome"],
         cap_start=True, cap_end=True, split_angle_deg=50.0)
    # Bolted radome mounting flange rim along belly seam
    flange_pts = []
    for s_h, rx_h, _ in h2s_profile[1:-1]:
        _, _, z_bot = skin(s_h)
        flange_pts.append((rx_h * 1.02, y(s_h), z_bot + 0.02))
    for s_h, rx_h, _ in reversed(h2s_profile[1:-1]):
        _, _, z_bot = skin(s_h)
        flange_pts.append((-rx_h * 1.02, y(s_h), z_bot + 0.02))
    clean_tube("H2SFlange", flange_pts + flange_pts[:1], 0.014, exterior, mats["frame"], sides=6)


# ---------------------------------------------------------------------------
# Extended-Tip Mk III Wings, Tailplane, Twin D-Shaped Fins & Control Surfaces
# ---------------------------------------------------------------------------


def surface_point(surface, x: float, f: float, upper: bool):
    le, te = surface.edges(x)
    chord = le - te
    if surface is WING:
        height = -0.57 + max(0.0, abs(x) - 3.79) * 0.111
        thick = 0.211 - 0.142 * abs(x) / WING.tip_x
        camber = 0.017
    else:
        height, thick, camber = 1.04, 0.095, 0.0
    yc, yt, _ = naca_offset(camber, 0.4, thick, f)
    return (x, le - f * chord, height + (yc + (yt if upper else -yt)) * chord)


def surface_panel(name: str, surface, xs, start: float, end: float, exterior, mat, n_chord: int = 14):
    fs = [start + (end - start) * (1.0 - math.cos(math.pi * i / n_chord)) / 2.0
          for i in range(n_chord + 1)]
    loop = [(f, True) for f in fs]
    if end == 1:
        loop[-1] = (1.0 - 1e-5, True)
    loop += [(f, False) for f in reversed(fs) if 0 < f < 1]
    return loft(
        name,
        [[surface_point(surface, x, f, top) for f, top in loop] for x in xs],
        exterior,
        mat,
        split_angle_deg=38.0,
    )


def build_surfaces(exterior, mats):
    mat = mats["airframe"]
    rudder = empty("Rudder", (0.0, y(19.45), 1.04), exterior)

    for sign, side in ((-1, "L"), (1, "R")):
        for label, surface, lo, hi, split, moving, tag_id in (
            ("WingCentre", WING, 0, 0.84, 1, None, 1),
            ("WingInner", WING, 0.84, 9.62, 0.83, "Flap", 1),
            ("WingOuter", WING, 9.62, 14.92, 0.74, "Aileron", 1),
            ("WingTip", WING, 14.92, WING.tip_x, 1, None, 1),
            ("Tailplane", TAIL, 0, TAIL.tip_x, 0.51, "Elevator", 3),
        ):
            xs = [sign * x for x in span_stations(hi, 18 if hi - lo > 4 else 11, lo)]
            fixed = surface_panel(label + side, surface, xs, 0, split, exterior, mat, n_chord=14)
            set_part_tag(fixed, tag_id)
            if moving:
                # Crisp physical hinge gap (+0.006 chord fraction) prevents Z-fighting!
                node = empty(moving + side, surface_point(surface, xs[0], split, True), exterior)
                ctrl = surface_panel(moving + "Surface" + side, surface, xs, split + 0.006, 1,
                                     exterior, mat, n_chord=9)
                set_part_tag(ctrl, 5)
                parent_at(ctrl, node)

        # Under-wing streamlined flap hinge brackets along inner wing trailing spar (tag=7)
        for idx, fx in enumerate((1.95, 5.25, 6.50, 9.15)):
            px = sign * fx
            le_y, te_y = WING.edges(px)
            chord = le_y - te_y
            p_lo = surface_point(WING, px, 0.82, False)
            hinge_rings = []
            for df, rw, rh, dz in (
                (-0.08, 0.014, 0.014, 0.015),
                (-0.01, 0.040, 0.052, -0.028),
                (0.07, 0.044, 0.058, -0.040),
                (0.16, 0.032, 0.042, -0.024),
                (0.22, 0.010, 0.012, -0.005),
            ):
                cy = le_y - (0.81 + df) * chord
                cz = p_lo[2] + dz
                hinge_rings.append(ellipse_y(px, cy, cz, rw, rh, n=10))
            hf = loft(f"FlapHinge{side}{idx}", hinge_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=45.0)
            set_part_tag(hf, 7)

        # Iconic twin D-shaped trapezoidal Halifax Mk III tail fins & cleanly separated rudders
        def fin_ring(h, a, b, moving):
            hinge = 19.50 - 0.13 * max(0.0, 1.3 - abs(h - 0.85))
            # 8 mm crisp physical gap between Fin TE and Rudder LE -> zero Z-fighting!
            c, d = (max(a, hinge + 0.008), b) if moving else (a, min(b, hinge - 0.001))
            d = max(d, c + 0.004)
            width = max(0.008, min(0.105, (b - a) * 0.065)) * (0.56 if moving else 1.0)
            return [
                (
                    sign * FIN_X + width * math.sin(t),
                    y(c + (d - c) * (1.0 - math.cos(t)) / 2.0),
                    z(h),
                )
                for t in (math.tau * i / 24 for i in range(24))
            ]

        fin_obj = loft("Fin" + side, [fin_ring(*row, False) for row in FIN_STATIONS],
                       exterior, mat, split_angle_deg=36.0)
        set_part_tag(fin_obj, 4)

        rows = [r for r in FIN_STATIONS if r[2] > 19.54]
        rud_obj = loft("Rudder" + side, [fin_ring(*row, True) for row in rows],
                       exterior, mat, split_angle_deg=36.0)
        set_part_tag(rud_obj, 5)
        parent_at(rud_obj, rudder)

        # Fin-to-rudder hinge bracket fairings
        for hz in (z(-0.45), z(0.55), z(1.55)):
            box(f"FinHinge{side}_{hz:.1f}", (sign * FIN_X, y(19.48), hz),
                (0.075, 0.055, 0.024), exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# 4x Bristol Hercules XVI 14-Cylinder Sleeve-Valve Radials & Hydromatic Props
# ---------------------------------------------------------------------------


def build_engines(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        for i, (span_x, s, h) in enumerate(zip(ENGINE_X, ENGINE_S, ENGINE_Z)):
            x = sign * span_x
            tag = f"{side}{i + 1}"
            trail = 11.56 if i == 0 else 10.19
            cowl = s + 0.49

            def at(a, xx=x, hh=h):
                return (xx, y(a), hh)

            # 1. Outer nacelle & cowling loft (exact AP 1480A circular radial cowl;
            #    Spec 0136/0138: inner nacelles carry the authentic deep boat-hull belly
            #    down to Z = -1.36 m across the undercarriage bay so stowed struts/oleos
            #    and upper ~90% of the 1.50 m tyre sit inside real painted nacelle skin
            #    behind skin-cut clamshell doors rather than bolt-on fairing plates).
            if i == 0:
                inner_profile = [
                    # (s, rx, z_top, z_bot, z_mid, n_up, n_lo)
                    (cowl + 0.24, 0.540, h + 0.520, h - 0.520, h, 2.0, 2.0),
                    (cowl + 0.14, 0.570, h + 0.550, h - 0.550, h, 2.0, 2.0),
                    (cowl + 0.14, 0.722, h + 0.702, h - 0.702, h, 2.0, 2.0),
                    (cowl + 0.45, 0.742, h + 0.732, h - 0.732, h, 2.0, 2.0),
                    (cowl + 1.09, 0.729, h + 0.728, h - 0.728, h, 2.0, 2.0),
                    (cowl + 1.24, 0.678, h + 0.675, -1.230, h - 0.04, 2.0, 2.5),
                    (6.36, 0.665, h + 0.630, -1.335, h - 0.08, 2.0, 3.2),
                    (6.52, 0.660, h + 0.610, -1.358, h - 0.09, 2.0, 3.6),
                    (7.30, 0.655, h + 0.585, -1.362, h - 0.09, 2.0, 3.6),
                    (8.15, 0.650, h + 0.555, -1.362, h - 0.09, 2.0, 3.6),
                    (8.85, 0.642, h + 0.530, -1.362, h - 0.09, 2.0, 3.6),
                    (9.72, 0.632, h + 0.495, -1.345, h - 0.09, 2.0, 3.5),
                    (10.22, 0.515, h + 0.430, -1.160, h - 0.06, 2.0, 2.8),
                    (10.74, 0.390, h + 0.360, -0.880, h + 0.02, 2.0, 2.3),
                    (11.41, 0.160, h + 0.210, -0.500, h + 0.06, 2.0, 2.0),
                    (trail, 0.020, h + 0.120, -0.370, h + 0.08, 2.0, 2.0),
                ]
                nac_rings = [
                    asymmetric_nacelle_ring(x, a, zt, zb, rx, zm, n_upper=nu, n_lower=nl, n=28)
                    for a, rx, zt, zb, zm, nu, nl in inner_profile
                ]
            else:
                profile = [
                    (cowl + 0.24, 0.54, 0.52, 0.0),    # inner throat lip
                    (cowl + 0.14, 0.57, 0.55, 0.0),    # inner curve
                    (cowl + 0.14, 0.722, 0.702, 0.0),  # aft edge of bronze collector ring
                    (cowl + 0.45, 0.742, 0.732, 0.0),
                    (cowl + 1.09, 0.729, 0.728, 0.0),
                    (cowl + 1.21, 0.654, 0.675, 0.0),
                    (cowl + 1.66, 0.640, 0.620, -0.01),
                    (trail - 1.84, 0.44, 0.54, -0.02),
                    (trail - 0.85, 0.30, 0.34, 0.02),
                    (trail - 0.15, 0.16, 0.15, 0.06),
                    (trail, 0.02, 0.04, 0.08),
                ]
                nac_rings = [ellipse(x, a, h + dz, rx, rz, n=28) for a, rx, rz, dz in profile]
            nac = loft(
                "Nacelle" + tag,
                nac_rings,
                exterior,
                mats["airframe"],
                cap_start=False,
                cap_end=True,
                split_angle_deg=38.0,
            )
            set_part_tag(nac, 2)

            # 2. Iconic Bristol Hercules XVI rolled bronze/Inconel front exhaust collector ring!
            coll_profile = [
                (cowl + 0.18, 0.565, 0.545),
                (cowl + 0.04, 0.595, 0.575),
                (cowl - 0.005, 0.648, 0.628),
                (cowl + 0.03, 0.695, 0.675),
                (cowl + 0.135, 0.726, 0.706),
                (cowl + 0.175, 0.728, 0.710),
            ]
            loft(
                "CollectorRing" + tag,
                [ellipse(x, a, h, rx, rz, n=28) for a, rx, rz in coll_profile],
                exterior,
                mats["collector_bronze"],
                cap_start=False,
                cap_end=False,
                split_angle_deg=44.0,
            )

            # Dark inner firewall baffle disc behind cylinders (zero see-through!)
            cylinder("CowlBaffle" + tag, at(cowl + 0.40), 0.58, 0.035,
                     exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=18)

            # 3. 14-Cylinder Twin-Row Sleeve-Valve Bristol Hercules XVI Radial Engine
            # Sculpted conical cast-alloy reduction-gear nose housing extending cleanly from
            # the front crankcase forward to meet the Hydromatic propeller hub (eliminating
            # the exposed bare silver propeller shaft gap).
            loft(
                "HerculesNoseCase" + tag,
                [
                    ellipse(x, a, h, r, r, 18)
                    for a, r in (
                        (s + 0.145, 0.168),
                        (s + 0.175, 0.182),
                        (s + 0.255, 0.205),
                        (cowl - 0.03, 0.228),
                        (cowl + 0.08, 0.258),
                        (cowl + 0.22, 0.285),
                    )
                ],
                exterior,
                mats["engine_grey"],
                cap_start=True,
                cap_end=True,
                split_angle_deg=42.0,
            )
            cylinder("HerculesNoseCollar" + tag, at(s + 0.165), 0.188, 0.028,
                     exterior, mats["hot_steel"], axis=(0, 1, 0), vertices=16)
            cylinder("HerculesIgnitionRing" + tag, at(cowl + 0.18), 0.255, 0.026,
                     exterior, mats["metal_strut"], axis=(0, 1, 0), vertices=16)

            # Front row (7 sleeve-valve cylinders: finned dark-iron barrels + flat-topped alloy heads)
            for j in range(7):
                a = math.pi * 0.5 + math.tau * j / 7.0
                u, v = math.cos(a), math.sin(a)
                cylinder_between(
                    f"HerculesCylF{tag}_{j}",
                    at(cowl + 0.21, x + 0.19 * u, h + 0.19 * v),
                    at(cowl + 0.22, x + 0.49 * u, h + 0.48 * v),
                    0.070,
                    exterior,
                    mats["engine_iron"],
                    vertices=8,
                )
                cylinder_between(
                    f"HerculesHeadF{tag}_{j}",
                    at(cowl + 0.21, x + 0.46 * u, h + 0.45 * v),
                    at(cowl + 0.22, x + 0.545 * u, h + 0.535 * v),
                    0.078,
                    exterior,
                    mats["metal_strut"],
                    vertices=8,
                )
            # Staggered rear row (7 sleeve-valve cylinders, half-pitch offset)
            for j in range(7):
                a = math.pi * 0.5 + math.tau * (j + 0.5) / 7.0
                u, v = math.cos(a), math.sin(a)
                cylinder_between(
                    f"HerculesCylR{tag}_{j}",
                    at(cowl + 0.31, x + 0.19 * u, h + 0.19 * v),
                    at(cowl + 0.32, x + 0.52 * u, h + 0.51 * v),
                    0.068,
                    exterior,
                    mats["engine_iron"],
                    vertices=7,
                )

            # 4. Articulated Cooling Gills around rear trailing lip of Hercules cowling (cowl+1.09..1.25)
            for gi in range(14):
                ang = math.tau * gi / 14.0 + math.pi / 14.0
                # Skip top wing-junction center and bottom oil-cooler scoop slot
                if abs(math.sin(ang) - 1.0) < 0.07 or (math.sin(ang) < -0.78):
                    continue
                ca, sa = math.cos(ang), math.sin(ang)
                gx = x + 0.706 * ca
                gz = h + 0.706 * sa
                box(
                    f"CoolingGill{tag}_{gi}",
                    (gx + 0.006 * ca, y(cowl + 1.15), gz + 0.006 * sa),
                    (0.014, 0.17, 0.155),
                    exterior,
                    mats["hot_steel"],
                    rotation=(0.0, -ang, 0.0),
                )

            # 5. Under-Cowling Oil Cooler & Carburetor Air Intake Scoop + Honeycomb Core
            oil_scoop = loft(
                "OilCooler" + tag,
                [
                    ellipse(x, cowl + d, h - dz, w, r, n=18)
                    for d, dz, w, r in (
                        (0.28, 0.64, 0.22, 0.14),
                        (0.48, 0.76, 0.35, 0.23),
                        (1.00, 0.71, 0.29, 0.19),
                        (1.48, 0.57, 0.10, 0.10),
                        (1.72, 0.52, 0.025, 0.02),
                    )
                ],
                exterior,
                mats["airframe"],
                split_angle_deg=42.0,
            )
            set_part_tag(oil_scoop, 2)
            # Rolled metal intake lip, dark honeycomb radiator matrix & splitter vane
            loft(
                "OilCoolerLip" + tag,
                [
                    ellipse(x, cowl + 0.27, h - 0.645, 0.215, 0.138, 16),
                    ellipse(x, cowl + 0.31, h - 0.665, 0.235, 0.150, 16),
                ],
                exterior,
                mats["metal_hub"],
                cap_start=False,
                cap_end=False,
                split_angle_deg=42.0,
            )
            cylinder("OilCoolerCore" + tag, (x, y(cowl + 0.32), h - 0.655), 0.145, 0.05,
                     exterior, mats["radiator_core"], axis=(0, 1, 0), vertices=14)
            box("OilCoolerVane" + tag, (x, y(cowl + 0.30), h - 0.655),
                (0.36, 0.08, 0.016), exterior, mats["metal_strut"])

            # 6. Iconic Halifax B Mk III Flame-Damping Exhaust Shrouds (Outboard & Inboard Flanks!)
            for f_side, f_tag in ((sign, "Out"), (-sign, "In")):
                clean_tube(
                    f"ExhaustShroud{tag}{f_tag}",
                    [
                        at(cowl + 0.66, x + f_side * 0.64, h - 0.23),
                        at(cowl + 0.98, x + f_side * 0.72, h - 0.27),
                        at(cowl + 1.42, x + f_side * 0.68, h - 0.29),
                        at(cowl + 1.84, x + f_side * 0.58, h - 0.25),
                    ],
                    0.068,
                    exterior,
                    mats["exhaust"],
                    sides=8,
                )
                # Dark open aft exhaust bore mouth + flame-damper cooling shroud fin
                cylinder(
                    f"ExhaustBore{tag}{f_tag}",
                    at(cowl + 1.86, x + f_side * 0.575, h - 0.248),
                    0.048,
                    0.04,
                    exterior,
                    mats["exhaust_bore"],
                    axis=(0, 1, 0),
                    vertices=8,
                )
                box(
                    f"ExhaustShield{tag}{f_tag}",
                    at(cowl + 1.32, x + f_side * 0.725, h - 0.22),
                    (0.022, 0.88, 0.095),
                    exterior,
                    mats["hot_steel"],
                )

            # 7. 3-Blade de Havilland Hydromatic Propeller (Matte-Black Dome Hub + Twisted Blades + Yellow Tips)
            prop = empty("Propeller" + tag, at(s), exterior)

            # Compact matte-black de Havilland Hydromatic spider hub & bullet dome
            # meeting HerculesNoseCase directly behind the blade roots (no bare silver shaft;
            # NO "Blades" in name -> stays in silhouette matching AP 1480A tip!).
            hub_dome = loft(
                "PropellerHub" + tag,
                [
                    ellipse(x, s + d, h, r, r, 18)
                    for d, r in (
                        (-0.170, 0.038),
                        (-0.142, 0.105),
                        (-0.095, 0.155),
                        (-0.030, 0.186),
                        (0.040, 0.194),
                        (0.115, 0.186),
                        (0.140, 0.170),
                    )
                ],
                exterior,
                mats["prop_blade"],
                split_angle_deg=44.0,
            )
            parent_at(hub_dome, prop)

            # 3 broad twisted airfoil blades with machined root cuffs & 4-inch RAF Trainer Yellow tips
            blade_sec = (
                (-0.50, 0.00), (-0.34, 0.42), (-0.08, 0.50), (0.22, 0.40), (0.46, 0.14),
                (0.50, 0.00), (0.44, -0.14), (0.14, -0.34), (-0.18, -0.38), (-0.40, -0.28),
            )
            blade_stations = (
                (0.14, 0.135, 48.0, 0.064),
                (0.38, 0.215, 41.0, 0.052),
                (0.75, 0.275, 34.0, 0.042),
                (1.18, 0.265, 27.0, 0.035),
                (1.56, 0.215, 22.0, 0.026),
                (1.81, 0.155, 19.0, 0.019),
                (1.92, 0.100, 17.5, 0.014),
                (PROP_RADIUS, 0.032, 16.0, 0.009),
            )
            blade_meshes = []
            cuff_meshes = []
            for j in range(3):
                theta = math.pi * 0.5 + j * math.tau / 3.0
                rx, rz = math.cos(theta), math.sin(theta)
                tx, tz = -rz, rx
                b_rings = []
                for r, chord, pitch_deg, thick in blade_stations:
                    a = math.radians(pitch_deg)
                    cx = x + rx * r
                    cz = h + rz * r
                    cdir = (tx * math.cos(a), math.sin(a), tz * math.cos(a))
                    hdir = (-tx * math.sin(a), math.cos(a), -tz * math.sin(a))
                    b_rings.append([
                        (
                            cx + cdir[0] * chord * sc + hdir[0] * thick * sh,
                            y(s) + cdir[1] * chord * sc + hdir[1] * thick * sh,
                            cz + cdir[2] * chord * sc + hdir[2] * thick * sh,
                        )
                        for sc, sh in blade_sec
                    ])
                blade = loft(
                    f"PropellerBlades{tag}_{j}",
                    b_rings,
                    exterior,
                    mats["prop_blade"],
                    cap_start=True,
                    cap_end=True,
                    split_angle_deg=48.0,
                )
                blade.data.materials.append(mats["yellow_tip"])
                for poly in blade.data.polygons:
                    pc = poly.center
                    if math.hypot(pc.x - x, pc.z - h) > 1.81:
                        poly.material_index = 1
                blade_meshes.append(blade)

                cuff = cylinder_between(
                    f"PropellerBladesCuff{tag}_{j}",
                    (x + rx * 0.14, y(s), h + rz * 0.14),
                    (x + rx * 0.25, y(s), h + rz * 0.25),
                    0.062,
                    exterior,
                    mats["hot_steel"],
                    vertices=10,
                )
                cuff_meshes.append(cuff)

            joined_blades = join_meshes("PropellerBlades" + tag, blade_meshes, exterior)
            parent_at(joined_blades, prop)
            joined_cuffs = join_meshes("PropellerBladesCuffs" + tag, cuff_meshes, exterior)
            parent_at(joined_cuffs, prop)


# ---------------------------------------------------------------------------
# Articulated Messier Twin-Strut Main Gear & Fixed Tailwheel (Exact Contacts!)
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    # --- 1. Twin-Strut Messier Aft-Folding Main Undercarriage (GearMainL, GearMainR) ---
    for tag, x, side_sign in (("MainL", -ENGINE_X[0], -1.0), ("MainR", ENGINE_X[0], 1.0)):
        yy = y(MAIN_S)
        top = -0.73
        radius = 0.73
        width = 0.37
        axle = MAIN_Z + radius  # -2.760 -> tyre bottom at EXACT -3.490 m!
        node = empty("Gear" + tag, (x, yy, top), exterior)

        # Recessed dark wheel-well cavity liner inside inner nacelle (static, strictly inside contour)
        box(f"NacelleWell{tag}", (x, yy - 0.55, top - 0.08), (0.86, 1.85, 0.14), exterior, mats["exhaust_bore"])

        strut_parts = []
        chrome_parts = []
        hub_parts = []
        dark_parts = []

        # Upper trunnion cross-beam + twin Messier upper hydraulic oleo cylinders + gland collars
        strut_parts.append(cylinder(f"GearTrunnion{tag}", (x, y(MAIN_S - 0.28), top),
                                    0.072, 0.72, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12))
        strut_parts.append(cylinder(f"GearCrossBeam{tag}", (x, y(MAIN_S - 0.14), -1.82),
                                    0.044, 0.56, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))

        for delta in (-0.27, 0.27):
            # Upper Messier oleo casing
            p_top = (x + delta, y(MAIN_S - 0.28), top)
            p_mid = (x + delta * 0.86, y(MAIN_S - 0.11), -1.94)
            p_bot = (x + delta * 0.76, yy, axle)
            strut_parts.append(cylinder_between(f"GearOleo{tag}_{delta:+.2f}", p_top, p_mid,
                                                0.082, exterior, mats["metal_strut"], vertices=14))
            hub_parts.append(cylinder(f"GearCollar{tag}_{delta:+.2f}", p_mid, 0.100, 0.095,
                                      exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=12))
            # Polished chrome lower oleo piston
            chrome_parts.append(cylinder_between(f"GearPiston{tag}_{delta:+.2f}", p_mid, p_bot,
                                                 0.056, exterior, mats["chrome"], vertices=12))
            # Diagonal aft folding retraction drag strut from rear nacelle mount to mid-oleo!
            strut_parts.append(cylinder_between(
                f"GearRetractStrut{tag}_{delta:+.2f}",
                (x + delta * 0.90, yy - 1.18, top - 0.05),
                (x + delta * 0.86, y(MAIN_S - 0.11), -1.86),
                0.042,
                exterior,
                mats["metal_strut"],
                vertices=10,
            ))

        # Diagonal X-brace between the two Messier legs + hinged aft scissor torque links
        strut_parts.append(cylinder_between(
            f"GearDiagBrace{tag}",
            (x - 0.25, y(MAIN_S - 0.24), -1.02),
            (x + 0.23, y(MAIN_S - 0.12), -1.82),
            0.026,
            exterior,
            mats["metal_strut"],
            vertices=8,
        ))
        knee = (x + 0.22, yy - 0.34, -2.32)
        strut_parts.append(cylinder_between(f"GearScissorUp{tag}", (x + 0.22, y(MAIN_S - 0.14), -1.98), knee,
                                            0.022, exterior, mats["metal_strut"], vertices=8))
        strut_parts.append(cylinder_between(f"GearScissorLo{tag}", knee, (x + 0.21, yy - 0.04, -2.66),
                                            0.022, exterior, mats["metal_strut"], vertices=8))
        hub_parts.append(cylinder(f"GearScissorPin{tag}", knee, 0.028, 0.08,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=8))

        # Flexible hydraulic brake line routed cleanly down the inboard Messier leg
        dark_parts.append(clean_tube(
            f"GearBrakeLine{tag}",
            [
                (x - side_sign * 0.30, y(MAIN_S - 0.24), -0.92),
                (x - side_sign * 0.31, y(MAIN_S - 0.18), -1.65),
                (x - side_sign * 0.31, yy - 0.14, -2.18),
                (x - side_sign * 0.26, yy - 0.10, -2.55),
                (x - side_sign * 0.22, yy - 0.02, axle),
            ],
            0.013,
            exterior,
            mats["dark"],
            sides=6,
        ))

        # Axle beam, spoked/bolted cast hub, hub cap & brake drum
        hub_parts.append(cylinder(f"GearAxle{tag}", (x, yy, axle), 0.068, width * 1.38,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14))
        hub_parts.append(cylinder(f"GearHub{tag}", (x, yy, axle), radius * 0.52, width * 0.94,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=22))
        strut_parts.append(cylinder(f"GearHubCap{tag}", (x, yy, axle), radius * 0.23, width * 1.08,
                                    exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=14))
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                dark_parts.append(cylinder(
                    f"GearBolt{tag}_{bi}_{fs:+.0f}",
                    (x + fs * width * 0.48, yy + 0.25 * math.cos(ba), axle + 0.25 * math.sin(ba)),
                    0.020, 0.024, exterior, mats["dark"], axis=(1, 0, 0), vertices=6,
                ))

        # Contoured Dunlop main tyre (exact radius 0.73 m -> bottom sits at exact -3.490 m!)
        tyre = contoured_tyre(f"GearTyre{tag}", (x, yy, axle), radius, width,
                              exterior, mats["tire"], radial_seg=28)

        # Twin open hinged inner-nacelle wheel-well bay doors (Night outside, RAF Grey-Green inside!)
        door_meshes = []
        for ds, dlbl in ((-1.0, "In"), (1.0, "Out")):
            door = box(
                f"GearBayDoor{tag}{dlbl}",
                (x + ds * 0.46, yy - 0.52, top - 0.36),
                (0.026, 1.80, 0.44),
                exterior,
                mats["airframe"],
                rotation=(0.0, ds * math.radians(-8.0), 0.0),
            )
            set_part_tag(door, 6)
            door_meshes.append(door)

        parent_at(maybe_join(f"GearStruts{tag}", strut_parts, exterior), node)
        parent_at(maybe_join(f"GearChrome{tag}", chrome_parts, exterior), node)
        parent_at(maybe_join(f"GearHubs{tag}", hub_parts, exterior), node)
        parent_at(maybe_join(f"GearDetail{tag}", dark_parts, exterior), node)
        parent_at(tyre, node)
        parent_at(maybe_join(f"GearDoors{tag}", door_meshes, exterior), node)

    # --- 2. Fixed/Castoring Tailwheel (GearTail, exact contact at -1.780 m!) ---
    ty = y(TAIL_S)
    t_top = -0.35
    t_rad = 0.26
    t_wid = 0.19
    t_axle = TAIL_CONTACT_Z + t_rad  # -1.520 -> bottom at EXACT -1.780 m!
    tail_node = empty("GearTail", (0.0, ty, t_top), exterior)

    t_struts = []
    t_chrome = []
    t_hubs = []

    t_struts.append(cylinder_between("GearStrutTail", (0.0, ty + 0.14, t_top), (0.0, ty + 0.06, -1.04),
                                     0.056, exterior, mats["metal_strut"], vertices=12))
    t_hubs.append(cylinder("GearCollarTail", (0.0, ty + 0.06, -1.04), 0.072, 0.07,
                           exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=10))
    t_chrome.append(cylinder_between("GearPistonTail", (0.0, ty + 0.06, -1.04), (0.0, ty + 0.02, -1.26),
                                     0.040, exterior, mats["chrome"], vertices=10))
    # Forged twin-arm tailwheel fork straddling tyre + diagonal forward brace + scissor link
    t_struts.append(box("GearTailCrown", (0.0, ty + 0.01, -1.26), (0.26, 0.09, 0.055),
                        exterior, mats["metal_strut"]))
    for fx in (-0.125, 0.125):
        t_struts.append(cylinder_between(f"GearTailFork_{fx:+.2f}", (fx, ty + 0.01, -1.26),
                                         (fx, ty, t_axle), 0.024, exterior, mats["metal_strut"], vertices=8))
    t_struts.append(cylinder_between("GearTailBrace", (0.0, ty + 0.52, t_top - 0.04),
                                     (0.0, ty + 0.08, -0.96), 0.028, exterior, mats["metal_strut"], vertices=8))
    t_hubs.append(cylinder("GearTailAxle", (0.0, ty, t_axle), 0.030, 0.28,
                           exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=10))
    t_hubs.append(cylinder("GearHubTail", (0.0, ty, t_axle), t_rad * 0.54, t_wid * 0.96,
                           exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=16))
    t_struts.append(cylinder("GearHubCapTail", (0.0, ty, t_axle), t_rad * 0.25, t_wid * 1.10,
                             exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))

    t_tyre = contoured_tyre("GearTyreTail", (0.0, ty, t_axle), t_rad, t_wid,
                            exterior, mats["tire"], radial_seg=24)

    parent_at(maybe_join("GearStrutsTail", t_struts, exterior), tail_node)
    parent_at(maybe_join("GearChromeTail", t_chrome, exterior), tail_node)
    parent_at(maybe_join("GearHubsTail", t_hubs, exterior), tail_node)
    parent_at(t_tyre, tail_node)


# ---------------------------------------------------------------------------
# Boulton Paul Type A Dorsal & Type E Tail 4-Gun Turrets, Astrodome & Details
# ---------------------------------------------------------------------------


def build_quad_browning_guns(prefix: str, s0: float, s1: float, h0: float, h1: float,
                             spread: float, exterior, mats):
    """4x .303 Browning Mk II machine guns (twin pairs left & right) with breeches,
    cooling jackets, barrels & flash hiders.
    """
    p_dir = Vector((0.0, y(s1) - y(s0), z(h1) - z(h0)))
    length = p_dir.length
    u_dir = p_dir.normalized()
    for idx, x in enumerate((-spread, -spread * 0.80, spread * 0.80, spread)):
        p0 = Vector((x, y(s0), z(h0)))
        p_breech = p0 - u_dir * 0.14
        p_jkt = p0 + u_dir * (length * 0.42)
        p1 = p0 + u_dir * length
        cylinder_between(f"{prefix}Breech{idx}", tuple(p_breech), tuple(p0 + u_dir * 0.04),
                         0.032, exterior, mats["gun_metal"], vertices=7)
        cylinder_between(f"{prefix}Jacket{idx}", tuple(p0), tuple(p_jkt),
                         0.023, exterior, mats["gun_metal"], vertices=7)
        cylinder_between(f"{prefix}Barrel{idx}", tuple(p_jkt - u_dir * 0.02), tuple(p1),
                         0.015, exterior, mats["gun_metal"], vertices=7)


def build_turrets_and_details(exterior, mats):
    # 1. Navigator's Blown Perspex Astrodome (s=4.86)
    astro_rings = [
        [(0.24 * w * math.cos(a), y(4.86) + 0.38 * w * math.sin(a), z(0.63) + h * 0.25)
         for a in (i * math.tau / 24 for i in range(24))]
        for h, w in ((0.0, 1.0), (0.28, 0.99), (0.60, 0.92), (0.84, 0.76), (0.97, 0.50), (1.0, 0.16))
    ]
    loft("Astrodome", astro_rings, exterior, mats["glass"], split_angle_deg=52.0)
    clean_tube("AstrodomeSill", astro_rings[0] + astro_rings[0][:1], 0.020, exterior, mats["frame"], sides=6)
    cylinder("AstrodomeInnerRing", (0.0, y(4.86), z(0.65)), 0.19, 0.03,
             exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=14)

    # 2. Boulton Paul Type A 4-Gun Dorsal Turret (s=11.57, exact blueprint silhouette!)
    dorsal_rings = [
        [(0.57 * w * math.cos(a), y(11.57) + 0.58 * w * math.sin(a), z(0.62) + h * 0.505)
         for a in (i * math.tau / 28 for i in range(28))]
        for h, w in ((0.0, 1.0), (0.26, 1.0), (0.59, 0.98), (0.82, 0.89), (0.96, 0.72), (1.0, 0.42))
    ]
    loft("DorsalTurret", dorsal_rings, exterior, mats["glass"], split_angle_deg=50.0)
    clean_tube("DorsalTurretSill", dorsal_rings[0] + dorsal_rings[0][:1], 0.026, exterior, mats["frame"], sides=6)
    clean_tube("DorsalTurretMidRing", dorsal_rings[2] + dorsal_rings[2][:1], 0.015, exterior, mats["frame"], sides=6)
    for i in (0, 5, 9, 14, 19, 23):
        clean_tube(f"DorsalTurretBow{i}", [ring[i] for ring in dorsal_rings], 0.015, exterior, mats["frame"], sides=6)
    # Cast metallic turret base collar + interior cradle, ammo cans & seated gunner silhouette
    cylinder("DorsalTurretBase", (0.0, y(11.57), z(0.66)), 0.575, 0.10,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=24)
    box("DorsalTurretCradle", (0.0, y(11.56), z(0.78)), (0.56, 0.34, 0.28), exterior, mats["cockpit_dark"])
    cylinder("DorsalGunnerHead", (0.0, y(11.62), z(0.98)), 0.088, 0.17,
             exterior, mats["leather"], axis=(0, 0, 1), vertices=10)
    build_quad_browning_guns("Dorsal", 11.31, 10.64, 0.81, 0.72, 0.39, exterior, mats)

    # 3. Boulton Paul Type E 4-Gun Rear Tail Turret (s=20.67..21.79, exact AP 1480A silhouette!)
    tail_rings = [
        ellipse(0.0, s, z(mid), rx, rz, n=28)
        for s, mid, rx, rz in (
            (20.67, -0.225, 0.490, 0.640),
            (20.95, -0.095, 0.478, 0.750),
            (21.22, -0.035, 0.436, 0.790),
            (21.48, -0.025, 0.375, 0.758),
            (21.66, -0.020, 0.275, 0.620),
            (21.74,  0.035, 0.145, 0.420),
            (21.785, 0.100, 0.016, 0.095),
        )
    ]
    loft("TailTurret", tail_rings, exterior, mats["glass"], split_angle_deg=50.0)
    clean_tube("TailTurretCollar", tail_rings[0] + tail_rings[0][:1], 0.022, exterior, mats["frame"], sides=6)
    clean_tube("TailTurretMidHoop", tail_rings[3] + tail_rings[3][:1], 0.014, exterior, mats["frame"], sides=6)
    for i in (0, 4, 7, 11, 14, 18, 21, 25):
        clean_tube(f"TailTurretBow{i}", [ring[i] for ring in tail_rings], 0.015, exterior, mats["frame"], sides=6)
    # Interior armoured tail-turret cradle & gunner silhouette
    box("TailTurretCradle", (0.0, y(21.08), z(-0.18)), (0.48, 0.38, 0.56), exterior, mats["cockpit_dark"])
    cylinder("TailGunnerHead", (0.0, y(21.14), z(0.24)), 0.088, 0.17,
             exterior, mats["leather"], axis=(0, 0, 1), vertices=10)
    build_quad_browning_guns("Tail", 21.26, LENGTH, -0.22, -0.32, 0.37, exterior, mats)

    # 4. Dorsal DF Loop Fairing, Radio Aerial Mast, Tensioned Wires, Pitot & Nav Lights
    # Route aerial wires, mast, and DF loop fairing to ExteriorHardware* (Spec 0140 outline hygiene).
    # Streamlined DF loop teardrop housing on upper spine aft of astrodome (AP 1480A s ~ 7.00 m).
    cylinder("ExteriorHardwareDFLoopBase", (0.0, y(7.00), 1.38), 0.065, 0.14, exterior, mats["metal_strut"], vertices=10)
    loft(
        "ExteriorHardwareDFLoop",
        [
            ellipse(0.0, s_d, 1.48, r, r * 0.52, 14)
            for s_d, r in ((6.70, 0.015), (6.90, 0.145), (7.10, 0.155), (7.36, 0.018))
        ],
        exterior,
        mats["metal_hub"],
        split_angle_deg=44.0,
    )

    # Dorsal HF radio aerial mast + twin tensioned wires to the twin D-shaped fins
    mast_top = (0.0, y(8.45), 1.72)
    cylinder_between("ExteriorHardwareMast", (0.0, y(8.50), 1.35), mast_top, 0.018, exterior, mats["metal_strut"], vertices=8)
    wire_parts = []
    for sx, side in ((-1.0, "L"), (1.0, "R")):
        wire_parts.append(clean_tube(
            f"AntennaWire{side}",
            [mast_top, (sx * 2.15, y(14.0), 1.98), (sx * FIN_X, y(19.05), z(1.82))],
            0.0045,
            exterior,
            mats["dark"],
            sides=5,
        ))
    join_meshes("ExteriorHardwareWire", wire_parts, exterior)

    # Nose-side pitot head (port forward fuselage below windscreen, inside silhouette!)
    cylinder_between("PitotStrutL", (-0.70, y(2.45), -0.62), (-0.84, y(2.42), -0.64),
                     0.011, exterior, mats["metal_hub"], vertices=6)
    cylinder_between("PitotTubeL", (-0.84, y(2.50), -0.64), (-0.84, y(2.12), -0.64),
                     0.0085, exterior, mats["chrome"], vertices=6)

    # Wingtip navigation lights (sleek faired lenses tucked cleanly inside rounded Mk III tips!)
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * 15.76
        tle, _ = WING.edges(tx)
        tz = -0.57 + (15.76 - 3.79) * 0.111
        cylinder(f"NavLight{side}", (tx, tle - 0.06, tz), 0.018, 0.044,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    cylinder("TailLight", (0.0, y(21.74), z(0.46)), 0.020, 0.032,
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
        print(f"[halifax-b3] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        # Offset +20.0 m keeps all coordinates strictly positive across the 31.75 m span!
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
    paint_path = str(texture_dir / "halifax_paint_albedo.png")
    normal_path = str(texture_dir / "halifax_camo_normal.png")
    orm_path = str(texture_dir / "halifax_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.18, 0.20, 0.14, 1.0]),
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
        material("airframe", (0.20, 0.22, 0.15), roughness=0.68, metallic=0.05)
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
        "metal_strut": material("metal_strut", (0.22, 0.24, 0.25), roughness=0.48, metallic=0.58),
        "metal_hub": material("metal_hub", (0.48, 0.50, 0.52), roughness=0.32, metallic=0.80),
        "chrome": material("chrome", (0.82, 0.84, 0.86), roughness=0.11, metallic=0.96),
        "engine_grey": material("engine_grey", (0.20, 0.22, 0.24), roughness=0.44, metallic=0.55),
        "engine_iron": material("engine_iron", (0.042, 0.044, 0.048), roughness=0.58, metallic=0.72),
        # Signature heat-tinted Bristol Hercules rolled front bronze/Inconel exhaust collector ring!
        "collector_bronze": material("collector_bronze", (0.22, 0.145, 0.100), roughness=0.40, metallic=0.82),
        "hot_steel": material("hot_steel", (0.115, 0.082, 0.068), roughness=0.48, metallic=0.76),
        "exhaust": material("exhaust", (0.088, 0.062, 0.048), roughness=0.66, metallic=0.46),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "radiator_core": material("radiator_core", (0.042, 0.044, 0.040), roughness=0.68, metallic=0.44),
        "gun_metal": material("gun_metal", (0.058, 0.062, 0.068), roughness=0.36, metallic=0.84),
        "prop_blade": material("prop_blade", (0.020, 0.021, 0.022), roughness=0.42, metallic=0.14),
        "yellow_tip": material("yellow_tip", (0.76, 0.56, 0.10), roughness=0.44, metallic=0.04),
        "frame": material("frame", (0.042, 0.046, 0.042), roughness=0.58, metallic=0.22),
        "radome": material("radome", (0.026, 0.028, 0.030), roughness=0.76, metallic=0.04),
        "dark": material("dark", (0.022, 0.023, 0.025), roughness=0.74, metallic=0.16),
        "tire": material("tire", (0.026, 0.026, 0.028), roughness=0.88, metallic=0.0),
        "window": material("window", (0.028, 0.048, 0.060), roughness=0.16, metallic=0.14, alpha=0.76, double_sided=True),
        "glass": material("perspex", (0.30, 0.44, 0.50), roughness=0.06, metallic=0.08, alpha=0.28, double_sided=True),
        "glass_clear": material("optical_glass", (0.38, 0.52, 0.56), roughness=0.04, metallic=0.10, alpha=0.22, double_sided=True),
        "interior": material("interior", (0.072, 0.092, 0.064), roughness=0.76, metallic=0.08, double_sided=True),
        "cockpit_dark": material("cockpit_dark", (0.016, 0.017, 0.018), roughness=0.82, metallic=0.06, double_sided=True),
        "leather": material("leather", (0.095, 0.044, 0.024), roughness=0.64, metallic=0.02),
        "pilot_jacket": material("pilot_jacket", (0.105, 0.056, 0.034), roughness=0.72, metallic=0.0),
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
        if obj.name.startswith(("Propeller", "Gear", "FlapL", "FlapR", "Aileron", "Rudder", "Elevator", "ExteriorHardware"))
        for part in descendants(obj)
    }

    groups = [
        ("ExteriorSkin", mats["airframe"]),
        ("ExteriorGlass", mats["glass"]),
        ("ExteriorOpticalGlass", mats["glass_clear"]),
        ("ExteriorWindow", mats["window"]),
        ("ExteriorFrame", mats["frame"]),
        ("ExteriorRadome", mats["radome"]),
        ("ExteriorMetalStrut", mats["metal_strut"]),
        ("ExteriorMetalHub", mats["metal_hub"]),
        ("ExteriorChrome", mats["chrome"]),
        ("ExteriorEngineGrey", mats["engine_grey"]),
        ("ExteriorEngineIron", mats["engine_iron"]),
        ("ExteriorCollectorBronze", mats["collector_bronze"]),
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
            "Fuselage", "Wing", "Tailplane", "Fin", "Rudder", "Nacelle", "OilCooler",
            "PerspexNose", "DorsalTurret", "TailTurret", "H2SRadome", "GearTyre",
        )):
            continue
        coords = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        print(f"BOUNDS {obj.name} XYZ: " + " / ".join(
            f"{min(p[i] for p in coords):.3f}..{max(p[i] for p in coords):.3f}"
            for i in range(3)
        ))


def _extract_islands_by_bbox(src, pred, new_name, exterior):
    """Move connected face islands matching `pred(mn, mx)` out of `src` into a new single-material mesh."""
    if src is None or src.type != "MESH" or not src.data.polygons:
        return None
    bm = bmesh.new()
    bm.from_mesh(src.data)
    mw = src.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)
    seen = set()
    keep_idx = set()
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        if f in seen:
            continue
        st = [f]
        seen.add(f)
        comp = []
        while st:
            cur = st.pop()
            comp.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if lf not in seen:
                        seen.add(lf)
                        st.append(lf)
        vs = [v.co for fc in comp for v in fc.verts]
        mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
        mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
        if pred(mn, mx):
            keep_idx.update(fc.index for fc in comp)
    if not keep_idx:
        bm.free()
        return None

    bm_ext = bmesh.new()
    bm_ext.from_mesh(src.data)
    bm_ext.transform(mw)
    bm_ext.faces.ensure_lookup_table()
    drop_ext = [f for f in bm_ext.faces if f.index not in keep_idx]
    if drop_ext:
        bmesh.ops.delete(bm_ext, geom=drop_ext, context="FACES")
    orph_ext = [v for v in bm_ext.verts if not v.link_faces]
    if orph_ext:
        bmesh.ops.delete(bm_ext, geom=orph_ext, context="VERTS")
    me_ext = bpy.data.meshes.new(new_name)
    bm_ext.to_mesh(me_ext)
    bm_ext.free()
    me_ext.update()
    obj_ext = bpy.data.objects.new(new_name, me_ext)
    exterior.objects.link(obj_ext)
    for m in src.data.materials:
        obj_ext.data.materials.append(m)
    for poly in me_ext.polygons:
        poly.use_smooth = True
    assign_fast_uvs([obj_ext])

    drop_src = [f for f in bm.faces if f.index in keep_idx]
    bmesh.ops.delete(bm, geom=drop_src, context="FACES")
    orph_src = [v for v in bm.verts if not v.link_faces]
    if orph_src:
        bmesh.ops.delete(bm, geom=orph_src, context="VERTS")
    bm.transform(mwi)
    bm.to_mesh(src.data)
    bm.free()
    src.data.update()
    return obj_ext


def _turret_empty(name, location, exterior, parent=None, rot=(0.0, 0.0, 0.0)):
    from mathutils import Matrix
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.25
    obj.location = location
    obj.rotation_euler = rot
    exterior.objects.link(obj)
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
    bpy.context.view_layer.update()
    return obj


def _attach_local(obj, parent):
    from mathutils import Matrix
    if obj is None:
        return
    bpy.context.view_layer.update()
    local_xf = parent.matrix_world.inverted() @ obj.matrix_world
    obj.data.transform(local_xf)
    obj.data.update()
    obj.parent = parent
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()


def articulate_exterior_turrets(exterior):
    """Split Halifax Series IA Perspex nose Vickers K, Boulton Paul Type A dorsal,
    Boulton Paul Type E tail & bomb-aimer blister into Spec 0095/0102 contract nodes,
    preserving flight-deck cockpit cutaways & 4K airframe UVs.
    """
    if bpy.data.objects.get("ExteriorHideCap_nose") is not None:
        hide_tail = bpy.data.objects.get("ExteriorHideCap_tail")
        g_tail_lens = bpy.data.objects.get("ExteriorTailLens")
        if hide_tail is not None and g_tail_lens is not None and g_tail_lens.parent is not hide_tail:
            _attach_local(g_tail_lens, hide_tail)
        return
    g_glass = bpy.data.objects.get("ExteriorGlass")
    g_opt = bpy.data.objects.get("ExteriorOpticalGlass")
    g_frame = bpy.data.objects.get("ExteriorFrame")
    g_gun = bpy.data.objects.get("ExteriorGunMetal")
    g_dark = bpy.data.objects.get("ExteriorCockpitDark")
    g_leath = bpy.data.objects.get("ExteriorLeather")
    g_strut = bpy.data.objects.get("ExteriorMetalStrut")
    g_hub = bpy.data.objects.get("ExteriorMetalHub")
    g_int = bpy.data.objects.get("ExteriorInterior")

    # 1. Series IA Nose Flexible Vickers K (pivot Body [7.64, 0.0, 0.25] -> Blender (0.0, 7.64, -0.25))
    hide_nose = _turret_empty("ExteriorHideCap_nose", (0.0, 7.64, -0.25), exterior)
    yaw_nose = _turret_empty("ExteriorTurretYaw_nose", (0.0, 0.0, 0.0), exterior, parent=hide_nose, rot=(0.0, 0.0, 0.0))
    pitch_nose = _turret_empty("ExteriorTurretPitch_nose", (0.0, 0.0, 0.0), exterior, parent=yaw_nose)
    _attach_local(
        _extract_islands_by_bbox(g_frame, lambda mn, mx: mn.y > 8.00 and mn.z > -0.45 and mx.z < -0.05, "NoseGunBallSocket", exterior),
        hide_nose,
    )
    _attach_local(_extract_islands_by_bbox(g_gun, lambda mn, mx: mn.y > 7.00, "NoseVickersGuns", exterior), pitch_nose)
    _attach_local(_extract_islands_by_bbox(g_hub, lambda mn, mx: mn.y > 7.00, "NoseVickersPanHub", exterior), pitch_nose)

    # 2. Series IA Blown Perspex Nose Blister & Prone Bomb-Aimer Interior (ExteriorHideCap_bombardier)
    hide_bomb = _turret_empty("ExteriorHideCap_bombardier", (0.0, 7.56, -0.48), exterior)
    for src, pred, nm in (
        (g_glass, lambda mn, mx: mn.y > 7.00, "PerspexNoseBlister"),
        (g_opt,   lambda mn, mx: mn.y > 7.00, "BombAimerOpticalPane"),
        (g_frame, lambda mn, mx: mn.y > 7.00, "PerspexNoseFrame"),
        (g_dark,  lambda mn, mx: mn.y > 7.00, "BombAimerDark"),
        (g_int,   lambda mn, mx: mn.y > 7.00, "BombAimerFloor"),
        (g_leath, lambda mn, mx: mn.y > 7.00, "BombAimerCushion"),
        (g_strut, lambda mn, mx: mn.y > 7.00, "BombsightPost"),
    ):
        _attach_local(_extract_islands_by_bbox(src, pred, nm, exterior), hide_bomb)

    # 3. Boulton Paul Type A Dorsal Turret (pivot Body [-3.25, 0.0, -1.48] -> Blender (0.0, -3.25, +1.48), rest guns +Y)
    hide_dor = _turret_empty("ExteriorHideCap_dorsal", (0.0, -3.25, 1.48), exterior)
    yaw_dor = _turret_empty("ExteriorTurretYaw_dorsal", (0.0, 0.0, 0.0), exterior, parent=hide_dor, rot=(0.0, 0.0, 0.0))
    pitch_dor = _turret_empty("ExteriorTurretPitch_dorsal", (0.0, 0.0, 0.0), exterior, parent=yaw_dor)
    dor_pred = lambda mn, mx: -4.15 < mn.y and mx.y < -2.30 and mn.z > 1.15
    for src, nm, dst in (
        (g_glass, "DorsalTurretGlass", yaw_dor),
        (g_frame, "DorsalTurretFrame", yaw_dor),
        (g_strut, "DorsalTurretBase", yaw_dor),
        (g_dark,  "DorsalTurretCradle", yaw_dor),
        (g_leath, "DorsalGunnerHead", yaw_dor),
        (g_gun,   "DorsalTurretGuns", pitch_dor),
    ):
        _attach_local(_extract_islands_by_bbox(src, dor_pred, nm, exterior), dst)

    # 4. Boulton Paul Type E Tail Turret (pivot Body [-12.92, 0.0, -0.45] -> Blender (0.0, -12.92, +0.45), az0 = 180 deg)
    hide_tail = _turret_empty("ExteriorHideCap_tail", (0.0, -12.92, 0.45), exterior)
    yaw_tail = _turret_empty("ExteriorTurretYaw_tail", (0.0, 0.0, 0.0), exterior, parent=hide_tail, rot=(0.0, 0.0, -math.pi))
    pitch_tail = _turret_empty("ExteriorTurretPitch_tail", (0.0, 0.0, 0.0), exterior, parent=yaw_tail)
    _attach_local(_extract_islands_by_bbox(g_dark, lambda mn, mx: -12.40 < mn.y and mx.y < -12.20, "TailTurretBulkhead", exterior), hide_tail)
    g_tail_lens = bpy.data.objects.get("ExteriorTailLens")
    if g_tail_lens is not None:
        _attach_local(g_tail_lens, hide_tail)
    for src, pred, nm, dst in (
        (g_glass, lambda mn, mx: mx.y < -12.30, "TailTurretGlass", yaw_tail),
        (g_frame, lambda mn, mx: mx.y < -12.30, "TailTurretFrame", yaw_tail),
        (g_dark,  lambda mn, mx: mx.y < -12.40, "TailTurretCradle", yaw_tail),
        (g_leath, lambda mn, mx: mx.y < -12.30, "TailGunnerHead", yaw_tail),
        (g_gun,   lambda mn, mx: mx.y < -12.30, "TailTurretGuns", pitch_tail),
    ):
        _attach_local(_extract_islands_by_bbox(src, pred, nm, exterior), dst)

    for obj in (g_opt, g_gun):
        if obj is not None and len(obj.data.polygons) == 0:
            bpy.data.objects.remove(obj, do_unlink=True)


def update_turrets_from_blend():
    """Update saved `halifax-b3.blend` with Spec 0102 articulated exterior turrets,
    preserving shipped 4K packed airframe textures & UVs, and export `halifax-b3_lod0.glb`.
    """
    root = Path(__file__).resolve().parents[2]
    blend_path = str(root / "art/aircraft" / ID / f"{ID}.blend")
    glb_path = str(root / "game/assets/aircraft" / ID / "model" / f"{ID}_lod0.glb")
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    exterior = bpy.data.collections.get("EXTERIOR") or bpy.context.scene.collection
    articulate_exterior_turrets(exterior)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    objects = collection_objects(exterior)
    export_glb(glb_path, objects)
    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"[halifax-b3] updated turrets from blend -> {glb_path} ({total_tris:,} tris)")


def main():
    root = Path(__file__).resolve().parents[2]
    model = root / "game/assets/aircraft" / ID / "model"
    textures = model / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    reset_scene()
    exterior = new_collection("EXTERIOR")
    fast = os.getenv("AIRCRAFT_FAST") == "1"
    mats = create_materials(textures, fast)

    build_body(exterior, mats)
    build_surfaces(exterior, mats)
    build_engines(exterior, mats)
    build_gear(exterior, mats)
    build_turrets_and_details(exterior, mats)
    empty("DamageSmokeAnchor", (0.0, y(9.0), 1.15), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    if os.getenv("HALIFAX_BOUNDS") == "1":
        print_bounds(exterior)

    consolidate(exterior, mats)
    articulate_exterior_turrets(exterior)
    objects = collection_objects(exterior)
    painted = textured_objects(objects, "airframe")

    if not fast:
        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in objects if obj.type == "MESH" and obj not in painted]
        assign_fast_uvs(others)

        ao_path = str(textures / "halifax_camo_ao.png")
        cache_dir = os.path.expanduser("~/.cache/iron-skies/halifax-b3-exterior-pbr/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)

        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_halifax_b3_skin.py"),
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
    bpy.context.scene["display_name"] = "Handley Page Halifax B Mk III"
    bpy.context.scene["model_variant"] = (
        "Halifax B Mk III LV907 (NP-F, No. 158 Sqn, RAF Lissett, mid-1944, Protected ADR-0015)"
    )
    from fix_flap_protrusions import repair_scene as repair_flap_protrusions  # noqa: E402
    repair_flap_protrusions(ID)
    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(root / "art/aircraft" / ID / f"{ID}.blend")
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
    cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--update-turrets-from-blend" in cli_args:
        update_turrets_from_blend()
    else:
        main()
