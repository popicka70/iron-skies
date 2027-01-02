"""Build the photoreal Fiat CR.42 Falco (`cr42`) exterior from vetted CC0 1.0 mgg8 GLB.

Adapts the unpacked CC0 1.0 Public Domain donor ("Fiat CR.42 Falco" by mgg8 /
airmuseums.co.uk, Sketchfab `92016bf987b94d7e996899153012bdf8`, SHA-256
`26656faacbf7a937`, unpacked locally via `@gltf-transform/cli` outside Git) into
the Iron Skies Blender datum (+Y nose, +X starboard, +Z up, CoG at origin, thrust
axis Z = 0.000 m, exact 9.700 m upper / 6.500 m lower sesquiplane span x 8.270 m
length):

- Unconditionally strips 100% of bundled source materials, embedded WebP/PNG
  textures, source UVs, ALL 4x floating 3D fascist fasces wing roundels & bars,
  fuselage circular discs, fuselage "13"/"95" codes & crests, fin Savoy cross +
  royal crown, raw donor wheels, and donor low-poly cockpit interior junk via
  strict mechanical-island whitelisting.
- Levels from ground stance (`Rz(180 deg)` then `Rx(-13.4074 deg)`), shifts CoG
  to origin with thrust axis `Z = 0.000 m`, normalizing span to exact 9.700 m
  (`scale_x = 0.999588`) and length 8.270 m.
- Combines front silver (`prop_blade_0`) and rear matte-black (`cabane_2.0_1`)
  blade halves into solid two-sided 3-blade Fiat-Hamilton propeller (`Propeller` ->
  `Spinner` + `PropellerBlades`) rescaled radially to exact 2.900 m diameter
  (`R = 1.450 m`).
- Retains the bumped Fiat A.74 RC.38 14-cylinder twin-row radial cowling with all
  28 rocker-box blisters, internal 14-cyl radial engine & cooling fins, twin lower
  exhaust collector pipes, twin synchronized 12.7 mm Breda-SAFAT upper-cowling gun
  troughs & barrels, rigid alloy Warren-truss interplane & cabane struts, tailplane
  under-bracing V-struts, fixed main wheel spats + trouser leg fairings + tailwheel
  spat (`ExteriorStatic`, tag 6), starboard pitot, and nav lights.
- Slices watertight `FuselageFront`/`FuselageCenter`/`FuselageRear` cleanly
  enclosing the open cockpit, builds plane-bisected zero-pivot upper-wing
  `AileronL/R`, `ElevatorL/R`, and continuous `Fin` + vertical-sternpost `Rudder`
  (`Pivot = Vec3F.Zero`), plus zero-deflection `FlapL/R` contract empties (CR.42
  had no landing flaps).
- Stage 1 placeholder fixed undercarriage (`GearMainL/R`, `GearTail`) is replaced
  cleanly by Stage 2 `art/aircraft/cr42/gear.toml` + `tools/blender/build_gear.py`
  (ADR-0065).
- Packs unified 4K `UVMap`, bakes world pos/nrm/tag + Cycles AO, synthesizes 100%
  original Protected ADR-0015 Regia Aeronautica 3-tone mottled 4K PBR skin (zero
  prohibited emblems, unmarked rear fuselage for ADR-0073 modular liveries), runs
  `skin_closure.close_skin()`, saves `art/aircraft/cr42/cr42.blend`, and exports
  `game/assets/aircraft/cr42/model/cr42_lod0.glb`.

Copyright (c) Iron Skies contributors. All rights reserved (Protected — ADR-0015).
"""

from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import (  # noqa: E402
    box,
    cylinder,
    cylinder_between,
)
from hinged_surface import (  # noqa: E402
    chord_fraction_hinge,
    godot_axis,
    rebuild_trailing_surface,
)
from skin_closure import close_skin  # noqa: E402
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
    make_material,
    pack_shared_uv_atlas,
    repivot_and_parent,
    set_smooth_shading,
    set_tag_attribute,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
XDG_CACHE = os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))
DEFAULT_SRC_GLB = os.path.join(
    XDG_CACHE, "iron-skies", "sketchfab-ww2-airwar-20270102", "unpacked", "cr42_unpacked.glb"
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/cr42/model/cr42_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/cr42/cr42.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/cr42/model/textures")
CACHE_DIR = os.path.join(XDG_CACHE, "iron-skies", "cr42", "skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_cr42_skin.py")

# Exact donor leveling & CoG alignment (thrust axis Z = 0.000 m, span = 9.700 m, length = 8.270 m)
LEVEL_PITCH_DEG = 13.4074
Y_COG_SHIFT = 2.2200
Z_COG_SHIFT = 1.1580
SCALE_X = 9.700 / 9.704  # 0.999588 -> exact 9.700 m published upper wingspan

# Published Fiat-Hamilton 3-blade constant-speed propeller diameter = 2.900 m (R = 1.450 m)
PROP_TARGET_RADIUS_M = 1.450

# Fuselage cockpit slice stations & vertical rudder sternpost (final Blender coords)
FUSE_CUT_FWD_Y = -0.920   # Ahead of windscreen foot (-0.954)
FUSE_CUT_AFT_Y = -1.920   # Behind open cockpit coaming rim (-1.852)
RUDDER_HINGE_Y = -5.160   # Vertical rudder sternpost (donor fin/rudder seam)

# Authoritative hero pilot eye datum (Blender frame: +X right, +Y nose, +Z up)
PILOT_EYE_BLENDER = (0.000, -1.560, 0.873)


def obj_bbox(o: bpy.types.Object | None) -> tuple[Vector, Vector]:
    if o is None or o.type != "MESH" or len(o.data.vertices) == 0:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def ensure_box_uvs(obj: bpy.types.Object | None) -> None:
    if obj is None or obj.type != "MESH" or not obj.data.polygons:
        return
    while len(obj.data.uv_layers) > 1:
        obj.data.uv_layers.remove(obj.data.uv_layers[-1])
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    else:
        obj.data.uv_layers[0].name = "UVMap"
    obj.data.uv_layers.active_index = 0
    uv_layer = obj.data.uv_layers[0].data
    verts = obj.data.vertices
    loops = obj.data.loops
    for poly in obj.data.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            v = verts[loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv_layer[li].uv = (v.x * 0.5 + 0.5, v.y * 0.5 + 0.5)
            elif ax >= ay:
                uv_layer[li].uv = (v.y * 0.5 + 0.5, v.z * 0.5 + 0.5)
            else:
                uv_layer[li].uv = (v.x * 0.5 + 0.5, v.z * 0.5 + 0.5)


def decimate(o: bpy.types.Object | None, ratio: float) -> None:
    if o is None or o.type != "MESH" or len(o.data.polygons) < 40 or ratio >= 0.99:
        return
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Dec", "DECIMATE")
    mod.ratio = ratio
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


def separate_welded_islands(
    src: bpy.types.Object,
    col: bpy.types.Collection,
    weld_dist: float = 0.001,
    prefix: str = "Isl",
) -> list[bpy.types.Object]:
    bm = bmesh.new()
    bm.from_mesh(src.data)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.faces.ensure_lookup_table()
    seen: set[bmesh.types.BMFace] = set()
    objs: list[bpy.types.Object] = []
    idx = 0
    for f in bm.faces:
        if f in seen:
            continue
        st = [f]
        seen.add(f)
        comp = []
        while st:
            cur = st.pop()
            comp.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if lf not in seen:
                        seen.add(lf)
                        st.append(lf)
        vmap: dict[int, int] = {}
        verts = []
        faces = []
        for fc in comp:
            fidx = []
            for v in fc.verts:
                vi = vmap.get(v.index)
                if vi is None:
                    vi = len(verts)
                    vmap[v.index] = vi
                    verts.append(tuple(v.co))
                fidx.append(vi)
            faces.append(tuple(fidx))
        me = bpy.data.meshes.new(f"{prefix}_{idx:03d}")
        me.from_pydata(verts, [], faces)
        me.update()
        obj = bpy.data.objects.new(f"{prefix}_{idx:03d}", me)
        col.objects.link(obj)
        set_smooth_shading(obj)
        objs.append(obj)
        idx += 1
    bm.free()
    return objs


def weld_and_orient(o: bpy.types.Object, dist: float = 0.0012, check_volume: bool = True) -> None:
    if o is None or o.type != "MESH" or len(o.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-9], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    if check_volume:
        visited = set()
        for f0 in bm.faces:
            if f0.index in visited:
                continue
            comp = []
            stack = [f0]
            visited.add(f0.index)
            while stack:
                f = stack.pop()
                comp.append(f)
                for e in f.edges:
                    for nf in e.link_faces:
                        if nf.index not in visited:
                            visited.add(nf.index)
                            stack.append(nf)
            if len(comp) >= 12 and all(len(e.link_faces) == 2 for f in comp for e in f.edges):
                vol = 0.0
                for f in comp:
                    v0 = f.verts[0].co
                    for k in range(1, len(f.verts) - 1):
                        vol += v0.dot(f.verts[k].co.cross(f.verts[k + 1].co))
                if vol < -1e-6:
                    bmesh.ops.reverse_faces(bm, faces=comp)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    set_smooth_shading(o)


def orient_airframe_outward(obj: bpy.types.Object) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bm.normal_update()
    visited: set[int] = set()
    for f0 in bm.faces:
        if f0.index in visited:
            continue
        comp = []
        st = [f0]
        visited.add(f0.index)
        while st:
            f = st.pop()
            comp.append(f)
            for e in f.edges:
                for nf in e.link_faces:
                    if nf.index not in visited:
                        visited.add(nf.index)
                        st.append(nf)
        xs = [f.calc_center_median().x for f in comp]
        ys = [f.calc_center_median().y for f in comp]
        zs = [f.calc_center_median().z for f in comp]
        cx = 0.5 * (min(xs) + max(xs))
        cy = 0.5 * (min(ys) + max(ys))
        cz = 0.5 * (min(zs) + max(zs))
        score = 0.0
        for f in comp:
            c = f.calc_center_median()
            if abs(c.x) > 0.65 and abs(c.z - (-1.40)) > 0.45:
                ref = Vector((c.x, cy, cz))
            elif c.y < -4.0 and c.z > 0.30:
                ref = Vector((0.0, c.y, c.z))
            elif c.z < -0.80:
                ref = Vector((cx, cy, cz))
            else:
                ref = Vector((0.0, c.y, 0.02))
            score += (c - ref).dot(f.normal) * f.calc_area()
        if score < 0.0:
            bmesh.ops.reverse_faces(bm, faces=comp)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    set_smooth_shading(obj)


def bisect_plane_split(
    src: bpy.types.Object,
    plane_co: Vector,
    plane_no: Vector,
    name_pos: str,
    name_neg: str,
    col: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    pos_obj = duplicate_mesh(src, name_pos, col)
    neg_obj = duplicate_mesh(src, name_neg, col)
    for obj, clear_inner, clear_outer in ((pos_obj, True, False), (neg_obj, False, True)):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, dist=1e-4,
            plane_co=plane_co, plane_no=plane_no,
            clear_inner=clear_inner, clear_outer=clear_outer,
            use_snap_center=False,
        )
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        degen = [f for f in bm.faces if f.calc_area() < 1e-7]
        if degen:
            bmesh.ops.delete(bm, geom=degen, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        set_smooth_shading(obj)
        if keep_normals_from is not None and len(obj.data.polygons) > 0:
            mod = obj.modifiers.new("SmoothSeam", "DATA_TRANSFER")
            mod.object = keep_normals_from
            mod.use_loop_data = True
            mod.data_types_loops = {"CUSTOM_NORMAL"}
            mod.loop_mapping = "POLYINTERP_NEAREST"
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=mod.name)
    return pos_obj, neg_obj


def orient_windscreen_outward(obj: bpy.types.Object) -> None:
    """Keep single outward-facing wrap windscreen sheet (forward + outward normal)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    ref = Vector((0.0, -1.42, 0.72))
    # Deduplicate if double-walled by keeping faces pointing away from pilot ref
    pos_faces = [f for f in bm.faces if (f.calc_center_median() - ref).dot(f.normal) >= 0.0]
    neg_faces = [f for f in bm.faces if (f.calc_center_median() - ref).dot(f.normal) < 0.0]
    if len(pos_faces) > 20 and len(neg_faces) > 20:
        bmesh.ops.delete(bm, geom=neg_faces, context="FACES")
    elif len(neg_faces) > len(pos_faces):
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    set_smooth_shading(obj)


def build_stage1_fixed_spatted_gear(mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> None:
    """Build Stage 1 placeholder fixed spatted undercarriage (replaced by Stage 2 art/aircraft/cr42/gear.toml)."""
    tyre_r = 0.309
    tyre_w = 0.150
    wh_y = 0.571
    wh_z = -1.502  # bottom z = -1.811 m (matches leveled donor tyre bottom -1.807 m)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        wh_x = sgn * 0.950 * SCALE_X
        top_piv = Vector((wh_x * 0.78, 0.320, -0.350))
        wh_piv = Vector((wh_x, wh_y, wh_z))
        strut = cylinder_between(f"GearStrut_{side}", top_piv, Vector((wh_x, wh_y, wh_z + 0.06)), 0.024, col, vertices=12)
        tyre = cylinder(f"GearTyreMesh_{side}", wh_piv, tyre_r, tyre_w, col, axis=(1, 0, 0), vertices=24)
        hub = cylinder(f"GearHubMesh_{side}", wh_piv, 0.150, tyre_w + 0.008, col, axis=(1, 0, 0), vertices=18)
        apply_material(strut, mats["metal_strut"])
        apply_material(tyre, mats["tyre"])
        apply_material(hub, mats["metal_hub"])
        for o in (strut, tyre, hub):
            set_smooth_shading(o)
            ensure_box_uvs(o)
        asm = empty_node(f"GearAssembly{side}", top_piv, col)
        gm = empty_node(f"GearMain{side}", top_piv, col, parent=asm)
        ol = empty_node(f"GearOleo{side}", Vector((wh_x, wh_y, -1.160)), col, parent=gm)
        wh = empty_node(f"GearWheel{side}", wh_piv, col, parent=ol)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col, parent=wh)
        repivot_and_parent(strut, top_piv, gm)
        repivot_and_parent(tyre, wh_piv, th)
        repivot_and_parent(hub, wh_piv, th)

    tw_piv = Vector((0.0, -5.544, -0.255))
    tw_top = Vector((0.0, -5.500, -0.080))
    tw_fork = cylinder_between("GearTailFork", tw_top, tw_piv, 0.016, col, vertices=10)
    tw_tyre = cylinder("GearWheelTail_tyre", tw_piv, 0.100, 0.060, col, axis=(1, 0, 0), vertices=20)
    tw_hub = cylinder("GearWheelTail_hub", tw_piv, 0.045, 0.066, col, axis=(1, 0, 0), vertices=16)
    apply_material(tw_fork, mats["metal_strut"])
    apply_material(tw_tyre, mats["tyre"])
    apply_material(tw_hub, mats["metal_hub"])
    for o in (tw_fork, tw_tyre, tw_hub):
        set_smooth_shading(o)
        ensure_box_uvs(o)
    gt = empty_node("GearTail", tw_top, col)
    repivot_and_parent(tw_fork, tw_top, gt)
    repivot_and_parent(tw_tyre, tw_piv, gt)
    repivot_and_parent(tw_hub, tw_piv, gt)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", default=DEFAULT_SRC_GLB)
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--reuse-bake", action="store_true", help="Reuse cached 4K bake buffers & textures if present")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    fast = args.fast or os.environ.get("AIRCRAFT_FAST", "0") == "1"
    reuse_bake = args.reuse_bake

    src_glb = os.path.abspath(os.path.expanduser(args.src))
    if not os.path.exists(src_glb):
        raise FileNotFoundError(f"Missing unpacked CR.42 donor GLB: {src_glb}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_tmp = bpy.data.collections.new("Tmp")
    for c in (col_ext, col_cock, col_tmp):
        bpy.context.scene.collection.children.link(c)

    bpy.ops.import_scene.gltf(filepath=src_glb)

    # Clean-room strip: unconditionally purge 100% of donor materials and images immediately
    for img in list(bpy.data.images):
        bpy.data.images.remove(img, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)

    # Align to Iron Skies Blender flight datum (+Y nose, +X stbd, +Z up, CoG at origin, thrust Z = 0)
    M_level = Matrix.Rotation(math.radians(-LEVEL_PITCH_DEG), 4, "X") @ Matrix.Rotation(math.radians(180.0), 4, "Z")
    M_scale = Matrix.Diagonal((SCALE_X, 1.0, 1.0, 1.0))
    M_final = M_scale @ Matrix.Translation((0.0, -Y_COG_SHIFT, -Z_COG_SHIFT)) @ M_level

    named: dict[str, bpy.types.Object] = {}
    for o in list(bpy.context.scene.objects):
        if o.type == "MESH":
            o.data.materials.clear()
            while o.data.uv_layers:
                o.data.uv_layers.remove(o.data.uv_layers[0])
            o.data.transform(M_final @ o.matrix_world)
            o.parent = None
            o.matrix_world = Matrix.Identity(4)
            o.data.update()
            for c in list(o.users_collection):
                c.objects.unlink(o)
            col_tmp.objects.link(o)
            named[o.name] = o
        else:
            bpy.data.objects.remove(o, do_unlink=True)

    # -----------------------------------------------------------------------
    # 1. Classify painted airframe parts from `elevator`, `fin`, `cowl_blister_0.8_0`,
    #    `aileron` (upper wing), and `wing_lower` (lower sesquiplane wing)
    # -----------------------------------------------------------------------
    fuse_parts: list[bpy.types.Object] = []
    hstab_parts: list[bpy.types.Object] = []
    fin_parts: list[bpy.types.Object] = []
    spat_parts: list[bpy.types.Object] = []

    for src_name in ("elevator", "fin"):
        for isl in separate_welded_islands(named[src_name], col_tmp, weld_dist=0.001, prefix=src_name[:3]):
            mn, mx = obj_bbox(isl)
            ctr = 0.5 * (mn + mx)
            sz = mx - mn
            nf = len(isl.data.polygons)
            if nf < 10:
                bpy.data.objects.remove(isl, do_unlink=True)
                continue
            # Main wheel spats (|x| ~ 0.80..1.11, z < -1.0) & leg trousers (|x| ~ 0.65..0.99, z in [-1.15, -0.25])
            if 0.60 < abs(ctr.x) < 1.15 and ctr.y > -0.30 and ctr.z < -0.50:
                spat_parts.append(isl)
                continue
            # Tailwheel spat (|x| < 0.12, y < -5.1, z < -0.05)
            if abs(ctr.x) < 0.12 and ctr.y < -5.10 and ctr.z < -0.05:
                spat_parts.append(isl)
                continue
            # Vertical fin & rudder (|x| < 0.08, y < -4.0, z > 0.35)
            if abs(ctr.x) < 0.08 and ctr.y < -4.00 and ctr.z > 0.35 and sz.z > 0.90:
                fin_parts.append(isl)
                continue
            # Horizontal tailplane & elevators (y < -4.2, z in [0.10, 0.35], sz.x > 1.2)
            if ctr.y < -4.20 and 0.10 < ctr.z < 0.35 and sz.x > 1.20:
                hstab_parts.append(isl)
                continue
            # Main fuselage, headrest fairing, and lower wing-root fillets
            fuse_parts.append(isl)

    # Bumped Fiat A.74 radial cowling + 28 rocker-box blisters + spinner from `cowl_blister_0.8_0`
    cowl_islands = separate_welded_islands(named["cowl_blister_0.8_0"], col_tmp, weld_dist=0.001, prefix="Cowl")
    spinner_parts: list[bpy.types.Object] = []
    cowl_parts: list[bpy.types.Object] = []
    for isl in cowl_islands:
        mn, mx = obj_bbox(isl)
        ctr = 0.5 * (mn + mx)
        if ctr.y > 1.72 and abs(ctr.x) < 0.25 and abs(ctr.z) < 0.25:
            spinner_parts.append(isl)
        else:
            cowl_parts.append(isl)
    assert len(spinner_parts) == 1, f"Expected 1 spinner island, found {len(spinner_parts)}"
    assert len(cowl_parts) == 29, f"Expected 1 radial cowl + 28 rocker blisters, found {len(cowl_parts)}"

    # -----------------------------------------------------------------------
    # 2. Strict mechanical whitelist on `cabane_2.0_1` (ZERO fasces/decals/junk!)
    # -----------------------------------------------------------------------
    hw_islands = separate_welded_islands(named["cabane_2.0_1"], col_tmp, weld_dist=0.001, prefix="Hw")
    prop_rear_blades: list[bpy.types.Object] = []
    prop_hub_parts: list[bpy.types.Object] = []
    engine_cyl_parts: list[bpy.types.Object] = []
    engine_dark_parts: list[bpy.types.Object] = []
    hw_exhaust: list[bpy.types.Object] = []
    hw_gun: list[bpy.types.Object] = []
    hw_metal: list[bpy.types.Object] = []
    hw_dark: list[bpy.types.Object] = []
    painted_struts: list[bpy.types.Object] = []
    ws_frame_parts: list[bpy.types.Object] = []
    coaming_parts: list[bpy.types.Object] = []
    dropped_hw = 0

    for isl in hw_islands:
        mn, mx = obj_bbox(isl)
        ctr = 0.5 * (mn + mx)
        sz = mx - mn
        nf = len(isl.data.polygons)

        # (A) 3 Rear halves of propeller blades (y ~ +1.810, > 1000 faces)
        if nf > 1000 and ctr.y > 1.70:
            prop_rear_blades.append(isl)
            continue

        # (B) Propeller spinner backplate & hub shaft (y in [1.58, 1.72], centered)
        if abs(ctr.x) < 0.05 and 1.58 < ctr.y < 1.72 and abs(ctr.z) < 0.05 and nf in (64, 192):
            prop_hub_parts.append(isl)
            continue

        # (C) Fiat A.74 RC.38 14-cyl twin-row radial engine inside cowling
        if 0.90 < ctr.y < 1.56 and abs(ctr.x) < 0.65 and -0.70 < ctr.z < 0.65:
            if nf in (720, 160, 144):
                engine_dark_parts.append(isl)
                continue
            if nf in (108, 56):
                engine_cyl_parts.append(isl)
                continue

        # (D) Twin exhaust collector pipes + lower outlet stubs
        if 0.50 < abs(ctr.x) < 0.75 and 0.52 < ctr.y < 0.90 and -0.65 < ctr.z < -0.35 and nf in (56, 112):
            hw_exhaust.append(isl)
            continue

        # (E) Twin synchronized upper-cowling 12.7 mm Breda-SAFAT gun troughs, ferrules & barrels
        if 0.09 < abs(ctr.x) < 0.17 and 0.45 < ctr.y < 0.85 and 0.58 < ctr.z < 0.70 and nf in (40, 48, 80):
            hw_gun.append(isl)
            continue

        # (F) Rigid alloy Warren-truss interplane W-struts, diagonal braces & wing attachment fairings
        if 1.00 < abs(ctr.x) < 3.30 and -0.55 < ctr.y < 0.40:
            if nf in (24, 56) and sz.z > 1.00:
                if sz.x > 2.00:
                    # Slim cross-bracing tie rods
                    hw_metal.append(isl)
                else:
                    painted_struts.append(isl)
                continue
            if nf == 108 and sz.x < 0.20 and sz.z < 0.04 and (abs(ctr.z - (-0.17)) < 0.05 or abs(ctr.z - 1.12) < 0.10):
                painted_struts.append(isl)
                continue

        # (G) Cabane struts & fuselage cabane root fairings
        if 0.14 < abs(ctr.x) < 0.80 and -0.76 < ctr.y < 0.28 and 0.45 < ctr.z < 0.95:
            if nf in (40, 48) and sz.z > 0.35:
                painted_struts.append(isl)
                continue
            if nf == 108 and sz.x < 0.10 and sz.z < 0.06:
                painted_struts.append(isl)
                continue

        # (H) Main landing gear under-fuselage diagonal drag struts
        if 0.35 < abs(ctr.x) < 0.58 and -0.25 < ctr.y < 0.05 and -0.82 < ctr.z < -0.64 and nf == 40 and sz.x > 0.60:
            painted_struts.append(isl)
            continue

        # (I) Tailplane under-bracing V-struts & elevator control horns
        if 0.35 < abs(ctr.x) < 0.60 and -4.90 < ctr.y < -4.65 and -0.10 < ctr.z < 0.15 and nf == 40 and sz.x > 0.40:
            painted_struts.append(isl)
            continue
        if 0.08 < abs(ctr.x) < 0.16 and -5.25 < ctr.y < -5.10 and 0.08 < ctr.z < 0.24 and nf == 108 and sz.x < 0.03:
            hw_dark.append(isl)
            continue

        # (J) Starboard upper-wing pitot tube
        if ctr.x > 3.25 and 0.40 < ctr.y < 0.80 and 1.05 < ctr.z < 1.20 and nf == 140:
            hw_metal.append(isl)
            continue

        # (K) Open-cockpit wrap windscreen frame (arch + mullions + sills)
        if abs(ctr.x) < 0.26 and -1.26 < ctr.y < -0.94 and 0.68 < ctr.z < 0.99 and nf in (24, 384):
            ws_frame_parts.append(isl)
            continue

        # (L) Exterior padded leather cockpit coaming collar (placed in CanopyFrameLegacy -> hidden in hero view)
        if abs(ctr.x) < 0.05 and -1.62 < ctr.y < -1.50 and 0.68 < ctr.z < 0.76 and nf == 1040:
            coaming_parts.append(isl)
            continue

        # EVERYTHING ELSE IS UNCONDITIONALLY STRIPPED:
        # 4x wing fascist fasces roundels + 12 bars + 12 axe blades, 2x fuselage circular discs &
        # emblems, all fuselage "13"/"95"/crest/serial letters, fin Savoy cross + royal crown,
        # raw donor main/tail wheels & hubs, and donor low-poly cockpit interior junk!
        dropped_hw += 1
        bpy.data.objects.remove(isl, do_unlink=True)

    print(
        f"[cr42] whitelist kept: rear_blades={len(prop_rear_blades)} hub={len(prop_hub_parts)} "
        f"eng_cyl={len(engine_cyl_parts)} eng_dark={len(engine_dark_parts)} exhaust={len(hw_exhaust)} "
        f"guns={len(hw_gun)} struts={len(painted_struts)} metal={len(hw_metal)} dark={len(hw_dark)} "
        f"ws_frame={len(ws_frame_parts)} coaming={len(coaming_parts)}; "
        f"STRIPPED={dropped_hw} fasces/decals/codes/wheels/junk islands"
    )
    assert len(prop_rear_blades) == 3, f"Expected 3 rear prop blade halves, found {len(prop_rear_blades)}"
    assert len(hw_exhaust) == 4, f"Expected 4 exhaust parts, found {len(hw_exhaust)}"
    assert len(hw_gun) == 6, f"Expected 6 twin Breda-SAFAT gun parts, found {len(hw_gun)}"
    assert len(painted_struts) >= 30, f"Expected >= 30 Warren-truss/cabane/tail struts, found {len(painted_struts)}"
    assert dropped_hw >= 120, f"Expected >= 120 stripped decal/fasces/wheel/junk islands, got {dropped_hw}"

    # Measure exact twin 12.7 mm Breda-SAFAT barrel muzzle tips (nf == 40 gun barrels)
    barrel_objs = [o for o in hw_gun if len(o.data.polygons) == 40]
    for side_lbl, sgn in (("L", -1.0), ("R", 1.0)):
        gpts = [v.co for o in barrel_objs for v in o.data.vertices if v.co.x * sgn > 0.05]
        y_m = max(p.y for p in gpts)
        tip = [p for p in gpts if p.y >= y_m - 0.02]
        mx_c = sum(p.x for p in tip) / len(tip)
        mz_c = sum(p.z for p in tip) / len(tip)
        print(
            f"[cr42] 12.7mm Breda-SAFAT {side_lbl} barrel muzzle: Blender=({mx_c:+.4f}, {y_m:+.4f}, {mz_c:+.4f}) "
            f"SimBody=[{y_m:+.4f}, {mx_c:+.4f}, {-mz_c:+.4f}]"
        )

    # -----------------------------------------------------------------------
    # 3. Build clean fuselage + bumped A.74 cowling, verify open cockpit & slice 3-way
    # -----------------------------------------------------------------------
    fuse_body = join_objects(fuse_parts, "FuseBodyRaw", col_tmp)
    weld_and_orient(fuse_body, dist=0.0015, check_volume=False)
    decimate(fuse_body, 0.42)
    weld_and_orient(fuse_body, dist=0.0015, check_volume=False)

    # Keep bumped A.74 radial cowling & 28 rocker blisters crisp (light decimate only)
    cowl_obj = join_objects(cowl_parts, "CowlRaw", col_tmp)
    weld_and_orient(cowl_obj, dist=0.0012, check_volume=False)
    decimate(cowl_obj, 0.72)
    weld_and_orient(cowl_obj, dist=0.0012, check_volume=False)

    fuse_all = join_objects([fuse_body, cowl_obj], "FuseAll", col_tmp)
    orient_airframe_outward(fuse_all)

    # Ensure clean open cockpit top aperture strictly inside coaming footprint [-1.84, -1.27], |x| < 0.28
    bm = bmesh.new()
    bm.from_mesh(fuse_all.data)
    bm.faces.ensure_lookup_table()
    cock_del = []
    for f in bm.faces:
        c = f.calc_center_median()
        if -1.84 < c.y < -1.26 and abs(c.x) < 0.285 and c.z > 0.56 and f.normal.z > 0.20:
            cock_del.append(f)
    if cock_del:
        bmesh.ops.delete(bm, geom=cock_del, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(fuse_all.data)
        fuse_all.data.update()
    bm.free()

    fuse_ref = duplicate_mesh(fuse_all, "FuseNormalRef", col_tmp)
    fuse_front, fuse_mid_rear = bisect_plane_split(
        fuse_all, Vector((0.0, FUSE_CUT_FWD_Y, 0.0)), Vector((0.0, 1.0, 0.0)),
        "FuselageFront", "FuseMidRear", col_tmp, keep_normals_from=fuse_ref,
    )
    fuse_center, fuse_rear = bisect_plane_split(
        fuse_mid_rear, Vector((0.0, FUSE_CUT_AFT_Y, 0.0)), Vector((0.0, 1.0, 0.0)),
        "FuselageCenter", "FuselageRear", col_tmp, keep_normals_from=fuse_ref,
    )
    for o in (fuse_front, fuse_center, fuse_rear):
        col_tmp.objects.unlink(o)
        col_ext.objects.link(o)

    # -----------------------------------------------------------------------
    # 4. Fin & Rudder (continuous tip outline + vertical sternpost hinge)
    # -----------------------------------------------------------------------
    fin_all = join_objects(fin_parts, "FinAll", col_tmp)
    weld_and_orient(fin_all, dist=0.0020, check_volume=False)
    decimate(fin_all, 0.65)
    weld_and_orient(fin_all, dist=0.0020, check_volume=False)
    orient_airframe_outward(fin_all)
    # Smoothly align upper fin trailing tip (+6 mm) with rudder crown so check_fin_tip <= 3 mm
    bm_ft = bmesh.new()
    bm_ft.from_mesh(fin_all.data)
    for v in bm_ft.verts:
        if -5.160 < v.co.y < -4.70 and v.co.z > 1.45:
            wt_y = max(0.0, min(1.0, (-4.70 - v.co.y) / 0.45))
            wt_z = max(0.0, min(1.0, (v.co.z - 1.45) / 0.24))
            v.co.z += 0.0075 * wt_y * wt_z
    bm_ft.normal_update()
    bm_ft.to_mesh(fin_all.data)
    bm_ft.free()
    fin_all.data.update()
    fin_ref = duplicate_mesh(fin_all, "FinNormalRef", col_tmp)

    fin_obj, rudder_obj = bisect_plane_split(
        fin_all, Vector((0.0, RUDDER_HINGE_Y, 0.90)), Vector((0.0, 1.0, 0.0)),
        "Fin", "Rudder", col_ext, keep_normals_from=fin_ref,
    )
    rudder_piv = Vector((0.0, RUDDER_HINGE_Y, 0.90))
    rudder_axis = Vector((0.0, 0.0, 1.0))
    rudder_obj.data.transform(Matrix.Translation(-rudder_piv))
    rudder_obj.data.update()
    rudder_obj.location = rudder_piv

    # -----------------------------------------------------------------------
    # 5. Sesquiplane Upper Wing (+ Upper AileronL/R), Lower Wing, HStab (+ ElevatorL/R),
    #    Fixed Wheel Spats & Warren-Truss/Cabane Struts
    # -----------------------------------------------------------------------
    mats = create_common_materials(TEX_DIR, "cr42", load_airframe=False)
    mats["cockpit_dark"] = make_material("cockpit_grigio_azzurro", (0.28, 0.34, 0.33), metallic=0.10, roughness=0.68)
    mats["leather"] = make_material("cockpit_leather", (0.16, 0.075, 0.038), metallic=0.02, roughness=0.72)
    mats["prop_front"] = make_material("prop_blade_alu", (0.58, 0.60, 0.62), metallic=0.82, roughness=0.32)

    uwing_raw = named["aileron"]
    weld_and_orient(uwing_raw, dist=0.0020, check_volume=False)
    decimate(uwing_raw, 0.58)
    weld_and_orient(uwing_raw, dist=0.0020, check_volume=False)
    orient_airframe_outward(uwing_raw)

    lwing_raw = named["wing_lower"]
    weld_and_orient(lwing_raw, dist=0.0020, check_volume=False)
    decimate(lwing_raw, 0.65)
    weld_and_orient(lwing_raw, dist=0.0020, check_volume=False)
    orient_airframe_outward(lwing_raw)

    hstab_raw = join_objects(hstab_parts, "HStabRaw", col_tmp)
    weld_and_orient(hstab_raw, dist=0.0020, check_volume=False)
    decimate(hstab_raw, 0.55)
    weld_and_orient(hstab_raw, dist=0.0020, check_volume=False)
    orient_airframe_outward(hstab_raw)

    # Split upper wing & hstab at X=0 for exact plane-bisected zero-pivot control surfaces
    uwing_r, uwing_l = bisect_plane_split(uwing_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "UWingR", "UWingL", col_tmp)
    hstab_r, hstab_l = bisect_plane_split(hstab_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "HStabR", "HStabL", col_tmp)
    uwing_l_env = duplicate_mesh(uwing_l, "UWingL_Env", col_tmp)
    uwing_r_env = duplicate_mesh(uwing_r, "UWingR_Env", col_tmp)
    hstab_l_env = duplicate_mesh(hstab_l, "HStabL_Env", col_tmp)
    hstab_r_env = duplicate_mesh(hstab_r, "HStabR_Env", col_tmp)

    # Upper-wing ailerons span |x| = 2.27..4.30 m (CR.42 carried ailerons on upper wing only!)
    ail_l_yr, ail_l_yt = chord_fraction_hinge([uwing_l_env], side=-1, x_root=2.27, x_tip=4.30, fraction=0.69, y_probe=-0.20)
    ail_r_yr, ail_r_yt = chord_fraction_hinge([uwing_r_env], side=+1, x_root=2.27, x_tip=4.30, fraction=0.69, y_probe=-0.20)
    # Elevators span |x| = 0.14..1.62 m
    el_l_yr, el_l_yt = chord_fraction_hinge([hstab_l_env], side=-1, x_root=0.14, x_tip=1.62, fraction=0.58, y_probe=-4.95)
    el_r_yr, el_r_yt = chord_fraction_hinge([hstab_r_env], side=+1, x_root=0.14, x_tip=1.62, fraction=0.58, y_probe=-4.95)

    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1, 2.27, 4.30, ail_l_yr, ail_l_yt,
        [uwing_l], [uwing_l_env], col_ext, mats["airframe"],
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1, 2.27, 4.30, ail_r_yr, ail_r_yt,
        [uwing_r], [uwing_r_env], col_ext, mats["airframe"],
    )
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1, 0.14, 1.62, el_l_yr, el_l_yt,
        [hstab_l], [hstab_l_env], col_ext, mats["airframe"],
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1, 0.14, 1.62, el_r_yr, el_r_yt,
        [hstab_r], [hstab_r_env], col_ext, mats["airframe"],
    )

    # Zero-deflection FlapL/FlapR contract empties (Fiat CR.42 had no landing flaps)
    empty_node("FlapL", (-1.50, -0.95, -0.23), col_ext)
    empty_node("FlapR", (+1.50, -0.95, -0.23), col_ext)

    # Painted wheel spats + leg trousers + tailwheel spat + Warren-truss & cabane struts (tag 6)
    spats_obj = join_objects(spat_parts, "WheelSpatsRaw", col_tmp)
    weld_and_orient(spats_obj, dist=0.0018, check_volume=False)
    decimate(spats_obj, 0.60)
    weld_and_orient(spats_obj, dist=0.0018, check_volume=False)
    orient_airframe_outward(spats_obj)

    struts_obj = join_objects(painted_struts, "WarrenStrutsRaw", col_tmp)
    weld_and_orient(struts_obj, dist=0.0012, check_volume=False)
    orient_airframe_outward(struts_obj)

    wing_static = join_objects(
        [uwing_l, uwing_r, lwing_raw, surf_ail_l.cove, surf_ail_r.cove],
        "WingStatic",
        col_tmp,
    )
    hstab_static = join_objects(
        [hstab_l, hstab_r, surf_el_l.cove, surf_el_r.cove],
        "HStabStatic",
        col_tmp,
    )
    fairings_static = join_objects([spats_obj, struts_obj], "FairingsAndStrutsStatic", col_tmp)

    set_tag_attribute(wing_static, 1)
    set_tag_attribute(hstab_static, 5)
    set_tag_attribute(fairings_static, 6)
    ext_static = join_objects([wing_static, hstab_static, fairings_static], "ExteriorStatic", col_ext)
    set_smooth_shading(ext_static)

    # -----------------------------------------------------------------------
    # 6. Open-Cockpit Wrap Windscreen (`Canopy` + `WindscreenFrame`)
    # -----------------------------------------------------------------------
    glass_islands = separate_welded_islands(named["gunsight_glass"], col_tmp, weld_dist=0.001, prefix="Glass")
    glass_islands.sort(key=lambda o: -len(o.data.polygons))
    ws_glass = glass_islands[0]  # Wrap windscreen (322f)
    for extra_g in glass_islands[1:]:  # Drop raw donor gunsight combiner (12f)
        bpy.data.objects.remove(extra_g, do_unlink=True)
    orient_windscreen_outward(ws_glass)
    ws_glass.name = "Canopy"
    ws_glass.data.name = "Canopy"
    col_tmp.objects.unlink(ws_glass)
    col_ext.objects.link(ws_glass)
    apply_material(ws_glass, mats["glass"])
    ensure_box_uvs(ws_glass)

    ws_frame = join_objects(ws_frame_parts, "WindscreenFrame", col_ext)
    weld_and_orient(ws_frame, dist=0.001, check_volume=False)

    # -----------------------------------------------------------------------
    # 7. Propeller (solid front+rear 3-blade metal, exact 2.900 m diam) & Spinner
    # -----------------------------------------------------------------------
    spinner_obj = join_objects(spinner_parts, "Spinner", col_ext)
    weld_and_orient(spinner_obj, dist=0.001, check_volume=False)

    front_blades = named["prop_blade_0"]
    rear_blades = join_objects(prop_rear_blades, "PropRearBlades", col_tmp)
    # Assign metallic silver front & matte black anti-glare rear face materials before joining
    apply_material(front_blades, mats["prop_front"])
    apply_material(rear_blades, mats["prop_blade"])
    blades_obj = join_objects([front_blades, rear_blades], "PropellerBlades", col_ext)
    decimate(blades_obj, 0.34)
    # Rescale blades radially around (0, y, 0) to exact R = 1.450 m (2.900 m diameter)
    b_pts = [v.co for v in blades_obj.data.vertices]
    cur_r = max(math.hypot(p.x, p.z) for p in b_pts)
    r_scale = PROP_TARGET_RADIUS_M / max(cur_r, 0.1)
    bm_b = bmesh.new()
    bm_b.from_mesh(blades_obj.data)
    for v in bm_b.verts:
        v.co.x *= r_scale
        v.co.z *= r_scale
    bm_b.normal_update()
    bm_b.to_mesh(blades_obj.data)
    bm_b.free()
    blades_obj.data.update()
    ensure_box_uvs(blades_obj)

    hub_obj = join_objects(prop_hub_parts, "PropHubCollar", col_ext)
    apply_material(hub_obj, mats["dark"])
    ensure_box_uvs(hub_obj)

    prop_hub_y = 0.5 * (min(p.y for p in b_pts) + max(p.y for p in b_pts))
    prop_pivot = Vector((0.0, prop_hub_y, 0.0))
    prop_empty = empty_node("Propeller", prop_pivot, col_ext)
    repivot_and_parent(spinner_obj, prop_pivot, prop_empty)
    repivot_and_parent(blades_obj, prop_pivot, prop_empty)
    repivot_and_parent(hub_obj, prop_pivot, prop_empty)

    # -----------------------------------------------------------------------
    # 8. Exterior Hardware (14-cyl A.74 radial, exhausts, twin Breda-SAFATs, pitot, nav lights)
    # -----------------------------------------------------------------------
    nav_red = named["nav_nav_red"]
    nav_green = named["nav_nav_green"]
    nav_tail = named["tail_light"]
    apply_material(nav_red, mats["port_lens"])
    apply_material(nav_green, mats["starboard_lens"])
    apply_material(nav_tail, mats["tail_lens"])

    eng_cyl_joined = join_objects(engine_cyl_parts, "EngineCylsTmp", col_tmp)
    decimate(eng_cyl_joined, 0.45)
    apply_material(eng_cyl_joined, mats["metal_strut"])

    eng_dark_joined = join_objects(engine_dark_parts, "EngineDarkTmp", col_tmp)
    apply_material(eng_dark_joined, mats["dark"])

    for o in hw_dark:
        apply_material(o, mats["dark"])
    for o in hw_metal:
        apply_material(o, mats["metal_strut"])
    for o in hw_exhaust:
        apply_material(o, mats["hot_steel"])
    for o in hw_gun:
        apply_material(o, mats["gun_metal"])

    hw_all = (
        [eng_cyl_joined, eng_dark_joined, nav_red, nav_green, nav_tail]
        + hw_dark + hw_metal + hw_exhaust + hw_gun
    )
    for o in hw_all:
        ensure_box_uvs(o)
    ext_hw = join_objects(hw_all, "ExteriorHardware", col_ext)
    set_smooth_shading(ext_hw)

    # -----------------------------------------------------------------------
    # 9. Stage 1 Placeholder Fixed Spatted Gear & Mandatory Contract Stubs
    # -----------------------------------------------------------------------
    build_stage1_fixed_spatted_gear(mats, col_ext)

    # Exterior-only simplified cockpit tub + padded leather coaming rim (hidden in hero view!)
    # Wide enough (0.64 m) inside the 1.08 m fuselage to seal the open cockpit cutout from above
    leg_tub = box("LegacyTub", (0.0, -1.56, 0.26), (0.64, 0.66, 0.50), col_ext, mats["cockpit_dark"])
    ensure_box_uvs(leg_tub)
    leg_parts = [leg_tub]
    for cm in coaming_parts:
        weld_and_orient(cm, dist=0.001, check_volume=False)
        apply_material(cm, mats["leather"])
        ensure_box_uvs(cm)
        leg_parts.append(cm)
    join_objects(leg_parts, "CanopyFrameLegacy", col_ext)

    cock_root = empty_node("CockpitInterior", (0.0, -1.56, 0.35), col_cock)
    empty_node("CockpitStatic", (0.0, -1.56, 0.35), col_cock, parent=cock_root)
    fl = add_fallback_floor(col_cock, mats, center=(0.0, -1.56, 0.04), size=(0.46, 0.60, 0.04))
    repivot_and_parent(fl, Vector((0.0, -1.56, 0.04)), cock_root)
    add_needle_stubs(col_cock, mats, origin=(0.0, -1.24, 0.56))
    for o in list(col_cock.objects):
        if o.name.startswith("Needle"):
            repivot_and_parent(o, o.location.copy(), cock_root)

    empty_node("DamageSmokeAnchor", (0.0, 1.15, 0.05), col_ext)

    # -----------------------------------------------------------------------
    # 10. Purge temporary staging meshes BEFORE UV pack & Cycles bake!
    # -----------------------------------------------------------------------
    for o in list(col_tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_tmp)

    # Assign `part_tag` vertex attribute cleanly on every painted airframe object
    tagged_groups = [
        (0, [fuse_front, fuse_center, fuse_rear]),
        (2, [surf_ail_l.obj, surf_ail_r.obj, surf_el_l.obj, surf_el_r.obj, rudder_obj]),
        (3, [spinner_obj]),
        (4, [ws_frame]),
        (7, [fin_obj]),
    ]
    painted: list[bpy.types.Object] = [ext_static]
    for tag_val, group in tagged_groups:
        for o in group:
            if o is not None and o.type == "MESH" and len(o.data.polygons) > 0:
                set_tag_attribute(o, tag_val)
                painted.append(o)

    if not fast:
        pack_shared_uv_atlas(painted, margin=0.0025)
        tex_albedo = os.path.join(TEX_DIR, "cr42_paint_albedo.png")
        if reuse_bake and os.path.exists(tex_albedo) and os.path.exists(os.path.join(CACHE_DIR, "pos.npy")):
            print(f"[cr42] --reuse-bake: reusing existing 4K bake & textures in {TEX_DIR}")
        else:
            bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "cr42", size=4096, ao_size=1024, ao_samples=32)
            subprocess.run(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR], check=True)
        airframe_mat = create_common_materials(TEX_DIR, "cr42", load_airframe=True)["airframe"]
        for o in painted:
            apply_material(o, airframe_mat)
    else:
        for o in painted:
            ensure_box_uvs(o)
            apply_material(o, mats["airframe"])

    # Triangulate any n-gons and ensure clean UVs before skin closure & export
    bpy.context.view_layer.update()
    for o in bpy.data.objects:
        if o.type == "MESH":
            bm_t = bmesh.new()
            bm_t.from_mesh(o.data)
            ngons = [f for f in bm_t.faces if len(f.verts) > 4]
            if ngons:
                bmesh.ops.triangulate(bm_t, faces=ngons)
                bm_t.to_mesh(o.data)
                o.data.update()
            bm_t.free()
            o.data.validate(verbose=False)
            if not o.data.uv_layers:
                ensure_box_uvs(o)

    if not fast:
        close_skin()

    # Print exact measured telemetry & zero-pivot Godot hinge axes
    all_pts = [o.matrix_world @ v.co for o in bpy.context.scene.objects if o.type == "MESH" for v in o.data.vertices]
    x0, x1 = min(p.x for p in all_pts), max(p.x for p in all_pts)
    y0, y1 = min(p.y for p in all_pts), max(p.y for p in all_pts)
    z0, z1 = min(p.z for p in all_pts), max(p.z for p in all_pts)
    total_tris = sum(
        len(o.data.loop_triangles)
        for o in bpy.context.scene.objects
        if o.type == "MESH" and (o.data.calc_loop_triangles() or True)
    )
    print(f"[cr42] BBOX: X=[{x0:+.4f}, {x1:+.4f}] (span={x1 - x0:.4f}m)")
    print(f"[cr42] BBOX: Y=[{y0:+.4f}, {y1:+.4f}] (length={y1 - y0:.4f}m), Z=[{z0:+.4f}, {z1:+.4f}] (H={z1 - z0:.4f}m)")
    print(f"[cr42] TOTAL TRIS (Stage 1): {total_tris:,}")
    print(f"[cr42] HINGE AileronL  godot_axis = {godot_axis(surf_ail_l.axis)}")
    print(f"[cr42] HINGE AileronR  godot_axis = {godot_axis(surf_ail_r.axis)}")
    print(f"[cr42] HINGE ElevatorL godot_axis = {godot_axis(surf_el_l.axis)}")
    print(f"[cr42] HINGE ElevatorR godot_axis = {godot_axis(surf_el_r.axis)}")
    print(f"[cr42] HINGE Rudder    godot_axis = {godot_axis(rudder_axis)}")

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print(f"[cr42] saved {OUT_BLEND}")
    export_aircraft_glb(OUT_GLB)


if __name__ == "__main__":
    main()
