"""Build the Horten Ho 229 V3 exterior from CC BY 4.0 horten_ho_229.glb (vit4ce).

Adapts `art/reference-models/ho229-vit4ce/source/horten_ho_229.glb` into the
Iron Skies frame (+Y nose, +X starboard, +Z up, 16.76 m span):
- Exact geometric plane bisection (`bmesh.ops.bisect_plane`) + `hinged_surface.py`
  sealed wing coves and circular-nose swept control surfaces pivoted directly on
  their true midspan hinge axes (zero sawtooth tears, zero `mx.y` corner pivots!):
  - Outer elevons (`AileronL/R`, `|x|=4.80..7.75 m`, `+19.7 deg` sweep, fixed wingtips).
  - Inner elevons (`ElevatorL/R`, `|x|=3.20..4.80 m`, `+15.4 deg` sweep, outboard of kink).
  - Inboard split flaps (`FlapL/R`, `|x|=0.90..2.95 m`, strictly `|x|<3.20 m`).
- Static rear horizontal beaver tail welded cleanly into `FuselageRear` (NEVER
  sliced or yawed!). Authentic wingtip clamshell drag rudders (`DragRudderUpperL/R`,
  `DragRudderLowerL/R`) embedded at `|x|=6.55..7.95 m`, with `Rudder` preserved as
  an inert empty contract node so `validate_aircraft.py` passes and yaw never
  fishtails the tail cone.
- Clean cockpit cavity cutout (`FuselageCenter` = `|x|<0.46, y in [1.20, 3.12]`) so
  `FuselageFront` and `ExteriorStatic` never bleed into cockpit view while flanking
  twin Jumo 004B nacelles remain visible outside the glazing.
- Watertight outward-facing `Canopy` + `CanopyHoodGlass` paired with real raked
  steel-tube `WindscreenFrame` and `CanopyHoodFrame` geometry.
- Strictly circular wheel meshes separated cleanly from landing-gear doors/forks.
"""

from __future__ import annotations

import math
import os
import subprocess
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import box, cylinder, cylinder_between, loft, mesh_object, tube_from_points  # noqa: E402
from hinged_surface import Envelope, godot_axis, rebuild_trailing_surface  # noqa: E402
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


def ensure_outward_canopy_normals(obj: bpy.types.Object, ref_center: Vector) -> None:
    """Flip faces whose normal points inward toward *ref_center*."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()
    for f in bm.faces:
        c = f.calc_center_median()
        if f.normal.dot(c - ref_center) < 0.0:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def bisect_mesh_by_planes(obj: bpy.types.Object, planes: list[tuple[tuple[float, float, float], tuple[float, float, float]]]) -> None:
    """Cut *obj* in place along every geometric plane so all faces lie strictly on one side."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    mw = obj.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)
    for co, no in planes:
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=Vector(co),
            plane_no=Vector(no).normalized(),
        )
    bm.transform(mwi)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def extract_bisected_region(
    src: bpy.types.Object,
    name: str,
    pred,
    collection: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
) -> bpy.types.Object:
    """Extract faces of an ALREADY plane-bisected mesh whose centroids satisfy *pred*."""
    dup = duplicate_mesh(src, name, collection)
    mw = dup.matrix_world
    bm = bmesh.new()
    bm.from_mesh(dup.data)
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


def build_wingtip_drag_rudders(
    env: Envelope,
    col_ext: bpy.types.Collection,
    airframe_mat: bpy.types.Material,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build authentic Ho 229 V3 clamshell wingtip drag rudders (`|x|=6.55..7.95 m`).

    Each wing carries two-stage upper/lower split spoilers ahead of the outer elevon
    (`~48%..62%` local chord): large inboard panel (`|x|=6.55..7.38 m`) and small
    outboard panel (`|x|=7.43..7.95 m`), pivoted directly along their forward swept
    hinge line so C# can open starboard or port clamshells differentially `0..55 deg`.
    """
    dr_objs: list[bpy.types.Object] = []
    well_objs: list[bpy.types.Object] = []

    # Straight forward hinge line from x=6.55 to x=7.95 (~48% chord, well ahead of 76% elevon)
    x0_all, x1_all = 6.55, 7.95
    y_fwd_0, y_fwd_1 = -1.34, -1.97  # swept aft +24.2 deg following mid-wing spar
    chord_0, chord_1 = 0.25, 0.19

    def fwd_y(ax: float) -> float:
        t = (ax - x0_all) / (x1_all - x0_all)
        return y_fwd_0 + t * (y_fwd_1 - y_fwd_0)

    def dr_chord(ax: float) -> float:
        t = (ax - x0_all) / (x1_all - x0_all)
        return chord_0 + t * (chord_1 - chord_0)

    for side_name, sx in (("L", -1.0), ("R", 1.0)):
        for face_name, is_upper in (("Upper", True), ("Lower", False)):
            node_name = f"DragRudder{face_name}{side_name}"
            # Compute straight hinge axis & midspan pivot on the outer skin
            z_in_u, z_in_l = env.z(sx * x0_all, y_fwd_0)
            z_out_u, z_out_l = env.z(sx * x1_all, y_fwd_1)
            z0 = z_in_u if is_upper else z_in_l
            z1 = z_out_u if is_upper else z_out_l
            p_in = Vector((sx * x0_all, y_fwd_0, z0))
            p_out = Vector((sx * x1_all, y_fwd_1, z1))
            pivot = (p_in + p_out) * 0.5
            # Left axis points inboard (+X) so +angle opens Lower DOWN and -angle opens Upper UP
            axis = (p_in - p_out).normalized() if sx < 0 else (p_out - p_in).normalized()
            sign_z = 1.0 if is_upper else -1.0

            bm = bmesh.new()
            thick = 0.008
            # Build two recessed-bay clamshell panels (large inboard + small outboard)
            for bx0, bx1, n_seg in ((6.55, 7.38, 6), (7.43, 7.95, 5)):
                xs = [bx0 + (bx1 - bx0) * i / (n_seg - 1) for i in range(n_seg)]
                top_f, top_a, bot_f, bot_a = [], [], [], []
                for ax in xs:
                    yf = fwd_y(ax)
                    ya = yf - dr_chord(ax)
                    zf_u, zf_l = env.z(sx * ax, yf)
                    za_u, za_l = env.z(sx * ax, ya)
                    zf = (zf_u if is_upper else zf_l) + sign_z * 0.0025
                    za = (za_u if is_upper else za_l) + sign_z * 0.0025
                    top_f.append(bm.verts.new(Vector((sx * ax, yf, zf)) - pivot))
                    top_a.append(bm.verts.new(Vector((sx * ax, ya, za)) - pivot))
                    bot_f.append(bm.verts.new(Vector((sx * ax, yf, zf - sign_z * thick)) - pivot))
                    bot_a.append(bm.verts.new(Vector((sx * ax, ya, za - sign_z * thick)) - pivot))
                for i in range(n_seg - 1):
                    # Outer skin face
                    bm.faces.new((top_f[i], top_f[i + 1], top_a[i + 1], top_a[i]))
                    # Inner face
                    bm.faces.new((bot_a[i], bot_a[i + 1], bot_f[i + 1], bot_f[i]))
                    # Leading & trailing rim
                    bm.faces.new((bot_f[i], bot_f[i + 1], top_f[i + 1], top_f[i]))
                    bm.faces.new((top_a[i], top_a[i + 1], bot_a[i + 1], bot_a[i]))
                # End caps
                bm.faces.new((top_f[0], top_a[0], bot_a[0], bot_f[0]))
                bm.faces.new((top_a[-1], top_f[-1], bot_f[-1], bot_a[-1]))

            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            me = bpy.data.meshes.new(node_name)
            bm.to_mesh(me)
            bm.free()
            obj = bpy.data.objects.new(node_name, me)
            col_ext.objects.link(obj)
            obj.location = pivot
            obj.data.materials.append(airframe_mat)
            set_tag_attribute(obj, 2)
            dr_objs.append(obj)
            print(
                f"[drag_rudder] {node_name}: pivot={[round(c, 4) for c in pivot]} "
                f"blender_axis={[round(c, 4) for c in axis]} godot_axis={godot_axis(axis)}"
            )

            # Shallow recessed dark spoiler well backing just inside the wing skin
            wbm = bmesh.new()
            for bx0, bx1 in ((6.55, 7.38), (7.43, 7.95)):
                pts_w = []
                for ax in (bx0, bx1):
                    yf = fwd_y(ax)
                    ya = yf - dr_chord(ax)
                    zf_u, zf_l = env.z(sx * ax, yf)
                    za_u, za_l = env.z(sx * ax, ya)
                    zf = (zf_u if is_upper else zf_l) - sign_z * 0.002
                    za = (za_u if is_upper else za_l) - sign_z * 0.002
                    pts_w.append((Vector((sx * ax, yf, zf)), Vector((sx * ax, ya, za))))
                v0 = wbm.verts.new(pts_w[0][0])
                v1 = wbm.verts.new(pts_w[1][0])
                v2 = wbm.verts.new(pts_w[1][1])
                v3 = wbm.verts.new(pts_w[0][1])
                wbm.faces.new((v0, v1, v2, v3) if is_upper else (v3, v2, v1, v0))
            wme = bpy.data.meshes.new(f"{node_name}Well")
            wbm.to_mesh(wme)
            wbm.free()
            wobj = bpy.data.objects.new(f"{node_name}Well", wme)
            col_ext.objects.link(wobj)
            set_tag_attribute(wobj, 3)
            well_objs.append(wobj)

    return dr_objs, well_objs


def build_exterior_canopy_frames(
    canopy_glass: bpy.types.Object,
    canopy_hood: bpy.types.Object,
    col_ext: bpy.types.Collection,
    frame_mat: bpy.types.Material,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Build authentic raked steel-tube Ho 229 V3 WindscreenFrame & CanopyHoodFrame."""
    ws_parts: list[bpy.types.Object] = []
    hd_parts: list[bpy.types.Object] = []

    def add_tube(lst: list[bpy.types.Object], name: str, pts, r: float) -> None:
        o = tube_from_points(name, pts, r, col_ext, frame_mat, resolution=4)
        lst.append(o)

    # WindscreenFrame: sharply raked armoured front windscreen frame, A-pillars, base sill, top header arch
    # Conforms directly to the vit4ce windscreen envelope (Object_2.297: y=2.734..3.234, z=0.879..1.146)
    add_tube(
        ws_parts,
        "WS_HeaderBow",
        [
            (-0.352, 2.810, 0.900),
            (-0.270, 2.775, 0.968),
            (-0.191, 2.770, 1.028),
            (-0.109, 2.742, 1.116),
            (0.000, 2.734, 1.150),
            (0.109, 2.742, 1.116),
            (0.191, 2.770, 1.028),
            (0.270, 2.775, 0.968),
            (0.352, 2.810, 0.900),
        ],
        0.012,
    )
    add_tube(
        ws_parts,
        "WS_BaseSill",
        [
            (-0.352, 2.810, 0.896),
            (-0.271, 3.090, 0.902),
            (-0.204, 3.193, 0.880),
            (-0.107, 3.234, 0.899),
            (0.000, 3.232, 0.911),
            (0.107, 3.234, 0.899),
            (0.204, 3.193, 0.880),
            (0.271, 3.090, 0.902),
            (0.352, 2.810, 0.896),
        ],
        0.011,
    )
    # Raked armoured centre-pane A-pillars (flat central Panzerglas mullions)
    for side in (-1.0, 1.0):
        add_tube(
            ws_parts,
            f"WS_APillar_{'R' if side > 0 else 'L'}",
            [
                (side * 0.116, 3.226, 0.900),
                (side * 0.114, 3.074, 0.996),
                (side * 0.112, 2.742, 1.118),
            ],
            0.009,
        )

    # CanopyHoodFrame: dorsal twin spine rails, intermediate hoop bow (y~1.95), rear hoop bow (y~1.74),
    # tail arch (y~1.24), and port/starboard sill rails
    add_tube(
        hd_parts,
        "Hood_DorsalSpine",
        [
            (0.000, 2.734, 1.152),
            (0.000, 2.597, 1.192),
            (0.000, 2.431, 1.188),
            (0.000, 1.945, 1.135),
            (0.000, 1.740, 1.080),
            (0.000, 1.235, 0.950),
        ],
        0.012,
    )
    add_tube(
        hd_parts,
        "Hood_MidBow",
        [
            (-0.390, 1.985, 0.862),
            (-0.305, 1.976, 0.962),
            (-0.218, 1.967, 1.032),
            (-0.121, 1.955, 1.098),
            (0.000, 1.945, 1.135),
            (0.121, 1.955, 1.098),
            (0.218, 1.967, 1.032),
            (0.305, 1.976, 0.962),
            (0.390, 1.985, 0.862),
        ],
        0.011,
    )
    add_tube(
        hd_parts,
        "Hood_AftBow",
        [
            (-0.415, 1.785, 0.806),
            (-0.320, 1.770, 0.905),
            (-0.224, 1.759, 0.986),
            (-0.126, 1.746, 1.053),
            (0.000, 1.740, 1.080),
            (0.126, 1.746, 1.053),
            (0.224, 1.759, 0.986),
            (0.320, 1.770, 0.905),
            (0.415, 1.785, 0.806),
        ],
        0.011,
    )
    add_tube(
        hd_parts,
        "Hood_RearArch",
        [
            (-0.381, 1.271, 0.742),
            (-0.246, 1.247, 0.857),
            (-0.132, 1.235, 0.925),
            (0.000, 1.230, 0.950),
            (0.132, 1.235, 0.925),
            (0.246, 1.247, 0.857),
            (0.381, 1.271, 0.742),
        ],
        0.010,
    )
    for side in (-1.0, 1.0):
        add_tube(
            hd_parts,
            f"Hood_SillRail_{'R' if side > 0 else 'L'}",
            [
                (side * 0.352, 2.810, 0.900),
                (side * 0.370, 2.636, 0.938),
                (side * 0.382, 2.464, 0.942),
                (side * 0.392, 1.985, 0.862),
                (side * 0.415, 1.785, 0.806),
                (side * 0.381, 1.271, 0.742),
            ],
            0.011,
        )

    ws_frame = join_objects(ws_parts, "WindscreenFrame", col_ext)
    hd_frame = join_objects(hd_parts, "CanopyHoodFrame", col_ext)
    for o in (ws_frame, hd_frame):
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap")
        set_smooth_shading(o)
        apply_material(o, frame_mat)
    return ws_frame, hd_frame


def build_single_sheet_canopy_dome(
    canopy_kept: list[bpy.types.Object],
    col_ext: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Sample a clean, non-overlapping single-sheet glass dome from the outer canopy shells.

    Eliminates double-hit overlaps between source glazing and frame rims so every ray from
    the pilot eye exits the canopy exactly once (`inside=True`) with zero double-alpha seams.
    """
    from mathutils.bvhtree import BVHTree

    verts, tris, off = [], [], 0
    for o in canopy_kept:
        o.data.calc_loop_triangles()
        mw = o.matrix_world
        verts.extend(mw @ v.co for v in o.data.vertices)
        tris.extend(
            (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
            for t in o.data.loop_triangles
        )
        off += len(o.data.vertices)
    bvh = BVHTree.FromPolygons(verts, tris, all_triangles=True)

    # Exact canopy longitudinal stations from rear fairing (1.235) through hood to nose windscreen foot (3.230)
    ys = [
        1.235, 1.38, 1.54, 1.72, 1.84, 1.96, 2.12, 2.28, 2.44, 2.58,
        2.735, 2.84, 2.95, 3.07, 3.16, 3.230,
    ]
    n_ang = 29  # odd so center index is strictly x=0

    def sample_ring(y: float) -> list[Vector]:
        # Base sill Z rises gently from rear (0.74) to mid-cockpit (0.88) to nose (0.86)
        if y <= 1.78:
            t = (y - 1.235) / (1.78 - 1.235)
            z0 = 0.740 + 0.068 * t
        elif y <= 2.60:
            t = (y - 1.78) / (2.60 - 1.78)
            z0 = 0.808 + 0.078 * t
        else:
            t = (y - 2.60) / (3.230 - 2.60)
            z0 = 0.886 - 0.020 * t
        origin = Vector((0.0, y, z0 - 0.06))
        raw: list[Vector] = []
        for i in range(n_ang):
            th = math.pi * i / (n_ang - 1)  # 0 = +X stbd sill, pi/2 = top crown, pi = -X port sill
            d = Vector((math.cos(th), 0.0, math.sin(th))).normalized()
            # Cast from OUTSIDE inward toward origin so we always hit the outermost non-overlapping shell!
            p_out = origin + d * 1.20
            hit, _, _, _ = bvh.ray_cast(p_out, -d, 1.25)
            if hit is not None:
                raw.append(Vector((hit.x, y, hit.z)))
            else:
                loc, _, _, _ = bvh.find_nearest(origin + d * 0.35)
                raw.append(Vector((loc.x, y, loc.z)) if loc is not None else origin + d * 0.30)
        # Enforce exact left-right symmetry and smooth tiny source facet jitter
        half = n_ang // 2
        sym = [Vector((0.0, 0.0, 0.0))] * n_ang
        for i in range(half):
            a, b = raw[i], raw[n_ang - 1 - i]
            ax = 0.5 * (abs(a.x) + abs(b.x))
            az = 0.5 * (a.z + b.z)
            sym[i] = Vector((ax, y, az))
            sym[n_ang - 1 - i] = Vector((-ax, y, az))
        sym[half] = Vector((0.0, y, raw[half].z))
        # Clamp sill edges cleanly down into fuselage top so there is never an under-sill slit
        sym[0].z = min(sym[0].z, z0)
        sym[-1].z = min(sym[-1].z, z0)
        return sym

    rings = [sample_ring(y) for y in ys]
    # Split cleanly at index of y=2.735 (shared seam ring -> watertight join between Canopy & CanopyHoodGlass!)
    split_idx = ys.index(2.735)

    def make_dome_part(name: str, part_rings: list[list[Vector]], cap_fwd: bool = False, cap_aft: bool = False) -> bpy.types.Object:
        bm = bmesh.new()
        grid = [[bm.verts.new(p) for p in r] for r in part_rings]
        for i in range(len(grid) - 1):
            for j in range(n_ang - 1):
                bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
        if cap_fwd:
            # Close tiny nose tip at y=3.230 onto centerline so windscreen glass is watertight
            r_end = grid[-1]
            c_pt = Vector((0.0, r_end[n_ang // 2].co.y, min(v.co.z for v in r_end)))
            vc = bm.verts.new(c_pt)
            for j in range(n_ang - 1):
                bm.faces.new((r_end[j], vc, r_end[j + 1]))
        if cap_aft:
            r_aft = grid[0]
            c_pt = Vector((0.0, r_aft[n_ang // 2].co.y, min(v.co.z for v in r_aft)))
            vc = bm.verts.new(c_pt)
            for j in range(n_ang - 1):
                bm.faces.new((r_aft[j + 1], vc, r_aft[j]))
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        col_ext.objects.link(obj)
        ensure_outward_canopy_normals(obj, Vector((0.0, 2.35, 0.55)))
        set_smooth_shading(obj)
        if not obj.data.uv_layers:
            obj.data.uv_layers.new(name="UVMap")
        return obj

    canopy_hood = make_dome_part("CanopyHoodGlass", rings[: split_idx + 1], cap_aft=True)
    canopy_glass = make_dome_part("Canopy", rings[split_idx:], cap_fwd=True)
    for o in canopy_kept:
        bpy.data.objects.remove(o, do_unlink=True)
    return canopy_glass, canopy_hood


def ensure_box_uv(obj: bpy.types.Object) -> None:
    """Assign a clean box-projected UVMap so every mesh satisfies validate_aircraft.py."""
    if obj is None or obj.type != "MESH" or len(obj.data.polygons) == 0:
        return
    mesh = obj.data
    while len(mesh.uv_layers) > 1:
        mesh.uv_layers.remove(mesh.uv_layers[-1])
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")
    else:
        mesh.uv_layers[0].name = "UVMap"
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x, co.y)
            elif ax >= ay:
                loop[uv_layer].uv = (co.y, co.z)
            else:
                loop[uv_layer].uv = (co.x, co.z)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def set_tag_preserve_special(obj: bpy.types.Object, default_tag: int, preserve: tuple[int, ...] = (3, 4, 5, 6)) -> None:
    """Set part_tag to *default_tag* on vertices not already tagged with a special interior/door tag."""
    mesh = obj.data
    n = len(mesh.vertices)
    if n == 0:
        return
    attr = mesh.attributes.get("part_tag")
    if attr is None:
        set_tag_attribute(obj, default_tag)
        return
    vals = np.empty(n, dtype=np.float32)
    attr.data.foreach_get("value", vals)
    tags = np.rint(vals).astype(np.int32)
    keep = np.isin(tags, preserve)
    out = np.where(keep, tags.astype(np.float32), float(default_tag))
    attr.data.foreach_set("value", out)


def ensure_closed_outward(obj: bpy.types.Object, weld_dist: float = 1e-4) -> None:
    """Weld seam loop, recalc normals, and enforce positive signed volume on a closed shell."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=weld_dist)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if bm.calc_volume(signed=True) < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def build_jumo004_engines_and_cannons(
    col_ext: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, list[bpy.types.Object]]:
    """Build sealed twin Jumo 004B intakes, Riedel starter bullets, axial compressors (`PropellerL/R`),
    sealed exhaust bores + Zwiebel bullet cones, and twin wing-root 30 mm MK 103 barrels.
    """
    hw_parts: list[bpy.types.Object] = []
    prop_nodes: list[bpy.types.Object] = []

    for side, sx in (("L", -1.0), ("R", 1.0)):
        # --- 1. Intake duct throat seal, Riedel starter bullet & 24-blade compressor rotor ---
        in_x = sx * 0.636
        in_z = 0.455
        comp_y = 2.46

        # Sealed opaque dark intake throat backing disc (100% eliminates front-to-back see-through!)
        hw_parts.append(cylinder(
            f"IntakeThroatSeal{side}", (in_x, 2.24, in_z), 0.258, 0.08,
            col_ext, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=28,
        ))

        # Closed double-walled dark gunmetal intake inner sleeve (watertight ring, signed_vol > 0!)
        sleeve_prof = [
            (2.86, 0.242), (2.87, 0.222), (2.82, 0.214),
            (2.42, 0.212), (2.22, 0.214), (2.22, 0.242), (2.86, 0.242),
        ]
        s_rings = [
            [(in_x + r * math.cos(math.tau * k / 28), yy, in_z + r * math.sin(math.tau * k / 28)) for k in range(28)]
            for yy, r in sleeve_prof
        ]
        sleeve = loft(f"IntakeSleeve{side}", s_rings, col_ext, mats["gun_metal"], cap_start=False, cap_end=False)
        ensure_closed_outward(sleeve)
        hw_parts.append(sleeve)

        # Parabolic Jumo 004B Riedel 2-stroke starter bullet + pull-cord bore + 4 radial struts
        bul_prof = [
            (2.85, 0.022), (2.81, 0.046), (2.74, 0.072), (2.64, 0.090), (2.52, 0.098), (2.34, 0.100),
        ]
        b_rings = [
            [(in_x + r * math.cos(math.tau * k / 20), yy, in_z + r * math.sin(math.tau * k / 20)) for k in range(20)]
            for yy, r in bul_prof
        ]
        bul = loft(f"RiedelBullet{side}", b_rings, col_ext, mats["gun_metal"], cap_start=True, cap_end=True)
        ensure_closed_outward(bul)
        hw_parts.append(bul)
        hw_parts.append(cylinder(
            f"RiedelStarterPort{side}", (in_x, 2.855, in_z), 0.018, 0.018,
            col_ext, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=14,
        ))
        for k in range(4):
            ang = math.radians(45.0 + 90.0 * k)
            ca, sa = math.cos(ang), math.sin(ang)
            hw_parts.append(cylinder_between(
                f"IntakeStrut{side}_{k}",
                (in_x + 0.088 * ca, 2.58, in_z + 0.088 * sa),
                (in_x + 0.216 * ca, 2.58, in_z + 0.216 * sa),
                0.010, col_ext, mats["gun_metal"], vertices=8,
            ))

        # Non-empty PropellerL/R containing 24-blade axial compressor rotor + hub disc
        comp_ctr = Vector((in_x, comp_y, in_z))
        prop_emp = empty_node(f"Propeller{side}", comp_ctr, col_ext)
        comp_parts: list[bpy.types.Object] = [
            cylinder(f"CompHub{side}", comp_ctr, 0.102, 0.036, col_ext, mats["gun_metal"], axis=(0.0, 1.0, 0.0), vertices=24),
        ]
        n_blades = 24
        r_in, r_out = 0.095, 0.210
        for k in range(n_blades):
            ang = math.tau * k / n_blades
            ca, sa = math.cos(ang), math.sin(ang)
            tx, tz = -sa, ca
            # Closed manifold 3D pitched compressor blade (8 verts, 6 outward quads)
            thick = 0.0028
            # Blade normal perpendicular to chord (tangential + axial pitch)
            bn_t, bn_y = 0.80, 0.60
            base_quad = [
                (in_x + r_in * ca - 0.005 * tx, comp_y + 0.012, in_z + r_in * sa - 0.005 * tz),
                (in_x + r_in * ca + 0.005 * tx, comp_y - 0.012, in_z + r_in * sa + 0.005 * tz),
                (in_x + r_out * ca + 0.008 * tx, comp_y - 0.010, in_z + r_out * sa + 0.008 * tz),
                (in_x + r_out * ca - 0.008 * tx, comp_y + 0.010, in_z + r_out * sa - 0.008 * tz),
            ]
            front_v = [(p[0] + thick * bn_t * tx, p[1] + thick * bn_y, p[2] + thick * bn_t * tz) for p in base_quad]
            back_v = [(p[0] - thick * bn_t * tx, p[1] - thick * bn_y, p[2] - thick * bn_t * tz) for p in base_quad]
            b_obj = mesh_object(
                f"CompBlade{side}_{k}",
                front_v + back_v,
                [
                    (0, 1, 2, 3), (7, 6, 5, 4),
                    (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0),
                ],
                col_ext, mats["metal_hub"], smooth=False,
            )
            ensure_closed_outward(b_obj, weld_dist=0.0)
            comp_parts.append(b_obj)
        comp_mesh = join_objects(comp_parts, f"Compressor{side}", col_ext)
        ensure_box_uv(comp_mesh)
        repivot_and_parent(comp_mesh, comp_ctr, prop_emp)
        prop_nodes.append(prop_emp)

        # --- 2. Sealed Jumo 004B Exhaust Tailpipe, Outer Nozzle Shroud & Zwiebel Thrust Cone ---
        ex_x = sx * 0.692
        ex_z = -0.020
        # Sealed dark forward bulkhead inside exhaust duct (eliminates all rear see-through!)
        hw_parts.append(cylinder(
            f"ExhaustSeal{side}", (ex_x, -0.45, ex_z), 0.228, 0.08,
            col_ext, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=24,
        ))
        # Closed double-walled hot_steel nozzle shroud (watertight ring, signed_vol > 0!)
        shroud_prof = [
            (-0.46, 0.236), (-0.70, 0.232), (-0.86, 0.214), (-0.90, 0.202),
            (-0.88, 0.190), (-0.70, 0.196), (-0.46, 0.200), (-0.46, 0.236),
        ]
        sh_rings = [
            [(ex_x + r * math.cos(math.tau * k / 28), yy, ex_z + r * math.sin(math.tau * k / 28)) for k in range(28)]
            for yy, r in shroud_prof
        ]
        shroud = loft(f"ExhaustShroud{side}", sh_rings, col_ext, mats["hot_steel"], cap_start=False, cap_end=False)
        ensure_closed_outward(shroud)
        hw_parts.append(shroud)

        # Jumo 004B Zwiebel (onion) exhaust bullet cone + 3 radial struts
        zw_prof = [
            (-0.47, 0.125), (-0.60, 0.122), (-0.74, 0.104), (-0.84, 0.068), (-0.91, 0.024), (-0.94, 0.005),
        ]
        z_rings = [
            [(ex_x + r * math.cos(math.tau * k / 20), yy, ex_z + r * math.sin(math.tau * k / 20)) for k in range(20)]
            for yy, r in zw_prof
        ]
        zw = loft(f"ExhaustCone{side}", z_rings, col_ext, mats["hot_steel"], cap_start=True, cap_end=True)
        ensure_closed_outward(zw)
        hw_parts.append(zw)
        for k in range(3):
            ang = math.radians(30.0 + 120.0 * k)
            ca, sa = math.cos(ang), math.sin(ang)
            hw_parts.append(cylinder_between(
                f"ExhaustStrut{side}_{k}",
                (ex_x + 0.100 * ca, -0.66, ex_z + 0.100 * sa),
                (ex_x + 0.200 * ca, -0.66, ex_z + 0.200 * sa),
                0.011, col_ext, mats["hot_steel"], vertices=8,
            ))

        # --- 3. Wing-root 30 mm MK 103 cannon barrel (matches aircraft.json [2.98, ±1.28, -0.40]) ---
        gx = sx * 1.280
        gz = 0.400
        hw_parts.append(cylinder_between(
            f"MK103Barrel{side}", (gx, 2.52, gz), (gx, 2.98, gz),
            0.026, col_ext, mats["hot_steel"], vertices=14,
        ))
        hw_parts.append(cylinder_between(
            f"MK103Collar{side}", (gx, 2.84, gz), (gx, 2.95, gz),
            0.036, col_ext, mats["gun_metal"], vertices=14,
        ))
        hw_parts.append(cylinder(
            f"MK103Bore{side}", (gx, 2.978, gz), 0.018, 0.014,
            col_ext, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=12,
        ))

    # Put hot_steel first so LOD1/LOD2 single-material fallback stays weathered dark steel
    for p in hw_parts:
        ensure_box_uv(p)
    hot_first = [p for p in hw_parts if p.data.materials and p.data.materials[0] == mats["hot_steel"]]
    rest = [p for p in hw_parts if p not in hot_first]
    hw_mesh = join_objects(hot_first + rest, "ExteriorHardware", col_ext)
    ensure_box_uv(hw_mesh)
    return hw_mesh, prop_nodes


def build_treaded_wheel_mesh(
    name: str,
    center: Vector,
    r_outer: float,
    width: float,
    side_sign: float,
    col_ext: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    is_nose: bool = False,
) -> bpy.types.Object:
    """Build a clean, watertight outward-normal contoured tyre + metallic wheel rim & hubcap."""
    half_w = 0.5 * width
    r_rim = r_outer * 0.50
    tread_g = 0.0055 if not is_nose else 0.0065
    prof = [
        (-half_w * 0.72, r_rim),
        (-half_w * 0.88, r_rim + 0.014),
        (-half_w * 0.99, r_rim + 0.052),
        (-half_w * 0.95, r_outer - 0.036),
        (-half_w * 0.76, r_outer - 0.010),
        (-half_w * 0.48, r_outer - tread_g),
        (-half_w * 0.22, r_outer),
        (0.0, r_outer - tread_g),
        (half_w * 0.22, r_outer),
        (half_w * 0.48, r_outer - tread_g),
        (half_w * 0.76, r_outer - 0.010),
        (half_w * 0.95, r_outer - 0.036),
        (half_w * 0.99, r_rim + 0.052),
        (half_w * 0.88, r_rim + 0.014),
        (half_w * 0.72, r_rim),
        (-half_w * 0.72, r_rim),
    ]
    n_rad = 32
    n_p = len(prof)
    verts = []
    for i in range(n_rad):
        ang = math.tau * i / n_rad
        ca, sa = math.cos(ang), math.sin(ang)
        for xo, r in prof:
            verts.append((center.x + xo, center.y + r * ca, center.z + r * sa))
    faces = []
    for i in range(n_rad):
        ni = (i + 1) % n_rad
        for j in range(n_p - 1):
            faces.append((i * n_p + j, i * n_p + j + 1, ni * n_p + j + 1, ni * n_p + j))
    tyre = mesh_object(f"{name}_Tyre", verts, faces, col_ext, mats["tyre"], smooth=True)
    ensure_closed_outward(tyre)

    parts = [
        tyre,
        cylinder(f"{name}_Rim", center, r_rim + 0.006, half_w * 1.46, col_ext, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24),
    ]
    for sx in (-1.0, 1.0):
        hx = center.x + sx * (half_w * 0.70)
        parts.append(cylinder(
            f"{name}_Recess_{sx:+.0f}", (hx - sx * 0.008, center.y, center.z),
            r_rim * 0.78, 0.018, col_ext, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=18,
        ))
        parts.append(cylinder(
            f"{name}_HubCap_{sx:+.0f}", (hx + sx * 0.008, center.y, center.z),
            r_rim * 0.28, 0.036, col_ext, mats["metal_strut"], axis=(1.0, 0.0, 0.0), vertices=14,
        ))
    for p in parts:
        ensure_box_uv(p)
    out = join_objects(parts, name, col_ext)
    ensure_box_uv(out)
    return out


def _ho229_belly_z(env: Envelope, x: float, y: float, z_fb: float = -0.30) -> float:
    hit = env.z(x, y)
    if hit is not None:
        return hit[1]
    return z_fb


def _build_coons_belly_cover(
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    env: Envelope,
    col_ext: bpy.types.Collection,
    mat: bpy.types.Material,
    n_x: int = 9,
    n_y: int = 9,
    z_pad_out: float = 0.004,
    thick: float = 0.014,
    seam_col: int | None = None,
    sample_pad_x: float = 0.03,
    sample_pad_y: float = 0.03,
) -> bpy.types.Object:
    """Build a watertight Coons-patch bay cover smoothly interpolated from the 4 intact
    exterior belly edges surrounding an open wheel well (zero jagged steps or Z-fighting)."""
    xs = [x0 + (x1 - x0) * i / (n_x - 1) for i in range(n_x)]
    ys = [y0 + (y1 - y0) * j / (n_y - 1) for j in range(n_y)]
    sx0 = x0 - sample_pad_x if x0 < x1 else x0 + sample_pad_x
    sx1 = x1 + sample_pad_x if x0 < x1 else x1 - sample_pad_x
    sy0 = y0 - sample_pad_y
    sy1 = y1 + sample_pad_y

    # Sample the 4 intact perimeter boundary curves on env and lightly smooth any donor triangulation jitter
    def _smooth_1d(vals: list[float], passes: int = 2) -> list[float]:
        arr = list(vals)
        for _ in range(passes):
            nxt = [arr[0]]
            for k in range(1, len(arr) - 1):
                nxt.append(0.25 * arr[k - 1] + 0.50 * arr[k] + 0.25 * arr[k + 1])
            nxt.append(arr[-1])
            arr = nxt
        return arr

    z_y0 = _smooth_1d([_ho229_belly_z(env, px, sy0) for px in xs])
    z_y1 = _smooth_1d([_ho229_belly_z(env, px, sy1) for px in xs])
    z_x0 = _smooth_1d([_ho229_belly_z(env, sx0, py) for py in ys])
    z_x1 = _smooth_1d([_ho229_belly_z(env, sx1, py) for py in ys])

    # Match corners consistently
    c00 = 0.5 * (z_y0[0] + z_x0[0])
    c10 = 0.5 * (z_y0[-1] + z_x1[0])
    c01 = 0.5 * (z_y1[0] + z_x0[-1])
    c11 = 0.5 * (z_y1[-1] + z_x1[-1])

    outer_v: list[tuple[float, float, float]] = []
    inner_v: list[tuple[float, float, float]] = []
    for j, py in enumerate(ys):
        v = j / (n_y - 1)
        for i, px in enumerate(xs):
            u = i / (n_x - 1)
            z_lin = (
                (1.0 - v) * z_y0[i] + v * z_y1[i]
                + (1.0 - u) * z_x0[j] + u * z_x1[j]
                - ((1.0 - u) * (1.0 - v) * c00 + u * (1.0 - v) * c10 + (1.0 - u) * v * c01 + u * v * c11)
            )
            groove = 0.0025 if (seam_col is not None and i == seam_col) else 0.0
            outer_v.append((px, py, z_lin - z_pad_out + groove))
            inner_v.append((px, py, z_lin + thick))

    off = n_x * n_y
    verts = outer_v + inner_v
    faces: list[tuple[int, int, int, int]] = []
    for j in range(n_y - 1):
        for i in range(n_x - 1):
            a = j * n_x + i
            b = a + 1
            d = (j + 1) * n_x + i
            e = d + 1
            faces.append((a, d, e, b))
            faces.append((off + a, off + b, off + e, off + d))
    for i in range(n_x - 1):
        faces.append((i, i + 1, off + i + 1, off + i))
        r0 = (n_y - 1) * n_x
        faces.append((r0 + i + 1, r0 + i, off + r0 + i, off + r0 + i + 1))
    for j in range(n_y - 1):
        a = j * n_x
        b = (j + 1) * n_x
        faces.append((b, a, off + a, off + b))
        a2 = j * n_x + (n_x - 1)
        b2 = (j + 1) * n_x + (n_x - 1)
        faces.append((a2, b2, off + b2, off + a2))
    obj = mesh_object(name, verts, faces, col_ext, mat, smooth=True)
    ensure_closed_outward(obj, weld_dist=1e-4)
    es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(35.0)
    es.use_edge_sharp = False
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=es.name)
    set_tag_attribute(obj, 0)
    return obj


def build_stowed_gear_covers(
    env: Envelope,
    col_ext: bpy.types.Collection,
    mat: bpy.types.Material,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Build flush closed underside covers sealing the Ho 229 main and nose wheel bays in flight."""
    cov_l = _build_coons_belly_cover(
        "GearStowedCoverL", -1.62, -0.18, -1.22, -0.55,
        env, col_ext, mat, n_x=9, n_y=7, z_pad_out=0.004, thick=0.014,
        sample_pad_x=0.04, sample_pad_y=0.04,
    )
    cov_r = _build_coons_belly_cover(
        "GearStowedCoverR", 0.18, 1.62, -1.22, -0.55,
        env, col_ext, mat, n_x=9, n_y=7, z_pad_out=0.004, thick=0.014,
        sample_pad_x=0.04, sample_pad_y=0.04,
    )
    cov_t = _build_coons_belly_cover(
        "GearStowedCoverTail", -0.41, 0.41, 0.55, 2.87,
        env, col_ext, mat, n_x=9, n_y=11, z_pad_out=0.004, thick=0.014,
        seam_col=4, sample_pad_x=0.04, sample_pad_y=0.05,
    )
    return cov_l, cov_r, cov_t


def build_parametric_gear_doors(
    col_ext: bpy.types.Collection,
    mat: bpy.types.Material,
) -> tuple[bpy.types.Object, bpy.types.Object, list[bpy.types.Object]]:
    """Build cleanly contoured main-leg outer doors and hinged nose-bay side doors (baked in airframe atlas)."""
    main_doors: list[bpy.types.Object] = []
    for side, sx in (("L", -1.0), ("R", 1.0)):
        # Sculpted main gear outer door mounted outboard of leg (|x|=1.785, well clear of tyre outer face 1.735!)
        rings = []
        for yy, dz_top, dz_bot, x_bulge in (
            (-0.98, -0.44, -0.96, 0.0),
            (-0.84, -0.42, -1.04, 0.018),
            (-0.66, -0.42, -1.04, 0.018),
            (-0.52, -0.44, -0.94, 0.0),
        ):
            xo = sx * (1.785 + x_bulge)
            xi = sx * (1.768 + x_bulge)
            ring = [(xo, yy, dz_top), (xo, yy, dz_bot), (xi, yy, dz_bot), (xi, yy, dz_top)]
            rings.append(ring if sx > 0 else list(reversed(ring)))
        door = loft(f"GearMainDoor{side}", rings, col_ext, mat, cap_start=True, cap_end=True, split_angle_deg=35.0)
        set_tag_attribute(door, 6)
        main_doors.append(door)

    # Twin hinged nose-wheel bay side doors cleanly attached along the nose-bay rim (|x|=0.37, y=1.18..2.84)
    nose_doors: list[bpy.types.Object] = []
    for side, sx in (("L", -1.0), ("R", 1.0)):
        rings = []
        for yy, z_hinge, z_bot in (
            (1.18, -0.34, -0.64),
            (1.75, -0.26, -0.58),
            (2.35, -0.14, -0.48),
            (2.84, -0.02, -0.36),
        ):
            xo = sx * 0.378
            xi = sx * 0.360
            # Slight outward hang (10 deg) from bay hinge rim
            xbo = sx * 0.415
            xbi = sx * 0.397
            ring = [(xo, yy, z_hinge), (xbo, yy, z_bot), (xbi, yy, z_bot), (xi, yy, z_hinge)]
            rings.append(ring if sx > 0 else list(reversed(ring)))
        nd = loft(f"GearNoseDoor{side}", rings, col_ext, mat, cap_start=True, cap_end=True, split_angle_deg=35.0)
        set_tag_attribute(nd, 6)
        nose_doors.append(nd)

    return main_doors[0], main_doors[1], nose_doors


def build_parametric_gear_struts(
    col_ext: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Build clean parametric tricycle landing gear struts with zero tyre clipping."""
    main_struts: list[bpy.types.Object] = []
    for side, sx in (("L", -1.0), ("R", 1.0)):
        # Main wheel contact: x = ±1.630, y = -0.750, z_bot = -1.590, R = 0.377 -> axle z = -1.213
        # Tyre half-width = 0.105 (spans x in ±[1.525, 1.735]); leg sits INBOARD at x = ±1.455 (7 cm clear!)
        wh = Vector((sx * 1.630, -0.750, -1.213))
        p_top = Vector((sx * 1.440, -0.750, -0.360))
        p_bot = Vector((sx * 1.455, -0.750, -1.213))
        parts = [
            cylinder_between(f"MainUpperStrut{side}", p_top, p_top.lerp(p_bot, 0.64), 0.044, col_ext, mats["metal_strut"], vertices=16),
            cylinder_between(f"MainOleoGland{side}", p_top.lerp(p_bot, 0.60), p_top.lerp(p_bot, 0.67), 0.050, col_ext, mats["dark"], vertices=16),
            cylinder_between(f"MainChromeOleo{side}", p_top.lerp(p_bot, 0.56), p_bot, 0.033, col_ext, mats["chrome"], vertices=16),
            # Stub axle cleanly entering wheel hub from inboard side
            cylinder_between(f"MainAxleStub{side}", p_bot, wh, 0.032, col_ext, mats["metal_strut"], vertices=12),
            # Diagonal inboard retract stay & forward drag brace anchoring into main bay
            cylinder_between(f"MainSideStay{side}", (sx * 0.72, -0.75, -0.40), p_top.lerp(p_bot, 0.50), 0.022, col_ext, mats["metal_strut"], vertices=10),
            cylinder_between(f"MainDragBrace{side}", (sx * 1.38, -0.44, -0.36), p_top.lerp(p_bot, 0.38), 0.019, col_ext, mats["metal_strut"], vertices=10),
            # Aft torque scissor links
            cylinder_between(f"MainScissorHi{side}", p_top.lerp(p_bot, 0.56) + Vector((0, -0.045, 0)), p_top.lerp(p_bot, 0.76) + Vector((0, -0.135, 0)), 0.011, col_ext, mats["metal_strut"], vertices=8),
            cylinder_between(f"MainScissorLo{side}", p_top.lerp(p_bot, 0.76) + Vector((0, -0.135, 0)), p_top.lerp(p_bot, 0.95) + Vector((0, -0.042, 0)), 0.011, col_ext, mats["metal_strut"], vertices=8),
            # Door tie-rod bridging upper leg to outboard gear door (strictly ABOVE tyre top z = -0.836!)
            cylinder_between(f"MainDoorLink{side}", p_top.lerp(p_bot, 0.36), Vector((sx * 1.77, -0.75, -0.66)), 0.012, col_ext, mats["metal_strut"], vertices=8),
        ]
        for p in parts:
            ensure_box_uv(p)
        st = join_objects(parts, f"StrutMesh{side}", col_ext)
        ensure_box_uv(st)
        main_struts.append(st)

    # Nose gear (GearTail): He 177 oversized nose wheel at (0.0, 2.540, -1.112), R = 0.488 (z_bot = -1.600)
    # Tyre half-width = 0.175 (spans x in [-0.175, +0.175]); wide cast twin-arm fork at |x| = 0.228 (5.3 cm clear!)
    nw = Vector((0.0, 2.540, -1.112))
    p_ntop = Vector((0.0, 2.660, -0.060))
    p_nyoke = Vector((0.0, 2.540, -0.555))  # 6.9 cm strictly ABOVE tyre crown (z = -0.624)!
    n_parts = [
        cylinder_between("NoseUpperStrut", p_ntop, p_ntop.lerp(p_nyoke, 0.62), 0.048, col_ext, mats["metal_strut"], vertices=16),
        cylinder_between("NoseOleoGland", p_ntop.lerp(p_nyoke, 0.58), p_ntop.lerp(p_nyoke, 0.66), 0.055, col_ext, mats["dark"], vertices=16),
        cylinder_between("NoseChromeOleo", p_ntop.lerp(p_nyoke, 0.54), p_nyoke, 0.036, col_ext, mats["chrome"], vertices=16),
        # Aft retraction drag strut up into sealed nose bay
        cylinder_between("NoseDragBrace", (0.0, 1.88, -0.14), p_ntop.lerp(p_nyoke, 0.48), 0.025, col_ext, mats["metal_strut"], vertices=10),
        # Wide fork crown bridge + twin fork arms straddling COMPLETELY OUTSIDE the nose tyre!
        cylinder_between("NoseForkBridge", (-0.232, p_nyoke.y, p_nyoke.z), (0.232, p_nyoke.y, p_nyoke.z), 0.032, col_ext, mats["metal_strut"], vertices=12),
        cylinder_between("NoseForkArmL", (-0.228, p_nyoke.y, p_nyoke.z), (-0.228, nw.y, nw.z), 0.026, col_ext, mats["metal_strut"], vertices=12),
        cylinder_between("NoseForkArmR", (0.228, p_nyoke.y, p_nyoke.z), (0.228, nw.y, nw.z), 0.026, col_ext, mats["metal_strut"], vertices=12),
        # Through-axle spanning between the twin fork tips
        cylinder_between("NoseAxleBar", (-0.240, nw.y, nw.z), (0.240, nw.y, nw.z), 0.026, col_ext, mats["metal_strut"], vertices=12),
        # Aft steering torque scissors
        cylinder_between("NoseScissorHi", p_ntop.lerp(p_nyoke, 0.48) + Vector((0, -0.05, 0)), p_ntop.lerp(p_nyoke, 0.72) + Vector((0, -0.15, 0)), 0.011, col_ext, mats["metal_strut"], vertices=8),
        cylinder_between("NoseScissorLo", p_ntop.lerp(p_nyoke, 0.72) + Vector((0, -0.15, 0)), p_nyoke + Vector((0, -0.04, 0.02)), 0.011, col_ext, mats["metal_strut"], vertices=8),
    ]
    for p in n_parts:
        ensure_box_uv(p)
    nose_strut = join_objects(n_parts, "StrutMeshTail", col_ext)
    ensure_box_uv(nose_strut)
    return main_struts[0], main_struts[1], nose_strut


def build_exterior_pilot_cockpit(
    col_ext: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Object:
    """Build lightweight exterior cockpit tub, ejection seat, Revi 16B & seated Luftwaffe pilot
    in `CanopyFrameLegacy` (automatically hidden by AircraftVisual in hero cockpit view).
    """
    mat_tub = mats["cockpit_dark"]
    mat_jacket = make_material("pilot_jacket_lw", (0.085, 0.095, 0.115), metallic=0.05, roughness=0.78)
    mat_helmet = make_material("pilot_helmet_lw", (0.110, 0.075, 0.048), metallic=0.08, roughness=0.62)
    mat_skin = make_material("pilot_skin", (0.58, 0.41, 0.31), metallic=0.0, roughness=0.65)
    mat_mask = make_material("pilot_mask", (0.045, 0.050, 0.055), metallic=0.10, roughness=0.72)
    mat_leather = make_material("headrest_leather", (0.14, 0.08, 0.045), metallic=0.05, roughness=0.58)

    parts: list[bpy.types.Object] = [
        # RLM 66 cockpit tub floor, side consoles & rear bulkhead (strictly inside canopy sill)
        box("ExtTubFloor", (0.0, 2.24, 0.48), (0.64, 1.56, 0.04), col_ext, mat_tub),
        box("ExtTubWallL", (-0.33, 2.24, 0.66), (0.03, 1.54, 0.36), col_ext, mat_tub),
        box("ExtTubWallR", (0.33, 2.24, 0.66), (0.03, 1.54, 0.36), col_ext, mat_tub),
        box("ExtTubRearBulkhead", (0.0, 1.48, 0.68), (0.64, 0.04, 0.40), col_ext, mat_tub),
        # Instrument panel, glare shield coaming & Revi 16B reflector gunsight
        box("ExtInstPanel", (0.0, 2.84, 0.72), (0.58, 0.06, 0.28), col_ext, mat_tub),
        box("ExtGlareShield", (0.0, 2.90, 0.855), (0.54, 0.24, 0.03), col_ext, mat_tub),
        box("ExtReviBody", (0.0, 2.86, 0.905), (0.065, 0.11, 0.055), col_ext, mat_mask),
        # Ho 229 ejection seat pan, armoured backrest, padded leather headrest & stick
        box("ExtSeatPan", (0.0, 2.28, 0.53), (0.42, 0.38, 0.05), col_ext, mat_tub),
        box("ExtSeatBack", (0.0, 2.04, 0.75), (0.40, 0.045, 0.44), col_ext, mat_tub, rotation=(math.radians(15.0), 0.0, 0.0)),
        box("ExtHeadrest", (0.0, 2.00, 0.93), (0.20, 0.07, 0.14), col_ext, mat_leather),
        cylinder_between("ExtControlStick", (0.0, 2.52, 0.50), (0.0, 2.48, 0.76), 0.015, col_ext, mat_mask, vertices=8),
        # Seated Luftwaffe pilot (torso, shoulders, arms, flying helmet, goggles, oxygen mask)
        # Crown sits at z = 1.035 m (11.5 cm safely below canopy crown z = 1.15 m!)
        box("ExtPilotTorso", (0.0, 2.20, 0.72), (0.34, 0.20, 0.32), col_ext, mat_jacket, rotation=(math.radians(14.0), 0.0, 0.0)),
        cylinder("ExtPilotShoulders", (0.0, 2.22, 0.84), 0.085, 0.38, col_ext, mat_jacket, axis=(1.0, 0.0, 0.0), vertices=12),
        cylinder_between("ExtPilotArmL", (-0.18, 2.22, 0.81), (-0.16, 2.46, 0.72), 0.048, col_ext, mat_jacket, vertices=10),
        cylinder_between("ExtPilotArmR", (0.18, 2.22, 0.81), (0.04, 2.48, 0.73), 0.048, col_ext, mat_jacket, vertices=10),
        cylinder("ExtPilotNeck", (0.0, 2.26, 0.88), 0.048, 0.08, col_ext, mat_skin, axis=(0.0, 0.0, 1.0), vertices=12),
        cylinder("ExtPilotHead", (0.0, 2.28, 0.955), 0.088, 0.145, col_ext, mat_helmet, axis=(0.0, 0.0, 1.0), vertices=16),
        box("ExtPilotHelmetTop", (0.0, 2.28, 1.015), (0.14, 0.15, 0.045), col_ext, mat_helmet),
        box("ExtPilotGoggles", (0.0, 2.355, 0.975), (0.135, 0.032, 0.042), col_ext, mat_mask),
        box("ExtPilotMask", (0.0, 2.360, 0.920), (0.075, 0.055, 0.065), col_ext, mat_mask),
    ]
    for p in parts:
        ensure_box_uv(p)
    legacy = join_objects(parts, "CanopyFrameLegacy", col_ext)
    ensure_box_uv(legacy)
    return legacy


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

    # Separate donor GLB into individual topological shells
    for o in list(bpy.data.objects):
        if o.type == "MESH":
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.mesh.separate(type="LOOSE")

    # horten_ho_229.glb is a double-walled Solidify export:
    # - Object_2.000..285: broken donor gear/forks/doors/floating flaps -> DISCARD (rebuilt parametrically!)
    # - Object_2.286..318 & 352..421 & 492..497 & 503..507: inward-facing backface twins -> DISCARD!
    # - Object_2.319..351: clean outward-facing exterior airframe skin (wings, belly, nose, nacelles, troughs)
    # - Object_2.422..491: clean inward-into-cavity wheel-well liners, nose cheeks, intake & exhaust ducts
    # - Object_2.498..511: clean outward-facing outer elevon skins (resampled & cut cleanly by hinged_surface.py)
    canopy_ids = {330, 332, 334, 348}
    drop_ids = (
        canopy_ids
        | {331, 346, 335, 337, 349, 351}  # donor elevon internal cove walls & tiny intake specks
        | {422, 431, 435, 446, 448, 449, 450, 454, 455, 460, 461, 468, 481, 483, 486, 487, 491}  # canopy frames/specks/ribs
    )
    well_ids = {336, 350, 424, 433, 434, 436, 453, 456, 458, 459, 470, 471, 488, 489, 490}
    duct_ids = {
        333, 347, 426, 427, 428, 429, 430, 438, 439, 440, 441, 442, 443, 444, 445, 447,
        451, 452, 463, 464, 465, 466, 467, 473, 474, 475, 476, 477, 478, 479, 480, 482, 484, 485,
    }
    wing_ids = {320, 327, 339, 344, 437, 472, 498, 499, 500, 508, 510, 511}
    keep_airframe_ids = (
        {i for i in range(319, 352) if i not in drop_ids}
        | {i for i in range(422, 492) if i not in drop_ids}
        | {498, 499, 500, 508, 510, 511}
    )

    canopy_kept: list[bpy.types.Object] = []
    canopy_zone: list[bpy.types.Object] = []
    af_kept: list[bpy.types.Object] = []
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            continue
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        if mx.z > 0.85 and abs(c.x) < 0.55 and 1.20 < c.y < 3.40 and mn.z > 0.70 and not o.name.startswith("Object_3"):
            canopy_zone.append(o)
            continue
        if o.name.startswith("Object_2."):
            idx = int(o.name.split(".")[1])
            if idx in keep_airframe_ids:
                if idx in well_ids:
                    # Keep recessed nose-wheel bay roof strictly below the birch plywood cockpit floor (z <= 0.285)
                    # so exterior FuselageCenter well walls never poke up into the hero cockpit floor or port wall!
                    for v in o.data.vertices:
                        if abs(v.co.x) < 0.42 and 1.68 <= v.co.y <= 3.12 and v.co.z > 0.285:
                            v.co.z = 0.285
                    o.data.update()
                    set_tag_attribute(o, 4)
                elif idx in duct_ids:
                    set_tag_attribute(o, 5)
                elif idx in wing_ids:
                    set_tag_attribute(o, 1)
                else:
                    set_tag_attribute(o, 0)
                af_kept.append(o)
                continue
        bpy.data.objects.remove(o, do_unlink=True)

    # Pick the exact OUTER donor canopy dome shells (higher max Z of double-wall pairs) so
    # Canopy + CanopyHoodGlass match the hero cockpit glazing_fit envelope to the millimetre!
    canopy_major = []
    for o in canopy_zone:
        area = sum(p.area for p in o.data.polygons)
        if area > 0.25:
            canopy_major.append((o, area, *obj_bbox(o)))
        else:
            bpy.data.objects.remove(o, do_unlink=True)
    used_c: set[int] = set()
    for i, (o, area, mn, mx) in enumerate(canopy_major):
        if i in used_c:
            continue
        ci = (mn + mx) * 0.5
        best_idx = i
        best_z = mx.z
        for j, (o2, area2, mn2, mx2) in enumerate(canopy_major):
            if j == i or j in used_c:
                continue
            cj = (mn2 + mx2) * 0.5
            if (ci - cj).length < 0.04 and len(o.data.polygons) == len(o2.data.polygons):
                used_c.add(j)
                if mx2.z > best_z:
                    best_z = mx2.z
                    best_idx = j
        used_c.add(i)
        canopy_kept.append(canopy_major[best_idx][0])
    for o, _, _, _ in canopy_major:
        if o not in canopy_kept:
            bpy.data.objects.remove(o, do_unlink=True)

    print(f"[ho229-v3] kept clean outward shells: airframe+bays+ducts={len(af_kept)} canopy={len(canopy_kept)}")

    # Join & weld coincident seams (8 mm) so wing LE, wheel wells, exhaust troughs, nose cheeks & ducts
    # become one continuous watertight manifold before subdivision & plane bisection!
    wf_all = join_objects(af_kept, "AirframeAll", col_ext)
    bm_w = bmesh.new()
    bm_w.from_mesh(wf_all.data)
    bmesh.ops.remove_doubles(bm_w, verts=bm_w.verts[:], dist=0.008)
    bmesh.ops.dissolve_degenerate(bm_w, dist=1e-4, edges=bm_w.edges[:])
    bm_w.to_mesh(wf_all.data)
    bm_w.free()
    wf_all.data.update()
    set_smooth_shading(wf_all)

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

    # Spec 0140 ventral belly fairing: remove the donor mesh's bloated -18 cm centerline keel
    # aft of y = +0.50 m so the center-section underside follows the smooth continuous lower
    # longeron of the real Ho 229 V3 (1945 USAAF photo "Horten Ho9 airfield.jpg" & PD 3-view
    # "Horten HIX line drawing.svg"), eliminating the 17 cm vertical step behind the nose bay
    # without disturbing any upper skin, exhaust trough, wing, canopy, or cockpit vertex.
    belly_ys = np.array([-3.65, -3.50, -3.00, -2.50, -2.00, -1.50, -1.00, -0.50, 0.00, 0.20, 0.50, 0.95], dtype=np.float64)
    belly_zs = np.array([-0.800, -0.785, -0.735, -0.680, -0.630, -0.575, -0.520, -0.455, -0.385, -0.355, -0.310, -0.230], dtype=np.float64)
    bm_b = bmesh.new()
    bm_b.from_mesh(wf_all.data)
    bm_b.normal_update()
    raised_n = 0
    for v in bm_b.verts:
        vx, vy, vz = v.co.x, v.co.y, v.co.z
        if vy < 0.95 and abs(vx) < 1.15 and v.normal.z < 0.15:
            zb = float(np.interp(vy, belly_ys, belly_zs))
            # Shallow dish cross-section matching the flat Horten center-section belly
            z_lim = zb + 0.085 * (vx / 0.85) ** 2 - 0.008
            if vz < z_lim + 0.08:
                # Smooth C1 fade-in across y in [0.62, 0.95] and monotonic softplus lift
                t_y = max(0.0, min(1.0, (0.95 - vy) / (0.95 - 0.62)))
                wy = t_y * t_y * (3.0 - 2.0 * t_y)
                m = 0.012
                diff = (vz - z_lim) / m
                z_soft = z_lim + m * (diff if diff > 20.0 else math.log1p(math.exp(max(-40.0, diff))))
                if z_soft > vz:
                    v.co.z = vz + (z_soft - vz) * wy
                    raised_n += 1
    bm_b.normal_update()
    bm_b.to_mesh(wf_all.data)
    bm_b.free()
    wf_all.data.update()
    set_smooth_shading(wf_all)
    print(f"[ho229-v3] ventral belly fairing raised {raised_n} keel vertices cleanly")

    # Snapshot unbroken airframe envelope BEFORE any control-surface cuts!
    env_src = duplicate_mesh(wf_all, "AirframeEnvelopeRef", col_ext)
    env_full = Envelope([env_src])

    # CRITICAL: Split wf_all at x=0 into port (wf_left) and starboard (wf_right) halves BEFORE
    # calling rebuild_trailing_surface(), because hinged_surface.py tests `abs(c.x)` against
    # `[x_root, x_tip]` — on a swept flying wing, the left hinge plane otherwise slices across
    # the opposite wing!
    bisect_mesh_by_planes(wf_all, [((0.0, 0.0, 0.0), (1.0, 0.0, 0.0))])
    wf_left = extract_bisected_region(wf_all, "AirframeLeft", lambda c: c.x < 0.0, col_ext, keep_normals_from=env_src)
    wf_right = extract_bisected_region(wf_all, "AirframeRight", lambda c: c.x >= 0.0, col_ext, keep_normals_from=env_src)
    bpy.data.objects.remove(wf_all, do_unlink=True)

    tmp_mat = make_material("airframe_tmp", (0.5, 0.5, 0.5))
    cove_objs: list[bpy.types.Object] = []

    # 1. Outer Elevons (AileronL/R): |x|=4.80..7.75 m, +19.7 deg swept hinge line, fixed wingtips outboard!
    ail_l_res = rebuild_trailing_surface(
        "AileronL", -1.0, 4.80, 7.75, -1.227, -2.282,
        static_objs=[wf_left], envelope_objs=[env_src], collection=col_ext, mat=tmp_mat,
        gap=0.008, end_gap=0.010, n_span=22, n_chord=10, te_fit_degree=None, line_is_axis=True,
    )
    ail_r_res = rebuild_trailing_surface(
        "AileronR", +1.0, 4.80, 7.75, -1.227, -2.282,
        static_objs=[wf_right], envelope_objs=[env_src], collection=col_ext, mat=tmp_mat,
        gap=0.008, end_gap=0.010, n_span=22, n_chord=10, te_fit_degree=None, line_is_axis=True,
    )
    # 2. Inner Elevons (ElevatorL/R): |x|=3.20..4.80 m, +15.4 deg swept hinge line, outboard of TE kink!
    elev_l_res = rebuild_trailing_surface(
        "ElevatorL", -1.0, 3.20, 4.80, -0.785, -1.227,
        static_objs=[wf_left], envelope_objs=[env_src], collection=col_ext, mat=tmp_mat,
        gap=0.008, end_gap=0.010, n_span=16, n_chord=10, te_fit_degree=None, line_is_axis=True,
    )
    elev_r_res = rebuild_trailing_surface(
        "ElevatorR", +1.0, 3.20, 4.80, -0.785, -1.227,
        static_objs=[wf_right], envelope_objs=[env_src], collection=col_ext, mat=tmp_mat,
        gap=0.008, end_gap=0.010, n_span=16, n_chord=10, te_fit_degree=None, line_is_axis=True,
    )
    # 3. Inboard Split Landing Flaps (FlapL/R): |x|=0.90..2.95 m (strictly < 3.20 m, clear of exhausts)
    flp_l_res = rebuild_trailing_surface(
        "FlapL", -1.0, 0.90, 2.95, -1.720, -0.820,
        static_objs=[wf_left], envelope_objs=[env_src], collection=col_ext, mat=tmp_mat,
        gap=0.008, end_gap=0.010, n_span=18, n_chord=10, te_fit_degree=None, line_is_axis=True,
    )
    flp_r_res = rebuild_trailing_surface(
        "FlapR", +1.0, 0.90, 2.95, -1.720, -0.820,
        static_objs=[wf_right], envelope_objs=[env_src], collection=col_ext, mat=tmp_mat,
        gap=0.008, end_gap=0.010, n_span=18, n_chord=10, te_fit_degree=None, line_is_axis=True,
    )

    wf_all = join_objects([wf_left, wf_right], "AirframeAll", col_ext)

    for lbl, res in (
        ("AileronL", ail_l_res), ("AileronR", ail_r_res),
        ("ElevatorL", elev_l_res), ("ElevatorR", elev_r_res),
        ("FlapL", flp_l_res), ("FlapR", flp_r_res),
    ):
        print(
            f"[ho229-kinematics] {lbl:10s} godot_axis={godot_axis(res.axis)} "
            f"godot_pivot=({round(res.pivot.x, 4)}, {round(res.pivot.z, 4)}, {round(-res.pivot.y, 4)})"
        )
        set_tag_attribute(res.cove, 3)
        cove_objs.append(res.cove)

    ail_l, ail_r = ail_l_res.obj, ail_r_res.obj
    elev_l, elev_r = elev_l_res.obj, elev_r_res.obj
    flp_l, flp_r = flp_l_res.obj, flp_r_res.obj

    # 4. Authentic wingtip clamshell drag rudders + recessed spoiler wells (NO beaver-tail rudder!)
    drag_rudders, dr_wells = build_wingtip_drag_rudders(env_full, col_ext, tmp_mat)
    cove_objs.extend(dr_wells)

    # Keep entire beaver tail static in FuselageRear; Rudder is an inert empty contract node!
    empty_node("Rudder", (0.0, -3.20, -0.58), col_ext)
    empty_node("Fin", (0.0, -3.20, 0.05), col_ext)

    # Exact geometric plane bisection of static airframe into FuselageFront / FuselageCenter / FuselageRear / ExteriorStatic
    bisect_mesh_by_planes(
        wf_all,
        [
            ((-1.65, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((+1.65, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((-0.46, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((+0.46, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((0.0, 3.225, 0.0), (0.0, 1.0, 0.0)),
            ((0.0, 1.20, 0.0), (0.0, 1.0, 0.0)),
        ],
    )

    def is_cockpit_bay(c: Vector) -> bool:
        return abs(c.x) < 0.46 and 1.20 <= c.y < 3.225

    f_center = extract_bisected_region(wf_all, "FuselageCenter", is_cockpit_bay, col_ext, keep_normals_from=env_src)
    f_front = extract_bisected_region(
        wf_all, "FuselageFront",
        lambda c: abs(c.x) < 1.65 and c.y >= 1.20 and not is_cockpit_bay(c),
        col_ext, keep_normals_from=env_src,
    )
    f_rear = extract_bisected_region(
        wf_all, "FuselageRear",
        lambda c: abs(c.x) < 1.65 and c.y < 1.20,
        col_ext, keep_normals_from=env_src,
    )
    ext_static = extract_bisected_region(
        wf_all, "ExteriorStatic",
        lambda c: abs(c.x) >= 1.65,
        col_ext, keep_normals_from=env_src,
    )

    # Clean any zero-area slivers left by plane bisection
    for o in (f_front, f_center, f_rear, ext_static):
        bm_d = bmesh.new()
        bm_d.from_mesh(o.data)
        bmesh.ops.dissolve_degenerate(bm_d, dist=1e-4, edges=bm_d.edges[:])
        bm_d.to_mesh(o.data)
        bm_d.free()
        o.data.update()

    # Merge sealed wing coves & spoiler wells cleanly into ExteriorStatic / FuselageRear
    outer_coves = []
    inner_coves = []
    for co in cove_objs:
        bisect_mesh_by_planes(co, [((-1.65, 0.0, 0.0), (1.0, 0.0, 0.0)), ((+1.65, 0.0, 0.0), (1.0, 0.0, 0.0))])
        c_out = extract_bisected_region(co, co.name + "_out", lambda c: abs(c.x) >= 1.65, col_ext)
        c_in = extract_bisected_region(co, co.name + "_in", lambda c: abs(c.x) < 1.65, col_ext)
        for sub, target in ((c_out, outer_coves), (c_in, inner_coves)):
            if len(sub.data.polygons) > 0:
                set_tag_attribute(sub, 3)
                target.append(sub)
            else:
                bpy.data.objects.remove(sub, do_unlink=True)
        bpy.data.objects.remove(co, do_unlink=True)

    # Preserve special interior tags (3=cove, 4=wheel well, 5=jet duct) while defaulting outer skin tags
    set_tag_preserve_special(f_front, 0)
    set_tag_preserve_special(f_center, 0)
    set_tag_preserve_special(f_rear, 0)
    set_tag_preserve_special(ext_static, 1)
    for o in (ail_l, ail_r, flp_l, flp_r):
        set_tag_attribute(o, 1)
    for o in (elev_l, elev_r):
        set_tag_attribute(o, 2)

    if outer_coves:
        ext_static = join_objects([ext_static] + outer_coves, "ExteriorStatic", col_ext)
    if inner_coves:
        f_rear = join_objects([f_rear] + inner_coves, "FuselageRear", col_ext)

    # Build painted parametric gear bay doors + flush stowed flight bay covers BEFORE UV atlas packing
    # so all of them bake cleanly with RLM 76 underside paint + AO!
    door_l, door_r, nose_doors = build_parametric_gear_doors(col_ext, tmp_mat)
    stowed_cov_l, stowed_cov_r, stowed_cov_tail = build_stowed_gear_covers(env_full, col_ext, tmp_mat)

    bpy.data.objects.remove(wf_all, do_unlink=True)
    bpy.data.objects.remove(env_src, do_unlink=True)

    # Clean single-sheet watertight outward-facing Canopy (y>=2.735) & CanopyHoodGlass (y<=2.735)
    if canopy_kept:
        canopy_glass, canopy_hood = build_single_sheet_canopy_dome(canopy_kept, col_ext)
    else:
        canopy_glass = empty_node("Canopy", (0.0, 2.95, 1.00), col_ext)
        canopy_hood = empty_node("CanopyHoodGlass", (0.0, 2.15, 1.02), col_ext)

    # Bake UV buffers + AO and synthesize RLM 81/82 splinter / plywood / weathered heat-shield PBR maps
    painted = [
        f_front, f_center, f_rear, ext_static,
        ail_l, ail_r, elev_l, elev_r, flp_l, flp_r,
        *drag_rudders, door_l, door_r, *nose_doors,
        stowed_cov_l, stowed_cov_r, stowed_cov_tail,
    ]
    painted = [o for o in painted if len(o.data.vertices) > 0]
    # Unwrap with angle_limit=34 deg (<45 deg) so rounded wing leading edges NEVER fold
    # upper faces onto lower faces in UV space (eliminating underside Balkenkreuz/camo bleed!).
    bpy.ops.object.select_all(action="DESELECT")
    for o in painted:
        o.select_set(True)
        while len(o.data.uv_layers) > 1:
            o.data.uv_layers.remove(o.data.uv_layers[-1])
        if o.data.uv_layers:
            o.data.uv_layers[0].name = "UVMap"
        else:
            o.data.uv_layers.new(name="UVMap")
        o.data.uv_layers.active_index = 0
    bpy.context.view_layer.objects.active = painted[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(34.0), island_margin=0.003, area_weight=0.0, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(margin=0.003, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "ho229_v3", size=2048, ao_size=1024, ao_samples=24)
    subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
    mats = create_common_materials(TEX_DIR, "ho229_v3", load_airframe=True)
    frame_mat = make_material("canopy_frame_rlm66", (0.048, 0.054, 0.060), metallic=0.28, roughness=0.52)

    for o in painted:
        apply_material(o, mats["airframe"])
    if hasattr(canopy_glass, "data") and canopy_glass.data:
        apply_material(canopy_glass, mats["glass"])
    if hasattr(canopy_hood, "data") and canopy_hood.data:
        apply_material(canopy_hood, mats["glass"])

    # Build Jumo 004B sealed intakes, Riedel starter bullets, PropellerL/R compressors,
    # sealed exhaust bores/Zwiebel cones, and wing-root MK 103 barrels
    hw_mesh, _ = build_jumo004_engines_and_cannons(col_ext, mats)

    # Populate WindscreenFrame, CanopyHoodFrame & CanopyFrameLegacy (seated pilot + RLM 66 cockpit tub)
    ws_frame, hd_frame = build_exterior_canopy_frames(canopy_glass, canopy_hood, col_ext, frame_mat)
    build_exterior_pilot_cockpit(col_ext, mats)

    # Canopy hood hierarchy
    hood_piv = (
        obj_center(canopy_hood)
        if (hasattr(canopy_hood, "data") and canopy_hood.data and len(canopy_hood.data.vertices))
        else Vector((0.0, 2.15, 1.02))
    )
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    repivot_and_parent(hd_frame, hood_piv, ch)
    if hasattr(canopy_hood, "data") and canopy_hood.data:
        repivot_and_parent(canopy_hood, hood_piv, ch)

    # Build clean parametric tricycle landing gear aligned strictly to aircraft.json contacts
    # Main: contact [-0.75, ±1.63, 1.59] -> Blender (±1.63, -0.75, z_bot=-1.590, R=0.377, axle=-1.213)
    # Nose: contact [2.54, 0.0, 1.60]    -> Blender (0.0, +2.54, z_bot=-1.600, R=0.488, axle=-1.112)
    tyre_l_mesh = build_treaded_wheel_mesh("TyreMeshL", Vector((-1.630, -0.750, -1.213)), 0.377, 0.210, -1.0, col_ext, mats)
    tyre_r_mesh = build_treaded_wheel_mesh("TyreMeshR", Vector((+1.630, -0.750, -1.213)), 0.377, 0.210, +1.0, col_ext, mats)
    nose_wh_mesh = build_treaded_wheel_mesh("TailWheelMesh", Vector((0.0, 2.540, -1.112)), 0.488, 0.350, 0.0, col_ext, mats, is_nose=True)
    strut_l_mesh, strut_r_mesh, nose_strut_mesh = build_parametric_gear_struts(col_ext, mats)

    for side, tyre, strut, door, stowed_cov, sx in (
        ("L", tyre_l_mesh, strut_l_mesh, door_l, stowed_cov_l, -1.630),
        ("R", tyre_r_mesh, strut_r_mesh, door_r, stowed_cov_r, +1.630),
    ):
        wh_piv = Vector((sx, -0.750, -1.213))
        top_piv = Vector((sx * (1.440 / 1.630), -0.750, -0.360))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        repivot_and_parent(strut, top_piv, mg)
        repivot_and_parent(door, top_piv, mg)
        repivot_and_parent(tyre, wh_piv, th)
        stowed_node = empty_node(f"GearStowed{side}", top_piv, col_ext)
        repivot_and_parent(stowed_cov, top_piv, stowed_node)

    nw_piv = Vector((0.0, 2.540, -1.112))
    nw_top = Vector((0.0, 2.660, -0.060))
    nwa = empty_node("GearAssemblyTail", nw_top, col_ext)
    nwm = empty_node("GearTail", nw_top, col_ext, parent=nwa)
    nww = empty_node("GearWheelTail", nw_piv, col_ext, parent=nwm)
    nwh = empty_node("GearTyreHubTail", nw_piv, col_ext, parent=nww)
    repivot_and_parent(nose_strut_mesh, nw_top, nwm)
    for nd in nose_doors:
        repivot_and_parent(nd, nw_top, nwm)
    repivot_and_parent(nose_wh_mesh, nw_piv, nwh)
    stowed_tail = empty_node("GearStowedTail", nw_top, col_ext)
    repivot_and_parent(stowed_cov_tail, nw_top, stowed_tail)

    # Cockpit & contract stubs
    empty_node("CockpitInterior", (0.0, 2.35, 0.72), col_cock)
    empty_node("CockpitStatic", (0.0, 2.35, 0.72), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 0.50, 0.25), col_ext)
    add_fallback_floor(col_cock, mats)
    add_needle_stubs(col_cock, mats)

    # Ensure every mesh has a valid UVMap and triangulate n-gons left by bisect_plane
    for o in bpy.data.objects:
        if o.type == "MESH" and len(o.data.polygons) > 0:
            if not o.data.uv_layers:
                ensure_box_uv(o)
            if any(len(p.vertices) > 4 for p in o.data.polygons):
                bm_tri = bmesh.new()
                bm_tri.from_mesh(o.data)
                ngons = [f for f in bm_tri.faces if len(f.verts) > 4]
                if ngons:
                    bmesh.ops.triangulate(bm_tri, faces=ngons)
                    bm_tri.to_mesh(o.data)
                    o.data.update()
                bm_tri.free()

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
    print(
        f"[ho229-v3] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    main()
