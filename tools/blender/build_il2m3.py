"""Build the Ilyushin Il-2M3 Shturmovik exterior from CC0 ilyushin-il-2.glb.

Adapts `mgg8` CC0 1.0 `ilyushin-il-2.glb` (passed via `--source`, never committed
to git) into the Iron Skies Blender frame (+Y nose, +X starboard, +Z up, origin
at CoG = 25% MAC, span 14.60 m x length 11.65 m), strips ALL 10 bundled
materials, 9 third-party textures, UVs, floating 3D decal polygons (red stars,
tail numbers, nacelle stencils), and source low-poly pilot interior junk,
levels -10.53 deg from museum taildragger stance to flight waterline, preserves
the iconic swept outer wing panels, twin underwing landing-gear nacelles,
ventral armoured radiator bath, 2x 23 mm VYa-23 protruding wing cannons +
2x 7.62 mm ShKAS outer-wing gun ports, 3-blade AV-5L-158 propeller, articulated
aft-folding main undercarriage + tailwheel, single-surface outward canopy with
sliding pilot hood, articulated rear-gunner 12.7 mm UBT mount
(`ExteriorTurretYaw_rear` / `ExteriorTurretPitch_rear`), exact hinged control
surfaces (`AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Rudder`), bakes 4K UV
buffers + 2K Cycles AO, synthesizes original 4K 1944 VVS 3-tone NKAP attack
camouflage PBR maps (`build_il2m3_skin.py`), and exports `il2m3_lod0.glb`.

100% original Iron Skies builder & artwork (Protected, ADR-0015; derived from
CC0 1.0 Public Domain base geometry by mgg8).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from collections import defaultdict

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hinged_surface import (  # noqa: E402
    chord_fraction_hinge,
    fit_line,
    godot_axis,
    rebuild_trailing_surface,
)
from wave3_builder_lib import (  # noqa: E402
    add_fallback_floor,
    add_needle_stubs,
    apply_material,
    bake_buffers_and_ao,
    create_common_materials,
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
DEFAULT_SRC_GLB = os.path.expanduser(
    "~/.cache/iron-skies/sketchfab-eastern-front-20261225/"
    "extracted/ilyushin-il-2m3-shturmovik-305401/source/ilyushin-il-2.glb"
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/il2m3/model/il2m3_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/il2m3/il2m3.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/il2m3/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/il2m3/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_il2m3_skin.py")

# Datum alignment transform (leveled from 10.53 deg ground stance, 25% MAC at Y=0, thrust axis at Z=0):
LEVEL_PITCH_DEG = -10.53
DATUM_SHIFT = Vector((0.0, -2.58, -1.468))
DATUM_SCALE = 1.002


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    if o is None or o.type != "MESH" or len(o.data.vertices) == 0:
        return Vector((0.0, 0.0, 0.0)), Vector((0.0, 0.0, 0.0))
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


def ensure_box_uvs(obj: bpy.types.Object, scale: float = 0.5) -> None:
    if obj is None or obj.type != "MESH":
        return
    me = obj.data
    uv = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    me.uv_layers.active = uv
    for poly in me.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv.data[li].uv = (co.x * scale + 0.5, co.y * scale + 0.5)
            elif ax >= ay:
                uv.data[li].uv = (co.y * scale + 0.5, co.z * scale + 0.5)
            else:
                uv.data[li].uv = (co.x * scale + 0.5, co.z * scale + 0.5)


def decimate(o: bpy.types.Object, ratio: float) -> None:
    if o is None or len(o.data.polygons) < 40 or ratio >= 0.99:
        return
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Dec", "DECIMATE")
    mod.ratio = ratio
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


def weld_and_orient(
    o: bpy.types.Object,
    dist: float = 0.0015,
    remove_internal_x_ribs: bool = False,
) -> None:
    if o is None or o.type != "MESH" or len(o.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    if remove_internal_x_ribs:
        # Remove internal spanwise end-cap ribs in mgg8 wing/tailplane shells
        rib_xs = (0.0, 0.2505, 2.4048, 3.9579, 6.8637)
        bm.normal_update()
        drop = [
            f for f in bm.faces
            if abs(f.normal.x) > 0.94
            and min(abs(abs(f.calc_center_median().x) - rx) for rx in rib_xs) < 0.035
        ]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    set_smooth_shading(o)


def split_welded_islands(
    src_obj: bpy.types.Object,
    col: bpy.types.Collection,
    weld_dist: float = 0.0005,
    prefix: str = "Isl",
) -> list[bpy.types.Object]:
    """Weld a mesh at `weld_dist` and split every topological component into its own object."""
    bm = bmesh.new()
    bm.from_mesh(src_obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.faces.ensure_lookup_table()
    seen: set[int] = set()
    comps: list[list[bmesh.types.BMFace]] = []
    for f in bm.faces:
        if f.index in seen:
            continue
        stack = [f]
        seen.add(f.index)
        comp = []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if lf.index not in seen:
                        seen.add(lf.index)
                        stack.append(lf)
        comps.append(comp)

    out_objs: list[bpy.types.Object] = []
    for ci, comp in enumerate(comps):
        nbm = bmesh.new()
        vmap: dict[int, bmesh.types.BMVert] = {}
        for f in comp:
            fverts = []
            for v in f.verts:
                nv = vmap.get(v.index)
                if nv is None:
                    nv = nbm.verts.new(v.co)
                    vmap[v.index] = nv
                fverts.append(nv)
            try:
                nbm.faces.new(fverts)
            except ValueError:
                pass
        bmesh.ops.recalc_face_normals(nbm, faces=nbm.faces)
        me = bpy.data.meshes.new(f"{prefix}_{ci:03d}")
        nbm.to_mesh(me)
        nbm.free()
        me.update()
        o = bpy.data.objects.new(f"{prefix}_{ci:03d}", me)
        col.objects.link(o)
        out_objs.append(o)
    bm.free()
    bpy.data.objects.remove(src_obj, do_unlink=True)
    return out_objs


def bisect_mesh_y(
    src_obj: bpy.types.Object,
    y_cut: float,
    keep_ge: bool,
    name: str,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Slice a copy of `src_obj` cleanly on plane Y = y_cut without distorting shading."""
    bm = bmesh.new()
    bm.from_mesh(src_obj.data)
    bm.transform(src_obj.matrix_world)
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(
        bm,
        geom=geom,
        plane_co=Vector((0.0, y_cut, 0.0)),
        plane_no=Vector((0.0, 1.0, 0.0)),
        clear_inner=keep_ge,
        clear_outer=not keep_ge,
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.update()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    set_smooth_shading(o)
    return o


def rebuild_vertical_rudder(
    vtail_obj: bpy.types.Object,
    y_hinge: float,
    z_min: float,
    z_max: float,
    col: bpy.types.Collection,
    gap: float = 0.004,
) -> tuple[bpy.types.Object, bpy.types.Object, Vector, Vector]:
    """Slice vertical tail cleanly along vertical rudder hinge Y = y_hinge, sealing both
    the fin trailing cove and rudder leading-edge bullnose with origin right on the hinge axis.
    """
    fin_obj = bisect_mesh_y(vtail_obj, y_hinge + gap * 0.5, True, "Fin", col)
    rud_obj = bisect_mesh_y(vtail_obj, y_hinge - gap * 0.5, False, "Rudder", col)

    # Cap open hinge edges on both Fin and Rudder cleanly
    for obj in (fin_obj, rud_obj):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        boundary = [e for e in bm.edges if e.is_boundary]
        if boundary:
            try:
                bmesh.ops.contextual_create(bm, geom=boundary)
            except Exception:
                pass
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        set_smooth_shading(obj)

    # Place Rudder origin right on the vertical hinge line (0, y_hinge, z_mid)
    pivot = Vector((0.0, y_hinge, 0.5 * (z_min + z_max)))
    rud_obj.data.transform(Matrix.Translation(-pivot))
    rud_obj.data.update()
    rud_obj.location = pivot
    bpy.context.view_layer.update()
    return fin_obj, rud_obj, Vector((0.0, 0.0, 1.0)), pivot


def add_cylinder_bm(
    bm: bmesh.types.BMesh,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    r0: float,
    r1: float,
    segs: int = 12,
    cap: bool = True,
) -> None:
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-6:
        return
    z_ax = dv.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    ring0 = []
    ring1 = []
    for k in range(segs):
        a = math.tau * k / segs
        ca, sa = math.cos(a), math.sin(a)
        d = x_ax * ca + y_ax * sa
        ring0.append(bm.verts.new(v0 + d * r0))
        ring1.append(bm.verts.new(v1 + d * r1))
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ring0[k], ring0[kn], ring1[kn], ring1[k]))
    if cap:
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)


def build_wing_guns(
    wing_obj: bpy.types.Object,
    col: bpy.types.Collection,
    mat_gun: bpy.types.Material,
) -> tuple[bpy.types.Object, dict[str, list[float]]]:
    """Build crisp 2x 23 mm VYa-23 protruding cannons (|x|=2.695 m) + 2x 7.62 mm ShKAS
    outer-wing gun ports (|x|=2.38 m, strictly outboard of R_prop + 0.05 = 1.85 m).
    Measures exact wing leading-edge intersection from `wing_obj` so barrels seat cleanly.
    """
    pts = [wing_obj.matrix_world @ v.co for v in wing_obj.data.vertices]

    def sample_le(xq: float) -> tuple[float, float]:
        band = [p for p in pts if abs(p.x - xq) < 0.05 and p.y > 0.20]
        if not band:
            return 0.98, -0.17
        y_le = max(p.y for p in band)
        # Leading edge Z average of front-most vertices
        front = [p for p in band if p.y >= y_le - 0.12]
        z_le = sum(p.z for p in front) / len(front)
        return y_le, z_le

    bm = bmesh.new()
    muzzles: dict[str, list[float]] = {}

    # 1. 2x 23 mm VYa-23 protruding wing cannons at |x| = 2.695 m (outboard of gear nacelle)
    for side, sx in (("L", -2.695), ("R", 2.695)):
        y_le, z_le = sample_le(sx)
        z_g = z_le - 0.025
        # Streamlined aerodynamic cannon root fairing collar
        add_cylinder_bm(bm, (sx, y_le - 0.25, z_g), (sx, y_le + 0.16, z_g), 0.044, 0.032, segs=12)
        # Heavy 23 mm VYa-23 barrel jacket + tapered barrel protruding ~0.78 m ahead of LE
        add_cylinder_bm(bm, (sx, y_le + 0.14, z_g), (sx, y_le + 0.42, z_g), 0.025, 0.020, segs=12)
        add_cylinder_bm(bm, (sx, y_le + 0.40, z_g), (sx, y_le + 0.72, z_g), 0.018, 0.016, segs=12)
        # Slotted VYa-23 muzzle brake collar
        y_muz = y_le + 0.78
        add_cylinder_bm(bm, (sx, y_le + 0.70, z_g), (sx, y_muz, z_g), 0.022, 0.020, segs=12)
        muzzles[f"vya23_{side}"] = [round(sx, 4), round(y_muz, 4), round(z_g, 4)]

    # 2. 2x 7.62 mm ShKAS machine guns at |x| = 2.38 m (strictly clear of R_prop=1.804 m!)
    for side, sx in (("L", -2.380), ("R", 2.380)):
        y_le, z_le = sample_le(sx)
        z_g = z_le - 0.020
        # Recessed blast tube fairing + short protruding flash hider
        add_cylinder_bm(bm, (sx, y_le - 0.22, z_g), (sx, y_le + 0.04, z_g), 0.024, 0.017, segs=10)
        y_muz = y_le + 0.13
        add_cylinder_bm(bm, (sx, y_le + 0.02, z_g), (sx, y_muz, z_g), 0.013, 0.011, segs=10)
        muzzles[f"shkas_{side}"] = [round(sx, 4), round(y_muz, 4), round(z_g, 4)]

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("WingGuns")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("WingGuns", me)
    col.objects.link(obj)
    apply_material(obj, mat_gun)
    ensure_box_uvs(obj)
    set_smooth_shading(obj)
    return obj, muzzles


def build_rear_gunner_ubt(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    pivot: Vector,
    barrel_len: float = 0.88,
) -> None:
    """Build articulated exterior rear-gunner 12.7 mm Berezin UBT mount + open-bay cradle.

    `ExteriorTurretYaw_rear` starts rotated `-180 deg` about Z so local `+Y` points aft (-Y)
    in Gallery and matches `AircraftVisual.CrewStations.cs` (`startAzimuthDeg = 180`).
    """
    hide_cap = empty_node("ExteriorHideCap_rear", pivot, col)

    # Fixed semi-circular steel gunner ring track & armoured pilot-gunner backrest inside open bay
    bm_ring = bmesh.new()
    # Semi-circular UBT traverse rail around rear cockpit opening (world coords -> local to hide_cap)
    n_arc = 16
    r_track = 0.30
    prev_p = None
    for k in range(n_arc + 1):
        ang = -math.pi * 0.78 + (math.pi * 1.56) * (k / n_arc)
        p = Vector((r_track * math.sin(ang), -0.06 - r_track * 0.65 * math.cos(ang), -0.08))
        if prev_p is not None:
            add_cylinder_bm(bm_ring, tuple(prev_p), tuple(p), 0.015, 0.015, segs=6, cap=False)
        prev_p = p
    # Armoured vertical pilot-to-gunner bulkhead steel plate (safely aft of pilot intrusion box)
    bmesh.ops.create_cube(
        bm_ring,
        size=1.0,
        matrix=Matrix.Translation((0.0, 0.56, -0.18)) @ Matrix.Diagonal((0.68, 0.04, 0.70, 1.0)),
    )
    # Dark rear gunner cockpit interior floor & aft bulkhead so open gunner bay is never hollow
    bmesh.ops.create_cube(
        bm_ring,
        size=1.0,
        matrix=Matrix.Translation((0.0, 0.05, -0.52)) @ Matrix.Diagonal((0.62, 1.02, 0.04, 1.0)),
    )
    bmesh.ops.create_cube(
        bm_ring,
        size=1.0,
        matrix=Matrix.Translation((0.0, -0.46, -0.24)) @ Matrix.Diagonal((0.54, 0.04, 0.56, 1.0)),
    )
    bmesh.ops.recalc_face_normals(bm_ring, faces=bm_ring.faces)
    me_ring = bpy.data.meshes.new("RearGunnerBay")
    bm_ring.to_mesh(me_ring)
    bm_ring.free()
    ring_obj = bpy.data.objects.new("RearGunnerBay", me_ring)
    col.objects.link(ring_obj)
    apply_material(ring_obj, mats["cockpit_dark"])
    ensure_box_uvs(ring_obj)
    ring_obj.parent = hide_cap
    ring_obj.matrix_parent_inverse = Matrix.Identity(4)

    # Articulated Yaw & Pitch nodes (yaw rotated -pi about Z so local +Y aims aft -Y!)
    yaw_node = bpy.data.objects.new("ExteriorTurretYaw_rear", None)
    yaw_node.empty_display_type = "PLAIN_AXES"
    yaw_node.empty_display_size = 0.20
    col.objects.link(yaw_node)
    yaw_node.parent = hide_cap
    yaw_node.matrix_parent_inverse = Matrix.Identity(4)
    yaw_node.location = (0.0, 0.0, 0.0)
    yaw_node.rotation_euler = (0.0, 0.0, -math.pi)

    pitch_node = bpy.data.objects.new("ExteriorTurretPitch_rear", None)
    pitch_node.empty_display_type = "PLAIN_AXES"
    pitch_node.empty_display_size = 0.16
    col.objects.link(pitch_node)
    pitch_node.parent = yaw_node
    pitch_node.matrix_parent_inverse = Matrix.Identity(4)
    pitch_node.location = (0.0, 0.0, 0.0)
    pitch_node.rotation_euler = (math.radians(8.0), 0.0, 0.0)

    # Pintle fork yoke (moves with yaw)
    bm_yoke = bmesh.new()
    add_cylinder_bm(bm_yoke, (0.0, 0.0, -0.10), (0.0, 0.0, 0.0), 0.022, 0.018, segs=8)
    add_cylinder_bm(bm_yoke, (-0.055, 0.0, -0.02), (0.055, 0.0, -0.02), 0.014, 0.014, segs=8)
    add_cylinder_bm(bm_yoke, (-0.055, 0.0, -0.02), (-0.055, 0.0, 0.03), 0.012, 0.012, segs=8)
    add_cylinder_bm(bm_yoke, (0.055, 0.0, -0.02), (0.055, 0.0, 0.03), 0.012, 0.012, segs=8)
    bmesh.ops.recalc_face_normals(bm_yoke, faces=bm_yoke.faces)
    me_yoke = bpy.data.meshes.new("RearGunnerPintle")
    bm_yoke.to_mesh(me_yoke)
    bm_yoke.free()
    yoke_obj = bpy.data.objects.new("RearGunnerPintle", me_yoke)
    col.objects.link(yoke_obj)
    apply_material(yoke_obj, mats["metal_strut"])
    ensure_box_uvs(yoke_obj)
    yoke_obj.parent = yaw_node
    yoke_obj.matrix_parent_inverse = Matrix.Identity(4)

    # 12.7 mm Berezin UBT receiver, spade grips, ammo chute box, heavy barrel & ring sight (local +Y = aft!)
    bm_gun = bmesh.new()
    # Receiver housing
    bmesh.ops.create_cube(
        bm_gun,
        size=1.0,
        matrix=Matrix.Translation((0.0, 0.02, 0.03)) @ Matrix.Diagonal((0.072, 0.34, 0.088, 1.0)),
    )
    # Left-side ammo box & feed chute
    bmesh.ops.create_cube(
        bm_gun,
        size=1.0,
        matrix=Matrix.Translation((-0.095, -0.02, 0.01)) @ Matrix.Diagonal((0.11, 0.16, 0.12, 1.0)),
    )
    # Spade grip bar & twin handles behind receiver (local -Y)
    add_cylinder_bm(bm_gun, (-0.075, -0.18, 0.03), (0.075, -0.18, 0.03), 0.010, 0.010, segs=8)
    add_cylinder_bm(bm_gun, (-0.075, -0.18, -0.03), (-0.075, -0.18, 0.09), 0.013, 0.013, segs=8)
    add_cylinder_bm(bm_gun, (0.075, -0.18, -0.03), (0.075, -0.18, 0.09), 0.013, 0.013, segs=8)
    # Barrel jacket + heavy 12.7 mm barrel + conical flash suppressor extending to local +Y = barrel_len
    add_cylinder_bm(bm_gun, (0.0, 0.18, 0.038), (0.0, 0.42, 0.038), 0.024, 0.020, segs=12)
    add_cylinder_bm(bm_gun, (0.0, 0.40, 0.038), (0.0, barrel_len - 0.07, 0.038), 0.015, 0.013, segs=12)
    add_cylinder_bm(bm_gun, (0.0, barrel_len - 0.07, 0.038), (0.0, barrel_len, 0.038), 0.013, 0.020, segs=12)
    # Ring-and-bead AA sight perched above receiver
    add_cylinder_bm(bm_gun, (0.0, 0.24, 0.06), (0.0, 0.24, 0.14), 0.004, 0.004, segs=6)
    for k in range(12):
        a0 = math.tau * k / 12
        a1 = math.tau * ((k + 1) % 12) / 12
        add_cylinder_bm(
            bm_gun,
            (0.042 * math.cos(a0), 0.24, 0.175 + 0.042 * math.sin(a0)),
            (0.042 * math.cos(a1), 0.24, 0.175 + 0.042 * math.sin(a1)),
            0.0035, 0.0035, segs=5, cap=False,
        )
    bmesh.ops.recalc_face_normals(bm_gun, faces=bm_gun.faces)
    me_gun = bpy.data.meshes.new("RearGunnerUBT")
    bm_gun.to_mesh(me_gun)
    bm_gun.free()
    gun_obj = bpy.data.objects.new("RearGunnerUBT", me_gun)
    col.objects.link(gun_obj)
    apply_material(gun_obj, mats["gun_metal"])
    ensure_box_uvs(gun_obj)
    set_smooth_shading(gun_obj)
    gun_obj.parent = pitch_node
    gun_obj.matrix_parent_inverse = Matrix.Identity(4)


def build_antenna_mast(
    col: bpy.types.Collection,
    mat_frame: bpy.types.Material,
    fuse_obj: bpy.types.Object,
) -> bpy.types.Object:
    """Build iconic Il-2M3 aft-slanted dorsal radio mast behind rear gunner bay + wire stub."""
    bm = bmesh.new()
    # Mast base on dorsal spine at y = -2.42, z = 0.60, raking aft to y = -2.68, z = 1.24
    add_cylinder_bm(bm, (0.0, -2.42, 0.56), (0.0, -2.66, 1.26), 0.022, 0.009, segs=8)
    # Thin aerial wire from mast tip to upper fin leading edge (y = -6.58, z = 1.88)
    add_cylinder_bm(bm, (0.0, -2.66, 1.25), (0.0, -6.56, 1.84), 0.003, 0.003, segs=4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("RadioMast")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("RadioMast", me)
    col.objects.link(o)
    apply_material(o, mat_frame)
    ensure_box_uvs(o)
    set_smooth_shading(o)
    return o


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Build Ilyushin Il-2M3 exterior LOD0 GLB")
    ap.add_argument("--source", default=DEFAULT_SRC_GLB, help="Path to CC0 ilyushin-il-2.glb")
    ap.add_argument("--skin-only", action="store_true", help="Re-run 4K PBR skin synth on cached bakes & re-export")
    args = ap.parse_args(argv)

    if args.skin_only:
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        bpy.ops.wm.open_mainfile(filepath=OUT_BLEND)
        for img in bpy.data.images:
            if img.name.startswith("il2m3_"):
                img.filepath = os.path.join(TEX_DIR, os.path.basename(img.filepath))
                img.reload()
        export_aircraft_glb(OUT_GLB)
        return

    if not os.path.exists(args.source):
        raise FileNotFoundError(f"Source CC0 GLB not found: {args.source}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.source)

    # 1. Strip ALL bundled mgg8 materials, textures, and UVs IMMEDIATELY
    for o in list(bpy.data.objects):
        if o.type == "MESH":
            o.data.materials.clear()
            while len(o.data.uv_layers) > 0:
                o.data.uv_layers.remove(o.data.uv_layers[0])
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m, do_unlink=True)
    for im in list(bpy.data.images):
        bpy.data.images.remove(im, do_unlink=True)
    for tx in list(bpy.data.textures):
        bpy.data.textures.remove(tx, do_unlink=True)

    # 2. Apply exact Iron Skies Blender datum transform (+Y nose, +X right, +Z up, CoG=origin, span 14.60 m)
    rot_z = Matrix.Rotation(math.pi, 4, "Z")
    rot_x = Matrix.Rotation(math.radians(LEVEL_PITCH_DEG), 4, "X")
    xf = Matrix.Scale(DATUM_SCALE, 4) @ Matrix.Translation(DATUM_SHIFT) @ rot_x @ rot_z

    raw_meshes: dict[str, bpy.types.Object] = {}
    for o in list(bpy.data.objects):
        if o.type == "MESH":
            o.data.transform(xf @ o.matrix_world)
            o.parent = None
            o.matrix_world = Matrix.Identity(4)
            o.data.update()
            raw_meshes[o.name] = o
        else:
            bpy.data.objects.remove(o, do_unlink=True)

    scene = bpy.context.scene
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_tmp = bpy.data.collections.new("TmpImport")
    scene.collection.children.link(col_ext)
    scene.collection.children.link(col_cock)
    scene.collection.children.link(col_tmp)

    def move_to_col(o: bpy.types.Object, col: bpy.types.Collection) -> None:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)

    for o in raw_meshes.values():
        move_to_col(o, col_tmp)

    # 3. Partition raw `aileron`, `cannon_fairing_1`, `fuselage_port` into clean semantic airframe groups
    fuse_parts: list[bpy.types.Object] = []
    wing_parts: list[bpy.types.Object] = []
    htail_parts: list[bpy.types.Object] = []
    vtail_parts: list[bpy.types.Object] = []
    nac_parts: list[bpy.types.Object] = []

    # 3a. fuselage_port (glTF importer may name it `fuselage.002` when mesh name differs from node name!) -> Fuselage
    known_names = {"aileron", "cannon_fairing_1", "canopy_glass", "brake_line_1", "spinner", "nav_red", "nav_green", "nav_tail"}
    for nm, obj in raw_meshes.items():
        if nm not in known_names:
            print(f"[il2m3] routing extra hull mesh {nm!r} ({len(obj.data.polygons)} tris) -> fuse_parts")
            fuse_parts.append(obj)

    # 3b. cannon_fairing_1 -> starboard fuselage, vertical fin/rudder, tailwheel fairing, inboard intake side plates
    if "cannon_fairing_1" in raw_meshes:
        for o in split_welded_islands(raw_meshes["cannon_fairing_1"], col_tmp, 0.0005, "cf"):
            mn, mx = obj_bbox(o)
            c = (mn + mx) * 0.5
            # Vertical fin & rudder (y < -5.3, z > 0.12)
            if mx.y < -5.20 and mx.z > 0.45:
                vtail_parts.append(o)
            # Inboard wing-root intake side plates (|x| in 0.70..0.92, y > 0.75)
            elif 0.68 < abs(c.x) < 0.94 and mn.y > 0.70 and mx.z < -0.15:
                nac_parts.append(o)
            else:
                fuse_parts.append(o)

    # 3c. aileron -> fuselage top/bottom, inner/outer wings + ailerons + tips, h-tail + elevators, inboard intake fairings
    if "aileron" in raw_meshes:
        for o in split_welded_islands(raw_meshes["aileron"], col_tmp, 0.0005, "ail"):
            mn, mx = obj_bbox(o)
            c = (mn + mx) * 0.5
            dx = mx.x - mn.x
            # Drop paper-thin internal span-station rib caps (dx < 0.005)
            if dx < 0.006 and len(o.data.polygons) < 400:
                bpy.data.objects.remove(o, do_unlink=True)
                continue
            # Horizontal tailplane & elevators (y < -4.9)
            if mx.y < -4.80 and mn.z > -0.10 and mx.z < 0.55 and (mx.x > 0.22 or mn.x < -0.22):
                htail_parts.append(o)
            elif mx.y < -4.80 and abs(c.x) < 0.30 and mn.z > 0.02 and mx.z < 0.42:
                htail_parts.append(o)
            # Inboard wing-root air intake fairings (|x| in 0.70..0.92, y > 0.75, z < -0.20)
            elif 0.68 < abs(c.x) < 0.94 and mn.y > 0.75 and mx.z < -0.20:
                nac_parts.append(o)
            # Main wings, ailerons, and wingtips (|x| > 0.55 or spanning full wing width)
            elif (mx.x > 1.0 or mn.x < -1.0) and mx.y > -3.20:
                wing_parts.append(o)
            else:
                fuse_parts.append(o)

    # 3d. canopy_glass -> keep ONLY island [0] (single-surface outward outer glazing!)
    # Strip islands [1..6] (the 6-quad thick inner front armour block that breaks odd ray parity!)
    canopy_full = None
    if "canopy_glass" in raw_meshes:
        c_isls = split_welded_islands(raw_meshes["canopy_glass"], col_tmp, 0.0005, "cglass")
        c_isls.sort(key=lambda o: -len(o.data.polygons))
        canopy_full = c_isls[0]
        for extra in c_isls[1:]:
            bpy.data.objects.remove(extra, do_unlink=True)

    # 3e. Spinner & nav light lenses
    spinner_obj = raw_meshes.get("spinner")
    nav_l = raw_meshes.get("nav_red")
    nav_r = raw_meshes.get("nav_green")
    nav_t = raw_meshes.get("nav_tail")

    # 3f. Partition `brake_line_1` islands:
    # KEEP: underwing nacelles, ventral radiator bath, radiator louvers, 3 prop blades,
    #       main tyres/hubs/struts/bay doors, tailwheel tyre/hub/fork, canopy greenhouse frames,
    #       6x2 exhaust manifolds, pitot tube, boarding step.
    # STRIP: ALL floating 3D decals (fin/fuselage/wing stars, white borders, tail numbers, nacelle nose digits),
    #        bogus protruding inboard tubes at |x|=0.80 behind prop disc, low-poly cockpit interior junk,
    #        and low-poly UBT gun (replaced by articulated ExteriorTurretYaw_rear/Pitch_rear!).
    prop_parts: list[bpy.types.Object] = []
    tyre_l_parts: list[bpy.types.Object] = []
    tyre_r_parts: list[bpy.types.Object] = []
    hub_l_parts: list[bpy.types.Object] = []
    hub_r_parts: list[bpy.types.Object] = []
    strut_l_parts: list[bpy.types.Object] = []
    strut_r_parts: list[bpy.types.Object] = []
    door_l_parts: list[bpy.types.Object] = []
    door_r_parts: list[bpy.types.Object] = []
    tw_tyre_parts: list[bpy.types.Object] = []
    tw_hub_parts: list[bpy.types.Object] = []
    tw_fork_parts: list[bpy.types.Object] = []
    ws_frame_parts: list[bpy.types.Object] = []
    hood_frame_parts: list[bpy.types.Object] = []
    exhaust_parts: list[bpy.types.Object] = []
    hw_metal_parts: list[bpy.types.Object] = []

    stripped_decals = 0
    stripped_junk = 0
    if "brake_line_1" in raw_meshes:
        for o in split_welded_islands(raw_meshes["brake_line_1"], col_tmp, 0.0005, "bl"):
            mn, mx = obj_bbox(o)
            c = (mn + mx) * 0.5
            dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z
            nf = len(o.data.polygons)

            # 1) STRIP ALL FLOATING 3D DECALS!
            # Fin/rudder red stars, white borders, tail numbers (|x| < 0.14, y < -6.1, z > 0.72)
            if abs(c.x) < 0.14 and mx.y < -6.10 and mn.z > 0.72:
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_decals += 1
                continue
            # Rear fuselage red stars & white borders (|x| in 0.22..0.55, y in -4.9..-3.5, z in -0.5..0.6)
            if 0.22 < abs(c.x) < 0.55 and -4.90 < c.y < -3.50 and -0.50 < c.z < 0.60:
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_decals += 1
                continue
            # Upper wing floating 3D red stars (|x| in 4.4..5.6, y in -1.2..0.0, thin sheet dz < 0.08)
            if 4.40 < abs(c.x) < 5.60 and -1.20 < c.y < 0.05 and dz < 0.09:
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_decals += 1
                continue
            # Nacelle nose tiny 3D stencil letters/numbers (|x| in 1.62..1.79, y in 1.20..1.34, z in -0.55..-0.45)
            if 1.60 < abs(c.x) < 1.80 and 1.20 < c.y < 1.35 and -0.56 < c.z < -0.44 and dy < 0.05:
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_decals += 1
                continue

            # 2) STRIP bogus inboard protruding cylinders at |x|=0.80 behind prop disc + source outer barrels (rebuilt cleanly!)
            if 0.72 < abs(c.x) < 0.88 and mn.y > 1.45 and mx.z < -0.25:
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_junk += 1
                continue
            if 2.55 < abs(c.x) < 2.85 and mn.y > 0.80 and mx.z < -0.10:
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_junk += 1
                continue

            # 3) Underwing landing gear nacelles (large ~6260-face shells at |x| in 1.35..2.05)
            if 1.35 < abs(c.x) < 2.05 and dy > 2.20 and mn.z > -0.82:
                nac_parts.append(o)
                continue

            # 4) Ventral armoured radiator bath (centerline, y in -1.35..1.05, z in -0.82..-0.48)
            if abs(c.x) < 0.48 and dy > 1.80 and -0.82 < mn.z < -0.55:
                nac_parts.append(o)
                continue

            # 5) Ventral radiator horizontal intake shutter louvers (y ≈ 0.89, z in -0.75..-0.58)
            if abs(c.x) < 0.42 and 0.80 < c.y < 1.00 and -0.78 < c.z < -0.58 and dy < 0.08:
                hw_metal_parts.append(o)
                continue

            # 6) 3x AV-5L-158 propeller blades (y in 2.82..3.12, large span)
            if 2.78 < c.y < 3.16 and max(dx, dz) > 0.70:
                prop_parts.append(o)
                continue

            # 7) Main undercarriage bay doors (|x| in 1.45..1.95, y in -0.45..0.90, z in -0.85..-0.45)
            if 1.45 < abs(c.x) < 1.95 and 0.70 < dy < 1.40 and -0.86 < mn.z < -0.50:
                (door_l_parts if c.x < 0 else door_r_parts).append(o)
                continue

            # 8) Main undercarriage tyres, concentric hubs, and twin-fork struts/oleos
            if 1.25 < abs(c.x) < 2.10 and -0.20 < c.y < 1.50 and mn.z < -0.78:
                is_left = c.x < 0
                if 0.72 < dy < 0.88 and 0.72 < dz < 0.88 and abs(dy - dz) < 0.04:
                    (tyre_l_parts if is_left else tyre_r_parts).append(o)
                elif 0.36 < dy < 0.50 and 0.36 < dz < 0.50 and abs(dy - dz) < 0.03:
                    (hub_l_parts if is_left else hub_r_parts).append(o)
                else:
                    (strut_l_parts if is_left else strut_r_parts).append(o)
                continue

            # 9) Tail undercarriage tyre, hub, and fork/axle (y < -7.0, z < 0.0)
            if abs(c.x) < 0.30 and c.y < -7.00 and mn.z < -0.15:
                if 0.36 < dy < 0.48 and 0.36 < dz < 0.48 and abs(dy - dz) < 0.03:
                    tw_tyre_parts.append(o)
                elif 0.13 < dy < 0.22 and 0.13 < dz < 0.22 and abs(dy - dz) < 0.02:
                    tw_hub_parts.append(o)
                else:
                    tw_fork_parts.append(o)
                continue

            # 10) 6x2 AM-38F exhaust stubs & ports (|x| in 0.34..0.64, y in 1.25..2.50, z in 0.02..0.28)
            if 0.34 < abs(c.x) < 0.64 and 1.24 < c.y < 2.50 and 0.02 < c.z < 0.28:
                exhaust_parts.append(o)
                continue

            # 11) Canopy greenhouse frames (nf == 320, sitting on canopy shell y in -2.48..0.05, z > 0.44)
            if abs(c.x) < 0.46 and -2.50 < mn.y and mx.y < 0.08 and mn.z > 0.44 and nf >= 280:
                # Sliding pilot hood bow frames sit between y_shifted = -1.16 and -0.60;
                # longitudinal rails and fixed windscreen/aft gunner frames stay on WindscreenFrame!
                if dy < 0.15 and -1.18 < c.y < -0.58:
                    hood_frame_parts.append(o)
                else:
                    ws_frame_parts.append(o)
                continue

            # 12) STRIP source low-poly pilot/gunner interior junk & source UBT gun (replaced cleanly!)
            if abs(c.x) < 0.48 and -3.30 < c.y < 0.05 and mn.z > -0.25:
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_junk += 1
                continue

            # 13) Remaining external hardware (pitot tube on port wing, boarding step, etc.)
            hw_metal_parts.append(o)

    print(
        f"[il2m3] partitioned brake_line_1: stripped_decals={stripped_decals} stripped_junk={stripped_junk} "
        f"nac={len(nac_parts)} prop={len(prop_parts)} tyreL={len(tyre_l_parts)}+{len(hub_l_parts)} "
        f"tyreR={len(tyre_r_parts)}+{len(hub_r_parts)} strutL={len(strut_l_parts)} strutR={len(strut_r_parts)} "
        f"doorL={len(door_l_parts)} doorR={len(door_r_parts)} tw={len(tw_tyre_parts)}+{len(tw_hub_parts)}+{len(tw_fork_parts)} "
        f"wsFrm={len(ws_frame_parts)} hoodFrm={len(hood_frame_parts)} exh={len(exhaust_parts)} hw={len(hw_metal_parts)}"
    )

    # 4. Join, weld, orient normals outward, and decimate primary airframe components cleanly
    fuse_all = join_objects(fuse_parts, "FuseAll", col_tmp)
    wing_all = join_objects(wing_parts, "WingAll", col_tmp)
    htail_all = join_objects(htail_parts, "HTailAll", col_tmp)
    vtail_all = join_objects(vtail_parts, "VTailAll", col_tmp)
    nac_all = join_objects(nac_parts, "NacellesAndRad", col_ext)

    from wave3_builder_lib import duplicate_mesh

    weld_and_orient(fuse_all, dist=0.0018, remove_internal_x_ribs=True)
    weld_and_orient(wing_all, dist=0.0018, remove_internal_x_ribs=True)
    weld_and_orient(htail_all, dist=0.0018, remove_internal_x_ribs=True)
    weld_and_orient(vtail_all, dist=0.0018, remove_internal_x_ribs=False)
    weld_and_orient(nac_all, dist=0.0015, remove_internal_x_ribs=False)

    # Preserve undecimated pristine wing & h-tail envelopes for hinged_surface ray sampling!
    col_env = bpy.data.collections.new("TmpEnv")
    scene.collection.children.link(col_env)
    wing_env = duplicate_mesh(wing_all, "WingEnv", col_env)
    htail_env = duplicate_mesh(htail_all, "HTailEnv", col_env)

    # Decimate heavily oversampled shells while keeping crisp airfoil/fuselage profiles (target ~50-54k tris total)
    decimate(fuse_all, 0.36)
    decimate(wing_all, 0.35)
    decimate(htail_all, 0.40)
    decimate(vtail_all, 0.45)
    decimate(nac_all, 0.32)

    # 5. Slice Fuselage cleanly into FuselageFront / FuselageCenter / FuselageRear around pilot & gunner cockpit
    y_cock_fwd = -0.04
    y_cock_aft = -2.48
    f_front = bisect_mesh_y(fuse_all, y_cock_fwd, True, "FuselageFront", col_ext)
    f_mid_tmp = bisect_mesh_y(fuse_all, y_cock_fwd, False, "FuseMidTmp", col_tmp)
    f_center = bisect_mesh_y(f_mid_tmp, y_cock_aft, True, "FuselageCenter", col_ext)
    f_rear = bisect_mesh_y(f_mid_tmp, y_cock_aft, False, "FuselageRear", col_ext)
    bpy.data.objects.remove(fuse_all, do_unlink=True)
    bpy.data.objects.remove(f_mid_tmp, do_unlink=True)

    # 6. Rebuild exact hinged trailing-edge control surfaces (AileronL/R, FlapL/R, ElevatorL/R, Rudder)
    tmp_mat = bpy.data.materials.new("TmpSurfMat")

    # 6a. Ailerons on swept outer wings: |x| in [3.98, 6.84], chord fraction 0.72
    ail_r0_l, ail_t0_l = chord_fraction_hinge([wing_env], -1.0, 3.98, 6.84, 0.72, y_probe=-0.60)
    ail_r0_r, ail_t0_r = chord_fraction_hinge([wing_env], +1.0, 3.98, 6.84, 0.72, y_probe=-0.60)
    ail_hy_root = 0.5 * (ail_r0_l + ail_r0_r)
    ail_hy_tip = 0.5 * (ail_t0_l + ail_t0_r)
    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1.0, 3.98, 6.84, ail_hy_root, ail_hy_tip,
        [wing_all], [wing_env], col_ext, tmp_mat,
        gap=0.008, end_gap=0.010, n_span=14, n_chord=8, envelope_min_nz=0.25,
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1.0, 3.98, 6.84, ail_hy_root, ail_hy_tip,
        [wing_all], [wing_env], col_ext, tmp_mat,
        gap=0.008, end_gap=0.010, n_span=14, n_chord=8, envelope_min_nz=0.25,
    )

    # 6b. Underwing landing flaps on inner wing: |x| in [0.68, 3.88], chord fraction 0.78 (clears nacelle!)
    flp_r0_l, flp_t0_l = chord_fraction_hinge([wing_env], -1.0, 0.68, 3.88, 0.78, y_probe=-0.30)
    flp_r0_r, flp_t0_r = chord_fraction_hinge([wing_env], +1.0, 0.68, 3.88, 0.78, y_probe=-0.30)
    flp_hy_root = 0.5 * (flp_r0_l + flp_r0_r)
    flp_hy_tip = 0.5 * (flp_t0_l + flp_t0_r)
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1.0, 0.68, 3.88, flp_hy_root, flp_hy_tip,
        [wing_all], [wing_env], col_ext, tmp_mat,
        gap=0.008, end_gap=0.010, n_span=12, n_chord=8, envelope_min_nz=0.25,
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1.0, 0.68, 3.88, flp_hy_root, flp_hy_tip,
        [wing_all], [wing_env], col_ext, tmp_mat,
        gap=0.008, end_gap=0.010, n_span=12, n_chord=8, envelope_min_nz=0.25,
    )

    # 6c. Elevators on horizontal tailplane: |x| in [0.28, 2.38], chord fraction 0.58
    el_r0_l, el_t0_l = chord_fraction_hinge([htail_env], -1.0, 0.28, 2.38, 0.58, y_probe=-6.85)
    el_r0_r, el_t0_r = chord_fraction_hinge([htail_env], +1.0, 0.28, 2.38, 0.58, y_probe=-6.85)
    el_hy_root = 0.5 * (el_r0_l + el_r0_r)
    el_hy_tip = 0.5 * (el_t0_l + el_t0_r)
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.28, 2.38, el_hy_root, el_hy_tip,
        [htail_all], [htail_env], col_ext, tmp_mat,
        gap=0.006, end_gap=0.008, n_span=12, n_chord=8, envelope_min_nz=0.25,
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.28, 2.38, el_hy_root, el_hy_tip,
        [htail_all], [htail_env], col_ext, tmp_mat,
        gap=0.006, end_gap=0.008, n_span=12, n_chord=8, envelope_min_nz=0.25,
    )

    for eo in list(col_env.objects):
        bpy.data.objects.remove(eo, do_unlink=True)
    bpy.data.collections.remove(col_env)

    def tuck_cove_inside_skin(cove: bpy.types.Object, host: bpy.types.Object, inset: float = 0.008) -> None:
        if cove is None or host is None or len(cove.data.vertices) == 0:
            return
        hv = [host.matrix_world @ v.co for v in host.data.vertices]
        hp = [list(p.vertices) for p in host.data.polygons]
        hbvh = BVHTree.FromPolygons(hv, hp)
        mw_c = cove.matrix_world
        mwi_c = mw_c.inverted()
        for v in cove.data.vertices:
            wp = mw_c @ v.co
            hi = lo = None
            for dy_probe in (0.0, 0.03, 0.07):
                hi = hbvh.ray_cast(Vector((wp.x, wp.y + dy_probe, wp.z + 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)[0]
                lo = hbvh.ray_cast(Vector((wp.x, wp.y + dy_probe, wp.z - 2.0)), Vector((0.0, 0.0, 1.0)), 4.0)[0]
                if hi is not None and lo is not None:
                    break
            if hi is not None and lo is not None and hi.z > lo.z + 2.0 * inset:
                new_z = max(lo.z + inset, min(hi.z - inset, wp.z))
                if new_z != wp.z:
                    wp.z = new_z
                    v.co = mwi_c @ wp
        cove.data.update()

    for cove_o in (surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove):
        tuck_cove_inside_skin(cove_o, wing_all)
    for cove_o in (surf_el_l.cove, surf_el_r.cove):
        tuck_cove_inside_skin(cove_o, htail_all)

    # 6d. Vertical fin & rudder sliced cleanly along straight vertical rudder hinge Y = -6.86
    vt_mn, vt_mx = obj_bbox(vtail_all)
    fin_obj, rudder_obj, rudder_axis, rudder_piv = rebuild_vertical_rudder(
        vtail_all, y_hinge=-6.86, z_min=vt_mn.z, z_max=vt_mx.z, col=col_ext, gap=0.005,
    )
    bpy.data.objects.remove(vtail_all, do_unlink=True)

    # Tag all painted airframe surfaces before joining static wings + htail + nacelles + coves
    for o in (f_front, f_center, f_rear):
        set_tag_attribute(o, 0)
    for o in (
        wing_all, surf_ail_l.obj, surf_ail_r.obj, surf_flp_l.obj, surf_flp_r.obj,
        surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove,
    ):
        set_tag_attribute(o, 1)
    for o in (htail_all, surf_el_l.obj, surf_el_r.obj, surf_el_l.cove, surf_el_r.cove):
        set_tag_attribute(o, 2)
    for o in (fin_obj, rudder_obj):
        set_tag_attribute(o, 3)
    set_tag_attribute(nac_all, 4)

    # Keep wings + htail + nacelles + coves under ExteriorStatic (preserving per-face part_tag!)
    move_to_col(wing_all, col_ext)
    move_to_col(htail_all, col_ext)
    ext_static = join_objects(
        [
            wing_all, htail_all, nac_all,
            surf_ail_l.cove, surf_ail_r.cove,
            surf_flp_l.cove, surf_flp_r.cove,
            surf_el_l.cove, surf_el_r.cove,
        ],
        "ExteriorStatic",
        col_ext,
    )
    bpy.data.materials.remove(tmp_mat, do_unlink=True)

    # 7. Split single-surface Canopy glass into fixed Canopy (windscreen + aft gunner canopy) and sliding CanopyHoodGlass
    # Sliding pilot hood spans y in [-1.14, -0.61] (exact frame arch locations after datum shift!)
    y_hood_fwd = -0.615
    y_hood_aft = -1.140
    if canopy_full is not None:
        weld_and_orient(canopy_full, dist=0.001)
        decimate(canopy_full, 0.42)
        can_fwd = bisect_mesh_y(canopy_full, y_hood_fwd, True, "CanopyFwd", col_tmp)
        can_mid_tmp = bisect_mesh_y(canopy_full, y_hood_fwd, False, "CanopyMidTmp", col_tmp)
        canopy_hood_glass = bisect_mesh_y(can_mid_tmp, y_hood_aft, True, "CanopyHoodGlass", col_ext)
        can_aft = bisect_mesh_y(can_mid_tmp, y_hood_aft, False, "CanopyAft", col_tmp)
        canopy_glass = join_objects([can_fwd, can_aft], "Canopy", col_ext)
        bpy.data.objects.remove(canopy_full, do_unlink=True)
        bpy.data.objects.remove(can_mid_tmp, do_unlink=True)
        # Verify outward normals on canopy glass
        for cg in (canopy_glass, canopy_hood_glass):
            bm = bmesh.new()
            bm.from_mesh(cg.data)
            bm.normal_update()
            for f in bm.faces:
                fc = f.calc_center_median()
                outward = Vector((fc.x, (fc.y - (-0.85)) * 0.25, fc.z - 0.52))
                if f.normal.dot(outward) < 0.0:
                    f.normal_flip()
            bm.to_mesh(cg.data)
            bm.free()
            cg.data.update()
            ensure_box_uvs(cg)
            set_smooth_shading(cg)
    else:
        raise RuntimeError("canopy_glass mesh missing from source GLB")

    # 8. Join & clean hardware, gear, prop, frames, exhausts
    prop_mesh = join_objects(prop_parts, "PropellerBlades", col_ext) if prop_parts else None
    tyre_l_mesh = join_objects(tyre_l_parts, "TyreMeshL", col_ext) if tyre_l_parts else None
    tyre_r_mesh = join_objects(tyre_r_parts, "TyreMeshR", col_ext) if tyre_r_parts else None
    hub_l_mesh = join_objects(hub_l_parts, "HubMeshL", col_ext) if hub_l_parts else None
    hub_r_mesh = join_objects(hub_r_parts, "HubMeshR", col_ext) if hub_r_parts else None
    strut_l_mesh = join_objects(strut_l_parts, "StrutMeshL", col_ext) if strut_l_parts else None
    strut_r_mesh = join_objects(strut_r_parts, "StrutMeshR", col_ext) if strut_r_parts else None
    door_l_mesh = join_objects(door_l_parts, "GearDoorMeshL", col_ext) if door_l_parts else None
    door_r_mesh = join_objects(door_r_parts, "GearDoorMeshR", col_ext) if door_r_parts else None
    tw_tyre_mesh = join_objects(tw_tyre_parts, "TailWheelMesh", col_ext) if tw_tyre_parts else None
    tw_hub_mesh = join_objects(tw_hub_parts, "TailWheelHubMesh", col_ext) if tw_hub_parts else None
    tw_fork_mesh = join_objects(tw_fork_parts, "TailGearForkMesh", col_ext) if tw_fork_parts else None
    ws_frame_mesh = join_objects(ws_frame_parts, "WindscreenFrame", col_ext) if ws_frame_parts else None
    hood_frame_mesh = join_objects(hood_frame_parts, "CanopyHoodFrame", col_ext) if hood_frame_parts else None
    exhaust_mesh = join_objects(exhaust_parts, "ExhaustStacks", col_ext) if exhaust_parts else None
    hw_mesh = join_objects(hw_metal_parts, "ExteriorHardware", col_ext) if hw_metal_parts else None

    for m, r in (
        (prop_mesh, 0.20),
        (tyre_l_mesh, 0.34), (tyre_r_mesh, 0.34), (tw_tyre_mesh, 0.34),
        (ws_frame_mesh, 0.40), (hood_frame_mesh, 0.40),
        (spinner_obj, 0.55),
    ):
        if m is not None:
            weld_and_orient(m, dist=0.001)
            decimate(m, r)
            ensure_box_uvs(m)

    for m in (
        hub_l_mesh, hub_r_mesh, strut_l_mesh, strut_r_mesh, door_l_mesh, door_r_mesh,
        tw_hub_mesh, tw_fork_mesh, exhaust_mesh, hw_mesh, nav_l, nav_r, nav_t,
    ):
        if m is not None:
            weld_and_orient(m, dist=0.0008)
            ensure_box_uvs(m)

    # 9. Pack shared UV atlas, bake 4K world buffers + 2K Cycles AO, run 4K VVS skin synthesizer
    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        surf_ail_l.obj, surf_ail_r.obj,
        surf_flp_l.obj, surf_flp_r.obj,
        surf_el_l.obj, surf_el_r.obj,
        rudder_obj,
    ]
    pack_shared_uv_atlas(painted, margin=0.0022)
    bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "il2m3", size=4096, ao_size=2048, ao_samples=20)
    subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])

    mats = create_common_materials(TEX_DIR, "il2m3", load_airframe=True)
    # VVS AMT-4 matte-satin olive-green canopy framing & spinner matching camouflage
    mats["canopy_frame"] = make_material("il2m3_canopy_frame", (0.19, 0.24, 0.14), metallic=0.08, roughness=0.52)
    mats["spinner_vvs"] = make_material("il2m3_spinner_vvs", (0.16, 0.21, 0.13), metallic=0.10, roughness=0.45)
    mats["vvs_bay_door"] = make_material("il2m3_bay_door", (0.38, 0.49, 0.56), metallic=0.06, roughness=0.58)
    mats["nav_red"] = make_material("nav_red", (0.75, 0.05, 0.04), roughness=0.18, emission=(0.9, 0.08, 0.05, 0.35))
    mats["nav_green"] = make_material("nav_green", (0.04, 0.72, 0.12), roughness=0.18, emission=(0.06, 0.85, 0.18, 0.35))
    mats["nav_white"] = make_material("nav_white", (0.90, 0.90, 0.86), roughness=0.18, emission=(0.95, 0.95, 0.88, 0.35))

    for o in painted:
        apply_material(o, mats["airframe"])
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood_glass, mats["glass"])
    if ws_frame_mesh:
        apply_material(ws_frame_mesh, mats["canopy_frame"])
    if hood_frame_mesh:
        apply_material(hood_frame_mesh, mats["canopy_frame"])
    if spinner_obj:
        move_to_col(spinner_obj, col_ext)
        apply_material(spinner_obj, mats["spinner_vvs"])
    if prop_mesh:
        apply_material(prop_mesh, mats["prop_blade"])
    if exhaust_mesh:
        apply_material(exhaust_mesh, mats["hot_steel"])
    if hw_mesh:
        apply_material(hw_mesh, mats["metal_strut"])
    for o in (tyre_l_mesh, tyre_r_mesh, tw_tyre_mesh):
        if o:
            apply_material(o, mats["tyre"])
    for o in (hub_l_mesh, hub_r_mesh, tw_hub_mesh):
        if o:
            apply_material(o, mats["metal_hub"])
    for o in (strut_l_mesh, strut_r_mesh, tw_fork_mesh):
        if o:
            apply_material(o, mats["metal_strut"])
    for o in (door_l_mesh, door_r_mesh):
        if o:
            apply_material(o, mats["vvs_bay_door"])

    # Nav light lenses
    for o, nm, mat in ((nav_l, "NavLightLeft", mats["nav_red"]), (nav_r, "NavLightRight", mats["nav_green"]), (nav_t, "NavLightTail", mats["nav_white"])):
        if o:
            o.name = nm
            move_to_col(o, col_ext)
            apply_material(o, mat)

    # 10. Build crisp outer-wing 2x VYa-23 + 2x ShKAS guns, articulated rear UBT gunner, and radio mast
    wing_guns_obj, gun_muzzles = build_wing_guns(ext_static, col_ext, mats["gun_metal"])
    ubt_pivot = Vector((0.0, -2.075, 0.745))
    ubt_barrel_len = 0.88
    build_rear_gunner_ubt(col_ext, mats, pivot=ubt_pivot, barrel_len=ubt_barrel_len)
    build_antenna_mast(col_ext, mats["canopy_frame"], f_rear)

    # 11. Propeller hierarchy centered precisely on thrust axis (0.0, y_prop, 0.0)
    prop_y = obj_center(prop_mesh).y if prop_mesh else 2.97
    prop_piv = Vector((0.0, prop_y, 0.0))
    prop_emp = empty_node("Propeller", prop_piv, col_ext)
    if spinner_obj:
        spinner_obj.name = "Spinner"
        repivot_and_parent(spinner_obj, prop_piv, prop_emp)
    if prop_mesh:
        repivot_and_parent(prop_mesh, prop_piv, prop_emp)

    # 12. Sliding CanopyHood hierarchy
    hood_piv = obj_center(canopy_hood_glass)
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    repivot_and_parent(canopy_hood_glass, hood_piv, ch)
    if hood_frame_mesh:
        repivot_and_parent(hood_frame_mesh, hood_piv, ch)
    else:
        empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=ch)

    # 13. Articulated Landing Gear hierarchies (aft-folding into twin underwing nacelles!)
    wheel_report: dict[str, dict] = {}
    for side, tyre, hub, strut, door, sx in (
        ("L", tyre_l_mesh, hub_l_mesh, strut_l_mesh, door_l_mesh, -1.703),
        ("R", tyre_r_mesh, hub_r_mesh, strut_r_mesh, door_r_mesh, 1.703),
    ):
        wh_piv = obj_center(tyre) if tyre else Vector((sx, 0.769, -1.686))
        # Main gear trunnion sits right inside the front of the underwing nacelle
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
            mn, mx = obj_bbox(tyre)
            wheel_report[f"main_{side}"] = {
                "center_B": [round(v, 4) for v in wh_piv],
                "ry": round(0.5 * (mx.y - mn.y), 4),
                "rz": round(0.5 * (mx.z - mn.z), 4),
                "bottom_z": round(mn.z, 4),
            }
            repivot_and_parent(tyre, wh_piv, th)
        if hub:
            repivot_and_parent(hub, wh_piv, th)
        if door:
            dpiv = obj_center(door)
            gd = empty_node(f"GearDoors{side}", dpiv, col_ext, parent=asm)
            repivot_and_parent(door, dpiv, gd)

    tw_piv = obj_center(tw_tyre_mesh) if tw_tyre_mesh else Vector((0.0, -7.700, -0.304))
    tw_top = Vector((0.0, -7.65, -0.02))
    twa = empty_node("GearAssemblyTail", tw_top, col_ext)
    twm = empty_node("GearTail", tw_top, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", tw_piv, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tww)
    if tw_fork_mesh:
        repivot_and_parent(tw_fork_mesh, tw_top, twm)
    if tw_tyre_mesh:
        mn, mx = obj_bbox(tw_tyre_mesh)
        wheel_report["tail"] = {
            "center_B": [round(v, 4) for v in tw_piv],
            "ry": round(0.5 * (mx.y - mn.y), 4),
            "rz": round(0.5 * (mx.z - mn.z), 4),
            "bottom_z": round(mn.z, 4),
        }
        repivot_and_parent(tw_tyre_mesh, tw_piv, twh)
    if tw_hub_mesh:
        repivot_and_parent(tw_hub_mesh, tw_piv, twh)

    # 14. Cockpit & contract stubs (placed cleanly inside pilot cockpit well)
    empty_node("CockpitInterior", (0.0, -0.74, 0.55), col_cock)
    empty_node("CockpitStatic", (0.0, -0.74, 0.55), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 1.40, 0.10), col_ext)
    add_fallback_floor(col_cock, mats, center=(0.0, -0.74, 0.02), size=(0.56, 0.90, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, -0.18, 0.56))

    # Remove temporary import collection
    bpy.data.collections.remove(col_tmp)

    # Measure lower-wing surface Z at candidate ordnance stations (for exact loadouts.json!)
    wing_pts = [ext_static.matrix_world @ v.co for v in ext_static.data.vertices]
    pylon_z: dict[str, float] = {}
    for xq in (1.15, 2.25, 3.05, 3.55, 4.15, 4.65):
        band = [p.z for p in wing_pts if abs(p.x - xq) < 0.08 and -0.40 < p.y < 0.40]
        if band:
            pylon_z[f"x={xq:.2f}"] = round(min(band), 4)

    # Save .blend and export LOD0 GLB
    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)

    kinematics_summary = {
        "AileronL": {"godot_axis": godot_axis(surf_ail_l.axis), "pivot_B": [round(v, 4) for v in surf_ail_l.pivot]},
        "AileronR": {"godot_axis": godot_axis(surf_ail_r.axis), "pivot_B": [round(v, 4) for v in surf_ail_r.pivot]},
        "FlapL": {"godot_axis": godot_axis(surf_flp_l.axis), "pivot_B": [round(v, 4) for v in surf_flp_l.pivot]},
        "FlapR": {"godot_axis": godot_axis(surf_flp_r.axis), "pivot_B": [round(v, 4) for v in surf_flp_r.pivot]},
        "ElevatorL": {"godot_axis": godot_axis(surf_el_l.axis), "pivot_B": [round(v, 4) for v in surf_el_l.pivot]},
        "ElevatorR": {"godot_axis": godot_axis(surf_el_r.axis), "pivot_B": [round(v, 4) for v in surf_el_r.pivot]},
        "Rudder": {"godot_axis": godot_axis(rudder_axis), "pivot_B": [round(v, 4) for v in rudder_piv]},
        "wheels": wheel_report,
        "guns_B": gun_muzzles,
        "ubt_pivot_B": [round(v, 4) for v in ubt_pivot],
        "ubt_barrel_len": ubt_barrel_len,
        "wing_lower_z": pylon_z,
    }
    print("[il2m3] KINEMATICS=" + json.dumps(kinematics_summary))

    mn_all = Vector((1e9, 1e9, 1e9))
    mx_all = Vector((-1e9, -1e9, -1e9))
    for o in bpy.data.objects:
        if o.type == "MESH" and len(o.data.vertices) > 0:
            mn, mx = obj_bbox(o)
            for i in range(3):
                mn_all[i] = min(mn_all[i], mn[i])
                mx_all[i] = max(mx_all[i], mx[i])
    tris = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(
        f"[il2m3] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    main()
