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
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import tube_from_points  # noqa: E402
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

    # Separate Object_2 (main aircraft) & Object_3 (twin 30 mm MK 103 barrels) into loose islands
    for o in list(bpy.data.objects):
        if o.type == "MESH":
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.mesh.separate(type="LOOSE")

    all_parts = [o for o in bpy.data.objects if o.type == "MESH"]
    canopy_zone, nose_wh_parts, main_l_parts, main_r_parts = [], [], [], []
    gun_parts, strut_l_parts, strut_r_parts, nose_strut_parts = [], [], [], []
    wing_fuse_parts, nacelle_parts = [], []

    for o in all_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z
        if o.name.startswith("Object_3"):
            gun_parts.append(o)
        elif mx.z > 0.85 and abs(c.x) < 0.55 and 1.20 < c.y < 3.40 and mn.z > 0.70:
            canopy_zone.append(o)
        elif mn.z < -1.10 and abs(c.x) < 0.35 and 1.90 < c.y < 3.20:
            # Strictly separate true circular nose tyre (dy~dz~0.98, ctr~2.54,-1.11) from nose fork/door
            is_circular_tyre = abs(dy - dz) < 0.03 and dy > 0.85 and mn.z < -1.55
            if is_circular_tyre:
                nose_wh_parts.append(o)
            else:
                nose_strut_parts.append(o)
        elif mn.z < -1.10 and 1.15 < abs(c.x) < 2.10 and -1.40 < c.y < -0.10:
            # Strictly separate circular main tyre + concentric hubcaps (ctr y~-0.751, z~-1.215) from gear doors!
            is_circular_tyre = abs(dy - dz) < 0.025 and abs(c.y - (-0.751)) < 0.02 and abs(c.z - (-1.215)) < 0.02
            if is_circular_tyre:
                (main_l_parts if c.x < 0 else main_r_parts).append(o)
            else:
                (strut_l_parts if c.x < 0 else strut_r_parts).append(o)
        elif mn.z < -0.85 and mx.z < -0.25 and abs(c.x) < 1.85 and dy < 1.8 and dx < 1.8:
            if c.y > 1.0:
                nose_strut_parts.append(o)
            else:
                (strut_l_parts if c.x < 0 else strut_r_parts).append(o)
        elif 0.30 < abs(c.x) < 1.25 and mx.z > 0.72 and -1.0 < c.y < 3.1:
            nacelle_parts.append(o)
        else:
            wing_fuse_parts.append(o)

    # Filter canopy_zone: keep only the large outer glazing/dome shells (area > 0.25, outer of double-wall pairs)
    # and discard thin rim strips + inner duplicate walls so Canopy + CanopyHoodGlass form a clean single-layer dome.
    canopy_major = []
    for o in canopy_zone:
        area = sum(p.area for p in o.data.polygons)
        if area > 0.25:
            canopy_major.append((o, area, *obj_bbox(o)))
        else:
            bpy.data.objects.remove(o, do_unlink=True)

    # Pair double-walled duplicates by similar bbox center (<3 cm) and keep the outer shell (higher max Z)
    canopy_kept = []
    used = set()
    for i, (o, area, mn, mx) in enumerate(canopy_major):
        if i in used:
            continue
        ci = (mn + mx) * 0.5
        best_idx = i
        best_z = mx.z
        for j, (o2, area2, mn2, mx2) in enumerate(canopy_major):
            if j == i or j in used:
                continue
            cj = (mn2 + mx2) * 0.5
            if (ci - cj).length < 0.04 and len(o.data.polygons) == len(o2.data.polygons):
                used.add(j)
                if mx2.z > best_z:
                    best_z = mx2.z
                    best_idx = j
        used.add(i)
        canopy_kept.append(canopy_major[best_idx][0])
    for idx, (o, _, _, _) in enumerate(canopy_major):
        if o not in canopy_kept:
            bpy.data.objects.remove(o, do_unlink=True)

    print(
        f"[ho229-v3] canopy_outer={len(canopy_kept)} noseWh={len(nose_wh_parts)} "
        f"mainL={len(main_l_parts)} mainR={len(main_r_parts)} guns={len(gun_parts)} "
        f"nacelles={len(nacelle_parts)} wf={len(wing_fuse_parts)}"
    )

    # Deduplicate hidden inner solidified duplicate shells in wing_fuse_parts + nacelle_parts
    # (horten_ho_229.glb is double-walled; for every twin pair with identical poly count and
    # coincident bbox center, pick the shell whose face normals point OUTWARD — away from its
    # own interior/bbox center and away from the airframe centerline + paired inner shell).
    def outward_shell_score(obj: bpy.types.Object, mn: Vector, mx: Vector, other_ctr: Vector | None = None) -> float:
        c_box = (mn + mx) * 0.5
        mw = obj.matrix_world
        nmat = mw.to_3x3().inverted().transposed()
        # Signed volume / outwardness from bbox center + aircraft midplane (z=-0.10)
        ref_air = Vector((c_box.x * 0.5, c_box.y * 0.5, -0.10))
        score = 0.0
        for p in obj.data.polygons:
            wc = mw @ p.center
            wn = (nmat @ p.normal).normalized()
            score += p.area * wn.dot(wc - c_box)
            score += 0.35 * p.area * wn.dot((wc - ref_air).normalized())
            if other_ctr is not None:
                score += 2.0 * p.area * wn.dot(c_box - other_ctr)
        return score

    airframe_raw = wing_fuse_parts + nacelle_parts
    af_info = [(o, len(o.data.polygons), *obj_bbox(o)) for o in airframe_raw]
    af_used = set()
    af_kept = []
    for i, (o, npoly, mn, mx) in enumerate(af_info):
        if i in af_used:
            continue
        ci = (mn + mx) * 0.5
        group = [i]
        for j, (o2, npoly2, mn2, mx2) in enumerate(af_info):
            if j == i or j in af_used or npoly2 != npoly or npoly < 8:
                continue
            cj = (mn2 + mx2) * 0.5
            if (ci - cj).length < 0.04:
                af_used.add(j)
                group.append(j)
        af_used.add(i)
        if len(group) == 1:
            af_kept.append(o)
        else:
            # Pick the shell with highest outward-facing normal score
            mean_c = sum(((af_info[k][2] + af_info[k][3]) * 0.5 for k in group), Vector()) / len(group)
            best_k = max(
                group,
                key=lambda k: outward_shell_score(af_info[k][0], af_info[k][2], af_info[k][3], mean_c),
            )
            af_kept.append(af_info[best_k][0])
    for o in airframe_raw:
        if o not in af_kept:
            bpy.data.objects.remove(o, do_unlink=True)
    print(f"[ho229-v3] airframe outer shells kept={len(af_kept)}/{len(airframe_raw)}")

    # Join main airframe + nacelles before cutting hinged control surfaces
    # NOTE: Do NOT call bmesh.ops.recalc_face_normals() here — open single-sheet outer wing shells
    # already have clean outward normals from the source GLB, and blind recalc flips open upper wings!
    wf_all = join_objects(af_kept, "AirframeAll", col_ext)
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
    # FuselageCenter = exact cockpit bay cutout (|x|<0.46, y in [1.20, 3.12]) -> hidden in cockpit view!
    # FuselageFront  = nose cone (y>=3.12) + flanking twin Jumo 004B nacelles (0.46<=|x|<1.65, y>=1.20)
    # FuselageRear   = rear center wing + COMPLETE STATIC BEAVER TAIL (|x|<1.65, y<1.20)
    # ExteriorStatic = outer swept wings (|x|>=1.65)
    bisect_mesh_by_planes(
        wf_all,
        [
            ((-1.65, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((+1.65, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((-0.46, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((+0.46, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((0.0, 3.12, 0.0), (0.0, 1.0, 0.0)),
            ((0.0, 1.20, 0.0), (0.0, 1.0, 0.0)),
        ],
    )

    def is_cockpit_bay(c: Vector) -> bool:
        return abs(c.x) < 0.46 and 1.20 <= c.y < 3.12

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

    set_tag_attribute(f_front, 0)
    set_tag_attribute(f_center, 0)
    set_tag_attribute(f_rear, 0)
    set_tag_attribute(ext_static, 1)
    for o in (ail_l, ail_r, flp_l, flp_r):
        set_tag_attribute(o, 1)
    for o in (elev_l, elev_r):
        set_tag_attribute(o, 2)

    if outer_coves:
        ext_static = join_objects([ext_static] + outer_coves, "ExteriorStatic", col_ext)
    if inner_coves:
        f_rear = join_objects([f_rear] + inner_coves, "FuselageRear", col_ext)

    bpy.data.objects.remove(wf_all, do_unlink=True)
    bpy.data.objects.remove(env_src, do_unlink=True)

    # Clean single-sheet watertight outward-facing Canopy (y>=2.735) & CanopyHoodGlass (y<=2.735)
    if canopy_kept:
        canopy_glass, canopy_hood = build_single_sheet_canopy_dome(canopy_kept, col_ext)
    else:
        canopy_glass = empty_node("Canopy", (0.0, 2.95, 1.00), col_ext)
        canopy_hood = empty_node("CanopyHoodGlass", (0.0, 2.15, 1.02), col_ext)

    hw_mesh = join_objects(gun_parts, "ExteriorHardware", col_ext) if gun_parts else None
    tyre_l_mesh = join_objects(main_l_parts, "TyreMeshL", col_ext) if main_l_parts else None
    tyre_r_mesh = join_objects(main_r_parts, "TyreMeshR", col_ext) if main_r_parts else None
    nose_wh_mesh = join_objects(nose_wh_parts, "TailWheelMesh", col_ext) if nose_wh_parts else None
    strut_l_mesh = join_objects(strut_l_parts, "StrutMeshL", col_ext) if strut_l_parts else None
    strut_r_mesh = join_objects(strut_r_parts, "StrutMeshR", col_ext) if strut_r_parts else None
    nose_strut_mesh = join_objects(nose_strut_parts, "StrutMeshTail", col_ext) if nose_strut_parts else None

    # Bake UV buffers + AO and synthesize RLM 81/82 splinter / plywood / weathered heat-shield PBR maps
    painted = [
        f_front, f_center, f_rear, ext_static,
        ail_l, ail_r, elev_l, elev_r, flp_l, flp_r,
        *drag_rudders,
    ]
    painted = [o for o in painted if len(o.data.vertices) > 0]
    pack_shared_uv_atlas(painted, margin=0.0025)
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
    if hw_mesh:
        apply_material(hw_mesh, mats["hot_steel"])
    for o in (tyre_l_mesh, tyre_r_mesh, nose_wh_mesh):
        if o:
            apply_material(o, mats["tyre"])
    for o in (strut_l_mesh, strut_r_mesh, nose_strut_mesh):
        if o:
            apply_material(o, mats["metal_strut"])

    # Populate WindscreenFrame and CanopyHoodFrame with real raked steel-tube canopy framing!
    ws_frame, hd_frame = build_exterior_canopy_frames(canopy_glass, canopy_hood, col_ext, frame_mat)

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

    # Twin Jumo 004B compressor anchors (jet — no spinning blades)
    for side, sx in (("L", -0.74), ("R", 0.74)):
        empty_node(f"Propeller{side}", (sx, 1.80, 0.42), col_ext)

    # Tricycle landing gear hierarchy (GearTail carries the nose gear per repo convention)
    for side, tyre, strut, sx in (("L", tyre_l_mesh, strut_l_mesh, -1.632), ("R", tyre_r_mesh, strut_r_mesh, 1.632)):
        wh_piv = obj_center(tyre) if tyre else Vector((sx, -0.751, -1.215))
        if tyre:
            tmn, tmx = obj_bbox(tyre)
            print(
                f"[ho229-wheel] Main{side} center={[round(c, 4) for c in wh_piv]} "
                f"rx={round((tmx.x-tmn.x)*0.5, 4)} ry={round((tmx.y-tmn.y)*0.5, 4)} rz={round((tmx.z-tmn.z)*0.5, 4)}"
            )
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.45))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        if strut:
            repivot_and_parent(strut, top_piv, mg)
        if tyre:
            repivot_and_parent(tyre, wh_piv, th)

    nw_piv = obj_center(nose_wh_mesh) if nose_wh_mesh else Vector((0.0, 2.540, -1.112))
    if nose_wh_mesh:
        nmn, nmx = obj_bbox(nose_wh_mesh)
        print(
            f"[ho229-wheel] Nose center={[round(c, 4) for c in nw_piv]} "
            f"rx={round((nmx.x-nmn.x)*0.5, 4)} ry={round((nmx.y-nmn.y)*0.5, 4)} rz={round((nmx.z-nmn.z)*0.5, 4)}"
        )
    nwa = empty_node("GearAssemblyTail", nw_piv, col_ext)
    nwm = empty_node("GearTail", nw_piv, col_ext, parent=nwa)
    nww = empty_node("GearWheelTail", nw_piv, col_ext, parent=nwm)
    nwh = empty_node("GearTyreHubTail", nw_piv, col_ext, parent=nww)
    if nose_strut_mesh:
        repivot_and_parent(nose_strut_mesh, nw_piv, nwm)
    if nose_wh_mesh:
        repivot_and_parent(nose_wh_mesh, nw_piv, nwh)

    # Cockpit & contract stubs
    empty_node("CockpitInterior", (0.0, 2.35, 0.72), col_cock)
    empty_node("CockpitStatic", (0.0, 2.35, 0.72), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 0.50, 0.25), col_ext)
    add_fallback_floor(col_cock, mats)
    add_needle_stubs(col_cock, mats)

    # Triangulate n-gons left by bisect_plane so glTF exports clean MikkTSpace tangents everywhere
    for o in bpy.data.objects:
        if o.type == "MESH" and any(len(p.vertices) > 4 for p in o.data.polygons):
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
