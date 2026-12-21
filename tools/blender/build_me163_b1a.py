"""Build the Messerschmitt Me 163 B-1a Komet exterior from CC BY 4.0 me163b.dae.

Adapts `art/reference-models/me163-b1a-vonberlichingen/source/me163b.dae` into
the Iron Skies frame (+Y nose, +X starboard, +Z up, 9.33 m span, 6.03 m length):
- Smooth Catmull-Clark fuselage & swept wings with exact geometric plane bisection
  (`bmesh.ops.bisect_plane`) — zero centroid sawtooth tears.
- `FuselageFront` cleanly bisected forward of the cockpit tub (`y >= 1.54 m`) with
  a smoothed sloping nose crown (`-4.5 deg` over-nose cockpit sightline).
- Continuous swept outboard elevons (`AileronL/R`, `|x|=1.90..4.35 m`, `+11.8 deg`
  swept hinge line, fixed rounded wingtips outboard) and inboard trailing-edge trim
  flaps (`ElevatorL/R`, `|x|=0.65..1.90 m`) built with `hinged_surface.py`
  (`rebuild_trailing_surface` circular-nose hinges + sealed wing coves + exact
  midspan hinge pivots).
- Authentic underwing ventral split landing flaps (`FlapL/R`, `|x|=0.68..2.10 m`).
- Tall vertical `Fin` + cleanly bisected `Rudder` with sealed sternpost cove and
  rounded hinge nose on the true vertical sternpost (`y = -2.350 m`).
- Framed streamlined teardrop bubble canopy (`Canopy`, `CanopyHoodGlass`,
  `CanopyHoodFrame`, `WindscreenFrame`), dorsal aerial mast relocated cleanly aft
  of the canopy, historical-scale port wing LE pitot probe, HWK 109-509A rocket
  nozzle, jettisonable 2-wheel takeoff dolly, ventral skid, and rubber tailwheel.
- 100% original JG 400 RLM 81/82/76 "White 14" PBR paint (Protected ADR-0015).
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import loft, mesh_object  # noqa: E402
from hinged_surface import Envelope, godot_axis, rebuild_trailing_surface  # noqa: E402
from wave3_builder_lib import (  # noqa: E402
    add_fallback_floor,
    add_needle_stubs,
    apply_material,
    bake_buffers_and_ao,
    create_common_materials,
    empty_node,
    export_aircraft_glb,
    join_objects,
    pack_shared_uv_atlas,
    repivot_and_parent,
    set_smooth_shading,
    set_tag_attribute,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC_DAE = os.path.join(ROOT, "art/reference-models/me163-b1a-vonberlichingen/source/me163b.dae")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/me163-b1a/model/me163-b1a_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/me163-b1a/me163-b1a.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/me163-b1a/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-me163-b1a/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_me163_b1a_skin.py")

# Authoritative exterior cockpit/canopy stations (Blender frame: +Y forward, +Z up)
FUSE_FRONT_Y = 1.540
FUSE_REAR_Y = -0.900
CANOPY_TAIL_Y = 0.080
CANOPY_BOW_Y = 1.140
CANOPY_FOOT_Y = 1.535
RUDDER_HINGE_Y = -2.350
RUDDER_BASE_Z = 0.340


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


def copy_obj(src: bpy.types.Object, name: str, col: bpy.types.Collection) -> bpy.types.Object:
    me = src.data.copy()
    me.name = name
    o = bpy.data.objects.new(name, me)
    o.matrix_world = src.matrix_world.copy()
    col.objects.link(o)
    return o


def bisect_clip(
    src: bpy.types.Object,
    name: str,
    planes: list[tuple[tuple[float, float, float], tuple[float, float, float]]],
    col: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
    fill_cuts: bool = False,
) -> bpy.types.Object:
    """Create a copy of *src* clipped cleanly to the positive half-space of each (co, no) plane."""
    bm = bmesh.new()
    bm.from_mesh(src.data)
    bm.transform(src.matrix_world)
    for plane_co, plane_no in planes:
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        if not geom:
            break
        bmesh.ops.bisect_plane(
            bm,
            geom=geom,
            plane_co=plane_co,
            plane_no=plane_no,
            clear_inner=True,
            clear_outer=False,
            use_snap_center=False,
        )
        if fill_cuts:
            bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    set_smooth_shading(o)
    if keep_normals_from is not None and len(o.data.vertices) > 0:
        mod = o.modifiers.new("TransferNrm", "DATA_TRANSFER")
        mod.object = keep_normals_from
        mod.use_loop_data = True
        mod.data_types_loops = {"CUSTOM_NORMAL"}
        mod.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return o


def bisect_remove_region(
    obj: bpy.types.Object,
    planes_inside: list[tuple[tuple[float, float, float], tuple[float, float, float]]],
) -> int:
    """Exact plane-bisect *obj* along all planes, then delete faces strictly inside all half-spaces."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    mw = obj.matrix_world.copy()
    mwi = mw.inverted()
    bm.transform(mw)
    norm_planes = [(Vector(co), Vector(no).normalized()) for co, no in planes_inside]
    for co, no in norm_planes:
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        if not geom:
            break
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no)
    drop = []
    for f in bm.faces:
        c = f.calc_center_median()
        if all((c - co).dot(no) > 1e-5 for co, no in norm_planes):
            drop.append(f)
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    bm.transform(mwi)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return len(drop)


def make_wheel(name: str, center: Vector, radius: float, width: float, col: bpy.types.Collection) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=32, radius1=radius, radius2=radius, depth=width)
    bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "Y"), verts=bm.verts)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(center), verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    set_smooth_shading(o)
    return o


def make_strut(name: str, p0: Vector, p1: Vector, radius: float, col: bpy.types.Collection,
               r2: float | None = None, segments: int = 16) -> bpy.types.Object:
    dv = p1 - p0
    length = dv.length
    mid = (p0 + p1) * 0.5
    rot = dv.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segments,
        radius1=radius, radius2=radius if r2 is None else r2, depth=length,
    )
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ rot, verts=bm.verts)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    set_smooth_shading(o)
    return o


def build_swept_frame_tube(
    name: str,
    pts: list[Vector],
    w_half: float,
    h_half: float,
    inward_fn,
    col: bpy.types.Collection,
    mat: bpy.types.Material | None = None,
) -> bpy.types.Object:
    """Sweep a crisp beveled rectangular section along a 3D curve (for canopy/windscreen frames)."""
    prof = [
        (-w_half, -h_half * 0.35),
        (-w_half * 0.65, -h_half),
        (w_half * 0.65, -h_half),
        (w_half, -h_half * 0.35),
        (w_half, h_half * 0.65),
        (w_half * 0.65, h_half),
        (-w_half * 0.65, h_half),
        (-w_half, h_half * 0.65),
    ]
    n_pts = len(pts)
    n_p = len(prof)
    verts = []
    prev_v = None
    for i, p in enumerate(pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        raw_v = Vector(inward_fn(p)).normalized()
        v = raw_v - t * raw_v.dot(t)
        if v.length_squared < 1e-8:
            v = prev_v if prev_v is not None else Vector((0.0, 0.0, -1.0))
        else:
            v.normalize()
        if prev_v is not None and v.dot(prev_v) < 0.0:
            v = -v
        prev_v = v
        u = t.cross(v).normalized()
        v = u.cross(t).normalized()
        for pu, pv in prof:
            verts.append(tuple(p + u * pu + v * pv))
    faces = [
        (i * n_p + j, i * n_p + (j + 1) % n_p, (i + 1) * n_p + (j + 1) % n_p, (i + 1) * n_p + j)
        for i in range(n_pts - 1)
        for j in range(n_p)
    ]
    faces.append(tuple(range(n_p - 1, -1, -1)))
    base_last = (n_pts - 1) * n_p
    faces.append(tuple(base_last + j for j in range(n_p)))
    return mesh_object(name, verts, faces, col, mat, smooth=True, split_angle_deg=35.0)


def fair_nose_and_cockpit_hull(fuse_obj: bpy.types.Object) -> None:
    """Smoothly fair out the redundant solid canopy bump in me163b.dae forward of the windscreen.

    In the raw DAE, the solid fuselage top stayed at z=0.814 at y=1.50 (only 6 mm below pilot
    eye z=0.820). Lowering the crown smoothly to z=0.752 at y=1.54 and blending C1 into the
    untouched nose by y=1.96 gives a sleek historical Me 163 B-1a sloping nose (-4.5 deg
    over-nose sightline) and seats the teardrop canopy cleanly.
    """
    me = fuse_obj.data
    for v in me.vertices:
        y, z = v.co.y, v.co.z
        if z <= 0.62:
            continue
        if 1.48 <= y <= 1.96:
            # Smoothstep fade from 1 at y<=1.54 to 0 at y>=1.96
            t = max(0.0, min(1.0, (y - 1.54) / (1.96 - 1.54)))
            s = 1.0 - t * t * (3.0 - 2.0 * t)
            # Target crown drop: ~58 mm at y=1.54, scaled smoothly by height above z=0.62
            h_frac = max(0.0, min(1.0, (z - 0.62) / 0.22))
            v.co.z -= 0.060 * s * (h_frac ** 1.15)
        elif 0.12 <= y < 1.48:
            # Recess the solid fuselage crown inside the cockpit bay below the canopy sill
            t_aft = max(0.0, min(1.0, (y - 0.12) / 0.22))
            s_aft = t_aft * t_aft * (3.0 - 2.0 * t_aft)
            h_frac = max(0.0, min(1.0, (z - 0.62) / 0.23))
            v.co.z -= 0.060 * s_aft * (h_frac ** 1.15)
    me.update()


def build_bvh_from_obj(obj: bpy.types.Object) -> BVHTree:
    obj.data.calc_loop_triangles()
    mw = obj.matrix_world
    verts = [mw @ v.co for v in obj.data.vertices]
    tris = [tuple(t.vertices) for t in obj.data.loop_triangles]
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def canopy_sill_and_crown(y: float, fuse_bvh: BVHTree) -> tuple[float, float, float]:
    """Return (sill_half_w, sill_z, crown_z) for the Me 163 B-1a teardrop bubble canopy at *y*."""
    # Exact longitudinal profile:
    # - Forward windscreen foot at y = 1.535 meeting nose crown z = 0.752
    # - Windscreen arch bow at y = 1.140, crown z = 1.018
    # - Peak bubble crown above pilot eye (y = 0.880, z = 1.048 -> 228 mm headroom)
    # - Smooth teardrop taper aft to y = 0.080 meeting dorsal spine z = 0.782
    u = max(0.0, min(1.0, (y - CANOPY_TAIL_Y) / (CANOPY_FOOT_Y - CANOPY_TAIL_Y)))
    # Asymmetric teardrop bump peaking near u = 0.56 (y ~ 0.90)
    if u <= 0.56:
        t = u / 0.56
        bump = math.sin(t * math.pi * 0.5) ** 1.35
    else:
        t = (1.0 - u) / 0.44
        bump = math.sin(t * math.pi * 0.5) ** 0.78

    # Query exact fuselage spine height at y so the teardrop meets the fuselage seamlessly
    ht, _, _, _ = fuse_bvh.ray_cast(Vector((0.0, y, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)
    spine_z = float(ht.z) if ht is not None else 0.76
    crown_z = spine_z + 0.275 * bump
    if y >= CANOPY_FOOT_Y - 0.004:
        crown_z = spine_z + 0.002

    # Sill Z follows the smooth cockpit rim (~0.625 mid-cabin rising gently to nose/tail blend)
    sill_z = 0.620 + 0.135 * (1.0 - bump) ** 1.5
    sill_z = min(sill_z, crown_z - 0.012) if u not in (0.0, 1.0) else spine_z

    # Query exact fuselage half-width at (y, sill_z) so canopy sill sits flush on hull
    hx, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, sill_z)), Vector((-1.0, 0.0, 0.0)), 1.4)
    fuse_hw = float(abs(hx.x)) if hx is not None and abs(hx.x) > 0.03 else 0.36
    # Taper half-width cleanly to 0.04 m at teardrop apexes so ends close cleanly
    w_env = math.sin(u * math.pi) ** 0.48
    sill_hw = max(0.035, min(fuse_hw - 0.004, 0.375 * w_env))
    return sill_hw, sill_z, crown_z


def sample_canopy_section(
    y: float,
    fuse_bvh: BVHTree,
    n_arc: int = 25,
) -> list[Vector]:
    """Return *n_arc* points from starboard (+X) sill over crown to port (-X) sill at station *y*."""
    hw, sz, cz = canopy_sill_and_crown(y, fuse_bvh)
    h = max(0.006, cz - sz)
    pts: list[Vector] = []
    for i in range(n_arc):
        th = math.pi * i / (n_arc - 1)  # 0 = stbd (+X), pi/2 = crown, pi = port (-X)
        ct, st = math.cos(th), math.sin(th)
        # Slightly fuller superelliptic blown Plexiglas cross-section (p = 2.15)
        x = hw * math.copysign(abs(ct) ** 0.92, ct)
        z = sz + h * (max(0.0, st) ** 0.94)
        pts.append(Vector((x, y, z)))
    return pts


def make_teardrop_canopy(
    fuse_bvh: BVHTree,
    col: bpy.types.Collection,
    glass_mat: bpy.types.Material,
    frame_mat: bpy.types.Material,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Build single-walled outward-facing teardrop bubble canopy + real 3D frames.

    Returns (Canopy, CanopyHoodGlass, WindscreenFrame, CanopyHoodFrame).
    """
    n_arc = 29

    def loft_open_shell(name: str, ys: list[float]) -> bpy.types.Object:
        rings = [sample_canopy_section(y, fuse_bvh, n_arc=n_arc) for y in ys]
        verts = [tuple(p) for r in rings for p in r]
        faces = []
        # ys runs aft->fwd (+Y); ring runs stbd(+X)->top->port(-X).
        # Outward normal at top (+Z) requires (a, d, c, b) where a=(i,j), b=(i,j+1), c=(i+1,j+1), d=(i+1,j).
        for i in range(len(rings) - 1):
            for j in range(n_arc - 1):
                a = i * n_arc + j
                b = i * n_arc + j + 1
                c = (i + 1) * n_arc + j + 1
                d = (i + 1) * n_arc + j
                faces.append((a, d, c, b))
        obj = mesh_object(name, verts, faces, col, glass_mat, smooth=True, split_angle_deg=60.0)
        # Verify outward normals at crown point upward (+Z)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        top_faces = [f for f in bm.faces if f.calc_center_median().z > 0.90]
        if top_faces and sum(f.normal.z for f in top_faces) < 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
            bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        return obj

    # Forward fixed windscreen (`Canopy`): y in [1.140, 1.535]
    ws_ys = [CANOPY_BOW_Y + (CANOPY_FOOT_Y - CANOPY_BOW_Y) * i / 12 for i in range(13)]
    canopy_glass = loft_open_shell("Canopy", ws_ys)

    # Aft side-hinged teardrop bubble hood (`CanopyHoodGlass`): y in [0.080, 1.140]
    hood_ys = [CANOPY_TAIL_Y + (CANOPY_BOW_Y - CANOPY_TAIL_Y) * i / 20 for i in range(21)]
    hood_glass = loft_open_shell("CanopyHoodGlass", hood_ys)

    # Real 3D `WindscreenFrame`: front sill perimeter + fixed forward arch bow at y=1.140
    ws_parts: list[bpy.types.Object] = []
    bow_pts = sample_canopy_section(CANOPY_BOW_Y, fuse_bvh, n_arc=n_arc)
    ws_parts.append(build_swept_frame_tube(
        "WSArchBow", bow_pts, 0.011, 0.010,
        lambda p: (Vector((0.0, CANOPY_BOW_Y, 0.60)) - p), col, frame_mat,
    ))
    foot_pts = sample_canopy_section(CANOPY_FOOT_Y, fuse_bvh, n_arc=15)
    ws_parts.append(build_swept_frame_tube(
        "WSFootTrim", foot_pts, 0.009, 0.008,
        lambda p: Vector((0.0, -0.3, -1.0)), col, frame_mat,
    ))
    for side in (-1, 1):
        idx = 0 if side > 0 else n_arc - 1
        sill_pts = [sample_canopy_section(y, fuse_bvh, n_arc=n_arc)[idx] for y in ws_ys]
        ws_parts.append(build_swept_frame_tube(
            f"WSSill{'R' if side > 0 else 'L'}", sill_pts, 0.010, 0.009,
            lambda _p, s=side: Vector((-s * 0.8, 0.0, -0.6)), col, frame_mat,
        ))
    ws_frame = join_objects(ws_parts, "WindscreenFrame", col)

    # Real 3D `CanopyHoodFrame`: hood sill rails + mating front bow + rear teardrop hoop + starboard hinges
    hd_parts: list[bpy.types.Object] = []
    hd_bow_pts = sample_canopy_section(CANOPY_BOW_Y - 0.014, fuse_bvh, n_arc=n_arc)
    hd_parts.append(build_swept_frame_tube(
        "HoodFrontBow", hd_bow_pts, 0.010, 0.009,
        lambda p: (Vector((0.0, CANOPY_BOW_Y - 0.014, 0.60)) - p), col, frame_mat,
    ))
    rear_hoop_y = 0.340
    rear_hoop_pts = sample_canopy_section(rear_hoop_y, fuse_bvh, n_arc=n_arc)
    hd_parts.append(build_swept_frame_tube(
        "HoodRearHoop", rear_hoop_pts, 0.010, 0.009,
        lambda p: (Vector((0.0, rear_hoop_y, 0.60)) - p), col, frame_mat,
    ))
    for side in (-1, 1):
        idx = 0 if side > 0 else n_arc - 1
        sill_pts = [sample_canopy_section(y, fuse_bvh, n_arc=n_arc)[idx] for y in hood_ys]
        hd_parts.append(build_swept_frame_tube(
            f"HoodSill{'R' if side > 0 else 'L'}", sill_pts, 0.011, 0.010,
            lambda _p, s=side: Vector((-s * 0.8, 0.0, -0.6)), col, frame_mat,
        ))
    # Starboard side-hinge barrels (Komet bubble hood hinged on starboard side!)
    for hy in (0.48, 0.96):
        sp = sample_canopy_section(hy, fuse_bvh, n_arc=n_arc)[0]
        hd_parts.append(make_strut(
            f"HoodHinge_{hy:.2f}",
            sp + Vector((0.006, -0.028, 0.004)),
            sp + Vector((0.006, +0.028, 0.004)),
            0.007, col, segments=12,
        ))
    hood_frame = join_objects(hd_parts, "CanopyHoodFrame", col)
    return canopy_glass, hood_glass, ws_frame, hood_frame


def build_rudder_and_fin_cove(
    fuse_all: bpy.types.Object,
    col: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object, Vector, Vector]:
    """Build exact plane-bisected Rudder with circular hinge nose + sealed Fin sternpost cove."""
    # Rudder: y <= RUDDER_HINGE_Y, z >= RUDDER_BASE_Z
    rudder = bisect_clip(
        fuse_all, "Rudder",
        [
            ((0.0, RUDDER_HINGE_Y, 0.0), (0.0, -1.0, 0.0)),
            ((0.0, 0.0, RUDDER_BASE_Z), (0.0, 0.0, 1.0)),
        ],
        col, keep_normals_from=fuse_all,
    )
    # Measure exact half-width along the vertical sternpost at y = RUDDER_HINGE_Y
    zs = [RUDDER_BASE_Z + i * (1.635 - RUDDER_BASE_Z) / 18 for i in range(19)]
    nose_rings = []
    cove_rings = []
    arc_ang = [math.radians(a) for a in (-90, -60, -30, 0, 30, 60, 90)]
    bm_r = bmesh.new()
    bm_r.from_mesh(rudder.data)
    for z in zs:
        near = [abs(v.co.x) for v in bm_r.verts if abs(v.co.y - RUDDER_HINGE_Y) < 0.03 and abs(v.co.z - z) < 0.07]
        hw = max(0.018, min(0.088, max(near) if near else 0.045))
        # Circular nose centered at (0, RUDDER_HINGE_Y, z) extending forward to y = RUDDER_HINGE_Y + hw
        ring = [(hw * math.sin(a), RUDDER_HINGE_Y + hw * math.cos(a), z) for a in arc_ang]
        nose_rings.append(ring)
        # Static fin cove wall 8 mm ahead of the rudder hinge nose
        yc = RUDDER_HINGE_Y + 0.008
        ys = RUDDER_HINGE_Y + hw + 0.010
        cove_rings.append([
            (-hw, yc, z), (-hw * 0.92, yc, z), (-hw * 0.92, ys, z),
            (hw * 0.92, ys, z), (hw * 0.92, yc, z), (hw, yc, z),
        ])
    bm_r.free()

    # Build rounded rudder nose shell and join into Rudder
    n_a = len(arc_ang)
    n_z = len(nose_rings)
    n_verts = [p for r in nose_rings for p in r]
    n_faces = [
        (i * n_a + j, i * n_a + j + 1, (i + 1) * n_a + j + 1, (i + 1) * n_a + j)
        for i in range(n_z - 1)
        for j in range(n_a - 1)
    ]
    # Close bottom & top of rudder nose + cap open rudder bottom at RUDDER_BASE_Z
    n_faces.append(tuple(range(n_a)))
    n_faces.append(tuple(reversed(range((n_z - 1) * n_a, n_z * n_a))))
    rudder_nose = mesh_object("RudderNose", n_verts, n_faces, col, None, smooth=True, split_angle_deg=40.0)
    rudder = join_objects([rudder, rudder_nose], "Rudder", col)

    # Cap rudder bottom at z = RUDDER_BASE_Z so it is watertight
    bm = bmesh.new()
    bm.from_mesh(rudder.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.002)
    b_edges = [e for e in bm.edges if e.is_boundary and abs(e.verts[0].co.z - RUDDER_BASE_Z) < 0.02 and abs(e.verts[1].co.z - RUDDER_BASE_Z) < 0.02]
    if b_edges:
        bmesh.ops.holes_fill(bm, edges=b_edges, sides=0)
    bm.to_mesh(rudder.data)
    bm.free()
    rudder.data.update()
    set_smooth_shading(rudder)

    # Build Fin sternpost cove closure
    k = len(cove_rings[0])
    c_verts = [p for r in cove_rings for p in r]
    c_faces = [
        (i * k + j, (i + 1) * k + j, (i + 1) * k + j + 1, i * k + j + 1)
        for i in range(len(cove_rings) - 1)
        for j in range(k - 1)
    ]
    fin_cove = mesh_object("FinCove", c_verts, c_faces, col, None, smooth=False)

    # Fin: -2.342 <= y <= -1.10 and z >= 0.60
    fin_obj = bisect_clip(
        fuse_all, "Fin",
        [
            ((0.0, RUDDER_HINGE_Y + 0.008, 0.0), (0.0, 1.0, 0.0)),
            ((0.0, -1.08, 0.0), (0.0, -1.0, 0.0)),
            ((0.0, 0.0, 0.58), (0.0, 0.0, 1.0)),
        ],
        col, keep_normals_from=fuse_all,
    )
    fin_obj = join_objects([fin_obj, fin_cove], "Fin", col)

    rudder_piv = Vector((0.0, RUDDER_HINGE_Y, 0.990))
    rudder_axis = Vector((0.0, 0.0, 1.0))  # Vertical sternpost -> Godot (0, 1, 0)
    return rudder, fin_obj, rudder_piv, rudder_axis


def build_ventral_split_flap(
    name: str,
    side: float,
    env: Envelope,
    col: bpy.types.Collection,
    x_root: float = 0.68,
    x_tip: float = 2.08,
    y_hinge_root: float = 0.04,
    y_hinge_tip: float = -0.20,
    chord_root: float = 0.38,
    chord_tip: float = 0.34,
) -> tuple[bpy.types.Object, Vector, Vector]:
    """Build an authentic Me 163 B-1a underwing ventral split landing flap (`Landeklappe`).

    Hugs the lower wing skin forward of the trim-flap/elevon rear spar so the upper wing skin
    remains 100% unbroken, with its object origin directly on the straight forward hinge line.
    """
    n_span = 14
    n_chord = 5
    thick = 0.010

    def hy(ax: float) -> float:
        t = (ax - x_root) / (x_tip - x_root)
        return y_hinge_root + t * (y_hinge_tip - y_hinge_root)

    def ch(ax: float) -> float:
        t = (ax - x_root) / (x_tip - x_root)
        return chord_root + t * (chord_tip - chord_root)

    def z_lower(ax: float, y: float) -> float:
        hit = env.z(side * ax, y)
        if hit is not None:
            return hit[1]
        hit2 = env.z(side * ax, hy(ax))
        return hit2[1] if hit2 is not None else -0.02

    # Fit exact straight hinge line on the lower skin along (x_root..x_tip)
    hz_root = z_lower(x_root, hy(x_root)) - 0.002
    hz_tip = z_lower(x_tip, hy(x_tip)) - 0.002
    p_root = Vector((side * x_root, hy(x_root), hz_root))
    p_tip = Vector((side * x_tip, hy(x_tip), hz_tip))
    pivot = 0.5 * (p_root + p_tip)
    # Unit hinge axis pointing +X on both sides (+angle = trailing edge down)
    delta = (p_root - p_tip) if side < 0 else (p_tip - p_root)
    axis = delta.normalized()

    rings = []
    for i in range(n_span):
        t = i / (n_span - 1)
        ax = x_root + t * (x_tip - x_root)
        y0 = hy(ax)
        c = ch(ax)
        lower_pts, upper_pts = [], []
        for j in range(n_chord):
            u = j / (n_chord - 1)
            y = y0 - u * c
            zl = z_lower(ax, y) - 0.002
            th = thick * (1.0 - 0.55 * u)
            lower_pts.append((side * ax, y, zl))
            upper_pts.append((side * ax, y, zl + th))
        ring = lower_pts + list(reversed(upper_pts))
        rings.append(ring if side < 0 else list(reversed(ring)))

    flap = loft(name, rings, col, None, cap_start=True, cap_end=True, split_angle_deg=35.0)
    # Add 5 internal stiffening chordwise ribs on the upper interior face (visible when deployed)
    ribs = []
    for k in range(5):
        ax = x_root + (x_tip - x_root) * (0.12 + 0.76 * k / 4.0)
        y0 = hy(ax) - 0.02
        y1 = y0 - ch(ax) + 0.04
        z0 = z_lower(ax, y0) + thick * 0.7
        z1 = z_lower(ax, y1) + thick * 0.45
        ribs.append(make_strut(f"{name}_Rib{k}", Vector((side * ax, y0, z0)), Vector((side * ax, y1, z1)), 0.005, col, segments=8))
    flap = join_objects([flap] + ribs, name, col)

    # Shift vertices into pivot-local coordinates so origin sits directly on the hinge axis
    for v in flap.data.vertices:
        v.co -= pivot
    flap.location = pivot
    flap.data.update()
    return flap, axis, pivot


def make_historical_hardware(
    fuse_bvh: BVHTree,
    wing_env: Envelope,
    skid_raw: list[bpy.types.Object],
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Build historical-scale Me 163 B-1a dorsal aerial mast, port wing pitot, rocket nozzle, and skid."""
    parts: list[bpy.types.Object] = list(skid_raw)

    # 1. Dorsal radio aerial mast — cleanly AFT of the teardrop canopy (y = -0.34, canopy ends at y = +0.08!)
    ht, _, _, _ = fuse_bvh.ray_cast(Vector((0.0, -0.34, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)
    mast_z0 = (float(ht.z) - 0.02) if ht is not None else 0.71
    mast_z1 = mast_z0 + 0.48
    mast_rings = []
    for k in range(8):
        t = k / 7.0
        z = mast_z0 + t * (mast_z1 - mast_z0)
        yc = -0.34 - 0.14 * t  # sleek aft rake
        ch = 0.058 * (1.0 - 0.52 * t)
        hw = 0.008 * (1.0 - 0.45 * t)
        mast_rings.append([
            (0.0, yc + ch * 0.5, z),
            (hw, yc + ch * 0.1, z),
            (hw * 0.65, yc - ch * 0.25, z),
            (0.0, yc - ch * 0.5, z),
            (-hw * 0.65, yc - ch * 0.25, z),
            (-hw, yc + ch * 0.1, z),
        ])
    parts.append(loft("DorsalRadioMast", mast_rings, col, None, cap_start=True, cap_end=True, split_angle_deg=45.0))
    parts.append(make_strut(
        "DorsalMastBase", Vector((0.0, -0.34, mast_z0)), Vector((0.0, -0.34, mast_z0 + 0.035)),
        0.018, col, r2=0.012, segments=14,
    ))

    # 2. Port wing leading-edge pitot tube (historical Komet scale, x = -2.20 m)
    px = -2.20
    yle = wing_env.leading_edge(px, 0.10)
    z_pair = wing_env.z(px, yle - 0.04)
    pz = 0.5 * (z_pair[0] + z_pair[1]) if z_pair is not None else 0.09
    # Short angled wing-LE mount fairing + slim tapered steel pitot boom (0.38 m forward of LE)
    parts.append(make_strut(
        "PitotMount", Vector((px, yle - 0.05, pz)), Vector((px, yle + 0.08, pz + 0.005)),
        0.013, col, r2=0.0085, segments=12,
    ))
    parts.append(make_strut(
        "PitotTube", Vector((px, yle + 0.07, pz + 0.005)), Vector((px, yle + 0.40, pz + 0.005)),
        0.0075, col, r2=0.0045, segments=12,
    ))
    parts.append(make_strut(
        "PitotHead", Vector((px, yle + 0.40, pz + 0.005)), Vector((px, yle + 0.44, pz + 0.005)),
        0.0048, col, r2=0.0032, segments=12,
    ))

    # 3. Walter HWK 109-509A rocket exhaust nozzle bell at aft tailcone
    noz_rings = []
    for y_n, r_n in ((-2.76, 0.125), (-2.88, 0.145), (-2.99, 0.160), (-3.005, 0.148), (-2.86, 0.120)):
        noz_rings.append([
            (r_n * math.cos(math.tau * j / 24), y_n, -0.055 + r_n * math.sin(math.tau * j / 24))
            for j in range(24)
        ])
    parts.append(loft("RocketNozzleBell", noz_rings, col, None, cap_start=False, cap_end=False, split_angle_deg=35.0))

    # 4. Wing-root MK 108 30 mm gun barrels recessed slightly inside port/stbd wing roots
    for sx in (-0.64, 0.64):
        parts.append(make_strut(
            f"MK108Port{'R' if sx > 0 else 'L'}",
            Vector((sx, 1.30, 0.04)), Vector((sx, 1.50, 0.04)),
            0.022, col, r2=0.019, segments=14,
        ))

    return join_objects(parts, "ExteriorHardware", col)


def ensure_box_uv(obj: bpy.types.Object) -> None:
    mesh = obj.data
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")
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


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.collada_import(filepath=SRC_DAE)

    sc = 9.33 / 7.892
    xf = Matrix.Translation((0.0, 0.0, -0.75)) @ Matrix.Scale(sc, 4) @ Matrix.Rotation(math.pi, 4, "Z")

    raw_objs = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    for o in raw_objs:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(xf @ mw)
        o.data.update()
        o.data.materials.clear()
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.mesh.separate(type="LOOSE")

    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    bpy.context.scene.collection.children.link(col_ext)
    bpy.context.scene.collection.children.link(col_cock)

    parts = sorted([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: -len(o.data.polygons))
    fuse_raw, wings_raw, prop_raw, skid_raw = [], [], [], []
    for o in parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        if mx.x - mn.x > 3.0:
            wings_raw.append(o)
        elif c.y > 2.85 and abs(c.x) < 0.35:
            # Includes both nose generator blades (Me163b.007) and spinner hub (Me163b.008)
            prop_raw.append(o)
        elif len(o.data.polygons) >= 120 and abs(c.x) < 0.70:
            fuse_raw.append(o)
        elif abs(c.x) < 0.15 and c.y > 0.30 and c.z < -0.50:
            # Ventral landing skid (Me163b.002)
            skid_raw.append(o)
        else:
            # Discard broken canopy-piercing antenna (Me163b.006), oversized 1.3 m pitot spike
            # (Me163b.004), and redundant tailwheel bit (Me163b.003) — rebuilt accurately below.
            bpy.data.objects.remove(o, do_unlink=True)

    # Smooth Catmull-Clark subdivision on fuselage & wings for silky organic Komet egg silhouette
    def smooth_subsurf(objs: list[bpy.types.Object], levels: int = 2) -> None:
        for o in objs:
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            mod = o.modifiers.new("Sub", "SUBSURF")
            mod.levels = levels
            mod.render_levels = levels
            bpy.ops.object.modifier_apply(modifier=mod.name)
            set_smooth_shading(o)

    smooth_subsurf(fuse_raw, levels=2)
    smooth_subsurf(wings_raw, levels=2)

    fuse_all = join_objects(fuse_raw, "FuseAll", col_ext)
    fair_nose_and_cockpit_hull(fuse_all)
    fuse_bvh = build_bvh_from_obj(fuse_all)

    # Exact plane-bisected Rudder (with circular nose) & Fin (with sealed sternpost cove)
    rudder, fin_obj, rudder_piv, rudder_axis = build_rudder_and_fin_cove(fuse_all, col_ext)

    # Exact plane-bisected FuselageFront (y >= 1.540), FuselageCenter (-0.900..1.540), FuselageRear (<= -0.900)
    f_front = bisect_clip(
        fuse_all, "FuselageFront",
        [((0.0, FUSE_FRONT_Y, 0.0), (0.0, 1.0, 0.0))],
        col_ext, keep_normals_from=fuse_all,
    )
    f_center = bisect_clip(
        fuse_all, "FuselageCenter",
        [
            ((0.0, FUSE_FRONT_Y, 0.0), (0.0, -1.0, 0.0)),
            ((0.0, FUSE_REAR_Y, 0.0), (0.0, 1.0, 0.0)),
        ],
        col_ext, keep_normals_from=fuse_all,
    )
    f_rear = bisect_clip(
        fuse_all, "FuselageRear",
        [((0.0, FUSE_REAR_Y, 0.0), (0.0, -1.0, 0.0))],
        col_ext, keep_normals_from=fuse_all,
    )
    # Remove Rudder & Fin footprints cleanly from FuselageRear via exact plane bisection
    bisect_remove_region(f_rear, [
        ((0.0, RUDDER_HINGE_Y + 0.008, 0.0), (0.0, -1.0, 0.0)),
        ((0.0, 0.0, RUDDER_BASE_Z), (0.0, 0.0, 1.0)),
    ])
    bisect_remove_region(f_rear, [
        ((0.0, -1.08, 0.0), (0.0, -1.0, 0.0)),
        ((0.0, 0.0, 0.58), (0.0, 0.0, 1.0)),
    ])
    # Keep FuselageCenter 100% watertight (no open gaps between hull and canopy sill!) while
    # gently recessing the upper deck strictly inside the teardrop canopy footprint so exterior
    # views see a dark recessed cockpit well through the clear glass.
    for v in f_center.data.vertices:
        if CANOPY_TAIL_Y + 0.08 < v.co.y < CANOPY_FOOT_Y - 0.03 and v.co.z > 0.625:
            hw_c, sz_c, _ = canopy_sill_and_crown(v.co.y, fuse_bvh)
            if abs(v.co.x) < max(0.02, hw_c - 0.022):
                edge_t = 1.0 - (abs(v.co.x) / max(0.03, hw_c - 0.022)) ** 2
                y_t = min(
                    1.0,
                    (v.co.y - (CANOPY_TAIL_Y + 0.08)) / 0.14,
                    ((CANOPY_FOOT_Y - 0.03) - v.co.y) / 0.14,
                )
                v.co.z -= 0.12 * edge_t * max(0.0, y_t)
    f_center.data.update()
    bpy.data.objects.remove(fuse_all, do_unlink=True)

    # -----------------------------------------------------------------------
    # Swept Wing Control Surfaces via hinged_surface.py (EXACT plane bisection +
    # sealed coves + circular noses + exact midspan hinge-axis pivots!)
    # Keep port and starboard static wings SEPARATE during rebuild_trailing_surface
    # so a swept hinge plane never cuts across the opposite wing!
    # -----------------------------------------------------------------------
    wing_l_raw = [o for o in wings_raw if obj_center(o).x < 0.0]
    wing_r_raw = [o for o in wings_raw if obj_center(o).x >= 0.0]
    wing_l_env = join_objects(wing_l_raw, "WingEnvelopeL", col_ext)
    wing_r_env = join_objects(wing_r_raw, "WingEnvelopeR", col_ext)
    wing_l_static = copy_obj(wing_l_env, "WingStaticL", col_ext)
    wing_r_static = copy_obj(wing_r_env, "WingStaticR", col_ext)
    wing_env = Envelope([wing_l_env, wing_r_env])
    tmp_mat = bpy.data.materials.new("TempWing")

    # 1. Continuous swept outboard elevons (AileronL/R): |x| = 1.90..4.35 m, +11.8 deg aft sweep,
    #    fixed rounded wingtips outboard (|x| = 4.35..4.665 m).
    ail_l_res = rebuild_trailing_surface(
        "AileronL", -1.0, 1.90, 4.35, -0.595, -1.105,
        [wing_l_static], [wing_l_env], col_ext, tmp_mat,
        line_is_axis=True, te_fit_degree=None, n_span=22, n_chord=10, gap=0.008, end_gap=0.012,
    )
    ail_r_res = rebuild_trailing_surface(
        "AileronR", +1.0, 1.90, 4.35, -0.595, -1.105,
        [wing_r_static], [wing_r_env], col_ext, tmp_mat,
        line_is_axis=True, te_fit_degree=None, n_span=22, n_chord=10, gap=0.008, end_gap=0.012,
    )

    # 2. Inboard trailing-edge trim flaps (ElevatorL/R): |x| = 0.65..1.90 m, flush inboard of elevons.
    elev_l_res = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.65, 1.90, -0.445, -0.595,
        [wing_l_static], [wing_l_env], col_ext, tmp_mat,
        line_is_axis=True, te_fit_degree=None, n_span=14, n_chord=9, gap=0.008, end_gap=0.012,
    )
    elev_r_res = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.65, 1.90, -0.445, -0.595,
        [wing_r_static], [wing_r_env], col_ext, tmp_mat,
        line_is_axis=True, te_fit_degree=None, n_span=14, n_chord=9, gap=0.008, end_gap=0.012,
    )

    # 3. Underwing ventral split landing flaps (FlapL/R): |x| = 0.68..2.08 m on lower wing skin.
    flp_l, flp_l_axis, flp_l_piv = build_ventral_split_flap("FlapL", -1.0, wing_env, col_ext)
    flp_r, flp_r_axis, flp_r_piv = build_ventral_split_flap("FlapR", +1.0, wing_env, col_ext)

    ail_l, ail_r = ail_l_res.obj, ail_r_res.obj
    elev_l, elev_r = elev_l_res.obj, elev_r_res.obj

    # Merge both static wings + all cove closures into ExteriorStatic (watertight coves, full swept wings!)
    ext_static = join_objects(
        [wing_l_static, wing_r_static, ail_l_res.cove, ail_r_res.cove, elev_l_res.cove, elev_r_res.cove],
        "ExteriorStatic", col_ext,
    )
    bpy.data.objects.remove(wing_l_env, do_unlink=True)
    bpy.data.objects.remove(wing_r_env, do_unlink=True)

    # Build hardware before removing tmp materials
    hw_mesh = make_historical_hardware(fuse_bvh, wing_env, skid_raw, col_ext)
    prop_mesh = join_objects(prop_raw, "PropBlades", col_ext) if prop_raw else None

    # Jettisonable 2-wheel takeoff dolly + rubber tailwheel
    tyre_l_mesh = make_wheel("TyreMeshL", Vector((-0.78, 0.45, -0.94)), 0.28, 0.16, col_ext)
    tyre_r_mesh = make_wheel("TyreMeshR", Vector((0.78, 0.45, -0.94)), 0.28, 0.16, col_ext)
    strut_l_mesh = join_objects([
        make_strut("DollyAxleL", Vector((0.0, 0.45, -0.94)), Vector((-0.78, 0.45, -0.94)), 0.04, col_ext),
        make_strut("DollyLegL", Vector((-0.20, 0.45, -0.58)), Vector((-0.62, 0.45, -0.94)), 0.035, col_ext),
    ], "StrutMeshL", col_ext)
    strut_r_mesh = join_objects([
        make_strut("DollyAxleR", Vector((0.0, 0.45, -0.94)), Vector((0.78, 0.45, -0.94)), 0.04, col_ext),
        make_strut("DollyLegR", Vector((0.20, 0.45, -0.58)), Vector((0.62, 0.45, -0.94)), 0.035, col_ext),
    ], "StrutMeshR", col_ext)
    tw_mesh = make_wheel("TailWheelMesh", Vector((0.0, -2.50, -0.76)), 0.14, 0.10, col_ext)
    tw_strut = make_strut("StrutMeshTail", Vector((0.0, -2.42, -0.35)), Vector((0.0, -2.50, -0.76)), 0.028, col_ext)

    # Clear material slots before shared UV atlas bake
    for o in (f_front, f_center, f_rear, ext_static, fin_obj, ail_l, ail_r, elev_l, elev_r, flp_l, flp_r, rudder):
        o.data.materials.clear()

    # Tags for procedural skin synthesis:
    # 0=fuselage, 1=metal/wood wing, 2=fabric control surface (elevons, trim flaps, rudder), 7=fin
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ext_static, 1), (flp_l, 1), (flp_r, 1),
        (ail_l, 2), (ail_r, 2), (elev_l, 2), (elev_r, 2), (rudder, 2),
        (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    # Temporarily transform control surfaces to world space during UV pack + position/AO bake,
    # then restore their exact hinge-pivot local transforms!
    pivoted_surfs = [
        (ail_l, ail_l_res.pivot),
        (ail_r, ail_r_res.pivot),
        (elev_l, elev_l_res.pivot),
        (elev_r, elev_r_res.pivot),
        (flp_l, flp_l_piv),
        (flp_r, flp_r_piv),
        (rudder, rudder_piv),
    ]
    # Note: rudder vertices are currently in world space (location=(0,0,0)); others are already pivot-local.
    for o, piv in pivoted_surfs[:-1]:
        o.data.transform(Matrix.Translation(piv))
        o.location = Vector((0.0, 0.0, 0.0))
        o.data.update()
    bpy.context.view_layer.update()

    painted = [o for o in (f_front, f_center, f_rear, ext_static, fin_obj, ail_l, ail_r, elev_l, elev_r, flp_l, flp_r, rudder) if len(o.data.vertices) > 0]
    # Normalize ALL painted objects to share a single UV layer named "UVMap" before packing/baking
    # (Collada objects may carry a different UV layer name than procedural lofted control surfaces!)
    for o in painted:
        while len(o.data.uv_layers) > 1:
            o.data.uv_layers.remove(o.data.uv_layers[-1])
        if o.data.uv_layers:
            o.data.uv_layers[0].name = "UVMap"
        else:
            o.data.uv_layers.new(name="UVMap")
        o.data.uv_layers.active_index = 0

    pack_shared_uv_atlas(painted, margin=0.0025)
    bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "me163_b1a", size=2048, ao_size=1024, ao_samples=24)
    subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
    mats = create_common_materials(TEX_DIR, "me163_b1a", load_airframe=True)

    # Restore exact hinge-axis pivot local coordinates for ALL control surfaces!
    for o, piv in pivoted_surfs:
        o.data.transform(Matrix.Translation(-piv))
        o.location = piv
        o.data.update()
    bpy.context.view_layer.update()

    # Framed streamlined teardrop bubble canopy (RLM 66 matte frame material + clear glass)
    canopy_frame_mat = bpy.data.materials.new("CanopyFrameRLM66")
    canopy_frame_mat.use_nodes = True
    bsdf = canopy_frame_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.042, 0.048, 0.052, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.56
    bsdf.inputs["Metallic"].default_value = 0.22

    canopy_glass, canopy_hood, ws_frame, hood_frame = make_teardrop_canopy(
        fuse_bvh, col_ext, mats["glass"], canopy_frame_mat,
    )

    for o in (canopy_glass, canopy_hood, ws_frame, hood_frame, hw_mesh, tyre_l_mesh, tyre_r_mesh, strut_l_mesh, strut_r_mesh, tw_mesh, tw_strut):
        ensure_box_uv(o)
    for o in painted:
        apply_material(o, mats["airframe"])
    # Paint the recessed exterior cockpit well inside FuselageCenter dark matte RLM 66
    f_center.data.materials.append(mats["cockpit_dark"])
    for poly in f_center.data.polygons:
        c_p = poly.center
        if CANOPY_TAIL_Y + 0.10 < c_p.y < CANOPY_FOOT_Y - 0.05 and c_p.z > 0.56 and poly.normal.z > 0.35:
            hw_c, _, _ = canopy_sill_and_crown(c_p.y, fuse_bvh)
            if abs(c_p.x) < max(0.02, hw_c - 0.028):
                poly.material_index = 1
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood, mats["glass"])
    apply_material(ws_frame, canopy_frame_mat)
    apply_material(hood_frame, canopy_frame_mat)
    apply_material(hw_mesh, mats["hot_steel"])
    if prop_mesh:
        apply_material(prop_mesh, mats["prop_blade"])
    for o in (tyre_l_mesh, tyre_r_mesh, tw_mesh):
        apply_material(o, mats["tyre"])
    for o in (strut_l_mesh, strut_r_mesh, tw_strut):
        apply_material(o, mats["metal_strut"])

    # Nose wind-generator anchor (`Propeller`)
    prop_piv = Vector((0.0, 2.985, 0.095))
    p_emp = empty_node("Propeller", prop_piv, col_ext)
    if prop_mesh:
        prop_mesh.name = "PropellerBlades"
        repivot_and_parent(prop_mesh, prop_piv, p_emp)

    # Parent CanopyHoodGlass & CanopyHoodFrame under CanopyHood (hinged cleanly on starboard sill)
    hood_piv = Vector((0.35, 0.68, 0.64))
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    repivot_and_parent(hood_frame, hood_piv, ch)
    repivot_and_parent(canopy_hood, hood_piv, ch)

    # Main takeoff dolly gear hierarchy
    for side, tyre, strut, sx in (("L", tyre_l_mesh, strut_l_mesh, -0.78), ("R", tyre_r_mesh, strut_r_mesh, 0.78)):
        wh_piv = Vector((sx, 0.45, -0.94))
        top_piv = Vector((sx * 0.25, 0.45, -0.58))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        repivot_and_parent(strut, top_piv, mg)
        repivot_and_parent(tyre, wh_piv, th)

    tw_piv = Vector((0.0, -2.50, -0.76))
    twa = empty_node("GearAssemblyTail", tw_piv, col_ext)
    twm = empty_node("GearTail", tw_piv, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", tw_piv, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tww)
    repivot_and_parent(tw_strut, tw_piv, twm)
    repivot_and_parent(tw_mesh, tw_piv, twh)

    # Recessed exterior dark cabin shell under the clear teardrop canopy (hidden in cockpit view via CockpitStatic)
    empty_node("CockpitInterior", (0.0, 0.88, 0.65), col_cock)
    empty_node("CockpitStatic", (0.0, 0.88, 0.65), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, -2.40, 0.05), col_ext)
    add_fallback_floor(col_cock, mats)
    add_needle_stubs(col_cock, mats)

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)

    kinematics_report = {
        "AileronL": {"godot_axis": godot_axis(ail_l_res.axis), "pivot_blender": [round(c, 4) for c in ail_l_res.pivot], "pivot_godot": [round(ail_l_res.pivot.x, 4), round(ail_l_res.pivot.z, 4), round(-ail_l_res.pivot.y, 4)]},
        "AileronR": {"godot_axis": godot_axis(ail_r_res.axis), "pivot_blender": [round(c, 4) for c in ail_r_res.pivot], "pivot_godot": [round(ail_r_res.pivot.x, 4), round(ail_r_res.pivot.z, 4), round(-ail_r_res.pivot.y, 4)]},
        "ElevatorL": {"godot_axis": godot_axis(elev_l_res.axis), "pivot_blender": [round(c, 4) for c in elev_l_res.pivot], "pivot_godot": [round(elev_l_res.pivot.x, 4), round(elev_l_res.pivot.z, 4), round(-elev_l_res.pivot.y, 4)]},
        "ElevatorR": {"godot_axis": godot_axis(elev_r_res.axis), "pivot_blender": [round(c, 4) for c in elev_r_res.pivot], "pivot_godot": [round(elev_r_res.pivot.x, 4), round(elev_r_res.pivot.z, 4), round(-elev_r_res.pivot.y, 4)]},
        "FlapL": {"godot_axis": godot_axis(flp_l_axis), "pivot_blender": [round(c, 4) for c in flp_l_piv], "pivot_godot": [round(flp_l_piv.x, 4), round(flp_l_piv.z, 4), round(-flp_l_piv.y, 4)]},
        "FlapR": {"godot_axis": godot_axis(flp_r_axis), "pivot_blender": [round(c, 4) for c in flp_r_piv], "pivot_godot": [round(flp_r_piv.x, 4), round(flp_r_piv.z, 4), round(-flp_r_piv.y, 4)]},
        "Rudder": {"godot_axis": godot_axis(rudder_axis), "pivot_blender": [round(c, 4) for c in rudder_piv], "pivot_godot": [round(rudder_piv.x, 4), round(rudder_piv.z, 4), round(-rudder_piv.y, 4)]},
        "FuselageFront_min_y": round(min(v.co.y for v in f_front.data.vertices), 4),
    }
    print("[me163-b1a-kinematics]", json.dumps(kinematics_report, indent=2))

    mn_all = Vector((1e9, 1e9, 1e9))
    mx_all = Vector((-1e9, -1e9, -1e9))
    for o in bpy.data.objects:
        if o.type == "MESH" and len(o.data.vertices) > 0:
            mn, mx = obj_bbox(o)
            for i in range(3):
                mn_all[i] = min(mn_all[i], mn[i])
                mx_all[i] = max(mx_all[i], mx[i])
    tris = sum(max(len(p.vertices) - 2, 1) for o in bpy.data.objects if o.type == "MESH" for p in o.data.polygons)
    print(f"[me163-b1a] tris={tris} min={tuple(round(x,3) for x in mn_all)} max={tuple(round(x,3) for x in mx_all)} size={tuple(round(mx_all[i]-mn_all[i],3) for i in range(3))}")


if __name__ == "__main__":
    main()
