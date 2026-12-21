"""Build the Supermarine Spitfire Mk IIa exterior from the CC BY 4.0 barking_dogo mesh.

Adapts `art/reference-models/spitfire-mk2a-barkingdogo/source/Sketchfab_2022_10_10_14_48_42.blend`
into the Iron Skies contract (+Y nose, +X starboard, +Z up, 11.23 m span,
starboard glycol radiator +X, port oil cooler -X), packs a 4K UV atlas, bakes
world pos/nrm/tag + Cycles AO, generates Battle of Britain 1940 P7350 / QV-K
4K PBR textures via `build_spitfire_mk2a_skin.py`, and exports
`game/assets/aircraft/spitfire-mk2a/model/spitfire-mk2a_lod0.glb`.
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
SRC_BLEND = os.path.join(
    ROOT, "art/reference-models/spitfire-mk2a-barkingdogo/source/Sketchfab_2022_10_10_14_48_42.blend"
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/spitfire-mk2a/model/spitfire-mk2a_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/spitfire-mk2a/spitfire-mk2a.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/spitfire-mk2a/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-spitfire-mk2a/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_spitfire_mk2a_skin.py")


def obj_center(o: bpy.types.Object) -> Vector:
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return sum(pts, Vector()) / len(pts)


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST") == "1"
    bpy.ops.wm.open_mainfile(filepath=SRC_BLEND)

    # Keep only Plane + GLASS meshes (strip third-party Cabin interior, lights, cameras)
    keep = []
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        mats = {m.name for m in o.data.materials if m}
        if "Plane" in mats or "GLASS" in mats:
            keep.append(o)
        else:
            bpy.data.objects.remove(o, do_unlink=True)

    # Measure raw span & main gear tyre center to align cleanly
    wing_raw = bpy.data.objects["Cube.003"]
    wmn, wmx = obj_bbox(wing_raw)
    span_raw = wmx.x - wmn.x
    scale = 11.23 / span_raw  # ~5.2872

    # Rotate 180 deg about Z (nose -Y -> +Y; raw -X starboard radiator -> +X starboard!)
    rot_z = Matrix.Rotation(math.pi, 4, "Z")
    # Align canopy windscreen front/top directly to spitfire-mk9 datum (Canopy y=[+0.30,+0.75], z=[+0.50,+0.95])
    # so both skin markings and build_spitfire_mk2a_cockpit.py BVH fit cleanly.
    wind_raw = bpy.data.objects["Circle.011"]
    wpts = [rot_z @ (wind_raw.matrix_world @ Vector(c)) * scale for c in wind_raw.bound_box]
    w_ymax = max(p.y for p in wpts)
    w_zmax = max(p.z for p in wpts)
    shift = Vector((0.0, 0.75 - w_ymax, 0.95 - w_zmax))
    xform = Matrix.Translation(shift) @ Matrix.Scale(scale, 4) @ rot_z

    # Unparent first and bake world transform into mesh data
    for o in keep:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(xform @ mw)
        o.data.update()
        o.data.materials.clear()
        set_smooth_shading(o)

    # Create target collections
    scene = bpy.context.scene
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    scene.collection.children.link(col_ext)
    scene.collection.children.link(col_cock)

    mats = create_common_materials(TEX_DIR, "spitfire_mk2a", load_airframe=False)

    # Classify parts by raw object names (verified against dump)
    fuselage = bpy.data.objects["Circle.003"]
    wing = bpy.data.objects["Cube.003"]
    spinner = bpy.data.objects["Circle"]
    prop_blades = bpy.data.objects["Cube.041"]
    fin_src = bpy.data.objects["Plane.003"]
    rudder_srcs = [bpy.data.objects.get(n) for n in ("Plane.007", "Cube.037")]
    stab_srcs = [bpy.data.objects.get(n) for n in ("Plane.002", "Plane.008")]
    elev_srcs = [bpy.data.objects.get(n) for n in ("Plane.005", "Plane.006", "Plane.009")]
    exhaust_srcs = [bpy.data.objects.get(n) for n in ("Cylinder.002", "Cylinder.003", "Cylinder.045")]
    # Radiators (verified: Cube.007/008/038 at +X starboard, Circle.020 at -X port oil cooler)
    under_coolers = [bpy.data.objects.get(n) for n in ("Cube.007", "Cube.008", "Cube.038", "Circle.020", "Cube.010")]
    # Landing gear (raw +X rotated to -X = L; raw -X rotated to +X = R)
    tyre_l_obj = bpy.data.objects["Cylinder.046"]
    hub_l_obj = bpy.data.objects["Cylinder.033"]
    strut_l_obj = bpy.data.objects["Cylinder.027"]
    door_l_obj = bpy.data.objects["Cube.004"]
    tyre_r_obj = bpy.data.objects["Cylinder.012"]
    hub_r_obj = bpy.data.objects["Cylinder.004"]
    strut_r_obj = bpy.data.objects["Cylinder.013"]
    door_r_obj = bpy.data.objects["Cube.022"]
    tailwheel_obj = bpy.data.objects["Cylinder.005"]
    # Glass & canopy frames
    hood_glass = bpy.data.objects["Circle.012"]
    wind_glass_srcs = [bpy.data.objects.get(n) for n in ("Circle.011", "Cube.018", "Circle.007")]
    canopy_frame_srcs = [bpy.data.objects.get(n) for n in ("Circle.013", "Circle.014", "Cube.005")]
    mast_obj = bpy.data.objects.get("Cube.015")
    wire_obj = bpy.data.objects.get("BezierCurve")
    wing_misc = [bpy.data.objects.get(n) for n in ("Cube.020", "Cube.025", "Cylinder.007")]

    used = {
        fuselage, wing, spinner, prop_blades, fin_src, hood_glass,
        tyre_l_obj, hub_l_obj, strut_l_obj, door_l_obj,
        tyre_r_obj, hub_r_obj, strut_r_obj, door_r_obj, tailwheel_obj,
        mast_obj, wire_obj,
    } | set(rudder_srcs) | set(stab_srcs) | set(elev_srcs) | set(exhaust_srcs) | set(under_coolers) | set(wind_glass_srcs) | set(canopy_frame_srcs) | set(wing_misc)
    extra_ext = [o for o in keep if o not in used]

    # Slice fuselage cleanly into Front / Center / Rear (matching spitfire-mk9 datum)
    f_front = slice_by_predicate(fuselage, "FuselageFront", lambda c: c.y >= 0.90, col_ext, keep_normals_from=fuselage)
    f_center = slice_by_predicate(fuselage, "FuselageCenter", lambda c: -0.80 <= c.y < 0.90, col_ext, keep_normals_from=fuselage)
    f_rear = slice_by_predicate(fuselage, "FuselageRear", lambda c: c.y < -0.80, col_ext, keep_normals_from=fuselage)
    bpy.data.objects.remove(fuselage, do_unlink=True)

    # Slice wing into static wing + AileronL/R + FlapL/R (exact measured elliptical TE curve)
    _TE_PTS = ((0.6, -0.30), (1.2, -0.21), (1.8, -0.16), (2.4, -0.12), (3.0, -0.03), (3.6, 0.14), (4.2, 0.33), (4.8, 0.46), (5.4, 0.88), (5.65, 1.25))

    def te_y(x_abs: float) -> float:
        if x_abs <= _TE_PTS[0][0]:
            return _TE_PTS[0][1]
        for (x0, y0), (x1, y1) in zip(_TE_PTS, _TE_PTS[1:]):
            if x_abs <= x1:
                t = (x_abs - x0) / (x1 - x0)
                return y0 + (y1 - y0) * t
        return _TE_PTS[-1][1]

    def is_aileron(c: Vector) -> bool:
        return abs(c.x) > 3.05 and abs(c.x) < 5.35 and c.y < te_y(abs(c.x)) + 0.32

    def is_flap(c: Vector) -> bool:
        return 0.65 < abs(c.x) <= 3.05 and c.y < te_y(abs(c.x)) + 0.28

    ail_l = slice_by_predicate(wing, "AileronL", lambda c: c.x < 0 and is_aileron(c), col_ext, keep_normals_from=wing)
    ail_r = slice_by_predicate(wing, "AileronR", lambda c: c.x > 0 and is_aileron(c), col_ext, keep_normals_from=wing)
    flp_l = slice_by_predicate(wing, "FlapL", lambda c: c.x < 0 and is_flap(c), col_ext, keep_normals_from=wing)
    flp_r = slice_by_predicate(wing, "FlapR", lambda c: c.x > 0 and is_flap(c), col_ext, keep_normals_from=wing)
    wing_main = slice_by_predicate(wing, "WingMain", lambda c: not (is_aileron(c) or is_flap(c)), col_ext, keep_normals_from=wing)
    bpy.data.objects.remove(wing, do_unlink=True)

    # Elevators split L/R
    elev_all = join_objects([o for o in elev_srcs if o], "ElevTmp", col_ext)
    elev_l = slice_by_predicate(elev_all, "ElevatorL", lambda c: c.x < 0.0, col_ext, keep_normals_from=elev_all)
    elev_r = slice_by_predicate(elev_all, "ElevatorR", lambda c: c.x >= 0.0, col_ext, keep_normals_from=elev_all)
    bpy.data.objects.remove(elev_all, do_unlink=True)

    rudder = join_objects([o for o in rudder_srcs if o], "Rudder", col_ext)
    stab = join_objects([o for o in stab_srcs if o], "Tailplane", col_ext)
    fin_obj = join_objects([fin_src], "Fin", col_ext)
    coolers_obj = join_objects([o for o in under_coolers if o], "UnderCoolers", col_ext)
    misc_airframe = join_objects([o for o in (wing_misc + [mast_obj] + extra_ext) if o], "ExtAirframeMisc", col_ext)
    ext_static = join_objects([wing_main, stab, coolers_obj, misc_airframe], "ExteriorStatic", col_ext)
    exhaust_obj = join_objects([o for o in exhaust_srcs if o], "Exhausts", col_ext)
    ext_hw = join_objects([o for o in [exhaust_obj, wire_obj] if o], "ExteriorHardware", col_ext)

    # Set part tags for 4K PBR synthesis (matching build_spitfire_mk2a_skin.py)
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ext_static, 1), (ail_l, 1), (ail_r, 1), (flp_l, 1), (flp_r, 1),
        (elev_l, 2), (elev_r, 2), (rudder, 2),
        (spinner, 3), (fin_obj, 7),
    ):
        set_tag_attribute(o, t)
    # Re-tag tailplane & coolers properly on ext_static (optional; fin_obj is already tag=7)
    painted = [f_front, f_center, f_rear, ext_static, fin_obj, ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder, spinner]

    # Join fin into ExteriorStatic? Keep fin_obj separate with tag=7 so fin flash paints cleanly!
    canopy_glass = join_objects([o for o in wind_glass_srcs if o], "Canopy", col_ext)
    canopy_hood_glass = join_objects([hood_glass], "CanopyHoodGlass", col_ext)
    canopy_frame_legacy = join_objects([o for o in canopy_frame_srcs if o], "CanopyFrameLegacy", col_ext)
    set_tag_attribute(canopy_frame_legacy, 4)
    painted.append(canopy_frame_legacy)

    # Pack shared UV atlas across all airframe parts
    pack_shared_uv_atlas(painted, margin=0.0025)

    # Bake 4K pos/nrm/tag + 2K AO and run skin synthesizer
    if not fast:
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "spitfire_mk2a", size=2048, ao_size=1024, ao_samples=32)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "spitfire_mk2a", load_airframe=True)

    # Apply materials
    for o in painted:
        apply_material(o, mats["airframe"])
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood_glass, mats["glass"])
    apply_material(prop_blades, mats["prop_blade"])
    apply_material(ext_hw, mats["hot_steel"])
    for o in (tyre_l_obj, tyre_r_obj):
        apply_material(o, mats["tyre"])
    for o in (hub_l_obj, hub_r_obj):
        apply_material(o, mats["metal_hub"])
    for o in (strut_l_obj, strut_r_obj, door_l_obj, door_r_obj):
        apply_material(o, mats["metal_strut"])
    apply_material(tailwheel_obj, mats["tyre"])

    # Contract empties & pivots
    def pivot_of(o: bpy.types.Object) -> Vector:
        mn, mx = obj_bbox(o)
        return (mn + mx) * 0.5

    sp_mn, sp_mx = obj_bbox(spinner)
    prop_pivot = Vector((0.0, (sp_mn.y + sp_mx.y) * 0.5, (sp_mn.z + sp_mx.z) * 0.5))
    prop_empty = empty_node("Propeller", prop_pivot, col_ext)
    spinner.name = "PropellerRoot"
    prop_blades.name = "PropellerBlades"
    repivot_and_parent(spinner, prop_pivot, prop_empty)
    repivot_and_parent(prop_blades, prop_pivot, prop_empty)

    # Control surfaces (hinged directly along leading edge at root, no temp empties)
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
    hood_piv = pivot_of(canopy_hood_glass)
    canopy_hood = empty_node("CanopyHood", hood_piv, col_ext)
    empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=canopy_hood)
    repivot_and_parent(canopy_hood_glass, hood_piv, canopy_hood)
    empty_node("WindscreenFrame", (0.0, 0.35, 0.65), col_ext)

    # Landing gear hierarchy
    for side, tyre, hub, strut, door in (
        ("L", tyre_l_obj, hub_l_obj, strut_l_obj, door_l_obj),
        ("R", tyre_r_obj, hub_r_obj, strut_r_obj, door_r_obj),
    ):
        smn, smx = obj_bbox(strut)
        top_piv = Vector(((smn.x + smx.x) * 0.5, (smn.y + smx.y) * 0.5, smx.z))
        wh_piv = pivot_of(tyre)
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        main_g = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        oleo = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=main_g)
        piston = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=oleo)
        wheel = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=piston)
        tyre_hub = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wheel)
        repivot_and_parent(strut, top_piv, main_g)
        repivot_and_parent(door, top_piv, main_g)
        repivot_and_parent(tyre, wh_piv, tyre_hub)
        repivot_and_parent(hub, wh_piv, tyre_hub)

    tw_piv = pivot_of(tailwheel_obj)
    tw_asm = empty_node("GearAssemblyTail", tw_piv, col_ext)
    tw_main = empty_node("GearTail", tw_piv, col_ext, parent=tw_asm)
    tw_wheel = empty_node("GearWheelTail", tw_piv, col_ext, parent=tw_main)
    tw_hub = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tw_wheel)
    repivot_and_parent(tailwheel_obj, tw_piv, tw_hub)

    # Cockpit & contract stubs
    empty_node("CockpitInterior", (0.0, 0.0, 0.0), col_cock)
    empty_node("CockpitStatic", (0.0, 0.0, 0.0), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 1.85, 0.05), col_ext)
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
    print(f"[spitfire-mk2a] tris={tris} bounds min={tuple(round(x,3) for x in mn_all)} max={tuple(round(x,3) for x in mx_all)} size={tuple(round(mx_all[i]-mn_all[i],3) for i in range(3))}")


if __name__ == "__main__":
    main()
