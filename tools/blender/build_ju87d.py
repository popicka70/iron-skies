"""Build the photoreal Junkers Ju 87 D-5 Stuka exterior from the CC0 mgg8 base mesh.

100% original pipeline, procedural exterior details (Jericho Trumpet sirens,
2x 20 mm MG 151/20 wing cannons), and 4K PBR textures (Protected ADR-0015;
base airframe geometry adapted from CC0 1.0 Public Domain mesh by `mgg8` /
"airmuseums", Sketchfab 909abc3e4407401c87b32a6d63f259b1).

MANDATORY CONTENT RULE:
  Strips EVERY floating 3D tail-fin banned emblem polygon, all floating 3D
  wing/fuselage crosses, `RI+JK` codes, medical cross, baked-in static belly
  bomb, and all bundled source materials/textures/UVs BEFORE skinning.
  Original skin uses generic Balkenkreuz ONLY — zero banned tail emblems.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_ju87d.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_ju87d.py

Outputs:
    game/assets/aircraft/ju87d/model/ju87d_lod0.glb
    art/aircraft/ju87d/ju87d.blend
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    attach_occlusion,
    box,
    collection_objects,
    cylinder,
    cylinder_between,
    export_glb,
    image_material,
    join_meshes,
    material,
    mesh_object,
    new_collection,
    reset_scene,
    uv_unwrap_all,
)
from exterior_hide_cap import hang_parts  # noqa: E402
from skin_closure import close_skin  # noqa: E402
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)

# ---------------------------------------------------------------------------
# Authoritative Ju 87 D-5 Stuka dimensions & frame constants
# ---------------------------------------------------------------------------

AIRCRAFT_ID = "ju87d"
SPAN = 15.00
LENGTH = 11.50

DEFAULT_SOURCE_GLB = (
    "/home/pavel/.cache/iron-skies/sketchfab-eastern-front-20261225/"
    "extracted/junkers-ju-87-g-2-stuka/source/"
    "junkers-ju-87-stuka_unzipped/junkers-ju-87-stuka.glb"
)

# Raw mgg8 GLB faces -Y pitched nose-up 9.00 deg on Y=0 ground plane.
# Leveling by Rz(180 deg) then Rx(-9.00 deg) and shifting by SHIFT puts CoG at (0,0,0),
# nose (+Y) at +3.887 m, rudder TE at -7.603 m (11.490 m length), span +/-7.497 m (14.994 m),
# thrust axis at Z = +0.105 m, main wheel bottoms at Z = -2.230 m, tailwheel bottom at Z = -1.030 m.
MGG8_PITCH_DEG = 9.00
SHIFT = Vector((0.0, -2.25, -1.75))
THRUST_Z = 0.105

# Fuselage cutaway slice planes (Blender Y) enclosing the tandem pilot + gunner cockpit
FUSELAGE_CUT_FRONT_Y = 0.35
FUSELAGE_CUT_REAR_Y = -3.10

# Pilot sliding hood bounds (between windscreen aft bow 2 and center roll-over bow 5)
CANOPY_HOOD_FRONT_Y = -0.135
CANOPY_HOOD_REAR_Y = -1.085

# Exact wing-root 20 mm MG 151/20 cannon station (outboard of R_prop = 1.703 + 0.05 = 1.753 m)
CANNON_ABS_X = 1.980
CANNON_Z = -0.330
CANNON_ROOT_Y = 0.560
CANNON_MUZZLE_Y = 1.380

# Exact Jericho Trumpet (Laermgeraet) siren nacelle station on main gear trouser leading edge
SIREN_ABS_X = 1.500
SIREN_Y = 0.940
SIREN_Z = -1.160


# ---------------------------------------------------------------------------
# Geometry & island utilities
# ---------------------------------------------------------------------------


def empty(name: str, location, collection) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.18
    obj.location = location
    return obj


def parent_keep(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def ensure_outward_winding(bm: bmesh.types.BMesh) -> None:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    vol = 0.0
    for f in bm.faces:
        if len(f.verts) >= 3:
            v0 = f.verts[0].co
            for i in range(1, len(f.verts) - 1):
                vol += v0.dot(f.verts[i].co.cross(f.verts[i + 1].co))
    if vol < -1e-4:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)


def extract_islands(obj: bpy.types.Object, weld_dist: float = 0.0005) -> list[dict]:
    """Return welded connected-component islands of *obj* in world space."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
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
    split_angle_deg: float = 40.0,
    x_shift: float = 0.0,
    z_shift: float = 0.0,
    recalc_normals: bool = True,
) -> bpy.types.Object:
    """Create a clean Blender mesh from islands with optional decimation & outward normals."""
    piv = Vector(pivot) if pivot is not None else Vector((0.0, 0.0, 0.0))
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    offset = 0
    for isl in island_list:
        for p in isl["coords"]:
            verts.append((p.x + x_shift - piv.x, p.y - piv.y, p.z + z_shift - piv.z))
        for f in isl["faces"]:
            faces.append(tuple(i + offset for i in f))
        offset += len(isl["coords"])

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0004)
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

    return obj


def bisect_y_segment(
    src_obj: bpy.types.Object,
    ref_obj: bpy.types.Object | None,
    name: str,
    y_min: float | None,
    y_max: float | None,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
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

    return dup


def fit_control_surface_hinge(isls: list[dict], axis_dim: str = "X") -> tuple[Vector, Vector]:
    """Fit leading-edge pivot and unit hinge direction in Blender coordinates."""
    pts = [p for isl in isls for p in isl["coords"]]
    if axis_dim == "Z":
        zs = sorted(p.z for p in pts)
        z0, z1 = zs[int(0.10 * len(zs))], zs[int(0.90 * len(zs))]
        ends = []
        for zq in (z0, z1):
            band = [p for p in pts if abs(p.z - zq) < 0.08]
            band.sort(key=lambda p: -p.y)
            le = band[: max(6, len(band) // 8)]
            ends.append(sum(le, Vector()) / len(le))
        d = (ends[1] - ends[0]).normalized()
        if d.z < 0.0:
            d = -d
        return 0.5 * (ends[0] + ends[1]), d

    xs = sorted(abs(p.x) for p in pts)
    sgn = 1.0 if (sum(p.x for p in pts) / len(pts)) >= 0.0 else -1.0
    x0, x1 = sgn * xs[int(0.06 * len(xs))], sgn * xs[int(0.94 * len(xs))]
    ends = []
    for xq in (x0, x1):
        band = [p for p in pts if abs(p.x - xq) < 0.10]
        if not band:
            band = [p for p in pts if abs(p.x - xq) < 0.25]
        band.sort(key=lambda p: -p.y)
        le = band[: max(6, len(band) // 8)]
        ends.append(sum(le, Vector()) / len(le))
    d = (ends[1] - ends[0]).normalized()
    if d.x < 0.0:
        d = -d
    return 0.5 * (ends[0] + ends[1]), d


# ---------------------------------------------------------------------------
# Procedural Ju 87 D-5 details: Jericho Trumpets & 20 mm MG 151/20 cannons
# ---------------------------------------------------------------------------


def build_jericho_siren(
    suffix: str,
    sign: float,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build authentic Ju 87 Jericho Trumpet (Laermgeraet) pod & 2-blade impeller.

    Returns (painted_parts, hardware_parts) placed at the leading edge of main gear trouser.
    """
    cx = sign * SIREN_ABS_X
    cy = SIREN_Y
    cz = SIREN_Z

    painted: list[bpy.types.Object] = []
    hw: list[bpy.types.Object] = []

    # Streamlined teardrop siren fairing nacelle (lathed along Y)
    rings = [
        (-0.14, 0.014),
        (-0.08, 0.036),
        (-0.02, 0.052),
        (0.04, 0.054),
        (0.09, 0.044),
        (0.125, 0.024),
    ]
    n_seg = 16
    verts = [(cx, cy - 0.165, cz)]
    for dy, rad in rings:
        for k in range(n_seg):
            ang = math.tau * k / n_seg
            verts.append((cx + rad * math.cos(ang), cy + dy, cz + rad * math.sin(ang)))
    verts.append((cx, cy + 0.140, cz))

    faces = []
    for k in range(n_seg):
        faces.append((0, 1 + (k + 1) % n_seg, 1 + k))
    for ri in range(len(rings) - 1):
        b0 = 1 + ri * n_seg
        b1 = b0 + n_seg
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            faces.append((b0 + k, b0 + kn, b1 + kn, b1 + k))
    tip_i = len(verts) - 1
    last_b = 1 + (len(rings) - 1) * n_seg
    for k in range(n_seg):
        faces.append((last_b + k, last_b + (k + 1) % n_seg, tip_i))

    pod = mesh_object(f"JerichoPod{suffix}", verts, faces, col, mats["airframe"], smooth=True)
    bm = bmesh.new()
    bm.from_mesh(pod.data)
    ensure_outward_winding(bm)
    bm.to_mesh(pod.data)
    bm.free()
    painted.append(pod)

    # Mounting pylon tying siren nacelle to main gear trouser leading edge
    pylon = box(
        f"JerichoPylon{suffix}",
        (cx, cy - 0.08, cz),
        (0.036, 0.14, 0.058),
        col,
        mats["airframe"],
    )
    painted.append(pylon)

    # Siren nose hub & miniature 2-blade wind-driven impeller (metal/dark steel)
    hw.append(cylinder(f"JerichoHub{suffix}", (cx, cy + 0.148, cz), 0.022, 0.032, col, mats["gun_metal"], axis=(0, 1, 0), vertices=14))
    for b_sign in (-1.0, 1.0):
        # Slightly pitched flat impeller blade
        blade = box(
            f"JerichoBlade{suffix}_{'U' if b_sign > 0 else 'D'}",
            (cx, cy + 0.155, cz + b_sign * 0.068),
            (0.022, 0.008, 0.105),
            col,
            mats["metal_hub"],
            rotation=(0.0, b_sign * math.radians(24.0), 0.0),
        )
        hw.append(blade)

    return painted, hw


def build_wing_cannons(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build 2x 20 mm MG 151/20 wing-root cannon fairings, barrels & hollow muzzles."""
    painted: list[bpy.types.Object] = []
    hw: list[bpy.types.Object] = []
    for suffix, sign in (("L", -1.0), ("R", 1.0)):
        cx = sign * CANNON_ABS_X
        cz = CANNON_Z
        # Conical leading-edge fairing boot (painted in wing camo)
        boot_verts = []
        boot_faces = []
        n_seg = 16
        for dy, r in ((CANNON_ROOT_Y, 0.056), (CANNON_ROOT_Y + 0.24, 0.042), (CANNON_ROOT_Y + 0.36, 0.025)):
            for k in range(n_seg):
                a = math.tau * k / n_seg
                boot_verts.append((cx + r * math.cos(a), dy, cz + r * math.sin(a)))
        for ri in range(2):
            b0 = ri * n_seg
            b1 = b0 + n_seg
            for k in range(n_seg):
                kn = (k + 1) % n_seg
                boot_faces.append((b0 + k, b0 + kn, b1 + kn, b1 + k))
        boot = mesh_object(f"MG151Boot{suffix}", boot_verts, boot_faces, col, mats["airframe"], smooth=True)
        bm = bmesh.new()
        bm.from_mesh(boot.data)
        ensure_outward_winding(bm)
        bm.to_mesh(boot.data)
        bm.free()
        painted.append(boot)

        # Exposed blued-steel 20 mm MG 151/20 barrel + muzzle flash sleeve + dark bore
        hw.append(cylinder_between(
            f"MG151Barrel{suffix}",
            (cx, CANNON_ROOT_Y + 0.26, cz),
            (cx, CANNON_MUZZLE_Y - 0.04, cz),
            0.017, col, mats["gun_metal"], vertices=14,
        ))
        hw.append(cylinder_between(
            f"MG151MuzzleSleeve{suffix}",
            (cx, CANNON_MUZZLE_Y - 0.06, cz),
            (cx, CANNON_MUZZLE_Y, cz),
            0.022, col, mats["dark"], vertices=14,
        ))
        hw.append(cylinder_between(
            f"MG151Bore{suffix}",
            (cx, CANNON_MUZZLE_Y - 0.015, cz),
            (cx, CANNON_MUZZLE_Y + 0.004, cz),
            0.011, col, mats["exhaust_bore"], vertices=12,
        ))
    return painted, hw


def build_legacy_cockpit_fallback(
    cockpit_col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Object:
    """Minimal CockpitInterior fallback node (hidden whenever hero cockpit is active)."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit_col)
    parts = [
        box("FallbackFloor", (0.0, -0.55, 0.02), (0.64, 1.10, 0.03), cockpit_col, mats["cockpit_dark"]),
        box("FallbackPanel", (0.0, 0.16, 0.56), (0.62, 0.04, 0.36), cockpit_col, mats["cockpit_dark"]),
        box("FallbackSeat", (0.0, -0.78, 0.36), (0.44, 0.06, 0.56), cockpit_col, mats["leather"]),
    ]
    joined = join_meshes("CockpitFallbackMesh", parts, cockpit_col)
    parent_keep(joined, root)
    return root


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baker for build_ju87d_skin.py
# ---------------------------------------------------------------------------


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT."""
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

        # Part tags (encoded as tag/10.0 in R):
        # 0 = fuselage, 1 = wing/oil coolers/details, 2 = fabric_tail (rudder/elevators),
        # 3 = spinner, 4 = canopy_frame, 5 = flap/aileron (double-wing fabric/ribbed),
        # 6 = gear spats/trousers/sirens, 7 = fin, 8 = tailplane
        name = obj.name
        if name.startswith("Fuselage"):
            base_tag = 0
        elif name in ("Rudder", "ElevatorL", "ElevatorR"):
            base_tag = 2
        elif name == "Spinner":
            base_tag = 3
        elif name.startswith("Canopy"):
            base_tag = 4
        elif name.startswith(("Flap", "Aileron")):
            base_tag = 5
        elif name.startswith("Gear"):
            base_tag = 6
        else:
            base_tag = 1

        col_attr = copy.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
        mw = copy.matrix_world
        for poly in copy.data.polygons:
            ctr = mw @ poly.center
            t = base_tag
            if base_tag == 1 and ctr.y < -4.8:
                t = 7 if abs(ctr.x) < 0.16 and ctr.z > 0.30 else 8
            val = (t / 10.0, 1.0, 0.0, 1.0)
            for li in poly.loop_indices:
                col_attr.data[li].color = val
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
        print(f"[ju87d] baked {out_npy} ({arr.shape})")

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


def _pw_interp(val: float, knots: tuple[tuple[float, float], ...]) -> float:
    """Piecewise-linear interpolation on knots sorted by ascending or descending x."""
    if knots[0][0] > knots[-1][0]:
        knots = tuple(reversed(knots))
    if val <= knots[0][0]:
        return knots[0][1]
    if val >= knots[-1][0]:
        return knots[-1][1]
    for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
        if x0 <= val <= x1:
            t = (val - x0) / max(x1 - x0, 1e-9)
            return y0 + t * (y1 - y0)
    return knots[-1][1]


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 == edge0:
        return 1.0 if x >= edge1 else 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def reshape_rear_canopy_and_turtledeck(
    glass_isls: list[dict],
    am_grp: dict[str, list[dict]],
    ail_grp: dict[str, list[dict]],
    fin_grp: dict[str, list[dict]],
) -> None:
    """Reshape the Ju 87 D-5 rear greenhouse canopy, aft turtledeck, aerial mast & rear MG 81Z.

    Matches the independent Ju 87 D-5 3-view and RAF Museum Hendon Stuka photos (Spec 0138):
    - Keeps windscreen and pilot cockpit (Y >= -0.55) 100% unchanged so pilot eye datum
      (0.0, -0.450, 0.935) and ArmourPane boreline remain bit-identical.
    - Shortens the rear Bordfunker greenhouse behind CANOPY_HOOD_REAR_Y (-1.085) from
      Y = -3.015 to Y = -2.365 and slopes the roofline smoothly down into the compact
      rounded aft MG 81Z cupola.
    - Applies ONE shared continuous diffeomorphism F_fuse(x, y, z) to BOTH fuselage side
      walls (fin_grp) AND the dorsal turtledeck top shell (ail_grp) so every seam vertex
      stays 100% coincident and welds cleanly via remove_doubles (0 holes, smooth spine).
    - Seats the dorsal radio mast flush on the lowered canopy roof (keeping wire attached)
      and tucks a compact rear MG 81Z collar & twin barrels cleanly into the shortened
      cupola gun slot inside exterior_hide_cap.py's RearGunStatic bounds.
    """
    y_hood_rear = CANOPY_HOOD_REAR_Y  # -1.085
    y_glass_old_end = -3.015
    y_glass_new_end = -2.365
    ky_can = (y_glass_new_end - y_hood_rear) / (y_glass_old_end - y_hood_rear)

    def map_can_y(y: float) -> float:
        return y if y >= y_hood_rear else y_hood_rear + (y - y_hood_rear) * ky_can

    # Shared longitudinal warp for upper fuselage & turtledeck (preserves seam coincidence!)
    y_td_old = -2.923
    y_td_new = -2.350
    y_td_join = -3.358

    def map_upper_fuse_y(y: float) -> float:
        if y >= y_hood_rear or y <= y_td_join:
            return y
        if y >= y_td_old:
            t = (y - y_hood_rear) / (y_td_old - y_hood_rear)
            return y_hood_rear + t * (y_td_new - y_hood_rear)
        t = (y - y_td_join) / (y_td_old - y_td_join)
        return y_td_join + t * (y_td_new - y_td_join)

    # Original mgg8 canopy crown Z vs original Y
    z_top_old_k = (
        (-0.55, 1.139), (-0.75, 1.139), (-1.09, 1.124), (-1.52, 1.113),
        (-1.92, 1.089), (-2.30, 1.029), (-2.67, 0.853), (-2.95, 0.719), (-3.02, 0.690),
    )
    # Target Ju 87 D-5 roofline Z vs new Y' (from independent Ju 87 D-5 3-view)
    z_top_new_k = (
        (-0.55, 1.139), (-0.75, 1.106), (-1.085, 1.045), (-1.35, 0.992),
        (-1.65, 0.926), (-1.90, 0.870), (-2.02, 0.838), (-2.14, 0.788),
        (-2.24, 0.715), (-2.31, 0.618), (-2.365, 0.495),
    )
    # Original fuselage side upper lip Z vs original Y (y >= y_td_old)
    z_lip_old_k = (
        (-1.085, 0.692), (-1.50, 0.691), (-2.00, 0.689), (-2.40, 0.663),
        (-2.70, 0.661), (-2.85, 0.655), (-2.923, 0.646),
    )
    # Target fuselage side upper lip Z vs new Y' (y' in [-2.350 .. -1.085])
    # Ends at Z = 0.453 at y' = -2.350 to match warp_fuse_pt on the turtledeck side to 0.0 mm!
    z_lip_new_k = (
        (-1.085, 0.692), (-1.45, 0.674), (-1.80, 0.642), (-2.05, 0.598),
        (-2.22, 0.540), (-2.350, 0.453),
    )
    # Original turtledeck centerline crown Z vs original Y (y in [-3.358 .. -2.923])
    z_td_crown_old_k = (
        (-2.923, 0.680), (-2.972, 0.671), (-3.020, 0.615), (-3.068, 0.545),
        (-3.116, 0.495), (-3.165, 0.460), (-3.213, 0.438), (-3.262, 0.422),
        (-3.310, 0.414), (-3.358, 0.409),
    )
    # Target sleek Ju 87 D-5 dorsal spine crown Z vs new Y' (y' in [-3.358 .. -2.350])
    z_td_crown_new_k = (
        (-2.350, 0.486), (-2.55, 0.470), (-2.75, 0.454), (-2.95, 0.438),
        (-3.15, 0.422), (-3.358, 0.409),
    )
    z_base_fuse = -0.350

    def warp_fuse_pt(p: Vector) -> Vector:
        """Single shared C1 continuous map for fin_grp['fuselage_side'] AND ail_grp['fuselage_top']."""
        if not (y_td_join < p.y < y_hood_rear) or p.z <= -0.450:
            return p
        # Wide 0.75 m vertical blend prevents any flank crease; every seam vert has z >= 0.309 -> wy = 1.0!
        wy = _smoothstep(-0.450, 0.300, p.z)
        y_old = p.y
        y_new = y_old + wy * (map_upper_fuse_y(y_old) - y_old)

        if p.z <= z_base_fuse:
            return Vector((p.x, y_new, p.z))

        if y_old >= y_td_old:
            z_ref_old = _pw_interp(y_old, z_lip_old_k)
            z_ref_new = _pw_interp(y_new, z_lip_new_k)
        else:
            z_ref_old = _pw_interp(y_old, z_td_crown_old_k)
            z_ref_new = _pw_interp(y_new, z_td_crown_new_k)

        wz = _smoothstep(z_base_fuse, z_ref_old, p.z)
        z_new = p.z + wz * (z_ref_new - z_ref_old)
        return Vector((p.x, y_new, z_new))

    def warp_canopy_pt(p: Vector) -> Vector:
        if p.y >= -0.55:
            return p
        y_old = p.y
        y_new = map_can_y(y_old)
        z_s_old = 0.654 - 0.002 * max(0.0, (-y_old - 1.0) / 2.0)
        z_t_old = _pw_interp(y_old, z_top_old_k)
        z_s_new = _pw_interp(max(y_new, y_td_new), z_lip_new_k) - 0.036
        z_t_new = _pw_interp(y_new, z_top_new_k)
        h_old = max(z_t_old - z_s_old, 0.055)
        h_new = max(z_t_new - z_s_new, 0.055)
        f = (p.z - z_s_old) / h_old
        z_new = z_s_new + f * h_new
        # Taper rear cupola width cleanly into fin[0]'s welded shoulder (|X| = 0.232 at Y = -2.35)
        tx = _smoothstep(-1.75, -2.365, y_new)
        x_scale = 1.0 - 0.22 * tx
        return Vector((p.x * x_scale, y_new, z_new))

    def refresh_island_bounds(isl: dict) -> None:
        coords = isl["coords"]
        lo = Vector((min(p.x for p in coords), min(p.y for p in coords), min(p.z for p in coords)))
        hi = Vector((max(p.x for p in coords), max(p.y for p in coords), max(p.z for p in coords)))
        isl["min"], isl["max"], isl["size"], isl["ctr"] = lo, hi, hi - lo, 0.5 * (lo + hi)

    # 1. Canopy glass, bows, and longitudinal rails
    for isl in (
        glass_isls
        + am_grp["canopy_bows_fixed"]
        + am_grp["canopy_bows_hood"]
        + am_grp["canopy_rails"]
    ):
        isl["coords"] = [warp_canopy_pt(p) for p in isl["coords"]]
        refresh_island_bounds(isl)

    # 2. Exterior simplified cockpit interior (keep tucked cleanly inside shortened/lowered canopy)
    for isl in am_grp["ext_interior"]:
        if isl["max"].z < 0.36 and isl["max"].y < -2.85 and abs(isl["ctr"].x) > 0.30:
            continue
        new_coords = []
        for p in isl["coords"]:
            if p.y < y_hood_rear:
                yn = map_can_y(p.y)
                z_lim = _pw_interp(max(yn, y_td_new), z_lip_new_k) - 0.030
                zn = min(p.z, z_lim) if p.z > 0.25 else p.z
                tx = _smoothstep(-1.60, -2.365, yn)
                new_coords.append(Vector((p.x * (1.0 - 0.28 * tx), yn, zn)))
            else:
                new_coords.append(p)
        isl["coords"] = new_coords
        refresh_island_bounds(isl)

    # 3. Fuselage side walls & rear turtledeck top shell: IDENTICAL shared warp -> 100% welded seam!
    for isl in fin_grp["fuselage_side"] + ail_grp["fuselage_top"]:
        isl["coords"] = [warp_fuse_pt(p) for p in isl["coords"]]
        refresh_island_bounds(isl)

    # 4. Dorsal radio mast & aerial wire: seat mast flush on lowered canopy roof at Y = -1.46
    mast_dy = -0.100
    for isl in am_grp["aerial"]:
        if isl["min"].y < -5.0:
            new_coords = []
            for p in isl["coords"]:
                w = _smoothstep(-6.0, -1.5, p.y)
                new_coords.append(Vector((p.x, p.y + w * mast_dy, p.z)))
            isl["coords"] = new_coords
        else:
            z_lo_m, z_hi_m = isl["min"].z, isl["max"].z
            z_base_new = 0.920
            new_coords = []
            for p in isl["coords"]:
                tz = (p.z - z_lo_m) / max(z_hi_m - z_lo_m, 0.05)
                zn = z_base_new + tz * (z_hi_m - z_base_new)
                new_coords.append(Vector((p.x, p.y + mast_dy, zn)))
            isl["coords"] = new_coords
        refresh_island_bounds(isl)

    # 5. Rear twin MG 81Z barrels & compact gun collar: tucked flush inside aft cupola opening
    #    Keep ALL faces strictly inside exterior_hide_cap.py RearGunStatic bounds:
    #    abs(x) < 0.25, -3.30 < y < -2.35, 0.45 < z < 0.95.
    mg_piv_old = Vector((0.0, -2.664, 0.755))
    mg_piv_new = Vector((0.0, -2.400, 0.640))
    # In Blender (+X stbd, +Y fwd, +Z up), rotating aft-pointing -Y upward (+Z) is -angle around +X.
    rot_up = Matrix.Rotation(math.radians(-7.5), 3, "X")
    for isl in am_grp["rear_mg"]:
        isl["coords"] = [mg_piv_new + rot_up @ (p - mg_piv_old) for p in isl["coords"]]
        refresh_island_bounds(isl)

    for isl in am_grp["rear_mount"]:
        ctr = isl["ctr"]
        span_z = isl["size"].z
        if span_z > 0.30:
            # Oversized mgg8 vertical bulkhead disc (0.44 m diam): shrink into compact 0.13 m radius gun collar
            new_coords = []
            for p in isl["coords"]:
                dx = (p.x - ctr.x) * 0.56
                dy = (p.y - ctr.y) * 0.55
                dz = (p.z - ctr.z) * 0.52
                new_coords.append(Vector((
                    dx,
                    min(-2.362, -2.385 + dy),
                    max(0.470, 0.590 + dz),
                )))
            isl["coords"] = new_coords
        else:
            # Twin breech block & upper mount yoke: align cleanly with new MG 81Z pivot
            new_coords = []
            for p in isl["coords"]:
                dx = p.x * 0.85
                dy = p.y - (-2.55)
                dz = p.z - 0.755
                new_coords.append(Vector((
                    dx,
                    min(-2.362, -2.445 + dy * 0.72),
                    max(0.470, 0.615 + dz * 0.75),
                )))
            isl["coords"] = new_coords
        refresh_island_bounds(isl)


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=DEFAULT_SOURCE_GLB)
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", AIRCRAFT_ID, "model")
    texture_dir = os.path.join(model_dir, "textures")
    source_dir = os.path.join(root, "art", "aircraft", AIRCRAFT_ID)
    os.makedirs(texture_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    if not os.path.isfile(args.source):
        raise FileNotFoundError(f"Source CC0 GLB not found: {args.source}")

    # 1. Import source GLB, align to Iron Skies Blender datum, strip ALL source materials/UVs
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=args.source)

    m_align = (
        Matrix.Translation(SHIFT)
        @ Matrix.Rotation(math.radians(-MGG8_PITCH_DEG), 4, "X")
        @ Matrix.Rotation(math.pi, 4, "Z")
    )

    raw_objs: dict[str, bpy.types.Object] = {}
    for obj in list(bpy.data.objects):
        if obj.type != "MESH":
            continue
        obj.data.transform(m_align @ obj.matrix_world)
        obj.matrix_world = Matrix.Identity(4)
        obj.data.materials.clear()
        while obj.data.uv_layers:
            obj.data.uv_layers.remove(obj.data.uv_layers[0])
        obj.data.update()
        raw_objs[obj.name] = obj

    # Extract connected islands BEFORE purging raw scene
    am_isls = extract_islands(raw_objs["aerial_mast"], weld_dist=0.0005)
    ail_isls = extract_islands(raw_objs["aileron"], weld_dist=0.0005)
    fin_isls = extract_islands(raw_objs["fin"], weld_dist=0.0005)
    glass_isls = extract_islands(raw_objs["canopy_glass"], weld_dist=0.0005)
    nav_g_isls = extract_islands(raw_objs["nav_green"], weld_dist=0.0005)
    nav_r_isls = extract_islands(raw_objs["nav_red"], weld_dist=0.0005)
    nav_t_isls = extract_islands(raw_objs["nav_tail"], weld_dist=0.0005)

    # Completely reset scene so ZERO bundled textures/materials/images from source GLB survive
    reset_scene()

    # 2. Classify islands cleanly with MANDATORY STRIPPING of all 3D decals/emblems/static bomb
    stripped_counts = {"tail_emblem": 0, "wing_cross": 0, "fuse_decal": 0, "static_bomb": 0}
    am_grp: dict[str, list[dict]] = {
        "spat_l": [], "spat_r": [],
        "trouser_l": [], "trouser_r": [],
        "tyre_l": [], "tyre_r": [],
        "hub_l": [], "hub_r": [],
        "axle_l": [], "axle_r": [],
        "tail_fork": [], "tail_tyre": [], "tail_hub": [],
        "prop_blades": [], "spinner": [], "spinner_back": [],
        "exhausts": [], "chin_rad": [], "oil_coolers": [], "oil_louvres": [],
        "cowl_hw": [], "belly_rack": [], "bomb_trapeze": [],
        "pitot": [], "aerial": [], "flap_brackets": [],
        "rear_mg": [], "rear_mount": [],
        "canopy_bows_fixed": [], "canopy_bows_hood": [], "canopy_rails": [],
        "ext_interior": [],
    }

    for isl in am_isls:
        mn, mx, ctr, nf = isl["min"], isl["max"], isl["ctr"], isl["n_faces"]
        ax = abs(ctr.x)

        # --- MANDATORY STRIP 1: Tail-fin banned emblems (ZERO tolerance) ---
        if mx.y < -5.80 and mn.z > 0.70 and ax > 0.03 and ax < 0.25:
            stripped_counts["tail_emblem"] += 1
            continue

        # --- MANDATORY STRIP 2: Floating 3D wing crosses (nf > 50 preserves 12-tri flap brackets) ---
        if nf > 50 and 2.50 < ax < 5.60 and mn.y > -1.00 and mx.y < 0.42:
            stripped_counts["wing_cross"] += 1
            continue

        # --- MANDATORY STRIP 3: Floating 3D fuselage crosses, RI+JK codes & medical cross ---
        if -4.60 < mn.y and mx.y < -2.10 and -0.55 < mn.z and mx.z < 0.42 and ax > 0.15 and ax < 0.55:
            stripped_counts["fuse_decal"] += 1
            continue

        # --- MANDATORY STRIP 4: Baked-in static centerline bomb (body/collar/fuze/fins) ---
        if ax < 0.25 and mn.y > -1.05 and mx.y < 1.08 and mn.z < -0.87 and mx.z < -0.80:
            stripped_counts["static_bomb"] += 1
            continue

        # --- Propeller & spinner ---
        if mn.y > 3.20:
            if nf > 2500 and (mx.z > 0.60 or mn.z < -0.80):
                am_grp["prop_blades"].append(isl)
            elif nf > 1000:
                am_grp["spinner"].append(isl)
            else:
                am_grp["spinner_back"].append(isl)
            continue

        # --- Main landing gear spats, trousers, tyres, hubs, axles ---
        if 1.15 < ax < 1.85 and mn.z < -0.45 and mx.y > -0.35:
            side = "l" if ctr.x < 0.0 else "r"
            if mn.z < -2.15:
                am_grp[f"tyre_{side}"].append(isl)
            elif nf > 3000:
                am_grp[f"spat_{side}"].append(isl)
            elif mn.z > -1.50 and mx.z > -0.60:
                am_grp[f"trouser_{side}"].append(isl)
            elif nf >= 400:
                am_grp[f"hub_{side}"].append(isl)
            else:
                am_grp[f"axle_{side}"].append(isl)
            continue

        # --- Tailwheel gear ---
        if mx.y < -6.30 and mx.z < -0.25:
            if nf > 1500:
                am_grp["tail_tyre"].append(isl)
            elif nf >= 400 and mn.z < -0.88:
                am_grp["tail_hub"].append(isl)
            else:
                am_grp["tail_fork"].append(isl)
            continue

        # --- Starboard wing pitot ---
        if ctr.x > 4.50 and mx.y > 0.50:
            am_grp["pitot"].append(isl)
            continue

        # --- Dorsal radio mast & aerial wire ---
        if mx.z > 1.30 and ax < 0.05:
            am_grp["aerial"].append(isl)
            continue

        # --- Junkers double-wing flap & aileron hinge brackets ---
        if nf == 12 and ax > 0.75 and mx.y < 0.25 and mn.z < 0.20 and (mx.y - mn.y) > 0.30:
            am_grp["flap_brackets"].append(isl)
            continue

        # --- Underwing oil coolers & louvres ---
        if 0.60 < ax < 1.35 and mn.z < -0.50 and mx.y < 0.60:
            if nf > 200:
                am_grp["oil_coolers"].append(isl)
            else:
                am_grp["oil_louvres"].append(isl)
            continue

        # --- Chin radiator grille & shutters ---
        if 2.18 < mn.y and mx.y < 2.30 and mx.z < -0.45 and ax < 0.35:
            am_grp["chin_rad"].append(isl)
            continue

        # --- 12 Jumo 211J exhaust stubs ---
        if 1.60 < mn.y and mx.y < 3.20 and -0.14 < mn.z and mx.z < 0.02 and 0.28 < ax < 0.55:
            am_grp["exhausts"].append(isl)
            continue

        # --- Port nose supercharger/scoop hardware ---
        if mn.y > 0.20 and mx.y < 3.10 and ax > 0.25 and mn.z > 0.02:
            am_grp["cowl_hw"].append(isl)
            continue

        # --- Belly ETC 500 rack & swinging bomb trapeze ---
        if mn.z < -0.70 and ax < 0.36 and -0.20 < mn.y and mx.y < 1.60:
            if mn.z < -0.95:
                am_grp["bomb_trapeze"].append(isl)
            else:
                am_grp["belly_rack"].append(isl)
            continue

        # --- Twin rear MG 81Z barrels & flash hiders ---
        if -3.30 < mn.y and mx.y < -2.60 and mn.z > 0.70 and ax < 0.12:
            am_grp["rear_mg"].append(isl)
            continue

        # --- Canopy greenhouse bows & longitudinal rails ---
        if mn.z > 0.66 and mn.y > -3.05 and mx.y < 0.36:
            if (mx.y - mn.y) > 1.50:
                am_grp["canopy_rails"].append(isl)
            elif nf == 328:
                # 10 transverse frame bows: bows at Y=-0.45 and -0.75 belong to sliding CanopyHood
                if CANOPY_HOOD_REAR_Y + 0.05 < ctr.y < CANOPY_HOOD_FRONT_Y - 0.05:
                    am_grp["canopy_bows_hood"].append(isl)
                else:
                    am_grp["canopy_bows_fixed"].append(isl)
            elif ctr.y < -2.30:
                am_grp["rear_mount"].append(isl)
            elif mx.z > 0.78 and mn.y > -0.10 and ax < 0.16:
                # Strip mgg8 opaque solid front-windscreen gunsight/glass dummy block
                continue
            else:
                am_grp["ext_interior"].append(isl)
            continue

        # --- Remainder: exterior-visible simplified cockpit tub/seats/panel (goes into CanopyFrameLegacy) ---
        if -3.05 < mn.y and mx.y < 0.80 and ax < 0.45:
            if ctr.y < -2.45 and mx.z > 0.80:
                am_grp["rear_mount"].append(isl)
            elif mx.z > 0.78 and mn.y > -0.10 and ax < 0.16:
                continue
            else:
                am_grp["ext_interior"].append(isl)
            continue

        # Any unexpected tiny detail -> exterior hardware
        am_grp["cowl_hw"].append(isl)

    print(
        f"[ju87d] Stripped source decals/bomb: tail_emblem={stripped_counts['tail_emblem']}, "
        f"wing_cross={stripped_counts['wing_cross']}, fuse_decal={stripped_counts['fuse_decal']}, "
        f"static_bomb={stripped_counts['static_bomb']}"
    )
    assert stripped_counts["tail_emblem"] >= 4, f"Expected >=4 tail emblem islands stripped, got {stripped_counts}"
    assert stripped_counts["wing_cross"] >= 8, f"Expected >=8 wing cross islands stripped, got {stripped_counts}"
    assert stripped_counts["fuse_decal"] >= 14, f"Expected >=14 fuselage decal islands stripped, got {stripped_counts}"
    assert stripped_counts["static_bomb"] >= 9, f"Expected >=9 static bomb islands stripped, got {stripped_counts}"

    # Classify aileron & fin islands
    ail_grp: dict[str, list[dict]] = {
        "wing": [], "fuselage_top": [], "tailplane": [],
        "aileron_l": [], "aileron_r": [], "flap_l": [], "flap_r": [],
        "elevator_l": [], "elevator_r": [], "tail_struts": [], "scoop": [],
    }
    for isl in ail_isls:
        mn, mx, ctr, nf = isl["min"], isl["max"], isl["ctr"], isl["n_faces"]
        if nf > 20000:
            ail_grp["wing"].append(isl)
        elif nf > 8000:
            ail_grp["fuselage_top"].append(isl)
        elif mx.y < -6.60 and mn.z > 0.30 and abs(ctr.x) > 0.30:
            # Left/right hinged elevators trailing behind fixed horizontal stabilizer (Y=-6.934..-6.684)
            ail_grp["elevator_l" if ctr.x < 0 else "elevator_r"].append(isl)
        elif mx.y < -5.50 and mn.z > 0.30:
            # Fixed horizontal tailplane (L/R main halves, tips, center root)
            ail_grp["tailplane"].append(isl)
        elif mn.y > -3.0 and nf > 1500 and abs(ctr.x) > 4.0:
            ail_grp["aileron_l" if ctr.x < 0 else "aileron_r"].append(isl)
        elif mn.y > -3.0 and nf > 1500 and abs(ctr.x) > 1.0:
            ail_grp["flap_l" if ctr.x < 0 else "flap_r"].append(isl)
        elif nf > 1000 and abs(ctr.x) < 0.30 and mx.y < -2.5:
            # Rear turtledeck top shell
            ail_grp["fuselage_top"].append(isl)
        elif mn.y > 1.0:
            ail_grp["scoop"].append(isl)
        else:
            ail_grp["tail_struts"].append(isl)

    assert len(ail_grp["tailplane"]) == 5, f"Expected 5 tailplane islands, got {len(ail_grp['tailplane'])}"
    for k in ("wing", "aileron_l", "aileron_r", "flap_l", "flap_r", "elevator_l", "elevator_r"):
        assert len(ail_grp[k]) == 1, f"Expected exactly 1 island in ail_grp[{k!r}], got {len(ail_grp[k])}"

    fin_grp: dict[str, list[dict]] = {
        "fuselage_side": [], "rudder": [], "fin": [], "scoop_side": [], "tail_struts": [],
    }
    for isl in fin_isls:
        mn, mx, nf = isl["min"], isl["max"], isl["n_faces"]
        if nf > 15000:
            fin_grp["fuselage_side"].append(isl)
        elif nf > 3000:
            fin_grp["rudder"].append(isl)
        elif nf > 1500:
            fin_grp["fin"].append(isl)
        elif mn.y > 1.0:
            fin_grp["scoop_side"].append(isl)
        else:
            fin_grp["tail_struts"].append(isl)

    # Reshape rear Bordfunker greenhouse, aft turtledeck, aerial mast & rear MG 81Z (Spec 0138)
    reshape_rear_canopy_and_turtledeck(glass_isls, am_grp, ail_grp, fin_grp)

    # 3. Create collections and clean PBR materials
    exterior = new_collection("Exterior")
    cockpit = new_collection("Cockpit")

    albedo_path = os.path.join(texture_dir, "ju87d_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "ju87d_camo_normal.png")
    orm_path = os.path.join(texture_dir, "ju87d_camo_orm.png")
    ao_path = os.path.join(texture_dir, "ju87d_camo_ao.png")

    # Placeholder images via Blender API (no PIL in Blender Python) before 4K skin synthesis
    def _ensure_placeholder_png(path: str, rgba: tuple[float, float, float, float]) -> None:
        if os.path.isfile(path):
            return
        img = bpy.data.images.new("_ph", width=16, height=16, alpha=False)
        img.pixels = list(rgba) * (16 * 16)
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
        bpy.data.images.remove(img)

    _ensure_placeholder_png(albedo_path, (0.25, 0.29, 0.21, 1.0))
    _ensure_placeholder_png(normal_path, (0.5, 0.5, 1.0, 1.0))
    _ensure_placeholder_png(orm_path, (1.0, 0.62, 0.05, 1.0))

    mats = {
        "airframe": image_material(
            "airframe",
            albedo_path,
            roughness=0.62,
            metallic=0.05,
            normal_path=normal_path,
            orm_path=orm_path,
        ),
        "dark": material("dark_metal", (0.08, 0.085, 0.09), roughness=0.52, metallic=0.65),
        "gun_metal": material("gun_metal", (0.12, 0.13, 0.145), roughness=0.42, metallic=0.82),
        "hot_steel": material("hot_steel", (0.18, 0.13, 0.10), roughness=0.68, metallic=0.72),
        "exhaust_bore": material("exhaust_bore", (0.025, 0.025, 0.025), roughness=0.92, metallic=0.05),
        "prop_blade": material("prop_blade", (0.032, 0.044, 0.034), roughness=0.46, metallic=0.08),
        "tyre": material("tyre", (0.048, 0.048, 0.046), roughness=0.88, metallic=0.02),
        "metal_hub": material("metal_hub", (0.34, 0.36, 0.35), roughness=0.40, metallic=0.78),
        "metal_strut": material("metal_strut", (0.28, 0.30, 0.28), roughness=0.38, metallic=0.80),
        "glass": material("glass", (0.74, 0.84, 0.88), roughness=0.07, metallic=0.0, alpha=0.22),
        "cockpit_dark": material("cockpit_dark", (0.09, 0.10, 0.105), roughness=0.72, metallic=0.12),
        "leather": material("leather", (0.14, 0.085, 0.055), roughness=0.74, metallic=0.02),
        "starboard_lens": material("starboard_lens", (0.08, 0.72, 0.20), roughness=0.18, metallic=0.0),
        "port_lens": material("port_lens", (0.76, 0.10, 0.08), roughness=0.18, metallic=0.0),
        "tail_lens": material("tail_lens", (0.90, 0.88, 0.82), roughness=0.18, metallic=0.0),
    }

    # 4. Build intact fuselage reference & bisect into FuselageFront / FuselageCenter / FuselageRear
    fuse_intact = make_mesh_from_islands(
        "FuselageIntactRef",
        ail_grp["fuselage_top"] + fin_grp["fuselage_side"],
        exterior,
        mats["airframe"],
        decimate_ratio=0.27,
        split_angle_deg=180.0,
    )
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageFront", FUSELAGE_CUT_FRONT_Y, None, exterior, mats["airframe"])
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageCenter", FUSELAGE_CUT_REAR_Y, FUSELAGE_CUT_FRONT_Y, exterior, mats["airframe"])
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageRear", None, FUSELAGE_CUT_REAR_Y, exterior, mats["airframe"])
    bpy.data.objects.remove(fuse_intact, do_unlink=True)

    # 5. Hinged control surfaces with exact leading-edge pivots (Pivot = Vec3F.Zero in C#!)
    kinematics_report: dict[str, dict] = {}

    def build_hinged(name: str, isls: list[dict], decimate: float, axis_dim: str = "X") -> bpy.types.Object:
        piv, axis = fit_control_surface_hinge(isls, axis_dim=axis_dim)
        # Convert Blender axis (bx, by, bz) -> Godot (bx, bz, -by) for exact logging
        godot_axis = (round(axis.x, 4), round(axis.z, 4), round(-axis.y, 4))
        kinematics_report[name] = {
            "pivot_blender": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "axis_godot": list(godot_axis),
        }
        return make_mesh_from_islands(
            name, isls, exterior, mats["airframe"],
            pivot=piv, decimate_ratio=decimate, split_angle_deg=32.0,
        )

    build_hinged("AileronL", ail_grp["aileron_l"], 0.36, "X")
    build_hinged("AileronR", ail_grp["aileron_r"], 0.36, "X")
    build_hinged("FlapL", ail_grp["flap_l"], 0.36, "X")
    build_hinged("FlapR", ail_grp["flap_r"], 0.36, "X")
    build_hinged("ElevatorL", ail_grp["elevator_l"], 0.34, "X")
    build_hinged("ElevatorR", ail_grp["elevator_r"], 0.34, "X")
    build_hinged("Rudder", fin_grp["rudder"], 0.32, "Z")

    print("[ju87d] Measured control-surface hinges (Pivot = Vec3F.Zero in FleetExteriorKinematicsModel):")
    for k, v in kinematics_report.items():
        print(f"  {k:10s}: pivot_bl={v['pivot_blender']} axis_godot={v['axis_godot']}")

    # 6. Procedural 20 mm MG 151/20 wing cannons & static painted airframe (ExteriorStatic)
    cannon_painted, cannon_hw = build_wing_cannons(exterior, mats)

    static_painted = [
        make_mesh_from_islands("Wing", ail_grp["wing"], exterior, mats["airframe"], decimate_ratio=0.29, split_angle_deg=44.0),
        make_mesh_from_islands("Tailplane", ail_grp["tailplane"], exterior, mats["airframe"], decimate_ratio=0.28, split_angle_deg=36.0),
        make_mesh_from_islands("Fin", fin_grp["fin"], exterior, mats["airframe"], decimate_ratio=0.32, split_angle_deg=36.0),
        make_mesh_from_islands("TailStruts", ail_grp["tail_struts"] + fin_grp["tail_struts"], exterior, mats["airframe"], split_angle_deg=42.0),
        make_mesh_from_islands("OilCoolers", am_grp["oil_coolers"], exterior, mats["airframe"], decimate_ratio=0.55, split_angle_deg=38.0),
        make_mesh_from_islands("CowlScoop", ail_grp["scoop"] + fin_grp["scoop_side"], exterior, mats["airframe"], split_angle_deg=40.0),
        make_mesh_from_islands("FlapBrackets", am_grp["flap_brackets"], exterior, mats["airframe"], split_angle_deg=42.0),
        *cannon_painted,
    ]
    join_meshes("ExteriorStatic", static_painted, exterior)

    # 7. Static unpainted exterior hardware (ExteriorHardware)
    hw_parts: list[bpy.types.Object] = list(cannon_hw)
    if am_grp["exhausts"]:
        hw_parts.append(make_mesh_from_islands("Exhausts", am_grp["exhausts"], exterior, mats["hot_steel"], decimate_ratio=0.65, split_angle_deg=42.0))
    if am_grp["chin_rad"]:
        hw_parts.append(make_mesh_from_islands("ChinRadiator", am_grp["chin_rad"], exterior, mats["dark"], split_angle_deg=42.0))
    if am_grp["oil_louvres"]:
        hw_parts.append(make_mesh_from_islands("OilLouvres", am_grp["oil_louvres"], exterior, mats["dark"], split_angle_deg=42.0))
    if am_grp["cowl_hw"]:
        hw_parts.append(make_mesh_from_islands("CowlHardware", am_grp["cowl_hw"], exterior, mats["dark"], decimate_ratio=0.45, split_angle_deg=42.0))
    if am_grp["belly_rack"]:
        hw_parts.append(make_mesh_from_islands("BellyETC500", am_grp["belly_rack"], exterior, mats["dark"], split_angle_deg=42.0))
    if am_grp["bomb_trapeze"]:
        # Slightly widen swinging bomb crutch arms by +/-3.5 cm so SC 500 & SC 1000 clear cleanly
        for isl in am_grp["bomb_trapeze"]:
            dx = -0.035 if isl["ctr"].x < 0.0 else 0.035
            hw_parts.append(make_mesh_from_islands("BombTrapezeArm", [isl], exterior, mats["dark"], x_shift=dx, split_angle_deg=42.0))
    if am_grp["pitot"]:
        hw_parts.append(make_mesh_from_islands("PitotTube", am_grp["pitot"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    if am_grp["aerial"]:
        hw_parts.append(make_mesh_from_islands("AerialMastWire", am_grp["aerial"], exterior, mats["dark"], split_angle_deg=42.0))
    if am_grp["rear_mg"]:
        hw_parts.append(make_mesh_from_islands("RearMG81Z", am_grp["rear_mg"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    if am_grp["rear_mount"]:
        hw_parts.append(make_mesh_from_islands("RearGunMount", am_grp["rear_mount"], exterior, mats["dark"], split_angle_deg=42.0))
    if nav_g_isls:
        hw_parts.append(make_mesh_from_islands("NavGreen", nav_g_isls, exterior, mats["starboard_lens"], split_angle_deg=60.0))
    if nav_r_isls:
        hw_parts.append(make_mesh_from_islands("NavRed", nav_r_isls, exterior, mats["port_lens"], split_angle_deg=60.0))
    if nav_t_isls:
        hw_parts.append(make_mesh_from_islands("NavTail", nav_t_isls, exterior, mats["tail_lens"], split_angle_deg=60.0))
    if am_grp["spinner_back"]:
        hw_parts.append(make_mesh_from_islands("SpinnerBack", am_grp["spinner_back"], exterior, mats["dark"], split_angle_deg=42.0))
    join_meshes("ExteriorHardware", hw_parts, exterior)

    # 8. Propeller (EMPTY at thrust axis; 3 broad wooden VS-11 blades + rotating painted Spinner)
    blade_pts = [p for isl in am_grp["prop_blades"] for p in isl["coords"]]
    prop_y = sum(p.y for p in blade_pts) / len(blade_pts)
    prop_pivot = Vector((0.0, prop_y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)
    for b_idx, isl in enumerate(am_grp["prop_blades"]):
        blade_obj = make_mesh_from_islands(
            f"PropBlade{b_idx}", [isl], exterior, mats["prop_blade"],
            pivot=prop_pivot, decimate_ratio=0.25, split_angle_deg=38.0,
        )
        parent_keep(blade_obj, prop_empty)
    if am_grp["spinner"]:
        spinner_obj = make_mesh_from_islands(
            "Spinner", am_grp["spinner"], exterior, mats["airframe"],
            pivot=prop_pivot, decimate_ratio=0.40, split_angle_deg=45.0,
        )
        parent_keep(spinner_obj, prop_empty)

    # 9. Fixed windscreen & aft greenhouse glass (Canopy) + sliding pilot hood (CanopyHood)
    raw_glass = make_mesh_from_islands(
        "CanopyGlassIntact", glass_isls, exterior, mats["glass"], decimate_ratio=0.50, split_angle_deg=180.0
    )
    glass_front = bisect_y_segment(raw_glass, None, "CanopyGlassFront", CANOPY_HOOD_FRONT_Y, None, exterior, mats["glass"])
    glass_aft = bisect_y_segment(raw_glass, None, "CanopyGlassAft", None, CANOPY_HOOD_REAR_Y, exterior, mats["glass"])
    hood_glass = bisect_y_segment(raw_glass, None, "CanopyHoodGlass", CANOPY_HOOD_REAR_Y, CANOPY_HOOD_FRONT_Y, exterior, mats["glass"])
    bpy.data.objects.remove(raw_glass, do_unlink=True)
    canopy_fixed = join_meshes("Canopy", [glass_front, glass_aft], exterior)

    # Bisect longitudinal canopy rails cleanly at hood split planes
    raw_rails = make_mesh_from_islands("RailsIntact", am_grp["canopy_rails"], exterior, mats["airframe"], split_angle_deg=42.0)
    rails_front = bisect_y_segment(raw_rails, None, "RailsFront", CANOPY_HOOD_FRONT_Y, None, exterior, mats["airframe"])
    rails_aft = bisect_y_segment(raw_rails, None, "RailsAft", None, CANOPY_HOOD_REAR_Y, exterior, mats["airframe"])
    rails_hood = bisect_y_segment(raw_rails, None, "RailsHood", CANOPY_HOOD_REAR_Y, CANOPY_HOOD_FRONT_Y, exterior, mats["airframe"])
    bpy.data.objects.remove(raw_rails, do_unlink=True)

    # Parent CanopyHood under Canopy so cockpit view hides both cleanly
    canopy_hood_empty = empty("CanopyHood", (0.0, 0.0, 0.0), exterior)
    parent_keep(canopy_hood_empty, canopy_fixed)
    parent_keep(hood_glass, canopy_hood_empty)
    hood_frame_parts = [rails_hood]
    if am_grp["canopy_bows_hood"]:
        hood_frame_parts.append(
            make_mesh_from_islands("HoodBows", am_grp["canopy_bows_hood"], exterior, mats["airframe"], decimate_ratio=0.60, split_angle_deg=42.0)
        )
    hood_frame = join_meshes("CanopyHoodFrame", hood_frame_parts, exterior)
    parent_keep(hood_frame, canopy_hood_empty)

    # Fixed greenhouse frames + simplified exterior cockpit interior (hidden in hero cockpit view!)
    legacy_parts = [rails_front, rails_aft]
    if am_grp["canopy_bows_fixed"]:
        legacy_parts.append(
            make_mesh_from_islands("FixedGreenhouseBows", am_grp["canopy_bows_fixed"], exterior, mats["airframe"], decimate_ratio=0.45, split_angle_deg=42.0)
        )
    if am_grp["ext_interior"]:
        legacy_parts.append(
            make_mesh_from_islands("ExtCockpitShell", am_grp["ext_interior"], exterior, mats["cockpit_dark"], decimate_ratio=0.45, split_angle_deg=45.0)
        )
    join_meshes("CanopyFrameLegacy", legacy_parts, exterior)

    # 10. Fixed trousered spatted main landing gear + Jericho Trumpets + spinning wheels
    for side, suffix, sign in (("l", "L", -1.0), ("r", "R", 1.0)):
        tyre_pts = [p for isl in am_grp[f"tyre_{side}"] for p in isl["coords"]]
        wheel_center = Vector((
            0.5 * (min(p.x for p in tyre_pts) + max(p.x for p in tyre_pts)),
            0.5 * (min(p.y for p in tyre_pts) + max(p.y for p in tyre_pts)),
            0.5 * (min(p.z for p in tyre_pts) + max(p.z for p in tyre_pts)),
        ))
        trouser_pts = [p for isl in am_grp[f"trouser_{side}"] for p in isl["coords"]]
        gear_pivot = Vector((wheel_center.x, wheel_center.y, max(p.z for p in trouser_pts)))
        gear_empty = empty(f"GearMain{suffix}", gear_pivot, exterior)

        siren_painted, siren_hw = build_jericho_siren(suffix, sign, exterior, mats)
        # Shift procedural siren meshes into gear_pivot local space before joining
        upper_parts = [
            make_mesh_from_islands(
                f"Trouser{suffix}", am_grp[f"trouser_{side}"], exterior, mats["airframe"],
                pivot=gear_pivot, decimate_ratio=0.55, split_angle_deg=40.0,
            ),
            make_mesh_from_islands(
                f"Spat{suffix}", am_grp[f"spat_{side}"], exterior, mats["airframe"],
                pivot=gear_pivot, decimate_ratio=0.26, split_angle_deg=40.0,
            ),
        ] + siren_painted + siren_hw
        assembly = join_meshes(f"GearAssembly{suffix}", upper_parts, exterior)
        bpy.context.view_layer.update()
        assembly.data.transform(Matrix.Translation(-gear_pivot) @ assembly.matrix_world)
        assembly.matrix_world = Matrix.Translation(gear_pivot)
        parent_keep(assembly, gear_empty)

        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        axle_obj = make_mesh_from_islands(
            f"GearOleoPiston{suffix}", am_grp[f"axle_{side}"], exterior, mats["metal_strut"],
            pivot=wheel_center, split_angle_deg=42.0,
        )
        parent_keep(axle_obj, oleo_empty)

        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)
        wheel_parts = [
            make_mesh_from_islands(f"Tyre{suffix}", am_grp[f"tyre_{side}"], exterior, mats["tyre"], pivot=wheel_center, decimate_ratio=0.35, split_angle_deg=45.0),
            make_mesh_from_islands(f"Hub{suffix}", am_grp[f"hub_{side}"], exterior, mats["metal_hub"], pivot=wheel_center, decimate_ratio=0.55, split_angle_deg=42.0),
        ]
        wheel_mesh = join_meshes(f"GearTyreHub{suffix}", wheel_parts, exterior)
        parent_keep(wheel_mesh, wheel_empty)

    # Fixed tailwheel
    t_tyre_pts = [p for isl in am_grp["tail_tyre"] for p in isl["coords"]]
    tail_wheel_center = Vector((
        0.5 * (min(p.x for p in t_tyre_pts) + max(p.x for p in t_tyre_pts)),
        0.5 * (min(p.y for p in t_tyre_pts) + max(p.y for p in t_tyre_pts)),
        0.5 * (min(p.z for p in t_tyre_pts) + max(p.z for p in t_tyre_pts)),
    ))
    t_fork_pts = [p for isl in am_grp["tail_fork"] for p in isl["coords"]]
    tail_pivot = Vector((0.0, tail_wheel_center.y, max(p.z for p in t_fork_pts)))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tail_fork_obj = make_mesh_from_islands(
        "GearAssemblyTail", am_grp["tail_fork"], exterior, mats["metal_strut"],
        pivot=tail_pivot, decimate_ratio=0.65, split_angle_deg=42.0,
    )
    parent_keep(tail_fork_obj, tail_empty)
    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)
    tail_wheel_mesh = join_meshes(
        "GearTyreHubTail",
        [
            make_mesh_from_islands("TailTyre", am_grp["tail_tyre"], exterior, mats["tyre"], pivot=tail_wheel_center, decimate_ratio=0.35, split_angle_deg=45.0),
            make_mesh_from_islands("TailHub", am_grp["tail_hub"], exterior, mats["metal_hub"], pivot=tail_wheel_center, decimate_ratio=0.55, split_angle_deg=42.0),
        ],
        exterior,
    )
    parent_keep(tail_wheel_mesh, tail_wheel_empty)

    # 11. Legacy fallback cockpit + DamageSmokeAnchor
    build_legacy_cockpit_fallback(cockpit, mats)
    empty("DamageSmokeAnchor", (0.0, 2.20, THRUST_Z + 0.04), exterior)

    # 12. Ensure unified "UVMap" on every mesh and apply scale/rotation cleanly
    all_meshes = [o for o in collection_objects(exterior) + collection_objects(cockpit) if o.type == "MESH"]
    for obj in all_meshes:
        if obj.scale != Vector((1.0, 1.0, 1.0)) or obj.rotation_euler != Vector((0.0, 0.0, 0.0)):
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0024)
    others = [obj for obj in all_meshes if obj not in painted]
    uv_unwrap_all(others)
    for obj in all_meshes:
        if obj.data.uv_layers:
            obj.data.uv_layers[0].name = "UVMap"

    # 13. Bake 2K AO + 4K geometry buffers and synthesize 4K PBR Eastern Front SG 2 skin
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/ju87d/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                os.path.join(os.path.dirname(__file__), "build_ju87d_skin.py"),
                cache_dir,
                texture_dir,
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

    # 14. Metadata, save .blend, and export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = AIRCRAFT_ID
    scene["display_name"] = "Junkers Ju 87 D-5 Stuka"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Ju 87 D-5 (T6+CK, 2./SG 2 'Immelmann', Eastern Front 1943-44, CC0 mgg8 base)"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, f"{AIRCRAFT_ID}.blend")
    hang_parts(AIRCRAFT_ID)
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, f"{AIRCRAFT_ID}_lod0.glb")
    export_objs = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, export_objs)

    total_tris = 0
    for obj in export_objs:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris} tris)")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
