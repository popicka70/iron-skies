"""Build the photoreal Savoia-Marchetti SM.79 Sparviero (`sm79`) exterior from vetted CC0 1.0 mgg8 GLB.

Adapts the unpacked CC0 1.0 Public Domain donor ("Savoia-Marchetti SM.79 Sparviero — 27-2"
by `mgg8` / `airmuseums.co.uk`, Sketchfab `b60a57a55e964bce8401ad999518e810`, SHA-256
`b0a4bcd93c0163dc`, unpacked locally via `@gltf-transform/cli` outside Git) into the
Iron Skies Blender datum (+Y nose, +X starboard, +Z up, CoG at origin, centre engine
thrust axis Z = 0.000 m, exact 21.200 m span x 16.200 m length):

- Unconditionally DELETES the `badge_cloud` object and strips 100% of bundled source
  materials, embedded WebP/PNG textures, UVs, ALL floating 3D fascist fasces / emblem
  discs, port nose shield, fuselage `27-2` codes, fin Savoy crosses / royal arms, and
  donor undercarriage/cockpit junk via strict mechanical-island whitelisting.
- Levels from 3-point ground stance (`Rz(180 deg)` then `Rx(-11.3394 deg)`), normalizes
  to exact published `21.200 m` span x `16.200 m` length (`scale_x=1.0005, scale_y=1.0298`),
  and aligns CoG to `(0, 0, 0)` with centre Alfa Romeo 126 RC.34 thrust line at `Z = 0.000 m`.
- Builds authentic tri-motor propulsion (`Propeller` centre, `PropellerL` port,
  `PropellerR` starboard — `3x` 3.20 m 3-blade SIAI/Alfa Romeo props + spinners + 9-cyl
  radial engines + front collector rings & exhaust stacks matching `ju52-3m` ADR-0012 order).
- Carves clean window apertures in the dorsal *gobbo* fairing behind all 10 flight-deck &
  *gobbo* glazing panes, carves port/starboard open waist gunner hatches and forward/aft
  ventral gondola apertures, and emits `ExteriorHideCap_*` + `ExteriorTurretYaw/Pitch_*`
  for all non-pilot stations (`bombardier`, `dorsal_rear`, `ventral`, `waist_left`, `waist_right`).
- Builds plane-bisected zero-pivot `FlapL/R` (strictly outboard of engine nacelles),
  `AileronL/R`, `ElevatorL/R`, and continuous `Fin` + vertical-sternpost `Rudder`
  (`Pivot = Vec3F.Zero`).
- Stage 1 placeholder undercarriage (`GearMainL/R`, `GearTail`) is replaced cleanly by
  Stage 2 `art/aircraft/sm79/gear.toml` + `tools/blender/build_gear.py` (ADR-0065).
- Uses `bake_buffers_and_ao_large(..., pos_offset=20.0)` so the `21.20 m` wingspan
  (`|X| = 10.60 m > 10.0 m`) NEVER clips in Cycles EMIT, synthesizes 100% original
  Protected ADR-0015 4K Mediterranean mottled skin (`build_sm79_skin.py`, unmarked rear
  fuselage so ADR-0073 `livery.json` draws ONE clean white band), runs `close_skin()`,
  saves `art/aircraft/sm79/sm79.blend`, and exports `game/assets/aircraft/sm79/model/sm79_lod0.glb`.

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
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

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
    XDG_CACHE, "iron-skies", "sketchfab-ww2-airwar-20270102", "unpacked", "sm79_unpacked.glb"
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/sm79/model/sm79_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/sm79/sm79.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/sm79/model/textures")
CACHE_DIR = os.path.join(XDG_CACHE, "iron-skies", "sm79", "skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_sm79_skin.py")

# Exact donor leveling, target normalization (21.200 x 16.200 m) & CoG datum
LEVEL_PITCH_DEG = 11.3394
SCALE_X = 1.0005
SCALE_Y = 1.0298
Y_COG_SHIFT = 3.5500
Z_COG_SHIFT = 1.7440

# Wide-span Cycles EMIT offset (> 10.60 m half-span so X never clamps negative!)
POS_OFFSET = 20.0

# Published SIAI / Alfa Romeo 3-blade propeller radius (3.200 m dia -> R = 1.600 m)
PROP_TARGET_RADIUS_M = 1.600
NAC_X = 2.6510

# Structural slice & hinge stations (final Blender coords)
FUSE_CUT_FWD_Y = 2.090      # Ahead of flight-deck windscreen & dorsal gobbo front
FUSE_CUT_AFT_Y = -1.650     # Behind dorsal gobbo rear opening
RUDDER_HINGE_Y = -10.340    # Vertical rudder sternpost

# Authoritative hero pilot eye datum (Blender frame: +X right, +Y nose, +Z up)
PILOT_EYE_BLENDER = (-0.200, 1.080, 1.095)


def obj_bbox(o: bpy.types.Object | None) -> tuple[Vector, Vector]:
    if o is None or o.type != "MESH" or len(o.data.vertices) == 0:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def ensure_box_uvs(obj: bpy.types.Object | None, scale: float = 0.25) -> None:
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
                uv_layer[li].uv = (v.x * scale + 0.5, v.y * scale + 0.5)
            elif ax >= ay:
                uv_layer[li].uv = (v.y * scale + 0.5, v.z * scale + 0.5)
            else:
                uv_layer[li].uv = (v.x * scale + 0.5, v.z * scale + 0.5)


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
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-10], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    if bm.faces:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    if check_volume:
        visited: set[int] = set()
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
            if abs(c.x) > 1.2:
                ref = Vector((c.x, cy, cz))
            elif c.y < -7.5 and c.z > 0.3:
                ref = Vector((0.0, c.y, c.z))
            else:
                ref = Vector((cx, c.y, cz))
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
            bm,
            geom=geom,
            dist=2e-4,
            plane_co=plane_co,
            plane_no=plane_no,
            clear_inner=clear_inner,
            clear_outer=clear_outer,
            use_snap_center=False,
        )
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        set_smooth_shading(obj)
        if keep_normals_from is not None and len(obj.data.polygons) > 0:
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            mod = obj.modifiers.new("NormalTransfer", "DATA_TRANSFER")
            mod.object = keep_normals_from
            mod.use_loop_data = True
            mod.data_types_loops = {"CUSTOM_NORMAL"}
            mod.loop_mapping = "POLYINTERP_NEAREST"
            bpy.ops.object.modifier_apply(modifier=mod.name)
    return pos_obj, neg_obj


def bake_buffers_and_ao_large(
    painted_objs: list[bpy.types.Object],
    cache_dir: str,
    tex_dir: str,
    pos_offset: float = POS_OFFSET,
    size: int = 4096,
    ao_size: int = 1024,
    ao_samples: int = 24,
) -> None:
    """Cycles world-pos (offset +20.0 m for 21.20 m wingspan!), world-nrm, tag & AO bake."""
    os.makedirs(cache_dir, exist_ok=True)
    os.makedirs(tex_dir, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False

    proxy_col = bpy.data.collections.new("BakeProxyCol")
    bpy.context.scene.collection.children.link(proxy_col)
    copies = []
    for o in painted_objs:
        if o.type != "MESH" or len(o.data.polygons) == 0:
            continue
        c = duplicate_mesh(o, f"BakeCopy_{o.name}", proxy_col)
        c.parent = None
        c.matrix_world = o.matrix_world.copy()
        copies.append(c)
    proxy = join_objects(copies, "SkinBakeProxy", proxy_col)
    proxy.data.transform(proxy.matrix_world)
    proxy.matrix_world = Matrix.Identity(4)
    proxy.data.update()

    # Hide source painted meshes and glass during bake so proxy never marbles Cycles AO!
    hidden = [
        o for o in scene.objects
        if o is not proxy and not o.hide_render and (
            o in painted_objs
            or (o.type == "MESH" and any(m and "glass" in m.name.lower() for m in o.data.materials))
        )
    ]
    for o in hidden:
        o.hide_render = True

    def _run_emit_bake(mode: str, npy_path: str) -> None:
        mat = bpy.data.materials.new(f"TmpBake_{mode}")
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        emi = nt.nodes.new("ShaderNodeEmission")
        if mode == "pos":
            geo = nt.nodes.new("ShaderNodeNewGeometry")
            add = nt.nodes.new("ShaderNodeVectorMath")
            add.operation = "ADD"
            add.inputs[1].default_value = (pos_offset, pos_offset, pos_offset)
            nt.links.new(geo.outputs["Position"], add.inputs[0])
            nt.links.new(add.outputs["Vector"], emi.inputs["Color"])
        elif mode == "nrm":
            geo = nt.nodes.new("ShaderNodeNewGeometry")
            mul = nt.nodes.new("ShaderNodeVectorMath")
            mul.operation = "MULTIPLY_ADD"
            mul.inputs[1].default_value = (0.5, 0.5, 0.5)
            mul.inputs[2].default_value = (0.5, 0.5, 0.5)
            nt.links.new(geo.outputs["Normal"], mul.inputs[0])
            nt.links.new(mul.outputs["Vector"], emi.inputs["Color"])
        else:
            att = nt.nodes.new("ShaderNodeAttribute")
            att.attribute_name = "part_tag"
            nt.links.new(att.outputs["Fac"], emi.inputs["Color"])
        nt.links.new(emi.outputs["Emission"], out.inputs["Surface"])

        img = bpy.data.images.new("TmpEmit", width=size, height=size, alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.image = img
        nt.nodes.active = tex_n

        proxy.data.materials.clear()
        proxy.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        proxy.select_set(True)
        bpy.context.view_layer.objects.active = proxy
        scene.cycles.samples = 1
        scene.render.bake.margin = 16
        scene.render.bake.use_clear = True
        bpy.ops.object.bake(type="EMIT")

        buf = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        arr = buf.reshape(size, size, 4)[::-1, :, :3].copy()
        np.save(npy_path, arr)
        bpy.data.images.remove(img)
        bpy.data.materials.remove(mat)

    mat_ao = bpy.data.materials.new("TmpBakeAO")
    mat_ao.use_nodes = True
    nt = mat_ao.node_tree
    img_ao = bpy.data.images.new("BakeAO", width=ao_size, height=ao_size, alpha=False)
    img_ao.colorspace_settings.name = "Non-Color"
    tex_ao = nt.nodes.new("ShaderNodeTexImage")
    tex_ao.image = img_ao
    nt.nodes.active = tex_ao
    proxy.data.materials.clear()
    proxy.data.materials.append(mat_ao)
    bpy.ops.object.select_all(action="DESELECT")
    proxy.select_set(True)
    bpy.context.view_layer.objects.active = proxy
    scene.cycles.samples = ao_samples
    scene.render.bake.margin = 8
    scene.render.bake.use_clear = True
    bpy.ops.object.bake(type="AO")
    ao_path = os.path.join(cache_dir, "ao_raw.png")
    img_ao.filepath_raw = ao_path
    img_ao.file_format = "PNG"
    img_ao.save()
    bpy.data.images.remove(img_ao)
    bpy.data.materials.remove(mat_ao)

    _run_emit_bake("pos", os.path.join(cache_dir, "pos.npy"))
    _run_emit_bake("nrm", os.path.join(cache_dir, "nrm.npy"))
    _run_emit_bake("tag", os.path.join(cache_dir, "tag.npy"))

    for o in hidden:
        o.hide_render = False
    bpy.data.objects.remove(proxy, do_unlink=True)
    bpy.data.collections.remove(proxy_col)
    print(f"[sm79] baked {cache_dir} pos(offset={pos_offset})/nrm/tag ({size}x{size}) + AO ({ao_size}x{ao_size})")


def carve_window_apertures_behind_glass(
    target_obj: bpy.types.Object,
    glass_objs: list[bpy.types.Object],
    max_dist: float = 0.040,
    inset_margin: float = 0.012,
) -> int:
    """Surgically remove solid donor fairing faces sitting directly behind glazing panes.

    Each glass pane's bounding box (shrunk slightly by `inset_margin`) ensures the
    window frame bezel completely covers the carved rim with zero exterior slit.
    """
    bvh_panes: list[tuple[BVHTree, Vector, Vector]] = []
    for g in glass_objs:
        bm_g = bmesh.new()
        bm_g.from_mesh(g.data)
        bvh = BVHTree.FromBMesh(bm_g)
        bm_g.free()
        mn, mx = obj_bbox(g)
        bvh_panes.append((bvh, mn, mx))

    bm = bmesh.new()
    bm.from_mesh(target_obj.data)
    bm.faces.ensure_lookup_table()
    to_del = []
    for f in bm.faces:
        c = f.calc_center_median()
        for bvh, mn, mx in bvh_panes:
            if (c.x < mn.x - 0.03 or c.x > mx.x + 0.03
                    or c.y < mn.y - 0.03 or c.y > mx.y + 0.03
                    or c.z < mn.z - 0.03 or c.z > mx.z + 0.03):
                continue
            loc, nrm, _, dist = bvh.find_nearest(c, max_dist)
            if loc is None:
                continue
            # Ensure face lies inside the pane footprint (away from outermost frame rim)
            in_y = (mn.y + inset_margin <= c.y <= mx.y - inset_margin) or (mx.y - mn.y < 0.08)
            in_z = (mn.z + inset_margin <= c.z <= mx.z - inset_margin) or (mx.z - mn.z < 0.08)
            in_x = (mn.x + inset_margin <= c.x <= mx.x - inset_margin) or (mx.x - mn.x < 0.14)
            if in_y and in_z and in_x:
                to_del.append(f)
                break
    removed = len(to_del)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(target_obj.data)
        target_obj.data.update()
    bm.free()
    return removed


def build_stage1_placeholder_gear(
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
):
    """Minimal Stage 1 placeholder undercarriage (replaced cleanly by Stage 2 gear.toml)."""
    main_gear = {}
    tyre_r = 0.575
    wh_z_ctr = -2.081
    wh_y_ctr = 1.188
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        wx = sgn * NAC_X
        s1 = cylinder_between(f"GearLegIn_{side}", Vector((wx - 0.24, wh_y_ctr, -0.78)), Vector((wx - 0.24, wh_y_ctr, wh_z_ctr)), 0.048, col, vertices=12)
        s2 = cylinder_between(f"GearLegOut_{side}", Vector((wx + 0.24, wh_y_ctr, -0.78)), Vector((wx + 0.24, wh_y_ctr, wh_z_ctr)), 0.048, col, vertices=12)
        ax = cylinder_between(f"GearAxle_{side}", Vector((wx - 0.28, wh_y_ctr, wh_z_ctr)), Vector((wx + 0.28, wh_y_ctr, wh_z_ctr)), 0.042, col, vertices=12)
        strut = join_objects([s1, s2, ax], f"GearStrut{side}", col)
        tyre = cylinder(f"GearWheel{side}_tyre", (wx, wh_y_ctr, wh_z_ctr), tyre_r, 0.380, col, axis=(1, 0, 0), vertices=24)
        hub = cylinder(f"GearWheel{side}_hub", (wx, wh_y_ctr, wh_z_ctr), 0.260, 0.400, col, axis=(1, 0, 0), vertices=18)
        door = box(f"GearDoor{side}", (wx + sgn * 0.36, wh_y_ctr - 0.15, -1.25), (0.04, 1.30, 0.55), col)
        main_gear[side] = (strut, tyre, hub, door, Vector((wx, wh_y_ctr, wh_z_ctr)))

    tw_ctr = Vector((0.0, -10.130, -0.202))
    tw_fork = cylinder_between("GearTailFork", Vector((0.0, -10.10, 0.08)), tw_ctr, 0.032, col, vertices=10)
    tw_tyre = cylinder("GearTailWheel_tyre", tw_ctr, 0.250, 0.180, col, axis=(1, 0, 0), vertices=20)
    tw_hub = cylinder("GearTailWheel_hub", tw_ctr, 0.120, 0.195, col, axis=(1, 0, 0), vertices=14)
    return main_gear, (tw_fork, tw_tyre, tw_hub, tw_ctr)


def build_exterior_cockpit_legacy(
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Dark exterior-only cockpit interior cabin floor & instrument coaming (hidden in hero cockpit)."""
    parts = [
        box("LegFloor", (0.0, 0.85, 0.42), (0.82, 1.50, 0.05), col),
        box("LegAftBulk", (0.0, 0.12, 0.90), (0.82, 0.05, 0.92), col),
        box("LegPanel", (0.0, 1.46, 0.84), (0.76, 0.14, 0.34), col),
        box("LegSeatL", (-0.21, 0.94, 0.68), (0.34, 0.32, 0.06), col),
        box("LegSeatR", (+0.21, 0.94, 0.68), (0.34, 0.32, 0.06), col),
        box("LegBackL", (-0.21, 0.78, 0.94), (0.32, 0.05, 0.50), col),
        box("LegBackR", (+0.21, 0.78, 0.94), (0.32, 0.05, 0.50), col),
    ]
    obj = join_objects(parts, "CanopyFrameLegacy", col)
    apply_material(obj, mats["cockpit_dark"])
    ensure_box_uvs(obj)
    return obj


def build_exterior_gun_stub(
    name: str,
    pivot: Vector,
    barrel_vec: Vector,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    b0 = pivot - barrel_vec.normalized() * 0.18
    b1 = pivot + barrel_vec
    rec = box(f"{name}_rec", tuple(pivot), (0.065, 0.24, 0.085), col)
    bar = cylinder_between(f"{name}_bar", b0, b1, 0.016, col, vertices=10)
    tip = cylinder_between(f"{name}_tip", b1 - barrel_vec.normalized() * 0.08, b1, 0.022, col, vertices=10)
    obj = join_objects([rec, bar, tip], name, col)
    apply_material(obj, mat)
    ensure_box_uvs(obj)
    return obj


def build_sm79(src_glb: str, fast: bool = False, reuse_bake: bool = False) -> None:
    if not os.path.exists(src_glb):
        raise SystemExit(f"[sm79] ERROR: donor GLB not found: {src_glb}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.ops.import_scene.gltf(filepath=src_glb)

    # 1. Immediately DELETE `badge_cloud*` and strip ALL donor materials, textures, and UVs!
    for o in list(bpy.data.objects):
        if "badge_cloud" in o.name.lower():
            bpy.data.objects.remove(o, do_unlink=True)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat)

    col_tmp = bpy.data.collections.new("TmpStaging")
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    for c in (col_tmp, col_ext, col_cock):
        bpy.context.scene.collection.children.link(c)

    # Bake exact transform into every donor mesh vertex (nose +Y, stbd +X, up +Z, CoG at origin)
    M_align = (
        Matrix.Translation((0.0, -Y_COG_SHIFT, -Z_COG_SHIFT))
        @ Matrix.Diagonal((SCALE_X, SCALE_Y, 1.0, 1.0))
        @ Matrix.Rotation(math.radians(-LEVEL_PITCH_DEG), 4, "X")
        @ Matrix.Rotation(math.radians(180.0), 4, "Z")
    )

    named: dict[str, bpy.types.Object] = {}
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        mw = M_align @ o.matrix_world
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(mw)
        while o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers[-1])
        o.data.materials.clear()
        o.data.update()
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col_tmp.objects.link(o)
        base_name = o.name.split(".")[0]
        named[base_name] = o

    # 2. Separate donor painted airframe meshes into clean semantic groups
    cowl_c_isls = separate_welded_islands(named["cowl_c"], col_tmp, weld_dist=0.001, prefix="CowlC")
    cowl_c_isls.sort(key=lambda o: -len(o.data.polygons))
    # Expected 7 islands: [0]=fuselage, [1]=gobbo, [2]=gondola, [3]=fin, [4]=rudder, [5]=center_cowl, [6]=tailwheel_fairing
    fuse_main_parts: list[bpy.types.Object] = []
    gobbo_obj: bpy.types.Object | None = None
    gondola_obj: bpy.types.Object | None = None
    fin_parts: list[bpy.types.Object] = []
    for isl in cowl_c_isls:
        mn, mx = obj_bbox(isl)
        ctr = 0.5 * (mn + mx)
        nf = len(isl.data.polygons)
        if nf > 25000:
            fuse_main_parts.append(isl)
        elif 6000 < nf < 12000 and ctr.z > 0.8:
            gobbo_obj = isl
        elif 1800 < nf < 3500 and ctr.z < -0.4:
            gondola_obj = isl
        elif ctr.y < -7.5 and ctr.z > 0.7:
            fin_parts.append(isl)
        else:
            # Center cowl ring (nf~280) and tailwheel fairing (nf~108) join fuselage!
            fuse_main_parts.append(isl)

    assert gobbo_obj is not None and gondola_obj is not None, "Missing dorsal gobbo or ventral gondola!"

    # Separate glazing panes (`win_p_1_0`) cleanly into forward flight deck vs aft gobbo windows
    win_isls = separate_welded_islands(named["win_p_1_0"], col_tmp, weld_dist=0.001, prefix="Win")
    fwd_glass_parts: list[bpy.types.Object] = []
    aft_glass_parts: list[bpy.types.Object] = []
    for g in win_isls:
        mn, mx = obj_bbox(g)
        ctr = 0.5 * (mn + mx)
        if ctr.y > 0.65:
            fwd_glass_parts.append(g)
        else:
            aft_glass_parts.append(g)

    # Carve surgical openings behind ALL 10 glazing panes in `gobbo_obj`!
    carved_gobbo = carve_window_apertures_behind_glass(gobbo_obj, win_isls, max_dist=0.055, inset_margin=0.002)
    # Also carve the rear dorsal gunner opening at the aft end of `gobbo_obj` (y < -1.05, z > 1.24)
    # and remove the buried flat bottom cap of `gobbo_obj` inside the flight deck (0.22 < y < 1.66, z < 0.62)
    bm_g = bmesh.new()
    bm_g.from_mesh(gobbo_obj.data)
    g_aft_del = [
        f for f in bm_g.faces
        if (f.calc_center_median().y < -1.05 and f.calc_center_median().z > 1.24 and abs(f.calc_center_median().x) < 0.36)
        or (0.22 < f.calc_center_median().y < 1.66 and f.calc_center_median().z < 0.62 and abs(f.calc_center_median().x) < 0.44)
    ]
    if g_aft_del:
        bmesh.ops.delete(bm_g, geom=g_aft_del, context="FACES")
        bmesh.ops.delete(bm_g, geom=[v for v in bm_g.verts if not v.link_faces], context="VERTS")
        bm_g.to_mesh(gobbo_obj.data)
        gobbo_obj.data.update()
    bm_g.free()

    # Plane-bisect & remove the buried upper crown of the main fuselage cylinder underneath the flight-deck gobbo
    # cleanly along straight planes (y in 0.28..1.84, |x| < 0.39, z > 0.72) so ZERO sawtooth edges poke into the cockpit!
    buried_fuse_del = 0
    for fpart in fuse_main_parts:
        bm_fm = bmesh.new()
        bm_fm.from_mesh(fpart.data)
        for p_co, p_no in (
            ((0.0, 0.28, 0.0), (0.0, 1.0, 0.0)),
            ((0.0, 1.84, 0.0), (0.0, 1.0, 0.0)),
            ((-0.39, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((+0.39, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((0.0, 0.0, 0.72), (0.0, 0.0, 1.0)),
        ):
            zone_faces = [
                f for f in bm_fm.faces
                if 0.05 < f.calc_center_median().y < 2.05
                and abs(f.calc_center_median().x) < 0.58
                and f.calc_center_median().z > 0.50
            ]
            if not zone_faces:
                continue
            z_verts = list({v for f in zone_faces for v in f.verts})
            z_edges = list({e for f in zone_faces for e in f.edges})
            bmesh.ops.bisect_plane(
                bm_fm, geom=zone_faces + z_edges + z_verts,
                plane_co=p_co, plane_no=p_no,
                clear_outer=False, clear_inner=False,
            )
        del_fm = [
            f for f in bm_fm.faces
            if 0.28 < f.calc_center_median().y < 1.84
            and abs(f.calc_center_median().x) < 0.39
            and f.calc_center_median().z > 0.72
        ]
        if del_fm:
            buried_fuse_del += len(del_fm)
            bmesh.ops.delete(bm_fm, geom=del_fm, context="FACES")
            bmesh.ops.delete(bm_fm, geom=[v for v in bm_fm.verts if not v.link_faces], context="VERTS")
            bm_fm.to_mesh(fpart.data)
            fpart.data.update()
        bm_fm.free()

    # Carve forward bombardier sighting window & wide aft ventral gunner opening in `gondola_obj`
    bm_v = bmesh.new()
    bm_v.from_mesh(gondola_obj.data)
    v_del = []
    for f in bm_v.faces:
        c = f.calc_center_median()
        # Forward bombardier Jozza U.3 viewing aperture (y in [-3.98..-3.34], |x| < 0.25, z < -0.66)
        if -3.98 < c.y < -3.34 and abs(c.x) < 0.25 and c.z < -0.66:
            v_del.append(f)
        # Aft ventral gunner opening (y < -5.22, |x| < 0.36, z in [-1.12..-0.34])
        elif c.y < -5.22 and abs(c.x) < 0.36 and -1.12 < c.z < -0.34:
            v_del.append(f)
    if v_del:
        bmesh.ops.delete(bm_v, geom=v_del, context="FACES")
        bmesh.ops.delete(bm_v, geom=[v for v in bm_v.verts if not v.link_faces], context="VERTS")
        bm_v.to_mesh(gondola_obj.data)
        gondola_obj.data.update()
    bm_v.free()
    print(f"[sm79] carved apertures: gobbo_win={carved_gobbo} gobbo_rear={len(g_aft_del)} gondola={len(v_del)}")

    # 3. Strict mechanical-island whitelist on `aerial_wire` (ZERO prohibited symbols/codes/gear!)
    hw_isls = separate_welded_islands(named["aerial_wire"], col_tmp, weld_dist=0.001, prefix="HW")
    prop_blades_c: list[bpy.types.Object] = []
    prop_blades_l: list[bpy.types.Object] = []
    prop_blades_r: list[bpy.types.Object] = []
    ws_frame_parts: list[bpy.types.Object] = []
    gobbo_frame_parts: list[bpy.types.Object] = []
    hw_exhaust: list[bpy.types.Object] = []
    hw_metal: list[bpy.types.Object] = []
    hw_dark: list[bpy.types.Object] = []
    hw_gun: list[bpy.types.Object] = []
    dorsal_gun_static: list[bpy.types.Object] = []
    waist_l_gun_static: list[bpy.types.Object] = []
    cooling_fin_idx = 0
    dropped_hw = 0

    for isl in hw_isls:
        nf = len(isl.data.polygons)
        mn, mx = obj_bbox(isl)
        ctr = 0.5 * (mn + mx)
        sz = mx - mn

        # (A) 9 Propeller blades (3x3): f in 1600..1800, thin along Y (sz.y < 0.25), forward (y > 2.5)
        if 1550 <= nf <= 1850 and sz.y < 0.25 and ctr.y > 2.5:
            if ctr.y > 4.2 and abs(ctr.x) < 1.5:
                prop_blades_c.append(isl)
                continue
            if ctr.x < -0.9 and 2.6 < ctr.y < 3.6:
                prop_blades_l.append(isl)
                continue
            if ctr.x > +0.9 and 2.6 < ctr.y < 3.6:
                prop_blades_r.append(isl)
                continue

        # (B) 3x Front NACA collector cowl lip rings (f ~ 728, dia ~ 1.44 m)
        if 680 <= nf <= 780 and sz.x > 1.30 and sz.z > 1.30 and ctr.y > 2.3:
            hw_exhaust.append(isl)
            continue

        # (C) 3x Radial engine firewall baffles, crankcases, shafts, 27 cylinders, 27 pushrods & thinned fins
        if ctr.y > 2.0 and (abs(ctr.x) < 0.65 or 1.95 < abs(ctr.x) < 3.35) and -1.25 < ctr.z < 0.68:
            # Exclude port nose cowl shield at x ~ -0.71!
            if abs(ctr.x) > 0.65 and abs(ctr.x) < 1.95:
                dropped_hw += 1
                bpy.data.objects.remove(isl, do_unlink=True)
                continue
            if 110 <= nf <= 140 and sz.x > 1.0:
                hw_dark.append(isl)
                continue
            if 95 <= nf <= 125 and 0.28 < sz.x < 0.42:
                hw_metal.append(isl)
                continue
            if 55 <= nf <= 75 and 0.35 < sz.y < 0.58 and sz.x < 0.25:
                hw_metal.append(isl)
                continue
            if 40 <= nf <= 56 and sz.y > 0.08:
                hw_metal.append(isl)
                continue
            if 28 <= nf <= 38 and sz.y > 0.18:
                hw_dark.append(isl)
                continue
            if 40 <= nf <= 56 and sz.y < 0.03:
                cooling_fin_idx += 1
                if cooling_fin_idx % 2 == 0:
                    hw_metal.append(isl)
                else:
                    bpy.data.objects.remove(isl, do_unlink=True)
                continue

        # (D) 2x Outboard radial exhaust collector stacks (|x| ~ 3.08, y ~ +1.90, z ~ -1.16)
        if 50 <= nf <= 70 and 2.85 < abs(ctr.x) < 3.30 and 1.40 < ctr.y < 2.40 and -1.35 < ctr.z < -0.95:
            hw_exhaust.append(isl)
            continue

        # (E) 10x Flight-deck & gobbo window frames (f in 340..630, |x| < 0.46, y in -0.5..+1.9, z > 0.85)
        if 340 <= nf <= 630 and abs(ctr.x) < 0.48 and -0.55 < ctr.y < 1.95 and ctr.z > 0.85:
            if ctr.y > 0.65:
                ws_frame_parts.append(isl)
            else:
                gobbo_frame_parts.append(isl)
            continue

        # (F) 2x Solid donor waist hatch cover plates -> STRIP so open waist hatches stay 100% unobstructed!
        if 420 <= nf <= 500 and 0.55 < abs(ctr.x) < 0.68 and -6.20 < ctr.y < -5.80 and 0.30 < ctr.z < 0.85:
            dropped_hw += 1
            bpy.data.objects.remove(isl, do_unlink=True)
            continue

        # (G) Dorsal circular D/F loop antenna & mounts (|x| < 0.06, y ~ -4.75, z > 1.25)
        if abs(ctr.x) < 0.06 and -5.00 < ctr.y < -4.50 and ctr.z > 1.25:
            hw_metal.append(isl)
            continue

        # (H) Dorsal radio mast & aerial wire to fin tip (|x| < 0.04, z > 1.35, -7.2 < y < -2.4)
        if 20 <= nf <= 40 and abs(ctr.x) < 0.05 and -7.50 < ctr.y < -2.40 and ctr.z > 1.35:
            hw_dark.append(isl)
            continue

        # (I) 4x Iconic SM.79 horizontal-stabilizer V-bracing struts (0.7 < |x| < 1.4, -9.8 < y < -8.5)
        if 24 <= nf <= 40 and 0.70 < abs(ctr.x) < 1.40 and -9.90 < ctr.y < -8.40 and 0.10 < ctr.z < 0.70:
            hw_metal.append(isl)
            continue

        # (J) 2x Outer-wing pitot tubes (|x| > 9.3, y > 1.0) — trim forward tip to realistic length
        if 18 <= nf <= 32 and abs(ctr.x) > 9.2 and ctr.y > 0.8:
            bm_p = bmesh.new()
            bm_p.from_mesh(isl.data)
            for v in bm_p.verts:
                if v.co.y > 2.05:
                    v.co.y = 2.05
            bm_p.to_mesh(isl.data)
            bm_p.free()
            isl.data.update()
            hw_metal.append(isl)
            continue

        # (K) Forward fixed dorsal 12.7 mm Breda-SAFAT barrel & fairing atop gobbo (y ~ +0.8..+1.15, z ~ +1.61)
        if 24 <= nf <= 48 and abs(ctr.x) < 0.05 and 0.65 < ctr.y < 1.25 and ctr.z > 1.50:
            # Lift +55 mm cleanly to Z = 1.665 m so unsynchronized muzzle clears 1.60 m prop arc by +65 mm!
            isl.data.transform(Matrix.Translation((0.0, 0.0, 0.055)))
            isl.data.update()
            hw_gun.append(isl)
            continue

        # (L) Rear dorsal gobbo static 12.7 mm MG (routed to ExteriorHideCap_dorsal_rear!)
        if 24 <= nf <= 44 and abs(ctr.x) < 0.06 and -1.75 < ctr.y < -0.55 and ctr.z > 1.40:
            dorsal_gun_static.append(isl)
            continue

        # (M) Port waist static 7.7 mm MG (routed to ExteriorHideCap_waist_left!)
        if 24 <= nf <= 44 and ctr.x < -0.60 and -6.20 < ctr.y < -5.70 and 0.35 < ctr.z < 0.75:
            waist_l_gun_static.append(isl)
            continue

        # EVERYTHING ELSE IS UNCONDITIONALLY STRIPPED (fascist fasces discs, fuselage 27-2 codes,
        # fin Savoy cross/royal arms, port nose shield, donor wheels/struts, cockpit junk!)
        dropped_hw += 1
        bpy.data.objects.remove(isl, do_unlink=True)

    print(
        f"[sm79] whitelist kept: blades=(C:{len(prop_blades_c)}, L:{len(prop_blades_l)}, R:{len(prop_blades_r)}) "
        f"ws_frame={len(ws_frame_parts)} gobbo_frame={len(gobbo_frame_parts)} "
        f"exhaust={len(hw_exhaust)} metal={len(hw_metal)} dark={len(hw_dark)} gun={len(hw_gun)} "
        f"dorsal_stat={len(dorsal_gun_static)} waist_l_stat={len(waist_l_gun_static)}; "
        f"STRIPPED={dropped_hw} decal/fasces/code/gear islands"
    )
    assert len(prop_blades_c) == 3, f"Expected 3 center blades, found {len(prop_blades_c)}"
    assert len(prop_blades_l) == 3, f"Expected 3 port blades, found {len(prop_blades_l)}"
    assert len(prop_blades_r) == 3, f"Expected 3 stbd blades, found {len(prop_blades_r)}"

    # 4. Build clean fuselage (joining main hull + gobbo + gondola), carve waist hatches, slice 3-way
    fuse_all = join_objects(fuse_main_parts + [gobbo_obj, gondola_obj], "FuseAll", col_tmp)
    weld_and_orient(fuse_all, dist=0.0012, check_volume=False)
    decimate(fuse_all, 0.27)
    weld_and_orient(fuse_all, dist=0.0012, check_volume=False)
    orient_airframe_outward(fuse_all)

    # Plane-bisect crisp rectangular port & starboard waist gunner hatches (-6.44..-5.46, z in 0.26..0.90)
    # AFTER decimation so all 4 cutout edges stay razor-straight (zero sawtooth zigzag triangles!).
    bm_f = bmesh.new()
    bm_f.from_mesh(fuse_all.data)
    for p_co, p_no in (
        ((0.0, -6.44, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, -5.46, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, 0.0, 0.26), (0.0, 0.0, 1.0)),
        ((0.0, 0.0, 0.90), (0.0, 0.0, 1.0)),
    ):
        w_faces = [
            f for f in bm_f.faces
            if abs(f.calc_center_median().x) > 0.34
            and -7.15 < f.calc_center_median().y < -4.75
            and -0.10 < f.calc_center_median().z < 1.25
            and abs(f.normal.x) > 0.30
        ]
        if w_faces:
            w_verts = list({v for f in w_faces for v in f.verts})
            w_edges = list({e for f in w_faces for e in f.edges})
            bmesh.ops.bisect_plane(
                bm_f, geom=w_faces + w_edges + w_verts,
                plane_co=p_co, plane_no=p_no,
                clear_outer=False, clear_inner=False,
            )
    waist_del = [
        f for f in bm_f.faces
        if abs(f.calc_center_median().x) > 0.40
        and -6.44 < f.calc_center_median().y < -5.46
        and 0.26 < f.calc_center_median().z < 0.90
        and abs(f.normal.x) > 0.45
    ]
    # Measure exact fuselage skin half-width along the hatch rim for flush exterior framing bars
    waist_rim_x = [abs(v.co.x) for f in waist_del for v in f.verts]
    waist_skin_x = (sum(waist_rim_x) / len(waist_rim_x)) if waist_rim_x else 0.595
    if waist_del:
        bmesh.ops.delete(bm_f, geom=waist_del, context="FACES")
        bmesh.ops.delete(bm_f, geom=[v for v in bm_f.verts if not v.link_faces], context="VERTS")
        bm_f.to_mesh(fuse_all.data)
        fuse_all.data.update()
    bm_f.free()

    # Post-decimate cleanup behind forward glazing panes so decimation never leaves stray triangles inside windows
    carve_window_apertures_behind_glass(fuse_all, fwd_glass_parts, max_dist=0.055, inset_margin=0.002)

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

    # 5. Vertical Fin & Rudder (continuous tip outline + vertical sternpost hinge)
    fin_all = join_objects(fin_parts, "FinAll", col_tmp)
    weld_and_orient(fin_all, dist=0.0020, check_volume=False)
    decimate(fin_all, 0.42)
    weld_and_orient(fin_all, dist=0.0015, check_volume=False)
    orient_airframe_outward(fin_all)
    fin_ref = duplicate_mesh(fin_all, "FinNormalRef", col_tmp)

    fin_obj, rudder_obj = bisect_plane_split(
        fin_all, Vector((0.0, RUDDER_HINGE_Y, 1.35)), Vector((0.0, 1.0, 0.0)),
        "Fin", "Rudder", col_ext, keep_normals_from=fin_ref,
    )
    rudder_piv = Vector((0.0, RUDDER_HINGE_Y, 1.35))
    rudder_axis = Vector((0.0, 0.0, 1.0))
    rudder_obj.data.transform(Matrix.Translation(-rudder_piv))
    rudder_obj.data.update()
    rudder_obj.location = rudder_piv

    # 6. Wings, Nacelles & HStab + zero-pivot plane-bisected control surfaces
    wing_isls = separate_welded_islands(named["aileron"], col_tmp, weld_dist=0.001, prefix="WingIsl")
    wing_parts: list[bpy.types.Object] = []
    hstab_parts: list[bpy.types.Object] = []
    for isl in wing_isls:
        mn, mx = obj_bbox(isl)
        ctr = 0.5 * (mn + mx)
        if ctr.y < -5.5:
            hstab_parts.append(isl)
        else:
            wing_parts.append(isl)

    wing_raw = join_objects(wing_parts, "WingRaw", col_tmp)
    weld_and_orient(wing_raw, dist=0.0020, check_volume=False)
    decimate(wing_raw, 0.34)
    weld_and_orient(wing_raw, dist=0.0015, check_volume=False)
    orient_airframe_outward(wing_raw)

    hstab_raw = join_objects(hstab_parts, "HStabRaw", col_tmp)
    weld_and_orient(hstab_raw, dist=0.0020, check_volume=False)
    decimate(hstab_raw, 0.36)
    weld_and_orient(hstab_raw, dist=0.0015, check_volume=False)
    orient_airframe_outward(hstab_raw)

    nac_obj = named["cowl_s1"]
    weld_and_orient(nac_obj, dist=0.0015, check_volume=False)
    decimate(nac_obj, 0.30)
    weld_and_orient(nac_obj, dist=0.0015, check_volume=False)
    orient_airframe_outward(nac_obj)

    mats = create_common_materials(TEX_DIR, "sm79", load_airframe=False)
    mats["wheel_well"] = make_material("wheel_well_grigio", (0.36, 0.40, 0.38), metallic=0.18, roughness=0.58)
    mats["cockpit_dark"] = make_material("cockpit_grigio_azzurro", (0.28, 0.33, 0.32), metallic=0.10, roughness=0.68)

    wing_r, wing_l = bisect_plane_split(wing_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "WingR", "WingL", col_tmp)
    hstab_r, hstab_l = bisect_plane_split(hstab_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "HStabR", "HStabL", col_tmp)
    wing_l_env = duplicate_mesh(wing_l, "WingL_Env", col_tmp)
    wing_r_env = duplicate_mesh(wing_r, "WingR_Env", col_tmp)
    hstab_l_env = duplicate_mesh(hstab_l, "HStabL_Env", col_tmp)
    hstab_r_env = duplicate_mesh(hstab_r, "HStabR_Env", col_tmp)

    # Slotted trailing-edge flaps strictly outboard of engine nacelles (|X| = 3.50..5.85 m, 80% chord -> cove < 15 cm!)
    flp_l_yr, flp_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=3.50, x_tip=5.85, fraction=0.80, y_probe=0.0)
    flp_r_yr, flp_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=3.50, x_tip=5.85, fraction=0.80, y_probe=0.0)
    # Ailerons run outboard of flaps (|X| = 6.08..9.88 m)
    ail_l_yr, ail_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=6.08, x_tip=9.88, fraction=0.74, y_probe=0.2)
    ail_r_yr, ail_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=6.08, x_tip=9.88, fraction=0.74, y_probe=0.2)
    # Elevators run along straight SM.79 HStab hinge seam at Y = -9.66 m (|X| = 0.22..2.68 m)
    el_l_yr, el_l_yt = -9.660, -9.660
    el_r_yr, el_r_yt = -9.660, -9.660

    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1, 6.08, 9.88, ail_l_yr, ail_l_yt,
        [wing_l], [wing_l_env], col_ext, mats["airframe"],
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1, 6.08, 9.88, ail_r_yr, ail_r_yt,
        [wing_r], [wing_r_env], col_ext, mats["airframe"],
    )
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1, 3.50, 5.85, flp_l_yr, flp_l_yt,
        [wing_l], [wing_l_env], col_ext, mats["airframe"],
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1, 3.50, 5.85, flp_r_yr, flp_r_yt,
        [wing_r], [wing_r_env], col_ext, mats["airframe"],
    )
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1, 0.22, 2.68, el_l_yr, el_l_yt,
        [hstab_l], [hstab_l_env], col_ext, mats["airframe"],
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1, 0.22, 2.68, el_r_yr, el_r_yt,
        [hstab_r], [hstab_r_env], col_ext, mats["airframe"],
    )

    wing_static = join_objects(
        [wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove],
        "WingStatic",
        col_tmp,
    )
    hstab_static = join_objects(
        [hstab_l, hstab_r, surf_el_l.cove, surf_el_r.cove],
        "HStabStatic",
        col_tmp,
    )
    set_tag_attribute(wing_static, 1)
    set_tag_attribute(hstab_static, 5)
    set_tag_attribute(nac_obj, 6)
    ext_static = join_objects([wing_static, hstab_static, nac_obj], "ExteriorStatic", col_ext)
    set_smooth_shading(ext_static)

    # 7. Flight-deck `Canopy` glazing + `WindscreenFrame` & aft *gobbo* glazing + frames
    ws_glass = join_objects(fwd_glass_parts, "Canopy", col_ext)
    decimate(ws_glass, 0.16)
    # Orient windscreen glass outward from pilot cabin center (0, 1.05, 0.90)
    bm_wg = bmesh.new()
    bm_wg.from_mesh(ws_glass.data)
    for f in bm_wg.faces:
        if (f.calc_center_median() - Vector((0.0, 1.05, 0.90))).dot(f.normal) < 0.0:
            f.normal_flip()
    bm_wg.to_mesh(ws_glass.data)
    bm_wg.free()
    ws_glass.data.update()
    apply_material(ws_glass, mats["glass"])
    ensure_box_uvs(ws_glass)

    aft_glass = join_objects(aft_glass_parts, "RearCanopyGlass", col_ext)
    decimate(aft_glass, 0.16)
    bm_ag = bmesh.new()
    bm_ag.from_mesh(aft_glass.data)
    for f in bm_ag.faces:
        if (f.calc_center_median() - Vector((0.0, -0.15, 1.15))).dot(f.normal) < 0.0:
            f.normal_flip()
    bm_ag.to_mesh(aft_glass.data)
    bm_ag.free()
    aft_glass.data.update()
    apply_material(aft_glass, mats["glass"])
    ensure_box_uvs(aft_glass)

    ws_frame = join_objects(ws_frame_parts, "WindscreenFrame", col_ext)
    decimate(ws_frame, 0.30)
    gobbo_frame = join_objects(gobbo_frame_parts, "RearCanopyFrame", col_ext)
    decimate(gobbo_frame, 0.30)

    # 8. Tri-Motor Propellers (`Propeller` centre, `PropellerL` port, `PropellerR` stbd)
    spin_isls = separate_welded_islands(named["spinner_c"], col_tmp, weld_dist=0.001, prefix="Spin")
    spin_c = spin_l = spin_r = None
    for s in spin_isls:
        mn, mx = obj_bbox(s)
        cx = 0.5 * (mn.x + mx.x)
        if abs(cx) < 0.5:
            spin_c = s
        elif cx < -1.5:
            spin_l = s
        else:
            spin_r = s
    assert spin_c is not None and spin_l is not None and spin_r is not None, "Expected 3 spinners!"

    spinners_painted: list[bpy.types.Object] = []
    for suffix, spin_obj, blade_list, hub_x, hub_z in (
        ("", spin_c, prop_blades_c, 0.0, 0.0),
        ("L", spin_l, prop_blades_l, -NAC_X, -0.560),
        ("R", spin_r, prop_blades_r, +NAC_X, -0.560),
    ):
        col_tmp.objects.unlink(spin_obj)
        col_ext.objects.link(spin_obj)
        weld_and_orient(spin_obj, dist=0.001, check_volume=False)
        spin_obj.name = f"Spinner{suffix}"
        spin_obj.data.name = f"Spinner{suffix}"

        blades_obj = join_objects(blade_list, f"PropellerBlades{suffix}", col_ext)
        decimate(blades_obj, 0.08)
        weld_and_orient(blades_obj, dist=0.001, check_volume=False)

        b_pts = [v.co for v in blades_obj.data.vertices]
        hub_y = 0.5 * (min(p.y for p in b_pts) + max(p.y for p in b_pts))
        cur_r = max(math.hypot(p.x - hub_x, p.z - hub_z) for p in b_pts)
        r_scale = PROP_TARGET_RADIUS_M / max(cur_r, 0.1)
        bm_b = bmesh.new()
        bm_b.from_mesh(blades_obj.data)
        for v in bm_b.verts:
            v.co.x = hub_x + (v.co.x - hub_x) * r_scale
            v.co.z = hub_z + (v.co.z - hub_z) * r_scale
        bm_b.normal_update()
        bm_b.to_mesh(blades_obj.data)
        bm_b.free()
        blades_obj.data.update()
        apply_material(blades_obj, mats["prop_blade"])
        ensure_box_uvs(blades_obj)

        piv = Vector((hub_x, hub_y, hub_z))
        prop_empty = empty_node(f"Propeller{suffix}", piv, col_ext)
        repivot_and_parent(spin_obj, piv, prop_empty)
        repivot_and_parent(blades_obj, piv, prop_empty)
        spinners_painted.append(spin_obj)

    # 9. Exterior Hardware (collector rings, radial engines, exhausts, pitots, D/F loop, struts, nav lights)
    # Add procedural center-engine lower-starboard exhaust collector pipe
    exh_c = cylinder_between("ExhaustCenter", Vector((0.46, 3.65, -0.58)), Vector((0.48, 2.72, -0.64)), 0.062, col_tmp, vertices=12)
    hw_exhaust.append(exh_c)

    # Twin clean external semi-recessed SM.79 Aerosilurante torpedo crutches (port & starboard belly, X = +-0.34, Y = +0.10)
    for side_tag, sx in (("L", -0.34), ("R", +0.34)):
        crutch_beam = box(f"TorpCrutchBeam_{side_tag}", (sx, 0.10, -0.655), (0.09, 1.68, 0.065), col_tmp)
        shackle_f = box(f"TorpCrutchFwd_{side_tag}", (sx, 0.62, -0.688), (0.14, 0.14, 0.045), col_tmp)
        shackle_a = box(f"TorpCrutchAft_{side_tag}", (sx, -0.42, -0.688), (0.14, 0.14, 0.045), col_tmp)
        hw_dark.extend([crutch_beam, shackle_f, shackle_a])

    # Trim high-density unpainted radial engine & collector-ring hardware cleanly to stay well inside 58k LOD0 budget
    if hw_metal:
        hw_metal_joined = join_objects(hw_metal, "HwMetalJoined", col_tmp)
        decimate(hw_metal_joined, 0.30)
        hw_metal = [hw_metal_joined]
    if hw_exhaust:
        hw_exhaust_joined = join_objects(hw_exhaust, "HwExhaustJoined", col_tmp)
        decimate(hw_exhaust_joined, 0.36)
        hw_exhaust = [hw_exhaust_joined]
    if hw_dark:
        hw_dark_joined = join_objects(hw_dark, "HwDarkJoined", col_tmp)
        decimate(hw_dark_joined, 0.52)
        hw_dark = [hw_dark_joined]

    nav_red = named["nav_1"]
    nav_green = named["nav_-1"]
    col_tmp.objects.unlink(nav_red)
    col_tmp.objects.unlink(nav_green)
    col_ext.objects.link(nav_red)
    col_ext.objects.link(nav_green)
    nav_tail = box("NavLightTail", (0.0, -11.06, 0.56), (0.04, 0.06, 0.07), col_ext)
    apply_material(nav_red, mats["port_lens"])
    apply_material(nav_green, mats["starboard_lens"])
    apply_material(nav_tail, mats["tail_lens"])

    for o in hw_dark:
        apply_material(o, mats["dark"])
    for o in hw_metal:
        apply_material(o, mats["metal_strut"])
    for o in hw_exhaust:
        apply_material(o, mats["hot_steel"])
    for o in hw_gun:
        apply_material(o, mats["gun_metal"])

    # Deep shadowed matte interior waist-compartment partition at X=0 + crisp flush perimeter hatch rims
    # (added AFTER decimation so both open waist ports read as clean dark factory rectangular hatches).
    mats["waist_dark"] = make_material("waist_interior_shadow", (0.06, 0.07, 0.065), metallic=0.05, roughness=0.92)
    waist_part = box("WaistInteriorPartition", (0.0, -5.95, 0.58), (0.03, 1.56, 1.04), col_tmp)
    apply_material(waist_part, mats["waist_dark"])
    waist_rims: list[bpy.types.Object] = []
    for s_tag, sgn in (("L", -1.0), ("R", +1.0)):
        rx = sgn * (waist_skin_x - 0.004)
        for rname, ctr, sz in (
            (f"WaistRimTop_{s_tag}", (rx, -5.95, 0.905), (0.032, 1.01, 0.024)),
            (f"WaistRimBot_{s_tag}", (rx, -5.95, 0.255), (0.032, 1.01, 0.024)),
            (f"WaistRimFwd_{s_tag}", (rx, -5.455, 0.580), (0.032, 0.024, 0.67)),
            (f"WaistRimAft_{s_tag}", (rx, -6.445, 0.580), (0.032, 0.024, 0.67)),
        ):
            rb = box(rname, ctr, sz, col_tmp)
            apply_material(rb, mats["dark"])
            waist_rims.append(rb)

    hw_all = hw_dark + hw_metal + hw_exhaust + hw_gun + [waist_part] + waist_rims + [nav_red, nav_green, nav_tail]
    for o in hw_all:
        ensure_box_uvs(o)
    ext_hw = join_objects(hw_all, "ExteriorHardware", col_ext)
    set_smooth_shading(ext_hw)

    # 10. Exterior crew-station hide caps & articulated exterior turret nodes (ADR-0046)
    # (1) dorsal: aft of dorsal gobbo (Blender (0.0, -1.45, +1.72))
    dr_piv = Vector((0.0, -1.450, 1.720))
    dr_cap = empty_node("ExteriorHideCap_dorsal", dr_piv, col_ext)
    if dorsal_gun_static:
        dr_mesh = join_objects(dorsal_gun_static, "ExteriorDorsalGunStatic", col_ext)
        apply_material(dr_mesh, mats["gun_metal"])
        ensure_box_uvs(dr_mesh)
        repivot_and_parent(dr_mesh, dr_piv, dr_cap)
    else:
        dr_mesh = build_exterior_gun_stub("ExteriorDorsalGunStatic", dr_piv, Vector((0, -0.78, 0.28)), col_ext, mats["gun_metal"])
        repivot_and_parent(dr_mesh, dr_piv, dr_cap)
    dr_yaw = empty_node("ExteriorTurretYaw_dorsal", dr_piv, col_ext)
    empty_node("ExteriorTurretPitch_dorsal", dr_piv, col_ext, parent=dr_yaw)

    # (2) ventral: aft of ventral gondola (Blender (0.0, -5.72, -0.76))
    vn_piv = Vector((0.0, -5.720, -0.760))
    vn_cap = empty_node("ExteriorHideCap_ventral", vn_piv, col_ext)
    vn_mesh = build_exterior_gun_stub("ExteriorVentralGunStatic", vn_piv, Vector((0, -0.75, -0.22)), col_ext, mats["gun_metal"])
    repivot_and_parent(vn_mesh, vn_piv, vn_cap)
    vn_yaw = empty_node("ExteriorTurretYaw_ventral", vn_piv, col_ext)
    empty_node("ExteriorTurretPitch_ventral", vn_piv, col_ext, parent=vn_yaw)

    # (3) waist_l: port waist hatch (Blender (-0.62, -5.95, +0.575))
    wl_piv = Vector((-0.620, -5.950, 0.575))
    wl_cap = empty_node("ExteriorHideCap_waist_l", wl_piv, col_ext)
    if waist_l_gun_static:
        wl_mesh = join_objects(waist_l_gun_static, "ExteriorWaistLeftGunStatic", col_ext)
        apply_material(wl_mesh, mats["gun_metal"])
        ensure_box_uvs(wl_mesh)
        repivot_and_parent(wl_mesh, wl_piv, wl_cap)
    else:
        wl_mesh = build_exterior_gun_stub("ExteriorWaistLeftGunStatic", wl_piv, Vector((-0.60, -0.10, 0.0)), col_ext, mats["gun_metal"])
        repivot_and_parent(wl_mesh, wl_piv, wl_cap)
    wl_yaw = empty_node("ExteriorTurretYaw_waist_l", wl_piv, col_ext)
    empty_node("ExteriorTurretPitch_waist_l", wl_piv, col_ext, parent=wl_yaw)

    # (4) waist_r: starboard waist hatch (Blender (+0.62, -5.95, +0.575))
    wr_piv = Vector((0.620, -5.950, 0.575))
    wr_cap = empty_node("ExteriorHideCap_waist_r", wr_piv, col_ext)
    wr_mesh = build_exterior_gun_stub("ExteriorWaistRightGunStatic", wr_piv, Vector((0.60, -0.10, 0.0)), col_ext, mats["gun_metal"])
    repivot_and_parent(wr_mesh, wr_piv, wr_cap)
    wr_yaw = empty_node("ExteriorTurretYaw_waist_r", wr_piv, col_ext)
    empty_node("ExteriorTurretPitch_waist_r", wr_piv, col_ext, parent=wr_yaw)

    # (5) bombardier: forward ventral gondola glazed viewing pane
    bm_piv = Vector((0.0, -3.750, -0.620))
    bm_cap = empty_node("ExteriorHideCap_bombardier", bm_piv, col_ext)
    bm_glass = box("BombardierGondolaPane", (0.0, -3.66, -0.84), (0.48, 0.62, 0.014), col_ext)
    apply_material(bm_glass, mats["glass"])
    ensure_box_uvs(bm_glass)
    repivot_and_parent(bm_glass, bm_piv, bm_cap)

    # 11. Stage 1 Placeholder Landing Gear & Mandatory Contract Stubs
    main_gear, tail_gear = build_stage1_placeholder_gear(mats, col_ext)
    gear_doors_painted: list[bpy.types.Object] = []
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        strut, tyre, hub, door, wh_ctr = main_gear[side]
        piv = Vector((sgn * NAC_X, 1.188, -0.780))
        gm = empty_node(f"GearMain{side}", piv, col_ext)
        apply_material(strut, mats["metal_strut"])
        apply_material(tyre, mats["tyre"])
        apply_material(hub, mats["metal_hub"])
        ensure_box_uvs(strut)
        ensure_box_uvs(tyre)
        ensure_box_uvs(hub)
        repivot_and_parent(strut, piv, gm)
        repivot_and_parent(door, piv, gm)
        repivot_and_parent(tyre, wh_ctr, gm)
        repivot_and_parent(hub, wh_ctr, gm)
        gear_doors_painted.append(door)

    tw_fork, tw_tyre, tw_hub, tw_ctr = tail_gear
    tw_piv = Vector((0.0, -10.100, 0.080))
    gt = empty_node("GearTail", tw_piv, col_ext)
    apply_material(tw_fork, mats["metal_strut"])
    apply_material(tw_tyre, mats["tyre"])
    apply_material(tw_hub, mats["metal_hub"])
    ensure_box_uvs(tw_fork)
    ensure_box_uvs(tw_tyre)
    ensure_box_uvs(tw_hub)
    repivot_and_parent(tw_fork, tw_piv, gt)
    repivot_and_parent(tw_tyre, tw_ctr, gt)
    repivot_and_parent(tw_hub, tw_ctr, gt)

    # Exterior-only cockpit interior stub & mandatory CockpitInterior + DamageSmokeAnchor
    build_exterior_cockpit_legacy(mats, col_ext)
    cock_root = empty_node("CockpitInterior", (0.0, 1.05, 0.72), col_cock)
    empty_node("CockpitStatic", (0.0, 1.05, 0.72), col_cock, parent=cock_root)
    fl = add_fallback_floor(col_cock, mats, center=(0.0, 1.05, 0.42), size=(0.82, 1.40, 0.04))
    repivot_and_parent(fl, Vector((0.0, 1.05, 0.42)), cock_root)
    add_needle_stubs(col_cock, mats, origin=(0.0, 1.42, 0.88))
    for o in list(col_cock.objects):
        if o.name.startswith("Needle"):
            repivot_and_parent(o, o.location.copy(), cock_root)

    empty_node("DamageSmokeAnchor", (0.0, 3.60, 0.05), col_ext)

    # 12. Purge temporary staging meshes BEFORE UV pack & Cycles bake!
    for o in list(col_tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_tmp)

    # Assign `part_tag` on every painted airframe object (ext_static already has tags 1/5/6!)
    tagged_groups = [
        (0, [fuse_front, fuse_center, fuse_rear]),
        (2, [surf_ail_l.obj, surf_ail_r.obj, surf_el_l.obj, surf_el_r.obj, rudder_obj]),
        (3, spinners_painted),
        (4, [ws_frame, gobbo_frame]),
        (6, gear_doors_painted),
        (7, [fin_obj]),
        (8, [surf_flp_l.obj, surf_flp_r.obj]),
    ]
    painted: list[bpy.types.Object] = [ext_static]
    for tag_val, group in tagged_groups:
        for o in group:
            if o is not None and o.type == "MESH" and len(o.data.polygons) > 0:
                set_tag_attribute(o, tag_val)
                painted.append(o)

    if not fast:
        pack_shared_uv_atlas(painted, margin=0.0025)
        tex_albedo = os.path.join(TEX_DIR, "sm79_paint_albedo.png")
        if reuse_bake and os.path.exists(tex_albedo) and os.path.exists(os.path.join(CACHE_DIR, "pos.npy")):
            print(f"[sm79] --reuse-bake: reusing existing 4K bake & textures in {TEX_DIR}")
        else:
            bake_buffers_and_ao_large(painted, CACHE_DIR, TEX_DIR, pos_offset=POS_OFFSET, size=4096, ao_size=1024, ao_samples=24)
            subprocess.run(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR], check=True)
        airframe_mat = create_common_materials(TEX_DIR, "sm79", load_airframe=True)["airframe"]
        for o in painted:
            apply_material(o, airframe_mat)
    else:
        for o in painted:
            ensure_box_uvs(o)
            apply_material(o, mats["airframe"])

    # Triangulate n-gons & validate clean UVs before skin closure & export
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

    all_pts = [o.matrix_world @ v.co for o in bpy.context.scene.objects if o.type == "MESH" for v in o.data.vertices]
    x0, x1 = min(p.x for p in all_pts), max(p.x for p in all_pts)
    y0, y1 = min(p.y for p in all_pts), max(p.y for p in all_pts)
    z0, z1 = min(p.z for p in all_pts), max(p.z for p in all_pts)
    total_tris = sum(
        len(o.data.loop_triangles)
        for o in bpy.context.scene.objects
        if o.type == "MESH" and (o.data.calc_loop_triangles() or True)
    )
    print(f"[sm79] BBOX: X=[{x0:+.4f}, {x1:+.4f}] (span={x1-x0:.4f}m)")
    print(f"[sm79] BBOX: Y=[{y0:+.4f}, {y1:+.4f}] (length={y1-y0:.4f}m), Z=[{z0:+.4f}, {z1:+.4f}] (H={z1-z0:.4f}m)")
    print(f"[sm79] TOTAL TRIS (Stage 1): {total_tris:,}")
    print(f"[sm79] HINGE AileronL  godot_axis = {godot_axis(surf_ail_l.axis)}")
    print(f"[sm79] HINGE AileronR  godot_axis = {godot_axis(surf_ail_r.axis)}")
    print(f"[sm79] HINGE FlapL     godot_axis = {godot_axis(surf_flp_l.axis)}")
    print(f"[sm79] HINGE FlapR     godot_axis = {godot_axis(surf_flp_r.axis)}")
    print(f"[sm79] HINGE ElevatorL godot_axis = {godot_axis(surf_el_l.axis)}")
    print(f"[sm79] HINGE Rudder    godot_axis = {godot_axis(rudder_axis)}")

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print(f"[sm79] saved {OUT_BLEND}")
    export_aircraft_glb(OUT_GLB)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=DEFAULT_SRC_GLB)
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--reuse-bake", action="store_true")
    args = ap.parse_args(argv)
    fast = args.fast or os.environ.get("AIRCRAFT_FAST", "0") == "1"
    build_sm79(args.source, fast=fast, reuse_bake=args.reuse_bake)


if __name__ == "__main__":
    main()
