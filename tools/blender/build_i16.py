"""Build the photoreal Polikarpov I-16 Type 24 ("Ishak") exterior from the CC0 1.0 mgg8 GLB.

Reproducible pipeline (3D-model driven — zero third-party textures shipped):
  1. Imports the forensically vetted CC0 1.0 Polikarpov I-16 base mesh by `mgg8`
     ("airmuseums", Sketchfab `42537a71eb3242e390c3164eb182750d`, SHA-256
     `6ffca80db9a7ab14`), immediately strips ALL 9 third-party materials, 9
     embedded textures, UVs, floating 3D decal polygons (fin/rudder, wing &
     fuselage stars/numbers), and source low-poly cockpit interior junk.
  2. Rotates 180 deg around Z (+Y nose, +X starboard, +Z up) and levels -15.78 deg
     about X from 3-point ground stance to cruise datum, scaling cleanly to the
     published Polikarpov I-16 Type 24 dimensions (origin at CoG):
       - Wingspan = 9.000 m, Length = 6.130 m
       - Thrust line Z = 0.000 m, Prop hub Y = +1.505 m, Spinner tip Y = +1.834 m
       - Propeller diameter = 2.300 m (2-blade AV-1 metal propeller, R = 1.150 m)
       - Main gear contacts: Blender (+-0.971, +0.543, -1.669), R = 0.335 m (narrow 1.94 m track)
       - Tail gear contact:  Blender ( 0.000, -3.782, -0.470), R = 0.075 m (fixed tailwheel)
       - 2x wing 20 mm ShVAK muzzles: Blender (+-1.492, +0.860, -0.362) (unsynchronised)
       - 2x cowl 7.62 mm ShKAS muzzles: Blender (+-0.170, +1.000, +0.652) (synchronised)
       - Hero open-cockpit eye datum: Blender (0.000, -1.340, +0.765)
  3. Preserves and refines iconic I-16 Type 24 details:
       - Barrel-shaped Shvetsov M-63 9-cylinder radial cowling with 9 front cooling
         shutter slots, internal 9-cylinder radial engine (crankcase, finned
         cylinders, pushrods, ignition ring, baffle), and 9 symmetrical stub
         exhaust ports around the rear cowling circumference
       - Open cockpit cutout with wrap-around curved/flat windscreen (`Canopy` +
         `WindscreenFrame`), brown padded leather coaming rim + pilot headrest pad,
         and exterior-only `CanopyFrameLegacy` (VVS pilot in shlemofon & goggles)
       - Carved Soviet A-14 grey-green inward-retracting main wheel wells + flush
         `GearStowedL/R` bay covers + narrow-track articulated `GearMainL/R`/
         `GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R` and fixed `GearTail`/`GearWheelTail`
       - Exact plane-bisected zero-pivot control surfaces (`AileronL/R`, `FlapL/R`,
         `ElevatorL/R`) via `hinged_surface.rebuild_trailing_surface` and straight
         sternpost-bisected `Rudder` with cylindrical hinge nose (`Pivot = Vec3F.Zero`).
  4. Packs all `airframe` surfaces into a single 4K non-overlapping UV atlas
     (`UVMap`), bakes 2K Cycles AO and 4K world geometry buffers (`pos.npy`,
     `nrm.npy`, `tag.npy`), and synthesizes 100% original 4K PBR maps
     (`i16_paint_albedo.png`, `i16_camo_normal.png`, `i16_camo_orm.png`,
     `i16_camo_ao.png`) via `build_i16_skin.py` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_i16.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_i16.py
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    attach_occlusion,
    box,
    collection_objects,
    cylinder,
    cylinder_between,
    export_glb,
    gauge_needle,
    image_material,
    join_meshes,
    loft,
    material,
    mesh_object,
    new_collection,
    reset_scene,
    tube_from_points,
    uv_unwrap_all,
)
from skin_closure import close_skin  # noqa: E402
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)
from hinged_surface import godot_axis, rebuild_trailing_surface  # noqa: E402

# ---------------------------------------------------------------------------
# Authoritative Polikarpov I-16 Type 24 Dimensions & Frame Constants
# ---------------------------------------------------------------------------

ID = "i16"
SPAN = 9.000
LENGTH = 6.130

SRC_GLB = Path(os.path.expanduser(
    "~/.cache/iron-skies/sketchfab-eastern-front-20261225/polikarpov_i-16.glb"
))

# Exact transform from raw mgg8 glTF into Iron Skies Blender frame (+Y nose, +X stbd, +Z up)
LEVEL_PITCH_DEG = -15.78
SCALE_X = SPAN / 8.9900
SCALE_Y = LENGTH / 6.0552
SCALE_Z = SCALE_X
SHIFT_Y = -1.520 * SCALE_Y
SHIFT_Z = -1.0987 * SCALE_Z

SPINNER_TIP_Y = 1.834
PROP_Y = 1.505
THRUST_Z = 0.000
PROP_RADIUS = 1.150  # Exact 2.300 m 2-blade AV-1 metal propeller

# Fuselage slice planes enclosing the open cockpit + headrest (`FuselageCenter`) while
# keeping the unbroken forward nose cowling back to the windscreen foot on `FuselageFront`.
FUSELAGE_CUT_FRONT_Y = -0.700
FUSELAGE_CUT_REAR_Y = -1.780

# Exact landing gear contacts matching aircraft.json (Z_bot = -1.669 main, -0.470 tail)
MAIN_WHEEL_POS = (0.971, 0.543, -1.334)   # R = 0.335 m -> bottom Z = -1.6690 m (narrow 1.942 m track)
MAIN_WHEEL_RADIUS = 0.335
MAIN_WHEEL_WIDTH = 0.170
TAIL_WHEEL_POS = (0.000, -3.782, -0.395)  # R = 0.075 m -> bottom Z = -0.4700 m (fixed tailwheel)
TAIL_WHEEL_RADIUS = 0.075
TAIL_WHEEL_WIDTH = 0.050

# Hero open-cockpit pilot eye datum (Blender frame: +X stbd, +Y nose, +Z up)
PILOT_EYE_BLENDER = (0.000, -1.340, 0.765)

# Authoritative weapon muzzle coordinates (starboard; port is -X)
SHVAK_MUZZLE_STBD = (1.492, 0.860, -0.362)  # Wing 20 mm ShVAK (unsynchronised, |X|=1.492 > R_prop+0.05)
SHKAS_MUZZLE_STBD = (0.170, 1.000, 0.652)   # Upper-cowl 7.62 mm ShKAS (synchronised)

# ---------------------------------------------------------------------------
# Authoritative Open-Cockpit Wrap-Around Windscreen Geometry (Shared with Cockpit!)
# ---------------------------------------------------------------------------
# Polikarpov I-16 Type 24 open-cockpit 2-bay wrap-around windscreen (calibrated MAM D800/D200 & FH):
#   - Forward bay (Y = -0.700..-0.940): flat central front glass (`ArmourPane`) +
#     curved angled side cheeks (`QuarterPanes`)
#   - Aft wrap-around bay (Y = -0.940..-1.175): curved wrap-around side/brow slipstream
#     deflector (`HoodPane`) ending cleanly open ahead of the pilot's head (eye at Y=-1.340)!
WS_FOOT_Y = -0.700
WS_MID_Y = -0.940
WS_AFT_Y = -1.175

# Flat central front windscreen pane (Blender frame):
# Bottom Y=-0.700, Z=0.640; Top Y=-0.940, Z=0.842 -> dy=0.240, dz=0.202 -> rake 49.9 deg
ARMOUR_Y_BOT = -0.700
ARMOUR_Z_BOT = 0.640
ARMOUR_Y_TOP = -0.940
ARMOUR_Z_TOP = 0.842
ARMOUR_HW_BOT = 0.116
ARMOUR_HW_TOP = 0.104

# (y_blender, half_width, sill_z, crown_z) along the wrap-around windscreen
WS_STATIONS = [
    (-1.175, 0.228, 0.562, 0.850),  # open aft wrap-around windscreen arch (open sky behind!)
    (-1.055, 0.230, 0.575, 0.848),  # mid-aft wrap-around side wing
    (-0.940, 0.226, 0.592, 0.844),  # central windscreen bow arch (top of flat front pane)
    (-0.855, 0.214, 0.608, 0.770),  # forward quarter cheek mid
    (-0.775, 0.198, 0.624, 0.704),  # forward quarter cheek front
    (-0.700, 0.172, 0.638, 0.644),  # windscreen foot rim seated on forward cowling deck
]


def interp_windscreen(y: float) -> tuple[float, float, float]:
    """Return (half_width, sill_z, crown_z) along the I-16 wrap-around open windscreen."""
    if y <= WS_STATIONS[0][0]:
        return WS_STATIONS[0][1], WS_STATIONS[0][2], WS_STATIONS[0][3]
    if y >= WS_STATIONS[-1][0]:
        return WS_STATIONS[-1][1], WS_STATIONS[-1][2], WS_STATIONS[-1][3]
    for (y0, w0, s0, t0), (y1, w1, s1, t1) in zip(WS_STATIONS, WS_STATIONS[1:]):
        if y0 <= y <= y1:
            u = (y - y0) / max(1e-6, y1 - y0)
            return w0 + (w1 - w0) * u, s0 + (s1 - s0) * u, t0 + (t1 - t0) * u
    return WS_STATIONS[-1][1], WS_STATIONS[-1][2], WS_STATIONS[-1][3]


def skirt_foot(deck: BVHTree, side: float, y: float, half_width: float, sill_z: float) -> tuple[float, float]:
    """(x, z) of the deck rim under the windscreen sill where no deck lies straight below it."""
    rim = deck.find_nearest(Vector((side * (half_width + 0.02), y, sill_z - 0.05)))[0]
    return rim.x, rim.z - 0.002


def windscreen_ring(
    y: float,
    count: int = 33,
    inflate: float = 0.0,
    flatten_front: bool = True,
) -> list[tuple[float, float, float]]:
    """Superelliptic wrap-around windscreen arch (starboard +X -> crown +Z -> port -X)."""
    w, sill_z, top_z = interp_windscreen(y)
    w = w + inflate
    top_z = top_z + inflate
    exp = 2.25 if y <= WS_MID_Y else 2.15
    power = 2.0 / exp
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, s = math.cos(theta), math.sin(theta)
        x = w * math.copysign(abs(c) ** power, c)
        z = sill_z + (top_z - sill_z) * (abs(s) ** power)
        ring.append((x, y, z))

    if flatten_front and ARMOUR_Y_TOP <= y <= ARMOUR_Y_BOT:
        u = (y - ARMOUR_Y_TOP) / max(1e-6, ARMOUR_Y_BOT - ARMOUR_Y_TOP)
        z_plane = ARMOUR_Z_TOP + (ARMOUR_Z_BOT - ARMOUR_Z_TOP) * u + inflate
        hw_plane = ARMOUR_HW_TOP + (ARMOUR_HW_BOT - ARMOUR_HW_TOP) * u
        flat_ring = []
        for x, yy, z in ring:
            if abs(x) <= hw_plane:
                flat_ring.append((x, yy, z_plane))
            else:
                blend = min(1.0, (abs(x) - hw_plane) / 0.055)
                flat_ring.append((x, yy, z_plane * (1.0 - blend) + z * blend))
        ring = flat_ring
    return ring


# ---------------------------------------------------------------------------
# Generic Mesh & Hierarchy Utilities
# ---------------------------------------------------------------------------


def empty(name: str, location, collection: bpy.types.Collection) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.16
    obj.location = location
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
    obj.data.transform(Matrix.Translation(-pivot) @ obj.matrix_world)
    obj.matrix_world = Matrix.Translation(pivot)
    parent_keep(obj, parent)


def clean_tube(
    name: str,
    points,
    radius: float,
    collection: bpy.types.Collection,
    mat,
    resolution: int = 1,
) -> bpy.types.Object:
    bpy.ops.object.select_all(action="DESELECT")
    return tube_from_points(name, points, radius, collection, mat, resolution=resolution)


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    n = len(attr.data)
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * n)


def make_bvh(objs: list[bpy.types.Object]) -> BVHTree:
    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    for obj in objs:
        obj.data.calc_loop_triangles()
        off = len(verts)
        mw = obj.matrix_world
        verts.extend(mw @ v.co for v in obj.data.vertices)
        tris.extend(
            (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
            for t in obj.data.loop_triangles
        )
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def _surface_z(bvh: BVHTree, x: float, y: float, z_lo_fb: float = -0.54, z_hi_fb: float = -0.24) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
    return (h_lo.z if h_lo is not None else z_lo_fb, h_hi.z if h_hi is not None else z_hi_fb)


def ensure_outward_normals(obj: bpy.types.Object) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def build_mesh_obj(
    name: str,
    verts: list[Vector] | list[tuple[float, float, float]],
    faces: list[tuple[int, ...]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    decimate_ratio: float | None = None,
    split_angle_deg: float = 40.0,
    weld_dist: float = 0.0005,
    smooth: bool = True,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([Vector(v) for v in verts], [], faces)

    bm = bmesh.new()
    bm.from_mesh(mesh)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True

    if decimate_ratio is not None and decimate_ratio < 0.999 and len(obj.data.polygons) > 60:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = decimate_ratio
        mod.use_collapse_triangulate = False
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

    return obj


# ---------------------------------------------------------------------------
# Raw mgg8 GLB Extraction (Strips ALL materials, textures, UVs, decals & junk)
# ---------------------------------------------------------------------------


def _bm_connected_islands(bm: bmesh.types.BMesh) -> list[dict]:
    bm.faces.ensure_lookup_table()
    seen: set[bmesh.types.BMFace] = set()
    islands = []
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
        verts: list[Vector] = []
        faces: list[tuple[int, ...]] = []
        for fc in comp:
            fidx = []
            for v in fc.verts:
                vi = vmap.get(v.index)
                if vi is None:
                    vi = len(verts)
                    vmap[v.index] = vi
                    verts.append(v.co.copy())
                fidx.append(vi)
            faces.append(tuple(fidx))
        xs = [p.x for p in verts]
        ys = [p.y for p in verts]
        zs = [p.z for p in verts]
        islands.append({
            "verts": verts,
            "faces": faces,
            "nf": len(faces),
            "bbox": (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)),
            "ctr": Vector((0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), 0.5 * (min(zs) + max(zs)))),
        })
    islands.sort(key=lambda d: d["nf"], reverse=True)
    return islands


def extract_mgg8_i16(glb_path: Path) -> dict[str, list[dict]]:
    """Import CC0 mgg8 polikarpov_i-16.glb, transform to Iron Skies datum, classify clean islands."""
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(glb_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Failed to import {glb_path}: {res}")

    T_rot = Matrix.Rotation(math.radians(LEVEL_PITCH_DEG), 4, "X") @ Matrix.Rotation(math.pi, 4, "Z")

    def to_is(p: Vector) -> Vector:
        q = T_rot @ p
        return Vector((q.x * SCALE_X, q.y * SCALE_Y + SHIFT_Y, q.z * SCALE_Z + SHIFT_Z))

    def collect_bm(names: tuple[str, ...], weld_dist: float = 0.002) -> bmesh.types.BMesh:
        bm = bmesh.new()
        for nm in names:
            o = bpy.data.objects.get(nm)
            if o is None or o.type != "MESH":
                continue
            mw = o.matrix_world
            vmap = [bm.verts.new(to_is(mw @ v.co)) for v in o.data.vertices]
            for poly in o.data.polygons:
                if len(poly.vertices) >= 3:
                    try:
                        bm.faces.new([vmap[i] for i in poly.vertices])
                    except ValueError:
                        pass
        if weld_dist > 0.0 and len(bm.verts) > 0:
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        return bm

    # 1. Main airframe surfaces (Object_6 + Object_7 + Object_8)
    bm_air = collect_bm(("Object_6", "Object_7", "Object_8"), weld_dist=0.002)
    air_islands = _bm_connected_islands(bm_air)
    bm_air.free()

    buckets: dict[str, list[dict]] = {
        "fuselage": [],
        "wing_l": [],
        "wing_r": [],
        "tailplane_l": [],
        "tailplane_r": [],
        "fin_rudder": [],
        "spinner": [],
        "prop_blades": [],
        "cowl_shutters": [],
        "cowl_bezel": [],
        "gear_tyre_l": [],
        "gear_tyre_r": [],
        "gear_hub_l": [],
        "gear_hub_r": [],
        "gear_strut_l": [],
        "gear_strut_r": [],
        "gear_oleo_l": [],
        "gear_oleo_r": [],
        "gear_door_l": [],
        "gear_door_r": [],
        "tail_tyre": [],
        "tail_hub": [],
        "tail_fork": [],
        "pitot": [],
    }

    for isl in air_islands:
        x0, x1, y0, y1, z0, z1 = isl["bbox"]
        xc, yc, zc = isl["ctr"]
        # Drop raw windscreen frame shards (we build parametric watertight windscreen matching cockpit!)
        if abs(xc) < 0.25 and -1.35 < y0 and y1 < -0.75 and z0 > 0.52:
            continue
        # Main fuselage, barrel cowling, lower oil-cooler scoop
        if x0 < -0.05 and x1 > 0.05 and y1 > -2.50:
            buckets["fuselage"].append(isl)
        # Vertical fin & rudder (|X| < 0.12, Y < -2.50, Z > -0.10)
        elif abs(xc) < 0.12 and x1 - x0 < 0.16 and yc < -2.60 and z1 > 0.40:
            buckets["fin_rudder"].append(isl)
        # Horizontal tailplanes & elevators (Y < -2.50)
        elif yc < -2.50:
            if xc < 0.0:
                buckets["tailplane_l"].append(isl)
            else:
                buckets["tailplane_r"].append(isl)
        # Main wings, ailerons, Karman wing-root fillets
        elif xc < -0.35:
            buckets["wing_l"].append(isl)
        elif xc > 0.35:
            buckets["wing_r"].append(isl)

    # 2. Spinner (Object_18) & 2-blade AV-1 propeller (Object_16)
    bm_sp = collect_bm(("Object_18",), weld_dist=0.001)
    buckets["spinner"] = _bm_connected_islands(bm_sp)
    bm_sp.free()

    bm_pr = collect_bm(("Object_16",), weld_dist=0.001)
    buckets["prop_blades"] = _bm_connected_islands(bm_pr)
    bm_pr.free()

    # 3. Clean mechanical parts from Object_4 (strictly STRIPPING all floating 3D star/number decals & cockpit junk!)
    bm_o4 = collect_bm(("Object_4",), weld_dist=0.001)
    o4_islands = _bm_connected_islands(bm_o4)
    bm_o4.free()

    for isl in o4_islands:
        nf = isl["nf"]
        x0, x1, y0, y1, z0, z1 = isl["bbox"]
        xc, yc, zc = isl["ctr"]
        # Strip ALL floating 3D decals (fin/rudder, wings, fuselage sides) and source cockpit junk
        if yc < -3.20 and zc > 0.15:
            continue
        if abs(xc) > 2.40 and yc < 0.45:
            continue
        if 0.24 < abs(xc) < 0.68 and -2.65 < yc < -1.75:
            continue
        if abs(xc) < 0.50 and -1.70 < yc < -0.40 and zc > -0.45:
            continue
        # Prop blade tips from Object_4 -> join with prop_blades!
        if yc > 1.38 and (zc < -1.00 or zc > 1.00):
            buckets["prop_blades"].append(isl)
            continue
        # Spinner starter dog boss at nose tip
        if abs(xc) < 0.18 and y0 > 1.46 and -0.20 < zc < 0.20:
            buckets["spinner"].append(isl)
            continue
        # 9 iconic front cowl cooling shutter blades (Y in [1.38, 1.50])
        if 1.38 < yc < 1.50 and (x1 - x0) < 0.50 and nf >= 24:
            buckets["cowl_shutters"].append(isl)
            continue
        # Front cowl bezel rings & inner cowl shroud (Y in [1.08, 1.42], wide circular rings)
        if 1.08 < yc < 1.42 and x0 < -0.50 and x1 > 0.50:
            buckets["cowl_bezel"].append(isl)
            continue
        # Starboard wing pitot tube
        if xc > 2.55 and 0.50 < yc < 1.10:
            buckets["pitot"].append(isl)
            continue
        # Main landing gear wheels, hubs, struts, oleos, doors
        if 0.05 < yc < 0.95 and zc < -0.35 and 0.60 < abs(xc) < 1.85:
            side_key = "r" if xc > 0.0 else "l"
            if nf >= 1800 and z0 < -1.55:
                buckets[f"gear_tyre_{side_key}"].append(isl)
            elif 350 <= nf < 1800 and z0 < -1.45:
                buckets[f"gear_hub_{side_key}"].append(isl)
            elif (x1 - x0) < 0.03 and z0 < -1.55 and z1 > -0.85:
                buckets[f"gear_door_{side_key}"].append(isl)
            elif z0 < -1.15:
                buckets[f"gear_oleo_{side_key}"].append(isl)
            else:
                buckets[f"gear_strut_{side_key}"].append(isl)
            continue
        # Aft drag brace for main gear
        if -0.30 < y0 and y1 < 0.55 and zc < -0.45 and 0.72 < abs(xc) < 0.95:
            side_key = "r" if xc > 0.0 else "l"
            buckets[f"gear_strut_{side_key}"].append(isl)
            continue
        # Fixed tailwheel, hub, and fork
        if -3.90 < yc < -3.62 and zc < -0.10 and abs(xc) < 0.10:
            if nf >= 1800:
                buckets["tail_tyre"].append(isl)
            elif nf >= 350:
                buckets["tail_hub"].append(isl)
            elif nf >= 8:
                buckets["tail_fork"].append(isl)
            continue

    return buckets


def merge_islands(islands: list[dict]) -> tuple[list[Vector], list[tuple[int, ...]]]:
    verts: list[Vector] = []
    faces: list[tuple[int, ...]] = []
    for isl in islands:
        off = len(verts)
        verts.extend(isl["verts"])
        faces.extend(tuple(i + off for i in f) for f in isl["faces"])
    return verts, faces


# ---------------------------------------------------------------------------
# Original Iron Skies Materials (Protected ADR-0015)
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "i16_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "i16_camo_normal.png")
    orm_path = os.path.join(texture_dir, "i16_camo_orm.png")

    for path, rgba in (
        (paint_path, [0.16, 0.22, 0.11, 1.0]),
        (normal_path, [0.5, 0.5, 1.0, 1.0]),
        (orm_path, [1.0, 0.56, 0.04, 1.0]),
    ):
        if not os.path.exists(path):
            img = bpy.data.images.new(os.path.basename(path), 8, 8)
            img.pixels = rgba * 64
            img.filepath_raw = path
            img.file_format = "PNG"
            img.save()

    airframe = image_material(
        "airframe",
        paint_path,
        normal_path,
        roughness=1.0,
        metallic=1.0,
        uv_scale=1.0,
        orm_path=orm_path,
    )
    for node in airframe.node_tree.nodes:
        if node.type == "NORMAL_MAP":
            node.inputs["Strength"].default_value = 0.88

    return {
        "airframe": airframe,
        "engine_grey": material("engine_grey", (0.20, 0.22, 0.24), roughness=0.45, metallic=0.62),
        "engine_iron": material("engine_iron", (0.046, 0.048, 0.052), roughness=0.58, metallic=0.74),
        "hot_steel": material("hot_steel", (0.115, 0.072, 0.058), roughness=0.48, metallic=0.82),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.048, 0.051, 0.056), roughness=0.35, metallic=0.84),
        "prop_blade": material("prop_blade", (0.022, 0.024, 0.025), roughness=0.38, metallic=0.16),
        "prop_tip": material("prop_tip", (0.62, 0.64, 0.66), roughness=0.32, metallic=0.76),
        "metal_strut": material("metal_strut", (0.18, 0.22, 0.24), roughness=0.46, metallic=0.52),
        "metal_hub": material("metal_hub", (0.10, 0.18, 0.10), roughness=0.48, metallic=0.30),
        "chrome": material("chrome", (0.78, 0.80, 0.82), roughness=0.12, metallic=0.96),
        "tyre": material("tyre", (0.028, 0.027, 0.027), roughness=0.88, metallic=0.0),
        "wheel_well": material("wheel_well", (0.14, 0.17, 0.18), roughness=0.68, metallic=0.14, double_sided=True),
        "wheel_well_rib": material("wheel_well_rib", (0.18, 0.21, 0.22), roughness=0.56, metallic=0.28, double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.38, 0.22, 0.075), roughness=0.36, metallic=0.80),
        "dark": material("dark", (0.028, 0.030, 0.032), roughness=0.68, metallic=0.20),
        "frame_amt4": material("frame_amt4", (0.075, 0.110, 0.048), roughness=0.52, metallic=0.10),
        "glass": material("glass", (0.54, 0.64, 0.66), roughness=0.04, metallic=0.04, alpha=0.15, double_sided=False),
        "port_lens": material("port_lens", (0.48, 0.014, 0.010), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.012, 0.34, 0.10), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.85, 0.84, 0.78), roughness=0.12, metallic=0.10),
        "interior": material("interior", (0.12, 0.145, 0.155), roughness=0.72, metallic=0.08),  # VVS A-14 grey
        "plywood": material("plywood", (0.24, 0.15, 0.075), roughness=0.68, metallic=0.0),
        "cockpit_dark": material("cockpit_dark", (0.022, 0.023, 0.024), roughness=0.76, metallic=0.08),
        "leather": material("leather", (0.085, 0.038, 0.018), roughness=0.62, metallic=0.02),
        "pilot_tunic": material("pilot_tunic", (0.078, 0.082, 0.046), roughness=0.78, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0),
        "needle": material("needle", (0.84, 0.84, 0.78), roughness=0.45, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`)
# ---------------------------------------------------------------------------


def build_and_slice_fuselage(
    buckets: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    verts, faces = merge_islands(buckets["fuselage"])
    raw_obj = build_mesh_obj(
        "FuselageRaw", verts, faces, exterior, mats["airframe"],
        decimate_ratio=0.35, split_angle_deg=180.0, weld_dist=0.002,
    )
    ensure_outward_normals(raw_obj)

    # Seal windscreen foot neatly onto forward cowling deck
    bvh_fus = make_bvh([raw_obj])
    skirt_parts: list[bpy.types.Object] = []
    for side in (-1.0, 1.0):
        pts_in, pts_out = [], []
        for k in range(15):
            yk = WS_AFT_Y + (WS_FOOT_Y - WS_AFT_Y) * k / 14.0
            wk, sk, _ = interp_windscreen(yk)
            hit, _, _, _ = bvh_fus.ray_cast(
                Vector((side * (wk + 0.16), yk, sk + 0.12)),
                Vector((-side * 0.65, 0.0, -0.76)).normalized(),
                0.55,
            )
            if hit is not None and hit.z > 0.30:
                xo, zo = hit.x, hit.z
            else:  # over the cockpit cut-out: stand on its rim, not in mid-air (spec 0119)
                xo, zo = skirt_foot(bvh_fus, side, yk, wk, sk)
            pts_in.append((side * max(0.02, wk - 0.008), yk, sk - 0.006))
            pts_out.append((xo - side * 0.004, yk, min(zo, sk - 0.012)))
        sv = pts_in + pts_out
        nk = len(pts_in)
        sf = []
        for k in range(nk - 1):
            q = (k, k + 1, nk + k + 1, nk + k)
            sf.append(q if side > 0 else q[::-1])
        skirt_parts.append(mesh_object(f"WindSillSkirt_{side:+.0f}", sv, sf, exterior, mats["airframe"], smooth=True))

    raw_obj = join_meshes("FuselageIntact", [raw_obj] + skirt_parts, exterior)
    ensure_outward_normals(raw_obj)
    bpy.ops.object.select_all(action="DESELECT")
    raw_obj.select_set(True)
    bpy.context.view_layer.objects.active = raw_obj
    es = raw_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(40.0)
    bpy.ops.object.modifier_apply(modifier=es.name)
    set_part_tag(raw_obj, 0)

    def _cut_piece(name: str, keep_fn) -> bpy.types.Object:
        copy = raw_obj.copy()
        copy.data = raw_obj.data.copy()
        copy.name = name
        exterior.objects.link(copy)

        bm_c = bmesh.new()
        bm_c.from_mesh(copy.data)
        for cut_y in (FUSELAGE_CUT_FRONT_Y, FUSELAGE_CUT_REAR_Y):
            bmesh.ops.bisect_plane(
                bm_c,
                geom=bm_c.verts[:] + bm_c.edges[:] + bm_c.faces[:],
                plane_co=(0.0, cut_y, 0.0),
                plane_no=(0.0, 1.0, 0.0),
            )
        drop = [f for f in bm_c.faces if not keep_fn(f.calc_center_median().y)]
        if drop:
            bmesh.ops.delete(bm_c, geom=drop, context="FACES")
        bmesh.ops.delete(bm_c, geom=[v for v in bm_c.verts if not v.link_faces], context="VERTS")
        bm_c.to_mesh(copy.data)
        bm_c.free()
        copy.data.update()

        dt = copy.modifiers.new("FuseNormals", "DATA_TRANSFER")
        dt.object = raw_obj
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "NEAREST_POLYNOR"
        bpy.ops.object.select_all(action="DESELECT")
        copy.select_set(True)
        bpy.context.view_layer.objects.active = copy
        bpy.ops.object.modifier_apply(modifier=dt.name)
        set_part_tag(copy, 0)
        return copy

    f_front = _cut_piece("FuselageFront", lambda y: y >= FUSELAGE_CUT_FRONT_Y)
    f_center = _cut_piece("FuselageCenter", lambda y: FUSELAGE_CUT_REAR_Y <= y <= FUSELAGE_CUT_FRONT_Y)
    f_rear = _cut_piece("FuselageRear", lambda y: y <= FUSELAGE_CUT_REAR_Y)
    bpy.data.objects.remove(raw_obj, do_unlink=True)
    return f_front, f_center, f_rear


# ---------------------------------------------------------------------------
# Vertical Fin & Rudder (Exact Vertical Sternpost Bisection + Circular Nose)
# ---------------------------------------------------------------------------


def build_fin_and_rudder(
    buckets: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    hinge_y = -3.612
    verts, faces = merge_islands(buckets["fin_rudder"])
    fin_full = build_mesh_obj(
        "FinFullTmp", verts, faces, exterior, mats["airframe"],
        decimate_ratio=0.36, split_angle_deg=180.0, weld_dist=0.002,
    )

    def _split_part(name: str, keep_aft: bool) -> bpy.types.Object:
        dup = fin_full.copy()
        dup.data = fin_full.data.copy()
        dup.name = name
        exterior.objects.link(dup)
        bm = bmesh.new()
        bm.from_mesh(dup.data)
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=(0.0, hinge_y, 0.0),
            plane_no=(0.0, 1.0, 0.0),
        )
        drop = [f for f in bm.faces if (f.calc_center_median().y < hinge_y) != keep_aft]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        cut_edges = [
            e for e in bm.edges
            if e.is_boundary
            and abs(e.verts[0].co.y - hinge_y) < 0.006
            and abs(e.verts[1].co.y - hinge_y) < 0.006
        ]
        if len(cut_edges) >= 3:
            bmesh.ops.contextual_create(bm, geom=cut_edges)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bm.to_mesh(dup.data)
        bm.free()
        dup.data.update()
        bpy.ops.object.select_all(action="DESELECT")
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        es = dup.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(38.0)
        bpy.ops.object.modifier_apply(modifier=es.name)
        return dup

    fin_obj = _split_part("Fin", keep_aft=False)
    rud_surf = _split_part("RudderSurface", keep_aft=True)
    bpy.data.objects.remove(fin_full, do_unlink=True)

    # Smooth cylindrical hinge-nose fairing on Rudder so deflecting +-28 deg never opens a slit
    rud_nose = cylinder(
        "RudderHingeNose", (0.0, hinge_y, 0.67), 0.030, 1.32,
        exterior, mats["airframe"], axis=(0.0, 0.0, 1.0), vertices=14,
    )
    rud_surf = join_meshes("RudderSurface", [rud_surf, rud_nose], exterior)
    set_part_tag(fin_obj, 4)
    set_part_tag(rud_surf, 5)

    rud_pivot = Vector((0.0, hinge_y, 0.68))
    rud_empty = empty("Rudder", rud_pivot, exterior)
    repivot_and_parent(rud_surf, rud_pivot, rud_empty)

    # Tail navigation light mounted at rudder trailing edge
    tl_base = cylinder("NavLightTailBase", (0.0, -4.280, 0.48), 0.015, 0.024, exterior, mats["metal_strut"], axis=(0.0, 1.0, 0.0), vertices=10)
    tl_lens = cylinder("NavLightTailLens", (0.0, -4.294, 0.48), 0.013, 0.022, exterior, mats["tail_lens"], axis=(0.0, 1.0, 0.0), vertices=10)
    tl = join_meshes("NavLightTail", [tl_base, tl_lens], exterior)
    repivot_and_parent(tl, rud_pivot, rud_empty)

    return fin_obj, rud_empty


# ---------------------------------------------------------------------------
# Carved Soviet A-14 Inward-Retracting Main Wheel Wells + Stowed Covers
# ---------------------------------------------------------------------------


def build_wheel_wells(
    wings: list[bpy.types.Object],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Recessed Soviet A-14 steel-grey wheel bays + diagonal strut troughs under belly/wing roots."""
    well_hw: list[bpy.types.Object] = []
    bvh_w = make_bvh(wings)

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        # I-16 inward-retracting wheels stow close to centreline (|X|=0.42, Y=+0.50, R=0.33 m)
        cx, cy, rad = sign * 0.46, 0.48, 0.31
        zlo_c, zhi_c = _surface_z(bvh_w, sign * 0.72, cy, -0.56, -0.25)
        bay_roof_z = min(zhi_c - 0.030, zlo_c + 0.13)

        n_seg = 20
        liner_verts, liner_faces, roof_verts = [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _surface_z(bvh_w, max(0.60, abs(px)) * sign, py, -0.56, -0.25)
            z_bot = zlo + 0.005
            z_top = min(zhi - 0.030, max(z_bot + 0.025, zlo + 0.12))
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))

        for i in range(n_seg):
            ni = (i + 1) % n_seg
            a0, a1 = 2 * i, 2 * i + 1
            b0, b1 = 2 * ni, 2 * ni + 1
            liner_faces.append((a0, a1, b1, b0))

        roof_idx = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z))
        liner_verts.extend(roof_verts)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            liner_faces.append((roof_idx, roof_idx + 1 + ni, roof_idx + 1 + i))

        well_hw.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, exterior, mats["wheel_well"], smooth=True))

        # Structural ribs & manual retract cable drum/pulley detail inside well
        for rx_off in (-0.10, 0.0, 0.10):
            rx = cx + sign * rx_off
            well_hw.append(box(
                f"WellRib_{sfx}_{rx_off:+.2f}",
                (rx, cy, bay_roof_z - 0.020),
                (0.010, rad * 1.15, 0.018),
                exterior, mats["wheel_well_rib"],
            ))
        well_hw.append(cylinder_between(
            f"RetractCableGuide_{sfx}",
            (sign * 0.86, 0.46, bay_roof_z - 0.025),
            (sign * 0.44, 0.46, bay_roof_z - 0.015),
            0.008, exterior, mats["hydraulic_brass"], vertices=8,
        ))

    return well_hw


# ---------------------------------------------------------------------------
# Shvetsov M-63 9-Cylinder Radial, 9 Front Shutters & 9 Stub Exhaust Ports
# ---------------------------------------------------------------------------


def build_engine_and_cowl_details(
    buckets: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    hw_parts: list[bpy.types.Object] = []

    # 1. Iconic I-16 9 Front Radial Cowling Shutter Slots & Front Bezel Ring (static!)
    if buckets["cowl_shutters"]:
        sv, sf = merge_islands(buckets["cowl_shutters"])
        hw_parts.append(build_mesh_obj("CowlFrontShutters", sv, sf, exterior, mats["dark"], split_angle_deg=44.0))
    if buckets["cowl_bezel"]:
        bv, bf = merge_islands(buckets["cowl_bezel"])
        hw_parts.append(build_mesh_obj("CowlFrontBezel", bv, bf, exterior, mats["engine_iron"], split_angle_deg=44.0))

    # 2. Procedural 9-Cylinder Single-Row Shvetsov M-63 Radial Engine behind shutters
    hw_parts.append(cylinder(
        "M63Crankcase", (0.0, 1.18, THRUST_Z), 0.22, 0.36,
        exterior, mats["engine_grey"], axis=(0.0, 1.0, 0.0), vertices=18,
    ))
    hw_parts.append(cylinder(
        "M63RearBaffle", (0.0, 0.84, THRUST_Z), 0.58, 0.03,
        exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=24,
    ))
    ring_pts = [(0.25 * math.cos(math.tau * i / 18), 1.32, THRUST_Z + 0.25 * math.sin(math.tau * i / 18)) for i in range(19)]
    hw_parts.append(clean_tube("M63IgnitionRing", ring_pts, 0.011, exterior, mats["hydraulic_brass"], resolution=1))

    # 9 equally spaced cylinders (40 deg apart, top cylinder at 90 deg)
    for k in range(9):
        ang = math.radians(90.0 + k * 40.0)
        dx, dz = math.cos(ang), math.sin(ang)
        p_base = (0.20 * dx, 1.15, THRUST_Z + 0.20 * dz)
        p_head = (0.50 * dx, 1.15, THRUST_Z + 0.50 * dz)
        p_rocker = (0.54 * dx, 1.15, THRUST_Z + 0.54 * dz)
        hw_parts.append(cylinder_between(f"M63Cyl_{k}", p_base, p_head, 0.068, exterior, mats["engine_iron"], vertices=10))
        hw_parts.append(cylinder_between(f"M63Head_{k}", p_head, p_rocker, 0.058, exterior, mats["engine_grey"], vertices=10))
        for off_a in (-0.08, 0.08):
            px, pz = math.cos(ang + off_a), math.sin(ang + off_a)
            hw_parts.append(cylinder_between(
                f"M63Pushrod_{k}_{off_a:+.2f}",
                (0.22 * px, 1.22, THRUST_Z + 0.22 * pz),
                (0.50 * px, 1.21, THRUST_Z + 0.50 * pz),
                0.008, exterior, mats["metal_strut"], vertices=6,
            ))

    # 3. 9 Iconic Shvetsov M-63 Individual Stub Exhaust Ports around Rear Cowl Circumference
    # (Authentic I-16 Type 24: 4 stubs/side along flanks + 1 lower belly stub, swept aft 18 deg)
    exhaust_angles_deg = (50.0, 12.0, -24.0, -58.0, -90.0, -122.0, -156.0, 168.0, 130.0)
    for idx, deg in enumerate(exhaust_angles_deg):
        ang = math.radians(deg)
        dx, dz = math.cos(ang), math.sin(ang)
        r_in = 0.625
        r_out = 0.705
        p0 = (r_in * dx, 0.64, THRUST_Z + r_in * dz)
        p1 = (r_out * dx, 0.50, THRUST_Z + r_out * dz)
        p_bore = ((r_out + 0.004) * dx, 0.492, THRUST_Z + (r_out + 0.004) * dz)
        hw_parts.append(cylinder_between(f"M63ExhaustStub_{idx}", p0, p1, 0.026, exterior, mats["hot_steel"], vertices=10))
        hw_parts.append(cylinder_between(f"M63ExhaustBore_{idx}", p1, p_bore, 0.019, exterior, mats["exhaust_bore"], vertices=8))

    # 4. Recessed Oil-Cooler Scoop Throat under Lower Cowling
    hw_parts.append(box("OilCoolerThroat", (0.0, 1.04, -0.680), (0.175, 0.04, 0.052), exterior, mats["exhaust_bore"]))

    return hw_parts


# ---------------------------------------------------------------------------
# 2-Blade AV-1 Metal Propeller (2.300 m diameter) + Stubby Pointed Spinner
# ---------------------------------------------------------------------------


def build_propeller(
    buckets: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    prop_pivot = Vector((0.0, PROP_Y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)

    # 1. Stubby pointed I-16 Spinner (`airframe` tag 6)
    sp_v, sp_f = merge_islands(buckets["spinner"])
    sp_obj = build_mesh_obj(
        "SpinnerCone", sp_v, sp_f, exterior, mats["airframe"],
        decimate_ratio=0.42, split_angle_deg=48.0, weld_dist=0.001,
    )
    set_part_tag(sp_obj, 6)
    repivot_and_parent(sp_obj, prop_pivot, prop_empty)

    prop_root = cylinder(
        "PropellerRoot", prop_pivot, 0.140, 0.18,
        exterior, mats["dark"], axis=(0.0, 1.0, 0.0), vertices=16,
    )
    repivot_and_parent(prop_root, prop_pivot, prop_empty)

    # 2. 2-Blade AV-1 Propeller scaled radially to exact R = 1.150 m (2.300 m diameter!)
    pr_v, pr_f = merge_islands(buckets["prop_blades"])
    max_r_raw = max(math.hypot(v.x - prop_pivot.x, v.z - prop_pivot.z) for v in pr_v)
    r_scale = PROP_RADIUS / max(max_r_raw, 0.8)
    scaled_v = [
        Vector((
            prop_pivot.x + (v.x - prop_pivot.x) * r_scale,
            v.y,
            prop_pivot.z + (v.z - prop_pivot.z) * r_scale,
        ))
        for v in pr_v
    ]
    b_obj = build_mesh_obj(
        "PropellerBlades", scaled_v, pr_f, exterior, mats["prop_blade"],
        decimate_ratio=0.42, split_angle_deg=44.0, weld_dist=0.001,
    )

    # Plane-bisect both blades cleanly perpendicular to the blade axis so the tip band edge is razor-straight
    bm_cut = bmesh.new()
    bm_cut.from_mesh(b_obj.data)
    farthest = max(
        bm_cut.verts,
        key=lambda v: math.hypot(v.co.x - prop_pivot.x, v.co.z - prop_pivot.z),
    )
    axis_dx = farthest.co.x - prop_pivot.x
    axis_dz = farthest.co.z - prop_pivot.z
    axis_len = max(1e-6, math.hypot(axis_dx, axis_dz))
    ux, uz = axis_dx / axis_len, axis_dz / axis_len
    tip_r = PROP_RADIUS - 0.075
    for sgn in (-1.0, 1.0):
        bmesh.ops.bisect_plane(
            bm_cut,
            geom=bm_cut.verts[:] + bm_cut.edges[:] + bm_cut.faces[:],
            plane_co=(prop_pivot.x + sgn * tip_r * ux, prop_pivot.y, prop_pivot.z + sgn * tip_r * uz),
            plane_no=(ux, 0.0, uz),
        )
    bm_cut.to_mesh(b_obj.data)
    bm_cut.free()
    b_obj.data.update()

    t_obj = b_obj.copy()
    t_obj.data = b_obj.data.copy()
    t_obj.name = "PropellerBladesTips"
    exterior.objects.link(t_obj)
    t_obj.data.materials.clear()
    t_obj.data.materials.append(mats["prop_tip"])

    for obj_p, keep_tip in ((b_obj, False), (t_obj, True)):
        bm_b = bmesh.new()
        bm_b.from_mesh(obj_p.data)
        drop = []
        for f in bm_b.faces:
            c = f.calc_center_median()
            proj = abs((c.x - prop_pivot.x) * ux + (c.z - prop_pivot.z) * uz)
            if (proj >= tip_r) != keep_tip:
                drop.append(f)
        if drop:
            bmesh.ops.delete(bm_b, geom=drop, context="FACES")
        bmesh.ops.delete(bm_b, geom=[v for v in bm_b.verts if not v.link_faces], context="VERTS")
        bm_b.to_mesh(obj_p.data)
        bm_b.free()
        obj_p.data.update()

    repivot_and_parent(b_obj, prop_pivot, prop_empty)
    repivot_and_parent(t_obj, prop_pivot, prop_empty)

    return prop_empty, sp_obj


# ---------------------------------------------------------------------------
# Articulated Narrow-Track Inward-Retracting Main Gear & Fixed Tailwheel
# ---------------------------------------------------------------------------


def build_landing_gear(
    buckets: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    for sfx, side, sk in (("L", -1.0, "l"), ("R", +1.0, "r")):
        pivot = Vector((side * 0.855, 0.460, -0.455))
        gear_empty = empty(f"GearMain{sfx}", pivot, exterior)
        wheel_center = Vector((side * MAIN_WHEEL_POS[0], MAIN_WHEEL_POS[1], MAIN_WHEEL_POS[2]))

        # Upper strut + diagonal retract brace + drag brace (`GearAssemblyL/R`)
        upper_parts = []
        if buckets[f"gear_strut_{sk}"]:
            sv, sf = merge_islands(buckets[f"gear_strut_{sk}"])
            upper_parts.append(build_mesh_obj(f"GearStrut_{sfx}", sv, sf, exterior, mats["metal_strut"], split_angle_deg=44.0))
        else:
            upper_parts.append(cylinder_between(
                f"GearStrutFb_{sfx}", pivot, (side * 0.89, 0.50, -0.95), 0.042, exterior, mats["metal_strut"], vertices=12,
            ))
        upper_parts.append(clean_tube(
            f"BrakeLine_{sfx}",
            [(side * 0.85, 0.46, -0.52), (side * 0.90, 0.52, -0.96), (side * 0.92, 0.54, -1.28)],
            0.006, exterior, mats["dark"], resolution=1,
        ))
        assembly = join_meshes(f"GearAssembly{sfx}", upper_parts, exterior)
        repivot_and_parent(assembly, pivot, gear_empty)

        # Lower telescoping oleo piston + axle (`GearOleoL/R`)
        oleo_empty = empty(f"GearOleo{sfx}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        oleo_parts = []
        if buckets[f"gear_oleo_{sk}"]:
            ov, of = merge_islands(buckets[f"gear_oleo_{sk}"])
            oleo_parts.append(build_mesh_obj(f"OleoLower_{sfx}", ov, of, exterior, mats["chrome"], split_angle_deg=45.0))
        else:
            oleo_parts.append(cylinder_between(
                f"OleoFb_{sfx}", (side * 0.89, 0.52, -0.92), (side * 0.92, 0.54, -1.33), 0.032, exterior, mats["chrome"], vertices=12,
            ))
        oleo_mesh = join_meshes(f"GearOleoPiston{sfx}", oleo_parts, exterior)
        repivot_and_parent(oleo_mesh, wheel_center, oleo_empty)

        # Concentric circular main wheel tyre + VVS green hub (`GearWheelL/R`) seated at Z_bot = -1.669 m!
        wheel_empty = empty(f"GearWheel{sfx}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)

        tv, tf = merge_islands(buckets[f"gear_tyre_{sk}"])
        tc = Vector((
            0.5 * (min(v.x for v in tv) + max(v.x for v in tv)),
            0.5 * (min(v.y for v in tv) + max(v.y for v in tv)),
            0.5 * (min(v.z for v in tv) + max(v.z for v in tv)),
        ))
        r_raw = max(0.05, 0.5 * (max(v.z for v in tv) - min(v.z for v in tv)))
        w_raw = max(0.05, max(v.x for v in tv) - min(v.x for v in tv))
        sx_w = MAIN_WHEEL_WIDTH / w_raw
        sr_w = MAIN_WHEEL_RADIUS / r_raw
        tyre_verts = [
            Vector(((v.x - tc.x) * sx_w + wheel_center.x, (v.y - tc.y) * sr_w + wheel_center.y, (v.z - tc.z) * sr_w + wheel_center.z))
            for v in tv
        ]
        tyre_obj = build_mesh_obj(
            f"GearTyre_{sfx}", tyre_verts, tf, exterior, mats["tyre"],
            decimate_ratio=0.40, split_angle_deg=54.0,
        )
        hv, hf = merge_islands(buckets[f"gear_hub_{sk}"])
        hub_verts = [
            Vector(((v.x - tc.x) * sx_w + wheel_center.x, (v.y - tc.y) * sr_w + wheel_center.y, (v.z - tc.z) * sr_w + wheel_center.z))
            for v in hv
        ]
        hub_obj = build_mesh_obj(f"GearHub_{sfx}", hub_verts, hf, exterior, mats["metal_hub"], split_angle_deg=45.0)
        wheel_mesh = join_meshes(f"GearTyreHub{sfx}", [tyre_obj, hub_obj], exterior)
        repivot_and_parent(wheel_mesh, wheel_center, wheel_empty)

        # Painted AMT-7 outer oval wheel-cover door (`GearDoorsL/R`, tag 7)
        if buckets[f"gear_door_{sk}"]:
            dv, df = merge_islands(buckets[f"gear_door_{sk}"])
            door_obj = build_mesh_obj(f"GearDoors{sfx}", dv, df, exterior, mats["airframe"], split_angle_deg=38.0)
        else:
            door_obj = box(f"GearDoors{sfx}", (side * 1.07, 0.52, -1.20), (0.014, 0.68, 0.88), exterior, mats["airframe"])
        set_part_tag(door_obj, 7)
        repivot_and_parent(door_obj, pivot, gear_empty)

        # Flush stowed bay cover (`GearStowedL/R`, shown at gear <= 0.04 in flight!)
        stowed = cylinder(
            f"GearStowed{sfx}", (side * 0.46, 0.48, -0.562), 0.318, 0.018,
            exterior, mats["airframe"], axis=(0.0, 0.0, 1.0), vertices=22,
        )
        set_part_tag(stowed, 7)

    # Fixed Non-Retractable Tailwheel (`GearTail` -> `GearAssemblyTail` + `GearWheelTail`)
    tail_pivot = Vector((0.0, -3.720, -0.220))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tail_wheel_center = Vector(TAIL_WHEEL_POS)

    if buckets["tail_fork"]:
        fv, ff = merge_islands(buckets["tail_fork"])
        tail_fork = build_mesh_obj("GearAssemblyTail", fv, ff, exterior, mats["metal_strut"], split_angle_deg=44.0)
    else:
        tail_fork = cylinder_between("GearAssemblyTail", tail_pivot, tail_wheel_center, 0.018, exterior, mats["metal_strut"], vertices=10)
    repivot_and_parent(tail_fork, tail_pivot, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)

    twv, twf = merge_islands(buckets["tail_tyre"])
    twc = Vector((
        0.5 * (min(v.x for v in twv) + max(v.x for v in twv)),
        0.5 * (min(v.y for v in twv) + max(v.y for v in twv)),
        0.5 * (min(v.z for v in twv) + max(v.z for v in twv)),
    ))
    tr_raw = max(0.02, 0.5 * (max(v.z for v in twv) - min(v.z for v in twv)))
    tw_raw = max(0.02, max(v.x for v in twv) - min(v.x for v in twv))
    tsx = TAIL_WHEEL_WIDTH / tw_raw
    tsr = TAIL_WHEEL_RADIUS / tr_raw
    tw_verts = [
        Vector(((v.x - twc.x) * tsx + tail_wheel_center.x, (v.y - twc.y) * tsr + tail_wheel_center.y, (v.z - twc.z) * tsr + tail_wheel_center.z))
        for v in twv
    ]
    tw_obj = build_mesh_obj("TailTyre", tw_verts, twf, exterior, mats["tyre"], decimate_ratio=0.35, split_angle_deg=54.0)
    thv, thf = merge_islands(buckets["tail_hub"])
    th_verts = [
        Vector(((v.x - twc.x) * tsx + tail_wheel_center.x, (v.y - twc.y) * tsr + tail_wheel_center.y, (v.z - twc.z) * tsr + tail_wheel_center.z))
        for v in thv
    ]
    th_obj = build_mesh_obj("TailHub", th_verts, thf, exterior, mats["metal_hub"], split_angle_deg=45.0)
    tail_wheel_mesh = join_meshes("GearTyreHubTail", [tw_obj, th_obj], exterior)
    repivot_and_parent(tail_wheel_mesh, tail_wheel_center, tail_wheel_empty)


# ---------------------------------------------------------------------------
# Open-Cockpit Wrap-Around Windscreen + Leather Coaming + VVS Legacy Pilot
# ---------------------------------------------------------------------------


def _open_grid_mesh(name: str, rings: list[list[tuple[float, float, float]]], exterior, mat, smooth: bool = True) -> bpy.types.Object:
    """Single-surface outward-normal open windscreen shell (never double-walled!)."""
    n_c = len(rings[0])
    verts = [v for r in rings for v in r]
    faces = []
    for i in range(len(rings) - 1):
        for j in range(n_c - 1):
            a = i * n_c + j
            b = (i + 1) * n_c + j
            c = (i + 1) * n_c + j + 1
            d = i * n_c + j + 1
            faces.append((a, b, c, d))
    obj = mesh_object(name, verts, faces, exterior, mat, smooth=smooth, split_angle_deg=52.0)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    ctr = Vector((0.0, -1.15, 0.50))
    flipped = 0
    for f in bm.faces:
        if f.normal.dot(f.calc_center_median() - ctr) < 0.0:
            f.normal_flip()
            flipped += 1
    if flipped:
        bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def build_open_cockpit_windscreen_and_legacy(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build authentic I-16 open-cockpit wrap windscreen (`Canopy` + `WindscreenFrame`),
    padded brown leather coaming + headrest (kept in `ExteriorHardware`), and exterior-only
    `CanopyFrameLegacy` (VVS pilot in shlemofon & goggles, PAK-1 sight, open tub).
    """
    count = 33
    # 1. Single-surface open-cockpit wrap-around Plexiglas windscreen (`Canopy`)
    ws_ys = [WS_AFT_Y + (WS_FOOT_Y - WS_AFT_Y) * i / 14.0 for i in range(15)]
    ws_rings = [windscreen_ring(y, count=count, inflate=0.0, flatten_front=True) for y in ws_ys]
    _open_grid_mesh("Canopy", ws_rings, exterior, mats["glass"], smooth=True)

    # 2. Fixed Windscreen Framing (`WindscreenFrame`: front foot rim, middle bow, aft wrap bow, mullions, sill rails)
    ws_frame_parts = [
        clean_tube("WindAftArch", windscreen_ring(WS_AFT_Y + 0.004, count=33, inflate=0.004), 0.012, exterior, mats["frame_amt4"], resolution=1),
        clean_tube("WindMidArch", windscreen_ring(WS_MID_Y, count=33, inflate=0.004), 0.013, exterior, mats["frame_amt4"], resolution=1),
        clean_tube("WindFootArch", windscreen_ring(WS_FOOT_Y + 0.003, count=25, inflate=0.004), 0.012, exterior, mats["frame_amt4"], resolution=1),
        cylinder_between(
            "WindTopHeader",
            (-ARMOUR_HW_TOP, ARMOUR_Y_TOP + 0.003, ARMOUR_Z_TOP + 0.005),
            (+ARMOUR_HW_TOP, ARMOUR_Y_TOP + 0.003, ARMOUR_Z_TOP + 0.005),
            0.011, exterior, mats["frame_amt4"], vertices=8,
        ),
    ]
    for side in (-1.0, 1.0):
        ws_frame_parts.append(cylinder_between(
            f"WindMullion_{side:+.0f}",
            (side * ARMOUR_HW_BOT, ARMOUR_Y_BOT + 0.003, ARMOUR_Z_BOT + 0.003),
            (side * ARMOUR_HW_TOP, ARMOUR_Y_TOP + 0.003, ARMOUR_Z_TOP + 0.005),
            0.011, exterior, mats["frame_amt4"], vertices=8,
        ))
        idx_s = 0 if side > 0 else 32
        sill_pts = [windscreen_ring(y, count=33, inflate=0.004)[idx_s] for y in ws_ys[::2]]
        ws_frame_parts.append(clean_tube(f"WindSillRail_{side:+.0f}", sill_pts, 0.011, exterior, mats["frame_amt4"], resolution=1))
    join_meshes("WindscreenFrame", ws_frame_parts, exterior)

    # 3. Iconic Padded Brown Leather Open-Cockpit Coaming Rim & Pilot Headrest Cushion
    coam_hw: list[bpy.types.Object] = []
    # U-shaped padded leather coaming wrapping around the open cockpit sill (port -> aft -> stbd)
    coam_pts = []
    for k in range(25):
        ang = math.pi * (-0.05 + 1.10 * k / 24.0)  # wraps cleanly from aft windscreen sill around rear opening
        cx = 0.240 * math.cos(ang)
        cy = WS_AFT_Y - 0.35 * math.sin(ang)
        cz = 0.545 + 0.045 * max(0.0, math.sin(ang))
        coam_pts.append((cx, cy, cz))
    coam_hw.append(clean_tube("CockpitLeatherCoaming", coam_pts, 0.024, exterior, mats["leather"], resolution=1))

    # Padded leather headrest cushion on forward face of the dorsal turtledeck
    coam_hw.append(box(
        "PilotHeadrestPad", (0.0, -1.535, 0.720), (0.175, 0.065, 0.145),
        exterior, mats["leather"], rotation=(math.radians(-10.0), 0.0, 0.0),
    ))

    # 4. Exterior-Only `CanopyFrameLegacy`: open tub, PAK-1 sight, stick & VVS pilot in shlemofon
    legacy = empty("CanopyFrameLegacy", (0.0, 0.0, 0.0), exterior)
    tub_parts = [
        box("ExtTubFloor", (0.0, -1.22, -0.34), (0.48, 0.86, 0.03), exterior, mats["interior"]),
        box("ExtTubWallL", (-0.27, -1.22, 0.08), (0.03, 0.84, 0.78), exterior, mats["plywood"]),
        box("ExtTubWallR", (+0.27, -1.22, 0.08), (0.03, 0.84, 0.78), exterior, mats["plywood"]),
        box("ExtTubFront", (0.0, -0.82, 0.12), (0.50, 0.04, 0.84), exterior, mats["interior"]),
        box("ExtTubRear", (0.0, -1.56, 0.16), (0.48, 0.04, 0.86), exterior, mats["interior"]),
        box("ExtInstPanel", (0.0, -0.92, 0.42), (0.42, 0.035, 0.28), exterior, mats["cockpit_dark"]),
        box("ExtPAK1Body", (0.0, -1.00, 0.68), (0.065, 0.11, 0.050), exterior, mats["cockpit_dark"]),
        box("ExtPAK1Glass", (0.0, -1.04, 0.755), (0.072, 0.008, 0.066), exterior, mats["glass"], rotation=(math.radians(-45.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, -1.10, -0.30), (0.0, -1.12, 0.36), 0.015, exterior, mats["cockpit_dark"], vertices=8),
    ]
    # Seated 1941 VVS Pilot (open cockpit: brown leather shlemofon helmet, goggles, khaki tunic)
    py = -1.39
    sz = 0.24
    pilot_parts = [
        box("ExtPilotTorso", (0.0, py - 0.02, sz + 0.18), (0.31, 0.17, 0.30), exterior, mats["pilot_tunic"], rotation=(math.radians(-10.0), 0.0, 0.0)),
        cylinder_between("ExtPilotArmL", (-0.16, py - 0.01, sz + 0.26), (-0.20, py + 0.22, sz + 0.14), 0.044, exterior, mats["pilot_tunic"], vertices=10),
        cylinder_between("ExtPilotArmR", (+0.16, py - 0.01, sz + 0.26), (+0.05, py + 0.24, sz + 0.14), 0.044, exterior, mats["pilot_tunic"], vertices=10),
        cylinder("ExtPilotNeck", (0.0, py - 0.01, sz + 0.37), 0.050, 0.07, exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=12),
        cylinder("ExtPilotFace", (0.0, py + 0.015, sz + 0.455), 0.072, 0.100, exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=14),
        box("ExtPilotGoggles", (0.0, py + 0.092, sz + 0.485), (0.098, 0.022, 0.034), exterior, mats["cockpit_dark"]),
    ]
    head_rings = [
        [(rx * math.cos(a), py + 0.005 + ry * math.sin(a), sz + dz) for a in (math.tau * i / 14 for i in range(14))]
        for dz, rx, ry in (
            (0.400, 0.058, 0.068),
            (0.455, 0.086, 0.095),
            (0.510, 0.080, 0.088),
            (0.546, 0.038, 0.044),
        )
    ]
    pilot_parts.append(loft("ExtPilotShlemofon", head_rings, exterior, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    legacy_joined = join_meshes("ExtCanopyAndPilot", tub_parts + pilot_parts, exterior)
    parent_keep(legacy_joined, legacy)

    return coam_hw


def build_fallback_cockpit(cockpit: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Minimal fallback `CockpitInterior` + 7 `Needle*` contract nodes."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    parts = [
        box("FallbackFloor", (0.0, -1.22, -0.34), (0.48, 0.84, 0.03), cockpit, mats["interior"]),
        box("FallbackPanel", (0.0, -0.92, 0.42), (0.42, 0.035, 0.28), cockpit, mats["cockpit_dark"]),
        box("FallbackSeat", (0.0, -1.42, 0.24), (0.34, 0.28, 0.36), cockpit, mats["interior"]),
    ]
    static_mesh = join_meshes("CockpitStatic", parts, cockpit)
    parent_keep(static_mesh, root)

    needle_names = (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
        "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
    )
    for idx, name in enumerate(needle_names):
        x = (-1.5 + (idx % 4)) * 0.085
        z = 0.50 - (idx // 4) * 0.095
        n_obj = gauge_needle(name, (x, -0.94, z), 0.028, cockpit, mats["needle"])
        parent_keep(n_obj, root)


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baking (Position, Normal, PartTag)
# ---------------------------------------------------------------------------


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT."""
    import numpy as np

    collection = objects[0].users_collection[0]
    copies = []
    for obj in objects:
        airframe_slots = {i for i, m in enumerate(obj.data.materials) if m and m.name == "airframe"}
        if not airframe_slots:
            continue
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.parent = None
        copy.matrix_world = obj.matrix_world.copy()
        copy.hide_render = False
        collection.objects.link(copy)

        while len(copy.data.uv_layers) > 1:
            copy.data.uv_layers.remove(copy.data.uv_layers[-1])
        if copy.data.uv_layers:
            copy.data.uv_layers[0].name = "UVMap"

        bm = bmesh.new()
        bm.from_mesh(copy.data)
        drop = [f for f in bm.faces if f.material_index not in airframe_slots]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(copy.data)
        bm.free()

        if not copy.data.color_attributes.get("part_tag"):
            set_part_tag(copy, 1)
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
    scene.render.bake.margin = 14
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.use_clear = True

    hidden_state = [(o, o.hide_render) for o in bpy.data.objects if o is not proxy]
    for o, _ in hidden_state:
        o.hide_render = True
    proxy.hide_render = False

    def run_emit_bake(mat_name: str, setup_fn, out_npy: str, channels: int = 3):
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
        print(f"[i16] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (20.0, 20.0, 20.0)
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

    for o, prev in hidden_state:
        o.hide_render = prev
    bpy.data.objects.remove(proxy, do_unlink=True)
    scene.render.engine = prev_engine


# ---------------------------------------------------------------------------
# Main Build Pipeline
# ---------------------------------------------------------------------------


def _smooth(a: float, b: float, v: float) -> float:
    t = max(0.0, min(1.0, (v - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def _pl_interp(table: list[tuple[float, float]], x: float) -> float:
    if x <= table[0][0]:
        return table[0][1]
    if x >= table[-1][0]:
        return table[-1][1]
    for (x0, y0), (x1, y1) in zip(table, table[1:]):
        if x0 <= x <= x1:
            t = (x - x0) / max(1e-9, x1 - x0)
            s = t * t * (3.0 - 2.0 * t)
            return y0 + (y1 - y0) * s
    return table[-1][1]


def reshape_i16_buckets(buckets: dict[str, list[dict]]) -> None:
    """Spec 0140 outline corrections against calibrated MAM Type 24 (D800/D200), Flying Heritage & FM 30-34:
    1. Lift forward upper cowling deck behind M-63 cowl to meet windscreen foot at z=0.640 m (y=-0.70).
    2. Raise bloated lower belly & rear fuselage underside flush with wing centre section & MAM contour.
    3. Narrow overly bloated rear fuselage Karman taper (y=-1.75..-3.75) to FM 30-34 planform (0.386 m at y=-2.30).
    4. Soften high fin-root dorsal toe at y=-2.80 & round upper fin/rudder TE crown (+2.2 cm height, +5.5% upper chord).
    5. Scale horizontal tailplane outboard half-span to published 1.725 m (3.45 m span).
    """
    deck_dz = [
        (-1.25, 0.000), (-1.00, 0.025), (-0.70, 0.056), (-0.55, 0.060),
        (-0.20, 0.067), (0.15, 0.068), (0.50, 0.046), (0.85, 0.018), (1.15, 0.000),
    ]
    belly_dz = [
        (-4.25, 0.104), (-4.08, 0.104), (-3.80, 0.102), (-3.50, 0.096), (-3.15, 0.093),
        (-2.60, 0.132), (-2.05, 0.154), (-1.50, 0.135), (-1.10, 0.130), (-0.60, 0.133),
        (0.00, 0.114), (0.32, 0.045), (0.55, 0.000),
    ]
    # Approximate upper spine / fade-out Z ceiling for belly lift along fuselage length
    belly_z_top = [
        (-4.25, 0.08), (-3.80, 0.26), (-3.20, 0.48), (-2.40, 0.55), (-1.50, 0.12), (0.60, 0.12),
    ]
    belly_z_bot = [
        (-4.25, -0.14), (-3.80, -0.21), (-3.15, -0.37), (-2.60, -0.49), (-2.05, -0.57),
        (-1.50, -0.63), (0.00, -0.67), (0.60, -0.69),
    ]
    rear_x_scale = [
        (-3.85, 1.000), (-3.55, 0.940), (-3.15, 0.860), (-2.70, 0.810),
        (-2.30, 0.790), (-1.95, 0.880), (-1.65, 1.000),
    ]

    for isl in buckets["fuselage"]:
        new_v = []
        for v in isl["verts"]:
            x, y, z = v.x, v.y, v.z
            # 1. Forward upper deck lift
            if -1.25 < y < 1.15 and z > 0.10:
                wz_top = _smooth(0.10, 0.45, z)
                z += _pl_interp(deck_dz, y) * wz_top
            # 2. Belly lift (uses local vertical fraction so thin tailcone lifts cleanly too)
            if y < 0.55:
                zt = _pl_interp(belly_z_top, y)
                zb = _pl_interp(belly_z_bot, y)
                if z < zt:
                    u_b = max(0.0, min(1.0, (zt - z) / max(0.08, zt - zb)))
                    wz_bot = u_b * u_b * (3.0 - 2.0 * u_b)
                    z += _pl_interp(belly_dz, y) * wz_bot
            # 3. Rear fuselage half-width taper
            if -3.85 < y < -1.65:
                x *= _pl_interp(rear_x_scale, y)
            new_v.append(Vector((x, y, z)))
        isl["verts"] = new_v

    # 4. Vertical fin & rudder crown + fin-root toe polish (keeps hinge_y = -3.612 vertical!)
    hinge_y = -3.612
    for isl in buckets["fin_rudder"]:
        new_v = []
        for v in isl["verts"]:
            x, y, z = v.x, v.y, v.z
            # Lower overly proud fin-root dorsal toe around y=-2.80
            if y > -3.02 and z < 0.82:
                w_toe = _smooth(-3.02, -2.82, y) * (1.0 - _smooth(0.68, 0.82, z))
                z -= 0.044 * w_toe
            # Lift upper crown slightly & round upper rudder TE aftward around vertical hinge_y
            dz_tip = 0.022 * _smooth(0.72, 1.38, z)
            z += dz_tip
            if y < hinge_y and z > 0.65:
                scale_aft = 1.0 + 0.060 * _smooth(0.65, 1.15, z)
                y = hinge_y + (y - hinge_y) * scale_aft
            new_v.append(Vector((x, y, z)))
        isl["verts"] = new_v

    # 5. Horizontal tailplane half-span -> 1.723 m (keeps root inside fuselage at |x|<=0.12 fixed) & +18 mm z alignment
    tp_scale = (1.723 - 0.120) / (1.6773 - 0.120)
    for key, sgn in (("tailplane_l", -1.0), ("tailplane_r", 1.0)):
        for isl in buckets[key]:
            new_v = []
            for v in isl["verts"]:
                ax = abs(v.x)
                nx = sgn * (0.120 + (ax - 0.120) * tp_scale) if ax > 0.120 else v.x
                new_v.append(Vector((nx, v.y, v.z + 0.018)))
            isl["verts"] = new_v


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"
    scratch_glb = os.environ.get("AIRCRAFT_SCRATCH_GLB", "")
    root = Path(__file__).resolve().parents[2]
    model_dir = root / "game" / "assets" / "aircraft" / ID / "model"
    source_dir = root / "art" / "aircraft" / ID
    texture_dir = model_dir / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    # 1. Extract verified CC0 1.0 mgg8 Polikarpov I-16 meshes (strip all materials/textures/UVs/decals/junk)
    buckets = extract_mgg8_i16(SRC_GLB)
    reshape_i16_buckets(buckets)

    # 2. Clean Iron Skies scene
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(str(texture_dir))

    # --- Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`) ---
    build_and_slice_fuselage(buckets, mats, exterior)

    # --- Main Wings + Exact Plane-Bisected Zero-Pivot Ailerons & Flaps ---
    wl_v, wl_f = merge_islands(buckets["wing_l"])
    wr_v, wr_f = merge_islands(buckets["wing_r"])
    wing_l = build_mesh_obj(
        "WingL", wl_v, wl_f, exterior, mats["airframe"],
        decimate_ratio=0.34, split_angle_deg=180.0, weld_dist=0.0025,
    )
    wing_r = build_mesh_obj(
        "WingR", wr_v, wr_f, exterior, mats["airframe"],
        decimate_ratio=0.34, split_angle_deg=180.0, weld_dist=0.0025,
    )
    env_l = wing_l.copy()
    env_l.data = wing_l.data.copy()
    env_r = wing_r.copy()
    env_r.data = wing_r.data.copy()
    exterior.objects.link(env_l)
    exterior.objects.link(env_r)

    cove_objs: list[bpy.types.Object] = []

    # Iconic I-16 long-span outboard ailerons/flaperons (`|X| = 1.760..4.080 m`, straight hinge Y=-0.640..-0.340)
    ail_l_res = rebuild_trailing_surface(
        "AileronL", -1.0, 1.760, 4.080, -0.640, -0.340,
        static_objs=[wing_l], envelope_objs=[env_l],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=18, n_chord=10,
        nose_scale=0.95, line_is_axis=False, envelope_min_nz=0.30,
    )
    ail_r_res = rebuild_trailing_surface(
        "AileronR", +1.0, 1.760, 4.080, -0.640, -0.340,
        static_objs=[wing_r], envelope_objs=[env_r],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=18, n_chord=10,
        nose_scale=0.95, line_is_axis=False, envelope_min_nz=0.30,
    )
    set_part_tag(ail_l_res.obj, 5)
    set_part_tag(ail_r_res.obj, 5)
    set_part_tag(ail_l_res.cove, 1)
    set_part_tag(ail_r_res.cove, 1)
    cove_objs.extend([ail_l_res.cove, ail_r_res.cove])

    # Inboard split landing flaps (`|X| = 0.880..1.720 m`, straight hinge Y=-0.760..-0.645)
    flp_l_res = rebuild_trailing_surface(
        "FlapL", -1.0, 0.880, 1.720, -0.760, -0.645,
        static_objs=[wing_l], envelope_objs=[env_l],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=14, n_chord=10,
        nose_scale=0.94, line_is_axis=False, envelope_min_nz=0.30,
    )
    flp_r_res = rebuild_trailing_surface(
        "FlapR", +1.0, 0.880, 1.720, -0.760, -0.645,
        static_objs=[wing_r], envelope_objs=[env_r],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=14, n_chord=10,
        nose_scale=0.94, line_is_axis=False, envelope_min_nz=0.30,
    )
    set_part_tag(flp_l_res.obj, 8)
    set_part_tag(flp_r_res.obj, 8)
    set_part_tag(flp_l_res.cove, 1)
    set_part_tag(flp_r_res.cove, 1)
    cove_objs.extend([flp_l_res.cove, flp_r_res.cove])

    bpy.data.objects.remove(env_l, do_unlink=True)
    bpy.data.objects.remove(env_r, do_unlink=True)

    for w in (wing_l, wing_r):
        bpy.ops.object.select_all(action="DESELECT")
        w.select_set(True)
        bpy.context.view_layer.objects.active = w
        es = w.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(38.0)
        bpy.ops.object.modifier_apply(modifier=es.name)
        set_part_tag(w, 1)

    well_hw = build_wheel_wells([wing_l, wing_r], mats, exterior)

    # --- Horizontal Tailplanes + Exact Plane-Bisected Zero-Pivot Elevators ---
    tpl_v, tpl_f = merge_islands(buckets["tailplane_l"])
    tpr_v, tpr_f = merge_islands(buckets["tailplane_r"])
    tp_l = build_mesh_obj(
        "TailplaneL", tpl_v, tpl_f, exterior, mats["airframe"],
        decimate_ratio=0.36, split_angle_deg=180.0, weld_dist=0.002,
    )
    tp_r = build_mesh_obj(
        "TailplaneR", tpr_v, tpr_f, exterior, mats["airframe"],
        decimate_ratio=0.36, split_angle_deg=180.0, weld_dist=0.002,
    )
    env_tpl = tp_l.copy()
    env_tpl.data = tp_l.data.copy()
    env_tpr = tp_r.copy()
    env_tpr.data = tp_r.data.copy()
    exterior.objects.link(env_tpl)
    exterior.objects.link(env_tpr)

    elev_l_res = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.215, 1.584, -3.760, -3.812,
        static_objs=[tp_l], envelope_objs=[env_tpl],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.010, n_span=15, n_chord=8,
        nose_scale=0.95, line_is_axis=False, envelope_min_nz=0.30,
    )
    elev_r_res = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.215, 1.584, -3.760, -3.812,
        static_objs=[tp_r], envelope_objs=[env_tpr],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.010, n_span=15, n_chord=8,
        nose_scale=0.95, line_is_axis=False, envelope_min_nz=0.30,
    )
    bpy.data.objects.remove(env_tpl, do_unlink=True)
    bpy.data.objects.remove(env_tpr, do_unlink=True)
    set_part_tag(elev_l_res.obj, 5)
    set_part_tag(elev_r_res.obj, 5)
    set_part_tag(elev_l_res.cove, 3)
    set_part_tag(elev_r_res.cove, 3)
    cove_objs.extend([elev_l_res.cove, elev_r_res.cove])

    for tp in (tp_l, tp_r):
        bpy.ops.object.select_all(action="DESELECT")
        tp.select_set(True)
        bpy.context.view_layer.objects.active = tp
        es = tp.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(38.0)
        bpy.ops.object.modifier_apply(modifier=es.name)
        set_part_tag(tp, 3)

    print(
        f"[i16] HINGES Godot Left: "
        f"AileronL={godot_axis(ail_l_res.axis)} piv={tuple(round(v, 4) for v in ail_l_res.pivot)} | "
        f"FlapL={godot_axis(flp_l_res.axis)} piv={tuple(round(v, 4) for v in flp_l_res.pivot)} | "
        f"ElevatorL={godot_axis(elev_l_res.axis)} piv={tuple(round(v, 4) for v in elev_l_res.pivot)}"
    )

    # --- Vertical Fin & Rudder ---
    fin_obj, _ = build_fin_and_rudder(buckets, mats, exterior)

    # --- Shvetsov M-63 9-Cylinder Radial Engine, 9 Shutters & 9 Stub Exhaust Ports ---
    cowl_hw = build_engine_and_cowl_details(buckets, mats, exterior)

    # --- 2-Blade 2.30 m AV-1 Propeller + Spinner ---
    build_propeller(buckets, mats, exterior)

    # --- 2x Wing 20 mm ShVAK Barrels, 2x Cowl 7.62 mm ShKAS Troughs, Pitot & Wingtip Nav Lights ---
    extra_hw: list[bpy.types.Object] = []
    for side in (-1.0, 1.0):
        # 20 mm ShVAK wing cannon fairing + protruding gun barrel + bore
        sx, sy, sz = side * SHVAK_MUZZLE_STBD[0], SHVAK_MUZZLE_STBD[1], SHVAK_MUZZLE_STBD[2]
        extra_hw.append(cylinder_between(
            f"ShVAKFairing_{side:+.0f}", (sx, sy - 0.30, sz), (sx, sy - 0.14, sz),
            0.030, exterior, mats["frame_amt4"], vertices=12,
        ))
        extra_hw.append(cylinder_between(
            f"ShVAKBarrel_{side:+.0f}", (sx, sy - 0.16, sz), (sx, sy, sz),
            0.017, exterior, mats["gun_metal"], vertices=12,
        ))
        extra_hw.append(cylinder(
            f"ShVAKBore_{side:+.0f}", (sx, sy + 0.002, sz), 0.011, 0.014,
            exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=10,
        ))
        # 7.62 mm ShKAS upper-cowl recessed trough + blast tube + muzzle bore
        kx, ky, kz = side * SHKAS_MUZZLE_STBD[0], SHKAS_MUZZLE_STBD[1], SHKAS_MUZZLE_STBD[2]
        extra_hw.append(box(
            f"ShKASTrough_{side:+.0f}", (kx, ky - 0.16, kz - 0.008), (0.044, 0.38, 0.022),
            exterior, mats["exhaust_bore"],
        ))
        extra_hw.append(cylinder_between(
            f"ShKASBarrel_{side:+.0f}", (kx, ky - 0.32, kz), (kx, ky, kz),
            0.011, exterior, mats["gun_metal"], vertices=10,
        ))
        extra_hw.append(cylinder(
            f"ShKASBore_{side:+.0f}", (kx, ky + 0.002, kz), 0.006, 0.010,
            exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=8,
        ))

    # Starboard wing pitot tube
    if buckets["pitot"]:
        pv, pf = merge_islands(buckets["pitot"])
        extra_hw.append(build_mesh_obj("PitotTube", pv, pf, exterior, mats["chrome"], split_angle_deg=44.0))
    else:
        extra_hw.append(cylinder_between("PitotTube", (2.65, 0.59, -0.35), (2.65, 1.04, -0.35), 0.010, exterior, mats["chrome"], vertices=10))

    # Wingtip navigation lights: half out of the tip cap, which is solid from outside
    extra_hw.append(cylinder("NavLightL", (-4.494, -0.02, -0.32), 0.018, 0.036, exterior, mats["port_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    extra_hw.append(cylinder("NavLightR", (+4.494, -0.02, -0.32), 0.018, 0.036, exterior, mats["starboard_lens"], axis=(0.0, 1.0, 0.0), vertices=10))

    # --- Open-Cockpit Wrap Windscreen, Leather Coaming/Headrest, Legacy Pilot & Fallback Cockpit ---
    coam_hw = build_open_cockpit_windscreen_and_legacy(mats, exterior)
    build_fallback_cockpit(cockpit, mats)

    # --- Consolidate Static Airframe & Hardware ---
    ext_static = join_meshes("ExteriorStatic", [wing_l, wing_r, tp_l, tp_r, fin_obj] + cove_objs, exterior)
    ext_hw = join_meshes("ExteriorHardware", well_hw + cowl_hw + extra_hw + coam_hw, exterior)
    for o in (ext_static, ext_hw):
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # --- Articulated Narrow-Track Main & Fixed Tail Undercarriage ---
    build_landing_gear(buckets, mats, exterior)

    # --- Contract Empties ---
    empty("DamageSmokeAnchor", (0.0, 0.95, 0.02), exterior)

    # 3. Unified `UVMap` 4K non-overlapping UV atlas for all `airframe` meshes + UVs for hardware
    painted = textured_objects(collection_objects(exterior), "airframe")
    for obj in painted:
        while len(obj.data.uv_layers) > 1:
            obj.data.uv_layers.remove(obj.data.uv_layers[-1])
        if obj.data.uv_layers:
            obj.data.uv_layers[0].name = "UVMap"
        else:
            obj.data.uv_layers.new(name="UVMap")
    if not fast:
        atlas_unwrap(painted, margin=0.0045)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K Cycles AO + 4K world geometry buffers, then synthesize 4K VVS PBR maps
    ao_path = str(texture_dir / "i16_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/i16/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_i16_skin.py"),
                cache_dir,
                str(texture_dir),
            ],
            check=True,
        )

    if os.path.exists(ao_path):
        attach_occlusion(mats["airframe"], ao_path)
    for img in list(bpy.data.images):
        if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
            try:
                img.unpack(method="REMOVE")
            except RuntimeError:
                pass
            img.reload()
            img.pack()

    for obj in collection_objects(exterior):
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    # 5. Scene metadata, save .blend, and export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Polikarpov I-16 Type 24"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Polikarpov I-16 Type 24 (1941-42 VVS White 11, AII Green/AMT-4 over AII Light Blue/AMT-7, CC0 1.0 mgg8 base)"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(source_dir / f"{ID}.blend")
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    if scratch_glb:
        Path(scratch_glb).parent.mkdir(parents=True, exist_ok=True)
        objects = collection_objects(exterior) + collection_objects(cockpit)
        export_glb(scratch_glb, objects)
        print(f"Wrote scratch {scratch_glb}")
        return
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = str(model_dir / f"{ID}_lod0.glb")
    objects = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, objects)

    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris} tris)")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
