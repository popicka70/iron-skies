"""Build the Petlyakov Pe-2FT (`pe2`) exterior from CC0 petlyakov_pe-2.glb.

Adapts the vetted CC0 1.0 `mgg8` ("airmuseums") base mesh
(`/home/pavel/.cache/iron-skies/sketchfab-eastern-front-20261225/petlyakov_pe-2.glb`)
into the Iron Skies Blender datum (+Y nose, +X starboard, +Z up, origin at CoG,
17.135 m span x 12.651 m length):
  - Strips ALL 11 bundled third-party materials, 9 textures, UVs, floating 3D
    red-star decal polygons, static hanging underbelly display bombs/rack,
    static deployed wing flaps/brakes, static trim tabs, and crude low-poly
    source cockpit interior junk.
  - Rotates 180 deg around Z (+Y nose), levels -8.09 deg around X to the exact
    zero-incidence flight/thrust datum, and translates CoG to (0, 0, 0).
  - Cuts open the pilot cockpit aperture beneath the greenhouse so the hero 3D
    cockpit (`pe2_cockpit.glb`) seals with zero hull intrusion, adds dark matte
    interior nose/aft bulkheads so glazed nose & oval waist windows never show
    hollow sky, refines the dorsal FT 12.7 mm UBT turret blister, ventral UBT
    barrel, and nose 12.7 mm UB + 7.62 mm ShKAS barrels, mirrors VK-105PF
    exhaust stubs onto both inboard & outboard nacelle flanks, and carves
    recessed nacelle wheel wells + clamshell `GearDoorsL/R`.
  - Rebuilds exact straight-hinged `AileronL/R`, `FlapL/R`, `ElevatorL/R` via
    `hinged_surface.rebuild_trailing_surface` and twin endplate `RudderL/R`
    (under empty `Rudder`) via exact plane bisection + circular noses + sealed
    fin coves (`Pivot = Vec3F.Zero`).
  - Separates twin 3-blade VISh-61B propellers (`PropellerL/R`) with VVS red
    spinners, articulated main/tail landing gear (`GearMainL/R`, `GearOleoL/R`,
    `GearWheelL/R`, `GearDoorsL/R`, `GearTail`, `GearWheelTail`), and clean
    `Canopy`/`WindscreenFrame`/`CanopyHood`/`CanopyHoodGlass`/`CanopyHoodFrame`.
  - Packs unified `UVMap`, bakes 4K world buffers + Cycles AO, synthesizes 100%
    original Protected ADR-0015 4K VVS PBR skin (`build_pe2_skin.py`), applies
    transforms cleanly, and exports `pe2_lod0.glb` (~50-62k tris) + `pe2.blend`.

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
from exterior_hide_cap import hang_parts  # noqa: E402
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
DEFAULT_SRC_GLB = "/home/pavel/.cache/iron-skies/sketchfab-eastern-front-20261225/petlyakov_pe-2.glb"
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/pe2/model/pe2_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/pe2/pe2.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/pe2/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/pe2/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_pe2_skin.py")

# Leveling & CoG datum alignment (measured exact thrust/wing/tailplane zero-incidence pitch)
LEVEL_PITCH_DEG = -8.09
COG_SHIFT = Vector((0.0, -2.20, -1.40))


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
        # Signed volume of island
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
    """Weld split per-face vertices first so logical parts stay intact, then separate loose islands."""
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
    """Triangulate any >4-gon faces (e.g. bisect/loft caps) so glTF tangent generation succeeds cleanly."""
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


def cut_cockpit_aperture(fuse_center: bpy.types.Object, col: bpy.types.Collection) -> None:
    """Cut open the upper fuselage deck directly underneath the Pe-2 pilot canopy
    (`Y in [1.02, 2.92], |X| < 0.37, Z > 0.56`) so the hero cockpit sits inside a real
    open tub with zero horizontal skin clipping through the pilot or instrument panel.
    """
    bm = bmesh.new()
    bm.from_mesh(fuse_center.data)
    mw = fuse_center.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)

    # Exact plane bisections along aperture perimeter so the cutout rim is clean & crisp
    for pco, pno in (
        ((0.0, 2.92, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, 1.02, 0.0), (0.0, 1.0, 0.0)),
        ((-0.37, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((+0.37, 0.0, 0.0), (1.0, 0.0, 0.0)),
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
        if 1.02 < c.y < 2.92 and abs(c.x) < 0.37 and c.z > 0.56:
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
    print(f"[pe2] cut cockpit aperture: removed {len(drop)} upper deck faces")


def rebuild_endplate_rudder(
    side_lbl: str,
    x_center: float,
    fin_static: bpy.types.Object,
    fin_env: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    hinge_y: float = -7.245,
    z_bot: float = -0.105,
    z_top: float = 1.635,
    gap: float = 0.008,
    n_span: int = 18,
    n_chord: int = 8,
) -> tuple[bpy.types.Object, bpy.types.Object, Vector, Vector]:
    """Rebuild one Pe-2 twin endplate Rudder around a straight vertical circular-nose hinge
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

    # Sample vertical stations strictly where fin_env exists near hinge_y
    z0 = z_bot + 0.025
    z1 = z_top - 0.025
    stations = [z0 + (z1 - z0) * i / (n_span - 1) for i in range(n_span)]
    arc = [math.radians(a) for a in (90, 60, 30, 0, -30, -60, -90)]

    rings = []
    radii = []
    valid_zs = []
    for z in stations:
        y_te = trailing_y(z, hinge_y + 0.01)
        if y_te > hinge_y - 0.08:
            continue
        xw = x_width(hinge_y, z)
        if xw is None:
            xw = x_width(hinge_y + 0.02, z)
        if xw is None:
            continue
        xc = 0.5 * (xw[0] + xw[1])
        r = max(0.012, min(0.082, 0.5 * (xw[1] - xw[0]) * 0.94))
        radii.append(r)
        valid_zs.append(z)

        stbd_pts, port_pts = [], []
        for u in cosine_u(n_chord)[:-1]:
            y = y_te + u * (hinge_y - y_te)
            w = x_width(y, z)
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

    # Smooth rounded bottom & top domes
    if len(rings) >= 2:
        for end_idx, dz_cap, insert_front in ((0, -0.020, True), (-1, +0.020, False)):
            ref = rings[end_idx]
            ys_r = [p[1] for p in ref]
            ym = 0.5 * (min(ys_r) + max(ys_r))
            z_cap = ref[0][2] + dz_cap
            cap_ring = [(x_center + (p[0] - x_center) * 0.35, ym + (p[1] - ym) * 0.72, z_cap) for p in ref]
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

    # Bisect static fin cleanly at y = hinge_y + gap (keep forward +Y)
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

    # Sealed vertical fin sternpost cove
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
        f"[pe2-rudder-{side_lbl}] x={x_center:+.3f} hinge_y={hinge_y:.3f} z=[{valid_zs[0]:.3f}..{valid_zs[-1]:.3f}] "
        f"axis_G={godot_axis(axis)} pivot_B={tuple(round(v, 4) for v in pivot)}"
    )
    return rudder_obj, cove_obj, axis, pivot


def _cyl_bm(bm: bmesh.types.BMesh, p0: tuple[float, float, float], p1: tuple[float, float, float], r0: float, r1: float, segs: int = 12) -> None:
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


def build_nacelle_wheel_wells(col: bpy.types.Collection, mat_well: bpy.types.Material) -> bpy.types.Object:
    """Build recessed dark interior wheel-well boxes under both Klimov VK-105PF nacelles."""
    bm = bmesh.new()
    for sx in (-2.28, 2.28):
        # Recessed wheel bay ceiling & sidewalls tucked inside nacelle (Y = 0.05..1.45, Z = -0.84..-0.35)
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((sx, 0.72, -0.58)) @ Matrix.Diagonal((0.46, 1.32, 0.44, 1.0)),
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
        bx = sx + dside * 0.27
        # Slightly angled downward open clamshell door leaf
        m = (
            Matrix.Translation((bx, 0.72, -0.96))
            @ Matrix.Rotation(math.radians(dside * 8.0), 4, "Y")
            @ Matrix.Diagonal((0.024, 1.24, 0.34, 1.0))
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


def build_armament_and_turret_details(
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Build crisp Pe-2FT external weapon barrels & dorsal FT turret blister:
      - Fixed forward nose guns: 1x 12.7 mm UB (starboard nose) + 1x 7.62 mm ShKAS (port nose)
      - Dorsal FT turret blister fairing + 12.7 mm UBT barrel
      - Ventral hatch 12.7 mm UBT barrel (aft belly)
    """
    bm_gun = bmesh.new()
    # Forward nose fixed guns (Blender +Y fwd; muzzles sit cleanly at nose cone surface Y = 4.30..4.38!)
    # 12.7 mm Berezin UB (starboard nose, Blender (+0.11, 3.85..4.34, +0.26) -> Body (+4.34, +0.11, -0.26))
    _cyl_bm(bm_gun, (0.11, 3.85, 0.26), (0.11, 4.34, 0.26), 0.018, 0.015, segs=10)
    _cyl_bm(bm_gun, (0.11, 4.30, 0.26), (0.11, 4.35, 0.26), 0.015, 0.020, segs=10)
    # 7.62 mm ShKAS (port nose, Blender (-0.11, 3.85..4.32, +0.26) -> Body (+4.32, -0.11, -0.26))
    _cyl_bm(bm_gun, (-0.11, 3.85, 0.26), (-0.11, 4.32, 0.26), 0.013, 0.011, segs=10)

    # Dorsal FT turret ring + 12.7 mm UBT heavy MG barrel (pivot Blender (0.0, 0.72, 1.08), pointing aft -Y)
    _cyl_bm(bm_gun, (0.0, 0.80, 1.08), (0.0, 0.02, 1.15), 0.022, 0.015, segs=10)
    _cyl_bm(bm_gun, (0.0, 0.06, 1.147), (0.0, 0.00, 1.153), 0.015, 0.021, segs=10)
    # Armored FT turret collar ring
    ring_segs = 20
    for k in range(ring_segs):
        a0 = math.tau * k / ring_segs
        a1 = math.tau * (k + 1) / ring_segs
        p0 = (0.31 * math.cos(a0), 0.74 + 0.31 * math.sin(a0), 0.99)
        p1 = (0.31 * math.cos(a1), 0.74 + 0.31 * math.sin(a1), 0.99)
        _cyl_bm(bm_gun, p0, p1, 0.022, 0.022, segs=6)

    # Ventral rear 12.7 mm UBT hatch gun barrel (pivot Blender (0.0, -2.85, -0.60), pointing aft-down)
    _cyl_bm(bm_gun, (0.0, -2.72, -0.56), (0.0, -3.50, -0.72), 0.020, 0.014, segs=10)
    bmesh.ops.create_cube(
        bm_gun, size=1.0,
        matrix=Matrix.Translation((0.0, -2.80, -0.56)) @ Matrix.Diagonal((0.26, 0.42, 0.14, 1.0)),
    )

    # Lateral waist 7.62 mm ShKAS ports (port & starboard oval windows at Y = -3.28, X = ±0.61, Z = 0.03)
    for sx in (-1.0, 1.0):
        _cyl_bm(bm_gun, (sx * 0.56, -3.22, 0.03), (sx * 0.84, -3.48, 0.02), 0.012, 0.010, segs=8)

    bmesh.ops.recalc_face_normals(bm_gun, faces=bm_gun.faces)
    me_gun = bpy.data.meshes.new("ArmamentDetails")
    bm_gun.to_mesh(me_gun)
    bm_gun.free()
    gun_obj = bpy.data.objects.new("ArmamentDetails", me_gun)
    col.objects.link(gun_obj)
    apply_material(gun_obj, mats["gun_metal"])
    ensure_box_uvs(gun_obj)
    set_smooth_shading(gun_obj)

    # Dorsal FT glazed turret blister (sleek aerodynamic Perspex bubble behind canopy at Y=0.46..1.02)
    blister_rings = []
    n_s = 16
    for ly, rx, z_lo, z_hi in (
        (1.04, 0.34, 0.94, 1.21),
        (0.86, 0.34, 0.96, 1.24),
        (0.68, 0.30, 0.97, 1.22),
        (0.50, 0.21, 0.96, 1.15),
        (0.36, 0.08, 0.95, 1.04),
    ):
        zc = 0.5 * (z_lo + z_hi)
        rz = 0.5 * (z_hi - z_lo)
        blister_rings.append([
            (rx * math.cos(math.pi * k / (n_s - 1)), ly, z_lo + (z_hi - z_lo) * math.sin(math.pi * k / (n_s - 1)))
            for k in range(n_s)
        ])
    # Close upper arch cleanly
    blister_obj = loft("DorsalTurretBlister", blister_rings, col, mats["glass"], cap_start=False, cap_end=True, smooth=True, split_angle_deg=50.0)
    ensure_box_uvs(blister_obj)
    return gun_obj, blister_obj


def build_interior_bulkheads(
    f_front: bpy.types.Object,
    f_center: bpy.types.Object,
    f_rear: bpy.types.Object,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Build dark matte hull-conforming bulkheads inside glazed nose & aft oval windows
    so transparent glazing never reveals hollow sky or backface-culled skin.
    """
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
    # Stations strictly OUTSIDE cockpit intrusion box (Y in [1.10, 2.85]):
    # - Nose bombardier floor/bulkhead at Y = 2.98 (just ahead of cockpit firewall)
    # - Aft cockpit bulkhead at Y = 0.96 (just aft of cockpit well)
    # - Aft gunner cabin bulkheads bracketing oval waist windows (Y = -2.80 and Y = -3.75)
    for y_ctr, z_ctr, inset_scale, half_thick, z_lo_cap, z_hi_cap in (
        (2.98, 0.05, 0.88, 0.025, -0.58, 0.68),
        (0.96, 0.08, 0.90, 0.025, -0.78, 0.92),
        (-2.80, 0.05, 0.90, 0.025, -0.56, 0.74),
        (-3.75, 0.12, 0.90, 0.025, -0.42, 0.68),
    ):
        ring_pts: list[tuple[float, float]] = []
        origin = Vector((0.0, y_ctr, z_ctr))
        for k in range(n_seg):
            ang = math.tau * k / n_seg
            d = Vector((math.cos(ang), 0.0, math.sin(ang)))
            hit = hull_bvh.ray_cast(origin, d, 2.0)[0]
            if hit is None:
                hit = hull_bvh.ray_cast(origin + d * 2.0, -d, 2.0)[0]
            r = min((hit - origin).length if hit is not None else 0.42, 0.68) * inset_scale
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

    # Dark interior backing plate behind the lower glazed nose tunnel so sky never leaks through
    bmesh.ops.create_cube(
        tb_bm, size=1.0,
        matrix=Matrix.Translation((0.0, 3.35, -0.02)) @ Matrix.Diagonal((0.46, 0.95, 0.03, 1.0)),
    )
    bmesh.ops.recalc_face_normals(tb_bm, faces=tb_bm.faces)
    tb_me = bpy.data.meshes.new("CabinBulkheads")
    tb_bm.to_mesh(tb_me)
    tb_bm.free()
    tb_mat = make_material("pe2_cabin_dark", (0.045, 0.055, 0.062), metallic=0.10, roughness=0.88)
    tb_obj = bpy.data.objects.new("CabinBulkheads", tb_me)
    col.objects.link(tb_obj)
    apply_material(tb_obj, tb_mat)
    ensure_box_uvs(tb_obj)
    return tb_obj


def fix_cockpit_visibility_and_mast() -> None:
    """Keep exterior radio-mast base flush above the canopy roof and parent fallback
    cockpit stubs under `CockpitInterior` so they hide automatically in hero cockpit view."""
    hw = bpy.data.objects.get("ExteriorHardware")
    if hw is not None and hw.type == "MESH":
        lifted = 0
        for v in hw.data.vertices:
            wp = hw.matrix_world @ v.co
            if abs(wp.x) < 0.08 and 2.35 < wp.y < 2.62 and 1.05 < wp.z < 1.242:
                wp.z = 1.244
                v.co = hw.matrix_world.inverted() @ wp
                lifted += 1
        if lifted:
            hw.data.update()
            print(f"[pe2] lifted {lifted} ExteriorHardware radio-mast base verts flush above canopy roof")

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
    parser.add_argument("--fast", action="store_true", help="Skip 4K bake & skin synthesis for quick geometry test")
    parser.add_argument("--patch-blend", action="store_true", help="Patch saved pe2.blend and re-export LOD0 cleanly")
    cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(cli_args)
    if args.patch_blend:
        bpy.ops.wm.open_mainfile(filepath=OUT_BLEND)
        fix_cockpit_visibility_and_mast()
        bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
        export_aircraft_glb(OUT_GLB)
        return
    fast_mode = args.fast or os.environ.get("AIRCRAFT_FAST", "0") == "1"

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.source)

    # Rotate 180 deg Z (nose -Y -> +Y), level -8.09 deg about X, shift CoG to (0, 0, 0)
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

    mats = create_common_materials(TEX_DIR, "pe2", load_airframe=False)
    mats["vvs_red_spinner"] = make_material("vvs_red_spinner", (0.58, 0.065, 0.055), metallic=0.18, roughness=0.38)
    mats["wheel_well"] = make_material("wheel_well", (0.28, 0.34, 0.36), metallic=0.18, roughness=0.72)  # VVS A-14 grey primer

    # 1. Separate Object_11 (sides: fuselage, nacelles, twin fins, twin rudders, intake lips)
    #    and Object_6 / Object_7 (top/bottom: fuselage, nacelles, wings, ailerons, wingtips, tailplane, elevators)
    o11_parts = separate_loose(by_name["Object_11"], "O11")
    o6_parts = separate_loose(by_name["Object_6"], "O6")
    o7_parts = separate_loose(by_name["Object_7"], "O7")

    fuse_parts: list[bpy.types.Object] = []
    nac_parts: list[bpy.types.Object] = []
    wing_parts: list[bpy.types.Object] = []
    tail_parts: list[bpy.types.Object] = []
    fin_l_parts: list[bpy.types.Object] = []
    fin_r_parts: list[bpy.types.Object] = []

    for o in o11_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        if mx.y < -5.80 and abs(c.x) > 2.20:
            # Twin endplate vertical fins + rudders at X = ±2.50
            (fin_l_parts if c.x < 0 else fin_r_parts).append(o)
        elif abs(c.x) < 0.78 and (mx.y - mn.y) > 8.0:
            fuse_parts.append(o)
        elif abs(c.x) > 1.50:
            nac_parts.append(o)
        else:
            # Wing-root radiator intake lips (|X| = 0.93..1.37, Y ~ 1.15)
            wing_parts.append(o)

    for o in o6_parts + o7_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        if abs(c.x) < 0.55 and (mx.y - mn.y) > 8.0:
            fuse_parts.append(o)
        elif mx.y < -5.40:
            tail_parts.append(o)
        elif 1.70 < abs(c.x) < 2.85 and (mx.y - mn.y) > 4.0:
            nac_parts.append(o)
        elif 1.75 < abs(c.x) < 2.80 and mn.y > 2.80:
            # Cowl nose cap top/bottom
            nac_parts.append(o)
        else:
            wing_parts.append(o)

    print(
        f"[pe2] classified source skins: fuse={len(fuse_parts)} nac={len(nac_parts)} "
        f"wing={len(wing_parts)} tail={len(tail_parts)} finL={len(fin_l_parts)} finR={len(fin_r_parts)}"
    )

    # Keep UNDECIMATED envelopes for razor-accurate hinge ray-casting & normal transfer
    fuse_env = join_objects([duplicate_mesh(o, f"FE_{i}", col_env) for i, o in enumerate(fuse_parts)], "FuseEnv", col_env)
    wing_env = join_objects([duplicate_mesh(o, f"WE_{i}", col_env) for i, o in enumerate(wing_parts)], "WingEnv", col_env)
    tail_env = join_objects([duplicate_mesh(o, f"TE_{i}", col_env) for i, o in enumerate(tail_parts)], "TailEnv", col_env)
    fin_l_env = join_objects([duplicate_mesh(o, f"FLE_{i}", col_env) for i, o in enumerate(fin_l_parts)], "FinLEnv", col_env)
    fin_r_env = join_objects([duplicate_mesh(o, f"FRE_{i}", col_env) for i, o in enumerate(fin_r_parts)], "FinREnv", col_env)

    # 2. Fuselage: join, weld, orient outward, decimate cleanly (~8-10k tris), bisect Front/Center/Rear,
    #    and cut open the cockpit aperture in FuselageCenter!
    fuse_all = join_objects(fuse_parts, "FuseAll", col_ext)
    weld_and_orient(fuse_all, dist=0.0020)
    orient_closed_islands_outward(fuse_all)
    decimate(fuse_all, 0.21)

    # Bisect at Y = +2.94 (windscreen base arch) and Y = +0.88 (just aft of cockpit greenhouse)
    f_front, fuse_mid_aft = bisect_split(
        fuse_all, "FuselageFront", "FuseMidAft", (0.0, 2.94, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    f_center, f_rear = bisect_split(
        fuse_mid_aft, "FuselageCenter", "FuselageRear", (0.0, 0.88, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    bpy.data.objects.remove(fuse_all, do_unlink=True)
    bpy.data.objects.remove(fuse_mid_aft, do_unlink=True)
    cut_cockpit_aperture(f_center, col_ext)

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
    decimate(tail_all, 0.32)
    stab_r, stab_l = bisect_split(tail_all, "StabR", "StabL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(tail_all, do_unlink=True)

    # 3a. Ailerons (|X| = 5.46..8.10 m, straight hinge at 68% chord)
    ail_hy_root_l, ail_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 5.46, 8.10, 0.68, y_probe=0.0)
    ail_hy_root_r, ail_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 5.46, 8.10, 0.68, y_probe=0.0)
    ail_hy_root = 0.5 * (ail_hy_root_l + ail_hy_root_r)
    ail_hy_tip = 0.5 * (ail_hy_tip_l + ail_hy_tip_r)
    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1.0, 5.46, 8.10, ail_hy_root, ail_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=14, n_chord=8, te_fit_degree=None,
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1.0, 5.46, 8.10, ail_hy_root, ail_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=14, n_chord=8, te_fit_degree=None,
    )

    # 3b. Flaps (|X| = 2.98..5.40 m, outboard of VK-105PF nacelles, clean straight hinge at 76% chord)
    flp_hy_root_l, flp_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 2.98, 5.40, 0.76, y_probe=0.0)
    flp_hy_root_r, flp_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 2.98, 5.40, 0.76, y_probe=0.0)
    flp_hy_root = 0.5 * (flp_hy_root_l + flp_hy_root_r)
    flp_hy_tip = 0.5 * (flp_hy_tip_l + flp_hy_tip_r)
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1.0, 2.98, 5.40, flp_hy_root, flp_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1.0, 2.98, 5.40, flp_hy_root, flp_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )

    # 3c. Elevators (|X| = 0.42..2.26 m, straight hinge at 58% chord)
    el_hy_root_l, el_hy_tip_l = chord_fraction_hinge([tail_env], -1.0, 0.42, 2.26, 0.58, y_probe=-6.6)
    el_hy_root_r, el_hy_tip_r = chord_fraction_hinge([tail_env], +1.0, 0.42, 2.26, 0.58, y_probe=-6.6)
    el_hy_root = 0.5 * (el_hy_root_l + el_hy_root_r)
    el_hy_tip = 0.5 * (el_hy_tip_l + el_hy_tip_r)
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.42, 2.26, el_hy_root, el_hy_tip,
        [stab_l], [tail_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.42, 2.26, el_hy_root, el_hy_tip,
        [stab_r], [tail_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )

    ail_l, ail_r = surf_ail_l.obj, surf_ail_r.obj
    flp_l, flp_r = surf_flp_l.obj, surf_flp_r.obj
    elev_l, elev_r = surf_el_l.obj, surf_el_r.obj

    # Tuck coves cleanly inside decimated wing/tailplane hosts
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

    # 4. Twin endplate vertical fins & twin rudders (X = ±2.500 m)
    fin_l_obj = join_objects(fin_l_parts, "FinL", col_ext)
    fin_r_obj = join_objects(fin_r_parts, "FinR", col_ext)
    for fo in (fin_l_obj, fin_r_obj):
        weld_and_orient(fo, dist=0.0020)
        orient_closed_islands_outward(fo)
        decimate(fo, 0.35)

    rud_l, fin_cove_l, rud_axis_l, rud_piv_l = rebuild_endplate_rudder(
        "L", -2.500, fin_l_obj, fin_l_env, col_ext, mats["airframe"], hinge_y=-7.245,
    )
    rud_r, fin_cove_r, rud_axis_r, rud_piv_r = rebuild_endplate_rudder(
        "R", +2.500, fin_r_obj, fin_r_env, col_ext, mats["airframe"], hinge_y=-7.245,
    )
    fins_static = join_objects([fin_l_obj, fin_r_obj, fin_cove_l, fin_cove_r], "TwinFins", col_ext)

    # Clean up temporary envelopes
    for o in list(col_env.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_env)

    # 5. Twin Klimov VK-105PF nacelles (tagged part_tag = 5)
    nacelles = join_objects(nac_parts, "Nacelles", col_ext)
    weld_and_orient(nacelles, dist=0.0020)
    orient_closed_islands_outward(nacelles)
    decimate(nacelles, 0.18)

    # Tag part_tag BEFORE joining static surfaces so per-vertex attributes survive join!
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

    # Nacelle wheel wells & clamshell gear doors
    wheel_wells = build_nacelle_wheel_wells(col_ext, mats["wheel_well"])
    gear_doors_l = build_gear_doors("L", -2.28, col_ext, mats["airframe"])
    gear_doors_r = build_gear_doors("R", +2.28, col_ext, mats["airframe"])
    set_tag_attribute(gear_doors_l, 5)
    set_tag_attribute(gear_doors_r, 5)

    # 6. Glazing: split Object_9 (main cockpit greenhouse + lower nose window), Object_19 (nose glazing), Object_21 (oval aft windows)
    o9_parts = separate_loose(by_name["Object_9"], "O9")
    cockpit_glz_parts, nose_glz_parts = [], []
    for o in o9_parts:
        mn, mx = obj_bbox(o)
        if mx.z > 0.50:
            cockpit_glz_parts.append(o)
        else:
            nose_glz_parts.append(o)
    pilot_glz = join_objects(cockpit_glz_parts, "PilotGlzAll", col_ext)
    decimate(pilot_glz, 0.45)
    # Build BVH of pilot glass to identify exterior canopy frame bars in Object_4
    pg_verts = [pilot_glz.matrix_world @ v.co for v in pilot_glz.data.vertices]
    pg_polys = [list(p.vertices) for p in pilot_glz.data.polygons]
    pilot_glass_bvh = BVHTree.FromPolygons(pg_verts, pg_polys)

    # Split pilot glazing at front windscreen bow arch (Y = +2.42) -> Canopy (windscreen) & CanopyHoodGlass (aft greenhouse)
    canopy_glass, canopy_hood = bisect_split(
        pilot_glz, "Canopy", "CanopyHoodGlass", (0.0, 2.42, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    bpy.data.objects.remove(pilot_glz, do_unlink=True)

    nose_glz = join_objects(nose_glz_parts + [by_name["Object_19"], by_name["Object_21"]], "NoseAndWaistGlass", col_ext)
    decimate(nose_glz, 0.65)

    # 7. Spinners (Object_23) & Nav Lights (Object_13, Object_15, Object_17)
    o23_parts = separate_loose(by_name["Object_23"], "O23")
    spin_l_parts = [o for o in o23_parts if obj_center(o).x < 0]
    spin_r_parts = [o for o in o23_parts if obj_center(o).x >= 0]

    nav_port = by_name["Object_13"]
    nav_stbd = by_name["Object_15"]
    nav_tail = by_name["Object_17"]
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

    # 8. Object_4: classify every single island cleanly, STRIPPING 3D stars, display bombs, static flaps & cockpit junk!
    o4_parts = separate_loose(by_name["Object_4"], "O4")
    prop_l_parts, prop_r_parts = [], []
    tyre_l_parts, tyre_r_parts = [], []
    hub_l_parts, hub_r_parts = [], []
    strut_l_parts, strut_r_parts = [], []
    tw_tyre_parts, tw_hub_parts, tw_fork_parts = [], [], []
    ws_frame_parts, hood_frame_parts = [], []
    exhaust_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []
    stripped_counts = {"stars": 0, "bombs": 0, "static_flaps": 0, "cockpit_junk": 0, "trim_tabs": 0, "gear_doors_old": 0}

    for o in o4_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z

        # 8a. STRIP floating 3D red stars (wings |x|~4.65, fuselage y~-4.9, twin fins |x|~2.58 y~-7.07)
        if (
            (4.0 < abs(c.x) < 5.3 and -1.1 < c.y < 0.3 and dz < 0.25 and dx > 0.85 and dy > 0.85)
            or (abs(c.x) < 0.60 and -5.5 < c.y < -4.2 and dy > 0.65 and dz > 0.65)
            or (2.52 < abs(c.x) < 2.63 and -7.6 < c.y < -6.6 and dx < 0.08 and dy > 0.50 and dz > 0.50)
        ):
            bpy.data.objects.remove(o, do_unlink=True)
            stripped_counts["stars"] += 1
            continue

        # 8b. STRIP static under-belly museum bombs & hanging bomb rack (|x|<0.85, y in [1.0..1.85], z < -0.60)
        if abs(c.x) < 0.85 and 1.00 < c.y < 1.85 and mn.z < -0.60:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped_counts["bombs"] += 1
            continue

        # 8c. STRIP static hanging deployed wing flaps/brakes (y in [-1.9..-0.6], mn.z < 0.15, span > 1.0)
        if -1.90 < c.y < -0.60 and mn.z < 0.10 and dx > 0.90:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped_counts["static_flaps"] += 1
            continue

        # 8d. STRIP static rudder & elevator trim strips (aft of Y = -7.50, Z > 0.45)
        if c.y < -7.50 and c.z > 0.40:
            bpy.data.objects.remove(o, do_unlink=True)
            stripped_counts["trim_tabs"] += 1
            continue

        # 8e. STRIP old dorsal/nose single-poly gun barrels (we authored crisp complete Pe-2FT armament!)
        if abs(c.x) < 0.15 and ((0.05 < c.y < 1.05 and c.z > 0.95) or (c.y > 4.10 and c.z > 0.25)):
            bpy.data.objects.remove(o, do_unlink=True)
            continue

        # 8f. Twin 3-blade VISh-61B propellers + spinner backplates (Y in [2.90..3.30], |X| > 0.55)
        if 2.85 < c.y < 3.30 and abs(c.x) > 0.55:
            # Distinguish spinner backplate rings (centered on ±2.28, dy < 0.08, dx ~ 0.69..0.72) from blades
            if abs(abs(c.x) - 2.28) < 0.05 and 0.65 < dx < 0.76 and 0.65 < dz < 0.76 and dy < 0.08:
                (spin_l_parts if c.x < 0 else spin_r_parts).append(o)
            else:
                (prop_l_parts if c.x < 0 else prop_r_parts).append(o)
            continue

        # 8g. Cockpit zone (|X| < 0.48, Y in [0.90..3.05], Z > -0.55):
        #     Keep genuine exterior greenhouse mullions/arches near pilot_glass_bvh; STRIP source interior junk!
        if abs(c.x) < 0.48 and 0.90 < c.y < 3.05 and mn.z > -0.55 and mx.z < 1.35:
            verts_list = list(o.data.vertices)
            step = max(1, len(verts_list) // 16)
            sample_vs = [o.matrix_world @ v.co for v in verts_list[::step]]
            dists = [pilot_glass_bvh.find_nearest(v)[3] for v in sample_vs]
            max_d = max(dists) if dists else 9.0
            mean_d = sum(dists) / len(dists) if dists else 9.0
            if mean_d < 0.045 and max_d < 0.090 and mn.z > 0.58:
                (ws_frame_parts if c.y >= 2.42 else hood_frame_parts).append(o)
            else:
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_counts["cockpit_junk"] += 1
            continue

        # 8h. Main landing gear (|X| in [1.95..2.65], Y in [-0.30..1.55], mn.z < -0.65)
        if 1.95 < abs(c.x) < 2.65 and -0.30 < c.y < 1.55 and mn.z < -0.65:
            is_left = c.x < 0
            # Main tyre: dia ~0.90 m
            if dy > 0.80 and dz > 0.80 and abs(dy - dz) < 0.05:
                (tyre_l_parts if is_left else tyre_r_parts).append(o)
            # Main alloy hub: dia ~0.47 m
            elif 0.40 < dy < 0.54 and 0.40 < dz < 0.54 and abs(dy - dz) < 0.03:
                (hub_l_parts if is_left else hub_r_parts).append(o)
            # Strip crude flat single-wall source gear doors (replaced by crisp twin clamshell GearDoorsL/R)
            elif abs(abs(c.x) - 2.58) < 0.05 and dx < 0.05 and dy > 0.70:
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_counts["gear_doors_old"] += 1
            else:
                (strut_l_parts if is_left else strut_r_parts).append(o)
            continue

        # 8i. Tail landing gear (|X| < 0.25, Y in [-6.15..-5.50], mn.z < -0.25)
        if abs(c.x) < 0.25 and -6.15 < c.y < -5.50 and mn.z < -0.25:
            if 0.40 < dy < 0.52 and 0.40 < dz < 0.52 and abs(dy - dz) < 0.03:
                tw_tyre_parts.append(o)
            elif 0.16 < dy < 0.25 and 0.16 < dz < 0.25 and abs(dy - dz) < 0.02:
                tw_hub_parts.append(o)
            else:
                tw_fork_parts.append(o)
            continue

        # 8j. Klimov VK-105PF exhaust stubs (|X| in [2.65..2.90], Y in [1.85..2.90], Z in [0.10..0.35])
        if 2.65 < abs(c.x) < 2.90 and 1.85 < c.y < 2.90 and 0.05 < c.z < 0.35:
            exhaust_parts.append(o)
            continue

        hw_parts.append(o)

    # Mirror outboard exhaust stubs across each nacelle axis (X = ±2.280) so BOTH inboard & outboard V-12 banks have 6 stubs!
    inboard_exhausts: list[bpy.types.Object] = []
    for i, eo in enumerate(exhaust_parts):
        ec = obj_center(eo)
        nac_x = -2.280 if ec.x < 0 else +2.280
        dup = duplicate_mesh(eo, f"ExhaustInboard_{i}", col_ext)
        bm_e = bmesh.new()
        bm_e.from_mesh(dup.data)
        for v in bm_e.verts:
            v.co.x = 2.0 * nac_x - v.co.x
        bmesh.ops.recalc_face_normals(bm_e, faces=bm_e.faces)
        bm_e.to_mesh(dup.data)
        bm_e.free()
        dup.data.update()
        inboard_exhausts.append(dup)
    exhaust_mesh = join_objects(exhaust_parts + inboard_exhausts, "ExhaustStubs", col_ext) if exhaust_parts else None

    print(
        f"[pe2] o4: propL={len(prop_l_parts)} propR={len(prop_r_parts)} "
        f"tyreL={len(tyre_l_parts)}+{len(hub_l_parts)}hub tyreR={len(tyre_r_parts)}+{len(hub_r_parts)}hub "
        f"strutL={len(strut_l_parts)} strutR={len(strut_r_parts)} "
        f"tw={len(tw_tyre_parts)}+{len(tw_hub_parts)}hub+{len(tw_fork_parts)}fork "
        f"wsFrm={len(ws_frame_parts)} hoodFrm={len(hood_frame_parts)} "
        f"exhaust={len(exhaust_parts)}x2 hw={len(hw_parts)} stripped={stripped_counts}"
    )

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
    ws_frame_mesh = join_objects(ws_frame_parts, "WindscreenFrame", col_ext) if ws_frame_parts else None
    hood_frame_mesh = join_objects(hood_frame_parts, "CanopyHoodFrame", col_ext) if hood_frame_parts else None
    hw_mesh = join_objects(hw_parts, "ExteriorHardware", col_ext) if hw_parts else None

    # Decimate dense prop blades & tyres cleanly to hit ~50-60k tris LOD0 budget
    for m, r in (
        (prop_l_mesh, 0.22), (prop_r_mesh, 0.22),
        (tyre_l_mesh, 0.42), (tyre_r_mesh, 0.42), (tw_tyre_mesh, 0.42),
        (ws_frame_mesh, 0.55), (hood_frame_mesh, 0.55),
        (hw_mesh, 0.65),
    ):
        if m is not None:
            decimate(m, r)

    # 9. Add crisp Pe-2FT armament barrels, dorsal FT turret blister, and dark cabin bulkheads
    gun_obj, dorsal_blister = build_armament_and_turret_details(col_ext, mats)
    bulkheads = build_interior_bulkheads(f_front, f_center, f_rear, col_ext)

    # 10. Triangulate any >4-gon loft/bisect caps so glTF tangent export succeeds cleanly,
    #     then pack shared UV atlas, bake 4K buffers + Cycles AO, synthesize Protected ADR-0015 VVS skin!
    triangulate_ngons([o for o in bpy.data.objects if o.type == "MESH"])
    painted = [
        f_front, f_center, f_rear, ext_static,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rud_l, rud_r,
        gear_doors_l, gear_doors_r,
    ]
    if not fast_mode:
        pack_shared_uv_atlas(painted, margin=0.0025)
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "pe2", size=4096, ao_size=1024, ao_samples=24)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats_final = create_common_materials(TEX_DIR, "pe2", load_airframe=True)
        mats["airframe"] = mats_final["airframe"]
    else:
        for o in painted:
            ensure_box_uvs(o)

    for o in painted:
        apply_material(o, mats["airframe"])
    for o in (canopy_glass, canopy_hood, nose_glz, dorsal_blister):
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

    # 11. Twin propeller hierarchies aligned cleanly to symmetric Klimov VK-105PF nacelle axes
    prop_y = 0.5 * (obj_center(spin_l_mesh).y + obj_center(spin_r_mesh).y) if (spin_l_mesh and spin_r_mesh) else 3.365
    prop_z = 0.5 * (obj_center(spin_l_mesh).z + obj_center(spin_r_mesh).z) if (spin_l_mesh and spin_r_mesh) else -0.245
    prop_report = {}
    for side, pmesh, smesh, sx in (("L", prop_l_mesh, spin_l_mesh, -2.280), ("R", prop_r_mesh, spin_r_mesh, +2.280)):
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
    #     RudderL/R origin on its own exact vertical hinge axis `(±2.500, -7.245, z_mid)` (`Pivot = Vec3F.Zero`)!
    rudder_parent = empty_node("Rudder", (0.0, 0.0, 0.0), col_ext)
    for ro in (rud_l, rud_r):
        bpy.context.view_layer.update()
        ro.parent = rudder_parent
        ro.matrix_parent_inverse = Matrix.Identity(4)

    # 13. Canopy hood hierarchy (Canopy + WindscreenFrame + CanopyHood -> CanopyHoodGlass + CanopyHoodFrame)
    hood_piv = obj_center(canopy_hood) if len(canopy_hood.data.vertices) else Vector((0.0, 1.75, 0.96))
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    if hood_frame_mesh:
        repivot_and_parent(hood_frame_mesh, hood_piv, ch)
    else:
        empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=ch)
    repivot_and_parent(canopy_hood, hood_piv, ch)
    if not ws_frame_mesh:
        empty_node("WindscreenFrame", (0.0, 2.68, 0.95), col_ext)

    # 14. Articulated Landing Gear hierarchies (concentric spinning tyres+hubs, static struts, clamshell GearDoorsL/R)
    wheel_report = {}
    for side, tyre, hub, strut, doors, sx in (
        ("L", tyre_l_mesh, hub_l_mesh, strut_l_mesh, gear_doors_l, -2.280),
        ("R", tyre_r_mesh, hub_r_mesh, strut_r_mesh, gear_doors_r, +2.280),
    ):
        wh_piv = obj_center(tyre) if tyre else Vector((sx, 0.965, -1.395))
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.55))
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

    tw_piv = obj_center(tw_tyre_mesh) if tw_tyre_mesh else Vector((0.0, -5.835, -0.625))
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
    empty_node("CockpitInterior", (0.0, 2.08, 1.045), col_cock)
    empty_node("CockpitStatic", (0.0, 2.08, 1.045), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 1.20, 0.25), col_ext)
    add_fallback_floor(col_cock, mats, center=(0.0, 2.00, 0.02), size=(0.64, 1.50, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, 2.52, 0.72))
    fix_cockpit_visibility_and_mast()

    # Apply rotation/scale on all non-empty root meshes so Gallery AABB stays exact
    bpy.context.view_layer.update()
    for o in bpy.data.objects:
        if o.type == "MESH" and o.parent is None and (
            tuple(o.rotation_euler) != (0.0, 0.0, 0.0) or tuple(o.scale) != (1.0, 1.0, 1.0)
        ):
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    hang_parts("pe2")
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
    print("[pe2] KINEMATICS=" + json.dumps(kinematics_summary))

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
        f"[pe2] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    main()
