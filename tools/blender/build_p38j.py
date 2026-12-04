"""Loft the Lockheed P-38J-25-LO Lightning from the P-38L general arrangement.

Run:
    blender --background --threads 6 --python tools/blender/build_p38j.py

Outputs:
    game/assets/aircraft/p38j/model/p38j_lod0.glb
    art/aircraft/p38j/p38j.blend

The drawing is the public-domain AN 01-75FF-2 P-38L general arrangement
(`docs/art/reference/p38j/P-38L_AN01-75FF-2_p2.png`, 1929x2362), digitised into
`art/aircraft/p38j/profiles.json`. The L airframe is the J-25 airframe: the same
nacelle (deep chin intakes), booms (radiator/oil-cooler scoops), wing and tail,
so it is the shape authority for the J. The earlier CC0 P-38F three-view had a
fin ~0.38 m shorter and was superseded (see `validation.md`).

Tier A airframe with column 7 (hero cockpit) deferred: the origin is the real
CoG (a stated 25 % MAC station) and the cockpit is a simple dark fallback
panel/tub under the canopy, so `Main.cs` supplies a per-id eye. The `Canopy`
and `CockpitInterior` contract nodes exist for the later hero fit.

Fast iteration: `AIRCRAFT_FAST=1` skips the atlas and the bakes.
P38J_BOUNDS=1 prints the part bounding boxes used in `validation.md`.
"""

from __future__ import annotations

import math
import os
from pathlib import Path
import sys

import bpy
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
    tube_from_points,
    uv_unwrap_all,
)
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    bake_paint,
    textured_objects,
    weather,
)

ID = "p38j"
SPAN = 15.85
LENGTH = 11.53

# The model origin is the real CoG. The L drawing's wing: root LE s 2.95,
# root chord 3.07 m, tip chord ~0.5 m, mean chord 1.92 m (published wing area
# 30.43 m2, AR 8.26). The station is kept at 3.70 m so the fallback eye and the
# gear fit the drawing; validation.md records the 25 % MAC check.
COG_S = 3.70
# Drawing Z of the nose-tip column centre is raw z -0.69; the boom and wing
# centre read 0 after dz, so the thrust line is raw -0.24 and dz = +0.45.
THRUST_Z = -0.24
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
# Central nacelle
# ---------------------------------------------------------------------------
# The side mask top is the canopy over s 2.1-4.4 and the boom/turbo over
# s 5.0-5.95; window both and bridge the metal sill/rear deck so the canopy,
# booms and wing are separate shells (lesson 21). The bottom is the nacelle
# belly; it merges into the wing centre section aft of s 5.0.
FUSELAGE_TOP = BP.top_curve(
    windows((2.45, 4.60)),
    anchors([
        # cockpit sill under the canopy (the canopy loft supplies the glass top)
        # values are drawing frame; z() adds dz
        (2.45, 0.040), (3.20, 0.050), (4.00, 0.050), (4.60, 0.130)], z))

# The nacelle belly is the drawing's own lower outline; aft of s 5.0 the side
# mask's lower line is the boom underside, which is where the nacelle merges
# into the wing centre section, so the same curve serves both without a bridge.
FUSELAGE_BOTTOM = BP.bottom_curve()

FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows((3.00, 5.95)),
    anchors([
        # the drawn 1.1 m nacelle maximum; the booms/wing start outboard of
        # s 3.0, so the half-width is windowed there and tapers into the wing
        (3.00, 0.560), (3.50, 0.520), (4.00, 0.470), (4.50, 0.400),
        (5.00, 0.320), (5.50, 0.230), (5.95, 0.150)]),
    radius=2)

FUSELAGE_END_S = 5.95
FUSELAGE_SEGMENTS = 40


def section(s: float, angle: float, offset: float = 0.0):
    half = FUSELAGE_HALF_WIDTH(y(s))
    top = FUSELAGE_TOP(y(s))
    bottom = FUSELAGE_BOTTOM(y(s))
    mid = bottom + 0.48 * (top - bottom)
    n = 2.25 if math.sin(angle) >= 0.0 else 2.45
    p = 2.0 / n
    c, t = math.cos(angle), math.sin(angle)
    radius = (top - mid) if t >= 0.0 else (mid - bottom)
    return ((half + offset) * math.copysign(abs(c) ** p, c), y(s),
            mid + (radius + offset) * math.copysign(abs(t) ** p, t))


def ring(s: float, offset: float = 0.0, count: int = FUSELAGE_SEGMENTS):
    return [section(s, math.tau * i / count, offset) for i in range(count)]


# ---------------------------------------------------------------------------
# Wing / tail / fins
# ---------------------------------------------------------------------------
def wing_planform():
    """The drawing's plan outline: LE s 2.95, root chord 3.07 m, rounded tip.

    `BP.planform` returns both halves with near-duplicate x stations; bin them
    at 2 cm and average so the lookup is monotone. The root station is carried
    to the centre line and the tip closes at 7.925 m (15.85 m span).
    """
    binned: dict[float, list[tuple[float, float]]] = {}
    for x, le, te in BP.planform(y(6.1), y(2.85)):
        if x > 7.90:
            continue
        binned.setdefault(round(x * 50) / 50.0, []).append((le, te))
    out = []
    for key in sorted(binned):
        values = binned[key]
        le = sum(v[0] for v in values) / len(values)
        te = sum(v[1] for v in values) / len(values)
        out.append((key, le, te))
    # The drawing's tip is a bluntly rounded cap ~0.2 m wide at 7.925, not a
    # razor edge; the flat closing cap reads as the rounded tip in plan.
    out.append((7.925, y(4.00), y(4.20)))
    return Planform(out, 0.0, SPAN / 2)


def tail_planform():
    """The drawing's tailplane outline: nearly constant chord to |x| 3.0, then
    a rounded tip, instead of the linear root-to-tip taper that lost area."""
    binned: dict[float, list[tuple[float, float]]] = {}
    for x, le, te in BP.planform(y(11.65), y(9.85)):
        if x > TAIL_SPAN_HALF - 0.02:
            continue
        binned.setdefault(round(x * 50) / 50.0, []).append((le, te))
    out = []
    for key in sorted(binned):
        values = binned[key]
        le = sum(v[0] for v in values) / len(values)
        te = sum(v[1] for v in values) / len(values)
        out.append((key, le, te))
    out.append((TAIL_SPAN_HALF, y(10.40), y(10.84)))
    return Planform(out, 0.0, TAIL_SPAN_HALF)


WING = wing_planform()
WING_ROOT_Z = 0.0
WING_DIHEDRAL = math.radians(5.667)   # 5 deg 40 min (AN 01-75FF-2 note)
WING_TIP_Z = WING_ROOT_Z + math.tan(WING_DIHEDRAL) * (SPAN / 2)
WING_ROOT_THICKNESS = 0.160          # NACA 23016
WING_TIP_THICKNESS = 0.120           # NACA 4412
WING_ROOT_CAMBER = 0.020
WING_TIP_CAMBER = 0.030

# Tailplane: the drawing's span reaches |x| 3.35 (beyond the booms at 2.43),
# root LE s 10.23, chord 1.03 m, mounted on the boom top at z 0.50.
TAIL_SPAN_HALF = 3.35
TAIL_ROOT_LE_S = 10.23
TAIL_ROOT_TE_S = 11.26
TAIL_TIP_LE_S = 10.40
TAIL_TIP_TE_S = 10.84
TAIL_ROOT_Z = 0.50
TAIL_THICKNESS = 0.10

# Fins: on the booms at |x| 2.43, base z 0.56 on the boom top, top z 1.80;
# the drawn fin is 1.48 m chord at the base tapering to 0.30 m at the top.
FIN_X = 2.43
FIN_BASE_Z = 0.56
FIN_TOP_Z = 1.80
FIN_BASE_LE_S = 10.04
FIN_BASE_TE_S = 11.52
FIN_TOP_LE_S = 10.60
FIN_TOP_TE_S = 10.90
FIN_THICKNESS = 0.090
RUDDER_HINGE_FRACTION = 0.72

BOOM_X = 2.43
BOOM_FRONT_S = 1.10
BOOM_TAIL_S = 11.30

GROUND_Z = -2.30
MAIN_S = 4.65
MAIN_WHEEL_RADIUS = 0.457   # 36 in tyre
MAIN_WHEEL_WIDTH = 0.24
NOSE_S = 1.95
NOSE_WHEEL_RADIUS = 0.343   # 27 in tyre
NOSE_WHEEL_WIDTH = 0.18


def wing_z(x: float) -> float:
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * abs(x)


def wing_t(x: float) -> float:
    return min(1.0, abs(x) / (SPAN / 2))


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * t


def wing_camber(t: float) -> float:
    return WING_ROOT_CAMBER + (WING_TIP_CAMBER - WING_ROOT_CAMBER) * t


def _side_value(samples, s):
    target = y(s)
    pts = sorted(samples)
    if target <= pts[0][0]:
        return pts[0][1]
    if target >= pts[-1][0]:
        return pts[-1][1]
    for (y0, v0), (y1, v1) in zip(pts, pts[1:]):
        if y0 <= target <= y1:
            return v0 + (v1 - v0) * (target - y0) / max(y1 - y0, 1e-9)
    return pts[-1][1]


def side_top(s: float) -> float:
    return _side_value(BP.side_top_samples(), s)


def side_bottom(s: float) -> float:
    return _side_value(BP.side_bottom_samples(), s)


def wing_point(x: float, chord_fraction: float, upper: bool):
    le, te = WING.edges(x)
    chord = max(le - te, 0.004)
    t = wing_t(x)
    yc, yt, _ = naca_offset(wing_camber(t), 0.4, wing_thickness(t), chord_fraction)
    off = yc + yt if upper else yc - yt
    return (x, le - chord_fraction * chord, wing_z(x) + off * chord)


def build_wing(exterior, mats):
    half = span_stations(SPAN / 2, 32)
    xs = [-x for x in reversed(half[1:])] + half
    rings = []
    for x in xs:
        le, te = WING.edges(x)
        chord = max(le - te, 0.004)
        t = wing_t(x)
        rings.append([(x, le - cx * chord, wing_z(x) + cz * chord)
                      for cx, cz in airfoil_loop(wing_camber(t), 0.4,
                                                 wing_thickness(t), count=22)])
    loft("Wing", rings, exterior, mats["skin"], cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    for sign, side in ((-1, "L"), (1, "R")):
        for label, xa, xb, fc in (("Aileron", 4.80, 7.20, 0.72),
                                  ("Flap", 1.20, 4.20, 0.75)):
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

    # J-25 dive-recovery flaps: a small plate under the outer wing. The F
    # drawing predates them; they sit inside the side silhouette (above the
    # central nacelle belly), so the drawn side/top outlines are unchanged.
    for sign, side in ((-1, "L"), (1, "R")):
        xs2 = [sign * (4.55 + (6.45 - 4.55) * i / 6.0) for i in range(7)]
        rings = []
        for x in xs2:
            le, te = WING.edges(x)
            chord = max(le - te, 0.004)
            y0 = le - 0.30 * chord
            y1 = le - 0.62 * chord
            zz = wing_z(x) - 0.50 * wing_thickness(wing_t(x)) * chord - 0.035
            rings.append([(x, y0, zz + 0.012), (x, y1, zz + 0.012),
                          (x, y1, zz - 0.012), (x, y0, zz - 0.012)])
        loft("DiveFlap" + side, rings, exterior, mats["skin"],
             cap_start=True, cap_end=True, split_angle_deg=40.0)


def build_tail(exterior, mats):
    # Tailplane: one surface spanning the booms, edges read from the drawing's
    # plan outline (constant chord inboard, rounded tip), fins on the outer tips.
    plan = tail_planform()
    half = span_stations(TAIL_SPAN_HALF, 25)
    xs = [-x for x in reversed(half[1:])] + half
    rings = []
    for x in xs:
        le, te = plan.edges(x)
        chord = max(le - te, 0.004)
        a = min(1.0, abs(x) / TAIL_SPAN_HALF)
        if a > 0.985:
            mid = 0.5 * (le + te)
            f = max(0.0, (1.0 - a) / 0.015)
            le = mid + (le - mid) * f
            te = mid + (te - mid) * f
            chord = max(le - te, 0.004)
        rings.append([(x, le - cx * chord, TAIL_ROOT_Z + cz * chord)
                      for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=16)])
    loft("Tailplane", rings, exterior, mats["skin"], cap_start=True, cap_end=True,
         split_angle_deg=32.0)

    for sign, side in ((-1, "L"), (1, "R")):
        x0, x1 = sign * 0.20, sign * (TAIL_SPAN_HALF - 0.20)
        # elevator hinge at 0.70 chord at the root station
        hinge_le, hinge_te = plan.edges(0.20)
        hinge_y = hinge_le - 0.70 * (hinge_le - hinge_te)
        hinge = (x0, hinge_y, TAIL_ROOT_Z)
        rings = []
        for i in range(9):
            x = x0 + (x1 - x0) * i / 8
            le, te = plan.edges(x)
            chord = max(le - te, 0.004)
            hy = le - 0.70 * chord
            hh = naca_offset(0.0, 0.4, TAIL_THICKNESS, 0.70)[1] * chord
            pts = ((x, hy, TAIL_ROOT_Z + hh + .003),
                   (x, te, TAIL_ROOT_Z + .002), (x, te, TAIL_ROOT_Z - .002),
                   (x, hy, TAIL_ROOT_Z - hh - .003))
            rings.append([(p[0] - hinge[0], p[1] - hinge[1], p[2] - hinge[2]) for p in pts])
        obj = loft("Elevator" + side, rings, exterior, mats["skin"],
                   cap_start=True, cap_end=True, split_angle_deg=32.0)
        obj.location = hinge

    build_fins(exterior, mats)


def _fin_outline():
    """The drawing's own fin side outline (z, leading edge y, trailing edge y)."""
    return BP.fin_outline(y(11.6), y(10.0), FIN_BASE_Z - 0.02)


def _outline_edges(outline, z):
    if z <= outline[0][0]:
        return outline[0][1], outline[0][2]
    if z >= outline[-1][0]:
        return outline[-1][1], outline[-1][2]
    for (z0, le0, te0), (z1, le1, te1) in zip(outline, outline[1:]):
        if z0 <= z <= z1:
            f = (z - z0) / max(z1 - z0, 1e-9)
            return le0 + (le1 - le0) * f, te0 + (te1 - te0) * f
    return outline[-1][1], outline[-1][2]


def build_fins(exterior, mats):
    outline = _fin_outline()
    base_z, top_z = outline[0][0], outline[-1][0]
    hinge_y = hinge_z = 0.0
    for sign, side in ((-1, "L"), (1, "R")):
        # the fin's own side outline: nearly full chord up to z 1.3, then a
        # sharply tapered rounded tip (the earlier linear taper was too narrow)
        levels = [base_z + (top_z - base_z) * math.sin(
            0.5 * math.pi * i / 20.0) for i in range(21)]
        levels[-1] = top_z
        rings = []
        for level in levels:
            f = (level - base_z) / max(top_z - base_z, 1e-6)
            le, te = _outline_edges(outline, level)
            chord = max(le - te, 0.06)
            thickness = FIN_THICKNESS * (0.70 + 0.30 * f)
            xs = [0.5 * (1.0 - math.cos(math.pi * k / 18.0)) for k in range(19)]
            rings.append(
                [(sign * FIN_X + naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                  le - xc * chord, level) for xc in xs]
                + [(sign * FIN_X - naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                    le - xc * chord, level) for xc in reversed(xs[1:])])
        loft("Fin" + side, rings, exterior, mats["skin"], cap_start=True,
             cap_end=True, split_angle_deg=32.0)

        # rudder: the aft 28 % of each fin, hinged on the mean line
        hinge_level = base_z + 0.55 * (top_z - base_z)
        hinge_le, hinge_te = _outline_edges(outline, hinge_level)
        hinge_y = hinge_le + (1.0 - RUDDER_HINGE_FRACTION) * (hinge_te - hinge_le)
        hinge_z = hinge_level
        rudder_rings = []
        for i in range(13):
            level = base_z + 0.98 * (top_z - base_z) * i / 12.0
            le, te = _outline_edges(outline, level)
            chord = max(le - te, 0.06)
            thickness = 0.055
            xs = [1.0 - (1.0 - RUDDER_HINGE_FRACTION) * k / 10.0 for k in range(11)]
            pts = ([(naca_offset(0.0, 0.4, thickness, xc)[1] * chord + 0.004,
                     le - xc * chord - hinge_y, level - hinge_z) for xc in xs]
                   + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord - 0.004,
                       le - xc * chord - hinge_y, level - hinge_z) for xc in reversed(xs)])
            rudder_rings.append(pts)
        obj = loft("Rudder" + side, rudder_rings, exterior, mats["skin"],
                   cap_start=True, cap_end=True, split_angle_deg=32.0)
        obj.location = (sign * FIN_X, hinge_y, hinge_z)

    # Lesson 36: one Rudder contract empty at the mean hinge; both meshes parented.
    rudder = bpy.data.objects.new("Rudder", None)
    exterior.objects.link(rudder)
    rudder.location = (0.0, hinge_y, hinge_z)
    for obj in list(exterior.objects):
        if obj.name in ("RudderL", "RudderR"):
            _parent(obj, rudder)


# ---------------------------------------------------------------------------
# Canopy and fallback cockpit
# ---------------------------------------------------------------------------
# Drawing-frame canopy top; build_canopy adds dz.
CANOPY_TOP_S = [(2.45, 0.040), (2.60, 0.095), (2.80, 0.215), (3.00, 0.325),
                (3.20, 0.415), (3.40, 0.435), (3.60, 0.435), (3.80, 0.435),
                (4.00, 0.395), (4.20, 0.335), (4.40, 0.265), (4.60, 0.235),
                (4.80, 0.175)]
CANOPY_WIDTH = [(2.45, 0.18), (2.80, 0.30), (3.20, 0.40), (3.60, 0.40),
                (4.00, 0.36), (4.40, 0.28), (4.80, 0.16)]


def _interp(table, s):
    for (s0, v0), (s1, v1) in zip(table, table[1:]):
        if s0 <= s <= s1:
            return v0 + (v1 - v0) * (s - s0) / (s1 - s0)
    return table[-1][1] if s > table[-1][0] else table[0][1]


def canopy_ring(y_value, width, top, base, count=21, exponent=2.5):
    power = 2.0 / exponent
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, sn = math.cos(theta), math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        zz = base + (top - base) * (abs(sn) ** power)
        ring.append((x, y_value, zz))
    return ring


def build_canopy(exterior, mats):
    ss = [2.45 + (4.80 - 2.45) * i / 22.0 for i in range(23)]
    rings = []
    for s in ss:
        top = z(_interp(CANOPY_TOP_S, s))
        base = max(FUSELAGE_TOP(y(s)), top - 0.62)
        rings.append(canopy_ring(y(s), _interp(CANOPY_WIDTH, s), top, base))
    mesh_object(
        "Canopy",
        [v for ring_ in rings for v in ring_],
        [(i * 21 + j, i * 21 + j + 1, (i + 1) * 21 + j + 1, (i + 1) * 21 + j)
         for i in range(len(rings) - 1) for j in range(20)],
        exterior, mats["glass"], smooth=True, split_angle_deg=58.0,
    )
    # windscreen bow, rear bow, side rails and the two side-window frames
    for name, s, radius in (("Foot", 2.45, 0.018), ("Windscreen", 2.62, 0.020),
                            ("Mid", 3.20, 0.014), ("Rear", 4.40, 0.016),
                            ("RearFixed", 4.78, 0.014)):
        top = z(_interp(CANOPY_TOP_S, s))
        base = max(FUSELAGE_TOP(y(s)), top - 0.62)
        tube_from_points(f"CanopyFrame{name}",
                         canopy_ring(y(s), _interp(CANOPY_WIDTH, s) + 0.004,
                                     top + 0.004, base, count=15),
                         radius, exterior, mats["frame"])
    for side in (-1.0, 1.0):
        points = [(side * (_interp(CANOPY_WIDTH, s) + 0.002), y(s),
                   max(FUSELAGE_TOP(y(s)), z(_interp(CANOPY_TOP_S, s)) - 0.62))
                  for s in ss]
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", points, 0.012,
                         exterior, mats["frame"])
    # windscreen armour glass
    s0, s1 = 2.62, 2.85
    top0 = z(_interp(CANOPY_TOP_S, s0))
    top1 = z(_interp(CANOPY_TOP_S, s1))
    pane = [(-_interp(CANOPY_WIDTH, s0) * 0.90, y(s0), top0 - 0.02),
            (_interp(CANOPY_WIDTH, s0) * 0.90, y(s0), top0 - 0.02),
            (_interp(CANOPY_WIDTH, s1) * 0.84, y(s1), top1 - 0.05),
            (-_interp(CANOPY_WIDTH, s1) * 0.84, y(s1), top1 - 0.05)]
    mesh_object("WindscreenArmour", pane, [(0, 1, 2, 3)], exterior, mats["glass"])


def build_cockpit(exterior, mats):
    s0, s1 = 2.25, 4.15
    bottom = FUSELAGE_BOTTOM(y(3.0)) + 0.55
    sill = FUSELAGE_TOP(y(3.0)) + 0.02
    width = 0.34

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
        # fallback panel above the coaming, so the cockpit eye sees it
        quad("CockpitPanel",
             (-0.24, y(2.42), 0.44), (0.24, y(2.42), 0.44),
             (0.24, y(2.35), 0.58), (-0.24, y(2.35), 0.58)),
        box("CockpitCoaming", (0.0, y(2.40), 0.42), (0.50, 0.08, 0.05),
            exterior, mats["cockpit"]),
        quad("CockpitSeatBack",
             (-0.22, y(3.90), bottom), (0.22, y(3.90), bottom),
             (0.22, y(3.90), bottom + 0.48), (-0.22, y(3.90), bottom + 0.48)),
        quad("CockpitSeatPan",
             (-0.22, y(3.55), bottom + 0.02), (0.22, y(3.55), bottom + 0.02),
             (0.22, y(3.90), bottom + 0.05), (-0.22, y(3.90), bottom + 0.05)),
    ]
    cockpit = bpy.data.objects.new("CockpitInterior", None)
    exterior.objects.link(cockpit)
    cockpit.location = (0.0, 0.0, 0.0)
    for obj in tub:
        _parent(obj, cockpit)


# ---------------------------------------------------------------------------
# Booms, engines, propellers and turbo/radiator details
# ---------------------------------------------------------------------------
def boom_ring(x: float, s: float, rx: float, rz: float, zc: float, count=24):
    return [(x + rx * math.cos(math.tau * i / count), y(s),
             zc + rz * math.sin(math.tau * i / count)) for i in range(count)]


def build_booms(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        x = sign * BOOM_X
        # (s, half-width, half-height, centre z, |x| centre). The forward
        # engine cowling is the spinner-to-cowl section; aft of the wing the
        # values are read from the drawing's side envelope (top/bottom) and
        # plan outer edge. The radiator/turbo fairing is part of the boom's own
        # outboard bulge, so the plan outer edge already carries it.
        profile = [
            (BOOM_FRONT_S, 0.05, 0.05, -0.24, 2.43),
            (1.25, 0.14, 0.13, -0.24, 2.43),
            (1.50, 0.30, 0.27, -0.24, 2.43),
            (1.80, 0.44, 0.40, -0.24, 2.43),
            (2.10, 0.52, 0.50, -0.24, 2.42),
            (2.60, 0.55, 0.50, -0.24, 2.43),
            (3.20, 0.58, 0.50, -0.24, 2.40),
            (4.20, 0.55, 0.47, -0.20, 2.42),
        ]
        # Aft of the wing root the boom's top and bottom are the drawing's own
        # side envelope (the top is the boom/fuselage spine, the bottom the
        # radiator fairing and the rounded boom tail). Cap the top at the fin
        # base so the fin, not the boom, supplies the silhouette above it.
        aft = [
            (4.6, 0.52, 2.42), (5.0, 0.50, 2.42), (5.5, 0.47, 2.40),
            (6.0, 0.47, 2.40), (6.5, 0.50, 2.41), (7.0, 0.56, 2.48),
            (7.5, 0.58, 2.50), (8.0, 0.46, 2.37), (8.5, 0.42, 2.33),
            (9.0, 0.40, 2.31), (9.5, 0.39, 2.30), (10.0, 0.38, 2.29),
            (10.5, 0.30, 2.29), (11.0, 0.16, 2.30), (11.3, 0.06, 2.30),
        ]
        for s, rx, xc in aft:
            top = min(side_top(s), FIN_BASE_Z)
            bot = side_bottom(s)
            profile.append((s, rx, 0.5 * (top - bot), 0.5 * (top + bot), xc))
        rings = [boom_ring(sign * xc, s, rx, rz, zc)
                 for s, rx, rz, zc, xc in profile]
        loft("Boom" + side, rings, exterior, mats["skin"], cap_start=True,
             cap_end=True, split_angle_deg=36.0)

        # exhaust stacks (three per side, on the outboard cowling)
        for k in range(3):
            s = 2.55 + 0.28 * k
            cylinder_between(f"Exhaust{side}{k}",
                             (x + sign * 0.42, y(s), -0.05),
                             (x + sign * 0.52, y(s), -0.15),
                             0.045, exterior, mats["exhaust"], vertices=8)

        build_engine_prop(x, sign, side, exterior, mats)


def build_engine_prop(x, sign, side, exterior, mats):
    """Spinner, 3 blades and the PropellerL/R contract empty.

    Outward-turning at the top (P-38 practice): the port (left) propeller is
    counter-clockwise seen from behind, the starboard one clockwise. The blades
    are drawn in the port/starboard orientation; the sim's `rotation` keys
    drive the torque/gyro cancellation.
    """
    hub = bpy.data.objects.new("Propeller" + side, None)
    exterior.objects.link(hub)
    hub.location = (x, y(1.30), THRUST_Z)
    # spinner cone: s 1.12 tip -> s 1.55 base, on the boom/thrust axis
    rings = []
    for s, r in ((1.12, 0.035), (1.22, 0.11), (1.35, 0.18), (1.55, 0.205)):
        rings.append([(x + r * math.cos(math.tau * i / 18), y(s),
                       THRUST_Z + r * math.sin(math.tau * i / 18)) for i in range(18)])
    spinner = loft("Spinner" + side, rings, exterior, mats["metal"],
                   cap_start=True, cap_end=True, split_angle_deg=40.0)
    _parent(spinner, hub)

    # 3 twisted, tapered blades in the disc plane (XZ); chord tangential with
    # a pitch rotation, thickness along Y. The tip closes to a narrow rounded
    # station so the blade does not render as a flat rectangular paddle.
    yy = y(1.46)
    for k in range(3):
        theta = math.radians(90.0 + 120.0 * k) * (1 if sign < 0 else -1)
        rx, rz = math.cos(theta), math.sin(theta)
        tx, tz = -rz, rx
        rings = []
        for r, chord, pitch, thick in ((0.22, 0.20, 0.50, 0.055),
                                       (0.85, 0.23, 0.42, 0.050),
                                       (1.35, 0.19, 0.32, 0.040),
                                       (1.62, 0.13, 0.26, 0.030),
                                       (1.75, 0.025, 0.22, 0.018)):
            cx = x + rx * r
            cz = THRUST_Z + rz * r
            cdir = (tx * math.cos(pitch), math.sin(pitch), tz * math.cos(pitch))
            hdir = (-tx * math.sin(pitch), math.cos(pitch), -tz * math.sin(pitch))
            ring_ = []
            for sc, sh in ((-0.5, -0.5), (-0.5, 0.5), (0.5, 0.5), (0.5, -0.5)):
                ring_.append((cx + cdir[0] * chord * sc + hdir[0] * thick * sh,
                              yy + cdir[1] * chord * sc + hdir[1] * thick * sh,
                              cz + cdir[2] * chord * sc + hdir[2] * thick * sh))
            rings.append(ring_)
        blade = loft(f"PropBlades{side}{k}", rings, exterior, mats["frame"],
                     cap_start=True, cap_end=True, split_angle_deg=48.0)
        _parent(blade, hub)


def _parent(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


# ---------------------------------------------------------------------------
# Gear
# ---------------------------------------------------------------------------
def boom_bottom_z(s: float) -> float:
    # The boom underside where the main gear attaches (s 4.65), from the
    # drawing's side envelope; the gear leg is a fixed length below it.
    return -0.62


def build_gear(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        x = sign * BOOM_X
        axle_z = GROUND_Z + MAIN_WHEEL_RADIUS
        top = (x, y(MAIN_S), boom_bottom_z(MAIN_S) + 0.08)
        node = bpy.data.objects.new("GearMain" + side, None)
        exterior.objects.link(node)
        node.location = top
        parts = [
            cylinder_between("GearLeg" + side, top, (x, y(MAIN_S), axle_z),
                             0.080, exterior, mats["metal"]),
            cylinder_between("GearAxle" + side, (x - 0.20, y(MAIN_S), axle_z),
                             (x + 0.20, y(MAIN_S), axle_z), 0.055, exterior,
                             mats["metal"], vertices=10),
            cylinder("GearWheel" + side, (x, y(MAIN_S), axle_z), MAIN_WHEEL_RADIUS,
                     MAIN_WHEEL_WIDTH, exterior, mats["tyre"], axis=(1, 0, 0),
                     vertices=30),
        ]
        for part in parts:
            _parent(part, node)

    axle_z = GROUND_Z + NOSE_WHEEL_RADIUS
    top = (0.0, y(NOSE_S), FUSELAGE_BOTTOM(y(NOSE_S)) + 0.02)
    nose = bpy.data.objects.new("GearTail", None)
    exterior.objects.link(nose)
    nose.location = top
    parts = [
        cylinder_between("GearNoseLeg", top, (0.0, y(NOSE_S), axle_z), 0.060,
                         exterior, mats["metal"]),
        cylinder_between("GearNoseAxle", (-0.14, y(NOSE_S), axle_z),
                         (0.14, y(NOSE_S), axle_z), 0.045, exterior, mats["metal"],
                         vertices=10),
        cylinder("GearNoseWheel", (0.0, y(NOSE_S), axle_z), NOSE_WHEEL_RADIUS,
                 NOSE_WHEEL_WIDTH, exterior, mats["tyre"], axis=(1, 0, 0),
                 vertices=26),
    ]
    for part in parts:
        _parent(part, nose)


# ---------------------------------------------------------------------------
# Weapons and details
# ---------------------------------------------------------------------------
def build_weapons(exterior, mats):
    # 4 x .50 M2 + 1 x 20 mm M2 in the nacelle nose. The nose section at s 0.3
    # is 0.68 m deep and 0.51 m wide, centred on z -0.245, so the cluster is
    # placed around that centre (the earlier +0.27..+0.41 m heights were the
    # old F-drawing frame and put the barrels above the nose skin). The sim
    # body coordinates (x forward, y right, z down) live in aircraft.json.
    cannon_z = -0.245
    cylinder_between("HispanoMuzzle", (0.0, y(-0.05), cannon_z),
                     (0.0, y(1.10), cannon_z), 0.042, exterior,
                     mats["dark"], vertices=12)
    muzzles = [(-0.22, -0.14), (0.22, -0.14), (-0.22, -0.34), (0.22, -0.34)]
    for k, (dx, dz) in enumerate(muzzles):
        cylinder_between(f"M2Muzzle{k}", (dx, y(0.24), dz),
                         (dx, y(1.15), dz), 0.026, exterior,
                         mats["dark"], vertices=10)
    # four ejection chutes on the nose belly (dark slots just proud of the skin)
    for k, dx in enumerate((-0.26, 0.10)):
        s_belly = 1.00
        box(f"EjectionChute{k}", (dx, y(s_belly),
                                  side_bottom(s_belly) + 0.005),
            (0.10, 0.30, 0.03), exterior, mats["dark"])

    # J chin: the L drawing's belly carries the deep intercooler/radiator
    # intakes, so only the two dark intake mouths are added as shallow slots
    # on the belly rather than a box hanging below the drawn outline.
    for dx in (-0.24, 0.24):
        s_mouth = 0.70
        box(f"ChinMouth{dx:+.0f}", (dx, y(s_mouth),
                                    side_bottom(s_mouth) + 0.005),
            (0.20, 0.30, 0.03), exterior, mats["dark"])


def build_details(exterior, mats):
    # pitot/probe on the nose (the F drawing carries a small nose probe)
    cylinder_between("NosePitot", (0.0, y(0.01), z(-0.62)),
                     (0.0, y(0.30), z(-0.62)), 0.014, exterior,
                     mats["metal"], vertices=6)
    # antenna mast behind the canopy
    cylinder_between("AntennaMast", (0.0, y(4.55), FUSELAGE_TOP(y(4.55)) - 0.02),
                     (0.0, y(4.62), FUSELAGE_TOP(y(4.62)) + 0.20), 0.014,
                     exterior, mats["frame"], vertices=6)
    smoke = bpy.data.objects.new("DamageSmokeAnchor", None)
    exterior.objects.link(smoke)
    smoke.location = (0.0, y(5.6), z(0.0))
    centre = bpy.data.objects.new("FuselageCenter", None)
    exterior.objects.link(centre)
    centre.location = (0.0, 0.0, 0.0)


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
def build_fuselage(exterior, mats):
    stations = sorted({0.02 + i * (FUSELAGE_END_S - 0.02) / 110 for i in range(111)}
                      | {0.5, 0.8, 1.2, 1.8, 2.2, 2.8, 3.4, 4.0, 4.5, 5.2})
    loft("Fuselage", [ring(s) for s in stations], exterior, mats["skin"],
         cap_start=True, cap_end=True, split_angle_deg=32.0)


def consolidate(exterior, mats):
    objects = collection_objects(exterior)
    protected = {part for obj in objects if obj.name.startswith(
        ("Propeller", "Gear", "Flap", "Aileron", "Rudder", "Elevator",
         "DiveFlap", "CockpitInterior", "Canopy", "M2", "Hispano", "ChinMouth",
         "Ejection"))
                 for part in descendants(obj)}
    for obj in objects:
        if obj.type != "MESH":
            continue
        attr = obj.data.color_attributes.new(name="paint_side", type="FLOAT_COLOR",
                                             domain="CORNER")
        side = float(obj.name.startswith(("Boom", "Turbo", "Fin", "Rudder")))
        attr.data.foreach_set("color", [side, side, side, 1] * len(attr.data))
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
                ("Fuselage", "Wing", "Tailplane", "Fin", "Rudder", "Boom",
                 "Turbo", "BoomRadiator", "GearWheel", "GearNoseWheel",
                 "Canopy", "Chin", "DiveFlap")):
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
    paint = textures / "p38j_paint_albedo.png"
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
    build_canopy(exterior, mats)
    build_cockpit(exterior, mats)
    build_booms(exterior, mats)
    build_wing(exterior, mats)
    build_tail(exterior, mats)
    build_gear(exterior, mats)
    build_weapons(exterior, mats)
    build_details(exterior, mats)
    if os.getenv("P38J_BOUNDS") == "1":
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
        ao = str(textures / "p38j_camo_ao.png")
        bake_atlas_ao(painted, ao)
        attach_occlusion(skin_mat, ao)
    for obj in objects:
        if obj.type == "MESH":
            attr = obj.data.color_attributes.get("paint_side")
            if attr:
                obj.data.color_attributes.remove(attr)
    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["model_variant"] = "P-38J-25-LO, two Allison V-1710-89/91"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "art/aircraft" / ID / f"{ID}.blend"))
    export_glb(str(model / f"{ID}_lod0.glb"), objects)


if __name__ == "__main__":
    main()
