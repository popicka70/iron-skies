"""La-7: wheel wells, main legs and doors, on the frozen scene ``la7_base.blend`` of ``build_la7.py``.

The first builder cut the wells by whole triangles, 0.3 m outboard of the place where the wheel folds to, and
gave the main legs a side brace but no leg. Here the lower wing skin is closed again and cut cleanly, and the
doors come from ``gear_doors.py``.

    blender -b --python tools/blender/refine_la7.py -- [--fast] [--shots "name:yaw,pitch,dist,x,y,z;..."]

Frame: Blender, +X starboard, +Y nose, +Z up, metres. 100% original builder (Protected ADR-0015).
"""

from __future__ import annotations

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gear_doors import (  # noqa: E402
    Fold, append, circle, fit_error, main_doors, near, open_ends, panel, rows_over, skin_over, skin_tree, thin_plate, well_liner,
    well_rows)
from refine_yak1 import drop_islands, empty_at, merge_into  # noqa: E402
from refine_yak3 import convex_cut, place, prism, replace_mesh  # noqa: E402
from vvs_refine import (  # noqa: E402
    add_tube, finish, islands, make_material, new_object, obj, open_base, parse_args, world_bmesh)

# The same numbers are in FleetExteriorKinematicsModel.ResolveGearKinematics("la7").
FOLD = Fold(pivot=(1.530, .500, -.420), deg=83.4, yaw_aft=6.0, out=.040, up=.040, inner_deg=80.0)
BRACE_PIVOT = Vector((1.060, .500, -.440))
AXLE = Vector((1.402, .616, -1.515))
DOOR_SPLIT = .360
WELL = circle(.500, .500, .300)
TROUGH = [(.72, .405), (1.585, .420), (1.585, .640), (.72, .600)]
TAIL_HOLE = [(-.068, -4.830), (.068, -4.830), (.068, -4.430), (-.068, -4.430)]


def mirrored(points, s: int):
    return points if s > 0 else [(-x, y) for x, y in reversed(points)]


def close_old_wells() -> None:
    """New lower skin between |x| 0.24 and 1.66, through the skin around it."""
    from mathutils.geometry import delaunay_2d_cdt
    hardware = obj("ExteriorHardware")
    lost = [i for i, m in enumerate(hardware.data.materials) if m is None]  # the old liners lost their material
    hardware.data.materials[lost[0]] = make_material("wheel_well", (.14, .165, .175), metallic=.16, roughness=.68)
    with world_bmesh(hardware) as bm:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index == lost[0]], context="FACES")
    with world_bmesh(obj("ExteriorStatic")) as bm:
        tag = bm.verts.layers.float["part_tag"]
        bmesh.ops.remove_doubles(bm, verts=[v for v in bm.verts if .1 < abs(v.co.x) < 1.9 and 0 < v.co.y < 1.0 and v.co.z < -.15], dist=2e-4)
        parts = islands(bm)
        wing = {f for part in parts if len(part) > 500 for f in part}
        crumbs = [f for part in parts if len(part) < 5 for f in part]
        for s in (-1, 1):
            def in_box(f, pad: float = 0.0) -> bool:
                c = f.calc_center_median()
                return .24 - pad < s * c.x < 1.66 + pad and .14 - pad < c.y < .95 + pad and c.z < -.2
            old = {f for f in wing if f.normal.z < -.25 and in_box(f)}
            edge = [e for e in bm.edges if len({f in old for f in e.link_faces}) == 2]  # one closed ring
            rim = [edge[0].verts[0], edge[0].verts[1]]
            left = set(edge[1:])
            while left:
                e = next(e for e in rim[-1].link_edges if e in left)
                left.discard(e)
                rim.append(e.other_vert(rim[-1]))
            if rim.pop() is not rim[0]:
                raise RuntimeError("the edge of the old well is not one ring")
            bmesh.ops.delete(bm, geom=list(old), context="FACES")
            wing = {f for f in wing if f.is_valid}
            around = [v.co[:] for v in {v for f in wing if f.normal.z < -.8 and in_box(f, .25) for v in f.verts} - set(rim)]
            z_at = thin_plate([*(v.co[:] for v in rim), *around[:: max(1, len(around) // 400)]], 1e-5)
            n = len(rim)
            grid = [Vector((s * (.24 + .07 * i), .14 + .07 * j)) for i in range(21) for j in range(12)]
            rim2 = [v.co.xy for v in rim]
            grid = [p for p in grid if min((p - q).length for q in rim2) > .03]
            cv, _, cf, orig, _, _ = delaunay_2d_cdt([*rim2, *grid], [(i, (i + 1) % n) for i in range(n)], [], 1, 1e-6)
            verts = []
            for c, o in zip(cv, orig):
                src = next((i for i in o if i < n), None)
                verts.append(rim[src] if src is not None else bm.verts.new((c.x, c.y, z_at(c.x, c.y))))
                verts[-1][tag] = 1.0
            made = 0
            for f in cf:
                t = [verts[i] for i in f]
                if len(set(t)) == 3 and bm.faces.get(t) is None:
                    face = bm.faces.new(t)
                    face.smooth = True
                    face.normal_update()
                    if face.normal.z > 0:
                        face.normal_flip()
                    made += 1
            print(f"[la7] {s:+d}: {len(old)} old faces, rim {n}, {made} new faces")
        bmesh.ops.delete(bm, geom=[f for f in crumbs if f.is_valid], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")


def cut_skin(name: str, polygons, pick) -> None:
    with world_bmesh(obj(name)) as bm:
        for poly in polygons:
            bmesh.ops.delete(bm, geom=convex_cut(bm, [f for f in bm.faces if pick(f)], prism(poly)), context="FACES")


def folding_gear() -> None:
    names = ("ExteriorStatic", "FuselageFront", "FuselageCenter")
    closed = {s: skin_over(skin_tree([obj("ExteriorStatic")]), (*sorted((s * .16, s * 1.85)), .12, .80), lambda x, y: False, (-.70, -.38), .03)
              for s in (-1, 1)}
    upper = skin_tree([obj("ExteriorStatic")])
    low = lambda s, z: lambda f: f.normal.z < -.05 and f.calc_center_median().z < z and .05 < s * f.calc_center_median().x < 1.8 \
        and 0 < f.calc_center_median().y < 1.0
    for s in (-1, 1):
        cut_skin("ExteriorStatic", [mirrored(WELL, s), mirrored(TROUGH, s)], low(s, -.30))
        cut_skin("FuselageFront", [mirrored(WELL, s)], low(s, -.36))  # not the side above the wing nose
    skin = skin_tree([obj(n) for n in names])
    for side, s in (("L", -1), ("R", 1)):
        flip = lambda v: Vector((s * v[0], v[1], v[2]))
        z_at = closed[s]
        rows = well_rows(skin, z_at, s, (.16, 1.62), .77, (.1, .9), lambda x: .50 if x < .8 else .52)
        door, inner, hinge = main_doors(s, FOLD, rows, z_at, DOOR_SPLIT)
        print(f"[la7] {side}: door {rows[0][0]:.3f}..{rows[-1][0]:.3f}, step to the skin {fit_error(skin, rows, z_at, 0) * 1e3:.1f} mm")

        def roof(x: float, y: float) -> float:
            top = upper.ray_cast(Vector((x, y, 0.0)), Vector((0, 0, -1)))[0]
            z = min((top.z if top else -.25) - .025, z_at(x, y) + .27)
            return min(z, -.372) if abs(x) < .60 else z  # the exhaust stubs end above it
        merge_into("ExteriorHardware", [new_object(f"WheelBay{side}", well_liner(rows, z_at, roof), "wheel_well", smooth_deg=30)])

        for node in (f"GearAssembly{side}", f"GearMain{side}", f"GearOleo{side}"):
            keep = [(c, c.matrix_world.copy()) for c in obj(node).children]
            place(node, flip(FOLD.pivot))
            for c, m in keep:
                c.matrix_world = m
            bpy.context.view_layer.update()
        main_leg(side, flip)
        replace_mesh(f"GearDoors{side}", door, "airframe", 6)
        new_object(f"GearInnerDoorMesh{side}", inner, "airframe", empty_at(f"GearInnerDoor{side}", hinge, f"GearAssembly{side}"), tag=6)


def main_leg(side: str, flip) -> None:
    """Oleo leg with half axle and scissor link; the side brace is a node of its own, so it can fold."""
    top, foot = Vector(FOLD.pivot), Vector((FOLD.pivot[0], AXLE.y, AXLE.z))
    at = lambda t: top.lerp(foot, t)
    bm = bmesh.new()
    tube = lambda points, radius, n=12: add_tube(bm, [flip(p) for p in points], radius, n)
    tube([at(-.02), at(.64)], .045, 16)
    tube([at(.60), at(.66)], .053, 16)
    tube([at(.64), at(.97)], .034, 14)
    tube([at(.90), at(1.02)], .043, 14)
    tube([top + Vector((0, -.085, 0)), top + Vector((0, .085, 0))], .036)
    tube([foot + Vector((.02, 0, 0)), Vector((AXLE.x - .055, AXLE.y, AXLE.z))], .028)
    back = Vector((0, -.095, 0))
    for dx in (-.022, .022):
        link = [at(.62) + Vector((dx, -.04, 0)), at(.78) + back + Vector((dx * .4, 0, 0)), at(.93) + Vector((dx, -.035, 0))]
        tube(link, .010, 8)
    replace_mesh(f"StrutMesh{side}", bm, "metal_strut")
    bm = bmesh.new()
    knee = at(.22)
    add_tube(bm, [flip(BRACE_PIVOT), flip(knee + Vector((-.03, 0, 0)))], .020, 10)
    add_tube(bm, [flip(BRACE_PIVOT + Vector((0, -.05, 0))), flip(BRACE_PIVOT + Vector((0, .05, 0)))], .024, 10)
    new_object(f"GearBraceMesh{side}", bm, "metal_strut", empty_at(f"GearBrace{side}", flip(BRACE_PIVOT), f"GearAssembly{side}"))


def tail_doors() -> None:
    """A real bay behind two doors; before, four loose plates hung under a closed belly, also in flight."""
    drop_islands("ExteriorStatic", lambda lo, hi, m, n: n == 12 and lo.y > -4.80 and hi.y < -4.38 and max(abs(lo.x), abs(hi.x)) < .13)
    rear = obj("FuselageRear")
    z_at = skin_over(skin_tree([rear]), (-.11, .11, -4.95, -4.30), lambda x, y: False, (-.35, .06), .010, .25)
    cut_skin("FuselageRear", [TAIL_HOLE], lambda f: f.normal.z < -.25 and f.calc_center_median().z < 0 and -5.0 < f.calc_center_median().y < -4.2)
    skin = skin_tree([rear])
    a, b = open_ends(skin, z_at, -4.84, -4.42, lambda _: 0.0, 1)
    rows = rows_over(skin, z_at, [a + (b - a) * i / 6 for i in range(7)], (-.2, .2), lambda _: 0.0, 1, depth=.02)
    turned = [(y, lo, hi) for y, lo, hi in rows]
    bay = well_liner([(y, lo, hi) for y, lo, hi in turned], lambda y, x: z_at(x, y), lambda y, x: z_at(x, y) + .16)
    for v in bay.verts:  # the liner is built along x: turn it onto the fuselage axis
        v.co.x, v.co.y = v.co.y, v.co.x
    bmesh.ops.reverse_faces(bay, faces=bay.faces)
    merge_into("ExteriorHardware", [new_object("TailBay", bay, "wheel_well", smooth_deg=20)])
    shut, open_ = bmesh.new(), bmesh.new()
    for s in (-1, 1):
        half = panel([(y, lo, 0.0) if s < 0 else (y, 0.0, hi) for y, lo, hi in rows], z_at, 1, 2)
        append(shut, half)
        edge = max((v.co for v in half.verts), key=lambda c: s * c.x).copy()
        append(open_, half, Matrix.Translation(edge) @ Matrix.Rotation(math.radians(-s * 95), 4, "Y") @ Matrix.Translation(-edge))
        half.free()
    new_object("TailWheelDoors", open_, "airframe", obj("GearTail"), tag=6)
    stowed = empty_at("GearStowedTail", obj("GearTail").matrix_world.translation.copy(), None)
    new_object("TailWheelDoorsClosed", shut, "airframe", stowed, tag=6)


def main() -> None:
    args = parse_args()
    open_base("la7")
    close_old_wells()
    folding_gear()
    tail_doors()
    me = obj("ExteriorStatic").data
    if "custom_normal" in me.attributes:
        me.attributes.remove(me.attributes["custom_normal"])
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.set_sharp_from_angle(angle=math.radians(35))
    finish("la7", args)


if __name__ == "__main__":
    main()
