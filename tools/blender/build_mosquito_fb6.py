"""Loft the Mosquito FB Mk VI in the MAP 336 drawing's axes."""
from __future__ import annotations

import math
import os
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aircraft_blueprint import Blueprint, Planform, egg_section, span_stations
from aircraft_common import (
    attach_occlusion, collection_objects, cylinder, cylinder_between, descendants,
    export_glb, image_material, join_meshes, loft, material, mesh_object,
    naca_offset, new_collection, reset_scene, tube_from_points, uv_unwrap_all,
)
from aircraft_paint import atlas_unwrap, bake_atlas_ao, bake_paint, textured_objects, weather

ID = "mosquito-fb6"
SPAN, LENGTH = 16.51, 12.47
COG_S = 3.40
BP = Blueprint(ID, COG_S, 0)
y = BP.y
ENGINE_X, ENGINE_Z, PROP_S, PROP_R = 2.4892, -.12, .57, 1.905
MAIN_S, MAIN_Z, TAIL_S, TAIL_Z = 2.67, -2.31, 11.13, -1.03


def curve(method, pairs, from_drawing=False):
    return method([(y(0), y(LENGTH))],
                  [(y(s), h + BP.dz if from_drawing else h) for s, h in pairs])


# Use skin stations, not the combined wing/nacelle/fin silhouette. Ordinates
# in TOP/BOTTOM are in the raw side drawing's vertical frame.
FUSELAGE_HALF_WIDTH = curve(BP.half_width_curve, [
    (0, .015), (.18, .24), (.40, .37), (.74, .49), (1.15, .55), (1.58, .598),
    (2.15, .624), (3.0, .635), (4.0, .630), (5.0, .618), (6.0, .595),
    (7.0, .568), (8.0, .530), (9.0, .470), (10.0, .386), (10.7, .31),
    (11.4, .225), (12.0, .115), (12.32, .046), (LENGTH, .009),
])
FUSELAGE_TOP = curve(BP.top_curve, [
    (0, -.917), (.17, -.66), (.4, -.52), (.8, -.395), (1.25, -.305),
    (1.5, -.292), (2.25, -.27), (2.95, -.215), (3.55, -.11), (4.5, -.12),
    (5.5, -.13), (6.5, -.145), (7.5, -.164), (8.5, -.202), (9.5, -.24),
    (10.0, -.27), (10.8, -.31), (11.5, -.365), (12, -.44), (12.33, -.515),
    (LENGTH, -.551),
], from_drawing=True)
FUSELAGE_BOTTOM = curve(BP.bottom_curve, [
    (0, -.94), (.19, -1.21), (.45, -1.36), (.85, -1.48), (1.2, -1.565),
    (1.55, -1.61), (2.0, -1.63), (2.8, -1.65), (3.5, -1.66), (4.4, -1.64),
    (5.3, -1.60), (6, -1.546), (7, -1.456), (8, -1.355), (9, -1.22),
    (10, -1.077), (10.7, -.957), (11.3, -.868), (12, -.716),
    (12.33, -.624), (LENGTH, -.58),
], from_drawing=True)

# Paired ink edges, averaged port/starboard; interpolate the obscured wing
# under each nacelle. The inboard radiator leading edge is a distinct step.
WING_STATIONS = [
    (.01, 1.96, 6.22), (.635, 1.96, 6.04), (1.35, 1.96, 5.83),
    (1.90, 1.97, 5.66), (2.5, 2.22, 5.44), (3.12, 2.395, 5.26),
    (4.2, 2.44, 4.92), (5.0, 2.51, 4.66), (6.0, 2.54, 4.33),
    (7.0, 2.585, 4.005), (7.6, 2.61, 3.795), (7.87, 2.64, 3.65),
    (8.05, 2.69, 3.505), (8.15, 2.765, 3.38), (8.22, 2.875, 3.25),
    (8.255, 3.07, 3.10),
]
TAIL_STATIONS = [
    (.01, 10.63, 12.21), (.5, 10.65, 12.19), (1.0, 10.71, 12.165),
    (1.5, 10.795, 12.135), (2.0, 10.935, 12.095), (2.5, 11.12, 12.015),
    (2.75, 11.25, 11.96), (2.9, 11.345, 11.915), (3.0, 11.43, 11.865),
    (3.10, 11.57, 11.785), (3.135, 11.67, 11.71),
]
WING = Planform([(x, y(a), y(b)) for x, a, b in WING_STATIONS], .01, SPAN / 2)
TAIL = Planform([(x, y(a), y(b)) for x, a, b in TAIL_STATIONS], .01, 3.135)
FIN_STATIONS = [
    (-.36, 9.77, 11.58), (-.25, 9.82, 11.56), (.11, 9.99, 11.52),
    (.47, 10.10, 11.50), (.83, 10.24, 11.48), (1.19, 10.42, 11.44),
    (1.43, 10.59, 11.39), (1.55, 10.70, 11.35), (1.67, 10.84, 11.29),
    (1.74, 10.94, 11.21), (1.79, 11.06, 11.095),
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


def ellipse(x, s, h, rx, rz, n=36):
    return [(x + rx * math.cos(a), y(s), h + rz * math.sin(a))
            for a in (math.tau * i / n for i in range(n))]


def skin(s, n=40, offset=0):
    return egg_section(y(s), FUSELAGE_HALF_WIDTH(y(s)) + offset,
                       FUSELAGE_TOP(y(s)) + offset, FUSELAGE_BOTTOM(y(s)) - offset,
                       n, breadth_frac=.58, n_upper=2.1, n_lower=2.25)


def tube(name, points, radius, exterior, mat):
    return tube_from_points(name, points, radius, exterior, mat, resolution=0)


def build_body(exterior, mats):
    rows = sorted({LENGTH * i / 124 for i in range(125)} | {.13, .22, 1.26, 3.56, 12.38})
    loft("Fuselage", [skin(s) for s in rows], exterior, mats["skin"])
    for angle in (212, 270, 328):
        i = round(angle / 360 * 40)
        tube("VentralDoorSeam", [skin(s, offset=.004)[i] for s in
             (2.85, 3.0, 3.4, 3.9, 4.4, 4.9, 5.25)], .008, exterior, mats["seam"])
    for sign in (-1, 1):
        for x, station, h in ((.09, .04, .085), (.21, .125, .035)):
            cylinder_between("NoseGunPort", (sign * x, y(station), h),
                             (sign * x, y(station + .18), h), .026,
                             exterior, mats["seam"], vertices=16)
        for x, h in ((.12, -.615), (.26, -.56)):
            cylinder_between("BellyGunPort", (sign * x, y(1.02), h),
                             (sign * x, y(1.62), h + .025), .032,
                             exterior, mats["seam"], vertices=16)
        x = sign * 3.76
        tube("WingRack", [(x, y(s), h) for s, h in
             ((2.93, .22), (3.17, -.095), (3.86, -.095), (4.11, .26))],
             .060, exterior, mats["metal"])

    canopy = empty("Canopy", (0, y(2.42), .72), exterior)
    # The windscreen is a separate, planar central panel between flat quarter
    # panes. The sliding hood has curved, slightly bulged side lights.
    rings = [
        [(x, y(1.34), z) for x, z in
         [(-.39,.47),(-.24,.60),(.24,.60),(.39,.47)]],
        [(x, y(1.92), z) for x, z in
         [(-.545,.56),(-.27,.975),(.27,.975),(.545,.56)]],
        [(x, y(2.11), z) for x, z in
         [(-.552,.57),(-.29,.993),(.29,.993),(.552,.57)]],
        [(x, y(2.84), z) for x, z in
         [(-.555,.64),(-.27,.956),(.27,.956),(.555,.64)]],
        [(x, y(3.21), z) for x, z in
         [(-.508,.65),(-.22,.892),(.22,.892),(.508,.65)]],
        [(x, y(3.61), z) for x, z in
         [(-.255,.73),(-.13,.822),(.13,.822),(.255,.73)]],
    ]
    for j, (a, b) in enumerate(zip(rings, rings[1:])):
        for i in range(3):
            name = "FlatWindscreen" if j == 0 and i == 1 else "CanopyGlazing"
            pts = [a[i], a[i+1], b[i+1], b[i]]
            if j == 2 and i != 1:
                c = tuple(sum(p[k] for p in pts) / 4 for k in range(3))
                pts += [(c[0] + (-.095 if i == 0 else .095), c[1], c[2])]
                faces = [(k, (k + 1) % 4, 4) for k in range(4)]
            else:
                faces = [(0, 1, 2, 3)]
            parent_at(mesh_object(name, pts, faces, exterior, mats["glass"]), canopy)
    for j, ring in enumerate(rings[:-1]):
        parent_at(tube("CanopyBow", ring, .017 if j in (0, 1, 4) else .012,
                       exterior, mats["frame"]), canopy)
    for i in range(4):
        parent_at(tube("CanopyRail", [ring[i] for ring in rings], .013,
                       exterior, mats["frame"]), canopy)
    cockpit = empty("CockpitInterior", (0, y(2.23), .58), exterior)
    panel = [(-.405, y(1.83), .61), (.405, y(1.83), .61),
             (.32, y(1.76), .796), (-.32, y(1.76), .796)]
    parent_at(mesh_object("FallbackInstrumentPanel", panel, [(0,1,2,3)],
                          exterior, mats["frame"]), cockpit)
    parent_at(tube("FallbackCoaming", panel[1:] + panel[:1], .026,
                   exterior, mats["blade"]), cockpit)
    for x, r in [(-.245,.047),(-.137,.042),(-.028,.050),(.086,.045),(.200,.037)]:
        parent_at(cylinder("FallbackGauge", (x, y(1.80) - .015, .717), r, .020,
                           exterior, mats["metal"], axis=(0, 1, 0), vertices=20), cockpit)


def surface_point(surface, x, f, upper):
    le, te = surface.edges(x)
    chord = le - te
    if surface is WING:
        h = .232 + max(0, abs(x) - 2.5) * math.tan(math.radians(3))
        thick = .167 - .076 * abs(x) / WING.tip_x
        camber = .021
        h += (.27 - f) * chord * math.tan(math.radians(1.5))
    else:
        h, thick, camber = .346, .10, 0
    yc, yt, _ = naca_offset(camber, .42, thick, f)
    return x, le - f * chord, h + (yc + (yt if upper else -yt)) * chord


def surface_panel(name, surface, xs, start, end, exterior, mat):
    fs = [start + (end - start) * (1 - math.cos(math.pi * i / 20)) / 2
          for i in range(21)]
    loop = [(f, True) for f in fs] + [(f, False) for f in reversed(fs) if 0 < f < 1]
    return loft(name, [[surface_point(surface, x, f, upper) for f, upper in loop]
                       for x in xs], exterior, mat)


def build_surfaces(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        for name, plan, lo, hi, split, moving in (
                ("WingCenter", WING, 0, .59, 1, None),
                ("WingInboard", WING, .59, 4.45, .785, "Flap"),
                ("WingOutboard", WING, 4.45, 7.72, .794, "Aileron"),
                ("WingTip", WING, 7.72, WING.tip_x, 1, None),
                ("Tailplane", TAIL, 0, TAIL.tip_x, .60, "Elevator")):
            xs = [sign * x for x in span_stations(hi, 19, lo)]
            surface_panel(name + side, plan, xs, 0, split, exterior, mats["skin"])
            if moving:
                node = empty(moving + side, surface_point(plan, xs[0], split, False), exterior)
                part = surface_panel(moving + "Surface" + side, plan, xs, split + .0015, 1,
                                     exterior, mats["skin"])
                parent_at(part, node)

    def fin_rings(rows, moving):
        for h, s0, s1 in rows:
            hinge = 11.0 - .061 * max(0, h + .25)
            a, b = (max(hinge + .004, s0), s1) if moving else (s0, min(hinge, s1))
            a, b = (s0, s1) if h > 1.7 and not moving else (a, b)
            width = max(.006, min(.105, (b - a) * .11))
            yield [(width * math.sin(t), y(a + max(.001, b - a) * (1 - math.cos(t)) / 2),
                    h + BP.dz) for t in (math.tau * i / 28 for i in range(28))]

    loft("Fin", list(fin_rings(FIN_STATIONS, False)), exterior, mats["skin"])
    rudder = empty("Rudder", (0, y(10.98), .68), exterior)
    parent_at(loft("RudderSurface", list(fin_rings(FIN_STATIONS[:-2], True)),
                   exterior, mats["skin"]), rudder)


def build_engines(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        x = ENGINE_X * sign
        profile = [
            (.61, .395, .395, 0), (.76, .428, .447, -.035), (1.05, .456, .501, -.062),
            (1.48, .486, .54, -.085), (1.85, .497, .561, -.105),
            (2.14, .503, .588, -.132), (2.67, .54, .615, -.134),
            (3.0, .546, .61, -.124), (3.78, .519, .55, -.093),
            (4.46, .451, .432, -.025), (4.93, .401, .323, .036),
            (5.34, .324, .224, .123), (5.57, .197, .143, .176),
            (5.87, .04, .038, .217), (5.93, .007, .01, .22),
        ]
        loft("Nacelle" + side, [ellipse(x, s, ENGINE_Z + dz, rx, rz)
                                for s, rx, rz, dz in profile], exterior, mats["skin"])
        spinner = [(.205,.012),(.225,.085),(.3,.235),(.41,.327),(.55,.383),(.61,.398)]
        prop = empty("Propeller" + side, (x, y(PROP_S), ENGINE_Z), exterior)
        parent_at(loft("Spinner" + side, [ellipse(x, s, ENGINE_Z, r, r) for s, r in spinner],
                       exterior, mats["skin"]), prop)
        blades = []
        for j in range(3):
            a = math.pi / 2 + j * math.tau / 3
            u, v = math.cos(a), math.sin(a)
            blade = []
            tip = []
            rows = [(.24,.146,46),(.48,.211,38),(.80,.265,32),(1.2,.238,25),
                    (1.58,.193,21),(1.73,.160,19),(1.78,.141,18),(1.86,.091,17),(PROP_R,.018,16)]
            for idx, (r, chord, pitch) in enumerate(rows):
                ring = [(x + r * u - q * v, y(PROP_S) + math.tan(math.radians(pitch)) * q + t,
                         ENGINE_Z + r * v + q * u)
                        for k in range(12)
                        for q, t in [(chord * .5 * math.cos(k * math.tau / 12),
                                      .022 * math.sin(k * math.tau / 12))]]
                if idx <= 5:
                    blade.append(ring)
                if idx >= 5:
                    tip.append(ring)
            blades += [loft("PropellerBlades", blade, exterior, mats["blade"], cap_end=False),
                       loft("PropellerBladesTip", tip, exterior, mats["tip"], cap_start=False)]
        for blade in blades:
            parent_at(blade, prop)

        for flank in (-1, 1):
            for j in range(6):
                s = 1.06 + .134 * j
                p = (x + flank * (.449 + j * .007), y(s), ENGINE_Z + .119)
                q = (p[0] + .061 * flank, y(s + .144), p[2] - .015)
                cylinder_between("ExhaustStub", p, q, .039, exterior, mats["exhaust"], vertices=10)
                cylinder_between("ExhaustOpening", q, (q[0], q[1] - .005, q[2]),
                                 .025, exterior, mats["seam"], vertices=10)

        # The radiator opening is in the leading edge, not under the spinner.
        xs = [.71, .76, .85, 1.75, 1.85, 1.91]
        lip = [(.34, .208), (.35, .154), (.309, .088), (.14, .078), (.08, .117), (.06, .171)]
        rings = [[(sign * i, y(1.96) - chord, h if .76 <= i <= 1.85
                   else .177 + .78 * (h - .177)) for chord, h in lip] for i in xs]
        loft("RadiatorDuct" + side, rings, exterior, mats["skin"])
        mesh_object("RadiatorIntake" + side, [
            (sign * .73, y(1.951), .119), (sign * 1.90, y(1.951), .119),
            (sign * 1.90, y(1.953), .257), (sign * .73, y(1.953), .257),
        ], [(0, 1, 2, 3)], exterior, mats["seam"])
        for h in (.151,.190,.226):
            tube("RadiatorGrille", [(sign * .76, y(1.948), h), (sign * 1.87, y(1.948), h)],
                 .007, exterior, mats["metal"])


def build_gear(exterior, mats):
    for tag, x, s, top, contact, r, width in (
            ("MainL", -ENGINE_X, MAIN_S, -.35, MAIN_Z, .485, .325),
            ("MainR", ENGINE_X, MAIN_S, -.35, MAIN_Z, .485, .325),
            ("Tail", 0, TAIL_S, -.02, TAIL_Z, .215, .148)):
        axle = contact + r
        pivot = (x, y(s + (.13 if x else .04)), top)
        node = empty("Gear" + tag, pivot, exterior)
        for dx in ((-.202, .202) if x else (0,)):
            parent_at(cylinder_between("GearLeg", (x + dx, pivot[1], top),
                                       (x + dx, y(s), axle), .065 if x else .04,
                                       exterior, mats["metal"], vertices=16), node)
            if x:
                parent_at(cylinder_between("GearBrace", (x + dx, y(s + .62), top + .10),
                                           (x + dx, y(s + .10), axle + .54), .046,
                                           exterior, mats["metal"], vertices=12), node)
        for name, radius, w, mat in (
                ("Tyre", r, width, mats["blade"]),
                ("Hub", r * .48, width * 1.06, mats["metal"])):
            parent_at(cylinder("Gear" + name + tag, (x, y(s), axle), radius, w,
                               exterior, mat, axis=(1, 0, 0), vertices=40), node)


def consolidate(exterior, mats):
    dynamic = ("Canopy", "CockpitInterior", "Propeller", "Gear", "Flap", "Aileron", "Rudder", "Elevator")
    protected = {part for obj in collection_objects(exterior) if obj.type == "EMPTY"
                 and obj.name.startswith(dynamic) for part in descendants(obj)}
    for obj in collection_objects(exterior):
        if obj.type == "MESH":
            attr = obj.data.color_attributes.new(name="paint_side", type="FLOAT_COLOR", domain="CORNER")
            side = float(obj.name.startswith(("Fuselage", "Fin", "Rudder")))
            attr.data.foreach_set("color", [side, side, side, 1] * len(attr.data))
    for key in ("skin", "metal", "frame", "glass", "seam", "exhaust"):
        parts = [obj for obj in collection_objects(exterior) if obj.type == "MESH" and obj not in protected
                 and len(obj.material_slots) == 1 and obj.material_slots[0].material == mats[key]]
        if parts:
            join_meshes("Exterior" + key.title(), parts, exterior)


def print_bounds(exterior):
    bpy.context.view_layer.update()
    for obj in collection_objects(exterior):
        if obj.type != "MESH" or not obj.name.startswith((
                "Fuselage", "Wing", "Tailplane", "Fin", "Rudder", "Nacelle",
                "RadiatorDuct", "FlatWindscreen", "GearTyre")):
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
    paint = textures / "mosquito_paint_albedo.png"
    if not fast and not paint.exists():
        image = bpy.data.images.new(paint.name, 8, 8)
        image.pixels = [.18, .19, .13, 1] * 64
        image.filepath_raw = str(paint)
        image.file_format = "PNG"
        image.save()
    skin_mat = (material("airframe", (.23,.25,.18), .52, .11) if fast else
                image_material("airframe", str(paint), roughness=.52, metallic=.11))
    mats = {
        "skin": skin_mat,
        "metal": material("metal", (.22,.23,.22), .45, .52),
        "exhaust": material("exhaust", (.14,.075,.05), .64, .48),
        "frame": material("frame", (.076,.092,.063), .44, .12, double_sided=True),
        "blade": material("black", (.013,.014,.013), .64, .10),
        "tip": material("prop_tip", (.78,.55,.09), .56, .10),
        "glass": material("perspex", (.14,.23,.26), .14, .03, alpha=.42, double_sided=True),
        "seam": material("seam", (.023,.025,.023), .68, .10, double_sided=True),
    }
    build_body(exterior, mats)
    build_surfaces(exterior, mats)
    build_engines(exterior, mats)
    build_gear(exterior, mats)
    empty("DamageSmokeAnchor", (0, y(4.0), .47), exterior)
    empty("FuselageCenter", (0, 0, 0), exterior)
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
        ao = str(textures / "mosquito_camo_ao.png")
        bake_atlas_ao(painted, ao)
        attach_occlusion(skin_mat, ao)
    for obj in objects:
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("paint_side")):
            obj.data.color_attributes.remove(attr)
    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["model_variant"] = "de Havilland Mosquito FB Mk VI, Series 2"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "art/aircraft" / ID / f"{ID}.blend"))
    export_glb(str(model / f"{ID}_lod0.glb"), objects)


if __name__ == "__main__":
    main()
