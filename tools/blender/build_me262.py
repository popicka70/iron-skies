"""Loft the Messerschmitt Me 262 A-1a from the CC BY-SA 3.0 Voytek S three-view.

Run:

    blender --background --threads 6 --python tools/blender/build_me262.py

Outputs:

    game/assets/aircraft/me262-a1a/model/me262-a1a_lod0.glb
    art/aircraft/me262-a1a/me262-a1a.blend

The drawing is `docs/art/reference/me262-a1a/me262-voytek-schwalbe-3view.png`
(Voytek S, Wikimedia Commons, CC BY-SA 3.0), digitised into
`art/aircraft/me262-a1a/profiles.json`. Its outer wing leading edge measures
19.0 deg (published 18.5), its trailing edge is nearly straight, its nacelle is
3.97 m long with the intake lip 1.55 m ahead of the wing leading edge, and its
tailplane is tapered and rounded - the four features the previous recognition-
card sketch got wrong.

The model origin is the accepted flight-model CoG. The exterior includes a
fallback tub; the separately exported hero interior uses the same canopy datum.

Fast iteration: `AIRCRAFT_FAST=1` skips the atlas and the bakes.
ME262_BOUNDS=1 prints the part bounding boxes used in `validation.md`.
Use `-- --refit-canopy` to update a baked source scene without rebaking the skin.
"""

from __future__ import annotations

import math
import os
from pathlib import Path
import sys

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aircraft_blueprint import Blueprint, Planform, span_stations  # noqa: E402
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
    rivet_strip,
    tube_from_points,
    uv_unwrap_all,
)
from aircraft_paint import (  # noqa: E402
    atlas_unwrap, bake_atlas_ao, bake_paint, textured_objects, weather,
)

ID = "me262-a1a"
SPAN = 12.60
LENGTH = 10.60

# Tier-B-style origin at the CoG (column 7 deferred). The drawn wing has LE
# 2.65 m, root chord 2.57 m, tip chord 0.96 m and 19.0 deg sweep, i.e. MAC
# 1.89 m with its LE at s 3.57 m; s 3.85 m is 15 % MAC. The station is kept
# from the accepted take-off/FDM (gear contacts and validation), not re-derived.
COG_S = 3.85
# Drawing Z of the thrust line: dz = THRUST_Z - z0 with z0 = -0.35 (the nose
# column centre), so dz = +0.20. The fin top (drawing 1.61) then sits at model
# +1.81, and the wheels at GROUND_Z = -2.015 (the accepted aircraft.json gear
# contacts) put the fin 3.825 m above the ground (published 3.83 m).
THRUST_Z = -0.15
BP = Blueprint(ID, nose_y=COG_S, thrust_z=THRUST_Z)


def y(s: float) -> float:
    return BP.y(s)


def z(raw: float) -> float:
    return raw + BP.dz


def windows(*pairs):
    return [(y(a), y(b)) for a, b in pairs]


def anchors(points, convert=lambda value: value):
    return [(y(station), convert(value)) for station, value in points]


# ---------------------------------------------------------------------------
# Fuselage
# ---------------------------------------------------------------------------
# The side mask's top is the canopy over s 3.35-4.95 and the fin over
# s 8.25-10.62; the belly is the nose gun-bay fairing over s 1.28-2.08 and the
# nacelles over s 2.10-6.15. Window all four and bridge the metal spine/belly
# so the canopy, fin, fairing and nacelles are separate shells (lesson 21).
FUSELAGE_TOP = BP.top_curve(
    windows((3.30, 4.95), (8.25, 10.62)),
    anchors([
        # under the canopy: the cockpit sill the canopy sits on (the drawn top
        # line above it is the glass, so the raw samples are windowed out)
        (3.35, 0.335), (3.9, 0.370), (4.4, 0.420), (4.8, 0.470),
        (4.95, 0.520),
        # under the fin: the tail-cone spine bridged from rows 8-10.5
        (8.4, 0.000), (9.0, -0.040), (9.6, -0.080), (10.2, -0.120),
        (10.55, -0.150)], z),
    radius=1)

FUSELAGE_BOTTOM = BP.bottom_curve(
    windows((1.28, 2.08), (2.10, 6.15)),
    anchors([
        # under the nose gun-bay fairing and the wing-root bay: the drawn belly
        (1.3, -0.820), (1.6, -0.900), (2.0, -0.980),
        # under the nacelles: the fuselage bottom of the wing-root bay
        (2.5, -1.030), (3.5, -1.050), (4.5, -1.050), (5.5, -1.040),
        (6.10, -1.000)], z),
    radius=1)

FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows((2.75, 6.20), (8.85, 10.62)),
    anchors([
        # published maximum fuselage width 5 ft 6 in = 1.68 m (half 0.84); the
        # drawn 0.98 at s 3 is the wing-root leading-edge fairing, which the
        # wing provides, not a 1.96 m wide fuselage (lesson 21)
        (2.75, 0.840), (3.6, 0.840), (4.2, 0.840), (4.8, 0.830),
        (5.4, 0.800), (6.2, 0.745),
        # under the tailplane: the tail-cone sides, bridged
        (8.9, 0.290), (9.4, 0.250), (10.0, 0.190), (10.35, 0.120),
        (10.55, 0.060)]),
    radius=3)

FUSELAGE_END_S = 10.55
FUSELAGE_SEGMENTS = 44


def section(s: float, angle: float, offset: float = 0.0):
    """Triangular/shark section: flat wide bottom, rounded top."""
    half = FUSELAGE_HALF_WIDTH(y(s))
    top = FUSELAGE_TOP(y(s))
    bottom = FUSELAGE_BOTTOM(y(s))
    mid = bottom + 0.42 * (top - bottom)
    n = 2.55 if math.sin(angle) >= 0.0 else 3.10
    p = 2.0 / n
    c, t = math.cos(angle), math.sin(angle)
    radius = (top - mid) if t >= 0.0 else (mid - bottom)
    return ((half + offset) * math.copysign(abs(c) ** p, c), y(s),
            mid + (radius + offset) * math.copysign(abs(t) ** p, t))


def ring(s: float, offset: float = 0.0, count: int = FUSELAGE_SEGMENTS):
    return [section(s, math.tau * i / count, offset) for i in range(count)]


# ---------------------------------------------------------------------------
# Wing / tail / fin
# ---------------------------------------------------------------------------
def wing_planform():
    """Wing leading/trailing edges from the drawing's plan mask.

    The plan runs are picked between the root chord (LE s 2.7, TE s 5.95) so the
    nacelle pod (LE s 2.14, TE s 6.11) and the fuselage run (s 0.16-10.19) are
    both excluded; `Blueprint.planform` averages the port/starboard stations.
    """
    stations = BP.planform(y(5.95), y(2.70))
    return Planform(stations, 0.0, SPAN / 2)


WING = wing_planform()
WING_ROOT_Z = z(-0.92)
WING_DIHEDRAL = math.radians(5.75)   # published 5 deg 45'
WING_TIP_Z = WING_ROOT_Z + math.tan(WING_DIHEDRAL) * (SPAN / 2)
WING_ROOT_THICKNESS = 0.110          # NACA 00011 at the root
WING_TIP_THICKNESS = 0.090           # NACA 00009 at the tip
WING_CAMBER = 0.020


def tail_planform():
    """Horizontal tail from the plan mask (span 3.82 m, root chord 1.38 m)."""
    stations = BP.planform(y(10.45), y(8.85))
    tip = max(s[0] for s in stations)
    return Planform(stations, 0.0, tip)


TAIL = tail_planform()
TAIL_SPAN_HALF = max(s[0] for s in BP.planform(y(10.45), y(8.85)))
TAIL_ROOT_Z = z(0.28)
TAIL_DIHEDRAL = 0.0
TAIL_TIP_Z = TAIL_ROOT_Z
TAIL_THICKNESS = 0.090

FIN_OUTLINE = BP.fin_outline(y(10.60), y(8.18), z_min=z(-0.20), radius=1)
FIN_BASE_Z = FIN_OUTLINE[0][0]
FIN_TOP_Z = FIN_OUTLINE[-1][0]
RUDDER_HINGE_S = 10.02
RUDDER_HINGE_FRACTION = 0.74

NACELLE_X = 2.26
NACELLE_Z = z(-1.145)
NACELLE_FRONT_S = 2.14
NACELLE_REAR_S = 6.11
NACELLE_RADIUS = 0.44
COMPRESSOR_S = 3.30

# The side drawing sets the axle stations; the published track sets MAIN_X.
GROUND_Z = -2.015
MAIN_S = 4.48
MAIN_X = 1.16
MAIN_WHEEL_RADIUS = 0.42
MAIN_WHEEL_WIDTH = 0.22
NOSE_S = 0.55
NOSE_PIVOT_S = 0.78
NOSE_WHEEL_RADIUS = 0.28
NOSE_WHEEL_WIDTH = 0.16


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
    half = span_stations(SPAN / 2, 30)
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
        for label, xa, xb, fc in (("Aileron", 4.20, 6.00, 0.72),
                                  ("Flap", 1.25, 3.95, 0.75)):
            x0, x1 = sign * xa, sign * xb
            le0, te0 = WING.edges(x0)
            chord0 = max(le0 - te0, 0.004)
            hinge = (x0, le0 - fc * chord0, wing_z(x0))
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


def build_slats(exterior, mats):
    """Automatic leading-edge slats over the whole leading edge but the nacelle.

    Three unconnected sections per wing on the real aircraft; the strip sits on
    the wing leading edge so the silhouette is unchanged (the drawing's slat
    line is inside the planform) while the front/three-quarter views show the
    step.  Segments: inboard 1.25-1.82 m and outboard 2.72-6.05 m.
    """
    for sign, side in ((-1, "L"), (1, "R")):
        xs = ([1.25 + (1.82 - 1.25) * i / 4.0 for i in range(5)]
              + [2.72 + (6.05 - 2.72) * i / 12.0 for i in range(13)])
        rings = []
        for x0 in xs:
            x = sign * x0
            le, te = WING.edges(x)
            chord = max(le - te, 0.004)
            z0 = wing_z(x)
            t = max(0.010, 0.006 * chord)
            rings.append([
                (x, le, z0 + t), (x, le - 0.10 * chord, z0 + t),
                (x, le - 0.10 * chord, z0 - t), (x, le, z0 - t)])
        loft("Slat" + side, rings, exterior, mats["skin"], cap_start=True,
             cap_end=True, split_angle_deg=40.0)


def tail_z(x: float) -> float:
    return TAIL_ROOT_Z + math.tan(TAIL_DIHEDRAL) * abs(x)


def tail_edges(x: float):
    le, te = TAIL.edges(x)
    a = min(1.0, abs(x) / TAIL_SPAN_HALF)
    if a > 0.97:
        mid = 0.5 * (le + te)
        f = max(0.0, (1.0 - a) / 0.03)
        le = mid + (le - mid) * f
        te = mid + (te - mid) * f
    return le, te


def build_tail(exterior, mats):
    half = span_stations(TAIL_SPAN_HALF, 15)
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
        x0, x1 = sign * 0.12, sign * (TAIL_SPAN_HALF - 0.10)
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
    fin_bottom = min(FIN_BASE_Z, FUSELAGE_TOP(y(9.0)) - 0.03)
    levels = [fin_bottom + (FIN_TOP_Z - fin_bottom)
              * math.sin(0.5 * math.pi * i / 22.0) for i in range(23)]
    levels[-1] = FIN_TOP_Z
    fin_rings = []
    for level in levels:
        le, te = fin_at(level)
        chord = max(le - te, 0.06)
        f = (level - fin_bottom) / max(FIN_TOP_Z - fin_bottom, 1e-6)
        thickness = 0.180 - 0.100 * f
        xs = [0.5 * (1.0 - math.cos(math.pi * k / 14.0)) for k in range(15)]
        fin_rings.append(
            [(naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le - xc * chord, level)
             for xc in xs]
            + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord, le - xc * chord, level)
               for xc in reversed(xs[1:])])
    loft("Fin", fin_rings, exterior, mats["skin"], cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    # Horn-balanced rudder: the forward balance extends ahead of the hinge over
    # the top 0.25 m; below it the rudder LE sits on the hinge line.
    hinge_z = FIN_BASE_Z + 0.65 * (FIN_TOP_Z - FIN_BASE_Z)
    le_mid, te_mid = fin_at(hinge_z)
    hinge_y = le_mid + (1.0 - RUDDER_HINGE_FRACTION) * (te_mid - le_mid)
    rudder_rings = []
    for i in range(13):
        level = FIN_BASE_Z + 0.98 * (FIN_TOP_Z - FIN_BASE_Z) * i / 12.0
        le, te = fin_at(level)
        chord = max(le - te, 0.06)
        horn = 0.0
        if level > FIN_TOP_Z - 0.32:
            horn = 0.10 * (level - (FIN_TOP_Z - 0.32)) / 0.32
        xs = [1.0 - (1.0 - RUDDER_HINGE_FRACTION) * k / 10.0 for k in range(11)]
        thickness = 0.060
        pts = ([(naca_offset(0.0, 0.4, thickness, xc)[1] * chord + 0.004,
                 le - xc * chord - hinge_y - horn, level - hinge_z) for xc in xs]
               + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord - 0.004,
                   le - xc * chord - hinge_y - horn, level - hinge_z)
                  for xc in reversed(xs)])
        rudder_rings.append(pts)
    rudder = loft("Rudder", rudder_rings, exterior, mats["skin"], cap_start=True,
                  cap_end=True, split_angle_deg=32.0)
    rudder.location = (0.0, hinge_y, hinge_z)


# ---------------------------------------------------------------------------
# Canopy and fallback cockpit
# ---------------------------------------------------------------------------
# Glass creases run from the corners of the flat central windscreen into the
# fixed quarters. The W.Nr. 500071 photographs show a distinct opening hood
# between that screen and the sloping fixed rear glazing, not a single bubble.
WINDSCREEN_BOW = 1
REAR_BOW = 5
CANOPY_SECTIONS = (
    # station, sill half-width, sill height, shoulder X/Z, crown X/Z (model m)
    (3.34, .163, .535, .148, .542, .111, .547),
    (3.91, .298, .572, .225, .725, .104, .805),
    (4.01, .313, .581, .244, .760, .112, .833),
    (4.19, .327, .599, .258, .789, .120, .855),
    (4.43, .327, .624, .250, .789, .121, .854),
    (4.63, .312, .646, .232, .775, .119, .832),
    (4.84, .253, .675, .188, .748, .088, .786),
    (5.00, .132, .688, .110, .708, .060, .727),
)


def canopy_sections():
    return [[(-w, y(s), base), (-x, y(s), shoulder), (-t, y(s), top),
             (t, y(s), top), (x, y(s), shoulder), (w, y(s), base)]
            for s, w, base, x, shoulder, t, top in CANOPY_SECTIONS]


def canopy_faces(count):
    return [(i*6+j, i*6+j+1, (i+1)*6+j+1, (i+1)*6+j)
            for i in range(count-1) for j in range(5)]


def build_canopy(exterior, mats):
    sections = canopy_sections()
    mesh_object("Canopy", [v for section in sections for v in section],
                canopy_faces(len(sections)), exterior, mats["glass"], smooth=False)
    frame = bpy.data.objects.new("CanopyFrameLegacy", None)
    exterior.objects.link(frame)
    for name, points, radius in canopy_members(sections):
        member = tube_from_points(f"CanopyFrame{name}", points, radius, exterior, mats["frame"], 2)
        _parent(member, frame)
    for j in (0, 5):
        sill = [ring[j] for ring in sections]
        skin = [(x + math.copysign(.067, x), yy, min(zz-.025, FUSELAGE_TOP(yy)-.055))
                for x,yy,zz in sill]
        skirt = mesh_object("CanopySkirt", [p for pair in zip(sill, skin) for p in pair],
                            [(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(sill)-1)],
                            exterior, mats["frame"], smooth=True)
        _parent(skirt, frame)


def canopy_members(sections):
    for name, i, radius in (("Foot", 0, .010), ("Windscreen", WINDSCREEN_BOW, .015),
                            ("HoodRear", REAR_BOW, .014), ("Tail", len(sections)-1, .010)):
        yield name, sections[i], radius
    for j, side in ((0, "L"), (5, "R")):
        yield f"Sill{side}", [r[j] for r in sections], .012
    for j, side in ((2, "L"), (3, "R")):
        yield f"WindscreenPost{side}", [r[j] for r in sections[:WINDSCREEN_BOW+1]], .012


def build_cockpit(exterior, mats):
    # Simple fallback tub for launches with --legacy-cockpit.
    # The drawn cockpit opening runs s 3.4-4.9 under the low canopy; the tub,
    # panel and coaming follow it (the panel sits on the coaming at s 3.92 so
    # the per-id eye in Main.cs sees it over the nose, lesson 66).
    s0, s1 = 3.75, 4.95
    bottom = FUSELAGE_BOTTOM(y(4.4)) + 0.60
    sill = FUSELAGE_TOP(y(4.4)) + 0.02
    width = 0.36

    def quad(name, a, b, c, d, mat=None):
        return mesh_object(name, [a, b, c, d], [(0, 1, 2, 3)], exterior,
                           mat or mats["cockpit"])

    tub = [
        quad("CockpitFloor",
             (width, y(s0), bottom), (-width, y(s0), bottom),
             (-width, y(s1), bottom), (width, y(s1), bottom)),
        quad("CockpitWallL",
             (-width, y(s0), bottom), (-width, y(s1), bottom),
             (-width, y(s1), sill), (-width, y(s0), sill)),
        quad("CockpitWallR",
             (width, y(s0), sill), (width, y(s1), sill),
             (width, y(s1), bottom), (width, y(s0), bottom)),
        quad("CockpitBulkhead",
             (-width, y(s1), bottom), (width, y(s1), bottom),
             (width, y(s1), sill), (-width, y(s1), sill)),
        # The fallback panel sits on the coaming so the eye sees it over the nose.
        quad("CockpitPanel",
             (-0.23, y(3.80), 0.565), (0.23, y(3.80), 0.565),
             (0.23, y(3.80), 0.655), (-0.23, y(3.80), 0.655)),
        box("CockpitCoaming", (0.0, y(3.80), 0.580), (0.48, 0.06, 0.04),
            exterior, mats["cockpit"]),
        quad("CockpitSeatBack",
             (-0.24, y(4.80), bottom), (0.24, y(4.80), bottom),
             (0.24, y(4.80), bottom + 0.52), (-0.24, y(4.80), bottom + 0.52)),
        quad("CockpitSeatPan",
             (-0.24, y(4.35), bottom + 0.02), (0.24, y(4.35), bottom + 0.02),
             (0.24, y(4.80), bottom + 0.05), (-0.24, y(4.80), bottom + 0.05)),
    ]
    cockpit = bpy.data.objects.new("CockpitInterior", None)
    exterior.objects.link(cockpit)
    cockpit.location = (0.0, 0.0, 0.0)
    for obj in tub:
        _parent(obj, cockpit)
    close_fallback_footwell(exterior, cockpit)


def close_fallback_footwell(exterior, cockpit):
    if "CockpitFootwell" in bpy.data.objects:
        return
    floor = bpy.data.objects["CockpitFloor"]
    front = max(v.co.y for v in floor.data.vertices)
    width = max(v.co.x for v in floor.data.vertices)
    bottom = min(v.co.z for v in floor.data.vertices)
    # The hero cutaway removes the skin that used to close the legacy tub.
    # Keep this bulkhead out of the exterior and hero views.
    collection = exterior.children.get("COCKPIT") or new_collection("COCKPIT", exterior)
    bulkhead = mesh_object("CockpitFootwell", [
        (-width, front, bottom), (width, front, bottom),
        (width, front, .580), (-width, front, .580),
    ], [(0, 1, 2, 3)], collection, floor.data.materials[0], smooth=False)
    _parent(bulkhead, cockpit)


# ---------------------------------------------------------------------------
# Nacelles and engines
# ---------------------------------------------------------------------------
def nacelle_ring(x, s, r, zc, count=30, flatten=1.14):
    return [(x + r * math.cos(math.tau * i / count), y(s),
             zc + flatten * r * math.sin(math.tau * i / count)) for i in range(count)]


def build_nacelles(exterior, mats):
    """Jumo 004B nacelles on the drawing's +/-2.26 m axes.

    The drawn pod is 3.97 m long (s 2.14-6.11), its intake lip 1.55 m ahead of
    the wing leading edge at that station, with a 0.94 m maximum width.  The
    Jumo 004B itself is 3.86 m long and 0.81 m in diameter.
    """
    for sign, side in ((-1, "L"), (1, "R")):
        x = sign * NACELLE_X
        profile = [
            (NACELLE_FRONT_S, 0.135), (NACELLE_FRONT_S + 0.04, 0.330),
            (NACELLE_FRONT_S + 0.14, NACELLE_RADIUS * 0.96),
            (NACELLE_FRONT_S + 0.36, NACELLE_RADIUS),
            (3.60, NACELLE_RADIUS), (4.40, NACELLE_RADIUS * 0.99),
            (5.00, NACELLE_RADIUS * 0.955), (5.45, NACELLE_RADIUS * 0.86),
            (5.75, NACELLE_RADIUS * 0.70), (5.92, NACELLE_RADIUS * 0.58),
        ]
        rings = [nacelle_ring(x, s, r, NACELLE_Z) for s, r in profile]
        loft("Nacelle" + side, rings, exterior, mats["skin"], cap_start=False,
             cap_end=True, split_angle_deg=36.0)
        lip = [nacelle_ring(x, NACELLE_FRONT_S - 0.02, 0.120, NACELLE_Z),
               nacelle_ring(x, NACELLE_FRONT_S + 0.02, 0.320, NACELLE_Z),
               nacelle_ring(x, NACELLE_FRONT_S + 0.08, 0.270, NACELLE_Z)]
        loft("NacelleLip" + side, lip, exterior, mats["dark"], cap_start=False,
             cap_end=False, split_angle_deg=50.0)
        # Riedel starter intake bullet in the front of the intake.
        rings = []
        for s, r in ((NACELLE_FRONT_S + 0.01, 0.030), (NACELLE_FRONT_S + 0.16, 0.110),
                     (NACELLE_FRONT_S + 0.50, 0.185), (COMPRESSOR_S, 0.205)):
            rings.append(nacelle_ring(x, s, r, NACELLE_Z, count=20))
        loft("IntakeBullet" + side, rings, exterior, mats["dark"], cap_start=True,
             cap_end=False, split_angle_deg=45.0)
        hub = bpy.data.objects.new("Propeller" + side, None)
        exterior.objects.link(hub)
        hub.location = (x, y(COMPRESSOR_S), NACELLE_Z)
        disc = cylinder("Compressor" + side, (x, y(COMPRESSOR_S), NACELLE_Z),
                        0.240, 0.05, exterior, mats["metal"], axis=(0, 1, 0),
                        vertices=24)
        _parent(disc, hub)
        # Exhaust cone with the variable-nozzle bullet.
        rings = []
        for s, r in ((5.84, NACELLE_RADIUS * 0.60), (5.94, 0.230),
                     (6.04, 0.160), (NACELLE_REAR_S, 0.090)):
            rings.append(nacelle_ring(x, s, r, NACELLE_Z, count=20))
        loft("ExhaustCone" + side, rings, exterior, mats["exhaust"], cap_start=False,
             cap_end=True, split_angle_deg=45.0)
        bullet = [(NACELLE_REAR_S + 0.02, 0.010), (NACELLE_REAR_S - 0.08, 0.040),
                  (NACELLE_REAR_S - 0.22, 0.075)]
        rings = [nacelle_ring(x, s, r, NACELLE_Z, count=16) for s, r in bullet]
        loft("NozzleBullet" + side, rings, exterior, mats["exhaust"],
             cap_start=True, cap_end=False, split_angle_deg=45.0)


# ---------------------------------------------------------------------------
# Gear
# ---------------------------------------------------------------------------
def belly_z(s: float) -> float:
    return FUSELAGE_BOTTOM(y(s)) - 0.02


def build_gear(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        x = sign * MAIN_X
        axle_z = GROUND_Z + MAIN_WHEEL_RADIUS
        le, te = WING.edges(x)
        chord_fraction = (le - y(MAIN_S)) / (le - te)
        _, _, lower_z = wing_point(x, chord_fraction, upper=False)
        top = (x, y(MAIN_S), lower_z + 0.04)
        node = bpy.data.objects.new("GearMain" + side, None)
        exterior.objects.link(node)
        node.location = top
        parts = [
            cylinder_between("GearLeg" + side, top, (x, y(MAIN_S), axle_z),
                             0.085, exterior, mats["metal"]),
            cylinder_between("GearAxle" + side, (x - 0.18, y(MAIN_S), axle_z),
                             (x + 0.18, y(MAIN_S), axle_z), 0.055, exterior,
                             mats["metal"], vertices=10),
            cylinder("GearWheel" + side, (x, y(MAIN_S), axle_z), MAIN_WHEEL_RADIUS,
                     MAIN_WHEEL_WIDTH, exterior, mats["tyre"], axis=(1, 0, 0),
                     vertices=28),
        ]
        for part in parts:
            _parent(part, node)
    axle_z = GROUND_Z + NOSE_WHEEL_RADIUS
    top = (0.0, y(NOSE_PIVOT_S), belly_z(NOSE_PIVOT_S) + 0.06)
    nose = bpy.data.objects.new("GearTail", None)
    exterior.objects.link(nose)
    nose.location = top
    parts = [
        cylinder_between("GearNoseLeg", top, (0.0, y(NOSE_S), axle_z), 0.065,
                         exterior, mats["metal"]),
        cylinder_between("GearNoseAxle", (-0.13, y(NOSE_S), axle_z),
                         (0.13, y(NOSE_S), axle_z), 0.045, exterior, mats["metal"],
                         vertices=10),
        cylinder("GearNoseWheel", (0.0, y(NOSE_S), axle_z), NOSE_WHEEL_RADIUS,
                 NOSE_WHEEL_WIDTH, exterior, mats["tyre"], axis=(1, 0, 0),
                 vertices=24),
    ]
    for part in parts:
        _parent(part, nose)


def _parent(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


# ---------------------------------------------------------------------------
# Details and weapons
# ---------------------------------------------------------------------------
def build_weapons(exterior, mats):
    # Four MK 108 muzzles in the nose, two upper (model z -0.10) and two lower
    # (model z -0.14), at the drawing's nose station. The barrels sit inside
    # the nose skin; only the muzzle faces show. Sim body coordinates used by
    # aircraft.json: x = 3.85 - s, y = +/-0.14 / +/-0.26, z down = 0.10 / 0.14.
    for k, (dx, dz) in enumerate(((-0.14, -0.40), (0.14, -0.40),
                                  (-0.26, -0.44), (0.26, -0.44))):
        cylinder_between(f"MK108Muzzle{k}", (dx, y(0.20), z(dz)),
                         (dx, y(0.60), z(dz)), 0.040, exterior,
                         mats["dark"], vertices=10)
    # Nose gun-bay fairing: the drawing's rectangular panel below the belly
    # over s 1.28-2.05 (0.77 x 0.32 m), with the four MK 108 ejection chutes
    # on its underside.
    box("NoseGunFairing", (0.0, y(1.66), z(-1.00)), (0.44, 0.74, 0.24),
        exterior, mats["skin"])
    for k, dx in enumerate((-0.20, 0.12)):
        box(f"EjectionChute{k}", (dx, y(1.62), z(-1.13)),
            (0.10, 0.30, 0.03), exterior, mats["dark"])


def build_details(exterior, mats):
    le, _ = WING.edges(-5.90)
    cylinder_between("PitotBoom", (-5.90, le - 0.08, wing_z(-5.90) - 0.02),
                     (-5.90, le + 0.55, wing_z(-5.90) - 0.02), 0.016,
                     exterior, mats["metal"], vertices=6)
    cylinder_between("AntennaMast", (0.0, y(6.40), FUSELAGE_TOP(y(6.40)) - 0.02),
                     (0.0, y(6.45), FUSELAGE_TOP(y(6.45)) + 0.18), 0.016,
                     exterior, mats["frame"], vertices=6)
    smoke = bpy.data.objects.new("DamageSmokeAnchor", None)
    exterior.objects.link(smoke)
    smoke.location = (0.0, y(7.6), z(0.0))
    centre = bpy.data.objects.new("FuselageCenter", None)
    exterior.objects.link(centre)
    centre.location = (0.0, 0.0, 0.0)


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
def build_fuselage(exterior, mats):
    stations = sorted({0.02 + i * (FUSELAGE_END_S - 0.02) / 130 for i in range(131)}
                      | {0.8, 1.0, 1.45, 2.2, 2.6, 3.45, 5.55, 8.35, 10.0})
    hull = loft("Fuselage", [ring(s) for s in stations], exterior, mats["skin"],
                cap_start=False, cap_end=True, split_angle_deg=32.0)
    open_cabin(hull)


def open_cabin(hull):
    # The packed skin is joined to the wings. Remove just the top-skin faces
    # behind the fixed windscreen, retaining the original atlas UVs.
    mesh = bmesh.new()
    mesh.from_mesh(hull.data)
    opening = []
    for face in mesh.faces:
        x, yy, zz = face.calc_center_median()
        if y(4.83) < yy < y(3.63) and abs(x) < .355 and zz > .48:
            opening.append(face)
    bmesh.ops.delete(mesh, geom=opening, context="FACES")
    mesh.to_mesh(hull.data)
    mesh.free()


def consolidate(exterior, mats):
    objects = collection_objects(exterior)
    protected = {part for obj in objects if obj.name.startswith(
        ("Propeller", "Gear", "Flap", "Aileron", "Rudder", "Elevator",
         "Compressor", "CockpitInterior", "Canopy", "MK108", "Ejection"))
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
                 "ExhaustCone", "GearWheel", "GearNoseWheel", "Canopy", "MK108")):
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
    source = root / "art/aircraft" / ID / f"{ID}.blend"
    if "--" in sys.argv and sys.argv[sys.argv.index("--")+1:] == ["--refit-canopy"]:
        bpy.ops.wm.open_mainfile(filepath=str(source))
        exterior = bpy.data.collections["EXTERIOR"]
        frame = bpy.data.objects["CanopyFrameFoot"].data.materials[0]
        glass = bpy.data.objects["Canopy"].data.materials[0]
        for obj in list(exterior.objects):
            if obj.name.startswith("Canopy") or obj.name == "ExteriorGlass":
                bpy.data.objects.remove(obj, do_unlink=True)
        open_cabin(bpy.data.objects["ExteriorSkin"])
        build_canopy(exterior, {"glass": glass, "frame": frame})
        close_fallback_footwell(exterior, bpy.data.objects["CockpitInterior"])
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(source))
        export_glb(str(model / f"{ID}_lod0.glb"), collection_objects(exterior))
        return
    reset_scene()
    exterior = new_collection("EXTERIOR")
    fast = os.getenv("AIRCRAFT_FAST") == "1"
    paint = textures / "me262_paint_albedo.png"
    if not fast and not paint.exists():
        image = bpy.data.images.new(paint.name, 8, 8)
        image.pixels = [.30, .32, .30, 1] * 64
        image.filepath_raw = str(paint)
        image.file_format = "PNG"
        image.save()
    skin_mat = (material("airframe", (.30, .32, .30), .55, .16) if fast else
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
    build_slats(exterior, mats)
    build_tail(exterior, mats)
    build_nacelles(exterior, mats)
    build_canopy(exterior, mats)
    build_cockpit(exterior, mats)
    build_gear(exterior, mats)
    build_weapons(exterior, mats)
    build_details(exterior, mats)
    if os.getenv("ME262_BOUNDS") == "1":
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
        ao = str(textures / "me262_camo_ao.png")
        bake_atlas_ao(painted, ao)
        attach_occlusion(skin_mat, ao)
    for obj in objects:
        if obj.type == "MESH":
            for name in ("paint_side", "paint_fin"):
                attr = obj.data.color_attributes.get(name)
                if attr:
                    obj.data.color_attributes.remove(attr)
    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["model_variant"] = "Me 262 A-1a, two Jumo 004B-1"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(source))
    export_glb(str(model / f"{ID}_lod0.glb"), objects)


if __name__ == "__main__":
    main()
