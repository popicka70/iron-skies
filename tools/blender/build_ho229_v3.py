"""Build the Horten Ho 229 V3 exterior from CC BY 4.0 horten_ho_229.glb (vit4ce).

Adapts `art/reference-models/ho229-vit4ce/source/horten_ho_229.glb` into the
Iron Skies frame (+Y nose, +X starboard, +Z up, 16.76 m span), splits outer/inner
elevons, flaps, center-tail rudder, twin Jumo 004B compressor anchors, tricycle
landing gear, bubble canopy glazing, bakes UV buffers + AO, synthesizes original
RLM 81/82 splinter + plywood + bare-metal jet heat-shield PBR maps, and exports
`ho229-v3_lod0.glb`.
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
SRC_GLB = os.path.join(ROOT, "art/reference-models/ho229-vit4ce/source/horten_ho_229.glb")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/ho229-v3/model/ho229-v3_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/ho229-v3/ho229-v3.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/ho229-v3/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-ho229-v3/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_ho229_v3_skin.py")


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    sc = 16.76 / 4.776
    xf = Matrix.Translation((0.0, 2.50, 0.50)) @ Matrix.Scale(sc, 4) @ Matrix.Rotation(math.pi, 4, "Z")

    meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(xf @ mw)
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

    # Separate Object_2 (main aircraft) & Object_3 (twin 30 mm MK 103 barrels) into loose islands
    for o in list(bpy.data.objects):
        if o.type == "MESH":
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.mesh.separate(type="LOOSE")

    all_parts = [o for o in bpy.data.objects if o.type == "MESH"]
    canopy_parts, nose_wh_parts, main_l_parts, main_r_parts = [], [], [], []
    gun_parts, strut_l_parts, strut_r_parts, nose_strut_parts = [], [], [], []
    wing_fuse_parts, nacelle_parts = [], []

    for o in all_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z
        if o.name.startswith("Object_3"):
            gun_parts.append(o)
        elif mx.z > 0.80 and abs(c.x) < 0.55 and 1.50 < c.y < 3.40 and mn.z > 0.65:
            canopy_parts.append(o)
        elif mn.z < -1.10 and abs(c.x) < 0.35 and 1.90 < c.y < 3.20:
            if mn.z < -1.42 and dy > 0.45 and dz > 0.45:
                nose_wh_parts.append(o)
            else:
                nose_strut_parts.append(o)
        elif mn.z < -1.10 and 1.15 < abs(c.x) < 2.10 and -1.40 < c.y < -0.10:
            if mn.z < -1.40 and dy > 0.40 and dz > 0.40:
                (main_l_parts if c.x < 0 else main_r_parts).append(o)
            else:
                (strut_l_parts if c.x < 0 else strut_r_parts).append(o)
        elif mn.z < -0.85 and mx.z < -0.25 and abs(c.x) < 1.85 and dy < 1.8 and dx < 1.8:
            # Remaining extended gear struts & door linkages (exclude center body / beaver tail)
            if c.y > 1.0:
                nose_strut_parts.append(o)
            else:
                (strut_l_parts if c.x < 0 else strut_r_parts).append(o)
        elif 0.30 < abs(c.x) < 1.25 and mx.z > 0.72 and -1.0 < c.y < 3.1:
            nacelle_parts.append(o)
        else:
            wing_fuse_parts.append(o)

    # Remove strictly-contained inner duplicate shells from canopy_parts (double-walled GLB)
    if len(canopy_parts) > 1:
        bboxes = [(o, *obj_bbox(o)) for o in canopy_parts]
        kept = []
        for o, mn, mx in bboxes:
            is_inner = False
            for o2, mn2, mx2 in bboxes:
                if o2 is o:
                    continue
                if all(mn[k] >= mn2[k] + 0.004 and mx[k] <= mx2[k] - 0.004 for k in range(3)):
                    is_inner = True
                    break
            if is_inner:
                bpy.data.objects.remove(o, do_unlink=True)
            else:
                kept.append(o)
        canopy_parts = kept

    print(
        f"[ho229-v3] canopy={len(canopy_parts)} noseWh={len(nose_wh_parts)} "
        f"mainL={len(main_l_parts)} mainR={len(main_r_parts)} guns={len(gun_parts)} "
        f"nacelles={len(nacelle_parts)} wf={len(wing_fuse_parts)}"
    )

    # Join main airframe + nacelles before slicing into contract nodes
    wf_all = join_objects(wing_fuse_parts + nacelle_parts, "AirframeAll", col_ext)
    # Optional smooth subdivision to hit crisp ~34-44k tris (without heavy decimate)
    tri_est = sum(max(len(p.vertices) - 2, 1) for p in wf_all.data.polygons)
    if tri_est < 22000:
        mod = wf_all.modifiers.new("Sub", "SUBSURF")
        mod.levels = 1
        mod.render_levels = 1
        mod.subdivision_type = "SIMPLE"
        bpy.ops.object.select_all(action="DESELECT")
        wf_all.select_set(True)
        bpy.context.view_layer.objects.active = wf_all
        bpy.ops.object.modifier_apply(modifier=mod.name)
        set_smooth_shading(wf_all)

    # Split fuselage centerbody (Front/Center/Rear + centerline Rudder fairing) vs swept wings
    _TE_PTS = (
        (0.00, -3.55), (0.80, -2.90), (1.60, -2.23), (2.40, -1.67),
        (3.20, -1.39), (4.00, -1.47), (4.80, -1.66), (5.60, -1.96),
        (6.40, -2.23), (7.20, -2.45), (8.00, -2.60), (8.40, -2.68),
    )

    def te_y(x_abs: float) -> float:
        if x_abs <= _TE_PTS[0][0]:
            return _TE_PTS[0][1]
        for (x0, y0), (x1, y1) in zip(_TE_PTS, _TE_PTS[1:]):
            if x_abs <= x1:
                t = (x_abs - x0) / (x1 - x0)
                return y0 + (y1 - y0) * t
        return _TE_PTS[-1][1]

    def is_rudder(c: Vector) -> bool:
        return abs(c.x) < 0.65 and c.y < -2.65

    def is_ail(c: Vector) -> bool:
        return 4.80 < abs(c.x) < 7.90 and c.y < te_y(abs(c.x)) + 0.58

    def is_elev(c: Vector) -> bool:
        return 2.10 < abs(c.x) <= 4.80 and c.y < te_y(abs(c.x)) + 0.58

    def is_flp(c: Vector) -> bool:
        return 0.65 < abs(c.x) <= 2.10 and c.y < te_y(abs(c.x)) + 0.65

    rudder = slice_by_predicate(wf_all, "Rudder", is_rudder, col_ext, keep_normals_from=wf_all)
    ail_l = slice_by_predicate(wf_all, "AileronL", lambda c: c.x < 0 and is_ail(c), col_ext, keep_normals_from=wf_all)
    ail_r = slice_by_predicate(wf_all, "AileronR", lambda c: c.x > 0 and is_ail(c), col_ext, keep_normals_from=wf_all)
    elev_l = slice_by_predicate(wf_all, "ElevatorL", lambda c: c.x < 0 and is_elev(c), col_ext, keep_normals_from=wf_all)
    elev_r = slice_by_predicate(wf_all, "ElevatorR", lambda c: c.x > 0 and is_elev(c), col_ext, keep_normals_from=wf_all)
    flp_l = slice_by_predicate(wf_all, "FlapL", lambda c: c.x < 0 and is_flp(c), col_ext, keep_normals_from=wf_all)
    flp_r = slice_by_predicate(wf_all, "FlapR", lambda c: c.x > 0 and is_flp(c), col_ext, keep_normals_from=wf_all)

    rest = slice_by_predicate(
        wf_all, "Rest",
        lambda c: not (is_rudder(c) or is_ail(c) or is_elev(c) or is_flp(c)),
        col_ext, keep_normals_from=wf_all,
    )
    bpy.data.objects.remove(wf_all, do_unlink=True)

    f_front = slice_by_predicate(rest, "FuselageFront", lambda c: abs(c.x) < 1.65 and c.y >= 1.75, col_ext, keep_normals_from=rest)
    f_center = slice_by_predicate(rest, "FuselageCenter", lambda c: abs(c.x) < 1.65 and -0.95 <= c.y < 1.75, col_ext, keep_normals_from=rest)
    f_rear = slice_by_predicate(rest, "FuselageRear", lambda c: abs(c.x) < 1.65 and c.y < -0.95, col_ext, keep_normals_from=rest)
    ext_static = slice_by_predicate(rest, "ExteriorStatic", lambda c: abs(c.x) >= 1.65, col_ext, keep_normals_from=rest)
    bpy.data.objects.remove(rest, do_unlink=True)

    # Canopy glass split: windscreen forward (`Canopy`) + bubble hood aft (`CanopyHoodGlass`)
    if canopy_parts:
        canopy_all = join_objects(canopy_parts, "CanopyAll", col_ext)
        canopy_glass = slice_by_predicate(canopy_all, "Canopy", lambda c: c.y >= 2.55, col_ext, keep_normals_from=canopy_all)
        canopy_hood = slice_by_predicate(canopy_all, "CanopyHoodGlass", lambda c: c.y < 2.55, col_ext, keep_normals_from=canopy_all)
        bpy.data.objects.remove(canopy_all, do_unlink=True)
    else:
        canopy_glass = empty_node("Canopy", (0.0, 2.75, 1.00), col_ext)
        canopy_hood = empty_node("CanopyHoodGlass", (0.0, 2.15, 1.02), col_ext)

    # Add Fin empty contract stub (flying wing has no vertical stabilizer)
    fin_obj = empty_node("Fin", (0.0, -3.20, 0.05), col_ext)

    hw_mesh = join_objects(gun_parts, "ExteriorHardware", col_ext) if gun_parts else None
    tyre_l_mesh = join_objects(main_l_parts, "TyreMeshL", col_ext) if main_l_parts else None
    tyre_r_mesh = join_objects(main_r_parts, "TyreMeshR", col_ext) if main_r_parts else None
    nose_wh_mesh = join_objects(nose_wh_parts, "TailWheelMesh", col_ext) if nose_wh_parts else None
    strut_l_mesh = join_objects(strut_l_parts, "StrutMeshL", col_ext) if strut_l_parts else None
    strut_r_mesh = join_objects(strut_r_parts, "StrutMeshR", col_ext) if strut_r_parts else None
    nose_strut_mesh = join_objects(nose_strut_parts, "StrutMeshTail", col_ext) if nose_strut_parts else None

    # Bake UV buffers + AO and synthesize RLM 81/82 splinter / plywood / bare metal heat-shield PBR maps
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ext_static, 1), (ail_l, 1), (ail_r, 1), (elev_l, 2), (elev_r, 2),
        (flp_l, 1), (flp_r, 1), (rudder, 2),
    ):
        set_tag_attribute(o, t)

    painted = [f_front, f_center, f_rear, ext_static, ail_l, ail_r, elev_l, elev_r, flp_l, flp_r, rudder]
    painted = [o for o in painted if len(o.data.vertices) > 0]
    pack_shared_uv_atlas(painted, margin=0.0025)
    bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "ho229_v3", size=2048, ao_size=1024, ao_samples=24)
    subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
    mats = create_common_materials(TEX_DIR, "ho229_v3", load_airframe=True)

    for o in painted:
        apply_material(o, mats["airframe"])
    if hasattr(canopy_glass, "data") and canopy_glass.data:
        apply_material(canopy_glass, mats["glass"])
    if hasattr(canopy_hood, "data") and canopy_hood.data:
        apply_material(canopy_hood, mats["glass"])
    if hw_mesh:
        apply_material(hw_mesh, mats["hot_steel"])
    for o in (tyre_l_mesh, tyre_r_mesh, nose_wh_mesh):
        if o:
            apply_material(o, mats["tyre"])
    for o in (strut_l_mesh, strut_r_mesh, nose_strut_mesh):
        if o:
            apply_material(o, mats["metal_strut"])

    # Twin Jumo 004B compressor anchors (jet — no spinning blades)
    for side, sx in (("L", -0.74), ("R", 0.74)):
        empty_node(f"Propeller{side}", (sx, 1.80, 0.42), col_ext)

    # Control surface pivots along leading edge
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

    # Canopy hood hierarchy
    hood_piv = obj_center(canopy_hood) if (hasattr(canopy_hood, "data") and canopy_hood.data and len(canopy_hood.data.vertices)) else Vector((0.0, 2.15, 1.02))
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=ch)
    if hasattr(canopy_hood, "data") and canopy_hood.data:
        repivot_and_parent(canopy_hood, hood_piv, ch)
    empty_node("WindscreenFrame", (0.0, 2.85, 0.96), col_ext)

    # Tricycle landing gear hierarchy (GearTail carries the nose gear per repo convention)
    for side, tyre, strut, sx in (("L", tyre_l_mesh, strut_l_mesh, -1.63), ("R", tyre_r_mesh, strut_r_mesh, 1.63)):
        wh_piv = obj_center(tyre) if tyre else Vector((sx, -0.75, -1.22))
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.45))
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

    nw_piv = obj_center(nose_wh_mesh) if nose_wh_mesh else Vector((0.0, 2.54, -1.11))
    nwa = empty_node("GearAssemblyTail", nw_piv, col_ext)
    nwm = empty_node("GearTail", nw_piv, col_ext, parent=nwa)
    nww = empty_node("GearWheelTail", nw_piv, col_ext, parent=nwm)
    nwh = empty_node("GearTyreHubTail", nw_piv, col_ext, parent=nww)
    if nose_strut_mesh:
        repivot_and_parent(nose_strut_mesh, nw_piv, nwm)
    if nose_wh_mesh:
        repivot_and_parent(nose_wh_mesh, nw_piv, nwh)

    # Cockpit & contract stubs
    empty_node("CockpitInterior", (0.0, 2.35, 0.72), col_cock)
    empty_node("CockpitStatic", (0.0, 2.35, 0.72), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 0.50, 0.25), col_ext)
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
    print(f"[ho229-v3] tris={tris} min={tuple(round(x,3) for x in mn_all)} max={tuple(round(x,3) for x in mx_all)} size={tuple(round(mx_all[i]-mn_all[i],3) for i in range(3))}")


if __name__ == "__main__":
    main()
