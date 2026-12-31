"""Shared Blender geometry, island-extraction, decal-stripping, and 4K bake helpers for WW1 aircraft.

Used by `build_fokker_dr1.py`, `build_albatros_dva.py`, `build_nieuport17.py`,
`build_sopwith_triplane.py`, and `build_sopwith_camel.py` (ADR-0072 / Specs 0176–0177).
Strips 100% of bundled donor materials, textures, UVs, and floating 3D decal polygons
prior to skinning; authors original ADR-0015 contract hierarchies and 4K PBR geometry maps.
"""

from __future__ import annotations

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    box,
    cylinder_between,
    join_meshes,
    mesh_object,
    tube_from_points,
)


def empty(name: str, location, collection: bpy.types.Collection) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.16
    obj.location = location
    return obj


def parent_keep(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Stamp per-corner `part_tag` (tag_id / 10.0) before joining sub-meshes."""
    col_attr = obj.data.color_attributes.get("part_tag")
    if col_attr is None:
        col_attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = (tag_id / 10.0, 1.0, 0.0, 1.0)
    for d in col_attr.data:
        d.color = val


def ensure_outward_winding(bm: bmesh.types.BMesh) -> None:
    """Orient every manifold connected shell independently so outward normals never flip."""
    bm.faces.ensure_lookup_table()
    visited: set[int] = set()
    for seed in bm.faces:
        if seed.index in visited:
            continue
        comp: list[bmesh.types.BMFace] = []
        stack = [seed]
        visited.add(seed.index)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                if len(e.link_faces) != 2:
                    continue
                for nf in e.link_faces:
                    if nf.index not in visited:
                        visited.add(nf.index)
                        stack.append(nf)
        if not comp:
            continue
        bmesh.ops.recalc_face_normals(bm, faces=comp)
        bm.normal_update()
        area_sum = 0.0
        ctr = Vector((0.0, 0.0, 0.0))
        for f in comp:
            a = f.calc_area()
            ctr += f.calc_center_median() * a
            area_sum += a
        if area_sum <= 1e-10:
            continue
        ctr /= area_sum
        flux = 0.0
        for f in comp:
            flux += (f.calc_center_median() - ctr).dot(f.normal) * f.calc_area()
        if flux < -1e-6:
            bmesh.ops.reverse_faces(bm, faces=comp)
    bm.normal_update()


def extract_islands(
    obj: bpy.types.Object,
    m_align: Matrix,
    weld_dist: float = 0.0005,
    sample_palette_rgb: bool = False,
) -> list[dict]:
    """Extract welded connected-component islands in aligned world space.

    When `sample_palette_rgb=True`, records each island's coarse palette RGB tuple
    strictly for automated geometric part/decal classification before ALL source
    materials, images, and UVs are purged via `reset_scene()`.
    """
    px = None
    w = h = 0
    if sample_palette_rgb and obj.data.materials:
        mat = obj.data.materials[0]
        if mat and mat.use_nodes:
            for node in mat.node_tree.nodes:
                if node.type == "TEX_IMAGE" and node.image is not None:
                    import numpy as np

                    img = node.image
                    w, h = img.size
                    if w > 0 and h > 0:
                        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
                    break

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv_lay = bm.loops.layers.uv.active if px is not None else None
    bm.transform(m_align @ obj.matrix_world)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    visited: set[int] = set()
    islands: list[dict] = []
    for f0 in bm.faces:
        if f0.index in visited:
            continue
        stack = [f0]
        visited.add(f0.index)
        comp_f: list[bmesh.types.BMFace] = []
        while stack:
            cur = stack.pop()
            comp_f.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)

        comp_v_map: dict[int, int] = {}
        coords: list[Vector] = []
        faces: list[tuple[int, ...]] = []
        for fc in comp_f:
            f_idx = []
            for v in fc.verts:
                ni = comp_v_map.get(v.index)
                if ni is None:
                    ni = len(coords)
                    comp_v_map[v.index] = ni
                    coords.append(v.co.copy())
                f_idx.append(ni)
            faces.append(tuple(f_idx))

        rgb = (-1, -1, -1)
        if px is not None and uv_lay is not None and comp_f[0].loops:
            uv = comp_f[0].loops[0][uv_lay].uv
            u = int(min(max(uv.x % 1.0, 0.0), 0.9999) * (w - 1))
            v = int(min(max(uv.y % 1.0, 0.0), 0.9999) * (h - 1))
            c = px[v, u, :3]
            rgb = (int(c[0] * 255), int(c[1] * 255), int(c[2] * 255))

        lo = Vector((min(p.x for p in coords), min(p.y for p in coords), min(p.z for p in coords)))
        hi = Vector((max(p.x for p in coords), max(p.y for p in coords), max(p.z for p in coords)))
        islands.append({
            "coords": coords,
            "faces": faces,
            "min": lo,
            "max": hi,
            "size": hi - lo,
            "ctr": 0.5 * (lo + hi),
            "n_faces": len(faces),
            "rgb": rgb,
        })

    bm.free()
    islands.sort(key=lambda d: -d["n_faces"])
    return islands


def make_mesh_from_islands(
    name: str,
    island_list: list[dict],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector | None = None,
    decimate_ratio: float = 1.0,
    smooth: bool = True,
    split_angle_deg: float = 42.0,
    weld_dist: float = 0.0012,
    recalc_normals: bool = True,
    part_tag: int | None = None,
) -> bpy.types.Object:
    """Create a clean Blender mesh from islands with optional decimation & outward normals."""
    piv = Vector(pivot) if pivot is not None else Vector((0.0, 0.0, 0.0))
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    offset = 0
    for isl in island_list:
        for p in isl["coords"]:
            verts.append((p.x - piv.x, p.y - piv.y, p.z - piv.z))
        for f in isl["faces"]:
            faces.append(tuple(i + offset for i in f))
        offset += len(isl["coords"])

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    degen = [f for f in bm.faces if f.calc_area() < 1e-8]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context="FACES")
    if recalc_normals:
        ensure_outward_winding(bm)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.location = piv
    obj.data.materials.append(mat)

    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True

    if 0.01 < decimate_ratio < 0.995 and len(obj.data.polygons) > 40:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = decimate_ratio
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)

    if smooth and split_angle_deg < 179.0 and len(obj.data.polygons) > 0:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(split_angle_deg)
        es.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es.name)

    if part_tag is not None:
        set_part_tag(obj, part_tag)
    return obj


def bisect_y_segment(
    src_obj: bpy.types.Object,
    ref_obj: bpy.types.Object | None,
    name: str,
    y_min: float | None,
    y_max: float | None,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    part_tag: int | None = 0,
) -> bpy.types.Object:
    """Slice *src_obj* cleanly to y in [y_min, y_max] with transferred smooth seam normals."""
    dup = src_obj.copy()
    dup.data = src_obj.data.copy()
    dup.name = name
    collection.objects.link(dup)

    bm = bmesh.new()
    bm.from_mesh(dup.data)
    mw = dup.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)

    if y_min is not None:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, dist=1e-5,
            plane_co=(0.0, y_min, 0.0), plane_no=(0.0, 1.0, 0.0),
            clear_inner=True, clear_outer=False,
        )
    if y_max is not None:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, dist=1e-5,
            plane_co=(0.0, y_max, 0.0), plane_no=(0.0, 1.0, 0.0),
            clear_inner=False, clear_outer=True,
        )

    degen = [f for f in bm.faces if f.calc_area() < 1e-8]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context="FACES")
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.transform(mwi)
    bm.to_mesh(dup.data)
    bm.free()
    dup.data.update()

    dup.data.materials.clear()
    dup.data.materials.append(mat)
    for poly in dup.data.polygons:
        poly.use_smooth = True

    if ref_obj is not None and len(dup.data.polygons) > 0:
        bpy.ops.object.select_all(action="DESELECT")
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        dt = dup.modifiers.new("SmoothSeam", "DATA_TRANSFER")
        dt.object = ref_obj
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.modifier_apply(modifier=dt.name)

    if part_tag is not None:
        set_part_tag(dup, part_tag)
    return dup


def split_elevator_x_halves(
    src_obj: bpy.types.Object,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    hinge_y: float,
    hinge_z: float,
    part_tag: int = 2,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Bisect a single-piece horizontal elevator at X=0 into `ElevatorL` and `ElevatorR`."""
    out = []
    for name, keep_pos_x in (("ElevatorL", False), ("ElevatorR", True)):
        dup = src_obj.copy()
        dup.data = src_obj.data.copy()
        dup.name = name
        collection.objects.link(dup)

        bm = bmesh.new()
        bm.from_mesh(dup.data)
        bm.transform(dup.matrix_world)
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, dist=1e-5,
            plane_co=(0.0, 0.0, 0.0), plane_no=(1.0, 0.0, 0.0),
            clear_inner=keep_pos_x, clear_outer=not keep_pos_x,
        )
        degen = [f for f in bm.faces if f.calc_area() < 1e-8]
        if degen:
            bmesh.ops.delete(bm, geom=degen, context="FACES")
        orphan = [v for v in bm.verts if not v.link_faces]
        if orphan:
            bmesh.ops.delete(bm, geom=orphan, context="VERTS")
        xs = [v.co.x for v in bm.verts]
        cx = 0.5 * (min(xs) + max(xs)) if xs else (0.5 if keep_pos_x else -0.5)
        piv = Vector((cx, hinge_y, hinge_z))
        for v in bm.verts:
            v.co -= piv
        bm.to_mesh(dup.data)
        bm.free()
        dup.data.update()
        dup.matrix_world = Matrix.Identity(4)
        dup.location = piv
        dup.data.materials.clear()
        dup.data.materials.append(mat)
        for poly in dup.data.polygons:
            poly.use_smooth = True
        set_part_tag(dup, part_tag)
        out.append(dup)
    return out[0], out[1]


def fit_control_surface_hinge(isls: list[dict], le_inset: float = 0.018) -> tuple[Vector, Vector]:
    """Fit straight leading-edge hinge pivot and unit axis (+X) for an aileron/elevator."""
    pts = [p for isl in isls for p in isl["coords"]]
    xs = sorted(abs(p.x) for p in pts)
    sgn = 1.0 if (sum(p.x for p in pts) / len(pts)) >= 0.0 else -1.0
    x0, x1 = sgn * xs[int(0.08 * len(xs))], sgn * xs[int(0.92 * len(xs))]
    ends = []
    for xq in (x0, x1):
        band = [p for p in pts if abs(p.x - xq) < 0.14]
        if not band:
            band = [p for p in pts if abs(p.x - xq) < 0.30]
        y_max = max(p.y for p in band)
        nose = [p for p in band if p.y >= y_max - 0.05]
        cx = sum(p.x for p in nose) / len(nose)
        cy = y_max - le_inset
        cz = 0.5 * (max(p.z for p in nose) + min(p.z for p in nose))
        ends.append(Vector((cx, cy, cz)))
    d = (ends[1] - ends[0]).normalized()
    if d.x < 0.0:
        d = -d
    return 0.5 * (ends[0] + ends[1]), d


def build_ww1_windscreen(
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    ws_bot_z: float,
    ws_top_z: float,
    ctr_hw_bot: float,
    ctr_hw_top: float,
    ctr_y_bot: float,
    ctr_y_top: float,
    side_hw_bot: float,
    side_hw_top: float,
    side_y_bot: float,
    side_y_top: float,
    frame_mat_key: str = "brass",
) -> tuple[bpy.types.Object, list[bpy.types.Object]]:
    """Build compact 3-panel WW1 open-cockpit triplex aero windscreen (`Canopy` + frames)."""
    bl = (-side_hw_bot, side_y_bot, ws_bot_z)
    fl = (-ctr_hw_bot, ctr_y_bot, ws_bot_z)
    fr = (ctr_hw_bot, ctr_y_bot, ws_bot_z)
    br = (side_hw_bot, side_y_bot, ws_bot_z)

    tl = (-side_hw_top, side_y_top, ws_top_z)
    ufl = (-ctr_hw_top, ctr_y_top, ws_top_z)
    ufr = (ctr_hw_top, ctr_y_top, ws_top_z)
    tr = (side_hw_top, side_y_top, ws_top_z)

    verts = [bl, fl, fr, br, tl, ufl, ufr, tr]
    faces = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6)]
    glass = mesh_object("Canopy", verts, faces, exterior, mats["glass"], smooth=False)
    bm = bmesh.new()
    bm.from_mesh(glass.data)
    y_ref = side_y_bot - 0.25
    z_ref = ws_bot_z - 0.08
    for f in bm.faces:
        ctr = f.calc_center_median()
        out_hint = Vector((ctr.x, ctr.y - y_ref, ctr.z - z_ref))
        if f.normal.dot(out_hint) < 0.0:
            f.normal_flip()
    bm.to_mesh(glass.data)
    bm.free()

    fmat = mats.get(frame_mat_key, mats["dark"])
    r_f = 0.0065
    frames: list[bpy.types.Object] = [
        tube_from_points("ExtWsTopRail", [tl, ufl, ufr, tr], r_f, exterior, fmat, resolution=2),
        tube_from_points("ExtWsBotRail", [bl, fl, fr, br], r_f * 1.12, exterior, fmat, resolution=2),
        cylinder_between("ExtWsPostOL", bl, tl, r_f, exterior, fmat, vertices=8),
        cylinder_between("ExtWsPostIL", fl, ufl, r_f * 0.88, exterior, fmat, vertices=8),
        cylinder_between("ExtWsPostIR", fr, ufr, r_f * 0.88, exterior, fmat, vertices=8),
        cylinder_between("ExtWsPostOR", br, tr, r_f, exterior, fmat, vertices=8),
    ]
    return glass, frames


def build_legacy_cockpit_fallback(
    cockpit_col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    center_y: float,
    floor_z: float,
    panel_y: float,
    panel_z: float,
) -> bpy.types.Object:
    """Minimal CockpitInterior fallback node (hidden whenever hero cockpit is active)."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit_col)
    parts = [
        box("FallbackFloor", (0.0, center_y, floor_z), (0.48, 0.62, 0.03), cockpit_col, mats["cockpit_dark"]),
        box("FallbackPanel", (0.0, panel_y, panel_z), (0.44, 0.03, 0.24), cockpit_col, mats["cockpit_dark"]),
        box("FallbackSeat", (0.0, center_y - 0.18, floor_z + 0.34), (0.36, 0.05, 0.38), cockpit_col, mats["leather"]),
    ]
    joined = join_meshes("CockpitFallbackMesh", parts, cockpit_col)
    parent_keep(joined, root)
    return root


def ensure_placeholder_png(path: str, rgba: tuple[float, float, float, float]) -> None:
    if os.path.isfile(path):
        return
    img = bpy.data.images.new("_ph", width=16, height=16, alpha=False)
    img.pixels = list(rgba) * (16 * 16)
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def bake_geometry_buffers(
    objects: list[bpy.types.Object],
    out_dir: str,
    tag_prefix: str = "ww1",
    size: int = 4096,
) -> None:
    """Bake 4K UV-space world Position (+10 m offset), Normal, and PartTag buffers via Cycles EMIT."""
    import numpy as np

    collection = objects[0].users_collection[0]
    copies: list[bpy.types.Object] = []
    for obj in objects:
        airframe_slots = {
            i for i, m in enumerate(obj.data.materials) if m and m.name == "airframe"
        }
        if not airframe_slots:
            continue
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.parent = None
        copy.matrix_world = obj.matrix_world.copy()
        copy.hide_render = False
        collection.objects.link(copy)

        bm = bmesh.new()
        bm.from_mesh(copy.data)
        drop = [f for f in bm.faces if f.material_index not in airframe_slots]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(copy.data)
        bm.free()
        if len(copy.data.polygons) == 0:
            bpy.data.objects.remove(copy, do_unlink=True)
            continue

        col_attr = copy.data.color_attributes.get("part_tag")
        if col_attr is None:
            name = obj.name
            if name.startswith("Fuselage"):
                base_tag = 0
            elif name in ("ElevatorL", "ElevatorR"):
                base_tag = 2
            elif name == "Rudder":
                base_tag = 3
            elif name.startswith("Aileron"):
                base_tag = 4
            elif name.startswith("Gear"):
                base_tag = 5
            else:
                base_tag = 1
            col_attr = copy.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
            val = (base_tag / 10.0, 1.0, 0.0, 1.0)
            for d in col_attr.data:
                d.color = val
        copies.append(copy)

    bpy.ops.object.select_all(action="DESELECT")
    for c in copies:
        c.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    proxy = bpy.context.view_layer.objects.active
    proxy.name = "SkinBakeProxy"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 16
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.use_clear = True

    hidden_state = [(o, o.hide_render) for o in bpy.data.objects if o is not proxy]
    for o, _ in hidden_state:
        o.hide_render = True
    proxy.hide_render = False

    def run_emit_bake(mat_name: str, setup_fn, out_npy: str, channels: int = 3) -> None:
        mat = bpy.data.materials.new(mat_name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        out_node = nodes.new("ShaderNodeOutputMaterial")
        emit = nodes.new("ShaderNodeEmission")
        links.new(emit.outputs["Emission"], out_node.inputs["Surface"])
        setup_fn(nodes, links, emit)

        img = bpy.data.images.new(f"Bake_{mat_name}", width=size, height=size, alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        tex_node = nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nodes.active = tex_node

        proxy.data.materials.clear()
        proxy.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        proxy.select_set(True)
        bpy.context.view_layer.objects.active = proxy
        bpy.ops.object.bake(type="EMIT")

        buf = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        arr = buf.reshape((size, size, 4))[::-1, :, :channels].copy()
        np.save(out_npy, arr)
        bpy.data.images.remove(img)
        bpy.data.materials.remove(mat)
        print(f"[{tag_prefix}] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (10.0, 10.0, 10.0)
        links.new(geom.outputs["Position"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_nrm(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "SCALE"
        scale.inputs["Scale"].default_value = 0.5
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (0.5, 0.5, 0.5)
        links.new(geom.outputs["Normal"], scale.inputs[0])
        links.new(scale.outputs["Vector"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_tag(nodes, links, emit):
        attr = nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "part_tag"
        links.new(attr.outputs["Color"], emit.inputs["Color"])

    run_emit_bake("BakePos", setup_pos, os.path.join(out_dir, "pos.npy"), channels=3)
    run_emit_bake("BakeNrm", setup_nrm, os.path.join(out_dir, "nrm.npy"), channels=3)
    run_emit_bake("BakeTag", setup_tag, os.path.join(out_dir, "tag.npy"), channels=2)

    for o, st in hidden_state:
        o.hide_render = st
    bpy.data.objects.remove(proxy, do_unlink=True)
    scene.render.engine = prev_engine
