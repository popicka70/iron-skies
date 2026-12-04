"""Loft a B-24J-155-CO from AN 01-5E-3. Blender +Y nose, +Z up, metres."""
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
    export_glb, image_material, join_meshes, loft, material, mesh_object, naca_offset,
    new_collection, reset_scene, tube_from_points, uv_unwrap_all,
)
from aircraft_paint import atlas_unwrap, bake_atlas_ao, bake_paint, textured_objects, weather

ID = "b24j"
SPAN = 33.53
LENGTH = 20.47
# The AN sheet puts the 14 ft MAC at s=6.58 m. Use 29.8% MAC as the heavy
# loading datum (AAF serial 40-696 at 56,000 lb), not the cockpit station.
COG_S = 7.85
BP = Blueprint(ID, nose_y=COG_S, thrust_z=-0.30)
y = BP.y


def z(raw):
    return raw + BP.dz


def windows(*pairs):
    return [(y(start), y(end)) for start, end in pairs]


def anchors(points, convert=lambda value: value):
    return [(y(station), convert(value)) for station, value in points]


FUSELAGE_TOP = BP.top_curve(
    windows((0, 3.46), (5.30, 11.82), (16.46, 19.48)),
    anchors([(0.49, -0.02), (0.66, 0.14), (1.02, 0.155), (1.32, 0.11),
             (1.55, 0.06), (2.1, 0.13), (2.8, 0.23), (3.45, 0.28),
             (5.32, 0.746), (6.2, 0.748), (7.5, 0.713), (8.5, 0.705),
             (9.5, 0.678), (10.5, 0.648), (11.8, 0.622),
             (16.46, 0.485), (17.4, 0.475), (18.5, 0.445), (19.48, 0.454)], z))
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows((5.15, 13.00), (14.28, 14.86)),
    anchors([(5.15, -2.265), (6.2, -2.315), (7.1, -2.335),
             (8.3, -2.345), (9.5, -2.385), (10.6, -2.40),
             (11.3, -2.38), (11.8, -2.32), (12.3, -2.24), (13.0, -2.125),
             (14.28, -1.98), (14.86, -1.89)], z))
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows((0, 0.7), (6.40, 10.96), (16.66, 19.46)),
    anchors([(0.49, 0.37), (0.6, 0.403), (0.7, 0.43),
             (6.40, 1.13), (7.8, 1.13), (9.5, 1.13), (10.96, 1.13),
             (16.66, 0.793), (17.4, 0.74), (18.3, 0.68),
             (19.02, 0.60), (19.46, 0.535)]))

# AN plan stations outside the nacelle runs. At the two pairs of nacelles the
# leading edge is interpolated from the actual wing edges either side.
WING_STATIONS = [
    (0.01, 6.63, 10.65), (1.33, 6.65, 10.59), (2.44, 6.73, 10.48),
    (4.22, 6.81, 10.31), (6.80, 6.98, 10.07), (8.64, 7.10, 9.90),
    (10, 7.18, 9.77), (12, 7.31, 9.59), (14, 7.44, 9.42),
    (15.5, 7.54, 9.24), (16.3, 7.62, 9.00), (16.6, 7.80, 8.73),
    (16.71, 7.94, 8.54), (16.765, 8.17, 8.37),
]
TAIL_STATIONS = [
    (0.01, 16.91, 19.23), (0.72, 16.91, 19.23), (3.15, 16.91, 19.23),
    (3.65, 16.91, 18.80), (3.96, 16.91, 18.40),
]
WING = Planform([(x, y(a), y(b)) for x, a, b in WING_STATIONS], 0.01, SPAN / 2)
TAIL = Planform([(x, y(a), y(b)) for x, a, b in TAIL_STATIONS], 0.01, 3.96)
ENGINE_X = (3.3782, 7.7978)  # AN front elevation: 11 ft 1 in, then 14 ft 6 in.
ENGINE_Y = (y(5.24), y(5.45))
ENGINE_Z = (0.62, 0.68)
MAIN_X = 3.905
MAIN_S = 8.55
NOSE_S = 3.95
CONTACT_Z = -2.545
FIN_X = 3.96
# Read the lower half directly from the fin outline where the fuselage run
# overlaps it in the side mask, not from the combined run.
FIN_STATIONS = [
    (-0.84, 18.09, 18.23), (-0.80, 17.71, 18.59), (-0.65, 17.27, 19.02),
    (-0.42, 16.98, 19.27), (-0.12, 16.77, 19.38), (0.25, 16.67, 19.40),
    (0.65, 16.65, 19.40), (1.20, 16.66, 19.41), (1.50, 16.72, 19.34),
    (1.80, 16.86, 19.20), (2.00, 17.03, 19.02), (2.20, 17.31, 18.74),
    (2.30, 17.52, 18.53), (2.34, 17.69, 18.36), (2.385, 17.96, 18.10),
]


def empty(name, position, collection):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.location = position
    return obj


def parent_at(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def skin(station):
    a = y(station)
    return min(1.13, FUSELAGE_HALF_WIDTH(a)), FUSELAGE_TOP(a), FUSELAGE_BOTTOM(a)


def exponent(station):
    return 2.25 + 1.55 * min(1.0, max(0.0, (station - 0.65) / 2.4))


def section_point(s, angle, offset=0.0):
    half, top, bottom = skin(s)
    c, t = math.cos(angle), math.sin(angle)
    power = 2.0 / exponent(s)
    return ((half + offset) * math.copysign(abs(c) ** power, c), y(s),
            (top + bottom) / 2 + ((top - bottom) / 2 + offset)
            * math.copysign(abs(t) ** power, t))


def glazed_patch(name, point, exterior, mats):
    div = 8
    verts = [point(i / div, j / div) for i in range(div + 1) for j in range(div + 1)]
    faces = [(a, a + 1, a + div + 2, a + div + 1)
             for i in range(div) for j in range(div) for a in [i * (div + 1) + j]]
    mesh_object(name, verts, faces, exterior, mats["window"])
    for boundary in (verts[:div + 1], verts[-div - 1:], verts[::div + 1], verts[div::div + 1]):
        tube_from_points(name + "Frame", boundary, 0.016, exterior, mats["trim"], resolution=0)


def window(name, corners, sign, exterior, mats):
    a, b, c, d = corners

    def point(s, height):
        half, top, bottom = skin(s)
        t = min(0.999, abs((2 * height - top - bottom) / (top - bottom)))
        return (sign * (half * (1 - t ** exponent(s)) ** (1 / exponent(s)) + 0.012),
                y(s), height)

    def bilinear(u, v):
        blend = ((1 - u) * (1 - v), u * (1 - v), u * v, (1 - u) * v)
        station, height = (sum(w * p[i] for w, p in zip(blend, (a, b, c, d))) for i in (0, 1))
        return point(station, z(height))

    glazed_patch(name, bilinear, exterior, mats)


def build_body(exterior, mats):
    stations = sorted({0.49 + i * (19.92 - 0.49) / 100 for i in range(101)}
                      | {3.45, 3.60, 3.72, 3.92, 4.12, 4.35})
    loft("Fuselage", [[section_point(s, i * math.tau / 40) for i in range(40)]
                      for s in stations], exterior, mats["airframe"])
    for a0, a1 in ((4, 36), (39, 72), (75, 105), (108, 141), (144, 176)):
        glazed_patch("NoseTurretPane", lambda u, v: section_point(
            0.49 + 0.65 * u, math.radians(a0 + v * (a1 - a0)), 0.019), exterior, mats)
    front_pane = [section_point(0.47, math.radians(a), 0.018) for a in range(0, 181, 10)]
    mesh_object("NoseTurretFront", front_pane, [tuple(range(len(front_pane)))],
                exterior, mats["window"])
    for a0, a1 in ((28, 56), (58, 89), (91, 122), (124, 152)):
        glazed_patch("FrontWindscreen", lambda u, v: section_point(
            3.53 + 0.44 * u, math.radians(a0 + v * (a1 - a0)), 0.017), exterior, mats)
    for sign, side in ((-1, "L"), (1, "R")):
        for label, corners in {
            "Windscreen": [(3.62, 0.39), (3.98, 0.70), (4.17, 0.70), (3.96, 0.40)],
            "PilotWindow": [(4.02, 0.385), (4.23, 0.70), (4.69, 0.68), (4.75, 0.395)],
            "SideWindow": [(4.82, 0.395), (4.76, 0.68), (5.02, 0.64), (5.12, 0.39)],
            "NavigatorWindow": [(2.06, -0.32), (2.38, -0.32), (2.38, -0.72), (2.06, -0.72)],
            "BombardierWindow": [(0.92, -1.52), (1.50, -1.49), (1.51, -1.84), (1.16, -1.77)],
            "WaistWindow": [(14.05, 0.02), (14.79, 0.02), (14.79, -0.49), (14.05, -0.49)],
        }.items():
            window(label + side, corners, sign, exterior, mats)
        cylinder_between(f"WaistBarrel{side}", (sign * 1.0, y(14.4), z(-0.27)),
                         (sign * 1.42, y(14.58), z(-0.29)), 0.032, exterior, mats["dark"])

    # Roller shutters close flush to the round belly; no projecting hinge doors.
    for angle in (math.radians(230), math.radians(270), math.radians(310)):
        tube_from_points("BombBayTrack", [section_point(s, angle, 0.008)
                         for s in (7.15, 8, 9, 10, 11.75)], 0.013, exterior,
                         mats["seam"], resolution=0)
    for s in [7.15, 7.34, 8.0, 8.66, 9.32, 9.98, 10.64, 11.30, 11.75]:
        for a0, a1 in ((230, 268), (272, 310)):
            tube_from_points("BombBaySlat", [section_point(s, math.radians(a), 0.008)
                             for a in range(a0, a1 + 1, 3)], 0.009, exterior,
                             mats["seam"], resolution=0)


def wing_z(x):
    return 1.02 + max(0, abs(x) - 3.38) * 0.016


def wing_point(surface, x, f, upper):
    le, te = surface.edges(x)
    chord = le - te
    if surface is WING:
        height = wing_z(x)
        thick = 0.145 - 0.068 * abs(x) / WING.tip_x
        camber = 0.013
    else:
        height, thick, camber = z(-0.02), 0.088, 0.0
    yc, yt, _ = naca_offset(camber, 0.4, thick, f)
    return (x, le - f * chord, height + (yc + (yt if upper else -yt)) * chord)


def surface_panel(name, surface, xs, start, end, exterior, mat):
    fractions = [start + (end - start) * (1 - math.cos(math.pi * i / 16)) / 2
                 for i in range(17)]
    loop = [(f, True) for f in fractions]
    if end == 1:
        loop[-1] = (1 - 1e-5, True)
    loop += [(f, False) for f in reversed(fractions) if f > 0]
    return loft(name, [[wing_point(surface, x, f, upper) for f, upper in loop]
                       for x in xs], exterior, mat)


def build_surfaces(exterior, mats):
    mat = mats["airframe"]
    for sign, side in ((-1, "L"), (1, "R")):
        for label, surface, lo, hi, split, moving in (
                ("WingCenter", WING, 0, 1.18, 1, None),
                ("WingInner", WING, 1.18, 9.26, 0.77, "Flap"),
                ("WingOuter", WING, 9.26, 16.28, 0.74, "Aileron"),
                ("WingTip", WING, 16.28, WING.tip_x, 1, None),
                ("Tailplane", TAIL, 0, TAIL.tip_x, 0.55, "Elevator")):
            xs = [sign * x for x in span_stations(hi, 19 if hi - lo > 4 else 12, lo)]
            fixed = surface_panel(label + side, surface, xs, 0, split, exterior, mat)
            if label == "WingInner":
                cut_well(fixed, sign, exterior, mats)
            if moving:
                obj = surface_panel(moving + side, surface, xs, split + 0.002, 1, exterior, mat)
                a = wing_point(surface, xs[0], split, True)
                bpy.context.scene.cursor.location = a
                bpy.ops.object.select_all(action="DESELECT")
                obj.select_set(True)
                bpy.context.view_layer.objects.active = obj
                bpy.ops.object.origin_set(type="ORIGIN_CURSOR")

    rudder = empty("Rudder", (0, y(18.47), z(0.55)), exterior)
    for sign, side in ((-1, "L"), (1, "R")):
        def fin_ring(h, a, b, control):
            hinge = max(a + 0.001, min(b - 0.001, 18.57 + 0.041 * h))
            c, d = (hinge + 0.005, b) if control else (a, hinge)
            d = max(d, c + 0.001)
            width = max(0.008, min(0.145, (b - a) * 0.087))
            return [(sign * FIN_X + width * math.sin(i * math.tau / 28)
                     * (0.52 if control else 1.0),
                     y(c + (d - c) * (1 - math.cos(i * math.tau / 28)) / 2), z(h))
                    for i in range(28)]
        loft("Fin" + side, [fin_ring(*row, False) for row in FIN_STATIONS], exterior, mat)
        rows = [row for row in FIN_STATIONS if row[2] > 18.59]
        obj = loft("Rudder" + side, [fin_ring(*row, True) for row in rows], exterior, mat)
        parent_at(obj, rudder)


def cut_well(wing, sign, exterior, mats):
    well_x, well_y = sign * 6.15, y(MAIN_S)
    # The uplock lies outboard of the hinge, not behind the engine.
    cutter = cylinder("WellCutter", (well_x, well_y, 0.49), 0.63, 0.97,
                      exterior, vertices=40, smooth=False)
    modifier = wing.modifiers.new("OutboardWheelWell", "BOOLEAN")
    modifier.operation, modifier.object = "DIFFERENCE", cutter
    bpy.ops.object.select_all(action="DESELECT")
    wing.select_set(True)
    bpy.context.view_layer.objects.active = wing
    bpy.ops.object.modifier_move_up(modifier=modifier.name)
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    cylinder("WheelWellRoof", (well_x, well_y, 0.960), 0.61, 0.014,
             exterior, mats["well"], vertices=32)


def ellipse_ring(cx, cy, cz, width, height, count=32):
    return [(cx + width * math.cos(i * math.tau / count), cy,
             cz + height * math.sin(i * math.tau / count)) for i in range(count)]


def build_engines(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        for index, (span_x, yy, zz) in enumerate(zip(ENGINE_X, ENGINE_Y, ENGINE_Z), 1):
            label, x = f"{side}{index}", sign * span_x
            profile = [(0.17, .67, .59, 0), (0.23, .77, .68, 0),
                       (0.38, .79, .71, 0), (0.84, .79, .72, 0.02),
                       (1.52, .78, .69, 0.025), (2.08, .73, .63, .07),
                       (2.58, .54, .51, .16), (3.00, .37, .36, .26),
                       (3.47, .12, .17, .34), (3.57, .025, .04, .37)]
            rings = [ellipse_ring(x, yy - d, zz + dz, rx, rz) for d, rx, rz, dz in profile]
            rings.insert(0, ellipse_ring(x, yy - 0.28, zz, .55, .50))
            loft("Nacelle" + label, rings, exterior, mats["airframe"], cap_start=False)
            cylinder("RadialCrankcase" + label, (x, yy - .32, zz), .24, .12,
                     exterior, mats["trim"], axis=(0, 1, 0))
            for i in range(14):
                a = math.tau * i / 14
                p = (math.cos(a), math.sin(a))
                cylinder_between("RadialCylinder", (x + .19 * p[0], yy - .36, zz + .19 * p[1]),
                                 (x + .51 * p[0], yy - .36, zz + .46 * p[1]),
                                 .065, exterior, mats["well"], vertices=8)
            for face in (-1, 1):
                intake_x = x + face * .666
                loft("OilCoolerLip" + label, [
                    ellipse_ring(intake_x, yy - .18, zz - .045, .115, .265, 22),
                    ellipse_ring(intake_x, yy - .138, zz - .045, .100, .235, 22),
                ], exterior, mats["trim"])
                loft("OilCoolerIntake" + label, [
                    ellipse_ring(intake_x, yy - .132, zz - .045, .081, .200, 22),
                    ellipse_ring(intake_x, yy - .16, zz - .045, .08, .19, 22),
                ], exterior, mats["dark"])
            loft("PropellerHub" + label, [ellipse_ring(x, yy + d, zz, r, r, 20)
                 for d, r in [(.068, .038), (.027, .12), (-.075, .14), (-.20, .13)]],
                 exterior, mats["trim"])
            prop = empty("Propeller" + label, (x, yy, zz), exterior)
            for i in range(3):
                theta = math.pi / 2 + i * math.tau / 3
                c, s = math.cos(theta), math.sin(theta)
                rings = []
                for r, chord, pitch in [(.11, .13, 47), (.43, .22, 40), (.87, .28, 31),
                                        (1.39, .24, 24), (1.68, .15, 19), (1.765, .025, 17)]:
                    a = math.radians(pitch)
                    rings.append([(x + r * c - q * s, yy + q * math.tan(a) + t,
                                   zz + r * s + q * c)
                                  for j in range(12)
                                  for q, t in [(chord * .5 * math.cos(j * math.tau / 12),
                                                .027 * math.sin(j * math.tau / 12))]])
                obj = loft("PropellerBlades" + label, rings, exterior, mats["dark"])
                parent_at(obj, prop)


def build_gear(exterior, mats):
    for label, x, station, pivot_z, radius, width in (
            ("MainL", -MAIN_X, MAIN_S, .96, .55, .35),
            ("MainR", MAIN_X, MAIN_S, .96, .55, .35),
            ("Tail", 0, NOSE_S, -1.24, .32, .20)):
        yy, axle = y(station), CONTACT_Z + radius
        node = empty("Gear" + label, (x, yy, pivot_z), exterior)
        strut = cylinder_between("GearStrut" + label, (x, yy, pivot_z), (x, yy, axle),
                                 .095, exterior, mats["trim"])
        tyre = cylinder("GearTyre" + label, (x, yy, axle), radius, width, exterior,
                        mats["tire"], axis=(1, 0, 0), vertices=36)
        hub = cylinder("GearHub" + label, (x, yy, axle), radius * .57, width * 1.04,
                        exterior, mats["trim"], axis=(1, 0, 0), vertices=28)
        brace = cylinder_between("GearDragBrace" + label, (x, yy - .73, pivot_z),
                                 (x, yy, axle + .62), .046, exterior, mats["trim"])
        for part in (strut, tyre, hub, brace):
            parent_at(part, node)


def turret(name, s, height, sizes, exterior, mats):
    rx, ry, rz = sizes
    rings = [[(rx * math.cos(v) * math.cos(i * math.tau / 32),
               y(s) + ry * math.cos(v) * math.sin(i * math.tau / 32),
               z(height) + rz * math.sin(v))
              for i in range(32)]
             for v in [math.pi * (k / 14 - 0.5) * 0.994 for k in range(15)]]
    shell = loft(name, rings, exterior, mats["glass"])
    for k in (3, 7, 11):
        tube_from_points(name + "Frame", rings[k] + rings[k][:1],
                         .018, exterior, mats["trim"], resolution=0)
    for i in (0, 8, 16, 24):
        tube_from_points(name + "Bow", [ring[i] for ring in rings],
                         .017, exterior, mats["trim"], resolution=0)
    return shell


def build_turrets(exterior, mats):
    # A-6 nose, Martin A-3 upper, partially recessed Sperry and A-6 tail.
    turret("NoseTurret", .81, -.37, (.435, .38, .53), exterior, mats)
    turret("DorsalTurret", 5.94, .73, (.565, .565, .326), exterior, mats)
    ball_lift = empty("BallTurretLift", (0, y(12.35), z(-1.98)), exterior)
    turret("BallTurret", 12.35, -1.98, (.505, .50, .40), exterior, mats)
    turret("TailTurret", 19.75, -.27, (.422, .355, .695), exterior, mats)
    for label, s0, s1, h, h1, spread in (
            ("Nose", .52, .0, -.64, -.83, .278), ("Dorsal", 5.69, 5.17, .86, .86, .31),
            ("Ball", 12.45, 12.99, -2.24, -2.30, .24),
            ("Tail", 19.98, LENGTH, -.64, -.79, .318)):
        for side in (-1, 1):
            x = side * spread
            cylinder_between(label + "TurretBarrel", (x, y(s0), z(h)), (x, y(s1), z(h1)),
                             .023, exterior, mats["dark"], vertices=10)
    for obj in collection_objects(exterior):
        if obj != ball_lift and obj.name.startswith("BallTurret"):
            parent_at(obj, ball_lift)
    cylinder("LoopAerial", (0, y(11.25), z(.68)), .065, .13, exterior, mats["trim"])
    loft("LoopFairing", [ellipse_ring(0, y(s), z(.74), r, r * .46) for s, r in
                         [(11.02, .014), (11.19, .165), (11.34, .18), (11.55, .018)]],
         exterior, mats["trim"])


def consolidate(exterior, mats):
    objects = collection_objects(exterior)
    protected = {part for obj in objects if obj.name.startswith(
        ("Propeller", "Gear", "Flap", "Aileron", "Rudder", "Elevator", "BallTurretLift"))
                 for part in descendants(obj)}
    for obj in objects:
        if obj.type == "MESH":
            attr = obj.data.color_attributes.new(name="paint_side", type="FLOAT_COLOR", domain="CORNER")
            fin = obj.name.startswith(("Fin", "Rudder"))
            value = float(obj.name == "Fuselage" or fin)
            attr.data.foreach_set("color", [value, value, value, 1] * len(attr.data))
            attr = obj.data.color_attributes.new(name="paint_fin", type="FLOAT_COLOR", domain="CORNER")
            value = float(fin)
            attr.data.foreach_set("color", [value, value, value, 1] * len(attr.data))
    for group, material in (("Skin", mats["airframe"]), ("Trim", mats["trim"]),
                            ("Glass", mats["glass"]), ("Windows", mats["window"]),
                            ("Dark", mats["dark"]), ("Well", mats["well"]),
                            ("Seams", mats["seam"])):
        parts = [obj for obj in collection_objects(exterior)
                 if obj.type == "MESH" and obj not in protected
                 and len(obj.material_slots) == 1 and obj.material_slots[0].material == material]
        if parts:
            join_meshes("Exterior" + group, parts, exterior)


def print_bounds(exterior):
    bpy.context.view_layer.update()
    for obj in collection_objects(exterior):
        if obj.type == "MESH" and obj.name.startswith((
                "Fuselage", "Wing", "Tailplane", "Fin", "Rudder", "Nacelle",
                "NoseTurret", "TailTurret", "BallTurret", "DorsalTurret", "GearTyre")):
            coords = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
            bounds = [(min(co[i] for co in coords), max(co[i] for co in coords)) for i in range(3)]
            print(f"BOUNDS {obj.name}: " + " ".join(
                f"{axis} {lo:.3f}..{hi:.3f} ({hi-lo:.3f})"
                for axis, (lo, hi) in zip("xyz", bounds)))


def main():
    root = Path(__file__).resolve().parents[2]
    model = root / "game/assets/aircraft" / ID / "model"
    textures = model / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    reset_scene()
    exterior = new_collection("EXTERIOR")
    fast = os.getenv("AIRCRAFT_FAST") == "1"
    paint = textures / "b24j_paint_albedo.png"
    if not paint.exists():
        image = bpy.data.images.new("b24j_placeholder", 8, 8)
        image.pixels = [0.57, 0.59, 0.61, 1.0] * 64
        image.filepath_raw = str(paint)
        image.file_format = "PNG"
        image.save()
    mats = {
        "airframe": image_material("airframe", str(paint), roughness=.39, metallic=.62),
        "trim": material("trim", (.31, .33, .34), .43, .62),
        "dark": material("dark", (.02, .022, .025), .50, .15),
        "seam": material("seam", (.15, .16, .17), .56, .28),
        "well": material("wheel_well", (.11, .12, .075), .66, .18),
        "tire": material("tire", (.023, .025, .027), .86, 0),
        "window": material("window", (.028, .055, .074), .28, .14, double_sided=True),
        "glass": material("glass", (.12, .18, .21), .18, .10, alpha=.68, double_sided=True),
    }
    build_body(exterior, mats)
    build_surfaces(exterior, mats)
    build_engines(exterior, mats)
    build_gear(exterior, mats)
    build_turrets(exterior, mats)
    empty("DamageSmokeAnchor", (0, y(8.7), 1.1), exterior)
    empty("FuselageCenter", (0, 0, 0), exterior)
    print_bounds(exterior)
    consolidate(exterior, mats)
    if not fast:
        objects = collection_objects(exterior)
        painted = textured_objects(objects)
        atlas_unwrap(painted)
        uv_unwrap_all([obj for obj in objects if obj.type == "MESH" and obj not in painted])
        bake_paint(painted, ID, str(paint), size=4096)
        weather(str(paint))
        albedo = bpy.data.images.get(paint.name)
        albedo.reload()
        albedo.pack()
        ao = str(textures / "b24j_camo_ao.png")
        bake_atlas_ao(painted, ao)
        attach_occlusion(mats["airframe"], ao)
    for obj in collection_objects(exterior):
        if obj.type == "MESH":
            for name in ("paint_side", "paint_fin"):
                attr = obj.data.color_attributes.get(name)
                if attr:
                    obj.data.color_attributes.remove(attr)
    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["model_variant"] = "B-24J-155-CO 44-40250; Consolidated A-6 nose and tail turrets"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "art/aircraft" / ID / f"{ID}.blend"))
    export_glb(str(model / f"{ID}_lod0.glb"), collection_objects(exterior))


if __name__ == "__main__":
    main()
