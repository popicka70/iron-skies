"""Build the photoreal Mitsubishi G4M1 Model 11 ("Betty", `g4m1`) exterior from CC0 1.0 donor GLB.

Adapts the unpacked CC0 1.0 donor ("Mitsubishi G4M — T1-323" by mgg8 / airmuseums.co.uk,
Sketchfab `52df65347ae54a028586dbf90e2492a3`, SHA-256 `7fcf39dd17fadba8`) into the Iron
Skies Blender datum (+Y nose, +X starboard, +Z up, CoG at origin, thrust axis Z = 0.000 m,
exact 24.890 m span x 19.970 m airframe length):
- Strips 100% of bundled materials, 16 embedded textures, UVs, 4 floating 3D wing
  Hinomaru discs, 4 floating 3D fuselage Hinomaru discs/rings, 6 floating 3D fin letters,
  raw donor gear/doors/well-plates, and raw donor cockpit/crew placeholders.
- Rotates Rz(180 deg) then levels -5.79 deg from three-point tail-dragger stance to flight
  datum, aligns twin Kasei 11 thrust axes to Z = 0.000 m and CoG to origin, and normalizes
  to published 24.890 m span x 19.970 m fuselage length (scaling on airframe glazing, not
  protruding gun barrels).
- Rescales twin 3-blade Hamilton-Sumitomo propellers (`PropellerL`/`PropellerR`) to exact
  3.400 m diameter (R = 1.700 m) centered on twin MK4A Kasei 11 14-cylinder radials.
- Slices `FuselageFront`/`FuselageCenter`/`FuselageRear`, `Fin`, and exact plane-bisected
  zero-pivot `AileronL/R`, nacelle-slotted split `FlapL/R`, `ElevatorL/R`, and vertical
  sternpost `Rudder` with sealed coves (`Pivot = Vec3F.Zero`).
- Carves clean dorsal and port/starboard waist blister openings beneath `ExteriorHideCap_*`
  assemblies (`ExteriorHideCap_nose` -> nested `ExteriorHideCap_bombardier`,
  `ExteriorHideCap_dorsal`, `ExteriorHideCap_waist_left`, `ExteriorHideCap_waist_right`,
  `ExteriorHideCap_tail`) so entering any of the 6 non-pilot stations hides its exterior
  blister, framing, backing bulkhead, and static gun cleanly while keeping all other
  stations visible.
- Packs unified 4K `UVMap`, bakes world pos/nrm/tag + Cycles AO with `POS_OFFSET = 20.0`
  (mandatory for 24.89 m wingspan so wingtips never clip!), synthesizes 100% original
  Protected ADR-0015 unmarked IJN dark-green-over-grey 4K PBR skin (modular markings via
  ADR-0073 `livery.json`), closes skin holes (`close_skin`), and exports
  `game/assets/aircraft/g4m1/model/g4m1_lod0.glb` + `art/aircraft/g4m1/g4m1.blend`.

Copyright (c) Iron Skies contributors. All rights reserved (Protected — ADR-0015).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import (  # noqa: E402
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
_XDG_CACHE = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
DEFAULT_SRC_GLB = os.path.join(
    _XDG_CACHE,
    "iron-skies/sketchfab-ww2-airwar-20270102/unpacked/g4m1_unpacked.glb",
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/g4m1/model/g4m1_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/g4m1/g4m1.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/g4m1/model/textures")
CACHE_DIR = os.path.join(_XDG_CACHE, "iron-skies/g4m1/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_g4m1_skin.py")

# Published Mitsubishi G4M1 Model 11 geometry
TARGET_SPAN = 24.890
TARGET_LENGTH = 19.970
LEVEL_PITCH_DEG = 5.79
Y_COG_SHIFT = 3.250
Z_THRUST_RAW = 1.972
PROP_RADIUS_M = 1.700  # 3.40 m 3-blade Hamilton-Sumitomo constant-speed propellers
POS_OFFSET = 20.0      # Keeps |X| <= 12.45 m strictly positive in Cycles EMIT bake!

# Fuselage 3-way split & vertical rudder hinge (Blender +Y forward, CoG at origin)
FUSE_CUT_FWD_Y = 4.350
FUSE_CUT_AFT_Y = 1.150
RUDDER_HINGE_Y = -11.350


def obj_bbox(o: bpy.types.Object | None) -> tuple[Vector, Vector]:
    if o is None or o.type != "MESH" or len(o.data.vertices) == 0:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return 0.5 * (mn + mx)


def ensure_box_uvs(o: bpy.types.Object, scale: float = 0.5) -> None:
    me = o.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    uv_layer = me.uv_layers.active.data
    for poly in me.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv_layer[li].uv = (v.x * scale, v.y * scale)
            elif ax >= ay:
                uv_layer[li].uv = (v.y * scale, v.z * scale)
            else:
                uv_layer[li].uv = (v.x * scale, v.z * scale)


def decimate(o: bpy.types.Object, ratio: float) -> None:
    if ratio >= 0.995 or len(o.data.polygons) < 40:
        return
    mod = o.modifiers.new("Dec", "DECIMATE")
    mod.ratio = ratio
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)


def weld_and_orient(o: bpy.types.Object, dist: float = 0.0012, recalc: bool = True) -> None:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=dist)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-10], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    if recalc and bm.faces:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def orient_airframe_outward(o: bpy.types.Object) -> None:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    visited = set()
    for seed in bm.faces:
        if seed in visited:
            continue
        comp = []
        stack = [seed]
        visited.add(seed)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                for nf in e.link_faces:
                    if nf not in visited:
                        visited.add(nf)
                        stack.append(nf)
        bmesh.ops.recalc_face_normals(bm, faces=comp)
        if len(comp) < 4:
            continue
        xs = [v.co.x for f in comp for v in f.verts]
        ys = [v.co.y for f in comp for v in f.verts]
        zs = [v.co.z for f in comp for v in f.verts]
        ctr = Vector((0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), 0.5 * (min(zs) + max(zs))))
        score = sum((f.calc_center_median() - ctr).dot(f.normal) * f.calc_area() for f in comp)
        if score < 0.0:
            bmesh.ops.reverse_faces(bm, faces=comp)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def bisect_plane_split(
    src: bpy.types.Object,
    plane_co: Vector,
    plane_no: Vector,
    pos_name: str,
    neg_name: str,
    col: bpy.types.Collection,
    cap_pos: bool = True,
    cap_neg: bool = True,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    out = []
    for nm, clear_inner, clear_outer, do_cap in (
        (pos_name, True, False, cap_pos),
        (neg_name, False, True, cap_neg),
    ):
        bm = bmesh.new()
        bm.from_mesh(src.data)
        bmesh.ops.bisect_plane(
            bm,
            geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
            dist=1e-4,
            plane_co=plane_co,
            plane_no=plane_no,
            clear_inner=clear_inner,
            clear_outer=clear_outer,
        )
        if do_cap:
            open_edges = [
                e for e in bm.edges
                if e.is_boundary and all(abs((v.co - plane_co).dot(plane_no)) < 2e-3 for v in e.verts)
            ]
            if open_edges:
                try:
                    res = bmesh.ops.contextual_create(bm, geom=open_edges)
                    for nf in res.get("faces", []):
                        want = -plane_no if clear_inner else plane_no
                        if nf.normal.dot(want) < 0:
                            nf.normal_flip()
                except Exception:
                    pass
        me = bpy.data.meshes.new(nm)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(nm, me)
        col.objects.link(ob)
        set_smooth_shading(ob)
        out.append(ob)
    bpy.data.objects.remove(src, do_unlink=True)
    return out[0], out[1]


def extract_islands(
    src: bpy.types.Object,
    col: bpy.types.Collection,
    prefix: str,
) -> list[tuple[bpy.types.Object, int, Vector, Vector]]:
    bm = bmesh.new()
    bm.from_mesh(src.data)
    bm.faces.ensure_lookup_table()
    visited = set()
    comps = []
    for seed in bm.faces:
        if seed in visited:
            continue
        comp = []
        stack = [seed]
        visited.add(seed)
        while stack:
            f = stack.pop()
            comp.append(f)
            for v in f.verts:
                for nf in v.link_faces:
                    if nf not in visited:
                        visited.add(nf)
                        stack.append(nf)
        comps.append(comp)
    comps.sort(key=len, reverse=True)

    results = []
    for idx, comp in enumerate(comps):
        sub = bmesh.new()
        vmap = {}
        for f in comp:
            nvs = []
            for v in f.verts:
                nv = vmap.get(v.index)
                if nv is None:
                    nv = sub.verts.new(v.co)
                    vmap[v.index] = nv
                nvs.append(nv)
            try:
                sub.faces.new(nvs)
            except ValueError:
                pass
        me = bpy.data.meshes.new(f"{prefix}_{idx:03d}")
        sub.to_mesh(me)
        sub.free()
        ob = bpy.data.objects.new(f"{prefix}_{idx:03d}", me)
        col.objects.link(ob)
        mn, mx = obj_bbox(ob)
        results.append((ob, len(comp), mn, mx))
    bm.free()
    bpy.data.objects.remove(src, do_unlink=True)
    return results


def deduplicate_glass_shell(o: bpy.types.Object, ctr_ref: Vector) -> None:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    visited = set()
    comps = []
    for seed in bm.faces:
        if seed in visited:
            continue
        comp = []
        stack = [seed]
        visited.add(seed)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                for nf in e.link_faces:
                    if nf not in visited:
                        visited.add(nf)
                        stack.append(nf)
        comps.append(comp)
    if len(comps) >= 2:
        to_del = []
        for comp in comps:
            score = sum((f.calc_center_median() - ctr_ref).dot(f.normal) * f.calc_area() for f in comp)
            if score < 0.0:
                to_del.extend(comp)
        if to_del and len(to_del) < len(bm.faces):
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    for f in bm.faces:
        if (f.calc_center_median() - ctr_ref).dot(f.normal) < 0.0:
            f.normal_flip()
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    set_smooth_shading(o)


def bake_buffers_and_ao_large(
    painted_objs: list[bpy.types.Object],
    cache_dir: str,
    tex_dir: str,
    aircraft_id: str,
    pos_offset: float = POS_OFFSET,
    size: int = 4096,
    ao_size: int = 1024,
    ao_samples: int = 24,
) -> None:
    """Cycles world-pos (offset by +pos_offset for wide wingspans!), world-nrm, tag & AO bake."""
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
    print(f"[{aircraft_id}] baked {cache_dir} pos(offset={pos_offset})/nrm/tag ({size}x{size}) + AO ({ao_size}x{ao_size})")


def carve_blister_openings(f_rear: bpy.types.Object) -> None:
    """Open the fuselage skin strictly inside dorsal and waist blister glass ellipses."""
    bm = bmesh.new()
    bm.from_mesh(f_rear.data)
    to_del = []
    for f in bm.faces:
        c = f.calc_center_median()
        # Dorsal blister ellipse (strictly inside beam_blister_1[003]: y in [-0.80,+0.59], |x|<0.40)
        if c.z > 1.38 and f.normal.z > 0.35:
            if ((c.y - (-0.10)) / 0.50) ** 2 + (c.x / 0.28) ** 2 < 1.0:
                to_del.append(f)
                continue
        # Port & starboard waist blister ellipses (strictly inside beam_blister_1[004,005]: y in [-4.40,-3.00], z in [0.03,0.67])
        if abs(c.x) > 0.65 and abs(f.normal.x) > 0.45:
            if ((c.y - (-3.70)) / 0.46) ** 2 + ((c.z - 0.35) / 0.20) ** 2 < 1.0:
                to_del.append(f)
                continue
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(f_rear.data)
    bm.free()
    f_rear.data.update()
    print(f"[g4m1] carved {len(to_del)} blister-opening faces from FuselageRear")


def slot_flap_around_nacelle(flap_obj: bpy.types.Object, side: int, x_in: float = 2.06, x_out: float = 3.82) -> None:
    """Split a flap cleanly around the engine nacelle (|x| in [x_in, x_out]) with sealed endcaps."""
    piv = flap_obj.location.copy()
    # Work in world space so x bounds match absolute |x|, then shift back to flap pivot
    bm = bmesh.new()
    bm.from_mesh(flap_obj.data)
    for v in bm.verts:
        v.co += piv

    x_lo = x_in if side > 0 else -x_out
    x_hi = x_out if side > 0 else -x_in
    for x_cut in (x_lo, x_hi):
        bmesh.ops.bisect_plane(
            bm,
            geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
            dist=1e-4,
            plane_co=Vector((x_cut, 0.0, 0.0)),
            plane_no=Vector((1.0, 0.0, 0.0)),
        )
    drop = [f for f in bm.faces if x_lo + 1e-3 < f.calc_center_median().x < x_hi - 1e-3]
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    for x_cut, want_nx in ((x_lo, +1.0), (x_hi, -1.0)):
        open_e = [
            e for e in bm.edges
            if e.is_boundary and all(abs(v.co.x - x_cut) < 2e-3 for v in e.verts)
        ]
        if open_e:
            try:
                res = bmesh.ops.contextual_create(bm, geom=open_e)
                for nf in res.get("faces", []):
                    if nf.normal.x * want_nx < 0.0:
                        nf.normal_flip()
            except Exception:
                pass
    for v in bm.verts:
        v.co -= piv
    bm.to_mesh(flap_obj.data)
    bm.free()
    flap_obj.data.update()
    set_smooth_shading(flap_obj)


def build_stage1_gear(mats: dict, col_ext: bpy.types.Collection) -> dict:
    """Build Stage 1 placeholder retractable nacelle gear + tailwheel (replaced by Stage 2 gear.toml)."""
    wheel_report = {}
    for side, s in (("L", -1.0), ("R", +1.0)):
        wx, wy, wz = 2.937 * s, 0.785, -1.706
        tyre_r = 0.660  # 1.320 m diameter
        tyre_w = 0.400
        top_piv = Vector((wx, wy + 0.12, -0.580))
        wh_piv = Vector((wx, wy, wz))

        leg_in = cylinder_between(f"GearLegIn_{side}", (wx - 0.28 * s, wy + 0.12, -0.580), (wx - 0.28 * s, wy, wz), 0.055, col_ext)
        leg_out = cylinder_between(f"GearLegOut_{side}", (wx + 0.28 * s, wy + 0.12, -0.580), (wx + 0.28 * s, wy, wz), 0.055, col_ext)
        axle = cylinder_between(f"GearAxle_{side}", (wx - 0.30 * s, wy, wz), (wx + 0.30 * s, wy, wz), 0.048, col_ext)
        strut = join_objects([leg_in, leg_out, axle], f"GearStrut_{side}", col_ext)
        tyre = cylinder(f"GearTyreMesh_{side}", (wx, wy, wz), tyre_r, tyre_w, col_ext, vertices=28, axis=(1, 0, 0))
        hub = cylinder(f"GearHubMesh_{side}", (wx, wy, wz), tyre_r * 0.48, tyre_w + 0.012, col_ext, vertices=20, axis=(1, 0, 0))
        apply_material(strut, mats["metal_strut"])
        apply_material(tyre, mats["tyre"])
        apply_material(hub, mats["metal_hub"])
        for o in (strut, tyre, hub):
            ensure_box_uvs(o)

        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", Vector((wx, wy, -1.250)), col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        repivot_and_parent(strut, top_piv, mg)
        repivot_and_parent(tyre, wh_piv, th)
        repivot_and_parent(hub, wh_piv, th)

        mn_w, mx_w = obj_bbox(tyre)
        wheel_report[f"main_{side}"] = {
            "center_B": [round(v, 4) for v in wh_piv],
            "bottom_z_B": round(mn_w.z, 4),
            "ry": round(0.5 * (mx_w.y - mn_w.y), 4),
            "rz": round(0.5 * (mx_w.z - mn_w.z), 4),
        }

    # Fixed tailwheel
    tw_ctr = Vector((0.0, -8.894, -1.142))
    tw_top = Vector((0.0, -8.760, -0.780))
    tw_r = 0.250  # 0.500 m diameter
    tw_w = 0.170
    tw_fork = cylinder_between("GearTailFork", tuple(tw_top), (0.0, -8.894, -1.110), 0.032, col_ext)
    tw_tyre = cylinder("GearTailTyreMesh", tuple(tw_ctr), tw_r, tw_w, col_ext, vertices=22, axis=(1, 0, 0))
    tw_hub = cylinder("GearTailHubMesh", tuple(tw_ctr), tw_r * 0.48, tw_w + 0.008, col_ext, vertices=16, axis=(1, 0, 0))
    apply_material(tw_fork, mats["metal_strut"])
    apply_material(tw_tyre, mats["tyre"])
    apply_material(tw_hub, mats["metal_hub"])
    for o in (tw_fork, tw_tyre, tw_hub):
        ensure_box_uvs(o)

    twa = empty_node("GearAssemblyTail", tw_top, col_ext)
    twm = empty_node("GearTail", tw_top, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", tw_ctr, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", tw_ctr, col_ext, parent=tww)
    repivot_and_parent(tw_fork, tw_top, twm)
    repivot_and_parent(tw_tyre, tw_ctr, twh)
    repivot_and_parent(tw_hub, tw_ctr, twh)

    mn_tw, mx_tw = obj_bbox(tw_tyre)
    wheel_report["tail"] = {
        "center_B": [round(v, 4) for v in tw_ctr],
        "bottom_z_B": round(mn_tw.z, 4),
        "ry": round(0.5 * (mx_tw.y - mn_tw.y), 4),
        "rz": round(0.5 * (mx_tw.z - mn_tw.z), 4),
    }
    return wheel_report


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=DEFAULT_SRC_GLB)
    ap.add_argument("--fast", action="store_true", help="skip 4K Cycles bake & skin synth")
    ap.add_argument("--reuse-skin", action="store_true", help="reuse cached 4K textures")
    args = ap.parse_args(argv)
    src_glb = os.path.expanduser(args.src)
    if not os.path.isfile(src_glb):
        raise SystemExit(f"[g4m1] Missing unpacked CC0 donor GLB: {src_glb}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col_ext = bpy.data.collections.new("EXTERIOR")
    col_cock = bpy.data.collections.new("COCKPIT")
    col_tmp = bpy.data.collections.new("_TMP")
    for c in (col_ext, col_cock, col_tmp):
        bpy.context.scene.collection.children.link(c)

    bpy.ops.import_scene.gltf(filepath=src_glb)
    bpy.context.view_layer.update()

    # Strip 100% of donor materials, textures, UVs, color attributes & align to flight datum
    r_level = Matrix.Rotation(math.radians(-LEVEL_PITCH_DEG), 4, "X") @ Matrix.Rotation(math.radians(180.0), 4, "Z")
    t_datum = Matrix.Translation((0.0, -Y_COG_SHIFT, -Z_THRUST_RAW)) @ r_level

    raw_meshes: dict[str, bpy.types.Object] = {}
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(t_datum @ mw)
        o.data.materials.clear()
        for uv in list(o.data.uv_layers):
            o.data.uv_layers.remove(uv)
        for ca in list(o.data.color_attributes):
            o.data.color_attributes.remove(ca)
        o.data.update()
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col_tmp.objects.link(o)
        raw_meshes[o.name] = o
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img)

    # Scale on airframe wingspan (`ailerons`) & glazing nose-to-tail length (`beam_blister_1`)
    mn_w, mx_w = obj_bbox(raw_meshes["ailerons"])
    mn_g, mx_g = obj_bbox(raw_meshes["beam_blister_1"])
    sx = TARGET_SPAN / max(1e-3, mx_w.x - mn_w.x)
    sy = TARGET_LENGTH / max(1e-3, mx_g.y - mn_g.y)
    sz = 0.5 * (sx + sy)
    s_mat = Matrix.Diagonal((sx, sy, sz, 1.0))
    for o in raw_meshes.values():
        o.data.transform(s_mat)
        o.data.update()
    print(f"[g4m1] Raw span={mx_w.x - mn_w.x:.4f} glazing_len={mx_g.y - mn_g.y:.4f} -> scale=({sx:.5f}, {sy:.5f}, {sz:.5f})")

    # -----------------------------------------------------------------------
    # 1. Classify fuselage, fin, wings, hstab, nacelles (stripping donor gear doors)
    # -----------------------------------------------------------------------
    fuse_parts: list[bpy.types.Object] = []
    fin_parts: list[bpy.types.Object] = []
    for key in ("fin", "fin_fillet"):
        weld_and_orient(raw_meshes[key], dist=0.0005, recalc=False)
        for ob, nf, mn, mx in extract_islands(raw_meshes[key], col_tmp, key):
            ctr = 0.5 * (mn + mx)
            if abs(ctr.x) < 0.30 and ctr.y < -7.00 and mx.z > 1.35:
                fin_parts.append(ob)
            else:
                fuse_parts.append(ob)

    wing_parts: list[bpy.types.Object] = []
    hstab_parts: list[bpy.types.Object] = []
    weld_and_orient(raw_meshes["ailerons"], dist=0.0005, recalc=False)
    for ob, nf, mn, mx in extract_islands(raw_meshes["ailerons"], col_tmp, "wing"):
        ctr = 0.5 * (mn + mx)
        if ctr.y < -8.00:
            hstab_parts.append(ob)
        else:
            wing_parts.append(ob)

    nac_parts: list[bpy.types.Object] = []
    weld_and_orient(raw_meshes["gear_door_p_1"], dist=0.0005, recalc=False)
    stripped_gear_doors = 0
    for ob, nf, mn, mx in extract_islands(raw_meshes["gear_door_p_1"], col_tmp, "nac"):
        if nf > 500:
            nac_parts.append(ob)
        else:
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped_gear_doors += 1

    print(
        f"[g4m1] Airframe islands: fuse={len(fuse_parts)} fin={len(fin_parts)} "
        f"wing={len(wing_parts)} hstab={len(hstab_parts)} nac={len(nac_parts)} "
        f"stripped_doors={stripped_gear_doors}"
    )

    fuse_all = join_objects(fuse_parts, "FuseAll", col_tmp)
    fin_all = join_objects(fin_parts, "FinAll", col_tmp)
    wings_raw = join_objects(wing_parts, "WingsRaw", col_tmp)
    hstab_raw = join_objects(hstab_parts, "HStabRaw", col_tmp)

    # -----------------------------------------------------------------------
    # 2. Classify all 195 welded `aerial_mast` islands (exact whitelist/strip)
    # -----------------------------------------------------------------------
    weld_and_orient(raw_meshes["aerial_mast"], dist=0.0005, recalc=False)
    mast_islands = extract_islands(raw_meshes["aerial_mast"], col_tmp, "hw")

    spin_l_parts: list[bpy.types.Object] = []
    spin_r_parts: list[bpy.types.Object] = []
    blade_l_parts: list[bpy.types.Object] = []
    blade_r_parts: list[bpy.types.Object] = []
    cowl_parts: list[bpy.types.Object] = []
    engine_parts: list[bpy.types.Object] = []
    exhaust_parts: list[bpy.types.Object] = []
    ws_frame_parts: list[bpy.types.Object] = []
    nose_frame_parts: list[bpy.types.Object] = []
    nose_gun_parts: list[bpy.types.Object] = []
    nose_bulk_parts: list[bpy.types.Object] = []
    tail_frame_parts: list[bpy.types.Object] = []
    tail_gun_parts: list[bpy.types.Object] = []
    tail_bulk_parts: list[bpy.types.Object] = []
    dorsal_frame_parts: list[bpy.types.Object] = []
    dorsal_gun_parts: list[bpy.types.Object] = []
    waist_l_frame_parts: list[bpy.types.Object] = []
    waist_l_gun_parts: list[bpy.types.Object] = []
    waist_r_frame_parts: list[bpy.types.Object] = []
    waist_r_gun_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []
    stripped = {"decal_fuse": 0, "decal_wing": 0, "decal_fin": 0, "gear": 0, "cockpit_junk": 0}

    for ob, nf, mn, mx in mast_islands:
        sz_b = mx - mn
        cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
        ax = abs(cx)

        # --- STRIP floating 3D decals (Hinomaru discs/rings & fin code lettering) ---
        if ax > 0.55 and -7.00 < cy < -5.00 and -0.80 < cz < 1.10 and sz_b.y > 1.20 and sz_b.z > 1.20:
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped["decal_fuse"] += 1
            continue
        if ax > 7.50 and -1.00 < cy < 0.60 and sz_b.x > 1.10 and sz_b.y > 1.10 and sz_b.z < 0.25:
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped["decal_wing"] += 1
            continue
        if ax < 0.18 and cy < -10.20 and cz > 2.20 and sz_b.x < 0.05:
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped["decal_fin"] += 1
            continue

        # --- STRIP raw donor main & tail landing gear, struts, braces & well-plates ---
        if 2.45 < ax < 3.45 and -1.25 < cy < 1.75 and cz < -0.75:
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped["gear"] += 1
            continue
        if ax < 0.20 and -9.20 < cy < -8.40 and cz < -0.70:
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped["gear"] += 1
            continue

        # --- STRIP raw donor cockpit interior junk (dash, seats, yokes, floor, aft bulkhead) ---
        if ax < 0.85 and 1.10 < cy < 4.25 and cz < 1.04:
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped["cockpit_junk"] += 1
            continue

        # --- KEEP & ROUTE ---
        if 2.50 < ax < 3.40 and cy > 4.05 and sz_b.x < 0.60:
            (spin_l_parts if cx < 0 else spin_r_parts).append(ob)
        elif 1.00 < ax < 4.60 and 3.90 < cy < 4.12 and abs(cz) < 1.80:
            (blade_l_parts if cx < 0 else blade_r_parts).append(ob)
        elif 2.50 < ax < 3.40 and 2.50 < cy < 3.50 and sz_b.x > 1.30:
            cowl_parts.append(ob)
        elif 2.50 < ax < 3.40 and 2.00 < cy < 3.40 and cz < -0.70:
            cowl_parts.append(ob)
        elif 2.50 < ax < 3.40 and 2.05 < cy < 2.20 and sz_b.x > 1.30:
            cowl_parts.append(ob)
        elif 2.30 < ax < 3.60 and 3.20 < cy < 3.70 and abs(cz) < 0.60 and sz_b.x < 0.85:
            engine_parts.append(ob)
        elif 2.10 < ax < 3.80 and 1.85 < cy < 2.25 and cz < -0.35 and sz_b.y < 0.50:
            exhaust_parts.append(ob)
        elif ax < 0.90 and 1.25 < cy < 4.18 and cz > 1.04 and mx.z < 1.80:
            ws_frame_parts.append(ob)
        elif ax < 0.06 and cy > 6.60 and 0.18 < cz < 0.32 and sz_b.x < 0.08:
            nose_gun_parts.append(ob)
        elif ax < 0.05 and 5.85 < cy < 5.91 and sz_b.y < 0.03:
            nose_bulk_parts.append(ob)
        elif cy > 6.08 and ax < 0.70 and sz_b.y < 0.90:
            nose_frame_parts.append(ob)
        elif ax < 0.06 and cy < -12.20 and -0.05 < cz < 0.25 and sz_b.x < 0.10:
            tail_gun_parts.append(ob)
        elif ax < 0.05 and -11.30 < cy < -11.22 and sz_b.y < 0.03:
            tail_bulk_parts.append(ob)
        elif cy < -11.50 and ax < 0.70 and cz < 0.90:
            tail_frame_parts.append(ob)
        elif ax < 0.04 and -0.86 < cy < 0.22 and cz > 1.72 and sz_b.x < 0.08 and sz_b.y < 0.90:
            dorsal_gun_parts.append(ob)
        elif ax < 0.45 and -0.82 < cy < 0.60 and cz > 1.45 and mx.z < 2.02:
            dorsal_frame_parts.append(ob)
        elif 0.90 < ax < 1.20 and -4.20 < cy < -3.10 and 0.05 < cz < 0.68 and sz_b.y < 0.05:
            (waist_l_frame_parts if cx < 0 else waist_r_frame_parts).append(ob)
        elif 0.75 < ax < 1.75 and -4.00 < cy < -3.60 and 0.25 < cz < 0.50 and sz_b.y < 0.20:
            (waist_l_gun_parts if cx < 0 else waist_r_gun_parts).append(ob)
        else:
            hw_parts.append(ob)

    print(
        f"[g4m1] aerial_mast classified: spin=({len(spin_l_parts)},{len(spin_r_parts)}) "
        f"blades=({len(blade_l_parts)},{len(blade_r_parts)}) cowl={len(cowl_parts)} "
        f"eng={len(engine_parts)} exh={len(exhaust_parts)} ws_fr={len(ws_frame_parts)} "
        f"nose=(fr={len(nose_frame_parts)},gun={len(nose_gun_parts)},blk={len(nose_bulk_parts)}) "
        f"tail=(fr={len(tail_frame_parts)},gun={len(tail_gun_parts)},blk={len(tail_bulk_parts)}) "
        f"dorsal=(fr={len(dorsal_frame_parts)},gun={len(dorsal_gun_parts)}) "
        f"waistL=(fr={len(waist_l_frame_parts)},gun={len(waist_l_gun_parts)}) "
        f"waistR=(fr={len(waist_r_frame_parts)},gun={len(waist_r_gun_parts)}) "
        f"hw={len(hw_parts)} stripped={stripped}"
    )

    # Join cowlings & oil-cooler scoops into nacelles so they paint cleanly with tag 6 (Q1 Blue-Black cowl!)
    nac_all = join_objects(nac_parts + cowl_parts, "NacellesAll", col_tmp)

    # Decimate & weld primary airframe surfaces (target Stage 1 ~46k tris -> Stage 2 <= 58k tris)
    for o, ratio, do_orient in (
        (fuse_all, 0.20, True),
        (wings_raw, 0.22, False),
        (hstab_raw, 0.22, False),
        (fin_all, 0.28, True),
        (nac_all, 0.24, True),
    ):
        weld_and_orient(o, dist=0.0018, recalc=False)
        decimate(o, ratio)
        weld_and_orient(o, dist=0.0015, recalc=not do_orient)
        if do_orient:
            orient_airframe_outward(o)

    mats = create_common_materials(TEX_DIR, "g4m1", load_airframe=False)
    mats["cockpit_dark"] = make_material("cockpit_ijn_green", (0.14, 0.20, 0.13), metallic=0.10, roughness=0.65)
    mats["hot_steel"] = make_material("exhaust_hot_steel", (0.16, 0.11, 0.08), metallic=0.72, roughness=0.52)
    mats["engine_dark"] = make_material("engine_kasei_dark", (0.10, 0.10, 0.11), metallic=0.68, roughness=0.45)
    mats["nav_red"] = make_material("nav_red_glass", (0.85, 0.08, 0.06), metallic=0.0, roughness=0.12)
    mats["nav_green"] = make_material("nav_green_glass", (0.06, 0.78, 0.14), metallic=0.0, roughness=0.12)
    mats["nav_white"] = make_material("nav_white_glass", (0.94, 0.92, 0.85), metallic=0.0, roughness=0.12)

    # -----------------------------------------------------------------------
    # 3. Plane-bisected zero-pivot control surfaces (AileronL/R, FlapL/R, ElevatorL/R, Rudder)
    # -----------------------------------------------------------------------
    fin_obj, rudder_obj = bisect_plane_split(
        fin_all,
        Vector((0.0, RUDDER_HINGE_Y, 2.20)),
        Vector((0.0, 1.0, 0.0)),
        "Fin", "Rudder", col_ext,
        cap_pos=True, cap_neg=True,
    )
    rudder_piv = Vector((0.0, RUDDER_HINGE_Y, 2.20))
    rudder_axis = Vector((0.0, 0.0, 1.0))
    rudder_obj.data.transform(Matrix.Translation(-rudder_piv))
    rudder_obj.data.update()
    rudder_obj.location = rudder_piv

    wing_r, wing_l = bisect_plane_split(wings_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "WingR", "WingL", col_tmp)
    hstab_r, hstab_l = bisect_plane_split(hstab_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "HStabR", "HStabL", col_tmp)
    wing_l_env = duplicate_mesh(wing_l, "WingL_Env", col_tmp)
    wing_r_env = duplicate_mesh(wing_r, "WingR_Env", col_tmp)
    hstab_l_env = duplicate_mesh(hstab_l, "HStabL_Env", col_tmp)
    hstab_r_env = duplicate_mesh(hstab_r, "HStabR_Env", col_tmp)

    ail_l_yr, ail_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=8.00, x_tip=11.88, fraction=0.74, y_probe=-0.80)
    ail_r_yr, ail_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=8.00, x_tip=11.88, fraction=0.74, y_probe=-0.80)
    flp_l_yr, flp_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=1.12, x_tip=7.80, fraction=0.76, y_probe=-0.80)
    flp_r_yr, flp_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=1.12, x_tip=7.80, fraction=0.76, y_probe=-0.80)
    el_l_yr, el_l_yt = chord_fraction_hinge([hstab_l_env], side=-1, x_root=0.38, x_tip=4.68, fraction=0.68, y_probe=-10.80)
    el_r_yr, el_r_yt = chord_fraction_hinge([hstab_r_env], side=+1, x_root=0.38, x_tip=4.68, fraction=0.68, y_probe=-10.80)

    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1, 8.04, 11.84, ail_l_yr, ail_l_yt,
        [wing_l], [wing_l_env], col_ext, mats["airframe"],
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1, 8.04, 11.84, ail_r_yr, ail_r_yt,
        [wing_r], [wing_r_env], col_ext, mats["airframe"],
    )
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1, 1.12, 7.80, flp_l_yr, flp_l_yt,
        [wing_l], [wing_l_env], col_ext, mats["airframe"],
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1, 1.12, 7.80, flp_r_yr, flp_r_yt,
        [wing_r], [wing_r_env], col_ext, mats["airframe"],
    )
    # Slot flaps cleanly around the twin Kasei nacelles (|x| in [2.06, 3.82]) for zero nacelle protrusion
    slot_flap_around_nacelle(surf_flp_l.obj, side=-1, x_in=2.06, x_out=3.82)
    slot_flap_around_nacelle(surf_flp_r.obj, side=+1, x_in=2.06, x_out=3.82)

    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1, 0.38, 4.68, el_l_yr, el_l_yt,
        [hstab_l], [hstab_l_env], col_ext, mats["airframe"],
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1, 0.38, 4.68, el_r_yr, el_r_yt,
        [hstab_r], [hstab_r_env], col_ext, mats["airframe"],
    )

    wing_main = join_objects(
        [wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove],
        "WingsStatic", col_tmp,
    )
    stab_obj = join_objects([hstab_l, hstab_r, surf_el_l.cove, surf_el_r.cove], "HStabStatic", col_tmp)

    # Split fuselage into FuselageFront / FuselageCenter / FuselageRear (no internal transverse bulkheads)
    f_front, f_mid_aft = bisect_plane_split(
        fuse_all, Vector((0, FUSE_CUT_FWD_Y, 0)), Vector((0, 1, 0)),
        "FuselageFront", "FuseMidAft", col_tmp, cap_pos=False, cap_neg=False,
    )
    for c in list(f_front.users_collection):
        c.objects.unlink(f_front)
    col_ext.objects.link(f_front)
    f_center, f_rear = bisect_plane_split(
        f_mid_aft, Vector((0, FUSE_CUT_AFT_Y, 0)), Vector((0, 1, 0)),
        "FuselageCenter", "FuselageRear", col_ext, cap_pos=False, cap_neg=False,
    )
    carve_blister_openings(f_rear)

    # -----------------------------------------------------------------------
    # 4. Twin 3.40 m 3-blade propellers (PropellerL / PropellerR)
    # -----------------------------------------------------------------------
    spin_l = join_objects(spin_l_parts, "SpinnerL", col_ext)
    spin_r = join_objects(spin_r_parts, "SpinnerR", col_ext)
    blades_l = join_objects(blade_l_parts, "PropellerBladesL", col_ext)
    blades_r = join_objects(blade_r_parts, "PropellerBladesR", col_ext)
    for sp in (spin_l, spin_r):
        decimate(sp, 0.24)
        weld_and_orient(sp, dist=0.001, recalc=True)
    for bl in (blades_l, blades_r):
        decimate(bl, 0.16)
        weld_and_orient(bl, dist=0.001, recalc=True)

    hub_l = Vector((-2.937, 4.008, 0.000))
    hub_r = Vector((+2.937, 4.008, 0.000))
    for label, hub, bl in (("L", hub_l, blades_l), ("R", hub_r, blades_r)):
        cur_r = max(math.hypot(v.co.x - hub.x, v.co.z - hub.z) for v in bl.data.vertices)
        sc = PROP_RADIUS_M / max(0.5, cur_r)
        for v in bl.data.vertices:
            v.co.x = hub.x + (v.co.x - hub.x) * sc
            v.co.z = hub.z + (v.co.z - hub.z) * sc
        bl.data.update()
        print(f"[g4m1] Propeller{label} hub={tuple(round(v, 4) for v in hub)} r={cur_r:.4f}->{PROP_RADIUS_M:.4f}")

    # -----------------------------------------------------------------------
    # 5. Glazing (`beam_blister_1` 8 clean islands) + framing + static guns
    # -----------------------------------------------------------------------
    weld_and_orient(raw_meshes["beam_blister_1"], dist=0.0005, recalc=False)
    glazing_islands = extract_islands(raw_meshes["beam_blister_1"], col_tmp, "glass")

    cockpit_glass = None
    nose_glass = None
    tail_glass = None
    dorsal_glass = None
    waist_l_glass = None
    waist_r_glass = None
    ventral_glass_parts: list[bpy.types.Object] = []

    for ob, nf, mn, mx in glazing_islands:
        ctr = 0.5 * (mn + mx)
        if ctr.y < -10.50:
            tail_glass = ob
        elif ctr.y > 5.50:
            nose_glass = ob
        elif 1.00 < ctr.y < 4.50 and ctr.z > 0.90:
            cockpit_glass = ob
        elif -1.00 < ctr.y < 1.00 and ctr.z > 1.20:
            dorsal_glass = ob
        elif -5.00 < ctr.y < -2.50 and ctr.x < -0.40:
            waist_l_glass = ob
        elif -5.00 < ctr.y < -2.50 and ctr.x > 0.40:
            waist_r_glass = ob
        else:
            ventral_glass_parts.append(ob)

    for ob, name, ratio, ref in (
        (cockpit_glass, "Canopy", 0.38, Vector((0.0, 2.70, 0.90))),
        (nose_glass, "NoseGlass", 0.25, Vector((0.0, 6.10, 0.20))),
        (tail_glass, "TailGlass", 0.25, Vector((0.0, -11.60, 0.04))),
        (dorsal_glass, "DorsalGlass", 0.45, Vector((0.0, -0.10, 1.35))),
        (waist_l_glass, "WaistGlassL", 0.45, Vector((-0.45, -3.70, 0.35))),
        (waist_r_glass, "WaistGlassR", 0.45, Vector((+0.45, -3.70, 0.35))),
    ):
        assert ob is not None, f"Missing glazing island {name}"
        ob.name = name
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        col_ext.objects.link(ob)
        decimate(ob, ratio)
        deduplicate_glass_shell(ob, ref)

    turret_glass = join_objects(ventral_glass_parts, "TurretGlass", col_ext) if ventral_glass_parts else None
    if turret_glass is not None:
        deduplicate_glass_shell(turret_glass, Vector((0.0, -5.75, -0.50)))

    # Frames (painted `airframe` tag 4)
    ws_frame = join_objects(ws_frame_parts, "WindscreenFrame", col_ext)
    nose_frame = join_objects(nose_frame_parts, "NoseFrame", col_ext)
    tail_frame = join_objects(tail_frame_parts, "TailFrame", col_ext)
    dorsal_frame = join_objects(dorsal_frame_parts, "DorsalFrame", col_ext)
    waist_l_frame = join_objects(waist_l_frame_parts, "WaistFrameL", col_ext)
    waist_r_frame = join_objects(waist_r_frame_parts, "WaistFrameR", col_ext)
    for o, r in (
        (ws_frame, 0.26), (nose_frame, 0.24), (tail_frame, 0.24),
        (dorsal_frame, 0.30), (waist_l_frame, 0.42), (waist_r_frame, 0.42),
    ):
        decimate(o, r)
        weld_and_orient(o, dist=0.001, recalc=True)
        set_smooth_shading(o)

    # Static guns, backing bulkheads, engines, exhausts, hardware
    nose_gun = join_objects(nose_gun_parts, "NoseGunStatic", col_ext)
    tail_gun = join_objects(tail_gun_parts, "TailGunStatic", col_ext)
    dorsal_gun = join_objects(dorsal_gun_parts, "DorsalGunStatic", col_ext)
    waist_l_gun = join_objects(waist_l_gun_parts, "WaistGunStaticL", col_ext)
    waist_r_gun = join_objects(waist_r_gun_parts, "WaistGunStaticR", col_ext)
    nose_bulk = join_objects(nose_bulk_parts, "NoseBulkheadStatic", col_ext) if nose_bulk_parts else None
    tail_bulk = join_objects(tail_bulk_parts, "TailBulkheadStatic", col_ext) if tail_bulk_parts else None
    eng_obj = join_objects(engine_parts, "ExteriorEngine", col_ext)
    exh_obj = join_objects(exhaust_parts, "ExteriorExhaust", col_ext)
    hw_obj = join_objects(hw_parts, "ExteriorHardware", col_ext)

    # Clamp static nose/tail protruding gun tips slightly so total length stays within +-2.2% (<3% gate!)
    for v in nose_gun.data.vertices:
        if v.co.y > 7.16:
            v.co.y = 7.16
    nose_gun.data.update()
    for v in tail_gun.data.vertices:
        if v.co.y < -13.18:
            v.co.y = -13.18
    tail_gun.data.update()

    for o, r in (
        (eng_obj, 0.38), (exh_obj, 0.50), (hw_obj, 0.40),
        (nose_gun, 0.50), (tail_gun, 0.50), (dorsal_gun, 0.50),
        (waist_l_gun, 0.50), (waist_r_gun, 0.50),
    ):
        decimate(o, r)
        weld_and_orient(o, dist=0.001, recalc=True)
        set_smooth_shading(o)

    nav_objs = []
    for raw_n, out_n, mat_k in (
        ("nav_1", "NavLightPort", "nav_red"),
        ("nav_-1", "NavLightStbd", "nav_green"),
        ("nav_tail", "NavLightTail", "nav_white"),
    ):
        ob = raw_meshes.get(raw_n)
        if ob is not None:
            ob.name = out_n
            for c in list(ob.users_collection):
                c.objects.unlink(ob)
            col_ext.objects.link(ob)
            nav_objs.append((ob, mat_k))

    # -----------------------------------------------------------------------
    # 6. Assign integer `part_tag` attributes & assemble ExteriorStatic
    # -----------------------------------------------------------------------
    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab_obj, 5)
    set_tag_attribute(nac_all, 6)
    ext_static = join_objects([wing_main, stab_obj, nac_all], "ExteriorStatic", col_ext)

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (surf_ail_l.obj, 2), (surf_ail_r.obj, 2),
        (surf_el_l.obj, 2), (surf_el_r.obj, 2), (rudder_obj, 2),
        (surf_flp_l.obj, 8), (surf_flp_r.obj, 8),
        (spin_l, 3), (spin_r, 3),
        (ws_frame, 4), (nose_frame, 4), (tail_frame, 4),
        (dorsal_frame, 4), (waist_l_frame, 4), (waist_r_frame, 4),
        (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        surf_ail_l.obj, surf_ail_r.obj, surf_flp_l.obj, surf_flp_r.obj,
        surf_el_l.obj, surf_el_r.obj, rudder_obj,
        spin_l, spin_r,
        ws_frame, nose_frame, tail_frame, dorsal_frame, waist_l_frame, waist_r_frame,
    ]

    # Build Stage 1 gear placeholder before AO bake so wheels cast soft contact AO on nacelles
    wheel_report = build_stage1_gear(mats, col_ext)

    # Delete _TMP BEFORE Cycles AO bake so donor shells never marble AO!
    for o in list(col_tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_tmp)
    col_tmp = None

    if not args.fast:
        pack_shared_uv_atlas(painted, margin=0.0025)
        if not args.reuse_skin:
            bake_buffers_and_ao_large(
                painted, CACHE_DIR, TEX_DIR, "g4m1",
                pos_offset=POS_OFFSET, size=4096, ao_size=1024, ao_samples=24,
            )
            subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "g4m1", load_airframe=True)
        mats["cockpit_dark"] = make_material("cockpit_ijn_green", (0.14, 0.20, 0.13), metallic=0.10, roughness=0.65)
        mats["hot_steel"] = make_material("exhaust_hot_steel", (0.16, 0.11, 0.08), metallic=0.72, roughness=0.52)
        mats["engine_dark"] = make_material("engine_kasei_dark", (0.10, 0.10, 0.11), metallic=0.68, roughness=0.45)
        mats["nav_red"] = make_material("nav_red_glass", (0.85, 0.08, 0.06), metallic=0.0, roughness=0.12)
        mats["nav_green"] = make_material("nav_green_glass", (0.06, 0.78, 0.14), metallic=0.0, roughness=0.12)
        mats["nav_white"] = make_material("nav_white_glass", (0.94, 0.92, 0.85), metallic=0.0, roughness=0.12)
    else:
        for o in painted:
            ensure_box_uvs(o)

    for o in painted:
        apply_material(o, mats["airframe"])
    for o in (cockpit_glass, nose_glass, tail_glass, dorsal_glass, waist_l_glass, waist_r_glass, turret_glass):
        if o is not None:
            apply_material(o, mats["glass"])
            ensure_box_uvs(o)
    for bl in (blades_l, blades_r):
        apply_material(bl, mats["prop_blade"])
        ensure_box_uvs(bl)
    for o in (eng_obj, nose_gun, tail_gun, dorsal_gun, waist_l_gun, waist_r_gun):
        apply_material(o, mats["engine_dark"])
        ensure_box_uvs(o)
    apply_material(exh_obj, mats["hot_steel"])
    ensure_box_uvs(exh_obj)
    apply_material(hw_obj, mats["metal_strut"])
    ensure_box_uvs(hw_obj)
    for bk in (nose_bulk, tail_bulk):
        if bk is not None:
            apply_material(bk, mats["cockpit_dark"])
            ensure_box_uvs(bk)
    for ob, mk in nav_objs:
        apply_material(ob, mats[mk])
        ensure_box_uvs(ob)

    # -----------------------------------------------------------------------
    # 7. Assemble contract hierarchies (PropellerL/R, ExteriorHideCap_*, CockpitInterior)
    # -----------------------------------------------------------------------
    for side, hub, sp, bl in (("L", hub_l, spin_l, blades_l), ("R", hub_r, spin_r, blades_r)):
        pr = empty_node(f"Propeller{side}", hub, col_ext)
        repivot_and_parent(sp, hub, pr)
        repivot_and_parent(bl, hub, pr)

    # Nested ExteriorHideCap_nose -> ExteriorHideCap_bombardier hides exterior nose in BOTH views!
    nose_piv = Vector((0.0, 6.55, 0.21))
    cap_nose = empty_node("ExteriorHideCap_nose", nose_piv, col_ext)
    cap_bomb = empty_node("ExteriorHideCap_bombardier", nose_piv, col_ext, parent=cap_nose)
    for child in (nose_glass, nose_frame, nose_gun, nose_bulk):
        if child is not None:
            repivot_and_parent(child, nose_piv, cap_bomb)

    tail_piv = Vector((0.0, -12.29, 0.04))
    cap_tail = empty_node("ExteriorHideCap_tail", tail_piv, col_ext)
    for child in (tail_glass, tail_frame, tail_gun, tail_bulk):
        if child is not None:
            repivot_and_parent(child, tail_piv, cap_tail)

    dorsal_piv = Vector((0.0, -0.10, 1.68))
    cap_dorsal = empty_node("ExteriorHideCap_dorsal", dorsal_piv, col_ext)
    for child in (dorsal_glass, dorsal_frame, dorsal_gun):
        repivot_and_parent(child, dorsal_piv, cap_dorsal)

    wl_piv = Vector((-0.87, -3.70, 0.35))
    cap_wl = empty_node("ExteriorHideCap_waist_left", wl_piv, col_ext)
    for child in (waist_l_glass, waist_l_frame, waist_l_gun):
        repivot_and_parent(child, wl_piv, cap_wl)

    wr_piv = Vector((+0.87, -3.70, 0.35))
    cap_wr = empty_node("ExteriorHideCap_waist_right", wr_piv, col_ext)
    for child in (waist_r_glass, waist_r_frame, waist_r_gun):
        repivot_and_parent(child, wr_piv, cap_wr)

    # Legacy cockpit stubs (hidden automatically when hero 3D cockpit is active)
    ci_root = empty_node("CockpitInterior", (0.0, 2.75, 0.70), col_cock)
    empty_node("CockpitStatic", (0.0, 2.75, 0.70), col_cock, parent=ci_root)
    fb_floor = add_fallback_floor(col_cock, mats, center=(0.0, 2.75, 0.22), size=(1.35, 2.50, 0.04))
    add_needle_stubs(col_cock, mats, origin=(-0.36, 3.60, 1.05))
    ci_loc = ci_root.location.copy()
    for stub in (fb_floor, *(bpy.data.objects.get(n) for n in (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleCoolant",
        "NeedleFuel", "NeedleManifold", "NeedleOil", "NeedleRpm",
    ))):
        if stub is not None and stub.parent is None:
            wpos = stub.matrix_world.translation.copy()
            stub.parent = ci_root
            stub.location = wpos - ci_loc
    empty_node("DamageSmokeAnchor", (0.0, 2.50, 0.15), col_ext)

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
            if o.parent is None and (o.rotation_euler != Vector((0, 0, 0)) or o.scale != Vector((1, 1, 1))):
                bpy.ops.object.select_all(action="DESELECT")
                o.select_set(True)
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    if not args.fast:
        close_skin()
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)

    kin = {
        "AileronL": {"godot_axis": godot_axis(surf_ail_l.axis), "pivot_B": [round(v, 4) for v in surf_ail_l.pivot]},
        "AileronR": {"godot_axis": godot_axis(surf_ail_r.axis), "pivot_B": [round(v, 4) for v in surf_ail_r.pivot]},
        "FlapL": {"godot_axis": godot_axis(surf_flp_l.axis), "pivot_B": [round(v, 4) for v in surf_flp_l.pivot]},
        "FlapR": {"godot_axis": godot_axis(surf_flp_r.axis), "pivot_B": [round(v, 4) for v in surf_flp_r.pivot]},
        "ElevatorL": {"godot_axis": godot_axis(surf_el_l.axis), "pivot_B": [round(v, 4) for v in surf_el_l.pivot]},
        "ElevatorR": {"godot_axis": godot_axis(surf_el_r.axis), "pivot_B": [round(v, 4) for v in surf_el_r.pivot]},
        "Rudder": {"godot_axis": godot_axis(rudder_axis), "pivot_B": [round(v, 4) for v in rudder_piv]},
        "PropellerL": {"hub_B": [round(v, 4) for v in hub_l]},
        "PropellerR": {"hub_B": [round(v, 4) for v in hub_r]},
        "wheels": wheel_report,
    }
    print("[g4m1] KINEMATICS=" + json.dumps(kin))

    mn_all = Vector((1e9, 1e9, 1e9))
    mx_all = Vector((-1e9, -1e9, -1e9))
    tris = 0
    for o in bpy.data.objects:
        if o.type == "MESH" and len(o.data.vertices) > 0:
            mn, mx = obj_bbox(o)
            for i in range(3):
                mn_all[i] = min(mn_all[i], mn[i])
                mx_all[i] = max(mx_all[i], mx[i])
            o.data.calc_loop_triangles()
            tris += len(o.data.loop_triangles)
    d = mx_all - mn_all
    print(f"[g4m1] FINAL BBOX: span={d.x:.4f} m, len={d.y:.4f} m, h={d.z:.4f} m, tris={tris:,}")
    print(f"[g4m1] BBOX min={tuple(round(v, 4) for v in mn_all)} max={tuple(round(v, 4) for v in mx_all)}")


if __name__ == "__main__":
    main()
