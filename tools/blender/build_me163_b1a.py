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
import xml.etree.ElementTree as ET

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
FUSE_FRONT_Y = 1.940
FUSE_REAR_Y = -0.900
CANOPY_TAIL_Y = 0.080
CANOPY_BOW_Y = 1.240
CANOPY_FOOT_Y = 1.920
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


def make_detailed_wheel(
    name: str,
    center: Vector,
    radius: float,
    width: float,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    hub_ratio: float = 0.48,
) -> bpy.types.Object:
    """Build contoured rounded-sidewall rubber tyre + recessed alloy hub/rim/bolts/axle cap.

    Material slot 0 is ALWAYS `mats['tyre']` so LOD1/2 single-material fallback stays dark rubber.
    """
    n_seg = 32
    r_hub = radius * hub_ratio
    hw = width * 0.5
    # Contoured tyre cross-section revolved around X axle: (x_offset, r_radial)
    tyre_prof = [
        (-hw * 0.80, r_hub * 0.96),
        (-hw * 0.96, r_hub + (radius - r_hub) * 0.30),
        (-hw * 1.00, r_hub + (radius - r_hub) * 0.62),
        (-hw * 0.88, radius * 0.965),
        (-hw * 0.55, radius),
        (0.0, radius * 1.004),
        (hw * 0.55, radius),
        (hw * 0.88, radius * 0.965),
        (hw * 1.00, r_hub + (radius - r_hub) * 0.62),
        (hw * 0.96, r_hub + (radius - r_hub) * 0.30),
        (hw * 0.80, r_hub * 0.96),
    ]
    rings = []
    for xo, rr in tyre_prof:
        rings.append([
            (center.x + xo, center.y + rr * math.cos(math.tau * j / n_seg), center.z + rr * math.sin(math.tau * j / n_seg))
            for j in range(n_seg)
        ])
    tyre_obj = loft(f"{name}_Tyre", rings, col, mats["tyre"], cap_start=True, cap_end=True, split_angle_deg=45.0)

    # Recessed metallic alloy rim dish + brake drum + central hubcap
    hub_prof = [
        (-hw * 0.84, r_hub * 0.98),
        (-hw * 0.66, r_hub * 0.86),
        (-hw * 0.58, r_hub * 0.56),
        (-hw * 0.72, r_hub * 0.30),
        (-hw * 0.74, 0.002),
    ]
    hub_parts: list[bpy.types.Object] = []
    for side in (-1.0, 1.0):
        h_rings = []
        for xo, rr in hub_prof:
            h_rings.append([
                (center.x + side * abs(xo), center.y + rr * math.cos(math.tau * j / 24), center.z + rr * math.sin(math.tau * j / 24))
                for j in range(24)
            ])
        if side < 0:
            h_rings = list(reversed(h_rings))
        hub_parts.append(loft(f"{name}_Hub{'R' if side > 0 else 'L'}", h_rings, col, mats["metal_strut"], cap_start=True, cap_end=True, split_angle_deg=35.0))
        # 6 recessed wheel lug bolts around the hub circle
        r_bolt = r_hub * 0.68
        for k in range(6):
            ang = math.tau * k / 6.0
            by = center.y + r_bolt * math.cos(ang)
            bz = center.z + r_bolt * math.sin(ang)
            hub_parts.append(make_strut(
                f"{name}_Bolt{'R' if side > 0 else 'L'}_{k}",
                Vector((center.x + side * hw * 0.54, by, bz)),
                Vector((center.x + side * hw * 0.68, by, bz)),
                max(0.006, radius * 0.036), col, segments=8,
            ))
    # Central axle dust cap
    hub_parts.append(make_strut(
        f"{name}_AxleCap",
        Vector((center.x - hw * 0.84, center.y, center.z)),
        Vector((center.x + hw * 0.84, center.y, center.z)),
        max(0.014, r_hub * 0.28), col, segments=16,
    ))
    hub_joined = join_objects(hub_parts, f"{name}_HubAll", col)
    apply_material(hub_joined, mats["metal_strut"])
    ensure_box_uv(tyre_obj)
    ensure_box_uv(hub_joined)
    # Join with tyre_obj FIRST so material slot 0 is mats["tyre"]
    return join_objects([tyre_obj, hub_joined], name, col)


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
    """Align Me 163 B-1a nose upper deck & deep ventral chin keel to Spec 0140 PD/CC0 references.

    1. Smoothly fair the opaque solid nose ahead of CANOPY_FOOT_Y (y in [1.88, 2.68]) onto
       z(2.65)=0.345 -> z(2.40)=0.422 -> z(2.10)=0.565 -> z(1.92)=0.612 so the forward nose matches
       V/K/OKL/RAF 191614 AND keeps a clear -4.8 deg over-nose sightline from eye (0, 0.88, 0.70).
    2. Deepen the rounded ventral chin / retracted-skid keel (y in [-0.20, +2.60], z < -0.15) to match
       the full-bodied belly seen in V/K and RAF W.Nr. 191614 (clearing the takeoff dolly at z=-0.80).
    """
    me = fuse_obj.data
    n_bins = 64
    y0, y1 = 1.75, 2.75
    spine = [0.0] * (n_bins + 1)
    for i in range(n_bins + 1):
        yi = y0 + (y1 - y0) * i / n_bins
        zs = [v.co.z for v in me.vertices if abs(v.co.x) < 0.09 and abs(v.co.y - yi) < 0.08]
        spine[i] = max(zs) if zs else 0.62

    def raw_spine(y: float) -> float:
        f = max(0.0, min(float(n_bins), (y - y0) / (y1 - y0) * n_bins))
        i0 = int(f)
        i1 = min(n_bins, i0 + 1)
        t = f - i0
        return spine[i0] * (1.0 - t) + spine[i1] * t

    def _interp(xs: list[float], ys: list[float], x: float) -> float:
        if x <= xs[0]:
            return ys[0]
        if x >= xs[-1]:
            return ys[-1]
        for a, b, va, vb in zip(xs, xs[1:], ys, ys[1:]):
            if a <= x <= b:
                t = (x - a) / max(b - a, 1e-6)
                t = t * t * (3.0 - 2.0 * t)
                return va + (vb - va) * t
        return ys[-1]

    # Upper opaque nose target curve (y >= 1.88, strictly ahead of curved Plexiglas windscreen foot)
    # Forward nose dorsal target profile (y >= 1.82 opaque nose; 0.22..1.82 trimmed below flush canopy)
    nose_top_y = [0.20, 0.45, 0.90, 1.30, 1.65, 1.80, 1.92, 2.10, 2.40, 2.65, 2.85]
    nose_top_z = [0.770, 0.788, 0.806, 0.812, 0.760, 0.600, 0.612, 0.562, 0.422, 0.345, 0.215]

    # Lower ventral chin keel deepening offsets (negative = deeper belly)
    chin_y = [-0.25, 0.00, 0.30, 0.60, 0.90, 1.20, 1.50, 1.80, 2.10, 2.40, 2.65]
    chin_dz = [0.000, -0.044, -0.025, -0.015, -0.012, -0.020, -0.048, -0.070, -0.195, -0.095, 0.000]

    z_mid = 0.22
    for v in me.vertices:
        y, z = v.co.y, v.co.z
        if z > z_mid and 0.20 <= y <= 2.72:
            z_tgt = _interp(nose_top_y, nose_top_z, y)
            z_raw = raw_spine(y)
            if z_raw > z_tgt + 1e-4 and z_raw > z_mid + 0.05:
                fade_fwd = 1.0 - max(0.0, min(1.0, (y - 2.60) / 0.12))
                fade_aft = max(0.0, min(1.0, (y - 0.20) / 0.12))
                fade = fade_fwd * fade_aft
                h_frac = max(0.0, min(1.0, (z - z_mid) / (z_raw - z_mid)))
                v.co.z -= (z_raw - z_tgt) * fade * (h_frac ** 1.25)
        if z < -0.10 and -0.25 < y < 2.65:
            dz_c = _interp(chin_y, chin_dz, y)
            if dz_c < -1e-5:
                h_bot = max(0.0, min(1.0, (-0.10 - z) / 0.45))
                v.co.z += dz_c * (h_bot ** 1.15)
    me.update()


def build_bvh_from_obj(obj: bpy.types.Object) -> BVHTree:
    obj.data.calc_loop_triangles()
    mw = obj.matrix_world
    verts = [mw @ v.co for v in obj.data.vertices]
    tris = [tuple(t.vertices) for t in obj.data.loop_triangles]
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def canopy_sill_and_crown(y: float, fuse_bvh: BVHTree) -> tuple[float, float, float]:
    """Return (sill_half_w, sill_z, crown_z) for the sleek flush Me 163 B-1a teardrop canopy at *y*.

    Calibrated to CC0 2-views (V/K), PD OKL Jan 1945 (9300 mm), and PD RAF 191614 / NMUSAF 191095:
    - Forward curved Plexiglas windscreen foot at y = 1.920 meeting nose deck z ~ 0.612
    - Rises smoothly through y = 1.80 (z = 0.745), y = 1.50 (z = 0.818) to flush bow y = 1.24 (z = 0.836)
    - Low sleek peak crown z = 0.836 above pilot eye (y = 0.880, z = 0.700 -> 136 mm headroom)
    - Smooth flush taper aft to y = 0.080 meeting dorsal spine z ~ 0.776.
    """
    u = max(0.0, min(1.0, (y - CANOPY_TAIL_Y) / (CANOPY_FOOT_Y - CANOPY_TAIL_Y)))
    ht, _, _, _ = fuse_bvh.ray_cast(Vector((0.0, y, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)
    spine_z = float(ht.z) if ht is not None else 0.76

    # Piecewise-smooth flush crown spline (y descending from foot to tail)
    cy_pts = [CANOPY_TAIL_Y, 0.30, 0.60, 0.90, CANOPY_BOW_Y, 1.50, 1.72, 1.80, CANOPY_FOOT_Y]
    cz_pts = [spine_z, 0.776, 0.798, 0.814, 0.822, 0.810, 0.774, 0.742, spine_z + 0.002]
    if y <= cy_pts[0]:
        crown_z = cz_pts[0]
    elif y >= cy_pts[-1]:
        crown_z = cz_pts[-1]
    else:
        crown_z = cz_pts[0]
        for a, b, va, vb in zip(cy_pts, cy_pts[1:], cz_pts, cz_pts[1:]):
            if a <= y <= b:
                t = (y - a) / max(b - a, 1e-6)
                t = t * t * (3.0 - 2.0 * t)
                crown_z = va + (vb - va) * t
                break
    # Ensure canopy crown blends cleanly above fuselage spine at ends
    if y <= 0.22 or y >= 1.86:
        crown_z = max(crown_z, spine_z + 0.002) if 0.0 < u < 1.0 else spine_z

    # Lowered authentic Komet sill line (~0.555 mid-cabin rising smoothly to nose/tail blend)
    bump_s = math.sin(u * math.pi) ** 0.70
    sill_z = 0.552 + (spine_z - 0.552) * ((1.0 - bump_s) ** 1.45)
    sill_z = min(sill_z, crown_z - 0.012) if 0.0 < u < 1.0 else spine_z

    # Query exact fuselage half-width at (y, sill_z) so canopy sill sits flush on hull
    hx, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, sill_z)), Vector((-1.0, 0.0, 0.0)), 1.4)
    fuse_hw = float(abs(hx.x)) if hx is not None and abs(hx.x) > 0.03 else 0.36
    w_env = math.sin(u * math.pi) ** 0.45
    sill_hw = max(0.035, min(fuse_hw - 0.004, 0.382 * w_env))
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
        top_faces = [f for f in bm.faces if f.calc_center_median().z > 0.76]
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
    # Extend Rudder chord cleanly aft by -72 mm at TE (Spec 0140: V/K TE -2.81..-2.87 vs raw DAE -2.73..-2.80),
    # zero displacement at vertical sternpost hinge y = RUDDER_HINGE_Y so fin cove & fin-tip stay seamless.
    for v in rudder.data.vertices:
        if v.co.y < RUDDER_HINGE_Y:
            f_te = max(0.0, min(1.0, (RUDDER_HINGE_Y - v.co.y) / 0.42))
            v.co.y -= 0.072 * f_te
    rudder.data.update()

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
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Object:
    """Build historical-scale Me 163 B-1a dorsal mast, pitot, rocket nozzle, guns, and ventral skid
    with authentic per-part materials (weathered steel skid/mast/pitot, gunmetal cannons, hot_steel nozzle)."""
    parts: list[bpy.types.Object] = []

    def _add(obj: bpy.types.Object, mat_key: str) -> None:
        apply_material(obj, mats[mat_key])
        ensure_box_uv(obj)
        parts.append(obj)

    # 0. Armored ventral steel landing skid (Landekufe) + suspension struts & belly bay fairing
    #    Runs cleanly beneath the belly (y = 0.00..1.90, flat sole at z = -0.865) so the jettisonable
    #    takeoff dolly clamps directly onto the skid at y = 0.45 with zero belly-piercing struts!
    skid_stations = [
        # (y, z_bot, half_w, thick)
        (1.90, -0.580, 0.042, 0.022),
        (1.76, -0.715, 0.068, 0.028),
        (1.58, -0.835, 0.082, 0.034),
        (1.36, -0.865, 0.088, 0.036),
        (0.95, -0.868, 0.090, 0.038),
        (0.45, -0.866, 0.092, 0.040),
        (0.14, -0.858, 0.086, 0.036),
        (-0.02, -0.790, 0.056, 0.026),
    ]
    skid_rings = []
    for sy, zb, hw, th in skid_stations:
        zt = zb + th
        skid_rings.append([
            (-hw * 0.82, sy, zb),
            (hw * 0.82, sy, zb),
            (hw, sy, zb + th * 0.35),
            (hw * 0.90, sy, zt),
            (-hw * 0.90, sy, zt),
            (-hw, sy, zb + th * 0.35),
        ])
    _add(loft("VentralLandingSkid", skid_rings, col, None, cap_start=True, cap_end=True, split_angle_deg=35.0), "metal_strut")

    # Streamlined ventral skid bay shroud / fairing bridging skid linkages into belly hull
    bay_stations = [
        (1.56, -0.785, -0.680, 0.072),
        (1.22, -0.815, -0.700, 0.088),
        (0.76, -0.820, -0.700, 0.092),
        (0.32, -0.812, -0.690, 0.088),
        (0.06, -0.770, -0.670, 0.068),
    ]
    bay_rings = []
    for by, zb, zt, hw in bay_stations:
        bay_rings.append([
            (-hw * 0.86, by, zb),
            (hw * 0.86, by, zb),
            (hw, by, zt),
            (-hw, by, zt),
        ])
    _add(loft("SkidBayShroud", bay_rings, col, None, cap_start=True, cap_end=True, split_angle_deg=35.0), "dark")

    # Skid hydraulic shock strut + forward/aft hinged link arms inside skid bay
    _add(make_strut("SkidMainOleo", Vector((0.0, 0.78, -0.69)), Vector((0.0, 0.78, -0.84)), 0.032, col, r2=0.026, segments=14), "metal_strut")
    _add(make_strut("SkidFwdLink", Vector((0.0, 1.38, -0.70)), Vector((0.0, 1.48, -0.84)), 0.020, col, segments=12), "metal_strut")
    _add(make_strut("SkidAftLink", Vector((0.0, 0.28, -0.70)), Vector((0.0, 0.16, -0.83)), 0.020, col, segments=12), "metal_strut")
    _add(make_strut("SkidDragBrace", Vector((0.0, 0.96, -0.71)), Vector((0.0, 0.56, -0.84)), 0.016, col, segments=12), "metal_strut")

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
    _add(loft("DorsalRadioMast", mast_rings, col, None, cap_start=True, cap_end=True, split_angle_deg=45.0), "dark")
    _add(make_strut(
        "DorsalMastBase", Vector((0.0, -0.34, mast_z0)), Vector((0.0, -0.34, mast_z0 + 0.035)),
        0.018, col, r2=0.012, segments=14,
    ), "metal_strut")

    # 2. Port wing leading-edge pitot tube (historical Komet scale, x = -2.20 m)
    px = -2.20
    yle = wing_env.leading_edge(px, 0.10)
    z_pair = wing_env.z(px, yle - 0.04)
    pz = 0.5 * (z_pair[0] + z_pair[1]) if z_pair is not None else 0.09
    _add(make_strut(
        "PitotMount", Vector((px, yle - 0.05, pz)), Vector((px, yle + 0.08, pz + 0.005)),
        0.013, col, r2=0.0085, segments=12,
    ), "metal_strut")
    _add(make_strut(
        "PitotTube", Vector((px, yle + 0.07, pz + 0.005)), Vector((px, yle + 0.40, pz + 0.005)),
        0.0075, col, r2=0.0045, segments=12,
    ), "metal_strut")
    _add(make_strut(
        "PitotHead", Vector((px, yle + 0.40, pz + 0.005)), Vector((px, yle + 0.44, pz + 0.005)),
        0.0048, col, r2=0.0032, segments=12,
    ), "chrome")

    # 3. Walter HWK 109-509A rocket exhaust nozzle bell + recessed dark combustion throat & igniter cone
    noz_rings = []
    for y_n, r_n in (
        (-2.72, 0.165), (-2.84, 0.158), (-2.97, 0.156), (-3.005, 0.148),
        (-2.995, 0.130), (-2.86, 0.102), (-2.64, 0.088),
    ):
        noz_rings.append([
            (r_n * math.cos(math.tau * j / 24), y_n, -0.055 + r_n * math.sin(math.tau * j / 24))
            for j in range(24)
        ])
    _add(loft("RocketNozzleBell", noz_rings, col, None, cap_start=True, cap_end=True, split_angle_deg=35.0), "hot_steel")
    # Internal combustion-chamber backplate & flameholder cone inside throat
    _add(make_strut(
        "RocketChamberPlug", Vector((0.0, -2.62, -0.055)), Vector((0.0, -2.78, -0.055)),
        0.086, col, r2=0.032, segments=18,
    ), "exhaust_bore")

    # 4. Wing-root MK 108 30 mm gun barrels recessed slightly inside port/stbd wing roots
    for sx in (-0.64, 0.64):
        _add(make_strut(
            f"MK108Port{'R' if sx > 0 else 'L'}",
            Vector((sx, 1.30, 0.04)), Vector((sx, 1.50, 0.04)),
            0.022, col, r2=0.019, segments=14,
        ), "gun_metal")

    hw = join_objects(parts, "ExteriorHardware", col)
    ensure_box_uv(hw)
    return hw


def build_exterior_cockpit_and_pilot(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Object:
    """Build exterior-visible Komet cockpit interior + seated pilot inside CanopyFrameLegacy.

    Automatically hidden by AircraftVisual.CockpitView.cs when the hero cockpit is active,
    and excluded from cockpit_geometry.toml intrusion checks.
    """
    def _mat(name: str, rgb: tuple[float, float, float], rough: float = 0.72, metal: float = 0.04) -> bpy.types.Material:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes.get("Principled BSDF")
        b.inputs["Base Color"].default_value = (*rgb, 1.0)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        return m

    mat_rlm66 = mats["cockpit_dark"]
    mat_suit = _mat("PilotFlightSuit", (0.068, 0.078, 0.060), 0.85, 0.02)
    mat_leather = _mat("PilotLeather", (0.095, 0.055, 0.032), 0.58, 0.04)
    mat_skin = _mat("PilotSkin", (0.42, 0.25, 0.17), 0.65, 0.0)
    mat_harness = _mat("PilotHarness", (0.19, 0.16, 0.11), 0.80, 0.05)
    mat_armour_glass = _mat("ArmourWindscreenTint", (0.08, 0.18, 0.15), 0.12, 0.05)
    mat_armour_glass.node_tree.nodes.get("Principled BSDF").inputs["Alpha"].default_value = 0.42
    mat_armour_glass.blend_method = "BLEND"

    def _box(name: str, center: tuple[float, float, float], size: tuple[float, float, float], mat: bpy.types.Material) -> bpy.types.Object:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        sx, sy, sz = size
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
        bmesh.ops.translate(bm, vec=center, verts=bm.verts)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(name, me)
        col.objects.link(o)
        apply_material(o, mat)
        ensure_box_uv(o)
        return o

    def _sphere(name: str, center: tuple[float, float, float], scale: tuple[float, float, float], mat: bpy.types.Material, segs: int = 16) -> bpy.types.Object:
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=10, radius=1.0)
        bmesh.ops.scale(bm, vec=scale, verts=bm.verts)
        bmesh.ops.translate(bm, vec=center, verts=bm.verts)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(name, me)
        col.objects.link(o)
        set_smooth_shading(o)
        apply_material(o, mat)
        ensure_box_uv(o)
        return o

    def _cyl(name: str, p0: Vector, p1: Vector, r1: float, r2: float, mat: bpy.types.Material, segs: int = 12) -> bpy.types.Object:
        o = make_strut(name, p0, p1, r1, col, r2=r2, segments=segs)
        apply_material(o, mat)
        ensure_box_uv(o)
        return o

    # Put RLM 66 cockpit tub FIRST so material slot 0 on CanopyFrameLegacy is dark cockpit RLM 66
    # Lowered -0.12 m to match authentic flush Komet canopy (crown z = 0.836, eye z = 0.700)
    parts: list[bpy.types.Object] = []
    # 1. Cockpit tub floor, side consoles, instrument panel & glare shield
    parts.append(_box("ExtTubFloor", (0.0, 0.86, 0.36), (0.48, 0.96, 0.04), mat_rlm66))
    for sx in (-0.23, 0.23):
        parts.append(_box(f"ExtConsole{'R' if sx > 0 else 'L'}", (sx, 0.90, 0.44), (0.08, 0.78, 0.14), mat_rlm66))
    parts.append(_box("ExtInstPanel", (0.0, 1.32, 0.51), (0.42, 0.08, 0.22), mat_rlm66))
    parts.append(_box("ExtGlareShield", (0.0, 1.42, 0.60), (0.44, 0.30, 0.025), mat_rlm66))

    # 2. Iconic Me 163 B-1a internal sloped 90 mm armoured windscreen plate + bolted rebate frame
    bm_ag = bmesh.new()
    # Sloped from (y=1.54, z=0.61) back-up to (y=1.34, z=0.77), width 0.26 m (cleanly inside z=0.83 glass!)
    ag_verts = [
        (-0.13, 1.54, 0.61), (0.13, 1.54, 0.61), (0.11, 1.34, 0.77), (-0.11, 1.34, 0.77),
        (-0.13, 1.51, 0.59), (0.13, 1.51, 0.59), (0.11, 1.31, 0.75), (-0.11, 1.31, 0.75),
    ]
    bvs = [bm_ag.verts.new(v) for v in ag_verts]
    for f_idx in ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
        bm_ag.faces.new([bvs[i] for i in f_idx])
    bmesh.ops.recalc_face_normals(bm_ag, faces=bm_ag.faces[:])
    me_ag = bpy.data.meshes.new("ExtArmourGlass")
    bm_ag.to_mesh(me_ag)
    bm_ag.free()
    ag_obj = bpy.data.objects.new("ExtArmourGlass", me_ag)
    col.objects.link(ag_obj)
    apply_material(ag_obj, mat_armour_glass)
    ensure_box_uv(ag_obj)
    parts.append(ag_obj)
    # Armour rebate side/top bars
    for sx in (-0.125, 0.125):
        parts.append(_cyl(f"ExtArmourBar{'R' if sx > 0 else 'L'}", Vector((sx, 1.54, 0.61)), Vector((sx * 0.88, 1.34, 0.77)), 0.011, 0.011, mat_rlm66, segs=8))
    parts.append(_cyl("ExtArmourTopBar", Vector((-0.115, 1.34, 0.77)), Vector((0.115, 1.34, 0.77)), 0.011, 0.011, mat_rlm66, segs=8))

    # 3. Revi 16B reflector gunsight + control column
    parts.append(_box("ExtReviBody", (0.0, 1.24, 0.65), (0.055, 0.10, 0.055), mat_rlm66))
    parts.append(_cyl("ExtStick", Vector((0.0, 1.12, 0.37)), Vector((0.0, 1.07, 0.58)), 0.014, 0.012, mat_rlm66, segs=10))

    # 4. Bucket seat + sloped 13 mm rear head armour plate + leather headrest pad
    parts.append(_box("ExtSeatPan", (0.0, 0.85, 0.39), (0.36, 0.34, 0.04), mat_rlm66))
    parts.append(_cyl("ExtBackArmour", Vector((0.0, 0.65, 0.40)), Vector((0.0, 0.59, 0.77)), 0.16, 0.10, mat_rlm66, segs=10))
    parts.append(_box("ExtHeadArmourSlab", (0.0, 0.63, 0.61), (0.30, 0.028, 0.32), mat_rlm66))
    parts.append(_sphere("ExtHeadrestPad", (0.0, 0.67, 0.71), (0.082, 0.036, 0.062), mat_leather, segs=12))

    # 5. Seated Luftwaffe Komet pilot (eye ~ (0, 0.88, 0.70), helmet crown z = 0.805 < 0.834 canopy crown!)
    parts.append(_sphere("ExtPilotTorso", (0.0, 0.82, 0.52), (0.170, 0.112, 0.140), mat_suit, segs=14))
    parts.append(_sphere("ExtPilotShoulders", (0.0, 0.83, 0.60), (0.198, 0.092, 0.064), mat_suit, segs=14))
    for sx in (-1.0, 1.0):
        # Upper arms & forearms reaching to stick (R) and rocket throttle (L)
        sh = Vector((sx * 0.180, 0.83, 0.59))
        el = Vector((sx * 0.190, 0.96, 0.48))
        hd = Vector((0.02, 1.06, 0.55)) if sx > 0 else Vector((-0.19, 1.08, 0.49))
        parts.append(_cyl(f"ExtArmU{'R' if sx > 0 else 'L'}", sh, el, 0.042, 0.036, mat_suit, segs=10))
        parts.append(_cyl(f"ExtArmF{'R' if sx > 0 else 'L'}", el, hd, 0.034, 0.026, mat_suit, segs=10))
        parts.append(_sphere(f"ExtGlove{'R' if sx > 0 else 'L'}", tuple(hd), (0.030, 0.034, 0.026), mat_leather, segs=10))
        # Shoulder harness straps
        parts.append(_cyl(f"ExtHarness{'R' if sx > 0 else 'L'}", Vector((sx * 0.085, 0.74, 0.65)), Vector((sx * 0.065, 0.92, 0.46)), 0.018, 0.018, mat_harness, segs=8))
    # Neck, face, LKpW 101 leather flying helmet, goggles, oxygen mask
    parts.append(_cyl("ExtPilotNeck", Vector((0.0, 0.83, 0.62)), Vector((0.0, 0.84, 0.68)), 0.046, 0.042, mat_skin, segs=10))
    parts.append(_sphere("ExtPilotFace", (0.0, 0.865, 0.702), (0.068, 0.074, 0.078), mat_skin, segs=14))
    parts.append(_sphere("ExtPilotHelmet", (0.0, 0.845, 0.715), (0.080, 0.088, 0.078), mat_leather, segs=16))
    parts.append(_box("ExtPilotGoggles", (0.0, 0.924, 0.728), (0.100, 0.032, 0.032), mat_rlm66))
    parts.append(_sphere("ExtPilotMask", (0.0, 0.932, 0.680), (0.036, 0.040, 0.034), mat_rlm66, segs=10))

    return join_objects(parts, "CanopyFrameLegacy", col)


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


def import_collada_mesh(filepath: str) -> None:
    """Import COLLADA (.dae) meshes cleanly even on Blender builds compiled without OpenCOLLADA."""
    if hasattr(bpy.ops.wm, "collada_import"):
        try:
            bpy.ops.wm.collada_import(filepath=filepath)
            return
        except (AttributeError, RuntimeError):
            pass

    tree = ET.parse(filepath)
    root = tree.getroot()
    ns_uri = root.tag.split("}")[0].strip("{") if "}" in root.tag else ""
    ns = {"c": ns_uri} if ns_uri else {}
    p = "c:" if ns_uri else ""

    unit_el = root.find(f"{p}asset/{p}unit", ns)
    unit_scale = float(unit_el.attrib.get("meter", "1.0")) if unit_el is not None else 1.0
    up_el = root.find(f"{p}asset/{p}up_axis", ns)
    up_axis = (up_el.text or "Z_UP").strip() if up_el is not None else "Z_UP"

    for geom in root.findall(f".//{p}geometry", ns):
        mesh_el = geom.find(f"{p}mesh", ns)
        if mesh_el is None:
            continue
        sources: dict[str, tuple[list[float], int]] = {}
        for src in mesh_el.findall(f"{p}source", ns):
            fa = src.find(f"{p}float_array", ns)
            acc = src.find(f".//{p}accessor", ns)
            if fa is not None and fa.text:
                stride = int(acc.attrib.get("stride", "3")) if acc is not None else 3
                sources[src.attrib["id"]] = ([float(v) for v in fa.text.split()], stride)

        vert_map: dict[str, str] = {}
        for vel in mesh_el.findall(f"{p}vertices", ns):
            for inp in vel.findall(f"{p}input", ns):
                if inp.attrib.get("semantic") == "POSITION":
                    vert_map[vel.attrib["id"]] = inp.attrib["source"].lstrip("#")

        pos_id = next(iter(vert_map.values()), None)
        if not pos_id or pos_id not in sources:
            continue
        pos_data, pos_stride = sources[pos_id]
        raw_verts = []
        for i in range(0, len(pos_data), pos_stride):
            vx, vy, vz = pos_data[i] * unit_scale, pos_data[i + 1] * unit_scale, pos_data[i + 2] * unit_scale
            if up_axis == "Y_UP":
                raw_verts.append((vx, -vz, vy))
            elif up_axis == "X_UP":
                raw_verts.append((-vy, vz, vx))
            else:
                raw_verts.append((vx, vy, vz))

        faces: list[tuple[int, ...]] = []
        uv_per_face: list[list[tuple[float, float]]] = []
        uv_data: list[float] | None = None
        uv_stride = 2

        for prim_tag in ("polylist", "triangles"):
            for prim in mesh_el.findall(f"{p}{prim_tag}", ns):
                inputs = prim.findall(f"{p}input", ns)
                n_inputs = max((int(inp.attrib.get("offset", "0")) for inp in inputs), default=0) + 1
                v_off = 0
                uv_off = None
                for inp in inputs:
                    sem = inp.attrib.get("semantic")
                    if sem == "VERTEX":
                        v_off = int(inp.attrib.get("offset", "0"))
                    elif sem == "TEXCOORD" and uv_off is None:
                        uv_off = int(inp.attrib.get("offset", "0"))
                        uv_src = inp.attrib["source"].lstrip("#")
                        if uv_src in sources:
                            uv_data, uv_stride = sources[uv_src]
                p_el = prim.find(f"{p}p", ns)
                if p_el is None or not p_el.text:
                    continue
                p_vals = [int(x) for x in p_el.text.split()]
                if prim_tag == "triangles":
                    vcounts = [3] * (len(p_vals) // (3 * n_inputs))
                else:
                    vc_el = prim.find(f"{p}vcount", ns)
                    vcounts = [int(x) for x in vc_el.text.split()] if (vc_el is not None and vc_el.text) else []
                cursor = 0
                for vc in vcounts:
                    f_vi = []
                    f_uv = []
                    for _ in range(vc):
                        f_vi.append(p_vals[cursor + v_off])
                        if uv_off is not None and uv_data is not None:
                            ui = p_vals[cursor + uv_off] * uv_stride
                            f_uv.append((uv_data[ui], uv_data[ui + 1]))
                        cursor += n_inputs
                    if len(set(f_vi)) >= 3:
                        faces.append(tuple(f_vi))
                        if f_uv:
                            uv_per_face.append(f_uv)

        me = bpy.data.meshes.new(geom.attrib.get("name", "ColladaMesh"))
        me.from_pydata(raw_verts, [], faces)
        if uv_per_face and len(uv_per_face) == len(me.polygons):
            uv_layer = me.uv_layers.new(name="UVMap")
            for poly, f_uv in zip(me.polygons, uv_per_face):
                for li, uv in zip(poly.loop_indices, f_uv):
                    uv_layer.data[li].uv = uv
        me.update()
        obj = bpy.data.objects.new(geom.attrib.get("name", "Me163b"), me)
        bpy.context.scene.collection.objects.link(obj)


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import_collada_mesh(SRC_DAE)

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
    fuse_raw, wings_raw, prop_raw = [], [], []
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
        else:
            # Discard broken canopy-piercing antenna, oversized pitot, crude donor skid lump,
            # and redundant tailwheel bit — all rebuilt cleanly & connected to the takeoff dolly.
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
        if CANOPY_TAIL_Y + 0.08 < v.co.y < CANOPY_FOOT_Y - 0.03 and v.co.z > 0.545:
            hw_c, sz_c, _ = canopy_sill_and_crown(v.co.y, fuse_bvh)
            if abs(v.co.x) < max(0.02, hw_c - 0.022):
                edge_t = 1.0 - (abs(v.co.x) / max(0.03, hw_c - 0.022)) ** 2
                y_t = min(
                    1.0,
                    (v.co.y - (CANOPY_TAIL_Y + 0.08)) / 0.14,
                    ((CANOPY_FOOT_Y - 0.03) - v.co.y) / 0.14,
                )
                v.co.z -= 0.25 * edge_t * max(0.0, y_t)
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
    prop_mesh = join_objects(prop_raw, "PropBlades", col_ext) if prop_raw else None

    # Jettisonable 2-wheel takeoff dolly clamping directly onto the ventral landing skid at y = 0.45
    # (zero belly-piercing struts!) + proper twin-arm tailwheel fork.
    def _dolly_side(side_tag: str, sx_sign: float) -> bpy.types.Object:
        ax_x = sx_sign * 0.78
        p_parts = [
            # Main tubular axle half from center saddle hub out to wheel center
            make_strut(f"DollyAxle{side_tag}", Vector((0.0, 0.45, -0.94)), Vector((ax_x, 0.45, -0.94)), 0.036, col_ext, r2=0.030, segments=16),
            # Skid clamp saddle bracket gripping the ventral steel skid at z = -0.84..-0.87
            make_strut(f"DollyClampCollar{side_tag}", Vector((sx_sign * 0.048, 0.36, -0.848)), Vector((sx_sign * 0.048, 0.54, -0.848)), 0.056, col_ext, segments=12),
            # Vertical saddle-to-axle drop yoke
            make_strut(f"DollyDropYoke{side_tag}", Vector((sx_sign * 0.055, 0.45, -0.84)), Vector((sx_sign * 0.055, 0.45, -0.94)), 0.030, col_ext, segments=12),
            # Primary angled A-frame strut from outer axle collar UP-AND-INWARD to skid clamp lug (z = -0.83)
            make_strut(f"DollyMainBrace{side_tag}", Vector((sx_sign * 0.095, 0.45, -0.835)), Vector((sx_sign * 0.54, 0.45, -0.94)), 0.026, col_ext, r2=0.024, segments=14),
            # Forward diagonal drag brace from axle collar forward-inward to skid beam at y = 0.74
            make_strut(f"DollyDragBrace{side_tag}", Vector((sx_sign * 0.088, 0.74, -0.845)), Vector((sx_sign * 0.50, 0.45, -0.94)), 0.020, col_ext, segments=12),
            # Inner brake backing plate collar beside tyre inboard face
            make_strut(f"DollyBrakeHub{side_tag}", Vector((sx_sign * 0.65, 0.45, -0.94)), Vector((sx_sign * 0.71, 0.45, -0.94)), 0.115, col_ext, segments=20),
        ]
        return join_objects(p_parts, f"StrutMesh{side_tag}", col_ext)

    strut_l_mesh = _dolly_side("L", -1.0)
    strut_r_mesh = _dolly_side("R", +1.0)

    # Proper castoring twin-arm tailwheel fork & fairing collar under ventral sternpost
    tw_parts = [
        # Streamlined ventral mounting collar tucked into rear belly (z = -0.58)
        make_strut("TailGearCollar", Vector((0.0, -2.44, -0.54)), Vector((0.0, -2.47, -0.62)), 0.036, col_ext, r2=0.028, segments=14),
        # Fork yoke bridge above tailwheel tyre
        make_strut("TailForkCrown", Vector((-0.064, -2.48, -0.625)), Vector((0.064, -2.48, -0.625)), 0.018, col_ext, segments=12),
        # Twin fork arms straddling the 9.5 cm wide tailwheel cleanly (x = +/-0.064 m)
        make_strut("TailForkArmL", Vector((-0.064, -2.48, -0.625)), Vector((-0.064, -2.50, -0.76)), 0.016, col_ext, r2=0.013, segments=12),
        make_strut("TailForkArmR", Vector((0.064, -2.48, -0.625)), Vector((0.064, -2.50, -0.76)), 0.016, col_ext, r2=0.013, segments=12),
        # Tailwheel cross axle bolt
        make_strut("TailForkAxle", Vector((-0.072, -2.50, -0.76)), Vector((0.072, -2.50, -0.76)), 0.014, col_ext, segments=12),
    ]
    tw_strut = join_objects(tw_parts, "StrutMeshTail", col_ext)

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

    # Unwrap with angle_limit=34 deg (<45 deg) so rounded swept wing leading edges NEVER fold
    # upper faces onto lower faces in UV space (eliminating green camo & Balkenkreuz LE bleed!).
    bpy.ops.object.select_all(action="DESELECT")
    for o in painted:
        o.select_set(True)
    bpy.context.view_layer.objects.active = painted[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(34.0), island_margin=0.003, area_weight=0.0, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(margin=0.003, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "me163_b1a", size=2048, ao_size=1024, ao_samples=24)
    subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
    mats = create_common_materials(TEX_DIR, "me163_b1a", load_airframe=True)
    hw_mesh = make_historical_hardware(fuse_bvh, wing_env, col_ext, mats)
    bpy.data.objects.remove(wing_l_env, do_unlink=True)
    bpy.data.objects.remove(wing_r_env, do_unlink=True)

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

    # Detailed contoured rubber tyres + metallic wheel hubs/rims/bolts (tyre mat slot 0!)
    tyre_l_mesh = make_detailed_wheel("TyreMeshL", Vector((-0.78, 0.45, -0.94)), 0.28, 0.16, col_ext, mats, hub_ratio=0.48)
    tyre_r_mesh = make_detailed_wheel("TyreMeshR", Vector((0.78, 0.45, -0.94)), 0.28, 0.16, col_ext, mats, hub_ratio=0.48)
    tw_mesh = make_detailed_wheel("TailWheelMesh", Vector((0.0, -2.50, -0.76)), 0.14, 0.095, col_ext, mats, hub_ratio=0.44)

    # Exterior-visible cockpit interior + seated pilot inside CanopyFrameLegacy (auto-hidden in hero cockpit)
    build_exterior_cockpit_and_pilot(col_ext, mats)

    for o in (canopy_glass, canopy_hood, ws_frame, hood_frame, hw_mesh, strut_l_mesh, strut_r_mesh, tw_strut):
        ensure_box_uv(o)
    for o in painted:
        apply_material(o, mats["airframe"])
    # Paint the recessed exterior cockpit well inside FuselageCenter dark matte RLM 66
    f_center.data.materials.append(mats["cockpit_dark"])
    for poly in f_center.data.polygons:
        c_p = poly.center
        if CANOPY_TAIL_Y + 0.08 < c_p.y < CANOPY_FOOT_Y - 0.04 and c_p.z > 0.45 and poly.normal.z > 0.28:
            hw_c, _, _ = canopy_sill_and_crown(c_p.y, fuse_bvh)
            if abs(c_p.x) < max(0.02, hw_c - 0.024):
                poly.material_index = 1
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood, mats["glass"])
    apply_material(ws_frame, canopy_frame_mat)
    apply_material(hood_frame, canopy_frame_mat)
    if prop_mesh:
        apply_material(prop_mesh, mats["prop_blade"])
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

    # Main takeoff dolly gear hierarchy (pivoted cleanly at the ventral skid saddle clamp)
    for side, tyre, strut, sx in (("L", tyre_l_mesh, strut_l_mesh, -0.78), ("R", tyre_r_mesh, strut_r_mesh, 0.78)):
        wh_piv = Vector((sx, 0.45, -0.94))
        top_piv = Vector((sx * 0.12, 0.45, -0.84))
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
