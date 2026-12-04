"""Loft the Arado Ar 234 B-2 from the Joy Cohn six-view drawing.

Run:

    blender --background --threads 6 --python tools/blender/build_ar234_b2.py

Outputs:

    game/assets/aircraft/ar234-b2/model/ar234-b2_lod0.glb
    art/aircraft/ar234-b2/ar234-b2.blend

The drawing is `docs/art/reference/ar234-b2/ar234-b2-3view.svg` (CC BY-SA 4.0,
recorded exception); `tools/blueprint_extract.py` digitises it into
`art/aircraft/ar234-b2/profiles.json`, and every loft below reads those
outlines. The side elevation is a level in-flight silhouette (gear up), so no
`rotate_deg` is used. The plan is drawn nose-up and is rotated -90.

Tier B: no cockpit camera, so the model origin is the real CoG (a stated 26 %
MAC; see `validation.md`). The engines are two Jumo 004B-1 turbojets; their
`PropellerL/R` contract nodes are the compressor faces (no propeller discs).

Fast iteration: `AIRCRAFT_FAST=1` skips the atlas and the bakes.
"""

from __future__ import annotations

import math
import os
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aircraft_blueprint import Blueprint, Planform, span_stations
from aircraft_common import (
    attach_occlusion, collection_objects, cylinder, cylinder_between, descendants,
    export_glb, image_material, join_meshes, loft, material, mesh_object,
    naca_offset, new_collection, reset_scene, tube_from_points, uv_unwrap_all,
    airfoil_loop,
)
from aircraft_paint import atlas_unwrap, bake_atlas_ao, bake_paint, textured_objects, weather

ID = "ar234-b2"
SPAN = 14.41
LENGTH = 12.64

# Tier B origin at the real CoG: stated 26 % MAC. The exposed wing root LE is
# s 4.25 m and the taper gives MAC 1.69 m, so the 26 % MAC station is s 5.05 m.
COG_S = 5.05
# Vertical frame: the CoG sits 0.50 m above the drawing's view centre, so dz =
# +0.50 m. `THRUST_Z` is the inherited prop-builder parameter that fixes dz:
# dz = thrust_z - z0, with z0 = -0.955 (the nose-tip column centre).
THRUST_Z = -0.455
BP = Blueprint(ID, nose_y=COG_S, thrust_z=THRUST_Z)
y = BP.y


def z(raw: float) -> float:
    return raw + BP.dz


# The mask was cleaned (the drawn external bomb erased), which moved the side
# view's bbox centre 0.21 m; the hand anchors below were measured on the
# pre-clean frame. z_old maps an old-frame drawing height to the same physical
# point in the cleaned frame (model z is unchanged).
ZSHIFT = -0.21


def z_old(raw: float) -> float:
    return z(raw + ZSHIFT)


def windows(*pairs):
    return [(y(a), y(b)) for a, b in pairs]


def anchors(points, convert=lambda value: value):
    return [(y(station), convert(value)) for station, value in points]


# ---------------------------------------------------------------------------
# Fuselage
# ---------------------------------------------------------------------------
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows((3.6, 7.0), (10.7, 12.0)),
    anchors([(0, .020), (.25, .330), (.5, .425), (.8, .510), (1.0, .555),
             (1.5, .635), (2.0, .670), (2.5, .700), (3.0, .725), (3.6, .730),
             (5.0, .730), (6.0, .720), (6.5, .680), (7.0, .650),
             (7.5, .615), (8.0, .585), (8.5, .545), (9.0, .485),
             (9.5, .425), (10.0, .375), (10.5, .315), (11.0, .250),
             (11.5, .200), (12.0, .120), (12.63, .030)]), radius=3)

FUSELAGE_TOP = BP.top_curve(
    windows((0.85, 1.15), (4.60, 4.90), (10.0, 12.63)),
    anchors([(0, -.925), (.25, -.600), (.5, -.355), (.8, -.150),
             (1.0, -.120), (1.15, -.125), (1.5, -.135), (2.0, -.105),
             (3.0, -.095), (4.0, -.075), (4.6, -.065), (4.9, -.060),
             (6.0, -.055), (7.0, -.035), (8.0, -.025), (9.0, -.005),
             (10.0, .005), (10.2, .000), (11.0, .000), (12.0, -.010),
             (12.63, -.060)], z_old), radius=2)

FUSELAGE_BOTTOM = BP.bottom_curve(
    windows((3.9, 7.3)),
    anchors([(0, -.985), (.25, -1.200), (.5, -1.395), (1.0, -1.455),
             (2.0, -1.455), (3.0, -1.440), (3.7, -1.300), (4.0, -1.060),
             (5.0, -1.000), (6.0, -1.000), (7.0, -1.000), (7.3, -1.000),
             (8.0, -1.205), (8.5, -1.135), (9.0, -1.065), (9.5, -0.985),
             (10.0, -0.905), (10.5, -0.865), (11.0, -0.785), (11.5, -0.795),
             (12.0, -0.805), (12.5, -0.485), (12.63, -0.420)], z), radius=2)

FUSELAGE_END_S = 12.63
FUSELAGE_SEGMENTS = 44

# Wing: the y range clips the separate nacelle run out of the planform
# selection (the nacelle front is s 3.17 / y 1.88 and its rear s 7.14 / y -2.09).
WING = Planform(list(BP.planform(-1.70, 0.85, radius=1)), 0.0, SPAN / 2)
WING_ROOT_Z = z_old(-0.180)
WING_TIP_Z = z_old(-0.165)
WING_DIHEDRAL = math.atan2(WING_TIP_Z - WING_ROOT_Z, SPAN / 2)
WING_ROOT_THICKNESS = 0.140
WING_TIP_THICKNESS = 0.100
WING_CAMBER = 0.02

TAIL = Planform(list(BP.planform(-6.90, -5.70, radius=1)), 0.0, 2.56)
TAIL_ROOT_Z = z_old(0.10)
TAIL_TIP_Z = z_old(0.16)
TAIL_DIHEDRAL = math.atan2(TAIL_TIP_Z - TAIL_ROOT_Z, 2.56)
TAIL_THICKNESS = 0.10

FIN_OUTLINE = BP.fin_outline(y(12.58), y(10.15), z_min=z(0.06), radius=1)
FIN_BASE_Z = FIN_OUTLINE[0][0]
FIN_TOP_Z = FIN_OUTLINE[-1][0]

NACELLE_X = 2.00
NACELLE_Z = z_old(-0.695)
NACELLE_FRONT_S = 3.17
NACELLE_REAR_S = 7.14
NACELLE_RADIUS = 0.43
COMPRESSOR_S = 3.55

# Tricycle gear. The published height 4.29 m puts the ground 1.86 m below the
# CoG (fin top model z 2.43 m); all three wheel bottoms sit on that line.
GROUND_Z = z_old(1.93) - 4.29
MAIN_S = 6.00
MAIN_X = 0.75
MAIN_WHEEL_RADIUS = 0.32
MAIN_WHEEL_WIDTH = 0.20
NOSE_S = 1.90
NOSE_WHEEL_RADIUS = 0.24
NOSE_WHEEL_WIDTH = 0.16


def section(s: float, angle: float, offset: float = 0.0):
    half = FUSELAGE_HALF_WIDTH(y(s))
    top = FUSELAGE_TOP(y(s))
    bottom = FUSELAGE_BOTTOM(y(s))
    mid = bottom + 0.47 * (top - bottom)
    n = 2.45 if math.sin(angle) >= 0.0 else 2.25
    p = 2.0 / n
    c, t = math.cos(angle), math.sin(angle)
    radius = (top - mid) if t >= 0.0 else (mid - bottom)
    return ((half + offset) * math.copysign(abs(c) ** p, c), y(s),
            mid + (radius + offset) * math.copysign(abs(t) ** p, t))


def ring(s: float, offset: float = 0.0, count: int = FUSELAGE_SEGMENTS):
    return [section(s, math.tau * i / count, offset) for i in range(count)]


def patch(name, point, exterior, mats, pane="glass"):
    n = 5
    verts = [point(i / n, j / n) for i in range(n + 1) for j in range(n + 1)]
    faces = [(a, a + 1, a + n + 2, a + n + 1)
             for i in range(n) for j in range(n) for a in [i * (n + 1) + j]]
    mesh_object(name, verts, faces, exterior, mats[pane])
    for edge in (verts[:n + 1], verts[-n - 1:], verts[::n + 1], verts[n::n + 1]):
        tube_from_points(name + "Frame", edge, .016, exterior, mats["frame"],
                         resolution=0)


def build_nose_glazing(exterior, mats):
    """Framed clear nose: the glazing is the nose, no windscreen step."""
    def canopy(u, v):
        s = 0.10 + 2.40 * u
        ang = math.radians(66 + 48 * v)
        return section(s, ang, 0.012)

    patch("NoseCanopy", canopy, exterior, mats, "glass")
    for sign, side in ((-1, "L"), (1, "R")):
        def side_panel(u, v, sgn=sign):
            s = 0.12 + 2.30 * u
            a = 18 + 48 * (1 - v)
            ang = math.radians(a if sgn > 0 else 180 - a)
            return section(s, ang, 0.012)
        patch("NoseSide" + side, side_panel, exterior, mats, "glass")
    # Tier-B fallback cockpit: a simple dark tub so the glazed-nose interior
    # view is not an empty void (floor, sidewalls, rear bulkhead, instrument
    # panel and seat). The exterior LODs hide it; cockpit view shows it.
    top = FUSELAGE_TOP(y(1.4))
    bottom = FUSELAGE_BOTTOM(y(1.4))
    floor_z = bottom + 0.55 * (top - bottom)
    sill_z = top - 0.08

    def quad(name, a, b, c, d):
        return mesh_object(name, [a, b, c, d], [(0, 1, 2, 3)], exterior,
                           mats["cockpit"])

    tub = [
        quad("CockpitFloor",
             (0.56, y(0.5), floor_z), (-0.56, y(0.5), floor_z),
             (-0.56, y(2.7), floor_z), (0.56, y(2.7), floor_z)),
        quad("CockpitWallL",
             (-0.56, y(0.8), floor_z), (-0.56, y(2.7), floor_z),
             (-0.56, y(2.7), sill_z), (-0.56, y(0.8), sill_z)),
        quad("CockpitWallR",
             (0.56, y(0.8), sill_z), (0.56, y(2.7), sill_z),
             (0.56, y(2.7), floor_z), (0.56, y(0.8), floor_z)),
        quad("CockpitBulkhead",
             (-0.56, y(2.7), floor_z), (0.56, y(2.7), floor_z),
             (0.56, y(2.7), sill_z), (-0.56, y(2.7), sill_z)),
        quad("CockpitPanel",
             (-0.50, y(1.15), floor_z + 0.12), (0.50, y(1.15), floor_z + 0.12),
             (0.50, y(1.15), sill_z - 0.05), (-0.50, y(1.15), sill_z - 0.05)),
        quad("CockpitSeatBack",
             (-0.30, y(2.45), floor_z), (0.30, y(2.45), floor_z),
             (0.30, y(2.45), floor_z + 0.55), (-0.30, y(2.45), floor_z + 0.55)),
        quad("CockpitSeatPan",
             (-0.30, y(2.05), floor_z + 0.02), (0.30, y(2.05), floor_z + 0.02),
             (0.30, y(2.45), floor_z + 0.05), (-0.30, y(2.45), floor_z + 0.05)),
    ]
    cockpit = bpy.data.objects.new("CockpitInterior", None)
    exterior.objects.link(cockpit)
    cockpit.location = (0.0, 0.0, 0.0)
    for obj in tub:
        _parent(obj, cockpit)


def build_fuselage(exterior, mats):
    stations = sorted({0.02 + i * (FUSELAGE_END_S - 0.02) / 118 for i in range(119)}
                      | {0.8, 1.0, 1.15, 2.55, 10.15, 10.2, 12.0})
    loft("Fuselage", [ring(s) for s in stations], exterior, mats["skin"],
         cap_start=False, cap_end=True, split_angle_deg=32.0)
    build_nose_glazing(exterior, mats)


# ---------------------------------------------------------------------------
# Wing / tail / fin
# ---------------------------------------------------------------------------
def wing_z(x: float) -> float:
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * abs(x)


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * min(1.0, t)


def wing_point(x: float, chord_fraction: float, upper: bool):
    le, te = WING.edges(x)
    chord = max(le - te, 0.004)
    yc, yt, _ = naca_offset(WING_CAMBER, 0.4,
                            wing_thickness(abs(x) / (SPAN / 2)), chord_fraction)
    off = yc + yt if upper else yc - yt
    return (x, le - chord_fraction * chord, wing_z(x) + off * chord)


def build_wing(exterior, mats):
    half = span_stations(SPAN / 2, 26)
    xs = [-x for x in reversed(half[1:])] + half
    rings = []
    for x in xs:
        le, te = WING.edges(x)
        chord = max(le - te, 0.004)
        t = abs(x) / (SPAN / 2)
        rings.append([(x, le - cx * chord, wing_z(x) + cz * chord)
                      for cx, cz in airfoil_loop(WING_CAMBER, 0.4,
                                                 wing_thickness(t), count=20)])
    loft("Wing", rings, exterior, mats["skin"], cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    for sign, side in ((-1, "L"), (1, "R")):
        for label, xa, xb, fc in (("Aileron", 4.6, 6.8, 0.72),
                                  ("Flap", 1.0, 4.4, 0.75)):
            x0, x1 = sign * xa, sign * xb
            le0, te0 = WING.edges(x0)
            hinge = (x0, le0 - fc * max(le0 - te0, 0.004), wing_z(x0))
            rings = []
            for i in range(9):
                x = x0 + (x1 - x0) * i / 8
                up0 = wing_point(x, fc, True)
                up1 = wing_point(x, 0.995, True)
                lo1 = wing_point(x, 0.995, False)
                lo0 = wing_point(x, fc, False)
                rings.append([(up0[0] - hinge[0], up0[1] - hinge[1], up0[2] - hinge[2] + .004),
                              (up1[0] - hinge[0], up1[1] - hinge[1], up1[2] - hinge[2] + .004),
                              (lo1[0] - hinge[0], lo1[1] - hinge[1], lo1[2] - hinge[2] - .004),
                              (lo0[0] - hinge[0], lo0[1] - hinge[1], lo0[2] - hinge[2] - .004)])
            obj = loft(label + side, rings, exterior, mats["skin"],
                       cap_start=True, cap_end=True, split_angle_deg=32.0)
            obj.location = hinge


def tail_z(x: float) -> float:
    return TAIL_ROOT_Z + math.tan(TAIL_DIHEDRAL) * abs(x)


def tail_edges(x: float):
    le, te = TAIL.edges(x)
    a = min(1.0, abs(x) / 2.56)
    if a > 0.97:
        mid = 0.5 * (le + te)
        f = max(0.0, (1.0 - a) / 0.03)
        le = mid + (le - mid) * f
        te = mid + (te - mid) * f
    return le, te


def build_tail(exterior, mats):
    half = span_stations(2.56, 13)
    xs = [-x for x in reversed(half[1:])] + half
    rings = []
    for x in xs:
        le, te = tail_edges(x)
        chord = max(le - te, 0.004)
        rings.append([(x, le - cx * chord, tail_z(x) + cz * chord)
                      for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=14)])
    loft("Tailplane", rings, exterior, mats["skin"], cap_start=True, cap_end=True,
         split_angle_deg=32.0)
    for sign, side in ((-1, "L"), (1, "R")):
        x0, x1 = sign * 0.15, sign * 2.45
        le0, te0 = tail_edges(x0)
        chord0 = max(le0 - te0, 0.004)
        hinge = (x0, le0 - 0.72 * chord0, tail_z(x0))
        rings = []
        for i in range(9):
            x = x0 + (x1 - x0) * i / 8
            le, te = tail_edges(x)
            chord = max(le - te, 0.004)
            hh = naca_offset(0.0, 0.4, TAIL_THICKNESS, 0.72)[1] * chord
            pts = ((x, le - 0.72 * chord, tail_z(x) + hh + .003),
                   (x, te, tail_z(x) + .002), (x, te, tail_z(x) - .002),
                   (x, le - 0.72 * chord, tail_z(x) - hh - .003))
            rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in pts])
        obj = loft("Elevator" + side, rings, exterior, mats["skin"],
                   cap_start=True, cap_end=True, split_angle_deg=32.0)
        obj.location = hinge
    build_fin(exterior, mats)


def fin_at(level: float):
    pts = FIN_OUTLINE
    if level <= pts[0][0]:
        return pts[0][1], pts[0][2]
    if level >= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for k in range(len(pts) - 1):
        z0, le0, te0 = pts[k]
        z1, le1, te1 = pts[k + 1]
        if z0 <= level <= z1:
            f = (level - z0) / max(z1 - z0, 1e-6)
            return le0 + (le1 - le0) * f, te0 + (te1 - te0) * f
    return pts[-1][1], pts[-1][2]


def build_fin(exterior, mats):
    # The side view draws a dorsal fillet blending the fin into the fuselage
    # spine; the fin's lower rows carry that long base chord. Extend the fin
    # down to the fuselage top so its side silhouette fills the fillet instead
    # of floating above the spine (the red band in the first overlay).
    fin_bottom = min(FIN_BASE_Z, FUSELAGE_TOP(y(11.0)) - 0.04)
    levels = [fin_bottom + (FIN_TOP_Z - fin_bottom)
              * math.sin(0.5 * math.pi * i / 18.0) for i in range(19)]
    levels[-1] = FIN_TOP_Z
    fin_rings = []
    for i, level in enumerate(levels):
        le, te = fin_at(level)
        chord = max(le - te, 0.06)
        f = (level - fin_bottom) / max(FIN_TOP_Z - fin_bottom, 1e-6)
        thickness = 0.20 - 0.12 * f
        xs = [0.5 * (1.0 - math.cos(math.pi * k / 12.0)) for k in range(13)]
        fin_rings.append(
            [(naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le - xc * chord, level)
             for xc in xs]
            + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le - xc * chord, level)
               for xc in reversed(xs[1:])])
    loft("Fin", fin_rings, exterior, mats["skin"], cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    # Rudder: the aft part of the fin below the cap, hinged at 78 % chord.
    hinge_fraction = 0.78
    hinge_z = FIN_BASE_Z + 0.80 * (FIN_TOP_Z - FIN_BASE_Z)
    le_mid, te_mid = fin_at(hinge_z)
    hinge_y = le_mid - hinge_fraction * max(le_mid - te_mid, 0.06)
    rudder_rings = []
    for i in range(9):
        level = FIN_BASE_Z + 0.86 * (FIN_TOP_Z - FIN_BASE_Z) * i / 8.0
        le, te = fin_at(level)
        chord = max(le - te, 0.06)
        xs = [1.0 - (1.0 - hinge_fraction) * k / 8.0 for k in range(9)]
        thickness = 0.065
        pts = ([(naca_offset(0.0, 0.4, thickness, xc)[1] * chord + 0.005,
                 le - xc * chord - hinge_y, level - hinge_z) for xc in xs]
               + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord - 0.005,
                   le - xc * chord - hinge_y, level - hinge_z)
                  for xc in reversed(xs)])
        rudder_rings.append(pts)
    rudder = loft("Rudder", rudder_rings, exterior, mats["skin"], cap_start=True,
                  cap_end=True, split_angle_deg=32.0)
    rudder.location = (0.0, hinge_y, hinge_z)


# ---------------------------------------------------------------------------
# Nacelles and engines
# ---------------------------------------------------------------------------
def nacelle_ring(x, s, r, zc, count=28, flatten=0.96):
    return [(x + r * math.cos(math.tau * i / count), y(s),
             zc + flatten * r * math.sin(math.tau * i / count)) for i in range(count)]


def build_nacelles(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        x = sign * NACELLE_X
        profile = [
            (NACELLE_FRONT_S, 0.345), (NACELLE_FRONT_S + 0.10, 0.420),
            (NACELLE_FRONT_S + 0.35, NACELLE_RADIUS),
            (4.60, NACELLE_RADIUS), (5.20, NACELLE_RADIUS),
            (5.90, NACELLE_RADIUS * 0.98), (6.30, NACELLE_RADIUS * 0.82),
            (6.70, NACELLE_RADIUS * 0.52), (7.00, NACELLE_RADIUS * 0.24),
            (NACELLE_REAR_S, 0.035),
        ]
        rings = [nacelle_ring(x, s, r, NACELLE_Z) for s, r in profile]
        loft("Nacelle" + side, rings, exterior, mats["skin"], cap_start=False,
             cap_end=True, split_angle_deg=36.0)
        lip = [nacelle_ring(x, NACELLE_FRONT_S - 0.02, 0.35, NACELLE_Z),
               nacelle_ring(x, NACELLE_FRONT_S + 0.02, 0.40, NACELLE_Z),
               nacelle_ring(x, NACELLE_FRONT_S + 0.06, 0.35, NACELLE_Z)]
        loft("NacelleLip" + side, lip, exterior, mats["dark"], cap_start=False,
             cap_end=False, split_angle_deg=50.0)
        rings = []
        for s, r in ((NACELLE_FRONT_S + 0.02, 0.02), (NACELLE_FRONT_S + 0.12, 0.10),
                     (NACELLE_FRONT_S + 0.30, 0.17), (COMPRESSOR_S, 0.20)):
            rings.append(nacelle_ring(x, s, r, NACELLE_Z, count=20))
        loft("IntakeBullet" + side, rings, exterior, mats["dark"], cap_start=True,
             cap_end=False, split_angle_deg=45.0)
        hub = bpy.data.objects.new("Propeller" + side, None)
        exterior.objects.link(hub)
        hub.location = (x, y(COMPRESSOR_S), NACELLE_Z)
        disc = cylinder("Compressor" + side, (x, y(COMPRESSOR_S), NACELLE_Z),
                        0.20, 0.05, exterior, mats["metal"], axis=(0, 1, 0), vertices=24)
        _parent(disc, hub)
        rings = []
        for s, r in ((6.30, 0.10), (6.60, 0.075), (6.90, 0.045),
                     (NACELLE_REAR_S + 0.18, 0.02)):
            rings.append(nacelle_ring(x, s, r, NACELLE_Z, count=20))
        loft("ExhaustCone" + side, rings, exterior, mats["exhaust"], cap_start=False,
             cap_end=True, split_angle_deg=45.0)
        for k in (-1, 1):
            cylinder_between("Starter" + side + str(k),
                             (x + k * 0.16, y(3.75), NACELLE_Z + 0.40),
                             (x + k * 0.16, y(3.75), NACELLE_Z + 0.30),
                             0.045, exterior, mats["metal"], vertices=8)


# ---------------------------------------------------------------------------
# Gear
# ---------------------------------------------------------------------------
def belly_z(s: float) -> float:
    return FUSELAGE_BOTTOM(y(s)) - 0.02


def build_gear(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        x = sign * MAIN_X
        axle_z = GROUND_Z + MAIN_WHEEL_RADIUS
        top = (x, y(MAIN_S), belly_z(MAIN_S))
        node = bpy.data.objects.new("GearMain" + side, None)
        exterior.objects.link(node)
        node.location = top
        parts = [
            cylinder_between("GearLeg" + side, top, (x, y(MAIN_S), axle_z),
                             0.075, exterior, mats["metal"]),
            cylinder_between("GearAxle" + side, (x - 0.16, y(MAIN_S), axle_z),
                             (x + 0.16, y(MAIN_S), axle_z), 0.05, exterior,
                             mats["metal"], vertices=10),
            cylinder("GearWheel" + side, (x, y(MAIN_S), axle_z), MAIN_WHEEL_RADIUS,
                     MAIN_WHEEL_WIDTH, exterior, mats["tyre"], axis=(1, 0, 0),
                     vertices=26),
        ]
        for part in parts:
            _parent(part, node)
    axle_z = GROUND_Z + NOSE_WHEEL_RADIUS
    top = (0.0, y(NOSE_S), belly_z(NOSE_S))
    nose = bpy.data.objects.new("GearTail", None)
    exterior.objects.link(nose)
    nose.location = top
    parts = [
        cylinder_between("GearNoseLeg", top, (0.0, y(NOSE_S), axle_z), 0.06,
                         exterior, mats["metal"]),
        cylinder_between("GearNoseAxle", (-0.12, y(NOSE_S), axle_z),
                         (0.12, y(NOSE_S), axle_z), 0.04, exterior, mats["metal"],
                         vertices=10),
        cylinder("GearNoseWheel", (0.0, y(NOSE_S), axle_z), NOSE_WHEEL_RADIUS,
                 NOSE_WHEEL_WIDTH, exterior, mats["tyre"], axis=(1, 0, 0),
                 vertices=22),
    ]
    for part in parts:
        _parent(part, nose)


def _parent(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


# ---------------------------------------------------------------------------
# Details
# ---------------------------------------------------------------------------
def build_details(exterior, mats):
    top_z = z_old(0.045)
    cylinder("PeriscopeBase", (0.0, y(1.0), top_z - 0.05), 0.075, 0.15,
             exterior, mats["frame"], axis=(0, 1, 0), vertices=10)
    cylinder_between("Periscope", (0.0, y(1.0), top_z),
                     (0.0, y(0.92), top_z + 0.18), 0.035, exterior, mats["frame"],
                     vertices=8)
    cylinder_between("AntennaMast", (0.0, y(4.75), z_old(-0.05)),
                     (0.0, y(4.72), z_old(0.20)), 0.018, exterior, mats["frame"],
                     vertices=6)
    le, _ = WING.edges(-4.93)
    cylinder_between("PitotBoom", (-4.93, le - 0.10, wing_z(-4.93) - 0.02),
                     (-4.93, le + 0.55, wing_z(-4.93) - 0.02), 0.018,
                     exterior, mats["metal"], vertices=6)
    smoke = bpy.data.objects.new("DamageSmokeAnchor", None)
    exterior.objects.link(smoke)
    smoke.location = (0.0, y(8.0), z(0.0))
    centre = bpy.data.objects.new("FuselageCenter", None)
    exterior.objects.link(centre)
    centre.location = (0.0, 0.0, 0.0)


# ---------------------------------------------------------------------------
# Consolidate / paint / export
# ---------------------------------------------------------------------------
def consolidate(exterior, mats):
    objects = collection_objects(exterior)
    protected = {part for obj in objects if obj.name.startswith(
        ("Propeller", "Gear", "Flap", "Aileron", "Rudder", "Elevator",
         "Compressor", "CockpitInterior"))
                 for part in descendants(obj)}
    for obj in objects:
        if obj.type != "MESH":
            continue
        attr = obj.data.color_attributes.new(name="paint_side", type="FLOAT_COLOR",
                                             domain="CORNER")
        side = float(obj.name == "Fuselage" or obj.name.startswith(("Fin", "Rudder")))
        attr.data.foreach_set("color", [side, side, side, 1] * len(attr.data))
        attr = obj.data.color_attributes.new(name="paint_fin", type="FLOAT_COLOR",
                                             domain="CORNER")
        fin = float(obj.name.startswith(("Fin", "Rudder")))
        attr.data.foreach_set("color", [fin, fin, fin, 1] * len(attr.data))
    for key in ("skin", "metal", "frame", "glass", "dark", "tyre", "exhaust",
                "cockpit"):
        parts = [obj for obj in collection_objects(exterior) if obj.type == "MESH"
                 and obj not in protected and len(obj.material_slots) == 1
                 and obj.material_slots[0].material == mats[key]]
        if parts:
            join_meshes("Exterior" + key.title(), parts, exterior)


def print_bounds(exterior):
    bpy.context.view_layer.update()
    for obj in collection_objects(exterior):
        if obj.type != "MESH" or not obj.name.startswith(
                ("Fuselage", "Wing", "Tailplane", "Fin", "Rudder", "Nacelle",
                 "ExhaustCone", "GearWheel", "GearNoseWheel", "NoseCanopy")):
            continue
        coords = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        print(f"BOUNDS {obj.name} XYZ: " + " / ".join(
            f"{min(p[i] for p in coords):.3f}..{max(p[i] for p in coords):.3f}"
            for i in range(3)))


def main():
    root = Path(__file__).resolve().parents[2]
    model = root / "game/assets/aircraft" / ID / "model"
    textures = model / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    reset_scene()
    exterior = new_collection("EXTERIOR")
    fast = os.getenv("AIRCRAFT_FAST") == "1"
    paint = textures / "ar234_paint_albedo.png"
    if not fast and not paint.exists():
        image = bpy.data.images.new(paint.name, 8, 8)
        image.pixels = [.30, .30, .27, 1] * 64
        image.filepath_raw = str(paint)
        image.file_format = "PNG"
        image.save()
    skin_mat = (material("airframe", (.30, .30, .27), .55, .16) if fast else
                image_material("airframe", str(paint), roughness=.55, metallic=.16))
    mats = {
        "skin": skin_mat,
        "metal": material("metal", (.42, .42, .44), .38, .75),
        "exhaust": material("exhaust", (.12, .08, .06), .70, .40),
        "frame": material("frame", (.06, .06, .06), .55, .35),
        "dark": material("dark", (.02, .02, .02), .80, .10),
        "tyre": material("tyre", (.015, .015, .015), .78, .10),
        "glass": material("perspex", (.10, .16, .18), .12, .10, alpha=.55,
                          double_sided=True),
        "cockpit": material("cockpit", (.03, .03, .03), .82, .10,
                            double_sided=True),
    }
    build_fuselage(exterior, mats)
    build_wing(exterior, mats)
    build_tail(exterior, mats)
    build_nacelles(exterior, mats)
    build_gear(exterior, mats)
    build_details(exterior, mats)
    print_bounds(exterior)
    consolidate(exterior, mats)
    objects = collection_objects(exterior)
    if not fast:
        painted = textured_objects(objects)
        atlas_unwrap(painted)
        uv_unwrap_all([obj for obj in objects if obj.type == "MESH" and obj not in painted])
        bake_paint(painted, ID, str(paint), size=4096)
        weather(str(paint))
        albedo = next(node.image for node in skin_mat.node_tree.nodes if node.type == "TEX_IMAGE")
        albedo.unpack(method="REMOVE")
        albedo.reload()
        albedo.pack()
        ao = str(textures / "ar234_camo_ao.png")
        bake_atlas_ao(painted, ao)
        attach_occlusion(skin_mat, ao)
    for obj in objects:
        if obj.type == "MESH":
            for name in ("paint_side", "paint_fin"):
                attr = obj.data.color_attributes.get(name)
                if attr:
                    obj.data.color_attributes.remove(attr)
    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["model_variant"] = "Ar 234 B-2, two Jumo 004B-1"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "art/aircraft" / ID / f"{ID}.blend"))
    export_glb(str(model / f"{ID}_lod0.glb"), objects)


if __name__ == "__main__":
    main()
