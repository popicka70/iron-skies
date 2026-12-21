"""Build the Hawker Hurricane Mk IIb exterior from the CC BY 4.0 nicefilms.ua DAE.

Adapts `art/reference-models/hurricane-mk2b-nicefilms/model/model.dae` into the
Iron Skies contract (+Y nose, +X starboard, +Z up, 12.19 m span, ~9.86 m length),
subdivides with sharp-edge creasing (~36k tris LOD0), packs a 4K UV atlas, bakes
world pos/nrm/tag + Cycles AO, generates 1941 RAF Day Fighter Scheme Z3152 / BE-V
4K PBR textures (with fabric-stringer rear fuselage normal map) via
`build_hurricane_mk2b_skin.py`, and exports
`game/assets/aircraft/hurricane-mk2b/model/hurricane-mk2b_lod0.glb`.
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
SRC_DAE = os.path.join(ROOT, "art/reference-models/hurricane-mk2b-nicefilms/model/model.dae")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/hurricane-mk2b/model/hurricane-mk2b_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/hurricane-mk2b/hurricane-mk2b.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/hurricane-mk2b/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-hurricane-mk2b/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_hurricane_mk2b_skin.py")


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


def crease_and_subsurf(o: bpy.types.Object, levels: int = 1, angle_deg: float = 38.0) -> None:
    if len(o.data.polygons) < 4:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    crease_layer = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    thresh = math.radians(angle_deg)
    for e in bm.edges:
        if e.is_boundary or len(e.link_faces) != 2:
            e[crease_layer] = 1.0
        elif e.calc_face_angle(0.0) > thresh:
            e[crease_layer] = 1.0
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    mod = o.modifiers.new("Subsurf", "SUBSURF")
    mod.levels = levels
    mod.render_levels = levels
    mod.use_limit_surface = False
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST") == "1"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.collada_import(filepath=SRC_DAE)

    meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    # Identify glass vs airframe by material name before stripping third-party materials
    glass_objs = []
    solid_objs = []
    for o in meshes:
        mats = {m.name.upper() for m in o.data.materials if m}
        o.data.materials.clear()
        if any("GLASS" in m for m in mats):
            glass_objs.append(o)
        else:
            solid_objs.append(o)

    # Exact span = 12.19 m (raw span is [-1.0, +1.0])
    scale = 12.19 / 2.0
    # Shift CoG near wing quarter-chord (+Y fwd, +Z up)
    shift = Vector((0.0, -1.10, 0.0))
    xform = Matrix.Translation(shift) @ Matrix.Scale(scale, 4)

    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(xform @ mw)
        o.data.update()
        set_smooth_shading(o)

    # Separate solid airframe into loose islands for clean contract classification
    loose_parts: list[bpy.types.Object] = []
    for o in solid_objs:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.mesh.separate(type="LOOSE")
    loose_parts = [o for o in bpy.data.objects if o.type == "MESH" and o not in glass_objs]

    scene = bpy.context.scene
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    scene.collection.children.link(col_ext)
    scene.collection.children.link(col_cock)

    mats = create_common_materials(TEX_DIR, "hurricane_mk2b", load_airframe=False)

    # Classify using shifted coordinates (raw_y - 1.10):
    # - fuselage main: biggest part (> 300 polys)
    # - spinner: |cx|<0.2, y_min > 3.15
    # - prop blades: y_min > 3.15, not spinner
    # - main wheels/hubs/struts (L/R): 0.8 < |cx| < 1.6, cy > 0.7, z_min < -1.1
    # - tailwheel: |cx| < 0.25, cy < -4.0, z_min < -0.65
    # - rudder: |cx| < 0.30, y_min < -5.35, z_max > 0.1
    # - fin: |cx| < 0.30, cy < -2.4, z_max > 0.50, not rudder
    # - elevators: |cx| > 0.03, y_min < -5.22, cy < -4.5, z_min > 0.2
    # - wings: |x_max| > 2.6 or |x_min| > 2.6 (exclude narrow gun barrels)
    # - canopy frames: |cx| < 0.40, -0.55 < y_min, y_max < 1.0, z_min > 0.70
    # - exhausts: 0.38 < |cx| < 0.65, 1.5 < cy < 3.2, z_min > 0.0
    fuselage_parts: list[bpy.types.Object] = []
    wing_parts: list[bpy.types.Object] = []
    spinner_parts: list[bpy.types.Object] = []
    blade_parts: list[bpy.types.Object] = []
    wheel_l, hub_l, strut_l = [], [], []
    wheel_r, hub_r, strut_r = [], [], []
    tailwheel_parts: list[bpy.types.Object] = []
    rudder_parts: list[bpy.types.Object] = []
    fin_parts: list[bpy.types.Object] = []
    elev_l_parts, elev_r_parts = [], []
    stab_parts: list[bpy.types.Object] = []
    canopy_frame_parts: list[bpy.types.Object] = []
    exhaust_parts: list[bpy.types.Object] = []
    misc_airframe: list[bpy.types.Object] = []

    main_fuselage = max(loose_parts, key=lambda o: len(o.data.polygons))
    fuselage_parts.append(main_fuselage)

    for o in loose_parts:
        if o is main_fuselage:
            continue
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z
        if mn.y > 3.22 and dx < 0.65 and dz < 0.65 and abs(c.x) < 0.15:
            spinner_parts.append(o)
        elif mn.y > 3.22:
            blade_parts.append(o)
        elif 0.85 < abs(c.x) < 1.65 and c.y > 0.80 and mn.z < -1.15:
            if mx.z > -0.85:
                (strut_l if c.x < 0 else strut_r).append(o)
            elif dx > 0.08:
                (wheel_l if c.x < 0 else wheel_r).append(o)
            else:
                (hub_l if c.x < 0 else hub_r).append(o)
        elif abs(c.x) < 0.25 and c.y < -4.0 and mn.z < -0.60:
            tailwheel_parts.append(o)
        elif abs(c.x) < 0.25 and mn.y < -5.35 and mx.z > 0.05 and dy < 1.6:
            rudder_parts.append(o)
        elif abs(c.x) < 0.25 and c.y < -2.3 and mx.z > 0.50:
            fin_parts.append(o)
        elif abs(c.x) > 0.02 and mn.y < -5.22 and c.y < -4.5 and mn.z > 0.15:
            (elev_l_parts if c.x < 0 else elev_r_parts).append(o)
        elif abs(c.x) > 0.02 and mx.y > -5.22 and c.y < -4.0 and mn.z > 0.15 and dx > 0.5:
            stab_parts.append(o)
        elif (mx.x > 3.0 or mn.x < -3.0) and dy > 1.0:
            wing_parts.append(o)
        elif abs(c.x) < 0.42 and mn.y > -0.58 and mx.y < 1.05 and mn.z > 0.70:
            canopy_frame_parts.append(o)
        elif 0.36 < abs(c.x) < 0.65 and 1.2 < c.y < 3.15 and mn.z > 0.02 and dz < 0.35:
            exhaust_parts.append(o)
        elif abs(c.x) > 1.5 and mn.y > 1.30 and dx < 0.30 and dz < 0.30:
            # Remove Hurricane Mk IIc protruding 20 mm cannon barrels & breeches (Mk IIb has flush 12x .303 Browning ports)
            bpy.data.objects.remove(o, do_unlink=True)
        else:
            misc_airframe.append(o)

    print(
        f"[hurricane-mk2b] classified: fuse={len(fuselage_parts)} wing={len(wing_parts)} "
        f"spin={len(spinner_parts)} blade={len(blade_parts)} "
        f"wL={len(wheel_l)}/{len(hub_l)}/{len(strut_l)} wR={len(wheel_r)}/{len(hub_r)}/{len(strut_r)} "
        f"tw={len(tailwheel_parts)} rud={len(rudder_parts)} fin={len(fin_parts)} "
        f"elev={len(elev_l_parts)}/{len(elev_r_parts)} stab={len(stab_parts)} "
        f"cframe={len(canopy_frame_parts)} exh={len(exhaust_parts)} misc={len(misc_airframe)}"
    )

    # Join & subdivide main smooth aerodynamic surfaces
    fuselage = join_objects(fuselage_parts, "FuseTmp", col_ext)
    crease_and_subsurf(fuselage, levels=1, angle_deg=38.0)

    wing = join_objects(wing_parts, "WingTmp", col_ext)
    crease_and_subsurf(wing, levels=1, angle_deg=38.0)

    spinner = join_objects(spinner_parts, "Spinner", col_ext)
    crease_and_subsurf(spinner, levels=1, angle_deg=45.0)

    prop_blades = join_objects(blade_parts, "PropellerBlades", col_ext)
    crease_and_subsurf(prop_blades, levels=1, angle_deg=40.0)

    rudder = join_objects(rudder_parts, "Rudder", col_ext)
    crease_and_subsurf(rudder, levels=1, angle_deg=38.0)

    fin_obj = join_objects(fin_parts, "Fin", col_ext)
    crease_and_subsurf(fin_obj, levels=1, angle_deg=38.0)

    elev_l = join_objects(elev_l_parts, "ElevatorL", col_ext)
    elev_r = join_objects(elev_r_parts, "ElevatorR", col_ext)
    crease_and_subsurf(elev_l, levels=1, angle_deg=38.0)
    crease_and_subsurf(elev_r, levels=1, angle_deg=38.0)

    stab = join_objects(stab_parts, "Tailplane", col_ext)
    crease_and_subsurf(stab, levels=1, angle_deg=38.0)

    # Slice fuselage watertight into Front / Center / Rear (shift_y=-1.10 -> cockpit sits y in [-0.45,+0.75])
    f_front = slice_by_predicate(fuselage, "FuselageFront", lambda c: c.y >= 0.78, col_ext, keep_normals_from=fuselage)
    f_center = slice_by_predicate(fuselage, "FuselageCenter", lambda c: -0.70 <= c.y < 0.78, col_ext, keep_normals_from=fuselage)
    f_rear = slice_by_predicate(fuselage, "FuselageRear", lambda c: c.y < -0.70, col_ext, keep_normals_from=fuselage)
    bpy.data.objects.remove(fuselage, do_unlink=True)

    # Slice Hurricane wings cleanly (exact measured tapered planform TE curve)
    _TE_PTS = (
        (0.50, -1.47), (1.20, -1.30), (2.00, -1.04), (2.80, -0.76),
        (3.50, -0.52), (4.00, -0.39), (4.50, -0.30), (5.00, -0.22),
        (5.50, -0.15), (6.05, 0.06),
    )

    def te_y(x_abs: float) -> float:
        if x_abs <= _TE_PTS[0][0]:
            return _TE_PTS[0][1]
        for (x0, y0), (x1, y1) in zip(_TE_PTS, _TE_PTS[1:]):
            if x_abs <= x1:
                t = (x_abs - x0) / (x1 - x0)
                return y0 + (y1 - y0) * t
        return _TE_PTS[-1][1]

    def is_aileron(c: Vector) -> bool:
        return 3.10 < abs(c.x) < 5.75 and c.y < te_y(abs(c.x)) + 0.56

    def is_flap(c: Vector) -> bool:
        return 0.58 < abs(c.x) <= 3.10 and c.y < te_y(abs(c.x)) + 0.58

    ail_l = slice_by_predicate(wing, "AileronL", lambda c: c.x < 0 and is_aileron(c), col_ext, keep_normals_from=wing)
    ail_r = slice_by_predicate(wing, "AileronR", lambda c: c.x > 0 and is_aileron(c), col_ext, keep_normals_from=wing)
    flp_l = slice_by_predicate(wing, "FlapL", lambda c: c.x < 0 and is_flap(c), col_ext, keep_normals_from=wing)
    flp_r = slice_by_predicate(wing, "FlapR", lambda c: c.x > 0 and is_flap(c), col_ext, keep_normals_from=wing)
    wing_main = slice_by_predicate(wing, "WingMain", lambda c: not (is_aileron(c) or is_flap(c)), col_ext, keep_normals_from=wing)
    bpy.data.objects.remove(wing, do_unlink=True)

    misc_obj = join_objects(misc_airframe, "ExtAirframeMisc", col_ext)
    crease_and_subsurf(misc_obj, levels=1, angle_deg=40.0)
    ext_static = join_objects([wing_main, stab, misc_obj], "ExteriorStatic", col_ext)

    ext_hw = join_objects(exhaust_parts, "ExteriorHardware", col_ext) if exhaust_parts else None

    # Glass canopy split into windscreen (Canopy) + sliding hood (CanopyHoodGlass)
    glass_all = join_objects(glass_objs, "GlassTmp", col_ext)
    canopy_glass = slice_by_predicate(glass_all, "Canopy", lambda c: c.y >= 0.42, col_ext, keep_normals_from=glass_all)
    canopy_hood_glass = slice_by_predicate(glass_all, "CanopyHoodGlass", lambda c: c.y < 0.42, col_ext, keep_normals_from=glass_all)
    bpy.data.objects.remove(glass_all, do_unlink=True)
    crease_and_subsurf(canopy_glass, levels=1, angle_deg=35.0)
    crease_and_subsurf(canopy_hood_glass, levels=1, angle_deg=35.0)

    canopy_frame_legacy = join_objects(canopy_frame_parts, "CanopyFrameLegacy", col_ext)

    # Set part tags for 4K PBR synthesis (matching build_hurricane_mk2b_skin.py)
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 5),  # tag 5 = rear fabric-stringer fuselage!
        (ext_static, 1), (ail_l, 1), (ail_r, 1), (flp_l, 1), (flp_r, 1),
        (elev_l, 2), (elev_r, 2), (rudder, 2),
        (spinner, 3), (canopy_frame_legacy, 4), (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder,
        spinner, canopy_frame_legacy,
    ]
    pack_shared_uv_atlas(painted, margin=0.0025)

    if not fast:
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "hurricane_mk2b", size=2048, ao_size=1024, ao_samples=32)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "hurricane_mk2b", load_airframe=True)

    for o in painted:
        apply_material(o, mats["airframe"])
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood_glass, mats["glass"])
    apply_material(prop_blades, mats["prop_blade"])
    if ext_hw is not None:
        apply_material(ext_hw, mats["hot_steel"])

    # Join gear clusters
    tyre_l_obj = join_objects(wheel_l, "GearTyreMeshL", col_ext)
    hub_l_obj = join_objects(hub_l, "GearHubMeshL", col_ext)
    strut_l_obj = join_objects(strut_l, "GearStrutMeshL", col_ext)
    tyre_r_obj = join_objects(wheel_r, "GearTyreMeshR", col_ext)
    hub_r_obj = join_objects(hub_r, "GearHubMeshR", col_ext)
    strut_r_obj = join_objects(strut_r, "GearStrutMeshR", col_ext)
    tailwheel_obj = join_objects(tailwheel_parts, "GearTailMesh", col_ext)
    for o in (tyre_l_obj, tyre_r_obj, tailwheel_obj):
        crease_and_subsurf(o, levels=1, angle_deg=45.0)
        apply_material(o, mats["tyre"])
    for o in (hub_l_obj, hub_r_obj):
        apply_material(o, mats["metal_hub"])
    for o in (strut_l_obj, strut_r_obj):
        apply_material(o, mats["metal_strut"])

    # Propeller hierarchy
    sp_mn, sp_mx = obj_bbox(spinner)
    prop_pivot = Vector((0.0, (sp_mn.y + sp_mx.y) * 0.5, (sp_mn.z + sp_mx.z) * 0.5))
    prop_empty = empty_node("Propeller", prop_pivot, col_ext)
    spinner.name = "PropellerRoot"
    repivot_and_parent(spinner, prop_pivot, prop_empty)
    repivot_and_parent(prop_blades, prop_pivot, prop_empty)

    # Control surfaces (hinged along leading edge)
    for o in (ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder):
        mn, mx = obj_bbox(o)
        piv = Vector(((mn.x + mx.x) * 0.5, mx.y, (mn.z + mx.z) * 0.5))
        bpy.context.view_layer.update()
        o.data.transform(o.matrix_world)
        o.data.transform(Matrix.Translation(-piv))
        o.data.update()
        o.parent = None
        o.matrix_world = Matrix.Translation(piv)

    # Canopy hood contract
    hood_piv = obj_center(canopy_hood_glass)
    canopy_hood = empty_node("CanopyHood", hood_piv, col_ext)
    empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=canopy_hood)
    repivot_and_parent(canopy_hood_glass, hood_piv, canopy_hood)
    empty_node("WindscreenFrame", (0.0, 0.52, 0.85), col_ext)

    # Landing gear hierarchy
    for side, tyre, hub, strut in (
        ("L", tyre_l_obj, hub_l_obj, strut_l_obj),
        ("R", tyre_r_obj, hub_r_obj, strut_r_obj),
    ):
        smn, smx = obj_bbox(strut)
        top_piv = Vector(((smn.x + smx.x) * 0.5, (smn.y + smx.y) * 0.5, smx.z))
        wh_piv = obj_center(tyre)
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        main_g = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        oleo = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=main_g)
        piston = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=oleo)
        wheel = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=piston)
        tyre_hub = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wheel)
        repivot_and_parent(strut, top_piv, main_g)
        repivot_and_parent(tyre, wh_piv, tyre_hub)
        repivot_and_parent(hub, wh_piv, tyre_hub)

    tw_piv = obj_center(tailwheel_obj)
    tw_asm = empty_node("GearAssemblyTail", tw_piv, col_ext)
    tw_main = empty_node("GearTail", tw_piv, col_ext, parent=tw_asm)
    tw_wheel = empty_node("GearWheelTail", tw_piv, col_ext, parent=tw_main)
    tw_hub = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tw_wheel)
    repivot_and_parent(tailwheel_obj, tw_piv, tw_hub)

    # Cockpit & contract stubs
    empty_node("CockpitInterior", (0.0, 0.0, 0.0), col_cock)
    empty_node("CockpitStatic", (0.0, 0.0, 0.0), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 2.05, 0.15), col_ext)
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
    print(f"[hurricane-mk2b] tris={tris} min={tuple(round(x,3) for x in mn_all)} max={tuple(round(x,3) for x in mx_all)} size={tuple(round(mx_all[i]-mn_all[i],3) for i in range(3))}")


if __name__ == "__main__":
    main()
