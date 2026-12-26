"""Shared Blender helpers for Wave 3 aircraft adaptations (ADR-0015 builder lib).

Handles UV atlas packing, 4K world-position/normal/part-tag emission baking,
2K Cycles AO baking, PBR material creation, axis-plane slicing with
DATA_TRANSFER normals, and Iron Skies contract-node stubs.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


def empty_node(name: str, location, collection: bpy.types.Collection, parent=None):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.25
    obj.location = Vector(location)
    collection.objects.link(obj)
    bpy.context.view_layer.update()
    if parent is not None:
        parent_keep(obj, parent)
    return obj


def parent_keep(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    world = child.matrix_world.copy()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()
    child.matrix_world = world
    bpy.context.view_layer.update()


def repivot_and_parent(obj: bpy.types.Object, pivot: Vector, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    if obj.type == "MESH":
        obj.data.transform(obj.matrix_world)
        obj.data.transform(Matrix.Translation(-pivot))
        obj.data.update()
        obj.matrix_world = Matrix.Identity(4)
    obj.parent = parent
    obj.matrix_parent_inverse = parent.matrix_world.inverted()
    obj.matrix_world = Matrix.Translation(pivot)
    bpy.context.view_layer.update()


def make_material(name: str, rgba, metallic: float = 0.0, roughness: float = 0.5,
                  alpha: float | None = None, emission=None) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (rgba[0], rgba[1], rgba[2], 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if alpha is not None and alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND" if hasattr(mat, "blend_method") else "HASHED"
        bsdf.inputs["IOR"].default_value = 1.49
        bsdf.inputs["Specular IOR Level"].default_value = 0.65
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission[:3], 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission[3] if len(emission) > 3 else 1.0
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_airframe_material(name: str, tex_dir: str, prefix: str) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def load_img(fn: str, non_color: bool = False):
        p = os.path.join(tex_dir, fn)
        img = bpy.data.images.load(p, check_existing=True)
        img.colorspace_settings.name = "Non-Color" if non_color else "sRGB"
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        return node

    alb = load_img(f"{prefix}_paint_albedo.png", non_color=False)
    nrm = load_img(f"{prefix}_camo_normal.png", non_color=True)
    orm = load_img(f"{prefix}_camo_orm.png", non_color=True)
    ao = load_img(f"{prefix}_camo_ao.png", non_color=True)
    # Mix AO into base color via unused ORM R/Separate or keep separate AO image for glTF
    nt.links.new(alb.outputs["Color"], bsdf.inputs["Base Color"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    nrm_map = nt.nodes.new("ShaderNodeNormalMap")
    nrm_map.inputs["Strength"].default_value = 1.0
    nt.links.new(nrm.outputs["Color"], nrm_map.inputs["Color"])
    nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])
    # Attach glTF Settings node group so glTF exporter writes occlusionTexture
    ng_name = "glTF Settings"
    ng = bpy.data.node_groups.get(ng_name)
    if ng is None:
        ng = bpy.data.node_groups.new(ng_name, "ShaderNodeTree")
        ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    grp = nt.nodes.new("ShaderNodeGroup")
    grp.node_tree = ng
    nt.links.new(ao.outputs["Color"], grp.inputs["Occlusion"])
    return mat


def create_common_materials(tex_dir: str, prefix: str, load_airframe: bool = True) -> dict[str, bpy.types.Material]:
    return {
        "airframe": make_airframe_material("airframe", tex_dir, prefix) if load_airframe else make_material("airframe_tmp", (0.5, 0.5, 0.5)),
        "glass": make_material("glass", (0.76, 0.84, 0.86), metallic=0.0, roughness=0.03, alpha=0.14),
        "prop_blade": make_material("prop_blade", (0.045, 0.045, 0.048), metallic=0.18, roughness=0.42),
        "tyre": make_material("tyre", (0.055, 0.055, 0.058), metallic=0.0, roughness=0.86),
        "metal_hub": make_material("metal_hub", (0.48, 0.50, 0.52), metallic=0.85, roughness=0.35),
        "metal_strut": make_material("metal_strut", (0.40, 0.42, 0.44), metallic=0.72, roughness=0.40),
        "chrome": make_material("chrome", (0.86, 0.88, 0.90), metallic=1.0, roughness=0.10),
        "hot_steel": make_material("hot_steel", (0.14, 0.11, 0.09), metallic=0.75, roughness=0.58),
        "exhaust_bore": make_material("exhaust_bore", (0.02, 0.02, 0.02), metallic=0.2, roughness=0.92),
        "dark": make_material("dark", (0.05, 0.052, 0.055), metallic=0.15, roughness=0.75),
        "cockpit_dark": make_material("cockpit_dark", (0.07, 0.078, 0.072), metallic=0.1, roughness=0.78),
        "wheel_well": make_material("wheel_well", (0.20, 0.24, 0.19), metallic=0.15, roughness=0.72),
        "gun_metal": make_material("gun_metal", (0.11, 0.115, 0.12), metallic=0.85, roughness=0.42),
        "needle": make_material("needle", (0.92, 0.92, 0.88), metallic=0.0, roughness=0.5),
        "port_lens": make_material("port_lens", (0.85, 0.08, 0.06), metallic=0.0, roughness=0.15, emission=(0.85, 0.08, 0.06, 0.5)),
        "starboard_lens": make_material("starboard_lens", (0.08, 0.72, 0.18), metallic=0.0, roughness=0.15, emission=(0.08, 0.72, 0.18, 0.5)),
        "tail_lens": make_material("tail_lens", (0.95, 0.93, 0.85), metallic=0.0, roughness=0.15, emission=(0.95, 0.93, 0.85, 0.5)),
    }


def apply_material(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def set_tag_attribute(obj: bpy.types.Object, tag_value: int) -> None:
    mesh = obj.data
    attr = mesh.attributes.get("part_tag")
    if attr is None:
        attr = mesh.attributes.new(name="part_tag", type="FLOAT", domain="POINT")
    vals = np.full(len(mesh.vertices), float(tag_value), dtype=np.float32)
    attr.data.foreach_set("value", vals)


def join_objects(objs: list[bpy.types.Object], name: str, collection: bpy.types.Collection) -> bpy.types.Object:
    valid = [o for o in objs if o is not None and o.type == "MESH" and len(o.data.polygons) > 0]
    if not valid:
        bm = bmesh.new()
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        return obj
    bpy.ops.object.select_all(action="DESELECT")
    for o in valid:
        o.select_set(True)
    bpy.context.view_layer.objects.active = valid[0]
    if len(valid) > 1:
        bpy.ops.object.join()
    out = bpy.context.view_layer.objects.active
    out.name = name
    out.data.name = name
    for c in list(out.users_collection):
        c.objects.unlink(out)
    collection.objects.link(out)
    return out


def duplicate_mesh(obj: bpy.types.Object, name: str, collection: bpy.types.Collection) -> bpy.types.Object:
    dup = obj.copy()
    dup.data = obj.data.copy()
    dup.name = name
    dup.data.name = name
    collection.objects.link(dup)
    return dup


def slice_by_predicate(src: bpy.types.Object, name: str, pred: Callable[[Vector], bool],
                       collection: bpy.types.Collection, keep_normals_from=None) -> bpy.types.Object:
    dup = duplicate_mesh(src, name, collection)
    mw = dup.matrix_world
    bm = bmesh.new()
    bm.from_mesh(dup.data)
    bm.faces.ensure_lookup_table()
    to_del = [f for f in bm.faces if not pred(mw @ f.calc_center_median())]
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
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


def set_smooth_shading(obj: bpy.types.Object) -> None:
    if obj.type != "MESH" or len(obj.data.polygons) == 0:
        return
    vals = [True] * len(obj.data.polygons)
    obj.data.polygons.foreach_set("use_smooth", vals)
    obj.data.update()


def pack_shared_uv_atlas(objs: list[bpy.types.Object], margin: float = 0.0025) -> None:
    valid = [o for o in objs if o.type == "MESH" and len(o.data.polygons) > 0]
    bpy.ops.object.select_all(action="DESELECT")
    for o in valid:
        o.select_set(True)
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap")
        else:
            # Unify UV layer name across imported & procedural meshes so join_objects()
            # inside bake_buffers_and_ao() merges all islands into one UVMap.
            while len(o.data.uv_layers) > 1:
                o.data.uv_layers.remove(o.data.uv_layers[-1])
            o.data.uv_layers[0].name = "UVMap"
        o.data.uv_layers.active_index = 0
    bpy.context.view_layer.objects.active = valid[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=margin, area_weight=0.0, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(margin=margin, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")


def bake_buffers_and_ao(objs: list[bpy.types.Object], cache_dir: str, tex_dir: str,
                        prefix: str, size: int = 2048, ao_size: int = 1024,
                        ao_samples: int = 32) -> None:
    """Bake UV-space pos/nrm/tag .npy arrays + Cycles AO raw PNG via a merged proxy."""
    os.makedirs(cache_dir, exist_ok=True)
    os.makedirs(tex_dir, exist_ok=True)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 16
    scene.render.bake.margin_type = "EXTEND"

    # Build temporary merged proxy preserving world transforms, UVs, and part_tag
    tmp_col = bpy.data.collections.new("TmpBake")
    scene.collection.children.link(tmp_col)
    copies = []
    for o in objs:
        if o.type != "MESH" or len(o.data.polygons) == 0:
            continue
        c = o.copy()
        c.data = o.data.copy()
        tmp_col.objects.link(c)
        c.parent = None
        c.matrix_world = o.matrix_world.copy()
        copies.append(c)
    proxy = join_objects(copies, "SkinBakeProxy", tmp_col)
    # Apply world transform so geometry pos matches Blender world coordinates
    proxy.data.transform(proxy.matrix_world)
    proxy.matrix_world = Matrix.Identity(4)
    proxy.data.update()

    # The proxy lies exactly on its sources: left visible, they stop AO rays at random and draw a
    # marbled pattern. Glass must not darken the frames under it either.
    hidden = [o for o in scene.objects if o is not proxy and not o.hide_render and (
        o in objs or (o.type == "MESH" and any(m and "glass" in m.name.lower() for m in o.data.materials)))]
    for o in hidden:
        o.hide_render = True

    # 1. AO bake
    scene.cycles.samples = ao_samples
    ao_img = bpy.data.images.new("BakeAO", width=ao_size, height=ao_size, alpha=False, float_buffer=False)
    mat = bpy.data.materials.new("TmpBakeMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    img_node = nt.nodes.new("ShaderNodeTexImage")
    img_node.image = ao_img
    proxy.data.materials.clear()
    proxy.data.materials.append(mat)
    bpy.ops.object.select_all(action="DESELECT")
    proxy.select_set(True)
    bpy.context.view_layer.objects.active = proxy
    nt.nodes.active = img_node
    scene.render.bake.use_clear = True
    bpy.ops.object.bake(type="AO")
    ao_path = os.path.join(cache_dir, "ao_raw.png")
    ao_img.filepath_raw = ao_path
    ao_img.file_format = "PNG"
    ao_img.save()
    shutil_ao = os.path.join(tex_dir, f"{prefix}_camo_ao.png")
    ao_img.filepath_raw = shutil_ao
    ao_img.save()
    bpy.data.images.remove(ao_img)

    # 2. Emit bakes: pos, nrm, tag (32-bit float!)
    scene.cycles.samples = 1

    def emit_bake(setup_fn, out_npy: str, channels: int = 3):
        img = bpy.data.images.new("TmpEmit", width=size, height=size, alpha=True, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        nt.nodes.clear()
        o_node = nt.nodes.new("ShaderNodeOutputMaterial")
        e_node = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(e_node.outputs["Emission"], o_node.inputs["Surface"])
        setup_fn(nt.nodes, nt.links, e_node)
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img
        nt.nodes.active = tn
        bpy.ops.object.bake(type="EMIT")
        px = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        arr = px.reshape((size, size, 4))[::-1, :, :channels].copy()
        np.save(out_npy, arr)
        bpy.data.images.remove(img)

    def setup_pos(nodes, links, e):
        g = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (10.0, 10.0, 10.0)
        links.new(g.outputs["Position"], add.inputs[0])
        links.new(add.outputs["Vector"], e.inputs["Color"])

    def setup_nrm(nodes, links, e):
        g = nodes.new("ShaderNodeNewGeometry")
        mul = nodes.new("ShaderNodeVectorMath")
        mul.operation = "SCALE"
        mul.inputs["Scale"].default_value = 0.5
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (0.5, 0.5, 0.5)
        links.new(g.outputs["Normal"], mul.inputs[0])
        links.new(mul.outputs["Vector"], add.inputs[0])
        links.new(add.outputs["Vector"], e.inputs["Color"])

    def setup_tag(nodes, links, e):
        a = nodes.new("ShaderNodeAttribute")
        a.attribute_name = "part_tag"
        div = nodes.new("ShaderNodeMath")
        div.operation = "DIVIDE"
        div.inputs[1].default_value = 10.0
        links.new(a.outputs["Fac"], div.inputs[0])
        links.new(div.outputs["Value"], e.inputs["Color"])

    emit_bake(setup_pos, os.path.join(cache_dir, "pos.npy"), 3)
    emit_bake(setup_nrm, os.path.join(cache_dir, "nrm.npy"), 3)
    emit_bake(setup_tag, os.path.join(cache_dir, "tag.npy"), 1)
    print(f"[wave3] baked {cache_dir} pos/nrm/tag ({size}x{size}) + AO ({ao_size}x{ao_size})")

    for o in hidden:
        o.hide_render = False
    bpy.data.objects.remove(proxy, do_unlink=True)
    bpy.data.materials.remove(mat, do_unlink=True)
    bpy.data.collections.remove(tmp_col)


def add_needle_stubs(cockpit_col: bpy.types.Collection, mats: dict[str, bpy.types.Material],
                     origin: tuple[float, float, float] = (0.0, 0.45, 0.35)) -> None:
    names = ("NeedleAirspeed", "NeedleAltimeter", "NeedleCoolant",
             "NeedleFuel", "NeedleManifold", "NeedleOil", "NeedleRpm")
    for i, nm in enumerate(names):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=0.002, radius2=0.0005, depth=0.025)
        mesh = bpy.data.meshes.new(nm)
        bm.to_mesh(mesh)
        bm.free()
        mesh.uv_layers.new(name="UVMap")
        obj = bpy.data.objects.new(nm, mesh)
        obj.location = Vector((origin[0] + (i - 3) * 0.015, origin[1], origin[2]))
        apply_material(obj, mats["needle"])
        cockpit_col.objects.link(obj)


def add_fallback_floor(cockpit_col: bpy.types.Collection, mats: dict[str, bpy.types.Material],
                       center=(0.0, -0.1, -0.15), size=(0.55, 0.85, 0.04)) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((size[0], size[1], size[2], 1.0)))
    mesh = bpy.data.meshes.new("FallbackFloor")
    bm.to_mesh(mesh)
    bm.free()
    mesh.uv_layers.new(name="UVMap")
    obj = bpy.data.objects.new("FallbackFloor", mesh)
    obj.location = Vector(center)
    apply_material(obj, mats["cockpit_dark"])
    cockpit_col.objects.link(obj)
    return obj


def export_aircraft_glb(out_path: str) -> None:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_apply=False,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
    )
    print(f"[wave3] exported {out_path}")
