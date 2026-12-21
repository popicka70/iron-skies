"""Build the Vickers Wellington B Mk X exterior from CC0 vickers_wellington_b.x.glb.

Adapts `art/reference-models/wellington-bx-mgg8/source/vickers_wellington_b.x.glb`
into the Iron Skies frame (+Y nose, +X starboard, +Z up, 26.26 m span), pitches
nose-down -11.0 deg from museum taildragger stance to level cruise waterline,
decimates cleanly to ~44k tris LOD0, separates twin Hercules propellers
(`PropellerL`/`PropellerR`), hinged control surfaces, landing gear, canopy glass,
bakes UV buffers + AO, synthesizes RAF Bomber Command Night Scheme geodetic PBR
textures (`HE239` / `NA-Y`), and exports `wellington-bx_lod0.glb`.
"""

from __future__ import annotations

import math
import os
import subprocess
import sys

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
SRC_GLB = os.path.join(ROOT, "art/reference-models/wellington-bx-mgg8/source/vickers_wellington_b.x.glb")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/wellington-bx/model/wellington-bx_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/wellington-bx/wellington-bx.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/wellington-bx/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-wellington-bx/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_wellington_bx_skin.py")


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


def decimate(o: bpy.types.Object, ratio: float) -> None:
    if len(o.data.polygons) < 40 or ratio >= 0.99:
        return
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Dec", "DECIMATE")
    mod.ratio = ratio
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    # Rotate 180 deg Z (nose -Y -> +Y), level -8.0 deg about X, shift CoG to (0, 0, 0)
    rot_z = Matrix.Rotation(math.pi, 4, "Z")
    rot_x = Matrix.Rotation(math.radians(-8.0), 4, "X")
    base_xform = Matrix.Translation((0.0, 0.0, -2.55)) @ rot_x @ rot_z

    meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    # Grab exact name mapping before mutating
    by_name = {o.name: o for o in meshes}

    # Bake full world transform into vertices & strip parent/materials
    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(base_xform @ mw)
        o.data.update()
        o.data.materials.clear()
        set_smooth_shading(o)

    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    bpy.context.scene.collection.children.link(col_ext)
    bpy.context.scene.collection.children.link(col_cock)

    mats = create_common_materials(TEX_DIR, "wellington_bx", load_airframe=False)

    # Decimate heavy source meshes to hit crisp ~42k tris total LOD0
    decimate(by_name["Object_17"], 0.22)  # wing top
    decimate(by_name["Object_18"], 0.22)  # wing bottom
    decimate(by_name["Object_9"], 0.20)   # fuse side + fin
    decimate(by_name["Object_8"], 0.30)   # fuse top
    decimate(by_name["Object_10"], 0.30)  # fuse bottom
    decimate(by_name["Object_13"], 0.28)  # nac top
    decimate(by_name["Object_14"], 0.20)  # nac side
    decimate(by_name["Object_15"], 0.28)  # nac bottom
    decimate(by_name["Object_24"], 0.30)  # cowl rings
    decimate(by_name["Object_6"], 0.32)   # glazing

    # Fuselage split: top/side/bottom joined, then sliced into Front/Center/Rear + Fin + Rudder
    fuse_all = join_objects([by_name["Object_8"], by_name["Object_9"], by_name["Object_10"]], "FuseAll", col_ext)
    rudder = slice_by_predicate(fuse_all, "Rudder", lambda c: c.y < -7.45 and c.z > 0.25 and abs(c.x) < 0.75, col_ext, keep_normals_from=fuse_all)
    fin_obj = slice_by_predicate(fuse_all, "Fin", lambda c: c.y >= -7.45 and c.y < -5.20 and c.z > 0.80 and abs(c.x) < 0.75, col_ext, keep_normals_from=fuse_all)
    fuse_body = slice_by_predicate(fuse_all, "FuseBody", lambda c: not (c.y < -5.20 and c.z > 0.80 and abs(c.x) < 0.75), col_ext, keep_normals_from=fuse_all)
    bpy.data.objects.remove(fuse_all, do_unlink=True)

    f_front = slice_by_predicate(fuse_body, "FuselageFront", lambda c: c.y >= 5.10, col_ext, keep_normals_from=fuse_body)
    f_center = slice_by_predicate(fuse_body, "FuselageCenter", lambda c: 1.50 <= c.y < 5.10, col_ext, keep_normals_from=fuse_body)
    f_rear = slice_by_predicate(fuse_body, "FuselageRear", lambda c: c.y < 1.50, col_ext, keep_normals_from=fuse_body)
    bpy.data.objects.remove(fuse_body, do_unlink=True)

    # Wing + tailplane split (Object_17/18 hold both wing and horizontal tailplane)
    wt_all = join_objects([by_name["Object_17"], by_name["Object_18"]], "WingTailAll", col_ext)
    elev_l = slice_by_predicate(wt_all, "ElevatorL", lambda c: c.y < -7.35 and c.x < 0.0, col_ext, keep_normals_from=wt_all)
    elev_r = slice_by_predicate(wt_all, "ElevatorR", lambda c: c.y < -7.35 and c.x >= 0.0, col_ext, keep_normals_from=wt_all)
    stab = slice_by_predicate(wt_all, "Tailplane", lambda c: -7.35 <= c.y < -3.50, col_ext, keep_normals_from=wt_all)
    wing_raw = slice_by_predicate(wt_all, "WingOnly", lambda c: c.y >= -3.50, col_ext, keep_normals_from=wt_all)
    bpy.data.objects.remove(wt_all, do_unlink=True)

    # Exact measured tapered Wellington wing trailing edge
    _TE_PTS = (
        (1.20, -0.30), (3.00, 0.00), (4.50, 0.25), (6.00, 0.52),
        (7.50, 0.74), (9.00, 0.93), (10.50, 1.21), (12.00, 1.48), (13.10, 1.91),
    )

    def te_y(x_abs: float) -> float:
        if x_abs <= _TE_PTS[0][0]:
            return _TE_PTS[0][1]
        for (x0, y0), (x1, y1) in zip(_TE_PTS, _TE_PTS[1:]):
            if x_abs <= x1:
                t = (x_abs - x0) / (x1 - x0)
                return y0 + (y1 - y0) * t
        return _TE_PTS[-1][1]

    def is_ail(c: Vector) -> bool:
        return 6.80 < abs(c.x) < 12.60 and c.y < te_y(abs(c.x)) + 0.85

    def is_flp(c: Vector) -> bool:
        return 1.20 < abs(c.x) <= 6.80 and c.y < te_y(abs(c.x)) + 0.85

    ail_l = slice_by_predicate(wing_raw, "AileronL", lambda c: c.x < 0 and is_ail(c), col_ext, keep_normals_from=wing_raw)
    ail_r = slice_by_predicate(wing_raw, "AileronR", lambda c: c.x > 0 and is_ail(c), col_ext, keep_normals_from=wing_raw)
    flp_l = slice_by_predicate(wing_raw, "FlapL", lambda c: c.x < 0 and is_flp(c), col_ext, keep_normals_from=wing_raw)
    flp_r = slice_by_predicate(wing_raw, "FlapR", lambda c: c.x > 0 and is_flp(c), col_ext, keep_normals_from=wing_raw)
    wing_main = slice_by_predicate(wing_raw, "WingMain", lambda c: not (is_ail(c) or is_flp(c)), col_ext, keep_normals_from=wing_raw)
    bpy.data.objects.remove(wing_raw, do_unlink=True)

    # Nacelles & cowlings
    nacelles = join_objects(
        [by_name["Object_13"], by_name["Object_14"], by_name["Object_15"], by_name["Object_12"], by_name["Object_24"]],
        "Nacelles", col_ext,
    )
    ext_static = join_objects([wing_main, stab, nacelles, by_name["Object_20"], by_name["Object_22"]], "ExteriorStatic", col_ext)

    # Glass split: pilot windscreen (Canopy), pilot overhead hood (CanopyHoodGlass), nose/tail turret glass
    glz = by_name["Object_6"]
    canopy_glass = slice_by_predicate(glz, "Canopy", lambda c: 5.55 <= c.y <= 6.65 and c.z > 0.25, col_ext, keep_normals_from=glz)
    canopy_hood = slice_by_predicate(glz, "CanopyHoodGlass", lambda c: 4.50 <= c.y < 5.55 and c.z > 0.25, col_ext, keep_normals_from=glz)
    turret_glass = slice_by_predicate(glz, "TurretGlass", lambda c: not (4.50 <= c.y <= 6.65 and c.z > 0.25), col_ext, keep_normals_from=glz)
    bpy.data.objects.remove(glz, do_unlink=True)

    # Object_4: extract props, main wheels, tailwheel, struts, misc hardware
    o4 = by_name["Object_4"]
    bpy.ops.object.select_all(action="DESELECT")
    o4.select_set(True)
    bpy.context.view_layer.objects.active = o4
    bpy.ops.mesh.separate(type="LOOSE")
    o4_parts = [o for o in bpy.data.objects if o.name.startswith("Object_4")]

    prop_l_parts, prop_r_parts = [], []
    tyre_l_parts, tyre_r_parts, tw_parts = [], [], []
    strut_l_parts, strut_r_parts = [], []
    hw_parts = []
    for o in o4_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z
        if c.y > 5.65 and 1.2 < abs(c.x) < 5.5 and mx.y < 6.80:
            (prop_l_parts if c.x < 0 else prop_r_parts).append(o)
        elif abs(c.x) < 0.90 and -1.45 < c.y < 4.50 and mn.z < -1.50:
            # Skip static open bomb bay doors baked into the reference display mesh;
            # Iron Skies renders animated bay doors via BombBayVisual.
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        elif 2.4 < abs(c.x) < 4.2 and 1.5 < c.y < 4.4 and mn.z < -1.6:
            if dx < 0.7 and dz > 0.7 and mn.z < -1.9:
                (tyre_l_parts if c.x < 0 else tyre_r_parts).append(o)
            else:
                (strut_l_parts if c.x < 0 else strut_r_parts).append(o)
        elif abs(c.x) < 0.5 and c.y < -6.5 and mn.z < -1.2:
            tw_parts.append(o)
        else:
            hw_parts.append(o)

    print(
        f"[wellington-bx] o4: propL={len(prop_l_parts)} propR={len(prop_r_parts)} "
        f"tyreL={len(tyre_l_parts)} tyreR={len(tyre_r_parts)} strutL={len(strut_l_parts)} "
        f"strutR={len(strut_r_parts)} tw={len(tw_parts)} hw={len(hw_parts)}"
    )

    # Keep single biggest loose island per main tyre (excludes stray nacelle struts)
    if len(tyre_l_parts) > 1:
        main_l = max(tyre_l_parts, key=lambda o: len(o.data.polygons))
        strut_l_parts.extend(o for o in tyre_l_parts if o is not main_l)
        tyre_l_parts = [main_l]
    if len(tyre_r_parts) > 1:
        main_r = max(tyre_r_parts, key=lambda o: len(o.data.polygons))
        strut_r_parts.extend(o for o in tyre_r_parts if o is not main_r)
        tyre_r_parts = [main_r]

    # Decimate dense prop/wheel/hw parts
    prop_l_mesh = join_objects(prop_l_parts, "PropBladesL", col_ext) if prop_l_parts else None
    prop_r_mesh = join_objects(prop_r_parts, "PropBladesR", col_ext) if prop_r_parts else None
    tyre_l_mesh = join_objects(tyre_l_parts, "TyreMeshL", col_ext) if tyre_l_parts else None
    tyre_r_mesh = join_objects(tyre_r_parts, "TyreMeshR", col_ext) if tyre_r_parts else None
    strut_l_mesh = join_objects(strut_l_parts, "StrutMeshL", col_ext) if strut_l_parts else None
    strut_r_mesh = join_objects(strut_r_parts, "StrutMeshR", col_ext) if strut_r_parts else None
    tw_mesh = join_objects(tw_parts, "TailWheelMesh", col_ext) if tw_parts else None
    hw_mesh = join_objects(hw_parts, "ExteriorHardware", col_ext) if hw_parts else None
    for m in (prop_l_mesh, prop_r_mesh, tyre_l_mesh, tyre_r_mesh, tw_mesh, hw_mesh):
        if m is not None:
            decimate(m, 0.25)

    # Synthesize 4K/2K PBR Bomber Command Night Scheme with geodetic diamond-weave normal
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ext_static, 1), (ail_l, 1), (ail_r, 1), (flp_l, 1), (flp_r, 1),
        (elev_l, 2), (elev_r, 2), (rudder, 2), (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [f_front, f_center, f_rear, ext_static, fin_obj, ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder]
    pack_shared_uv_atlas(painted, margin=0.0025)
    bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "wellington_bx", size=2048, ao_size=1024, ao_samples=24)
    subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
    mats = create_common_materials(TEX_DIR, "wellington_bx", load_airframe=True)

    for o in painted:
        apply_material(o, mats["airframe"])
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood, mats["glass"])
    apply_material(turret_glass, mats["glass"])
    if hw_mesh:
        apply_material(hw_mesh, mats["hot_steel"])
    for o in (prop_l_mesh, prop_r_mesh):
        if o:
            apply_material(o, mats["prop_blade"])
    for o in (tyre_l_mesh, tyre_r_mesh, tw_mesh):
        if o:
            apply_material(o, mats["tyre"])
    for o in (strut_l_mesh, strut_r_mesh):
        if o:
            apply_material(o, mats["metal_strut"])

    # Twin propeller hierarchies aligned cleanly to symmetric Hercules nacelle centerlines
    prop_y = 0.5 * (obj_center(prop_l_mesh).y + obj_center(prop_r_mesh).y) if (prop_l_mesh and prop_r_mesh) else 5.75
    prop_z = 0.5 * (obj_center(prop_l_mesh).z + obj_center(prop_r_mesh).z) if (prop_l_mesh and prop_r_mesh) else -0.37
    for side, pmesh, sx in (("L", prop_l_mesh, -2.93), ("R", prop_r_mesh, 2.93)):
        piv = Vector((sx, prop_y, prop_z))
        emp = empty_node(f"Propeller{side}", piv, col_ext)
        if pmesh:
            pmesh.name = f"PropellerBlades{side}"
            repivot_and_parent(pmesh, piv, emp)

    # Control surfaces hinged along leading edge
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

    # Canopy hood & landing gear hierarchy
    hood_piv = obj_center(canopy_hood) if len(canopy_hood.data.vertices) else Vector((0.0, 4.5, 1.0))
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=ch)
    repivot_and_parent(canopy_hood, hood_piv, ch)
    empty_node("WindscreenFrame", (0.0, 5.0, 1.0), col_ext)

    for side, tyre, strut, sx in (("L", tyre_l_mesh, strut_l_mesh, -3.28), ("R", tyre_r_mesh, strut_r_mesh, 3.28)):
        wh_piv = obj_center(tyre) if tyre else Vector((sx, 2.2, -2.0))
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.35))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        if strut:
            repivot_and_parent(strut, top_piv, mg)
        if tyre:
            repivot_and_parent(tyre, wh_piv, th)

    tw_piv = obj_center(tw_mesh) if tw_mesh else Vector((0.0, -7.8, -1.2))
    twa = empty_node("GearAssemblyTail", tw_piv, col_ext)
    twm = empty_node("GearTail", tw_piv, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", tw_piv, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tww)
    if tw_mesh:
        repivot_and_parent(tw_mesh, tw_piv, twh)

    # Cockpit & contract stubs
    empty_node("CockpitInterior", (0.0, 4.6, 0.4), col_cock)
    empty_node("CockpitStatic", (0.0, 4.6, 0.4), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 2.0, 0.1), col_ext)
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
    tris = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"[wellington-bx] tris={tris} min={tuple(round(x,3) for x in mn_all)} max={tuple(round(x,3) for x in mx_all)} size={tuple(round(mx_all[i]-mn_all[i],3) for i in range(3))}")


if __name__ == "__main__":
    main()
