"""Build the Tupolev Tu-2S (`tu2`) exterior from CC0 tupolev_tu-2.glb.

Adapts the vetted CC0 1.0 `mgg8` ("airmuseums") base mesh
(`~/.cache/iron-skies/sketchfab-eastern-front-20261225/tupolev_tu-2.glb`)
into the Iron Skies Blender datum (+Y nose, +X starboard, +Z up, origin at CoG,
18.820 m span x 13.802 m length):
  - Strips ALL bundled third-party materials, textures, UVs, floating 3D fin
    red-star/number decal polygons, static rudder trim strips, static belly
    display rail, and crude low-poly source cockpit interior junk.
  - Rotates 180 deg around Z (+Y nose), levels -11.91 deg around X from ground
    stance to exact zero-incidence flight datum, and translates CoG to (0, 0, 0).
  - Cuts open the pilot cockpit aperture beneath the glazed greenhouse so the
    hero 3D cockpit (`tu2_cockpit.glb`) seals with zero hull intrusion, and adds
    matte interior bulkheads inside the glazed nose, aft dorsal gunner bay, and
    oval waist windows so glazing never shows hollow sky.
  - Converts the 4-blade post-war source blades into authentic WW2 1944-45 Tu-2S
    3-blade AV-5-167A 3.80 m propellers (`PropellerL/R`) with VVS red spinners,
    and builds 14-cylinder Shvetsov ASh-82FN twin-row radial cylinder faces +
    symmetrical inboard/outboard exhaust manifold stacks on both nacelles.
  - Rebuilds exact straight-hinged `AileronL/R`, `FlapL/R`, `ElevatorL/R` via
    `hinged_surface.rebuild_trailing_surface` and twin endplate `RudderL/R`
    (under empty `Rudder`) via exact plane bisection + circular noses + sealed
    fin coves (`Pivot = Vec3F.Zero`).
  - Carves recessed nacelle wheel wells + clamshell `GearDoorsL/R`, separates
    articulated main/tail gear (`GearMainL/R`, `GearOleoL/R`, `GearWheelL/R`,
    `GearTail`, `GearWheelTail`), and authors 2x wing-root 20 mm ShVAK cannons
    (clear of the 3.80 m prop arcs) + 3x 12.7 mm Berezin UBT defensive mounts
    (`dorsal_fwd`, `dorsal_aft`, `ventral`).
  - Packs unified `UVMap`, bakes 4K world buffers + Cycles AO, synthesizes 100%
    original Protected ADR-0015 4K VVS PBR skin (`build_tu2_skin.py`), applies
    transforms cleanly, and exports `tu2_lod0.glb` (~52-58k tris) + `tu2.blend`.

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
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import loft  # noqa: E402
from hinged_surface import (  # noqa: E402
    chord_fraction_hinge,
    godot_axis,
    rebuild_trailing_surface,
)
from exterior_hide_cap import hang_parts  # noqa: E402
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
DEFAULT_SRC_GLB = os.path.expanduser("~/.cache/iron-skies/sketchfab-eastern-front-20261225/tupolev_tu-2.glb")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/tu2/model/tu2_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/tu2/tu2.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/tu2/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/tu2/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_tu2_skin.py")

# Leveling & CoG datum alignment (exact -11.91 deg ground stance -> level flight datum)
LEVEL_PITCH_DEG = -11.91
COG_SHIFT = Vector((0.0, -2.85, -1.90))
NAC_X = 2.615
PROP_RADIUS_M = 1.900  # 3.80 m AV-5-167A 3-blade propeller

# Spec 0138 shape refinement: lower pilot canopy (-0.150 m), shave post-war navigator blister
# hump (-0.295 m) & aft gunner ramp (-0.115 m), level inner-wing gull root (-0.26 m top),
# and lower twin endplate vertical fins to true OKB/GVG height (+2.135 -> +1.850 m).
CANOPY_DZ = -0.150
FIN_Z_ANCHOR = 0.400
FIN_Z_OLD_TOP = 2.135
FIN_Z_NEW_TOP = 1.850

_FUSE_TOP_DZ_ANCHORS = (
    (-5.35, 0.000),
    (-5.30, -0.014),
    (-5.20, -0.075),
    (-5.10, -0.112),
    (-4.55, -0.115),
    (-4.35, -0.080),
    (-4.15, -0.020),
    (-3.80, -0.012),
    (-0.90, -0.012),
    (-0.70, -0.022),
    (-0.55, -0.070),
    (-0.40, -0.123),
    (-0.25, -0.212),
    (-0.10, -0.293),
    (+0.00, -0.285),
    (+0.20, -0.234),
    (+0.35, -0.160),
    (+0.45, -0.036),
    (+0.55, -0.078),
    (+0.70, CANOPY_DZ),
    (+1.46, CANOPY_DZ),
    (+3.12, CANOPY_DZ),
    (+3.45, -0.130),
    (+3.85, -0.080),
    (+4.15, -0.035),
    (+4.45, 0.000),
)


def _smoothstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _fuse_top_dz(y: float) -> float:
    if y <= _FUSE_TOP_DZ_ANCHORS[0][0]:
        return _FUSE_TOP_DZ_ANCHORS[0][1]
    if y >= _FUSE_TOP_DZ_ANCHORS[-1][0]:
        return _FUSE_TOP_DZ_ANCHORS[-1][1]
    for (y0, d0), (y1, d1) in zip(_FUSE_TOP_DZ_ANCHORS, _FUSE_TOP_DZ_ANCHORS[1:]):
        if y0 <= y <= y1:
            t = _smoothstep(y0, y1, y)
            return d0 + (d1 - d0) * t
    return 0.0


def deform_fuse_and_canopy_objects(objs: list[bpy.types.Object]) -> None:
    """Smoothly lower fuselage upper spine, navigator blister, canopy glass/frames, and mast
    while keeping belly (Z <= 0.00), lower nose glass, bomb bay, and tailcone unchanged."""
    for o in objs:
        if o is None or o.type != "MESH" or not o.data.vertices:
            continue
        mw = o.matrix_world
        mwi = mw.inverted()
        changed = False
        for v in o.data.vertices:
            p = mw @ v.co
            if abs(p.x) > 0.72 or p.y < -6.40:
                continue
            dz_top = _fuse_top_dz(p.y)
            if dz_top == 0.0:
                continue
            # Rigid full drop above Z=0.58 (preserves exact canopy/windscreen geometry & 53 deg rake),
            # smooth C1 ramp from Z=0.00 (belly/bomb-bay/lower nose untouched) up to Z=0.58.
            wz = _smoothstep(0.00, 0.58, p.z)
            if wz > 0.0:
                p.z += dz_top * wz
                v.co = mwi @ p
                changed = True
        if changed:
            o.data.update()


def deform_inner_wing_objects(objs: list[bpy.types.Object]) -> None:
    """Level the oversized inner-wing gull-roof ridge (|X| < 2.22 m) to a straight horizontal
    section matching OKB/GVG front views while leaving nacelles (|X| >= 2.22), landing gear,
    flaps, ailerons, and outer wings untouched."""
    for o in objs:
        if o is None or o.type != "MESH" or not o.data.vertices:
            continue
        mw = o.matrix_world
        mwi = mw.inverted()
        changed = False
        for v in o.data.vertices:
            p = mw @ v.co
            ax = abs(p.x)
            if ax >= 2.22:
                continue
            t_x = max(0.0, min(1.0, (2.22 - ax) / (2.22 - 0.65)))
            wz_top = _smoothstep(0.05, 0.70, p.z)
            wz_bot = _smoothstep(-0.05, 0.18, p.z)
            dz = (0.08 * wz_bot + 0.14 * wz_top) * t_x
            if dz > 0.0:
                p.z -= dz
                v.co = mwi @ p
                changed = True
        if changed:
            o.data.update()


def deform_twin_fin_objects(objs: list[bpy.types.Object]) -> None:
    """Lower twin endplate vertical fins smoothly above the tailplane (Z > 0.34 m) from
    +2.135 m down to true OKB/GVG +1.850 m while keeping the tailplane junction fixed."""
    drop = FIN_Z_OLD_TOP - FIN_Z_NEW_TOP
    span_z = FIN_Z_OLD_TOP - FIN_Z_ANCHOR
    for o in objs:
        if o is None or o.type != "MESH" or not o.data.vertices:
            continue
        mw = o.matrix_world
        mwi = mw.inverted()
        changed = False
        for v in o.data.vertices:
            p = mw @ v.co
            if p.z > 0.34:
                wz = _smoothstep(0.34, 0.56, p.z)
                frac = max(0.0, (p.z - FIN_Z_ANCHOR) / span_z)
                p.z -= drop * frac * wz
                v.co = mwi @ p
                changed = True
        if changed:
            o.data.update()


def obj_bbox(o: bpy.types.Object | None) -> tuple[Vector, Vector]:
    if o is None or o.type != "MESH" or len(o.data.vertices) == 0:
        return Vector((0.0, 0.0, 0.0)), Vector((0.0, 0.0, 0.0))
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def obj_center(o: bpy.types.Object | None) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


def ensure_box_uvs(obj: bpy.types.Object | None) -> None:
    if obj is None or obj.type != "MESH" or not obj.data.polygons:
        return
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    else:
        while len(obj.data.uv_layers) > 1:
            obj.data.uv_layers.remove(obj.data.uv_layers[-1])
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
                uv_layer[li].uv = (v.x * 0.5 + 0.5, v.y * 0.5 + 0.5)
            elif ax >= ay:
                uv_layer[li].uv = (v.y * 0.5 + 0.5, v.z * 0.5 + 0.5)
            else:
                uv_layer[li].uv = (v.x * 0.5 + 0.5, v.z * 0.5 + 0.5)


def decimate(o: bpy.types.Object | None, ratio: float) -> None:
    if o is None or o.type != "MESH" or len(o.data.polygons) < 40 or ratio >= 0.99:
        return
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Dec", "DECIMATE")
    mod.ratio = ratio
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


def weld_and_orient(o: bpy.types.Object | None, dist: float = 0.0020) -> None:
    if o is None or o.type != "MESH" or len(o.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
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


def orient_closed_islands_outward(o: bpy.types.Object | None) -> None:
    """Verify outward winding per connected mesh island via signed volume."""
    if o is None or o.type != "MESH" or len(o.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    seen: set[int] = set()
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
        vol = 0.0
        for fc in comp:
            vs = [v.co for v in fc.verts]
            v0 = vs[0]
            for i in range(1, len(vs) - 1):
                vol += v0.dot(vs[i].cross(vs[i + 1])) / 6.0
        if vol < -1e-6:
            for fc in comp:
                fc.normal_flip()
    bm.normal_update()
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def bisect_split(
    src: bpy.types.Object,
    name_pos: str,
    name_neg: str,
    plane_co: tuple[float, float, float],
    plane_no: tuple[float, float, float],
    col: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    pco = Vector(plane_co)
    pno = Vector(plane_no).normalized()
    results = []
    for name, keep_pos in ((name_pos, True), (name_neg, False)):
        dup = duplicate_mesh(src, name, col)
        bm = bmesh.new()
        bm.from_mesh(dup.data)
        mw = dup.matrix_world
        mwi = mw.inverted()
        bm.transform(mw)
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=pco,
            plane_no=pno,
            clear_inner=keep_pos,
            clear_outer=not keep_pos,
        )
        orphan = [v for v in bm.verts if not v.link_faces]
        if orphan:
            bmesh.ops.delete(bm, geom=orphan, context="VERTS")
        degen = [f for f in bm.faces if f.calc_area() < 1e-6]
        if degen:
            bmesh.ops.delete(bm, geom=degen, context="FACES")
            orphan = [v for v in bm.verts if not v.link_faces]
            if orphan:
                bmesh.ops.delete(bm, geom=orphan, context="VERTS")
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
        results.append(dup)
    return results[0], results[1]


def separate_loose(obj: bpy.types.Object, prefix: str, weld_dist: float = 0.0005) -> list[bpy.types.Object]:
    if weld_dist > 0.0 and obj.type == "MESH" and len(obj.data.vertices) > 0:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    bpy.ops.object.select_all(action="DESELECT")
    obj.name = prefix
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.mesh.separate(type="LOOSE")
    return [o for o in bpy.data.objects if o.type == "MESH" and (o.name == prefix or o.name.startswith(prefix + "."))]


def triangulate_ngons(objs: list[bpy.types.Object]) -> None:
    for o in objs:
        if o is None or o.type != "MESH" or not o.data.polygons:
            continue
        if any(len(p.vertices) > 4 for p in o.data.polygons):
            bm = bmesh.new()
            bm.from_mesh(o.data)
            ngons = [f for f in bm.faces if len(f.verts) > 4]
            if ngons:
                bmesh.ops.triangulate(bm, faces=ngons)
                bm.to_mesh(o.data)
                o.data.update()
            bm.free()


def cut_cockpit_aperture(fuse_center: bpy.types.Object) -> None:
    """Cut open the upper fuselage deck directly underneath the Tu-2S pilot canopy
    (`Y in [1.48, 3.06], |X| < 0.41, Z > 0.41`) so the hero 3D cockpit sits in a
    real open tub with zero horizontal exterior skin clipping the pilot or panel.
    """
    bm = bmesh.new()
    bm.from_mesh(fuse_center.data)
    mw = fuse_center.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)

    for pco, pno in (
        ((0.0, 3.06, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, 1.48, 0.0), (0.0, 1.0, 0.0)),
        ((-0.41, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((+0.41, 0.0, 0.0), (1.0, 0.0, 0.0)),
    ):
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=Vector(pco),
            plane_no=Vector(pno),
        )
    bm.normal_update()
    drop = []
    for f in bm.faces:
        c = f.calc_center_median()
        if 1.48 < c.y < 3.06 and abs(c.x) < 0.41 and c.z > 0.41:
            drop.append(f)
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.transform(mwi)
    bm.to_mesh(fuse_center.data)
    bm.free()
    fuse_center.data.update()
    print(f"[tu2] cut cockpit aperture: removed {len(drop)} upper deck faces")


def rebuild_endplate_rudder(
    side_lbl: str,
    x_center: float,
    fin_static: bpy.types.Object,
    fin_env: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    hinge_y: float = -8.260,
    z_bot: float = -0.140,
    z_top: float = 1.790,
    gap: float = 0.008,
    n_span: int = 18,
    n_chord: int = 8,
) -> tuple[bpy.types.Object, bpy.types.Object, Vector, Vector]:
    """Rebuild one Tu-2S twin endplate Rudder around a straight vertical circular-nose hinge
    at `X = x_center`, `Y = hinge_y`, bisecting `fin_static` cleanly and sealing the fin cove.
    """
    dg = bpy.context.evaluated_depsgraph_get()
    ev = fin_env.evaluated_get(dg)
    me = ev.to_mesh()
    mw = fin_env.matrix_world
    verts_env = [mw @ v.co for v in me.vertices]
    polys_env = [list(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    bvh = BVHTree.FromPolygons(verts_env, polys_env)

    def x_width(y: float, z: float) -> tuple[float, float] | None:
        hl = bvh.ray_cast(Vector((x_center - 0.8, y, z)), Vector((1.0, 0.0, 0.0)), 1.6)[0]
        hr = bvh.ray_cast(Vector((x_center + 0.8, y, z)), Vector((-1.0, 0.0, 0.0)), 1.6)[0]
        if hl is None or hr is None or hr.x <= hl.x:
            return None
        return float(hl.x), float(hr.x)

    def trailing_y(z: float, y_start: float) -> float:
        y = y_start
        last = y_start
        while y > y_start - 1.2:
            y -= 0.008
            if x_width(y, z) is None:
                break
            last = y
        lo, hi = last - 0.008, last
        for _ in range(10):
            mid = 0.5 * (lo + hi)
            if x_width(mid, z) is None:
                lo = mid
            else:
                hi = mid
        return hi

    def cosine_u(n: int) -> list[float]:
        return [0.5 * (1.0 - math.cos(math.pi * i / (n - 1))) for i in range(n)]

    # Smooth ovoid upper trailing-edge contour for Tu-2S twin endplate fins/rudders
    # (C1-tangent to the existing lower rudder TE at z=0.65, y=-8.930, meeting the
    # static fin contour at hinge y=-8.260, z=+1.783; verified against Tupolev_Tu-2_23Jun1945.jpg,
    # GVG/PD/2.1, and FM 30-30 p.457).
    def ovoid_te_y(z: float, y_te_env: float) -> float:
        zc, yc, ry, rz = 0.580, -8.020, 0.910, 1.245
        if z <= zc:
            return y_te_env
        v = (z - zc) / rz
        if v >= 1.0:
            return y_te_env
        y_ov = yc - ry * math.sqrt(max(0.0, 1.0 - v * v))
        if y_ov >= hinge_y - 0.008:
            return y_te_env
        # Smooth ramp from 0 at z=0.58 to 1 at z=0.83 so lower rudder is untouched
        blend = max(0.0, min(1.0, (z - zc) / 0.25))
        blend = blend * blend * (3.0 - 2.0 * blend)
        return y_te_env + blend * min(0.0, y_ov - y_te_env)

    # Spec 0140: find exact bottom/top extent of the ovoid endplate envelope at the hinge
    # instead of hardcoding z_bot=-0.140 / dropping stations with chord < 8 cm (which
    # left an 11.1 cm top cliff and 7.4 cm bottom step at y = -8.26).
    def has_rudder_section(z: float) -> bool:
        if x_width(hinge_y, z) is None and x_width(hinge_y + 0.015, z) is None:
            return False
        y_te_raw = trailing_y(z, hinge_y + 0.006)
        return ovoid_te_y(z, y_te_raw) < hinge_y - 0.010

    z_scan = [-0.45 + 0.005 * i for i in range(520)]
    valid_scan = [z for z in z_scan if has_rudder_section(z)]
    if len(valid_scan) >= 2:
        # Refine exact bottom and top limits by binary search
        lo_a, lo_b = valid_scan[0] - 0.005, valid_scan[0]
        for _ in range(10):
            mid = 0.5 * (lo_a + lo_b)
            if has_rudder_section(mid):
                lo_b = mid
            else:
                lo_a = mid
        z_lo_exact = lo_b

        hi_a, hi_b = valid_scan[-1], valid_scan[-1] + 0.005
        for _ in range(10):
            mid = 0.5 * (hi_a + hi_b)
            if has_rudder_section(mid):
                hi_a = mid
            else:
                hi_b = mid
        z_hi_exact = hi_a
    else:
        z_lo_exact, z_hi_exact = z_bot, z_top

    # Cosine-clustered stations trace the rounded ovoid top & bottom smoothly to the hinge
    n_dense = max(n_span, 32)
    z0 = z_lo_exact + 0.005
    z1 = z_hi_exact - 0.005
    stations = [z0 + (z1 - z0) * u for u in cosine_u(n_dense)]
    arc = [math.radians(a) for a in (90, 60, 30, 0, -30, -60, -90)]

    rings = []
    radii = []
    valid_zs = []
    for z in stations:
        y_te_env = trailing_y(z, hinge_y + 0.006)
        y_te = ovoid_te_y(z, y_te_env)
        if y_te > hinge_y - 0.008:
            continue
        xw = x_width(hinge_y, z)
        if xw is None:
            xw = x_width(hinge_y + 0.015, z)
        if xw is None:
            continue
        xc = 0.5 * (xw[0] + xw[1])
        r = max(0.006, min(0.085, 0.5 * (xw[1] - xw[0]) * 0.94))
        radii.append(r)
        valid_zs.append(z)

        stbd_pts, port_pts = [], []
        for u in cosine_u(n_chord)[:-1]:
            y = y_te + u * (hinge_y - y_te)
            # Sample envelope thickness at matching fractional chord so airfoil stays smooth
            y_src = y_te_env + u * (hinge_y - y_te_env) if y_te_env < hinge_y - 0.005 else hinge_y
            w = x_width(y_src, z)
            if w is None:
                hw = max(0.003, r * (0.18 + 0.82 * u))
                xl, xr = xc - hw, xc + hw
            else:
                xl, xr = w
                if xr - xl < 0.005:
                    m = 0.5 * (xl + xr)
                    xl, xr = m - 0.0025, m + 0.0025
            stbd_pts.append((xr, y, z))
            port_pts.append((xl, y, z))
        nose = [(xc + r * math.sin(a), hinge_y + r * math.cos(a), z) for a in arc]
        rings.append(stbd_pts + nose + list(reversed(port_pts)))

    if len(rings) >= 2:
        for end_idx, z_cap, insert_front in ((0, z_lo_exact, True), (-1, z_hi_exact, False)):
            ref = rings[end_idx]
            ys_r = [p[1] for p in ref]
            # Pull cap gently toward hinge edge where the ovoid contour meets the cut plane
            ym = 0.35 * min(ys_r) + 0.65 * max(ys_r)
            cap_ring = [(x_center + (p[0] - x_center) * 0.35, ym + (p[1] - ym) * 0.60, z_cap) for p in ref]
            if insert_front:
                rings.insert(0, cap_ring)
            else:
                rings.append(cap_ring)

    rudder_obj = loft(f"Rudder{side_lbl}", rings, col, mat, cap_start=True, cap_end=True, split_angle_deg=35.0)
    orient_closed_islands_outward(rudder_obj)

    z_mid = 0.5 * (valid_zs[0] + valid_zs[-1])
    pivot = Vector((x_center, hinge_y, z_mid))
    axis = Vector((0.0, 0.0, 1.0))
    for v in rudder_obj.data.vertices:
        v.co -= pivot
    rudder_obj.location = pivot
    rudder_obj.data.update()

    plane_co = Vector((x_center, hinge_y + gap, z_mid))
    plane_no = Vector((0.0, 1.0, 0.0))
    bm = bmesh.new()
    bm.from_mesh(fin_static.data)
    mw_f = fin_static.matrix_world
    mwi_f = mw_f.inverted()
    bm.transform(mw_f)
    bmesh.ops.bisect_plane(
        bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=plane_co, plane_no=plane_no,
        clear_inner=True, clear_outer=False,
    )
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.transform(mwi_f)
    bm.to_mesh(fin_static.data)
    bm.free()
    fin_static.data.update()

    max_r = max(radii) if radii else 0.05
    t_skin = 0.005
    cove_rings = []
    for z in valid_zs:
        yc_ = hinge_y + gap
        ys_ = hinge_y + max_r + gap
        wc = x_width(yc_, z) or (x_center - 0.025, x_center + 0.025)
        ws = x_width(ys_, z) or wc
        cove_rings.append([
            (wc[1], yc_, z), (wc[1] - t_skin, yc_, z), (ws[1] - t_skin, ys_, z),
            (ws[0] + t_skin, ys_, z), (wc[0] + t_skin, yc_, z), (wc[0], yc_, z),
        ])
    c_verts, c_faces = [], []
    k = len(cove_rings[0])
    for ring in cove_rings:
        c_verts.extend(ring)
    for i in range(len(cove_rings) - 1):
        for j in range(k - 1):
            a, b = i * k + j, i * k + j + 1
            c_, d = (i + 1) * k + j + 1, (i + 1) * k + j
            c_faces.append((a, b, c_, d))
    cme = bpy.data.meshes.new(f"FinCove{side_lbl}")
    cme.from_pydata(c_verts, [], c_faces)
    cme.update()
    cove_obj = bpy.data.objects.new(f"FinCove{side_lbl}", cme)
    col.objects.link(cove_obj)
    cove_obj.data.materials.append(mat)
    for p in cme.polygons:
        p.use_smooth = False

    print(
        f"[tu2-rudder-{side_lbl}] x={x_center:+.3f} hinge_y={hinge_y:.3f} z=[{valid_zs[0]:.3f}..{valid_zs[-1]:.3f}] "
        f"axis_G={godot_axis(axis)} pivot_B={tuple(round(v, 4) for v in pivot)}"
    )
    return rudder_obj, cove_obj, axis, pivot


def _cyl_bm(bm: bmesh.types.BMesh, p0: tuple[float, float, float], p1: tuple[float, float, float], r0: float, r1: float, segs: int = 10) -> None:
    a, b = Vector(p0), Vector(p1)
    d = b - a
    if d.length < 1e-6:
        return
    n = d.normalized()
    u = n.cross(Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.9 else Vector((1.0, 0.0, 0.0))).normalized()
    v = n.cross(u).normalized()
    ra = [bm.verts.new(a + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * r0) for k in range(segs)]
    rb = [bm.verts.new(b + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * r1) for k in range(segs)]
    for k in range(segs):
        kn = (k + 1) % segs
        bm.faces.new((ra[k], ra[kn], rb[kn], rb[k]))
    bm.faces.new(list(reversed(ra)))
    bm.faces.new(rb)


def build_three_blade_prop(
    side: str,
    src_blades: list[bpy.types.Object],
    hub: Vector,
    target_radius: float,
    col: bpy.types.Collection,
) -> bpy.types.Object | None:
    """Convert a 4-blade source prop into an exact symmetric 3-blade AV-5-167A 3.80 m prop."""
    if not src_blades:
        return None
    template = src_blades[0]
    for extra in src_blades[1:]:
        bpy.data.objects.remove(extra, do_unlink=True)

    # Measure current max radial extent around hub (in X-Z plane) and scale radially to exact target_radius
    verts_rel = [(template.matrix_world @ v.co) - hub for v in template.data.vertices]
    cur_r = max(math.hypot(p.x, p.z) for p in verts_rel)
    r_scale = (target_radius / cur_r) if cur_r > 0.2 else 1.0

    # Bake template vertices into scaled world coordinates relative to hub
    mw = template.matrix_world.copy()
    template.matrix_world = Matrix.Identity(4)
    for v in template.data.vertices:
        rel = (mw @ v.co) - hub
        v.co = Vector((hub.x + rel.x * r_scale, hub.y + rel.y, hub.z + rel.z * r_scale))
    template.data.update()

    # Duplicate into 3 blades spaced exactly 120 deg around the hub Y thrust axis
    three = [template]
    for k in (1, 2):
        dup = duplicate_mesh(template, f"PropBlade_{side}_{k}", col)
        rot = Matrix.Rotation(math.radians(120.0 * k), 4, "Y")
        for v in dup.data.vertices:
            rel = v.co - hub
            v.co = hub + (rot @ rel)
        dup.data.update()
        three.append(dup)

    merged = join_objects(three, f"PropBlades{side}", col)
    decimate(merged, 0.18)
    print(f"[tu2-prop-{side}] rebuilt 3-blade AV-5-167A prop (r_scale={r_scale:.4f}, R={target_radius:.3f} m)")
    return merged


def build_radial_engines_and_exhausts(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Build static twin-row 14-cylinder Shvetsov ASh-82FN radial cylinder stars inside
    the cowling openings (`ExteriorHardware`-style static mesh, NEVER spinning!) plus
    symmetrical ASh-82FN exhaust manifold stacks on both flanks of each nacelle."""
    bm_eng = bmesh.new()
    for sx in (-NAC_X, +NAC_X):
        zc = -0.108
        # Dark recessed crankcase baffle plate behind cylinders
        _cyl_bm(bm_eng, (sx, 2.66, zc), (sx, 2.74, zc), 0.51, 0.51, segs=20)
        # Crankcase nose housing behind spinner backplate
        _cyl_bm(bm_eng, (sx, 2.72, zc), (sx, 2.88, zc), 0.24, 0.20, segs=16)
        # Front row (7 cylinders) + staggered rear row (7 cylinders) = 14-cyl ASh-82FN
        for row_idx, (cy, ang_off, r_outer) in enumerate(((2.80, 0.0, 0.49), (2.71, math.pi / 7.0, 0.48))):
            for k in range(7):
                a = ang_off + math.tau * k / 7.0
                dx, dz = math.cos(a), math.sin(a)
                p0 = (sx + dx * 0.21, cy, zc + dz * 0.21)
                p1 = (sx + dx * r_outer, cy, zc + dz * r_outer)
                _cyl_bm(bm_eng, p0, p1, 0.068, 0.062, segs=8)
                # Rocker box cap + twin pushrod tubes on front row
                if row_idx == 0:
                    p_cap = (sx + dx * (r_outer + 0.025), cy + 0.015, zc + dz * (r_outer + 0.025))
                    _cyl_bm(bm_eng, p1, p_cap, 0.048, 0.040, segs=6)
    bmesh.ops.recalc_face_normals(bm_eng, faces=bm_eng.faces)
    me_eng = bpy.data.meshes.new("RadialEngineFaces")
    bm_eng.to_mesh(me_eng)
    bm_eng.free()
    eng_obj = bpy.data.objects.new("RadialEngineFaces", me_eng)
    col.objects.link(eng_obj)
    apply_material(eng_obj, mats["dark"])
    ensure_box_uvs(eng_obj)
    set_smooth_shading(eng_obj)

    # Symmetrical ASh-82FN radial exhaust manifold collector pipes on BOTH flanks of each nacelle
    bm_ex = bmesh.new()
    for sx in (-NAC_X, +NAC_X):
        for flank in (-1.0, 1.0):
            # 3 swept collector stubs exiting aft of cowling gills (Y=1.78..2.06, Z=-0.20..+0.08)
            for idx, (ey, ez) in enumerate(((2.02, 0.04), (1.92, -0.06), (1.82, -0.16))):
                x0 = sx + flank * 0.62
                x1 = sx + flank * 0.72
                _cyl_bm(bm_ex, (x0, ey + 0.06, ez), (x1, ey - 0.14, ez - 0.02), 0.036, 0.030, segs=8)
    bmesh.ops.recalc_face_normals(bm_ex, faces=bm_ex.faces)
    me_ex = bpy.data.meshes.new("ExhaustStacks")
    bm_ex.to_mesh(me_ex)
    bm_ex.free()
    ex_obj = bpy.data.objects.new("ExhaustStacks", me_ex)
    col.objects.link(ex_obj)
    apply_material(ex_obj, mats["hot_steel"])
    ensure_box_uvs(ex_obj)
    set_smooth_shading(ex_obj)
    return eng_obj, ex_obj


def build_nacelle_wheel_wells(col: bpy.types.Collection, mat_well: bpy.types.Material) -> bpy.types.Object:
    """Build recessed dark A-14 grey interior wheel-well boxes under both ASh-82FN nacelles."""
    bm = bmesh.new()
    for sx in (-NAC_X, +NAC_X):
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((sx, 0.45, -0.52)) @ Matrix.Diagonal((0.54, 1.56, 0.46, 1.0)),
        )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("NacelleWheelWells")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("NacelleWheelWells", me)
    col.objects.link(obj)
    apply_material(obj, mat_well)
    ensure_box_uvs(obj)
    return obj


def build_gear_doors(side_lbl: str, sx: float, col: bpy.types.Collection, mat_air: bpy.types.Material) -> bpy.types.Object:
    """Build twin clamshell nacelle main-gear doors flanking the recessed wheel well."""
    bm = bmesh.new()
    for dside in (-1.0, 1.0):
        bx = sx + dside * 0.31
        m = (
            Matrix.Translation((bx, 0.45, -0.94))
            @ Matrix.Rotation(math.radians(dside * 7.0), 4, "Y")
            @ Matrix.Diagonal((0.026, 1.48, 0.38, 1.0))
        )
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"GearDoors{side_lbl}")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(f"GearDoors{side_lbl}", me)
    col.objects.link(obj)
    apply_material(obj, mat_air)
    ensure_box_uvs(obj)
    set_smooth_shading(obj)
    return obj


def build_armament_details(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Object:
    """Build crisp Tu-2S exterior armament barrels & collars:
      - Fixed forward wing-root 2x 20 mm ShVAK cannons at |X| = 0.660 m, Y = +0.950 m, Z = +0.460 m
        (strictly inboard of the 3.80 m AV-5-167A prop arcs at |X| = 2.615 - 1.900 = 0.715 m!)
      - Forward dorsal navigator 12.7 mm Berezin UBT mount (pivot Blender (0.0, +0.50, +0.99))
      - Aft dorsal radio-operator 12.7 mm Berezin UBT hatch mount (pivot Blender (0.0, -4.65, +0.66))
      - Ventral LU-68 belly hatch 12.7 mm Berezin UBT mount (pivot Blender (0.0, -6.60, -0.62))
    """
    bm = bmesh.new()
    # 1. Wing-root 2x 20 mm ShVAK cannon fairings & muzzles (Body [+0.950, +-0.660, -0.460])
    for sx in (-0.660, +0.660):
        # Aerodynamic root gun blast-tube fairing flush with wing leading edge
        _cyl_bm(bm, (sx, 0.55, 0.46), (sx, 0.90, 0.46), 0.044, 0.032, segs=10)
        # 20 mm ShVAK barrel protruding cleanly to Y = +0.950
        _cyl_bm(bm, (sx, 0.86, 0.46), (sx, 0.95, 0.46), 0.022, 0.019, segs=10)
        _cyl_bm(bm, (sx, 0.92, 0.46), (sx, 0.955, 0.46), 0.019, 0.024, segs=10)

    # 2. Forward dorsal (navigator) 12.7 mm UBT (pivot (0, +0.50, +0.89), pointing aft-up)
    _cyl_bm(bm, (0.0, 0.54, 0.89), (0.0, -0.28, 1.08), 0.022, 0.015, segs=10)
    _cyl_bm(bm, (0.0, -0.24, 1.07), (0.0, -0.30, 1.085), 0.015, 0.021, segs=10)
    _cyl_bm(bm, (0.0, 0.50, 0.78), (0.0, 0.50, 0.88), 0.075, 0.068, segs=14)

    # 3. Aft dorsal (radio-operator) 12.7 mm UBT (pivot (0, -4.65, +0.60), pointing aft-up)
    _cyl_bm(bm, (0.0, -4.58, 0.59), (0.0, -5.40, 0.80), 0.022, 0.015, segs=10)
    _cyl_bm(bm, (0.0, -5.36, 0.79), (0.0, -5.42, 0.805), 0.015, 0.021, segs=10)
    _cyl_bm(bm, (0.0, -4.65, 0.50), (0.0, -4.65, 0.59), 0.070, 0.062, segs=14)

    # 4. Ventral LU-68 belly hatch 12.7 mm UBT (pivot (0, -6.60, -0.62), pointing aft-down)
    _cyl_bm(bm, (0.0, -6.50, -0.58), (0.0, -7.32, -0.78), 0.022, 0.015, segs=10)
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, -6.58, -0.58)) @ Matrix.Diagonal((0.28, 0.44, 0.14, 1.0)),
    )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("ArmamentDetails")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("ArmamentDetails", me)
    col.objects.link(obj)
    apply_material(obj, mats["gun_metal"])
    ensure_box_uvs(obj)
    set_smooth_shading(obj)
    return obj


def build_interior_bulkheads(
    f_front: bpy.types.Object,
    f_center: bpy.types.Object,
    f_rear: bpy.types.Object,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Build matte dark hull-conforming bulkheads inside glazed nose, navigator bay,
    aft dorsal hatch, and oval waist windows so exterior glazing never shows hollow sky."""
    hull_verts: list[Vector] = []
    hull_polys: list[list[int]] = []
    for fo in (f_front, f_center, f_rear):
        base_i = len(hull_verts)
        mw_f = fo.matrix_world
        hull_verts.extend(mw_f @ v.co for v in fo.data.vertices)
        hull_polys.extend([vi + base_i for vi in p.vertices] for p in fo.data.polygons)
    hull_bvh = BVHTree.FromPolygons(hull_verts, hull_polys)

    tb_bm = bmesh.new()
    n_seg = 24
    # Strictly outside pilot cockpit intrusion box (Y in [1.54, 3.04]):
    # - Glazed nose aft bulkhead at Y = +3.10
    # - Aft pilot partition bulkhead at Y = +1.42
    # - Navigator aft bulkhead at Y = +0.40
    # - Aft dorsal gunner bay bulkheads at Y = -2.68 and Y = -5.20
    # - Oval waist window backing bulkheads at Y = -6.28 and Y = -6.82
    for y_ctr, z_ctr, inset_scale, half_thick, z_lo_cap, z_hi_cap in (
        (3.10, 0.05, 0.88, 0.025, -0.58, 0.52),
        (1.42, 0.10, 0.90, 0.025, -0.62, 0.65),
        (0.40, 0.10, 0.90, 0.025, -0.62, 0.62),
        (-2.68, 0.05, 0.90, 0.025, -0.62, 0.66),
        (-5.20, 0.02, 0.90, 0.025, -0.60, 0.36),
        (-6.28, -0.02, 0.90, 0.025, -0.56, 0.46),
        (-6.82, -0.02, 0.90, 0.025, -0.52, 0.44),
    ):
        ring_pts: list[tuple[float, float]] = []
        origin = Vector((0.0, y_ctr, z_ctr))
        for k in range(n_seg):
            ang = math.tau * k / n_seg
            d = Vector((math.cos(ang), 0.0, math.sin(ang)))
            hit = hull_bvh.ray_cast(origin, d, 2.0)[0]
            if hit is None:
                hit = hull_bvh.ray_cast(origin + d * 2.0, -d, 2.0)[0]
            r = min((hit - origin).length if hit is not None else 0.42, 0.65) * inset_scale
            px = d.x * r
            pz = max(z_lo_cap, min(z_hi_cap, z_ctr + d.z * r))
            ring_pts.append((px, pz))
        fwd_v = [tb_bm.verts.new((px, y_ctr + half_thick, pz)) for px, pz in ring_pts]
        aft_v = [tb_bm.verts.new((px, y_ctr - half_thick, pz)) for px, pz in ring_pts]
        tb_bm.faces.new(fwd_v)
        tb_bm.faces.new(list(reversed(aft_v)))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            tb_bm.faces.new((fwd_v[k], fwd_v[kn], aft_v[kn], aft_v[k]))

    # Dark interior backing plate under glazed nose tunnel & aft dorsal floor
    bmesh.ops.create_cube(
        tb_bm, size=1.0,
        matrix=Matrix.Translation((0.0, 3.62, -0.06)) @ Matrix.Diagonal((0.48, 0.96, 0.03, 1.0)),
    )
    bmesh.ops.create_cube(
        tb_bm, size=1.0,
        matrix=Matrix.Translation((0.0, -3.95, 0.05)) @ Matrix.Diagonal((0.68, 2.35, 0.03, 1.0)),
    )
    bmesh.ops.recalc_face_normals(tb_bm, faces=tb_bm.faces)
    tb_me = bpy.data.meshes.new("CabinBulkheads")
    tb_bm.to_mesh(tb_me)
    tb_bm.free()
    tb_mat = make_material("tu2_cabin_dark", (0.045, 0.055, 0.062), metallic=0.10, roughness=0.88)
    tb_obj = bpy.data.objects.new("CabinBulkheads", tb_me)
    col.objects.link(tb_obj)
    apply_material(tb_obj, tb_mat)
    ensure_box_uvs(tb_obj)
    return tb_obj


def fix_cockpit_visibility_and_mast() -> None:
    """Keep exterior radio-mast base flush above the canopy roof, strip the stray
    internal windscreen bolster bar (`Y=2.618..2.799, Z=0.946..0.997`) from
    `WindscreenFrame`, and parent fallback cockpit stubs under `CockpitInterior`
    so they hide automatically in hero cockpit view."""
    hw = bpy.data.objects.get("ExteriorHardware")
    if hw is not None and hw.type == "MESH":
        lifted = 0
        for v in hw.data.vertices:
            wp = hw.matrix_world @ v.co
            if abs(wp.x) < 0.08 and 2.55 < wp.y < 2.82 and 0.90 < wp.z < 1.060:
                wp.z = 1.062
                v.co = hw.matrix_world.inverted() @ wp
                lifted += 1
        if lifted:
            hw.data.update()
            print(f"[tu2] lifted {lifted} ExteriorHardware radio-mast base verts flush above canopy roof")

        # Strip stray aft-ramp hood rails behind Y=-4.25 that dropped below exterior_hide_cap's
        # Z>0.61 threshold when the aft gunner ramp was shaved flush into the tailcone.
        mw_hw = hw.matrix_world
        bm_hw = bmesh.new()
        bm_hw.from_mesh(hw.data)
        stray_bars = [
            f for f in bm_hw.faces
            if abs((mw_hw @ f.calc_center_median()).x) < 0.30
            and -5.10 < (mw_hw @ f.calc_center_median()).y < -4.25
            and 0.48 < (mw_hw @ f.calc_center_median()).z < 0.68
        ]
        if stray_bars:
            n_sb = len(stray_bars)
            bmesh.ops.delete(bm_hw, geom=stray_bars, context="FACES")
            orphan = [v for v in bm_hw.verts if not v.link_faces]
            if orphan:
                bmesh.ops.delete(bm_hw, geom=orphan, context="VERTS")
            bm_hw.to_mesh(hw.data)
            hw.data.update()
            print(f"[tu2] stripped {n_sb} stray lowered aft-ramp rail faces from ExteriorHardware")
        bm_hw.free()

    ws = bpy.data.objects.get("WindscreenFrame")
    if ws is not None and ws.type == "MESH":
        mw = ws.matrix_world
        bm = bmesh.new()
        bm.from_mesh(ws.data)
        to_del = [
            f for f in bm.faces
            if 2.618 < (mw @ f.calc_center_median()).y < 2.860
            and 0.770 < (mw @ f.calc_center_median()).z < 0.870
        ]
        if to_del:
            n_del = len(to_del)
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            orphan = [v for v in bm.verts if not v.link_faces]
            if orphan:
                bmesh.ops.delete(bm, geom=orphan, context="VERTS")
            bm.to_mesh(ws.data)
            ws.data.update()
            print(f"[tu2] stripped {n_del} stray internal bolster faces from WindscreenFrame")
        bm.free()

    ci = bpy.data.objects.get("CockpitInterior")
    if ci is not None:
        bpy.context.view_layer.update()
        ci_inv = ci.matrix_world.inverted()
        for nm in (
            "FallbackFloor",
            "NeedleAirspeed", "NeedleAltimeter", "NeedleCoolant",
            "NeedleFuel", "NeedleManifold", "NeedleOil", "NeedleRpm",
        ):
            obj = bpy.data.objects.get(nm)
            if obj is not None and obj.parent is not ci:
                obj.parent = ci
                obj.matrix_parent_inverse = ci_inv


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=DEFAULT_SRC_GLB)
    parser.add_argument("--fast", action="store_true", help="Skip 4K bake & skin synthesis for quick geometry check")
    parser.add_argument("--patch-blend", action="store_true", help="Patch saved tu2.blend and re-export LOD0 cleanly")
    cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(cli_args)
    if args.patch_blend:
        bpy.ops.wm.open_mainfile(filepath=OUT_BLEND)
        fix_cockpit_visibility_and_mast()
        bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
        export_aircraft_glb(OUT_GLB)
        tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
        print(f"[tu2] patch-blend exported {OUT_GLB} (tris={tris})")
        return
    fast_mode = args.fast or os.environ.get("AIRCRAFT_FAST", "0") == "1"

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.source)

    # Rotate 180 deg Z (nose -Y -> +Y), level -11.91 deg about X, shift CoG to (0, 0, 0)
    rot_z = Matrix.Rotation(math.pi, 4, "Z")
    rot_x = Matrix.Rotation(math.radians(LEVEL_PITCH_DEG), 4, "X")
    base_xform = Matrix.Translation(COG_SHIFT) @ rot_x @ rot_z

    meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    by_name = {o.name: o for o in meshes}

    # Strip ALL third-party materials, UVs, and vertex colors immediately on import
    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(base_xform @ mw)
        o.data.update()
        o.data.materials.clear()
        while o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers[-1])
        set_smooth_shading(o)

    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat)

    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_env = bpy.data.collections.new("TmpEnv")
    bpy.context.scene.collection.children.link(col_ext)
    bpy.context.scene.collection.children.link(col_cock)
    bpy.context.scene.collection.children.link(col_env)

    mats = create_common_materials(TEX_DIR, "tu2", load_airframe=False)
    mats["vvs_red_spinner"] = make_material("vvs_red_spinner", (0.58, 0.065, 0.055), metallic=0.18, roughness=0.38)
    mats["wheel_well"] = make_material("wheel_well", (0.28, 0.34, 0.36), metallic=0.18, roughness=0.72)

    # 1. Classify source skin objects cleanly:
    #    - Object_11: twin endplate vertical fins (X = +-2.60)
    #    - Object_13: fuselage flanks
    #    - Object_15, Object_16, Object_17: twin ASh-82FN radial nacelles (top/side/bottom)
    #    - Object_6, Object_7: top & bottom skins of fuselage, wings, ailerons, flaps, tailplane, elevators
    fin_parts = separate_loose(by_name["Object_11"], "O11")
    fin_l_parts = [o for o in fin_parts if obj_center(o).x < 0]
    fin_r_parts = [o for o in fin_parts if obj_center(o).x >= 0]

    fuse_parts: list[bpy.types.Object] = [by_name["Object_13"]]
    nac_parts: list[bpy.types.Object] = [by_name["Object_15"], by_name["Object_16"], by_name["Object_17"]]
    wing_parts: list[bpy.types.Object] = []
    tail_parts: list[bpy.types.Object] = []

    o6_parts = separate_loose(by_name["Object_6"], "O6")
    o7_parts = separate_loose(by_name["Object_7"], "O7")
    for o in o6_parts + o7_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        if (mx.x - mn.x) < 0.005 and (mx.y - mn.y) < 0.005:
            # Tiny degenerate nose tip sliver
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        if abs(c.x) < 0.50 and (mx.y - mn.y) > 9.0:
            fuse_parts.append(o)
        elif mx.y < -6.50:
            tail_parts.append(o)
        else:
            wing_parts.append(o)

    print(
        f"[tu2] classified source skins: fuse={len(fuse_parts)} nac={len(nac_parts)} "
        f"wing={len(wing_parts)} tail={len(tail_parts)} finL={len(fin_l_parts)} finR={len(fin_r_parts)}"
    )

    # Apply Spec 0138 shape refinement BEFORE building envelopes, control-surface bisections,
    # cockpit aperture cut, glazing split, and hardware classification so all parts stay 100% locked!
    deform_fuse_and_canopy_objects(fuse_parts + [by_name["Object_9"], by_name["Object_25"], by_name["Object_4"]])
    deform_inner_wing_objects(wing_parts)
    deform_twin_fin_objects(fin_l_parts + fin_r_parts)

    # Keep UNDECIMATED envelopes for razor-accurate hinge ray-casting & normal transfer
    fuse_env = join_objects([duplicate_mesh(o, f"FE_{i}", col_env) for i, o in enumerate(fuse_parts)], "FuseEnv", col_env)
    wing_env = join_objects([duplicate_mesh(o, f"WE_{i}", col_env) for i, o in enumerate(wing_parts)], "WingEnv", col_env)
    tail_env = join_objects([duplicate_mesh(o, f"TE_{i}", col_env) for i, o in enumerate(tail_parts)], "TailEnv", col_env)
    fin_l_env = join_objects([duplicate_mesh(o, f"FLE_{i}", col_env) for i, o in enumerate(fin_l_parts)], "FinLEnv", col_env)
    fin_r_env = join_objects([duplicate_mesh(o, f"FRE_{i}", col_env) for i, o in enumerate(fin_r_parts)], "FinREnv", col_env)

    # 2. Fuselage: join, weld, orient outward, decimate (~9k tris), bisect Front/Center/Rear,
    #    and cut open the pilot cockpit aperture in FuselageCenter!
    fuse_all = join_objects(fuse_parts, "FuseAll", col_ext)
    weld_and_orient(fuse_all, dist=0.0020)
    orient_closed_islands_outward(fuse_all)
    decimate(fuse_all, 0.16)

    # Bisect at Y = +3.08 (windscreen foot arch) and Y = +1.46 (aft pilot greenhouse bulkhead)
    f_front, fuse_mid_aft = bisect_split(
        fuse_all, "FuselageFront", "FuseMidAft", (0.0, 3.08, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    f_center, f_rear = bisect_split(
        fuse_mid_aft, "FuselageCenter", "FuselageRear", (0.0, 1.46, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    bpy.data.objects.remove(fuse_all, do_unlink=True)
    bpy.data.objects.remove(fuse_mid_aft, do_unlink=True)
    cut_cockpit_aperture(f_center)

    # 3. Wing & Tailplane: join, weld, decimate, split L/R BEFORE bisecting control surfaces
    wing_all = join_objects(wing_parts, "WingAll", col_ext)
    weld_and_orient(wing_all, dist=0.0025)
    orient_closed_islands_outward(wing_all)
    decimate(wing_all, 0.24)
    wing_r, wing_l = bisect_split(wing_all, "WingR", "WingL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(wing_all, do_unlink=True)

    tail_all = join_objects(tail_parts, "TailAll", col_ext)
    weld_and_orient(tail_all, dist=0.0025)
    orient_closed_islands_outward(tail_all)
    decimate(tail_all, 0.34)
    stab_r, stab_l = bisect_split(tail_all, "StabR", "StabL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(tail_all, do_unlink=True)

    # 3a. Ailerons (|X| = 5.38..8.92 m, straight hinge at 68% chord)
    ail_hy_root_l, ail_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 5.38, 8.92, 0.68, y_probe=-0.4)
    ail_hy_root_r, ail_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 5.38, 8.92, 0.68, y_probe=-0.4)
    ail_hy_root = 0.5 * (ail_hy_root_l + ail_hy_root_r)
    ail_hy_tip = 0.5 * (ail_hy_tip_l + ail_hy_tip_r)
    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1.0, 5.38, 8.92, ail_hy_root, ail_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=14, n_chord=8, te_fit_degree=None,
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1.0, 5.38, 8.92, ail_hy_root, ail_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=14, n_chord=8, te_fit_degree=None,
    )

    # 3b. Flaps (|X| = 3.34..5.32 m, outboard of ASh-82FN nacelles, straight hinge at 74% chord)
    flp_hy_root_l, flp_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 3.34, 5.32, 0.74, y_probe=-0.6)
    flp_hy_root_r, flp_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 3.34, 5.32, 0.74, y_probe=-0.6)
    flp_hy_root = 0.5 * (flp_hy_root_l + flp_hy_root_r)
    flp_hy_tip = 0.5 * (flp_hy_tip_l + flp_hy_tip_r)
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1.0, 3.34, 5.32, flp_hy_root, flp_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1.0, 3.34, 5.32, flp_hy_root, flp_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )

    # 3c. Elevators (|X| = 0.44..2.18 m, straight hinge at 56% chord)
    el_hy_root_l, el_hy_tip_l = chord_fraction_hinge([tail_env], -1.0, 0.44, 2.18, 0.56, y_probe=-8.0)
    el_hy_root_r, el_hy_tip_r = chord_fraction_hinge([tail_env], +1.0, 0.44, 2.18, 0.56, y_probe=-8.0)
    el_hy_root = 0.5 * (el_hy_root_l + el_hy_root_r)
    el_hy_tip = 0.5 * (el_hy_tip_l + el_hy_tip_r)
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.44, 2.18, el_hy_root, el_hy_tip,
        [stab_l], [tail_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.44, 2.18, el_hy_root, el_hy_tip,
        [stab_r], [tail_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )

    ail_l, ail_r = surf_ail_l.obj, surf_ail_r.obj
    flp_l, flp_r = surf_flp_l.obj, surf_flp_r.obj
    elev_l, elev_r = surf_el_l.obj, surf_el_r.obj

    def tuck_cove(cove: bpy.types.Object, host: bpy.types.Object, inset: float = 0.010) -> None:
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
            for dy_p in (0.0, 0.03, 0.07):
                hi = hbvh.ray_cast(Vector((wp.x, wp.y + dy_p, wp.z + 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)[0]
                lo = hbvh.ray_cast(Vector((wp.x, wp.y + dy_p, wp.z - 2.0)), Vector((0.0, 0.0, 1.0)), 4.0)[0]
                if hi is not None and lo is not None:
                    break
            if hi is not None and lo is not None and hi.z > lo.z + 2.0 * inset:
                nz_ = max(lo.z + inset, min(hi.z - inset, wp.z))
                if nz_ != wp.z:
                    wp.z = nz_
                    v.co = mwi_c @ wp
        cove.data.update()

    tuck_cove(surf_ail_l.cove, wing_l, 0.012)
    tuck_cove(surf_ail_r.cove, wing_r, 0.012)
    tuck_cove(surf_flp_l.cove, wing_l, 0.010)
    tuck_cove(surf_flp_r.cove, wing_r, 0.010)
    tuck_cove(surf_el_l.cove, stab_l, 0.008)
    tuck_cove(surf_el_r.cove, stab_r, 0.008)

    wing_main = join_objects([wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove], "WingMain", col_ext)
    stab = join_objects([stab_l, stab_r, surf_el_l.cove, surf_el_r.cove], "Tailplane", col_ext)

    # 4. Twin endplate vertical fins & twin rudders (X = ±2.600 m, hinge_y = -8.260)
    fin_l_obj = join_objects(fin_l_parts, "FinL", col_ext)
    fin_r_obj = join_objects(fin_r_parts, "FinR", col_ext)
    for fo in (fin_l_obj, fin_r_obj):
        weld_and_orient(fo, dist=0.0020)
        orient_closed_islands_outward(fo)
        decimate(fo, 0.28)

    rud_l, fin_cove_l, rud_axis_l, rud_piv_l = rebuild_endplate_rudder(
        "L", -2.600, fin_l_obj, fin_l_env, col_ext, mats["airframe"], hinge_y=-8.260,
    )
    rud_r, fin_cove_r, rud_axis_r, rud_piv_r = rebuild_endplate_rudder(
        "R", +2.600, fin_r_obj, fin_r_env, col_ext, mats["airframe"], hinge_y=-8.260,
    )
    fins_static = join_objects([fin_l_obj, fin_r_obj, fin_cove_l, fin_cove_r], "TwinFins", col_ext)

    for o in list(col_env.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_env)

    # 5. Twin Shvetsov ASh-82FN radial nacelles (tagged part_tag = 5)
    nacelles = join_objects(nac_parts, "Nacelles", col_ext)
    weld_and_orient(nacelles, dist=0.0020)
    orient_closed_islands_outward(nacelles)
    decimate(nacelles, 0.12)

    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab, 2)
    set_tag_attribute(nacelles, 5)
    set_tag_attribute(fins_static, 7)
    ext_static = join_objects([wing_main, stab, nacelles, fins_static], "ExteriorStatic", col_ext)

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ail_l, 1), (ail_r, 1), (flp_l, 1), (flp_r, 1),
        (elev_l, 2), (elev_r, 2), (rud_l, 7), (rud_r, 7),
    ):
        set_tag_attribute(o, t)

    wheel_wells = build_nacelle_wheel_wells(col_ext, mats["wheel_well"])
    gear_doors_l = build_gear_doors("L", -NAC_X, col_ext, mats["airframe"])
    gear_doors_r = build_gear_doors("R", +NAC_X, col_ext, mats["airframe"])
    set_tag_attribute(gear_doors_l, 5)
    set_tag_attribute(gear_doors_r, 5)

    # 6. Glazing: Object_9 (3 islands: pilot/navigator greenhouse, rear dorsal canopy, glazed nose)
    #    + Object_25 (oval rear fuselage waist windows)
    o9_parts = separate_loose(by_name["Object_9"], "O9")
    pilot_glz_parts, aft_nose_glz_parts = [], []
    for o in o9_parts:
        mn, mx = obj_bbox(o)
        if mn.y > 0.2 and mx.y < 3.4 and mx.z > 0.65:
            pilot_glz_parts.append(o)
        else:
            aft_nose_glz_parts.append(o)
    pilot_glz = join_objects(pilot_glz_parts, "PilotGlzAll", col_ext)
    decimate(pilot_glz, 0.34)

    pg_verts = [pilot_glz.matrix_world @ v.co for v in pilot_glz.data.vertices]
    pg_polys = [list(p.vertices) for p in pilot_glz.data.polygons]
    pilot_glass_bvh = BVHTree.FromPolygons(pg_verts, pg_polys)

    # Split pilot glazing at front windscreen bow arch (Y = +2.595) -> Canopy (windscreen) & CanopyHoodGlass (aft greenhouse)
    canopy_glass, canopy_hood = bisect_split(
        pilot_glz, "Canopy", "CanopyHoodGlass", (0.0, 2.595, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    bpy.data.objects.remove(pilot_glz, do_unlink=True)

    nose_aft_glz = join_objects(aft_nose_glz_parts + [by_name["Object_25"]], "NoseAndAftGlass", col_ext)
    decimate(nose_aft_glz, 0.40)

    # 7. Spinners (Object_27) & Nav Lights (Object_19 port, Object_21 starboard, Object_23 tail)
    o27_parts = separate_loose(by_name["Object_27"], "O27")
    spin_l_parts = [o for o in o27_parts if obj_center(o).x < 0]
    spin_r_parts = [o for o in o27_parts if obj_center(o).x >= 0]

    nav_port = by_name["Object_19"]
    nav_stbd = by_name["Object_21"]
    nav_tail = by_name["Object_23"]
    nav_port.name = "NavLightPort"
    nav_port.data.name = "NavLightPort"
    nav_stbd.name = "NavLightStarboard"
    nav_stbd.data.name = "NavLightStarboard"
    nav_tail.name = "NavLightTail"
    nav_tail.data.name = "NavLightTail"
    for nl in (nav_port, nav_stbd, nav_tail):
        for c in list(nl.users_collection):
            c.objects.unlink(nl)
        col_ext.objects.link(nl)

    # 8. Object_4: classify every single island cleanly, STRIPPING 3D fin stars/numbers,
    #    static rudder trim tabs, static belly display bar, crude gun stubs & source cockpit junk!
    o4_parts = separate_loose(by_name["Object_4"], "O4")
    prop_l_parts, prop_r_parts = [], []
    tyre_l_parts, tyre_r_parts = [], []
    hub_l_parts, hub_r_parts = [], []
    strut_l_parts, strut_r_parts = [], []
    tw_tyre_parts, tw_hub_parts, tw_fork_parts = [], [], []
    ws_frame_parts, hood_frame_parts = [], []
    hw_parts: list[bpy.types.Object] = []
    stripped = {"decals": 0, "trim_tabs": 0, "belly_bar": 0, "old_guns": 0, "cockpit_junk": 0, "old_exhaust": 0}

    for o in o4_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z

        # 8a. STRIP floating 3D fin red stars & fin numbers (|X| in [2.60..2.70], Y in [-8.6..-7.5])
        if 2.58 < abs(c.x) < 2.72 and -8.65 < c.y < -7.50 and dx < 0.12 and dz > 0.40:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["decals"] += 1
            continue

        # 8b. STRIP static rudder trim tabs on twin fins (|X| in [2.60..2.65], Y < -8.55)
        if 2.58 < abs(c.x) < 2.66 and c.y < -8.55 and dz > 0.60:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["trim_tabs"] += 1
            continue

        # 8c. STRIP static under-belly display rail & brackets across bomb bay (|X|<0.30, Y in [-2.5..+0.0], Z < -0.60)
        if abs(c.x) < 0.30 and -2.50 < c.y < 0.05 and mx.z < -0.58:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["belly_bar"] += 1
            continue

        # 8d. STRIP crude source gun barrels (replaced by crisp authored ArmamentDetails)
        if abs(c.x) < 0.08 and (
            (-5.40 < c.y < -4.40 and 0.42 < c.z < 0.72)      # dorsal_aft old barrel
            or (-7.30 < c.y < -6.50 and -0.75 < c.z < -0.50)  # ventral old barrel
            or (-0.45 < c.y < 0.60 and 0.60 < c.z < 1.15)     # dorsal_fwd old barrel
        ):
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["old_guns"] += 1
            continue

        # 8e. STRIP asymmetric outboard-only exhaust stubs (replaced by crisp symmetric ExhaustStacks)
        if 3.20 < abs(c.x) < 3.48 and 1.75 < c.y < 2.05 and -0.20 < c.z < 0.05:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["old_exhaust"] += 1
            continue

        # 8f. Cowling front lip rings (|X|~2.615, Y~2.875, dia~1.02) -> static ExteriorHardware
        if abs(abs(c.x) - NAC_X) < 0.06 and 2.80 < c.y < 2.95 and 0.92 < dx < 1.12 and 0.92 < dz < 1.12 and dy < 0.22:
            hw_parts.append(o)
            continue

        # 8g. Spinner backplate rings (|X|~2.615, Y~2.90, dx~0.68) & spinner tips (|X|~2.615, Y~3.515)
        if abs(abs(c.x) - NAC_X) < 0.06 and 2.85 < c.y < 2.95 and 0.60 < dx < 0.76 and 0.60 < dz < 0.76 and dy < 0.08:
            (spin_l_parts if c.x < 0 else spin_r_parts).append(o)
            continue
        if abs(abs(c.x) - NAC_X) < 0.06 and 3.45 < c.y < 3.60 and dx < 0.08:
            (spin_l_parts if c.x < 0 else spin_r_parts).append(o)
            continue

        # 8h. Propeller blades (Y in [2.95..3.08], |X| > 0.90, radial blades > 1000 polys each)
        if 2.94 < c.y < 3.08 and abs(c.x) > 0.90 and max(dx, dz) > 0.90 and len(o.data.polygons) > 1000:
            (prop_l_parts if c.x < 0 else prop_r_parts).append(o)
            continue

        # 8h. Pilot & navigator cockpit zone (|X| < 0.50, Y in [0.40..3.20], Z in [-0.45..1.12]):
        #     Keep genuine exterior canopy frame hoops/rails hugging pilot_glass_bvh; STRIP all interior junk!
        if abs(c.x) < 0.50 and 0.40 < c.y < 3.20 and mn.z > -0.45 and mx.z < 1.12:
            verts_list = list(o.data.vertices)
            step = max(1, len(verts_list) // 16)
            sample_vs = [o.matrix_world @ v.co for v in verts_list[::step]]
            dists = [pilot_glass_bvh.find_nearest(v)[3] for v in sample_vs]
            max_d = max(dists) if dists else 9.0
            mean_d = sum(dists) / len(dists) if dists else 9.0
            if mean_d < 0.045 and max_d < 0.090 and mn.z > 0.43:
                (ws_frame_parts if c.y >= 2.595 else hood_frame_parts).append(o)
            else:
                bpy.data.objects.remove(o, do_unlink=True)
                stripped["cockpit_junk"] += 1
            continue

        # 8i. Main landing gear (|X| in [2.18..2.90], Y in [-0.35..1.45], mn.z < -0.60)
        if 2.18 < abs(c.x) < 2.90 and -0.35 < c.y < 1.45 and mn.z < -0.60:
            is_left = c.x < 0
            if dy > 0.85 and dz > 0.85 and abs(dy - dz) < 0.05:
                (tyre_l_parts if is_left else tyre_r_parts).append(o)
            elif 0.45 < dy < 0.60 and 0.45 < dz < 0.60 and abs(dy - dz) < 0.03:
                (hub_l_parts if is_left else hub_r_parts).append(o)
            else:
                (strut_l_parts if is_left else strut_r_parts).append(o)
            continue

        # 8j. Tail landing gear (|X| < 0.25, Y in [-8.05..-7.50], mn.z < -0.30)
        if abs(c.x) < 0.25 and -8.05 < c.y < -7.50 and mn.z < -0.30:
            if 0.36 < dy < 0.48 and 0.36 < dz < 0.48 and abs(dy - dz) < 0.03:
                tw_tyre_parts.append(o)
            elif 0.16 < dy < 0.25 and 0.16 < dz < 0.25 and abs(dy - dz) < 0.02:
                tw_hub_parts.append(o)
            else:
                tw_fork_parts.append(o)
            continue

        hw_parts.append(o)

    print(
        f"[tu2] o4: propL={len(prop_l_parts)} propR={len(prop_r_parts)} "
        f"tyreL={len(tyre_l_parts)}+{len(hub_l_parts)}hub tyreR={len(tyre_r_parts)}+{len(hub_r_parts)}hub "
        f"strutL={len(strut_l_parts)} strutR={len(strut_r_parts)} "
        f"tw={len(tw_tyre_parts)}+{len(tw_hub_parts)}hub+{len(tw_fork_parts)}fork "
        f"wsFrm={len(ws_frame_parts)} hoodFrm={len(hood_frame_parts)} "
        f"hw={len(hw_parts)} stripped={stripped}"
    )

    # Rebuild 3-blade AV-5-167A 3.80 m propellers from source blade geometry
    spin_l_mesh = join_objects(spin_l_parts, "PropSpinnerL", col_ext) if spin_l_parts else None
    spin_r_mesh = join_objects(spin_r_parts, "PropSpinnerR", col_ext) if spin_r_parts else None
    prop_y = 3.005
    prop_z = -0.108
    prop_l_mesh = build_three_blade_prop("L", prop_l_parts, Vector((-NAC_X, prop_y, prop_z)), PROP_RADIUS_M, col_ext)
    prop_r_mesh = build_three_blade_prop("R", prop_r_parts, Vector((+NAC_X, prop_y, prop_z)), PROP_RADIUS_M, col_ext)

    tyre_l_mesh = join_objects(tyre_l_parts, "TyreMeshL", col_ext) if tyre_l_parts else None
    tyre_r_mesh = join_objects(tyre_r_parts, "TyreMeshR", col_ext) if tyre_r_parts else None
    hub_l_mesh = join_objects(hub_l_parts, "HubMeshL", col_ext) if hub_l_parts else None
    hub_r_mesh = join_objects(hub_r_parts, "HubMeshR", col_ext) if hub_r_parts else None
    strut_l_mesh = join_objects(strut_l_parts, "StrutMeshL", col_ext) if strut_l_parts else None
    strut_r_mesh = join_objects(strut_r_parts, "StrutMeshR", col_ext) if strut_r_parts else None
    tw_tyre_mesh = join_objects(tw_tyre_parts, "TailWheelMesh", col_ext) if tw_tyre_parts else None
    tw_hub_mesh = join_objects(tw_hub_parts, "TailWheelHubMesh", col_ext) if tw_hub_parts else None
    tw_fork_mesh = join_objects(tw_fork_parts, "TailGearForkMesh", col_ext) if tw_fork_parts else None
    ws_frame_mesh = join_objects(ws_frame_parts, "WindscreenFrame", col_ext) if ws_frame_parts else None
    hood_frame_mesh = join_objects(hood_frame_parts, "CanopyHoodFrame", col_ext) if hood_frame_parts else None
    hw_mesh = join_objects(hw_parts, "ExteriorHardware", col_ext) if hw_parts else None

    for m, r in (
        (tyre_l_mesh, 0.36), (tyre_r_mesh, 0.36), (tw_tyre_mesh, 0.36),
        (ws_frame_mesh, 0.55), (hood_frame_mesh, 0.55),
        (hw_mesh, 0.58),
    ):
        if m is not None:
            decimate(m, r)

    # 9. Add static 14-cyl ASh-82FN radial engine stars, exhaust stacks, armament barrels & dark cabin bulkheads
    radial_eng_obj, exhaust_mesh = build_radial_engines_and_exhausts(col_ext, mats)
    gun_obj = build_armament_details(col_ext, mats)
    bulkheads = build_interior_bulkheads(f_front, f_center, f_rear, col_ext)
    if hw_mesh is not None:
        hw_mesh = join_objects([hw_mesh, radial_eng_obj], "ExteriorHardware", col_ext)
    else:
        radial_eng_obj.name = "ExteriorHardware"
        hw_mesh = radial_eng_obj

    # 10. Triangulate >4-gons, pack shared UV atlas, bake 4K world buffers + Cycles AO, synthesize PBR skin
    triangulate_ngons([o for o in bpy.data.objects if o.type == "MESH"])
    painted = [
        f_front, f_center, f_rear, ext_static,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rud_l, rud_r,
        gear_doors_l, gear_doors_r,
    ]
    if not fast_mode:
        pack_shared_uv_atlas(painted, margin=0.0025)
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "tu2", size=4096, ao_size=1024, ao_samples=24)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats_final = create_common_materials(TEX_DIR, "tu2", load_airframe=True)
        mats["airframe"] = mats_final["airframe"]
    else:
        mats["airframe"].name = "airframe"
        for o in painted:
            ensure_box_uvs(o)

    for o in painted:
        apply_material(o, mats["airframe"])
    for o in (canopy_glass, canopy_hood, nose_aft_glz):
        apply_material(o, mats["glass"])
        ensure_box_uvs(o)
    for o in (ws_frame_mesh, hood_frame_mesh):
        if o:
            apply_material(o, mats["cockpit_dark"])
            ensure_box_uvs(o)
    if hw_mesh:
        apply_material(hw_mesh, mats["dark"])
        ensure_box_uvs(hw_mesh)
    if exhaust_mesh:
        apply_material(exhaust_mesh, mats["hot_steel"])
        ensure_box_uvs(exhaust_mesh)
    for o in (prop_l_mesh, prop_r_mesh):
        if o:
            apply_material(o, mats["prop_blade"])
            ensure_box_uvs(o)
    for o in (spin_l_mesh, spin_r_mesh):
        if o:
            apply_material(o, mats["vvs_red_spinner"])
            ensure_box_uvs(o)
    for o in (tyre_l_mesh, tyre_r_mesh, tw_tyre_mesh):
        if o:
            apply_material(o, mats["tyre"])
            ensure_box_uvs(o)
    for o in (hub_l_mesh, hub_r_mesh, tw_hub_mesh):
        if o:
            apply_material(o, mats["metal_hub"])
            ensure_box_uvs(o)
    for o in (strut_l_mesh, strut_r_mesh, tw_fork_mesh):
        if o:
            apply_material(o, mats["metal_strut"])
            ensure_box_uvs(o)
    apply_material(nav_port, mats["port_lens"])
    apply_material(nav_stbd, mats["starboard_lens"])
    apply_material(nav_tail, mats["tail_lens"])
    for nl in (nav_port, nav_stbd, nav_tail):
        ensure_box_uvs(nl)

    # 11. Twin propeller hierarchies aligned cleanly to symmetric Shvetsov ASh-82FN nacelle axes
    prop_report = {}
    for side, pmesh, smesh, sx in (("L", prop_l_mesh, spin_l_mesh, -NAC_X), ("R", prop_r_mesh, spin_r_mesh, +NAC_X)):
        piv = Vector((sx, prop_y, prop_z))
        emp = empty_node(f"Propeller{side}", piv, col_ext)
        if pmesh:
            pmesh.name = f"PropellerBlades{side}"
            repivot_and_parent(pmesh, piv, emp)
        if smesh:
            smesh.name = f"PropellerSpinner{side}"
            repivot_and_parent(smesh, piv, emp)
        prop_report[side] = [round(v, 4) for v in piv]

    # 12. Twin endplate rudders parented under empty `Rudder` at origin (0,0,0), keeping each
    #     RudderL/R origin on its own exact vertical hinge axis `(±2.600, -8.260, z_mid)` (`Pivot = Vec3F.Zero`)!
    rudder_parent = empty_node("Rudder", (0.0, 0.0, 0.0), col_ext)
    for ro in (rud_l, rud_r):
        bpy.context.view_layer.update()
        ro.parent = rudder_parent
        ro.matrix_parent_inverse = Matrix.Identity(4)

    # 13. Canopy hood hierarchy (Canopy + WindscreenFrame + CanopyHood -> CanopyHoodGlass + CanopyHoodFrame)
    hood_piv = obj_center(canopy_hood) if len(canopy_hood.data.vertices) else Vector((0.0, 1.85, 0.96))
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    if hood_frame_mesh:
        repivot_and_parent(hood_frame_mesh, hood_piv, ch)
    else:
        empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=ch)
    repivot_and_parent(canopy_hood, hood_piv, ch)
    if not ws_frame_mesh:
        empty_node("WindscreenFrame", (0.0, 2.82, 0.92), col_ext)

    # 14. Articulated Landing Gear hierarchies
    wheel_report = {}
    for side, tyre, hub, strut, doors, sx in (
        ("L", tyre_l_mesh, hub_l_mesh, strut_l_mesh, gear_doors_l, -NAC_X),
        ("R", tyre_r_mesh, hub_r_mesh, strut_r_mesh, gear_doors_r, +NAC_X),
    ):
        wh_piv = obj_center(tyre) if tyre else Vector((sx, 0.904, -2.181))
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.62))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        if strut:
            repivot_and_parent(strut, top_piv, mg)
        if doors:
            repivot_and_parent(doors, top_piv, asm)
        if tyre:
            mn, mx = obj_bbox(tyre)
            wheel_report[f"main_{side}"] = {
                "center_B": [round(v, 4) for v in wh_piv],
                "ry": round(0.5 * (mx.y - mn.y), 4),
                "rz": round(0.5 * (mx.z - mn.z), 4),
                "bot_z": round(mn.z, 4),
            }
            repivot_and_parent(tyre, wh_piv, th)
        if hub:
            repivot_and_parent(hub, wh_piv, th)

    tw_piv = obj_center(tw_tyre_mesh) if tw_tyre_mesh else Vector((0.0, -7.779, -0.645))
    tw_top = Vector((0.0, tw_piv.y + 0.14, -0.32))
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
            "bot_z": round(mn.z, 4),
        }
        repivot_and_parent(tw_tyre_mesh, tw_piv, twh)
    if tw_hub_mesh:
        repivot_and_parent(tw_hub_mesh, tw_piv, twh)

    # 15. Contract cockpit stubs (placed strictly inside cockpit well, parented under CockpitInterior)
    empty_node("CockpitInterior", (0.0, 2.240, 0.855), col_cock)
    empty_node("CockpitStatic", (0.0, 2.240, 0.855), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 1.20, 0.25), col_ext)
    add_fallback_floor(col_cock, mats, center=(0.0, 2.22, 0.03), size=(0.66, 1.44, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, 2.72, 0.53))
    fix_cockpit_visibility_and_mast()
    hang_parts("tu2")

    bpy.context.view_layer.update()
    for o in bpy.data.objects:
        if o.type == "MESH" and o.parent is None and (
            tuple(o.rotation_euler) != (0.0, 0.0, 0.0) or tuple(o.scale) != (1.0, 1.0, 1.0)
        ):
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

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
        "RudderL": {"godot_axis": godot_axis(rud_axis_l), "pivot_B": [round(v, 4) for v in rud_piv_l]},
        "RudderR": {"godot_axis": godot_axis(rud_axis_r), "pivot_B": [round(v, 4) for v in rud_piv_r]},
        "props": prop_report,
        "wheels": wheel_report,
    }
    print("[tu2] KINEMATICS=" + json.dumps(kinematics_summary))

    mn_all = Vector((1e9, 1e9, 1e9))
    mx_all = Vector((-1e9, -1e9, -1e9))
    for o in bpy.data.objects:
        if o.type == "MESH" and len(o.data.vertices) > 0:
            mn, mx = obj_bbox(o)
            for i in range(3):
                mn_all[i] = min(mn_all[i], mn[i])
                mx_all[i] = max(mx_all[i], mx[i])
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(
        f"[tu2] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    main()
