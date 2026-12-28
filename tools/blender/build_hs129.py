"""Build the Henschel Hs 129 B-2 ("Panzerknacker") exterior from the CC0 mgg8 base mesh.

Adapts the forensically vetted CC0 1.0 `mgg8` ("airmuseums") base mesh
(`~/.cache/iron-skies/sketchfab-eastern-front-20261225/henschel_hs_129_b-1__fe-4600.glb`,
Sketchfab `e1dcef28c654466ca4a66de4ac7ed092`, SHA-256 `16db111295786ed9`) into the
Iron Skies Blender datum (+Y nose, +X starboard, +Z up, origin at CoG,
14.184 m span x 9.750 m length):

MANDATORY CONTENT RULE:
  Strips EVERY floating 3D tail-fin banned emblem polygon, all 3D fin codes/digits,
  all 3D wing/fuselage crosses and codes, the ground boarding ladder, crude source
  cockpit interior junk, and all 14 bundled source materials/textures/UVs BEFORE
  skinning. Original skin uses generic Balkenkreuz ONLY — ZERO banned tail emblems!

Key features authored:
  - Rotates 180 deg about Z (+Y nose), levels -10.45 deg about X to exact zero-incidence
    thrust/flight datum, translates CoG to (0, 0, 0).
  - Preserves iconic Hs 129 B-2 triangular-section armoured nose, twin Gnome-Rhone
    14M-4/5 14-cylinder radial nacelles + static 2x14 cylinders + nacelle-side engine
    instrument pods, 2x 20 mm MG 151/20 & 2x 7.92 mm MG 17 fuselage nose gun barrels,
    and ventral conformal belly pod upgraded with an iconic long 30 mm MK 103 anti-tank
    cannon barrel + slotted cylindrical muzzle brake.
  - Cuts open the cramped cockpit aperture in `FuselageCenter` and authors single-surface
    outward-normal exterior glazing (`Canopy` 33.3 deg flat 75 mm armoured windscreen +
    quarter-lights, sliding `CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`) matching
    `build_hs129_cockpit.py` to 0.0 mm.
  - Rebuilds straight-hinged zero-pivot `AileronL/R`, `FlapL/R`, `ElevatorL/R` via
    `hinged_surface.rebuild_trailing_surface` and vertical-hinged `Rudder` with circular
    nose & sealed fin cove (`Pivot = Vec3F.Zero`).
  - Carves recessed RLM 02 nacelle wheel wells, twin clamshell `GearDoorsL/R`, stowed
    `GearStowedL/R` bay doors for flight, articulated `GearMainL/R`/`GearOleoL/R`/
    `GearWheelL/R`, and fixed `GearTail`/`GearWheelTail`.
  - Packs unified `UVMap`, bakes 4K world buffers + Cycles AO, synthesizes 100% original
    Protected ADR-0015 4K Eastern Front 4.(Pz)/Sch.G 1 (`S9+HK`) PBR skin, exports
    `hs129_lod0.glb` (~50-58k tris) + `hs129.blend`.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_hs129.py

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
from skin_closure import close_skin  # noqa: E402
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
    make_material,
    pack_shared_uv_atlas,
    repivot_and_parent,
    set_smooth_shading,
    set_tag_attribute,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_SRC_GLB = os.path.expanduser(
    "~/.cache/iron-skies/sketchfab-eastern-front-20261225/henschel_hs_129_b-1__fe-4600.glb"
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/hs129/model/hs129_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/hs129/hs129.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/hs129/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/hs129/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_hs129_skin.py")

# Leveling & CoG datum alignment (exact -10.45 deg pitch from ground stance, CoG at origin)
LEVEL_PITCH_DEG = -10.45
COG_SHIFT = Vector((0.0, -2.60, -1.30))

# Exact shared Hs 129 canopy envelope (synced 1:1 with build_hs129_cockpit.py!)
# Flat 75 mm armored windscreen pane: bottom Y=1.690 Z=0.555 -> top Y=1.460 Z=0.905 (rake = 33.31 deg)
WS_BOT_Y = 1.690
WS_BOT_Z = 0.555
WS_TOP_Y = 1.460
WS_TOP_Z = 0.905
WS_HALF_W = 0.145
CANOPY_SILL_Z = 0.545
CANOPY_SILL_X = 0.286
CANOPY_ROOF_Z = 0.905
CANOPY_ROOF_X = 0.165
CANOPY_MID_Y = 0.980
CANOPY_REAR_Y = 0.492

# Nacelle axis
NAC_X = 1.855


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


def _cyl_bm(
    bm: bmesh.types.BMesh,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    r0: float,
    r1: float,
    segs: int = 12,
    cap0: bool = True,
    cap1: bool = True,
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
    if cap0:
        bm.faces.new(list(reversed(ra)))
    if cap1:
        bm.faces.new(rb)


def _bar_bm(
    bm: bmesh.types.BMesh,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    hw: float,
    ht: float,
) -> None:
    """Create a rectangular bar along segment p0 -> p1."""
    a, b = Vector(p0), Vector(p1)
    d = b - a
    if d.length < 1e-6:
        return
    n = d.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((0.0, 1.0, 0.0))
    u = n.cross(up).normalized()
    v = u.cross(n).normalized()
    offs = [(-hw, -ht), (hw, -ht), (hw, ht), (-hw, ht)]
    va = [bm.verts.new(a + u * ox + v * oz) for ox, oz in offs]
    vb = [bm.verts.new(b + u * ox + v * oz) for ox, oz in offs]
    for k in range(4):
        kn = (k + 1) % 4
        bm.faces.new((va[k], va[kn], vb[kn], vb[k]))
    bm.faces.new(list(reversed(va)))
    bm.faces.new(vb)


def cut_cockpit_aperture(fuse_center: bpy.types.Object) -> None:
    """Cut open the cramped Hs 129 cockpit well under the canopy (`Y in [0.495, 1.685],
    |X| < 0.282, Z > 0.44`) so the hero cockpit seals inside the triangular armoured tub
    with zero exterior roof skin crossing through the pilot or panel.
    """
    bm = bmesh.new()
    bm.from_mesh(fuse_center.data)
    mw = fuse_center.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)

    for pco, pno in (
        ((0.0, 1.685, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, 0.495, 0.0), (0.0, 1.0, 0.0)),
        ((-0.282, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((+0.282, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((0.0, 0.0, 0.545), (0.0, 0.0, 1.0)),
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
        # Cut open the greenhouse dome & upper cockpit deck above Z = 0.545 inside canopy footprint
        if 0.495 < c.y < 1.685 and abs(c.x) < 0.282 and c.z > 0.540:
            drop.append(f)
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")

    # Seal the armoured cockpit coaming side skirts from the source sill (~Z=0.40) right up to
    # CANOPY_SILL_Z (0.555) along both flanks + forward windscreen deck + aft spine bulkhead so
    # zero exterior air gap exists between FuselageCenter and Canopy / CanopyHoodGlass.
    sill_stations = [
        # (y, x_lo at z=0.39, x_hi at z=0.558)
        (0.460, 0.326, 0.304),
        (0.960, 0.326, 0.304),
        (1.460, 0.324, 0.302),
        (1.580, 0.285, 0.228),
        (1.690, 0.235, 0.148),
        (1.710, 0.220, 0.145),
    ]
    z_lo, z_hi = 0.385, 0.558
    for sx in (-1.0, 1.0):
        lo_vs = [bm.verts.new(Vector((sx * xlo, y, z_lo))) for y, xlo, _ in sill_stations]
        hi_vs = [bm.verts.new(Vector((sx * xhi, y, z_hi))) for y, _, xhi in sill_stations]
        for i in range(len(sill_stations) - 1):
            quad = (lo_vs[i], lo_vs[i + 1], hi_vs[i + 1], hi_vs[i]) if sx > 0 else (lo_vs[i + 1], lo_vs[i], hi_vs[i], hi_vs[i + 1])
            bm.faces.new(quad)
    # Forward nose deck strip closing the windscreen base (Y = 1.688..1.710, Z = 0.558)
    # plus sloped front armoured nose apron sealing down to FuselageFront (Z = 0.514 at Y = 1.750)
    # and internal closing diaphragm at Y = 1.710 (Z = 0.385..0.558) so zero mail-slot remains!
    d0 = bm.verts.new(Vector((-0.148, 1.688, 0.558)))
    d1 = bm.verts.new(Vector((+0.148, 1.688, 0.558)))
    d2 = bm.verts.new(Vector((+0.145, 1.710, 0.558)))
    d3 = bm.verts.new(Vector((-0.145, 1.710, 0.558)))
    bm.faces.new((d0, d1, d2, d3))
    f_bl = bm.verts.new(Vector((-0.220, 1.710, z_lo)))
    f_br = bm.verts.new(Vector((+0.220, 1.710, z_lo)))
    bm.faces.new((f_bl, f_br, d2, d3))
    a_l = bm.verts.new(Vector((-0.175, 1.755, 0.512)))
    a_r = bm.verts.new(Vector((+0.175, 1.755, 0.512)))
    bm.faces.new((d3, d2, a_r, a_l))
    bm.faces.new((f_bl, d3, a_l))
    bm.faces.new((d2, f_br, a_r))
    # Aft armoured spine fairing behind canopy rear bow (Y = 0.460..0.492, Z = 0.385..0.905)
    for y_cap, flip in ((0.460, False), (0.492, True)):
        p_fl = bm.verts.new(Vector((-0.326, y_cap, z_lo)))
        p_fr = bm.verts.new(Vector((+0.326, y_cap, z_lo)))
        p_bl = bm.verts.new(Vector((-0.304, y_cap, 0.555)))
        p_br = bm.verts.new(Vector((+0.304, y_cap, 0.555)))
        p_tr = bm.verts.new(Vector((+0.196, y_cap, 0.905)))
        p_tl = bm.verts.new(Vector((-0.196, y_cap, 0.905)))
        bm.faces.new((p_fl, p_fr, p_br, p_bl) if flip else (p_bl, p_br, p_fr, p_fl))
        bm.faces.new((p_bl, p_br, p_tr, p_tl) if flip else (p_tl, p_tr, p_br, p_bl))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    bm.transform(mwi)
    bm.to_mesh(fuse_center.data)
    bm.free()
    fuse_center.data.update()
    print(f"[hs129] cut cockpit aperture: removed {len(drop)} upper deck faces + sealed armoured coaming sill")


def build_exterior_canopy(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Build crisp single-surface outward-normal Hs 129 B-2 exterior glazing & steel frames:
      - `Canopy`: 33.3 deg flat 75 mm armoured front windscreen + port/stbd triangular quarter-lights
      - `WindscreenFrame`: heavy bolted steel surround around front windscreen + quarter-light mullions
      - `CanopyHoodGlass`: aft sliding canopy side panes + roof skylight pane (Y = 0.492..1.460)
      - `CanopyHoodFrame`: front/mid/rear angular bows, sill rails, upper longerons & roof frame
    """
    # 1. Fixed Windscreen Glass (`Canopy`) — single-surface outward normals!
    bm_ws = bmesh.new()

    def add_outward_quad(bm: bmesh.types.BMesh, pts: list[tuple[float, float, float]], want_dir: Vector) -> None:
        vs = [bm.verts.new(p) for p in pts]
        f = bm.faces.new(vs)
        f.normal_update()
        if f.normal.dot(want_dir) < 0.0:
            f.normal_flip()

    # Center flat armoured pane (33.31 deg rake from vertical)
    p_bl = (-WS_HALF_W, WS_BOT_Y, WS_BOT_Z)
    p_br = (+WS_HALF_W, WS_BOT_Y, WS_BOT_Z)
    p_tr = (+WS_HALF_W, WS_TOP_Y, WS_TOP_Z)
    p_tl = (-WS_HALF_W, WS_TOP_Y, WS_TOP_Z)
    add_outward_quad(bm_ws, [p_bl, p_br, p_tr, p_tl], Vector((0.0, 0.85, 0.52)))

    # Port & starboard quarter-light glazing (bridging front armoured pane to bow at Y = WS_TOP_Y)
    for sx in (-1.0, 1.0):
        q0 = (sx * WS_HALF_W, WS_BOT_Y, WS_BOT_Z)
        q1 = (sx * CANOPY_SILL_X, WS_TOP_Y, CANOPY_SILL_Z)
        q2 = (sx * CANOPY_ROOF_X, WS_TOP_Y, CANOPY_ROOF_Z)
        q3 = (sx * WS_HALF_W, WS_TOP_Y, WS_TOP_Z)
        add_outward_quad(bm_ws, [q0, q1, q2, q3], Vector((sx * 0.80, 0.50, 0.30)))

    me_ws = bpy.data.meshes.new("Canopy")
    bm_ws.to_mesh(me_ws)
    bm_ws.free()
    canopy_glass = bpy.data.objects.new("Canopy", me_ws)
    col.objects.link(canopy_glass)

    # 2. Sliding Canopy Hood Glass (`CanopyHoodGlass`) — single-surface outward normals!
    bm_hg = bmesh.new()
    # Left & right side glass (Y = CANOPY_REAR_Y .. WS_TOP_Y)
    for sx in (-1.0, 1.0):
        s0 = (sx * CANOPY_SILL_X, WS_TOP_Y, CANOPY_SILL_Z)
        s1 = (sx * CANOPY_SILL_X, CANOPY_REAR_Y, CANOPY_SILL_Z)
        s2 = (sx * CANOPY_ROOF_X, CANOPY_REAR_Y, CANOPY_ROOF_Z)
        s3 = (sx * CANOPY_ROOF_X, WS_TOP_Y, CANOPY_ROOF_Z)
        add_outward_quad(bm_hg, [s0, s1, s2, s3], Vector((sx * 0.94, 0.0, 0.33)))
    # Top flat canopy roof glazing (connecting (-ROOF_X..+ROOF_X) from REAR_Y..TOP_Y at ROOF_Z)
    r0 = (-CANOPY_ROOF_X, WS_TOP_Y, CANOPY_ROOF_Z)
    r1 = (+CANOPY_ROOF_X, WS_TOP_Y, CANOPY_ROOF_Z)
    r2 = (+CANOPY_ROOF_X, CANOPY_REAR_Y, CANOPY_ROOF_Z)
    r3 = (-CANOPY_ROOF_X, CANOPY_REAR_Y, CANOPY_ROOF_Z)
    add_outward_quad(bm_hg, [r0, r1, r2, r3], Vector((0.0, 0.0, 1.0)))

    me_hg = bpy.data.meshes.new("CanopyHoodGlass")
    bm_hg.to_mesh(me_hg)
    bm_hg.free()
    hood_glass = bpy.data.objects.new("CanopyHoodGlass", me_hg)
    col.objects.link(hood_glass)

    # 3. Windscreen Steel Frame (`WindscreenFrame`)
    bm_wf = bmesh.new()
    # Heavy 75 mm armoured glass steel frame surround
    _bar_bm(bm_wf, p_bl, p_br, 0.015, 0.016)
    _bar_bm(bm_wf, p_tl, p_tr, 0.016, 0.016)
    _bar_bm(bm_wf, p_bl, p_tl, 0.015, 0.018)
    _bar_bm(bm_wf, p_br, p_tr, 0.015, 0.018)
    # Quarter-light sills, upper corner gussets & fixed bow arch at Y = WS_TOP_Y
    for sx in (-1.0, 1.0):
        _bar_bm(bm_wf, (sx * WS_HALF_W, WS_BOT_Y, WS_BOT_Z), (sx * CANOPY_SILL_X, WS_TOP_Y, CANOPY_SILL_Z), 0.014, 0.014)
        _bar_bm(bm_wf, (sx * CANOPY_SILL_X, WS_TOP_Y, CANOPY_SILL_Z), (sx * CANOPY_ROOF_X, WS_TOP_Y, CANOPY_ROOF_Z), 0.013, 0.015)
        _bar_bm(bm_wf, (sx * CANOPY_ROOF_X, WS_TOP_Y, CANOPY_ROOF_Z), (sx * WS_HALF_W, WS_TOP_Y, WS_TOP_Z), 0.013, 0.015)
    bmesh.ops.recalc_face_normals(bm_wf, faces=bm_wf.faces)
    me_wf = bpy.data.meshes.new("WindscreenFrame")
    bm_wf.to_mesh(me_wf)
    bm_wf.free()
    ws_frame = bpy.data.objects.new("WindscreenFrame", me_wf)
    col.objects.link(ws_frame)

    # 4. Sliding Canopy Hood Frame (`CanopyHoodFrame`)
    bm_hf = bmesh.new()
    for y_bow in (WS_TOP_Y - 0.012, CANOPY_MID_Y, CANOPY_REAR_Y):
        b_sl = (-CANOPY_SILL_X, y_bow, CANOPY_SILL_Z)
        b_sr = (+CANOPY_SILL_X, y_bow, CANOPY_SILL_Z)
        b_tl = (-CANOPY_ROOF_X, y_bow, CANOPY_ROOF_Z)
        b_tr = (+CANOPY_ROOF_X, y_bow, CANOPY_ROOF_Z)
        _bar_bm(bm_hf, b_sl, b_tl, 0.013, 0.013)
        _bar_bm(bm_hf, b_tl, b_tr, 0.013, 0.013)
        _bar_bm(bm_hf, b_tr, b_sr, 0.013, 0.013)
    for sx in (-1.0, 1.0):
        # Lower sill sliding tracks & upper roof longerons
        _bar_bm(bm_hf, (sx * CANOPY_SILL_X, WS_TOP_Y - 0.010, CANOPY_SILL_Z), (sx * CANOPY_SILL_X, CANOPY_REAR_Y, CANOPY_SILL_Z), 0.014, 0.014)
        _bar_bm(bm_hf, (sx * CANOPY_ROOF_X, WS_TOP_Y - 0.010, CANOPY_ROOF_Z), (sx * CANOPY_ROOF_X, CANOPY_REAR_Y, CANOPY_ROOF_Z), 0.013, 0.013)
    # Rear solid metal roof cap strip behind skylight
    bmesh.ops.create_cube(
        bm_hf, size=1.0,
        matrix=Matrix.Translation((0.0, 0.56, CANOPY_ROOF_Z + 0.004)) @ Matrix.Diagonal((CANOPY_ROOF_X * 1.95, 0.14, 0.014, 1.0)),
    )
    bmesh.ops.recalc_face_normals(bm_hf, faces=bm_hf.faces)
    me_hf = bpy.data.meshes.new("CanopyHoodFrame")
    bm_hf.to_mesh(me_hf)
    bm_hf.free()
    hood_frame = bpy.data.objects.new("CanopyHoodFrame", me_hf)
    col.objects.link(hood_frame)

    return canopy_glass, hood_glass, ws_frame, hood_frame


def rebuild_single_rudder(
    fin_static: bpy.types.Object,
    fin_env: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    hinge_y: float = -6.370,
    z_bot: float = 0.310,
    z_top: float = 2.080,
    gap: float = 0.008,
    n_span: int = 20,
    n_chord: int = 8,
) -> tuple[bpy.types.Object, bpy.types.Object, Vector, Vector]:
    """Rebuild the tall vertical Hs 129 Rudder around straight vertical hinge at Y = -6.370."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = fin_env.evaluated_get(dg)
    me = ev.to_mesh()
    mw = fin_env.matrix_world
    verts_env = [mw @ v.co for v in me.vertices]
    polys_env = [list(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    bvh = BVHTree.FromPolygons(verts_env, polys_env)

    def x_width(y: float, z: float) -> tuple[float, float] | None:
        hl = bvh.ray_cast(Vector((-0.8, y, z)), Vector((1.0, 0.0, 0.0)), 1.6)[0]
        hr = bvh.ray_cast(Vector((+0.8, y, z)), Vector((-1.0, 0.0, 0.0)), 1.6)[0]
        if hl is None or hr is None or hr.x <= hl.x:
            return None
        return float(hl.x), float(hr.x)

    def trailing_y(z: float, y_start: float) -> float:
        y = y_start
        last = y_start
        while y > y_start - 1.1:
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

    z0 = z_bot + 0.025
    z1 = z_top - 0.025
    stations = [z0 + (z1 - z0) * i / (n_span - 1) for i in range(n_span)]
    arc = [math.radians(a) for a in (90, 60, 30, 0, -30, -60, -90)]

    rings = []
    radii = []
    valid_zs = []
    for z in stations:
        y_te = trailing_y(z, hinge_y - 0.01)
        if y_te > hinge_y - 0.12:
            continue
        xw = x_width(hinge_y - 0.02, z) or x_width(hinge_y + 0.02, z)
        if xw is None:
            continue
        r = max(0.014, min(0.070, 0.5 * (xw[1] - xw[0]) * 0.94))
        radii.append(r)
        valid_zs.append(z)

        stbd_pts, port_pts = [], []
        for u in cosine_u(n_chord)[:-1]:
            y = y_te + u * (hinge_y - y_te)
            w = x_width(y, z)
            if w is None:
                hw = max(0.003, r * (0.18 + 0.82 * u))
                xl, xr = -hw, +hw
            else:
                xl, xr = w
                if xr - xl < 0.005:
                    m = 0.5 * (xl + xr)
                    xl, xr = m - 0.0025, m + 0.0025
            stbd_pts.append((xr, y, z))
            port_pts.append((xl, y, z))
        nose = [(r * math.sin(a), hinge_y + r * math.cos(a), z) for a in arc]
        rings.append(stbd_pts + nose + list(reversed(port_pts)))

    if len(rings) >= 2:
        for end_idx, dz_cap, insert_front in ((0, -0.020, True), (-1, +0.020, False)):
            ref = rings[end_idx]
            ys_r = [p[1] for p in ref]
            ym = 0.5 * (min(ys_r) + max(ys_r))
            z_cap = ref[0][2] + dz_cap
            cap_ring = [(p[0] * 0.35, ym + (p[1] - ym) * 0.72, z_cap) for p in ref]
            if insert_front:
                rings.insert(0, cap_ring)
            else:
                rings.append(cap_ring)

    rudder_obj = loft("Rudder", rings, col, mat, cap_start=True, cap_end=True, split_angle_deg=35.0)
    orient_closed_islands_outward(rudder_obj)

    z_mid = 0.5 * (valid_zs[0] + valid_zs[-1])
    pivot = Vector((0.0, hinge_y, z_mid))
    axis = Vector((0.0, 0.0, 1.0))
    for v in rudder_obj.data.vertices:
        v.co -= pivot
    rudder_obj.location = pivot
    rudder_obj.data.update()

    # Bisect static fin cleanly at y = hinge_y + gap (keep forward +Y)
    bm = bmesh.new()
    bm.from_mesh(fin_static.data)
    mw_f = fin_static.matrix_world
    mwi_f = mw_f.inverted()
    bm.transform(mw_f)
    bmesh.ops.bisect_plane(
        bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=Vector((0.0, hinge_y + gap, z_mid)), plane_no=Vector((0.0, 1.0, 0.0)),
        clear_inner=True, clear_outer=False,
    )
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.transform(mwi_f)
    bm.to_mesh(fin_static.data)
    bm.free()
    fin_static.data.update()

    # Sealed vertical fin sternpost cove
    max_r = max(radii) if radii else 0.055
    t_skin = 0.005
    cove_rings = []
    for z in valid_zs:
        if z < 0.45:
            continue
        yc_ = hinge_y + gap
        ys_ = hinge_y + max_r + gap
        wc = x_width(yc_, z) or (-0.035, 0.035)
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
    cme = bpy.data.meshes.new("FinCove")
    cme.from_pydata(c_verts, [], c_faces)
    cme.update()
    cove_obj = bpy.data.objects.new("FinCove", cme)
    col.objects.link(cove_obj)
    cove_obj.data.materials.append(mat)
    for p in cme.polygons:
        p.use_smooth = False

    print(
        f"[hs129-rudder] hinge_y={hinge_y:.3f} z=[{valid_zs[0]:.3f}..{valid_zs[-1]:.3f}] "
        f"axis_G={godot_axis(axis)} pivot_B={tuple(round(v, 4) for v in pivot)}"
    )
    return rudder_obj, cove_obj, axis, pivot


def build_nacelle_wheel_wells(col: bpy.types.Collection, mat_well: bpy.types.Material) -> bpy.types.Object:
    """Build recessed RLM 02 wheel-well bays under both Gnome-Rhone 14M nacelles."""
    bm = bmesh.new()
    for sx in (-NAC_X, NAC_X):
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((sx, 0.10, -0.52)) @ Matrix.Diagonal((0.46, 1.38, 0.34, 1.0)),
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
    """Build twin open clamshell nacelle gear doors flanking the recessed wheel bay."""
    bm = bmesh.new()
    for dside in (-1.0, 1.0):
        bx = sx + dside * 0.27
        m = (
            Matrix.Translation((bx, 0.12, -0.86))
            @ Matrix.Rotation(math.radians(dside * 7.0), 4, "Y")
            @ Matrix.Diagonal((0.022, 1.28, 0.34, 1.0))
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


def build_gear_stowed(
    side_lbl: str, sx: float, col: bpy.types.Collection, mat_air: bpy.types.Material, mat_tyre: bpy.types.Material
) -> bpy.types.Object:
    """Build closed flush nacelle gear doors + slightly protruding stowed main tyre arc
    (authentic Hs 129 B-2 in-flight profile when gear is retracted aft into nacelles).
    """
    bm = bmesh.new()
    # Flush belly bay cover closing the wheel bay
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((sx, 0.12, -0.685)) @ Matrix.Diagonal((0.52, 1.32, 0.030, 1.0)),
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"GearStowed{side_lbl}")
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(f"GearStowed{side_lbl}", me)
    col.objects.link(obj)
    apply_material(obj, mat_air)
    ensure_box_uvs(obj)
    set_smooth_shading(obj)
    return obj


def build_mk103_and_nose_barrels(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Object:
    """Build the iconic Hs 129 B-2/R2 ventral 30 mm Rheinmetall-Borsig MK 103 cannon barrel
    + slotted cylindrical muzzle brake extending forward from the conformal belly pod, plus
    crisp muzzle sleeves on the 2x 7.92 mm MG 17 & 2x 20 mm MG 151/20 fuselage nose guns.
    """
    bm = bmesh.new()

    # 1. Ventral 30 mm MK 103 cannon assembly (conformal pod nose sits at Y=+0.544, Z=-0.578)
    z_mk = -0.578
    # Conformal pod steel recoil shroud & mounting collar (Y = +0.44 .. +1.08)
    _cyl_bm(bm, (0.0, 0.44, z_mk), (0.0, 0.72, z_mk), 0.068, 0.056, segs=16)
    _cyl_bm(bm, (0.0, 0.72, z_mk), (0.0, 1.08, z_mk), 0.056, 0.040, segs=16)
    # Forward recoil jacket support bracket to belly chin
    _bar_bm(bm, (0.0, 0.88, z_mk + 0.03), (0.0, 0.88, -0.32), 0.018, 0.045)
    # Heavy 30 mm MK 103 barrel tube (Y = +1.08 .. +1.98)
    _cyl_bm(bm, (0.0, 1.08, z_mk), (0.0, 1.98, z_mk), 0.030, 0.025, segs=14)
    # Iconic cylindrical slotted MK 103 muzzle brake (Y = +1.98 .. +2.180, exact muzzle at Y=+2.180)
    _cyl_bm(bm, (0.0, 1.97, z_mk), (0.0, 2.01, z_mk), 0.032, 0.042, segs=16)
    _cyl_bm(bm, (0.0, 2.01, z_mk), (0.0, 2.15, z_mk), 0.042, 0.042, segs=16)
    _cyl_bm(bm, (0.0, 2.15, z_mk), (0.0, 2.180, z_mk), 0.042, 0.034, segs=16)
    # Reinforcing muzzle brake baffle rings
    for yb in (2.04, 2.09, 2.14):
        _cyl_bm(bm, (0.0, yb - 0.008, z_mk), (0.0, yb + 0.008, z_mk), 0.046, 0.046, segs=16)

    # 2. Crisp nose gun muzzle sleeves matching source gun ports:
    #    - 2x 7.92 mm MG 17 upper nose: (±0.128, +2.05..+2.264, +0.265)
    #    - 2x 20 mm MG 151/20 lower nose: (±0.242, +2.10..+2.346, -0.035)
    for sx in (-1.0, 1.0):
        _cyl_bm(bm, (sx * 0.128, 2.05, 0.265), (sx * 0.128, 2.264, 0.265), 0.015, 0.012, segs=10)
        _cyl_bm(bm, (sx * 0.242, 2.10, -0.035), (sx * 0.242, 2.346, -0.035), 0.022, 0.018, segs=12)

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


def build_cockpit_bulkheads(col: bpy.types.Collection) -> bpy.types.Object:
    """Dark matte forward & aft cockpit seal bulkheads strictly outside hero cockpit intrusion box."""
    bm = bmesh.new()
    # Forward firewall bulkhead behind nose gun bay (Y = +1.73, strictly ahead of cockpit Y<=1.69)
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 1.74, 0.12)) @ Matrix.Diagonal((0.54, 0.04, 0.68, 1.0)),
    )
    # Aft armoured spine bulkhead behind pilot headrest (Y = +0.45, strictly aft of cockpit Y>=0.49)
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 0.44, 0.22)) @ Matrix.Diagonal((0.56, 0.04, 0.92, 1.0)),
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("CabinBulkheads")
    bm.to_mesh(me)
    bm.free()
    mat = make_material("hs129_cabin_dark", (0.045, 0.050, 0.054), metallic=0.12, roughness=0.88)
    obj = bpy.data.objects.new("CabinBulkheads", me)
    col.objects.link(obj)
    apply_material(obj, mat)
    ensure_box_uvs(obj)
    return obj


def parent_fallback_cockpit_stubs() -> None:
    ci = bpy.data.objects.get("CockpitInterior")
    if ci is None:
        return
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
    parser.add_argument("--fast", action="store_true", help="Skip 4K bake & skin synthesis for quick geometry test")
    cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(cli_args)
    fast_mode = args.fast or os.environ.get("AIRCRAFT_FAST", "0") == "1"

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.source)

    rot_z = Matrix.Rotation(math.pi, 4, "Z")
    rot_x = Matrix.Rotation(math.radians(LEVEL_PITCH_DEG), 4, "X")
    base_xform = Matrix.Translation(COG_SHIFT) @ rot_x @ rot_z

    meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    by_name = {o.name: o for o in meshes}

    # MANDATORY: Strip ALL 14 third-party materials, textures, and UVs immediately on import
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

    # Discard source Object_15 (old glazing) and Object_23 (old Revi/armour glass) — replaced by exact 33.3 deg canopy
    for drop_nm in ("Object_15", "Object_23"):
        if drop_nm in by_name:
            bpy.data.objects.remove(by_name[drop_nm], do_unlink=True)

    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_env = bpy.data.collections.new("TmpEnv")
    bpy.context.scene.collection.children.link(col_ext)
    bpy.context.scene.collection.children.link(col_cock)
    bpy.context.scene.collection.children.link(col_env)

    mats = create_common_materials(TEX_DIR, "hs129", load_airframe=False)
    mats["wheel_well"] = make_material("wheel_well", (0.24, 0.27, 0.21), metallic=0.18, roughness=0.72)  # RLM 02 Grau
    mats["canopy_rlm70"] = make_material("canopy_rlm70", (0.042, 0.055, 0.040), metallic=0.14, roughness=0.62)  # RLM 70 frame
    mats["radial_metal"] = make_material("radial_metal", (0.16, 0.165, 0.175), metallic=0.78, roughness=0.48)

    # 1. Separate airframe skin objects (Object_4 top, Object_5 side, Object_6 bottom)
    #    and nacelle/pod objects (Object_10 cowl inner, Object_11 top, Object_12 side, Object_13 bottom)
    o4_parts = separate_loose(by_name["Object_4"], "O4")
    o5_parts = separate_loose(by_name["Object_5"], "O5")
    o6_parts = separate_loose(by_name["Object_6"], "O6")
    o10_parts = separate_loose(by_name["Object_10"], "O10")
    o11_parts = separate_loose(by_name["Object_11"], "O11")
    o12_parts = separate_loose(by_name["Object_12"], "O12")
    o13_parts = separate_loose(by_name["Object_13"], "O13")

    fuse_parts: list[bpy.types.Object] = []
    wing_parts: list[bpy.types.Object] = []
    tail_parts: list[bpy.types.Object] = []
    fin_parts: list[bpy.types.Object] = []
    nac_parts: list[bpy.types.Object] = []
    pod_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []
    cowl_inner_parts: list[bpy.types.Object] = list(o10_parts)

    def classify_skin_part(o: bpy.types.Object) -> None:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z

        # Discard old source canopy frame bars (|X| <= 0.33, Y in [0.45..1.80], mn.z > 0.46)
        if abs(c.x) <= 0.33 and 0.45 <= mn.y and mx.y <= 1.80 and mn.z > 0.46 and dy < 1.35:
            bpy.data.objects.remove(o, do_unlink=True)
            return
        # Starboard pitot mast at X ~ 6.15, Z > 0.28
        if 6.05 < c.x < 6.25 and mn.z > 0.28 and dx < 0.08:
            hw_parts.append(o)
            return
        # Dorsal aerial mast at Y ~ -1.70, Z > 0.85
        if abs(c.x) < 0.05 and -1.85 < c.y < -1.55 and mn.z > 0.85:
            hw_parts.append(o)
            return
        # Main fuselage shell (long Y > 7.5 m, |X| < 0.52)
        if abs(c.x) < 0.52 and dy > 7.5:
            fuse_parts.append(o)
            return
        # Vertical fin & rudder (Y < -5.30, |X| < 0.14, mx.z > 1.2)
        if mx.y < -5.25 and abs(c.x) < 0.14 and mx.z > 1.20:
            fin_parts.append(o)
            return
        # Horizontal tailplane + elevators (mx.y < -5.20)
        if mx.y < -5.20:
            tail_parts.append(o)
            return
        # Wing-root fillets & tiny fillet endcaps (|X| in [0.28..0.52], Y in [-2.35..-0.55])
        if 0.25 < abs(c.x) < 0.55 and mn.y > -2.40 and mx.y < -0.50:
            # Drop degenerate 0-width endcaps
            if dx < 0.005 and dy < 0.005:
                bpy.data.objects.remove(o, do_unlink=True)
            else:
                wing_parts.append(o)
            return
        # Wings (all remaining spanwise panels)
        wing_parts.append(o)

    for o in o4_parts + o5_parts + o6_parts:
        classify_skin_part(o)

    for o in o11_parts + o12_parts + o13_parts:
        c = obj_center(o)
        if abs(c.x) < 0.45:
            pod_parts.append(o)
        else:
            nac_parts.append(o)

    print(
        f"[hs129] classified skins: fuse={len(fuse_parts)} wing={len(wing_parts)} "
        f"tail={len(tail_parts)} fin={len(fin_parts)} nac={len(nac_parts)} pod={len(pod_parts)}"
    )

    # Spec 0140 outline corrections (ARP-095 2-pt aligned + USAF FE-4600 broadside photo):
    # Strictly outside FuselageCenter (y in [+0.46, +1.71]) and upper fin dome (z >= 1.25) so the
    # hero cockpit glazing/tub and Stage 2 [[tip]] fin dome stay 100% bit-for-bit untouched.
    def _smoothstep(edge0: float, edge1: float, val: float) -> float:
        t = max(0.0, min(1.0, (val - edge0) / (edge1 - edge0)))
        return t * t * (3.0 - 2.0 * t)

    def _band(val: float, a0: float, a1: float, b0: float, b1: float) -> float:
        return _smoothstep(a0, a1, val) * (1.0 - _smoothstep(b0, b1, val))

    # 1a. Widen horizontal tailplane span outboard of |x|=0.30 from 2.329 m -> 2.435 m (ARP-095: 2.439 m)
    tail_x_scale = (2.435 - 0.30) / (2.329 - 0.30)
    for o in tail_parts:
        mw = o.matrix_world
        mwi = mw.inverted()
        for v in o.data.vertices:
            wp = mw @ v.co
            if abs(wp.x) > 0.30:
                wp.x = math.copysign(0.30 + (abs(wp.x) - 0.30) * tail_x_scale, wp.x)
                v.co = mwi @ wp
        o.data.update()

    # 1b. Fuselage boom & nose ridge refinements (strictly outside cockpit y in [+0.46..+1.71]):
    #   - Forward nose upper ridge (y in [1.72..2.25]): +36 mm peak at y ~ 1.88 (ARP-095 +0.530 m)
    #   - Aft dorsal spine lift (y in [-4.60..+0.40]): +42 mm peak across y = -0.45..-3.90
    #   - Aft rear belly lift (y in [-5.40..-3.20]): +42 mm peak across y = -4.90..-4.15 (FE-4600 depth)
    #   - Aft fuselage width fill (y in [-5.20..-1.50]): +7.5% half-width (ARP-095 planform)
    for o in fuse_parts:
        mw = o.matrix_world
        mwi = mw.inverted()
        for v in o.data.vertices:
            wp = mw @ v.co
            y, z = wp.y, wp.z
            if 1.72 < y < 2.25 and z > 0.15:
                w_n = _band(y, 1.72, 1.84, 1.96, 2.25)
                h_n = max(0.0, min(1.0, (z - 0.15) / 0.32))
                wp.z += 0.038 * w_n * h_n
            if -4.60 < y < 0.40 and z > 0.35:
                w_d = _band(y, -4.60, -3.85, -0.45, 0.40)
                h_d = max(0.0, min(1.0, (z - 0.35) / 0.50))
                wp.z += 0.044 * w_d * h_d
            if -5.40 < y < -3.20 and z < 0.05:
                w_b = _band(y, -5.40, -4.90, -4.15, -3.20)
                h_b = max(0.0, min(1.0, (0.05 - z) / 0.25))
                wp.z += 0.046 * w_b * h_b
            if -5.20 < y < -1.50:
                w_x = _band(y, -5.20, -4.55, -2.35, -1.50)
                wp.x *= 1.0 + 0.080 * w_x
            v.co = mwi @ wp
        o.data.update()

    # 1c. Lower vertical fin LE & rudder TE contour (z in [0.55..1.25], upper dome z >= 1.25 untouched)
    for o in fin_parts:
        mw = o.matrix_world
        mwi = mw.inverted()
        for v in o.data.vertices:
            wp = mw @ v.co
            y, z = wp.y, wp.z
            if 0.60 < z < 1.25 and y > -6.30:
                w_le = _band(z, 0.60, 0.85, 1.02, 1.25)
                f_le = max(0.0, min(1.0, (y - (-6.30)) / 0.72))
                wp.y -= 0.058 * w_le * f_le
            if 0.55 < z < 1.25 and y < -6.40:
                w_te = _band(z, 0.55, 0.82, 1.02, 1.25)
                f_te = max(0.0, min(1.0, (-6.40 - y) / 0.50))
                wp.y -= 0.042 * w_te * f_te
            v.co = mwi @ wp
        o.data.update()

    # Undecimated envelopes for hinge ray-casting & smooth-seam normal transfer
    fuse_env = join_objects([duplicate_mesh(o, f"FE_{i}", col_env) for i, o in enumerate(fuse_parts)], "FuseEnv", col_env)
    wing_env = join_objects([duplicate_mesh(o, f"WE_{i}", col_env) for i, o in enumerate(wing_parts)], "WingEnv", col_env)
    tail_env = join_objects([duplicate_mesh(o, f"TE_{i}", col_env) for i, o in enumerate(tail_parts)], "TailEnv", col_env)
    fin_env = join_objects([duplicate_mesh(o, f"FIE_{i}", col_env) for i, o in enumerate(fin_parts)], "FinEnv", col_env)

    # 2. Fuselage: join, weld, orient, decimate, bisect Front/Center/Rear, cut open cockpit aperture!
    fuse_all = join_objects(fuse_parts, "FuseAll", col_ext)
    weld_and_orient(fuse_all, dist=0.0020)
    orient_closed_islands_outward(fuse_all)
    decimate(fuse_all, 0.28)

    f_front, fuse_mid_aft = bisect_split(
        fuse_all, "FuselageFront", "FuseMidAft", (0.0, 1.71, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    f_center, f_rear = bisect_split(
        fuse_mid_aft, "FuselageCenter", "FuselageRear", (0.0, 0.46, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    bpy.data.objects.remove(fuse_all, do_unlink=True)
    bpy.data.objects.remove(fuse_mid_aft, do_unlink=True)
    cut_cockpit_aperture(f_center)

    # 3. Wings & Tailplane: join, weld, decimate, split L/R BEFORE plane-bisected control surfaces
    wing_all = join_objects(wing_parts, "WingAll", col_ext)
    weld_and_orient(wing_all, dist=0.0025)
    orient_closed_islands_outward(wing_all)
    decimate(wing_all, 0.25)
    wing_r, wing_l = bisect_split(wing_all, "WingR", "WingL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(wing_all, do_unlink=True)

    tail_all = join_objects(tail_parts, "TailAll", col_ext)
    weld_and_orient(tail_all, dist=0.0025)
    orient_closed_islands_outward(tail_all)
    decimate(tail_all, 0.30)
    stab_r, stab_l = bisect_split(tail_all, "StabR", "StabL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(tail_all, do_unlink=True)

    # 3a. Ailerons (|X| = 3.44..6.68 m, straight hinge at 68% chord)
    ail_hy_root_l, ail_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 3.44, 6.68, 0.68, y_probe=0.0)
    ail_hy_root_r, ail_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 3.44, 6.68, 0.68, y_probe=0.0)
    ail_hy_root = 0.5 * (ail_hy_root_l + ail_hy_root_r)
    ail_hy_tip = 0.5 * (ail_hy_tip_l + ail_hy_tip_r)
    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1.0, 3.44, 6.68, ail_hy_root, ail_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=14, n_chord=8, te_fit_degree=None,
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1.0, 3.44, 6.68, ail_hy_root, ail_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=14, n_chord=8, te_fit_degree=None,
    )

    # 3b. Flaps (|X| = 2.42..3.38 m, cleanly outboard of Gnome-Rhone 14M nacelles, straight hinge at 74% chord)
    flp_hy_root_l, flp_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 2.42, 3.38, 0.74, y_probe=0.0)
    flp_hy_root_r, flp_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 2.42, 3.38, 0.74, y_probe=0.0)
    flp_hy_root = 0.5 * (flp_hy_root_l + flp_hy_root_r)
    flp_hy_tip = 0.5 * (flp_hy_tip_l + flp_hy_tip_r)
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1.0, 2.42, 3.38, flp_hy_root, flp_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1.0, 2.42, 3.38, flp_hy_root, flp_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )

    # 3c. Elevators (|X| = 0.30..2.14 m, scaled with widened 2.435 m tailplane, straight hinge at 64% chord)
    el_hy_root_l, el_hy_tip_l = chord_fraction_hinge([tail_env], -1.0, 0.30, 2.14, 0.64, y_probe=-6.35)
    el_hy_root_r, el_hy_tip_r = chord_fraction_hinge([tail_env], +1.0, 0.30, 2.14, 0.64, y_probe=-6.35)
    el_hy_root = 0.5 * (el_hy_root_l + el_hy_root_r)
    el_hy_tip = 0.5 * (el_hy_tip_l + el_hy_tip_r)
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.30, 2.14, el_hy_root, el_hy_tip,
        [stab_l], [tail_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.30, 2.14, el_hy_root, el_hy_tip,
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

    tuck_cove(surf_ail_l.cove, wing_l, 0.010)
    tuck_cove(surf_ail_r.cove, wing_r, 0.010)
    tuck_cove(surf_flp_l.cove, wing_l, 0.010)
    tuck_cove(surf_flp_r.cove, wing_r, 0.010)
    tuck_cove(surf_el_l.cove, stab_l, 0.008)
    tuck_cove(surf_el_r.cove, stab_r, 0.008)

    wing_main = join_objects([wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove], "WingMain", col_ext)
    stab = join_objects([stab_l, stab_r, surf_el_l.cove, surf_el_r.cove], "Tailplane", col_ext)

    # 4. Single tall vertical fin & Rudder (hinge Y = -6.370)
    fin_obj = join_objects(fin_parts, "FinAll", col_ext)
    weld_and_orient(fin_obj, dist=0.0020)
    orient_closed_islands_outward(fin_obj)
    decimate(fin_obj, 0.35)
    rudder_obj, fin_cove, rud_axis, rud_piv = rebuild_single_rudder(
        fin_obj, fin_env, col_ext, mats["airframe"], hinge_y=-6.370,
    )
    fin_static = join_objects([fin_obj, fin_cove], "VerticalFin", col_ext)

    for o in list(col_env.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_env)

    # 5. Nacelles & Ventral Conformal MK 103 Belly Pod
    nacelles = join_objects(nac_parts, "Nacelles", col_ext)
    weld_and_orient(nacelles, dist=0.0020)
    orient_closed_islands_outward(nacelles)
    decimate(nacelles, 0.25)

    ventral_pod = join_objects(pod_parts, "VentralPod", col_ext)
    weld_and_orient(ventral_pod, dist=0.0020)
    orient_closed_islands_outward(ventral_pod)
    decimate(ventral_pod, 0.45)

    # Tag part_tag BEFORE joining static surfaces
    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab, 2)
    set_tag_attribute(nacelles, 5)
    set_tag_attribute(ventral_pod, 6)
    set_tag_attribute(fin_static, 7)
    ext_static = join_objects([wing_main, stab, nacelles, ventral_pod, fin_static], "ExteriorStatic", col_ext)

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ail_l, 8), (ail_r, 8), (flp_l, 8), (flp_r, 8),
        (elev_l, 9), (elev_r, 9), (rudder_obj, 9),
    ):
        set_tag_attribute(o, t)

    # Nacelle wheel wells, clamshell gear doors & stowed bay covers
    wheel_wells = build_nacelle_wheel_wells(col_ext, mats["wheel_well"])
    gear_doors_l = build_gear_doors("L", -NAC_X, col_ext, mats["airframe"])
    gear_doors_r = build_gear_doors("R", +NAC_X, col_ext, mats["airframe"])
    gear_stowed_l = build_gear_stowed("L", -NAC_X, col_ext, mats["airframe"], mats["tyre"])
    gear_stowed_r = build_gear_stowed("R", +NAC_X, col_ext, mats["airframe"], mats["tyre"])
    for o in (gear_doors_l, gear_doors_r, gear_stowed_l, gear_stowed_r):
        set_tag_attribute(o, 5)

    # 6. Exterior Canopy (exact 33.3 deg flat 75 mm armoured windscreen + sliding hood)
    canopy_glass, canopy_hood_glass, ws_frame_mesh, hood_frame_mesh = build_exterior_canopy(col_ext, mats)
    set_tag_attribute(ws_frame_mesh, 4)
    set_tag_attribute(hood_frame_mesh, 4)

    # 7. Spinners (Object_25) & Nav Lights (Object_17 starboard green, Object_19 port red, Object_21 tail white)
    o25_parts = separate_loose(by_name["Object_25"], "O25")
    spin_l_parts = [o for o in o25_parts if obj_center(o).x < 0]
    spin_r_parts = [o for o in o25_parts if obj_center(o).x >= 0]

    nav_stbd = by_name["Object_17"]
    nav_port = by_name["Object_19"]
    nav_tail = by_name["Object_21"]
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

    # 8. Object_8: classify EVERY island cleanly, STRICTLY STRIPPING ALL 3D EMBLEMS, CROSSES, CODES & JUNK!
    o8_parts = separate_loose(by_name["Object_8"], "O8")
    prop_l_parts, prop_r_parts = [], []
    tyre_l_parts, tyre_r_parts = [], []
    hub_l_parts, hub_r_parts = [], []
    strut_l_parts, strut_r_parts = [], []
    tw_tyre_parts, tw_hub_parts, tw_fork_parts = [], [], []
    radial_parts: list[bpy.types.Object] = []
    exhaust_parts: list[bpy.types.Object] = []
    gun_port_parts: list[bpy.types.Object] = []
    stripped = {"fin_emblems_codes": 0, "wing_crosses": 0, "fuse_crosses_codes": 0, "cockpit_junk": 0, "ladder": 0, "well_plates": 0}

    for o in o8_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z

        # 8a. MANDATORY: Strip EVERY floating 3D tail-fin banned emblem polygon, fin code & W.Nr. digit!
        #     (Shifted fin sits at Y < -5.30, Z > 0.25; keep only the long aerial wire spanning Y up to -1.75)
        if mx.y < -5.30 and mn.z > 0.25:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["fin_emblems_codes"] += 1
            continue

        # 8b. Strip floating 3D wing Balkenkreuze (|X| in [4.3..5.7], Y in [-0.7..0.7])
        if 4.30 < abs(c.x) < 5.70 and -0.70 < c.y < 0.70:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["wing_crosses"] += 1
            continue

        # 8c. Strip floating 3D fuselage crosses & codes (|X| < 0.45, Y in [-4.3..-1.7], Z in [-0.2..0.9])
        if abs(c.x) < 0.45 and -4.30 < c.y < -1.70 and -0.20 < c.z < 0.90:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["fuse_crosses_codes"] += 1
            continue

        # 8d. Strip ground boarding ladder hanging below port fuselage (X < -0.35, Y in [-2.4..-1.9], mn.z < -0.5)
        if c.x < -0.35 and -2.40 < c.y < -1.90 and mn.z < -0.50:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["ladder"] += 1
            continue

        # 8e. Strip crude source cockpit interior & external Revi mount (|X| < 0.48, Y in [0.25..1.95], mn.z > -0.35)
        if abs(c.x) < 0.48 and 0.25 < c.y < 1.95 and mn.z > -0.35:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["cockpit_junk"] += 1
            continue

        # 8f. Strip flat source nacelle wheel-well ceiling plates (|X| ~ 1.855, Y in [-1.2..0.45], dz < 0.04)
        if 1.45 < abs(c.x) < 2.25 and -1.20 < c.y < 0.45 and dz < 0.04 and dy > 1.2:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped["well_plates"] += 1
            continue

        # 8g. Twin 3-blade Ratier propellers (Y in [2.00..2.30], |X| > 0.50, sz.y ~ 0.17)
        if 2.02 < c.y < 2.28 and abs(c.x) > 0.50 and dy < 0.25 and (dx > 0.22 or dz > 0.22):
            (prop_l_parts if c.x < 0 else prop_r_parts).append(o)
            continue

        # 8h. Twin 14-cyl Gnome-Rhone radial engine cylinders & crankcases (Y in [1.68..2.02], |X| in [1.35..2.35])
        if 1.68 < c.y < 2.02 and 1.35 < abs(c.x) < 2.35:
            radial_parts.append(o)
            continue

        # 8i. Nacelle upper exhaust pipes & end caps (Y in [0.10..1.10], |X| in [1.55..2.15], Z > 0.18)
        if 0.10 < c.y < 1.10 and 1.55 < abs(c.x) < 2.15 and c.z > 0.18:
            exhaust_parts.append(o)
            continue

        # 8j. Nose gun ports (2x MG 17 + 2x MG 151/20 at Y > 2.08, |X| < 0.35) & ventral pod cap
        if (c.y > 2.08 and abs(c.x) < 0.35) or (abs(c.x) < 0.10 and 0.40 < c.y < 0.56 and -0.70 < c.z < -0.45):
            gun_port_parts.append(o)
            continue

        # 8k. Main landing gear (|X| in [1.50..2.10], Y in [-0.35..1.25], mn.z < -0.55)
        if 1.50 < abs(c.x) < 2.10 and -0.35 < c.y < 1.25 and mn.z < -0.55:
            is_left = c.x < 0
            if dy > 0.72 and dz > 0.72 and abs(dy - dz) < 0.05:
                (tyre_l_parts if is_left else tyre_r_parts).append(o)
            elif 0.38 < dy < 0.54 and 0.38 < dz < 0.54 and abs(dy - dz) < 0.04:
                (hub_l_parts if is_left else hub_r_parts).append(o)
            else:
                (strut_l_parts if is_left else strut_r_parts).append(o)
            continue

        # 8l. Tail landing gear (|X| < 0.20, Y in [-6.55..-5.85], mn.z < 0.0)
        if abs(c.x) < 0.20 and -6.55 < c.y < -5.85 and mn.z < 0.0:
            if 0.30 < dy < 0.42 and 0.30 < dz < 0.42 and abs(dy - dz) < 0.03 and mn.z < -0.50:
                tw_tyre_parts.append(o)
            elif 0.14 < dy < 0.22 and 0.14 < dz < 0.22 and abs(dy - dz) < 0.02 and mn.z < -0.45:
                tw_hub_parts.append(o)
            else:
                tw_fork_parts.append(o)
            continue

        # Remaining exterior details (wing LE oil cooler grilles, nacelle inner engine gauge pods, pitot tube, aerial wire)
        hw_parts.append(o)

    print(
        f"[hs129] o8: propL={len(prop_l_parts)} propR={len(prop_r_parts)} "
        f"radial={len(radial_parts)} exhaust={len(exhaust_parts)} "
        f"tyreL={len(tyre_l_parts)}+{len(hub_l_parts)}hub tyreR={len(tyre_r_parts)}+{len(hub_r_parts)}hub "
        f"strutL={len(strut_l_parts)} strutR={len(strut_r_parts)} "
        f"tw={len(tw_tyre_parts)}+{len(tw_hub_parts)}hub+{len(tw_fork_parts)}fork "
        f"guns={len(gun_port_parts)} hw={len(hw_parts)} stripped={stripped}"
    )

    # Hard assertion: ZERO residual fin emblem polygons anywhere in remaining hardware!
    for o in hw_parts:
        mn, mx = obj_bbox(o)
        assert not (mx.y < -5.30 and mn.z > 0.25), f"Residual tail-fin emblem polygon detected: {o.name} {mn}..{mx}"

    prop_l_mesh = join_objects(prop_l_parts, "PropBladesL", col_ext) if prop_l_parts else None
    prop_r_mesh = join_objects(prop_r_parts, "PropBladesR", col_ext) if prop_r_parts else None
    spin_l_mesh = join_objects(spin_l_parts, "PropSpinnerL", col_ext) if spin_l_parts else None
    spin_r_mesh = join_objects(spin_r_parts, "PropSpinnerR", col_ext) if spin_r_parts else None
    tyre_l_mesh = join_objects(tyre_l_parts, "TyreMeshL", col_ext) if tyre_l_parts else None
    tyre_r_mesh = join_objects(tyre_r_parts, "TyreMeshR", col_ext) if tyre_r_parts else None
    hub_l_mesh = join_objects(hub_l_parts, "HubMeshL", col_ext) if hub_l_parts else None
    hub_r_mesh = join_objects(hub_r_parts, "HubMeshR", col_ext) if hub_r_parts else None
    strut_l_mesh = join_objects(strut_l_parts, "StrutMeshL", col_ext) if strut_l_parts else None
    strut_r_mesh = join_objects(strut_r_parts, "StrutMeshR", col_ext) if strut_r_parts else None
    tw_tyre_mesh = join_objects(tw_tyre_parts, "TailWheelMesh", col_ext) if tw_tyre_parts else None
    tw_hub_mesh = join_objects(tw_hub_parts, "TailWheelHubMesh", col_ext) if tw_hub_parts else None
    tw_fork_mesh = join_objects(tw_fork_parts, "TailGearForkMesh", col_ext) if tw_fork_parts else None
    radial_mesh = join_objects(radial_parts + cowl_inner_parts, "RadialEngines", col_ext) if (radial_parts or cowl_inner_parts) else None
    exhaust_mesh = join_objects(exhaust_parts, "ExhaustPipes", col_ext) if exhaust_parts else None
    gun_ports_mesh = join_objects(gun_port_parts, "NoseGunPorts", col_ext) if gun_port_parts else None
    hw_mesh = join_objects(hw_parts, "ExteriorHardware", col_ext) if hw_parts else None

    # Decimate high-poly prop blades, spinners & tyres cleanly to hit ~48-58k tris LOD0
    for m, r in (
        (prop_l_mesh, 0.28), (prop_r_mesh, 0.28),
        (spin_l_mesh, 0.35), (spin_r_mesh, 0.35),
        (tyre_l_mesh, 0.45), (tyre_r_mesh, 0.45), (tw_tyre_mesh, 0.45),
        (hw_mesh, 0.70),
    ):
        if m is not None:
            decimate(m, r)

    for sm in (spin_l_mesh, spin_r_mesh):
        if sm is not None:
            set_tag_attribute(sm, 3)

    # 9. Add iconic 30 mm MK 103 ventral barrel + nose gun barrels + dark cockpit bulkheads
    gun_obj = build_mk103_and_nose_barrels(col_ext, mats)
    if gun_ports_mesh is not None:
        gun_obj = join_objects([gun_obj, gun_ports_mesh], "ArmamentDetails", col_ext)
        apply_material(gun_obj, mats["gun_metal"])
        ensure_box_uvs(gun_obj)
    build_cockpit_bulkheads(col_ext)

    # 10. Triangulate >4-gons, pack shared 4K UV atlas, bake buffers + AO, synthesize 4K PBR skin!
    triangulate_ngons([o for o in bpy.data.objects if o.type == "MESH"])
    painted = [
        f_front, f_center, f_rear, ext_static,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder_obj,
        gear_doors_l, gear_doors_r, gear_stowed_l, gear_stowed_r,
        ws_frame_mesh, hood_frame_mesh,
    ]
    if spin_l_mesh is not None:
        painted.append(spin_l_mesh)
    if spin_r_mesh is not None:
        painted.append(spin_r_mesh)

    if not fast_mode:
        pack_shared_uv_atlas(painted, margin=0.0025)
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "hs129", size=4096, ao_size=1024, ao_samples=24)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats_final = create_common_materials(TEX_DIR, "hs129", load_airframe=True)
        mats["airframe"] = mats_final["airframe"]
    else:
        for o in painted:
            ensure_box_uvs(o)

    for o in painted:
        apply_material(o, mats["airframe"])
    for o in (canopy_glass, canopy_hood_glass):
        apply_material(o, mats["glass"])
        ensure_box_uvs(o)
    if radial_mesh:
        apply_material(radial_mesh, mats["radial_metal"])
        ensure_box_uvs(radial_mesh)
    if exhaust_mesh:
        apply_material(exhaust_mesh, mats["hot_steel"])
        ensure_box_uvs(exhaust_mesh)
    if hw_mesh:
        apply_material(hw_mesh, mats["dark"])
        ensure_box_uvs(hw_mesh)
    for o in (prop_l_mesh, prop_r_mesh):
        if o:
            apply_material(o, mats["prop_blade"])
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

    # 11. Twin counter-rotating Gnome-Rhone 14M-4/5 propeller hierarchies (static cylinders stay OUTSIDE!)
    prop_y = 0.5 * (obj_center(spin_l_mesh).y + obj_center(spin_r_mesh).y) if (spin_l_mesh and spin_r_mesh) else 2.2306
    prop_z = 0.5 * (obj_center(spin_l_mesh).z + obj_center(spin_r_mesh).z) if (spin_l_mesh and spin_r_mesh) else -0.0953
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

    # 12. Sliding Canopy Hood hierarchy (`Canopy` + `WindscreenFrame` + `CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`)
    hood_piv = Vector((0.0, 0.980, 0.725))
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    repivot_and_parent(hood_frame_mesh, hood_piv, ch)
    repivot_and_parent(canopy_hood_glass, hood_piv, ch)

    # 13. Articulated Landing Gear hierarchies (concentric spinning wheels, SwingAft nacelles + fixed tailwheel)
    wheel_report = {}
    for side, tyre, hub, strut, doors, sx in (
        ("L", tyre_l_mesh, hub_l_mesh, strut_l_mesh, gear_doors_l, -NAC_X),
        ("R", tyre_r_mesh, hub_r_mesh, strut_r_mesh, gear_doors_r, +NAC_X),
    ):
        wh_piv = obj_center(tyre) if tyre else Vector((sx, 0.765, -1.490))
        top_piv = Vector((wh_piv.x, wh_piv.y - 0.12, -0.52))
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

    tw_piv = obj_center(tw_tyre_mesh) if tw_tyre_mesh else Vector((0.0, -6.316, -0.425))
    tw_top = Vector((0.0, tw_piv.y + 0.14, -0.18))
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

    # 14. Contract cockpit stubs (parented under CockpitInterior so hidden in hero cockpit view)
    empty_node("CockpitInterior", (0.0, 0.980, 0.765), col_cock)
    empty_node("CockpitStatic", (0.0, 0.980, 0.765), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 0.50, 0.15), col_ext)
    add_fallback_floor(col_cock, mats, center=(0.0, 1.02, 0.04), size=(0.50, 1.05, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, 1.46, 0.48))
    parent_fallback_cockpit_stubs()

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
    print("[hs129] KINEMATICS=" + json.dumps(kinematics_summary))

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
        f"[hs129] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    main()
