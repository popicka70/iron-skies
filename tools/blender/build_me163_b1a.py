"""Build the Messerschmitt Me 163 B-1a Komet exterior from CC BY 4.0 me163b.dae.

Adapts `art/reference-models/me163-b1a-vonberlichingen/source/me163b.dae` into
the Iron Skies frame (+Y nose, +X starboard, +Z up, 9.33 m span, 6.03 m length),
subdivides cleanly for a silky organic egg-shaped fuselage & swept wings, adds
a procedural jettisonable 2-wheel takeoff dolly, rubber tailwheel, and clear
single-walled bubble canopy dome, bakes UV buffers + AO, synthesizes original
JG 400 RLM 81/82/76 "White 14" PBR maps, and exports `me163-b1a_lod0.glb`.
"""

from __future__ import annotations

import math
import os
import subprocess
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wave3_builder_lib import (  # noqa: E402
    add_fallback_floor,
    add_needle_stubs,
    apply_material,
    bake_buffers_and_ao,
    create_common_materials,
    empty_node,
    export_aircraft_glb,
    join_objects,
    pack_shared_uv_atlas,
    repivot_and_parent,
    set_smooth_shading,
    set_tag_attribute,
    slice_by_predicate,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC_DAE = os.path.join(ROOT, "art/reference-models/me163-b1a-vonberlichingen/source/me163b.dae")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/me163-b1a/model/me163-b1a_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/me163-b1a/me163-b1a.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/me163-b1a/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-me163-b1a/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_me163_b1a_skin.py")


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


def make_wheel(name: str, center: Vector, radius: float, width: float, col: bpy.types.Collection) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=28, radius1=radius, radius2=radius, depth=width)
    bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "Y"), verts=bm.verts)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(center), verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    set_smooth_shading(o)
    return o


def make_strut(name: str, p0: Vector, p1: Vector, radius: float, col: bpy.types.Collection) -> bpy.types.Object:
    dv = p1 - p0
    length = dv.length
    mid = (p0 + p1) * 0.5
    rot = dv.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=radius, radius2=radius, depth=length)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ rot, verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    set_smooth_shading(o)
    return o


def make_bubble_canopy(col: bpy.types.Collection) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Single-walled teardrop bubble canopy sitting cleanly atop the Komet cockpit ridge."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=16, radius=1.0)
    # Keep upper dome only (z >= 0) so the dome forms a smooth bubble seated on the ridge
    drop = [v for v in bm.verts if v.co.z < -0.02]
    bmesh.ops.delete(bm, geom=drop, context="VERTS")
    for v in bm.verts:
        # Ellipsoid centered at (0, 0.88, 0.62), half-w=0.36, half-len=0.60, height=0.42
        v.co.x *= 0.36
        v.co.y = 0.88 + v.co.y * 0.62
        v.co.z = 0.60 + max(v.co.z, 0.0) * 0.44
    me = bpy.data.meshes.new("BubbleAll")
    bm.to_mesh(me)
    bm.free()
    bub = bpy.data.objects.new("BubbleAll", me)
    col.objects.link(bub)
    set_smooth_shading(bub)
    canopy = slice_by_predicate(bub, "Canopy", lambda c: c.y >= 0.88, col, keep_normals_from=bub)
    hood = slice_by_predicate(bub, "CanopyHoodGlass", lambda c: c.y < 0.88, col, keep_normals_from=bub)
    bpy.data.objects.remove(bub, do_unlink=True)
    return canopy, hood


def ensure_box_uv(obj: bpy.types.Object) -> None:
    mesh = obj.data
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x, co.y)
            elif ax >= ay:
                loop[uv_layer].uv = (co.y, co.z)
            else:
                loop[uv_layer].uv = (co.x, co.z)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.collada_import(filepath=SRC_DAE)

    sc = 9.33 / 7.892
    xf = Matrix.Translation((0.0, 0.0, -0.75)) @ Matrix.Scale(sc, 4) @ Matrix.Rotation(math.pi, 4, "Z")

    raw_objs = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    for o in raw_objs:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(xf @ mw)
        o.data.update()
        o.data.materials.clear()
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.mesh.separate(type="LOOSE")

    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    bpy.context.scene.collection.children.link(col_ext)
    bpy.context.scene.collection.children.link(col_cock)

    parts = sorted([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: -len(o.data.polygons))
    fuse_raw, wings_raw, prop_raw, hw_raw = [], [], [], []
    for o in parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        if mx.x - mn.x > 3.0:
            wings_raw.append(o)
        elif c.y > 2.85 and abs(c.x) < 0.35:
            prop_raw.append(o)
        elif len(o.data.polygons) >= 120 and abs(c.x) < 0.70:
            fuse_raw.append(o)
        else:
            hw_raw.append(o)

    # Smooth Catmull-Clark subdivision on fuselage & wings for photoreal curved egg silhouette
    def smooth_subsurf(objs: list[bpy.types.Object], levels: int = 2) -> None:
        for o in objs:
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            mod = o.modifiers.new("Sub", "SUBSURF")
            mod.levels = levels
            mod.render_levels = levels
            bpy.ops.object.modifier_apply(modifier=mod.name)
            set_smooth_shading(o)

    smooth_subsurf(fuse_raw, levels=2)
    smooth_subsurf(wings_raw, levels=2)

    fuse_all = join_objects(fuse_raw, "FuseAll", col_ext)
    rudder = slice_by_predicate(fuse_all, "Rudder", lambda c: c.y < -2.35 and c.z > 0.30, col_ext, keep_normals_from=fuse_all)
    fin_obj = slice_by_predicate(fuse_all, "Fin", lambda c: -2.35 <= c.y < -1.10 and c.z > 0.62, col_ext, keep_normals_from=fuse_all)
    fuse_body = slice_by_predicate(fuse_all, "FuseBody", lambda c: not (c.y < -1.10 and c.z > 0.62) and not (c.y < -2.35 and c.z > 0.30), col_ext, keep_normals_from=fuse_all)
    bpy.data.objects.remove(fuse_all, do_unlink=True)

    f_front = slice_by_predicate(fuse_body, "FuselageFront", lambda c: c.y >= 1.20, col_ext, keep_normals_from=fuse_body)
    f_center = slice_by_predicate(fuse_body, "FuselageCenter", lambda c: -0.90 <= c.y < 1.20, col_ext, keep_normals_from=fuse_body)
    f_rear = slice_by_predicate(fuse_body, "FuselageRear", lambda c: c.y < -0.90, col_ext, keep_normals_from=fuse_body)
    bpy.data.objects.remove(fuse_body, do_unlink=True)

    # Swept wing trailing edge slices (outboard elevons, mid pitch tabs, inner flaps)
    wing_all = join_objects(wings_raw, "WingAll", col_ext)

    def te_y(x_abs: float) -> float:
        # Linear fit from wing root (0.6, -1.10) to tip (4.66, -1.55)
        return -1.05 - 0.12 * max(x_abs - 0.6, 0.0)

    def is_ail(c: Vector) -> bool:
        return 2.65 < abs(c.x) < 4.35 and c.y < te_y(abs(c.x)) + 0.55

    def is_elev(c: Vector) -> bool:
        return 1.55 < abs(c.x) <= 2.65 and c.y < te_y(abs(c.x)) + 0.55

    def is_flp(c: Vector) -> bool:
        return 0.65 < abs(c.x) <= 1.55 and c.y < te_y(abs(c.x)) + 0.55

    ail_l = slice_by_predicate(wing_all, "AileronL", lambda c: c.x < 0 and is_ail(c), col_ext, keep_normals_from=wing_all)
    ail_r = slice_by_predicate(wing_all, "AileronR", lambda c: c.x > 0 and is_ail(c), col_ext, keep_normals_from=wing_all)
    elev_l = slice_by_predicate(wing_all, "ElevatorL", lambda c: c.x < 0 and is_elev(c), col_ext, keep_normals_from=wing_all)
    elev_r = slice_by_predicate(wing_all, "ElevatorR", lambda c: c.x > 0 and is_elev(c), col_ext, keep_normals_from=wing_all)
    flp_l = slice_by_predicate(wing_all, "FlapL", lambda c: c.x < 0 and is_flp(c), col_ext, keep_normals_from=wing_all)
    flp_r = slice_by_predicate(wing_all, "FlapR", lambda c: c.x > 0 and is_flp(c), col_ext, keep_normals_from=wing_all)
    ext_static = slice_by_predicate(wing_all, "ExteriorStatic", lambda c: not (is_ail(c) or is_elev(c) or is_flp(c)), col_ext, keep_normals_from=wing_all)
    bpy.data.objects.remove(wing_all, do_unlink=True)

    # Clear single-walled bubble canopy dome + jettisonable 2-wheel takeoff dolly + rubber tailwheel
    canopy_glass, canopy_hood = make_bubble_canopy(col_ext)
    tyre_l_mesh = make_wheel("TyreMeshL", Vector((-0.78, 0.45, -0.94)), 0.28, 0.16, col_ext)
    tyre_r_mesh = make_wheel("TyreMeshR", Vector((0.78, 0.45, -0.94)), 0.28, 0.16, col_ext)
    strut_l_mesh = join_objects([
        make_strut("DollyAxleL", Vector((0.0, 0.45, -0.94)), Vector((-0.78, 0.45, -0.94)), 0.04, col_ext),
        make_strut("DollyLegL", Vector((-0.20, 0.45, -0.58)), Vector((-0.62, 0.45, -0.94)), 0.035, col_ext),
    ], "StrutMeshL", col_ext)
    strut_r_mesh = join_objects([
        make_strut("DollyAxleR", Vector((0.0, 0.45, -0.94)), Vector((0.78, 0.45, -0.94)), 0.04, col_ext),
        make_strut("DollyLegR", Vector((0.20, 0.45, -0.58)), Vector((0.62, 0.45, -0.94)), 0.035, col_ext),
    ], "StrutMeshR", col_ext)
    tw_mesh = make_wheel("TailWheelMesh", Vector((0.0, -2.50, -0.76)), 0.14, 0.10, col_ext)
    tw_strut = make_strut("StrutMeshTail", Vector((0.0, -2.42, -0.35)), Vector((0.0, -2.50, -0.76)), 0.028, col_ext)

    hw_mesh = join_objects(hw_raw, "ExteriorHardware", col_ext) if hw_raw else None
    prop_mesh = join_objects(prop_raw, "PropBlades", col_ext) if prop_raw else None

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ext_static, 1), (ail_l, 1), (ail_r, 1), (elev_l, 2), (elev_r, 2),
        (flp_l, 1), (flp_r, 1), (fin_obj, 7), (rudder, 2),
    ):
        set_tag_attribute(o, t)

    painted = [o for o in (f_front, f_center, f_rear, ext_static, fin_obj, ail_l, ail_r, elev_l, elev_r, flp_l, flp_r, rudder) if len(o.data.vertices) > 0]
    pack_shared_uv_atlas(painted, margin=0.0025)
    bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "me163_b1a", size=2048, ao_size=1024, ao_samples=24)
    subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
    mats = create_common_materials(TEX_DIR, "me163_b1a", load_airframe=True)

    for o in (canopy_glass, canopy_hood, tyre_l_mesh, tyre_r_mesh, strut_l_mesh, strut_r_mesh, tw_mesh, tw_strut):
        ensure_box_uv(o)
    for o in painted:
        apply_material(o, mats["airframe"])
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood, mats["glass"])
    if hw_mesh:
        apply_material(hw_mesh, mats["hot_steel"])
    if prop_mesh:
        apply_material(prop_mesh, mats["prop_blade"])
    for o in (tyre_l_mesh, tyre_r_mesh, tw_mesh):
        apply_material(o, mats["tyre"])
    for o in (strut_l_mesh, strut_r_mesh, tw_strut):
        apply_material(o, mats["metal_strut"])

    # Nose wind-generator anchor (`Propeller`)
    prop_piv = obj_center(prop_mesh) if prop_mesh else Vector((0.0, 2.98, 0.08))
    p_emp = empty_node("Propeller", prop_piv, col_ext)
    if prop_mesh:
        prop_mesh.name = "PropellerBlades"
        repivot_and_parent(prop_mesh, prop_piv, p_emp)

    # Control surfaces pivoted along leading edge
    for o in (ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder):
        if len(o.data.vertices) == 0:
            continue
        mn, mx = obj_bbox(o)
        piv = Vector(((mn.x + mx.x) * 0.5, mx.y, (mn.z + mx.z) * 0.5))
        bpy.context.view_layer.update()
        o.data.transform(o.matrix_world)
        o.data.transform(Matrix.Translation(-piv))
        o.data.update()
        o.parent = None
        o.matrix_world = Matrix.Translation(piv)

    hood_piv = obj_center(canopy_hood)
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=ch)
    repivot_and_parent(canopy_hood, hood_piv, ch)
    empty_node("WindscreenFrame", (0.0, 1.15, 0.85), col_ext)

    for side, tyre, strut, sx in (("L", tyre_l_mesh, strut_l_mesh, -0.78), ("R", tyre_r_mesh, strut_r_mesh, 0.78)):
        wh_piv = Vector((sx, 0.45, -0.94))
        top_piv = Vector((sx * 0.25, 0.45, -0.58))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        repivot_and_parent(strut, top_piv, mg)
        repivot_and_parent(tyre, wh_piv, th)

    tw_piv = Vector((0.0, -2.50, -0.76))
    twa = empty_node("GearAssemblyTail", tw_piv, col_ext)
    twm = empty_node("GearTail", tw_piv, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", tw_piv, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tww)
    repivot_and_parent(tw_strut, tw_piv, twm)
    repivot_and_parent(tw_mesh, tw_piv, twh)

    empty_node("CockpitInterior", (0.0, 0.88, 0.65), col_cock)
    empty_node("CockpitStatic", (0.0, 0.88, 0.65), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, -2.40, 0.05), col_ext)
    add_fallback_floor(col_cock, mats)
    add_needle_stubs(col_cock, mats)

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)
    mn_all = Vector((1e9, 1e9, 1e9))
    mx_all = Vector((-1e9, -1e9, -1e9))
    for o in bpy.data.objects:
        if o.type == "MESH":
            mn, mx = obj_bbox(o)
            for i in range(3):
                mn_all[i] = min(mn_all[i], mn[i])
                mx_all[i] = max(mx_all[i], mx[i])
    tris = sum(max(len(p.vertices) - 2, 1) for o in bpy.data.objects if o.type == "MESH" for p in o.data.polygons)
    print(f"[me163-b1a] tris={tris} min={tuple(round(x,3) for x in mn_all)} max={tuple(round(x,3) for x in mx_all)} size={tuple(round(mx_all[i]-mn_all[i],3) for i in range(3))}")


if __name__ == "__main__":
    main()
