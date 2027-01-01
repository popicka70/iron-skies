"""Build the Avro Lancaster B Mk I (4K PBR exterior, Protected ADR-0015).

Shape source: public-domain US War Department FM 30-30 (April 1943) sheet 233
three-view; internal layout & 1944 fit from the public-domain J. H. Clark / MAP
cut-away drawing.
Airframe identity: Avro Lancaster B Mk I, serial R5868, codes PO-S "S for Sugar",
No. 467 Squadron RAAF, RAF Bomber Command, RAF Waddington, mid-1944.
100% original geometry & procedural 4K PBR textures via `build_lancaster_b1_skin.py`.

Blender frame: +Y nose, +Z up, +X starboard, metres, origin at sim CoG.
Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_lancaster_b1.py
Fast geometry check (no 4K bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python tools/blender/build_lancaster_b1.py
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
)
from skin_closure import close_skin  # noqa: E402
from aircraft_paint import atlas_unwrap, bake_atlas_ao, textured_objects  # noqa: E402

# ---------------------------------------------------------------------------
# Dimensions (metres, Blender frame: +Y nose, +Z up, origin at the sim CoG)
# ---------------------------------------------------------------------------

ID = "lancaster-b1"
SPAN = 31.09
SPAN_HALF = SPAN / 2.0
LENGTH = 21.18

MAC_LE_S = 6.06
MAC_M = 3.765
COG_PERCENT_MAC = 0.30
COG_S = MAC_LE_S + COG_PERCENT_MAC * MAC_M  # 7.1895 m
SPINNER_TIP_Y = COG_S
THRUST_Z = 0.0
SIDE_DZ = 1.15
# Spec 0138 unstretched vertical correction: drops stretched canopy roof 1.815 -> 1.640 m (-0.175 m)
# to match independent 3-view drawings (1.62-1.65 m) and FM213 side photos (1.67 m).
CANOPY_DZ = -0.175
CANOPY_SILL_Z = 1.225 + CANOPY_DZ   # 1.050 m
CANOPY_FOOT_Z = 1.245 + CANOPY_DZ   # 1.070 m
CANOPY_ROOF_Z = 1.815 + CANOPY_DZ   # 1.640 m
CANOPY_AFT_ROOF_Z = 1.350           # merges smoothly into lowered +1.33 m dorsal spine


def _y(s: float) -> float:
    """Model Y of a station measured aft of the nose tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    return rel + SIDE_DZ


# Stations (metres aft of nose tip) matching unstretched Lancaster B.I geometry
NOSE_TIP_S = 0.0
WINDSCREEN_S = (2.30, 2.88)
CANOPY_REAR_S = 5.95
ASTRODOME_S = 6.32
DORSAL_TURRET_S = 13.70
FIN_LE_S = 17.60
RUDDER_HINGE_S = 18.62
FUSELAGE_END_S = 21.15
TAIL_TURRET_S = 20.68

# Fuselage envelope curves (Spec 0138 unstretched proportions: 2.78 m mid-fuselage depth,
# 3.09 m canopy roof above belly, 1.05 m forward nose deck, smooth upward-curving nose chin)
FUSELAGE_TOP = Curve(
    [],
    windows=[(_y(12.85), _y(14.35)), (_y(17.55), _y(19.45))],
    anchors=[(_y(0.00), -0.29), (_y(0.30), -0.04),
             (_y(0.60), 0.72), (_y(1.00), 0.96),
             (_y(1.42), 0.93), (_y(1.45), 0.98),
             (_y(1.50), 1.01), (_y(1.62), 1.03),
             (_y(2.00), 1.05), (_y(2.40), 1.07),
             (_y(2.76), CANOPY_ROOF_Z),
             (_y(3.20), CANOPY_ROOF_Z), (_y(3.80), CANOPY_ROOF_Z),
             (_y(4.50), CANOPY_ROOF_Z), (_y(5.15), 1.56),
             (_y(5.60), 1.44), (_y(6.00), 1.33),
             (_y(6.50), 1.33),
             (_y(8.00), 1.33), (_y(9.50), 1.33),
             (_y(11.00), 1.33), (_y(12.50), 1.33),
             (_y(13.70), 1.33), (_y(15.00), 1.33),
             (_y(16.00), 1.33), (_y(17.00), 1.325),
             (_y(17.55), 1.32), (_y(18.00), 1.315),
             (_y(19.00), 1.295), (_y(19.60), 1.28),
             (_y(20.10), 1.27), (_y(20.50), 1.25),
             (_y(20.90), 0.90), (_y(21.05), 0.50),
             (_y(FUSELAGE_END_S), 0.36)])
FUSELAGE_BOTTOM = Curve(
    [],
    windows=[],
    anchors=[(_y(0.00), -0.29), (_y(0.20), -0.60),
             (_y(0.55), -0.81), (_y(1.00), -0.99),
             (_y(1.42), -1.12), (_y(1.50), -1.15),
             (_y(2.00), -1.27), (_y(2.60), -1.36),
             (_y(3.40), -1.44), (_y(4.00), -1.45),
             (_y(8.00), -1.45), (_y(12.00), -1.45),
             (_y(12.60), -1.29), (_y(13.50), -1.18),
             (_y(14.50), -1.07), (_y(16.00), -0.895),
             (_y(17.00), -0.775), (_y(17.50), -0.715),
             (_y(18.50), -0.60), (_y(19.50), -0.49),
             (_y(20.10), -0.43), (_y(20.50), -0.37),
             (_y(21.00), -0.15), (_y(FUSELAGE_END_S), 0.05)])
FUSELAGE_HALF_WIDTH = Curve(
    [],
    windows=[(_y(3.0), _y(10.9)), (_y(17.2), _y(19.8))],
    anchors=[(_y(0.00), 0.06), (_y(0.55), 0.47), (_y(1.00), 0.62),
             (_y(1.42), 0.70), (_y(1.50), 0.72),
             (_y(1.65), 0.78), (_y(2.00), 0.85), (_y(2.50), 0.89),
             (_y(3.00), 0.90), (_y(10.90), 0.90), (_y(12.00), 0.91),
             (_y(13.00), 0.91), (_y(14.00), 0.88), (_y(15.00), 0.81),
             (_y(16.00), 0.77), (_y(17.00), 0.70), (_y(17.20), 0.69),
             (_y(19.80), 0.53), (_y(20.10), 0.51), (_y(20.50), 0.48),
             (_y(21.00), 0.28), (_y(FUSELAGE_END_S), 0.10)])

FUSELAGE_SEGMENTS = 36

# Wing planform (FM 30-30 plan)
WING_ROOT_X = 0.0
WING_STATIONS_S = [
    (0.00, 5.40, 10.22),
    (1.50, 5.40, 10.22),
    (2.50, 5.40, 10.22),
    (4.20, 5.42, 10.20),
    (5.50, 5.59, 10.09),
    (6.50, 5.71, 10.01),
    (8.50, 6.01, 9.82),
    (9.50, 6.15, 9.73),
    (10.50, 6.33, 9.58),
    (11.50, 6.44, 9.52),
    (12.50, 6.61, 9.45),
    (13.50, 6.74, 9.36),
    (14.60, 6.90, 9.26),
    (15.00, 7.05, 9.10),
    (15.30, 7.30, 8.80),
    (15.50, 7.75, 8.20),
]
WING = Planform([(x, _y(le), _y(te)) for x, le, te in WING_STATIONS_S],
                WING_ROOT_X, SPAN_HALF)
WING_ROOT_Z = -0.10
WING_BREAK_X = 4.2
WING_DIHEDRAL = math.radians(7.0)
WING_INCIDENCE = math.radians(4.0)
WING_ROOT_THICKNESS = 0.18
WING_TIP_THICKNESS = 0.12
WING_CAMBER = 0.02

# Tailplane: 33 ft span, straight taper
TAIL_ROOT_X = 0.35
_TAIL_STATIONS = [
    (0.35, _y(17.30), _y(19.70)),
    (1.50, _y(17.34), _y(19.69)),
    (3.00, _y(17.42), _y(19.55)),
    (4.00, _y(17.48), _y(19.38)),
    (4.60, _y(17.52), _y(19.22)),
    (5.00, _y(17.58), _y(19.05)),
    (5.13, _y(17.66), _y(18.95)),
]
TAIL = Planform(_TAIL_STATIONS, TAIL_ROOT_X, max(x for x, _, _ in _TAIL_STATIONS))
TAIL_SPAN_HALF = TAIL.tip_x
TAIL_Z = 0.18
TAIL_DIHEDRAL = math.radians(0.0)
TAIL_THICKNESS = 0.10
FIN_X = TAIL_SPAN_HALF - 0.10  # 5.03 m

# Twin oval vertical fin stations (drawing z = world Z - SIDE_DZ, LE s, TE s).
# Spec 0140: true Avro Lancaster 12 ft 6 in (3.82 m) oval twin fins spanning Z = -0.96 .. +2.86 m
# matching CC BY 3.0 3-view line drawings & FM 30-30 (smooth 17-station cosine-spaced Avro super-oval).
def _build_oval_fin_tables():
    z_mid_d = 0.95 - SIDE_DZ   # -0.20 m -> world Z center = +0.95 m
    rz = 1.91                  # Z spans -0.96 .. +2.86 m (3.82 m = 12 ft 6 in tall)
    s_mid = 18.44              # LE = 17.58 m, TE = 19.30 m (1.72 m max chord)
    rs = 0.86
    n_st = 17
    sts = []
    wds = []
    for i in range(n_st):
        u = -math.cos(math.pi * i / (n_st - 1))  # -1 .. +1 dense at both tips
        z_d = z_mid_d + rz * u
        rad = max(0.0, 1.0 - abs(u) ** 2.35) ** (1.0 / 2.35)
        half_c = max(0.07, rs * rad)
        sts.append((z_d, s_mid - half_c, s_mid + half_c))
        wds.append((z_d, max(0.024, 0.19 * (rad ** 0.75))))
    return sts, wds


_FIN_STATIONS, _FIN_WIDTHS = _build_oval_fin_tables()

# Four Rolls-Royce Merlin XX inline nacelles: inner +/-3.50 m, outer +/-7.65 m
NACELLE_X = (3.50, 7.65)
NACELLE_Z = (-0.35, 0.07)
NACELLE_FRONT_S = (3.35, 4.25)
NACELLE_REAR_S = (9.65, 10.10)
NACELLE_RADIUS = (0.64, 0.61)
SPINNER_TIP_S = (3.00, 3.90)
PROP_S = (3.22, 4.12)
PROP_RADIUS = 3.96 / 2.0  # 1.98 m (13 ft 0 in de Havilland Hydromatic)

# Taildragger gear (exact aircraft.json contacts!)
MAIN_WHEEL_S = 6.75
MAIN_WHEEL_RADIUS = 0.72
TAIL_WHEEL_S = 17.75
TAIL_WHEEL_RADIUS = 0.26
MAIN_CONTACT_Z = -2.54
TAIL_CONTACT_Z = -1.70
MAIN_LEG_X = 3.50
MAIN_AXLE_Z = MAIN_CONTACT_Z + MAIN_WHEEL_RADIUS  # -1.820 m
TAIL_AXLE_Z = TAIL_CONTACT_Z + TAIL_WHEEL_RADIUS  # -1.440 m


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
        1 = Fixed Wing (centre, inner, outer, tip)
        2 = Engine Nacelle & Chin Radiator Scoop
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
                      n_upper: float = 2.2, n_lower: float = 2.6, count: int = 28):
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


def asymmetric_nacelle_ring(x: float, yy: float, z_top: float, z_bot: float, rx: float,
                            z_mid: float, n_upper: float = 2.3, n_lower: float = 2.8, count: int = 28):
    """Asymmetric vertical superellipse ring for Lancaster deep-bellied inboard Merlin nacelles."""
    rz_up = max(0.01, z_top - z_mid)
    rz_lo = max(0.01, z_mid - z_bot)
    pts = []
    for i in range(count):
        ang = math.tau * i / count
        ca, sa = math.cos(ang), math.sin(ang)
        if sa >= 0.0:
            p = 2.0 / n_upper
            pz = z_mid + rz_up * (abs(sa) ** p)
        else:
            p = 2.0 / n_lower
            pz = z_mid - rz_lo * (abs(sa) ** p)
        px = x + rx * math.copysign(abs(ca) ** p, ca)
        pts.append((px, yy, pz))
    return pts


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


def stations(s0: float, s1: float, step: float) -> list[float]:
    n = max(2, int(math.ceil(abs(s1 - s0) / step)) + 1)
    return [s0 + (s1 - s0) * i / (n - 1) for i in range(n)]


def fuselage_station_at(y: float):
    """(half width, z top, z bottom, z of max breadth) at a station."""
    width = max(0.02, FUSELAGE_HALF_WIDTH(y))
    top = FUSELAGE_TOP(y)
    bottom = min(FUSELAGE_BOTTOM(y), top - 0.05)
    mid = bottom + 0.46 * (top - bottom)
    return width, top, bottom, mid


def _fuselage_n_up(s: float) -> float:
    """Superellipse upper-corner exponent along the fuselage (smoothly rounded ahead of windscreen)."""
    if 2.40 <= s <= 5.95:
        return 5.4
    if 1.42 <= s < 2.40:
        t = (2.40 - s) / (2.40 - 1.42)
        sm = t * t * (3.0 - 2.0 * t)
        return 5.4 * (1.0 - sm) + 2.4 * sm
    if 5.95 < s <= 6.60:
        t = (s - 5.95) / 0.65
        return 5.4 * (1.0 - t) + 2.6 * t
    return 2.6


def fuselage_surface_point(y: float, angle: float, offset: float = 0.0):
    """Point on the slab-sided Lancaster fuselage cross-section with normal offset."""
    width, z_top, z_bottom, mid = fuselage_station_at(y)
    s = SPINNER_TIP_Y - y
    c, sn = math.cos(angle), math.sin(angle)
    n_up = _fuselage_n_up(s)
    n = n_up if sn >= 0.0 else 3.2
    power = 2.0 / n
    radius = (z_top - mid) if sn >= 0.0 else (mid - z_bottom)
    x = (width + offset) * math.copysign(abs(c) ** power, c)
    z = mid + (radius + offset) * math.copysign(abs(sn) ** power, sn)
    return (x, y, z)


def section_ring(y: float, offset: float = 0.0, count: int = FUSELAGE_SEGMENTS):
    pts = [fuselage_surface_point(y, math.tau * i / count, offset=offset) for i in range(count)]
    # Smoothly round ONLY the upper nose shoulder (Z > 0.02) at s = 1.42..1.52 around FN.5 turret
    # while leaving the lower hull (Z <= 0.02) 100% continuous with NoseLowerFairing (zero crease!).
    s = SPINNER_TIP_Y - y
    if 1.40 <= s < 1.54:
        t_b = max(0.0, min(1.0, (1.54 - s) / 0.12))
        sm_b = t_b * t_b * (3.0 - 2.0 * t_b)
        out = []
        for x, yy, z in pts:
            if z > 0.02:
                f_z = min(1.0, (z - 0.02) / 0.45)
                x_new = x * (1.0 - 0.18 * sm_b * f_z)
                z_new = z - 0.06 * sm_b * (f_z ** 1.5)
                out.append((x_new, yy, z_new))
            else:
                out.append((x, yy, z))
        return out
    return pts


def inset_bulkhead(name: str, s: float, z_lo: float, z_hi: float, inset: float, collection, mat):
    """Build a closed flat bulkhead strictly inside the fuselage cross-section at station s."""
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


# ---------------------------------------------------------------------------
# Fuselage, Flight-Deck Interior, Greenhouse Canopy, Bomb-Aimer Nose & H2S
# ---------------------------------------------------------------------------


def build_flight_deck_interior(exterior, mats):
    """Sealed RAF Interior Grey-Green cockpit with instrument panel, 4-lever Merlin
    throttle quadrant, control column & spectacle yoke, and seated Pilot + Flight Engineer!
    Strictly inset inside the stepped greenhouse envelope (zero protrusion), and kept
    >= 0.74 m so AircraftVisual.CockpitCutaways.cs (Y >= 0.72) cleanly hides it in hero view.
    """
    dz = CANOPY_DZ
    z_floor = 0.74  # >= 0.72 cutaway threshold
    sill = CANOPY_SILL_Z

    # Conformant lower cockpit tub strictly inset 6 cm inside fuselage walls
    tub_s = [2.32, 2.75, 3.25, 3.85, 4.50, 5.15, 5.82]
    tub_rings = []
    for s in tub_s:
        y = _y(s)
        ring = []
        for i in range(18):
            ang = math.radians(160.0 + i * 220.0 / 17.0)
            p = fuselage_surface_point(y, ang, offset=-0.065)
            ring.append((p[0], p[1], max(z_floor, min(sill + 0.015, p[2]))))
        tub_rings.append(ring)
    loft("FlightDeckTub", tub_rings, exterior, mats["interior"],
         cap_start=True, cap_end=True, split_angle_deg=45.0)

    inset_bulkhead("FlightDeckFwdBulk", 2.32, z_floor, 1.38 + dz, 0.065, exterior, mats["cockpit_dark"])
    inset_bulkhead("FlightDeckAftBulk", 5.85, z_floor, 1.50 + dz, 0.065, exterior, mats["cockpit_dark"])

    # Instrument panel, glare shield & central 4-Merlin throttle pedestal
    box("FlightDeckInstrumentPanel", (0.0, _y(2.85), 1.24 + dz),
        (1.36, 0.16, 0.34), exterior, mats["cockpit_dark"])
    box("FlightDeckGlareShield", (0.0, _y(2.78), 1.40 + dz),
        (1.34, 0.28, 0.036), exterior, mats["cockpit_dark"])
    box("FlightDeckPedestal", (0.0, _y(3.04), 1.12 + dz),
        (0.20, 0.32, 0.34), exterior, mats["cockpit_dark"])
    for ti in range(4):
        tx = -0.060 + ti * 0.040
        cylinder_between(f"ThrottleLever{ti}", (tx, _y(3.02), 1.26 + dz), (tx, _y(2.94), 1.41 + dz),
                         0.008, exterior, mats["metal_hub"], vertices=6)

    # Navigator's table & wireless operator desk aft of cockpit seats
    box("NavigatorTable", (-0.36, _y(4.70), 1.12 + dz), (0.58, 0.92, 0.045), exterior, mats["interior"])
    box("RadioRack", (0.42, _y(4.85), 1.26 + dz), (0.34, 0.72, 0.36), exterior, mats["cockpit_dark"])

    # Port Pilot (left, raised Lancaster single-pilot seat + spectacle yoke) &
    # Starboard Flight Engineer (jump seat slightly aft & lower)
    crew_spec = (
        (-0.34, 3.38, 0.92 + dz, "Pilot", True),
        (0.34, 3.74, 0.90 + dz, "Engineer", False),
    )
    for sx, s_pos, seat_z, role, has_yoke in crew_spec:
        py = _y(s_pos)
        box(f"{role}SeatPan", (sx, py, seat_z), (0.40, 0.38, 0.06), exterior, mats["interior"])
        box(f"{role}SeatBack", (sx, py - 0.18, seat_z + 0.28), (0.38, 0.06, 0.48), exterior, mats["interior"])

        if has_yoke:
            cylinder_between(f"{role}YokeCol", (sx, _y(2.98), seat_z), (sx, _y(3.08), seat_z + 0.34),
                             0.022, exterior, mats["cockpit_dark"], vertices=8)
            box(f"{role}YokeBar", (sx, _y(3.08), seat_z + 0.34), (0.28, 0.026, 0.026), exterior, mats["cockpit_dark"])
            for hs in (-1.0, 1.0):
                cylinder(f"{role}YokeGrip_{hs:+.0f}", (sx + hs * 0.13, _y(3.08), seat_z + 0.41),
                         0.015, 0.12, exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=6)

        # Seated RAF Bomber Command crew silhouette (Irvin jacket, yellow Mae West, Type C helmet)
        box(f"{role}Torso", (sx, py, seat_z + 0.26), (0.28, 0.18, 0.32), exterior, mats["pilot_jacket"])
        box(f"{role}Shoulders", (sx, py + 0.01, seat_z + 0.40), (0.37, 0.17, 0.11), exterior, mats["pilot_jacket"])
        box(f"{role}MaeWest", (sx, py + 0.03, seat_z + 0.43), (0.23, 0.18, 0.065), exterior, mats["pilot_mae_west"])
        cylinder(f"{role}Neck", (sx, py + 0.02, seat_z + 0.49), 0.048, 0.065,
                 exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=8)
        head_rings = [
            [(sx + rx * math.cos(a), py + 0.035 + ry * math.sin(a), seat_z + dz_h)
             for a in (math.tau * i / 12 for i in range(12))]
            for dz_h, rx, ry in (
                (0.50, 0.066, 0.076), (0.555, 0.092, 0.104),
                (0.605, 0.088, 0.098), (0.640, 0.046, 0.052),
            )
        ]
        loft(f"{role}Helmet", head_rings, exterior, mats["leather"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)
        box(f"{role}Goggles", (sx, py + 0.135, seat_z + 0.575), (0.11, 0.026, 0.038),
            exterior, mats["cockpit_dark"])
        cylinder(f"{role}OxyMask", (sx, py + 0.132, seat_z + 0.530), 0.034, 0.054,
                 exterior, mats["cockpit_dark"], axis=(0, 1, 0), vertices=8)


def build_bomb_aimer_nose(exterior, mats):
    """Spec 0138 authentic rounded Avro Lancaster B.I nose chin fairing + flush blown Perspex
    bomb-aimer hemisphere (s = 0.02..0.55) + optical flat aiming pane + FN.5 turret well collar.
    Eliminates the old square cut-off wall at s = 0.95 and loose floating glass sphere!
    """
    # 1. Smoothly tapered lower-nose skin fairing (s = 1.56 -> 0.55, painted RDM 2A Night!)
    #    Uses asymmetric_nacelle_ring so at s = 1.50 its lower hull (Z <= mid) matches Fuselage's
    #    exact cross-section (same rx, z_bot, z_mid, n_lo = 3.2 -> ZERO step/seam!) and morphs
    #    continuously into the circular collar of the blown Perspex blister at s = 0.55!
    n_ring = 28
    blister_s = 0.55
    blister_zc = -0.41
    blister_rx = 0.47
    blister_rz = 0.40   # top = -0.01 (flush under FN.5 turret deck!), bottom = -0.81

    def _nose_params(s: float):
        s_cl = max(blister_s, min(1.42, s))
        t = (1.42 - s_cl) / (1.42 - blister_s)  # 0 at s=1.42 (Fuselage front), 1 at s=0.55 (blister)
        sm = t * t * (3.0 - 2.0 * t)
        yy = _y(s)
        w_f, _, zb_f, mid_f = fuselage_station_at(yy)
        # Tuck rear cap 4 cm inside Fuselage strictly inset -0.004 m so ZERO crossing crease!
        inset = 0.004 if s > 1.425 else 0.0
        z_top_c = 0.03 * (1.0 - sm) + (blister_zc + blister_rz) * sm
        z_bot_c = zb_f
        z_mid_c = mid_f * (1.0 - sm) + blister_zc * sm
        rx_c = max(0.05, w_f * (1.0 - sm) + blister_rx * sm - inset)
        n_up = 3.4 * (1.0 - sm) + 2.0 * sm
        n_lo = 3.2 * (1.0 - sm) + 2.0 * sm
        return yy, rx_c, z_top_c, z_bot_c, z_mid_c, n_up, n_lo

    nose_sts = [1.46, 1.42, 1.30, 1.15, 0.98, 0.82, 0.68, blister_s]
    chin_rings = []
    for s in nose_sts:
        yy, rx_c, z_top_c, z_bot_c, z_mid_c, n_up, n_lo = _nose_params(s)
        chin_rings.append(
            asymmetric_nacelle_ring(0.0, yy, z_top_c, z_bot_c, rx_c, z_mid_c,
                                    n_upper=n_up, n_lower=n_lo, count=n_ring)
        )
    nose_chin = loft("NoseLowerFairing", chin_rings, exterior, mats["airframe"],
                     cap_start=True, cap_end=False, split_angle_deg=42.0)
    set_part_tag(nose_chin, 0)

    # 2. Iconic central aerodynamic teardrop fairing right behind FN.5 turret crown (s = 1.38..1.98)
    td_rings = [
        ellipse_y(0.0, _y(st_d), z_d, rx_d, rz_d, 14)
        for st_d, z_d, rx_d, rz_d in (
            (1.38, 0.96, 0.14, 0.07),
            (1.48, 0.99, 0.17, 0.10),
            (1.62, 1.01, 0.14, 0.09),
            (1.78, 1.03, 0.08, 0.06),
            (1.96, 1.04, 0.02, 0.02),
        )
    ]
    td_obj = loft("NoseTurretAftFairing", td_rings, exterior, mats["airframe"],
                  cap_start=True, cap_end=True, split_angle_deg=48.0)
    set_part_tag(td_obj, 0)

    # Flush rectangular bomb-aimer side observation windows on lower nose flanks (s = 0.76..1.08)
    # Uses exact asymmetric_nacelle_ring surface equation & div=6 -> ZERO Z-fighting!
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        def _nose_win(u, v, sign=sign, off=0.016):
            s_p = 0.76 + 0.30 * u
            z_p = -0.54 + 0.32 * v
            yy, rx_c, z_top_c, z_bot_c, z_mid_c, n_up, n_lo = _nose_params(s_p)
            if z_p >= z_mid_c:
                n_e = n_up
                rz_c = max(0.04, z_top_c - z_mid_c)
            else:
                n_e = n_lo
                rz_c = max(0.04, z_mid_c - z_bot_c)
            tz = min(0.94, abs((z_p - z_mid_c) / rz_c))
            x_p = sign * ((rx_c + off) * (max(0.0, 1.0 - tz ** n_e) ** (1.0 / n_e)))
            return (x_p, yy, z_p)
        patch(f"NoseSideWinBack{side}", lambda u, v, f=_nose_win: f(u, v, off=0.008),
              exterior, mats, pane="cockpit_dark", div=6, frame_r=0.0)
        patch(f"NoseSideWin{side}", lambda u, v, f=_nose_win: f(u, v, off=0.016),
              exterior, mats, pane="window", div=6, frame_r=0.010)

    # 3. Interior bomb-aimer floor, dark rear bulkhead, cushion & Mk XIV bombsight
    #    Strictly inset inside NoseLowerFairing (s = 0.74..1.44, width 0.46) -> ZERO skin/blister poke!
    inset_bulkhead("NoseRearBulkhead", 1.54, -1.08, 0.00, 0.065, exterior, mats["cockpit_dark"])
    box("BombAimerFloor", (0.0, _y(1.08), -0.76), (0.46, 0.68, 0.040), exterior, mats["interior"])
    box("BombAimerCushion", (0.0, _y(1.10), -0.70), (0.36, 0.54, 0.065), exterior, mats["leather"])
    cylinder("BombsightPost", (0.0, _y(0.56), -0.60), 0.018, 0.20, exterior, mats["metal_strut"], vertices=8)
    box("BombsightHead", (0.0, _y(0.50), -0.49), (0.13, 0.13, 0.11), exterior, mats["cockpit_dark"])

    # Horizontal divider deck seating the FN.5 turret cleanly above the bomb-aimer blister
    cylinder("NoseTurretDeck", (0.0, _y(0.98), 0.012), 0.47, 0.040,
             exterior, mats["frame"], axis=(0, 0, 1), vertices=24)

    # 4. Blown Perspex hemispherical bomb-aimer blister flush on the rounded nose collar (s = 0.55..0.02)!
    blister_rings = []
    yc = _y(blister_s)
    ry_fwd = 0.53   # reaches _y(0.02)

    def _blister_ring_params(phi: float):
        cp = math.cos(phi)
        sp = math.sin(phi)
        yy = yc + ry_fwd * (sp ** 0.82)
        rx = max(0.022, blister_rx * (cp ** 0.86))
        rz = max(0.022, blister_rz * (cp ** 0.86))
        zz = blister_zc + 0.12 * (sp ** 1.25)
        return yy, zz, rx, rz

    for i in range(10):
        phi = (math.pi * 0.5) * i / 9.0
        yy, zz, rx, rz = _blister_ring_params(phi)
        blister_rings.append(ellipse_y(0.0, yy, zz, rx, rz, n=n_ring))
    loft("BombAimerBlister", blister_rings, exterior, mats["glass"],
         cap_start=False, cap_end=True, split_angle_deg=55.0)
    clean_tube("BombAimerCollar", blister_rings[0] + blister_rings[0][:1],
               0.018, exterior, mats["frame"], sides=6)

    # Iconic flat oval optical bomb-aiming window pane inset flush into the lower-front blister face!
    phi_opt = 0.56 * (math.pi * 0.5)
    y0, zc0, _, rz0 = _blister_ring_params(phi_opt)
    yp, zcp, _, rzp = _blister_ring_params(phi_opt + 0.04)
    ym, zcm, _, rzm = _blister_ring_params(phi_opt - 0.04)
    p_surf = Vector((0.0, y0, zc0 - rz0))
    tang_v = Vector((0.0, yp - ym, (zcp - rzp) - (zcm - rzm))).normalized()
    opt_u = Vector((1.0, 0.0, 0.0))
    opt_n = tang_v.cross(opt_u).normalized()
    if opt_n.y < 0.0:
        opt_n = -opt_n
    # Inset -18 mm so the flat oval glass rim sits 100% flush with the curved Perspex dome (no overhang!)
    opt_c = p_surf - opt_n * 0.018
    opt_pts = [
        tuple(opt_c + opt_u * (0.145 * math.cos(a)) + tang_v * (0.125 * math.sin(a)))
        for a in (math.tau * i / 18 for i in range(18))
    ]
    mesh_object("BombAimerOpticalPane", opt_pts, [tuple(range(len(opt_pts)))],
                exterior, mats["glass_clear"], smooth=False)
    clean_tube("BombAimerOpticalFrame", opt_pts + opt_pts[:1], 0.011, exterior, mats["frame"], sides=6)


def build_fuselage_and_canopy(exterior, mats):
    """Slab-sided Avro Lancaster fuselage with real cutouts for the stepped multi-pane
    greenhouse canopy, blown side observation blisters, flush bomb-aimer nose, and FN.20 tail turret!
    """
    base_s = {1.50 + i * (20.10 - 1.50) / 84 for i in range(85)}
    extra_s = {
        1.42, 1.45, 1.50, 1.58, 1.72, 1.92, 2.16, 2.28, 2.40,
        2.42, 2.52, 2.76, 2.95, 3.35, 3.95, 4.55, 5.15, 5.60, 5.88, 5.92, 6.02,
        12.75, 13.55, 14.35,
        19.85, 20.02, 20.10,
    }
    st_list = sorted(base_s | extra_s)

    rings = [section_ring(_y(s)) for s in st_list]
    fuse = loft("Fuselage", rings, exterior, mats["airframe"],
                cap_start=True, cap_end=True, split_angle_deg=36.0)

    # Cut exact openings in the fuselage skin:
    # 1. Rear tail turret opening (s >= 20.09 -> open to FN.20 tail turret)
    # 2. Stepped multi-pane greenhouse canopy opening (s = 2.42..5.88, z >= CANOPY_SILL_Z)
    #    Clamp surviving cockpit-rim vertices at 2.43 <= s <= 5.89 cleanly to <= CANOPY_SILL_Z
    #    so there are ZERO sawtooth hull spikes poking up ahead of the windscreen corners!
    bm = bmesh.new()
    bm.from_mesh(fuse.data)
    bm.faces.ensure_lookup_table()
    to_delete = []
    for f in bm.faces:
        c = f.calc_center_median()
        s_c = SPINNER_TIP_Y - c.y
        if len(f.verts) > 6 and s_c >= 20.09:
            to_delete.append(f)
            continue
        if 2.42 <= s_c <= 5.88 and c.z >= CANOPY_SILL_Z - 0.008:
            to_delete.append(f)
            continue
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")

    # Flatten any surviving canopy-cutout rim vertices cleanly along CANOPY_SILL_Z (no sawtooth spikes!)
    for v in bm.verts:
        s_v = SPINNER_TIP_Y - v.co.y
        if 2.425 <= s_v <= 5.885 and v.co.z > CANOPY_SILL_Z + 0.004:
            v.co.z = CANOPY_SILL_Z + 0.004

    # Guarantee every fuselage face normal points strictly OUTWARD
    bm.normal_update()
    for f in bm.faces:
        c = f.calc_center_median()
        s_c = max(1.42, min(20.10, SPINNER_TIP_Y - c.y))
        if len(f.verts) > 6 and s_c <= 1.43:
            if f.normal.y < 0.0:
                f.normal_flip()
            continue
        _, z_top, z_bot, _ = fuselage_station_at(_y(s_c))
        radial = Vector((c.x, 0.0, c.z - 0.5 * (z_top + z_bot)))
        if radial.length > 1e-4 and f.normal.dot(radial) < 0.0:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(fuse.data)
    bm.free()
    set_part_tag(fuse, 0)

    # Seal behind nose opening (s = 1.56) and tail turret (s = 19.90)
    ns_bulk = inset_bulkhead("NoseSealBulkhead", 1.56, -1.14, 0.98, 0.003, exterior, mats["airframe"])
    if ns_bulk is not None:
        set_part_tag(ns_bulk, 0)
    inset_bulkhead("TailTurretBulkhead", 19.90, -0.44, 1.25, 0.055, exterior, mats["cockpit_dark"])

    # Seal cockpit side sills (s = 2.40..5.96), front windscreen deck bevel corners, and aft canopy step
    # strictly clear of lowered intrusion_box ([-0.68..0.68, 1.50..4.74, 0.675..1.065]).
    dz = CANOPY_DZ
    sill_z = CANOPY_SILL_Z
    foot_z = CANOPY_FOOT_Z
    sill_verts: list[tuple[float, float, float]] = []
    sill_faces: list[tuple[int, ...]] = []
    sill_sts = [2.58, 2.76, 3.35, 3.95, 4.55, 5.15, 5.60, 5.92, 5.98]

    def _x_at_z(y: float, z_target: float) -> float:
        w, z_top, z_bot, mid = fuselage_station_at(y)
        s = SPINNER_TIP_Y - y
        n_up = 5.4 if s <= 5.95 else 2.6
        if z_target >= z_top:
            return 0.0
        if z_target <= mid:
            return w
        frac = max(0.0, min(1.0, (z_target - mid) / max(1e-4, z_top - mid)))
        sn = frac ** (n_up * 0.5)
        c = math.sqrt(max(0.0, 1.0 - sn * sn))
        return w * (c ** (2.0 / n_up))

    for side in (-1.0, 1.0):
        base = len(sill_verts)
        for s in sill_sts:
            y = _y(s)
            w_s, _, _, _ = fuselage_station_at(y)
            w_sill = w_s * 0.92 + 0.012
            x_bot = _x_at_z(y, 1.02 + dz) - 0.002
            x_out = w_sill - 0.002
            x_in = max(0.72, w_sill - 0.032)
            pts_strip = [
                (side * x_bot, y, 1.02 + dz),
                (side * x_out, y, sill_z + 0.007),
                (side * x_in, y, sill_z + 0.007),
                (side * x_in, y, 1.130 + dz),
            ]
            sill_verts.extend(pts_strip)
        for i in range(len(sill_sts) - 1):
            r0 = base + i * 4
            r1 = base + (i + 1) * 4
            for k in range(3):
                if side > 0:
                    sill_faces.append((r0 + k, r0 + k + 1, r1 + k + 1, r1 + k))
                else:
                    sill_faces.append((r0 + k, r1 + k, r1 + k + 1, r0 + k + 1))

        # Front beveled nose-deck corner wedges (s = 2.40..2.58): outer wall stays strictly inside Fuselage at y240!
        y240, y242, y258 = _y(2.40), _y(2.42), _y(2.58)
        x_t240 = _x_at_z(y240, 1.20 + dz) - 0.006
        x_b240 = _x_at_z(y240, 1.02 + dz) - 0.006
        x_b258 = _x_at_z(y258, 1.02 + dz) - 0.002
        w258, _, _, _ = fuselage_station_at(y258)
        x_out258 = w258 * 0.92 + 0.010
        c0 = len(sill_verts)
        sill_verts.extend([
            (side * 0.520, y240, foot_z - 0.002),      # 0 inner fwd
            (side * x_t240, y240, 1.200 + dz),         # 1 outer top fwd (tucked inside Fuselage)
            (side * x_b240, y240, 1.020 + dz),         # 2 outer bot fwd (tucked inside Fuselage)
            (side * 0.540, y242, foot_z - 0.002),      # 3 bevel inner corner
            (side * 0.720, y258, sill_z + 0.007),      # 4 inner aft sill
            (side * x_out258, y258, sill_z + 0.007),   # 5 outer top aft
            (side * x_b258, y258, 1.020 + dz),         # 6 outer bot aft
            (side * 0.720, y258, 1.130 + dz),          # 7 inner aft drop
            (side * 0.690, y240, 1.130 + dz),          # 8 inner fwd drop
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
        for f in corner_fs:
            sill_faces.append(tuple(c0 + idx for idx in (f if side > 0 else tuple(reversed(f)))))

    # Aft dorsal collar closing s = 5.88..5.98 from rear greenhouse cap into lowered fuselage spine
    y588, y598 = _y(5.88), _y(5.98)
    w592, _, _, _ = fuselage_station_at(_y(5.92))
    w_s592 = w592 * 0.92 + 0.012
    w_sh592 = w_s592 * 0.785
    w_r592 = w_s592 * 0.560
    r_aft0 = [
        (-w_s592 + 0.015, y588, sill_z + 0.003), (-w_sh592, y588, CANOPY_AFT_ROOF_Z - 0.025), (-w_r592, y588, CANOPY_AFT_ROOF_Z + 0.003),
        (0.0, y588, CANOPY_AFT_ROOF_Z + 0.003),
        (w_r592, y588, CANOPY_AFT_ROOF_Z + 0.003), (w_sh592, y588, CANOPY_AFT_ROOF_Z - 0.025), (w_s592 - 0.015, y588, sill_z + 0.003),
    ]
    w598, zt598, _, _ = fuselage_station_at(y598)
    r_aft1 = [
        (-_x_at_z(y598, sill_z + 0.003), y598, sill_z + 0.003),
        (-_x_at_z(y598, zt598 - 0.03), y598, zt598 - 0.03),
        (-0.32, y598, zt598), (0.0, y598, zt598), (0.32, y598, zt598),
        (_x_at_z(y598, zt598 - 0.03), y598, zt598 - 0.03),
        (_x_at_z(y598, sill_z + 0.003), y598, sill_z + 0.003),
    ]
    a0 = len(sill_verts)
    sill_verts.extend(r_aft0 + r_aft1)
    a1 = a0 + 7
    for k in range(6):
        sill_faces.append((a0 + k, a0 + k + 1, a1 + k + 1, a1 + k))

    sill_obj = mesh_object("CanopySillDeck", sill_verts, sill_faces, exterior, mats["airframe"],
                           smooth=False, split_angle_deg=35.0)
    set_part_tag(sill_obj, 0)

    # Flight-deck interior & seated RAF Pilot / Flight Engineer
    build_flight_deck_interior(exterior, mats)

    # Blown Perspex bomb-aimer nose blister + rounded chin fairing + optical flat window
    build_bomb_aimer_nose(exterior, mats)

    # --- Iconic Lancaster Boxy Flat-Faceted Stepped Multi-Pane Greenhouse Canopy ---
    # 1. Flat raked 4-pane front windscreen (s = 2.42..2.76, Y = 4.770..4.430, ~31 deg rake)
    #    Bottom sill sits flush on the flat fuselage nose decking at Z = 1.070; header sits at Z = 1.640
    #    (195 mm headroom above lowered PILOT_EYE Z = 1.445, 0-deg ray hits front flat pane at Y = 4.549 m).
    y_foot = _y(2.42)
    y_head = _y(2.76)

    def _sill_x(x_frac: float, y: float, z: float) -> float:
        w, _, _, _ = fuselage_station_at(y)
        return x_frac * (w * 0.94 + 0.012)

    ws_foot = [
        (-0.820, _y(2.58), sill_z),   # FL2 outer sill shoulder
        (-0.540, y_foot, foot_z),     # FL1 port main windscreen foot
        (0.000, y_foot, foot_z),      # FC  centerline foot
        (0.540, y_foot, foot_z),      # FR1 starboard main windscreen foot
        (0.820, _y(2.58), sill_z),    # FR2 outer sill shoulder
    ]

    # Aft boxy 7-point greenhouse cross-sections (s = 2.76 .. 5.92)
    def canopy_ring_7(s: float, offset: float = 0.012) -> list[tuple[float, float, float]]:
        y = _y(s)
        w, _, _, _ = fuselage_station_at(y)
        # Flat greenhouse roof height 1.640 m from s=2.76..4.85, tapering to 1.350 at s=5.92
        if s <= 4.85:
            roof_z = CANOPY_ROOF_Z
        else:
            t_r = (s - 4.85) / (5.92 - 4.85)
            roof_z = CANOPY_ROOF_Z * (1.0 - t_r) + CANOPY_AFT_ROOF_Z * t_r
        shoulder_z = sill_z + (roof_z - sill_z) * 0.915
        w_sill = w * 0.92 + offset
        w_sh = w_sill * 0.785
        w_roof = w_sill * 0.560
        return [
            (-w_sill, y, sill_z),
            (-w_sh, y, shoulder_z),
            (-w_roof, y, roof_z),
            (0.0, y, roof_z),
            (w_roof, y, roof_z),
            (w_sh, y, shoulder_z),
            (w_sill, y, sill_z),
        ]

    # Verify/tune y_head header ring coordinates so port/stbd mullions meet ws_foot cleanly
    canopy_sts = [2.76, 3.35, 3.95, 4.55, 5.15, 5.60, 5.92]
    aft_rings = [canopy_ring_7(s, offset=0.012) for s in canopy_sts]
    hdr = aft_rings[0]  # 7 pts: 0=-w_sill, 1=-w_sh, 2=-w_roof, 3=0, 4=+w_roof, 5=+w_sh, 6=+w_sill

    # Combine flat 4-pane windscreen + corner cheek panes + 7-point aft greenhouse + closed aft end cap
    # into a single connected watertight ExteriorGlass manifold (`main_canopy`).
    cg_verts: list[tuple[float, float, float]] = list(ws_foot)  # 0..4
    aft_idx0 = len(cg_verts)
    for r in aft_rings:
        cg_verts.extend(r)
    h0, h1, h2, h3, h4, h5, h6 = [aft_idx0 + k for k in range(7)]
    cg_faces = [
        (0, h1, h0),       # Port lower side triangular cheek sill->shoulder->aft
        (0, 1, h2, h1),    # Port angled flat quarter pane (FL2, FL1 -> HL2, HL1)
        (1, 2, h3, h2),    # Port flat raked main pilot windscreen (FL1, FC -> HL2, HC)
        (2, 3, h4, h3),    # Starboard flat raked main windscreen (FC, FR1 -> HR2, HC)
        (3, 4, h5, h4),    # Starboard angled flat quarter pane (FR1, FR2 -> HR1, HR2)
        (4, h6, h5),       # Starboard lower side triangular cheek
    ]
    # Aft boxy greenhouse longitudinal strips between s = 2.76 .. 5.92
    for ri in range(len(aft_rings) - 1):
        b0 = aft_idx0 + ri * 7
        b1 = aft_idx0 + (ri + 1) * 7
        for j in range(6):
            cg_faces.append((b0 + j, b0 + j + 1, b1 + j + 1, b1 + j))
    # Watertight closed aft bulkhead glass cap at s = 5.92 (aft_rings[-1])
    last0 = aft_idx0 + (len(aft_rings) - 1) * 7
    cg_faces.append(tuple(last0 + k for k in range(7)))
    # Side sill 2 cm drop skirts along aft_rings j=0 and j=6 so CanopyGlass nests cleanly inside CanopySillDeck
    drop_z = sill_z - 0.020
    drop_l0 = len(cg_verts)
    cg_verts.extend([(aft_rings[ri][0][0], aft_rings[ri][0][1], drop_z) for ri in range(len(aft_rings))])
    drop_r0 = len(cg_verts)
    cg_verts.extend([(aft_rings[ri][6][0], aft_rings[ri][6][1], drop_z) for ri in range(len(aft_rings))])
    for ri in range(len(aft_rings) - 1):
        b0 = aft_idx0 + ri * 7
        b1 = aft_idx0 + (ri + 1) * 7
        cg_faces.append((b0, b1, drop_l0 + ri + 1, drop_l0 + ri))
        cg_faces.append((b0 + 6, drop_r0 + ri, drop_r0 + ri + 1, b1 + 6))
    # Watertight front foot sill bridge at y_foot -> bottom deck so front foot seals inside hull
    bot_verts = [(x, y, drop_z) for x, y, _ in ws_foot]
    b0_sill = len(cg_verts)
    cg_verts.extend(bot_verts)
    for k in range(4):
        cg_faces.append((k, k + 1, b0_sill + k + 1, b0_sill + k))

    mesh_object("CanopyGlass", cg_verts, cg_faces, exterior, mats["glass"],
                smooth=False, split_angle_deg=25.0)

    # 2. Structural Straight Greenhouse Frames / Mullions (ExteriorFrame)
    frame_rings_ext = [canopy_ring_7(s, offset=0.016) for s in canopy_sts]
    eh = frame_rings_ext[0]
    ef = [(p[0], p[1], p[2] + 0.004) for p in ws_foot]
    # Front windscreen perimeter & 3 authentic vertical mullions (no diagonal V-trusses across quarter panes)
    clean_tube("WindscreenFootSill", ef, 0.018, exterior, mats["frame"], sides=6)
    clean_tube("WindscreenHeaderBow", eh, 0.020, exterior, mats["frame"], sides=6)
    for pf, ph, tag in (
        (ef[1], eh[2], "MullionPLTop"),
        (ef[2], eh[3], "MullionCenter"),
        (ef[3], eh[4], "MullionPRTop"),
    ):
        clean_tube(f"Windscreen{tag}", [pf, ph], 0.015, exterior, mats["frame"], sides=6)
    # Aft transverse canopy bows & longitudinal rails
    for bi, s_bow in enumerate(canopy_sts[1:], start=1):
        r_tube = 0.020 if s_bow == 5.92 else 0.015
        clean_tube(f"CanopyBow_{s_bow:.2f}", frame_rings_ext[bi], r_tube, exterior, mats["frame"], sides=6)
    for idx_j, r_long in ((0, 0.020), (1, 0.015), (2, 0.015), (3, 0.016), (4, 0.015), (5, 0.015), (6, 0.020)):
        pts = [r[idx_j] for r in frame_rings_ext]
        clean_tube(f"CanopyLong_{idx_j}", pts, r_long, exterior, mats["frame"], sides=6)

    # 3. Iconic Blown Side Observation Blisters on Lancaster pilot/engineer side panes (s = 3.15..3.80)
    blis_zc = 1.48 + dz  # 1.305 m
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        blis_rings = []
        for i in range(7):
            u = i / 6.0
            bulge = 0.105 * math.sin(u * math.pi * 0.5)
            rad_s = 0.30 * math.cos(u * math.pi * 0.5)
            rad_z = 0.16 * math.cos(u * math.pi * 0.5)
            ring = []
            for k in range(16):
                ka = math.tau * k / 16.0
                s_p = 3.48 + rad_s * math.cos(ka)
                z_p = blis_zc + rad_z * math.sin(ka)
                t_z = max(0.0, min(1.0, (z_p - sill_z) / (1.76 + dz - sill_z)))
                w_p, _, _, _ = fuselage_station_at(_y(s_p))
                w_sill = w_p * 0.92 + 0.012
                w_pane = w_sill * (1.0 - t_z) + (w_sill * 0.785) * t_z
                ring.append((sign * (w_pane + bulge), _y(s_p), z_p))
            blis_rings.append(ring)
        loft(f"CanopySideBlister{side}", blis_rings, exterior, mats["glass"],
             cap_start=False, cap_end=True, split_angle_deg=55.0)
        clean_tube(f"CanopySideBlisterFrame{side}", blis_rings[0] + blis_rings[0][:1],
                   0.012, exterior, mats["frame"], sides=6)

    # Recessed flush side fuselage windows (forward navigator & aft fuselage — uses exact _fuselage_n_up!)
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        for label, s0, s1, z0, z1 in (
            ("NavWin", 2.40, 3.05, 0.36, 0.76),
            ("MidWin1", 6.55, 7.15, 0.50, 0.84),
            ("MidWin2", 7.45, 8.05, 0.50, 0.84),
        ):
            def _win_pt(u, v, s0=s0, s1=s1, z0=z0, z1=z1, sign=sign, off=0.014):
                s_p = s0 + (s1 - s0) * u
                z_p = z0 + (z1 - z0) * v
                y_p = _y(s_p)
                w, z_top, z_bot, mid = fuselage_station_at(y_p)
                n = _fuselage_n_up(s_p) if z_p >= mid else 3.2
                rad = (z_top - mid) if z_p >= mid else (mid - z_bot)
                t = min(0.98, abs((z_p - mid) / max(rad, 1e-4)))
                x_p = sign * ((w + off) * (max(0.0, 1.0 - t ** n) ** (1.0 / n)))
                return (x_p, y_p, z_p)

            patch(f"{label}Back{side}", lambda u, v, f=_win_pt: f(u, v, off=0.007),
                  exterior, mats, pane="cockpit_dark", div=4, frame_r=0.0)
            patch(f"{label}{side}", lambda u, v, f=_win_pt: f(u, v, off=0.015),
                  exterior, mats, pane="window", div=4, frame_r=0.010)

    # Flush 33-ft belly bomb-bay door seam rails (s = 3.2..13.2)
    for angle in (232, 270, 308):
        clean_tube(
            f"BombBaySeam_{angle}",
            [fuselage_surface_point(_y(s), math.radians(angle), offset=0.004)
             for s in (3.2, 4.8, 6.6, 8.4, 10.2, 11.8, 13.2)],
            0.008, exterior, mats["frame"], sides=5,
        )

    # Ventral H2S ground-mapping radar blister radome (under upswept aft-mid belly behind bomb bay)
    # Conforms to upswept belly at s = 13.55..15.28, reaching Z = -1.45 m flush with bomb-bay datum
    h2s_profile = (
        (13.55, 0.14, 0.05),
        (13.78, 0.34, 0.22),
        (14.08, 0.44, 0.36),
        (14.42, 0.45, 0.40),
        (14.74, 0.41, 0.34),
        (15.02, 0.28, 0.20),
        (15.20, 0.12, 0.07),
        (15.28, 0.03, 0.02),
    )
    h2s_rings = []
    for s_h, rx_h, depth_h in h2s_profile:
        _, _, z_bot, _ = fuselage_station_at(_y(s_h))
        ring = []
        for i in range(20):
            ang = math.tau * i / 20.0
            ca, sa = math.cos(ang), math.sin(ang)
            zz = (z_bot + 0.06) if sa >= 0.0 else (z_bot + 0.03 + depth_h * sa)
            ring.append((rx_h * ca, _y(s_h), zz))
        h2s_rings.append(ring)
    loft("H2SRadome", h2s_rings, exterior, mats["radome"],
         cap_start=True, cap_end=True, split_angle_deg=50.0)
    flange_pts = []
    for s_h, rx_h, _ in h2s_profile[1:-1]:
        _, _, z_bot, _ = fuselage_station_at(_y(s_h))
        flange_pts.append((rx_h * 1.02, _y(s_h), z_bot + 0.015))
    for s_h, rx_h, _ in reversed(h2s_profile[1:-1]):
        _, _, z_bot, _ = fuselage_station_at(_y(s_h))
        flange_pts.append((-rx_h * 1.02, _y(s_h), z_bot + 0.015))
    clean_tube("H2SFlange", flange_pts + flange_pts[:1], 0.014, exterior, mats["frame"], sides=6)


# ---------------------------------------------------------------------------
# Wings, Tailplane, Twin Oval Vertical Fins & Cleanly Separated Control Surfaces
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
    yc, yt, _ = naca_offset(WING_CAMBER, 0.4, wing_thickness(t), chord_fraction)
    offset = yc + yt if upper else yc - yt
    dy = -chord_fraction * chord
    dz = offset * chord
    twist = math.radians(-1.2) * (abs(t) ** 1.3)
    dz_inc = (0.5 - chord_fraction) * chord * math.tan(WING_INCIDENCE)
    return (
        x,
        le_y + dy * math.cos(twist) - (dz + dz_inc) * math.sin(twist),
        z_center + (dz + dz_inc) * math.cos(twist) + dy * math.sin(twist),
    )


def wing_panel_loft(name: str, ts: list[float], c0: float, c1: float, exterior, mat, n_chord: int = 14):
    fs = [c0 + (c1 - c0) * (1.0 - math.cos(math.pi * i / n_chord)) / 2.0
          for i in range(n_chord + 1)]
    loop = [(f, True) for f in fs]
    if c1 >= 0.999:
        loop[-1] = (1.0 - 1e-5, True)
    loop += [(f, False) for f in reversed(fs) if 0.0 < f < 1.0]
    rings = [[wing_point(t, f, top) for f, top in loop] for t in ts]
    return loft(name, rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=36.0)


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


def tail_point(x: float, f: float, upper: bool):
    le_y, te_y = tail_edges(x)
    chord = max(le_y - te_y, 0.004)
    zc = tail_z(x)
    yc, yt, _ = naca_offset(0.0, 0.4, TAIL_THICKNESS, f)
    return (x, le_y - f * chord, zc + (yc + (yt if upper else -yt)) * chord)


def tail_panel_loft(name: str, xs: list[float], c0: float, c1: float, exterior, mat, n_chord: int = 12):
    fs = [c0 + (c1 - c0) * (1.0 - math.cos(math.pi * i / n_chord)) / 2.0
          for i in range(n_chord + 1)]
    loop = [(f, True) for f in fs]
    if c1 >= 0.999:
        loop[-1] = (1.0 - 1e-5, True)
    loop += [(f, False) for f in reversed(fs) if 0.0 < f < 1.0]
    rings = [[tail_point(x, f, top) for f, top in loop] for x in xs]
    return loft(name, rings, exterior, mat, cap_start=True, cap_end=True, split_angle_deg=36.0)


def fin_thickness(z_d: float) -> float:
    for i in range(len(_FIN_WIDTHS) - 1):
        z0, t0 = _FIN_WIDTHS[i]
        z1, t1 = _FIN_WIDTHS[i + 1]
        if z0 <= z_d <= z1:
            f = (z_d - z0) / (z1 - z0)
            return t0 + (t1 - t0) * f
    return _FIN_WIDTHS[-1][1] if z_d >= _FIN_WIDTHS[-1][0] else _FIN_WIDTHS[0][1]


def build_surfaces(exterior, mats):
    mat = mats["airframe"]
    rudder_root = empty("Rudder", (0.0, _y(RUDDER_HINGE_S), 0.95), exterior)

    for sign, side in ((-1.0, "L"), (1.0, "R")):
        # Split wing cleanly into Centre, Inner (flap cut), Outer (aileron cut), Tip
        # Physical 6 mm hinge gap -> zero Z-fighting!
        t_break = WING_BREAK_X / SPAN_HALF  # ~0.270
        wing_specs = (
            ("WingCentre", 0.0, 0.12, 1.0, None),
            ("WingInner", 0.12, 0.56, 0.75, "Flap"),
            ("WingOuter", 0.56, 0.95, 0.74, "Aileron"),
            ("WingTip", 0.95, 1.00, 1.0, None),
        )
        for label, t0, t1, split, moving in wing_specs:
            n_st = 14 if (t1 - t0) > 0.30 else 8
            raw_ts = [t0 + (t1 - t0) * i / (n_st - 1) for i in range(n_st)]
            if t0 < t_break < t1:
                raw_ts = sorted(set(raw_ts + [t_break]))
            ts = [sign * t for t in raw_ts]
            fixed = wing_panel_loft(label + side, ts, 0.0, split, exterior, mat, n_chord=13)
            set_part_tag(fixed, 1)

            if moving:
                t_mid = sign * 0.5 * (t0 + t1)
                hinge_pt = wing_point(t_mid, split, True)
                hinge_lo = wing_point(t_mid, split, False)
                hinge_mid = (hinge_pt[0], hinge_pt[1], 0.5 * (hinge_pt[2] + hinge_lo[2]))
                node = empty(moving + side, hinge_mid, exterior)
                ctrl = wing_panel_loft(f"{moving}Surface{side}", ts, split + 0.004, 1.0,
                                       exterior, mat, n_chord=8)
                set_part_tag(ctrl, 5)
                parent_keep(ctrl, node)

        # Under-wing streamlined flap hinge fairings along inner trailing spar (tag=7)
        for idx, fx in enumerate((2.15, 4.95, 6.20, 8.55)):
            t_f = sign * (fx / SPAN_HALF)
            _, chord, le_y, _ = wing_planform(t_f)
            p_lo = wing_point(t_f, 0.74, False)
            hinge_rings = []
            for df, rw, rh, dz in (
                (-0.07, 0.014, 0.014, 0.015),
                (-0.01, 0.038, 0.050, -0.026),
                (0.07, 0.042, 0.055, -0.038),
                (0.16, 0.030, 0.040, -0.022),
                (0.22, 0.010, 0.012, -0.005),
            ):
                cy = le_y - (0.74 + df) * chord
                cz = p_lo[2] + dz
                hinge_rings.append(ellipse_y(sign * fx, cy, cz, rw, rh, n=10))
            hf = loft(f"FlapHinge{side}{idx}", hinge_rings, exterior, mat,
                      cap_start=True, cap_end=True, split_angle_deg=45.0)
            set_part_tag(hf, 7)

        # Tailplane & cleanly separated Elevator (zero Z-fighting!)
        xs_tail = [sign * x for x in span_stations(TAIL_SPAN_HALF, 13, 0.08)]
        tp = tail_panel_loft("Tailplane" + side, xs_tail, 0.0, 0.68, exterior, mat, n_chord=11)
        set_part_tag(tp, 3)

        x_mid = sign * 0.52 * TAIL_SPAN_HALF
        el_hinge = tail_point(x_mid, 0.68, True)
        el_node = empty("Elevator" + side, (el_hinge[0], el_hinge[1], tail_z(x_mid)), exterior)
        xs_el = [sign * x for x in span_stations(0.96 * TAIL_SPAN_HALF, 10, 0.35)]
        el = tail_panel_loft(f"ElevatorSurface{side}", xs_el, 0.686, 1.0, exterior, mat, n_chord=7)
        set_part_tag(el, 5)
        parent_keep(el, el_node)

        # Iconic twin oval Lancaster vertical fins & cleanly separated rudders (8 mm gap -> zero Z-fighting!)
        x_fin = sign * FIN_X

        def fin_ring(z_d: float, le_s: float, te_s: float, moving: bool):
            z_w = _z(z_d)
            hinge_s = RUDDER_HINGE_S
            if moving:
                a_s = max(le_s + 0.06, hinge_s + 0.008)
                b_s = max(te_s, a_s + 0.02)
            else:
                a_s = le_s
                b_s = min(te_s, hinge_s - 0.002)
                b_s = max(b_s, a_s + 0.04)
            le_y = _y(a_s)
            te_y = _y(b_s)
            chord = max(le_y - te_y, 0.03)
            half_w = 0.5 * fin_thickness(z_d) * (0.68 if moving else 1.0)
            return [
                (
                    x_fin + half_w * math.sin(t),
                    le_y - chord * (1.0 - math.cos(t)) * 0.5,
                    z_w,
                )
                for t in (math.tau * i / 24 for i in range(24))
            ]

        fin_obj = loft("Fin" + side, [fin_ring(*row, False) for row in _FIN_STATIONS],
                       exterior, mat, cap_start=True, cap_end=True, split_angle_deg=36.0)
        set_part_tag(fin_obj, 4)

        rud_rows = [row for row in _FIN_STATIONS if row[2] > RUDDER_HINGE_S + 0.025]
        rud_obj = loft("Rudder" + side, [fin_ring(*row, True) for row in rud_rows],
                       exterior, mat, cap_start=True, cap_end=True, split_angle_deg=36.0)
        set_part_tag(rud_obj, 5)
        parent_keep(rud_obj, rudder_root)

        # Fin-to-rudder hinge brackets (aligned to Z = -0.96 .. +2.86 m oval fin)
        for z_h in (-0.30, 0.95, 2.15):
            box(f"FinHinge{side}_{z_h:.1f}", (x_fin, _y(RUDDER_HINGE_S), z_h),
                (0.080, 0.055, 0.024), exterior, mats["metal_strut"])


# ---------------------------------------------------------------------------
# 4x Rolls-Royce Merlin XX Inline Nacelles, Chin Radiators, Exhausts & Props
# ---------------------------------------------------------------------------


def nacelle_centre_z(st: float, base: float) -> float:
    f = min(1.0, max(0.0, (st - 5.0) / (10.4 - 5.0)))
    f = f * f * (3.0 - 2.0 * f)
    return base + 0.14 * f


def build_engines(exterior, mats):
    """4x Rolls-Royce Merlin XX liquid-cooled V-12 inline nacelles:
    - Streamlined inline cowlings tapering cleanly to matte-black spinner backplates
    - Deep boxy under-chin coolant radiator baths with honeycomb cores, splitters & exit shutters
    - Under-chin carburetor air intake scoops
    - Twin 6-stack (12-stack per engine) shrouded flame-damping exhaust manifolds on BOTH flanks
    - 4x 3-blade de Havilland Hydromatic paddle-blade propellers with yellow warning tips
    """
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        for k, (x0, z0, front, rear, radius) in enumerate(zip(
                NACELLE_X, NACELLE_Z, NACELLE_FRONT_S, NACELLE_REAR_S, NACELLE_RADIUS)):
            tag = f"{side}{k + 1}"
            x = sign * x0
            is_inner = (k == 0)

            # 1. Streamlined Rolls-Royce Merlin XX inline V-12 cowling & aft fairing
            # Spec 0136/0138: Inboard nacelles (NacelleL1/R1) carry the authentic deep boat-hull
            # undercarriage bay belly (Z_bot = -1.45 m along Y = +1.22..-1.76 m) housing the 1.60 m
            # stowed Dunlop tyre cleanly inside the skin (no shallow-nacelle bulged door crutch!).
            if is_inner:
                inner_profile = [
                    # (s, rx, z_top, z_bot, z_mid, n_up, n_lo)
                    (front - 0.02, 0.34, z0 + 0.34, z0 - 0.34, z0, 2.2, 2.2),
                    (front + 0.08, 0.48, z0 + 0.44, z0 - 0.48, z0 - 0.02, 2.3, 2.5),
                    (front + 0.28, radius * 0.94, z0 + 0.55, z0 - 0.60, z0 - 0.03, 2.3, 2.7),
                    (front + 0.72, radius, z0 + 0.60, z0 - 0.66, z0 - 0.03, 2.3, 2.8),
                    (front + 1.35, radius, z0 + 0.60, z0 - 0.72, z0 - 0.06, 2.3, 2.8),
                    (5.15, 0.63, 0.28, -1.16, -0.35, 2.3, 3.0),
                    (5.75, 0.61, 0.34, -1.39, -0.42, 2.3, 3.2),
                    (5.96, 0.60, 0.36, -1.44, -0.44, 2.3, 3.4),  # Front wheel-well bulkhead (Y=+1.23)
                    (6.80, 0.59, 0.38, -1.45, -0.44, 2.3, 3.4),  # Mid wheel-well (Y=+0.39)
                    (7.65, 0.58, 0.36, -1.45, -0.44, 2.3, 3.4),  # Forward of stowed tyre (Y=-0.46)
                    (8.40, 0.57, 0.32, -1.45, -0.44, 2.3, 3.4),  # Under stowed tyre ctr (Y=-1.21)
                    (9.05, 0.55, 0.24, -1.41, -0.42, 2.3, 3.4),  # Aft edge of gear bay (Y=-1.86)
                    (9.38, 0.46, 0.14, -1.24, -0.38, 2.3, 3.0),  # Smooth Lancaster canoe aft cone
                    (9.72, 0.34, 0.02, -0.96, -0.34, 2.3, 2.6),
                    (10.02, 0.18, -0.10, -0.62, -0.30, 2.2, 2.4),
                    (10.26, 0.04, -0.22, -0.34, -0.28, 2.0, 2.0),  # Streamlined aft teardrop at wing TE
                ]
                nac_rings = [
                    asymmetric_nacelle_ring(x, _y(st), zt, zb, rx, zm, n_upper=nu, n_lower=nl, count=28)
                    for st, rx, zt, zb, zm, nu, nl in inner_profile
                ]
            else:
                nac_profile = [
                    # (s, rx, rz_scale, dz_extra)
                    (front - 0.02, 0.34, 1.00, 0.00),
                    (front + 0.08, 0.48, 0.96, -0.02),
                    (front + 0.28, radius * 0.94, 0.96, -0.03),
                    (front + 0.72, radius, 0.96, -0.02),
                    (front + 1.35, radius, 0.95, -0.01),
                    (5.85, radius * 0.97, 0.94, 0.00),
                    (6.85, radius * 0.90, 0.88, 0.02),
                    (7.80, radius * 0.68, 0.80, 0.04),
                    (8.95, 0.34, 0.84, 0.06),
                    (rear - 0.30, 0.16, 0.78, 0.02),
                    (rear, 0.03, 0.65, 0.05),
                ]
                nac_rings = [
                    superellipse_ring(x, _y(st), nacelle_centre_z(st, z0) + dze,
                                      rx, rx * rzs, n_upper=2.3, n_lower=2.8, count=28)
                    for st, rx, rzs, dze in nac_profile
                ]
            nac = loft(f"Nacelle{tag}", nac_rings, exterior, mats["airframe"],
                       cap_start=True, cap_end=True, split_angle_deg=36.0)
            set_part_tag(nac, 2)

            # 2. Iconic Deep Boxy Under-Chin Merlin Coolant Radiator Bath!
            # Positioned cleanly under the nose of each Merlin cowling (front+0.12 .. front+1.90)
            rad_s0 = front + 0.12
            rad_profile = [
                # (s, rx, rz, z_offset_below_z0)
                (rad_s0 + 0.00, 0.34, 0.25, -0.55),  # Front intake mouth
                (rad_s0 + 0.14, 0.42, 0.30, -0.60),  # Full boxy radiator bath
                (rad_s0 + 0.68, 0.43, 0.30, -0.60),
                (rad_s0 + 1.25, 0.40, 0.27, -0.57),
                (rad_s0 + 1.62, 0.34, 0.18, -0.50),  # Exit duct throat
                (rad_s0 + 1.92, 0.12, 0.06, -0.44),  # Faired into lower nacelle
            ]
            rad_rings = [
                superellipse_ring(x, _y(st), z0 + dz_r, rx_r, rz_r,
                                  n_upper=3.2, n_lower=3.8, count=20)
                for st, rx_r, rz_r, dz_r in rad_profile
            ]
            rad_bath = loft(f"ChinRadiator{tag}", rad_rings, exterior, mats["airframe"],
                            cap_start=False, cap_end=True, split_angle_deg=40.0)
            set_part_tag(rad_bath, 2)

            # Rolled metallic radiator intake lip + dark honeycomb radiator core + horizontal splitter
            lip_rings = [
                superellipse_ring(x, _y(rad_s0 - 0.015), z0 - 0.55, 0.335, 0.245, 3.2, 3.8, 20),
                superellipse_ring(x, _y(rad_s0 + 0.045), z0 - 0.56, 0.360, 0.265, 3.2, 3.8, 20),
                superellipse_ring(x, _y(rad_s0 + 0.085), z0 - 0.56, 0.295, 0.205, 3.2, 3.8, 20),
            ]
            loft(f"RadiatorLip{tag}", lip_rings, exterior, mats["metal_hub"],
                 cap_start=False, cap_end=False, split_angle_deg=44.0)
            box(f"RadiatorCore{tag}", (x, _y(rad_s0 + 0.12), z0 - 0.56),
                (0.50, 0.06, 0.34), exterior, mats["radiator_core"])
            box(f"RadiatorSplitter{tag}", (x, _y(rad_s0 + 0.07), z0 - 0.56),
                (0.50, 0.10, 0.016), exterior, mats["metal_strut"])
            # Vertical radiator support vanes tucked cleanly inside the intake mouth
            for vx in (-0.15, 0.0, 0.15):
                box(f"RadiatorVane{tag}_{vx:+.2f}", (x + vx, _y(rad_s0 + 0.08), z0 - 0.56),
                    (0.015, 0.08, 0.28), exterior, mats["metal_strut"])
            # Dark exit duct mouth + hinged radiator cooling exit shutter flap
            box(f"RadiatorExitBore{tag}", (x, _y(rad_s0 + 1.56), z0 - 0.52),
                (0.54, 0.14, 0.16), exterior, mats["exhaust_bore"])
            box(f"RadiatorShutter{tag}", (x, _y(rad_s0 + 1.62), z0 - 0.64),
                (0.56, 0.26, 0.022), exterior, mats["hot_steel"],
                rotation=(math.radians(-14.0), 0.0, 0.0))

            # 3. Under-Chin Carburetor Air Intake Scoop (compact teardrop scoop tucked ahead of radiator)
            carb_rings = [
                ellipse_y(x, _y(front + 0.04), z0 - 0.34, 0.095, 0.065, 14),
                ellipse_y(x, _y(front + 0.22), z0 - 0.37, 0.125, 0.080, 14),
                ellipse_y(x, _y(front + 0.55), z0 - 0.39, 0.075, 0.055, 14),
            ]
            carb = loft(f"CarbScoop{tag}", carb_rings, exterior, mats["airframe"],
                        cap_start=False, cap_end=True, split_angle_deg=44.0)
            set_part_tag(carb, 2)
            cylinder(f"CarbCore{tag}", (x, _y(front + 0.07), z0 - 0.34), 0.075, 0.04,
                     exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=12)

            # 4. Iconic 12-Stack Shrouded Night Flame-Damping Exhaust Manifolds (BOTH Flanks!)
            # Each Merlin XX bank has 6 exhaust stubs covered by a long matte sheet-metal glare shroud
            for f_side, f_tag in ((-1.0, "Port"), (1.0, "Stbd")):
                ex_z = z0 + 0.05
                ex_x_base = x + f_side * (radius * 0.92)
                # Long horizontal Bomber Command flame-damper glare shroud along engine bank
                shroud_rings = [
                    superellipse_ring(ex_x_base + f_side * 0.035, _y(front + 0.32), ex_z, 0.035, 0.052, 2.5, 2.5, 10),
                    superellipse_ring(ex_x_base + f_side * 0.078, _y(front + 0.44), ex_z, 0.062, 0.072, 2.8, 2.8, 10),
                    superellipse_ring(ex_x_base + f_side * 0.082, _y(front + 1.56), ex_z, 0.064, 0.074, 2.8, 2.8, 10),
                    superellipse_ring(ex_x_base + f_side * 0.038, _y(front + 1.68), ex_z, 0.038, 0.050, 2.5, 2.5, 10),
                ]
                loft(f"ExhaustShroud{tag}{f_tag}", shroud_rings, exterior, mats["exhaust"],
                     cap_start=True, cap_end=True, split_angle_deg=44.0)
                # Heat-shield flange strip behind shroud
                box(f"ExhaustPlate{tag}{f_tag}", (ex_x_base + f_side * 0.015, _y(front + 1.00), ex_z),
                    (0.020, 1.32, 0.145), exterior, mats["hot_steel"])
                # 6 individual short stub tips protruding slightly below the flame-damper hood
                for si in range(6):
                    st_e = front + 0.46 + si * 0.21
                    p0 = (ex_x_base + f_side * 0.03, _y(st_e), ex_z - 0.02)
                    p1 = (ex_x_base + f_side * 0.115, _y(st_e + 0.09), ex_z - 0.055)
                    cylinder_between(f"ExhaustStub{tag}{f_tag}_{si}", p0, p1, 0.025,
                                     exterior, mats["exhaust"], vertices=7)
                    cylinder(f"ExhaustBore{tag}{f_tag}_{si}", p1, 0.017, 0.016,
                             exterior, mats["exhaust_bore"], axis=(0, 1, 0), vertices=6)

            # 5. 3-Blade de Havilland Hydromatic Propeller + Matte-Black Parabolic Spinner
            prop_s = PROP_S[k]
            spinner_s = SPINNER_TIP_S[k]
            prop = empty(f"Propeller{tag}", (x, _y(prop_s), z0), exterior)

            # Smooth parabolic matte-black spinner (NO "Blades" in name -> stays in silhouette!)
            spin_rings = [
                ellipse_y(x, _y(st_sp), z0, r_sp, r_sp, 22)
                for st_sp, r_sp in (
                    (spinner_s, 0.022),
                    (spinner_s + 0.05, 0.115),
                    (spinner_s + 0.12, 0.205),
                    (spinner_s + 0.20, 0.275),
                    (spinner_s + 0.28, 0.318),
                    (front - 0.025, 0.340),
                )
            ]
            spinner = loft(f"Spinner{tag}", spin_rings, exterior, mats["spinner"],
                           cap_start=True, cap_end=True, split_angle_deg=45.0)
            parent_keep(spinner, prop)

            # Brushed satin aluminum spinner backplate ring
            backplate = cylinder(f"SpinnerBackplate{tag}", (x, _y(front - 0.022), z0),
                                 0.344, 0.022, exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=22)
            parent_keep(backplate, prop)

            # 3 broad de Havilland Hydromatic paddle blades with machined root cuffs & RAF yellow tips
            blade_sec = (
                (-0.50, 0.00), (-0.34, 0.42), (-0.08, 0.50), (0.22, 0.40), (0.46, 0.14),
                (0.50, 0.00), (0.44, -0.14), (0.14, -0.34), (-0.18, -0.38), (-0.40, -0.28),
            )
            blade_stations = (
                (0.24, 0.145, 48.0, 0.064),
                (0.48, 0.235, 40.0, 0.052),
                (0.84, 0.305, 33.0, 0.042),
                (1.24, 0.310, 26.5, 0.034),
                (1.60, 0.265, 22.0, 0.026),
                (1.81, 0.205, 19.0, 0.020),
                (1.92, 0.135, 17.5, 0.015),
                (PROP_RADIUS, 0.055, 16.0, 0.010),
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
                    cz = z0 + rz * r
                    cdir = (tx * math.cos(a), math.sin(a), tz * math.cos(a))
                    hdir = (-tx * math.sin(a), math.cos(a), -tz * math.sin(a))
                    b_rings.append([
                        (
                            cx + cdir[0] * chord * sc + hdir[0] * thick * sh,
                            _y(prop_s) + cdir[1] * chord * sc + hdir[1] * thick * sh,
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
                    if math.hypot(pc.x - x, pc.z - z0) > 1.81:
                        poly.material_index = 1
                blade_meshes.append(blade)

                cuff = cylinder_between(
                    f"PropellerBladesCuff{tag}_{j}",
                    (x + rx * 0.20, _y(prop_s), z0 + rz * 0.20),
                    (x + rx * 0.34, _y(prop_s), z0 + rz * 0.34),
                    0.062, exterior, mats["metal_strut"], vertices=10,
                )
                cuff_meshes.append(cuff)

            parent_keep(join_meshes(f"PropellerBlades{tag}", blade_meshes, exterior), prop)
            parent_keep(join_meshes(f"PropellerBladesCuffs{tag}", cuff_meshes, exterior), prop)


# ---------------------------------------------------------------------------
# Articulated Dowty Twin-Strut Main Gear & Castoring Tailwheel (Exact Contacts)
# ---------------------------------------------------------------------------


def build_gear(exterior, mats):
    # --- 1. Heavy Dowty Twin-Strut Main Undercarriage (GearMainL, GearMainR) ---
    for side_sign, suffix in ((-1.0, "L"), (1.0, "R")):
        tag = f"Main{suffix}"
        x = side_sign * MAIN_LEG_X
        wy = _y(MAIN_WHEEL_S)
        top_z = -0.82
        radius = MAIN_WHEEL_RADIUS  # 0.72 m -> bottom at EXACT -2.540 m!
        width = 0.40
        axle_z = MAIN_AXLE_Z  # -1.820 m
        node = empty(f"Gear{tag}", (x, wy - 0.12, top_z), exterior)

        # Dark recessed wheel-well cavity liner inside inner nacelle (static, inside contour)
        box(f"NacelleWell{tag}", (x, wy - 0.65, top_z + 0.04), (0.86, 1.85, 0.16),
            exterior, mats["exhaust_bore"])

        strut_parts = []
        chrome_parts = []
        hub_parts = []
        dark_parts = []

        # Upper trunnion cross-beam + mid cross-brace
        strut_parts.append(cylinder(f"GearTrunnion{tag}", (x, wy - 0.16, top_z),
                                    0.068, 0.68, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=12))
        strut_parts.append(cylinder(f"GearCrossBeam{tag}", (x, wy - 0.08, -1.30),
                                    0.044, 0.56, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))

        # Twin heavy Dowty oleo struts + chrome pistons + aft folding retraction drag struts
        for delta in (-0.28, 0.28):
            p_top = (x + delta, wy - 0.16, top_z)
            p_mid = (x + delta * 0.90, wy - 0.06, -1.44)
            p_bot = (x + delta * 0.80, wy, axle_z)
            strut_parts.append(cylinder_between(f"GearOleo{tag}_{delta:+.2f}", p_top, p_mid,
                                                0.078, exterior, mats["metal_strut"], vertices=14))
            hub_parts.append(cylinder(f"GearCollar{tag}_{delta:+.2f}", p_mid, 0.095, 0.085,
                                      exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=12))
            chrome_parts.append(cylinder_between(f"GearPiston{tag}_{delta:+.2f}", p_mid, p_bot,
                                                 0.054, exterior, mats["chrome"], vertices=12))
            # Aft folding retraction strut & hydraulic jack
            strut_parts.append(cylinder_between(
                f"GearRetractStrut{tag}_{delta:+.2f}",
                (x + delta * 0.88, wy - 1.08, top_z + 0.02),
                (x + delta * 0.90, wy - 0.06, -1.36),
                0.040, exterior, mats["metal_strut"], vertices=10,
            ))

        # Diagonal X-bracing between twin Dowty legs + hinged torque scissor links
        strut_parts.append(cylinder_between(
            f"GearDiagBraceA{tag}",
            (x - 0.25, wy - 0.14, -0.94),
            (x + 0.24, wy - 0.08, -1.34),
            0.026, exterior, mats["metal_strut"], vertices=8,
        ))
        strut_parts.append(cylinder_between(
            f"GearDiagBraceB{tag}",
            (x + 0.25, wy - 0.14, -0.94),
            (x - 0.24, wy - 0.08, -1.34),
            0.026, exterior, mats["metal_strut"], vertices=8,
        ))
        knee = (x + 0.24, wy - 0.28, -1.62)
        strut_parts.append(cylinder_between(f"GearScissorUp{tag}", (x + 0.24, wy - 0.08, -1.46), knee,
                                            0.020, exterior, mats["metal_strut"], vertices=8))
        strut_parts.append(cylinder_between(f"GearScissorLo{tag}", knee, (x + 0.23, wy - 0.04, -1.78),
                                            0.020, exterior, mats["metal_strut"], vertices=8))
        hub_parts.append(cylinder(f"GearScissorPin{tag}", knee, 0.026, 0.075,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=8))

        # Flexible hydraulic brake line routed cleanly down the inboard Dowty leg
        dark_parts.append(clean_tube(
            f"GearBrakeLine{tag}",
            [
                (x - side_sign * 0.30, wy - 0.14, -0.90),
                (x - side_sign * 0.31, wy - 0.11, -1.26),
                (x - side_sign * 0.30, wy - 0.10, -1.56),
                (x - side_sign * 0.24, wy - 0.04, axle_z),
            ],
            0.013, exterior, mats["dark"], sides=6,
        ))

        # Axle, cast bolted hub (8 bolts per side), hubcap & brake drum
        hub_parts.append(cylinder(f"GearAxle{tag}", (x, wy, axle_z), 0.068, width * 1.44,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=14))
        hub_parts.append(cylinder(f"GearHub{tag}", (x, wy, axle_z), radius * 0.50, width * 0.94,
                                  exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=22))
        strut_parts.append(cylinder(f"GearHubCap{tag}", (x, wy, axle_z), radius * 0.22, width * 1.08,
                                    exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=14))
        for bi in range(8):
            ba = math.tau * bi / 8.0
            for fs in (-1.0, 1.0):
                dark_parts.append(cylinder(
                    f"GearBolt{tag}_{bi}_{fs:+.0f}",
                    (x + fs * width * 0.48, wy + 0.24 * math.cos(ba), axle_z + 0.24 * math.sin(ba)),
                    0.020, 0.024, exterior, mats["dark"], axis=(1, 0, 0), vertices=6,
                ))

        # Contoured giant Dunlop main tyre (exact radius 0.72 m -> bottom at exact -2.540 m!)
        tyre = contoured_tyre(f"GearWheel{suffix}", (x, wy, axle_z), radius, width,
                              exterior, mats["tyre"], radial_seg=28)

        # Twin open hinged nacelle wheel-well bay doors (Night outside, RAF Grey-Green inside!)
        door_meshes = []
        for ds, dlbl in ((-1.0, "In"), (1.0, "Out")):
            door = box(
                f"GearBayDoor{tag}{dlbl}",
                (x + ds * 0.46, wy - 0.56, top_z - 0.24),
                (0.026, 1.82, 0.42),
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

    # --- 2. Fixed Castoring Tailwheel (GearTail, base mesh replaced by Stage 2 gear.toml) ---
    ny = _y(TAIL_WHEEL_S)
    t_top = -0.60
    t_rad = TAIL_WHEEL_RADIUS  # 0.26 m
    t_wid = 0.20
    t_axle = TAIL_AXLE_Z  # -1.440 m -> bottom at exact -1.700 m!
    tail_node = empty("GearTail", (0.0, ny + 0.08, t_top), exterior)

    t_struts = []
    t_chrome = []
    t_hubs = []

    t_struts.append(cylinder_between("GearTailOleo", (0.0, ny + 0.14, t_top), (0.0, ny + 0.06, -1.24),
                                     0.050, exterior, mats["metal_strut"], vertices=12))
    t_hubs.append(cylinder("GearTailCollar", (0.0, ny + 0.06, -1.24), 0.064, 0.055,
                           exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=10))
    t_chrome.append(cylinder_between("GearTailPiston", (0.0, ny + 0.06, -1.24), (0.0, ny + 0.02, -1.32),
                                     0.036, exterior, mats["chrome"], vertices=10))
    t_struts.append(box("GearTailCrown", (0.0, ny + 0.01, -1.32), (0.26, 0.08, 0.05),
                        exterior, mats["metal_strut"]))
    for fx in (-0.125, 0.125):
        t_struts.append(cylinder_between(f"GearTailFork_{fx:+.2f}", (fx, ny + 0.01, -1.32),
                                         (fx, ny, t_axle), 0.022, exterior, mats["metal_strut"], vertices=8))
    t_struts.append(cylinder_between("GearTailBrace", (0.0, ny + 0.44, t_top + 0.02),
                                     (0.0, ny + 0.08, -1.20), 0.026, exterior, mats["metal_strut"], vertices=8))
    t_hubs.append(cylinder("GearTailAxle", (0.0, ny, t_axle), 0.030, 0.28,
                           exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=10))
    t_hubs.append(cylinder("GearTailHub", (0.0, ny, t_axle), t_rad * 0.54, t_wid * 0.96,
                           exterior, mats["metal_hub"], axis=(1, 0, 0), vertices=16))
    t_struts.append(cylinder("GearTailHubCap", (0.0, ny, t_axle), t_rad * 0.25, t_wid * 1.10,
                             exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=10))
    t_tyre = contoured_tyre("GearTailWheel", (0.0, ny, t_axle), t_rad, t_wid,
                            exterior, mats["tyre"], radial_seg=24)

    parent_keep(maybe_join("GearStrutsTail", t_struts, exterior), tail_node)
    parent_keep(maybe_join("GearChromeTail", t_chrome, exterior), tail_node)
    parent_keep(maybe_join("GearHubsTail", t_hubs, exterior), tail_node)
    parent_keep(t_tyre, tail_node)


# ---------------------------------------------------------------------------
# Frazer-Nash FN.5 Nose, FN.50 Dorsal & FN.20 4-Gun Tail Turrets + Details
# ---------------------------------------------------------------------------


def build_browning_guns(prefix: str, xs: tuple[float, ...], p_start_yz: tuple[float, float],
                        p_end_yz: tuple[float, float], exterior, mats):
    """Build .303 Browning Mk II machine guns with breeches, perforated jackets & barrels."""
    p0_ref = Vector((0.0, p_start_yz[0], p_start_yz[1]))
    p1_ref = Vector((0.0, p_end_yz[0], p_end_yz[1]))
    p_dir = p1_ref - p0_ref
    length = p_dir.length
    u_dir = p_dir.normalized()
    for idx, gx in enumerate(xs):
        p0 = Vector((gx, p_start_yz[0], p_start_yz[1]))
        p_breech = p0 - u_dir * 0.14
        p_jkt = p0 + u_dir * (length * 0.44)
        p1 = p0 + u_dir * length
        cylinder_between(f"{prefix}Breech{idx}", tuple(p_breech), tuple(p0 + u_dir * 0.04),
                         0.030, exterior, mats["gun_metal"], vertices=7)
        cylinder_between(f"{prefix}Jacket{idx}", tuple(p0), tuple(p_jkt),
                         0.022, exterior, mats["gun_metal"], vertices=7)
        cylinder_between(f"{prefix}Barrel{idx}", tuple(p_jkt - u_dir * 0.02), tuple(p1),
                         0.014, exterior, mats["gun_metal"], vertices=7)


def build_turrets_and_details(exterior, mats):
    # --- 1. Frazer-Nash FN.5 Twin-.303 Nose Turret (upper nose above bomb-aimer blister!) ---
    # Sits cleanly at s = 0.52..1.44, z = 0.030..+1.050 (matching CC BY 3.0 3-view +1.05 m crown!)
    fn5_yc = _y(0.98)
    fn5_z0 = 0.030
    fn5_h = 1.02
    fn5_rings = [
        [(0.47 * w * math.cos(a), fn5_yc + 0.46 * w * math.sin(a), fn5_z0 + h * fn5_h)
         for a in (i * math.tau / 28 for i in range(28))]
        for h, w in (
            (0.00, 0.96),
            (0.18, 1.00),
            (0.50, 0.97),
            (0.72, 0.85),
            (0.88, 0.65),
            (1.00, 0.30),
        )
    ]
    loft("NoseTurret", fn5_rings, exterior, mats["glass"],
         cap_start=False, cap_end=True, split_angle_deg=50.0)
    clean_tube("NoseTurretSill", fn5_rings[0] + fn5_rings[0][:1], 0.020, exterior, mats["frame"], sides=6)
    clean_tube("NoseTurretMidRing", fn5_rings[2] + fn5_rings[2][:1], 0.014, exterior, mats["frame"], sides=6)
    for idx in (0, 4, 7, 11, 14, 18, 21, 25):
        clean_tube(f"NoseTurretBow{idx}", [ring[idx] for ring in fn5_rings], 0.013, exterior, mats["frame"], sides=6)
    # Turret metal base ring, gun cradle, ammo feed & seated nose gunner silhouette
    cylinder("NoseTurretBase", (0.0, fn5_yc, fn5_z0 + 0.040), 0.47, 0.08,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=24)
    box("NoseTurretCradle", (0.0, fn5_yc - 0.05, fn5_z0 + 0.35), (0.42, 0.30, 0.35),
        exterior, mats["cockpit_dark"])
    cylinder("NoseGunnerHead", (0.0, fn5_yc - 0.08, fn5_z0 + 0.66), 0.080, 0.15,
             exterior, mats["leather"], axis=(0, 0, 1), vertices=10)
    # Twin .303 Brownings pointing forward (stay inside s >= 0.01 so length stays exact 21.18 m!)
    build_browning_guns("Nose", (-0.16, 0.16), (_y(0.68), 0.38), (_y(0.03), 0.34), exterior, mats)

    # --- 2. Frazer-Nash FN.50 Twin-.303 Mid-Upper Dorsal Turret (s = 13.70) ---
    # Spec 0138: Sleek low-profile streamlined base fairing + compact FN.50 cupola
    # (spine Z = +1.31 m, cupola top Z = +1.86 m matching independent 3-view +1.86 m!)
    dy = _y(DORSAL_TURRET_S)
    _, d_top, _, _ = fuselage_station_at(dy)
    # Streamlined teardrop base fairing around the FN.50 ring on the dorsal spine (part_tag=0)
    dfair_rings = [
        ellipse_y(0.0, _y(st_df), d_top - 0.02 + dz_df, rx_df, rz_df, 20)
        for st_df, rx_df, rz_df, dz_df in (
            (12.82, 0.12, 0.03, 0.01),
            (13.15, 0.44, 0.09, 0.04),
            (13.45, 0.54, 0.11, 0.05),
            (13.70, 0.55, 0.11, 0.05),
            (13.98, 0.52, 0.10, 0.04),
            (14.32, 0.36, 0.07, 0.02),
            (14.62, 0.10, 0.02, 0.00),
        )
    ]
    dfair = loft("DorsalTurretFairing", dfair_rings, exterior, mats["airframe"],
                 cap_start=True, cap_end=True, split_angle_deg=48.0)
    set_part_tag(dfair, 0)

    d_base_z = d_top - 0.03  # 1.30 m on +1.33 m flat dorsal spine
    d_height = 0.655         # reaches +1.955 m matching CC BY 3.0 3-view (+1.96 m)!
    dorsal_rings = [
        [(0.50 * w * math.cos(a), dy + 0.50 * w * math.sin(a), d_base_z + h * d_height)
         for a in (i * math.tau / 28 for i in range(28))]
        for h, w in (
            (0.00, 1.00),
            (0.20, 1.00),
            (0.56, 0.96),
            (0.78, 0.85),
            (0.92, 0.64),
            (1.00, 0.32),
        )
    ]
    loft("DorsalTurret", dorsal_rings, exterior, mats["glass"],
         cap_start=False, cap_end=True, split_angle_deg=50.0)
    clean_tube("DorsalTurretSill", dorsal_rings[0] + dorsal_rings[0][:1], 0.022, exterior, mats["frame"], sides=6)
    clean_tube("DorsalTurretMidRing", dorsal_rings[2] + dorsal_rings[2][:1], 0.014, exterior, mats["frame"], sides=6)
    for idx in (0, 5, 9, 14, 19, 23):
        clean_tube(f"DorsalTurretBow{idx}", [ring[idx] for ring in dorsal_rings], 0.013, exterior, mats["frame"], sides=6)
    # Cast metallic fairing collar around dorsal turret base + interior cradle & gunner
    cylinder("DorsalTurretBase", (0.0, dy, d_base_z + 0.05), 0.51, 0.10,
             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=24)
    box("DorsalTurretCradle", (0.0, dy, d_base_z + 0.22), (0.46, 0.32, 0.24),
        exterior, mats["cockpit_dark"])
    cylinder("DorsalGunnerHead", (0.0, dy + 0.04, d_base_z + 0.40), 0.076, 0.14,
             exterior, mats["leather"], axis=(0, 0, 1), vertices=10)
    # Twin .303 Brownings pointing cleanly aft (pivot Z = +1.62 m)
    build_browning_guns("Dorsal", (-0.17, 0.17), (dy - 0.18, d_base_z + 0.32),
                        (dy - 1.12, d_base_z + 0.28), exterior, mats)

    # --- 3. Frazer-Nash FN.20 4-Gun (.303) Rear Tail Turret (s = 20.06..21.17) ---
    # Aligned to flat dorsal spine (+1.28 m) and upswept rear belly (-0.37 m) per CC BY 3.0 3-view
    tail_rings = [
        ellipse_y(0.0, _y(st_t), zc_t, rx_t, rz_t, n=28)
        for st_t, zc_t, rx_t, rz_t in (
            (20.06, 0.455, 0.50, 0.825),
            (20.30, 0.455, 0.49, 0.825),
            (20.55, 0.455, 0.48, 0.815),
            (20.78, 0.450, 0.43, 0.760),
            (20.98, 0.380, 0.31, 0.540),
            (21.12, 0.300, 0.16, 0.280),
            (21.17, 0.260, 0.03, 0.060),
        )
    ]
    loft("TailTurret", tail_rings, exterior, mats["glass"],
         cap_start=False, cap_end=True, split_angle_deg=50.0)
    clean_tube("TailTurretCollar", tail_rings[0] + tail_rings[0][:1], 0.022, exterior, mats["frame"], sides=6)
    clean_tube("TailTurretMidHoop", tail_rings[3] + tail_rings[3][:1], 0.014, exterior, mats["frame"], sides=6)
    for idx in (0, 4, 7, 11, 14, 18, 21, 25):
        clean_tube(f"TailTurretBow{idx}", [ring[idx] for ring in tail_rings], 0.014, exterior, mats["frame"], sides=6)
    # Armoured tail turret cradle + seated rear gunner silhouette
    box("TailTurretCradle", (0.0, _y(20.42), 0.42), (0.46, 0.38, 0.52),
        exterior, mats["cockpit_dark"])
    cylinder("TailGunnerHead", (0.0, _y(20.46), 0.82), 0.082, 0.15,
             exterior, mats["leather"], axis=(0, 0, 1), vertices=10)
    # 4x .303 Browning Mk II machine guns (twin pairs left & right, staying inside LENGTH = 21.18 m)
    build_browning_guns("Tail", (-0.30, -0.18, 0.18, 0.30),
                        (_y(20.66), 0.46), (_y(21.175), 0.40), exterior, mats)

    # --- 4. Navigator's Blown Perspex Astrodome (s = 6.32) ---
    ay = _y(ASTRODOME_S)
    _, a_top, _, _ = fuselage_station_at(ay)
    astro_rings = [
        [(0.22 * w * math.cos(a), ay + 0.28 * w * math.sin(a), a_top - 0.02 + h * 0.18)
         for a in (i * math.tau / 22 for i in range(22))]
        for h, w in ((0.0, 1.0), (0.30, 0.98), (0.64, 0.88), (0.88, 0.68), (1.0, 0.26))
    ]
    loft("Astrodome", astro_rings, exterior, mats["glass"], split_angle_deg=52.0)
    clean_tube("AstrodomeSill", astro_rings[0] + astro_rings[0][:1], 0.016, exterior, mats["frame"], sides=6)
    cylinder("AstrodomeInner", (0.0, ay, a_top + 0.01), 0.17, 0.03,
             exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=14)

    # --- 5. Twin Dorsal DF Loop Fairing, HF Aerial Masts & Tensioned Wires ---
    df_y = _y(7.45)
    _, df_top, _, _ = fuselage_station_at(df_y)
    cylinder("DFLoopBase", (0.0, df_y, df_top + 0.02), 0.055, 0.10,
             exterior, mats["metal_strut"], vertices=10)
    loft(
        "DFLoopFairing",
        [
            ellipse_y(0.0, _y(s_d), df_top + 0.10, r, r * 0.54, 14)
            for s_d, r in ((7.18, 0.015), (7.36, 0.135), (7.56, 0.145), (7.80, 0.018))
        ],
        exterior, mats["metal_hub"], split_angle_deg=44.0,
    )

    # Forward & Aft dorsal HF/VHF radio aerial masts + twin tensioned wires to lowered twin oval fins
    m1_y = _y(8.90)
    _, m1_top, _, _ = fuselage_station_at(m1_y)
    mast1_top = (0.0, m1_y - 0.05, m1_top + 0.30)
    cylinder_between("AerialMastFwd", (0.0, m1_y, m1_top - 0.02), mast1_top,
                     0.014, exterior, mats["metal_strut"], vertices=8)

    m2_y = _y(11.35)
    _, m2_top, _, _ = fuselage_station_at(m2_y)
    mast2_top = (0.0, m2_y - 0.04, m2_top + 0.22)
    cylinder_between("AerialMastAft", (0.0, m2_y, m2_top - 0.02), mast2_top,
                     0.012, exterior, mats["metal_strut"], vertices=8)

    # Tensioned HF antenna wires from forward mast to twin oval fins (Z = 2.52 m per 3-view)
    for sx, side in ((-1.0, "L"), (1.0, "R")):
        clean_tube(
            f"AntennaWire{side}",
            [mast1_top, (sx * 2.40, _y(13.6), 2.10), (sx * FIN_X, _y(18.28), 2.52)],
            0.0045, exterior, mats["dark"], sides=5,
        )

    # --- 6. Port Nose Pitot Tube & Wingtip / Tail Navigation Lights ---
    py = _y(2.05)
    pw, _, _, pmid = fuselage_station_at(py)
    cylinder_between("PitotStrutL", (-pw + 0.02, py, pmid - 0.18), (-pw - 0.18, py, pmid - 0.20),
                     0.011, exterior, mats["metal_hub"], vertices=6)
    cylinder_between("PitotTubeL", (-pw - 0.18, py + 0.04, pmid - 0.20), (-pw - 0.18, py + 0.36, pmid - 0.20),
                     0.0085, exterior, mats["chrome"], vertices=6)

    # Wingtip navigation lights tucked neatly into rounded wingtips
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * (SPAN_HALF - 0.12)
        tle, _ = WING.edges(tx)
        tz = wing_z(tx)
        cylinder(f"NavLight{side}", (tx, tle - 0.18, tz), 0.020, 0.048,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    cylinder("TailLight", (0.0, _y(21.12), 0.62), 0.020, 0.032,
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
        print(f"[lancaster-b1] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        # Offset +20.0 m keeps all coordinates strictly positive across the 31.09 m span!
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
    paint_path = str(texture_dir / "lancaster-b1_paint_albedo.png")
    normal_path = str(texture_dir / "lancaster-b1_camo_normal.png")
    orm_path = str(texture_dir / "lancaster-b1_camo_orm.png")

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
        "hot_steel": material("hot_steel", (0.115, 0.082, 0.068), roughness=0.48, metallic=0.76),
        "exhaust": material("exhaust", (0.088, 0.062, 0.048), roughness=0.66, metallic=0.46),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "radiator_core": material("radiator_core", (0.040, 0.042, 0.038), roughness=0.68, metallic=0.44),
        "gun_metal": material("gun_metal", (0.058, 0.062, 0.068), roughness=0.36, metallic=0.84),
        "spinner": material("spinner", (0.022, 0.023, 0.024), roughness=0.46, metallic=0.14),
        "prop_blade": material("prop_blade", (0.020, 0.021, 0.022), roughness=0.42, metallic=0.14),
        "yellow_tip": material("yellow_tip", (0.76, 0.56, 0.10), roughness=0.44, metallic=0.04),
        "frame": material("frame", (0.042, 0.046, 0.042), roughness=0.58, metallic=0.22),
        "radome": material("radome", (0.026, 0.028, 0.030), roughness=0.76, metallic=0.04),
        "dark": material("dark", (0.022, 0.023, 0.025), roughness=0.74, metallic=0.16),
        "tyre": material("tyre", (0.026, 0.026, 0.028), roughness=0.88, metallic=0.0),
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
        if obj.name.startswith(("Propeller", "Gear", "FlapL", "FlapR", "Aileron", "Rudder", "Elevator"))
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
        ("ExteriorHotSteel", mats["hot_steel"]),
        ("ExteriorExhaust", mats["exhaust"]),
        ("ExteriorExhaustBore", mats["exhaust_bore"]),
        ("ExteriorRadiator", mats["radiator_core"]),
        ("ExteriorGunMetal", mats["gun_metal"]),
        ("ExteriorHardware", mats["dark"]),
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


def print_bounds(exterior):
    bpy.context.view_layer.update()
    for obj in collection_objects(exterior):
        if obj.type != "MESH" or not obj.name.startswith((
            "Fuselage", "Wing", "Tailplane", "Fin", "Rudder", "Nacelle", "ChinRadiator",
            "BombAimer", "NoseTurret", "DorsalTurret", "TailTurret", "H2SRadome", "GearWheel", "GearTailWheel",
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
    """Split Lancaster FN.5 nose, FN.50 mid-upper, FN.20 tail & lower bomb-aimer blister
    into Spec 0095/0101 animated contract nodes (`ExteriorHideCap_*` / `ExteriorTurretYaw_*`
    / `ExteriorTurretPitch_*`), preserving flight-deck cockpit cutaways & airframe UVs.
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
    g_int = bpy.data.objects.get("ExteriorInterior")

    # 1. FN.5 Nose Turret (pivot Body [6.37, 0.0, -0.38] -> Blender (0.0, 6.37, +0.38), az0 = 0 deg)
    hide_nose = _turret_empty("ExteriorHideCap_nose", (0.0, 6.37, 0.38), exterior)
    yaw_nose = _turret_empty("ExteriorTurretYaw_nose", (0.0, 0.0, 0.0), exterior, parent=hide_nose, rot=(0.0, 0.0, 0.0))
    pitch_nose = _turret_empty("ExteriorTurretPitch_nose", (0.0, 0.0, 0.0), exterior, parent=yaw_nose)
    for src, pred, nm, dst in (
        (g_glass, lambda mn, mx: mn.y > 5.60 and mn.z > 0.015, "NoseTurretGlass", yaw_nose),
        (g_frame, lambda mn, mx: mn.y > 5.60 and mx.z > 0.08,  "NoseTurretFrame", yaw_nose),
        (g_strut, lambda mn, mx: mn.y > 5.60 and mn.z > -0.05, "NoseTurretBase", yaw_nose),
        (g_dark,  lambda mn, mx: mn.y > 5.80 and mn.z > 0.05,  "NoseTurretCradle", yaw_nose),
        (g_leath, lambda mn, mx: mn.y > 5.80 and mn.z > 0.05,  "NoseGunnerHead", yaw_nose),
        (g_gun,   lambda mn, mx: mn.y > 5.60,                  "NoseTurretGuns", pitch_nose),
    ):
        _attach_local(_extract_islands_by_bbox(src, pred, nm, exterior), dst)

    # 2. FN.50 Mid-Upper Turret (pivot Body [-6.57, 0.0, -1.62] -> Blender (0.0, -6.57, +1.62), az0 = 180 deg)
    hide_mid = _turret_empty("ExteriorHideCap_mid_upper", (0.0, -6.57, 1.62), exterior)
    yaw_mid = _turret_empty("ExteriorTurretYaw_mid_upper", (0.0, 0.0, 0.0), exterior, parent=hide_mid, rot=(0.0, 0.0, -math.pi))
    pitch_mid = _turret_empty("ExteriorTurretPitch_mid_upper", (0.0, 0.0, 0.0), exterior, parent=yaw_mid)
    mid_pred = lambda mn, mx: -7.85 < mn.y and mx.y < -5.80 and mn.z > 1.20
    for src, nm, dst in (
        (g_glass, "MidUpperTurretGlass", yaw_mid),
        (g_frame, "MidUpperTurretFrame", yaw_mid),
        (g_strut, "MidUpperTurretBase", yaw_mid),
        (g_dark,  "MidUpperTurretCradle", yaw_mid),
        (g_leath, "MidUpperGunnerHead", yaw_mid),
        (g_gun,   "MidUpperTurretGuns", pitch_mid),
    ):
        _attach_local(_extract_islands_by_bbox(src, mid_pred, nm, exterior), dst)

    # 3. FN.20 Tail Turret (pivot Body [-13.33, 0.0, -0.46] -> Blender (0.0, -13.33, +0.46), az0 = 180 deg)
    hide_tail = _turret_empty("ExteriorHideCap_tail", (0.0, -13.33, 0.46), exterior)
    yaw_tail = _turret_empty("ExteriorTurretYaw_tail", (0.0, 0.0, 0.0), exterior, parent=hide_tail, rot=(0.0, 0.0, -math.pi))
    pitch_tail = _turret_empty("ExteriorTurretPitch_tail", (0.0, 0.0, 0.0), exterior, parent=yaw_tail)
    _attach_local(_extract_islands_by_bbox(g_dark, lambda mn, mx: -12.80 < mn.y and mx.y < -12.60, "TailTurretBulkhead", exterior), hide_tail)
    g_tail_lens = bpy.data.objects.get("ExteriorTailLens")
    if g_tail_lens is not None:
        _attach_local(g_tail_lens, hide_tail)
    for src, pred, nm, dst in (
        (g_glass, lambda mn, mx: mx.y < -12.60, "TailTurretGlass", yaw_tail),
        (g_frame, lambda mn, mx: mx.y < -12.60, "TailTurretFrame", yaw_tail),
        (g_dark,  lambda mn, mx: mx.y < -12.80, "TailTurretCradle", yaw_tail),
        (g_leath, lambda mn, mx: mx.y < -12.60, "TailGunnerHead", yaw_tail),
        (g_gun,   lambda mn, mx: mx.y < -12.60, "TailTurretGuns", pitch_tail),
    ):
        _attach_local(_extract_islands_by_bbox(src, pred, nm, exterior), dst)

    # 4. Lower Bomb-Aimer Nose Blister & NoseTurretDeck (ExteriorHideCap_bombardier)
    hide_bomb = _turret_empty("ExteriorHideCap_bombardier", (0.0, _y(0.55), -0.41), exterior)
    for src, pred, nm in (
        (g_glass, lambda mn, mx: mn.y > 5.60 and mx.z <= 0.015, "BombAimerBlister"),
        (g_opt,   lambda mn, mx: mn.y > 5.60,                   "BombAimerOpticalPane"),
        (g_frame, lambda mn, mx: mn.y > 5.60 and mx.z <= 0.08,  "BombAimerNoseFrame"),
        (g_dark,  lambda mn, mx: mn.y > 5.60 and mx.z <= 0.02,  "BombAimerDark"),
        (g_int,   lambda mn, mx: mn.y > 5.60,                   "BombAimerFloor"),
        (g_leath, lambda mn, mx: mn.y > 5.60 and mx.z <= 0.02,  "BombAimerCushion"),
        (g_strut, lambda mn, mx: mn.y > 5.60 and mx.z < -0.35,  "BombsightPost"),
    ):
        _attach_local(_extract_islands_by_bbox(src, pred, nm, exterior), hide_bomb)

    # Clean up any source Exterior* meshes emptied by extraction
    for obj in (g_opt, g_gun):
        if obj is not None and len(obj.data.polygons) == 0:
            bpy.data.objects.remove(obj, do_unlink=True)


def update_turrets_from_blend():
    """Update saved `lancaster-b1.blend` with Spec 0101 articulated exterior turrets,
    preserving shipped 4K packed airframe textures & UVs, and export `lancaster-b1_lod0.glb`.
    """
    root = Path(__file__).resolve().parents[2]
    blend_path = str(root / "art/aircraft" / ID / f"{ID}.blend")
    glb_path = str(root / "game/assets/aircraft" / ID / "model" / f"{ID}_lod0.glb")
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    exterior = bpy.data.collections.get("EXTERIOR") or bpy.context.scene.collection
    articulate_exterior_turrets(exterior)
    bpy.context.preferences.filepaths.save_version = 0
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    objects = collection_objects(exterior)
    export_glb(glb_path, objects)
    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"[lancaster-b1] updated turrets from blend -> {glb_path} ({total_tris:,} tris)")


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
    empty("DamageSmokeAnchor", (0.0, _y(4.8), 1.2), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    if os.getenv("LANCASTER_BOUNDS") == "1":
        print_bounds(exterior)

    consolidate(exterior, mats)
    articulate_exterior_turrets(exterior)
    objects = collection_objects(exterior)
    painted = textured_objects(objects, "airframe")

    if not fast:
        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in objects if obj.type == "MESH" and obj not in painted]
        assign_fast_uvs(others)

        ao_path = str(textures / "lancaster-b1_camo_ao.png")
        cache_dir = os.path.expanduser("~/.cache/iron-skies/lancaster-b1-exterior-pbr/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)

        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_lancaster_b1_skin.py"),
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
    bpy.context.scene["display_name"] = "Avro Lancaster B Mk I"
    bpy.context.scene["frame"] = "Blender +Y nose, +Z up, metres, origin at sim CoG"
    bpy.context.scene["model_variant"] = (
        "Lancaster B Mk I R5868 (PO-S 'S for Sugar', No. 467 Sqn RAAF, mid-1944, Protected ADR-0015)"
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
    cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--update-turrets-from-blend" in cli_args:
        update_turrets_from_blend()
    else:
        main()
