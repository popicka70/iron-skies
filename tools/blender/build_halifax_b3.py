"""Loft an extended-tip Halifax B.III from Air Ministry AP 1480A."""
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
)
from aircraft_paint import atlas_unwrap, bake_atlas_ao, bake_paint, textured_objects, weather

ID = "halifax-b3"
SPAN, LENGTH = 31.75, 21.82
# Normal CoG is an estimate: about 24% MAC (planform MAC LE s ~= 7.26 m).
COG_S = 8.20
BP = Blueprint(ID, nose_y=COG_S, thrust_z=-0.27)
y = BP.y


def z(raw):
    return raw + BP.dz


def windows(*pairs):
    return [(y(a), y(b)) for a, b in pairs]


def anchors(points, convert=lambda value: value):
    return [(y(station), convert(value)) for station, value in points]


# The centreline width is obscured by the nacelles, wing and tailplane.
# In elevation the astrodome, dorsal turret and endplate fins are separate.
FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows((0, .8), (4.04, 11.68), (18.05, 20.76)),
    anchors([(0, .025), (.2, .265), (.45, .405), (.8, .51),
             (4.04, .81), (6.7, .82), (11.68, .81),
             (18.05, .70), (18.8, .65), (19.8, .58), (20.76, .50)]), radius=3)
FUSELAGE_TOP = BP.top_curve(
    windows((0, .8), (4.52, 5.29), (6.4, 7.25), (10.94, 12.24), (18.10, 20.80)),
    anchors([(0, -.945), (.15, -.60), (.4, -.39), (.8, -.20),
             (4.52, .66), (5.29, .665), (6.4, .67), (7.25, .67),
             (10.94, .665), (12.24, .655), (18.10, .61),
             (19.2, .57), (20.0, .47), (20.80, .36)], z), radius=2)
FUSELAGE_BOTTOM = BP.bottom_curve(
    windows((0, .8), (1.10, 2.24), (4.2, 12.25), (18.10, 20.80)),
    anchors([(0, -.985), (.15, -1.34), (.4, -1.61), (.8, -1.83),
             (1.10, -1.96), (1.55, -2.045), (2.24, -2.16),
             (4.2, -2.33), (4.6, -2.215), (6.5, -2.225), (8.0, -2.22),
             (9.5, -2.18), (11, -2.10), (12.25, -2.025),
             (18.10, -1.28), (19.2, -1.15), (20.0, -1.02), (20.80, -.87)], z), radius=2)

# Plan stations read at the drawn edges and interpolated across nacelle roots.
WING_STATIONS = [
    (.01, 6.70, 11.53), (3.80, 6.70, 11.53), (4.75, 6.79, 11.49),
    (6.6, 7.13, 11.32), (7.72, 7.33, 11.23), (9.2, 7.58, 11.18),
    (10.1, 7.74, 11.01), (12, 8.07, 10.83), (14, 8.40, 10.64),
    (14.9, 8.55, 10.51), (15.24, 8.65, 10.36), (15.49, 8.80, 10.18),
    (15.67, 8.99, 10.02), (15.79, 9.16, 9.80), (15.875, 9.48, 9.53),
]
TAIL_STATIONS = [
    (.01, 17.97, 20.62), (1.0, 18.11, 20.63), (2.5, 18.34, 20.64),
    (4.3, 18.62, 20.63), (4.57, 18.63, 20.57), (4.61, 18.78, 20.48),
]
WING = Planform([(x, y(a), y(b)) for x, a, b in WING_STATIONS], .01, SPAN / 2)
TAIL = Planform([(x, y(a), y(b)) for x, a, b in TAIL_STATIONS], .01, 4.61)
FIN_X = 4.51
# In the overlapping fuselage band, read the fin edges on the actual drawing.
FIN_STATIONS = [
    (-1.19, 18.71, 19.17), (-1.15, 18.56, 19.61), (-1.02, 18.47, 19.98),
    (-.82, 18.43, 20.26), (-.55, 18.42, 20.43), (-.05, 18.42, 20.46),
    (.55, 18.42, 20.46), (1.1, 18.43, 20.44), (1.75, 18.42, 20.42),
    (2.02, 18.43, 20.32), (2.21, 18.50, 20.14), (2.31, 18.62, 19.91),
    (2.36, 18.77, 19.37), (2.365, 18.95, 19.18),
]
ENGINE_X = (3.78, 7.72)
ENGINE_S = (4.39, 5.32)
ENGINE_Z = (-.41, -.23)
PROP_RADIUS = 1.98
MAIN_S, MAIN_Z = 7.40, -3.49
TAIL_S, TAIL_CONTACT_Z = 19.86, -1.78


def empty(name, position, collection):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.location = position
    return obj


def parent_at(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def skin(s):
    return FUSELAGE_HALF_WIDTH(y(s)), FUSELAGE_TOP(y(s)), FUSELAGE_BOTTOM(y(s))


def exponent(s):
    return 2.0 + 2.2 * min(1.0, max(0.0, (s - .55) / 2.1),
                          max(0.0, (21.45 - s) / 4))


def section(s, angle, offset=0):
    half, top, bottom = skin(s)
    c, t = math.cos(angle), math.sin(angle)
    p = 2 / exponent(s)
    return ((half + offset) * math.copysign(abs(c) ** p, c), y(s),
            (top + bottom) / 2 + ((top - bottom) / 2 + offset)
            * math.copysign(abs(t) ** p, t))


def patch(name, point, exterior, mats, pane="window"):
    n = 6
    verts = [point(i / n, j / n) for i in range(n + 1) for j in range(n + 1)]
    faces = [(a, a + 1, a + n + 2, a + n + 1)
             for i in range(n) for j in range(n) for a in [i * (n + 1) + j]]
    mesh_object(name, verts, faces, exterior, mats[pane])
    for edge in (verts[:n+1], verts[-n-1:], verts[::n+1], verts[n::n+1]):
        tube_from_points(name + "Frame", edge, .014, exterior, mats["frame"], resolution=0)


def build_body(exterior, mats):
    stations = sorted({.66 + i * (20.82 - .66) / 118 for i in range(119)}
                      | {3.07, 3.28, 3.46, 4.52})
    loft("Fuselage", [[section(s, i * math.tau / 48) for i in range(48)]
                      for s in stations], exterior, mats["skin"])
    # Clear Perspex cap follows the same loft as the fuselage, without a turret ring.
    for a in range(0, 360, 60):
        patch("PerspexNose", lambda u, v: section(
            .002 + .666 * u, math.radians(a + 60 * v), .015),
            exterior, mats, "glass")
    nose_tip = [section(.002, math.tau * i / 36, .015) for i in range(36)]
    mesh_object("PerspexNoseTip", nose_tip, [tuple(range(36))], exterior, mats["glass"])
    for a in (43, 67, 91, 115):
        patch("Windscreen", lambda u, v: section(
            3.11 + .45 * u + .10 * math.sin(math.pi * v), math.radians(a + 22 * v), .022),
            exterior, mats)
    for sign, side in ((-1, "L"), (1, "R")):
        for label, s0, s1, a0, a1 in (
                ("PilotSide", 3.58, 4.08, 24, 54), ("EngineerSide", 4.12, 4.47, 24, 53),
                ("Navigator", 2.47, 2.96, -37, -23), ("NoseQuarter", 2.05, 2.43, -35, -24),
                ("Waist1", 15.37, 15.58, -1, 9), ("Waist2", 16.33, 16.54, -1, 9)):
            patch(label + side, lambda u, v: section(
                s0 + (s1 - s0) * u, math.radians((a0 + (a1 - a0) * v) if sign > 0
                                                 else 180 - (a0 + (a1 - a0) * v)), .019),
                exterior, mats)
    for angle in (225, 270, 315):
        tube_from_points("BombBayDoorSeam", [section(s, math.radians(angle), .009)
                         for s in (4.7, 5.2, 6, 7, 8, 9, 10, 11.8)],
                         .012, exterior, mats["seam"], resolution=0)


def surface_point(surface, x, f, upper):
    le, te = surface.edges(x)
    chord = le - te
    if surface is WING:
        height = -.57 + max(0, abs(x) - 3.79) * .111
        thick = .211 - .142 * abs(x) / WING.tip_x
        camber = .017
    else:
        height, thick, camber = 1.04, .095, 0
    yc, yt, _ = naca_offset(camber, .4, thick, f)
    return x, le - f * chord, height + (yc + (yt if upper else -yt)) * chord


def surface_panel(name, surface, xs, start, end, exterior, mat):
    fs = [start + (end - start) * (1 - math.cos(math.pi * i / 18)) / 2
          for i in range(19)]
    loop = [(f, True) for f in fs] + [(f, False) for f in reversed(fs) if 0 < f < 1]
    return loft(name, [[surface_point(surface, x, f, top) for f, top in loop]
                       for x in xs], exterior, mat)


def build_surfaces(exterior, mats):
    mat = mats["skin"]
    rudder = empty("Rudder", (0, y(19.45), 1.04), exterior)
    for sign, side in ((-1, "L"), (1, "R")):
        for label, surface, lo, hi, split, moving in (
                ("WingCentre", WING, 0, .84, 1, None),
                ("WingInner", WING, .84, 9.62, .83, "Flap"),
                ("WingOuter", WING, 9.62, 14.92, .74, "Aileron"),
                ("WingTip", WING, 14.92, WING.tip_x, 1, None),
                ("Tailplane", TAIL, 0, TAIL.tip_x, .51, "Elevator")):
            xs = [sign * x for x in span_stations(hi, 23 if hi - lo > 4 else 13, lo)]
            surface_panel(label + side, surface, xs, 0, split, exterior, mat)
            if moving:
                node = empty(moving + side, surface_point(surface, xs[0], split, True), exterior)
                flap = surface_panel(moving + "Surface" + side, surface, xs, split + .002, 1,
                                     exterior, mat)
                parent_at(flap, node)

        def fin_ring(h, a, b, moving):
            hinge = 19.50 - .13 * max(0, 1.3 - abs(h - .85))
            c, d = (max(a, hinge + .006), b) if moving else (a, min(b, hinge))
            width = max(.008, min(.105, (b - a) * .065)) * (.56 if moving else 1)
            return [(sign * FIN_X + width * math.sin(t), y(c + (d - c) * (1 - math.cos(t)) / 2), z(h))
                    for t in (math.tau * i / 28 for i in range(28))]

        loft("Fin" + side, [fin_ring(*row, False) for row in FIN_STATIONS], exterior, mat)
        rows = [r for r in FIN_STATIONS if r[2] > 19.52]
        moving = loft("Rudder" + side, [fin_ring(*row, True) for row in rows], exterior, mat)
        parent_at(moving, rudder)


def ellipse(x, s, h, rx, rz, n=32):
    return [(x + rx * math.cos(a), y(s), h + rz * math.sin(a))
            for a in (math.tau * i / n for i in range(n))]


def build_engines(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        for i, (x, s, h) in enumerate(zip(ENGINE_X, ENGINE_S, ENGINE_Z)):
            x *= sign
            tag = f"{side}{i + 1}"
            trail = 11.56 if i == 0 else 10.19
            cowl = s + .51
            profile = [(cowl + .18, .56, .54, 0), (cowl, .65, .63, 0),
                       (cowl + .13, .72, .70, 0), (cowl + .45, .742, .732, 0),
                       (cowl + 1.09, .729, .728, 0), (cowl + 1.21, .654, .675, 0),
                       (cowl + 1.66, .64, .62, -.01),
                       (trail - 1.84, .57 if i == 0 else .44, .54, -.02),
                       (trail - .85, .39 if i == 0 else .30, .34, .02),
                       (trail - .15, .16, .15, .06), (trail, .02, .04, .08)]
            loft("Nacelle" + tag, [ellipse(x, a, h + dz, rx, rz) for a, rx, rz, dz in profile],
                 exterior, mats["skin"], cap_start=False)
            def at(a, xx=x, hh=h):
                return xx, y(a), hh
            cylinder("CowlInside" + tag, at(cowl + .24), .61, .060, exterior, mats["seam"],
                     axis=(0, 1, 0))
            for row, rotation in ((0, 0), (1, math.pi / 14)):
                for j in range(7):
                    a = rotation + math.tau * j / 7
                    u, v = math.cos(a), math.sin(a)
                    cylinder_between("HerculesCylinder", at(cowl + .20 + row * .08, x + .21 * u, h + .21 * v),
                                     at(cowl + .23 + row * .08, x + .56 * u, h + .56 * v),
                                     .078, exterior, mats["metal"], vertices=8)
            loft("PropellerHub" + tag, [ellipse(x, s + d, h, r, r, 20)
                 for d, r in [(-.12, .044), (-.07, .115), (.10, .135), (.50, .115), (.67, .20)]],
                 exterior, mats["metal"])
            loft("OilCooler" + tag, [ellipse(x, cowl + d, h - dz, w, r, 20)
                 for d, dz, w, r in [(.29,.64,.22,.14),(.48,.76,.35,.23),(1,.71,.29,.19),
                                     (1.48,.57,.10,.10),(1.72,.52,.025,.02)]],
                 exterior, mats["skin"])
            tube_from_points("ExhaustCollector" + tag,
                             [at(cowl + d, x + sign * w, h + v) for d,w,v in
                              ((.73,.63,-.26),(1.05,.72,-.29),(1.44,.69,-.32),(1.70,.57,-.27))],
                             .061, exterior, mats["exhaust"], resolution=1)
            prop = empty("Propeller" + tag, at(s), exterior)
            blades = []
            for j in range(3):
                a = math.pi / 2 + j * math.tau / 3
                u, v = math.cos(a), math.sin(a)
                rings = []
                for r, chord, pitch in [(.13,.135,48),(.47,.25,40),(.93,.275,32),
                                        (1.52,.23,24),(1.82,.16,19),(PROP_RADIUS,.035,16)]:
                    rings.append([(x + r * u - q * v, y(s) + q * math.tan(math.radians(pitch)) + t,
                                   h + r * v + q * u)
                                  for b in (k * math.tau / 12 for k in range(12))
                                  for q, t in [(chord * .5 * math.cos(b), .025 * math.sin(b))]])
                blades.append(loft("PropellerBlades" + tag, rings, exterior, mats["blade"]))
            parent_at(join_meshes("PropellerBlades" + tag, blades, exterior), prop)


def build_gear(exterior, mats):
    for tag, x, s, top, contact, r, width in (
            ("MainL", -ENGINE_X[0], MAIN_S, -.73, MAIN_Z, .73, .37),
            ("MainR", ENGINE_X[0], MAIN_S, -.73, MAIN_Z, .73, .37),
            ("Tail", 0, TAIL_S, -.35, TAIL_CONTACT_Z, .26, .19)):
        axle = contact + r
        node = empty("Gear" + tag, (x, y(s), top), exterior)
        metal = []
        for delta in ((-.27, .27) if x else (0,)):
            metal.append(cylinder_between("GearStrut" + tag, (x + delta, y(s - .28), top),
                                          (x + delta * .74, y(s), axle), .079 if x else .05,
                                          exterior, mats["metal"], vertices=16))
        metal.append(cylinder("GearHub" + tag, (x, y(s), axle), r * .52, width * 1.08,
                              exterior, mats["metal"], axis=(1, 0, 0), vertices=32))
        parent_at(join_meshes("GearMetal" + tag, metal, exterior), node)
        wheel = cylinder("GearTyre" + tag, (x, y(s), axle), r, width,
                         exterior, mats["blade"], axis=(1, 0, 0), vertices=32)
        parent_at(wheel, node)


def dome(name, s, base, size, exterior, mats):
    rx, ry, height = size
    rings = [[(rx * w * math.cos(a), y(s) + ry * w * math.sin(a), base + h * height)
              for a in (i * math.tau / 40 for i in range(40))]
             for h, w in [(0,1),(.26,1),(.59,.98),(.82,.89),(.96,.72),(1,.42)]]
    loft(name, rings, exterior, mats["glass"])
    tube_from_points(name + "Sill", rings[0] + rings[0][:1], .026, exterior, mats["frame"], resolution=0)
    for i in range(0, 40, 5):
        tube_from_points(name + "Bow", [ring[i] for ring in rings], .016, exterior,
                         mats["frame"], resolution=0)


def build_turrets(exterior, mats):
    dome("Astrodome", 4.86, z(.63), (.24, .38, .25), exterior, mats)
    dome("DorsalTurret", 11.57, z(.62), (.57, .58, .54), exterior, mats)
    rings = [ellipse(0, s, z(mid), rx, rz, 40) for s, mid, rx, rz in
             [(20.67,-.225,.49,.64),(20.95,-.095,.478,.75),(21.22,-.035,.436,.805),
              (21.49,-.025,.381,.777),(21.69,-.02,.29,.651),(21.79,.035,.15,.46),
              (LENGTH,.11,.016,.095)]]
    loft("TailTurret", rings, exterior, mats["glass"])
    for i in range(0, 40, 5):
        tube_from_points("TailTurretFrame", [ring[i] for ring in rings], .017, exterior,
                         mats["frame"], resolution=0)
    for name, s0, s1, h, spread in (
            ("Dorsal", 11.31, 10.69, .81, .39), ("Tail", 21.29, LENGTH, -.22, .37)):
        for x in (-spread, -spread * .81, spread * .81, spread):
            cylinder_between(name + "Barrel", (x, y(s0), z(h)), (x, y(s1), z(h - .10)), .018,
                             exterior, mats["metal"], vertices=10)


def consolidate(exterior, mats):
    objects = collection_objects(exterior)
    protected = {part for obj in objects if obj.name.startswith(
        ("Propeller", "Gear", "Flap", "Aileron", "Rudder", "Elevator"))
                 and not obj.name.startswith("PropellerHub")
                 for part in descendants(obj)}
    for obj in objects:
        if obj.type != "MESH":
            continue
        attr = obj.data.color_attributes.new(name="paint_side", type="FLOAT_COLOR", domain="CORNER")
        side = float(obj.name == "Fuselage" or obj.name.startswith(("Fin", "Rudder")))
        attr.data.foreach_set("color", [side, side, side, 1] * len(attr.data))
        attr = obj.data.color_attributes.new(name="paint_fin", type="FLOAT_COLOR", domain="CORNER")
        fin = float(obj.name.startswith(("Fin", "Rudder")))
        attr.data.foreach_set("color", [fin, fin, fin, 1] * len(attr.data))
    for key in ("skin", "metal", "frame", "glass", "window", "blade", "seam", "exhaust"):
        parts = [obj for obj in collection_objects(exterior) if obj.type == "MESH" and obj not in protected
                 and len(obj.material_slots) == 1 and obj.material_slots[0].material == mats[key]]
        if parts:
            join_meshes("Exterior" + key.title(), parts, exterior)


def print_bounds(exterior):
    bpy.context.view_layer.update()
    for obj in collection_objects(exterior):
        if obj.type != "MESH" or not obj.name.startswith((
                "Fuselage", "Wing", "Tailplane", "Fin", "Rudder", "Nacelle", "OilCooler",
                "PerspexNose", "DorsalTurret", "TailTurret", "GearTyre")) or any(
                suffix in obj.name for suffix in ("Frame", "Bow", "Sill")):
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
    paint = textures / "halifax_paint_albedo.png"
    if not fast and not paint.exists():
        image = bpy.data.images.new(paint.name, 8, 8)
        image.pixels = [.18, .19, .13, 1] * 64
        image.filepath_raw = str(paint)
        image.file_format = "PNG"
        image.save()
    skin_mat = (material("airframe", (.23,.25,.18), .52, .18) if fast else
                image_material("airframe", str(paint), roughness=.52, metallic=.18))
    mats = {
        "skin": skin_mat,
        "metal": material("metal", (.17,.16,.13), .38, .55),
        "exhaust": material("exhaust", (.14,.075,.05), .64, .42),
        "frame": material("frame", (.065,.077,.055), .55, .33),
        "blade": material("blade_tyre", (.017,.017,.016), .72, .10),
        "window": material("window", (.029,.047,.052), .25, .18, double_sided=True),
        "glass": material("perspex", (.12,.19,.21), .18, .10, alpha=.72, double_sided=True),
        "seam": material("seam", (.034,.031,.026), .65, .10),
    }
    build_body(exterior, mats)
    build_surfaces(exterior, mats)
    build_engines(exterior, mats)
    build_gear(exterior, mats)
    build_turrets(exterior, mats)
    empty("DamageSmokeAnchor", (0, y(9), 1.15), exterior)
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
        ao = str(textures / "halifax_camo_ao.png")
        bake_atlas_ao(painted, ao)
        attach_occlusion(skin_mat, ao)
    for obj in objects:
        if obj.type == "MESH":
            for name in ("paint_side", "paint_fin"):
                attr = obj.data.color_attributes.get(name)
                if attr:
                    obj.data.color_attributes.remove(attr)
    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["model_variant"] = "Halifax B.III, extended tips, D-type fins"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(root / "art/aircraft" / ID / f"{ID}.blend"))
    export_glb(str(model / f"{ID}_lod0.glb"), objects)


if __name__ == "__main__":
    main()
