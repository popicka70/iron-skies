"""Build the Ilyushin Il-4 (DB-3F) (`il4`) exterior from CC BY 4.0 il4.glb.

Adapts the vetted CC BY 4.0 `manilov.ap` base mesh
(`~/.cache/iron-skies/sketchfab-eastern-front-20261225/il4.glb`,
Sketchfab `0a41d326f797462e87c35a434a2183f0`, SHA-256 `a749ef6db57a806e`)
into the Iron Skies Blender datum (+Y nose, +X starboard, +Z up, origin at CoG,
21.440 m span x ~14.85 m fuselage length):
  - Resets the `Sketchfab_model` root transform, strips ALL 59 bundled materials,
    14 JPEGs, UVs, static hanging 45-36-AN torpedo + shackles + under-nose brackets,
    flat propeller blur discs, retracted nacelle tyres, and oversized raw gun stubs.
  - Symmetrizes left/right airframe halves cleanly around X = 0.000 m, welds open
    loft seams, orients closed islands outward, and refines surface smoothness to
    hit ~45-56k tris LOD0 budget.
  - Preserves the iconic Il-4 silhouette: streamlined glazed navigator nose cone
    (`NoseGlazing` + structural framing + dark navigator interior bulkheads),
    stepped flat-faceted pilot cockpit greenhouse (`Canopy`, `WindscreenFrame`,
    `CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`) with open cockpit
    aperture matching `il4_cockpit.glb`, tapered aft dorsal spine, dorsal UTK-1
    glazed turret blister + 12.7 mm UBT barrel, ventral LU hatch + 7.62 mm ShKAS
    barrel, nose ball-mount 7.62 mm ShKAS, dorsal radio mast & aerial wire, and
    tall single vertical fin/rudder.
  - Authors twin Tumansky M-88B 14-cylinder twin-row radial cylinder banks inside
    both cowlings behind radial cooling shutters, twin 3-blade VISh-23 3.40 m
    twisted propellers (`PropellerL/R`), carved nacelle wheel wells + clamshell
    `GearDoorsL/R` + articulated semi-retracting extended main landing gear
    (`GearMainL/R`/`GearOleoL/R`/`GearOleoPistonL/R`/`GearWheelL/R`/`GearTyreHubL/R`)
    + articulated tailwheel (`GearAssemblyTail`) matching `aircraft.json` contacts!
  - Rebuilds plane-bisected zero-pivot `AileronL/R`, `FlapL/R`, `ElevatorL/R`
    (`hinged_surface.rebuild_trailing_surface`) and tall single `Rudder` (vertical
    sternpost bisection + circular nose + sealed fin cove, `Pivot = Vec3F.Zero`).
  - Packs unified `UVMap`, bakes 4K world buffers (with +20 m offset for 21.44 m
    span) + Cycles AO, synthesizes 100% original Protected ADR-0015 4K VVS ADD
    PBR skin (`build_il4_skin.py`), applies transforms cleanly, and exports
    `il4_lod0.glb` + `il4.blend`.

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
from aircraft_common import loft  # noqa: E402
from skin_closure import close_skin  # noqa: E402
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
DEFAULT_SRC_GLB = os.path.expanduser("~/.cache/iron-skies/sketchfab-eastern-front-20261225/il4.glb")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/il4/model/il4_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/il4/il4.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/il4/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/il4/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_il4_skin.py")

# Exact uniform scale & CoG alignment: wingspan 21.525 -> 21.440 m, length 14.852 m
SCALE_FACTOR = 21.440 / 21.525
RAW_SHIFT = Vector((-0.0265, +0.40, +1.00))

# Authoritative symmetric datum coordinates (Blender +X stbd, +Y nose, +Z up)
# Spec 0138: nacelles moved 0.15 m inward from raw 2.750 -> 2.600 m (track 5.20 m)
NAC_X_RAW = 2.750
NAC_X = 2.600
NAC_INWARD_DX = NAC_X_RAW - NAC_X  # +0.150 m shift toward centerline for port (-X) raw meshes
NAC_Z = -0.300
PROP_Y = 2.820
PROP_RADIUS = 1.700  # 3.40 m VISh-23 3-blade propeller

# Authoritative landing gear contacts matching aircraft.json
# Main: Sim Body [+0.86, ±2.600, +2.30] -> Blender (±2.600, +0.86, -2.30), tyre R=0.50 m
MAIN_WHEEL_Y = 0.860
MAIN_WHEEL_Z = -1.800
MAIN_TYRE_R = 0.500
MAIN_TYRE_W = 0.340
MAIN_TOP_Y = 0.920
MAIN_TOP_Z = -0.520

# Tail: Sim Body [-8.78, 0.0, +0.68] -> Blender (0.0, -8.78, -0.68), tyre R=0.24 m
TAIL_WHEEL_Y = -8.780
TAIL_WHEEL_Z = -0.440
TAIL_TYRE_R = 0.240
TAIL_TYRE_W = 0.160
TAIL_TOP_Y = -8.620
TAIL_TOP_Z = -0.040

# Raw meshes to STRIP completely (torpedo, shackles, flat prop blur discs, retracted wheels, raw gun stubs)
STRIP_PREFIXES = (
    "Cylinder12", "Sphere02", "Circle02", "Ellipse01", "Ellipse02", "Ellipse03",
    "Cylinder03", "opora", "Cylinder13",
    "Cylinder06", "Cylinder17", "Cylinder18", "Cylinder20",
    "Torus01", "Torus02", "Torus03", "Cylinder09",
    "Cylinder04", "Cylinder05", "Cylinder07", "Cylinder08", "Cylinder10",
    "Cylinder01", "Cylinder02",  # Replaced by clean dorsal-spine radio mast clear of windscreen!
    "Box01",  # Replaced by crisp stepped flat-faceted canopy + smooth dorsal spine!
    "Sphere01",  # Replaced by crisp smooth UTK-1 turret dome + collar + 12.7 mm UBT!
    "Cone01", "Cone02",  # Replaced by symmetric centered VISh-23 spinners + 3-blade props!
)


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


def weld_and_orient(o: bpy.types.Object | None, dist: float = 0.004) -> None:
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
            for i in range(1, len(vs) - 1):
                vol += vs[0].dot(vs[i].cross(vs[i + 1])) / 6.0
        if vol < -1e-6:
            bmesh.ops.reverse_faces(bm, faces=comp)
    bm.normal_update()
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def subdivide_smooth(o: bpy.types.Object | None, levels: int = 1, sharp_deg: float = 42.0) -> None:
    """Apply clean Catmull-Clark subdivision preserving sharp trailing/panel edges via crease."""
    if o is None or o.type != "MESH" or len(o.data.polygons) == 0 or levels <= 0:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    crease_layer = bm.edges.layers.float.verify()
    thr = math.radians(sharp_deg)
    for e in bm.edges:
        if len(e.link_faces) == 1:
            e[crease_layer] = 1.0
        elif len(e.link_faces) == 2:
            ang = e.calc_face_angle(0.0)
            if ang > thr:
                e[crease_layer] = 1.0
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()

    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Subd", "SUBSURF")
    mod.levels = levels
    mod.render_levels = levels
    mod.boundary_smooth = "PRESERVE_CORNERS"
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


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


def triangulate_ngons(objs: list[bpy.types.Object]) -> None:
    for o in objs:
        if o is None or o.type != "MESH" or len(o.data.polygons) == 0:
            continue
        if any(len(p.vertices) > 4 for p in o.data.polygons):
            bm = bmesh.new()
            bm.from_mesh(o.data)
            ngons = [f for f in bm.faces if len(f.verts) > 4]
            bmesh.ops.triangulate(bm, faces=ngons)
            bm.to_mesh(o.data)
            bm.free()
            o.data.update()


def mirror_x_copy(src: bpy.types.Object, name: str, col: bpy.types.Collection) -> bpy.types.Object:
    """Create a clean X-mirrored copy with outward-flipped face winding."""
    dup = duplicate_mesh(src, name, col)
    bm = bmesh.new()
    bm.from_mesh(dup.data)
    for v in bm.verts:
        v.co.x = -v.co.x
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(dup.data)
    bm.free()
    dup.data.update()
    set_smooth_shading(dup)
    return dup


def separate_loose(o: bpy.types.Object, prefix: str, col: bpy.types.Collection) -> list[bpy.types.Object]:
    bm = bmesh.new()
    bm.from_mesh(o.data)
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
    out: list[bpy.types.Object] = []
    for idx, comp in enumerate(comps):
        vmap: dict[int, int] = {}
        verts: list[tuple[float, float, float]] = []
        faces: list[tuple[int, ...]] = []
        for f in comp:
            fidx = []
            for v in f.verts:
                if v.index not in vmap:
                    vmap[v.index] = len(verts)
                    verts.append((v.co.x, v.co.y, v.co.z))
                fidx.append(vmap[v.index])
            faces.append(tuple(fidx))
        me = bpy.data.meshes.new(f"{prefix}_{idx}")
        me.from_pydata(verts, [], faces)
        me.update()
        ob = bpy.data.objects.new(f"{prefix}_{idx}", me)
        col.objects.link(ob)
        set_smooth_shading(ob)
        out.append(ob)
    bm.free()
    bpy.data.objects.remove(o, do_unlink=True)
    return out


def bisect_split(
    src: bpy.types.Object,
    pos_name: str,
    neg_name: str,
    plane_co: tuple[float, float, float],
    plane_no: tuple[float, float, float],
    col: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    pco = Vector(plane_co)
    pno = Vector(plane_no).normalized()
    res: list[bpy.types.Object] = []
    for name, clear_inner, clear_outer in ((pos_name, True, False), (neg_name, False, True)):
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
            clear_inner=clear_inner,
            clear_outer=clear_outer,
        )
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
        res.append(dup)
    return res[0], res[1]


def _cyl_bm(
    bm: bmesh.types.BMesh,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    r0: float,
    r1: float,
    segs: int = 12,
) -> None:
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


def _torus_tyre_bm(
    bm: bmesh.types.BMesh,
    center: tuple[float, float, float],
    outer_r: float,
    width: float,
    hub_r: float,
    maj_segs: int = 28,
    min_segs: int = 14,
) -> None:
    """Build a realistic balloon aircraft tyre (rotation axis = X) with exact outer_r."""
    cx, cy, cz = center
    r_mid = 0.5 * (outer_r + hub_r)
    r_z = 0.5 * (outer_r - hub_r)
    r_x = 0.5 * width
    rings = []
    for i in range(maj_segs):
        th = math.tau * i / maj_segs
        ct, st = math.cos(th), math.sin(th)
        ring = []
        for j in range(min_segs):
            ph = math.tau * j / min_segs
            # Slightly flattened tread profile
            sx = r_x * math.sin(ph)
            sr = r_z * math.cos(ph)
            rad = r_mid + sr
            ring.append(bm.verts.new((cx + sx, cy + rad * ct, cz + rad * st)))
        rings.append(ring)
    for i in range(maj_segs):
        in_ = (i + 1) % maj_segs
        for j in range(min_segs):
            jn = (j + 1) % min_segs
            bm.faces.new((rings[i][j], rings[in_][j], rings[in_][jn], rings[i][jn]))


def cut_cockpit_aperture(f_center: bpy.types.Object) -> None:
    """Cut clean rectangular-oval pilot cockpit aperture in FuselageCenter top deck
    so the hero 3D cockpit (`il4_cockpit.glb`) seals flush with zero hull intrusion!
    """
    bm = bmesh.new()
    bm.from_mesh(f_center.data)
    mw = f_center.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)

    # Cut clean cockpit box planes Y in [+0.16, +1.64], X in [-0.47, +0.47], Z > +0.96
    for pco, pno in (
        ((0.0, 1.64, 1.15), (0.0, 1.0, 0.0)),
        ((0.0, 0.16, 1.15), (0.0, 1.0, 0.0)),
        ((-0.47, 0.90, 1.15), (1.0, 0.0, 0.0)),
        ((+0.47, 0.90, 1.15), (1.0, 0.0, 0.0)),
    ):
        top_geom = []
        for f in bm.faces:
            c = f.calc_center_median()
            if c.z > 0.85 and -0.05 < c.y < 1.85 and abs(c.x) < 0.65:
                top_geom.append(f)
        if top_geom:
            edges = list({e for f in top_geom for e in f.edges})
            verts = list({v for f in top_geom for v in f.verts})
            bmesh.ops.bisect_plane(
                bm,
                geom=verts + edges + top_geom,
                plane_co=Vector(pco),
                plane_no=Vector(pno),
                clear_inner=False,
                clear_outer=False,
            )

    to_del = []
    for f in bm.faces:
        c = f.calc_center_median()
        if c.z > 0.96 and 0.16 < c.y < 1.64 and abs(c.x) < 0.47:
            to_del.append(f)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.transform(mwi)
    bm.to_mesh(f_center.data)
    bm.free()
    f_center.data.update()
    print(f"[il4] cut cockpit aperture: removed {len(to_del)} upper deck faces")


def build_stepped_canopy_and_spine(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Build authentic stepped Il-4 flat-faceted pilot greenhouse & tapered aft dorsal spine:
      - `Canopy`: flat armoured front windscreen + angled quarter-glass panes (Y = 1.34..1.68)
      - `WindscreenFrame`: crisp VVS exterior steel windscreen mullions & sill arch
      - `CanopyHoodGlass`: pilot greenhouse roof & side panes (Y = 0.16..1.34)
      - `CanopyHoodFrame`: pilot greenhouse bows & longitudinal upper/lower rails
      - `DorsalSpineFairing`: opaque tapered fairing behind canopy (Y = -2.95..+0.16, painted airframe)

    Coordinates synced 1:1 with `build_il4_cockpit.py` (pilot eye at (0.0, 0.920, 1.380)):
      - Front armoured pane bottom `(±0.24, 1.68, 1.18)` -> top `(±0.24, 1.34, 1.53)` (rake 44.2 deg!)
      - Quarter panes `(±0.24, 1.68, 1.18)` -> `(±0.49, 1.46, 1.03)` -> `(±0.35, 1.34, 1.51)`
      - Roof crown at Z = 1.53 m (150 mm headroom above eye Z = 1.38 m!)
    """
    # 1. Windscreen glass (`Canopy`)
    bm_ws = bmesh.new()
    # Center flat armoured pane
    v_bl = bm_ws.verts.new((-0.24, 1.68, 1.18))
    v_br = bm_ws.verts.new((+0.24, 1.68, 1.18))
    v_tr = bm_ws.verts.new((+0.24, 1.34, 1.53))
    v_tl = bm_ws.verts.new((-0.24, 1.34, 1.53))
    bm_ws.faces.new((v_bl, v_br, v_tr, v_tl))
    # Port & starboard quarter panes wrapping back to greenhouse sill at Y=1.34
    for s in (-1.0, 1.0):
        b0 = bm_ws.verts.new((s * 0.24, 1.68, 1.18))
        b1 = bm_ws.verts.new((s * 0.48, 1.50, 1.04))
        b2 = bm_ws.verts.new((s * 0.50, 1.34, 1.02))
        t2 = bm_ws.verts.new((s * 0.36, 1.34, 1.51))
        t0 = bm_ws.verts.new((s * 0.24, 1.34, 1.53))
        if s > 0:
            bm_ws.faces.new((b0, b1, t2, t0))
            bm_ws.faces.new((b1, b2, t2))
        else:
            bm_ws.faces.new((t0, t2, b1, b0))
            bm_ws.faces.new((t2, b2, b1))
    bmesh.ops.recalc_face_normals(bm_ws, faces=bm_ws.faces)
    me_ws = bpy.data.meshes.new("Canopy")
    bm_ws.to_mesh(me_ws)
    bm_ws.free()
    canopy_glass = bpy.data.objects.new("Canopy", me_ws)
    col.objects.link(canopy_glass)

    # 2. Windscreen mullions (`WindscreenFrame`)
    bm_wf = bmesh.new()
    # Top windscreen brow bar & bottom sill curve
    _cyl_bm(bm_wf, (-0.24, 1.34, 1.53), (+0.24, 1.34, 1.53), 0.014, 0.014, segs=6)
    _cyl_bm(bm_wf, (-0.24, 1.68, 1.18), (+0.24, 1.68, 1.18), 0.016, 0.016, segs=6)
    for s in (-1.0, 1.0):
        # Armored center-pane A-pillars
        _cyl_bm(bm_wf, (s * 0.24, 1.68, 1.18), (s * 0.24, 1.34, 1.53), 0.015, 0.014, segs=6)
        # Quarter-pane framing & sill
        _cyl_bm(bm_wf, (s * 0.24, 1.68, 1.18), (s * 0.48, 1.50, 1.04), 0.016, 0.016, segs=6)
        _cyl_bm(bm_wf, (s * 0.48, 1.50, 1.04), (s * 0.50, 1.34, 1.02), 0.016, 0.016, segs=6)
        _cyl_bm(bm_wf, (s * 0.48, 1.50, 1.04), (s * 0.36, 1.34, 1.51), 0.013, 0.013, segs=6)
        _cyl_bm(bm_wf, (s * 0.24, 1.34, 1.53), (s * 0.36, 1.34, 1.51), 0.014, 0.014, segs=6)
        _cyl_bm(bm_wf, (s * 0.50, 1.34, 1.02), (s * 0.36, 1.34, 1.51), 0.015, 0.015, segs=6)
    bmesh.ops.recalc_face_normals(bm_wf, faces=bm_wf.faces)
    me_wf = bpy.data.meshes.new("WindscreenFrame")
    bm_wf.to_mesh(me_wf)
    bm_wf.free()
    ws_frame = bpy.data.objects.new("WindscreenFrame", me_wf)
    col.objects.link(ws_frame)

    # 3. Canopy hood glass (`CanopyHoodGlass`, Y in [+0.16, +1.34])
    hood_ys = (1.34, 0.94, 0.54, 0.16)
    hood_rings = []
    for yy in hood_ys:
        # Slight aft crown taper from 1.53 at front bow to 1.50 at rear bow
        t = (1.34 - yy) / (1.34 - 0.16)
        z_top = 1.53 - 0.03 * t
        z_sh = 1.51 - 0.03 * t
        hw_sill = 0.50 - 0.02 * t
        hw_top = 0.36 - 0.02 * t
        z_sill = 1.02 + 0.02 * t
        hood_rings.append([
            (-hw_sill, yy, z_sill),
            (-hw_top, yy, z_sh),
            (-0.24, yy, z_top),
            (+0.24, yy, z_top),
            (+hw_top, yy, z_sh),
            (+hw_sill, yy, z_sill),
        ])
    bm_hg = bmesh.new()
    v_rows = [[bm_hg.verts.new(p) for p in r] for r in hood_rings]
    for i in range(len(v_rows) - 1):
        for j in range(len(v_rows[0]) - 1):
            bm_hg.faces.new((v_rows[i][j], v_rows[i + 1][j], v_rows[i + 1][j + 1], v_rows[i][j + 1]))
    bmesh.ops.recalc_face_normals(bm_hg, faces=bm_hg.faces)
    me_hg = bpy.data.meshes.new("CanopyHoodGlass")
    bm_hg.to_mesh(me_hg)
    bm_hg.free()
    hood_glass = bpy.data.objects.new("CanopyHoodGlass", me_hg)
    col.objects.link(hood_glass)

    # 4. Canopy hood frame (`CanopyHoodFrame`: bows + upper roof rails + lower sill rails)
    bm_hf = bmesh.new()
    for ring in hood_rings:
        for j in range(len(ring) - 1):
            _cyl_bm(bm_hf, ring[j], ring[j + 1], 0.013, 0.013, segs=6)
    for j in (0, 1, 2, 3, 4, 5):
        rad = 0.015 if j in (0, 5) else 0.011
        for i in range(len(hood_rings) - 1):
            _cyl_bm(bm_hf, hood_rings[i][j], hood_rings[i + 1][j], rad, rad, segs=6)
    bmesh.ops.recalc_face_normals(bm_hf, faces=bm_hf.faces)
    me_hf = bpy.data.meshes.new("CanopyHoodFrame")
    bm_hf.to_mesh(me_hf)
    bm_hf.free()
    hood_frame = bpy.data.objects.new("CanopyHoodFrame", me_hf)
    col.objects.link(hood_frame)

    # 5. Streamlined aft dorsal spine fairing (`DorsalSpineFairing`, Y = -1.95..+0.16, painted airframe!)
    # Spec 0140: drops cleanly behind the pilot canopy to the low flat dorsal spine ahead of UTK-1 (Ily-4.jpg, FM 30-30, GVG).
    spine_stations = (
        (+0.16, 0.48, 0.34, 1.04, 1.49),
        (-0.20, 0.45, 0.31, 1.04, 1.44),
        (-0.65, 0.40, 0.25, 1.04, 1.34),
        (-1.15, 0.33, 0.18, 1.04, 1.21),
        (-1.60, 0.22, 0.10, 1.04, 1.13),
        (-1.95, 0.10, 0.04, 1.04, 1.09),
    )
    spine_rings = []
    for yy, hw0, hw1, z0, z1 in spine_stations:
        ring = []
        n_s = 12
        for k in range(n_s):
            ang = math.pi * k / (n_s - 1)  # 0 (+X) -> pi (-X)
            ca, sa = math.cos(ang), math.sin(ang)
            rx = hw0 * (1.0 - 0.30 * sa)
            ring.append((rx * ca, yy, z0 + (z1 - z0) * (sa ** 0.80)))
        spine_rings.append(ring)
    spine_obj = loft("DorsalSpineFairing", spine_rings, col, mats["airframe"], cap_start=True, cap_end=True, smooth=True, split_angle_deg=45.0)
    orient_closed_islands_outward(spine_obj)
    set_tag_attribute(spine_obj, 0)

    return canopy_glass, ws_frame, hood_glass, hood_frame, spine_obj


def build_nose_glazing_frame(
    nose_glz: bpy.types.Object,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Object:
    """Build crisp metallic framing ribs & circumferential rings conforming to the glazed navigator nose."""
    nv = [nose_glz.matrix_world @ v.co for v in nose_glz.data.vertices]
    np_ = [list(p.vertices) for p in nose_glz.data.polygons]
    nbvh = BVHTree.FromPolygons(nv, np_)

    bm = bmesh.new()
    # 3 circumferential nose frame rings at Y = 3.70, 4.24, 4.76
    ring_ys = (3.70, 4.24, 4.76)
    ring_pts_all: list[list[Vector]] = []
    n_ang = 18
    for ry in ring_ys:
        zc = 0.36 if ry < 4.5 else 0.40
        orig = Vector((0.0, ry, zc))
        pts = []
        for k in range(n_ang):
            a = math.tau * k / n_ang
            d = Vector((math.cos(a), 0.0, math.sin(a)))
            hit = nbvh.ray_cast(orig, d, 1.5)[0]
            if hit is None:
                hit = nbvh.ray_cast(orig + d * 1.5, -d, 1.5)[0]
            if hit is not None:
                pts.append(hit + d * 0.004)
            else:
                pts.append(orig + d * 0.45)
        ring_pts_all.append(pts)
        for k in range(n_ang):
            _cyl_bm(bm, tuple(pts[k]), tuple(pts[(k + 1) % n_ang]), 0.013, 0.013, segs=5)

    # 6 longitudinal glazing mullions connecting the rings up to the nose ball-mount collar
    nose_collar_center = Vector((0.0, 5.13, 0.40))
    collar_r = 0.145
    collar_pts = [
        nose_collar_center + Vector((collar_r * math.cos(math.tau * k / 12), 0.0, collar_r * math.sin(math.tau * k / 12)))
        for k in range(12)
    ]
    for k in range(12):
        _cyl_bm(bm, tuple(collar_pts[k]), tuple(collar_pts[(k + 1) % 12]), 0.016, 0.016, segs=5)

    for s_idx in range(0, n_ang, 3):
        a = math.tau * s_idx / n_ang
        c_pt = nose_collar_center + Vector((collar_r * math.cos(a), 0.0, collar_r * math.sin(a)))
        chain = [ring_pts_all[0][s_idx], ring_pts_all[1][s_idx], ring_pts_all[2][s_idx], c_pt]
        for i in range(len(chain) - 1):
            _cyl_bm(bm, tuple(chain[i]), tuple(chain[i + 1]), 0.011, 0.011, segs=5)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("NoseGlazingFrame")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("NoseGlazingFrame", me)
    col.objects.link(obj)
    apply_material(obj, mats["cockpit_dark"])
    ensure_box_uvs(obj)
    set_smooth_shading(obj)
    return obj


def build_interior_bulkheads(
    f_front: bpy.types.Object,
    f_center: bpy.types.Object,
    f_rear: bpy.types.Object,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Build dark VVS interior bulkheads, navigator floor & OPB-1R bombsight block inside
    glazed nose & aft fuselage so glazing never shows hollow sky."""
    hv, hp = [], []
    for fo in (f_front, f_center, f_rear):
        base_i = len(hv)
        mw = fo.matrix_world
        hv.extend(mw @ v.co for v in fo.data.vertices)
        hp.extend([vi + base_i for vi in p.vertices] for p in fo.data.polygons)
    hbvh = BVHTree.FromPolygons(hv, hp)

    bm = bmesh.new()
    n_seg = 24
    # Stations strictly OUTSIDE pilot cockpit box (Y in [+0.16, +1.64]):
    # - Navigator nose bulkhead at Y = +3.66
    # - Forward cockpit firewall at Y = +1.70
    # - Aft cockpit bulkhead at Y = +0.12
    # - Dorsal UTK-1 turret floor/bulkheads at Y = -3.10 and Y = -4.35
    for y_ctr, z_ctr, inset_scale, half_thick in (
        (3.66, 0.35, 0.88, 0.025),
        (1.70, 0.30, 0.88, 0.025),
        (0.12, 0.32, 0.88, 0.025),
        (-3.10, 0.30, 0.88, 0.025),
        (-4.35, 0.30, 0.88, 0.025),
    ):
        origin = Vector((0.0, y_ctr, z_ctr))
        ring_pts = []
        for k in range(n_seg):
            a = math.tau * k / n_seg
            d = Vector((math.cos(a), 0.0, math.sin(a)))
            hit = hbvh.ray_cast(origin, d, 2.0)[0]
            if hit is None:
                hit = hbvh.ray_cast(origin + d * 2.0, -d, 2.0)[0]
            r = min((hit - origin).length if hit is not None else 0.55, 0.72) * inset_scale
            ring_pts.append((d.x * r, z_ctr + d.z * r))
        fwd_v = [bm.verts.new((px, y_ctr + half_thick, pz)) for px, pz in ring_pts]
        aft_v = [bm.verts.new((px, y_ctr - half_thick, pz)) for px, pz in ring_pts]
        bm.faces.new(fwd_v)
        bm.faces.new(list(reversed(aft_v)))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            bm.faces.new((fwd_v[k], fwd_v[kn], aft_v[kn], aft_v[k]))

    # Dark navigator cabin floor, side map consoles & OPB-1R bombsight column inside glazed nose (Y = 3.70..4.52)
    # Sized to stay cleanly inside the reshaped sleek nose underside (Spec 0138).
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 4.10, 0.06)) @ Matrix.Diagonal((0.56, 0.84, 0.04, 1.0)),
    )
    for sx in (-0.26, 0.26):
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((sx, 4.06, 0.24)) @ Matrix.Diagonal((0.14, 0.72, 0.18, 1.0)),
        )
    # OPB-1R bombsight optical column
    _cyl_bm(bm, (0.0, 4.42, 0.06), (0.0, 4.42, 0.32), 0.050, 0.040, segs=12)
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 4.42, 0.32)) @ Matrix.Diagonal((0.13, 0.14, 0.09, 1.0)),
    )
    # Dorsal UTK-1 turret floor deck under blister (Y = -3.70, Z = +0.74)
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, -3.70, 0.74)) @ Matrix.Diagonal((0.92, 1.18, 0.05, 1.0)),
    )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("CabinBulkheads")
    bm.to_mesh(me)
    bm.free()
    mat = make_material("il4_cabin_dark", (0.048, 0.058, 0.064), metallic=0.10, roughness=0.88)
    obj = bpy.data.objects.new("CabinBulkheads", me)
    col.objects.link(obj)
    apply_material(obj, mat)
    ensure_box_uvs(obj)
    return obj


def build_m88b_radial_engines(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Object:
    """Build twin Tumansky M-88B 14-cylinder twin-row radial engines inside both nacelles
    so cowl openings show rich radial cylinders, crankcase noses, and pushrods."""
    bm = bmesh.new()
    for sx in (-NAC_X, +NAC_X):
        # Dark baffle backing bulkhead behind cylinders (prevents hollow cowl peek-through)
        _cyl_bm(bm, (sx, 2.08, NAC_Z), (sx, 2.16, NAC_Z), 0.50, 0.50, segs=18)
        # Crankcase nose dome & reduction gear housing
        _cyl_bm(bm, (sx, 2.16, NAC_Z), (sx, 2.54, NAC_Z), 0.21, 0.17, segs=12)
        _cyl_bm(bm, (sx, 2.54, NAC_Z), (sx, 2.74, NAC_Z), 0.17, 0.11, segs=12)
        # Two staggered rows of 7 cylinders each (14 cylinders total per M-88B!)
        for row_idx, (cy, ang_off) in enumerate(((2.42, 0.0), (2.24, math.pi / 7.0))):
            for k in range(7):
                a = math.tau * k / 7.0 + ang_off
                ca, sa = math.cos(a), math.sin(a)
                p0 = (sx + ca * 0.17, cy, NAC_Z + sa * 0.17)
                p1 = (sx + ca * 0.45, cy, NAC_Z + sa * 0.45)
                p2 = (sx + ca * 0.49, cy, NAC_Z + sa * 0.49)
                _cyl_bm(bm, p0, p1, 0.052, 0.056, segs=6)
                _cyl_bm(bm, p1, p2, 0.058, 0.044, segs=6)
                # Twin pushrod tubes on front bank
                if row_idx == 0:
                    for dt in (-0.07, 0.07):
                        pa = (sx + math.cos(a + dt) * 0.18, cy + 0.055, NAC_Z + math.sin(a + dt) * 0.18)
                        pb = (sx + math.cos(a + dt) * 0.44, cy + 0.045, NAC_Z + math.sin(a + dt) * 0.44)
                        _cyl_bm(bm, pa, pb, 0.008, 0.008, segs=4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("RadialEnginesM88B")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("RadialEnginesM88B", me)
    col.objects.link(obj)
    apply_material(obj, mats["dark"])
    ensure_box_uvs(obj)
    set_smooth_shading(obj)
    return obj


def build_vish23_propeller(
    side: str,
    sx: float,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Build 3-blade VISh-23 3.40 m twisted metal propeller + aerodynamic spinner centered at (sx, PROP_Y, NAC_Z)."""
    # 1. Aerodynamic VISh-23 spinner cone (Y = 2.68..3.22, R = 0.235 m)
    spin_stations = (
        (2.68, 0.235),
        (2.78, 0.228),
        (2.92, 0.195),
        (3.06, 0.135),
        (3.16, 0.068),
        (3.22, 0.012),
    )
    n_s = 24
    s_rings = [
        [(sx + r * math.cos(math.tau * k / n_s), yy, NAC_Z + r * math.sin(math.tau * k / n_s)) for k in range(n_s)]
        for yy, r in spin_stations
    ]
    spin_obj = loft(f"PropSpinner{side}", s_rings, col, mats["vvs_spinner"], cap_start=True, cap_end=True, smooth=True, split_angle_deg=45.0)
    orient_closed_islands_outward(spin_obj)
    ensure_box_uvs(spin_obj)

    # 2. Three twisted airfoil-section metal blades (R = 1.700 m -> 3.40 m dia)
    bm = bmesh.new()
    # Radial stations: (r_m, chord_m, thickness_m, pitch_deg)
    blade_prof = (
        (0.16, 0.110, 0.050, 48.0),
        (0.32, 0.165, 0.040, 42.0),
        (0.62, 0.235, 0.030, 34.0),
        (0.98, 0.245, 0.022, 28.0),
        (1.34, 0.215, 0.015, 24.0),
        (1.58, 0.155, 0.010, 21.0),
        (1.70, 0.070, 0.006, 19.0),
    )
    # 10-point closed Clark-Y-like airfoil cross-section in local (u_chord, v_thick)
    n_af = 10
    af_uv = []
    for k in range(n_af):
        ang = math.tau * k / n_af
        # u in [-0.45, +0.55] (LE at +0.45, TE at -0.55)
        u = 0.5 * math.cos(ang)
        v = 0.5 * math.sin(ang) * (0.75 + 0.25 * math.cos(ang))
        af_uv.append((u, v))

    for b_idx in range(3):
        az = math.tau * b_idx / 3.0 + (0.0 if side == "L" else math.pi / 3.0)
        ca, sa = math.cos(az), math.sin(az)
        rad_dir = Vector((ca, 0.0, sa))
        tan_dir = Vector((-sa, 0.0, ca))
        fwd_dir = Vector((0.0, 1.0, 0.0))

        v_rings = []
        for r_m, ch, thk, pitch_deg in blade_prof:
            p_rad = math.radians(pitch_deg)
            cp, sp = math.cos(p_rad), math.sin(p_rad)
            base_c = Vector((sx, PROP_Y, NAC_Z)) + rad_dir * r_m
            ring = []
            for u, v in af_uv:
                # Rotate airfoil section by pitch angle in (tan_dir, fwd_dir) plane
                d_tan = (u * ch) * cp - (v * thk) * sp
                d_fwd = (u * ch) * sp + (v * thk) * cp
                ring.append(bm.verts.new(base_c + tan_dir * d_tan + fwd_dir * d_fwd))
            v_rings.append(ring)
        for i in range(len(v_rings) - 1):
            for j in range(n_af):
                jn = (j + 1) % n_af
                bm.faces.new((v_rings[i][j], v_rings[i][jn], v_rings[i + 1][jn], v_rings[i + 1][j]))
        bm.faces.new(list(reversed(v_rings[0])))
        bm.faces.new(v_rings[-1])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"PropBlades{side}")
    bm.to_mesh(me)
    bm.free()
    blades_obj = bpy.data.objects.new(f"PropBlades{side}", me)
    col.objects.link(blades_obj)
    apply_material(blades_obj, mats["prop_blade"])
    ensure_box_uvs(blades_obj)
    set_smooth_shading(blades_obj)
    return blades_obj, spin_obj


def carve_nacelle_wheel_wells(
    nacelles: bpy.types.Object,
    col: bpy.types.Collection,
    mat_well: bpy.types.Material,
) -> bpy.types.Object:
    """Open underside of both nacelles inside the main wheel bay and build crisp recessed A-14 wheel wells."""
    # Delete underside nacelle faces strictly inside the wheel bay opening so the bay is genuinely recessed
    bm_n = bmesh.new()
    bm_n.from_mesh(nacelles.data)
    to_del = []
    for f in bm_n.faces:
        c = f.calc_center_median()
        if (
            abs(abs(c.x) - NAC_X) < 0.30
            and -0.25 < c.y < 1.25
            and c.z < -0.66
            and f.normal.z < -0.30
        ):
            to_del.append(f)
    if to_del:
        bmesh.ops.delete(bm_n, geom=to_del, context="FACES")
        bmesh.ops.delete(bm_n, geom=[v for v in bm_n.verts if not v.link_faces], context="VERTS")
    bm_n.to_mesh(nacelles.data)
    bm_n.free()
    nacelles.data.update()

    # Recessed dark interior wheel-well boxes with internal structural ribs
    bm = bmesh.new()
    for sx in (-NAC_X, +NAC_X):
        # Open-bottom recessed box (top + 4 walls)
        x0, x1 = sx - 0.31, sx + 0.31
        y0, y1 = -0.25, 1.25
        z0, z1 = -0.84, -0.34
        # Top ceiling
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((sx, 0.50, z1)) @ Matrix.Diagonal((0.64, 1.54, 0.04, 1.0)))
        # Sidewalls
        for wx in (x0, x1):
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((wx, 0.50, 0.5 * (z0 + z1))) @ Matrix.Diagonal((0.03, 1.52, z1 - z0, 1.0)))
        # Front & rear bulkheads
        for wy in (y0, y1):
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((sx, wy, 0.5 * (z0 + z1))) @ Matrix.Diagonal((0.62, 0.03, z1 - z0, 1.0)))
        # Structural cross-ribs across bay ceiling
        for ry in (0.05, 0.45, 0.85):
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((sx, ry, z1 - 0.04)) @ Matrix.Diagonal((0.60, 0.035, 0.06, 1.0)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("NacelleWheelWells")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new("NacelleWheelWells", me)
    col.objects.link(obj)
    apply_material(obj, mat_well)
    ensure_box_uvs(obj)
    return obj


def build_gear_doors(
    side_lbl: str,
    sx: float,
    col: bpy.types.Collection,
    mat_air: bpy.types.Material,
) -> bpy.types.Object:
    """Build twin clamshell nacelle main-gear doors flanking the recessed wheel well."""
    bm = bmesh.new()
    for dside in (-1.0, 1.0):
        bx = sx + dside * 0.33
        m = (
            Matrix.Translation((bx, 0.50, -1.04))
            @ Matrix.Rotation(math.radians(dside * 10.0), 4, "Y")
            @ Matrix.Diagonal((0.026, 1.44, 0.42, 1.0))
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


def build_articulated_landing_gear(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> dict[str, bpy.types.Object]:
    """Author crisp articulated Il-4 twin-oleo main landing gear & tailwheel matching aircraft.json."""
    out: dict[str, bpy.types.Object] = {}
    for side, sx in (("L", -NAC_X), ("R", +NAC_X)):
        # 1. Upper twin-oleo strut frame + folding aft drag truss (GearMainL/R mesh)
        bm_s = bmesh.new()
        leg_dx = 0.235
        for lx in (-leg_dx, +leg_dx):
            # Heavy upper oleo barrel from nacelle spar down to mid-knee
            _cyl_bm(bm_s, (sx + lx, MAIN_TOP_Y, MAIN_TOP_Z), (sx + lx, MAIN_WHEEL_Y + 0.03, -1.34), 0.056, 0.052, segs=12)
            # Aft folding drag strut angling up into rear nacelle wheel bay
            _cyl_bm(bm_s, (sx + lx, MAIN_WHEEL_Y + 0.02, -1.24), (sx + lx, 0.02, -0.56), 0.032, 0.030, segs=10)
            # Diagonal lateral sway brace
            _cyl_bm(bm_s, (sx + lx, MAIN_TOP_Y, MAIN_TOP_Z - 0.06), (sx - lx * 0.4, MAIN_WHEEL_Y + 0.03, -1.16), 0.022, 0.022, segs=8)
        # Upper & mid cross-bridges linking twin oleo legs
        _cyl_bm(bm_s, (sx - leg_dx, MAIN_TOP_Y, MAIN_TOP_Z - 0.04), (sx + leg_dx, MAIN_TOP_Y, MAIN_TOP_Z - 0.04), 0.044, 0.044, segs=10)
        _cyl_bm(bm_s, (sx - leg_dx, MAIN_WHEEL_Y + 0.03, -1.22), (sx + leg_dx, MAIN_WHEEL_Y + 0.03, -1.22), 0.034, 0.034, segs=10)
        # Retraction actuator cylinder
        _cyl_bm(bm_s, (sx, 0.46, -0.48), (sx, MAIN_WHEEL_Y + 0.02, -1.06), 0.030, 0.026, segs=10)
        bmesh.ops.recalc_face_normals(bm_s, faces=bm_s.faces)
        me_s = bpy.data.meshes.new(f"StrutMesh{side}")
        bm_s.to_mesh(me_s)
        bm_s.free()
        o_s = bpy.data.objects.new(f"StrutMesh{side}", me_s)
        col.objects.link(o_s)
        apply_material(o_s, mats["metal_strut"])
        ensure_box_uvs(o_s)
        set_smooth_shading(o_s)
        out[f"strut_{side}"] = o_s

        # 2. Lower chrome oleo pistons, torque scissors & axle cross-bar (GearOleoPistonL/R mesh)
        bm_p = bmesh.new()
        for lx in (-leg_dx, +leg_dx):
            _cyl_bm(bm_p, (sx + lx, MAIN_WHEEL_Y + 0.02, -1.32), (sx + lx, MAIN_WHEEL_Y, MAIN_WHEEL_Z), 0.040, 0.038, segs=12)
            # Torque scissors knee forward of each leg
            _cyl_bm(bm_p, (sx + lx, MAIN_WHEEL_Y + 0.04, -1.36), (sx + lx, MAIN_WHEEL_Y + 0.14, -1.56), 0.015, 0.015, segs=8)
            _cyl_bm(bm_p, (sx + lx, MAIN_WHEEL_Y + 0.14, -1.56), (sx + lx, MAIN_WHEEL_Y + 0.02, -1.72), 0.015, 0.015, segs=8)
        # Main wheel axle spindle & brake calipers
        _cyl_bm(bm_p, (sx - leg_dx - 0.04, MAIN_WHEEL_Y, MAIN_WHEEL_Z), (sx + leg_dx + 0.04, MAIN_WHEEL_Y, MAIN_WHEEL_Z), 0.048, 0.048, segs=12)
        bmesh.ops.recalc_face_normals(bm_p, faces=bm_p.faces)
        me_p = bpy.data.meshes.new(f"PistonMesh{side}")
        bm_p.to_mesh(me_p)
        bm_p.free()
        o_p = bpy.data.objects.new(f"PistonMesh{side}", me_p)
        col.objects.link(o_p)
        apply_material(o_p, mats["metal_hub"])
        ensure_box_uvs(o_p)
        set_smooth_shading(o_p)
        out[f"piston_{side}"] = o_p

        # 3. 1000x350 mm balloon rubber tyre (exact bottom Z = -2.300 m!)
        bm_t = bmesh.new()
        _torus_tyre_bm(bm_t, (sx, MAIN_WHEEL_Y, MAIN_WHEEL_Z), MAIN_TYRE_R, MAIN_TYRE_W, hub_r=0.23, maj_segs=28, min_segs=14)
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
        me_t = bpy.data.meshes.new(f"TyreMesh{side}")
        bm_t.to_mesh(me_t)
        bm_t.free()
        o_t = bpy.data.objects.new(f"TyreMesh{side}", me_t)
        col.objects.link(o_t)
        apply_material(o_t, mats["tyre"])
        ensure_box_uvs(o_t)
        set_smooth_shading(o_t)
        out[f"tyre_{side}"] = o_t

        # 4. Dished alloy wheel hub + brake drum
        bm_h = bmesh.new()
        _cyl_bm(bm_h, (sx - 0.145, MAIN_WHEEL_Y, MAIN_WHEEL_Z), (sx + 0.145, MAIN_WHEEL_Y, MAIN_WHEEL_Z), 0.24, 0.24, segs=20)
        _cyl_bm(bm_h, (sx - 0.165, MAIN_WHEEL_Y, MAIN_WHEEL_Z), (sx + 0.165, MAIN_WHEEL_Y, MAIN_WHEEL_Z), 0.12, 0.12, segs=16)
        bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
        me_h = bpy.data.meshes.new(f"HubMesh{side}")
        bm_h.to_mesh(me_h)
        bm_h.free()
        o_h = bpy.data.objects.new(f"HubMesh{side}", me_h)
        col.objects.link(o_h)
        apply_material(o_h, mats["metal_hub"])
        ensure_box_uvs(o_h)
        set_smooth_shading(o_h)
        out[f"hub_{side}"] = o_h

    # 5. Articulated Tailwheel (480x200 mm, exact bottom Z = -0.680 m!)
    bm_tf = bmesh.new()
    _cyl_bm(bm_tf, (0.0, TAIL_TOP_Y, TAIL_TOP_Z), (0.0, TAIL_WHEEL_Y + 0.08, -0.22), 0.036, 0.030, segs=10)
    for lx in (-0.105, +0.105):
        _cyl_bm(bm_tf, (0.0, TAIL_WHEEL_Y + 0.08, -0.22), (lx, TAIL_WHEEL_Y, TAIL_WHEEL_Z), 0.022, 0.018, segs=8)
    _cyl_bm(bm_tf, (-0.115, TAIL_WHEEL_Y, TAIL_WHEEL_Z), (+0.115, TAIL_WHEEL_Y, TAIL_WHEEL_Z), 0.022, 0.022, segs=8)
    bmesh.ops.recalc_face_normals(bm_tf, faces=bm_tf.faces)
    me_tf = bpy.data.meshes.new("TailGearForkMesh")
    bm_tf.to_mesh(me_tf)
    bm_tf.free()
    o_tf = bpy.data.objects.new("TailGearForkMesh", me_tf)
    col.objects.link(o_tf)
    apply_material(o_tf, mats["metal_strut"])
    ensure_box_uvs(o_tf)
    set_smooth_shading(o_tf)
    out["tw_fork"] = o_tf

    bm_tt = bmesh.new()
    _torus_tyre_bm(bm_tt, (0.0, TAIL_WHEEL_Y, TAIL_WHEEL_Z), TAIL_TYRE_R, TAIL_TYRE_W, hub_r=0.105, maj_segs=22, min_segs=12)
    bmesh.ops.recalc_face_normals(bm_tt, faces=bm_tt.faces)
    me_tt = bpy.data.meshes.new("TailWheelMesh")
    bm_tt.to_mesh(me_tt)
    bm_tt.free()
    o_tt = bpy.data.objects.new("TailWheelMesh", me_tt)
    col.objects.link(o_tt)
    apply_material(o_tt, mats["tyre"])
    ensure_box_uvs(o_tt)
    set_smooth_shading(o_tt)
    out["tw_tyre"] = o_tt

    bm_th = bmesh.new()
    _cyl_bm(bm_th, (-0.072, TAIL_WHEEL_Y, TAIL_WHEEL_Z), (+0.072, TAIL_WHEEL_Y, TAIL_WHEEL_Z), 0.11, 0.11, segs=16)
    bmesh.ops.recalc_face_normals(bm_th, faces=bm_th.faces)
    me_th = bpy.data.meshes.new("TailWheelHubMesh")
    bm_th.to_mesh(me_th)
    bm_th.free()
    o_th = bpy.data.objects.new("TailWheelHubMesh", me_th)
    col.objects.link(o_th)
    apply_material(o_th, mats["metal_hub"])
    ensure_box_uvs(o_th)
    set_smooth_shading(o_th)
    out["tw_hub"] = o_th

    return out


def build_armament_turret_and_hardware(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Build crisp Il-4 external defensive armament, UTK-1 turret blister, dorsal radio mast & nav lights."""
    bm_gun = bmesh.new()

    # 1. Nose glazed ball-mount 7.62 mm ShKAS (ball at (0, +5.14, +0.40), compact realistic barrel to Y=+5.32)
    bmesh.ops.create_uvsphere(
        bm_gun, u_segments=14, v_segments=10, radius=0.075,
        matrix=Matrix.Translation((0.0, 5.14, 0.40)),
    )
    _cyl_bm(bm_gun, (0.0, 5.02, 0.40), (0.0, 5.26, 0.40), 0.018, 0.015, segs=10)
    _cyl_bm(bm_gun, (0.0, 5.26, 0.40), (0.0, 5.33, 0.40), 0.012, 0.015, segs=10)

    # 2. Dorsal UTK-1 turret collar ring + 12.7 mm Berezin UBT barrel (pivot (0, -3.70, +1.28), aft-up +18 deg!)
    tur_c = Vector((0.0, -3.70, 1.15))
    n_r = 24
    for k in range(n_r):
        a0 = math.tau * k / n_r
        a1 = math.tau * (k + 1) / n_r
        p0 = (0.42 * math.cos(a0), tur_c.y + 0.44 * math.sin(a0), tur_c.z)
        p1 = (0.42 * math.cos(a1), tur_c.y + 0.44 * math.sin(a1), tur_c.z)
        _cyl_bm(bm_gun, p0, p1, 0.024, 0.024, segs=6)
    # UTK-1 turret internal frame arches (radius 0.335 m cleanly inside 1.509 m glass dome)
    for a_deg in (-55.0, 55.0):
        ar = math.radians(a_deg)
        pts = [
            (0.40 * math.cos(ar) * math.cos(t), tur_c.y + 0.42 * math.sin(ar) * math.cos(t), tur_c.z + 0.335 * math.sin(t))
            for t in (0.0, 0.35, 0.70, 1.05, 1.40)
        ]
        for i in range(len(pts) - 1):
            _cyl_bm(bm_gun, pts[i], pts[i + 1], 0.012, 0.012, segs=6)
    # 12.7 mm Berezin UBT receiver & barrel stowed cleanly aft (+10 deg, within UTK-1 dome height per Ily-4.jpg & FM 30-30)
    el = math.radians(10.0)
    b_start = Vector((0.0, -3.62, 1.24))
    b_dir = Vector((0.0, -math.cos(el), math.sin(el)))
    _cyl_bm(bm_gun, tuple(b_start), tuple(b_start + b_dir * 0.84), 0.022, 0.015, segs=10)
    _cyl_bm(bm_gun, tuple(b_start + b_dir * 0.82), tuple(b_start + b_dir * 0.88), 0.015, 0.021, segs=10)

    # 3. Ventral LU belly hatch fairing + 7.62 mm ShKAS barrel (pivot (0, -4.45, -0.58), aft-down -18 deg)
    bmesh.ops.create_cube(
        bm_gun, size=1.0,
        matrix=Matrix.Translation((0.0, -4.42, -0.57)) @ Matrix.Diagonal((0.30, 0.50, 0.12, 1.0)),
    )
    v_el = math.radians(-18.0)
    v_start = Vector((0.0, -4.35, -0.58))
    v_dir = Vector((0.0, -math.cos(v_el), math.sin(v_el)))
    _cyl_bm(bm_gun, tuple(v_start), tuple(v_start + v_dir * 0.66), 0.016, 0.012, segs=10)

    bmesh.ops.recalc_face_normals(bm_gun, faces=bm_gun.faces)
    me_gun = bpy.data.meshes.new("ArmamentDetails")
    bm_gun.to_mesh(me_gun)
    bm_gun.free()
    gun_obj = bpy.data.objects.new("ArmamentDetails", me_gun)
    col.objects.link(gun_obj)
    apply_material(gun_obj, mats["gun_metal"])
    ensure_box_uvs(gun_obj)
    set_smooth_shading(gun_obj)

    # 4. Smooth Perspex UTK-1 dorsal turret dome (`DorsalTurretBlister`, Y in [-4.14, -3.26], Z in [1.14, 1.52])
    bm_bl = bmesh.new()
    n_u, n_v = 24, 10
    rings = []
    for iv in range(n_v):
        phi = (math.pi * 0.48) * iv / (n_v - 1)
        cp, sp = math.cos(phi), math.sin(phi)
        ring = []
        for iu in range(n_u):
            th = math.tau * iu / n_u
            ring.append(bm_bl.verts.new((0.41 * cp * math.cos(th), -3.70 + 0.43 * cp * math.sin(th), 1.14 + 0.37 * sp)))
        rings.append(ring)
    for iv in range(n_v - 1):
        for iu in range(n_u):
            iun = (iu + 1) % n_u
            bm_bl.faces.new((rings[iv][iu], rings[iv][iun], rings[iv + 1][iun], rings[iv + 1][iu]))
    bm_bl.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm_bl, faces=bm_bl.faces)
    me_bl = bpy.data.meshes.new("DorsalTurretBlister")
    bm_bl.to_mesh(me_bl)
    bm_bl.free()
    blister_obj = bpy.data.objects.new("DorsalTurretBlister", me_bl)
    col.objects.link(blister_obj)
    apply_material(blister_obj, mats["glass"])
    ensure_box_uvs(blister_obj)
    set_smooth_shading(blister_obj)

    # 5. Dorsal radio antenna mast (cleanly behind canopy on dorsal spine at Y = -0.75!) + aerial wire to fin tip + pitot tube
    bm_hw = bmesh.new()
    # Streamlined tapered mast rising from lowered dorsal spine Y = -0.75, Z = 1.22 -> 2.18 (100% clear of windscreen!)
    _cyl_bm(bm_hw, (0.0, -0.75, 1.22), (0.0, -0.84, 2.18), 0.022, 0.011, segs=8)
    # Fine aerial wire from mast tip back to vertical fin tip (0, -8.35, 3.01)
    _cyl_bm(bm_hw, (0.0, -0.84, 2.16), (0.0, -8.35, 3.01), 0.0045, 0.0045, segs=6)
    # Starboard wingtip pitot probe (follows un-swept outer wing LE at X=+7.80 -> Y=+0.95)
    _cyl_bm(bm_hw, (+7.80, +0.93, +0.08), (+7.80, +1.53, +0.08), 0.010, 0.006, segs=6)
    bmesh.ops.recalc_face_normals(bm_hw, faces=bm_hw.faces)
    me_hw = bpy.data.meshes.new("ExteriorHardware")
    bm_hw.to_mesh(me_hw)
    bm_hw.free()
    hw_obj = bpy.data.objects.new("ExteriorHardware", me_hw)
    col.objects.link(hw_obj)
    apply_material(hw_obj, mats["dark"])
    ensure_box_uvs(hw_obj)
    set_smooth_shading(hw_obj)

    return gun_obj, blister_obj, hw_obj


def build_nav_lights(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    out = []
    for name, pos, mat_k in (
        ("NavLightPort", (-10.68, +0.05, 0.16), "port_lens"),
        ("NavLightStarboard", (+10.68, +0.05, 0.16), "starboard_lens"),
        ("NavLightTail", (0.0, -9.67, 0.36), "tail_lens"),
    ):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(
            bm, u_segments=10, v_segments=8, radius=0.045,
            matrix=Matrix.Translation(pos) @ Matrix.Diagonal((0.8, 1.4, 0.7, 1.0)),
        )
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        col.objects.link(obj)
        apply_material(obj, mats[mat_k])
        ensure_box_uvs(obj)
        set_smooth_shading(obj)
        out.append(obj)
    return out[0], out[1], out[2]


def _sstep(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-9:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _interp_pts(pts: list[tuple[float, float]], q: float) -> float:
    if q <= pts[0][0]:
        return pts[0][1]
    if q >= pts[-1][0]:
        return pts[-1][1]
    for i in range(len(pts) - 1):
        a0, b0 = pts[i]
        a1, b1 = pts[i + 1]
        if a0 <= q <= a1:
            t = (q - a0) / max(a1 - a0, 1e-9)
            return b0 + (b1 - b0) * t
    return pts[-1][1]


def reshape_il4_nose(fuse: bpy.types.Object) -> None:
    """Fix Spec 0138 P1 'nose too deep' and Spec 0140 bloated aft dorsal spine:
    - Lift forward lower chin smoothly ahead of Y = +1.80 m and slim nose width.
    - Lower raw upper dorsal spine smoothly by -0.048 m in Y in [-5.60, -1.50] (Z > 0.70 m)
      to match Ily-4.jpg, FM 30-30 p.459, and GVG/PD while leaving cockpit (Y >= +0.16) untouched.
    """
    for v in fuse.data.vertices:
        y = v.co.y
        if y > 1.80:
            t_y = _sstep(1.80, 3.10, y)
            t_tip = _sstep(5.16, 4.55, y)
            if v.co.z < 0.42:
                w_z = _sstep(0.42, -0.45, v.co.z)
                v.co.z += 0.135 * t_y * (0.28 + 0.72 * t_tip) * w_z
            w_x = _sstep(1.85, 3.25, y)
            v.co.x *= 1.0 - 0.13 * w_x
        elif -6.00 < y < -1.10 and v.co.z > 0.72:
            w_yf = _sstep(-1.10, -1.95, y)
            w_ya = _sstep(-6.00, -5.00, y)
            w_z = _sstep(0.72, 1.05, v.co.z)
            v.co.z -= 0.048 * w_yf * w_ya * w_z
    fuse.data.update()


def _target_wing_le_te(ax: float) -> tuple[float, float]:
    """Target Il-4 wing leading-edge and trailing-edge Blender Y at span |X| = ax (m).

    Straight center section (|X| <= 2.60 m) with authentic root TE fillet, straight gently-swept
    outer panel (|X| = 2.60..9.85 m, LE sweep -0.098 m/m, TE +0.168 m/m -> quarter-chord sweep
    ~1.8 deg and ~66.5 m^2 area matching published 66.7 m^2), and smooth rounded wingtip
    (|X| = 9.85..10.72 m).
    """
    if ax <= 2.60:
        le_pts = [(0.65, 1.510), (2.00, 1.500), (2.60, 1.445)]
        te_pts = [(0.65, -3.320), (0.95, -3.140), (1.35, -2.840), (1.75, -2.630), (2.20, -2.490), (2.60, -2.385)]
        return _interp_pts(le_pts, ax), _interp_pts(te_pts, ax)
    y_le_lin = 1.445 - 0.095 * (ax - 2.60)
    y_te_lin = -2.385 + 0.171 * (ax - 2.60)
    if ax <= 9.85:
        return y_le_lin, y_te_lin
    s = max(0.0, min(1.0, (ax - 9.85) / (10.720 - 9.85)))
    rad = math.sqrt(max(0.0, 1.0 - s * s))
    yc = 0.5 * (y_le_lin + y_te_lin) + 0.215 * (s ** 1.55)
    hc = 0.5 * (y_le_lin - y_te_lin) * rad
    return yc + hc, yc - hc


def reshape_il4_wing(wing_l: bpy.types.Object) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """Fix Spec 0138 P1 'outer wing swept too far back' and straighten outer LE/TE edge ripple.

    Measures the local old LE(ax) and TE(ax) of the raw port wing mesh and maps each vertex's
    chord fraction linearly onto `_target_wing_le_te(ax)`, preserving airfoil thickness, camber,
    and dihedral while removing backward sweep and edge waves. Returns `(old_le_pts, old_te_pts)`
    so leading-edge louvers can follow the exact same LE shift.
    """
    pts = [v.co.copy() for v in wing_l.data.vertices]
    # Sample dense spanwise stations from raw port wing (|X| in [0.70, 10.72])
    xs_grid = [0.70 + i * 0.20 for i in range(47)] + [10.05, 10.20, 10.35, 10.50, 10.62, 10.70]
    old_le_pts: list[tuple[float, float]] = []
    old_te_pts: list[tuple[float, float]] = []
    for xq in xs_grid:
        hw = 0.12 if xq < 10.0 else 0.06
        ys = [p.y for p in pts if abs(abs(p.x) - xq) <= hw]
        if len(ys) >= 4:
            old_le_pts.append((xq, max(ys)))
            old_te_pts.append((xq, min(ys)))
    if not old_le_pts:
        return old_le_pts, old_te_pts

    for v in wing_l.data.vertices:
        ax = abs(v.co.x)
        ole = _interp_pts(old_le_pts, ax)
        ote = _interp_pts(old_te_pts, ax)
        och = max(ole - ote, 0.12)
        u = max(0.0, min(1.0, (v.co.y - ote) / och))
        tle, tte = _target_wing_le_te(ax)
        v.co.y = tte + u * (tle - tte)
    wing_l.data.update()
    return old_le_pts, old_te_pts


def build_il4_fin_and_rudder(
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    hinge_y: float = -8.450,
    gap: float = 0.006,
) -> tuple[bpy.types.Object, bpy.types.Object, Vector, Vector]:
    """Build one continuous, smooth-dome Ilyushin Il-4 vertical fin + full-height sloped-bottom
    rudder + recessed sternpost cove (Protected ADR-0015 procedural geometry).

    Fixes BOTH Spec 0138 / #8 P1 defects:
      - 194.0 mm sheer fin-tip cliff: static fin and rudder share one C1-continuous rounded
        semi-elliptical dome peaking at (Y = -8.42, Z = 3.100 m) across the 6 mm hinge slit.
      - Gap under rudder: rudder bottom follows the sloping FuselageRear tail cone top
        (Z = 0.668 at Y = -8.45 down to Z = 0.408 at Y = -9.56, 12 mm uniform clearance).
    """
    z_top = 3.040
    z_dome = 2.520
    y_apex = -8.430

    # Smooth LE profile from buried fuselage root (z=0.50) to dome shoulder (z=2.52)
    le_pts = [
        (0.50, -5.850),
        (0.85, -6.120),
        (1.10, -6.380),
        (1.38, -6.620),
        (1.70, -6.880),
        (2.05, -7.200),
        (2.35, -7.500),
        (2.52, -7.680),
    ]
    # Smooth broad-chord TE profile from tail-cone base (z=0.38) to dome shoulder (z=2.52)
    # Spec 0140: widened aft (+12..16 cm) to match Ily-4.jpg, FM 30-30 p.459, and GVG/PD silhouette.
    te_pts = [
        (0.38, -9.660),
        (0.75, -9.595),
        (1.15, -9.515),
        (1.60, -9.415),
        (2.05, -9.300),
        (2.35, -9.200),
        (2.52, -9.125),
    ]
    y_le_sh = _interp_pts(le_pts, z_dome)  # -7.610
    y_te_sh = _interp_pts(te_pts, z_dome)  # -8.960
    r_z = z_top - z_dome                   # 0.520

    def fin_le_y(z: float) -> float:
        if z <= z_dome:
            return _interp_pts(le_pts, z)
        u = max(0.0, min(1.0, (z - z_dome) / r_z))
        # Smooth super-elliptical dome quadrant from (y_le_sh, z_dome) to (y_apex, z_top)
        return y_apex + (y_le_sh - y_apex) * math.sqrt(max(0.0, 1.0 - u * u))

    def fin_te_y(z: float) -> float:
        if z <= z_dome:
            return _interp_pts(te_pts, z)
        u = max(0.0, min(1.0, (z - z_dome) / r_z))
        return y_apex + (y_te_sh - y_apex) * math.sqrt(max(0.0, 1.0 - u * u))

    def fin_half_w(y: float, z: float) -> float:
        """Symmetric NACA-0010/0011 half-thickness along total fin+rudder chord, closing to 0 at dome top."""
        yle = fin_le_y(z)
        yte = fin_te_y(z)
        ch = max(yle - yte, 0.04)
        xc = max(0.0, min(1.0, (yle - y) / ch))
        # NACA 4-digit symmetric thickness distribution (normalized so max=1.0 at xc=0.30)
        yt = 5.0 * (
            0.2969 * math.sqrt(max(xc, 1e-6))
            - 0.1260 * xc
            - 0.3516 * xc * xc
            + 0.2843 * xc * xc * xc
            - 0.1015 * xc * xc * xc * xc
        )
        # Base max half-thickness tapers from 0.112 m at root to 0.052 m at dome shoulder, then closes over dome
        t_root = 0.112 - 0.060 * max(0.0, min(1.0, (z - 0.65) / (z_dome - 0.65)))
        if z > z_dome:
            u = max(0.0, min(1.0, (z - z_dome) / r_z))
            t_root *= math.sqrt(max(0.0, 1.0 - (u ** 2.2)))
        return max(0.003, t_root * yt)

    def rud_bot_z(y: float) -> float:
        """Bottom edge of rudder hugging FuselageRear tail cone top (+12 mm clearance)."""
        t = max(0.0, min(1.0, (hinge_y - y) / 1.12))
        return 0.668 + (0.408 - 0.668) * t

    # Highest Z where static fin (y >= hinge_y + gap) and rudder (y <= hinge_y) exist
    y_fin_aft = hinge_y + gap  # -8.444
    # Solve exact Z on dome outline at y = y_fin_aft and y = hinge_y
    def dome_z_at_y(yq: float) -> float:
        if yq >= y_apex:
            ratio = (yq - y_apex) / max(y_le_sh - y_apex, 1e-6)
        else:
            ratio = (yq - y_apex) / max(y_te_sh - y_apex, 1e-6)
        ratio = max(0.0, min(1.0, ratio))
        return z_dome + r_z * math.sqrt(max(0.0, 1.0 - ratio * ratio))

    z_fin_aft_top = dome_z_at_y(y_fin_aft)  # ~3.0994
    z_rud_top = dome_z_at_y(hinge_y)        # ~3.0985

    # ------------------------------------------------------------------
    # 1. Static Vertical Fin (`y in [y_fin_aft, fin_le_y(z)]`, z in [0.50 .. z_top])
    #    Note: y_apex = -8.420 > y_fin_aft = -8.444, so the dome apex sits smoothly on the static fin
    #    just 2.4 cm ahead of the hinge slit, with < 1.5 mm height difference across the 6 mm slit!
    # ------------------------------------------------------------------
    fin_zs = (
        [0.50, 0.72, 0.95, 1.20, 1.48, 1.78, 2.08, 2.35, 2.52]
        + [z_dome + r_z * math.sin(0.5 * math.pi * k / 8.0) for k in range(1, 8)]
        + [z_top - 0.002]
    )
    n_c = 8
    fin_rings: list[list[tuple[float, float, float]]] = []
    for z in fin_zs:
        yle = fin_le_y(z)
        yaft = max(y_fin_aft, fin_te_y(z))
        if yle <= yaft + 0.004:
            continue
        ring: list[tuple[float, float, float]] = []
        # Leading edge (0) -> starboard flank aft -> aft edge -> port flank fwd
        ring.append((0.0, yle, z))
        for k in range(1, n_c + 1):
            # Cosine spacing near LE for crisp rounded nose
            s = 0.5 * (1.0 - math.cos(math.pi * k / n_c))
            yq = yle + (yaft - yle) * s
            hw = fin_half_w(yq, z)
            ring.append((+hw, yq, z))
        for k in range(n_c, 0, -1):
            s = 0.5 * (1.0 - math.cos(math.pi * k / n_c))
            yq = yle + (yaft - yle) * s
            hw = fin_half_w(yq, z)
            ring.append((-hw, yq, z))
        fin_rings.append(ring)

    # Close the top dome cleanly onto the thin spine at z_top
    top_cap_ring: list[tuple[float, float, float]] = []
    for p in fin_rings[-1]:
        ym = 0.5 * (fin_le_y(z_top - 0.002) + max(y_fin_aft, fin_te_y(z_top - 0.002)))
        top_cap_ring.append((p[0] * 0.15, ym + (p[1] - ym) * 0.35, z_top))
    fin_rings.append(top_cap_ring)

    fin_obj = loft("VerticalFinSkin", fin_rings, col, mat, cap_start=True, cap_end=True, smooth=True, split_angle_deg=45.0)
    orient_closed_islands_outward(fin_obj)

    # ------------------------------------------------------------------
    # 2. Recessed vertical sternpost cove on static fin (`y = y_fin_aft` tucked forward by r_cove)
    #    Strictly stops 14 mm below z_fin_aft_top so cove never pokes above the dome outline!
    # ------------------------------------------------------------------
    cove_zs = [0.64, 0.90, 1.25, 1.65, 2.05, 2.40, 2.68, 2.88, 3.02, z_fin_aft_top - 0.014]
    t_skin = 0.005
    cove_rings = []
    for z in cove_zs:
        hw_aft = fin_half_w(y_fin_aft, z)
        r_cove = max(0.012, min(hw_aft * 1.15, 0.075))
        ys_ = min(fin_le_y(z) - 0.02, y_fin_aft + r_cove)
        hw_in = fin_half_w(ys_, z)
        cove_rings.append([
            (+hw_aft, y_fin_aft, z),
            (max(0.002, hw_aft - t_skin), y_fin_aft, z),
            (max(0.002, hw_in - t_skin), ys_, z),
            (-max(0.002, hw_in - t_skin), ys_, z),
            (-max(0.002, hw_aft - t_skin), y_fin_aft, z),
            (-hw_aft, y_fin_aft, z),
        ])
    c_verts, c_faces = [], []
    k_len = len(cove_rings[0])
    for ring in cove_rings:
        c_verts.extend(ring)
    for i in range(len(cove_rings) - 1):
        for j in range(k_len - 1):
            a, b = i * k_len + j, i * k_len + j + 1
            c_, d = (i + 1) * k_len + j + 1, (i + 1) * k_len + j
            c_faces.append((a, b, c_, d))
    cme = bpy.data.meshes.new("FinCove")
    cme.from_pydata(c_verts, [], c_faces)
    cme.update()
    cove_obj = bpy.data.objects.new("FinCove", cme)
    col.objects.link(cove_obj)
    cove_obj.data.materials.append(mat)
    for p in cme.polygons:
        p.use_smooth = False

    fin_static = join_objects([fin_obj, cove_obj], "VerticalFin", col)

    # ------------------------------------------------------------------
    # 3. Full-height sloped-bottom Rudder (`y <= hinge_y`, z from rud_bot_z(y) up to z_rud_top)
    #    Uses exact same fin_half_w(y, z) and fin_te_y(z) so fin + rudder form ONE silhouette!
    # ------------------------------------------------------------------
    # Height levels: first 4 slices transition smoothly from sloped tail-cone bottom into horizontal
    # at z = 1.15, then horizontal through middle and dense cosine steps over the rounded dome!
    s_lower = [0.0, 0.33, 0.67, 1.0]  # blend from rud_bot_z(y) up to z = 1.15
    z_mid_levels = [1.45, 1.78, 2.10, 2.35, 2.52]
    z_dome_levels = [z_dome + (z_rud_top - z_dome) * math.sin(0.5 * math.pi * k / 8.0) for k in range(1, 8)] + [z_rud_top - 0.002]

    n_arc = 7
    n_ch = 6
    rud_rings: list[list[tuple[float, float, float]]] = []

    def _make_rudder_ring(z_target: float, lower_blend: float | None = None) -> list[tuple[float, float, float]]:
        # At lower_blend in [0..1], z varies with y from rud_bot_z(y) up to 1.15; find TE where y_te(z) intersects!
        if lower_blend is not None:
            z_hinge = rud_bot_z(hinge_y) + (1.15 - rud_bot_z(hinge_y)) * lower_blend
            # Iteratively find TE (y_te, z_te) satisfying z_te = rud_bot_z(y_te) + (1.15 - rud_bot_z(y_te))*lower_blend
            yte = fin_te_y(z_hinge)
            for _ in range(5):
                zte = rud_bot_z(yte) + (1.15 - rud_bot_z(yte)) * lower_blend
                yte = fin_te_y(zte)
            zte = rud_bot_z(yte) + (1.15 - rud_bot_z(yte)) * lower_blend
        else:
            z_hinge = z_target
            zte = z_target
            yte = fin_te_y(z_target)

        r_nose = max(0.006, fin_half_w(hinge_y, z_hinge))
        # Clamp nose radius near dome apex so D-nose never protrudes past dome top or static fin aft wall!
        if z_hinge > z_dome:
            # Keep nose cleanly behind y_fin_aft - 0.002 at the very top dome where hinge nears apex
            r_nose = min(r_nose, max(0.004, fin_half_w(hinge_y, z_hinge)))
        ring: list[tuple[float, float, float]] = []
        # Circular D-nose arc centered at (0, hinge_y) on +Y side (from -X to +X)
        for k in range(n_arc):
            a = -0.5 * math.pi + math.pi * k / (n_arc - 1)
            # Keep nose Y protrusion tucked slightly when near top so check_fin_tip stays <= 1.5 mm
            nose_fwd = r_nose * math.cos(a) * (0.45 if z_hinge > z_rud_top - 0.08 else 0.85)
            ring.append((r_nose * math.sin(a), hinge_y + nose_fwd, z_hinge))
        # Starboard flank aft to TE
        for k in range(1, n_ch + 1):
            t = k / n_ch
            yq = hinge_y + (yte - hinge_y) * t
            zq = z_hinge + (zte - z_hinge) * t
            hw = fin_half_w(yq, zq)
            if k == n_ch:
                hw = max(0.003, min(hw, 0.006))
            ring.append((+hw, yq, zq))
        # Port flank forward from TE back to nose
        for k in range(n_ch, 0, -1):
            t = k / n_ch
            yq = hinge_y + (yte - hinge_y) * t
            zq = z_hinge + (zte - z_hinge) * t
            hw = fin_half_w(yq, zq)
            if k == n_ch:
                hw = max(0.003, min(hw, 0.006))
            ring.append((-hw, yq, zq))
        return ring

    for lb in s_lower:
        rud_rings.append(_make_rudder_ring(1.15, lower_blend=lb))
    for z in z_mid_levels + z_dome_levels:
        if hinge_y - fin_te_y(z) < 0.012:
            continue
        rud_rings.append(_make_rudder_ring(z, lower_blend=None))

    # Crisp thin rounded top dome cap closing cleanly at z_rud_top
    ref_top = rud_rings[-1]
    ys_t = [p[1] for p in ref_top]
    ym_t = 0.5 * (min(ys_t) + max(ys_t))
    rud_rings.append([(p[0] * 0.20, ym_t + (p[1] - ym_t) * 0.45, z_rud_top) for p in ref_top])

    rudder_obj = loft("Rudder", rud_rings, col, mat, cap_start=True, cap_end=True, smooth=True, split_angle_deg=38.0)
    orient_closed_islands_outward(rudder_obj)

    pivot = Vector((0.0, hinge_y, 1.850))
    axis = Vector((0.0, 0.0, 1.0))
    for v in rudder_obj.data.vertices:
        v.co -= pivot
    rudder_obj.location = pivot
    rudder_obj.data.update()

    print(
        f"[il4-fin-rudder] hinge_y={hinge_y:.3f} z_top={z_top:.3f} z_rud_top={z_rud_top:.4f} "
        f"z_bot=[{rud_bot_z(hinge_y):.3f}..{rud_bot_z(-9.56):.3f}] "
        f"axis_G={godot_axis(axis)} pivot_B={tuple(round(v, 4) for v in pivot)}"
    )
    return fin_static, rudder_obj, axis, pivot


def bake_buffers_and_ao_offset(
    objs: list[bpy.types.Object],
    cache_dir: str,
    tex_dir: str,
    prefix: str,
    size: int = 4096,
    ao_size: int = 1024,
    ao_samples: int = 24,
    pos_offset: float = 20.0,
) -> None:
    """Bake UV-space pos/nrm/tag .npy arrays (with configurable +pos_offset so 21.44 m
    span never clamps negative X in Cycles Emission!) + Cycles AO raw PNG."""
    os.makedirs(cache_dir, exist_ok=True)
    os.makedirs(tex_dir, exist_ok=True)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 16
    scene.render.bake.margin_type = "EXTEND"

    tmp_col = bpy.data.collections.new("TmpBake")
    scene.collection.children.link(tmp_col)
    copies = []
    for o in objs:
        if o.type != "MESH" or len(o.data.polygons) == 0:
            continue
        c = o.copy()
        c.data = o.data.copy()
        tmp_col.objects.link(c)
        c.parent = None
        c.matrix_world = o.matrix_world.copy()
        copies.append(c)
    proxy = join_objects(copies, "SkinBakeProxy", tmp_col)
    proxy.data.transform(proxy.matrix_world)
    proxy.matrix_world = Matrix.Identity(4)
    proxy.data.update()

    # 1. Cycles AO bake
    scene.cycles.samples = ao_samples
    ao_img = bpy.data.images.new("BakeAO", width=ao_size, height=ao_size, alpha=False, float_buffer=False)
    mat = bpy.data.materials.new("TmpBakeMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    img_node = nt.nodes.new("ShaderNodeTexImage")
    img_node.image = ao_img
    proxy.data.materials.clear()
    proxy.data.materials.append(mat)
    bpy.ops.object.select_all(action="DESELECT")
    proxy.select_set(True)
    bpy.context.view_layer.objects.active = proxy
    nt.nodes.active = img_node
    scene.render.bake.use_clear = True
    bpy.ops.object.bake(type="AO")
    ao_path = os.path.join(cache_dir, "ao_raw.png")
    ao_img.filepath_raw = ao_path
    ao_img.file_format = "PNG"
    ao_img.save()
    shutil_ao = os.path.join(tex_dir, f"{prefix}_camo_ao.png")
    ao_img.filepath_raw = shutil_ao
    ao_img.save()
    bpy.data.images.remove(ao_img)

    # 2. Emit bakes: pos (+pos_offset), nrm, tag (32-bit float)
    scene.cycles.samples = 1

    def emit_bake(setup_fn, out_npy: str, channels: int = 3) -> None:
        img = bpy.data.images.new("TmpEmit", width=size, height=size, alpha=True, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        nt.nodes.clear()
        o_node = nt.nodes.new("ShaderNodeOutputMaterial")
        e_node = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(e_node.outputs["Emission"], o_node.inputs["Surface"])
        setup_fn(nt.nodes, nt.links, e_node)
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img
        nt.nodes.active = tn
        bpy.ops.object.bake(type="EMIT")
        px = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        arr = px.reshape((size, size, 4))[::-1, :, :channels].copy()
        np.save(out_npy, arr)
        bpy.data.images.remove(img)

    def setup_pos(nodes, links, e):
        g = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (pos_offset, pos_offset, pos_offset)
        links.new(g.outputs["Position"], add.inputs[0])
        links.new(add.outputs["Vector"], e.inputs["Color"])

    def setup_nrm(nodes, links, e):
        g = nodes.new("ShaderNodeNewGeometry")
        mul = nodes.new("ShaderNodeVectorMath")
        mul.operation = "SCALE"
        mul.inputs["Scale"].default_value = 0.5
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (0.5, 0.5, 0.5)
        links.new(g.outputs["Normal"], mul.inputs[0])
        links.new(mul.outputs["Vector"], add.inputs[0])
        links.new(add.outputs["Vector"], e.inputs["Color"])

    def setup_tag(nodes, links, e):
        a = nodes.new("ShaderNodeAttribute")
        a.attribute_name = "part_tag"
        div = nodes.new("ShaderNodeMath")
        div.operation = "DIVIDE"
        div.inputs[1].default_value = 10.0
        links.new(a.outputs["Fac"], div.inputs[0])
        links.new(div.outputs["Value"], e.inputs["Color"])

    emit_bake(setup_pos, os.path.join(cache_dir, "pos.npy"), 3)
    emit_bake(setup_nrm, os.path.join(cache_dir, "nrm.npy"), 3)
    emit_bake(setup_tag, os.path.join(cache_dir, "tag.npy"), 1)
    print(f"[il4] baked {cache_dir} pos(+{pos_offset})/nrm/tag ({size}x{size}) + AO ({ao_size}x{ao_size})")

    bpy.data.objects.remove(proxy, do_unlink=True)
    bpy.data.materials.remove(mat, do_unlink=True)
    bpy.data.collections.remove(tmp_col)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=DEFAULT_SRC_GLB)
    parser.add_argument("--fast", action="store_true", help="Skip 4K bake & skin synthesis for quick geometry test")
    cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(cli_args)
    fast_mode = args.fast or os.environ.get("AIRCRAFT_FAST", "0") == "1"

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.source)

    # Reset Sketchfab_model root transform before baking right-handed Iron Skies datum
    root_empty = bpy.data.objects.get("Sketchfab_model")
    if root_empty is not None:
        root_empty.location = (0.0, 0.0, 0.0)
        root_empty.rotation_mode = "QUATERNION"
        root_empty.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        root_empty.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()

    rot = Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Rotation(-math.pi / 2.0, 4, "X")
    base_xform = Matrix.Scale(SCALE_FACTOR, 4) @ Matrix.Translation(RAW_SHIFT) @ rot

    raw_meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    kept_by_name: dict[str, bpy.types.Object] = {}
    stripped = 0

    for o in raw_meshes:
        if any(o.name.startswith(p) for p in STRIP_PREFIXES):
            bpy.data.objects.remove(o, do_unlink=True)
            stripped += 1
            continue
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(base_xform @ mw)
        o.data.update()
        # Strip ALL bundled third-party materials, UVs, and vertex colors immediately
        o.data.materials.clear()
        while o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers[-1])
        for ca in list(o.data.color_attributes):
            o.data.color_attributes.remove(ca)
        set_smooth_shading(o)
        kept_by_name[o.name] = o

    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat)

    print(f"[il4] imported clean geometry: kept={len(kept_by_name)} stripped={stripped}")

    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_env = bpy.data.collections.new("TmpEnv")
    bpy.context.scene.collection.children.link(col_ext)
    bpy.context.scene.collection.children.link(col_cock)
    bpy.context.scene.collection.children.link(col_env)

    mats = create_common_materials(TEX_DIR, "il4", load_airframe=False)
    mats["vvs_spinner"] = make_material("vvs_spinner", (0.14, 0.17, 0.11), metallic=0.22, roughness=0.40)  # AMT-4 dark green spinner
    mats["wheel_well"] = make_material("wheel_well", (0.26, 0.31, 0.34), metallic=0.18, roughness=0.72)  # VVS A-14 grey primer

    def _find(prefix: str) -> bpy.types.Object:
        for k, v in kept_by_name.items():
            if k.startswith(prefix):
                return v
        raise KeyError(f"Missing raw mesh starting with {prefix}")

    # 1. Fuselage (`Loft11`): center X=+0.011 to dead-on X=0.000, weld, subdivide, reshape nose (Spec 0138)
    fuse_raw = _find("Loft11")
    fuse_raw.data.transform(Matrix.Translation((+0.011, 0.0, 0.0)))
    weld_and_orient(fuse_raw, dist=0.006)
    orient_closed_islands_outward(fuse_raw)
    subdivide_smooth(fuse_raw, levels=1, sharp_deg=44.0)
    reshape_il4_nose(fuse_raw)
    fuse_env = duplicate_mesh(fuse_raw, "FuseEnv", col_env)
    decimate(fuse_raw, 0.72)

    # Split glazed navigator nose ahead of Y=+3.68, then FuselageFront / FuselageCenter / FuselageRear
    nose_glz, fuse_aft_nose = bisect_split(
        fuse_raw, "NoseGlazing", "FuseAftNose", (0.0, 3.68, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    f_front, fuse_mid_aft = bisect_split(
        fuse_aft_nose, "FuselageFront", "FuseMidAft", (0.0, 1.72, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    f_center, f_rear = bisect_split(
        fuse_mid_aft, "FuselageCenter", "FuselageRear", (0.0, -1.55, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    decimate(f_rear, 0.72)
    for tmp in (fuse_raw, fuse_aft_nose, fuse_mid_aft):
        bpy.data.objects.remove(tmp, do_unlink=True)
    cut_cockpit_aperture(f_center)

    # 2. Wings & Nacelles: separate `krilo_left` into pure wing vs nacelle shells & mirror cleanly for 0.000 m L/R symmetry!
    krilo_r_raw = _find("krilo_left01")
    bpy.data.objects.remove(krilo_r_raw, do_unlink=True)
    krilo_l_parts = separate_loose(_find("krilo_left"), "KriloL", col_ext)
    wing_l_parts, nac_l_parts = [], []
    for p in krilo_l_parts:
        mn, mx = obj_bbox(p)
        if (mx.x - mn.x) > 5.0:
            wing_l_parts.append(p)
        else:
            nac_l_parts.append(p)

    # Also add port cowl ring (`Line01`) to nacelles, delete `Line03` (we mirror cleanly!)
    line_l = _find("Line01")
    bpy.data.objects.remove(_find("Line03"), do_unlink=True)
    nac_l_parts.append(line_l)

    wing_l = join_objects(wing_l_parts, "WingL", col_ext)
    weld_and_orient(wing_l, dist=0.006)
    orient_closed_islands_outward(wing_l)
    subdivide_smooth(wing_l, levels=1, sharp_deg=38.0)
    old_wing_le_pts, _ = reshape_il4_wing(wing_l)
    weld_and_orient(wing_l, dist=0.004)
    wing_env_l = duplicate_mesh(wing_l, "WEL", col_env)
    wing_env_r = mirror_x_copy(wing_env_l, "WER", col_env)
    wing_env = join_objects([wing_env_l, wing_env_r], "WingEnv", col_env)
    decimate(wing_l, 0.42)
    wing_r = mirror_x_copy(wing_l, "WingR", col_ext)

    nac_l = join_objects(nac_l_parts, "NacelleL", col_ext)
    # Spec 0138 P1: shift port nacelle 0.15 m inward (2.750 -> 2.600 m) before mirroring to starboard
    nac_l.data.transform(Matrix.Translation((+NAC_INWARD_DX, 0.0, 0.0)))
    weld_and_orient(nac_l, dist=0.006)
    orient_closed_islands_outward(nac_l)
    subdivide_smooth(nac_l, levels=1, sharp_deg=44.0)
    decimate(nac_l, 0.28)
    nac_r = mirror_x_copy(nac_l, "NacelleR", col_ext)
    nacelles = join_objects([nac_l, nac_r], "Nacelles", col_ext)

    # 3. Horizontal Tailplane (`gor_left` shifted 0.16 m aft to match independent 3-view, mirrored to starboard)
    bpy.data.objects.remove(_find("gor_left01"), do_unlink=True)
    stab_l = _find("gor_left")
    stab_l.name = "StabL"
    for c in list(stab_l.users_collection):
        c.objects.unlink(stab_l)
    col_ext.objects.link(stab_l)
    stab_l.data.transform(Matrix.Translation((0.0, -0.16, 0.0)))
    weld_and_orient(stab_l, dist=0.005)
    orient_closed_islands_outward(stab_l)
    subdivide_smooth(stab_l, levels=1, sharp_deg=38.0)
    tail_env_l = duplicate_mesh(stab_l, "TEL", col_env)
    tail_env_r = mirror_x_copy(tail_env_l, "TER", col_env)
    tail_env = join_objects([tail_env_l, tail_env_r], "TailEnv", col_env)
    decimate(stab_l, 0.48)
    stab_r = mirror_x_copy(stab_l, "StabR", col_ext)

    # 4. Plane-bisected zero-pivot Ailerons, Flaps, and Elevators
    # 4a. Ailerons (|X| = 6.49..10.18 m, straight hinge at 72% chord)
    ail_hy_root, ail_hy_tip = chord_fraction_hinge([wing_env], -1.0, 6.49, 10.18, 0.72, y_probe=-0.2)
    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1.0, 6.49, 10.18, ail_hy_root, ail_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.010, end_gap=0.010, n_span=14, n_chord=8, te_fit_degree=None,
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1.0, 6.49, 10.18, ail_hy_root, ail_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.010, end_gap=0.010, n_span=14, n_chord=8, te_fit_degree=None,
    )

    # 4b. Flaps (|X| = 3.35..6.46 m, outboard of moved M-88B nacelles, straight hinge at 75% chord)
    flp_hy_root, flp_hy_tip = chord_fraction_hinge([wing_env], -1.0, 3.35, 6.46, 0.75, y_probe=-0.4)
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1.0, 3.35, 6.46, flp_hy_root, flp_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.010, end_gap=0.010, n_span=10, n_chord=8, te_fit_degree=None,
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1.0, 3.35, 6.46, flp_hy_root, flp_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.010, end_gap=0.010, n_span=10, n_chord=8, te_fit_degree=None,
    )

    # 4c. Elevators (|X| = 0.42..3.12 m, straight hinge at 56% chord)
    el_hy_root, el_hy_tip = chord_fraction_hinge([tail_env], -1.0, 0.42, 3.12, 0.56, y_probe=-8.0)
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.42, 3.12, el_hy_root, el_hy_tip,
        [stab_l], [tail_env], col_ext, mats["airframe"],
        gap=0.010, end_gap=0.014, n_span=12, n_chord=8, te_fit_degree=None,
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.42, 3.12, el_hy_root, el_hy_tip,
        [stab_r], [tail_env], col_ext, mats["airframe"],
        gap=0.010, end_gap=0.014, n_span=12, n_chord=8, te_fit_degree=None,
    )

    ail_l, ail_r = surf_ail_l.obj, surf_ail_r.obj
    flp_l, flp_r = surf_flp_l.obj, surf_flp_r.obj
    elev_l, elev_r = surf_el_l.obj, surf_el_r.obj

    def tuck_cove(cove: bpy.types.Object, host: bpy.types.Object, inset: float = 0.012) -> None:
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

    # 5. Unified continuous rounded single vertical fin & full-height sloped-bottom zero-pivot `Rudder`
    #    Replaces raw `kil` + `Loft02` (removes 194.0 mm fin-tip cliff and 27 cm gap under rudder).
    bpy.data.objects.remove(_find("kil"), do_unlink=True)
    bpy.data.objects.remove(_find("Loft02"), do_unlink=True)
    fin_static, rudder_obj, rud_axis, rud_piv = build_il4_fin_and_rudder(
        col_ext, mats["airframe"], hinge_y=-8.450, gap=0.006,
    )

    # Clean up temporary envelopes
    for o in list(col_env.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_env)

    # 6. Keep raw side exhaust collector pipes (`Loft01`, shifted inward to NAC_X, mirrored to starboard)
    #    + front radial cowl shutters (`Box03`, shifted inward to NAC_X, mirrored) + LE slat grilles (`Box04..21`)
    bpy.data.objects.remove(_find("Loft03"), do_unlink=True)
    exh_l = _find("Loft01")
    for c in list(exh_l.users_collection):
        c.objects.unlink(exh_l)
    col_ext.objects.link(exh_l)
    exh_l.data.transform(Matrix.Translation((+NAC_INWARD_DX, 0.0, 0.0)))
    weld_and_orient(exh_l, dist=0.003)
    decimate(exh_l, 0.34)
    exh_r = mirror_x_copy(exh_l, "ExhaustR", col_ext)
    exhaust_mesh = join_objects([exh_l, exh_r], "ExhaustCollectors", col_ext)
    apply_material(exhaust_mesh, mats["hot_steel"])
    ensure_box_uvs(exhaust_mesh)

    # Radial front cooling shutter rings (`Box03` mirrored) recessed slightly to reveal M-88B radial cylinders behind
    bpy.data.objects.remove(_find("Box02"), do_unlink=True)
    shut_l = _find("Box03")
    for c in list(shut_l.users_collection):
        c.objects.unlink(shut_l)
    col_ext.objects.link(shut_l)
    # Shift inward to NAC_X and back 0.05 m so M-88B cylinders peek cleanly through
    shut_l.data.transform(Matrix.Translation((+NAC_INWARD_DX, -0.05, 0.0)))
    shut_r = mirror_x_copy(shut_l, "CowlShuttersR", col_ext)
    shutters = join_objects([shut_l, shut_r], "CowlShutters", col_ext)
    apply_material(shutters, mats["dark"])
    ensure_box_uvs(shutters)

    # Wing leading-edge intake louvers (`Box04..21`, skip Box02/Box03 which were consumed above)
    louver_objs = [
        bpy.data.objects[k]
        for k in kept_by_name
        if k.startswith("Box") and not k.startswith(("Box02", "Box03")) and k in bpy.data.objects
    ]
    louver_mesh = join_objects(louver_objs, "WingLeadingEdgeLouvers", col_ext) if louver_objs else None
    if louver_mesh is not None:
        mn_lv, mx_lv = obj_bbox(louver_mesh)
        if mn_lv.x > 0.0 or mx_lv.x < 0.0:
            louver_mir = mirror_x_copy(louver_mesh, "WingLeadingEdgeLouversMir", col_ext)
            louver_mesh = join_objects([louver_mesh, louver_mir], "WingLeadingEdgeLouvers", col_ext)
        # Follow the un-swept outer wing leading edge cleanly
        if old_wing_le_pts:
            for v in louver_mesh.data.vertices:
                ax = abs(v.co.x)
                ole = _interp_pts(old_wing_le_pts, ax)
                tle, _ = _target_wing_le_te(ax)
                v.co.y += (tle - ole)
            louver_mesh.data.update()
        apply_material(louver_mesh, mats["dark"])
        ensure_box_uvs(louver_mesh)

    # 7. Stepped pilot canopy, dorsal spine fairing, nose glazing frame & interior bulkheads
    canopy_glass, ws_frame, hood_glass, hood_frame, spine_obj = build_stepped_canopy_and_spine(col_ext, mats)
    nose_frame = build_nose_glazing_frame(nose_glz, col_ext, mats)
    # Merge dorsal spine cleanly into FuselageRear/Center paint group
    set_tag_attribute(f_center, 0)
    set_tag_attribute(spine_obj, 0)
    f_rear_all = join_objects([f_rear, spine_obj], "FuselageRear", col_ext)
    set_tag_attribute(f_rear_all, 0)

    bulkheads = build_interior_bulkheads(f_front, f_center, f_rear_all, col_ext)

    # 8. Carve recessed nacelle wheel wells + clamshell gear doors + articulated main & tail landing gear
    wheel_wells = carve_nacelle_wheel_wells(nacelles, col_ext, mats["wheel_well"])
    gear_doors_l = build_gear_doors("L", -NAC_X, col_ext, mats["airframe"])
    gear_doors_r = build_gear_doors("R", +NAC_X, col_ext, mats["airframe"])
    set_tag_attribute(gear_doors_l, 5)
    set_tag_attribute(gear_doors_r, 5)
    gear_meshes = build_articulated_landing_gear(col_ext, mats)

    # 9. Twin Tumansky M-88B 14-cyl radial engines & twin 3-blade VISh-23 3.40 m propellers
    radial_engines = build_m88b_radial_engines(col_ext, mats)
    prop_l_mesh, spin_l_mesh = build_vish23_propeller("L", -NAC_X, col_ext, mats)
    prop_r_mesh, spin_r_mesh = build_vish23_propeller("R", +NAC_X, col_ext, mats)

    # 10. Defensive armament, UTK-1 turret blister, dorsal radio mast & nav lights
    gun_obj, dorsal_blister, hw_obj = build_armament_turret_and_hardware(col_ext, mats)
    nav_port, nav_stbd, nav_tail = build_nav_lights(col_ext, mats)

    # 11. Tag part_tag BEFORE joining static painted surfaces
    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab, 2)
    set_tag_attribute(nacelles, 5)
    set_tag_attribute(fin_static, 7)
    ext_static = join_objects([wing_main, stab, nacelles, fin_static], "ExteriorStatic", col_ext)

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear_all, 0),
        (ail_l, 1), (ail_r, 1), (flp_l, 1), (flp_r, 1),
        (elev_l, 2), (elev_r, 2), (rudder_obj, 7),
    ):
        set_tag_attribute(o, t)

    # 12. Triangulate any >4-gons, pack unified UV atlas, bake 4K world buffers (+20 m offset) + Cycles AO, synthesize 4K skin!
    triangulate_ngons([o for o in bpy.data.objects if o.type == "MESH"])
    painted = [
        f_front, f_center, f_rear_all, ext_static,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder_obj,
        gear_doors_l, gear_doors_r,
    ]
    if not fast_mode:
        pack_shared_uv_atlas(painted, margin=0.0025)
        bake_buffers_and_ao_offset(painted, CACHE_DIR, TEX_DIR, "il4", size=4096, ao_size=1024, ao_samples=24, pos_offset=20.0)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats_final = create_common_materials(TEX_DIR, "il4", load_airframe=True)
        mats["airframe"] = mats_final["airframe"]
    else:
        for o in painted:
            ensure_box_uvs(o)

    for o in painted:
        apply_material(o, mats["airframe"])
    for o in (canopy_glass, hood_glass, nose_glz, dorsal_blister):
        apply_material(o, mats["glass"])
        ensure_box_uvs(o)
    for o in (ws_frame, hood_frame, nose_frame):
        apply_material(o, mats["cockpit_dark"])
        ensure_box_uvs(o)

    # 13. Twin propeller hierarchies aligned cleanly to symmetric M-88B axes (±2.750, +2.820, -0.300)
    prop_report = {}
    for side, pmesh, smesh, sx in (("L", prop_l_mesh, spin_l_mesh, -NAC_X), ("R", prop_r_mesh, spin_r_mesh, +NAC_X)):
        piv = Vector((sx, PROP_Y, NAC_Z))
        emp = empty_node(f"Propeller{side}", piv, col_ext)
        pmesh.name = f"PropellerBlades{side}"
        smesh.name = f"PropellerSpinner{side}"
        repivot_and_parent(pmesh, piv, emp)
        repivot_and_parent(smesh, piv, emp)
        prop_report[side] = [round(v, 4) for v in piv]

    # 14. Canopy hood hierarchy (`Canopy` + `WindscreenFrame` + `CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`)
    hood_piv = Vector((0.0, 0.75, 1.32))
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    repivot_and_parent(hood_frame, hood_piv, ch)
    repivot_and_parent(hood_glass, hood_piv, ch)

    # 15. Articulated Landing Gear hierarchies matching `aircraft.json` contacts!
    wheel_report = {}
    for side, doors, sx in (("L", gear_doors_l, -NAC_X), ("R", gear_doors_r, +NAC_X)):
        top_piv = Vector((sx, MAIN_TOP_Y, MAIN_TOP_Z))
        wh_piv = Vector((sx, MAIN_WHEEL_Y, MAIN_WHEEL_Z))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        repivot_and_parent(doors, top_piv, asm)
        repivot_and_parent(gear_meshes[f"strut_{side}"], top_piv, mg)
        repivot_and_parent(gear_meshes[f"piston_{side}"], wh_piv, pi)
        tyre = gear_meshes[f"tyre_{side}"]
        mn, mx = obj_bbox(tyre)
        wheel_report[f"main_{side}"] = {
            "center_B": [round(v, 4) for v in wh_piv],
            "ry": round(0.5 * (mx.y - mn.y), 4),
            "rz": round(0.5 * (mx.z - mn.z), 4),
            "bot_z": round(mn.z, 4),
        }
        repivot_and_parent(tyre, wh_piv, th)
        repivot_and_parent(gear_meshes[f"hub_{side}"], wh_piv, th)

    tw_top = Vector((0.0, TAIL_TOP_Y, TAIL_TOP_Z))
    tw_piv = Vector((0.0, TAIL_WHEEL_Y, TAIL_WHEEL_Z))
    twa = empty_node("GearAssemblyTail", tw_top, col_ext)
    twm = empty_node("GearTail", tw_top, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", tw_piv, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tww)
    repivot_and_parent(gear_meshes["tw_fork"], tw_top, twm)
    tw_tyre = gear_meshes["tw_tyre"]
    mn, mx = obj_bbox(tw_tyre)
    wheel_report["tail"] = {
        "center_B": [round(v, 4) for v in tw_piv],
        "ry": round(0.5 * (mx.y - mn.y), 4),
        "rz": round(0.5 * (mx.z - mn.z), 4),
        "bot_z": round(mn.z, 4),
    }
    repivot_and_parent(tw_tyre, tw_piv, twh)
    repivot_and_parent(gear_meshes["tw_hub"], tw_piv, twh)

    # 16. Contract cockpit stubs (placed strictly inside cockpit well, parented under CockpitInterior!)
    ci = empty_node("CockpitInterior", (0.0, 0.92, 1.38), col_cock)
    empty_node("CockpitStatic", (0.0, 0.92, 1.38), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 0.60, 0.30), col_ext)
    fb = add_fallback_floor(col_cock, mats, center=(0.0, 0.88, 0.34), size=(0.72, 1.36, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, 1.38, 1.04))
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
    hang_parts("il4")

    # Apply rotation/scale on non-empty root meshes so Gallery AABB stays exact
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
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)

    kinematics_summary = {
        "AileronL": {"godot_axis": godot_axis(surf_ail_l.axis), "pivot_B": [round(v, 4) for v in surf_ail_l.pivot]},
        "AileronR": {"godot_axis": godot_axis(surf_ail_r.axis), "pivot_B": [round(v, 4) for v in surf_ail_r.pivot]},
        "FlapL": {"godot_axis": godot_axis(surf_flp_l.axis), "pivot_B": [round(v, 4) for v in surf_flp_l.pivot]},
        "FlapR": {"godot_axis": godot_axis(surf_flp_r.axis), "pivot_B": [round(v, 4) for v in surf_flp_r.pivot]},
        "ElevatorL": {"godot_axis": godot_axis(surf_el_l.axis), "pivot_B": [round(v, 4) for v in surf_el_l.pivot]},
        "ElevatorR": {"godot_axis": godot_axis(surf_el_r.axis), "pivot_B": [round(v, 4) for v in surf_el_r.pivot]},
        "Rudder": {"godot_axis": godot_axis(rud_axis), "pivot_B": [round(v, 4) for v in rud_piv]},
        "props": prop_report,
        "wheels": wheel_report,
    }
    print("[il4] KINEMATICS=" + json.dumps(kinematics_summary))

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
        f"[il4] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    main()
