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
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import (  # noqa: E402
    box,
    cylinder,
    cylinder_between,
    loft,
    material,
    mesh_object,
    tube_from_points,
    uv_unwrap_all,
)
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


def make_bvh(objs: list[bpy.types.Object]) -> BVHTree:
    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    for obj in objs:
        obj.data.calc_loop_triangles()
        off = len(verts)
        mw = obj.matrix_world
        verts.extend(mw @ v.co for v in obj.data.vertices)
        tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in obj.data.loop_triangles)
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def _wing_surface_z(bvh: BVHTree, x: float, y: float) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
    return (h_lo.z if h_lo is not None else -0.44, h_hi.z if h_hi is not None else -0.18)


def carve_and_build_mk2a_wheel_wells(
    wing_obj: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Carve shallow Interior Grey-Green Spitfire Mk IIa circular main wheel bays + rims into wing_main."""
    bvh = make_bvh([wing_obj])
    well_parts: list[bpy.types.Object] = []
    wy_c = 1.62
    rad_cut = 0.285

    def _in_well(x: float, y: float, pad: float = 0.0) -> bool:
        ax = abs(x)
        if math.hypot(ax - 1.48, y - wy_c) < (rad_cut + pad):
            return True
        if (0.76 - pad) < ax < (1.28 + pad) and abs(y - 1.62) < (0.085 + pad):
            return True
        return False

    bm = bmesh.new()
    bm.from_mesh(wing_obj.data)
    bm.faces.ensure_lookup_table()
    sub_edges = set()
    for f in bm.faces:
        if f.normal.z >= -0.35:
            continue
        ctr = f.calc_center_median()
        if _in_well(ctr.x, ctr.y, pad=0.12):
            for e in f.edges:
                sub_edges.add(e)
    if sub_edges:
        bmesh.ops.subdivide_edges(bm, edges=list(sub_edges), cuts=2, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    del_faces = [
        f for f in bm.faces
        if f.normal.z < -0.35 and _in_well(f.calc_center_median().x, f.calc_center_median().y, pad=-0.012)
    ]
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    # Snap circular boundary vertices onto r=0.288 so opening is smooth with zero sawtooth jag
    bm.edges.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    for v in bm.verts:
        if not any(e.is_boundary for e in v.link_edges) or v.co.z > -0.18:
            continue
        ax = abs(v.co.x)
        sign_v = -1.0 if v.co.x < 0.0 else 1.0
        dx_c = ax - 1.48
        dy_c = v.co.y - wy_c
        r_c = math.hypot(dx_c, dy_c)
        if 0.20 < r_c < 0.34 and not (dx_c < -0.14 and abs(dy_c) < 0.10):
            nx = sign_v * (1.48 + dx_c / r_c * 0.288)
            ny = wy_c + dy_c / r_c * 0.288
            zlo_s, _ = _wing_surface_z(bvh, nx, ny)
            v.co.x, v.co.y, v.co.z = nx, ny, zlo_s
    bm.to_mesh(wing_obj.data)
    bm.free()
    wing_obj.data.update()

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        cx, cy, rad = sign * 1.48, wy_c, 0.286
        zlo_c, zhi_c = _wing_surface_z(bvh, cx, cy)
        bay_roof_z = min(zhi_c - 0.045, zlo_c + 0.145)
        n_seg = 28
        liner_verts, liner_faces, roof_verts, lip_verts, lip_faces = [], [], [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _wing_surface_z(bvh, px, py)
            z_bot = zlo - 0.002
            z_top = min(zhi - 0.045, max(z_bot + 0.04, zlo + 0.145))
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))
            px_i = cx + (rad - 0.006) * math.cos(ang)
            py_i = cy + (rad - 0.006) * math.sin(ang)
            px_o = cx + (rad + 0.042) * math.cos(ang)
            py_o = cy + (rad + 0.042) * math.sin(ang)
            zlo_o, _ = _wing_surface_z(bvh, px_o, py_o)
            lip_verts.append((px_i, py_i, z_bot - 0.004))
            lip_verts.append((px_o, py_o, zlo_o - 0.004))
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_gap = (
                (sign > 0 and px_m < cx - 0.14 and abs(py_m - wy_c) < 0.10)
                or (sign < 0 and px_m > cx + 0.14 and abs(py_m - wy_c) < 0.10)
            )
            a0, a1, b0, b1 = 2 * i, 2 * i + 1, 2 * ni, 2 * ni + 1
            if not in_gap:
                liner_faces.append((a0, a1, b1, b0))
                lip_faces.append((a0, b0, b1, a1))
        r_start = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z + 0.008))
        liner_verts.extend(roof_verts)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            liner_faces.append((r_start, r_start + 1 + ni, r_start + 1 + i))
        well_parts.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, collection, mats["wheel_well"], smooth=True))
        well_parts.append(mesh_object(f"WheelWellRim_{sfx}", lip_verts, lip_faces, collection, mats["wheel_well_rib"], smooth=False))

        # Leg trough liner
        corners_2d = [(sign * 0.76, 1.53), (sign * 1.28, 1.53), (sign * 1.28, 1.71), (sign * 0.76, 1.71)]
        if sign < 0:
            corners_2d = list(reversed(corners_2d))
        tb_v, tt_v = [], []
        for px, py in corners_2d:
            zlo, zhi = _wing_surface_z(bvh, px, py)
            tb_v.append((px, py, zlo - 0.002))
            tt_v.append((px, py, min(zhi - 0.045, max(zlo + 0.04, zlo + 0.13))))
        t_verts = tb_v + tt_v
        t_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (2, 6, 7, 3)]
        t_faces.append((3, 7, 4, 0) if sign > 0 else (1, 5, 6, 2))
        well_parts.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, collection, mats["wheel_well"], smooth=False))
    return well_parts


def build_exterior_cockpit_legacy(
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> bpy.types.Object:
    """Exterior Spitfire Mk IIa cockpit tub, seat, armour, panel, sight & seated 1940 RAF pilot."""
    parts = [
        box("ExtCockpitFloor", (0.0, 0.04, -0.04), (0.50, 1.00, 0.04), collection, mats["interior"]),
        box("ExtCockpitWallL", (-0.26, 0.04, 0.24), (0.03, 1.00, 0.52), collection, mats["interior"]),
        box("ExtCockpitWallR", (0.26, 0.04, 0.24), (0.03, 1.00, 0.52), collection, mats["interior"]),
        box("ExtCockpitRear", (0.0, -0.44, 0.26), (0.50, 0.04, 0.56), collection, mats["interior"]),
        box("ExtCockpitFront", (0.0, 0.52, 0.24), (0.50, 0.04, 0.52), collection, mats["interior"]),
        box("ExtCoamingFront", (0.0, 0.48, 0.56), (0.44, 0.14, 0.05), collection, mats["cockpit_dark"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtPanel", (0.0, 0.44, 0.40), (0.42, 0.04, 0.32), collection, mats["cockpit_dark"],
            rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtSeatPan", (0.0, -0.18, 0.08), (0.34, 0.30, 0.05), collection, mats["interior"]),
        box("ExtSeatBack", (0.0, -0.34, 0.30), (0.34, 0.04, 0.40), collection, mats["interior"],
            rotation=(math.radians(8.0), 0.0, 0.0)),
        box("ExtSeatArmour", (0.0, -0.39, 0.38), (0.34, 0.025, 0.46), collection, mats["cockpit_dark"]),
        box("ExtHeadPad", (0.0, -0.36, 0.62), (0.14, 0.06, 0.09), collection, mats["leather"]),
        box("ExtSightBase", (0.0, 0.40, 0.62), (0.08, 0.10, 0.06), collection, mats["cockpit_dark"]),
        box("ExtSightGlass", (0.0, 0.36, 0.69), (0.085, 0.008, 0.075), collection, mats["glass"],
            rotation=(math.radians(32.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, 0.20, 0.00), (0.0, 0.16, 0.34), 0.018, collection, mats["cockpit_dark"], vertices=10),
    ]
    # Seated 1940 Battle of Britain RAF Pilot Figure (helmet crown Z=0.845 safely below hood roof 0.987)
    parts.append(tube_from_points("PilotTorso", [
        (0.0, -0.20, 0.14), (0.0, -0.21, 0.35), (0.0, -0.22, 0.54),
    ], 0.125, collection, mats["pilot_suit"], resolution=1))
    parts.append(box("PilotShoulders", (0.0, -0.22, 0.52), (0.32, 0.14, 0.10), collection, mats["pilot_suit"]))
    parts.append(box("PilotMaeWestCollar", (0.0, -0.20, 0.58), (0.20, 0.14, 0.05), collection, mats["pilot_mae_west"]))
    for s in (-1.0, 1.0):
        parts.append(box(f"PilotMaeWestLobe_{s:+.0f}", (s * 0.072, -0.13, 0.41),
                         (0.090, 0.072, 0.20), collection, mats["pilot_mae_west"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(box(f"PilotHarness_{s:+.0f}", (s * 0.078, -0.11, 0.41),
                         (0.030, 0.020, 0.28), collection, mats["harness"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(cylinder_between(f"PilotThigh_{s:+.0f}", (s * 0.088, -0.16, 0.14),
                                      (s * 0.095, 0.10, 0.12), 0.055, collection, mats["pilot_suit"], vertices=10))
        parts.append(cylinder_between(f"PilotShin_{s:+.0f}", (s * 0.095, 0.10, 0.12),
                                      (s * 0.095, 0.34, 0.04), 0.044, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Upper", (0.15, -0.20, 0.51), (0.13, -0.02, 0.35), 0.040, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Fore", (0.13, -0.02, 0.35), (0.02, 0.16, 0.34), 0.034, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveR", (0.01, 0.16, 0.34), 0.032, 0.060, collection, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder_between("PilotArmL_Upper", (-0.15, -0.20, 0.51), (-0.19, -0.02, 0.36), 0.040, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Fore", (-0.19, -0.02, 0.36), (-0.21, 0.22, 0.39), 0.034, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveL", (-0.21, 0.22, 0.39), 0.031, 0.060, collection, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder("PilotScarf", (0.0, -0.21, 0.60), 0.072, 0.048, collection, mats["pilot_scarf"], axis=(0.0, 0.0, 1.0), vertices=14))
    parts.append(cylinder("PilotNeck", (0.0, -0.20, 0.64), 0.048, 0.052, collection, mats["pilot_skin"], axis=(0.0, 0.0, 1.0), vertices=12))
    head_rings = []
    for hz, rx, ry in (
        (0.655, 0.066, 0.078), (0.698, 0.088, 0.100), (0.745, 0.092, 0.106),
        (0.790, 0.082, 0.096), (0.822, 0.052, 0.062), (0.835, 0.018, 0.022),
    ):
        head_rings.append([(rx * math.cos(a), -0.15 + ry * math.sin(a), hz)
                           for a in (math.tau * i / 16 for i in range(16))])
    parts.append(loft("PilotHelmet", head_rings, collection, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    for s in (-1.0, 1.0):
        parts.append(cylinder(f"PilotGoggleLens_{s:+.0f}", (s * 0.028, -0.052, 0.760),
                              0.019, 0.020, collection, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=12))
    parts.append(loft("PilotOxygenMask", [
        [(0.038 * math.cos(a), -0.055, 0.695 + 0.036 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
        [(0.024 * math.cos(a), -0.015, 0.683 + 0.022 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
    ], collection, mats["cockpit_dark"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    parts.append(tube_from_points("PilotOxyHose", [
        (0.0, -0.018, 0.678), (0.035, -0.022, 0.58), (0.055, -0.07, 0.48),
    ], 0.010, collection, mats["cockpit_dark"], resolution=1))
    out = join_objects(parts, "CanopyFrameLegacy", collection)
    uv_unwrap_all([out])
    return out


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

    # Bake world transform into mesh data and correct barking_dogo's -0.443 m short fuselage
    # (8.677 m -> 9.120 m exact / 29 ft 11 in) while leaving Y in [-0.85, +2.20] (wing, cockpit,
    # canopy, windscreen, main gear wells, carb scoop, antenna mast) 100% untouched:
    # - Aft monocoque Y in [-3.20, -0.85] stretches smoothly by -0.375 m; entire tail unit
    #   (Y <= -3.20: Fin, Rudder, Tailplane, tail fairing) shifts rigidly by -0.375 m
    #   (sternpost -4.245 -> -4.620 m, Rudder TE -4.810 -> -5.185 m, matching real Mk I/II/IX).
    # - Forward Merlin cowling Y in [+2.20, +3.369] stretches smoothly by +0.068 m; Spinner &
    #   PropellerBlades shift rigidly by +0.068 m (nose tip +3.867 -> +3.935 m -> 9.120 m exact).
    aft_y0, aft_y1, aft_dy = -0.85, -3.20, -0.375
    nose_y0, nose_y1, nose_dy = 2.20, 3.369, 0.068
    rigid_nose_names = {"Circle", "Cube.041"}

    def _remap_y(y: float) -> float:
        if y <= aft_y1:
            return y + aft_dy
        if y < aft_y0:
            return y + aft_dy * ((aft_y0 - y) / (aft_y0 - aft_y1))
        if y >= nose_y1:
            return y + nose_dy
        if y > nose_y0:
            return y + nose_dy * ((y - nose_y0) / (nose_y1 - nose_y0))
        return y

    for o in keep:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(xform @ mw)
        if o.name in rigid_nose_names:
            for v in o.data.vertices:
                v.co.y += nose_dy
        else:
            for v in o.data.vertices:
                v.co.y = _remap_y(v.co.y)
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
    mats["tip_yellow"] = material("tip_yellow", (0.64, 0.36, 0.032), roughness=0.44, metallic=0.02)
    mats["wheel_well"] = material("wheel_well", (0.105, 0.138, 0.090), roughness=0.68, metallic=0.14, double_sided=True)
    mats["wheel_well_rib"] = material("wheel_well_rib", (0.145, 0.175, 0.125), roughness=0.56, metallic=0.30, double_sided=True)
    mats["rad_core"] = material("rad_core", (0.042, 0.040, 0.036), roughness=0.72, metallic=0.45)
    mats["interior"] = material("interior", (0.085, 0.11, 0.072), roughness=0.74, metallic=0.06)
    mats["leather"] = material("leather", (0.075, 0.032, 0.018), roughness=0.66, metallic=0.02)
    mats["harness"] = material("harness", (0.22, 0.19, 0.11), roughness=0.90, metallic=0.0)
    mats["pilot_suit"] = material("pilot_suit", (0.082, 0.095, 0.115), roughness=0.86, metallic=0.0)
    mats["pilot_mae_west"] = material("pilot_mae_west", (0.58, 0.44, 0.12), roughness=0.76, metallic=0.0)
    mats["pilot_skin"] = material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0)
    mats["pilot_scarf"] = material("pilot_scarf", (0.68, 0.66, 0.58), roughness=0.72, metallic=0.0)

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
    # Aft fuselage side access hatches + dorsal spine cap belong to FuselageRear (tag 0) so
    # camouflage and squadron markings (QV-K / P7350) paint continuously across them.
    fuse_rear_hatches = [bpy.data.objects.get(n) for n in ("Circle.005", "Circle.006", "Circle.009")]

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
        | set(fuse_rear_hatches)
    )
    extra_raw = [o for o in keep if o not in used]
    extra_ext: list[bpy.types.Object] = []
    axle_l_extras: list[bpy.types.Object] = []
    axle_r_extras: list[bpy.types.Object] = []
    for o in extra_raw:
        omn, omx = obj_bbox(o)
        ocx = 0.5 * (omn.x + omx.x)
        if omn.z < -0.90 and 0.50 < abs(ocx) < 1.20:
            (axle_l_extras if ocx < 0.0 else axle_r_extras).append(o)
        else:
            extra_ext.append(o)

    # Align main landing gear visual Z to match aircraft.json (Z_min = -1.500 m exact, fixing +0.219 m burial)
    # without altering fuselage/canopy/cockpit datum!
    raw_tyre_zmin = min(obj_bbox(tyre_l_obj)[0].z, obj_bbox(tyre_r_obj)[0].z)
    gear_dz = -1.500 - raw_tyre_zmin
    for o in [tyre_l_obj, hub_l_obj, tyre_r_obj, hub_r_obj] + axle_l_extras + axle_r_extras:
        o.data.transform(Matrix.Translation((0.0, 0.0, gear_dz)))
        o.data.update()
    for strut_o in (strut_l_obj, strut_r_obj):
        smn, smx = obj_bbox(strut_o)
        z_top = smx.z
        span_z = max(z_top - smn.z, 0.10)
        z_scale = max(0.35, (z_top - (smn.z + gear_dz)) / span_z)
        for v in strut_o.data.vertices:
            v.co.z = z_top - (z_top - v.co.z) * z_scale
        strut_o.data.update()
    for door_o in (door_l_obj, door_r_obj):
        # Translate lower wheel fairing rigidly upward by +gear_dz so the semicircular cover stays
        # undistorted around the raised tyre, while smoothly shortening only the upper strut fairing
        # above z=-0.72 to stop at z=-0.37 inside the lower wing skin (avoiding degenerate clamped faces).
        _, dmx = obj_bbox(door_o)
        z_hi_raw = dmx.z + gear_dz
        z_split = -0.72
        z_cap = -0.37
        for v in door_o.data.vertices:
            zn = v.co.z + gear_dz
            if zn > z_split and z_hi_raw > z_cap:
                t_up = (zn - z_split) / max(z_hi_raw - z_split, 1e-4)
                zn = z_split + t_up * (z_cap - z_split)
            v.co.z = zn
        door_o.data.update()

    # 1. Clean geometric plane-bisected Fuselage (Front / Center / Rear) + separate Fin (tag=7)
    fuse_planes = [((0.0, 0.90, 0.0), (0.0, 1.0, 0.0)), ((0.0, -0.80, 0.0), (0.0, 1.0, 0.0))]
    f_front = bisect_slice(fuselage, "FuselageFront", fuse_planes, lambda c: c.y >= 0.90, col_ext, keep_normals_from=fuselage)
    f_center = bisect_slice(fuselage, "FuselageCenter", fuse_planes, lambda c: -0.80 <= c.y < 0.90, col_ext, keep_normals_from=fuselage)

    fin_cut_y = -3.20 + aft_dy
    fin_planes = [
        ((0.0, -0.80, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, fin_cut_y, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, 0.0, 0.56), (0.0, 0.0, 1.0)),
    ]
    is_fin = lambda c: c.y < fin_cut_y and c.z >= 0.56
    fin_obj = bisect_slice(fuselage, "Fin", fin_planes, is_fin, col_ext, keep_normals_from=fuselage)
    f_rear_base = bisect_slice(fuselage, "FuselageRearBase", fin_planes, lambda c: c.y < -0.80 and not is_fin(c), col_ext, keep_normals_from=fuselage)
    f_rear = join_objects([f_rear_base] + [o for o in fuse_rear_hatches if o], "FuselageRear", col_ext)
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

    # Carve recessed Interior Grey-Green Spitfire Mk IIa circular main wheel bays + rims into lower wing
    well_hw_parts = carve_and_build_mk2a_wheel_wells(wing_main, mats, col_ext)

    # 3. Clean parametric watertight semi-elliptical Elevators replacing the ragged barking_dogo
    # source meshes (Plane.005/006/009) while matching the exact Tailplane TE & horn-balance cutout
    # at straight spar hinge y=-4.1011, z=0.5215 (preserves zero-pivot FleetExteriorKinematics alignment).
    for o in elev_srcs:
        if o is not None and o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)

    y_hinge = -4.1011 + aft_dy
    z_hinge = 0.5215

    # Spanwise planform stations: (|x|, y_fwd, y_aft, half_t_le) shifted cleanly with Tailplane by aft_dy
    # - |x| in [0.085, 1.245]: straight spar hinge with rounded nose wrapping forward past y_hinge
    # - |x| in [1.245, 1.505]: diagonal aerodynamic horn balance (8 mm clearance aft of Tailplane TE)
    # - |x| in [1.505, 1.596]: smooth semi-elliptical Spitfire horn tip
    # - |x| in [0.085, 0.320]: inboard rudder-deflection V-cutout matching Tailplane root
    elev_stations = [
        (ax, yf + aft_dy, ya + aft_dy, ht)
        for ax, yf, ya, ht in (
            (0.085, -4.101, -4.155, 0.024),
            (0.145, -4.101, -4.245, 0.044),
            (0.215, -4.101, -4.395, 0.054),
            (0.285, -4.101, -4.535, 0.057),
            (0.340, -4.101, -4.550, 0.058),
            (0.460, -4.101, -4.549, 0.058),
            (0.600, -4.101, -4.542, 0.058),
            (0.750, -4.101, -4.531, 0.057),
            (0.900, -4.101, -4.518, 0.055),
            (1.050, -4.101, -4.504, 0.054),
            (1.180, -4.101, -4.487, 0.053),
            (1.245, -4.101, -4.474, 0.052),
            (1.300, -4.055, -4.462, 0.051),
            (1.355, -3.998, -4.446, 0.050),
            (1.410, -3.962, -4.425, 0.048),
            (1.460, -3.924, -4.398, 0.043),
            (1.505, -3.896, -4.365, 0.036),
            (1.538, -3.908, -4.326, 0.029),
            (1.566, -3.936, -4.274, 0.021),
            (1.585, -3.980, -4.212, 0.014),
            (1.594, -4.028, -4.148, 0.008),
            (1.596, -4.065, -4.105, 0.004),
        )
    ]

    def _build_mk2a_elevator(sfx: str, side: float) -> bpy.types.Object:
        rings = []
        n_nose = 6
        n_aft = 8
        for ax, yf, ya, ht_raw in elev_stations:
            chord_aft = max(0.020, yf - ya)
            ht = min(ht_raw, 0.48 * chord_aft)
            # Rounded hinge-nose protrusion ahead of spar hinge line (along straight spar & smoothly tapered into horn)
            r_le = min(ht * 0.78, 0.028 if ax <= 1.245 else 0.016)
            ht_te = min(0.0018, 0.25 * ht)
            ring = []
            # Upper surface from nose tip (y = yf + r_le) aft to trailing edge (y = ya)
            for k in range(n_nose):
                ang = math.pi * 0.5 * k / n_nose  # 0 (nose tip) -> pi/2 (hinge crest)
                yk = yf + r_le * math.cos(ang)
                zk = z_hinge + ht * math.sin(ang)
                ring.append((side * ax, yk, zk))
            for k in range(n_aft + 1):
                u = k / n_aft  # 0 (yf) -> 1 (ya)
                yk = yf + (ya - yf) * u
                # Smooth convex airfoil thickness taper from ht at spar to crisp ht_te at TE
                prof = (1.0 - u) ** 0.82
                zk = z_hinge + ht_te + (ht - ht_te) * prof
                ring.append((side * ax, yk, zk))
            # Lower surface from trailing edge (y = ya) forward back to nose tip
            for k in range(n_aft, -1, -1):
                u = k / n_aft
                yk = yf + (ya - yf) * u
                prof = (1.0 - u) ** 0.82
                zk = z_hinge - (ht_te + (ht - ht_te) * prof)
                ring.append((side * ax, yk, zk))
            for k in range(n_nose - 1, 0, -1):
                ang = math.pi * 0.5 * k / n_nose
                yk = yf + r_le * math.cos(ang)
                zk = z_hinge - ht * math.sin(ang)
                ring.append((side * ax, yk, zk))
            rings.append(ring if side > 0 else list(reversed(ring)))
        el_obj = loft(
            f"Elevator{sfx}",
            rings,
            col_ext,
            mats["airframe"],
            cap_start=True,
            cap_end=True,
            smooth=True,
            split_angle_deg=40.0,
        )
        # Ensure clean outward winding + positive signed volume
        bm_e = bmesh.new()
        bm_e.from_mesh(el_obj.data)
        bmesh.ops.recalc_face_normals(bm_e, faces=bm_e.faces)
        ctr_e = sum((v.co for v in bm_e.verts), Vector((0.0, 0.0, 0.0))) / max(1, len(bm_e.verts))
        vol_e = 0.0
        for cf in bm_e.faces:
            vs = [v.co - ctr_e for v in cf.verts]
            for k in range(1, len(vs) - 1):
                vol_e += vs[0].dot(vs[k].cross(vs[k + 1])) / 6.0
        if vol_e < 0.0:
            bmesh.ops.reverse_faces(bm_e, faces=bm_e.faces)
        bm_e.to_mesh(el_obj.data)
        bm_e.free()
        el_obj.data.update()
        # Apply EdgeSplit modifier cleanly now so pack_shared_uv_atlas & triangulation operate on final mesh
        bpy.ops.object.select_all(action="DESELECT")
        el_obj.select_set(True)
        bpy.context.view_layer.objects.active = el_obj
        for mod in list(el_obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        return el_obj

    elev_l = _build_mk2a_elevator("L", -1.0)
    elev_r = _build_mk2a_elevator("R", 1.0)
    for sfx, side, el_obj in (("L", -1.0, elev_l), ("R", 1.0, elev_r)):
        mn_e, mx_e = obj_bbox(el_obj)
        piv_e = Vector((0.5 * (mn_e.x + mx_e.x), y_hinge, z_hinge))
        set_origin_at(el_obj, piv_e)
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

    # Separate any fin-top aerial insulator post (y < -4.0, z > 1.50) AND any dorsal mast-tip prong
    # (|x| < 0.06, -1.10 < y < -0.50, z > 1.00) from extra_ext into ExteriorHardware so ExteriorStatic's
    # top silhouette measures the clean razorback spine and fin crown without stray mast/insulator pieces.
    tail_aerial_posts: list[bpy.types.Object] = []
    extra_ext_clean: list[bpy.types.Object] = []
    for o in extra_ext:
        omn, omx = obj_bbox(o)
        ocx = 0.5 * (omn.x + omx.x)
        if omx.y < -4.0 and omx.z > 1.50:
            # Seat post cleanly onto rudder crown (max z <= 1.598, matching rudder crown 1.601)
            dz_post = min(0.0, 1.598 - omx.z)
            if dz_post < 0.0:
                o.data.transform(Matrix.Translation((0.0, 0.0, dz_post)))
                o.data.update()
            apply_material(o, mats["dark"])
            tail_aerial_posts.append(o)
        elif abs(ocx) < 0.06 and -1.10 < omx.y < -0.50 and omx.z > 1.00:
            # Move mast-tip prong to match repositioned aerial mast tip (y ~ -0.99, z ~ 1.555)
            dy_p = -0.99 - 0.5 * (omn.y + omx.y)
            dz_p = 1.555 - 0.5 * (omn.z + omx.z)
            o.data.transform(Matrix.Translation((0.0, dy_p, dz_p)))
            o.data.update()
            apply_material(o, mats["dark"])
            tail_aerial_posts.append(o)
        else:
            extra_ext_clean.append(o)

    # Reposition dorsal VHF aerial mast (`mast_obj`) to the measured Spitfire Mk IIa station
    # (P7666 & CH 5291: base y = -0.94, raked aft to tip y = -1.00, z_tip = +1.560) and move it
    # into ExteriorHardware so ExteriorStatic's top silhouette measures the clean razorback spine.
    if mast_obj is not None:
        mmn, mmx = obj_bbox(mast_obj)
        z_base = max(mmn.z, 0.86)
        z_span = max(mmx.z - z_base, 0.10)
        for v in mast_obj.data.vertices:
            f = max(0.0, min(1.0, (v.co.z - z_base) / z_span))
            # Shift mast base from ~-0.80 to -0.94, rake smoothly aft to tip y = -1.00, cap tip z at +1.560
            y_old_ctr = 0.5 * (mmn.y + mmx.y)
            y_target = -0.94 - 0.06 * f
            v.co.y = (v.co.y - y_old_ctr) * 0.55 + y_target
            v.co.z = z_base + f * (1.560 - z_base)
        mast_obj.data.update()
        apply_material(mast_obj, mats["dark"])

    # Re-endpoint aerial wire (`wire_obj`) cleanly from the repositioned mast tip (y=-0.99, z=1.555)
    # straight to the rudder crown insulator lug (y=-4.64, z=1.599, flush with rudder crown 1.601 ->
    # <= 0.5 mm LOD0/1/2 fin tip outline while preserving tube cross-section).
    if wire_obj is not None:
        wmn, wmx = obj_bbox(wire_obj)
        wy_len = max(wmx.y - wmn.y, 0.50)
        front_zs = [v.co.z for v in wire_obj.data.vertices if v.co.y > wmx.y - 0.15]
        rear_zs = [v.co.z for v in wire_obj.data.vertices if v.co.y < wmn.y + 0.15]
        z_orig_f = sum(front_zs) / len(front_zs) if front_zs else 0.5 * (wmn.z + wmx.z)
        z_orig_r = sum(rear_zs) / len(rear_zs) if rear_zs else 0.5 * (wmn.z + wmx.z)
        for v in wire_obj.data.vertices:
            t_w = max(0.0, min(1.0, (wmx.y - v.co.y) / wy_len))  # 0 at front mast -> 1 at rear rudder
            dz_tube = max(-0.003, min(0.003, v.co.z - (z_orig_f + t_w * (z_orig_r - z_orig_f))))
            v.co.y = -0.99 + t_w * (-4.64 - (-0.99))
            v.co.z = 1.555 + t_w * (1.599 - 1.555) + dz_tube
        wire_obj.data.update()

    stab = join_objects([o for o in stab_srcs if o], "Tailplane", col_ext)
    coolers_obj = join_objects([o for o in under_coolers if o], "UnderCoolers", col_ext)
    cooler_pts = [coolers_obj.matrix_world @ v.co for v in coolers_obj.data.vertices]
    misc_airframe = join_objects([o for o in (wing_misc + extra_ext_clean) if o], "ExtAirframeMisc", col_ext)
    ext_static = join_objects([wing_main] + cove_objs + [stab, coolers_obj, misc_airframe], "ExteriorStatic", col_ext)

    # Dark recessed intake cores on starboard glycol radiator (+X) and port oil cooler (-X)
    rad_grille_parts: list[bpy.types.Object] = []
    stbd_pts = [p for p in cooler_pts if p.x > 0.55 and p.z < -0.40]
    if stbd_pts:
        rcx = 0.5 * (min(p.x for p in stbd_pts) + max(p.x for p in stbd_pts))
        ry_f = max(p.y for p in stbd_pts)
        rz_c = 0.5 * (min(p.z for p in stbd_pts) + max(p.z for p in stbd_pts))
        rw_x = max(0.24, (max(p.x for p in stbd_pts) - min(p.x for p in stbd_pts)) * 0.72)
        rh_z = max(0.14, (max(p.z for p in stbd_pts) - min(p.z for p in stbd_pts)) * 0.68)
        rad_grille_parts.append(box("StbdRadIntakeGrille", (rcx, ry_f - 0.015, rz_c), (rw_x, 0.04, rh_z), col_ext, mats["rad_core"]))
    port_pts = [p for p in cooler_pts if p.x < -0.55 and p.z < -0.40]
    if port_pts:
        ocx = 0.5 * (min(p.x for p in port_pts) + max(p.x for p in port_pts))
        oy_f = max(p.y for p in port_pts)
        oz_c = 0.5 * (min(p.z for p in port_pts) + max(p.z for p in port_pts))
        rad_grille_parts.append(cylinder("PortOilCoolerCore", (ocx, oy_f - 0.015, oz_c), 0.085, 0.04, col_ext, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=14))

    exhaust_obj = join_objects([o for o in exhaust_srcs if o], "Exhausts", col_ext)
    apply_material(exhaust_obj, mats["hot_steel"])
    if wire_obj is not None:
        apply_material(wire_obj, mats["dark"])
    ext_hw = join_objects(
        [o for o in [exhaust_obj, mast_obj, wire_obj] if o] + tail_aerial_posts + well_hw_parts + rad_grille_parts,
        "ExteriorHardware",
        col_ext,
    )
    uv_unwrap_all([ext_hw])

    # Canopy glass & frames (populated CanopyHoodFrame + WindscreenFrame, parented under Canopy!)
    canopy_glass = join_objects([o for o in wind_glass_srcs if o], "Canopy", col_ext)
    canopy_hood_glass = join_objects([hood_glass], "CanopyHoodGlass", col_ext)
    canopy_hood_frame = join_objects([hood_frame_src], "CanopyHoodFrame", col_ext)
    windscreen_frame = join_objects([o for o in wind_frame_srcs if o], "WindscreenFrame", col_ext)

    # Set part tags for 4K PBR synthesis (matching build_spitfire_mk2a_skin.py; tag 6 = Sky Type S gear doors!)
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ext_static, 1), (ail_l, 1), (ail_r, 1), (flp_l, 1), (flp_r, 1),
        (elev_l, 2), (elev_r, 2), (rudder, 2),
        (spinner, 3),
        (canopy_hood_frame, 4), (windscreen_frame, 4),
        (door_l_obj, 6), (door_r_obj, 6),
        (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder,
        spinner, canopy_hood_frame, windscreen_frame,
        door_l_obj, door_r_obj,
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
        mats_new = create_common_materials(TEX_DIR, "spitfire_mk2a", load_airframe=True)
        mats["airframe"] = mats_new["airframe"]
    elif os.path.exists(os.path.join(TEX_DIR, "spitfire_mk2a_paint_albedo.png")):
        mats_new = create_common_materials(TEX_DIR, "spitfire_mk2a", load_airframe=True)
        mats["airframe"] = mats_new["airframe"]

    # Apply materials
    for o in painted:
        apply_material(o, mats["airframe"])
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood_glass, mats["glass"])
    apply_material(prop_blades, mats["prop_blade"])
    for o in (tyre_l_obj, tyre_r_obj):
        apply_material(o, mats["tyre"])
    for o in (hub_l_obj, hub_r_obj):
        apply_material(o, mats["metal_hub"])
    for o in [strut_l_obj, strut_r_obj] + axle_l_extras + axle_r_extras:
        apply_material(o, mats["metal_strut"])
    apply_material(tailwheel_obj, mats["tyre"])

    # Contract empties & pivots
    def pivot_of(o: bpy.types.Object) -> Vector:
        mn, mx = obj_bbox(o)
        return (mn + mx) * 0.5

    # Enhance main gear struts with chrome lower oleo piston, dark gland collar, aft torque scissors & axle block
    for sign, sfx, strut_base, tyre_o, extras_o in (
        (-1.0, "L", strut_l_obj, tyre_l_obj, axle_l_extras),
        (1.0, "R", strut_r_obj, tyre_r_obj, axle_r_extras),
    ):
        smn, smx = obj_bbox(strut_base)
        wh_c = pivot_of(tyre_o)
        sx = 0.5 * (smn.x + smx.x)
        sy = 0.5 * (smn.y + smx.y)
        z_mid = smx.z - 0.52 * (smx.z - wh_c.z)
        oleo_parts = [strut_base] + extras_o + [
            cylinder_between(f"OleoGland_{sfx}", (sx, sy, z_mid + 0.04), (sx, sy, z_mid - 0.02), 0.042, col_ext, mats["dark"], vertices=14),
            cylinder_between(f"OleoChrome_{sfx}", (sx, sy, z_mid - 0.02), (sx, sy, wh_c.z), 0.030, col_ext, mats["chrome"], vertices=14),
            cylinder_between(f"ScissorHi_{sfx}", (sx, sy - 0.035, z_mid), (sx, sy - 0.115, 0.5 * (z_mid + wh_c.z)), 0.009, col_ext, mats["metal_strut"], vertices=8),
            cylinder_between(f"ScissorLo_{sfx}", (sx, sy - 0.115, 0.5 * (z_mid + wh_c.z)), (sx, sy - 0.035, wh_c.z + 0.04), 0.009, col_ext, mats["metal_strut"], vertices=8),
            cylinder_between(f"GearAxle_{sfx}", (sx, sy, wh_c.z), (wh_c.x, wh_c.y, wh_c.z), 0.026, col_ext, mats["metal_strut"], vertices=12),
        ]
        joined_s = join_objects(oleo_parts, f"GearStrut{sfx}", col_ext)
        uv_unwrap_all([joined_s])
        if sfx == "L":
            strut_l_obj = joined_s
        else:
            strut_r_obj = joined_s

    sp_mn, sp_mx = obj_bbox(spinner)
    prop_pivot = Vector((0.0, (sp_mn.y + sp_mx.y) * 0.5, (sp_mn.z + sp_mx.z) * 0.5))
    prop_empty = empty_node("Propeller", prop_pivot, col_ext)
    spinner.name = "PropellerRoot"
    prop_blades.name = "PropellerBlades"
    repivot_and_parent(spinner, prop_pivot, prop_empty)
    repivot_and_parent(prop_blades, prop_pivot, prop_empty)
    r_max_prop = max(math.hypot(v.co.x, v.co.z) for v in prop_blades.data.vertices)
    prop_blades.data.materials.append(mats["tip_yellow"])
    for poly in prop_blades.data.polygons:
        if math.hypot(poly.center.x, poly.center.z) > r_max_prop - 0.105:
            poly.material_index = 1

    # Exterior cockpit tub, seat, armour, panel, reflector sight & seated 1940 RAF pilot (`CanopyFrameLegacy`)
    build_exterior_cockpit_legacy(mats, col_ext)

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
