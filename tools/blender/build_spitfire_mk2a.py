"""Build the Supermarine Spitfire Mk IIa exterior from the CC BY 4.0 barking_dogo mesh.

Adapts `art/reference-models/spitfire-mk2a-barkingdogo/source/Sketchfab_2022_10_10_14_48_42.blend`
into the Iron Skies contract (+Y nose, +X starboard, +Z up, 11.23 m span,
starboard glycol radiator +X, port oil cooler -X), rebuilds exact straight-hinge
control surfaces (`AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Rudder`) via geometric
plane bisection (`hinged_surface.rebuild_trailing_surface` / `bmesh.ops.bisect_plane`)
with sealed coves and exact midspan hinge pivots, populates `CanopyHoodFrame` and
`WindscreenFrame`, packs a shared UV atlas, bakes world pos/nrm/tag + Cycles AO,
generates Battle of Britain 1940 P7350 / QV-K PBR textures via
`build_spitfire_mk2a_skin.py`, and exports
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
from hinged_surface import (  # noqa: E402
    chord_fraction_hinge,
    godot_axis,
    rebuild_trailing_surface,
)
from wave3_builder_lib import (  # noqa: E402
    add_fallback_floor,
    add_needle_stubs,
    apply_material,
    bake_buffers_and_ao,
    create_common_materials,
    duplicate_mesh,
    empty_node,
    export_aircraft_glb,
    join_objects,
    pack_shared_uv_atlas,
    parent_keep,
    repivot_and_parent,
    set_smooth_shading,
    set_tag_attribute,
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


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def bisect_slice(
    src: bpy.types.Object,
    name: str,
    planes: list[tuple[tuple[float, float, float], tuple[float, float, float]]],
    keep_fn,
    collection: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
    fill_cut: bool = False,
) -> bpy.types.Object:
    """Slice *src* cleanly along exact geometric planes using bmesh.ops.bisect_plane."""
    dup = duplicate_mesh(src, name, collection)
    mw = dup.matrix_world.copy()
    mwi = mw.inverted()
    bm = bmesh.new()
    bm.from_mesh(dup.data)
    bm.transform(mw)
    for plane_co, plane_no in planes:
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=plane_co,
            plane_no=plane_no,
            use_snap_center=False,
            clear_outer=False,
            clear_inner=False,
        )
    drop = [f for f in bm.faces if not keep_fn(f.calc_center_median())]
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    if fill_cut:
        open_edges = [e for e in bm.edges if e.is_boundary]
        if open_edges:
            bmesh.ops.holes_fill(bm, edges=open_edges, sides=0)
    bm.transform(mwi)
    bm.to_mesh(dup.data)
    bm.free()
    dup.data.update()

    if keep_normals_from is not None and len(dup.data.polygons) > 0:
        mod = dup.modifiers.new("SmoothSeam", "DATA_TRANSFER")
        mod.object = keep_normals_from
        mod.use_loop_data = True
        mod.data_types_loops = {"CUSTOM_NORMAL"}
        mod.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.select_all(action="DESELECT")
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return dup


def keep_large_components(obj: bpy.types.Object, min_faces: int = 50) -> None:
    """Strip small disconnected accessory islands from a mesh in place."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    visited = set()
    to_del = []
    for f in bm.faces:
        if f.index in visited:
            continue
        stack = [f]
        visited.add(f.index)
        comp = []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for v in cur.verts:
                for lf in v.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)
        if len(comp) < min_faces:
            to_del.extend(comp)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def add_hinge_nose_fairing(
    name: str,
    p0: Vector,
    p1: Vector,
    r0: float,
    r1: float,
    collection: bpy.types.Collection,
    segments: int = 14,
) -> bpy.types.Object:
    """Create a sealed circular hinge-nose cylinder along segment p0 -> p1."""
    bm = bmesh.new()
    axis = (p1 - p0).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(axis.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = axis.cross(ref).normalized()
    v = axis.cross(u).normalized()
    ring0 = []
    ring1 = []
    for i in range(segments):
        ang = math.tau * i / segments
        ca, sa = math.cos(ang), math.sin(ang)
        d = u * ca + v * sa
        ring0.append(bm.verts.new(p0 + d * r0))
        ring1.append(bm.verts.new(p1 + d * r1))
    for i in range(segments):
        ni = (i + 1) % segments
        bm.faces.new((ring0[i], ring0[ni], ring1[ni], ring1[i]))
    bm.faces.new(list(reversed(ring0)))
    bm.faces.new(ring1)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    set_smooth_shading(obj)
    return obj


def set_origin_at(obj: bpy.types.Object, pivot: Vector) -> None:
    """Place object origin exactly at world-space *pivot* with zero offset."""
    bpy.context.view_layer.update()
    obj.data.transform(obj.matrix_world)
    obj.data.transform(Matrix.Translation(-pivot))
    obj.data.update()
    obj.parent = None
    obj.matrix_world = Matrix.Translation(pivot)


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

    # Measure raw span & align canopy windscreen to spitfire-mk9 datum
    wing_raw = bpy.data.objects["Cube.003"]
    wmn, wmx = obj_bbox(wing_raw)
    span_raw = wmx.x - wmn.x
    scale = 11.23 / span_raw  # ~5.2872

    # Rotate 180 deg about Z (nose -Y -> +Y; raw -X starboard radiator -> +X starboard!)
    rot_z = Matrix.Rotation(math.pi, 4, "Z")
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
        for m in list(o.modifiers):
            if m.type == "NODES":
                o.modifiers.remove(m)
        set_smooth_shading(o)

    # Create target collections
    scene = bpy.context.scene
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    scene.collection.children.link(col_ext)
    scene.collection.children.link(col_cock)

    mats = create_common_materials(TEX_DIR, "spitfire_mk2a", load_airframe=False)

    # Classify parts by raw object names (verified directly from source .blend):
    # - Circle.003: Fuselage + integral vertical Fin (ending cleanly at sternpost y=-4.245, z<=1.442)
    # - Cube.003 + Cube.020: Elliptical wing + artist's original ailerons (|x|=2.813..4.864)
    # - Plane.003 + Plane.007 + Cube.037 + Cylinder.011: Full rounded Rudder + trim tab + linkage + tail nav light!
    # - Plane.002 + Plane.008: Horizontal Tailplane (straight TE at y=-4.101)
    # - Plane.005 + Plane.006 + Plane.009: Horn-balanced Elevators + trim tabs (straight spar LE at y=-4.101)
    # - Circle.012 + Circle.013: Sliding CanopyHoodGlass + CanopyHoodFrame
    # - Circle.011 + Cube.018 + Circle.007: Fixed windscreen + external armour + rear glazing (`Canopy`)
    # - Circle.014 + Cube.005: Fixed WindscreenFrame + canopy slide rails
    fuselage = bpy.data.objects["Circle.003"]
    wing = bpy.data.objects["Cube.003"]
    wing_ail_src = bpy.data.objects["Cube.020"]
    spinner = bpy.data.objects["Circle"]
    prop_blades = bpy.data.objects["Cube.041"]
    rudder_srcs = [bpy.data.objects.get(n) for n in ("Plane.003", "Plane.007", "Cube.037", "Cylinder.011")]
    stab_srcs = [bpy.data.objects.get(n) for n in ("Plane.002", "Plane.008")]
    elev_srcs = [bpy.data.objects.get(n) for n in ("Plane.005", "Plane.006", "Plane.009")]
    exhaust_srcs = [bpy.data.objects.get(n) for n in ("Cylinder.002", "Cylinder.003", "Cylinder.045")]
    under_coolers = [bpy.data.objects.get(n) for n in ("Cube.007", "Cube.008", "Cube.038", "Circle.020", "Cube.010")]
    tyre_l_obj = bpy.data.objects["Cylinder.046"]
    hub_l_obj = bpy.data.objects["Cylinder.033"]
    strut_l_obj = bpy.data.objects["Cylinder.027"]
    door_l_obj = bpy.data.objects["Cube.004"]
    tyre_r_obj = bpy.data.objects["Cylinder.012"]
    hub_r_obj = bpy.data.objects["Cylinder.004"]
    strut_r_obj = bpy.data.objects["Cylinder.013"]
    door_r_obj = bpy.data.objects["Cube.022"]
    tailwheel_obj = bpy.data.objects["Cylinder.005"]
    hood_glass = bpy.data.objects["Circle.012"]
    hood_frame_src = bpy.data.objects["Circle.013"]
    wind_glass_srcs = [bpy.data.objects.get(n) for n in ("Circle.011", "Cube.018", "Circle.007")]
    wind_frame_srcs = [bpy.data.objects.get(n) for n in ("Circle.014", "Cube.005")]
    mast_obj = bpy.data.objects.get("Cube.015")
    wire_obj = bpy.data.objects.get("BezierCurve")
    wing_misc = [bpy.data.objects.get(n) for n in ("Cube.025", "Cylinder.007")]

    used = (
        {
            fuselage, wing, wing_ail_src, spinner, prop_blades, hood_glass, hood_frame_src,
            tyre_l_obj, hub_l_obj, strut_l_obj, door_l_obj,
            tyre_r_obj, hub_r_obj, strut_r_obj, door_r_obj, tailwheel_obj,
            mast_obj, wire_obj,
        }
        | set(rudder_srcs)
        | set(stab_srcs)
        | set(elev_srcs)
        | set(exhaust_srcs)
        | set(under_coolers)
        | set(wind_glass_srcs)
        | set(wind_frame_srcs)
        | set(wing_misc)
    )
    extra_ext = [o for o in keep if o not in used]

    # 1. Clean geometric plane-bisected Fuselage (Front / Center / Rear) + separate Fin (tag=7)
    fuse_planes = [((0.0, 0.90, 0.0), (0.0, 1.0, 0.0)), ((0.0, -0.80, 0.0), (0.0, 1.0, 0.0))]
    f_front = bisect_slice(fuselage, "FuselageFront", fuse_planes, lambda c: c.y >= 0.90, col_ext, keep_normals_from=fuselage)
    f_center = bisect_slice(fuselage, "FuselageCenter", fuse_planes, lambda c: -0.80 <= c.y < 0.90, col_ext, keep_normals_from=fuselage)

    fin_planes = [
        ((0.0, -0.80, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, -3.20, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, 0.0, 0.56), (0.0, 0.0, 1.0)),
    ]
    is_fin = lambda c: c.y < -3.20 and c.z >= 0.56
    fin_obj = bisect_slice(fuselage, "Fin", fin_planes, is_fin, col_ext, keep_normals_from=fuselage)
    f_rear = bisect_slice(fuselage, "FuselageRear", fin_planes, lambda c: c.y < -0.80 and not is_fin(c), col_ext, keep_normals_from=fuselage)
    bpy.data.objects.remove(fuselage, do_unlink=True)

    # 2. Merge uncut elliptical wing (Cube.003 + Cube.020 airfoil shells) -> exact rebuild_trailing_surface
    keep_large_components(wing_ail_src, min_faces=50)
    wing_main = join_objects([wing, wing_ail_src], "WingMain", col_ext)
    # Remove any coincident seam vertices between Cube.003 and Cube.020 so the wing skin is continuous
    bm_w = bmesh.new()
    bm_w.from_mesh(wing_main.data)
    bmesh.ops.remove_doubles(bm_w, verts=bm_w.verts, dist=0.004)
    bm_w.to_mesh(wing_main.data)
    bm_w.free()
    wing_main.data.update()
    set_smooth_shading(wing_main)

    # Undecimated uncut envelope copy for vertical ray sampling
    wing_env = duplicate_mesh(wing_main, "WingEnvelopeTmp", col_ext)

    cove_objs: list[bpy.types.Object] = []
    kin_report: dict[str, dict] = {}

    # Full 2.15 m elliptical Frise AileronL/R (|x| = 3.05..5.20 m) + sealed coves
    ail_objs: dict[str, bpy.types.Object] = {}
    for sfx, side in (("L", -1.0), ("R", 1.0)):
        h_root_y, h_tip_y = chord_fraction_hinge([wing_env], side, 3.05, 5.20, 0.78, y_probe=1.25)
        res = rebuild_trailing_surface(
            f"Aileron{sfx}",
            side,
            3.05,
            5.20,
            h_root_y,
            h_tip_y,
            [wing_main],
            [wing_env],
            col_ext,
            mats["airframe"],
            cove_name=f"WingCoveAil{sfx}",
            gap=0.008,
            end_gap=0.010,
            n_span=18,
            n_chord=10,
            envelope_min_nz=0.25,
        )
        ail_objs[sfx] = res.obj
        cove_objs.append(res.cove)
        kin_report[f"Aileron{sfx}"] = {
            "godot_axis": godot_axis(res.axis),
            "pivot_blender": [round(v, 4) for v in res.pivot],
            "pivot_godot": [round(res.pivot.x, 4), round(res.pivot.z, 4), round(-res.pivot.y, 4)],
        }

    # Split trailing-edge FlapL/R (|x| = 0.65..3.02 m) + sealed coves
    flp_objs: dict[str, bpy.types.Object] = {}
    for sfx, side in (("L", -1.0), ("R", 1.0)):
        h_root_y, h_tip_y = chord_fraction_hinge([wing_env], side, 0.65, 3.02, 0.85, y_probe=1.00)
        res = rebuild_trailing_surface(
            f"Flap{sfx}",
            side,
            0.65,
            3.02,
            h_root_y,
            h_tip_y,
            [wing_main],
            [wing_env],
            col_ext,
            mats["airframe"],
            cove_name=f"WingCoveFlap{sfx}",
            gap=0.008,
            end_gap=0.010,
            n_span=16,
            n_chord=8,
            envelope_min_nz=0.25,
        )
        flp_objs[sfx] = res.obj
        cove_objs.append(res.cove)
        kin_report[f"Flap{sfx}"] = {
            "godot_axis": godot_axis(res.axis),
            "pivot_blender": [round(v, 4) for v in res.pivot],
            "pivot_godot": [round(res.pivot.x, 4), round(res.pivot.z, 4), round(-res.pivot.y, 4)],
        }

    bpy.data.objects.remove(wing_env, do_unlink=True)
    ail_l, ail_r = ail_objs["L"], ail_objs["R"]
    flp_l, flp_r = flp_objs["L"], flp_objs["R"]

    # 3. Cleanly bisected Elevators (straight spar hinge at y=-4.101, z=0.522, NOT horn tip!)
    elev_all = join_objects([o for o in elev_srcs if o], "ElevTmp", col_ext)
    elev_l = bisect_slice(elev_all, "ElevatorL", [((0.0, 0.0, 0.0), (1.0, 0.0, 0.0))], lambda c: c.x < 0.0, col_ext, keep_normals_from=elev_all, fill_cut=True)
    elev_r = bisect_slice(elev_all, "ElevatorR", [((0.0, 0.0, 0.0), (1.0, 0.0, 0.0))], lambda c: c.x >= 0.0, col_ext, keep_normals_from=elev_all, fill_cut=True)
    bpy.data.objects.remove(elev_all, do_unlink=True)

    # Measure exact straight spar hinge line from inboard LE (|x| in [0.20, 1.20])
    for sfx, side, el_obj in (("L", -1.0, elev_l), ("R", 1.0, elev_r)):
        inb_vs = [v.co for v in el_obj.data.vertices if 0.20 <= abs(v.co.x) <= 1.20]
        y_hinge = max(v.y for v in inb_vs)
        le_vs = [v for v in inb_vs if v.y >= y_hinge - 0.025]
        z_hinge = sum(v.z for v in le_vs) / max(1, len(le_vs))
        r_nose = max(0.024, 0.45 * (max(v.z for v in le_vs) - min(v.z for v in le_vs)))
        # Add circular spar hinge nose fairing along the straight spar span (|x| = 0.14..1.24)
        nose = add_hinge_nose_fairing(
            f"ElevNose{sfx}",
            Vector((side * 0.14, y_hinge, z_hinge)),
            Vector((side * 1.24, y_hinge, z_hinge)),
            r_nose * 0.94,
            r_nose * 0.84,
            col_ext,
        )
        el_joined = join_objects([el_obj, nose], f"Elevator{sfx}", col_ext)
        if sfx == "L":
            elev_l = el_joined
        else:
            elev_r = el_joined
        mn_e, mx_e = obj_bbox(el_joined)
        piv_e = Vector((0.5 * (mn_e.x + mx_e.x), y_hinge, z_hinge))
        set_origin_at(el_joined, piv_e)
        kin_report[f"Elevator{sfx}"] = {
            "godot_axis": (1.0, 0.0, 0.0),
            "pivot_blender": [round(v, 4) for v in piv_e],
            "pivot_godot": [round(piv_e.x, 4), round(piv_e.z, 4), round(-piv_e.y, 4)],
        }

    # 4. Full rounded Rudder (Plane.003 + Plane.007 + Cube.037 + Cylinder.011) pivoted on vertical sternpost
    rudder_raw = join_objects([o for o in rudder_srcs if o], "RudderRaw", col_ext)
    # Measure exact vertical sternpost (below top horn balance z in [0.15, 1.32])
    post_vs = [v.co for v in rudder_raw.data.vertices if 0.15 <= v.co.z <= 1.32]
    rud_hinge_y = max(v.y for v in post_vs)
    rud_mn, rud_mx = obj_bbox(rudder_raw)
    rud_z_mid = 0.5 * (rud_mn.z + rud_mx.z)
    # Add sealed circular vertical rudder post fairing so deflecting +-28 deg never shows a gap
    rud_nose = add_hinge_nose_fairing(
        "RudderNose",
        Vector((0.0, rud_hinge_y, 0.06)),
        Vector((0.0, rud_hinge_y, 1.42)),
        0.030,
        0.020,
        col_ext,
    )
    rudder = join_objects([rudder_raw, rud_nose], "Rudder", col_ext)
    rud_piv = Vector((0.0, rud_hinge_y, rud_z_mid))
    set_origin_at(rudder, rud_piv)
    kin_report["Rudder"] = {
        "godot_axis": (0.0, 1.0, 0.0),
        "pivot_blender": [round(v, 4) for v in rud_piv],
        "pivot_godot": [round(rud_piv.x, 4), round(rud_piv.z, 4), round(-rud_piv.y, 4)],
    }

    print("[spitfire-mk2a] calibrated hinges:", kin_report)

    stab = join_objects([o for o in stab_srcs if o], "Tailplane", col_ext)
    coolers_obj = join_objects([o for o in under_coolers if o], "UnderCoolers", col_ext)
    misc_airframe = join_objects([o for o in (wing_misc + [mast_obj] + extra_ext) if o], "ExtAirframeMisc", col_ext)
    ext_static = join_objects([wing_main] + cove_objs + [stab, coolers_obj, misc_airframe], "ExteriorStatic", col_ext)
    exhaust_obj = join_objects([o for o in exhaust_srcs if o], "Exhausts", col_ext)
    ext_hw = join_objects([o for o in [exhaust_obj, wire_obj] if o], "ExteriorHardware", col_ext)

    # Canopy glass & frames (populated CanopyHoodFrame + WindscreenFrame, parented under Canopy!)
    canopy_glass = join_objects([o for o in wind_glass_srcs if o], "Canopy", col_ext)
    canopy_hood_glass = join_objects([hood_glass], "CanopyHoodGlass", col_ext)
    canopy_hood_frame = join_objects([hood_frame_src], "CanopyHoodFrame", col_ext)
    windscreen_frame = join_objects([o for o in wind_frame_srcs if o], "WindscreenFrame", col_ext)

    # Set part tags for 4K PBR synthesis (matching build_spitfire_mk2a_skin.py)
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ext_static, 1), (ail_l, 1), (ail_r, 1), (flp_l, 1), (flp_r, 1),
        (elev_l, 2), (elev_r, 2), (rudder, 2),
        (spinner, 3),
        (canopy_hood_frame, 4), (windscreen_frame, 4),
        (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder,
        spinner, canopy_hood_frame, windscreen_frame,
    ]

    # Triangulate any n-gons (>4 verts) from plane cuts / end-caps so glTF computes clean tangents
    for o in painted:
        bm_t = bmesh.new()
        bm_t.from_mesh(o.data)
        ngons = [f for f in bm_t.faces if len(f.verts) > 4]
        if ngons:
            bmesh.ops.triangulate(bm_t, faces=ngons)
            bm_t.to_mesh(o.data)
            o.data.update()
        bm_t.free()

    # Pack shared UV atlas across all airframe parts
    pack_shared_uv_atlas(painted, margin=0.0025)

    # Bake pos/nrm/tag + AO and run skin synthesizer
    if not fast:
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "spitfire_mk2a", size=2048, ao_size=1024, ao_samples=32)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "spitfire_mk2a", load_airframe=True)
    elif os.path.exists(os.path.join(TEX_DIR, "spitfire_mk2a_paint_albedo.png")):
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

    # Canopy hierarchy: parent WindscreenFrame and CanopyHood (with CanopyHoodGlass + CanopyHoodFrame)
    # under Canopy so sliding hood moves glass + framing together AND hiding Canopy in cockpit view
    # cleanly hides all exterior glazing & framing!
    repivot_and_parent(windscreen_frame, Vector((0.0, 0.0, 0.0)), canopy_glass)
    hood_piv = pivot_of(canopy_hood_glass)
    canopy_hood = empty_node("CanopyHood", hood_piv, col_ext, parent=canopy_glass)
    repivot_and_parent(canopy_hood_glass, hood_piv, canopy_hood)
    repivot_and_parent(canopy_hood_frame, hood_piv, canopy_hood)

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

    # Cockpit & contract stubs (parent fallback floor & needle stubs under CockpitInterior
    # so they hide cleanly when hero cockpit view is active)
    cock_root = empty_node("CockpitInterior", (0.0, 0.0, 0.0), col_cock)
    empty_node("CockpitStatic", (0.0, 0.0, 0.0), col_cock, parent=cock_root)
    empty_node("DamageSmokeAnchor", (0.0, 1.85, 0.05), col_ext)
    fb_floor = add_fallback_floor(col_cock, mats)
    parent_keep(fb_floor, cock_root)
    add_needle_stubs(col_cock, mats, origin=(0.0, 0.45, -0.20))
    for o in list(col_cock.objects):
        if o.name.startswith("Needle"):
            parent_keep(o, cock_root)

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
