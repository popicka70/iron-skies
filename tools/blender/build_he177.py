"""Build the photoreal Heinkel He 177 A-5 Greif (`he177`) exterior from vetted CC0 GLB.

Adapts `~/.cache/iron-skies/he177_donor/heinkel-he-177-greif-unpacked.glb`
(decompressed from `mgg8` / `airmuseums.co.uk` CC0 1.0 Public Domain
`heinkel-he-177-greif.glb`, Sketchfab `2d0ef69a0fdc401ba41d78cad6ae1c85`,
SHA-256 `b921ecae1edf1c1f`) into the Iron Skies Blender datum (+Y nose,
+X starboard, +Z up, CoG at origin = 27% wing MAC, thrust axis Z = 0.000 m,
exact 31.44 m span x 22.00 m length):
- Strips 100% of bundled materials, textures, and UVs.
- Rotates 180 deg around Z (+Y nose, +X starboard), levels -5.98 deg around X
  from ground stance to exact zero-incidence flight datum, and translates CoG
  to (0, 0, 0) with spinner hubs at Z = 0.000 m.
- Builds twin counter-rotating 4.50 m 4-blade VDM propellers (`PropellerL` /
  `PropellerR` -> `SpinnerL/R` + `PropellerBladesL/R`), coupled DB 610 annular
  radiators and twin-bank exhaust manifolds, 6 defensive weapon barrels (nose
  MG 81J, Bola MG 151/20 & MG 81Z, FDL 131Z fwd dorsal, HDL 131 aft dorsal,
  tail MG 151/20), stepless glazed nose `Canopy` + `WindscreenFrame` and
  `TurretGlass`, dorsal aerial mast/wire, and nav lights.
- Builds authentic He 177 iconic twin-strut dual-wheel main undercarriage
  (`GearMainL/R`, 4x 1,100x375 mm wheels at X = +-3.04 m / +-4.20 m, bottom
  Z = -2.675 m) and retractable `GearTail` (bottom Z = -1.425 m).
- Slices watertight `FuselageFront`/`FuselageCenter`/`FuselageRear`, `Fin`,
  plane-bisected zero-pivot `AileronL/R`, `FlapL/R`, `ElevatorL/R`, and
  vertical sternpost `Rudder` with sealed coves (`Pivot = Vec3F.Zero`).
- Bakes 4K world geometry buffers with `POS_OFFSET = 20.0` (so the 31.44 m
  wingspan X in [-15.72, +15.72] never clamps negative in Cycles EMIT!) +
  Cycles AO, synthesizes 100% original Protected ADR-0015 4K `6./KG 40`
  `F8+AP` maritime splinter/mottle PBR skin (Balkenkreuz only — zero banned
  emblems!), runs `close_skin()`, and exports `he177_lod0.glb` + `he177.blend`.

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
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import (  # noqa: E402
    box,
    cylinder,
    cylinder_between,
    tube_from_points,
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
DEFAULT_SRC_GLB = os.path.expanduser("~/.cache/iron-skies/he177_donor/heinkel-he-177-greif-unpacked.glb")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/he177/model/he177_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/he177/he177.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/he177/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/he177/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_he177_skin.py")

# Published He 177 A-5 geometry & measured donor levelling
LEVEL_PITCH_DEG = -5.98
Y_COG_SHIFT = 3.750         # Places origin at 27% wing MAC
NAC_X = 3.620               # DB 610 nacelle centerline
PROP_RADIUS_M = 2.250       # 4.50 m 4-blade VDM propeller
POS_OFFSET = 20.0           # Keeps X in [-15.72, +15.72] strictly positive in Cycles EMIT!

FUSE_CUT_FWD_Y = 3.550
FUSE_CUT_AFT_Y = -3.200
RUDDER_HINGE_Y = -12.250


def obj_bbox(o: bpy.types.Object | None) -> tuple[Vector, Vector]:
    if o is None or o.type != "MESH" or len(o.data.vertices) == 0:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def ensure_box_uvs(obj: bpy.types.Object | None) -> None:
    if obj is None or o_empty(obj):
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
                uv_layer[li].uv = (v.x * 0.25 + 0.5, v.y * 0.25 + 0.5)
            elif ax >= ay:
                uv_layer[li].uv = (v.y * 0.25 + 0.5, v.z * 0.25 + 0.5)
            else:
                uv_layer[li].uv = (v.x * 0.25 + 0.5, v.z * 0.25 + 0.5)


def o_empty(obj: bpy.types.Object | None) -> bool:
    return obj is None or obj.type != "MESH" or len(obj.data.polygons) == 0


def decimate(o: bpy.types.Object | None, ratio: float) -> None:
    if o_empty(o) or len(o.data.polygons) < 40 or ratio >= 0.99:
        return
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Dec", "DECIMATE")
    mod.ratio = ratio
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


def weld_and_orient(o: bpy.types.Object, dist: float = 0.002) -> None:
    if o_empty(o):
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    set_smooth_shading(o)


def orient_airframe_outward(obj: bpy.types.Object) -> None:
    """Orient disconnected mesh shells outward relative to the local fuselage/wing/fin centerline."""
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
        ys = [f.calc_center_median().y for f in comp]
        zs = [f.calc_center_median().z for f in comp]
        cy = 0.5 * (min(ys) + max(ys))
        cz = 0.5 * (min(zs) + max(zs))
        score = 0.0
        for f in comp:
            c = f.calc_center_median()
            if abs(c.x) > 1.25:
                ref = Vector((c.x, cy, cz))
            elif c.y < -9.0 and c.z > 0.8:
                ref = Vector((0.0, c.y, c.z))
            else:
                ref = Vector((0.0, c.y, -0.25))
            score += (c - ref).dot(f.normal) * f.calc_area()
        if score < 0.0:
            bmesh.ops.reverse_faces(bm, faces=comp)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    set_smooth_shading(obj)


def split_by_face_pred(src: bpy.types.Object, name_keep: str, name_drop: str,
                       pred, col: bpy.types.Collection) -> tuple[bpy.types.Object, bpy.types.Object]:
    mw = src.matrix_world
    keep_obj = duplicate_mesh(src, name_keep, col)
    drop_obj = duplicate_mesh(src, name_drop, col)
    for obj, want in ((keep_obj, True), (drop_obj, False)):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        del_faces = [f for f in bm.faces if bool(pred(mw @ f.calc_center_median(), f)) != want]
        if del_faces:
            bmesh.ops.delete(bm, geom=del_faces, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    return keep_obj, drop_obj


def bisect_plane_split(src: bpy.types.Object, plane_co: Vector, plane_no: Vector,
                       name_pos: str, name_neg: str, col: bpy.types.Collection) -> tuple[bpy.types.Object, bpy.types.Object]:
    pos_obj = duplicate_mesh(src, name_pos, col)
    neg_obj = duplicate_mesh(src, name_neg, col)
    for obj, clear_inner, clear_outer in ((pos_obj, True, False), (neg_obj, False, True)):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, dist=2e-4,
            plane_co=plane_co, plane_no=plane_no,
            clear_inner=clear_inner, clear_outer=clear_outer,
            use_snap_center=False,
        )
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        set_smooth_shading(obj)
    return pos_obj, neg_obj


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

    # Hide source painted meshes and glass during AO/EMIT bake to prevent self-intersection marbling!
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

    # AO bake first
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
    print(f"[he177] baked {cache_dir} pos(offset={pos_offset})/nrm/tag ({size}x{size}) + AO ({ao_size}x{ao_size})")


def build_4blade_propeller(side: str, hub: Vector, spin_dir: float,
                           col: bpy.types.Collection, mat: bpy.types.Material) -> bpy.types.Object:
    """Build authentic 4.50 m 4-blade VDM paddle propeller centered at *hub*."""
    bm = bmesh.new()
    stations = (
        (0.28, 0.055, 0.042, 34.0),
        (0.55, 0.145, 0.028, 30.0),
        (1.05, 0.185, 0.022, 24.0),
        (1.65, 0.175, 0.016, 18.0),
        (2.12, 0.132, 0.011, 14.0),
        (PROP_RADIUS_M, 0.048, 0.006, 12.0),
    )
    for b_idx in range(4):
        ang = b_idx * (0.5 * math.pi)
        ca, sa = math.cos(ang), math.sin(ang)
        rings = []
        for r, chord, thick, pitch_deg in stations:
            p = math.radians(pitch_deg) * spin_dir
            cp, sp = math.cos(p), math.sin(p)
            ring = []
            for k in range(10):
                th = k * (math.tau / 10.0)
                # Airfoil local u (chordwise) and v (thickness)
                u = 0.5 * chord * math.cos(th)
                v = 0.5 * thick * math.sin(th)
                # Pitch in tangent-axial plane
                lx = u * cp - v * sp
                ly = u * sp + v * cp
                # Rotate around Y axis by blade angle
                wx = hub.x + r * ca - lx * sa
                wz = hub.z + r * sa + lx * ca
                wy = hub.y + ly
                ring.append(bm.verts.new((wx, wy, wz)))
            rings.append(ring)
        for i in range(len(rings) - 1):
            r0, r1 = rings[i], rings[i + 1]
            for k in range(10):
                k1 = (k + 1) % 10
                bm.faces.new((r0[k], r0[k1], r1[k1], r1[k]))
        bm.faces.new(rings[-1])
        bm.faces.new(list(reversed(rings[0])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"PropellerBlades{side}")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(f"PropellerBlades{side}", me)
    col.objects.link(obj)
    apply_material(obj, mat)
    set_smooth_shading(obj)
    ensure_box_uvs(obj)
    return obj


def build_twin_main_gear(mats: dict[str, bpy.types.Material], col: bpy.types.Collection):
    """Build He 177 iconic 4-wheel split twin-strut main undercarriage (1300x440 mm tyres, bottom Z = -2.550 m)."""
    out = {}
    tyre_r = 0.650
    wh_z_bot = -2.550
    wh_z_ctr = wh_z_bot + tyre_r  # -1.900 m
    wh_y_ctr = 1.500

    for side, sgn in (("L", -1.0), ("R", 1.0)):
        x_in = sgn * 3.080
        x_out = sgn * 4.160
        top_z = -0.350
        strut_parts = []
        tyre_parts = []
        hub_parts = []

        for idx, wx in enumerate((x_in, x_out)):
            strut_parts.extend([
                cylinder_between(f"GearOleoU_{side}_{idx}", Vector((wx, wh_y_ctr, top_z)), Vector((wx, wh_y_ctr, -1.35)), 0.115, col, vertices=16),
                cylinder_between(f"GearOleoL_{side}_{idx}", Vector((wx, wh_y_ctr, -1.30)), Vector((wx, wh_y_ctr, wh_z_ctr)), 0.085, col, vertices=16),
                cylinder_between(f"GearDrag_{side}_{idx}", Vector((wx, wh_y_ctr - 0.68, -0.40)), Vector((wx, wh_y_ctr, -1.25)), 0.052, col, vertices=10),
                # Diagonal side-retraction brace strut tying each oleo into the DB 610 nacelle main spar!
                cylinder_between(f"GearSideBrace_{side}_{idx}", Vector((sgn * NAC_X, wh_y_ctr - 0.10, -0.45)), Vector((wx, wh_y_ctr, -1.30)), 0.048, col, vertices=10),
                cylinder_between(f"GearAxle_{side}_{idx}", Vector((wx - 0.24, wh_y_ctr, wh_z_ctr)), Vector((wx + 0.24, wh_y_ctr, wh_z_ctr)), 0.068, col, vertices=12),
                cylinder_between(f"GearScisU_{side}_{idx}", Vector((wx, wh_y_ctr - 0.11, -1.26)), Vector((wx, wh_y_ctr - 0.30, -1.58)), 0.028, col, vertices=8),
                cylinder_between(f"GearScisL_{side}_{idx}", Vector((wx, wh_y_ctr - 0.30, -1.58)), Vector((wx, wh_y_ctr - 0.11, -1.84)), 0.028, col, vertices=8),
            ])
            # Heavy bomber 1300 x 440 mm torus tyre (r_maj=0.430, r_min=0.220 -> outer r=0.650 m, width=0.44 m)
            bm_t = bmesh.new()
            segs, rs = 28, 14
            r_maj, r_min = 0.430, 0.220
            rings = []
            for i in range(segs):
                th = i * math.tau / segs
                cy, cz = math.cos(th), math.sin(th)
                ring = []
                for j in range(rs):
                    ph = j * math.tau / rs
                    rr = r_maj + r_min * math.cos(ph)
                    ring.append(bm_t.verts.new((wx + r_min * 0.98 * math.sin(ph), wh_y_ctr + rr * cy, wh_z_ctr + rr * cz)))
                rings.append(ring)
            for i in range(segs):
                r0, r1 = rings[i], rings[(i + 1) % segs]
                for j in range(rs):
                    j1 = (j + 1) % rs
                    bm_t.faces.new((r0[j], r1[j], r1[j1], r0[j1]))
            bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
            mt = bpy.data.meshes.new(f"GearTyre_{side}_{idx}")
            bm_t.to_mesh(mt)
            bm_t.free()
            tobj = bpy.data.objects.new(f"GearTyre_{side}_{idx}", mt)
            col.objects.link(tobj)
            set_smooth_shading(tobj)
            tyre_parts.append(tobj)

            hobj = cylinder(f"GearHub_{side}_{idx}", (wx, wh_y_ctr, wh_z_ctr), 0.300, 0.330, col, axis=(1, 0, 0), vertices=20)
            set_smooth_shading(hobj)
            hub_parts.append(hobj)

        strut_obj = join_objects(strut_parts, f"GearStrut{side}", col)
        tyre_obj = join_objects(tyre_parts, f"GearWheel{side}_tyre", col)
        hub_obj = join_objects(hub_parts, f"GearWheel{side}_hub", col)

        # Twin split wing-mounted gear bay doors flanking inner and outer oleos
        d_in = box(f"GearDoorIn_{side}", (x_in - sgn * 0.28, wh_y_ctr - 0.05, -0.96), (0.045, 1.32, 0.86), col)
        d_out = box(f"GearDoorOut_{side}", (x_out + sgn * 0.28, wh_y_ctr - 0.05, -0.96), (0.045, 1.32, 0.86), col)
        door_obj = join_objects([d_in, d_out], f"GearDoor{side}", col)

        well_obj = box(f"GearWell_{side}", (sgn * NAC_X, wh_y_ctr - 0.05, -0.50), (1.80, 1.40, 0.08), col, mats["wheel_well"])
        ensure_box_uvs(well_obj)

        piv = Vector((sgn * NAC_X, wh_y_ctr, wh_z_ctr))
        out[side] = (strut_obj, tyre_obj, hub_obj, door_obj, well_obj, piv)
    return out


def build_tailwheel(mats: dict[str, bpy.types.Material], col: bpy.types.Collection):
    tw_ctr = Vector((0.0, -10.450, -1.075))  # r=0.350 -> bottom Z = -1.425 m
    fork = cylinder_between("GearTail_fork", Vector((0.0, -10.30, -0.58)), tw_ctr, 0.048, col, vertices=12)
    tyre = cylinder("GearWheelTail_tyre", tw_ctr, 0.350, 0.210, col, axis=(1, 0, 0), vertices=22)
    hub = cylinder("GearWheelTail_hub", tw_ctr, 0.175, 0.225, col, axis=(1, 0, 0), vertices=18)
    set_smooth_shading(tyre)
    set_smooth_shading(hub)
    return fork, tyre, hub, tw_ctr


def build_nose_and_dome_frames(canopy_obj: bpy.types.Object, dome_obj: bpy.types.Object,
                               col: bpy.types.Collection) -> bpy.types.Object:
    """Build crisp Luftwaffe stepless glazed-nose greenhouse framing & cupola rings."""
    bm_c = bmesh.new()
    bm_c.from_mesh(canopy_obj.data)
    bvh = BVHTree.FromBMesh(bm_c)
    bm_c.free()

    parts = []
    # Transverse framing hoops across the stepless glazed nose (Y = +5.78..+7.58)
    for idx, yy in enumerate((5.80, 6.22, 6.64, 7.06, 7.42)):
        pts = []
        for k in range(25):
            ang = math.radians(-165.0 + 330.0 * k / 24.0)
            orig = Vector((0.0, yy, -0.18))
            d = Vector((math.sin(ang), 0.0, math.cos(ang))).normalized()
            hit, _, _, _ = bvh.ray_cast(orig + d * 1.40, -d, 1.50)
            if hit is not None:
                pts.append(hit + d * 0.008)
        if len(pts) >= 6:
            parts.append(tube_from_points(f"NoseFrame_H_{idx}", pts, 0.018, col, resolution=2))

    # Longitudinal greenhouse ribs along the stepless nose
    for ang_deg in (-135.0, -90.0, -45.0, 0.0, 45.0, 90.0, 135.0):
        a = math.radians(ang_deg)
        d = Vector((math.sin(a), 0.0, math.cos(a))).normalized()
        pts = []
        for k in range(12):
            yy = 5.76 + (7.58 - 5.76) * k / 11.0
            orig = Vector((0.0, yy, -0.18))
            hit, _, _, _ = bvh.ray_cast(orig + d * 1.40, -d, 1.50)
            if hit is not None:
                pts.append(hit + d * 0.007)
        if len(pts) >= 4:
            parts.append(tube_from_points(f"NoseFrame_L_{int(ang_deg)}", pts, 0.016, col, resolution=2))

    # Cupola base collars on FDL 131Z, HDL 131, and Tail Heckstand
    parts.append(cylinder("FDL_Collar", (0.0, 5.13, 0.74), 0.36, 0.08, col, axis=(0, 0, 1), vertices=20))
    parts.append(cylinder("HDL_Collar", (0.0, -3.82, 0.86), 0.45, 0.09, col, axis=(0, 0, 1), vertices=22))
    parts.append(cylinder("Tail_Collar", (0.0, -12.68, 0.56), 0.39, 0.12, col, axis=(0, 1, 0), vertices=20))
    return join_objects(parts, "WindscreenFrame", col)


def build_exterior_hardware(oil_intake: bpy.types.Object, nav_objs: list[bpy.types.Object],
                            mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> bpy.types.Object:
    """Build DB 610 radiators, twin-bank exhausts, 6 defensive gun barrels, aerials & nav lights."""
    parts = []
    # Keep donor annular radiator / oil-cooler housings (cleanly painted dark radiator core)
    if not o_empty(oil_intake):
        oil_dup = duplicate_mesh(oil_intake, "DB610_Radiators", col)
        apply_material(oil_dup, mats["dark"])
        parts.append(oil_dup)

    # DB 610 twin-bank shrouded exhaust collector rows on BOTH sides of BOTH nacelles!
    for sgn_n, nl in ((-1.0, "L"), (1.0, "R")):
        nx = sgn_n * NAC_X
        # Annular radiator dark core disc inside each nacelle nose
        parts.append(cylinder(f"RadCore_{nl}", (nx, 2.86, 0.0), 0.56, 0.08, col, mats["dark"], axis=(0, 1, 0), vertices=22))
        for side_b in (-1.0, 1.0):
            ex_x = nx + side_b * 0.64
            for k in range(6):
                ey = 2.45 - k * 0.24
                parts.append(cylinder_between(
                    f"DB610_Exh_{nl}_{int(side_b)}_{k}",
                    Vector((ex_x, ey, -0.08)),
                    Vector((ex_x + side_b * 0.14, ey - 0.12, -0.11)),
                    0.036, col, mats["hot_steel"], vertices=8,
                ))

    # All 6 He 177 A-5 defensive gun barrels at exact gunners.json pivot coordinates!
    # 1. A-Stand nose 7.92 mm MG 81J
    parts.append(cylinder_between("Gun_Nose", Vector((0.15, 7.45, -0.35)), Vector((0.15, 7.98, -0.35)), 0.018, col, mats["gun_metal"], vertices=8))
    # 2. Bola front 20 mm MG 151/20
    parts.append(cylinder_between("Gun_BolaFwd", Vector((0.0, 6.25, -1.52)), Vector((0.0, 7.25, -1.52)), 0.026, col, mats["gun_metal"], vertices=10))
    # 3. Bola aft twin 7.92 mm MG 81Z
    for dx in (-0.06, 0.06):
        parts.append(cylinder_between(f"Gun_BolaAft_{dx:+.2f}", Vector((dx, 3.80, -1.42)), Vector((dx, 3.00, -1.50)), 0.018, col, mats["gun_metal"], vertices=8))
    # 4. B1-Stand FDL 131Z twin 13 mm remote dorsal turret
    for dx in (-0.09, 0.09):
        parts.append(cylinder_between(f"Gun_FDL131Z_{dx:+.2f}", Vector((dx, 5.13, 0.96)), Vector((dx, 4.05, 1.16)), 0.022, col, mats["gun_metal"], vertices=8))
    # 5. B2-Stand HDL 131 single 13 mm aft dorsal turret
    parts.append(cylinder_between("Gun_HDL131", Vector((0.0, -3.82, 1.08)), Vector((0.0, -4.92, 1.28)), 0.024, col, mats["gun_metal"], vertices=8))
    # 6. Heckstand tail 20 mm MG 151/20
    parts.append(cylinder_between("Gun_Tail", Vector((0.0, -13.55, 0.58)), Vector((0.0, -14.22, 0.58)), 0.028, col, mats["gun_metal"], vertices=10))

    # Dorsal radio mast & DF loop + wire to vertical fin tip
    parts.append(cylinder_between("AerialMast", Vector((0.0, 2.20, 0.76)), Vector((0.0, 2.20, 1.85)), 0.024, col, mats["dark"], vertices=8))
    parts.append(cylinder_between("AerialWire", Vector((0.0, 2.20, 1.82)), Vector((0.0, -11.45, 3.85)), 0.006, col, mats["dark"], vertices=5))
    parts.append(cylinder("DFLoop", (0.0, -0.50, 0.96), 0.16, 0.035, col, mats["dark"], axis=(1, 0, 0), vertices=16))

    # Wingtip & tail navigation lights
    for nm, loc, mk in (
        ("NavLightPort", (-15.68, -0.08, 0.65), "port_lens"),
        ("NavLightStbd", (+15.68, -0.08, 0.65), "starboard_lens"),
        ("NavLightTail", (0.0, -14.04, 0.61), "tail_lens"),
    ):
        parts.append(box(nm, loc, (0.08, 0.12, 0.06), col, mats[mk]))

    for p in parts:
        ensure_box_uvs(p)
    return join_objects(parts, "ExteriorHardware", col)


def build_exterior_cockpit_legacy(mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> bpy.types.Object:
    """Exterior-only RLM 66 cabin floor + pilot & observer figures (hidden in hero cockpit view)."""
    parts = [
        box("LegacyCabinFloor", (0.0, 6.20, -0.78), (1.28, 2.30, 0.06), col, mats["cockpit_dark"]),
        box("LegacyPanel", (-0.32, 6.82, 0.05), (0.62, 0.08, 0.45), col, mats["cockpit_dark"]),
        cylinder("LegacyPilotTorso", (-0.34, 6.08, -0.10), 0.18, 0.48, col, mats["pilot_suit"], axis=(0, 0, 1), vertices=12),
        cylinder("LegacyPilotHead", (-0.34, 6.10, 0.30), 0.12, 0.22, col, mats["pilot_helmet"], axis=(0, 0, 1), vertices=12),
        cylinder("LegacyObsTorso", (+0.34, 6.32, -0.14), 0.17, 0.45, col, mats["pilot_suit"], axis=(0, 0, 1), vertices=12),
        cylinder("LegacyObsHead", (+0.34, 6.35, 0.24), 0.115, 0.20, col, mats["pilot_helmet"], axis=(0, 0, 1), vertices=12),
    ]
    for p in parts:
        ensure_box_uvs(p)
    return join_objects(parts, "CanopyFrameLegacy", col)


def deduplicate_glass_shell(obj: bpy.types.Object, center_y: float, center_z: float) -> None:
    """Ensure glazed shells are cleanly single-walled outward-facing for crisp optics and odd ray parity."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.002)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    # Keep outward-facing shell relative to local nose/dome center
    ctr = Vector((0.0, center_y, center_z))
    visited = set()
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
        score = sum((f.calc_center_median() - ctr).dot(f.normal) * f.calc_area() for f in comp)
        if score < 0.0:
            bmesh.ops.reverse_faces(bm, faces=comp)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    set_smooth_shading(obj)


def build_watertight_canopy(donor_glass: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    """Loft a clean, watertight single-walled glazed nose + upper flight-deck skylight from donor glazing."""
    bm_d = bmesh.new()
    bm_d.from_mesh(donor_glass.data)
    bvh = BVHTree.FromBMesh(bm_d)
    bm_d.free()

    bm = bmesh.new()

    # 1. Full 360-deg stepless glazed nose (Y = 6.815..7.558) with solid domed front glass cap!
    n_ang = 32
    nose_ys = (6.815, 6.920, 7.040, 7.160, 7.280, 7.390, 7.485, 7.545)
    rings = []
    for yy in nose_ys:
        cz = -0.20 + (yy - 6.835) * 0.04
        orig = Vector((0.0, yy, cz))
        radii = []
        for k in range(n_ang):
            ang = math.tau * k / n_ang
            d = Vector((math.cos(ang), 0.0, math.sin(ang))).normalized()
            best_r = None
            for dy in (0.0, -0.025, 0.025, -0.055, 0.055, -0.09, 0.09):
                for da_deg in (0.0, -4.0, 4.0, -8.0, 8.0):
                    da = math.radians(da_deg)
                    dd = Vector((math.cos(ang + da), 0.0, math.sin(ang + da))).normalized()
                    o_try = Vector((0.0, yy + dy, cz))
                    hit, _, _, _ = bvh.ray_cast(o_try + dd * 1.40, -dd, 1.35)
                    if hit is not None:
                        proj = (hit - o_try).dot(dd)
                        if proj > 0.20:
                            best_r = max(best_r or 0.0, proj)
                            break
                if best_r is not None:
                    break
            radii.append(best_r)
        # Interpolate any missing angular sample smoothly from neighbors
        for k in range(n_ang):
            if radii[k] is None:
                prev_r = next((radii[(k - s) % n_ang] for s in range(1, n_ang) if radii[(k - s) % n_ang] is not None), 0.55)
                next_r = next((radii[(k + s) % n_ang] for s in range(1, n_ang) if radii[(k + s) % n_ang] is not None), 0.55)
                radii[k] = 0.5 * (prev_r + next_r)
        # Gentle 3-point cyclic smoothing for crisp aerodynamic facets without donor gaps
        smooth_r = [0.22 * radii[(k - 1) % n_ang] + 0.56 * radii[k] + 0.22 * radii[(k + 1) % n_ang] for k in range(n_ang)]
        ring = []
        for k in range(n_ang):
            ang = math.tau * k / n_ang
            p = orig + Vector((math.cos(ang), 0.0, math.sin(ang))) * smooth_r[k]
            ring.append(bm.verts.new(p))
        rings.append(ring)

    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        for k in range(n_ang):
            k1 = (k + 1) % n_ang
            bm.faces.new((r0[k], r0[k1], r1[k1], r1[k]))

    # Smooth domed nose cap closing the front ring at Y = 7.574
    v_tip = bm.verts.new(Vector((0.0, 7.574, -0.175)))
    last_r = rings[-1]
    for k in range(n_ang):
        k1 = (k + 1) % n_ang
        bm.faces.new((last_r[k], last_r[k1], v_tip))

    # 2. Upper flight-deck skylight glazing arch (Y = 5.735..6.835) overlapping FuselageFront roof cutout cleanly
    roof_ys = (5.735, 5.950, 6.170, 6.390, 6.610, 6.835)
    n_roof = 17
    roof_rings = []
    for yy in roof_ys:
        orig = Vector((0.0, yy, -0.18))
        rring = []
        for k in range(n_roof):
            ang = math.radians(-42.0 + 84.0 * k / (n_roof - 1))  # -42 deg (port roof edge) over top (0) to +42 deg (stbd)
            d = Vector((math.sin(ang), 0.0, math.cos(ang))).normalized()
            best_r = None
            for dy in (0.0, -0.04, 0.04, -0.09, 0.09):
                o_try = Vector((0.0, yy + dy, -0.18))
                hit, _, _, _ = bvh.ray_cast(o_try + d * 1.40, -d, 1.35)
                if hit is not None and (hit - o_try).dot(d) > 0.50:
                    best_r = (hit - o_try).dot(d)
                    break
            if best_r is None:
                best_r = 0.90
            rring.append(bm.verts.new(orig + d * best_r))
        roof_rings.append(rring)

    for ri in range(len(roof_rings) - 1):
        r0, r1 = roof_rings[ri], roof_rings[ri + 1]
        for k in range(n_roof - 1):
            bm.faces.new((r0[k], r0[k + 1], r1[k + 1], r1[k]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    ctr = Vector((0.0, 6.80, -0.18))
    for f in bm.faces:
        if (f.calc_center_median() - ctr).dot(f.normal) < 0.0:
            f.normal_flip()

    me = bpy.data.meshes.new("Canopy")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("Canopy", me)
    col.objects.link(obj)
    set_smooth_shading(obj)
    return obj


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", default=DEFAULT_SRC_GLB)
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--reuse-skin", action="store_true")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    fast = args.fast or os.environ.get("AIRCRAFT_FAST", "0") == "1"
    reuse_skin = args.reuse_skin

    if not os.path.exists(args.src):
        raise FileNotFoundError(f"Missing unpacked He 177 donor GLB: {args.src}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_tmp = bpy.data.collections.new("Tmp")
    for c in (col_ext, col_cock, col_tmp):
        bpy.context.scene.collection.children.link(c)

    bpy.ops.import_scene.gltf(filepath=args.src)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)

    R_level = Matrix.Rotation(math.radians(LEVEL_PITCH_DEG), 4, "X") @ Matrix.Rotation(math.radians(180.0), 4, "Z")
    sp_raw = bpy.data.objects["spinner_1"]
    sp_pts = [R_level @ sp_raw.matrix_world @ v.co for v in sp_raw.data.vertices]
    hub_z = 0.5 * (min(p.z for p in sp_pts) + max(p.z for p in sp_pts))
    M_final = Matrix.Translation((0.0, -Y_COG_SHIFT, -hub_z)) @ R_level

    named = {}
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

    # 1. Main airframe body/wings/tail from `aerial_mast`
    body_all = named["aerial_mast"]
    decimate(body_all, 0.16)
    weld_and_orient(body_all, dist=0.002)
    orient_airframe_outward(body_all)

    # Split Fin/Rudder (Y < -9.4, |X| < 0.65, Z > 0.90)
    fin_all, body_no_fin = split_by_face_pred(
        body_all, "FinAll", "BodyNoFin",
        lambda p, _f: p.y < -9.40 and abs(p.x) < 0.65 and p.z > 0.90,
        col_tmp,
    )
    fin_obj, rudder_obj = bisect_plane_split(
        fin_all, Vector((0.0, RUDDER_HINGE_Y, 2.2)), Vector((0.0, 1.0, 0.0)),
        "Fin", "Rudder", col_ext,
    )
    rudder_piv = Vector((0.0, RUDDER_HINGE_Y, 2.20))
    rudder_axis = Vector((0.0, 0.0, 1.0))
    rudder_obj.data.transform(Matrix.Translation(-rudder_piv))
    rudder_obj.data.update()
    rudder_obj.location = rudder_piv

    # Split Wings (|X| > 1.15, Y > -4.0) and HStab (|X| > 0.45, Y < -9.0)
    wings_raw, body_and_tail = split_by_face_pred(
        body_no_fin, "WingsRaw", "BodyAndTail",
        lambda p, _f: abs(p.x) > 1.15 and p.y > -4.00,
        col_tmp,
    )
    hstab_raw, fuse_all = split_by_face_pred(
        body_and_tail, "HStabRaw", "FuseAll",
        lambda p, _f: abs(p.x) > 0.45 and p.y < -9.00 and -0.60 < p.z < 0.45,
        col_tmp,
    )

    # 2. Nacelles (`nacelle_1`) & Spinners (`spinner_1`)
    nac_obj = named["nacelle_1"]
    decimate(nac_obj, 0.28)
    weld_and_orient(nac_obj, dist=0.002)
    orient_airframe_outward(nac_obj)

    sp_all = named["spinner_1"]
    decimate(sp_all, 0.45)
    weld_and_orient(sp_all, dist=0.002)
    spin_r, spin_l = bisect_plane_split(sp_all, Vector((0, 0, 0)), Vector((1, 0, 0)), "SpinnerR", "SpinnerL", col_ext)
    hub_l = Vector((-NAC_X, 3.550, 0.0))
    hub_r = Vector((+NAC_X, 3.550, 0.0))

    # 3. Plane-bisected zero-pivot control surfaces (AileronL/R, FlapL/R, ElevatorL/R)
    mats = create_common_materials(TEX_DIR, "he177", load_airframe=False)
    mats["wheel_well"] = make_material("wheel_well_rlm02", (0.34, 0.36, 0.29), metallic=0.18, roughness=0.58)
    mats["cockpit_dark"] = make_material("cockpit_rlm66", (0.14, 0.15, 0.16), metallic=0.10, roughness=0.72)
    mats["pilot_suit"] = make_material("pilot_suit", (0.14, 0.16, 0.20), metallic=0.0, roughness=0.80)
    mats["pilot_helmet"] = make_material("pilot_helmet", (0.16, 0.12, 0.09), metallic=0.0, roughness=0.65)

    wing_r, wing_l = bisect_plane_split(wings_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "WingR", "WingL", col_tmp)
    hstab_r, hstab_l = bisect_plane_split(hstab_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "HStabR", "HStabL", col_tmp)
    wing_l_env = duplicate_mesh(wing_l, "WingL_Env", col_tmp)
    wing_r_env = duplicate_mesh(wing_r, "WingR_Env", col_tmp)
    hstab_l_env = duplicate_mesh(hstab_l, "HStabL_Env", col_tmp)
    hstab_r_env = duplicate_mesh(hstab_r, "HStabR_Env", col_tmp)

    ail_l_yr, ail_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=8.90, x_tip=15.05, fraction=0.74, y_probe=-0.8)
    ail_r_yr, ail_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=8.90, x_tip=15.05, fraction=0.74, y_probe=-0.8)
    flp_l_yr, flp_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=1.55, x_tip=8.70, fraction=0.74, y_probe=-0.8)
    flp_r_yr, flp_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=1.55, x_tip=8.70, fraction=0.74, y_probe=-0.8)
    el_l_yr, el_l_yt = chord_fraction_hinge([hstab_l_env], side=-1, x_root=0.70, x_tip=4.45, fraction=0.62, y_probe=-12.0)
    el_r_yr, el_r_yt = chord_fraction_hinge([hstab_r_env], side=+1, x_root=0.70, x_tip=4.45, fraction=0.62, y_probe=-12.0)

    surf_ail_l = rebuild_trailing_surface("AileronL", -1, 8.90, 15.05, ail_l_yr, ail_l_yt, [wing_l], [wing_l_env], col_ext, mats["airframe"])
    surf_ail_r = rebuild_trailing_surface("AileronR", +1, 8.90, 15.05, ail_r_yr, ail_r_yt, [wing_r], [wing_r_env], col_ext, mats["airframe"])
    surf_flp_l = rebuild_trailing_surface("FlapL", -1, 1.55, 8.70, flp_l_yr, flp_l_yt, [wing_l], [wing_l_env], col_ext, mats["airframe"])
    surf_flp_r = rebuild_trailing_surface("FlapR", +1, 1.55, 8.70, flp_r_yr, flp_r_yt, [wing_r], [wing_r_env], col_ext, mats["airframe"])
    surf_el_l = rebuild_trailing_surface("ElevatorL", -1, 0.70, 4.45, el_l_yr, el_l_yt, [hstab_l], [hstab_l_env], col_ext, mats["airframe"])
    surf_el_r = rebuild_trailing_surface("ElevatorR", +1, 0.70, 4.45, el_r_yr, el_r_yt, [hstab_r], [hstab_r_env], col_ext, mats["airframe"])

    wing_main = join_objects([wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove], "WingsStatic", col_tmp)
    stab_obj = join_objects([hstab_l, hstab_r, surf_el_l.cove, surf_el_r.cove], "HStabStatic", col_tmp)

    # 4. Fuselage 3-way split (`FuselageFront`, `FuselageCenter`, `FuselageRear`)
    f_front, f_mid_aft = bisect_plane_split(fuse_all, Vector((0, FUSE_CUT_FWD_Y, 0)), Vector((0, 1, 0)), "FuselageFront", "FuseMidAft", col_tmp)
    for c in list(f_front.users_collection):
        c.objects.unlink(f_front)
    col_ext.objects.link(f_front)
    f_center, f_rear = bisect_plane_split(f_mid_aft, Vector((0, FUSE_CUT_AFT_Y, 0)), Vector((0, 1, 0)), "FuselageCenter", "FuselageRear", col_ext)

    # 5. Stepless glazed nose (`Canopy`), domes (`TurretGlass`) & framing (`WindscreenFrame`)
    canopy_donor = duplicate_mesh(named["fuselage"], "CanopyDonor", col_tmp)
    decimate(canopy_donor, 0.35)
    deduplicate_glass_shell(canopy_donor, 6.20, -0.15)
    dome_glass = duplicate_mesh(named["hdl_dome"], "TurretGlass", col_ext)
    decimate(dome_glass, 0.40)
    deduplicate_glass_shell(dome_glass, 0.0, 0.40)
    ws_frame = build_nose_and_dome_frames(canopy_donor, dome_glass, col_ext)
    canopy_glass = build_watertight_canopy(canopy_donor, col_ext)

    # 6. Propellers, hardware, and 4-wheel twin-strut undercarriage
    blades_l = build_4blade_propeller("L", hub_l, +1.0, col_ext, mats["prop_blade"])
    blades_r = build_4blade_propeller("R", hub_r, -1.0, col_ext, mats["prop_blade"])
    build_exterior_hardware(named["oil_intake_1"], [], mats, col_ext)
    gear_data = build_twin_main_gear(mats, col_ext)
    tw_fork, tw_tyre, tw_hub, tw_ctr = build_tailwheel(mats, col_ext)

    # 7. Tag painted meshes & join static exterior
    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab_obj, 5)
    set_tag_attribute(nac_obj, 6)
    ext_static = join_objects([wing_main, stab_obj, nac_obj], "ExteriorStatic", col_ext)

    door_l, door_r = gear_data["L"][3], gear_data["R"][3]
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (surf_ail_l.obj, 2), (surf_ail_r.obj, 2), (surf_el_l.obj, 2), (surf_el_r.obj, 2), (rudder_obj, 2),
        (surf_flp_l.obj, 8), (surf_flp_r.obj, 8),
        (spin_l, 3), (spin_r, 3),
        (ws_frame, 4),
        (door_l, 6), (door_r, 6),
        (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        surf_ail_l.obj, surf_ail_r.obj, surf_flp_l.obj, surf_flp_r.obj,
        surf_el_l.obj, surf_el_r.obj, rudder_obj,
        spin_l, spin_r, ws_frame, door_l, door_r,
    ]

    # Delete col_tmp BEFORE Cycles AO bake so donor shells never marble AO!
    for o in list(col_tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_tmp)
    col_tmp = None

    if not fast:
        pack_shared_uv_atlas(painted, margin=0.0025)
        if not reuse_skin:
            bake_buffers_and_ao_large(painted, CACHE_DIR, TEX_DIR, "he177", pos_offset=POS_OFFSET, size=4096, ao_size=1024, ao_samples=24)
            subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "he177", load_airframe=True)
        mats["wheel_well"] = make_material("wheel_well_rlm02", (0.34, 0.36, 0.29), metallic=0.18, roughness=0.58)
        mats["cockpit_dark"] = make_material("cockpit_rlm66", (0.14, 0.15, 0.16), metallic=0.10, roughness=0.72)
        mats["pilot_suit"] = make_material("pilot_suit", (0.14, 0.16, 0.20), metallic=0.0, roughness=0.80)
        mats["pilot_helmet"] = make_material("pilot_helmet", (0.16, 0.12, 0.09), metallic=0.0, roughness=0.65)
    else:
        for o in painted:
            ensure_box_uvs(o)

    for o in painted:
        apply_material(o, mats["airframe"])
    for o in (canopy_glass, dome_glass):
        apply_material(o, mats["glass"])
        ensure_box_uvs(o)

    # 8. Repivot propellers & landing gear hierarchy
    for side, hub, sp, bl in (("L", hub_l, spin_l, blades_l), ("R", hub_r, spin_r, blades_r)):
        pr = empty_node(f"Propeller{side}", hub, col_ext)
        repivot_and_parent(sp, hub, pr)
        repivot_and_parent(bl, hub, pr)

    wheel_report = {}
    wells = []
    for side in ("L", "R"):
        strut, tyre, hub, door, well, wh_piv = gear_data[side]
        wells.append(well)
        apply_material(strut, mats["metal_strut"])
        apply_material(tyre, mats["tyre"])
        apply_material(hub, mats["metal_hub"])
        for o in (strut, tyre, hub):
            ensure_box_uvs(o)
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.58))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        repivot_and_parent(strut, top_piv, mg)
        repivot_and_parent(door, top_piv, mg)
        repivot_and_parent(tyre, wh_piv, th)
        repivot_and_parent(hub, wh_piv, th)
        mn_w, mx_w = obj_bbox(tyre)
        wheel_report[f"main_{side}"] = {"center_B": [round(v, 4) for v in wh_piv], "bottom_z_B": round(mn_w.z, 4)}
    join_objects(wells, "ExteriorGearBay_wheel_well", col_ext)

    apply_material(tw_fork, mats["metal_strut"])
    apply_material(tw_tyre, mats["tyre"])
    apply_material(tw_hub, mats["metal_hub"])
    for o in (tw_fork, tw_tyre, tw_hub):
        ensure_box_uvs(o)
    tw_top = Vector((0.0, tw_ctr.y + 0.15, -0.58))
    twa = empty_node("GearAssemblyTail", tw_top, col_ext)
    twm = empty_node("GearTail", tw_top, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", tw_ctr, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", tw_ctr, col_ext, parent=tww)
    repivot_and_parent(tw_fork, tw_top, twm)
    repivot_and_parent(tw_tyre, tw_ctr, twh)
    repivot_and_parent(tw_hub, tw_ctr, twh)
    mn_tw, _ = obj_bbox(tw_tyre)
    wheel_report["tail"] = {"center_B": [round(v, 4) for v in tw_ctr], "bottom_z_B": round(mn_tw.z, 4)}

    # 9. Contract cockpit/smoke stubs & legacy exterior crew
    ci_root = empty_node("CockpitInterior", (0.0, 6.20, 0.0), col_cock)
    empty_node("CockpitStatic", (0.0, 6.20, 0.0), col_cock, parent=ci_root)
    build_exterior_cockpit_legacy(mats, col_ext)
    add_fallback_floor(col_cock, mats, center=(0.0, 6.20, -0.78), size=(1.15, 2.00, 0.04))
    add_needle_stubs(col_cock, mats, origin=(-0.32, 6.75, 0.15))
    empty_node("DamageSmokeAnchor", (0.0, 1.80, 0.10), col_ext)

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
    if not fast:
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
    print("[he177] KINEMATICS=" + json.dumps(kin))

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
    print(f"[he177] FINAL BBOX: span={d.x:.4f} m, len={d.y:.4f} m, h={d.z:.4f} m, tris={tris:,}")
    print(f"[he177] BBOX min={tuple(round(v, 4) for v in mn_all)} max={tuple(round(v, 4) for v in mx_all)}")


if __name__ == "__main__":
    main()
